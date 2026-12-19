"""Mô phỏng đường dự phóng Ichimoku (Mẫu 1 Trịnh Phát) và chạy lại từng thời điểm quá khứ.

Chạy (từ thư mục gốc dự án, không cần cài thêm gói):

    .venv\\Scripts\\python.exe ichimoku_forecast\\mo_phong_backtest.py
    .venv\\Scripts\\python.exe ichimoku_forecast\\mo_phong_backtest.py HPG SSI VCB --phien 500
    .venv\\Scripts\\python.exe ichimoku_forecast\\mo_phong_backtest.py --manh

--manh tự chọn mã mạnh, được đánh giá cao TẠI HÔM NAY (xem pick_strong) và xếp hạng chúng ở đầu trang.

Kết quả: một trang HTML tự chứa (mở bằng trình duyệt, không cần mạng) có thanh kéo chọn "ngày dự báo".
Tại mỗi ngày, trang vẽ đường dự phóng 26 phiên tính bằng dữ liệu TỚI NGÀY ĐÓ, đặt cạnh giá và các
đường Ichimoku đã thực sự diễn ra sau đó.

Nút "Thử đoán 10 phiên": lùi về 10 nến trước, che hết những gì xảy ra sau mốc, người xem đoán tăng hay giảm
rồi kéo thanh tiến độ để mở từng nến và so với đường dự phóng.

Sáu khung: 15 phút, 1 giờ, 4 giờ, ngày, tuần, tháng. Mỗi khung tính riêng, "26 phiên" ở khung nào là
26 nến của khung đó.

Đường giá đi nửa quãng về Kijun trong 17 nến (project_balance). Đây là cách người dùng chọn: ít sai hơn đường
theo đà 20 nến, nhưng KHÔNG đoán đúng hướng hơn tung đồng xu và vẫn sai hơn một chút so với coi giá đứng yên.

Kèm ba thứ đọc từ biểu đồ, KHÔNG dùng để vẽ đường dự phóng, chỉ hiện ra (kéo giá theo chúng thì sai số tăng):
    mây mỏng    chỗ mây mỏng hoặc đổi màu trong 26 nến tới của các khung 1 giờ tới 1 tháng (thin_cloud)
    khe mây     giá vừa vượt mây, mây phía trước xoắn ở chỗ mỏng: hướng từ giá tới khe đó (cloud_gap);
                nhiều khung cùng có khe thì lấy hướng được nhiều khung nhất (vote)
    xu hướng    đỉnh và đáy cao dần / thấp dần, hai trendline nối 2 đỉnh và 2 đáy gần nhất (trend)

Dữ liệu: giá điều chỉnh, lấy từ VNDirect qua HistoryClient của app (cùng nguồn biểu đồ web).
Không đọc và không ghi DB. Chỉ lấy hai loại nến rồi tự gộp:
    nến ngày    → ngày, tuần, tháng
    nến 15 phút → 15 phút, 1 giờ, 4 giờ (mỗi phiên hai nến: sáng, chiều). Không dùng nến 1 giờ của nguồn
                  vì có phiên nó thiếu đợt ATC nên sai giá đóng cửa.

Công thức (CONTEXT_CLAUDE_CODE.md mục 5), cho mỗi đường chu kỳ N, dự báo h = 1…26 phiên tới:
    A  giá đi ngang    [max(HHV(N−h), close) + min(LLV(N−h), close)] / 2 ; h ≥ N thì bằng close
    T  xu hướng        Giá(t+k) = Giá(t) + a·(φ + φ² + … + φᵏ), a = độ dốc hồi quy 20 phiên, φ = 0,9;
                       rồi tính lại đường Ichimoku trên đoạn giá đó
    C  mô hình học     A + ATR·λ·(b + Σ w·z), hồi quy Ridge, λ thuộc [0, 1] đo trên 30% dữ liệu gần nhất
    B  kết hợp         (C + T) / 2
    N  nới đỉnh/đáy    như A, nhưng tính cả việc giá sẽ dao động ra hai phía: đỉnh (đáy) cao nhất của h nến tới
                       cách giá một đoạn nửa chuẩn bề rộng 0,4·ATR·√h; Senkou B và dao găm cộng thêm nửa phần T − A
Mỗi đường dùng cách có sai số thấp nhất TÍNH TỚI LÚC ĐÓ.

Khác bản cuối mô tả trong CONTEXT: mô hình C ở đây dùng bộ tín hiệu rút gọn tính từ nến ngày
(xem FEATURE_NAMES), chưa có nến 1h/4h, trendline, Wyckoff, số thời gian và N/V/E/NT.

Không nhìn trước tương lai: dự báo tại phiên t chỉ dùng nến ≤ t. Mẫu học chỉ được dùng khi cả 26 phiên
kết quả của nó đã nằm trước t. Việc chọn cách A/T/C/B cũng chỉ dựa trên các dự báo đã có kết quả trước t.
"""

import argparse
import base64
import datetime as dt
import gzip
import json
import math
import os
import sys
import time
from bisect import bisect_right
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import accumulate
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.services.history import HistoryClient, HistoryError  # noqa: E402
from app.services.rrg import quadrant, rrg_series  # noqa: E402
from app.services.tradingview import TradingViewClient  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent / "ket_qua"
CHART_LIB = ROOT / "app" / "static" / "vendor" / "lightweight-charts.standalone.production.js"

DEFAULT_SYMBOLS = ("HPG", "FPT", "VNM", "MWG", "VNINDEX")
INDEXES = {"VNINDEX", "VN30", "HNXINDEX", "UPCOMINDEX"}

H = 26  # số phiên dự phóng, cũng là số phiên dịch mây
PHI = 0.9
SLOPE_N = 20
# Mẫu 1: Tenkan 9, Kijun 17, Senkou B 26, hai "dao găm" 65 và 129.
LINES = (("tenkan", 9), ("kijun", 17), ("spanB", 26), ("dg65", 65), ("dg129", 129))
METHODS = "ATCBN"
# Cách N, chọn trên nến ngày trước 2023 của 99 mã rồi kiểm từ 2023: ít sai hơn cách cũ ở mọi năm 2014-2026.
WIDE = 0.4  # đỉnh/đáy của h nến tới nới ra WIDE·ATR·√h
LEAN = {"tenkan": 0, "kijun": 0, "spanB": 0.5, "dg65": 0.5, "dg129": 0.5}  # phần đà cộng thêm
# Đường giá: đi PULL quãng đường về Kijun trong PULL_BARS nến (bằng chu kỳ Kijun), sau đó đi ngang.
PULL, PULL_BARS = 0.5, 17
CLOUD = 10  # mây chỉ vẽ dự phóng 10 nến, nối sau 26 nến mây đã biết
BOLD = 10  # Tenkan, Kijun: nét đứt đậm 10 nến đầu, sau đó nét đứt mảnh

START = 200  # phiên đầu tiên đủ dữ liệu cho mọi đường và tín hiệu
WARM = 250  # số mốc chạy trước đoạn backtest, chỉ để việc chọn cách tính có cơ sở
REFIT = 20  # học lại và chọn lại cách tính mỗi 20 phiên
RIDGE = 0.3  # độ co của Ridge, đặt cố định từ đầu (không dò theo kết quả backtest)
CONTEXT_BARS = 150  # số nến vẽ thêm trước mốc backtest đầu tiên
TRY = 10  # số nến của một lượt "Thử đoán" trên trang kết quả

# Khung: (khóa, tên, đơn vị của một nến, 26 nến dài bao lâu)
FRAMES = (
    ("15m", "15 phút", "nến", "khoảng 1,6 phiên"),
    ("1h", "1 giờ", "nến", "khoảng 5 phiên"),
    ("4h", "4 giờ", "nến", "13 phiên"),
    ("D", "1 ngày", "phiên", "hơn 1 tháng"),
    ("W", "1 tuần", "tuần", "nửa năm"),
    ("M", "1 tháng", "tháng", "hơn 2 năm"),
)
INTRADAY = ("15m", "1h", "4h")
# Khung khác ngày có ít nến hơn nhiều, nên dự phóng ngay từ nến thứ LOW; đường nào chưa đủ nến thì để trống.
LOW = 40
MIN_BARS = 60
# Cách tính dùng khi chưa có kết quả nào để so (Tenkan, Kijun, Senkou B, DG65, DG129): lấy từ backtest khung ngày.
DEFAULT_PICK = "NNNNN"
ZONE_FRAMES = ("1h", "4h", "D", "W", "M")  # các khung được xét mây mỏng
# Quy tắc khe mây (xem cloud_gap) và trendline.
THIN = 1.0  # mây mỏng: dày dưới 1 ATR
NEAR = 0.25  # khe cách giá dưới chừng này ATR thì coi như đã tới nơi, không còn hướng
SWING = 5  # đỉnh/đáy: cao/thấp nhất trong 5 nến mỗi bên, nên chỉ biết chắc sau 5 nến
MAX_GAP = 3  # nến 15 phút thiếu quá chừng này phiên liên tiếp là hết đoạn liền mạch

# --manh: ngưỡng chọn mã, đặt trước khi xem kết quả backtest.
MIN_VALUE = 20e9  # giá trị giao dịch trung bình một phiên (đồng); thấp hơn thì khó mua bán, nến dễ méo
MIN_RATING = 0.1  # điểm kỹ thuật TradingView từ mức "Mua" (cùng ngưỡng với trang chi tiết mã)
STRENGTH = (63, 126)  # so sức mạnh với VNINDEX qua 3 và 6 tháng
RRG_WINDOW = 22  # như nút "1 tháng" ở trang RRG

# Ngày nghỉ để đặt ngày cho các phiên tương lai (chỉ ảnh hưởng nhãn ngày, không ảnh hưởng con số).
FIXED_HOLIDAYS = {(1, 1), (4, 30), (5, 1), (9, 2)}
# Tết Đinh Mùi 2027: lịch nghỉ hành chính dự kiến, HOSE CHƯA công bố lịch giao dịch. Giỗ Tổ: 16/04/2027.
VN_HOLIDAYS = {"2027-02-04", "2027-02-05", "2027-02-08", "2027-02-09", "2027-02-10", "2027-04-16"}

FEATURE_NAMES = (
    "giá so với 5 phiên trước", "giá so với 20 phiên trước", "giá so với 60 phiên trước", "độ dốc 20 phiên",
    "giá − Tenkan", "giá − Kijun", "giá − Senkou B", "giá − DG65", "giá − DG129",
    "Tenkan − Kijun", "DG65 − DG129", "độ dốc DG65", "độ dốc DG129",
    "giá − giữa mây", "độ dày mây", "RSI 14", "MACD histogram", "vị trí Bollinger",
    "ATR so với trung bình", "vị trí trong biên 20 phiên", "cách hỗ trợ dao găm", "cách kháng cự dao găm",
    "giá − Tenkan khung ×5", "giá − Kijun khung ×5",
)
K = len(FEATURE_NAMES)


# ---------- Chỉ báo ----------
def midline(high, low, n):
    """(Đỉnh cao nhất n phiên + đáy thấp nhất n phiên) / 2; None khi chưa đủ n phiên."""
    return [
        None if i < n - 1 else (max(high[i - n + 1 : i + 1]) + min(low[i - n + 1 : i + 1])) / 2
        for i in range(len(high))
    ]


def smooth(values, n, alpha):
    """Trung bình mũ, giá trị đầu là trung bình n phần tử đầu (như TA.ema / TA.rma của app)."""
    out = [None] * len(values)
    prev = sum(values[:n]) / n
    out[n - 1] = prev
    for i in range(n, len(values)):
        prev += alpha * (values[i] - prev)
        out[i] = prev
    return out


def true_range(high, low, close):
    out = [high[0] - low[0]]
    for i in range(1, len(close)):
        out.append(max(high[i] - low[i], abs(high[i] - close[i - 1]), abs(low[i] - close[i - 1])))
    return out


def rsi(close, n=14):
    gains = [0.0] + [max(b - a, 0) for a, b in zip(close, close[1:])]
    losses = [0.0] + [max(a - b, 0) for a, b in zip(close, close[1:])]
    up, down = smooth(gains, n, 1 / n), smooth(losses, n, 1 / n)
    return [None if u is None else 100.0 if d == 0 else 100 - 100 / (1 + u / d) for u, d in zip(up, down)]


# ---------- Dự phóng cách A và T ----------
def project_flat(high, low, close, i, n):
    """Cách A: giá đứng yên ở close[i]. Đường vẫn đổi vì đỉnh/đáy cũ rơi dần khỏi cửa sổ n phiên."""
    c = close[i]
    top = list(accumulate(reversed(high[i - n + 1 : i + 1]), max))  # top[m-1] = HHV(m)
    bot = list(accumulate(reversed(low[i - n + 1 : i + 1]), min))
    out = []
    for h in range(1, H + 1):
        m = n - h  # số phiên cũ còn nằm trong cửa sổ
        out.append((max(top[m - 1], c) + min(bot[m - 1], c)) / 2 if m > 0 else c)
    return out


_DAMP = list(accumulate(PHI**k for k in range(1, H + 1)))
_XMEAN = (SLOPE_N - 1) / 2
_XVAR = sum((k - _XMEAN) ** 2 for k in range(SLOPE_N))


def slope(close, i):
    """Độ dốc hồi quy tuyến tính của SLOPE_N giá đóng cửa gần nhất (đồng / phiên)."""
    window = close[i - SLOPE_N + 1 : i + 1]
    return sum((k - _XMEAN) * v for k, v in enumerate(window)) / _XVAR


def project_price(close, i):
    """Đường giá của cách T: đi tiếp theo độ dốc hiện tại nhưng yếu dần (φ = 0,9)."""
    a = slope(close, i)
    return [close[i] + a * d for d in _DAMP]


def project_trend(high, low, close, i, n, path):
    """Cách T: tính lại đường chu kỳ n trên chuỗi giá cũ nối với `path`."""
    top = list(accumulate(reversed(high[i - n + 1 : i + 1]), max))
    bot = list(accumulate(reversed(low[i - n + 1 : i + 1]), min))
    out = []
    for h in range(1, H + 1):
        m = n - h
        future = path[max(0, h - n) : h]
        hi, lo = max(future), min(future)
        if m > 0:
            hi, lo = max(hi, top[m - 1]), min(lo, bot[m - 1])
        out.append((hi + lo) / 2)
    return out


def expected_max(a, s):
    """Trung bình của max(a, s·|Z|), Z chuẩn tắc: đỉnh cũ cách giá a, đỉnh mới cách giá một đoạn ngẫu nhiên cỡ s."""
    if s <= 0:
        return a
    return a * math.erf(a / (s * math.sqrt(2))) + s * math.sqrt(2 / math.pi) * math.exp(-((a / s) ** 2) / 2)


def project_wide(high, low, close, i, n, atr):
    """Cách N khi không có đà: không đoán giá lên hay xuống, chỉ tính việc nó sẽ lập đỉnh, đáy mới ở cả hai phía.

    Nhờ vậy bên nào đỉnh/đáy cũ đang nằm sát giá thì bên đó bị đẩy ra nhiều hơn. Cách A bỏ qua việc này.
    """
    c = close[i]
    top = list(accumulate(reversed(high[i - n + 1 : i + 1]), max))
    bot = list(accumulate(reversed(low[i - n + 1 : i + 1]), min))
    out = []
    for h in range(1, H + 1):
        m = n - h
        s = WIDE * atr * math.sqrt(h)
        out.append(c + (expected_max(max(top[m - 1] - c, 0), s) - expected_max(max(c - bot[m - 1], 0), s)) / 2 if m > 0 else c)
    return out


def project_balance(price, kijun):
    """Đường giá về vùng cân bằng Kijun. Đi nửa quãng vì trong lúc đó Kijun cũng đi về phía giá."""
    step = 0 if kijun is None else PULL * (kijun - price)
    return [price + step * min(1, h / PULL_BARS) for h in range(1, H + 1)]


# ---------- Dữ liệu một mã ----------
def utc_day(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).date()


