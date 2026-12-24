"""Chỉ số chung của thị trường (VN-Index, VN30, VNMidcap, VNSmallcap, VN100, HNX, UPCoM...) vẽ trên trang biểu đồ như một mã.

Người dùng cần đủ các nhóm "đồ thị chung" (large cap, mid cap, small cap, VN30, VN100...) bên cạnh chỉ số nhóm ngành
NGANH:... (ngày 24/12/2026). Đây là chỉ số chính thức của sở giao dịch, không tự tính: nến lấy từ DNSE hoặc VNDirect.

Mã giữ dạng sàn:mã như TradingView (HOSE:VNMIDCAP) để link cũ và tab đã lưu (HOSE:VN30, HOSE:VN100) vẫn đúng. "Large cap"
của HOSE chính là VN30 (bộ chỉ số theo vốn hóa: VN30 lớn, VNMidcap vừa, VNSmallcap nhỏ, VN100 = VN30 + VNMidcap,
VNAllshare = VN100 + VNSmallcap), nên không có mã riêng; gõ "large cap" ra VN30.

Mỗi chỉ số ghi tên ở từng nguồn, đo ngày 24/12/2026:
- dnse: DNSE có nến (services.entrade.com.vn/chart-api, loại index) dưới cùng tên mã của app; HNXINDEX, UPCOMINDEX đổi
  tên trong dnse.py (CHART_INDEXES). Có: VNINDEX (từ 2000), VN30, HNX, HNX30, UPCOM, VNXALLSHARE (từ 11/05/2020),
  VN100 (từ 27/08/2025), VNDIVIDEND, VNMITECH, VN50GROWTH (từ 26/11/2025). Các mã khác DNSE trả rỗng.
- vnd: tên ở dchart VNDirect (VNMID, VNSML, VNALL... khác tên của TradingView). Phần lớn có nến ngày từ 24/08/2017,
  VNDIAMOND, VNFINLEAD, VNFINSELECT từ 18/11/2019, VNUTI từ 25/06/2018, VNDIVIDEND, VNMITECH từ 03/11/2025. None: không
  có (VN50GROWTH), hoặc giá sai (VNXALL: đóng cửa phiên cuối bằng 0).
- tv: TradingView có mã này (scanner trả type index). Có thì bảng thông số hỏi TradingView như trước; không thì tính
  từ nến ngày (info()).
"""

import unicodedata

from collections import namedtuple
from datetime import datetime, timezone

from .indicators import rsi, sma

YEAR_SESSIONS = 250  # số phiên của "52 tuần" trên bảng thông số, như chỉ số nhóm ngành
# Chỉ số có nến ngày DNSE quá ngắn: ghép phần cũ hơn của VNDirect vào trước (splice). Đo 24/12/2026: VN100 DNSE chỉ từ
# 27/08/2025 (331 phiên), VNDirect từ 24/08/2017, nên Tuần, Tháng gần như trống. VNDIVIDEND, VNMITECH chỉ thêm được 17
# phiên nên không ghép. VN30, HNX, UPCOM (DNSE từ 2020) giữ nguyên nến DNSE như người dùng đã đối chiếu với AmiBroker.
SPLICE_OLDER = {"HOSE:VN100"}
# Râu nến của chỉ số dài hơn chừng này so với thân nến là nến lỗi của nguồn: chỉ số gồm nhiều mã, mỗi mã chỉ đi ±7% (HOSE)
# trong phiên. Đo 24/12/2026, các phiên 05/05-15/05/2025 (HOSE chuyển sang hệ thống KRX): VNDirect ghi VNMID cao 4.357
# (thân 1.755-1.792), VNX50 thấp 1.282 (thân 2.204-2.212), VNCONS cao 2.197 (thân 607-611)...; DNSE ghi VNXALLSHARE thấp
# 1.287 (thân 2.055-2.086). Ngoài các nến lỗi đó, râu dài nhất từ 2017 là 6,7% (VNIT 09/04/2025); VNINDEX có một nến
# 14,1% ngày 29/06/2001 (biên độ khác hiện nay), dưới ngưỡng nên giữ nguyên. Nến lỗi làm thang giá khung Tuần, Tháng bẹp
# lại và sai mức cao, thấp 52 tuần.
MAX_WICK = 0.15
MAX_SUGGEST = 8 # số chỉ số tối đa trong gợi ý tìm mã (gõ "VN" khớp gần hết), trừ khi gõ "chỉ số" để xem cả danh sách
LIST_ALL = {"CHISO", "CHISOTHITRUONG", "INDEX", "INDEXES", "INDICES"}  # chữ gõ (bỏ dấu, viết liền) để ra cả danh sách
MIN_KEYWORD = 3  # chữ gõ ngắn hơn chỉ khớp phần đầu mã ("VN" -> VN30...), không dò trong tên: đang gõ dở mã cổ phiếu

