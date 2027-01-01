"""Bảng điện (services/board.py, ssi.py, phần bảng giá của vps.py). Không gọi mạng; mẫu lấy từ số thật phiên 31/12/2026."""

import io
import json
import zipfile
from datetime import datetime

import pytest

from app import create_app
from app.config import Config
from app.services import board, ssi, vps
from app.services.home import VN_TZ
from app.services.ssi import SsiClient, SsiError

ACB = {"stockSymbol": "ACB", "exchange": "hose", "stockType": "s", "companyNameVi": "Ngân hàng Á Châu", "tradingDate": "20261231",
       "ceiling": 20250, "floor": 17650, "refPrice": 18950, "best1Bid": 18900, "best1BidVol": 59000, "best2Bid": 18850, "best2BidVol": 53300,
       "best3Bid": 18800, "best3BidVol": 64300, "best1Offer": 18950, "best1OfferVol": 287200, "best2Offer": 19000, "best2OfferVol": 484200,
       "best3Offer": 19050, "best3OfferVol": 87100, "matchedPrice": 18850, "matchedVolume": 5300, "highest": 19000, "lowest": 18850,
       "nmTotalTradedQty": 4040700, "nmTotalTradedValue": 76611340000, "buyForeignQtty": 4010100, "sellForeignQtty": 160600,
       "remainForeignQtty": 472952556}
QUIET = {"stockSymbol": "AGG", "exchange": "hose", "stockType": "s", "tradingDate": "20261231", "refPrice": 15000, "ceiling": 16050, "floor": 13950}
WARRANT = {"stockSymbol": "CACB2622", "exchange": "hose", "stockType": "w", "companyNameVi": "Chứng quyền ACB", "refPrice": 80, "matchedPrice": 40,
           "underlyingSymbol": "ACB", "maturityDate": "11/02/2027", "exercisePrice": 21000, "exerciseRatio": "2:1", "tradingDate": "20261231"}
FUTURE = {"sym": "41I1H1000", "c": 1794.3, "f": 1559.7, "r": 1677, "lastPrice": 1675, "lastVolume": 3, "lot": 173742, "avePrice": "1680.83",
          "highPrice": "1687.5", "lowPrice": "1673.2", "g1": "1675.0|52|d", "g4": "1675.4|2|d", "fBVol": "4828", "fSVolume": "5525",
          "fRoom": "0", "matureDate": "21/01/2027"}
BOND = {"sym": "CII425021", "c": 999999.999, "f": 0, "r": 81, "lastPrice": 91.101, "lastVolume": 200, "lot": 250, "avePrice": "91.08",
        "g1": "82.0|1|i", "g4": "91.101|300|i", "fBVol": "250", "fRoom": "17193528.00"}
INDEX = {"mc": "10", "vol": 652638560, "value": 11600704.646, "cIndex": 1579.95, "oIndex": 1574.46, "ot": "5.49|0.35%|11600704.646|239|233|79"}
LIVE = datetime(2026, 12, 31, 10, 0, tzinfo=VN_TZ)  # thứ Năm, trong phiên
LISTING = [{"symbol": "41I1H1000", "name": "VN30 Index Futures 012027", "exchange": "HNX", "type": "D"},
           {"symbol": "CII425021", "name": "Trái phiếu CII", "exchange": "HNX", "type": "T"},
           {"symbol": "OLD1", "name": "Đã đáo hạn", "exchange": "HNX", "type": "T"}]


def as_dict(data, i=0):
    return dict(zip(data["fields"], data["rows"][i]))


class FakeSsi:
    def __init__(self):
        self.data = {"/stock/group/VN30": [ACB, QUIET], "/stock/exchange/hose": [ACB, QUIET], "/stock/cw/hose": [WARRANT],
                     "/stock/exchange/upcom": [{**ACB, "stockSymbol": "ABB", "exchange": "upcom"}]}
        self.calls, self.down = [], False

    def rows(self, path):
        self.calls.append(path)
        if self.down:
            raise SsiError("SSI từ chối (HTTP 403)")
        return [ssi.row_fields(d) for d in self.data[path]]


class FakeVps:
    def __init__(self):
        self.asked, self.down = [], False

    def listing(self):
        return LISTING

    def index_board(self):
        if self.down:
            raise vps.VpsError("VPS lỗi")
        return {"VNINDEX": vps.board_index_fields(INDEX)}

    def board_rows(self, symbols, kind="stock"):
        if self.down:
            raise vps.VpsError("VPS lỗi")
        self.asked.append((list(symbols), kind))
        raw = {"future": [FUTURE], "bond": [BOND], "stock": [{"sym": "ACB", "r": 18.95, "lastPrice": 19, "lot": 404080, "g1": "18.95|10|e"}]}[kind]
        return [vps.board_fields(d, kind) for d in raw]


