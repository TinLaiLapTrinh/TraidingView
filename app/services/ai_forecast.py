"""Dự đoán AI (đường tím) cho chỉ báo Ichimoku dự phóng trên web.

Người dùng chọn ngày 28/12/2026: server tính bằng đúng code của trang backtest (ichimoku_forecast/mo_phong_backtest.py:
Series, forecast_at, ai_of; đường đi ở ichimoku_forecast/cung_cau.py), web chỉ vẽ. Nhờ vậy số trên web trùng số đã đo trên
120 mã; bản JS chép lại dễ lệch. Web bỏ mũi tên trắng và vùng vận động trắng, thay bằng dải tím ± mp.AI_SIGMA_K σ quanh đường (±0,67σ
từ 28/12/2026; như dải Bollinger 20 quanh MA20, nhưng đường giữa là đường giá dự đoán, không phải trung bình 20 phiên).

- Chỉ khung Ngày, như backtest.
- Không có nhịp theo học máy: file đoán ngoài mẫu (hoc_may/du_lieu/du_doan.json) chỉ có cho quá khứ. Giống skill du-doan-gia.
- Bỏ phiên đang giao dịch (trước CLOSE_HOUR giờ Việt Nam): backtest chỉ tính trên phiên đã đóng cửa.
- Vùng vận động 80% của mô phỏng vẫn chặn đường như trên trang backtest (số đo có tính phần chặn này), chỉ không vẽ.
- Chỉ tính trên nến người gọi đưa vào, không gọi mạng. Module backtest nạp ở lần đầu cần tới (khoảng 1 giây), không nạp lúc
  khởi động app.
"""

import importlib.util
import threading
from pathlib import Path

from .cache import TTLCache

BACKTEST = Path(__file__).resolve().parents[2] / "ichimoku_forecast" / "mo_phong_backtest.py"
MIN_BARS = 260  # như skill du-doan-gia: vùng khung ngày nhìn lại 250 nến, SMC 300 nến; ít hơn thì thiếu vùng
CLOSE_HOUR = 15  # giờ Việt Nam: phiên đóng cửa lúc 14:45 (ATC), từ 15:00 nến hôm nay là nến đã đóng
CACHE_SECONDS = 1800  # cùng bộ nến thì cùng kết quả; khóa cache có nến cuối nên không trả nhầm bản cũ

# Chữ cho từng loại nhịp của cung_cau.project, đọc nối sau "lên" / "xuống" (cùng nghĩa với ACT của skill du-doan-gia).
ACT = {
    "tới": "tới vùng, chậm dần khi tới gần",
    "tự do": "một nhịp đẩy (không còn vùng phía trước)",
    "yếu": "một nhịp ngắn (động lượng yếu)",
    "hồi": "hồi",
    "quay đầu": "quay đầu",
}
WHY = ("xu hướng SMC", "vùng", "đã thử", "thanh khoản", "nến")  # thứ tự phần điểm của cung_cau.verdict

_lock = threading.Lock()
_module = None


class NotEnoughData(Exception):
    """Mã có ít nến ngày quá hoặc chưa tính được ATR: route trả 503."""


def backtest():
    """Module mo_phong_backtest (nạp một lần, giữ lại). Nạp từ đường dẫn file vì ichimoku_forecast/ là thư mục script."""
    global _module
    with _lock:
        if _module is None:
            spec = importlib.util.spec_from_file_location("mo_phong_backtest", BACKTEST)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            _module = module
        return _module


def money(v, digits):
    """Giá kiểu Việt Nam: 27.150 (cổ phiếu, đồng) hoặc 1.234,56 (chỉ số)."""
    text = f"{v:,.{digits}f}"
    return text.replace(",", "\0").replace(".", ",").replace("\0", ".")


def closed_candles(candles, now, utc_day):
    """Bỏ nến của phiên hôm nay khi chưa tới CLOSE_HOUR (giờ Việt Nam): nến đó còn đổi."""
    if candles and now.hour < CLOSE_HOUR and utc_day(candles[-1]["time"]) == now.date():
        return candles[:-1]
    return candles


def signed(v):
    """+2, −1: dấu trừ đúng kiểu chữ như trên biểu đồ."""
    return f"{v:+d}".replace("-", "−")


def zone_name(z, digits):
    lo, hi = sorted((z["prox"], z["dist"]))
    side = "cung" if z["way"] < 0 else "cầu"
    where = money(lo, digits) if money(lo, digits) == money(hi, digits) else f"{money(lo, digits)}–{money(hi, digits)}"
    return f"{side} {z['kind']}{' (tuần)' if z['week'] else ''} {where}"


