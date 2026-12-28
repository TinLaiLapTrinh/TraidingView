"""BCTC 5 quý gần nhất (tab Tài chính của thanh thông tin) và số liệu cho báo cáo doanh nghiệp (services/company_report.py).

Phần đầu file chỉ tính (test ở tests/test_financials.py); FinancialService ở cuối gọi VNDirect qua history.py và đọc kho.

Quy ước (theo skill ptcb, "tự tính trước, tra cứu để đối chiếu"):
- Tiền theo đồng; EPS, BVPS theo đồng/cổ phiếu; tỷ lệ theo %.
- Lợi nhuận dùng LNST của cổ đông công ty mẹ (dòng 23000). EPS 4 quý = tổng LNST mẹ 4 quý / số cổ phiếu lưu hành hiện tại
  (VNDirect OUTSTANDING_SHARES); BVPS = (vốn chủ sở hữu − lợi ích cổ đông không kiểm soát) / số cổ phiếu.
- ROE = LNST mẹ 4 quý / vốn chủ mẹ bình quân (đầu kỳ là 4 quý trước, cuối kỳ là quý đang xét); ROA tương tự với LNST và tổng tài sản.
- Số tự tính được đối chiếu với VNDirect (EPS_TR, BVPS_CR, ROAE_TR_AVG5Q, ROAA_TR_AVG5Q): lệch quá CHECK_TOLERANCE thì ghi vào
  `checks` để giao diện nói rõ (mỗi nguồn tính một kiểu: số cổ phiếu bình quân hay cuối kỳ, LNST tổng hay của cổ đông mẹ).
- Mã dòng BCTC đối chiếu quan hệ cộng trừ ngày 27/12/2026 với PNJ (doanh nghiệp thường), VCB (ngân hàng), SSI (chứng khoán):
  21001 − 22100 = 23100; 13000 + 14000 = 12700. Ngân hàng không có doanh thu thuần: "doanh thu" là tổng thu nhập hoạt động (421701).
"""

import logging
import math
import statistics
import unicodedata
from datetime import datetime, timedelta, timezone

from .history import HistoryError

log = logging.getLogger(__name__)

QUARTERS_SHOWN = 5  # người dùng yêu cầu 27/12/2026: tổng quan BCTC 5 quý gần nhất
QUARTERS_FETCHED = 9  # 5 quý hiện + 4 quý trước để có tăng trưởng cùng kỳ và tổng 4 quý cho cả 5 quý
YEARS_SHOWN = 5
CHECK_TOLERANCE = 0.05  # lệch quá 5% so với VNDirect thì ghi chú (ngưỡng của skill ptcb)
HISTORY_YEARS = 5  # lịch sử P/E, P/B dùng cho điểm Định giá và dải định giá của báo cáo
PROFILE_RATIOS = ("OUTSTANDING_SHARES", "MARKETCAP", "BETA", "EPS_TR", "BVPS_CR", "ROAE_TR_AVG5Q", "ROAA_TR_AVG5Q",
                  "PRICE_TO_EARNINGS", "PRICE_TO_BOOK", "FREEFLOAT", "FOREIGN_OWNERSHIP", "DIVIDEND_YIELD")

KIND_NAMES = {"INCOME": "Kết quả kinh doanh", "BALANCESHEET": "Cân đối kế toán", "CASHFLOW": "Lưu chuyển tiền tệ"}
FORM_NAMES = {"NON_FINANCE": "Doanh nghiệp", "BANK": "Ngân hàng", "SECURITIES": "Chứng khoán", "INSURANCE": "Bảo hiểm"}

# Chỉ tiêu chính: (loại báo cáo, các mã dòng theo thứ tự ưu tiên). Mã đầu tiên có số thì dùng mã đó.
KEYS = {
    "revenue": ("INCOME", (21001, 421701, 21000)),  # doanh thu thuần; ngân hàng: tổng thu nhập hoạt động
    "cogs": ("INCOME", (22100,)),
    "gross": ("INCOME", (23100,)),
    "selling": ("INCOME", (22110,)),
    "admin": ("INCOME", (22200,)),
    "fin_income": ("INCOME", (21500,)),
    "fin_expense": ("INCOME", (22500,)),
    "interest": ("INCOME", (22510, 22509)),
    "op_profit": ("INCOME", (23110, 88888)),  # ngân hàng: lợi nhuận trước dự phòng
    "provision": ("INCOME", (422900,)),
    "nii": ("INCOME", (421900,)),
    "pretax": ("INCOME", (23800,)),
    "net": ("INCOME", (23003,)),
    "parent": ("INCOME", (23000, 23003)),
    "eps": ("INCOME", (23001,)),
    "assets": ("BALANCESHEET", (12700,)),
    "liabilities": ("BALANCESHEET", (13000,)),
    "equity": ("BALANCESHEET", (14000,)),
    "minority": ("BALANCESHEET", (14240, 15000)),
    "cash": ("BALANCESHEET", (11100,)),
    "st_invest": ("BALANCESHEET", (11200,)),
    "receivables": ("BALANCESHEET", (11300,)),
    "inventory": ("BALANCESHEET", (11400,)),
    "current_assets": ("BALANCESHEET", (11000,)),
    "current_liab": ("BALANCESHEET", (13100,)),
    "st_debt": ("BALANCESHEET", (13110,)),
    "lt_debt": ("BALANCESHEET", (13340,)),
    "prepaid": ("BALANCESHEET", (13130,)),  # người mua trả tiền trước ngắn hạn
    "charter": ("BALANCESHEET", (14110,)),  # vốn góp của chủ sở hữu
    "loans": ("BALANCESHEET", (412000,)),  # ngân hàng: cho vay khách hàng
    "deposits": ("BALANCESHEET", (413300,)),  # ngân hàng: tiền gửi của khách hàng
    "cfo": ("CASHFLOW", (32000,)),
    "capex": ("CASHFLOW", (32100,)),
    "cfi": ("CASHFLOW", (33000,)),
    "cff": ("CASHFLOW", (34000,)),
    "dividends_paid": ("CASHFLOW", (33600,)),
    "issue_cash": ("CASHFLOW", (33100,)),  # tiền thu từ phát hành cổ phiếu: tách phát hành lấy tiền với cổ phiếu thưởng
}
# Mẫu ngân hàng, bảo hiểm đặt mã khác cho dòng lưu chuyển tiền: dò theo tên (đã bỏ dấu, chữ thường)
NAME_KEYS = {
    "cfo": "luu chuyen tien thuan tu hoat dong kinh doanh",
    "cfi": "luu chuyen tien thuan tu hoat dong dau tu",
    "cff": "luu chuyen tien thuan tu hoat dong tai chinh",
}
FLOW_KEYS = {k for k, (kind, _) in KEYS.items() if kind != "BALANCESHEET"}  # cộng dồn 4 quý; còn lại là số dư cuối kỳ


