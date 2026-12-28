"""Test nạp nến vào kho (SQLite tạm, nguồn giả): nạp tăng dần và tự nạp lại khi giá điều chỉnh đổi."""

from datetime import datetime, timezone

import pytest

from app import create_app, db
from app.config import Config
from app.models import Candle, Fundamental, Symbol
from app.services import collector, store

DAY = 86400
T0 = 1_700_006_400  # 00:00 UTC
TIMES = [T0 + i * DAY for i in range(40)]


class FakeHistory:
    """Nến ngày giá điều chỉnh; `factor` nhân vào các nến trước `ex` (mã vừa chia cổ tức từ nến đó)."""

    def __init__(self, n=40, factor=1.0, ex=None):
        self.n, self.factor, self.ex = n, factor, ex
        self.starts = []

    def candles(self, symbol, resolution, start=None, end=None, is_index=False, adjusted=True):
        assert (resolution, is_index, adjusted) == ("D", False, True)
        self.starts.append(start)
        rows = []
        for i, t in enumerate(TIMES[: self.n]):
            if start is not None and t < start:
                continue
            p = 10_000 + 100 * i
            if self.ex is not None and i < self.ex:
                p = round(p * self.factor)
            rows.append({"time": t, "open": p, "high": p, "low": p, "close": p, "volume": 1000})
        return {"candles": rows}


@pytest.fixture
def app(tmp_path):
    cfg = type("TestConfig", (Config,), {
        "DB_BACKEND": "sqlite",  # luôn SQLite tạm, bất kể .env đang chọn DB nào
        "SQLITE_PATH": str(tmp_path / "collector.db"),
        "VPS_ENABLED": False,
        "DNSE_API_KEY": "",
    })
    app = create_app(cfg)
    with app.app_context():
        db.create_all()
        yield app


def closes():
    return [c for (c,) in db.session.query(Candle.close).filter(Candle.symbol == "AAA").order_by(Candle.time)]


def test_incremental_refresh_only_fetches_recent_window(app):
    assert collector.backfill_candles(FakeHistory(n=30), ["AAA"], throttle=0) == {"ok": 1, "fail": 0, "rows": 30, "reloaded": 0}
    history = FakeHistory(n=40)
    res = collector.backfill_candles(history, ["AAA"], throttle=0)
    assert history.starts == [TIMES[29] - 15 * DAY]  # một cửa sổ 15 ngày từ nến mới nhất
    assert res["reloaded"] == 0 and len(closes()) == 40


def test_changed_adjustment_reloads_whole_history_of_that_symbol(app):
    collector.backfill_candles(FakeHistory(n=30), ["AAA"], throttle=0)
    db.session.add(Candle(symbol="AAA", time=TIMES[0] - 5 * DAY, open=1, high=1, low=1, close=1, volume=1))  # nến nguồn không còn
    db.session.commit()
    # Chia cổ tức từ nến 35: mọi nến trước đó giảm 3% trong lịch sử điều chỉnh mới, kể cả các nến cũ trong cửa sổ.
    history = FakeHistory(n=40, factor=0.97, ex=35)
    res = collector.backfill_candles(history, ["AAA"], throttle=0)
    assert history.starts == [TIMES[29] - 15 * DAY, None]
    assert res == {"ok": 1, "fail": 0, "rows": 40, "reloaded": 1}
    want = [round((10_000 + 100 * i) * 0.97) if i < 35 else 10_000 + 100 * i for i in range(40)]
    assert closes() == want  # không còn nến nào theo hệ số cũ


def test_last_candle_of_the_window_may_still_be_running(app):
    collector.backfill_candles(FakeHistory(n=30), ["AAA"], throttle=0)
    history = FakeHistory(n=30)
    # Chỉ nến cuối (phiên đang chạy) khác kho: không nạp lại.
    original = history.candles

    def running(*args, **kwargs):
        out = original(*args, **kwargs)
        out["candles"][-1] = dict(out["candles"][-1], close=out["candles"][-1]["close"] + 300)
        return out

    history.candles = running
    assert collector.backfill_candles(history, ["AAA"], throttle=0)["reloaded"] == 0
    assert collector.adjustment_changed("AAA", []) is False


