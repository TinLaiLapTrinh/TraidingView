"""Ichimoku Trịnh Phát theo tài liệu đào tạo của ITP Club (10/2025, người dùng gửi 26/12/2026): 5 chiến lược mua, cổng
"Chikou thoáng", điểm cắt lỗ / chốt lời của từng chiến lược. Hàm thuần trên nến ngày, không gọi mạng, không đọc database.

Nến: (time, open, high, low, close, volume) cũ tới mới, giá theo đồng. Mọi khoảng cách đo bằng ATR14 ở nến đang xét.

Thuật ngữ của tài liệu:
- 2 kiếm = Tenkan (9) và Kijun (17). Ao sen = vùng giữa hai kiếm. Song kiếm hợp bích: 2 kiếm chập vào nhau rồi cùng hướng lên
  thì tăng mạnh, cùng hướng xuống thì giảm mạnh. Dao găm chập vào (với nhau, với kiếm) là hỗ trợ / kháng cự cực mạnh.
- Mây = vùng giữa Span A = (Tenkan + Kijun) / 2 và Span B = MID(26), cả hai tịnh tiến 26 nến tới trước.
- Chikou = giá đóng cửa tịnh tiến lùi 26 nến ("chìa khóa vạn năng"): Chikou ở nến t là giá đóng cửa của t, đặt ở vị trí t − 26.
- Dao găm 65, 129 = MID(65), MID(129). Dao găm phẳng và dài, mây / ao sen dày là hỗ trợ - kháng cự mạnh; Chikou dễ xuyên chỗ
  mây / ao sen mỏng (tài liệu ghi 90%).
- 5 bước: xu hướng (ao sen so với mây, càng xa càng mạnh), trạng thái (2 kiếm: gần nhau là cường độ mạnh, xa nhau là yếu),
  khả năng (Chikou so với mây, ao sen, dao găm), hỗ trợ - kháng cự (dao găm, Kijun, mây / ao sen dày), hành động.

5 chiến lược mua (tài liệu trang 69 – 101), đọc thành điều kiện theo người dùng chốt 26/12/2026:
1. Mua tại dao găm: chỉ khi giá RƠI MẠNH (biên rơi lớn) về chạm dao găm phẳng; rơi ít thì không mua. Dao găm là hỗ trợ: chạm là
   điểm mua (confirm_dagger "none"; có sẵn kiểu chờ xác nhận đáy bằng chỉ báo của các nhóm, xem REVERSALS). Cắt lỗ dưới dao găm
   stop_pct %, bán ở dao găm kháng cự.
2. Song kiếm hợp bích: 2 kiếm chập vào nhau; mua khi giá đóng cửa phá đỉnh gần nhất (đỉnh xoay như Price Action), lúc đó Tenkan
   và / hoặc Kijun tự hướng lên theo công thức. Cắt lỗ ở đáy nền (từ đỉnh tới phiên phá), chốt lời ở dao găm hoặc khi giá cắt
   xuống Kijun.
3. Vượt mây: Chikou vượt lên trên ao sen và mây. Cắt lỗ khi Chikou chui lại vào mây.
4. Breakout: tích lũy (2 kiếm chập suốt nền, nền ≥ base_min phiên) rồi phá đỉnh như chiến lược 2, Chikou ở trên mây và ao sen.
   Mạnh khi dao găm 65 sát Kijun và không đi xuống. Cắt lỗ ở đáy nền, chốt lãi khi giá cắt xuống Kijun.
5. Cường độ yếu: 2 kiếm xa nhau phía giảm (giá rơi nhanh); chạm hỗ trợ mạnh (dao găm phẳng, mây dày), chờ xác nhận đáy bằng
   chỉ báo. Cắt lỗ dưới hỗ trợ.
Chiến lược 2, 3, 4 thêm bước 4 của tài liệu (giá – dao găm: "kháng cự dao găm"): chỉ mua khi giá đã trên cả hai dao găm (ROOFED).
Tài liệu không ghi con số cho "chập", "xa", "phẳng", "dày", "rơi mạnh": ngưỡng ở DEFAULTS, người dùng chọn sau khi đo.
"""

