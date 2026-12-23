"""Phân nhóm ngành kiểu công ty chứng khoán (CTCK) cho toàn bộ mã -> cột symbols.group_name.

Cách gán, theo thứ tự ưu tiên:
1. ETF (symbols.type = 'etf') -> nhóm "ETF".
2. Danh sách tay (CURATED): các mã đầu ngành mà CTCK hay xếp riêng (Họ Vin, chứng khoán,
   BĐS khu công nghiệp, đầu tư công, phân bón, cảng biển...). Thứ tự GROUPS quyết định khi
   một mã nằm ở nhiều danh sách (mã chỉ vào nhóm đầu tiên).
3. Phân ngành ICB của VNDirect (cấp 4, rồi cấp 3) -> nhóm tương ứng.
4. Ngành TradingView (bảng fundamentals) cho mã ICB không phủ.
5. Còn lại -> "Khác".

Muốn chuyển một mã sang nhóm khác: thêm mã vào CURATED của nhóm đó rồi chạy
`flask --app run refresh-groups`.
"""

import threading
import time

from sqlalchemy import select

from .. import db
from ..models import Candle, Fundamental, Symbol
from . import store

ICB_URL = "https://api-finfo.vndirect.com.vn/v4/industry_classification"

ETF_GROUP = "ETF"
OTHER_GROUP = "Khác"

# Trang Nhóm ngành (/api/groups).
BOARD_DAYS = 14  # ngày lịch: đủ có 2 phiên gần nhất kể cả khi nghỉ Tết dài
# Nến ngày chỉ đổi khi nạp kho (mỗi ngày một lần), nên giữ kết quả 10 phút: nạp xong chờ tối đa
# chừng ấy là trang có giá mới, mà phần lớn lượt mở trang không phải truy vấn lại.
BOARD_TTL = 600  # giây
PAGE_SIZE = 6  # nhóm mỗi lần tải: đủ phủ màn hình rộng lần đầu (2 cột × 3 hàng), người dùng chọn 23/12/2026
MAX_PAGE = 50  # nhóm tối đa một lần gọi: bấm chip nhóm cuối thì tải dồn một lần (hiện có 40 nhóm)
NO_CAP_WEIGHT = 1e9  # đồng: trọng số của mã thiếu vốn hóa khi tính % bình quân của nhóm


def _s(text):
    return frozenset(text.split())


