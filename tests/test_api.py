"""Test API/trang với nguồn dữ liệu được thay bằng bản giả (không gọi mạng)."""

import re

import pytest

from app import create_app, db
from app.config import Config
from app.models import Symbol
from app.services.dnse import DnseError
from app.services.history import HistoryError
from app.services.tradingview import TradingViewClient, TradingViewError


class FakeTV:
    def __init__(self):
        self.calls = []

    def screener(self, **kwargs):
        self.calls.append(("screener", kwargs))
        return {"market": kwargs["market"], "total": 1, "page": kwargs["page"], "limit": kwargs["limit"], "items": []}

    def quotes(self, tickers):
        self.calls.append(("quotes", tickers))
        return [{"ticker": t} for t in tickers]

    def symbol(self, ticker):
        if ticker == "HOSE:NONE":
            return None
        if ticker == "HOSE:BOOM":
            raise TradingViewError("tradingview down")
        symbol = ticker.split(":")[1]
        return {"ticker": ticker, "symbol": symbol, "type": "index" if symbol == "VN30" else "stock"}

    def search(self, text):
        return [{"ticker": "HOSE:VNM", "symbol": "VNM"}]


@pytest.fixture
def client(tmp_path):
    # Luôn SQLite tạm, bất kể .env chọn DB nào: route /symbol/HNX:... đọc bảng symbols để chuyển mã đã sang HOSE,
    # nên dùng DB thật thì kết quả test đổi theo dữ liệu (28/12/2026 DB thật chuyển HNX:SHS sang HOSE, test hỏng).
    cfg = type("TestConfig", (Config,), {
        "DB_BACKEND": "sqlite",
        "SQLITE_PATH": str(tmp_path / "api.db"),
        "VPS_ENABLED": False,
        "DNSE_API_KEY": "",
    })
    app = create_app(cfg)
    with app.app_context():
        db.create_all()
    app.config["TESTING"] = True
    fake = FakeTV()
    app.extensions["tradingview"] = fake

    # Dùng HistoryClient thật, chỉ thay hai lớp gọi mạng. Giá nguồn tính theo nghìn đồng.
    fetches, finfo_fetches = [], []

    def fake_fetch(symbol, resolution, start, end):  # dchart: phút/giờ, chỉ số
        fetches.append((symbol, resolution, start, end))
        if symbol == "ERR":
            raise HistoryError("vndirect down")
        return {
            "s": "ok",
            "t": [1700006400, 1700000000],  # cố tình đảo thứ tự
            "o": [237.0, 230.5], "h": [240.0, 237.0], "l": [236.0, 229.0], "c": [239.0, 236.5],
            "v": [1000, 2000],
        }

    def fake_finfo(symbol, from_date, to_date):  # finfo: khung Ngày của cổ phiếu
        finfo_fetches.append(symbol)
        if symbol == "ERR":
            raise HistoryError("finfo down")
        return [
            {"date": "2013-01-02", "open": 7.4, "high": 7.7, "low": 7.4, "close": 7.6,
             "adOpen": 2.882, "adHigh": 2.998, "adLow": 2.882, "adClose": 2.959,
             "nmVolume": 2968240.0, "ptVolume": 0.0},
            {"date": "2013-01-03", "open": 7.5, "high": 7.6, "low": 7.3, "close": 7.3,
             "adOpen": 2.921, "adHigh": 2.959, "adLow": 2.843, "adClose": 2.843,
             "nmVolume": 3580690.0, "ptVolume": 1000.0},
        ]

    hourly_fetches = []

    def fake_hourly(kind, params):  # nến 1 giờ DNSE: mặc định lỗi; test nào cần thì đặt client.hourly
        hourly_fetches.append((kind, params))
        if c.hourly is None:
            raise DnseError("dnse down")
        return c.hourly

    app.extensions["dnse_chart"]._fetch = fake_hourly
    app.extensions["history"]._fetch = fake_fetch
    app.extensions["history"]._fetch_finfo = fake_finfo
    c = app.test_client()
    c.fake = fake
    c.fetches = fetches
    c.finfo_fetches = finfo_fetches
    c.hourly, c.hourly_fetches = None, hourly_fetches
    c.app = app
    return c


