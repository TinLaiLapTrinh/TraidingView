"""Lịch sử giá (OHLCV) lấy theo yêu cầu khi người dùng mở chi tiết một mã.

Nguồn: hai API công khai của VNDirect. Cả hai đều KHÔNG chính thức, dành cho chính web của
họ nên có thể đổi/giới hạn bất kỳ lúc nào, và điều khoản sử dụng chưa được kiểm tra — cân nhắc
trước khi dùng cho mục đích thương mại. Chỉ phủ HOSE, HNX, UPCOM.

- finfo (`api-finfo.vndirect.com.vn/v4/stock_prices`): khung NGÀY của cổ phiếu/ETF. Trả đủ giá gốc
  lẫn giá điều chỉnh nên cho phép chọn loại giá. Không có chỉ số.
- dchart (`dchart-api.vndirect.com.vn/dchart/history`): khung phút/giờ và chỉ số. Giá phút/giờ
  luôn là giá đã điều chỉnh, không có bản gốc.
"""

import datetime as dt
import time

import requests

from .cache import TTLCache

DCHART_URL = "https://dchart-api.vndirect.com.vn/dchart/history"
FINFO_URL = "https://api-finfo.vndirect.com.vn/v4/stock_prices"
STOCKS_URL = "https://api-finfo.vndirect.com.vn/v4/stocks"
RATIOS_LATEST_URL = "https://api-finfo.vndirect.com.vn/v4/ratios/latest"
# Thanh thông tin trang biểu đồ (đối chiếu FPT ngày 24/12/2026): khối ngoại theo ngày (có cả phiên đang chạy), tự doanh
# theo ngày (tới phiên trước), sự kiện quyền (cổ tức tiền). KL theo cổ phiếu, giá trị theo đồng, cổ tức đồng/cổ phiếu.
FOREIGNS_URL = "https://api-finfo.vndirect.com.vn/v4/foreigns"
PROPRIETARY_URL = "https://api-finfo.vndirect.com.vn/v4/proprietary_trading"
EVENTS_URL = "https://api-finfo.vndirect.com.vn/v4/events"
# Tin gắn mã (tagCodes) cho mục Tin tức của trang biểu đồ; services/news.py đọc bản ghi và lọc nhóm tin (đo 26/12/2026).
NEWS_URL = "https://api-finfo.vndirect.com.vn/v4/news"
NEWS_FIELDS = "newsTitle,newsAbstract,newsGroup,newsSource,newsDate,newsTime,newsUrl,dstockUrl,thumbnailUrl,tagCodes,attachments,locale"
# Trang chủ (services/home.py, đối chiếu phiên 24/12/2026): số liệu từng sàn theo ngày, có cả phiên đang chạy.
MARKET_PRICES_URL = "https://api-finfo.vndirect.com.vn/v4/vnmarket_prices"
# Phái sinh cho ảnh bản tin (đo 27/12/2026, phiên 25/12): derivative_prices trả từng hợp đồng tương lai (type FU, ~14 hợp đồng
# mỗi phiên, có sau phiên khoảng 15h12) gồm mã KRX (41I1H1000) và mã chung (deriCode VN30F1M); giá theo điểm, OI và nmVolume
# theo hợp đồng, nmValue theo đồng giá trị danh nghĩa (VN30F1M 25/12: 1.672 điểm, OI 36.888, 231.653 HĐ). foreigns với type FU
# trả khối ngoại từng hợp đồng theo cùng mã KRX, KL theo hợp đồng, giá trị theo đồng (25/12: 41I1H1000 ròng +1.178 HĐ, +197,2
# tỷ). Không dùng mã gộp FU_HNX: nó cộng cả VN100 và trái phiếu (25/12: +1.174 so với +1.176 của riêng VN30). VNDirect không
# có số tự doanh hay nhà đầu tư cá nhân trên phái sinh (proprietary_trading trả rỗng với mã hợp đồng).
DERIVATIVE_PRICES_URL = "https://api-finfo.vndirect.com.vn/v4/derivative_prices"
FUTURES_FIELDS = "code,deriCode,date,close,change,openInterest,nmVolume,nmValue"
# BCTC, hồ sơ, cổ đông (tab Tài chính của thanh thông tin, báo cáo doanh nghiệp; services/financials.py tính). Đo 27/12/2026:
# financial_models trả tên từng dòng theo mẫu BCTC của mã (doanh nghiệp thường 1/2/3, ngân hàng 101/102/103, chứng khoán 89/90/91 hoặc
# 201/202/203, bảo hiểm 411/412/413); financial_statements trả số theo đồng, lọc được theo itemCode và fiscalDate; ratios trả lịch sử
# P/E, P/B theo ngày (PNJ có từ 2021). Số liệu chỉ đổi khi doanh nghiệp công bố BCTC: giữ FIN_TTL giây.
FIN_MODELS_URL = "https://api-finfo.vndirect.com.vn/v4/financial_models"
FIN_STATEMENTS_URL = "https://api-finfo.vndirect.com.vn/v4/financial_statements"
RATIOS_URL = "https://api-finfo.vndirect.com.vn/v4/ratios"
PROFILES_URL = "https://api-finfo.vndirect.com.vn/v4/company_profiles"
SHAREHOLDERS_URL = "https://api-finfo.vndirect.com.vn/v4/shareholders"
FIN_TTL = 6 * 3600
FIN_KINDS = ("BALANCESHEET", "INCOME", "CASHFLOW")  # modelTypeName của ba báo cáo chính (bỏ thuyết minh, chỉ tiêu tóm tắt)
FINFO_PAGE_SIZE = 5000
SESSION_PAGE_SIZE = 5000  # một phiên cả ba sàn (~1.540 mã; khối ngoại kèm chứng quyền ~2.800 dòng)
FINFO_MAX_PAGES = 5

