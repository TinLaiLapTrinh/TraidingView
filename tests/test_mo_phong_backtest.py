"""Test phần gộp khung và chống nhìn trước tương lai của ichimoku_forecast/mo_phong_backtest.py (không gọi mạng)."""

import datetime as dt
import importlib.util
import random
from pathlib import Path

import pytest

PATH = Path(__file__).resolve().parent.parent / "ichimoku_forecast" / "mo_phong_backtest.py"
spec = importlib.util.spec_from_file_location("mo_phong_backtest", PATH)
mp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mp)

QUARTERS = [(9, 15), (10, 0), (11, 15), (13, 0), (14, 15), (14, 45)]


def bar(when, o, h, l, c):
    """when: giờ VN. Nến nguồn ghi giờ UTC."""
    utc = when.replace(tzinfo=dt.timezone.utc) - dt.timedelta(hours=7 if when.hour else 0)
    return {"time": int(utc.timestamp()), "open": o, "high": h, "low": l, "close": c, "volume": 1}


def session(day):
    return [bar(dt.datetime(*day, h, m), 10 + k, 20 + k, 5 + k, 11 + k) for k, (h, m) in enumerate(QUARTERS)]


def daily(first, count):
    """`count` ngày làm việc liên tiếp, giá đóng cửa 1, 2, 3..."""
    out, day = [], first
    while len(out) < count:
        if day.weekday() < 5:
            n = len(out) + 1
            out.append(bar(dt.datetime(day.year, day.month, day.day), n, n + 0.5, n - 0.5, n))
        day += dt.timedelta(days=1)
    return out


def vn_key(*when):
    return int(dt.datetime(*when, tzinfo=dt.timezone.utc).timestamp())


def test_hour_and_half_day_bars_come_from_quarter_bars():
    quarters, night = session((2026, 12, 18)), dt.datetime(2026, 12, 18, 20)
    hours = mp.intraday_frame("1h", quarters, night)
    assert [c["key"] for c in hours] == [vn_key(2026, 12, 18, h) for h in (9, 10, 11, 13, 14)]
    assert [hours[-1][k] for k in ("open", "high", "low", "close")] == [14, 25, 9, 16]  # gồm cả ATC 14:45
    halves = mp.intraday_frame("4h", quarters, night)
    assert [(c["open"], c["high"], c["low"], c["close"]) for c in halves] == [(10, 22, 5, 13), (13, 25, 8, 16)]


def test_running_bar_is_left_out():
    quarters = session((2026, 12, 18))
    at = lambda h, m: dt.datetime(2026, 12, 18, h, m)  # noqa: E731
    # 14:20: nến 15 phút 14:15, nến giờ 14:00 và nến chiều đều chưa đóng.
    assert mp.intraday_frame("15m", quarters[:5], at(14, 20))[-1]["key"] == vn_key(2026, 12, 18, 13)
    assert mp.intraday_frame("1h", quarters[:5], at(14, 20))[-1]["key"] == vn_key(2026, 12, 18, 13)
    assert mp.intraday_frame("4h", quarters[:5], at(14, 20))[-1]["key"] == vn_key(2026, 12, 18, 9)


def test_week_and_month_close_only_after_their_last_session():
    candles = daily(dt.date(2026, 11, 2), 35)  # thứ Hai 02/11 → thứ Sáu 18/12
    friday_night = dt.datetime(2026, 12, 18, 20)
    weeks = mp.calendar_frame("W", candles, friday_night)
    assert (weeks[-1]["key"], weeks[-1]["open"], weeks[-1]["close"]) == ("2026-12-18", 31, 35)
    months = mp.calendar_frame("M", candles, friday_night)
    assert [(m["key"], m["close"]) for m in months] == [("2026-11-01", 21)]  # tháng 12 còn phiên nên bỏ
    thursday = mp.calendar_frame("W", candles[:-1], dt.datetime(2026, 12, 17, 20))
    assert thursday[-1]["key"] == "2026-12-11"


def test_stray_old_sessions_are_dropped():
    days = [utc.isoformat() for utc in (mp.utc_day(c["time"]) for c in daily(dt.date(2026, 11, 2), 35))]
    stray, recent = session((2026, 11, 2)), session((2026, 12, 15)) + session((2026, 12, 17)) + session((2026, 12, 18))
    kept = mp.unbroken(stray + recent, days)
    assert kept == recent  # thiếu riêng 16/12 vẫn coi là liền mạch, phiên lẻ 02/11 thì không
    assert mp.unbroken([], days) == []


def test_future_bars_follow_trading_hours_and_calendar():
    keys = [c["key"] for d in (16, 17, 18) for c in mp.intraday_frame("1h", session((2026, 12, d)), dt.datetime(2026, 12, 18, 20))]
    assert mp.future_keys("1h", keys, 6) == [vn_key(2026, 12, 21, h) for h in (9, 10, 11, 13, 14)] + [vn_key(2026, 12, 22, 9)]
    assert mp.future_keys("1h", keys[:-2], 2) == [vn_key(2026, 12, 18, 13), vn_key(2026, 12, 18, 14)]
    assert mp.future_keys("W", ["2026-12-18"], 2) == ["2026-12-25", "2027-01-01"]
    assert mp.future_keys("M", ["2026-11-01"], 3) == ["2026-12-01", "2027-01-01", "2027-02-01"]


@pytest.fixture(scope="module")
def walk():
    rnd, price, rows = random.Random(7), 100.0, []
    for k in range(330):
        start, price = price, price * (1 + rnd.gauss(0, 0.02))
        rows.append({"key": k, "open": start, "high": max(start, price) * 1.005, "low": min(start, price) * 0.995, "close": price})
    return rows


