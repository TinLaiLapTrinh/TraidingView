"""Trang Hàng hóa: TradingViewClient.futures/recent_daily, services/simplize.py, services/sjc.py, services/commodities.py và
/api/commodities (không gọi mạng)."""

import pytest

from app import create_app, db
from app.config import Config
from app.models import Symbol
from app.services import commodities as cm
from app.services.history import HistoryError
from app.services.simplize import SimplizeClient, SimplizeError, parse_chart
from app.services.sjc import SjcClient, SjcError, parse_prices, parse_time
from app.services.tradingview import FUTURES_CACHE_TTL, FUTURES_FIELDS, TradingViewClient, TradingViewError

DAY = 86400
DEC31 = 1798675200  # 00:00 UTC ngày 31/12/2026

# Cột theo thứ tự FUTURES_FIELDS. Giá, KL, OI, 1 tuần, 1 tháng, 52 tuần, pricescale, update_mode, giờ của giá, phiên chép
# từ phản hồi thật của scanner sáng 25/12/2026 (Mỹ nghỉ lễ Giáng sinh, OSE đang khớp); change_abs của bạc, change và
# change_abs của cao su, cột 3 tháng là số tự đặt.
SILVER = ["SI1!", "Silver Futures", 42.753, 2.2627789604611617, 0.946, 25257, 85290, 0.4770857814336145,
          -0.6898954703832685, -30.5, 121.785, 37.955, "USD", 1000, "delayed_streaming_600", 1798152300, "holiday"]
RUBBER = ["TRB1!", "RSS3 Rubber Futures", 472.1, 0.36, 1.7, 41, 360, 0.4681847201532338, 11.370606275064885, 6.8,
          476, 333.5, "JPY", 10, "delayed_streaming_1200", 1798161208, "market"]
RAW = {"totalCount": 2, "data": [{"s": "COMEX:SI1!", "d": SILVER}, {"s": "TOCOM:TRB1!", "d": RUBBER}]}


def quote(ticker, price, **extra):
    return {"ticker": ticker, "price": price, "update_mode": "streaming", "volume": None, **extra}


# ---------- TradingView ----------
def test_futures_asks_global_market_and_names_fields(monkeypatch):
    sent = []

    def fake_request(method, url, **kwargs):
        sent.append((method, url, kwargs["json"]))
        return RAW

    tv = TradingViewClient(cache_ttl=0)
    monkeypatch.setattr(tv, "_request", fake_request)
    rows = tv.futures(["COMEX:SI1!", "TOCOM:TRB1!"])

    method, url, payload = sent[0]
    # "global" trả cả hợp đồng tương lai, giá giao ngay CFD và tỷ giá trong một lần gọi; "futures" chỉ trả hợp đồng tương lai
    assert (method, url) == ("POST", "https://scanner.tradingview.com/global/scan")
    assert payload["symbols"]["tickers"] == ["COMEX:SI1!", "TOCOM:TRB1!"]
    assert payload["columns"] == list(FUTURES_FIELDS)
    assert rows[0]["ticker"] == "COMEX:SI1!"
    assert (rows[0]["price"], rows[0]["open_interest"], rows[0]["perf_3m"]) == (42.753, 85290, -30.5)
    assert rows[1]["update_mode"] == "delayed_streaming_1200"


def test_futures_without_tickers_does_not_call(monkeypatch):
    tv = TradingViewClient(cache_ttl=0)
    monkeypatch.setattr(tv, "_request", lambda *a, **k: pytest.fail("không được gọi mạng"))
    assert tv.futures([]) == []


def test_futures_cache_is_shorter_than_general_cache(monkeypatch):
    calls = []
    tv = TradingViewClient(cache_ttl=15)
    monkeypatch.setattr(tv, "_request", lambda *a, **k: calls.append(1) or RAW)
    tv.futures(["COMEX:SI1!"])
    tv.futures(["COMEX:SI1!"])
    assert len(calls) == 1  # nhiều người xem trong vòng vài giây: một lần gọi
    assert tv._futures_cache.ttl == FUTURES_CACHE_TTL < tv._cache.ttl
    assert TradingViewClient(cache_ttl=0)._futures_cache.ttl == 0  # CACHE_TTL=0 tắt cả cache futures


