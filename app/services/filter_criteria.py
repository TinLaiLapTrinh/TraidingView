"""Danh mục tiêu chí của bộ lọc cổ phiếu: ba nhóm Kỹ thuật, Cơ bản, Dòng tiền, mỗi nhóm chia mục.

Mỗi tiêu chí là một hàm thuần nhận dữ liệu một mã (Series: nến ngày điều chỉnh, có thể kèm nến trong phiên), dòng cơ bản
(fundamentals) và tham số đã kiểm tra, trả (đạt, giá trị, lời giải thích):

    ok    True | False; None khi chưa đủ dữ liệu (tính là không đạt)
    value số để sắp xếp và hiển thị (đơn vị ghi ở `unit`), hoặc None
    text  một câu tiếng Việt ngắn, ví dụ "RSI 14 = 56,3"

Danh mục (CRITERIA, PRESETS) được gửi nguyên cho giao diện và về sau cho trợ lý AI qua /api/filter/catalog: id, mô tả, tham số
và khoảng hợp lệ đủ để dựng điều kiện mà không phải đọc code. Thêm tiêu chí: viết hàm với @criterion, công thức mới đặt ở
services/indicators.py (khớp bản JS nếu biểu đồ có chỉ báo đó), ghi công thức vào docs/cong-thuc-chi-bao-ky-thuat.md, thêm test
vào tests/test_filters.py. Engine chạy tiêu chí: services/filters.py.

Quy ước: giá theo đồng; % là phần trăm (5 = 5%); giá trị giao dịch (GTGD) = giá đóng cửa × khối lượng, hiển thị theo tỷ đồng.
"Trong N phiên" luôn tính cả phiên cuối (N = 1 là chỉ phiên cuối).
"""

from datetime import datetime, timezone
from statistics import median

from . import indicators as ind
from . import ichimoku_tp as itp, price_action, trade_levels as tl, wyckoff

BILLION = 1e9

GROUPS = [
    {"id": "technical", "name": "Kỹ thuật", "sections": [
        {"id": "price", "name": "Giá & biến động"},
        {"id": "ma", "name": "Đường trung bình"},
        {"id": "momentum", "name": "Động lượng"},
        {"id": "trend", "name": "Xu hướng"},
        {"id": "itp", "name": "Ichimoku Trịnh Phát"},
        {"id": "volatility", "name": "Biến động & dải băng"},
        {"id": "volume_profile", "name": "Hồ sơ khối lượng (VPVR)"},
        {"id": "mood", "name": "Tâm lý thị trường"},
        {"id": "relative", "name": "So với thị trường (VN-Index)"},
        {"id": "method", "name": "Phương pháp (Price Action, SMC, Fibonacci)"},
        {"id": "entry", "name": "Điểm mua (trang Tín hiệu)"},
    ]},
    {"id": "fundamental", "name": "Cơ bản", "sections": [
        {"id": "valuation", "name": "Định giá"},
        {"id": "size", "name": "Quy mô"},
        {"id": "efficiency", "name": "Hiệu quả"},
        {"id": "growth", "name": "Tăng trưởng"},
        {"id": "health", "name": "Sức khỏe tài chính"},
        {"id": "shares", "name": "Cổ phiếu & rủi ro"},
    ]},
    {"id": "flow", "name": "Dòng tiền", "sections": [
        {"id": "liquidity", "name": "Thanh khoản"},
        {"id": "volume", "name": "Khối lượng"},
        {"id": "flow_ind", "name": "Chỉ báo dòng tiền"},
        {"id": "foreign", "name": "Khối ngoại"},
    ]},
]

CRITERIA = {}


# ---------- Định dạng ----------
def vn(x, digits=0):
    """Số kiểu Việt Nam: 25400 -> "25.400", 56.34 (1 chữ số) -> "56,3"; None -> "—"."""
    if x is None:
        return "—"
    return f"{x:,.{digits}f}".replace(",", "\0").replace(".", ",").replace("\0", ".")


def pct(x, digits=1, signed=True):
    if x is None:
        return "—"
    return ("+" if signed and x > 0 else "") + vn(x, digits) + "%"


def ago(k):
    return "phiên cuối" if k == 0 else f"{k} phiên trước"


# ---------- Khai báo ----------
def P(key, label, type="int", default=None, min=None, max=None, step=None, options=None, optional=False, unit=None,
      advanced=False):
    """Một tham số. type: int | float | choice. optional: được để trống (không giới hạn phía đó). advanced: ngưỡng tùy chỉnh,
    trang Bộ lọc gói vào mục "Tùy chỉnh ngưỡng", câu mô tả bộ lọc bỏ qua khi còn giá trị mặc định."""
    spec = {"key": key, "label": label, "type": type, "default": default}
    for k, v in (("min", min), ("max", max), ("step", step), ("unit", unit)):
        if v is not None:
            spec[k] = v
    if options is not None:
        spec["options"] = [{"value": v, "label": lbl} for v, lbl in options]
    if optional:
        spec["optional"] = True
    if advanced:
        spec["advanced"] = True
    return spec


def criterion(id, group, section, label, desc, params=(), bars=lambda p: 30, unit=None, needs=None):
    """Đăng ký một tiêu chí. bars(p): số nến tối thiểu; needs: "fundamental" (đọc fundamentals), "live" (chỉ có trong phiên)."""
    def deco(fn):
        CRITERIA[id] = {"id": id, "group": group, "section": section, "label": label, "desc": desc,
                        "params": list(params), "bars": bars, "unit": unit, "needs": needs, "test": fn}
        return fn
    return deco


KINDS = [("SMA", "SMA"), ("EMA", "EMA"), ("WMA", "WMA"), ("RMA", "RMA")]  # như ma.js của biểu đồ


def _warm(kind):
    """EMA, RMA cần thêm nến để giá trị đầu (SMA) hết ảnh hưởng: bars = n × 3 như trước đây với EMA."""
    return 3 if kind in ("EMA", "RMA") else 1
DIRS = [("up", "lên"), ("down", "xuống")]
WITHIN = P("within", "Trong N phiên gần nhất", default=3, min=1, max=20)


def _within(default):
    return dict(WITHIN, default=default)


def _rng(v, lo, hi):
    return (lo is None or v >= lo) and (hi is None or v <= hi)


def _last(a, k=0):
    return a[-1 - k] if len(a) > k else None


# ---------- Dữ liệu một mã ----------
class Series:
    """Nến ngày của một mã (giá điều chỉnh, đồng), cũ tới mới, kèm bộ nhớ tạm các chỉ báo đã tính trong lần lọc này.

    live: nến cuối lấy từ giá trong phiên (VPS); partial: phiên chưa đóng cửa, khi đó khối lượng của nến cuối được ước tính
    cả phiên (`v_est`) theo phần thời gian đã giao dịch; foreign_net: giá trị mua − bán của khối ngoại hôm nay (đồng)."""

    __slots__ = ("symbol", "t", "o", "h", "l", "c", "v", "live", "partial", "fraction", "foreign_net", "fnet", "room", "_cache")

    def __init__(self, symbol, t, o, h, l, c, v, live=False, partial=False, fraction=1.0, foreign_net=None):
        self.symbol, self.t, self.o, self.h, self.l, self.c, self.v = symbol, t, o, h, l, c, v
        self.live, self.partial, self.fraction, self.foreign_net = live, partial, fraction, foreign_net
        # Khối ngoại theo phiên (bảng foreign_flows; filters.run gắn khi có điều kiện khối ngoại): fnet dài bằng t, giá trị mua −
        # bán (đồng) từng phiên, None là phiên chưa nạp; nến trong phiên lấy foreign_net của VPS. room: (total_room, current_room)
        # của phiên mới nhất đã nạp, hoặc None.
        self.fnet, self.room = None, None
        self._cache = {}

    def __len__(self):
        return len(self.c)

    def calc(self, key, fn):
        if key not in self._cache:
            self._cache[key] = fn()
        return self._cache[key]

    @property
    def v_est(self):
        """Khối lượng, nến cuối đang dở thì ước tính cả phiên (KL ÷ phần thời gian đã giao dịch)."""
        def build():
            vols = [float(x) for x in self.v]
            if self.partial and vols and self.fraction > 0:
                vols[-1] = vols[-1] / self.fraction
            return vols
        return self.calc("v_est", build)

    @property
    def values(self):
        """GTGD từng phiên (đồng) = giá đóng cửa × KL (nến dở dùng KL ước tính)."""
        return self.calc("values", lambda: [c * v for c, v in zip(self.c, self.v_est)])

    def tuples(self, last=200):
        """Nến dạng (time, open, high, low, close, volume) cho price_action, wyckoff."""
        start = max(0, len(self.c) - last)
        return self.calc(("tuples", last), lambda: [
            (self.t[i], self.o[i], self.h[i], self.l[i], self.c[i], self.v_est[i]) for i in range(start, len(self.c))])


def est(s):
    return " (ước tính cả phiên)" if s.partial else ""


def _ma(s, kind, n):
    return s.calc(("ma", kind, n), lambda: ind.ma(s.c, n, kind))


def _rsi(s, n):
    return s.calc(("rsi", n), lambda: ind.rsi(s.c, n))


def _macd(s, p):
    return s.calc(("macd", p["fast"], p["slow"], p["signal"]), lambda: ind.macd(s.c, p["fast"], p["slow"], p["signal"]))


def _bb(s, n, mult):
    return s.calc(("bb", n, mult), lambda: ind.bollinger(s.c, n, mult))


def _avg(values, n, end=0):
    """Trung bình n phần tử, bỏ `end` phần tử cuối; thiếu dữ liệu thì None."""
    stop = len(values) - end
    if stop - n < 0 or n <= 0:
        return None
    return sum(values[stop - n:stop]) / n


# ========== KỸ THUẬT ==========
# ---------- Giá & biến động ----------
@criterion("price_range", "technical", "price", "Khoảng giá",
           "Giá đóng cửa (hoặc giá khớp trong phiên) nằm trong khoảng, theo đồng.",
           [P("min", "Từ (đồng)", "float", 5000, 0, 10_000_000, 100, optional=True),
            P("max", "Đến (đồng)", "float", None, 0, 10_000_000, 100, optional=True)], bars=lambda p: 1, unit="đồng")
def _price_range(s, f, p, ctx):
    c = s.c[-1]
    return _rng(c, p["min"], p["max"]), c, f"Giá {vn(c)}"


@criterion("change_n", "technical", "price", "% thay đổi N phiên",
           "Giá đóng cửa so với N phiên trước (N = 1 là % của phiên cuối).",
           [P("n", "Số phiên (N)", default=5, min=1, max=250),
            P("min", "Từ (%)", "float", 5, -100, 1000, 0.5, optional=True),
            P("max", "Đến (%)", "float", None, -100, 1000, 0.5, optional=True)],
           bars=lambda p: p["n"] + 1, unit="%")
def _change_n(s, f, p, ctx):
    base = s.c[-1 - p["n"]]
    ch = (s.c[-1] / base - 1) * 100 if base else None
    if ch is None:
        return None, None, "Thiếu giá"
    return _rng(ch, p["min"], p["max"]), ch, f"{pct(ch)} sau {p['n']} phiên"


@criterion("near_high", "technical", "price", "Gần đỉnh N phiên",
           "Giá cách đỉnh cao nhất N phiên không quá X% (N = 250 là đỉnh 52 tuần).",
           [P("n", "Số phiên (N)", default=250, min=10, max=250),
            P("within", "Cách đỉnh tối đa (%)", "float", 5, 0, 50, 0.5)],
           bars=lambda p: p["n"], unit="%")
def _near_high(s, f, p, ctx):
    hh = max(s.h[-p["n"]:])
    gap = (hh - s.c[-1]) / hh * 100
    return gap <= p["within"], gap, f"Cách đỉnh {p['n']} phiên ({vn(hh)}) {vn(gap, 1)}%"


@criterion("breakout_high", "technical", "price", "Vượt đỉnh N phiên",
           "Đóng cửa cao hơn giá cao nhất của N phiên trước đó (phá đỉnh), xảy ra trong số phiên gần nhất đã chọn.",
           [P("n", "Đỉnh của N phiên trước", default=20, min=5, max=250), _within(1)],
           bars=lambda p: p["n"] + p["within"] + 1, unit="đồng")
def _breakout_high(s, f, p, ctx):
    n = p["n"]
    for k in range(p["within"]):
        end = len(s.c) - 1 - k
        if end - n < 0:
            break
        level = max(s.h[end - n:end])
        if s.c[end] > level:
            return True, level, f"Vượt đỉnh {n} phiên {vn(level)} ({ago(k)})"
    return False, max(s.h[-n - 1:-1]), f"Chưa vượt đỉnh {n} phiên {vn(max(s.h[-n - 1:-1]))}"


@criterion("near_low", "technical", "price", "Gần đáy N phiên",
           "Giá cách đáy thấp nhất N phiên không quá X% (vùng giá thấp, có thể là vùng hỗ trợ).",
           [P("n", "Số phiên (N)", default=60, min=10, max=250),
            P("within", "Cách đáy tối đa (%)", "float", 5, 0, 50, 0.5)],
           bars=lambda p: p["n"], unit="%")
def _near_low(s, f, p, ctx):
    ll = min(s.l[-p["n"]:])
    gap = (s.c[-1] - ll) / ll * 100
    return gap <= p["within"], gap, f"Cách đáy {p['n']} phiên ({vn(ll)}) {vn(gap, 1)}%"


@criterion("breakdown_low", "technical", "price", "Thủng đáy N phiên",
           "Đóng cửa thấp hơn giá thấp nhất của N phiên trước đó, xảy ra trong số phiên gần nhất đã chọn.",
           [P("n", "Đáy của N phiên trước", default=20, min=5, max=250), _within(1)],
           bars=lambda p: p["n"] + p["within"] + 1, unit="đồng")
def _breakdown_low(s, f, p, ctx):
    n = p["n"]
    for k in range(p["within"]):
        end = len(s.c) - 1 - k
        if end - n < 0:
            break
        level = min(s.l[end - n:end])
        if s.c[end] < level:
            return True, level, f"Thủng đáy {n} phiên {vn(level)} ({ago(k)})"
    return False, min(s.l[-n - 1:-1]), f"Chưa thủng đáy {n} phiên"


@criterion("streak", "technical", "price", "Chuỗi phiên tăng/giảm liên tiếp",
           "Số phiên đóng cửa tăng (hoặc giảm) liên tiếp tính tới phiên cuối.",
           [P("direction", "Chiều", "choice", "up", options=[("up", "tăng"), ("down", "giảm")]),
            P("min", "Ít nhất (phiên)", default=3, min=2, max=15)],
           bars=lambda p: 20, unit="phiên")
def _streak(s, f, p, ctx):
    way = 1 if p["direction"] == "up" else -1
    k = 0
    while k + 1 < len(s.c) and (s.c[-1 - k] - s.c[-2 - k]) * way > 0:
        k += 1
    word = "tăng" if way > 0 else "giảm"
    return k >= p["min"], k, f"{k} phiên {word} liên tiếp"


@criterion("gap", "technical", "price", "Khoảng trống giá (gap)",
           "Gap tăng: giá thấp nhất phiên cao hơn giá cao nhất phiên trước ít nhất X%; gap giảm thì ngược lại.",
           [P("direction", "Chiều", "choice", "up", options=[("up", "tăng"), ("down", "giảm")]),
            P("min", "Ít nhất (%)", "float", 0.5, 0, 20, 0.1), _within(1)],
           bars=lambda p: p["within"] + 2, unit="%")
def _gap(s, f, p, ctx):
    for k in range(p["within"]):
        i = len(s.c) - 1 - k
        if i < 1:
            break
        g = (s.l[i] / s.h[i - 1] - 1) * 100 if p["direction"] == "up" else (1 - s.h[i] / s.l[i - 1]) * 100
        if g > 0 and g >= p["min"]:
            return True, g, f"Gap {'tăng' if p['direction'] == 'up' else 'giảm'} {vn(g, 1)}% ({ago(k)})"
    return False, None, "Không có gap"


@criterion("strong_candle", "technical", "price", "Nến mạnh",
           "Nến tăng mạnh: tăng ít nhất X% và đóng cửa ở 30% trên cùng của biên độ phiên (nến giảm mạnh thì ngược lại).",
           [P("direction", "Chiều", "choice", "up", options=[("up", "tăng"), ("down", "giảm")]),
            P("min", "Thay đổi ít nhất (%)", "float", 3, 0.5, 15, 0.5)],
           bars=lambda p: 2, unit="%")
def _strong_candle(s, f, p, ctx):
    h, l, c, prev = s.h[-1], s.l[-1], s.c[-1], s.c[-2]
    ch = (c / prev - 1) * 100
    pos = (c - l) / (h - l) if h > l else 0.5
    if p["direction"] == "up":
        ok = ch >= p["min"] and pos >= 0.7
    else:
        ok = ch <= -p["min"] and pos <= 0.3
    return ok, ch, f"Phiên cuối {pct(ch)}, đóng cửa ở {vn(pos * 100)}% biên độ"


# ---------- Đường trung bình ----------
MA_KIND = P("kind", "Loại", "choice", "SMA", options=KINDS)


@criterion("price_vs_ma", "technical", "ma", "Giá so với đường MA",
           "Giá đóng cửa nằm trên (hoặc dưới) đường trung bình.",
           [MA_KIND, P("n", "Số phiên", default=20, min=2, max=200),
            P("position", "Vị trí", "choice", "above", options=[("above", "trên"), ("below", "dưới")])],
           bars=lambda p: p["n"] * _warm(p["kind"]), unit="%")
def _price_vs_ma(s, f, p, ctx):
    m = _last(_ma(s, p["kind"], p["n"]))
    if m is None:
        return None, None, "Chưa đủ nến"
    d = (s.c[-1] / m - 1) * 100
    ok = d > 0 if p["position"] == "above" else d < 0
    return ok, d, f"Giá {'trên' if d > 0 else 'dưới'} {p['kind']}{p['n']} ({vn(m)}) {pct(d)}"


@criterion("price_cross_ma", "technical", "ma", "Giá cắt đường MA",
           "Giá đóng cửa vừa cắt lên (hoặc xuống) đường trung bình trong số phiên gần nhất.",
           [MA_KIND, P("n", "Số phiên", default=20, min=2, max=200),
            P("direction", "Chiều cắt", "choice", "up", options=DIRS), _within(1)],
           bars=lambda p: p["n"] * _warm(p["kind"]) + p["within"] + 1, unit="phiên")
def _price_cross_ma(s, f, p, ctx):
    line = _ma(s, p["kind"], p["n"])
    k = ind.crossed_within(list(s.c), line, p["within"], p["direction"] == "up")
    word = "lên" if p["direction"] == "up" else "xuống"
    if k is None:
        return False, None, f"Chưa cắt {word} {p['kind']}{p['n']}"
    return True, k, f"Giá cắt {word} {p['kind']}{p['n']} ({ago(k)})"


@criterion("ma_vs_ma", "technical", "ma", "MA ngắn so với MA dài",
           "Đường trung bình ngắn nằm trên (hoặc dưới) đường dài, ví dụ MA50 trên MA200 là xu hướng dài hạn tăng.",
           [MA_KIND, P("short", "MA ngắn", default=50, min=2, max=199), P("long", "MA dài", default=200, min=3, max=200),
            P("position", "Vị trí MA ngắn", "choice", "above", options=[("above", "trên"), ("below", "dưới")])],
           bars=lambda p: p["long"] * _warm(p["kind"]), unit="%")
def _ma_vs_ma(s, f, p, ctx):
    a, b = _last(_ma(s, p["kind"], p["short"])), _last(_ma(s, p["kind"], p["long"]))
    if a is None or b is None:
        return None, None, "Chưa đủ nến"
    d = (a / b - 1) * 100
    ok = d > 0 if p["position"] == "above" else d < 0
    return ok, d, f"{p['kind']}{p['short']} {'trên' if d > 0 else 'dưới'} {p['kind']}{p['long']} {pct(d)}"


@criterion("ma_cross", "technical", "ma", "MA ngắn cắt MA dài",
           "Đường trung bình ngắn cắt lên đường dài (golden cross) hoặc cắt xuống (death cross) trong số phiên gần nhất.",
           [MA_KIND, P("short", "MA ngắn", default=20, min=2, max=199), P("long", "MA dài", default=50, min=3, max=200),
            P("direction", "Chiều cắt", "choice", "up", options=DIRS), _within(3)],
           bars=lambda p: p["long"] * _warm(p["kind"]) + p["within"] + 1, unit="phiên")
def _ma_cross(s, f, p, ctx):
    a, b = _ma(s, p["kind"], p["short"]), _ma(s, p["kind"], p["long"])
    k = ind.crossed_within(a, b, p["within"], p["direction"] == "up")
    word = "lên" if p["direction"] == "up" else "xuống"
    name = f"{p['kind']}{p['short']} cắt {word} {p['kind']}{p['long']}"
    return (k is not None), k, (f"{name} ({ago(k)})" if k is not None else f"Chưa có {name}")


@criterion("ma_stack", "technical", "ma", "MA xếp tầng",
           "Xếp tầng tăng: giá > MA ngắn > MA vừa > MA dài (xu hướng tăng rõ); xếp tầng giảm thì ngược lại.",
           [MA_KIND, P("short", "MA ngắn", default=10, min=2, max=100), P("mid", "MA vừa", default=20, min=3, max=150),
            P("long", "MA dài", default=50, min=4, max=200),
            P("direction", "Chiều", "choice", "up", options=[("up", "tăng"), ("down", "giảm")])],
           bars=lambda p: p["long"] * _warm(p["kind"]))
def _ma_stack(s, f, p, ctx):
    vals = [s.c[-1]] + [_last(_ma(s, p["kind"], p[k])) for k in ("short", "mid", "long")]
    if None in vals:
        return None, None, "Chưa đủ nến"
    up = all(vals[i] > vals[i + 1] for i in range(3))
    down = all(vals[i] < vals[i + 1] for i in range(3))
    ok = up if p["direction"] == "up" else down
    label = "tăng" if up else "giảm" if down else "chưa xếp tầng"
    return ok, None, f"MA{p['short']}/{p['mid']}/{p['long']}: {label}"


@criterion("ma_distance", "technical", "ma", "Khoảng cách giá – MA",
           "Giá cách đường trung bình bao nhiêu % (dương là trên MA). Dùng để tìm mã vừa vượt MA, chưa chạy xa.",
           [MA_KIND, P("n", "Số phiên", default=20, min=2, max=200),
            P("min", "Từ (%)", "float", 0, -100, 300, 0.5, optional=True),
            P("max", "Đến (%)", "float", 5, -100, 300, 0.5, optional=True)],
           bars=lambda p: p["n"] * _warm(p["kind"]), unit="%")
def _ma_distance(s, f, p, ctx):
    m = _last(_ma(s, p["kind"], p["n"]))
    if m is None:
        return None, None, "Chưa đủ nến"
    d = (s.c[-1] / m - 1) * 100
    return _rng(d, p["min"], p["max"]), d, f"Cách {p['kind']}{p['n']} {pct(d)}"


@criterion("ma_slope", "technical", "ma", "Độ dốc đường MA",
           "Đường trung bình đang đi lên (hoặc xuống): so giá trị MA hiện tại với K phiên trước.",
           [MA_KIND, P("n", "Số phiên", default=20, min=2, max=200), P("k", "So với K phiên trước", default=5, min=1, max=60),
            P("direction", "Chiều", "choice", "up", options=[("up", "đi lên"), ("down", "đi xuống")])],
           bars=lambda p: p["n"] * _warm(p["kind"]) + p["k"], unit="%")
def _ma_slope(s, f, p, ctx):
    line = _ma(s, p["kind"], p["n"])
    a, b = _last(line), _last(line, p["k"])
    if a is None or b is None:
        return None, None, "Chưa đủ nến"
    d = (a / b - 1) * 100
    ok = d > 0 if p["direction"] == "up" else d < 0
    return ok, d, f"{p['kind']}{p['n']} {pct(d, 2)} sau {p['k']} phiên"


# ---------- Động lượng ----------
@criterion("rsi_range", "technical", "momentum", "RSI trong khoảng",
           "RSI (Wilder) nằm trong khoảng. Trên 70 là quá mua, dưới 30 là quá bán; 50–70 là vùng mạnh chưa quá mua.",
           [P("period", "Số phiên", default=14, min=2, max=50),
            P("min", "Từ", "float", 50, 0, 100, 1, optional=True), P("max", "Đến", "float", 70, 0, 100, 1, optional=True)],
           bars=lambda p: p["period"] * 6)
def _rsi_range(s, f, p, ctx):
    r = _last(_rsi(s, p["period"]))
    if r is None:
        return None, None, "Chưa đủ nến"
    return _rng(r, p["min"], p["max"]), r, f"RSI {p['period']} = {vn(r, 1)}"


@criterion("rsi_cross", "technical", "momentum", "RSI cắt ngưỡng",
           "RSI cắt lên (hoặc xuống) một ngưỡng, ví dụ cắt lên 30 là thoát quá bán, cắt xuống 70 là rời vùng quá mua.",
           [P("period", "Số phiên", default=14, min=2, max=50), P("level", "Ngưỡng", "float", 30, 1, 99, 1),
            P("direction", "Chiều cắt", "choice", "up", options=DIRS), _within(3)],
           bars=lambda p: p["period"] * 6 + p["within"], unit="phiên")
def _rsi_cross(s, f, p, ctx):
    r = _rsi(s, p["period"])
    k = ind.crossed_within(r, p["level"], p["within"], p["direction"] == "up")
    word = "lên" if p["direction"] == "up" else "xuống"
    text = f"RSI cắt {word} {vn(p['level'])} ({ago(k)}), nay {vn(_last(r), 1)}" if k is not None else f"RSI {vn(_last(r), 1)}, chưa cắt {word} {vn(p['level'])}"
    return (k is not None), _last(r), text


MACD_PARAMS = [P("fast", "EMA nhanh", default=12, min=2, max=50), P("slow", "EMA chậm", default=26, min=3, max=100),
               P("signal", "Signal", default=9, min=2, max=50)]


@criterion("macd_cross", "technical", "momentum", "MACD cắt Signal",
           "Đường MACD cắt lên (hoặc xuống) đường Signal trong số phiên gần nhất; chọn vùng để lấy lần cắt dưới 0 (sớm) hoặc trên 0.",
           MACD_PARAMS + [P("direction", "Chiều cắt", "choice", "up", options=DIRS), _within(3),
                          P("zone", "Vùng", "choice", "any", options=[("any", "bất kỳ"), ("below", "dưới 0"), ("above", "trên 0")])],
           bars=lambda p: p["slow"] * 4 + p["signal"] + p["within"], unit="phiên")
