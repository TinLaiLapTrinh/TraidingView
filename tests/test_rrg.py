"""Test RRG: phần toán, ráp dữ liệu từ kho nến (SQLite tạm) + giá realtime giả, và route /api/rrg."""

import json
import math
from datetime import datetime, timezone

import pytest

from app import create_app, db
from app.routes import api as api_module
from app.config import Config
from app.models import Candle, Fundamental, Symbol
from app.services.rrg import (
    RrgError,
    RrgService,
    _ema,
    capped_weights,
    chart_scale,
    soft,
    composite_index,
    flow_parts,
    forward_fill,
    pillars_of,
    group_of,
    money_flow, money_metrics, market_value,
    pick_members,
    quadrant,
    rrg_series,
    weekly_last,
)
from tests.test_api import active_tab

DAY = 86400


# ---------- Toán ----------
def test_ema_seeds_and_resets_on_gap():
    e = _ema([1, 3, None, 4], 3)  # alpha = 0,5
    assert e[0] == (1, 1)
    assert e[1] == (2, 2)
    assert e[2] is None
    assert e[3] == (4, 1)  # bắt đầu lại sau chỗ thiếu


def test_capped_weights():
    w = capped_weights({"FPT": 83, "CTR": 7, "CMG": 4, "ELC": 6})
    assert sum(w.values()) == pytest.approx(1)
    assert w["FPT"] == pytest.approx(0.35)
    assert max(w.values()) <= 0.35 + 1e-9
    assert w["CTR"] / w["CMG"] == pytest.approx(7 / 4)  # mã nhỏ giữ tỉ lệ với nhau
    assert capped_weights({"A": 9, "B": 1}) == {"A": pytest.approx(0.5), "B": pytest.approx(0.5)}  # 2 mã: trần 50%
    assert capped_weights({"A": 0.2, "B": 0.3, "C": 0.5}, cap=0.6)["C"] == pytest.approx(0.5)  # dưới trần: giữ nguyên


def test_chart_scale_is_shared_median():
    a = [(1.0, 0.5)] * 30
    b = [(3.0, 1.5)] * 30
    c = [(2.0, 1.0)] * 30 + [None]
    assert chart_scale([a, b, c], 5) == (pytest.approx(2.0), pytest.approx(1.0))
    assert chart_scale([], 5) == (1.0, 1.0)


def _bench(n):
    return [1000 * (1 + 0.002 * math.sin(i * 1.7)) for i in range(n)]


def _flat(n):
    return [100 * (1 + 0.004 * math.sin(i * 2.3 + 1)) for i in range(n)]


def test_rrg_series_breakout_leads_and_breakdown_lags():
    n = 60
    bench = _bench(n)
    flat = _flat(n)
    up = [p * (1.02 if i == n - 1 else 1) for i, p in enumerate(flat)]
    down = [p * (0.98 if i == n - 1 else 1) for i, p in enumerate(flat)]
    rel = lambda s: [x * b / 1000 for x, b in zip(s, bench)]  # noqa: E731

    up_pts = rrg_series(rel(up), bench, 14)
    down_pts = rrg_series(rel(down), bench, 14)
    f = 5  # round(14 / 3)
    assert up_pts[: 13 + f] == [None] * (13 + f)  # n điểm cho ratio, thêm f điểm cho momentum
    assert up_pts[13 + f] is not None
    assert quadrant(100 + up_pts[-1][0], 100 + up_pts[-1][1]) == "leading"
    assert quadrant(100 + down_pts[-1][0], 100 + down_pts[-1][1]) == "lagging"


def test_rrg_series_keeps_magnitude():
    """Vượt VNINDEX 4% phải nằm xa tâm hơn vượt 1% (z-score cũ cho hai trường hợp gần như bằng nhau)."""
    n = 60
    bench = _bench(n)
    small = rrg_series([b * (1.01 if i == n - 1 else 1) for i, b in enumerate(bench)], bench, 5)[-1]
    big = rrg_series([b * (1.04 if i == n - 1 else 1) for i, b in enumerate(bench)], bench, 5)[-1]
    assert big[0] > 3 * small[0] > 0
    assert big[1] > 3 * small[1] > 0


def test_rrg_series_identical_series_is_centered():
    bench = _bench(40)
    pts = [p for p in rrg_series(bench, bench, 14) if p is not None]
    assert pts and all(abs(x) < 1e-9 and abs(y) < 1e-9 for x, y in pts)


def test_quadrant_boundaries():
    assert quadrant(101, 101) == "leading"
    assert quadrant(101, 99) == "weakening"
    assert quadrant(99, 99) == "lagging"
    assert quadrant(99, 101) == "improving"
    assert quadrant(100, 100) == "leading"


def _ts(y, m, d):
    return int(datetime(y, m, d, tzinfo=timezone.utc).timestamp())


def test_weekly_last_keeps_last_session_of_each_week():
    times = [_ts(2026, 12, d) for d in (7, 8, 9, 10, 11, 14, 15)]  # T2..T6, rồi T2, T3 tuần sau
    assert weekly_last(times) == [4, 6]  # thứ Sáu 11/12 và phiên mới nhất (đang chạy) 15/12


def test_forward_fill():
    assert forward_fill([1, 2, 3, 4], {2: 10.0, 4: 12.0}) == [None, 10.0, 10.0, 12.0]


def test_composite_index_weights_and_missing():
    series = {"A": [10, 11, 11], "B": [20, 20, None]}
    out = composite_index(series, {"A": 3, "B": 1})
    assert out[0] == 100
    assert out[1] == pytest.approx(100 * (1 + 0.75 * 0.1))  # A +10% (trọng số 3/4), B 0%
    assert out[2] == pytest.approx(out[1])  # B thiếu giá: chỉ A (0%) tính
    assert composite_index({}, {}) == []