class FakeHome:
    def listing_info(self):
        return {"ACB": ("Ngân hàng", "ACB", 9.7e13), "ABB": ("Ngân hàng", "ABB", 1e13), "AGG": ("BĐS_TM", "An Gia", None)}

    def listing_shares(self):
        return {"ACB": 5_136_656_599}

    def market(self):
        row = {"name": "x", "ticker": "x", "pct": 0.3, "up": 1, "flat": 2, "down": 3, "ceil": 4, "floor": 5, "close": 1579.0, "change": 5.0,
               "volume": 506_516_162.0, "match": 9e12, "all_volume": 652_000_000.0, "all_value": 11.6e12}
        return {"session": "2026-12-31", "stale": False, "basis": {"future": 1675.0, "basis": -0.5}, "total": {"deal": 3e12, "foreign": 3e11},
                "rows": [{**row, "code": "VNINDEX"}, {**row, "code": "UPCOM", "all_value": 1e12}]}

    def chart(self, code, days):
        return {"ref": 1574.0, "candles": []}

    def session_stocks(self):
        base = {"exchange": "HOSE", "name": "x", "group": "Khác", "cap": None, "ref": 10000.0, "price": 10100.0, "pct": 1.0, "volume": 100.0,
                "match": 1e6, "high": 10100.0, "low": 10000.0, "ceiling": 10700.0, "floor": 9300.0}
        return "2026-12-31", [{**base, "symbol": s, "ticker": f"HOSE:{s}", "deal": d, "deal_volume": d / 1e4}
                              for s, d in (("AAA", 0.0), ("BBB", 1e9), ("CCC", 5e9))]


@pytest.fixture
def svc():
    s = board.BoardService(FakeSsi(), FakeVps(), FakeHome(), now=lambda: LIVE)
    return s


def expire(svc):
    for s in svc._sources.values():
        s.until = 0


def test_ssi_row_keeps_full_units_and_missing_numbers_are_none():
    r = ssi.row_fields(ACB)
    assert (r["price"], r["volume"], r["bids"][0], r["asks"][2], r["day"]) == (18850, 4040700, (18900, 59000), (19050, 87100), "2026-12-31")
    q = ssi.row_fields(QUIET)
    assert q["price"] is None and q["bids"] == [(None, None)] * 3 and q["foreign_buy"] is None


def test_vps_units_differ_for_futures_and_bonds():
    f = vps.board_fields(FUTURE, "future")
    assert (f["price"], f["volume"], f["bids"][0], f["info"]) == (1675, 173742, (1675, 52), "ĐH 21/01/2027")
    b = vps.board_fields(BOND, "bond")
    assert (b["price"], b["volume"], b["foreign_buy"], b["ceiling"], b["floor"]) == (91101, 250, 250, None, None)
    assert b["value"] == 250 * 91080  # khớp fBValue 22.770.750 đ của VPS
    s = vps.board_fields({"sym": "FPT", "lastPrice": 44.05, "lot": 581680, "g1": "44.0|49630|d"})
    assert (s["price"], s["volume"], s["bids"][0]) == (44050, 5816800, (44000, 496300))


def test_row_has_change_group_and_ticker(svc):
    data = svc.read("VN30")
    r = as_dict(data)
    assert (r["ticker"], r["change"], r["pct"], r["group"], r["cap"]) == ("HOSE:ACB", -100, -0.53, "Ngân hàng", 5_136_656_599 * 18_850)
    assert data["full"] and data["source"] == "SSI" and data["session"] == "2026-12-31" and data["phase"] == "Khớp lệnh liên tục"
    assert as_dict(data, 1)["change"] is None


def test_second_read_only_sends_rows_that_changed(svc):
    first = svc.read("VN30")
    expire(svc)
    same = svc.read("VN30", since=first["seq"])
    assert not same["full"] and same["rows"] == []
    svc.ssi.data["/stock/group/VN30"] = [{**ACB, "matchedPrice": 19000}, QUIET]
    expire(svc)
    delta = svc.read("VN30", since=same["seq"])
    assert not delta["full"] and [r[1] for r in delta["rows"]] == ["ACB"] and as_dict(delta)["price"] == 19000
    svc.ssi.data["/stock/group/VN30"] = [QUIET]  # mã ra khỏi rổ: phải gửi lại cả bảng
    expire(svc)
    assert svc.read("VN30", since=delta["seq"])["full"]
    assert svc.read("VN30", since=2**52)["full"], "seq của server khác: gửi lại cả bảng"


