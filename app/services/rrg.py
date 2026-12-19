"""RRG (Relative Rotation Graph): ngành / cổ phiếu so với VNINDEX, điểm cuối chạy theo giá realtime.

Công thức — xấp xỉ JdK RS-Ratio / RS-Momentum (bản gốc của J. de Kempenaer không công bố), giữ
độ lớn (vượt VNINDEX 4% nằm xa tâm hơn vượt 1%) thay vì z-score riêng từng mã:
    rs        = 100 * giá / benchmark
    ratio_raw = 100 * (EMA(rs, f) / EMA(rs, n) - 1)        # % RS đang ở trên/dưới xu hướng n kỳ
    mom_raw   = ratio_raw - EMA(ratio_raw, f)               # ratio đang tăng hay giảm
    f = max(2, round(n / 3)) — làm mượt ngắn để bớt nhiễu từng nến.
Chuẩn hóa CHUNG cho cả biểu đồ (không chia cho độ biến động của từng mã):
    ratio = 100 + soft(ratio_raw / S_x),  momentum = 100 + soft(mom_raw / S_y)
    S = trung vị (qua các đuôi trên biểu đồ) của RMS giá trị raw gần đây -> một nhóm "điển hình" lệch ~1;
    soft() nén dần phần xa tâm (asinh) để vài nhóm biến động mạnh không ép cả biểu đồ.
Tâm (100, 100) chia bốn góc:
    Dẫn dắt (ratio ≥ 100, momentum ≥ 100) → Suy yếu (≥ 100, < 100) → Tụt hậu (< 100, < 100)
    → Cải thiện (< 100, ≥ 100) → Dẫn dắt ... (vòng quay theo chiều kim đồng hồ).
Điểm cách tâm dưới NEUTRAL coi là trung tính (chưa rõ). Nhóm ngành có thêm độ rộng: % mã trong nhóm
vượt VNINDEX trong chu kỳ; nhóm ở bên phải (ratio ≥ 100) mà độ rộng < 50%, hoặc một mã gánh từ
NARROW_LEAD% biến động của nhóm (nhóm ≥ 3 mã), là "dẫn dắt hẹp".

Dữ liệu:
- Nến ngày cổ phiếu: kho `candles` (giá điều chỉnh, nạp bằng `flask refresh-candles`).
- Benchmark VNINDEX: lịch sử VNDirect (HistoryClient). Nguồn này có sẵn nến của phiên đang diễn ra,
  nên nến cuối của nó cho biết "phiên hiện tại" (kể cả ngày lễ: không có nến mới).
- Phiên hiện tại: thay/thêm giá đóng cửa bằng giá realtime VPS (cổ phiếu và VNINDEX).
- Chỉ số ngành: chuỗi lợi suất ngày bình quân gia quyền theo vốn hóa hiện tại (bảng fundamentals)
  của các mã đủ thanh khoản, mỗi mã tối đa WEIGHT_CAP tỉ trọng (FPT không chiếm 83% nhóm Công nghệ),
  nối từ 100.
"""

import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from sqlalchemy import select

from .. import db
from ..models import Candle, Fundamental, Symbol

BENCHMARK = "VNINDEX"
QUADRANTS = ("leading", "weakening", "lagging", "improving")
TIMEFRAMES = ("H", "D", "W")  # H: nến giờ (5 nến/phiên), D: ngày, W: tuần
HOURLY_DAYS = 30  # số ngày lịch nến giờ lấy về (~100 nến) — đủ cho chu kỳ 5 + đuôi 20
LEADERS = 3  # chế độ Cổ phiếu: tối đa N mã leader mỗi ngành (chỉ xét mã của chính ngành đó)
MIN_GROUP = 2  # nhóm ngành cần ít nhất chừng này mã để có chỉ số
WEIGHT_CAP = 0.35  # tỉ trọng tối đa của một mã trong chỉ số nhóm (nhóm 2 mã: 50%)
NARROW_LEAD = 50  # % biến động nhóm do một mã gánh -> nhóm "hẹp" (VD CMG tím kéo cả nhóm Công nghệ)
SOFT_KNEE = 2.0  # ngoài ~2 đơn vị (gấp đôi một nhóm điển hình) khoảng cách được nén dần
NEUTRAL = 0.5  # điểm cách tâm (100, 100) dưới chừng này coi là trung tính
SCALE_SPAN = 5  # thang chuẩn hóa lấy từ ~SCALE_SPAN x window điểm gần nhất (tối thiểu 20)

