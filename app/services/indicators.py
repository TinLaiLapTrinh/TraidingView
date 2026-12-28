"""Công thức chỉ báo (bản Python) cho bộ lọc phía server.

Khớp cách tính của bản JS (app/static/js/indicators/*, TA trong core.js), kể cả cách khởi tạo: EMA và RMA lấy SMA của n giá trị
hợp lệ đầu tiên làm giá trị đầu; RSI kiểu Wilder; Bollinger chia cho n; Ichimoku Trịnh Phát 9, 17, 26. Công thức ghi ở
docs/cong-thuc-chi-bao-ky-thuat.md. Chỉ báo chưa có trên biểu đồ (Stochastic, ADX, OBV, CMF) ghi ở mục "Bộ lọc" của tài liệu đó.

Mọi hàm trả list dài bằng đầu vào, ô chưa đủ dữ liệu là None. Đầu vào là list số (giá đồng, khối lượng cổ phiếu).
"""

import math
from collections import deque


def _first_valid(values):
    for i, v in enumerate(values):
        if v is not None:
            return i
    return len(values)


def sma(values, period):
    """Trung bình trượt đơn giản, bắt đầu từ giá trị hợp lệ đầu tiên (như TA.sma). None cho phần chưa đủ n giá trị."""
    n = len(values)
    out = [None] * n
    start = _first_valid(values)
    if period <= 0 or n - start < period:
        return out
    s = 0.0
    for i in range(start, n):
        s += values[i]
        if i - start >= period:
            s -= values[i - period]
        if i - start >= period - 1:
            out[i] = s / period
    return out


def _smoothed(values, period, alpha):
    """EMA/RMA dùng chung: khởi đầu bằng SMA của n giá trị hợp lệ đầu tiên (như smoothed trong core.js)."""
    n = len(values)
    out = [None] * n
    start = _first_valid(values)
    seed_at = start + period - 1
    if period <= 0 or seed_at >= n:
        return out
    prev = sum(values[start:seed_at + 1]) / period
    out[seed_at] = prev
    for i in range(seed_at + 1, n):
        prev = prev + alpha * (values[i] - prev)
        out[i] = prev
    return out


def ema(values, period):
    """EMA: α = 2 ÷ (n + 1), giá trị đầu = SMA n phiên."""
    return _smoothed(values, period, 2 / (period + 1))


def rma(values, period):
    """RMA (Wilder): α = 1 ÷ n, giá trị đầu = SMA n phiên."""
    return _smoothed(values, period, 1 / period)


def wma(values, period):
    """WMA như TA.wma: trọng số n, n−1, …, 1 (phiên gần nhất nặng nhất) ÷ (1 + 2 + … + n).

    Trượt O(n): sang phiên mới mọi trọng số cũ giảm 1 (trừ tổng cửa sổ cũ), phiên mới trọng số n; cứ n phiên tính lại từ đầu
    để sai số làm tròn không dồn lên."""
    n = len(values)
    out = [None] * n
    start = _first_valid(values)
    if period <= 0 or n - start < period:
        return out
    denom = period * (period + 1) / 2

    def full(end):
        win = values[end - period + 1:end + 1]
        return sum((k + 1) * v for k, v in enumerate(win)), sum(win)

    num, total = full(start + period - 1)
    out[start + period - 1] = num / denom
    for i in range(start + period, n):
        if (i - start) % period == 0:
            num, total = full(i)
        else:
            num += period * values[i] - total
            total += values[i] - values[i - period]
        out[i] = num / denom
    return out


def ma(values, period, kind="SMA"):
    """Đường trung bình theo loại của ma.js: SMA, EMA, WMA, RMA."""
    return {"EMA": ema, "RMA": rma, "WMA": wma}.get(kind, sma)(values, period)


def _extreme(values, period, better):
    """Lớn nhất / nhỏ nhất n phiên gần nhất bằng hàng đợi đơn điệu: O(n) thay vì cắt lát từng phiên (bộ lọc chạy trên ~1.500 mã)."""
    out = [None] * len(values)
    q = deque()
    for i, v in enumerate(values):
        while q and not better(values[q[-1]], v):
            q.pop()
        q.append(i)
        if q[0] <= i - period:
            q.popleft()
        if i >= period - 1:
            out[i] = values[q[0]]
    return out