def test_viewers_share_one_request_until_it_expires(svc):
    for _ in range(5):
        svc.read("VN30")
    assert svc.ssi.calls == ["/stock/group/VN30"]


def test_ssi_down_falls_back_to_vps_and_says_so(svc):
    svc.read("VN30")
    svc.ssi.down = True
    expire(svc)
    data = svc.read("VN30")
    assert data["source"] == "VPS" and "SSI đang lỗi" in data["fallback"]
    assert svc.vps.asked == [(["ACB", "AGG"], "stock")]
    assert as_dict(data)["price"] == 19000 and as_dict(data)["name"] == "Ngân hàng Á Châu"
    expire(svc)
    svc.read("VN30")
    assert len(svc.ssi.calls) == 2, "SSI vừa lỗi: chưa tới lúc thử lại"


def test_both_sources_down_keeps_the_last_board(svc):
    svc.read("VN30")
    svc.ssi.down = svc.vps.down = True
    expire(svc)
    data = svc.read("VN30")
    assert data["rows"] and "VPS lỗi" in data["stale"]
    with pytest.raises(board.BoardError):
        svc.read("ODD")


def test_futures_and_bonds_come_from_vps(svc):
    f = as_dict(svc.read("FUTURE"))
    assert (f["ticker"], f["name"], f["group"]) == ("PS:41I1H1000", "HĐTL VN30 tháng 01/2027", "HĐTL VN30 tháng 01/2027 · ĐH 21/01/2027")
    assert as_dict(svc.read("BOND"))["ticker"] == "TP:CII425021"
    expire(svc)
    svc.read("BOND")
    assert svc.vps.asked[-2:] == [(["CII425021", "OLD1"], "bond"), (["CII425021"], "bond")], "lần sau bỏ mã đã đáo hạn"


def test_sector_and_watchlist_join_the_floors(svc):
    assert [r[0] for r in svc.read("NGANH:Ngân hàng")["rows"]] == ["HOSE:ACB", "UPCOM:ABB"]
    data = svc.read("LIST", ["UPCOM:ABB", "HNX:AGG", "HOSE:CACB2622", "NASDAQ:AAPL", "HOSE:KHONGCO"][:4])
    assert [r[0] for r in data["rows"]] == ["UPCOM:ABB", "HOSE:AGG", "HOSE:CACB2622"]  # mã HNX cũ nay ở HOSE
    assert as_dict(data, 2)["group"] == "ACB · ĐH 11/02/2027"
    assert svc.read("LIST", [])["rows"] == []


def test_deals_are_sorted_by_value(svc):
    data = svc.read("DEAL")
    assert [r[1] for r in data["rows"]] == ["CCC", "BBB"] and as_dict(data)["deal_value"] == 5e9 and as_dict(data)["deal_volume"] == 5e5


def test_orders_without_a_price_are_ato_or_atc_orders():
    r = ssi.row_fields({**QUIET, "best1Bid": 0, "best1BidVol": 1000})
    assert board.pack(r, None, board.auction(LIVE.replace(hour=14, minute=35)))[board.FIELDS.index("b1")] == "ATC"
    assert board.pack(r, None, None)[board.FIELDS.index("b1")] is None


@pytest.mark.parametrize("day,at,name", [
    ("2026-12-31", (9, 5), "ATO"), ("2026-12-31", (12, 0), "Nghỉ trưa"), ("2026-12-31", (14, 31), "ATC"), ("2026-12-31", (16, 0), "Đóng cửa"),
    ("2026-12-30", (8, 50), "Trước giờ mở cửa"), ("2026-12-30", (10, 0), "Không có phiên hôm nay")])
def test_phase(day, at, name):
    assert board.phase(day, LIVE.replace(hour=at[0], minute=at[1])) == name


def test_holiday_polls_slowly(svc):
    svc._now = lambda: datetime(2027, 1, 1, 10, 30, tzinfo=VN_TZ)
    svc.read("VN30")
    import time
    assert svc._sources["VN30"].until - time.monotonic() > 30


class Resp:
    def __init__(self, status, body=None):
        self.status_code, self.body = status, body

    def json(self):
        return json.loads(json.dumps(self.body))


def test_ssi_client_stops_calling_when_blocked(monkeypatch):
    c, calls = SsiClient(), []
    monkeypatch.setattr(c._http, "get", lambda url, timeout: calls.append(url) or Resp(403))
    for _ in range(3):
        with pytest.raises(SsiError):
            c.rows("/stock/group/VN30")
    assert len(calls) == 1


