"""Giá realtime toàn thị trường từ bảng giá VPS (API nội bộ của banggia.vps.com.vn) — dùng cho RRG.

Toàn bộ phần gọi VPS nằm trong file này. Đây là API KHÔNG công bố (dùng cho web bảng giá của VPS),
có thể đổi/chặn bất cứ lúc nào; VPS chặn theo IP nếu mở nhiều kết nối hoặc kết nối lại dồn dập.
Vì vậy client này cố tình "lịch sự":

- Chỉ MỘT kết nối Socket.IO cho cả app (luồng nền), không bao giờ mở song song.
- Đăng ký mã (sự kiện ``regs``) theo cụm ``chunk_size`` mã, cách nhau ``chunk_delay`` giây, và chỉ
  gửi lúc vừa kết nối — không gửi lại liên tục.
- Kết nối lại giãn dần 3 -> 6 -> 15 -> 30 -> 60 giây; bị chặn (HTTP 429/403) thì chờ 10 phút.
  Kết nối chỉ được coi là "ổn" (reset bậc chờ) sau khi sống đủ ``stable_after`` giây, để server
  nhận rồi ngắt ngay cũng không tạo vòng lặp kết nối lại nhanh.
- Tự đóng khi không ai dùng quá ``idle_timeout`` giây.

Giao thức (đã kiểm tra bằng kết nối thật ngày 14/12/2026):
    wss://bgdatafeed.vps.com.vn/socket.io/?EIO=4&transport=websocket  (header Origin banggia.vps.com.vn)
    server "0{...pingInterval...}"  -> client "40"  -> server "40{sid}"
    client 42["regs", "{\"action\":\"join\",\"list\":\"FPT,HPG\"}"]  -> 42["connection_status", {"rs":"Success"}]
    server 42["stock", {"data": {"sym","lastPrice","hp","lp","openPrice","totalVol",...}}] (khớp lệnh lô chẵn)
    server 42["index", {"data": {"mc","cIndex","oIndex",...}}] (chỉ số)
    server "2" (ping) -> client "3" (pong)
Các sự kiện khác (board = bước giá/nước ngoài, soddlot = LÔ LẺ, spt = thỏa thuận, stockps, aggregate*...)
bị bỏ qua mà không parse: riêng board đã ~1000 gói/phút cho 20 mã, và giá lô lẻ không phải giá khớp.
Gói `stock` chỉ có trường vừa đổi (không có r/c/f): tham chiếu lấy từ ảnh chụp REST.
REST ảnh chụp: https://bgapidatafeed.vps.com.vn/getliststockdata/<mã,...>, /getlistindexdetail/<mã chỉ số>
Trang Bảng giá (services/board.py, đo 01/01/2027) dùng thêm: /getlistallstock (danh mục mọi mã, 1 MB, còn cả mã đã hủy),
/getpsalldatalsnapshot/<mã phái sinh,...>; trái phiếu đại chúng lấy bằng getliststockdata (388 mã hỏi, 108 mã còn giao dịch trả
về), trái phiếu riêng lẻ trả rỗng; /getlistindexdetail/10,11,03 (VNINDEX, VN30, UPCOM): vol, value đã gồm thỏa thuận, đúng số bảng
điện công ty chứng khoán (đối chiếu 31/12/2026: 652.638.560 CP, 11.600,705 tỷ, 239 tăng, 233 giảm). Chỉ REST, không đụng Socket.IO.
Sổ lệnh của thanh thông tin (order_book) cũng lấy từ ảnh chụp REST này, mỗi mã tối đa một lần mỗi BOOK_TTL giây,
không đụng tới kết nối Socket.IO.

Giá tham chiếu, trần, sàn của PHIÊN (session_quotes): chỉ nhận từ ảnh chụp chụp trong REF_FROM – REF_UNTIL giờ Việt Nam và
ghi kèm ngày. Ngoài khoảng đó bảng giá có thể còn tham chiếu của phiên trước (sáng sớm) hoặc đã có tham chiếu của phiên sau
(tối, DNSE công bố khoảng 20:45). Kết nối mở từ trước giờ đó thì khi vào khoảng này tự chụp lại một lần, không cần nối lại.

Đơn vị: giá cổ phiếu theo nghìn đồng (x1000); chỉ số giữ nguyên điểm. Khối lượng trong ảnh chụp (lot, bước giá g1-g6,
fBVol, fSVolume, fRoom) theo lô 10 cổ phiếu (x10), giá trị fBValue, fSValue theo nghìn đồng (x1000): đối chiếu FPT ngày
24/12/2026 với DNSE (lot 247.100 = totalVolumeTraded) và VNDirect (fBVol 82.435 x10 ~ buyVol 801.754 cp, fRoom x10 = currentRoom).
"""

