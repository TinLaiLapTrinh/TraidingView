"""Test thanh thông tin trang biểu đồ: tổng quan (VNDirect), sổ lệnh (VPS), lệnh khớp có chiều (DNSE), các mức giá.

Không gọi mạng thật. Mẫu dữ liệu rút từ phản hồi thật của FPT ngày 24/12/2026.
"""

from datetime import date, datetime

import pytest

from app import create_app
from app.services import dnse, stock_panel, vps
from app.services.dnse import VN_TZ, DnseError
from app.services.history import HistoryClient, HistoryError
from app.services.vps import VpsBlocked, VpsFeed

DAY = "2026-12-24"


def ms(hms, milli=0, day=DAY):
    d = date.fromisoformat(day)
    h, m, s = map(int, hms.split(":"))
    return int(datetime(d.year, d.month, d.day, h, m, s, tzinfo=VN_TZ).timestamp() * 1000) + milli


def trade(hms, price, qty, side, milli=0):
    return (ms(hms, milli), price, qty, 0, side)


# ---------- Lệnh khớp, mức giá ----------
def test_auction_marks_by_exchange():
    trades = [
        trade("09:15:00", 47100, 1000, "S", 866),  # ATO: trước 9:15:02, cùng giá mở cửa
        trade("09:15:01", 47100, 500, "B", 95),
        trade("09:15:01", 47200, 100, "B", 200),  # khác giá: đã sang khớp liên tục
        trade("09:15:01", 47100, 100, "S", 300),
        trade("14:29:50", 47300, 100, "B"),
        trade("14:45:02", 47350, 3000, "S"),  # ATC
    ]
    assert stock_panel.auction_marks(trades, "HOSE", DAY) == ["ATO", "ATO", None, None, None, "ATC"]
    assert stock_panel.auction_marks(trades, "HNX", DAY) == [None] * 5 + ["ATC"]  # HNX không có ATO
    assert stock_panel.auction_marks(trades, "UPCOM", DAY) == [None] * 6
    assert stock_panel.auction_marks([], "HOSE", None) == []


def test_value_area_grows_from_poc_toward_heavier_side():
    levels = [(100, 5), (101, 10), (102, 40), (103, 30), (104, 15)]  # tổng 100, POC 102
    assert stock_panel.value_area(levels) == (102, 103)  # 40 + 30 = 70%
    assert stock_panel.value_area([(100, 7)]) == (100, 100)
    assert stock_panel.value_area([]) == (None, None)


def test_summarize_trades_splits_sides_levels_and_tape(monkeypatch):
    monkeypatch.setattr(stock_panel, "TAPE_ROWS", 3)
    trades = [
        trade("09:15:00", 47100, 1000, "S", 866),  # ATO: chiều do DNSE ghi bị bỏ
        trade("09:20:00", 47200, 300, "B"),
        trade("09:21:00", 47100, 200, "S"),
        trade("09:26:00", 47200, 6000, "B"),  # lệnh lớn
        trade("10:00:00", 47000, 100, None),  # không rõ chiều
        trade("14:45:02", 47100, 400, "S"),  # ATC
    ]
    out = stock_panel.summarize_trades(trades, "HOSE", DAY)
    assert (out["count"], out["volume"]) == (6, 8000)
    assert (out["buy_volume"], out["sell_volume"], out["auction_volume"], out["other_volume"]) == (6300, 200, 1400, 100)
    assert out["delta"] == 6100
    assert [lv["price"] for lv in out["levels"]] == [47200, 47100, 47000]
    assert out["levels"][1] == {"price": 47100, "buy": 0, "sell": 200, "auction": 1400, "other": 0, "volume": 1600, "pct": 20.0}
    assert out["poc"] == 47200 and out["value_area"] == [47200, 47200]  # 6300/8000 > 70%
    assert out["vwap"] == round((47100 * 1400 + 47200 * 6300 + 47100 * 200 + 47000 * 100) / 8000, 1)
    # Đường delta: điểm cuối mỗi 5 phút, giá trị lũy kế tới lệnh cuối trong khoảng đó.
    assert [v for _, v in out["delta_series"]] == [0, 100, 6100, 6100, 6100]  # 09:20 và 09:21 chung khoảng tới 09:25
    assert out["delta_series"][1][0] == ms("09:25:00") // 1000
    assert out["avg_volume"] == 1333 and out["large_from"] == 6666
    # Lệnh lớn tính trên KL trung bình: chỉ lệnh 6.000 cp chưa tới ngưỡng 6.666 -> không có.
    assert out["large_count"] == 0 and out["large"] == []
    # Lệnh gần nhất trước; lệnh khớp định kỳ không mang chiều.
    assert [r["t"] for r in out["tape"]] == [ms("14:45:02"), ms("10:00:00"), ms("09:26:00")]
    assert out["tape"][0] == {"t": ms("14:45:02"), "price": 47100, "volume": 400, "side": None, "auction": "ATC"}