# 3 sàn niêm yết VN (giá trị cột "floor" của VNDirect, trùng tên "exchange" của TradingView).
VN_FLOORS = ("HOSE", "HNX", "UPCOM")

# Khung thời gian hỗ trợ -> số ngày lấy mặc định khi client không truyền from/to.
# (Nguồn không có khung tuần/tháng.)
DEFAULT_LOOKBACK_DAYS = {
    "1": 5,
    "5": 30,
    "15": 90,
    "30": 180,
    "60": 180,  # xa hơn chỉ còn vài phiên lẻ, giá chưa điều chỉnh
    "D": 365 * 30,  # toàn bộ lịch sử có sẵn (~từ 2013)
}
RESOLUTIONS = tuple(DEFAULT_LOOKBACK_DAYS)

# Nguồn trả giá cổ phiếu/ETF theo nghìn đồng (VIC = 237 <-> 237.000đ), còn chỉ số giữ nguyên.
STOCK_PRICE_SCALE = 1000
INDEX_PRICE_SCALE = 1


class HistoryError(Exception):
    """Lỗi khi lấy lịch sử giá (mạng, timeout, nguồn trả dữ liệu lạ)."""


def _utc_date(ts):
    return dt.datetime.fromtimestamp(max(ts, 0), dt.timezone.utc).date()


def _date_to_ts(text):
    """'2013-01-02' -> unix giây lúc 00:00 UTC (cùng quy ước với nến ngày của dchart)."""
    return int(dt.datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp())


