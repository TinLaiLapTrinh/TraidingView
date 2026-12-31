"""Test giá realtime DNSE: ký, quy đổi đơn vị, luồng WebSocket (máy chủ giả cục bộ), SSE.

Không gọi mạng thật. Mẫu tin lấy từ phản hồi thật của DNSE ngày 14/12/2026.
"""

import asyncio
import base64
import hashlib
import hmac
import json
import threading
import time
from datetime import datetime, timezone
from urllib.parse import unquote

import pytest

from app import create_app
from app.services import dnse
from app.services.dnse import DnseChartClient, DnseError, DnseStream, Subscriber

# Gói khớp lệnh thật (tick.G1) và secdef thật của FPT.
TICK_FPT = {
    "T": "t", "boardId": "G1", "grossTradeAmount": 102.664375, "highestPrice": 48.2,
    "isin": "VN000000FPT1", "lowestPrice": 47.65, "marketId": "STO", "matchPrice": 47.8,
    "matchQtty": 20, "openPrice": 47.65, "symbol": "FPT",
    "time": {"Nanos": 881000000, "Seconds": 1797221090}, "totalVolumeTraded": 214310,
    "tradingSessionId": "40",
}
SECDEF_FPT = {
    "marketId": "STO", "boardId": "G1", "symbol": "FPT", "basicPrice": 47.6,
    "ceilingPrice": 50.9, "floorPrice": 44.3, "time": "2026-12-11 20:49:23.186",
}
# Gói nến thật (kênh ohlc): nến ngày FPT (DNSE đặt 09:00 giờ VN) và nến 5 phút VNINDEX.
BAR_FPT_1D = {
    "T": "b", "close": 47.9, "high": 48.2, "lastUpdated": 1797222253, "low": 47.65, "open": 47.65,
    "resolution": "1D", "symbol": "FPT", "time": 1797213600, "type": "STOCK", "volume": 2420700,
}
BAR_VNINDEX_5 = {
    "T": "b", "close": 1677.06, "high": 1677.38, "lastUpdated": 1797222245, "low": 1675.18, "open": 1675.32,
    "resolution": "5", "symbol": "VNINDEX", "time": 1797222000, "type": "INDEX", "volume": 3039616,
}
LATEST_FPT = {
    "marketId": "STO", "boardId": "G1", "symbol": "FPT", "matchPrice": 47.7, "matchQtty": 100,
    "totalVolumeTraded": 200000, "grossTradeAmount": 95.4, "highestPrice": 48.2,
    "lowestPrice": 47.65, "openPrice": 47.65, "time": "2026-12-14 10:00:00.000",
}


class FakeRest:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def security_definition(self, symbol, board="G1"):
        self.calls.append(("secdef", symbol))
        if self.fail:
            raise DnseError("rest down")
        return dict(SECDEF_FPT, symbol=symbol)

    def latest_trade(self, symbol, board="G1"):
        self.calls.append(("latest", symbol))
        return dict(LATEST_FPT, symbol=symbol)


def make_stream(**kwargs):
    """DnseStream không tự mở luồng nền (để test từng phần)."""
    s = DnseStream("key", "secret", rest=kwargs.pop("rest", FakeRest()), **kwargs)
    s._ensure_started = lambda: None
    return s


# ---------- Ký ----------
def test_ws_auth_message_signature():
    msg = dnse.ws_auth_message("my-key", "my-secret", timestamp=1700000000, nonce="123")
    expected = hmac.new(b"my-secret", b"my-key:1700000000:123", hashlib.sha256).hexdigest()
    assert msg == {
        "action": "auth", "api_key": "my-key", "signature": expected,
        "timestamp": 1700000000, "nonce": "123",
    }


def test_rest_headers_signature():
    date = "Mon, 14 Dec 2026 04:00:00 +0000"
    h = dnse.rest_headers("k", "s", "GET", "/price/FPT/secdef", date=date, nonce="abc")
    assert h["Date"] == date and h["x-api-key"] == "k" and h["version"] == dnse.API_VERSION
    signed = f"(request-target): get /price/FPT/secdef\ndate: {date}\nnonce: abc"
    expected = base64.b64encode(hmac.new(b"s", signed.encode(), hashlib.sha256).digest()).decode()
    sig = h["X-Signature"].split('signature="')[1].split('"')[0]
    assert unquote(sig) == expected
    assert 'keyId="k"' in h["X-Signature"] and 'nonce="abc"' in h["X-Signature"]


# ---------- Quy đổi đơn vị ----------
def test_trade_fields_units():
    f = dnse.trade_fields(TICK_FPT)
    assert f["price"] == 47800  # nghìn đồng -> đồng
    assert (f["open"], f["high"], f["low"]) == (47650, 48200, 47650)
    assert f["volume"] == 2_143_100  # lô 10 cp -> cổ phiếu (khớp KL nến ngày thật)
    assert f["value"] == 102_664_375_000  # tỷ đồng -> đồng
    assert f["time"] == 1797221090881


