"""Test phép tính thuần của phần tiền, NAV, rủi ro, hiệu suất trang Quản lý danh mục (services/portfolio_risk.py).

Người dùng chốt 28/12/2026 theo ảnh mẫu bảng PMS/RMS. Số kỳ vọng tính tay, giá và tiền là đồng."""

import math
import statistics
from datetime import date, datetime

import pytest

from app.services import portfolio_risk as risk
from app.services import portfolio_rules as R

LIMITS = dict(R.LIMIT_DEFAULTS)  # 4% mỗi lệnh, Heat 10%, một mã 20%, một ngành 20%


# ---------- Tiểu khoản ----------

def test_stop_risk_is_never_negative_and_needs_stop():
    assert risk.stop_risk(20_000, 18_000, 1000) == 2_000_000
    assert risk.stop_risk(17_000, 18_000, 1000) == 0  # đã thủng cắt lỗ: không còn "rủi ro tới cắt lỗ"
    assert risk.stop_risk(20_000, None, 1000) is None
    assert risk.stop_risk(None, 18_000, 1000) is None


def test_margin_buying_power_uses_initial_margin():
    rows = [{"qty": 1000, "value": 20_000_000, "pnl": 1_000_000, "risk": 2_000_000, "stop_loss": 18_000}]
    v = risk.account_view(R.ACCOUNT_MARGIN, 30_000_000, 10_000_000, rows)
    # NAV = 30 + 20 − 10 = 40tr; sức mua = 40 ÷ 50% − 20 = 60tr; Heat = 2 ÷ 40 = 5%
    assert (v["nav"], v["buying_power"], v["heat_pct"], v["debt"]) == (40_000_000, 60_000_000, 5.0, 10_000_000)
    n = risk.account_view(R.ACCOUNT_NORMAL, None, 99, [])
    assert (n["nav"], n["buying_power"], n["debt"], n["cash_missing"]) == (0, 0, None, True)
    total = risk.merge_views([v, n])
    assert total["nav"] == 40_000_000 and total["heat_pct"] == 5.0 and total["cash_missing"] is False


def test_annotate_sums_symbol_across_accounts_for_cap():
    rows = [{"symbol": "FPT", "value": 15_000_000, "risk": None}, {"symbol": "FPT", "value": 10_000_000, "risk": 1_000_000},
            {"symbol": "HPG", "value": 5_000_000, "risk": None}]
    out = risk.annotate(rows, 100_000_000, LIMITS)
    assert [r["weight_pct"] for r in out] == [15.0, 10.0, 5.0]
    assert [r["symbol_pct"] for r in out] == [25.0, 25.0, 5.0] and [r["over_cap"] for r in out] == [True, True, False]
    assert out[1]["risk_pct"] == 1.0
    assert risk.annotate(rows, 0, LIMITS)[0]["weight_pct"] is None  # NAV không dương: không chia


def test_sector_table_and_warnings():
    rows = [{"symbol": "FPT", "sector": "CNTT", "value": 25_000_000, "qty": 1, "stop_loss": None, "symbol_pct": 25.0,
             "over_cap": True},
            {"symbol": "XYZ", "sector": None, "value": 30_000_000, "qty": 1, "stop_loss": 1, "symbol_pct": 30, "over_cap": True}]
    sectors = risk.sector_table(rows, 100_000_000, LIMITS)
    assert [(s["name"], s["pct"], s["over"]) for s in sectors] == [("Chưa phân ngành", 30.0, False), ("CNTT", 25.0, True)]
    total = {"cash_missing": False, "nav": 100_000_000, "heat_pct": 12.5}
    w = risk.warnings(total, rows, sectors, LIMITS)
    assert w == ["Heat 12,5% vượt trần 10,0% NAV",
                 "1 mã chưa đặt giá cắt lỗ (FPT): Heat chưa tính phần này",
                 "XYZ: chiếm 30,0% NAV, vượt trần một mã 20,0%",
                 "FPT: chiếm 25,0% NAV, vượt trần một mã 20,0%",
                 "Ngành CNTT: chiếm 25,0% NAV, vượt trần một ngành 20,0%"]


def test_warning_adds_decimals_when_rounding_hits_the_cap():
    # 20,04% làm tròn 1 chữ số là 20,0%: phải hiện 20,04% cho khỏi đọc thành "20,0% vượt trần 20,0%" (thấy trên trang thử 28/12/2026)
    rows = [{"symbol": "VCB", "sector": "Ngân hàng", "value": 20_040_000, "qty": 1, "stop_loss": 1, "symbol_pct": 20.04,
             "over_cap": True}]
    sectors = risk.sector_table(rows, 100_000_000, LIMITS)
    w = risk.warnings({"cash_missing": False, "nav": 100_000_000, "heat_pct": 10.004}, rows, sectors, LIMITS)
    assert w == ["Heat 10,004% vượt trần 10,0% NAV",
                 "VCB: chiếm 20,04% NAV, vượt trần một mã 20,0%",
                 "Ngành Ngân hàng: chiếm 20,04% NAV, vượt trần một ngành 20,0%"]


