"""Test 5 chiến lược Ichimoku Trịnh Phát (services/ichimoku_tp.py), cổng Chikou thoáng, luật thoát và tiêu chí ichimoku_tp của
bộ lọc. Khung dựng từ nến đứng giá (mọi đường = 100, ATR đặt lại 1) rồi sửa từng mảng cho đúng tình huống, để mỗi test chỉ xét
một điều kiện. Không gọi mạng, không đụng database."""

import pytest

from app.services import filters, ichimoku_tp as itp
from app.services.filter_criteria import CRITERIA, Series

P = dict(itp.DEFAULTS)
N = 220
I = N - 1  # nến đang xét
POS = I - itp.SHIFT  # vị trí Chikou


def frame(n=N, price=100.0):
    """Nến đứng giá: Tenkan, Kijun, mây, dao găm đều bằng `price`, không có đỉnh xoay; ATR đặt lại 1 cho dễ tính."""
    cs = [(1_700_000_000 + k * 86400, price, price + 1, price - 1, price, 1000) for k in range(n)]
    f = itp.Frame(cs)
    f.atr = [1.0] * n
    return f


def test_flat_len():
    assert itp.flat_len([1, 2, 2, 2], 3) == 3
    assert itp.flat_len([1, 2, 2, 3], 3) == 1
    assert itp.flat_len([None, 2], 0) == 0


# ---------- Chikou thoáng ----------
def test_chikou_clear_and_blockers():
    f = frame()
    assert itp.chikou_clear(f, I, P) == (True, None)  # mọi đường bằng Chikou: không có gì nằm trên
    f.sa[POS + 2], f.sb[POS + 2] = 100.5, 102.0  # mây dày 1,5 ATR, đáy cách Chikou 0,5 ATR, ở 2 phiên tới
    ok, b = itp.chikou_clear(f, I, P)
    assert ok is False and b["kind"] == "mây dày" and b["pos"] == 2
    f.sb[POS + 2] = 101.2  # mây mỏng 0,7 ATR: Chikou dễ xuyên
    assert itp.chikou_clear(f, I, P)[0] is True
    f.sa[POS + 2], f.sb[POS + 2] = 101.5, 103.0  # mây dày nhưng đáy cách Chikou 1,5 ATR > reach
    assert itp.chikou_clear(f, I, P)[0] is True
    dg = f.dg[65]
    for j in range(POS - 10, POS + 1):
        dg[j] = 100.8  # dao găm 65 phẳng 11 phiên, cách 0,8 ATR phía trên Chikou
    ok, b = itp.chikou_clear(f, I, P)
    assert ok is False and b["kind"] == "dao găm 65 phẳng"
    dg[POS - 1] = 100.7  # chỉ còn phẳng 1 phiên: không phải dao găm phẳng
    assert itp.chikou_clear(f, I, P)[0] is True


# ---------- Chiến lược ----------
def peak_frame():
    f = frame()
    f.last_high[I] = {"i": I - 9, "price": 101.0, "kind": "H"}  # đỉnh gần nhất 9 phiên trước
    f.c[I] = 101.5  # đóng cửa phá đỉnh lần đầu
    f.tk[I] = 100.5  # Tenkan hướng lên, Kijun đứng
    return f


def test_swords_needs_merged_swords_and_first_break():
    f = peak_frame()
    hit = itp.swords_buy(f, I, P)
    assert hit["peak"] == 101.0 and hit["stop"] == 99.0  # cắt lỗ ở đáy nền (giá thấp từ đỉnh tới phiên trước)
    f.tk[I - 1] = 100.2  # 2 kiếm chưa trùng hẳn
    assert itp.swords_buy(f, I, P) is None
    assert itp.swords_buy(f, I, {**P, "near": 0.5}) is not None
    f = peak_frame()
    f.c[I - 4] = 101.2  # đã đóng cửa trên đỉnh trước đó: không phải lần phá đầu
    assert itp.swords_buy(f, I, P) is None
    f = peak_frame()
    f.kj[I] = 99.8  # Kijun đi xuống
    assert itp.swords_buy(f, I, P) is None
    f = peak_frame()
    f.tk[I] = 100.0  # không kiếm nào hướng lên
    assert itp.swords_buy(f, I, P) is None