def test_recent_daily_asks_only_the_bars_it_needs(monkeypatch):
    asked = []
    tv = TradingViewClient(cache_ttl=0)

    def fake_fetch(ticker, resolution, count):
        asked.append((ticker, resolution, count))
        # Nến ngày TradingView đặt lúc mở phiên (23:00 UTC hôm trước): quy về 00:00 UTC ngày giao dịch như daily_history
        return [[DEC31 - 3600, 1, 2, 0.5, 1.5, 10]]

    monkeypatch.setattr(tv, "_fetch_bars", fake_fetch)
    assert tv.recent_daily("COMEX:SI1!", 66) == [{"time": DEC31, "open": 1, "high": 2, "low": 0.5, "close": 1.5}]
    assert asked == [("COMEX:SI1!", "1D", 66)]


# ---------- Simplize ----------
def test_parse_chart_scales_to_dong_and_keeps_one_point_per_day():
    body = {"status": 200, "data": [
        [DEC31, 34, 34, 34, 34, None], [DEC31 - DAY, 35, 35, 35, 35, None], [DEC31, 34.5, 34.5, 34.5, 34.5, None],
        [DEC31 - 2 * DAY, None, None, None, None, None], "rác",
    ]}
    assert parse_chart(body, 1000) == [{"time": DEC31 - DAY, "close": 35000}, {"time": DEC31, "close": 34500}]
    assert parse_chart({"status": 200, "data": None}) == []


class FakeResponse:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def raise_for_status(self):
        import requests

        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")

    def json(self):
        return self.body


def test_simplize_history_converts_catfish_to_dong_and_caches(monkeypatch):
    calls = []
    client = SimplizeClient()

    def fake_get(url, params, timeout):
        calls.append(params)
        return FakeResponse({"status": 200, "data": [[DEC31, 34, 34, 34, 34, None]]})

    monkeypatch.setattr(client._session, "get", fake_get)
    # Trang ghi "VNĐ/kg" mà số là 34: thật ra 34.000 đ/kg
    assert client.history("VN:CATRA") == [{"time": DEC31, "close": 34000}]
    client.history("VN:CATRA")
    assert calls == [{"ticker": "VN:CATRA", "period": "1y"}]


def test_simplize_empty_series_is_an_error(monkeypatch):
    client = SimplizeClient(cache_ttl=0)
    monkeypatch.setattr(client._session, "get", lambda *a, **k: FakeResponse({"status": 200, "data": []}))
    with pytest.raises(SimplizeError):
        client.history("VN:CATRA")


# ---------- SJC ----------
SJC_BODY = {"success": True, "latestDate": "10:04 31/12/2026", "data": [
    {"TypeName": "Vàng nhẫn SJC 99,99% 1 chỉ, 2 chỉ, 5 chỉ", "BuyValue": 128900000.0, "SellValue": 132900000.0},
    {"TypeName": "Vàng SJC 1L, 10L, 1KG", "BranchName": "Hồ Chí Minh", "BuyValue": 129100000.0, "SellValue": 133100000.0},
]}


def test_sjc_reads_the_gold_bar_line_in_dong_per_luong():
    assert parse_time("10:04 31/12/2026") == 1798686240000  # 03:04 UTC
    assert parse_time("31/12/2026") is None
    assert parse_prices(SJC_BODY) == {"buy": 129100000.0, "sell": 133100000.0, "time": 1798686240000}
    assert parse_prices({"success": False}) is None
    assert parse_prices({"success": True, "data": [SJC_BODY["data"][0]]}) is None  # chỉ có vàng nhẫn: không đoán


def test_sjc_client_posts_the_branch_and_reports_layout_change(monkeypatch):
    sent = []
    client = SjcClient(cache_ttl=0)
    monkeypatch.setattr(client._session, "post", lambda url, data, timeout: sent.append(data) or FakeResponse(SJC_BODY))
    assert client.gold_bar()["sell"] == 133100000.0
    assert sent == [{"method": "GetCurrentGoldPricesByBranch", "BranchId": 1}]
    monkeypatch.setattr(client._session, "post", lambda *a, **k: FakeResponse({"success": True, "data": []}))
    with pytest.raises(SjcError):
        client.gold_bar()


# ---------- Hàm thuần của commodities ----------
@pytest.mark.parametrize("mode, minutes", [
    ("delayed_streaming_600", 10), ("delayed_streaming_900", 15), ("delayed_streaming_1200", 20),
    ("streaming", 0), ("delayed_streaming_", None), ("endofday", None), (None, None),
])
def test_delay_minutes(mode, minutes):
    assert cm.delay_minutes(mode) == minutes


