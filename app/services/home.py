"""Trang chủ Tổng quan thị trường (/): thế giới, thống kê sàn, bản đồ thị trường, mã kéo đè VN-Index, nhận định theo quy tắc.

Phần đầu file chỉ tính toán (test ở tests/test_home.py), HomeService ở cuối gọi nguồn và giữ kết quả.

Nguồn (đối chiếu phiên 24/12/2026):
- Từng sàn: VNDirect vnmarket_prices. `advances` KHÔNG gồm mã trần, `declines` KHÔNG gồm mã sàn: 41 + 5 = 46 mã tăng, 277 + 11 = 288
  mã giảm, trùng số báo chí. Riêng VN30 nguồn luôn trả trần, sàn bằng 0 nên để trống.
- Từng mã: VNDirect stock_prices theo ngày, một lần gọi đủ ba sàn, có cả phiên đang chạy. Khớp lệnh (nmValue) và thỏa thuận (ptValue)
  tách riêng. Không lấy giá × volume của bảng candles làm giá trị khớp: volume đó gồm cả thỏa thuận.
- Vốn hóa, nhóm ngành: kho của app. Đỉnh 52 tuần, MA: nến ngày giá điều chỉnh trong kho.
- Đỉnh, đáy phiên của VN-Index lấy vnmarket_prices, không lấy nến DNSE (24/12 DNSE ghi đáy 1.571,11, đúng là 1.566,05).

Nhận định là câu chữ ghép từ số liệu theo quy tắc cố định, không gọi AI: nói số liệu cho thấy gì, không khẳng định nguyên nhân.
Đơn vị: giá, giá trị theo đồng; chỉ số theo điểm.
"""

import json
import logging
import os
import threading
import time
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from flask import current_app

from .. import db
from ..models import Fundamental, Symbol
from . import commodities, sector_index, store
from .cache import Refresher
from .history import HistoryError
from .tradingview import TradingViewError

log = logging.getLogger(__name__)
VN_TZ = timezone(timedelta(hours=7))
OPEN_AT, CLOSE_AT = (9, 0), (15, 0)  # giờ giao dịch: trong khoảng này số của hôm nay là tạm tính
HNX_LAST = "2026-12-23"  # phiên cuối của cổ phiếu niêm yết HNX; từ 28/12/2026 giao dịch ở HOSE, HNX-Index ngừng tính
HNX_MOVED = "2026-12-28"
VIN_GROUP = "Họ Vin"  # tên nhóm trong services/groups.py
OTHER = "Khác"

# (vùng, [(tên hiện, mã TradingView, số lẻ)]). Mọi mã đã gọi thử ngày 25/12/2026, đều trả giá.
# Đã thử mà không có số: TVC:SPX, TVC:SHCOMP, TVC:DAX, TVC:TWII, TWSE:TAIEX, ASX:XJO.
WORLD = (
    ("Mỹ", (("Dow Jones", "TVC:DJI", 0), ("S&P 500", "SP:SPX", 0), ("Nasdaq", "NASDAQ:IXIC", 0), ("VIX", "TVC:VIX", 2))),
    ("Châu Á", (("Nikkei 225", "TVC:NI225", 0), ("KOSPI", "TVC:KOSPI", 0), ("Hang Seng", "TVC:HSI", 0),
                ("Thượng Hải", "SSE:000001", 0), ("Singapore", "TVC:STI", 0))),
    ("Châu Âu", (("DAX", "XETR:DAX", 0), ("FTSE 100", "TVC:UKX", 0), ("CAC 40", "TVC:CAC40", 0), ("Euro Stoxx 50", "TVC:SX5E", 0))),
    ("Tiền tệ, hàng hóa", (("USD/VND", "FX_IDC:USDVND", 0), ("DXY", "TVC:DXY", 2), ("Mỹ 10 năm", "TVC:US10Y", 2),
                           ("Vàng", "TVC:GOLD", 0), ("Bitcoin", "BITSTAMP:BTCUSD", 0))),
)
YIELDS = {"TVC:US10Y"}  # lợi suất: đơn vị %, mức đổi hiện theo điểm cơ bản
WORLD_COMMODITIES = (("Dầu Brent", "ICEEUR:BRN1!", 2), ("Dầu WTI", "NYMEX:CL1!", 2))

INDEXES = {"VNINDEX": "VN-Index", "VN30": "VN30", "UPCOM": "UPCoM-Index"}  # đồ thị trong ngày
INDEX_TICKERS = {"VNINDEX": "HOSE:VNINDEX", "VN30": "HOSE:VN30", "UPCOM": "UPCOM:UPCOMINDEX", "HNX": "HNX:HNXINDEX"}

# Toàn thị trường = ba sàn cộng lại (VN30 nằm trong HOSE). Người dùng yêu cầu 29/12/2026: thanh khoản, độ rộng, khối ngoại, tự doanh
# của trang chủ và ảnh bản tin cùng một phạm vi, vì tỷ trọng ngành vốn đã tính trên cả thị trường.
WHOLE = ("VNINDEX", "HNX", "UPCOM")
FLOW_BARS = 10  # phiên trên biểu đồ cột khối ngoại, tự doanh ròng (khối "Nặng đến đâu")
MAP_SIZE = 130  # mã trên bản đồ thị trường: nhiều hơn thì ô nhỏ không đọc được chữ
FLOW_MAP_SIZE = 100  # mã trên bản đồ khối ngoại / tự doanh (cỡ ô theo giá trị ròng): mã ròng lớn nhất
TOP = 10  # mã kéo, mã đè
# Phần lệch giữa tổng điểm ước tính và mức đổi thật của VN-Index được chia cho các mã theo độ lớn điểm của từng mã (người dùng
# yêu cầu 28/12/2026 số mã tác động khớp chỉ số). Lệch quá nửa tổng độ lớn thì không chia (mã nhỏ có thể đổi chiều), giữ số ước
# tính và báo lệch.
IMPACT_FIT_MAX = 0.5
LIST_SIZE = 8
LIST_MIN_VALUE = 1e9  # đồng: mã khớp ít hơn không vào danh sách tăng, giảm mạnh
SURGE_MIN_VALUE = 5e9
DRAW_POOL, DRAW_SHOWN = 50, 15  # 50 mã thanh khoản lớn nhất, hiện 15 mã giảm sâu nhất từ đỉnh
# Ngưỡng VÍ DỤ: vay 50%, mua đúng đỉnh, chỉ giữ một mã; gọi ký quỹ ở 40%: 1 − 0,5/0,6; giải chấp ở 30%: 1 − 0,5/0,7.
CALL_DROP, FORCE_DROP = 100 * (1 - 0.5 / 0.6), 100 * (1 - 0.5 / 0.7)
AVG_SESSIONS = 20
LIQUIDITY_AVG = 5  # phiên: đường bình quân trên đồ thị thanh khoản trong ngày
LIQUIDITY_DAYS = 24  # ngày lịch nến 5 phút tải về: đủ 6 phiên kể cả có kỳ nghỉ dài
CLOSE_DAYS = 400  # ngày lịch nến đóng cửa cho khối "Nặng đến đâu" (đỉnh 52 tuần, MA)
# Khối hết hạn chưa quá chừng này giây thì trả bản cũ và làm mới ngầm; cũ hơn (lâu không ai mở trang) thì chờ nạp mới, để
# không hiện số của nhiều phút trước. Trang tự hỏi lại mỗi 20–60 giây trong phiên nên bản cũ chỉ hiện tới lần hỏi sau.
STALE_GRACE = 600
# Khối làm mới từ chừng này giây trở xuống là số trong phiên (bản đồ 5 s, thống kê sàn, đồ thị trong ngày 20 s, giá từng mã 30 s):
# luôn chờ số mới như trước, không trả bản cũ. Chỉ khối chậm, nặng (Nặng đến đâu, thế giới, định giá...) mới làm mới ngầm.
LIVE_TTL_MAX = 30
# Giây giữa hai lần hỏi nguồn trong giờ giao dịch (người dùng yêu cầu 28/12/2026 lấy số mới nhất có thể): chỉ số các sàn, giá
# từng mã (~1.540 dòng), Basis. Trang hỏi lại cùng nhịp (home.js).
MARKET_TTL, STOCKS_TTL, BASIS_TTL = 10, 15, 30
YEAR_SESSIONS = 250
# Giá phiên này nối bằng % thay đổi (_closes) nên mã đóng cửa đúng bằng đáy cũ ra lệch 1e-12 (HUB 25/12/2026: 9.640,000000000002
# so với đáy 9.640) và bị bỏ sót. Lệch tương đối dưới mức này coi là bằng nhau.
SAME_PRICE = 1e-9
# Phái sinh cho ảnh bản tin: 45 ngày lịch đủ một kỳ đáo hạn (hằng tháng) để cộng khối ngoại từ sau đáo hạn; hiện 20 phiên.
FUTURES_DAYS, FUTURES_SHOWN = 45, 20
VN30_FUTURES, FRONT_MONTH = "VN30F", "VN30F1M"  # mã chung (deriCode) của VNDirect: VN30F1M, VN30F2M, VN30F1Q, VN30F2Q


# ---------- Định dạng số trong câu chữ (kiểu Việt Nam) ----------
def vn(v, digits=0, sign=False):
    text = f"{abs(v):,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    zero = not any(c in "123456789" for c in text)
    return ("−" if v < 0 and not zero else "+" if sign and not zero else "") + text


def bn(v, sign=False):
    """Đồng -> 'x tỷ'."""
    b = v / 1e9
    return vn(b, 0 if abs(b) >= 10 else 1, sign) + " tỷ"


def day_vn(iso, year=False):
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}" if year else f"{d}/{m}"