import asyncio
import json
import logging
import threading
import time
from datetime import datetime, timedelta, timezone

import requests

log = logging.getLogger(__name__)

WS_URL = "wss://bgdatafeed.vps.com.vn/socket.io/?EIO=4&transport=websocket"
API_URL = "https://bgapidatafeed.vps.com.vn"
HEADERS = {
    "Origin": "https://banggia.vps.com.vn",
    "Referer": "https://banggia.vps.com.vn/",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
}
PRICE_UNIT = 1000
VOLUME_UNIT = 10  # khối lượng trong ảnh chụp: lô 10 cổ phiếu
VALUE_UNIT = 1000  # giá trị khối ngoại: nghìn đồng
BOOK_SIDES = (("bids", (1, 2, 3)), ("asks", (4, 5, 6)))  # g1-g3: ba giá mua tốt nhất, g4-g6: ba giá bán tốt nhất
# Trang Bảng giá: (hệ số giá, hệ số khối lượng) theo loại mã. Cùng một API nhưng khác đơn vị, đối chiếu phiên 31/12/2026: hợp đồng
# tương lai theo điểm và theo hợp đồng (41I1H1000 lot 173.742 = nmVolume VNDirect); trái phiếu giá nghìn đồng nhưng khối lượng
# từng trái phiếu, không phải lô 10 (CII425021: NN mua 250 x 91.080 đ = fBValue 22.770,75 nghìn đồng).
BOARD_UNITS = {"future": (1, 1), "bond": (PRICE_UNIT, 1)}
NO_CEILING = 999_999  # nghìn đồng: trái phiếu không có giá trần, VPS ghi 999999.999
# giây chờ nối máy chủ khi lấy bảng giá: một địa chỉ của VPS không trả lời thì sang địa chỉ kế, không đợi Windows bỏ cuộc sau 21 giây
BOARD_CONNECT_TIMEOUT = 4.0
BOOK_TTL = 3.0  # giây: sổ lệnh một mã hỏi VPS tối đa một lần mỗi 3 giây dù nhiều người cùng xem
BOOK_CACHE_MAX = 200  # mã: giữ sổ lệnh gần nhất của tối đa chừng này mã

# Mã chỉ số của VPS (trường "mc" / "hashValue") -> tên chỉ số dùng trong app.
INDEX_CODES = {"10": "VNINDEX", "11": "VN30", "02": "HNXINDEX", "03": "UPCOMINDEX"}

BACKOFF = (3, 6, 15, 30, 60)  # giây, theo số lần thất bại liên tiếp
BLOCKED_WAIT = 600  # giây: VPS trả 429/403 (đang chặn IP) -> chờ hẳn 10 phút
SNAPSHOT_EVERY = 300  # giây: ảnh chụp REST tối đa một lần mỗi 5 phút
VN_TZ = timezone(timedelta(hours=7))
REF_FROM, REF_UNTIL = (8, 45), (20, 0)  # giờ Việt Nam: ảnh chụp trong khoảng này mới là tham chiếu của phiên hôm nay
_WANTED = ('42["stock"', '42["index"')  # chỉ hai sự kiện này được parse (stockps không khớp: thiếu dấu ")


class VpsError(Exception):
    """Lỗi khi gọi VPS."""


class VpsBlocked(VpsError):
    """VPS từ chối vì giới hạn tần suất / chặn IP (HTTP 429, 403)."""


def _num(v):
    """Số từ VPS (có khi là chuỗi "47.9", "3.05E7", rỗng hoặc null)."""
    if v is None or v == "" or isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _vnd(v):
    n = _num(v)
    return int(round(n * PRICE_UNIT)) if n else None  # 0 = chưa khớp -> None


def stock_fields(d):
    """Gói cổ phiếu (REST getliststockdata hoặc sự kiện ``stock``) -> {symbol, price, ref, ...}.

    Gói realtime có thể chỉ chứa trường vừa đổi: trường thiếu trả None, người gọi giữ giá trị cũ.
    """
    sym = d.get("sym") or d.get("symbol") or d.get("hashValue")
    if not sym:
        return None
    return {
        "symbol": str(sym).upper(),
        "price": _vnd(d.get("lastPrice")),
        "ref": _vnd(d.get("r")),
        "ceiling": _vnd(d.get("c")),
        "floor": _vnd(d.get("f")),
        "high": _vnd(d.get("highPrice", d.get("hp"))),  # REST: highPrice; sự kiện stock: hp
        "low": _vnd(d.get("lowPrice", d.get("lp"))),
    }