# (tên nhóm, mã chọn tay, mã ICB cấp 3/4 của VNDirect). Thứ tự = thứ tự hiển thị.
GROUPS = [
    ("Họ Vin", _s("VIC VHM VPL VRE VEF"), ()),
    ("Ngân hàng", _s(
        "VCB BID CTG TCB MBB VPB ACB HDB STB VIB SHB TPB LPB MSB OCB EIB SSB NAB BAB ABB BVB "
        "VAB KLB PGB SGB VBB NVB"
    ), ("8355", "8350")),
    ("Chứng khoán", _s(
        "SSI VND VCI HCM SHS MBS FTS BSI CTS VIX ORS AGR BVS TVS VDS APS EVS PSI IVS TCI WSS "
        "DSE VFS SBS HBS APG BMS TVB AAS ABW CSI DSC PHS VIG TCX VPX"
    ), ()),
    ("Bảo hiểm", _s("BVH BMI PVI MIG PGI BIC PTI VNR ABI BLI PRE"),
     ("8532", "8534", "8536", "8538", "8575", "8530", "8570")),
    ("BĐS_KCN", _s("KBC IDC SZC BCM VGC SIP LHG NTC TIP D2D ITA SNZ SZB SZL"), ()),
    ("BĐS_TM", _s(
        "NVL PDR DXG KDH NLG DIG CEO HDG HDC TCH DXS KHG NTL SCR LDG QCG AGG NBB SJS HQC "
        "CRE FIR NHA TDC VPI HPX DRH API IDJ IJC"
    ), ("8633", "8637", "8630", "8671", "8672", "8673", "8674", "8675", "8676", "8677", "8670")),
    ("Đầu tư công", _s("VCG HHV C4G LCG FCN CII KSB DHA PLC VLB HUT TCD CTI G36"), ()),
    ("Xây dựng", _s("CTD HBC HTN"), ("2357",)),
    ("Thép", _s("HPG HSG NKG TLH POM SMC VGS TVN TIS DTL HMC VCA"), ("1757",)),
    ("Vật liệu xây dựng", _s("HT1 BCC BTS VCS"), ("2353", "2350")),
    ("Dầu khí", _s(
        "GAS PLX BSR PVS PVD OIL PVT PVC PVB PVO PVP PGD PGC PGS CNG PSH TDG"
    ), ("0533", "0537", "0573", "0577", "0530", "0570", "7573")),
    ("Điện", _s("POW NT2 REE GEG PC1 QTP HND PPC VSH CHP SBA TMP SJD GEE"), ("7535", "7537", "7530")),
    ("Nước & Môi trường", _s("BWE TDM DNW"), ("7577", "7575", "2799", "7570")),
    ("Phân bón", _s("DPM DCM BFC LAS DDV SFG VAF NFC PMB PSW PCE PSE HSI"), ()),
    ("Hóa chất", _s("DGC CSV"), ("1353", "1357", "1350")),
    ("Cao su", _s("GVR PHR DPR DRI TRC HRC BRR"), ()),
    ("Nhựa & Bao bì", _s("BMP NTP AAA PLP DAG APH NHH"), ("2723",)),
    ("Cảng biển", _s("GMD VSC SGP PHP DVP CDN TCL PDN"), ()),
    ("Vận tải biển", _s("HAH VOS VTO GSP VIP VNA SKG MVN"), ("2773",)),
    ("Hàng không", _s("HVN VJC ACV SCS NCT SAS AST SGN MAS"), ("5751",)),
    ("Vận tải & Logistics", frozenset(), ("2771", "2775", "2777", "2779", "2770")),
    ("Bán lẻ", _s("MWG FRT DGW PNJ PET"), ("5333", "5337", "5373", "5375", "5377", "5379", "5330", "5370")),
    ("Thủy sản", _s("VHC ANV IDI FMC MPC CMX ACL ABT AAM"), ()),
    ("Mía đường", _s("SBT LSS QNS KTS SLS"), ()),
    ("Thực phẩm & Đồ uống", _s("VNM MSN SAB MCH KDC BHN"), ("3577", "3533", "3535", "3537", "3785", "3530", "3780")),
    ("Nông nghiệp", _s("HAG HNG DBC BAF PAN LTG TAR"), ("3573", "3570")),
    ("Dệt may", _s("TCM TNG MSH VGT STK GIL ADS"), ("3763", "3765")),
    ("Đồ gỗ", _s("PTB GDT TTF ACG"), ("3726",)),
    ("Dược & Y tế", frozenset(), ("4533", "4535", "4537", "4573", "4577", "4530", "4570")),
    ("Công nghệ & Viễn thông", _s("FPT CMG ELC ITD VGI CTR FOX"),
     ("9533", "9535", "9537", "9572", "9574", "9576", "9578", "6535", "6575", "9530", "9570", "6530", "6570")),
    ("Du lịch & Giải trí", frozenset(), ("5752", "5753", "5755", "5757", "5759", "5750")),
    ("Truyền thông & Giáo dục", frozenset(), ("5553", "5555", "5557", "2793", "5550")),
    ("Khoáng sản", frozenset(), ("1771", "1775", "1755", "1753", "1779", "1773", "1777", "1770", "1750")),
    ("Lâm nghiệp & Giấy", frozenset(), ("1733", "1737", "1730")),
    ("Thiết bị điện", _s("GEX"), ("2733", "2737", "2730")),
    ("Ô tô & Phụ tùng", _s("HAX SVC TMT VEA"), ("3353", "3355", "3357", "2753", "3350")),
    ("Hàng tiêu dùng", frozenset(), ("3722", "3724", "3728", "3743", "3745", "3747", "3767", "3720", "3740")),
    ("Công nghiệp & Dịch vụ", frozenset(), ("2727", "2757", "2791", "2797", "2720", "2750", "2790")),
    ("Tài chính khác", frozenset(), ("8771", "8773", "8775", "8777", "8779", "8985", "8770", "8980")),
]

GROUP_NAMES = [g[0] for g in GROUPS] + [ETF_GROUP, OTHER_GROUP]

