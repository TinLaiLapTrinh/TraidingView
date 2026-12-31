"""Hai tab của trang Nhóm ngành (services/sector_board.py): sức mạnh, điểm ngành trong phiên, đường nhỏ. SQLite tạm, nguồn giá giả."""

from datetime import datetime, timezone

import pytest

from app import create_app, db
from app.config import Config
from app.models import Candle, Fundamental, Sector, SectorCandle, Symbol
from app.services import sector_board as sb
from app.services.history import HistoryError
from app.services.sector_index import composite_candles

DAY = 86400


def ts(year, month, day):
    return int(datetime(year, month, day, tzinfo=timezone.utc).timestamp())


LAST = ts(2026, 12, 30)
TODAY = ts(2026, 12, 31)
DAYS = [t for t in range(ts(2026, 9, 21), LAST + 1, DAY) if datetime.fromtimestamp(t, timezone.utc).weekday() < 5]


def closes_of(k):
    """Giá đóng cửa giả: mỗi mã một nhịp riêng để các tỉ trọng thật sự trôi khác nhau."""
    return [20_000 * (1 + 0.002 * k * i / 10 + 0.01 * ((i * (k + 3)) % 7 - 3) / 3) for i in range(len(DAYS))]


# ---------- Phần thuần ----------
def test_ranks_share_a_rank_when_equal_and_cover_0_to_100():
    assert sb.ranks({"a": 1, "b": 2, "c": 3}) == {"a": 0, "b": 50, "c": 100}
    tied = sb.ranks({"a": 1, "b": 1, "c": 3})
    assert tied["a"] == tied["b"] < tied["c"] == 100
    assert sb.ranks({"a": 5}) == {"a": 50.0} and sb.ranks({}) == {}


def test_strength_needs_60_sessions_and_can_look_back():
    up, down = [100 + i for i in range(66)], [200 - i for i in range(66)]
    turn = up[:-1] + [10]  # sập ở phiên cuối
    now = sb.strength({"UP": up, "DOWN": down, "TURN": turn, "NEW": up[:30]})
    assert now["UP"] == 100 and now["TURN"] == 0 and "NEW" not in now
    before = sb.strength({"UP": up, "DOWN": down, "TURN": turn}, back=1)
    assert before["TURN"] == before["UP"] > before["DOWN"]


@pytest.mark.parametrize("equal", [False, True])
def test_weights_before_reproduce_the_stored_sector_index(equal):
    """Đi từng phiên bằng weights_before phải ra đúng % thay đổi của composite_candles, kể cả phiên đầu tháng (chia lại tỉ trọng)."""
    data = {f"S{k}": closes_of(k) for k in range(9)}
    shares = None if equal else {s: 1e6 * (k + 1) ** 2 for k, s in enumerate(data)}
    bars = {s: {t: (c, c, c, c, 1) for t, c in zip(DAYS, cs)} for s, cs in data.items()}
    index = [c["close"] for c in composite_candles(bars, shares=shares, base=1e6)]
    series = {s: (DAYS, cs) for s, cs in data.items()}
    first = next(i for i, t in enumerate(DAYS) if t >= ts(2026, 10, 1))
    for i in range(first, len(DAYS)):
        weights = sb.weights_before(series, DAYS[i], shares)
        assert sum(weights.values()) == pytest.approx(1)
        move = sum(w * data[s][i] / data[s][i - 1] for s, w in weights.items())
        assert move == pytest.approx(index[i] / index[i - 1], abs=1e-6)


def test_path_keeps_the_last_price_of_a_symbol_that_has_not_traded():
    line = sb.path(100, {"A": 0.5, "B": 0.5, "X": 0.3}, {"A": 10, "B": 20, "X": 5}, {"A": {1: 11, 2: 12}, "B": {2: 20}})
    assert line == [(1, 105.0), (2, 110.0)]
    assert sb.path(100, {"A": 1}, {}, {"A": {1: 11}}) == [] and sb.path(None, {"A": 1}, {"A": 1}, {"A": {1: 1}}) == []


# ---------- Service và API ----------
class FakeHome:
    broken = False

    def session_stocks(self):
        if self.broken:
            raise HistoryError("VNDirect lỗi")
        rows = [("AAA", 1.0, "up"), ("BBB", -2.0, "down"), ("CCC", 6.9, "ceil")]
        return "2026-12-31", [
            {"symbol": s, "price": 20_000 * (1 + p / 100), "ref": 20_000, "pct": p, "tone": tone, "volume": 5000.0} for s, p, tone in rows
        ]


class FakeHistory:
    def __init__(self):
        self.calls = []

    def candles(self, symbol, resolution, start=None, end=None, **_):
        self.calls.append((symbol, resolution))
        step = [("AAA", 1.0), ("BBB", 1.0), ("CCC", 1.0)]
        price = {s: 20_000 * k for s, k in step}[symbol]
        out = []
        for day in (LAST, TODAY):
            for i in range(20):  # 20 nến 5 phút mỗi phiên từ 9:00 giờ Việt Nam
                out.append({"time": day + 2 * 3600 + i * 300, "close": price * (1 + i / 1000)})
        return {"candles": out}


class FakeRrg:
    ready = True

    def hourly_ready(self, symbols):
        return self.ready

    def hourly(self, symbols):
        return {s: {d + 3 * 3600: 20_000.0 for d in DAYS[-6:]} for s in symbols}