Index = namedtuple("Index", "ticker symbol exchange name desc category keywords dnse vnd tv")

# (nhóm, [(ticker, tên ngắn, mô tả, từ khóa thêm, dnse, vnd, tv)]); thứ tự này là thứ tự gợi ý và danh sách.
_TABLE = [
    ("Vốn hóa (HOSE)", [
        ("HOSE:VN30", "VN30 · Large cap", "30 mã vốn hóa lớn, thanh khoản cao nhất HOSE", "large cap vốn hóa lớn bluechip",
         True, "VN30", True),
        ("HOSE:VNMIDCAP", "VNMidcap · Mid cap", "70 mã vốn hóa vừa HOSE", "mid cap vốn hóa vừa", False, "VNMID", True),
        ("HOSE:VNSMALLCAP", "VNSmallcap · Small cap", "Mã vốn hóa nhỏ HOSE (thuộc VNAllshare, ngoài VN100)",
         "small cap vốn hóa nhỏ", False, "VNSML", True),
        ("HOSE:VN100", "VN100", "100 mã lớn nhất HOSE: VN30 và VNMidcap", "large mid cap", True, "VN100", True),
        ("HOSE:VNALLSHARE", "VNAllshare", "Mọi mã HOSE đủ điều kiện: VN100 và VNSmallcap", "all share toàn thị trường",
         False, "VNALL", True),
    ]),
    ("Toàn thị trường", [
        ("HOSE:VNINDEX", "VN-Index", "Mọi cổ phiếu sàn HOSE", "vn index", True, "VNINDEX", True),
        ("HNX:HNXINDEX", "HNX-Index", "Mọi cổ phiếu sàn HNX", "hnx index", True, "HNX", True),
        ("HNX:HNX30", "HNX30", "30 mã lớn, thanh khoản cao sàn HNX", "hnx large cap", True, "HNX30", False),
        ("UPCOM:UPCOMINDEX", "UPCoM-Index", "Mọi cổ phiếu sàn UPCoM", "upcom index", True, "UPCOM", False),
        ("HOSE:VNX50", "VNX50", "50 mã lớn nhất của HOSE và HNX", "vnx 50 hai sàn", False, "VNX50", False),
        ("HOSE:VNXALLSHARE", "VNXAllshare", "Mọi mã đủ điều kiện của HOSE và HNX", "vnx all share hai sàn",
         True, None, False),
    ]),
    ("Chủ đề", [
        ("HOSE:VNDIAMOND", "VN Diamond", "Mã cơ bản tốt đã hết hoặc gần hết room ngoại", "kim cương hết room",
         False, "VNDIAMOND", False),
        ("HOSE:VNFINLEAD", "VNFin Lead", "Ngân hàng, chứng khoán, bảo hiểm dẫn đầu thanh khoản", "tài chính dẫn dắt",
         False, "VNFINLEAD", False),
        ("HOSE:VNFINSELECT", "VNFin Select", "Tài chính chọn lọc", "tài chính chọn lọc", False, "VNFINSELECT", False),
        ("HOSE:VNSI", "VNSI", "Phát triển bền vững", "bền vững sustainability", False, "VNSI", False),
        ("HOSE:VNDIVIDEND", "VN Dividend", "Cổ tức cao", "cổ tức dividend", True, "VNDIVIDEND", False),
        ("HOSE:VNMITECH", "VNMITECH", "Sản xuất, công nghiệp, công nghệ", "công nghệ sản xuất", True, "VNMITECH", False),
        ("HOSE:VN50GROWTH", "VN50 Growth", "50 mã tăng trưởng", "tăng trưởng growth", True, None, False),
    ]),
    ("Ngành (HOSE)", [
        ("HOSE:VNCOND", "VNCOND", "Hàng tiêu dùng không thiết yếu", "tiêu dùng", False, "VNCOND", True),
        ("HOSE:VNCONS", "VNCONS", "Hàng tiêu dùng thiết yếu", "tiêu dùng", False, "VNCONS", False),
        ("HOSE:VNENE", "VNENE", "Năng lượng", "năng lượng dầu khí", False, "VNENE", False),
        ("HOSE:VNFIN", "VNFIN", "Tài chính", "tài chính ngân hàng", False, "VNFIN", True),
        ("HOSE:VNHEAL", "VNHEAL", "Chăm sóc sức khỏe", "y tế dược", False, "VNHEAL", False),
        ("HOSE:VNIND", "VNIND", "Công nghiệp", "công nghiệp", False, "VNIND", True),
        ("HOSE:VNIT", "VNIT", "Công nghệ thông tin", "công nghệ", False, "VNIT", False),
        ("HOSE:VNMAT", "VNMAT", "Nguyên vật liệu", "vật liệu thép hóa chất", False, "VNMAT", False),
        ("HOSE:VNREAL", "VNREAL", "Bất động sản", "bất động sản", False, "VNREAL", True),
        ("HOSE:VNUTI", "VNUTI", "Tiện ích: điện, nước, khí đốt", "tiện ích điện nước", False, "VNUTI", False),
    ]),
]