from . import indicators as ind
from .price_action import SWING_N, pivots

TENKAN, KIJUN, SENKOU, SHIFT = 9, 17, 26, 26  # bộ số 9 – 17 – 26 – 26 – 65 – 129 của tài liệu (trang 8, 9)
DAGGERS = (65, 129)
ATR_N = 14
MIN_BARS = max(DAGGERS) + SHIFT  # dao găm 129 ở vị trí Chikou cần đủ chừng này nến
# Mục tiêu (target_of), cùng định nghĩa hỗ trợ cứng của trade_levels: tìm trong 52 tuần, đỉnh / đáy xoay cách nhau ≤ 0,5 ATR gom
# thành một vùng, vùng chạm ≥ 2 lần là cản cứng.
HARD_BARS, HARD_ZONE, HARD_MIN = 250, 0.5, 2

DEFAULTS = {
    "near": 0.0,  # 2 kiếm chập vào nhau: |Tenkan − Kijun| ≤ near × ATR; người dùng chọn 0 = trùng hẳn (26/12/2026)
    "far": 2.0,  # 2 kiếm xa nhau (cường độ yếu): Kijun − Tenkan ≥ far × ATR
    "flat": 5,  # dao găm phẳng: giữ nguyên giá ≥ flat phiên liền (người dùng: "khoảng 5 phiên trở đi")
    "thick": 1.0,  # mây / ao sen dày: bề dày ≥ thick × ATR (như "mây mỏng < 1 ATR" của Ichimoku dự phóng)
    "touch": 0.25,  # chạm mốc: giá thấp cách mốc ≤ touch × ATR (như trade_levels.TOUCH_ATR)
    "stop_pct": 4.0,  # cắt lỗ dưới mốc hỗ trợ (dao găm, mây dày) chừng này % (người dùng chốt 26/12/2026: "khoảng 4%")
    "reach": 1.0,  # Chikou thoáng: không có mây / ao sen dày, dao găm phẳng trong khoảng reach × ATR phía trên Chikou
    "ahead": 5,  # ... ở vị trí Chikou và `ahead` vị trí kế tiếp nó sẽ đi qua (định thời gian Chikou, trang 62)
    "within": 3,  # Chikou vượt mây trong `within` phiên gần nhất
    # Rơi mạnh: đỉnh cao nhất drop_bars phiên trước phiên chạm − dao găm ≥ drop × ATR (5 ATR ~ 18% với ATR trung vị 3,5% giá);
    # rơi càng sâu càng uy tín. Đo 2 năm (26/12/2026, cắt lỗ 4%): ≥ 3 ATR TB −1,42%/lệnh, ≥ 5 ATR −0,32%, ≥ 8 ATR −0,23% (16 lệnh).
    "drop": 5.0,
    "drop_bars": 20,
    "wait": 10,  # chờ xác nhận đáy tối đa chừng này phiên sau phiên chạm; giá đóng cửa thủng cắt lỗ thì bỏ
    # Xác nhận đáy: "any" một tín hiệu đảo chiều, "two" hai tín hiệu khác nhau, "group6" Nhóm 6 bật, "none" mua ngay phiên chạm.
    # Người dùng chốt 26/12/2026: dao găm là hỗ trợ, chạm là điểm mua (none); Cường độ yếu chờ xác nhận (any).
    "confirm_dagger": "none",
    "confirm_weak": "any",
    "base_min": 5,  # nền tích lũy của Breakout dài ít nhất chừng này phiên
    # Bước 4 (kháng cự dao găm, tài liệu trang 112): song kiếm, vượt mây, breakout chỉ mua khi KHÔNG còn dao găm nào phía trên
    # giá đóng cửa. Đo 26/12/2026, 1.538 mã 2017–2026, sau phí 0,35%: vượt mây + song kiếm + breakout không có dao găm phía trên
    # 10.148 lệnh TB +3,28%/lệnh, có dao găm phía trên 3.866 lệnh TB −0,82%; 8/10 năm như vậy, các năm còn lại cả hai cùng lỗ.
    # Không chốt ở dao găm mà giữ tới 120 phiên thì nhóm có dao găm phía trên vẫn kém (đã cắt ±30%: −1,75% so với +0,40%).
    "roof": True,
}

