"""Test bộ lọc nhiều điều kiện: công thức Python (khớp bản JS), danh mục tiêu chí, engine trên kho SQLite tạm, ghép giá trong
phiên (VPS giả) và các route /api/filter*. Không gọi mạng, không đụng database thật."""

import math
from datetime import date, datetime, timedelta, timezone

import pytest

from app import create_app, db
from app.config import Config
from app.models import Candle, ForeignFlow, Fundamental, Symbol
from app.services import filters
from app.services import indicators as ind
from app.services.filter_criteria import CRITERIA, PRESETS, Series, public_catalog
from app.services.filters import FilterData
from app.services.history import HistoryError
from app.services.vps import VpsError, bar_fields

VN = timezone(timedelta(hours=7))


# ---------- Công thức: khớp bản JS ----------
def js_candles(n=300, seed=11):
    """Cùng bộ sinh nến với script đối chiếu JS (LCG 16807): giá trị mốc dưới đây lấy từ chính các file trong
    app/static/js/indicators/ chạy bằng Node ngày 25/12/2026."""
    s = seed

    def rnd():
        nonlocal s
        s = (s * 16807) % 2147483647
        return s / 2147483647

    out, price = [], 25000.0
    for i in range(n):
        o = price
        price = max(1000.0, price + (rnd() - 0.5) * 800)
        h = max(o, price) + rnd() * 300
        l = min(o, price) - rnd() * 300
        out.append((1700000000 + i * 86400, o, h, l, price, math.floor(rnd() * 1e6 + 0.5)))
    return out


@pytest.fixture(scope="module")
def ohlcv():
    cs = js_candles()
    return [list(col) for col in zip(*cs)]


def test_js_generator_matches(ohlcv):
    t, o, h, l, c, v = ohlcv
    assert h[0] == pytest.approx(25134.07470087245) and c[0] == pytest.approx(24600.068872049484) and v[0] == 45151
    assert c[-1] == pytest.approx(31898.594000795212) and v[-1] == 662886


def test_indicators_match_js_reference(ohlcv):
    t, o, h, l, c, v = ohlcv
    approx = lambda x: pytest.approx(x, rel=1e-9)  # noqa: E731
    assert ind.rsi(c, 14)[-1] == approx(55.36456531374338)
    assert ind.ema(c, 20)[-1] == approx(31586.925752370924)
    m, s, _ = ind.macd(c)
    assert (m[-1], s[-1]) == (approx(11.702545711512357), approx(9.848862707950767))
    assert ind.bollinger(c)[1][-1] == approx(32304.44172584067)
    assert ind.mfi(h, l, c, v)[-1] == approx(75.32896651112304)
    dip, _, dx, _ = ind.dmi(h, l, c)
    assert (dip[-1], dx[-1]) == (approx(18.04491189654638), approx(0.315488175775637))
    assert ind.aroon(h, l)[0][-1] == approx(42.857142857142854) and ind.aroon(h, l)[1][-1] == approx(78.57142857142857)
    line, trend = ind.supertrend(h, l, c, 10, 3)
    assert trend[-1] == 1 and line[-1] == approx(30847.52042313657)
    assert ind.vortex(h, l, c)[0][-1] == approx(1.0296525611221425)
    assert ind.rvgi(o, h, l, c)[0][-1] == approx(-0.06622387895390167)
    assert ind.psy(c)[-1] == approx(58.333333333333336)
    assert ind.ulcer(c)[-1] == approx(2.1213660063849455)
    tk, kj, a, b = ind.ichimoku(h, l)
    assert (tk[-1], kj[-1]) == (approx(31730.624327636626), approx(31674.002004030175))
    assert (a[-1], b[-1]) == (approx(31242.658427913062), approx(31988.909012213793))  # mây tại phiên cuối = Senkou 26 phiên trước


def test_window_helpers():
    assert ind.highest([3, 1, 4, 1, 5, 9, 2], 3) == [None, None, 4, 4, 5, 9, 9]
    assert ind.lowest([3, 1, 4, 1, 5, 9, 2], 3) == [None, None, 1, 1, 1, 1, 2]
    assert ind.window_sum([1, 2, None, 4, 5, 6], 2) == [None, 3, None, None, 9, 11]
    zeros = [5.3, 0.1, 0.0, 0.0, 0.0, 0.0]
    assert ind.window_sum(zeros, 3)[-1] == 0  # cửa sổ toàn số 0 phải ra đúng 0 dù cộng trừ số lẻ trước đó
    assert ind.sma([None, None, 1, 2, 3], 2) == [None, None, None, 1.5, 2.5]  # bắt đầu từ giá trị hợp lệ đầu tiên


def test_new_indicators_hand_values():
    # OBV: +KL phiên tăng, −KL phiên giảm, giữ nguyên phiên đứng giá
    assert ind.obv([10, 11, 11, 10, 12], [100, 200, 300, 400, 500]) == [0, 200, 200, -200, 300]
    # CMF 2 phiên: hệ số (đóng gần cao = +1, gần thấp = −1)
    assert ind.cmf([10, 10], [8, 8], [10, 8], [100, 300], 2)[-1] == pytest.approx((100 - 300) / 400)
    # Stochastic: đóng ở đỉnh biên độ -> %K thô 100; đi ngang -> 50
    k, d = ind.stochastic([10] * 5, [10] * 5, [10] * 5, 3, 1, 1)
    assert k[-1] == 50 and d[-1] == 50
    k, _ = ind.stochastic([1, 2, 3, 4], [0, 1, 2, 3], [1, 2, 3, 4], 3, 1, 1)
    assert k[-1] == 100


