"""Số liệu Price Action cho trợ lý AI (app/services/price_action.py): hàm thuần, nến giả."""

import pytest

from app.services import price_action as pa
from app.services.assistant import build_context, clean_view

DAY = 86400
T0 = 1766361600  # 22/12/2025 00:00 UTC
BASE = 100_000.0


def flat(n, volume=1_000_000):
    """n nến đứng yên: mở = đóng = 100.000, cao/thấp cách 500 (ATR14 = 1.000)."""
    return [[T0 + i * DAY, BASE, BASE + 500, BASE - 500, BASE, volume] for i in range(n)]


def put(candles, i, o=None, h=None, l=None, c=None, v=None):
    """Sửa nến thứ i (giữ thời gian), trả lại chính danh sách."""
    t, o0, h0, l0, c0, v0 = candles[i]
    candles[i] = [t, o0 if o is None else o, h0 if h is None else h, l0 if l is None else l, c0 if c is None else c,
                  v0 if v is None else v]
    return candles


def test_pivots_need_n_bars_on_the_right_and_keep_equal_left():
    candles = put(flat(20), 10, l=98_000)
    assert [p for p in pa.pivots(candles) if p["kind"] == "L"] == [{"i": 10, "price": 98_000, "kind": "L"}]
    assert pa.pivots(candles[:13]) == []  # mới có 2 nến bên phải: chưa xác nhận
    equal = put(put(flat(20), 8, h=101_000), 9, h=101_000)  # hai nến liền cùng đỉnh: nến sau vẫn là đỉnh (bằng nến trái)
    assert [p["i"] for p in pa.pivots(equal) if p["kind"] == "H"] == [9]


def test_structure_breaks_and_protected_low():
    candles = flat(40)
    put(candles, 10, l=98_000)  # đáy xoay
    put(candles, 15, h=101_000)  # đỉnh xoay
    put(candles, 25, h=102_000, c=101_500)  # đóng cửa vượt đỉnh 101.000: phá cấu trúc đầu tiên, đáy 98.000 được bảo vệ
    st = pa.structure(candles, pa.pivots(candles))
    assert st["trend"] == 1
    first = st["breaks"][0]
    assert (first["i"], first["way"], first["level"], first["kind"]) == (25, 1, 101_000, "phá cấu trúc đầu tiên")
    assert st["protected"]["price"] == 98_000
    early = put(flat(20), 10, h=101_000)
    put(early, 12, c=101_500, h=101_600)  # nến 12 đóng cửa trên đỉnh nến 10, nhưng đỉnh đó chỉ xác nhận ở nến 13
    assert all(b["i"] != 12 for b in pa.structure(early, pa.pivots(early))["breaks"])  # không nhìn trước tương lai


def test_sweep_run_and_failed_break_are_told_apart():
    sweep = put(flat(40), 20, l=98_000)
    put(sweep, 35, l=97_500)  # râu thủng đáy 98.000, đóng cửa lại ngay trong phiên
    stats = [{"vol_ratio": 1.0}] * 40
    e = pa.events(sweep, pa.pivots(sweep), pa.atr(sweep), stats)[-1]
    assert (e["i"], e["way"], e["kind"], e["outside"], e["back"]) == (35, -1, "quét rồi quay lại", 0, 35)

    run = put(flat(40), 20, h=101_000)
    put(run, 34, h=101_800, c=101_600, v=2_000_000)  # đóng cửa trên 101.000 ≥ 0,25 ATR, KL 2 × TB20
    put(run, 35, c=101_500, h=101_700)  # phiên sau vẫn đóng cửa bên trên
    stats = [{"vol_ratio": 1.0}] * 34 + [{"vol_ratio": 2.0}, {"vol_ratio": 1.0}]
    stats += [{"vol_ratio": 1.0}] * (40 - len(stats))
    for k in range(36, 40):
        put(run, k, c=101_400, h=101_600, l=101_100)
    e = pa.events(run, pa.pivots(run), pa.atr(run), stats)[-1]
    assert (e["i"], e["kind"], e["back"]) == (34, "lấy rồi đi tiếp", None)

    failed = put(flat(40), 20, h=101_000)
    for k in (33, 34, 35):
        put(failed, k, c=101_200, h=101_300)  # 3 phiên đóng cửa ngoài, KL thường
    put(failed, 36, c=BASE)  # rồi mới quay lại
    e = pa.events(failed, pa.pivots(failed), pa.atr(failed), [{"vol_ratio": 1.0}] * 40)[-1]
    assert (e["kind"], e["outside"], e["back"]) == ("phá vỡ thất bại", 3, 36)


