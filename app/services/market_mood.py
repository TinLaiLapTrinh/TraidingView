"""Tâm lý thị trường (đồng hồ 0–100, ngắn hạn và trung hạn) và dòng tiền cộng dồn theo nhóm vốn hóa, cho trang chủ.

Người dùng yêu cầu 27/12/2026 theo ảnh mẫu của một trang dữ liệu: 4 đồng hồ VN30, VNINDEX, MidCap, SmallCap và biểu đồ
đường dòng tiền VN30, BLUECHIP, MIDCAP, SMALLCAP (1, 3, 5 năm). Trang đó không công bố công thức (tìm ngày 27/12/2026 không
thấy), nên công thức ở đây là của StockBoard, ghi đủ ở docs/tam-ly-va-dong-tien.md. Số trên đồng hồ không so được với trang đó.

Nhóm (thành viên lấy theo HIỆN TẠI rồi áp cho cả quá khứ, nên lịch sử có phần nhìn trước: mã nay to thì quá khứ vẫn tính
là bluechip):
- VN30: rổ VN30 của VNDirect; lỗi thì 30 mã HOSE vốn hóa lớn nhất, phản hồi ghi rõ (`vn30_fallback`).
- VNINDEX: mọi cổ phiếu HOSE.
- BLUECHIP / MIDCAP / SMALLCAP: vốn hóa từ 10.000 tỷ / 1.000 đến dưới 10.000 tỷ / dưới 1.000 tỷ, cả 3 sàn.

Đồng hồ = trung bình hai thành phần 0–100 tính trên chỉ số chính thức (VNDirect dchart: VN30, VNINDEX, VNMID, VNSML):
PSY (Psychological Line, % phiên tăng) và Ulcer Index (giá rơi khỏi đỉnh sâu và lâu bao nhiêu, đổi ra điểm bằng xếp hạng 250
phiên). Người dùng chọn hai chỉ báo này ngày 27/12/2026 (xem WEIGHTS). Các thành phần cũ (xu hướng, RSI, độ rộng, đỉnh/đáy mới,
dòng tiền, giá trị mua lên, biến động; phần tính trên mã lấy từ kho nến ngày, giá điều chỉnh, đồng) vẫn hiện để tham khảo,
trọng số 0.

Dòng tiền một phiên = giá trị giao dịch × CLV, CLV = ((đóng − thấp) − (cao − đóng)) / (cao − thấp) ∈ [−1, 1] (cách của
Chaikin): đóng cửa sát giá cao nhất là tiền vào, sát giá thấp nhất là tiền ra. Giá trị = giá điều chỉnh × khối lượng (gồm cả
thỏa thuận như nến của kho): phiên xa trong quá khứ thấp hơn thật một chút vì giá đã điều chỉnh cổ tức.

Số liệu từng phiên của mỗi nhóm (FIELDS) tính một lần từ kho (đọc ~6 năm cả sàn, 1–2 phút trên MySQL), giữ ở
instance/market_mood.json; phiên mới nối thêm từ đuôi nến của bộ lọc (FilterData.tails, trong bộ nhớ); mỗi REBUILD_DAYS ngày
tính lại toàn bộ ở luồng nền để cập nhật thành viên nhóm và giá điều chỉnh. Phiên đang chạy (bảng giá VNDirect mới hơn kho)
tính thêm một phiên tạm từ HomeService.session_stocks, chỉ khi kho đã có đúng phiên liền trước.
"""

import json
import logging
import math
import os
import threading
import time
from datetime import datetime, timezone

from flask import current_app
from sqlalchemy import select

from .. import db
from ..models import Candle, Fundamental, Symbol
from . import market_index, store
from .cache import Refresher
from .history import HistoryError
from .home import VN_TZ, live_state

log = logging.getLogger(__name__)

VERSION = 1  # đổi FIELDS, day_row, cách chia nhóm thì tăng: file cũ tự bị tính lại
START = "2019-01-02"  # đủ 1 năm làm nền (MA200, đỉnh 52 tuần, xếp hạng 250 phiên) trước giai đoạn backtest 2020–2026
GROUPS = ("VN30", "VNINDEX", "BLUECHIP", "MIDCAP", "SMALLCAP")
GROUP_NAMES = {"VN30": "VN30", "VNINDEX": "VNINDEX", "BLUECHIP": "BLUECHIP", "MIDCAP": "MIDCAP", "SMALLCAP": "SMALLCAP"}
GROUP_NOTES = {
    "VN30": "30 mã trong rổ VN30",
    "VNINDEX": "mọi cổ phiếu sàn HOSE",
    "BLUECHIP": "vốn hóa từ 10.000 tỷ đồng, cả 3 sàn",
    "MIDCAP": "vốn hóa 1.000 – dưới 10.000 tỷ đồng, cả 3 sàn",
    "SMALLCAP": "vốn hóa dưới 1.000 tỷ đồng, cả 3 sàn",
}
# (nhóm, nhãn trên đồng hồ, mã chỉ số ở VNDirect dchart cho các thành phần giá). VNMID, VNSML là VNMidcap, VNSmallcap của
# HOSE: gần nhất với nhóm vốn hóa vừa, nhỏ (độ rộng và dòng tiền vẫn tính trên nhóm vốn hóa cả 3 sàn, ghi trong tài liệu).
GAUGES = (("VN30", "VN30", "VN30"), ("VNINDEX", "VNINDEX", "VNINDEX"), ("MIDCAP", "MidCap", "VNMID"),
          ("SMALLCAP", "SmallCap", "VNSML"))
