"""Test tự cập nhật hằng ngày: mỗi mốc chạy một lần, chạy bù khi mở server, bước lỗi thử lại, khóa giữa hai server.

Các bước là hàm giả, không gọi mạng. Phần nạp bù nến chạy trên SQLite tạm với nguồn giả."""

import os
import time
from datetime import datetime, timezone

import pytest
from flask import Flask

from app import create_app, db
from app.config import Config
from app.models import Candle, Symbol
from app.services import autoupdate, store
from app.services.autoupdate import VN_TZ, AutoUpdater, due_slot, fill_enabled, parse_at


def at(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=VN_TZ)


@pytest.fixture
def clock(monkeypatch):
    now = [at(23, 9)]
    monkeypatch.setattr(autoupdate, "_vn_now", lambda: now[0])
    return now


def make(tmp_path, steps):
    return AutoUpdater(Flask(__name__), (15, 30), steps, folder=str(tmp_path))


def test_parse_at_reads_hh_mm_and_off():
    assert parse_at("15:30") == (15, 30) and parse_at(" 3:05 ") == (3, 5)
    assert parse_at("") is None and parse_at("off") is None and parse_at("0") is None
    with pytest.raises(ValueError):
        parse_at("15h30")
    with pytest.raises(ValueError):
        parse_at("25:00")


def test_due_slot_is_today_from_the_run_time_and_yesterday_before_it():
    assert due_slot(at(23, 15, 29), (15, 30)) == "2026-12-22"
    assert due_slot(at(23, 15, 30), (15, 30)) == "2026-12-23"
    assert due_slot(at(1, 9), (15, 30)) == "2026-11-30"


def test_runs_each_slot_once_and_catches_up_on_start(tmp_path, clock):
    calls = []
    steps = (("a", lambda: calls.append("a") or "ok a"), ("b", lambda: calls.append("b") or "ok b"))
    assert make(tmp_path, steps).run_if_due() == {"a": "ok a", "b": "ok b"}  # mở server 9:00, chưa chạy mốc 22/12
    assert make(tmp_path, steps).run_if_due() is None  # mở lại server trong ngày: không chạy lại
    clock[0] = at(23, 15, 29)
    assert make(tmp_path, steps).run_if_due() is None
    clock[0] = at(23, 15, 30)
    assert make(tmp_path, steps).run_if_due() == {"a": "ok a", "b": "ok b"}
    assert calls == ["a", "b", "a", "b"]
    assert not os.path.exists(tmp_path / "auto_update.lock")


def test_failed_step_does_not_block_the_next_and_is_retried_alone(tmp_path, clock, monkeypatch):
    monkeypatch.setattr(autoupdate, "RETRY_AFTER", 0)
    tries = []

    def flaky():
        tries.append(1)
        if len(tries) == 1:
            raise RuntimeError("mất mạng")
        return "ok a"

    calls = []
    steps = (("a", flaky), ("b", lambda: calls.append("b") or "ok b"))
    updater = make(tmp_path, steps)
    out = updater.run_if_due()
    assert out["a"].startswith("lỗi: RuntimeError") and out["b"] == "ok b"
    assert updater.run_if_due() == {"a": "ok a"}  # lần sau chỉ chạy lại bước lỗi
    assert updater.run_if_due() is None and calls == ["b"]


def test_failing_step_gives_up_after_max_tries_in_a_slot(tmp_path, clock, monkeypatch):
    monkeypatch.setattr(autoupdate, "RETRY_AFTER", 0)

    def broken():
        raise RuntimeError("TradingView lỗi")

    updater = make(tmp_path, (("a", broken),))
    for _ in range(autoupdate.MAX_TRIES):
        assert "a" in updater.run_if_due()
    assert updater.run_if_due() is None
    clock[0] = at(23, 15, 30)  # mốc mới thì thử lại
    assert "a" in updater.run_if_due()


def test_waits_before_retrying_a_failed_step(tmp_path, clock):
    def broken():
        raise RuntimeError("lỗi")

    updater = make(tmp_path, (("a", broken),))
    assert "a" in updater.run_if_due()
    assert updater.run_if_due() is None  # chưa hết RETRY_AFTER


def test_skips_while_another_server_holds_the_lock(tmp_path, clock):
    calls = []
    steps = (("a", lambda: calls.append("a") or "ok"),)
    lock = tmp_path / "auto_update.lock"
    lock.write_text("123")
    assert make(tmp_path, steps).run_if_due() is None and calls == []
    old = time.time() - autoupdate.STALE_LOCK - 10  # server kia đã tắt giữa chừng
    os.utime(lock, (old, old))
    assert make(tmp_path, steps).run_if_due() == {"a": "ok"}


# ---------- Nạp bù nến khi kho thiếu phiên ----------

DAYS = [int(datetime(2026, 12, d, tzinfo=timezone.utc).timestamp()) for d in (21, 22, 23)]


