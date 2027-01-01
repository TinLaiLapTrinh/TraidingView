"""RRG (Relative Rotation Graph): ngành / cổ phiếu so với VNINDEX, điểm cuối chạy theo giá realtime.

Công thức — xấp xỉ JdK RS-Ratio / RS-Momentum (bản gốc của J. de Kempenaer không công bố), giữ
độ lớn (vượt VNINDEX 4% nằm xa tâm hơn vượt 1%) thay vì z-score riêng từng mã:
    rs        = 100 * giá / benchmark
    ratio_raw = 100 * (EMA(rs, f) / EMA(rs, n) - 1)        # % RS đang ở trên/dưới xu hướng n kỳ
    mom_raw   = ratio_raw - EMA(ratio_raw, f)               # ratio đang tăng hay giảm
    f = max(2, round(n / 3)) — làm mượt ngắn để bớt nhiễu từng nến.
Chuẩn hóa CHUNG cho cả biểu đồ (không chia cho độ biến động của từng mã):
    ratio = 100 + soft(ratio_raw / S_x),  momentum = 100 + soft(mom_raw / S_y)
    S = trung vị (qua các đuôi trên biểu đồ) của RMS giá trị raw gần đây -> một nhóm "điển hình" lệch ~1;
    soft() nén dần phần xa tâm (asinh) để vài nhóm biến động mạnh không ép cả biểu đồ.
Tâm (100, 100) chia bốn góc:
    Dẫn dắt (ratio ≥ 100, momentum ≥ 100) → Suy yếu (≥ 100, < 100) → Tụt hậu (< 100, < 100)
    → Cải thiện (< 100, ≥ 100) → Dẫn dắt ... (vòng quay theo chiều kim đồng hồ).
Điểm cách tâm dưới NEUTRAL coi là trung tính (chưa rõ). Nhóm ngành có thêm độ rộng: % mã trong nhóm
vượt VNINDEX trong chu kỳ; nhóm ở bên phải (ratio ≥ 100) mà độ rộng < 50%, hoặc một mã gánh từ
NARROW_LEAD% biến động của nhóm (nhóm ≥ 3 mã), là "dẫn dắt hẹp".

Dữ liệu:
- Nến ngày cổ phiếu: kho `candles` (giá điều chỉnh, nạp bằng `flask refresh-candles`).
- Benchmark VNINDEX: lịch sử VNDirect (HistoryClient). Nguồn này có sẵn nến của phiên đang diễn ra,
  nên nến cuối của nó cho biết "phiên hiện tại" (kể cả ngày lễ: không có nến mới).
- Phiên hiện tại: thay/thêm giá đóng cửa bằng giá realtime VPS (cổ phiếu và VNINDEX). Có giá tham chiếu VPS của chính
  phiên đó (session_quotes) thì giá phiên = giá đóng cửa phiên trước trong kho × giá khớp / tham chiếu: % phiên đúng như
  bảng giá kể cả ngày giao dịch không hưởng quyền (tham chiếu đã trừ cổ tức, kho chưa điều chỉnh), và không làm gãy chuỗi
  giá điều chỉnh của kho. Kho thiếu phiên trước của mã đó thì lấy tham chiếu làm giá phiên trước.
  Mã có tham chiếu thì có thêm tone: ceil / floor / up / down / flat như màu bảng giá (trần tím, sàn xanh lơ).
  Đang có giá realtime mà mã chưa có giá phiên này (chưa vào danh sách theo dõi): change_pct = None, không lấy % hôm qua.
- Chu kỳ 1 phiên (nút "1 phiên", tf="30", người dùng yêu cầu 01/01/2027: một buổi sáng 9:00-11:30 hoặc chiều): nến 30 phút
  VNDirect (9 nến một ngày giao dịch), chu kỳ 5 nến. Đo 01/01/2027 trên 12 mã × 31 phiên: nến 30 phút cuối phiên khớp giá đóng cửa ngày ở mọi phiên, không
  thiếu buổi sáng (khác nến 30 phút DNSE). Chỉ tải khi có người mở khung này. Dòng tiền của chu kỳ này lấy phiên đã đóng cửa gần
  nhất vì một buổi nằm gọn trong ngày đang giao dịch.
- Đuôi theo giờ của chu kỳ ngày: % trong phiên của mỗi giờ so với nến giờ cuối của phiên trước (cùng nguồn VNDirect, cùng
  hệ số điều chỉnh); phiên hiện tại có tham chiếu VPS thì so với tham chiếu.
- Mã vào RRG (pick_members): các mã đầu ngành theo vốn hóa. Có ngành, thanh khoản 20 phiên ≥ 1/5 min_value
  (giá không đứng im nhiều phiên), vốn hóa ≥ CAP_FLOOR; mã chưa có số vốn hóa thì vào nếu thanh khoản ≥ min_value.
  Ngành chưa đủ MIN_PER_SECTOR mã thì bù mã vốn hóa lớn nhất còn lại. Tối đa MAX_MEMBERS mã cả biểu đồ.
- Chỉ số ngành: chuỗi lợi suất ngày bình quân gia quyền theo vốn hóa hiện tại (bảng fundamentals)
  của các mã trên, mỗi mã tối đa WEIGHT_CAP tỉ trọng (FPT không chiếm 83% nhóm Công nghệ),
  nối từ 100. Mã thiếu số vốn hóa lấy vốn hóa trung vị của nhóm.
- Mỗi điểm cuối kèm tỉ trọng (market_weight: % vốn hóa các mã trên RRG; mã có thêm weight: % trong chỉ số ngành) và dòng
  tiền trong chu kỳ (flow_pct, value_ratio: xem money_flow), tính trên nến ngày đã đóng cửa trong kho. Leader của ngành
  cần dòng tiền xác nhận (_pick_leaders).
- Dòng tiền đo bằng tiền (money_metrics, 31/12/2026, người dùng muốn "nhìn thấy rõ dòng tiền hơn"): giá trị khớp và tiền ròng tỷ
  đồng mỗi phiên, tỉ trọng trong tổng giá trị khớp của các mã trên RRG so với 20 phiên trước chu kỳ, và điểm dòng tiền −100..100.
  Đây là số mô tả tiền ĐANG ở đâu, không phải dự báo: đo 23/12/2026, dòng tiền cấp ngành không báo trước ngành nào sẽ vượt.
- Trọng số chỉ số ngành (weight): "cap" theo vốn hóa (mặc định, như VNINDEX) hoặc "value" theo giá trị khớp 20 phiên (mã nào có
  nhiều tiền giao dịch thì kéo điểm của ngành nhiều hơn). Cả hai đều chặn WEIGHT_CAP mỗi mã.
"""

import bisect
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from sqlalchemy import select

from .. import db
from ..models import Candle, Fundamental, Symbol
from .cache import Refresher

