"""Test tâm lý thị trường và dòng tiền (services/market_mood.py, /api/home/mood, /api/home/flow): số tính tay, kho SQLite tạm,
nguồn giá chỉ số và bảng giá phiên đang chạy là bản giả, không gọi mạng."""

import math
from datetime import datetime, timezone

import pytest

from app import create_app, db
from app.config import Config
from app.models import Candle, Fundamental, Symbol
from app.services import market_mood as mm
from app.services.filters import FilterData
from app.services.history import HistoryError
from app.services.home import VN_TZ

F = mm.F


def series(n, close=lambda i: 10000.0, value=1e9, spread=0.01):
    """n phiên: (c, h, l, giá trị) với biên độ ±spread quanh giá đóng cửa."""
    c = [close(i) for i in range(n)]
    return c, [x * (1 + spread) for x in c], [x * (1 - spread) for x in c], [value] * n


def test_money_flow_uses_close_location_in_the_day_range():
    c, h, l, vals = series(25)
    c[-1], h[-1], l[-1] = 11500.0, 12000.0, 10000.0  # đóng ở 3/4 biên độ: CLV = (1.500 − 500) / 2.000 = 0,5
    row = mm.day_row(c, h, l, vals, 24)
    assert row[F["value"]] == 1e9 and row[F["mf"]] == pytest.approx(0.5e9)
    assert row[F["upv"]] == 1e9 and row[F["dnv"]] == 0 and row[F["adv"]] == 1
    flat = mm.day_row([10.0, 10.0], [10.0, 10.0], [10.0, 10.0], [1e9, 1e9], 1)
    assert flat[F["mf"]] == 0 and flat[F["upv"]] == 0 and flat[F["dnv"]] == 0  # biên độ 0: không tính tiền vào ra


def test_illiquid_stock_counts_money_but_not_breadth():
    c, h, l, vals = series(25, value=1e8)  # 100 triệu/phiên < LIQ_MIN 300 triệu
    row = mm.day_row(c, h, l, vals, 24)
    assert row[F["value"]] == 1e8 and row[F["n"]] == 0 and row[F["e20"]] == 0
    young = mm.day_row(*series(5), 4)  # chưa đủ 10 phiên
    assert young[F["n"]] == 0


def test_moving_average_flags_and_new_highs():
    c, h, l, vals = series(30, close=lambda i: 1000.0 + i)  # tăng đều: luôn trên MA20, mỗi phiên là đỉnh 20 phiên
    row = mm.day_row(c, h, l, vals, 29)
    assert (row[F["e20"]], row[F["a20"]], row[F["e50"]]) == (1, 1, 0)
    assert (row[F["h20"]], row[F["l20"]]) == (1, 0)
    c2 = c[:-1] + [900.0]
    row2 = mm.day_row(c2, [x * 1.01 for x in c2], [x * 0.99 for x in c2], vals, 29)
    assert (row2[F["a20"]], row2[F["l20"]], row2[F["dec"]]) == (0, 1, 1)


def test_members_by_cap_tier_and_vn30_basket():
    rows = [("FPT", "HOSE", 5e13), ("ABC", "HNX", 2e12), ("XYZ", "UPCOM", 5e11), ("NOC", "HOSE", None), ("ETC", "UPCOM", None)]
    m = mm.members_of(rows, {"FPT"})
    g = mm.GROUPS.index
    assert m["FPT"] == (g("VN30"), g("VNINDEX"), g("BLUECHIP"))
    assert m["ABC"] == (g("MIDCAP"),) and m["XYZ"] == (g("SMALLCAP"),) and m["NOC"] == (g("VNINDEX"),)
    assert "ETC" not in m  # UPCOM không vốn hóa: không thuộc nhóm nào
    assert mm.top_hose(rows, 1) == {"FPT"}


def test_build_days_sums_each_group_in_billions():
    t = [86400 * k for k in range(25)]
    c, h, l, _ = series(25)
    v = [1e5] * 25  # 10.000 đ × 100.000 cp = 1 tỷ/phiên
    members = {"A": (0, 1), "B": (1,)}
    days = mm.build_days([("A", t, h, l, c, v), ("B", t, h, l, c, v), ("Z", t, h, l, c, v)], members, t[20])
    assert sorted(days) == t[20:]
    cell = days[t[24]]
    assert cell[0][F["value"]] == 1.0 and cell[1][F["value"]] == 2.0  # tỷ đồng; Z không thuộc nhóm nào
    assert cell[1][F["n"]] == 2 and cell[1][F["e20"]] == 2


