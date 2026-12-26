"""Test tự cập nhật hằng ngày: mỗi mốc chạy một lần, chạy bù khi mở server, bước lỗi thử lại, khóa giữa hai server.

Các bước là hàm giả, không gọi mạng và không đụng database."""

import os
import time
from datetime import datetime

import pytest
from flask import Flask

from app.services import autoupdate
from app.services.autoupdate import VN_TZ, AutoUpdater, due_slot, parse_at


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