def test_summarize_trades_large_orders_and_empty_session():
    trades = [trade("10:00:00", 10000, 100, "B")] * 9 + [trade("10:01:00", 10000, 5000, "S")]
    out = stock_panel.summarize_trades(trades, "UPCOM", DAY)
    assert out["large_from"] == 2950 and out["large_count"] == 1
    assert out["large"][0]["volume"] == 5000 and out["large"][0]["side"] == "S"
    empty = stock_panel.summarize_trades([], "HOSE", None)
    assert empty["volume"] == 0 and empty["levels"] == [] and empty["vwap"] is None
    assert empty["poc"] is None and empty["value_area"] is None and empty["large_from"] is None


# ---------- Tổng quan ----------
RATIOS_FPT = {  # VNDirect /v4/ratios/latest, FPT 24/12/2026 (phân số)
    "MARKETCAP": 89289204132800.0, "PRICE_TO_EARNINGS": 8.6793, "PRICE_TO_BOOK": 2.0826, "EPS_TR": 5455.51,
    "DIVIDEND_YIELD": 0.038127, "ROAE_TR_AVG5Q": 0.24294, "ROAA_TR_AVG5Q": 0.13245, "NET_MARGIN_TR": 0.170754,
    "OUTSTANDING_SHARES": 1885727648.0, "FREEFLOAT": 0.877247, "FOREIGN_OWNERSHIP": 0.263685, "STATE_OWNERSHIP": 0.038729,
}


def test_overview_scales_ratios_and_sums_cash_dividends():
    dividends = [
        {"ex_date": "2026-11-27", "amount": 1000.0},
        {"ex_date": "2026-05-28", "amount": 1000.0},
        {"ex_date": "2025-12-01", "amount": 1000.0},  # quá 12 tháng
    ]
    foreign = [{"date": f"2026-11-{d:02d}"} for d in range(1, 26)]
    trading = [{"date": f"2026-11-{d:02d}", "match_value": d} for d in range(1, 23)]
    out = stock_panel.overview(RATIOS_FPT, foreign, [], dividends, trading, today=date(2026, 12, 24))
    p = out["profile"]
    assert p["pe"] == 8.6793 and p["market_cap"] == 89289204132800.0
    assert p["roe"] == pytest.approx(24.294) and p["free_float"] == pytest.approx(87.7247)
    assert p["dividend_yield"] == pytest.approx(3.8127) and p["dividend_cash"] == 2000.0
    assert p["debt_to_equity"] is None and p["institutional_ownership"] is None  # thiếu: null, không phải 0
    assert len(out["foreign"]) == stock_panel.FLOW_DAYS and out["foreign"][-1]["date"] == "2026-11-25"
    assert len(out["trading"]) == stock_panel.FLOW_DAYS and out["trading"][0]["date"] == "2026-11-03"
    assert stock_panel.dividend_cash([], date(2026, 12, 24)) is None


