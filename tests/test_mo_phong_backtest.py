"""Test phần gộp khung và chống nhìn trước tương lai của ichimoku_forecast/mo_phong_backtest.py (không gọi mạng)."""

import datetime as dt
import importlib.util
import math
import random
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


def plan(up, down, still, at=4):
    """Kịch bản tối giản: hai vùng cách giá 2 và 3 ATR, mốc đứng yên."""
    aims = [{"way": way, "away": away, "fixed": away, "own": False, "chance": chance, "at": at} for way, away, chance in ((1, 2.0, up), (-1, 3.0, down))]
    return {"aims": aims, "still": still, "range": [-1.0, 1.0]}


def test_main_path_goes_straight_to_the_likelier_zone_then_stays():
    assert mp.path_of(plan(0.5, 0.3, 0.2)) == pytest.approx([0.5, 1.0, 1.5] + [2.0] * 7)
    assert mp.path_of(plan(0.3, 0.5, 0.2)) == pytest.approx([-0.75, -1.5, -2.25] + [-3.0] * 7)
    assert mp.path_of(plan(0.3, 0.3, 0.4)) == [0.0] * mp.H  # dễ xảy ra nhất là không chạm vùng nào


def test_everything_is_about_the_next_ten_bars(walk):
    s = watched(walk)
    ways, path, cloud, scene = mp.forecast_at(s, 300, None)
    assert {len(line) for way in ways.values() for line in way if line} | {len(path)} == {10}
    assert len(cloud["top"]) == 11  # mây tại nến này rồi 10 nến tới, dù đã biết trước 26 nến
    assert all(1 <= aim["at"] <= 10 and 0.25 <= aim["away"] <= 8 * math.sqrt(10 / 26) for aim in scene["plan"]["aims"])
    assert all(spot["k"] <= 10 for *_, spot in s.frames_at(300) if spot)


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
        c, gap, bars = s.close[i], s.atr[i] * math.sqrt(10 / 26), range(i - 128, i + 1)  # mốc gần nhất cách giá từ 0,62 ATR
        old = [s.high[j] for j in tops if j in bars and j <= i - 5] + [s.low[j] for j in bottoms if j in bars and j <= i - 5]
        low, size = min(s.low[j] for j in bars), (max(s.high[j] for j in bars) - min(s.low[j] for j in bars)) / 24
        rows = [0.0] * 24
        for j in bars:
            rows[min(23, int(((s.high[j] + s.low[j] + s.close[j]) / 3 - low) / size))] += s.volume[j]
        busy = [low + (r + 0.5) * size for r, v in enumerate(rows) if v >= 1.5 * sum(rows) / 24]
        edge = [s.line["spanB"][j] for j in range(i - 25, i - 15) if abs(s.line["spanA"][j] - s.line["spanB"][j]) >= s.atr[i]]  # mây 10 nến tới
        want = []
        for levels in (edge, old, busy):
            want += [min(v for v in levels if v >= c + gap)] if any(v >= c + gap for v in levels) else []
            want += [max(v for v in levels if v <= c - gap)] if any(v <= c - gap for v in levels) else []
        marks, walls = mp.marks_of(s, i, mp.cloud_ahead(s, i))
        level = lambda off: c + off * s.atr[i]  # noqa: E731
        spot = mp.thin_cloud(s, i)
        main = [(name, level(off)) for off, name, main in marks if main]
        thin = [("khe mây" if spot["twist"] else "mây mỏng", pytest.approx((spot["from"] + spot["to"]) / 2))] if spot else []
        each = [("Kijun", pytest.approx(s.line["kijun"][i])), *thin]
        assert main == [(f"{name} {frame}", v) for frame in ("1 giờ", "4 giờ") for name, v in each] + [(f"{name} Ngày", v) for name, v in thin]
        rest = [(name, level(off)) for off, name, main in marks if not main]
        bands = [v for v, way in ((s.bands[0][i], 1), (s.bands[1][i], -1)) if way * (v - c) > 0]
        assert [v for _, v in rest] == pytest.approx([s.line["dg65"][i], s.line["dg129"][i], *want, *bands])
        assert [name for _, name, _ in walls[:2]] == ["DG65", "DG129"]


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
    expected = ([1160.4325, 1164.5253, 1178.5609], [1160.4325, 1164.5253, 1168.9743], [1217.0411, 1217.0411, 1217.0411])
    for line, want in zip(ways["N"][2:], expected):
        assert [line[h - 1] for h in (1, 5, 10)] == pytest.approx(want, abs=1e-3)
    scenes = (
        (160, [1219.553, 1231.487, 1238.2929], [1160.1072, 1191.3331, 1221.8019], (0, 0), 0.19099, (1128.86, 1349.1703),
         (1260.4633, 0.460317, 3, "dải trên Bollinger + vùng phân phối giá", ""), (1199.0997, 0.348692, 6, "Kijun Ngày", "")),
        (230, [1188.4002, 1188.2492, 1186.5915], [1216.3884, 1197.7343, 1187.2322], (0.019561, 0.37308), 0.070017, (1084.7898, 1276.5958),
         (1196.688, 0.522049, 3, "Kijun Ngày + vùng phân phối giá + dải trên Bollinger + đỉnh cũ", ""), (1160.7757, 0.407934, 3, "Kijun Tuần + DG129", "")),
        (275, [1124.8821, 1149.974, 1186.4368], [1107.6939, 1110.2885, 1128.7303], (0.129601, 0.51003), 0.257902, (1092.4603, 1358.6441),
         (1250.683, 0.439026, 3, "dải trên Bollinger", ""), (1170.833, 0.303072, 4, "Kijun Tuần + Senkou B mây dày", "")),
        (299, [1290.9949, 1294.3232, 1299.9178], [1269.3564, 1284.3418, 1291.6381], (0, 0.11), 0.354924, (1211.1524, 1435.2206),
         (1369.1593, 0.346715, 5, "", ""), (1265.173, 0.29836, 6, "Kijun 1 giờ + Kijun 4 giờ + vùng phân phối giá", "")),
    )
    for i, tenkan, kijun, odds, still, span, *aims in scenes:
        s, (ways, _, cloud, scene) = at(i)
        c, atr, found = s.close[i], s.atr[i], scene["plan"]
        for line, want in zip(ways["M"], (tenkan, kijun)):
            assert [line[h - 1] for h in (1, 5, 10)] == pytest.approx(want, abs=1e-3)
        assert scene["pass"] == pytest.approx(odds, abs=1e-5)
        assert found["still"] == pytest.approx(still, abs=1e-5)
        assert [c + atr * v for v in found["range"]] == pytest.approx(span, abs=1e-3)
        for aim, (level, chance, when, names, walls) in zip(found["aims"], aims):
            assert c + aim["way"] * aim["away"] * atr == pytest.approx(level, abs=1e-3)
            assert aim["chance"] == pytest.approx(chance, abs=1e-5)
            assert (aim["at"], " + ".join(aim["names"]), ", ".join(aim["walls"])) == (when, names, walls)
    assert (cloud["side"], cloud["thick"], cloud["through"]) == pytest.approx((1, 0.940356, 0), abs=1e-5)
    for i, k, twist, low, high in ((299, 1, False, 1102.4792, 1107.2725), (152, 9, True, 980.7199, 980.7199)):
        spot = mp.thin_cloud(s, i)
        assert (spot["k"], spot["twist"]) == (k, twist)
        assert (spot["from"], spot["to"]) == pytest.approx((low, high), abs=1e-3)


