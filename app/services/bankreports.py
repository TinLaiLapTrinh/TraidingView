"""Nơi duy nhất gọi Vietnam Bank Reports (vietnam-bank-dashboard.nguyen-thaison87.chatgpt.site): số báo cáo tài chính
quý của 27 ngân hàng niêm yết, để trang Lãi suất tính lợi suất tài sản sinh lời (gần với lãi cho vay bình quân), chi phí
vốn (gần với lãi huy động bình quân) và NIM từng ngân hàng (công thức ở rates.bank_yields).

Vì sao: ngân hàng không công bố lãi cho vay bình quân dạng có cấu trúc (chỉ Vietcombank, bảng 700 của Dữ Liệu Kinh Tế),
người dùng chọn thử trang tổng hợp này ngày 26/12/2026. Trang tĩnh, KHÔNG có API: toàn bộ số nằm trong biến
window.RAW của index.html (~2,8 MB, đo 26/12/2026):
  banks   [{"id": "VCB", "grp": "1. Nhóm NHTM Nhà nước", "active": true}, ...]
  periods [{"id": "2026_Q3", "q": "3" | "FY", "y": "2026", ...}, ...] (năm 2014–2021, quý từ 2022)
  items   [{"no": 2, "name": "Thu nhập lãi và các khoản thu nhập tương tự"}, ...]
  d       {"<số mục>": {"<thứ tự ngân hàng>": [[giá trị, số dư bình quân, kỳ trước] | null theo thứ tự periods]}}
Đơn vị tỷ đồng; mục kết quả kinh doanh là số của quý (không lũy kế), mục cân đối có số dư bình quân ở ô thứ hai.
Số theo quý, không realtime: chỉ đọc khi có người xem, giữ CACHE_TTL giây.
"""

import json

import requests

from .cache import TTLCache

URL = "https://vietnam-bank-dashboard.nguyen-thaison87.chatgpt.site/"
NAME = "Vietnam Bank Reports"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
# Số báo cáo tài chính chỉ đổi khi tác giả nạp quý mới (vài lần mỗi quý); trang nặng ~2,8 MB nên giữ 6 giờ.
CACHE_TTL = 6 * 3600
MARKER = "window.RAW"


class BankReportsError(Exception):
    """Không đọc được Vietnam Bank Reports (mạng, trang đổi cấu trúc)."""


class BankReportsClient:
    def __init__(self, timeout=30.0, cache_ttl=CACHE_TTL):
        self.timeout = timeout
        self._cache = TTLCache(cache_ttl, max_entries=2)
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "vi-VN,vi;q=0.9"})

    def raw(self):
        """window.RAW của trang (dict banks, periods, items, d; xem docstring đầu file)."""
        cached = self._cache.get("raw")
        if cached is not None:
            return cached
        try:
            resp = self._session.get(URL, timeout=self.timeout)
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise BankReportsError(f"Không đọc được {NAME}: {exc}") from exc
        out = parse_raw(resp.text)
        if out is None:
            raise BankReportsError(f"Trang {NAME} không còn biến window.RAW dạng cũ (có thể đã đổi cấu trúc)")
        self._cache.set("raw", out)
        return out


def parse_raw(page):
    """Đọc object JSON gán cho window.RAW; thiếu, hỏng hoặc thiếu khóa cần dùng thì None (hàm thuần, test không cần mạng)."""
    i = page.find(MARKER)
    start = page.find("{", i) if i >= 0 else -1
    if start < 0:
        return None
    try:
        raw, _ = json.JSONDecoder().raw_decode(page[start:])
    except ValueError:
        return None
    if not isinstance(raw, dict) or not all(isinstance(raw.get(k), t) for k, t in
                                            (("banks", list), ("periods", list), ("d", dict))):
        return None
    return raw