def test_crossed_within():
    a = [1, 1, 3, 3, 3]
    assert ind.crossed_within(a, 2, 3, up=True) == 2  # cắt lên ở phiên thứ 3 từ cuối
    assert ind.crossed_within(a, 2, 2, up=True) is None
    assert ind.crossed_within([3, 1], [2, 2], 1, up=False) == 0


def test_vps_bar_fields_units():
    row = {"sym": "FPT", "lastPrice": 45.95, "openPrice": "45.7", "highPrice": "46.5", "lowPrice": "45.7", "r": 45.5, "lot": 127130,
           "fBValue": "2.4468146E7", "fSValue": "2711685.0"}
    bar = bar_fields(row)
    assert bar["open"] == 45700 and bar["close"] == 45950 and bar["high"] == 46500 and bar["ref"] == 45500
    assert bar["volume"] == 1_271_300  # lô 10 cổ phiếu
    assert bar["foreign_net"] == pytest.approx((24468146 - 2711685) * 1000)
    assert bar_fields({"sym": "XYZ", "lastPrice": 0, "lot": 0}) is None  # chưa khớp lệnh


# ---------- Danh mục ----------
def test_catalog_every_criterion_and_preset_is_valid():
    cat = public_catalog()
    sections = {(g["id"], s["id"]) for g in cat["groups"] for s in g["sections"]}
    for c in cat["criteria"]:
        assert (c["group"], c["section"]) in sections, c["id"]
        assert c["label"] and c["desc"]
        filters.normalize_condition({"id": c["id"]})  # tham số mặc định phải hợp lệ
    for p in PRESETS:
        spec = filters.normalize_spec({"preset": p["id"]})
        assert spec["name"] == p["name"]
    groups = {c["group"] for c in cat["criteria"]}
    assert groups == {"technical", "fundamental", "flow"}


def test_tested_presets_carry_measured_results():
    """Bộ lọc nhóm "Đã backtest" và trang Tín hiệu phải có số đo ở cả hai giai đoạn, lời sau phí và hơn mua mọi mã cùng ngày."""
    from app.services.signals import TESTED_PRESETS
    shown = {p["id"]: p["backtest"] for p in public_catalog()["presets"]}
    tested = [p["id"] for p in PRESETS if p["category"] == "Đã backtest"]
    assert tested == [p for p, _ in TESTED_PRESETS]
    for pid in tested:
        assert [r["period"] for r in shown[pid]] == ["2018–2022", "2023–2026"]
        assert all(r["avg"] > 0 and r["excess"] > 0 and r["pf"] > 1 and r["trades"] >= 500 for r in shown[pid]), pid
    assert shown["quality"] is None and shown["foreign_buy"] is None  # cơ bản, khối ngoại: không đo được


def test_normalize_spec_errors_and_clamping():
    with pytest.raises(ValueError, match="Tiêu chí không có"):
        filters.normalize_spec({"conditions": [{"id": "khong_co"}]})
    with pytest.raises(ValueError, match="Chưa có điều kiện"):
        filters.normalize_spec({"conditions": []})
    with pytest.raises(ValueError, match="Từ"):
        filters.normalize_spec({"conditions": [{"id": "rsi_range", "params": {"min": 80, "max": 20}}]})
    with pytest.raises(ValueError, match="MA ngắn"):
        filters.normalize_spec({"conditions": [{"id": "ma_cross", "params": {"short": 50, "long": 20}}]})
    with pytest.raises(ValueError, match="không hợp lệ"):
        filters.normalize_spec({"conditions": [{"id": "price_vs_ma", "params": {"position": "giua"}}]})
    with pytest.raises(ValueError, match="logic"):
        filters.normalize_spec({"conditions": [{"id": "rsi_range"}], "logic": "xor"})
    with pytest.raises(ValueError, match="Sàn"):
        filters.normalize_spec({"conditions": [{"id": "rsi_range"}], "exchanges": ["NYSE"]})
    with pytest.raises(ValueError, match="Tối đa"):
        filters.normalize_spec({"conditions": [{"id": "rsi_range"}] * 13})
    with pytest.raises(ValueError, match="mẫu"):
        filters.normalize_spec({"preset": "khong_co"})
    spec = filters.normalize_spec({"conditions": [{"id": "rsi_range", "params": {"period": 9999, "min": None}}], "logic": "min",
                                   "min_match": 9})
    assert spec["conditions"][0]["params"] == {"period": 50, "min": None, "max": 70}  # kẹp vào khoảng, trống = không giới hạn
    assert spec["min_match"] == 1 and spec["exchanges"] == ["HOSE", "HNX", "UPCOM"]
    # Mẫu: chỉ nhận thêm sàn, nhóm ngành, giới hạn; điều kiện và logic giữ của mẫu
    s = filters.normalize_spec({"preset": "group_trade", "logic": "all", "exchanges": ["HOSE"]})
    assert s["logic"] == "min" and s["exchanges"] == ["HOSE"]
    assert "Thỏa ít nhất 4/6" in filters.describe(s)


# ---------- Engine trên kho tạm ----------
N = 300
DAY = 86400
LAST_DAY = date(2026, 12, 24)  # thứ Năm; phiên "hôm nay" của test giá trong phiên là thứ Sáu 25/12


def _days(n=N, last=LAST_DAY):
    out, d = [], last
    while len(out) < n:
        if d.weekday() < 5:
            out.append(int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp()))
        d -= timedelta(days=1)
    return out[::-1]


TIMES = _days()


def _bars(kind):
    """Nến tổng hợp: breakout (đi ngang rồi phiên cuối phá đỉnh kèm KL gấp 3), down (giảm đều), flat (đi ngang)."""
    out = []
    for i, t in enumerate(TIMES):
        wave = math.sin(i / 3) * 150
        if kind == "breakout":
            c = 20000 + i * 10 + wave if i < N - 1 else 20000 + i * 10 + 1500
            v = 300_000 if i < N - 1 else 1_000_000
        elif kind == "down":
            c, v = 40000 - i * 60 + wave, 200_000
        else:
            c, v = 15000 + wave, 150_000
        o = out[-1][4] if out else c
        out.append((t, o, max(o, c) + 50, min(o, c) - 50, c, v))
    return out