def test_history_client_parses_flows_and_dividends():
    h = HistoryClient(cache_ttl=60)
    calls = []

    def fake_get(url, params):
        calls.append((url.rsplit("/", 1)[-1], params))
        if url.endswith("/foreigns"):
            return {"data": [
                {"code": "FPT", "tradingDate": "2026-12-24", "buyVal": 3.79e10, "sellVal": 1.217e10, "netVal": 2.573e10,
                 "buyVol": 801754.0, "sellVol": 257274.0, "totalRoom": 9.24006547e8, "currentRoom": 4.2831591e8},
                {"code": "FPT", "tradingDate": "2026-12-23", "buyVal": 1e9, "sellVal": None, "netVal": 1e9,
                 "buyVol": 10.0, "sellVol": 0.0, "totalRoom": 9.24e8, "currentRoom": 4.28e8},
            ]}
        if url.endswith("/proprietary_trading"):
            return {"data": [{"code": "FPT", "date": "2026-12-23", "buyingVol": 135800.0, "sellingVol": 165400.0,
                              "buyingVal": 6.410215e9, "sellingVal": 7.791295e9, "netVal": -1.38108e9}]}
        if url.endswith("/stock_prices"):  # finfo FPT, mới -> cũ như nguồn trả
            return {"data": [
                {"code": "FPT", "date": "2026-12-24", "nmVolume": 7456900.0, "nmValue": 350220110000.0,
                 "ptVolume": 2035806.0, "ptValue": 100207185000.0},
                {"code": "FPT", "date": "2026-12-23", "nmVolume": 6073500.0, "nmValue": 286807250000.0,
                 "ptVolume": None, "ptValue": None},
            ]}
        if url.endswith("/events"):
            return {"data": [
                {"type": "DIVIDEND", "effectiveDate": "2026-05-28", "dividend": 1000.0},
                {"type": "DIVIDEND", "effectiveDate": "2026-11-27", "dividend": 1000.0},
                {"type": "DIVIDEND", "effectiveDate": "2026-01-01", "dividend": None},
            ]}
        return {"data": [{"ratioCode": "PRICE_TO_EARNINGS", "reportDate": "2026-12-23", "value": 8.68}]}

    h._get_json = fake_get
    flow = h.foreign_flow("FPT")
    assert [r["date"] for r in flow] == ["2026-12-23", "2026-12-24"]  # cũ -> mới
    assert flow[1] == {"date": "2026-12-24", "buy_volume": 801754, "sell_volume": 257274, "buy_value": 37900000000,
                       "sell_value": 12170000000, "net_value": 25730000000, "room": 428315910, "room_total": 924006547}
    assert flow[0]["sell_value"] is None
    assert h.proprietary_flow("FPT")[0]["net_value"] == -1381080000
    values = h.trading_values("FPT")
    assert [r["date"] for r in values] == ["2026-12-23", "2026-12-24"]
    assert values[1] == {"date": "2026-12-24", "match_value": 350220110000, "deal_value": 100207185000,
                         "match_volume": 7456900, "deal_volume": 2035806}
    assert values[0]["deal_value"] is None  # thiếu: null, không phải 0
    assert h.cash_dividends("FPT") == [{"ex_date": "2026-11-27", "amount": 1000.0}, {"ex_date": "2026-05-28", "amount": 1000.0}]
    assert h.ratios_cached("FPT", ["PRICE_TO_EARNINGS"]) == {"PRICE_TO_EARNINGS": 8.68}
    n = len(calls)
    h.foreign_flow("FPT"), h.ratios_cached("FPT", ["PRICE_TO_EARNINGS"])
    assert len(calls) == n  # lần hai lấy từ cache
    assert calls[0] == ("foreigns", {"q": "code:FPT", "sort": "tradingDate", "size": 20})


# ---------- Sổ lệnh VPS ----------
VPS_FPT = {  # getliststockdata/FPT ngày 24/12/2026 (rút gọn)
    "sym": "FPT", "c": 50.6, "f": 44.05, "r": 47.35, "lastPrice": 47.5, "lot": 252970, "highPrice": "47.6", "lowPrice": "46.9",
    "g1": "47.5|6330|i", "g2": "47.45|4020|i", "g3": "47.4|7860|i", "g4": "47.55|1780|i", "g5": "47.6|5600|i",
    "g6": "47.65|2570|i", "g7": "0|0|e", "side": "S", "fBVol": "82435", "fBValue": "3.898202475E7", "fSVolume": "26087",
    "fSValue": "1.234199735E7", "fRoom": "42829111.00",
}


