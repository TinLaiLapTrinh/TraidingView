"""Test mốc giá của trang Tín hiệu (services/trade_levels.py) và nhóm tiêu chí "Điểm mua" của bộ lọc: trendline dưới, hỗ trợ cứng,
dao găm, VPVR (khớp bản JS), chọn mục tiêu đủ biên, cắt lỗ theo ATR. Dữ liệu tự dựng, không gọi mạng, không đụng database."""

import math

import pytest

from app.services import filters, trade_levels as tl
from app.services.filter_criteria import CRITERIA, Series


def path(points):
    """[(chỉ số, giá đóng cửa)] -> giá đóng cửa từng phiên nội suy thẳng giữa các mốc."""
    out = []
    for (i0, p0), (i1, p1) in zip(points, points[1:]):
        for i in range(i0, i1):
            out.append(p0 + (p1 - p0) * (i - i0) / (i1 - i0))
    out.append(points[-1][1])
    return out


def candles(closes, spread=1.0, volume=500_000, start=1_700_000_000):
    """Nến (t, o, h, l, c, v): mở cửa = đóng cửa phiên trước, cao/thấp lệch `spread` quanh thân nến."""
    out = []
    for i, c in enumerate(closes):
        o = closes[i - 1] if i else c
        out.append((start + i * 86400, o, max(o, c) + spread, min(o, c) - spread, c, volume))
    return out


def series(cs):
    return Series("AAA", *[list(col) for col in zip(*cs)])


def check(cid, cs, **params):
    cond = filters.normalize_condition({"id": cid, "params": params})
    return CRITERIA[cid]["test"](series(cs), None, cond["params"], {})


def js_candles(n=300, seed=11):
    """Cùng bộ sinh nến với tests/test_filters.py (LCG 16807)."""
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


# ---------- Mốc giá ----------
def test_volume_profile_matches_js():
    # Số mốc lấy từ static/js/indicators/vpvr.js chạy bằng Node ngày 26/12/2026 (120 nến cuối, 50 hàng, Value Area 70%).
    vp = tl.volume_profile(js_candles())
    assert vp["poc"] == pytest.approx(31406.38592522238, rel=1e-12)
    assert vp["vah"] == pytest.approx(34490.19067430226, rel=1e-12)
    assert vp["val"] == pytest.approx(30677.486620894408, rel=1e-12)
    assert vp["nodes"] and all(vp["val"] - 5000 < x < vp["vah"] + 5000 for x in vp["nodes"])


def test_pick_target_first_level_with_enough_margin():
    levels = [{"price": 26000, "src": "BB trên"}, {"price": 28500, "src": "dao găm 65"}, {"price": 30000, "src": "VPVR POC"},
              {"price": 27900, "src": "đỉnh Price Action"}]
    # Giá vào 25.000, ATR 1.000: cắt lỗ 23.000, cần lời ≥ 1,5 × 2.000 = 3.000 -> mốc đầu tiên từ 28.000
    assert tl.stop_of(25000, 1000) == 23000
    assert tl.pick_target(levels, 25000, 1000) == (28500, "dao găm 65")
    price, src = tl.pick_target(levels, 29000, 1000)  # không còn mốc nào đủ biên
    assert price == 32000 and "chưa có cản đủ biên" in src
    assert tl.pick_target(levels, 25000, None) == (None, None)


def test_trendline_through_rising_lows():
    cs = candles(path([(0, 110), (10, 96), (17, 115), (25, 101), (33, 118), (38, 108), (39, 106.5)]))
    line = tl.trendline(cs)
    # Mở cửa = đóng cửa phiên trước nên phiên ngay sau đáy có cùng giá thấp; đỉnh/đáy xoay lấy phiên bằng nhau bên phải:
    # phiên 11 (thấp 95), phiên 26 (thấp 100) -> dốc 1/3 mỗi phiên, tới phiên 39 = 100 + 13/3
    assert (line["low1"], line["low2"]) == (95, 100)
    assert line["value"] == pytest.approx(100 + 13 / 3)
    falling = candles(path([(0, 110), (10, 101), (17, 115), (25, 96), (33, 118), (39, 108)]))
    assert tl.trendline(falling) is None  # đáy sau thấp hơn: không phải trendline tăng


def test_hard_supports_group_repeated_pivots():
    cs = candles(path([(0, 120), (10, 100.5), (20, 120), (30, 100.8), (40, 125), (50, 112), (60, 125)]))
    a = tl.last_atr(cs)
    sups = tl.hard_supports(cs, a)
    near100 = [x for x in sups if 99 <= x["price"] <= 100.5]
    assert near100 and near100[0]["count"] == 2  # hai đáy 99,5 và 99,8 gom thành một vùng