def test_refresh_during_the_session_does_not_store_todays_candle(app, monkeypatch):
    day = datetime.fromtimestamp(TIMES[39], timezone.utc)
    now = [datetime(day.year, day.month, day.day, 10, 0, tzinfo=collector.VN_TZ)]
    monkeypatch.setattr(collector, "_vn_now", lambda: now[0])
    collector.backfill_candles(FakeHistory(n=40), ["AAA"], throttle=0)
    assert len(closes()) == 39  # 10:00: nến hôm nay còn đổi, không lưu
    now[0] = now[0].replace(hour=15, minute=30)
    res = collector.backfill_candles(FakeHistory(n=40), ["AAA"], throttle=0)
    assert len(closes()) == 40 and res["reloaded"] == 0


def test_refresh_candles_command_can_target_symbols(app):
    for sym in ("AAA", "BBB"):
        db.session.add(Symbol(ticker=f"HOSE:{sym}", symbol=sym, exchange="HOSE", type="stock", name=sym, active=True))
    db.session.commit()
    history = FakeHistory(n=5)
    app.extensions["history"] = history
    runner = app.test_cli_runner()
    out = runner.invoke(args=["refresh-candles", "--full", "--symbols", "aaa"])
    assert out.exit_code == 0, out.output
    assert history.starts == [None]  # chỉ AAA, toàn bộ lịch sử
    assert db.session.query(Candle).filter(Candle.symbol == "BBB").count() == 0
    bad = runner.invoke(args=["refresh-candles", "--symbols", "AAA,ZZZ"])
    assert bad.exit_code != 0 and "ZZZ" in bad.output


def test_fill_market_caps_only_writes_the_empty_market_cap(app):
    for sym, cap in (("VGI", None), ("FPT", 150e12), ("OLD", None)):
        db.session.add(Symbol(ticker=f"UPCOM:{sym}", symbol=sym, exchange="UPCOM", type="stock", name=sym, active=sym != "OLD"))
        db.session.add(Fundamental(ticker=f"UPCOM:{sym}", sector="Communications", pe=12.5, market_cap=cap))
    db.session.commit()
    assert store.tickers_without_market_cap() == ["UPCOM:VGI"]  # mã đã ngừng giao dịch thì bỏ

    class Ratios:
        def __init__(self, caps):
            self.caps, self.asked = caps, []

        def ratios_latest(self, code, codes):
            self.asked.append((code, list(codes)))
            if code == "ERR":
                raise RuntimeError("mạng lỗi")
            return {"MARKETCAP": self.caps.get(code)}

    src = Ratios({"VGI": 1.2e14})
    assert collector.fill_market_caps(src, ["UPCOM:VGI", "UPCOM:ERR", "UPCOM:NIL"], throttle=0) == {"ok": 1, "fail": 2}
    assert src.asked[0] == ("VGI", ["MARKETCAP"])
    vgi = db.session.get(Fundamental, "UPCOM:VGI")
    assert (vgi.market_cap, vgi.pe, vgi.sector) == (120_000_000_000_000, 12.5, "Communications")  # trường khác giữ nguyên
    assert store.tickers_without_market_cap() == []


def test_fundamentals_follow_the_listing_floor_not_tradingview(app):
    """28/12/2026: SHS đã sang HOSE nhưng TradingView vẫn ghi HNX:SHS. Số phải vào dòng HOSE:SHS (bảng giá, bộ lọc đọc dòng
    này); mã có cả dòng đúng sàn thì dòng đúng sàn thắng, dù đứng trước hay sau."""
    db.session.add_all([
        Symbol(ticker="HOSE:SHS", symbol="SHS", exchange="HOSE", type="stock", active=True),
        Symbol(ticker="HNX:SHS", symbol="SHS", exchange="HNX", type="stock", active=False),
        Symbol(ticker="HOSE:VIC", symbol="VIC", exchange="HOSE", type="stock", active=True),
        Symbol(ticker="HOSE:FPT", symbol="FPT", exchange="HOSE", type="stock", active=True),
    ])
    db.session.commit()

    class TV:
        def scan(self, market, columns, page=1, limit=100):
            rows = [("HNX:SHS", 8.0), ("HNX:VIC", 1.0), ("HOSE:VIC", 20.0), ("HOSE:FPT", 15.0), ("HNX:FPT", 2.0), ("UPCOM:NEW", 5.0)]
            return len(rows), [{"ticker": t, "price_earnings_ttm": pe} for t, pe in rows]

    assert collector.refresh_fundamentals(TV(), throttle=0) == 4
    pe = dict(db.session.query(Fundamental.ticker, Fundamental.pe))
    assert pe == {"HOSE:SHS": 8.0, "HOSE:VIC": 20.0, "HOSE:FPT": 15.0, "UPCOM:NEW": 5.0}  # mã kho chưa có: giữ như TradingView