BENCHMARK = "VNINDEX"
QUADRANTS = ("leading", "weakening", "lagging", "improving")
WEIGHTS = ("cap", "value")  # trọng số mã trong chỉ số ngành: vốn hóa, giá trị khớp
TIMEFRAMES = ("30", "H", "D", "W")  # 30: nến 30 phút (9 nến/phiên), H: nến giờ (5 nến/phiên), D: ngày, W: tuần
INTRADAY = {"30": "30", "H": "60"}  # khung trong phiên -> khung nến VNDirect
HOURLY_DAYS = 30  # số ngày lịch nến giờ lấy về (~100 nến) — đủ cho chu kỳ 5 + đuôi 20
M30_DAYS = 15  # số ngày lịch nến 30 phút lấy về (~10 phiên, ~90 nến) — đủ cho chu kỳ 5 + đuôi 20
RETRY_SECONDS = 60  # nạp lại ngầm bị lỗi nguồn: giữ bản cũ, chừng này giây sau mới thử lại (không hỏi dồn mỗi request)
LEADERS = 3  # chế độ Cổ phiếu: tối đa N mã leader mỗi ngành (chỉ xét mã của chính ngành đó)
MIN_GROUP = 2  # nhóm ngành cần ít nhất chừng này mã để có chỉ số
# Tỉ trọng tối đa của một mã trong chỉ số nhóm (nhóm 2 mã: 50%). Đo 23/12/2026 (416 mã, 01/2024-12/2026): trần 20%, căn bậc
# hai vốn hóa, bằng nhau hay theo giá trị khớp đều không xếp ngành đúng hơn (IC chênh dưới 0,01, trong mức nhiễu). Giữ vốn hóa
# vì VNINDEX cũng tính theo vốn hóa: mã lớn kéo chỉ số nhiều hơn, biểu đồ cho thấy đúng ngành nào đang kéo thị trường.
WEIGHT_CAP = 0.35
NARROW_LEAD = 50  # % biến động nhóm do một mã gánh -> nhóm "hẹp" (VD CMG tím kéo cả nhóm Công nghệ)
# Mã vào RRG (pick_members). Đo trên kho ngày 23/12/2026: thanh khoản ≥ 0,2 tỷ/phiên và vốn hóa ≥ 300 tỷ cho khoảng 390 mã,
# đủ 39 nhóm ngành (trước đây chọn theo thanh khoản: 307 mã). Hạ tiếp thì chỉ thêm mã khớp dưới 200 triệu đồng mỗi phiên,
# giá hay đứng im, làm đuôi RRG giật.
CAP_FLOOR = 300e9  # đồng
MIN_PER_SECTOR = 3  # ngành ít mã đạt ngưỡng (thủy sản, mía đường...) vẫn có đủ chừng này mã vốn hóa lớn nhất
MAX_MEMBERS = 500  # trần cả biểu đồ: quá thì bỏ mã vốn hóa nhỏ nhất
# Dòng tiền (flow_parts, money_flow). Đo 23/12/2026 cùng tập trên, chu kỳ 5 và 22 phiên: leader có thêm hai điều kiện "tiền khớp
# ở phiên tăng nhiều hơn phiên giảm" và "giá trị khớp bình quân chu kỳ cao hơn FLOW_BASE phiên trước đó" thì 10 phiên sau vượt
# trung bình ngành +0,29% (tuần) / +0,57% (tháng), so với +0,21% / +0,36% khi chưa lọc, đúng ở cả 2024, 2025, 2026. Chấm điểm
# tổng hợp (sức mạnh + dòng tiền + vốn hóa) không hơn; chỉ cho mã vốn hóa lớn làm leader thì kém hẳn. Dòng tiền cấp ngành
# không báo trước được ngành nào sẽ vượt (IC xấp xỉ 0) nên chỉ để hiển thị.
# Trụ ngành: các mã vốn hóa lớn nhất, cộng dồn tỉ trọng trong chỉ số ngành tới chừng này (ít nhất 1 mã). Mã lớn kéo ngành và
# VNINDEX nhiều hơn; trạng thái của trụ (góc phần tư, dòng tiền) cho biết ngành đang được đỡ hay bị ghì.
PILLAR_SHARE = 0.5
FLOW_BASE = 20  # số phiên ngay trước chu kỳ làm mốc giá trị khớp
FLOW_MIN_SESSIONS = 3  # chu kỳ 1 ngày (5 nến giờ) chỉ chứa 1 phiên đã đóng cửa: lấy tối thiểu chừng này phiên gần nhất
SOFT_KNEE = 2.0  # ngoài ~2 đơn vị (gấp đôi một nhóm điển hình) khoảng cách được nén dần
NEUTRAL = 0.5  # điểm cách tâm (100, 100) dưới chừng này coi là trung tính
SCALE_SPAN = 5  # thang chuẩn hóa lấy từ ~SCALE_SPAN x window điểm gần nhất (tối thiểu 20)

# Ngành theo phân loại của TradingView (cột sector) -> tên tiếng Việt hiển thị.
SECTOR_NAMES = {
    "Finance": "Tài chính",
    "Industrial Services": "Dịch vụ công nghiệp",
    "Process Industries": "Công nghiệp chế biến",
    "Transportation": "Vận tải",
    "Consumer Non-Durables": "Hàng tiêu dùng thiết yếu",
    "Non-Energy Minerals": "Khoáng sản phi năng lượng",
    "Distribution Services": "Phân phối",
    "Utilities": "Tiện ích (điện, nước, khí)",
    "Producer Manufacturing": "Sản xuất công nghiệp",
    "Consumer Durables": "Hàng tiêu dùng lâu bền",
    "Health Technology": "Dược phẩm & thiết bị y tế",
    "Consumer Services": "Dịch vụ tiêu dùng",
    "Commercial Services": "Dịch vụ thương mại",
    "Energy Minerals": "Năng lượng (dầu khí, than)",
    "Retail Trade": "Bán lẻ",
    "Technology Services": "Dịch vụ công nghệ",
    "Electronic Technology": "Công nghệ điện tử",
    "Communications": "Viễn thông",
    "Health Services": "Dịch vụ y tế",
    "Miscellaneous": "Khác",
    # Ngành "Finance" của TradingView gộp ngân hàng, chứng khoán, bất động sản -> tách theo industry.
    "Banks": "Ngân hàng",
    "Securities": "Chứng khoán",
    "Real Estate": "Bất động sản",
    "Insurance": "Bảo hiểm",
    "Other Finance": "Tài chính khác",
}

_FINANCE_SPLIT = {
    "Major Banks": "Banks",
    "Regional Banks": "Banks",
    "Investment Banks/Brokers": "Securities",
    "Real Estate Development": "Real Estate",
    "Real Estate Investment Trusts": "Real Estate",
    "Multi-Line Insurance": "Insurance",
    "Specialty Insurance": "Insurance",
    "Property/Casualty Insurance": "Insurance",
    "Life/Health Insurance": "Insurance",
}


def group_of(sector, industry):
    """Nhóm ngành dùng cho RRG: sector của TradingView, riêng Finance tách theo industry."""
    if not sector:
        return None
    if sector == "Finance":
        return _FINANCE_SPLIT.get(industry, "Other Finance")
    return sector


class RrgError(Exception):
    """Không đủ dữ liệu để vẽ RRG (chưa nạp kho nến, nguồn benchmark lỗi...)."""


# ---------- Toán ----------
def _ema(values, n):
    """EMA chu kỳ n (alpha = 2/(n+1)), khởi tạo bằng giá trị đầu; gặp None thì bắt đầu lại.

    Trả (giá trị, số điểm đã tích lũy) tại mỗi vị trí; None ở chỗ dữ liệu thiếu."""
    a = 2 / (n + 1)
    out, cur, cnt = [], None, 0
    for v in values:
        if v is None:
            cur, cnt = None, 0
            out.append(None)
            continue
        cur = v if cur is None else cur + a * (v - cur)
        cnt += 1
        out.append((cur, cnt))
    return out


def fast_of(n):
    return max(2, round(n / 3))


def rrg_series(prices, bench, n=14):
    """Hai chuỗi cùng độ dài -> [(ratio_raw, mom_raw) | None] tại mỗi điểm (chưa chuẩn hóa, tâm 0).

    Cần n điểm liên tục cho ratio rồi thêm f điểm cho momentum mới trả giá trị."""
    f = fast_of(n)
    rs = [100 * p / b if p and b else None for p, b in zip(prices, bench)]
    fast, slow = _ema(rs, f), _ema(rs, n)
    ratio = [
        100 * (a[0] / b[0] - 1) if a is not None and b is not None and b[1] >= n and b[0] else None
        for a, b in zip(fast, slow)
    ]
    sig = _ema(ratio, f)
    return [
        (r, r - g[0]) if r is not None and g is not None and g[1] > f else None
        for r, g in zip(ratio, sig)
    ]


def _rms(values):
    return math.sqrt(sum(v * v for v in values) / len(values)) if values else 0.0


