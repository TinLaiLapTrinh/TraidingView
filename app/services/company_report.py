"""Báo cáo phân tích cơ bản doanh nghiệp dạng slide (HTML 1280×720, in PDF ở services/pdf_render.py) cho nút "Xuất báo cáo
doanh nghiệp" của thanh Thông tin trang biểu đồ.

Người dùng yêu cầu 27/12/2026 tích hợp skill ptcb vào web: cùng khung báo cáo (bìa, tóm tắt, hồ sơ, cổ đông, kết quả kinh doanh
năm và quý, cân đối và dòng tiền, chỉ số, ngành, định giá P/E P/B lịch sử, giá và sức mạnh, lưới lọc, 3 khung thời gian, nguồn),
cùng quy ước: số tự tính từ BCTC (services/financials.py), LNST của cổ đông công ty mẹ, EPS 4 quý gần nhất, mỗi khối một dòng
nguồn, định dạng số kiểu Việt Nam (1.234,5), quan điểm 5 mức theo lưới lọc và luôn có miễn trừ trách nhiệm.

Khác bản ptcb làm tay: không có dự phóng và giá mục tiêu của công ty chứng khoán (web không có nguồn), nên giá trị tham chiếu dùng
EPS 4 quý và BVPS hiện tại nhân bội số trung bình 5 năm của chính mã; không có logo, màu theo StockBoard; biểu đồ là SVG tự vẽ
(venv không có matplotlib). File chỉ dựng chuỗi HTML, không gọi mạng.
"""

import html
import math
import statistics
from datetime import date, datetime, timedelta, timezone

C1, C2 = "#0b3d6e", "#c98a00"  # xanh đậm chủ đạo, vàng đậm nhấn (đủ tương phản trên nền trắng)
GOOD, BAD, MUTE, INK, LINE = "#027a48", "#b42318", "#6b7280", "#1d2433", "#e5e7eb"
PALETTE = ("#0b3d6e", "#2f6fa8", "#5f9bd1", "#c98a00", "#e0b54f", "#7a5195", "#ef5675", "#3fa796", "#9aa5b1")
FONT = "Arial, 'Liberation Sans', sans-serif"
FINANCIAL_FORMS = ("BANK", "SECURITIES", "INSURANCE")
MAX_HOLDERS = 8  # lát trên biểu đồ tròn cổ đông, phần còn lại gộp "Khác"
MAX_PEERS = 7
WARN_GAP = 50  # %: giá trị tham chiếu chênh giá hơn mức này thì báo cần xem lại giả định
CONSOLIDATED_DAYS = 45  # hạn công bố BCTC quý hợp nhất (Thông tư 96/2020): mốc kiểm tra tiếp theo
DISCLAIMER = ("Báo cáo do StockBoard dựng tự động từ dữ liệu công khai và giả định nêu rõ trong từng trang; quan điểm là kết quả "
              "lưới lọc, không phải lời khuyên đầu tư cá nhân hay khuyến nghị mua bán. Số liệu có thể lệch so với BCTC gốc do "
              "nguồn tổng hợp; hãy đối chiếu trước khi ra quyết định.")
MARK_TEXT = {"good": "🟢 Tốt", "flat": "🟡 Trung tính", "bad": "🔴 Xấu", "flag": "🚩 Cờ đỏ"}
VIEW_COLORS = {"Tích cực": GOOD, "Tích cực thận trọng": "#3fa796", "Trung lập – theo dõi": "#b54708",
               "Thận trọng – chưa nên giải ngân": "#c2410c", "Tiêu cực – tránh": BAD}
# Điều kiện đổi quan điểm theo tiêu chí của lưới lọc: (nâng nếu..., hạ nếu...).
CHANGE_IF = {
    "Tăng trưởng LNST mẹ (cùng kỳ)": ("LNST mẹ quý tới tăng từ 15% so với cùng kỳ", "LNST mẹ quý tới giảm so với cùng kỳ"),
    "Gãy nhịp tăng trưởng": ("tăng trưởng LNST mẹ quay lại trên 20% trong 1–2 quý tới", "tăng trưởng tiếp tục dưới 20%"),
    "Biên lợi nhuận gộp": ("biên gộp cải thiện từ 1 điểm % so với cùng kỳ", "biên gộp giảm quá 2 điểm % so với cùng kỳ"),
    "Giá vốn so với doanh thu": ("giá vốn tăng chậm hơn doanh thu", "giá vốn tăng nhanh hơn doanh thu thêm một quý"),
    "Lợi nhuận kinh doanh chính / LNTT (4 quý)": ("lợi nhuận kinh doanh chính chiếm từ 70% LNTT",
                                                  "lợi nhuận kinh doanh chính dưới 50% LNTT"),
    "ROE 4 quý": ("ROE vượt trung vị ngành và đi lên", "ROE giảm 3 quý liền và thấp hơn ngành"),
    "Dòng tiền kinh doanh / LNST (4 quý)": ("dòng tiền kinh doanh từ 0,8 lần LNST", "dòng tiền kinh doanh 4 quý âm"),
    "Dòng tiền kinh doanh (4 quý)": ("dòng tiền kinh doanh 4 quý dương trở lại", "dòng tiền kinh doanh âm thêm một năm"),
    "Phải thu + tồn kho so với doanh thu": ("phải thu và tồn kho tăng chậm hơn doanh thu",
                                            "phải thu và tồn kho tăng nhanh hơn doanh thu quá 20 điểm %"),
    "Nợ vay / vốn chủ": ("nợ vay dưới 1 lần vốn chủ và lãi vay dưới 20% EBIT", "nợ vay vượt 1,5 lần vốn chủ"),
    "P/E so với 5 năm": ("P/E về dưới trung bình 5 năm − 1 độ lệch chuẩn khi nền tảng không xấu đi",
                         "P/E vượt trung bình 5 năm + 1 độ lệch chuẩn"),
    "P/B so với 5 năm": ("P/B về dưới trung bình 5 năm − 1 độ lệch chuẩn khi ROE giữ được",
                         "P/B vượt trung bình 5 năm + 1 độ lệch chuẩn"),
    "Phát hành thêm cổ phiếu": ("không phát hành thêm cổ phiếu thu tiền trong 4 quý", "phát hành thêm trên 10% số cổ phiếu"),
    "Người mua trả trước / tồn kho": ("người mua trả trước từ 30% tồn kho", "người mua trả trước dưới 10% tồn kho"),
    "Sức mạnh giá (RS) so với thị trường": ("hạng sức mạnh giá từ 70/100", "hạng sức mạnh giá dưới 30/100"),
}


# ---------- Định dạng ----------
def vn(x, dec=0):
    """1234.5 -> '1.234,5'; None -> '–'."""
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "–"
    s = f"{x:,.{dec}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def ty(x, dec=0):
    """Đồng -> tỷ đồng."""
    return "–" if x is None else vn(x / 1e9, dec)


def pct(x, dec=1, sign=False):
    if x is None:
        return "–"
    return (("+" if x > 0 else "") if sign else "") + vn(x, dec) + "%"


