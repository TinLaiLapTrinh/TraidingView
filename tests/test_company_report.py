"""Test báo cáo doanh nghiệp (services/company_report.py), in PDF (services/pdf_render.py) và hai route tab Tài chính, xuất
báo cáo. Không gọi mạng, không chạy trình duyệt: dữ liệu mẫu là kết quả FinancialService.report của PNJ ngày 27/12/2026 đã
thu gọn (tests/fixtures/company_report_pnj.json), trình duyệt được thay bằng hàm giả."""

import json
import os
import re
import subprocess
from datetime import date
from pathlib import Path

import pytest

from app import create_app
from app.config import Config
from app.services import company_report as cr
from app.services import pdf_render

FIXTURE = Path(__file__).parent / "fixtures" / "company_report_pnj.json"


@pytest.fixture(scope="module")
def data():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_vietnamese_numbers():
    assert cr.vn(1234567.891, 2) == "1.234.567,89"
    assert cr.pct(12.345) == "12,3%"
    assert cr.pct(5, 1, True) == "+5,0%"
    assert cr.vn(None) in ("–", "—", "")


def test_ownership_donut_always_adds_up_to_100():
    holders = [{"name": "A", "pct": 30.5}, {"name": "B", "pct": 20}, {"name": "a ", "pct": 30.5},  # A hai vai trò
               {"name": "C", "pct": 0}, {"name": "D", "pct": 60}]  # D làm tổng vượt 100%: bỏ
    items = cr.donut_items(holders)
    assert items == [("A", 30.5), ("B", 20.0), ("Khác", 49.5)]
    assert round(sum(p for _, p in items), 2) == 100


def test_people_with_several_roles_become_one_row():
    rows = cr.merge_people([{"name": "Cao Thị A", "pct": 1.2, "role": "Chủ tịch"},
                            {"name": "cao thị a", "pct": 1.2, "role": "Cổ đông lớn"}, {"name": "B", "pct": 3.0, "role": ""}])
    assert [r["name"] for r in rows] == ["B", "Cao Thị A"]
    assert rows[1]["role"] == "Chủ tịch; Cổ đông lớn"


def test_scenario_multiples_anchor_history_and_peers():
    # TB 5 năm 15, độ lệch 3, trung vị ngành 9, hiện tại 4: cơ sở (15 + 9) / 2 = 12; tiêu cực min(12, 9, 4) = 4; tích cực 15.
    assert cr.scenario_multiples((15, 3, 10, 20), 9, 4) == {"bear": 4, "base": 12, "bull": 15}
    # Không có ngành: TB ± 1σ; tiêu cực không xuống dưới 10% TB.
    assert cr.scenario_multiples((15, 3, 10, 20), None, None) == {"bear": 12, "base": 15, "bull": 18}
    assert cr.scenario_multiples((10, 30, 1, 50), None, None)["bear"] == 1.0
    assert cr.scenario_multiples(None, 9, 4) is None


def test_valuation_weights_financial_forms_toward_book_value():
    hist = {"pe": [("d", 10.0)] * 130, "pb": [("d", 2.0)] * 130}
    ctx = {"hist": hist, "eps": 1000.0, "bvps": 10000.0, "price": 20000.0, "pe": 10.0, "pb": 2.0}
    bank = cr.valuation(ctx, "BANK")
    other = cr.valuation(ctx, "NON_FINANCE")
    assert bank["w_pe"] == 0.3 and other["w_pe"] == 0.5
    # Lịch sử phẳng (σ = 0), không có ngành: P/E 10 × 1.000 = 10.000; P/B 2 × 10.000 = 20.000.
    assert bank["base"] == pytest.approx(0.3 * 10000 + 0.7 * 20000)
    assert other["base"] == pytest.approx(15000) and other["gap"] == pytest.approx(-25)
    assert not other["warn"]
    lossy = cr.valuation({**ctx, "eps": -50.0}, "NON_FINANCE")
    assert lossy["w_pe"] == 0.0 and lossy["base"] == pytest.approx(20000)  # lỗ thì chỉ dùng P/B
    assert cr.valuation({**ctx, "hist": {"pe": [("d", 10.0)] * 50}}, "BANK") is None  # dưới 120 phiên lịch sử


def test_next_report_check_follows_quarter_end_plus_45_days():
    assert cr.next_check("2026-09-30") == ("Q4/2026", "14/02/2027")
    assert cr.next_check("2026-12-31") == ("Q1/2027", "15/05/2027")


def test_dividend_yield_counts_only_the_last_year():
    divs = [{"amount": 1000, "ex_date": "2026-06-01"}, {"amount": 500, "ex_date": "2025-01-01"}]
    assert cr.dividend_yield(divs, 20000, date(2026, 12, 27)) == pytest.approx(5.0)
    assert cr.dividend_yield(divs, None, date(2026, 12, 27)) is None


def test_file_name_uses_price_date(data):
    assert cr.file_name(data) == "PNJ_Phan_tich_co_ban_25122026"


