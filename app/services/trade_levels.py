"""Mốc giá cho trang Tín hiệu và nhóm tiêu chí "Điểm mua" của bộ lọc: đường xu hướng dưới, hỗ trợ cứng, dao găm, vùng khối lượng
lớn (VPVR), các cản phía trên để đặt mục tiêu, cắt lỗ theo ATR. Hàm thuần trên nến ngày, không gọi mạng, không đọc database.

Nến: (time, open, high, low, close, volume) cũ tới mới, giá theo đồng (như Series.tuples của filter_criteria.py).

Người dùng chốt ngày 26/12/2026:
- Cắt lỗ = giá vào − 2 × ATR14 lúc mua (STOP_ATR).
- Cản phía trên: SMC, VPVR, dao găm, mây Ichimoku và Kijun, BB trên, đỉnh Price Action, đỉnh 52 tuần (resistances).
- Mục tiêu của mục gia tăng (và mục cũ): cản đầu tiên cách giá vào ≥ 1,5 × 2 = 3 ATR (REWARD_RISK), cản gần hơn bỏ qua
  (pick_target). Điểm mua của trang Tín hiệu từ 26/12/2026 theo Ichimoku Trịnh Phát (ichimoku_tp.py), không dùng các mốc ở đây.
- Năm điểm mua (nay chỉ còn ở trang Bộ lọc): chạm trendline dưới có lực đỡ; outband (đóng cửa dưới dải BB dưới, dùng bb_position
  của bộ lọc); giảm mạnh về hỗ trợ cứng; đang rơi có dòng tiền vào; rơi mạnh về dao găm. Trendline, hỗ trợ cứng, dao găm cần nến
  đỡ ở phiên cuối (đóng cửa nửa trên biên độ). Tiêu chí nằm ở filter_criteria.py (mục "entry"), ngưỡng ở đây.
Các ngưỡng dưới đây là giá trị khởi điểm, CHƯA đo tỉ lệ thắng.
"""

from . import indicators as ind
from . import price_action
from .wyckoff import atr as atr_series

ATR_N = 14
STOP_ATR = 2.0  # cắt lỗ = giá vào − 2 ATR (người dùng chọn)
REWARD_RISK = 1.5  # mục tiêu cách giá vào ≥ 1,5 lần khoảng cắt lỗ (người dùng chọn)
TOUCH_ATR = 0.25  # "chạm" một mốc: giá thấp nhất cách mốc ≤ 0,25 ATR (bằng sai số "đỉnh bằng nhau" của Price Action)
HOLD_SHARE = 0.5  # lực đỡ: đóng cửa ở nửa trên biên độ phiên (rút chân)
DROP_BARS = 10  # "giảm mạnh": đỉnh cao nhất 10 phiên − giá thấp phiên cuối ≥ DROP_ATR
DROP_ATR = 3.0
FALL_ATR = 2.0  # "đang rơi": phiên trước dưới MA20 và đã rơi ≥ 2 ATR từ đỉnh 10 phiên
FLOW_RATIO = 1.5  # "dòng tiền tham gia" lúc đang rơi: KL ≥ 1,5 lần TB20 và nến xanh
HARD_BARS = 250  # tìm hỗ trợ cứng, cản phía trên trong 52 tuần
HARD_ZONE = 0.5  # các đỉnh/đáy xoay cách nhau ≤ 0,5 ATR gom thành một vùng
HARD_MIN = 2  # vùng được chạm ≥ 2 lần (đỉnh hay đáy đều tính: đỉnh cũ bị vượt thành hỗ trợ) là hỗ trợ cứng
TREND_BARS = 120  # trendline nối hai đáy xoay gần nhất trong 120 phiên
DAGGERS = (65, 129)  # dao găm của Ichimoku dự phóng (DG65, DG129 = (cao nhất + thấp nhất) ÷ 2 của N phiên)
ICHIMOKU = (9, 17, 26, 26)  # Tenkan, Kijun, Senkou B, dịch mây: bộ số Ichimoku Trịnh Phát của biểu đồ (indicators/ichimoku.js)
VP_BARS, VP_ROWS, VP_VA = 120, 50, 70  # VPVR: 120 phiên, 50 hàng giá (như nhóm chỉ báo), Value Area 70%
VP_NODE = 1.5  # hàng có KL ≥ 1,5 lần trung bình các hàng và cao hơn hai hàng kề là vùng giao dịch nhiều
BB_N, BB_MULT = 20, 2.0


