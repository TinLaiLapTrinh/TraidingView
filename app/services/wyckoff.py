"""Số liệu Wyckoff cho trợ lý AI (người dùng duyệt 24/12/2026; phương pháp: docs/wyckoff-knowledge-base.md).

Mô hình ngôn ngữ đọc bảng số kém: tự tính khối lượng so với trung bình, so biên độ, tìm đỉnh đáy trên 250 nến thì dễ sai. Server
tính sẵn các con số phương pháp dùng, mô hình chỉ việc diễn giải. Hàm thuần: không gọi mạng, không đọc database.

Nến: [time, open, high, low, close, volume] tăng dần theo thời gian (như clean_view trả về); volume có thể None.
Ngưỡng lấy từ mục 0.4 của file tri thức: giá trị khởi điểm, CHƯA kiểm định.
"""

import math

VOL_AVG = 20  # trung bình khối lượng 20 nến TRƯỚC nến đang xét: nến cao trào không tự kéo trung bình của chính nó lên
ATR_N = 14
BIG_VOL = 1.5  # KL lớn: ≥ 1,5 lần TB20
CLIMAX_VOL = 2.5  # KL cao trào: ≥ 2,5 lần TB20
DRY_VOL = 0.7  # KL cạn: ≤ 0,7 lần TB20
WIDE_BAR = 1.5  # nến biên độ rộng: (cao − thấp) ≥ 1,5 lần ATR14
NARROW_BAR = 0.7  # nến biên độ hẹp: ≤ 0,7 lần ATR14
SWING_ATR = 2.0  # zigzag: giá quay đầu ≥ 2 ATR14 từ điểm cực trị thì thành sóng mới; nhỏ hơn là nhiễu trong một sóng
EVENT_WINDOW = 120  # số nến gần nhất tìm nến khối lượng lớn
MAX_EVENTS = 12  # nến KL lớn nhất đưa vào ngữ cảnh
MAX_WAVES = 8  # sóng gần nhất đưa vào ngữ cảnh
DRY_WINDOW = 20  # đếm nến KL cạn trong 20 nến gần nhất
RANGE_PERIODS = (60, 120, 250)
RS_PERIODS = (20, 60, 120)  # phiên so mã với VNINDEX
MARKET_DAYS = 400  # ngày lịch lấy nến VNINDEX: khoảng 270 phiên, đủ cho 250 nến đang xem và khoảng 120 phiên