def test_percent_rank_and_weighted_score():
    assert mm.pct_rank([1, 2, 3, 4, 5], 4, size=5, minimum=5) == 90.0  # 4 số nhỏ hơn + nửa chính nó, trên 5
    assert mm.pct_rank([1, 1, 1], 2, size=3, minimum=3) == 50.0
    assert mm.pct_rank([1, 2], 1, size=5, minimum=3) is None
    parts = {"psy": 40, "ulcer": 60, "trend": 10, "rsi": 99, "breadth": None, "highs": 30, "flow": 99, "volume": 40, "calm": 99}
    assert mm.score_of(parts, mm.WEIGHTS["short"]) == 50.0  # chỉ PSY và Ulcer có trọng số (người dùng chọn 27/12/2026)
    assert mm.score_of({**parts, "ulcer": None}, mm.WEIGHTS["short"]) is None  # thiếu một trong hai: không có điểm


def test_psy_and_ulcer_from_hand_numbers():
    psy = mm.psy_series([10.0, 11.0, 10.0, 11.0, 12.0], 4)
    assert psy[:4] == [None] * 4 and psy[4] == 75.0  # 4 phiên gần nhất: tăng, giảm, tăng, tăng
    ui = mm.ulcer_series([100.0, 90.0, 95.0, 80.0, 100.0], 3)
    # % giảm so với đỉnh 3 phiên: phiên 2: 95 so với 100 = −5%; phiên 3: 80 so với 95 = −15,79%; phiên 4: ở đỉnh = 0%
    assert ui[:4] == [None] * 4
    assert ui[4] == pytest.approx(math.sqrt((5.0 ** 2 + (100 * 15 / 95) ** 2 + 0.0) / 3))
    assert mm.ulcer_series([float(i) for i in range(1, 10)], 3)[-1] == 0.0  # luôn lập đỉnh mới: không đau
    # ví dụ trong docs/cong-thuc-chi-bao-ky-thuat.md mục 16: N = 5, r của 5 phiên cuối 0, −2, −4, −4, −2 -> √(40 ÷ 5)
    doc = mm.ulcer_series([100.0] * 5 + [98.0, 96.0, 96.0, 98.0], 5)
    assert doc[-1] == pytest.approx(2.8284, abs=1e-4)


def test_rsi_and_volatility_helpers():
    assert mm.rsi_series([float(i) for i in range(20)], 14)[-1] == 100.0
    rsi = mm.rsi_series([1.0, 2.0, 1.0, 2.0, 1.0, 2.0], 2)
    assert rsi[:2] == [None, None] and rsi[2] == pytest.approx(50.0)
    std = mm.std_series([100.0, 110.0, 99.0, 108.9], 3)
    rets = [math.log(110 / 100), math.log(99 / 110), math.log(108.9 / 99)]
    mean = sum(rets) / 3
    assert std[3] == pytest.approx(math.sqrt(sum((r - mean) ** 2 for r in rets) / 2))


def test_frame_parts_from_hand_numbers():
    n = 160  # Ulcer 10 phiên có số từ phiên 18 (trung hạn 50: phiên 98), cần thêm 120 phiên để xếp hạng
    row = [0] * mm.NF
    row[F["e20"]], row[F["a20"]] = 10, 7  # 70% trên MA20
    row[F["upv"]], row[F["dnv"]] = 3.0, 1.0  # giá trị mua lên 75%
    row[F["h20"]], row[F["l20"]] = 1, 1  # đỉnh mới bằng đáy mới: 50
    row[F["value"]], row[F["mf"]] = 10.0, 1.0
    closes = [1000 + 30 * math.sin(i / 5) for i in range(n)]
    out = mm.frame_series([row] * n, closes, "short", [n - 1])[0]
    p = out["parts"]
    assert p["breadth"] == 70.0 and p["volume"] == 75.0 and p["highs"] == 50.0
    assert p["flow"] == 50.0  # CMF không đổi: mọi phiên bằng nhau, xếp hạng giữa
    assert all(p[k] is not None for k in ("trend", "rsi", "calm", "psy", "ulcer"))
    assert out["score"] == pytest.approx((p["psy"] + p["ulcer"]) / 2)


