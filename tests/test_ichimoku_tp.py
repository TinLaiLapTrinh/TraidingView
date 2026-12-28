"""Test 5 chiến lược Ichimoku Trịnh Phát (services/ichimoku_tp.py), cổng Chikou thoáng, luật thoát và tiêu chí ichimoku_tp của
bộ lọc; từ 28/12/2026 thêm chiều bán, Khách sạn, định thời gian, 5 bước, khung tuần và ngưỡng tùy chỉnh của bộ lọc. Khung dựng
từ nến đứng giá (mọi đường = 100, ATR đặt lại 1) rồi sửa từng mảng cho đúng tình huống, để mỗi test chỉ xét một điều kiện.
Không gọi mạng, không đụng database."""

from datetime import datetime, timezone

import pytest

from app.services import filter_criteria as fc, filters, ichimoku_tp as itp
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
        monkeypatch.setattr(itp, "snapshot_of", lambda frame, params=None: snap)  # bộ lọc dùng khung chung (itp_frame)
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


# ---------- Chiều bán, Khách sạn, định thời gian, 5 bước, khung tuần (thêm 28/12/2026) ----------
Q = itp.params_of()  # DEFAULTS + EXTRA


def test_dagger_sell_touches_flat_dagger_from_below():
    f = frame()
    f.c[I - 1] = f.c[I] = 99.5  # đi từ dưới lên
    f.h[I] = 99.9  # giá cao cách dao găm 100 là 0,1 ATR ≤ touch
    hit = itp.dagger_sell(f, I, Q)
    assert hit["resistance"] == 100.0 and hit["resistance_src"] == "dao găm 65 phẳng" and hit["rise"] == pytest.approx(1.0)
    assert itp.dagger_sell(f, I, {**Q, "rise": 2}) is None  # đáy 20 phiên trước chỉ thấp hơn dao găm 1 ATR
    f.c[I] = 100.0  # đóng cửa bằng dao găm: không còn "đóng cửa dưới"
    assert itp.dagger_sell(f, I, Q) is None


def trough_frame():
    f = frame()
    f._last_low = [None] * N
    f._last_low[I] = {"i": I - 9, "price": 99.0, "kind": "L"}  # đáy gần nhất 9 phiên trước
    f.c[I] = 98.5  # đóng cửa thủng đáy lần đầu
    f.tk[I] = 99.5  # Tenkan hướng xuống, Kijun đứng
    return f


def test_swords_sell_and_breakdown():
    f = trough_frame()
    hit = itp.swords_sell(f, I, Q)
    assert hit == {"id": "swords", "trough": 99.0, "trough_ago": 9, "base_high": 101.0}
    down = itp.breakdown_sell(f, I, Q, hit)
    assert down["id"] == "breakdown" and down["strong"] is True  # dao găm 65 trùng Kijun, không đi lên
    f.sb[POS] = 98.0  # đáy mây ở vị trí Chikou thấp hơn giá: Chikou chưa xuống dưới mây
    assert itp.breakdown_sell(f, I, Q, hit) is None
    assert set(itp.evaluate_sell(trough_frame())) >= {"swords", "breakdown"}
    f = trough_frame()
    f.kj[I] = 100.2  # Kijun đi lên: không phải song kiếm giảm
    assert itp.swords_sell(f, I, Q) is None
    f = trough_frame()
    f.c[I - 3] = 98.8  # đã đóng cửa dưới đáy trước đó: không phải lần thủng đầu
    assert itp.swords_sell(f, I, Q) is None


def test_cloud_sell_chikou_drops_below():
    f = frame()
    f.c[I] = 99.0  # Chikou vừa xuống dưới mây và ao sen (đều 100)
    assert itp.cloud_sell(f, I, Q) == {"id": "cloud", "ago": 0, "level": 100.0}
    for j in range(I - 5, I + 1):
        f.c[j] = 99.0  # đã ở dưới mây từ lâu
    assert itp.cloud_sell(f, I, Q) is None