def _macd_cross(s, f, p, ctx):
    line, sig, _ = _macd(s, p)
    k = ind.crossed_within(line, sig, p["within"], p["direction"] == "up")
    word = "lên" if p["direction"] == "up" else "xuống"
    if k is None:
        return False, _last(line), f"MACD chưa cắt {word} Signal"
    at = line[-1 - k]
    if (p["zone"] == "below" and at >= 0) or (p["zone"] == "above" and at <= 0):
        return False, at, f"MACD cắt {word} Signal ({ago(k)}) nhưng {'trên' if at >= 0 else 'dưới'} 0"
    return True, at, f"MACD cắt {word} Signal ({ago(k)}), {'trên' if at > 0 else 'dưới'} 0"


@criterion("macd_state", "technical", "momentum", "Trạng thái MACD",
           "MACD trên Signal, trên 0, hoặc Histogram dương và đang tăng (động lượng tăng tốc).",
           MACD_PARAMS + [P("state", "Trạng thái", "choice", "above_signal", options=[
               ("above_signal", "MACD trên Signal"), ("below_signal", "MACD dưới Signal"), ("above_zero", "MACD trên 0"),
               ("below_zero", "MACD dưới 0"), ("hist_rising", "Histogram dương và tăng"), ("hist_falling", "Histogram âm và giảm"),
               ("hist_turn_up", "Histogram âm vừa ngóc lên (đáy histogram)"),
               ("hist_turn_down", "Histogram dương vừa quay xuống (đỉnh histogram)")])],
           bars=lambda p: p["slow"] * 4 + p["signal"] + 3)
def _macd_state(s, f, p, ctx):
    line, sig, hist = _macd(s, p)
    m, g, h, h1, h2 = _last(line), _last(sig), _last(hist), _last(hist, 1), _last(hist, 2)
    if None in (m, g, h, h1, h2):
        return None, None, "Chưa đủ nến"
    st = p["state"]
    ok = {"above_signal": m > g, "below_signal": m < g, "above_zero": m > 0, "below_zero": m < 0,
          "hist_rising": h > 0 and h > h1, "hist_falling": h < 0 and h < h1,
          "hist_turn_up": h < 0 and h > h1 and h1 <= h2, "hist_turn_down": h > 0 and h < h1 and h1 >= h2}[st]
    return ok, h, f"MACD {vn(m, 0)}, Signal {vn(g, 0)}, Histogram {vn(h, 0)} ({'tăng' if h > h1 else 'giảm'})"


STOCH_PARAMS = [P("period", "Số phiên %K", default=14, min=3, max=50), P("smooth", "Làm mượt", default=3, min=1, max=10)]


def _stoch(s, p):
    return s.calc(("stoch", p["period"], p["smooth"]), lambda: ind.stochastic(s.h, s.l, s.c, p["period"], p["smooth"], p["smooth"]))


@criterion("stoch_cross", "technical", "momentum", "Stochastic %K cắt %D",
           "%K cắt lên (hoặc xuống) %D trong số phiên gần nhất; chọn vùng quá bán (< 20) hoặc quá mua (> 80) để lọc tín hiệu đẹp.",
           STOCH_PARAMS + [P("direction", "Chiều cắt", "choice", "up", options=DIRS), _within(3),
                           P("zone", "Vùng lúc cắt", "choice", "oversold", options=[
                               ("any", "bất kỳ"), ("oversold", "quá bán (%D < 20)"), ("overbought", "quá mua (%D > 80)")])],
           bars=lambda p: p["period"] + 2 * p["smooth"] + p["within"] + 2, unit="phiên")
def _stoch_cross(s, f, p, ctx):
    k_line, d_line = _stoch(s, p)
    k = ind.crossed_within(k_line, d_line, p["within"], p["direction"] == "up")
    word = "lên" if p["direction"] == "up" else "xuống"
    if k is None:
        return False, _last(k_line), f"%K chưa cắt {word} %D"
    d_at = d_line[-1 - k]
    if (p["zone"] == "oversold" and d_at >= 20) or (p["zone"] == "overbought" and d_at <= 80):
        return False, d_at, f"%K cắt {word} %D ({ago(k)}) ngoài vùng đã chọn (%D {vn(d_at)})"
    return True, d_at, f"%K cắt {word} %D ({ago(k)}), %D {vn(d_at)}"


@criterion("stoch_range", "technical", "momentum", "Stochastic %K trong khoảng",
           "%K (chậm) nằm trong khoảng; dưới 20 là quá bán, trên 80 là quá mua.",
           STOCH_PARAMS + [P("min", "Từ", "float", 0, 0, 100, 1, optional=True), P("max", "Đến", "float", 20, 0, 100, 1, optional=True)],
           bars=lambda p: p["period"] + 2 * p["smooth"])
def _stoch_range(s, f, p, ctx):
    v = _last(_stoch(s, p)[0])
    if v is None:
        return None, None, "Chưa đủ nến"
    return _rng(v, p["min"], p["max"]), v, f"%K = {vn(v, 1)}"


# ---------- Xu hướng ----------
def _dmi(s, n):
    return s.calc(("dmi", n), lambda: ind.dmi(s.h, s.l, s.c, n))


@criterion("adx_trend", "technical", "trend", "ADX: xu hướng mạnh",
           "ADX (DMI) từ ngưỡng trở lên là có xu hướng rõ; DI+ > DI− là phe mua áp đảo (xu hướng tăng), ngược lại là giảm.",
           [P("period", "Số phiên", default=14, min=2, max=50), P("min", "ADX tối thiểu", "float", 20, 0, 100, 1),
            P("direction", "Phe áp đảo", "choice", "up", options=[("up", "mua (DI+ > DI−)"), ("down", "bán (DI− > DI+)"), ("any", "bất kỳ")])],
           bars=lambda p: p["period"] * 6)
def _adx_trend(s, f, p, ctx):
    dip, dim, _, adx = _dmi(s, p["period"])
    a, pl, mi = _last(adx), _last(dip), _last(dim)
    if None in (a, pl, mi):
        return None, None, "Chưa đủ nến"
    side = {"up": pl > mi, "down": mi > pl, "any": True}[p["direction"]]
    return a >= p["min"] and side, a, f"ADX {vn(a, 1)}, DI+ {vn(pl, 1)}, DI− {vn(mi, 1)}"


@criterion("di_cross", "technical", "trend", "DI+ cắt DI−",
           "DI+ cắt lên DI− (phe mua giành ưu thế) hoặc cắt xuống, trong số phiên gần nhất.",
           [P("period", "Số phiên", default=14, min=2, max=50), P("direction", "DI+ cắt", "choice", "up", options=DIRS), _within(3)],
           bars=lambda p: p["period"] * 6 + p["within"], unit="phiên")
def _di_cross(s, f, p, ctx):
    dip, dim, _, _ = _dmi(s, p["period"])
    k = ind.crossed_within(dip, dim, p["within"], p["direction"] == "up")
    word = "lên" if p["direction"] == "up" else "xuống"
    return (k is not None), k, (f"DI+ cắt {word} DI− ({ago(k)})" if k is not None else f"DI+ chưa cắt {word} DI−")


@criterion("aroon", "technical", "trend", "Aroon",
           "Aroon Up cao và Aroon Down thấp: đỉnh mới gần đây, đáy đã lâu (xu hướng tăng). Chiều giảm thì ngược lại.",
           [P("period", "Số phiên", default=14, min=2, max=100),
            P("direction", "Xu hướng", "choice", "up", options=[("up", "tăng"), ("down", "giảm")]),
            P("strong", "Đường mạnh ≥", "float", 70, 50, 100, 5), P("weak", "Đường yếu ≤", "float", 30, 0, 50, 5)],
           bars=lambda p: p["period"] + 1)
def _aroon(s, f, p, ctx):
    up, down = s.calc(("aroon", p["period"]), lambda: ind.aroon(s.h, s.l, p["period"]))
    u, d = _last(up), _last(down)
    if u is None:
        return None, None, "Chưa đủ nến"
    a, b = (u, d) if p["direction"] == "up" else (d, u)
    return a >= p["strong"] and b <= p["weak"], u - d, f"Aroon Up {vn(u)}, Down {vn(d)}"


@criterion("supertrend", "technical", "trend", "SuperTrend",
           "SuperTrend đang báo tăng (giá trên đường) hoặc vừa đảo chiều trong số phiên gần nhất.",
           [P("period", "ATR – số phiên", default=10, min=1, max=100), P("factor", "Hệ số ATR", "float", 3, 0.5, 10, 0.1),
            P("state", "Trạng thái", "choice", "up", options=[("up", "đang tăng"), ("down", "đang giảm"),
                                                             ("turn_up", "vừa đảo chiều tăng"), ("turn_down", "vừa đảo chiều giảm")]),
            _within(3)],
           bars=lambda p: p["period"] * 5 + p["within"])
def _supertrend(s, f, p, ctx):
    line, trend = s.calc(("st", p["period"], p["factor"]), lambda: ind.supertrend(s.h, s.l, s.c, p["period"], p["factor"]))
    t = _last(trend)
    if t is None:
        return None, None, "Chưa đủ nến"
    st = p["state"]
    if st in ("up", "down"):
        ok = t == (1 if st == "up" else -1)
        return ok, _last(line), f"SuperTrend {'tăng' if t == 1 else 'giảm'}, mức {vn(_last(line))}"
    want = 1 if st == "turn_up" else -1
    for k in range(p["within"]):
        a, b = _last(trend, k), _last(trend, k + 1)
        if a == want and b == -want:
            return True, _last(line), f"SuperTrend đảo chiều {'tăng' if want == 1 else 'giảm'} ({ago(k)})"
    return False, _last(line), f"SuperTrend {'tăng' if t == 1 else 'giảm'}, chưa đảo chiều gần đây"


ICHI_STATES = [
    ("above_cloud", "Giá trên mây"), ("below_cloud", "Giá dưới mây"), ("in_cloud", "Giá trong mây"),
    ("break_cloud_up", "Giá vừa vượt lên trên mây"), ("break_cloud_down", "Giá vừa thủng xuống dưới mây"),
    ("tk_cross_up", "Tenkan cắt lên Kijun"), ("tk_cross_down", "Tenkan cắt xuống Kijun"),
    ("above_kijun", "Giá và Tenkan trên Kijun"), ("chikou_up", "Chikou trên giá 26 phiên trước"),
    # Thêm 26/12/2026: các phần còn lại của Ichimoku dự phóng trên biểu đồ (indicators/ichimoku-forecast.js)
    ("chikou_above_cloud", "Chikou trên mây"), ("chikou_below_cloud", "Chikou dưới mây"),
    ("cloud_ahead_green", "Mây phía trước xanh (Senkou A > B)"), ("cloud_ahead_red", "Mây phía trước đỏ (Senkou A < B)"),
    ("kumo_twist_up", "Mây phía trước vừa đổi sang xanh"), ("kumo_twist_down", "Mây phía trước vừa đổi sang đỏ"),
    ("kijun_up", "Kijun đi lên"), ("kijun_flat", "Kijun đi ngang (≥ 5 phiên)"),
    ("thin_cloud", "Mây mỏng trong 10 phiên tới (dày < 1 ATR)"),
    ("cloud_gap", "Khe mây: vừa vượt mây, mây phía trước mỏng và đổi màu"),
]
ICHI_SHIFT = 26  # dịch mây (biểu đồ: 26 phiên)
ICHI_AHEAD = 10  # mây mỏng / khe mây: xét 10 nến tới, như tham số "Dự phóng" mặc định của ichimoku-forecast.js
ICHI_THIN = 1.0  # mây mỏng khi dày dưới 1 ATR (tham số "Mây mỏng" mặc định)
ICHI_NEAR = 0.25  # khe mây cách giá dưới 0,25 ATR: coi như đã tới, không tính (NEAR trong ichimoku-forecast.js)
FLAT_BARS = 5  # Kijun "đi ngang": giữ nguyên giá ít nhất 5 phiên (cách đọc dao găm phẳng của trang Tín hiệu)


def thin_cloud(a, b, atr, shift=ICHI_SHIFT, ahead=ICHI_AHEAD, thin=ICHI_THIN):
    """Chỗ mây mỏng trong `ahead` nến tới như thinCloud() của ichimoku-forecast.js. a, b: Senkou A, B CHƯA dịch (giá trị đặt ở
    phiên tính, mây vẽ tới trước `shift` phiên). Trả {k, low, high, twist} hoặc None."""
    last = len(a) - 1
    start = last - shift
    reach = min(ahead, shift)
    limit = thin * atr if atr else 0
    if reach < 1 or start < 0 or a[start] is None or b[start] is None or not limit:
        return None
    width = lambda k: a[start + k] - b[start + k]  # noqa: E731
    thick = lambda k: abs(width(k))  # noqa: E731
    spot = 1
    for k in range(2, reach + 1):
        if thick(k) < thick(spot):
            spot = k
    twist, color = False, width(0)
    for k in range(1, reach + 1):
        if twist:
            break
        if width(k) * color < 0:
            near = k if thick(k) <= thick(k - 1) or k == 1 else k - 1
            if thick(near) < limit:
                spot, twist = near, True
        color = width(k) or color
    if thick(spot) >= limit:
        return None
    edges = (a[start + spot], b[start + spot])
    return {"k": spot, "low": min(edges), "high": max(edges), "twist": twist}


def cloud_gap(closes, a, b, atr, shift=ICHI_SHIFT, ahead=ICHI_AHEAD, thin=ICHI_THIN):
    """Khe mây như cloudGap() của ichimoku-forecast.js: giá vừa vượt mây (trong `shift` nến qua từng ở trong mây hoặc phía bên
    kia), mây phía trước đổi màu ở chỗ mỏng. Trả {k, level, dir} hoặc None."""
    last = len(closes) - 1
    H = shift
    if last < 2 * H or a[last - 2 * H] is None or b[last - 2 * H] is None or not atr:
        return None

    def side(j):
        x, y = a[j - H], b[j - H]
        return 1 if closes[j] > max(x, y) else -1 if closes[j] < min(x, y) else 0

    here = side(last)
    if not here or all(side(j) == here for j in range(last - H, last)):
        return None
    width = lambda k: a[last - H + k] - b[last - H + k]  # noqa: E731
    color = width(0)
    for k in range(1, min(H, ahead) + 1):
        if width(k) * color < 0:
            if min(abs(width(k)), abs(width(k - 1))) >= thin * atr:
                return None
            j = last - H + k
            level = (a[j] + b[j] + a[j - 1] + b[j - 1]) / 4
            if abs(level - closes[last]) < ICHI_NEAR * atr:
                return None
            return {"k": k, "level": level, "dir": 1 if level > closes[last] else -1}
        color = width(k) or color
    return None


@criterion("ichimoku", "technical", "itp", "Ichimoku Trịnh Phát",
           "Ichimoku tham số 9 – 17 – 26 (dịch 26 phiên) như biểu đồ. Mây tại phiên hiện tại là Senkou tính từ 26 phiên trước.",
           [P("state", "Điều kiện", "choice", "above_cloud", options=ICHI_STATES), _within(3),
            P("tenkan", "Tenkan", default=9, min=2, max=60), P("kijun", "Kijun", default=17, min=2, max=120),
            P("senkou", "Senkou B", default=26, min=2, max=120)],
           bars=lambda p: max(p["senkou"], p["kijun"]) + 26 * (2 if p["state"] in ("chikou_above_cloud", "chikou_below_cloud",
                                                                                     "cloud_gap") else 1) + p["within"] + 1)
def _ichimoku(s, f, p, ctx):
    t, k, a, b = s.calc(("ichi", p["tenkan"], p["kijun"], p["senkou"]),
                        lambda: ind.ichimoku(s.h, s.l, p["tenkan"], p["kijun"], p["senkou"], ICHI_SHIFT))
    c = s.c[-1]
    if None in (_last(a), _last(b), _last(t), _last(k)):
        return None, None, "Chưa đủ nến"
    top, bot = max(a[-1], b[-1]), min(a[-1], b[-1])
    where = "trên mây" if c > top else "dưới mây" if c < bot else "trong mây"
    st = p["state"]
    if st in ICHI_MORE:
        return _ichimoku_more(s, p, t, k, a, b)
    if st in ("above_cloud", "below_cloud", "in_cloud"):
        ok = where == {"above_cloud": "trên mây", "below_cloud": "dưới mây", "in_cloud": "trong mây"}[st]
        return ok, (c / top - 1) * 100, f"Giá {where} (mây {vn(bot)}–{vn(top)})"
    if st in ("break_cloud_up", "break_cloud_down"):
        up = st == "break_cloud_up"
        edge = [None if x is None or y is None else (max(x, y) if up else min(x, y)) for x, y in zip(a, b)]
        kk = ind.crossed_within(list(s.c), edge, p["within"], up)
        word = "vượt lên trên" if up else "thủng xuống dưới"
        return (kk is not None), kk, (f"Giá {word} mây ({ago(kk)})" if kk is not None else f"Giá {where}, chưa {word} mây gần đây")
    if st in ("tk_cross_up", "tk_cross_down"):
        up = st == "tk_cross_up"
        kk = ind.crossed_within(t, k, p["within"], up)
        word = "lên" if up else "xuống"
        return (kk is not None), kk, (f"Tenkan cắt {word} Kijun ({ago(kk)})" if kk is not None else f"Tenkan chưa cắt {word} Kijun")
    if st == "above_kijun":
        ok = c > k[-1] and t[-1] > k[-1]
        return ok, (c / k[-1] - 1) * 100, f"Giá {vn(c)}, Tenkan {vn(t[-1])}, Kijun {vn(k[-1])}"
    back = _last(s.c, 26)
    if back is None:
        return None, None, "Chưa đủ nến"
    return c > back, (c / back - 1) * 100, f"Giá so với 26 phiên trước {pct((c / back - 1) * 100)}"


ICHI_MORE = {key for key, _ in ICHI_STATES[9:]}


def _ichimoku_more(s, p, t, k, a, b):
    """Các trạng thái thêm 26/12/2026 của tiêu chí ichimoku. a, b là mây ĐÃ dịch (mây tại phiên t); mây phía trước dùng Senkou
    chưa dịch (tính ở phiên cuối, vẽ tới trước 26 phiên)."""
    st, c, H = p["state"], s.c[-1], ICHI_SHIFT
    a_now = s.calc(("ichi_a", p["tenkan"], p["kijun"]), lambda: [None if x is None or y is None else (x + y) / 2 for x, y in zip(t, k)])
    b_now = s.calc(("ichi_b", p["senkou"]), lambda: ind.midpoint(s.h, s.l, p["senkou"]))
    if st in ("chikou_above_cloud", "chikou_below_cloud"):
        # Chikou = giá đóng cửa hôm nay vẽ lùi 26 phiên: so với mây đang nằm ở phiên đó.
        x, y = _last(a, H), _last(b, H)
        if x is None or y is None:
            return None, None, "Chưa đủ nến"
        hi, lo = max(x, y), min(x, y)
        w = "trên mây" if c > hi else "dưới mây" if c < lo else "trong mây"
        ok = c > hi if st == "chikou_above_cloud" else c < lo
        return ok, (c / hi - 1) * 100, f"Chikou {w} (mây 26 phiên trước {vn(lo)}–{vn(hi)})"
    if st in ("cloud_ahead_green", "cloud_ahead_red"):
        x, y = a_now[-1], b_now[-1]
        if x is None or y is None:
            return None, None, "Chưa đủ nến"
        green = x > y
        return green == (st == "cloud_ahead_green"), (x / y - 1) * 100, (
            f"Mây phía trước {'xanh' if green else 'đỏ'} (Senkou A {vn(x)}, B {vn(y)})")
    if st in ("kumo_twist_up", "kumo_twist_down"):
        up = st == "kumo_twist_up"
        kk = ind.crossed_within(a_now, b_now, p["within"], up)
        word = "xanh" if up else "đỏ"
        return (kk is not None), kk, (f"Mây phía trước đổi sang {word} ({ago(kk)})" if kk is not None
                                      else f"Mây phía trước chưa đổi sang {word} gần đây")
    if st == "kijun_up":
        x, y = _last(k), _last(k, p["within"])
        if y is None:
            return None, None, "Chưa đủ nến"
        return x > y, (x / y - 1) * 100, f"Kijun {vn(x)}, {p['within']} phiên trước {vn(y)}"
    if st == "kijun_flat":
        n = 0
        while n + 1 < len(k) and k[-2 - n] is not None and k[-2 - n] == k[-1]:
            n += 1
        return n + 1 >= FLAT_BARS, n + 1, f"Kijun {vn(k[-1])} giữ nguyên {n + 1} phiên"
    atr = _last(s.calc(("atr", 14), lambda: ind.atr(s.h, s.l, s.c, 14)))
    if st == "thin_cloud":
        spot = thin_cloud(a_now, b_now, atr)
        if not spot:
            return False, None, "Mây 10 phiên tới không mỏng"
        kind = "đổi màu (khe mây)" if spot["twist"] else "mỏng"
        return True, spot["k"], f"Mây {kind} sau {spot['k']} phiên, {vn(spot['low'])}–{vn(spot['high'])}"
    gap = cloud_gap(s.c, a_now, b_now, atr)
    if not gap:
        return False, None, "Không có khe mây"
    return True, gap["k"], f"Khe mây {'phía trên' if gap['dir'] > 0 else 'phía dưới'} {vn(gap['level'])} sau {gap['k']} phiên"


@criterion("vortex", "technical", "trend", "Vortex (VI+ / VI−)",
           "VI+ trên VI− là lực đi lên áp đảo; VI+ vừa cắt lên VI− là tín hiệu tăng (nhóm 6 trên biểu đồ dùng 12 phiên).",
           [P("period", "Số phiên", default=14, min=2, max=100),
            P("state", "Điều kiện", "choice", "plus_above", options=[("plus_above", "VI+ trên VI−"), ("cross_up", "VI+ vừa cắt lên VI−"),
                                                                     ("minus_above", "VI− trên VI+"),
                                                                     ("cross_down", "VI+ vừa cắt xuống VI−")]), _within(3)],
           bars=lambda p: p["period"] + p["within"] + 2)
def _vortex(s, f, p, ctx):
    vp, vm = s.calc(("vortex", p["period"]), lambda: ind.vortex(s.h, s.l, s.c, p["period"]))
    a, b = _last(vp), _last(vm)
    if a is None or b is None:
        return None, None, "Chưa đủ nến"
    if p["state"] in ("cross_up", "cross_down"):
        up = p["state"] == "cross_up"
        word = "lên" if up else "xuống"
        k = ind.crossed_within(vp, vm, p["within"], up)
        return (k is not None), a - b, (f"VI+ cắt {word} VI− ({ago(k)})" if k is not None else f"VI+ chưa cắt {word} VI−")
    ok = a > b if p["state"] == "plus_above" else b > a
    return ok, a - b, f"VI+ {vn(a, 2)}, VI− {vn(b, 2)}"


@criterion("rvgi", "technical", "trend", "RVGI",
           "RVGI trên Signal (xu hướng có sức sống: đóng cửa cao hơn mở cửa) hoặc vừa cắt lên Signal.",
           [P("period", "Số phiên", default=10, min=2, max=100),
            P("state", "Điều kiện", "choice", "above_signal", options=[("above_signal", "RVGI trên Signal"),
                                                                       ("cross_up", "RVGI vừa cắt lên Signal"),
                                                                       ("below_signal", "RVGI dưới Signal"),
                                                                       ("cross_down", "RVGI vừa cắt xuống Signal")]), _within(3)],
           bars=lambda p: p["period"] + p["within"] + 8)
def _rvgi(s, f, p, ctx):
    line, sig = s.calc(("rvgi", p["period"]), lambda: ind.rvgi(s.o, s.h, s.l, s.c, p["period"]))
    a, b = _last(line), _last(sig)
    if a is None or b is None:
        return None, None, "Chưa đủ nến"
    if p["state"] in ("cross_up", "cross_down"):
        up = p["state"] == "cross_up"
        word = "lên" if up else "xuống"
        k = ind.crossed_within(line, sig, p["within"], up)
        return (k is not None), a - b, (f"RVGI cắt {word} Signal ({ago(k)})" if k is not None else f"RVGI chưa cắt {word} Signal")
    ok = a > b if p["state"] == "above_signal" else a < b
    return ok, a - b, f"RVGI {vn(a, 3)}, Signal {vn(b, 3)}"


# ---------- Biến động & dải băng ----------
BB_POS = [("above_upper", "Đóng cửa trên dải trên"), ("below_lower", "Đóng cửa dưới dải dưới"),
          ("touch_lower", "Chạm dải dưới (giá thấp ≤ dải dưới)"), ("touch_upper", "Chạm dải trên (giá cao ≥ dải trên)"),
          ("above_mid", "Trên dải giữa"), ("below_mid", "Dưới dải giữa"), ("cross_mid_up", "Vừa vượt lên dải giữa")]


@criterion("bb_position", "technical", "volatility", "Bollinger Bands: vị trí giá",
           "Vị trí giá so với dải Bollinger (SMA n, độ lệch chuẩn chia cho n như biểu đồ).",
           [P("period", "Số phiên", default=20, min=5, max=100), P("mult", "Hệ số độ lệch", "float", 2, 0.5, 4, 0.1),
            P("position", "Vị trí", "choice", "above_mid", options=BB_POS), _within(3)],
           bars=lambda p: p["period"] + p["within"] + 1)
def _bb_position(s, f, p, ctx):
    mid, up, lo = _bb(s, p["period"], p["mult"])
    if _last(mid) is None:
        return None, None, "Chưa đủ nến"
    c, h, l = s.c[-1], s.h[-1], s.l[-1]
    pos = p["position"]
    width = up[-1] - lo[-1]
    where = (c - lo[-1]) / width * 100 if width else 50
    if pos == "cross_mid_up":
        k = ind.crossed_within(list(s.c), mid, p["within"], True)
        return (k is not None), where, (f"Vượt dải giữa ({ago(k)})" if k is not None else "Chưa vượt dải giữa gần đây")
    ok = {"above_upper": c > up[-1], "below_lower": c < lo[-1], "touch_lower": l <= lo[-1], "touch_upper": h >= up[-1],
          "above_mid": c > mid[-1], "below_mid": c < mid[-1]}[pos]
    return ok, where, f"Giá ở {vn(where)}% dải (dưới {vn(lo[-1])}, giữa {vn(mid[-1])}, trên {vn(up[-1])})"


@criterion("bb_squeeze", "technical", "volatility", "Bollinger Bands co hẹp",
           "Độ rộng dải (trên − dưới) ÷ giữa đang ở mức thấp nhất N phiên (sai lệch tối đa 10%): biến động nén, "
           "thường đi trước một đợt chạy mạnh.",
           [P("period", "Số phiên BB", default=20, min=5, max=100), P("mult", "Hệ số độ lệch", "float", 2, 0.5, 4, 0.1),
            P("n", "Thấp nhất trong N phiên", default=60, min=10, max=200),
            P("max_width", "Độ rộng tối đa (%)", "float", None, 1, 100, 0.5, optional=True)],
           bars=lambda p: p["period"] + p["n"], unit="%")
