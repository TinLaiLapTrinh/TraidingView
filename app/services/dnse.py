"""Giá khớp lệnh realtime từ DNSE OpenAPI (API chính thức, xác thực bằng API key/secret).

Toàn bộ phần gọi DNSE nằm trong file này.

WebSocket ``wss://ws-openapi.dnse.com.vn/v1/stream?encoding=json``
    1. Máy chủ gửi ``{"action": "welcome"}``; phải xác thực trong 30 giây.
    2. Gửi ``{"action": "auth", "api_key", "signature", "timestamp", "nonce"}`` với
       ``signature = hex(HMAC-SHA256(secret, f"{api_key}:{timestamp}:{nonce}"))``.
       Trả ``auth_success`` kèm giới hạn (``rate_limit.subscriptions_max``, đang là 100).
    3. Đăng ký ``{"action": "subscribe", "channels": [{"name": "tick.G1.json", "symbols": [...]}]}``.
       G1 = bảng lô chẵn. Mỗi lệnh khớp đẩy về một gói ``T = "t"``.
       Nến: kênh ``ohlc.<khung>.json`` (1, 5, 15, 30, 1H, 1D...), mỗi lệnh khớp đẩy về nến đang
       chạy ``T = "b"`` (open/high/low/close/volume, time = đầu nến). Xem ``bar_fields``.
    4. Máy chủ gửi ``{"action": "ping"}`` định kỳ, phải trả ``{"action": "pong"}``.

REST ``https://openapi.dnse.com.vn`` (ký kiểu HTTP Signature, HMAC-SHA256, base64)
    ``/price/<mã>/secdef``          giá tham chiếu / trần / sàn của phiên
    ``/price/<mã>/trades/latest``   lệnh khớp gần nhất (ảnh chụp lúc bắt đầu theo dõi)
    ``/price/<mã>/trades``          nhật ký lệnh khớp (from/to unix giây, tối đa ~1 ngày, 1000 lệnh/trang,
                                    lật trang bằng nextPageToken) -> dựng nến giây (DNSE không có kênh nến giây)

Nến 1 giờ trong quá khứ và nến ngày của chỉ số: ``https://services.entrade.com.vn/chart-api/v2/ohlcs`` — API công khai
của trang biểu đồ DNSE, không cần key nhưng cũng không có cam kết chính thức. Xem ``DnseChartClient``.

Đơn vị của DNSE (đã đối chiếu với dữ liệu thật ngày 14/12/2026, mã FPT/HOSE và SHS/HNX):
    giá                    nghìn đồng        -> x1000 (khớp đơn vị đầy đủ của TradingView/VNDirect)
    totalVolumeTraded      lô 10 cổ phiếu    -> x10   (khớp khối lượng nến ngày)
    grossTradeAmount       tỷ đồng           -> x1e9
"""

import asyncio
import base64
import bisect
import hashlib
import hmac
import json
import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import quote as urlquote

import requests

from .cache import TTLCache

log = logging.getLogger(__name__)

WS_URL = "wss://ws-openapi.dnse.com.vn"
REST_URL = "https://openapi.dnse.com.vn"
CHART_URL = "https://services.entrade.com.vn/chart-api/v2/ohlcs"
API_VERSION = "2026-07-23"

PRICE_UNIT = 1000
VOLUME_UNIT = 10
VALUE_UNIT = 1_000_000_000

# Máy chủ ở nước ngoài có thể không nối được REST trong khi WebSocket vẫn chạy (EC2 Sydney, 31/12/2026: mọi lần gọi đều chờ hết
# 10 giây rồi lỗi). Lỗi mạng liền REST_DOWN_AFTER lần thì báo lỗi ngay, REST_DOWN_FOR giây sau mới gọi thử lại.
REST_DOWN_AFTER = 3
REST_DOWN_FOR = 300
REF_RETRY = 60  # giây chờ trước khi hỏi lại tham chiếu một mã vừa lỗi; nguồn dự phòng lỗi cũng nghỉ chừng này

VN_TZ = timezone(timedelta(hours=7))  # Việt Nam không đổi giờ mùa hè


class DnseError(Exception):
    """Lỗi khi gọi DNSE (mạng, phản hồi không hợp lệ)."""


class DnseDown(DnseError):
    """REST đang tạm ngừng gọi vì vừa lỗi mạng nhiều lần liền (xem REST_DOWN_AFTER)."""


class DnseAuthError(DnseError):
    """DNSE từ chối API key/secret."""


# ---------- Ký ----------
def ws_auth_message(api_key, api_secret, timestamp=None, nonce=None):
    """Gói xác thực WebSocket."""
    timestamp = int(time.time()) if timestamp is None else timestamp
    nonce = str(time.time_ns() // 1000) if nonce is None else nonce
    signature = hmac.new(
        api_secret.encode(), f"{api_key}:{timestamp}:{nonce}".encode(), hashlib.sha256
    ).hexdigest()
    return {
        "action": "auth",
        "api_key": api_key,
        "signature": signature,
        "timestamp": timestamp,
        "nonce": nonce,
    }


def rest_headers(api_key, api_secret, method, path, date=None, nonce=None):
    """Header ký cho một request REST (chữ ký chỉ phủ method + path, không phủ query)."""
    date = date or datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S %z")
    nonce = nonce or uuid.uuid4().hex
    message = f"(request-target): {method.lower()} {path}\ndate: {date}\nnonce: {nonce}"
    digest = hmac.new(api_secret.encode(), message.encode(), hashlib.sha256).digest()
    signature = urlquote(base64.b64encode(digest).decode(), safe="")
    return {
        "Date": date,
        "x-api-key": api_key,
        "version": API_VERSION,
        "X-Signature": (
            f'Signature keyId="{api_key}",algorithm="hmac-sha256",'
            f'headers="(request-target) date",signature="{signature}",nonce="{nonce}"'
        ),
    }


# ---------- Chuẩn hóa dữ liệu ----------
def epoch_ms(value):
    """Thời điểm DNSE -> unix mili giây.

    WebSocket gửi ``{"Seconds": ..., "Nanos": ...}``; REST gửi chuỗi giờ Việt Nam
    ``"2026-12-14 11:04:50.881"`` (không kèm múi giờ) hoặc ISO có ``Z``.
    """
    if value is None:
        return None
    if isinstance(value, dict):
        sec = value.get("Seconds", value.get("seconds"))
        if sec is None:
            return None
        return int(sec) * 1000 + int(value.get("Nanos", value.get("nanos", 0)) or 0) // 1_000_000
    if isinstance(value, (int, float)):
        return int(value if value > 1e12 else value * 1000)
    if isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=VN_TZ)
        return int(dt.timestamp() * 1000)
    return None


