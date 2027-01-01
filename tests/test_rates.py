"""Lãi suất: TradingViewClient.rates, daily_history, QuoteStream (websocket giả), services/rates.py và /api/rates*
(không gọi mạng)."""

import json
import time

import pytest

from app import create_app, db
from app.config import Config
from app.services import rates as rt
from app.services import tradingview as tvmod
from app.services.dulieukinhte import TABLES as DLKT_TABLES
from app.services.dulieukinhte import DlktError
from app.services.bankreports import BankReportsError
from app.services.cafef import CafefError
from app.services.stockbiz import StockbizError
from tests.test_api import active_tab
from app.services.tradingview import (
    RATE_FIELDS,
    QuoteStream,
    QuoteWatcher,
    TradingViewClient,
    TradingViewError,
    ws_pack,
    ws_unpack,
)

DAY = 86400
D_2026_12_25 = 1798156800  # 00:00 UTC ngày 25/12/2026

# Cột theo thứ tự RATE_FIELDS, chép từ phản hồi thật của scanner "global" ngày 26/12/2026.
VN10Y = ["VN10Y", "Vietnam 10 Year Government Bonds Yield", 4.5001, -0.0049000000000001265, -0.11985351237376206,
         -1.5919875789980096, 8.20149074296706, 4.5881, 4.16, "streaming", 1798203426, "market", "bond"]
USINTR = ["USINTR", "United States Interest Rate", 4.25, 0.25, None, None, None, None, None, "streaming", 1797837927,
          None, "economic"]
RAW = {"totalCount": 2, "data": [{"s": "TVC:VN10Y", "d": VN10Y}, {"s": "ECONOMICS:USINTR", "d": USINTR}]}


def quotes():
    return TradingViewClient._parse_rows(RAW, RATE_FIELDS)


# ---------- Scanner ----------
def test_rates_asks_global_scanner_and_names_fields(monkeypatch):
    sent = []
    tv = TradingViewClient(cache_ttl=0)
    monkeypatch.setattr(tv, "_request", lambda method, url, **kw: sent.append((method, url, kw["json"])) or RAW)
    rows = tv.rates(["TVC:VN10Y", "ECONOMICS:USINTR"])

    method, url, payload = sent[0]
    assert (method, url) == ("POST", "https://scanner.tradingview.com/global/scan")
    assert payload["columns"] == list(RATE_FIELDS)
    assert rows[0]["ticker"] == "TVC:VN10Y" and rows[0]["price"] == 4.5001


def test_rates_without_tickers_does_not_call(monkeypatch):
    tv = TradingViewClient(cache_ttl=0)
    monkeypatch.setattr(tv, "_request", lambda *a, **k: pytest.fail("không được gọi mạng"))
    assert tv.rates([]) == []


# ---------- Websocket biểu đồ ----------
def frame(*payloads):
    return "".join(f"~m~{len(p)}~m~{p}" for p in payloads)


def msg(m, p):
    return json.dumps({"m": m, "p": p})


def test_ws_pack_and_unpack_by_length():
    packed = ws_pack("create_series", ["cs_x", "s1"])
    assert packed == '~m~39~m~{"m":"create_series","p":["cs_x","s1"]}'
    # Nội dung chứa "~m~" vẫn tách đúng vì tách theo độ dài
    assert ws_unpack(frame("~h~3", "a~m~b", "{}")) == ["~h~3", "a~m~b", "{}"]
    assert ws_unpack("rác") == []


def test_days_puts_bar_on_trading_day_at_midnight_utc():
    raw = [
        [1798149600.0, 4.5046, 4.5046, 4.5001, 4.5001],  # TVC:VN10Y: 22:00 UTC 24/12 = 17:00 New York, phiên ngày 25/12
        [1798070400.0, 5.0, 5.1, 4.9, 5.02],  # TVC:US10Y: 00:00 UTC 24/12, phiên ngày 24/12
        [1798070400.0, 5.0, 5.1, 4.9, 5.03],  # trùng ngày: giữ nến sau
        ["x", 1, 2, 3, 4],  # hỏng: bỏ
    ]
    out = tvmod._days(raw)
    assert [b["time"] for b in out] == [D_2026_12_25 - DAY, D_2026_12_25]
    assert out[0]["close"] == 5.03 and out[1]["close"] == 4.5001 and out[1]["low"] == 4.5001


class FakeWS:
    """Kết nối websocket giả: trả lần lượt các khung, ghi lại mọi gói đã gửi."""

    def __init__(self, frames):
        self.frames = list(frames)
        self.sent = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def send(self, data):
        self.sent.append(data)

    def recv(self, timeout=None):
        if not self.frames:
            raise TimeoutError
        return self.frames.pop(0)


def fake_client(frames, calls):
    tv = TradingViewClient(cache_ttl=15)

    def connect(url, **kwargs):
        ws = FakeWS(frames)
        calls.append((url, kwargs, ws))
        return ws

    tv._ws_connect = connect
    return tv


def test_daily_history_reads_bars_answers_heartbeat_and_caches():
    bars = {"s1": {"s": [{"i": 0, "v": [1798149600.0, 4.5046, 4.5046, 4.5001, 4.5001, 0]}]}}
    frames = [
        frame('{"session_id":"x","timestamp":1,"release":"r"}'),  # gói chào, không phải {"m": ...}
        frame("~h~1", msg("symbol_resolved", ["cs", "sym_1", {"timezone": "America/New_York"}])),
        frame(msg("timescale_update", ["cs", bars])),
        frame(msg("series_completed", ["cs", "s1", "streaming"])),
    ]
    calls = []
    tv = fake_client(frames, calls)
    out = tv.daily_history("TVC:VN10Y")

    assert out == [{"time": D_2026_12_25, "open": 4.5046, "high": 4.5046, "low": 4.5001, "close": 4.5001}]
    url, kwargs, ws = calls[0]
    assert url == tvmod.CHART_WS_URL and kwargs["origin"] == "https://www.tradingview.com"
    sent = [json.loads(ws_unpack(s)[0]) for s in ws.sent if '"m"' in s]
    assert [m["m"] for m in sent] == ["set_auth_token", "chart_create_session", "resolve_symbol", "create_series"]
    assert json.loads(sent[2]["p"][2][1:])["symbol"] == "TVC:VN10Y"
    assert sent[3]["p"][4:6] == ["1D", tvmod.HISTORY_BARS]
    assert "~m~4~m~~h~1" in ws.sent  # nhịp tim gửi lại y nguyên

    assert tv.daily_history("TVC:VN10Y") == out
    assert len(calls) == 1  # lần hai lấy từ cache


def test_intraday_history_keeps_open_time_asks_resolution_and_caches_per_resolution():
    # Hai nến 1 giờ cùng một ngày: không gộp theo ngày như daily_history; trùng giờ thì giữ nến sau
    bars = {"s1": {"s": [{"i": 0, "v": [1798149600.0, 4.50, 4.51, 4.49, 4.50, 0]},
                         {"i": 1, "v": [1798153200.0, 4.50, 4.52, 4.50, 4.51, 0]},
                         {"i": 1, "v": [1798153200.0, 4.50, 4.53, 4.50, 4.52, 0]}]}}
    frames = [frame(msg("timescale_update", ["cs", bars])), frame(msg("series_completed", ["cs", "s1", "streaming"]))]
    calls = []
    tv = fake_client(frames, calls)
    out = tv.intraday_history("TVC:DXY", "60")
    assert out == [{"time": 1798149600, "open": 4.50, "high": 4.51, "low": 4.49, "close": 4.50},
                   {"time": 1798153200, "open": 4.50, "high": 4.53, "low": 4.50, "close": 4.52}]
    sent = [json.loads(ws_unpack(s)[0]) for s in calls[0][2].sent if '"m"' in s]
    assert sent[3]["p"][4:6] == ["60", tvmod.INTRADAY_BARS]
    assert tv.intraday_history("TVC:DXY", "60") == out and len(calls) == 1  # lần hai lấy từ cache

def test_daily_history_symbol_error_and_timeout_raise():
    tv = fake_client([frame(msg("symbol_error", ["cs", "sym_1", "invalid symbol"]))], [])
    with pytest.raises(TradingViewError, match="symbol_error"):
        tv.daily_history("TVC:KHONGCO")
    tv = fake_client([], [])  # không có khung nào: hết giờ chờ
    with pytest.raises(TradingViewError, match="không trả đủ lịch sử"):
        tv.daily_history("TVC:VN10Y")


def test_daily_history_connection_error_raises():
    tv = TradingViewClient(cache_ttl=0)

    def refuse(url, **kwargs):
        raise OSError("connection refused")

    tv._ws_connect = refuse
    with pytest.raises(TradingViewError, match="Không gọi được TradingView"):
        tv.daily_history("TVC:VN10Y")


# ---------- Báo giá realtime (QuoteStream) ----------
# Gói qsd thật của TVC:VN10Y ngày 26/12/2026 (phiên 25/12 đã đóng), chỉ giữ trường QUOTE_FIELDS.
VN10Y_QSD = {"n": "TVC:VN10Y", "s": "ok", "v": {
    "open_time": 1798156800, "open_price": 4.5046, "lp": 4.5001, "high_price": 4.5046, "low_price": 4.5001,
    "ch": -0.005, "current_session": "out_of_session", "lp_time": 1798173001}}


