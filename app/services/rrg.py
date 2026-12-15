"""RRG (Relative Rotation Graph): ngành / cổ phiếu so với VNINDEX, điểm cuối chạy theo giá realtime.

Công thức — xấp xỉ JdK RS-Ratio / RS-Momentum (bản gốc của J. de Kempenaer không công bố):
    rs        = 100 * giá / benchmark
    ratio     = 100 + (rs - SMA(rs, n)) / STD(rs, n)            # sức mạnh tương đối, chuẩn hóa
    roc       = 100 * (ratio / ratio[trước] - 1)
    momentum  = 100 + (roc - SMA(roc, n)) / STD(roc, n)         # đà thay đổi của ratio
STD là độ lệch chuẩn tổng thể (chia n). Tâm (100, 100) chia bốn góc:
    Dẫn dắt (ratio ≥ 100, momentum ≥ 100) → Suy yếu (≥ 100, < 100) → Tụt hậu (< 100, < 100)
    → Cải thiện (< 100, ≥ 100) → Dẫn dắt ... (vòng quay theo chiều kim đồng hồ).

Dữ liệu:
- Nến ngày cổ phiếu: kho `candles` (giá điều chỉnh, nạp bằng `flask refresh-candles`).
- Benchmark VNINDEX: lịch sử VNDirect (HistoryClient). Nguồn này có sẵn nến của phiên đang diễn ra,
  nên nến cuối của nó cho biết "phiên hiện tại" (kể cả ngày lễ: không có nến mới).
- Phiên hiện tại: thay/thêm giá đóng cửa bằng giá realtime VPS (cổ phiếu và VNINDEX).
- Chỉ số ngành: chuỗi lợi suất ngày bình quân gia quyền theo vốn hóa hiện tại (bảng fundamentals)
  của các mã đủ thanh khoản, nối từ 100.
"""

import math
import threading
import time
from datetime import datetime, timezone

from sqlalchemy import select

from .. import db
from ..models import Candle, Fundamental, Symbol

BENCHMARK = "VNINDEX"
QUADRANTS = ("leading", "weakening", "lagging", "improving")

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
def _rolling_z(values, n):
    """(v - SMA(n)) / STD(n) trên cửa sổ trượt; None khi chưa đủ n giá trị hoặc STD = 0."""
    out = [None] * len(values)
    window = []
    for i, v in enumerate(values):
        if v is None:
            window = []
            continue
        window.append(v)
        if len(window) > n:
            window.pop(0)
        if len(window) == n:
            mean = sum(window) / n
            std = math.sqrt(sum((x - mean) ** 2 for x in window) / n)
            out[i] = (v - mean) / std if std > 0 else None
    return out