def test_render_builds_all_slides_with_sources_and_disclaimer(data):
    html = cr.render(data)
    slides = html.count('<section class="slide')
    assert 10 <= slides <= 20  # skill ptcb: tối đa ~20 slide
    assert html.count("Nguồn:") >= slides - 2  # mỗi khối số liệu có dòng nguồn (bìa và trang cuối có thể không)
    assert "không phải lời khuyên đầu tư" in html.lower() or "không phải khuyến nghị" in html.lower()
    assert "PNJ" in html and "25/12/2026" in html
    for bad in ("None", "nan", "NaN", "undefined", "inf%"):
        assert not re.search(rf"[>\s(]{bad}[<\s%)]", html), f"có chữ {bad} lọt vào trang"
    # Biểu đồ tròn cổ đông cộng đủ 100%.
    assert "100%" in html


def test_find_browser_prefers_configured_path():
    assert pdf_render.find_browser("C:/x/chrome.exe", exists=lambda p: True) == "C:/x/chrome.exe"
    assert pdf_render.find_browser("C:/x/chrome.exe", exists=lambda p: False) is None
    found = pdf_render.find_browser(None, exists=lambda p: False, which=lambda n: "/usr/bin/" + n if n == "chromium" else None)
    assert found in (None, "/usr/bin/chromium")


def test_html_to_pdf_runs_headless_browser_and_reads_the_file():
    seen = {}

    def run(args, capture_output, timeout):
        seen["args"] = args
        out = next(a.split("=", 1)[1] for a in args if a.startswith("--print-to-pdf="))
        with open(out, "wb") as f:
            f.write(b"%PDF-1.4 fake")
        return subprocess.CompletedProcess(args, 0)

    pdf = pdf_render.html_to_pdf("<html></html>", run=run, find=lambda b: "chrome.exe")
    assert pdf == b"%PDF-1.4 fake"
    assert "--headless=new" in seen["args"] and any(a.startswith("--user-data-dir=") for a in seen["args"])
    folder = os.path.dirname(next(a.split("=", 1)[1] for a in seen["args"] if a.startswith("--print-to-pdf=")))
    assert not os.path.exists(folder), "thư mục tạm phải được xóa"


def test_html_to_pdf_errors_are_pdf_errors():
    with pytest.raises(pdf_render.PdfError, match="không tìm thấy Chrome"):
        pdf_render.html_to_pdf("x", find=lambda b: None)
    with pytest.raises(pdf_render.PdfError, match="không tạo được PDF"):
        pdf_render.html_to_pdf("x", run=lambda *a, **k: subprocess.CompletedProcess(a, 1), find=lambda b: "chrome.exe")

    def slow(*a, **k):
        raise subprocess.TimeoutExpired("chrome", 1)
    with pytest.raises(pdf_render.PdfError, match="quá"):
        pdf_render.html_to_pdf("x", run=slow, find=lambda b: "chrome.exe")


class FakeFinancials:
    def __init__(self, report, panel=None):
        self._report, self._panel = report, panel

    def report(self, ticker):
        if ticker != "HOSE:PNJ":
            raise LookupError(f"{ticker} chưa có báo cáo tài chính")
        return self._report

    def panel(self, ticker, annual=False):
        if ticker != "HOSE:PNJ":
            raise LookupError(f"{ticker} chưa có báo cáo tài chính")
        return {**self._panel, "annual": annual}


@pytest.fixture
def client(tmp_path, data):
    cfg = type("TestConfig", (Config,), {"DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "t.db"), "VPS_ENABLED": False,
                                         "DNSE_API_KEY": "", "TESTING": True, "BROWSER_PATH": ""})
    app = create_app(cfg)
    app.extensions["financials"] = FakeFinancials(data, {"ticker": "HOSE:PNJ", "periods": []})
    return app.test_client()


def test_financials_panel_route(client):
    body = client.get("/api/panel/financials/hose:pnj?period=year").get_json()
    assert body["ticker"] == "HOSE:PNJ" and body["annual"] is True
    assert client.get("/api/panel/financials/HOSE:PNJ?period=month").status_code == 400
    assert client.get("/api/panel/financials/HOSE:E1VFVN30").status_code == 404
    assert client.get("/api/panel/financials/NASDAQ:AAPL").status_code == 400


def test_company_report_route_downloads_pdf_with_file_name(client, monkeypatch):
    monkeypatch.setattr(pdf_render, "html_to_pdf", lambda html, browser=None: b"%PDF-1.4 fake")
    res = client.get("/api/report/company/HOSE:PNJ")
    assert res.status_code == 200 and res.mimetype == "application/pdf"
    assert res.headers["Content-Disposition"] == 'attachment; filename="PNJ_Phan_tich_co_ban_25122026.pdf"'
    html = client.get("/api/report/company/HOSE:PNJ?format=html")
    assert html.mimetype == "text/html" and b"<section class=\"slide" in html.data
    assert client.get("/api/report/company/HOSE:XXX").status_code == 404


def test_company_report_without_browser_offers_html(client, monkeypatch):
    def no_browser(html, browser=None):
        raise pdf_render.PdfError("Chưa in được PDF: không tìm thấy Chrome hoặc Edge trên máy")
    monkeypatch.setattr(pdf_render, "html_to_pdf", no_browser)
    res = client.get("/api/report/company/HOSE:PNJ")
    assert res.status_code == 503
    assert res.get_json()["html"] == "/api/report/company/HOSE:PNJ?format=html"