def qsd(data):
    return msg("qsd", ["qs_x", data])


def test_quote_stream_merges_partial_updates_and_builds_day_bar():
    qs = QuoteStream(["TVC:VN10Y", "TVC:US10Y"])
    assert qs._handle(qsd(VN10Y_QSD)) == {"TVC:VN10Y"}
    assert qs._handle(qsd(VN10Y_QSD)) == set()  # không đổi gì: người xem không bị báo
    assert qs._handle(qsd({"n": "TVC:VN10Y", "s": "ok", "v": {"trade_loaded": True}})) == set()  # trường không theo dõi
    assert qs._handle(qsd({"n": "TVC:VN10Y", "s": "ok", "v": {"lp": 4.52}})) == {"TVC:VN10Y"}  # chỉ gửi trường vừa đổi
    assert qs.quote("TVC:VN10Y") == {
        "price": 4.52, "change": -0.005, "time": 1798173001, "session": "out_of_session",
        # số cuối vượt cao nhất cũ (gói cao nhất mới chưa tới) thì cao nhất là số cuối
        "bar": {"time": D_2026_12_25, "open": 4.5046, "high": 4.52, "low": 4.5001, "close": 4.52},
    }
    assert qs._handle(qsd({"n": "TVC:KHAC", "s": "ok", "v": {"lp": 1.0}})) == set()  # mã không theo dõi
    assert qs._handle(qsd({"n": "TVC:US10Y", "s": "error", "v": {}})) == set()
    assert qs.quote("TVC:US10Y") is None
    assert qs._handle('{"session_id":"x"}') == set()  # gói chào
    with pytest.raises(TradingViewError, match="critical_error"):
        qs._handle(msg("critical_error", ["qs_x", "lỗi"]))


def test_quote_bar_uses_trading_day_like_history():
    # TVC:US10Y mở phiên 23:00 UTC hôm trước: nến thuộc ngày hôm sau, như _days của lịch sử
    assert tvmod._quote_bar({"open_time": D_2026_12_25 - 3600, "lp": 5.0}) == {
        "time": D_2026_12_25, "open": 5.0, "high": 5.0, "low": 5.0, "close": 5.0}
    assert tvmod._quote_bar({"open_time": D_2026_12_25}) is None  # chưa có số
    assert tvmod._quote_bar({"lp": 5.0}) is None  # chưa có giờ mở phiên


class FakeQuoteWS(FakeWS):
    """Như FakeWS; hết khung thì chờ một chút rồi báo hết giờ, như recv(timeout) thật."""

    def recv(self, timeout=None):
        if not self.frames:
            time.sleep(0.005)
            raise TimeoutError
        return self.frames.pop(0)


def wait_until(cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.005)
    return False


def test_quote_stream_connects_on_first_watcher_and_closes_when_idle():
    conns = []

    def connect(url, **kwargs):
        ws = FakeQuoteWS([frame("~h~1"), frame(qsd(VN10Y_QSD))])
        conns.append((url, kwargs, ws))
        return ws

    qs = QuoteStream(["TVC:VN10Y"], connect=connect, idle_timeout=0, poll=0.01)
    assert conns == [] and qs.status()["state"] == "idle"  # chưa ai xem: không kết nối
    w = qs.subscribe()
    seen = set()
    assert wait_until(lambda: seen.update(w.wait(0.05)[0]) or "TVC:VN10Y" in seen)
    assert qs.quote("TVC:VN10Y")["price"] == 4.5001 and qs.status() == {"state": "connected", "error": None}

    url, kwargs, ws = conns[0]
    assert url == tvmod.CHART_WS_URL and kwargs["origin"] == "https://www.tradingview.com"
    sent = [json.loads(ws_unpack(s)[0]) for s in ws.sent if '"m"' in s]
    assert [m["m"] for m in sent] == ["set_auth_token", "quote_create_session", "quote_set_fields", "quote_add_symbols"]
    assert sent[2]["p"][1:] == list(tvmod.QUOTE_FIELDS) and sent[3]["p"][1:] == ["TVC:VN10Y"]
    assert "~m~4~m~~h~1" in ws.sent  # nhịp tim gửi lại y nguyên

    qs.unsubscribe(w)
    assert wait_until(lambda: qs._thread is None)
    assert qs.status()["state"] == "idle" and qs.quote("TVC:VN10Y") is None  # đóng thì bỏ số cũ
    assert len(conns) == 1


def test_quote_stream_reconnects_after_error_and_silence():
    conns = []

    def connect(url, **kwargs):
        conns.append(url)
        if len(conns) == 1:
            raise OSError("connection refused")
        if len(conns) == 2:
            return FakeQuoteWS([])  # không gửi gì, kể cả nhịp tim: quá `silence` giây thì nối lại
        return FakeQuoteWS([frame(qsd(VN10Y_QSD))])

    qs = QuoteStream(["TVC:VN10Y"], connect=connect, idle_timeout=0, silence=0.05, retry=(0,), poll=0.01)
    states = []
    set_status = qs._set_status
    qs._set_status = lambda state, error=None: (states.append(state), set_status(state, error))
    w = qs.subscribe()
    assert wait_until(lambda: qs.quote("TVC:VN10Y") is not None)
    assert len(conns) == 3 and qs.status()["state"] == "connected" and qs._fails == 0
    # rớt hai lần (từ chối kết nối, im lặng), mỗi lần báo người xem trạng thái lỗi
    assert states == ["connecting", "error", "connecting", "connected", "error", "connecting", "connected"]
    qs.unsubscribe(w)
    assert wait_until(lambda: qs._thread is None)


# ---------- services/rates.py ----------
def test_items_are_unique_and_in_known_groups():
    keys = {k for k, _, _ in rt.GROUPS}
    assert len(rt.BY_KEY) == len(rt.ITEMS) + len(rt.MACRO_ITEMS)
    assert all(it.group in keys and it.kind in rt.KINDS for it in rt.ITEMS)
    assert all(k in {it.group for it in rt.ITEMS} for k in keys)  # mục nào cũng có dòng
    # Mỗi dòng đúng một nguồn: mã TradingView, hoặc (bảng, mã chuỗi) của Dữ Liệu Kinh Tế kèm nơi công bố số gốc
    tv = [it for it in rt.ITEMS if it.ticker]
    dl = [it for it in rt.ITEMS if not it.ticker]
    assert len(set(rt.TICKERS)) == len(tv) and all(KINDS_LIVE[it.kind] for it in tv)
    assert all(it.table in DLKT_TABLES and isinstance(it.sid, int) and it.origin for it in dl)
    assert len({(it.table, it.sid) for it in dl}) == len(dl) and not any(rt.KINDS[it.kind]["live"] for it in dl)
    assert set(rt.TABLES_USED) == {it.table for it in dl}
    assert rt.DEFAULT_MAIN in rt.BY_KEY and all(k in rt.BY_KEY for k in rt.DEFAULT_COMPARE)
    assert "ECONOMICS:VNDIR" not in rt.TICKERS  # số cuối là 12/2023: đã bỏ
    assert "ECONOMICS:VNINBR" not in rt.TICKERS  # số cuối 10/11/2026: thay bằng liên ngân hàng NHNN


KINDS_LIVE = {k: v["live"] for k, v in rt.KINDS.items()}


def test_source_of_names_origin_and_links_page():
    assert rt.source_of(rt.get("lnh-qua-dem")) == {
        "name": "NHNN qua Dữ Liệu Kinh Tế", "url": "https://dulieukinhte.com/du-lieu/lai-suat-dieu-hanh-lien-ngan-hang-391"}
    assert rt.source_of(rt.get("tpcp-tt-10y"))["name"] == "HNX qua Dữ Liệu Kinh Tế"
    assert rt.source_of(rt.get("fed"))["name"] == "Trading Economics qua TradingView"
    assert rt.source_of(rt.get("vn-10y")) == {"name": "TradingView",
                                             "url": "https://www.tradingview.com/chart/?symbol=TVC:VN10Y"}


def test_get_unknown_key_raises_value_error():
    assert rt.get("fed").ticker == "ECONOMICS:USINTR"
    with pytest.raises(ValueError):
        rt.get("khong-co")


def test_to_bp():
    assert rt.to_bp(0.25) == 25.0
    assert rt.to_bp(-0.0049000000000001265) == -0.5
    assert str(rt.to_bp(-0.0004)) == "0.0"  # không trả −0.0 (giao diện sẽ hiện "-0")
    assert rt.to_bp(None) is None



def test_delta_follows_unit_of_item():
    # Lãi suất: bp. Chỉ số DXY (unit "điểm"): giữ điểm, không nhân 100 (−0,229 điểm không phải −22,9 bp)
    assert rt.delta(rt.get("vn-10y"), -0.0049) == -0.5
    assert rt.delta(rt.get("dxy"), -0.2289999999999992) == -0.229
    assert str(rt.delta(rt.get("dxy"), -0.0001)) == "0.0" and rt.delta(rt.get("dxy"), None) is None
    assert rt.KINDS["index"]["unit"] == "điểm" and rt.KINDS["fx"]["unit"] == "đồng"
    assert all(k["unit"] == "%" for n, k in rt.KINDS.items() if n not in ("index", "fx", "eco_usd", "eco_jobs", "eco_pts"))
    # Vĩ mô: tỷ USD, nghìn việc làm, điểm PMI giữ đơn vị của mình; % (lạm phát, tăng trưởng) vẫn bp như lãi suất
    assert rt.delta(rt.get("vn-export"), 1.7000000000000028) == 1.7 and rt.delta(rt.get("vn-cpi"), -1.94) == -194.0