STRATEGIES = (("dagger", "Mua tại dao găm"), ("swords", "Song kiếm hợp bích"), ("cloud", "Vượt mây"),
              ("breakout", "Breakout"), ("weak", "Cường độ yếu"))
NAMES = dict(STRATEGIES)
PRIMARY = ("breakout", "swords", "cloud", "dagger", "weak")  # mã đạt nhiều chiến lược: cắt lỗ / chốt lời theo chiến lược đứng trước
ROOFED = ("swords", "cloud", "breakout")  # chiến lược theo đà: bỏ khi còn dao găm phía trên giá (DEFAULTS["roof"])

# Xác nhận đáy: tín hiệu đảo chiều lên của các chỉ báo trong nhóm của biểu đồ (groups.js), mỗi chỉ báo dùng đúng chức năng của nó.
# Tham số như nhóm: RSI, MFI, MACD, BB20 (Nhóm 1, 5); DMI, Aroon (Nhóm 2); SuperTrend (12, 2), RVGI 10, Vortex 12 (Nhóm 6).
REVERSALS = (("rsi", "RSI vượt lên 30"), ("mfi", "MFI vượt lên 20"), ("macd", "MACD cắt lên Signal"),
             ("bb", "giá trở lại trong dải BB dưới"), ("dmi", "DI+ cắt lên DI−"), ("aroon", "Aroon Up cắt lên Down"),
             ("supertrend", "SuperTrend đảo chiều tăng"), ("rvgi", "RVGI cắt lên Signal"), ("vortex", "VI+ cắt lên VI−"))
REVERSAL_NAMES = dict(REVERSALS)
GROUP6_MIN = 3  # Nhóm 6 bật: SuperTrend tăng, RVGI trên Signal, VI+ trên VI−, giá trên dải giữa BB22 — đạt ít nhất 3/4 (như bộ lọc mẫu)


def flat_len(values, i):
    """Số phiên liền (tính cả i, lùi về trước) mà giá trị giữ nguyên. Dao găm là (cao nhất + thấp nhất) / 2 của cửa sổ nên khi
    đỉnh, đáy trong cửa sổ không đổi thì giá trị bằng nhau tuyệt đối (cùng một phép tính)."""
    v = values[i]
    if v is None:
        return 0
    k = i
    while k > 0 and values[k - 1] == v:
        k -= 1
    return i - k + 1


def _up(a, b, j):
    """a cắt lên b ở phiên j."""
    return None not in (a[j], b[j], a[j - 1], b[j - 1]) and a[j - 1] <= b[j - 1] and a[j] > b[j]