def test_ssi_client_reads_warrants_and_rejects_an_empty_list(monkeypatch):
    c = SsiClient()
    monkeypatch.setattr(c._http, "get", lambda url, timeout: Resp(200, {"data": {"coveredWarrantData": [WARRANT]}}))
    assert c.rows("/stock/cw/hose")[0]["kind"] == "cw"
    monkeypatch.setattr(c._http, "get", lambda url, timeout: Resp(200, {"data": []}))
    with pytest.raises(SsiError):
        c.rows("/stock/exchange/hnx")


def test_api(tmp_path, svc):
    cfg = type("Cfg", (Config,), {"DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "t.db"), "TESTING": True, "AUTH_ENABLED": False,
                                  "DNSE_API_KEY": "", "DNSE_API_SECRET": ""})
    app = create_app(cfg)
    app.extensions["board"] = svc
    c = app.test_client()
    data = c.get("/api/board?view=VN30").get_json()
    assert len(data["rows"]) == 2 and len(data["rows"][0]) == len(data["fields"])
    assert c.get("/api/board?view=HNX").status_code == 400
    assert c.get("/api/board?view=LIST&symbols=hong").status_code == 400
    assert c.get("/api/board/views").get_json()["sectors"] == [{"name": "BĐS_TM", "count": 1}, {"name": "Ngân hàng", "count": 2}]
    res = c.get("/api/board/export?view=VN30")
    assert "bang-gia-vn30-2026-12-31.xlsx" in res.headers["Content-Disposition"]
    assert "ACB" in zipfile.ZipFile(io.BytesIO(res.data)).read("xl/worksheets/sheet1.xml").decode("utf8")
    svc.ssi.down = svc.vps.down = True
    assert c.get("/api/board?view=ETF").status_code == 502


# ---------- Dải chỉ số, khối Top ----------
def test_index_strip_counts_deals_like_the_brokers(svc):
    data = svc.indexes()
    vn = data["items"][0]
    assert (vn["close"], vn["change"], vn["pct"]) == (1579.95, 5.49, 0.35)
    assert (vn["volume"], vn["value"]) == (652_638_560, 11_600_704_646_000)  # cả thỏa thuận; chỉ khớp lệnh là 506.516.162
    assert (vn["up"], vn["down"], vn["flat"], vn["ceil"]) == (239, 233, 79, 4)
    assert data["total"]["value"] == 11_600_704_646_000 + 10**12 and data["total"]["up"] == 240
    assert data["source"] == "VPS" and "fallback" not in data


def test_index_strip_falls_back_to_vndirect_and_says_so(svc):
    svc.vps.down = True
    data = svc.indexes()
    assert data["items"][0]["volume"] == 652_000_000 and data["source"] == "VNDirect"
    assert "VPS lỗi" in data["fallback"]


def test_market_cap_follows_the_running_price(svc):
    row = as_dict(svc.read("VN30"))
    assert row["cap"] == 5_136_656_599 * 18_850  # không phải 97.000 tỷ đang nằm trong kho


def test_auction_shows_the_expected_price():
    raw = {**ACB, "expectedMatchedPrice": 19100, "expectedMatchedVolume": 1_171_700}
    assert ssi.row_fields({**raw, "session": "LO"})["price"] == 18850
    live = ssi.row_fields({**raw, "session": "ATC"})
    assert (live["price"], live["last"], live["expected"]) == (19100, 1_171_700, True)


def test_top_lists_split_by_direction_and_skip_thin_trading(svc):
    base = {**ACB, "refPrice": 10000, "nmTotalTradedValue": 5e9}
    svc.ssi.data["/stock/exchange/hose"] = [
        {**base, "stockSymbol": "AAA", "matchedPrice": 10300, "buyForeignValue": 3e9, "sellForeignValue": 1e9},
        {**base, "stockSymbol": "BBB", "matchedPrice": 10700, "nmTotalTradedValue": 5e6},  # trần nhưng gần như không khớp
        {**base, "stockSymbol": "CCC", "matchedPrice": 9500, "nmTotalTradedValue": 9e9, "sellForeignValue": 4e9}]
    lists = {x["key"]: [(r["symbol"], r["value"]) for r in x["rows"]] for x in svc.top()["lists"]}
    assert lists["gain"] == [("AAA", 5e9)] and lists["loss"] == [("CCC", 9e9)]
    assert [s for s, _ in lists["value"]] == ["CCC", "AAA", "BBB"]
    assert lists["fbuy"] == [("AAA", 2e9)] and lists["fsell"] == [("CCC", -4e9)]
