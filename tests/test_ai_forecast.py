"""Dự đoán AI trên web (services/ai_forecast.py, /api/forecast/ai): cùng số với trang backtest, không gọi mạng."""

import datetime as dt
import random

import pytest

from app.services import ai_forecast
from app.services.ai_forecast import AiForecast, NotEnoughData
from tests.test_api import client  # noqa: F401  (fixture: nguồn giá giả, SQLite tạm)

DAY = 86400


def trading_days(start, count):
    out, day = [], start
    while len(out) < count:
        if day.weekday() < 5:
            out.append(day)
        day += dt.timedelta(days=1)
    return out


def fake_candles(count=420, seed=3, start=dt.date(2024, 1, 1)):
    """Nến ngày giả: giá đồng làm tròn 50 đồng, có nhịp lên xuống để SMC có đỉnh đáy."""
    rnd = random.Random(seed)
    price, out = 20000.0, []
    for k, day in enumerate(trading_days(start, count)):
        drift = 60 if (k // 60) % 2 == 0 else -45
        close = max(1000.0, price + drift + rnd.gauss(0, 300))
        high = max(price, close) + abs(rnd.gauss(0, 150))
        low = min(price, close) - abs(rnd.gauss(0, 150))
        r50 = lambda v: float(round(v / 50) * 50)  # noqa: E731
        t = int(dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone.utc).timestamp())
        out.append({"time": t, "open": r50(price), "high": r50(high), "low": r50(low), "close": r50(close),
                    "volume": int(1e6 * (1 + rnd.random()))})
        price = close
    return out


def vn_time(candle, hour):
    day = dt.datetime.fromtimestamp(candle["time"], dt.timezone.utc).date()
    return dt.datetime(day.year, day.month, day.day, hour, 0)


def test_web_line_is_the_backtest_ai_line_in_prices_with_a_widening_two_sigma_band():
    candles = fake_candles()
    out = AiForecast().forecast("HOSE:TEST|1", candles, now=vn_time(candles[-1], 16))
    mp = ai_forecast.backtest()
    # Tính lại thẳng bằng hàm của trang backtest: web phải ra đúng đường đó
    weeks = mp.calendar_frame("W", candles, vn_time(candles[-1], 16))
    s = mp.Series("X", candles, mp.START, {}, [mp.closed_at("D", c) for c in candles], "D", {"W": mp.cloud_rows("W", weeks)})
    i = len(s.close) - 1
    scene = mp.forecast_at(s, i, None)[-1]
    ai = mp.ai_of(s, i, scene["plan"]["band"] if scene.get("plan") else None)
    c, atr = s.close[i], s.atr[i]
    assert out["path"] == [round(max(0.0, c + atr * v)) for v in ai["path"]]
    assert len(out["path"]) == mp.H == out["horizon"] == 26
    assert (out["time"], out["close"], out["digits"], out["dropped"]) == (candles[-1]["time"], candles[-1]["close"], 0, False)
    widths = [hi - lo for lo, hi in out["band"]]
    assert all(lo <= p <= hi for (lo, hi), p in zip(out["band"], out["path"]))
    assert widths[-1] > widths[4] > widths[0] > 0  # ±kσ·√h: càng xa càng rộng, như dải trên trang backtest
    sigma = ai["sigma"] * atr
    assert out["sigma_k"] == mp.AI_SIGMA_K == 0.67  # người dùng 28/12/2026 chọn ±0,67σ ("bóp hẹp lại 2/3")
    assert abs(widths[9] - 2 * 0.67 * sigma * 10 ** 0.5) <= 1  # phiên 10: rộng 2 × 0,67σ × √10, sai số do làm tròn giá
    assert [leg["act"] for leg in out["legs"]] == [leg["act"] for leg in ai["legs"]]
    assert all(leg["text"].startswith(f"Nhịp {k}: ") for k, leg in enumerate(out["legs"], 1))


def test_session_still_trading_is_left_out_until_three_pm():
    candles = fake_candles()
    service = AiForecast()
    morning = service.forecast("HOSE:TEST|1", candles, now=vn_time(candles[-1], 10))
    evening = service.forecast("HOSE:TEST|1", candles, now=vn_time(candles[-1], 15))
    assert (morning["time"], morning["dropped"]) == (candles[-2]["time"], True)  # nến hôm nay còn đổi: tính tới phiên trước
    assert (evening["time"], evening["dropped"]) == (candles[-1]["time"], False)


def test_too_few_sessions_is_not_enough_data():
    candles = fake_candles(ai_forecast.MIN_BARS - 1)
    with pytest.raises(NotEnoughData, match=f"ít nhất {ai_forecast.MIN_BARS} phiên"):
        AiForecast().forecast("HOSE:TEST|1", candles, now=vn_time(candles[-1], 16))


def test_same_candles_reuse_the_result_and_a_new_session_recomputes(monkeypatch):
    candles = fake_candles()
    service, calls = AiForecast(), []
    real = AiForecast._compute
    monkeypatch.setattr(AiForecast, "_compute", staticmethod(lambda *a: calls.append(1) or real(*a)))
    now = vn_time(candles[-1], 16)
    service.forecast("HOSE:TEST|1", candles, now=now)
    service.forecast("HOSE:TEST|1", candles, now=now)
    assert len(calls) == 1
    service.forecast("HOSE:TEST|0", candles, now=now)  # giá gốc là bộ nến khác
    service.forecast("HOSE:TEST|1", candles[:-1], now=now)
    assert len(calls) == 3