# ---------- Trang HTML ----------
def test_index_page_renders(client):
    assert client.get("/").status_code == 200


def active_tab(html):
    """Tên mục đang tô ở danh mục bên trái. Mỗi mục là biểu tượng SVG rồi <span class="tab-label">tên</span> (base.html)."""
    found = re.search(r'class="tab active">.*?class="tab-label">([^<]*)<', html, re.S)
    return found and found.group(1)


def test_pages_use_left_side_nav_with_toggle(client):
    # Các tab chức năng nằm trong danh mục bên trái, mở rộng bằng nút tròn trên mép cột; không còn dải tab ngang dưới thanh trên cùng.
    html = client.get("/bang-gia").get_data(as_text=True)
    assert 'id="nav-toggle"' in html and 'aria-controls="side-nav"' in html
    assert '<nav class="side-nav" id="side-nav"' in html
    assert active_tab(html) == "Bảng giá"
    assert 'class="tabs"' not in html
    # Bình thường chỉ hiện cột biểu tượng, nên mục nào cũng phải có biểu tượng lẫn tên (tên để rê chuột, trình đọc màn hình)
    nav = re.search(r'<nav class="side-nav".*?</nav>', html, re.S).group(0)
    items = re.findall(r'<a href="[^"]+" class="tab[^"]*">(.*?)</a>', nav, re.S)
    assert len(items) >= 10
    assert all('<svg class="tab-icon"' in item and 'class="tab-label">' in item for item in items)


def test_symbol_page_history_mode_for_vietnam_exchanges(client, monkeypatch):
    from app.services import store

    # Không đọc DB trong .env: ở đó SHS đã sang HOSE (28/12/2026) nên /symbol/HNX:SHS chuyển hướng (test_home kiểm phần đó).
    monkeypatch.setattr(store, "moved_tickers", lambda: {})
    for ticker in ("HOSE:VIC", "HNX:SHS", "UPCOM:HMS"):
        html = client.get(f"/symbol/{ticker}").get_data(as_text=True)
        assert 'id="hist-grid"' in html, ticker
        assert 'chartMode: "history"' in html
        assert "lightweight-charts" in html
        assert 'id="tv-chart"' not in html


def test_symbol_page_redirects_hnx_ticker_moved_to_hose(client):
    """Mã HNX đã sang HOSE (dòng HNX tắt, dòng HOSE bật): link cũ chuyển sang mã mới; mã HNX còn niêm yết vẫn mở trang."""
    with client.app.app_context():
        db.session.add_all([
            Symbol(ticker="HNX:SHS", symbol="SHS", exchange="HNX", type="stock", name="Chứng khoán SHS", active=False),
            Symbol(ticker="HOSE:SHS", symbol="SHS", exchange="HOSE", type="stock", name="Chứng khoán SHS", active=True),
            Symbol(ticker="HNX:PVS", symbol="PVS", exchange="HNX", type="stock", name="Dịch vụ PVS", active=True),
        ])
        db.session.commit()

    resp = client.get("/symbol/HNX:SHS")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/symbol/HOSE:SHS")
    assert client.get("/symbol/hnx:shs").headers["Location"].endswith("/symbol/HOSE:SHS")  # gõ chữ thường cũng chuyển

    resp = client.get("/symbol/HNX:PVS")
    assert resp.status_code == 200 and 'id="hist-grid"' in resp.get_data(as_text=True)


def test_static_urls_carry_the_file_version(client):
    """Sửa JS, CSS thì link đổi theo: trình duyệt không chạy lẫn file cũ trong bộ nhớ đệm với file mới."""
    import os
    import re

    html = client.get("/symbol/HOSE:VIC").get_data(as_text=True)
    m = re.search(r'src="/static/js/chart-indicators\.js\?v=(\d+)"', html)
    assert m, "thiếu ?v= trên link file tĩnh"
    path = os.path.join(client.application.static_folder, "js", "chart-indicators.js")
    assert int(m.group(1)) == int(os.stat(path).st_mtime)
    assert re.search(r'href="/static/css/style\.css\?v=\d+"', html)