def test_dxy_rows_and_stats_use_points():
    dxy = rt.get("dxy")
    assert (dxy.ticker, dxy.group) == ("TVC:DXY", rt.FX_GROUP) and dxy.ticker in rt.TICKERS
    board = rt.board([{"ticker": "TVC:DXY", "price": 106.123, "change": -0.229}], {})
    row = next(it for g in board["groups"] for it in g["items"] if it.get("key") == "dxy")
    assert (row["value"], row["change_bp"], row["unit"], row["digits"], row["live"]) == (106.123, -0.229, "điểm", 3, True)
    vn = next(it for g in board["groups"] for it in g["items"] if it.get("key") == "vn-10y")
    assert vn["unit"] == "%"
    live = rt.live_row(dxy, {"price": 106.2, "change": -0.152, "time": 5, "session": "market"})
    assert live["change_bp"] == -0.152

    bars = [bar(0, 100.0), bar(370, 104.5), bar(399, 106.0, 105.8, 106.4), bar(400, 106.123, 105.974, 106.356)]
    h = rt.history(dxy, bars)
    assert (h["unit"], h["prev_label"], h["step"]) == ("điểm", "Phiên trước", False)
    st = h["stats"]
    assert (st["change_bp"], st["m1_bp"], st["y1_bp"]) == (0.123, 1.623, 6.123)
    assert (st["day_low"], st["day_high"]) == (105.974, 106.356)


def test_fx_group_has_the_four_pairs_and_dxy():
    group = [it for it in rt.ITEMS if it.group == rt.FX_GROUP]
    assert [(it.key, it.ticker, rt.digits_of(it)) for it in group] == [
        ("usd-vnd", "FX_IDC:USDVND", 0), ("eur-vnd", "FX_IDC:EURVND", 0),
        ("jpy-vnd", "FX_IDC:JPYVND", 2), ("cny-vnd", "FX_IDC:CNYVND", 1), ("dxy", "TVC:DXY", 3),
    ]
    assert all(it.ticker in rt.TICKERS for it in group)


def test_fx_rows_and_stats_use_dong_not_bp():
    # USD/VND giảm 20 đồng là −20 đồng, không phải −2.000 bp
    usd = rt.get("usd-vnd")
    board = rt.board([{"ticker": "FX_IDC:USDVND", "price": 25970.0, "change": -20.0}], {})
    row = next(it for g in board["groups"] for it in g["items"] if it.get("key") == "usd-vnd")
    assert (row["value"], row["change_bp"], row["unit"], row["digits"], row["live"]) == (25970.0, -20.0, "đồng", 0, True)
    bars = [bar(399, 25990.0, 25980.0, 26000.0), bar(400, 25970.0, 25950.0, 25995.0)]
    h = rt.history(usd, bars)
    assert (h["unit"], h["digits"], h["prev_label"]) == ("đồng", 0, "Phiên trước")
    st = h["stats"]
    assert (st["change_bp"], st["day_low"], st["day_high"]) == (-20.0, 25950.0, 25995.0)
    rt.check_resolution(usd, "60")  # tỷ giá có nến trong ngày
    assert rt.history(rt.get("jpy-vnd"), bars)["digits"] == 2


D24, D23 = D_2026_12_25 - DAY, D_2026_12_25 - 2 * DAY


def series(sid, name, points, parent=None):
    """Chuỗi như DlktClient.table trả."""
    return {"id": sid, "name": name, "unit": "%", "level": 1, "parent": parent,
            "points": [{"time": t, "value": v} for t, v in points]}


# Bảng Dữ Liệu Kinh Tế giả (số thật ngày 23–25/12/2026). Không có bảng "tpcp", "cho-vay": như khi hai bảng đó lỗi.
TABLES = {
    "dieu-hanh": {
        34248: series(34248, "Qua đêm", [(D23, 2.23), (D24, 4.27)], 34247),
        34255: series(34255, "Tái chiết khấu", [(D24, 3.0), (D_2026_12_25, 3.0)]),
    },
    "omo": {
        53630: series(53630, "Bơm/hút ròng của NHNN", [(D23, -500.0), (D24, 13485.67), (D_2026_12_25, 12101.72)]),
        27690: series(27690, "Tổng trúng thầu", [(D24, 16015.35), (D_2026_12_25, 15198.33)]),
        53583: series(53583, "Tổng đáo hạn (Mua)", [(D24, 2529.68), (D_2026_12_25, 3096.61)]),
        53602: series(53602, "Tổng OMO đang lưu hành", [(D24, 176306.62), (D_2026_12_25, 188408.34)]),
        53609: series(53609, "Tổng tín phiếu đang lưu hành", [(D_2026_12_25, 0)]),
        53611: series(53611, "- Kỳ hạn 7", [(D23, 4.5), (D24, 4.5)], rt.OMO_RATE_PARENT),
        53612: series(53612, "- Kỳ hạn 14", [(D_2026_12_25, 4.5)], rt.OMO_RATE_PARENT),
        53619: series(53619, "- Kỳ hạn 91", [], rt.OMO_RATE_PARENT),  # chưa có phiên: bỏ
        27700: series(27700, "- Kỳ hạn 7", [(D24, 6099.05)], 27699),  # khối lượng, không phải lãi suất: bỏ
    },
}


def test_board_lists_every_item_by_group_with_defaults():
    out = rt.board(quotes(), TABLES)
    assert [g["key"] for g in out["groups"]] == [k for k, _, _ in rt.GROUPS]
    assert all(g["desc"] for g in out["groups"])
    items = {it["key"]: it for g in out["groups"] for it in g["items"]}
    assert len(items) == len(rt.ITEMS)
    vn10 = items["vn-10y"]
    assert (vn10["value"], vn10["change_bp"], vn10["digits"], vn10["live"], vn10["as_of"]) == (4.5001, -0.5, 3, True, None)
    assert (items["fed"]["value"], items["fed"]["change_bp"], items["fed"]["step"]) == (4.25, 25.0, True)
    # Số Dữ Liệu Kinh Tế: thay đổi so với điểm trước, kèm ngày của số
    lnh = items["lnh-qua-dem"]
    assert (lnh["value"], lnh["change_bp"], lnh["as_of"], lnh["live"], lnh["ticker"]) == (4.27, 204.0, D24, False, None)
    assert (items["vn-tai-chiet-khau"]["change_bp"], items["vn-tai-chiet-khau"]["step"]) == (0.0, True)
    assert items["omo-7"]["value"] == 4.5 and items["omo-28"]["value"] is None
    assert items["vn-1y"]["value"] is None and items["tpcp-tt-10y"]["value"] is None  # bảng tpcp lỗi
    assert {"vn-1y", "tpcp-tt-10y", "vcb-cho-vay", "omo-28"} <= set(out["missing"]) and "lnh-qua-dem" not in out["missing"]
    assert out["default"] == {"main": "vn-tai-cap-von", "compare": ["fed"]} and out["max_compare"] == 3
    assert rt.board([], {})["missing"] == [it.key for it in rt.ITEMS]


def test_omo_summary():
    out = rt.omo(TABLES["omo"])
    assert out["as_of"] == D_2026_12_25
    assert out["sessions"][-1] == {"time": D_2026_12_25, "net": 12101.72, "injected": 15198.33, "matured": 3096.61}
    assert out["sessions"][0] == {"time": D23, "net": -500.0, "injected": None, "matured": None}
    assert out["sums"] == {"5": None, "20": None}  # mới 3 phiên: chưa đủ để cộng dồn
    assert out["outstanding"] == {"time": D_2026_12_25, "omo": 188408.34, "bills": 0}
    assert out["rates"] == [{"tenor": 7, "value": 4.5, "time": D24}, {"tenor": 14, "value": 4.5, "time": D_2026_12_25}]
    assert out["source"]["url"].endswith("sbv-bomhut-tien-334")

    many = {53630: series(53630, "Bơm/hút ròng", [(i * DAY, float(i)) for i in range(1, 70)])}
    out = rt.omo(many)
    assert len(out["sessions"]) == rt.OMO_SESSIONS and out["sessions"][-1]["net"] == 69.0
    assert out["sums"] == {"5": 335.0, "20": 1190.0}  # 65+…+69, 50+…+69
    assert out["outstanding"] == {"time": None, "omo": None, "bills": None} and out["rates"] == []