def plain(text):
    """Bỏ dấu, chữ thường, gộp khoảng trắng: "Lưu chuyển  tiền" -> "luu chuyen tien"."""
    t = unicodedata.normalize("NFD", str(text or "")).replace("đ", "d").replace("Đ", "D")
    return " ".join("".join(c for c in t if unicodedata.category(c) != "Mn").lower().split())


def period_label(iso, annual=False):
    """'2026-09-30' -> 'Q3/2026' (quý theo tháng kết thúc kỳ); năm -> '2026'."""
    y, m = int(iso[:4]), int(iso[5:7])
    return str(y) if annual else f"Q{(m - 1) // 3 + 1}/{y}"


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def _div(a, b):
    return a / b if a is not None and b not in (None, 0) else None


def _sum(xs):
    return sum(xs) if xs and all(x is not None for x in xs) else None


# ---------- Bảng BCTC ----------
def build_tables(models, rows, dates):
    """Các dòng mẫu (history.financial_models) + số (history.financial_rows) -> {form, kinds: {kind: {model, lines}}}.

    dates: ngày kết thúc kỳ, cũ -> mới. Mỗi loại báo cáo có thể có vài mẫu (ngân hàng 101 và 111): chọn mẫu có nhiều dòng có số nhất
    ở kỳ mới nhất. lines: [{item, name, level, values (theo dates)}], bỏ dòng không có số ở kỳ nào."""
    values = {}
    for r in rows:
        v = _num(r.get("value"))
        if v is not None:
            values[(r["model"], r["item"], r["date"])] = v
    templates = {}
    for m in models:
        templates.setdefault(m["kind"], {}).setdefault(m["model"], []).append(m)
    latest = dates[-1] if dates else None
    out, forms = {}, []
    for kind, by_model in templates.items():
        def filled(model):
            return sum(1 for it in by_model[model] if values.get((model, it["item"], latest)) not in (None, 0))

        model = max(by_model, key=lambda mt: (filled(mt), -mt))
        if not filled(model):
            continue
        lines, seen = [], set()
        for it in sorted(by_model[model], key=lambda x: x["order"]):
            if it["item"] in seen:
                continue
            seen.add(it["item"])
            vals = [values.get((model, it["item"], d)) for d in dates]
            if any(v not in (None, 0) for v in vals):
                lines.append({"item": it["item"], "name": it["name"], "level": it["level"], "values": vals})
        out[kind] = {"model": model, "lines": lines}
        forms.append(by_model[model][0].get("form") or "")
    form = next((f for f in forms if f and f != "ALL_FORMS"), "NON_FINANCE")
    return {"form": form, "kinds": out}


def key_series(tables, n):
    """{chỉ tiêu: [giá trị theo kỳ]} từ bảng đã dựng (KEYS, rồi NAME_KEYS dò theo tên)."""
    index = {}
    for kind, t in tables["kinds"].items():
        for line in t["lines"]:
            index.setdefault((kind, line["item"]), line["values"])
    out = {}
    for key, (kind, items) in KEYS.items():
        vals = next((index[(kind, i)] for i in items if (kind, i) in index and any(v is not None for v in index[(kind, i)])), None)
        if vals is None and key in NAME_KEYS and kind in tables["kinds"]:
            hits = [ln for ln in tables["kinds"][kind]["lines"] if plain(ln["name"]).startswith(NAME_KEYS[key])]
            if hits:
                vals = min(hits, key=lambda ln: len(ln["name"]))["values"]
        out[key] = list(vals) if vals else [None] * n
    out["equity_parent"] = [e - (m or 0) if e is not None else None for e, m in zip(out["equity"], out["minority"])]
    out["debt"] = [(a or 0) + (b or 0) if a is not None or b is not None else None for a, b in zip(out["st_debt"], out["lt_debt"])]
    return out


def ttm(xs, i, span=4):
    """Tổng `span` kỳ tới kỳ i (span=1 với số năm)."""
    return _sum(xs[i - span + 1: i + 1]) if i - span + 1 >= 0 else None


def avg_balance(xs, i, span=4):
    """Bình quân đầu kỳ (span kỳ trước) và cuối kỳ; thiếu đầu kỳ thì lấy cuối kỳ."""
    end = xs[i]
    begin = xs[i - span] if i - span >= 0 else None
    return (begin + end) / 2 if begin is not None and end is not None else end


def growth(cur, base):
    """% thay đổi; nền âm hoặc 0 thì không có nghĩa (lỗ sang lãi): None."""
    return (cur / base - 1) * 100 if cur is not None and base is not None and base > 0 else None