# Ngành theo phân loại của TradingView (cột sector) -> tên tiếng Việt hiển thị.
SECTOR_NAMES = {
    "Finance": "Tài chính",
    "Industrial Services": "Dịch vụ công nghiệp",
    "Process Industries": "Công nghiệp chế biến",
    "Transportation": "Vận tải",
    "Consumer Non-Durables": "Hàng tiêu dùng thiết yếu",
    "Non-Energy Minerals": "Khoáng sản phi năng lượng",
    "Distribution Services": "Phân phối",
    "Utilities": "Tiện ích (điện, nước, khí)",
    "Producer Manufacturing": "Sản xuất công nghiệp",
    "Consumer Durables": "Hàng tiêu dùng lâu bền",
    "Health Technology": "Dược phẩm & thiết bị y tế",
    "Consumer Services": "Dịch vụ tiêu dùng",
    "Commercial Services": "Dịch vụ thương mại",
    "Energy Minerals": "Năng lượng (dầu khí, than)",
    "Retail Trade": "Bán lẻ",
    "Technology Services": "Dịch vụ công nghệ",
    "Electronic Technology": "Công nghệ điện tử",
    "Communications": "Viễn thông",
    "Health Services": "Dịch vụ y tế",
    "Miscellaneous": "Khác",
    # Ngành "Finance" của TradingView gộp ngân hàng, chứng khoán, bất động sản -> tách theo industry.
    "Banks": "Ngân hàng",
    "Securities": "Chứng khoán",
    "Real Estate": "Bất động sản",
    "Insurance": "Bảo hiểm",
    "Other Finance": "Tài chính khác",
}

_FINANCE_SPLIT = {
    "Major Banks": "Banks",
    "Regional Banks": "Banks",
    "Investment Banks/Brokers": "Securities",
    "Real Estate Development": "Real Estate",
    "Real Estate Investment Trusts": "Real Estate",
    "Multi-Line Insurance": "Insurance",
    "Specialty Insurance": "Insurance",
    "Property/Casualty Insurance": "Insurance",
    "Life/Health Insurance": "Insurance",
}


def group_of(sector, industry):
    """Nhóm ngành dùng cho RRG: sector của TradingView, riêng Finance tách theo industry."""
    if not sector:
        return None
    if sector == "Finance":
        return _FINANCE_SPLIT.get(industry, "Other Finance")
    return sector


class RrgError(Exception):
    """Không đủ dữ liệu để vẽ RRG (chưa nạp kho nến, nguồn benchmark lỗi...)."""


# ---------- Toán ----------
def _ema(values, n):
    """EMA chu kỳ n (alpha = 2/(n+1)), khởi tạo bằng giá trị đầu; gặp None thì bắt đầu lại.

    Trả (giá trị, số điểm đã tích lũy) tại mỗi vị trí; None ở chỗ dữ liệu thiếu."""
    a = 2 / (n + 1)
    out, cur, cnt = [], None, 0
    for v in values:
        if v is None:
            cur, cnt = None, 0
            out.append(None)
            continue
        cur = v if cur is None else cur + a * (v - cur)
        cnt += 1
        out.append((cur, cnt))
    return out


def fast_of(n):
    return max(2, round(n / 3))


def rrg_series(prices, bench, n=14):
    """Hai chuỗi cùng độ dài -> [(ratio_raw, mom_raw) | None] tại mỗi điểm (chưa chuẩn hóa, tâm 0).

    Cần n điểm liên tục cho ratio rồi thêm f điểm cho momentum mới trả giá trị."""
    f = fast_of(n)
    rs = [100 * p / b if p and b else None for p, b in zip(prices, bench)]
    fast, slow = _ema(rs, f), _ema(rs, n)
    ratio = [
        100 * (a[0] / b[0] - 1) if a is not None and b is not None and b[1] >= n and b[0] else None
        for a, b in zip(fast, slow)
    ]
    sig = _ema(ratio, f)
    return [
        (r, r - g[0]) if r is not None and g is not None and g[1] > f else None
        for r, g in zip(ratio, sig)
    ]


def _rms(values):
    return math.sqrt(sum(v * v for v in values) / len(values)) if values else 0.0