def test_pick_members_takes_sector_leaders_by_market_cap():
    T = 1e12  # 1.000 tỷ đồng
    uni = {
        # Ngân hàng: 4 mã đủ vốn hóa, 1 mã nhỏ thanh khoản cao (không vào), 1 mã kém thanh khoản (không vào).
        "VCB": {"sector": "Bank", "cap": 500 * T}, "BID": {"sector": "Bank", "cap": 300 * T},
        "SGB": {"sector": "Bank", "cap": 0.5 * T}, "KLB": {"sector": "Bank", "cap": 0.4 * T},
        "XYZ": {"sector": "Bank", "cap": 0.1 * T}, "ILL": {"sector": "Bank", "cap": 50 * T},
        # Thủy sản: chỉ 1 mã đạt vốn hóa, bù 2 mã vốn hóa lớn nhất còn lại cho đủ 3.
        "VHC": {"sector": "Fish", "cap": 10 * T}, "ANV": {"sector": "Fish", "cap": 0.2 * T},
        "IDI": {"sector": "Fish", "cap": 0.25 * T}, "ACL": {"sector": "Fish", "cap": 0.1 * T},
        # Chưa có số vốn hóa: vào nếu thanh khoản mạnh.
        "VGI": {"sector": "Tech", "cap": None}, "NOP": {"sector": "Tech", "cap": None},
        "NOS": {"sector": None, "cap": 900 * T},  # không ngành
    }
    liq = dict.fromkeys(uni, 5e8) | {"XYZ": 9e9, "ILL": 1e8, "VGI": 2e9}
    got = pick_members(uni, liq, floor=2e8, strong=1e9)
    assert sorted(got) == sorted(["VCB", "BID", "SGB", "KLB", "VHC", "IDI", "ANV", "VGI", "NOP"])  # Tech: VGI + bù NOP
    # Quá trần thì bỏ mã vốn hóa nhỏ nhất, nhưng mỗi ngành vẫn giữ đủ `least` mã.
    few = pick_members(uni, liq, floor=2e8, strong=1e9, most=8)
    assert set(got) - set(few) == {"KLB"}
    assert set(pick_members(uni, liq, floor=2e8, strong=1e9, least=2, most=0)) == {"VCB", "BID", "VHC", "IDI", "VGI", "NOP"}


def test_sector_weights_fill_missing_market_cap_with_the_median():
    uni = {"A": {"cap": 100.0}, "B": {"cap": 300.0}, "C": {"cap": 200.0}, "D": {"cap": None}}
    w = RrgService._weights(["A", "B", "C", "D"], uni)
    assert w["D"] == pytest.approx(w["C"])  # trung vị 200, không phải 1 đồng
    assert sum(w.values()) == pytest.approx(1)


def test_group_of_splits_finance():
    assert group_of("Finance", "Major Banks") == "Banks"
    assert group_of("Finance", "Investment Banks/Brokers") == "Securities"
    assert group_of("Finance", "Real Estate Development") == "Real Estate"
    assert group_of("Finance", "Finance/Rental/Leasing") == "Other Finance"
    assert group_of("Technology Services", "Packaged Software") == "Technology Services"
    assert group_of(None, "Major Banks") is None


# ---------- Dịch vụ (kho SQLite tạm + nguồn giả) ----------
N = 60
T0 = _ts(2026, 12, 14) - (N - 1) * DAY
TIMES = [T0 + i * DAY for i in range(N)]
BENCH = [1600 + 20 * math.sin(i / 3) + i for i in range(N)]

# (mã, sàn, ngành TradingView, industry, vốn hóa, khối lượng/phiên)
UNIVERSE = [
    ("VCB", "HOSE", "Finance", "Major Banks", 500e12, 1_000_000),
    ("BID", "HOSE", "Finance", "Major Banks", 300e12, 1_000_000),
    ("CTG", "HOSE", "Finance", "Regional Banks", 200e12, 1_000_000),
    ("FPT", "HOSE", "Technology Services", "Packaged Software", 150e12, 1_000_000),
    ("CMG", "HOSE", "Technology Services", "Information Technology Services", 10e12, 500_000),
    ("ELC", "HNX", "Technology Services", "Packaged Software", 2e12, 500_000),
    ("SSI", "HOSE", "Finance", "Investment Banks/Brokers", 50e12, 1_000_000),  # ngành chỉ 1 mã -> bỏ
    ("ILL", "HOSE", "Technology Services", "Packaged Software", 1e12, 10),  # kém thanh khoản -> bỏ
    ("UPX", "UPCOM", "Finance", "Major Banks", 1e12, 1_000_000),  # sàn ngoài RRG_EXCHANGES -> bỏ
]


def _price(sym, i):
    k = sum(map(ord, sym))
    return 50_000 * (1 + 0.03 * math.sin(i / (2 + k % 5) + k)) * (1 + 0.001 * (k % 7) * i)


HOUR = 3600
H_TIMES = [TIMES[-1] - 30 * DAY + i * HOUR for i in range(80)]


class FakeHistory:
    def __init__(self):
        self.calls = 0
        self.hourly = []

    def candles(self, symbol, resolution, start=None, end=None, is_index=False):
        self.calls += 1
        if resolution == "60":
            self.hourly.append(symbol)
            if is_index:
                rows = [{"time": t, "close": 1600 + 10 * math.sin(i / 4), "volume": 1} for i, t in enumerate(H_TIMES)]
                return {"candles": rows + [{"time": H_TIMES[-1] + HOUR, "close": 1, "volume": 0}]}
            return {"candles": [{"time": t, "close": _price(symbol, i)} for i, t in enumerate(H_TIMES)]}
        assert (symbol, resolution, is_index) == ("VNINDEX", "D", True)
        return {"candles": [{"time": t, "close": c} for t, c in zip(TIMES, BENCH)]}


