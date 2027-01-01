"""Nơi duy nhất gọi Simplize (simplize.vn): giá hàng hóa TRONG NƯỚC cho trang Hàng hóa (cá tra, tôm thẻ tại ao, heo hơi,
thép D10, xăng RON92, dầu DO, vàng SJC).

Vì sao chọn nguồn này (khảo sát 01/01/2027): các giá này không có sàn giao dịch, báo chí chỉ đăng bài từng ngày, không có
API. Trang hang-hoa của Simplize gom sẵn thành chuỗi theo ngày (ghi nguồn gốc: SJC, Petrolimex...). API công khai, không
cần khóa, là chính API trang web gọi (không chính thức, có thể đổi bất kỳ lúc nào):

    GET https://api.simplize.vn/api/historical/prices/chart?ticker=VN:CATRA&period=1y
    -> {"status": 200, "data": [[time, open, high, low, close, volume], ...]}

- time là unix giây, 00:00 UTC của ngày (đúng quy ước nến ngày của app). Giá trong nước chỉ có một số mỗi ngày nên open =
  high = low = close; đọc close.
- Nhịp cập nhật đo ngày 01/01/2027: cá tra, tôm, thép D10, xăng, dầu DO, vàng SJC mỗi ngày một điểm (điểm cuối 31/12/2026);
  heo hơi miền Bắc, heo hơi Trung Quốc mỗi tuần một điểm (điểm cuối 26/12 và 16/12). Vì vậy đây là giá "cập nhật theo ngày",
  không phải realtime.
- Đơn vị ghi trên trang không khớp số: cá tra ghi "VNĐ/kg" mà số là 34 (34.000 đ/kg, tin An Giang cùng tuần 37.000–38.000
  đ/kg); heo hơi ghi "VNĐ/kg" và số đúng là đồng (48.800). SCALE đổi tất cả sang đồng ngay tại đây.
"""

import math

import requests

from .cache import TTLCache

CHART_URL = "https://api.simplize.vn/api/historical/prices/chart"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
# Giá trong nước đổi tối đa vài lần mỗi ngày: giữ 10 phút, số mới trong ngày vẫn hiện sớm.
CACHE_TTL = 600
PERIOD = "1y"  # đủ tính cao, thấp 52 tuần; mỗi mã ~250 điểm, vài KB

# Mã Simplize -> hệ số đổi sang đồng (đối chiếu 01/01/2027 với trang sjc.com.vn và tin giá cá tra, heo hơi cùng tuần).
# Mã không có ở đây giữ nguyên đơn vị gốc (heo hơi Trung Quốc: nhân dân tệ/kg).
SCALE = {
    "VN:CATRA": 1000,  # 34 -> 34.000 đ/kg
    "VN:TOMTHE": 1000,  # 97 -> 97.000 đ/kg
    "STEEL:D10:VN": 1000,  # 15,12 -> 15.120 đ/kg
    "GAS:RON92:VN": 1000,  # 17,9 -> 17.900 đ/lít
    "GAS:DO:VN": 1000,  # 24,45 -> 24.450 đ/lít
    "GOLD:VN:SELL": 1000,  # 132.500 -> 132.500.000 đ/lượng (trang ghi "Nghìn đồng/lượng")
    "PIG:NORTH:VN": 1,  # 48.800 đ/kg, đã là đồng
}


class SimplizeError(Exception):
    """Không đọc được Simplize (mạng, API đổi cấu trúc)."""


class SimplizeClient:
    def __init__(self, timeout=10.0, cache_ttl=CACHE_TTL):
        self.timeout = timeout
        self._cache = TTLCache(cache_ttl, max_entries=50)
        self._session = requests.Session()
        self._session.headers.update(
            {"User-Agent": USER_AGENT, "Origin": "https://simplize.vn", "Referer": "https://simplize.vn/"}
        )

    def history(self, ticker):
        """Chuỗi giá theo ngày của một mã ('VN:CATRA'): [{"time": unix giây 00:00 UTC, "close": giá}] tăng dần theo ngày,
        giá theo SCALE (đồng nếu mã có trong SCALE). Không có điểm nào -> SimplizeError."""
        cached = self._cache.get(ticker)
        if cached is not None:
            return cached
        try:
            resp = self._session.get(CHART_URL, params={"ticker": ticker, "period": PERIOD}, timeout=self.timeout)
            resp.raise_for_status()
            body = resp.json()
        except requests.RequestException as exc:
            raise SimplizeError(f"Không gọi được Simplize: {exc}") from exc
        except ValueError as exc:
            raise SimplizeError("Simplize trả về dữ liệu không hợp lệ") from exc
        points = parse_chart(body, SCALE.get(ticker, 1))
        if not points:
            raise SimplizeError(f"Simplize không có giá của {ticker}")
        self._cache.set(ticker, points)
        return points


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def parse_chart(body, scale=1):
    """Phản hồi API chart -> [{"time", "close"}] tăng dần, mỗi ngày một điểm (trùng ngày giữ điểm sau). Hàm thuần."""
    rows = body.get("data") if isinstance(body, dict) else None
    by_day = {}
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, list) or len(row) < 5:
            continue
        t, close = _num(row[0]), _num(row[4])
        if t is None or close is None:
            continue
        by_day[int(t)] = round(close * scale, 6)
    return [{"time": t, "close": by_day[t]} for t in sorted(by_day)]