def _scaled(value, unit):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    return int(round(value * unit))


def trade_fields(msg):
    """Gói khớp lệnh (WebSocket ``T="t"`` hoặc REST trades/latest) -> field đơn vị đầy đủ."""
    return {
        "price": _scaled(msg.get("matchPrice"), PRICE_UNIT),
        "open": _scaled(msg.get("openPrice"), PRICE_UNIT),
        "high": _scaled(msg.get("highestPrice"), PRICE_UNIT),
        "low": _scaled(msg.get("lowestPrice"), PRICE_UNIT),
        "volume": _scaled(msg.get("totalVolumeTraded"), VOLUME_UNIT),
        "value": _scaled(msg.get("grossTradeAmount"), VALUE_UNIT),
        "time": epoch_ms(msg.get("time")),
    }


def secdef_fields(row):
    """Bản ghi secdef -> giá tham chiếu/trần/sàn (đơn vị đầy đủ) + thời điểm công bố."""
    return {
        "ref": _scaled(row.get("basicPrice"), PRICE_UNIT),
        "ceiling": _scaled(row.get("ceilingPrice"), PRICE_UNIT),
        "floor": _scaled(row.get("floorPrice"), PRICE_UNIT),
        "ref_time": epoch_ms(row.get("time")),
    }


QUOTE_FIELDS = ("price", "open", "high", "low", "volume", "value", "time", "ref", "ceiling", "floor")


def build_quote(symbol, state):
    """Trạng thái lưu trong bộ nhớ -> gói gửi cho trình duyệt (thêm change/change_pct)."""
    out = {"symbol": symbol, "currency": "VND"}
    out.update({k: state.get(k) for k in QUOTE_FIELDS})
    price, ref = state.get("price"), state.get("ref")
    trade_time, ref_time = state.get("time"), state.get("ref_time")
    # Tối (~20h45) DNSE đã công bố tham chiếu của phiên SAU, khi giá vẫn là của phiên trước:
    # khi đó không tính được thay đổi, để frontend giữ số của nguồn khác.
    stale_ref = trade_time is not None and ref_time is not None and ref_time > trade_time
    if price is not None and ref and not stale_ref:
        out["change"] = price - ref
        out["change_pct"] = round((price - ref) / ref * 100, 2)
    else:
        out["change"] = out["change_pct"] = None
    return out


def today_vn():
    return datetime.now(VN_TZ).date().isoformat()


# Khung thời gian của app (giống /api/history) -> tên khung trong kênh ``ohlc.<khung>`` của DNSE.
BAR_RESOLUTIONS = {"1": "1", "5": "5", "15": "15", "30": "30", "60": "1H", "D": "1D"}
_RES_FROM_DNSE = {v: k for k, v in BAR_RESOLUTIONS.items()}
DAY = 86400


def bar_fields(msg):
    """Gói nến DNSE (``T="b"``, nến đang chạy, đẩy sau mỗi lệnh khớp) -> nến cùng quy ước /api/history.

    - time: unix giây UTC của đầu nến. Nến phút/giờ của DNSE trùng mốc VNDirect; nến ngày DNSE đặt
      09:00 giờ VN còn lịch sử đặt 00:00 UTC cùng ngày -> làm tròn xuống đầu ngày UTC.
    - giá: cổ phiếu/ETF theo nghìn đồng -> x1000; chỉ số (type INDEX) giữ nguyên điểm.
    - volume: đã là cổ phiếu (khớp lệnh), không quy đổi.
    Trả None nếu khung thời gian app không dùng.
    """
    res = _RES_FROM_DNSE.get(str(msg.get("resolution")))
    start = msg.get("time")
    if res is None or not isinstance(start, (int, float)) or not msg.get("symbol"):
        return None
    start = int(start)
    if res == "D":
        start -= start % DAY

    is_index = msg.get("type") == "INDEX"

    def price(v):
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            return None
        return round(float(v), 2) if is_index else int(round(v * PRICE_UNIT))

    volume = msg.get("volume")
    return {
        "symbol": msg["symbol"],
        "resolution": res,
        "time": start,
        "open": price(msg.get("open")),
        "high": price(msg.get("high")),
        "low": price(msg.get("low")),
        "close": price(msg.get("close")),
        "volume": int(volume) if isinstance(volume, (int, float)) else None,
    }


# ---------- Nến giây: gom từ nhật ký lệnh khớp ----------
# DNSE không có kênh nến giây (kênh ohlc nhỏ nhất là 1 phút): app tự gom từng lệnh khớp thành nến.
# Lịch sử lấy từ REST /price/<mã>/trades, nến đang chạy cập nhật theo từng lệnh khớp trên kênh tick.
SECOND_RESOLUTIONS = {"1S": 1, "5S": 5, "15S": 15, "30S": 30}
TRADES_PAGE = 1000  # tối đa của DNSE cho một trang
TRADES_MAX_PAGES = 40  # ~40.000 lệnh; mã sôi động nhất cả phiên cũng chỉ vài nghìn lệnh
TAPE_LOOKBACK_DAYS = 7  # tìm phiên gần nhất có giao dịch (qua cuối tuần, nghỉ lễ ngắn)
# Chiều lệnh khớp (bên chủ động) chỉ có trong REST /price/<mã>/trades: trường side = "BUY" | "SELL"
# (đối chiếu FPT, SHS ngày 23-24/12/2026). Gói tick WebSocket mẫu ngày 14/12/2026 không có trường này.
SIDES = {"BUY": "B", "SELL": "S"}
SIDED_SYNC_EVERY = 3.0  # giây: nhật ký có chiều lệnh (sổ lệnh, mức giá) hỏi lại DNSE tối đa một lần mỗi 3 giây cho mỗi mã


