"""Vùng cung cầu và đường giá dự phóng theo cung cầu cho Dự đoán AI của trang backtest (mo_phong_backtest.ai_of). Chỉ đọc nến,
không gọi mạng.

Người dùng chọn ngày 26/12/2026 (bỏ bản dải rộng trước đó: "đo vùng rộng thế thì lại chả trúng", muốn MỘT đường giá theo cung cầu):
- Vùng: cung cầu cổ điển, tức nền giá 1–6 nến nhỏ ngay trước cú dịch chuyển mạnh (nến lớn, khối lượng lớn). Nền trước cú tăng là cầu
  (RBR: tăng – nền – tăng, DBR: giảm – nền – tăng), nền trước cú giảm là cung (DBD, RBD). Cộng order block và FVG của SMC
  (price_action.zones). Chỉ dùng vùng còn mới (giá chưa quay lại chạm mép gần). Vùng khung tuần mạnh hơn vùng khung ngày.
- Đường: theo vị trí giá và xu hướng. Giá đang ở (hoặc sát) vùng cung thì phản ứng xuống vùng cầu trước; đang ở (hoặc vừa rời) vùng
  cầu thì lên vùng cung trước; ở khoảng giữa thì theo xu hướng. Xu hướng (lần phá cấu trúc BOS/CHoCH gần nhất của SMC) quyết định vùng
  nào bị phá: xu hướng tăng thì vùng cung khung ngày phản ứng một lần rồi bị phá, giá đi tiếp tới vùng cung kế tiếp; xu hướng giảm thì
  vùng cầu bị thủng như vậy. Vùng thuận xu hướng giữ (giá bật lại). Vùng khung tuần ngược xu hướng giữ trong cả tầm dự phóng. Không có
  xu hướng thì mọi vùng giữ, giá dao động giữa cung và cầu. Mỗi nhịp đi với tốc độ nhịp quá khứ của mã (mo_phong_backtest.leg_pace).
- Đo: sai lệch trung bình giữa đường và giá thật so với đường đứng yên, đúng hướng nhịp đầu, chạm vùng rồi đảo (score_ai, do_ai4).

Mép gần (prox) là mép vùng phía giá đang đứng: vùng cầu là đỉnh thân nến cao nhất của nền, vùng cung là đáy thân nến thấp nhất của nền;
mép xa (dist) là đáy (đỉnh) thấp (cao) nhất của nền. Order block, FVG dùng cả biên độ của vùng.
"""
import math

from app.services import price_action as pa
from app.services.wyckoff import atr as wyckoff_atr

BASE_MAX = 6  # nền giá dài tối đa 6 nến (cung cầu cổ điển: 1–6 nến)
BASE_BODY = 0.5  # nến nền: thân ≤ 50% biên độ nến (nến nhỏ, cân bằng cung cầu)
OUT_VOL = 1.5  # nến bứt phá khỏi nền: khối lượng ≥ 1,5 lần trung bình 20 nến trước (như price_action.RUN_VOL)
VOL_N = 20
LOOK = 250  # vùng khung ngày sinh trong 250 nến gần nhất (52 tuần)
LOOK_WEEK = 104  # vùng khung tuần sinh trong 104 tuần gần nhất
FAR = 10.0  # chỉ xét vùng cách giá trong 10 ATR (26 nến với tốc độ nhịp thường gặp 0,4–0,6 ATR/nến không đi xa hơn)
TOUCH = 0.25  # giá cách mép gần ≤ 0,25 ATR coi như đã ở vùng (trade_levels.TOUCH_ATR)
EDGE = 0.25  # vị trí trong khoảng cầu – cung: ≤ 25% là vừa rời cầu, ≥ 75% là sát cung
MAX_LEGS = 12  # chặn vòng lặp: 26 nến không có quá chừng này nhịp


def _avg(values):
    return sum(values) / len(values) if values else 0.0