# Ngành TradingView -> nhóm, cho mã mà ICB của VNDirect không phủ.
_TV_INDUSTRY = {
    "Major Banks": "Ngân hàng",
    "Regional Banks": "Ngân hàng",
    "Investment Banks/Brokers": "Chứng khoán",
    "Real Estate Development": "BĐS_TM",
    "Real Estate Investment Trusts": "BĐS_TM",
    "Homebuilding": "BĐS_TM",
    "Engineering & Construction": "Xây dựng",
    "Construction Materials": "Vật liệu xây dựng",
    "Building Products": "Vật liệu xây dựng",
    "Steel": "Thép",
    "Chemicals: Agricultural": "Phân bón",
    "Marine Shipping": "Vận tải biển",
    "Airlines": "Hàng không",
    "Electric Utilities": "Điện",
    "Alternative Power Generation": "Điện",
    "Water Utilities": "Nước & Môi trường",
    "Environmental Services": "Nước & Môi trường",
    "Gas Distributors": "Dầu khí",
    "Integrated Oil": "Dầu khí",
    "Oil & Gas Production": "Dầu khí",
    "Oil Refining/Marketing": "Dầu khí",
    "Oilfield Services/Equipment": "Dầu khí",
    "Oil & Gas Pipelines": "Dầu khí",
    "Contract Drilling": "Dầu khí",
    "Textiles": "Dệt may",
    "Apparel/Footwear": "Dệt may",
    "Home Furnishings": "Đồ gỗ",
    "Forest Products": "Lâm nghiệp & Giấy",
    "Pulp & Paper": "Lâm nghiệp & Giấy",
    "Containers/Packaging": "Nhựa & Bao bì",
}
_TV_SECTOR = {
    "Finance": "Tài chính khác",
    "Transportation": "Vận tải & Logistics",
    "Retail Trade": "Bán lẻ",
    "Consumer Non-Durables": "Thực phẩm & Đồ uống",
    "Health Technology": "Dược & Y tế",
    "Health Services": "Dược & Y tế",
    "Technology Services": "Công nghệ & Viễn thông",
    "Electronic Technology": "Công nghệ & Viễn thông",
    "Communications": "Công nghệ & Viễn thông",
    "Utilities": "Điện",
    "Process Industries": "Hóa chất",
    "Non-Energy Minerals": "Khoáng sản",
    "Energy Minerals": "Khoáng sản",
    "Producer Manufacturing": "Công nghiệp & Dịch vụ",
    "Industrial Services": "Công nghiệp & Dịch vụ",
    "Commercial Services": "Công nghiệp & Dịch vụ",
    "Distribution Services": "Công nghiệp & Dịch vụ",
    "Consumer Durables": "Hàng tiêu dùng",
    "Consumer Services": "Du lịch & Giải trí",
}


def assign(code, *, kind=None, name=None, icb=(), tv_sector=None, tv_industry=None):
    """Nhóm của một mã. icb: các mã ngành ICB của mã (cấp 4 trước, cấp 3 sau)."""
    if (kind or "").lower() == "etf":
        return ETF_GROUP
    for group, curated, _ in GROUPS:
        if code in curated:
            return group
    # Tên công ty nói rõ ngành (công ty chứng khoán mới niêm yết chưa có trong danh sách tay).
    lowered = (name or "").lower()
    if "chứng khoán" in lowered:
        return "Chứng khoán"
    if lowered.startswith("ngân hàng"):
        return "Ngân hàng"
    for c in icb:
        for name, _, codes in GROUPS:
            if c in codes:
                return name
    if tv_industry in _TV_INDUSTRY:
        return _TV_INDUSTRY[tv_industry]
    if tv_sector in _TV_SECTOR:
        return _TV_SECTOR[tv_sector]
    return OTHER_GROUP


def fetch_icb(history):
    """mã -> [mã ngành ICB cấp 4, cấp 3] từ VNDirect (danh sách mã của mỗi ngành)."""
    out = {}
    for level in ("4", "3"):
        raw = history._get_json(ICB_URL, {"q": f"industryLevel:{level}", "size": 500})
        for row in raw.get("data") or []:
            code = (row.get("industryCode") or "").strip().zfill(4)
            for sym in (row.get("codeList") or "").split(","):
                sym = sym.strip().upper()
                if sym:
                    out.setdefault(sym, []).append(code)
    return out


def refresh_groups(history):
    """Gán group_name cho mọi mã trong symbols. Trả {nhóm: số mã}."""
    icb = fetch_icb(history)
    tv = {
        t: (s, i)
        for t, s, i in db.session.execute(select(Fundamental.ticker, Fundamental.sector, Fundamental.industry))
    }
    counts = {}
    for sym in db.session.scalars(select(Symbol)):
        sector, industry = tv.get(sym.ticker, (None, None))
        group = assign(sym.symbol, kind=sym.type, name=sym.name, icb=icb.get(sym.symbol, ()), tv_sector=sector, tv_industry=industry)
        sym.group_name = group
        if sym.active:
            counts[group] = counts.get(group, 0) + 1
    db.session.commit()
    return counts


def order_key(name):
    """Khóa sắp xếp nhóm theo thứ tự GROUPS (nhóm lạ xếp cuối)."""
    try:
        return GROUP_NAMES.index(name)
    except ValueError:
        return len(GROUP_NAMES)