def leg_text(k, leg, zones, price, digits, horizon):
    """Một câu cho nhịp thứ k (từ 1). Nhịp đi ngang ghi điểm vượt / quay đầu của cung_cau.verdict."""
    where = f" ở {zone_name(zones[leg['zone']], digits)}" if leg["zone"] is not None else ""
    if leg["way"] == 0:
        why = leg.get("why") or []
        parts = ", ".join(f"{name} {signed(v)}" for name, v in zip(WHY, why) if v)
        bars = round(leg["h1"] - leg["h0"])
        stay = f"đi ngang {bars} phiên" if bars else "đã đi ngang đủ lâu"
        turn = "vượt" if leg["act"] == "ngang vượt" else "quay đầu"
        return f"Nhịp {k}: {stay}{where}, rồi {turn} (điểm {signed(sum(why))}{': ' + parts if parts else ''})."
    aim = f" về {leg['aim']}" if leg.get("aim") else ""
    through = f", phá qua {', '.join(zone_name(zones[x], digits) for x in leg['through'])}" if leg["through"] else ""
    # Vùng vận động không còn vẽ trên web nhưng vẫn chặn đường như trang backtest: nói rõ khi nhịp dừng vì nó
    edge = " (bị chặn ở mép vùng vận động 80% của mô phỏng)" if leg["capped"] else ""
    edge += f" (quá tầm {horizon} phiên)" if leg["h1"] > horizon else ""
    act = ACT.get(leg["act"], leg["act"])
    return (f"Nhịp {k}: {'lên' if leg['way'] > 0 else 'xuống'} {act}{aim}{where}{through}: {money(price(leg['v1']), digits)}"
            f" sau khoảng {round(leg['h1'])} phiên{edge}.")


class AiForecast:
    """Đường Dự đoán AI của một mã ở phiên đã đóng cửa gần nhất; giữ kết quả theo bộ nến (TTLCache)."""

    def __init__(self, ttl=CACHE_SECONDS):
        self._cache = TTLCache(ttl, max_entries=200)

    def forecast(self, key, candles, now=None):
        """key: phân biệt mã và loại giá (ví dụ "HOSE:HPG|1"); candles: nến ngày như /api/history (time unix giây UTC, giá đồng).

        -> {day, time, close, atr, digits, trend, path: giá ở phiên 1…26, band: [[thấp, cao]] dải ±kσ ở phiên 1…26 hoặc None,
        sigma (ATR), legs: [{act, way, from, to (phiên), price, aim, why, text}], zones: [{way, from, to, week, kind, points,
        text}], force, horizon, dropped (đã bỏ phiên đang giao dịch)}. Ít nến quá thì NotEnoughData."""
        mp = backtest()
        now = now or mp.vn_now()
        closed = closed_candles(candles, now, mp.utc_day)
        if len(closed) < MIN_BARS:
            raise NotEnoughData(f"Dự đoán AI cần ít nhất {MIN_BARS} phiên đã đóng cửa, mã này mới có {len(closed)}")
        last = closed[-1]
        tag = (key, last["time"], last["close"], last["high"], last["low"], last.get("volume"), len(closed))
        hit = self._cache.get(tag)
        if hit is None:
            hit = self._compute(mp, closed, now)
            self._cache.set(tag, hit)
        return {**hit, "dropped": len(closed) < len(candles)}

    @staticmethod
    def _compute(mp, closed, now):
        weeks = mp.calendar_frame("W", closed, now)
        s = mp.Series("AI", closed, mp.START, {}, [mp.closed_at("D", c) for c in closed], "D", {"W": mp.cloud_rows("W", weeks)})
        i = len(s.close) - 1
        c, atr = s.close[i], s.atr[i]
        if not atr:
            raise NotEnoughData("Chưa đủ nến để tính ATR cho Dự đoán AI")
        scene = mp.forecast_at(s, i, None)[-1]  # vùng vận động 80% của mô phỏng chặn đường, như trang backtest
        ai = mp.ai_of(s, i, scene["plan"]["band"] if scene.get("plan") else None)
        # Chỉ số, chỉ số ngành có số lẻ; cổ phiếu tính bằng đồng nên làm tròn tới đồng
        digits = 0 if all(float(x["close"]).is_integer() for x in closed[-20:]) else 2

        def price(v):
            return round(max(0.0, c + atr * v), digits)

        sigma = ai["sigma"]
        band = None
        if sigma is not None:
            band = [[price(v - mp.AI_SIGMA_K * sigma * h ** 0.5), price(v + mp.AI_SIGMA_K * sigma * h ** 0.5)]
                    for h, v in enumerate(ai["path"], 1)]
        zones = ai["zones"]
        legs = [{"act": leg["act"], "way": leg["way"], "from": round(leg["h0"], 2), "to": round(leg["h1"], 2), "price": price(leg["v1"]),
                 "aim": leg.get("aim") or "", "why": leg.get("why") or [], "text": leg_text(k, leg, zones, price, digits, mp.H)}
                for k, leg in enumerate(ai["legs"], 1)]
        day = s.day[i]
        time = next(x["time"] for x in reversed(closed) if mp.utc_day(x["time"]).isoformat() == day)
        return {
            "day": day, "time": time, "close": c, "atr": round(atr, 4), "digits": digits, "trend": ai["trend"],
            "path": [price(v) for v in ai["path"]], "band": band, "sigma": None if sigma is None else round(sigma, 4),
            "legs": legs,
            "zones": [{"way": z["way"], "from": min(z["prox"], z["dist"]), "to": max(z["prox"], z["dist"]), "week": bool(z["week"]),
                       "kind": z["kind"], "points": z["points"], "text": zone_name(z, digits)} for z in zones],
            "force": ai.get("force"), "horizon": mp.H, "sigma_k": mp.AI_SIGMA_K,
        }
