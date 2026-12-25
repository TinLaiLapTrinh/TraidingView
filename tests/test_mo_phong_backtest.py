"""Test phần gộp khung và chống nhìn trước tương lai của ichimoku_forecast/mo_phong_backtest.py (không gọi mạng)."""

import datetime as dt
import importlib.util
import math
import random
import re
from pathlib import Path
from types import SimpleNamespace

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
        rows.append({"key": k, "time": k * 86400, "open": start, "high": max(start, price) * 1.005, "low": min(start, price) * 0.995,
                     "close": price, "volume": 1000 + 137 * (k % 11)})
    return rows


def watched(candles):
    """Series có xét đa khung: coi 1 giờ, 4 giờ, Ngày là cùng một dãy nến, nên Kijun và mây mỏng của cả ba trùng nhau."""
    zones = dict.fromkeys(("1h", "4h", "D"), mp.zone_rows("D", candles))
    return mp.Series("X", candles, mp.LOW, zones, [mp.closed_at("D", c) for c in candles], "D")


def test_forecast_does_not_see_the_future(walk):
    full = mp.walk_forward([mp.Series("X", walk, mp.LOW)], 60, mp.LOW)["X"]
    for end in (90, 170, 300):
        cut = mp.walk_forward([mp.Series("X", walk[: end + 1], mp.LOW)], 60, mp.LOW)["X"]
        assert cut[end] == full[end]


def test_scenarios_and_frames_do_not_see_the_future(walk):
    full, ends, marked = watched(walk), [mp.closed_at("D", c) for c in walk], 0
    for end in range(100, 300, 9):
        cut = watched(walk[: end + 1])
        assert mp.forecast_at(cut, end, None) == mp.forecast_at(full, end, None)
        marked += any("4 giờ" in name for aim in mp.forecast_at(full, end, None)[3]["plan"]["aims"] for name in aim["names"])
        # Khung khác có thêm nến đóng sau lúc này một giây: chưa được dùng.
        late = ([ends[end] + 1], [(1.0, {"k": 1, "from": 1.0, "to": 1.0, "twist": False})])
        assert mp.Series("X", walk, mp.LOW, {"W": late, "M": late}, ends, "D").frames_at(end) == []
    assert marked > 3


def test_line_without_enough_bars_has_no_forecast(walk):
    cuts = mp.walk_forward([mp.Series("X", walk, mp.LOW)], mp.LOW, mp.LOW)["X"]
    ready = lambda i: [line is not None for line in cuts[i][0]]  # noqa: E731 — Tenkan, Kijun, Senkou B, DG65, DG129
    assert ready(50) == [True, True, False, False, False]
    assert ready(63) == [True, True, True, False, False]
    assert ready(64) == [True, True, True, True, False]
    assert ready(128) == [True] * 5


def test_flat_and_trend_match_recomputing_the_line(walk):
    s = mp.Series("X", walk, mp.LOW)
    for i in (140, 260):
        ways, *_ = mp.forecast_at(s, i, None)
        for way, future in (("A", [s.close[i]] * mp.H), ("T", mp.project_price(s.close, i))):
            for li, (_, n) in enumerate(mp.LINES):
                line = mp.midline(s.high[: i + 1] + future, s.low[: i + 1] + future, n)
                assert ways[way][li] == pytest.approx(line[i + 1 :])


def test_wide_line_is_the_expected_midpoint_when_price_swings_both_ways(walk):
    s, i = mp.Series("X", walk, mp.LOW), 260
    ways, *_ = mp.forecast_at(s, i, None)
    c, atr = s.close[i], s.atr[i]

    def mean_max(a, size):  # tích phân số, để không dùng lại công thức trong code
        dz = 0.001
        return sum(max(a, size * (k + 0.5) * dz) * math.exp(-(((k + 0.5) * dz) ** 2) / 2) for k in range(9000)) * dz * 2 / math.sqrt(2 * math.pi)

    for li, (key, n) in enumerate(mp.LINES):
        for h in (1, 5, 10):
            drift = mp.LEAN[key] * (ways["T"][li][h - 1] - ways["A"][li][h - 1])
            if h >= n:  # cửa sổ không còn nến cũ nào
                assert ways["N"][li][h - 1] == pytest.approx(c + drift)
                continue
            up, down = max(s.high[i - n + h + 1 : i + 1]) - c, c - min(s.low[i - n + h + 1 : i + 1])
            size = mp.WIDE * atr * math.sqrt(h)
            assert ways["N"][li][h - 1] == pytest.approx(c + (mean_max(up, size) - mean_max(down, size)) / 2 + drift, abs=atr * 1e-4)


def plan(up, down, still, at=4, dest=()):
    """Kịch bản tối giản: hai vùng cách giá 2 và 3 ATR, mốc đứng yên. dest: mũi tên giá [(ATR quanh giá, %)]."""
    aims = [{"way": way, "away": away, "fixed": away, "own": False, "chance": chance, "at": at, "arrive": at, "goal": way * away}
            for way, away, chance in ((1, 2.0, up), (-1, 3.0, down))]
    return {"aims": aims, "still": still, "range": [-1.0, 1.0], "dest": [{"off": off, "chance": chance} for off, chance in dest]}


def test_main_path_goes_straight_to_the_main_price_arrow_at_the_last_bar():
    # Kịch bản chạm vùng trên dễ hơn nhưng đường giá đi theo mũi tên giá chính, như web
    assert mp.path_of(plan(0.5, 0.3, 0.2, dest=[(-2.6, 0.2), (1.3, 0.15)])) == pytest.approx([-0.1 * h for h in range(1, 27)])
    assert mp.path_of(plan(0.5, 0.3, 0.2)) == [0.0] * mp.H  # không có mũi tên giá: đứng yên