class Frame:
    """Các đường Ichimoku Trịnh Phát của một mã, tính một lần, xét được ở nến bất kỳ (backtest dùng lại)."""

    def __init__(self, candles):
        self.t = [c[0] for c in candles]
        self.o = [c[1] for c in candles]
        self.h = [c[2] for c in candles]
        self.l = [c[3] for c in candles]
        self.c = [c[4] for c in candles]
        self.v = [c[5] for c in candles]
        self.n = len(candles)
        self.tk, self.kj, self.sa, self.sb = ind.ichimoku(self.h, self.l, TENKAN, KIJUN, SENKOU, SHIFT)
        self.dg = {n: ind.midpoint(self.h, self.l, n) for n in DAGGERS}
        self.atr = ind.atr(self.h, self.l, self.c, ATR_N)
        # Đỉnh xoay chỉ dùng từ nến thứ SWING_N sau nó (như price_action.structure): last_high[i] = đỉnh gần nhất đã biết ở nến i
        self.last_high = [None] * self.n
        known = {}
        self.piv = pivots(candles)  # cho target_of: chỉ dùng đỉnh đáy có i + SWING_N ≤ nến đang xét
        for p in self.piv:
            if p["kind"] == "H" and p["i"] + SWING_N < self.n:
                known[p["i"] + SWING_N] = p
        cur = None
        for i in range(self.n):
            cur = known.get(i, cur)
            self.last_high[i] = cur
        self._rev = None

    def ready(self, i):
        return i >= MIN_BARS and bool(self.atr[i]) and self.dg[DAGGERS[-1]][i - SHIFT] is not None

    def cloud(self, j):
        """(đáy, đỉnh) của mây vẽ ở nến j, None nếu chưa đủ nến."""
        a, b = self.sa[j], self.sb[j]
        return None if a is None or b is None else (min(a, b), max(a, b))

    def pond(self, j):
        """(đáy, đỉnh) của ao sen ở nến j."""
        a, b = self.tk[j], self.kj[j]
        return None if a is None or b is None else (min(a, b), max(a, b))

    def chikou_top(self, j):
        """Đỉnh cao nhất của mây và ao sen ở vị trí j: Chikou phải vượt mức này mới là "vượt mây"."""
        c, p = self.cloud(j), self.pond(j)
        return None if c is None or p is None else max(c[1], p[1])

    def merged(self, j, p):
        return self.tk[j] is not None and self.kj[j] is not None and abs(self.tk[j] - self.kj[j]) <= p["near"] * self.atr[j] + 1e-9

    # ----- Xác nhận đáy -----
    def _reversal_series(self):
        if self._rev is None:
            h, l, c, o, v = self.h, self.l, self.c, self.o, self.v
            rsi, mfi = ind.rsi(c, 14), ind.mfi(h, l, c, v, 14)
            m, sig, _ = ind.macd(c)
            _, _, bb_low = ind.bollinger(c, 20, 2.0)
            dip, dim, _, _ = ind.dmi(h, l, c, 14)
            aup, adown = ind.aroon(h, l, 14)
            _, st = ind.supertrend(h, l, c, 12, 2.0)
            rv, rs = ind.rvgi(o, h, l, c, 10)
            vp, vm = ind.vortex(h, l, c, 12)
            mid22 = ind.bollinger(c, 22, 2.0)[0]
            self._rev = {"rsi": rsi, "mfi": mfi, "macd": (m, sig), "bb_low": bb_low, "dmi": (dip, dim), "aroon": (aup, adown),
                         "st": st, "rvgi": (rv, rs), "vortex": (vp, vm), "mid22": mid22}
        return self._rev

    def reversals(self, j):
        """Các tín hiệu đảo chiều lên xảy ra ở phiên j (khóa của REVERSALS)."""
        r, c = self._reversal_series(), self.c
        out = []
        if None not in (r["rsi"][j - 1], r["rsi"][j]) and r["rsi"][j - 1] < 30 <= r["rsi"][j]:
            out.append("rsi")
        if None not in (r["mfi"][j - 1], r["mfi"][j]) and r["mfi"][j - 1] < 20 <= r["mfi"][j]:
            out.append("mfi")
        if _up(*r["macd"], j):
            out.append("macd")
        if None not in (r["bb_low"][j - 1], r["bb_low"][j]) and c[j - 1] < r["bb_low"][j - 1] and c[j] >= r["bb_low"][j]:
            out.append("bb")
        if _up(*r["dmi"], j):
            out.append("dmi")
        if _up(*r["aroon"], j):
            out.append("aroon")
        if r["st"][j - 1] == -1 and r["st"][j] == 1:
            out.append("supertrend")
        if _up(*r["rvgi"], j):
            out.append("rvgi")
        if _up(*r["vortex"], j):
            out.append("vortex")
        return out

    def group6(self, j):
        """Số điều kiện của Nhóm 6 đạt ở phiên j (0 – 4)."""
        r = self._reversal_series()
        rv, rs = r["rvgi"]
        vp, vm = r["vortex"]
        return sum((r["st"][j] == 1, None not in (rv[j], rs[j]) and rv[j] > rs[j], None not in (vp[j], vm[j]) and vp[j] > vm[j],
                    r["mid22"][j] is not None and self.c[j] > r["mid22"][j]))