def ratio_series(k, n, span=4):
    """Tỷ lệ theo kỳ (%, lần) từ key_series: biên, ROE/ROA 4 quý, đòn bẩy, thanh khoản, dòng tiền / lợi nhuận, tăng trưởng."""
    r = {name: [None] * n for name in (
        "gross_margin", "net_margin", "roe", "roa", "debt_equity", "current_ratio", "cfo_net", "revenue_yoy", "parent_yoy",
        "eps_ttm_growth", "interest_cover", "op_share", "cogs_yoy", "working_yoy", "nim_proxy", "ldr")}
    for i in range(n):
        gross_t = ttm(k["gross"], i, span)
        par_t, net_t = ttm(k["parent"], i, span), ttm(k["net"], i, span)
        r["gross_margin"][i] = _pct(_div(k["gross"][i], k["revenue"][i]))
        r["net_margin"][i] = _pct(_div(k["parent"][i], k["revenue"][i]))
        r["roe"][i] = _pct(_div(par_t, avg_balance(k["equity_parent"], i, span)))
        r["roa"][i] = _pct(_div(net_t, avg_balance(k["assets"], i, span)))
        r["debt_equity"][i] = _div(k["debt"][i], k["equity"][i])
        r["current_ratio"][i] = _div(k["current_assets"][i], k["current_liab"][i])
        r["cfo_net"][i] = _div(ttm(k["cfo"], i, span), net_t) if net_t and net_t > 0 else None
        if i - span >= 0:
            r["revenue_yoy"][i] = growth(k["revenue"][i], k["revenue"][i - span])
            r["parent_yoy"][i] = growth(k["parent"][i], k["parent"][i - span])
            r["cogs_yoy"][i] = growth(_abs(k["cogs"][i]), _abs(k["cogs"][i - span]))
            work = _plus(k["receivables"][i], k["inventory"][i])
            work0 = _plus(k["receivables"][i - span], k["inventory"][i - span])
            r["working_yoy"][i] = growth(work, work0)
            r["eps_ttm_growth"][i] = growth(par_t, ttm(k["parent"], i - span, span))
        pre_t, int_t = ttm(k["pretax"], i, span), ttm(k["interest"], i, span)
        if pre_t is not None and int_t:
            ebit = pre_t + abs(int_t)
            r["interest_cover"][i] = _pct(abs(int_t) / ebit) if ebit > 0 else None  # lãi vay / EBIT, %
        core = None
        if gross_t is not None:
            core = gross_t - abs(ttm(k["selling"], i, span) or 0) - abs(ttm(k["admin"], i, span) or 0)
        r["op_share"][i] = _pct(_div(core, pre_t)) if pre_t and pre_t > 0 else None  # LN kinh doanh chính / LNTT
        r["nim_proxy"][i] = _pct(_div(ttm(k["nii"], i, span), avg_balance(k["assets"], i, span)))  # ngân hàng: thu nhập lãi thuần / tổng TS
        r["ldr"][i] = _pct(_div(k["loans"][i], k["deposits"][i]))
    return r


def _pct(v):
    return v * 100 if v is not None else None


def _abs(v):
    return abs(v) if v is not None else None


def _plus(a, b):
    return (a or 0) + (b or 0) if a is not None or b is not None else None


def f_score(k, i, span=4):
    """Piotroski F-Score trên số 4 quý (kỳ i so với cùng kỳ năm trước): {score, max, items: [{name, ok}]}. Tiêu chí thiếu số (ngân
    hàng không có biên gộp, tài sản ngắn hạn) thì bỏ, `max` giảm theo."""
    j = i - span
    if j < span - 1:
        return None
    roa_i, roa_j = _div(ttm(k["net"], i, span), avg_balance(k["assets"], i, span)), _div(ttm(k["net"], j, span), avg_balance(k["assets"], j, span))
    cfo_i, net_i = ttm(k["cfo"], i, span), ttm(k["net"], i, span)
    lev_i, lev_j = _div(k["lt_debt"][i], k["assets"][i]), _div(k["lt_debt"][j], k["assets"][j])
    cr_i, cr_j = _div(k["current_assets"][i], k["current_liab"][i]), _div(k["current_assets"][j], k["current_liab"][j])
    gm_i, gm_j = _div(ttm(k["gross"], i, span), ttm(k["revenue"], i, span)), _div(ttm(k["gross"], j, span), ttm(k["revenue"], j, span))
    at_i, at_j = _div(ttm(k["revenue"], i, span), k["assets"][i]), _div(ttm(k["revenue"], j, span), k["assets"][j])
    sh_i, sh_j = k["charter"][i], k["charter"][j]

    def test(a, b, fn):
        return None if a is None or b is None else bool(fn(a, b))

    items = [
        ("ROA dương", None if roa_i is None else roa_i > 0),
        ("Dòng tiền kinh doanh dương", None if cfo_i is None else cfo_i > 0),
        ("ROA cao hơn cùng kỳ", test(roa_i, roa_j, lambda a, b: a > b)),
        ("Dòng tiền kinh doanh lớn hơn LNST", test(cfo_i, net_i, lambda a, b: a > b)),
        ("Nợ dài hạn / tổng tài sản giảm", test(lev_i, lev_j, lambda a, b: a <= b)),
        ("Thanh toán hiện hành tăng", test(cr_i, cr_j, lambda a, b: a > b)),
        ("Không phát hành thêm cổ phiếu", test(sh_i, sh_j, lambda a, b: a <= b * 1.001)),
        ("Biên lợi nhuận gộp tăng", test(gm_i, gm_j, lambda a, b: a > b)),
        ("Vòng quay tài sản tăng", test(at_i, at_j, lambda a, b: a > b)),
    ]
    known = [(n, ok) for n, ok in items if ok is not None]
    if len(known) < 5:
        return None
    return {"score": sum(1 for _, ok in known if ok), "max": len(known), "items": [{"name": n, "ok": ok} for n, ok in items]}


# ---------- Điểm 5 trục (0–10) ----------
def percentile_of(value, population):
    """Tỷ lệ (0–1) số trong population nhỏ hơn value (bằng nhau tính nửa)."""
    pop = [p for p in population if p is not None]
    if value is None or not pop:
        return None
    below = sum(1 for p in pop if p < value)
    same = sum(1 for p in pop if p == value)
    return (below + 0.5 * same) / len(pop)