def last_atr(candles, n=ATR_N):
    """ATR Wilder n phiên ở nến cuối (đồng), None nếu chưa đủ nến."""
    a = ind.atr([c[2] for c in candles], [c[3] for c in candles], [c[4] for c in candles], n)
    return a[-1] if a else None


def stop_of(entry, atr):
    return entry - STOP_ATR * atr if entry and atr else None


def trendline(candles):
    """Đường xu hướng dưới: nối hai đáy xoay (N = 3) gần nhất trong TREND_BARS phiên, đáy sau cao hơn đáy trước; còn hiệu lực khi
    chưa phiên nào (từ sau đáy thứ hai tới phiên trước) đóng cửa dưới đường. Trả {value, low1, low2} (giá của đường ở nến cuối),
    hoặc None."""
    part = candles[-TREND_BARS:]
    lows = [p for p in price_action.pivots(part) if p["kind"] == "L"]
    if len(lows) < 2:
        return None
    p1, p2 = lows[-2], lows[-1]
    if p2["price"] <= p1["price"]:
        return None
    slope = (p2["price"] - p1["price"]) / (p2["i"] - p1["i"])
    line = lambda i: p1["price"] + slope * (i - p1["i"])  # noqa: E731
    t = len(part) - 1
    if any(part[i][4] < line(i) for i in range(p2["i"] + 1, t)):
        return None
    return {"value": line(t), "low1": p1["price"], "low2": p2["price"]}


def hard_supports(candles, atr):
    """Vùng giá đã được chạm ≥ HARD_MIN lần trong HARD_BARS phiên (đỉnh và đáy xoay gom trong ±HARD_ZONE ATR).
    [{price, count}] giá tăng dần; price = trung bình các mốc trong vùng."""
    if not atr:
        return []
    piv = sorted(p["price"] for p in price_action.pivots(candles[-HARD_BARS:]))
    out, group = [], []
    for v in piv + [None]:
        if v is not None and (not group or v - group[0] <= HARD_ZONE * atr):
            group.append(v)
            continue
        if len(group) >= HARD_MIN:
            out.append({"price": sum(group) / len(group), "count": len(group)})
        group = [v] if v is not None else []
    return out


def daggers(candles):
    """{65: giá, 129: giá} dao găm ở nến cuối, None nếu chưa đủ nến."""
    highs, lows = [c[2] for c in candles], [c[3] for c in candles]
    return {n: ind.midpoint(highs, lows, n)[-1] for n in DAGGERS}