@pytest.mark.parametrize("minutes, status, text", [
    (0, "live", "Realtime"), (10, "d10", "Trễ 10 phút"), (15, "d15", "Trễ 15 phút"),
    (20, "late", "Trễ 20 phút"), (30, "late", "Trễ 30 phút"), (None, "late", "Chưa rõ độ trễ"),
])
def test_delay_status_follows_the_four_dot_colors(minutes, status, text):
    assert cm.delay_status(minutes) == (status, text)


@pytest.mark.parametrize("scale, digits", [(1000, 3), (10000, 4), (100, 2), (1, 0), (8, 2), (None, 2), (0, 2)])
def test_price_digits(scale, digits):
    assert cm.price_digits(scale) == digits


def test_position_52w():
    # Bạc 25/12/2026: (42,753 - 37,955) / (121,785 - 37,955) = 5,72%
    assert cm.position_52w(42.753, 37.955, 121.785) == 5.7
    assert cm.position_52w(130, 37.955, 121.785) == 100.0  # giá vượt đỉnh cũ thì kẹp ở 100
    assert cm.position_52w(10, 20, 20) is None
    assert cm.position_52w(None, 1, 2) is None


def test_resolve_related_prefers_hose():
    found = cm.resolve_related([("PVS", "HNX:PVS"), ("PVS", "HOSE:PVS"), ("GVR", "HOSE:GVR")])
    assert found == {"PVS": "HOSE:PVS", "GVR": "HOSE:GVR"}


def test_items_are_unique_and_in_known_groups():
    keys = {k for k, _, _ in cm.GROUPS}
    assert len({it.key for it in cm.ITEMS}) == len(cm.ITEMS)
    assert len(set(cm.TICKERS)) == len(cm.TICKERS)
    assert all(it.groups and set(it.groups) <= keys for it in cm.ITEMS)
    assert all(any(k in it.groups for it in cm.ITEMS) for k in keys)  # ngành nào cũng có mặt hàng
    assert all(not set(it.sells) & set(it.buys) for it in cm.ITEMS)  # một mã chỉ ở một phía của mỗi mặt hàng
    assert {"ca-tra", "tom-the", "heo-vn", "vang-sjc", "lua-mach"} <= {it.key for it in cm.ITEMS}
    items = {it.key: it for it in cm.ITEMS}
    assert all(items[p.vn].source != "tv" and items[p.world].source == "tv" or p.key == "heo" for p in cm.COMPARE)


def test_tv_row_status_volume_and_connection():
    silver = next(it for it in cm.ITEMS if it.key == "bac")
    row = cm.tv_row(silver, dict(zip(FUTURES_FIELDS.values(), SILVER), ticker="COMEX:SI1!", session="lunch_break"))
    assert (row["price"], row["digits"], row["delay_min"], row["pos_52w"], row["perf_3m"]) == (42.753, 3, 10, 5.7, -30.5)
    assert (row["status"], row["status_text"]) == ("d10", "Trễ 10 phút")
    # 1798152300 giây = 05:45 ngày 25/12/2026 giờ VN; đổi sang mili giây như quote.time. Phiên lạ thì bỏ
    assert (row["price_time"], row["session"]) == (1798152300000, None)

    barley = next(it for it in cm.ITEMS if it.key == "lua-mach")
    idle = cm.tv_row(barley, quote("ASX24:UB1!", 266.5, update_mode="delayed_streaming_600", volume=0, open_interest=100))
    assert (idle["status"], idle["status_text"]) == ("late", "Không khớp lệnh phiên gần nhất")
    gold = next(it for it in cm.ITEMS if it.key == "vang")  # giá giao ngay CFD: khối lượng luôn 0, không có OI, vẫn realtime
    assert cm.tv_row(gold, quote("TVC:GOLD", 3577.3, volume=0, open_interest=None))["status"] == "live"

    lost = cm.tv_row(silver, quote("COMEX:SI1!", 42.0), connected=False)  # số lần trước, lần gọi này lỗi
    assert (lost["price"], lost["status"], lost["status_text"]) == (42.0, "lost", "Mất kết nối")
    gone = cm.tv_row(silver, {})
    assert (gone["price"], gone["status"], gone["status_text"]) == (None, "lost", "Nguồn không trả giá")