def test_levels_cluster_equal_highs_and_drop_swept_ones():
    candles = flat(60)
    put(candles, 20, h=102_000)
    put(candles, 30, h=102_100)  # lệch 100 ≤ 0,25 ATR: đỉnh bằng nhau
    put(candles, 40, l=97_000)
    put(candles, 45, l=98_000)
    put(candles, 50, l=97_900)  # thủng đáy 98.000 của nến 45: đáy đó đã bị quét
    rows = pa.levels(candles, pa.pivots(candles), pa.atr(candles))
    above = [x for x in rows if x["side"] > 0]
    assert above[0]["price"] == 102_100 and above[0]["count"] == 2 and above[0]["priority"] == 1
    assert "đỉnh bằng nhau" in above[0]["kind"]
    below = [x["price"] for x in rows if x["side"] < 0]
    assert 98_000 not in below and 97_900 in below and 97_000 in below


def test_chain_after_sweep_reaches_structure_shift():
    candles = flat(40)
    put(candles, 20, l=98_000)  # đáy cần quét
    put(candles, 31, h=101_000)  # đỉnh phụ trước cú quét
    put(candles, 34, l=97_500)  # quét, đóng cửa lại ngay
    put(candles, 35, o=BASE, h=102_100, l=99_900, c=102_000)  # dịch chuyển: thân 2.000 ≥ 1,5 ATR, đóng sát đỉnh, vượt đỉnh phụ
    candles = candles[:36]
    atrs = pa.atr(candles)
    sweep = next(e for e in pa.events(candles, pa.pivots(candles), atrs, [{"vol_ratio": 1.0}] * 36) if e["kind"] == "quét rồi quay lại")
    ch = pa.chain(candles, sweep, pa.pivots(candles, pa.MINOR_N), atrs)
    assert (ch["way"], ch["sweep"], ch["extreme"], ch["displacement"], ch["shift"], ch["minor"]) == (1, 34, 97_500, 35, 35, 101_000)
    assert ch["state"] == "đủ B1–B4, chờ giá lùi" and ch["leg_mid"] == pytest.approx((102_100 + 97_500) / 2)
    put(candles, 35, c=97_000, l=96_900, o=99_000, h=99_100)  # đóng cửa dưới cực trị cú quét: hủy chuỗi
    assert pa.chain(candles, sweep, pa.pivots(candles, pa.MINOR_N), pa.atr(candles))["state"] == "hủy"


def test_liquidity_uses_median_value_and_needs_volume():
    candles = flat(20)
    put(candles, 19, v=50_000_000)  # phiên đột biến không kéo trung vị
    liq = pa.liquidity(candles)
    assert liq["median"] == BASE * 1_000_000 and liq["order"] == pytest.approx(0.05 * BASE * 1_000_000)
    assert liq["hold"] == pytest.approx(0.10 * BASE * 1_000_000)
    missing = flat(20)
    missing[5][5] = None  # một phiên thiếu KL
    assert pa.liquidity(missing) is None