class FakeFeed:
    def __init__(self, prices, index_value, quotes=None, quotes_day=None):
        self._prices = prices
        self._index = index_value
        self._quotes = quotes or {}
        self._quotes_day = quotes_day
        self.watched = None

    def session_quotes(self, day):
        return dict(self._quotes) if day == self._quotes_day else {}

    def ensure_running(self, symbols):
        self.watched = sorted(symbols)

    def prices(self):
        return dict(self._prices)

    def index(self, name):
        assert name == "VNINDEX"
        return {"value": self._index, "prior": BENCH[-2]} if self._index else None

    def status(self):
        return {"state": "connected", "error": None, "symbols": len(self.watched or []), "priced": len(self._prices)}


@pytest.fixture
def store(tmp_path):
    cfg = type("TestConfig", (Config,), {
        "DB_BACKEND": "sqlite",  # luôn SQLite tạm, bất kể .env đang chọn DB nào
        "SQLITE_PATH": str(tmp_path / "rrg.db"),
        "VPS_ENABLED": False,
        "DNSE_API_KEY": "",
    })
    app = create_app(cfg)
    with app.app_context():
        db.create_all()

        def fill(last_index):
            db.session.query(Candle).delete()
            for sym, ex, sector, industry, cap, vol in UNIVERSE:
                for i in range(last_index + 1):
                    p = _price(sym, i)
                    db.session.add(Candle(symbol=sym, time=TIMES[i], open=p, high=p, low=p, close=p, volume=vol))
            db.session.commit()

        for sym, ex, sector, industry, cap, vol in UNIVERSE:
            db.session.add(Symbol(ticker=f"{ex}:{sym}", symbol=sym, exchange=ex, type="stock", name=f"Công ty {sym}"))
            db.session.add(Fundamental(ticker=f"{ex}:{sym}", sector=sector, industry=industry, market_cap=int(cap)))
        # Có trong universe nhưng thiếu dữ liệu cơ bản (không ngành) -> bỏ.
        db.session.add(Symbol(ticker="HOSE:NOF", symbol="NOF", exchange="HOSE", type="stock", name="Không ngành"))
        db.session.commit()
        fill(N - 2)  # kho nến chậm một phiên so với VNINDEX (phiên hôm nay chưa đóng cửa)
        app.fill = fill
        yield app


def _service(feed=None):
    return RrgService(FakeHistory(), feed, exchanges=("HOSE", "HNX"), min_value=1e9, result_ttl=0)


def test_service_without_feed_truncates_to_store(store):
    res = _service().compute(tail=10)
    assert res["live"] is False
    assert res["session"] == res["db_last"] == TIMES[N - 2]  # không so giá cũ với VNINDEX mới
    assert res["benchmark_value"] == BENCH[N - 2]
    assert res["stale_sessions"] == 0
    assert {s["key"]: s["members"] for s in res["sectors"]} == {"Banks": 3, "Technology Services": 3}
    items = {it["key"]: it for it in res["items"]}
    assert set(items) == {"Banks", "Technology Services"}
    assert items["Banks"]["name"] == "Ngân hàng"
    for it in items.values():
        assert len(it["points"]) == 10
        assert it["points"][-1]["time"] == TIMES[N - 2]
        assert it["quadrant"] == quadrant(it["points"][-1]["x"], it["points"][-1]["y"])


def test_service_live_prices_extend_to_current_session(store):
    live = {sym: _price(sym, N - 2) * 1.05 for sym, *_ in UNIVERSE}  # cả thị trường +5% hôm nay
    feed = FakeFeed(live, index_value=1700.0)
    res = _service(feed).compute(tail=5)
    assert res["live"] is True
    assert res["session"] == TIMES[N - 1]
    assert res["benchmark_value"] == 1700.0
    assert res["feed"]["state"] == "connected"
    # Feed chỉ theo dõi các mã có ngành và có thanh khoản (bỏ ILL kém thanh khoản, NOF không ngành).
    assert feed.watched == sorted(["BID", "CMG", "CTG", "ELC", "FPT", "SSI", "VCB"])
    banks = next(it for it in res["items"] if it["key"] == "Banks")
    assert banks["change_pct"] == pytest.approx(5.0)
    assert banks["points"][-1]["time"] == TIMES[N - 1]

    stocks = _service(feed).compute(group="stock", sector="Banks", limit=2)
    assert [it["key"] for it in stocks["items"]][:2] == ["VCB", "BID"]  # vốn hóa lớn nhất trước
    vcb = stocks["items"][0]
    assert vcb["ticker"] == "HOSE:VCB" and vcb["title"] == "Công ty VCB"
    assert vcb["change_pct"] == pytest.approx(5.0)
    assert vcb["sector"] == "Banks" and vcb["sector_name"] == "Ngân hàng"  # tô màu theo ngành
    assert banks["sector"] == "Banks"


def test_service_stock_view_of_several_sectors(store):
    svc = _service()
    res = svc.compute(group="stock", sector=" Banks, Technology Services ,Banks", limit=2)
    assert res["sector"] == "Banks,Technology Services"  # bỏ khoảng trắng, bỏ trùng, giữ thứ tự
    expected = []
    for sec, top in (("Banks", ["VCB", "BID"]), ("Technology Services", ["FPT", "CMG"])):
        expected += [(s, sec) for s in top + [x for x in res["leaders"][sec] if x not in top]]
    assert [(it["key"], it["sector"]) for it in res["items"]] == expected  # chỉ mã của các ngành đã chọn
    # Ngành không có mã đủ thanh khoản bị bỏ qua nếu còn ngành khác; toàn ngành lạ thì báo lỗi.
    one = svc.compute(group="stock", sector="Nope,Banks", limit=1)["items"]
    assert [it["key"] for it in one][0] == "VCB" and {it["sector"] for it in one} == {"Banks"}
    with pytest.raises(ValueError):
        svc.compute(group="stock", sector="Nope,Nada")