class Series:
    """Nến của một mã ở một khung cùng mọi thứ tính sẵn. Giá trị tại i chỉ phụ thuộc nến ≤ i.

    begin: nến đầu tiên cần dự phóng. Trước START thì chưa đủ nến cho bộ tín hiệu của cách C.
    """

    def __init__(self, name, candles, begin=START):
        self.name = name
        self.day = [c["key"] if "key" in c else utc_day(c["time"]).isoformat() for c in candles]
        self.index = {d: i for i, d in enumerate(self.day)}
        self.open = [float(c["open"]) for c in candles]
        self.high = [float(c["high"]) for c in candles]
        self.low = [float(c["low"]) for c in candles]
        self.close = [float(c["close"]) for c in candles]
        high, low, close = self.high, self.low, self.close

        self.line = {key: midline(high, low, n) for key, n in LINES}
        self.line["spanA"] = [
            None if t is None or k is None else (t + k) / 2 for t, k in zip(self.line["tenkan"], self.line["kijun"])
        ]
        self.line["price"] = close
        self.atr = smooth(true_range(high, low, close), 14, 1 / 14)

        fast, slow = smooth(close, 12, 2 / 13), smooth(close, 26, 2 / 27)
        macd = [f - s for f, s in zip(fast[25:], slow[25:])]
        signal = smooth(macd, 9, 2 / 10)
        self._hist = [None] * 25 + [None if s is None else m - s for m, s in zip(macd, signal)]
        self._rsi = rsi(close)
        self._week_tenkan = midline(high, low, 45)  # với nến ngày: 9 tuần
        self._week_kijun = midline(high, low, 85)  # với nến ngày: 17 tuần

        self.flat = [None] * len(close)  # cách A tại mỗi phiên: [đường][h-1]
        self.x = [None] * len(close)  # tín hiệu tại mỗi phiên
        for i in range(begin, len(close)):
            self.flat[i] = [project_flat(high, low, close, i, n) if i >= n - 1 else None for _, n in LINES]
            if i >= START:
                self.x[i] = self._features(i)

    def _features(self, i):
        c, atr, close, line = self.close[i], self.atr[i], self.close, self.line
        tenkan, kijun, span_b = line["tenkan"][i], line["kijun"][i], line["spanB"][i]
        dg65, dg129 = line["dg65"][i], line["dg129"][i]
        cloud_a, cloud_b = line["spanA"][i - H], line["spanB"][i - H]  # mây đang nằm ở phiên i
        last20 = close[i - 19 : i + 1]
        mean = sum(last20) / 20
        sd = math.sqrt(sum((v - mean) ** 2 for v in last20) / 20) or atr
        hi, lo = max(self.high[i - 19 : i + 1]), min(self.low[i - 19 : i + 1])
        daggers = (dg65, dg129)
        raw = (
            (c - close[i - 5]) / atr, (c - close[i - 20]) / atr, (c - close[i - 60]) / atr, slope(close, i) / atr,
            (c - tenkan) / atr, (c - kijun) / atr, (c - span_b) / atr, (c - dg65) / atr, (c - dg129) / atr,
            (tenkan - kijun) / atr, (dg65 - dg129) / atr,
            (dg65 - line["dg65"][i - 10]) / atr, (dg129 - line["dg129"][i - 10]) / atr,
            (c - (cloud_a + cloud_b) / 2) / atr, (cloud_a - cloud_b) / atr,
            (self._rsi[i] - 50) / 10, self._hist[i] / atr, (c - mean) / sd,
            atr / (sum(self.atr[i - 59 : i + 1]) / 60) - 1, (c - lo) / ((hi - lo) or atr) - 0.5,
            min([(c - d) / atr for d in daggers if d <= c], default=5.0),
            min([(d - c) / atr for d in daggers if d > c], default=5.0),
            (c - self._week_tenkan[i]) / atr, (c - self._week_kijun[i]) / atr,
        )
        return [max(-10.0, min(10.0, v)) for v in raw]


# ---------- Cách C: Ridge cộng dồn ----------
class Sums:
    """Tổng cộng dồn đủ để giải hồi quy, nên học lại ở mỗi mốc không phải duyệt lại mọi mẫu."""

    def __init__(self):
        self.n = 0
        self.x = [0.0] * K
        self.y = [0.0] * (len(LINES) * H)
        self.xx = [[0.0] * K for _ in range(K)]
        self.xy = [[0.0] * (len(LINES) * H) for _ in range(K)]

    def add(self, x, y):
        self.n += 1
        self.x = [a + b for a, b in zip(self.x, x)]
        self.y = [a + b for a, b in zip(self.y, y)]
        for j, v in enumerate(x):
            self.xx[j] = [a + v * b for a, b in zip(self.xx[j], x)]
            self.xy[j] = [a + v * b for a, b in zip(self.xy[j], y)]

    def copy(self):
        out = Sums.__new__(Sums)
        out.n, out.x, out.y = self.n, self.x, self.y  # add() tạo list mới nên dùng chung được
        out.xx, out.xy = list(self.xx), list(self.xy)
        return out


def invert(matrix):
    """Nghịch đảo ma trận đối xứng xác định dương (Gauss–Jordan)."""
    n = len(matrix)
    a = [list(row) + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(matrix)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(a[r][col]))
        a[col], a[piv] = a[piv], a[col]
        p = a[col][col]
        a[col] = [v / p for v in a[col]]
        for r in range(n):
            f = a[r][col]
            if r != col and f:
                a[r] = [v - f * w for v, w in zip(a[r], a[col])]
    return [row[n:] for row in a]


def solve_ridge(s):
    """Sums -> [(b, [w…])] cho từng (đường, h). Tín hiệu được chuẩn hóa trước khi co."""
    n = s.n
    mu = [v / n for v in s.x]
    sd = [math.sqrt(max(s.xx[j][j] / n - mu[j] ** 2, 1e-12)) for j in range(K)]
    corr = [[(s.xx[i][j] / n - mu[i] * mu[j]) / (sd[i] * sd[j]) + (RIDGE if i == j else 0) for j in range(K)] for i in range(K)]
    inv = invert(corr)
    out = []
    for q in range(len(s.y)):
        my = s.y[q] / n
        r = [(s.xy[j][q] / n - mu[j] * my) / sd[j] for j in range(K)]
        w = [sum(a * b for a, b in zip(row, r)) / sd[j] for j, row in enumerate(inv)]
        out.append((my - sum(a * b for a, b in zip(w, mu)), w))
    return out


def fit(now, snapshots):
    """Học trên toàn bộ mẫu tới lúc này; λ đo bằng mô hình học trên ~70% đầu, thử trên phần còn lại."""
    past = min(snapshots, key=lambda s: abs(s.n - 0.7 * now.n))
    n = now.n - past.n
    if past.n < 500 or n < 200:
        return None
    dx = [a - b for a, b in zip(now.x, past.x)]
    dxx = [[a - b for a, b in zip(r1, r2)] for r1, r2 in zip(now.xx, past.xx)]
    lam = []
    for q, (b, w) in enumerate(solve_ridge(past)):
        dy = now.y[q] - past.y[q]
        hit = b * dy + sum(w[j] * (now.xy[j][q] - past.xy[j][q]) for j in range(K))
        size = b * b * n + 2 * b * sum(u * v for u, v in zip(w, dx))
        size += sum(w[j] * sum(u * v for u, v in zip(w, dxx[j])) for j in range(K))
        lam.append(max(0.0, min(1.0, hit / size)) if size > 0 else 0.0)
    return [(la * b, [la * v for v in w]) for la, (b, w) in zip(lam, solve_ridge(now))]


# ---------- Chạy tiến theo thời gian ----------
def forecast_at(s, i, model):
    """Mọi cách dự phóng tại phiên i: ({cách: [đường][h-1]}, đường giá về Kijun). Đường chưa đủ nến là None."""
    path = project_price(s.close, i)
    flat = s.flat[i]
    trend = [project_trend(s.high, s.low, s.close, i, n, path) if f else None for f, (_, n) in zip(flat, LINES)]
    learned = flat
    if model and s.x[i]:
        x, atr = s.x[i], s.atr[i]
        learned = []
        for li in range(len(LINES)):
            row = model[li * H : (li + 1) * H]
            learned.append([f + atr * (b + sum(u * v for u, v in zip(w, x))) for f, (b, w) in zip(flat[li], row)])
    both = [[(c + t) / 2 for c, t in zip(cr, tr)] if cr else None for cr, tr in zip(learned, trend)]
    wide = []
    for (key, n), f, t in zip(LINES, flat, trend):
        w = project_wide(s.high, s.low, s.close, i, n, s.atr[i]) if f else None
        wide.append([v + LEAN[key] * (b - a) for v, a, b in zip(w, f, t)] if f else None)
    return {"A": flat, "T": trend, "C": learned, "B": both, "N": wide}, project_balance(s.close[i], s.line["kijun"][i])


def walk_forward(series, first_day, begin=START):
    """Đi từng phiên từ cũ tới mới. Trả {mã: {i: (dự phóng đã chọn, đường giá, chữ cái cách đã chọn)}}.

    first_day: ngày đầu tiên cần dự phóng (đã gồm đoạn chạy trước WARM). begin: như của Series.
    """
    days = sorted({d for s in series for d in s.day})
    sums, snapshots, model = Sums(), [], None
    miss = [dict.fromkeys(METHODS, 0.0) for _ in LINES]  # sai số cộng dồn của từng cách, từng đường
    pick = list(DEFAULT_PICK)
    waiting = {s.name: {} for s in series}  # dự phóng chờ đủ 26 phiên để chấm điểm
    out = {s.name: {} for s in series}

    for count, day in enumerate(days):
        today = [(s, s.index[day]) for s in series if day in s.index]
        for s, i in today:
            j = i - H  # phiên mà 26 phiên sau nó vừa có đủ kết quả
            if j >= START:
                atr = s.atr[j]
                sums.add(s.x[j], [
                    (s.line[key][j + h] - s.flat[j][li][h - 1]) / atr
                    for li, (key, _) in enumerate(LINES) for h in range(1, H + 1)
                ])
            done = waiting[s.name].pop(j, None)
            if done:
                for li, (key, _) in enumerate(LINES):
                    if not done["A"][li]:
                        continue
                    real = s.line[key][j + 1 : i + 1]
                    for m in METHODS:
                        miss[li][m] += sum(abs(f - r) for f, r in zip(done[m][li], real)) / s.atr[j]
        if count % REFIT == 0:
            pick = [min(METHODS, key=row.get) if any(row.values()) else pick[li] for li, row in enumerate(miss)]
            if sums.n:
                if day >= first_day or model is None:
                    model = fit(sums, snapshots) if snapshots else None
                snapshots.append(sums.copy())
        if day < first_day:
            continue
        for s, i in today:
            if i < begin:
                continue
            ways, path = forecast_at(s, i, model)
            waiting[s.name][i] = ways
            out[s.name][i] = ([ways[m][li] for li, m in enumerate(pick)], path, "".join(pick))
    return out


# ---------- Khe mây, xu hướng, trendline ----------
def cloud_gap(s, i):
    """Giá vừa vượt mây và mây phía trước xoắn đổi màu ở chỗ mỏng -> khe mây gần nhất, nếu có.

    Trả {"k": số nến nữa tới khe, "level": giá ở khe, "dir": 1 khe nằm trên giá / -1 nằm dưới}, hoặc None.
    Mây 26 nến tới là Senkou A, B đã tính từ các nến ≤ i nên không phải dự phóng.
    "Vừa vượt": đang đóng cửa ngoài mây, và trong 26 nến qua từng đóng cửa trong mây hoặc ở phía bên kia.
    """
    a, b, close, atr = s.line["spanA"], s.line["spanB"], s.close, s.atr[i]
    if i < 2 * H or b[i - 2 * H] is None:
        return None
    side = lambda j: (close[j] > max(a[j - H], b[j - H])) - (close[j] < min(a[j - H], b[j - H]))  # noqa: E731
    here = side(i)
    if not here or all(side(j) == here for j in range(i - H, i)):
        return None
    width = [a[j] - b[j] for j in range(i - H, i + 1)]  # bề dày có dấu của mây tại nến i, i+1, … i+26
    color = width[0]
    for k in range(1, H + 1):
        if width[k] * color < 0:
            if min(abs(width[k]), abs(width[k - 1])) >= THIN * atr:
                return None  # đổi màu bằng một bước nhảy: không có chỗ mây mỏng
            j = i - H + k
            level = (a[j] + b[j] + a[j - 1] + b[j - 1]) / 4
            if abs(level - close[i]) < NEAR * atr:
                return None
            return {"k": k, "level": level, "dir": 1 if level > close[i] else -1}
        color = width[k] or color
    return None


def thin_cloud(s, i):
    """Chỗ mây mỏng trong 26 nến tới, nhìn từ nến i: khe đổi màu gần nhất, không có thì chỗ mỏng nhất.

    Trả {"k": số nến nữa, "from", "to": hai mép mây ở đó, "twist": có đổi màu không}, hoặc None.
    Khác cloud_gap: không đòi giá vừa vượt mây, nên khung nào có mây mỏng phía trước đều thấy.
    """
    a, b, atr = s.line["spanA"], s.line["spanB"], s.atr[i]
    if i < H or a[i - H] is None or b[i - H] is None or not atr:
        return None
    width = [a[j] - b[j] for j in range(i - H, i + 1)]
    spot, twist, color = min(range(1, H + 1), key=lambda k: abs(width[k])), False, width[0]
    for k in range(1, H + 1):
        if width[k] * color < 0:
            near = k if abs(width[k]) <= abs(width[k - 1]) or k == 1 else k - 1
            if abs(width[near]) < THIN * atr:
                spot, twist = near, True
                break
        color = width[k] or color
    if abs(width[spot]) >= THIN * atr:
        return None
    edges = a[i - H + spot], b[i - H + spot]
    return {"k": spot, "from": min(edges), "to": max(edges), "twist": twist}


def swings(s):
    """(các đỉnh, các đáy): chỉ số nến cao/thấp nhất trong SWING nến mỗi bên. Đỉnh j chỉ được dùng từ nến j + SWING."""
    high, low, w = s.high, s.low, SWING
    tops, bottoms = [], []
    for j in range(w, len(high) - w):
        if high[j] > max(high[j - w : j]) and high[j] >= max(high[j + 1 : j + w + 1]):
            tops.append(j)
        if low[j] < min(low[j - w : j]) and low[j] <= min(low[j + 1 : j + w + 1]):
            bottoms.append(j)
    return tops, bottoms


def trend(s, i, tops, bottoms):
    """Xu hướng và hai trendline (nối 2 đỉnh, nối 2 đáy gần nhất) nhìn từ nến i.

    way: 1 đỉnh và đáy đều cao dần, -1 đều thấp dần, 0 lẫn lộn. broke: 1 giá nằm trên cả hai đường, -1 nằm dưới cả hai, 0 ở giữa.
    Hai đường có thể đã cắt nhau, nên không chỉ so với từng đường.
    """
    last2 = lambda idx: idx[max(0, bisect_right(idx, i - SWING) - 2) : bisect_right(idx, i - SWING)]  # noqa: E731
    t, b = last2(tops), last2(bottoms)
    if len(t) < 2 or len(b) < 2:
        return None
    at = lambda v, p: v[p[1]] + (v[p[1]] - v[p[0]]) / (p[1] - p[0]) * (i - p[1])  # noqa: E731
    up, down = at(s.high, t), at(s.low, b)
    rise = (s.high[t[1]] > s.high[t[0]]) + (s.low[b[1]] > s.low[b[0]])
    fall = (s.high[t[1]] < s.high[t[0]]) + (s.low[b[1]] < s.low[b[0]])
    return {
        "way": 1 if rise == 2 else -1 if fall == 2 else 0,
        "broke": (s.close[i] > max(up, down)) - (s.close[i] < min(up, down)),
        "top": t, "bottom": b,
    }


def scan(s, first):
    """Khe mây của mọi nến (None nếu chưa đủ nến để xét, {} nếu không có), và xu hướng từ nến `first`."""
    pivots = swings(s)
    ready = next((i for i, v in enumerate(s.line["spanB"]) if v is not None), len(s.close)) + 2 * H
    gaps = [None if i < ready else cloud_gap(s, i) or {} for i in range(len(s.close))]
    return gaps, [trend(s, i, *pivots) for i in range(first, len(s.close))]


def score_gaps(total, s, gaps, first):
    """Cộng vào total: [khe nằm trên, khe nằm dưới, chạm khe, chạm mức đối xứng, đúng hướng, số mốc giá tăng, số mốc, số mốc của mã nhiều nhất].

    Xét trong 26 nến sau. Mức đối xứng nằm cách giá đúng bằng khe nhưng ở phía ngược lại: khe mây chỉ thật sự
    hút giá khi được chạm nhiều hơn hẳn mức này. Giá đứng yên tính là không tăng, ở cả "đúng hướng" lẫn mức đoán bừa.
    """
    count = 0
    for i in range(first, len(s.close) - H):
        if gaps[i] is None:
            continue
        c, later = s.close[i], s.close[i + H]
        count += 1
        total[5] += later > c
        total[6] += 1
        if gaps[i]:
            level, way = gaps[i]["level"], gaps[i]["dir"]
            high, low = max(s.high[i + 1 : i + H + 1]), min(s.low[i + 1 : i + H + 1])
            total[0 if way > 0 else 1] += 1
            total[2] += high >= level if way > 0 else low <= level
            total[3] += low <= 2 * c - level if way > 0 else high >= 2 * c - level
            total[4] += (later > c) == (way > 0)
    total[7] = max(total[7], count)


def vote(ways):
    """Các hướng (1, -1, 0) của từng khung -> (hướng nhiều khung nhất, số khung đó); hòa hoặc không khung nào thì (0, 0)."""
    up, down = sum(w > 0 for w in ways), sum(w < 0 for w in ways)
    return (0, 0) if up == down else (1, up) if up > down else (-1, down)