def test_breakout_needs_base_and_chikou_above_cloud():
    f = peak_frame()
    sw = itp.swords_buy(f, I, P)
    hit = itp.breakout_buy(f, I, P, sw)
    assert hit["id"] == "breakout" and hit["strong"] is True  # dao găm 65 trùng Kijun, không đi xuống
    f.sa[POS] = 102.0  # mây ở vị trí Chikou cao hơn giá: Chikou chưa ở trên mây
    assert itp.breakout_buy(f, I, P, sw) is None
    f = peak_frame()
    f.tk[I - 3] = 100.4  # 2 kiếm tách ra giữa nền
    assert itp.breakout_buy(f, I, P, itp.swords_buy(f, I, P)) is None
    assert itp.breakout_buy(f, I, P, None) is None


def test_cloud_crossing_within_bars():
    f = frame()
    f.c[I] = 101.0  # Chikou vừa vượt lên trên mây và ao sen (đều 100)
    hit = itp.cloud_buy(f, I, P)
    assert hit == {"id": "cloud", "ago": 0, "stop": 100.0}
    f = frame()
    f.c[I - 1], f.c[I] = 100.5, 101.0  # vượt từ phiên trước
    assert itp.cloud_buy(f, I, P)["ago"] == 1
    f = frame()
    for j in range(I - 5, I + 1):
        f.c[j] = 101.0  # đã ở trên mây từ lâu: không phải vừa vượt
    assert itp.cloud_buy(f, I, P) is None


def dagger_frame(drop_high=106.0):
    f = frame()
    f.h[I - 10] = drop_high  # đỉnh 10 phiên trước: rơi 6 ATR về dao găm 100
    return f


def test_dagger_buy_after_deep_drop():
    f = dagger_frame()
    hit = itp.dagger_buy(f, I, P)
    assert hit["support"] == 100.0 and hit["drop"] == pytest.approx(6.0)
    assert hit["stop"] == pytest.approx(96.0)  # 4% dưới dao găm (người dùng chốt)
    assert hit["touch_ago"] == 0 and hit["confirm"] == []  # chạm là điểm mua, không chờ xác nhận
    assert itp.dagger_buy(dagger_frame(103.0), I, P) is None  # rơi 3 ATR < 5 ATR
    f = dagger_frame()
    f.dg[65][I - 1] = f.dg[129][I - 1] = 99.9  # dao găm vừa đổi: chưa phẳng
    assert itp.dagger_buy(f, I, P) is None


def weak_frame():
    f = frame()
    k = I - 2
    f.tk[k] = 97.0  # Kijun − Tenkan = 3 ATR: 2 kiếm xa nhau phía giảm ở phiên chạm
    f.reversals = lambda j: ["macd"] if j == I else []  # tín hiệu đảo chiều đầu tiên ở nến i
    return f


def test_weak_buy_waits_for_reversal():
    f = weak_frame()
    hit = itp.weak_buy(f, I, P)
    assert hit["touch_ago"] == 2 and hit["confirm"] == ["macd"] and hit["stop"] == pytest.approx(96.0)
    f = weak_frame()
    f.c[I - 1] = 95.0  # đóng cửa thủng cắt lỗ trong lúc chờ: bỏ
    assert itp.weak_buy(f, I, P) is None
    f = weak_frame()
    f.reversals = lambda j: ["rsi"] if j in (I - 1, I) else []  # đã xác nhận từ phiên trước
    assert itp.weak_buy(f, I, P) is None
    f = weak_frame()
    f.reversals = lambda j: ["rsi"] if j == I - 1 else (["macd"] if j == I else [])
    assert itp.weak_buy(f, I, {**P, "confirm_weak": "two"})["confirm"] == ["rsi", "macd"]  # đủ hai tín hiệu khác nhau ở nến i