def series(*pairs):
    """(số ngày trước 31/12, giá) -> chuỗi tăng dần theo ngày."""
    return sorted(({"time": DEC31 - d * DAY, "close": v} for d, v in pairs), key=lambda p: p["time"])


def test_series_row_is_red_with_the_date_and_computes_changes_by_hand():
    catfish = next(it for it in cm.ITEMS if it.key == "ca-tra")
    pts = series((400, 20000), (120, 30000), (91, 30600), (30, 36000), (7, 35000), (1, 34500), (0, 34000))
    row = cm.series_row(catfish, pts)
    assert (row["price"], row["change"], row["digits"], row["as_of"]) == (34000, -500, 0, DEC31)
    # -500 / 34.500 = -1,45%; so với 7, 30, 91 ngày trước: 34.000/35.000, /36.000, /30.600
    assert (row["change_pct"], row["perf_w"], row["perf_1m"], row["perf_3m"]) == (-1.45, -2.86, -5.56, 11.11)
    # 52 tuần không tính điểm 400 ngày trước: thấp 30.000, cao 36.000 -> (34.000 - 30.000) / 6.000 = 66,7%
    assert (row["low_52w"], row["high_52w"], row["pos_52w"]) == (30000, 36000, 66.7)
    assert (row["status"], row["status_text"]) == ("late", "Giá ngày 31/12")
    assert row["spark"][0] == [DEC31 - 91 * DAY, 30600] and len(row["spark"]) == 5  # 92 ngày gần nhất, bỏ điểm 120 ngày
    assert cm.series_row(catfish, [])["status"] == "lost"


def test_sjc_row_uses_the_listed_price_as_live_and_the_series_for_changes():
    gold = next(it for it in cm.ITEMS if it.key == "vang-sjc")
    bar = {"buy": 129100000.0, "sell": 133100000.0, "time": 1798686240000}  # 10:04 31/12/2026 giờ VN
    pts = series((1, 132400000), (0, 132500000))  # Simplize đã có điểm ngày 31/12: thay bằng giá SJC đang niêm yết
    row = cm.sjc_row(gold, bar, pts)
    assert (row["price"], row["price_time"], row["status"], row["status_text"]) == (
        133100000.0, 1798686240000, "live", "SJC niêm yết 10:04 31/12")
    assert row["change"] == 700000 and row["spark"][-1] == [DEC31, 133100000.0]
    assert cm.sjc_row(gold, bar, pts, connected=False)["status"] == "lost"
    offline = cm.sjc_row(gold, None, pts)  # SJC chưa từng trả: dùng số ngày của Simplize, ghi rõ
    assert (offline["price"], offline["status"], offline["status_text"]) == (
        132500000, "late", "Mất kết nối SJC, giá ngày 31/12")


def test_compare_converts_world_prices_to_dong_with_fixed_numbers():
    def row(price, status="live"):
        return {"key": "", "name": "", "unit": "", "price": price, "digits": 0, "perf_1m": None, "status": status,
                "status_text": ""}

    rows = {"vang-sjc": row(100_000_000), "vang": row(3000), "thep-d10": row(15000), "thep-thanh": row(3000),
            "xang-vn": row(20000), "xang-the-gioi": row(2.5), "do-vn": row(25000), "diesel": row(1000),
            "heo-vn": row(50000), "heo-tq": row(10)}
    out = {c["key"]: c for c in cm.compare_rows(rows, {"USD": 25000, "CNY": 3900})}
    # Vàng: 3.000 USD/ounce × 25.000 × 1,2056530 ounce/lượng = 90.423.975 đ/lượng; SJC cao hơn 9.576.025 (10,59%)
    assert (out["vang"]["world"]["price_vnd"], out["vang"]["diff"], out["vang"]["diff_pct"]) == (90423975, 9576025, 10.59)
    assert out["thep"]["world"]["price_vnd"] == 11700  # 3.000 CNY/tấn × 3.900 / 1.000 kg
    assert out["xang"]["world"]["price_vnd"] == 16511  # 2,5 USD/gallon × 25.000 / 3,785 lít
    assert out["dau-do"]["world"]["price_vnd"] == 21107  # 1.000 USD/tấn × 25.000 / 1.184,455 lít (7,45 thùng)
    assert out["heo"]["world"]["price_vnd"] == 39000  # 10 CNY/kg × 3.900
    none = cm.compare_rows(rows, {"USD": None, "CNY": 3900})
    assert next(c for c in none if c["key"] == "vang")["world"]["price_vnd"] is None  # thiếu tỷ giá thì không đoán