def base_zones(candles, atrs):
    """Vùng cung cầu cổ điển trên cả chuỗi nến [(time, open, high, low, close, volume)], chỉ nhìn nến ≤ nến bứt phá nên dùng được ở mọi
    nến sau đó. atrs: ATR từng nến (wyckoff.atr). -> [{way: 1 cầu | −1 cung, prox, dist, i: nến đầu của nền, out: nến bứt phá, kind}]."""
    out, seen = [], set()
    for k in range(1, len(candles)):
        for way in (1, -1):
            if not pa._displaced(candles, atrs, k, way):
                continue
            avg = _avg([c[5] for c in candles[max(0, k - VOL_N):k]])
            if avg and candles[k][5] < OUT_VOL * avg:
                continue
            # Cú bứt phá có thể gồm vài nến cùng chiều (price_action cho phép 3 nến cộng lại): nền nằm trước nến đầu của cú đó.
            start = k
            while start - 1 > 0 and (candles[start - 1][4] - candles[start - 1][1]) * way > 0 and not _small(candles[start - 1]) \
                    and k - start < 2:
                start -= 1
            base = []
            j = start - 1
            while j >= 0 and len(base) < BASE_MAX and _small(candles[j]):
                base.append(j)
                j -= 1
            if not base:
                continue
            first, last = base[-1], base[0]
            if (first, way) in seen:
                continue
            seen.add((first, way))
            bodies = [(min(candles[x][1], candles[x][4]), max(candles[x][1], candles[x][4])) for x in base]
            if way > 0:
                prox, dist = max(b[1] for b in bodies), min(candles[x][3] for x in base)
            else:
                prox, dist = min(b[0] for b in bodies), max(candles[x][2] for x in base)
            before = candles[max(0, first - 3)][4] if first > 0 else candles[first][1]
            leg_in = "R" if candles[first][1] >= before else "D"  # trước nền là nhịp tăng (rally) hay giảm (drop)
            kind = f"{leg_in}B{'R' if way > 0 else 'D'}"
            out.append({"way": way, "prox": prox, "dist": dist, "i": first, "end": last, "out": k, "kind": kind})
    return out


def _small(c):
    _t, o, h, l, cl, _v = c
    return h > l and abs(cl - o) <= BASE_BODY * (h - l)


def first_touch(zone, bars, start, end=None):
    """Nến đầu tiên từ `start` tới `end` (gồm cả end; mặc định hết chuỗi) mà giá chạm mép gần của vùng (bars: [(high, low)]), None nếu
    chưa."""
    for k in range(start, len(bars) if end is None else min(len(bars), end + 1)):
        h, l = bars[k]
        if (l <= zone["prox"]) if zone["way"] > 0 else (h >= zone["prox"]):
            return k
    return None


def week_zones(rows):
    """Vùng cung cầu khung tuần từ nến ngày rows [(time, open, high, low, close, volume)]; tuần bắt đầu thứ Hai (như học máy Kaizen).
    Chỉ dùng được khi tuần bứt phá đã đóng. -> như base_zones nhưng i là nến ngày đầu của nền, thêm from: nến ngày đầu tiên được dùng
    (đầu tuần sau tuần bứt phá), touch: nến ngày đầu tiên chạm mép gần từ đó, week: True."""
    weeks, first_day = [], []
    for k, (t, o, h, l, c, v) in enumerate(rows):
        key = math.floor((t / 86400 + 3) / 7)
        if weeks and weeks[-1][0] == key:
            w = weeks[-1]
            w[3], w[4], w[5], w[6] = max(w[3], h), min(w[4], l), c, w[6] + v
        else:
            weeks.append([key, t, o, h, l, c, v])
            first_day.append(k)
    wrows = [tuple(w[1:]) for w in weeks]
    bars = [(r[2], r[3]) for r in rows]
    out = []
    for z in base_zones(wrows, wyckoff_atr(wrows)):
        if z["out"] + 1 >= len(weeks):
            continue  # tuần bứt phá là tuần cuối: có thể chưa đóng
        start = first_day[z["out"] + 1]
        z.update({"i": first_day[z["i"]], "from": start, "touch": first_touch(z, bars, start), "week": True})
        out.append(z)
    return out