def chikou_clear(f, i, p):
    """Cổng "Chikou thoáng" (người dùng chọn bắt buộc 26/12/2026): ở vị trí Chikou (i − 26) và `ahead` vị trí kế tiếp, trong
    khoảng reach × ATR phía trên Chikou không có mây dày, ao sen dày, dao găm phẳng. Chikou nằm trong mây / ao sen dày cũng là bị
    chặn. Trả (ok, vật cản) với vật cản = {kind, low, high, pos} hoặc None."""
    a, chik = f.atr[i], f.c[i]
    roof = chik + p["reach"] * a
    pos0 = i - SHIFT
    for j in range(pos0, min(i, pos0 + p["ahead"]) + 1):
        for kind, band in (("mây", f.cloud(j)), ("ao sen", f.pond(j))):
            if band and band[1] - band[0] >= p["thick"] * a and band[1] > chik and band[0] <= roof:
                return False, {"kind": f"{kind} dày", "low": band[0], "high": band[1], "pos": j - pos0}
        for n in DAGGERS:
            v = f.dg[n][j]
            if v is not None and chik < v <= roof and flat_len(f.dg[n], j) >= p["flat"]:
                return False, {"kind": f"dao găm {n} phẳng", "low": v, "high": v, "pos": j - pos0}
    return True, None


def trend(f, i, p):
    """Bước 1 và 2: xu hướng (ao sen so với mây ở nến i), trạng thái và cường độ (2 kiếm). Dùng cho ghi chú."""
    a, cl, pd = f.atr[i], f.cloud(i), f.pond(i)
    if not cl or not pd:
        return None
    if pd[0] > cl[1]:
        way, gap = "tăng", pd[0] - cl[1]
    elif pd[1] < cl[0]:
        way, gap = "giảm", cl[0] - pd[1]
    else:
        way, gap = "không rõ", 0.0
    diff = f.tk[i] - f.kj[i]
    state = "tích lũy" if f.merged(i, p) else ("tăng" if diff > 0 else "giảm")
    power = "mạnh" if f.merged(i, p) else ("yếu" if abs(diff) >= p["far"] * a else "vừa")
    return {"trend": way, "trend_gap": gap / a, "state": state, "power": power, "swords_gap": diff / a}


def _dagger_above(f, i, price):
    """(giá, tên) dao găm gần nhất phía trên `price` ở nến i: điểm bán của tài liệu ("bán ở dao găm kháng cự")."""
    up = [(f.dg[n][i], f"dao găm {n}") for n in DAGGERS if f.dg[n][i] is not None and f.dg[n][i] > price]
    return min(up) if up else (None, None)


def target_of(f, i, price):
    """Mục tiêu của điểm mua ở nến i, luôn đặt (người dùng chốt 26/12/2026: đỉnh gần nhất hoặc cản cứng, ưu tiên cản cứng, theo
    quy tắc Price Action / SMC). Lấy mốc GẦN NHẤT của bậc đầu tiên có mốc, vì Price Action không nới mục tiêu cho đủ lời:
    1. Cản cứng phía trên giá: vùng ≥ HARD_MIN đỉnh / đáy xoay (đã biết ở nến i, trong HARD_BARS phiên) gom trong HARD_ZONE ATR,
       như hỗ trợ cứng của trade_levels (đáy cũ bị thủng thành cản); lấy mép dưới vùng để bán trước cản. Dao găm phía trên cũng là
       cản cứng (tài liệu: "bán ở dao găm kháng cự").
    2. Đỉnh gần nhất phía trên: đỉnh xoay, hoặc đỉnh 52 tuần chưa thành đỉnh xoay (vùng thanh khoản mua của Price Action, SMC).
    3. Giá đã trên mọi đỉnh 52 tuần: nhịp đo = đỉnh vừa vượt + chiều cao nền (đỉnh đó − đáy thấp nhất từ đó tới nay); nếu giá đã
       đi quá mức đó thì tính chiều cao nền từ giá vào.
    Trả (giá, nguồn) hoặc (None, None) khi không có cả đỉnh xoay nào."""
    a, lo = f.atr[i], max(0, i - HARD_BARS + 1)
    known = [p for p in f.piv if lo <= p["i"] and p["i"] + SWING_N <= i]
    zones, group = [], []
    for v in sorted(p["price"] for p in known) + [None]:
        if v is not None and (not group or v - group[0] <= HARD_ZONE * a):
            group.append(v)
            continue
        if len(group) >= HARD_MIN and group[0] > price:
            zones.append((group[0], f"cản cứng ({len(group)} lần chạm)"))
        group = [v] if v is not None else []
    zones += [(v, src) for v, src in [_dagger_above(f, i, price)] if v is not None]
    if zones:
        return min(zones)
    highs = [(p["price"], "đỉnh gần nhất") for p in known if p["kind"] == "H" and p["price"] > price]
    top = max(f.h[lo:i]) if i > lo else None  # nến i đang ở cực trị thì chưa thành mức chờ (như price_action.levels)
    if top is not None and top > price:
        highs.append((top, "đỉnh 52 tuần"))
    if highs:
        return min(highs)
    pk = f.last_high[i]
    if pk is None:
        return None, None
    height = pk["price"] - min(f.l[pk["i"]:i + 1])
    move = pk["price"] + height
    return (move if move > price else price + height), "nhịp đo (chiều cao nền)"


