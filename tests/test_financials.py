"""Test phần tính của tab Tài chính và báo cáo doanh nghiệp (services/financials.py): số tính tay, không gọi mạng."""

import json
from pathlib import Path

import pytest

from app.services import financials as fin

FIXTURE = Path(__file__).parent / "fixtures" / "company_report_pnj.json"


def test_plain_text_and_period_labels():
    assert fin.plain("Lưu chuyển  tiền Đầu tư") == "luu chuyen tien dau tu"
    assert fin.period_label("2026-09-30") == "Q3/2026"
    assert fin.period_label("2026-12-31", annual=True) == "2026"


def test_build_tables_picks_the_filled_template_and_drops_empty_lines():
    models = [
        {"kind": "INCOME", "model": 101, "item": 21001, "name": "Doanh thu thuần", "level": 1, "order": 1, "form": "BANK"},
        {"kind": "INCOME", "model": 111, "item": 21001, "name": "Doanh thu thuần", "level": 1, "order": 1, "form": "NON_FINANCE"},
        {"kind": "INCOME", "model": 111, "item": 23000, "name": "LNST cổ đông mẹ", "level": 1, "order": 2, "form": "NON_FINANCE"},
        {"kind": "INCOME", "model": 111, "item": 99999, "name": "Dòng trống", "level": 2, "order": 3, "form": "NON_FINANCE"},
    ]
    rows = [{"model": 111, "item": 21001, "date": d, "value": v} for d, v in (("2026-06-30", 100.0), ("2026-09-30", 120.0))]
    rows += [{"model": 111, "item": 23000, "date": "2026-09-30", "value": 12.0}, {"model": 101, "item": 21001, "date": "2025-01-01", "value": 1.0}]
    t = fin.build_tables(models, rows, ["2026-06-30", "2026-09-30"])
    assert t["form"] == "NON_FINANCE" and t["kinds"]["INCOME"]["model"] == 111
    assert [ln["item"] for ln in t["kinds"]["INCOME"]["lines"]] == [21001, 23000]
    assert t["kinds"]["INCOME"]["lines"][1]["values"] == [None, 12.0]


def test_trailing_sum_average_balance_and_growth():
    xs = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert fin.ttm(xs, 3) == 10.0 and fin.ttm(xs, 2) is None and fin.ttm([1.0, None, 1.0, 1.0], 3) is None
    assert fin.avg_balance(xs, 4) == 3.0  # (đầu kỳ 1 + cuối kỳ 5) / 2
    assert fin.avg_balance(xs, 2) == 3.0  # thiếu đầu kỳ: lấy cuối kỳ
    assert fin.growth(120, 100) == pytest.approx(20) and fin.growth(10, -5) is None and fin.growth(None, 5) is None


def quarters(n=9, **over):
    """Chuỗi quý giả: doanh thu 1.000, lãi gộp 200, LNST 100 mỗi quý, vốn chủ 2.000, tài sản 4.000."""
    k = {key: [None] * n for key in fin.KEYS}
    base = {"revenue": 1000.0, "cogs": -800.0, "gross": 200.0, "selling": -50.0, "admin": -30.0, "pretax": 125.0, "net": 100.0,
            "parent": 100.0, "assets": 4000.0, "equity": 2000.0, "minority": 0.0, "current_assets": 3000.0, "current_liab": 1500.0,
            "st_debt": 500.0, "lt_debt": 300.0, "cfo": 120.0, "interest": -25.0, "charter": 1000.0, "receivables": 100.0,
            "inventory": 400.0}
    for key, v in base.items():
        k[key] = [v] * n
    k.update(over)
    k["equity_parent"] = [e - (m or 0) for e, m in zip(k["equity"], k["minority"])]
    k["debt"] = [a + b for a, b in zip(k["st_debt"], k["lt_debt"])]
    return k


def test_ratios_from_hand_numbers():
    r = fin.ratio_series(quarters(), 9)
    assert r["gross_margin"][8] == pytest.approx(20)
    assert r["roe"][8] == pytest.approx(400 / 2000 * 100)  # LNST mẹ 4 quý 400 / vốn chủ mẹ bình quân 2.000
    assert r["roa"][8] == pytest.approx(10)
    assert r["debt_equity"][8] == pytest.approx(0.4) and r["current_ratio"][8] == pytest.approx(2)
    assert r["cfo_net"][8] == pytest.approx(1.2)
    assert r["interest_cover"][8] == pytest.approx(100 / (500 + 100) * 100)  # lãi vay 100 / EBIT (LNTT 500 + lãi vay 100)
    assert r["op_share"][8] == pytest.approx((800 - 200 - 120) / 500 * 100)
    assert r["revenue_yoy"][8] == pytest.approx(0) and r["revenue_yoy"][3] is None