def test_daggers_and_resistances_sources():
    cs = js_candles()
    dg = tl.daggers(cs)
    highs, lows = [c[2] for c in cs], [c[3] for c in cs]
    assert dg[65] == pytest.approx((max(highs[-65:]) + min(lows[-65:])) / 2)
    assert dg[129] == pytest.approx((max(highs[-129:]) + min(lows[-129:])) / 2)
    levels = tl.resistances(cs)
    srcs = {x["src"] for x in levels}
    assert {"đỉnh Price Action", "VPVR POC", "VPVR VAH", "dao găm 65", "dao găm 129", "BB trên"} <= srcs
    # Mây ở nến cuối = Senkou tính 26 phiên trước (như mây vẽ trên biểu đồ); Kijun 17 phiên
    by = {x["src"]: x["price"] for x in levels}
    mid = lambda a, b: (max(highs[a:b]) + min(lows[a:b])) / 2  # noqa: E731
    assert by["Kijun"] == pytest.approx(mid(-17, None))
    assert by["mây Ichimoku (Senkou B)"] == pytest.approx(mid(-52, -26))
    assert by["mây Ichimoku (Senkou A)"] == pytest.approx((mid(-35, -26) + mid(-43, -26)) / 2)
    assert any(s.startswith("đỉnh 52 tuần") for s in srcs)
    p = tl.plan(cs)
    assert p["atr"] > 0 and p["levels"]


# ---------- Tiêu chí "Điểm mua" ----------
def test_entry_trendline_touch_with_support():
    closes = path([(0, 110), (10, 96), (17, 115), (25, 101), (33, 118), (38, 108), (39, 106.5)])
    cs = candles(closes)
    v = 100 + 13 / 3
    cs[-1] = (cs[-1][0], 106.0, 107.0, v + 0.1, 106.8, 500_000)  # chạm đường, rút chân, đóng nửa trên
    ok, _, text = check("entry_trendline", cs)
    assert ok is True and "Trendline dưới" in text
    cs[-1] = (cs[-1][0], 106.0, 107.0, v + 0.1, v + 0.3, 500_000)  # đóng sát đáy phiên: chưa có lực đỡ
    assert check("entry_trendline", cs)[0] is False
    cs[-1] = (cs[-1][0], 112.0, 113.0, 110.0, 112.5, 500_000)  # còn xa đường
    assert check("entry_trendline", cs)[0] is False


def test_entry_hard_support_after_sharp_drop():
    closes = path([(0, 120), (10, 100.5), (20, 120), (30, 100.8), (40, 125), (50, 112), (60, 125), (69, 103)])
    cs = candles(closes)
    cs.append((cs[-1][0] + 86400, 102.5, 103.5, 100.0, 103.0, 500_000))  # rơi về vùng ~100, đóng trên
    ok, value, text = check("entry_hard_support", cs)
    assert ok is True and "hỗ trợ cứng" in text and "có nến đỡ" in text and value >= tl.DROP_ATR
    assert check("entry_hard_support", cs, drop=10)[0] is False  # đòi giảm 10 ATR: chưa đủ
    cs[-1] = (cs[-1][0], 102.5, 103.5, 100.0, 100.5, 500_000)  # nến đỏ đóng sát đáy phiên: chưa có lực đỡ
    ok, _, text = check("entry_hard_support", cs)
    assert ok is False and "chưa có nến đỡ" in text


def test_entry_falling_flow_needs_volume_and_green_candle():
    closes = path([(0, 100), (30, 130), (40, 112)])
    cs = candles(closes, volume=400_000)
    t = cs[-1][0] + 86400
    cs.append((t, 111.0, 114.5, 110.5, 114.0, 1_000_000))  # nến xanh, KL 2,5 lần TB20
    ok, ratio, text = check("entry_falling_flow", cs)
    assert ok is True and ratio == pytest.approx(2.5) and "Đang rơi" in text
    cs[-1] = (t, 111.0, 114.5, 110.5, 114.0, 500_000)  # KL chỉ 1,25 lần
    assert check("entry_falling_flow", cs)[0] is False
    cs[-1] = (t, 114.0, 114.5, 110.5, 111.0, 1_000_000)  # nến đỏ
    assert check("entry_falling_flow", cs)[0] is False


def test_entry_dagger_after_sharp_drop():
    closes = path([(0, 100), (70, 80), (110, 120), (138, 126), (146, 104)])
    cs = candles(closes)
    cs.append((cs[-1][0] + 86400, cs[-1][4], cs[-1][2], cs[-1][3], cs[-1][4], 500_000))  # chỗ cho phiên cuối
    dg = tl.daggers(cs)[65]
    t = cs[-1][0]
    cs[-1] = (t, dg + 1.5, dg + 2.0, dg + 0.1, dg + 1.8, 500_000)
    assert tl.daggers(cs)[65] == pytest.approx(dg)  # phiên cuối không đổi dao găm (không phải cao/thấp nhất 65 phiên)
    ok, _, text = check("entry_dagger", cs)
    assert ok is True and "dao găm 65" in text
    cs[-1] = (t, dg + 1.5, dg + 2.0, dg + 0.1, dg + 0.3, 500_000)  # đóng trên dao găm nhưng sát đáy phiên: chưa có nến đỡ
    ok, _, text = check("entry_dagger", cs)
    assert ok is False and "chưa có nến đỡ" in text
    cs[-1] = (t, dg + 1.5, dg + 2.0, dg + 0.1, dg - 0.5, 500_000)  # đóng cửa thủng dao găm
    assert check("entry_dagger", cs)[0] is False


def test_entry_criteria_not_enough_bars():
    short = candles([100 + i for i in range(10)])
    for cid in ("entry_trendline", "entry_hard_support", "entry_falling_flow", "entry_dagger"):
        assert check(cid, short)[0] in (None, False)