FLOWS = ("VN30", "BLUECHIP", "MIDCAP", "SMALLCAP")
BLUECHIP_CAP, MID_CAP = 10_000e9, 1_000e9  # đồng
VN30_SIZE = 30
LIQ_MIN = 300e6  # đồng/phiên, bình quân 20 phiên: mã gần như không ai mua bán nhảy giá ngẫu nhiên, làm nhiễu độ rộng
LIQ_SESSIONS, LIQ_MIN_SESSIONS = 20, 10
MIN_BREADTH = 5  # cần ít nhất ngần này mã đủ dữ liệu thì mới tính % trên MA
BATCH = 150  # mã mỗi câu đọc kho khi tính lại toàn bộ
REBUILD_DAYS = 30
TAIL_GAP = 20  # kho mới hơn file quá ngần này phiên thì tính lại toàn bộ: đuôi nến (420 ngày lịch) không đủ cho đỉnh 52 tuần
TAIL_KEEP = 260  # phiên của đuôi nến dùng cho phiên đang chạy (đủ MA200 và đỉnh 250 phiên)
RANK_WINDOW, RANK_MIN = 250, 120  # xếp hạng trong 250 phiên; chưa đủ 120 phiên thì để trống
MIN_PARTS = 2  # đồng hồ cần đủ cả PSY và Ulcer (hai thành phần có trọng số) mới có điểm
HISTORY_SHOWN = 250  # số phiên của đường điểm trong hộp xem chi tiết
FLAT_DELTA = 2.0  # điểm: thay đổi so với phiên trước nhỏ hơn mức này hiện "="
LIVE_TTL, IDLE_TTL = 30, 600  # giây giữ kết quả: trong giờ giao dịch / ngoài giờ
MAX_KEPT = 40  # số kết quả giữ cùng lúc
RANGES = {"1Y": 365, "3Y": 3 * 365, "5Y": 5 * 365}
SOURCE = ("Giá chỉ số: VNDirect; độ rộng, dòng tiền: kho nến ngày StockBoard (giá điều chỉnh); phiên đang chạy: bảng giá "
          "VNDirect; công thức: StockBoard")

FIELDS = ("n", "adv", "dec", "a20", "e20", "a50", "e50", "a200", "e200", "h20", "l20", "h250", "l250",
          "value", "mf", "upv", "dnv")
F = {name: i for i, name in enumerate(FIELDS)}
NF = len(FIELDS)
MONEY = tuple(F[k] for k in ("value", "mf", "upv", "dnv"))  # trong file và phản hồi: tỷ đồng