def test_f_score_counts_known_tests_only():
    k = quarters(revenue=[1000.0] * 4 + [1200.0] * 5, gross=[200.0] * 4 + [300.0] * 5, net=[100.0] * 4 + [150.0] * 5,
                 cfo=[120.0] * 4 + [200.0] * 5, charter=[1000.0] * 5 + [1100.0] * 4)
    fs = fin.f_score(k, 8)
    names = {x["name"]: x["ok"] for x in fs["items"]}
    assert names["ROA cao hơn cùng kỳ"] and names["Biên lợi nhuận gộp tăng"] and names["Vòng quay tài sản tăng"]
    assert names["Không phát hành thêm cổ phiếu"] is False  # vốn điều lệ tăng 10%
    assert fs["max"] == 9 and fs["score"] == 7  # thanh toán hiện hành không đổi: không tăng
    assert fin.f_score(k, 5) is None  # chưa đủ 8 quý


def test_percentile_and_axis_scores():
    assert fin.percentile_of(3, [1, 2, 3, 4]) == pytest.approx(0.625)
    assert fin.percentile_of(None, [1]) is None
    ctx = {"form": "NON_FINANCE", "pe": 10.0, "pe_hist": [5.0, 15.0], "pb": 1.0, "pb_hist": [], "peer_pe": 10.0,
           "roe": 25.0, "peer_roes": [], "roa": 6.0, "peer_roas": [], "fscore": {"score": 6, "max": 9},
           "debt_equity": 0.75, "current_ratio": 2.0, "cfo_net": 0.5, "rs_pct": 0.8, "cmf_pct": 0.5, "value_pct": None}
    s = fin.axis_scores(ctx)
    assert s["valuation"] == 5.0  # giữa dải lịch sử (5,0) và bằng trung vị ngành (10 × (1,5 − 1) = 5,0)
    assert s["efficiency"] == 7.5  # ROE 25% -> 10, ROA 6% -> 5 (thang tuyệt đối khi nhóm ít mã)
    assert s["health"] == pytest.approx(round((6 / 9 * 10 + 5 + 10 + 5) / 4, 1))
    assert s["rs"] == 8.0 and s["flow"] == 5.0
    assert s["total"] == pytest.approx(round((5 + 7.5 + s["health"] + 8 + 5) / 5, 1), abs=0.051)


def test_view_levels_follow_ptcb_thresholds():
    assert fin.view_of([1, 1, 0], [1, 1, 1], False, 0)[0] == "Tích cực"  # 67%
    assert fin.view_of([1, 0, 0], [1, 1, 1], False, 0)[0] == "Tích cực thận trọng"  # 33%
    assert fin.view_of([1, -1, 0], [1, 1, 1], False, 0)[0] == "Trung lập – theo dõi"
    assert fin.view_of([1, 1, 1], [1, 1, 1], True, 0)[0] == "Thận trọng – chưa nên giải ngân"  # động cơ đỏ: bất kể điểm
    assert fin.view_of([1, 1, 1], [1, 1, 1], False, 1)[0] == "Thận trọng – chưa nên giải ngân"
    assert fin.view_of([-1, -1, 0], [1, 1, 1], False, 0)[0] == "Tiêu cực – tránh"
    assert fin.view_of([1], [1], False, 2)[0] == "Tiêu cực – tránh"


def test_market_strength_needs_a_year_and_liquidity():
    n = 260
    t = [86400 * i for i in range(n)]
    c = [100.0 + i for i in range(n)]
    tails = {"UP": (t, c, [x * 1.01 for x in c], [x * 0.99 for x in c], c, [1e8] * n),
             "THIN": (t, c, c, c, c, [1.0] * n), "NEW": (t[:100], c[:100], c[:100], c[:100], c[:100], [1e8] * 100)}
    out = fin.market_strength(tails, t[-1])
    assert set(out) == {"UP"}
    rs, cmf, trend = out["UP"]
    assert rs > 0 and cmf == pytest.approx(0, abs=1e-9) and trend > 1  # đóng cửa giữa biên độ: CMF 0


def test_screen_on_real_quarters_gives_three_frames():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    q = data["quarters"]
    i = len(q["labels"]) - 1
    out = fin.screen(q["key"], q["ratios"], i, data["ctx"])
    assert out["rows"] and all(r["mark"] in ("good", "flat", "bad", "flag") for r in out["rows"])
    assert set(out["views"]) == {"short", "mid", "long"}
    for v in out["views"].values():
        assert v["view"] in fin.VIEWS
    assert all("." not in r["now"] or "," in r["now"] or r["now"].count(".") >= 1 for r in out["rows"] if r["now"])