def clip10(v):
    return None if v is None else max(0.0, min(10.0, v))


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def axis_scores(ctx):
    """Năm trục 0–10 và điểm chung (trung bình các trục có số). ctx: số đã tính sẵn (xem FinancialService._context).

    - Định giá: P/E, P/B hiện tại so với chính nó 5 năm (vị trí trong dải lịch sử, càng thấp càng cao điểm) và so với trung vị nhóm ngành.
    - Hiệu quả hoạt động: ROE, ROA so với các mã cùng nhóm ngành (thứ hạng), biên lợi nhuận ròng 4 quý so với cùng kỳ.
    - Sức khỏe tài chính: F-Score, nợ vay / vốn chủ, thanh toán hiện hành, dòng tiền kinh doanh / LNST.
    - Sức mạnh RS: thứ hạng mức tăng giá 3–6–9–12 tháng (trọng số 40–20–20–20%) trong toàn thị trường, kiểu RS Rating.
    - Sức mạnh dòng tiền: thứ hạng dòng tiền Chaikin 20 phiên và mức tăng giá trị giao dịch 5 phiên so với 20 phiên."""
    det = {}
    # Định giá
    parts = []
    if ctx.get("pe") is not None and ctx["pe"] > 0 and ctx.get("pe_hist"):
        p = percentile_of(ctx["pe"], [x for x in ctx["pe_hist"] if x > 0])
        if p is not None:
            parts.append(10 * (1 - p))
            det["pe_hist_pct"] = round(p * 100)
    if ctx.get("pb") is not None and ctx["pb"] > 0 and ctx.get("pb_hist"):
        p = percentile_of(ctx["pb"], [x for x in ctx["pb_hist"] if x > 0])
        if p is not None:
            parts.append(10 * (1 - p))
            det["pb_hist_pct"] = round(p * 100)
    for key in ("pe", "pb"):
        med = ctx.get(f"peer_{key}")
        if ctx.get(key) and ctx[key] > 0 and med and med > 0:
            parts.append(clip10(10 * (1.5 - ctx[key] / med)))  # bằng 0,5 lần trung vị ngành: 10 điểm; 1,5 lần: 0 điểm
    valuation = _mean(parts)
    # Hiệu quả hoạt động
    parts = []
    for key in ("roe", "roa"):
        p = percentile_of(ctx.get(key), ctx.get(f"peer_{key}s") or [])
        if p is not None and len(ctx.get(f"peer_{key}s") or []) >= 4:
            parts.append(10 * p)
        elif ctx.get(key) is not None:  # nhóm ít mã: thang tuyệt đối (ROE 25%, ROA 12% là 10 điểm)
            parts.append(clip10(ctx[key] / (2.5 if key == "roe" else 1.2)))
    if ctx.get("margin_now") is not None and ctx.get("margin_before") is not None:
        diff = ctx["margin_now"] - ctx["margin_before"]
        parts.append(clip10(5 + diff * 2.5))  # mỗi điểm % biên ròng cải thiện +2,5 điểm, kẹp 0–10
    efficiency = _mean(parts)
    # Sức khỏe tài chính
    parts = []
    fs = ctx.get("fscore")
    if fs:
        parts.append(10 * fs["score"] / fs["max"])
    if ctx.get("debt_equity") is not None and ctx.get("form") == "NON_FINANCE":
        parts.append(clip10(10 * (1.5 - ctx["debt_equity"]) / 1.5))  # không vay: 10 điểm; nợ vay gấp 1,5 lần vốn chủ: 0 điểm
    if ctx.get("current_ratio") is not None:
        parts.append(clip10((ctx["current_ratio"] - 0.8) / 1.2 * 10))  # 0,8 lần: 0 điểm; 2 lần: 10 điểm
    if ctx.get("cfo_net") is not None:
        parts.append(clip10(ctx["cfo_net"] * 10))  # dòng tiền kinh doanh bằng LNST: 10 điểm
    health = _mean(parts)
    rs = clip10(10 * ctx["rs_pct"]) if ctx.get("rs_pct") is not None else None
    flow = None
    if ctx.get("cmf_pct") is not None:
        flow = clip10(10 * (0.6 * ctx["cmf_pct"] + 0.4 * (ctx.get("value_pct") if ctx.get("value_pct") is not None else ctx["cmf_pct"])))
    axes = {"valuation": valuation, "efficiency": efficiency, "health": health, "rs": rs, "flow": flow}
    rounded = {k: (round(v, 1) if v is not None else None) for k, v in axes.items()}
    total = _mean(list(axes.values()))
    return {**rounded, "total": round(total, 1) if total is not None else None, "details": det}


def market_strength(tails, maxt, min_value=1e9):
    """{mã: (điểm RS thô, CMF 20 phiên, giá trị 5 phiên / 20 phiên)} của các mã đủ 250 phiên và thanh khoản bình quân 20 phiên
    >= min_value (đồng), từ đuôi nến của bộ lọc (giá điều chỉnh: % thay đổi không bị cổ tức làm lệch)."""
    out = {}
    for sym, cols in tails.items():
        t, h, l, c, v = cols[0], cols[2], cols[3], cols[4], cols[5]
        n = len(c)
        if n < 252 or maxt is None or t[-1] < maxt - 10 * 86400:
            continue
        values = [c[i] * v[i] for i in range(n - 20, n)]
        if sum(values) / 20 < min_value:
            continue

        def ret(k):
            return c[-1] / c[-1 - k] - 1 if c[-1 - k] else 0.0

        rs = 0.4 * ret(63) + 0.2 * ret(126) + 0.2 * ret(189) + 0.2 * ret(250)
        mf = 0.0
        for i in range(n - 20, n):
            rng = h[i] - l[i]
            if rng > 0:
                mf += c[i] * v[i] * ((c[i] - l[i]) - (h[i] - c[i])) / rng
        total = sum(values)
        cmf = mf / total if total else 0.0
        trend = (sum(values[-5:]) / 5) / (total / 20) if total else 1.0
        out[sym] = (rs, cmf, trend)
    return out


# ---------- Lưới lọc quan điểm (skill ptcb, lớp 1 + chỉ số động cơ theo loại doanh nghiệp) ----------
VIEWS = ("Tích cực", "Tích cực thận trọng", "Trung lập – theo dõi", "Thận trọng – chưa nên giải ngân", "Tiêu cực – tránh")
FRAMES = (("short", "Ngắn hạn", "≤ 3 tháng"), ("mid", "Trung hạn", "3–12 tháng"), ("long", "Dài hạn", "1–3 năm+"))


def view_of(points, weights, red_engine, flags):
    """Quan điểm 5 mức theo cách ra quan điểm của skill ptcb. points: [-1, 0, 1]; weights: hệ số (động cơ = 2)."""
    top = sum(weights)
    if not top:
        return VIEWS[2], None
    share = sum(p * w for p, w in zip(points, weights)) / top
    if flags >= 2 or share < -0.4:
        return VIEWS[4], share
    if flags == 1 or red_engine or share < -0.1:
        return VIEWS[3], share
    if share >= 0.5:
        return VIEWS[0], share
    if share >= 0.2:
        return VIEWS[1], share
    return VIEWS[2], share


