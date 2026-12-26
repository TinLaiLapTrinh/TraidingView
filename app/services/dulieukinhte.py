"""Nơi duy nhất gọi Dữ Liệu Kinh Tế (dulieukinhte.com): số liệu NHNN, HNX cho trang Lãi suất.

Vì sao dùng trang này: sbv.gov.vn (nguồn gốc) chặn đọc tự động bằng thử thách JavaScript (F5, thử ngày 26/12/2026), TradingView
chỉ có lãi suất tái cấp vốn và liên ngân hàng 3 tháng của Trading Economics (số cuối 10/11/2026). Dữ Liệu Kinh Tế ghi nguồn
NHNN/HNX và cập nhật mỗi ngày: liên ngân hàng (7 kỳ hạn), lãi suất điều hành, OMO (lãi suất, khối lượng, bơm/hút ròng),
đường cong và trúng thầu TPCP (HNX), lãi suất cho vay bình quân (Vietcombank tự công bố hằng tháng).

Điều khoản (đọc ngày 26/12/2026): phần tổng hợp phát hành theo CC BY 4.0, được dùng lại kể cả thương mại nếu ghi nguồn
"Dữ Liệu Kinh Tế" kèm liên kết trang gốc; cấm thu thập tự động với tần suất ảnh hưởng tới website hoặc vượt giới hạn truy
cập. Vì vậy: chỉ đọc trang công khai khi có người xem, giữ kết quả CACHE_TTL giây, không gọi API riêng của họ; giao diện
ghi nguồn kèm liên kết (``SOURCE_URL``).

Trang công khai chỉ có khoảng 31 kỳ gần nhất (gói miễn phí). Mọi điểm đã đọc được ghi thêm vào một file trong instance/
(``archive_path``) nên lịch sử trên đồ thị dài dần theo ngày.

Dữ liệu nằm trong payload React Server Components của trang (``self.__next_f.push``): mỗi chuỗi là
{"id", "name", "unit", "level", "parrentId", "data": [[mili giây, giá trị hoặc null], ...]}. Mili giây là 00:00 giờ Việt Nam
của ngày (đối chiếu 26/12/2026: OMO kỳ hạn 7 ngày "kỳ 24-12-2026: 6.099,05 Tỷ" ở thẻ mô tả trùng điểm 1798045200000 = 00:00 giờ VN ngày 24/12).
"""

import json
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor

import requests

from .cache import TTLCache

BASE_URL = "https://dulieukinhte.com/du-lieu/"
SOURCE_URL = "https://dulieukinhte.com"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

# Bảng dùng cho trang Lãi suất: khóa -> đường dẫn trang (đuôi số là mã bảng của họ, đổi tên vẫn giữ số).
TABLES = {
    "dieu-hanh": "lai-suat-dieu-hanh-lien-ngan-hang-391",  # liên ngân hàng + lãi suất điều hành, NHNN, mỗi ngày
    "omo": "sbv-bomhut-tien-334",  # OMO: khối lượng, lãi suất trúng thầu, đáo hạn, lưu hành, bơm/hút ròng, NHNN, mỗi phiên
    "tpcp": "duong-cong-loi-suat-trai-phieu-chinh-phu-417",  # đường cong và trúng thầu TPCP, HNX, mỗi phiên
    "cho-vay": "lai-suat-cho-vay-binh-quan-ngan-hang-700",  # cho vay bình quân, ngân hàng tự công bố, mỗi tháng
}

# Số liệu đổi tối đa vài lần mỗi ngày, giờ không cố định (đo 26/12/2026: liên ngân hàng cập nhật 18:39, OMO 16:13, HNX
# 21:54 hôm trước), không có nguồn realtime: giữ 5 phút để số mới hiện sớm (người dùng muốn gần realtime nhất có thể,
# 26/12/2026); mỗi bảng đọc tối đa 12 lần/giờ và chỉ khi có người xem.
CACHE_TTL = 300
DAY = 86400
VN_OFFSET = 7 * 3600  # giờ Việt Nam = UTC+7


class DlktError(Exception):
    """Không đọc được Dữ Liệu Kinh Tế (mạng, trang đổi cấu trúc)."""


