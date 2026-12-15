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
    _rolling_z,
    composite_index,
    forward_fill,
    group_of,
    quadrant,
    rrg_series,
    weekly_last,
)

DAY = 86400


# ---------- Toán ----------
def test_rolling_z_window_reset_and_flat():
    z = _rolling_z([1, 2, 3, 4], 3)
    assert z[:2] == [None, None]
    assert z[2] == pytest.approx(1 / math.sqrt(2 / 3))
    assert z[3] == pytest.approx(z[2])
    # None làm đứt cửa sổ: phải gom lại đủ n giá trị liên tiếp.
    assert _rolling_z([1, 2, None, 3, 4, 5], 3) == [None] * 5 + [pytest.approx(1 / math.sqrt(2 / 3))]
    # Độ lệch chuẩn 0 -> không chuẩn hóa được.
    assert _rolling_z([5, 5, 5, 5], 3) == [None] * 4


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
    assert up_pts[:27] == [None] * 27  # cần n điểm cho ratio, rồi thêm n điểm roc cho momentum
    assert quadrant(*up_pts[-1]) == "leading"
    assert quadrant(*down_pts[-1]) == "lagging"


def test_rrg_series_identical_series_has_no_points():
    bench = _bench(40)
    assert rrg_series(bench, bench, 14) == [None] * 40  # rs không đổi -> STD 0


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
    def __init__(self, prices, index_value):
        self._prices = prices
        self._index = index_value
        self.watched = None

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
    assert [it["key"] for it in stocks["items"] if not it.get("extra")] == ["VCB", "BID"]  # vốn hóa lớn nhất trước
    vcb = stocks["items"][0]
    assert vcb["ticker"] == "HOSE:VCB" and vcb["title"] == "Công ty VCB"
    assert vcb["change_pct"] == pytest.approx(5.0)
    assert vcb["sector"] == "Banks" and vcb["sector_name"] == "Ngân hàng"  # tô màu theo ngành
    assert banks["sector"] == "Banks"


def test_service_stock_view_of_several_sectors(store):
    svc = _service()
    res = svc.compute(group="stock", sector=" Banks, Technology Services ,Banks", limit=2)
    assert res["sector"] == "Banks,Technology Services"  # bỏ khoảng trắng, bỏ trùng, giữ thứ tự
    assert [(it["key"], it["sector"]) for it in res["items"] if not it.get("extra")] == [
        ("VCB", "Banks"), ("BID", "Banks"), ("FPT", "Technology Services"), ("CMG", "Technology Services"),
    ]
    # Ngành không có mã đủ thanh khoản bị bỏ qua nếu còn ngành khác; toàn ngành lạ thì báo lỗi.
    one = svc.compute(group="stock", sector="Nope,Banks", limit=1)["items"]
    assert [it["key"] for it in one if not it.get("extra")] == ["VCB"]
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


def test_service_stock_view_marks_market_strongest(store):
    res = _service().compute(group="stock", sector="Banks", window=5)
    assert len(res["strongest"]) == 5  # 6 mã đủ thanh khoản (bỏ ILL), lấy 5
    assert "ILL" not in res["strongest"]
    keys = {it["key"] for it in res["items"]}
    assert set(res["strongest"]) <= keys  # mã ngoài ngành đang chọn vẫn được thêm vào
    for it in res["items"]:
        assert it.get("strong_rank") == (res["strongest"].index(it["key"]) + 1 if it["key"] in res["strongest"] else None)
        assert it.get("extra", False) == (it["sector"] != "Banks")
    assert _service().compute()["strongest"] == []  # chế độ Nhóm ngành không cần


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
    assert fake.calls[-1] == {"group": "sector", "sector": None, "tf": "D", "window": 14, "tail": 10, "limit": 20}
    c.get("/api/rrg?group=stock&sector=%20Banks%20&tf=W&window=999&tail=0&limit=100")
    assert fake.calls[-1] == {"group": "stock", "sector": "Banks", "tf": "W", "window": 60, "tail": 1, "limit": 40}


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
    # Thanh kéo đuôi 1-20 và độ dày nét, danh sách lọc nhóm ngành bên phải.
    assert 'id="rrg-tail" min="1" max="20"' in html
    assert 'id="rrg-width"' in html and 'id="rrg-list"' in html
    assert 'class="tab active">RRG ngành' in html.replace("\n", "")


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
    assert fake.calls[0] == {"group": "sector", "sector": None, "tf": "W", "window": 14, "tail": 5, "limit": 20}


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