def test_service_counts_missing_store_sessions(store):
    with store.app_context():
        store.fill(N - 4)  # kho thiếu 2 phiên trước phiên hiện tại
    feed = FakeFeed({sym: _price(sym, N - 1) for sym, *_ in UNIVERSE}, index_value=BENCH[-1])
    res = _service(feed).compute()
    assert res["live"] is True
    assert res["db_last"] == TIMES[N - 4]
    assert res["stale_sessions"] == 2


def test_expire_base_reads_new_store_candles_at_once(store):
    with store.app_context():
        store.fill(N - 4)
    svc = _service(FakeFeed({sym: _price(sym, N - 1) for sym, *_ in UNIVERSE}, index_value=BENCH[-1]))
    svc._refresh.threaded = False  # đọc lại tại chỗ, khỏi chờ luồng nền
    assert svc.compute()["stale_sessions"] == 2
    with store.app_context():
        store.fill(N - 2)
    assert svc.compute()["stale_sessions"] == 2  # bản đọc trước còn hạn
    svc.expire_base()
    assert svc.compute()["stale_sessions"] == 0


SESSION_DAY = datetime.fromtimestamp(TIMES[N - 1], timezone.utc).date().isoformat()


def test_service_session_change_follows_the_reference_price_like_the_price_board(store):
    prev = {sym: _price(sym, N - 2) for sym, *_ in UNIVERSE}
    # VCB giao dịch không hưởng quyền hôm nay: tham chiếu thấp hơn giá đóng cửa hôm qua 3% (kho chưa điều chỉnh), giá +1%.
    ref = dict(prev, VCB=prev["VCB"] * 0.97)
    price = dict(ref, VCB=ref["VCB"] * 1.01, BID=prev["BID"] * 1.07, CTG=prev["CTG"] * 0.93, FPT=prev["FPT"] * 1.02)
    quotes = {s: {"price": price[s], "ref": ref[s], "ceiling": ref[s] * 1.07, "floor": ref[s] * 0.93} for s in prev if s != "CMG"}
    feed = FakeFeed(dict(price), index_value=BENCH[-1], quotes=quotes, quotes_day=SESSION_DAY)
    svc = _service(feed)
    banks = {it["key"]: it for it in svc.compute(group="stock", sector="Banks")["items"]}
    assert banks["VCB"]["change_pct"] == pytest.approx(1.0)  # không phải −2%
    assert [banks[s]["tone"] for s in ("VCB", "BID", "CTG")] == ["up", "ceil", "floor"]
    tech = {it["key"]: it for it in svc.compute(group="stock", sector="Technology Services")["items"]}
    assert tech["FPT"]["tone"] == "up" and tech["CMG"]["tone"] is None  # CMG chưa có tham chiếu: theo dấu %
    # Chỉ số ngành: bình quân % phiên của các mã như bảng giá, nên VCB góp +1%.
    sector = {it["key"]: it for it in svc.compute()["items"]}["Banks"]
    weights = capped_weights({"VCB": 500e12, "BID": 300e12, "CTG": 200e12})
    assert sector["change_pct"] == pytest.approx(round(weights["VCB"] * 1 + weights["BID"] * 7 - weights["CTG"] * 7, 2), abs=0.011)
    assert "tone" not in sector

    # Tham chiếu của phiên khác (chụp hôm trước): bỏ, tính như cũ so với giá đóng cửa trong kho.
    old = _service(FakeFeed(dict(price), index_value=BENCH[-1], quotes=quotes, quotes_day="2026-12-01"))
    vcb = next(it for it in old.compute(group="stock", sector="Banks")["items"] if it["key"] == "VCB")
    assert vcb["change_pct"] == pytest.approx(-2.03, abs=0.01) and vcb["tone"] is None


def test_service_session_reference_fills_a_missing_previous_session(store):
    with store.app_context():
        store.fill(N - 3)  # kho thiếu phiên hôm qua
    ref = {sym: _price(sym, N - 2) for sym, *_ in UNIVERSE}
    quotes = {s: {"price": ref[s] * 1.02, "ref": ref[s], "ceiling": None, "floor": None} for s in ref}
    feed = FakeFeed({s: q["price"] for s, q in quotes.items()}, index_value=BENCH[-1], quotes=quotes, quotes_day=SESSION_DAY)
    res = _service(feed).compute(group="stock", sector="Banks")
    assert {it["key"]: it["change_pct"] for it in res["items"]} == {"VCB": 2.0, "BID": 2.0, "CTG": 2.0}  # không gộp 2 phiên


def test_service_stock_without_a_live_price_has_no_session_change(store):
    live = {sym: _price(sym, N - 2) * 1.01 for sym, *_ in UNIVERSE if sym != "BID"}
    res = _service(FakeFeed(live, index_value=BENCH[-1])).compute(group="stock", sector="Banks")
    changes = {it["key"]: it["change_pct"] for it in res["items"]}
    assert changes["BID"] is None and changes["VCB"] == pytest.approx(1.0)  # không lấy % của phiên hôm qua