def test_money_reads_like_vietnamese_prices():
    assert ai_forecast.money(27150, 0) == "27.150"
    assert ai_forecast.money(1234.5, 2) == "1.234,50"


def finfo_rows(candles):
    """Nến giả đổi sang dạng finfo của VNDirect (nghìn đồng, có cột giá điều chỉnh)."""
    rows = []
    for c in candles:
        day = dt.datetime.fromtimestamp(c["time"], dt.timezone.utc).date().isoformat()
        k = {key: c[key] / 1000 for key in ("open", "high", "low", "close")}
        rows.append({"date": day, **k, "adOpen": k["open"], "adHigh": k["high"], "adLow": k["low"], "adClose": k["close"],
                     "nmVolume": float(c["volume"]), "ptVolume": 0.0})
    return rows


def test_api_uses_the_chart_candles_and_reports_errors(client):  # noqa: F811
    candles = fake_candles()
    client.app.extensions["history"]._fetch_finfo = lambda symbol, a, b: finfo_rows(candles)
    data = client.get("/api/forecast/ai/HOSE:TEST").get_json()
    assert data["ticker"] == "HOSE:TEST" and data["adjusted"] is True and data["source"] == "VNDirect"
    assert len(data["path"]) == 26 and len(data["band"]) == 26 and data["legs"]
    assert data["time"] in (candles[-1]["time"], candles[-2]["time"])  # phiên đang giao dịch bị bỏ tùy giờ chạy test
    assert client.get("/api/forecast/ai/HOSE:TEST?resolution=60").status_code == 400
    assert client.get("/api/forecast/ai/HOSE:NONE").status_code == 404  # lỗi của /api/history đi thẳng ra
    client.app.extensions["history"]._fetch_finfo = lambda symbol, a, b: finfo_rows(candles[:100])
    short = client.get("/api/forecast/ai/HOSE:TINY")  # mã khác: nến HOSE:TEST đã nằm trong cache của HistoryClient
    assert short.status_code == 503 and "ít nhất" in short.get_json()["error"]


def test_leg_sentences_read_like_the_chart():
    zones = [{"way": 1, "prox": 43059.0, "dist": 43059.0, "week": False, "kind": "đáy SMC"},
             {"way": -1, "prox": 47300.0, "dist": 47507.0, "week": True, "kind": "OB"}]
    price = lambda v: 47100.0 + 1000 * v  # noqa: E731
    side = {"act": "ngang giữ", "way": 0, "h0": 0, "h1": 3, "zone": 1, "why": [-2, -2, 0, 1, 0], "through": [], "capped": False}
    assert ai_forecast.leg_text(1, side, zones, price, 0, 26) == (
        "Nhịp 1: đi ngang 3 phiên ở cung OB (tuần) 47.300–47.507, rồi quay đầu (điểm −3: xu hướng SMC −2, vùng −2, thanh khoản +1).")
    run = {"act": "tự do", "way": -1, "h0": 22, "h1": 44.4, "v1": -9.1, "zone": None, "through": [0], "capped": True, "aim": ""}
    assert ai_forecast.leg_text(4, run, zones, price, 0, 26) == (
        "Nhịp 4: xuống một nhịp đẩy (không còn vùng phía trước), phá qua cầu đáy SMC 43.059: 38.000 sau khoảng 44 phiên"
        " (bị chặn ở mép vùng vận động 80% của mô phỏng) (quá tầm 26 phiên).")


def test_web_band_width_and_measures_match_the_backtest_script():
    """Web ghi tên dải và số đo bằng hằng số riêng (AI_K, AI_MEASURED): phải trùng script, đổi K mà quên đo lại là lệch."""
    import re
    from pathlib import Path

    mp = ai_forecast.backtest()
    js = (Path(__file__).resolve().parent.parent / "app/static/js/indicators/ichimoku-forecast.js").read_text(encoding="utf-8")
    assert float(re.search(r"const AI_K = ([\d.]+);", js).group(1)) == mp.AI_SIGMA_K
    rows = re.search(r"const AI_MEASURED = \{(.*?)\};", js).group(1)
    measured = {int(h): int(last) for h, last in re.findall(r"(\d+): \[[^\]]*?, (\d+)\]", rows)}
    assert measured == mp.AI_BAND_IN and sorted(mp.AI_BAND_IN) == list(mp.CURVES)
    # Mũi tên trắng (trang backtest và web) chỉ vẽ loại đã đo đúng từ TRUST_MIN: học máy tin cao hiện đạt trên cả hai giai đoạn
    assert min(mp.ML_RIGHT.values()) >= mp.TRUST_MIN == 60 and (mp.TRUST_BARS, mp.TRUST_ATR) == (10, 1)
    assert int(re.search(r"const TRUST_MIN = (\d+);", js).group(1)) == mp.TRUST_MIN  # web vẽ cùng luật (trustShapes)