UNIVERSE = [
    ("HOSE:AAA", "AAA", "HOSE", "Ngân hàng", "breakout", {"roe": 20, "pe": 8, "pb": 1.0}),
    ("HOSE:BBB", "BBB", "HOSE", "Ngân hàng", "down", {"roe": 5, "pe": 30, "pb": 3.0}),
    ("HNX:CCC", "CCC", "HNX", "Thép", "flat", {"roe": 25, "pe": 6, "pb": 0.8}),
]


class FakeHistory:
    """VNDirect giả cho nến VN-Index: tăng đều 2 điểm mỗi phiên trên cùng các phiên của kho (bỏ phiên cuối nếu skip_last)."""

    def __init__(self, error=None, skip_last=False):
        self.calls, self.error, self.skip_last = [], error, skip_last

    def candles(self, symbol, resolution, start=None, is_index=False, **kw):
        self.calls.append((symbol, resolution, start, is_index))
        if self.error:
            raise HistoryError(self.error)
        times = TIMES[:-1] if self.skip_last else TIMES
        return {"candles": [{"time": t, "close": 1000 + i * 2.0} for i, t in enumerate(times)]}


@pytest.fixture
def app(tmp_path):
    cfg = type("TestConfig", (Config,), {
        "DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "filters.db"), "VPS_ENABLED": False, "DNSE_API_KEY": "",
    })
    app = create_app(cfg)
    app.config["TESTING"] = True
    app.extensions["history"] = FakeHistory()  # tiêu chí so với VN-Index: không gọi VNDirect thật
    with app.app_context():
        db.create_all()
        for ticker, sym, exch, group, kind, fund in UNIVERSE:
            db.session.add(Symbol(ticker=ticker, symbol=sym, exchange=exch, type="stock", name=f"Công ty {sym}", group_name=group))
            db.session.add(Fundamental(ticker=ticker, **fund))
            for t, o, h, l, c, v in _bars(kind):
                db.session.add(Candle(symbol=sym, time=t, open=o, high=h, low=l, close=c, volume=v))
        db.session.add(Symbol(ticker="HOSE:E1VFVN30", symbol="E1VFVN30", exchange="HOSE", type="etf", name="ETF"))
        db.session.commit()
        yield app


def test_run_breakout_with_volume(app):
    res = filters.run({"preset": "breakout_volume"}, live=False)
    assert [it["symbol"] for it in res["items"]] == ["AAA"]
    it = res["items"][0]
    assert it["score"] == it["total"] == 3 and it["close"] == pytest.approx(20000 + (N - 1) * 10 + 1500)
    assert "Vượt đỉnh 20 phiên" in it["checks"][0]["text"]
    assert it["support"] and it["support"] < it["close"]
    assert it["resistance"] == pytest.approx(it["close"] + 50)  # vừa phá đỉnh: kháng cự gần nhất là giá cao của chính phiên này
    assert res["scanned"] == 3  # ETF không nằm trong danh sách xét
    assert res["live"]["used"] is False and res["store_time"] == TIMES[-1]


def test_logic_required_exchanges_groups(app):
    conds = [{"id": "roe", "params": {"min": 15}}, {"id": "breakout_high", "params": {"n": 20}}]
    names = lambda r: sorted(it["symbol"] for it in r["items"])  # noqa: E731
    assert names(filters.run({"conditions": conds, "logic": "all"}, live=False)) == ["AAA"]
    assert names(filters.run({"conditions": conds, "logic": "any"}, live=False)) == ["AAA", "CCC"]
    req = [conds[0], {**conds[1], "required": True}]
    assert names(filters.run({"conditions": req, "logic": "any"}, live=False)) == ["AAA"]
    assert names(filters.run({"conditions": conds, "logic": "any", "exchanges": ["HNX"]}, live=False)) == ["CCC"]
    assert names(filters.run({"conditions": conds, "logic": "any", "groups": ["Thép"]}, live=False)) == ["CCC"]
    res = filters.run({"conditions": conds, "logic": "any"}, live=False)
    assert res["items"][0]["symbol"] == "AAA"  # điểm cao xếp trước


def test_valuation_vs_sector_needs_peers(app):
    res = filters.run({"conditions": [{"id": "valuation_vs_sector", "params": {"metric": "pe", "max": 1}}]}, live=False)
    assert res["items"] == []  # mỗi nhóm có dưới 5 mã: không so được
    s = Series("X", [0], [1], [1], [1], [1], [1])
    ctx = {"group": "Ngân hàng", "sector_median": {"pe": {"Ngân hàng": 10.0}}}
    ok, value, text = CRITERIA["valuation_vs_sector"]["test"](s, {"pe": 8}, {"metric": "pe", "max": 1}, ctx)
    assert ok and value == pytest.approx(0.8) and "trung vị ngành" in text


def test_every_criterion_runs_without_error(app):
    for cid in CRITERIA:
        res = filters.run({"conditions": [{"id": cid}], "logic": "all"}, live=False, track={"AAA", "BBB", "CCC"})
        assert not any("lỗi" in w for w in res["warnings"]), (cid, res["warnings"])
        for info in res["tracked"].values():
            assert info["checks"][0]["text"] != "Lỗi khi tính", cid


def test_track_reports_failing_symbols(app):
    res = filters.run({"preset": "breakout_volume"}, live=False, track={"BBB"})
    assert res["tracked"]["BBB"]["passed"] is False
    assert all(ch is not None for ch in res["tracked"]["BBB"]["checks"])  # mã theo dõi: tính đủ điều kiện để ghi lý do