def tape_trade(msg, with_side=False):
    """Lệnh khớp (WebSocket ``T="t"`` hoặc REST trades) -> (t_ms, giá, KL, tổng KL lũy kế) hoặc None.

    Giá theo đồng, khối lượng theo cổ phiếu. matchQtty và totalVolumeTraded cùng đơn vị lô 10 cp:
    trong một phiên, totalVolumeTraded của lệnh sau = của lệnh trước + matchQtty (đã đối chiếu
    toàn phiên 14/12/2026 của VIC, SHB: không sót lệnh nào).
    with_side: thêm phần tử thứ năm là bên chủ động "B" (mua) | "S" (bán) | None (nguồn không ghi).
    """
    t = epoch_ms(msg.get("time"))
    price = _scaled(msg.get("matchPrice"), PRICE_UNIT)
    qty = _scaled(msg.get("matchQtty"), VOLUME_UNIT)
    total = _scaled(msg.get("totalVolumeTraded"), VOLUME_UNIT)
    if None in (t, price, qty, total) or price <= 0 or qty <= 0:
        return None
    if with_side:
        return (t, price, qty, total, SIDES.get(msg.get("side")))
    return (t, price, qty, total)


def vn_day(t_ms):
    """Ngày giao dịch (giờ Việt Nam, YYYY-MM-DD) của một thời điểm unix mili giây."""
    return datetime.fromtimestamp(t_ms / 1000, VN_TZ).date().isoformat()


def day_start(day):
    """00:00 giờ Việt Nam của ngày `day` (date hoặc YYYY-MM-DD) -> unix giây."""
    if isinstance(day, str):
        day = datetime.strptime(day, "%Y-%m-%d").date()
    return int(datetime(day.year, day.month, day.day, tzinfo=VN_TZ).timestamp())


def aggregate(trades, step):
    """Gom lệnh khớp (theo thứ tự) thành nến `step` giây: time = unix giây đầu nến.

    Chỉ có nến ở những khoảng có lệnh khớp (không tạo nến rỗng), giống nến giây của TradingView.
    """
    out = []
    for t, price, qty, *_ in trades:
        start = t // 1000 // step * step
        bar = out[-1] if out else None
        if bar and bar["time"] == start:
            bar["high"] = max(bar["high"], price)
            bar["low"] = min(bar["low"], price)
            bar["close"] = price
            bar["volume"] += qty
        else:
            out.append({"time": start, "open": price, "high": price, "low": price, "close": price, "volume": qty})
    return out


class TradeTape:
    """Các lệnh khớp lô chẵn trong MỘT phiên của một mã, xếp theo tổng KL lũy kế (tăng ngặt trong phiên).

    Lệnh đến từ hai nguồn chồng lấn nhau (REST lấp lịch sử, WebSocket chạy realtime): bỏ trùng theo
    tổng KL lũy kế. ``contig`` = tổng KL lũy kế tới đó nhật ký liền mạch từ đầu phiên, để lần lấp sau
    chỉ tải phần còn thiếu (vd. lúc WebSocket rớt mạng).
    """

    __slots__ = ("day", "trades", "totals", "contig")

    def __init__(self, day):
        self.day = day
        self.trades = []  # (t_ms, giá, KL, tổng KL lũy kế[, bên chủ động])
        self.totals = set()
        self.contig = 0

    def add(self, trades):
        """Thêm lệnh khớp, bỏ lệnh đã có. Trả số lệnh mới."""
        fresh = {}
        for tr in trades:
            if tr[3] not in self.totals:
                fresh[tr[3]] = tr
        if not fresh:
            return 0
        new = sorted(fresh.values(), key=lambda tr: tr[3])
        self.totals.update(fresh)
        if self.trades and new[0][3] < self.trades[-1][3]:
            self.trades = sorted(self.trades + new, key=lambda tr: tr[3])
        else:
            self.trades.extend(new)  # trường hợp thường gặp: lệnh mới hơn mọi lệnh đã có
        i = bisect.bisect_right(self.trades, self.contig, key=lambda tr: tr[3])
        while i < len(self.trades) and self.trades[i][3] - self.trades[i][2] == self.contig:
            self.contig = self.trades[i][3]
            i += 1
        return len(new)

    def covered_ms(self):
        """Thời điểm của lệnh cuối cùng trong đoạn liền mạch từ đầu phiên (None nếu chưa có)."""
        if not self.contig:
            return None
        i = bisect.bisect_left(self.trades, self.contig, key=lambda tr: tr[3])
        return self.trades[i][0]

    def bars(self, step):
        return aggregate(self.trades, step)

    def last_bars(self, step, n=2):
        """n nến cuối (cũ -> mới); chỉ duyệt phần đuôi nhật ký."""
        buckets = set()
        i = len(self.trades)
        while i > 0:
            start = self.trades[i - 1][0] // 1000 // step * step
            if start not in buckets and len(buckets) == n:
                break
            buckets.add(start)
            i -= 1
        return aggregate(self.trades[i:], step)