def test_book_fields_units():
    b = vps.book_fields(VPS_FPT)
    assert (b["price"], b["ref"], b["ceiling"], b["floor"]) == (47500, 47350, 50600, 44050)
    assert b["bids"] == [{"price": 47500, "volume": 63300}, {"price": 47450, "volume": 40200}, {"price": 47400, "volume": 78600}]
    assert b["asks"][0] == {"price": 47550, "volume": 17800}
    assert b["volume"] == 2529700 and b["last_side"] == "S"
    assert b["foreign"] == {"buy_volume": 824350, "sell_volume": 260870, "buy_value": 38982024750,
                            "sell_value": 12341997350, "room": 428291110}
    # Chưa có lệnh (mã HNX ngày nghỉ khớp) và ô ATO trong phiên định kỳ.
    quiet = vps.book_fields(dict(VPS_FPT, g1="0.0|0|i", g4="ATO|1200|i", lot=0, side=None, fBVol="0"))
    assert quiet["bids"][0] == {"price": 47450, "volume": 40200} and len(quiet["bids"]) == 2
    assert quiet["asks"][0] == {"price": None, "volume": 12000, "label": "ATO"}
    assert quiet["volume"] is None and quiet["last_side"] is None and quiet["foreign"]["buy_volume"] == 0


class FakeResp:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body

    def json(self):
        return self._body


def test_order_book_caches_and_backs_off_when_blocked(monkeypatch):
    feed = VpsFeed()
    paths, now = [], [1000.0]
    monkeypatch.setattr(vps.time, "monotonic", lambda: now[0])

    def fake_get(url, timeout):
        paths.append(url.rsplit("/", 1)[-1])
        return FakeResp(200, [VPS_FPT])

    feed._http.get = fake_get
    assert feed.order_book("fpt")["price"] == 47500
    now[0] += vps.BOOK_TTL - 0.5
    feed.order_book("FPT")
    assert paths == ["FPT"]  # còn trong BOOK_TTL: không hỏi lại
    now[0] += 1
    assert feed.order_book("VNM") is None  # VPS không trả mã này
    feed.order_book("FPT")
    assert paths == ["FPT", "VNM", "FPT"]
    # Bị chặn: không hỏi lại trong BLOCKED_WAIT giây.
    feed._http.get = lambda url, timeout: (paths.append("blocked"), FakeResp(429, None))[1]
    now[0] += vps.BOOK_TTL
    with pytest.raises(VpsBlocked):
        feed.order_book("FPT")
    now[0] += 60
    with pytest.raises(VpsBlocked):
        feed.order_book("FPT")
    assert paths.count("blocked") == 1


# ---------- Nhật ký lệnh khớp có chiều (DNSE) ----------
def rest_row(hms, price, qty, total, side, milli=0):
    return {"symbol": "FPT", "matchPrice": price, "matchQtty": qty, "totalVolumeTraded": total, "side": side,
            "time": f"{DAY} {hms}.{milli:03d}"}


class SidedRest:
    def __init__(self, rows, fail=False):
        self.rows, self.fail, self.calls = rows, fail, []

    def trades(self, symbol, start, end, board="G1"):
        self.calls.append((start, end))
        if self.fail:
            raise DnseError("rest down")
        return [r for r in self.rows if start * 1000 <= dnse.epoch_ms(r["time"]) <= end * 1000 + 999]


def test_tape_trade_with_side():
    row = rest_row("09:15:01", 47.1, 10, 110, "SELL", 95)
    assert dnse.tape_trade(row) == (ms("09:15:01", 95), 47100, 100, 1100)
    assert dnse.tape_trade(row, with_side=True) == (ms("09:15:01", 95), 47100, 100, 1100, "S")
    assert dnse.tape_trade(dict(row, side="BUY"), with_side=True)[4] == "B"
    assert dnse.tape_trade(dict(row, side=None), with_side=True)[4] is None


def test_day_trades_loads_by_rest_and_throttles(monkeypatch):
    rows = [rest_row("09:15:01", 47.1, 10, 10, "SELL"), rest_row("09:20:00", 47.2, 5, 15, "BUY")]
    rest = SidedRest(rows)
    s = dnse.DnseStream("key", "secret", rest=rest)
    s._ensure_started = lambda: None
    s._clock = lambda: ms("10:00:00") / 1000
    now = [500.0]
    monkeypatch.setattr(dnse.time, "monotonic", lambda: now[0])
    day, trades = s.day_trades("FPT")
    assert day == DAY and [tr[4] for tr in trades] == ["S", "B"] and trades[1][2] == 50
    assert s._tapes == {}  # nhật ký nến giây không bị đụng tới
    rows.append(rest_row("09:30:00", 47.3, 1, 16, "BUY"))
    assert len(s.day_trades("FPT")[1]) == 2 and len(rest.calls) == 1  # chưa đủ SIDED_SYNC_EVERY giây
    now[0] += dnse.SIDED_SYNC_EVERY
    assert len(s.day_trades("FPT")[1]) == 3
    assert rest.calls[-1][0] == ms("09:20:00") // 1000  # chỉ tải tiếp từ lệnh cuối đã có
    # REST lỗi: báo lỗi, lần sau hỏi lại ngay chứ không chờ hết SIDED_SYNC_EVERY.
    rest.fail = True
    now[0] += dnse.SIDED_SYNC_EVERY
    with pytest.raises(DnseError):
        s.day_trades("FPT")
    rest.fail = False
    assert len(s.day_trades("FPT")[1]) == 3