def test_epoch_ms_formats():
    vn = dnse.epoch_ms("2026-12-14 11:04:50.881")  # chuỗi REST = giờ Việt Nam
    assert vn == int(datetime(2026, 12, 14, 4, 4, 50, 881000, tzinfo=timezone.utc).timestamp() * 1000)
    assert dnse.epoch_ms({"Seconds": 10, "Nanos": 500_000_000}) == 10_500
    assert dnse.epoch_ms("2026-12-14T04:04:50Z") == vn - 881
    assert dnse.epoch_ms(None) is None and dnse.epoch_ms("không phải ngày") is None


def test_build_quote_change_and_stale_ref():
    state = {**dnse.trade_fields(TICK_FPT), **dnse.secdef_fields(SECDEF_FPT)}
    q = dnse.build_quote("FPT", state)
    assert (q["ref"], q["ceiling"], q["floor"]) == (47600, 50900, 44300)
    assert q["change"] == 200 and q["change_pct"] == 0.42

    # Tham chiếu công bố SAU lệnh khớp (tối hôm trước phiên mới): không tính thay đổi.
    late = dict(state, ref_time=state["time"] + 1)
    assert dnse.build_quote("FPT", late)["change"] is None


# ---------- Trạng thái + người theo dõi ----------
def test_merge_notifies_and_rest_snapshot_does_not_override_newer_tick():
    s = make_stream()
    sub = s.subscribe({"FPT": "HOSE:FPT"})
    s._merge("FPT", trade=TICK_FPT)
    dirty, _ = sub.wait(0)
    assert dirty == {"FPT"}
    assert s.quote("FPT")["price"] == 47800

    # Ảnh chụp REST (10:00) về sau lệnh khớp 11:04: chỉ lấy tham chiếu, giữ giá mới.
    s._merge("FPT", trade=LATEST_FPT, secdef=SECDEF_FPT, from_rest=True)
    q = s.quote("FPT")
    assert q["price"] == 47800 and q["ref"] == 47600 and q["change"] == 200


def test_subscriber_coalesces_updates():
    sub = Subscriber({"FPT": "HOSE:FPT", "HPG": "HOSE:HPG"})
    for _ in range(50):
        sub.notify("FPT")
    sub.notify("HPG")
    sub.notify_status()
    assert sub.wait(0) == ({"FPT", "HPG"}, True)
    assert sub.wait(0) == (set(), False)


def test_refcount_unsubscribe():
    s = make_stream()
    a = s.subscribe({"FPT": "HOSE:FPT", "HPG": "HOSE:HPG"})
    b = s.subscribe({"FPT": "HOSE:FPT"})
    s.unsubscribe(a)
    assert s.watched() == ["FPT"]
    s.unsubscribe(b)
    s.unsubscribe(b)  # gọi lại không lỗi
    assert s.watched() == []


class FakeWs:
    def __init__(self):
        self.sent = []

    async def send(self, raw):
        self.sent.append(json.loads(raw))


def test_sync_subscribes_diff_respects_limit_and_loads_snapshot():
    rest = FakeRest()
    s = make_stream(rest=rest, max_symbols=2)
    s.subscribe({"FPT": "HOSE:FPT", "HPG": "HOSE:HPG", "VNM": "HOSE:VNM"})
    ws = FakeWs()
    asyncio.run(s._sync(ws))
    assert ws.sent == [{"action": "subscribe", "channels": [{"name": "tick.G1.json", "symbols": ["FPT", "HPG"]}]}]
    assert s.status()["limited"] is True

    s._pool.shutdown(wait=True)  # chờ ảnh chụp REST chạy xong
    assert sorted(rest.calls) == [("latest", "FPT"), ("latest", "HPG"), ("secdef", "FPT"), ("secdef", "HPG")]
    assert s.quote("HPG")["price"] == 47700

    # Bớt FPT: chỉ gửi unsubscribe FPT, thêm VNM vào chỗ trống.
    s._wanted.pop((s._tick_channel, "FPT"))
    ws.sent.clear()
    s._pool = dnse.ThreadPoolExecutor(max_workers=1)
    asyncio.run(s._sync(ws))
    assert ws.sent[0] == {"action": "unsubscribe", "channels": [{"name": "tick.G1.json", "symbols": ["FPT"]}]}
    assert ws.sent[1]["channels"][0]["symbols"] == ["VNM"]
    assert s.status()["limited"] is False


def test_bar_fields_units_and_time():
    b = dnse.bar_fields(BAR_FPT_1D)
    # Nến ngày: 09:00 giờ VN -> 00:00 UTC cùng ngày (trùng mốc nến ngày của /api/history).
    assert b["time"] == 1797206400 and b["resolution"] == "D"
    assert (b["open"], b["high"], b["low"], b["close"]) == (47650, 48200, 47650, 47900)
    assert b["volume"] == 2_420_700  # đã là cổ phiếu

    idx = dnse.bar_fields(BAR_VNINDEX_5)  # chỉ số: giữ nguyên điểm, mốc nến phút giữ nguyên
    assert idx["time"] == 1797222000 and idx["resolution"] == "5"
    assert idx["close"] == 1677.06 and idx["open"] == 1675.32

    assert dnse.bar_fields(dict(BAR_FPT_1D, resolution="3")) is None  # khung app không dùng
    assert dnse.bar_fields(dict(BAR_FPT_1D, resolution="1H"))["resolution"] == "60"