def _shares(v):
    n = _num(v)
    return int(round(n * VOLUME_UNIT)) if n is not None else None


def _level(raw):
    """Một bước giá "47.55|1780|i" -> {"price": 47550, "volume": 17800}; không có lệnh ("0.0|0|i") -> None.

    Trong phiên ATO/ATC ô giá có thể là chữ ("ATO", "ATC"): price None, label giữ chữ đó.
    """
    parts = str(raw or "").split("|")
    if len(parts) < 2:
        return None
    volume = _num(parts[1])
    if not volume:
        return None
    price = _num(parts[0])
    level = {"price": int(round(price * PRICE_UNIT)) if price else None, "volume": int(round(volume * VOLUME_UNIT))}
    if not price:
        level["label"] = parts[0].strip().upper() or None
    return level


def book_fields(d):
    """Ảnh chụp REST của một mã -> sổ lệnh 3 bước giá mỗi bên và giao dịch khối ngoại trong phiên (đơn vị đầy đủ)."""
    out = stock_fields(d)
    if out is None:
        return None
    for side, cells in BOOK_SIDES:
        out[side] = [lv for lv in (_level(d.get(f"g{i}")) for i in cells) if lv]
    out["volume"] = _shares(d.get("lot")) or None  # 0 = chưa khớp lệnh nào
    out["last_side"] = d.get("side") if d.get("side") in ("B", "S") else None  # bên chủ động của lệnh khớp gần nhất
    value = lambda k: int(round(_num(d.get(k)) * VALUE_UNIT)) if _num(d.get(k)) is not None else None  # noqa: E731
    out["foreign"] = {
        "buy_volume": _shares(d.get("fBVol")),
        "sell_volume": _shares(d.get("fSVolume")),
        "buy_value": value("fBValue"),
        "sell_value": value("fSValue"),
        "room": _shares(d.get("fRoom")),
    }
    return out


# Dải chỉ số của trang Bảng giá. VN100, HNX không có ở đây (VPS trả null hoặc đã ngừng từ 28/12/2026)
BOARD_INDEXES = {"10": "VNINDEX", "11": "VN30", "03": "UPCOM"}


def board_index_fields(d):
    """Một chỉ số của /getlistindexdetail: điểm, khối lượng (cổ phiếu), giá trị (đồng, nguồn ghi triệu đồng) gồm cả thỏa thuận, số mã
    tăng (gồm trần), giảm (gồm sàn), đứng giá. ot = "thay đổi|%|giá trị|tăng|giảm|đứng"."""
    close, ref = _num(d.get("cIndex")), _num(d.get("oIndex"))
    counts = [int(_num(x) or 0) for x in str(d.get("ot") or "").split("|")[3:6]]
    if not close or not ref or len(counts) < 3:
        return None
    return {"close": close, "ref": ref, "change": round(close - ref, 2), "pct": round((close / ref - 1) * 100, 2),
            "volume": _num(d.get("vol")) or 0, "value": round((_num(d.get("value")) or 0) * 1e6), "up": counts[0], "down": counts[1], "flat": counts[2]}


def board_fields(d, kind="stock"):
    """Ảnh chụp REST của một mã -> dòng bảng điện (khóa như ssi.row_fields): giá đồng (phái sinh: điểm), khối lượng cổ phiếu,
    trái phiếu hoặc hợp đồng. kind: stock, etf, fund, cw, future, bond."""
    symbol = str(d.get("sym") or "").upper()
    if not symbol:
        return None
    price_unit, volume_unit = BOARD_UNITS.get(kind, (PRICE_UNIT, VOLUME_UNIT))

    def price(v):
        n = _num(v)
        if not n or n >= NO_CEILING:
            return None
        return round(n, 2) if price_unit == 1 else int(round(n * price_unit))

    def volume(v):
        n = _num(v)
        return int(round(n * volume_unit)) if n else None

    def level(raw):
        parts = str(raw or "").split("|")
        size = volume(parts[1]) if len(parts) > 1 else None
        return (price(parts[0]), size) if size else (None, None)

    total, average = volume(d.get("lot")), _num(d.get("avePrice"))
    return {
        "symbol": symbol, "kind": kind, "name": "",
        "ref": price(d.get("r")), "ceiling": price(d.get("c")), "floor": price(d.get("f")),
        "price": price(d.get("lastPrice")), "last": volume(d.get("lastVolume")),
        "high": price(d.get("highPrice")), "low": price(d.get("lowPrice")), "volume": total,
        # VPS không có giá trị khớp: giá bình quân x khối lượng. Phái sinh: điểm x hợp đồng x 100.000 đ (giá trị danh nghĩa)
        "value": int(round(total * average * (100_000 if kind == "future" else price_unit))) if total and average else None,
        "bids": [level(d.get(f"g{i}")) for i in (1, 2, 3)], "asks": [level(d.get(f"g{i}")) for i in (4, 5, 6)],
        "foreign_buy": volume(d.get("fBVol")), "foreign_sell": volume(d.get("fSVolume")), "room": volume(d.get("fRoom")),
        "foreign_net": None, "expected": False, "day": None,
        "info": f"ĐH {d['matureDate']}" if kind == "future" and d.get("matureDate") else None,
    }


