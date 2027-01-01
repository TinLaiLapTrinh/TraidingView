"""Client gọi API không chính thức (scanner / symbol-search / websocket biểu đồ và báo giá) của TradingView.

Các endpoint này không có tài liệu chính thức nên có thể thay đổi bất kỳ lúc nào.
Toàn bộ việc gọi TradingView được gói trong file này để dễ thay thế/sửa về sau.
"""

import json
import logging
import random
import string
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from websockets.exceptions import WebSocketException
from websockets.sync.client import connect as ws_connect

from .cache import Refresher, TTLCache

SCANNER_URL = "https://scanner.tradingview.com/{market}/scan"
SEARCH_URL = "https://symbol-search.tradingview.com/symbol_search/"
CHART_WS_URL = "wss://data.tradingview.com/socket.io/websocket?from=chart%2F&type=chart"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

log = logging.getLogger(__name__)

VN_EXCHANGES = ("HOSE", "HNX", "UPCOM")

# Thị trường cổ phiếu hỗ trợ: key = tên thị trường trong URL scanner.
MARKETS = {
    "vietnam": "Việt Nam",
    "america": "Mỹ",
    "uk": "Anh",
    "germany": "Đức",
    "japan": "Nhật Bản",
    "hongkong": "Hồng Kông",
    "korea": "Hàn Quốc",
    "india": "Ấn Độ",
    "thailand": "Thái Lan",
    "indonesia": "Indonesia",
    "singapore": "Singapore",
    "australia": "Úc",
    "canada": "Canada",
}

# Cột TradingView -> tên field trả về cho frontend.
LIST_FIELDS = {
    "name": "symbol",
    "description": "description",
    "close": "price",
    "change": "change_pct",
    "change_abs": "change",
    "volume": "volume",
    "market_cap_basic": "market_cap",
    "exchange": "exchange",
    "sector": "sector",
    "currency": "currency",
}

DETAIL_FIELDS = {
    **LIST_FIELDS,
    "type": "type",  # stock / fund / index ... (dùng để chọn đơn vị giá của lịch sử)
    "industry": "industry",
    "open": "open",
    "high": "high",
    "low": "low",
    "price_52_week_high": "high_52w",
    "price_52_week_low": "low_52w",
    "price_earnings_ttm": "pe",
    "earnings_per_share_basic_ttm": "eps",
    "SMA20": "sma20",
    "SMA50": "sma50",
    "RSI": "rsi",
    "Recommend.All": "recommend",
}

# Hàng hóa (trang Hàng hóa, services/commodities.py): hợp đồng tương lai, giá giao ngay CFD (TVC:GOLD, OANDA:XCUUSD) và tỷ
# giá (FX_IDC:USDVND) trong MỘT lần gọi endpoint "global" (endpoint "futures" chỉ trả hợp đồng tương lai; đo 01/01/2027).
# Đối chiếu dữ liệu thật ngày 25/12/2026: currency "USX" là cent Mỹ; update_mode "delayed_streaming_600" là trễ
# 600 giây (MYX 900, TOCOM 1200), giá giao ngay và tỷ giá là "streaming" (không trễ); pricescale là 10^số chữ số thập
# phân (CBOT nông sản dùng phân số: 8).
FUTURES_FIELDS = {
    "name": "symbol",
    "description": "description",
    "close": "price",
    "change": "change_pct",
    "change_abs": "change",
    "volume": "volume",
    "open_interest": "open_interest",
    "Perf.W": "perf_w",
    "Perf.1M": "perf_1m",
    "Perf.3M": "perf_3m",
    "price_52_week_high": "high_52w",
    "price_52_week_low": "low_52w",
    "currency": "currency",
    "pricescale": "pricescale",
    "update_mode": "update_mode",
    # Unix giây, giờ thị trường của giá đang trả (đã trễ): luôn cách hiện tại đúng bằng độ trễ khi sàn đang khớp, nhảy
    # theo mỗi lần giá đổi (đo SGX:CN1!, SHFE:RU1!, OSE:NK2251! ngày 25/12/2026). Cột "update_time" thì không: đứng yên
    # khi giá đổi, có lúc lùi giờ.
    "last_bar_update_time": "price_time",
    "current_session": "session",  # "market", "out_of_session", "holiday"...
}

# Chỉ số thế giới, tỷ giá, vàng ở trang chủ (services/home.py), endpoint "global". Mã nào TradingView không cho giờ, phiên thì null.
WORLD_FIELDS = {
    "name": "symbol",
    "close": "price",
    "change": "change_pct",
    "change_abs": "change",
    "last_bar_update_time": "price_time",
    "current_session": "session",
    "update_mode": "update_mode",
}