def test_price_arrows_point_where_the_close_lands_most_often_without_overlapping():
    # Giá 100, ATR 10: năm đoạn kết thúc quanh 110, ba đoạn quanh 90, hai đoạn ở 130
    close = [1.0, 1.02, 0.98, 1.01, 0.99, -1.0, -1.01, -0.99, 3.0, 3.0]
    found = mp.destinations(close, [1.0] * 10, 100.0, 10.0, (80.0, 135.0))
    assert [d["chance"] for d in found] == pytest.approx([0.5, 0.3, 0.2])
    assert all(abs(found[0]["price"] - c) <= 0.03 * c for c in (110, 110.2, 109.8, 110.1, 109.9))
    windows = sorted((d["price"] / 1.03, d["price"] / 0.97) for d in found)
    assert all(a[1] < b[0] for a, b in zip(windows, windows[1:]))  # khoảng trúng không chồng nhau
    assert mp.destinations(close, [0.0] * 10, 100.0, 10.0, (80.0, 135.0)) == []


def test_main_arrow_is_calibrated_and_backup_arrows_never_show_more():
    found = [{"price": 110.0, "chance": 0.30}, {"price": 90.0, "chance": 0.28}, {"price": 130.0, "chance": 0.05}]
    out = mp.arrows_of("D", found, 100.0, 10.0)
    main = 0.0449 + 0.6184 * 0.30  # H = 26 dùng hệ số đo ở 20 phiên, như web
    assert [d["chance"] for d in out] == pytest.approx([main, main])  # 28% bị chặn ở % mũi tên chính; 5% dưới LEAST bị bỏ
    assert [d["raw"] for d in out] == [0.30, 0.28] and [d["off"] for d in out] == pytest.approx([1.0, -1.0])
    assert [d["chance"] for d in mp.arrows_of("W", found, 100.0, 10.0)] == [0.30, 0.28]  # khung khác giữ số thô


def test_curve_follows_the_scenarios_that_end_at_the_main_level_and_lands_on_it():
    # Giá 100, ATR 10, tầm 2 nến: hai kịch bản kết thúc quanh 120, một ở 80, một đứng yên
    close = [[1.0, 0.5, -1.0, 0.0], [2.0, 2.02, -2.0, 0.0]]  # [nến][kịch bản], ATR quanh giá
    curve = mp.curve_of("W", close, [1.0] * 4, 100.0, 10.0, 2)
    level = curve["price"]
    assert curve["chance"] == curve["raw"] == pytest.approx(0.5)  # khung Tuần chưa hiệu chỉnh
    assert abs(level - 120) <= 0.03 * 120 and abs(level - 120.2) <= 0.03 * 120.2
    # nến 1: trung bình 110 và 105 của hai kịch bản trúng, nắn một nửa phần lệch của điểm cuối (trung bình 120,1)
    assert curve["path"] == pytest.approx([107.5 + (level - 120.1) / 2, level])
    assert mp.curve_of("W", close, [0.0] * 4, 100.0, 10.0, 2) is None


def test_curve_score_checks_the_close_at_the_end_of_each_reach():
    quiet = (105, 95, 100)
    p = plan(0.5, 0.3, 0.2)
    p["curves"] = {5: {"price": 110.0, "chance": 0.4}, 10: {"price": 101.0, "chance": 0.3}}
    s = flat_series([quiet] * 4 + [(112, 105, 108)] + [quiet] * 5)  # nến 5 đóng cửa 108, nến 10 đóng cửa 100
    total = {5: [0, 0, 0, 0.0, 0, 0], 10: [0, 0, 0, 0.0, 0, 0]}
    mp.score_curve(total, s, {0: ([], [], "", None, {"plan": p}), 1: ([], [], "", None, {"plan": None})}, 0)
    assert total[5] == pytest.approx([1, 1, 0, 0.4, 1, 1])  # trúng, lên quá 3% và giá thật cũng lên
    assert total[10] == pytest.approx([1, 1, 1, 0.3, 0, 0])  # 101 cách giá dưới 3%: đi ngang, không tính phía


def test_price_arrow_score_checks_the_close_after_26_bars():
    quiet = (105, 95, 100)
    p = plan(0.5, 0.3, 0.2)
    p["dest"] = [{"price": 110.0, "chance": 0.3}, {"price": 95.0, "chance": 0.2}]
    s = flat_series([quiet] * 25 + [(112, 105, 108)])  # nến 26 đóng cửa 108: cách 110 không quá 3% của 108
    total = [0, 0, 0, 0, 0.0, 0, 0, 0.0]
    mp.score_dest(total, s, {0: ([], [], "", None, {"plan": p}), 1: ([], [], "", None, {"plan": p})}, 0)  # mốc 1 chưa đủ 26 nến sau
    assert total == pytest.approx([1, 1, 0, 1, 0.3, 1, 0, 0.2])


def test_everything_is_about_the_next_26_bars(walk):
    s = watched(walk)
    ways, path, cloud, scene = mp.forecast_at(s, 300, None)
    assert {len(line) for way in ways.values() for line in way if line} | {len(path)} == {26}
    assert len(cloud["top"]) == 27  # mây tại nến này rồi 26 nến tới
    for aim in scene["plan"]["aims"]:
        assert 1 <= aim["at"] <= 26 and 1 <= aim["arrive"] <= 26 and 0.25 <= aim["away"] <= 8
        assert aim["way"] * aim["goal"] >= 0.25  # mũi tên dừng ở đúng phía của nó
    assert all(spot["k"] <= 26 for *_, spot in s.frames_at(300) if spot)


def counted(high, low, tops, bottoms):
    return SimpleNamespace(high=high, low=low, swings=(tops, bottoms))


def test_time_counts_start_at_the_swing_bar_itself():
    s = counted([], [], [100], [])
    # Nến đỉnh là nến số 1 nên số 9 là nến thứ 8 sau đỉnh. Đứng ở nến 105 (đỉnh vừa xác nhận): 8 − 5 = 3 nến nữa.
    first = mp.turns_of(s, 105, None)[0]
    assert first == {"h": 3, "score": 1, "cloud": False, "from": [(100, 9, True)]}  # nến 3 và 4 bằng điểm: lấy nến gần hơn
    assert [t["h"] for t in mp.turns_of(s, 105, None)] == [3, 10, 19]  # 17 rơi ở 11 và 26 ở 20, nhận sớm 1 nến
    assert mp.turns_of(s, 104, None) == []  # đỉnh ở nến 100 phải tới nến 105 mới biết
    assert [t["h"] for t in mp.turns_of(s, 105, {"k": 7})] == [3, 7, 11]  # khe mây cũng là một điểm
    assert (mp.turns_of(s, 105, {"k": 10})[0]["h"], mp.turns_of(s, 105, {"k": 10})[0]["score"]) == (10, 2)