def test_weak_sell_needs_wide_swords_and_touch():
    f = frame()
    f.tk[I] = 102.5  # Tenkan cách Kijun 2,5 ATR phía tăng
    for j in range(I - 10, I + 1):
        f.dg[65][j] = 103.0  # dao găm 65 phẳng 11 phiên phía trên
    f.c[I - 1], f.h[I], f.c[I] = 101.0, 102.9, 102.5
    hit = itp.weak_sell(f, I, Q)
    assert (hit["resistance"], hit["resistance_src"]) == (103.0, "dao găm 65 phẳng") and hit["swords_gap"] == pytest.approx(2.5)
    f.tk[I] = 101.5  # 2 kiếm cách 1,5 ATR < far
    assert itp.weak_sell(f, I, Q) is None


def test_hotel_phases_up_and_down():
    f = frame()
    f.tk[I] = 102.0  # TH1: Tenkan trên Kijun 100
    assert itp.hotel(f, I, Q)["phase"] is None  # giá chưa từng xa Kijun
    f.c[I] = 104.0  # cách Kijun 4 ATR ≥ 3
    h = itp.hotel(f, I, Q)
    assert (h["case"], h["phase"], h["gap"], h["peak"]) == ("up", "stretch", 4.0, 4.0)
    f.c[I - 3], f.c[I], f.l[I] = 104.0, 101.0, 100.5  # đã xa Kijun 3 phiên trước, nay rơi qua Tenkan, chưa chạm Kijun
    assert itp.hotel(f, I, Q)["phase"] == "return"
    f.c[I], f.l[I] = 100.1, 99.9  # chạm Kijun, đóng cửa không thủng
    assert itp.hotel(f, I, Q)["phase"] == "kijun"
    f.kj[I] = 99.9  # Kijun đi xuống trong TH1: không xét
    assert itp.hotel(f, I, Q) is None
    f = frame()
    f.tk[I], f.c[I] = 98.0, 96.0  # TH2: Tenkan dưới Kijun, giá xa Kijun 4 ATR phía dưới
    h = itp.hotel(f, I, Q)
    assert (h["case"], h["phase"], h["gap"], h["peak"]) == ("down", "stretch", -4.0, -4.0)
    assert itp.hotel(frame(), I, Q) is None  # 2 kiếm trùng nhau: không có xu hướng để quay về


def timing_candles(n=150):
    """Nến 100 ± 1; đỉnh 110 ở 4 phiên trước nến cuối, đáy 90 ở 11 phiên trước: tính tay được lúc đỉnh / đáy rơi khỏi cửa sổ."""
    cs = [(1_700_000_000 + k * 86400, 100.0, 101.0, 99.0, 100.0, 1000) for k in range(n)]
    cs[n - 5] = cs[n - 5][:2] + (110.0,) + cs[n - 5][3:]
    cs[n - 12] = cs[n - 12][:3] + (90.0,) + cs[n - 12][4:]
    return cs


def test_future_mid_and_timing_by_hand():
    f = itp.Frame(timing_candles())
    assert itp.future_mid(f, 9, 0) == 104.5  # Tenkan hôm nay: (110 + 99) / 2
    assert itp.future_mid(f, 9, 4) == 104.5 and itp.future_mid(f, 9, 5) == 100.0  # đỉnh 110 rơi khỏi cửa sổ 9 phiên ở phiên thứ 5
    assert itp.future_mid(f, 9, 9) == 100.0  # cả cửa sổ là giá đóng cửa hiện tại
    assert itp.future_mid(f, 200, 0) is None  # không đủ nến
    tm = itp.timing(f, 8)
    assert (tm["tenkan"]["turn"], tm["tenkan"]["dir"]) == (5, -1)
    assert (tm["kijun"]["now"], tm["kijun"]["turn"], tm["kijun"]["dir"]) == (100.0, 6, 1)  # đáy 90 rơi khỏi cửa sổ 17 phiên
    assert tm["dg65"]["turn"] is None and tm["dg65"]["dir"] == 0


def crit(cid, cs, **params):
    cond = filters.normalize_condition({"id": cid, "params": params})
    s = Series("AAA", *[list(col) for col in zip(*cs)])
    return CRITERIA[cid]["test"](s, None, cond["params"], {})