def test_symbol_page_widget_mode_for_other_exchanges(client):
    html = client.get("/symbol/NASDAQ:AAPL").get_data(as_text=True)
    assert 'id="tv-chart"' in html
    assert 'chartMode: "widget"' in html
    assert 'id="hist-grid"' not in html


def test_symbol_page_link_mode_when_widget_blocked_and_no_history(client):
    client.app.config["HISTORY_EXCHANGES"] = set()
    html = client.get("/symbol/HOSE:VIC").get_data(as_text=True)
    assert 'id="tv-chart"' not in html and 'id="hist-grid"' not in html
    assert "tradingview.com/chart/?symbol=HOSE%3AVIC" in html
    assert 'chartMode: "link"' in html


def test_groups_page_lists_market_indexes(client):
    html = client.get("/nhom-nganh").get_data(as_text=True)
    assert 'href="/symbol/HOSE:VNMIDCAP"' in html and "VNMidcap · Mid cap" in html and "VN30 · Large cap" in html


def test_commodities_page_renders_with_its_tab(client):
    resp = client.get("/hang-hoa")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert active_tab(html) == "Hàng hóa"
    assert "js/commodities.js" in html
    assert "refreshInterval: 5 " in html  # làm mới 5 giây (commodities.REFRESH_SECONDS), không theo REFRESH_INTERVAL
    # Chú giải bốn màu chấm luôn thấy ở đầu trang (giá không phải mặt hàng nào cũng realtime)
    for text in ("Realtime", "Trễ 10 phút", "Trễ 15 phút", "Trễ lâu / mất kết nối"):
        assert text in html
    assert "css/commodities.css" in html


def test_symbol_page_hides_tradingview_link_for_indexes_it_lacks(client):
    html = client.get("/symbol/HNX:HNX30").get_data(as_text=True)
    assert "hidden>Mở trên TradingView" in html and '"HNX:HNX30"' in html  # window.APP.noTradingView
    assert "hidden>Mở trên TradingView" not in client.get("/symbol/HOSE:VN30").get_data(as_text=True)
    assert 'id="info-btn"' not in html  # bảng Thông số đã gộp vào thanh Thông tin


def test_symbol_page_rejects_bad_ticker(client):
    assert client.get("/symbol/<script>").status_code == 404


# ---------- API cơ bản ----------
def test_markets(client):
    data = client.get("/api/markets").get_json()
    assert any(m["id"] == "vietnam" for m in data["markets"])


def test_screener_passes_params_and_clamps_limit(client):
    res = client.get("/api/screener?market=america&sort=price&order=asc&page=2&limit=9999&q=aa")
    assert res.status_code == 200
    _, kw = client.fake.calls[-1]
    assert kw == {"market": "america", "sort": "price", "order": "asc", "page": 2, "limit": 100, "query": "aa"}


def test_screener_bad_int_is_400(client):
    res = client.get("/api/screener?page=abc")
    assert res.status_code == 400
    assert "error" in res.get_json()


def test_quotes_validates_tickers(client):
    ok = client.get("/api/quotes?symbols=hose:vnm,NASDAQ:AAPL")
    assert ok.get_json()["items"] == [{"ticker": "HOSE:VNM"}, {"ticker": "NASDAQ:AAPL"}]
    assert client.get("/api/quotes?symbols=VNM").status_code == 400


def test_symbol_not_found_and_upstream_error(client, monkeypatch):
    from app.services import store

    monkeypatch.setattr(store, "listing", lambda ticker: None)  # kho cũng không có (không đọc DB trong .env)
    assert client.get("/api/symbol/HOSE:NONE").status_code == 404
    res = client.get("/api/symbol/HOSE:BOOM")
    assert res.status_code == 502
    assert res.get_json()["error"] == "tradingview down"


def test_search_empty_query(client):
    assert client.get("/api/search?q=").get_json() == {"items": []}
    assert client.get("/api/search?q=vnm").get_json()["items"][0]["ticker"] == "HOSE:VNM"


