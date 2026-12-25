"""Số liệu Price Action cho trợ lý AI (người dùng đưa phương pháp ngày 25/12/2026: docs/price-action-knowledge-base.md).

Như wyckoff.py: mô hình ngôn ngữ đếm đỉnh đáy, dò vùng thanh khoản trên 250 nến thì dễ sai, nên server tính sẵn các con số mà
phương pháp dùng (đỉnh đáy đã xác nhận, cấu trúc, vùng thanh khoản chưa bị quét, phản ứng của giá tại đó, chuỗi xác nhận B1–B5,
FVG, order block, vùng rẻ/đắt, nén, lọc thanh khoản). Mô hình chỉ diễn giải và khớp thiết lập. Hàm thuần: không gọi mạng, không
đọc database.

Nến: [time, open, high, low, close, volume] tăng dần theo thời gian (như clean_view trả về); volume có thể None.
Ngưỡng lấy từ file tri thức, phần lớn là giá trị khởi điểm [BS], CHƯA kiểm định. Đo ngày 25/12/2026 trên 120 mã 2023–2026: các
thiết lập LQ máy dò được chỉ thắng 48–51% (chạm mục tiêu trước cắt lỗ 1:1 trong 10 phiên), nên đây là mô tả, không phải tín hiệu.
Bản JavaScript cho ô Tổng hợp trên biểu đồ: static/js/indicators/tong-hop.js (cùng định nghĩa đỉnh xoay, cấu trúc, quét, dịch chuyển).
"""

import statistics
from collections import defaultdict

from .wyckoff import _ok, atr, volume_averages

SWING_N = 3  # đỉnh xoay: cao hơn 3 nến mỗi bên (mục 3.1), chỉ biết chắc sau 3 nến
MINOR_N = 1  # đỉnh, đáy phụ cho bước B4 (đổi cấu trúc)
EQUAL_ATR = 0.25  # hai đỉnh (đáy) lệch nhau ≤ 0,25 ATR14 là đỉnh (đáy) bằng nhau (mục 2.1)
LOOKBACK = 120  # nến gần nhất tìm vùng thanh khoản, FVG, order block
YEAR = 250  # 52 tuần
ROUND_ATR = 2.0  # số tròn chỉ đưa vào khi cách giá ≤ 2 ATR14 (ưu tiên thấp, chỉ có ích khi trùng vùng khác)
EVENT_WINDOW = 20  # nến gần nhất tìm phản ứng của giá tại vùng thanh khoản
RECLAIM = 2  # đóng cửa trở lại trong 1–2 phiên là quét (mục 4)
FAILED = 3  # đóng cửa ngoài mức từ 3 phiên rồi mới quay lại: phá vỡ thất bại, không phải quét
RUN_ATR = 0.25  # lấy rồi đi tiếp: đóng cửa ngoài mức ≥ 0,25 ATR14
RUN_VOL = 1.5  # và KL ≥ 1,5 lần TB20
BODY_ATR = 1.5  # dịch chuyển mạnh: thân nến ≥ 1,5 ATR14 (mục 6)
SUM_ATR = 2.0  # hoặc 3 nến cùng chiều cộng lại ≥ 2 ATR14
CLOSE_EDGE = 0.25  # và đóng cửa ở 25% cuối biên độ theo chiều dịch chuyển
CHAIN_BARS = 10  # B3, B4 phải xong trong 10 phiên kể từ phiên quét; giá lùi (B5) trong 10 phiên kể từ B4
OB_BACK = 5  # order block: nến ngược màu cuối cùng trong 5 nến trước cú dịch chuyển
SQUEEZE = 0.7  # nén: biên độ trung bình 5 phiên ≤ 0,7 ATR14 đo trước đó (LQ-5)
SQUEEZE_BARS = 5
VALUE_DAYS = 20  # GTGD20 = trung vị giá trị khớp lệnh 20 phiên (trung vị để tránh phiên đột biến)
ORDER_SHARE = 0.05  # đặt tối đa 5% GTGD20 mỗi phiên
HOLD_SHARE = 0.10  # giữ tối đa 10% GTGD20, tức thoát hết trong 2 phiên
MAX_LEVELS = 4  # vùng thanh khoản gần nhất mỗi phía
MAX_EVENTS = 6
MAX_ZONES = 2  # FVG, order block còn hiệu lực gần nhất mỗi chiều


