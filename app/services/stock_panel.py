"""Số liệu cho thanh thông tin bên phải trang biểu đồ: tổng quan một mã, lệnh khớp trong phiên, các mức giá khớp.

File này chỉ tính toán, không gọi mạng. Dữ liệu do history.py (VNDirect: khối ngoại, tự doanh, chỉ số cơ bản, cổ tức)
và dnse.py (lệnh khớp kèm bên chủ động) lấy về; route ghép lại.

Đơn vị: giá và giá trị theo đồng, khối lượng theo cổ phiếu, tỷ lệ theo % (VNDirect trả phân số, nhân 100 ở đây),
thời gian lệnh khớp theo unix mili giây.
"""

from datetime import date, datetime, timedelta

from .dnse import VN_TZ

# ratioCode của VNDirect -> (trường trả về, hệ số). Đối chiếu FPT ngày 24/12/2026 (reportDate từng chỉ số khác nhau:
# định giá theo phiên trước, ROE/ROA/biên lãi theo quý gần nhất, sở hữu theo ngày chốt gần nhất).
PROFILE_RATIOS = {
    "MARKETCAP": ("market_cap", 1),  # đồng
    "PRICE_TO_EARNINGS": ("pe", 1),
    "PRICE_TO_BOOK": ("pb", 1),
    "EPS_TR": ("eps", 1),  # đồng, 4 quý gần nhất
    "BVPS_CR": ("bvps", 1),  # giá trị sổ sách mỗi cổ phiếu, đồng
    "DIVIDEND_YIELD": ("dividend_yield", 100),
    "ROAE_TR_AVG5Q": ("roe", 100),
    "ROAA_TR_AVG5Q": ("roa", 100),
    "NET_MARGIN_TR": ("net_margin", 100),
    "DEBT_TO_EQUITY_AQ": ("debt_to_equity", 1),  # lần
    "OUTSTANDING_SHARES": ("shares_outstanding", 1),
    "FREEFLOAT": ("free_float", 100),
    "FOREIGN_OWNERSHIP": ("foreign_ownership", 100),
    "STATE_OWNERSHIP": ("state_ownership", 100),
    "NMVOLUME_AVG_CR_10D": ("avg_volume_10", 1),  # KL khớp lệnh trung bình 10 phiên tới phiên trước, cổ phiếu
    "NMVOLUME_AVG_CR_20D": ("avg_volume_20", 1),
}
FLOW_DAYS = 20  # số phiên của đồ thị khối ngoại, tự doanh, giá trị giao dịch
DIVIDEND_WINDOW_DAYS = 365  # cổ tức tiền cộng dồn các lần có ngày GDKHQ trong 12 tháng gần nhất

# ---------- Lệnh khớp trong phiên ----------
VALUE_AREA = 0.70  # vùng giá gom 70% khối lượng quanh POC
LARGE_TRADE_FACTOR = 5  # lệnh lớn: KL từ 5 lần KL trung bình mỗi lệnh của phiên trở lên
TAPE_ROWS = 200  # số lệnh khớp gần nhất trả về (và số lệnh lớn gần nhất)
DELTA_STEP = 300  # giây: đường chênh lệch mua - bán lũy kế lấy mỗi 5 phút một điểm
# Khớp lệnh định kỳ (giờ Việt Nam). HOSE: ATO 9:00-9:15 khớp lúc 9:15, DNSE ghi các lệnh ATO trong khoảng một giây sau
# đó (FPT 23/12/2026: 09:15:00.866, 24/12/2026: 09:15:01.095). HOSE, HNX: ATC 14:30-14:45 khớp lúc 14:45; HNX còn phiên
# sau giờ (PLO, 14:45-15:00, khớp ở giá đóng cửa) cũng ghi sau 14:45 nên gộp vào đây. UPCOM khớp liên tục cả ngày.
# Chiều lệnh DNSE ghi cho lệnh khớp định kỳ không có nghĩa bên nào chủ động, nên tách riêng.
ATO_EXCHANGES = {"HOSE"}
ATC_EXCHANGES = {"HOSE", "HNX"}
ATO_AT = (9, 15)
ATO_SLACK_MS = 2000
ATC_AT = (14, 45)


def profile_fields(latest):
    """{ratioCode: giá trị} của VNDirect -> {trường: giá trị đã quy đổi}; thiếu thì None."""
    out = {}
    for code, (field, scale) in PROFILE_RATIOS.items():
        v = latest.get(code)
        out[field] = v * scale if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    return out


def dividend_cash(dividends, today=None, window=DIVIDEND_WINDOW_DAYS):
    """Tổng cổ tức tiền (đồng/cổ phiếu) có ngày GDKHQ trong `window` ngày tới hôm nay; None nếu không có lần nào."""
    today = today or datetime.now(VN_TZ).date()
    since = (today - timedelta(days=window)).isoformat()
    paid = [d["amount"] for d in dividends if since < d["ex_date"] <= today.isoformat()]
    return sum(paid) if paid else None


def overview(ratios, foreign, proprietary, dividends, trading=(), today=None):
    """Ghép tổng quan một mã: chỉ số cơ bản, sở hữu, cổ tức tiền 12 tháng, khối ngoại, tự doanh, giá trị giao dịch theo ngày."""
    profile = profile_fields(ratios)
    profile["dividend_cash"] = dividend_cash(dividends, today)
    profile["institutional_ownership"] = None  # chưa có nguồn công khai
    return {
        "profile": profile,
        "dividends": dividends[:4],
        "foreign": foreign[-FLOW_DAYS:],
        "proprietary": proprietary[-FLOW_DAYS:],
        "trading": list(trading)[-FLOW_DAYS:],
    }