def volume_profile(candles, bars=VP_BARS, rows=VP_ROWS, va=VP_VA):
    """VPVR trên `bars` phiên gần nhất, cùng cách chia như static/js/indicators/vpvr.js: KL mỗi phiên chia đều theo đoạn
    đỉnh–đáy vào các hàng giá. Trả {poc, vah, val, nodes: [giá giữa các hàng giao dịch nhiều]} hoặc None."""
    part = candles[-bars:]
    if not part:
        return None
    hi, lo = max(c[2] for c in part), min(c[3] for c in part)  # như bản JS: nến KL 0 vẫn tính vào khoảng giá
    step = (hi - lo) / rows
    if step <= 0:
        return None
    vol = [0.0] * rows
    row_of = lambda p: min(rows - 1, max(0, int((p - lo) // step)))  # noqa: E731
    for c in part:
        if not c[5]:
            continue
        span = c[2] - c[3]
        if span <= 0:
            vol[row_of(c[4])] += c[5]
            continue
        for r in range(row_of(c[3]), row_of(c[2]) + 1):
            a, b = max(c[3], lo + r * step), min(c[2], lo + (r + 1) * step)
            if b > a:
                vol[r] += c[5] * (b - a) / span
    total = sum(vol)
    poc = max(range(rows), key=lambda r: (vol[r], -r))
    low_r = high_r = poc
    acc = vol[poc]
    while acc < total * va / 100 and (low_r > 0 or high_r < rows - 1):
        below = vol[low_r - 1] if low_r > 0 else -1
        above = vol[high_r + 1] if high_r < rows - 1 else -1
        if above >= below:
            high_r += 1
            acc += vol[high_r]
        else:
            low_r -= 1
            acc += vol[low_r]
    mean = total / rows
    nodes = [lo + (r + 0.5) * step for r in range(rows)
             if vol[r] >= VP_NODE * mean and (r == 0 or vol[r] > vol[r - 1]) and (r == rows - 1 or vol[r] >= vol[r + 1])]
    return {"poc": lo + (poc + 0.5) * step, "vah": lo + (high_r + 1) * step, "val": lo + low_r * step, "nodes": nodes}


def resistances(candles):
    """Mọi mốc có thể làm cản/mục tiêu (chưa lọc theo giá): [{price, src}]. Nguồn: đỉnh xoay Price Action và đỉnh 52 tuần,
    order block / FVG chiều giảm của SMC (mép dưới), VPVR (POC, VAH, vùng giao dịch nhiều), dao găm 65 / 129, Kijun và hai mép
    mây Ichimoku đang nằm ở nến cuối (Senkou tính từ ICHIMOKU[3] phiên trước, như mây vẽ trên biểu đồ), dải BB trên."""
    out = []
    part = candles[-HARD_BARS:]
    if len(part) < 20:
        return out
    swings = price_action.pivots(part)
    out += [{"price": p["price"], "src": "đỉnh Price Action"} for p in swings if p["kind"] == "H"]
    out.append({"price": max(c[2] for c in part), "src": "đỉnh 52 tuần" if len(part) >= HARD_BARS else f"đỉnh {len(part)} phiên"})
    struct = price_action.structure(part, swings)
    for z in price_action.zones(part, atr_series(part), struct):
        if z["way"] < 0:
            out.append({"price": z["low"], "src": f"{z['kind']} giảm (SMC)"})
    vp = volume_profile(part)
    if vp:
        out += [{"price": vp["poc"], "src": "VPVR POC"}, {"price": vp["vah"], "src": "VPVR VAH"}]
        out += [{"price": v, "src": "VPVR vùng giao dịch nhiều"} for v in vp["nodes"]]
    for n, v in daggers(part).items():
        if v is not None:
            out.append({"price": v, "src": f"dao găm {n}"})
    _, kijun, span_a, span_b = ind.ichimoku([c[2] for c in part], [c[3] for c in part], *ICHIMOKU)
    for v, src in ((kijun[-1], "Kijun"), (span_a[-1], "mây Ichimoku (Senkou A)"), (span_b[-1], "mây Ichimoku (Senkou B)")):
        if v is not None:
            out.append({"price": v, "src": src})
    _, up, _ = ind.bollinger([c[4] for c in part], BB_N, BB_MULT)
    if up and up[-1] is not None:
        out.append({"price": up[-1], "src": "BB trên"})
    return out


def pick_target(levels, entry, atr):
    """Mua gia tăng: (giá, nguồn) mục tiêu là mốc thấp nhất trong `levels` cách giá vào ≥ REWARD_RISK × STOP_ATR × ATR, cản gần
    hơn thì bỏ qua. Không có mốc nào đủ biên thì lấy đúng khoảng đó (ghi rõ nguồn). None nếu thiếu ATR."""
    if not entry or not atr:
        return None, None
    need = entry + REWARD_RISK * STOP_ATR * atr
    far = sorted((x for x in levels if x["price"] >= need), key=lambda x: x["price"])
    if far:
        return far[0]["price"], far[0]["src"]
    return need, f"{REWARD_RISK * STOP_ATR:g} ATR (chưa có cản đủ biên)"


def plan(candles):
    """Số liệu một mã để trang Tín hiệu đặt cắt lỗ, mục tiêu của mục gia tăng: {atr, levels}. levels dùng cho pick_target với giá
    vào bất kỳ."""
    a = last_atr(candles)
    return {"atr": a, "levels": resistances(candles) if a else []}