def pivots(candles, n=SWING_N):
    """Đỉnh, đáy xoay: giá cao (thấp) nhất so với n nến mỗi bên (bằng nến bên trái vẫn tính, để hai đỉnh bằng nhau không mất cả
    hai). Chỉ trả điểm đã có đủ n nến bên phải. [{i, price, kind: "H" | "L"}] theo thời gian; một nến có thể vừa là đỉnh vừa là đáy."""
    out = []
    for j in range(n, len(candles) - n):
        h, l = candles[j][2], candles[j][3]
        left, right = candles[j - n:j], candles[j + 1:j + n + 1]
        if all(h >= c[2] for c in left) and all(h > c[2] for c in right):
            out.append({"i": j, "price": h, "kind": "H"})
        if all(l <= c[3] for c in left) and all(l < c[3] for c in right):
            out.append({"i": j, "price": l, "kind": "L"})
    return out


def structure(candles, swings, n=SWING_N):
    """Cấu trúc chính: đóng cửa vượt đỉnh xoay gần nhất chưa bị phá là phá đỉnh (BOS nếu đang tăng, đảo chiều nếu đang giảm),
    thủng đáy xoay gần nhất là phá đáy. Đỉnh đáy chỉ dùng từ nến thứ n sau nó (nhìn sớm hơn là nhìn trước tương lai).

    Trả {trend: 1 | -1 | 0, breaks: [{i, way, kind, level, pivot, protected}], protected}; protected là đáy (đỉnh) tạo ra nhịp phá
    gần nhất: còn giữ thì xu hướng còn hiệu lực (mục 3.3). Chưa có lần phá nào thì so hai đỉnh, hai đáy gần nhất."""
    ready = defaultdict(list)
    for p in swings:
        ready[p["i"] + n].append(p)
    last = {"H": None, "L": None}
    broken = set()
    trend, breaks = 0, []
    for k, c in enumerate(candles):
        for p in ready.get(k, []):
            last[p["kind"]] = p
        for kind, way in (("H", 1), ("L", -1)):
            p = last[kind]
            if p is None or p["i"] in broken or (c[4] - p["price"]) * way <= 0:
                continue
            broken.add(p["i"])
            name = "BOS (tiếp diễn)" if trend == way else "đảo chiều cấu trúc" if trend == -way else "phá cấu trúc đầu tiên"
            other = last["L" if way > 0 else "H"]
            breaks.append({"i": k, "way": way, "kind": name, "level": p["price"], "pivot": p["i"],
                           "protected": dict(other) if other else None})
            trend = way
    if not breaks:
        highs = [p["price"] for p in swings if p["kind"] == "H"][-2:]
        lows = [p["price"] for p in swings if p["kind"] == "L"][-2:]
        if len(highs) == 2 and len(lows) == 2:
            trend = 1 if highs[1] > highs[0] and lows[1] > lows[0] else -1 if highs[1] < highs[0] and lows[1] < lows[0] else 0
    return {"trend": trend, "breaks": breaks, "protected": breaks[-1]["protected"] if breaks else None}


def _swept(candles, p, until):
    """Phiên đầu tiên sau đỉnh (đáy) có râu vượt qua nó, tới nến until; None nếu chưa."""
    col, way = (2, 1) if p["kind"] == "H" else (3, -1)
    for k in range(p["i"] + 1, until + 1):
        if (candles[k][col] - p["price"]) * way > 0:
            return k
    return None