def test_zone_trend_and_cumulative():
    assert mm.zone_of(mm.ZONES["short"][0], "short") == "fear"
    assert mm.zone_of(mm.ZONES["short"][1], "short") == "greed"
    assert mm.zone_of(50, "mid") == "neutral" and mm.zone_of(None, "mid") is None
    assert mm.trend_of(1.9) == "flat" and mm.trend_of(2.5) == "up" and mm.trend_of(-3) == "down" and mm.trend_of(None) is None
    assert mm.cumulative([1, 2, 3, 4], [1.0, 2.0, None, 4.0], 2, 4) == [[2, 2.0], [3, 2.0], [4, 6.0]]


# ---------- Dịch vụ với kho SQLite tạm ----------
DAYS = 300
T0 = int(datetime(2025, 9, 1, tzinfo=timezone.utc).timestamp())
STOCKS = [("S1", "HOSE", 2e13), ("S2", "HOSE", 1.5e13), ("S3", "HOSE", 1.2e13), ("S4", "HOSE", 5e12), ("S5", "HOSE", 3e12),
          ("S6", "HOSE", 2e12), ("U1", "UPCOM", 5e11)]


def price(k, i):
    return 10000.0 * (1 + 0.1 * math.sin(i / 7 + k))


class FakeHistory:
    def __init__(self, days=DAYS, members_fail=True):
        self.days, self.members_fail = days, members_fail

    def index_members(self, code):
        if self.members_fail:
            raise HistoryError("VNDirect lỗi")
        return []

    def candles(self, code, resolution="D", start=None, end=None, *, is_index=False, adjusted=True):
        out = []
        for i in range(self.days):
            c = 1000 + 50 * math.sin(i / 9)
            out.append({"time": T0 + i * 86400, "open": c, "high": c + 5, "low": c - 5, "close": c, "volume": 1})
        return {"candles": out}


class FakeHome:
    def __init__(self, session):
        self.session = session

    def session_stocks(self):
        stocks = [{"symbol": s, "price": price(k, DAYS) * 1.02, "high": price(k, DAYS) * 1.03, "low": price(k, DAYS) * 0.99,
                   "match": 2e9, "deal": 0.0} for k, (s, _, _) in enumerate(STOCKS)]
        return self.session, stocks


def iso(i):
    return mm.iso_of(T0 + i * 86400)


@pytest.fixture
def app(tmp_path):
    cfg = type("TestConfig", (Config,), {"DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "mood.db"), "VPS_ENABLED": False,
                                         "DNSE_API_KEY": "", "TESTING": True})
    app = create_app(cfg)
    app.extensions["filter_data"] = FilterData()
    with app.app_context():
        db.create_all()
        for k, (sym, exchange, cap) in enumerate(STOCKS):
            db.session.add(Symbol(ticker=f"{exchange}:{sym}", symbol=sym, exchange=exchange, type="stock", name=sym, active=True))
            db.session.add(Fundamental(ticker=f"{exchange}:{sym}", market_cap=int(cap)))
            db.session.add_all([Candle(symbol=sym, time=T0 + i * 86400, open=price(k, i), high=price(k, i) * 1.01,
                                       low=price(k, i) * 0.99, close=price(k, i), volume=1e5) for i in range(DAYS)])
        db.session.commit()
    return app


def service(app, tmp_path, session=None, history=None):
    return mm.MarketMoodService(history or FakeHistory(), FakeHome(session or iso(DAYS - 1)), str(tmp_path / "inst"),
                                now=lambda: datetime(2026, 6, 27, 20, 0, tzinfo=VN_TZ))