def test_bars_subscribe_sync_and_merge():
    s = make_stream()
    sub = s.subscribe({"FPT": "HOSE:FPT"}, bars=[("FPT", "D"), ("FPT", "5")])
    assert s.watched() == ["FPT", "FPT@D", "FPT@5"]
    ws = FakeWs()
    asyncio.run(s._sync(ws))
    names = {m["channels"][0]["name"]: m["channels"][0]["symbols"] for m in ws.sent}
    assert names == {"tick.G1.json": ["FPT"], "ohlc.1D.json": ["FPT"], "ohlc.5.json": ["FPT"]}
    s._pool.shutdown(wait=True)  # ảnh chụp REST của kênh tick (chỉ kênh tick mới gọi REST)
    assert sub.wait(0)[0] == {"FPT"}
    assert [c for c in s._rest.calls if c[0] == "secdef"] == [("secdef", "FPT")]

    s._merge_bar(BAR_FPT_1D)
    assert sub.wait(0) == ({("FPT", "D")}, False)
    assert s.bar("FPT", "D")["close"] == 47900
    s._merge_bar(dict(BAR_FPT_1D, time=1797213600 - 86400, close=1.0))  # nến hôm trước về muộn: bỏ
    assert s.bar("FPT", "D")["close"] == 47900
    s._merge_bar(dict(BAR_FPT_1D, resolution="15"))  # không ai xem khung 15: lưu nhưng không báo
    assert sub.wait(0) == (set(), False)

    s.unsubscribe(sub)
    assert s.watched() == []
    with pytest.raises(ValueError):
        s.subscribe({"FPT": "HOSE:FPT"}, bars=[("FPT", "W")])


def test_rest_failure_backs_off():
    rest = FakeRest(fail=True)
    s = make_stream(rest=rest)
    s.subscribe({"FPT": "HOSE:FPT"})
    asyncio.run(s._sync(FakeWs()))
    s._pool.shutdown(wait=True)
    assert rest.calls == [("secdef", "FPT")]
    # Lệnh khớp tiếp theo không gọi lại REST ngay (chờ hết thời gian giãn).
    with s._lock:
        assert s._claim_snapshot("FPT") is False


TICK_DAY = "2026-12-14"  # ngày của TICK_FPT


def fallback_stream(monkeypatch, answer):
    """Stream có REST luôn lỗi và nguồn tham chiếu dự phòng `answer(symbols)`; trả (stream, các lượt hỏi nguồn dự phòng)."""
    monkeypatch.setattr(dnse, "today_vn", lambda: TICK_DAY)
    asked = []
    s = make_stream(rest=FakeRest(fail=True))
    s.ref_fallback = lambda symbols: asked.append(symbols) or answer(symbols)
    s.subscribe({"FPT": "HOSE:FPT", "HPG": "HOSE:HPG", "VIC": "HOSE:VIC"})
    return s, asked


def test_fallback_reference_gives_change_and_asks_once_for_all_watched(monkeypatch):
    ref = {"ref": 47_600, "ceiling": 50_900, "floor": 44_300, "day": TICK_DAY}
    s, asked = fallback_stream(monkeypatch, lambda symbols: {x: ref for x in symbols})
    asyncio.run(s._sync(FakeWs()))
    s._pool.shutdown(wait=True)
    assert asked == [["FPT", "HPG", "VIC"]]  # ba mã cùng thiếu: hỏi gộp một lần
    s._merge("FPT", trade=TICK_FPT)
    q = s.quote("FPT")
    assert (q["price"], q["ref"], q["ceiling"], q["change"], q["change_pct"]) == (47_800, 47_600, 50_900, 200, 0.42)
    with s._lock:
        assert s._claim_snapshot("FPT") is False  # đã có tham chiếu hôm nay: không hỏi DNSE nữa


def test_fallback_reference_of_today_is_not_mixed_with_an_older_price(monkeypatch):
    s, _ = fallback_stream(monkeypatch, lambda symbols: {x: {"ref": 1, "ceiling": 2, "floor": 1, "day": "2026-12-15"} for x in symbols})
    s._merge("FPT", trade=TICK_FPT, from_rest=True)  # giá khớp ngày 14, tham chiếu ngày 15
    s._load_snapshot("FPT")
    assert s.quote("FPT")["ref"] == 1 and s.quote("FPT")["change"] is None


def test_failing_fallback_rests_before_being_asked_again(monkeypatch):
    def broken(symbols):
        raise RuntimeError("VPS chặn")

    s, asked = fallback_stream(monkeypatch, broken)
    for sym in ("FPT", "HPG", "VIC"):
        s._load_snapshot(sym)
    assert len(asked) == 1
    with s._lock:
        assert s._claim_snapshot("FPT") is False