def highest(values, period):
    """Giá trị lớn nhất n phiên gần nhất, tính cả phiên hiện tại."""
    return _extreme(values, period, lambda kept, new: kept > new)


def lowest(values, period):
    return _extreme(values, period, lambda kept, new: kept < new)


def window_sum(values, period):
    """Tổng n phiên gần nhất; None nếu trong cửa sổ có ô thiếu (như TA.sum).

    Cộng dồn trượt cho nhanh (O(n)); cứ n phiên lại cộng lại cửa sổ từ đầu để sai số làm tròn không dồn lên (cửa sổ toàn số 0
    phải ra đúng 0, nếu không MFI, Ulcer của mã ít giao dịch ra số vô nghĩa)."""
    out = [None] * len(values)
    acc, missing = 0.0, 0
    for i, v in enumerate(values):
        if v is None:
            missing += 1
        else:
            acc += v
        if i >= period:
            old = values[i - period]
            if old is None:
                missing -= 1
            else:
                acc -= old
        if i >= period - 1 and not missing:
            if (i + 1) % period == 0:
                acc = float(sum(values[i - period + 1:i + 1]))
            out[i] = acc
    return out


def swma4(values):
    """(x + 2·x[−1] + 2·x[−2] + x[−3]) ÷ 6, dùng cho RVGI."""
    out = [None] * len(values)
    for i in range(3, len(values)):
        w = values[i - 3:i + 1]
        if None not in w:
            out[i] = (w[3] + 2 * w[2] + 2 * w[1] + w[0]) / 6
    return out


def true_range(highs, lows, closes):
    """max(H − L, |H − C hôm qua|, |L − C hôm qua|); phiên đầu None."""
    out = [None] * len(closes)
    for i in range(1, len(closes)):
        prev = closes[i - 1]
        out[i] = max(highs[i] - lows[i], abs(highs[i] - prev), abs(lows[i] - prev))
    return out


def atr(highs, lows, closes, period=14):
    return rma(true_range(highs, lows, closes), period)


def rsi(values, period=14):
    """RSI kiểu Wilder, cùng cách tính TA.rsi của bản JS (indicators/core.js): phiên `period` lấy trung bình cộng
    lãi/lỗ của `period` phiên đầu, sau đó làm mượt (trước × (n − 1) + nay) / n. List cùng độ dài, None khi chưa đủ."""
    n = len(values)
    out = [None] * n
    if period <= 0 or n <= period:
        return out

    def to_rsi(gain, loss):
        return 100.0 if loss == 0 else 100 - 100 / (1 + gain / loss)

    diffs = [values[i] - values[i - 1] for i in range(1, period + 1)]
    gain = sum(d for d in diffs if d >= 0) / period
    loss = -sum(d for d in diffs if d < 0) / period
    out[period] = to_rsi(gain, loss)
    for i in range(period + 1, n):
        d = values[i] - values[i - 1]
        gain = (gain * (period - 1) + max(d, 0)) / period
        loss = (loss * (period - 1) + max(-d, 0)) / period
        out[i] = to_rsi(gain, loss)
    return out


def macd(closes, fast=12, slow=26, signal=9):
    """(MACD, Signal, Histogram) như macd.js: MACD = EMA nhanh − EMA chậm, Signal = EMA của MACD."""
    f, s = ema(closes, fast), ema(closes, slow)
    line = [None if a is None or b is None else a - b for a, b in zip(f, s)]
    sig = ema(line, signal)
    hist = [None if a is None or b is None else a - b for a, b in zip(line, sig)]
    return line, sig, hist


def bollinger(closes, period=20, mult=2.0):
    """(giữa, trên, dưới) như bollinger.js: độ lệch chuẩn chia cho n."""
    mid = sma(closes, period)
    upper, lower = [None] * len(closes), [None] * len(closes)
    for i in range(period - 1, len(closes)):
        if mid[i] is None:
            continue
        sigma = math.sqrt(sum((closes[i - k] - mid[i]) ** 2 for k in range(period)) / period)
        upper[i] = mid[i] + mult * sigma
        lower[i] = mid[i] - mult * sigma
    return mid, upper, lower