def _bb_squeeze(s, f, p, ctx):
    def widths():
        mid, up, lo = _bb(s, p["period"], p["mult"])
        return [None if m is None or not m else (u - l) / m * 100 for m, u, l in zip(mid, up, lo)]
    w = s.calc(("bbw", p["period"], p["mult"]), widths)
    recent = [x for x in w[-p["n"]:] if x is not None]
    if len(recent) < p["n"] or w[-1] is None:
        return None, None, "Chưa đủ nến"
    ok = w[-1] <= min(recent) * 1.1 and (p["max_width"] is None or w[-1] <= p["max_width"])
    return ok, w[-1], f"Độ rộng dải {vn(w[-1], 1)}% (thấp nhất {p['n']} phiên {vn(min(recent), 1)}%)"


@criterion("atr_pct", "technical", "volatility", "ATR theo % giá",
           "Biên độ dao động trung bình (ATR, Wilder) chia cho giá: thấp là cổ phiếu đi chậm, cao là biến động mạnh.",
           [P("period", "Số phiên", default=14, min=2, max=50),
            P("min", "Từ (%)", "float", None, 0, 30, 0.1, optional=True), P("max", "Đến (%)", "float", 4, 0, 30, 0.1, optional=True)],
           bars=lambda p: p["period"] * 4, unit="%")
def _atr_pct(s, f, p, ctx):
    a = _last(s.calc(("atr", p["period"]), lambda: ind.atr(s.h, s.l, s.c, p["period"])))
    if a is None:
        return None, None, "Chưa đủ nến"
    v = a / s.c[-1] * 100
    return _rng(v, p["min"], p["max"]), v, f"ATR {p['period']} = {vn(a)} ({vn(v, 1)}% giá)"


# ---------- Tâm lý thị trường (nhóm 3 trên biểu đồ) ----------
@criterion("psy", "technical", "mood", "PSY – tỷ lệ phiên tăng",
           "Tỷ lệ phiên tăng trong N phiên. Từ 75 trở lên là hưng phấn, từ 25 trở xuống là bi quan.",
           [P("period", "Số phiên", default=12, min=2, max=100),
            P("min", "Từ", "float", None, 0, 100, 1, optional=True), P("max", "Đến", "float", 25, 0, 100, 1, optional=True)],
           bars=lambda p: p["period"] + 1)
def _psy(s, f, p, ctx):
    v = _last(s.calc(("psy", p["period"]), lambda: ind.psy(s.c, p["period"])))
    if v is None:
        return None, None, "Chưa đủ nến"
    return _rng(v, p["min"], p["max"]), v, f"PSY {p['period']} = {vn(v)}"


@criterion("ulcer", "technical", "mood", "Ulcer Index – mức căng thẳng",
           "Mức sụt bình quân so với đỉnh gần nhất. Trên ngưỡng là căng thẳng (giá đang bị bán), dưới ngưỡng là yên ổn.",
           [P("period", "Số phiên", default=10, min=2, max=100), P("level", "Ngưỡng", "float", 5, 0.5, 50, 0.5),
            P("position", "Ulcer", "choice", "below", options=[("below", "dưới ngưỡng (yên ổn)"), ("above", "trên ngưỡng (căng thẳng)"),
                                                               ("cross_up", "vừa vượt lên ngưỡng (bắt đầu căng thẳng)"),
                                                               ("cross_down", "vừa về dưới ngưỡng (hết căng thẳng)"),
                                                               ("easing", "hạ nhiệt: trên ngưỡng trong N phiên, nay đi xuống"),
                                                               ("rising", "đang tăng (căng thẳng tăng dần)")]),
            _within(3)],
           bars=lambda p: 2 * p["period"] + p["within"])
def _ulcer(s, f, p, ctx):
    line = s.calc(("ulcer", p["period"]), lambda: ind.ulcer(s.c, p["period"]))
    v = _last(line)
    if v is None:
        return None, None, "Chưa đủ nến"
    if p["position"] in ("easing", "rising"):
        # Thêm 28/12/2026 (người dùng: thêm bộ lọc cho chỉ báo tâm lý): Ulcer qua đỉnh trên ngưỡng là nỗi sợ bắt đầu dịu, cách đọc
        # "ngược dòng tâm lý" của tài liệu ITP (trang 119 – 122); đang tăng là căng thẳng chưa dứt.
        prev = _last(line, 1)
        if prev is None:
            return None, None, "Chưa đủ nến"
        if p["position"] == "rising":
            return v > prev, v - prev, f"Ulcer {vn(prev, 2)} → {vn(v, 2)}"
        peak = max((x for x in line[-p["within"]:] if x is not None), default=None)
        ok = peak is not None and peak > p["level"] and v < prev
        return ok, v - prev, f"Ulcer {vn(prev, 2)} → {vn(v, 2)}, cao nhất {p['within']} phiên {vn(peak, 2)} (ngưỡng {vn(p['level'], 1)})"
    if p["position"] in ("cross_up", "cross_down"):
        up = p["position"] == "cross_up"
        k = ind.crossed_within(line, p["level"], p["within"], up)
        word = "vượt lên" if up else "về dưới"
        return (k is not None), v, (f"Ulcer {vn(v, 2)}, {word} ngưỡng {vn(p['level'], 1)} ({ago(k)})" if k is not None
                                    else f"Ulcer {vn(v, 2)}, chưa {word} ngưỡng {vn(p['level'], 1)} gần đây")
    ok = v <= p["level"] if p["position"] == "below" else v > p["level"]
    return ok, v, f"Ulcer {p['period']} = {vn(v, 2)}"


# ---------- Phương pháp: Price Action (đỉnh đáy xoay N = 3, như services/price_action.py) ----------
def _pa(s):
    def build():
        candles = s.tuples(200)
        swings = price_action.pivots(candles)
        return candles, swings, price_action.structure(candles, swings)
    return s.calc("pa", build)


@criterion("pa_structure", "technical", "method", "Price Action: cấu trúc giá",
           "Cấu trúc theo đỉnh, đáy xoay (cao/thấp hơn 3 nến mỗi bên): xu hướng tăng (đóng cửa phá đỉnh xoay gần nhất), "
           "hoặc vừa phá đỉnh/đáy trong số phiên gần nhất. Cùng định nghĩa với trợ lý AI (docs/price-action-knowledge-base.md).",
           [P("state", "Điều kiện", "choice", "trend_up", options=[
               ("trend_up", "Cấu trúc tăng"), ("trend_down", "Cấu trúc giảm"),
               ("break_up", "Vừa phá đỉnh xoay"), ("break_down", "Vừa thủng đáy xoay")]), _within(3)],
           bars=lambda p: 30)
def _pa_structure(s, f, p, ctx):
    candles, _, st = _pa(s)
    trend = st["trend"]
    word = {1: "tăng", -1: "giảm", 0: "chưa rõ"}[trend]
    if p["state"] in ("trend_up", "trend_down"):
        return trend == (1 if p["state"] == "trend_up" else -1), trend, f"Cấu trúc {word}"
    way = 1 if p["state"] == "break_up" else -1
    last = len(candles) - 1
    for b in reversed(st["breaks"]):
        if last - b["i"] >= p["within"]:
            break
        if b["way"] == way:
            name = "phá đỉnh" if way == 1 else "thủng đáy"
            return True, b["level"], f"{name.capitalize()} xoay {vn(b['level'])} – {b['kind']} ({ago(last - b['i'])})"
    return False, None, f"Cấu trúc {word}, chưa {'phá đỉnh' if way == 1 else 'thủng đáy'} gần đây"


@criterion("pa_sweep", "technical", "method", "Price Action: quét đáy rồi quay lên",
           "Râu nến thủng đáy xoay (lấy thanh khoản bên dưới) rồi đóng cửa trở lại trên mức đó trong 1–2 phiên: dấu hiệu "
           "phe mua đỡ giá. Chiều ngược lại là quét đỉnh rồi quay xuống.",
           [P("direction", "Loại", "choice", "low", options=[("low", "quét đáy rồi quay lên"), ("high", "quét đỉnh rồi quay xuống")]),
            _within(5)],
           bars=lambda p: 40)
def _pa_sweep(s, f, p, ctx):
    def build():
        candles = s.tuples(200)
        atrs = wyckoff.atr(candles)
        avgs = wyckoff.volume_averages(candles)
        stats = [{"vol_ratio": c[5] / a if a else None} for c, a in zip(candles, avgs)]
        return candles, price_action.events(candles, price_action.pivots(candles), atrs, stats)
    candles, events = s.calc("pa_events", build)
    way = -1 if p["direction"] == "low" else 1
    last = len(candles) - 1
    for e in reversed(events):
        if e["kind"] == "quét rồi quay lại" and e["way"] == way and last - e["i"] < p["within"]:
            name = "Quét đáy" if way == -1 else "Quét đỉnh"
            return True, e["level"], f"{name} {vn(e['level'])} rồi quay lại ({ago(last - e['i'])})"
    return False, None, "Không có cú quét gần đây"



# ---------- Điểm mua (trang Tín hiệu, người dùng chốt 26/12/2026; mốc và ngưỡng ở services/trade_levels.py) ----------
# Outband (đóng cửa dưới dải BB dưới) dùng bb_position, không cần tiêu chí riêng.
TOUCH = P("touch", "Chạm trong (ATR)", "float", tl.TOUCH_ATR, 0, 2, 0.05)
DROP = P("drop", "Giảm ít nhất (ATR, từ đỉnh 10 phiên)", "float", tl.DROP_ATR, 0.5, 10, 0.5)


def _atr14(s):
    return _last(s.calc(("atr", tl.ATR_N), lambda: ind.atr(s.h, s.l, s.c, tl.ATR_N)))


HELD_TEXT = {True: "có nến đỡ", False: "chưa có nến đỡ (đóng cửa ở nửa dưới phiên)"}


def _held(s):
    """Lực đỡ ở phiên cuối: đóng cửa ở nửa trên biên độ phiên (rút chân)."""
    h, l, c = s.h[-1], s.l[-1], s.c[-1]
    return (c - l) / (h - l) >= tl.HOLD_SHARE if h > l else True


def _drop(s):
    """Đỉnh cao nhất DROP_BARS phiên − giá thấp phiên cuối (đồng)."""
    return max(s.h[-tl.DROP_BARS:]) - s.l[-1]


@criterion("entry_trendline", "technical", "entry", "Chạm trendline dưới có lực đỡ",
           "Đường xu hướng dưới nối hai đáy xoay gần nhất (đáy sau cao hơn, chưa bị đóng cửa thủng). Phiên cuối giá thấp chạm "
           "đường (cách ≤ N ATR), đóng cửa trên đường và ở nửa trên biên độ phiên.",
           [TOUCH], bars=lambda p: 40, unit="ATR")
def _entry_trendline(s, f, p, ctx):
    a = _atr14(s)
    if not a:
        return None, None, "Chưa đủ nến"
    line = s.calc("trendline", lambda: tl.trendline(s.tuples(tl.TREND_BARS)))
    if not line:
        return False, None, "Chưa có trendline tăng (hai đáy xoay gần nhất không đi lên, hoặc đường đã bị thủng)"
    v, l, c = line["value"], s.l[-1], s.c[-1]
    ok = l <= v + p["touch"] * a and c >= v and _held(s)
    return ok, (l - v) / a, f"Trendline dưới {vn(v)} (đáy {vn(line['low1'])} → {vn(line['low2'])}), giá thấp {vn(l)}, đóng {vn(c)}"


@criterion("entry_hard_support", "technical", "entry", "Giảm mạnh về hỗ trợ cứng",
           "Giá rơi ≥ X ATR từ đỉnh 10 phiên về vùng đã được chạm ít nhất 2 lần trong 52 tuần (đỉnh/đáy xoay gom trong 0,5 ATR), "
           "giá thấp chạm vùng, đóng cửa vẫn trên vùng và ở nửa trên biên độ phiên (nến đỡ).",
           [DROP, TOUCH], bars=lambda p: 60, unit="ATR")
def _entry_hard_support(s, f, p, ctx):
    a = _atr14(s)
    if not a:
        return None, None, "Chưa đủ nến"
    drop = _drop(s)
    l, c = s.l[-1], s.c[-1]
    sups = s.calc("hard_supports", lambda: tl.hard_supports(s.tuples(tl.HARD_BARS), a))
    near = [x for x in sups if x["price"] <= c and l <= x["price"] + p["touch"] * a]
    if not near:
        return False, drop / a, f"Không ở hỗ trợ cứng (giảm {vn(drop / a, 1)} ATR từ đỉnh {tl.DROP_BARS} phiên)"
    best = max(near, key=lambda x: x["price"])
    held = _held(s)  # người dùng chốt 26/12/2026: cần nến đỡ như trendline (CMG báo khi nến đỏ đóng sát đáy phiên)
    ok = drop >= p["drop"] * a and held
    return ok, drop / a, (f"Giảm {vn(drop / a, 1)} ATR về hỗ trợ cứng {vn(best['price'])} ({best['count']} lần chạm), "
                          f"{HELD_TEXT[held]}")


@criterion("entry_falling_flow", "technical", "entry", "Đang rơi, dòng tiền vào",
           "Phiên trước dưới MA20 và đã rơi ≥ 2 ATR từ đỉnh 10 phiên; phiên cuối KL ≥ K lần TB20 (trong phiên: ước tính cả phiên), "
           "nến xanh đóng cửa ở nửa trên biên độ.",
           [P("ratio", "KL gấp ít nhất (lần TB20)", "float", tl.FLOW_RATIO, 1, 20, 0.1)], bars=lambda p: 22, unit="lần")
def _entry_falling_flow(s, f, p, ctx):
    a = _atr14(s)
    m = _ma(s, "SMA", 20)
    base = _avg(s.v_est, 20, end=1)
    if not a or m[-2] is None or not base:
        return None, None, "Chưa đủ nến"
    fell = max(s.h[-tl.DROP_BARS - 1:-1]) - s.c[-2]
    falling = s.c[-2] < m[-2] and fell >= tl.FALL_ATR * a
    r = s.v_est[-1] / base
    green = s.c[-1] > s.o[-1] and _held(s)
    ok = falling and r >= p["ratio"] and green
    head = f"Đang rơi {vn(fell / a, 1)} ATR dưới MA20" if falling else "Chưa ở đà rơi"
    return ok, r, f"{head}; phiên cuối KL {vn(r, 1)}× TB20{est(s)}, {'nến xanh' if green else 'chưa có nến xanh đỡ giá'}"


@criterion("entry_dagger", "technical", "entry", "Rơi mạnh về dao găm",
           "Giá rơi ≥ X ATR từ đỉnh 10 phiên về dao găm 65 hoặc 129 phiên (Ichimoku dự phóng: (cao nhất + thấp nhất) ÷ 2), "
           "giá thấp chạm dao găm, đóng cửa vẫn trên và ở nửa trên biên độ phiên (nến đỡ).",
           [DROP, TOUCH], bars=lambda p: max(tl.DAGGERS) + 1, unit="ATR")
def _entry_dagger(s, f, p, ctx):
    a = _atr14(s)
    if not a:
        return None, None, "Chưa đủ nến"
    drop = _drop(s)
    l, c, top = s.l[-1], s.c[-1], max(s.h[-tl.DROP_BARS:])
    dg = s.calc("daggers", lambda: tl.daggers(s.tuples(max(tl.DAGGERS) + 5)))
    hit = [(n, v) for n, v in dg.items() if v is not None and v < top and v <= c and l <= v + p["touch"] * a]
    if not hit:
        return False, drop / a, "Không ở dao găm (" + ", ".join(f"DG{n} {vn(v)}" for n, v in dg.items() if v is not None) + ")"
    n, v = max(hit, key=lambda x: x[1])
    held = _held(s)
    return drop >= p["drop"] * a and held, drop / a, f"Giảm {vn(drop / a, 1)} ATR về dao găm {n} ({vn(v)}), {HELD_TEXT[held]}"


ICHI_CHOICES = [("any", "Bất kỳ chiến lược nào")] + list(itp.STRATEGIES)


def itp_frame(s):
    """Khung Ichimoku Trịnh Phát của mã (ichimoku_tp.Frame), dựng một lần mỗi lần lọc, dùng chung cho mọi tiêu chí ITP."""
    return s.calc("itp_frame", lambda: itp.Frame(s.tuples(len(s))))


def ichi_snapshot(s, params=None):
    """Số liệu Ichimoku Trịnh Phát của mã ở nến cuối (ichimoku_tp.snapshot_of), tính một lần mỗi lần lọc cho mỗi bộ ngưỡng."""
    key = ("ichimoku_tp",) + tuple(sorted(params.items())) if params else "ichimoku_tp"
    return s.calc(key, lambda: itp.snapshot_of(itp_frame(s), params))


# Ngưỡng tùy chỉnh của các tiêu chí Ichimoku TP (người dùng 28/12/2026: "bộ lọc tuỳ biến"). Mặc định = ichimoku_tp.DEFAULTS,
# EXTRA; tài liệu không ghi con số cho các khái niệm này nên để người dùng chỉnh.
_D = {**itp.DEFAULTS, **itp.EXTRA}
CONFIRMS = [("none", "không chờ (chạm là mua)"), ("any", "một tín hiệu đảo chiều"), ("two", "hai tín hiệu khác nhau"),
            ("group6", "Nhóm 6 bật (≥ 3/4)")]
TUNE = {
    "near": P("near", "2 kiếm chập: cách nhau tối đa (ATR)", "float", _D["near"], 0, 3, 0.05, advanced=True),
    "far": P("far", "2 kiếm xa nhau: từ (ATR)", "float", _D["far"], 0.5, 10, 0.1, advanced=True),
    "flat": P("flat", "Dao găm / Kijun phẳng: từ (phiên)", default=_D["flat"], min=2, max=60, advanced=True),
    "thick": P("thick", "Mây / ao sen dày: từ (ATR)", "float", _D["thick"], 0.1, 10, 0.1, advanced=True),
    "touch": P("touch", "Chạm mốc: cách tối đa (ATR)", "float", _D["touch"], 0, 2, 0.05, advanced=True),
    "reach": P("reach", "Chikou thoáng: xét vật cản trong (ATR)", "float", _D["reach"], 0.1, 10, 0.1, advanced=True),
    "ahead": P("ahead", "Chikou thoáng: xét thêm (vị trí tới)", default=_D["ahead"], min=0, max=26, advanced=True),
    "drop": P("drop", "Mua tại dao găm: rơi từ (ATR)", "float", _D["drop"], 0, 20, 0.5, advanced=True),
    "base_min": P("base_min", "Breakout: nền dài từ (phiên)", default=_D["base_min"], min=2, max=60, advanced=True),
    "roof": P("roof", "Bỏ song kiếm / vượt mây / breakout khi còn dao găm phía trên", "choice", "yes",
              options=[("yes", "có (bước 4)"), ("no", "không")], advanced=True),
    "confirm_dagger": P("confirm_dagger", "Mua tại dao găm: chờ xác nhận", "choice", _D["confirm_dagger"], options=CONFIRMS,
                        advanced=True),
    "confirm_weak": P("confirm_weak", "Cường độ yếu: chờ xác nhận", "choice", _D["confirm_weak"], options=CONFIRMS, advanced=True),
    "hotel": P("hotel", "Khách sạn: mất cân bằng khi cách Kijun từ (ATR)", "float", _D["hotel"], 0.5, 15, 0.5, advanced=True),
    "hotel_bars": P("hotel_bars", "Khách sạn: tìm trong (phiên)", default=_D["hotel_bars"], min=2, max=60, advanced=True),
    "strong": P("strong", "Xu hướng mạnh: ao sen cách mây từ (ATR)", "float", _D["strong"], 0.1, 15, 0.1, advanced=True),
    "room": P("room", "Dư địa: kháng cự cách từ (ATR)", "float", _D["room"], 0.5, 20, 0.5, advanced=True),
}


def _tune(*keys):
    return [TUNE[k] for k in keys]


def tune_of(p):
    """Ngưỡng tùy chỉnh trong tham số tiêu chí -> tham số của ichimoku_tp (chỉ những ô khác mặc định; None nếu không có)."""
    out = {}
    for k in TUNE:
        if k in p:
            v = (p[k] == "yes") if k == "roof" else p[k]
            if v != _D[k]:
                out[k] = v
    return out or None


def chikou_text(snap):
    b = snap["blocker"]
    if not b:
        return "Chikou thoáng"
    where = vn(b["low"]) if b["low"] == b["high"] else f"{vn(b['low'])}–{vn(b['high'])}"
    return f"Chikou bị {b['kind']} {where} chặn"


def roof_text(snap):
    """Chiến lược theo đà đã đạt nhưng bị bỏ vì còn dao găm phía trên giá (bước 4), hoặc chuỗi rỗng."""
    r = snap.get("roof")
    if not r:
        return ""
    return f"bỏ {', '.join(itp.NAMES[s] for s in r['sids'])} vì {r['src']} {vn(r['price'])} phía trên"


ITP_BARS = lambda p: itp.MIN_BARS + 25  # noqa: E731  dao găm 129 ở vị trí Chikou cần 155 nến, thêm chỗ cho Chikou vượt mây


@criterion("ichimoku_tp", "technical", "itp", "Ichimoku Trịnh Phát: 5 chiến lược mua",
           "Theo tài liệu ITP (bộ số 9 – 17 – 26 – 26 – 65 – 129): mua tại dao găm (rơi ≥ 5 ATR về chạm dao găm phẳng ≥ 5 phiên), "
           "song kiếm hợp bích (Tenkan trùng Kijun, giá phá đỉnh gần nhất), vượt mây (Chikou vượt lên trên mây và ao sen), breakout "
           "(2 kiếm trùng suốt nền, phá đỉnh, Chikou trên mây), cường độ yếu (2 kiếm cách ≥ 2 ATR, chạm dao găm phẳng hoặc mây dày, "
           "chờ một tín hiệu đảo chiều). Song kiếm, vượt mây, breakout chỉ tính khi giá đã trên cả hai dao găm (không còn dao găm "
           "kháng cự). Chikou thoáng: trong 1 ATR phía trên Chikou không có mây / ao sen dày, dao găm phẳng. Trang Tín hiệu dùng tiêu "
           "chí này với ngưỡng mặc định; các ngưỡng chỉnh được ở mục Tùy chỉnh ngưỡng.",
           [P("strategy", "Chiến lược", "choice", "any", options=ICHI_CHOICES),
            P("gate", "Chikou thoáng", "choice", "yes", options=[("yes", "Bắt buộc"), ("no", "Không xét")])]
           + _tune("near", "far", "flat", "thick", "touch", "drop", "base_min", "roof", "confirm_dagger", "confirm_weak", "reach",
                   "ahead"),
           bars=ITP_BARS, unit="chiến lược")
def _ichimoku_tp(s, f, p, ctx):
    snap = ichi_snapshot(s, tune_of(p))
    if snap is None:
        return None, None, "Chưa đủ nến"
    hits = [k for k, _ in itp.STRATEGIES if k in snap["hits"] and p["strategy"] in ("any", k)]
    names = ", ".join(itp.NAMES[k] for k in hits) or "Chưa đạt chiến lược nào"
    text = "; ".join(x for x in (names, chikou_text(snap), roof_text(snap)) if x)
    return bool(hits) and (snap["clear"] or p["gate"] == "no"), len(hits), text


# ---------- Ichimoku Trịnh Phát: các phần còn lại của tài liệu (thêm 28/12/2026) ----------
# Chiều bán của 5 chiến lược, 5 bước (xu hướng, trạng thái, khả năng, hỗ trợ - kháng cự), Khách sạn, định thời gian, đa khung.
# Luật ở services/ichimoku_tp.py (phần cuối file); ở đây chỉ chọn trạng thái và viết câu giải thích.
def _itp_p(p):
    return itp.params_of(tune_of(p))


def _atr_text(x, signed=True):
    x = round(x, 1) + 0.0  # −0,02 -> 0,0 (không hiện "-0,0")
    return f"{pct(x, 1, signed).rstrip('%')} ATR"


def _sell_text(k, h):
    if k == "dagger":
        return f"Chạm kháng cự {h['resistance_src']} {vn(h['resistance'])}"
    if k == "swords":
        return f"Song kiếm giảm: thủng đáy {vn(h['trough'])} ({h['trough_ago']} phiên trước)"
    if k == "cloud":
        return f"Chikou chui xuống dưới mây và ao sen ({ago(h['ago'])})"
    if k == "breakdown":
        return "Breakdown" + (" mạnh (dao găm 65 sát Kijun)" if h["strong"] else "") + f": thủng đáy nền {vn(h['trough'])}"
    return f"Cường độ yếu phía tăng (2 kiếm cách {_atr_text(h['swords_gap'])}), chạm {h['resistance_src']} {vn(h['resistance'])}"


@criterion("itp_sell", "technical", "itp", "Ichimoku Trịnh Phát: 5 chiến lược bán",
           "Chiều bán của 5 chiến lược mua bán trong tài liệu: chạm kháng cự dao găm phẳng (đóng cửa không vượt), song kiếm giảm "
           "(2 kiếm chập rồi giá thủng đáy gần nhất, kiếm hướng xuống), chui mây (Chikou xuống dưới mây và ao sen), breakdown (2 kiếm "
           "chập suốt nền rồi thủng đáy, Chikou dưới mây), cường độ yếu phía tăng (2 kiếm xa nhau, giá chạm kháng cự mạnh). Dùng để "
           "loại mã xấu hoặc tìm điểm thoát.",
           [P("strategy", "Chiến lược", "choice", "any", options=[("any", "Bất kỳ chiến lược nào")] + list(itp.SELLS)), _within(3)]
           + _tune("near", "far", "flat", "thick", "touch", "base_min"),
           bars=ITP_BARS, unit="chiến lược")
def _itp_sell(s, f, p, ctx):
    hits = itp.evaluate_sell(itp_frame(s), params={**(tune_of(p) or {}), "within": p["within"]})
    if hits is None:
        return None, None, "Chưa đủ nến"
    got = [k for k, _ in itp.SELLS if k in hits and p["strategy"] in ("any", k)]
    if not got:
        return False, 0, "Chưa có tín hiệu bán"
    return True, len(got), "; ".join(_sell_text(k, hits[k]) for k in got)


def _itp_steps(s, p):
    fr = itp_frame(s)
    return fr, itp.steps(fr, fr.n - 1, _itp_p(p))