class FakeHistory:
    """VNINDEX có đủ `DAYS`; cổ phiếu chỉ có tới `ready` (nguồn trả trễ thì đặt thấp hơn)."""

    def __init__(self, ready=DAYS[-1]):
        self.ready, self.asked = ready, []

    def candles(self, symbol, resolution, start=None, end=None, is_index=False, adjusted=True):
        if not is_index:
            self.asked.append(symbol)
        rows = [t for t in DAYS if (start is None or t >= start) and (is_index or t <= self.ready)]
        return {"candles": [{"time": t, "open": 10, "high": 10, "low": 10, "close": 10, "volume": 1} for t in rows]}


@pytest.fixture
def kho(tmp_path, monkeypatch):
    """App thật trên SQLite tạm, 100 mã; trả hàm fill(số mã có đủ tới 23/12) -> (updater, history), các mã khác dừng ở 22/12."""
    cfg = type("TestConfig", (Config,), {
        "TESTING": True, "DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "t.db"), "VPS_ENABLED": False, "DNSE_API_KEY": "",
    })
    app = create_app(cfg)
    symbols = [f"M{i:02d}" for i in range(100)]
    monkeypatch.setattr(autoupdate, "FILL_NEXT", (("việc sau", lambda: nexts.append(1) or "ok"),))
    real = autoupdate.collector.backfill_candles
    monkeypatch.setattr(autoupdate.collector, "backfill_candles", lambda h, s: real(h, s, throttle=0))
    monkeypatch.setattr(autoupdate.collector, "_vn_now", autoupdate._vn_now)
    nexts = []

    def fill(full, ready=DAYS[-1]):
        history = app.extensions["history"] = FakeHistory(ready)
        with app.app_context():
            db.create_all()
            db.session.add_all(Symbol(ticker=f"HOSE:{s}", symbol=s, exchange="HOSE", type="stock", active=True) for s in symbols)
            db.session.add_all(
                Candle(symbol=s, time=t, open=10, high=10, low=10, close=10, volume=1)
                for i, s in enumerate(symbols) for t in (DAYS if i < full else DAYS[:2])
            )
            db.session.commit()
        return AutoUpdater(app, None, folder=str(tmp_path), fill=True), history

    fill.app, fill.symbols, fill.nexts = app, symbols, nexts
    yield fill
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def test_fill_loads_only_the_symbols_missing_the_last_session(kho, clock):
    clock[0] = at(24, 9)
    updater, history = kho(full=40)  # lần nạp trước bị ngắt sau 40 mã: phiên mới nhất của kho vẫn là 23/12
    assert updater.fill_if_missing() == "60 mã, lỗi 0"
    assert history.asked == kho.symbols[40:] and kho.nexts == [1]
    with kho.app.app_context():
        assert set(store.latest_times().values()) == {DAYS[-1]}
    updater._fill_at = 0
    assert updater.fill_if_missing() is None and len(history.asked) == 60  # đủ rồi thì không nạp nữa


def test_fill_ignores_a_few_symbols_the_source_never_returns(kho, clock):
    clock[0] = at(24, 9)
    updater, history = kho(full=98)
    assert updater.fill_if_missing() is None and history.asked == []


def test_fill_expects_todays_session_only_after_the_close(kho, clock):
    updater, history = kho(full=0)
    clock[0] = at(23, 15, 44)
    assert updater.fill_if_missing() is None and history.asked == []
    clock[0] = at(23, 15, 45)
    updater._fill_at = 0
    assert updater.fill_if_missing() == "100 mã, lỗi 0"


def test_fill_stops_after_the_first_chunk_when_the_source_is_late_and_gives_up_for_the_day(kho, clock):
    clock[0] = at(23, 16)
    updater, history = kho(full=0, ready=DAYS[1])
    for _ in range(autoupdate.MAX_TRIES + 2):
        updater._fill_at = 0
        updater.fill_if_missing()
    assert len(history.asked) == autoupdate.MAX_TRIES * autoupdate.FILL_CHUNK and kho.nexts == []
    history.ready, clock[0] = DAYS[-1], at(24, 8)  # sáng hôm sau nguồn đã có: thử lại
    updater._fill_at = 0
    assert updater.fill_if_missing() == "100 mã, lỗi 0"


def test_fill_waits_for_the_lock_and_can_be_off(kho, clock, tmp_path):
    clock[0] = at(24, 9)
    updater, history = kho(full=0)
    (tmp_path / "auto_update.lock").write_text("123")
    assert updater.fill_if_missing() is None
    os.remove(tmp_path / "auto_update.lock")
    updater._fill_at, updater.fill = 0, False
    assert updater.fill_if_missing() is None and history.asked == []


def test_fill_follows_the_daily_switch_unless_set():
    assert fill_enabled("", (15, 30)) and not fill_enabled("", None)
    assert fill_enabled("1", None) and not fill_enabled("0", (15, 30))