# ---------- Chế độ thị trường, định cỡ ----------

@pytest.mark.parametrize("level, code, risk_pct, lock", [
    ("thung_ho_tro", "phong_thu", 0.0, True), ("chu_y", "than_trong", 2.0, False),
    ("giu", "binh_thuong", 4.0, False), ("vuot_dinh", "binh_thuong", 4.0, False)])
def test_regime_from_vnindex_level(level, code, risk_pct, lock):
    reg = risk.regime({"level": level, "level_name": "x", "summary": "y"}, LIMITS)
    assert (reg["code"], reg["risk_pct"], reg["lock_buy"]) == (code, risk_pct, lock)


def test_regime_unknown_keeps_base_risk_and_says_why():
    reg = risk.regime({"level": None, "summary": "Chưa đủ nến"}, LIMITS)
    assert reg["code"] is None and reg["risk_pct"] == 4.0 and "Chưa đủ nến" in reg["reason"]
    assert "hết giờ" in risk.regime(None, LIMITS, error="hết giờ")["reason"]


def test_sizing_takes_smallest_limit_rounded_to_lot():
    reg = risk.regime({"level": "chu_y", "level_name": "Chú ý", "summary": "s"}, LIMITS)  # Thận trọng: 2%
    out = risk.sizing(100_000_000, 50_000_000, 25_000, 23_500, LIMITS, reg, 9_000_000, 0)
    # rủi ro 2tr ÷ 1.500 = 1.333 -> 1.300; Heat còn 1tr ÷ 1.500 = 666 -> 600; trần mã 20tr ÷ 25.000 = 800; sức mua 2.000
    assert {c["code"]: c["qty"] for c in out["checks"]} == {"risk": 1300, "heat": 600, "symbol": 800, "power": 2000}
    assert out["qty"] == 600 and out["binding"] == "heat"
    no_stop = risk.sizing(100_000_000, 50_000_000, 25_000, None, LIMITS, reg, 0, 0)
    assert [c["code"] for c in no_stop["checks"]] == ["symbol", "power"] and any("cắt lỗ" in n for n in no_stop["notes"])
    with pytest.raises(ValueError):
        risk.sizing(100_000_000, 0, 25_000, 25_000, LIMITS, reg, 0, 0)
    assert risk.sizing(0, 0, 25_000, 24_000, LIMITS, reg, 0, 0)["qty"] == 0


# ---------- T+2.5 ----------

def test_settle_day_skips_weekend():
    assert risk.settle_day(date(2026, 12, 21)) == date(2026, 12, 23)  # thứ Hai -> thứ Tư
    assert risk.settle_day(date(2026, 12, 24)) == date(2026, 12, 28)  # thứ Năm -> thứ Hai
    assert risk.settle_day(date(2026, 12, 25)) == date(2026, 12, 29)  # thứ Sáu -> thứ Ba


def test_available_qty_turns_at_afternoon_session():
    buys = [(date(2026, 12, 21), 300), (date(2026, 12, 23), 200)]
    assert risk.available_qty(1000, buys, datetime(2026, 12, 23, 12, 59))[0] == 500
    qty, lots = risk.available_qty(1000, buys, datetime(2026, 12, 23, 13, 0))
    assert qty == 800 and lots == [{"date": "2026-12-23", "qty": 200, "ready": "25/12/2026 13:00"}]
    assert risk.available_qty(100, buys, datetime(2026, 12, 23, 9))[0] == 0  # KL sửa tay nhỏ hơn lô chờ: không âm
    assert risk.sellable_on(1000, buys, date(2026, 12, 23)) == 800  # bán trong ngày về: phiên chiều


# ---------- Sổ lệnh ----------

def test_buy_sell_and_undo_round_trip():
    qty, avg = risk.apply_buy(0, None, 1000, 20_000, 30_000)
    assert (qty, avg) == (1000, 20_030)
    qty, avg = risk.apply_buy(qty, avg, 1000, 19_000, 0)
    assert (qty, avg) == (2000, 19_515)
    assert risk.apply_buy(500, None, 100, 10_000, 0) == (600, None)  # giá vốn cũ chưa nhập: không đoán
    left, pnl = risk.apply_sell(2000, 19_515, 500, 21_000, 10_500)
    assert (left, pnl) == (1500, 732_000)  # (21.000 − 19.515) × 500 − 10.500
    assert risk.undo_sell(left, 19_515, 500, 19_515) == (2000, 19_515)
    assert risk.undo_buy(2000, 19_515, 1000, 19_000, 0) == (1000, 20_030)
    with pytest.raises(ValueError):
        risk.apply_sell(100, 1, 200, 1, 0)
    with pytest.raises(ValueError):
        risk.undo_buy(100, 1, 200, 1, 0)