# ---------- CommodityService ----------
class FakeTV:
    """Giá thế giới giả: vàng, bạc, đồng realtime, cao su trễ 20 phút, tỷ giá; nến đồ thị nhỏ cho mọi mã."""

    def __init__(self, fail=False):
        self.fail = fail
        self.asked = None
        self.spark_calls = []

    def futures(self, tickers):
        self.asked = tickers
        if self.fail:
            raise TradingViewError("tradingview down")
        return [
            quote("TVC:GOLD", 3000.0, pricescale=1000, perf_1m=-1.5),
            quote("TVC:UKOIL", 90.0, change_pct=5.3),
            quote("TOCOM:TRB1!", 488.0, update_mode="delayed_streaming_1200", volume=41),
            quote("SHFE:RB1!", 3000.0, update_mode="delayed_streaming_900", volume=100),
            quote("FX_IDC:USDVND", 25000.0), quote("FX_IDC:CNYVND", 3900.0),
        ]

    def recent_daily(self, ticker, bars):
        self.spark_calls.append(ticker)
        if self.fail:
            raise TradingViewError("tradingview down")
        return [{"time": DEC31 - DAY, "open": 1, "high": 1, "low": 1, "close": 1.0},
                {"time": DEC31, "open": 2, "high": 2, "low": 2, "close": 2.0}]


class FakeSimplize:
    """Chuỗi trong nước giả: hai ngày cho mọi mã (giá như ngày 30–31/12/2026)."""
    PRICES = {"VN:CATRA": 34000, "VN:TOMTHE": 97000, "PIG:NORTH:VN": 48800, "PIG:CHINA": 10.25, "STEEL:D10:VN": 15120,
              "GAS:RON92:VN": 17900, "GAS:DO:VN": 24450, "GOLD:VN:SELL": 132500000}

    def __init__(self, fail=False):
        self.fail = fail

    def history(self, ticker):
        if self.fail:
            raise SimplizeError("simplize down")
        v = self.PRICES[ticker]
        return [{"time": DEC31 - DAY, "close": v * 1.01}, {"time": DEC31, "close": v}]


class FakeSjc:
    def __init__(self, fail=False):
        self.fail = fail

    def gold_bar(self):
        if self.fail:
            raise SjcError("sjc down")
        return {"buy": 129100000.0, "sell": 133100000.0, "time": 1798686240000}


def service(tv=None, simplize=None, sjc=None, **kw):
    return cm.CommodityService(tv or FakeTV(), simplize or FakeSimplize(), sjc or FakeSjc(), **kw)


def rows_of(out):
    return {it["key"]: it for g in out["groups"] for it in g["items"]}


def test_snapshot_mixes_three_sources_and_marks_each_row():
    tv = FakeTV()
    out = service(tv).snapshot({"GVR": "HOSE:GVR", "PNJ": "HOSE:PNJ"}, {"PNJ": 1.2})
    rows = rows_of(out)
    assert tv.asked == cm.TICKERS and out["errors"] == [] and out["count"] == len(cm.ITEMS)
    assert (rows["vang"]["status"], rows["vang"]["related"]) == (
        "live", [{"symbol": "PNJ", "ticker": "HOSE:PNJ", "role": "buys", "change_pct": 1.2}])
    assert (rows["cao-su-rss3"]["status"], rows["cao-su-rss3"]["status_text"]) == ("late", "Trễ 20 phút")
    assert rows["ca-tra"]["price"] == 34000 and rows["ca-tra"]["status_text"] == "Giá ngày 31/12"
    assert rows["vang-sjc"]["status"] == "live" and rows["vang-sjc"]["price"] == 133100000.0
    assert rows["wti"]["status_text"] == "Nguồn không trả giá" and "TVC:USOIL" in out["missing"]
    # Đồ thị nhỏ: nến TradingView, không gọi SHFE (websocket báo symbol_error khi chưa đăng nhập)
    assert rows["vang"]["spark"] == [[DEC31 - DAY, 1.0], [DEC31, 2.0]] and out["pending"] is False
    assert not any(t.startswith("SHFE:") for t in tv.spark_calls) and rows["thep-thanh"]["no_spark"]
    # Nhôm thuộc cả Thép, kim loại lẫn Bia: hiện ở cả hai nhóm, nhóm chính là nhóm đầu
    beer = next(g for g in out["groups"] if g["key"] == "bia")
    assert [(it["key"], it["main"]) for it in beer["items"]] == [("nhom", False), ("lua-mach", True)]
    gold = next(c for c in out["compare"] if c["key"] == "vang")
    assert (gold["world"]["price_vnd"], gold["vn"]["price"]) == (90423975, 133100000.0)