def _round_numbers(price, gap):
    """Số tròn 1, 2, 5 × 10^k (10, 20, 50, 100 nghìn đồng; mốc trăm điểm của chỉ số) cách giá không quá gap."""
    out = set()
    k = 1
    while k <= price * 10:
        for m in (1, 2, 5):
            v = m * k
            if v != price and abs(v - price) <= gap:
                out.add(v)
        k *= 10
    return sorted(out)


def levels(candles, swings, atrs, n=SWING_N):
    """Vùng thanh khoản chưa bị quét quanh giá (mục 2.1): đỉnh/đáy bằng nhau (ưu tiên 1), cao/thấp nhất 52 tuần (1), đỉnh/đáy xoay
    trong 120 nến (2), số tròn gần giá (3). Mỗi phía tối đa MAX_LEVELS mức gần giá nhất. [{price, side, kind, priority, at, count}]
    side 1 = phía trên (thanh khoản mua), -1 = phía dưới (thanh khoản bán); at = nến gần nhất tạo nên mức."""
    t = len(candles) - 1
    a = atrs[t] if t >= 0 else None
    if not _ok(a):
        return []
    price = candles[t][4]
    recent = [p for p in swings if p["i"] >= t - LOOKBACK and p["i"] + n <= t]
    clean = {id(p) for p in recent if _swept(candles, p, t) is None}
    # Đỉnh sau cao hơn đỉnh trước trong sai số "bằng nhau" là hai đỉnh bằng nhau, không phải đỉnh trước đã bị quét: giữ cả hai.
    pair = lambda p, q: q["kind"] == p["kind"] and abs(q["price"] - p["price"]) <= EQUAL_ATR * a  # noqa: E731
    fresh = [p for p in recent if id(p) in clean
             or any(id(q) in clean and pair(p, q) and q["i"] == _swept(candles, p, t) for q in recent)]
    out = []
    for kind, side in (("H", 1), ("L", -1)):
        group = sorted((p for p in fresh if p["kind"] == kind), key=lambda p: p["price"])
        cluster = []
        for p in group + [None]:
            if p is not None and (not cluster or p["price"] - cluster[-1]["price"] <= EQUAL_ATR * a):
                cluster.append(p)
                continue
            if cluster:
                edge = max(cluster, key=lambda q: q["price"]) if side > 0 else min(cluster, key=lambda q: q["price"])
                many = len(cluster) >= 2
                out.append({"price": edge["price"], "side": side, "count": len(cluster), "at": max(q["i"] for q in cluster),
                            "priority": 1 if many else 2,
                            "kind": ("đỉnh bằng nhau" if side > 0 else "đáy bằng nhau") if many else ("đỉnh xoay" if side > 0 else "đáy xoay")})
            cluster = [p] if p is not None else []
    span = candles[max(0, t - YEAR + 1):t + 1]
    for side, col, name in ((1, 2, "cao nhất"), (-1, 3, "thấp nhất")):
        k = max(range(len(span)), key=lambda q: span[q][col] * side)
        value, at = span[k][col], t - len(span) + 1 + k
        if at == t:
            continue  # chính nến cuối: đang ở cực trị, chưa thành mức chờ
        label = f"{name} {'52 tuần' if len(span) >= YEAR else f'{len(span)} nến'}"
        same = next((x for x in out if x["side"] == side and abs(x["price"] - value) <= EQUAL_ATR * a), None)
        if same:
            same.update(kind=f"{same['kind']}, {label}", priority=1)
        else:
            out.append({"price": value, "side": side, "kind": label, "priority": 1, "at": at, "count": 1})
    for v in _round_numbers(price, ROUND_ATR * a):
        side = 1 if v > price else -1
        if not any(x["side"] == side and abs(x["price"] - v) <= EQUAL_ATR * a for x in out):
            out.append({"price": v, "side": side, "kind": "số tròn", "priority": 3, "at": None, "count": 1})
    above = sorted((x for x in out if x["side"] > 0 and x["price"] > price), key=lambda x: x["price"])[:MAX_LEVELS]
    below = sorted((x for x in out if x["side"] < 0 and x["price"] < price), key=lambda x: -x["price"])[:MAX_LEVELS]
    return above + below


