"""Nơi duy nhất gọi Stockbiz (stockbiz.vn): lãi suất tiết kiệm các ngân hàng cho trang Lãi suất.

Vì sao chọn trang này: ghi "áp dụng từ ngày" cho TỪNG ngân hàng, có cả gửi trực tuyến và tại quầy (khoảng 30 ngân hàng
mỗi kênh). Đối chiếu ngày 26/12/2026: Vietcombank 12 tháng 5,40% "áp dụng từ 20/10/2026", trùng simplize.vn và bảng
Vietcombank của Dữ Liệu Kinh Tế; 24hmoney.vn ghi "cập nhật 13:00 26/12/2026" nhưng vẫn để 5,9% (mức tháng 7) nên không dùng.
Stockbiz ghi số do FireAnt cung cấp; robots.txt cho phép đọc (Content-Signal: use=reference), trừ /api/.

Chỉ đọc trang công khai khi có người xem, giữ CACHE_TTL giây. Bảng nằm trong payload React Server Components:
khối {"data-seg": "online" | "counter"} chứa các dòng ["$","tr","<mã NH>",...]: ô tên (liên kết) kèm "Áp dụng từ dd/mm/yyyy",
rồi các ô ["$","td","<kỳ hạn tháng>",{"children":"4,60"}] ("—" là không có). Payload là các dòng "<id>:<json>"; dòng và ô
có thể nằm ở dòng khác, chỗ dùng chỉ ghi tham chiếu "$L<id>" (đo 26/12/2026: phần lớn dòng ngân hàng là tham chiếu).
"""

import json
import re
import time
from datetime import datetime, timezone

import requests

from .cache import TTLCache

URL = "https://stockbiz.vn/lai-suat"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
CHANNELS = ("online", "counter")  # trực tuyến, tại quầy
# Ngân hàng đổi biểu lãi suất vài lần mỗi tháng, không giờ cố định: giữ 15 phút để số đổi hiện sớm.
CACHE_TTL = 900
# Trang lỗi thì nhớ lỗi chừng này giây rồi mới thử lại: ngày 26/12/2026 Stockbiz trả 502 nhiều giờ liền, mỗi lần tải
# trang không cần chờ thêm một lượt gọi hỏng (route lùi về CafeF và ghi rõ).
ERROR_TTL = 300


class StockbizError(Exception):
    """Không đọc được Stockbiz (mạng, trang đổi cấu trúc)."""


class StockbizClient:
    def __init__(self, timeout=15.0, cache_ttl=CACHE_TTL, error_ttl=ERROR_TTL):
        self.timeout = timeout
        self._cache = TTLCache(cache_ttl, max_entries=2)
        self._error_ttl = error_ttl
        self._failed = None  # (lời báo, time.monotonic() lúc lỗi)
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "vi-VN,vi;q=0.9"})

    def deposits(self):
        """Lãi suất tiết kiệm: {"updated": unix giây 00:00 UTC hoặc None, "tenors": [1, 3, ...] (tháng),
        "online": [dòng], "counter": [dòng]}; dòng = {"code", "name", "applied" (unix giây 00:00 UTC hoặc None),
        "rates": {"1": 4.6, ...} (%/năm, kỳ hạn không có thì không có khóa)}."""
        cached = self._cache.get("deposits")
        if cached is not None:
            return cached
        if self._failed and time.monotonic() - self._failed[1] < self._error_ttl:
            raise StockbizError(self._failed[0])
        try:
            out = self._fetch()
        except StockbizError as exc:
            self._failed = (str(exc), time.monotonic())
            raise
        self._failed = None
        self._cache.set("deposits", out)
        return out

    def _fetch(self):
        try:
            resp = self._session.get(URL, timeout=self.timeout)
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise StockbizError(f"Không đọc được Stockbiz: {exc}") from exc
        out = parse_deposits(resp.text)
        if not out["online"] and not out["counter"]:
            raise StockbizError("Trang lãi suất Stockbiz không còn bảng dạng cũ (có thể đã đổi cấu trúc)")
        return out