TREND_STATES = [("up", "Xu hướng tăng (ao sen trên mây)"), ("strong_up", "Tăng mạnh (ao sen cách xa mây)"),
                ("down", "Xu hướng giảm (ao sen dưới mây)"), ("strong_down", "Giảm mạnh (ao sen cách xa mây)"),
                ("none", "Không xu hướng (ao sen chạm mây)"), ("turn_up", "Vừa chuyển giao sang tăng"),
                ("turn_down", "Vừa chuyển giao sang giảm")]


@criterion("itp_trend", "technical", "itp", "Ichimoku TP bước 1: xu hướng",
           "So ao sen (vùng giữa Tenkan 9 và Kijun 17) với mây: ao sen trên mây là xu hướng tăng, dưới mây là giảm, chạm mây là không "
           "xu hướng; càng xa càng mạnh (tài liệu trang 31 – 36, 105, 106). Chuyển giao: trong N phiên gần nhất xu hướng vừa đổi sang.",
           [P("state", "Điều kiện", "choice", "up", options=TREND_STATES), _within(5)] + _tune("strong", "near"),
           bars=ITP_BARS, unit="ATR")
def _itp_trend(s, f, p, ctx):
    fr, st = _itp_steps(s, p)
    if st is None:
        return None, None, "Chưa đủ nến"
    way, gap, state = st["trend"], st["trend_gap"], p["state"]
    signed = gap if way == "tăng" else -gap
    text = (f"Ao sen {'trên' if way == 'tăng' else 'dưới'} mây, cách {_atr_text(gap, False)}" + (" (mạnh)" if st["strong"] else "")
            if way != "không rõ" else "Ao sen chạm mây: không xu hướng")
    if state in ("turn_up", "turn_down"):
        want = "tăng" if state == "turn_up" else "giảm"
        q = _itp_p(p)
        if way != want:
            return False, signed, text
        back = next((k for k in range(1, p["within"] + 1)
                     if (old := itp.trend(fr, fr.n - 1 - k, q)) and old["trend"] != want), None)
        return back is not None, signed, (f"{text}; chuyển sang {want} ở {ago(back - 1)}" if back is not None
                                          else f"{text}; đã {want} hơn {p['within']} phiên")
    ok = {"up": way == "tăng", "strong_up": way == "tăng" and st["strong"], "down": way == "giảm",
          "strong_down": way == "giảm" and st["strong"], "none": way == "không rõ"}[state]
    return ok, signed, text


STATE_STATES = [("up", "Trạng thái tăng (Tenkan trên Kijun)"), ("down", "Trạng thái giảm (Tenkan dưới Kijun)"),
                ("flat", "Tích lũy: 2 kiếm chập (cường độ mạnh)"), ("mid", "Cường độ vừa"),
                ("weak_up", "Cường độ yếu phía tăng (Tenkan trên, xa Kijun)"),
                ("weak_down", "Cường độ yếu phía giảm (Tenkan dưới, xa Kijun)")]


@criterion("itp_state", "technical", "itp", "Ichimoku TP bước 2: trạng thái, cường độ",
           "Hình thái 2 kiếm (tài liệu trang 48 – 52, 107, 108): Tenkan trên Kijun là trạng thái tăng, dưới là giảm, chập vào nhau "
           "là tích lũy. 2 kiếm gần nhau là cường độ mạnh (sắp chạy), xa nhau là cường độ yếu (đi nhanh nhưng thiếu bền, dễ điều chỉnh).",
           [P("state", "Điều kiện", "choice", "flat", options=STATE_STATES)] + _tune("near", "far"),
           bars=ITP_BARS, unit="ATR")
def _itp_state(s, f, p, ctx):
    fr, st = _itp_steps(s, p)
    if st is None:
        return None, None, "Chưa đủ nến"
    g = st["swords_gap"]
    text = f"Trạng thái {st['state']}, cường độ {st['power']} (Tenkan − Kijun = {_atr_text(g)})"
    ok = {"up": g > 0, "down": g < 0, "flat": st["state"] == "tích lũy", "mid": st["power"] == "vừa",
          "weak_up": st["power"] == "yếu" and g > 0, "weak_down": st["power"] == "yếu" and g < 0}[p["state"]]
    return ok, g, text


HOTEL_STATES = [("up_kijun", "TH1 điều chỉnh: giá về chạm Kijun (điểm mua khách sạn)"),
                ("up_return", "TH1 điều chỉnh: giá qua Tenkan, đang về Kijun"),
                ("up_stretch", "TH1: tăng xa Kijun, dự báo sắp điều chỉnh"),
                ("down_kijun", "TH2 hồi phục: giá hồi chạm Kijun (điểm bán)"),
                ("down_return", "TH2 hồi phục: giá qua Tenkan, đang hồi về Kijun"),
                ("down_stretch", "TH2: giảm xa Kijun, dự báo sắp hồi phục")]
HOTEL_WORDS = {"stretch": "đang xa Kijun", "return": "đang về Kijun", "kijun": "đã về chạm Kijun", None: "chưa mất cân bằng"}


@criterion("itp_hotel", "technical", "itp", "Ichimoku TP: Khách sạn (điều chỉnh / hồi phục về Kijun)",
           "Khách sạn (tài liệu trang 53 – 57, 109, 110): sau một đợt tăng (giảm) giá đi xa Kijun là mất cân bằng; giá có xu hướng đi "
           "ngược về Kijun để cân bằng rồi tiếp tục xu hướng cũ. TH1 điều chỉnh: Tenkan trên Kijun, giá rơi qua Tenkan về Kijun. TH2 "
           "hồi phục: Tenkan dưới Kijun, giá nhích qua Tenkan về Kijun. Mất cân bằng = giá đóng cửa cách Kijun từ X ATR trong N phiên "
           "gần nhất (ngưỡng do Claude chọn, tài liệu không ghi số).",
           [P("state", "Điều kiện", "choice", "up_kijun", options=HOTEL_STATES)] + _tune("hotel", "hotel_bars", "touch"),
           bars=ITP_BARS, unit="ATR")
def _itp_hotel(s, f, p, ctx):
    fr = itp_frame(s)
    if not fr.ready(fr.n - 1):
        return None, None, "Chưa đủ nến"
    h = itp.hotel(fr, fr.n - 1, _itp_p(p))
    if h is None:
        return False, None, "2 kiếm chập hoặc Kijun đi ngược xu hướng: không xét khách sạn"
    case, phase = p["state"].split("_")
    head = "TH1 (Tenkan trên Kijun)" if h["case"] == "up" else "TH2 (Tenkan dưới Kijun)"
    text = (f"{head}: {HOTEL_WORDS[h['phase']]}; giá cách Kijun {vn(h['kijun'])} {_atr_text(h['gap'])}, "
            f"xa nhất {_atr_text(h['peak'])} trong {p['hotel_bars']} phiên")
    return h["case"] == case and h["phase"] == phase, h["gap"], text


CHIKOU_STATES = [("above", "Chikou trên mây và ao sen"), ("below", "Chikou dưới mây và ao sen"),
                 ("inside", "Chikou trong mây / ao sen"), ("clear", "Chikou thoáng (không vật cản phía trên)"),
                 ("blocked", "Chikou bị chặn (mây / ao sen dày, dao găm phẳng phía trên)"),
                 ("thin_ahead", "Chikou sắp gặp chỗ mây / ao sen mỏng (dễ xuyên)"),
                 ("dagger_support", "Chikou được dao găm phẳng đỡ ngay dưới"),
                 ("dagger_resist", "Chikou bị dao găm phẳng cản ngay trên")]


@criterion("itp_chikou", "technical", "itp", "Ichimoku TP bước 3: khả năng (Chikou)",
           "Chikou là giá đóng cửa đặt lùi 26 phiên, \"chìa khóa vạn năng\" (tài liệu trang 38 – 46, 111): so với mây, ao sen, dao "
           "găm ở chỗ nó đang nằm. Mây / ao sen dày, dao găm phẳng là hỗ trợ - kháng cự mạnh của Chikou; Chikou rất dễ xuyên chỗ mây / "
           "ao sen mỏng (tài liệu ghi 90%). Chỗ mỏng: cả mây và ao sen dày dưới X ATR trong các vị trí Chikou sắp đi qua.",
           [P("state", "Điều kiện", "choice", "clear", options=CHIKOU_STATES)] + _tune("reach", "ahead", "thick", "flat"),
           bars=ITP_BARS)
def _itp_chikou(s, f, p, ctx):
    fr, st = _itp_steps(s, p)
    if st is None:
        return None, None, "Chưa đủ nến"
    q, i = _itp_p(p), fr.n - 1
    c, a, j = fr.c[i], fr.atr[i], i - itp.SHIFT
    base = f"Chikou {vn(c)} {st['chikou']} mây và ao sen 26 phiên trước"
    state = p["state"]
    if state in ("above", "below", "inside"):
        return st["chikou"] == {"above": "trên", "below": "dưới", "inside": "trong"}[state], None, base
    if state in ("clear", "blocked"):
        snap = {"blocker": st["blocker"]}
        return st["clear"] == (state == "clear"), None, f"{base}; {chikou_text(snap)}"
    if state == "thin_ahead":
        if c > fr.chikou_top(j):
            return False, None, f"{base}: đã vượt"
        for k in range(min(q["ahead"], i - j) + 1):
            cl, pd = fr.cloud(j + k), fr.pond(j + k)
            if not cl or not pd:
                continue
            thin = cl[1] - cl[0] < q["thick"] * a and pd[1] - pd[0] < q["thick"] * a
            if thin and max(cl[1], pd[1]) - c <= q["reach"] * a:
                return True, k, f"{base}; sau {k} vị trí mây và ao sen chỉ dày dưới {vn(q['thick'], 1)} ATR, đỉnh {vn(max(cl[1], pd[1]))}"
        return False, None, f"{base}; không có chỗ mỏng trong {q['ahead']} vị trí tới"
    below = state == "dagger_support"
    for n in itp.DAGGERS:
        v = fr.dg[n][j]
        if v is None or itp.flat_len(fr.dg[n], j) < q["flat"]:
            continue
        if (v <= c <= v + q["reach"] * a) if below else (c < v <= c + q["reach"] * a):
            return True, n, f"{base}; dao găm {n} phẳng {vn(v)} {'ngay dưới' if below else 'ngay trên'} Chikou"
    return False, None, f"{base}; không có dao găm phẳng {'ngay dưới' if below else 'ngay trên'} trong {vn(q['reach'], 1)} ATR"


LEVEL_STATES = [("at_support", "Giá chạm hỗ trợ Ichimoku rồi đóng cửa trên"),
                ("at_strong_support", "Chạm hỗ trợ mạnh (dao găm / Kijun phẳng, mây dày)"),
                ("at_resistance", "Giá chạm kháng cự rồi đóng cửa dưới"),
                ("room_up", "Còn dư địa: kháng cự gần nhất cách xa"), ("near_resistance", "Sát kháng cự gần nhất"),
                ("above_all", "Giá trên mọi mốc (không còn kháng cự Ichimoku)"), ("below_all", "Giá dưới mọi mốc")]


def _level_text(x, c, a, word):
    return f"{word} {x[1]} {vn(x[0])} ({_atr_text((x[0] - c) / a)})" if x else f"không có {word.lower()} Ichimoku"


@criterion("itp_level", "technical", "itp", "Ichimoku TP bước 4: hỗ trợ - kháng cự",
           "Mốc của giá theo tài liệu (trang 37 – 47, 112): dao găm 65, 129 (phẳng là mạnh), Kijun (đi ngang là mạnh), đỉnh và đáy mây "
           "(dày là mạnh). Hỗ trợ = mốc gần nhất dưới giá, kháng cự = mốc gần nhất trên giá. Chạm: giá thấp (cao) cách mốc tối đa X "
           "ATR mà đóng cửa không thủng (không vượt).",
           [P("state", "Điều kiện", "choice", "at_support", options=LEVEL_STATES)] + _tune("room", "touch", "flat", "thick"),
           bars=ITP_BARS, unit="ATR")
def _itp_level(s, f, p, ctx):
    fr, st = _itp_steps(s, p)
    if st is None:
        return None, None, "Chưa đủ nến"
    q, i = _itp_p(p), fr.n - 1
    c, a, lo, hi = fr.c[i], fr.atr[i], fr.l[i], fr.h[i]
    sup, res = st["support"], st["resistance"]
    room = (res[0] - c) / a if res else None
    text = f"{_level_text(sup, c, a, 'HT')}; {_level_text(res, c, a, 'KC')}"
    lv = itp.levels(fr, i, q)
    state = p["state"]
    if state in ("at_support", "at_strong_support"):
        hits = [x for x in lv if lo <= x[0] + q["touch"] * a and c >= x[0] and (x[2] or state == "at_support")]
        if not hits:
            return False, room, text
        x = max(hits)
        return True, room, f"Chạm {x[1]} {vn(x[0])}, đóng cửa {vn(c)}; {_level_text(res, c, a, 'KC')}"
    if state == "at_resistance":
        hits = [x for x in lv if hi >= x[0] - q["touch"] * a and c <= x[0]]
        if not hits:
            return False, room, text
        x = min(hits)
        return True, room, f"Chạm {x[1]} {vn(x[0])}, đóng cửa {vn(c)} chưa vượt"
    ok = {"room_up": res is None or room >= q["room"], "near_resistance": res is not None and room < q["room"],
          "above_all": res is None, "below_all": sup is None}[state]
    return ok, room, text


@criterion("itp_steps", "technical", "itp", "Ichimoku TP: 5 bước đồng thuận",
           "Đếm số bước thuận chiều trong 5 bước làm chủ công cụ (tài liệu trang 103 – 114). Chiều tăng: 1 ao sen trên mây, 2 Tenkan "
           "trên Kijun, 3 Chikou trên mây và ao sen, thoáng, 4 giá trên cả hai dao găm và trên Kijun. Chiều giảm ngược lại (Chikou "
           "dưới, giá dưới cả hai dao găm và Kijun). Bước 5 là hành động: thêm tiêu chí 5 chiến lược mua / bán.",
           [P("direction", "Chiều", "choice", "bull", options=[("bull", "tăng"), ("bear", "giảm")]),
            P("min", "Đạt ít nhất (bước)", default=4, min=1, max=4)] + _tune("near", "far", "strong", "reach", "ahead", "thick", "flat"),
           bars=ITP_BARS, unit="bước")
def _itp_steps_crit(s, f, p, ctx):
    fr, st = _itp_steps(s, p)
    if st is None:
        return None, None, "Chưa đủ nến"
    flags = st["bull"] if p["direction"] == "bull" else st["bear"]
    up = p["direction"] == "bull"
    words = [f"xu hướng {st['trend']}" + (" mạnh" if st["strong"] else ""),
             f"trạng thái {st['state']}, cường độ {st['power']}",
             f"Chikou {st['chikou']} mây" + ("" if not up else (", thoáng" if st["clear"] else ", bị chặn")),
             f"{st['daggers_above']} dao găm phía trên, giá {'trên' if fr.c[-1] > fr.kj[-1] else 'dưới'} Kijun"]
    n = sum(flags)
    return n >= p["min"], n, " · ".join(f"{k + 1} {w} {'✓' if ok else '✗'}" for k, (w, ok) in enumerate(zip(words, flags)))


TIMING_STATES = [("kijun_up", "Kijun sắp đi lên"), ("kijun_down", "Kijun sắp đi xuống"), ("tenkan_up", "Tenkan sắp đi lên"),
                 ("tenkan_down", "Tenkan sắp đi xuống"), ("dagger_up", "Dao găm 65 hoặc 129 sắp đi lên"),
                 ("dagger_down", "Dao găm 65 hoặc 129 sắp đi xuống"), ("dagger_flat", "Cả hai dao găm còn phẳng suốt tầm xét"),
                 ("swords_merge", "2 kiếm sắp chập vào nhau (song kiếm)"), ("tk_cross_up", "Tenkan sắp cắt lên Kijun"),
                 ("tk_cross_down", "Tenkan sắp cắt xuống Kijun")]
LINE_NAMES = {"tenkan": "Tenkan", "kijun": "Kijun", "dg65": "dao găm 65", "dg129": "dao găm 129"}


@criterion("itp_timing", "technical", "itp", "Ichimoku TP: định thời gian (điểm gãy tương lai)",
           "Tenkan, Kijun, dao găm là (cao nhất + thấp nhất) ÷ 2 của 9, 17, 65, 129 phiên nên đổi hướng khi đỉnh / đáy cũ rơi khỏi cửa "
           "sổ: biết trước được \"điểm gãy tương lai\" của 2 kiếm, 2 dao găm (tài liệu trang 58 – 66). Tính với giả định giá đứng yên "
           "ở giá đóng cửa hiện tại trong N phiên tới, như đường dự phóng của Ichimoku dự phóng; giá chạy mạnh thì đường đổi sớm hơn.",
           [P("state", "Điều kiện", "choice", "kijun_up", options=TIMING_STATES),
            P("horizon", "Trong N phiên tới", default=5, min=1, max=26)] + _tune("near"),
           bars=lambda p: max(itp.DAGGERS) + 1, unit="phiên")
def _itp_timing(s, f, p, ctx):
    fr = itp_frame(s)
    a = fr.atr[-1]
    if not a or len(s) < max(itp.DAGGERS):
        return None, None, "Chưa đủ nến"
    tm, state, hz = itp.timing(fr, p["horizon"]), p["state"], p["horizon"]

    def line_text(name):
        x = tm[name]
        if x["turn"] is None:
            return f"{LINE_NAMES[name]} {vn(x['now'])} giữ nguyên {hz} phiên tới"
        return (f"{LINE_NAMES[name]} {vn(x['now'])} {'lên' if x['dir'] > 0 else 'xuống'} {vn(x['path'][x['turn'] - 1])} "
                f"sau {x['turn']} phiên")
    if state in ("kijun_up", "kijun_down", "tenkan_up", "tenkan_down"):
        name, way = state.split("_")
        x = tm[name]
        return x["dir"] == (1 if way == "up" else -1), x["turn"], line_text(name)
    if state in ("dagger_up", "dagger_down", "dagger_flat"):
        text = "; ".join(line_text(n) for n in ("dg65", "dg129"))
        if state == "dagger_flat":
            return all(tm[n]["turn"] is None for n in ("dg65", "dg129")), hz, text
        want = 1 if state == "dagger_up" else -1
        turns = [tm[n]["turn"] for n in ("dg65", "dg129") if tm[n]["dir"] == want]
        return bool(turns), min(turns) if turns else None, text
    tk, kj = tm["tenkan"], tm["kijun"]
    d0 = tk["now"] - kj["now"]
    diffs = [None if x is None or y is None else x - y for x, y in zip(tk["path"], kj["path"])]
    if state == "swords_merge":
        tol = p["near"] * a + 1e-9
        if abs(d0) <= tol:
            return False, 0, f"2 kiếm đã chập (Tenkan {vn(tk['now'])}, Kijun {vn(kj['now'])})"
        k = next((k for k, d in enumerate(diffs, 1) if d is not None and abs(d) <= tol), None)
        return k is not None, k, (f"2 kiếm chập sau {k} phiên ở {vn(tk['path'][k - 1])}" if k is not None
                                  else f"2 kiếm chưa chập trong {hz} phiên tới (cách {_atr_text(d0 / a)})")
    up = state == "tk_cross_up"
    if (d0 > 0) if up else (d0 < 0):
        return False, 0, f"Tenkan đã {'trên' if up else 'dưới'} Kijun"
    k = next((k for k, d in enumerate(diffs, 1) if d is not None and ((d > 0) if up else (d < 0))), None)
    return k is not None, k, (f"Tenkan cắt {'lên' if up else 'xuống'} Kijun sau {k} phiên" if k is not None
                              else f"Tenkan chưa cắt {'lên' if up else 'xuống'} Kijun trong {hz} phiên tới")


WEEK_STATES = [("trend_up", "Xu hướng tuần tăng (ao sen trên mây)"), ("trend_down", "Xu hướng tuần giảm"),
               ("above_cloud", "Giá trên mây tuần"), ("below_cloud", "Giá dưới mây tuần"),
               ("tk_above", "Tenkan tuần trên Kijun tuần"), ("tk_below", "Tenkan tuần dưới Kijun tuần"),
               ("above_kijun", "Giá trên Kijun tuần"), ("cloud_ahead_green", "Mây tuần phía trước xanh")]
WEEK_MIN = itp.SENKOU + itp.SHIFT  # nến tuần để có mây ở tuần hiện tại (Senkou B 26 tuần dịch 26 tuần)


@criterion("itp_weekly", "technical", "itp", "Ichimoku TP đa khung: khung tuần",
           "Ichimoku Trịnh Phát (9 – 17 – 26 – 26) trên nến tuần gộp từ nến ngày (tuần đang chạy tính tới phiên mới nhất). Tài liệu "
           "dạy xem đa khung thời gian: thuận xu hướng tuần thì lệnh ngày bền hơn. Cần khoảng 52 tuần nến; dao găm và Chikou khung "
           "tuần cần nhiều năm nến nên chưa xét.",
           [P("state", "Điều kiện", "choice", "trend_up", options=WEEK_STATES)],
           bars=lambda p: WEEK_MIN * 5 + 5)
def _itp_weekly(s, f, p, ctx):
    def build():
        w = itp.weekly(s.tuples(len(s)))
        h, l, c = [x[2] for x in w], [x[3] for x in w], [x[4] for x in w]
        tk, kj, sa, sb = ind.ichimoku(h, l, itp.TENKAN, itp.KIJUN, itp.SENKOU, itp.SHIFT)
        b_now = ind.midpoint(h, l, itp.SENKOU)
        return c, tk, kj, sa, sb, b_now
    c, tk, kj, sa, sb, b_now = s.calc("itp_weekly", build)
    if len(c) < WEEK_MIN or None in (_last(sa), _last(sb), _last(tk), _last(kj), _last(b_now)):
        return None, None, f"Chưa đủ nến tuần (có {len(c)}, cần {WEEK_MIN})"
    x, t, k = c[-1], tk[-1], kj[-1]
    top, bot = max(sa[-1], sb[-1]), min(sa[-1], sb[-1])
    pond_lo, pond_hi = min(t, k), max(t, k)
    a_now = (t + k) / 2
    trend = "tăng" if pond_lo > top else "giảm" if pond_hi < bot else "không rõ"
    text = f"Tuần: giá {vn(x)}, mây {vn(bot)}–{vn(top)}, Tenkan {vn(t)}, Kijun {vn(k)} (xu hướng {trend})"
    ok = {"trend_up": trend == "tăng", "trend_down": trend == "giảm", "above_cloud": x > top, "below_cloud": x < bot,
          "tk_above": t > k, "tk_below": t < k, "above_kijun": x > k, "cloud_ahead_green": a_now > b_now[-1]}[p["state"]]
    return ok, (x / top - 1) * 100, text


# ---------- Bổ sung 26/12/2026: đủ tín hiệu của mọi chỉ báo trong các nhóm chỉ báo của biểu đồ ----------
# Người dùng yêu cầu: "bổ sung tất cả các tín hiệu lọc về các chỉ báo ở trong các nhóm chỉ báo mà tôi đã cài đặt". Bảng chỉ báo
# -> tiêu chí ở INDICATORS cuối file (trang Bộ lọc dựng tab "Nhóm chỉ báo" từ đó).
@criterion("macd_zero", "technical", "momentum", "MACD cắt đường 0",
           "Đường MACD cắt lên 0 (EMA nhanh vượt EMA chậm, xu hướng tăng được xác nhận) hoặc cắt xuống 0, trong số phiên gần nhất.",
           MACD_PARAMS + [P("direction", "Chiều cắt", "choice", "up", options=DIRS), _within(3)],
           bars=lambda p: p["slow"] * 4 + p["within"], unit="phiên")
def _macd_zero(s, f, p, ctx):
    line, _, _ = _macd(s, p)
    k = ind.crossed_within(line, 0, p["within"], p["direction"] == "up")
    word = "lên" if p["direction"] == "up" else "xuống"
    return (k is not None), k, (f"MACD cắt {word} 0 ({ago(k)})" if k is not None else f"MACD {vn(_last(line), 0)}, chưa cắt {word} 0")


DIV_SOURCES = [("rsi", "RSI 14"), ("mfi", "MFI 14"), ("macd", "MACD 12-26-9")]
PIVOT_SIDE = 3  # đỉnh / đáy xoay: cao / thấp hơn 3 nến mỗi bên (như Price Action của trợ lý)


def _pivot_idx(values, low=True, side=PIVOT_SIDE, start=0):
    """Chỉ số các đáy (low=True) hoặc đỉnh xoay từ `start`, đã đủ `side` nến bên phải."""
    out = []
    for i in range(max(start, side), len(values) - side):
        v = values[i]
        left, right = values[i - side:i], values[i + 1:i + side + 1]
        if (low and v < min(left) and v <= min(right)) or (not low and v > max(left) and v >= max(right)):
            out.append(i)
    return out


@criterion("divergence", "technical", "momentum", "Phân kỳ giá – chỉ báo",
           "Phân kỳ dương: hai đáy xoay gần nhất của giá, đáy sau thấp hơn, nhưng chỉ báo ở đáy sau cao hơn (lực bán yếu dần). "
           "Phân kỳ âm: đỉnh sau của giá cao hơn, chỉ báo thấp hơn. Đáy / đỉnh xoay cần 3 nến mỗi bên nên phát hiện trễ 3 phiên.",
           [P("source", "Chỉ báo", "choice", "rsi", options=DIV_SOURCES),
            P("direction", "Loại", "choice", "bull", options=[("bull", "phân kỳ dương (đáy)"), ("bear", "phân kỳ âm (đỉnh)")]),
            P("lookback", "Tìm trong N phiên", default=60, min=15, max=200), _within(10)],
           bars=lambda p: max(p["lookback"], 60), unit="điểm")
def _divergence(s, f, p, ctx):
    src = p["source"]
    if src == "rsi":
        line = _rsi(s, 14)
    elif src == "mfi":
        line = s.calc(("mfi", 14), lambda: ind.mfi(s.h, s.l, s.c, s.v_est, 14))
    else:
        line = _macd(s, {"fast": 12, "slow": 26, "signal": 9})[0]
    bull = p["direction"] == "bull"
    price = s.l if bull else s.h
    start = len(s) - p["lookback"]
    piv = [i for i in _pivot_idx(list(price), bull, start=start) if line[i] is not None]
    name = dict(DIV_SOURCES)[src]
    if len(piv) < 2:
        return False, None, f"Chưa có hai {'đáy' if bull else 'đỉnh'} xoay trong {p['lookback']} phiên"
    i1, i2 = piv[-2], piv[-1]
    ago2 = len(s) - 1 - i2
    p1, p2, v1, v2 = price[i1], price[i2], line[i1], line[i2]
    found = (p2 < p1 and v2 > v1) if bull else (p2 > p1 and v2 < v1)
    word = "dương" if bull else "âm"
    text = (f"{'Đáy' if bull else 'Đỉnh'} giá {vn(p1)} → {vn(p2)}, {name} {vn(v1, 1)} → {vn(v2, 1)} ({ago(ago2)})")
    if found and ago2 > p["within"] + PIVOT_SIDE:
        return False, v2 - v1, f"Phân kỳ {word} đã cũ: {text}"
    return found, v2 - v1, (f"Phân kỳ {word}: {text}" if found else f"Không phân kỳ {word}: {text}")


