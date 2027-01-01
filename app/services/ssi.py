"""Bảng giá SSI iBoard (REST): cả sàn hoặc cả rổ trong một lần gọi, đủ 3 bước giá mỗi bên, khối ngoại, room. Dùng cho trang Bảng giá.

Toàn bộ phần gọi SSI nằm trong file này. Đây là API nội bộ của iboard.ssi.com.vn, KHÔNG công bố: có thể đổi hoặc chặn bất cứ lúc
nào. Người dùng cho phép dùng SSI và VPS ngày 01/01/2027. Bị từ chối (HTTP 403, 429) thì nghỉ BLOCKED_WAIT giây, không gọi dồn.

Đường dẫn đã gọi thử ngày 01/01/2027 (số của phiên 31/12/2026), đều GET, trả {"code", "message", "data": [...]}:
    /stock/exchange/hose                     715 mã (712 cổ phiếu, 3 chứng chỉ quỹ đóng), 1,2 MB, 0,4 giây
    /stock/exchange/upcom                    803 mã
    /stock/exchange/hnx                      rỗng: cổ phiếu HNX đã sang HOSE từ 28/12/2026 (VNDirect cũng còn 0 mã HNX)
    /stock/type/e/hose                       22 ETF
    /stock/cw/hose                           484 chứng quyền, data là {"coveredWarrantData": [...], "underlyingData": [...]}
    /stock/exchange/hose?boardId=ODD_LOT     lô lẻ HOSE: 1.221 mã (cổ phiếu, ETF, chứng quyền)
    /stock/group/<rổ>                        VN30, VN100, VNMID, VNSML, VNDIAMOND, VNFINLEAD
Không có ở SSI (trả rỗng hoặc 404): phái sinh, trái phiếu, thỏa thuận.

Đơn vị: giá theo đồng, khối lượng theo cổ phiếu, giá trị theo đồng (không nhân gì thêm). Đối chiếu FPT, ACB phiên 31/12/2026 với
VNDirect và bảng giá công ty chứng khoán: trùng. Mã chưa khớp lệnh, bên không có lệnh chờ thì nguồn bỏ hẳn trường đó -> None.
"""

import threading
import time

import requests

API_URL = "https://iboard-query.ssi.com.vn"
HEADERS = {
    "Accept": "application/json",
    "Origin": "https://iboard.ssi.com.vn",
    "Referer": "https://iboard.ssi.com.vn/",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
}
BLOCKED_WAIT = 600  # giây: SSI trả 403/429 thì nghỉ hẳn 10 phút
KINDS = {"s": "stock", "e": "etf", "m": "fund", "w": "cw"}
AUCTIONS = ("ATO", "ATC")  # trường session: đang khớp định kỳ, bảng điện công ty chứng khoán hiện giá dự kiến khớp


class SsiError(Exception):
    """Lỗi khi gọi SSI."""


def _num(v):
    """Số từ SSI; thiếu, rỗng hoặc 0 (chưa có lệnh, chưa khớp) -> None."""
    if v is None or v == "" or isinstance(v, bool):
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    if not n:
        return None
    return int(n) if n.is_integer() else n


def _level(d, side, i):
    """(giá, khối lượng) của một bước giá; lệnh ATO/ATC không có giá số thì giá là None, khối lượng vẫn giữ."""
    return _num(d.get(f"best{i}{side}")), _num(d.get(f"best{i}{side}Vol"))


def row_fields(d):
    """Một bản ghi SSI -> dòng bảng điện (khóa như VpsFeed.board_rows), giá đồng, khối lượng cổ phiếu. None nếu thiếu mã."""
    symbol = str(d.get("stockSymbol") or "").upper()
    if not symbol:
        return None
    kind = KINDS.get(d.get("stockType"), "stock")
    day = str(d.get("tradingDate") or "")
    out = {
        "symbol": symbol, "exchange": str(d.get("exchange") or "").upper(), "kind": kind,
        "name": d.get("companyNameVi") or d.get("clientName") or "",
        "ref": _num(d.get("refPrice")), "ceiling": _num(d.get("ceiling")), "floor": _num(d.get("floor")),
        "price": _num(d.get("matchedPrice")), "last": _num(d.get("matchedVolume")),
        "high": _num(d.get("highest")), "low": _num(d.get("lowest")),
        "volume": _num(d.get("nmTotalTradedQty")), "value": _num(d.get("nmTotalTradedValue")),
        "bids": [_level(d, "Bid", i) for i in (1, 2, 3)], "asks": [_level(d, "Offer", i) for i in (1, 2, 3)],
        "foreign_buy": _num(d.get("buyForeignQtty")), "foreign_sell": _num(d.get("sellForeignQtty")),
        "room": _num(d.get("remainForeignQtty")),
        "foreign_net": (_num(d.get("buyForeignValue")) or 0) - (_num(d.get("sellForeignValue")) or 0) or None,  # đồng
        "expected": False,
        "day": f"{day[:4]}-{day[4:6]}-{day[6:8]}" if len(day) == 8 else None,
    }
    expected = _num(d.get("expectedMatchedPrice"))
    if expected and d.get("session") in AUCTIONS:
        out.update(price=expected, last=_num(d.get("expectedMatchedVolume")), expected=True)
    if kind == "cw":
        out["info"] = " · ".join(x for x in (d.get("underlyingSymbol"), f"ĐH {d['maturityDate']}" if d.get("maturityDate") else None) if x)
        strike = _num(d.get("exercisePrice"))
        detail = (f"giá thực hiện {strike:,.0f}".replace(",", ".") if strike else None,
                  f"tỷ lệ {d['exerciseRatio']}" if d.get("exerciseRatio") else None)
        out["name"] = " · ".join(x for x in (out["name"], *detail) if x)
    return out


class SsiClient:
    """Gọi bảng giá SSI. Không giữ cache: services/board.py quyết định bao lâu hỏi một lần."""

    def __init__(self, api_url=API_URL, timeout=10.0):
        self._api_url = api_url.rstrip("/")
        self._timeout = timeout
        self._http = requests.Session()
        self._http.headers.update(HEADERS)
        self._lock = threading.Lock()
        self._blocked_until = 0.0  # time.monotonic()

    def _get(self, path):
        with self._lock:
            if time.monotonic() < self._blocked_until:
                raise SsiError("SSI đang tạm chặn, thử lại sau ít phút")
        try:
            resp = self._http.get(self._api_url + path, timeout=self._timeout)
        except requests.RequestException as exc:
            raise SsiError(f"Không gọi được SSI: {type(exc).__name__}") from exc
        if resp.status_code in (403, 429):
            with self._lock:
                self._blocked_until = time.monotonic() + BLOCKED_WAIT
            raise SsiError(f"SSI từ chối (HTTP {resp.status_code})")
        if resp.status_code >= 400:
            raise SsiError(f"SSI trả lỗi HTTP {resp.status_code}")
        try:
            return resp.json()
        except ValueError as exc:
            raise SsiError("SSI trả dữ liệu không hợp lệ") from exc

    def rows(self, path):
        """Các dòng bảng điện của một đường dẫn (xem đầu file). Danh sách rỗng cũng là lỗi: mọi bảng đang dùng đều có mã."""
        raw = self._get(path)
        data = raw.get("data") if isinstance(raw, dict) else None
        if isinstance(data, dict):
            data = data.get("coveredWarrantData")
        rows = [r for r in (row_fields(d) for d in data or [] if isinstance(d, dict)) if r]
        if not rows:
            raise SsiError("SSI trả danh sách rỗng")
        return rows