def test_empty_store_raises_lookup(tmp_path):
    cfg = type("C", (Config,), {"DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "e.db"), "VPS_ENABLED": False, "DNSE_API_KEY": ""})
    app = create_app(cfg)
    with app.app_context():
        db.create_all()
        with pytest.raises(LookupError):
            filters.run({"preset": "quality"}, live=False)
        resp = app.test_client().post("/api/filter/run", json={"preset": "quality", "live": False})
        assert resp.status_code == 503


def test_tails_cache_reloads_when_store_changes(app):
    fd = app.extensions["filter_data"]
    data1, t1 = fd.tails()
    assert fd.tails()[0] is data1  # cùng mốc kho: dùng lại
    nxt = TIMES[-1] + DAY
    db.session.add(Candle(symbol="CCC", time=nxt, open=1, high=1, low=1, close=1, volume=1))
    db.session.commit()
    data2, t2 = fd.tails()
    assert data2 is not data1 and t2 == nxt


# ---------- Giá trong phiên (VPS giả) ----------
class FakeVps:
    def __init__(self, bars=None, error=None):
        self.bars, self.error, self.calls = bars or {}, error, 0

    def market_bars(self, symbols):
        self.calls += 1
        if self.error:
            raise VpsError(self.error)
        return self.bars


def _live_bar(sym, close, volume, ref, foreign=None, open_=None):
    return {"symbol": sym, "open": open_ or close, "high": close + 100, "low": close - 100, "close": close, "volume": volume,
            "ref": ref, "foreign_net": foreign}


FRIDAY_10 = datetime(2026, 12, 25, 10, 0, tzinfo=VN)  # đã qua 60 / 255 phút khớp lệnh


def _last_close(sym):
    return {s: b for s, b in ((u[1], _bars(u[4])) for u in UNIVERSE)}[sym][-1][4]


def test_live_bar_merged_with_projected_volume(app):
    aaa_close = _last_close("AAA")
    vps = FakeVps({
        "AAA": _live_bar("AAA", aaa_close * 1.03, 100_000, aaa_close, foreign=5e9),
        "BBB": _live_bar("BBB", 1000, 10, _last_close("BBB") * 1.5),  # tham chiếu lệch kho 50%: kho chưa điều chỉnh, không ghép
    })
    app.extensions["filter_data"] = FilterData(vps=vps)
    spec = {"conditions": [{"id": "volume_spike", "params": {"n": 20, "ratio": 1}}, {"id": "foreign_net", "params": {"min": 3}}]}
    res = filters.run(spec, live="auto", now=FRIDAY_10)
    assert res["live"]["used"] and res["live"]["merged"] == 1 and res["live"]["partial"]
    it = res["items"][0]
    assert it["symbol"] == "AAA" and it["live"] and it["close"] == pytest.approx(aaa_close * 1.03)
    fraction = 60 / 255
    assert it["checks"][0]["value"] == pytest.approx(100_000 / fraction / ((300_000 * 19 + 1_000_000) / 20), rel=1e-3)
    assert "ước tính cả phiên" in it["checks"][0]["text"]
    assert it["checks"][1]["value"] == pytest.approx(5.0)
    assert any("tham chiếu VPS lệch" in w for w in res["warnings"])
    # Lần lọc sau trong LIVE_TTL dùng lại giá đã lấy
    filters.run(spec, live="auto", now=FRIDAY_10)
    assert vps.calls == 1


def test_live_skipped_when_vps_repeats_last_session(app):
    bars = {}
    for _, sym, _, _, kind, _ in UNIVERSE:
        t, o, h, l, c, v = _bars(kind)[-1]
        bars[sym] = _live_bar(sym, c, v, c)  # ngày nghỉ: VPS còn nguyên phiên cuối trong kho
    app.extensions["filter_data"] = FilterData(vps=FakeVps(bars))
    res = filters.run({"conditions": [{"id": "price_range", "params": {"min": 0}}]}, live="auto", now=FRIDAY_10)
    assert not res["live"]["used"] and "trùng phiên cuối" in res["live"]["note"]
    assert all(not it["live"] for it in res["items"])


def test_live_off_hours_store_has_today_and_errors(app):
    vps = FakeVps({"AAA": _live_bar("AAA", 1, 1, 1)})
    app.extensions["filter_data"] = FilterData(vps=vps)
    spec = {"conditions": [{"id": "price_range", "params": {"min": 0}}]}
    sat = datetime(2026, 12, 26, 10, 0, tzinfo=VN)
    assert filters.run(spec, live="auto", now=sat)["live"]["used"] is False and vps.calls == 0  # thứ Bảy: không hỏi VPS
    thu = datetime(2026, 12, 24, 16, 0, tzinfo=VN)  # kho đã có nến 24/12
    assert "Kho đã có nến hôm nay" in filters.run(spec, live=True, now=thu)["live"]["note"]
    app.extensions["filter_data"] = FilterData(vps=FakeVps(error="hết thời gian chờ"))
    res = filters.run(spec, live="auto", now=FRIDAY_10)
    assert res["live"]["error"] and any("Không lấy được giá trong phiên" in w for w in res["warnings"])
    assert res["count"] == 3  # vẫn lọc trên nến cuối ngày


def test_session_fraction():
    at = lambda h, m: datetime(2026, 12, 25, h, m, tzinfo=VN)  # noqa: E731
    assert filters.session_fraction(at(9, 0)) == 0
    assert filters.session_fraction(at(11, 30)) == pytest.approx(150 / 255)
    assert filters.session_fraction(at(12, 15)) == pytest.approx(150 / 255)  # nghỉ trưa
    assert filters.session_fraction(at(14, 50)) == 1


# ---------- Route ----------
def test_filter_routes(app):
    c = app.test_client()
    cat = c.get("/api/filter/catalog").get_json()
    assert {g["id"] for g in cat["groups"]} == {"technical", "fundamental", "flow"}
    assert "test" not in cat["criteria"][0] and cat["presets"] and "Ngân hàng" in cat["sectors"]
    r = c.post("/api/filter/run", json={"preset": "breakout_volume", "live": False})
    assert r.status_code == 200 and r.get_json()["items"][0]["ticker"] == "HOSE:AAA"
    assert c.post("/api/filter/run", json={"conditions": [{"id": "x"}]}).status_code == 400
    assert c.post("/api/filter/run", json={"preset": "quality", "live": "maybe"}).status_code == 400
    assert c.post("/api/filter/run", data="x").status_code == 400  # không phải JSON
    legacy = c.get("/api/filter?type=price_cross_sma&period=20&direction=up")
    assert legacy.status_code == 200 and "items" in legacy.get_json()
    assert c.get("/api/filter?type=khac").status_code == 400
    one = c.get("/api/filter/symbol/HOSE:AAA").get_json()  # mục Tín hiệu của trang biểu đồ
    assert [p["id"] for p in one["tested"]] == ["bt_dry_base", "bt_leader", "bt_money", "bt_band"]
    assert all(len(p["checks"]) >= 4 and p["passed"] == all(ch["ok"] for ch in p["checks"]) for p in one["tested"])
    assert "breakout_volume" in [p["id"] for p in one["others"]] and "itp_exit" not in [p["id"] for p in one["others"]]
    assert one["basis"].startswith("Xét trên nến phiên")
    assert c.get("/api/filter/symbol/HOSE:ZZZ").status_code == 400  # kho không có mã này
    assert c.get("/filter").status_code == 200


# ---------- Tiêu chí thêm 26/12/2026: so với VN-Index, xếp hạng RS, khối ngoại, Bạch tuộc, bảng chỉ báo của nhóm ----------
ALL3 = {"AAA", "BBB", "CCC"}


def test_wma_and_ma_kinds():
    assert ind.wma([1, 2, 3, 4, 5], 3) == [None, None, pytest.approx(14 / 6), pytest.approx(20 / 6), pytest.approx(26 / 6)]
    vals = [float(x % 7 + x) for x in range(40)]
    brute = [None] * 4 + [sum(vals[i - 4 + k] * (k + 1) for k in range(5)) / 15 for i in range(4, 40)]
    assert ind.wma(vals, 5)[4:] == pytest.approx(brute[4:])  # trượt O(n) phải ra đúng như tính lại từng cửa sổ
    assert ind.ma(vals, 5, "WMA") == ind.wma(vals, 5) and ind.ma(vals, 5, "RMA") == ind.rma(vals, 5)


def test_correlation_hand_values():
    x = [1.0, 2, 3, 4, 5, 6]
    assert ind.correlation(x, [2.0, 4, 6, 8, 10, 12], 3)[-1] == pytest.approx(1)
    assert ind.correlation(x, [6.0, 5, 4, 3, 2, 1], 3)[-1] == pytest.approx(-1)
    assert ind.correlation(x, [1.0, 2, None, 4, 5, 6], 3)[2:5] == [None, None, None]  # cửa sổ có phiên thiếu: để trống


def test_bachtuoc_matches_amibroker_fixture():
    """Cùng số với bachtuoc.js và ảnh AmiBroker người dùng gửi 24/12/2026 (VN30 tuần, dữ liệu DNSE)."""
    import json
    import os

    path = os.path.join(os.path.dirname(__file__), "js", "fixtures", "vn30-tuan-dnse.json")
    with open(path, encoding="utf-8") as f:
        bars = json.load(f)["bars"]
    t, o, h, l, c = (list(col) for col in zip(*bars))
    out = ind.bachtuoc(o, h, l, c)
    assert abs(out["outer"][-1]) == pytest.approx(1.33189, abs=1e-5)
    assert out["inner"][-1] == pytest.approx(0.04052, abs=1e-5)
    flat = ind.bachtuoc(*([[100.0] * 60] * 4))
    assert all(v is None for v in flat["inner"] + flat["outer"])  # đi ngang (chia cho 0): để trống, không ra 0


def test_rs_index_and_correlation_use_vnindex(app):
    hist = app.extensions["history"]
    res = filters.run({"conditions": [{"id": "rs_index", "params": {"n": 20, "min": 0}}]}, live=False, track=ALL3)
    tr = res["tracked"]
    assert tr["AAA"]["passed"] and not tr["BBB"]["passed"]
    assert tr["AAA"]["checks"][0]["value"] > 0 > tr["BBB"]["checks"][0]["value"]
    assert "VN-Index" in tr["AAA"]["checks"][0]["text"]
    assert hist.calls[0][0] == "VNINDEX" and hist.calls[0][1] == "D" and hist.calls[0][3] is True
    corr = filters.run({"conditions": [{"id": "correlation", "params": {"period": 20, "min": -1}}]}, live=False, track=ALL3)
    assert all(-1 <= info["checks"][0]["value"] <= 1 for info in corr["tracked"].values())
    assert len(hist.calls) == 1  # lần lọc thứ hai dùng lại nến VN-Index đã giữ


def test_rs_index_pairs_by_common_date(app):
    """Nguồn chưa có VN-Index phiên cuối: so tới phiên chung gần nhất và ghi rõ, không so giá hôm nay với chỉ số hôm qua."""
    app.extensions["history"] = FakeHistory(skip_last=True)
    res = filters.run({"conditions": [{"id": "rs_index", "params": {"n": 20, "min": None}}]}, live=False, track=ALL3)
    assert "(tới phiên 23/12)" in res["tracked"]["AAA"]["checks"][0]["text"]


def test_index_error_is_warning(app):
    app.extensions["history"] = FakeHistory(error="hết giờ")
    res = filters.run({"conditions": [{"id": "rs_index"}]}, live=False, track=ALL3)
    assert res["items"] == [] and any("VN-Index" in w and "hết giờ" in w for w in res["warnings"])
    assert res["tracked"]["AAA"]["checks"][0] == {"ok": None, "value": None, "text": "Không lấy được nến VN-Index"}


def test_rs_rank_percentile(app):
    res = filters.run({"conditions": [{"id": "rs_rank", "params": {"min": 1}}]}, live=False, track=ALL3)
    rank = {sym: info["checks"][0]["value"] for sym, info in res["tracked"].items()}
    assert rank["AAA"] == 99 and rank["BBB"] == 1 and 1 < rank["CCC"] < 99
    assert [it["symbol"] for it in filters.run({"conditions": [{"id": "rs_rank", "params": {"min": 80}}]}, live=False)["items"]] == ["AAA"]


def _foreign(app, sym, nets, total=1_000_000, left=20_000):
    with app.app_context():
        for t, net in zip(TIMES[-len(nets):], nets):
            db.session.add(ForeignFlow(symbol=sym, time=t, buy_value=max(net, 0), sell_value=max(-net, 0), net_value=net,
                                       total_room=total, current_room=left))
        db.session.commit()


def test_foreign_criteria_from_store(app):
    _foreign(app, "AAA", [-1e9, 2e9, 3e9, 1.5e9, 4e9])
    _foreign(app, "BBB", [-2e9] * 5, left=500_000)
    run = lambda cid, **p: filters.run({"conditions": [{"id": cid, "params": p}]}, live=False, track=ALL3)  # noqa: E731
    res = run("foreign_net_n", n=4, min=10)
    assert res["tracked"]["AAA"]["passed"] and res["tracked"]["AAA"]["checks"][0]["value"] == pytest.approx(10.5)
    assert not res["tracked"]["BBB"]["passed"]
    assert "Chưa có khối ngoại phiên" in res["tracked"]["CCC"]["checks"][0]["text"]
    assert run("foreign_net_n", direction="sell", n=5, min=10)["tracked"]["BBB"]["passed"]
    streak = run("foreign_streak", min=4)["tracked"]
    assert streak["AAA"]["checks"][0]["value"] == 4 and streak["AAA"]["passed"]  # phiên đầu bán ròng: chuỗi dừng ở 4
    room = run("foreign_room", max=5)["tracked"]
    assert room["AAA"]["passed"] and room["AAA"]["checks"][0]["value"] == pytest.approx(2)
    assert not room["BBB"]["passed"] and room["BBB"]["checks"][0]["value"] == pytest.approx(50)
    assert not any("refresh-foreign" in w for w in res["warnings"])


def test_foreign_missing_warns(app):
    res = filters.run({"conditions": [{"id": "foreign_streak"}]}, live=False)
    assert res["items"] == [] and any("refresh-foreign" in w for w in res["warnings"])


def test_foreign_own_needs_shares(app):
    _foreign(app, "AAA", [1e9], total=4_900_000, left=900_000)
    with app.app_context():
        db.session.get(Fundamental, "HOSE:AAA").shares_outstanding = 10_000_000
        db.session.commit()
    res = filters.run({"conditions": [{"id": "foreign_own", "params": {"min": 30}}]}, live=False, track=ALL3)
    assert res["tracked"]["AAA"]["passed"] and res["tracked"]["AAA"]["checks"][0]["value"] == pytest.approx(40)
    assert res["tracked"]["BBB"]["checks"][0]["ok"] is None  # chưa có room


def test_perf_ceiling_and_new_fundamentals_on_series():
    t = TIMES[-30:]
    c = [10000.0] * 28 + [10000.0, 10700.0]
    s = Series("X", t, c, c, [x - 10 for x in c], c, [1000] * 30)  # phiên cuối đóng cửa ở giá cao nhất
    ok, v, text = CRITERIA["perf"]["test"](s, None, {"period": "5", "min": 5, "max": None}, {})
    assert ok and v == pytest.approx(7)
    ok, v, _ = CRITERIA["ceiling_floor"]["test"](s, None, {"direction": "ceiling", "within": 1, "min": 1}, {"exchange": "HOSE"})
    assert ok  # HOSE biên độ 7%: tăng đúng 7% là trần
    ok, _, _ = CRITERIA["ceiling_floor"]["test"](s, None, {"direction": "ceiling", "within": 1, "min": 1}, {"exchange": "UPCOM"})
    assert not ok  # UPCOM biên độ 15%
    fund = {"total_debt": 30.0, "total_assets": 100.0, "float_shares": 40.0, "shares_outstanding": 100.0}
    assert CRITERIA["debt_to_assets"]["test"](s, fund, {"min": None, "max": 40}, {})[:2] == (True, pytest.approx(30))
    assert CRITERIA["free_float"]["test"](s, fund, {"min": 30, "max": None}, {})[:2] == (True, pytest.approx(40))
    assert CRITERIA["free_float"]["test"](s, {}, {"min": 30, "max": None}, {})[0] is None  # thiếu số liệu: không đạt, không lỗi


def test_indicator_map_covers_chart_groups():
    """Mọi chỉ báo trong nhóm chỉ báo của biểu đồ (groups.js) có tiêu chí ở tab Nhóm chỉ báo; tên tiêu chí, tham số trong bảng
    indicators phải có thật (tab đó điền sẵn tham số của chỉ báo vào tiêu chí)."""
    import os
    import re

    from app.services.filter_criteria import INDICATORS

    path = os.path.join(os.path.dirname(__file__), "..", "app", "static", "js", "indicators", "groups.js")
    with open(path, encoding="utf-8") as f:
        defs = set(re.findall(r'def: "([a-z-]+)"', f.read()))
    assert defs and defs <= set(INDICATORS), defs - set(INDICATORS)
    for def_id, crits in INDICATORS.items():
        for cid, mapping in crits.items():
            keys = {p["key"] for p in CRITERIA[cid]["params"]}
            assert set(mapping.values()) <= keys, (def_id, cid, mapping)
    out = public_catalog()["indicators"]  # danh sách để giữ thứ tự: tiêu chí chính của chỉ báo đứng đầu
    assert {d: dict(pairs) for d, pairs in out.items()} == INDICATORS
    assert out["ma"][0][0] == "price_vs_ma"


# ---------- Thêm 28/12/2026: Fibonacci tỷ lệ vàng, tâm lý ngược dòng (PSY + Ulcer), Ulcer, Bạch tuộc ----------
def test_fibonacci_matches_js_reference(ohlcv):
    """Mốc lấy từ app/static/js/indicators/fibonacci.js chạy bằng Node ngày 28/12/2026 trên cùng bộ nến."""
    t, o, h, l, c, v = ohlcv
    approx = lambda x: pytest.approx(x, rel=1e-12)  # noqa: E731
    w = ind.fibonacci(h, l, 120)
    assert w["up"] is False and w["a"] == (213, approx(36060.1276374702)) and w["b"] == (276, approx(30453.209911870417))
    assert w["c"] == (291, approx(32509.29627637813))
    assert w["retracement"][4] == (0.618, approx(33918.28506629108)) and w["extension"][3] == (1.618, approx(23437.30339635768))
    w = ind.fibonacci(h, l, 60)
    assert w["a"] == (252, approx(33322.87509940701)) and w["retracement"][4][1] == approx(32226.66299776803)
    assert w["extension"][3][1] == approx(27866.178002943925)
    w = ind.fibonacci(h, l, 30)
    assert w["up"] is True and w["b"] == (291, approx(32509.29627637813)) and w["c"] == (296, approx(30951.952378895123))
    assert w["retracement"][4][1] == approx(31238.634903112365) and w["extension"][3][1] == approx(34278.7001166686)
    assert ind.fibonacci([5.0] * 10, [5.0] * 10) is None  # đi ngang: đỉnh và đáy cùng một nến
    assert ind.fibonacci([1.0, 2.0, 3.0], [0.0, 1.0, 2.0])["extension"] == []  # chưa có nến sau đỉnh B


def test_fib_levels_sets_and_names():
    from app.services.filter_criteria import fib_levels

    w = {"up": True, "a": (0, 100.0), "b": (10, 200.0), "c": (15, 150.0),
         "retracement": [(r, 200 - r * 100) for r in ind.FIB_RETRACE], "extension": [(r, 150 + r * 100) for r in ind.FIB_EXTEND]}
    golden = fib_levels(w, "golden")
    assert [x[1] for x in golden] == ["thoái lui 0,618", "thoái lui 0,382", "mở rộng 0,618", "mở rộng 1,618", "mở rộng 2,618"]
    assert [x[0] for x in golden] == pytest.approx([138.2, 161.8, 211.8, 311.8, 411.8])
    assert [x[1] for x in fib_levels(w, "core")] == ["thoái lui 0,618", "thoái lui 0,5", "thoái lui 0,382"]
    names = {n: p for p, n in fib_levels(w, "all")}
    assert (names["đáy sóng"], names["đỉnh sóng"], names["mở rộng 1"]) == (100, 200, 250) and "mở rộng 1,272" in names
    down = {"up": False, "a": (0, 200.0), "b": (10, 100.0), "c": None,
            "retracement": [(r, 100 + r * 100) for r in ind.FIB_RETRACE], "extension": []}
    names = {n: p for p, n in fib_levels(down, "all")}
    assert (names["đáy sóng"], names["đỉnh sóng"]) == (100, 200)  # sóng giảm: tỷ lệ 0 là đáy B


def fib_series(high, low, close):
    """Sóng tăng 100 (phiên 10) → 200 (phiên 25), giảm dần về 145 rồi phiên cuối (cao, thấp, đóng cửa) tự chọn."""
    c = [150.0] * 10 + [101.0] + [105 + 90 * k / 13 for k in range(14)] + [199.0] + [195 - 50 * k / 12 for k in range(13)] + [close]
    h, l = [x + 1 for x in c], [x - 1 for x in c]
    h[10], l[10], h[25], l[25], h[-1], l[-1] = 102.0, 100.0, 200.0, 198.0, high, low
    return Series("AAA", TIMES[-len(c):], c, h, l, c, [1000] * len(c))


def fib_check(s, **params):
    cond = filters.normalize_condition({"id": "fib_level", "params": {"lookback": 40, **params}})
    return CRITERIA["fib_level"]["test"](s, None, cond["params"], {})


def test_fib_level_support_resistance_states():
    s = fib_series(142.0, 138.0, 140.0)  # giá thấp 138 chạm thoái lui 0,618 = 138,2, đóng cửa 140 trên mức đó
    ok, where, text = fib_check(s, state="support_touch")
    assert ok and where == pytest.approx(60) and text.startswith("Chạm thoái lui 0,618 138, đóng cửa 140")
    assert fib_check(s, state="resistance_touch")[0] is False
    assert fib_check(s, state="near")[0] is False  # cách 1,8 ≈ 0,3 ATR > 0,25 ATR
    assert fib_check(s, state="near", tol=0.5)[0] is True
    ok, rr, _ = fib_check(s, state="reward_risk")
    assert ok and rr == pytest.approx((161.8 - 140) / (140 - 138.2))  # tới thoái lui 0,382 ÷ tới thoái lui 0,618
    assert fib_check(s, state="reward_risk", ratio=15)[0] is False
    s = fib_series(141.0, 137.0, 137.5)  # đóng cửa 137,5 thủng mức 0,618
    ok, _, text = fib_check(s, state="break_down")
    assert ok and text.startswith("Thủng thoái lui 0,618 138 (phiên cuối)")
    assert fib_check(s, state="support_touch")[0] is False


MOOD = {"psy": 12, "ulcer": 10, "low": 25, "high": 75, "level": 5, "look": 10}
PANIC = [100.0] * 30 + [100 * 0.98 ** k for k in range(1, 13)]  # 12 phiên giảm liền 2%
EUPHORIA = [100 * 1.01 ** k for k in range(40)]  # 40 phiên tăng liền 1%


def test_mood_contrarian_states():
    from app.services.filter_criteria import mood_of

    st = lambda closes, state: mood_of(closes, {**MOOD, "state": state})[0]  # noqa: E731
    assert st(PANIC, "panic") and st(PANIC, "stress") and not st(PANIC, "safe") and not st(PANIC, "normal")
    ok, psy, text = mood_of(PANIC, {**MOOD, "state": "panic"})
    assert psy == 0 and text == "PSY 12 = 0, Ulcer 10 = 13,49 (tăng)"  # 12 phiên giảm liền: không phiên nào tăng
    ease = PANIC + [PANIC[-1] * 1.01 ** k for k in range(1, 5)]
    assert st(ease, "panic_ease") and not st(ease, "panic")  # 4/12 phiên tăng = 33 > 25, Ulcer bắt đầu giảm
    assert st(EUPHORIA, "euphoria") and st(EUPHORIA, "safe") and not st(EUPHORIA, "stress")
    fade = EUPHORIA + [EUPHORIA[-1] * 0.995 ** k for k in range(1, 5)]
    assert st(fade, "euphoria_fade") and not st(fade, "euphoria")  # PSY về 67 < 75
    assert mood_of(PANIC[:5], {**MOOD, "state": "panic"})[0] is None


def test_market_mood_uses_index_and_caches():
    times = TIMES[-len(PANIC):]
    flat = [20000.0] * len(times)
    s = Series("AAA", times, flat, flat, flat, flat, [1000] * len(times))
    cond = filters.normalize_condition({"id": "market_mood", "params": {"state": "panic"}})
    ctx = {"index": dict(zip(times, PANIC))}
    ok, psy, text = CRITERIA["market_mood"]["test"](s, None, cond["params"], ctx)
    assert ok and psy == 0 and text.startswith("VN-Index: PSY 12 = 0")
    CRITERIA["market_mood"]["test"](s, None, cond["params"], ctx)
    assert len(ctx["_cache"]) == 1  # mã khác cùng phiên cuối dùng lại kết quả
    more = times + [times[-1] + 86400]  # mã đã có nến hôm nay, chỉ số chưa có: tính tới phiên chung cuối
    s2 = Series("BBB", more, flat + [1.0], flat + [1.0], flat + [1.0], flat + [1.0], [1000] * len(more))
    text = CRITERIA["market_mood"]["test"](s2, None, cond["params"], ctx)[2]
    assert text.endswith(f" (tới phiên {datetime.fromtimestamp(times[-1], timezone.utc):%d/%m})")
    assert CRITERIA["market_mood"]["test"](s, None, cond["params"], {})[0] is None  # chưa có nến VN-Index


def test_ulcer_easing_and_rising():
    def ulcer(closes, position):
        cond = filters.normalize_condition({"id": "ulcer", "params": {"position": position}})
        s = Series("AAA", TIMES[-len(closes):], closes, closes, closes, closes, [1000] * len(closes))
        return CRITERIA["ulcer"]["test"](s, None, cond["params"], {})

    drop = [100.0] * 20 + [100 * 0.97 ** k for k in range(1, 9)]  # 8 phiên giảm 3%
    assert ulcer(drop, "rising")[0] and not ulcer(drop, "easing")[0]
    back = drop + [drop[-1] * 1.03 ** k for k in range(1, 5)]  # 4 phiên hồi 3%: Ulcer qua đỉnh 14,88 rồi giảm
    ok, change, _ = ulcer(back, "easing")
    assert ok and change < 0 and not ulcer(back, "rising")[0]
    assert ulcer(back[:-1], "easing")[0] is False  # mới 3 phiên hồi: Ulcer vẫn đang tăng


def test_bachtuoc_squeeze_open_and_any_mark(monkeypatch):
    fake = {"outer": [None] * 5 + [20.0, 12.0, 6.0, 3.0, 5.0, 9.0], "rising": [0] * 5 + [-1, -1, -1, -1, 1, 1],
            "dot": [False] * 11, "column": [False] * 9 + [True, False], "inner": [None] * 11}
    monkeypatch.setattr(ind, "bachtuoc", lambda *a, **k: fake)
    c = [100.0] * 11
    s = Series("AAA", TIMES[-11:], c, c, c, c, [1000] * 11)

    def bt(**params):
        cond = filters.normalize_condition({"id": "bachtuoc", "params": params})
        return CRITERIA["bachtuoc"]["test"](s, None, cond["params"], {})

    ok, v, text = bt(state="squeeze_open")
    assert ok and v == 9.0 and "đổi sang đi lên ở 1 phiên trước" in text  # thắt về 3 (≤ 10) rồi cặp ngoài đổi sang đi lên
    assert bt(state="squeeze_open", level=2)[0] is False  # chưa thắt đủ chặt
    assert bt(state="squeeze_open", within=1)[0] is False  # đổi hướng đã 1 phiên trước, ngoài tầm 1 phiên
    ok, _, text = bt(state="any_mark")
    assert ok and text.startswith("Cột xanh (1 phiên trước)")
    assert bt(state="any_mark", within=1)[0] is False