def _confirm(f, k, i, stop, mode):
    """Phiên i có phải phiên xác nhận đáy ĐẦU TIÊN sau phiên chạm k không (giá chưa đóng cửa thủng cắt lỗ từ k tới i).
    Trả danh sách tín hiệu đã có (để ghi chú) hoặc None."""
    if any(f.c[j] < stop for j in range(k, i + 1)):
        return None
    if mode == "none":
        return [] if i == k else None
    if mode == "group6":
        ok = [f.group6(j) >= GROUP6_MIN for j in range(k, i + 1)]
        return ["group6"] if ok[-1] and not any(ok[:-1]) else None
    seen, first = [], None
    for j in range(k, i + 1):
        for s in f.reversals(j):
            if s not in seen:
                seen.append(s)
        if first is None and len(seen) >= (2 if mode == "two" else 1):
            first = j
    return seen if first == i else None


def _support_buy(f, i, p, sid, setup):
    """Khung chung của chiến lược 1 và 5: tìm phiên chạm k trong `wait` phiên gần nhất (setup(k) trả mốc hỗ trợ hoặc None),
    phiên i là phiên xác nhận đáy đầu tiên. Lấy phiên chạm gần nhất."""
    for k in range(i, max(MIN_BARS, i - p["wait"]) - 1, -1):
        s = setup(k)
        if not s:
            continue
        stop = s["support"] * (1 - p["stop_pct"] / 100)
        got = _confirm(f, k, i, stop, p[f"confirm_{sid}"])
        if got is not None:
            return {"id": sid, **s, "stop": stop, "touch_ago": i - k, "confirm": got}
    return None


def dagger_buy(f, i, p):
    """Chiến lược 1: phiên chạm k — giá thấp chạm dao găm phẳng (cách ≤ touch ATR), đóng cửa không thủng (≥ dao găm − touch ATR),
    đỉnh cao nhất drop_bars phiên trước k cách dao găm ≥ drop ATR (rơi mạnh). Phiên i: phiên mua (confirm_dagger)."""
    def setup(k):
        a = f.atr[k]
        if not a:  # mã đứng giá (ATR 0): không đo được biên rơi
            return None
        best = None
        for n in DAGGERS:
            v = f.dg[n][k]
            if v is None or flat_len(f.dg[n], k) < p["flat"]:
                continue
            top = max(f.h[k - p["drop_bars"]:k])
            if f.l[k] <= v + p["touch"] * a and f.c[k] >= v - p["touch"] * a and top - v >= p["drop"] * a:
                if best is None or v > best["support"]:
                    best = {"support": v, "support_src": f"dao găm {n} phẳng", "drop": (top - v) / a}
        return best
    return _support_buy(f, i, p, "dagger", setup)