@criterion("bb_percent", "technical", "volatility", "Bollinger %B",
           "%B = (giá − dải dưới) ÷ (dải trên − dải dưới) × 100: 0 là dải dưới, 50 dải giữa, 100 dải trên; dưới 0 / trên 100 là "
           "đóng cửa ngoài dải.",
           [P("period", "Số phiên", default=20, min=5, max=100), P("mult", "Hệ số độ lệch", "float", 2, 0.5, 4, 0.1),
            P("min", "Từ (%)", "float", None, -100, 200, 5, optional=True), P("max", "Đến (%)", "float", 20, -100, 200, 5, optional=True)],
           bars=lambda p: p["period"] + 1, unit="%")
def _bb_percent(s, f, p, ctx):
    mid, up, lo = _bb(s, p["period"], p["mult"])
    if _last(mid) is None or up[-1] == lo[-1]:
        return None, None, "Chưa đủ nến"
    b = (s.c[-1] - lo[-1]) / (up[-1] - lo[-1]) * 100
    return _rng(b, p["min"], p["max"]), b, f"%B = {vn(b, 1)}"


@criterion("bb_expand", "technical", "volatility", "Bollinger Bands mở rộng",
           "Độ rộng dải (trên − dưới) ÷ giữa tăng ít nhất X% so với K phiên trước: biến động bung ra sau giai đoạn nén. Chọn thêm "
           "chiều để chỉ lấy dải mở khi giá đóng cửa trên (hoặc dưới) dải giữa.",
           [P("period", "Số phiên BB", default=20, min=5, max=100), P("mult", "Hệ số độ lệch", "float", 2, 0.5, 4, 0.1),
            P("k", "So với K phiên trước", default=5, min=1, max=30), P("min", "Tăng ít nhất (%)", "float", 30, 5, 500, 5),
            P("direction", "Giá", "choice", "up", options=[("up", "trên dải giữa"), ("down", "dưới dải giữa"), ("any", "bất kỳ")])],
           bars=lambda p: p["period"] + p["k"] + 1, unit="%")
def _bb_expand(s, f, p, ctx):
    mid, up, lo = _bb(s, p["period"], p["mult"])
    m0, m1 = _last(mid), _last(mid, p["k"])
    if not m0 or not m1:
        return None, None, "Chưa đủ nến"
    w0, w1 = (up[-1] - lo[-1]) / m0 * 100, (up[-1 - p["k"]] - lo[-1 - p["k"]]) / m1 * 100
    grow = (w0 / w1 - 1) * 100 if w1 else None
    if grow is None:
        return None, None, "Dải băng phẳng"
    side = {"up": s.c[-1] > m0, "down": s.c[-1] < m0, "any": True}[p["direction"]]
    return grow >= p["min"] and side, grow, f"Độ rộng dải {vn(w1, 1)}% → {vn(w0, 1)}% ({pct(grow, 0)} sau {p['k']} phiên)"


VP_STATES = [("above_poc", "Giá trên POC"), ("below_poc", "Giá dưới POC"), ("in_value", "Trong vùng giá trị (VAL–VAH)"),
             ("above_vah", "Trên vùng giá trị (trên VAH)"), ("below_val", "Dưới vùng giá trị (dưới VAL)"),
             ("near_poc", "Sát POC (trong 0,5 ATR)"), ("cross_poc_up", "Vừa vượt lên POC"), ("cross_vah_up", "Vừa vượt lên VAH")]


@criterion("vpvr", "technical", "volume_profile", "VPVR: giá so với POC, vùng giá trị",
           "Hồ sơ khối lượng N phiên gần nhất, chia KL mỗi phiên đều theo đoạn đỉnh–đáy vào các hàng giá như VPVR của biểu đồ: "
           "POC là hàng KL lớn nhất, vùng giá trị (VAL–VAH) chứa 70% khối lượng. Trên POC / VAH là phe mua làm chủ vùng giao dịch "
           "nhiều; dưới là phe bán.",
           [P("state", "Điều kiện", "choice", "above_poc", options=VP_STATES),
            P("bars", "Số phiên của hồ sơ", default=tl.VP_BARS, min=20, max=250), P("rows", "Số hàng giá", default=tl.VP_ROWS, min=10, max=200),
            P("va", "Vùng giá trị (% KL)", default=tl.VP_VA, min=50, max=95), _within(3)],
           bars=lambda p: p["bars"], unit="%")
def _vpvr(s, f, p, ctx):
    vp = s.calc(("vpvr", p["bars"], p["rows"], p["va"]), lambda: tl.volume_profile(s.tuples(p["bars"]), p["bars"], p["rows"], p["va"]))
    if not vp:
        return None, None, "Chưa đủ nến"
    c, poc, vah, val = s.c[-1], vp["poc"], vp["vah"], vp["val"]
    st, d = p["state"], (c / poc - 1) * 100
    text = f"Giá {vn(c)}, POC {vn(poc)}, vùng giá trị {vn(val)}–{vn(vah)}"
    if st in ("cross_poc_up", "cross_vah_up"):
        level = poc if st == "cross_poc_up" else vah
        k = ind.crossed_within(list(s.c), level, p["within"], True)
        return (k is not None), d, (f"Vượt lên {'POC' if level == poc else 'VAH'} {vn(level)} ({ago(k)})" if k is not None else text)
    if st == "near_poc":
        a = _atr14(s)
        if not a:
            return None, None, "Chưa đủ nến"
        return abs(c - poc) <= 0.5 * a, d, f"{text}; cách POC {vn(abs(c - poc) / a, 2)} ATR"
    ok = {"above_poc": c > poc, "below_poc": c < poc, "in_value": val <= c <= vah, "above_vah": c > vah, "below_val": c < val}[st]
    return ok, d, text


@criterion("adx_move", "technical", "trend", "ADX: xu hướng đang mạnh lên",
           "ADX cắt lên ngưỡng (xu hướng vừa hình thành) hoặc ADX đi lên so với K phiên trước; kèm phe áp đảo DI+ / DI−.",
           [P("period", "Số phiên", default=14, min=2, max=50),
            P("state", "Điều kiện", "choice", "cross_up", options=[("cross_up", "ADX vừa cắt lên ngưỡng"), ("rising", "ADX đi lên")]),
            P("level", "Ngưỡng", "float", 20, 5, 60, 1), P("k", "So với K phiên trước (khi đi lên)", default=3, min=1, max=20),
            P("direction", "Phe áp đảo", "choice", "up", options=[("up", "mua (DI+ > DI−)"), ("down", "bán (DI− > DI+)"), ("any", "bất kỳ")]),
            _within(3)],
           bars=lambda p: p["period"] * 6 + max(p["k"], p["within"]))
def _adx_move(s, f, p, ctx):
    dip, dim, _, adx = _dmi(s, p["period"])
    a, pl, mi = _last(adx), _last(dip), _last(dim)
    if None in (a, pl, mi):
        return None, None, "Chưa đủ nến"
    side = {"up": pl > mi, "down": mi > pl, "any": True}[p["direction"]]
    if p["state"] == "cross_up":
        k = ind.crossed_within(adx, p["level"], p["within"], True)
        head = f"ADX cắt lên {vn(p['level'])} ({ago(k)})" if k is not None else f"ADX {vn(a, 1)}, chưa cắt lên {vn(p['level'])}"
        return k is not None and side, a, f"{head}; DI+ {vn(pl, 1)}, DI− {vn(mi, 1)}"
    b = _last(adx, p["k"])
    if b is None:
        return None, None, "Chưa đủ nến"
    return a > b and a >= p["level"] and side, a - b, f"ADX {vn(b, 1)} → {vn(a, 1)} sau {p['k']} phiên; DI+ {vn(pl, 1)}, DI− {vn(mi, 1)}"


@criterion("aroon_signal", "technical", "trend", "Aroon: cắt nhau, đỉnh / đáy mới",
           "Aroon Up cắt lên Aroon Down (xu hướng tăng bắt đầu) hoặc ngược lại; Aroon Up = 100 là giá vừa lập đỉnh N phiên, "
           "Aroon Down = 100 là vừa lập đáy N phiên.",
           [P("period", "Số phiên", default=14, min=2, max=100),
            P("state", "Điều kiện", "choice", "cross_up", options=[
                ("cross_up", "Up cắt lên Down"), ("cross_down", "Up cắt xuống Down"),
                ("up_100", "Aroon Up = 100 (đỉnh mới)"), ("down_100", "Aroon Down = 100 (đáy mới)")]), _within(3)],
           bars=lambda p: p["period"] + p["within"] + 1)
def _aroon_signal(s, f, p, ctx):
    up, down = s.calc(("aroon", p["period"]), lambda: ind.aroon(s.h, s.l, p["period"]))
    u, d = _last(up), _last(down)
    if u is None:
        return None, None, "Chưa đủ nến"
    st = p["state"]
    if st in ("cross_up", "cross_down"):
        k = ind.crossed_within(up, down, p["within"], st == "cross_up")
        word = "lên" if st == "cross_up" else "xuống"
        return (k is not None), u - d, (f"Aroon Up cắt {word} Down ({ago(k)})" if k is not None else f"Aroon Up {vn(u)}, Down {vn(d)}")
    line = up if st == "up_100" else down
    hit = next((k for k in range(p["within"]) if _last(line, k) == 100), None)
    name = "Up" if st == "up_100" else "Down"
    return (hit is not None), u - d, (f"Aroon {name} = 100 ({ago(hit)})" if hit is not None else f"Aroon Up {vn(u)}, Down {vn(d)}")


@criterion("dagger", "technical", "itp", "Dao găm Ichimoku (65, 129)",
           "Dao găm của Ichimoku dự phóng: (cao nhất + thấp nhất) ÷ 2 của 65 hoặc 129 phiên. Nằm dưới giá là hỗ trợ, trên giá là "
           "kháng cự; vượt lên dao găm là phá kháng cự.",
           [P("line", "Dao găm", "choice", "both", options=[("65", "DG65"), ("129", "DG129"), ("both", "cả hai")]),
            P("state", "Điều kiện", "choice", "above", options=[
                ("above", "Giá trên dao găm"), ("below", "Giá dưới dao găm"), ("cross_up", "Giá vừa vượt lên dao găm"),
                ("cross_down", "Giá vừa thủng dao găm"), ("touch", "Giá thấp chạm dao găm, đóng cửa trên"),
                ("flat", "Dao găm đi ngang (≥ 5 phiên)")]), _within(3)],
           bars=lambda p: (129 if p["line"] != "65" else 65) + p["within"] + 1, unit="%")
def _dagger(s, f, p, ctx):
    lines = [n for n in tl.DAGGERS if p["line"] in ("both", str(n))]
    series = {n: s.calc(("dagger", n), lambda n=n: ind.midpoint(s.h, s.l, n)) for n in lines}
    if any(_last(series[n]) is None for n in lines):
        return None, None, "Chưa đủ nến"
    c, st = s.c[-1], p["state"]
    text = ", ".join(f"DG{n} {vn(series[n][-1])}" for n in lines)
    first = series[lines[0]][-1]
    d = (c / first - 1) * 100
    if st in ("above", "below"):
        ok = all((c > series[n][-1]) if st == "above" else (c < series[n][-1]) for n in lines)
        return ok, d, f"Giá {vn(c)}; {text}"
    if st in ("cross_up", "cross_down"):
        up = st == "cross_up"
        hits = [(n, k) for n in lines if (k := ind.crossed_within(list(s.c), series[n], p["within"], up)) is not None]
        if not hits:
            return False, d, f"Chưa {'vượt' if up else 'thủng'} dao găm gần đây; {text}"
        n, k = min(hits, key=lambda x: x[1])
        return True, d, f"Giá {'vượt lên' if up else 'thủng'} DG{n} {vn(series[n][-1])} ({ago(k)})"
    if st == "touch":
        a = _atr14(s)
        if not a:
            return None, None, "Chưa đủ nến"
        hits = [n for n in lines if s.l[-1] <= series[n][-1] + tl.TOUCH_ATR * a and c >= series[n][-1]]
        return bool(hits), d, (f"Chạm DG{hits[0]} {vn(series[hits[0]][-1])}, đóng cửa {vn(c)}" if hits else f"Không chạm; {text}")
    flats = []
    for n in lines:
        line, m = series[n], 0
        while m + 1 < len(line) and line[-2 - m] is not None and line[-2 - m] == line[-1]:
            m += 1
        flats.append((n, m + 1))
    ok = all(m >= FLAT_BARS for _, m in flats)
    return ok, min(m for _, m in flats), "; ".join(f"DG{n} giữ nguyên {m} phiên" for n, m in flats)


BT_STATES = [("dot", "Chấm xanh (mẫu Buy1)"), ("column", "Cột xanh (mẫu Buy2)"), ("outer_up", "Cặp ngoài đi lên (hồng tím)"),
             ("outer_down", "Cặp ngoài đi xuống (xanh)"), ("turn_up", "Cặp ngoài vừa đổi sang đi lên"),
             ("turn_down", "Cặp ngoài vừa đổi sang đi xuống"), ("squeeze", "Thắt: cặp ngoài co về gần 0"),
             ("open", "Mở: cặp ngoài tách xa 0"),
             # Thêm 28/12/2026: cách đọc người dùng chia sẻ ("thắt lại rồi bắt đầu mở ra thì dễ đảo chiều tăng", mục 17 tài liệu
             # công thức), và chấm hoặc cột xanh bất kỳ.
             ("squeeze_open", "Thắt rồi mở: vừa co về gần 0, nay cặp ngoài đổi sang đi lên"),
             ("any_mark", "Chấm hoặc cột xanh")]


@criterion("bachtuoc", "technical", "mood", "Bạch tuộc (Earth-2)",
           "Chỉ báo Bạch tuộc của nhóm Tâm lý thị trường (AFL Earth-2, 9Trading), cùng công thức với biểu đồ: các đường co về 0 là "
           "\"thắt\", tách xa 0 là \"mở\"; cặp ngoài hồng tím khi đi lên, xanh khi đi xuống; chấm xanh, cột xanh là hai mẫu giá "
           "của công thức gốc.",
           [P("state", "Điều kiện", "choice", "dot", options=BT_STATES),
            P("level", "Ngưỡng thắt / mở (độ lớn cặp ngoài)", "float", 10, 0.5, 100, 0.5), _within(3),
            P("inner", "Số phiên cặp trong", default=15, min=2, max=200), P("outer", "Số phiên cặp ngoài", default=10, min=2, max=200),
            P("trend", "Số phiên của chấm xanh", default=27, min=2, max=200),
            P("look", "Thắt rồi mở: đã thắt trong N phiên", default=10, min=2, max=60)],
           bars=lambda p: max(p["inner"], p["outer"] + 25, p["trend"] + 10) + max(p["within"], p["look"]))
def _bachtuoc(s, f, p, ctx):
    bt = s.calc(("bachtuoc", p["inner"], p["outer"], p["trend"]),
                lambda: ind.bachtuoc(s.o, s.h, s.l, s.c, p["inner"], p["outer"], p["trend"]))
    out, rising = bt["outer"], bt["rising"]
    if _last(out) is None:
        return None, None, "Chưa đủ nến"
    v, st = out[-1], p["state"]
    color = "đi lên" if rising[-1] == 1 else "đi xuống"
    base = f"Cặp ngoài {vn(v, 1)} ({color})"
    if st == "any_mark":
        hit = next(((k, name) for k in range(p["within"]) for key, name in (("dot", "Chấm xanh"), ("column", "Cột xanh"))
                    if len(bt[key]) > k and bt[key][-1 - k]), None)
        return (hit is not None), v, (f"{hit[1]} ({ago(hit[0])}); {base}" if hit else f"Không có chấm / cột xanh gần đây; {base}")
    if st == "squeeze_open":
        turn = next((k for k in range(p["within"]) if _last(rising, k) == 1 and _last(rising, k + 1) == -1), None)
        tight = [abs(x) for x in out[-p["look"]:] if x is not None]
        low = min(tight) if tight else None
        ok = turn is not None and rising[-1] == 1 and low is not None and low <= p["level"]
        return ok, v, (f"{base}; thấp nhất {p['look']} phiên {vn(low, 1)} (ngưỡng thắt {vn(p['level'], 1)})"
                       + (f", đổi sang đi lên ở {ago(turn)}" if turn is not None else ", chưa đổi sang đi lên gần đây"))
    if st in ("dot", "column"):
        marks = bt[st]
        hit = next((k for k in range(p["within"]) if len(marks) > k and marks[-1 - k]), None)
        name = "Chấm xanh" if st == "dot" else "Cột xanh"
        return (hit is not None), v, (f"{name} ({ago(hit)}); {base}" if hit is not None else f"Không có {name.lower()} gần đây; {base}")
    if st in ("outer_up", "outer_down"):
        return rising[-1] == (1 if st == "outer_up" else -1), v, base
    if st in ("turn_up", "turn_down"):
        want = 1 if st == "turn_up" else -1
        hit = next((k for k in range(p["within"]) if _last(rising, k) == want and _last(rising, k + 1) == -want), None)
        return (hit is not None), v, (f"Cặp ngoài đổi sang {'đi lên' if want == 1 else 'đi xuống'} ({ago(hit)}); {base}"
                                      if hit is not None else base)
    return (abs(v) <= p["level"]) if st == "squeeze" else (abs(v) >= p["level"]), v, base


# ---------- So với thị trường (nến ngày VN-Index từ VNDirect, filters.run gắn vào ctx["index"]) ----------
def _index_pairs(s, ctx, n):
    """(giá mã, VN-Index, thời điểm) của n phiên CHUNG gần nhất, ghép theo ngày: không so giá mã hôm nay với chỉ số hôm qua.
    Thiếu nến chỉ số thì (None, lý do)."""
    idx = ctx.get("index")
    if not idx:
        return None, ctx.get("index_error") or "Chưa có nến VN-Index"
    pairs = [(c, idx[t], t) for t, c in zip(s.t, s.c) if t in idx]
    if len(pairs) < n:
        return None, f"Chưa đủ {n} phiên chung với VN-Index"
    return pairs[-n:], None


def _as_of(s, t):
    """Ghi chú khi phiên chung cuối cùng không phải nến cuối của mã (thường là nến trong phiên khi nguồn chưa có chỉ số hôm nay)."""
    return "" if t == s.t[-1] else f" (tới phiên {datetime.fromtimestamp(t, timezone.utc):%d/%m})"


@criterion("correlation", "technical", "relative", "Tương quan với VN-Index",
           "Hệ số tương quan Pearson của giá đóng cửa mã và VN-Index trong N phiên, như chỉ báo Correlation của nhóm Tương quan: "
           "gần 1 là đi cùng thị trường, gần −1 ngược chiều, gần 0 không liên quan.",
           [P("period", "Số phiên", default=20, min=5, max=250),
            P("min", "Từ", "float", 0.5, -1, 1, 0.05, optional=True), P("max", "Đến", "float", None, -1, 1, 0.05, optional=True)],
           bars=lambda p: p["period"], needs="index")
def _correlation(s, f, p, ctx):
    pairs, why = _index_pairs(s, ctx, p["period"])
    if pairs is None:
        return None, None, why
    r = _last(ind.correlation([x[0] for x in pairs], [x[1] for x in pairs], p["period"]))
    if r is None:
        return None, None, "Giá đi ngang, không tính được tương quan"
    return _rng(r, p["min"], p["max"]), r, f"Tương quan {p['period']} phiên với VN-Index = {vn(r, 2)}{_as_of(s, pairs[-1][2])}"


@criterion("rs_index", "technical", "relative", "Mạnh hơn VN-Index",
           "% thay đổi N phiên của mã trừ % thay đổi của VN-Index cùng N phiên (điểm %): dương là mạnh hơn thị trường.",
           [P("n", "Số phiên", default=20, min=1, max=250),
            P("min", "Hơn ít nhất (điểm %)", "float", 0, -100, 500, 0.5, optional=True),
            P("max", "Đến (điểm %)", "float", None, -100, 500, 0.5, optional=True)],
           bars=lambda p: p["n"] + 1, unit="điểm %", needs="index")
def _rs_index(s, f, p, ctx):
    pairs, why = _index_pairs(s, ctx, p["n"] + 1)
    if pairs is None:
        return None, None, why
    mine = (pairs[-1][0] / pairs[0][0] - 1) * 100
    mkt = (pairs[-1][1] / pairs[0][1] - 1) * 100
    d = mine - mkt
    return _rng(d, p["min"], p["max"]), d, f"Mã {pct(mine)}, VN-Index {pct(mkt)} sau {p['n']} phiên: {pct(d)}{_as_of(s, pairs[-1][2])}"


RS_WEIGHTS = ((63, 0.4), (126, 0.2), (189, 0.2), (252, 0.2))  # 3, 6, 9, 12 tháng: cách xếp hạng sức mạnh giá kiểu IBD (CANSLIM)


def rs_score(closes):
    """Điểm sức mạnh giá: 40% thay đổi 3 tháng + 20% mỗi kỳ 6, 9, 12 tháng (%); thiếu nến 12 tháng thì None."""
    if len(closes) <= RS_WEIGHTS[-1][0]:
        return None
    return sum(w * (closes[-1] / closes[-1 - n] - 1) * 100 for n, w in RS_WEIGHTS if closes[-1 - n])


@criterion("rs_rank", "technical", "relative", "Xếp hạng sức mạnh giá (RS 1–99)",
           "Xếp hạng điểm sức mạnh giá (40% thay đổi 3 tháng + 20% mỗi kỳ 6, 9, 12 tháng) trong mọi cổ phiếu đủ 12 tháng nến: 99 là "
           "mạnh nhất thị trường. Tính trên nến cuối ngày của kho (không dùng giá trong phiên).",
           [P("min", "Từ hạng", "float", 80, 1, 99, 1, optional=True), P("max", "Đến hạng", "float", None, 1, 99, 1, optional=True)],
           bars=lambda p: 1, needs="rank")
def _rs_rank(s, f, p, ctx):
    r = (ctx.get("rs_rank") or {}).get(s.symbol)
    if r is None:
        return None, None, "Chưa đủ 12 tháng nến để xếp hạng"
    return _rng(r, p["min"], p["max"]), r, f"Hạng sức mạnh giá {r}/99"


@criterion("psy_cross", "technical", "mood", "PSY cắt ngưỡng",
           "PSY cắt lên ngưỡng dưới (thoát vùng bi quan) hoặc cắt xuống ngưỡng trên (rời vùng hưng phấn), trong số phiên gần nhất.",
           [P("period", "Số phiên", default=12, min=2, max=100), P("level", "Ngưỡng", "float", 25, 1, 99, 1),
            P("direction", "Chiều cắt", "choice", "up", options=DIRS), _within(3)],
           bars=lambda p: p["period"] + p["within"] + 1, unit="phiên")
def _psy_cross(s, f, p, ctx):
    line = s.calc(("psy", p["period"]), lambda: ind.psy(s.c, p["period"]))
    k = ind.crossed_within(line, p["level"], p["within"], p["direction"] == "up")
    word = "lên" if p["direction"] == "up" else "xuống"
    return (k is not None), _last(line), (f"PSY cắt {word} {vn(p['level'])} ({ago(k)}), nay {vn(_last(line))}" if k is not None
                                          else f"PSY {vn(_last(line))}, chưa cắt {word} {vn(p['level'])}")


# ---------- Tâm lý: chiến lược ngược dòng (tài liệu ITP trang 118 – 122, thêm 28/12/2026) ----------
# Ulcer đo mức ngại rủi ro, căng thẳng ("mất ăn mất ngủ" khi trên 5, "an toàn" khi thấp); PSY đo độ hưng phấn của số đông (75 hưng
# phấn, 25 hoảng loạn). Ngược dòng: mua khi số đông hoảng loạn, thận trọng khi số đông hưng phấn. Ngưỡng 25 / 75 và 5 như ảnh
# AmiBroker của tài liệu (PSY 12, Ulcer 10).
MOOD_STATES = [
    ("panic", "Hoảng loạn: PSY ≤ ngưỡng dưới, Ulcer trên ngưỡng (vùng mua ngược dòng)"),
    ("panic_ease", "Qua hoảng loạn: từng hoảng loạn trong N phiên, nay PSY trên ngưỡng dưới và Ulcer đi xuống"),
    ("euphoria", "Hưng phấn: PSY ≥ ngưỡng trên, Ulcer dưới ngưỡng (vùng thận trọng)"),
    ("euphoria_fade", "Hết hưng phấn: từng hưng phấn trong N phiên, nay PSY dưới ngưỡng trên"),
    ("stress", "Ngại rủi ro: Ulcer trên ngưỡng"), ("safe", "An toàn: Ulcer dưới ngưỡng"),
    ("normal", "Bình thường: PSY giữa hai ngưỡng, Ulcer dưới ngưỡng"),
]
MOOD_PARAMS = [
    P("state", "Trạng thái", "choice", "panic", options=MOOD_STATES),
    P("psy", "PSY: số phiên", default=12, min=2, max=100), P("ulcer", "Ulcer: số phiên", default=10, min=2, max=100),
    P("low", "PSY: ngưỡng hoảng loạn", "float", 25, 1, 50, 1), P("high", "PSY: ngưỡng hưng phấn", "float", 75, 50, 99, 1),
    P("level", "Ulcer: ngưỡng căng thẳng", "float", 5, 0.5, 50, 0.5),
    P("look", "Qua hoảng loạn / hết hưng phấn: trong N phiên", default=10, min=2, max=60),
]


def _mood_bars(p):
    return max(p["psy"] + 1, 2 * p["ulcer"]) + p["look"] + 1