# ---------- API ----------
class FakeHistory:
    def __init__(self, fail=False):
        self.fail = fail

    def ratios_cached(self, code, codes):
        if self.fail:
            raise HistoryError("vndirect down")
        return dict(RATIOS_FPT) if code == "FPT" else {}

    def foreign_flow(self, code, days):
        return [{"date": "2026-12-24", "net_value": 1}]

    def proprietary_flow(self, code, days):
        return []

    def cash_dividends(self, code):
        return []

    def trading_values(self, code, days):
        return [{"date": "2026-12-24", "match_value": 350220110000, "deal_value": None}]


class FakeFeed:
    def __init__(self, fail=False):
        self.fail = fail

    def order_book(self, symbol):
        if self.fail:
            raise VpsBlocked("VPS từ chối (HTTP 429)")
        return vps.book_fields(dict(VPS_FPT, sym=symbol)) if symbol == "FPT" else None


class FakeTrades:
    def __init__(self, fail=False):
        self.fail = fail

    def day_trades(self, symbol):
        if self.fail:
            raise DnseError("rest down")
        return DAY, [trade("10:00:00", 47100, 100, "B"), trade("10:00:01", 47000, 300, "S")]


@pytest.fixture
def app():
    app = create_app()
    app.config["TESTING"] = True
    app.extensions["history"] = FakeHistory()
    app.extensions["vps"] = FakeFeed()
    app.extensions["dnse"] = FakeTrades()
    return app


def test_panel_overview_route(app):
    c = app.test_client()
    body = c.get("/api/panel/overview/hose:fpt").get_json()
    assert body["ticker"] == "HOSE:FPT" and body["source"] == "VNDirect"
    assert body["profile"]["pe"] == 8.6793 and body["foreign"] == [{"date": "2026-12-24", "net_value": 1}]
    assert body["trading"] == [{"date": "2026-12-24", "match_value": 350220110000, "deal_value": None}]
    assert c.get("/api/panel/overview/NASDAQ:AAPL").status_code == 400
    app.extensions["history"] = FakeHistory(fail=True)
    assert c.get("/api/panel/overview/HOSE:FPT").status_code == 502


def test_panel_book_route(app):
    c = app.test_client()
    body = c.get("/api/panel/book/HOSE:FPT").get_json()
    assert body["source"] == "VPS" and body["book"]["bids"][0]["price"] == 47500
    assert c.get("/api/panel/book/HOSE:VNM").get_json()["book"] is None
    app.extensions["vps"] = FakeFeed(fail=True)
    res = c.get("/api/panel/book/HOSE:FPT")
    assert res.status_code == 502 and "VPS" in res.get_json()["error"]
    app.extensions["vps"] = None
    assert c.get("/api/panel/book/HOSE:FPT").status_code == 503


def test_panel_trades_route(app):
    c = app.test_client()
    body = c.get("/api/panel/trades/HOSE:FPT").get_json()
    assert body["source"] == "DNSE" and body["day"] == DAY
    assert (body["buy_volume"], body["sell_volume"], body["poc"]) == (100, 300, 47000)
    assert body["tape"][0]["side"] == "S"
    app.extensions["dnse"] = FakeTrades(fail=True)
    assert c.get("/api/panel/trades/HOSE:FPT").status_code == 502
    app.extensions["dnse"] = None
    assert c.get("/api/panel/trades/HOSE:FPT").status_code == 503
    assert c.get("/api/panel/trades/BINANCE:BTCUSDT").status_code == 400