def test_search_puts_vn_indexes_before_tradingview_results(client, monkeypatch):
    tv = TradingViewClient()
    found = [{"exchange": "KRX", "symbol": f"VN30{k}", "description": "x", "currency_code": "KRW"} for k in range(12)]
    monkeypatch.setattr(tv, "_request", lambda *a, **k: found)
    client.app.extensions["tradingview"] = tv
    tickers = lambda text: [it["ticker"] for it in client.get(f"/api/search?q={text}").get_json()["items"]]  # noqa: E731
    assert tickers("vnindex")[0] == "HOSE:VNINDEX"
    assert tickers("VN-Index")[0] == "HOSE:VNINDEX"
    assert tickers("vn30")[:2] == ["HOSE:VN30", "KRX:VN300"]
    assert len(tv.search("vn")) == 10  # TradingView vẫn đúng giới hạn
    assert tickers("fpt")[0] == "KRX:VN300"  # không khớp chỉ số nào: giữ nguyên thứ tự của TradingView


def test_search_puts_exact_vietnamese_symbol_first(monkeypatch):
    tv = TradingViewClient()
    found = [{"exchange": e, "symbol": s} for e, s in [("AMEX", "MWG"), ("BOATS", "MWG"), ("HOSE", "MWGX"), ("HOSE", "MWG")]]
    monkeypatch.setattr(tv, "_request", lambda *a, **k: found)
    assert [it["ticker"] for it in tv.search("mwg")] == ["HOSE:MWG", "AMEX:MWG", "BOATS:MWG", "HOSE:MWGX"]


def test_tradingview_finds_moved_vn_symbols_under_their_old_floor(monkeypatch):
    """28/12/2026: 299 mã HNX sang HOSE mà TradingView vẫn ghi HNX:SHS. Hỏi HOSE:SHS phải ra số của HNX:SHS, mang lại ticker
    và sàn đã hỏi; `listed_as` ghi mã TradingView thực sự trả. Hỏi lại một lần cho mọi mã thiếu, chỉ mã sàn Việt Nam."""
    tv = TradingViewClient(cache_ttl=0)
    known = {"HNX:SHS": ["SHS", "CK SHS", 18000.0], "HOSE:FPT": ["FPT", "FPT Corp", 95000.0], "NASDAQ:AAPL": ["AAPL", "Apple", 250.0]}
    asked = []

    def fake(method, url, json=None, **kw):
        asked.append(json["symbols"]["tickers"])
        return {"data": [{"s": t, "d": known[t]} for t in json["symbols"]["tickers"] if t in known]}

    monkeypatch.setattr(tv, "_request", fake)
    rows = tv.quotes(["HOSE:SHS", "HOSE:FPT", "HOSE:ZZZ", "NASDAQ:AAPL", "NASDAQ:NONE"])
    assert [(r["ticker"], r["price"]) for r in rows] == [("HOSE:FPT", 95000.0), ("NASDAQ:AAPL", 250.0), ("HOSE:SHS", 18000.0)]
    assert (rows[2]["exchange"], rows[2]["listed_as"]) == ("HOSE", "HNX:SHS")
    assert sorted(asked[1]) == ["HNX:SHS", "HNX:ZZZ", "UPCOM:SHS", "UPCOM:ZZZ"]  # mã nước ngoài không hỏi lại

    asked.clear()
    assert tv.symbol("HOSE:SHS")["listed_as"] == "HNX:SHS"
    assert tv.symbol("HOSE:ZZZ") is None
    assert tv.symbol("HOSE:FPT")["price"] == 95000.0 and tv.symbol("NASDAQ:NONE") is None
    assert len(asked) == 6  # SHS, ZZZ hỏi hai lần; FPT, NONE một lần


def test_unknown_api_route_returns_json_404(client):
    res = client.get("/api/nope")
    assert res.status_code == 404
    assert res.get_json()["error"]


# ---------- /api/history ----------
def test_history_intraday_is_scaled_to_full_vnd_and_sorted(client):
    data = client.get("/api/history/HOSE:VIC?resolution=5").get_json()
    assert data["ticker"] == "HOSE:VIC" and data["resolution"] == "5" and data["count"] == 2
    assert data["adjusted"] is True and data["adjustable"] is False
    first, second = data["candles"]
    assert first["time"] < second["time"]  # đã sắp xếp tăng dần
    assert first == {"time": 1700000000, "open": 230500.0, "high": 237000.0, "low": 229000.0, "close": 236500.0, "volume": 2000}
    assert client.fetches[-1][:2] == ("VIC", "5")  # nguồn nhận mã không có tiền tố sàn