def chart_scale(raw_series, window):
    """(S_x, S_y): trung vị qua các chuỗi của RMS ratio_raw / mom_raw trên các điểm gần đây."""
    k = max(20, SCALE_SPAN * window)
    rx, ry = [], []
    for pts in raw_series:
        recent = [p for p in pts if p is not None][-k:]
        if len(recent) >= 3:
            rx.append(_rms([p[0] for p in recent]))
            ry.append(_rms([p[1] for p in recent]))

    def med(v):
        v = sorted(x for x in v if x > 0)
        return v[len(v) // 2] if v else 1.0

    return med(rx), med(ry)


def soft(v, k=SOFT_KNEE):
    """Nén mềm phần đuôi: gần như tuyến tính khi |v| < k, tăng chậm dần (logarit) khi xa hơn.

    Giữ thứ tự và độ lớn tương đối, nhưng một nhóm nhỏ biến động mạnh (VD 3 mã du lịch) không ép mọi
    nhóm khác dồn vào giữa biểu đồ."""
    return k * math.asinh(v / k)


def capped_weights(weights, cap=WEIGHT_CAP):
    """Chuẩn hóa trọng số về tổng 1, không mã nào quá `cap` (phần dư chia cho mã còn lại theo tỉ lệ)."""
    total = sum(weights.values())
    if not weights or total <= 0:
        return {k: 1 / len(weights) for k in weights} if weights else {}
    cap = max(cap, 1 / len(weights))
    w = {k: v / total for k, v in weights.items()}
    fixed = {}
    while True:
        free = {k: v for k, v in w.items() if k not in fixed}
        room = 1 - cap * len(fixed)
        ftotal = sum(free.values())
        scaled = {k: v * room / ftotal for k, v in free.items()} if ftotal > 0 else {}
        over = [k for k, v in scaled.items() if v > cap + 1e-12]
        if not over:
            return {**{k: cap for k in fixed}, **scaled}
        for k in over:
            fixed[k] = True


def quadrant(x, y):
    if x >= 100:
        return "leading" if y >= 100 else "weakening"
    return "improving" if y >= 100 else "lagging"


def weekly_last(times):
    """Chỉ số các phiên cuối tuần (tuần ISO theo ngày UTC) trong dãy `times` tăng dần.

    Tuần đang diễn ra lấy phiên mới nhất của nó, nên điểm cuối vẫn chạy realtime.
    """
    keep = []
    for i, t in enumerate(times):
        week = datetime.fromtimestamp(t, timezone.utc).isocalendar()[:2]
        nxt = datetime.fromtimestamp(times[i + 1], timezone.utc).isocalendar()[:2] if i + 1 < len(times) else None
        if week != nxt:
            keep.append(i)
    return keep


def forward_fill(timeline, closes):
    """{time: close} -> danh sách theo timeline; thiếu phiên thì giữ giá trước, trước phiên đầu = None."""
    out, last = [], None
    for t in timeline:
        if t in closes:
            last = closes[t]
        out.append(last)
    return out


def composite_index(series, weights):
    """Chỉ số tổng hợp từ nhiều chuỗi giá (đã cùng timeline): lợi suất ngày bình quân gia quyền, nối từ 100.

    Mã chưa có giá ở phiên trước/phiên này không tham gia phiên đó (trọng số chia lại cho mã còn lại).
    """
    if not series:
        return []
    length = len(next(iter(series.values())))
    out = [100.0]
    for i in range(1, length):
        num = den = 0.0
        for sym, closes in series.items():
            prev, cur = closes[i - 1], closes[i]
            if prev and cur:
                w = weights.get(sym, 1.0)
                num += w * (cur / prev - 1)
                den += w
        out.append(out[-1] * (1 + num / den) if den else out[-1])
    return out


# ---------- Dịch vụ ----------
class RrgService:
    """Ráp dữ liệu (kho nến + benchmark + giá realtime VPS) và tính RRG. Kết quả cache vài giây."""

    def __init__(
        self,
        history,
        feed=None,
        *,
        exchanges=("HOSE", "HNX"),
        min_value=1e9,
        lookback=320,
        base_ttl=1800,
        bench_ttl=600,
        result_ttl=1,
    ):
        self._history = history
        self._feed = feed
        self.exchanges = tuple(exchanges)
        self.min_value = min_value
        self.lookback = lookback
        self._base_ttl = base_ttl
        self._bench_ttl = bench_ttl
        self._result_ttl = result_ttl
        self._lock = threading.Lock()
        self._base = None  # (hết hạn, dữ liệu)
        self._bench = None  # (hết hạn, times, closes)
        self._results = {}  # tham số -> (hết hạn, kết quả)
        self._hbench = None  # (hết hạn, times, closes) VNINDEX nến giờ
        self._hourly = {}  # mã -> (hết hạn, {time: close}) nến giờ
        self._hourly_ttl = 300
        self._ipoints_cache = {}  # (khóa, chu kỳ, giờ) -> điểm RRG lấy mẫu theo giờ

    # ----- nguồn dữ liệu -----
    def _benchmark(self):
        """(times, closes) VNINDEX khung Ngày. Lỗi nguồn thì dùng bản cũ nếu có."""
        now = time.monotonic()
        if self._bench and self._bench[0] > now:
            return self._bench[1], self._bench[2]
        try:
            candles = self._history.candles(BENCHMARK, "D", is_index=True)["candles"]
        except Exception as exc:  # noqa: BLE001
            if self._bench:
                return self._bench[1], self._bench[2]
            raise RrgError(f"Không lấy được lịch sử {BENCHMARK}: {exc}") from exc
        candles = candles[-self.lookback :]
        times = [c["time"] for c in candles]
        closes = [c["close"] for c in candles]
        if len(times) < 40:
            raise RrgError(f"Lịch sử {BENCHMARK} quá ngắn ({len(times)} phiên)")
        self._bench = (now + self._bench_ttl, times, closes)
        return times, closes

    def _load_base(self, cutoff):
        """Universe + giá đóng cửa từ kho (một truy vấn theo PK). Cache base_ttl giây."""
        now = time.monotonic()
        if self._base and self._base[0] > now and self._base[1]["cutoff"] <= cutoff:
            return self._base[1]
        rows = db.session.execute(
            select(
                Symbol.symbol, Symbol.exchange, Symbol.name, Symbol.type, Symbol.group_name,
                Fundamental.sector, Fundamental.industry, Fundamental.market_cap,
            )
            .outerjoin(Fundamental, Fundamental.ticker == Symbol.ticker)
            .where(Symbol.active.is_(True), Symbol.exchange.in_(self.exchanges))
        ).all()
        # Nhóm ngành kiểu CTCK (symbols.group_name, xem services/groups.py); mã chưa gán nhóm
        # thì dùng ngành TradingView như cũ. ETF không phải ngành nên bỏ khỏi RRG.
        universe = {
            r.symbol: {
                "exchange": r.exchange, "name": r.name,
                "sector": r.group_name or group_of(r.sector, r.industry), "cap": r.market_cap,
            }
            for r in rows
            if (r.type or "").lower() != "etf"
        }
        closes, values = {}, {}
        if universe:
            for sym, t, close, volume in db.session.execute(
                select(Candle.symbol, Candle.time, Candle.close, Candle.volume).where(
                    Candle.symbol.in_(list(universe)), Candle.time >= cutoff
                )
            ):
                closes.setdefault(sym, {})[t] = close
                values.setdefault(sym, []).append((t, close * (volume or 0)))
        liquidity = {}
        for sym, items in values.items():
            items.sort()
            recent = [v for _, v in items[-20:]]
            liquidity[sym] = sum(recent) / len(recent) if recent else 0
        last_time = max((max(c) for c in closes.values() if c), default=None)
        # Nguồn VPS chỉ cần theo dõi các mã có thể vào RRG (có thanh khoản), không cả sàn UPCOM.
        floor = self.min_value / 5
        watch = [s for s in universe if universe[s]["sector"] and liquidity.get(s, 0) >= floor] or list(universe)
        base = {
            "cutoff": cutoff, "universe": universe, "closes": closes, "liquidity": liquidity,
            "last_time": last_time, "watch": watch,
        }
        self._base = (now + self._base_ttl, base)
        return base

    def _benchmark_hourly(self):
        """(times, closes) VNINDEX nến giờ (9h, 10h, 11h, 13h, 14h — 5 nến một phiên)."""
        now = time.monotonic()
        if self._hbench and self._hbench[0] > now:
            return self._hbench[1], self._hbench[2]
        end = int(time.time())
        try:
            candles = self._history.candles(
                BENCHMARK, "60", start=end - HOURLY_DAYS * 86400, end=end, is_index=True
            )["candles"]
        except Exception as exc:  # noqa: BLE001
            if self._hbench:
                return self._hbench[1], self._hbench[2]
            raise RrgError(f"Không lấy được nến giờ {BENCHMARK}: {exc}") from exc
        # Nguồn có thêm nến 15h khối lượng 0 sau phiên: bỏ, giữ đúng 5 nến giờ giao dịch mỗi phiên.
        candles = [c for c in candles if c.get("volume", 1)]
        if len(candles) < 10:
            raise RrgError(f"Nến giờ {BENCHMARK} quá ngắn ({len(candles)} nến)")
        times = [c["time"] for c in candles]
        closes = [c["close"] for c in candles]
        self._hbench = (now + 120, times, closes)
        return times, closes

    def _hourly_closes(self, symbols):
        """{mã: {time: close}} nến giờ, lấy song song từ nguồn lịch sử; cache vài phút mỗi mã."""
        now = time.monotonic()
        need = [s for s in symbols if not (s in self._hourly and self._hourly[s][0] > now)]
        if need:
            end = int(time.time())
            start = end - HOURLY_DAYS * 86400

            def fetch(sym):
                try:
                    rows = self._history.candles(sym, "60", start=start, end=end)["candles"]
                    return sym, {c["time"]: c["close"] for c in rows}
                except Exception:  # noqa: BLE001 — mã lỗi: giữ bản cũ nếu có, không thì bỏ
                    return sym, None

            with ThreadPoolExecutor(max_workers=12) as pool:
                for sym, closes in pool.map(fetch, need):
                    if closes is not None:
                        self._hourly[sym] = (now + self._hourly_ttl, closes)
                    elif sym not in self._hourly:
                        self._hourly[sym] = (now + 60, {})
        return {s: self._hourly[s][1] for s in symbols if s in self._hourly}

    # ----- realtime -----
    def version(self):
        """Đổi mỗi khi nguồn giá realtime có dữ liệu mới (0 nếu không có nguồn)."""
        return self._feed.version() if self._feed is not None else 0

    def touch(self):
        """Báo nguồn VPS là vẫn có người xem (luồng SSE gọi khi thị trường im, không cần tính lại)."""
        if self._feed is not None and self._base:
            self._feed.ensure_running(self._base[1]["watch"])

    # ----- tính -----
    def compute(self, group="sector", sector=None, tf="D", window=14, tail=10, limit=20):
        """sector: một hoặc nhiều nhóm ngành cách nhau dấu phẩy (group=stock: cổ phiếu của các ngành đó)."""
        sector = ",".join(dict.fromkeys(x.strip() for x in (sector or "").split(",") if x.strip())) or None
        key = (group, sector, tf, window, tail, limit)
        with self._lock:
            hit = self._results.get(key)
            if hit and hit[0] > time.monotonic():
                return hit[1]
            result = self._compute(group, sector, tf, window, tail, limit)
            self._results[key] = (time.monotonic() + self._result_ttl, result)
            return result

    def _intraday_points(self, items, sectors, uni, daily, b_times, b_closes, members, live, live_prices, window, tail):
        """{key: [điểm]} — RRG theo nến ngày nhưng lấy mẫu mỗi giờ: tại giờ h của phiên j, giá đóng cửa
        phiên j được thay bằng giá lúc h (phiên trước giữ giá đóng cửa ngày). Điểm của giờ đã qua
        được nhớ lại; chỉ hai giờ gần nhất tính lại mỗi lần (giá realtime / nến giờ còn đang chạy)."""
        h_times, h_bench = self._benchmark_hourly()
        h_times, h_bench = list(h_times), list(h_bench)
        if live:
            h_bench[-1] = b_closes[-1]
        day_pos = {t: j for j, t in enumerate(b_times)}
        slots = []  # (giờ, vị trí phiên trong b_times)
        for k, h in enumerate(h_times):
            j = day_pos.get(h - h % 86400)
            if j:
                slots.append((k, h, j))
        slots = slots[-tail:]
        if not slots or slots[-1][2] != len(b_times) - 1:
            return {}  # nến giờ chưa có phiên hiện tại: đầu đuôi phải là phiên mới nhất, dùng điểm ngày
        hourly = self._hourly_closes(members)
        hseries = {}
        for sym in members:
            closes = hourly.get(sym)
            if not closes:
                continue
            if live and sym in live_prices:
                closes = dict(closes)
                closes[h_times[-1]] = live_prices[sym]
            hseries[sym] = forward_fill(h_times, closes)
        cache = self._ipoints_cache
        if cache.get("base") is not self._base or len(cache) > 300_000:
            cache.clear()
            cache["base"] = self._base
        recent = {h for _, h, _ in slots[-2:]}
        out = {}
        for it in items:
            key = it["key"]
            prices = it["prices"]
            syms = [key] if "ticker" in it else sectors.get(it["sector"], [])
            weights = self._weights(syms, uni)
            pts = []
            for k, h, j in slots:
                ck = (key, window, h)
                if h not in recent and ck in cache:
                    p = cache[ck]
                else:
                    num = den = 0.0
                    for sym in syms:
                        hp = hseries.get(sym)
                        prev = daily[sym][j - 1] if sym in daily else None
                        if hp and hp[k] and prev:
                            w = weights[sym]
                            num += w * (hp[k] / prev - 1)
                            den += w
                    p = None
                    if den and prices[j - 1] and h_bench[k]:
                        # Cả lịch sử đến phiên trước + giá lúc h: EMA giống hệt khi tính theo ngày.
                        seq = prices[:j] + [prices[j - 1] * (1 + num / den)]
                        bseq = b_closes[:j] + [h_bench[k]]
                        last = rrg_series(seq, bseq, window)[-1]
                        if last is not None:
                            p = {"time": h, "raw": last}
                    cache[ck] = p
                if p:
                    pts.append(p)
            out[key] = pts
        return out

    @staticmethod
    def _breadth(weights, series, idx, bench, window):
        """Độ rộng của nhóm trong chu kỳ: số mã vượt VNINDEX, mã đóng góp nhiều nhất và tỉ phần đóng góp."""
        if len(idx) <= window:
            return {}
        b0, b1 = bench[-1 - window], bench[-1]
        if not (b0 and b1):
            return {}
        up = total = 0
        contrib = {}
        for sym, w in weights.items():
            prices = series.get(sym)
            p0, p1 = (prices[idx[-1 - window]], prices[idx[-1]]) if prices else (None, None)
            if not (p0 and p1):
                continue
            rel = (p1 / p0) / (b1 / b0) - 1
            total += 1
            up += rel > 0
            contrib[sym] = w * rel
        if not total:
            return {}
        lead = max(contrib, key=lambda k: abs(contrib[k]))
        mass = sum(abs(v) for v in contrib.values())
        return {
            "breadth": round(100 * up / total), "up": up, "counted": total,
            "lead": lead, "lead_share": round(100 * abs(contrib[lead]) / mass) if mass else None,
        }

    def _pick_leaders(self, items, known, sectors, uni, series, idx, window, per, liq, sx, sy):
        """Chọn leader của TỪNG ngành, chỉ trong các mã của ngành đó, rồi lọc mã hiển thị.

        Leader của ngành = mã thỏa đồng thời:
          1. thanh khoản 20 phiên ≥ min_value;
          2. điểm RRG mới nhất ở góc Dẫn dắt so với VNINDEX (RS-Ratio ≥ 100, RS-Momentum ≥ 100) và
             ngoài vùng trung tính;
          3. vượt chính chỉ số ngành (cùng cách tính với RRG nhóm ngành) trong chu kỳ.
        Xếp hạng theo RS-Ratio (rồi RS-Momentum), lấy tối đa LEADERS mã. Mã hiển thị của mỗi ngành =
        `per` mã vốn hóa lớn nhất + các leader (leader luôn hiện dù vốn hóa nhỏ).
        """
        by_key = {it["key"]: it for it in items}
        leaders, keep = {}, []
        for sec in known:
            syms = sectors[sec]
            sidx = composite_index({s: series[s] for s in syms}, self._weights(syms, uni))
            s0 = sidx[idx[-1 - window]] if len(idx) > window else None
            s1 = sidx[idx[-1]] if sidx else None
            cands = []
            for sym in syms:
                it = by_key[sym]
                prices = it["prices"]
                rel = None
                if s0 and s1 and len(idx) > window:
                    p0, p1 = prices[idx[-1 - window]], prices[idx[-1]]
                    if p0 and p1:
                        rel = (p1 / p0) / (s1 / s0) - 1
                        it["vs_sector_pct"] = round(100 * rel, 2)
                last = it["_full"][-1] if it["_full"] else None
                if last is None or rel is None or liq.get(sym, 0) < self.min_value:
                    continue
                x, y = soft(last[0] / sx), soft(last[1] / sy)
                if x >= 0 and y >= 0 and math.hypot(x, y) >= NEUTRAL and rel > 0:
                    cands.append((x, y, sym))
            ranked = [sym for _, _, sym in sorted(cands, reverse=True)[:LEADERS]]
            leaders[sec] = ranked
            for r, sym in enumerate(ranked, 1):
                by_key[sym]["leader_rank"] = r
            shown = sorted(syms, key=lambda s: -(uni[s]["cap"] or 0))[:per]
            keep += shown + [s for s in ranked if s not in shown]
        return [by_key[s] for s in keep], leaders

    @staticmethod
    def _is_narrow(b):
        """Nhóm "hẹp": dưới một nửa số mã vượt VNINDEX, hoặc một mã gánh từ NARROW_LEAD% biến động nhóm."""
        if b.get("breadth") is None:
            return False
        return b["breadth"] < 50 or (b["counted"] >= 3 and (b.get("lead_share") or 0) >= NARROW_LEAD)

    @staticmethod
    def _weights(syms, uni):
        """Trọng số chỉ số nhóm: vốn hóa (thiếu thì 1), mỗi mã tối đa WEIGHT_CAP."""
        return capped_weights({s: float(uni[s]["cap"] or 0) or 1.0 for s in syms})

    @staticmethod
    def _stock_item(sym, uni, series, daily):
        sec = uni[sym]["sector"]
        return {
            "key": sym, "name": sym, "ticker": f"{uni[sym]['exchange']}:{sym}", "sector": sec,
            "sector_name": SECTOR_NAMES.get(sec, sec), "title": uni[sym]["name"],
            "prices": series[sym], "daily": daily[sym],
        }

    def _compute(self, group, sector, tf, window, tail, limit):
        if group not in ("sector", "stock"):
            raise ValueError("group phải là sector hoặc stock")
        if tf not in TIMEFRAMES:
            raise ValueError("tf phải là H (giờ), D (ngày) hoặc W (tuần)")
        if group == "stock" and not sector:
            raise ValueError("group=stock cần tham số sector")
        picked = sector.split(",") if sector else []

        b_times, b_closes = self._benchmark()
        base = self._load_base(b_times[0])
        if not base["closes"]:
            raise RrgError("Kho nến trống: chạy `flask refresh-universe` rồi `flask refresh-candles` trước")

        # Phiên hiện tại = nến cuối của benchmark. Giá realtime (VPS) thay giá đóng cửa của phiên đó.
        b_times, b_closes = list(b_times), list(b_closes)
        live_prices, feed_status, live = {}, None, False
        if self._feed is not None:
            self._feed.ensure_running(base["watch"])
            live_prices = self._feed.prices()
            feed_status = self._feed.status()
            idx = self._feed.index(BENCHMARK)
            if idx and idx.get("value") and live_prices:
                b_closes[-1] = idx["value"]
                live = True
        if not live:
            # Không có giá realtime: KHÔNG so giá cổ phiếu cũ (kho nến) với VNINDEX mới hơn — cắt
            # timeline về phiên cuối của kho, nếu không mọi ngành trông như tụt hậu giả tạo.
            live_prices = {}
            db_last = base["last_time"]
            while len(b_times) > 1 and db_last is not None and b_times[-1] > db_last:
                b_times.pop()
                b_closes.pop()
        session = b_times[-1]

        # Ứng viên: có ngành, đủ thanh khoản. Nhóm nhỏ (thủy sản, mía đường...) ít mã đạt ngưỡng thì
        # bù thêm mã thanh khoản cao nhất còn lại của nhóm (tối thiểu 1/5 ngưỡng) cho đủ 3 mã;
        # nhóm chỉ có tối đa 5 mã như vậy thì lấy cả nhóm.
        uni = base["universe"]
        liq = base["liquidity"]
        by_group = {}
        for s in uni:
            if uni[s]["sector"] and s in base["closes"] and liq.get(s, 0) >= self.min_value / 5:
                by_group.setdefault(uni[s]["sector"], []).append(s)
        members = []
        for syms in by_group.values():
            syms.sort(key=lambda s: -liq.get(s, 0))
            strong = [s for s in syms if liq.get(s, 0) >= self.min_value]
            if len(syms) <= 5:
                members += syms  # nhóm nhỏ chọn tay (Họ Vin...): lấy đủ các mã còn giao dịch
            else:
                members += strong if len(strong) >= 3 else syms[:3]
        series = {}
        for sym in members:
            closes = base["closes"][sym]
            if sym in live_prices:
                closes = dict(closes)
                closes[session] = live_prices[sym]
            series[sym] = forward_fill(b_times, closes)

        sectors = {}
        for sym in members:
            sectors.setdefault(uni[sym]["sector"], []).append(sym)
        # % thay đổi so với phiên trước luôn tính theo nến ngày (cả cổ phiếu, ngành lẫn VNINDEX).
        daily = dict(series)
        bench_value = b_closes[-1]
        bench_change = round((b_closes[-1] / b_closes[-2] - 1) * 100, 2) if b_closes[-2] else None

        if tf == "H":
            # Khung giờ: timeline = nến giờ VNINDEX; giá giờ hiện tại thay bằng giá realtime.
            h_times, h_closes = self._benchmark_hourly()
            h_times, h_closes = list(h_times), list(h_closes)
            if live:
                h_closes[-1] = b_closes[-1]
            hourly = self._hourly_closes(members)  # mọi mã (cả chế độ Cổ phiếu: cần cho top 5 thị trường)
            series = {}
            for sym in members:
                closes = hourly.get(sym)
                if not closes:
                    continue
                if sym in live_prices:
                    closes = dict(closes)
                    closes[h_times[-1]] = live_prices[sym]
                series[sym] = forward_fill(h_times, closes)
            for sec in list(sectors):
                sectors[sec] = [s for s in sectors[sec] if s in series]
                if not sectors[sec]:
                    del sectors[sec]
            b_times, b_closes = h_times, h_closes

        items = []
        if group == "sector":
            for sec, syms in sectors.items():
                if len(syms) < MIN_GROUP:
                    continue  # ngành quá ít mã đủ thanh khoản: chỉ số dễ méo
                weights = self._weights(syms, uni)
                prices = composite_index({s: series[s] for s in syms}, weights)
                dprices = composite_index({s: daily[s] for s in syms}, weights)
                items.append({
                    "key": sec, "name": SECTOR_NAMES.get(sec, sec), "sector": sec,
                    "members": len(syms), "prices": prices, "daily": dprices, "weights": weights,
                })
        else:
            known = [sec for sec in picked if sectors.get(sec)]
            if not known:
                raise ValueError(f"Ngành không có mã đủ thanh khoản: {sector}")
            # Mỗi ngành lấy các mã vốn hóa lớn nhất; xem nhiều ngành một lúc thì bớt mã mỗi ngành
            # (tổng ~3 x limit) để biểu đồ còn đọc được và gói dữ liệu đẩy mỗi giây không quá nặng.
            per = limit if len(known) <= 3 else max(5, 3 * limit // len(known))
            # Ứng viên = MỌI mã đủ thanh khoản của ngành (để không sót leader nằm ngoài top vốn hóa);
            # chỉ mã hiển thị mới tính đuôi theo giờ.
            for sec in known:
                for s in sectors[sec]:
                    items.append(self._stock_item(s, uni, series, daily))

        # Khung tuần: lấy phiên cuối mỗi tuần.
        idx = weekly_last(b_times) if tf == "W" else list(range(len(b_times)))
        times = [b_times[i] for i in idx]
        bench = [b_closes[i] for i in idx]

        # Chuỗi RRG đầy đủ (raw) của mọi đuôi/ứng viên -> một thang chuẩn hóa chung cho cả biểu đồ.
        for it in items:
            it["_full"] = rrg_series([it["prices"][i] for i in idx], bench, window)
        sx, sy = chart_scale([it["_full"] for it in items], window)

        leaders = {}
        if group == "stock":
            items, leaders = self._pick_leaders(items, known, sectors, uni, series, idx, window, per, liq, sx, sy)

        # Chu kỳ theo ngày: đuôi gồm các điểm theo từng giờ giao dịch (5 điểm một phiên) thay vì một
        # điểm mỗi phiên, để thấy đường đi mượt và hướng đang quay trong ngày.
        ipoints = {}
        if tf == "D":
            try:
                ipoints = self._intraday_points(
                    items, sectors, uni, daily, b_times, b_closes, members, live, live_prices, window, tail
                )
            except RrgError:
                ipoints = {}  # thiếu nến giờ: quay về một điểm mỗi phiên

        # Điểm raw (chưa chuẩn hóa) của mọi đuôi, chuẩn hóa theo thang chung ở trên.
        raw = {}
        for it in items:
            if ipoints.get(it["key"]):
                raw[it["key"]] = [(p["time"], p["raw"]) for p in ipoints[it["key"]]][-tail:]
            else:
                raw[it["key"]] = [(t, p) for t, p in zip(times, it["_full"]) if p is not None][-tail:]

        out_items = []
        for it in items:
            prices = it.pop("prices")
            dprices = it.pop("daily")
            it.pop("_full")
            weights = it.pop("weights", None)
            change = None
            if len(dprices) >= 2 and dprices[-1] and dprices[-2]:
                change = round((dprices[-1] / dprices[-2] - 1) * 100, 2)  # % so với phiên trước (luôn theo ngày)
            points = [
                {"time": t, "x": round(100 + soft(r[0] / sx), 3), "y": round(100 + soft(r[1] / sy), 3)}
                for t, r in raw[it["key"]]
            ]
            if not points:
                continue
            last = points[-1]
            extra = {"neutral": math.hypot(last["x"] - 100, last["y"] - 100) < NEUTRAL}
            if weights:
                extra.update(self._breadth(weights, series, idx, bench, window))
                extra["narrow"] = last["x"] >= 100 and self._is_narrow(extra)
            out_items.append(
                dict(it, points=points, quadrant=quadrant(last["x"], last["y"]), change_pct=change, **extra)
            )

        db_last = base["last_time"]
        stale = sum(1 for t in b_times if db_last is not None and db_last < t < session) if tf != "H" else 0
        return {
            "benchmark": BENCHMARK,
            "group": group,
            "sector": sector,
            "tf": tf,
            "window": window,
            "tail": tail,
            "session": session,
            "benchmark_value": bench_value,
            "benchmark_change_pct": bench_change,
            "live": live,
            "db_last": db_last,
            "stale_sessions": stale,  # số phiên kho nến bị thiếu trước phiên hiện tại
            "feed": feed_status,
            "computed_at": int(time.time()),
            "leaders": leaders,  # chế độ Cổ phiếu: {ngành: [mã leader theo thứ hạng]}
            "leader_max": LEADERS,
            "point_tf": "H" if tf == "H" or ipoints else tf,
            "neutral": NEUTRAL,  # mỗi điểm trên đuôi là một giờ hay một phiên
            "sectors": sorted(
                ({"key": k, "name": SECTOR_NAMES.get(k, k), "members": len(v)} for k, v in sectors.items() if len(v) >= MIN_GROUP),
                key=lambda s: -s["members"],
            ),
            "items": out_items,
        }