def mood_of(closes, p):
    """(đạt, PSY, câu) của trạng thái tâm lý p["state"] trên dãy giá đóng cửa (cổ phiếu hoặc chỉ số)."""
    psy, ulc = ind.psy(closes, p["psy"]), ind.ulcer(closes, p["ulcer"])
    v, u, u1 = _last(psy), _last(ulc), _last(ulc, 1)
    if None in (v, u, u1):
        return None, None, "Chưa đủ nến"

    def at(k, euphoric):
        x, y = _last(psy, k), _last(ulc, k)
        if x is None or y is None:
            return False
        return (x >= p["high"] and y <= p["level"]) if euphoric else (x <= p["low"] and y > p["level"])
    st, look = p["state"], range(1, p["look"] + 1)
    ok = {"panic": lambda: at(0, False), "euphoria": lambda: at(0, True),
          "panic_ease": lambda: v > p["low"] and u < u1 and any(at(k, False) for k in look),
          "euphoria_fade": lambda: v < p["high"] and any(at(k, True) for k in look),
          "stress": lambda: u > p["level"], "safe": lambda: u <= p["level"],
          "normal": lambda: p["low"] < v < p["high"] and u <= p["level"]}[st]()
    return ok, v, f"PSY {p['psy']} = {vn(v)}, Ulcer {p['ulcer']} = {vn(u, 2)} ({'tăng' if u > u1 else 'giảm' if u < u1 else 'đứng'})"


@criterion("mood_contrarian", "technical", "mood", "Ngược dòng tâm lý (PSY + Ulcer)",
           "Tâm lý số đông với chính mã này theo tài liệu ITP: Ulcer đo mức ngại rủi ro (trên 5 là căng thẳng), PSY đo độ hưng phấn "
           "(≥ 75 hưng phấn, ≤ 25 hoảng loạn). Chiến lược ngược dòng: tìm mua khi hoảng loạn hoặc vừa qua hoảng loạn, thận trọng khi "
           "hưng phấn. Chỉ là vùng để theo dõi, nên kết hợp tín hiệu Ichimoku hoặc hỗ trợ.",
           MOOD_PARAMS, bars=_mood_bars)
def _mood_contrarian(s, f, p, ctx):
    return mood_of(s.c, p)


@criterion("market_mood", "technical", "mood", "Tâm lý thị trường chung (VN-Index)",
           "Như \"Ngược dòng tâm lý\" nhưng tính trên VN-Index (nến ngày VNDirect): mọi mã cùng một kết quả, dùng làm điều kiện thị "
           "trường, ví dụ chỉ bắt đáy khi thị trường đang hoảng loạn hoặc vừa qua hoảng loạn. Tính tới phiên chung cuối cùng của mã "
           "và chỉ số.",
           MOOD_PARAMS, bars=lambda p: 2, needs="index")
def _market_mood(s, f, p, ctx):
    idx = ctx.get("index")
    if not idx:
        return None, None, ctx.get("index_error") or "Chưa có nến VN-Index"
    key = ("_market_mood", s.t[-1]) + tuple(sorted(p.items()))
    cache = ctx.setdefault("_cache", {})
    if key not in cache:
        times = sorted(t for t in idx if t <= s.t[-1])
        if len(times) < _mood_bars(p):
            cache[key] = (None, None, "Chưa đủ nến VN-Index")
        else:
            ok, v, text = mood_of([idx[t] for t in times], p)
            cache[key] = (ok, v, f"VN-Index: {text}{_as_of(s, times[-1])}")
    return cache[key]


@criterion("smc_zone", "technical", "method", "SMC: giá về order block / FVG",
           "Vùng order block hoặc FVG (khoảng trống giá trị) sinh ra từ cú dịch chuyển có phá cấu trúc, còn hiệu lực (như CHoCH, BOS, "
           "OB vẽ trên trang backtest). Giá thấp phiên cuối chạm vùng tăng (hỗ trợ) hoặc giá cao chạm vùng giảm (kháng cự).",
           [P("way", "Vùng", "choice", "up", options=[("up", "vùng tăng (hỗ trợ)"), ("down", "vùng giảm (kháng cự)")]),
            P("kind", "Loại", "choice", "any", options=[("any", "bất kỳ"), ("order block", "order block"), ("FVG", "FVG")])],
           bars=lambda p: 40)
def _smc_zone(s, f, p, ctx):
    def build():
        candles = s.tuples(200)
        struct = price_action.structure(candles, price_action.pivots(candles))
        return price_action.zones(candles, wyckoff.atr(candles), struct)
    way = 1 if p["way"] == "up" else -1
    zs = [z for z in s.calc("smc_zones", build) if z["way"] == way and p["kind"] in ("any", z["kind"])]
    if not zs:
        return False, None, f"Không có vùng {'tăng' if way > 0 else 'giảm'} còn hiệu lực"
    if way > 0:  # giá thấp chạm vùng, đóng cửa không thủng mép dưới
        hit = [z for z in zs if s.l[-1] <= z["high"] and s.c[-1] >= z["low"]]
    else:
        hit = [z for z in zs if s.h[-1] >= z["low"] and s.c[-1] <= z["high"]]
    z = hit[0] if hit else zs[0]
    text = f"{z['kind'].capitalize()} {'tăng' if way > 0 else 'giảm'} {vn(z['low'])}–{vn(z['high'])}"
    return bool(hit), (s.c[-1] / z["low"] - 1) * 100, (f"Giá chạm {text}" if hit else f"Chưa chạm; gần nhất {text}")


FIB_LEVELS = (0.236, 0.382, 0.5, 0.618, 0.786)


def _fib(s, lookback):
    """Sóng và mức Fibonacci (ind.fibonacci, như fibonacci.js của biểu đồ), tính một lần mỗi lần lọc."""
    return s.calc(("fib", lookback), lambda: ind.fibonacci(list(s.h), list(s.l), lookback))


@criterion("fib_zone", "technical", "method", "Fibonacci: giá ở vùng thoái lui",
           "Sóng gần nhất trong N phiên như chỉ báo Fibonacci của biểu đồ (đáy thấp nhất trước đỉnh cao nhất là sóng tăng). Giá đóng "
           "cửa nằm giữa hai mức thoái lui đã chọn, ví dụ 0,5 – 0,618 của sóng tăng là vùng điều chỉnh đẹp.",
           [P("lookback", "Tìm sóng trong N phiên", default=120, min=10, max=250),
            P("wave", "Sóng", "choice", "up", options=[("up", "sóng tăng (điều chỉnh xuống)"), ("down", "sóng giảm (hồi lên)")]),
            P("from_level", "Từ mức", "choice", "0.5", options=[(str(x), vn(x, 3).rstrip("0")) for x in FIB_LEVELS]),
            P("to_level", "Đến mức", "choice", "0.618", options=[(str(x), vn(x, 3).rstrip("0")) for x in FIB_LEVELS])],
           bars=lambda p: p["lookback"], unit="%")
def _fib_zone(s, f, p, ctx):
    w = _fib(s, p["lookback"])
    if w is None:
        return None, None, "Giá đi ngang"
    up = w["up"]
    if up != (p["wave"] == "up"):
        return False, None, f"Sóng gần nhất là sóng {'tăng' if up else 'giảm'}"
    a, b = w["a"][1], w["b"][1]
    r1, r2 = sorted((float(p["from_level"]), float(p["to_level"])))
    l1, l2 = b - r1 * (b - a), b - r2 * (b - a)
    c = s.c[-1]
    where = (b - c) / (b - a) if b != a else None
    ok = min(l1, l2) <= c <= max(l1, l2)
    return ok, None if where is None else where * 100, (f"Sóng {'tăng' if up else 'giảm'} {vn(a)} → {vn(b)}, giá {vn(c)} ở mức "
                                                        f"{vn(where, 3)} (vùng {vn(min(l1, l2))}–{vn(max(l1, l2))})")


# ---------- Fibonacci tỷ lệ vàng: hỗ trợ - kháng cự (thêm 28/12/2026) ----------
# Người dùng: "thêm tín hiệu fibo tỷ lệ vàng để đo hỗ trợ kháng cự". Mức lấy đúng như chỉ báo Fibonacci của biểu đồ (thoái lui
# của sóng A → B, mở rộng từ C); hỗ trợ = mức gần nhất dưới giá đóng cửa, kháng cự = mức gần nhất trên.
FIB_SETS = [("golden", "tỷ lệ vàng (0,382; 0,618; mở rộng 0,618; 1,618; 2,618)"),
            ("core", "thoái lui chính (0,382; 0,5; 0,618)"), ("all", "mọi mức (kể cả đỉnh, đáy sóng)")]
FIB_GOLDEN = {("r", 0.382), ("r", 0.618), ("e", 0.618), ("e", 1.618), ("e", 2.618)}
FIB_CORE = {("r", 0.382), ("r", 0.5), ("r", 0.618)}
FIB_STATES = [("support_touch", "Chạm hỗ trợ Fibonacci rồi đóng cửa trên (bật lên)"),
              ("resistance_touch", "Chạm kháng cự Fibonacci rồi đóng cửa dưới"),
              ("break_up", "Vừa vượt lên một mức Fibonacci (đóng cửa)"), ("break_down", "Vừa thủng một mức Fibonacci (đóng cửa)"),
              ("near", "Sát một mức Fibonacci"), ("reward_risk", "Lời / lỗ ≥ R (tới kháng cự trên ÷ tới hỗ trợ dưới)")]


def fib_levels(w, which):
    """[(giá, tên)] các mức Fibonacci của sóng w (ind.fibonacci) thuộc bộ `which`, tăng dần theo giá."""
    keep = {"golden": FIB_GOLDEN, "core": FIB_CORE}.get(which)
    out = []
    for kind, levels in (("r", w["retracement"]), ("e", w["extension"])):
        for r, price in levels:
            if keep is not None and (kind, r) not in keep:
                continue
            ratio = vn(r, 3).rstrip("0").rstrip(",")
            if kind == "e":
                name = f"mở rộng {ratio}"
            elif r in (0, 1):  # tỷ lệ 0 là B, 1 là A: B là đỉnh của sóng tăng, đáy của sóng giảm
                name = "đỉnh sóng" if w["up"] == (r == 0) else "đáy sóng"
            else:
                name = f"thoái lui {ratio}"
            out.append((price, name))
    return sorted(out)


@criterion("fib_level", "technical", "method", "Fibonacci tỷ lệ vàng: hỗ trợ – kháng cự",
           "Mức Fibonacci của sóng gần nhất trong N phiên như chỉ báo Fibonacci của biểu đồ: thoái lui B − tỷ lệ × (B − A), mở rộng "
           "C + tỷ lệ × (B − A). Hỗ trợ là mức gần nhất dưới giá, kháng cự là mức gần nhất trên giá. Chạm: giá thấp (cao) cách mức "
           "tối đa X ATR mà đóng cửa không thủng (không vượt). Lời / lỗ = (kháng cự − giá) ÷ (giá − hỗ trợ).",
           [P("state", "Điều kiện", "choice", "support_touch", options=FIB_STATES),
            P("levels", "Mức dùng", "choice", "golden", options=FIB_SETS),
            P("lookback", "Tìm sóng trong N phiên", default=120, min=10, max=250),
            P("tol", "Chạm / sát: cách tối đa (ATR)", "float", 0.25, 0, 3, 0.05), _within(3),
            P("ratio", "Lời / lỗ tối thiểu", "float", 2, 0.5, 20, 0.5)],
           bars=lambda p: p["lookback"], unit="%")
def _fib_level(s, f, p, ctx):
    w, a = _fib(s, p["lookback"]), _atr14(s)
    if w is None or not a:
        return None, None, "Giá đi ngang" if w is None else "Chưa đủ nến"
    lv = fib_levels(w, p["levels"])
    c, lo, hi = s.c[-1], s.l[-1], s.h[-1]
    A, B = w["a"][1], w["b"][1]
    where = (B - c) / (B - A) * 100 if B != A else None  # % thoái lui của giá hiện tại trong sóng
    sup = max((x for x in lv if x[0] <= c), default=None)
    res = min((x for x in lv if x[0] > c), default=None)
    head = (f"Sóng {'tăng' if w['up'] else 'giảm'} {vn(A)} → {vn(B)}; "
            + (f"HT {sup[1]} {vn(sup[0])}" if sup else "không còn hỗ trợ Fibonacci") + "; "
            + (f"KC {res[1]} {vn(res[0])}" if res else "không còn kháng cự Fibonacci"))
    st, tol = p["state"], p["tol"] * a
    if st == "support_touch":
        hits = [x for x in lv if lo <= x[0] + tol and c >= x[0]]
        return bool(hits), where, (f"Chạm {max(hits)[1]} {vn(max(hits)[0])}, đóng cửa {vn(c)}; {head}" if hits else head)
    if st == "resistance_touch":
        hits = [x for x in lv if hi >= x[0] - tol and c <= x[0]]
        return bool(hits), where, (f"Chạm {min(hits)[1]} {vn(min(hits)[0])}, đóng cửa {vn(c)} chưa vượt; {head}" if hits else head)
    if st in ("break_up", "break_down"):
        up = st == "break_up"
        for k in range(min(p["within"], len(s) - 1)):
            t = len(s) - 1 - k
            before, now = s.c[t - 1], s.c[t]
            crossed = [x for x in lv if (before <= x[0] < now if up else now < x[0] <= before)]
            if crossed:
                x = max(crossed) if up else min(crossed)
                return True, where, f"{'Vượt lên' if up else 'Thủng'} {x[1]} {vn(x[0])} ({ago(k)}); {head}"
        return False, where, head
    if st == "near":
        near = min(lv, key=lambda x: abs(x[0] - c), default=None)
        ok = near is not None and abs(near[0] - c) <= tol
        return ok, where, (f"Cách {near[1]} {vn(near[0])} {vn(abs(near[0] - c) / a, 2)} ATR; {head}" if near else head)
    if not sup or not res:
        return False, None, head
    rr = (res[0] - c) / max(c - sup[0], tol, 1e-9)
    return rr >= p["ratio"], rr, f"Lời / lỗ {vn(rr, 1)} lần; {head}"


# ========== DÒNG TIỀN ==========
@criterion("value_avg", "flow", "liquidity", "Giá trị giao dịch bình quân",
           "GTGD bình quân N phiên (giá đóng cửa × khối lượng) từ mức này trở lên: lọc mã đủ thanh khoản để mua bán.",
           [P("n", "Số phiên", default=20, min=1, max=120), P("min", "Tối thiểu (tỷ đồng)", "float", 1, 0, 10_000, 0.5)],
           bars=lambda p: p["n"], unit="tỷ")
def _value_avg(s, f, p, ctx):
    v = _avg(s.values, p["n"])
    if v is None:
        return None, None, "Chưa đủ nến"
    v /= BILLION
    return v >= p["min"], v, f"GTGD TB{p['n']} {vn(v, 1)} tỷ{est(s)}"


@criterion("volume_avg", "flow", "liquidity", "Khối lượng bình quân",
           "Khối lượng bình quân N phiên từ mức này trở lên (cổ phiếu).",
           [P("n", "Số phiên", default=20, min=1, max=120), P("min", "Tối thiểu (cổ phiếu)", "float", 100_000, 0, 1e9, 10_000)],
           bars=lambda p: p["n"], unit="cp")
def _volume_avg(s, f, p, ctx):
    v = _avg(s.v_est, p["n"])
    if v is None:
        return None, None, "Chưa đủ nến"
    return v >= p["min"], v, f"KL TB{p['n']} {vn(v)}{est(s)}"


@criterion("volume_spike", "flow", "volume", "Khối lượng đột biến",
           "KL phiên cuối gấp ít nhất K lần KL bình quân N phiên trước đó. Trong phiên, KL được ước tính cả phiên theo "
           "thời gian đã giao dịch.",
           [P("n", "Bình quân N phiên trước", default=20, min=3, max=120), P("ratio", "Gấp ít nhất (lần)", "float", 2, 1, 50, 0.1)],
           bars=lambda p: p["n"] + 1, unit="lần")
def _volume_spike(s, f, p, ctx):
    base = _avg(s.v_est, p["n"], end=1)
    if not base:
        return None, None, "Chưa đủ nến"
    r = s.v_est[-1] / base
    return r >= p["ratio"], r, f"KL {vn(r, 1)}× TB{p['n']}{est(s)}"


@criterion("price_volume_up", "flow", "volume", "Giá tăng kèm khối lượng lớn",
           "Phiên cuối tăng ít nhất X% và KL gấp ít nhất K lần bình quân N phiên trước: tiền lớn vào đẩy giá.",
           [P("min", "Tăng ít nhất (%)", "float", 2, 0, 15, 0.5), P("ratio", "KL gấp ít nhất (lần)", "float", 1.5, 1, 20, 0.1),
            P("n", "Bình quân N phiên trước", default=20, min=3, max=120)],
           bars=lambda p: p["n"] + 2, unit="%")
def _price_volume_up(s, f, p, ctx):
    base = _avg(s.v_est, p["n"], end=1)
    if not base:
        return None, None, "Chưa đủ nến"
    ch, r = (s.c[-1] / s.c[-2] - 1) * 100, s.v_est[-1] / base
    return ch >= p["min"] and r >= p["ratio"], ch, f"{pct(ch)}, KL {vn(r, 1)}× TB{p['n']}{est(s)}"


@criterion("volume_dry", "flow", "volume", "Khối lượng cạn kiệt",
           "KL bình quân ngắn hạn chỉ bằng một phần KL bình quân dài hạn: cung cạn, thường gặp ở nền tích lũy (Wyckoff: KL ≤ 0,7 TB20).",
           [P("short", "KL TB ngắn (phiên)", default=5, min=1, max=30), P("long", "KL TB dài (phiên)", default=20, min=5, max=120),
            P("max", "Tỷ lệ tối đa", "float", 0.7, 0.1, 1.5, 0.05)],
           bars=lambda p: p["long"], unit="lần")
def _volume_dry(s, f, p, ctx):
    a, b = _avg(s.v_est, p["short"]), _avg(s.v_est, p["long"])
    if not a or not b:
        return None, None, "Chưa đủ nến"
    r = a / b
    return r <= p["max"], r, f"KL TB{p['short']} = {vn(r, 2)}× TB{p['long']}{est(s)}"


@criterion("money_flow", "flow", "flow_ind", "Dòng tiền vào (GTGD phiên tăng − phiên giảm)",
           "(GTGD các phiên tăng − GTGD các phiên giảm) ÷ tổng GTGD trong N phiên, từ −1 tới 1; dương là tiền vào phiên tăng "
           "nhiều hơn (cùng cách tính với trang RRG).",
           [P("n", "Số phiên", default=20, min=3, max=120), P("min", "Tối thiểu", "float", 0.2, -1, 1, 0.05)],
           bars=lambda p: p["n"] + 1)
def _money_flow(s, f, p, ctx):
    vals = s.values
    up = down = total = 0.0
    for i in range(len(s.c) - p["n"], len(s.c)):
        total += vals[i]
        d = s.c[i] - s.c[i - 1]
        if d > 0:
            up += vals[i]
        elif d < 0:
            down += vals[i]
    if not total:
        return None, None, "Không có giao dịch"
    v = (up - down) / total
    return v >= p["min"], v, f"Dòng tiền {p['n']} phiên {vn(v, 2)}"


@criterion("value_ratio", "flow", "flow_ind", "Tiền vào nhiều lên",
           "GTGD bình quân N phiên gần nhất so với GTGD bình quân M phiên trước đó: trên 1 là thanh khoản đang tăng.",
           [P("n", "N phiên gần nhất", default=5, min=1, max=60), P("base", "M phiên trước đó", default=20, min=5, max=120),
            P("min", "Gấp ít nhất (lần)", "float", 1.3, 0.1, 20, 0.1)],
           bars=lambda p: p["n"] + p["base"], unit="lần")
def _value_ratio(s, f, p, ctx):
    a, b = _avg(s.values, p["n"]), _avg(s.values, p["base"], end=p["n"])
    if not a or not b:
        return None, None, "Chưa đủ nến"
    r = a / b
    return r >= p["min"], r, f"GTGD TB{p['n']} = {vn(r, 2)}× TB{p['base']} trước đó{est(s)}"


@criterion("mfi_range", "flow", "flow_ind", "MFI trong khoảng",
           "Money Flow Index (RSI có tính khối lượng). Trên 80 quá mua, dưới 20 quá bán; 50–80 là tiền vào chưa quá nóng.",
           [P("period", "Số phiên", default=14, min=2, max=50),
            P("min", "Từ", "float", 50, 0, 100, 1, optional=True), P("max", "Đến", "float", 80, 0, 100, 1, optional=True)],
           bars=lambda p: p["period"] + 1)
def _mfi_range(s, f, p, ctx):
    v = _last(s.calc(("mfi", p["period"]), lambda: ind.mfi(s.h, s.l, s.c, s.v_est, p["period"])))
    if v is None:
        return None, None, "Chưa đủ nến"
    return _rng(v, p["min"], p["max"]), v, f"MFI {p['period']} = {vn(v, 1)}"


@criterion("mfi_cross", "flow", "flow_ind", "MFI cắt ngưỡng",
           "MFI cắt lên (hoặc xuống) một ngưỡng, ví dụ cắt lên 20 là thoát quá bán có dòng tiền xác nhận.",
           [P("period", "Số phiên", default=14, min=2, max=50), P("level", "Ngưỡng", "float", 20, 1, 99, 1),
            P("direction", "Chiều cắt", "choice", "up", options=DIRS), _within(3)],
           bars=lambda p: p["period"] + p["within"] + 1, unit="phiên")
def _mfi_cross(s, f, p, ctx):
    m = s.calc(("mfi", p["period"]), lambda: ind.mfi(s.h, s.l, s.c, s.v_est, p["period"]))
    k = ind.crossed_within(m, p["level"], p["within"], p["direction"] == "up")
    word = "lên" if p["direction"] == "up" else "xuống"
    return (k is not None), _last(m), (f"MFI cắt {word} {vn(p['level'])} ({ago(k)})" if k is not None
                                       else f"MFI {vn(_last(m), 1)}, chưa cắt {word} {vn(p['level'])}")


@criterion("obv_trend", "flow", "flow_ind", "OBV – khối lượng cân bằng",
           "OBV cộng KL phiên tăng, trừ KL phiên giảm. OBV trên EMA của nó hoặc lập đỉnh N phiên là dòng tiền tích lũy.",
           [P("state", "Điều kiện", "choice", "above_ema", options=[("above_ema", "OBV trên EMA"), ("cross_up", "OBV vừa cắt lên EMA"),
                                                                    ("new_high", "OBV lập đỉnh N phiên")]),
            P("period", "EMA / số phiên", default=20, min=3, max=120), _within(3)],
           bars=lambda p: p["period"] * 3 + p["within"])
def _obv_trend(s, f, p, ctx):
    o = s.calc("obv", lambda: ind.obv(s.c, s.v_est))
    st = p["state"]
    if st == "new_high":
        top = max(o[-p["period"]:])
        return o[-1] >= top, o[-1], ("OBV lập đỉnh " if o[-1] >= top else "OBV chưa lập đỉnh ") + f"{p['period']} phiên"
    e = s.calc(("obv_ema", p["period"]), lambda: ind.ema(o, p["period"]))
    if _last(e) is None:
        return None, None, "Chưa đủ nến"
    if st == "cross_up":
        k = ind.crossed_within(o, e, p["within"], True)
        return (k is not None), k, (f"OBV cắt lên EMA{p['period']} ({ago(k)})" if k is not None else f"OBV chưa cắt lên EMA{p['period']}")
    return o[-1] > e[-1], o[-1] - e[-1], f"OBV {'trên' if o[-1] > e[-1] else 'dưới'} EMA{p['period']}"


@criterion("cmf", "flow", "flow_ind", "Chaikin Money Flow (CMF)",
           "Dòng tiền Chaikin N phiên, từ −1 tới 1: dương là đóng cửa nghiêng về giá cao kèm khối lượng (gom hàng).",
           [P("period", "Số phiên", default=20, min=3, max=100),
            P("min", "Từ", "float", 0.05, -1, 1, 0.01, optional=True), P("max", "Đến", "float", None, -1, 1, 0.01, optional=True)],
           bars=lambda p: p["period"])
def _cmf(s, f, p, ctx):
    v = _last(s.calc(("cmf", p["period"]), lambda: ind.cmf(s.h, s.l, s.c, s.v_est, p["period"])))
    if v is None:
        return None, None, "Chưa đủ nến"
    return _rng(v, p["min"], p["max"]), v, f"CMF {p['period']} = {vn(v, 2)}"


@criterion("foreign_net", "flow", "foreign", "Khối ngoại mua/bán ròng hôm nay",
           "Giá trị mua − bán của khối ngoại trong phiên hôm nay (tỷ đồng), lấy từ bảng giá VPS. Chỉ có khi lọc bằng giá trong "
           "phiên; ngoài giờ hoặc tắt VPS thì không đạt.",
           [P("direction", "Chiều", "choice", "buy", options=[("buy", "mua ròng"), ("sell", "bán ròng")]),
            P("min", "Tối thiểu (tỷ đồng)", "float", 1, 0, 10_000, 0.5)],
           bars=lambda p: 1, unit="tỷ", needs="live")
def _foreign_net(s, f, p, ctx):
    if s.foreign_net is None:
        return None, None, "Chưa có dữ liệu khối ngoại trong phiên"
    v = s.foreign_net / BILLION
    ok = v >= p["min"] if p["direction"] == "buy" else -v >= p["min"]
    return ok, v, f"Khối ngoại {'mua' if v >= 0 else 'bán'} ròng {vn(abs(v), 1)} tỷ"


# ---------- Bổ sung 26/12/2026: dòng tiền, khối ngoại kiểu Vietstock / FireAnt ----------
PERIODS = [("5", "1 tuần (5 phiên)"), ("21", "1 tháng (21 phiên)"), ("63", "3 tháng (63 phiên)"), ("126", "6 tháng (126 phiên)"),
           ("250", "1 năm (250 phiên)"), ("ytd", "Từ đầu năm")]


@criterion("perf", "technical", "price", "Hiệu suất giá theo kỳ",
           "% thay đổi giá đóng cửa trong 1 tuần, 1 tháng, 3 tháng, 6 tháng, 1 năm hoặc từ đầu năm (so với phiên cuối năm trước), "
           "như cột hiệu suất của Vietstock, FireAnt.",
           [P("period", "Kỳ", "choice", "21", options=PERIODS),
            P("min", "Từ (%)", "float", 10, -100, 1000, 1, optional=True), P("max", "Đến (%)", "float", None, -100, 1000, 1, optional=True)],
           bars=lambda p: 251 if p["period"] == "ytd" else int(p["period"]) + 1, unit="%")
def _perf(s, f, p, ctx):
    if p["period"] == "ytd":
        year = datetime.fromtimestamp(s.t[-1], timezone.utc).year
        start = datetime(year, 1, 1, tzinfo=timezone.utc).timestamp()
        before = [i for i, t in enumerate(s.t) if t < start]
        if not before:
            return None, None, "Chưa có nến cuối năm trước"
        base, label = s.c[before[-1]], "từ đầu năm"
    else:
        n = int(p["period"])
        base, label = s.c[-1 - n], dict(PERIODS)[p["period"]].split(" (")[0]
    if not base:
        return None, None, "Thiếu giá"
    ch = (s.c[-1] / base - 1) * 100
    return _rng(ch, p["min"], p["max"]), ch, f"{label.capitalize()}: {pct(ch)}"