def score_votes(daily, seen, bars):
    """Chấm hướng bỏ phiếu đa khung tại từng phiên, sau 26 phiên. seen: {khung: {mã: [(phiên đóng nến, hướng)]}}.

    -> {số khung cùng hướng tối thiểu: [số lần hướng lên, hướng xuống, đúng hướng, số mốc giá tăng, số mốc]}.
    Tại phiên t chỉ dùng nến đã đóng tới hết phiên t của mỗi khung.
    """
    out = {need: [0] * 5 for need in (1, 2, 3)}
    for name, candles in daily.items():
        close = [c["close"] for c in candles]
        marks = [([d for d, _ in group[name]], [w for _, w in group[name]]) for group in seen.values() if group.get(name)]
        for i in range(max(0, len(close) - bars), len(close) - H):
            day = utc_day(candles[i]["time"]).isoformat()
            at = [(ways, bisect_right(ends, day)) for ends, ways in marks]
            way, agree = vote([ways[j - 1] for ways, j in at if j])
            rose = close[i + H] > close[i]
            for need, cell in out.items():
                cell[3] += rose
                cell[4] += 1
                if agree >= need:
                    cell[0 if way > 0 else 1] += 1
                    cell[2] += rose == (way > 0)
    return out


# ---------- Chấm điểm ----------
KEYS = ("tenkan", "kijun", "spanA", "spanB", "dg65", "dg129", "price")


def by_key(lines, path):
    """Dự phóng của walk_forward -> {khóa: 26 giá trị}, thêm Senkou A = (Tenkan + Kijun) / 2."""
    out = {key: lines[li] for li, (key, _) in enumerate(LINES)}  # đường chưa đủ nến: None
    out["spanA"] = [(a + b) / 2 for a, b in zip(out["tenkan"], out["kijun"])]
    out["price"] = path
    return out


def new_score():
    return {k: [[0, 0.0, 0, 0, 0, 0, 0.0, 0] for _ in range(H)] for k in KEYS}


def add_scores(score, s, cuts, first):
    """Cộng kết quả các mốc i ≥ first.

    Ô: [số mốc, Σ|lệch|/ATR, trúng ≤0,5, trúng ≤1, số mốc có đi, đúng hướng, Σ|lệch| nếu giữ nguyên, số mốc của mã nhiều nhất].
    """
    last = len(s.close) - 1
    mine = {k: [0] * H for k in KEYS}
    for i, (lines, path, _) in cuts.items():
        if i < first:
            continue
        atr = s.atr[i]
        for key, values in by_key(lines, path).items():
            if not values:
                continue
            real, now = s.line[key], s.line[key][i]
            for h in range(1, min(H, last - i) + 1):
                cell = score[key][h - 1]
                err = abs(values[h - 1] - real[i + h]) / atr
                move = (real[i + h] - now) / atr
                cell[0] += 1
                cell[1] += err
                cell[2] += err <= 0.5
                cell[3] += err <= 1
                if abs(move) >= 0.1:  # đường gần như đứng yên thì không có hướng để chấm
                    cell[4] += 1
                    cell[5] += (values[h - 1] - now) * move > 0
                cell[6] += abs(move)
                mine[key][h - 1] += 1
    for key, counts in mine.items():
        for cell, n in zip(score[key], counts):
            cell[7] = max(cell[7], n)


def summarize(score):
    """-> {khóa: [[số mốc, MAE, %≤0,5, %≤1, %đúng hướng, MAE nếu giữ nguyên, số giai đoạn tách rời] theo h]}.

    Các mã chạy cùng nhịp thị trường, nên số giai đoạn tách rời tính theo thời gian (một mã), không cộng các mã.
    Ô chưa có mốc nào đủ kết quả là None.
    """
    out = {}
    for key, cells in score.items():
        out[key] = [
            [n, round(e / n, 3), round(100 * a / n, 1), round(100 * b / n, 1),
             round(100 * ok / moved, 1) if moved else None, round(naive / n, 3), round(most / h, 1)] if n else None
            for h, (n, e, a, b, moved, ok, naive, most) in enumerate(cells, 1)
        ]
    return out


# ---------- Đóng gói cho trang HTML ----------
def future_days(last_day, count):
    day, out = dt.date.fromisoformat(last_day), []
    while len(out) < count:
        day += dt.timedelta(days=1)
        if day.weekday() < 5 and (day.month, day.day) not in FIXED_HOLIDAYS and day.isoformat() not in VN_HOLIDAYS:
            out.append(day.isoformat())
    return out