def stochastic(highs, lows, closes, period=14, smooth_k=3, smooth_d=3):
    """Stochastic chậm: %K thô = 100 × (C − LLV(L, n)) ÷ (HHV(H, n) − LLV(L, n)); %K = SMA(%K thô, 3), %D = SMA(%K, 3).
    Biên độ bằng 0 (giá đi ngang cả cửa sổ) thì %K thô = 50."""
    hh, ll = highest(highs, period), lowest(lows, period)
    raw = [None] * len(closes)
    for i in range(len(closes)):
        if hh[i] is None:
            continue
        span = hh[i] - ll[i]
        raw[i] = 50.0 if span == 0 else 100 * (closes[i] - ll[i]) / span
    k = sma(raw, smooth_k)
    return k, sma(k, smooth_d)


def mfi(highs, lows, closes, volumes, period=14):
    """MFI như mfi.js: dòng tiền = TP × V; phiên TP không đổi không tính; không có dòng tiền nào thì None."""
    n = len(closes)
    tp = [(highs[i] + lows[i] + closes[i]) / 3 for i in range(n)]
    up = [0.0] * n
    down = [0.0] * n
    for i in range(1, n):
        flow = tp[i] * (volumes[i] or 0)
        if tp[i] > tp[i - 1]:
            up[i] = flow
        elif tp[i] < tp[i - 1]:
            down[i] = flow
    su, sd = window_sum(up, period), window_sum(down, period)
    out = [None] * n
    for i in range(period, n):
        a, b = max(su[i], 0.0), max(sd[i], 0.0)
        out[i] = 100 * a / (a + b) if a + b > 0 else None
    return out


def dmi(highs, lows, closes, period=14):
    """(DI+, DI−, DX, ADX). DI, DX như dmi.js; ADX = RMA(DX, n) (biểu đồ chưa vẽ ADX)."""
    n = len(closes)
    plus_dm, minus_dm = [None] * n, [None] * n
    for i in range(1, n):
        up, down = highs[i] - highs[i - 1], lows[i - 1] - lows[i]
        plus_dm[i] = up if up > down and up > 0 else 0.0
        minus_dm[i] = down if down > up and down > 0 else 0.0
    tr = rma(true_range(highs, lows, closes), period)
    sp, sm = rma(plus_dm, period), rma(minus_dm, period)

    def di(smooth):
        return [100 * s / a if a and s is not None else None for s, a in zip(smooth, tr)]

    dip, dim = di(sp), di(sm)
    dx = [None] * n
    for i in range(n):
        if dip[i] is None or dim[i] is None:
            continue
        total = dip[i] + dim[i]
        dx[i] = 0.0 if total == 0 else 100 * abs(dip[i] - dim[i]) / total
    return dip, dim, dx, rma(dx, period)


def aroon(highs, lows, period=14):
    """(Aroon Up, Aroon Down) như aroon.js: cửa sổ hôm nay và n phiên trước; nhiều phiên bằng nhau lấy phiên gần nhất."""
    n = len(highs)
    up, down = [None] * n, [None] * n
    for i in range(period, n):
        hi = lo = i
        for k in range(i - 1, i - period - 1, -1):
            if highs[k] > highs[hi]:
                hi = k
            if lows[k] < lows[lo]:
                lo = k
        up[i] = 100 * (period - (i - hi)) / period
        down[i] = 100 * (period - (i - lo)) / period
    return up, down


def supertrend(highs, lows, closes, period=10, factor=3.0):
    """(đường SuperTrend, xu hướng 1 | −1) như supertrend.js; phiên đầu có ATR coi là xu hướng giảm."""
    n = len(closes)
    atrs = rma(true_range(highs, lows, closes), period)
    line, trend = [None] * n, [None] * n
    upper = lower = None
    way = 0
    for i in range(1, n):
        if atrs[i] is None:
            continue
        mid = (highs[i] + lows[i]) / 2
        basic_up, basic_low = mid + factor * atrs[i], mid - factor * atrs[i]
        prev_close = closes[i - 1]
        upper = basic_up if upper is None or basic_up < upper or prev_close > upper else upper
        lower = basic_low if lower is None or basic_low > lower or prev_close < lower else lower
        if way == 0:
            way = -1
        elif way == -1 and closes[i] > upper:
            way = 1
        elif way == 1 and closes[i] < lower:
            way = -1
        trend[i] = way
        line[i] = lower if way == 1 else upper
    return line, trend