def _ok(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def atr(candles, n=ATR_N):
    """ATR Wilder, như docs/cong-thuc-chi-bao-ky-thuat.md: TR = max(cao − thấp, |cao − đóng trước|, |thấp − đóng trước|),
    ATR đầu = trung bình n TR đầu, sau đó RMA. Mảng dài bằng đầu vào, ô chưa đủ n nến là None."""
    out = [None] * len(candles)
    first, value = [], None
    for i, (_, _o, h, l, _c, _v) in enumerate(candles):
        prev = candles[i - 1][4] if i else None
        tr = h - l if prev is None else max(h - l, abs(h - prev), abs(l - prev))
        if value is None:
            first.append(tr)
            if len(first) == n:
                value = sum(first) / n
        else:
            value += (tr - value) / n
        out[i] = value
    return out


def volume_averages(candles, n=VOL_AVG):
    """Trung bình KL của n nến trước mỗi nến; None nếu trong n nến đó có nến thiếu KL hoặc chưa đủ n nến."""
    out = []
    for i in range(len(candles)):
        prev = [c[5] for c in candles[max(0, i - n):i] if _ok(c[5])]
        out.append(sum(prev) / n if len(prev) == n else None)
    return out


def bar_stats(candles):
    """Mỗi nến: KL so với TB20 (vol_ratio), biên độ so với ATR14 của nến trước (spread_ratio), vị trí đóng cửa trong biên độ
    (0 = sát đáy, 1 = sát đỉnh), % đổi so với đóng cửa trước. Thiếu dữ liệu -> None."""
    atrs, avgs = atr(candles), volume_averages(candles)
    out = []
    for i, (_, _o, h, l, c, v) in enumerate(candles):
        prev_atr = atrs[i - 1] if i else None
        prev_close = candles[i - 1][4] if i else None
        out.append({
            "vol_avg": avgs[i],
            "vol_ratio": v / avgs[i] if _ok(v) and avgs[i] else None,
            "atr": atrs[i],
            "spread_ratio": (h - l) / prev_atr if prev_atr else None,
            "close_pos": (c - l) / (h - l) if h > l else None,
            "change_pct": (c / prev_close - 1) * 100 if prev_close else None,
        })
    return out


def swings(candles, atrs=None, k=SWING_ATR):
    """Đỉnh, đáy xen kẽ (zigzag theo giá cao, thấp): giá quay đầu từ điểm cực trị ít nhất k × ATR14 của nến đang xét thì điểm
    cực trị đó được xác nhận. Trả [(index, price, "H" | "L", confirmed)]; điểm cuối là cực trị của sóng đang chạy, chưa xác nhận."""
    atrs = atrs if atrs is not None else atr(candles)
    start = next((i for i, a in enumerate(atrs) if a), None)
    if start is None:
        return []
    pivots, up, ext = [], None, None  # up: sóng đang chạy là sóng tăng; ext: index điểm cực trị của sóng đó
    hi = lo = start
    for i in range(start, len(candles)):
        h, l, gap = candles[i][2], candles[i][3], k * atrs[i]
        if up is None:  # chưa biết hướng: chờ tới khi cao nhất và thấp nhất cách nhau đủ xa
            hi = i if h > candles[hi][2] else hi
            lo = i if l < candles[lo][3] else lo
            if hi != lo and candles[hi][2] - candles[lo][3] >= gap:
                up = hi > lo
                pivots.append((lo, candles[lo][3], "L", True) if up else (hi, candles[hi][2], "H", True))
                ext = hi if up else lo
        elif up:
            if h >= candles[ext][2]:
                ext = i
            elif candles[ext][2] - l >= gap:
                pivots.append((ext, candles[ext][2], "H", True))
                up, ext = False, i
        else:
            if l <= candles[ext][3]:
                ext = i
            elif h - candles[ext][3] >= gap:
                pivots.append((ext, candles[ext][3], "L", True))
                up, ext = True, i
    if up is not None:
        pivots.append((ext, candles[ext][2] if up else candles[ext][3], "H" if up else "L", False))
    return pivots


def waves(candles, pivots, limit=MAX_WAVES):
    """Các sóng giữa hai đỉnh/đáy liên tiếp, kèm tổng KL (Weis Wave) và KL trung bình mỗi nến. Trả `limit` sóng gần nhất, cũ trước.

    state: "done" sóng đã xong; "extreme" sóng tới cực trị chưa xác nhận (có thể còn kéo dài); "tail" nhịp từ cực trị cuối tới
    nến cuối, chưa đủ k × ATR để thành sóng.
    """
    points = [(i, p, "done" if confirmed else "extreme") for i, p, _, confirmed in pivots]
    last = len(candles) - 1
    if points and points[-1][0] < last:
        points.append((last, candles[last][4], "tail"))
    out = []
    for (a, pa, _), (b, pb, state) in zip(points, points[1:]):
        vols = [c[5] for c in candles[a + 1:b + 1] if _ok(c[5])]
        out.append({
            "start": a, "end": b, "from": pa, "to": pb, "up": pb > pa, "bars": b - a, "state": state,
            "change_pct": (pb / pa - 1) * 100 if pa else None,
            "volume": sum(vols) if vols else None,
            "avg_volume": sum(vols) / len(vols) if vols else None,
        })
    return out[-limit:]


def volume_events(candles, stats, window=EVENT_WINDOW, limit=MAX_EVENTS):
    """Nến KL ≥ BIG_VOL × TB20 trong `window` nến gần nhất: lấy `limit` nến KL lớn nhất (so với TB20), trả theo thời gian."""
    first = max(0, len(candles) - window)
    found = [i for i in range(first, len(candles)) if _ok(stats[i]["vol_ratio"]) and stats[i]["vol_ratio"] >= BIG_VOL]
    found.sort(key=lambda i: stats[i]["vol_ratio"], reverse=True)
    return sorted(found[:limit])


def price_ranges(candles, periods=RANGE_PERIODS):
    """Cao nhất, thấp nhất (kèm index nến) của k nến gần nhất và vị trí giá đóng cửa cuối trong khoảng đó (0 = đáy, 1 = đỉnh)."""
    out = []
    close = candles[-1][4] if candles else None
    for k in periods:
        if len(candles) < k:
            continue
        part = range(len(candles) - k, len(candles))
        hi = max(part, key=lambda i: candles[i][2])
        lo = min(part, key=lambda i: candles[i][3])
        span = candles[hi][2] - candles[lo][3]
        out.append({"bars": k, "high": candles[hi][2], "high_at": hi, "low": candles[lo][3], "low_at": lo,
                    "position": (close - candles[lo][3]) / span if span else None})
    return out


def relative_strength(candles, index_candles, periods=RS_PERIODS):
    """So mã với VNINDEX chỉ trên các phiên có ở cả hai chuỗi (không so lệch phiên: nguồn này có phiên đang chạy, nguồn kia
    có thể chưa). Trả None nếu không có phiên chung; ngược lại {last_time, common, index_close, rows: [(k, mã %, chỉ số %)],
    ratio_position: vị trí tỷ lệ giá mã / VNINDEX trong khoảng thấp–cao 60 phiên chung (0 = thấp nhất, 1 = cao nhất)}."""
    closes = {c[0]: c[4] for c in index_candles if _ok(c[4]) and c[4] > 0}
    pairs = [(c[0], c[4], closes[c[0]]) for c in candles if c[0] in closes and c[4] > 0]
    if not pairs:
        return None
    rows = []
    for k in periods:
        if len(pairs) > k:
            s0, i0 = pairs[-1 - k][1], pairs[-1 - k][2]
            rows.append((k, (pairs[-1][1] / s0 - 1) * 100, (pairs[-1][2] / i0 - 1) * 100))
    ratios = [s / i for _, s, i in pairs[-60:]]
    span = max(ratios) - min(ratios)
    return {"last_time": pairs[-1][0], "common": len(pairs), "index_close": pairs[-1][2], "rows": rows,
            "ratio_position": (ratios[-1] - min(ratios)) / span if len(ratios) >= 20 and span else None}


def index_trend(index_candles, periods=RS_PERIODS):
    """Thị trường chung: % đổi của VNINDEX sau k phiên và vị trí trong khoảng thấp–cao 120 phiên."""
    closes = [c[4] for c in index_candles]
    rows = [(k, (closes[-1] / closes[-1 - k] - 1) * 100) for k in periods if len(closes) > k and closes[-1 - k]]
    ranges = price_ranges(index_candles, (120,))
    return {"last_time": index_candles[-1][0], "close": closes[-1], "rows": rows,
            "position": ranges[0]["position"] if ranges else None} if closes else None