def _norm(text):
    """Bỏ dấu, viết hoa, chỉ giữ chữ và số: "Vốn hóa vừa" -> "VONHOAVUA", "mid-cap" -> "MIDCAP"."""
    text = unicodedata.normalize("NFD", (text or "").replace("Đ", "D").replace("đ", "d"))
    return "".join(c for c in text if c.isalnum() and not unicodedata.combining(c)).upper()


def _keywords(*texts):
    """Mỗi từ nối liền với các từ sau nó: "mid cap vốn hóa vừa" -> MIDCAPVONHOAVUA, CAPVONHOAVUA, VONHOAVUA, HOAVUA, VUA.
    Chữ gõ khớp khi là phần đầu của một chuỗi này: "midcap", "mid cap", "vốn hóa vừa" đều ra VNMidcap, còn mã cổ phiếu
    gõ dở không khớp nhầm vào giữa từ. Không lấy câu mô tả: chữ thường gặp ("cao nhất") làm gõ NHA ra VN30."""
    words = [_norm(w) for text in texts for w in text.replace("·", " ").replace("-", " ").split()]
    words = [w for w in words if w]
    return tuple("".join(words[i:]) for i in range(len(words)))


INDEXES = {}
CATEGORIES = []  # [(nhóm, [Index])], cho trang Nhóm ngành
for _category, _rows in _TABLE:
    _items = []
    for _ticker, _name, _desc, _words, _dnse, _vnd, _tv in _rows:
        _exchange, _symbol = _ticker.split(":")
        _items.append(Index(_ticker, _symbol, _exchange, _name, _desc, _category,
                            _keywords(_symbol, _name, _words), _dnse, _vnd, _tv))
        INDEXES[_ticker] = _items[-1]
    CATEGORIES.append((_category, _items))
TICKERS = list(INDEXES)
NO_TRADINGVIEW = [t for t, ix in INDEXES.items() if not ix.tv]  # trang biểu đồ ẩn nút "Mở trên TradingView"


def get(ticker):
    """Chỉ số theo mã (HOSE:VN30, không phân biệt hoa thường), None nếu không phải chỉ số trong danh sách."""
    return INDEXES.get((ticker or "").upper())