def test_deposit_board_summarises_each_tenor_and_channel():
    raw = {"updated": D_2026_12_25, "tenors": [1, 12], "online": [
        {"code": "VCB", "name": "Vietcombank", "applied": D24, "rates": {"12": 5.4}},
        {"code": "BID", "name": "BIDV", "applied": D24, "rates": {"12": 6.8}},
        {"code": "X", "name": "Ngân hàng X", "applied": None, "rates": {"1": 4.6, "12": 6.8}},
    ], "counter": []}
    out = rt.deposit_board(raw)
    s = out["channels"]["online"]["summary"]
    assert s["12"] == {"min": 5.4, "min_banks": ["Vietcombank"], "max": 6.8, "max_banks": ["BIDV", "Ngân hàng X"],
                       "median": 6.8, "big4": 6.1, "count": 3}
    assert s["1"] == {"min": 4.6, "min_banks": ["Ngân hàng X"], "max": 4.6, "max_banks": ["Ngân hàng X"],
                      "median": 4.6, "big4": None, "count": 1}  # Big4 không niêm yết
    assert out["channels"]["counter"] == {"rows": [], "summary": {}}
    assert (out["updated"], out["tenors"], out["big4"]) == (D_2026_12_25, [1, 12], list(rt.BIG4))
    assert out["source"]["url"] == "https://stockbiz.vn/lai-suat" and out["fallback"] is None

    out = rt.deposit_board(raw, source=rt.CAFEF, fallback="Stockbiz lỗi")
    assert (out["source"], out["fallback"]) == (rt.CAFEF, "Stockbiz lỗi")


def bar(day, close, low=None, high=None):
    return {"time": day * DAY, "open": close, "high": high or close, "low": low or close, "close": close}


def test_value_at_and_last_change_follow_steps():
    pts = [bar(0, 5.5), bar(100, 5.0), bar(200, 5.0), bar(300, 4.5)]
    assert rt.value_at(pts, -1) is None
    assert rt.value_at(pts, 150 * DAY) == 5.0  # bậc thang: mức của lần công bố trước đó
    assert rt.value_at(pts, 300 * DAY) == 4.5
    assert rt.last_change(pts) == {"time": 300 * DAY, "prev": 5.0, "bp": -50.0}
    assert rt.last_change([bar(0, 4.5), bar(10, 4.5)]) is None


def test_stats_for_bond():
    pts = [bar(d, round(4.0 + d / 1000, 3)) for d in range(0, 401)]  # mỗi ngày +0,1 bp
    pts[-1] = bar(400, 4.4, low=4.39, high=4.41)
    s = rt.stats(rt.get("vn-10y"), pts)
    assert (s["value"], s["as_of"], s["prev"], s["change_bp"]) == (4.4, 400 * DAY, 4.399, 0.1)
    assert (s["day_low"], s["day_high"]) == (4.39, 4.41)
    assert (s["m1_bp"], s["y1_bp"]) == (3.0, 36.5)  # so với ngày 370 và ngày 35
    assert (s["low_52w"], s["high_52w"]) == (4.036, 4.4)  # 52 tuần: ngày 36–400
    assert s["band_low"] is None and "changed_at" not in s


def test_stats_for_macro_uses_last_change_and_level_in_force():
    pts = [bar(0, 5.0), bar(100, 5.25), bar(500, 5.25), bar(520, 4.75), bar(540, 4.75)]
    s = rt.stats(rt.get("fed"), pts)
    assert (s["value"], s["prev"], s["change_bp"], s["changed_at"]) == (4.75, 5.25, -50.0, 520 * DAY)
    assert s["band_low"] == 4.5  # biên độ 4,50–4,75%
    assert (s["m1_bp"], s["y1_bp"]) == (-50.0, -50.0)  # 30 và 365 ngày trước điểm cuối đều đang 5,25%
    # 52 tuần (ngày 176–540) chỉ có điểm 500, 520, 540, nhưng mức 5,25% đang có hiệu lực từ đầu khoảng
    assert (s["low_52w"], s["high_52w"]) == (4.75, 5.25)
    assert rt.stats(rt.get("fed"), []) is None


def test_stats_for_daily_auction_and_policy_kinds():
    pts = rt.bars_of([{"time": 10 * DAY, "value": 2.23}, {"time": 11 * DAY, "value": None},
                      {"time": 12 * DAY, "value": 4.27}])
    assert [p["close"] for p in pts] == [2.23, 4.27]  # điểm null bỏ
    s = rt.stats(rt.get("lnh-qua-dem"), pts)
    assert (s["value"], s["prev"], s["change_bp"], s["first"]) == (4.27, 2.23, 204.0, 10 * DAY)
    assert "day_low" not in s and "changed_at" not in s  # biên độ phiên chỉ có ở lợi suất TradingView
    assert (s["m1_bp"], s["y1_bp"]) == (None, None)  # mới 3 ngày dữ liệu
    assert rt.stats(rt.get("tpcp-tt-10y"), [bar(0, 4.36), bar(30, 4.33)])["change_bp"] == -3.0
    # Mức điều hành chưa đổi trong dữ liệu đang có: không có ngày đổi, giao diện ghi "không đổi từ <first>"
    s = rt.stats(rt.get("vn-tai-chiet-khau"), [bar(0, 3.0), bar(1, 3.0)])
    assert (s["prev"], s["change_bp"], s["changed_at"], s["first"]) == (None, None, None, 0)


def test_history_payload():
    out = rt.history(rt.get("fed"), [bar(0, 5.0), {"time": DAY, "close": None}, bar(2, 5.25)])
    assert out["step"] is True and out["kind"] == "macro" and out["digits"] == 2
    assert out["points"] == [{"time": 0, "value": 5.0}, {"time": 2 * DAY, "value": 5.25}]
    assert out["stats"]["value"] == 5.25 and out["source"]["name"] == "Trading Economics qua TradingView"
    assert (out["live"], out["prev_label"]) == (True, None)
    vn = rt.history(rt.get("vn-10y"), [bar(0, 4.5)])
    assert (vn["step"], vn["prev_label"]) == (False, "Phiên trước")
    assert vn["stats"]["updated_at"] is None  # không có số realtime
    lnh = rt.history(rt.get("lnh-qua-dem"), rt.bars_of(TABLES["dieu-hanh"][34248]["points"]))
    assert (lnh["ticker"], lnh["live"], lnh["step"], lnh["digits"]) == (None, False, False, 2)
    assert lnh["points"] == [{"time": D23, "value": 2.23}, {"time": D24, "value": 4.27}]
    assert lnh["source"]["name"] == "NHNN qua Dữ Liệu Kinh Tế"


def test_merge_live_replaces_same_day_appends_new_day_ignores_older():
    bars = [bar(0, 4.0), bar(1, 4.1)]
    assert rt.merge_live(bars, bar(1, 4.2)) == ([bar(0, 4.0), bar(1, 4.2)], True)
    assert rt.merge_live(bars, bar(2, 4.3)) == ([*bars, bar(2, 4.3)], True)
    assert rt.merge_live(bars, bar(0, 9.9)) == (bars, False)
    assert rt.merge_live(bars, None) == (bars, False)
    assert rt.merge_live([], bar(0, 4.0)) == ([bar(0, 4.0)], True)
    assert bars == [bar(0, 4.0), bar(1, 4.1)]  # không sửa danh sách gốc (đang nằm trong cache lịch sử)


VN10Y_LIVE = {"price": 4.52, "change": 0.015, "time": 1798173001, "session": "market",
              "bar": bar(1, 4.52, low=4.49, high=4.53)}


def test_live_row_and_line_use_realtime_quote():
    assert rt.live_row(rt.get("vn-10y"), VN10Y_LIVE) == {
        "key": "vn-10y", "value": 4.52, "change_bp": 1.5, "time": 1798173001, "session": "market"}
    out = rt.line(rt.get("vn-10y"), [bar(0, 4.5), bar(1, 4.505)], VN10Y_LIVE)
    # Giá thị trường: điểm cuối có đủ mở/cao/thấp để trình duyệt cập nhật nến đang chạy
    assert out["key"] == "vn-10y" and out["point"] == {"time": DAY, "value": 4.52, "open": 4.52, "high": 4.53, "low": 4.49}
    s = out["stats"]
    assert (s["value"], s["prev"], s["change_bp"], s["day_low"], s["day_high"]) == (4.52, 4.5, 2.0, 4.49, 4.53)
    assert (s["as_of"], s["updated_at"]) == (DAY, 1798173001)



def test_check_resolution_allows_intraday_only_for_market_prices():
    assert rt.check_resolution(rt.get("fed"), "D") == "D"
    assert rt.check_resolution(rt.get("vn-10y"), "60") == "60" and rt.check_resolution(rt.get("dxy"), "15") == "15"
    with pytest.raises(ValueError, match="chỉ có số theo ngày"):
        rt.check_resolution(rt.get("fed"), "60")  # ECONOMICS: TradingView không có nến trong ngày
    with pytest.raises(ValueError, match="chỉ có số theo ngày"):
        rt.check_resolution(rt.get("lnh-qua-dem"), "240")
    with pytest.raises(ValueError, match="Khung phải là D"):
        rt.check_resolution(rt.get("vn-10y"), "W")  # tuần, tháng gộp ở trình duyệt


def test_history_intraday_points_keep_utc_open_time_and_daily_stats():
    intraday = [{"time": DAY + 3600, "open": 4.50, "high": 4.53, "low": 4.49, "close": 4.52},
                {"time": DAY + 7200, "open": 4.52, "high": 4.52, "low": 4.51, "close": None}]  # thiếu đóng: bỏ
    h = rt.history(rt.get("vn-10y"), [bar(0, 4.5), bar(1, 4.505)], resolution="60", intraday=intraday)
    assert (h["resolution"], h["market"]) == ("60", True)
    assert h["points"] == [{"time": DAY + 3600, "value": 4.52, "open": 4.50, "high": 4.53, "low": 4.49}]
    assert (h["stats"]["value"], h["stats"]["as_of"]) == (4.505, DAY)  # thông tin cơ bản vẫn theo nến ngày
    daily = rt.history(rt.get("lnh-qua-dem"), [bar(0, 4.0), bar(1, 4.27)])
    assert daily["points"][-1] == {"time": DAY, "value": 4.27} and daily["market"] is False  # số NHNN: chỉ một số mỗi ngày