def midpoint(highs, lows, period):
    hh, ll = highest(highs, period), lowest(lows, period)
    return [None if h is None else (h + l) / 2 for h, l in zip(hh, ll)]


def ichimoku(highs, lows, tenkan=9, kijun=17, senkou=26, shift=26):
    """Ichimoku Trịnh Phát tại từng phiên: (Tenkan, Kijun, mây A, mây B). Mây tại phiên t là Senkou tính ở phiên t − shift
    (đường vẽ dịch tới trước shift phiên), nên so giá phiên t với mây đang nằm dưới, trên nó trên biểu đồ."""
    t, k = midpoint(highs, lows, tenkan), midpoint(highs, lows, kijun)
    a_now = [None if x is None or y is None else (x + y) / 2 for x, y in zip(t, k)]
    b_now = midpoint(highs, lows, senkou)
    n = len(highs)
    span_a = [a_now[i - shift] if i >= shift else None for i in range(n)]
    span_b = [b_now[i - shift] if i >= shift else None for i in range(n)]
    return t, k, span_a, span_b


def vortex(highs, lows, closes, period=14):
    """(VI+, VI−) như vortex.js."""
    n = len(closes)
    vm_plus = [None] + [abs(highs[i] - lows[i - 1]) for i in range(1, n)]
    vm_minus = [None] + [abs(lows[i] - highs[i - 1]) for i in range(1, n)]
    rng = window_sum(true_range(highs, lows, closes), period)

    def over(values):
        return [None if v is None or not r else v / r for v, r in zip(window_sum(values, period), rng)]

    return over(vm_plus), over(vm_minus)


def rvgi(opens, highs, lows, closes, period=10):
    """(RVGI, Signal) như rvgi.js."""
    body = window_sum(swma4([c - o for o, c in zip(opens, closes)]), period)
    rng = window_sum(swma4([h - l for h, l in zip(highs, lows)]), period)
    line = [None if b is None or not r else b / r for b, r in zip(body, rng)]
    return line, swma4(line)


def psy(closes, period=12):
    """PSY như psy.js: 100 × số phiên tăng trong n phiên ÷ n."""
    up = [None] + [1 if closes[i] > closes[i - 1] else 0 for i in range(1, len(closes))]
    return [None if s is None else 100 * s / period for s in window_sum(up, period)]


def ulcer(closes, period=10):
    """Ulcer Index như ulcer.js."""
    peak = highest(closes, period)
    sq = [None if not p else (100 * (c - p) / p) ** 2 for c, p in zip(closes, peak)]
    return [None if s is None else math.sqrt(max(s, 0.0) / period) for s in window_sum(sq, period)]


def obv(closes, volumes):
    """On-Balance Volume: cộng KL phiên tăng, trừ KL phiên giảm, giữ nguyên phiên đứng giá; phiên đầu = 0."""
    out = [0.0] * len(closes)
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        out[i] = out[i - 1] + (volumes[i] if d > 0 else -volumes[i] if d < 0 else 0)
    return out


def cmf(highs, lows, closes, volumes, period=20):
    """Chaikin Money Flow: tổng n phiên của (hệ số × KL) ÷ tổng KL n phiên, hệ số = ((C − L) − (H − C)) ÷ (H − L).
    Phiên H = L có hệ số 0. Từ −1 tới 1: dương là đóng cửa nghiêng về giá cao kèm khối lượng."""
    n = len(closes)
    mfv = [0.0 if highs[i] == lows[i] else ((closes[i] - lows[i]) - (highs[i] - closes[i])) / (highs[i] - lows[i]) * volumes[i]
           for i in range(n)]
    sv, sm = window_sum([float(v) for v in volumes], period), window_sum(mfv, period)
    return [None if s is None or not v else s / v for s, v in zip(sm, sv)]