def future_keys(frame, keys, count):
    """Mốc thời gian của `count` nến tiếp theo, cùng kiểu với `keys` của khung."""
    if frame == "D":
        return future_days(keys[-1], count)
    if frame == "W":
        friday = dt.date.fromisoformat(keys[-1])
        return [(friday + dt.timedelta(weeks=k)).isoformat() for k in range(1, count + 1)]
    if frame == "M":
        year, month, _ = map(int, keys[-1].split("-"))
        return [dt.date(year + (month - 1 + k) // 12, (month - 1 + k) % 12 + 1, 1).isoformat() for k in range(1, count + 1)]
    # Trong phiên: lặp lại các giờ có nến ở ít nhất nửa số phiên gần đây.
    today = keys[-1] // 86400
    recent = [k for k in keys if k // 86400 > today - 30]
    sessions = len({k // 86400 for k in recent})
    slots = sorted(t for t, n in Counter(k % 86400 for k in recent).items() if 2 * n >= sessions)
    out = [today * 86400 + t for t in slots if today * 86400 + t > keys[-1]]
    for day in future_days(utc_day(keys[-1]).isoformat(), count):
        start = int(dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc).timestamp())
        out += [start + t for t in slots]
    return out[:count]


def closed_at(frame, candle):
    """Lúc nến đóng cửa (unix giây), để biết ở một mốc của khung này thì khung kia đã có những nến nào."""
    return candle["time"] + (900 if frame in INTRADAY else 8 * 3600)  # nến ngày ghi 0 giờ UTC, đóng lúc 15 giờ VN


def pack_zones(s, ends):
    """Mây mỏng của một khung tại từng nến: [lúc nến đóng, số nến nữa, giá dưới, giá trên, đổi màu], hoặc [lúc đóng] khi không có."""
    scale, out = 100 if s.name in INDEXES else 1, []
    for i in range(H, len(s.close)):
        if s.line["spanB"][i - H] is None:
            continue
        z = thin_cloud(s, i)
        out.append([ends[i], z["k"], round(z["from"] * scale), round(z["to"] * scale), int(z["twist"])] if z else [ends[i]])
    return out


def pack(frame, s, cuts, first, score, gaps, trends, ends):
    """Dữ liệu một mã cho trang: số nguyên (giá × scale), dự phóng lưu dạng chênh lệch so với giá đóng cửa."""
    scale = 100 if s.name in INDEXES else 1
    start = max(0, first - CONTEXT_BARS)
    r = lambda v: None if v is None else round(v * scale)  # noqa: E731
    fc, picks = [], []
    for i in range(first, len(s.close)):
        lines, path, pick = cuts[i]
        fc.append([None if v is None else r(v) - r(s.close[i]) for row in (*lines, path) for v in (row or [None] * H)])
        picks.append(pick)
    return {
        "scale": scale,
        "from": s.day[0], "bars": len(s.day),
        "days": s.day[start:] + future_keys(frame, s.day, 2 * H),
        "first": first - start, "end": ends[start:],
        "o": [r(v) for v in s.open[start:]], "h": [r(v) for v in s.high[start:]],
        "l": [r(v) for v in s.low[start:]], "c": [r(v) for v in s.close[start:]],
        "atr": [r(v) for v in s.atr[start:]],
        "line": {k: [r(v) for v in s.line[k][start:]] for k in KEYS if k != "price"},
        "fc": fc, "pick": picks, "stats": summarize(score),
        "gap": [[g["k"], r(g["level"])] if g else None for g in gaps[first:]],
        # [xu hướng, phá trendline, 2 đỉnh, 2 đáy]; số thứ tự nến tính từ `start` như mọi mảng khác
        "trend": [[t["way"], t["broke"], *(j - start for j in (*t["top"], *t["bottom"]))] if t else None for t in trends],
    }


def snapshot(s, cuts, gap, way):
    """Tình trạng ở nến cuối cho bảng đa khung: giá, mây, dao găm lúc này và sau 26 nến, khe mây, xu hướng."""
    scale = 100 if s.name in INDEXES else 1
    i = len(s.close) - 1
    r = lambda v: None if v is None else round(v * scale)  # noqa: E731
    lines = by_key(*cuts[i][:2])
    return {
        "at": s.day[i], "scale": scale, "c": r(s.close[i]),
        "cloud": [r(s.line["spanA"][i - H]), r(s.line["spanB"][i - H])],
        "dagger": {k: [r(s.line[k][i]), r(lines[k][-1])] if lines[k] else None for k in ("dg65", "dg129")},
        "gap": {**gap, "level": r(gap["level"])} if gap else None,
        "trend": [way["way"], way["broke"]] if way else None,
    }


# ---------- Lấy nến và gộp khung ----------
def vn_now():
    return dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=7)


def merge(candles, key_of):
    """Gộp các nến liền nhau có cùng key_of(nến) thành một nến. `time` là của nến nhỏ cuối cùng trong đó."""
    out = []
    for c in candles:
        key = key_of(c)
        if out and out[-1]["key"] == key:
            bar = out[-1]
            bar["high"], bar["low"], bar["close"] = max(bar["high"], c["high"]), min(bar["low"], c["low"]), c["close"]
            bar["time"] = c["time"]
        else:
            out.append({"key": key, **{k: c[k] for k in ("time", "open", "high", "low", "close")}})
    return out


def unbroken(candles, sessions):
    """Giữ đoạn nến 15 phút liền mạch cuối cùng.

    Trước đoạn đó nguồn chỉ còn vài phiên lẻ (cuối quý) và giá CHƯA điều chỉnh: dùng sẽ ra đường sai.
    sessions: các phiên có nến ngày, tăng dần.
    """
    have = {utc_day(c["time"] + 7 * 3600).isoformat() for c in candles}
    start, gap = None, 0
    for day in reversed(sessions):
        if day in have:
            start, gap = day, 0
        else:
            gap += 1
            if gap > MAX_GAP:
                break
    return [c for c in candles if start and utc_day(c["time"] + 7 * 3600).isoformat() >= start]


def intraday_frame(frame, candles, now):
    """Nến 15 phút -> nến của khung trong phiên, chỉ gồm nến đã đóng. key = giờ VN dạng unix giây."""
    def span(c):
        t = c["time"] + 7 * 3600
        day, hour = t - t % 86400, t % 86400 // 3600
        if frame == "15m":
            return t, t + 900
        if frame == "1h":
            hour = 13 if hour == 12 else hour  # VNINDEX có phiên mở nến chiều lúc 12:45
            return day + hour * 3600, day + (hour + 1) * 3600
        return (day + 9 * 3600, day + 12 * 3600) if hour < 12 else (day + 13 * 3600, day + 15 * 3600)

    clock = int(now.replace(tzinfo=dt.timezone.utc).timestamp())
    return merge([c for c in candles if span(c)[1] <= clock], lambda c: span(c)[0])


def calendar_frame(frame, candles, now):
    """Nến ngày -> nến tuần (key = thứ Sáu) hoặc tháng (key = mùng 1), bỏ tuần/tháng chưa kết thúc."""
    def key_of(day):
        return (day + dt.timedelta(days=4 - day.weekday()) if frame == "W" else day.replace(day=1)).isoformat()

    bars = merge(candles, lambda c: key_of(utc_day(c["time"])))
    closed = now.date() if now.hour >= 15 else now.date() - dt.timedelta(days=1)
    closed = max(closed, utc_day(candles[-1]["time"]))
    if key_of(dt.date.fromisoformat(future_days(closed.isoformat(), 1)[0])) == bars[-1]["key"]:
        bars.pop()
    return bars


def load(client, symbols):
    """-> {mã: nến ngày đã đóng}; mã thiếu dữ liệu thì báo và bỏ."""
    now, out = vn_now(), {}
    for name in symbols:
        try:
            candles = client.candles(name, "D", is_index=name in INDEXES)["candles"]
        except HistoryError as exc:
            print(f"  {name}: bỏ qua, {exc}")
            continue
        # Đang trong phiên thì nến hôm nay chưa đóng: bỏ, chỉ tính trên nến đã đóng.
        if candles and now.hour < 15 and utc_day(candles[-1]["time"]) == now.date():
            candles = candles[:-1]
        if len(candles) < START + WARM + CONTEXT_BARS + 4 * H:
            print(f"  {name}: bỏ qua, chỉ có {len(candles)} phiên")
            continue
        out[name] = candles
        print(f"  {name}: {len(candles)} phiên, {utc_day(candles[0]['time'])} → {utc_day(candles[-1]['time'])}")
    return out


def all_frames(client, daily):
    """{mã: nến ngày} -> {khung: {mã: nến}}. Mã nào quá ít nến ở một khung thì vắng ở khung đó."""
    now = vn_now()
    out = {frame: {} for frame, *_ in FRAMES}
    for name, candles in daily.items():
        out["D"][name] = candles
        for frame in ("W", "M"):
            out[frame][name] = calendar_frame(frame, candles, now)
        end = int(time.time())
        try:
            small = client.candles(name, "15", start=end - 365 * 86400, end=end, is_index=name in INDEXES)["candles"]
        except HistoryError as exc:
            print(f"  {name}: không có khung trong phiên, {exc}")
            continue
        small = [c for c in small if c["volume"]]  # chỉ số có nến rỗng lúc 9:00 và 15:00
        small = unbroken(small, [utc_day(c["time"]).isoformat() for c in candles])
        for frame in INTRADAY:
            out[frame][name] = intraday_frame(frame, small, now)
    return {frame: {n: c for n, c in group.items() if len(c) >= MIN_BARS} for frame, group in out.items()}


# ---------- Chọn mã mạnh (--manh) ----------
def rated_high():
    """Mã HOSE/HNX đủ thanh khoản mà TradingView chấm từ "Mua" trở lên -> {mã: thông tin}."""
    columns = ["name", "description", "exchange", "close", "average_volume_30d_calc", "Recommend.All",
               "recommendation_mark", "recommendation_total"]
    client, rows, page, total = TradingViewClient(timeout=30), [], 1, 1
    while len(rows) < total:
        total, part = client.scan("vietnam", columns, page=page, limit=500)
        if not part:
            break
        rows += part
        page += 1
    out, liquid = {}, 0
    for r in rows:
        value = (r["close"] or 0) * (r["average_volume_30d_calc"] or 0)
        if r["exchange"] not in ("HOSE", "HNX") or value < MIN_VALUE:
            continue
        liquid += 1
        if (r["Recommend.All"] or 0) >= MIN_RATING:
            out[r["name"]] = {
                "name": r["description"], "value": round(value / 1e9), "rating": round(r["Recommend.All"], 2),
                # Chuyên gia: 1 = mua mạnh … 5 = bán mạnh; phần lớn mã không có ai theo dõi.
                "mark": r["recommendation_mark"], "experts": r["recommendation_total"],
            }
    print(f"  {liquid} mã từ {MIN_VALUE / 1e9:.0f} tỷ đồng/phiên, {len(out)} mã được chấm từ Mua trở lên")
    return out, liquid


def strength(candles, index):
    """Giá mã / VNINDEX thay đổi bao nhiêu % qua từng khoảng STRENGTH, và góc RRG lúc này. Nhận nến ngày."""
    close, base = ({c["time"]: c["close"] for c in rows} for rows in (candles, index))
    days = [d for d in base if d <= candles[-1]["time"]][-STRENGTH[-1] - 1 :]
    bench = [base[d] for d in days]
    price, last = [], None
    for d in days:  # phiên mã không giao dịch thì giữ giá trước
        last = close.get(d, last)
        price.append(last)
    if price[0] is None:
        return None
    ratio = [a / b for a, b in zip(price, bench)]
    point = rrg_series(price, bench, RRG_WINDOW)[-1]
    return {"rs": [round((ratio[-1] / ratio[-1 - n] - 1) * 100, 1) for n in STRENGTH], "quad": quadrant(*point) if point else None}


def pick_strong(client):
    """Mã được chấm từ Mua trở lên VÀ mạnh hơn VNINDEX ở cả 3 lẫn 6 tháng, mạnh nhất đứng đầu.

    Trả ({mã: nến ngày}, thông tin xếp hạng cho trang).
    """
    print("Lọc theo điểm kỹ thuật TradingView...")
    rated, liquid = rated_high()
    print("Lấy nến ngày từ VNDirect...")
    index = load(client, ["VNINDEX"])
    if not index:
        raise SystemExit("Không lấy được VNINDEX để so sức mạnh.")
    found = []
    for name, candles in load(client, rated).items():
        power = strength(candles, index["VNINDEX"])
        if power and min(power["rs"]) > 0:
            found.append((name, candles, {**rated[name], **power}))
        else:
            print(f"  {name}: loại, chưa mạnh hơn VNINDEX ở cả 3 lẫn 6 tháng")
    found.sort(key=lambda item: -sum(item[2]["rs"]))
    rank = {"liquid": liquid, "rated": len(rated), "minValue": round(MIN_VALUE / 1e9), "rows": {n: info for n, _, info in found}}
    return {n: candles for n, candles, _ in found}, rank


def print_rank(rank):
    print(f"\n{'Mã':<6}{'so VNINDEX 3 tháng':>20}{'6 tháng':>10}{'điểm kỹ thuật':>16}{'tỷ/phiên':>10}  góc RRG")
    for name, r in rank["rows"].items():
        print(f"{name:<6}{r['rs'][0]:>+19.1f}%{r['rs'][1]:>+9.1f}%{r['rating']:>16.2f}{r['value']:>10}  {r['quad']}")


def reach(cells):
    """Số nến liên tiếp giữ được tỉ lệ lệch ≤ 1 ATR từ 75% trở lên."""
    for h, cell in enumerate(cells):
        if cell is None or cell[3] < 75:
            return h
    return len(cells)


def print_summary(results):
    print("\nDự phóng đáng tin tới nến thứ mấy (từ 75% số lần lệch ≤ 1 ATR), và hướng giá đúng bao nhiêu % sau 26 nến.")
    print(f"{'Khung':<10}{'số mốc':>8}" + "".join(f"{k:>9}" for k in KEYS) + f"{'hướng giá':>12}")
    for frame, name, *_ in FRAMES:
        if frame in results:
            stats = results[frame]["all"]
            last = stats["price"][-1]
            print(f"{name:<10}{stats['price'][0][0]:>8}" + "".join(f"{reach(stats[k]):>9}" for k in KEYS)
                  + f"{f'{last[4]:.0f}%' if last else '—':>12}")


def print_gaps(gaps, votes):
    print("\nKhe mây, trong 26 nến sau: giá chạm khe so với chạm mức đối xứng ở phía ngược lại.")
    for frame, name, *_ in FRAMES:
        if frame in gaps and sum(gaps[frame][:2]):
            up, down, hit, mirror, right, *_ = gaps[frame]
            print(f"{name:<10}{up + down:>7} lần   chạm khe {hit / (up + down):.0%}   mức đối xứng {mirror / (up + down):.0%}   đúng hướng {right / (up + down):.0%}")
    for need, (up, down, right, *_) in votes.items():
        if up + down:
            print(f"Từ {need} khung cùng hướng: {up + down} lần, đúng hướng sau 26 phiên {right / (up + down):.0%}")


def run_frame(frame, group, bars):
    """Backtest một khung. Chạy trong tiến trình riêng nên nhận và trả dữ liệu thuần."""
    begin = START if frame == "D" else LOW
    series = [Series(name, candles, begin) for name, candles in group.items()]
    # Mốc đầu của từng mã: lùi `bars` nến từ nến cuối. Khung ngày đủ nến nên chừa thêm đoạn chạy trước.
    first = {s.name: max(START + WARM if frame == "D" else LOW, len(s.close) - bars) for s in series}
    first_day = min(s.day[max(begin, first[s.name] - WARM)] for s in series)
    cuts = walk_forward(series, first_day, begin)
    total, packed, now, gap_total, seen, zones = new_score(), {}, {}, [0] * 8, {}, {}
    for s in series:
        score = new_score()
        add_scores(score, s, cuts[s.name], first[s.name])
        add_scores(total, s, cuts[s.name], first[s.name])
        gaps, trends = scan(s, first[s.name])
        score_gaps(gap_total, s, gaps, first[s.name])
        ends = [closed_at(frame, c) for c in group[s.name]]
        packed[s.name] = pack(frame, s, cuts[s.name], first[s.name], score, gaps, trends, ends)
        if frame in ZONE_FRAMES:
            zones[s.name] = pack_zones(s, ends)
        now[s.name] = snapshot(s, cuts[s.name], gaps[-1], trends[-1])
        seen[s.name] = [(utc_day(c["time"]).isoformat(), g.get("dir", 0)) for c, g in zip(group[s.name], gaps) if g is not None]
    return {"all": summarize(total), "now": now, "gap": gap_total, "seen": seen, "zones": zones, "data": squeeze(packed)}


def squeeze(data):
    """Nén vì sáu khung cộng lại hàng chục MB; trang chỉ giải nén khung đang xem."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return base64.b64encode(gzip.compress(text.encode(), 6)).decode()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Mô phỏng và backtest đường dự phóng Ichimoku ở sáu khung thời gian.")
    ap.add_argument("symbols", nargs="*", help="mã cần chạy (mặc định: " + " ".join(DEFAULT_SYMBOLS) + ")")
    ap.add_argument("--manh", action="store_true", help="tự chọn mã mạnh hơn VNINDEX và được chấm từ Mua trở lên")
    ap.add_argument("--phien", type=int, default=1000, help="số nến quá khứ tối đa đem ra chạy lại ở mỗi khung (mặc định 1000)")
    ap.add_argument("--out", type=Path, help="file HTML kết quả")
    args = ap.parse_args()
    if args.manh and args.symbols:
        ap.error("--manh tự chọn mã, đừng ghi kèm mã")
    args.out = args.out or OUT_DIR / ("ma_manh.html" if args.manh else "mo_phong_backtest.html")
    began = time.time()

    client, rank = HistoryClient(timeout=30), None
    if args.manh:
        daily, rank = pick_strong(client)
    else:
        print("Lấy nến ngày từ VNDirect...")
        daily = load(client, dict.fromkeys(s.upper() for s in args.symbols or DEFAULT_SYMBOLS))
    if not daily:
        raise SystemExit("Không có mã nào đạt điều kiện hoặc đủ dữ liệu.")
    print("Lấy nến 15 phút và gộp khung...")
    frames = {frame: group for frame, group in all_frames(client, daily).items() if group}

    print("Chạy lại từng nến của mỗi khung...")
    with ProcessPoolExecutor(max_workers=max(1, min(len(frames), (os.cpu_count() or 2) // 2))) as pool:
        jobs = {frame: pool.submit(run_frame, frame, group, args.phien) for frame, group in frames.items()}
        results = {frame: job.result() for frame, job in jobs.items()}

    meta = {
        "H": H, "try": TRY, "cloud": CLOUD, "bold": BOLD, "pull": [PULL, PULL_BARS], "names": list(daily), "rank": rank,
        "frames": {k: {"name": name, "unit": unit, "long": long} for k, name, unit, long in FRAMES if k in results},
        "all": {k: r["all"] for k, r in results.items()}, "now": {k: r["now"] for k, r in results.items()},
        "gap": {k: r["gap"] for k, r in results.items()},
        "votes": score_votes(daily, {k: r["seen"] for k, r in results.items()}, args.phien),
    }
    html = TEMPLATE.replace("__LIB__", CHART_LIB.read_text(encoding="utf-8").replace("</script", "<\\/script"))
    html = html.replace("__META__", json.dumps(meta, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    blocks = {k: r["data"] for k, r in results.items()}
    blocks["zones"] = squeeze({n: {k: r["zones"][n] for k, r in results.items() if n in r["zones"]} for n in daily})
    html = html.replace("__FRAMES__", "\n".join(f'<script type="text/plain" id="data-{k}">{text}</script>' for k, text in blocks.items()))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")

    if rank:
        print_rank(rank)
    print_summary(results)
    print_gaps(meta["gap"], meta["votes"])
    print(f"\nXong sau {time.time() - began:.0f} giây. Mở file này bằng trình duyệt:\n  {args.out} ({len(html) / 1e6:.1f} MB)")


# ---------- Trang HTML ----------
TEMPLATE = r"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Dự phóng Ichimoku: chạy lại quá khứ</title>
<style>
  :root {
    --bg: #131722; --panel: #1e222d; --panel-2: #262b38; --border: #2a2e39; --grid: #2a2e39;
    --text: #d1d4dc; --muted: #9598a1; --accent: #2962ff; --up: #26a69a; --down: #ef5350;
    --good: #0aac23; --warn: #fbb315; --bad: #dc3c3d;
    --tenkan: #3d8bff; --kijun: #e5544f; --spanA: #8a93a6; --spanB: #d28e05; --dg65: #cf54e8; --dg129: #00a79d; --price: #d1d4dc; --gap: #ffe566; --trend: #9fb4d8; --thin: #9ccc65;
    color-scheme: dark;
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--text); font: 14px/1.5 -apple-system, "Segoe UI", Roboto, Arial, sans-serif; }
  main { max-width: 1440px; margin: 0 auto; padding: 20px 24px 48px; }
  h1 { font-size: 20px; margin: 0 0 2px; }
  h2 { font-size: 16px; margin: 0 0 2px; }
  p { margin: 0; }
  .muted { color: var(--muted); }
  .card { background: var(--panel); border: 1px solid var(--border); border-radius: 8px; padding: 16px; margin-top: 16px; }
  .row { display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center; }
  .controls { margin-top: 16px; }
  button { font: inherit; color: var(--text); background: var(--panel-2); border: 1px solid var(--border); border-radius: 6px; padding: 5px 12px; cursor: pointer; }
  button:hover { border-color: var(--muted); }
  button:disabled { opacity: .4; cursor: not-allowed; }
  button:focus-visible, input:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  button[aria-pressed="true"] { background: var(--accent); border-color: var(--accent); color: #fff; }
  .seg { display: inline-flex; flex-wrap: wrap; gap: 4px; }
  .time { flex: 1 1 340px; min-width: 0; display: flex; align-items: center; gap: 8px; }
  .time span { white-space: nowrap; }
  .time input { flex: 1; min-width: 60px; accent-color: var(--accent); }
  .time output { min-width: 92px; font-weight: 600; font-variant-numeric: tabular-nums; }
  #trial output { white-space: nowrap; }
  main.trial .spoil { display: none; }
  .chips { margin: 0 0 10px; }
  .chip { display: inline-flex; align-items: center; gap: 8px; padding: 3px 10px; }
  .chip[aria-pressed="true"] { background: var(--panel-2); border-color: var(--muted); color: var(--text); }
  .chip[aria-pressed="false"] { opacity: .5; }
  .key { width: 18px; height: 0; border-top: 3px solid var(--c); }
  .key.dash { border-top-style: dashed; }
  #chart { position: relative; height: 560px; }
  #line-tip { position: absolute; z-index: 5; pointer-events: none; width: max-content; max-width: 320px; background: var(--panel-2); border: 1px solid var(--border); border-radius: 6px; padding: 8px 10px; font-size: 12px; font-variant-numeric: tabular-nums; box-shadow: 0 6px 18px rgba(0, 0, 0, .45); }
  #line-tip .t { display: flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 600; white-space: nowrap; }
  #line-dot { position: absolute; z-index: 4; width: 9px; height: 9px; border: 2px solid var(--panel); border-radius: 50%; transform: translate(-50%, -50%); pointer-events: none; }
  #read { display: flex; flex-wrap: wrap; gap: 2px 20px; align-content: flex-start; min-height: 58px; margin-bottom: 6px; font-size: 12px; font-variant-numeric: tabular-nums; }
  #read .d { flex-basis: 100%; }
  #read .r { display: inline-flex; gap: 7px; align-items: center; }
  #read b { font-weight: 600; }
  .how { margin-top: 8px; font-size: 13px; }
  .verdict { font-size: 15px; margin-top: 16px; }
  .scroll { overflow-x: auto; margin-top: 10px; }
  table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }
  th, td { padding: 6px 10px; text-align: right; white-space: nowrap; border-bottom: 1px solid var(--border); }
  th { font-weight: 500; color: var(--muted); }
  th:first-child, td:first-child { text-align: left; }
  thead tr + tr th:first-child { text-align: right; }
  th.g { text-align: center; color: var(--text); }
  .gs { border-left: 1px solid var(--border); }
  td .key { display: inline-block; vertical-align: middle; margin-right: 8px; }
  #rank button, #frames-table button { padding: 2px 10px; font-weight: 600; }
  .up { color: var(--up); } .down { color: var(--down); }
  .tag { display: inline-flex; gap: 5px; align-items: center; }
  .tag i { font-style: normal; font-weight: 700; }
  #rel { position: relative; margin-top: 12px; }
  #rel svg { display: block; width: 100%; height: 300px; }
  #tip { position: absolute; pointer-events: none; background: var(--panel-2); border: 1px solid var(--border); border-radius: 6px; padding: 8px 10px; font-size: 12px; min-width: 170px; }
  #tip div { display: flex; align-items: center; gap: 8px; }
  #tip b { min-width: 42px; text-align: right; font-variant-numeric: tabular-nums; }
  .legend { display: flex; flex-wrap: wrap; gap: 4px 16px; margin-top: 10px; font-size: 13px; }
  .legend span { display: inline-flex; gap: 8px; align-items: center; }
  ul { margin: 6px 0 0; padding-left: 20px; }
  li { margin: 3px 0; }
</style>
</head>
<body>
<main>
  <h1>Dự phóng Ichimoku: chạy lại quá khứ</h1>
  <p class="muted" id="sub"></p>

  <section class="card spoil" id="rank-card" hidden>
    <h2>Mã mạnh và được đánh giá cao</h2>
    <p class="muted" id="rank-sub"></p>
    <div class="scroll"><table id="rank"></table></div>
    <p class="how muted">Bấm vào mã để xem biểu đồ. Điểm kỹ thuật: TradingView tổng hợp từ nhiều chỉ báo. Chuyên gia: khuyến nghị của các công ty chứng khoán, trong ngoặc là số người chấm. Góc RRG tính theo chu kỳ 1 tháng; “Suy yếu” nghĩa là vẫn mạnh hơn thị trường nhưng đà đang chậm lại, không phải đang yếu. Số trong ngoặc ở hai cột dao găm: đường đó đổi bao nhiêu so với hôm nay.</p>
  </section>

  <div class="row controls">
    <div class="seg" id="syms" role="group" aria-label="Mã"></div>
    <div class="seg" id="tfs" role="group" aria-label="Khung thời gian"></div>
  </div>
  <div class="row controls" style="margin-top:8px">
    <div class="time">
      <span id="cut-label">Mốc dự báo</span>
      <button type="button" id="prev" aria-label="Lùi một nến">◀</button>
      <input type="range" id="cut" aria-labelledby="cut-label">
      <button type="button" id="next" aria-label="Tới một nến">▶</button>
      <output id="cut-day"></output>
    </div>
    <div class="seg">
      <button type="button" id="play">Chạy lần lượt</button>
      <button type="button" id="back26"></button>
      <button type="button" id="today">Mới nhất</button>
      <button type="button" id="try" aria-pressed="false"></button>
    </div>
  </div>

  <section class="card" id="trial" hidden>
    <div class="row">
      <span id="guess-ask"></span>
      <div class="seg" id="guess" role="group" aria-labelledby="guess-ask">
        <button type="button" data-v="1">▲ Tăng</button>
        <button type="button" data-v="-1">▼ Giảm</button>
      </div>
      <div class="time">
        <span id="open-label">Mở giá thật</span>
        <button type="button" id="open-prev" aria-label="Che lại một nến">◀</button>
        <input type="range" id="open" min="0" aria-labelledby="open-label">
        <button type="button" id="open-next" aria-label="Mở thêm một nến">▶</button>
        <output id="open-day"></output>
      </div>
      <button type="button" id="reveal">Mở dần</button>
    </div>
    <p class="verdict" id="trial-say" role="status" style="margin-top:10px"></p>
    <p class="how muted" id="trial-note"></p>
  </section>

  <section class="card">
    <div class="row chips" id="chips" role="group" aria-label="Ẩn hoặc hiện từng đường"></div>
    <div id="read"></div>
    <div id="chart"></div>
    <p class="how muted">Nét đứt có mũi tên: dự phóng tính tại mốc dự báo. Tenkan và Kijun đậm trong 10 nến đầu, sau đó mảnh; các đường khác đậm ở đoạn đáng tin (từ 75% số lần lệch dưới 1 ATR). Nét liền mờ và nến mờ bên phải vạch: những gì đã thực sự xảy ra sau đó. Mây trong 26 nến đầu sau vạch đã biết sẵn từ giá cũ nên luôn khớp, không phải dự báo; phần dự báo của mây là 10 nến tiếp theo (nến thứ 27 tới 36). Dải xanh lá: chỗ mây mỏng của từng khung, vẽ ngang theo mức giá. Rê chuột vào một đường để xem giải thích. Cuộn để phóng to, kéo để xem vùng khác.</p>
    <p class="how muted" id="tf-note"></p>
  </section>

  <section class="card">
    <h2 id="balance-title"></h2>
    <p class="verdict" id="balance-say" style="margin-top:8px"></p>
    <p class="muted" id="balance-thin"></p>
    <div class="scroll"><table id="balance-table"></table></div>
    <p class="how muted">Mây mỏng: chỗ mây dày dưới 1 ATR trong 26 nến tới của mỗi khung; “đổi màu” là khe mây, nơi hai mép mây cắt nhau. Chỉ dùng nến đã đóng tại mốc dự báo. “Trùng Kijun”: giữa vùng cách Kijun không quá 1 ATR.</p>
    <p class="how"><b>Đo trên 99 mã, nến ngày 2013 tới 12/2026:</b> trong 17 phiên, giá chạm Kijun 57–59% số lần, nhưng chạm mức đối xứng ở phía ngược lại còn nhiều hơn, 61–62%. Khi giá cách xa Kijun, thường là Kijun đi về phía giá chứ không phải giá đi về Kijun. Kéo đường giá theo mây mỏng đa khung thì sai số tăng, nên mây mỏng chỉ được vẽ ra.</p>
  </section>

  <section class="card spoil">
    <h2 id="frames-title"></h2>
    <p class="muted">Tính tại nến mới nhất đã đóng của từng khung. Bấm vào khung để xem biểu đồ.</p>
    <div class="scroll"><table id="frames-table"></table></div>
    <p class="how muted">Dao găm nằm dưới giá là hỗ trợ, trên giá là kháng cự. “Đáng tin tới”: số nến mà từ 75% số lần dự phóng lệch không quá 1 ATR, đo trên mọi mã. Dấu * là có dưới 5 giai đoạn tách rời để kiểm, chỉ nên tham khảo.</p>
  </section>

  <section class="card spoil">
    <h2 id="gap-title"></h2>
    <p class="verdict" id="gap-say" style="margin-top:8px"></p>
    <p class="muted" id="gap-trend"></p>
    <div class="scroll"><table id="gap-table"></table></div>
    <p class="how muted">Khe mây: giá vừa vượt mây (trong 26 nến qua) và mây phía trước xoắn đổi màu ở chỗ dày dưới 1 ATR; hướng là từ giá tới khe đó. Mây 26 nến tới đã biết trước nên vị trí khe là chắc chắn, chỉ có việc giá tìm tới đó là chưa chắc. “Mức đối xứng” cách giá bằng đúng khe mây nhưng ở phía ngược lại: khe mây có sức hút thật khi cột “chạm khe” cao hơn hẳn cột này. Xu hướng: tăng khi 2 đỉnh và 2 đáy gần nhất đều cao dần, giảm khi đều thấp dần.</p>
    <p class="how"><b>Đo trên mẫu lớn hơn</b> (102 mã giao dịch nhiều nhất, khung ngày, 2013 tới 18/12/2026): giá chạm khe mây 45% số lần, chạm mức đối xứng 51%. Hướng được nhiều khung ngày, tuần, tháng đồng ý nhất đúng 48,8% sau 26 phiên. Tức là quy tắc này chưa cho lợi thế nào.</p>
  </section>

  <section class="card">
    <h2 id="now-title"></h2>
    <p class="verdict" id="verdict"></p>
    <div class="scroll"><table id="now"></table></div>
    <p class="how muted" id="now-note"></p>
  </section>

  <section class="card">
    <h2 id="rel-title"></h2>
    <p class="muted" id="rel-sub"></p>
    <div class="row" style="margin-top:10px">
      <div class="seg" id="scope" role="group" aria-label="Phạm vi thống kê"></div>
      <div class="seg" id="tol" role="group" aria-label="Mức lệch coi là trúng"></div>
    </div>
    <div class="legend" id="rel-legend"></div>
    <div id="rel"><svg role="img" aria-label="Tỉ lệ trúng theo số nến tới"></svg><div id="tip" hidden></div></div>
    <div class="scroll"><table id="stats"></table></div>
    <p class="how muted">Dấu * và chữ mờ: dưới 5 giai đoạn tách rời, quá ít để tin. Gạch ngang: chưa có mốc nào đủ kết quả.</p>
  </section>

  <section class="card">
    <h2>Đọc kết quả thế nào cho đúng</h2>
    <ul>
      <li><b>Đường Ichimoku dễ đoán hơn giá.</b> Mỗi đường là trung điểm đỉnh và đáy của nhiều nến cũ, nên phần lớn giá trị 26 nến tới đã nằm sẵn trong quá khứ. Trúng đường không có nghĩa là trúng giá.</li>
      <li><b>Tenkan, Kijun đã gần hết mức có thể chính xác hơn.</b> Sau 9 nến, cửa sổ của Tenkan không còn nến cũ nào (Kijun là 17 nến), nên đường chỉ còn phụ thuộc giá tương lai. Thử một mô hình học máy với 71 tín hiệu cũng không làm tốt hơn công thức đang dùng.</li>
      <li><b>Các mốc liền nhau chồng lên nhau.</b> <span id="eff"></span> giai đoạn 26 nến tách rời, nên chênh lệch vài % giữa các đường chưa chắc có ý nghĩa.</li>
      <li><b>Đường dự phóng dùng bộ tín hiệu rút gọn:</b> chưa có Wyckoff, số thời gian và mục tiêu N/V/E/NT. Mây mỏng, khe mây và trendline chỉ được vẽ ra, không làm đổi đường dự phóng. Mỗi khung tính độc lập, chưa dùng khung này để dự phóng khung kia.</li>
      <li><b>Khung nhỏ chỉ kiểm được vài tháng gần đây,</b> vì nguồn VNDirect không còn nến 15 phút liền mạch xa hơn. Kết quả đó chỉ đúng với kiểu thị trường của giai đoạn này.</li>
      <li><b>Khung tháng có rất ít mẫu.</b> Mỗi mã chỉ có khoảng 14 năm dữ liệu, mà riêng dao găm 129 đã cần 129 tháng mới tính được.</li>
      <li><b>Ngày của các nến tương lai là tạm tính:</b> nghỉ Tết 2027 lấy theo lịch hành chính dự kiến (4–10/02), HOSE chưa công bố.</li>
      <li id="bias" hidden><b>Nhóm này được chọn vì đang mạnh hôm nay.</b> Vì vậy quá khứ gần đây của chúng chắc chắn đẹp. Đừng đọc biểu đồ như bằng chứng rằng mua mã mạnh thì sẽ lãi: trang này chưa kiểm tra điều đó.</li>
      <li>Công cụ nghiên cứu, không phải khuyến nghị mua bán.</li>
    </ul>
  </section>
</main>

<script>__LIB__</script>
<script type="application/json" id="meta">__META__</script>
__FRAMES__
<script>
(function () {
  "use strict";
  const M = JSON.parse(document.getElementById("meta").textContent);
  const LW = LightweightCharts;
  const H = M.H;
  const TRY = M.try;
  const $ = (id) => document.getElementById(id);
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  // Thứ tự 6 đường trong mảng dự phóng của Python (LINES rồi tới giá).
  const FC = ["tenkan", "kijun", "spanB", "dg65", "dg129", "price"];
  const NAME = { tenkan: "Tenkan 9", kijun: "Kijun 17", spanA: "Senkou A", spanB: "Senkou B 26", dg65: "Dao găm 65", dg129: "Dao găm 129", price: "Giá" };
  const ROWS = ["tenkan", "kijun", "spanA", "spanB", "dg65", "dg129", "price"];
  const METHOD = { A: "Giá đi ngang", T: "Xu hướng", C: "Mô hình học", B: "Kết hợp", N: "Nới đỉnh/đáy" };
  const COLOR = Object.fromEntries([...ROWS, "gap", "trend", "thin"].map((k) => [k, css("--" + k)]));
  const SHIFT = { spanA: H, spanB: H }; // mây vẽ dịch tới 26 nến
  const AHEAD = (key) => (SHIFT[key] ? M.cloud : H); // mây chỉ dự phóng vài nến
  const fade = (hex, a) => hex + Math.round(a * 255).toString(16).padStart(2, "0");

  const CHIPS = [
    { id: "price", label: "Giá", keys: ["price"] },
    { id: "tenkan", label: "Tenkan 9", keys: ["tenkan"] },
    { id: "kijun", label: "Kijun 17", keys: ["kijun"] },
    { id: "cloud", label: "Mây (Senkou A, B)", keys: ["spanA", "spanB"] },
    { id: "dg65", label: "Dao găm 65", keys: ["dg65"] },
    { id: "dg129", label: "Dao găm 129", keys: ["dg129"] },
    { id: "thin", label: "Mây mỏng đa khung", keys: ["thin"] },
    { id: "gap", label: "Khe mây", keys: ["gap"] },
    { id: "trend", label: "Trendline", keys: ["trend"] },
  ];

  const names = M.names;
  const START_TF = M.frames.D ? "D" : Object.keys(M.frames)[0];
  const state = { tf: "", sym: names[0], cut: 0, on: new Set(CHIPS.map((c) => c.id)), old: false, scope: "all", tol: 1, trial: null };
  let F = null; // {mã: dữ liệu} của khung đang xem
  let S = null; // dữ liệu mã đang xem
  const unit = () => M.frames[state.tf].unit;

  /* Mỗi khung là một khối gzip riêng, chỉ giải nén khi mở tới. */
  const opened = {};
  async function openFrame(tf) {
    if (!opened[tf]) {
      const bytes = Uint8Array.from(atob($("data-" + tf).textContent), (c) => c.charCodeAt(0));
      const plain = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
      opened[tf] = JSON.parse(await new Response(plain).text());
    }
    return opened[tf];
  }

  /* Mây mỏng của từng khung tại mốc `cut`: lấy nến cuối mà khung đó đã đóng lúc ấy. Thiếu khung = lúc ấy chưa đủ nến. */
  let Z = {};
  const ZONE_TF = ["1h", "4h", "D", "W", "M"].filter((tf) => M.frames[tf]);
  function zonesAt(cut) {
    const out = [], now = S.end[cut];
    for (const tf of ZONE_TF) {
      const list = (Z[state.sym] || {})[tf] || [];
      let from = 0, to = list.length;
      while (from < to) { const mid = (from + to) >> 1; if (list[mid][0] <= now) from = mid + 1; else to = mid; }
      if (!from) continue;
      const [, k, low, high, twist] = list[from - 1];
      out.push(k ? { tf, k, low, high, twist } : { tf });
    }
    return out;
  }

  const last = () => S.c.length - 1;
  /* Nến cuối được phép hiện. Đang thử đoán thì mọi chỗ vẽ và đọc kết quả phải dừng ở phần đã mở. */
  const seen = () => (state.trial ? state.cut + state.trial.open : last());
  const shown = (key) => CHIPS.some((c) => state.on.has(c.id) && c.keys.includes(key));

  const num = (v, d = 0) => v.toLocaleString("vi-VN", { minimumFractionDigits: d, maximumFractionDigits: d });
  const price = (v, scale) => num(v / scale, scale > 1 ? 1 : 0);
  const money = (v) => price(v, S.scale);
  const signed = (v, d) => (v > 0 ? "+" : "") + num(v, d);
  /* Mốc thời gian của nến: ngày dạng chữ, hoặc giờ VN dạng unix giây ở khung trong phiên. */
  function dmy(t, tf = state.tf) {
    if (typeof t === "number") {
      const iso = new Date(t * 1000).toISOString();
      return `${iso.slice(11, 16)} ${iso.slice(0, 10).split("-").reverse().join("/")}`;
    }
    const day = t.split("-").reverse().join("/");
    return tf === "M" ? "tháng " + day.slice(3) : tf === "W" ? "tuần " + day : day;
  }

  /* Giá trị dự phóng của đường `key` tại mốc `cut`, sau h nến (1…26); null khi đường chưa đủ nến để tính. */
  function forecast(cut, key, h) {
    const row = S.fc[cut - S.first];
    const at = (k) => row[FC.indexOf(k) * H + h - 1];
    const v = key === "spanA" ? (at("tenkan") + at("kijun")) / 2 : at(key);
    return v === null ? null : v + S.c[cut];
  }
  const actual = (key, i) => (key === "price" ? S.c[i] : S.line[key][i]);

  function el(tag, attrs, ...kids) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === "class") node.className = v;
      else if (k === "style") node.style.cssText = v;
      else node.setAttribute(k, v);
    }
    node.append(...kids);
    return node;
  }
  const keyMark = (key, dash) => el("span", { class: "key" + (dash ? " dash" : ""), style: `--c:${COLOR[key]}` });

  /* ---------- Biểu đồ ---------- */
  const chart = LW.createChart($("chart"), {
    autoSize: true,
    layout: { background: { type: LW.ColorType.Solid, color: css("--panel") }, textColor: css("--text") },
    grid: { vertLines: { visible: false }, horzLines: { color: css("--grid") } },
    rightPriceScale: { borderColor: css("--border"), scaleMargins: { top: 0.08, bottom: 0.06 } },
    timeScale: { borderColor: css("--border") },
    crosshair: { mode: LW.CrosshairMode.Normal },
    localization: { locale: "vi-VN", dateFormat: "dd/MM/yyyy" },
  });
  const priceFormat = { type: "custom", minMove: 1, formatter: (v) => money(v) };
  const candles = chart.addSeries(LW.CandlestickSeries, {
    upColor: css("--up"), downColor: css("--down"), borderVisible: false, priceFormat, priceLineVisible: false, lastValueVisible: false,
  });
  const quiet = { priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, priceFormat };
  const real = {}, dash = {}, tail = {}; // dash: đoạn dự phóng đậm, tail: đoạn mảnh nối sau
  for (const key of ROWS) {
    if (key !== "price") real[key] = chart.addSeries(LW.LineSeries, { ...quiet, color: COLOR[key], lineWidth: key.startsWith("span") ? 1 : 2 });
    dash[key] = chart.addSeries(LW.LineSeries, { ...quiet, color: COLOR[key], lineWidth: 3, lineStyle: LW.LineStyle.Dashed });
    tail[key] = chart.addSeries(LW.LineSeries, { ...quiet, color: fade(COLOR[key], 0.6), lineWidth: 2, lineStyle: LW.LineStyle.Dashed });
  }

  /* Lớp vẽ thêm: mây, vạch ngày dự báo, mũi tên, nhãn, các dự phóng cũ. */
  const X = (i) => chart.timeScale().logicalToCoordinate(i);
  const Y = (v) => candles.priceToCoordinate(v);

  /* Số nến đầu vẽ đậm: Tenkan, Kijun cố định theo M.bold, đường khác theo đoạn đáng tin. */
  const trusted = (key) => reach(M.all[state.tf][key].slice(0, AHEAD(key)), (cell) => cell[3]);
  const boldOf = (key) => (key === "tenkan" || key === "kijun" ? M.bold : trusted(key));

  function drawUnder({ context: ctx, mediaSize }) {
    if (!S) return;
    const { cut } = state;
    if (state.on.has("thin")) {
      for (const z of zonesAt(cut)) {
        if (!z.k) continue;
        const y0 = Y(z.high), y1 = Y(z.low), h = Math.max(3, y1 - y0);
        ctx.fillStyle = fade(COLOR.thin, 0.16);
        ctx.fillRect(X(cut), (y0 + y1 - h) / 2, mediaSize.width - X(cut), h);
      }
    }
    if (!state.on.has("cloud")) return;
    const band = (from, to, at, alpha) => {
      for (let i = from; i < to; i++) {
        const [a0, b0] = at(i), [a1, b1] = at(i + 1);
        const x0 = X(i), x1 = X(i + 1);
        if (x0 === null || x1 === null || [a0, b0, a1, b1].includes(null)) continue;
        ctx.fillStyle = fade(a0 + a1 >= b0 + b1 ? "#43a047" : "#f44336", alpha);
        ctx.beginPath();
        ctx.moveTo(x0, Y(a0)); ctx.lineTo(x1, Y(a1)); ctx.lineTo(x1, Y(b1)); ctx.lineTo(x0, Y(b0));
        ctx.fill();
      }
    };
    band(H, cut + H, (i) => [S.line.spanA[i - H], S.line.spanB[i - H]], 0.2);
    const ahead = (i) => {
      const h = i - cut - H;
      return h === 0 ? [S.line.spanA[cut], S.line.spanB[cut]] : [forecast(cut, "spanA", h), forecast(cut, "spanB", h)];
    };
    band(cut + H, cut + H + M.cloud, ahead, 0.1);
  }

  function drawOver({ context: ctx, mediaSize }) {
    if (!S) return;
    const { cut } = state;

    if (state.old) { // các dự phóng cũ, cách nhau 26 nến
      ctx.lineWidth = 1.5;
      for (let c = cut % H; c <= seen(); c += H) {
        if (c < S.first || c === cut) continue;
        for (const key of ROWS) {
          if (!shown(key) || forecast(c, key, H) === null) continue;
          const sh = SHIFT[key] || 0;
          ctx.strokeStyle = ctx.fillStyle = COLOR[key];
          ctx.setLineDash([4, 3]);
          ctx.beginPath();
          ctx.moveTo(X(c + sh), Y(actual(key, c)));
          for (let h = 1; h <= AHEAD(key); h++) ctx.lineTo(X(c + sh + h), Y(forecast(c, key, h)));
          ctx.stroke();
          ctx.setLineDash([]);
          ctx.beginPath();
          ctx.arc(X(c + sh), Y(actual(key, c)), 3, 0, 7);
          ctx.fill();
        }
      }
    }

    if (state.on.has("trend") && S.trend[cut - S.first]) {
      const [, , t0, t1, b0, b1] = S.trend[cut - S.first];
      ctx.strokeStyle = ctx.fillStyle = COLOR.trend;
      ctx.lineWidth = 1.25;
      for (const [p, q, v] of [[t0, t1, S.h], [b0, b1, S.l]]) {
        if (p < 0) continue; // đỉnh/đáy nằm trước phần dữ liệu đưa vào trang
        const end = cut + H, at = (i) => v[q] + ((v[q] - v[p]) / (q - p)) * (i - q);
        ctx.beginPath(); ctx.moveTo(X(p), Y(v[p])); ctx.lineTo(X(cut), Y(at(cut))); ctx.stroke();
        ctx.setLineDash([2, 4]);
        ctx.beginPath(); ctx.moveTo(X(cut), Y(at(cut))); ctx.lineTo(X(end), Y(at(end))); ctx.stroke();
        ctx.setLineDash([]);
        for (const i of [p, q]) { ctx.beginPath(); ctx.arc(X(i), Y(v[i]), 3, 0, 7); ctx.fill(); }
      }
    }

    const x = X(cut);
    ctx.strokeStyle = css("--muted");
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, mediaSize.height); ctx.stroke();
    ctx.font = '12px -apple-system, "Segoe UI", Roboto, Arial, sans-serif';
    ctx.textBaseline = "middle";
    ctx.fillStyle = css("--text");
    ctx.fillText("Dự báo tại " + dmy(S.days[cut]), x + 6, mediaSize.height - 12);

    const gap = state.on.has("gap") && S.gap[cut - S.first];
    if (gap) {
      const gx = X(cut + gap[0]), gy = Y(gap[1]);
      ctx.strokeStyle = COLOR.gap;
      ctx.lineWidth = 1.5;
      ctx.setLineDash([2, 3]);
      ctx.beginPath(); ctx.moveTo(x, Y(S.c[cut])); ctx.lineTo(gx, gy); ctx.stroke();
      ctx.setLineDash([]);
      ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(gx, gy, 7, 0, 7); ctx.stroke();
      const text = `Khe mây ${money(gap[1])}`, w = ctx.measureText(text).width, below = gap[1] < S.c[cut];
      ctx.fillStyle = "rgba(30,34,45,.9)";
      ctx.fillRect(gx - w / 2 - 5, gy + (below ? 12 : -29), w + 10, 17);
      ctx.fillStyle = css("--text");
      ctx.fillText(text, gx - w / 2, gy + (below ? 21 : -20));
    }

    const tags = [];
    for (const key of ROWS) {
      if (!shown(key) || forecast(cut, key, H) === null) continue;
      const n = AHEAD(key), end = cut + n + (SHIFT[key] || 0);
      const x1 = X(end), y1 = Y(forecast(cut, key, n)), x0 = X(end - 4), y0 = Y(forecast(cut, key, n - 4));
      const angle = Math.atan2(y1 - y0, x1 - x0);
      ctx.save();
      ctx.translate(x1, y1);
      ctx.rotate(angle);
      ctx.fillStyle = fade(COLOR[key], boldOf(key) < n ? 0.75 : 1);
      ctx.beginPath(); ctx.moveTo(10, 0); ctx.lineTo(-2, -6); ctx.lineTo(-2, 6); ctx.fill();
      ctx.restore();
      tags.push({ key, x: x1, y: y1, at: y1, text: `${NAME[key]}  ${money(forecast(cut, key, n))}` });
    }
    // Nhãn mây mỏng: một cột sát mép phải. Màn hình hẹp thì bỏ, đã có bảng bên dưới.
    if (state.on.has("thin") && mediaSize.width >= 700) {
      for (const z of zonesAt(cut)) {
        const y = z.k ? Y((z.low + z.high) / 2) : -1;
        if (y < 0 || y > mediaSize.height) continue;
        const text = `${M.frames[z.tf].name}: ${z.twist ? "khe" : "mỏng"}`;
        tags.push({ key: "thin", x: mediaSize.width - ctx.measureText(text).width - 50, y, at: y, text });
      }
    }
    // Nhãn cuối đường: cùng cột thì giãn ra cho khỏi đè, nối về đầu mũi tên bằng một nét mảnh.
    let edge = 0; // mép phải của cột nhãn đầu: nhãn mây phải đứng sau nó, vì mây chỉ dài hơn 10 nến
    for (const col of [tags.filter((t) => t.key !== "thin" && !SHIFT[t.key]), tags.filter((t) => SHIFT[t.key]), tags.filter((t) => t.key === "thin")]) {
      col.sort((a, b) => a.y - b.y);
      for (let pass = 0; pass < 60; pass++) {
        for (let k = 1; k < col.length; k++) {
          const gap = 18 - (col[k].at - col[k - 1].at);
          if (gap > 0) { col[k].at += gap / 2; col[k - 1].at -= gap / 2; }
        }
      }
      for (const t of col) {
        const w = ctx.measureText(t.text).width;
        const left = SHIFT[t.key] ? Math.max(t.x + 24, edge + 8) : t.x + 24;
        if (t.key !== "thin" && !SHIFT[t.key]) edge = Math.max(edge, left + w + 16);
        ctx.strokeStyle = fade(COLOR[t.key], 0.7);
        ctx.beginPath(); ctx.moveTo(t.x + 10, t.y); ctx.lineTo(left, t.at); ctx.stroke();
        ctx.fillStyle = "rgba(30,34,45,.9)";
        ctx.fillRect(left, t.at - 8, w + 16, 17);
        ctx.fillStyle = COLOR[t.key];
        ctx.fillRect(left, t.at - 8, 3, 17);
        ctx.fillStyle = css("--text");
        ctx.fillText(t.text, left + 9, t.at + 1);
      }
    }
  }

  let repaint = () => {};
  const layer = (zOrder, fn) => ({
    attached: ({ requestUpdate }) => { repaint = requestUpdate; },
    paneViews: () => [{ zOrder: () => zOrder, renderer: () => ({ draw: (target) => target.useMediaCoordinateSpace(fn) }) }],
    updateAllViews() {},
  });
  candles.attachPrimitive(layer("bottom", drawUnder));
  candles.attachPrimitive(layer("top", drawOver));

  function drawChart() {
    const { cut } = state;
    const t = S.days;
    candles.setData(t.map((time, i) => {
      if (i > seen()) return { time };
      const bar = { time, open: S.o[i], high: S.h[i], low: S.l[i], close: S.c[i] };
      if (i > cut) bar.color = bar.wickColor = fade(bar.close >= bar.open ? css("--up") : css("--down"), 0.45);
      return bar;
    }));
    for (const key of ROWS) {
      const sh = SHIFT[key] || 0;
      const visible = shown(key);
      if (real[key]) {
        real[key].applyOptions({ visible });
        // Tới ngày dự báo là đường đã biết (mây biết trước 26 nến); sau đó là kết quả thật, vẽ mờ.
        real[key].setData(!visible ? [] : S.line[key].map((value, i) => value === null || i > seen() ? { time: t[i + sh] } : ({ time: t[i + sh], value, color: i > cut ? fade(COLOR[key], 0.55) : COLOR[key] })));
      }
      const ready = visible && forecast(cut, key, H) !== null;
      const points = [{ time: t[cut + sh], value: actual(key, cut) }];
      for (let h = 1; h <= AHEAD(key); h++) points.push({ time: t[cut + sh + h], value: forecast(cut, key, h) });
      const bold = boldOf(key);
      for (const line of [dash[key], tail[key]]) line.applyOptions({ visible });
      dash[key].setData(ready && bold ? points.slice(0, bold + 1) : []);
      tail[key].setData(ready && bold < AHEAD(key) ? points.slice(bold) : []);
    }
    repaint();
    showTip(); // đổi mốc dự báo mà con trỏ đứng yên thì nội dung cũng phải đổi
  }

  /* ---------- Ô giải thích khi rê chuột vào một đường ---------- */
  const MIDDLE = (n) => `Giữa đỉnh cao nhất và đáy thấp nhất của ${n} nến gần nhất.`;
  const DAGGER = " Nằm dưới giá là hỗ trợ, nằm trên giá là kháng cự.";
  const ABOUT = {
    tenkan: MIDDLE(9), kijun: MIDDLE(17), dg65: MIDDLE(65) + DAGGER, dg129: MIDDLE(129) + DAGGER,
    spanA: "Trung bình của Tenkan và Kijun. Là một mép của mây, vẽ tới trước 26 nến.",
    spanB: MIDDLE(26) + " Là một mép của mây, vẽ tới trước 26 nến.",
    price: `Giá đi nửa quãng về Kijun trong ${M.pull[1]} nến (bằng chu kỳ Kijun), rồi đi ngang. Không đoán đúng hướng hơn tung đồng xu.`,
  };
  const HIT = 6; // px: con trỏ cách đường chừng này trở xuống là đang chỉ vào đường

  /* Đường dự phóng `key` tính tại mốc `cut`: so với kết quả thật (nếu đã có) và cho biết còn đáng tin không. */
  function guessTrace(key, cut) {
    const start = cut + (SHIFT[key] || 0);
    const sure = trusted(key);
    const at = (i) => (i < start || i > start + AHEAD(key) ? null : i === start ? actual(key, cut) : forecast(cut, key, i - start));
    const notes = (i) => {
      const h = i - start, j = cut + h, out = [];
      if (h && j <= seen()) {
        const off = at(i) - actual(key, j);
        out.push(`Thật: ${money(actual(key, j))}` + (off ? `. Dự phóng ${off < 0 ? "thấp" : "cao"} hơn ${money(Math.abs(off))} (${num(Math.abs(off) / S.atr[cut], 1)} ATR).` : ", đúng bằng dự phóng."));
      } else if (h) out.push("Chưa có kết quả thật để so.");
      out.push(h <= sure ? "Đoạn đáng tin: trong quá khứ, ít nhất 3 trên 4 lần lệch không quá 1 ATR." : `Chỉ để tham khảo: đường này chỉ đáng tin trong ${sure} ${unit()} đầu${h <= boldOf(key) ? ", càng xa sai số càng tăng nhanh" : ""}.`);
      if (key === "price") out.push(ABOUT.price);
      return out;
    };
    return { name: `${NAME[key]} dự phóng`, color: COLOR[key], at, notes, when: `tính tại ${dmy(S.days[cut])}` };
  }

  /* Những đường đang vẽ: at(i) = giá tại nến i, null = không có. */
  function traces() {
    const { cut } = state, out = [];
    for (const key of ROWS) {
      if (!shown(key)) continue;
      const sh = SHIFT[key] || 0;
      if (key !== "price") {
        out.push({
          name: NAME[key], color: COLOR[key],
          at: (i) => (i < sh || i - sh > seen() ? null : actual(key, i - sh)),
          notes: (i) => [i > cut + sh ? "Kết quả thật, lúc dự báo chưa biết." : i > cut ? "Đã biết sẵn lúc dự báo vì tính từ giá cũ, không phải dự báo." : "", ABOUT[key]].filter(Boolean),
        });
      }
      if (forecast(cut, key, H) !== null) out.push(guessTrace(key, cut));
      if (state.old) for (let c = cut % H; c <= seen(); c += H) if (c >= S.first && c !== cut && forecast(c, key, H) !== null) out.push(guessTrace(key, c));
    }
    const straight = (name, color, i0, v0, i1, v1, end, notes) =>
      out.push({ name, color, at: (i) => (i < i0 || i > end ? null : v0 + ((v1 - v0) * (i - i0)) / (i1 - i0)), notes: () => notes });
    const t = state.on.has("trend") && S.trend[cut - S.first];
    if (t && t[2] >= 0) straight("Trendline đỉnh", COLOR.trend, t[2], S.h[t[2]], t[3], S.h[t[3]], cut + H, ["Nối hai đỉnh gần nhất rồi kéo dài."]);
    if (t && t[4] >= 0) straight("Trendline đáy", COLOR.trend, t[4], S.l[t[4]], t[5], S.l[t[5]], cut + H, ["Nối hai đáy gần nhất rồi kéo dài."]);
    const g = state.on.has("gap") && S.gap[cut - S.first];
    if (g) straight("Đường tới khe mây", COLOR.gap, cut, S.c[cut], cut + g[0], g[1], cut + g[0], [`Giá vừa vượt mây, mây phía trước mỏng và đổi màu sau ${g[0]} ${unit()}.`]);
    return out;
  }

  /* Khoảng cách (px) từ con trỏ tới các đoạn của đường trong vòng `span` nến quanh nến i. */
  function distance(point, i, span, at) {
    const spot = (k) => { const v = at(k); return v === null ? null : { x: X(k), y: Y(v) }; };
    let best = Infinity, a = spot(i - span);
    for (let k = i - span + 1; k <= i + span; k++) {
      const b = spot(k);
      if (a && b) {
        const dx = b.x - a.x, dy = b.y - a.y;
        const s = Math.max(0, Math.min(1, ((point.x - a.x) * dx + (point.y - a.y) * dy) / (dx * dx + dy * dy || 1)));
        best = Math.min(best, Math.hypot(point.x - a.x - s * dx, point.y - a.y - s * dy));
      }
      a = b;
    }
    return best;
  }

  const lineTip = el("div", { id: "line-tip" }), lineDot = el("div", { id: "line-dot" });
  lineTip.hidden = lineDot.hidden = true;
  $("chart").append(lineDot, lineTip);
  let pointer = null; // vị trí con trỏ trên biểu đồ; null = ngoài biểu đồ

  function showTip() {
    let best = null;
    if (S && pointer) {
      const bar = chart.timeScale().coordinateToLogical(pointer.x);
      const span = Math.ceil(HIT / chart.timeScale().options().barSpacing) + 1;
      for (const line of traces()) {
        const d = distance(pointer, bar, span, line.at);
        if (d > HIT || (best && d >= best.d)) continue;
        let i = bar; // đúng nến dưới con trỏ; con trỏ vừa quá đầu mút thì lấy nến cuối của đường
        for (let k = 1; line.at(i) === null; k++) i = line.at(bar - k) !== null ? bar - k : bar + k;
        best = { line, d, i };
      }
    }
    lineTip.hidden = lineDot.hidden = !best;
    if (!best) return;
    const { line, i } = best, v = line.at(i), x = X(i), y = Y(v), after = i - state.cut;
    lineTip.replaceChildren(
      el("div", { class: "t" }, el("span", { class: "key", style: `--c:${line.color}` }), line.name, el("b", {}, money(v))),
      el("div", { class: "muted" }, [dmy(S.days[i]), after > 0 ? `${after} ${unit()} sau mốc dự báo` : "", line.when && after !== 0 ? line.when : ""].filter(Boolean).join(" · ")),
      ...line.notes(i).map((text) => el("div", {}, text)));
    Object.assign(lineDot.style, { left: x + "px", top: y + "px", background: line.color });
    const place = (at, size, room) => Math.max(0, at + 14 + size > room ? at - 14 - size : at + 14) + "px";
    lineTip.style.left = place(pointer.x, lineTip.offsetWidth, $("chart").clientWidth);
    lineTip.style.top = place(pointer.y, lineTip.offsetHeight, $("chart").clientHeight);
  }
  chart.subscribeCrosshairMove((p) => { pointer = p.point || null; showTip(); });

  /* Ô đọc số ở góc biểu đồ: ngày dưới con trỏ, dự phóng và giá trị thật của từng đường. */
  function readout(i) {
    const { cut } = state;
    const box = $("read");
    if (i === undefined || i < 0 || i >= S.days.length) i = Math.min(cut + (state.trial ? state.trial.open || TRY : H), S.days.length - 1);
    const head = el("div", { class: "d" }, el("b", {}, dmy(S.days[i])));
    if (i > cut) head.append(` · ${i - cut} ${unit()} sau mốc dự báo`);
    const kids = [head];
    for (const key of ROWS) {
      if (!shown(key)) continue;
      const j = i - (SHIFT[key] || 0);
      const h = j - cut;
      const guess = h >= 1 && h <= AHEAD(key) ? forecast(cut, key, h) : null;
      const f = guess === null ? "" : money(guess);
      const a = j >= 0 && j <= seen() && actual(key, j) !== null ? money(actual(key, j)) : "chưa có";
      if (!f && a === "chưa có") continue;
      kids.push(el("div", { class: "r" }, keyMark(key), NAME[key], el("span", {}, "thật ", el("b", {}, a)), f ? el("span", {}, "dự phóng ", el("b", {}, f)) : ""));
    }
    box.replaceChildren(...kids);
  }
  chart.subscribeCrosshairMove((p) => S && readout(p.logical === undefined || p.point === undefined ? undefined : Math.round(p.logical)));

  /* ---------- Bảng tại mốc đang xem ---------- */
  function tag(err) {
    const [icon, text, color] = err <= 0.5 ? ["✓", "trúng", "--good"] : err <= 1 ? ["≈", "gần", "--warn"] : ["✕", "lệch", "--bad"];
    return el("span", { class: "tag" }, el("i", { style: `color:var(${color})` }, icon), text);
  }

  function drawNow() {
    const { cut } = state;
    const c = S.c[cut], atr = S.atr[cut];
    const known = seen() - cut; // số nến đã có kết quả
    $("now-title").textContent = `Khung ${M.frames[state.tf].name}, đứng ở ${dmy(S.days[cut])}: ${state.sym} giá ${money(c)}`;
    const say = $("verdict");
    if (known === 0) {
      say.textContent = `Đây là dự phóng cho 26 ${unit()} tới (${M.frames[state.tf].long}), ${state.trial ? "kết quả đang được che" : "chưa có kết quả để so"}.`;
    } else {
      const h = Math.min(H, known);
      const f = forecast(cut, "price", h), a = S.c[cut + h];
      const when = h === known && !state.trial ? `tới nến mới nhất (${dmy(S.days[cut + h])}, ${h} ${unit()})` : `${h} ${unit()} sau`;
      say.textContent = `${when[0].toUpperCase() + when.slice(1)}: giá thật ${money(a)} (${signed((a / c - 1) * 100, 1)}%), công thức dự phóng ${money(f)} (${signed((f / c - 1) * 100, 1)}%).`;
    }
    const hs = state.trial ? [3, 5, TRY] : [5, 10, 26];
    const top = el("tr", {}, el("th", { rowspan: 2 }, "Đường"), el("th", { rowspan: 2 }, "Cách tính"), el("th", { rowspan: 2 }, "Lúc đó"));
    const sub = el("tr");
    for (const h of hs) {
      top.append(el("th", { class: "g gs", colspan: 3 }, `Sau ${h} ${unit()}`));
      sub.append(el("th", { class: "gs" }, "Dự phóng"), el("th", {}, "Thật"), el("th", {}, "Kết quả"));
    }
    const body = el("tbody");
    const picks = S.pick[cut - S.first];
    for (const key of ROWS) {
      const at = FC.indexOf(key);
      if (forecast(cut, key, H) === null) {
        body.append(el("tr", {}, el("td", {}, keyMark(key), NAME[key]), el("td", { class: "muted", colspan: 2 + 3 * hs.length }, "Chưa đủ nến để tính đường này")));
        continue;
      }
      const how = key === "price" ? "Về cân bằng Kijun" : key === "spanA" ? "(Tenkan + Kijun) ÷ 2" : METHOD[picks[at]];
      const tr = el("tr", {}, el("td", {}, keyMark(key), NAME[key]), el("td", { class: "muted" }, how), el("td", {}, money(actual(key, cut))));
      for (const h of hs) {
        if (h > AHEAD(key)) { tr.append(el("td", { class: "gs muted", colspan: 3 }, `mây chỉ dự phóng ${M.cloud} ${unit()}`)); continue; }
        const f = forecast(cut, key, h);
        tr.append(el("td", { class: "gs" }, money(f)));
        if (h <= known) {
          const a = actual(key, cut + h);
          tr.append(el("td", {}, money(a)), el("td", { title: `Lệch ${signed(((f - a) / c) * 100, 1)}% giá` }, tag(Math.abs(f - a) / atr)));
        } else tr.append(el("td", { class: "muted" }, "chưa có"), el("td"));
      }
      body.append(tr);
    }
    $("now").replaceChildren(el("thead", {}, top, sub), body);
    $("now-note").textContent = `Trúng: lệch không quá 0,5 ATR. Gần: không quá 1 ATR. ATR là mức dao động trung bình của một nến, lúc đó bằng ${money(atr)} (${num((atr / c) * 100, 1)}% giá).`;
  }

  /* ---------- Vùng cân bằng: Kijun và mây mỏng của các khung, nhìn từ mốc dự báo ---------- */
  function drawBalance() {
    const { cut } = state;
    const c = S.c[cut], k = S.line.kijun[cut], atr = S.atr[cut];
    const far = (v) => `${signed((v / c - 1) * 100, 1)}%`;
    $("balance-title").textContent = `${state.sym}: vùng cân bằng và mây mỏng các khung, đứng ở ${dmy(S.days[cut])}`;
    $("balance-say").textContent = `Kijun ${money(k)} (${far(k)} so với giá). Đường giá dự phóng đi nửa quãng về đó trong ${M.pull[1]} ${unit()}, tới ${money(forecast(cut, "price", H))}.`;
    const rows = zonesAt(cut), some = rows.filter((z) => z.k);
    const mid = (z) => (z.low + z.high) / 2, names = (list) => list.map((z) => M.frames[z.tf].name).join(", ");
    const same = some.filter((z) => Math.abs(mid(z) - k) <= atr);
    const up = some.filter((z) => mid(z) > c), down = some.filter((z) => mid(z) <= c);
    $("balance-thin").textContent = [
      same.length ? `Mây mỏng trùng Kijun: ${names(same)}.` : "Không khung nào có mây mỏng trùng Kijun.",
      up.length ? `Trên giá: ${names(up)}.` : "", down.length ? `Dưới giá: ${names(down)}.` : "",
    ].filter(Boolean).join(" ");
    const head = el("tr");
    for (const t of ["Khung", "Mây phía trước", "Vùng giá", "Cách giá", "Tới chỗ đó sau", "Trùng Kijun"]) head.append(el("th", {}, t));
    const body = el("tbody");
    for (const tf of ZONE_TF) {
      const z = rows.find((r) => r.tf === tf), tr = el("tr", {}, el("td", {}, M.frames[tf].name));
      if (!z || !z.k) tr.append(el("td", { class: "muted", colspan: 5 }, z ? "không có chỗ mỏng" : "lúc đó chưa đủ nến"));
      else tr.append(
        el("td", {}, z.twist ? "Khe, đổi màu" : "Mỏng"), el("td", {}, `${money(z.low)} – ${money(z.high)}`),
        el("td", { class: mid(z) > c ? "up" : "down" }, far(mid(z))), el("td", {}, `${z.k} ${M.frames[tf].unit}`),
        el("td", {}, same.includes(z) ? "✓" : ""));
      body.append(tr);
    }
    $("balance-table").replaceChildren(el("thead", {}, head), body);
  }

  /* ---------- Độ tin cậy ---------- */
  const REL = ["tenkan", "kijun", "spanB", "dg65", "dg129", "price"];
  const stats = () => {
    const all = state.scope === "all" ? M.all[state.tf] : S.stats;
    return Object.fromEntries(ROWS.map((key) => [key, all[key].slice(0, AHEAD(key))]));
  };
  const hitOf = (cell) => cell[state.tol === 1 ? 3 : 2];
  const TARGET = 75;
  const thin = (cell) => cell[6] < 5; // ít hơn 5 giai đoạn 26 nến (hoặc h nến) tách rời theo thời gian

  /* Số nến liên tiếp, tính từ nến đầu, giữ được TARGET%. */
  function reach(cells, hit) {
    const n = cells.findIndex((cell) => !cell || hit(cell) < TARGET);
    return n < 0 ? cells.length : n;
  }

  /* Như reach, thành chữ; kèm dấu * khi nến cuối của đoạn đó có quá ít mẫu. */
  function reachText(cells, hit, word) {
    const n = reach(cells, hit);
    if (!cells[0]) return "—";
    return n ? `${n} ${word}${thin(cells[n - 1]) ? " *" : ""}` : "không đạt";
  }

  function drawRel() {
    const st = stats();
    const tolText = state.tol === 1 ? "1 ATR" : "0,5 ATR";
    $("rel-title").textContent = `Khung ${M.frames[state.tf].name}: dự phóng đáng tin tới bao nhiêu ${unit()}?`;
    $("rel-sub").textContent = `Tỉ lệ dự phóng lệch không quá ${tolText}, đo trên ${num(st.price[0][0])} mốc quá khứ (${state.scope === "all" ? Object.keys(F).join(", ") : state.sym}).`;
    const svg = $("rel").querySelector("svg");
    const W = svg.clientWidth || 900, HH = 300, L = 44, R = 16, T = 12, B = 34;
    svg.setAttribute("viewBox", `0 0 ${W} ${HH}`);
    const px = (h) => L + ((h - 1) / (H - 1)) * (W - L - R);
    const py = (v) => T + (1 - v / 100) * (HH - T - B);
    const NS = "http://www.w3.org/2000/svg";
    const s = (tagName, attrs, text) => {
      const n = document.createElementNS(NS, tagName);
      for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
      if (text) n.textContent = text;
      return n;
    };
    const kids = [];
    for (const v of [0, 25, 50, 75, 100]) {
      if (v !== TARGET) kids.push(s("line", { x1: L, x2: W - R, y1: py(v), y2: py(v), stroke: css("--grid") }));
      kids.push(s("text", { x: L - 8, y: py(v) + 4, "text-anchor": "end", fill: css("--muted"), "font-size": 12 }, v + "%"));
    }
    kids.push(s("line", { x1: L, x2: W - R, y1: py(TARGET), y2: py(TARGET), stroke: css("--muted"), "stroke-width": 1.5, "stroke-dasharray": "6 4" }));
    for (const h of [1, 5, 10, 15, 20, 26]) kids.push(s("text", { x: px(h), y: HH - 12, "text-anchor": "middle", fill: css("--muted"), "font-size": 12 }, h === 1 ? "1 " + unit() : h));
    for (const key of REL) {
      kids.push(s("path", {
        d: st[key].map((cell, k) => (cell ? `${k ? "L" : "M"}${px(k + 1).toFixed(1)},${py(hitOf(cell)).toFixed(1)}` : "")).join(""),
        fill: "none", stroke: COLOR[key], "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round",
        ...(key === "price" ? { "stroke-dasharray": "2 5" } : {}),
      }));
    }
    const hair = s("line", { y1: T, y2: HH - B, stroke: css("--muted"), visibility: "hidden" });
    kids.push(hair);
    svg.replaceChildren(...kids);

    const tip = $("tip");
    svg.onpointermove = (e) => {
      const box = svg.getBoundingClientRect();
      const h = Math.max(1, Math.min(H, Math.round(1 + ((e.clientX - box.left - L) / (W - L - R)) * (H - 1))));
      hair.setAttribute("x1", px(h)); hair.setAttribute("x2", px(h)); hair.setAttribute("visibility", "visible");
      const rows = REL.filter((key) => st[key][h - 1]).map((key) => ({ key, v: hitOf(st[key][h - 1]) })).sort((a, b) => b.v - a.v);
      tip.replaceChildren(el("span", { class: "muted" }, `Sau ${h} ${unit()}`), ...rows.map((r) => el("div", {}, keyMark(r.key, r.key === "price"), el("b", {}, num(r.v) + "%"), NAME[r.key])));
      tip.hidden = false;
      const left = px(h) + 14;
      tip.style.left = (left + 190 > W ? px(h) - 190 : left) + "px";
      tip.style.top = "16px";
    };
    svg.onpointerleave = () => { tip.hidden = true; hair.setAttribute("visibility", "hidden"); };
    $("rel-legend").replaceChildren(...REL.map((key) => el("span", {}, keyMark(key, key === "price"), NAME[key])),
      el("span", {}, el("span", { class: "key dash", style: "--c:var(--muted);border-top-width:2px" }), `Mục tiêu ${TARGET}%`));

    const hs = [5, 10, 26];
    const top = el("tr", {}, el("th", { rowspan: 2 }, "Đường"), el("th", { rowspan: 2, title: "Số nến liên tiếp giữ được tỉ lệ trúng từ 75% trở lên" }, "Đạt 75% tới"));
    const sub = el("tr");
    for (const g of [`Lệch ≤ ${tolText}`, "Đúng hướng", "Sai số trung bình (ATR)", "Sai số nếu đoán “giữ nguyên” (ATR)"]) {
      top.append(el("th", { class: "g gs", colspan: 3 }, g));
      hs.forEach((h, k) => sub.append(el("th", { class: k ? "" : "gs" }, `${h} ${unit()}`)));
    }
    const body = el("tbody");
    for (const key of ROWS) {
      const cells = st[key];
      const tr = el("tr", {}, el("td", {}, keyMark(key), NAME[key]), el("td", {}, reachText(cells, hitOf, unit())));
      const put = (fn) => hs.forEach((h, k) => {
        const cell = cells[h - 1], few = cell && thin(cell);
        tr.append(el("td", { class: (k ? "" : "gs") + (few || !cell ? " muted" : "") }, cell ? fn(cell) + (few ? " *" : "") : "—"));
      });
      put((x) => num(hitOf(x)) + "%");
      put((x) => (x[4] === null ? "—" : num(x[4]) + "%"));
      put((x) => num(x[1], 2));
      put((x) => num(x[5], 2));
      body.append(tr);
    }
    $("stats").replaceChildren(el("thead", {}, top, sub), body);
  }

  /* ---------- Xếp hạng mã mạnh (chỉ có khi chạy --manh) ---------- */
  const QUAD = { leading: "Dẫn dắt", weakening: "Suy yếu", lagging: "Tụt hậu", improving: "Cải thiện" };
  const RATING = (v) => (v >= 0.5 ? "Mua mạnh" : "Mua"); // cùng ngưỡng với trang chi tiết mã; dưới 0,1 đã bị loại
  const MARK = (v) => (v <= 1.5 ? "Mua mạnh" : v <= 2.5 ? "Mua" : v <= 3.5 ? "Giữ" : v <= 4.5 ? "Bán" : "Bán mạnh");

  const place = (now) => (now.c > Math.max(...now.cloud) ? "Trên mây" : now.c < Math.min(...now.cloud) ? "Dưới mây" : "Trong mây");

  function drawRank() {
    const head = el("tr");
    for (const t of ["Mã", "Giá", "So VNINDEX 3 tháng", "6 tháng", "Góc RRG", "Điểm kỹ thuật", "Chuyên gia", "Tỷ đồng/phiên", "Giá so với mây", "Dao găm 65 sau 26 phiên", "Dao găm 129 sau 26 phiên"]) head.append(el("th", {}, t));
    const pct = (v) => el("td", { class: v >= 0 ? "up" : "down" }, signed(v, 1) + "%");
    const body = el("tbody");
    for (const [name, r] of Object.entries(M.rank.rows)) {
      const now = M.now.D[name];
      const dagger = (key) => {
        const [a, f] = now.dagger[key];
        return el("td", {}, price(f, now.scale), el("span", { class: "muted" }, ` (${signed((f / a - 1) * 100, 1)}%)`));
      };
      body.append(el("tr", {},
        el("td", {}, el("button", { type: "button", "data-v": name, title: r.name || name }, name)), el("td", {}, price(now.c, now.scale)),
        pct(r.rs[0]), pct(r.rs[1]), el("td", {}, QUAD[r.quad] || "—"), el("td", {}, `${RATING(r.rating)} (${num(r.rating, 2)})`),
        r.mark === null ? el("td", { class: "muted" }, "chưa có") : el("td", {}, `${MARK(r.mark)} (${r.experts})`),
        el("td", {}, num(r.value)), el("td", {}, place(now)), dagger("dg65"), dagger("dg129")));
    }
    $("rank").replaceChildren(el("thead", {}, head), body);
    $("rank-sub").textContent = `Trong ${M.rank.liquid} mã HOSE và HNX giao dịch từ ${M.rank.minValue} tỷ đồng/phiên, ${M.rank.rated} mã được TradingView chấm từ Mua trở lên, và ${names.length} mã trong số đó còn mạnh hơn VNINDEX ở cả 3 lẫn 6 tháng. Xếp từ mạnh nhất.`;
    $("rank-card").hidden = $("bias").hidden = false;
    $("rank").addEventListener("click", (e) => {
      const sym = e.target.dataset.v;
      if (sym) F[sym] ? setSym(sym) : setFrame(START_TF).then(() => setSym(sym)); // mã mới niêm yết không có khung tháng
    });
  }

  /* ---------- Bảng đa khung của mã đang xem ---------- */
  function drawFrames() {
    $("frames-title").textContent = `${state.sym} ở mọi khung`;
    const head = el("tr");
    for (const t of ["Khung", "26 nến tới là", "Nến mới nhất", "Giá", "Giá so với mây", "Dao găm 65 → sau 26 nến", "Đáng tin tới", "Dao găm 129 → sau 26 nến", "Đáng tin tới"]) head.append(el("th", {}, t));
    const body = el("tbody");
    for (const [tf, f] of Object.entries(M.frames)) {
      const now = M.now[tf][state.sym];
      const tr = el("tr", {}, el("td", {}, el("button", { type: "button", "data-v": tf, "aria-pressed": String(tf === state.tf), ...(now ? {} : { disabled: "" }) }, f.name)), el("td", { class: "muted" }, f.long));
      if (now) {
        tr.append(el("td", {}, dmy(now.at, tf)), el("td", {}, price(now.c, now.scale)), el("td", {}, place(now)));
        for (const key of ["dg65", "dg129"]) {
          const d = now.dagger[key];
          if (!d) { tr.append(el("td", { class: "muted", colspan: 2 }, "chưa đủ nến")); continue; }
          tr.append(
            el("td", {}, `${price(d[0], now.scale)} → ${price(d[1], now.scale)} `, el("span", { class: "muted" }, d[0] <= now.c ? "hỗ trợ" : "kháng cự")),
            el("td", {}, reachText(M.all[tf][key], (cell) => cell[3], "nến")));
        }
      } else tr.append(el("td", { class: "muted", colspan: 7 }, "chưa đủ nến"));
      body.append(tr);
    }
    $("frames-table").replaceChildren(el("thead", {}, head), body);
  }

  /* ---------- Khe mây và xu hướng ở mọi khung ---------- */
  const WAY = { 1: "Tăng", 0: "Lẫn lộn", "-1": "Giảm" };
  const BROKE = { 1: "Giá trên cả hai đường", 0: "Giá giữa hai đường", "-1": "Giá dưới cả hai đường" };
  const share = (a, b) => num((100 * a) / b) + "%";

  function drawGaps() {
    const rows = Object.entries(M.frames).map(([tf, f]) => ({ tf, f, now: M.now[tf][state.sym] }));
    const list = (d) => rows.filter((r) => r.now && r.now.gap && r.now.gap.dir === d).map((r) => r.f.name);
    const up = list(1), down = list(-1);
    $("gap-title").textContent = `${state.sym}: khe mây, xu hướng và trendline ở mọi khung`;
    const part = (names, text) => (names.length ? `${names.length} khung ${text} (${names.join(", ")})` : `không khung nào ${text}`);
    $("gap-say").textContent = !up.length && !down.length ? "Lúc này không khung nào thỏa điều kiện khe mây."
      : `Khe mây: ${part(up, "hướng lên")}, ${part(down, "hướng xuống")}. ` + (up.length === down.length ? "Hai bên ngang nhau nên không có hướng chung." : `Đa số khung nghiêng ${up.length > down.length ? "LÊN" : "XUỐNG"}.`);
    const agree = Math.max(up.length, down.length), v = M.votes[Math.min(3, agree)], n = v ? v[0] + v[1] : 0;
    $("gap-trend").textContent = up.length !== down.length && n
      ? `Kiểm trên quá khứ của các mã trong trang: khi có từ ${Math.min(3, agree)} khung cùng hướng, đi theo hướng đó đúng ${share(v[2], n)} sau 26 phiên (${num(n)} mốc, nhiều nhất tương đương ${num(Math.max(1, Math.round(n / H)))} lần độc lập); đoán bừa cùng số lần lên/xuống đúng ${share(v[0] * v[3] / v[4] + v[1] * (1 - v[3] / v[4]), n)}.`
      : "";
    const top = el("tr", {}, el("th", { rowspan: 2 }, "Khung"), el("th", { class: "g gs", colspan: 4 }, "Nến mới nhất"), el("th", { class: "g gs", colspan: 5 }, "Quy tắc khe mây trên quá khứ, trong 26 nến sau"));
    const sub = el("tr");
    ["Khe mây phía trước", "Cách giá", "Xu hướng đỉnh/đáy", "Trendline", "Số lần có khe", "Chạm khe", "Chạm mức đối xứng", "Đúng hướng", "Đoán bừa"].forEach((t, k) => sub.append(el("th", { class: k === 0 || k === 4 ? "gs" : "" }, t)));
    const body = el("tbody");
    for (const { tf, f, now } of rows) {
      const tr = el("tr", {}, el("td", {}, f.name));
      if (!now) tr.append(el("td", { class: "muted gs", colspan: 4 }, "chưa đủ nến"));
      else {
        const g = now.gap;
        if (g) tr.append(el("td", { class: "gs" }, `${g.dir > 0 ? "▲" : "▼"} ${price(g.level, now.scale)}, sau ${g.k} ${f.unit}`), el("td", { class: g.dir > 0 ? "up" : "down" }, signed((g.level / now.c - 1) * 100, 1) + "%"));
        else tr.append(el("td", { class: "muted gs" }, "không có"), el("td", { class: "muted" }, "—"));
        tr.append(...(now.trend ? [el("td", {}, WAY[now.trend[0]]), el("td", {}, BROKE[now.trend[1]])] : [el("td", { class: "muted", colspan: 2 }, "chưa đủ đỉnh, đáy")]));
      }
      const [u, d, hit, mirror, right, ups, all, most] = M.gap[tf], times = u + d, few = most / H < 5;
      const put = (text, first) => tr.append(el("td", { class: (first ? "gs" : "") + (few ? " muted" : "") }, text + (few ? " *" : "")));
      if (times) {
        put(num(times), true); put(share(hit, times)); put(share(mirror, times)); put(share(right, times)); put(share(u * ups / all + d * (1 - ups / all), times));
      } else tr.append(el("td", { class: "muted gs", colspan: 5 }, "chưa có"));
      body.append(tr);
    }
    $("gap-table").replaceChildren(el("thead", {}, top, sub), body);
  }

  /* ---------- Điều khiển ---------- */
  function press(box, test) {
    box.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(test(b.dataset.v))));
  }

  const home = () => ({ from: state.cut - 75, to: state.cut + 72 });

  /* ---------- Thử đoán: che phần sau mốc, mở dần từng nến ---------- */
  const newTrial = () => ({ open: 0, guess: 0, peeked: false }); // guess: 1 tăng, -1 giảm, 0 chưa chọn

  function setOpen(open) {
    const t = state.trial;
    t.open = Math.max(0, Math.min(TRY, open));
    t.peeked = t.peeked || t.open > 0; // đã thấy kết quả thì không cho chọn lại
    drawChart();
    drawNow();
    readout();
    drawTrial();
  }

  function drawTrial() {
    const { trial, cut } = state;
    document.querySelector("main").classList.toggle("trial", Boolean(trial));
    $("trial").hidden = !trial;
    $("try").setAttribute("aria-pressed", String(Boolean(trial)));
    $("play").disabled = $("today").disabled = Boolean(trial); // hai nút này đi tới chỗ đang che
    if (!trial) return;
    const { open, guess } = trial;
    const c = S.c[cut], aim = forecast(cut, "price", TRY);
    const WORD = { 1: "tăng", 0: "đứng yên", "-1": "giảm" };
    const way = (v) => Math.sign(v - c);
    const worth = (v) => `${money(v)} (${signed((v / c - 1) * 100, 1)}%)`;

    $("guess-ask").textContent = `${state.sym} đang ${money(c)}. Sau ${TRY} ${unit()} giá sẽ:`;
    $("guess").querySelectorAll("button").forEach((b) => { b.disabled = trial.peeked && Number(b.dataset.v) !== guess; });
    press($("guess"), (v) => Number(v) === guess);
    $("open").value = open;
    $("open-prev").disabled = open === 0;
    $("open-next").disabled = open === TRY;
    $("open-day").textContent = `${open}/${TRY} ${unit()}` + (open ? ` · ${dmy(S.days[cut + open])}` : "");
    $("open").setAttribute("aria-valuetext", $("open-day").textContent);

    const parts = [];
    if (open === 0) {
      parts.push(`Công thức đoán ${WORD[way(aim)]}, tới ${worth(aim)}.`);
      if (!trial.peeked) parts.push(guess ? `Bạn đoán ${WORD[guess]}. Kéo thanh để mở từng ${unit()}.` : `Chọn Tăng hoặc Giảm trước, rồi kéo thanh để mở từng ${unit()}.`);
    } else {
      const a = S.c[cut + open], f = forecast(cut, "price", open), off = `lệch ${num(Math.abs(f - a) / S.atr[cut], 1)} ATR`;
      if (open < TRY) parts.push(`Sau ${open} ${unit()}: giá thật ${worth(a)}, công thức dự phóng ${worth(f)}, ${off}.`);
      else {
        const judge = (g) => (way(a) === 0 ? "hòa" : g === way(a) ? "ĐÚNG" : "SAI");
        parts.push(`Kết quả sau ${TRY} ${unit()}: giá ${WORD[way(a)]}, ${worth(a)}.`);
        if (guess) parts.push(`Bạn đoán ${WORD[guess]}: ${judge(guess)}.`);
        parts.push(`Công thức đoán ${WORD[way(f)]}, tới ${worth(f)}: ${judge(way(f))}, ${off}.`);
      }
    }
    $("trial-say").textContent = parts.join(" ");
    const cell = M.all[state.tf].price[TRY - 1];
    $("trial-note").textContent = `Kéo “Mốc dự báo” ở trên để thử lượt khác.` + (cell && cell[4] !== null
      ? ` Trên ${num(cell[0])} mốc quá khứ của khung này, công thức đoán đúng hướng giá sau ${TRY} ${unit()} ${num(cell[4])}% số lần (tung đồng xu là 50%), nên một lượt đúng hay sai chưa nói lên điều gì.` : "");
  }

  function setCut(cut, keepView) {
    const before = state.cut;
    if (state.trial) state.trial = newTrial(); // đổi mốc, đổi mã, đổi khung: bắt đầu lượt mới
    const end = last() - (state.trial ? TRY : 0);
    $("cut").max = end;
    state.cut = Math.max(S.first, Math.min(end, cut));
    const range = keepView ? chart.timeScale().getVisibleLogicalRange() : null;
    $("cut").value = state.cut;
    $("cut-day").textContent = dmy(S.days[state.cut]);
    $("cut").setAttribute("aria-valuetext", dmy(S.days[state.cut]));
    drawChart();
    const move = state.cut - before;
    chart.timeScale().setVisibleLogicalRange(range ? { from: range.from + move, to: range.to + move } : home());
    drawNow();
    drawBalance();
    readout();
    drawTrial();
  }

  /* back: số nến lùi từ nến cuối; giữ nguyên khi đổi mã hoặc đổi khung. */
  function setSym(sym, back = last() - state.cut) {
    stop();
    state.sym = sym;
    S = F[sym];
    $("cut").min = S.first;
    $("try").disabled = last() - TRY < S.first; // chạy với --phien quá nhỏ thì không đủ nến để che
    if ($("try").disabled) state.trial = null;
    press($("syms"), (v) => v === sym);
    press($("rank"), (v) => v === sym);
    $("sub").textContent = `Giá điều chỉnh, VNDirect. Khung ${M.frames[state.tf].name}: chạy lại ${num(S.fc.length)} nến, từ ${dmy(S.days[S.first])} tới ${dmy(S.days[last()])}.`;
    const lack = ROWS.filter((k) => forecast(last(), k, H) === null).map((k) => NAME[k]);
    $("tf-note").textContent = `${state.sym} khung ${M.frames[state.tf].name} có ${num(S.bars)} nến, từ ${dmy(S.from)}; 26 nến tới là ${M.frames[state.tf].long}. Chỉ tính trên nến đã đóng.` + (lack.length ? ` Chưa đủ nến cho: ${lack.join(", ")}.` : "");
    $("eff").textContent = `${num(S.fc.length)} mốc mỗi mã chỉ tương đương khoảng ${Math.round(S.fc.length / H)}`;
    $("scope").querySelector('[data-v="one"]').textContent = `Chỉ ${sym}`;
    $("tfs").querySelectorAll("button").forEach((b) => { b.disabled = !M.now[b.dataset.v][sym]; });
    $("syms").querySelectorAll("button").forEach((b) => { b.disabled = !F[b.dataset.v]; });
    drawFrames();
    drawGaps();
    setCut(last() - back, false);
    drawRel();
  }

  async function setFrame(tf) {
    const data = await openFrame(tf);
    for (const series of [candles, ...Object.values(real), ...Object.values(dash), ...Object.values(tail)]) series.setData([]); // hai khung có kiểu mốc thời gian khác nhau
    const back = S ? last() - state.cut : H;
    state.tf = tf;
    F = data;
    S = null;
    $("back26").textContent = `26 ${unit()} trước`;
    $("try").textContent = `Thử đoán ${TRY} ${unit()}`;
    press($("tfs"), (v) => v === tf);
    chart.applyOptions({ timeScale: { timeVisible: typeof Object.values(F)[0].days[0] === "number", secondsVisible: false } });
    setSym(F[state.sym] ? state.sym : Object.keys(F)[0], back);
  }

  names.forEach((n) => $("syms").append(el("button", { type: "button", "data-v": n }, n)));
  $("syms").addEventListener("click", (e) => e.target.dataset.v && setSym(e.target.dataset.v));
  for (const [tf, f] of Object.entries(M.frames)) $("tfs").append(el("button", { type: "button", "data-v": tf }, f.name));
  for (const id of ["tfs", "frames-table"]) $(id).addEventListener("click", (e) => e.target.dataset.v && setFrame(e.target.dataset.v));

  for (const c of CHIPS) $("chips").append(el("button", { type: "button", class: "chip", "data-v": c.id, "aria-pressed": "true" }, keyMark(c.keys[c.keys.length - 1]), c.label));
  $("chips").append(el("button", { type: "button", class: "chip", "data-v": "old", "aria-pressed": "false", title: "Vẽ thêm các dự phóng đã tính ở những mốc khác, cách nhau 26 nến" }, "Chồng các dự phóng cũ"));
  $("chips").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const v = b.dataset.v;
    if (v === "old") state.old = !state.old;
    else if (state.on.has(v)) state.on.delete(v);
    else state.on.add(v);
    b.setAttribute("aria-pressed", String(v === "old" ? state.old : state.on.has(v)));
    drawChart();
    readout();
  });

  $("scope").append(el("button", { type: "button", "data-v": "all" }, "Tất cả mã"), el("button", { type: "button", "data-v": "one" }, ""));
  $("tol").append(el("button", { type: "button", "data-v": "1" }, "Lệch ≤ 1 ATR"), el("button", { type: "button", "data-v": "0.5" }, "Lệch ≤ 0,5 ATR"));
  const syncRel = () => { if (!S) return; press($("scope"), (v) => v === state.scope); press($("tol"), (v) => Number(v) === state.tol); drawRel(); };
  $("scope").addEventListener("click", (e) => { if (e.target.dataset.v) { state.scope = e.target.dataset.v; syncRel(); } });
  $("tol").addEventListener("click", (e) => { if (e.target.dataset.v) { state.tol = Number(e.target.dataset.v); syncRel(); } });

  let timer = 0;
  function stop() {
    clearInterval(timer);
    timer = 0;
    $("play").textContent = "Chạy lần lượt";
    $("reveal").textContent = "Mở dần";
  }
  $("play").addEventListener("click", () => {
    if (timer) return stop();
    if (state.cut >= last()) setCut(last() - 6 * H, true);
    $("play").textContent = "Dừng";
    timer = setInterval(() => (state.cut >= last() ? stop() : setCut(state.cut + 1, true)), 180);
  });
  let queued = false;
  $("cut").addEventListener("input", () => {
    stop();
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; setCut(Number($("cut").value), true); });
  });
  const go = (fn, keep) => () => { stop(); setCut(fn(), keep); };
  $("prev").addEventListener("click", go(() => state.cut - 1, true));
  $("next").addEventListener("click", go(() => state.cut + 1, true));
  $("back26").addEventListener("click", go(() => last() - H, false));
  $("today").addEventListener("click", go(() => last(), false));

  $("open").max = TRY;
  $("try").addEventListener("click", () => {
    stop();
    state.trial = state.trial ? null : newTrial();
    setCut(state.trial ? last() - TRY : state.cut, false);
  });
  $("guess").addEventListener("click", (e) => {
    if (!e.target.dataset.v) return;
    state.trial.guess = Number(e.target.dataset.v);
    drawTrial();
  });
  $("open").addEventListener("input", () => { stop(); setOpen(Number($("open").value)); });
  $("open-prev").addEventListener("click", () => { stop(); setOpen(state.trial.open - 1); });
  $("open-next").addEventListener("click", () => { stop(); setOpen(state.trial.open + 1); });
  $("reveal").addEventListener("click", () => {
    if (timer) return stop();
    if (state.trial.open >= TRY) setOpen(0);
    $("reveal").textContent = "Dừng";
    timer = setInterval(() => {
      setOpen(state.trial.open + 1);
      if (state.trial.open >= TRY) stop();
    }, 600);
  });
  new ResizeObserver(() => S && drawRel()).observe($("rel"));
  // Thư viện giữ mép phải khi đổi bề rộng, nên thu hẹp cửa sổ là ngày dự báo trôi khỏi khung.
  let chartWidth = $("chart").clientWidth;
  new ResizeObserver(() => {
    if ($("chart").clientWidth === chartWidth) return;
    chartWidth = $("chart").clientWidth;
    requestAnimationFrame(() => chart.timeScale().setVisibleLogicalRange(home()));
  }).observe($("chart"));

  if (M.rank) drawRank();
  openFrame("zones").then((data) => { Z = data; return setFrame(START_TF); }).then(syncRel);
})();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