# ---------- API, trang ----------
class FakeTV:
    def __init__(self, fail=False):
        self.fail = fail
        self.asked = []

    def rates(self, tickers):
        if self.fail:
            raise TradingViewError("tradingview down")
        return quotes()

    def daily_history(self, ticker):
        self.asked.append(ticker)
        if self.fail:
            raise TradingViewError("tradingview down")
        return [bar(0, 5.0), bar(10, 4.25)]

    def intraday_history(self, ticker, resolution):
        self.asked.append((ticker, resolution))
        if self.fail:
            raise TradingViewError("tradingview down")
        return [{"time": 10 * DAY + 3600, "open": 4.2, "high": 4.3, "low": 4.1, "close": 4.25}]


class FakeDlkt:
    """DlktClient giả: bảng có trong `tables` thì trả, không có thì lỗi như mạng hỏng."""

    def __init__(self, tables=None):
        self.data = TABLES if tables is None else tables
        self.asked = []

    def table(self, key):
        self.asked.append(key)
        if key not in self.data:
            raise DlktError(f"Không đọc được Dữ Liệu Kinh Tế: {key}")
        return self.data[key]

    def tables(self, keys):
        return ({k: self.data[k] for k in keys if k in self.data},
                [f"Không đọc được Dữ Liệu Kinh Tế (bảng {k})" for k in keys if k not in self.data])


def bank_raw():
    """window.RAW thu nhỏ: 2 ngân hàng x 4 kỳ (năm 2025, Q1–Q3/2026; Q1 không ai báo cáo), số tỷ đồng chọn cho tỷ lệ tròn."""
    def cell(v, avg=0.0):
        return [v, avg, None]

    periods = [{"id": "2025_FY", "q": "FY", "y": "2025"}, {"id": "2026_Q1", "q": "1", "y": "2026"},
               {"id": "2026_Q2", "q": "2", "y": "2026"}, {"id": "2026_Q3", "q": "3", "y": "2026"}]
    banks = [{"id": "VCB", "grp": "1. Nhóm NHTM Nhà nước"}, {"id": "TCB", "grp": "2. Nhóm NHTM- Top PBT 1-5"}]
    d = {str(no): {"0": [None] * 4, "1": [None] * 4} for no in (1, 2, 3, 14, 46, 62, 95, 98)}
    # VCB Q2: thu nhập lãi 15, chi phí lãi 8, ròng 7 trên tài sản sinh lời bình quân 1000 (cho vay 800 + chứng khoán
    # 200), huy động bình quân 1000 (TCTD 200 + khách hàng 800) -> CI 6%, CE 3,2%, NIM 2,8%. Q3: 16, 9, 7 -> 6,4%, 3,6%, 2,8%.
    for pi, (ii, ie, nii) in ((2, (15, 8, 7)), (3, (16, 9, 7))):
        for no, v in ((2, ii), (3, ie), (1, nii), (14, 10)):
            d[str(no)]["0"][pi] = cell(v)
        d["46"]["0"][pi], d["62"]["0"][pi] = cell(0, 800), cell(0, 200)
        d["95"]["0"][pi], d["98"]["0"][pi] = cell(0, 200), cell(0, 800)
    # TCB chỉ có Q3: 20, 10, 10 trên 1000 -> CI 8%, CE 4%, NIM 4%; không có Q2 nên không vào dòng toàn ngành.
    for no, v in ((2, 20), (3, 10), (1, 10), (14, 10)):
        d[str(no)]["1"][3] = cell(v)
    d["46"]["1"][3], d["98"]["1"][3] = cell(0, 1000), cell(0, 1000)
    return {"banks": banks, "periods": periods, "items": [], "d": d}


def test_bank_yields_latest_quarter_with_change(monkeypatch):
    monkeypatch.setattr(rt, "BR_MIN_BANKS", 1)
    out = rt.bank_yields(bank_raw())
    assert (out["period"], out["prev_period"], out["source"]) == ("Q3/2026", "Q2/2026", rt.BANK_REPORTS)
    vcb, tcb = out["rows"]
    assert vcb == {"code": "VCB", "state": True, "ci": 6.4, "ce": 3.6, "nim": 2.8,
                   "ci_bp": 40.0, "ce_bp": 40.0, "nim_bp": 0.0}
    assert tcb == {"code": "TCB", "state": False, "ci": 8.0, "ce": 4.0, "nim": 4.0,
                   "ci_bp": None, "ce_bp": None, "nim_bp": None}
    assert out["industry"] == {"ci": 6.4, "ce": 3.6, "nim": 2.8, "ci_bp": 40.0, "ce_bp": 40.0, "nim_bp": 0.0}

    monkeypatch.setattr(rt, "BR_MIN_BANKS", 2)  # Q3 có 2 ngân hàng nên vẫn dùng; đòi 3 thì không quý nào đủ
    assert rt.bank_yields(bank_raw())["period"] == "Q3/2026"
    monkeypatch.setattr(rt, "BR_MIN_BANKS", 3)
    assert rt.bank_yields(bank_raw()) == {"period": None, "prev_period": None, "industry": None, "rows": [],
                                          "source": rt.BANK_REPORTS}


def test_curve_items_rejects_unknown_kind():
    assert [it.key for it in rt.curve_items("lnh")][:2] == ["lnh-qua-dem", "lnh-1-tuan"]
    with pytest.raises(ValueError, match="Không có đường cong"):
        rt.curve_items("khong-co")


def test_curve_compares_every_tenor_on_the_same_dates():
    # 10 năm có số tới ngày 400; 2 năm dừng ở ngày 398: mốc tính lùi từ ngày mới nhất của cả đường (400) cho mọi kỳ hạn
    bars = {"vn-10y": [bar(0, 4.0), bar(35, 4.1), bar(393, 4.3), bar(400, 4.5)],
            "vn-2y": [bar(380, 3.0), bar(398, 3.2)], "vn-1y": None}
    out = rt.curve("tpcp", bars)
    assert out["name"] == "Lợi suất TPCP Việt Nam" and len(out["tenors"]) == len(rt.CURVES["tpcp"]["tenors"])
    assert [s["id"] for s in out["snapshots"]] == ["now", "w1", "m1", "y1"]
    assert out["snapshots"][1] == {"id": "w1", "label": "1 tuần trước", "time": 393 * DAY}
    row = {r["key"]: r for r in out["tenors"]}
    ten = row["vn-10y"]
    assert (ten["label"], ten["digits"], ten["live"]) == ("10 năm", 3, True)
    assert ten["now"] == {"time": 400 * DAY, "value": 4.5}
    assert ten["w1"]["value"] == 4.3 and ten["m1"]["value"] == 4.1 and ten["y1"]["value"] == 4.1
    assert row["vn-2y"]["now"] == {"time": 398 * DAY, "value": 3.2}
    assert row["vn-2y"]["w1"] == {"time": 393 * DAY, "value": 3.0} and row["vn-2y"]["y1"] is None
    assert row["vn-1y"]["now"] is None and row["vn-1y"]["w1"] is None


def test_curve_drops_snapshots_without_any_value():
    out = rt.curve("lnh", {"lnh-qua-dem": [bar(390, 4.0), bar(400, 4.27)]})  # lịch sử chưa tới 1 tháng
    assert [s["id"] for s in out["snapshots"]] == ["now", "w1"]
    first = out["tenors"][0]
    assert (first["label"], first["live"], first["w1"]["value"]) == ("Qua đêm", False, 4.0)


DEPOSITS = {"updated": D_2026_12_25, "tenors": [12], "counter": [], "online": [
    {"code": "VCB", "name": "Vietcombank", "applied": D24, "rates": {"12": 5.4}}]}


class FakeStockbiz:
    def __init__(self, fail=False):
        self.fail = fail

    def deposits(self):
        if self.fail:
            raise StockbizError("Không đọc được Stockbiz: hết giờ")
        return DEPOSITS


CAFEF_DEPOSITS = {"updated": D_2026_12_25, "tenors": [12], "online": [], "counter": [
    {"code": "VCB", "name": "Vietcombank", "applied": None, "rates": {"12": 5.4}},
    {"code": "BACABANK", "name": "Bac A Bank", "applied": None, "rates": {"12": 6.6}}]}


class FakeBankReports:
    def __init__(self, fail=False):
        self.fail = fail

    def raw(self):
        if self.fail:
            raise BankReportsError("Không đọc được Vietnam Bank Reports: 503")
        return bank_raw()


class FakeCafef:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = 0

    def deposits(self):
        self.calls += 1
        if self.fail:
            raise CafefError("Không đọc được CafeF: 503")
        return CAFEF_DEPOSITS