BANDS = {"HOSE": 7, "HNX": 10, "UPCOM": 15}  # biên độ dao động (%) theo sàn
BAND_TICK = 0.5  # giá trần làm tròn xuống bước giá nên % thay đổi thấp hơn biên độ một chút (10.050 × 1,07 -> 10.750 = +6,97%)


@criterion("ceiling_floor", "technical", "price", "Tăng trần / giảm sàn",
           "Phiên cuối đóng cửa ở giá trần (tăng hết biên độ: HOSE 7%, HNX 10%, UPCOM 15%) hoặc giá sàn, đóng cửa đúng ở giá cao / "
           "thấp nhất phiên; đếm số phiên trong N phiên gần nhất.",
           [P("direction", "Loại", "choice", "ceiling", options=[("ceiling", "tăng trần"), ("floor", "giảm sàn")]),
            _within(1), P("min", "Ít nhất (phiên)", default=1, min=1, max=20)],
           bars=lambda p: p["within"] + 1, unit="phiên")
def _ceiling_floor(s, f, p, ctx):
    band = BANDS.get(ctx.get("exchange"))
    if band is None:
        return None, None, "Không rõ sàn"
    up = p["direction"] == "ceiling"
    hits = 0
    for k in range(min(p["within"], len(s) - 1)):
        i = len(s) - 1 - k
        ch = (s.c[i] / s.c[i - 1] - 1) * 100 if s.c[i - 1] else 0
        if (up and ch >= band - BAND_TICK and s.c[i] >= s.h[i]) or (not up and ch <= -(band - BAND_TICK) and s.c[i] <= s.l[i]):
            hits += 1
    word = "tăng trần" if up else "giảm sàn"
    return hits >= p["min"], hits, f"{hits} phiên {word} trong {p['within']} phiên (biên độ {band}%)"


@criterion("value_last", "flow", "liquidity", "Giá trị giao dịch phiên cuối",
           "GTGD phiên cuối (giá đóng cửa × khối lượng; trong phiên là ước tính cả phiên) trong khoảng, theo tỷ đồng.",
           [P("min", "Từ (tỷ đồng)", "float", 10, 0, 100_000, 1, optional=True),
            P("max", "Đến (tỷ đồng)", "float", None, 0, 100_000, 1, optional=True)],
           bars=lambda p: 1, unit="tỷ")
def _value_last(s, f, p, ctx):
    v = s.values[-1] / BILLION
    return _rng(v, p["min"], p["max"]), v, f"GTGD phiên cuối {vn(v, 1)} tỷ{est(s)}"


@criterion("turnover", "flow", "liquidity", "Vòng quay cổ phiếu tự do",
           "KL bình quân N phiên ÷ số cổ phiếu tự do chuyển nhượng (%/phiên): cao là cổ phiếu được giao dịch sôi động so với lượng "
           "hàng trôi nổi.",
           [P("n", "Số phiên", default=20, min=1, max=120), P("min", "Từ (%/phiên)", "float", 0.5, 0, 100, 0.1, optional=True),
            P("max", "Đến (%/phiên)", "float", None, 0, 100, 0.1, optional=True)],
           bars=lambda p: p["n"], unit="%", needs="fundamental")
def _turnover(s, f, p, ctx):
    free = (f or {}).get("float_shares")
    v = _avg(s.v_est, p["n"])
    if not free or v is None:
        return None, None, "Chưa có số cổ phiếu tự do chuyển nhượng"
    r = v / free * 100
    return _rng(r, p["min"], p["max"]), r, f"KL TB{p['n']} = {vn(r, 2)}% cổ phiếu tự do{est(s)}"


def _foreign_series(s):
    """Giá trị mua − bán của khối ngoại theo phiên (đồng), dài bằng nến; None khi chưa gắn hoặc thiếu phiên."""
    return s.fnet


def _foreign_missing(s, k):
    t = s.t[-1 - k]
    return f"Chưa có khối ngoại phiên {datetime.fromtimestamp(t, timezone.utc):%d/%m} (chạy flask refresh-foreign)"


@criterion("foreign_net_n", "flow", "foreign", "Khối ngoại mua/bán ròng N phiên",
           "Tổng giá trị mua − bán của khối ngoại trong N phiên gần nhất (tỷ đồng), như Vietstock, FireAnt. Lịch sử từ VNDirect "
           "(nạp mỗi ngày sau 15:30); trong phiên, phiên hôm nay lấy từ bảng giá VPS.",
           [P("direction", "Chiều", "choice", "buy", options=[("buy", "mua ròng"), ("sell", "bán ròng")]),
            P("n", "Số phiên", default=10, min=1, max=60), P("min", "Tối thiểu (tỷ đồng)", "float", 5, 0, 100_000, 0.5)],
           bars=lambda p: p["n"], unit="tỷ", needs="foreign")
def _foreign_net_n(s, f, p, ctx):
    fn = _foreign_series(s)
    if fn is None:
        return None, None, "Chưa có dữ liệu khối ngoại"
    vals = fn[-p["n"]:]
    for k, x in enumerate(reversed(vals)):
        if x is None:
            return None, None, _foreign_missing(s, k)
    v = sum(vals) / BILLION
    ok = v >= p["min"] if p["direction"] == "buy" else -v >= p["min"]
    return ok, v, f"Khối ngoại {'mua' if v >= 0 else 'bán'} ròng {vn(abs(v), 1)} tỷ trong {p['n']} phiên"


@criterion("foreign_streak", "flow", "foreign", "Khối ngoại mua/bán ròng liên tiếp",
           "Số phiên liên tiếp (tính tới phiên cuối) khối ngoại mua ròng (hoặc bán ròng), mỗi phiên ròng ít nhất X tỷ đồng.",
           [P("direction", "Chiều", "choice", "buy", options=[("buy", "mua ròng"), ("sell", "bán ròng")]),
            P("min", "Ít nhất (phiên)", default=3, min=1, max=30), P("floor", "Mỗi phiên ít nhất (tỷ đồng)", "float", 0, 0, 1000, 0.1)],
           bars=lambda p: p["min"], unit="phiên", needs="foreign")
def _foreign_streak(s, f, p, ctx):
    fn = _foreign_series(s)
    if fn is None or fn[-1] is None:
        return None, None, _foreign_missing(s, 0) if fn is not None else "Chưa có dữ liệu khối ngoại"
    way = 1 if p["direction"] == "buy" else -1
    k = 0
    while k < len(fn) and fn[-1 - k] is not None and fn[-1 - k] * way > p["floor"] * BILLION:
        k += 1
    word = "mua" if way > 0 else "bán"
    return k >= p["min"], k, f"Khối ngoại {word} ròng {k} phiên liên tiếp"


@criterion("foreign_own", "flow", "foreign", "Tỷ lệ sở hữu nước ngoài",
           "Cổ phiếu nhà đầu tư nước ngoài đang nắm (room tối đa − room còn lại, VNDirect) ÷ cổ phiếu lưu hành (TradingView), %.",
           [P("min", "Từ (%)", "float", 10, 0, 100, 1, optional=True), P("max", "Đến (%)", "float", None, 0, 100, 1, optional=True)],
           bars=lambda p: 1, unit="%", needs="foreign")
def _foreign_own(s, f, p, ctx):
    shares = (f or {}).get("shares_outstanding")
    if not s.room or not shares:
        return None, None, "Chưa có room khối ngoại hoặc số cổ phiếu lưu hành"
    total, left = s.room
    held = max(0, (total or 0) - (left or 0))
    v = held / shares * 100
    if v > 100:  # room của nguồn và số cổ phiếu lưu hành lệch kỳ (vừa phát hành thêm): không đáng tin
        return None, None, "Room khối ngoại lệch số cổ phiếu lưu hành"
    return _rng(v, p["min"], p["max"]), v, f"Nước ngoài sở hữu {vn(v, 1)}%"


@criterion("foreign_room", "flow", "foreign", "Room khối ngoại còn lại",
           "Phần room còn được mua ÷ room tối đa (%): gần 0 là hết room (khối ngoại muốn mua phải mua lại của nhau).",
           [P("min", "Từ (%)", "float", None, 0, 100, 1, optional=True), P("max", "Đến (%)", "float", 5, 0, 100, 1, optional=True)],
           bars=lambda p: 1, unit="%", needs="foreign")
def _foreign_room(s, f, p, ctx):
    if not s.room or not s.room[0]:
        return None, None, "Chưa có room khối ngoại"
    total, left = s.room
    v = max(0, left or 0) / total * 100
    return _rng(v, p["min"], p["max"]), v, f"Room còn {vn(v, 1)}% ({vn(left)} cổ phiếu)"


# ========== CƠ BẢN (bảng fundamentals, cập nhật mỗi ngày từ TradingView, VNDirect lấp chỗ thiếu) ==========
def _fund(id, field, section, label, desc, unit, lo=None, hi=None, step=0.5, scale=1.0, limit=(-1e6, 1e6), digits=1):
    """Tiêu chí khoảng trên một cột của fundamentals; scale chia giá trị gốc (vốn hóa: đồng -> tỷ). field là tên cột, hoặc hàm
    nhận dòng fundamentals trả giá trị (chỉ số ghép từ hai cột, ví dụ nợ / tổng tài sản)."""
    @criterion(id, "fundamental", section, label, desc,
               [P("min", f"Từ ({unit})" if unit else "Từ", "float", lo, limit[0], limit[1], step, optional=True),
                P("max", f"Đến ({unit})" if unit else "Đến", "float", hi, limit[0], limit[1], step, optional=True)],
               bars=lambda p: 1, unit=unit, needs="fundamental")
    def test(s, f, p, ctx):
        raw = (field(f) if callable(field) else f.get(field)) if f else None
        if raw is None:
            return None, None, f"Chưa có {label}"
        v = raw / scale
        return _rng(v, p["min"], p["max"]), v, f"{label} {vn(v, digits)}{(' ' + unit) if unit and unit != '%' else unit or ''}"
    return test


_fund("pe", "pe", "valuation", "P/E", "Giá ÷ lợi nhuận mỗi cổ phiếu 4 quý gần nhất. P/E âm (lỗ) không lọt khoảng dương.",
      "", 0, 15, limit=(-1000, 1000))
_fund("pb", "pb", "valuation", "P/B", "Giá ÷ giá trị sổ sách mỗi cổ phiếu.", "", 0, 2, step=0.1, limit=(-100, 100), digits=2)
_fund("ps", "ps", "valuation", "P/S", "Vốn hóa ÷ doanh thu 4 quý.", "", 0, 3, step=0.1, limit=(0, 1000), digits=2)
_fund("ev_ebitda", "ev_ebitda", "valuation", "EV/EBITDA", "Giá trị doanh nghiệp ÷ EBITDA (ngân hàng không có).", "", 0, 10,
      limit=(-1000, 1000))
_fund("peg", "peg", "valuation", "PEG", "P/E ÷ tăng trưởng EPS; dưới 1 là rẻ so với tốc độ tăng trưởng.", "", 0, 1, step=0.1,
      limit=(-100, 100), digits=2)
_fund("dividend_yield", "dividend_yield", "valuation", "Tỷ suất cổ tức", "Cổ tức tiền mặt ÷ giá (%).", "%", 3, None,
      limit=(0, 100))
_fund("market_cap", "market_cap", "size", "Vốn hóa", "Vốn hóa thị trường (tỷ đồng). Lớn ≥ 10.000, vừa 1.000–10.000, nhỏ < 1.000.",
      "tỷ", 1000, None, step=100, scale=BILLION, limit=(0, 10_000_000), digits=0)
_fund("roe", "roe", "efficiency", "ROE", "Lợi nhuận ÷ vốn chủ sở hữu (%).", "%", 15, None, limit=(-1000, 1000))
_fund("roa", "roa", "efficiency", "ROA", "Lợi nhuận ÷ tổng tài sản (%).", "%", 5, None, limit=(-1000, 1000))
_fund("net_margin", "net_margin", "efficiency", "Biên lợi nhuận ròng", "Lợi nhuận sau thuế ÷ doanh thu (%).", "%", 10, None,
      limit=(-1000, 1000))
_fund("eps", "eps", "efficiency", "EPS", "Lợi nhuận mỗi cổ phiếu 4 quý gần nhất (đồng).", "đồng", 1000, None, step=100,
      limit=(-1e6, 1e6), digits=0)
_fund("eps_growth", "eps_growth", "growth", "Tăng trưởng EPS", "EPS so với cùng kỳ năm trước (%).", "%", 10, None,
      limit=(-1000, 10_000))
_fund("revenue_growth", "revenue_growth", "growth", "Tăng trưởng doanh thu", "Doanh thu so với cùng kỳ năm trước (%).", "%", 10,
      None, limit=(-1000, 10_000))
_fund("debt_to_equity", "debt_to_equity", "health", "Nợ/Vốn chủ sở hữu", "Tổng nợ vay ÷ vốn chủ sở hữu (lần); thấp là an toàn.",
      "lần", None, 1, step=0.1, limit=(0, 100), digits=2)

# Thêm 26/12/2026: chỉ số kiểu Vietstock / FireAnt (TradingView, flask refresh-fundamentals). Ngân hàng không có biên lợi nhuận
# gộp, thanh toán nhanh: các mã đó "Chưa có ..." và không đạt.


def _ratio_of(a, b, scale=100.0):
    return lambda f: f.get(a) / f.get(b) * scale if f.get(a) is not None and f.get(b) else None


_fund("bvps", "bvps", "valuation", "Giá trị sổ sách mỗi cổ phiếu (BVPS)", "Vốn chủ sở hữu ÷ số cổ phiếu (đồng), quý gần nhất.",
      "đồng", 10_000, None, step=500, limit=(-1e6, 1e7), digits=0)
_fund("p_fcf", "p_fcf", "valuation", "P/FCF", "Giá ÷ dòng tiền tự do mỗi cổ phiếu 4 quý; âm là dòng tiền tự do âm.", "", 0, 15,
      limit=(-1000, 1000))
_fund("payout_ratio", "payout_ratio", "valuation", "Tỷ lệ chi trả cổ tức", "Cổ tức tiền mặt ÷ lợi nhuận 4 quý (%).", "%", 30, None,
      step=5, limit=(0, 1000))
_fund("revenue", "revenue", "size", "Doanh thu 4 quý", "Tổng doanh thu 4 quý gần nhất (tỷ đồng).", "tỷ", 1000, None, step=100,
      scale=BILLION, limit=(0, 10_000_000), digits=0)
_fund("net_income", "net_income", "size", "Lợi nhuận sau thuế 4 quý", "Lợi nhuận ròng 4 quý gần nhất (tỷ đồng); dương là có lãi.",
      "tỷ", 100, None, step=10, scale=BILLION, limit=(-1_000_000, 1_000_000), digits=0)
_fund("total_assets", "total_assets", "size", "Tổng tài sản", "Tổng tài sản quý gần nhất (tỷ đồng).", "tỷ", 1000, None, step=100,
      scale=BILLION, limit=(0, 100_000_000), digits=0)
_fund("total_equity", "total_equity", "size", "Vốn chủ sở hữu", "Vốn chủ sở hữu quý gần nhất (tỷ đồng).", "tỷ", 1000, None,
      step=100, scale=BILLION, limit=(-1_000_000, 10_000_000), digits=0)
_fund("gross_margin", "gross_margin", "efficiency", "Biên lợi nhuận gộp", "Lợi nhuận gộp ÷ doanh thu 4 quý (%).", "%", 20, None,
      limit=(-1000, 1000))
_fund("operating_margin", "operating_margin", "efficiency", "Biên lợi nhuận hoạt động",
      "Lợi nhuận từ hoạt động kinh doanh ÷ doanh thu 4 quý (%).", "%", 10, None, limit=(-1000, 1000))
_fund("roic", "roic", "efficiency", "ROIC", "Lợi nhuận ÷ vốn đầu tư (vốn chủ + nợ vay), %.", "%", 12, None, limit=(-1000, 1000))
_fund("net_income_growth", "net_income_growth", "growth", "Tăng trưởng lợi nhuận 4 quý",
      "Lợi nhuận sau thuế 4 quý gần nhất so với 4 quý trước đó (%).", "%", 15, None, limit=(-1000, 10_000))
_fund("net_income_growth_q", "net_income_growth_q", "growth", "Tăng trưởng lợi nhuận quý gần nhất",
      "Lợi nhuận sau thuế quý gần nhất so với cùng quý năm trước (%).", "%", 20, None, limit=(-1000, 10_000))
_fund("revenue_growth_q", "revenue_growth_q", "growth", "Tăng trưởng doanh thu quý gần nhất",
      "Doanh thu quý gần nhất so với cùng quý năm trước (%).", "%", 15, None, limit=(-1000, 10_000))
_fund("eps_growth_q", "eps_growth_q", "growth", "Tăng trưởng EPS quý gần nhất",
      "EPS quý gần nhất so với cùng quý năm trước (%), chữ C của CANSLIM.", "%", 20, None, limit=(-1000, 10_000))
_fund("current_ratio", "current_ratio", "health", "Thanh toán hiện hành", "Tài sản ngắn hạn ÷ nợ ngắn hạn (lần); trên 1 là đủ trả nợ.",
      "lần", 1, None, step=0.1, limit=(0, 100), digits=2)
_fund("quick_ratio", "quick_ratio", "health", "Thanh toán nhanh", "(Tài sản ngắn hạn − hàng tồn kho) ÷ nợ ngắn hạn (lần).", "lần",
      0.8, None, step=0.1, limit=(0, 100), digits=2)
_fund("debt_to_assets", _ratio_of("total_debt", "total_assets"), "health", "Nợ vay/Tổng tài sản",
      "Nợ vay ÷ tổng tài sản (%); thấp là ít đòn bẩy.", "%", None, 40, step=5, limit=(0, 100))
_fund("free_cash_flow", "free_cash_flow", "health", "Dòng tiền tự do 4 quý",
      "Dòng tiền hoạt động − chi đầu tư tài sản cố định, 4 quý (tỷ đồng); dương là doanh nghiệp tự tạo ra tiền.", "tỷ", 0, None,
      step=10, scale=BILLION, limit=(-1_000_000, 1_000_000), digits=0)
_fund("beta", "beta", "shares", "Beta 1 năm", "Độ nhạy của giá so với thị trường: trên 1 là biến động mạnh hơn VN-Index.", "",
      None, 1, step=0.1, limit=(-10, 10), digits=2)
_fund("shares_outstanding", "shares_outstanding", "shares", "Số cổ phiếu lưu hành", "Cổ phiếu đang lưu hành (triệu cổ phiếu).",
      "triệu cp", 100, None, step=10, scale=1e6, limit=(0, 100_000), digits=0)
_fund("free_float", _ratio_of("float_shares", "shares_outstanding"), "shares", "Tỷ lệ cổ phiếu tự do chuyển nhượng",
      "Cổ phiếu tự do chuyển nhượng ÷ cổ phiếu lưu hành (%); thấp là hàng trôi nổi ít.", "%", 30, None, step=5, limit=(0, 100))


@criterion("valuation_vs_sector", "fundamental", "valuation", "Định giá so với ngành",
           "P/E (hoặc P/B) của mã ÷ trung vị của nhóm ngành (chỉ tính các mã có chỉ số dương). Dưới 1 là rẻ hơn mặt bằng ngành; "
           "nhóm có ít hơn 5 mã thì không xét.",
           [P("metric", "Chỉ số", "choice", "pe", options=[("pe", "P/E"), ("pb", "P/B")]),
            P("max", "Tối đa (lần trung vị ngành)", "float", 1, 0.1, 5, 0.05)],
           bars=lambda p: 1, unit="lần", needs="fundamental")
def _valuation_vs_sector(s, f, p, ctx):
    v = f.get(p["metric"]) if f else None
    med = ctx.get("sector_median", {}).get(p["metric"], {}).get(ctx.get("group"))
    name = "P/E" if p["metric"] == "pe" else "P/B"
    if v is None or v <= 0:
        return None, None, f"Chưa có {name} dương"
    if not med:
        return None, None, f"Nhóm ngành chưa đủ mã để so {name}"
    r = v / med
    return r <= p["max"], r, f"{name} {vn(v, 1)} = {vn(r, 2)}× trung vị ngành ({vn(med, 1)})"


def sector_medians(funds, groups, metrics=("pe", "pb"), min_peers=5):
    """{chỉ số: {nhóm ngành: trung vị}} trên các mã có chỉ số dương; nhóm ít hơn min_peers mã thì bỏ."""
    out = {}
    for m in metrics:
        buckets = {}
        for ticker, f in funds.items():
            g, v = groups.get(ticker), f.get(m)
            if g and v is not None and v > 0:
                buckets.setdefault(g, []).append(v)
        out[m] = {g: median(vs) for g, vs in buckets.items() if len(vs) >= min_peers}
    return out


# ========== Bộ lọc mẫu ==========
# Mỗi mẫu là một spec đầy đủ như người dùng tự dựng (services/filters.py: normalize_spec). required: điều kiện bắt buộc khi
# logic là "min" hoặc "any". Nhóm chỉ báo (Trade, Cường độ...) theo GROUPS của static/js/indicators/groups.js; nhóm 4 (Tương quan)
# có từ 26/12/2026 khi bộ lọc lấy nến VN-Index từ VNDirect.
LIQUID = {"id": "value_avg", "params": {"n": 20, "min": 1}, "required": True}


def _liquid(min_value):
    return {"id": "value_avg", "params": {"n": 20, "min": min_value}, "required": True}