def test_time_zone_is_where_most_counts_meet():
    # Đứng ở nến 200. Đỉnh 184: số 26 ở nến 209. Đỉnh 168: số 42 ở 209. Đáy 177: số 33 ở 209. Đáy 160: số 42 ở 201, số 65 ở 224.
    turns = mp.turns_of(counted([], [], [50, 168, 184], [160, 177]), 200, {"k": 8})
    assert (turns[0]["h"], turns[0]["score"], turns[0]["cloud"]) == (8, 4, True)  # 8, 9 bằng điểm: lấy nến gần hơn
    assert sorted(turns[0]["from"]) == [(168, 42, True), (177, 33, False), (184, 26, True)]
    assert len(turns) == 3 and all(abs(a["h"] - b["h"]) >= 4 for a in turns for b in turns if a is not b)
    # Chỉ 3 đỉnh và 3 đáy gần nhất được đếm.
    old = mp.turns_of(counted([], [], [50, 60, 168, 184], []), 200, None)
    assert {j for t in old for j, *_ in t["from"]} <= {60, 168, 184}


def test_arrival_is_the_counted_bar_closest_to_the_simulated_touch():
    turns = [{"h": 20, "score": 3}, {"h": 12, "score": 2}, {"h": 4, "score": 2}]
    assert mp.arrive_at(turns, 10, 2.0)["h"] == 12
    assert mp.arrive_at(turns, 16, 2.0)["h"] == 20  # cách đều 12 và 20: lấy nến nhiều số đếm hơn
    assert mp.arrive_at(turns, 5, 6.0)["h"] == 12  # tới nến 4 thì phải đi 6 ATR trong 4 nến
    assert mp.arrive_at([], 5, 2.0) is None


def test_arrow_lands_on_the_projected_kijun():
    kijun, turns = [[0.1 * h] * 3 for h in range(1, 27)], [{"h": 12, "score": 1}]
    aim = {"way": 1, "away": 1.4, "own": True, "at": 10}
    assert mp.landing(aim, kijun, [1.0] * 3, turns) == {"arrive": 12, "goal": pytest.approx(1.2)}  # Kijun dự phóng ở nến 12
    assert mp.landing({**aim, "own": False}, kijun, [1.0] * 3, turns)["goal"] == 1.4
    assert mp.landing({**aim, "way": -1}, kijun, [1.0] * 3, turns)["goal"] == -1.4  # Kijun đã sang phía bên kia giá
    assert mp.landing(aim, kijun, [1.0] * 3, [])["arrive"] == 10  # không trùng số đếm nào: theo mô phỏng


def test_moving_kijun_is_met_halfway():
    # Giá lên 0,5 ATR mỗi nến, Kijun từ 3 ATR đi về 0,2 mỗi nến: gặp nhau ở nến 5 (2,5 so với 2,2).
    edges, kijun = [[0.5 * h, 0.1] for h in range(1, mp.H + 1)], [[3.2 - 0.2 * h, 0.1] for h in range(1, mp.H + 1)]
    touch, level = mp.meet_kijun(1, edges, kijun)
    assert touch == [5, mp.H + 1] and level == [pytest.approx(2.2), None]  # đoạn thứ hai: Kijun về sát giá cũ, không tính là chạm


def test_bands_are_two_deviations_around_the_mean():
    upper, lower = mp.bollinger([10.0, 14.0] * 12)
    assert upper[:19] == lower[:19] == [None] * 19
    assert (upper[19], lower[23]) == pytest.approx((16, 8))  # trung bình 12, độ lệch chuẩn 2


def test_marks_are_every_frame_then_the_nearest_old_and_crowded_prices(walk):
    s = watched(walk)
    tops, bottoms = s.swings
    for i in range(140, 329, 9):
        c, gap, bars = s.close[i], s.atr[i], range(i - 128, i + 1)  # mốc gần nhất cách giá từ 1 ATR
        highs, lows = [s.high[j] for j in tops if j in bars and j <= i - 5], [s.low[j] for j in bottoms if j in bars and j <= i - 5]
        old, fib = highs + lows, [lows[-1] + r * (highs[-1] - lows[-1]) for r in (0.236, 0.382, 0.5, 0.618, 0.786)] if highs[-1] > lows[-1] else []
        low, size = min(s.low[j] for j in bars), (max(s.high[j] for j in bars) - min(s.low[j] for j in bars)) / 24
        rows = [0.0] * 24
        for j in bars:
            rows[min(23, int(((s.high[j] + s.low[j] + s.close[j]) / 3 - low) / size))] += s.volume[j]
        busy = [low + (r + 0.5) * size for r, v in enumerate(rows) if v >= 1.5 * sum(rows) / 24]
        edge = [s.line["spanB"][j] for j in range(i - 25, i + 1) if abs(s.line["spanA"][j] - s.line["spanB"][j]) >= s.atr[i]]  # mây 26 nến tới
        want = []
        for levels in (edge, old, fib, busy):
            want += [min(v for v in levels if v >= c + gap)] if any(v >= c + gap for v in levels) else []
            want += [max(v for v in levels if v <= c - gap)] if any(v <= c - gap for v in levels) else []
        marks, walls = mp.marks_of(s, i, mp.cloud_ahead(s, i))
        level = lambda off: c + off * s.atr[i]  # noqa: E731
        spot = mp.thin_cloud(s, i)
        main = [(name, level(off), pts, cloud) for off, name, pts, cloud in marks if pts > mp.OTHER]
        thin = [("khe mây" if spot["twist"] else "mây mỏng", pytest.approx((spot["from"] + spot["to"]) / 2), True)] if spot else []
        each = [("Kijun", pytest.approx(s.line["kijun"][i]), False), *thin]
        # Tầm 26 nến là dài hạn: khung Ngày (đang xem), Tuần, Tháng được 1 điểm, 1 giờ và 4 giờ chỉ AWAY_FRAME điểm.
        assert main == [(f"{name} {frame}", v, mp.AWAY_FRAME, cloud) for frame in ("1 giờ", "4 giờ") for name, v, cloud in each] + [
            (f"{name} Ngày", v, 1, cloud) for name, v, cloud in thin]
        rest = [(name, level(off), cloud) for off, name, pts, cloud in marks if pts <= mp.OTHER]
        bands = [v for v, way in ((s.bands[0][i], 1), (s.bands[1][i], -1)) if way * (v - c) > 0]
        assert [v for _, v, _ in rest] == pytest.approx([s.line["dg65"][i], s.line["dg129"][i], *want, *bands])
        assert not any(cloud for *_, cloud in rest)
        assert [name for _, name, *_ in walls[:2]] == ["DG65", "DG129"]