def test_service_needs_index_for_live(store):
    feed = FakeFeed({sym: 1 for sym, *_ in UNIVERSE}, index_value=None)  # có giá mã nhưng chưa có VNINDEX
    res = _service(feed).compute()
    assert res["live"] is False
    assert res["session"] == TIMES[N - 2]


def test_service_weekly(store):
    res = _service().compute(tf="W", window=5, tail=30)
    weekly = {TIMES[i] for i in weekly_last(TIMES[: N - 1])}
    for it in res["items"]:
        assert it["points"]
        assert {p["time"] for p in it["points"]} <= weekly


def test_service_hourly(store):
    svc = _service()
    res = svc.compute(tf="H", window=5, tail=20)
    assert {it["key"] for it in res["items"]} == {"Banks", "Technology Services"}
    for it in res["items"]:
        assert len(it["points"]) == 20
        assert it["points"][-1]["time"] == H_TIMES[-1]  # nến 15h khối lượng 0 bị bỏ
        assert it["change_pct"] is not None  # % phiên vẫn theo nến ngày
    assert "VNINDEX" in svc._history.hourly and "VCB" in svc._history.hourly


HALF_SLOTS = (2, 2.5, 3, 3.5, 4, 6, 6.5, 7, 7.5)  # giờ UTC của 9 nến 30 phút: 9:00 ... 11:00, 13:00 ... 14:30 giờ VN


class HalfHourHistory(FakeHistory):
    """Thêm nến 30 phút (chu kỳ 1 phiên): 9 nến một phiên của 4 phiên cuối trong kho, VNINDEX có nến 15h khối lượng 0."""

    TIMES30 = [TIMES[d] + int(h * HOUR) for d in range(N - 5, N - 1) for h in HALF_SLOTS]

    def __init__(self):
        super().__init__()
        self.half = []

    def candles(self, symbol, resolution, start=None, end=None, is_index=False):
        if resolution != "30":
            return super().candles(symbol, resolution, start, end, is_index)
        self.half.append(symbol)
        rows = [{"time": t, "close": (1600 + 5 * math.cos(i / 3)) if is_index else _price(symbol, i), "volume": 1}
                for i, t in enumerate(self.TIMES30)]
        if is_index:
            rows.append({"time": self.TIMES30[-1] + HOUR, "close": 1, "volume": 0})
        return {"candles": rows}


def test_service_half_hour_period(store):
    hist = HalfHourHistory()
    svc = RrgService(hist, None, exchanges=("HOSE", "HNX"), min_value=1e9, result_ttl=0)
    res = svc.compute(tf="30", window=5, tail=20)
    assert res["point_tf"] == "30" and res["stale_sessions"] == 0
    for it in res["items"]:
        assert [p["time"] for p in it["points"]] == HalfHourHistory.TIMES30[-20:]  # nến 15h khối lượng 0 bị bỏ
        assert it["change_pct"] is not None  # % phiên vẫn theo nến ngày
        assert it["value_b"] is not None  # chu kỳ nằm trong phiên: dòng tiền lấy phiên đã đóng cửa gần nhất
    assert "VNINDEX" in hist.half and "VCB" in hist.half
    assert "VCB" not in hist.hourly  # khung 30 phút không tải nến giờ của từng mã


def test_service_rejects_unknown_timeframe(store):
    with pytest.raises(ValueError, match="30 phút"):
        _service().compute(tf="15")


class AlignedHourly(FakeHistory):
    """Nến giờ đúng giờ giao dịch (9h, 10h, 11h, 13h, 14h VN) của 3 phiên cuối trong kho."""

    HOURS = [TIMES[d] + h * HOUR for d in (N - 4, N - 3, N - 2) for h in (2, 3, 4, 6, 7)]

    def candles(self, symbol, resolution, start=None, end=None, is_index=False):
        if resolution != "60":
            return super().candles(symbol, resolution, is_index=is_index)
        d0 = N - 4
        rows = []
        for k, t in enumerate(self.HOURS):
            day = d0 + k // 5
            frac = (k % 5 + 1) / 5  # đi dần từ giá phiên trước tới giá đóng cửa phiên
            if is_index:
                a, b = BENCH[day - 1], BENCH[day]
            else:
                a, b = _price(symbol, day - 1), _price(symbol, day)
            rows.append({"time": t, "close": a + (b - a) * frac, "volume": 1})
        return {"candles": rows}


def test_service_daily_period_samples_tail_hourly(store):
    svc = RrgService(AlignedHourly(), None, exchanges=("HOSE", "HNX"), min_value=1e9, result_ttl=0)
    res = svc.compute(window=5, tail=12)
    assert res["point_tf"] == "H"
    daily = _service().compute(window=5, tail=1)
    for it in res["items"]:
        assert [p["time"] for p in it["points"]] == AlignedHourly.HOURS[-12:]
        # Giờ cuối phiên = giá đóng cửa phiên -> trùng điểm tính theo ngày.
        d = next(x for x in daily["items"] if x["key"] == it["key"])["points"][-1]
        assert it["points"][-1]["x"] == pytest.approx(d["x"], abs=1e-3)
        assert it["points"][-1]["y"] == pytest.approx(d["y"], abs=1e-3)


class ReadjustedHourly(AlignedHourly):
    """Nến giờ đã điều chỉnh theo đợt chia cổ tức mới (thấp hơn 3%), kho nến ngày chưa nạp lại."""

    def candles(self, symbol, resolution, start=None, end=None, is_index=False):
        out = super().candles(symbol, resolution, start, end, is_index)
        if resolution == "60" and not is_index:
            out = {"candles": [dict(c, close=c["close"] * 0.97) for c in out["candles"]]}
        return out