# Lãi suất (trang /lai-suat, services/rates.py), endpoint "global". Đối chiếu dữ liệu thật ngày 26/12/2026:
# - Lợi suất trái phiếu (TVC:VN10Y, type "bond"): close là %/năm, change_abs là điểm %; Perf.* là % thay đổi CỦA lợi suất
#   (4,5% lên 4,59% là Perf +2%), không phải điểm %. TVC:VN*Y update_mode "streaming", có giờ và phiên.
# - Chỉ tiêu vĩ mô (ECONOMICS:VNINTR, type "economic"): close là số công bố gần nhất, change_abs so với kỳ trước; Perf.*,
#   52 tuần, phiên là null; last_bar_update_time là giờ TradingView nạp lại cả loạt (USINTR, VNINTR cách nhau 2 phút),
#   không phải ngày công bố nên không dùng.
RATE_FIELDS = {
    "name": "symbol",
    "description": "description",
    "close": "price",
    "change_abs": "change",
    "Perf.W": "perf_w",
    "Perf.1M": "perf_1m",
    "Perf.Y": "perf_y",
    "price_52_week_high": "high_52w",
    "price_52_week_low": "low_52w",
    "update_mode": "update_mode",
    "last_bar_update_time": "price_time",
    "current_session": "session",
    "type": "type",
}

# Trang Hàng hóa tự làm mới 5 giây một lần: giữ kết quả futures ngắn hơn CACHE_TTL chung để không cộng thêm độ trễ.
FUTURES_CACHE_TTL = 5

# Lịch sử nến ngày qua websocket biểu đồ (daily_history, trang Lãi suất). Không cần đăng nhập. Đo ngày 26/12/2026: mỗi
# mã 0,4–1,7 giây; ECONOMICS:VNINBR 7.223 nến (từ 1998), TVC:US10Y 7.664 nến (từ 1992), ECONOMICS:USINTR 794 điểm (mỗi
# lần công bố một điểm, từ 1971). Chỉ tiêu vĩ mô khung "1D" trả đúng ngày công bố (USINTR 09/12/2026 = ngày FED họp).
HISTORY_BARS = 10000  # đủ cho mọi mã đang dùng; phản hồi lớn nhất khoảng 0,5 MB
HISTORY_CACHE_TTL = 300  # giây: lịch sử ít đổi, mở lại trang hoặc thêm đường so sánh không phải gọi lại
HISTORY_TIMEOUT = 20  # giây cho cả lần lấy (mở kết nối, chờ đủ nến)
WS_MAX_SIZE = 8 * 2 ** 20  # byte: một khung có thể chứa cả 10.000 nến
# Nến trong ngày (intraday_history, khung 15 phút, 1 giờ, 4 giờ của trang Lãi suất). Đo ngày 27/12/2026, 3.000 nến mỗi lần:
# TVC:US10Y, TVC:DXY gần 24 giờ mỗi ngày (15 phút: ~70 nến/ngày, lùi được 6–7 tuần; 4 giờ: lùi ~2 năm); TVC:VN10Y,
# TVC:VN02Y chỉ ~2 nến/ngày (ít giao dịch, chỉ có nến ở lúc có báo giá); ECONOMICS:* không có (series_error).
INTRADAY_BARS = 3000
# Chỉ tiêu vĩ mô ECONOMICS:* (phần Vĩ mô của trang Lãi suất, economics_histories). Mỗi tháng công bố một lần nên giữ lâu; hết
# hạn thì trả bản cũ và nạp lại ngầm. Đo ngày 01/01/2027: 24 chỉ tiêu, mỗi mã 0,4–1,5 giây, lấy song song 5 mã thì lần đầu
# mất khoảng 4–6 giây. Mã lỗi (TradingView bỏ chỉ tiêu) thì chừng ECONOMICS_RETRY giây sau mới thử lại.
ECONOMICS_CACHE_TTL = 3600
ECONOMICS_RETRY = 300
ECONOMICS_WORKERS = 5
INTRADAY_CACHE_TTL = 60  # giây: nến cuối do số realtime cập nhật ở trình duyệt, tải lại sau một phút là đủ mới
DAY = 86400
# Giờ của nến ngày TradingView là giờ MỞ phiên theo múi giờ của mã: TVC:VN10Y 21:00 hoặc 22:00 UTC hôm trước (17:00
# New York), TVC:US10Y 23:00 hoặc 00:00 UTC, ECONOMICS 00:00 UTC. Cộng 12 giờ rồi lấy ngày UTC thì ra đúng ngày giao dịch.
SESSION_SHIFT = 12 * 3600

# Báo giá realtime qua websocket (QuoteStream, trang Lãi suất và tỷ giá). Đo ngày 26/12/2026: 23 mã lãi suất trên MỘT phiên báo giá
# đều trả số ngay (update_mode "streaming", không trễ); TradingView gửi nhịp tim "~h~" đều 10 giây một lần. Trong phiên,
# TVC:US10Y đổi số 266–354 lần mỗi ngày (1–3 phút một lần); TVC:VN*Y chỉ 2–3 lần (khoảng 7:05, 7:20, 11:10 giờ VN).
# open_time là giờ mở phiên của nến ngày đang chạy (cùng kiểu giờ với nến lịch sử, chuẩn hóa bằng SESSION_SHIFT);
# lp_time là giờ của số cuối (unix giây), số vĩ mô ECONOMICS không có lp_time.
QUOTE_FIELDS = ("lp", "ch", "open_price", "high_price", "low_price", "open_time", "lp_time", "current_session")
QUOTE_SILENCE = 30  # giây không nhận được gói nào (nhịp tim 10 giây/lần) thì coi là rớt và nối lại
QUOTE_IDLE = 60  # giây không còn người xem thì đóng kết nối: tải lại trang trong lúc đó không phải nối lại
QUOTE_RETRY = (2, 5, 15, 30, 60)  # giây chờ trước lần nối lại thứ 1, 2, 3...: TradingView lỗi thì không nối dồn dập
QUOTE_POLL = 1.0  # giây: chờ gói tối đa chừng này rồi xem còn người xem không
QUOTE_OPEN_TIMEOUT = 15  # giây chờ mở kết nối