# Hai khung của đồng hồ. psy, ulcer: số phiên của PSY và Ulcer Index. Người dùng chọn 27/12/2026: PSY 12 (mặc định của
# indicators/psy.js) / 24; Ulcer 14 / 50. 28/12/2026 người dùng đổi Ulcer ngắn hạn sang 10 phiên (như indicators/ulcer.js) để
# đồng hồ nhạy hơn: phiên 28/12 Ulcer 14 cho điểm 31 / 38 / 42 / 26 (VN30 / VNINDEX / Mid / Small), Ulcer 10 cho 14 / 21 / 21 / 17.
# ma: MA của chỉ số cho "xu hướng"; ma_flags: % mã trên MA; highs: (đỉnh/đáy mới
# N phiên, cộng dồn trong M phiên); flow, volume, calm: số phiên cộng dồn dòng tiền, giá trị mua lên, độ lệch chuẩn lợi suất.
FRAMES = {
    "short": {"name": "Ngắn hạn", "psy": 12, "ulcer": 10, "ma": 20, "rsi": 14, "ma_flags": (20,), "highs": (20, 5), "flow": 10, "volume": 5,
              "calm": 10},
    "mid": {"name": "Trung hạn", "psy": 24, "ulcer": 50, "ma": 100, "rsi": 28, "ma_flags": (50, 200), "highs": (250, 20), "flow": 40,
            "volume": 20, "calm": 20},
}
PARTS = (
    ("psy", "Tâm lý (PSY)", "% số phiên chỉ số tăng trong {psy} phiên gần nhất (Psychological Line)"),
    ("ulcer", "Ulcer Index", "100 − xếp hạng Ulcer Index {ulcer} phiên của chỉ số trong 250 phiên: giá rơi khỏi đỉnh {ulcer} "
                             "phiên càng sâu, càng lâu thì điểm càng thấp"),
    ("trend", "Xu hướng giá", "Chỉ số cách MA{ma} bao nhiêu %, xếp hạng trong 250 phiên (100 = xa trên MA nhất)"),
    ("rsi", "Động lượng (RSI)", "RSI {rsi} phiên của chỉ số, xếp hạng trong 250 phiên"),
    ("breadth", "Độ rộng", "% mã trong nhóm đóng cửa trên {flags}"),
    ("highs", "Đỉnh mới / đáy mới", "Số lần lập đỉnh {hp} phiên trên tổng số lần lập đỉnh và đáy {hp} phiên, cộng {hw} phiên"),
    ("flow", "Dòng tiền", "Dòng tiền {flow} phiên / giá trị giao dịch {flow} phiên (CMF), xếp hạng trong 250 phiên"),
    ("volume", "Giá trị mua lên", "Giá trị của mã tăng giá trên tổng giá trị mã tăng và giảm, {volume} phiên"),
    ("calm", "Biến động thấp", "100 − xếp hạng độ lệch chuẩn lợi suất {calm} phiên của chỉ số (thị trường càng giật càng thấp)"),
)
# Trọng số: người dùng chọn 27/12/2026 chỉ dùng PSY và Ulcer Index (hai chỉ báo của một nhóm phân tích họ tin), sau khi xem
# so sánh ba phương án (docs/tam-ly-va-dong-tien.md mục 5). Các thành phần khác trọng số 0: vẫn hiện để tham khảo.
# Backtest (điểm phiên t so với lợi suất chỉ số của chính đồng hồ t -> t+h, gộp 4 đồng hồ; 2020-01 → 2024-02 trong mẫu,
# 2024-03 → 2026-12 ngoài mẫu), IC Spearman trung bình trong / ngoài mẫu: ngắn hạn 20 phiên +0,101 / −0,153 (Ulcer 10, đo
# 28/12/2026; Ulcer 14 là +0,103 / −0,185); trung hạn 60 phiên +0,259 / −0,016. Bộ 5 thành phần trước đó: +0,114 / −0,013 và +0,256 / +0,113. Bộ này kém hơn ở giai đoạn ngoài
# mẫu: điểm mô tả tâm lý, không dùng để dự báo giá.
WEIGHTS = {frame: {key: 1.0 if key in ("psy", "ulcer") else 0.0 for key, _, _ in PARTS} for frame in FRAMES}
# (ngưỡng sợ hãi, ngưỡng hưng phấn): điểm ≤ ngưỡng đầu là Sợ hãi, ≥ ngưỡng sau là Hưng phấn. 25/75 là ngưỡng quen dùng của
# PSY, người dùng chọn 27/12/2026. Số đo của vùng ở BACKTEST bên dưới.
ZONES = {"short": (25.0, 75.0), "mid": (25.0, 75.0)}
ZONE_NAMES = {"fear": "Sợ hãi", "neutral": "Trung tính", "greed": "Hưng phấn"}
# Tóm tắt backtest cho ô "Cách tính" trên trang (số đo 27/12/2026 với PSY + Ulcer, ngưỡng 25/75; dòng ngắn hạn đo lại
# 28/12/2026 với Ulcer 10; tài liệu mục 5). Đo lại thì
# sửa cả chú thích WEIGHTS, chỗ này và tài liệu.
BACKTEST = (
    "Kiểm tra 2020–2026, mỗi đồng hồ so với chỉ số của chính nó (VN30, VN-Index, VNMidcap, VNSmallcap), gộp 4 đồng hồ; số đầu "
    "là giai đoạn 1/2020–2/2024, số sau là 3/2024–12/2026.",
    "Trung hạn, 60 phiên sau: Sợ hãi +3,8% / +6,6%; Trung tính +3,1% / +1,0%; Hưng phấn +10,6% / +2,1%.",
    "Ngắn hạn, 20 phiên sau: Sợ hãi +1,5% / +4,0%; Trung tính +0,7% / −0,5%; Hưng phấn +3,5% / +2,0%.",
    "Hai giai đoạn khác nhau: trước 2024 thị trường đang mạnh hay mạnh tiếp, từ 2024 Sợ hãi lại hay có nhịp hồi. Các khoảng "
    "gối lên nhau và số lần Sợ hãi ít (6–10% số phiên), nên đây không phải tín hiệu mua bán.",
)


class MoodError(Exception):
    """Chưa có số liệu để vẽ (đang tính lần đầu, kho trống): 503."""


def ts_of(iso):
    return int(datetime.fromisoformat(iso).replace(tzinfo=timezone.utc).timestamp())


def iso_of(t):
    return datetime.fromtimestamp(t, timezone.utc).date().isoformat()


# ---------- Từng mã, từng phiên ----------
def day_row(c, h, l, vals, i):
    """Số liệu phiên i của một mã -> danh sách theo FIELDS (tiền theo đồng). c, h, l: giá đóng, cao, thấp cũ -> mới (đồng);
    vals: giá trị giao dịch từng phiên (đồng).

    Mã thanh khoản kém (bình quân 20 phiên dưới LIQ_MIN, hoặc chưa đủ 10 phiên) không vào độ rộng (n, tăng/giảm, % trên MA,
    đỉnh/đáy mới) nhưng vẫn vào giá trị và dòng tiền (tính theo tiền nên mã nhỏ tự có trọng số nhỏ). Đỉnh/đáy mới N phiên:
    đóng cửa cao hơn / thấp hơn mọi giá đóng cửa của N phiên trước."""
    ci, val = c[i], vals[i]
    row = [0] * NF
    hl = h[i] - l[i]
    clv = ((ci - l[i]) - (h[i] - ci)) / hl if hl > 0 else 0.0
    prev = c[i - 1] if i else None
    up, down = prev is not None and ci > prev, prev is not None and ci < prev
    row[F["value"]] = val
    row[F["mf"]] = val * clv
    row[F["upv"]] = val if up else 0
    row[F["dnv"]] = val if down else 0
    lo = max(0, i - LIQ_SESSIONS + 1)
    if i + 1 < LIQ_MIN_SESSIONS or sum(vals[lo:i + 1]) / (i + 1 - lo) < LIQ_MIN:
        return row
    row[F["n"]], row[F["adv"]], row[F["dec"]] = 1, int(up), int(down)
    for n in (20, 50, 200):
        if i >= n - 1:
            row[F[f"e{n}"]] = 1
            row[F[f"a{n}"]] = int(ci > sum(c[i - n + 1:i + 1]) / n)
    for n in (20, 250):
        if i >= n:
            prior = c[i - n:i]
            row[F[f"h{n}"]] = int(ci > max(prior))
            row[F[f"l{n}"]] = int(ci < min(prior))
    return row