def test_service_hourly_tail_compares_with_the_previous_hourly_close_of_the_same_source(store):
    svc = RrgService(ReadjustedHourly(), None, exchanges=("HOSE", "HNX"), min_value=1e9, result_ttl=0)
    res = svc.compute(window=5, tail=12)
    daily = _service().compute(window=5, tail=1)
    for it in res["items"]:
        d = next(x for x in daily["items"] if x["key"] == it["key"])["points"][-1]
        assert it["points"][-1]["x"] == pytest.approx(d["x"], abs=1e-3)  # không tụt 3% giả
        assert it["points"][-1]["y"] == pytest.approx(d["y"], abs=1e-3)


def test_service_stock_view_leaders_only_from_own_sector(store):
    res = _service().compute(group="stock", sector="Banks", window=5)
    assert "strongest" not in res and set(res["leaders"]) == {"Banks"}
    assert {it["sector"] for it in res["items"]} == {"Banks"}  # không còn mã ngành khác chen vào
    assert len(res["leaders"]["Banks"]) <= 3
    for it in res["items"]:
        assert "extra" not in it
        if it["key"] in res["leaders"]["Banks"]:
            assert it["leader_rank"] == res["leaders"]["Banks"].index(it["key"]) + 1
            assert it["quadrant"] == "leading" and not it["neutral"] and it["vs_sector_pct"] > 0
        else:
            assert "leader_rank" not in it
    assert _service().compute()["leaders"] == {}  # chế độ Nhóm ngành không cần


def test_pick_leaders_rules():
    """Leader: thanh khoản đủ, góc Dẫn dắt ngoài vùng trung tính, vượt chỉ số ngành, dòng tiền xác nhận; mã nhỏ vẫn hiện."""
    svc = RrgService(None, None, min_value=1e9)
    caps = (("BIG", 100), ("MID", 50), ("SMALL", 1), ("ILLQ", 2), ("FLAT", 3), ("DRY", 0.5), ("QUIET", 0.4))
    uni = {s: {"cap": c} for s, c in caps}
    # 3 phiên; chỉ số ngành (vốn hóa, trần 35%) tăng nhẹ. SMALL, DRY, QUIET tăng mạnh.
    series = {
        "BIG": [10, 10, 10.1], "MID": [10, 10, 10.1], "SMALL": [10, 10, 11], "ILLQ": [10, 10, 12], "FLAT": [10, 10, 10],
        "DRY": [10, 10, 11.5], "QUIET": [10, 10, 11.2],
    }
    full = {
        "BIG": [(0.1, 0.1)], "MID": [(-1, 1)], "SMALL": [(3, 2)], "ILLQ": [(5, 5)], "FLAT": [(0.05, 0.05)],
        "DRY": [(4, 3)], "QUIET": [(3.5, 2.5)],
    }
    items = [{"key": s, "prices": series[s], "_full": full[s]} for s in series]
    liq = {"BIG": 1e10, "MID": 1e10, "SMALL": 2e9, "ILLQ": 1e8, "FLAT": 1e10, "DRY": 1e10, "QUIET": 1e10}
    flows = {s: (0.3, 1.4) for s in series}
    flows["DRY"] = (-0.2, 1.5)  # tiền ra ở phiên giảm nhiều hơn
    flows["QUIET"] = (0.4, 0.9)  # giá trị khớp thấp hơn trước chu kỳ
    weights = {"Sec": RrgService._weights(list(series), uni)}
    shown, leaders = svc._pick_leaders(
        items, ["Sec"], {"Sec": list(series)}, uni, series, [0, 1, 2], 1, 2, liq, 1.0, 1.0, weights, flows
    )
    # ILLQ: kém thanh khoản; MID: RS-Ratio dưới 100 (góc Cải thiện); BIG, FLAT: trong vùng trung tính;
    # DRY, QUIET: mạnh nhất nhưng dòng tiền không xác nhận.
    assert leaders == {"Sec": ["SMALL"]}
    assert [it["key"] for it in shown] == ["BIG", "MID", "SMALL"]  # top 2 vốn hóa + leader
    assert shown[2]["leader_rank"] == 1 and shown[2]["vs_sector_pct"] > 0


def test_service_validation_and_empty_store(store):
    svc = _service()
    with pytest.raises(ValueError):
        svc.compute(group="stock")  # thiếu sector
    with pytest.raises(ValueError):
        svc.compute(tf="M")
    with pytest.raises(ValueError):
        svc.compute(group="stock", sector="Nope")  # ngành không có mã đủ thanh khoản
    with store.app_context():
        db.session.query(Candle).delete()
        db.session.commit()
    with pytest.raises(RrgError):
        _service().compute()


# ---------- Route ----------
class FakeRrg:
    def __init__(self, exc=None):
        self.calls = []
        self.exc = exc
        self.ver = 0
        self.touched = 0

    def compute(self, **kwargs):
        self.calls.append(kwargs)
        if self.exc:
            raise self.exc
        return {"items": [], "sectors": [], "n": len(self.calls)}

    def version(self):
        self.ver += 1  # mỗi lần hỏi đều có "giá mới"
        return self.ver

    def touch(self):
        self.touched += 1


@pytest.fixture
def app():
    app = create_app()
    app.config["TESTING"] = True
    return app


def test_api_rrg_passes_and_clamps_params(app):
    fake = FakeRrg()
    app.extensions["rrg"] = fake
    c = app.test_client()
    assert c.get("/api/rrg").status_code == 200
    assert fake.calls[-1] == {"group": "sector", "sector": None, "tf": "D", "window": 14, "tail": 10, "limit": 20,
                              "weight": "cap", "focus": None}
    c.get("/api/rrg?group=stock&sector=%20Banks%20&tf=W&window=999&tail=0&limit=100")
    assert fake.calls[-1] == {"group": "stock", "sector": "Banks", "tf": "W", "window": 60, "tail": 1, "limit": 40,
                              "weight": "cap", "focus": None}


