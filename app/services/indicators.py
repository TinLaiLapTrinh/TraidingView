"""Công thức chỉ báo (bản Python) cho bộ lọc phía server.

Khớp cách tính của bản JS (app/static/js/indicators/*). Hiện có SMA + dò cắt;
thêm EMA/RSI/MACD… khi mở rộng bộ lọc.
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


def _ok(a, b):
    return len(a) >= 2 and len(b) >= 2 and None not in (a[-2], a[-1], b[-2], b[-1])


def crossed_up(a, b):
    """a vừa cắt LÊN b ở phần tử cuối: a[-2] <= b[-2] và a[-1] > b[-1]."""
    return _ok(a, b) and a[-2] <= b[-2] and a[-1] > b[-1]


def crossed_down(a, b):
    """a vừa cắt XUỐNG b ở phần tử cuối."""
    return _ok(a, b) and a[-2] >= b[-2] and a[-1] < b[-1]