def bar_fields(d):
    """Ảnh chụp REST của một mã -> nến phiên hiện tại (đơn vị đầy đủ) cho bộ lọc, hoặc None nếu chưa khớp lệnh nào.

    openPrice, highPrice, lowPrice, lastPrice theo nghìn đồng; lot theo lô 10 cổ phiếu (đối chiếu FPT 25/12/2026 10:15:
    openPrice "45.7", lot 127.130). foreign_net: giá trị mua − bán của khối ngoại trong phiên (đồng)."""
    out = stock_fields(d)
    if out is None:
        return None
    volume = _shares(d.get("lot"))
    if not out["price"] or not volume:
        return None
    value = lambda k: _num(d.get(k)) * VALUE_UNIT if _num(d.get(k)) is not None else None  # noqa: E731
    buy, sell = value("fBValue"), value("fSValue")
    return {
        "symbol": out["symbol"],
        "open": _vnd(d.get("openPrice")) or out["price"],
        "high": out["high"] or out["price"],
        "low": out["low"] or out["price"],
        "close": out["price"],
        "volume": volume,
        "ref": out["ref"],
        "foreign_net": buy - sell if buy is not None and sell is not None else None,
    }


def _vn_now():
    return datetime.now(VN_TZ)


def ref_day():
    """Ngày (ISO, giờ Việt Nam) mà giá tham chiếu chụp lúc này thuộc về; None nếu ngoài REF_FROM – REF_UNTIL."""
    now = _vn_now()
    return now.date().isoformat() if REF_FROM <= (now.hour, now.minute) < REF_UNTIL else None


def index_fields(d):
    """Gói chỉ số -> {name, value, prior} (điểm)."""
    name = INDEX_CODES.get(str(d.get("mc") or d.get("hashValue") or ""))
    if not name:
        return None
    return {"name": name, "value": _num(d.get("cIndex")), "prior": _num(d.get("oIndex"))}


def _payload(args):
    """Socket.IO gửi [tên, {"data": {...}}] (có khi data là chuỗi JSON hoặc dict trần)."""
    if not args:
        return None
    p = args[0]
    if isinstance(p, str):
        try:
            p = json.loads(p)
        except ValueError:
            return None
    if isinstance(p, dict) and isinstance(p.get("data"), (dict, str)):
        p = p["data"]
        if isinstance(p, str):
            try:
                p = json.loads(p)
            except ValueError:
                return None
    return p if isinstance(p, dict) else None