def test_api_rrg_errors(app):
    app.extensions["rrg"] = FakeRrg(ValueError("tf sai"))
    resp = app.test_client().get("/api/rrg?tf=X")
    assert resp.status_code == 400 and resp.get_json()["error"] == "tf sai"
    app.extensions["rrg"] = FakeRrg(RrgError("kho trống"))
    resp = app.test_client().get("/api/rrg")
    assert resp.status_code == 503 and resp.get_json()["error"] == "kho trống"


def test_rrg_page_renders(app):
    html = app.test_client().get("/rrg").get_data(as_text=True)
    assert 'id="rrg-chart"' in html
    assert "js/rrg.js" in html
    # Ô gõ độ dài đuôi (giờ), bốn chu kỳ, độ dày nét, danh sách lọc nhóm ngành bên phải.
    assert 'type="text" id="rrg-tail"' in html and ">giờ</span>" in html
    for label in (">1 phiên<", ">1D<", ">1 tuần<", ">1 tháng<"):
        assert label in html
    assert 'id="rrg-width"' in html and 'id="rrg-list"' in html
    assert active_tab(html) == "RRG ngành"


def _events(resp, count):
    out, buf = [], ""
    for chunk in resp.response:
        buf += chunk.decode() if isinstance(chunk, bytes) else chunk
        while "\n\n" in buf:
            block, buf = buf.split("\n\n", 1)
            if block.startswith("event: "):
                name, data = block.split("\n", 1)
                out.append((name[7:], json.loads(data[6:])))
                if len(out) == count:
                    return out
    return out


def test_rrg_stream_pushes_on_new_prices(app, monkeypatch):
    monkeypatch.setattr(api_module, "RRG_PUSH_INTERVAL", 0.01)
    fake = FakeRrg()
    app.extensions["rrg"] = fake
    resp = app.test_client().get("/api/rrg/stream?tf=W&tail=5", buffered=False)
    assert resp.status_code == 200 and resp.mimetype == "text/event-stream"
    events = _events(resp, 3)
    resp.close()
    assert [e[0] for e in events] == ["rrg", "rrg", "rrg"]
    assert [e[1]["n"] for e in events] == [1, 2, 3]  # mỗi lần nguồn đổi -> tính lại và đẩy
    assert fake.calls[0] == {"group": "sector", "sector": None, "tf": "W", "window": 14, "tail": 5, "limit": 20,
                              "weight": "cap", "focus": None}


def test_rrg_stream_reports_errors_and_keeps_going(app, monkeypatch):
    monkeypatch.setattr(api_module, "RRG_PUSH_INTERVAL", 0.01)
    fake = FakeRrg()
    app.extensions["rrg"] = fake
    resp = app.test_client().get("/api/rrg/stream", buffered=False)
    fake.exc = RrgError("VNINDEX lỗi")  # lần tính sau lỗi -> sự kiện rrg-error, luồng vẫn mở
    events = _events(resp, 3)
    resp.close()
    assert events[0][0] == "rrg"
    assert events[1] == ("rrg-error", {"error": "VNINDEX lỗi"})
    assert events[2][0] == "rrg-error"


def test_rrg_stream_rejects_bad_params_before_streaming(app):
    app.extensions["rrg"] = FakeRrg(ValueError("tf sai"))
    resp = app.test_client().get("/api/rrg/stream?tf=X")
    assert resp.status_code == 400 and resp.get_json()["error"] == "tf sai"


def test_rrg_stream_keepalive_touches_feed(app, monkeypatch):
    monkeypatch.setattr(api_module, "RRG_PUSH_INTERVAL", 0.01)
    monkeypatch.setattr(api_module, "SSE_KEEPALIVE", 0.02)
    fake = FakeRrg()
    fake.version = lambda: 7  # thị trường im: không có giá mới
    app.extensions["rrg"] = fake
    resp = app.test_client().get("/api/rrg/stream", buffered=False)
    chunks = iter(resp.response)
    text = ""
    while text.count("keep-alive") < 2:
        c = next(chunks)
        text += c.decode() if isinstance(c, bytes) else c
    resp.close()
    assert text.count("event: rrg") == 1  # chỉ bản đầu tiên, không tính lại khi không có giá mới
    assert fake.touched >= 2 and len(fake.calls) == 1


def test_service_sector_breadth_and_flags(store):
    res = _service().compute(window=5, tail=5)
    assert res["neutral"] > 0
    for it in res["items"]:
        assert 0 <= it["breadth"] <= 100
        assert it["up"] <= it["counted"] <= it["members"]
        assert it["lead"] and 0 <= it["lead_share"] <= 100
        assert isinstance(it["neutral"], bool) and isinstance(it["narrow"], bool)
        last = it["points"][-1]
        concentrated = it["counted"] >= 3 and it["lead_share"] >= 50
        assert it["narrow"] == (last["x"] >= 100 and (it["breadth"] < 50 or concentrated))
    stock = _service().compute(group="stock", sector="Banks", window=5)
    assert all("breadth" not in it and "neutral" in it for it in stock["items"])


def test_soft_keeps_order_and_compresses_outliers():
    assert soft(0) == 0
    assert soft(0.5) == pytest.approx(0.5, abs=0.02)  # gần tâm: gần như không đổi
    assert soft(-3) == pytest.approx(-soft(3))
    assert soft(1) < soft(4) < soft(12) < 5  # vẫn đúng thứ tự, nhưng 12 bị nén còn < 5