def description(ix):
    return f"Chỉ số {ix.name}: {ix.desc}"


def _item(ix):
    return {"ticker": ix.ticker, "symbol": ix.symbol, "description": description(ix), "exchange": ix.exchange,
            "currency": None}


def search(text):
    """Gợi ý chỉ số theo chữ gõ, không phân biệt dấu: "vn30", "mid cap", "vốn hóa nhỏ", "hnx". Gõ "chỉ số" ra cả danh sách.

    Chữ gõ ngắn chỉ khớp phần đầu mã; từ MIN_KEYWORD ký tự thì khớp cả đầu các từ của tên, từ khóa (_keywords).
    """
    q = _norm(text)
    if q in LIST_ALL:
        return [_item(ix) for ix in INDEXES.values()]
    if len(q) < 2:
        return []
    found = [ix for ix in INDEXES.values()
             if ix.symbol.startswith(q) or (len(q) >= MIN_KEYWORD and any(k.startswith(q) for k in ix.keywords))]
    found.sort(key=lambda ix: not ix.symbol.startswith(q))  # sort giữ thứ tự: khớp phần đầu mã đứng trước
    return [_item(ix) for ix in found[:MAX_SUGGEST]]


def splice(recent, older):
    """Ghép nến VNDirect cũ hơn phiên đầu của nến DNSE vào trước: (nến, ngày bắt đầu nến DNSE "dd/mm/yyyy" hoặc None
    nếu không thêm được phiên nào)."""
    if not recent:
        return older, None
    first = recent[0]["time"]
    head = [c for c in older if c["time"] < first]
    if not head:
        return recent, None
    return head + recent, datetime.fromtimestamp(first, timezone.utc).strftime("%d/%m/%Y")


def repair(candles):
    """Cắt râu nến lỗi (dài hơn MAX_WICK so với thân) về thân nến, vì không biết giá thật: (nến, số nến đã sửa).
    Không sửa tại chỗ: danh sách của nguồn đang nằm trong bộ nhớ đệm."""
    out, fixed = [], 0
    for c in candles:
        top, bottom = max(c["open"], c["close"]), min(c["open"], c["close"])
        high = c["high"] if c["high"] <= top * (1 + MAX_WICK) else top
        low = c["low"] if c["low"] >= bottom * (1 - MAX_WICK) else bottom
        if high != c["high"] or low != c["low"]:
            fixed += 1
            c = {**c, "high": high, "low": low}
        out.append(c)
    return out, fixed


def _r2(v):
    return None if v is None else round(v, 2)


def info(ix, candles, source):
    """Thông số cho đầu trang và thanh thông tin, tính từ nến ngày (cũ -> mới, giá theo điểm), cùng tên trường với
    /api/symbol của mã thường. Dùng cho chỉ số TradingView không có; `source` là nguồn nến (ghi rõ trong phản hồi)."""
    last = candles[-1] if candles else {}
    prev = candles[-2] if len(candles) > 1 else None
    closes = [c["close"] for c in candles]
    year = candles[-YEAR_SESSIONS:]
    change = last["close"] - prev["close"] if prev else None
    return {
        "ticker": ix.ticker,
        "symbol": ix.symbol,
        "exchange": ix.exchange,
        "type": "index",
        "currency": None,
        "description": description(ix),
        "source": source,
        "time": last.get("time"),
        "price": _r2(last.get("close")),
        "change": _r2(change),
        "change_pct": round(change / prev["close"] * 100, 2) if prev and prev["close"] else None,
        "open": _r2(last.get("open")),
        "high": _r2(last.get("high")),
        "low": _r2(last.get("low")),
        "volume": last.get("volume"),
        "high_52w": _r2(max((c["high"] for c in year), default=None)),
        "low_52w": _r2(min((c["low"] for c in year), default=None)),
        "sma20": _r2(sma(closes, 20)[-1] if closes else None),
        "sma50": _r2(sma(closes, 50)[-1] if closes else None),
        "rsi": _r2(rsi(closes, 14)[-1] if closes else None),
    }