def add_row(cell, row, groups):
    """Cộng số liệu một mã vào ô của các nhóm nó thuộc về (cell: [[NF số] × len(GROUPS)])."""
    for k, x in enumerate(row):
        if x:
            for g in groups:
                cell[g][k] += x


def finish(cell):
    """Tiền từ đồng sang tỷ đồng (3 số lẻ) để file gọn; số đếm giữ nguyên."""
    for part in cell:
        for k in MONEY:
            part[k] = round(part[k] / 1e9, 3)
    return cell


def members_of(rows, vn30):
    """rows: [(mã, sàn, vốn hóa đồng hoặc None)] của cổ phiếu đang giao dịch; vn30: tập mã rổ VN30 -> {mã: (số thứ tự nhóm)}.
    Mã không có vốn hóa chỉ vào VN30/VNINDEX (nếu thuộc)."""
    out = {}
    for sym, exchange, cap in rows:
        groups = []
        if sym in vn30:
            groups.append(GROUPS.index("VN30"))
        if exchange == "HOSE":
            groups.append(GROUPS.index("VNINDEX"))
        if cap and cap > 0:
            tier = "BLUECHIP" if cap >= BLUECHIP_CAP else "MIDCAP" if cap >= MID_CAP else "SMALLCAP"
            groups.append(GROUPS.index(tier))
        if groups:
            out[sym] = tuple(groups)
    return out


def top_hose(rows, n=VN30_SIZE):
    """n mã HOSE vốn hóa lớn nhất: thay rổ VN30 khi VNDirect lỗi."""
    hose = sorted((r for r in rows if r[1] == "HOSE" and r[2]), key=lambda r: -r[2])
    return {r[0] for r in hose[:n]}


def build_days(series, members, since):
    """series: lặp (mã, t, h, l, c, v) cũ -> mới; members: như members_of -> {t: ô [[NF số] × len(GROUPS)]} từ `since`, tiền
    theo tỷ đồng."""
    acc = {}
    for sym, t, h, l, c, v in series:
        groups = members.get(sym)
        if not groups:
            continue
        vals = [ci * vi for ci, vi in zip(c, v)]
        for i, ti in enumerate(t):
            if ti < since or not c[i]:
                continue
            cell = acc.get(ti)
            if cell is None:
                cell = acc[ti] = [[0] * NF for _ in GROUPS]
            add_row(cell, day_row(c, h, l, vals, i), groups)
    return {t: finish(cell) for t, cell in acc.items()}


def by_symbol(rows):
    """Dòng (mã, t, h, l, c, v) đã sắp theo mã -> lặp (mã, t[], h[], l[], c[], v[])."""
    cur, cols = None, None
    for sym, t, h, l, c, v in rows:
        if sym != cur:
            if cur is not None:
                yield (cur, *cols)
            cur, cols = sym, ([], [], [], [], [])
        if c is None or h is None or l is None:
            continue
        cols[0].append(int(t))
        cols[1].append(float(h))
        cols[2].append(float(l))
        cols[3].append(float(c))
        cols[4].append(float(v or 0))
    if cur is not None:
        yield (cur, *cols)


def live_cell(tails, members, stocks):
    """Ô số liệu của phiên đang chạy: đuôi nến của kho (tới phiên liền trước) nối thêm giá phiên này.

    tails: {mã: (t, o, h, l, c, v)} như FilterData.tails; stocks: danh sách như home.stock_rows (giá đồng, match + deal là
    giá trị khớp lệnh và thỏa thuận, đồng). Mã chưa khớp phiên này thì bỏ qua."""
    cell = [[0] * NF for _ in GROUPS]
    for s in stocks:
        groups, cols = members.get(s["symbol"]), tails.get(s["symbol"])
        value = (s.get("match") or 0) + (s.get("deal") or 0)
        if not groups or not cols or not s.get("price") or value <= 0:
            continue
        price = s["price"]
        c = list(cols[4][-TAIL_KEEP:]) + [price]
        h = list(cols[2][-TAIL_KEEP:]) + [max(s.get("high") or price, price)]
        l = list(cols[3][-TAIL_KEEP:]) + [min(s.get("low") or price, price)]
        vals = [ci * vi for ci, vi in zip(cols[4][-TAIL_KEEP:], cols[5][-TAIL_KEEP:])] + [value]
        add_row(cell, day_row(c, h, l, vals, len(c) - 1), groups)
    return finish(cell)


# ---------- Chuỗi điểm ----------
def prefix(xs):
    out = [0.0]
    for x in xs:
        out.append(out[-1] + (x or 0))
    return out


def window(pre, i, n):
    """Tổng n phần tử kết thúc tại i từ dãy cộng dồn `pre`; chưa đủ n phần tử thì None."""
    return pre[i + 1] - pre[i + 1 - n] if i + 1 >= n else None