# Chỉ cho phép sắp xếp theo các cột này (field frontend -> cột TradingView).
SORTABLE = {
    "symbol": "name",
    "price": "close",
    "change_pct": "change",
    "volume": "volume",
    "market_cap": "market_cap_basic",
}


class TradingViewError(Exception):
    """Lỗi khi gọi TradingView (mạng, timeout, phản hồi không hợp lệ)."""


class TradingViewClient:
    def __init__(self, timeout=10.0, cache_ttl=15):
        self.timeout = timeout
        self._cache = TTLCache(cache_ttl)
        self._futures_cache = TTLCache(min(cache_ttl, FUTURES_CACHE_TTL) if cache_ttl > 0 else 0)
        # 120 mục: ~35 mã lãi suất, tỷ giá và đường so sánh vĩ mô; đầy thì TTLCache xóa hết, phải nạp lại từ đầu.
        self._history_cache = TTLCache(HISTORY_CACHE_TTL if cache_ttl > 0 else 0, max_entries=120)
        # Vĩ mô: {mã: (lúc nạp theo time.monotonic, nến hoặc None khi lỗi)}; ttl 0 = tắt cache (test), luôn nạp mới.
        self._eco = {}
        self._eco_ttl = ECONOMICS_CACHE_TTL if cache_ttl > 0 else 0
        self._eco_lock = threading.Lock()
        self._eco_refresher = Refresher("tradingview-economics")
        self._intraday_cache = TTLCache(INTRADAY_CACHE_TTL if cache_ttl > 0 else 0, max_entries=50)
        self._ws_connect = ws_connect  # test thay bằng kết nối giả
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": USER_AGENT,
                "Origin": "https://www.tradingview.com",
                "Referer": "https://www.tradingview.com/",
            }
        )

    # ---------- HTTP ----------
    def _request(self, method, url, **kwargs):
        try:
            resp = self._session.request(method, url, timeout=self.timeout, **kwargs)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as exc:
            raise TradingViewError(f"Không gọi được TradingView: {exc}") from exc
        except ValueError as exc:
            raise TradingViewError("TradingView trả về dữ liệu không hợp lệ") from exc

    def _scan(self, market, payload):
        key = (market, json.dumps(payload, sort_keys=True))
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        data = self._request("POST", SCANNER_URL.format(market=market), json=payload)
        self._cache.set(key, data)
        return data

    @staticmethod
    def _parse_rows(raw, fields):
        columns = list(fields.values())
        rows = []
        for item in raw.get("data", []):
            row = dict(zip(columns, item.get("d", [])))
            row["ticker"] = item.get("s")  # dạng "HOSE:VNM"
            rows.append(row)
        return rows

    @staticmethod
    def _tickers_payload(tickers, fields):
        return {
            "symbols": {"tickers": tickers},
            "columns": list(fields),
            # Không có dòng này, endpoint "global" quy đổi vốn hóa/EPS sang USD
            # trong khi giá vẫn theo tiền tệ gốc (VND, JPY...) -> số liệu lệch đơn vị.
            "price_conversion": {"to_symbol": True},
        }

    # ---------- Public API ----------
    def screener(self, market, sort="market_cap", order="desc", page=1, limit=50, query=None):
        """Danh sách cổ phiếu của một thị trường, có sắp xếp/tìm kiếm/phân trang."""
        if market not in MARKETS:
            raise ValueError(f"Thị trường không hỗ trợ: {market}")
        if sort not in SORTABLE:
            raise ValueError(f"Không thể sắp xếp theo: {sort}")
        if order not in ("asc", "desc"):
            raise ValueError("order phải là asc hoặc desc")

        start = (page - 1) * limit
        payload = {
            "columns": list(LIST_FIELDS),
            "sort": {"sortBy": SORTABLE[sort], "sortOrder": order},
            "range": [start, start + limit],
            "markets": [market],
            "filter": [{"left": "type", "operation": "equal", "right": "stock"}],
        }
        if query:
            payload["filter"].append({"left": "name", "operation": "match", "right": query})

        raw = self._scan(market, payload)
        return {
            "market": market,
            "total": raw.get("totalCount", 0),
            "page": page,
            "limit": limit,
            "items": self._parse_rows(raw, LIST_FIELDS),
        }

    def scan(self, market, columns, *, page=1, limit=100, only_stock=True, sort_by="name"):
        """Quét một thị trường với danh sách cột tùy ý (dùng để thu thập cơ bản/định giá).

        Trả (total, rows); mỗi row là dict {cột: giá trị, ..., 'ticker': 'HOSE:FPT'}.
        Sắp theo mã (name) tăng dần để phân trang phủ kín, không bỏ sót.
        """
        if market not in MARKETS:
            raise ValueError(f"Thị trường không hỗ trợ: {market}")
        start = (page - 1) * limit
        payload = {
            "columns": list(columns),
            "sort": {"sortBy": sort_by, "sortOrder": "asc"},
            "range": [start, start + limit],
            "markets": [market],
            "price_conversion": {"to_symbol": True},
        }
        if only_stock:
            payload["filter"] = [{"left": "type", "operation": "equal", "right": "stock"}]
        raw = self._scan(market, payload)
        rows = []
        for item in raw.get("data", []):
            row = dict(zip(columns, item.get("d", [])))
            row["ticker"] = item.get("s")
            rows.append(row)
        return raw.get("totalCount", 0), rows

    def quotes(self, tickers):
        """Giá của nhiều mã (có thể khác sàn). tickers: ['HOSE:VNM', 'NASDAQ:AAPL']. Mã VN TradingView chưa ghi đúng sàn mới thì
        tra theo sàn cũ (_vn_moved)."""
        if not tickers:
            return []
        raw = self._scan("global", self._tickers_payload(tickers, LIST_FIELDS))
        rows = self._parse_rows(raw, LIST_FIELDS)
        got = {r["ticker"] for r in rows}
        return rows + self._vn_moved([t for t in tickers if t.upper() not in got], LIST_FIELDS)

    def _vn_moved(self, tickers, fields):
        """Mã VN TradingView không có ở sàn được hỏi: tra cùng mã ở hai sàn VN còn lại, một lần gọi cho cả danh sách.

        Ngày 28/12/2026 có 299 mã HNX sang HOSE, TradingView vẫn ghi HNX:SHS nên hỏi HOSE:SHS thì trống: trang biểu đồ báo không
        tìm thấy mã, danh sách theo dõi mất giá (đo cùng ngày: cả 299 mã tra được qua mã HNX cũ). Mã chứng khoán VN không trùng
        giữa các sàn nên tra theo mã trần là đúng công ty. Dòng trả về mang lại ticker, sàn đã hỏi (theo kho, VNDirect); `listed_as` ghi mã
        TradingView thực sự trả, vì số của TradingView ở mã cũ có thể dừng cập nhật."""
        wanted = {}
        for t in tickers:
            exchange, _, code = t.upper().partition(":")
            if exchange in VN_EXCHANGES and code:
                wanted.update({f"{other}:{code}": t.upper() for other in VN_EXCHANGES if other != exchange})
        if not wanted:
            return []
        out, seen = [], set()
        for row in self._parse_rows(self._scan("global", self._tickers_payload(list(wanted), fields)), fields):
            asked = wanted.get(row["ticker"])
            if asked is None or asked in seen:
                continue
            seen.add(asked)
            out.append({**row, "ticker": asked, "exchange": asked.split(":", 1)[0], "listed_as": row["ticker"]})
        return out

    def world(self, tickers):
        """Chỉ số thế giới, tỷ giá, vàng (tickers dạng 'TVC:DJI'). Giá có thể trễ theo sàn; mã không có thì không có dòng trả về."""
        payload = {"symbols": {"tickers": list(tickers)}, "columns": list(WORLD_FIELDS)}
        return self._parse_rows(self._scan("global", payload), WORLD_FIELDS)

    def rates(self, tickers):
        """Lãi suất, lợi suất trái phiếu: tickers dạng 'TVC:VN10Y', 'ECONOMICS:USINTR'. Mã không có thì không có dòng."""
        if not tickers:
            return []
        payload = {"symbols": {"tickers": list(tickers)}, "columns": list(RATE_FIELDS)}
        return self._parse_rows(self._scan("global", payload), RATE_FIELDS)

    def daily_history(self, ticker):
        """Nến ngày qua websocket biểu đồ của TradingView (dùng cho lãi suất: 'TVC:VN10Y', 'ECONOMICS:USINTR').

        Trả [{"time", "open", "high", "low", "close"}] tăng dần, mỗi ngày một nến, time = 00:00 UTC của ngày giao dịch
        (quy ước nến ngày của app). Chỉ tiêu vĩ mô chỉ có nến ở ngày công bố, không có nến mỗi ngày.
        """
        cached = self._history_cache.get(ticker)
        if cached is not None:
            return cached
        eco = self._eco_fresh(ticker)  # chỉ tiêu vĩ mô phần Vĩ mô vừa nạp: bấm vào dòng thì không phải lấy lại
        if eco is not None:
            return eco
        bars = _days(self._fetch_bars(ticker, "1D", HISTORY_BARS))
        self._history_cache.set(ticker, bars)
        return bars

    def economics_histories(self, tickers):
        """Nến của nhiều chỉ tiêu vĩ mô ('ECONOMICS:VNIRYY'...), như ``daily_history``: mỗi lần công bố một nến, time = ngày
        cuối kỳ (00:00 UTC). Trả {mã: nến, hoặc None khi TradingView lỗi với mã đó}.

        Giữ ECONOMICS_CACHE_TTL giây. Hết hạn thì trả bản cũ và nạp lại ngầm (Refresher); chỉ mã chưa từng nạp mới phải chờ,
        lấy song song ECONOMICS_WORKERS mã một lúc."""
        tickers = list(dict.fromkeys(tickers))
        if self._eco_ttl <= 0:
            return self._load_economics(tickers)
        now = time.monotonic()
        with self._eco_lock:
            have = {t: self._eco.get(t) for t in tickers}
        cold = [t for t, hit in have.items() if hit is None]
        stale = [t for t, hit in have.items() if hit is not None and self._eco_expired(hit, now)]
        if cold:
            self._load_economics(cold)
        if stale:
            self._eco_refresher.run(tuple(stale), lambda: self._load_economics(stale))
        with self._eco_lock:
            return {t: (self._eco.get(t) or (0, None))[1] for t in tickers}

    def _eco_expired(self, hit, now):
        return now - hit[0] > (self._eco_ttl if hit[1] is not None else ECONOMICS_RETRY)

    def _eco_fresh(self, ticker):
        """Nến vĩ mô còn hạn trong cache của economics_histories, không có thì None."""
        with self._eco_lock:
            hit = self._eco.get(ticker)
        return hit[1] if hit is not None and hit[1] is not None and not self._eco_expired(hit, time.monotonic()) else None

    def _load_economics(self, tickers):
        """Lấy song song nến các mã; mã lỗi thì ghi log, giữ bản cũ nếu có. Trả {mã: nến hoặc None}."""

        def one(ticker):
            try:
                return ticker, _days(self._fetch_bars(ticker, "1D", HISTORY_BARS))
            except TradingViewError as exc:
                log.warning("Vĩ mô: không lấy được %s: %s", ticker, exc)
                return ticker, None

        with ThreadPoolExecutor(max_workers=max(1, min(ECONOMICS_WORKERS, len(tickers)))) as pool:
            got = dict(pool.map(one, tickers))
        if self._eco_ttl > 0:
            stamp = time.monotonic()
            with self._eco_lock:
                for ticker, bars in got.items():
                    old = self._eco.get(ticker)
                    if bars is None and old is not None and old[1] is not None:
                        self._eco[ticker] = (stamp - self._eco_ttl + ECONOMICS_RETRY, old[1])  # lỗi: giữ bản cũ, thử lại sau
                    else:
                        self._eco[ticker] = (stamp, bars)
        return got

    def intraday_history(self, ticker, resolution):
        """Nến trong ngày qua websocket biểu đồ: resolution là số phút dạng chuỗi ('15', '60', '240').

        Trả [{"time", "open", "high", "low", "close"}] tăng dần, time = unix giây UTC lúc mở nến (chưa cộng múi giờ: trình
        duyệt cộng 7 giờ khi vẽ, như nến phút của cổ phiếu). Mã không có nến trong ngày (ECONOMICS) -> TradingViewError.
        """
        key = (ticker, resolution)
        cached = self._intraday_cache.get(key)
        if cached is not None:
            return cached
        bars = _bars(self._fetch_bars(ticker, resolution, INTRADAY_BARS))
        self._intraday_cache.set(key, bars)
        return bars

    def _fetch_bars(self, ticker, resolution, count):
        session = "cs_" + "".join(random.choices(string.ascii_lowercase, k=12))
        symbol = "=" + json.dumps({"adjustment": "splits", "symbol": ticker})
        deadline = time.monotonic() + HISTORY_TIMEOUT
        raw_bars = []
        try:
            with self._ws_connect(
                CHART_WS_URL,
                origin="https://www.tradingview.com",
                additional_headers={"User-Agent": self._session.headers["User-Agent"]},
                open_timeout=HISTORY_TIMEOUT,
                max_size=WS_MAX_SIZE,
            ) as ws:
                for func, params in (
                    ("set_auth_token", ["unauthorized_user_token"]),
                    ("chart_create_session", [session, ""]),
                    ("resolve_symbol", [session, "sym_1", symbol]),
                    ("create_series", [session, "s1", "s1", "sym_1", resolution, count, ""]),
                ):
                    ws.send(ws_pack(func, params))
                while True:
                    left = deadline - time.monotonic()
                    if left <= 0:
                        raise TimeoutError
                    for payload in ws_unpack(ws.recv(timeout=left)):
                        if payload.startswith("~h~"):  # nhịp tim: gửi lại y nguyên, không thì server đóng kết nối
                            ws.send(f"~m~{len(payload)}~m~{payload}")
                            continue
                        try:
                            msg = json.loads(payload)
                        except ValueError:
                            continue  # gói chào (thông tin phiên) không phải dạng {"m": ...}
                        kind, params = msg.get("m"), msg.get("p") or []
                        if kind in ("symbol_error", "series_error", "critical_error", "protocol_error"):
                            raise TradingViewError(f"TradingView không trả lịch sử {ticker}: {kind}")
                        if kind in ("timescale_update", "du") and len(params) > 1 and isinstance(params[1], dict):
                            raw_bars.extend(b.get("v") for b in params[1].get("s1", {}).get("s", []))
                        if kind == "series_completed":
                            return raw_bars
        except TimeoutError as exc:
            raise TradingViewError(f"TradingView không trả đủ lịch sử {ticker} sau {HISTORY_TIMEOUT} giây") from exc
        except (OSError, WebSocketException) as exc:
            raise TradingViewError(f"Không gọi được TradingView: {exc}") from exc

    def futures(self, tickers):
        """Giá hàng hóa, tickers dạng 'COMEX:SI1!' (hợp đồng gần nhất liên tục), 'TVC:GOLD' (giá giao ngay CFD) hoặc
        'FX_IDC:USDVND' (tỷ giá).

        Hợp đồng tương lai miễn phí nên trễ theo sàn, xem trường update_mode. Mã TradingView không có thì không có dòng trả về.
        """
        if not tickers:
            return []
        key = tuple(tickers)
        raw = self._futures_cache.get(key)
        if raw is None:
            payload = {"symbols": {"tickers": list(tickers)}, "columns": list(FUTURES_FIELDS)}
            raw = self._request("POST", SCANNER_URL.format(market="global"), json=payload)
            self._futures_cache.set(key, raw)
        return self._parse_rows(raw, FUTURES_FIELDS)

    def recent_daily(self, ticker, bars):
        """`bars` nến ngày gần nhất (đồ thị nhỏ của trang Hàng hóa), cùng dạng với ``daily_history``. Không giữ cache ở
        đây: người gọi tự giữ (services/commodities.py), để vài chục mã hàng hóa không đẩy nến lãi suất ra khỏi
        _history_cache."""
        return _days(self._fetch_bars(ticker, "1D", bars))

    def symbol(self, ticker):
        """Chi tiết một mã dạng 'HOSE:VNM'. Trả None nếu không tìm thấy."""
        # Endpoint "global" của scanner tra cứu được mã thuộc mọi sàn.
        raw = self._scan("global", self._tickers_payload([ticker], DETAIL_FIELDS))
        rows = self._parse_rows(raw, DETAIL_FIELDS) or self._vn_moved([ticker], DETAIL_FIELDS)
        return rows[0] if rows else None

    def search(self, text, limit=10):
        """Gợi ý mã theo từ khóa từ symbol-search của TradingView (chỉ cổ phiếu: chỉ số VN thêm ở /api/search, xem
        services/market_index.py).

        Mã VN trùng đúng từ khóa đứng trước: gõ "MWG" thì TradingView trả mã của sàn Mỹ đầu tiên, mà phím Enter
        mở kết quả đầu.
        """
        params = {"text": text, "type": "stock", "start": 0}
        cache_key = ("search", text)
        results = self._cache.get(cache_key)
        if results is None:
            results = self._request("GET", SEARCH_URL, params=params)
            self._cache.set(cache_key, results)
        typed = text.strip().upper().replace("-", "").replace(" ", "")
        out = []
        vn_first = sorted(results, key=lambda r: not (r.get("exchange") in VN_EXCHANGES and r.get("symbol") == typed))
        for r in vn_first[:limit]:
            exchange = r.get("exchange") or r.get("source_id") or ""
            symbol = r.get("symbol", "")
            out.append(
                {
                    "ticker": f"{exchange}:{symbol}",
                    "symbol": symbol,
                    "description": r.get("description", ""),
                    "exchange": exchange,
                    "currency": r.get("currency_code"),
                }
            )
        return out