def day_vn(iso):
    if not iso:
        return "–"
    try:
        return date.fromisoformat(str(iso)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return str(iso)


def e(text):
    return html.escape(str(text if text is not None else ""), quote=True)


def _clean(xs):
    return [x for x in xs if x is not None]


# ---------- Biểu đồ SVG ----------
def _svg(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'font-family="{FONT}">{body}</svg>')


def bar_line_svg(labels, bars, line=None, bar_name="", line_name="", w=560, h=290, color=C1, accent=C2, line_unit="%",
                 bar_dec=0, line_dec=1, bar_colors=None):
    """Cột (nửa dưới) + đường (nửa trên) như mẫu bar_line của skill ptcb: nhãn số trên cột và trên điểm, không đè nhau.
    Giá trị None bỏ qua; cột âm vẽ xuống dưới đường 0."""
    n = len(labels)
    if not n:
        return ""
    top, bottom, side = 30, 26, 8
    plot_h = h - top - bottom
    vals = _clean(bars)
    hi, lo = max(vals + [0]), min(vals + [0])
    span = (hi - lo) or 1
    bar_top = top + plot_h * 0.42  # cột chiếm 58% dưới
    floor = top + plot_h - (16 if lo < 0 else 0)  # cột âm: chừa chỗ cho nhãn số dưới cột
    scale = (floor - bar_top) / span
    y0 = bar_top + hi * scale
    slot = (w - 2 * side) / n
    out = [f'<line x1="{side}" x2="{w - side}" y1="{y0:.1f}" y2="{y0:.1f}" stroke="#c7ccd3" stroke-width="1"/>']
    for i, (lab, v) in enumerate(zip(labels, bars)):
        cx = side + slot * (i + 0.5)
        out.append(f'<text x="{cx:.1f}" y="{h - 8}" font-size="12" fill="{MUTE}" text-anchor="middle">{e(lab)}</text>')
        if v is None:
            continue
        bw = slot * 0.55
        y1, y2 = sorted((y0, y0 - v * scale))
        fill = (bar_colors[i] if bar_colors else None) or (color if v >= 0 else BAD)
        out.append(f'<rect x="{cx - bw / 2:.1f}" y="{y1:.1f}" width="{bw:.1f}" height="{max(y2 - y1, 1):.1f}" fill="{fill}" rx="2"/>')
        ty_ = y1 - 4 if v >= 0 else y2 + 13
        out.append(f'<text x="{cx:.1f}" y="{ty_:.1f}" font-size="11" fill="{INK}" text-anchor="middle">{vn(v, bar_dec)}</text>')
    if line:
        lv = _clean(line)
        if lv:
            lhi, llo = max(lv), min(lv)
            lspan = (lhi - llo) or abs(lhi) or 1
            ly = lambda v: top + 16 + (lhi - v) / lspan * (plot_h * 0.30)  # noqa: E731
            pts = [(side + slot * (i + 0.5), ly(v), v) for i, v in enumerate(line) if v is not None]
            out.append('<polyline fill="none" stroke="{}" stroke-width="2.2" points="{}"/>'.format(
                accent, " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts)))
            for x, y, v in pts:
                out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{accent}"/>')
                out.append(f'<text x="{x:.1f}" y="{y - 7:.1f}" font-size="11" font-weight="700" fill="{accent}" '
                           f'text-anchor="middle">{vn(v, line_dec)}{line_unit}</text>')
    legend = [f'<rect x="{side}" y="6" width="12" height="12" fill="{color}" rx="2"/>'
              f'<text x="{side + 17}" y="16" font-size="12" fill="{INK}">{e(bar_name)}</text>']
    if line and line_name:
        lx = side + 30 + 7.2 * len(bar_name)
        legend.append(f'<line x1="{lx}" x2="{lx + 16}" y1="12" y2="12" stroke="{accent}" stroke-width="2.5"/>'
                      f'<text x="{lx + 21}" y="16" font-size="12" fill="{INK}">{e(line_name)}</text>')
    return _svg(w, h, "".join(legend + out))


def grouped_bars_svg(labels, series, w=560, h=290, dec=0):
    """Nhiều chuỗi cột cạnh nhau: series = [(tên, màu, [giá trị])]."""
    n, m = len(labels), len(series)
    if not n or not m:
        return ""
    top, bottom, side = 30, 26, 8
    vals = _clean([v for _, _, xs in series for v in xs])
    hi, lo = max(vals + [0]), min(vals + [0])
    span = (hi - lo) or 1
    plot_h = h - top - bottom - 14 - (14 if lo < 0 else 0)
    scale = plot_h / span
    y0 = top + 14 + hi * scale
    slot = (w - 2 * side) / n
    bw = slot * 0.72 / m
    out = [f'<line x1="{side}" x2="{w - side}" y1="{y0:.1f}" y2="{y0:.1f}" stroke="#c7ccd3"/>']
    x_leg = side
    for name, color, _ in series:
        out.append(f'<rect x="{x_leg}" y="6" width="12" height="12" fill="{color}" rx="2"/>'
                   f'<text x="{x_leg + 17}" y="16" font-size="12" fill="{INK}">{e(name)}</text>')
        x_leg += 30 + 7 * len(name)
    for i, lab in enumerate(labels):
        cx = side + slot * (i + 0.5)
        out.append(f'<text x="{cx:.1f}" y="{h - 8}" font-size="12" fill="{MUTE}" text-anchor="middle">{e(lab)}</text>')
        for j, (_, color, xs) in enumerate(series):
            v = xs[i] if i < len(xs) else None
            if v is None:
                continue
            x = cx - slot * 0.36 + j * bw
            y1, y2 = sorted((y0, y0 - v * scale))
            out.append(f'<rect x="{x:.1f}" y="{y1:.1f}" width="{bw * 0.92:.1f}" height="{max(y2 - y1, 1):.1f}" fill="{color}" rx="1.5"/>')
            if m <= 3:
                out.append(f'<text x="{x + bw * 0.46:.1f}" y="{(y1 - 3) if v >= 0 else (y2 + 11):.1f}" font-size="10" '
                           f'fill="{INK}" text-anchor="middle">{vn(v, dec)}</text>')
    return _svg(w, h, "".join(out))


def history_svg(points, w=560, h=270, color=C1, band=True, unit="", dec=2, marks=()):
    """Đường lịch sử [(iso, giá trị)] với vùng trung bình ± 1 độ lệch chuẩn (band), ● hiện tại, ▲ cao nhất, ▼ thấp nhất.
    marks: [(iso, ký hiệu, chú thích)] thêm (ví dụ đáy thuế quan 4/2025) nếu có trong khoảng."""
    pts = [(d, v) for d, v in points if v is not None]
    if len(pts) < 2:
        return ""
    left, right, top, bottom = 44, 14, 16, 26
    vals = [v for _, v in pts]
    mu = statistics.fmean(vals)
    sd = statistics.pstdev(vals)
    hi, lo = max(vals + ([mu + sd] if band else [])), min(vals + ([mu - sd] if band else []))
    span = (hi - lo) or 1
    hi, lo = hi + span * 0.08, lo - span * 0.08
    d0, d1 = date.fromisoformat(pts[0][0][:10]), date.fromisoformat(pts[-1][0][:10])
    days = max((d1 - d0).days, 1)
    X = lambda d: left + (date.fromisoformat(d[:10]) - d0).days / days * (w - left - right)  # noqa: E731
    Y = lambda v: top + (hi - v) / (hi - lo) * (h - top - bottom)  # noqa: E731
    out = []
    for k in range(5):  # lưới ngang
        v = lo + (hi - lo) * k / 4
        out.append(f'<line x1="{left}" x2="{w - right}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{LINE}"/>'
                   f'<text x="{left - 5}" y="{Y(v) + 4:.1f}" font-size="10" fill="{MUTE}" text-anchor="end">{vn(v, dec if span < 10 else 0)}</text>')
    for tick, label in time_ticks(d0, d1):
        x = X(tick)
        out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{top}" y2="{h - bottom}" stroke="{LINE}" stroke-dasharray="2 3"/>'
                   f'<text x="{x:.1f}" y="{h - 9}" font-size="11" fill="{MUTE}" text-anchor="middle">{label}</text>')
    if band:
        out.append(f'<rect x="{left}" y="{Y(mu + sd):.1f}" width="{w - left - right}" height="{Y(mu - sd) - Y(mu + sd):.1f}" '
                   f'fill="{color}" opacity="0.08"/>'
                   f'<line x1="{left}" x2="{w - right}" y1="{Y(mu):.1f}" y2="{Y(mu):.1f}" stroke="{color}" stroke-dasharray="5 4" opacity="0.7"/>'
                   f'<text x="{w - right - 2}" y="{Y(mu) - 4:.1f}" font-size="10" fill="{color}" text-anchor="end">TB {vn(mu, dec)}{unit}</text>')
    step = max(1, len(pts) // 400)  # đường 5 năm ~1.200 điểm: lấy thưa cho file nhẹ, vẫn giữ điểm cuối
    line = pts[::step] + ([pts[-1]] if (len(pts) - 1) % step else [])
    out.append('<polyline fill="none" stroke="{}" stroke-width="1.6" points="{}"/>'.format(
        color, " ".join(f"{X(d):.1f},{Y(v):.1f}" for d, v in line)))
    dmax = max(pts, key=lambda p: p[1])
    dmin = min(pts, key=lambda p: p[1])
    for (d, v), sym, dy in ((dmax, "▲", -6), (dmin, "▼", 14)):
        out.append(f'<text x="{X(d):.1f}" y="{Y(v) + dy:.1f}" font-size="11" fill="{MUTE}" text-anchor="middle">{sym} {vn(v, dec)}</text>')
    for d, sym, note in marks:
        hit = next(((dd, vv) for dd, vv in pts if dd[:7] == d[:7]), None)
        if hit:
            out.append(f'<text x="{X(hit[0]):.1f}" y="{Y(hit[1]) + 4:.1f}" font-size="12" fill="{BAD}" text-anchor="middle">{sym}</text>'
                       f'<text x="{X(hit[0]):.1f}" y="{Y(hit[1]) + 18:.1f}" font-size="9" fill="{BAD}" text-anchor="middle">{e(note)}</text>')
    d, v = pts[-1]
    out.append(f'<circle cx="{X(d):.1f}" cy="{Y(v):.1f}" r="4.5" fill="{C2}" stroke="#fff" stroke-width="1.5"/>'
               f'<text x="{X(d) - 6:.1f}" y="{Y(v) - 8:.1f}" font-size="11" font-weight="700" fill="{C2}" text-anchor="end">● {vn(v, dec)}{unit}</text>')
    return _svg(w, h, "".join(out))


def time_ticks(d0, d1):
    """Mốc trục thời gian: đầu mỗi năm khi khoảng từ 2 năm, không thì đầu mỗi 2 tháng ("T3/26")."""
    if (d1 - d0).days >= 730:
        return [(f"{y}-01-01", str(y)) for y in range(d0.year + 1, d1.year + 1)]
    out, y, m = [], d0.year, d0.month + 1
    while True:
        if m > 12:
            y, m = y + 1, m - 12
        if date(y, m, 1) > d1:
            return out
        if m % 2 == 1:
            out.append((f"{y}-{m:02d}-01", f"T{m}/{y % 100:02d}"))
        m += 1


def donut_items(holders, top=MAX_HOLDERS, other="Khác"):
    """Cổ đông -> [(tên, %)] cộng đủ 100%: lấy lần lượt người sở hữu nhiều nhất chừng nào tổng chưa vượt 100%, phần còn lại
    (và phần không rõ chủ) gộp "Khác" như skill ptcb."""
    items, total, seen = [], 0.0, set()
    for h in holders:
        p = float(h.get("pct") or 0)
        key = h["name"].strip().lower()
        if p <= 0 or len(items) >= top or total + p > 100.0001 or key in seen:  # một người nhiều vai trò: tính một lần
            continue
        seen.add(key)
        items.append((h["name"], round(p, 2)))
        total += p
    rest = round(100 - total, 2)
    if rest > 0.005:
        items.append((other, rest))
    return items


def merge_people(holders):
    """Một người ghi nhiều vai trò (con của chủ tịch, em của phó chủ tịch) -> một dòng, vai trò nối bằng '; '."""
    out = {}
    for h in holders:
        key = h["name"].strip().lower()
        if key in out:
            if h.get("role") and h["role"] not in out[key]["role"]:
                out[key]["role"] += "; " + h["role"]
        else:
            out[key] = {**h, "role": h.get("role") or ""}
    return sorted(out.values(), key=lambda h: -h["pct"])


def donut_svg(items, size=250, colors=PALETTE):
    """Biểu đồ tròn rỗng giữa; màu theo thứ tự `colors`, lát "Khác" màu xám."""
    r, sw = size * 0.36, size * 0.17
    c = size / 2
    circ = 2 * math.pi * r
    out, offset = [], 0.0
    for i, (name, p) in enumerate(items):
        color = "#d1d5db" if name == "Khác" else colors[i % len(colors)]
        seg = circ * p / 100
        out.append(f'<circle cx="{c}" cy="{c}" r="{r:.1f}" fill="none" stroke="{color}" stroke-width="{sw:.1f}" '
                   f'stroke-dasharray="{seg:.2f} {circ - seg:.2f}" stroke-dashoffset="{-offset:.2f}" '
                   f'transform="rotate(-90 {c} {c})"/>')
        offset += seg
    out.append(f'<text x="{c}" y="{c + 6}" font-size="20" font-weight="700" fill="{C1}" text-anchor="middle">100%</text>')
    return _svg(size, size, "".join(out))


def radar_svg(axes, size=300, color=C1):
    """Mạng nhện 0–10: axes = [(nhãn, điểm hoặc None)]. Trục thiếu điểm vẽ ở 0 và ghi '–'. Khung rộng 1,6 lần chiều cao để
    nhãn hai bên không bị cắt."""
    n = len(axes)
    width = size * 1.6
    cx, c, R = width / 2, size / 2, size * 0.32
    pt = lambda k, v: (cx + R * v / 10 * math.sin(2 * math.pi * k / n), c - R * v / 10 * math.cos(2 * math.pi * k / n))  # noqa: E731
    out = []
    for ring in (2, 4, 6, 8, 10):
        out.append('<polygon fill="none" stroke="{}" points="{}"/>'.format(
            LINE, " ".join("{:.1f},{:.1f}".format(*pt(k, ring)) for k in range(n))))
    for k, (label, v) in enumerate(axes):
        x, y = pt(k, 10)
        out.append(f'<line x1="{cx}" y1="{c}" x2="{x:.1f}" y2="{y:.1f}" stroke="{LINE}"/>')
        lx, ly = pt(k, 12.6)
        anchor = "middle" if abs(lx - cx) < 8 else "start" if lx > cx else "end"
        out.append(f'<text x="{lx:.1f}" y="{ly:.1f}" font-size="11" fill="{INK}" text-anchor="{anchor}">{e(label)}</text>'
                   f'<text x="{lx:.1f}" y="{ly + 13:.1f}" font-size="11" font-weight="700" fill="{C2}" '
                   f'text-anchor="{anchor}">{vn(v, 1) if v is not None else "–"}</text>')
    out.append('<polygon fill="{}" fill-opacity="0.22" stroke="{}" stroke-width="2" points="{}"/>'.format(
        color, color, " ".join("{:.1f},{:.1f}".format(*pt(k, v or 0)) for k, (_, v) in enumerate(axes))))
    return _svg(round(width), size, "".join(out))


# ---------- Số dẫn xuất ----------
def multiples(hist):
    """[(iso, giá trị)] -> (trung bình, độ lệch chuẩn, thấp nhất, cao nhất) của các giá trị dương, hoặc None khi < 120 phiên."""
    xs = [v for _, v in hist if v and v > 0]
    if len(xs) < 120:
        return None
    return statistics.fmean(xs), statistics.pstdev(xs), min(xs), max(xs)


def scenario_multiples(stats, peer, now):
    """Bội số cho 3 kịch bản từ (TB 5 năm, độ lệch chuẩn, ...) của chính mã, trung vị nhóm ngành và bội số hiện tại.

    Cơ sở = trung bình của TB 5 năm và trung vị ngành: neo cả lịch sử lẫn ngành, vì mã vừa đổi vận (lỗ, giá sập) mà chỉ lấy
    bội số lịch sử của chính nó thì ra giá trị ảo. Tiêu cực = thấp nhất của TB − 1σ, trung vị ngành và bội số hiện tại (bội
    số không hồi lại). Tích cực = cao nhất của TB và trung vị ngành. Không có trung vị ngành: TB ± 1σ."""
    if not stats:
        return None
    mu, sd = stats[0], stats[1]
    floor = mu * 0.1  # TB − 1σ có thể âm khi lịch sử biến động mạnh
    if peer and peer > 0:
        lows = [mu - sd, peer] + ([now] if now and now > 0 else [])
        return {"bear": max(min(lows), floor), "base": (mu + peer) / 2, "bull": max(mu, peer)}
    bear = min(mu - sd, now) if now and now > 0 else mu - sd
    return {"bear": max(bear, floor), "base": mu, "bull": mu + sd}


def valuation(ctx, form):
    """Giá trị tham chiếu = EPS 4 quý × P/E và BVPS × P/B với bội số của scenario_multiples (lịch sử 5 năm VNDirect, trung vị
    nhóm ngành). Trọng số: tài chính 30% P/E + 70% P/B (P/B là thước đo chính của ngân hàng, chứng khoán), còn lại 50/50;
    EPS âm hoặc thiếu lịch sử thì chỉ dùng phần còn lại. `warn`: giá trị cơ sở chênh giá quá WARN_GAP%, thường là thị trường
    đang định giá rủi ro mà số quá khứ chưa có."""
    hist = ctx.get("hist") or {}
    pe_s, pb_s = multiples(hist.get("pe") or []), multiples(hist.get("pb") or [])
    eps, bvps, price = ctx.get("eps"), ctx.get("bvps"), ctx.get("price")
    pe_m = scenario_multiples(pe_s, ctx.get("peer_pe"), ctx.get("pe")) if eps and eps > 0 else None
    pb_m = scenario_multiples(pb_s, ctx.get("peer_pb"), ctx.get("pb")) if bvps and bvps > 0 else None
    if not pe_m and not pb_m:
        return None
    w_pe = (0.3 if form in FINANCIAL_FORMS else 0.5) if pe_m and pb_m else 1.0 if pe_m else 0.0
    cases = {}
    for name in ("bear", "base", "bull"):
        by_pe = eps * pe_m[name] if pe_m else None
        by_pb = bvps * pb_m[name] if pb_m else None
        cases[name] = {"pe_mult": pe_m[name] if pe_m else None, "pb_mult": pb_m[name] if pb_m else None,
                       "by_pe": by_pe, "by_pb": by_pb, "value": w_pe * (by_pe or 0) + (1 - w_pe) * (by_pb or 0)}
    base = cases["base"]["value"]
    gap = (base / price - 1) * 100 if price and base else None
    return {"w_pe": w_pe, "pe": pe_s, "pb": pb_s, "cases": cases, "base": base, "gap": gap,
            "warn": gap is not None and abs(gap) > WARN_GAP,
            "implied_pe": base / eps if eps and eps > 0 else None, "implied_pb": base / bvps if bvps and bvps > 0 else None}


def dividend_yield(dividends, price, today):
    """Tổng cổ tức tiền có ngày GDKHQ trong 365 ngày qua / giá (%)."""
    if not price:
        return None
    since = (today - timedelta(days=365)).isoformat()
    total = sum(d["amount"] for d in dividends if str(d.get("ex_date"))[:10] >= since)
    return total / price * 100 if total else 0.0


def next_check(last_iso):
    """Kỳ BCTC tới và hạn công bố hợp nhất ước tính: '2026-09-30' -> ('Q4/2026', '14/02/2027')."""
    d = date.fromisoformat(last_iso[:10])
    month = d.month + 3
    year = d.year + (month - 1) // 12
    month = (month - 1) % 12 + 1
    end = date(year, month, 31 if month in (3, 12) else 30)
    due = end + timedelta(days=CONSOLIDATED_DAYS)
    return f"Q{(month - 1) // 3 + 1}/{year}", due.strftime("%d/%m/%Y")


def change_conditions(rows, frame):
    """(nâng nếu, hạ nếu) cho một khung từ lưới lọc: tiêu chí xấu nhất được cải thiện / tiêu chí tốt nhất xấu đi."""
    mine = [r for r in rows if frame in r["frames"]]
    order = {"flag": 0, "bad": 1, "flat": 2, "good": 3}
    worst = sorted(mine, key=lambda r: (order[r["mark"]], not r["engine"]))
    best = sorted(mine, key=lambda r: (-order[r["mark"]], not r["engine"]))
    up = next((CHANGE_IF[r["name"]][0] for r in worst if r["mark"] in ("flag", "bad", "flat") and r["name"] in CHANGE_IF), None)
    down = next((CHANGE_IF[r["name"]][1] for r in best if r["mark"] in ("good", "flat") and r["name"] in CHANGE_IF), None)
    return up, down


def file_name(data):
    """<MÃ>_Phan_tich_co_ban_<ddmmyyyy> như skill ptcb (ngày giá)."""
    day = (data.get("ctx") or {}).get("price_date") or data.get("generated", "")[:10]
    try:
        stamp = date.fromisoformat(day[:10]).strftime("%d%m%Y")
    except ValueError:
        stamp = datetime.now().strftime("%d%m%Y")
    return f"{data['code']}_Phan_tich_co_ban_{stamp}"


# ---------- Trang ----------
CSS = f"""
:root{{--c1:{C1};--c2:{C2};--ink:{INK};--mute:{MUTE};--line:{LINE};--bg2:#f5f7fa}}
@page{{size:1280px 720px;margin:0}}
*{{box-sizing:border-box}}
html,body{{margin:0;padding:0}}
body{{font-family:{FONT};color:var(--ink);-webkit-print-color-adjust:exact;print-color-adjust:exact}}
.slide{{width:1280px;height:720px;padding:40px 60px 54px;position:relative;overflow:hidden;page-break-after:always;break-after:page}}
.slide:last-child{{page-break-after:auto;break-after:auto}}
.slide::before{{content:"";position:absolute;left:0;top:0;width:100%;height:6px;background:var(--c1)}}
h1{{font-size:28px;color:var(--c1);margin:0 0 4px;line-height:1.2}}
h3{{font-size:16px;color:var(--c1);margin:0 0 6px}}
.sub{{font-size:15px;color:var(--mute);margin:0 0 14px}}
.g2{{display:grid;grid-template-columns:1fr 1fr;gap:26px}}
.g3{{display:grid;grid-template-columns:repeat(3,1fr);gap:18px}}
.g6{{display:grid;grid-template-columns:repeat(6,1fr);gap:12px}}
.kpi{{background:var(--bg2);border-left:4px solid var(--c2);padding:10px 12px}}
.kpi b{{display:block;font-size:22px;color:var(--c1)}}.kpi span{{font-size:12px;color:var(--mute)}}
p,li{{font-size:14px;line-height:1.45}}ul{{margin:4px 0;padding-left:20px}}li{{margin-bottom:4px}}
table{{border-collapse:collapse;width:100%;font-size:12.5px}}
th{{background:var(--c1);color:#fff;text-align:right;padding:5px 7px;font-weight:600}}
th:first-child,td:first-child{{text-align:left}}
td{{padding:4px 7px;border-bottom:1px solid var(--line);text-align:right}}
td.last,th.last{{font-weight:700}}
tr.me td{{background:#fff7e0;font-weight:700}}
.src{{display:block;font-size:11px;color:var(--mute);margin-top:4px}}
.foot{{position:absolute;left:60px;right:60px;bottom:16px;border-top:1px solid var(--line);padding-top:6px;font-size:11px;
color:var(--mute);display:flex;justify-content:space-between}}
.cover{{background:var(--c1);color:#fff}}.cover::before{{background:var(--c2)}}
.cover h1{{color:#fff;font-size:44px;margin-top:40px}}.cover .sub{{color:#dbe4ef;font-size:18px}}
.cover .foot{{color:#c8d3e0;border-color:#36597f}}
.views{{display:flex;gap:14px;margin:26px 0}}
.view{{flex:1;border-radius:6px;padding:12px 14px;background:#fff;color:var(--ink)}}
.view small{{display:block;color:var(--mute);font-size:12px}}.view b{{display:block;font-size:17px;margin-top:4px}}
.tag{{display:inline-block;padding:2px 8px;border-radius:3px;font-size:12px;color:#fff}}
.sw{{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:middle}}
.card{{border:1px solid var(--line);border-radius:6px;padding:12px 14px}}
.big{{font-size:30px;font-weight:700;color:var(--c1)}}
.good{{color:{GOOD}}}.bad{{color:{BAD}}}.muted{{color:var(--mute)}}
.note{{font-size:12px;color:var(--mute)}}.note.bad{{color:{BAD}}}
"""


class _Deck:
    def __init__(self, title, code):
        self.title, self.code, self.pages = title, code, []

    def add(self, body, cls=""):
        n = len(self.pages) + 1
        self.pages.append(f'<section class="slide {cls}">{body}<div class="foot"><span>{e(self.title)} | {e(self.code)}'
                          f'</span><span>{n}</span></div></section>')

    def html(self):
        return (f'<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>{e(self.code)} – Phân tích cơ bản</title>'
                f'<style>{CSS}</style></head><body>{"".join(self.pages)}</body></html>')


def _src(text):
    return f'<span class="src">(Nguồn: {e(text)})</span>'


def _kpi(value, label):
    return f'<div class="kpi"><b>{value}</b><span>{e(label)}</span></div>'


def _view_tag(view):
    return f'<span class="tag" style="background:{VIEW_COLORS.get(view, MUTE)}">{e(view)}</span>'


def render(data):
    """Số của FinancialService.report -> trang HTML hoàn chỉnh (mỗi slide một <section>)."""
    code, ctx, q, years = data["code"], data["ctx"], data["quarters"], data.get("years")
    peers, market, profile, scr = data["peers"], data["market"], data.get("profile") or {}, data["screen"]
    form = data["form"]
    name = profile.get("companyName") or profile.get("vnName") or peers.get("name") or code
    short = profile.get("shortName") or name
    exchange = (peers.get("ticker") or data["ticker"]).split(":")[0]
    group = peers.get("group") or "chưa phân nhóm"
    price, pdate = ctx.get("price"), ctx.get("price_date")
    last_q = q["labels"][-1]
    shares = ctx.get("shares")
    cap = price * shares if price and shares else None
    today = date.fromisoformat(data["generated"][:10])
    dy = dividend_yield(data.get("dividends") or [], price, today)
    val = valuation(ctx, form)
    k, r = q["key"], q["ratios"]
    n = len(q["labels"])
    i = n - 1
    views = scr["views"]
    deck = _Deck(short, code)
    src_fs = f"BCTC hợp nhất {last_q} và các kỳ trước (VNDirect); giá đóng cửa {day_vn(pdate)} (kho StockBoard); tính toán của StockBoard"

    # 1. Bìa
    cover_views = "".join(
        f'<div class="view"><small>{e(v["name"])} ({e(v["span"])})</small><b style="color:{VIEW_COLORS.get(v["view"], INK)}">'
        f'{e(v["view"])}</b></div>' for v in views.values())
    cover_kpis = "".join(f'<div class="view"><small>{e(label)}</small><b style="color:{C1}">{value}</b></div>' for label, value in (
        ("Doanh thu 4 quý (tỷ đồng)", ty(ttm_of(k["revenue"]))), ("LNST cổ đông mẹ 4 quý (tỷ đồng)", ty(ttm_of(k["parent"]))),
        ("EPS 4 quý (đồng)", vn(ctx.get("eps"))), ("BVPS (đồng)", vn(ctx.get("bvps"))),
        ("P/E · P/B", f"{vn(ctx.get('pe'), 2)} · {vn(ctx.get('pb'), 2)}")))
    deck.add(f"""<p class="sub" style="margin-top:8px">BÁO CÁO PHÂN TÍCH CƠ BẢN · {e(exchange)} · {e(group)}</p>
<h1>{e(code)} – {e(name)}</h1>
<p class="sub">Giá {vn(price)} đồng (đóng cửa {day_vn(pdate)}) · Vốn hóa {ty(cap)} tỷ đồng · Dữ liệu BCTC đến {e(last_q)}</p>
<div class="views">{cover_views}</div>
<div class="views" style="margin-top:0">{cover_kpis}</div>
<p class="sub">Điểm StockBoard {vn(data['scores'].get('total'), 1)}/10 · F-Score {_fscore_text(ctx.get('fscore'))} · Lập ngày
{day_vn(data['generated'])} bằng StockBoard (tự động)</p>
<p class="sub" style="font-size:13px;max-width:980px">Quan điểm 3 khung là kết quả lưới lọc từ số liệu công khai, không phải
khuyến nghị mua bán.</p>""", "cover")

    # 2. Tóm tắt đầu tư
    reasons = []
    for v in views.values():
        for why in v["reasons"][:2]:
            if why not in reasons:
                reasons.append(why)
    axes = [("Định giá", data["scores"].get("valuation")), ("Hiệu quả hoạt động", data["scores"].get("efficiency")),
            ("Sức khỏe tài chính", data["scores"].get("health")), ("Sức mạnh giá (RS)", data["scores"].get("rs")),
            ("Sức mạnh dòng tiền", data["scores"].get("flow"))]
    kpis = "".join([
        _kpi(vn(price), f"Giá (đồng), {day_vn(pdate)}"), _kpi(ty(cap), "Vốn hóa (tỷ đồng)"),
        _kpi(vn(ctx.get("pe"), 2), "P/E (giá / EPS 4 quý)"), _kpi(vn(ctx.get("pb"), 2), "P/B (giá / BVPS)"),
        _kpi(pct(ctx.get("roe")), "ROE 4 quý"), _kpi(pct(dy), "Tỷ suất cổ tức tiền 12 tháng"),
    ])
    deck.add(f"""<h1>Tóm tắt: {e(_headline(views))}</h1>
<p class="sub">Số chính tại {e(last_q)}, giá {day_vn(pdate)}</p>
<div class="g6">{kpis}</div>{_src(src_fs + "; cổ tức: VNDirect")}
<div class="g2" style="margin-top:14px">
<div><h3>Luận điểm chính</h3><ul>{"".join(f"<li>{e(x)}</li>" for x in reasons[:6])}</ul>
<p class="note">EPS 4 quý = LNST cổ đông mẹ 4 quý / số cổ phiếu lưu hành; BVPS = vốn chủ cổ đông mẹ / số cổ phiếu.</p>
{_src("lưới lọc của StockBoard theo skill phân tích cơ bản")}</div>
<div style="text-align:center"><h3>Điểm StockBoard {vn(data['scores'].get('total'), 1)}/10</h3>{radar_svg(axes, 300)}
{_src("điểm 0–10 từng trục do StockBoard tự tính, cách tính ở trang Nguồn")}</div></div>""")

    # 3. Tổng quan doanh nghiệp
    charter = k["charter"][i]
    facts = [("Tên", name), ("Mã / sàn", f"{code} / {exchange}"), ("Nhóm ngành", group),
             ("Ngày thành lập", day_vn(profile.get("foundDate")) if profile.get("foundDate") else "–"),
             ("Ngày niêm yết", day_vn(profile.get("listedDate")) if profile.get("listedDate") else "–"),
             ("Vốn góp chủ sở hữu", f"{ty(charter)} tỷ đồng ({last_q})"),
             ("Cổ phiếu lưu hành", f"{vn(shares)} cổ phiếu"),
             ("Nhân viên", vn(profile.get("employees")) if profile.get("employees") else "–"),
             ("Website", profile.get("website") or "–")]
    summary = _shorten(profile.get("vnSummary") or profile.get("summary") or "", 700)
    rv = data.get("ratios_vnd") or {}
    scale_kpis = "".join(_kpi(v, label) for v, label in (
        (ty(ttm_of(k["revenue"])), "Doanh thu 4 quý (tỷ)"), (ty(ttm_of(k["parent"])), "LNST mẹ 4 quý (tỷ)"),
        (ty(k["assets"][i]), "Tổng tài sản (tỷ)"), (ty(k["equity_parent"][i]), "Vốn chủ cổ đông mẹ (tỷ)"),
        (pct(_frac(rv.get("FREEFLOAT"))), "Tự do chuyển nhượng"), (pct(_frac(rv.get("FOREIGN_OWNERSHIP"))), "Sở hữu nước ngoài")))
    deck.add(f"""<h1>Tổng quan: {e(name)}</h1><p class="sub">Hồ sơ doanh nghiệp và quy mô hiện tại</p>
<div class="g2"><div><table>{"".join(f"<tr><td>{e(a)}</td><td>{e(b)}</td></tr>" for a, b in facts)}</table>
{_src("hồ sơ doanh nghiệp VNDirect; số cổ phiếu: VNDirect; vốn góp: BCTC " + last_q)}</div>
<div><h3>Hoạt động chính</h3>{_paragraphs(summary) or '<p class="muted">Nguồn chưa có mô tả hoạt động.</p>'}
{_src("hồ sơ doanh nghiệp VNDirect")}</div></div>
<div class="g2" style="margin-top:14px"><div><h3>Quy mô {e(last_q)}</h3><div class="g3" style="gap:10px">{scale_kpis}</div>
{_src(src_fs + "; tỷ lệ tự do chuyển nhượng, sở hữu nước ngoài: VNDirect")}</div>
<div><h3>Cổ tức tiền gần đây</h3>{_dividend_table(data.get("dividends") or [])}{_src("sự kiện quyền VNDirect; % mệnh giá tính trên 10.000 đồng")}</div></div>""")

    # 4. Cổ đông
    holders = data.get("holders") or []
    if holders:
        items = donut_items(holders)
        rows_html = "".join(
            f'<tr><td><i class="sw" style="background:{"#d1d5db" if nm == "Khác" else PALETTE[j % len(PALETTE)]}"></i>{e(nm)}</td>'
            f'<td>{vn(p, 2)}%</td></tr>' for j, (nm, p) in enumerate(items))
        insiders = merge_people([h for h in holders if (h.get("kind") or "").upper() in ("PERSON", "INDIVIDUAL")])[:8]
        ins_html = "".join(f"<tr><td>{e(h['name'])}</td><td>{e(h['role'])}</td><td>{vn(h['pct'], 2)}%</td>"
                           f"<td>{day_vn(h.get('date'))}</td></tr>" for h in insiders)
        last_date = max((str(h.get("date") or "") for h in holders), default="")
        deck.add(f"""<h1>Cơ cấu sở hữu: {e(_holder_headline(items))}</h1>
<p class="sub">Cổ đông lớn và người nội bộ theo danh sách gần nhất (cập nhật đến {day_vn(last_date)})</p>
<div class="g2"><div style="display:flex;gap:18px;align-items:center">{donut_svg(items, 240)}
<div style="flex:1"><table>{rows_html}<tr><td class="last">Tổng</td><td class="last">100%</td></tr></table></div></div>
<div><h3>Cá nhân sở hữu nhiều nhất</h3>{'<table><tr><th>Tên</th><th>Vai trò</th><th>%</th><th>Ngày</th></tr>' + ins_html + '</table>' if ins_html else '<p class="muted">Nguồn chưa có danh sách cá nhân.</p>'}
</div></div>{_src("danh sách cổ đông VNDirect; phần còn lại và phần không rõ chủ gộp vào Khác cho đủ 100%")}""")

    # 5. Kết quả kinh doanh nhiều năm
    if years and len(years["labels"]) >= 2:
        yk, yr = years["key"], years["ratios"]
        ylab = years["labels"]
        rev = [_b(x) for x in yk["revenue"]]
        par = [_b(x) for x in yk["parent"]]
        margin = yr["net_margin"]
        cagr = _cagr(yk["revenue"])
        deck.add(f"""<h1>Kết quả kinh doanh {ylab[0]}–{ylab[-1]}: {e(_trend_text(yk['revenue'], yk['parent']))}</h1>
<p class="sub">Doanh thu, LNST cổ đông mẹ và biên lợi nhuận ròng theo năm tài chính{(" · doanh thu tăng kép " + pct(cagr, 1) + "/năm") if cagr is not None else ""}</p>
<div class="g2"><div>{bar_line_svg(ylab, rev, yr["gross_margin"] if form == "NON_FINANCE" else None, "Doanh thu (tỷ đồng)", "Biên gộp")}
{_src("BCTC năm (VNDirect); biên gộp = LN gộp / doanh thu thuần")}</div>
<div>{bar_line_svg(ylab, par, margin, "LNST cổ đông mẹ (tỷ đồng)", "Biên ròng", color="#2f6fa8")}
{_src("BCTC năm (VNDirect); biên ròng = LNST mẹ / doanh thu")}</div></div>
{_period_table(ylab, [("Doanh thu (tỷ)", yk["revenue"], "ty"), ("Lợi nhuận gộp (tỷ)", yk["gross"], "ty"),
                      ("LNTT (tỷ)", yk["pretax"], "ty"), ("LNST cổ đông mẹ (tỷ)", yk["parent"], "ty"),
                      ("Tăng trưởng LNST mẹ", yr["parent_yoy"], "s"), ("ROE", yr["roe"], "%")])}
<p class="note">{"Ngân hàng: doanh thu là tổng thu nhập hoạt động. " if form == "BANK" else ""}Năm gần nhất có thể chưa kiểm toán nếu nguồn đã có số năm.</p>""")

    # 6. Kết quả quý
    show = range(max(0, n - 8), n)
    labs = [q["labels"][j] for j in show]
    rq = [_b(k["revenue"][j]) for j in show]
    pq = [_b(k["parent"][j]) for j in show]
    yoy = r["parent_yoy"][i]
    pick = lambda xs: [xs[j] for j in show]  # noqa: E731
    costs = [(abs(a) if a is not None else 0) + (abs(b) if b is not None else 0) if a is not None or b is not None else None
             for a, b in zip(pick(k["selling"]), pick(k["admin"]))]
    quarter_rows = ([("Lợi nhuận gộp (tỷ)", pick(k["gross"]), "ty"), ("Chi phí bán hàng + quản lý (tỷ)", costs, "ty")]
                    if form == "NON_FINANCE" else [("Thu nhập lãi thuần (tỷ)", pick(k["nii"]), "ty")])
    quarter_rows += [("Lợi nhuận thuần hoạt động (tỷ)", pick(k["op_profit"]), "ty"), ("LNTT (tỷ)", pick(k["pretax"]), "ty"),
                     ("LNST cổ đông mẹ (tỷ)", pick(k["parent"]), "ty")]
    deck.add(f"""<h1>{e(last_q)}: LNST mẹ {ty(k['parent'][i], 0)} tỷ đồng, {pct(yoy, 1, True) if yoy is not None else 'không so được'} so với cùng kỳ</h1>
<p class="sub">8 quý gần nhất · doanh thu {pct(r['revenue_yoy'][i], 1, True)} so với cùng kỳ</p>
<div class="g2"><div>{bar_line_svg(labs, rq, [r['gross_margin'][j] for j in show] if form == 'NON_FINANCE' else None, "Doanh thu quý (tỷ đồng)", "Biên gộp")}
{_src("BCTC quý (VNDirect)")}</div>
<div>{bar_line_svg(labs, pq, [r['parent_yoy'][j] for j in show], "LNST mẹ quý (tỷ đồng)", "Tăng trưởng cùng kỳ", color="#2f6fa8")}
{_src("BCTC quý (VNDirect); tăng trưởng = quý này / cùng quý năm trước − 1, nền lỗ thì để trống")}</div></div>
{_period_table(labs, quarter_rows)}""")

    # 7. Cân đối & dòng tiền
    cf_years = years if years and len(years["labels"]) >= 2 else None
    if cf_years:
        cl = cf_years["labels"]
        cfo = [_b(x) for x in cf_years["key"]["cfo"]]
        net = [_b(x) for x in cf_years["key"]["net"]]
        cf_chart = grouped_bars_svg(cl, [("Dòng tiền kinh doanh", C1, cfo), ("LNST", C2, net)], h=250)
        ck = cf_years["key"]
        cf_table = _period_table(cl, [("Dòng tiền kinh doanh", ck["cfo"], "ty"), ("Mua sắm tài sản cố định", ck["capex"], "ty"),
                                      ("Dòng tiền đầu tư", ck["cfi"], "ty"), ("Dòng tiền tài chính", ck["cff"], "ty"),
                                      ("Cổ tức đã trả", ck["dividends_paid"], "ty")])
    else:
        cf_chart = cf_table = ""
    bs_rows = [("Tổng tài sản", ty(k["assets"][i])), ("Nợ phải trả", ty(k["liabilities"][i])),
               ("Vốn chủ sở hữu", ty(k["equity"][i])), ("Trong đó cổ đông mẹ", ty(k["equity_parent"][i])),
               ("Tiền và tương đương tiền", ty(k["cash"][i])), ("Đầu tư tài chính ngắn hạn", ty(k["st_invest"][i]))]
    if form == "NON_FINANCE":
        bs_rows += [("Nợ vay ngắn + dài hạn", ty(k["debt"][i])), ("Hàng tồn kho", ty(k["inventory"][i])),
                    ("Phải thu ngắn hạn", ty(k["receivables"][i])), ("Người mua trả trước", ty(k["prepaid"][i]))]
    elif form == "BANK":
        bs_rows += [("Cho vay khách hàng", ty(k["loans"][i])), ("Tiền gửi khách hàng", ty(k["deposits"][i]))]
    lev = (f"Nợ vay / vốn chủ {vn(r['debt_equity'][i], 2)} lần · thanh toán hiện hành {vn(r['current_ratio'][i], 2)} lần"
           if form == "NON_FINANCE" else f"Nợ phải trả / tổng tài sản {pct(_ratio(k['liabilities'][i], k['assets'][i]))}")
    deck.add(f"""<h1>Cân đối và dòng tiền: {e(_cash_headline(r['cfo_net'][i]))}</h1>
<p class="sub">{e(lev)} · dòng tiền kinh doanh / LNST 4 quý {vn(r['cfo_net'][i], 2)} lần</p>
<div class="g2"><div><h3>Bảng cân đối {e(last_q)} (tỷ đồng)</h3><table>{"".join(f"<tr><td>{e(a)}</td><td>{b}</td></tr>" for a, b in bs_rows if b != "–")}</table>
{_src("BCTC " + last_q + " (VNDirect)")}</div>
<div><h3>Dòng tiền kinh doanh so với LNST theo năm (tỷ đồng)</h3>{cf_chart or '<p class="muted">Chưa có số năm.</p>'}
{_src("BCTC năm (VNDirect)")}</div></div>
{cf_table}""")

    # 8. Chỉ số tài chính
    deck.add(f"""<h1>Chỉ số tài chính: ROE {pct(r['roe'][i])}, biên ròng {pct(r['net_margin'][i])} quý gần nhất</h1>
<p class="sub">Tự tính từ BCTC; ROE, ROA tính trên 4 quý và vốn bình quân đầu – cuối kỳ</p>
{_ratio_table(q, years, form)}
{_src(src_fs)}
{_checks_note(data.get("checks") or [])}""")

    # 9. Ngành & cạnh tranh
    plist = peers.get("peers") or []
    if plist:
        # Dòng của chính mã dùng số tự tính (cùng số với tiêu đề và các trang trước), không dùng số TradingView của kho:
        # skill ptcb yêu cầu một chỉ tiêu chỉ có một giá trị trong cả báo cáo.
        k4 = q["key"]
        rev4 = ttm_of(k4["revenue"])
        mine = {"symbol": code, "cap": cap, "pe": ctx.get("pe"), "pb": ctx.get("pb"), "roe": ctx.get("roe"), "roa": ctx.get("roa"),
                "gm": _ratio(ttm_of(k4["gross"]), rev4) if form not in FINANCIAL_FORMS else None,
                "nm": _ratio(ttm_of(k4["parent"]), rev4)}
        chosen = [p for p in plist if p["symbol"] != code][:MAX_PEERS - 1]
        table = [mine] + chosen
        rows_html = "".join(
            f'<tr class="{"me" if p["symbol"] == code else ""}"><td>{e(p["symbol"])}</td><td>{ty(p["cap"])}</td>'
            f'<td>{vn(p["pe"], 1)}</td><td>{vn(p["pb"], 2)}</td><td>{pct(p["roe"])}</td><td>{pct(p["roa"])}</td>'
            f'<td>{pct(p["gm"])}</td><td>{pct(p["nm"])}</td></tr>' for p in table if p)
        med = (f'<tr><td class="last">Trung vị nhóm ({len(plist)} mã)</td><td></td><td class="last">{vn(peers.get("peer_pe"), 1)}</td>'
               f'<td class="last">{vn(peers.get("peer_pb"), 2)}</td><td class="last">{pct(peers.get("peer_roe"))}</td>'
               f'<td class="last">{pct(peers.get("peer_roa"))}</td><td class="last">{pct(peers.get("peer_gm"))}</td><td></td></tr>')
        deck.add(f"""<h1>Nhóm {e(group)}: {e(_peer_headline(ctx, peers))}</h1>
<p class="sub">So sánh với các mã cùng nhóm ngành trong StockBoard, xếp theo vốn hóa</p>
<table><tr><th>Mã</th><th>Vốn hóa (tỷ)</th><th>P/E</th><th>P/B</th><th>ROE</th><th>ROA</th><th>Biên gộp</th><th>Biên ròng</th></tr>
{rows_html}{med}</table>
{_src("dòng " + code + ": tự tính từ BCTC " + last_q + " (4 quý) và giá " + day_vn(pdate) + "; các mã khác và trung vị: TradingView (kho StockBoard, cập nhật mỗi ngày), cách tính có thể khác một chút")}
<h3 style="margin-top:12px">ROE và biên lợi nhuận ròng (%)</h3>
{grouped_bars_svg([p["symbol"] for p in table if p], [("ROE", C1, [p["roe"] for p in table if p]), ("Biên ròng", C2, [p["nm"] for p in table if p])], w=1160, h=230, dec=1)}""")

    # 10. Định giá P/E, P/B
    hist = ctx.get("hist") or {}
    marks = (("2025-04", "×", "đáy thuế quan 4/2025"),)
    pe_chart = history_svg(hist.get("pe") or [], w=560, h=250, marks=marks) if hist.get("pe") else ""
    pb_chart = history_svg(hist.get("pb") or [], w=560, h=250, color="#2f6fa8", marks=marks) if hist.get("pb") else ""
    deck.add(f"""<h1>Định giá: {e(_valuation_headline(ctx, val))}</h1>
<p class="sub">P/E, P/B hằng ngày 5 năm (VNDirect) với vùng trung bình ± 1 độ lệch chuẩn; ● hiện tại, ▲ cao nhất, ▼ thấp nhất</p>
<div class="g2"><div><h3>P/E</h3>{pe_chart or '<p class="muted">Chưa có lịch sử P/E.</p>'}{_src("VNDirect, P/E theo EPS 4 quý của nguồn")}</div>
<div><h3>P/B</h3>{pb_chart or '<p class="muted">Chưa có lịch sử P/B.</p>'}{_src("VNDirect, P/B theo vốn chủ của nguồn")}</div></div>
{_valuation_table(val, ctx)}""")

    # 11. Giá & sức mạnh
    closes = market.get("closes") or []
    year_pts = [(datetime.fromtimestamp(t, timezone.utc).date().isoformat(), c) for t, c in closes[-250:]]
    if len(year_pts) >= 20:
        hi52, lo52 = max(c for _, c in year_pts), min(c for _, c in year_pts)
        pos = (price - lo52) / (hi52 - lo52) * 100 if price and hi52 > lo52 else None
        deck.add(f"""<h1>Giá: {e(_price_headline(price, hi52, lo52))}</h1>
<p class="sub">Giá đóng cửa điều chỉnh 250 phiên · vùng 52 tuần {vn(lo52)} – {vn(hi52)} đồng · đang ở {pct(pos, 0)} của vùng</p>
<div class="g2"><div>{history_svg(year_pts, w=560, h=420, band=False, dec=0)}{_src("kho nến ngày StockBoard (giá điều chỉnh cổ tức, VNDirect)")}</div>
<div><div class="g2" style="gap:12px">{_kpi(_rank(ctx.get("rs_pct")), "Hạng sức mạnh giá (RS) / 100")}
{_kpi(_rank(ctx.get("cmf_pct")), "Hạng dòng tiền 20 phiên / 100")}{_kpi(vn(ctx.get("cmf"), 3), "CMF 20 phiên (−1 đến 1)")}
{_kpi(pct(_ret(closes, 63), 1, True), "Thay đổi giá 3 tháng")}
{_kpi(pct(_ret(closes, 249), 1, True), "Thay đổi giá 12 tháng")}{_kpi(ty(_avg_value(market.get("bars") or []), 1), "Giá trị giao dịch bình quân 20 phiên (tỷ)")}</div>
<ul style="margin-top:12px"><li>RS: mức tăng giá 3–6–9–12 tháng (trọng số 40–20–20–20%) xếp hạng trong toàn thị trường, mã thanh khoản từ 1 tỷ đồng/phiên.</li>
<li>CMF: giá trị giao dịch × vị trí giá đóng cửa trong biên độ ngày, cộng 20 phiên, chia tổng giá trị.</li>
<li>Khung ngắn hạn của lưới lọc dùng hai số này; trung và dài hạn dựa vào cơ bản.</li></ul>
{_src("tính toán của StockBoard từ kho nến ngày")}</div></div>""")

    # 12. Lưới lọc
    grid = "".join(
        f'<tr><td>{"<b>" if row["engine"] else ""}{e(row["name"])}{"</b> (động cơ)" if row["engine"] else ""}</td>'
        f'<td>{e(row["now"] or "–")}</td><td>{e(row["past"] or "–")}</td><td>{e(row["peer"] or "–")}</td>'
        f'<td style="text-align:left">{MARK_TEXT[row["mark"]]}</td></tr>' for row in scr["rows"][:12])
    flags = sum(1 for row in scr["rows"] if row["mark"] == "flag")
    deck.add(f"""<h1>Lưới lọc: {len(scr['rows'])} tiêu chí, {flags} cờ đỏ</h1>
<p class="sub">Mỗi tiêu chí so với chính nó trong quá khứ và trung vị nhóm ngành; chỉ số động cơ tính hệ số 2</p>
<table><tr><th>Tiêu chí</th><th>Hiện tại</th><th>Quá khứ</th><th>Trung vị ngành</th><th style="text-align:left">Đánh giá</th></tr>{grid}</table>
{_src(src_fs + "; ngưỡng theo lưới lọc của skill phân tích cơ bản")}""")

    # 13. Triển vọng 3 khung
    nxt, due = next_check(q["dates"][-1])
    cols = []
    for key, v in views.items():
        up, down = change_conditions(scr["rows"], key)
        cols.append(f"""<div class="card"><small class="muted">{e(v['name'])} ({e(v['span'])})</small>
<p style="margin:6px 0">{_view_tag(v['view'])} <span class="note">điểm {v['share'] if v['share'] is not None else '–'}% · {v['count']} tiêu chí</span></p>
<h3>Lý do chính</h3><ul>{"".join(f"<li>{e(x)}</li>" for x in v['reasons']) or "<li>Chưa đủ tiêu chí</li>"}</ul>
<h3>Mốc kiểm tra</h3><p>BCTC {e(nxt)} (hạn hợp nhất khoảng {e(due)})</p>
<h3>Đổi quan điểm nếu</h3><ul>{f"<li>Nâng: {e(up)}</li>" if up else ""}{f"<li>Hạ: {e(down)}</li>" if down else ""}</ul></div>""")
    deck.add(f"""<h1>Quan điểm theo 3 khung thời gian</h1>
<p class="sub">Quan điểm 5 mức từ tỷ lệ điểm lưới lọc; cờ đỏ và chỉ số động cơ xấu hạ quan điểm khung bị ảnh hưởng</p>
<div class="g3">{"".join(cols)}</div>{_src("lưới lọc StockBoard; quan điểm dựa trên dữ liệu công khai và giả định nêu rõ, không phải lời khuyên đầu tư cá nhân")}""")

    # 14. Nguồn & miễn trừ
    deck.add(f"""<h1>Nguồn, cách tính và miễn trừ trách nhiệm</h1>
<div class="g2"><div><h3>Nguồn dữ liệu</h3><ul>
<li>BCTC quý, năm; hồ sơ; cổ đông; cổ tức; số cổ phiếu, Beta; lịch sử P/E, P/B: VNDirect (api-finfo), lấy {day_vn(data['generated'])}.</li>
<li>Giá đóng cửa, RS, dòng tiền: kho nến ngày StockBoard (VNDirect, giá điều chỉnh), phiên {day_vn(pdate)}.</li>
<li>Số của các mã cùng nhóm: TradingView (kho StockBoard).</li></ul>
<h3>Cách tính chính</h3><ul>
<li>EPS 4 quý = LNST cổ đông mẹ 4 quý / số cổ phiếu lưu hành; P/E = giá / EPS; P/B = giá / BVPS.</li>
<li>ROE = LNST mẹ 4 quý / vốn chủ mẹ bình quân (đầu kỳ 4 quý trước, cuối kỳ); ROA tương tự với LNST và tổng tài sản.</li>
<li>Giá trị tham chiếu = {('30% P/E + 70% P/B' if form in FINANCIAL_FORMS else '50% P/E + 50% P/B')}; bội số cơ sở là trung bình của TB 5 năm của chính mã và trung vị nhóm ngành; chưa có dự phóng của công ty chứng khoán.</li>
<li>Điểm 5 trục 0–10: định giá (vị trí P/E, P/B trong 5 năm và so với ngành), hiệu quả (ROE, ROA xếp hạng ngành, biên ròng), sức khỏe (F-Score, nợ vay, thanh toán, dòng tiền), RS, dòng tiền.</li></ul></div>
<div><h3>Miễn trừ trách nhiệm</h3><p>{e(DISCLAIMER)}</p>
{_checks_note(data.get("checks") or [], full=True)}</div></div>""")
    return deck.html()


# ---------- Câu chữ ----------
def _fscore_text(fs):
    return f"{fs['score']}/{fs['max']}" if fs else "–"


def _headline(views):
    order = [v["view"] for v in views.values()]
    return f"ngắn hạn {order[0].lower()}, trung hạn {order[1].lower()}, dài hạn {order[2].lower()}" if len(order) == 3 else "quan điểm"


def _holder_headline(items):
    named = [(n, p) for n, p in items if n != "Khác"]
    if not named:
        return "chưa có cổ đông lớn được công bố"
    top = named[0]
    return f"{top[0]} nắm {vn(top[1], 2)}%, {len(named)} cổ đông lớn nhất nắm {vn(sum(p for _, p in named), 1)}%"


def _trend_text(rev, par):
    r0, r1 = _first_last(rev)
    p0, p1 = _first_last(par)
    a = "doanh thu tăng" if r0 and r1 and r1 > r0 else "doanh thu giảm" if r0 and r1 else "doanh thu"
    b = "lợi nhuận tăng" if p0 and p1 and p1 > p0 else "lợi nhuận giảm" if p0 and p1 else "lợi nhuận"
    return f"{a}, {b} so với đầu giai đoạn"


def _cash_headline(cfo_net):
    if cfo_net is None:
        return "dòng tiền kinh doanh chưa so được với lợi nhuận"
    if cfo_net >= 0.8:
        return "lợi nhuận thu được bằng tiền"
    if cfo_net >= 0:
        return "dòng tiền kinh doanh thấp hơn lợi nhuận"
    return "dòng tiền kinh doanh âm dù có lợi nhuận"


def _peer_headline(ctx, peers):
    bits = []
    if ctx.get("pe") and peers.get("peer_pe"):
        bits.append(f"P/E {vn(ctx['pe'], 1)} so với trung vị {vn(peers['peer_pe'], 1)}")
    if ctx.get("roe") is not None and peers.get("peer_roe") is not None:
        bits.append(f"ROE {pct(ctx['roe'])} so với {pct(peers['peer_roe'])}")
    return ", ".join(bits) or "so sánh với mã cùng nhóm"


def _valuation_headline(ctx, val):
    if not val or not val.get("base"):
        return "chưa đủ lịch sử bội số để tính giá trị tham chiếu"
    gap = val["gap"]
    side = "thấp hơn" if gap is not None and gap > 0 else "cao hơn"
    return f"giá hiện tại {side} giá trị tham chiếu {vn(val['base'])} đồng {pct(abs(gap) if gap is not None else None, 0)}"


def _price_headline(price, hi, lo):
    if not price:
        return "chưa có giá"
    return f"cách đỉnh 52 tuần {pct((price / hi - 1) * 100, 1)}, cao hơn đáy {pct((price / lo - 1) * 100, 1)}"


def _valuation_table(val, ctx):
    if not val:
        return '<p class="note">Chưa đủ 120 phiên lịch sử P/E hoặc P/B để tính giá trị tham chiếu.</p>'
    rows = []
    names = {"bear": "Tiêu cực (bội số không hồi lại)", "base": "Cơ sở (TB 5 năm và trung vị ngành)",
             "bull": "Tích cực (về mức cao hơn của hai mốc)"}
    for key in ("bear", "base", "bull"):
        c = val["cases"][key]
        rows.append(f'<tr class="{"me" if key == "base" else ""}"><td>{names[key]}</td><td>{vn(c["pe_mult"], 2)}</td>'
                    f'<td>{vn(c["by_pe"])}</td><td>{vn(c["pb_mult"], 2)}</td><td>{vn(c["by_pb"])}</td><td>{vn(c["value"])}</td>'
                    f'<td>{pct((c["value"] / ctx["price"] - 1) * 100, 1, True) if ctx.get("price") else "–"}</td></tr>')
    w = val["w_pe"]
    return (f'<table style="margin-top:8px"><tr><th>Kịch bản</th><th>P/E</th><th>× EPS {vn(ctx.get("eps"))}</th><th>P/B</th>'
            f'<th>× BVPS {vn(ctx.get("bvps"))}</th><th>Giá trị ({vn(w * 100)}% P/E + {vn((1 - w) * 100)}% P/B)</th>'
            f'<th>So với giá</th></tr>{"".join(rows)}</table>'
            f'<p class="note">Tại giá trị cơ sở: P/E {vn(val["implied_pe"], 2)} lần, P/B {vn(val["implied_pb"], 2)} lần. '
            f'Chưa có EPS dự phóng nên dùng EPS 4 quý gần nhất; đây là mốc tham chiếu, không phải giá mục tiêu.</p>'
            + (f'<p class="note bad">Giá trị cơ sở chênh giá hiện tại {pct(abs(val["gap"]), 0)}: thường là thị trường đang định giá '
               f'rủi ro mà số quá khứ chưa phản ánh (lỗ gần đây, sự cố, ngành đổi chu kỳ). Xem lại các quý gần nhất trước khi dùng '
               f'mốc này.</p>' if val.get("warn") else ""))


def _ratio_table(q, years, form):
    rows = [("Biên lợi nhuận gộp", "gross_margin", "%"), ("Biên lợi nhuận ròng", "net_margin", "%"), ("ROE", "roe", "%"),
            ("ROA", "roa", "%"), ("Dòng tiền kinh doanh / LNST", "cfo_net", "x")]
    if form == "NON_FINANCE":
        rows += [("Nợ vay / vốn chủ", "debt_equity", "x"), ("Thanh toán hiện hành", "current_ratio", "x"),
                 ("Lãi vay / EBIT", "interest_cover", "%")]
    if form == "BANK":
        rows += [("Thu nhập lãi thuần / tổng tài sản", "nim_proxy", "%"), ("Cho vay / tiền gửi khách hàng", "ldr", "%")]
    rows += [("Doanh thu cùng kỳ", "revenue_yoy", "s"), ("LNST mẹ cùng kỳ", "parent_yoy", "s")]
    n = len(q["labels"])
    qs = list(range(max(0, n - 5), n))
    heads = [q["labels"][j] for j in qs]
    ys = list(range(len(years["labels"]))) if years else []
    head = "".join(f"<th>{e(x)}</th>" for x in heads) + "".join(f"<th>Năm {e(years['labels'][j])}</th>" for j in ys[-3:])

    def cell(v, unit):
        if unit == "%":
            return pct(v)
        if unit == "s":
            return pct(v, 1, True)
        return vn(v, 2)

    body = []
    for label, key, unit in rows:
        qv = q["ratios"].get(key) or []
        yv = years["ratios"].get(key) if years else []
        if not any(qv[j] is not None for j in qs) and not any(x is not None for x in (yv or [])):
            continue
        cells = "".join(f'<td class="{"last" if j == qs[-1] else ""}">{cell(qv[j], unit)}</td>' for j in qs)
        cells += "".join(f"<td>{cell(yv[j], unit)}</td>" for j in ys[-3:]) if yv else ""
        body.append(f"<tr><td>{e(label)}</td>{cells}</tr>")
    return f"<table><tr><th>Chỉ số</th>{head}</tr>{''.join(body)}</table>"


def _checks_note(checks, full=False):
    if not checks:
        return ('<p class="note">Đối chiếu VNDirect: EPS, BVPS, ROE, ROA tự tính lệch không quá 5%.</p>' if full else "")
    items = "; ".join(f"{c['name']} tự tính {vn(c['mine'], 2)} so với VNDirect {vn(c['vnd'], 2)} (lệch {vn(c['diff'], 1)}%)"
                      for c in checks)
    return (f'<p class="note">Đối chiếu VNDirect: {e(items)}. Nguyên nhân thường gặp: VNDirect lấy vốn bình quân 5 quý, '
            f'số cổ phiếu bình quân, hoặc LNST tổng thay vì của cổ đông mẹ.</p>')


def _paragraphs(text):
    parts = [p.strip() for p in text.replace("\r", "").split("\n") if p.strip()]
    return "".join(f"<p>{e(p)}</p>" for p in parts[:5])


def _shorten(text, limit):
    text = " ".join(html.unescape(str(text)).replace("<br>", "\n").split(" "))
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut + "…"


def ttm_of(xs, span=4):
    vals = xs[-span:]
    return sum(vals) if len(vals) == span and all(v is not None for v in vals) else None


def _frac(x):
    return x * 100 if isinstance(x, (int, float)) else None


def _avg_value(bars, n=20):
    """Giá trị giao dịch bình quân n phiên (đồng) từ nến (t, o, h, l, c, v)."""
    last = bars[-n:]
    return sum(b[4] * b[5] for b in last) / len(last) if last else None


def _period_table(labels, rows):
    """Bảng số theo kỳ: rows = [(nhãn, giá trị theo kỳ, kiểu)], kiểu 'ty' (đồng -> tỷ), '%', 's' (% có dấu)."""
    def cell(v, kind):
        return ty(v) if kind == "ty" else pct(v, 1, True) if kind == "s" else pct(v) if kind == "%" else vn(v, 2)

    head = "".join(f'<th class="{"last" if j == len(labels) - 1 else ""}">{e(x)}</th>' for j, x in enumerate(labels))
    body = "".join(
        f"<tr><td>{e(name)}</td>" + "".join(f'<td class="{"last" if j == len(vals) - 1 else ""}">{cell(v, kind)}</td>'
                                         for j, v in enumerate(vals)) + "</tr>"
        for name, vals, kind in rows if any(v is not None for v in vals))
    return f'<table style="margin-top:10px"><tr><th></th>{head}</tr>{body}</table>' if body else ""


def _dividend_table(dividends, top=6):
    if not dividends:
        return '<p class="muted">Chưa có lần trả cổ tức tiền nào trong dữ liệu nguồn.</p>'
    rows = "".join(f"<tr><td>{day_vn(d['ex_date'])}</td><td>{vn(d['amount'])}</td><td>{pct(d['amount'] / 100, 0)}</td></tr>"
                   for d in dividends[:top])
    return f"<table><tr><th>Ngày GDKHQ</th><th>Đồng/cổ phiếu</th><th>% mệnh giá</th></tr>{rows}</table>"


def _b(x):
    return None if x is None else x / 1e9


def _ratio(a, b):
    return a / b * 100 if a is not None and b else None


def _first_last(xs):
    vals = [x for x in xs if x is not None]
    return (vals[0], vals[-1]) if len(vals) >= 2 else (None, None)


def _cagr(xs):
    a, b = _first_last(xs)
    m = len([x for x in xs if x is not None]) - 1
    if not a or not b or a <= 0 or b <= 0 or m < 1:
        return None
    return ((b / a) ** (1 / m) - 1) * 100


def _rank(p):
    return "–" if p is None else vn(p * 100)


def _ret(closes, k):
    if len(closes) <= k or not closes[-1 - k][1]:
        return None
    return (closes[-1][1] / closes[-1 - k][1] - 1) * 100
