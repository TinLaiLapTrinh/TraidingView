"""Test phép tính thuần của trang Quản lý danh mục (services/portfolio.py, quy tắc ở services/portfolio_rules.py).

Thiết kế người dùng chốt 26/12/2026: mức tín hiệu xét từ trên xuống Thủng cắt lỗ > Thủng hỗ trợ > Chú ý > Vượt đỉnh > Giữ.
Nến tự dựng, không database, không mạng.
"""

from datetime import datetime, timezone

import pytest

from app.services import portfolio as pf
from app.services import portfolio_rules as R

DAY = 86400
T0 = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())


def mk(closes, spread=60):
    """Nến ngày liên tiếp từ 01/01/2026, cao = đóng cửa + spread, thấp = đóng cửa − spread (đồng)."""
    return [{"time": T0 + i * DAY, "high": c + spread, "low": c - spread, "close": c} for i, c in enumerate(closes)]


def uptrend(n=200, start=10_000, step=50):
    return [start + step * i for i in range(n)]


def vn_day(i):
    return datetime.fromtimestamp(T0 + i * DAY, timezone.utc).strftime("%d/%m/%Y")


def test_levels_order_and_names():
    assert [code for code, _, _ in R.LEVELS] == ["cat_lo", "thung_ho_tro", "chu_y", "vuot_dinh", "giu"]
    assert R.LEVEL_NAMES["cat_lo"] == "Thủng cắt lỗ"


def test_steady_uptrend_is_hold_with_nearest_support():
    t = pf.technical(mk(uptrend()))
    assert t["level"] == R.LEVEL_HOLD and t["level_name"] == "Giữ"
    assert all(x["held"] for x in t["supports"])
    assert t["nearest_support"]["code"] == "supertrend" or t["nearest_support"]["value"] < t["close"]
    assert t["summary"].startswith("Giữ: hỗ trợ gần nhất")
    assert t["breakout"] is None and t["watch"] == [] and t["missing"] == []
    assert t["date"] == "2026-07-19" and t["close"] == 10_000 + 50 * 199


def test_drop_below_kijun_and_supertrend_is_broken_with_dates():
    closes = uptrend()
    closes.append(closes[-1] - 600)  # rơi 600 đồng: dưới Kijun 17, SuperTrend đảo giảm, vẫn trên đáy cũ và hai dao găm
    t = pf.technical(mk(closes))
    assert t["level"] == R.LEVEL_BROKEN
    broken = {x["code"]: x for x in t["supports"] if x["held"] is False}
    assert set(broken) == {"kijun", "supertrend"}
    assert broken["kijun"]["since"] == vn_day(200) and broken["kijun"]["sessions"] == 1
    assert t["summary"].startswith("Thủng Kijun 17")
    assert "SuperTrend 12, 2 đảo giảm" in t["summary"]
    assert "Mới thủng mốc ngắn hạn, giá còn trên hai dao găm" in t["notes"]


def test_broken_counts_sessions_below_support():
    closes = uptrend()
    closes += [closes[-1] - 600, closes[-1] - 650, closes[-1] - 700]
    t = pf.technical(mk(closes))
    kijun = next(x for x in t["supports"] if x["code"] == "kijun")
    assert kijun["held"] is False and kijun["sessions"] == 3 and kijun["since"] == vn_day(200)


def test_breakout_after_range_moves_support_up():
    closes = uptrend(150, 12_550, 50)  # tới 20.000
    closes += [20_000, 20_200] * 15  # đi ngang 30 phiên: đỉnh khung 20.300
    closes.append(21_000)
    t = pf.technical(mk(closes, spread=100))
    assert t["level"] == R.LEVEL_BREAKOUT
    assert t["breakout"]["level"] == 20_300 and t["breakout"]["date"] == vn_day(len(closes) - 1)
    assert "hỗ trợ dời lên 20.300" in t["summary"]


def test_breakout_expires_when_price_falls_back():
    closes = uptrend(150, 12_550, 50) + [20_000, 20_200] * 15 + [21_000, 20_250]
    assert pf.breakout_of(pf.series(mk(closes, spread=100)), len(closes) - 1) is None


def test_broken_support_has_no_filter_part():
    closes = uptrend() + [uptrend()[-1] - 600]
    t = pf.technical(mk(closes))
    assert t["level"] == R.LEVEL_BROKEN
    assert "filter" not in t and not any("bộ lọc" in x for x in t["notes"] + t["watch"])