def sma_series(xs, n):
    pre = prefix(xs)
    return [window(pre, i, n) / n if i + 1 >= n else None for i in range(len(xs))]


def rsi_series(closes, n):
    """RSI kiểu Wilder (docs/cong-thuc-chi-bao-ky-thuat.md): trung bình đầu là trung bình cộng n phiên, sau đó làm mượt."""
    out = [None] * len(closes)
    if len(closes) <= n:
        return out
    gains = [max(closes[i] - closes[i - 1], 0) for i in range(1, len(closes))]
    losses = [max(closes[i - 1] - closes[i], 0) for i in range(1, len(closes))]
    ag, al = sum(gains[:n]) / n, sum(losses[:n]) / n
    for i in range(n, len(closes)):
        if i > n:
            ag = (ag * (n - 1) + gains[i - 1]) / n
            al = (al * (n - 1) + losses[i - 1]) / n
        out[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def std_series(closes, n):
    """Độ lệch chuẩn (mẫu) của lợi suất log n phiên gần nhất."""
    rets = [None] + [math.log(closes[i] / closes[i - 1]) if closes[i - 1] and closes[i] else None
                     for i in range(1, len(closes))]
    out = [None] * len(closes)
    for i in range(n, len(closes)):
        xs = [r for r in rets[i - n + 1:i + 1] if r is not None]
        if len(xs) >= n - 1:
            m = sum(xs) / len(xs)
            out[i] = math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))
    return out


def psy_series(closes, n):
    """PSY (Psychological Line): % số phiên tăng (đóng cửa cao hơn phiên trước) trong n phiên gần nhất, 0–100. Chưa đủ n + 1
    giá đóng cửa thì None. Chỉ đếm số phiên tăng, không quan tâm tăng nhiều hay ít. Cùng công thức với indicators/psy.js."""
    up = [0] + [1 if closes[i] > closes[i - 1] else 0 for i in range(1, len(closes))]
    pre = prefix(up)
    return [100.0 * window(pre, i, n) / n if i >= n else None for i in range(len(closes))]


def ulcer_series(closes, n):
    """Ulcer Index (Peter Martin, 1987): căn bậc hai của trung bình bình phương % giảm so với giá đóng cửa cao nhất n phiên,
    trên n phiên gần nhất (đơn vị %). 0 = luôn ở đỉnh; càng lớn là giá rơi càng sâu, càng lâu. Cần 2n − 1 giá đóng cửa. Cùng
    công thức với indicators/ulcer.js; trên biểu đồ so với ngưỡng cố định 5, ở đồng hồ đổi ra điểm bằng xếp hạng 250 phiên
    (Ulcer của VN cao hơn Mỹ khoảng 1,5 lần, ngưỡng cố định dễ báo căng quá thường)."""
    dd = [None] * len(closes)
    for i in range(n - 1, len(closes)):
        hi = max(closes[i - n + 1:i + 1])
        dd[i] = 100.0 * (closes[i] - hi) / hi if hi else None
    out = [None] * len(closes)
    for i in range(2 * n - 2, len(closes)):
        xs = dd[i - n + 1:i + 1]
        if all(x is not None for x in xs):
            out[i] = math.sqrt(sum(x * x for x in xs) / n)
    return out


def pct_rank(xs, i, size=RANK_WINDOW, minimum=RANK_MIN):
    """Xếp hạng phần trăm của xs[i] trong `size` phần tử gần nhất (gồm chính nó), bằng nhau tính một nửa: 0–100."""
    v = xs[i]
    if v is None:
        return None
    vals = [x for x in xs[max(0, i - size + 1):i + 1] if x is not None]
    if len(vals) < minimum:
        return None
    below = sum(1 for x in vals if x < v)
    equal = sum(1 for x in vals if x == v)
    return 100.0 * (below + 0.5 * equal) / len(vals)


def ratio(a, b, minimum=1):
    return 100.0 * a / b if b and b >= minimum else None


def frame_series(rows, closes, frame, want, weights=None):
    """Thành phần và điểm của một nhóm ở một khung.

    rows: [[NF số]] từng phiên của nhóm; closes: điểm chỉ số cùng phiên (cùng độ dài); want: các vị trí cần tính ->
    [{"i", "score", "parts": {khóa: 0–100 hoặc None}}]."""
    cfg = FRAMES[frame]
    weights = weights or WEIGHTS[frame]
    col = {k: prefix([r[F[k]] for r in rows]) for k in FIELDS}
    ma = sma_series(closes, cfg["ma"])
    dist = [c / m - 1 if m else None for c, m in zip(closes, ma)]
    rsi = rsi_series(closes, cfg["rsi"])
    std = std_series(closes, cfg["calm"])
    psy = psy_series(closes, cfg["psy"])
    ulcer = ulcer_series(closes, cfg["ulcer"])
    n_flow = cfg["flow"]
    cmf = []
    for i in range(len(rows)):
        value = window(col["value"], i, n_flow)
        cmf.append(window(col["mf"], i, n_flow) / value if value else None)
    hp, hw = cfg["highs"]
    out = []
    for i in want:
        r = rows[i]
        breadth = [ratio(r[F[f"a{n}"]], r[F[f"e{n}"]], MIN_BREADTH) for n in cfg["ma_flags"]]
        breadth = [b for b in breadth if b is not None]
        highs = None
        if i >= hp + hw - 1:
            nh, nl = window(col[f"h{hp}"], i, hw), window(col[f"l{hp}"], i, hw)
            highs = ratio(nh, nh + nl) if nh + nl > 0 else 50.0
        up, dn = window(col["upv"], i, cfg["volume"]), window(col["dnv"], i, cfg["volume"])
        calm = pct_rank(std, i)
        ulcer_rank = pct_rank(ulcer, i)
        parts = {
            "psy": psy[i],
            "ulcer": None if ulcer_rank is None else 100.0 - ulcer_rank,
            "trend": pct_rank(dist, i),
            "rsi": pct_rank(rsi, i),
            "breadth": sum(breadth) / len(breadth) if len(breadth) == len(cfg["ma_flags"]) else None,
            "highs": highs,
            "flow": pct_rank(cmf, i),
            "volume": ratio(up, up + dn, 1e-9) if up is not None else None,
            "calm": None if calm is None else 100.0 - calm,
        }
        out.append({"i": i, "score": score_of(parts, weights), "parts": parts})
    return out