def _displaced(candles, atrs, k, way):
    """Nến k là dịch chuyển mạnh theo chiều way: thân ≥ 1,5 ATR (ATR của nến trước) hoặc 3 nến tới k cộng lại ≥ 2 ATR, và đóng cửa ở
    25% cuối biên độ theo chiều đó."""
    if k < 1 or not _ok(atrs[k - 1]):
        return False
    _t, o, h, l, c, _v = candles[k]
    if h <= l:
        return False
    pos = (c - l) / (h - l)
    if (pos < 1 - CLOSE_EDGE) if way > 0 else (pos > CLOSE_EDGE):
        return False
    if (c - o) * way >= BODY_ATR * atrs[k - 1]:
        return True
    return k >= 3 and _ok(atrs[k - 3]) and (c - candles[k - 2][1]) * way >= SUM_ATR * atrs[k - 3]


def events(candles, swings, atrs, stats, n=SWING_N):
    """Phản ứng của giá khi chạm vùng thanh khoản (đỉnh/đáy xoay) trong EVENT_WINDOW nến gần nhất (mục 4):
    quét rồi quay lại | lấy rồi đi tiếp | lấy, chờ nến theo | phá vỡ thất bại | chưa ngã ngũ. Lần đầu râu vượt mức mới tính.
    [{i, way, kind, level, pivot, outside, back, vol_ratio, count}] theo thời gian; way 1 = vượt đỉnh, -1 = thủng đáy; outside = số
    phiên liền đóng cửa ngoài mức tính từ phiên vượt; back = phiên đóng cửa trở lại (None nếu chưa); count = số đỉnh (đáy) cùng giá."""
    t = len(candles) - 1
    out = []
    for p in swings:
        if p["i"] < t - LOOKBACK - EVENT_WINDOW:
            continue
        s = _swept(candles, p, t)
        if s is None or s < max(p["i"] + n, t - EVENT_WINDOW + 1):
            continue
        way = 1 if p["kind"] == "H" else -1
        beyond = lambda k: (candles[k][4] - p["price"]) * way > 0  # noqa: E731
        run = 0
        while s + run <= t and beyond(s + run):
            run += 1
        back = s + run if s + run <= t else None
        a = atrs[s - 1] if s >= 1 else None
        vol = stats[s]["vol_ratio"]
        if back is not None:
            kind = "quét rồi quay lại" if run <= RECLAIM else "phá vỡ thất bại"
        elif _ok(a) and (candles[s][4] - p["price"]) * way >= RUN_ATR * a and _ok(vol) and vol >= RUN_VOL:
            kind = "lấy rồi đi tiếp" if s < t else "lấy, chờ nến theo"
        else:
            kind = "chưa ngã ngũ"
        same = next((e for e in out if e["i"] == s and e["way"] == way and e["level"] == p["price"]), None)
        if same:  # hai đỉnh (đáy) cùng giá bị quét cùng một nến: một sự kiện, ghi số đỉnh (đáy) bằng nhau
            same["count"] += 1
            same["pivot"] = max(same["pivot"], p["i"])
            continue
        out.append({"i": s, "way": way, "kind": kind, "level": p["price"], "pivot": p["i"], "outside": run, "back": back,
                    "vol_ratio": vol, "count": 1})
    out.sort(key=lambda e: (e["i"], -e["way"]))
    return out[-MAX_EVENTS:]