def test_rest_pauses_after_repeated_network_errors_then_recovers(monkeypatch):
    now, calls = [1000.0], []
    monkeypatch.setattr(dnse, "time", type("T", (), {"monotonic": staticmethod(lambda: now[0])}))
    monkeypatch.setattr(dnse, "rest_headers", lambda *a: {})
    client = dnse.DnseRestClient("k", "s")
    up = [False]

    class Ok:
        status_code = 200

        def json(self):
            return []

    def get(url, **kwargs):
        calls.append(url)
        if not up[0]:
            raise dnse.requests.ConnectTimeout("hết giờ")
        return Ok()

    monkeypatch.setattr(client._session, "get", get)
    for _ in range(10):
        with pytest.raises(DnseError):
            client.security_definition("FPT")
    assert len(calls) == dnse.REST_DOWN_AFTER  # sau đó báo lỗi ngay, không chờ 10 giây mỗi lần
    now[0] += dnse.REST_DOWN_FOR
    with pytest.raises(DnseError):
        client.security_definition("FPT")
    with pytest.raises(dnse.DnseDown):  # thử lại vẫn lỗi: ngừng tiếp ngay
        client.security_definition("FPT")
    assert len(calls) == dnse.REST_DOWN_AFTER + 1
    now[0] += dnse.REST_DOWN_FOR
    up[0] = True
    assert client.security_definition("FPT") is None and client.security_definition("FPT") is None
    assert len(calls) == dnse.REST_DOWN_AFTER + 3


def test_app_uses_vps_as_reference_fallback_only_when_enabled(tmp_path):
    from app.config import Config

    for enabled in (True, False):
        app = create_app(type("Cfg", (Config,), {
            "DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "t.db"), "DNSE_API_KEY": "k", "DNSE_API_SECRET": "s", "VPS_ENABLED": enabled,
        }))
        assert (app.extensions["dnse"].ref_fallback is not None) is enabled


def test_handle_ping_and_tick():
    s = make_stream()
    ws = FakeWs()
    asyncio.run(s._handle(ws, {"action": "ping", "timestamp": 1}))
    assert ws.sent == [{"action": "pong"}]
    asyncio.run(s._handle(ws, dict(TICK_FPT, boardId="G3")))  # bảng khác: bỏ qua
    assert s.quote("FPT") is None
    asyncio.run(s._handle(ws, TICK_FPT))
    assert s.quote("FPT")["price"] == 47800


# ---------- Luồng thật với máy chủ DNSE giả ----------
class FakeDnseServer:
    """Giả lập giao thức DNSE: welcome -> auth (kiểm chữ ký) -> subscribe -> đẩy tick + ping."""

    def __init__(self, api_key="key", api_secret="secret"):
        self.key, self.secret = api_key, api_secret
        self.received = []
        self.port = None
        self._ready = threading.Event()
        self._stop = None
        self._loop = None
        self._thread = threading.Thread(target=lambda: asyncio.run(self._main()), daemon=True)

    def __enter__(self):
        self._thread.start()
        assert self._ready.wait(5)
        return self

    def __exit__(self, *exc):
        self._loop.call_soon_threadsafe(self._stop.set_result, None)
        self._thread.join(5)

    async def _main(self):
        from websockets.asyncio.server import serve

        self._loop = asyncio.get_running_loop()
        self._stop = self._loop.create_future()
        async with serve(self._handler, "127.0.0.1", 0) as server:
            self.port = server.sockets[0].getsockname()[1]
            self._ready.set()
            await self._stop

    async def _handler(self, ws):
        await ws.send(json.dumps({"action": "welcome", "session_id": "test"}))
        auth = json.loads(await ws.recv())
        self.received.append(auth)
        expected = hmac.new(
            self.secret.encode(), f"{auth['api_key']}:{auth['timestamp']}:{auth['nonce']}".encode(), hashlib.sha256
        ).hexdigest()
        if auth.get("api_key") != self.key or auth.get("signature") != expected:
            await ws.send(json.dumps({"action": "auth_error", "message": "invalid signature"}))
            return
        await ws.send(json.dumps({"action": "auth_success", "rate_limit": {"subscriptions_max": 100}}))
        async for raw in ws:
            msg = json.loads(raw)
            self.received.append(msg)
            if msg.get("action") == "subscribe":
                channel = msg["channels"][0]["name"]
                await ws.send(json.dumps({"action": "ping", "timestamp": 1}))
                for sym in msg["channels"][0]["symbols"]:
                    if channel.startswith("ohlc."):
                        res = channel.split(".")[1]
                        await ws.send(json.dumps(dict(BAR_FPT_1D, symbol=sym, resolution=res)))
                    else:
                        await ws.send(json.dumps(dict(TICK_FPT, symbol=sym)))