def score_of(parts, weights):
    have = [(weights.get(k, 0), v) for k, v in parts.items() if v is not None and weights.get(k, 0) > 0]
    if len(have) < MIN_PARTS:
        return None
    total = sum(w for w, _ in have)
    return sum(w * v for w, v in have) / total


def zone_of(score, frame):
    if score is None:
        return None
    fear, greed = ZONES[frame]
    return "fear" if score <= fear else "greed" if score >= greed else "neutral"


def trend_of(delta):
    if delta is None:
        return None
    return "flat" if abs(delta) < FLAT_DELTA else "up" if delta > 0 else "down"


def cumulative(days, values, start, end):
    """Cộng dồn từ phiên đầu tiên trong [start, end] (unix giây): [[t, tổng]], tổng làm tròn 1 số lẻ."""
    out, total = [], 0.0
    for t, x in zip(days, values):
        if start <= t <= end:
            total += x or 0
            out.append([t, round(total, 1)])
    return out


def describe(frame, key):
    cfg = FRAMES[frame]
    hp, hw = cfg["highs"]
    flags = " và ".join(f"MA{n}" for n in cfg["ma_flags"])
    note = next(n for k, _, n in PARTS if k == key)
    return note.format(flags=flags, hp=hp, hw=hw, **cfg)