def correlation(x, y, period=20):
    """Hệ số tương quan Pearson n phiên như correlation.js (giá đóng cửa hai mã đã ghép theo phiên); y có ô None (phiên mã so
    sánh không có) thì cửa sổ chứa ô đó để trống."""
    out = [None] * len(x)
    for i in range(period - 1, len(x)):
        wx, wy = x[i - period + 1:i + 1], y[i - period + 1:i + 1]
        if None in wy or None in wx:
            continue
        mx, my = sum(wx) / period, sum(wy) / period
        sab = sum((a - mx) * (b - my) for a, b in zip(wx, wy))
        saa = sum((a - mx) ** 2 for a in wx)
        sbb = sum((b - my) ** 2 for b in wy)
        out[i] = sab / math.sqrt(saa * sbb) if saa and sbb else None
    return out


# ---------- Bạch tuộc (Earth-2, 9Trading) như static/js/indicators/bachtuoc.js ----------
BT_INNER_SCALE, BT_INNER_SHIFT = 38, 0.01  # hằng số giữ nguyên như AFL
BT_COLUMN, BT_TREND_LEVEL, BT_LOW_ZONE, BT_MA, BT_ZONE = 30, 5, 24, 20, 5


def _ema_runs(values, period):
    """EMA của từng đoạn liền mạch (ô None ngắt đoạn, sau đó tính lại từ đầu) như ema() trong bachtuoc.js."""
    out = [None] * len(values)
    i = 0
    while i < len(values):
        if values[i] is None:
            i += 1
            continue
        j = i
        while j < len(values) and values[j] is not None:
            j += 1
        out[i:j] = ema(values[i:j], period)
        i = j
    return out


def _ratio(x, low, high, scale=1.0):
    return [None if v is None or lo is None or hi is None or hi == lo else (v - lo) / (hi - lo) * scale
            for v, lo, hi in zip(x, low, high)]


def _bt_pattern(c, i):
    """VARA1 của AFL: mẫu giá đóng 4–6 phiên (giảm rồi nhích lên); AND đứng trước OR."""
    if i < 5:
        return None
    c0, c1, c2, c3, c4, c5 = (c[i - k] for k in range(6))
    first = c0 >= c1 and c1 >= c2 and c1 <= c3 and c2 <= c3 and (c4 > c2 or (c4 <= c2 and c5 >= c3))
    second = c0 >= c1 and c1 <= c2 and c0 >= c2 and (c3 > c1 or (c3 <= c1 and c4 >= c2))
    return first or second


def bachtuoc(opens, highs, lows, closes, inner=15, outer=10, trend=27):
    """Bạch tuộc: {outer (cặp ngoài, BridgeT), rising (1 đi lên / −1 đi xuống), inner (cặp trong), column (True ở phiên có cột
    xanh Buy2), dot (True ở phiên có chấm xanh Buy1)}; mảng dài bằng đầu vào, ô chưa đủ dữ liệu là None."""
    n = len(closes)
    stoch = lambda k: _ratio(closes, lowest(lows, k), highest(highs, k), 100)  # noqa: E731
    var2 = [(h + l + 2 * c) / 4 for h, l, c in zip(highs, lows, closes)]
    smooth = _ema_runs(_ratio(var2, lowest(var2, inner), highest(lows, inner)), 2)
    inner_line = [None if e is None else e * BT_INNER_SCALE for e in smooth]

    v33 = _ema_runs(stoch(outer), 10)
    v44 = _ema_runs(v33, 10)
    bridge = _ema_runs([None if a is None or b is None else 3 * a - 2 * b for a, b in zip(v33, v44)], 5)
    rising = [None if b is None else (1 if i > 0 and bridge[i - 1] is not None and b > bridge[i - 1] else -1)
              for i, b in enumerate(bridge)]

    e1 = _ema_runs(stoch(trend), 5)
    e2 = _ema_runs(e1, 3)
    e3 = _ema_runs(e2, 2)
    tr = [None if None in (a, b, c) else 5 * a - 3 * b - c for a, b, c in zip(e1, e2, e3)]
    dot = [i > 0 and tr[i] is not None and tr[i - 1] is not None and tr[i] > BT_TREND_LEVEL and tr[i - 1] <= BT_TREND_LEVEL
           for i in range(n)]

    vara4 = _ema_runs(stoch(BT_ZONE), 4)
    vara5 = _ema_runs([None if i == 0 or v is None or vara4[i - 1] is None else 0.66699999 * vara4[i - 1] + 0.333 * v
                       for i, v in enumerate(vara4)], 2)
    ma20 = sma(closes, BT_MA)
    column = []
    for i in range(n):
        shape = _bt_pattern(closes, i)
        if shape is None or vara5[i] is None or ma20[i] is None:
            column.append(None)
        else:
            column.append(bool(shape and vara5[i] < BT_LOW_ZONE and opens[i] < ma20[i]))
    return {"outer": bridge, "rising": rising, "inner": inner_line, "column": column, "dot": dot}


