"""Client gọi API không chính thức (scanner / symbol-search) của TradingView.

Các endpoint này không có tài liệu chính thức nên có thể thay đổi bất kỳ lúc nào.
Toàn bộ việc gọi TradingView được gói trong file này để dễ thay thế/sửa về sau.
"""

import json

import requests

from .cache import TTLCache

SCANNER_URL = "https://scanner.tradingview.com/{market}/scan"
SEARCH_URL = "https://symbol-search.tradingview.com/symbol_search/"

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

# Hợp đồng tương lai hàng hóa (trang Hàng hóa, services/commodities.py), thị trường "futures" của scanner.
# Đối chiếu dữ liệu thật ngày 25/12/2026: currency "USX" là cent Mỹ; update_mode "delayed_streaming_600" là trễ
# 600 giây (MYX 900, TOCOM 1200); pricescale là 10^số chữ số thập phân (CBOT nông sản dùng phân số: 8).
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

# Trang Hàng hóa tự làm mới 5 giây một lần: giữ kết quả futures ngắn hơn CACHE_TTL chung để không cộng thêm độ trễ.
FUTURES_CACHE_TTL = 5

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
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
                ),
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
        """Giá của nhiều mã (có thể khác sàn). tickers: ['HOSE:VNM', 'NASDAQ:AAPL']."""
        if not tickers:
            return []
        raw = self._scan("global", self._tickers_payload(tickers, LIST_FIELDS))
        return self._parse_rows(raw, LIST_FIELDS)

    def futures(self, tickers):
        """Giá hợp đồng tương lai, tickers dạng 'COMEX:SI1!' (hợp đồng gần nhất liên tục).

        Dữ liệu miễn phí nên trễ theo sàn, xem trường update_mode. Mã TradingView không có thì không có dòng trả về.
        """
        if not tickers:
            return []
        key = tuple(tickers)
        raw = self._futures_cache.get(key)
        if raw is None:
            payload = {"symbols": {"tickers": list(tickers)}, "columns": list(FUTURES_FIELDS)}
            raw = self._request("POST", SCANNER_URL.format(market="futures"), json=payload)
            self._futures_cache.set(key, raw)
        return self._parse_rows(raw, FUTURES_FIELDS)

    def symbol(self, ticker):
        """Chi tiết một mã dạng 'HOSE:VNM'. Trả None nếu không tìm thấy."""
        # Endpoint "global" của scanner tra cứu được mã thuộc mọi sàn.
        raw = self._scan("global", self._tickers_payload([ticker], DETAIL_FIELDS))
        rows = self._parse_rows(raw, DETAIL_FIELDS)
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