def test_snapshot_keeps_old_numbers_red_when_a_source_drops():
    tv = FakeTV()
    svc = service(tv, spark_ttl=0, domestic_ttl=0)
    svc.snapshot()
    tv.fail = True
    out = svc.snapshot()
    rows = rows_of(out)
    assert out["errors"] == ["TradingView: tradingview down"]
    assert (rows["vang"]["price"], rows["vang"]["status"], rows["vang"]["status_text"]) == (3000.0, "lost", "Mất kết nối")
    assert rows["vang"]["spark"] == [[DEC31 - DAY, 1.0], [DEC31, 2.0]]  # nến lần trước vẫn giữ
    assert rows["ca-tra"]["price"] == 34000  # nguồn khác vẫn chạy
    assert out["missing"] == []  # TradingView lỗi: không coi là mã không có


def test_snapshot_with_every_source_down_raises():
    svc = service(FakeTV(fail=True), FakeSimplize(fail=True), FakeSjc(fail=True))
    with pytest.raises(TradingViewError) as err:
        svc.snapshot()
    assert "TradingView" in str(err.value) and "SJC" in str(err.value) and "Simplize" in str(err.value)


# ---------- /api/commodities ----------
class FakeHome:
    fail = False

    def session_stocks(self):
        if self.fail:
            raise HistoryError("VNDirect lỗi")
        return "2026-12-31", [{"symbol": "PVS", "pct": 1.2345}]


@pytest.fixture
def app(tmp_path):
    cfg = type("TestConfig", (Config,), {
        "DB_BACKEND": "sqlite",  # luôn SQLite tạm, bất kể .env đang chọn DB nào
        "SQLITE_PATH": str(tmp_path / "commodities.db"),
        "VPS_ENABLED": False,
        "DNSE_API_KEY": "",
    })
    app = create_app(cfg)
    app.config["TESTING"] = True
    with app.app_context():
        db.create_all()
        for ticker, active in [("HOSE:GVR", True), ("HNX:PVS", True), ("HOSE:PVS", True), ("HOSE:DPR", False)]:
            ex, sym = ticker.split(":")
            db.session.add(Symbol(ticker=ticker, symbol=sym, exchange=ex, type="stock", name=sym, active=active))
        db.session.commit()
    app.extensions["home"] = FakeHome()
    app.extensions["commodities"] = service()
    return app


def test_api_commodities_builds_board_with_related_tickers(app):
    resp = app.test_client().get("/api/commodities")

    assert resp.status_code == 200
    rows = rows_of(resp.get_json())
    assert rows["brent"]["related"] == [{"symbol": "PVS", "ticker": "HOSE:PVS", "role": "sells", "change_pct": 1.23}]
    gvr = {"symbol": "GVR", "ticker": "HOSE:GVR", "role": "sells", "change_pct": None}
    assert rows["cao-su-rss3"]["related"] == [gvr]  # DPR đã hủy niêm yết, PHR chưa có trong bảng symbols

    FakeHome.fail, before = True, FakeHome.fail
    try:  # VNDirect lỗi: bảng vẫn hiện, chỉ mất % cạnh mã
        rows = rows_of(app.test_client().get("/api/commodities").get_json())
    finally:
        FakeHome.fail = before
    assert rows["brent"]["price"] == 90.0 and rows["brent"]["related"][0]["change_pct"] is None


def test_api_commodities_reports_every_source_down_as_502(app):
    app.extensions["commodities"] = service(FakeTV(fail=True), FakeSimplize(fail=True), FakeSjc(fail=True))
    resp = app.test_client().get("/api/commodities")
    assert resp.status_code == 502
    assert "error" in resp.get_json()