@pytest.fixture
def app(tmp_path):
    cfg = type("TestConfig", (Config,), {
        "DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "board.db"), "VPS_ENABLED": False, "DNSE_API_KEY": "",
    })
    app = create_app(cfg)
    app.config["TESTING"] = True
    app.extensions["sector_board"] = sb.SectorBoard(FakeHistory(), FakeHome(), FakeRrg())
    with app.app_context():
        db.create_all()
        for k, sym in enumerate(("AAA", "BBB", "CCC")):
            db.session.add(Symbol(ticker=f"HOSE:{sym}", symbol=sym, exchange="HOSE", type="stock", name=f"Công ty {sym}", group_name="Ngân hàng"))
            db.session.add(Fundamental(ticker=f"HOSE:{sym}", market_cap=int((k + 1) * 1e12)))
            for t, c in zip(DAYS, closes_of(k)):
                db.session.add(Candle(symbol=sym, time=t, open=c, high=c, low=c, close=c, volume=100_000))
        db.session.add(Symbol(ticker="HOSE:E1V", symbol="E1V", exchange="HOSE", type="etf", name="Quỹ", group_name="ETF"))
        db.session.add(Sector(code="NGAN_HANG", name="Ngân hàng", members="CCC BBB AAA", last_time=LAST))
        for i, t in enumerate(DAYS):
            db.session.add(SectorCandle(code="NGAN_HANG", time=t, open=100, high=100, low=100, close=100 + i, volume=1))
        db.session.commit()
        yield app


def index_history(ix, res, start, end):
    if ix.ticker == "HOSE:VN30":
        raise HistoryError("nguồn lỗi")
    if res == "D":
        return {"candles": [{"time": t, "close": 1500.0 + i} for i, t in enumerate(DAYS)]}
    return {"candles": [{"time": d + 2 * 3600 + i * 300, "close": 1600.0 + i} for d in (LAST, TODAY) for i in range(20)]}


@pytest.fixture
def client(app, monkeypatch):
    monkeypatch.setattr("app.routes.api._index_history", index_history)
    return app.test_client()


def test_board_shows_session_prices_strength_and_the_sector_index_change(client):
    body = client.get("/api/groups/board").get_json()
    assert body["live"] is True and body["session"] == TODAY
    bank, etf = body["groups"]
    assert bank["name"] == "Ngân hàng" and bank["ticker"] == "NGANH:NGAN_HANG" and len(bank["strength"]) == 5
    assert [m["symbol"] for m in bank["members"]] == ["CCC", "AAA", "BBB"]  # % giảm dần
    top = bank["members"][0]
    assert (top["change_pct"], top["tone"], top["volume"]) == (6.9, "ceil", 5000.0) and 0 <= top["strength"] <= 100
    assert top["value"] == pytest.approx(sum(closes_of(2)[-20:]) / 20 * 100_000, abs=1)
    assert -2 < bank["change_pct"] < 6.9 and bank["change_pct"] != 0
    assert etf["name"] == "ETF" and etf["ticker"] is None and etf["members"][0]["price"] is None  # chưa có nến: để trống, không phải 0


def test_board_falls_back_to_the_store_and_says_so(app, client):
    app.extensions["sector_board"]._home.broken = True
    body = client.get("/api/groups/board").get_json()
    assert body["live"] is False and body["session"] == LAST
    aaa = next(m for m in body["groups"][0]["members"] if m["symbol"] == "AAA")
    assert aaa["price"] == pytest.approx(closes_of(0)[-1])


@pytest.mark.parametrize("span,count", [("2h", 30), ("1d", 20), ("1w", 5), ("1m", 22)])
def test_charts_show_the_same_level_in_every_span(client, span, count):
    body = client.get(f"/api/groups/charts?span={span}").get_json()
    kinds = [i["kind"] for i in body["items"]]
    assert kinds == ["index"] * 4 + ["sector"]  # VN30 lỗi nguồn: chỉ mất đúng ô đó
    vnindex, bank = body["items"][0], body["items"][-1]
    assert vnindex["value"] == 1619.0 and vnindex["ref"] == 1500.0 + len(DAYS) - 1
    assert bank["ref"] == 100 + len(DAYS) - 1 and bank["change"] == pytest.approx(bank["value"] - bank["ref"], abs=0.01)
    for item in (vnindex, bank):
        assert item["points"][-1][1] == item["value"]  # điểm cuối của đường là số đang hiện
        times = [p[0] for p in item["points"]]
        assert times == sorted(times)
    assert len(bank["points"]) == count


def test_charts_reject_an_unknown_span_and_reuse_minute_candles(app, client):
    assert client.get("/api/groups/charts?span=9y").status_code == 400
    client.get("/api/groups/charts?span=1d")
    client.get("/api/groups/charts?span=2h")
    calls = app.extensions["sector_board"]._history.calls
    assert sorted(calls) == [("AAA", "5"), ("BBB", "5"), ("CCC", "5")]  # hai khung dùng chung một lần gọi


def test_charts_give_levels_first_while_candles_are_loading(app, client):
    board = app.extensions["sector_board"]
    board._refresh.run = lambda *a: False  # luồng nền chưa xong
    board._rrg.ready = False
    for span in ("1d", "1w"):
        body = client.get(f"/api/groups/charts?span={span}").get_json()
        assert body["pending"] is True
        assert body["items"][-1]["value"] and body["items"][-1]["points"] == []


def test_empty_store_gives_empty_tabs(app, client):
    for table in (Candle, SectorCandle, Sector, Symbol):
        table.query.delete()
    db.session.commit()
    assert client.get("/api/groups/board").get_json()["groups"] == []
    assert [i["kind"] for i in client.get("/api/groups/charts?span=1m").get_json()["items"]] == ["index"] * 4