def rrg_series(prices, bench, n=14):
    """Hai chuỗi cùng độ dài -> [(ratio, momentum) | None] tại mỗi điểm."""
    rs = [100 * p / b if p and b else None for p, b in zip(prices, bench)]
    ratio = [100 + z if z is not None else None for z in _rolling_z(rs, n)]
    roc = [None] + [
        100 * (cur / prev - 1) if cur is not None and prev else None for prev, cur in zip(ratio, ratio[1:])
    ]
    mom = [100 + z if z is not None else None for z in _rolling_z(roc, n)]
    return [(r, m) if r is not None and m is not None else None for r, m in zip(ratio, mom)]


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
                Symbol.symbol, Symbol.exchange, Symbol.name,
                Fundamental.sector, Fundamental.industry, Fundamental.market_cap,
            )
            .outerjoin(Fundamental, Fundamental.ticker == Symbol.ticker)
            .where(Symbol.active.is_(True), Symbol.exchange.in_(self.exchanges))
        ).all()
        universe = {
            r.symbol: {
                "exchange": r.exchange, "name": r.name,
                "sector": group_of(r.sector, r.industry), "cap": r.market_cap,
            }
            for r in rows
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
        base = {"cutoff": cutoff, "universe": universe, "closes": closes, "liquidity": liquidity, "last_time": last_time}
        self._base = (now + self._base_ttl, base)
        return base

    # ----- realtime -----
    def version(self):
        """Đổi mỗi khi nguồn giá realtime có dữ liệu mới (0 nếu không có nguồn)."""
        return self._feed.version() if self._feed is not None else 0

    def touch(self):
        """Báo nguồn VPS là vẫn có người xem (luồng SSE gọi khi thị trường im, không cần tính lại)."""
        if self._feed is not None and self._base:
            self._feed.ensure_running(self._base[1]["universe"])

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

    def _compute(self, group, sector, tf, window, tail, limit):
        if group not in ("sector", "stock"):
            raise ValueError("group phải là sector hoặc stock")
        if tf not in ("D", "W"):
            raise ValueError("tf phải là D (ngày) hoặc W (tuần)")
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
            self._feed.ensure_running(base["universe"])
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

        # Ứng viên: đủ thanh khoản, có ngành.
        uni = base["universe"]
        members = [
            s for s in uni
            if uni[s]["sector"] and base["liquidity"].get(s, 0) >= self.min_value and s in base["closes"]
        ]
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

        items = []
        if group == "sector":
            for sec, syms in sectors.items():
                if len(syms) < 3:
                    continue  # ngành quá ít mã đủ thanh khoản: chỉ số dễ méo
                weights = {s: float(uni[s]["cap"] or 0) or 1.0 for s in syms}
                prices = composite_index({s: series[s] for s in syms}, weights)
                items.append({
                    "key": sec, "name": SECTOR_NAMES.get(sec, sec), "sector": sec,
                    "members": len(syms), "prices": prices,
                })
        else:
            known = [sec for sec in picked if sectors.get(sec)]
            if not known:
                raise ValueError(f"Ngành không có mã đủ thanh khoản: {sector}")
            # Mỗi ngành lấy các mã vốn hóa lớn nhất; xem nhiều ngành một lúc thì bớt mã mỗi ngành
            # (tổng ~3 x limit) để biểu đồ còn đọc được và gói dữ liệu đẩy mỗi giây không quá nặng.
            per = limit if len(known) <= 3 else max(5, 3 * limit // len(known))
            for sec in known:
                for s in sorted(sectors[sec], key=lambda s: -(uni[s]["cap"] or 0))[:per]:
                    items.append({
                        "key": s, "name": s, "ticker": f"{uni[s]['exchange']}:{s}", "sector": sec,
                        "sector_name": SECTOR_NAMES.get(sec, sec), "title": uni[s]["name"], "prices": series[s],
                    })

        # Khung tuần: lấy phiên cuối mỗi tuần.
        idx = weekly_last(b_times) if tf == "W" else list(range(len(b_times)))
        times = [b_times[i] for i in idx]
        bench = [b_closes[i] for i in idx]

        out_items = []
        for it in items:
            prices = it.pop("prices")
            change = None
            if len(prices) >= 2 and prices[-1] and prices[-2]:
                change = round((prices[-1] / prices[-2] - 1) * 100, 2)  # % so với phiên trước (luôn theo ngày)
            pts = rrg_series([prices[i] for i in idx], bench, window)
            points = [
                {"time": t, "x": round(p[0], 3), "y": round(p[1], 3)}
                for t, p in zip(times, pts) if p is not None
            ][-tail:]
            if not points:
                continue
            last = points[-1]
            out_items.append(dict(it, points=points, quadrant=quadrant(last["x"], last["y"]), change_pct=change))

        db_last = base["last_time"]
        stale = sum(1 for t in b_times if db_last is not None and db_last < t < session)
        return {
            "benchmark": BENCHMARK,
            "group": group,
            "sector": sector,
            "tf": tf,
            "window": window,
            "tail": tail,
            "session": session,
            "benchmark_value": b_closes[-1],
            "benchmark_change_pct": round((b_closes[-1] / b_closes[-2] - 1) * 100, 2) if b_closes[-2] else None,
            "live": live,
            "db_last": db_last,
            "stale_sessions": stale,  # số phiên kho nến bị thiếu trước phiên hiện tại
            "feed": feed_status,
            "computed_at": int(time.time()),
            "sectors": sorted(
                ({"key": k, "name": SECTOR_NAMES.get(k, k), "members": len(v)} for k, v in sectors.items() if len(v) >= 3),
                key=lambda s: -s["members"],
            ),
            "items": out_items,
        }
