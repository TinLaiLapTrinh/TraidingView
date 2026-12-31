"""Bảng giá hàng hóa: TradingViewClient.futures, services/commodities.py và /api/commodities (không gọi mạng)."""

import pytest

from app import create_app, db
from app.config import Config
from app.models import Symbol
from app.services import commodities as cm
from app.services.history import HistoryError
from app.services.tradingview import FUTURES_CACHE_TTL, FUTURES_FIELDS, TradingViewClient, TradingViewError

# Cột theo thứ tự FUTURES_FIELDS. Giá, KL, OI, 1 tuần, 1 tháng, 52 tuần, pricescale, update_mode, giờ của giá, phiên
# chép từ phản hồi thật của scanner thị trường "futures" sáng 25/12/2026 (Mỹ nghỉ lễ Giáng sinh, OSE đang khớp);
# change_abs của bạc, change và change_abs của cao su là số tự đặt.
SILVER = ["SI1!", "Silver Futures", 42.753, 2.2627789604611617, 0.946, 25257, 85290, 0.4770857814336145,
          -0.6898954703832685, 121.785, 37.955, "USD", 1000, "delayed_streaming_600", 1798152300, "holiday"]
RUBBER = ["TRB1!", "RSS3 Rubber Futures", 472.1, 0.36, 1.7, 41, 360, 0.4681847201532338, 11.370606275064885,
          476, 333.5, "JPY", 10, "delayed_streaming_1200", 1798161208, "market"]
RAW = {"totalCount": 2, "data": [{"s": "COMEX:SI1!", "d": SILVER}, {"s": "TOCOM:TRB1!", "d": RUBBER}]}


def test_futures_asks_futures_market_and_names_fields(monkeypatch):
    sent = []

    def fake_request(method, url, **kwargs):
        sent.append((method, url, kwargs["json"]))
        return RAW

    tv = TradingViewClient(cache_ttl=0)
    monkeypatch.setattr(tv, "_request", fake_request)
    rows = tv.futures(["COMEX:SI1!", "TOCOM:TRB1!"])

    method, url, payload = sent[0]
    assert (method, url) == ("POST", "https://scanner.tradingview.com/futures/scan")
    assert payload["symbols"]["tickers"] == ["COMEX:SI1!", "TOCOM:TRB1!"]
    assert payload["columns"] == list(FUTURES_FIELDS)
    assert rows[0]["ticker"] == "COMEX:SI1!"
    assert rows[0]["price"] == 42.753
    assert rows[0]["open_interest"] == 85290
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


@pytest.mark.parametrize("mode, minutes", [
    ("delayed_streaming_600", 10), ("delayed_streaming_900", 15), ("delayed_streaming_1200", 20),
    ("streaming", 0), ("delayed_streaming_", None), ("endofday", None), (None, None),
])
def test_delay_minutes(mode, minutes):
    assert cm.delay_minutes(mode) == minutes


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
    keys = {k for k, _ in cm.GROUPS}
    assert len({it.key for it in cm.ITEMS}) == len(cm.ITEMS)
    assert len(set(cm.TICKERS)) == len(cm.ITEMS)
    assert all(it.group in keys for it in cm.ITEMS)
    assert all(not set(it.sells) & set(it.buys) for it in cm.ITEMS)  # một mã chỉ ở một phía của mỗi mặt hàng


def test_board_drops_unknown_session_value():
    row = dict(zip(FUTURES_FIELDS.values(), SILVER), ticker="COMEX:SI1!", session="lunch_break")
    items = {it["key"]: it for g in cm.board([row])["groups"] for it in g["items"]}
    assert items["bac"]["session"] is None


def test_board_keeps_every_item_and_lists_missing():
    quotes = TradingViewClient._parse_rows(RAW, FUTURES_FIELDS)
    out = cm.board(quotes, {"GVR": "HOSE:GVR"})

    assert [g["key"] for g in out["groups"]] == ["nong-san", "kim-loai", "nguyen-lieu", "nang-luong"]
    assert sum(len(g["items"]) for g in out["groups"]) == len(cm.ITEMS)
    items = {it["key"]: it for g in out["groups"] for it in g["items"]}

    silver = items["bac"]
    assert (silver["price"], silver["digits"], silver["delay_min"], silver["pos_52w"]) == (42.753, 3, 10, 5.7)
    assert silver["unit"] == "USD/ounce" and silver["related"] == []
    # 1798152300 giây = 05:45 ngày 25/12/2026 giờ VN; đổi sang mili giây như quote.time
    assert (silver["price_time"], silver["session"]) == (1798152300000, "holiday")

    rubber = items["cao-su-rss3"]
    assert (rubber["exchange"], rubber["delay_min"], rubber["digits"]) == ("OSE", 20, 1)
    assert (rubber["price_time"], rubber["session"]) == (1798161208000, "market")
    # PHR, DPR không có trong bảng symbols: bỏ, không đoán sàn
    assert rubber["related"] == [{"symbol": "GVR", "ticker": "HOSE:GVR", "role": "sells", "change_pct": None}]

    corn = items["ngo"]  # TradingView không trả dòng: vẫn có trên bảng, số là None
    assert corn["price"] is None and corn["pos_52w"] is None and corn["delay_min"] is None
    assert corn["price_time"] is None and corn["session"] is None
    assert "CBOT:ZC1!" in out["missing"] and "COMEX:SI1!" not in out["missing"]
    assert len(out["missing"]) == len(cm.ITEMS) - 2


class FakeTV:
    def __init__(self, fail=False):
        self.fail = fail
        self.asked = None

    def futures(self, tickers):
        self.asked = tickers
        if self.fail:
            raise TradingViewError("tradingview down")
        return TradingViewClient._parse_rows(RAW, FUTURES_FIELDS)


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
    return app


def test_api_commodities_builds_board_with_related_tickers(app):
    fake = FakeTV()
    app.extensions["tradingview"] = fake
    resp = app.test_client().get("/api/commodities")

    assert resp.status_code == 200
    body = resp.get_json()
    assert body["source"] == "TradingView"
    assert fake.asked == cm.TICKERS
    items = {it["key"]: it for g in body["groups"] for it in g["items"]}
    assert items["bac"]["price"] == 42.753
    assert items["wti"]["related"] == [{"symbol": "PVS", "ticker": "HOSE:PVS", "role": "sells", "change_pct": 1.23}]
    gvr = {"symbol": "GVR", "ticker": "HOSE:GVR", "role": "sells", "change_pct": None}
    assert items["cao-su-rss3"]["related"] == [gvr]  # DPR đã hủy niêm yết

    FakeHome.fail, before = True, FakeHome.fail
    try:  # VNDirect lỗi: bảng vẫn hiện, chỉ mất % cạnh mã
        items = {it["key"]: it for g in app.test_client().get("/api/commodities").get_json()["groups"] for it in g["items"]}
    finally:
        FakeHome.fail = before
    assert items["wti"]["price"] is None and items["wti"]["related"][0]["change_pct"] is None


def test_api_commodities_reports_tradingview_error_as_502(app):
    app.extensions["tradingview"] = FakeTV(fail=True)
    resp = app.test_client().get("/api/commodities")
    assert resp.status_code == 502
    assert "error" in resp.get_json()