class VpsFeed:
    """Một kết nối Socket.IO tới VPS, giữ giá mới nhất của cả danh sách mã (an toàn đa luồng)."""

    def __init__(
        self,
        *,
        ws_url=WS_URL,
        api_url=API_URL,
        chunk_size=300,
        chunk_delay=0.4,
        rest_chunk=100,
        timeout=10.0,
        idle_timeout=900.0,
        stable_after=60.0,
        connect_timeout=15.0,
    ):
        self._ws_url = ws_url
        self._api_url = api_url.rstrip("/")
        self._chunk_size = chunk_size
        self._chunk_delay = chunk_delay
        self._rest_chunk = rest_chunk
        self._timeout = timeout
        self._idle_timeout = idle_timeout
        self._stable_after = stable_after
        self._connect_timeout = connect_timeout
        self._http = requests.Session()
        self._http.headers.update(HEADERS)

        self._lock = threading.Lock()
        self._symbols = []  # danh sách mã cần theo dõi
        self._stocks = {}  # mã -> {price, ref, ceiling, floor, high, low, time, session: {day, ref, ceiling, floor}}
        self._indexes = {}  # tên chỉ số -> {value, prior, time}
        self._status = {"state": "idle", "error": None}
        self._last_access = 0.0
        self._last_event = None  # time.time() gói realtime gần nhất
        self._version = 0  # tăng mỗi khi giá/trạng thái đổi — để luồng SSE biết khi nào cần đẩy
        self._last_snapshot = float("-inf")
        self._refs_day = None  # ngày của lần chụp tham chiếu phiên gần nhất (xem ref_day)
        self._thread = None
        self._closing = False
        self._sleep_event = None  # threading.Event để close() đánh thức luồng đang chờ
        self._books = {}  # mã -> (time.monotonic() lúc lấy, sổ lệnh hoặc None)
        self._books_blocked_until = 0.0  # time.monotonic(): VPS vừa chặn thì không hỏi sổ lệnh trước lúc này

    # ----- API công khai -----
    def ensure_running(self, symbols):
        """Đặt danh sách mã cần theo dõi và bật kết nối nếu chưa chạy. Gọi mỗi lần có người dùng."""
        symbols = sorted({s.upper() for s in symbols if s})
        with self._lock:
            self._last_access = time.monotonic()
            changed = symbols != self._symbols
            self._symbols = symbols
            start = self._thread is None or not self._thread.is_alive()
            if start:
                self._closing = False
                self._status = {"state": "connecting", "error": None}  # để người gọi biết sắp có giá
                self._version += 1
                self._sleep_event = threading.Event()
                self._thread = threading.Thread(target=self._thread_main, name="vps-feed", daemon=True)
                self._thread.start()
        if changed and not start:
            log.info("VPS: danh sách mã đổi (%d mã), áp dụng ở lần kết nối kế tiếp", len(symbols))
        return start

    def prices(self):
        """{mã: giá VND} — giá khớp gần nhất; mã chưa khớp trong phiên lấy giá tham chiếu."""
        with self._lock:
            out = {}
            for sym, st in self._stocks.items():
                p = st.get("price") or st.get("ref")
                if p:
                    out[sym] = p
            return out

    def session_quotes(self, day):
        """{mã: {price, ref, ceiling, floor}} (VND) của các mã có tham chiếu chụp trong phiên ngày `day` (ISO).

        price: giá khớp gần nhất, chưa khớp thì bằng tham chiếu. Như bảng giá: % phiên = price / ref − 1."""
        with self._lock:
            out = {}
            for sym, st in self._stocks.items():
                ses = st.get("session")
                if ses and ses["day"] == day:
                    out[sym] = {"price": st.get("price") or ses["ref"], "ref": ses["ref"], "ceiling": ses.get("ceiling"), "floor": ses.get("floor")}
            return out

    def session_refs(self, symbols):
        """{mã: {ref, ceiling, floor, day}} (đồng) của phiên hôm nay: dự phòng cho giá realtime DNSE khi REST của DNSE lỗi.

        Lấy từ ảnh chụp đang có; mã còn thiếu hỏi REST gộp theo cụm, không mở kết nối Socket.IO và không ghi vào giá của RRG.
        Ngoài giờ lấy tham chiếu (ref_day) thì trả rỗng. Người gọi giữ kết quả cả ngày. Ném VpsError khi lỗi."""
        day = ref_day()
        if day is None:
            return {}
        have = self.session_quotes(day)
        out = {s: {"day": day, **{k: have[s][k] for k in ("ref", "ceiling", "floor")}} for s in symbols if s in have}
        missing = [s for s in symbols if s not in have]
        try:
            rows = self._stock_rows(missing) if missing else []
        except VpsError as exc:
            if not out:
                raise
            log.warning("VPS: chưa lấy được tham chiếu của %d mã: %s", len(missing), exc)
            rows = []
        for row in rows:
            f = stock_fields(row)
            if f and f["ref"]:
                out[f["symbol"]] = {"day": day, "ref": f["ref"], "ceiling": f["ceiling"], "floor": f["floor"]}
        return out

    def version(self):
        """Số tăng dần mỗi khi có giá mới hoặc trạng thái kết nối đổi."""
        with self._lock:
            return self._version

    def index(self, name="VNINDEX"):
        with self._lock:
            st = self._indexes.get(name)
            return dict(st) if st else None

    def status(self):
        with self._lock:
            return dict(
                self._status,
                symbols=len(self._symbols),
                priced=sum(1 for s in self._stocks.values() if s.get("price") or s.get("ref")),
                last_event=self._last_event,
                refs_day=self._refs_day,
            )

    def close(self):
        self._closing = True
        if self._sleep_event:
            self._sleep_event.set()

    # ----- Nội bộ: trạng thái -----
    def _set_status(self, state, error=None):
        with self._lock:
            self._status = {"state": state, "error": error}
            self._version += 1

    def _merge_stock(self, d, realtime, day=None):
        """day: ngày của phiên mà tham chiếu trong gói này thuộc về (ảnh chụp trong giờ, xem ref_day)."""
        f = stock_fields(d)
        if not f:
            return
        with self._lock:
            st = self._stocks.setdefault(f["symbol"], {})
            st.update({k: v for k, v in f.items() if v is not None and k != "symbol"})
            if day and f["ref"]:
                st["session"] = {"day": day, "ref": f["ref"], "ceiling": f["ceiling"], "floor": f["floor"]}
            st["time"] = time.time()
            self._version += 1
            if realtime:
                self._last_event = st["time"]

    def _merge_index(self, d, realtime):
        f = index_fields(d)
        if not f or f["value"] is None:
            return
        with self._lock:
            st = self._indexes.setdefault(f["name"], {})
            st.update({k: v for k, v in f.items() if v is not None and k != "name"})
            st["time"] = time.time()
            self._version += 1
            if realtime:
                self._last_event = st["time"]

    def _idle(self):
        with self._lock:
            return time.monotonic() - self._last_access > self._idle_timeout

    # ----- REST ảnh chụp -----
    def _get(self, path, timeout=None):
        try:
            resp = self._http.get(self._api_url + path, timeout=timeout or self._timeout)
        except requests.RequestException as exc:
            raise VpsError(f"Không gọi được VPS: {exc}") from exc
        if resp.status_code in (403, 429):
            raise VpsBlocked(f"VPS từ chối (HTTP {resp.status_code})")
        if resp.status_code >= 400:
            raise VpsError(f"VPS trả lỗi HTTP {resp.status_code}")
        try:
            return resp.json()
        except ValueError as exc:
            raise VpsError("VPS trả dữ liệu không hợp lệ") from exc

    def snapshot(self, symbols):
        """Lấy giá hiện tại qua REST (theo cụm, nghỉ giữa các cụm). Ném VpsBlocked nếu bị chặn."""
        self._last_snapshot = time.monotonic()
        day = ref_day()
        for i in range(0, len(symbols), self._rest_chunk):
            if self._closing:
                return
            chunk = symbols[i : i + self._rest_chunk]
            for row in self._get("/getliststockdata/" + ",".join(chunk)) or []:
                if isinstance(row, dict):
                    self._merge_stock(row, realtime=False, day=day)
            if i + self._rest_chunk < len(symbols):
                time.sleep(self._chunk_delay)
        for row in self._get("/getlistindexdetail/" + ",".join(INDEX_CODES)) or []:
            if isinstance(row, dict):
                self._merge_index(row, realtime=False)
        if day:
            with self._lock:
                self._refs_day = day
                self._version += 1

    def order_book(self, symbol):
        """Sổ lệnh 3 bước giá + khối ngoại trong phiên của một mã (xem book_fields), None nếu VPS không có mã này.

        Ảnh chụp REST, không mở kết nối Socket.IO; giữ BOOK_TTL giây cho mọi người xem. VPS báo chặn (VpsBlocked)
        thì không hỏi lại trong BLOCKED_WAIT giây. Ném VpsError khi lỗi.
        """
        symbol = symbol.upper()
        now = time.monotonic()
        with self._lock:
            if now < self._books_blocked_until:
                raise VpsBlocked("VPS đang tạm chặn, thử lại sau ít phút")
            hit = self._books.get(symbol)
            if hit and now - hit[0] < BOOK_TTL:
                return hit[1]
        try:
            rows = self._get("/getliststockdata/" + symbol) or []
        except VpsBlocked:
            with self._lock:
                self._books_blocked_until = time.monotonic() + BLOCKED_WAIT
            raise
        row = next((r for r in rows if isinstance(r, dict) and str(r.get("sym") or "").upper() == symbol), None)
        book = book_fields(row) if row else None
        with self._lock:
            if len(self._books) >= BOOK_CACHE_MAX and symbol not in self._books:
                self._books.pop(min(self._books, key=lambda k: self._books[k][0]))
            self._books[symbol] = (time.monotonic(), book)
        return book

    def market_bars(self, symbols):
        """Nến phiên hiện tại của nhiều mã qua REST (bar_fields), cho bộ lọc và trang Tín hiệu: {mã: nến}.

        Chỉ dùng REST theo cụm rest_chunk mã, nghỉ chunk_delay giây giữa các cụm, không đụng kết nối Socket.IO. Người gọi
        giữ kết quả vài phút (filters.LIVE_TTL), nên cả thị trường (~1.500 mã, 15 cụm) chỉ hỏi VPS vài lần mỗi giờ.
        VPS báo chặn thì không hỏi lại trong BLOCKED_WAIT giây (dùng chung mốc với sổ lệnh). Ném VpsError khi lỗi."""
        out = {}
        for row in self._stock_rows(symbols):
            bar = bar_fields(row)
            if bar:
                out[bar["symbol"]] = bar
        return out

    def listing(self):
        """Danh mục mọi mã VPS biết: [{symbol, name, exchange, type}]; type: S cổ phiếu, E ETF, W chứng quyền, D phái sinh, T trái
        phiếu đại chúng, R trái phiếu riêng lẻ. Có cả mã đã hủy niêm yết; không giữ cache (services/board.py giữ cả ngày)."""
        return [{"symbol": str(r["stock_code"]).upper(), "name": r.get("name_vn") or "", "exchange": r.get("post_to") or "", "type": r.get("type")}
                for r in self._guarded("/getlistallstock", self._board_timeout()) or [] if isinstance(r, dict) and r.get("stock_code")]

    def board_rows(self, symbols, kind="stock"):
        """Dòng bảng điện (board_fields) của nhiều mã cùng loại, REST theo cụm; mã VPS không còn giao dịch thì không có dòng."""
        timeout = self._board_timeout()
        if kind == "future":
            raw = self._guarded("/getpsalldatalsnapshot/" + ",".join(symbols), timeout) or []
        else:
            raw = self._stock_rows(symbols, timeout)
        return [r for r in (board_fields(d, kind) for d in raw if isinstance(d, dict)) if r]

    def index_board(self):
        """{mã chỉ số: board_index_fields} của dải chỉ số trang Bảng giá, một lần gọi. VPS đang chặn thì báo lỗi ngay, không gọi thêm."""
        with self._lock:
            if time.monotonic() < self._books_blocked_until:
                raise VpsBlocked("VPS đang tạm chặn, thử lại sau ít phút")
        raw = self._guarded("/getlistindexdetail/" + ",".join(BOARD_INDEXES), self._board_timeout()) or []
        rows = {BOARD_INDEXES[d["mc"]]: board_index_fields(d) for d in raw if isinstance(d, dict) and d.get("mc") in BOARD_INDEXES}
        if not rows.get("VNINDEX"):
            raise VpsError("VPS không trả chỉ số")
        return {k: v for k, v in rows.items() if v}

    def _board_timeout(self):
        return min(BOARD_CONNECT_TIMEOUT, self._timeout), self._timeout

    def _guarded(self, path, timeout=None):
        """Một lần gọi REST; dùng chung mốc nghỉ với sổ lệnh khi VPS báo chặn."""
        with self._lock:
            if time.monotonic() < self._books_blocked_until:
                raise VpsBlocked("VPS đang tạm chặn, thử lại sau ít phút")
        try:
            return self._get(path, timeout) if timeout else self._get(path)
        except VpsBlocked:
            with self._lock:
                self._books_blocked_until = time.monotonic() + BLOCKED_WAIT
            raise

    def _stock_rows(self, symbols, timeout=None):
        """Ảnh chụp REST của nhiều mã theo cụm rest_chunk, nghỉ chunk_delay giữa các cụm. Bị chặn thì nghỉ BLOCKED_WAIT giây."""
        out = []
        symbols = sorted({s.upper() for s in symbols if s})
        for i in range(0, len(symbols), self._rest_chunk):
            rows = self._guarded("/getliststockdata/" + ",".join(symbols[i : i + self._rest_chunk]), timeout) or []
            out += [row for row in rows if isinstance(row, dict)]
            if i + self._rest_chunk < len(symbols):
                time.sleep(self._chunk_delay)
        return out

    def _refs_due(self):
        """Đang trong giờ lấy tham chiếu mà chưa chụp cho hôm nay, và đã qua SNAPSHOT_EVERY từ lần chụp trước."""
        day = ref_day()
        return bool(day) and day != self._refs_day and time.monotonic() - self._last_snapshot >= SNAPSHOT_EVERY

    # ----- Luồng nền -----
    def _sleep(self, seconds):
        """Ngủ nhưng thức dậy ngay nếu close()."""
        self._sleep_event.wait(seconds)

    def _thread_main(self):
        failures = 0
        while not self._closing:
            if self._idle():
                log.info("VPS: không còn ai dùng, đóng kết nối")
                self._set_status("idle")
                return
            with self._lock:
                symbols = list(self._symbols)
            started = time.monotonic()
            try:
                self._set_status("connecting")
                # Ảnh chụp REST để có giá ngay (kể cả giờ nghỉ / sau phiên), tối đa 5 phút một lần
                # dù kết nối lại nhiều lần.
                if time.monotonic() - self._last_snapshot >= SNAPSHOT_EVERY:
                    try:
                        self.snapshot(symbols)
                    except VpsBlocked:
                        raise
                    except VpsError as exc:
                        log.warning("VPS: không lấy được ảnh chụp REST: %s", exc)
                asyncio.run(self._session(symbols))
                if self._closing or self._idle():
                    continue
                raise VpsError("VPS đóng kết nối")
            except VpsBlocked as exc:
                log.warning("VPS: %s — chờ %ss rồi mới thử lại", exc, BLOCKED_WAIT)
                self._set_status("blocked", f"{exc}; thử lại sau {BLOCKED_WAIT // 60} phút")
                failures = len(BACKOFF)
                self._sleep(BLOCKED_WAIT)
                continue
            except Exception as exc:  # noqa: BLE001  mạng/giao thức: thử lại có giãn cách
                if time.monotonic() - started >= self._stable_after:
                    failures = 0  # đã chạy ổn một lúc: lỗi này là rớt mạng bình thường
                wait = BACKOFF[min(failures, len(BACKOFF) - 1)]
                failures += 1
                log.warning("VPS mất kết nối: %s (thử lại sau %ss)", exc, wait)
                self._set_status("error", f"Mất kết nối VPS, thử lại sau {wait}s: {exc}")
                self._sleep(wait)
        self._set_status("idle")

    async def _session(self, symbols):
        from websockets.asyncio.client import connect
        from websockets.exceptions import InvalidStatus

        try:
            ws = await connect(
                self._ws_url,
                additional_headers=HEADERS,
                open_timeout=self._connect_timeout,
                ping_interval=None,  # Engine.IO tự có ping/pong ("2"/"3")
                close_timeout=5,
                max_size=2**22,
            )
        except InvalidStatus as exc:
            code = exc.response.status_code
            if code in (403, 429):
                raise VpsBlocked(f"VPS từ chối bắt tay (HTTP {code})") from exc
            raise
        async with ws:
            opening = await asyncio.wait_for(ws.recv(), self._connect_timeout)
            if not str(opening).startswith("0"):
                raise VpsError(f"Gói mở đầu Engine.IO lạ: {str(opening)[:60]!r}")
            cfg = json.loads(str(opening)[1:] or "{}")
            # Không nghe gì quá pingInterval + pingTimeout -> coi như kết nối chết.
            dead_after = (cfg.get("pingInterval", 25000) + cfg.get("pingTimeout", 20000)) / 1000 + 5
            await ws.send("40")
            while True:
                pkt = str(await asyncio.wait_for(ws.recv(), self._connect_timeout))
                if pkt.startswith("40"):
                    break
                if pkt.startswith("44"):
                    raise VpsError(f"VPS từ chối namespace: {pkt[:120]}")
            for i in range(0, len(symbols), self._chunk_size):
                chunk = ",".join(symbols[i : i + self._chunk_size])
                await ws.send("42" + json.dumps(["regs", json.dumps({"action": "join", "list": chunk})]))
                await asyncio.sleep(self._chunk_delay)
            self._set_status("connected")
            log.info("VPS: đã đăng ký %d mã trên một kết nối", len(symbols))

            last_seen = time.monotonic()
            refs = None  # ảnh chụp tham chiếu đang chạy trong luồng phụ, để vẫn trả lời ping
            while not self._closing:
                if refs is None and self._refs_due():
                    refs = asyncio.ensure_future(asyncio.to_thread(self.snapshot, symbols))
                elif refs is not None and refs.done():
                    exc, refs = refs.exception(), None
                    if isinstance(exc, VpsBlocked):
                        raise exc
                    if exc:
                        log.warning("VPS: không chụp được tham chiếu của phiên: %s", exc)
                try:
                    pkt = await asyncio.wait_for(ws.recv(), timeout=5)
                except asyncio.TimeoutError:
                    if time.monotonic() - last_seen > dead_after:
                        raise VpsError("VPS im lặng quá lâu (mất ping)") from None
                    if self._idle():
                        return
                    continue
                last_seen = time.monotonic()
                await self._handle(ws, str(pkt))

    async def _handle(self, ws, pkt):
        if pkt == "2":  # Engine.IO ping
            await ws.send("3")
        elif pkt.startswith("42"):
            if not pkt.startswith(_WANTED):
                return  # board, soddlot (lô lẻ), spt... : không dùng, khỏi tốn công parse
            try:
                event = json.loads(pkt[2:])
            except ValueError:
                return
            if not isinstance(event, list) or not event:
                return
            name, data = event[0], _payload(event[1:])
            if data is None:
                return
            if name == "stock":
                self._merge_stock(data, realtime=True)
            elif name == "index":
                self._merge_index(data, realtime=True)
        elif pkt.startswith("41") or pkt == "1":  # server ngắt namespace / đóng Engine.IO
            raise VpsError("VPS yêu cầu ngắt kết nối")