def screen(k, r, i, ctx, span=4):
    """Chấm lưới lọc tại kỳ i. Trả {rows: [{name, now, past, peer, mark (good/flat/bad/flag), engine, frames, why}],
    views: {short|mid|long: {view, share, reasons}}, engine}. Tiêu chí thiếu số thì bỏ, không đoán."""
    rows = []
    form = ctx.get("form") or "NON_FINANCE"
    group = plain(ctx.get("group") or "")
    real_estate = group.startswith("bds")
    retail = "ban le" in group
    engine = "roe" if form in ("BANK", "SECURITIES", "INSURANCE") else "prepaid" if real_estate else "gross" if retail else "growth"

    def add(name, now, past, peer, mark, frames, why, key=None):
        if mark is None:
            return
        rows.append({"name": name, "now": now, "past": past, "peer": peer, "mark": mark, "engine": key == engine,
                     "frames": frames, "why": why})

    # 1. Tăng trưởng LNST mẹ quý so với nền 4 quý trước
    g = r["parent_yoy"][i]
    base = [x for x in r["parent_yoy"][max(0, i - 4): i] if x is not None]
    if k["parent"][i] is not None and k["parent"][i] < 0:
        add("Tăng trưởng LNST mẹ (cùng kỳ)", "lỗ", _fmt_avg(base), None, "bad", ("short", "mid"), "Quý gần nhất lỗ", "growth")
    elif g is not None:
        avg = sum(base) / len(base) if base else None
        mark = "good" if g >= 15 and (avg is None or g >= avg - 5) else "bad" if g < 0 and (r["parent_yoy"][i - 1] or 0) < 0 else "flat"
        add("Tăng trưởng LNST mẹ (cùng kỳ)", f"{_v(g, 1, True)}%", _fmt_avg(base), None, mark, ("short", "mid"),
            f"LNST mẹ quý {_v(g, 1, True)}% so với cùng kỳ" + (f", nền 4 quý trước bình quân {_v(avg, 1, True)}%" if avg is not None else ""), "growth")
    # 2. Gãy nhịp tăng trưởng: >= 4 quý liền trên 20% rồi quý mới dưới 20%
    run = r["parent_yoy"][max(0, i - 4): i]
    if len(run) == 4 and all(x is not None and x > 20 for x in run) and g is not None and g < 20:
        add("Gãy nhịp tăng trưởng", f"{_v(g, 1, True)}%", "4 quý > 20%", None, "flag", ("short", "mid"),
            "Đã tăng đều trên 20% 4 quý liền, quý mới rơi dưới ngưỡng")
    # 3. Biên gộp so cùng kỳ
    if form == "NON_FINANCE" and r["gross_margin"][i] is not None and i - span >= 0 and r["gross_margin"][i - span] is not None:
        d = r["gross_margin"][i] - r["gross_margin"][i - span]
        add("Biên lợi nhuận gộp", f"{_v(r['gross_margin'][i], 1)}%", f"{_v(r['gross_margin'][i - span], 1)}% cùng kỳ", _fmt(ctx.get("peer_gm"), "%"),
            "good" if d >= 1 else "bad" if d <= -2 else "flat", ("mid",), f"Biên gộp {_v(d, 1, True)} điểm % so với cùng kỳ", "gross")
    # 4. Giá vốn tăng nhanh hơn doanh thu 2 quý liền
    if form == "NON_FINANCE" and i >= 1 and all(r[x][j] is not None for x in ("cogs_yoy", "revenue_yoy") for j in (i, i - 1)):
        worse = all(r["cogs_yoy"][j] > r["revenue_yoy"][j] + 0.5 for j in (i, i - 1))
        better = r["cogs_yoy"][i] < r["revenue_yoy"][i]
        add("Giá vốn so với doanh thu", f"{_v(r['cogs_yoy'][i], 1, True)}% / {_v(r['revenue_yoy'][i], 1, True)}%", None, None,
            "bad" if worse else "good" if better else "flat", ("mid",), "Giá vốn tăng / doanh thu tăng so với cùng kỳ")
    # 5. Chất lượng lợi nhuận
    if r["op_share"][i] is not None:
        s = r["op_share"][i]
        add("Lợi nhuận kinh doanh chính / LNTT (4 quý)", f"{_v(s, 0)}%", None, None, "good" if s >= 70 else "bad" if s < 50 else "flat",
            ("mid",), "Phần lợi nhuận đến từ hoạt động chính, không phải thu nhập tài chính hay khoản một lần")
    # 6. ROE so với ngành và xu hướng
    if r["roe"][i] is not None:
        peer = ctx.get("peer_roe")
        falling = i >= 3 and all(r["roe"][j] is not None and r["roe"][j - 1] is not None and r["roe"][j] < r["roe"][j - 1] for j in (i, i - 1, i - 2))
        rising = i >= 1 and r["roe"][i - 1] is not None and r["roe"][i] >= r["roe"][i - 1]
        mark = "good" if (peer is None or r["roe"][i] >= peer) and rising else "bad" if peer is not None and r["roe"][i] < peer and falling else "flat"
        add("ROE 4 quý", f"{_v(r['roe'][i], 1)}%", _fmt(r["roe"][i - span] if i - span >= 0 else None, "% cùng kỳ"), _fmt(peer, "%"), mark,
            ("long", "mid"), "ROE so với trung vị nhóm ngành và 3 quý gần nhất", "roe")
    # 7. Dòng tiền kinh doanh / LNST
    if r["cfo_net"][i] is not None:
        c = r["cfo_net"][i]
        add("Dòng tiền kinh doanh / LNST (4 quý)", f"{_v(c, 2)} lần", None, None, "good" if c >= 0.8 else "bad" if c < 0 else "flat", ("mid",),
            "Lợi nhuận có thu được tiền không")
    elif ttm(k["cfo"], i, span) is not None and ttm(k["cfo"], i, span) < 0 and i - span >= 0 and (ttm(k["cfo"], i - span, span) or 0) < 0:
        add("Dòng tiền kinh doanh (4 quý)", "âm", "âm cùng kỳ", None, "bad", ("mid",), "Dòng tiền kinh doanh âm hai năm liền")
    # 8. Phải thu + tồn kho so với doanh thu (bỏ bất động sản, tài chính)
    if form == "NON_FINANCE" and not real_estate and r["working_yoy"][i] is not None and r["revenue_yoy"][i] is not None:
        gap = r["working_yoy"][i] - r["revenue_yoy"][i]
        add("Phải thu + tồn kho so với doanh thu", f"{_v(r['working_yoy'][i], 1, True)}% / {_v(r['revenue_yoy'][i], 1, True)}%", None, None,
            "bad" if gap > 20 else "good" if gap < 0 else "flat", ("mid",), "Tăng nhanh hơn doanh thu là dấu hiệu hàng khó bán, khó thu tiền")
    # 9. Đòn bẩy (doanh nghiệp phi tài chính)
    if form == "NON_FINANCE" and r["debt_equity"][i] is not None:
        de, ic = r["debt_equity"][i], r["interest_cover"][i]
        mark = "flag" if de > 1.5 and ic is not None and ic > 30 else "good" if de < 1 and (ic is None or ic < 20) else "bad" if de > 1.5 else "flat"
        add("Nợ vay / vốn chủ", f"{_v(de, 2)} lần", _fmt(ic, "% lãi vay/EBIT"), None, mark, ("mid", "long"), "Đòn bẩy và gánh nặng lãi vay")
    # 10. Định giá so với lịch sử
    for key, label in (("pe", "P/E"), ("pb", "P/B")):
        hist = [x for x in ctx.get(f"{key}_hist") or [] if x and x > 0]
        now = ctx.get(key)
        if now and now > 0 and len(hist) >= 120:
            mu, sd = statistics.fmean(hist), statistics.pstdev(hist)
            fundamentals_ok = (r["roe"][i] or 0) >= ((r["roe"][i - span] or 0) - 3 if i - span >= 0 else 0)
            mark = "good" if now < mu - sd and fundamentals_ok else "bad" if now > mu + sd else "flat"
            add(f"{label} so với 5 năm", f"{_v(now, 2)}", f"TB {_v(mu, 2)} ± {_v(sd, 2)}", _fmt(ctx.get(f"peer_{key}"), ""), mark, ("short", "long"),
                f"{label} hiện tại so với trung bình ± 1 độ lệch chuẩn của chính nó")
            if key == "pe":
                break  # P/E có ý nghĩa thì không chấm thêm P/B (một tiêu chí định giá)
    # 11. Pha loãng: vốn góp tăng quá 10% trong một năm VÀ có tiền thu từ phát hành. Vốn góp tăng mà không thu tiền là cổ phiếu thưởng,
    # cổ tức bằng cổ phiếu (chuyển từ lợi nhuận giữ lại): số cổ phiếu tăng nhưng giá trị doanh nghiệp không đổi, không tính là pha loãng.
    if i - span >= 0 and k["charter"][i] and k["charter"][i - span]:
        d = (k["charter"][i] / k["charter"][i - span] - 1) * 100
        raised = ttm(k["issue_cash"], i, span) or 0
        paid_in = raised > 0.02 * (k["charter"][i] - k["charter"][i - span]) if d > 0 else False
        if d > 10 and paid_in:
            add("Phát hành thêm cổ phiếu", f"vốn góp {_v(d, 1, True)}%", None, None, "bad", ("long",),
                f"Vốn góp tăng {_v(d, 0)}% trong năm, thu {_v(raised / 1e9, 0)} tỷ từ phát hành: EPS bị loãng")
        elif d > 10:
            add("Phát hành thêm cổ phiếu", f"vốn góp {_v(d, 1, True)}%", "không thu tiền", None, "flat", ("long",),
                "Vốn góp tăng nhưng không thu tiền phát hành: nhiều khả năng cổ phiếu thưởng hoặc cổ tức bằng cổ phiếu")
        else:
            add("Phát hành thêm cổ phiếu", f"vốn góp {_v(d, 1, True)}%", None, None, "good" if d <= 0.1 else "flat", ("long",),
                "Không phát hành thêm đáng kể trong 4 quý")
    # Động cơ riêng: bất động sản, ngân hàng
    if real_estate and k["prepaid"][i] is not None and k["inventory"][i]:
        p = k["prepaid"][i] / k["inventory"][i] * 100
        add("Người mua trả trước / tồn kho", f"{_v(p, 0)}%", None, None, "good" if p >= 30 else "bad" if p < 10 else "flat", ("mid",),
            "Trả trước lớn so với tồn kho: hàng đã bán, chờ bàn giao", "prepaid")
    # Kỹ thuật cho khung ngắn: thứ hạng RS và dòng tiền (từ ctx)
    if ctx.get("rs_pct") is not None:
        p = ctx["rs_pct"] * 100
        add("Sức mạnh giá (RS) so với thị trường", f"hạng {_v(p, 0)}/100", None, None, "good" if p >= 70 else "bad" if p < 30 else "flat",
            ("short",), "Mức tăng giá 3–12 tháng xếp hạng trong toàn thị trường")
    views = {}
    for key, name, span_text in FRAMES:
        mine = [x for x in rows if key in x["frames"]]
        points = [{"good": 1, "flat": 0, "bad": -1, "flag": -1}[x["mark"]] for x in mine]
        weights = [2 if x["engine"] else 1 for x in mine]
        flags = sum(1 for x in mine if x["mark"] == "flag")
        red_engine = any(x["engine"] and x["mark"] in ("bad", "flag") for x in mine)
        view, share = view_of(points, weights, red_engine, flags)
        reasons = [x["why"] + (f" ({x['now']})" if x["now"] and x["now"] != "lỗ" and x["now"] not in x["why"] else "")
                   for x in sorted(mine, key=lambda x: (x["mark"] == "flat", not x["engine"]))[:3]]
        views[key] = {"name": name, "span": span_text, "view": view, "share": round(share * 100) if share is not None else None,
                      "reasons": reasons, "count": len(mine)}
    return {"rows": rows, "views": views, "engine": engine}