def test_flow_parts_split_traded_value_by_up_and_down_sessions():
    t = [i * DAY for i in range(8)]
    closes = dict(zip(t, [10, 10, 10, 10, 11, 10.5, 11.5, 12]))
    values = dict(zip(t, [100, 100, 100, 100, 300, 100, 200, 400]))
    # chu kỳ (t[3], t[7]]: tăng 300 + 200 + 400, giảm 100; 4 phiên trước chu kỳ khớp bình quân 100
    assert flow_parts(closes, values, t[3], t[7]) == (900, 100, 1000, 4, 100)
    flow, ratio = money_flow([flow_parts(closes, values, t[3], t[7])])
    assert flow == pytest.approx(0.8) and ratio == pytest.approx(2.5)
    # chu kỳ quá ngắn (1 ngày, nến giờ): lấy tối thiểu FLOW_MIN_SESSIONS phiên gần nhất
    assert flow_parts(closes, values, t[6] + 3600, t[7])[3] == 3
    # cuối chu kỳ là phiên đang chạy chưa có trong kho: chỉ tính phiên đã đóng cửa
    assert flow_parts(closes, values, t[3], t[7] + DAY) == flow_parts(closes, values, t[3], t[7])
    # gộp ngành: cộng giá trị khớp của các mã
    flat = flow_parts(dict(zip(t, [5] * 8)), dict(zip(t, [50] * 8)), t[3], t[7])
    assert money_flow([flow_parts(closes, values, t[3], t[7]), flat, None]) == pytest.approx((800 / 1200, (250 + 50) / 150))
    assert money_flow([]) == (None, None)
    assert flow_parts({t[0]: 10}, {t[0]: 1}, t[0], t[0]) is None


def test_service_reports_weights_and_money_flow(store):
    res = _service().compute(window=5)
    items = {it["key"]: it for it in res["items"]}
    # % vốn hóa các mã trên RRG; SSI (ngành chỉ 1 mã, không vẽ) vẫn tính vào thị trường
    assert items["Banks"]["market_weight"] == pytest.approx(100 * 1000 / 1212, abs=0.01)
    assert sum(it["market_weight"] for it in items.values()) == pytest.approx(100 * (1212 - 50) / 1212, abs=0.05)
    for it in items.values():
        assert isinstance(it["flow_pct"], int) and -100 <= it["flow_pct"] <= 100
        assert 0.5 < it["value_ratio"] < 2  # kho thử: khối lượng không đổi, giá trị khớp chỉ đổi theo giá
        assert "weight" not in it
    res = _service().compute(group="stock", sector="Banks", window=5)
    stocks = res["items"]
    assert res["pillars"] == {"Banks": ["VCB", "BID"]}  # 35% + 35% (trần) vượt một nửa chỉ số ngành
    assert [it["key"] for it in stocks if it.get("pillar")] == ["VCB", "BID"]
    assert sum(it["weight"] for it in stocks) == pytest.approx(100, abs=0.2)  # 3 mã ngân hàng đều hiện
    assert all(it["weight"] <= 35.0 for it in stocks)
    assert sum(it["market_weight"] for it in stocks) == pytest.approx(items["Banks"]["market_weight"], abs=0.05)


def test_money_metrics_measure_net_money_and_share_shift():
    up = (8e9, 2e9, 10e9, 5, 1e9)  # 5 phiên: 8 tỷ ở phiên tăng, 2 tỷ ở phiên giảm; trước đó 1 tỷ mỗi phiên
    down = (1e9, 9e9, 10e9, 5, 4e9)
    market = market_value([up, down])
    assert market == (4e9, 5e9)
    m = money_metrics([up], market)
    assert m["value_b"] == 2 and m["net_b"] == 1.2  # (8 − 2) / 5 phiên
    assert m["share"] == 50 and m["share_shift"] == 30  # từ 1/5 lên 2/4 tổng tiền
    assert m["flow_score"] == round(100 * 0.6 * 2 ** 0.5)
    assert money_metrics([down], market)["flow_score"] < 0 and money_metrics([down], market)["share_shift"] == -30
    assert money_metrics([None], market) == {}


def test_service_value_weight_focus_and_members(store):
    svc = _service()
    cap = {it["key"]: it for it in svc.compute(group="stock", sector="Banks", window=5)["items"]}
    val = svc.compute(group="stock", sector="Banks", window=5, weight="value")
    assert val["weight"] == "value" and val["pillars"] == {"Banks": ["VCB", "BID"]}  # trụ vẫn theo vốn hóa
    assert {it["key"]: it["weight"] for it in val["items"]} != {k: it["weight"] for k, it in cap.items()}
    assert all("flow_score" in it and "net_b" in it for it in cap.values())
    small = svc.compute(group="stock", sector="Banks", window=5, limit=1, focus="CTG")
    assert "CTG" in [it["key"] for it in small["items"]]  # mã tra cứu luôn hiện dù ngoài nhóm vốn hóa lớn nhất
    assert {"symbol": "VCB", "name": svc.members()[0]["name"], "sector": "Banks"} == svc.members()[0]
    with pytest.raises(ValueError):
        svc.compute(weight="x")


def test_pillars_are_the_biggest_weights_up_to_half_the_sector():
    assert pillars_of({"A": 0.35, "B": 0.2, "C": 0.3, "D": 0.15}) == ["A", "C"]
    assert pillars_of({"A": 0.6, "B": 0.4}) == ["A"]
    assert pillars_of({"A": 0.25, "B": 0.25, "C": 0.25, "D": 0.25}) == ["A", "B"]
    assert pillars_of({}) == []
    assert pillars_of({"BID": 0.35, "VCB": 0.35, "CTG": 0.3}, {"VCB": 5, "BID": 3, "CTG": 2}) == ["VCB", "BID"]