# ---------- Fibonacci như static/js/indicators/fibonacci.js ----------
FIB_RETRACE = (0, 0.236, 0.382, 0.5, 0.618, 0.786, 1)
FIB_EXTEND = (0.618, 1, 1.272, 1.618, 2.618)


def fibonacci(highs, lows, lookback=120):
    """Sóng gần nhất trong `lookback` phiên và các mức Fibonacci như fibonacci.js: đáy thấp nhất (lần đầu đạt) có trước đỉnh cao
    nhất (lần đầu đạt) là sóng tăng: A = đáy, B = đỉnh, C = đáy thấp nhất sau B; ngược lại là sóng giảm. Thoái lui: B − tỷ lệ ×
    (B − A); mở rộng: C + tỷ lệ × (B − A), chỉ có khi đã có nến sau B. Trả {up, a, b, c: (chỉ số nến, giá) hoặc None với c,
    retracement: [(tỷ lệ, giá)], extension: [(tỷ lệ, giá)] hoặc []}; None khi đỉnh và đáy cùng một nến."""
    n = len(highs)
    start = max(0, n - lookback)
    hi = lo = start
    for i in range(start + 1, n):
        if highs[i] > highs[hi]:
            hi = i
        if lows[i] < lows[lo]:
            lo = i
    if hi == lo:
        return None
    up = lo < hi
    a = (lo, lows[lo]) if up else (hi, highs[hi])
    b = (hi, highs[hi]) if up else (lo, lows[lo])
    c = None
    for i in range(b[0] + 1, n):
        price = lows[i] if up else highs[i]
        if c is None or (price < c[1] if up else price > c[1]):
            c = (i, price)
    rng = b[1] - a[1]
    return {"up": up, "a": a, "b": b, "c": c, "retracement": [(r, b[1] - r * rng) for r in FIB_RETRACE],
            "extension": [(r, c[1] + r * rng) for r in FIB_EXTEND] if c else []}


def _ok(a, b, k=0):
    return len(a) >= 2 + k and len(b) >= 2 + k and None not in (a[-2 - k], a[-1 - k], b[-2 - k], b[-1 - k])


def crossed_up(a, b, k=0):
    """a vừa cắt LÊN b tại phần tử thứ k tính từ cuối (k = 0 là phần tử cuối): a[−2] <= b[−2] và a[−1] > b[−1]."""
    return _ok(a, b, k) and a[-2 - k] <= b[-2 - k] and a[-1 - k] > b[-1 - k]


def crossed_down(a, b, k=0):
    """a vừa cắt XUỐNG b tại phần tử thứ k tính từ cuối."""
    return _ok(a, b, k) and a[-2 - k] >= b[-2 - k] and a[-1 - k] < b[-1 - k]


def crossed_within(a, b, bars, up=True):
    """Số phiên kể từ lần cắt gần nhất trong `bars` phiên gần nhất (0 = phiên cuối), không có thì None.
    b có thể là một số (ngưỡng cố định)."""
    if not isinstance(b, list):
        b = [b] * len(a)
    test = crossed_up if up else crossed_down
    for k in range(max(1, bars)):
        if test(a, b, k):
            return k
    return None