def test_cash_move_normal_and_margin():
    assert risk.cash_move(R.ACCOUNT_NORMAL, 10_000_000, None, -4_000_000) == (-4_000_000, None)
    with pytest.raises(ValueError):
        risk.cash_move(R.ACCOUNT_NORMAL, 1_000_000, None, -4_000_000)
    assert risk.cash_move(R.ACCOUNT_NORMAL, None, None, -4_000_000) == (None, None)  # chưa nhập tiền: không đụng
    assert risk.cash_move(R.ACCOUNT_MARGIN, 1_000_000, 0, -4_000_000) == (-1_000_000, 3_000_000)  # thiếu 3tr thành nợ
    assert risk.cash_move(R.ACCOUNT_MARGIN, 0, 3_000_000, 5_000_000) == (2_000_000, -3_000_000)  # bán: trả nợ trước
    assert risk.cash_move(R.ACCOUNT_MARGIN, 0, 0, 5_000_000) == (5_000_000, None)


# ---------- Hiệu suất ----------

def snap(day, nav, flow=0, complete=True):
    return {"day": day, "nav": nav, "flow": flow, "complete": complete}


def test_combine_excludes_flows_and_new_clients():
    d1, d2, d3 = date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)
    points = risk.combine({
        1: [snap(d1, 100), snap(d2, 110), snap(d3, 160, flow=50)],  # +10%, rồi nạp 50: 0%
        2: [snap(d2, 1000), snap(d3, 1100)],                        # khách mới từ d2: không tính là lãi ngày d2
    })
    assert [p["nav"] for p in points] == [100, 1110, 1260]
    assert points[0]["ret"] is None and points[1]["ret"] == pytest.approx(0.10)
    assert points[2]["ret"] == pytest.approx((110 + 1100) / (110 + 1000) - 1)
    bad = risk.combine({1: [snap(d1, 100), snap(d2, 50, complete=False), snap(d3, 120)]})
    assert bad[1]["ret"] is None and bad[2]["ret"] is None  # phiên thiếu giá: không tính lợi nhuận hai phiên kề


def test_performance_metrics_by_hand():
    days = [date(2026, 11, 2 + i) for i in range(25)]
    rets = [0.01 if i % 2 else -0.005 for i in range(24)]  # 24 phiên lợi nhuận, xen kẽ +1% và −0,5%
    navs = [100.0]
    for r in rets:
        navs.append(navs[-1] * (1 + r))
    points = risk.combine({1: [snap(d, n) for d, n in zip(days, navs)]})
    closes = {d: 1000 + i for i, d in enumerate(days)}
    perf = risk.performance(points, closes, [300, -100, 200, -100], {"cash": 25, "stock": 75})
    m = perf["metrics"]
    mean, sd = statistics.mean(rets), statistics.stdev(rets)
    down = math.sqrt(sum(min(r, 0) ** 2 for r in rets) / len(rets))
    assert m["sharpe"] == pytest.approx(round(mean / sd * math.sqrt(252), 2))
    assert m["sortino"] == pytest.approx(round(mean / down * math.sqrt(252), 2))
    assert m["max_drawdown"] == pytest.approx(-0.5)
    assert m["return_pct"] == pytest.approx(round((navs[-1] / 100 - 1) * 100, 2))
    assert m["alpha"] == pytest.approx(m["return_pct"] - (1024 / 1000 - 1) * 100, abs=0.01)
    assert (m["winrate"], m["profit_factor"], m["trades"]) == (50.0, 2.5, 4)  # 500 lãi ÷ 200 lỗ
    assert m["allocation"] == {"cash_pct": 25.0, "stock_pct": 75.0}
    assert m["hwm"] == round(max(navs))
    nov = perf["monthly"][0]
    assert nov["year"] == 2026 and nov["months"][10] == pytest.approx(round((navs[-1] / 100 - 1) * 100, 2))
    assert nov["months"][0] is None and nov["ytd"] == nov["months"][10]


def test_performance_needs_enough_returns_and_reports_missing_index():
    points = risk.combine({1: [snap(date(2026, 12, 1), 100), snap(date(2026, 12, 2), 101)]})
    perf = risk.performance(points, None, [], None)
    assert perf["metrics"]["sharpe"] is None and perf["metrics"]["alpha"] is None
    assert any("Sharpe" in n for n in perf["notes"]) and any("VNINDEX" in n for n in perf["notes"])
    assert perf["series"][1]["vni"] is None
    empty = risk.performance([], None, [], None)
    assert empty["series"] == [] and empty["metrics"]["hwm"] is None and empty["notes"] == []