def weak_buy(f, i, p):
    """Chiến lược 5: phiên chạm k — 2 kiếm xa nhau phía giảm (Kijun − Tenkan ≥ far ATR), giá thấp chạm hỗ trợ mạnh (dao găm phẳng
    hoặc đỉnh mây dày), đóng cửa không thủng. Phiên i: xác nhận đáy đầu tiên."""
    def setup(k):
        a = f.atr[k]
        if not a or f.tk[k] is None or f.kj[k] - f.tk[k] < p["far"] * a:
            return None
        sup = [(f.dg[n][k], f"dao găm {n} phẳng") for n in DAGGERS
               if f.dg[n][k] is not None and flat_len(f.dg[n], k) >= p["flat"]]
        cl = f.cloud(k)
        if cl and cl[1] - cl[0] >= p["thick"] * a:
            sup.append((cl[1], "mây dày"))
        hits = [(v, src) for v, src in sup if f.l[k] <= v + p["touch"] * a and f.c[k] >= v - p["touch"] * a]
        if not hits:
            return None
        v, src = max(hits)
        return {"support": v, "support_src": src, "swords_gap": (f.kj[k] - f.tk[k]) / a}
    return _support_buy(f, i, p, "weak", setup)


def swords_buy(f, i, p):
    """Chiến lược 2: 2 kiếm chập ở phiên trước; phiên i đóng cửa phá đỉnh gần nhất (lần đầu đóng cửa trên đỉnh đó), Tenkan
    và / hoặc Kijun hướng lên, không kiếm nào đi xuống. Nền = từ đỉnh tới phiên trước i; cắt lỗ ở đáy nền."""
    pk = f.last_high[i]
    if pk is None or not f.merged(i - 1, p) or None in (f.tk[i], f.kj[i]):
        return None
    level, k = pk["price"], pk["i"]
    if not (f.c[i] > level and all(x <= level for x in f.c[k + 1:i])):
        return None
    dt, dk = f.tk[i] - f.tk[i - 1], f.kj[i] - f.kj[i - 1]
    if dt < 0 or dk < 0 or (dt == 0 and dk == 0):
        return None
    low = min(f.l[k:i])
    return {"id": "swords", "peak": level, "peak_ago": i - k, "base_low": low, "stop": low}


def cloud_buy(f, i, p):
    """Chiến lược 3: Chikou vừa vượt lên trên mây và ao sen (trong `within` phiên) và còn ở trên. Cắt lỗ khi Chikou chui lại vào
    mây: mức đó là đỉnh mây ở vị trí Chikou, đổi theo từng phiên (stop ở đây là mức của phiên i)."""
    now = f.chikou_top(i - SHIFT)
    if now is None or f.c[i] <= now:
        return None
    for k in range(p["within"]):
        t = i - k
        a1, a0 = f.chikou_top(t - SHIFT), f.chikou_top(t - 1 - SHIFT)
        if a1 is None or a0 is None:
            return None
        if f.c[t] > a1 and f.c[t - 1] <= a0:
            return {"id": "cloud", "ago": k, "stop": f.cloud(i - SHIFT)[1]}
    return None


def breakout_buy(f, i, p, swords):
    """Chiến lược 4: song kiếm hợp bích (phá đỉnh gần nhất) sau nền tích lũy: 2 kiếm chập suốt nền (từ đỉnh tới phiên trước i,
    ít nhất base_min phiên) và Chikou đang ở trên mây và ao sen. Mạnh khi dao găm 65 sát Kijun (≤ near ATR) và không đi xuống."""
    if not swords:
        return None
    start = i - swords["peak_ago"]
    if i - start < p["base_min"] or not all(f.merged(j, p) for j in range(start, i)):
        return None
    top = f.chikou_top(i - SHIFT)
    if top is None or f.c[i] <= top:
        return None
    dg = f.dg[DAGGERS[0]]
    strong = abs(dg[i] - f.kj[i]) <= p["near"] * f.atr[i] and dg[i] >= dg[i - 1]
    return {**swords, "id": "breakout", "strong": strong}