def test_same_numbers_as_the_web_version():
    """Cùng dãy nến và cùng số với tests/js/indicators.test.js: hai bản phải giữ chung một công thức."""
    price = lambda k: 1000 + 200 * math.sin(k / 23) + 60 * math.sin(k / 7) + k  # noqa: E731
    rows = [{"key": k, "time": k * 86400, "open": price(k - 1), "high": max(price(k - 1), price(k)) + 5 + k % 4,
             "low": min(price(k - 1), price(k)) - 5 - k % 3, "close": price(k), "volume": 1 + k % 5} for k in range(300)]

    def at(i):
        """Như trên web: 1 giờ, 4 giờ, Ngày là cùng dãy này, Tuần gộp từ nó, Tháng chưa đủ nến."""
        some = rows[: i + 1]
        days, weeks = mp.zone_rows("D", some), mp.merge(some, lambda c: (c["time"] // 86400 + 3) // 7)
        zones = {"1h": days, "4h": days, "D": days, **({"W": mp.zone_rows("W", weeks)} if len(weeks) >= 26 else {})}
        s = mp.Series("X", some, mp.LOW, zones, [mp.closed_at("D", c) for c in some], "D")
        return s, mp.forecast_at(s, i, None)

    s, (ways, _, cloud, _) = at(299)
    expected = ([1160.4325, 1178.5609, 1282.0161], [1160.4325, 1168.9743, 1200.1719], [1217.0411, 1217.0411, 1182.4014])
    for line, want in zip(ways["N"][2:], expected):
        assert [line[h - 1] for h in (1, 10, 26)] == pytest.approx(want, abs=1e-3)
    scenes = (
        (160, [1219.5574, 1240.929, 1253.9948], [1160.1116, 1224.0343, 1253.9948], (0.048594, 0.054408), 0.037715, (1152.4191, 1513.4731),
         (1260.4633, 0.516926, 4, 9, 1260.4633, "dải trên Bollinger + vùng phân phối giá", ""),
         (1214.9751, 0.445359, 7, 9, 1220.0318, "Kijun Ngày", "")),
        # Vùng trên là khe mây dù vùng Kijun Ngày gần giá hơn: vùng có mây luôn đứng trước.
        (219, [1232.3256, 1190.3095, 1171.571], [1292.4176, 1227.0323, 1172.4332], (0.17053, 0.569965), 0.237971, (952.8737, 1401.2371),
         (1338.3278, 0.147798, 14, 12, 1338.3278, "khe mây 1 giờ + khe mây 4 giờ + khe mây Ngày", "DG65, Senkou B mây dày"),
         (1160.7757, 0.61423, 6, 8, 1160.7757, "Kijun Tuần + DG129 + Fibonacci 0,5", "")),
        (230, [1188.4002, 1181.5838, 1141.6978], [1216.3884, 1182.2245, 1147.5038], (0.076396, 0.692956), 0.012128, (957.7634, 1272.4256),
         (1197.9918, 0.488835, 4, 3, 1204.5289, "Kijun Ngày + Fibonacci 0,786 + dải trên Bollinger + đỉnh cũ", ""),
         (1160.7757, 0.499037, 3, 3, 1160.7757, "Kijun Tuần + DG129", "")),
        (275, [1124.9904, 1186.9261, 1227.0862], [1107.8022, 1129.2197, 1229.515], (0.317696, 0.614758), 0.111814, (962.294, 1498.5743),
         (1250.683, 0.654307, 4, 11, 1250.683, "dải trên Bollinger", ""),
         (1093.8602, 0.23388, 12, 11, 1093.8602, "khe mây 1 giờ + khe mây 4 giờ + khe mây Ngày", "DG65, Senkou B mây dày")),
        (299, [1290.9949, 1307.7427, 1377.6935], [1269.3564, 1299.463, 1367.3829], (0.081953, 0.150325), 0.245163, (1190.0807, 1555.6638),
         (1438.4476, 0.34212, 12, 15, 1438.4476, "vùng phân phối giá", ""),
         (1265.173, 0.412716, 9, 15, 1265.173, "Kijun 1 giờ + Kijun 4 giờ + vùng phân phối giá", "")),
    )
    arrows = {  # mũi tên giá [giá, % hiện ra, % mô phỏng] và vùng vận động [thấp, cao] ở nến 1, 10, 26
        160: ([[1291.3654, 0.232876, 0.303972], [1203.0733, 0.232876, 0.25582], [1508.5228, 0.128858, 0.128858]],
              [[1232.0306, 1249.941], [1173.0284, 1359.5736], [1152.4191, 1513.4731]]),
        219: ([[1139.4103, 0.169656, 0.20174], [1245.8286, 0.169656, 0.193523], [977.4203, 0.109073, 0.109073]],
              [[1181.1373, 1201.5987], [1080.067, 1291.393], [952.8737, 1401.2371]]),
        230: ([[1126.823, 0.210077, 0.267105], [1227.5365, 0.20584, 0.20584], [1028.1267, 0.132672, 0.132672]],
              [[1170.5342, 1188.3046], [1076.6988, 1244.8715], [957.7634, 1272.4256]]),
        275: ([[1317.4822, 0.155433, 0.17874], [1129.1286, 0.152986, 0.152986], [1455.8519, 0.141941, 0.141941]],
              [[1207.1917, 1234.0504], [1092.4603, 1359.6084], [962.294, 1498.5743]]),
        299: ([[1418.5126, 0.208451, 0.264475], [1518.2792, 0.208451, 0.226311], [1247.6991, 0.172142, 0.172142]],
              [[1315.4631, 1337.358], [1240.619, 1443.5717], [1190.0807, 1555.6638]]),
    }
    curves = {  # đường dự đoán T+10: [giá điểm cuối, % hiện ra, % mô phỏng, giá ở nến 1, 5, 10]
        160: [1228.8507, 0.397427, 0.468598, 1237.3412, 1231.7556, 1228.8507],
        219: [1192.021, 0.330953, 0.38152, 1192.272, 1193.335, 1192.021],
        230: [1179.6484, 0.359538, 0.418965, 1181.311, 1182.5256, 1179.6484],
        275: [1223.8117, 0.289202, 0.32683, 1221.0942, 1223.0076, 1223.8117],
        299: [1344.5338, 0.339816, 0.39313, 1327.037, 1333.2471, 1344.5338],
    }
    for i, tenkan, kijun, odds, still, span, *aims in scenes:
        s, (ways, _, cloud, scene) = at(i)
        c, atr, found = s.close[i], s.atr[i], scene["plan"]
        dest, band = arrows[i]
        ten = found["curves"][10]
        assert [ten["price"], *(ten["path"][h - 1] for h in (1, 5, 10))] == pytest.approx([curves[i][0], *curves[i][3:]], abs=1e-3)
        assert (ten["chance"], ten["raw"]) == pytest.approx(curves[i][1:3], abs=1e-5)
        assert found["curves"][26]["price"] == found["dest"][0]["price"]  # tầm 26 là mũi tên giá chính
        assert [d["price"] for d in found["dest"]] == pytest.approx([d[0] for d in dest], abs=1e-3)
        assert [v for d in found["dest"] for v in (d["chance"], d["raw"])] == pytest.approx([v for d in dest for v in d[1:]], abs=1e-5)
        assert [max(0.0, c + atr * v) for h in (1, 10, 26) for v in found["band"][h - 1]] == pytest.approx(sum(band, []), abs=1e-3)
        assert mp.path_of(found)[-1] * atr + c == pytest.approx(dest[0][0], abs=1e-3)
        for line, want in zip(ways["M"], (tenkan, kijun)):
            assert [line[h - 1] for h in (1, 10, 26)] == pytest.approx(want, abs=1e-3)
        assert scene["pass"] == pytest.approx(odds, abs=1e-5)
        assert found["still"] == pytest.approx(still, abs=1e-5)
        assert [c + atr * v for v in found["range"]] == pytest.approx(span, abs=1e-3)
        for aim, (level, chance, when, arrive, goal, names, walls) in zip(found["aims"], aims):
            assert c + aim["way"] * aim["away"] * atr == pytest.approx(level, abs=1e-3)
            assert c + aim["goal"] * atr == pytest.approx(goal, abs=1e-3)
            assert aim["chance"] == pytest.approx(chance, abs=1e-5)
            assert (aim["at"], aim["arrive"], " + ".join(aim["names"]), ", ".join(aim["walls"])) == (when, arrive, names, walls)
    assert (cloud["side"], cloud["thick"], cloud["through"]) == pytest.approx((1, 3.086133, 0.077151), abs=1e-5)
    for i, k, twist, low, high in ((299, 1, False, 1102.4792, 1107.2725), (152, 9, True, 980.7199, 980.7199)):
        spot = mp.thin_cloud(s, i)
        assert (spot["k"], spot["twist"]) == (k, twist)
        assert (spot["from"], spot["to"]) == pytest.approx((low, high), abs=1e-3)


def test_tenkan_and_kijun_always_use_simulation_once_there_are_enough_past_moves(walk):
    cuts = mp.walk_forward([mp.Series("X", walk, mp.LOW)], 60, mp.LOW)["X"]
    # Đoạn giá cũ đầu tiên bắt đầu ở nến 14 (có ATR), cách nhau 2 nến, dài 26 nến: đủ 30 đoạn ở nến 14 + 58 + 26 = 98.
    assert [cuts[i][2][:2] for i in (97, 98, 329)] == ["NN", "MM", "MM"]
    assert cuts[97][3] is None and cuts[98][3]["side"] in (-1, 0, 1)
    assert set("".join(cut[2][2:] for cut in cuts.values())) <= set(mp.METHODS)


def test_pass_through_score_compares_told_and_real(walk):
    s = mp.Series("X", walk, mp.LOW)
    total = [[0, 0.0, 0] for _ in range(5)]
    edge = [max(a, b) for a, b in zip(s.line["spanA"][51:], s.line["spanB"][51:])]
    i = next(j for j in range(100, 300) if s.close[j] < min(s.line["spanA"][j - 26], s.line["spanB"][j - 26]))  # giá dưới mây
    crossed = any(s.close[j] > edge[j - 26 - 51] for j in range(i + 1, i + 27))
    cuts = {k: ([], [], "", {"side": -1, "through": 0.35}) for k in (i, 305)}  # mốc 305 chưa đủ 26 nến sau
    cuts[i + 1] = ([], [], "", {"side": 0, "through": None})
    mp.score_cross(total, s, cuts, 0)
    assert total == [[0, 0.0, 0], [1, 0.35, int(crossed)], [0, 0.0, 0], [0, 0.0, 0], [0, 0.0, 0]]


def test_dagger_score_compares_told_and_real(walk):
    s, i = mp.Series("X", walk, mp.LOW), 200
    later, level, c = s.close[201:227], s.line["dg65"][i], s.close[i]
    over = max(later) > level if level > c else min(later) < level
    cuts = {k: ([], [], "", None, {"plan": None, "pass": [0.5, None]}) for k in (i, 305)}  # mốc 305 chưa đủ 26 nến sau
    total = [[0, 0.0, 0] for _ in range(5)]
    mp.score_pass(total, s, cuts, 0)
    assert total == [[0, 0.0, 0], [0, 0.0, 0], [1, 0.5, int(over)], [0, 0.0, 0], [0, 0.0, 0]]


def flat_series(moves):
    """Giá đứng ở 100, ATR 10, rồi đi theo `moves` = [(đỉnh, đáy, đóng cửa)] từ nến 1. Kijun đứng ở 130."""
    bars = [(100, 100, 100), *moves]
    return SimpleNamespace(high=[b[0] for b in bars], low=[b[1] for b in bars], close=[b[2] for b in bars], atr=[10.0] * len(bars), line={"kijun": [130.0] * len(bars)})


def test_favored_frames_are_small_for_short_reach_and_large_for_long_reach():
    assert mp.favored("D") == ("D", "W", "M")  # H = 26 nến: dài hạn
    assert mp.favored("D", 10) == ("1h", "4h", "D")
    assert mp.favored("W", 10) == ("4h", "D", "W")
    assert mp.favored("1h", 26) == mp.favored("15m", 26) == ("1h", "4h", "D")
    assert mp.favored("M", 26) == ("D", "W", "M")


def test_target_prefers_a_cloud_zone_even_when_a_nearer_zone_scores_more():
    # Hai đoạn giá, theo ATR: đoạn 0 lên tới 3, đoạn 1 chỉ tới 1,5. Vùng gần (1,2 – 1,4) cả hai đoạn chạm, vùng mây ở 2,5 chỉ đoạn 0 chạm.
    rows = [[min(3.0, 0.2 * (k + 1)), min(1.5, 0.2 * (k + 1))] for k in range(mp.H)]
    scene = {"high": rows, "low": [[-v for v in row] for row in rows], "weights": [1.0, 1.0]}
    near = [(1.2, "DG65", mp.OTHER, False), (1.3, "đỉnh cũ", mp.OTHER, False), (1.4, "vùng phân phối giá", mp.OTHER, False)]
    cloud = [(2.5, "mây mỏng Ngày", 1, True)]
    aim = lambda marks, beyond=0: mp.aim_of(1, scene, None, 0, marks, 1, beyond=beyond)  # noqa: E731
    assert aim(near)["names"] == ["DG65", "đỉnh cũ", "vùng phân phối giá"]
    best = aim(near + cloud)  # theo điểm × sức nặng thì vùng gần hơn (0,75 × 2 > 1 × 1), nhưng vùng có mây đứng trước
    assert (best["names"], best["away"], best["cloud"], best["score"]) == (["mây mỏng Ngày"], 2.5, 1, 1)
    assert aim(near + cloud, beyond=0.5)["score"] == 1.5  # Kijun khung ưu tiên đã ở sau giá: vùng mây thêm điểm
    assert aim(near, beyond=0.5)["score"] == pytest.approx(0.75)  # vùng không có mây thì không cộng


def test_scene_score_asks_which_zone_was_touched_first():
    quiet, p = (105, 95, 100), plan(0.65, 0.25, 0.1)  # vùng trên 120, vùng dưới 70
    rest = [quiet] * 26
    assert mp.first_touch(flat_series([quiet, (121, 99, 101), (101, 60, 65)] + rest), 0, p) == (0, 2)
    assert mp.first_touch(flat_series([quiet, (119, 70, 99)] + rest), 0, p) == (1, 2)
    assert mp.first_touch(flat_series([(125, 65, 99)] + rest), 0, p) == (1, 1)  # chạm cả hai trong một nến: đóng cửa dưới giá cũ
    assert mp.first_touch(flat_series(rest), 0, p) == (2, 26)
    assert mp.first_touch(flat_series(rest[:25]), 0, p) == (None, None)  # chưa đủ nến để kết luận
    own = plan(0.65, 0.25, 0.1)
    own["aims"][0].update(fixed=None, own=True)
    assert mp.first_touch(flat_series([(121, 99, 101), (131, 99, 101)] + rest), 0, own) == (0, 2)  # vùng chỉ có Kijun, đang ở 130

    s = flat_series([quiet, (121, 99, 101)] + rest)
    total = {"main": [[0, 0.0, 0] for _ in range(10)], "range": [0, 0]}
    mp.score_scene(total, s, {0: ([], [], "", None, {"plan": p}), 5: ([], [], "", None, {"plan": p}), 1: ([], [], "", None, {"plan": None})}, 0)
    assert total["main"][6] == [1, 0.65, 1] and sum(cell[0] for cell in total["main"]) == 1
    assert total["range"] == [1, 1]


def test_dagger_odds_count_weighted_scenarios(walk):
    s, i = mp.Series("X", walk, mp.LOW), 260
    scene = mp.scenarios(s, i)
    for level in (1.3, -0.8):
        hit, total = 0.0, 0.0
        for way in (1, -1):
            for m in range(mp.SAMPLES):
                j = i - mp.H - 2 * (mp.SAMPLES - 1 - m)  # cũ nhất trước, như thứ tự trọng số
                moves = [way * (s.close[j + h] - s.close[j]) / s.atr[j] for h in range(1, mp.H + 1)]
                weight = scene["weights"][m + (0 if way > 0 else mp.SAMPLES)]
                total += weight
                hit += weight * (max(moves) > level if level > 0 else min(moves) < level)
        assert mp.chance_of(scene, level) == pytest.approx(hit / total)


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
    width = [4.0] * (n - 1 - mp.SHIFT) + widths + [widths[-1]] * (mp.SHIFT + 1 - len(widths))
    return Shape(close, [100 + w / 2 for w in width], [100 - w / 2 for w in width])


def test_cloud_gap_points_from_price_to_the_twist():
    widths = [4.0] * 9 + [2.0, -2.0]  # đổi màu giữa nến thứ 9 và 10
    assert mp.cloud_gap(gap_shape(130.0, widths), 59) == {"k": 10, "level": 100.0, "dir": -1}
    assert mp.cloud_gap(gap_shape(70.0, widths), 59) == {"k": 10, "level": 100.0, "dir": 1}
    assert mp.cloud_gap(gap_shape(130.0, [4.0] * 25 + [2.0, -2.0]), 59)["k"] == 26  # nến cuối của tầm dự báo


def test_cloud_gap_needs_breakout_twist_and_thin_cloud():
    widths = [4.0] * 9 + [2.0, -2.0]
    assert mp.cloud_gap(gap_shape(101.0, widths), 59) is None  # còn trong mây
    assert mp.cloud_gap(gap_shape(130.0, [4.0] * 11), 59) is None  # mây không xoắn
    assert mp.cloud_gap(gap_shape(130.0, [4.0] * 9 + [30.0, -30.0]), 59) is None  # xoắn bằng bước nhảy, chỗ đó dày 3 ATR
    above = gap_shape(130.0, widths)
    above.close = [130.0] * 60
    assert mp.cloud_gap(above, 59) is None  # ở trên mây đã lâu, không phải vừa vượt


def test_thin_cloud_prefers_the_nearest_twist_then_the_thinnest_place():
    twist = [40.0] * 9 + [2.0, -3.0, -40.0]
    assert mp.thin_cloud(gap_shape(100.0, twist), 59) == {"k": 9, "from": 99.0, "to": 101.0, "twist": True}  # giá chưa vượt mây vẫn thấy
    pinch = [40.0] * 5 + [6.0, 40.0]
    assert mp.thin_cloud(gap_shape(130.0, pinch), 59) == {"k": 5, "from": 97.0, "to": 103.0, "twist": False}
    assert mp.thin_cloud(gap_shape(130.0, [40.0]), 59) is None  # mây dày suốt
    assert mp.thin_cloud(gap_shape(130.0, [40.0] * 5 + [-40.0]), 59) is None  # đổi màu bằng một bước nhảy
    assert mp.thin_cloud(gap_shape(130.0, [6.0] + [40.0] * 26), 59) is None  # chỗ mỏng ở ngay nến này, không phải ở phía trước
    assert mp.thin_cloud(gap_shape(130.0, pinch), mp.SHIFT - 1) is None  # chưa đủ nến


def test_frames_are_matched_by_closing_time():
    day, quarter = daily(dt.date(2026, 12, 18), 1)[0], session((2026, 12, 18))[-1]
    assert mp.closed_at("D", day) == mp.closed_at("15m", quarter) == vn_key(2026, 12, 18, 8)  # 15 giờ VN


def test_trend_uses_only_confirmed_swings():
    path = [10, 12, 14, 16, 18, 20, 18, 16, 14, 12, 11, 12, 14, 16, 18, 20, 22, 24, 22, 20, 18, 16, 15, 14, 16, 18, 20, 22, 24]
    s = Shape([float(v) for v in path], [], [])
    tops, bottoms = mp.swings(s)
    assert (tops, bottoms) == ([5, 17], [10, 23])
    assert mp.trend(s, 27, tops, bottoms) is None  # đáy ở nến 23 phải tới nến 28 mới xác nhận
    assert mp.trend(s, 28, tops, bottoms) == 1


def test_trend_needs_both_tops_and_bottoms_to_agree():
    s = Shape([100.0] * 31, [], [])
    for tops, bottoms, way in (((110, 120), (80, 86), 1), ((120, 110), (86, 80), -1), ((120, 110), (80, 86), 0)):
        (s.high[5], s.high[10]), (s.low[6], s.low[12]) = tops, bottoms
        assert mp.trend(s, 30, [5, 10], [6, 12]) == way


def squeezed(closes):
    """Nến ngày từ chuỗi giá đóng cửa, mỗi nến một ngày."""
    return [{"time": k * 86400, "open": c, "high": c, "low": c, "close": c, "volume": 1} for k, c in enumerate(closes)]


def test_band_alert_starts_when_the_band_widens_and_lasts_three_bars():
    calm = [100 + (k % 2) for k in range(40)]
    candles = squeezed(calm + [110, 90, 110, 90, 110, 90, 110, 90])
    opened, *_ = mp.band_events("D", candles)
    assert opened == (mp.closed_at("D", candles[40]), mp.closed_at("D", candles[43]), 1)  # nến 40 là nến đầu tiên giá bung ra
    assert mp.band_events("D", squeezed(calm)) == []


def test_band_alert_also_marks_a_closing_band_and_does_not_see_the_future():
    candles = squeezed([100 + 10 * (k % 2) for k in range(30)] + [105 + 0.1 * (k % 2) for k in range(40)])
    events = mp.band_events("D", candles)
    assert [way for *_, way in events] == [-1]
    for end in range(30, 70):  # thêm nến sau thì các lần báo trước đó không đổi lúc bắt đầu và chiều
        now = mp.closed_at("D", candles[end])
        known = [(start, way) for start, _, way in events if start <= now]
        assert [(start, way) for start, _, way in mp.band_events("D", candles[: end + 1])] == known


def test_packed_alerts_say_since_when_the_band_can_be_judged():
    candles = squeezed([100 + (k % 2) for k in range(40)] + [120, 80])
    packed = mp.pack_bands("D", candles)
    assert packed["from"] == mp.closed_at("D", candles[24])  # 20 nến để có dải, thêm 5 nến để so
    assert packed["rows"][-1][1] is None  # chưa đủ 3 nến sau đó nên vẫn đang báo


def test_sector_index_weighs_by_size_and_skips_single_stock_sectors():
    day = 86400
    candles = {"A": {0: 10, day: 11}, "B": {0: 10, day: 10}, "C": {0: 5, day: 6}}
    universe = [("A", "Thép", 300), ("B", "Thép", 100), ("C", "Một mã", 50), ("Z", "Thép", 900), ("A2", None, 1)]
    rows = mp.sector_rows(universe, candles)
    assert list(rows) == ["Thép"]  # Z không có nến, ngành một mã thì bỏ
    weights = mp.capped_weights({"A": 300.0, "B": 100.0})
    assert rows["Thép"][day] / rows["Thép"][0] == pytest.approx(1 + 0.1 * weights["A"])


def test_page_borrows_the_drawing_bar_and_its_styles_from_the_web_app():
    bar, css = mp.cut_out(*mp.DRAW_BAR), mp.cut_out(*mp.DRAW_CSS)
    assert bar.count("<div") == bar.count("</div>") == 1 and "{" not in bar  # trọn một khối, không lẫn mã Jinja
    # Nút do chart-drawings.js dựng vào khối rỗng này (buildBar), ở cả web lẫn trang backtest
    drawings = (mp.ROOT / "app" / "static" / "js" / "chart-drawings.js").read_text(encoding="utf-8")
    assert 'id="draw-bar"' in bar and "<button" not in bar and "function buildBar(bar)" in drawings
    assert css.count("{") == css.count("}") and ".draw-bar button" in css and ".draw-menu" in css and ".draw-bar .dg" in css
    # Biến màu mà phần CSS mượn dùng phải có trong :root của trang backtest, thiếu thì màu, bóng đổ mất mà không báo lỗi
    borrowed = css + mp.cut_out(*mp.SNAP_CSS) + mp.cut_out(*mp.SPLIT_CSS)
    for name in set(re.findall(r"var\((--[\w-]+)", borrowed)):
        assert f"{name}:" in mp.TEMPLATE, name
    with pytest.raises(RuntimeError):
        mp.cut_out(mp.DRAW_CSS[0], "/* đoạn không có */", "x")


def test_page_borrows_the_layout_picker_and_split_bars_from_the_web_app():
    snap, split = mp.cut_out(*mp.SNAP_CSS), mp.cut_out(*mp.SPLIT_CSS)
    assert snap.count("{") == snap.count("}") and ".snap span" in snap
    assert split.count("{") == split.count("}") and ".split-bar.x" in split and ".split-bar.y" in split
    # Mỗi kiểu chia của web phải có đủ việc cho từng ô, nếu không trang sẽ có ô trống
    web = (mp.ROOT / "app" / "static" / "js" / "chart-layout.js").read_text(encoding="utf-8")
    kinds = dict(re.findall(r"^    (\w+): \{ name: .*rows: \[([\d, ]+)\] \}", web, re.M))
    places = dict(re.findall(r"(\w+): \[([^\]]+)\]", re.search(r"const PLACES = \{(.*)\};", mp.TEMPLATE)[1]))
    assert len(kinds) == 6 and places.keys() == kinds.keys()
    for kind, rows in kinds.items():
        cells = [name.strip(' "') for name in places[kind].split(",")]
        assert len(cells) == sum(map(int, rows.split(","))) == len(set(cells)) and "main" in cells


def test_page_embeds_every_file_a_web_script_needs_before_it():
    """Trang không có require: file nào một file nhúng cần lúc nạp thì phải được nhúng trước nó."""
    seen = set()
    for path in mp.PAGE_JS:
        for need in re.findall(r'require\("\./([\w/-]+\.js)"\)', path.read_text(encoding="utf-8")):
            assert (path.parent / need).resolve() in seen, f"{path.name} cần {need}"
        seen.add(path.resolve())


def test_template_has_one_slot_for_each_part_the_script_fills_in():
    # main() thay bằng str.replace: thiếu chỗ trống thì trang ra thiếu phần mà không báo lỗi
    for slot in ("__LIB__", "__INDICATORS__", "__DRAW_BAR__", "__DRAW_CSS__", "__META__", "__FRAMES__"):
        assert mp.TEMPLATE.count(slot) == 1, slot


def test_comparison_lines_up_days_and_keeps_sectors_out_of_intraday():
    candles = daily(dt.date(2026, 11, 2), 35)
    hours = [c for d in (17, 18) for c in mp.intraday_frame("1h", session((2026, 12, d)), dt.datetime(2026, 12, 18, 20))]
    sector = {c["time"]: 2.0 * c["close"] for c in candles[5:]}  # ngành có nến muộn hơn chỉ số 5 phiên
    indexes = {"D": {"VNINDEX": candles}, "1h": {"VNINDEX": hours}}
    stock = {c["time"]: 3.0 * c["close"] for c in candles}
    out = mp.compare_rows(["D", "W", "1h"], indexes, {"Thép": sector}, {"SSI": stock}, dt.datetime(2026, 12, 18, 20), 32)
    assert len(out["D"]["days"]) == 32 and out["D"]["days"][-1] == "2026-12-18"
    assert out["D"]["index"]["VNINDEX"][-2:] == [34, 35] and out["D"]["sector"]["Thép"][:3] == [None, None, 12]
    assert out["W"]["sector"]["Thép"][-1] == 70 and out["W"]["index"] == {}
    assert out["D"]["stock"]["SSI"][-1] == 105 and out["W"]["stock"]["SSI"][-1] == 105
    assert out["1h"]["sector"] == out["1h"]["stock"] == {} and out["1h"]["days"] == [c["key"] for c in hours]


def js_items(text):
    """ITEMS của một file JS → {tên mục: (chỉ báo, tham số, màu)}, chỉ đọc các phần hai bên phải giống nhau."""
    body = re.search(r"const ITEMS = \{\n(.*?)\n  \};", text.replace("\r\n", "\n"), re.S)[1]
    out = {}
    for key, period, color in re.findall(r"(\w+): average\((\d+), \"(#\w+)\"\)", body):
        out[key] = ("ma", f"period: {period}", f'ma: "{color}"')
    starts = list(re.finditer(r"^    (\w+): \{", body, re.M))
    for start, after in zip(starts, [m.start() for m in starts[1:]] + [len(body)]):
        item = body[start.end():after]
        part = lambda name: (re.search(name + r": \{ (.*?) \}", item) or ["", ""])[1]  # noqa: B023, E731
        out[start[1]] = (re.search(r'def: "([\w-]+)"', item)[1], part("params"), part("colors"))
    return out


def test_web_chart_has_the_same_indicator_groups():
    """Hàng nút khối lượng và 6 nhóm có ở cả trang này và biểu đồ của web: tên, thứ tự, chỉ báo, tham số, màu phải khớp."""
    web = (PATH.parent.parent / "app" / "static" / "js" / "indicators" / "groups.js").read_text(encoding="utf-8")
    groups = lambda text: re.findall(r'\{ id: "(\w+)", name: "([^"]+)",(.*?) items: \[([^\]]+)\]', text)  # noqa: E731
    here = [(gid, name, "ichimoku: true" in flags, re.findall(r"\w+", items)) for gid, name, flags, items in groups(mp.TEMPLATE)]
    there = []
    for gid, name, _, items in groups(web):
        keys = re.findall(r"\w+", items)
        there.append((gid, name, "ichimoku" in keys, [k for k in keys if k != "ichimoku"]))
    assert len(here) == 7
    assert there == here

    mine, live = js_items(mp.TEMPLATE), js_items(web)
    assert live.pop("ichimoku") == ("ichimoku-forecast", "", "")
    assert live == mine
