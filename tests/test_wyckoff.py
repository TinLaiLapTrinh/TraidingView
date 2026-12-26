"""Số liệu Wyckoff cho trợ lý AI (app/services/wyckoff.py): hàm thuần, nến giả."""

import pytest

from app.services import wyckoff
from app.services.assistant import build_context, clean_view

DAY = 86400
T0 = 1766361600  # 22/12/2025 00:00 UTC


def bar(i, close, spread=1000.0, volume=1_000_000):
    """Nến thứ i: mở = đóng, cao/thấp cách đóng nửa biên độ."""
    return [T0 + i * DAY, close, close + spread / 2, close - spread / 2, close, volume]


def path(closes, volumes=None):
    volumes = volumes or [1_000_000] * len(closes)
    return [bar(i, c, volume=v) for i, (c, v) in enumerate(zip(closes, volumes))]


def test_atr_is_wilder_and_none_until_enough_bars():
    candles = path([100_000.0] * 20)  # TR luôn 1.000
    values = wyckoff.atr(candles)
    assert values[:13] == [None] * 13
    assert values[13] == pytest.approx(1000) and values[-1] == pytest.approx(1000)
    candles.append([T0 + 20 * DAY, 100_000, 103_000, 100_000, 103_000, 1])  # TR 3.000: RMA = 1.000 + (3.000 − 1.000) / 14
    assert wyckoff.atr(candles)[-1] == pytest.approx(1000 + 2000 / 14)


def test_volume_ratio_excludes_the_bar_itself():
    volumes = [1_000_000] * 20 + [3_000_000]
    stats = wyckoff.bar_stats(path([100_000.0] * 21, volumes))
    assert stats[19]["vol_ratio"] is None  # chưa đủ 20 nến trước
    assert stats[20]["vol_avg"] == 1_000_000 and stats[20]["vol_ratio"] == pytest.approx(3.0)  # cao trào không tự kéo trung bình
    assert stats[20]["spread_ratio"] == pytest.approx(1.0) and stats[20]["close_pos"] == pytest.approx(0.5)
    missing = wyckoff.bar_stats(path([100_000.0] * 22, [None] + [1_000_000] * 21))
    assert missing[20]["vol_ratio"] is None  # 20 nến trước có một nến thiếu KL
    assert missing[21]["vol_ratio"] == pytest.approx(1.0)  # cửa sổ đã qua nến thiếu


def test_swings_and_waves_follow_atr_reversals():
    # ATR = 1.000 (biên độ cố định, bước nhỏ): tăng 20 nến, giảm 10 nến, rồi nhích lên 1 nến (< 2 ATR).
    closes = [100_000.0] * 14 + [100_000.0 + 500 * k for k in range(1, 21)] + [110_000.0 - 500 * k for k in range(1, 11)]
    closes.append(closes[-1] + 500)
    volumes = [1_000_000] * len(closes)
    volumes[20] = 5_000_000
    candles = path(closes, volumes)
    pivots = wyckoff.swings(candles)
    kinds = [(i, kind, ok) for i, _, kind, ok in pivots]
    assert kinds[-2] == (33, "H", True) and kinds[-1] == (43, "L", False)  # đỉnh 110.000 đã xác nhận, đáy cuối chưa
    assert pivots[-2][1] == pytest.approx(110_500)  # giá cao của nến đỉnh

    rows = wyckoff.waves(candles, pivots)
    up, down, tail = rows[-3], rows[-2], rows[-1]
    assert up["up"] and up["state"] == "done" and up["end"] == 33
    assert not down["up"] and down["state"] == "extreme" and down["bars"] == 10
    assert tail["state"] == "tail" and tail["start"] == 43 and tail["end"] == 44
    assert sum(r["volume"] for r in rows if r["start"] < 20 <= r["end"]) >= 5_000_000  # KL cộng theo sóng chứa nến 20


def test_volume_events_keep_largest_in_time_order():
    volumes = [1_000_000] * 40
    volumes[25], volumes[30], volumes[35] = 2_000_000, 4_000_000, 2_000_000  # nến 35: TB20 = 1,2 triệu (gồm nến 25, 30)
    candles = path([100_000.0] * 40, volumes)
    stats = wyckoff.bar_stats(candles)
    assert wyckoff.volume_events(candles, stats) == [25, 30, 35]
    assert wyckoff.volume_events(candles, stats, limit=2) == [25, 30]  # 2 nến KL lớn nhất, xếp lại theo thời gian
    assert wyckoff.volume_events(candles, stats, window=8) == [35]


def test_relative_strength_uses_common_sessions_only():
    stock = path([100_000.0 + 1000 * i for i in range(30)])
    index = [[T0 + i * DAY, 0, 0, 0, 1500.0, 0] for i in range(29)]  # chỉ số chưa có phiên cuối của mã
    rs = wyckoff.relative_strength(stock, index)
    assert rs["last_time"] == T0 + 28 * DAY and rs["common"] == 29  # không so giá hôm nay của mã với chỉ số hôm qua
    k, s, i = rs["rows"][0]
    assert k == 20 and s == pytest.approx((128_000 / 108_000 - 1) * 100) and i == pytest.approx(0)
    assert rs["ratio_position"] == pytest.approx(1.0)
    assert wyckoff.relative_strength(stock, [[T0 - DAY, 0, 0, 0, 1500.0, 0]]) is None


def test_context_has_wyckoff_section_and_extra_columns():
    candles = path([100_000.0 + 100 * i for i in range(60)])
    text = build_context("HOSE:FPT", clean_view({"res": "D", "candles": candles}), now=T0,
                         market_note="không lấy được VNINDEX từ VNDirect (lỗi)")
    assert "### Số liệu Wyckoff" in text and "KL lớn ≥ 1,5 × TB20" in text
    assert "- Vùng giá: 60 nến cao 106.400 (19/02/2026) / thấp 99.500 (22/12/2025), đóng cửa cuối ở 93% khoảng" in text
    assert "Lưu ý: không lấy được VNINDEX từ VNDirect (lỗi)" in text
    assert "| KL × TB20 | biên độ × ATR14)" in text and "19/02/2026 | 105.900 | 106.400 | 105.400 | 105.900 | 1,00 triệu | 1,00 | 1,00" in text
    intraday = build_context("HOSE:FPT", clean_view({"res": "60", "candles": candles}), now=T0)
    assert "khung trong phiên nhiễu hơn" in intraday and "Thị trường chung" not in intraday