def test_mood_builds_history_once_and_scores_every_gauge(app, tmp_path):
    with app.app_context():
        svc = service(app, tmp_path)
        d = svc.mood()
        assert d["session"] == iso(DAYS - 1) and d["live"] is None
        assert d["info"]["vn30_fallback"] is True  # rổ VN30 lỗi: 30 mã HOSE lớn nhất (ở đây là cả 6 mã HOSE)
        assert d["info"]["counts"] == {"VN30": 6, "VNINDEX": 6, "BLUECHIP": 3, "MIDCAP": 3, "SMALLCAP": 1}
        assert set(d["frames"]) == {"short", "mid"} and d["backtest"]
        for frame in d["frames"].values():
            assert [g["label"] for g in frame["gauges"]] == ["VN30", "VNINDEX", "MidCap", "SmallCap"]
            vn30 = frame["gauges"][0]
            assert 0 <= vn30["score"] <= 100 and vn30["zone"] == mm.zone_of(vn30["score"], "short")
            assert len(vn30["history"]) <= mm.HISTORY_SHOWN and vn30["history"][-1][1] == vn30["score"]
            weights = {p["key"]: p["weight"] for p in vn30["parts"]}
            assert weights["psy"] == weights["ulcer"] == 1 and weights["calm"] == weights["trend"] == 0
            assert vn30["breadth"]["stocks"] == 6
        # Người dùng chọn 28/12/2026: ngắn hạn PSY 12, Ulcer 10; trung hạn PSY 24, Ulcer 50. Trang chủ đọc số phiên từ ghi chú.
        notes = {f: {p["key"]: p["note"] for p in d["frames"][f]["gauges"][0]["parts"]} for f in ("short", "mid")}
        assert "Ulcer Index 10 phiên" in notes["short"]["ulcer"] and "12 phiên" in notes["short"]["psy"]
        assert "Ulcer Index 50 phiên" in notes["mid"]["ulcer"] and "24 phiên" in notes["mid"]["psy"]
        assert (tmp_path / "inst" / "market_mood.json").exists()

        again = service(app, tmp_path)  # máy khởi động lại: đọc file, không tính lại
        again._build = lambda: (_ for _ in ()).throw(AssertionError("không được tính lại"))
        assert again.mood()["frames"]["short"]["gauges"][0]["score"] == d["frames"]["short"]["gauges"][0]["score"]


def test_running_session_is_added_only_after_the_previous_one(app, tmp_path):
    with app.app_context():
        svc = service(app, tmp_path, session=iso(DAYS), history=FakeHistory(days=DAYS + 1))
        d = svc.mood()
        assert d["session"] == iso(DAYS) and d["live"]["session"] == iso(DAYS)
        assert d["frames"]["short"]["gauges"][1]["date"] == iso(DAYS)
        # Chỉ số đã có phiên DAYS mà kho thiếu nó: phiên DAYS + 1 không được ghép (so giá hôm nay với kho cũ hai phiên).
        late = service(app, tmp_path / "b", session=iso(DAYS + 1), history=FakeHistory(days=DAYS + 2))
        d2 = late.mood()
        assert d2["live"]["skipped"] is True and d2["session"] == iso(DAYS - 1)


def test_flow_is_cumulative_money_flow_in_the_chosen_range(app, tmp_path):
    with app.app_context():
        svc = service(app, tmp_path)
        f = svc.flow("1Y")
        assert [s["group"] for s in f["series"]] == list(mm.FLOWS) and f["unit"] == "tỷ đồng"
        state = svc._state
        g = mm.GROUPS.index("BLUECHIP")
        start = state["days"][-1] - 365 * 86400
        expected = sum(state["cells"][t][g][F["mf"]] for t in state["days"] if t >= start)
        blue = next(s for s in f["series"] if s["group"] == "BLUECHIP")
        assert blue["total"] == pytest.approx(round(expected, 1), abs=0.11)
        assert blue["points"][0][1] == pytest.approx(state["cells"][blue["points"][0][0]][g][F["mf"]], abs=0.06)
        custom = svc.flow("1Y", iso(100), iso(150))
        assert custom["from"] == iso(100) and custom["to"] == iso(150) and len(custom["series"][0]["points"]) == 51
        with pytest.raises(ValueError):
            svc.flow("9Y")
        with pytest.raises(ValueError):
            svc.flow("1Y", iso(150), iso(100))


def test_api_routes(app, tmp_path):
    app.extensions["market_mood"] = service(app, tmp_path)
    c = app.test_client()
    body = c.get("/api/home/mood").get_json()
    assert body["frames"]["mid"]["name"] == "Trung hạn"
    assert c.get("/api/home/flow?range=3y").get_json()["span"] == "3Y"
    assert c.get("/api/home/flow?range=9Y").status_code == 400
    assert c.get("/api/home/flow?from=2026-1-1").status_code == 400


def test_empty_store_answers_503(tmp_path):
    cfg = type("TestConfig", (Config,), {"DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "empty.db"), "VPS_ENABLED": False,
                                         "DNSE_API_KEY": "", "TESTING": True})
    app = create_app(cfg)
    with app.app_context():
        db.create_all()
    app.extensions["market_mood"] = mm.MarketMoodService(FakeHistory(), FakeHome(iso(0)), str(tmp_path / "inst"))
    res = app.test_client().get("/api/home/mood")
    assert res.status_code == 503 and "error" in res.get_json()