@pytest.fixture
def app(tmp_path):
    cfg = type("TestConfig", (Config,), {
        "DB_BACKEND": "sqlite",  # luôn SQLite tạm, bất kể .env đang chọn DB nào
        "SQLITE_PATH": str(tmp_path / "rates.db"),
        "VPS_ENABLED": False,
        "DNSE_API_KEY": "",
    })
    app = create_app(cfg)
    app.config["TESTING"] = True
    # Nguồn ngoài luôn là bản giả: test không gọi mạng
    app.extensions["dulieukinhte"] = FakeDlkt()
    app.extensions["stockbiz"] = FakeStockbiz()
    app.extensions["cafef"] = FakeCafef()
    app.extensions["bankreports"] = FakeBankReports()
    with app.app_context():
        db.create_all()
    return app


def test_api_rates_lists_board(app):
    app.extensions["tradingview"] = FakeTV()
    body = app.test_client().get("/api/rates").get_json()
    assert body["errors"] == ["Không đọc được Dữ Liệu Kinh Tế (bảng tpcp)",
                              "Không đọc được Dữ Liệu Kinh Tế (bảng cho-vay)"]
    assert body["default"]["main"] == "vn-tai-cap-von" and len(body["groups"]) == len(rt.GROUPS)
    items = {it["key"]: it for g in body["groups"] for it in g["items"]}
    assert items["vn-10y"]["value"] == 4.5001 and items["lnh-qua-dem"]["value"] == 4.27


def test_api_rates_keeps_other_source_when_one_fails(app):
    app.extensions["tradingview"] = FakeTV(fail=True)
    resp = app.test_client().get("/api/rates")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["errors"][0] == "TradingView: tradingview down"
    items = {it["key"]: it for g in body["groups"] for it in g["items"]}
    assert items["vn-10y"]["value"] is None and items["lnh-qua-dem"]["value"] == 4.27

    app.extensions["dulieukinhte"] = FakeDlkt({})
    resp = app.test_client().get("/api/rates")  # mọi nguồn đều lỗi
    assert resp.status_code == 502 and "TradingView: tradingview down" in resp.get_json()["error"]


def test_api_rate_history_reads_dulieukinhte_series(app):
    fake = FakeTV()
    app.extensions["tradingview"] = fake
    app.extensions["rate_quotes"] = FakeFeed()
    client = app.test_client()
    body = client.get("/api/rates/history/lnh-qua-dem").get_json()
    assert fake.asked == []  # không hỏi TradingView
    assert body["points"] == [{"time": D23, "value": 2.23}, {"time": D24, "value": 4.27}]
    assert body["source"]["url"].endswith("lai-suat-dieu-hanh-lien-ngan-hang-391")
    assert body["stats"]["change_bp"] == 204.0 and body["prev_label"] == "Phiên trước"

    resp = client.get("/api/rates/history/omo-28")  # bảng còn nhưng không có chuỗi: trang nguồn đổi cấu trúc
    assert resp.status_code == 502 and "53614" in resp.get_json()["error"]
    resp = client.get("/api/rates/history/tpcp-tt-10y")  # bảng lỗi
    assert resp.status_code == 502


def test_api_rate_omo_and_deposits(app):
    client = app.test_client()
    omo = client.get("/api/rates/omo").get_json()
    assert omo["as_of"] == D_2026_12_25 and omo["outstanding"]["omo"] == 188408.34
    dep = client.get("/api/rates/deposits").get_json()
    assert dep["channels"]["online"]["summary"]["12"]["max"] == 5.4
    assert dep["fallback"] is None and dep["source"] == rt.STOCKBIZ
    assert app.extensions["cafef"].calls == 0  # Stockbiz được thì không gọi dự phòng

    app.extensions["dulieukinhte"] = FakeDlkt({})
    resp = client.get("/api/rates/omo")
    assert resp.status_code == 502 and resp.get_json()["error"]


def test_api_rate_banks(app, monkeypatch):
    monkeypatch.setattr(rt, "BR_MIN_BANKS", 1)
    client = app.test_client()
    body = client.get("/api/rates/banks").get_json()
    assert body["period"] == "Q3/2026" and [r["code"] for r in body["rows"]] == ["VCB", "TCB"]
    app.extensions["bankreports"] = FakeBankReports(fail=True)
    resp = client.get("/api/rates/banks")
    assert resp.status_code == 502 and resp.get_json()["error"] == "Không đọc được Vietnam Bank Reports: 503"


def test_api_rate_deposits_falls_back_to_cafef_and_says_so(app):
    client = app.test_client()
    app.extensions["stockbiz"] = FakeStockbiz(fail=True)
    dep = client.get("/api/rates/deposits").get_json()
    assert dep["source"] == rt.CAFEF
    assert dep["fallback"].startswith("Không đọc được Stockbiz: hết giờ. Đang dùng CafeF")
    assert dep["channels"]["online"]["rows"] == []
    assert dep["channels"]["counter"]["summary"]["12"]["max_banks"] == ["Bac A Bank"]

    app.extensions["cafef"] = FakeCafef(fail=True)
    resp = client.get("/api/rates/deposits")
    assert resp.status_code == 502
    assert resp.get_json()["error"] == "Không đọc được Stockbiz: hết giờ; dự phòng cũng lỗi: Không đọc được CafeF: 503"


class CurveTV(FakeTV):
    """TradingView giả cho đường cong: mã trong `broken` lỗi, mã khác trả hai nến."""

    def __init__(self, broken=()):
        super().__init__()
        self.broken = set(broken)

    def daily_history(self, ticker):
        self.asked.append(ticker)
        if ticker in self.broken:
            raise TradingViewError(f"{ticker} down")
        return [bar(0, 4.0), bar(10, 4.5)]


def test_api_rate_curve_lists_tenors_and_keeps_partial_failures(app):
    tickers = [rt.BY_KEY[k].ticker for k, _ in rt.CURVES["tpcp"]["tenors"]]
    fake = CurveTV(broken={"TVC:VN30Y"})
    app.extensions["tradingview"] = fake
    resp = app.test_client().get("/api/rates/curve/tpcp")
    assert resp.status_code == 200
    body = resp.get_json()
    assert sorted(fake.asked) == sorted(tickers)
    assert body["errors"] == ["TPCP VN 30 năm: TVC:VN30Y down"]
    rows = {r["key"]: r for r in body["tenors"]}
    assert rows["vn-10y"]["now"] == {"time": 10 * DAY, "value": 4.5} and rows["vn-30y"]["now"] is None
    assert [s["id"] for s in body["snapshots"]] == ["now", "w1"]


def test_api_rate_curve_all_failed_is_502_and_unknown_kind_is_400(app):
    tickers = [rt.BY_KEY[k].ticker for k, _ in rt.CURVES["tpcp"]["tenors"]]
    app.extensions["tradingview"] = CurveTV(broken=tickers)
    client = app.test_client()
    resp = client.get("/api/rates/curve/tpcp")
    assert resp.status_code == 502 and "TVC:VN01Y down" in resp.get_json()["error"]
    resp = client.get("/api/rates/curve/khong-co")
    assert resp.status_code == 400 and "Không có đường cong" in resp.get_json()["error"]


def test_api_rate_history(app):
    fake = FakeTV()
    app.extensions["tradingview"] = fake
    resp = app.test_client().get("/api/rates/history/fed")
    assert resp.status_code == 200
    body = resp.get_json()
    assert fake.asked == ["ECONOMICS:USINTR"]
    assert body["step"] is True and len(body["points"]) == 2
    assert (body["stats"]["value"], body["stats"]["change_bp"]) == (4.25, -75.0)


class FakeFeed:
    """QuoteStream giả: số cố định, người xem là QuoteWatcher thật (test tự báo đổi)."""

    tickers = rt.TICKERS

    def __init__(self, quotes=None):
        self.quotes = dict(quotes or {})
        self.watchers = []
        self.unsubscribed = []

    def subscribe(self):
        w = QuoteWatcher()
        self.watchers.append(w)
        return w

    def unsubscribe(self, w):
        self.unsubscribed.append(w)

    def status(self):
        return {"state": "connected", "error": None}

    def quote(self, ticker):
        return self.quotes.get(ticker)


def sse_events(resp, count):
    out, buf = [], ""
    for chunk in resp.response:
        buf += chunk.decode() if isinstance(chunk, bytes) else chunk
        while "\n\n" in buf:
            block, buf = buf.split("\n\n", 1)
            if block.startswith("event: "):
                name, data = block.split("\n", 1)
                out.append((name[7:], json.loads(data[6:])))
        if len(out) >= count:
            return out
    return out


def test_api_rate_history_merges_realtime_quote(app):
    app.extensions["tradingview"] = FakeTV()
    app.extensions["rate_quotes"] = FakeFeed({"ECONOMICS:USINTR": {
        "price": 4.5, "change": 0.25, "time": None, "session": None, "bar": bar(12, 4.5)}})
    body = app.test_client().get("/api/rates/history/fed").get_json()
    assert body["points"][-1] == {"time": 12 * DAY, "value": 4.5}  # FED vừa công bố: điểm mới nối sau lịch sử
    assert (body["stats"]["value"], body["stats"]["change_bp"]) == (4.5, 25.0)