def merge(zones):
    """Gộp các vùng cùng loại (cung hoặc cầu) chồng lên nhau: mép gần là mép gần giá hơn, mép xa là mép xa hơn, khung tuần nếu có một
    vùng tuần, tên nối lại. zones: [{way, prox, dist, i, kind, week}] -> cùng dạng."""
    out = []
    for z in sorted(zones, key=lambda z: (z["way"], -z["prox"] * z["way"])):
        lo, hi = sorted((z["prox"], z["dist"]))
        for m in out:
            mlo, mhi = sorted((m["prox"], m["dist"]))
            if m["way"] == z["way"] and lo <= mhi and hi >= mlo:
                if z["way"] > 0:
                    m["prox"], m["dist"] = max(m["prox"], z["prox"]), min(m["dist"], z["dist"])
                else:
                    m["prox"], m["dist"] = min(m["prox"], z["prox"]), max(m["dist"], z["dist"])
                m["week"] = m["week"] or z["week"]
                m["i"] = min(m["i"], z["i"])
                if z["kind"] not in m["kind"].split(" + "):
                    m["kind"] += " + " + z["kind"]
                break
        else:
            out.append(dict(z))
    return out


def project(trend, zones, pace, horizon):
    """Đường giá `horizon` nến theo cung cầu (xem docstring đầu file). Mọi giá tính bằng ATR quanh giá hiện tại (giá hiện tại là 0).

    trend: 1 | −1 | 0 (lần phá cấu trúc gần nhất của SMC); zones: [{way, prox, dist, week, kind}] (prox, dist theo ATR quanh giá);
    pace: {push, pull: tốc độ nhịp đẩy, nhịp hồi (ATR/nến), size: quãng nhịp đẩy, back: quãng nhịp hồi (ATR)} (leg_pace).
    -> {path: giá ở nến 1…horizon, legs: [{h0, h1, v0, v1, way, act, zone, through}]}; act của nhịp: "tới" (tới vùng ngược xu hướng,
    nhịp sau là phản ứng), "phản ứng" (giá lùi một lần ở vùng đó, lần sau vùng bị phá), "giữ" (tới vùng và vùng giữ, giá quay đầu), "tự do"
    (không còn vùng phía trước: đi một quãng nhịp đẩy), "hồi" (lùi sau nhịp tự do, hoặc nhịp ngược xu hướng hết vùng); zone: chỉ số vùng ở
    cuối nhịp hoặc None; through: chỉ số các vùng nhịp này phá qua.
    """
    supply = [k for k, z in enumerate(zones) if z["way"] < 0]
    demand = [k for k, z in enumerate(zones) if z["way"] > 0]
    reacted, broken = set(), set()

    def at_zone(p, ks):
        """Vùng giá đang ở (giữa hai mép, hoặc cách mép gần ≤ TOUCH)."""
        for k in ks:
            z = zones[k]
            lo, hi = sorted((z["prox"], z["dist"]))
            if lo - TOUCH <= p <= hi + TOUCH and k not in broken:
                return k
        return None

    def ahead(p, way):
        """Vùng gần nhất phía trước theo chiều way (chiều lên: vùng cung có mép gần trên giá), bỏ vùng đã phá."""
        ks = [k for k in (supply if way > 0 else demand) if k not in broken and (zones[k]["prox"] - p) * way > TOUCH]
        return min(ks, key=lambda k: abs(zones[k]["prox"] - p)) if ks else None

    def opposite(p, way):
        """Vùng gần nhất phía sau (chiều lên: vùng cầu dưới giá), cho nhịp phản ứng."""
        ks = [k for k in (demand if way > 0 else supply) if k not in broken and (p - zones[k]["prox"]) * way > TOUCH]
        return max(ks, key=lambda k: zones[k]["prox"] * way) if ks else None

    def counter(k):
        """Vùng ngược xu hướng khung ngày (xu hướng tăng: vùng cung): phản ứng một lần rồi bị phá."""
        return trend != 0 and zones[k]["way"] == -trend and not zones[k]["week"]

    # Nhịp đầu: theo vị trí giá trong khoảng cầu – cung, ở giữa thì theo xu hướng.
    p = 0.0
    s_at, d_at = at_zone(p, supply), at_zone(p, demand)
    s_next, d_next = ahead(p, 1), ahead(p, -1)
    first_zone = None  # vùng đang ở hoặc đang sát: nhịp đầu là phản ứng ở vùng này
    if s_at is not None:
        way, first_zone = -1, s_at
    elif d_at is not None:
        way, first_zone = 1, d_at
    elif s_next is not None and d_next is not None:
        up, down = zones[s_next]["prox"], zones[d_next]["prox"]
        spot = -down / (up - down)
        if spot >= 1 - EDGE:
            way, first_zone = -1, s_next
        elif spot <= EDGE:
            way, first_zone = 1, d_next
        else:
            way = trend or (1 if up < -down else -1)
    elif s_next is not None or d_next is not None:
        way = trend or (1 if s_next is not None else -1)
    else:
        way = trend
    if first_zone is not None and counter(first_zone):
        reacted.add(first_zone)
    if not way:
        return {"path": [0.0] * horizon, "legs": []}

    marks, legs, h, leg_len, through = [(0.0, 0.0)], [], 0.0, None, []

    def go(to, act, zone, way):
        nonlocal p, h, through
        speed = pace["push"] if way == trend else pace["pull"]
        h1 = h + max(1.0, abs(to - p) / speed)
        legs.append({"h0": h, "h1": h1, "v0": p, "v1": to, "way": way, "act": act, "zone": zone, "through": through})
        marks.append((h1, to))
        p, h, through = to, h1, []

    while h < horizon and len(legs) < MAX_LEGS:
        k = ahead(p, way)
        if k is None:  # không còn vùng phía trước
            if way != trend:  # nhịp ngược xu hướng (hoặc không có xu hướng) mà hết vùng: lùi nửa nhịp vừa đi
                go(p + way * min(pace["back"], (leg_len or 2 * pace["back"]) / 2), "hồi", None, way)
                if not trend:
                    break  # không có xu hướng: đứng
                way = trend
                continue
            go(p + way * pace["size"], "tự do", None, way)
            leg_len = pace["size"]
            go(p - way * min(pace["back"], pace["size"] / 2), "hồi", None, -way)
            continue
        start = p
        if k in reacted:  # đã phản ứng một lần ở vùng ngược xu hướng này: nhịp tới đi xuyên qua, không dừng ở mép vùng
            broken.add(k)
            through.append(k)
            continue
        go(zones[k]["prox"], "tới", k, way)
        leg_len = abs(p - start)
        if counter(k):  # vùng ngược xu hướng: phản ứng một lần (về vùng cầu gần nhất nếu không quá nhịp vừa đi, không thì nửa nhịp)
            reacted.add(k)
            back = opposite(p, way)
            if back is not None and abs(p - zones[back]["prox"]) <= leg_len:
                go(zones[back]["prox"], "phản ứng", back, -way)
            else:
                go(p - way * min(pace["back"], leg_len / 2), "phản ứng", None, -way)
            continue
        legs[-1]["act"] = "giữ"  # vùng thuận xu hướng, vùng tuần ngược xu hướng, hoặc không có xu hướng: vùng giữ, giá quay đầu
        way = -way
    path = []
    for step in range(1, horizon + 1):
        for (h1, v1), (h2, v2) in zip(marks, marks[1:]):
            if step <= h2:
                t = (step - h1) / (h2 - h1)
                path.append(v1 + (v2 - v1) * t * t * (3 - 2 * t))
                break
        else:
            path.append(marks[-1][1])
    return {"path": path, "legs": [x for x in legs if x["h0"] < horizon]}