# ---------- REST ----------
class DnseRestClient:
    def __init__(self, api_key, api_secret, base_url=REST_URL, timeout=10.0):
        self._key = api_key
        self._secret = api_secret
        self._base = base_url.rstrip("/")
        self.timeout = timeout
        self._session = requests.Session()
        self._lock = threading.Lock()
        self._failures = 0  # số lần lỗi mạng liền nhau
        self._down_until = 0.0  # time.monotonic(): trước lúc này thì không gọi

    def _get(self, path, params=None):
        with self._lock:
            if time.monotonic() < self._down_until:
                raise DnseDown("Máy chủ này không kết nối được DNSE, sẽ thử lại sau ít phút")
        headers = rest_headers(self._key, self._secret, "GET", path)
        try:
            resp = self._session.get(self._base + path, params=params, headers=headers, timeout=self.timeout)
        except requests.RequestException as exc:
            self._network_failed()
            raise DnseError(f"Không gọi được DNSE: {exc}") from exc
        with self._lock:
            recovered, self._failures = self._failures >= REST_DOWN_AFTER, 0
        if recovered:
            log.info("DNSE REST gọi lại được")
        if resp.status_code in (401, 403):
            raise DnseAuthError(f"DNSE từ chối API key (HTTP {resp.status_code})")
        if resp.status_code >= 400:
            raise DnseError(f"DNSE trả lỗi HTTP {resp.status_code} cho {path}")
        try:
            return resp.json()
        except ValueError as exc:
            raise DnseError("DNSE trả về dữ liệu không hợp lệ") from exc

    def _network_failed(self):
        with self._lock:
            self._failures += 1
            now = time.monotonic()
            # Vài luồng cùng đang chờ thì cùng lỗi một lúc: chỉ luồng đầu bật ngừng gọi và ghi log.
            pause = self._failures >= REST_DOWN_AFTER and now >= self._down_until
            if pause:
                self._down_until = now + REST_DOWN_FOR
        if pause:
            log.warning("DNSE REST: lỗi mạng %d lần liền, tạm ngừng gọi %d phút", self._failures, REST_DOWN_FOR // 60)

    def security_definition(self, symbol, board="G1"):
        rows = self._get(f"/price/{symbol}/secdef", {"boardId": board})
        rows = rows if isinstance(rows, list) else []
        return next((r for r in rows if r.get("boardId") == board), rows[0] if rows else None)

    def latest_trade(self, symbol, board="G1"):
        data = self._get(f"/price/{symbol}/trades/latest", {"boardId": board})
        trades = data.get("trades") if isinstance(data, dict) else None
        return trades[0] if trades else None

    def trades(self, symbol, start, end, board="G1", max_pages=TRADES_MAX_PAGES):
        """Nhật ký lệnh khớp trong [start, end] (unix giây, DNSE chỉ nhận khoảng tối đa ~1 ngày), cũ -> mới.

        Tự lật trang theo ``nextPageToken`` (1000 lệnh/trang, ~0,1-0,2 giây/trang).
        """
        out, token = [], None
        for _ in range(max_pages):
            params = {"boardId": board, "from": int(start), "to": int(end), "limit": TRADES_PAGE, "order": "ASC"}
            if token:
                params["nextPageToken"] = token
            data = self._get(f"/price/{symbol}/trades", params)
            rows = data.get("trades") if isinstance(data, dict) else None
            out.extend(rows or [])
            token = data.get("nextPageToken") if isinstance(data, dict) else None
            if not token or not rows:
                return out
        log.warning("DNSE: nhật ký lệnh khớp %s quá %d trang, tạm dừng ở đây", symbol, max_pages)
        return out


# ---------- Nến 1 giờ trong quá khứ ----------
CHART_INDEXES = {"HNXINDEX": "HNX", "UPCOMINDEX": "UPCOM"}  # tên chỉ số của app -> tên của DNSE
HOURLY_LOOKBACK_DAYS = 365 * 3  # nguồn giữ khoảng 3 năm
DAILY_FROM = 946684800  # 01/01/2000 UTC: lấy hết nến ngày nguồn có (đo 24/12/2026: VNINDEX từ 2005, VN30 từ 05/2020)


class DnseChartClient:
    """Nến 1 giờ (giá điều chỉnh) cho biểu đồ khung 1 giờ, 4 giờ, và nến ngày của chỉ số (Ngày, Tuần, Tháng).

    Nến giờ: dùng thay nến giờ của VNDirect vì VNDirect ghi sai giá mở cửa (đo 19/12/2026: 7% phiên khác giá mở cửa
    chính thức), có phiên thiếu đợt ATC và chỉ liền mạch 6 tháng. Chỉ lấy khung 1 giờ: nến 30 phút của DNSE mất gần hết
    buổi sáng ở phần lớn các phiên, còn nến 15 phút chỉ có khoảng 3 tháng.

    Nến ngày của chỉ số: giá cao, thấp của DNSE giống AmiBroker của người dùng, VNDirect và TradingView thì không (người
    dùng chọn ngày 24/12/2026). Đo 24/12/2026, VN30: giá đóng hai nguồn như nhau, giá thấp VNDirect thấp hơn DNSE ở phần
    lớn phiên (24/12/2026: 1657,81 so với 1661,39); Bạch tuộc tuần tính từ nến DNSE khớp ảnh AmiBroker tới 5 chữ số.
    Khối lượng chỉ số của DNSE gần với TradingView hơn VNDirect.
    """

    def __init__(self, timeout=10.0, cache_ttl=60):
        self.timeout = timeout
        self._cache = TTLCache(cache_ttl, max_entries=100)
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": "Mozilla/5.0"})

    def _fetch(self, kind, params):
        try:
            resp = self._session.get(f"{CHART_URL}/{kind}", params=params, timeout=self.timeout)
            resp.raise_for_status()  # mã không có: HTTP 400
            return resp.json()
        except requests.RequestException as exc:
            raise DnseError(f"Không lấy được nến DNSE: {exc}") from exc
        except ValueError as exc:
            raise DnseError("DNSE trả về nến không hợp lệ") from exc

    def hourly(self, symbol, start=None, end=None, *, is_index=False):
        """Nến 1 giờ cũ -> mới, cùng dạng với ``HistoryClient.candles`` (time = unix giây UTC, giá đồng hoặc điểm)."""
        to_ts = end if end is not None else int(time.time())
        from_ts = start if start is not None else to_ts - HOURLY_LOOKBACK_DAYS * DAY
        return self._candles(symbol, "1H", from_ts, to_ts, is_index, (start, end))

    def daily(self, symbol, start=None, end=None):
        """Nến ngày của chỉ số cũ -> mới, giá theo điểm. Nguồn đặt nến lúc 09:00 giờ Việt Nam, làm tròn xuống 00:00 UTC
        của ngày giao dịch như mọi nến ngày của app."""
        to_ts = end if end is not None else int(time.time())
        from_ts = start if start is not None else DAILY_FROM
        return self._candles(symbol, "1D", from_ts, to_ts, True, (start, end), day_start=True)

    def _candles(self, symbol, resolution, from_ts, to_ts, is_index, asked, day_start=False):
        key = (symbol, resolution, *asked, is_index)  # khung nằm trong khóa: nến giờ và nến ngày không lẫn nhau
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        if from_ts >= to_ts:
            raise ValueError("from phải nhỏ hơn to")

        name = CHART_INDEXES.get(symbol, symbol) if is_index else symbol
        raw = self._fetch("index" if is_index else "stock", {"symbol": name, "resolution": resolution, "from": from_ts, "to": to_ts})
        if not isinstance(raw, dict):
            raise DnseError("DNSE trả về nến không hợp lệ")
        scale = 1 if is_index else PRICE_UNIT
        candles = {}
        for t, o, h, l, c, v in zip(*(raw.get(k) or [] for k in ("t", "o", "h", "l", "c", "v"))):
            if None in (t, o, h, l, c):
                continue
            t = int(t) - int(t) % DAY if day_start else int(t)
            prices = {k: round(p * scale, 2) for k, p in (("open", o), ("high", h), ("low", l), ("close", c))}
            candles[t] = {"time": t, **prices, "volume": int(v or 0)}
        result = [candles[t] for t in sorted(candles)]
        self._cache.set(key, result)
        return result


# ---------- Người theo dõi (mỗi kết nối SSE của trình duyệt là một Subscriber) ----------
class Subscriber:
    """Gom các mã vừa đổi giá; trình duyệt chỉ nhận giá MỚI NHẤT của mỗi mã (không dồn hàng đợi).

    Khóa trong tập "đã đổi": chuỗi mã (``"FPT"``) cho giá khớp lệnh, cặp ``("FPT", "5")`` cho nến.
    """

    def __init__(self, tickers, bars=()):
        self.tickers = dict(tickers)  # mã DNSE -> ticker phía frontend ("FPT" -> "HOSE:FPT")
        self.bars = list(dict.fromkeys(tuple(b) for b in bars))  # [(mã, khung), ...]
        self._cond = threading.Condition()
        self._dirty = set()
        self._status_dirty = False

    @property
    def symbols(self):
        return list(self.tickers)

    def wants(self, key):
        return key in self.bars if isinstance(key, tuple) else key in self.tickers

    def notify(self, key):
        with self._cond:
            self._dirty.add(key)
            self._cond.notify()

    def notify_status(self):
        with self._cond:
            self._status_dirty = True
            self._cond.notify()

    def wait(self, timeout):
        """Chờ tới khi có thay đổi hoặc hết giờ. Trả (các mã đổi giá, trạng thái có đổi không)."""
        with self._cond:
            if not self._dirty and not self._status_dirty:
                self._cond.wait(timeout)
            dirty, self._dirty = self._dirty, set()
            status, self._status_dirty = self._status_dirty, False
            return dirty, status


# ---------- Luồng realtime ----------
class DnseStream:
    """Giữ MỘT kết nối WebSocket tới DNSE cho cả app, đăng ký mã theo nhu cầu người xem.

    Chạy trong luồng nền riêng (asyncio), chỉ khởi động khi có người theo dõi đầu tiên, tự
    kết nối lại khi rớt mạng và tự đóng khi không còn ai xem quá ``idle_timeout`` giây.
    Các hàm công khai an toàn đa luồng (gọi từ request Flask).
    """

    def __init__(
        self,
        api_key,
        api_secret,
        *,
        ws_url=WS_URL,
        rest=None,
        board="G1",
        max_symbols=100,
        heartbeat=25.0,
        idle_timeout=120.0,
        connect_timeout=15.0,
    ):
        if not api_key or not api_secret:
            raise ValueError("Thiếu DNSE_API_KEY hoặc DNSE_API_SECRET")
        self._key = api_key
        self._secret = api_secret
        self._url = ws_url.rstrip("/") + "/v1/stream?encoding=json"
        self._rest = rest or DnseRestClient(api_key, api_secret)
        self.board = board
        self._tick_channel = f"tick.{board}.json"
        self._max_symbols = max_symbols
        self._server_max = None
        self._heartbeat = heartbeat
        self._idle_timeout = idle_timeout
        self._connect_timeout = connect_timeout

        self._lock = threading.Lock()
        # (kênh, mã) -> số người đang xem, giữ thứ tự thêm vào. Mỗi cặp là một subscription DNSE.
        self._wanted = {}
        self._subscribers = set()
        self._quotes = {}  # mã -> trạng thái (đơn vị đầy đủ)
        self._bars = {}  # (mã, khung) -> nến đang chạy gần nhất
        self._tapes = {}  # mã -> TradeTape: nhật ký lệnh khớp của phiên gần nhất (cho nến giây)
        self._tape_locks = {}  # (mã, sided) -> Lock: mỗi nhật ký chỉ một lượt tải qua REST cùng lúc
        # mã -> TradeTape có chiều lệnh (5 phần tử), CHỈ lấp từ REST vì gói tick không có chiều lệnh: cho sổ lệnh, mức giá
        self._sided = {}
        self._sided_at = {}  # mã -> time.monotonic() lần hỏi REST gần nhất (xem SIDED_SYNC_EVERY)
        self._clock = time.time  # test thay được
        # Nguồn dự phòng của tham chiếu, trần, sàn khi REST lỗi (create_app gắn VpsFeed.session_refs): nhận danh sách mã, trả
        # {mã: {ref, ceiling, floor, day}} đơn vị đồng. Thiếu tham chiếu thì giá nhảy mà % đứng yên. None = không có.
        self.ref_fallback = None
        self._fallback_lock = threading.Lock()  # một lượt hỏi một lúc: lượt đầu lấy luôn cho mọi mã đang xem
        self._fallback_after = 0.0  # time.monotonic() được hỏi lại nguồn dự phòng sau khi nó lỗi
        self._ref_loading = set()  # mã đang chờ REST (mỗi mã tối đa một request)
        self._ref_retry_at = {}  # mã -> time.monotonic() được thử lại sau khi REST lỗi
        self._status = {"state": "idle", "error": None, "limited": False}

        self._thread = None
        self._loop = None
        self._changed = None  # asyncio.Event, tạo trong luồng nền
        self._ready = threading.Event()
        self._closing = False
        self._subscribed = []  # chỉ luồng nền đụng tới
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="dnse-rest")

    # ----- API công khai (đa luồng) -----
    def subscribe(self, tickers, bars=()):
        """Theo dõi giá khớp lệnh và (tùy chọn) nến đang chạy. Nhớ gọi unsubscribe() khi xong.

        tickers: {mã DNSE: ticker frontend} -> giá khớp lệnh (kênh tick).
        bars: [(mã DNSE, khung)] với khung thuộc BAR_RESOLUTIONS -> nến (kênh ohlc), hoặc thuộc
            SECOND_RESOLUTIONS -> nến giây app tự gom từ lệnh khớp (kênh tick).
        """
        for _, res in bars:
            if res not in BAR_RESOLUTIONS and res not in SECOND_RESOLUTIONS:
                raise ValueError(f"Khung nến không hỗ trợ: {res}")
        sub = Subscriber(tickers, bars)
        with self._lock:
            self._subscribers.add(sub)
            for key in self._keys(sub):
                self._wanted[key] = self._wanted.get(key, 0) + 1
        self._ensure_started()
        self._wake()
        return sub

    def unsubscribe(self, sub):
        with self._lock:
            if sub not in self._subscribers:
                return
            self._subscribers.discard(sub)
            for key in self._keys(sub):
                left = self._wanted.get(key, 0) - 1
                if left > 0:
                    self._wanted[key] = left
                else:
                    self._wanted.pop(key, None)
        self._wake()

    def quote(self, symbol):
        with self._lock:
            state = self._quotes.get(symbol)
        return build_quote(symbol, state) if state and state.get("price") is not None else None

    def bar(self, symbol, res):
        """Nến đang chạy gần nhất của (mã, khung), hoặc None nếu chưa nhận được.

        Nến giây kèm ``prev`` = nến liền trước (đã đóng): trình duyệt gom các lần cập nhật nên có thể
        bỏ lỡ lần cuối của một nến giây; ghép ``prev`` trước để nến đó không thiếu lệnh khớp cuối.
        """
        if res in SECOND_RESOLUTIONS:
            with self._lock:
                tape = self._tapes.get(symbol)
                last = tape.last_bars(SECOND_RESOLUTIONS[res], 2) if tape else []
            if not last:
                return None
            return dict(last[-1], symbol=symbol, resolution=res, prev=last[-2] if len(last) > 1 else None)
        with self._lock:
            bar = self._bars.get((symbol, res))
        return dict(bar) if bar else None

    def trade_bars(self, symbol, res):
        """Nến giây (khung thuộc SECOND_RESOLUTIONS) của phiên gần nhất có giao dịch, cũ -> mới.

        Lấp nhật ký lệnh khớp qua REST trước (lần đầu tải cả phiên, sau đó chỉ phần còn thiếu).
        Ném DnseError nếu không gọi được DNSE.
        """
        step = SECOND_RESOLUTIONS.get(res)
        if step is None:
            raise ValueError(f"Khung nến giây không hỗ trợ: {res}")
        self._sync_tape(symbol)
        with self._lock:
            tape = self._tapes.get(symbol)
            return tape.bars(step) if tape else []

    def day_trades(self, symbol):
        """Lệnh khớp của phiên gần nhất có giao dịch, kèm bên chủ động: (ngày, [(t_ms, giá, KL, tổng KL, "B"|"S"|None)]).

        Nhật ký riêng, chỉ lấp qua REST (lần đầu cả phiên, sau đó phần mới), hỏi DNSE tối đa một lần mỗi
        SIDED_SYNC_EVERY giây cho mỗi mã dù nhiều người cùng xem. Ném DnseError nếu không gọi được DNSE.
        """
        now = time.monotonic()
        with self._lock:
            due = now - self._sided_at.get(symbol, float("-inf")) >= SIDED_SYNC_EVERY
            if due:
                self._sided_at[symbol] = now
        if due:
            try:
                self._sync_tape(symbol, sided=True)
            except DnseError:
                with self._lock:
                    self._sided_at.pop(symbol, None)  # lỗi: lần sau hỏi lại ngay
                raise
        with self._lock:
            tape = self._sided.get(symbol)
            return (tape.day, list(tape.trades)) if tape else (None, [])

    def status(self):
        with self._lock:
            return dict(self._status)

    def watched(self):
        """Các mã đang có người xem: "FPT" (giá khớp lệnh), "FPT@5" (nến 5 phút), "FPT@5S" (nến 5 giây)."""
        out = []
        for channel, sym in self._wanted_keys():
            if channel == self._tick_channel:
                out.append(sym)
            else:
                out.append(f"{sym}@{_RES_FROM_DNSE.get(channel.split('.')[1], '?')}")
        with self._lock:
            out += sorted({f"{sym}@{res}" for sub in self._subscribers for sym, res in sub.bars if res in SECOND_RESOLUTIONS})
        return out

    def close(self):
        self._closing = True
        self._wake()
        self._pool.shutdown(wait=False, cancel_futures=True)

    # ----- Nội bộ: trạng thái -----
    def _keys(self, sub):
        keys = [(self._tick_channel, sym) for sym in sub.symbols]
        for sym, res in sub.bars:  # nến giây gom từ lệnh khớp: cần kênh tick của mã
            keys.append((self._tick_channel, sym) if res in SECOND_RESOLUTIONS else (f"ohlc.{BAR_RESOLUTIONS[res]}.json", sym))
        return list(dict.fromkeys(keys))

    def _wanted_keys(self):
        with self._lock:
            return list(self._wanted)

    def _limit(self):
        return min(self._max_symbols, self._server_max or self._max_symbols)

    def _set_status(self, state, error=None, limited=None):
        with self._lock:
            new = dict(self._status, state=state, error=error)
            if limited is not None:
                new["limited"] = limited
            if new == self._status:
                return
            self._status = new
            subs = list(self._subscribers)
        for sub in subs:
            sub.notify_status()

    def _merge(self, symbol, trade=None, secdef=None, from_rest=False, ref=None):
        """Gộp dữ liệu mới vào trạng thái của mã rồi báo người theo dõi. ref: tham chiếu đã quy ra đồng của nguồn dự phòng."""
        with self._lock:
            state = dict(self._quotes.get(symbol) or {})
            if secdef or ref:
                state.update(secdef_fields(secdef) if secdef else ref)
                state["ref_day"] = today_vn()
            if trade:
                fields = trade_fields(trade)
                old_time = state.get("time")
                # Ảnh chụp REST có thể về SAU một lệnh khớp mới hơn từ WebSocket: bỏ nếu cũ hơn.
                if not (from_rest and old_time is not None and (fields["time"] or 0) < old_time):
                    state.update({k: v for k, v in fields.items() if v is not None})
            self._quotes[symbol] = state
            notify = [(s, symbol) for s in self._subscribers if s.wants(symbol)]
            if trade and not from_rest:
                notify += self._tape_tick(symbol, trade)
            # Server chạy qua ngày mới: lệnh khớp đầu phiên kéo theo việc lấy lại tham chiếu.
            need_ref = not from_rest and self._claim_snapshot(symbol)
        for sub, key in notify:
            sub.notify(key)
        if need_ref:
            self._submit(symbol, False)

    def _merge_bar(self, msg):
        bar = bar_fields(msg)
        if bar is None:
            return
        key = (bar["symbol"], bar["resolution"])
        with self._lock:
            old = self._bars.get(key)
            if old and old["time"] > bar["time"]:
                return  # gói nến cũ về muộn
            self._bars[key] = bar
            subs = [s for s in self._subscribers if s.wants(key)]
        for sub in subs:
            sub.notify(key)

    def _tape_tick(self, symbol, trade):
        """(Gọi khi đang giữ self._lock) Ghi lệnh khớp WebSocket vào nhật ký của mã.

        Chỉ ghi khi có người xem nến giây của mã hoặc nhật ký đã có (đang được lấp qua REST).
        Trả [(người theo dõi, (mã, khung giây))] cần báo vì nến giây đang chạy vừa đổi.
        """
        wanting = [(s, k) for s in self._subscribers for k in s.bars if k[0] == symbol and k[1] in SECOND_RESOLUTIONS]
        tape = self._tapes.get(symbol)
        if not wanting and tape is None:
            return []
        tr = tape_trade(trade)
        if tr is None:
            return []
        day = vn_day(tr[0])
        if tape is None or day > tape.day:  # phiên mới: nhật ký mới
            tape = self._tapes[symbol] = TradeTape(day)
        elif day < tape.day:
            return []
        return wanting if tape.add([tr]) else []

    def _sync_tape(self, symbol, sided=False):
        """(Luồng request) Lấp nhật ký lệnh khớp của mã qua REST.

        Đã có nhật ký phiên gần nhất: chỉ tải từ lệnh cuối của đoạn liền mạch tới giờ (và xem hôm nay
        đã có phiên mới chưa). Chưa có: tìm từ hôm nay lùi dần (bỏ qua cuối tuần, ngày nghỉ) tới phiên
        gần nhất có giao dịch rồi tải cả phiên. sided: nhật ký có chiều lệnh (self._sided) thay cho nhật ký nến giây.
        """
        tapes = self._sided if sided else self._tapes
        with self._lock:
            lock = self._tape_locks.setdefault((symbol, sided), threading.Lock())
        with lock:
            with self._lock:
                tape = tapes.get(symbol)
                have_day, covered = (tape.day, tape.covered_ms()) if tape else (None, None)
            now = int(self._clock())
            today = datetime.fromtimestamp(now, VN_TZ).date()
            for back in range(TAPE_LOOKBACK_DAYS + 1):
                d = today - timedelta(days=back)
                day = d.isoformat()
                if d.weekday() >= 5 and day != have_day:
                    continue  # thứ Bảy, Chủ nhật không có phiên
                if have_day is not None and day < have_day:
                    return  # đã có phiên gần nhất, không phiên nào mới hơn có giao dịch
                start = day_start(day)
                end = min(now, start + DAY - 1)
                if day == have_day and covered:
                    start = covered // 1000
                rows = self._rest.trades(symbol, start, end, self.board)
                if rows or day == have_day:
                    self._tape_merge(symbol, day, rows, sided)
                    return

    def _tape_merge(self, symbol, day, rows, sided=False):
        tapes = self._sided if sided else self._tapes
        trades = [tr for tr in (tape_trade(r, with_side=sided) for r in rows) if tr and vn_day(tr[0]) == day]
        with self._lock:
            tape = tapes.get(symbol)
            if tape is None or day > tape.day:
                tape = tapes[symbol] = TradeTape(day)
            elif day < tape.day:
                return  # WebSocket đã sang phiên mới trong lúc tải
            tape.add(trades)

    def _claim_snapshot(self, symbol):
        """(Gọi khi đang giữ self._lock) True nếu cần lấy tham chiếu qua REST và được phép gọi."""
        state = self._quotes.get(symbol) or {}
        if state.get("ref_day") == today_vn() or symbol in self._ref_loading:
            return False
        if time.monotonic() < self._ref_retry_at.get(symbol, 0):
            return False
        self._ref_loading.add(symbol)
        return True

    def _submit(self, symbol, with_trade=True):
        try:
            self._pool.submit(self._load_snapshot, symbol, with_trade)
        except RuntimeError:  # pool đã đóng (đang tắt app)
            with self._lock:
                self._ref_loading.discard(symbol)

    def _load_snapshot(self, symbol, with_trade=True):
        """(Thread pool) Lấy tham chiếu/trần/sàn + lệnh khớp gần nhất qua REST."""
        secdef = trade = None
        failed = False
        try:
            secdef = self._rest.security_definition(symbol, self.board)
            if with_trade:
                trade = self._rest.latest_trade(symbol, self.board)
        except DnseError as exc:
            failed = True
            if not isinstance(exc, DnseDown):  # đang tạm ngừng: đã ghi log một lần, không lặp theo từng mã
                log.warning("DNSE REST %s: %s", symbol, exc)
            if secdef is None and self._load_fallback(symbol):
                failed = False
        finally:
            with self._lock:
                self._ref_loading.discard(symbol)
                if failed:
                    self._ref_retry_at[symbol] = time.monotonic() + REF_RETRY
                else:
                    self._ref_retry_at.pop(symbol, None)
        if secdef or trade:
            self._merge(symbol, trade=trade, secdef=secdef, from_rest=True)

    def _load_fallback(self, symbol):
        """Lấy tham chiếu phiên hôm nay từ nguồn dự phòng cho mã này và mọi mã đang xem còn thiếu. True nếu mã này đã có.

        Hỏi gộp một lần thay vì mỗi mã một lần, vì nguồn dự phòng (VPS) chặn IP hỏi dồn dập."""
        if self.ref_fallback is None:
            return False
        with self._fallback_lock:
            today = today_vn()
            with self._lock:
                has = lambda s: (self._quotes.get(s) or {}).get("ref_day") == today  # noqa: E731
                if has(symbol):
                    return True  # lượt trước đã lấy luôn cho mã này
                watched = {s for channel, s in self._wanted if channel == self._tick_channel}
                missing = sorted(s for s in watched | {symbol} if not has(s))
            if time.monotonic() < self._fallback_after:
                return False
            try:
                refs = self.ref_fallback(missing)
            except Exception as exc:  # noqa: BLE001  lỗi của nguồn khác: giá vẫn chạy, chỉ thiếu %
                self._fallback_after = time.monotonic() + REF_RETRY
                log.warning("Tham chiếu dự phòng: %s", exc)
                return False
            for sym, r in refs.items():
                # Mốc công bố = đầu ngày: giá khớp của phiên trước thì build_quote coi là lệch phiên, không tính %.
                self._merge(sym, from_rest=True, ref={
                    "ref": r["ref"], "ceiling": r["ceiling"], "floor": r["floor"], "ref_time": day_start(r["day"]) * 1000,
                })
            return symbol in refs

    # ----- Nội bộ: luồng nền -----
    def _ensure_started(self):
        with self._lock:
            if self._thread is not None:
                return
            self._thread = threading.Thread(target=self._thread_main, name="dnse-stream", daemon=True)
            self._thread.start()
        self._ready.wait(5)

    def _wake(self):
        loop = self._loop
        if loop is not None and not loop.is_closed():
            loop.call_soon_threadsafe(self._changed.set)

    def _thread_main(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._changed = asyncio.Event()
        self._loop = loop
        self._ready.set()
        try:
            loop.run_until_complete(self._main())
        finally:
            loop.close()

    async def _main(self):
        backoff = 1
        while not self._closing:
            self._changed.clear()
            if not self._wanted_keys():
                self._set_status("idle")
                await self._changed.wait()
                continue
            try:
                self._set_status("connecting")
                await self._session()
                backoff = 1
            except DnseAuthError as exc:
                log.error("DNSE: %s", exc)
                self._set_status("error", str(exc))
                await asyncio.sleep(60)  # sai key: đừng gọi dồn
            except Exception as exc:  # noqa: BLE001  mạng/giao thức: thử lại, không để luồng chết
                log.warning("DNSE mất kết nối: %s (thử lại sau %ss)", exc, backoff)
                self._set_status("error", f"Mất kết nối DNSE, đang thử lại: {exc}")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 60)

    async def _session(self):
        from websockets.asyncio.client import connect

        async with connect(
            self._url,
            open_timeout=self._connect_timeout,
            ping_interval=20,
            ping_timeout=20,
            close_timeout=5,
        ) as ws:
            await self._handshake(ws)
            self._subscribed = []
            await self._sync(ws)
            reader = asyncio.create_task(self._reader(ws))
            idle_since = None
            try:
                while not self._closing:
                    waiter = asyncio.create_task(self._changed.wait())
                    done, _ = await asyncio.wait(
                        {reader, waiter}, timeout=self._heartbeat, return_when=asyncio.FIRST_COMPLETED
                    )
                    waiter.cancel()
                    if reader in done:
                        reader.result()  # ném lỗi của luồng đọc (nếu có)
                        raise DnseError("DNSE đã đóng kết nối")
                    if waiter in done:
                        self._changed.clear()
                    else:
                        await ws.send(json.dumps({"action": "ping"}))
                    await self._sync(ws)
                    if self._wanted_keys():
                        idle_since = None
                    elif idle_since is None:
                        idle_since = time.monotonic()
                    elif time.monotonic() - idle_since >= self._idle_timeout:
                        return  # không còn ai xem: đóng kết nối, chờ người xem mới
            finally:
                reader.cancel()
                self._subscribed = []

    async def _recv_json(self, ws, timeout):
        raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
        return json.loads(raw)

    async def _handshake(self, ws):
        welcome = await self._recv_json(ws, self._connect_timeout)
        if welcome.get("action") != "welcome":
            log.warning("DNSE: gói mở đầu lạ %r, vẫn thử xác thực", welcome.get("action"))
        await ws.send(json.dumps(ws_auth_message(self._key, self._secret)))
        deadline = time.monotonic() + self._connect_timeout
        while True:
            resp = await self._recv_json(ws, max(0.1, deadline - time.monotonic()))
            action = resp.get("action") or resp.get("a")
            if action == "auth_success":
                limit = (resp.get("rate_limit") or {}).get("subscriptions_max")
                if isinstance(limit, int) and limit > 0:
                    self._server_max = limit
                log.info("DNSE: xác thực thành công")
                return
            if action in ("auth_error", "error"):
                raise DnseAuthError(f"DNSE từ chối xác thực: {resp.get('message') or resp.get('msg') or action}")
            if action == "ping":
                await ws.send(json.dumps({"action": "pong"}))

    async def _sync(self, ws):
        """Đưa các subscription trên socket về đúng những (kênh, mã) người xem đang cần."""
        wanted_all = self._wanted_keys()
        limit = self._limit()
        wanted = wanted_all[:limit]
        if len(wanted_all) > limit:
            log.warning("DNSE: cần %d subscription, vượt giới hạn %d; bỏ bớt", len(wanted_all), limit)
        keep = set(wanted)
        current = set(self._subscribed)
        remove = [k for k in self._subscribed if k not in keep]
        add = [k for k in wanted if k not in current]
        for action, keys in (("unsubscribe", remove), ("subscribe", add)):
            by_channel = {}
            for channel, sym in keys:
                by_channel.setdefault(channel, []).append(sym)
            for channel, syms in by_channel.items():
                await ws.send(json.dumps({"action": action, "channels": [{"name": channel, "symbols": syms}]}))
        for channel, sym in add:  # ảnh chụp REST để có giá ngay, không phải chờ lệnh khớp kế tiếp
            if channel != self._tick_channel:
                continue
            with self._lock:
                claim = self._claim_snapshot(sym)
            if claim:
                self._submit(sym)
        self._subscribed = wanted
        self._set_status("connected", limited=len(wanted_all) > limit)

    async def _reader(self, ws):
        async for raw in ws:
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            await self._handle(ws, msg)

    async def _handle(self, ws, msg):
        kind = msg.get("T")
        if kind == "t":
            if msg.get("boardId", self.board) == self.board and msg.get("symbol"):
                self._merge(msg["symbol"], trade=msg)
            return
        if kind == "b":
            self._merge_bar(msg)
            return
        action = msg.get("action") or msg.get("a")
        if action == "ping":
            await ws.send(json.dumps({"action": "pong"}))
        elif action == "error":
            log.warning("DNSE báo lỗi: %s", msg.get("message") or msg.get("msg"))