def test_api_rate_stream_sends_status_rows_and_lines(app):
    feed = FakeFeed({
        "TVC:VN10Y": VN10Y_LIVE,
        "ECONOMICS:USINTR": {"price": 4.25, "change": 0.25, "time": None, "session": None, "bar": bar(10, 4.25)},
    })
    fake = FakeTV()
    app.extensions["rate_quotes"] = feed
    app.extensions["tradingview"] = fake
    resp = app.test_client().get("/api/rates/stream?keys=fed", buffered=False)
    assert resp.status_code == 200 and resp.mimetype == "text/event-stream"

    # Mở luồng: trạng thái, rồi số đã có theo thứ tự danh sách; chỉ đường đang vẽ (fed) có sự kiện line.
    events = sse_events(resp, 4)
    assert [name for name, _ in events] == ["status", "rate", "rate", "line"]
    assert events[0][1]["state"] == "connected"
    assert events[1][1]["key"] == "vn-10y" and events[1][1]["value"] == 4.52
    assert events[2][1] == {"key": "fed", "value": 4.25, "change_bp": 25.0, "time": None, "session": None}
    line = events[3][1]
    assert line["key"] == "fed" and line["point"] == {"time": 10 * DAY, "value": 4.25}
    assert line["stats"]["value"] == 4.25 and fake.asked == ["ECONOMICS:USINTR"]

    # Số đổi: luồng gửi dòng mới của mã đó.
    feed.quotes["TVC:VN10Y"] = dict(VN10Y_LIVE, price=4.53)
    feed.watchers[0].notify({"TVC:VN10Y"})
    assert sse_events(resp, 1) == [("rate", {"key": "vn-10y", "value": 4.53, "change_bp": 1.5,
                                             "time": 1798173001, "session": "market"})]
    resp.close()
    assert feed.unsubscribed == [feed.watchers[0]] * len(feed.unsubscribed) and feed.unsubscribed


def test_api_rate_stream_accepts_keys_without_realtime(app):
    feed = FakeFeed({"ECONOMICS:USINTR": {"price": 4.25, "change": 0.25, "time": None, "session": None,
                                          "bar": bar(10, 4.25)}})
    app.extensions["rate_quotes"] = feed
    app.extensions["tradingview"] = FakeTV()
    resp = app.test_client().get("/api/rates/stream?keys=lnh-qua-dem,fed", buffered=False)
    assert resp.status_code == 200
    events = sse_events(resp, 3)
    # lnh-qua-dem (số NHNN, không realtime) không có sự kiện nào; fed vẫn có dòng và đường
    assert [(name, data["key"]) for name, data in events[1:]] == [("rate", "fed"), ("line", "fed")]
    resp.close()


def test_api_rate_stream_rejects_bad_keys(app):
    app.extensions["rate_quotes"] = feed = FakeFeed()
    client = app.test_client()
    assert client.get("/api/rates/stream?keys=khong-co").status_code == 400
    too_many = ",".join(["fed", "ecb", "boj", "pboc", "vn-10y"])
    assert client.get(f"/api/rates/stream?keys={too_many}").status_code == 400
    assert feed.watchers == []  # tham số sai: không mở luồng


def test_api_rate_history_intraday_resolution(app):
    fake = FakeTV()
    app.extensions["tradingview"] = fake
    client = app.test_client()
    body = client.get("/api/rates/history/vn-10y?resolution=60").get_json()
    assert ("TVC:VN10Y", "60") in fake.asked and body["resolution"] == "60"
    assert body["points"] == [{"time": 10 * DAY + 3600, "value": 4.25, "open": 4.2, "high": 4.3, "low": 4.1}]
    resp = client.get("/api/rates/history/fed?resolution=15")
    assert resp.status_code == 400 and "chỉ có số theo ngày" in resp.get_json()["error"]
    resp = client.get("/api/rates/history/vn-10y?resolution=5")
    assert resp.status_code == 400 and "Khung phải là D" in resp.get_json()["error"]

def test_api_rate_history_unknown_key_is_400(app):
    app.extensions["tradingview"] = FakeTV()
    resp = app.test_client().get("/api/rates/history/khong-co")
    assert resp.status_code == 400 and "Không có loại lãi suất" in resp.get_json()["error"]


def test_api_rate_history_reports_tradingview_error_as_502(app):
    app.extensions["tradingview"] = FakeTV(fail=True)
    resp = app.test_client().get("/api/rates/history/vn-10y")
    assert resp.status_code == 502 and "error" in resp.get_json()


def test_rates_page_renders_with_its_tab(app):
    html = app.test_client().get("/lai-suat").get_data(as_text=True)
    assert active_tab(html) == "Lãi suất và tỷ giá"
    assert "js/rates.js" in html and "lightweight-charts" in html
    assert 'id="ls-add"' in html and 'aria-label="Thêm đường so sánh"' in html
    assert 'id="ls-live"' in html  # trạng thái realtime
    assert "refreshInterval: 60, slowRefresh: 300 " in html  # rates.REFRESH_SECONDS, SLOW_REFRESH_SECONDS
    assert 'id="omo-chart"' in html and 'id="dep-table"' in html
    # Ghi nguồn kèm liên kết (điều khoản CC BY 4.0 của Dữ Liệu Kinh Tế)
    assert 'href="https://dulieukinhte.com"' in html and 'href="https://stockbiz.vn/lai-suat"' in html
    assert 'href="https://cafef.vn/du-lieu/lai-suat-ngan-hang.chn"' in html
    assert 'id="dep-curve"' in html and 'id="dep-more"' in html and 'id="dep-warn"' in html
    assert 'id="bank-table"' in html and 'href="https://vietnam-bank-dashboard.nguyen-thaison87.chatgpt.site/"' in html
    assert 'class="ls-rt"' in html  # chú thích chấm realtime
    # Mục lục trỏ tới đúng các phần của trang
    for sec in ("tong-quan", "ty-gia", "do-thi", "vi-mo", "duong-cong", "cac-loai", "omo", "tiet-kiem", "ngan-hang"):
        assert f'href="#{sec}"' in html and f'id="{sec}"' in html
    assert 'id="ov-rates"' in html and 'id="ov-spreads"' in html and 'id="fx-grid"' in html
    assert html.index('id="tong-quan"') < html.index('id="ty-gia"') < html.index('id="do-thi"')  # tỷ giá là mục thứ hai
    assert 'id="curve-chart"' in html and 'id="curve-table"' in html and 'data-kind="lnh"' in html
    assert html.index('id="do-thi"') < html.index('id="vi-mo"') < html.index('id="duong-cong"')  # Vĩ mô ngay dưới đồ thị
    assert 'id="macro-body"' in html and 'id="ls-recent"' in html and "vĩ mô: Trading Economics" in html


# ---------- Vĩ mô ----------
def month_end(y, m):
    """unix giây 00:00 UTC ngày cuối tháng (TradingView đặt điểm vĩ mô ở ngày cuối kỳ)."""
    from datetime import date, timedelta as td
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    return int((nxt - td(days=1) - date(1970, 1, 1)).total_seconds())


def eco_bars(points):
    return [{"time": t, "open": v, "high": v, "low": v, "close": v} for t, v in points]


def test_macro_items_are_separate_from_rate_list_and_stream():
    keys = {k for k, _, _ in rt.MACRO_GROUPS}
    assert all(it.group in keys and it.kind.startswith("eco") and it.ticker.startswith("ECONOMICS:") for it in rt.MACRO_ITEMS)
    assert len(set(rt.MACRO_TICKERS)) == len(rt.MACRO_ITEMS)
    assert not set(rt.MACRO_TICKERS) & set(rt.TICKERS)  # không vào scanner, QuoteStream
    assert not any(rt.KINDS[it.kind]["live"] or rt.KINDS[it.kind]["market"] for it in rt.MACRO_ITEMS)
    assert rt.get("vn-cpi").name == "Lạm phát CPI VN" and rt.get("us-cpi").name == "Lạm phát CPI Mỹ"  # tên không trùng
    assert rt.source_of(rt.get("vn-cpi"))["name"] == "Trading Economics qua TradingView"


def test_freq_and_period_label_follow_spacing_of_points():
    monthly = [{"time": month_end(2026, m)} for m in range(5, 12)]
    quarterly = [{"time": month_end(2026, m)} for m in (3, 6, 9)]
    yearly = [{"time": month_end(y, 12)} for y in (2023, 2024, 2025)]
    assert (rt.freq_of(monthly), rt.freq_of(quarterly), rt.freq_of(yearly), rt.freq_of(yearly[:1])) == ("M", "Q", "Y", None)
    assert rt.period_label(month_end(2026, 11), "M") == "T11/2026"
    assert rt.period_label(month_end(2026, 9), "Q") == "Q3/2026"
    assert rt.period_label(month_end(2025, 12), "Y") == "2025"
    assert rt.period_label(D_2026_12_25, None) == "25/12/2026" and rt.period_label(None, "M") is None
    assert rt.period_label(-86400 * 365, "Y") == "1969"  # chuỗi Mỹ có từ trước 1970