def test_timing_criterion_states():
    cs = timing_candles()
    ok, k, text = crit("itp_timing", cs, state="tenkan_down", horizon=5)
    assert (ok, k) == (True, 5) and text.startswith("Tenkan") and text.endswith("sau 5 phiên")
    assert crit("itp_timing", cs, state="kijun_up", horizon=5)[0] is False  # Kijun đổi ở phiên thứ 6
    assert crit("itp_timing", cs, state="kijun_up", horizon=6)[:2] == (True, 6)
    assert crit("itp_timing", cs, state="swords_merge", horizon=8)[:2] == (True, 5)  # Tenkan rơi về 100 = Kijun
    assert crit("itp_timing", cs, state="tk_cross_down", horizon=8)[:2] == (True, 6)  # Kijun lên 104,5 trên Tenkan 100
    assert crit("itp_timing", cs, state="dagger_flat", horizon=8)[0] is True


def test_levels_and_steps():
    f = frame()
    names = {x[1].split(" phẳng")[0]: x[2] for x in itp.levels(f, I, Q)}
    assert names == {"dao găm 65": True, "dao găm 129": True, "Kijun": True, "đỉnh mây": False, "đáy mây": False}
    f.c[I], f.tk[I], f.kj[I] = 105.0, 103.0, 101.0
    f.sa[I] = f.sb[I] = 99.0  # ao sen 101 – 103 trên mây 99: cách 2 ATR
    st = itp.steps(f, I, Q)
    assert (st["trend"], st["strong"], st["state"], st["power"]) == ("tăng", True, "tăng", "yếu")
    assert (st["chikou"], st["clear"]) == ("trên", True)
    assert st["bull"] == [True] * 4 and st["bear"] == [False] * 4
    assert st["support"][:2] == (101.0, "Kijun") and st["resistance"] is None and st["daggers_above"] == 0
    assert itp.steps(frame(n=100), 99, Q) is None  # chưa đủ nến


def test_weekly_groups_iso_weeks_across_new_year():
    day = lambda y, m, d: int(datetime(y, m, d, tzinfo=timezone.utc).timestamp())  # noqa: E731
    days = [day(2026, 12, d) for d in (21, 22, 23, 24, 25, 28, 29)] + [day(2027, 1, 1)]  # 28/12/2026 – 1/1/2027 cùng tuần ISO 53
    cs = [(t, 100.0 + k, 120.0 + k, 90.0 - k, 101.0 + k, 100) for k, t in enumerate(days)]
    assert itp.weekly(cs) == [(days[0], 100.0, 124.0, 86.0, 105.0, 500), (days[5], 105.0, 127.0, 83.0, 108.0, 300)]


def test_weekly_criterion_needs_a_year():
    ok, _, text = crit("itp_weekly", js_candles(300))  # nến mỗi ngày lịch: 300 ngày ≈ 43 tuần
    assert ok is None and text.startswith("Chưa đủ nến tuần")
    assert crit("itp_weekly", js_candles(400))[0] in (True, False)


def test_tune_thresholds_reach_snapshot():
    assert fc.tune_of({"strategy": "any", "near": 0.0, "roof": "yes", "hotel": 3.0}) is None  # toàn mặc định
    assert fc.tune_of({"near": 0.5, "roof": "no", "gate": "yes"}) == {"near": 0.5, "roof": False}
    s = Series("AAA", *[list(col) for col in zip(*js_candles())])
    base, tuned = fc.ichi_snapshot(s), fc.ichi_snapshot(s, {"near": 0.5})
    assert base is not tuned and fc.ichi_snapshot(s) is base and fc.ichi_snapshot(s, {"near": 0.5}) is tuned  # mỗi bộ ngưỡng một bản
    text = filters.condition_text(filters.normalize_condition({"id": "ichimoku_tp", "params": {"near": 0.5}}))
    assert "2 kiếm chập: cách nhau tối đa (atr) 0,5" in text and "dao găm / kijun phẳng" not in text  # ngưỡng mặc định không ghi