def test_reversals_from_real_indicators():
    # Rơi đều rồi bật mạnh: phải có ít nhất một chỉ báo đảo chiều lên trong vài phiên bật (dùng công thức thật)
    closes = [100 - 0.5 * k for k in range(150)] + [25 + 2 * k for k in range(1, 11)]
    cs = [(1_700_000_000 + k * 86400, c, c + 1, c - 1, c, 1000 + 50 * k) for k, c in enumerate(closes)]
    f = itp.Frame(cs)
    seen = {s for j in range(150, 160) for s in f.reversals(j)}
    assert seen and seen <= set(itp.REVERSAL_NAMES)
    assert 0 <= f.group6(159) <= 4


def test_roof_drops_momentum_strategies_under_a_dagger():
    f = frame()
    f.c[I] = 101.0  # vượt mây
    ev = itp.evaluate(f, I)
    assert set(ev["hits"]) == {"cloud"} and ev["roof"] is None and ev["target"] is None
    f.dg[65][I] = 103.0  # dao găm 65 nằm trên giá: còn kháng cự dao găm (bước 4) -> bỏ vượt mây
    ev = itp.evaluate(f, I)
    assert ev["hits"] == {} and ev["roof"] == {"sids": ["cloud"], "src": "dao găm 65", "price": 103.0}
    assert ev["target"] is None  # không có điểm mua thì không tính mục tiêu
    ev = itp.evaluate(f, I, {"roof": False})
    assert set(ev["hits"]) == {"cloud"} and (ev["target"], ev["target_src"]) == (103.0, "dao găm 65")


# ---------- Mục tiêu ----------
def target_frame(*piv):
    f = frame()
    f.c[I] = 101.5
    f.piv = [{"i": i, "price": v, "kind": k} for i, v, k in piv]
    return f


def test_target_prefers_nearest_hard_resistance():
    # Đỉnh đơn 102 gần hơn, nhưng vùng 103 – 103,3 (đỉnh + đáy cũ, cách ≤ 0,5 ATR) là cản cứng: ưu tiên cản cứng, lấy mép dưới
    f = target_frame((I - 40, 103.0, "H"), (I - 20, 103.3, "L"), (I - 10, 102.0, "H"), (I - 60, 106.0, "H"), (I - 70, 106.2, "H"))
    assert itp.target_of(f, I, f.c[I]) == (103.0, "cản cứng (2 lần chạm)")
    f.dg[65][I] = 102.5  # dao găm phía trên gần hơn: cũng là cản cứng
    assert itp.target_of(f, I, f.c[I]) == (102.5, "dao găm 65")


def test_target_falls_back_to_nearest_high_then_measured_move():
    f = target_frame((I - 10, 102.0, "H"), (I - 30, 104.0, "H"), (I - 2, 101.8, "H"))  # đỉnh 2 phiên trước chưa xác nhận: bỏ
    assert itp.target_of(f, I, f.c[I]) == (102.0, "đỉnh gần nhất")
    f = target_frame()
    f.h[I - 1] = 104.0  # đỉnh 52 tuần chưa thành đỉnh xoay
    assert itp.target_of(f, I, f.c[I]) == (104.0, "đỉnh 52 tuần")
    f, i = frame(n=320), 319
    f.piv = [{"i": 40, "price": 110.0, "kind": "H"}, {"i": 60, "price": 110.2, "kind": "L"}]  # vùng cũ hơn 52 tuần: không tính
    f.last_high[i] = {"i": i - 9, "price": 101.0, "kind": "H"}  # đỉnh vừa vượt, đáy nền 99 (giá thấp của nến đứng giá)
    assert itp.target_of(f, i, 101.5) == (103.0, "nhịp đo (chiều cao nền)")  # 101 + (101 − 99)
    assert itp.target_of(f, i, 104.0) == (106.0, "nhịp đo (chiều cao nền)")  # giá đã đi quá nhịp đo: tính từ giá vào
    f.last_high[i] = None
    assert itp.target_of(f, i, 101.5) == (None, None)