def test_macro_row_has_prev_year_ago_spark_and_scaled_usd():
    cpi = ([(month_end(2024, m), 2.0) for m in range(1, 13)] + [(month_end(2025, m), 3.0 + m / 100) for m in range(1, 13)]
           + [(month_end(2026, m), 4.0 + m / 10) for m in range(1, 12)])
    exports = ([(month_end(2025, 8), 43386000000.0)] + [(month_end(2025, m), 45e9) for m in range(9, 13)]
               + [(month_end(2026, m), 50e9) for m in range(1, 7)]
               + [(month_end(2026, 7), 53095000000.0), (month_end(2026, 8), 54795000000.0)])
    out = rt.macro({"vn-cpi": eco_bars(cpi), "vn-export": eco_bars(exports), "vn-debt": eco_bars(
        [(month_end(2024, 12), 31.17), (month_end(2025, 12), 30.48)]), "us-cpi": None})
    assert [g["key"] for g in out["groups"]] == ["vi-mo-vn", "vi-mo-my", "vi-mo-cn"]
    rows = {r["key"]: r for g in out["groups"] for r in g["items"]}
    assert len(rows) == len(rt.MACRO_ITEMS)
    c = rows["vn-cpi"]
    assert (c["value"], c["period"], c["freq"], c["prev"], c["prev_period"]) == (5.1, "T11/2026", "M", 5.0, "T10/2026")
    assert (c["year_ago"], c["year_ago_period"]) == (3.11, "T11/2025")  # cùng tháng năm trước
    assert c["change_bp"] == 10.0 and c["unit"] == "%" and c["label"] == "Lạm phát CPI" and c["name"] == "Lạm phát CPI VN"
    assert len(c["spark"]) == rt.MACRO_SPARK["M"] and c["spark"][-1] == 5.1
    e = rows["vn-export"]  # USD -> tỷ USD, làm tròn (53,095 x 1e-9 không còn đuôi 0000000006)
    assert (e["value"], e["prev"], e["year_ago"], e["unit"], e["change_bp"]) == (54.795, 53.095, 43.386, "tỷ USD", 1.7)
    d = rows["vn-debt"]  # số theo năm: cùng kỳ năm trước chính là kỳ trước nên để trống
    assert (d["freq"], d["period"], d["prev_period"], d["year_ago"]) == ("Y", "2025", "2024", None)
    assert rows["us-cpi"]["value"] is None and rows["us-cpi"]["spark"] == []  # nguồn lỗi: dòng vẫn có, số trống
    assert "us-cpi" in out["missing"] and "vn-cpi" not in out["missing"]
    assert rt.board([], {})["macro"][0]["items"][0]["key"] == "vn-cpi"  # tên, đơn vị có sẵn trong danh sách


def test_macro_year_ago_needs_a_point_about_one_year_back():
    pts = [(month_end(2025, 6), 1.0), (month_end(2026, 9), 2.0), (month_end(2026, 10), 3.0), (month_end(2026, 11), 4.0)]
    row = {r["key"]: r for g in rt.macro({"vn-cpi": eco_bars(pts)})["groups"] for r in g["items"]}["vn-cpi"]
    assert row["year_ago"] is None  # điểm gần nhất cách 17 tháng: không coi là cùng kỳ


def test_history_of_macro_item_is_scaled_and_has_period():
    bars = eco_bars([(month_end(2026, 9), -1.0e3), (month_end(2026, 10), 144.0e3), (month_end(2026, 11), -6.0e3)])
    out = rt.history(rt.get("us-nfp"), bars)
    assert [p["value"] for p in out["points"]] == [-1.0, 144.0, -6.0]  # người -> nghìn việc làm
    assert (out["unit"], out["freq"], out["period"], out["prev_label"], out["market"]) == ("nghìn việc làm", "M", "T11/2026", "Kỳ trước", False)
    assert (out["stats"]["prev"], out["stats"]["change_bp"]) == (144.0, -150.0)
    assert "freq" not in rt.history(rt.get("vn-10y"), [bar(0, 4.5)])  # lãi suất không có kỳ


def test_economics_histories_fetches_in_parallel_caches_and_keeps_old_copy_on_error(monkeypatch):
    tv = TradingViewClient(cache_ttl=15)
    calls, fail = [], set()

    def fetch(ticker, resolution, count):
        calls.append(ticker)
        if ticker in fail:
            raise TradingViewError(f"{ticker} down")
        return [[1798156800.0, 1.0, 1.0, 1.0, float(len(calls)), 0]]

    monkeypatch.setattr(tv, "_fetch_bars", fetch)
    out = tv.economics_histories(["ECONOMICS:A", "ECONOMICS:B", "ECONOMICS:A"])
    assert set(out) == {"ECONOMICS:A", "ECONOMICS:B"} and sorted(calls) == ["ECONOMICS:A", "ECONOMICS:B"]
    assert tv.economics_histories(["ECONOMICS:A"]) == {"ECONOMICS:A": out["ECONOMICS:A"]} and len(calls) == 2  # cache
    assert tv.daily_history("ECONOMICS:B") == out["ECONOMICS:B"] and len(calls) == 2  # bấm vào dòng: dùng lại

    # Hết hạn: nạp lại qua Refresher (trên server chạy luồng nền, người xem nhận bản cũ ngay; ở đây không có app context
    # nên chạy tại chỗ, kết quả đã là bản mới). Mã lỗi giữ bản cũ.
    fail.add("ECONOMICS:B")
    real = time.monotonic  # tvmod.time chính là module time: giữ hàm thật trước khi thay
    monkeypatch.setattr(tvmod.time, "monotonic", lambda: real() + tvmod.ECONOMICS_CACHE_TTL + 1)
    again = tv.economics_histories(["ECONOMICS:A", "ECONOMICS:B"])
    assert len(calls) == 4
    assert again["ECONOMICS:A"][0]["close"] != out["ECONOMICS:A"][0]["close"]  # bản vừa nạp lại
    assert again["ECONOMICS:B"] == out["ECONOMICS:B"]  # lỗi: vẫn bản cũ
    monkeypatch.setattr(tvmod.time, "monotonic", real)
    tv.economics_histories(["ECONOMICS:A", "ECONOMICS:B"])
    assert len(calls) == 4  # bản cũ của mã lỗi được giữ thêm ECONOMICS_RETRY giây, không hỏi lại ngay


def test_economics_histories_reports_failed_ticker_as_none_and_retries_later(monkeypatch):
    tv = TradingViewClient(cache_ttl=15)
    calls = []

    def fetch(ticker, resolution, count):
        calls.append(ticker)
        raise TradingViewError("symbol_error")

    monkeypatch.setattr(tv, "_fetch_bars", fetch)
    assert tv.economics_histories(["ECONOMICS:X"]) == {"ECONOMICS:X": None}
    assert tv.economics_histories(["ECONOMICS:X"]) == {"ECONOMICS:X": None} and len(calls) == 1  # chưa tới lúc thử lại
    real = time.monotonic  # tvmod.time chính là module time: giữ hàm thật trước khi thay
    monkeypatch.setattr(tvmod.time, "monotonic", lambda: real() + tvmod.ECONOMICS_RETRY + 1)
    tv.economics_histories(["ECONOMICS:X"])
    assert len(calls) == 2
    off = TradingViewClient(cache_ttl=0)  # tắt cache: luôn hỏi lại
    monkeypatch.setattr(off, "_fetch_bars", fetch)
    off.economics_histories(["ECONOMICS:X"])
    off.economics_histories(["ECONOMICS:X"])
    assert len(calls) == 4


class FakeMacroTV(FakeTV):
    def __init__(self, got):
        super().__init__()
        self.got = got

    def economics_histories(self, tickers):
        self.asked.append(tuple(tickers))
        return {t: self.got.get(t) for t in tickers}


def test_api_rate_macro(app):
    fake = FakeMacroTV({"ECONOMICS:VNIRYY": eco_bars([(month_end(2026, 10), 5.08), (month_end(2026, 11), 3.14)])})
    app.extensions["tradingview"] = fake
    client = app.test_client()
    body = client.get("/api/rates/macro").get_json()
    assert fake.asked == [rt.MACRO_TICKERS]
    rows = {r["key"]: r for g in body["groups"] for r in g["items"]}
    assert (rows["vn-cpi"]["value"], rows["vn-cpi"]["prev"], rows["vn-cpi"]["period"]) == (3.14, 5.08, "T11/2026")
    assert len(body["missing"]) == len(rt.MACRO_ITEMS) - 1 and body["source"]["name"] == "Trading Economics qua TradingView"

    app.extensions["tradingview"] = FakeMacroTV({})  # mọi chỉ tiêu lỗi
    resp = client.get("/api/rates/macro")
    assert resp.status_code == 502 and "vĩ mô" in resp.get_json()["error"]


class FakeExportsTV(FakeTV):
    def daily_history(self, ticker):
        self.asked.append(ticker)
        return eco_bars([(month_end(2026, 7), 53095000000.0), (month_end(2026, 8), 54795000000.0)])  # USD, số thật


def test_api_rate_history_of_macro_item(app):
    fake = FakeExportsTV()
    app.extensions["tradingview"] = fake
    app.extensions["rate_quotes"] = FakeFeed()
    body = app.test_client().get("/api/rates/history/vn-export").get_json()
    assert fake.asked == ["ECONOMICS:VNEXP"]
    assert [p["value"] for p in body["points"]] == [53.095, 54.795] and body["unit"] == "tỷ USD"
    assert (body["period"], body["stats"]["change_bp"]) == ("T8/2026", 1.7)
    resp = app.test_client().get("/api/rates/history/vn-cpi?resolution=60")
    assert resp.status_code == 400  # vĩ mô không có nến trong ngày