def chain(candles, event, minors, atrs):
    """Chuỗi xác nhận sau một cú quét (mục 5). Quét đáy thì chuỗi đi lên (way 1), quét đỉnh thì đi xuống (way −1).
    Trả {way, sweep, extreme, displacement, shift, minor, state, leg_mid, cheap}: displacement, shift là nến của B3, B4 (None nếu
    chưa); state: "hủy" (đóng cửa qua cực trị cú quét), "quá hạn" (quá 10 phiên chưa đủ B3, B4, hoặc quá 10 phiên sau B4 chưa lùi),
    "đủ B1–B4, chờ giá lùi", "đang ở vùng vào (nửa rẻ)", "chờ dịch chuyển" hoặc "chờ đổi cấu trúc"."""
    t = len(candles) - 1
    way = -event["way"]  # quét đáy (way sự kiện −1) mở chuỗi đi lên
    s = event["i"]
    end = event["back"] if event["back"] is not None else s
    extreme = min(candles[k][3] for k in range(s, end + 1)) if way > 0 else max(candles[k][2] for k in range(s, end + 1))
    kind = "H" if way > 0 else "L"
    minor = next((m for m in reversed(minors) if m["kind"] == kind and m["i"] + MINOR_N <= s and m["i"] < s), None)
    out = {"way": way, "sweep": s, "extreme": extreme, "displacement": None, "shift": None, "minor": minor["price"] if minor else None,
           "state": "", "leg_mid": None, "cheap": None}
    for k in range(s, t + 1):
        if (candles[k][4] - extreme) * way < 0:
            out["state"] = "hủy"
            return out
        if k > s + CHAIN_BARS:
            continue
        if out["displacement"] is None and _displaced(candles, atrs, k, way):
            out["displacement"] = k
        if out["shift"] is None and minor and k > s and (candles[k][4] - minor["price"]) * way > 0:
            out["shift"] = k
    if out["displacement"] is None or out["shift"] is None:
        out["state"] = "quá hạn" if t - s > CHAIN_BARS else "chờ dịch chuyển" if out["displacement"] is None else "chờ đổi cấu trúc"
        return out
    top = max(candles[k][2] for k in range(s, t + 1)) if way > 0 else min(candles[k][3] for k in range(s, t + 1))
    out["leg_mid"] = (top + extreme) / 2
    out["cheap"] = (candles[t][4] - out["leg_mid"]) * way <= 0
    if out["cheap"]:
        out["state"] = "đang ở vùng vào (nửa rẻ của nhịp mới)"
    else:
        out["state"] = "quá hạn" if t - out["shift"] > CHAIN_BARS else "đủ B1–B4, chờ giá lùi"
    return out


def zones(candles, atrs, struct):
    """FVG và order block sinh ra từ cú dịch chuyển có phá cấu trúc (mục 6), còn hiệu lực ở nến cuối.
    FVG chiều tăng: đáy nến sau > đỉnh nến trước của nến dịch chuyển, vùng = [đỉnh nến trước, đáy nến sau], hết hiệu lực khi đóng cửa
    dưới đỉnh nến trước. Order block chiều tăng: nến giảm cuối cùng trong 5 nến trước cú dịch chuyển, vùng = biên độ nến đó, hết hiệu
    lực khi đóng cửa dưới đáy nến. Chiều giảm phản chiếu. [{kind, way, low, high, i}] gần nhất trước."""
    t = len(candles) - 1
    found = []
    for b in struct["breaks"]:
        k, way = b["i"], b["way"]
        if k < t - LOOKBACK:
            continue
        moves = [m for m in range(max(1, k - 2), k + 1) if _displaced(candles, atrs, m, way)]
        if not moves:
            continue  # phá cấu trúc không kèm dịch chuyển mạnh: không có dấu chân giá đáng xét
        m = moves[0]
        if m + 1 <= t:
            before, after = candles[m - 1], candles[m + 1]
            low, high = (before[2], after[3]) if way > 0 else (after[2], before[3])
            if high > low:
                found.append({"kind": "FVG", "way": way, "low": low, "high": high, "i": m})
        for j in range(m - 1, max(-1, m - 1 - OB_BACK), -1):
            if (candles[j][4] - candles[j][1]) * way < 0:
                found.append({"kind": "order block", "way": way, "low": candles[j][3], "high": candles[j][2], "i": j})
                break
    alive = []
    for z in found:
        edge = z["low"] if z["way"] > 0 else z["high"]
        start = z["i"] + (2 if z["kind"] == "FVG" else 1)
        if all((candles[k][4] - edge) * z["way"] >= 0 for k in range(start, t + 1)):
            alive.append(z)
    out, seen = [], set()
    for z in sorted(alive, key=lambda z: -z["i"]):
        key = (z["kind"], z["way"])
        if sum(1 for x in out if (x["kind"], x["way"]) == key) < MAX_ZONES and (z["kind"], z["i"]) not in seen:
            out.append(z)
            seen.add((z["kind"], z["i"]))
    return out