# ---------- Thoát, tổng hợp ----------
def test_exit_check_by_strategy():
    f = frame()
    f.c[I] = 99.5
    assert itp.exit_check(f, I, 100, {"id": "cloud", "stop": 100}) == ("Chikou chui mây", 99.5)
    assert itp.exit_check(f, I, 100, {"id": "dagger", "stop": 96, "target": None}) is None
    f.c[I] = 95.0
    assert itp.exit_check(f, I, 100, {"id": "dagger", "stop": 96})[0] == "thủng cắt lỗ"
    f.c[I] = 99.9
    assert itp.exit_check(f, I, 98, {"id": "swords", "stop": 90})[0] == "giá cắt xuống Kijun"
    f.c[I], f.h[I] = 100.5, 103.0
    assert itp.exit_check(f, I, 98, {"id": "dagger", "stop": 90, "target": 102}) == ("đạt mục tiêu", 102)


def js_candles(n=300, seed=7):
    s, out, price = seed, [], 25000.0
    for k in range(n):
        s = (s * 16807) % 2147483647
        o = price
        price = max(1000.0, price + (s / 2147483647 - 0.5) * 800)
        out.append((1_700_000_000 + k * 86400, o, max(o, price) + 100, min(o, price) - 100, price, 500_000))
    return out


def test_evaluate_and_snapshot_shape():
    assert itp.snapshot(js_candles(100)) is None  # chưa đủ nến cho dao găm 129 ở vị trí Chikou
    snap = itp.snapshot(js_candles())
    assert set(snap) >= {"hits", "clear", "blocker", "trend", "target", "target_src", "atr", "kijun", "chikou_cloud", "close"}
    assert snap["trend"]["trend"] in ("tăng", "giảm", "không rõ")
    assert itp.primary({"dagger": {}, "cloud": {}}) == "cloud" and itp.primary({}) is None


def check(cs, monkeypatch=None, snap=None, **params):
    cond = filters.normalize_condition({"id": "ichimoku_tp", "params": params})
    if snap is not None:
        monkeypatch.setattr(itp, "snapshot", lambda candles, params=None: snap)
    s = Series("AAA", *[list(col) for col in zip(*cs)])
    return CRITERIA["ichimoku_tp"]["test"](s, None, cond["params"], {})


def test_filter_criterion_gate_and_strategy(monkeypatch):
    blocked = {"hits": {"cloud": {"id": "cloud"}}, "clear": False,
               "blocker": {"kind": "mây dày", "low": 101000.0, "high": 104000.0, "pos": 0}}
    cs = js_candles()
    ok, value, text = check(cs, monkeypatch, blocked)
    assert ok is False and value == 1 and text == "Vượt mây; Chikou bị mây dày 101.000–104.000 chặn"
    assert check(cs, monkeypatch, blocked, gate="no")[0] is True
    assert check(cs, monkeypatch, blocked, gate="no", strategy="dagger")[0] is False
    clear = {**blocked, "clear": True, "blocker": None}
    assert check(cs, monkeypatch, clear)[2] == "Vượt mây; Chikou thoáng"
    roofed = {"hits": {}, "clear": True, "blocker": None,
              "roof": {"sids": ["swords", "cloud"], "src": "dao găm 65", "price": 26000.0}}
    ok, value, text = check(cs, monkeypatch, roofed)
    assert (ok, value) == (False, 0)
    assert text == "Chưa đạt chiến lược nào; Chikou thoáng; bỏ Song kiếm hợp bích, Vượt mây vì dao găm 65 26.000 phía trên"


def test_filter_criterion_not_enough_bars():
    short = js_candles(60)
    cond = filters.normalize_condition({"id": "ichimoku_tp"})
    assert CRITERIA["ichimoku_tp"]["bars"](cond["params"]) == itp.MIN_BARS + 25
    s = Series("AAA", *[list(col) for col in zip(*short)])
    assert CRITERIA["ichimoku_tp"]["test"](s, None, cond["params"], {})[0] is None