def build_board():
    """Mọi mã active xếp theo nhóm: {session, total, groups: [{name, ticker, count, members}]}.

    Mỗi mã kèm giá đóng cửa phiên gần nhất trong kho nến (đồng), % so với phiên trước và vốn hóa.
    Trong nhóm, mã xếp theo vốn hóa giảm dần. `ticker` của nhóm là mã chỉ số ngành (NGANH:BDS_TM),
    null với ETF và Khác."""
    from .sector_index import ticker_of  # sector_index import GROUPS của file này

    rows = db.session.execute(
        select(Symbol.ticker, Symbol.symbol, Symbol.exchange, Symbol.name, Symbol.group_name, Fundamental.market_cap)
        .outerjoin(Fundamental, Fundamental.ticker == Symbol.ticker)
        .where(Symbol.active.is_(True))
    ).all()
    session, candles = store.candle_tails(BOARD_DAYS, Candle.time, Candle.close)
    last2 = {}  # symbol -> ((time, close) phiên trước, (time, close) phiên cuối)
    for sym, t, close in candles:
        prev = last2.get(sym)
        last2[sym] = ((prev[1] if prev else None), (t, close))
    out = {}
    for r in rows:
        prev, cur = last2.get(r.symbol, (None, None))
        close = cur[1] if cur else None
        prev_close = prev[1] if prev else None
        out.setdefault(r.group_name or OTHER_GROUP, []).append({
            "ticker": r.ticker,
            "symbol": r.symbol,
            "exchange": r.exchange,
            "name": r.name,
            "close": close,
            "change_pct": round((close / prev_close - 1) * 100, 2) if close and prev_close else None,
            "market_cap": r.market_cap,
            "time": cur[0] if cur else None,
        })
    groups = []
    for name in sorted(out, key=order_key):
        members = sorted(out[name], key=lambda m: (-(m["market_cap"] or 0), m["symbol"]))
        groups.append({"name": name, "ticker": ticker_of(name), "count": len(members),
                       "change_pct": group_change(members), "members": members})
    return {"session": session, "total": sum(g["count"] for g in groups), "groups": groups}


def group_change(members):
    """% bình quân theo vốn hóa của cả nhóm, 2 số lẻ; mã thiếu vốn hóa nặng NO_CAP_WEIGHT; None nếu không mã nào có %."""
    num = den = 0.0
    for m in members:
        if m["change_pct"] is None:
            continue
        w = m["market_cap"] or NO_CAP_WEIGHT
        num += w * m["change_pct"]
        den += w
    return round(num / den, 2) if den else None


def board_page(board, q="", offset=0, limit=PAGE_SIZE):
    """Một trang của build_board(), lọc theo `q` (mã, tên công ty hoặc tên nhóm; không phân biệt hoa thường).

    Nhóm có tên khớp thì giữ đủ mã; nhóm khác chỉ giữ mã khớp, không còn mã nào thì bỏ. Trả {session, total, matched,
    groups_total, offset, next, index, groups}: `index` là mọi nhóm khớp [{name, matched}] để vẽ chip; `groups` là các
    nhóm từ `offset` (`count` vẫn là số mã cả nhóm, `matched` là số mã khớp); `next` là offset trang sau, None khi hết.
    Không sửa `board` (bản đang được GroupBoard giữ)."""
    q = q.strip().lower()
    hits = []
    for g in board["groups"]:
        members = g["members"]
        if q and q not in g["name"].lower():
            members = [m for m in members if q in m["symbol"].lower() or q in (m["name"] or "").lower()]
        if members:
            hits.append({**g, "matched": len(members), "members": members})
    end = offset + limit
    return {
        "session": board["session"],
        "total": board["total"],
        "matched": sum(h["matched"] for h in hits),
        "groups_total": len(hits),
        "offset": offset,
        "next": end if end < len(hits) else None,
        "index": [{"name": h["name"], "matched": h["matched"]} for h in hits],
        "groups": hits[offset:end],
    }


class GroupBoard:
    """Giữ kết quả build_board() trong BOARD_TTL giây."""

    def __init__(self, ttl=BOARD_TTL):
        self._ttl = ttl
        self._lock = threading.Lock()  # giữ cả lúc tính: nhiều tab mở cùng lúc chỉ truy vấn một lần
        self._hit = None  # (hết hạn theo time.monotonic(), dữ liệu)

    def data(self):
        with self._lock:
            now = time.monotonic()
            if self._hit and self._hit[0] > now:
                return self._hit[1]
            built = build_board()
            self._hit = (now + self._ttl, built)
            return built