# ---------- Đọc trang (hàm thuần, test không cần mạng) ----------
_PUSH = re.compile(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', re.S)
_LINE = re.compile(r"^([0-9a-f]+):(.*)$", re.S)
_REF = re.compile(r"^\$L([0-9a-f]+)$")
_DATE = re.compile(r"(\d{2})/(\d{2})/(\d{4})")
MAX_DEPTH = 60  # tham chiếu lồng nhau: chặn vòng lặp nếu payload hỏng


def _payload(html):
    parts = []
    for chunk in _PUSH.findall(html):
        try:
            parts.append(json.loads('"' + chunk + '"'))
        except ValueError:
            continue
    return "".join(parts)


def _day(text):
    """'20/10/2026' -> unix giây 00:00 UTC của ngày; không đọc được thì None."""
    m = _DATE.search(text or "")
    if not m:
        return None
    try:
        return int(datetime(int(m[3]), int(m[2]), int(m[1]), tzinfo=timezone.utc).timestamp())
    except ValueError:
        return None


def _num(text):
    """'4,60' -> 4.6; '—', '' -> None."""
    try:
        return float(str(text).replace(",", "."))
    except ValueError:
        return None


def _strings(node):
    """Mọi chuỗi "children" trong một cây RSC (theo thứ tự). Phần tử RSC là ["$", loại, khóa, thuộc tính]: chỉ đọc
    children của thuộc tính (bỏ "$", tên thẻ, khóa)."""
    if isinstance(node, str):
        return [node]
    out = []
    if isinstance(node, list):
        if len(node) >= 4 and node[0] == "$" and isinstance(node[1], str):
            return _strings(node[3]) if isinstance(node[3], dict) else []
        for x in node:
            out += _strings(x)
    elif isinstance(node, dict):
        out += _strings(node.get("children"))
    return out


def _cells(node, out):
    """Ô số: ["$","td","<kỳ hạn>",{"children": "4,60"}] -> out["<kỳ hạn>"] = 4.6."""
    if isinstance(node, list):
        if len(node) >= 4 and node[0] == "$" and node[1] == "td" and isinstance(node[3], dict):
            value = _num(" ".join(_strings(node[3])))
            if value is not None and str(node[2]).isdigit():
                out[str(node[2])] = value
            return
        for x in node:
            _cells(x, out)


def _refs(raw):
    """Các dòng "<id>:<json>" của payload -> {id: giá trị}. Dòng không phải JSON (module, văn bản) bỏ qua."""
    refs = {}
    for line in raw.split("\n"):
        m = _LINE.match(line)
        if not m or m.group(2)[:1] not in '[{"n':
            continue
        try:
            refs[m.group(1)] = json.loads(m.group(2))
        except ValueError:
            continue
    return refs


def _resolve(node, refs, depth=0):
    """Thay mọi "$L<id>" bằng giá trị của dòng đó (đệ quy)."""
    if depth > MAX_DEPTH:
        return None
    if isinstance(node, str):
        m = _REF.match(node)
        return _resolve(refs[m.group(1)], refs, depth + 1) if m and m.group(1) in refs else node
    if isinstance(node, list):
        return [_resolve(x, refs, depth + 1) for x in node]
    if isinstance(node, dict):
        return {k: _resolve(v, refs, depth + 1) for k, v in node.items()}
    return node


def _find(node, test, out):
    """Mọi nút (list hoặc dict) thỏa test, duyệt sâu."""
    if test(node):
        out.append(node)
        return out
    if isinstance(node, list):
        for x in node:
            _find(x, test, out)
    elif isinstance(node, dict):
        for v in node.values():
            _find(v, test, out)
    return out


def _is_row(node):
    return isinstance(node, list) and len(node) >= 4 and node[0] == "$" and node[1] == "tr" \
        and isinstance(node[2], str) and isinstance(node[3], dict)


def _row(node):
    head, rates = None, {}
    for part in node[3].get("children") or []:
        if isinstance(part, list) and len(part) >= 4 and part[0] == "$" and part[1] == "th":
            head = _strings(part[3]) if isinstance(part[3], dict) else []
        else:
            _cells(part, rates)
    if not head or not rates:
        return None
    applied = next((s for s in head if "Áp dụng" in s), "")
    name = next((s for s in head if s.strip() and "Áp dụng" not in s), node[2])
    return {"code": node[2], "name": name.strip(), "applied": _day(applied), "rates": rates}


def parse_deposits(html):
    raw = _payload(html)
    out = {"updated": None, "tenors": [], "online": [], "counter": []}
    m = re.search(r'"Cập nhật"," ","(\d{2}/\d{2}/\d{4})"', raw)
    out["updated"] = _day(m.group(1)) if m else None
    refs = _refs(raw)
    for line in refs.values():
        if '"data-seg"' not in json.dumps(line, ensure_ascii=False):
            continue
        for seg in _find(_resolve(line, refs), lambda n: isinstance(n, dict) and n.get("data-seg") in CHANNELS, []):
            ch = seg["data-seg"]
            if not out[ch]:
                out[ch] = [r for r in map(_row, _find(seg, _is_row, [])) if r]
    out["tenors"] = sorted({int(k) for ch in CHANNELS for r in out[ch] for k in r["rates"]})
    return out