def evaluate(f, i=None, params=None):
    """Mọi chiến lược đạt ở nến i (mặc định nến cuối) kèm cổng Chikou thoáng. Trả None nếu chưa đủ nến, không thì
    {hits: {id: chi tiết}, clear, blocker, trend, target, target_src, roof} với target = mục tiêu của target_of (chỉ khi có
    chiến lược đạt); roof = {sids, src, price}: các chiến lược theo đà đã đạt nhưng bị bỏ vì dao găm gần nhất phía trên giá
    đóng cửa (bước 4), hoặc None."""
    p = {**DEFAULTS, **(params or {})}
    i = f.n - 1 if i is None else i
    if not f.ready(i):
        return None
    hits = {}
    for fn in (dagger_buy, swords_buy, cloud_buy, weak_buy):
        r = fn(f, i, p)
        if r:
            hits[r["id"]] = r
    b = breakout_buy(f, i, p, hits.get("swords"))
    if b:
        hits["breakout"] = b
    ok, blocker = chikou_clear(f, i, p)
    dagger, dagger_src = _dagger_above(f, i, f.c[i])
    roof = None
    if p["roof"] and dagger is not None:
        gone = [s for s in ROOFED if hits.pop(s, None)]
        if gone:
            roof = {"sids": gone, "src": dagger_src, "price": dagger}
    target, src = target_of(f, i, f.c[i]) if hits else (None, None)  # chỉ tính khi có điểm mua (backtest gọi mọi nến)
    return {"hits": hits, "clear": ok, "blocker": blocker, "trend": trend(f, i, p), "target": target, "target_src": src,
            "roof": roof}


def exit_check(f, j, entry, plan):
    """Lý do thoát ở nến j theo chiến lược chính của mục (tài liệu), hoặc None. plan: {id, stop, target}.
    - Mọi chiến lược trừ Vượt mây: đóng cửa dưới cắt lỗ.
    - Vượt mây: Chikou chui lại vào mây (giá đóng cửa dưới đỉnh mây ở vị trí Chikou).
    - Song kiếm, Breakout: giá đóng cửa cắt xuống Kijun.
    - Giá cao chạm mục tiêu (target_of): bán ở mục tiêu."""
    sid, close = plan["id"], f.c[j]
    if sid == "cloud":
        cl = f.cloud(j - SHIFT)
        if cl and close < cl[1]:
            return "Chikou chui mây", close
    elif plan.get("stop") is not None and close < plan["stop"]:
        return "thủng cắt lỗ", close
    if sid in ("swords", "breakout") and f.kj[j] is not None and close < f.kj[j]:
        return "giá cắt xuống Kijun", close
    if plan.get("target") and f.h[j] >= plan["target"]:
        return "đạt mục tiêu", plan["target"]
    return None


def primary(hits):
    """Chiến lược chính của một mã đạt nhiều chiến lược (thứ tự PRIMARY): cắt lỗ / chốt lời theo chiến lược này."""
    return next((s for s in PRIMARY if s in hits), None)


def target_at(candles, price):
    """target_of ở nến cuối cho một giá bất kỳ (mục đang theo dõi chưa có mục tiêu: tính theo giá vào). (None, None) nếu thiếu
    nến hoặc ATR."""
    f = Frame(candles)
    return target_of(f, f.n - 1, price) if f.n and f.atr[-1] else (None, None)


def snapshot(candles, params=None):
    """Số liệu ở nến cuối cho bộ lọc và trang Tín hiệu: evaluate kèm ATR, Kijun, đỉnh mây ở vị trí Chikou (giá đóng cửa dưới mức
    này là Chikou chui mây) và giá đóng cửa. None nếu chưa đủ nến."""
    f = Frame(candles)
    ev = evaluate(f, params=params)
    if ev is None:
        return None
    i = f.n - 1
    cl = f.cloud(i - SHIFT)
    return {**ev, "atr": f.atr[i], "kijun": f.kj[i], "chikou_cloud": cl[1] if cl else None, "close": f.c[i]}