def wait_for(cond, timeout=5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_stream_end_to_end_with_fake_server():
    with FakeDnseServer() as server:
        s = DnseStream("key", "secret", ws_url=f"ws://127.0.0.1:{server.port}", rest=FakeRest())
        sub = s.subscribe({"FPT": "HOSE:FPT"}, bars=[("FPT", "D")])
        try:
            # Ảnh chụp REST (47.700 lúc 10:00) có thể về trước lệnh khớp WebSocket (47.800 lúc 11:04): chờ giá WS.
            assert wait_for(lambda: (s.quote("FPT") or {}).get("price") == 47800)
            assert wait_for(lambda: s.bar("FPT", "D") is not None)
            assert s.bar("FPT", "D")["time"] == 1797206400
            assert s.status()["state"] == "connected"
            subs = [m["channels"][0]["name"] for m in server.received if m.get("action") == "subscribe"]
            assert server.received[0]["action"] == "auth"
            assert sorted(subs) == ["ohlc.1D.json", "tick.G1.json"]
            assert wait_for(lambda: {"action": "pong"} in server.received)  # trả lời ping của máy chủ
        finally:
            s.unsubscribe(sub)
            s.close()


def test_stream_reports_auth_error():
    with FakeDnseServer() as server:
        s = DnseStream("key", "wrong-secret", ws_url=f"ws://127.0.0.1:{server.port}", rest=FakeRest())
        sub = s.subscribe({"FPT": "HOSE:FPT"})
        try:
            assert wait_for(lambda: s.status()["state"] == "error")
            assert "invalid signature" in s.status()["error"]
        finally:
            s.unsubscribe(sub)
            s.close()



# ---------- Nến giây (gom từ nhật ký lệnh khớp) ----------
def vn_ms(day, hms, ms=0):
    """'2026-12-14', '09:15:02' -> unix mili giây (giờ Việt Nam)."""
    return int(datetime.fromisoformat(f"{day}T{hms}+07:00").timestamp() * 1000) + ms


def rest_trade(day, hms, price, qty, total, ms=0):
    """Một dòng của REST /price/<mã>/trades (giá nghìn đồng, KL lô 10 cp, giờ VN không kèm múi giờ)."""
    return {
        "symbol": "FPT", "boardId": "G1", "matchPrice": price, "matchQtty": qty,
        "totalVolumeTraded": total, "time": f"{day} {hms}.{ms:03d}",
    }


def ws_tick(day, hms, price, qty, total, ms=0):
    t = vn_ms(day, hms, ms)
    return dict(TICK_FPT, matchPrice=price, matchQtty=qty, totalVolumeTraded=total,
                time={"Seconds": t // 1000, "Nanos": t % 1000 * 1_000_000})


def test_tape_trade_units_and_validation():
    # Lô 10 cp như totalVolumeTraded; giá nghìn đồng.
    assert dnse.tape_trade(TICK_FPT) == (1797221090881, 47800, 200, 2143100)
    assert dnse.tape_trade(rest_trade("2026-12-14", "09:15:02", 247.5, 20, 20, 11)) == (
        vn_ms("2026-12-14", "09:15:02", 11), 247500, 200, 200)
    assert dnse.tape_trade(dict(TICK_FPT, matchQtty=None)) is None
    assert dnse.tape_trade(dict(TICK_FPT, matchPrice=0)) is None


def test_trade_tape_dedupes_sorts_and_tracks_contiguity():
    D = "2026-12-14"
    t = lambda hms, qty, total: (vn_ms(D, hms), 10000, qty, total)  # noqa: E731
    tape = dnse.TradeTape(D)
    assert tape.covered_ms() is None
    assert tape.add([t("09:15:00", 10, 10), t("09:15:01", 20, 30)]) == 2
    assert tape.contig == 30 and tape.covered_ms() == vn_ms(D, "09:15:01")
    # Lệnh 09:15:03 về trước, lệnh 09:15:02 (tổng 40) bị lỡ: đoạn liền mạch dừng ở 30.
    assert tape.add([t("09:15:03", 10, 50)]) == 1
    assert tape.contig == 30
    # REST lấp lại: trùng thì bỏ, lệnh thiếu chèn đúng chỗ, đoạn liền mạch chạy tới cuối.
    assert tape.add([t("09:15:01", 20, 30), t("09:15:02", 10, 40), t("09:15:03", 10, 50)]) == 1
    assert [tr[3] for tr in tape.trades] == [10, 30, 40, 50]
    assert tape.contig == 50 and tape.covered_ms() == vn_ms(D, "09:15:03")
    assert tape.add([t("09:15:03", 10, 50)]) == 0


def test_aggregate_seconds_bars():
    D = "2026-12-14"
    trades = [
        (vn_ms(D, "09:15:01", 100), 10000, 100, 100),
        (vn_ms(D, "09:15:03", 900), 10200, 200, 300),
        (vn_ms(D, "09:15:04"), 9900, 300, 600),
        (vn_ms(D, "09:15:12"), 10100, 400, 1000),  # 09:15:05-09:15:09 không khớp: không có nến
    ]
    t0 = vn_ms(D, "09:15:00") // 1000
    assert dnse.aggregate(trades, 5) == [
        {"time": t0, "open": 10000, "high": 10200, "low": 9900, "close": 9900, "volume": 600},
        {"time": t0 + 10, "open": 10100, "high": 10100, "low": 10100, "close": 10100, "volume": 400},
    ]
    assert [b["time"] - t0 for b in dnse.aggregate(trades, 1)] == [1, 3, 4, 12]
    tape = dnse.TradeTape(D)
    tape.add(trades)
    assert tape.last_bars(1, 2) == dnse.aggregate(trades, 1)[-2:]
    assert tape.last_bars(5, 2) == tape.bars(5)
    assert tape.last_bars(30, 2) == [dict(tape.bars(30)[0])]


def test_seconds_bars_run_live_from_ticks():
    D = "2026-12-14"
    s = make_stream()
    plain = s.subscribe({"FPT": "HOSE:FPT"})
    s._merge("FPT", trade=ws_tick(D, "10:00:00", 50.0, 10, 10))
    assert s._tapes == {}  # chưa ai xem nến giây: không ghi nhật ký
    sub = s.subscribe({"FPT": "HOSE:FPT"}, bars=[("FPT", "5S")])
    assert s.watched() == ["FPT", "FPT@5S"]
    ws = FakeWs()
    asyncio.run(s._sync(ws))
    # Nến giây không có kênh riêng: chỉ cần kênh tick.
    assert [m["channels"][0]["name"] for m in ws.sent] == ["tick.G1.json"]
    s._pool.shutdown(wait=True)
    sub.wait(0)
    plain.wait(0)

    s._merge("FPT", trade=ws_tick(D, "10:00:01", 50.1, 10, 20))
    assert sub.wait(0)[0] == {"FPT", ("FPT", "5S")}
    assert plain.wait(0)[0] == {"FPT"}
    s._merge("FPT", trade=ws_tick(D, "10:00:03", 50.3, 20, 40))
    s._merge("FPT", trade=ws_tick(D, "10:00:06", 49.9, 10, 50))
    t0 = vn_ms(D, "10:00:00") // 1000
    assert s.bar("FPT", "5S") == {
        "symbol": "FPT", "resolution": "5S", "time": t0 + 5, "open": 49900, "high": 49900, "low": 49900,
        "close": 49900, "volume": 100,
        "prev": {"time": t0, "open": 50100, "high": 50300, "low": 50100, "close": 50300, "volume": 300},
    }
    assert s.bar("FPT", "1S")["time"] == t0 + 6  # khung khác tính ngay từ cùng nhật ký
    # Gói trùng (vd. gửi lại sau khi nối lại) không báo lại.
    sub.wait(0)
    s._merge("FPT", trade=ws_tick(D, "10:00:06", 49.9, 10, 50))
    assert ("FPT", "5S") not in sub.wait(0)[0]
    # Phiên sau: nhật ký mới; lệnh của phiên trước về muộn thì bỏ.
    s._merge("FPT", trade=ws_tick("2026-12-15", "09:15:00", 50.0, 10, 10))
    assert s._tapes["FPT"].day == "2026-12-15" and len(s._tapes["FPT"].trades) == 1
    s._merge("FPT", trade=ws_tick(D, "14:45:00", 50.0, 10, 60))
    assert len(s._tapes["FPT"].trades) == 1
    s.unsubscribe(sub)
    assert s.watched() == ["FPT"]


class TradeRest(FakeRest):
    """REST giả có nhật ký lệnh khớp, lọc theo from/to như DNSE."""

    def __init__(self, rows):
        super().__init__()
        self.rows = rows

    def trades(self, symbol, start, end, board="G1"):
        self.calls.append(("trades", symbol, start, end))
        return [r for r in self.rows if start * 1000 <= dnse.epoch_ms(r["time"]) <= end * 1000 + 999]


def test_trade_bars_load_latest_session_then_only_missing_part():
    FRI, MON = "2026-12-11", "2026-12-14"
    rest = TradeRest([
        rest_trade(FRI, "14:29:58", 50.0, 10, 10),
        rest_trade(FRI, "14:29:59", 50.5, 20, 30),
        rest_trade(FRI, "14:45:00", 51.0, 100, 130),
    ])
    s = make_stream(rest=rest)
    s._clock = lambda: vn_ms(MON, "08:30:00") / 1000  # sáng thứ Hai, chưa mở phiên

    bars = s.trade_bars("FPT", "1S")
    assert [b["close"] for b in bars] == [50000, 50500, 51000]
    assert [b["volume"] for b in bars] == [100, 200, 1000]
    days = [datetime.fromtimestamp(c[2], dnse.VN_TZ).date().isoformat() for c in rest.calls]
    assert days == [MON, FRI]  # bỏ qua thứ Bảy, Chủ nhật
    assert [b["time"] for b in s.trade_bars("FPT", "30S")] == [vn_ms(FRI, "14:29:30") // 1000, vn_ms(FRI, "14:45:00") // 1000]

    # Gọi lại: chỉ xem hôm nay có phiên chưa và tải phần sau lệnh cuối đã có của thứ Sáu.
    rest.calls.clear()
    s.trade_bars("FPT", "5S")
    assert [(c[2], c[3]) for c in rest.calls] == [
        (dnse.day_start(MON), vn_ms(MON, "08:30:00") // 1000),
        (vn_ms(FRI, "14:45:00") // 1000, dnse.day_start(FRI) + dnse.DAY - 1),
    ]

    # Phiên thứ Hai bắt đầu: nhật ký chuyển sang phiên mới, tải từ đầu ngày.
    rest.rows += [rest_trade(MON, "09:15:01", 52.0, 50, 50), rest_trade(MON, "09:15:02", 52.1, 10, 60)]
    s._clock = lambda: vn_ms(MON, "09:20:00") / 1000
    assert [b["close"] for b in s.trade_bars("FPT", "1S")] == [52000, 52100]
    # WebSocket rớt một lệnh (tổng 70): lần sau chỉ tải từ lệnh cuối của đoạn liền mạch.
    sub = s.subscribe({"FPT": "HOSE:FPT"}, bars=[("FPT", "1S")])
    s._merge("FPT", trade=ws_tick(MON, "09:15:09", 52.3, 10, 80))
    rest.rows += [rest_trade(MON, "09:15:05", 52.2, 10, 70), rest_trade(MON, "09:15:09", 52.3, 10, 80)]
    rest.calls.clear()
    bars = s.trade_bars("FPT", "1S")
    assert [c[2] for c in rest.calls] == [vn_ms(MON, "09:15:02") // 1000]
    assert [b["close"] for b in bars] == [52000, 52100, 52200, 52300]
    assert s._tapes["FPT"].contig == 800
    s.unsubscribe(sub)

    with pytest.raises(ValueError):
        s.trade_bars("FPT", "2S")
    s_empty = make_stream(rest=TradeRest([]))
    s_empty._clock = s._clock
    assert s_empty.trade_bars("FPT", "5S") == []


def test_rest_trades_follows_pages(monkeypatch):
    client = dnse.DnseRestClient("key", "secret")
    pages = {None: ({"trades": [{"n": 1}], "nextPageToken": "p2"}), "p2": ({"trades": [{"n": 2}], "nextPageToken": None})}
    seen = []

    def fake_get(path, params):
        seen.append((path, dict(params)))
        return pages[params.get("nextPageToken")]

    monkeypatch.setattr(client, "_get", fake_get)
    assert client.trades("FPT", 100, 200) == [{"n": 1}, {"n": 2}]
    assert seen[0] == ("/price/FPT/trades", {"boardId": "G1", "from": 100, "to": 200, "limit": 1000, "order": "ASC"})
    assert seen[1][1]["nextPageToken"] == "p2"
    monkeypatch.setattr(client, "_get", lambda path, params: {"trades": [{"n": 1}], "nextPageToken": "again"})
    assert len(client.trades("FPT", 100, 200, max_pages=3)) == 3  # không lật trang mãi

# ---------- Route /api/stream ----------
class FakeStream:
    def __init__(self):
        self.subs = []
        self.unsubscribed = []

    def subscribe(self, tickers, bars=()):
        sub = Subscriber(tickers, bars)
        self.subs.append(sub)
        return sub

    def bar(self, symbol, res):
        return {"symbol": symbol, "resolution": res, "time": 1797222000, "close": 47900} if symbol == "FPT" else None

    def unsubscribe(self, sub):
        self.unsubscribed.append(sub)

    def quote(self, symbol):
        return {"symbol": symbol, "price": 47800, "change": 200} if symbol == "FPT" else None

    def status(self):
        return {"state": "connected", "error": None, "limited": False}


@pytest.fixture
def app():
    app = create_app()
    app.config["TESTING"] = True
    return app


def test_stream_disabled_returns_503(app):
    app.extensions["dnse"] = None
    resp = app.test_client().get("/api/stream?symbols=HOSE:FPT")
    assert resp.status_code == 503
    assert app.test_client().get("/api/realtime").get_json()["enabled"] is False


def test_stream_requires_vn_symbol(app):
    app.extensions["dnse"] = FakeStream()
    resp = app.test_client().get("/api/stream?symbols=NASDAQ:AAPL")
    assert resp.status_code == 400


def test_stream_sends_status_and_quotes(app):
    fake = FakeStream()
    app.extensions["dnse"] = fake
    resp = app.test_client().get(
        "/api/stream?symbols=HOSE:FPT,HNX:SHS,NASDAQ:AAPL", buffered=False
    )
    assert resp.status_code == 200
    assert resp.mimetype == "text/event-stream"
    chunks = iter(resp.response)
    first = [next(chunks) for _ in range(3)]
    text = b"".join(c if isinstance(c, bytes) else c.encode() for c in first).decode()
    assert text.startswith("retry: 3000")
    assert "event: status" in text and '"connected"' in text
    assert "event: quote" in text
    quote = json.loads(text.split("event: quote\ndata: ")[1].split("\n")[0])
    assert quote == {"symbol": "FPT", "price": 47800, "change": 200, "ticker": "HOSE:FPT"}
    # Mã sàn Mỹ bị bỏ, chỉ đăng ký mã VN.
    assert fake.subs[0].tickers == {"FPT": "HOSE:FPT", "SHS": "HNX:SHS"}
    resp.close()
    assert fake.subs[0] in fake.unsubscribed


def test_stream_bars(app):
    fake = FakeStream()
    app.extensions["dnse"] = fake
    c = app.test_client()
    assert c.get("/api/stream?symbols=HOSE:FPT&bars=W").status_code == 400
    many = ",".join(f"HOSE:M{i}" for i in range(6))
    assert c.get(f"/api/stream?symbols={many}&bars=5").status_code == 400

    resp = c.get("/api/stream?symbols=HOSE:FPT&bars=5", buffered=False)
    assert fake.subs[-1].bars == [("FPT", "5")]
    chunks = iter(resp.response)
    raw = [next(chunks) for _ in range(4)]  # retry, status, quote, bar
    text = "".join(c.decode() if isinstance(c, bytes) else c for c in raw)
    bar = json.loads(text.split("event: bar\ndata: ")[1].split("\n")[0])
    assert bar == {"symbol": "FPT", "resolution": "5", "time": 1797222000, "close": 47900, "ticker": "HOSE:FPT"}
    resp.close()

    resp = c.get("/api/stream?symbols=HOSE:FPT&bars=5S", buffered=False)  # nến giây
    assert resp.status_code == 200 and fake.subs[-1].bars == [("FPT", "5S")]
    resp.close()


def test_stream_bars_per_symbol(app):
    """Màn hình chia ô: mỗi mã một khung, cùng mã cũng có thể mở ở hai khung."""
    fake = FakeStream()
    app.extensions["dnse"] = fake
    c = app.test_client()
    url = "/api/stream?symbols=HOSE:FPT,HNX:SHS,NASDAQ:AAPL&bars="
    resp = c.get(url + "HOSE:FPT@D,HNX:SHS@60,HOSE:FPT@5,HOSE:FPT@D,NASDAQ:AAPL@D,HOSE:VIC@D", buffered=False)
    # Trùng, sàn không có realtime, hoặc không nằm trong symbols: bỏ qua.
    assert fake.subs[-1].bars == [("FPT", "D"), ("SHS", "60"), ("FPT", "5")]
    resp.close()
    for bad in ("HOSE:FPT@W", "HOSE:FPT@", "HOSE:FPT", "khong hop le@D", "1,5,15"):  # 2 mã x 3 khung = 6 cặp
        assert c.get(url + bad).status_code == 400, bad


def test_pages_expose_realtime_config(app):
    app.extensions["dnse"] = FakeStream()
    html = app.test_client().get("/").get_data(as_text=True)
    assert 'window.REALTIME = {"enabled": true' in html
    assert "js/realtime.js" in html
    app.extensions["dnse"] = None
    html = app.test_client().get("/").get_data(as_text=True)
    assert 'window.REALTIME = {"enabled": false' in html


# ---------- Nến 1 giờ trong quá khứ ----------
def test_hourly_candles_rename_indexes_cache_and_reject_bad_payloads():
    client, calls = DnseChartClient(), []
    payload = {"t": [1796191200, 1796194800], "o": [300.1, None], "h": [301, 1], "l": [299, 1], "c": [300, 1], "v": [5, 5]}

    def fetch(kind, params):
        calls.append((kind, params["symbol"]))
        return payload

    client._fetch = fetch
    first = client.hourly("HNXINDEX", is_index=True)
    assert [c["open"] for c in first] == [300.1]  # nến thiếu giá thì bỏ
    assert client.hourly("HNXINDEX", is_index=True) is first and calls == [("index", "HNX")]
    client.hourly("VIC")
    assert calls[-1] == ("stock", "VIC")
    client._fetch = lambda kind, params: ["lạ"]
    with pytest.raises(DnseError):
        client.hourly("FPT")


def test_daily_index_candles_start_at_midnight_utc_and_do_not_share_cache_with_hourly():
    client, calls = DnseChartClient(), []
    payload = {"t": [1798077600], "o": [1689.24], "h": [1689.24], "l": [1661.39], "c": [1661.39], "v": [259290272]}

    def fetch(kind, params):
        calls.append((kind, params["symbol"], params["resolution"]))
        return payload

    client._fetch = fetch
    day = client.daily("VN30")
    assert day == [{"time": 1798070400, "open": 1689.24, "high": 1689.24, "low": 1661.39, "close": 1661.39, "volume": 259290272}]
    assert client.daily("VN30") is day and calls == [("index", "VN30", "1D")]
    assert client.hourly("VN30", is_index=True)[0]["time"] == 1798077600  # nến giờ giữ nguyên giờ, không lấy nhầm bản nến ngày
    assert calls[-1] == ("index", "VN30", "1H")
    client.daily("HNXINDEX")
    assert calls[-1] == ("index", "HNX", "1D")
    with pytest.raises(ValueError):
        client.daily("VN30", start=2000, end=1000)