# ---------- Báo giá realtime (websocket báo giá, một kết nối cho cả app) ----------
class QuoteWatcher:
    """Một người xem (một kết nối SSE): gom các mã vừa đổi số. Chỉ cần số MỚI NHẤT của mỗi mã nên không dồn hàng đợi."""

    def __init__(self):
        self._cond = threading.Condition()
        self._dirty = set()
        self._status = False

    def notify(self, tickers=(), status=False):
        with self._cond:
            self._dirty.update(tickers)
            self._status = self._status or status
            self._cond.notify()

    def wait(self, timeout):
        """Chờ tới khi có thay đổi hoặc hết giờ. Trả (các mã đổi số, trạng thái kết nối có đổi không)."""
        with self._cond:
            if not self._dirty and not self._status:
                self._cond.wait(timeout)
            dirty, self._dirty = self._dirty, set()
            status, self._status = self._status, False
            return dirty, status


class QuoteStream:
    """Giữ MỘT websocket báo giá của TradingView cho cả app, với danh sách mã cố định (rates.TICKERS: lãi suất, tỷ giá).

    Chỉ mở khi có người xem đầu tiên (``subscribe``), nên khởi động app, CLI, test không kết nối. Tự nối lại khi rớt (chờ
    theo QUOTE_RETRY), tự đóng khi không còn ai xem quá QUOTE_IDLE giây. Hàm công khai an toàn đa luồng.
    """

    def __init__(self, tickers, *, connect=ws_connect, idle_timeout=QUOTE_IDLE, silence=QUOTE_SILENCE,
                 retry=QUOTE_RETRY, poll=QUOTE_POLL):
        self.tickers = tuple(tickers)
        self._known = set(self.tickers)
        self._connect = connect  # test thay bằng kết nối giả
        self._idle_timeout = idle_timeout
        self._silence = silence
        self._retry = retry
        self._poll = poll
        self._clock = time.monotonic
        self._sleep = time.sleep
        self._lock = threading.Lock()
        self._watchers = set()
        self._quotes = {}  # ticker -> trường QUOTE_FIELDS đã gộp (TradingView chỉ gửi trường vừa đổi)
        self._status = {"state": "idle", "error": None}
        self._thread = None
        self._idle_since = self._clock()
        self._fails = 0

    # ----- API công khai (đa luồng) -----
    def subscribe(self):
        """Theo dõi mọi mã; nhớ gọi unsubscribe() khi xong. Chưa có kết nối thì mở trong luồng nền."""
        watcher = QuoteWatcher()
        with self._lock:
            self._watchers.add(watcher)
            if self._thread is None:
                self._status = {"state": "connecting", "error": None}
                self._thread = threading.Thread(target=self._main, name="tradingview-quotes", daemon=True)
                self._thread.start()
        return watcher

    def unsubscribe(self, watcher):
        with self._lock:
            if watcher in self._watchers:
                self._watchers.discard(watcher)
                if not self._watchers:
                    self._idle_since = self._clock()

    def status(self):
        """{"state": idle|connecting|connected|error, "error": lời báo hoặc None}."""
        with self._lock:
            return dict(self._status)

    def quote(self, ticker):
        """Số mới nhất của một mã, hoặc None nếu chưa nhận được.

        {"price": %/năm hoặc giá, "change": so với phiên trước (số vĩ mô: so với kỳ trước), "time": unix giây của số cuối
        (None với số vĩ mô), "session": "market" | "out_of_session"... , "bar": nến ngày đang chạy {"time" = 00:00 UTC của
        ngày giao dịch như daily_history, "open", "high", "low", "close"} hoặc None}.
        """
        with self._lock:
            q = dict(self._quotes.get(ticker) or {})
        price = q.get("lp")
        if not _is_num(price):
            return None
        return {
            "price": price,
            "change": q.get("ch") if _is_num(q.get("ch")) else None,
            "time": q.get("lp_time") if _is_num(q.get("lp_time")) else None,
            "session": q.get("current_session"),
            "bar": _quote_bar(q),
        }

    # ----- Luồng nền -----
    def _should_stop(self):
        """Không còn người xem quá idle_timeout giây: đánh dấu luồng đã dừng (dưới khóa, nên subscribe sau đó mở luồng
        mới) và bỏ số cũ (người xem sau không được thấy số cũ như số realtime)."""
        with self._lock:
            if self._watchers or self._clock() - self._idle_since < self._idle_timeout:
                return False
            self._thread = None
            self._quotes = {}
            self._status = {"state": "idle", "error": None}
            return True

    def _set_status(self, state, error=None):
        with self._lock:
            if self._status == {"state": state, "error": error}:
                return
            self._status = {"state": state, "error": error}
            watchers = list(self._watchers)
        for w in watchers:
            w.notify(status=True)

    def _main(self):
        while True:
            try:
                if self._run_once():
                    return
            except (OSError, WebSocketException, TimeoutError, TradingViewError) as exc:
                log.warning("Báo giá TradingView rớt: %s", exc)
                self._fail(exc)
            except Exception as exc:  # noqa: BLE001  lỗi lạ: luồng không được chết im lặng khi trang vẫn hiện "Realtime"
                log.exception("Báo giá TradingView lỗi lạ")
                self._fail(exc)
            end = self._clock() + self._retry[min(self._fails, len(self._retry)) - 1]
            while True:
                if self._should_stop():
                    return
                left = end - self._clock()
                if left <= 0:
                    break
                self._sleep(min(self._poll, left))

    def _fail(self, exc):
        self._fails += 1
        self._set_status("error", f"Mất kết nối realtime TradingView, đang nối lại: {exc}")

    def _run_once(self):
        """Một lần kết nối: True nếu dừng vì không còn người xem; rớt thì ném lỗi (``_main`` chờ rồi nối lại)."""
        if self._should_stop():
            return True
        self._set_status("connecting")
        session = "qs_" + "".join(random.choices(string.ascii_lowercase, k=12))
        with self._connect(
            CHART_WS_URL,
            origin="https://www.tradingview.com",
            additional_headers={"User-Agent": USER_AGENT},
            open_timeout=QUOTE_OPEN_TIMEOUT,
            max_size=WS_MAX_SIZE,
        ) as ws:
            for func, params in (
                ("set_auth_token", ["unauthorized_user_token"]),
                ("quote_create_session", [session]),
                ("quote_set_fields", [session, *QUOTE_FIELDS]),
                ("quote_add_symbols", [session, *self.tickers]),
            ):
                ws.send(ws_pack(func, params))
            self._set_status("connected")
            heard = self._clock()
            while True:
                if self._should_stop():
                    return True
                try:
                    raw = ws.recv(timeout=self._poll)
                except TimeoutError:
                    if self._clock() - heard > self._silence:
                        raise TimeoutError(f"{self._silence} giây không nhận được gì") from None
                    continue
                heard = self._clock()
                changed = set()
                for payload in ws_unpack(raw):
                    if payload.startswith("~h~"):  # nhịp tim: gửi lại y nguyên, không thì server đóng kết nối
                        ws.send(f"~m~{len(payload)}~m~{payload}")
                        continue
                    changed |= self._handle(payload)
                if changed:
                    self._fails = 0
                    with self._lock:
                        watchers = list(self._watchers)
                    for w in watchers:
                        w.notify(changed)

    def _handle(self, payload):
        """Một gói của websocket -> tập mã có số đổi. Gói lỗi phiên thì ném TradingViewError để nối lại."""
        try:
            msg = json.loads(payload)
        except ValueError:
            return set()  # gói chào (thông tin phiên) không phải dạng {"m": ...}
        if not isinstance(msg, dict):
            return set()
        kind, params = msg.get("m"), msg.get("p") or []
        if kind in ("critical_error", "protocol_error"):
            raise TradingViewError(f"TradingView báo lỗi phiên báo giá: {kind}")
        if kind != "qsd" or len(params) < 2 or not isinstance(params[1], dict):
            return set()
        data = params[1]
        ticker, values = data.get("n"), data.get("v")
        if data.get("s") != "ok" or ticker not in self._known or not isinstance(values, dict):
            return set()
        fresh = {k: values[k] for k in QUOTE_FIELDS if k in values}
        with self._lock:
            cur = self._quotes.setdefault(ticker, {})
            if all(cur.get(k) == v for k, v in fresh.items()):
                return set()
            cur.update(fresh)
        return {ticker}


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _quote_bar(q):
    """Trường báo giá -> nến ngày đang chạy, cùng quy ước với ``_days``; thiếu giờ mở phiên hoặc số thì None."""
    t, close = q.get("open_time"), q.get("lp")
    if not _is_num(t) or not _is_num(close):
        return None
    o, h, lo = (q.get(k) for k in ("open_price", "high_price", "low_price"))
    return {
        "time": int((t + SESSION_SHIFT) // DAY * DAY),
        "open": o if _is_num(o) else close,
        # Cao, thấp và số cuối là các gói riêng: chưa kịp nhận gói cao/thấp mới thì vẫn không để số cuối nằm ngoài biên độ.
        "high": max(h, close) if _is_num(h) else close,
        "low": min(lo, close) if _is_num(lo) else close,
        "close": close,
    }


# ---------- Websocket biểu đồ: đóng gói, tách gói, chuẩn hóa nến (hàm thuần, test không cần mạng) ----------
def ws_pack(func, params):
    """{"m": func, "p": params} -> '~m~<độ dài>~m~<json>' (khung của websocket biểu đồ TradingView)."""
    body = json.dumps({"m": func, "p": params}, separators=(",", ":"))
    return f"~m~{len(body)}~m~{body}"


def ws_unpack(raw):
    """Một khung có thể chứa nhiều gói '~m~<độ dài>~m~<nội dung>': tách theo độ dài (nội dung có thể chứa '~m~')."""
    out, i = [], 0
    while raw.startswith("~m~", i):
        j = raw.find("~m~", i + 3)
        if j < 0 or not raw[i + 3:j].isdigit():
            break
        size = int(raw[i + 3:j])
        out.append(raw[j + 3:j + 3 + size])
        i = j + 3 + size
    return out


def _bars(raw_bars):
    """[t, o, h, l, c, ...] -> nến giữ nguyên giờ mở nến (unix giây UTC), tăng dần; trùng giờ thì giữ nến sau."""
    by_time = {}
    for v in raw_bars:
        if not isinstance(v, list) or len(v) < 5 or not all(isinstance(x, (int, float)) for x in v[:5]):
            continue
        t = int(v[0])
        by_time[t] = {"time": t, "open": v[1], "high": v[2], "low": v[3], "close": v[4]}
    return [by_time[t] for t in sorted(by_time)]


def _days(raw_bars):
    """[t, o, h, l, c, ...] -> nến ngày đặt lúc 00:00 UTC của ngày giao dịch, tăng dần; trùng ngày thì giữ nến sau."""
    by_day = {}
    for v in raw_bars:
        if not isinstance(v, list) or len(v) < 5 or not all(isinstance(x, (int, float)) for x in v[:5]):
            continue
        day = int((v[0] + SESSION_SHIFT) // DAY * DAY)
        by_day[day] = {"time": day, "open": v[1], "high": v[2], "low": v[3], "close": v[4]}
    return [by_day[d] for d in sorted(by_day)]