class DlktClient:
    def __init__(self, timeout=15.0, cache_ttl=CACHE_TTL, archive_path=None):
        self.timeout = timeout
        self._cache = TTLCache(cache_ttl, max_entries=len(TABLES) + 2)
        self._archive_path = archive_path
        self._archive_lock = threading.Lock()
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "vi-VN,vi;q=0.9"})

    def table(self, key):
        """Các chuỗi của một bảng TABLES: {id: {"id", "name", "unit", "level", "parent", "points": [{time, value}]}}.

        time = 00:00 UTC của ngày (quy ước nến ngày của app), tăng dần, bỏ điểm null; đã ghép lịch sử đã lưu (archive).
        """
        if key not in TABLES:
            raise ValueError(f"Không có bảng {key!r}")
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        url = BASE_URL + TABLES[key]
        try:
            resp = self._session.get(url, timeout=self.timeout)
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise DlktError(f"Không đọc được Dữ Liệu Kinh Tế: {exc}") from exc
        series = parse_series(resp.text)
        if not series:
            raise DlktError(f"Trang Dữ Liệu Kinh Tế {TABLES[key]} không còn dữ liệu dạng cũ (có thể đã đổi cấu trúc)")
        series = self._archive(series)
        self._cache.set(key, series)
        return series

    def tables(self, keys):
        """Nhiều bảng cùng lúc (đọc song song: lần đầu mở trang không phải chờ lần lượt từng trang).

        Trả ({khóa: chuỗi}, [lời báo lỗi]): bảng lỗi không có trong dict, lỗi ghi rõ bảng nào để giao diện báo.
        """
        keys = list(dict.fromkeys(keys))
        out, errors = {}, []
        with ThreadPoolExecutor(max_workers=min(4, len(keys) or 1)) as pool:
            futures = {key: pool.submit(self.table, key) for key in keys}
        for key, fut in futures.items():
            try:
                out[key] = fut.result()
            except DlktError as exc:
                errors.append(f"{exc} (bảng {TABLES[key]})")
        return out, errors

    def _archive(self, series):
        """Ghép điểm đã lưu với điểm vừa đọc (điểm vừa đọc thắng nếu trùng ngày) rồi ghi lại file."""
        if not self._archive_path:
            return series
        with self._archive_lock:
            try:
                with open(self._archive_path, encoding="utf-8") as fh:
                    saved = json.load(fh)
            except (OSError, ValueError):
                saved = {}
            for sid, s in series.items():
                old = saved.get(str(sid)) or {}
                merged = {int(t): v for t, v in old.items()}
                merged.update({p["time"]: p["value"] for p in s["points"]})
                saved[str(sid)] = {str(t): merged[t] for t in sorted(merged)}
                s["points"] = [{"time": t, "value": merged[t]} for t in sorted(merged)]
            tmp = self._archive_path + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(saved, fh, ensure_ascii=False, separators=(",", ":"))
                os.replace(tmp, self._archive_path)
            except OSError:
                pass  # không ghi được thì lần này chỉ thiếu phần lưu, số vẫn đúng
        return series


# ---------- Đọc trang (hàm thuần, test không cần mạng) ----------
_PUSH = re.compile(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', re.S)
_OBJ = re.compile(r'\{"id":')


def _payload(html):
    """Nối các mảnh payload RSC (chuỗi JSON đã escape) thành một chuỗi."""
    parts = []
    for chunk in _PUSH.findall(html):
        try:
            parts.append(json.loads('"' + chunk + '"'))
        except ValueError:
            continue
    return "".join(parts)


def vn_day(ms):
    """Mili giây (00:00 giờ VN của ngày) -> unix giây 00:00 UTC của cùng ngày."""
    return int((ms / 1000 + VN_OFFSET) // DAY * DAY)


def parse_series(html):
    """HTML trang bảng -> {id: chuỗi}. Chuỗi cha (nhóm, không có số) vẫn có, points rỗng."""
    raw = _payload(html)
    decoder = json.JSONDecoder()
    out = {}
    for m in _OBJ.finditer(raw):
        try:
            obj, _ = decoder.raw_decode(raw, m.start())
        except ValueError:
            continue
        if not isinstance(obj, dict) or not isinstance(obj.get("data"), list) or "name" not in obj:
            continue
        sid = obj.get("id")
        if not isinstance(sid, int) or sid in out:
            continue
        points = {}
        for item in obj["data"]:
            if (isinstance(item, list) and len(item) >= 2 and isinstance(item[0], (int, float))
                    and isinstance(item[1], (int, float)) and not isinstance(item[1], bool)):
                points[vn_day(item[0])] = item[1]
        out[sid] = {
            "id": sid,
            "name": str(obj.get("name") or "").strip(),
            "unit": obj.get("unit"),
            "level": obj.get("level"),
            "parent": obj.get("parrentId"),
            "points": [{"time": t, "value": points[t]} for t in sorted(points)],
        }
    return out