# ---------- Dịch vụ ----------
class MarketMoodService:
    """Giữ số liệu từng phiên (self._state) và kết quả đã tính (self._cache). Tính lại toàn bộ chạy ở luồng nền
    (cache.Refresher): lần đầu chưa có file thì báo 503 "đang tính", trang tự hỏi lại."""

    def __init__(self, history, home, folder, now=None):
        self.history, self.home, self.folder = history, home, folder
        self._now = now or (lambda: datetime.now(VN_TZ))
        self._lock = threading.Lock()
        self._state = None  # {"days": [t], "cells": {t: ô}, "built": iso, "info": {...}, "members": {mã: nhóm}}
        self._cache = {}  # khóa -> (hết hạn monotonic, kết quả)
        self._refresh = Refresher("Tâm lý thị trường")

    @property
    def path(self):
        return os.path.join(self.folder, "market_mood.json")

    # ----- Số liệu từng phiên -----
    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
            if raw.get("version") != VERSION or raw.get("groups") != list(GROUPS) or raw.get("fields") != list(FIELDS):
                return None
            cells = {int(t): cell for t, cell in raw["days"]}
            state = {"days": sorted(cells), "cells": cells, "built": raw["built"], "info": raw.get("info") or {},
                     "members": {k: tuple(v) for k, v in (raw.get("members") or {}).items()}}
        except (OSError, ValueError, KeyError, TypeError):
            return None
        with self._lock:
            if self._state is None:
                self._state = state
            return self._state

    def _save(self, state):
        body = {"version": VERSION, "start": START, "built": state["built"], "groups": list(GROUPS), "fields": list(FIELDS),
                "liq_min": LIQ_MIN, "info": state["info"], "members": {k: list(v) for k, v in state["members"].items()},
                "days": [[t, state["cells"][t]] for t in state["days"]]}
        tmp = self.path + ".tmp"
        try:
            os.makedirs(self.folder, exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(body, f, separators=(",", ":"))
            os.replace(tmp, self.path)
        except OSError:
            log.warning("Tâm lý thị trường: không ghi được %s", self.path, exc_info=True)

    def _expired(self, state):
        try:
            built = datetime.fromisoformat(state["built"])
        except (KeyError, ValueError):
            return True
        return (self._now() - built).days >= REBUILD_DAYS

    def _members(self):
        rows = [tuple(r) for r in db.session.execute(
            select(Symbol.symbol, Symbol.exchange, Fundamental.market_cap)
            .outerjoin(Fundamental, Fundamental.ticker == Symbol.ticker)
            .where(Symbol.type == "stock", Symbol.active.is_(True), Symbol.exchange.in_(("HOSE", "HNX", "UPCOM")))
        ).all()]
        rows = [(s, e, float(cap) if cap else None) for s, e, cap in rows]
        fallback = False
        try:
            vn30 = set(self.history.index_members("VN30"))
        except HistoryError:
            vn30 = set()
        if len(vn30) < VN30_SIZE - 5:  # VNDirect lỗi hoặc trả thiếu: lấy 30 mã HOSE lớn nhất, phản hồi ghi rõ
            vn30, fallback = top_hose(rows), True
        members = members_of(rows, vn30)
        counts = {g: sum(1 for gs in members.values() if GROUPS.index(g) in gs) for g in GROUPS}
        return members, {"vn30_fallback": fallback, "counts": counts}

    def _build(self):
        """Tính lại toàn bộ từ kho (luồng nền). Đọc theo lô BATCH mã để không giữ hàng triệu dòng cùng lúc."""
        started = time.monotonic()
        members, info = self._members()
        since = ts_of(START)
        symbols = sorted(members)
        cells = {}
        for k in range(0, len(symbols), BATCH):
            rows = store.candle_rows(symbols[k:k + BATCH], since, Candle.time, Candle.high, Candle.low, Candle.close,
                                     Candle.volume)
            for t, cell in build_days(by_symbol(rows), members, since).items():
                old = cells.get(t)
                if old is None:
                    cells[t] = cell
                else:
                    for g, part in enumerate(cell):
                        for j, x in enumerate(part):
                            old[g][j] = round(old[g][j] + x, 3) if j in MONEY else old[g][j] + x
            db.session.commit()  # không giữ giao dịch đọc mở suốt 1–2 phút
        if not cells:
            raise MoodError("Kho nến trống: chưa tính được tâm lý thị trường")
        state = {"days": sorted(cells), "cells": cells, "built": self._now().isoformat(timespec="seconds"),
                 "info": info, "members": members}
        self._save(state)
        with self._lock:
            self._state = state
            self._cache.clear()
        log.info("Tâm lý thị trường: tính lại %d phiên, %d mã trong %.0f giây", len(cells), len(members),
                 time.monotonic() - started)

    def _extend(self, state, tails):
        """Nối các phiên kho mới hơn file từ đuôi nến (nhanh, trong bộ nhớ). Thiếu quá TAIL_GAP phiên thì tính lại toàn bộ."""
        last = state["days"][-1]
        new = sorted({t for cols in tails.values() for t in cols[0][-(TAIL_GAP + 5):] if t > last})
        if not new:
            return state
        if len(new) > TAIL_GAP:
            self._refresh.run("build", self._build)
            return self._state or state
        with self._lock:
            if self._state is not state:  # luồng khác vừa nối/tính lại
                return self._state
            want = set(new)
            cells = {t: [[0] * NF for _ in GROUPS] for t in new}
            for sym, groups in state["members"].items():
                cols = tails.get(sym)
                if not cols:
                    continue
                t, h, l, c, v = cols[0], cols[2], cols[3], cols[4], cols[5]
                vals = [ci * vi for ci, vi in zip(c, v)]
                for i in range(max(0, len(t) - TAIL_GAP - 5), len(t)):
                    if t[i] in want and c[i]:
                        add_row(cells[t[i]], day_row(c, h, l, vals, i), groups)
            merged = {**state["cells"], **{t: finish(cell) for t, cell in cells.items()}}
            state = {**state, "days": sorted(merged), "cells": merged}
            self._state = state
        self._save(state)
        return state

    def _history(self):
        state = self._state or self._load()
        if state is None or self._expired(state):
            self._refresh.run("build", self._build)  # luồng nền; trong test chạy tại chỗ
            state = self._state or state
            if state is None:
                raise MoodError("Đang tính lịch sử tâm lý thị trường lần đầu (khoảng 1–2 phút), trang sẽ tự tải lại.")
        tails, maxt = current_app.extensions["filter_data"].tails()
        if maxt is not None and tails:
            state = self._extend(state, tails)
        return state, tails

    def _index_closes(self, code):
        """{t: điểm đóng cửa} của chỉ số từ START (VNDirect dchart, có cả phiên đang chạy), nến lỗi cắt râu như trang biểu đồ."""
        raw = self.history.candles(code, "D", start=ts_of(START), is_index=True)["candles"]
        candles, _ = market_index.repair(raw)
        return {int(c["time"]): c["close"] for c in candles if c.get("close")}

    def _series(self, state, tails, vnindex):
        """(các phiên, ô từng phiên, thông tin phiên đang chạy hoặc None). Phiên đang chạy chỉ thêm khi kho có đúng phiên liền
        trước của nó (theo lịch VN-Index): không so giá hôm nay với kho cũ hơn một phiên."""
        days, cells = list(state["days"]), [state["cells"][t] for t in state["days"]]
        live = None
        try:
            session, stocks = self.home.session_stocks()
        except HistoryError as exc:
            log.warning("Tâm lý thị trường: chưa có bảng giá phiên đang chạy (%s)", exc)
            return days, cells, None
        t = ts_of(session)
        if t > days[-1]:
            before = [d for d in vnindex if d < t]
            if before and max(before) == days[-1]:
                days.append(t)
                cells.append(live_cell(tails or {}, state["members"], stocks))
                live = {"session": session, **live_state(session, self._now())}
            else:
                live = {"session": session, "skipped": True, "live": False}
        return days, cells, live

    def _keep(self, key, build):
        now = time.monotonic()
        with self._lock:
            hit = self._cache.get(key)
        if hit and hit[0] > now:
            return hit[1]
        value = build()
        clock = self._now()
        trading = clock.weekday() < 5 and (8, 45) <= (clock.hour, clock.minute) < (15, 30)
        with self._lock:
            if len(self._cache) > MAX_KEPT:  # khoảng ngày tùy chọn của dòng tiền: không giữ vô hạn
                self._cache = {k: v for k, v in self._cache.items() if v[0] > now}
            self._cache[key] = (now + (LIVE_TTL if trading else IDLE_TTL), value)
        return value

    # ----- Đồng hồ -----
    def mood(self):
        """{session, live, frames: {short|mid: {name, zones, gauges: [...]}}, info, source}. Mỗi đồng hồ: điểm, điểm phiên
        trước, thay đổi, vùng, các thành phần (kèm cách tính) và đường điểm HISTORY_SHOWN phiên."""
        return self._keep("mood", self._mood)

    def _mood(self):
        state, tails = self._history()
        closes = {code: self._index_closes(code) for _, _, code in GAUGES}
        days, cells, live = self._series(state, tails, closes["VNINDEX"])
        frames = {}
        for frame, cfg in FRAMES.items():
            gauges = []
            for group, label, code in GAUGES:
                gauges.append(self._gauge(frame, group, label, code, days, cells, closes[code]))
            frames[frame] = {"name": cfg["name"], "zones": list(ZONES[frame]), "gauges": gauges}
        return {"session": iso_of(days[-1]), "live": live, "frames": frames, "zone_names": ZONE_NAMES,
                "groups": GROUP_NOTES, "info": state["info"], "built": state["built"], "backtest": list(BACKTEST),
                "source": SOURCE}

    def _gauge(self, frame, group, label, code, days, cells, closes):
        g = GROUPS.index(group)
        idx = [k for k, t in enumerate(days) if t in closes]
        ds = [days[k] for k in idx]
        rows = [cells[k][g] for k in idx]
        cl = [closes[t] for t in ds]
        base = {"group": group, "label": label, "index": code, "note": GROUP_NOTES[group]}
        if len(ds) < 2:
            return {**base, "score": None}
        pts = frame_series(rows, cl, frame, range(max(0, len(ds) - HISTORY_SHOWN), len(ds)))
        cur, prev = pts[-1], pts[-2]
        delta = cur["score"] - prev["score"] if cur["score"] is not None and prev["score"] is not None else None
        last = rows[-1]
        return {
            **base, "date": iso_of(ds[-1]),
            "score": _r1(cur["score"]), "prev": _r1(prev["score"]), "delta": _r1(delta),
            "zone": zone_of(cur["score"], frame), "trend": trend_of(delta),
            "parts": [{"key": k, "label": name, "value": _r1(cur["parts"][k]), "prev": _r1(prev["parts"][k]),
                       "note": describe(frame, k), "weight": WEIGHTS[frame][k]} for k, name, _ in PARTS],
            "breadth": {"stocks": last[F["n"]], "adv": last[F["adv"]], "dec": last[F["dec"]]},
            "history": [[ds[p["i"]], _r1(p["score"])] for p in pts if p["score"] is not None],
        }

    # ----- Dòng tiền -----
    def flow(self, span="1Y", start=None, end=None):
        """Dòng tiền cộng dồn (tỷ đồng) từng nhóm FLOWS trong khoảng chọn: span 1Y/3Y/5Y tính lùi từ phiên cuối, hoặc start/end
        (ISO) nếu có. {from, to, live, series: [{group, label, note, points: [[t, tỷ]], total}], unit, source}."""
        if span not in RANGES:
            raise ValueError(f"Khoảng thời gian không hỗ trợ: {span} (có: {', '.join(RANGES)})")
        return self._keep(("flow", span, start, end), lambda: self._flow(span, start, end))

    def _flow(self, span, start, end):
        state, tails = self._history()
        try:
            vnindex = self._index_closes("VNINDEX")
        except HistoryError:
            vnindex = {}  # không biết lịch phiên: không thêm phiên đang chạy
        if vnindex:
            days, cells, live = self._series(state, tails, vnindex)
        else:
            days, cells, live = list(state["days"]), [state["cells"][t] for t in state["days"]], None
        end_t = min(ts_of(end), days[-1]) if end else days[-1]
        start_t = ts_of(start) if start else end_t - RANGES[span] * 86400
        if start_t >= end_t:
            raise ValueError("Ngày bắt đầu phải trước ngày kết thúc")
        series = []
        for group in FLOWS:
            g = GROUPS.index(group)
            pts = cumulative(days, [c[g][F["mf"]] for c in cells], start_t, end_t)
            series.append({"group": group, "label": GROUP_NAMES[group], "note": GROUP_NOTES[group], "points": pts,
                           "total": pts[-1][1] if pts else None})
        first = next((t for t in days if t >= start_t), None)
        return {"from": iso_of(first) if first else None, "to": iso_of(end_t), "span": span, "live": live,
                "first_day": iso_of(days[0]), "series": series, "unit": "tỷ đồng", "info": state["info"], "source": SOURCE}

    def warm(self):
        """run.py gọi lúc khởi động (luồng nền): có file thì nạp, chưa có thì tính ngay để trang chủ khỏi chờ."""
        state = self._state or self._load()
        if state is None or self._expired(state):
            self._build()


def _r1(x):
    return None if x is None else round(x, 1)