def test_context_has_price_action_section():
    candles = flat(40)
    put(candles, 20, l=98_000)
    put(candles, 34, l=97_500)
    text = build_context("HOSE:FPT", clean_view({"res": "D", "candles": candles}), now=T0)
    assert "### Số liệu Price Action" in text
    assert "thủng đáy 98.000 (xoay ngày 11/01/2026) → **quét rồi quay lại**" in text
    assert "chỉ râu vượt, đóng cửa lại ngay trong phiên" in text
    assert "Lọc thanh khoản: GTGD20 (trung vị giá trị khớp 20 phiên) 100,00 tỷ đồng" in text
    index = build_context("HOSE:VNINDEX", clean_view({"res": "D", "candles": candles}), info={"type": "index"}, now=T0)
    assert "### Số liệu Price Action" in index and "Lọc thanh khoản" not in index  # chỉ số: KL × giá không phải giá trị khớp
    intraday = build_context("HOSE:FPT", clean_view({"res": "60", "candles": candles}), now=T0)
    assert "khung trong phiên chỉ để tham khảo" in intraday and "Lọc thanh khoản" not in intraday


def smc_series(flip):
    """Dãy giá có nhiều lần phá cấu trúc, cùng dãy với tests/js/smc.test.js; flip: lật ngược (300 − giá) để có cả chiều tăng."""
    import math

    out, prev = [], 100.0
    for k in range(260):
        close = (100 + 15 * math.sin(k / 9) + 6 * math.sin(k / 3.1) + 0.05 * k + 9 * math.tanh((k % 41 - 20) / 2) * (k % 82 < 41)
                 - 9 * math.tanh((k % 31 - 15) / 2) * (k % 62 >= 31))
        close = 300 - close if flip else close
        o = prev if k else close
        out.append([k * 86400, o, max(o, close) + 1 + (k % 3) * 0.5, min(o, close) - 1 - (k % 2) * 0.5, close, 1000])
        prev = close
    return out


def test_structure_and_zones_match_the_smc_drawing_on_the_chart():
    """Cùng số với static/js/indicators/smc.js (CHoCH, BOS, OB vẽ trên trang backtest)."""
    from app.services.wyckoff import atr

    names = {"BOS (tiếp diễn)": "bos", "đảo chiều cấu trúc": "choch", "phá cấu trúc đầu tiên": "first"}
    cases = (
        (0, 100, -1, [[19, 1, "first", 108.5134, 8], [41, -1, "choch", 102.0546, 37], [45, -1, "bos", 98.2897, 41], [82, -1, "bos", 110.4786, 75]],
         [["FVG", -1, 107.5388, 113.7685, 82], ["order block", -1, 114.0557, 117.4024, 80]]),
        (1, 60, 1, [[19, -1, "first", 191.9866, 7], [41, 1, "choch", 198.1864, 35], [45, 1, "bos", 202.2103, 41]],
         [["FVG", 1, 195.416, 198.2184, 41], ["order block", 1, 191.5261, 195.416, 40]]),
    )
    for flip, cut, trend, breaks, zones in cases:
        some = smc_series(flip)[: cut + 1]
        struct = pa.structure(some, pa.pivots(some))
        assert struct["trend"] == trend
        assert [[b["i"], b["way"], names[b["kind"]], b["pivot"]] for b in struct["breaks"]] == [[i, w, k, p] for i, w, k, _, p in breaks]
        assert [b["level"] for b in struct["breaks"]] == pytest.approx([x[3] for x in breaks], abs=1e-4)
        found = pa.zones(some, atr(some), struct)
        assert [(z["kind"], z["way"], z["i"]) for z in found] == [(k, w, i) for k, w, _, _, i in zones]
        assert [v for z in found for v in (z["low"], z["high"])] == pytest.approx([v for z in zones for v in z[2:4]], abs=1e-4)
    kinds = [b["kind"] for b in pa.structure(smc_series(0), pa.pivots(smc_series(0)))["breaks"]]
    assert [names[k] for k in kinds].count("choch") == 7 and len(kinds) == 12
