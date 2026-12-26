"""Công thức chỉ báo (bản Python) cho bộ lọc phía server.

Khớp cách tính của bản JS (app/static/js/indicators/*). Hiện có SMA, RSI (bảng thông số của chỉ số thị trường)
và dò cắt; thêm EMA/MACD… khi mở rộng bộ lọc.
"""


def sma(values, period):
    """Trung bình trượt đơn giản. Trả list cùng độ dài, None cho (period-1) phần tử đầu."""
    n = len(values)
    out = [None] * n
    if period <= 0 or n < period:
        return out
    s = sum(values[:period])
    out[period - 1] = s / period
    for i in range(period, n):
        s += values[i] - values[i - period]
        out[i] = s / period
    return out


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


def _ok(a, b):
    return len(a) >= 2 and len(b) >= 2 and None not in (a[-2], a[-1], b[-2], b[-1])


def crossed_up(a, b):
    """a vừa cắt LÊN b ở phần tử cuối: a[-2] <= b[-2] và a[-1] > b[-1]."""
    return _ok(a, b) and a[-2] <= b[-2] and a[-1] > b[-1]


def crossed_down(a, b):
    """a vừa cắt XUỐNG b ở phần tử cuối."""
    return _ok(a, b) and a[-2] >= b[-2] and a[-1] < b[-1]