def premium(candles, swings):
    """Vùng rẻ, vùng đắt: chia đôi nhịp giữa đỉnh và đáy xoay gần nhất. {low, high, up, position}: up = nhịp đó đi lên (đáy trước
    đỉnh); position = vị trí giá đóng cửa cuối (0 = đáy, 1 = đỉnh; dưới 0,5 là rẻ)."""
    hs = [p for p in swings if p["kind"] == "H"]
    ls = [p for p in swings if p["kind"] == "L"]
    if not hs or not ls or hs[-1]["price"] <= ls[-1]["price"]:
        return None
    h, l = hs[-1], ls[-1]
    return {"low": l["price"], "high": h["price"], "up": l["i"] < h["i"],
            "position": (candles[-1][4] - l["price"]) / (h["price"] - l["price"])}


def squeeze(candles, atrs):
    """Nén (LQ-5): biên độ trung bình 5 phiên gần nhất so với ATR14 đo ngay trước đó. {ratio, high, low, tight}."""
    t = len(candles) - 1
    if t < SQUEEZE_BARS + 1 or not _ok(atrs[t - SQUEEZE_BARS]):
        return None
    part = candles[t - SQUEEZE_BARS + 1:]
    ratio = sum(c[2] - c[3] for c in part) / SQUEEZE_BARS / atrs[t - SQUEEZE_BARS]
    return {"ratio": ratio, "high": max(c[2] for c in part), "low": min(c[3] for c in part), "tight": ratio <= SQUEEZE}


def liquidity(candles):
    """Lọc thanh khoản của mã (mục 2.3): GTGD20 = trung vị giá trị khớp (giá đóng × KL) 20 phiên; đặt tối đa 5%, giữ tối đa 10%.
    None nếu thiếu KL. Chỉ có nghĩa với nến ngày; người gọi tự bỏ qua khung khác."""
    values = [c[4] * c[5] for c in candles[-VALUE_DAYS:] if _ok(c[5])]
    if len(values) < VALUE_DAYS:
        return None
    median = statistics.median(values)
    return {"median": median, "order": ORDER_SHARE * median, "hold": HOLD_SHARE * median, "zero_days": sum(1 for v in values if v <= 0)}


def analyze(candles, stats=None):
    """Mọi số liệu Price Action của nến đang xem (dùng ở build_context). stats: wyckoff.bar_stats nếu đã có (lấy vol_ratio)."""
    atrs = atr(candles)
    if stats is None:
        avgs = volume_averages(candles)
        stats = [{"vol_ratio": c[5] / a if _ok(c[5]) and a else None} for c, a in zip(candles, avgs)]
    swings = pivots(candles)
    minors = pivots(candles, MINOR_N)
    struct = structure(candles, swings)
    evs = events(candles, swings, atrs, stats)
    sweep = next((e for e in reversed(evs) if e["kind"] == "quét rồi quay lại"), None)
    return {
        "atr": atrs[-1] if atrs else None,
        "swings": swings,
        "structure": struct,
        "levels": levels(candles, swings, atrs),
        "events": evs,
        "chain": chain(candles, sweep, minors, atrs) if sweep else None,
        "zones": zones(candles, atrs, struct),
        "premium": premium(candles, swings),
        "squeeze": squeeze(candles, atrs),
        "liquidity": liquidity(candles),
    }