def test_forecast_does_not_see_the_future(walk):
    full = mp.walk_forward([mp.Series("X", walk, mp.LOW)], 60, mp.LOW)["X"]
    for end in (90, 170, 300):
        cut = mp.walk_forward([mp.Series("X", walk[: end + 1], mp.LOW)], 60, mp.LOW)["X"]
        assert cut[end] == full[end]


def test_line_without_enough_bars_has_no_forecast(walk):
    cuts = mp.walk_forward([mp.Series("X", walk, mp.LOW)], 60, mp.LOW)["X"]
    ready = lambda i: [line is not None for line in cuts[i][0]]  # noqa: E731 — Tenkan, Kijun, Senkou B, DG65, DG129
    assert ready(63) == [True, True, True, False, False]
    assert ready(64) == [True, True, True, True, False]
    assert ready(128) == [True] * 5


def test_flat_and_trend_match_recomputing_the_line(walk):
    s = mp.Series("X", walk, mp.LOW)
    for i in (140, 260):
        ways, path = mp.forecast_at(s, i, None)
        for way, future in (("A", [s.close[i]] * mp.H), ("T", path)):
            for li, (_, n) in enumerate(mp.LINES):
                line = mp.midline(s.high[: i + 1] + future, s.low[: i + 1] + future, n)
                assert ways[way][li] == pytest.approx(line[i + 1 :])


class Shape:
    """Series tối giản: tự đặt giá đóng cửa và hai đường mây."""

    def __init__(self, close, span_a, span_b):
        self.close, self.high, self.low = close, [c + 1 for c in close], [c - 1 for c in close]
        self.line = {"spanA": span_a, "spanB": span_b}
        self.atr = [10.0] * len(close)


def gap_shape(last_close, widths):
    """60 nến, mây quanh 100. `widths`: bề dày có dấu của mây tại nến cuối và các nến sau đó (nến thứ 0, 1, 2...)."""
    n = 60
    close = [100.0] * (n - 1) + [last_close]  # trước nến cuối giá nằm trong mây
    width = [4.0] * (n - 1 - mp.H) + widths + [widths[-1]] * (mp.H + 1 - len(widths))
    return Shape(close, [100 + w / 2 for w in width], [100 - w / 2 for w in width])


def test_cloud_gap_points_from_price_to_the_twist():
    widths = [4.0] * 9 + [2.0, -2.0]  # đổi màu giữa nến thứ 9 và 10
    assert mp.cloud_gap(gap_shape(130.0, widths), 59) == {"k": 10, "level": 100.0, "dir": -1}
    assert mp.cloud_gap(gap_shape(70.0, widths), 59) == {"k": 10, "level": 100.0, "dir": 1}


def test_cloud_gap_needs_breakout_twist_and_thin_cloud():
    widths = [4.0] * 9 + [2.0, -2.0]
    assert mp.cloud_gap(gap_shape(101.0, widths), 59) is None  # còn trong mây
    assert mp.cloud_gap(gap_shape(130.0, [4.0] * 11), 59) is None  # mây không xoắn
    assert mp.cloud_gap(gap_shape(130.0, [4.0] * 9 + [30.0, -30.0]), 59) is None  # xoắn bằng bước nhảy, chỗ đó dày 3 ATR
    above = gap_shape(130.0, widths)
    above.close = [130.0] * 60
    assert mp.cloud_gap(above, 59) is None  # ở trên mây đã lâu, không phải vừa vượt


def test_vote_takes_the_direction_of_most_frames():
    assert mp.vote([1, 1, -1, 0]) == (1, 2)
    assert mp.vote([-1, 0, 0]) == (-1, 1)
    assert mp.vote([1, -1]) == (0, 0)
    assert mp.vote([]) == (0, 0)


def test_trend_uses_only_confirmed_swings():
    path = [10, 12, 14, 16, 18, 20, 18, 16, 14, 12, 11, 12, 14, 16, 18, 20, 22, 24, 22, 20, 18, 16, 15, 14, 16, 18, 20, 22, 24]
    s = Shape([float(v) for v in path], [], [])
    tops, bottoms = mp.swings(s)
    assert (tops, bottoms) == ([5, 17], [10, 23])
    assert mp.trend(s, 27, tops, bottoms) is None  # đáy ở nến 23 phải tới nến 28 mới xác nhận
    seen = mp.trend(s, 28, tops, bottoms)
    assert (seen["way"], seen["top"], seen["bottom"]) == (1, [5, 17], [10, 23])
    assert seen["broke"] == 0  # trendline đỉnh tại nến 28 là 25 + 4/12 × 11 = 28,7; đáy là 13 + 3/13 × 5 = 14,2



def test_trendline_position_still_holds_after_the_lines_cross():
    s = Shape([100.0] * 31, [], [])
    s.high[5], s.high[10], s.low[6], s.low[12] = 120, 110, 80, 86  # tại nến 30: đường đỉnh còn 70, đường đáy lên 104
    for price, broke in ((105, 1), (90, 0), (60, -1)):
        s.close[30] = price
        assert mp.trend(s, 30, [5, 10], [6, 12])["broke"] == broke


def test_vote_scoring_ignores_bars_that_close_later():
    candles = daily(dt.date(2026, 1, 5), 40)  # giá tăng đều
    days = [mp.utc_day(c["time"]).isoformat() for c in candles]
    seen = {"D": {"X": [(days[3], 1)]}, "W": {"X": [(days[5], -1)]}}
    up, down, right, rises, all_ = mp.score_votes({"X": candles}, seen, 1000)[1]
    # 14 mốc có đủ 26 phiên sau; phiên 0–2 chưa có tín hiệu, 3–4 chỉ khung ngày, từ phiên 5 hai khung ngược nhau.
    assert (up, down, right, rises, all_) == (2, 0, 2, 14, 14)