def test_history_daily_defaults_to_adjusted_prices(client):
    data = client.get("/api/history/HOSE:SAM?resolution=D").get_json()
    assert data["adjusted"] is True and data["adjustable"] is True
    first, second = data["candles"]
    assert first["time"] == 1357084800  # 02/01/2013 00:00 UTC
    assert (first["close"], second["close"]) == (2959.0, 2843.0)
    assert client.fetches == []  # khung Ngày của cổ phiếu không đi qua dchart


def test_history_type_stock_skips_tradingview_lookup(client):
    # HOSE:BOOM làm FakeTV báo lỗi: có type=stock thì không hỏi TradingView, vẫn ra giá điều chỉnh
    data = client.get("/api/history/HOSE:BOOM?resolution=D&type=stock").get_json()
    assert data["adjusted"] is True and data["adjustable"] is True and data["candles"][0]["close"] == 2959.0
    assert client.get("/api/history/HOSE:BOOM?resolution=D").status_code == 502
    assert client.get("/api/history/HOSE:SAM?resolution=D&type=index").status_code == 400


def test_history_daily_raw_prices_with_adjust_0(client):
    data = client.get("/api/history/HOSE:SAM?resolution=D&adjust=0").get_json()
    assert data["adjusted"] is False and data["adjustable"] is True
    assert [c["close"] for c in data["candles"]] == [7600.0, 7300.0]
    assert [c["volume"] for c in data["candles"]] == [2968240, 3581690]  # chưa nhân hệ số, gồm thỏa thuận


def test_history_adjust_flag_is_ignored_for_intraday(client):
    data = client.get("/api/history/HOSE:SAM?resolution=60&adjust=0").get_json()
    assert data["adjusted"] is True and data["adjustable"] is False
    assert client.finfo_fetches == []


def test_history_hourly_comes_from_dnse(client):
    # Nến thật của VIC chiều 02/12/2026: giá mở cửa 238,4 (VNDirect ghi 237,4).
    client.hourly = {"t": [1796194800, 1796191200], "o": [237.1, 238.4], "h": [237.7, 238.4], "l": [236.6, 236.0],
                     "c": [237.7, 237.2], "v": [388100, 399900], "nextTime": 0}
    data = client.get("/api/history/HOSE:VIC?resolution=60").get_json()
    assert data["source"] == "DNSE" and data["adjusted"] is True and data["adjustable"] is False
    assert data["candles"][0] == {"time": 1796191200, "open": 238400.0, "high": 238400.0, "low": 236000.0, "close": 237200.0, "volume": 399900}
    kind, params = client.hourly_fetches[-1]
    assert (kind, params["symbol"], params["resolution"]) == ("stock", "VIC", "1H")
    assert round((params["to"] - params["from"]) / 86400) == 365 * 3
    assert client.fetches == []  # không gọi VNDirect


def test_history_hourly_index_keeps_points(client):
    client.hourly = {"t": [1796191200], "o": [1677.06], "h": [1680], "l": [1670.5], "c": [1675.18], "v": [None]}
    data = client.get("/api/history/HOSE:VN30?resolution=60&from=1000&to=2000").get_json()
    assert data["adjusted"] is False and data["candles"][0]["open"] == 1677.06 and data["candles"][0]["volume"] == 0
    kind, params = client.hourly_fetches[-1]
    assert kind == "index" and (params["from"], params["to"]) == (1000, 2000)


def test_history_hourly_falls_back_to_vndirect(client):
    for empty in (None, {"t": [], "o": [], "h": [], "l": [], "c": [], "v": []}):  # DNSE lỗi, hoặc không có mã
        client.hourly = empty
        client.fetches.clear()
        symbol = "VIC" if empty is None else "SAM"
        data = client.get(f"/api/history/HOSE:{symbol}?resolution=60").get_json()
        assert data["source"] == "VNDirect" and data["count"] == 2
        assert client.fetches[-1][:2] == (symbol, "60")
    assert client.get("/api/history/HOSE:VIC?resolution=60&from=2000&to=1000").status_code == 400