def test_tenkan_and_kijun_always_use_simulation_once_there_are_enough_past_moves(walk):
    cuts = mp.walk_forward([mp.Series("X", walk, mp.LOW)], 60, mp.LOW)["X"]
    # Đoạn giá cũ đầu tiên bắt đầu ở nến 14 (có ATR), cách nhau 2 nến, dài 10 nến: đủ 30 đoạn ở nến 14 + 58 + 10 = 82.
    assert [cuts[i][2][:2] for i in (81, 82, 329)] == ["NN", "MM", "MM"]
    assert cuts[81][3] is None and cuts[82][3]["side"] in (-1, 0, 1)
    assert set("".join(cut[2][2:] for cut in cuts.values())) <= set(mp.METHODS)


def test_pass_through_score_compares_told_and_real(walk):
    s = mp.Series("X", walk, mp.LOW)
    total = [[0, 0.0, 0] for _ in range(5)]
    edge = [max(a, b) for a, b in zip(s.line["spanA"][51:], s.line["spanB"][51:])]
    i = next(j for j in range(100, 300) if s.close[j] < min(s.line["spanA"][j - 26], s.line["spanB"][j - 26]))  # giá dưới mây
    crossed = any(s.close[j] > edge[j - 26 - 51] for j in range(i + 1, i + 11))
    cuts = {k: ([], [], "", {"side": -1, "through": 0.35}) for k in (i, 322)}  # mốc 322 chưa đủ 10 nến sau
    cuts[i + 1] = ([], [], "", {"side": 0, "through": None})
    mp.score_cross(total, s, cuts, 0)
    assert total == [[0, 0.0, 0], [1, 0.35, int(crossed)], [0, 0.0, 0], [0, 0.0, 0], [0, 0.0, 0]]