PRESETS = [
    # ---- Đã backtest (31/12/2026): chọn bằng số liệu 2018–2022, kiểm lại trên 2023–2026 (loc_backtest/, docs/bo-loc-va-tin-hieu.md mục 7).
    # Trang Tín hiệu dùng bốn bộ này (signals.py: TESTED_PRESETS). Đổi điều kiện thì phải đo lại và sửa BACKTEST bên dưới.
    {"id": "bt_dry_base", "category": "Đã backtest", "name": "Nền khô gần đỉnh",
     "desc": "Dải Bollinger co hẹp nhất 60 phiên, KL TB5 ≤ 0,7 TB20, cách đỉnh 52 tuần không quá 15%, GTGD ≥ 3 tỷ. Ít mã, đều nhất.",
     "spec": {"logic": "all", "conditions": [
         {"id": "bb_squeeze", "params": {"n": 60}}, {"id": "volume_dry", "params": {"short": 5, "long": 20, "max": 0.7}},
         {"id": "near_high", "params": {"n": 250, "within": 15}}, _liquid(3)]}},
    {"id": "bt_leader", "category": "Đã backtest", "name": "Sát đỉnh 52 tuần, ít giật",
     "desc": "Cách đỉnh 52 tuần không quá 5%, ATR ≤ 4,5% giá, SuperTrend (10, 3) tăng, GTGD ≥ 3 tỷ.",
     "spec": {"logic": "all", "conditions": [
         {"id": "near_high", "params": {"n": 250, "within": 5}}, {"id": "atr_pct", "params": {"min": 0, "max": 4.5}},
         {"id": "supertrend", "params": {"state": "up"}}, _liquid(3)]}},
    {"id": "bt_money", "category": "Đã backtest", "name": "Tiền vào, trên hai dao găm",
     "desc": "GTGD 5 phiên ≥ 1,3 lần trước đó, giá trên cả hai dao găm, ATR ≤ 4,5% giá, GTGD ≥ 3 tỷ.",
     "spec": {"logic": "all", "conditions": [
         {"id": "value_ratio", "params": {"n": 5, "base": 20, "min": 1.3}}, {"id": "dagger"},
         {"id": "atr_pct", "params": {"min": 0, "max": 4.5}}, _liquid(3)]}},
    {"id": "bt_band", "category": "Đã backtest", "name": "Mạnh hơn VN-Index, dải BB mở",
     "desc": "60 phiên tăng hơn VN-Index, dải Bollinger đang mở rộng theo hướng lên, ATR ≤ 4,5% giá, GTGD ≥ 3 tỷ.",
     "spec": {"logic": "all", "conditions": [
         {"id": "rs_index", "params": {"n": 60, "min": 0}}, {"id": "bb_expand"},
         {"id": "atr_pct", "params": {"min": 0, "max": 4.5}}, _liquid(3)]}},
    # ---- Kỹ thuật
    {"id": "breakout_volume", "category": "Kỹ thuật", "name": "Vượt đỉnh 20 phiên kèm khối lượng",
     "desc": "Đóng cửa phá đỉnh 20 phiên, KL ≥ 1,5 lần TB20, GTGD TB20 ≥ 3 tỷ.",
     "spec": {"logic": "all", "conditions": [
         {"id": "breakout_high", "params": {"n": 20, "within": 1}},
         {"id": "volume_spike", "params": {"n": 20, "ratio": 1.5}}, _liquid(3)]}},
    {"id": "golden_cross", "category": "Kỹ thuật", "name": "Golden cross MA50 / MA200",
     "desc": "SMA50 cắt lên SMA200 trong 5 phiên, thanh khoản ≥ 1 tỷ.",
     "spec": {"logic": "all", "conditions": [
         {"id": "ma_cross", "params": {"kind": "SMA", "short": 50, "long": 200, "direction": "up", "within": 5}}, LIQUID]}},
    {"id": "rsi_rebound", "category": "Kỹ thuật", "name": "RSI thoát quá bán",
     "desc": "RSI14 cắt lên 30 trong 3 phiên, thanh khoản ≥ 1 tỷ.",
     "spec": {"logic": "all", "conditions": [
         {"id": "rsi_cross", "params": {"period": 14, "level": 30, "direction": "up", "within": 3}}, LIQUID]}},
    {"id": "macd_early", "category": "Kỹ thuật", "name": "MACD cắt lên Signal dưới 0",
     "desc": "Tín hiệu đảo chiều sớm: MACD cắt lên Signal khi còn dưới 0, trong 3 phiên.",
     "spec": {"logic": "all", "conditions": [
         {"id": "macd_cross", "params": {"direction": "up", "within": 3, "zone": "below"}}, LIQUID]}},
    {"id": "strong_uptrend", "category": "Kỹ thuật", "name": "Xu hướng tăng mạnh",
     "desc": "MA10 > MA20 > MA50, ADX ≥ 25 với DI+ > DI−, giá trên mây Ichimoku, GTGD ≥ 3 tỷ.",
     "spec": {"logic": "all", "conditions": [
         {"id": "ma_stack", "params": {"short": 10, "mid": 20, "long": 50, "direction": "up"}},
         {"id": "adx_trend", "params": {"min": 25, "direction": "up"}},
         {"id": "ichimoku", "params": {"state": "above_cloud"}}, _liquid(3)]}},
    {"id": "ichimoku_break", "category": "Kỹ thuật", "name": "Giá vượt mây Ichimoku",
     "desc": "Đóng cửa vượt lên trên mây (9 – 17 – 26) trong 3 phiên, Tenkan trên Kijun.",
     "spec": {"logic": "all", "conditions": [
         {"id": "ichimoku", "params": {"state": "break_cloud_up", "within": 3}},
         {"id": "ichimoku", "params": {"state": "above_kijun"}}, LIQUID]}},
    {"id": "tight_base", "category": "Kỹ thuật", "name": "Nền tích lũy chặt",
     "desc": "Dải Bollinger co hẹp nhất 60 phiên, KL TB5 ≤ 0,7 TB20, giá trên MA50.",
     "spec": {"logic": "all", "conditions": [
         {"id": "bb_squeeze", "params": {"n": 60}}, {"id": "volume_dry", "params": {"short": 5, "long": 20, "max": 0.7}},
         {"id": "price_vs_ma", "params": {"n": 50, "position": "above"}}, LIQUID]}},
    {"id": "pa_break", "category": "Kỹ thuật", "name": "Price Action: phá đỉnh cấu trúc",
     "desc": "Đóng cửa phá đỉnh xoay gần nhất trong 3 phiên (BOS hoặc đảo chiều cấu trúc), KL ≥ 1,2 lần TB20.",
     "spec": {"logic": "all", "conditions": [
         {"id": "pa_structure", "params": {"state": "break_up", "within": 3}},
         {"id": "volume_spike", "params": {"ratio": 1.2}}, LIQUID]}},
    {"id": "pa_spring", "category": "Kỹ thuật", "name": "Price Action: quét đáy rồi quay lên",
     "desc": "Râu nến lấy thanh khoản dưới đáy xoay rồi đóng cửa trở lại trong 5 phiên gần nhất.",
     "spec": {"logic": "all", "conditions": [{"id": "pa_sweep", "params": {"direction": "low", "within": 5}}, LIQUID]}},
    # ---- Ichimoku Trịnh Phát (tài liệu ITP Club; thêm 28/12/2026)
    {"id": "itp_buy", "category": "Ichimoku Trịnh Phát", "name": "ITP: 5 chiến lược mua",
     "desc": "Một trong 5 chiến lược mua của tài liệu (như trang Tín hiệu), Chikou thoáng, GTGD ≥ 1 tỷ.",
     "spec": {"logic": "all", "conditions": [{"id": "ichimoku_tp", "params": {"strategy": "any"}}, LIQUID]}},
    {"id": "itp_steps_bull", "category": "Ichimoku Trịnh Phát", "name": "ITP: 5 bước đồng thuận tăng",
     "desc": "Ao sen trên mây, Tenkan trên Kijun, Chikou trên mây và thoáng, giá trên cả hai dao găm và Kijun (đủ 4/4).",
     "spec": {"logic": "all", "conditions": [{"id": "itp_steps", "params": {"direction": "bull", "min": 4}}, LIQUID]}},
    {"id": "itp_hotel_buy", "category": "Ichimoku Trịnh Phát", "name": "ITP: Khách sạn, điều chỉnh về Kijun",
     "desc": "Xu hướng tăng (ao sen trên mây), giá vừa đi xa Kijun ≥ 3 ATR rồi điều chỉnh về chạm Kijun, đóng cửa chưa thủng.",
     "spec": {"logic": "all", "conditions": [{"id": "itp_hotel", "params": {"state": "up_kijun"}},
                                             {"id": "itp_trend", "params": {"state": "up"}}, LIQUID]}},
    {"id": "itp_swords_soon", "category": "Ichimoku Trịnh Phát", "name": "ITP: song kiếm sắp hợp",
     "desc": "Xu hướng tăng, 2 kiếm sẽ chập trong 5 phiên tới nếu giá đứng yên (định thời gian): chờ phá đỉnh để vào song kiếm.",
     "spec": {"logic": "all", "conditions": [{"id": "itp_timing", "params": {"state": "swords_merge", "horizon": 5}},
                                             {"id": "itp_trend", "params": {"state": "up"}}, LIQUID]}},
    {"id": "itp_weekly_daily", "category": "Ichimoku Trịnh Phát", "name": "ITP đa khung: tuần tăng, ngày vượt mây",
     "desc": "Xu hướng tuần tăng (ao sen tuần trên mây tuần) và chiến lược Vượt mây ở khung ngày (Chikou vừa vượt mây và ao sen "
             "trong 3 phiên, không còn dao găm phía trên).",
     "spec": {"logic": "all", "conditions": [{"id": "itp_weekly", "params": {"state": "trend_up"}},
                                             {"id": "ichimoku_tp", "params": {"strategy": "cloud", "gate": "no"}}, LIQUID]}},
    {"id": "itp_exit", "category": "Ichimoku Trịnh Phát", "name": "ITP: tín hiệu bán (loại mã xấu)",
     "desc": "Một trong 5 chiến lược bán: chạm kháng cự dao găm, song kiếm giảm, chui mây, breakdown, cường độ yếu phía tăng.",
     "spec": {"logic": "all", "conditions": [{"id": "itp_sell", "params": {"strategy": "any"}}, LIQUID]}},
    # ---- Tâm lý, Fibonacci (thêm 28/12/2026)
    {"id": "mood_reversal", "category": "Tâm lý & Fibonacci", "name": "Qua hoảng loạn, Bạch tuộc mở",
     "desc": "Mã vừa qua hoảng loạn (PSY12 từng ≤ 25 với Ulcer10 > 5 trong 10 phiên, nay PSY trên 25 và Ulcer giảm), Bạch tuộc thắt "
             "rồi mở trong 5 phiên: đạt cả hai.",
     "spec": {"logic": "all", "conditions": [{"id": "mood_contrarian", "params": {"state": "panic_ease"}},
                                             {"id": "bachtuoc", "params": {"state": "squeeze_open", "within": 5}}, LIQUID]}},
    {"id": "market_panic_dagger", "category": "Tâm lý & Fibonacci", "name": "Thị trường hoảng loạn, mã về dao găm",
     "desc": "VN-Index hoảng loạn hoặc vừa qua hoảng loạn (ngược dòng tâm lý) và mã chạm hỗ trợ Ichimoku mạnh (dao găm / Kijun "
             "phẳng, mây dày).",
     "spec": {"logic": "min", "min_match": 3, "conditions": [  # 2 điều kiện bắt buộc + một trong hai trạng thái thị trường
         {"id": "market_mood", "params": {"state": "panic"}}, {"id": "market_mood", "params": {"state": "panic_ease"}},
         {"id": "itp_level", "params": {"state": "at_strong_support"}, "required": True}, LIQUID]}},
    {"id": "fib_golden_bounce", "category": "Tâm lý & Fibonacci", "name": "Fibonacci: bật lên từ mức tỷ lệ vàng",
     "desc": "Giá thấp chạm mức Fibonacci tỷ lệ vàng (0,382; 0,618 thoái lui hoặc mở rộng) rồi đóng cửa trên, lời / lỗ tới kháng "
             "cự Fibonacci kế tiếp ≥ 2.",
     "spec": {"logic": "all", "conditions": [{"id": "fib_level", "params": {"state": "support_touch", "levels": "golden"}},
                                             {"id": "fib_level", "params": {"state": "reward_risk", "levels": "all", "ratio": 2}},
                                             LIQUID]}},
    # ---- Nhóm chỉ báo trên biểu đồ
    {"id": "group_trade", "category": "Nhóm chỉ báo", "name": "Nhóm 1: Trade",
     "desc": "Giá trên mây, RSI 50–70, MFI 50–80, MACD trên Signal, giá trên dải giữa BB: đạt ít nhất 4/5.",
     "spec": {"logic": "min", "min_match": 4, "conditions": [
         {"id": "ichimoku", "params": {"state": "above_cloud"}}, {"id": "rsi_range", "params": {"min": 50, "max": 70}},
         {"id": "mfi_range", "params": {"min": 50, "max": 80}}, {"id": "macd_state", "params": {"state": "above_signal"}},
         {"id": "bb_position", "params": {"position": "above_mid"}}, LIQUID]}},
    {"id": "group_strength", "category": "Nhóm chỉ báo", "name": "Nhóm 2: Cường độ",
     "desc": "Giá trên mây, ADX ≥ 20 với DI+ > DI−, Aroon Up ≥ 70 và Down ≤ 30, giá trên dải giữa BB.",
     "spec": {"logic": "all", "conditions": [
         {"id": "ichimoku", "params": {"state": "above_cloud"}}, {"id": "adx_trend", "params": {"min": 20, "direction": "up"}},
         {"id": "aroon", "params": {"direction": "up"}}, {"id": "bb_position", "params": {"position": "above_mid"}}, LIQUID]}},
    {"id": "group_mood", "category": "Nhóm chỉ báo", "name": "Nhóm 3: Tâm lý bi quan",
     "desc": "PSY12 ≤ 25 và Ulcer10 trên 5: thị trường bi quan, giá bị bán mạnh. Chỉ là vùng để theo dõi, nên xem thêm RSI.",
     "spec": {"logic": "all", "conditions": [
         {"id": "psy", "params": {"max": 25}}, {"id": "ulcer", "params": {"position": "above", "level": 5}}, LIQUID]}},
    {"id": "group_relation", "category": "Nhóm chỉ báo", "name": "Nhóm 4: Tương quan",
     "desc": "Giá trên mây, tương quan 20 phiên với VN-Index ≥ 0,5, giá trên dải giữa BB, giá trên POC (VPVR 120 phiên): đạt ít "
             "nhất 3/4.",
     "spec": {"logic": "min", "min_match": 3, "conditions": [
         {"id": "ichimoku", "params": {"state": "above_cloud"}}, {"id": "correlation", "params": {"period": 20, "min": 0.5}},
         {"id": "bb_position", "params": {"position": "above_mid"}}, {"id": "vpvr", "params": {"state": "above_poc"}}, LIQUID]}},
    {"id": "group_west", "category": "Nhóm chỉ báo", "name": "Nhóm 5: Phương tây",
     "desc": "Giá trên MA50, MA50 trên MA200, RSI 50–70, MACD trên Signal.",
     "spec": {"logic": "all", "conditions": [
         {"id": "price_vs_ma", "params": {"n": 50, "position": "above"}},
         {"id": "ma_vs_ma", "params": {"short": 50, "long": 200, "position": "above"}},
         {"id": "rsi_range", "params": {"min": 50, "max": 70}}, {"id": "macd_state", "params": {"state": "above_signal"}}, LIQUID]}},
    {"id": "group_market", "category": "Nhóm chỉ báo", "name": "Nhóm 6: Thị trường",
     "desc": "SuperTrend (12, 2) tăng, RVGI trên Signal, VI+ trên VI− (12), giá trên dải giữa BB22: đạt ít nhất 3/4.",
     "spec": {"logic": "min", "min_match": 3, "conditions": [
         {"id": "supertrend", "params": {"period": 12, "factor": 2, "state": "up"}},
         {"id": "rvgi", "params": {"period": 10, "state": "above_signal"}},
         {"id": "vortex", "params": {"period": 12, "state": "plus_above"}},
         {"id": "bb_position", "params": {"period": 22, "position": "above_mid"}}, LIQUID]}},
    # ---- Cơ bản
    {"id": "quality", "category": "Cơ bản", "name": "Doanh nghiệp tốt",
     "desc": "ROE ≥ 15%, tăng trưởng EPS ≥ 10%, nợ/vốn chủ ≤ 1, biên lợi nhuận ròng ≥ 10%.",
     "spec": {"logic": "all", "conditions": [
         {"id": "roe", "params": {"min": 15}}, {"id": "eps_growth", "params": {"min": 10}},
         {"id": "debt_to_equity", "params": {"max": 1}}, {"id": "net_margin", "params": {"min": 10}}, LIQUID]}},
    {"id": "cheap_vs_sector", "category": "Cơ bản", "name": "Rẻ so với ngành",
     "desc": "P/E ≤ 0,8 lần và P/B ≤ 1 lần trung vị nhóm ngành, ROE ≥ 10%.",
     "spec": {"logic": "all", "conditions": [
         {"id": "valuation_vs_sector", "params": {"metric": "pe", "max": 0.8}},
         {"id": "valuation_vs_sector", "params": {"metric": "pb", "max": 1}}, {"id": "roe", "params": {"min": 10}}, LIQUID]}},
    {"id": "dividend", "category": "Cơ bản", "name": "Cổ tức cao",
     "desc": "Tỷ suất cổ tức ≥ 5%, vốn hóa ≥ 1.000 tỷ, P/E dưới 15.",
     "spec": {"logic": "all", "conditions": [
         {"id": "dividend_yield", "params": {"min": 5}}, {"id": "market_cap", "params": {"min": 1000}},
         {"id": "pe", "params": {"min": 0, "max": 15}}, LIQUID]}},
    {"id": "growth", "category": "Cơ bản", "name": "Tăng trưởng mạnh",
     "desc": "Tăng trưởng EPS ≥ 20%, doanh thu ≥ 15%, ROE ≥ 12%.",
     "spec": {"logic": "all", "conditions": [
         {"id": "eps_growth", "params": {"min": 20}}, {"id": "revenue_growth", "params": {"min": 15}},
         {"id": "roe", "params": {"min": 12}}, LIQUID]}},
    # ---- Dòng tiền
    {"id": "money_in", "category": "Dòng tiền", "name": "Dòng tiền vào mạnh",
     "desc": "Dòng tiền 20 phiên ≥ 0,2, GTGD TB5 ≥ 1,3 lần trước đó, CMF ≥ 0,05, OBV trên EMA20: đạt ít nhất 3/4.",
     "spec": {"logic": "min", "min_match": 3, "conditions": [
         {"id": "money_flow", "params": {"n": 20, "min": 0.2}}, {"id": "value_ratio", "params": {"n": 5, "base": 20, "min": 1.3}},
         {"id": "cmf", "params": {"min": 0.05}}, {"id": "obv_trend", "params": {"state": "above_ema", "period": 20}}, _liquid(2)]}},
    {"id": "big_money", "category": "Dòng tiền", "name": "Tiền lớn vào đẩy giá",
     "desc": "Phiên cuối tăng ≥ 2% với KL ≥ 2 lần TB20, CMF dương, GTGD ≥ 3 tỷ.",
     "spec": {"logic": "all", "conditions": [
         {"id": "price_volume_up", "params": {"min": 2, "ratio": 2}}, {"id": "cmf", "params": {"min": 0}}, _liquid(3)]}},
    {"id": "foreign_buy", "category": "Dòng tiền", "name": "Khối ngoại mua ròng (trong phiên)",
     "desc": "Khối ngoại mua ròng ≥ 3 tỷ hôm nay (cần giá trong phiên từ VPS), GTGD ≥ 5 tỷ.",
     "spec": {"logic": "all", "conditions": [{"id": "foreign_net", "params": {"direction": "buy", "min": 3}}, _liquid(5)]}},
    # ---- Kết hợp ba nhóm
    {"id": "combo", "category": "Kết hợp", "name": "Kỹ thuật + Cơ bản + Dòng tiền",
     "desc": "Giá trên mây, MACD trên Signal, ROE ≥ 12%, P/E 0–20, dòng tiền 20 phiên ≥ 0,1: đạt ít nhất 4/5, GTGD ≥ 3 tỷ bắt buộc.",
     "spec": {"logic": "min", "min_match": 4, "conditions": [
         {"id": "ichimoku", "params": {"state": "above_cloud"}}, {"id": "macd_state", "params": {"state": "above_signal"}},
         {"id": "roe", "params": {"min": 12}}, {"id": "pe", "params": {"min": 0, "max": 20}},
         {"id": "money_flow", "params": {"min": 0.1}}, _liquid(3)]}},
]

PRESET_IDS = {p["id"]: p for p in PRESETS}
TESTED = "Đã backtest"  # tên nhóm của bốn mẫu trang Tín hiệu dùng
SELL_PRESETS = frozenset({"itp_exit"})  # mẫu tìm mã xấu: không tính là "đang đạt bộ lọc" của một mã

# Kết quả đo trên quá khứ của từng mẫu (loc_backtest/danh_gia.py bang, đo 31/12/2026): mẫu -> (2018–2022, 2023–2026), mỗi giai đoạn là (số
# lệnh, % lệnh lời, lãi bình quân mỗi lệnh sau phí 0,35%, tổng lời ÷ tổng lỗ, hơn mua mọi mã cùng ngày bao nhiêu điểm %). Mua giá mở cửa phiên sau,
# bán khi đóng cửa lỗ 4% hoặc dưới MA20, giữ tối đa 60 phiên, GTGD ≥ 3 tỷ. Khóa "" là mua mọi mã. Mẫu có điều kiện cơ bản, khối ngoại, giá trong
# phiên không có ở đây vì kho không lưu số quá khứ. market_panic_dagger dồn vào vài đợt hoảng loạn nên số đẹp mà ít ý nghĩa.
BACKTEST_PERIODS = ("2018–2022", "2023–2026")
BACKTEST = {
    "": ((38268, 41, 0.28, 1.1, -0.43), (37779, 37, -0.25, 0.88, -0.06)),
    "bt_dry_base": ((857, 36, 2.56, 2.29, 1.06), (691, 35, 1.09, 1.66, 1.12)),
    "bt_leader": ((3002, 38, 3.48, 2.24, 1.19), (2659, 31, 0.17, 1.06, 0.53)),
    "bt_money": ((4526, 36, 2.51, 1.84, 0.51), (4744, 33, 0.33, 1.11, 0.26)),
    "bt_band": ((2904, 37, 3.16, 1.96, 1.02), (2965, 32, 0.25, 1.07, 0.17)),
    "breakout_volume": ((4602, 34, 2.07, 1.52, 0.02), (4063, 28, -0.44, 0.89, -0.4)),
    "golden_cross": ((901, 35, 1.98, 1.64, 0.86), (1288, 34, -0.02, 0.99, -0.29)),
    "rsi_rebound": ((3756, 40, -0.73, 0.79, -0.95), (2849, 42, -0.37, 0.82, -0.45)),
    "macd_early": ((4992, 34, 1.22, 1.42, -0.33), (5382, 29, -0.15, 0.94, 0.02)),
    "strong_uptrend": ((4289, 34, 2.85, 1.76, 0.93), (3933, 30, 0.17, 1.05, 0.12)),
    "ichimoku_break": ((2725, 34, 1.89, 1.58, 0.18), (2578, 28, -0.23, 0.93, 0.01)),
    "tight_base": ((1313, 35, 1.95, 1.84, 0.6), (1218, 34, 0.83, 1.47, 0.36)),
    "pa_break": ((5800, 34, 2.11, 1.58, 0.01), (5483, 27, -0.49, 0.86, -0.46)),
    "pa_spring": ((14959, 39, -0.6, 0.8, -0.86), (14312, 39, -0.36, 0.81, -0.11)),
    "itp_buy": ((4344, 36, 1.6, 1.52, -0.2), (3883, 34, 0.53, 1.19, 0.48)),
    "itp_steps_bull": ((5425, 35, 2.78, 1.81, 0.68), (4839, 31, 0.12, 1.04, 0.13)),
    "itp_hotel_buy": ((1341, 37, 1.08, 1.29, -0.33), (836, 36, 0.1, 1.03, 0.27)),
    "itp_swords_soon": ((3815, 37, 1.14, 1.39, 0.17), (4098, 33, -0.18, 0.93, 0.01)),
    "itp_weekly_daily": ((2560, 34, 2.04, 1.63, 0.15), (1899, 32, 0.05, 1.02, 0.46)),
    "mood_reversal": ((2626, 37, 0.15, 1.04, -1.07), (2078, 35, -0.43, 0.81, -0.39)),
    "market_panic_dagger": ((682, 33, -0.37, 0.89, -0.72), (443, 56, 3.85, 4.16, -0.04)),
    "fib_golden_bounce": ((9466, 38, 0.62, 1.22, -0.53), (9585, 34, -0.42, 0.83, -0.19)),
    "group_trade": ((13972, 35, 1.63, 1.55, 0.09), (13998, 29, -0.11, 0.96, 0.06)),
    "group_strength": ((5029, 35, 2.88, 1.8, 0.73), (4472, 30, -0.04, 0.99, -0.05)),
    "group_mood": ((8983, 44, -0.31, 0.91, -0.7), (6816, 44, -0.3, 0.86, -0.25)),
    "group_relation": ((19890, 40, 1.26, 1.46, -0.06), (19430, 34, -0.09, 0.96, 0.08)),
    "group_west": ((5318, 35, 2.75, 1.82, 0.65), (4556, 29, -0.34, 0.9, -0.06)),
    "group_market": ((16432, 35, 1.43, 1.51, 0.05), (17096, 30, -0.13, 0.95, 0.03)),
    "money_in": ((16365, 38, 1.16, 1.4, -0.11), (15207, 32, -0.16, 0.94, 0.03)),
    "big_money": ((4702, 34, 2.02, 1.51, 0.11), (3767, 28, -0.4, 0.9, -0.18)),
}


def backtest_of(preset_id):
    """[{period, trades, win, avg, pf, excess}] của một mẫu cho giao diện, None nếu chưa đo được."""
    got = BACKTEST.get(preset_id)
    return got and [dict(zip(("period", "trades", "win", "avg", "pf", "excess"), (name, *row))) for name, row in zip(BACKTEST_PERIODS, got)]

# Chỉ báo của biểu đồ (id đăng ký trong static/js/indicators/) mà mỗi tiêu chí đọc, và tham số chỉ báo -> tham số tiêu chí.
# Trang Bộ lọc dựng tab "Nhóm chỉ báo" theo đúng các nhóm người dùng cài trên biểu đồ (indicators/groups.js, kể cả nhóm tự tạo):
# mỗi chỉ báo trong nhóm hiện các tiêu chí ở đây, bấm thêm thì điền sẵn tham số của chỉ báo đó (MA 200 -> n = 200).
_MA = {"type": "kind", "period": "n"}
_P = {"period": "period"}
_MACD = {"fast": "fast", "slow": "slow", "signal": "signal"}
_BB = {"period": "period", "mult": "mult"}
_VOL = {"maLength": "n"}
INDICATORS = {
    "volume": {"volume_spike": _VOL, "price_volume_up": _VOL, "volume_dry": {}, "volume_avg": _VOL, "value_avg": _VOL,
               "value_last": {}, "value_ratio": {}},
    "ichimoku-forecast": {"ichimoku": {"tenkan": "tenkan", "kijun": "kijun"}, "dagger": {}, "ichimoku_tp": {}, "itp_sell": {},
                          "itp_steps": {}, "itp_trend": {}, "itp_state": {}, "itp_chikou": {}, "itp_level": {}, "itp_hotel": {},
                          "itp_timing": {}, "itp_weekly": {}, "entry_dagger": {}},
    # Chỉ báo cũ, đã nhập vào ichimoku-forecast (31/12/2026): chỉ còn trong nhóm người dùng tự sửa trước đó.
    "ichimoku": {"ichimoku": {"tenkan": "tenkan", "kijun": "kijun"}, "dagger": {}, "itp_trend": {}, "itp_state": {}, "itp_chikou": {},
                 "itp_hotel": {}, "itp_timing": {}},
    "rsi": {"rsi_range": _P, "rsi_cross": _P, "divergence": {}},
    "mfi": {"mfi_range": _P, "mfi_cross": _P, "divergence": {}},
    "macd": {"macd_cross": _MACD, "macd_state": _MACD, "macd_zero": _MACD, "divergence": {}},
    "bollinger": {"bb_position": _BB, "bb_percent": _BB, "bb_squeeze": _BB, "bb_expand": _BB},
    "vpvr": {"vpvr": {"rows": "rows", "va": "va"}},
    "dmi": {"adx_trend": _P, "adx_move": _P, "di_cross": _P},
    "aroon": {"aroon": _P, "aroon_signal": _P},
    "correlation": {"correlation": _P, "rs_index": {}, "rs_rank": {}},
    "ma": {"price_vs_ma": _MA, "price_cross_ma": _MA, "ma_distance": _MA, "ma_slope": _MA, "ma_vs_ma": {"type": "kind"},
           "ma_cross": {"type": "kind"}, "ma_stack": {"type": "kind"}},
    "supertrend": {"supertrend": {"period": "period", "factor": "factor"}},
    "rvgi": {"rvgi": _P},
    "vortex": {"vortex": _P},
    "psy": {"psy": _P, "psy_cross": _P, "mood_contrarian": {"period": "psy", "upper": "high", "lower": "low"},
            "market_mood": {"period": "psy", "upper": "high", "lower": "low"}},
    "ulcer": {"ulcer": {"period": "period", "threshold": "level"}, "mood_contrarian": {"period": "ulcer", "threshold": "level"},
              "market_mood": {"period": "ulcer", "threshold": "level"}},
    "bachtuoc": {"bachtuoc": {"inner": "inner", "outer": "outer", "trend": "trend"}},
    "smc": {"pa_structure": {}, "pa_sweep": {}, "smc_zone": {}},
    # Chỉ báo biểu đồ thêm 01/01/2027 mà bộ lọc đã có tiêu chí cùng công thức; các chỉ báo thêm khác chưa lọc được.
    "stochastic": {"stoch_cross": {"period": "period", "smooth": "smooth"}, "stoch_range": {"period": "period", "smooth": "smooth"}},
    "adx": {"adx_trend": _P, "adx_move": _P, "di_cross": _P},
    "atr-percent": {"atr_pct": _P},
    "obv": {"obv_trend": {"ma": "period"}},
    "cmf": {"cmf": _P},
    "donchian": {"near_high": {"period": "n"}, "breakout_high": {"period": "n"}},
    "year-range": {"near_high": {"period": "n"}, "breakout_high": {"period": "n"}},
    "roc": {"change_n": {"period": "n"}},
    "rel-strength": {"rs_index": {}, "rs_rank": {}},
    "fibonacci": {"fib_level": {"lookback": "lookback"}, "fib_zone": {"lookback": "lookback"}},
}


def public_catalog():
    """Danh mục gửi giao diện / trợ lý AI: bỏ hàm, giữ id, mô tả, tham số."""
    return {
        "groups": GROUPS,
        "criteria": [{k: v for k, v in c.items() if k not in ("test", "bars")} for c in CRITERIA.values()],
        "presets": [{**p, "backtest": backtest_of(p["id"])} for p in PRESETS],
        # Danh sách [[id tiêu chí, {tham số chỉ báo: tham số tiêu chí}], ...] để giữ thứ tự (jsonify sắp khóa theo chữ cái)
        "indicators": {d: [[cid, m] for cid, m in crits.items()] for d, crits in INDICATORS.items()},
    }