def _f(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


# ---------- Từng sàn ----------
def floor_row(r):
    """Bản ghi vnmarket_prices -> một dòng thống kê sàn. up / down đã gồm mã trần / sàn."""
    limits = r["code"] != "VN30"
    ceil, floor = int(r.get("ceilingStocks") or 0), int(r.get("floorStocks") or 0)
    return {
        "code": r["code"], "date": r["date"], "time": (r.get("time") or "")[:5],
        "close": _f(r.get("close")), "change": _f(r.get("change")), "pct": _f(r.get("pctChange")),
        "high": _f(r.get("high")), "low": _f(r.get("low")),
        "volume": _f(r.get("nmVolume")) or 0.0,  # cổ phiếu, khớp lệnh
        "match": _f(r.get("nmValue")) or 0.0, "deal": _f(r.get("ptValue")) or 0.0,
        "all_volume": _f(r.get("accumulatedVol")), "all_value": _f(r.get("accumulatedVal")),  # khớp lệnh + thỏa thuận (trang Bảng giá)
        "up": int(r.get("advances") or 0) + ceil, "flat": int(r.get("noChange") or 0), "down": int(r.get("declines") or 0) + floor,
        "ceil": ceil if limits else None, "floor": floor if limits else None,
    }


def traded(row):
    return (row["match"] or 0) > 0


def whole_market(live, session, foreign=None):
    """Cộng ba sàn theo phiên. live: {mã chỉ số: [dòng floor_row có khớp lệnh, mới -> cũ]}.

    Trả {total, volumes}. total: phiên `session` (đồng, cổ phiếu, số mã) kèm phiên liền trước (`prev`) và bình quân KL khớp
    AVG_SESSIONS phiên trước đó (`avg_volume`, None khi chưa đủ phiên). volumes: {ngày: KL khớp cả thị trường}. Chỉ tính phiên VN-Index có
    giao dịch. Mọi so sánh dùng khối lượng, cùng thước đo với đồ thị thanh khoản, để ảnh và trang không có hai con số % khác nhau."""
    foreign = foreign or {}
    by = {}
    for code in WHOLE:
        for x in live.get(code) or []:
            by.setdefault(x["date"], {})[code] = x
    days = sorted((d for d in by if d <= session and "VNINDEX" in by[d]), reverse=True)
    total_of = lambda d, k: sum(x[k] or 0 for x in by[d].values())  # noqa: E731
    exchange = {"VNINDEX": "HOSE", "HNX": "HNX", "UPCOM": "UPCOM"}
    cur = {k: total_of(session, k) for k in ("match", "deal", "volume", "up", "flat", "down", "ceil", "floor")}
    nets = [foreign.get((exchange[c], session)) for c in by[session]]
    volumes = {d: total_of(d, "volume") for d in days}
    past = [volumes[d] for d in days[1: AVG_SESSIONS + 1]]
    prev = days[1] if len(days) > 1 else None
    total = {"date": session, **cur, "exchanges": [exchange[c] for c in WHOLE if c in by[session]],
             "foreign": sum(v for v in nets if v is not None) if any(v is not None for v in nets) else None,
             "prev": {"date": prev, "volume": volumes[prev], "match": total_of(prev, "match")} if prev else None,
             "avg_volume": sum(past) / len(past) if len(past) == AVG_SESSIONS and all(past) else None}
    return {"total": total, "volumes": volumes}


def floors_table(rows, foreign=None):
    """Các dòng vnmarket_prices (mới -> cũ) -> {session, rows, hnx, history, foreign, total, volumes}.

    session: phiên gần nhất VN-Index có khớp lệnh (trước giờ mở cửa, ngày nghỉ: phiên trước đó). Sàn không giao dịch ở phiên này thì
    lấy phiên cuối có giao dịch của nó. HNX: sau HNX_LAST nguồn vẫn trả dòng đứng giá, khối lượng 0; chỉ báo mức chốt, không coi
    là sàn đang chạy."""
    foreign = foreign or {}
    by = {}
    for r in rows:
        by.setdefault(r["code"], []).append(floor_row(r))
    live = {c: [x for x in v if traded(x)] for c, v in by.items()}
    vn_rows = live.get("VNINDEX") or []
    if not vn_rows:
        return None
    session = vn_rows[0]["date"]
    names = {"VNINDEX": ("HOSE", "VN-Index"), "VN30": ("HOSE", "VN30"), "UPCOM": ("UPCOM", "UPCoM-Index"), "HNX": ("HNX", "HNX-Index")}
    out = []
    hnx = None
    for code in ("VNINDEX", "VN30", "HNX", "UPCOM"):
        cur = next((x for x in live.get(code) or [] if x["date"] <= session), None)
        if cur is None:
            continue
        exchange, name = names[code]
        row = {**cur, "exchange": exchange, "name": name, "ticker": INDEX_TICKERS[code],
               "foreign": None if code == "VN30" else foreign.get((exchange, cur["date"]))}
        if code == "HNX" and session > HNX_LAST:
            hnx = {"date": cur["date"], "close": cur["close"], "moved": HNX_MOVED, "ticker": INDEX_TICKERS[code]}
            continue
        out.append(row)
    # Khối ngoại toàn thị trường theo ngày (cũ -> mới), cùng nguồn với cột "Ngoại ròng" từng sàn nên cộng các sàn ra đúng số này.
    return {"session": session, "rows": out, "hnx": hnx, "history": vn_rows, "foreign": sum_by_day(foreign, session), **whole_market(live, session, foreign)}


def sum_by_day(nets, until):
    """{(sàn, ngày): giá trị ròng (đồng)} -> [{date, net}] cộng các sàn, cũ -> mới, tới ngày `until`. Chỉ giữ ngày có số của HOSE: ngày
    mới có UPCoM là HOSE chưa công bố, cộng vào sẽ ra số thiếu. Sàn không có số ngày đó là không có giao dịch (tự doanh UPCoM)."""
    out = {}
    for (floor, day), v in nets.items():
        if v is not None and day <= until and nets.get(("HOSE", day)) is not None:
            out[day] = out.get(day, 0) + v
    return [{"date": d, "net": out[d]} for d in sorted(out)]


def live_state(session, now):
    """{live, label}: phiên đang chạy hay đã xong."""
    today = now.date().isoformat()
    live = session == today and OPEN_AT <= (now.hour, now.minute) < CLOSE_AT
    return {"live": live, "today": session == today}


# ---------- Từng mã ----------
def tone_of(price, ref, ceil, floor):
    if ceil and price >= ceil:
        return "ceil"
    if floor and price <= floor:
        return "floor"
    return "up" if price > ref else "down" if price < ref else "flat"


def _dong(v):
    """Giá VNDirect (nghìn đồng) -> đồng; thiếu hoặc 0 -> None."""
    v = _f(v)
    return v * 1000 if v else None


def stock_rows(prices, info):
    """Bản ghi stock_prices + {mã: (nhóm, tên, vốn hóa)} -> danh sách cổ phiếu. Bỏ ETF, chứng chỉ quỹ. Sàn lấy theo nguồn giá.

    Giá theo đồng; chưa khớp thì open / high / low là None. open, high, low dùng cho dòng tiền phiên đang chạy của tâm lý thị
    trường (market_mood.py) và đầu trang biểu đồ của mã TradingView không có; ceiling, floor chỉ cho đầu trang đó."""
    out = []
    for r in prices:
        if (r.get("type") or "STOCK") != "STOCK":
            continue
        ref, close = _f(r.get("basicPrice")), _f(r.get("close"))
        if not ref or not close:
            continue
        group, name, cap = info.get(r["code"], (None, None, None))
        out.append({
            "symbol": r["code"], "exchange": r.get("floor"), "ticker": f"{r.get('floor')}:{r['code']}",
            "name": name, "group": group or OTHER, "cap": cap,
            "price": close * 1000, "ref": ref * 1000, "pct": (close / ref - 1) * 100,
            "tone": tone_of(close, ref, _f(r.get("ceilingPrice")), _f(r.get("floorPrice"))),
            "volume": _f(r.get("nmVolume")) or 0.0, "match": _f(r.get("nmValue")) or 0.0, "deal": _f(r.get("ptValue")) or 0.0,
            "deal_volume": _f(r.get("ptVolume")) or 0.0,
            "open": _dong(r.get("open")), "high": _dong(r.get("high")), "low": _dong(r.get("low")),
            "ceiling": _dong(r.get("ceilingPrice")), "floor": _dong(r.get("floorPrice")),
        })
    return out


# Bảng giá (/bang-gia, thị trường Việt Nam): cột sắp xếp của trang -> trường của stock_rows. Cùng khóa với SORTABLE của
# tradingview.py để screener.js không phải đổi.
BOARD_SORT = {"symbol": "symbol", "price": "price", "change_pct": "pct", "volume": "volume", "market_cap": "cap"}


def board_page(stocks, sort="market_cap", order="desc", page=1, limit=50, query=None):
    """Một trang Bảng giá từ danh sách cổ phiếu cả ba sàn (stock_rows): lọc theo mã, sắp xếp, chia trang -> {total, items}.

    Dòng cùng dạng screener của TradingView (ticker, symbol, description, price, change_pct, change, volume, market_cap,
    exchange, group, currency) để screener.js và giá realtime dùng như cũ. Giá, thay đổi theo đồng; volume là KL khớp lệnh. Thêm các
    cột bảng điện (31/12/2026): ref, ceiling, floor, high, low (đồng), value (giá trị khớp, đồng); chưa khớp thì high, low là None.
    Ô thiếu số (vốn hóa của mã UPCOM nhỏ TradingView không có) luôn xếp cuối, dù sắp tăng hay giảm."""
    rows = stocks
    if query:
        typed = query.strip().upper()
        rows = [s for s in rows if typed in s["symbol"]]  # như TradingView: chữ gõ nằm trong mã
    key = BOARD_SORT[sort]
    known = sorted((s for s in rows if s.get(key) is not None), key=lambda s: s[key], reverse=order == "desc")
    rows = known + [s for s in rows if s.get(key) is None]
    start = (page - 1) * limit
    items = [{
        "ticker": s["ticker"], "symbol": s["symbol"], "description": s["name"] or "", "exchange": s["exchange"],
        "price": round(s["price"], 2), "change_pct": round(s["pct"], 4), "change": round(s["price"] - s["ref"], 2),
        "volume": s["volume"], "market_cap": s["cap"], "group": s["group"], "currency": "VND",
        "value": s.get("match"), **{k: s.get(k) for k in ("ref", "ceiling", "floor", "high", "low")},
    } for s in rows[start:start + limit]]
    return {"total": len(rows), "items": items}


def impact(stocks, index_close, index_change, top=TOP):
    """Điểm đóng góp vào VN-Index: điểm phiên trước × vốn hóa đầu phiên × % đổi / tổng vốn hóa đầu phiên của HOSE, rồi chia phần lệch
    so với mức đổi thật cho từng mã theo độ lớn điểm (IMPACT_FIT_MAX) để tổng các mã bằng đúng mức đổi của chỉ số.

    Vốn hóa của kho là vốn hóa đầy đủ theo TradingView; HOSE tính chỉ số theo danh sách và số cổ phiếu riêng nên cộng thẳng lệch
    (28/12/2026 10h36: ra +5,06 điểm khi chỉ số +2,42). Trả {up, down, estimate (tổng trước khi chia), actual, gap, gap_ok, fitted,
    total_up, total_down, vin, ex_vin}: up / down là các mã kéo, đè nhiều nhất."""
    prev = index_close - index_change
    hose = [s for s in stocks if s["exchange"] == "HOSE" and s["cap"]]
    total = sum(s["cap"] for s in hose)
    if not total:
        return None
    points = {s["symbol"]: prev * s["cap"] * s["pct"] / 100 / total for s in hose}
    by = {s["symbol"]: s for s in hose}
    estimate = sum(points.values())
    gap = abs(estimate - index_change)
    size = sum(abs(v) for v in points.values())
    fitted = bool(size) and gap <= IMPACT_FIT_MAX * size
    if fitted:
        rest = index_change - estimate
        points = {k: v + rest * abs(v) / size for k, v in points.items()}

    def pack(items):
        return [{"symbol": k, "ticker": by[k]["ticker"], "name": by[k]["name"], "points": round(v, 3), "pct": round(by[k]["pct"], 2),
                 "tone": by[k]["tone"]} for k, v in items]

    ranked = sorted(points.items(), key=lambda kv: kv[1])
    ups, downs = [kv for kv in reversed(ranked) if kv[1] > 0], [kv for kv in ranked if kv[1] < 0]
    vin = sum(v for k, v in points.items() if by[k]["group"] == VIN_GROUP)
    return {
        "up": pack(ups[:top]), "down": pack(downs[:top]),
        "total_up": round(sum(v for _, v in ups), 2), "total_down": round(sum(v for _, v in downs), 2),
        "estimate": round(estimate, 2), "actual": round(index_change, 2), "fitted": fitted,
        "gap": round(gap, 2), "gap_ok": fitted or gap <= max(1.0, abs(index_change) * 0.1),
        "vin": round(vin, 2), "ex_vin": round(index_change - vin, 2),
    }


def market_map(stocks, size=MAP_SIZE):
    """Các mã vốn hóa lớn nhất có giao dịch, gom theo nhóm ngành: [{group, items}]."""
    pool = sorted((s for s in stocks if s["cap"] and s["match"] > 0), key=lambda s: -s["cap"])[:size]
    groups = {}
    for s in pool:
        groups.setdefault(s["group"], []).append({
            "symbol": s["symbol"], "ticker": s["ticker"], "name": s["name"], "cap": s["cap"], "match": s["match"],
            "price": s["price"], "pct": round(s["pct"], 2), "tone": s["tone"],
        })
    return [{"group": g, "ticker": sector_index.ticker_of(g), "items": v} for g, v in sorted(groups.items(), key=lambda kv: -sum(i["cap"] for i in kv[1]))]


def flow_map(stocks, nets, size=FLOW_MAP_SIZE):
    """Bản đồ khối ngoại hoặc tự doanh: `size` mã ròng lớn nhất (theo trị tuyệt đối) gom theo nhóm ngành, cỡ ô theo giá trị ròng.
    nets: {mã: mua ròng (đồng)}. Giá, % của phiên đang hiện (tự doanh là số phiên đã công bố, giá vẫn của phiên này)."""
    by = {s["symbol"]: s for s in stocks}
    pool = sorted(((by[k], v) for k, v in (nets or {}).items() if k in by and v), key=lambda x: -abs(x[1]))[:size]
    groups = {}
    for s, v in pool:
        groups.setdefault(s["group"], []).append({
            "symbol": s["symbol"], "ticker": s["ticker"], "name": s["name"], "net": v, "price": s["price"], "pct": round(s["pct"], 2), "tone": s["tone"],
        })
    return [{"group": g, "ticker": sector_index.ticker_of(g), "items": v} for g, v in sorted(groups.items(), key=lambda kv: -sum(abs(i["net"]) for i in kv[1]))]


def sector_table(stocks, foreign=None, base=None):
    """Mỗi nhóm ngành: % giá theo vốn hóa, GT khớp, tỷ trọng trong GT khớp cả thị trường (và mức đổi so với bình quân các phiên
    trước, điểm %), khối ngoại ròng, số mã tăng / giảm.

    base: {mã: GT khớp cộng dồn các phiên trước}. Tỷ trọng so được cả khi phiên đang chạy, khác với giá trị tuyệt đối."""
    foreign, base = foreign or {}, base or {}
    groups = {}
    for s in stocks:
        groups.setdefault(s["group"], []).append(s)
    total = sum(s["match"] for s in stocks) or 1.0
    base_total = sum(base.get(s["symbol"], 0) for s in stocks)
    out = []
    for g, items in groups.items():
        active = [s for s in items if s["match"] > 0]
        cap = sum(s["cap"] or 0 for s in items)
        if g == OTHER or not active or not cap:
            continue
        match = sum(s["match"] for s in items)
        share = match / total * 100
        before = sum(base.get(s["symbol"], 0) for s in items) / base_total * 100 if base_total else None
        big = max(active, key=lambda s: s["match"])
        out.append({
            "group": g, "ticker": sector_index.ticker_of(g), "pct": round(sum((s["cap"] or 0) * s["pct"] for s in items) / cap, 2), "match": match,
            "share": round(share, 2), "share_change": round(share - before, 2) if before is not None else None,
            "foreign": sum(foreign.get(s["symbol"], 0) for s in items) if foreign else None,
            "up": sum(1 for s in items if s["pct"] > 0), "down": sum(1 for s in items if s["pct"] < 0),
            "lead": big["symbol"], "lead_ticker": big["ticker"], "lead_share": round(big["match"] / match * 100),
        })
    return sorted(out, key=lambda r: -r["pct"])


def quick_lists(stocks, foreign=None, avg_volume=None, size=LIST_SIZE):
    """Danh sách nhanh. avg_volume: {mã: KL khớp bình quân 20 phiên trước}."""
    foreign, avg_volume = foreign or {}, avg_volume or {}

    def row(s, value, kind):
        return {"symbol": s["symbol"], "ticker": s["ticker"], "price": s["price"], "pct": round(s["pct"], 2), "tone": s["tone"],
                "value": value, "kind": kind}

    liquid = [s for s in stocks if s["match"] >= LIST_MIN_VALUE]
    by = {s["symbol"]: s for s in stocks}
    surge = [(s, s["volume"] / avg_volume[s["symbol"]]) for s in stocks if s["match"] >= SURGE_MIN_VALUE and avg_volume.get(s["symbol"])]
    fr = sorted(((by[k], v) for k, v in foreign.items() if k in by and v), key=lambda x: x[1])
    lists = [
        ("gain", "Tăng mạnh", [row(s, s["match"], "money") for s in sorted(liquid, key=lambda s: -s["pct"]) if s["pct"] > 0]),
        ("lose", "Giảm mạnh", [row(s, s["match"], "money") for s in sorted(liquid, key=lambda s: s["pct"]) if s["pct"] < 0]),
        ("match", "Khớp lệnh lớn", [row(s, s["match"], "money") for s in sorted(stocks, key=lambda s: -s["match"]) if s["match"]]),
        ("surge", "KL đột biến", [row(s, r, "times") for s, r in sorted(surge, key=lambda x: -x[1]) if r >= 1.5]),
        ("deal", "Thỏa thuận lớn", [row(s, s["deal"], "money") for s in sorted(stocks, key=lambda s: -s["deal"]) if s["deal"] >= LIST_MIN_VALUE]),
        ("fbuy", "Ngoại mua ròng", [row(s, v, "net") for s, v in reversed(fr) if v > 0]),
        ("fsell", "Ngoại bán ròng", [row(s, v, "net") for s, v in fr if v < 0]),
    ]
    return [{"key": k, "name": n, "items": v[:size]} for k, n, v in lists]


# ---------- Nặng đến đâu ----------
def drawdowns(closes, codes, shown=DRAW_SHOWN):
    """closes: {mã: [giá đóng cửa điều chỉnh, cũ -> mới]}; codes: các mã xét, thanh khoản giảm dần.

    Trả {items, pool, call, force}: items là các mã giảm sâu nhất từ đỉnh đóng cửa 52 tuần; call / force = [số mã giảm quá ngưỡng
    ở phiên cuối, ở phiên trước đó]."""
    def drop(xs):
        window = xs[-YEAR_SESSIONS:]
        return (xs[-1] / max(window) - 1) * 100

    rows, before = [], []
    for code in codes:
        xs = closes.get(code) or []
        if len(xs) < 60:
            continue
        rows.append({"symbol": code, "drop": round(drop(xs), 1)})
        before.append(drop(xs[:-1]))
    now = [r["drop"] for r in rows]
    count = lambda xs, lim: sum(1 for x in xs if x <= -lim)  # noqa: E731
    return {
        "items": sorted(rows, key=lambda r: r["drop"])[:shown], "pool": len(rows),
        "call": [count(now, CALL_DROP), count(before, CALL_DROP)], "force": [count(now, FORCE_DROP), count(before, FORCE_DROP)],
        "call_drop": round(CALL_DROP, 1), "force_drop": round(FORCE_DROP, 1),
    }


def breadth(closes):
    """% mã đóng cửa trên MA20, MA50, MA200 (chỉ tính mã đủ phiên) và số mã lập đỉnh, đáy đóng cửa 52 tuần."""
    out = {}
    for n in (20, 50, 200):
        ok = [xs for xs in closes.values() if len(xs) >= n]
        out[f"ma{n}"] = round(sum(1 for xs in ok if xs[-1] > sum(xs[-n:]) / n) / len(ok) * 100, 1) if ok else None
    year = [xs[-YEAR_SESSIONS:] for xs in closes.values() if len(xs) >= 200]
    out["high"] = sum(1 for xs in year if xs[-1] >= max(xs[:-1]) * (1 - SAME_PRICE) and xs[-1] > min(xs))
    out["low"] = sum(1 for xs in year if xs[-1] <= min(xs[:-1]) * (1 + SAME_PRICE) and xs[-1] < max(xs))
    out["count"] = len(closes)
    return out


# ---------- Phiên tới ----------
def levels(history):
    """Hai mốc A < C từ các phiên VN-Index (mới -> cũ), None nếu thiếu phiên. A: đáy 20 phiên. C: MA20 nếu cao hơn chỉ số, không thì
    đỉnh 20 phiên."""
    rows = history[:AVG_SESSIONS]
    if len(rows) < AVG_SESSIONS or any(not r["low"] or not r["high"] or not r["close"] for r in rows):
        return None
    price = rows[0]["close"]
    ma20 = sum(r["close"] for r in rows) / len(rows)
    low = min(rows, key=lambda r: r["low"])
    high = max(rows, key=lambda r: r["high"])
    if ma20 > price:
        c, c_from = ma20, "trung bình 20 phiên (MA20)"
    else:
        c, c_from = high["high"], f"đỉnh 20 phiên, ngày {day_vn(high['date'])}"
    return {"a": round(low["low"], 2), "a_from": f"đáy 20 phiên, ngày {day_vn(low['date'])}", "c": round(c, 2), "c_from": c_from,
            "price": price, "ma20": round(ma20, 2)}


CANDLE = 300  # giây: nến 5 phút của VNDirect, mốc thời gian là đầu nến
SESSION_MIN, MORNING_MIN = 270, 150  # phút giao dịch 9h–15h bỏ nghỉ trưa; phiên sáng 9h–11h30


def trading_minute(t):
    """Phút giao dịch lúc nến 5 phút bắt đầu ở `t` (unix giây) kết thúc: 5 (9h05) … 150 (11h30), 155 (13h05) … 270 (15h). Nến rơi vào giờ
    nghỉ trưa dồn về 150, nến trước 9h dồn về 5, sau 15h dồn về 270."""
    m = ((t + 7 * 3600) % 86400 + CANDLE) // 60 - 9 * 60
    if m > MORNING_MIN:
        m = max(MORNING_MIN, m - 90)
    return int(min(max(m, 5), SESSION_MIN))


def end_at_price(candles, row):
    """Nến 5 phút trong ngày kết thúc đúng ở giá của ô chỉ số (row: floor_row cùng phiên): nến của nguồn có lúc trễ một nhịp nên đồ thị và ô số
    ra hai giá hiện tại khác nhau (29/12/2026 11h28: nến cuối 1.555,40, ô số 1.551,44). Giá mới hơn nến cuối thì nối thêm một điểm."""
    last, price = candles[-1], row["close"]
    if price is None or not row["time"]:
        return candles
    h, m = map(int, row["time"].split(":"))
    slot = last["time"] - (last["time"] + 7 * 3600) % 86400 + (h * 60 + m) // 5 * CANDLE  # đầu nến chứa giờ của ô số
    if slot > last["time"] and (h, m) < CLOSE_AT and not (11, 30) <= (h, m) < (13, 0):
        return [*candles, {"time": slot, "open": last["close"], "high": max(last["close"], price), "low": min(last["close"], price), "close": price, "volume": 0}]
    return [*candles[:-1], {**last, "close": price, "high": max(last["high"], price), "low": min(last["low"], price)}]


def clock_of(minute):
    """Phút giao dịch -> '11h15'."""
    m = 9 * 60 + minute + (90 if minute > MORNING_MIN else 0)
    return f"{m // 60}h{m % 60:02d}" if m % 60 else f"{m // 60}h"


def liquidity(floors, session, now, live, closed=None):
    """Khối lượng khớp cộng dồn trong ngày của toàn thị trường: phiên này, phiên trước, bình quân LIQUIDITY_AVG phiên trước.

    floors: {mã chỉ số: nến 5 phút} (khối lượng: cổ phiếu); now: unix giây. Nến đang chạy (đầu nến + 5 phút > now) bị bỏ: nó mới có vài
    giây khớp lệnh mà nến cùng giờ của phiên trước đã đủ 5 phút (28/12/2026 13h35: nhịp nhảy từ −20,3% xuống −20,9%).
    closed: {ngày: KL khớp chính thức cả ngày}. Phiên đã xong thì điểm cuối lấy số này: nến UPCoM của nguồn thiếu vài phần trăm KL
    (28/12/2026: 38,34 so với 39,01 triệu; HOSE khớp tuyệt đối), nhờ vậy số cuối ngày trên đồ thị bằng số ở các ô khác.
    None khi chưa đủ hai phiên. Phần trăm so với phiên trước, với bình quân, đều tính tới cùng giờ."""
    closed, days = closed or {}, {}
    for candles in floors.values():
        for c in candles:
            day = datetime.fromtimestamp(c["time"], VN_TZ).date().isoformat()
            if day > session or (day == session and live and c["time"] + CANDLE > now):
                continue
            slots = days.setdefault(day, {})
            m = trading_minute(c["time"])
            slots[m] = slots.get(m, 0) + (c["volume"] or 0)
    # Ngày đầu của khoảng tải về có thể bị cắt giữa phiên nên không dùng để so.
    before = [d for d in sorted(days)[1:] if d < session and sum(days[d].values()) > 0]
    if not sum((days.get(session) or {}).values()) or not before:
        return None
    grid = list(range(5, SESSION_MIN + 1, 5))

    def line(day, full):
        total, out = 0, []
        for m in grid:
            total += days[day].get(m, 0)
            out.append(total)
        if full and closed.get(day):
            out[-1] = max(closed[day], out[-2])
        return out

    today, base = line(session, not live), [line(d, True) for d in before[-LIQUIDITY_AVG:]]
    prev, avg = base[-1], [sum(xs) / len(base) for xs in zip(*base)]
    # Đang giao dịch: dừng ở nến cuối của HOSE; UPCoM có nến mới hơn một nhịp thì chưa tính, kẻo so thiếu phần HOSE.
    mine = [trading_minute(c["time"]) for c in floors["VNINDEX"] if c["volume"] and c["time"] + CANDLE <= now
            and datetime.fromtimestamp(c["time"], VN_TZ).date().isoformat() == session]
    if live and not mine:
        return None
    end = grid.index(max(mine)) if live else len(grid) - 1
    ratio = lambda a, b: round((a / b - 1) * 100, 1) if b else None  # noqa: E731
    return {
        "session": session, "live": live, "prev": before[-1], "avg_sessions": len(base), "until": clock_of(grid[end]), "minute": grid[end],
        "minutes": grid, "today": today[: end + 1], "before": prev, "average": [round(v) for v in avg],
        "now": today[end], "same": prev[end], "average_same": round(avg[end]), "total": prev[-1],
        "pct": ratio(today[end], prev[end]), "pct_avg": ratio(today[end], avg[end]),
    }


SURGE_SLOTS = 6  # 30 phút
SURGE_RATIO = 1.2  # khối lượng từ 1,2 lần bình thường cùng giờ trở lên mới gọi là tiền lớn
SURGE_MOVE = 0.15  # %: VN-Index đổi ít hơn thì không nói được là tiền vào hay ra


def surges(liq, candles, ref):
    """Khung 30 phút tiền lớn vào / ra: {"in", "out"}, mỗi cái {from, to, minutes, volume, ratio, points, pct} hoặc None.

    Khung phải có khối lượng toàn thị trường từ SURGE_RATIO lần bình quân cùng giờ và VN-Index đổi từ SURGE_MOVE %: tăng là tiền vào,
    giảm là tiền ra. Khung mạnh nhất = khối lượng vượt bình thường × mức đổi của chỉ số; khung chiều kia không được chồng giờ lên nó
    (21/12/2026: 14h–14h30 giảm và 14h05–14h35 tăng gần như cùng một khung). Không ghép qua giờ nghỉ trưa.
    candles: nến 5 phút VN-Index của phiên; ref: đóng cửa phiên trước. Đây là suy luận từ khối lượng và giá, không phải lệnh mua bán chủ
    động thật."""
    step = lambda xs: [b - a for a, b in zip([0, *xs], xs)]  # noqa: E731  cộng dồn -> từng nến
    vol, usual = step(liq["today"]), step(liq["average"])
    closes, last = [], ref
    by = {trading_minute(c["time"]): c["close"] for c in sorted(candles, key=lambda c: c["time"]) if c["volume"]}
    for m in liq["minutes"][: len(vol)]:
        last = by.get(m, last)
        closes.append(last)
    found = []
    morning = MORNING_MIN // 5
    for i in range(len(vol) - SURGE_SLOTS + 1):
        j = i + SURGE_SLOTS  # khung gồm các nến i … j − 1
        start = closes[i - 1] if i else ref
        if i < morning < j or not start or not sum(usual[i:j]):
            continue
        volume, normal, points = sum(vol[i:j]), sum(usual[i:j]), closes[j - 1] - start
        pct = points / start * 100
        if volume >= SURGE_RATIO * normal and abs(pct) >= SURGE_MOVE:
            found.append(((volume - normal) * abs(pct), i, {
                "from": clock_of(liq["minutes"][i] - 5) if i != morning else "13h", "to": clock_of(liq["minutes"][j - 1]),
                "minutes": [liq["minutes"][i] - 5, liq["minutes"][j - 1]], "volume": volume,
                "ratio": round(volume / normal, 1), "points": round(points, 2), "pct": round(pct, 2)}))
    best = {"in": None, "out": None}
    if found:
        _, at, first = max(found, key=lambda x: x[0])
        best["in" if first["points"] > 0 else "out"] = first
        rest = [x for x in found if (x[2]["points"] > 0) != (first["points"] > 0) and abs(x[1] - at) >= SURGE_SLOTS]
        if rest:
            other = max(rest, key=lambda x: x[0])[2]
            best["in" if other["points"] > 0 else "out"] = other
    return best


def technicals(history):
    """Mốc kỹ thuật của VN-Index từ các phiên (floor_row, mới -> cũ, gồm phiên đang xem): MA20 / 50 / 200 theo giá đóng cửa, đỉnh đáy 20 phiên
    và 52 tuần kèm ngày, đỉnh đáy 5 phiên gần nhất. Thiếu phiên thì mốc đó là None, không tính trên ít phiên hơn."""
    rows = [r for r in history if r["close"] and r["high"] and r["low"]]
    if not rows:
        return None
    out = {}
    for n in (20, 50, 200):
        out[f"ma{n}"] = round(sum(r["close"] for r in rows[:n]) / n, 2) if len(rows) >= n else None
    for name, n in (("20", AVG_SESSIONS), ("52w", YEAR_SESSIONS)):
        part = rows[:n] if len(rows) >= n else []
        for key, pick in (("high", max), ("low", min)):
            r = pick(part, key=lambda x: x[key]) if part else None  # noqa: B023
            out[key + name] = {"v": r[key], "date": r["date"]} if r else None
    out["days"] = [{"date": r["date"], "high": r["high"], "low": r["low"]} for r in rows[:6]]
    return out


def streak(values):
    """Số phiên liên tiếp cùng dấu tính từ phiên mới nhất (values mới -> cũ): 3 = mua ròng 3 phiên, -2 = bán ròng 2 phiên."""
    if not values or not values[0]:
        return 0
    sign = 1 if values[0] > 0 else -1
    n = 0
    for v in values:
        if v * sign <= 0:
            break
        n += 1
    return n * sign


# ---------- Nhận định ----------
def headline(cur, live, total):
    """Tiêu đề là kết luận có số. cur: dòng VN-Index; total: toàn thị trường (whole_market)."""
    pts, pct = cur["change"], cur["pct"]
    if abs(pct) < 0.1:
        first = f"VN-Index gần như đi ngang ở {vn(cur['close'], 2)} điểm"
    else:
        first = f"VN-Index {'tăng' if pts > 0 else 'mất'} {vn(abs(pts), 1)} điểm ({vn(pct, 2, True)}%)"
    prev = total["prev"]
    ratio = total["volume"] / prev["volume"] - 1 if prev and prev["volume"] else None
    if not live and ratio is not None and abs(ratio) >= 0.15:
        return f"{first}, khối lượng khớp {'tăng' if ratio > 0 else 'giảm'} {vn(abs(ratio) * 100)}% so với phiên trước"
    if total["down"] >= total["up"]:
        return f"{first}, {total['down']} mã giảm so với {total['up']} mã tăng"
    return f"{first}, {total['up']} mã tăng so với {total['down']} mã giảm"


def why_cards(cur, history, live, imp, sectors, foreign, prop, wide=None, match=None):
    """match: GT khớp cùng phạm vi với foreign, prop (đồng), thiếu thì HOSE. Tối đa 5 thẻ {title, value, text, tone}; chỉ hiện thẻ đủ điều kiện, xếp theo thứ tự ưu tiên."""
    cards = []
    pct, pts = cur["pct"], cur["change"]
    down = pts < 0
    prev = history[1] if len(history) > 1 else None
    if imp and abs(pct) >= 0.3:
        side = imp["down"] if down else imp["up"]
        five = sum(i["points"] for i in side[:5])
        if side and abs(five) >= 0.5 * abs(pts):
            names = ", ".join(i["symbol"] for i in side[:5])
            more = "nhiều hơn cả mức đổi của chỉ số" if abs(five) > abs(pts) else f"trên {vn(abs(pts), 1)} điểm {'giảm' if down else 'tăng'} của chỉ số"
            cards.append({"title": "Vài mã lớn chi phối", "value": f"{vn(five, 1, True)} điểm", "tone": "down" if down else "up",
                          "text": f"{names} đóng góp khoảng {vn(abs(five), 1)} điểm, {more}."})
    lo, hi = cur["down"], cur["up"]
    if lo >= 3 * max(hi, 1) or hi >= 3 * max(lo, 1):
        sell = lo > hi
        cards.append({"title": "Bán lan rộng" if sell else "Mua lan rộng", "value": f"{lo} giảm / {hi} tăng", "tone": "down" if sell else "up",
                      "text": f"Cứ một mã {'tăng' if sell else 'giảm'} có khoảng {vn(max(lo, hi) / max(min(lo, hi), 1))} mã {'giảm' if sell else 'tăng'} "
                              "trên HOSE, không chỉ riêng vài mã lớn."})
    if not live and prev and prev["match"]:
        ratio = (cur["match"] / prev["match"] - 1) * 100
        avg = [r["match"] for r in history[1: AVG_SESSIONS + 1]]
        vs_avg = cur["match"] / (sum(avg) / len(avg)) * 100
        if ratio >= 20 and pct <= -1:
            cards.append({"title": "Khớp lệnh tăng khi giá giảm", "value": f"{vn(ratio, 0, True)}%", "tone": "down",
                          "text": f"Khớp {bn(cur['match'])}, phiên trước {bn(prev['match'])}. Phù hợp với bên bán chủ động hơn bên mua."})
        elif down and vs_avg < 80:
            cards.append({"title": "Thiếu người mua", "value": f"{vn(vs_avg)}% TB20", "tone": "flat",
                          "text": f"Khớp {bn(cur['match'])}, thấp hơn hẳn bình quân 20 phiên. Phù hợp với cầu yếu hơn là bán mạnh."})
    if wide and wide.get("count"):
        low, high = wide["low"], wide["high"]
        if max(low, high) >= 0.1 * wide["count"]:
            bad = low >= high
            cards.append({"title": f"Nhiều mã {'thủng đáy' if bad else 'lập đỉnh'} 52 tuần", "value": f"{max(low, high)} / {wide['count']} mã",
                          "tone": "down" if bad else "up",
                          "text": f"Chỉ {min(low, high)} mã {'lập đỉnh' if bad else 'thủng đáy'}. {vn(wide['ma20'])}% số mã HOSE trên MA20, {vn(wide['ma200'])}% trên MA200."})
    match, where = match or cur["match"], "toàn thị trường" if match else "HOSE"
    for name, item in (("Khối ngoại", foreign), ("Tự doanh", prop)):
        if item and item["date"] == cur["date"] and match and abs(item["net"]) >= 0.05 * match:
            sell = item["net"] < 0
            cards.append({"title": f"{name} {'bán' if sell else 'mua'} ròng lớn", "value": bn(item["net"], True), "tone": "down" if sell else "up",
                          "text": f"Bằng khoảng {vn(abs(item['net']) / match * 100)}% giá trị khớp lệnh {where}"
                                  + (", tính cả thỏa thuận." if name == "Tự doanh" else ".")})
    big = [s for s in sectors or [] if s["share"] >= 1 and s["up"] + s["down"] >= 3]
    if big:
        s = min(big, key=lambda x: x["pct"]) if down else max(big, key=lambda x: x["pct"])
        cards.append({"title": f"Ngành {'giảm' if down else 'tăng'} mạnh nhất", "value": f"{s['group']} {vn(s['pct'], 1, True)}%",
                      "tone": "down" if s["pct"] < 0 else "up",
                      "text": f"{s['down']} mã giảm, {s['up']} mã tăng, chiếm {vn(s['share'], 1)}% giá trị khớp toàn thị trường."})
    flow = [s for s in sectors or [] if s["share"] >= 3 and (s["share_change"] or 0) >= 2]
    if flow:
        s = max(flow, key=lambda x: x["share_change"])
        cards.append({"title": "Ngành hút tiền hơn thường lệ", "value": f"{s['group']} {vn(s['share'], 1)}%", "tone": "up" if s["pct"] > 0 else "down" if s["pct"] < 0 else "flat",
                      "text": f"Tỷ trọng khớp lệnh cao hơn bình quân 20 phiên {vn(s['share_change'], 1)} điểm %, giá ngành {vn(s['pct'], 1, True)}%."})
    return cards[:5]


def not_because(cur, imp, foreign, prop):
    """Những cách giải thích mà số liệu không ủng hộ."""
    pct, out = cur["pct"], []
    if abs(pct) < 0.5:
        return out
    down = pct < 0
    for name, item in (("khối ngoại", foreign), ("tự doanh", prop)):
        if item and item["date"] == cur["date"] and item["net"] and (item["net"] > 0) == down:
            out.append(f"{name}: phiên này {'mua' if item['net'] > 0 else 'bán'} ròng {bn(abs(item['net']))}")
    if imp and abs(imp["vin"]) >= 0.5 and (imp["ex_vin"] < 0) == down and abs(imp["ex_vin"]) >= 0.7 * abs(cur["change"]):
        out.append(f"riêng nhóm Vin: không kể nhóm này chỉ số vẫn {'giảm' if down else 'tăng'} khoảng {vn(abs(imp['ex_vin']), 1)} điểm")
    return out


def counterpoint(cur, imp, foreign, prop, breadth_=None):
    """Một điểm ngược chiều với tiêu đề, nếu số liệu có."""
    down = cur["change"] < 0
    if imp and abs(cur["pct"]) >= 0.1 and (cur["up"] > cur["down"]) == down and cur["up"] != cur["down"]:
        return f"Chỉ số {'giảm' if down else 'tăng'} nhưng số mã {'tăng' if down else 'giảm'} nhiều hơn ({max(cur['up'], cur['down'])} so với {min(cur['up'], cur['down'])})."
    for name, item in (("Khối ngoại", foreign), ("Tự doanh", prop)):
        if item and item["date"] == cur["date"] and item["net"] and (item["net"] > 0) == down:
            return f"{name} {'mua' if item['net'] > 0 else 'bán'} ròng {bn(abs(item['net']))} trong khi chỉ số {'giảm' if down else 'tăng'}."
    if breadth_ and breadth_.get("ma20") is not None and not down and breadth_["ma20"] < 40:
        return f"Chỉ số tăng nhưng mới {vn(breadth_['ma20'])}% mã HOSE nằm trên MA20."
    return None


def outlook(history, foreign_nets):
    """Ba kịch bản dùng chung hai mốc và các tín hiệu 'nếu thấy X thì nghĩa là Y'."""
    lv = levels(history)
    if lv is None:
        return None
    a, c = vn(lv["a"], 2), vn(lv["c"], 2)
    full = history[1: AVG_SESSIONS + 1]
    avg = sum(r["match"] for r in full) / len(full)
    run = streak(foreign_nets)
    signals = [
        {"if": f"đóng cửa dưới {a}", "then": "đáy 20 phiên bị phá, áp lực bán chưa hết"},
        {"if": f"chỉ số hồi mà khớp lệnh HOSE dưới {bn(avg)} (bình quân 20 phiên)", "then": "tiền mới chưa vào, nhịp hồi dễ yếu"},
        {"if": "chỉ số tăng mà số mã giảm vẫn nhiều hơn số mã tăng", "then": "nhịp tăng nhờ vài mã lớn, chưa lan ra"},
    ]
    if abs(run) >= 2:  # một phiên chưa phải chuỗi
        side, other = ("mua", "bán") if run > 0 else ("bán", "mua")
        signals.append({"if": f"khối ngoại chuyển sang {other} ròng", "then": f"chuỗi {abs(run)} phiên {side} ròng bị ngắt"})
    return {**lv, "scenarios": [
        {"key": "bad", "name": "Xấu", "range": f"Dưới {a}", "text": "Thủng đáy 20 phiên: xu hướng giảm ngắn hạn tiếp diễn."},
        {"key": "main", "name": "Chính", "range": f"{a} – {c}", "text": "Dao động trong vùng giá 20 phiên qua, chưa có xác nhận."},
        {"key": "good", "name": "Tốt", "range": f"Trên {c}", "text": f"Vượt {lv['c_from'].split(',')[0]}: bên mua lấy lại thế ngắn hạn."},
    ], "signals": signals}


# ---------- Phái sinh (ảnh bản tin) ----------
def derivatives(prices, foreign, shown=FUTURES_SHOWN):
    """Hợp đồng tương lai VN30 và khối ngoại trên các hợp đồng đó theo phiên. prices: HistoryClient.futures_prices, foreign:
    futures_foreign (cả hai từng hợp đồng, mới -> cũ). Không có hợp đồng VN30 nào thì trả {}.

    front: VN30F1M phiên cuối. change của nguồn so với chính mã KRX đó phiên trước (18/12/2026, ngày đầu 41I1H1000 là F1M:
    1.740 so với 1.740 khi còn là F2M, ghi 0 là đúng). days (cũ -> mới): giá F1M; oi = tổng OI mọi hợp đồng VN30, khỏi nhảy
    khi đổi F1M; oi_change để trống ở ngày đáo hạn và ngày liền sau (hợp đồng đáo hạn ghi OI 0 ngay hôm đó: 17/12/2026 tổng OI
    tụt từ 32.245 còn 19.958).
    foreign: khối ngoại mua ròng (hợp đồng, đồng) cộng mọi hợp đồng VN30 (mã KRX lấy từ prices); since_expiry: cộng từ phiên
    sau đáo hạn gần nhất, gần với phần vị thế khối ngoại mở thêm trong hợp đồng đang giao dịch (không phải tổng vị thế, nguồn
    không có số này)."""
    rows = [r for r in prices if r["deri_code"].startswith(VN30_FUTURES) and r["close"] is not None]
    # Trước giờ mở cửa nguồn đã có dòng của phiên mới: mọi hợp đồng khớp 0, OI 0, giá bằng tham chiếu (đo 08:30 28/12/2026).
    # Bỏ ngày chưa có lệnh khớp nào, kẻo phiên mới hiện OI 0 (−100%).
    traded = {r["date"] for r in rows if (r["volume"] or 0) > 0}
    rows = [r for r in rows if r["date"] in traded]
    front = {r["date"]: r for r in rows if r["deri_code"] == FRONT_MONTH}
    if not front:
        return {}
    oi = {}
    for r in rows:
        oi[r["date"]] = oi.get(r["date"], 0) + (r["open_interest"] or 0)
    days = sorted(front)
    # Ngày đáo hạn: F1M còn khớp lệnh mà OI về 0, hoặc mã KRX của F1M đổi sang phiên sau. Chỉ xét F1M: hợp đồng quý ít người
    # giao dịch có thể mở rồi đóng trong ngày, OI cũng về 0.
    expiries = {d for d, r in front.items() if r["open_interest"] == 0 and (r["volume"] or 0) > 0}
    expiries |= {a for a, b in zip(days, days[1:]) if front[a]["code"] != front[b]["code"]}
    codes = {r["code"] for r in rows}
    flows = {}
    for r in foreign:
        if r["code"] in codes and r["net_volume"] is not None:
            f = flows.setdefault(r["date"], {"net_volume": 0, "net_value": 0.0})
            f["net_volume"] += r["net_volume"]
            f["net_value"] += r["net_value"] or 0.0
    out = []
    for i, d in enumerate(days):
        r, f = front[d], flows.get(d) or {}
        skip = i == 0 or d in expiries or days[i - 1] in expiries
        out.append({"date": d, "code": r["code"], "close": r["close"], "change": r["change"], "volume": r["volume"], "oi": oi[d],
                    "front_oi": r["open_interest"], "oi_change": None if skip else oi[d] - oi[days[i - 1]],
                    "foreign": f.get("net_volume"), "foreign_value": f.get("net_value")})
    last_expiry = max((d for d in expiries if d < days[-1]), default=None)
    after = [x for x in out if last_expiry and x["date"] > last_expiry and x["foreign"] is not None]
    since = {"from": after[0]["date"], "sessions": len(after), "net_volume": sum(x["foreign"] for x in after),
             "net_value": sum(x["foreign_value"] or 0 for x in after)} if after else None
    return {"session": days[-1], "front": out[-1], "days": out[-shown:], "expiry": last_expiry, "since_expiry": since,
            "source": "VNDirect (giá, OI, khối ngoại từng hợp đồng tương lai VN30)"}


# ---------- Lịch sự kiện (người dùng tự sửa, lưu ở instance/home_events.json) ----------
DEFAULT_EVENTS = [{"date": HNX_MOVED, "text": "299 cổ phiếu HNX bắt đầu giao dịch ở HOSE; HNX-Index ngừng tính"}]
MAX_EVENTS, MAX_EVENT_TEXT = 100, 200


def clean_events(raw):
    if not isinstance(raw, list) or len(raw) > MAX_EVENTS:
        raise ValueError(f"Lịch sự kiện phải là danh sách tối đa {MAX_EVENTS} dòng")
    out = []
    for it in raw:
        text = str((it or {}).get("text") or "").strip() if isinstance(it, dict) else ""
        try:
            day = date.fromisoformat(str(it.get("date"))).isoformat()
        except (AttributeError, ValueError):
            raise ValueError("Ngày của sự kiện không hợp lệ") from None
        if not text or len(text) > MAX_EVENT_TEXT:
            raise ValueError(f"Nội dung sự kiện cần từ 1 đến {MAX_EVENT_TEXT} ký tự")
        out.append({"date": day, "text": text})
    return sorted(out, key=lambda e: (e["date"], e["text"]))


# ---------- Gọi nguồn, giữ kết quả ----------
class HomeService:
    """Mỗi khối một lần gọi, giữ vài chục giây dùng chung cho mọi người xem. Nguồn lỗi thì trả bản gần nhất kèm cờ `stale`."""

    def __init__(self, tv, history, folder, now=None):
        self.tv, self.history, self.folder = tv, history, folder
        self._now = now or (lambda: datetime.now(VN_TZ))
        self._cache = {}  # khóa -> (time.monotonic() hết hạn, dữ liệu)
        self._locks = {}
        self._guard = threading.Lock()
        self._refresh = Refresher("Trang chủ")

    # ----- Giữ kết quả -----
    def _keep(self, key, ttl, build):
        """Kết quả của build() giữ `ttl` giây. Hết hạn mà còn bản cũ (chưa quá STALE_GRACE) thì trả bản cũ ngay và làm mới ngầm
        (người dùng yêu cầu 26/12/2026: trước đó khối "Nặng đến đâu" bắt người xem chờ 2–7 giây mỗi phút trong phiên).
        Khối số trong phiên (ttl <= LIVE_TTL_MAX) không trả bản cũ: realtime phải đúng."""
        hit = self._cache.get(key)
        now = time.monotonic()
        if hit and hit[0] > now:
            return hit[1]
        if hit and ttl > LIVE_TTL_MAX and now - hit[0] < STALE_GRACE:
            self._refresh.run(key, lambda: self._build(key, ttl, build))
            return self._cache.get(key, hit)[1]  # làm mới chạy tại chỗ thì đã có bản mới
        return self._build(key, ttl, build)

    def _build(self, key, ttl, build):
        with self._guard:
            lock = self._locks.setdefault(key, threading.Lock())
        with lock:
            hit = self._cache.get(key)
            if hit and hit[0] > time.monotonic():
                return hit[1]  # luồng khác vừa làm xong
            try:
                value = build()
            except (HistoryError, TradingViewError):
                if hit is None:
                    raise
                log.warning("Trang chủ: khối %s lỗi nguồn, dùng bản trước", key, exc_info=True)
                stale = {**hit[1], "stale": True} if isinstance(hit[1], dict) else hit[1]
                self._cache[key] = (time.monotonic() + 15, stale)  # 15 giây sau mới thử lại
                return stale
            if isinstance(key, tuple) and key[0] in ("stocks", "past", "closes"):  # khóa theo phiên: sang phiên mới thì bỏ phiên cũ
                for old in [k for k in list(self._cache) if isinstance(k, tuple) and k[0] == key[0] and k != key]:
                    self._cache.pop(old, None)
            self._cache[key] = (time.monotonic() + ttl, value)
            return value

    def warm(self):
        """Tải trước mọi khối (run.py gọi ở luồng nền lúc khởi động): lần mở trang đầu tiên không phải đợi 20 phiên cũ."""
        for block in (self.story, self.depth, self.board, self.world):
            try:
                block()
            except Exception:  # noqa: BLE001  nguồn lỗi lúc khởi động: khi mở trang sẽ tải lại
                log.warning("Trang chủ: chưa tải trước được %s", block.__name__, exc_info=True)

    def _ttl(self, live):
        """Trong giờ giao dịch làm mới nhanh, ngoài giờ giữ lâu."""
        now = self._now()
        trading = now.weekday() < 5 and (8, 45) <= (now.hour, now.minute) < (15, 30)
        return live if trading else 300

    # ----- Thế giới -----
    def world(self):
        return self._keep("world", 60, self._world)

    def _world(self):
        tickers = [t for _, items in WORLD for _, t, _ in items]
        by = {r["ticker"]: r for r in self.tv.world(tickers)}
        try:
            oil = {r["ticker"]: r for r in self.tv.futures([t for _, t, _ in WORLD_COMMODITIES])}
        except TradingViewError:
            oil = {}
        regions = []
        for region, items in WORLD:
            out = [self._world_item(n, by[t], d) for n, t, d in items if _f(by.get(t, {}).get("price")) is not None]
            if region == WORLD[-1][0]:
                out[3:3] = [self._world_item(n, oil[t], d) for n, t, d in WORLD_COMMODITIES if _f(oil.get(t, {}).get("price")) is not None]
            if out:
                regions.append({"name": region, "items": out})
        return {"regions": regions, "source": "TradingView"}

    @staticmethod
    def _world_item(name, r, digits):
        t = _f(r.get("price_time"))
        return {"name": name, "ticker": r["ticker"], "price": r["price"], "change": _f(r.get("change")), "pct": _f(r.get("change_pct")),
                "digits": digits, "yield": r["ticker"] in YIELDS, "session": r.get("session"), "time": int(t * 1000) if t else None,
                "delay": commodities.delay_minutes(r.get("update_mode"))}

    # ----- Từng sàn -----
    def _raw_market(self):
        def build():
            rows = self.history.market_prices(["VNINDEX"], 60)
            rows += self.history.market_prices(["VN30", "HNX", "UPCOM"], 90)  # 30 phiên mỗi mã: đủ 20 phiên trước để lấy bình quân
            try:
                foreign = self.history.foreign_by_floor(3 * (AVG_SESSIONS + 1))
            except HistoryError:
                foreign = {}
            table = floors_table(rows, foreign)
            if table is None:
                raise HistoryError("VNDirect chưa có số liệu VN-Index")
            return table

        return self._keep("market", self._ttl(MARKET_TTL), build)

    def _flows(self):
        """Khối ngoại, tự doanh toàn thị trường theo ngày (cũ -> mới). Tự doanh công bố sau phiên nên hỏi thưa. Nguồn không có dòng của
        UPCoM, HNX ở ngày nào là ngày đó tự doanh không giao dịch ở sàn đó (đối chiếu từng mã 23–28/12/2026)."""
        def build():
            nets = {(floor, r["date"]): r["net_value"] for floor, code in (("HOSE", "VNINDEX"), ("HNX", "HNX"), ("UPCOM", "UPCOM"))
                    for r in self.history.proprietary_flow(code, 20)}
            return {"prop": sum_by_day(nets, "9999")}

        return {"foreign": self._raw_market()["foreign"], **self._keep("flows", 300, build)}

    def _prop_day(self):
        """(ngày, {mã: tự doanh mua ròng}) của phiên tự doanh mới nhất đã công bố (theo chuỗi tự doanh). Lỗi thì rỗng."""
        days = [x["date"] for x in self._flows()["prop"]]
        if not days:
            return None, {}
        day = days[-1]
        try:
            return day, self._keep(("prop_day", day), 3600, lambda: self.history.proprietary_day(day))
        except HistoryError:
            return day, {}

    def _valuation(self):
        def build():
            r = self.history.ratios_latest("VNINDEX", ("PRICE_TO_EARNINGS", "PRICE_TO_BOOK"))
            return {"pe": _f(r.get("PRICE_TO_EARNINGS")), "pb": _f(r.get("PRICE_TO_BOOK"))}

        return self._keep("valuation", 3600, build)

    def market(self):
        table = self._raw_market()
        state = live_state(table["session"], self._now())
        cur = table["history"][0]
        # total: ba sàn cộng lại; basis: ô vuông cạnh VN30 (người dùng yêu cầu 28/12/2026)
        return {"session": table["session"], "time": cur["time"], **state, "rows": table["rows"], "total": table["total"], "basis": self._basis() or None, "hnx": table["hnx"],
                "moved": table["session"] >= HNX_MOVED, "stale": table.get("stale", False), "source": "VNDirect"}

    # ----- Đồ thị trong ngày -----
    def chart(self, code, days):
        if code not in INDEXES:
            raise ValueError("Chỉ số không hỗ trợ")
        days = 5 if days >= 5 else 1
        return self._keep(("chart", code, days), self._ttl(STOCKS_TTL), lambda: self._chart(code, days))

    def _chart(self, code, days):
        now = int(self._now().timestamp())
        rows = self.history.candles(code, "5", start=now - 14 * 86400, end=now, is_index=True)["candles"]
        by_day = {}
        for c in rows:
            by_day.setdefault((c["time"] + 7 * 3600) // 86400, []).append(c)
        keys = sorted(by_day)[-days:]
        if not keys:
            raise HistoryError("Chưa có đồ thị trong ngày")
        before = [k for k in sorted(by_day) if k < keys[0]]
        ref = by_day[before[-1]][-1]["close"] if before else None
        candles = [c for k in keys for c in by_day[k]]
        if days == 1:  # đóng cửa chính thức phiên trước; nến 5 phút cuối có thể lệch nhẹ
            day = datetime.fromtimestamp(keys[-1] * 86400, timezone.utc).date().isoformat()
            row = next((r for r in self._raw_market()["rows"] if r["code"] == code and r["date"] == day), None)
            if row and row["change"] is not None:
                ref = round(row["close"] - row["change"], 2)
            if row:
                candles = end_at_price(candles, row)
        return {"code": code, "name": INDEXES[code], "ticker": INDEX_TICKERS[code], "days": days, "ref": ref,
               "candles": candles, "source": "VNDirect"}

    # ----- Thanh khoản trong ngày -----
    def liquidity(self):
        """Đồ thị thanh khoản toàn thị trường và khung giờ tiền lớn vào / ra. Trang chủ, ảnh bản tin và ô Toàn thị trường dùng chung."""
        return self._keep("liquidity", self._ttl(STOCKS_TTL), self._liquidity)

    def _liquidity(self):
        table = self._raw_market()
        session, now = table["session"], int(self._now().timestamp())
        live, start = live_state(session, self._now())["live"], now - LIQUIDITY_DAYS * 86400
        # HNX: hết phiên cuối của sàn nằm trong khoảng tải về thì thôi, khỏi hỏi nguồn vô ích.
        codes = [c for c in WHOLE if c != "HNX" or datetime.fromtimestamp(start, VN_TZ).date().isoformat() <= HNX_LAST]
        floors = {c: self.history.candles(c, "5", start=start, end=now, is_index=True)["candles"] for c in codes}
        out = liquidity(floors, session, now, live, table["volumes"])
        if out is None:
            raise HistoryError("Chưa có khối lượng trong ngày")
        cur = table["history"][0]
        mine = [c for c in floors["VNINDEX"] if datetime.fromtimestamp(c["time"], VN_TZ).date().isoformat() == session]
        ref = round(cur["close"] - cur["change"], 2) if cur["change"] is not None else None
        return {**out, "surges": surges(out, mine, ref) if ref else {"in": None, "out": None}, "stale": table.get("stale", False), "source": "VNDirect"}

    def _long_history(self):
        """Các phiên VN-Index (mới -> cũ) đủ dài cho MA200 và đỉnh đáy 52 tuần: 60 phiên của khối market (số mới nhất) nối phần cũ hơn, phần cũ
        không đổi trong ngày nên giữ 6 giờ. Nguồn lỗi thì chỉ có 60 phiên (MA200, 52 tuần để trống)."""
        recent = self._raw_market()["history"]
        try:
            old = self._keep("long", 6 * 3600, lambda: [x for x in map(floor_row, self.history.market_prices(["VNINDEX"], YEAR_SESSIONS + 15)) if traded(x)])
        except HistoryError:
            old = []
        return recent + [r for r in old if r["date"] < recent[-1]["date"]]

    # ----- Mọi mã -----
    def _info(self):
        """{mã: (nhóm, tên, vốn hóa)}. Mã đổi sàn mà kho chưa cập nhật vẫn khớp vì khóa là mã trần."""
        def build():
            out = {}
            for code, group, name, cap in db.session.execute(
                select(Symbol.symbol, Symbol.group_name, Symbol.name, Fundamental.market_cap)
                .outerjoin(Fundamental, Fundamental.ticker == Symbol.ticker).order_by(Symbol.active)
            ):
                old = out.get(code, (None, None, None))
                out[code] = (group or old[0], name or old[1], cap or old[2])
            return out

        return self._keep("info", 600, build)

    def _stocks(self):
        session = self._raw_market()["session"]

        def build():
            stocks = stock_rows(self.history.session_prices(session), self._info())
            if not stocks:
                raise HistoryError(f"VNDirect chưa có giá phiên {day_vn(session)}")
            try:
                foreign = self.history.session_foreign(session)
            except HistoryError:
                foreign = {}
            self._sync_floors(stocks)
            return {"session": session, "stocks": stocks, "foreign": foreign}

        return self._keep(("stocks", session), self._ttl(STOCKS_TTL), build)

    def listing_info(self):
        """{mã: (nhóm ngành, tên, vốn hóa)} trong kho, giữ 10 phút: cột Ngành, Vốn hóa của bảng điện (services/board.py)."""
        return self._info()

    def listing_shares(self):
        """{mã: số cổ phiếu lưu hành} trong kho, giữ 10 phút: bảng điện nhân với giá đang chạy ra vốn hóa, vì vốn hóa trong kho là của
        lần nạp trước. Mã chuyển sàn có hai dòng, lấy dòng đang bật."""
        def build():
            return {code: shares for code, shares in db.session.execute(
                select(Symbol.symbol, Fundamental.shares_outstanding).join(Fundamental, Fundamental.ticker == Symbol.ticker)
                .where(Fundamental.shares_outstanding > 0).order_by(Symbol.active))}

        return self._keep("shares", 600, build)

    def session_stocks(self):
        """(phiên ISO, danh sách cổ phiếu của phiên đang hiện, như stock_rows) cho tâm lý thị trường và dòng tiền (market_mood.py).
        Dùng chung bản giữ 30 giây của bảng cổ phiếu: không gọi VNDirect thêm. Nguồn lỗi mà chưa có bản nào thì ném HistoryError."""
        data = self._stocks()
        return data["session"], data["stocks"]

    def price_board(self, sort="market_cap", order="desc", page=1, limit=50, query=None):
        """Bảng giá thị trường Việt Nam (/api/screener?market=vietnam): cả ba sàn từ VNDirect, cùng danh sách cổ phiếu của trang
        chủ (giữ 30 giây trong phiên). Đổi từ TradingView ngày 28/12/2026: bộ quét TradingView chỉ liệt kê 1.221 cổ phiếu (thiếu
        ~240 mã UPCOM nhỏ, 53 mã vừa chuyển HNX -> HOSE) và vẫn ghi 246 mã chuyển sàn là HNX; VNDirect có đủ 1.515, đúng sàn."""
        if sort not in BOARD_SORT:
            raise ValueError(f"Không thể sắp xếp theo: {sort}")
        if order not in ("asc", "desc"):
            raise ValueError("order phải là asc hoặc desc")
        data = self._stocks()
        out = {"market": "vietnam", "page": page, "limit": limit, "session": data["session"], "source": "VNDirect",
               **board_page(data["stocks"], sort, order, page, limit, query)}
        if data.get("stale"):
            out["stale"] = True  # VNDirect đang lỗi: đây là giá lần lấy trước
        return out

    def stock_info(self, ticker):
        """Đầu trang biểu đồ của mã đang niêm yết mà TradingView tra không ra (mã mới niêm yết TradingView chưa thêm; đo 28/12/2026
        cả 1.515 cổ phiếu đều tra được, 299 mã chuyển sàn qua mã HNX cũ): tên, nhóm, số cơ bản từ kho; giá phiên từ VNDirect, cùng
        số với Bảng giá. Cùng dạng TradingView.symbol, có `source` và `fallback` nói rõ nguồn. None nếu kho không có mã đang bật."""
        row = store.listing(ticker)
        if row is None:
            return None
        out = {
            "ticker": row["ticker"], "symbol": row["symbol"], "exchange": row["exchange"], "description": row["name"] or "",
            "type": "index" if row["type"] == "index" else "fund" if row["type"] in ("etf", "fund") else "stock",
            "currency": "VND", "group": row["group_name"], "sector": row["sector"], "industry": row["industry"],
            "market_cap": row["market_cap"], "pe": row["pe"], "eps": row["eps"], "source": "VNDirect",
            "fallback": "TradingView chưa có mã này: tên, ngành, số cơ bản lấy từ kho StockBoard, giá phiên từ VNDirect",
        }
        try:
            stocks = self._stocks()["stocks"]
        except HistoryError as exc:
            out["fallback"] += f" (VNDirect đang lỗi: {exc})"
            return out
        s = next((s for s in stocks if s["symbol"] == row["symbol"]), None)
        if s is not None:  # ETF, mã chưa có giá phiên này: không có trong danh sách cổ phiếu
            out.update({"price": s["price"], "change": round(s["price"] - s["ref"], 2), "change_pct": round(s["pct"], 4),
                        "volume": s["volume"], **{k: s[k] for k in ("ref", "open", "high", "low", "ceiling", "floor")}})
        return out

    def _sync_floors(self, stocks):
        """Mã đã khớp lệnh ở sàn khác với kho (HNX -> HOSE): chuyển trong kho ngay, không đợi lần tự cập nhật 15:30."""
        def build():
            current = {s["symbol"]: s["ticker"] for s in stocks if s["match"] > 0 and s["exchange"] in ("HOSE", "UPCOM")}
            try:
                moved = store.move_listings(current)
                db.session.commit()
            except Exception:  # noqa: BLE001  kho bận hoặc lỗi: trang vẫn hiện, lần sau thử lại
                db.session.rollback()
                log.warning("Trang chủ: chưa chuyển được mã đổi sàn", exc_info=True)
                return []
            if moved:
                log.info("Đổi sàn trong kho: %d mã", len(moved))
            return moved

        self._keep("floors", 1800, build)

    def _past(self):
        """{mã: [GT khớp cộng dồn, KL khớp cộng dồn, số phiên]} của AVG_SESSIONS phiên trước phiên hiện tại.

        Mỗi phiên một lần gọi, giữ ở instance/home_sessions.json nên chỉ lần đầu phải tải đủ 20 phiên."""
        table = self._raw_market()
        days = [r["date"] for r in table["history"][1: AVG_SESSIONS + 1]]

        def build():
            path = os.path.join(self.folder, "home_sessions.json")
            try:
                with open(path, encoding="utf-8") as f:
                    kept = json.load(f)
            except (OSError, ValueError):
                kept = {}
            kept = {d: v for d, v in kept.items() if d in days} if isinstance(kept, dict) else {}
            missing = [d for d in days if d not in kept]
            for i, d in enumerate(missing):
                rows = self.history.session_prices(d, ("code", "nmValue", "nmVolume"))
                kept[d] = {r["code"]: [_f(r.get("nmValue")) or 0, _f(r.get("nmVolume")) or 0] for r in rows if r.get("nmValue")}
                if i + 1 < len(missing):
                    time.sleep(0.15)
            if missing:
                tmp = path + ".tmp"
                try:
                    with open(tmp, "w", encoding="utf-8") as f:
                        json.dump(kept, f)
                    os.replace(tmp, path)
                except OSError:
                    log.warning("Trang chủ: không ghi được %s", path)
            out = {}
            for by in kept.values():
                for code, (value, volume) in by.items():
                    cell = out.setdefault(code, [0.0, 0.0, 0])
                    cell[0] += value
                    cell[1] += volume
                    cell[2] += 1
            return {"sums": out, "days": len(kept)}

        return self._keep(("past", days[0] if days else None), 6 * 3600, build)

    def _ready_past(self):
        days = [r["date"] for r in self._raw_market()["history"][1: AVG_SESSIONS + 1]]
        hit = self._cache.get(("past", days[0] if days else None))
        return hit[1] if hit else None

    def board(self):
        # Khóa kèm "đã có 20 phiên cũ chưa": vừa có là tính lại ngay, không trả bản thiếu cột so sánh.
        return self._keep(f"board:{self._ready_past() is not None}", 5, self._board)

    def _board(self):
        cur = self._raw_market()["history"][0]
        data = self._stocks()
        # Lần mở đầu tiên chưa có 20 phiên cũ (khối "Nặng đến đâu" tải, mất vài giây): trả trước phần còn lại, trang tự hỏi lại.
        past = self._ready_past() or {"sums": {}, "days": 0}
        stocks, foreign = data["stocks"], data["foreign"]
        base = {k: v[0] for k, v in past["sums"].items()}
        avg = {k: v[1] / past["days"] for k, v in past["sums"].items() if v[1]}
        now = live_state(data["session"], self._now())
        flows = self._flows()
        prop_date, prop = self._prop_day()
        nets = [x for x in flows["foreign"] if x["date"] <= data["session"]]
        today = nets[-1]["net"] if nets and nets[-1]["date"] == data["session"] else None
        prop_net = next((x["net"] for x in flows["prop"] if x["date"] == prop_date), None)
        return {
            "session": data["session"], "time": cur["time"], **now, "stale": data.get("stale", False),
            "compared": past["days"] > 0, "map": market_map(stocks), "impact": impact(stocks, cur["close"], cur["change"]),
            "sectors": sector_table(stocks, foreign, base),
            # KL đột biến chỉ so khi đã đóng cửa, hoặc trong phiên mà KL đã vượt cả ngày bình thường.
            "lists": quick_lists(stocks, foreign, avg),
            # Bản đồ theo khối ngoại (trong phiên) và tự doanh (phiên đã công bố); số ròng toàn thị trường cùng nguồn với ô từng sàn.
            "flows": {"foreign": flow_map(stocks, foreign), "foreign_net": today, "foreign_run": streak([x["net"] for x in reversed(nets)]) if today is not None else 0,
                      "prop": flow_map(stocks, prop), "prop_date": prop_date, "prop_net": prop_net},
            "source": "VNDirect; vốn hóa, ngành: kho StockBoard",
        }

    # ----- Nặng đến đâu -----
    def _closes(self, stocks):
        """{mã HOSE: giá đóng cửa điều chỉnh cũ -> mới}, phiên hiện tại nối bằng % thay đổi so với tham chiếu."""
        session = self._raw_market()["session"]
        hose = {s["symbol"]: s for s in stocks if s["exchange"] == "HOSE"}
        cut = int(datetime.fromisoformat(session).replace(tzinfo=timezone.utc).timestamp())

        def build():
            # Dùng chung đuôi nến của bộ lọc (FilterData: 420 ngày, giữ trong bộ nhớ) thay vì đọc kho thêm một lần: mỗi lần đọc
            # ~400 ngày nến cả sàn mất 2–5 giây trên MySQL thật (đo 26/12/2026). Cắt về CLOSE_DAYS như trước nên số không đổi.
            tails, maxt = current_app.extensions["filter_data"].tails()
            if maxt is None:
                return {}
            since = maxt - CLOSE_DAYS * 86400
            out = {}
            for sym in hose:
                cols = tails.get(sym)
                xs = [c for t, c in zip(cols[0], cols[4]) if since <= t < cut and c] if cols else []
                if xs:
                    out[sym] = xs
            return out

        past = self._keep(("closes", session), 6 * 3600, build)  # chỉ gồm phiên đã xong
        return {k: [*xs, xs[-1] * (1 + hose[k]["pct"] / 100)] for k, xs in past.items() if k in hose}

    def _basis(self):
        """Chênh lệch VN30F1M − VN30 tại nến 5 phút chung mới nhất."""
        def build():
            now = int(self._now().timestamp())
            series = []
            for code in ("VN30F1M", "VN30"):
                rows = self.history.candles(code, "5", start=now - 6 * 86400, end=now, is_index=True)["candles"]
                series.append({c["time"]: c["close"] for c in rows})
            both = series[0].keys() & series[1].keys()
            if not both:
                return {}
            t = max(both)
            return {"future": series[0][t], "index": series[1][t], "basis": round(series[0][t] - series[1][t], 2), "time": t * 1000}

        try:
            return self._keep("basis", self._ttl(BASIS_TTL), build)
        except HistoryError:
            return {}

    def derivatives(self):
        """Phái sinh cho ảnh bản tin (xem derivatives()). Nguồn có số sau phiên khoảng 15h12, nên giữ 5 phút."""
        def build():
            since = (self._now().date() - timedelta(days=FUTURES_DAYS)).isoformat()
            return derivatives(self.history.futures_prices(since), self.history.futures_foreign(since))

        return self._keep("derivatives", 300, build)

    def depth(self):
        return self._keep("depth", self._ttl(60), self._depth)

    def _depth(self):
        data = self._stocks()
        past = self._past()
        closes = self._closes(data["stocks"])
        on_hose = {s["symbol"] for s in data["stocks"] if s["exchange"] == "HOSE"}
        liquid = sorted((k for k in past["sums"] if k in on_hose), key=lambda k: -past["sums"][k][0])[:DRAW_POOL]
        flows, value = self._flows(), {}
        try:
            value = self._valuation()
        except HistoryError:
            pass
        return {
            "session": data["session"], **live_state(data["session"], self._now()),
            "drawdown": drawdowns(closes, liquid), "breadth": breadth(closes), "valuation": value, "basis": self._basis(),
            "foreign": flows["foreign"][-FLOW_BARS:], "prop": flows["prop"][-FLOW_BARS:], "source": "VNDirect; kho nến StockBoard",
        }

    # ----- Nhận định -----
    def story(self):
        table = self._raw_market()
        history, total = table["history"], table["total"]
        cur = history[0]
        live = live_state(table["session"], self._now())["live"]
        flows = self._flows()
        foreign = next((x for x in reversed(flows["foreign"]) if x["date"] <= cur["date"]), None)
        prop = next((x for x in reversed(flows["prop"]) if x["date"] <= cur["date"]), None)
        data = self._stocks()
        imp = impact(data["stocks"], cur["close"], cur["change"])
        ready = self._ready_past()
        sectors = sector_table(data["stocks"], None, {k: v[0] for k, v in ready["sums"].items()} if ready else None)
        kept = self._cache.get("depth")  # chỉ dùng khi khối "Nặng đến đâu" đã tính cho phiên này, không bắt tiêu đề phải đợi
        wide = kept[1]["breadth"] if kept and kept[1]["session"] == cur["date"] else None
        pace = None
        if live:
            try:
                pace = self.liquidity()["pct"]
            except HistoryError:
                pass
        foreign_today = foreign if foreign and foreign["date"] == cur["date"] else None
        if live:
            match_note = f"KL khớp {vn(pace, 0, True)}% so với cùng giờ phiên trước" if pace is not None else "tạm tính, phiên chưa xong"
        else:
            prev = total["prev"]
            match_note = f"KL khớp {vn((total['volume'] / prev['volume'] - 1) * 100, 0, True)}% so với phiên trước" if prev and prev["volume"] else ""
        kpis = [
            {"label": "VN-Index", "value": vn(cur["close"], 2), "tone": _tone(cur["change"]),
             "note": f"{vn(cur['change'], 2, True)} điểm ({vn(cur['pct'], 2, True)}%)"},
            *self._vn30_kpi(table),
            {"label": "Khớp toàn thị trường", "value": bn(total["match"]), "tone": "", "note": match_note},
            {"label": "Mã tăng / giảm", "value": f"{total['up']} / {total['down']}", "tone": _tone(total["up"] - total["down"]),
             "note": f"{total['ceil']} trần, {total['floor']} sàn, {total['flat']} đứng giá"},
        ]
        # Kịch bản tính trên phiên đã đóng cửa: phiên đang chạy thì đáy, đỉnh, MA còn đổi.
        done = history[1:] if live else history
        nets = [x["net"] for x in reversed(flows["foreign"]) if done and x["date"] <= done[0]["date"]]
        look = outlook(done, nets)
        return {
            "session": cur["date"], "time": cur["time"], "live": live, "headline": headline(cur, live, total), "kpis": kpis,
            "cards": why_cards(cur, history, live, imp, sectors, foreign_today, prop, wide, total["match"]), "not_because": not_because(cur, imp, foreign_today, prop),
            "counter": counterpoint(cur, imp, foreign_today, prop, wide), "outlook": look, "outlook_from": done[0]["date"] if done else None,
            "price": cur["close"], "technical": technicals(self._long_history()),
        }

    def _vn30_kpi(self, table):
        """Ô VN30 kèm Basis = VN30F1M − VN30 (người dùng yêu cầu 28/12/2026 thay ô khối ngoại; khối ngoại lên bản đồ thị trường)."""
        row = next((r for r in table["rows"] if r["code"] == "VN30"), None)
        if row is None or row["close"] is None:
            return []
        basis = self._basis() or None
        return [{"label": "VN30", "value": vn(row["close"], 2), "tone": _tone(row["change"]),
                 "note": f"{vn(row['change'], 2, True)} điểm ({vn(row['pct'], 2, True)}%)", "basis": basis}]

    # ----- Lịch sự kiện -----
    def _events_path(self):
        return os.path.join(self.folder, "home_events.json")

    def events(self):
        try:
            with open(self._events_path(), encoding="utf-8") as f:
                return clean_events(json.load(f))
        except FileNotFoundError:
            return list(DEFAULT_EVENTS)
        except (OSError, ValueError):
            log.warning("Trang chủ: không đọc được lịch sự kiện", exc_info=True)
            return []

    def save_events(self, raw):
        items = clean_events(raw)
        tmp = self._events_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self._events_path())
        return items


def _tone(v):
    return "up" if v > 0 else "down" if v < 0 else "flat"