def test_dagger_score_compares_told_and_real(walk):
    s, i = mp.Series("X", walk, mp.LOW), 200
    later, level, c = s.close[201:211], s.line["dg65"][i], s.close[i]
    over = max(later) > level if level > c else min(later) < level
    cuts = {k: ([], [], "", None, {"plan": None, "pass": [0.5, None]}) for k in (i, 322)}  # mốc 322 chưa đủ 10 nến sau
    total = [[0, 0.0, 0] for _ in range(5)]
    mp.score_pass(total, s, cuts, 0)
    assert total == [[0, 0.0, 0], [0, 0.0, 0], [1, 0.5, int(over)], [0, 0.0, 0], [0, 0.0, 0]]


def flat_series(moves):
    """Giá đứng ở 100, ATR 10, rồi đi theo `moves` = [(đỉnh, đáy, đóng cửa)] từ nến 1. Kijun đứng ở 130."""
    bars = [(100, 100, 100), *moves]
    return SimpleNamespace(high=[b[0] for b in bars], low=[b[1] for b in bars], close=[b[2] for b in bars], atr=[10.0] * len(bars), line={"kijun": [130.0] * len(bars)})


def test_scene_score_asks_which_zone_was_touched_first():
    quiet, p = (105, 95, 100), plan(0.65, 0.25, 0.1)  # vùng trên 120, vùng dưới 70
    rest = [quiet] * 10
    assert mp.first_touch(flat_series([quiet, (121, 99, 101), (101, 60, 65)] + rest), 0, p) == (0, 2)
    assert mp.first_touch(flat_series([quiet, (119, 70, 99)] + rest), 0, p) == (1, 2)
    assert mp.first_touch(flat_series([(125, 65, 99)] + rest), 0, p) == (1, 1)  # chạm cả hai trong một nến: đóng cửa dưới giá cũ
    assert mp.first_touch(flat_series(rest), 0, p) == (2, 10)
    assert mp.first_touch(flat_series(rest[:9]), 0, p) == (None, None)  # chưa đủ nến để kết luận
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
    assert mp.cloud_gap(gap_shape(130.0, [4.0, *widths]), 59) is None  # đổi màu ở nến thứ 11: ngoài tầm dự báo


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
    assert mp.thin_cloud(gap_shape(130.0, [40.0] * 11 + [6.0, 40.0]), 59) is None  # chỗ mỏng ở nến thứ 11: ngoài tầm dự báo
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
    seen = mp.trend(s, 28, tops, bottoms)
    assert (seen["way"], seen["top"], seen["bottom"]) == (1, [5, 17], [10, 23])
    assert seen["broke"] == 0  # trendline đỉnh tại nến 28 là 25 + 4/12 × 11 = 28,7; đáy là 13 + 3/13 × 5 = 14,2



def test_trendline_position_still_holds_after_the_lines_cross():
    s = Shape([100.0] * 31, [], [])
    s.high[5], s.high[10], s.low[6], s.low[12] = 120, 110, 80, 86  # tại nến 30: đường đỉnh còn 70, đường đáy lên 104
    for price, broke in ((105, 1), (90, 0), (60, -1)):
        s.close[30] = price
        assert mp.trend(s, 30, [5, 10], [6, 12])["broke"] == broke
