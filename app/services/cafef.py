"""Nơi duy nhất gọi CafeF (cafef.vn): lãi suất tiết kiệm TẠI QUẦY các ngân hàng, nguồn dự phòng của trang Lãi suất khi
Stockbiz lỗi.

Vì sao chọn trang này: ngày 26/12/2026 Stockbiz trả 502 (lỗi phía họ, cả trang chủ). Số của CafeF trùng từng ô với cột
"Tại quầy" của Stockbiz lấy trước đó cùng ngày (BVBank 4,75/4,75/5,95/5,95/6,05; Bắc Á 6,55 kỳ 6 tháng; OCB, VPBank).
Trang ghi rõ "lãi suất gửi tiết kiệm tại quầy, trả lãi cuối kỳ ... không bao gồm các chương trình ưu đãi, gửi online" nên
chỉ có kênh tại quầy, không có ngày áp dụng từng ngân hàng, chỉ có "Cập nhật ngày: Thứ Bảy, 26 Tháng 12, 2026" của cả bảng.
Đã xem và không dùng: webgia.com (số bị mã hóa chống chép), simplize.vn (21 ngân hàng, lẫn lãi suất ưu đãi đặc biệt như
PVcomBank 9%). robots.txt của CafeF cho phép mọi đường dẫn.

Đọc gì: trang dựng sẵn ở server (Angular SSR) nhúng nguyên kết quả API apiweb.cafef.vn/cafefdata/api/v1/interest-rate
trong <script id="ng-state">: {"<khóa băm>": {"b": {"success": true, "data": [{"name", "symbol", "interestRates":
[{"time": "1T", "deposit": 1, "value": 2.1 | null}]}]}, "u": "<url API>"}}. Đọc khối này thay vì gọi thẳng API (API đòi
khóa x-api-key của trang web, không phải khóa cấp cho mình). Chỉ đọc khi có người xem, giữ CACHE_TTL giây.
"""

import html
import json
import re
from datetime import datetime, timezone

import requests

from .cache import TTLCache

URL = "https://cafef.vn/du-lieu/lai-suat-ngan-hang.chn"
NAME = "CafeF"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
# Ngân hàng đổi biểu lãi suất vài lần mỗi tháng, không giờ cố định: giữ 15 phút như Stockbiz để số đổi hiện sớm.
CACHE_TTL = 900
# Mã ngân hàng của CafeF đổi sang mã Stockbiz khi khác (BIG4 trong rates.py dùng mã Stockbiz): VCB, BID, CTG trùng sẵn.
CODES = {"AGB": "AGRIBANK"}


class CafefError(Exception):
    """Không đọc được CafeF (mạng, trang đổi cấu trúc)."""


class CafefClient:
    def __init__(self, timeout=15.0, cache_ttl=CACHE_TTL):
        self.timeout = timeout
        self._cache = TTLCache(cache_ttl, max_entries=2)
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "vi-VN,vi;q=0.9"})

    def deposits(self):
        """Cùng dạng với StockbizClient.deposits: {"updated", "tenors", "online": [] (CafeF không có), "counter": [dòng]};
        dòng = {"code", "name", "applied": None, "rates": {"1": 2.1, ...}}."""
        cached = self._cache.get("deposits")
        if cached is not None:
            return cached
        try:
            resp = self._session.get(URL, timeout=self.timeout)
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise CafefError(f"Không đọc được CafeF: {exc}") from exc
        out = parse_deposits(resp.text)
        if not out["counter"]:
            raise CafefError("Trang lãi suất CafeF không còn bảng dạng cũ (có thể đã đổi cấu trúc)")
        self._cache.set("deposits", out)
        return out


# ---------- Đọc trang (hàm thuần, test không cần mạng) ----------
_STATE = re.compile(r'<script id="ng-state" type="application/json">(.*?)</script>', re.S)
_UPDATED = re.compile(r"Cập nhật ngày:[^,<]*,\s*(\d{1,2})\s+Tháng\s+(\d{1,2}),\s*(\d{4})")


def _code(symbol):
    return CODES.get(symbol, symbol)


def _rates_block(state):
    """Khối kết quả API lãi suất trong ng-state: danh sách ngân hàng có "interestRates"; không có thì None."""
    for entry in state.values():
        data = entry.get("b", {}).get("data") if isinstance(entry, dict) and isinstance(entry.get("b"), dict) else None
        if isinstance(data, list) and data and isinstance(data[0], dict) and "interestRates" in data[0]:
            return data
    return None


def parse_deposits(page):
    out = {"updated": None, "tenors": [], "online": [], "counter": []}
    m = _UPDATED.search(page)
    if m:
        try:
            out["updated"] = int(datetime(int(m[3]), int(m[2]), int(m[1]), tzinfo=timezone.utc).timestamp())
        except ValueError:
            pass
    m = _STATE.search(page)
    try:
        banks = _rates_block(json.loads(html.unescape(m.group(1)))) if m else None
    except ValueError:
        banks = None
    for bank in banks or []:
        # "0T" (không kỳ hạn) bỏ qua vì Stockbiz không có: hai nguồn giữ cùng các cột.
        rates = {str(r["deposit"]): float(r["value"]) for r in bank.get("interestRates") or []
                 if isinstance(r, dict) and isinstance(r.get("deposit"), int) and r["deposit"] > 0
                 and isinstance(r.get("value"), (int, float))}
        if rates and bank.get("name"):
            out["counter"].append({"code": _code(bank.get("symbol") or bank["name"]), "name": bank["name"].strip(),
                                   "applied": None, "rates": rates})
    out["tenors"] = sorted({int(k) for r in out["counter"] for k in r["rates"]})
    return out
