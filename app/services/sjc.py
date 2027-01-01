"""Nơi duy nhất gọi SJC (sjc.com.vn): giá vàng miếng SJC đang niêm yết, cho trang Hàng hóa (ô Vàng SJC, so với vàng thế giới).

Vì sao gọi thẳng SJC mà không lấy qua Simplize: Simplize chỉ giữ một số mỗi ngày (31/12/2026: 132.500.000 đ/lượng bán ra),
trong khi SJC đổi giá nhiều lần trong ngày (cùng ngày trang SJC niêm yết 133.100.000 lúc 10:04). Giá niêm yết là giá mua
bán được ngay, nên coi là số hiện hành.

API trang web sjc.com.vn tự gọi (không chính thức, không cần khóa; đối chiếu 01/01/2027):

    POST https://sjc.com.vn/GoldPrice/Services/PriceService.ashx
         method=GetCurrentGoldPricesByBranch&BranchId=1          (1 = chi nhánh Hồ Chí Minh)
    -> {"success": true, "latestDate": "10:04 31/12/2026",
        "data": [{"TypeName": "Vàng SJC 1L, 10L, 1KG", "BranchName": "Hồ Chí Minh",
                  "BuyValue": 129100000.0, "SellValue": 133100000.0, ...}, ...]}

BuyValue, SellValue đã là đồng/lượng. latestDate là giờ Việt Nam của lần đổi giá gần nhất.
"""

import math
from datetime import datetime, timedelta, timezone

import requests

from .cache import TTLCache

URL = "https://sjc.com.vn/GoldPrice/Services/PriceService.ashx"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
BRANCH_HCM = 1
BAR = "Vàng SJC 1L"  # dòng vàng miếng 1 lượng, 10 lượng, 1 kg: giá được báo chí và NHNN dùng làm chuẩn
# Trang Hàng hóa làm mới 5 giây một lần; SJC đổi giá vài lần mỗi ngày nên giữ 1 phút là đủ mới mà không gọi dồn.
CACHE_TTL = 60
VN_TZ = timezone(timedelta(hours=7))


class SjcError(Exception):
    """Không đọc được giá SJC (mạng, API đổi cấu trúc)."""


class SjcClient:
    def __init__(self, timeout=10.0, cache_ttl=CACHE_TTL):
        self.timeout = timeout
        self._cache = TTLCache(cache_ttl, max_entries=2)
        self._session = requests.Session()
        self._session.headers.update(
            {"User-Agent": USER_AGENT, "Referer": "https://sjc.com.vn/", "X-Requested-With": "XMLHttpRequest"}
        )

    def gold_bar(self):
        """Giá vàng miếng SJC ở Hồ Chí Minh: {"buy", "sell"} (đồng/lượng), "time" (unix mili giây, giờ SJC đổi giá gần nhất)."""
        cached = self._cache.get("bar")
        if cached is not None:
            return cached
        try:
            resp = self._session.post(
                URL, data={"method": "GetCurrentGoldPricesByBranch", "BranchId": BRANCH_HCM}, timeout=self.timeout
            )
            resp.raise_for_status()
            body = resp.json()
        except requests.RequestException as exc:
            raise SjcError(f"Không gọi được SJC: {exc}") from exc
        except ValueError as exc:
            raise SjcError("SJC trả về dữ liệu không hợp lệ") from exc
        out = parse_prices(body)
        if out is None:
            raise SjcError("Trang SJC không còn dòng vàng miếng dạng cũ (có thể đã đổi cấu trúc)")
        self._cache.set("bar", out)
        return out


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v > 0 else None


def parse_time(text):
    """'10:04 31/12/2026' (giờ Việt Nam) -> unix mili giây; sai dạng -> None."""
    try:
        when = datetime.strptime(str(text).strip(), "%H:%M %d/%m/%Y").replace(tzinfo=VN_TZ)
    except ValueError:
        return None
    return int(when.timestamp() * 1000)


def parse_prices(body):
    """Phản hồi PriceService -> {"buy", "sell", "time"} của dòng vàng miếng; không có dòng hợp lệ -> None. Hàm thuần."""
    if not isinstance(body, dict) or not body.get("success"):
        return None
    for row in body.get("data") or []:
        if not isinstance(row, dict) or not str(row.get("TypeName", "")).startswith(BAR):
            continue
        buy, sell = _num(row.get("BuyValue")), _num(row.get("SellValue"))
        if sell is not None:
            return {"buy": buy, "sell": sell, "time": parse_time(body.get("latestDate"))}
    return None