class HistoryClient:
    def __init__(self, timeout=10.0, cache_ttl=60):
        self.timeout = timeout
        # Mỗi mục có thể là hàng nghìn nến nên giới hạn số mục để tiết kiệm RAM.
        self._cache = TTLCache(cache_ttl, max_entries=100)
        self._slow = TTLCache(FIN_TTL, max_entries=300)  # BCTC, hồ sơ, rổ chỉ số: đổi theo quý, không theo phút
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": "Mozilla/5.0 (StockBoard)"})

    # ---------- HTTP ----------
    def _get_json(self, url, params):
        try:
            resp = self._session.get(url, params=params, timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as exc:
            raise HistoryError(f"Không lấy được lịch sử giá: {exc}") from exc
        except ValueError as exc:
            raise HistoryError("Nguồn lịch sử giá trả về dữ liệu không hợp lệ") from exc

    def _fetch(self, symbol, resolution, start, end):
        """dchart: mảng cột t/o/h/l/c/v (giá đã điều chỉnh)."""
        return self._get_json(
            DCHART_URL, {"symbol": symbol, "resolution": resolution, "from": start, "to": end}
        )

    def _fetch_finfo(self, symbol, from_date, to_date):
        """finfo: danh sách bản ghi theo ngày (đã gộp các trang), tăng dần theo ngày."""
        rows = []
        for page in range(1, FINFO_MAX_PAGES + 1):
            raw = self._get_json(
                FINFO_URL,
                {
                    "q": f"code:{symbol}~date:gte:{from_date}~date:lte:{to_date}",
                    "size": FINFO_PAGE_SIZE,
                    "page": page,
                    "sort": "date",
                },
            )
            rows.extend(raw.get("data") or [])
            if page >= (raw.get("totalPages") or 1):
                break
        return rows

    # ---------- Chuyển đổi dữ liệu ----------
    @staticmethod
    def _parse(raw, price_scale):
        """Phản hồi dchart -> danh sách nến."""
        status = raw.get("s")
        if status == "no_data":
            return []
        if status != "ok":
            raise HistoryError(f"Nguồn lịch sử giá báo lỗi: {status!r}")

        candles = {}
        for t, o, h, l, c, v in zip(*(raw.get(k, []) for k in ("t", "o", "h", "l", "c", "v"))):
            if None in (t, o, h, l, c):
                continue
            candles[int(t)] = {  # dict theo thời gian: loại trùng, sắp xếp ở dưới
                "time": int(t),
                "open": round(o * price_scale, 2),
                "high": round(h * price_scale, 2),
                "low": round(l * price_scale, 2),
                "close": round(c * price_scale, 2),
                "volume": v or 0,
            }
        return [candles[t] for t in sorted(candles)]

    @staticmethod
    def _parse_finfo(rows, adjusted):
        """Bản ghi finfo -> danh sách nến ngày.

        Giá điều chỉnh = adOpen/adHigh/adLow/adClose, giá gốc = open/high/low/close.
        Khối lượng = khớp lệnh + thỏa thuận. Khi xem giá điều chỉnh, khối lượng được nhân
        theo hệ số của ngày (close/adClose) để cùng "thang" với giá — giá giảm bao nhiêu lần
        thì số cổ phiếu tăng bấy nhiêu lần.
        """
        keys = ("adOpen", "adHigh", "adLow", "adClose") if adjusted else ("open", "high", "low", "close")
        candles = {}
        for r in rows:
            o, h, l, c = (r.get(k) for k in keys)
            if not c:  # ngày không có giá
                continue
            o, h, l = (x or c for x in (o, h, l))

            factor = 1.0
            if adjusted and r.get("close") and r.get("adClose"):
                factor = r["close"] / r["adClose"]
            volume = ((r.get("nmVolume") or 0) + (r.get("ptVolume") or 0)) * factor

            t = _date_to_ts(r["date"])
            candles[t] = {
                "time": t,
                "open": round(o * STOCK_PRICE_SCALE, 2),
                "high": round(h * STOCK_PRICE_SCALE, 2),
                "low": round(l * STOCK_PRICE_SCALE, 2),
                "close": round(c * STOCK_PRICE_SCALE, 2),
                "volume": int(round(volume)),
            }
        return [candles[t] for t in sorted(candles)]

    def _daily_from_finfo(self, symbol, from_ts, to_ts, adjusted):
        """Nến ngày từ finfo, hoặc None nếu nên chuyển sang dchart."""
        try:
            rows = self._fetch_finfo(symbol, _utc_date(from_ts), _utc_date(to_ts))
        except HistoryError:
            if not adjusted:
                raise  # không có nguồn khác cho giá gốc
            return None  # giá điều chỉnh vẫn lấy được từ dchart
        candles = self._parse_finfo(rows, adjusted)
        if not candles:
            return None  # finfo không phủ mã này (ví dụ chỉ số)
        return {"candles": candles, "adjusted": adjusted, "adjustable": True}

    def list_stocks(self, floors=VN_FLOORS, page_size=1000, types=("STOCK", "ETF")):
        """Danh sách cổ phiếu đang niêm yết 3 sàn VN (VNDirect finfo /v4/stocks).

        Đầy đủ hơn TradingView vì gồm cả UPCOM nhỏ/thanh khoản thấp. Trả list bản ghi
        {code, floor, companyName, shortName, type, status, listedDate, ...}.
        """
        wanted = set(floors) if floors else None
        # Gộp theo mã: nếu không sắp xếp, VNDirect có lúc trả các trang chồng lên nhau
        # (trang 2 lặp lại mã của trang 1) nên đếm đủ số dòng mà vẫn thiếu mã.
        by_code = {}
        page = 1
        total = None
        while True:
            raw = self._get_json(
                STOCKS_URL,
                {"q": f"type:{','.join(types)}~status:LISTED", "size": page_size, "page": page, "sort": "code"},
            )
            data = raw.get("data") or []
            for r in data:
                if r.get("code"):
                    by_code[r["code"]] = r
            if total is None:
                total = raw.get("totalElements")
            if not data or len(data) < page_size or (total and page * page_size >= total):
                break
            page += 1
        rows = list(by_code.values())
        if total and len(rows) < total:
            raise HistoryError(f"Danh sách mã VNDirect thiếu: {len(rows)}/{total}")
        if wanted is not None:
            rows = [r for r in rows if r.get("floor") in wanted]
        return rows

    def ratios_latest(self, code, ratio_codes):
        """Giá trị MỚI NHẤT của từng ratioCode cho một mã (VNDirect finfo /v4/ratios/latest).

        code: mã trần, ví dụ 'VNM'. ratio_codes: iterable mã chỉ số (PRICE_TO_EARNINGS...).
        Trả dict {ratioCode: value}; mỗi chỉ số có reportDate riêng nên lấy bản mới nhất.
        """
        raw = self._get_json(
            RATIOS_LATEST_URL,
            {
                "order": "reportDate",
                "where": f"code:{code}",
                "filter": "ratioCode:" + ",".join(ratio_codes),
                "size": 500,
            },
        )
        latest, seen = {}, {}
        for d in raw.get("data") or []:
            rc = d.get("ratioCode")
            rd = d.get("reportDate") or ""
            if rc and (rc not in seen or rd > seen[rc]):
                seen[rc] = rd
                latest[rc] = d.get("value")
        return latest

    # ---------- Thanh thông tin trang biểu đồ ----------
    def _cached(self, key, fetch):
        hit = self._cache.get(key)
        if hit is None:
            hit = fetch()
            self._cache.set(key, hit)
        return hit

    @staticmethod
    def _num(v):
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    @staticmethod
    def _int(v):
        return int(round(v)) if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    def foreign_flow(self, code, days=20):
        """Khối ngoại mua bán khớp lệnh theo ngày, cũ -> mới: [{date, buy_volume, sell_volume, buy_value, sell_value,
        net_value, room, room_total}]. Có cả phiên đang chạy (VNDirect cập nhật trong phiên). room = số cổ phiếu nhà đầu tư
        nước ngoài còn được mua, room_total = tổng room theo luật."""

        def fetch():
            raw = self._get_json(FOREIGNS_URL, {"q": f"code:{code}", "sort": "tradingDate", "size": days})
            rows = [r for r in raw.get("data") or [] if r.get("tradingDate")]
            return [
                {
                    "date": r["tradingDate"],
                    "buy_volume": self._int(r.get("buyVol")),
                    "sell_volume": self._int(r.get("sellVol")),
                    "buy_value": self._int(r.get("buyVal")),
                    "sell_value": self._int(r.get("sellVal")),
                    "net_value": self._int(r.get("netVal")),
                    "room": self._int(r.get("currentRoom")),
                    "room_total": self._int(r.get("totalRoom")),
                }
                for r in sorted(rows, key=lambda r: r["tradingDate"])
            ]

        return self._cached(("foreigns", code, days), fetch)

    def foreign_day(self, date):
        """Khối ngoại của MỌI mã trong một phiên (date ISO 'YYYY-MM-DD'), cho `flask refresh-foreign`:
        [{symbol, buy_value, sell_value, net_value (đồng), buy_volume, sell_volume, total_room, current_room (cổ phiếu)}].
        Chỉ cổ phiếu và ETF (nguồn trả kèm chứng quyền, ~2.800 dòng mỗi phiên, đo 26/12/2026); phiên không giao dịch thì rỗng.
        Không giữ cache: mỗi phiên chỉ nạp một lần."""
        rows = []
        for page in range(1, FINFO_MAX_PAGES + 1):
            raw = self._get_json(FOREIGNS_URL, {"q": f"tradingDate:{date}", "size": SESSION_PAGE_SIZE, "page": page})
            rows.extend(raw.get("data") or [])
            if page >= (raw.get("totalPages") or 1):
                break
        return [
            {
                "symbol": r["code"],
                "buy_value": self._num(r.get("buyVal")),
                "sell_value": self._num(r.get("sellVal")),
                "net_value": self._num(r.get("netVal")),
                "buy_volume": self._int(r.get("buyVol")),
                "sell_volume": self._int(r.get("sellVol")),
                "total_room": self._int(r.get("totalRoom")),
                "current_room": self._int(r.get("currentRoom")),
            }
            for r in rows
            if r.get("code") and r.get("tradingDate") == date and (r.get("type") or "").upper() in ("STOCK", "ETF")
        ]

    def proprietary_flow(self, code, days=20):
        """Tự doanh công ty chứng khoán mua bán theo ngày (tới phiên trước), cũ -> mới:
        [{date, buy_volume, sell_volume, buy_value, sell_value, net_value}]."""

        def fetch():
            raw = self._get_json(PROPRIETARY_URL, {"q": f"code:{code}", "sort": "date", "size": days})
            rows = [r for r in raw.get("data") or [] if r.get("date")]
            return [
                {
                    "date": r["date"],
                    "buy_volume": self._int(r.get("buyingVol")),
                    "sell_volume": self._int(r.get("sellingVol")),
                    "buy_value": self._int(r.get("buyingVal")),
                    "sell_value": self._int(r.get("sellingVal")),
                    "net_value": self._int(r.get("netVal")),
                }
                for r in sorted(rows, key=lambda r: r["date"])
            ]

        return self._cached(("proprietary", code, days), fetch)

    def trading_values(self, code, days=20):
        """Giá trị giao dịch theo ngày (finfo stock_prices), cũ -> mới: [{date, match_value, deal_value, match_volume,
        deal_volume}]. Giá trị theo đồng (nmValue, ptValue: FPT 24/12/2026 khớp 350.220.110.000, thỏa thuận 100.207.185.000,
        đối chiếu "GT khớp 350,2 tỷ" của bảng giá), KL theo cổ phiếu; match_ = khớp lệnh, deal_ = thỏa thuận."""

        def fetch():
            raw = self._get_json(FINFO_URL, {"q": f"code:{code}", "sort": "date", "size": days})
            rows = [r for r in raw.get("data") or [] if r.get("date")]
            return [
                {
                    "date": r["date"],
                    "match_value": self._int(r.get("nmValue")),
                    "deal_value": self._int(r.get("ptValue")),
                    "match_volume": self._int(r.get("nmVolume")),
                    "deal_volume": self._int(r.get("ptVolume")),
                }
                for r in sorted(rows, key=lambda r: r["date"])
            ]

        return self._cached(("values", code, days), fetch)

    def cash_dividends(self, code, size=12):
        """Các lần trả cổ tức bằng tiền gần nhất, mới -> cũ: [{ex_date, amount}] (amount: đồng/cổ phiếu, ex_date: ngày GDKHQ)."""

        def fetch():
            raw = self._get_json(
                EVENTS_URL,
                {"q": f"code:{code}~type:DIVIDEND~locale:VN", "sort": "effectiveDate:desc", "size": size},
            )
            out = []
            for r in raw.get("data") or []:
                amount = self._num(r.get("dividend"))
                if r.get("effectiveDate") and amount:
                    out.append({"ex_date": r["effectiveDate"], "amount": amount})
            return sorted(out, key=lambda r: r["ex_date"], reverse=True)

        return self._cached(("dividends", code, size), fetch)

    def news(self, code, size=20, groups=()):
        """Tin gắn mã `code` (FPT), mới -> cũ: bản ghi thô của VNDirect {newsTitle, newsAbstract, newsGroup, newsSource,
        newsDate, newsTime (giờ Việt Nam), newsUrl, thumbnailUrl, tagCodes, attachments, locale...}. Không giữ cache ở đây:
        services/news.py giữ kết quả đã gộp các nguồn.

        groups: chỉ lấy các nhóm tin này (newsGroup), lọc ngay ở VNDirect. Đo 28/12/2026: q nhận
        "tagCodes:FPT~newsGroup:a,b" (dấu ~ là "và", dấu phẩy là "hoặc"); không lọc thì 20 tin của FPT có 5 tin vĩ mô, thế
        giới bị bỏ sau khi tải, lọc ở nguồn thì còn 19/20 tin dùng được."""
        # fields: bỏ newsContent (toàn văn HTML): 20 tin còn 19 KB thay vì 155 KB (đo 26/12/2026).
        query = f"tagCodes:{code}" + (f"~newsGroup:{','.join(groups)}" if groups else "")
        params = {"q": query, "sort": "newsDate:desc", "size": size, "fields": NEWS_FIELDS}
        raw = self._get_json(NEWS_URL, params)
        rows = raw.get("data") if isinstance(raw, dict) else None
        return rows if isinstance(rows, list) else []

    # ---------- Trang chủ (services/home.py giữ kết quả, ở đây chỉ gọi mạng) ----------
    def market_prices(self, codes, size=20):
        """Số liệu chỉ số theo ngày, mới -> cũ (bản ghi gốc của VNDirect): điểm, GT khớp (nmValue), thỏa thuận (ptValue), số mã
        advances / declines / noChange / ceilingStocks / floorStocks. codes: VNINDEX, VN30, HNX, UPCOM."""
        raw = self._get_json(MARKET_PRICES_URL, {"q": f"code:{','.join(codes)}", "sort": "date:desc", "size": size})
        return [r for r in raw.get("data") or [] if r.get("code") and r.get("date")]

    def session_prices(self, day, fields=None):
        """Giá mọi mã 3 sàn của một phiên (ISO) trong một lần gọi (~1.540 dòng, có cả phiên đang chạy). Giá theo nghìn đồng,
        giá trị theo đồng: nmValue = khớp lệnh, ptValue = thỏa thuận."""
        params = {"q": f"date:{day}", "size": SESSION_PAGE_SIZE, "sort": "code"}
        if fields:
            params["fields"] = ",".join(fields)
        return [r for r in self._get_json(FINFO_URL, params).get("data") or [] if r.get("code")]

    def session_foreign(self, day):
        """{mã: khối ngoại mua ròng (đồng)} của mọi cổ phiếu trong một phiên."""
        raw = self._get_json(FOREIGNS_URL, {"q": f"tradingDate:{day}~type:STOCK", "size": SESSION_PAGE_SIZE})
        return {r["code"]: r["netVal"] for r in raw.get("data") or [] if r.get("code") and self._num(r.get("netVal")) is not None}

    def proprietary_day(self, day):
        """{mã: tự doanh công ty chứng khoán mua ròng (đồng)} của mọi cổ phiếu trong một phiên đã công bố (ISO). Nguồn công bố sau
        phiên và chỉ có mã tự doanh có giao dịch (25/12/2026: 68 mã, HOSE −67,9 tỷ; HCM −412 tỷ gồm cả thỏa thuận)."""
        raw = self._get_json(PROPRIETARY_URL, {"q": f"date:{day}~type:STOCK", "size": SESSION_PAGE_SIZE})
        return {r["code"]: self._num(r.get("netVal")) for r in raw.get("data") or []
                if r.get("code") and r.get("date") == day and self._num(r.get("netVal")) is not None}

    def foreign_by_floor(self, size=9):
        """{(sàn, ngày): khối ngoại mua ròng (đồng)} của cổ phiếu từng sàn, vài phiên gần nhất.

        Dòng cổ phiếu (STOCK_*) có phiên nguồn để mua bán đều 0 (HOSE 31/12/2026) trong khi dòng cả sàn (VNINDEX...) có đủ: +315,5 tỷ.
        Khi đó lấy dòng cả sàn, gồm thêm ETF, chứng quyền; các phiên đủ hai dòng thường lệch vài tỷ, có hôm vài chục tỷ."""
        raw = self._get_json(FOREIGNS_URL, {"q": "code:STOCK_HOSE,STOCK_HNX,STOCK_UPCOM,VNINDEX,HNX,UPCOM", "sort": "tradingDate:desc", "size": 2 * size})
        stocks, floors = {}, {}
        for r in raw.get("data") or []:
            if r.get("tradingDate"):
                of = stocks if str(r.get("code")).startswith("STOCK_") else floors
                of[(r["floor"], r["tradingDate"])] = r
        empty = lambda r: not (self._num(r.get("buyVal")) or self._num(r.get("sellVal")) or self._num(r.get("netVal")))  # noqa: E731
        return {k: self._num((floors.get(k, r) if empty(r) else r).get("netVal")) for k, r in {**floors, **stocks}.items()}

    def futures_prices(self, since):
        """Mọi hợp đồng tương lai từ ngày since (ISO) tới nay, mới -> cũ: [{code, deri_code, date, close (điểm), change,
        open_interest, volume (hợp đồng), value (đồng, giá trị danh nghĩa)}]."""

        def fetch():
            rows = self._all_pages(DERIVATIVE_PRICES_URL, {"q": f"type:FU~date:gte:{since}", "sort": "date:desc",
                                                           "size": SESSION_PAGE_SIZE, "fields": FUTURES_FIELDS})
            return [
                {
                    "code": r["code"], "deri_code": r.get("deriCode") or "", "date": r["date"],
                    "close": self._num(r.get("close")), "change": self._num(r.get("change")),
                    "open_interest": self._int(r.get("openInterest")), "volume": self._int(r.get("nmVolume")),
                    "value": self._num(r.get("nmValue")),
                }
                for r in rows if r.get("code") and r.get("date")
            ]

        return self._cached(("futures", since), fetch)

    def futures_foreign(self, since):
        """Khối ngoại mua bán từng hợp đồng tương lai từ ngày since (ISO), mới -> cũ: [{code (mã KRX), date, buy_volume,
        sell_volume, net_volume (hợp đồng), net_value (đồng)}]."""

        def fetch():
            rows = self._all_pages(FOREIGNS_URL, {"q": f"type:FU~tradingDate:gte:{since}", "sort": "tradingDate:desc",
                                                  "size": SESSION_PAGE_SIZE})
            return [
                {
                    "code": r["code"], "date": r["tradingDate"], "buy_volume": self._int(r.get("buyVol")),
                    "sell_volume": self._int(r.get("sellVol")), "net_volume": self._int(r.get("netVol")),
                    "net_value": self._num(r.get("netVal")),
                }
                for r in rows if r.get("code") and r.get("tradingDate")
            ]

        return self._cached(("futures_foreign", since), fetch)

    def ratios_cached(self, code, ratio_codes):
        """ratios_latest giữ trong cache (thanh thông tin hỏi lại mỗi lần đổi mã)."""
        codes = tuple(ratio_codes)
        return self._cached(("ratios", code, codes), lambda: self.ratios_latest(code, codes))

    # ---------- BCTC, hồ sơ doanh nghiệp (services/financials.py tính, ở đây chỉ gọi mạng) ----------
    def _slow_cached(self, key, fetch):
        hit = self._slow.get(key)
        if hit is None:
            hit = fetch()
            self._slow.set(key, hit)
        return hit

    def _all_pages(self, url, params):
        rows = []
        for page in range(1, FINFO_MAX_PAGES + 1):
            raw = self._get_json(url, {**params, "page": page})
            rows.extend(raw.get("data") or [])
            if page >= (raw.get("totalPages") or 1):
                break
        return rows

    def financial_models(self, code):
        """Các dòng của ba báo cáo theo mẫu BCTC của mã: [{model, kind, form, note, item, name, level, order}]. kind là
        BALANCESHEET, INCOME hoặc CASHFLOW; một loại có thể có vài mẫu (ngân hàng 101 và 111), services/financials.py chọn mẫu
        có số."""

        def fetch():
            rows = self._all_pages(FIN_MODELS_URL, {"q": f"codeList:{code}~displayLevel:0,1,2,3", "sort": "displayOrder:asc",
                                                   "size": 2000})
            out = []
            for r in rows:
                codes = str(r.get("codeList") or "").split(",")
                if r.get("modelTypeName") not in FIN_KINDS or code not in codes or r.get("itemCode") is None:
                    continue  # codeList:PNJ còn khớp mẫu của mã khác bắt đầu bằng PNJ: lọc lại cho đúng mã
                out.append({
                    "model": int(r["modelType"]), "kind": r["modelTypeName"], "form": r.get("companyForm") or "",
                    "note": r.get("note") or "", "item": int(r["itemCode"]), "name": (r.get("itemVnName") or "").strip(),
                    "level": int(r.get("displayLevel") or 0), "order": float(r.get("displayOrder") or 0),
                })
            return out

        return self._slow_cached(("fin_models", code), fetch)

    def fiscal_dates(self, code, report_type="QUARTER", count=9, model_types=()):
        """Ngày kết thúc của `count` kỳ BCTC gần nhất (mới -> cũ), dò theo dòng tổng tài sản (12700, có ở mọi mẫu)."""
        types = ",".join(str(m) for m in model_types) if model_types else "1,89,101,201,411"

        def fetch():
            raw = self._get_json(FIN_STATEMENTS_URL, {
                "q": f"code:{code}~reportType:{report_type}~modelType:{types}~itemCode:12700",
                "sort": "fiscalDate:desc", "size": count * 3, "fields": "fiscalDate,numericValue"})
            dates = []
            for r in raw.get("data") or []:
                d = r.get("fiscalDate")
                if d and d not in dates and self._num(r.get("numericValue")):
                    dates.append(d)
            return dates[:count]

        return self._slow_cached(("fin_dates", code, report_type, count, types), fetch)

    def financial_rows(self, code, report_type, model_types, dates, items=None):
        """Số liệu BCTC (đồng): [{model, item, date, value}]. items: chỉ lấy các itemCode này (nhẹ hơn khi cần lịch sử dài)."""
        if not dates or not model_types:
            return []
        q = (f"code:{code}~reportType:{report_type}~modelType:{','.join(str(m) for m in sorted(model_types))}"
             f"~fiscalDate:{','.join(sorted(dates))}")
        if items:
            q += "~itemCode:" + ",".join(str(i) for i in sorted(items))

        def fetch():
            rows = self._all_pages(FIN_STATEMENTS_URL, {"q": q, "size": 5000, "fields": "itemCode,numericValue,modelType,fiscalDate"})
            return [
                {"model": int(r["modelType"]), "item": int(r["itemCode"]), "date": r["fiscalDate"], "value": self._num(r.get("numericValue"))}
                for r in rows if r.get("fiscalDate") and r.get("itemCode") is not None and r.get("modelType") is not None
            ]

        return self._slow_cached(("fin_rows", q), fetch)

    def ratio_history(self, code, ratio_codes, since):
        """Lịch sử theo ngày của các chỉ số VNDirect (P/E, P/B...): {ratioCode: [(ngày ISO, giá trị)] cũ -> mới}."""
        codes = tuple(ratio_codes)

        def fetch():
            rows = self._all_pages(RATIOS_URL, {"q": f"code:{code}~ratioCode:{','.join(codes)}~reportDate:gte:{since}",
                                               "sort": "reportDate:asc", "size": 5000, "fields": "ratioCode,reportDate,value"})
            out = {c: [] for c in codes}
            for r in rows:
                v = self._num(r.get("value"))
                if r.get("ratioCode") in out and r.get("reportDate") and v is not None:
                    out[r["ratioCode"]].append((r["reportDate"], v))
            return {c: sorted(v) for c, v in out.items()}

        return self._slow_cached(("ratio_hist", code, codes, since), fetch)

    def company_profile(self, code):
        """Hồ sơ doanh nghiệp (bản ghi gốc VNDirect: vnName, foundDate, employees, vnSummary, website...) và thông tin niêm yết
        (listedDate, companyName, faceValue). {} nếu nguồn không có."""

        def fetch():
            prof = (self._get_json(PROFILES_URL, {"q": f"code:{code}"}).get("data") or [{}])[0]
            stock = (self._get_json(STOCKS_URL, {"q": f"code:{code}"}).get("data") or [{}])[0]
            return {**stock, **prof}

        return self._slow_cached(("profile", code), fetch)

    def shareholders(self, code):
        """Cổ đông, người nội bộ và người liên quan: [{name, kind (COMPANY/PERSON), role, shares, pct (%), date}], % giảm dần.

        Nguồn giữ cả các lần cập nhật cũ (PNJ đo 27/12/2026: 113 dòng cho ~70 người, không sắp thì mỗi lần gọi trả 60 dòng khác
        nhau): đọc hết các trang rồi mỗi người (tên + vai trò) giữ lần cập nhật mới nhất."""

        def fetch():
            latest = {}
            for r in self._all_pages(SHAREHOLDERS_URL, {"q": f"code:{code}", "sort": "effectiveDate:desc", "size": 200}):
                pct = self._num(r.get("ownershipPct"))
                name = (r.get("shareholderName") or "").strip()
                if not name or pct is None:
                    continue
                row = {"name": name, "kind": r.get("shareholderType") or "", "role": r.get("roleType") or "",
                       "shares": self._num(r.get("numberOfShares")), "pct": pct, "date": r.get("effectiveDate")}
                key = (name.lower(), row["role"])
                if key not in latest or str(row["date"] or "") > str(latest[key]["date"] or ""):
                    latest[key] = row
            return sorted(latest.values(), key=lambda r: -r["pct"])

        return self._slow_cached(("holders", code), fetch)

    def index_members(self, index_code):
        """Mã trong rổ chỉ số (VNDirect chỉ có VN30, đo 27/12/2026: VNMID, VNSML, VN100 trả rỗng): [mã trần]."""

        def fetch():
            raw = self._get_json(STOCKS_URL, {"q": f"indexCode:{index_code}~status:LISTED", "fields": "code", "size": 200})
            return sorted({r["code"] for r in raw.get("data") or [] if r.get("code")})

        return self._slow_cached(("members", index_code), fetch)

    # ---------- Public API ----------
    def candles(self, symbol, resolution="D", start=None, end=None, *, is_index=False, adjusted=True):
        """Nến tăng dần theo thời gian (time = unix giây, UTC).

        symbol: mã không có tiền tố sàn, ví dụ "VIC".
        start/end: unix giây; bỏ trống = khoảng mặc định theo khung thời gian.
        adjusted: chọn giá điều chỉnh (mặc định) hay giá gốc. Chỉ có hiệu lực với khung Ngày
            của cổ phiếu/ETF; các trường hợp khác luôn trả giá như nguồn cung cấp.

        Trả về {"candles": [...], "adjusted": bool, "adjustable": bool} — hai cờ cho biết loại
        giá THỰC SỰ được trả và người dùng có chuyển đổi được hay không.
        """
        if resolution not in DEFAULT_LOOKBACK_DAYS:
            raise ValueError(f"Khung thời gian không hỗ trợ: {resolution} (hỗ trợ: {', '.join(RESOLUTIONS)})")

        key = (symbol, resolution, start, end, is_index, adjusted)
        cached = self._cache.get(key)
        if cached is not None:
            return cached

        to_ts = end if end is not None else int(time.time())
        from_ts = start if start is not None else to_ts - DEFAULT_LOOKBACK_DAYS[resolution] * 86400
        if from_ts >= to_ts:
            raise ValueError("from phải nhỏ hơn to")

        result = None
        if resolution == "D" and not is_index:
            result = self._daily_from_finfo(symbol, from_ts, to_ts, adjusted)
        if result is None:
            scale = INDEX_PRICE_SCALE if is_index else STOCK_PRICE_SCALE
            result = {
                "candles": self._parse(self._fetch(symbol, resolution, from_ts, to_ts), scale),
                "adjusted": not is_index,  # chỉ số không có cổ tức/chia tách để điều chỉnh
                "adjustable": False,
            }

        self._cache.set(key, result)
        return result