def _v(x, dec=1, sign=False):
    """Số kiểu Việt Nam cho câu chữ của lưới lọc (giao diện và báo cáo PDF cùng dùng): 1234.5 -> '1.234,5'."""
    s = f"{x:{'+' if sign else ''},.{dec}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _fmt(v, unit):
    return None if v is None else f"{_v(v, 1)}{unit}" if unit.startswith("%") else f"{_v(v, 2)}{(' ' + unit) if unit else ''}"


def _fmt_avg(xs):
    return f"TB {_v(sum(xs) / len(xs), 1, True)}%" if xs else None


# ---------- Gọi nguồn, giữ kết quả ----------
class FinancialService:
    """Tab Tài chính và báo cáo doanh nghiệp. VNDirect giữ kết quả 6 giờ ở history.py; ở đây chỉ ghép và tính."""

    def __init__(self, history, now=None):
        self.history = history
        self._now = now or (lambda: datetime.now(timezone(timedelta(hours=7))))
        self._strength = None  # (khóa đuôi nến, {mã: (rs, cmf, trend)})

    # ----- BCTC -----
    def statements(self, code, annual=False, count=None):
        """{form, dates (cũ -> mới), labels, kinds, key} của `count` kỳ gần nhất."""
        models = self.history.financial_models(code)
        if not models:
            raise LookupError(f"VNDirect chưa có báo cáo tài chính của {code}")
        report = "ANNUAL" if annual else "QUARTER"
        count = count or (YEARS_SHOWN + 1 if annual else QUARTERS_FETCHED)
        bs = sorted({m["model"] for m in models if m["kind"] == "BALANCESHEET"})
        dates = sorted(self.history.fiscal_dates(code, report, count, bs))
        if not dates:
            raise LookupError(f"VNDirect chưa có số liệu BCTC {'năm' if annual else 'quý'} của {code}")
        rows = self.history.financial_rows(code, report, {m["model"] for m in models}, dates)
        tables = build_tables(models, rows, dates)
        return {**tables, "dates": dates, "labels": [period_label(d, annual) for d in dates], "key": key_series(tables, len(dates))}

    def _shares_and_ratios(self, code):
        try:
            return self.history.ratios_cached(code, PROFILE_RATIOS)
        except HistoryError:
            log.warning("Tài chính %s: chưa lấy được chỉ số VNDirect", code, exc_info=True)
            return {}

    def _history_ratios(self, code):
        since = (self._now().date() - timedelta(days=365 * HISTORY_YEARS)).isoformat()
        try:
            h = self.history.ratio_history(code, ("PRICE_TO_EARNINGS", "PRICE_TO_BOOK"), since)
        except HistoryError:
            log.warning("Tài chính %s: chưa lấy được lịch sử P/E, P/B", code, exc_info=True)
            return {"pe": [], "pb": []}
        return {"pe": h.get("PRICE_TO_EARNINGS", []), "pb": h.get("PRICE_TO_BOOK", [])}

    def _market(self, code):
        """(giá đóng cửa kho, ngày, thứ hạng RS, CMF, giá trị) từ đuôi nến của bộ lọc."""
        from flask import current_app

        tails, maxt = current_app.extensions["filter_data"].tails()
        key = (maxt, len(tails))
        if not self._strength or self._strength[0] != key:
            self._strength = (key, market_strength(tails, maxt))
        strength = self._strength[1]
        cols = tails.get(code)
        price = cols[4][-1] if cols else None
        day = datetime.fromtimestamp(cols[0][-1], timezone.utc).date().isoformat() if cols else None
        out = {"price": price, "price_date": day}
        mine = strength.get(code)
        if mine:
            out["rs_pct"] = percentile_of(mine[0], [x[0] for x in strength.values()])
            out["cmf_pct"] = percentile_of(mine[1], [x[1] for x in strength.values()])
            out["value_pct"] = percentile_of(mine[2], [x[2] for x in strength.values()])
            out["cmf"] = round(mine[1], 3)
        out["closes"] = [(int(t), c) for t, c in zip(cols[0], cols[4])] if cols else []
        out["bars"] = list(zip(cols[0], cols[1], cols[2], cols[3], cols[4], cols[5])) if cols else []
        return out

    @staticmethod
    def _peers(code):
        """Nhóm ngành (bảng symbols) và số của các mã cùng nhóm (bảng fundamentals, TradingView): trung vị và danh sách."""
        from sqlalchemy import select

        from .. import db
        from ..models import Fundamental, Symbol

        me = db.session.execute(select(Symbol.group_name, Symbol.name, Symbol.ticker, Symbol.exchange).where(Symbol.symbol == code)
                                .order_by(Symbol.active.desc())).first()
        group = me[0] if me else None
        out = {"group": group, "name": me[1] if me else None, "ticker": me[2] if me else None, "peers": []}
        if not group:
            return out
        rows = db.session.execute(
            select(Symbol.symbol, Symbol.ticker, Fundamental.market_cap, Fundamental.pe, Fundamental.pb, Fundamental.roe, Fundamental.roa,
                   Fundamental.gross_margin, Fundamental.net_margin, Fundamental.debt_to_equity)
            .join(Fundamental, Fundamental.ticker == Symbol.ticker).where(Symbol.group_name == group, Symbol.active.is_(True))).all()
        cols = ("symbol", "ticker", "cap", "pe", "pb", "roe", "roa", "gm", "nm", "de")
        peers = [dict(zip(cols, r)) for r in rows]
        out["peers"] = sorted(peers, key=lambda p: -(p["cap"] or 0))

        def med(key, positive=False):
            xs = [p[key] for p in peers if p[key] is not None and (not positive or p[key] > 0)]
            return statistics.median(xs) if len(xs) >= 3 else None

        out.update(peer_pe=med("pe", True), peer_pb=med("pb", True), peer_roe=med("roe"), peer_roa=med("roa"), peer_gm=med("gm"),
                   peer_roes=[p["roe"] for p in peers if p["roe"] is not None], peer_roas=[p["roa"] for p in peers if p["roa"] is not None])
        return out

    def _context(self, code, st, ratios, span=4):
        """Số dùng chung cho điểm 5 trục và lưới lọc tại kỳ mới nhất."""
        k = st["key"]
        n = len(st["dates"])
        r = ratio_series(k, n, span)
        i = n - 1
        shares = _num(ratios.get("OUTSTANDING_SHARES"))
        market = self._market(code)
        peers = self._peers(code)
        hist = self._history_ratios(code)
        price = market.get("price")
        par_t = ttm(k["parent"], i, span)
        eps = par_t / shares if par_t is not None and shares else None
        bvps = k["equity_parent"][i] / shares if k["equity_parent"][i] is not None and shares else None
        ctx = {
            "form": st["form"], "group": peers["group"], "shares": shares, "price": price, "price_date": market.get("price_date"),
            "eps": eps, "bvps": bvps, "pe": price / eps if price and eps and eps > 0 else None,
            "pb": price / bvps if price and bvps and bvps > 0 else None,
            "pe_hist": [v for _, v in hist["pe"]], "pb_hist": [v for _, v in hist["pb"]], "hist": hist,
            "roe": r["roe"][i], "roa": r["roa"][i], "debt_equity": r["debt_equity"][i], "current_ratio": r["current_ratio"][i],
            "cfo_net": r["cfo_net"][i], "margin_now": _pct(_div(ttm(k["parent"], i, span), ttm(k["revenue"], i, span))),
            "margin_before": _pct(_div(ttm(k["parent"], i - span, span), ttm(k["revenue"], i - span, span))) if i - span >= span - 1 else None,
            "fscore": f_score(k, i, span), **{x: market.get(x) for x in ("rs_pct", "cmf_pct", "value_pct", "cmf")},
            **{x: peers.get(x) for x in ("peer_pe", "peer_pb", "peer_roe", "peer_roa", "peer_gm", "peer_roes", "peer_roas")},
        }
        checks = []
        for name, mine, theirs, scale in (("EPS 4 quý", eps, ratios.get("EPS_TR"), 1), ("BVPS", bvps, ratios.get("BVPS_CR"), 1),
                                          ("ROE", r["roe"][i], ratios.get("ROAE_TR_AVG5Q"), 100), ("ROA", r["roa"][i], ratios.get("ROAA_TR_AVG5Q"), 100)):
            theirs = _num(theirs)
            if mine is not None and theirs:
                theirs *= scale
                diff = abs(mine / theirs - 1)
                if diff > CHECK_TOLERANCE:
                    checks.append({"name": name, "mine": mine, "vnd": theirs, "diff": round(diff * 100, 1)})
        return ctx, r, market, peers, checks

    def panel(self, ticker, annual=False):
        """Số cho tab Tài chính: 5 kỳ gần nhất, bảng đủ ba báo cáo, chỉ số, F-Score, 5 trục điểm, lưới lọc."""
        code = ticker.split(":")[-1]
        st = self.statements(code, annual)
        span = 1 if annual else 4
        ratios = self._shares_and_ratios(code)
        ctx, r, market, peers, checks = self._context(code, st, ratios, span)
        n = len(st["dates"])
        shown = list(range(max(0, n - (YEARS_SHOWN if annual else QUARTERS_SHOWN)), n))
        pick = lambda xs: [xs[j] for j in shown]  # noqa: E731
        tables = {}
        for kind in ("INCOME", "BALANCESHEET", "CASHFLOW"):
            t = st["kinds"].get(kind)
            if not t:
                continue
            lines = []
            for ln in t["lines"]:
                vals = pick(ln["values"])
                if not any(v not in (None, 0) for v in vals):
                    continue
                last, before = ln["values"][-1], ln["values"][-1 - span] if n - 1 - span >= 0 else None
                lines.append({"name": ln["name"], "level": ln["level"], "item": ln["item"], "values": vals,
                              "yoy": growth(last, before) if before and before > 0 and last is not None else None})
            tables[kind] = {"name": KIND_NAMES[kind], "lines": lines}
        k = st["key"]
        i = n - 1
        summary = {
            "shares": ctx["shares"], "eps": ctx["eps"], "bvps": ctx["bvps"], "roe": ctx["roe"], "roa": ctx["roa"],
            "beta": _num(ratios.get("BETA")), "price": ctx["price"], "price_date": ctx["price_date"], "pe": ctx["pe"], "pb": ctx["pb"],
            "market_cap": ctx["price"] * ctx["shares"] if ctx["price"] and ctx["shares"] else _num(ratios.get("MARKETCAP")),
            "free_float": _pct(_num(ratios.get("FREEFLOAT"))), "foreign": _pct(_num(ratios.get("FOREIGN_OWNERSHIP"))),
            "revenue_ttm": ttm(k["revenue"], i, span), "parent_ttm": ttm(k["parent"], i, span),
        }
        return {
            "ticker": ticker, "form": st["form"], "form_name": FORM_NAMES.get(st["form"], st["form"]), "annual": annual,
            "periods": [{"label": st["labels"][j], "date": st["dates"][j]} for j in shown],
            "key": {x: pick(k[x]) for x in ("revenue", "gross", "op_profit", "pretax", "parent", "eps", "assets", "equity", "debt", "cash",
                                             "cfo", "capex", "nii", "loans", "deposits", "inventory", "receivables", "prepaid")},
            "ratios": {x: pick(r[x]) for x in ("gross_margin", "net_margin", "roe", "roa", "debt_equity", "current_ratio", "cfo_net",
                                               "revenue_yoy", "parent_yoy", "interest_cover", "nim_proxy", "ldr")},
            "tables": tables, "summary": summary, "fscore": ctx["fscore"], "scores": axis_scores(ctx),
            "screen": screen(k, r, i, ctx, span), "checks": checks, "group": peers["group"],
            "source": "VNDirect (BCTC, số cổ phiếu, Beta, lịch sử P/E P/B); kho nến StockBoard (giá, RS, dòng tiền); TradingView (số nhóm ngành)",
        }

    def report(self, ticker):
        """Mọi số cho báo cáo doanh nghiệp PDF (services/company_report.py): 9 quý, 5 năm, hồ sơ, cổ đông, nhóm ngành, lịch sử định giá."""
        code = ticker.split(":")[-1]
        st = self.statements(code)
        ratios = self._shares_and_ratios(code)
        ctx, r, market, peers, checks = self._context(code, st, ratios)
        try:
            years = self.statements(code, annual=True)
            years["ratios"] = ratio_series(years["key"], len(years["dates"]), 1)
        except (LookupError, HistoryError):
            years = None
        profile, holders = {}, []
        try:
            profile = self.history.company_profile(code)
        except HistoryError:
            log.warning("Báo cáo %s: chưa lấy được hồ sơ", code, exc_info=True)
        try:
            holders = self.history.shareholders(code)
        except HistoryError:
            log.warning("Báo cáo %s: chưa lấy được cổ đông", code, exc_info=True)
        dividends = []
        try:
            dividends = self.history.cash_dividends(code)
        except HistoryError:
            pass
        n = len(st["dates"])
        return {
            "ticker": ticker, "code": code, "form": st["form"], "form_name": FORM_NAMES.get(st["form"], st["form"]),
            "quarters": {"labels": st["labels"], "dates": st["dates"], "key": st["key"], "ratios": r, "kinds": st["kinds"]},
            "years": years, "ctx": ctx, "market": market, "peers": peers, "checks": checks, "ratios_vnd": ratios,
            "profile": profile, "holders": holders, "dividends": dividends,
            "scores": axis_scores(ctx), "screen": screen(st["key"], r, n - 1, ctx), "generated": self._now().isoformat(timespec="minutes"),
        }