def _vn_ms(day, hm):
    d = date.fromisoformat(day)
    return int(datetime(d.year, d.month, d.day, hm[0], hm[1], tzinfo=VN_TZ).timestamp() * 1000)


def auction_marks(trades, exchange, day):
    """Đánh dấu lệnh khớp định kỳ: list cùng độ dài `trades`, mỗi ô "ATO" | "ATC" | None.

    ATO: lệnh đầu phiên HOSE ghi trước 9:15 + ATO_SLACK_MS, cùng giá với lệnh đầu tiên (giá mở cửa).
    ATC: lệnh HOSE, HNX ghi từ 14:45 trở đi.
    """
    marks = [None] * len(trades)
    if not trades or not day:
        return marks
    if exchange in ATC_EXCHANGES:
        atc = _vn_ms(day, ATC_AT)
        for i, tr in enumerate(trades):
            if tr[0] >= atc:
                marks[i] = "ATC"
    if exchange in ATO_EXCHANGES:
        cut, opening = _vn_ms(day, ATO_AT) + ATO_SLACK_MS, trades[0][1]
        for i, tr in enumerate(trades):
            if tr[0] >= cut or tr[1] != opening:
                break
            marks[i] = "ATO"
    return marks


def value_area(levels, share=VALUE_AREA):
    """(thấp, cao) của vùng giá gom `share` khối lượng, mở dần từ POC sang bên có KL lớn hơn. levels: [(giá, KL)] giá tăng dần."""
    if not levels:
        return None, None
    vols = [v for _, v in levels]
    poc = max(range(len(vols)), key=lambda i: vols[i])
    lo = hi = poc
    acc, target = vols[poc], share * sum(vols)
    while acc < target and (lo > 0 or hi < len(vols) - 1):
        down = vols[lo - 1] if lo > 0 else -1
        up = vols[hi + 1] if hi < len(vols) - 1 else -1
        if up >= down:
            hi += 1
            acc += up
        else:
            lo -= 1
            acc += down
    return levels[lo][0], levels[hi][0]


def _tape_row(tr, mark):
    t, price, qty, _, side = tr
    return {"t": t, "price": price, "volume": qty, "side": None if mark else side, "auction": mark}


def summarize_trades(trades, exchange, day):
    """Lệnh khớp một phiên (cũ -> mới, mỗi lệnh (t_ms, giá, KL, tổng KL, "B"|"S"|None)) -> số liệu cho Sổ lệnh và Mức giá.

    - buy_volume / sell_volume: KL khớp lệnh liên tục do bên mua / bên bán chủ động; auction_volume: KL khớp định kỳ.
    - levels: mỗi bước giá có khớp, giá giảm dần: buy, sell, auction, other (lệnh không rõ chiều), volume, pct (% tổng KL).
    - vwap: giá bình quân theo KL (mọi lệnh); poc: giá khớp nhiều KL nhất; value_area: vùng giá gom 70% KL quanh POC.
    - delta_series: [[unix giây cuối mỗi DELTA_STEP, mua - bán lũy kế]]; tape, large: lệnh gần nhất, mới -> cũ.
    """
    marks = auction_marks(trades, exchange, day)
    buy = sell = auction = other = notional = 0
    per_price = {}
    series = []
    for tr, mark in zip(trades, marks):
        t, price, qty, _, side = tr
        notional += price * qty
        cell = per_price.setdefault(price, {"price": price, "buy": 0, "sell": 0, "auction": 0, "other": 0})
        if mark:
            auction += qty
            cell["auction"] += qty
        elif side == "B":
            buy += qty
            cell["buy"] += qty
        elif side == "S":
            sell += qty
            cell["sell"] += qty
        else:
            other += qty
            cell["other"] += qty
        bucket = (t // 1000 // DELTA_STEP + 1) * DELTA_STEP
        if series and series[-1][0] == bucket:
            series[-1][1] = buy - sell
        else:
            series.append([bucket, buy - sell])
    total = buy + sell + auction + other
    count = len(trades)
    levels = []
    for price in sorted(per_price, reverse=True):
        cell = per_price[price]
        cell["volume"] = cell["buy"] + cell["sell"] + cell["auction"] + cell["other"]
        cell["pct"] = round(cell["volume"] / total * 100, 2) if total else None
        levels.append(cell)
    ascending = [(c["price"], c["volume"]) for c in reversed(levels)]
    low, high = value_area(ascending)
    poc = max(levels, key=lambda c: c["volume"])["price"] if levels else None
    avg = total / count if count else None
    large_from = int(avg * LARGE_TRADE_FACTOR) if avg else None
    rows = list(zip(trades, marks))
    large = [(tr, m) for tr, m in rows if large_from and tr[2] >= large_from]
    return {
        "day": day,
        "count": count,
        "volume": total,
        "avg_volume": round(avg) if avg else None,
        "buy_volume": buy,
        "sell_volume": sell,
        "auction_volume": auction,
        "other_volume": other,
        "delta": buy - sell,
        "delta_series": series,
        "vwap": round(notional / total, 1) if total else None,
        "poc": poc,
        "value_area": [low, high] if levels else None,
        "levels": levels,
        "large_from": large_from,
        "large_count": len(large),
        "tape": [_tape_row(tr, m) for tr, m in reversed(rows[-TAPE_ROWS:])],
        "large": [_tape_row(tr, m) for tr, m in reversed(large[-TAPE_ROWS:])],
    }