def test_history_index_keeps_original_scale_and_skips_finfo(client):
    data = client.get("/api/history/HOSE:VN30").get_json()  # DNSE lỗi (client.hourly = None): lùi về VNDirect và nói rõ
    assert data["candles"][0]["close"] == 236.5 and data["source"] == "VNDirect"
    assert data["adjusted"] is False and data["adjustable"] is False
    assert client.finfo_fetches == []


def test_history_index_daily_comes_from_dnse(client):
    # Nến ngày thật của VN30 (DNSE đặt 09:00 giờ VN = 02:00 UTC): 23/12/2026 và 24/12/2026.
    client.hourly = {"t": [1797991200, 1798077600], "o": [1708.27, 1689.24], "h": [1712.2, 1689.24], "l": [1690.61, 1661.39],
                     "c": [1700.28, 1661.39], "v": [221565760, 259290272]}
    data = client.get("/api/history/HOSE:VN30").get_json()
    assert data["source"] == "DNSE" and data["adjusted"] is False and data["adjustable"] is False
    assert data["candles"][1] == {"time": 1798070400, "open": 1689.24, "high": 1689.24, "low": 1661.39, "close": 1661.39, "volume": 259290272}
    kind, params = client.hourly_fetches[-1]
    assert (kind, params["symbol"], params["resolution"], params["from"]) == ("index", "VN30", "1D", 946684800)
    assert client.fetches == []  # không gọi VNDirect
    client.get("/api/history/HOSE:VIC")  # cổ phiếu khung Ngày vẫn lấy VNDirect
    assert client.hourly_fetches[-1][1]["symbol"] == "VN30"


def test_history_market_index_uses_vndirect_name_without_asking_tradingview(client):
    # FakeTV coi mọi mã khác VN30 là cổ phiếu: chỉ số trong danh sách không cần hỏi TradingView loại mã.
    data = client.get("/api/history/HOSE:VNMIDCAP").get_json()
    assert data["source"] == "VNDirect" and data["adjusted"] is False and data["adjustable"] is False
    assert data["candles"][-1]["close"] == 239.0  # điểm, không nhân 1000
    assert client.fetches[-1][:2] == ("VNMID", "D") and client.hourly_fetches == []  # DNSE không có VNMidcap: khỏi hỏi
    client.get("/api/history/HNX:HNX30?resolution=5")
    assert client.fetches[-1][:2] == ("HNX30", "5")


def test_history_vn100_daily_prepends_older_vndirect_candles(client):
    # DNSE chỉ có VN100 từ 27/08/2025: phần cũ hơn lấy VNDirect, `source` ghi ngày ghép.
    client.hourly = {"t": [1797991200, 1798077600], "o": [1600, 1590], "h": [1605, 1592], "l": [1590, 1580],
                     "c": [1595, 1583.1], "v": [1, 2]}
    data = client.get("/api/history/HOSE:VN100").get_json()
    assert data["source"] == "DNSE (trước 23/12/2026: VNDirect)"
    assert [c["time"] for c in data["candles"]] == [1700000000, 1700006400, 1797984000, 1798070400]
    assert client.fetches[-1][:2] == ("VN100", "D")
    client.fetches.clear()
    client.get("/api/history/HOSE:VN100?from=1797900000&to=1798100000")  # hỏi một đoạn: không ghép
    assert client.fetches == []


def test_history_dnse_only_index_reports_errors(client):
    assert client.get("/api/history/HOSE:VNXALLSHARE").status_code == 502  # DNSE lỗi, VNDirect không có: không lùi
    res = client.get("/api/history/HOSE:VNXALLSHARE?resolution=15")
    assert res.status_code == 400 and "1 giờ trở lên" in res.get_json()["error"]