def test_side_signals_seven_items_and_cross_detection():
    t = pf.technical(mk(uptrend()))
    assert [x["code"] for x in t["side"]] == ["ma10_20", "ma50_200", "tenkan_kijun", "rsi", "macd", "dmi", "aroon"]
    a = [1, 2, 3, 4, 3, 2]
    b = [2, 2, 2, 2, 3.5, 3.5]
    assert pf._last_cross(a, b, 5, 5) == (4, "xuong")
    assert pf._last_cross(a, b, 5, 1) is None


def test_missing_data_returns_reason_not_guess():
    empty = pf.technical([])
    assert empty["level"] is None and empty["summary"] == "Không có nến trong kho"
    short = pf.technical(mk([10_000] * 5))
    assert short["level"] is None and short["close"] == 10_000
    assert short["summary"] == f"Chưa đủ nến (có 5, cần {R.MIN_SESSIONS} phiên)"
    young = pf.technical(mk(uptrend(60)))  # chưa đủ cho dao găm 65, 129 và MA200
    assert young["level"] is not None
    assert any("Dao găm 129" in m for m in young["missing"]) and any("MA50 / MA200" in m for m in young["missing"])


def test_position_view_stop_loss_overrides_signal():
    tech = pf.technical(mk(uptrend()))  # đóng cửa 19.950, Giữ
    v = pf.position_view({"qty": 1000, "avg_cost": 21_000, "stop_loss": 20_000, "take_profit": None}, tech)
    assert v["level"] == R.LEVEL_STOP and v["stop_hit"] is True
    assert v["summary"] == "Thủng cắt lỗ 20.000 (đóng cửa 19.950)"
    assert v["pnl"] == pytest.approx(-1_050_000) and v["pnl_pct"] == pytest.approx(-5)
    assert v["value"] == 19_950_000
    ok = pf.position_view({"qty": 1000, "avg_cost": 15_000, "stop_loss": 18_000, "take_profit": 19_000}, tech)
    assert ok["level"] == R.LEVEL_HOLD and ok["stop_hit"] is False
    assert ok["take_profit_hit"] is True and ok["notes"][0] == "Chạm giá chặn lãi 19.000"
    assert ok["stop_distance_pct"] == pytest.approx((18_000 / 19_950 - 1) * 100, abs=0.01)


def test_position_view_without_numbers():
    v = pf.position_view({"qty": None, "avg_cost": None, "stop_loss": None, "take_profit": None}, pf.technical([]))
    assert v["level"] is None and v["pnl"] is None and v["value"] is None and v["stop_hit"] is None


def test_aggregate_one_row_per_symbol_weighted_cost():
    tech = {"FPT": {"close": 110_000, "level": "giu", "level_name": "Giữ", "summary": "Giữ"},
            "HPG": {"close": 25_000, "level": "chu_y", "level_name": "Chú ý", "summary": "x"}}

    def row(cid, code, sym, qty, cost, stop_hit=False, take_hit=None):
        return {"client_id": cid, "client_code": code, "symbol": sym, "qty": qty, "avg_cost": cost,
                "view": {"level": "cat_lo" if stop_hit else tech[sym]["level"], "stop_hit": stop_hit, "take_profit_hit": take_hit}}

    rows = [row(2, "KH002", "FPT", 3000, 120_000, stop_hit=True), row(1, "KH001", "FPT", 1000, 100_000),
            row(1, "KH001", "HPG", 500, None)]
    out = pf.aggregate(rows, tech, {"FPT": "theo dõi"})
    assert [x["symbol"] for x in out] == ["FPT", "HPG"]
    fpt = out[0]
    assert fpt["client_count"] == 2 and fpt["qty"] == 4000
    assert fpt["avg_cost"] == pytest.approx(115_000)
    assert [c["code"] for c in fpt["clients"]] == ["KH001", "KH002"]
    assert fpt["stop_hits"] == ["KH002"] and fpt["note"] == "theo dõi"
    assert fpt["pnl_pct"] == pytest.approx((110_000 / 115_000 - 1) * 100, abs=0.01)
    assert out[1]["avg_cost"] is None and out[1]["pnl_pct"] is None and out[1]["value"] == 12_500_000