def chart_scale(raw_series, window):
    """(S_x, S_y): trung vị qua các chuỗi của RMS ratio_raw / mom_raw trên các điểm gần đây."""
    k = max(20, SCALE_SPAN * window)
    rx, ry = [], []
    for pts in raw_series:
        recent = [p for p in pts if p is not None][-k:]
        if len(recent) >= 3:
            rx.append(_rms([p[0] for p in recent]))
            ry.append(_rms([p[1] for p in recent]))

    def med(v):
        v = sorted(x for x in v if x > 0)
        return v[len(v) // 2] if v else 1.0

    return med(rx), med(ry)


def soft(v, k=SOFT_KNEE):
    """Nén mềm phần đuôi: gần như tuyến tính khi |v| < k, tăng chậm dần (logarit) khi xa hơn.

    Giữ thứ tự và độ lớn tương đối, nhưng một nhóm nhỏ biến động mạnh (VD 3 mã du lịch) không ép mọi
    nhóm khác dồn vào giữa biểu đồ."""
    return k * math.asinh(v / k)


def capped_weights(weights, cap=WEIGHT_CAP):
    """Chuẩn hóa trọng số về tổng 1, không mã nào quá `cap` (phần dư chia cho mã còn lại theo tỉ lệ)."""
    total = sum(weights.values())
    if not weights or total <= 0:
        return {k: 1 / len(weights) for k in weights} if weights else {}
    cap = max(cap, 1 / len(weights))
    w = {k: v / total for k, v in weights.items()}
    fixed = {}
    while True:
        free = {k: v for k, v in w.items() if k not in fixed}
        room = 1 - cap * len(fixed)
        ftotal = sum(free.values())
        scaled = {k: v * room / ftotal for k, v in free.items()} if ftotal > 0 else {}
        over = [k for k, v in scaled.items() if v > cap + 1e-12]
        if not over:
            return {**{k: cap for k in fixed}, **scaled}
        for k in over:
            fixed[k] = True


def pick_members(universe, liquidity, floor, strong, cap_floor=CAP_FLOOR, least=MIN_PER_SECTOR, most=MAX_MEMBERS):
    """Mã vào RRG: các mã đầu ngành theo vốn hóa, xem docstring đầu file.

    universe: {mã: {sector, cap}} các mã có nến; liquidity: {mã: giá trị khớp bình quân 20 phiên}.
    floor: thanh khoản tối thiểu; strong: thanh khoản đủ để vào khi chưa có số vốn hóa. Trả danh sách mã."""
    size = lambda s: universe[s]["cap"] or 0  # noqa: E731
    by = {}
    for s, info in universe.items():
        if info["sector"] and liquidity.get(s, 0) >= floor:
            by.setdefault(info["sector"], []).append(s)
    keep, spare = [], []  # spare: (vốn hóa, mã) có thể bỏ khi quá `most`
    for syms in by.values():
        syms.sort(key=lambda s: (-size(s), -liquidity.get(s, 0)))
        chosen = [s for s in syms if size(s) >= cap_floor or (not size(s) and liquidity.get(s, 0) >= strong)]
        chosen += [s for s in syms if s not in chosen][: max(0, least - len(chosen))]
        chosen.sort(key=lambda s: (-size(s), -liquidity.get(s, 0)))
        keep += chosen[:least]
        spare += [(size(s), s) for s in chosen[least:]]
    spare.sort(key=lambda x: -x[0])
    return keep + [s for _, s in spare[: max(0, most - len(keep))]]


def flow_parts(closes, values, start, end):
    """Giá trị khớp của một mã trong chu kỳ (start, end] (unix giây), từ nến ngày đã đóng cửa trong kho.

    closes, values: {time: giá đóng cửa}, {time: giá trị khớp (đồng)}. Trả (GTGD phiên tăng, GTGD phiên giảm, tổng GTGD,
    số phiên, GTGD bình quân FLOW_BASE phiên trước chu kỳ), hoặc None nếu thiếu dữ liệu. Tăng/giảm so với phiên trước.
    Chu kỳ có ít hơn FLOW_MIN_SESSIONS phiên thì lấy chừng đó phiên gần nhất."""
    times = sorted(t for t in closes if t <= end)
    k = max(1, min(bisect.bisect_right(times, start), len(times) - FLOW_MIN_SESSIONS))
    before = times[max(0, k - FLOW_BASE): k]
    if k >= len(times) or not before:
        return None
    up = down = total = 0.0
    for j in range(k, len(times)):
        v = values.get(times[j], 0.0)
        total += v
        d = closes[times[j]] - closes[times[j - 1]]
        if d > 0:
            up += v
        elif d < 0:
            down += v
    return up, down, total, len(times) - k, sum(values.get(t, 0.0) for t in before) / len(before)


def money_flow(parts):
    """flow_parts của một hay nhiều mã (gộp thành ngành) -> (dòng tiền, tỉ lệ giá trị khớp).

    dòng tiền = (GTGD phiên tăng - GTGD phiên giảm) / tổng GTGD, từ -1 tới 1: dương là tiền vào phiên tăng nhiều hơn.
    tỉ lệ giá trị khớp = GTGD bình quân phiên trong chu kỳ / GTGD bình quân FLOW_BASE phiên trước: trên 1 là tiền vào nhiều lên.
    Thiếu số liệu thì (None, None)."""
    parts = [p for p in parts if p]
    total = sum(p[2] for p in parts)
    base = sum(p[4] for p in parts)
    if not total or not base:
        return None, None
    return (sum(p[0] for p in parts) - sum(p[1] for p in parts)) / total, sum(p[2] / p[3] for p in parts) / base


def money_metrics(parts, market):
    """Dòng tiền tính bằng tiền của một mã hay một ngành. parts: [flow_parts] của các mã trong đó; market: (tổng giá trị khớp bình quân
    phiên trong chu kỳ, của FLOW_BASE phiên trước) của mọi mã trên RRG, xem market_value. Trả dict:
      value_b    giá trị khớp bình quân phiên trong chu kỳ, tỷ đồng
      net_b      tiền ròng bình quân phiên, tỷ đồng: giá trị khớp phiên tăng − phiên giảm
      share      % tổng giá trị khớp của các mã trên RRG; share_shift: thay đổi so với FLOW_BASE phiên trước (điểm %): dương là tiền
                 đang dồn về đây dù cả thị trường nhiều hay ít tiền
      flow_score −100..100 = 100 × dòng tiền × căn bậc hai(giá trị khớp so với trước), kẹp trong khoảng: cùng nghiêng về phiên tăng thì
                 chỗ nào tiền vào nhiều hơn thường lệ được điểm cao hơn. Căn bậc hai để một phiên thỏa sức không lấn át chiều tiền.
    Thiếu số liệu thì {}."""
    flow, ratio = money_flow(parts)
    if flow is None:
        return {}
    parts = [p for p in parts if p]
    value = sum(p[2] / p[3] for p in parts)
    out = {
        "value_b": round(value / 1e9, 1), "net_b": round(sum((p[0] - p[1]) / p[3] for p in parts) / 1e9, 1),
        "flow_score": round(100 * max(-1.0, min(1.0, flow * math.sqrt(ratio)))),
    }
    now, before = market
    if now and before:
        share = 100 * value / now
        out["share"] = round(share, 2)
        out["share_shift"] = round(share - 100 * sum(p[4] for p in parts) / before, 2)
    return out


def market_value(parts):
    """(giá trị khớp bình quân phiên trong chu kỳ, của FLOW_BASE phiên trước) cộng mọi mã: mẫu số của share trong money_metrics."""
    parts = [p for p in parts if p]
    return sum(p[2] / p[3] for p in parts), sum(p[4] for p in parts)


def pillars_of(weights, caps=None, share=PILLAR_SHARE):
    """Trụ ngành: các mã tỉ trọng lớn nhất, cộng dồn tới `share` chỉ số ngành (ít nhất 1 mã).

    weights: {mã: tỉ trọng}; caps: {mã: vốn hóa} để xếp các mã cùng chạm trần tỉ trọng (VCB trước BID)."""
    caps = caps or {}
    out, acc = [], 0.0
    for sym, w in sorted(weights.items(), key=lambda kv: (-round(kv[1], 9), -caps.get(kv[0], 0), kv[0])):
        if acc >= share - 1e-9:
            break
        out.append(sym)
        acc += w
    return out


def tone_of(quote):
    """Màu bảng giá của một mã: ceil (chạm trần), floor (chạm sàn), up / down / flat so với tham chiếu."""
    price, ref = quote["price"], quote["ref"]
    if quote.get("ceiling") and price >= quote["ceiling"]:
        return "ceil"
    if quote.get("floor") and price <= quote["floor"]:
        return "floor"
    return "up" if price > ref else "down" if price < ref else "flat"


def quadrant(x, y):
    if x >= 100:
        return "leading" if y >= 100 else "weakening"
    return "improving" if y >= 100 else "lagging"


def weekly_last(times):
    """Chỉ số các phiên cuối tuần (tuần ISO theo ngày UTC) trong dãy `times` tăng dần.

    Tuần đang diễn ra lấy phiên mới nhất của nó, nên điểm cuối vẫn chạy realtime.
    """
    keep = []
    for i, t in enumerate(times):
        week = datetime.fromtimestamp(t, timezone.utc).isocalendar()[:2]
        nxt = datetime.fromtimestamp(times[i + 1], timezone.utc).isocalendar()[:2] if i + 1 < len(times) else None
        if week != nxt:
            keep.append(i)
    return keep


def forward_fill(timeline, closes):
    """{time: close} -> danh sách theo timeline; thiếu phiên thì giữ giá trước, trước phiên đầu = None."""
    out, last = [], None
    for t in timeline:
        if t in closes:
            last = closes[t]
        out.append(last)
    return out


def composite_index(series, weights):
    """Chỉ số tổng hợp từ nhiều chuỗi giá (đã cùng timeline): lợi suất ngày bình quân gia quyền, nối từ 100.

    Mã chưa có giá ở phiên trước/phiên này không tham gia phiên đó (trọng số chia lại cho mã còn lại).
    """
    if not series:
        return []
    length = len(next(iter(series.values())))
    out = [100.0]
    for i in range(1, length):
        num = den = 0.0
        for sym, closes in series.items():
            prev, cur = closes[i - 1], closes[i]
            if prev and cur:
                w = weights.get(sym, 1.0)
                num += w * (cur / prev - 1)
                den += w
        out.append(out[-1] * (1 + num / den) if den else out[-1])
    return out


# ---------- Dịch vụ ----------
class RrgService:
    """Ráp dữ liệu (kho nến + benchmark + giá realtime VPS) và tính RRG. Kết quả cache vài giây."""

    def __init__(
        self,
        history,
        feed=None,
        *,
        exchanges=("HOSE", "HNX"),
        min_value=1e9,
        lookback=320,
        base_ttl=1800,
        bench_ttl=600,
        result_ttl=1,
    ):
        self._history = history
        self._feed = feed
        self.exchanges = tuple(exchanges)
        self.min_value = min_value
        self.lookback = lookback
        self._base_ttl = base_ttl
        self._bench_ttl = bench_ttl
        self._result_ttl = result_ttl
        # RLock: làm mới chạy tại chỗ (test, Refresher) ghi kết quả khi compute của chính luồng này đang giữ khóa
        self._lock = threading.RLock()
        # Kho nến, VNINDEX, nến giờ hết hạn thì dùng bản cũ và nạp lại ngầm: chỉ lần nạp đầu phải chờ (người dùng yêu cầu
        # 26/12/2026; trước đó cứ hết hạn là một người xem đợi 7,3 s đọc kho, 4,5 s nến giờ 413 mã, đo 26/12/2026 trên MySQL thật).
        # Giá realtime VPS không qua đây: luôn lấy mới từ feed.
        self._refresh = Refresher("RRG")
        self.auto_fill = False  # server có tự nạp bù nến thiếu không (autoupdate.start đặt): để trang báo đúng việc cần làm
        self._base = None  # (hết hạn, dữ liệu)
        self._bench = None  # (hết hạn, times, closes)
        self._results = {}  # tham số -> (hết hạn, kết quả)
        self._hbench = None  # (hết hạn, times, closes) VNINDEX nến giờ
        self._hourly = {}  # mã -> (hết hạn, {time: close}) nến giờ
        self._m30bench = None  # như trên, nến 30 phút (chu kỳ 1 phiên): chỉ nạp khi có người mở khung đó
        self._m30 = {}
        self._hourly_ttl = 300
        self._ipoints_cache = {}  # (khóa, chu kỳ, giờ) -> điểm RRG lấy mẫu theo giờ
        self._flow_cache = {}  # (mã, đầu chu kỳ, cuối chu kỳ) -> flow_parts, theo kho nến đang dùng

    # ----- nguồn dữ liệu -----
    def _benchmark(self):
        """(times, closes) VNINDEX khung Ngày. Hết hạn thì trả bản cũ và nạp lại ngầm; lỗi nguồn thì giữ bản cũ."""
        hit = self._bench
        if hit is None:
            return self._reload_benchmark()
        if hit[0] <= time.monotonic():
            self._refresh.run("bench", self._reload_benchmark)
        hit = self._bench  # làm mới chạy tại chỗ thì đã có bản mới
        return hit[1], hit[2]

    def _reload_benchmark(self):
        """Nạp VNINDEX khung Ngày vào self._bench. Lỗi mà đã có bản cũ: giữ bản cũ, RETRY_SECONDS giây sau mới thử lại."""
        try:
            try:
                candles = self._history.candles(BENCHMARK, "D", is_index=True)["candles"]
            except Exception as exc:  # noqa: BLE001
                raise RrgError(f"Không lấy được lịch sử {BENCHMARK}: {exc}") from exc
            candles = candles[-self.lookback :]
            times = [c["time"] for c in candles]
            closes = [c["close"] for c in candles]
            if len(times) < 40:
                raise RrgError(f"Lịch sử {BENCHMARK} quá ngắn ({len(times)} phiên)")
        except RrgError:
            self._retry_later("_bench")
            raise
        with self._lock:
            self._bench = (time.monotonic() + self._bench_ttl, times, closes)
        return times, closes

    def _retry_later(self, attr):
        """Bản cũ (nếu có) của self.<attr> được dùng tiếp RETRY_SECONDS giây nữa rồi mới thử nạp lại."""
        with self._lock:
            hit = getattr(self, attr)
            if hit is not None:
                setattr(self, attr, (time.monotonic() + RETRY_SECONDS, *hit[1:]))

    def _load_base(self, cutoff):
        """Universe + giá đóng cửa từ kho (một truy vấn theo PK). Giữ base_ttl giây; hết hạn thì trả bản cũ và đọc lại ngầm.
        Bản cũ vẫn đúng: kho chỉ thêm nến cuối ngày, _compute đã cắt VNINDEX về phiên cuối của kho (không so lệch phiên)."""
        hit = self._base
        if hit and hit[1]["cutoff"] <= cutoff:
            if hit[0] <= time.monotonic():
                self._refresh.run("base", lambda: self._store_base(self._read_base(cutoff)))
            return self._base[1]
        return self._store_base(self._read_base(cutoff))

    def _store_base(self, base):
        with self._lock:
            self._base = (time.monotonic() + self._base_ttl, base)
        return base

    def expire_base(self):
        """Kho vừa có nến mới: lần tính kế tiếp đọc lại ngầm ngay, không chờ hết base_ttl (30 phút)."""
        with self._lock:
            if self._base:
                self._base = (0.0, self._base[1])

    def _read_base(self, cutoff):
        """Đọc kho: universe, giá đóng cửa và giá trị khớp từ `cutoff`, thanh khoản 20 phiên, danh sách mã cho nguồn VPS."""
        rows = db.session.execute(
            select(
                Symbol.symbol, Symbol.exchange, Symbol.name, Symbol.type, Symbol.group_name,
                Fundamental.sector, Fundamental.industry, Fundamental.market_cap,
            )
            .outerjoin(Fundamental, Fundamental.ticker == Symbol.ticker)
            .where(Symbol.active.is_(True), Symbol.exchange.in_(self.exchanges))
        ).all()
        # Nhóm ngành kiểu CTCK (symbols.group_name, xem services/groups.py); mã chưa gán nhóm
        # thì dùng ngành TradingView như cũ. ETF không phải ngành nên bỏ khỏi RRG.
        universe = {
            r.symbol: {
                "exchange": r.exchange, "name": r.name,
                "sector": r.group_name or group_of(r.sector, r.industry), "cap": r.market_cap,
            }
            for r in rows
            if (r.type or "").lower() != "etf"
        }
        closes, values = {}, {}  # {mã: {time: giá đóng cửa}}, {mã: {time: giá trị khớp (đồng)}}
        if universe:
            for sym, t, close, volume in db.session.execute(
                select(Candle.symbol, Candle.time, Candle.close, Candle.volume).where(
                    Candle.symbol.in_(list(universe)), Candle.time >= cutoff
                )
            ):
                closes.setdefault(sym, {})[t] = close
                values.setdefault(sym, {})[t] = close * (volume or 0)
        liquidity = {}
        for sym, by_time in values.items():
            recent = [by_time[t] for t in sorted(by_time)[-20:]]
            liquidity[sym] = sum(recent) / len(recent) if recent else 0
        last_time = max((max(c) for c in closes.values() if c), default=None)
        # Nguồn VPS chỉ cần theo dõi các mã có thể vào RRG (có thanh khoản), không cả sàn UPCOM.
        floor = self.min_value / 5
        watch = [s for s in universe if universe[s]["sector"] and liquidity.get(s, 0) >= floor] or list(universe)
        base = {
            "cutoff": cutoff, "universe": universe, "closes": closes, "values": values, "liquidity": liquidity,
            "last_time": last_time, "watch": watch,
        }
        return base

    # Bộ đệm nến trong phiên theo khung VNDirect: (thuộc tính VNINDEX, thuộc tính từng mã, số ngày lịch lấy về, tên khung).
    _INTRA = {"60": ("_hbench", "_hourly", HOURLY_DAYS, "giờ"), "30": ("_m30bench", "_m30", M30_DAYS, "30 phút")}

    def _benchmark_hourly(self, res="60"):
        """(times, closes) VNINDEX nến giờ (9h, 10h, 11h, 13h, 14h — 5 nến một phiên) hoặc nến 30 phút (res="30", 9 nến một
        phiên). Hết hạn thì trả bản cũ, nạp lại ngầm."""
        attr = self._INTRA[res][0]
        hit = getattr(self, attr)
        if hit is None:
            return self._reload_benchmark_hourly(res)
        if hit[0] <= time.monotonic():
            self._refresh.run(attr.lstrip("_"), lambda: self._reload_benchmark_hourly(res))
        hit = getattr(self, attr)
        return hit[1], hit[2]

    def _reload_benchmark_hourly(self, res="60"):
        attr, _, days, label = self._INTRA[res]
        end = int(time.time())
        try:
            try:
                candles = self._history.candles(
                    BENCHMARK, res, start=end - days * 86400, end=end, is_index=True
                )["candles"]
            except Exception as exc:  # noqa: BLE001
                raise RrgError(f"Không lấy được nến {label} {BENCHMARK}: {exc}") from exc
            # Nguồn có thêm nến 15h khối lượng 0 sau phiên: bỏ, giữ đúng các nến giao dịch mỗi phiên.
            candles = [c for c in candles if c.get("volume", 1)]
            if len(candles) < 10:
                raise RrgError(f"Nến {label} {BENCHMARK} quá ngắn ({len(candles)} nến)")
        except RrgError:
            self._retry_later(attr)
            raise
        times = [c["time"] for c in candles]
        closes = [c["close"] for c in candles]
        with self._lock:
            setattr(self, attr, (time.monotonic() + 120, times, closes))
        return times, closes

    def hourly(self, symbols):
        """Nến giờ {mã: {time: close}} cho trang Nhóm ngành: dùng chung bản đang giữ với RRG, khỏi gọi VNDirect hai lần."""
        return self._hourly_closes(symbols)

    def hourly_ready(self, symbols):
        """Mọi mã này đã có nến giờ chưa (chưa thì hourly() phải gọi mạng, mất vài giây)."""
        return all(s in self._hourly for s in symbols)

    def _hourly_closes(self, symbols, res="60"):
        """{mã: {time: close}} nến giờ (hoặc 30 phút: res="30"), lấy song song từ nguồn lịch sử; giữ vài phút mỗi mã. Mã chưa
        từng lấy thì chờ lấy; mã đã có mà hết hạn thì trả bản cũ và lấy lại ngầm (trong phiên, nến đang chạy đã có giá
        realtime VPS đè lên)."""
        attr = self._INTRA[res][1]
        now = time.monotonic()
        held = getattr(self, attr)
        missing = [s for s in symbols if s not in held]
        stale = [s for s in symbols if s in held and held[s][0] <= now]
        if missing:
            self._fetch_hourly(missing, res)
        if stale:
            self._refresh.run(attr.lstrip("_"), lambda: self._fetch_hourly(stale, res))
        held = getattr(self, attr)
        return {s: held[s][1] for s in symbols if s in held}

    def _fetch_hourly(self, symbols, res="60"):
        _, attr, days, _ = self._INTRA[res]
        end = int(time.time())
        start = end - days * 86400

        def fetch(sym):
            try:
                rows = self._history.candles(sym, res, start=start, end=end)["candles"]
                return sym, {c["time"]: c["close"] for c in rows}
            except Exception:  # noqa: BLE001 — mã lỗi: giữ bản cũ nếu có, không thì bỏ
                return sym, None

        with ThreadPoolExecutor(max_workers=12) as pool:
            got = list(pool.map(fetch, symbols))
        now = time.monotonic()
        with self._lock:  # gọi mạng xong mới giữ khóa
            held = getattr(self, attr)
            for sym, closes in got:
                if closes is not None:
                    held[sym] = (now + self._hourly_ttl, closes)
                elif sym in held:
                    held[sym] = (now + RETRY_SECONDS, held[sym][1])
                else:
                    held[sym] = (now + 60, {})

    def warm(self):
        """Nạp trước kho nến, VNINDEX và nến giờ của các mã đầu ngành (run.py gọi ở luồng nền lúc khởi động), để lần mở RRG
        đầu tiên không phải chờ ~13 giây. Không mở nguồn VPS: nguồn đó chỉ kết nối khi có người xem."""
        with self._lock:
            b_times, _ = self._benchmark()
            base = self._load_base(b_times[0])
            members = self._members_of(base)
            self._benchmark_hourly()
            self._hourly_closes(members)

    # ----- realtime -----
    def version(self):
        """Đổi mỗi khi nguồn giá realtime có dữ liệu mới (0 nếu không có nguồn)."""
        return self._feed.version() if self._feed is not None else 0

    def touch(self):
        """Báo nguồn VPS là vẫn có người xem (luồng SSE gọi khi thị trường im, không cần tính lại)."""
        if self._feed is not None and self._base:
            self._feed.ensure_running(self._base[1]["watch"])

    # ----- tính -----
    def members(self):
        """Danh sách tra cứu của ô tìm trên trang: [{symbol, name, sector}] mọi mã đang có trên RRG, mã vốn hóa lớn trước."""
        base = self._load_base(self._benchmark()[0][0])
        uni = base["universe"]
        syms = self._members_of(base)
        return [{"symbol": s, "name": uni[s]["name"], "sector": uni[s]["sector"]}
                for s in sorted(syms, key=lambda s: (-(uni[s]["cap"] or 0), s))]

    def _members_of(self, base):
        uni = base["universe"]
        return pick_members({s: uni[s] for s in uni if s in base["closes"]}, base["liquidity"], self.min_value / 5, self.min_value)

    def compute(self, group="sector", sector=None, tf="D", window=14, tail=10, limit=20, weight="cap", focus=None):
        """sector: một hoặc nhiều nhóm ngành cách nhau dấu phẩy (group=stock: cổ phiếu của các ngành đó).
        weight: trọng số trong chỉ số ngành (WEIGHTS). focus: mã đang tra cứu, luôn được trả về dù nằm ngoài `limit` mã lớn nhất."""
        sector = ",".join(dict.fromkeys(x.strip() for x in (sector or "").split(",") if x.strip())) or None
        key = (group, sector, tf, window, tail, limit, weight, focus)
        with self._lock:
            hit = self._results.get(key)
            if hit and hit[0] > time.monotonic():
                return hit[1]
            result = self._compute(group, sector, tf, window, tail, limit, weight, focus)
            self._results[key] = (time.monotonic() + self._result_ttl, result)
            return result

    def _intraday_points(self, items, sectors, uni, daily, b_times, b_closes, members, live, live_prices, window, tail, quotes, sector_weights, weight):
        """{key: [điểm]} — RRG theo nến ngày nhưng lấy mẫu mỗi giờ: tại giờ h của phiên j, giá đóng cửa
        phiên j được thay bằng giá phiên trước × (1 + % trong phiên lúc h). % trong phiên so với nến giờ cuối
        của phiên trước (cùng nguồn, cùng hệ số điều chỉnh với nến giờ); phiên hiện tại có tham chiếu VPS
        (quotes) thì so với tham chiếu. Điểm của giờ đã qua được nhớ lại; chỉ hai giờ gần nhất tính lại
        mỗi lần (giá realtime / nến giờ còn đang chạy)."""
        h_times, h_bench = self._benchmark_hourly()
        h_times, h_bench = list(h_times), list(h_bench)
        if live:
            h_bench[-1] = b_closes[-1]
        day_pos = {t: j for j, t in enumerate(b_times)}
        slots = []  # (giờ, vị trí phiên trong b_times)
        day_end = {}  # phiên -> vị trí nến giờ cuối của phiên đó
        for k, h in enumerate(h_times):
            day_end[h - h % 86400] = k
            j = day_pos.get(h - h % 86400)
            if j:
                slots.append((k, h, j))
        last_day = len(b_times) - 1
        slots = slots[-tail:]
        if not slots or slots[-1][2] != len(b_times) - 1:
            return {}  # nến giờ chưa có phiên hiện tại: đầu đuôi phải là phiên mới nhất, dùng điểm ngày
        hourly = self._hourly_closes(members)
        hseries = {}
        for sym in members:
            closes = hourly.get(sym)
            if not closes:
                continue
            if live and sym in live_prices:
                closes = dict(closes)
                closes[h_times[-1]] = live_prices[sym]
            hseries[sym] = forward_fill(h_times, closes)
        cache = self._ipoints_cache
        if cache.get("base") is not self._base or len(cache) > 300_000:
            cache.clear()
            cache["base"] = self._base
        recent = {h for _, h, _ in slots[-2:]}
        out = {}
        for it in items:
            key = it["key"]
            prices = it["prices"]
            syms = [key] if "ticker" in it else sectors.get(it["sector"], [])
            weights = {key: 1.0} if "ticker" in it else sector_weights[it["sector"]]
            pts = []
            for k, h, j in slots:
                ck = (key, window, weight, h, bool(quotes) and j == last_day)  # có tham chiếu VPS thì giờ trong phiên tính lại
                if h not in recent and ck in cache:
                    p = cache[ck]
                else:
                    num = den = 0.0
                    kp = day_end.get(b_times[j - 1])
                    for sym in syms:
                        hp = hseries.get(sym)
                        q = quotes.get(sym) if j == last_day else None
                        if q:
                            prev = q["ref"]
                        elif hp and kp is not None:
                            prev = hp[kp]
                        else:
                            prev = daily[sym][j - 1] if sym in daily else None
                        if hp and hp[k] and prev:
                            w = weights[sym]
                            num += w * (hp[k] / prev - 1)
                            den += w
                    p = None
                    if den and prices[j - 1] and h_bench[k]:
                        # Cả lịch sử đến phiên trước + giá lúc h: EMA giống hệt khi tính theo ngày.
                        seq = prices[:j] + [prices[j - 1] * (1 + num / den)]
                        bseq = b_closes[:j] + [h_bench[k]]
                        last = rrg_series(seq, bseq, window)[-1]
                        if last is not None:
                            p = {"time": h, "raw": last}
                    cache[ck] = p
                if p:
                    pts.append(p)
            out[key] = pts
        return out

    @staticmethod
    def _breadth(weights, series, idx, bench, window):
        """Độ rộng của nhóm trong chu kỳ: số mã vượt VNINDEX, mã đóng góp nhiều nhất và tỉ phần đóng góp."""
        if len(idx) <= window:
            return {}
        b0, b1 = bench[-1 - window], bench[-1]
        if not (b0 and b1):
            return {}
        up = total = 0
        contrib = {}
        for sym, w in weights.items():
            prices = series.get(sym)
            p0, p1 = (prices[idx[-1 - window]], prices[idx[-1]]) if prices else (None, None)
            if not (p0 and p1):
                continue
            rel = (p1 / p0) / (b1 / b0) - 1
            total += 1
            up += rel > 0
            contrib[sym] = w * rel
        if not total:
            return {}
        lead = max(contrib, key=lambda k: abs(contrib[k]))
        mass = sum(abs(v) for v in contrib.values())
        return {
            "breadth": round(100 * up / total), "up": up, "counted": total,
            "lead": lead, "lead_share": round(100 * abs(contrib[lead]) / mass) if mass else None,
        }

    def _pick_leaders(self, items, known, sectors, uni, series, idx, window, per, liq, sx, sy, weights, flows, focus=None):
        """Chọn leader của TỪNG ngành, chỉ trong các mã của ngành đó, rồi lọc mã hiển thị.

        Leader của ngành = mã thỏa đồng thời:
          1. thanh khoản 20 phiên ≥ min_value;
          2. điểm RRG mới nhất ở góc Dẫn dắt so với VNINDEX (RS-Ratio ≥ 100, RS-Momentum ≥ 100) và
             ngoài vùng trung tính;
          3. vượt chính chỉ số ngành (cùng cách tính với RRG nhóm ngành) trong chu kỳ;
          4. dòng tiền xác nhận (money_flow): tiền vào phiên tăng nhiều hơn phiên giảm và giá trị khớp cao hơn trước chu kỳ.
        Xếp hạng theo RS-Ratio (rồi RS-Momentum), lấy tối đa LEADERS mã.
        weights: {ngành: {mã: tỉ trọng}} của chỉ số ngành; flows: {mã: (dòng tiền, tỉ lệ giá trị khớp)}. Mã hiển thị của mỗi ngành =
        `per` mã vốn hóa lớn nhất + các leader (leader luôn hiện dù vốn hóa nhỏ).
        """
        by_key = {it["key"]: it for it in items}
        leaders, keep = {}, []
        for sec in known:
            syms = sectors[sec]
            sidx = composite_index({s: series[s] for s in syms}, weights[sec])
            s0 = sidx[idx[-1 - window]] if len(idx) > window else None
            s1 = sidx[idx[-1]] if sidx else None
            cands = []
            for sym in syms:
                it = by_key[sym]
                prices = it["prices"]
                rel = None
                if s0 and s1 and len(idx) > window:
                    p0, p1 = prices[idx[-1 - window]], prices[idx[-1]]
                    if p0 and p1:
                        rel = (p1 / p0) / (s1 / s0) - 1
                        it["vs_sector_pct"] = round(100 * rel, 2)
                last = it["_full"][-1] if it["_full"] else None
                flow, ratio = flows.get(sym, (None, None))
                if last is None or rel is None or liq.get(sym, 0) < self.min_value:
                    continue
                if flow is None or flow <= 0 or ratio <= 1:
                    continue  # chưa có dòng tiền xác nhận
                x, y = soft(last[0] / sx), soft(last[1] / sy)
                if x >= 0 and y >= 0 and math.hypot(x, y) >= NEUTRAL and rel > 0:
                    cands.append((x, y, sym))
            ranked = [sym for _, _, sym in sorted(cands, reverse=True)[:LEADERS]]
            leaders[sec] = ranked
            for r, sym in enumerate(ranked, 1):
                by_key[sym]["leader_rank"] = r
            shown = sorted(syms, key=lambda s: -(uni[s]["cap"] or 0))[:per]
            keep += shown + [s for s in dict.fromkeys(ranked + [focus]) if s in syms and s not in shown]
        return [by_key[s] for s in keep], leaders

    @staticmethod
    def _is_narrow(b):
        """Nhóm "hẹp": dưới một nửa số mã vượt VNINDEX, hoặc một mã gánh từ NARROW_LEAD% biến động nhóm."""
        if b.get("breadth") is None:
            return False
        return b["breadth"] < 50 or (b["counted"] >= 3 and (b.get("lead_share") or 0) >= NARROW_LEAD)

    @staticmethod
    def _filled_caps(syms, uni):
        """Vốn hóa của các mã trong một nhóm; thiếu số thì lấy trung vị của nhóm (trước đây là 1 đồng, nên mã lớn thiếu
        số liệu như VGI gần như không có trọng số)."""
        caps = {s: float(uni[s]["cap"] or 0) for s in syms}
        known = sorted(v for v in caps.values() if v > 0)
        fill = known[len(known) // 2] if known else 1.0
        return {s: v or fill for s, v in caps.items()}

    @classmethod
    def _weights(cls, syms, uni):
        """Trọng số chỉ số nhóm: vốn hóa, mỗi mã tối đa WEIGHT_CAP."""
        return capped_weights(cls._filled_caps(syms, uni))

    def _flows(self, base, syms, start, end):
        """{mã: flow_parts} trong chu kỳ (start, end]. Cache theo kho nến đang dùng: kho không đổi trong phiên."""
        if self._flow_cache.get("base") is not base:
            self._flow_cache = {"base": base}
        out = {}
        for s in syms:
            key = (s, start, end)
            if key not in self._flow_cache:
                self._flow_cache[key] = flow_parts(base["closes"].get(s, {}), base["values"].get(s, {}), start, end)
            out[s] = self._flow_cache[key]
        return out

    @staticmethod
    def _stock_item(sym, uni, series, daily):
        sec = uni[sym]["sector"]
        return {
            "key": sym, "name": sym, "ticker": f"{uni[sym]['exchange']}:{sym}", "sector": sec,
            "sector_name": SECTOR_NAMES.get(sec, sec), "title": uni[sym]["name"],
            "prices": series[sym], "daily": daily[sym],
        }

    def _compute(self, group, sector, tf, window, tail, limit, weight="cap", focus=None):
        if group not in ("sector", "stock"):
            raise ValueError("group phải là sector hoặc stock")
        if tf not in TIMEFRAMES:
            raise ValueError("tf phải là 30 (30 phút), H (giờ), D (ngày) hoặc W (tuần)")
        if weight not in WEIGHTS:
            raise ValueError("weight phải là cap (vốn hóa) hoặc value (giá trị khớp)")
        if group == "stock" and not sector:
            raise ValueError("group=stock cần tham số sector")
        picked = sector.split(",") if sector else []

        b_times, b_closes = self._benchmark()
        base = self._load_base(b_times[0])
        if not base["closes"]:
            raise RrgError("Kho nến trống: chạy `flask refresh-universe` rồi `flask refresh-candles` trước")

        # Phiên hiện tại = nến cuối của benchmark. Giá realtime (VPS) thay giá đóng cửa của phiên đó.
        b_times, b_closes = list(b_times), list(b_closes)
        live_prices, feed_status, live = {}, None, False
        if self._feed is not None:
            self._feed.ensure_running(base["watch"])
            live_prices = self._feed.prices()
            feed_status = self._feed.status()
            idx = self._feed.index(BENCHMARK)
            if idx and idx.get("value") and live_prices:
                b_closes[-1] = idx["value"]
                live = True
        if not live:
            # Không có giá realtime: KHÔNG so giá cổ phiếu cũ (kho nến) với VNINDEX mới hơn — cắt
            # timeline về phiên cuối của kho, nếu không mọi ngành trông như tụt hậu giả tạo.
            live_prices = {}
            db_last = base["last_time"]
            while len(b_times) > 1 and db_last is not None and b_times[-1] > db_last:
                b_times.pop()
                b_closes.pop()
        session = b_times[-1]
        # Tham chiếu, trần, sàn của chính phiên này (ảnh chụp VPS trong ngày): % phiên như bảng giá.
        quotes = self._feed.session_quotes(datetime.fromtimestamp(session, timezone.utc).date().isoformat()) if live else {}

        # Các mã đầu ngành theo vốn hóa, đủ thanh khoản (pick_members).
        uni = base["universe"]
        liq = base["liquidity"]
        members = self._members_of(base)
        series, tones, unknown = {}, {}, set()
        before_t = b_times[-2]
        for sym in members:
            closes = base["closes"][sym]
            q = quotes.get(sym)
            if q:
                closes = dict(closes)
                before = closes.get(before_t)
                if before is None:  # kho thiếu phiên trước của mã này: tham chiếu chính là giá đóng cửa phiên đó
                    before = closes[before_t] = q["ref"]
                closes[session] = before * q["price"] / q["ref"]
                tones[sym] = tone_of(q)
            elif sym in live_prices:
                closes = dict(closes)
                closes[session] = live_prices[sym]
            elif live and session not in closes:
                unknown.add(sym)  # chưa có giá phiên này: đừng báo % của phiên trước
            series[sym] = forward_fill(b_times, closes)

        sectors = {}
        for sym in members:
            sectors.setdefault(uni[sym]["sector"], []).append(sym)
        caps = {}  # vốn hóa (thiếu thì trung vị ngành): tỉ trọng của mã trong ngành, của ngành trong thị trường
        for syms in sectors.values():
            caps.update(self._filled_caps(syms, uni))
        # % thay đổi so với phiên trước luôn tính theo nến ngày (cả cổ phiếu, ngành lẫn VNINDEX).
        daily = dict(series)
        bench_value = b_closes[-1]
        bench_change = round((b_closes[-1] / b_closes[-2] - 1) * 100, 2) if b_closes[-2] else None

        if tf in INTRADAY:
            # Khung trong phiên: timeline = nến VNINDEX khung đó (giờ hoặc 30 phút); nến đang chạy thay bằng giá realtime.
            h_times, h_closes = self._benchmark_hourly(INTRADAY[tf])
            h_times, h_closes = list(h_times), list(h_closes)
            if live:
                h_closes[-1] = b_closes[-1]
            hourly = self._hourly_closes(members, INTRADAY[tf])  # mọi mã (cả chế độ Cổ phiếu: cần cho top 5 thị trường)
            series = {}
            for sym in members:
                closes = hourly.get(sym)
                if not closes:
                    continue
                if sym in live_prices:
                    closes = dict(closes)
                    closes[h_times[-1]] = live_prices[sym]
                series[sym] = forward_fill(h_times, closes)
            for sec in list(sectors):
                sectors[sec] = [s for s in sectors[sec] if s in series]
                if not sectors[sec]:
                    del sectors[sec]
            b_times, b_closes = h_times, h_closes

        mass = caps if weight == "cap" else {s: liq.get(s, 0) for s in caps}
        sector_weights = {sec: capped_weights({s: mass[s] for s in syms}) for sec, syms in sectors.items()}
        items = []
        if group == "sector":
            for sec, syms in sectors.items():
                if len(syms) < MIN_GROUP:
                    continue  # ngành quá ít mã đủ thanh khoản: chỉ số dễ méo
                weights = sector_weights[sec]
                prices = composite_index({s: series[s] for s in syms}, weights)
                dprices = composite_index({s: daily[s] for s in syms}, weights)
                items.append({
                    "key": sec, "name": SECTOR_NAMES.get(sec, sec), "sector": sec,
                    "members": len(syms), "prices": prices, "daily": dprices, "weights": weights,
                })
        else:
            known = [sec for sec in picked if sectors.get(sec)]
            if not known:
                raise ValueError(f"Ngành không có mã đủ thanh khoản: {sector}")
            # Mỗi ngành lấy các mã vốn hóa lớn nhất; xem nhiều ngành một lúc thì bớt mã mỗi ngành
            # (tổng ~3 x limit) để biểu đồ còn đọc được và gói dữ liệu đẩy mỗi giây không quá nặng.
            per = limit if len(known) <= 3 else max(5, 3 * limit // len(known))
            # Ứng viên = MỌI mã đủ thanh khoản của ngành (để không sót leader nằm ngoài top vốn hóa);
            # chỉ mã hiển thị mới tính đuôi theo giờ.
            for sec in known:
                for s in sectors[sec]:
                    items.append(self._stock_item(s, uni, series, daily))

        # Khung tuần: lấy phiên cuối mỗi tuần.
        idx = weekly_last(b_times) if tf == "W" else list(range(len(b_times)))
        times = [b_times[i] for i in idx]
        bench = [b_closes[i] for i in idx]

        # Chuỗi RRG đầy đủ (raw) của mọi đuôi/ứng viên -> một thang chuẩn hóa chung cho cả biểu đồ.
        for it in items:
            it["_full"] = rrg_series([it["prices"][i] for i in idx], bench, window)
        sx, sy = chart_scale([it["_full"] for it in items], window)

        # Dòng tiền trong chu kỳ (nến ngày đã đóng cửa trong kho) và tỉ trọng vốn hóa: mã lớn kéo chỉ số nhiều hơn.
        start = times[-1 - window] if len(times) > window else times[0]
        if tf in INTRADAY and base["last_time"] is not None and start >= base["last_time"]:
            start = base["last_time"] - 1  # chu kỳ nằm gọn trong ngày đang giao dịch (1 phiên, 1 ngày): dòng tiền lấy phiên đã đóng cửa gần nhất
        parts = self._flows(base, [s for syms in sectors.values() for s in syms], start, times[-1])
        market = market_value(parts.values())
        cap_total = sum(caps[s] for syms in sectors.values() for s in syms) or 1.0
        for it in items:
            syms = sectors[it["key"]] if group == "sector" else [it["key"]]
            own = [parts.get(s) for s in syms]
            flow, ratio = money_flow(own)
            it.update(money_metrics(own, market))
            it["flow_pct"] = round(100 * flow) if flow is not None else None
            it["value_ratio"] = round(ratio, 2) if ratio is not None else None
            it["market_weight"] = round(100 * sum(caps[s] for s in syms) / cap_total, 2)
            if group == "stock":
                it["weight"] = round(100 * sector_weights[it["sector"]][it["key"]], 1)

        leaders, pillars = {}, {}
        if group == "stock":
            flows = {s: money_flow([parts.get(s)]) for s in parts}
            items, leaders = self._pick_leaders(
                items, known, sectors, uni, series, idx, window, per, liq, sx, sy, sector_weights, flows, focus
            )
            # Leader là mã mạnh nhất ngành; trụ là các mã vốn hóa lớn nhất, kéo ngành và VNINDEX nhiều nhất (pillars_of).
            # Trụ luôn xét theo vốn hóa dù chỉ số ngành đang gia quyền theo giá trị khớp
            pillars = {sec: pillars_of(capped_weights({s: caps[s] for s in sectors[sec]}), caps) for sec in known}
            for it in items:
                if it["key"] in pillars.get(it["sector"], ()):
                    it["pillar"] = True

        # Chu kỳ theo ngày: đuôi gồm các điểm theo từng giờ giao dịch (5 điểm một phiên) thay vì một
        # điểm mỗi phiên, để thấy đường đi mượt và hướng đang quay trong ngày.
        ipoints = {}
        if tf == "D":
            try:
                ipoints = self._intraday_points(
                    items, sectors, uni, daily, b_times, b_closes, members, live, live_prices, window, tail, quotes,
                    sector_weights, weight
                )
            except RrgError:
                ipoints = {}  # thiếu nến giờ: quay về một điểm mỗi phiên

        # Điểm raw (chưa chuẩn hóa) của mọi đuôi, chuẩn hóa theo thang chung ở trên.
        raw = {}
        for it in items:
            if ipoints.get(it["key"]):
                raw[it["key"]] = [(p["time"], p["raw"]) for p in ipoints[it["key"]]][-tail:]
            else:
                raw[it["key"]] = [(t, p) for t, p in zip(times, it["_full"]) if p is not None][-tail:]

        out_items = []
        for it in items:
            prices = it.pop("prices")
            dprices = it.pop("daily")
            it.pop("_full")
            weights = it.pop("weights", None)
            change = None
            if len(dprices) >= 2 and dprices[-1] and dprices[-2] and it["key"] not in unknown:
                change = round((dprices[-1] / dprices[-2] - 1) * 100, 2)  # % so với phiên trước (luôn theo ngày)
            points = [
                {"time": t, "x": round(100 + soft(r[0] / sx), 3), "y": round(100 + soft(r[1] / sy), 3)}
                for t, r in raw[it["key"]]
            ]
            if not points:
                continue
            last = points[-1]
            extra = {"neutral": math.hypot(last["x"] - 100, last["y"] - 100) < NEUTRAL}
            if "ticker" in it:
                extra["tone"] = tones.get(it["key"])  # None: giao diện tô theo dấu của change_pct
            if weights:
                extra.update(self._breadth(weights, series, idx, bench, window))
                extra["narrow"] = last["x"] >= 100 and self._is_narrow(extra)
            out_items.append(
                dict(it, points=points, quadrant=quadrant(last["x"], last["y"]), change_pct=change, **extra)
            )

        db_last = base["last_time"]
        stale = sum(1 for t in b_times if db_last is not None and db_last < t < session) if tf not in INTRADAY else 0
        return {
            "benchmark": BENCHMARK,
            "group": group,
            "sector": sector,
            "tf": tf,
            "window": window,
            "weight": weight,
            "tail": tail,
            "session": session,
            "benchmark_value": bench_value,
            "benchmark_change_pct": bench_change,
            "live": live,
            "db_last": db_last,
            "stale_sessions": stale,  # số phiên kho nến bị thiếu trước phiên hiện tại
            "auto_fill": self.auto_fill,
            "feed": feed_status,
            "computed_at": int(time.time()),
            "leaders": leaders,  # chế độ Cổ phiếu: {ngành: [mã leader theo thứ hạng]}
            "pillars": pillars,  # chế độ Cổ phiếu: {ngành: [mã trụ, tỉ trọng giảm dần]}
            "leader_max": LEADERS,
            "point_tf": "H" if ipoints else tf,
            "neutral": NEUTRAL,  # mỗi điểm trên đuôi là một giờ hay một phiên
            "sectors": sorted(
                ({"key": k, "name": SECTOR_NAMES.get(k, k), "members": len(v)} for k, v in sectors.items() if len(v) >= MIN_GROUP),
                key=lambda s: -s["members"],
            ),
            "items": out_items,
        }