def test_symbol_info_of_market_index(client):
    data = client.get("/api/symbol/HNX:HNX30").get_json()  # TradingView không có: tính từ nến ngày
    assert data["type"] == "index" and data["source"] == "VNDirect" and data["description"].startswith("Chỉ số HNX30")
    assert (data["price"], data["change"], data["change_pct"]) == (239.0, 2.5, 1.06)
    data = client.get("/api/symbol/HOSE:VNMIDCAP").get_json()  # TradingView có: hỏi như trước, mô tả tiếng Việt
    assert data["symbol"] == "VNMIDCAP" and data["description"].startswith("Chỉ số VNMidcap · Mid cap")


def test_history_passes_from_to(client):
    client.get("/api/history/HNX:SHS?resolution=5&from=1000&to=2000")
    assert client.fetches[-1] == ("SHS", "5", 1000, 2000)


class FakeSecondsStream:
    """Luồng DNSE giả chỉ có nhật ký lệnh khớp (nến giây)."""

    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def trade_bars(self, symbol, res):
        from app.services.dnse import DnseError

        self.calls.append((symbol, res))
        if self.fail:
            raise DnseError("dnse down")
        return [{"time": 1797214500, "open": 247500, "high": 247500, "low": 247500, "close": 247500, "volume": 8300}]


def test_history_seconds_come_from_dnse_trades(client):
    fake = FakeSecondsStream()
    client.app.extensions["dnse"] = fake
    data = client.get("/api/history/HOSE:VIC?resolution=5S").get_json()
    assert data["resolution"] == "5S" and data["count"] == 1
    assert data["adjusted"] is False and data["adjustable"] is False  # giá khớp thật, không điều chỉnh
    assert data["candles"][0]["close"] == 247500
    assert fake.calls == [("VIC", "5S")]
    assert client.fetches == [] and client.finfo_fetches == []  # không gọi VNDirect


def test_history_seconds_errors(client):
    client.app.extensions["dnse"] = None
    assert client.get("/api/history/HOSE:VIC?resolution=1S").status_code == 503  # chưa có key DNSE
    client.app.extensions["dnse"] = FakeSecondsStream()
    res = client.get("/api/history/HOSE:VN30?resolution=1S")  # chỉ số: không có lệnh khớp
    assert res.status_code == 400 and "chỉ số" in res.get_json()["error"]
    assert client.get("/api/history/HOSE:VIC?resolution=2S").status_code == 400
    client.app.extensions["dnse"] = FakeSecondsStream(fail=True)
    res = client.get("/api/history/HOSE:VIC?resolution=30S")
    assert res.status_code == 502 and "dnse down" in res.get_json()["error"]


def test_symbol_page_has_hidden_seconds_buttons(client):
    html = client.get("/symbol/HOSE:VIC").get_data(as_text=True)
    for res in ("1S", "5S", "15S", "30S"):
        assert f'data-res="{res}" hidden' in html  # history-chart.js bật khi mã có giá realtime


def test_history_validation_errors(client):
    assert client.get("/api/history/NASDAQ:AAPL").status_code == 400  # sàn chưa hỗ trợ
    assert client.get("/api/history/HOSE:VIC?resolution=W").status_code == 400  # khung không hỗ trợ
    assert client.get("/api/history/HOSE:VIC?from=abc").status_code == 400
    assert client.get("/api/history/HOSE:VIC?from=2000&to=1000").status_code == 400
    assert client.get("/api/history/HOSE:VIC?adjust=maybe").status_code == 400
    assert client.get("/api/history/VIC").status_code == 400  # thiếu tiền tố sàn


def test_history_not_found_and_upstream_errors(client, monkeypatch):
    from app.services import store

    monkeypatch.setattr(store, "listing", lambda ticker: None)  # kho cũng không có (không đọc DB trong .env)
    assert client.get("/api/history/HOSE:NONE").status_code == 404
    # Giá điều chỉnh: finfo lỗi -> thử dchart, dchart cũng lỗi -> 502 với thông báo của dchart.
    res = client.get("/api/history/HOSE:ERR")
    assert res.status_code == 502
    assert res.get_json()["error"] == "vndirect down"
    # Giá gốc không có nguồn dự phòng -> 502 với thông báo của finfo.
    res = client.get("/api/history/HOSE:ERR?adjust=0")
    assert res.status_code == 502
    assert res.get_json()["error"] == "finfo down"
