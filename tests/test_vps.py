"""Test nguồn giá VPS: phân tích gói, giãn cách kết nối lại, và một server Socket.IO giả (không gọi mạng thật)."""

import asyncio
import json
import threading
import time
from http import HTTPStatus

import pytest

from app.services import vps
from app.services.vps import VpsBlocked, VpsError, VpsFeed, _payload, index_fields, stock_fields


# ---------- Phân tích gói ----------
def test_stock_fields_units_and_partial_packets():
    f = stock_fields({"sym": "fpt", "lastPrice": 47.9, "r": "47.5", "c": 50.8, "f": 44.2, "highPrice": "48", "lowPrice": 0})
    assert f == {"symbol": "FPT", "price": 47900, "ref": 47500, "ceiling": 50800, "floor": 44200, "high": 48000, "low": None}
    # Gói realtime chỉ có trường vừa đổi: còn lại None để giữ giá trị cũ.
    assert stock_fields({"sym": "HPG", "lastPrice": "27.35"}) == {
        "symbol": "HPG", "price": 27350, "ref": None, "ceiling": None, "floor": None, "high": None, "low": None,
    }
    assert stock_fields({"lastPrice": 10}) is None
    assert stock_fields({"sym": "X", "lastPrice": ""})["price"] is None


def test_index_fields():
    assert index_fields({"mc": "10", "cIndex": 1674.99, "oIndex": "1660.1"}) == {
        "name": "VNINDEX", "value": 1674.99, "prior": 1660.1,
    }
    assert index_fields({"hashValue": "02", "cIndex": 229.04})["name"] == "HNXINDEX"
    assert index_fields({"mc": "99", "cIndex": 1}) is None


def test_payload_shapes():
    d = {"sym": "FPT", "lastPrice": 47.9}
    assert _payload([{"data": d}]) == d
    assert _payload([json.dumps({"data": d})]) == d
    assert _payload([{"data": json.dumps(d)}]) == d
    assert _payload([d]) == d
    assert _payload([]) is None
    assert _payload(["không phải json"]) is None
    assert _payload([[1, 2]]) is None


def test_merge_keeps_old_fields_and_prices_fall_back_to_ref():
    feed = VpsFeed()
    feed._merge_stock({"sym": "FPT", "lastPrice": 47.9, "r": 47.5}, realtime=False)
    feed._merge_stock({"sym": "VCB", "lastPrice": 0, "r": 60.1}, realtime=False)  # chưa khớp lệnh
    assert feed.status()["last_event"] is None  # ảnh chụp REST không tính là sự kiện realtime
    feed._merge_stock({"sym": "FPT", "lastPrice": 48.1}, realtime=True)
    assert feed._stocks["FPT"]["ref"] == 47500  # gói thiếu r: giữ giá trị cũ
    assert feed.prices() == {"FPT": 48100, "VCB": 60100}
    assert feed.status()["last_event"] is not None
    v = feed.version()
    feed._merge_index({"mc": "10", "cIndex": 1674.99, "oIndex": 1660.1}, realtime=True)
    assert feed.version() == v + 1  # mỗi gói mới làm đổi version (luồng SSE RRG dựa vào đây)
    assert feed.index("VNINDEX")["value"] == 1674.99
    assert feed.index("VN30") is None


class FakeResp:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body

    def json(self):
        return self._body


def test_snapshot_chunks_and_blocked():
    feed = VpsFeed(rest_chunk=2, chunk_delay=0)
    paths = []

    def fake_get(url, timeout):
        path = url.split("bgapidatafeed.vps.com.vn")[1]
        paths.append(path)
        if path.startswith("/getlistindexdetail/"):
            return FakeResp(200, [{"mc": "10", "cIndex": 1600.5, "oIndex": 1590}])
        syms = path.split("/")[-1].split(",")
        return FakeResp(200, [{"sym": s, "lastPrice": 10, "r": 9.9} for s in syms])

    feed._http.get = fake_get
    feed.snapshot(["A", "B", "C"])
    assert paths == ["/getliststockdata/A,B", "/getliststockdata/C", "/getlistindexdetail/10,11,02,03"]
    assert feed.prices() == {"A": 10000, "B": 10000, "C": 10000}
    assert feed.index("VNINDEX")["value"] == 1600.5

    feed._http.get = lambda url, timeout: FakeResp(429, None)
    with pytest.raises(VpsBlocked):
        feed.snapshot(["A"])


def _at(monkeypatch, hour, minute, day=22):
    monkeypatch.setattr(vps, "_vn_now", lambda: vps.datetime(2026, 12, day, hour, minute, tzinfo=vps.VN_TZ))


def test_session_refs_only_from_snapshots_taken_during_the_trading_day(monkeypatch):
    feed = VpsFeed(chunk_delay=0)
    rows = {"FPT": {"sym": "FPT", "lastPrice": 0, "r": 47.5, "c": 50.8, "f": 44.2}}

    def fake_get(url, timeout):
        if "getlistindexdetail" in url:
            return FakeResp(200, [])
        return FakeResp(200, [rows[s] for s in url.split("/")[-1].split(",")])

    feed._http.get = fake_get
    _at(monkeypatch, 8, 30)  # sáng sớm: bảng giá có thể còn tham chiếu phiên trước
    assert vps.ref_day() is None
    feed.snapshot(["FPT"])
    assert feed.session_quotes("2026-12-22") == {} and feed.status()["refs_day"] is None
    assert feed.prices() == {"FPT": 47500}  # giá dùng chung vẫn có

    _at(monkeypatch, 8, 45)
    assert feed._refs_due() is False  # vừa chụp chưa đủ SNAPSHOT_EVERY
    feed._last_snapshot -= vps.SNAPSHOT_EVERY
    assert feed._refs_due() is True
    feed.snapshot(["FPT"])
    assert feed.status()["refs_day"] == "2026-12-22" and feed._refs_due() is False
    want = {"price": 47500, "ref": 47500, "ceiling": 50800, "floor": 44200}  # chưa khớp: giá = tham chiếu
    assert feed.session_quotes("2026-12-22") == {"FPT": want}
    feed._merge_stock({"sym": "FPT", "lastPrice": 48.1}, realtime=True)
    assert feed.session_quotes("2026-12-22")["FPT"] == dict(want, price=48100)
    assert feed.session_quotes("2026-12-19") == {}

    # Tối: tham chiếu của phiên sau không đè tham chiếu của phiên vừa rồi.
    _at(monkeypatch, 21, 0)
    rows["FPT"] = {"sym": "FPT", "lastPrice": 48.1, "r": 48.1, "c": 51.4, "f": 44.8}
    feed._last_snapshot -= vps.SNAPSHOT_EVERY
    assert feed._refs_due() is False
    feed.snapshot(["FPT"])
    assert feed.session_quotes("2026-12-22")["FPT"] == dict(want, price=48100)
    _at(monkeypatch, 9, 0, day=23)
    feed._last_snapshot -= vps.SNAPSHOT_EVERY
    assert feed._refs_due() is True  # sáng phiên mới: chụp lại


# ---------- Vòng lặp kết nối lại ----------
def _run_loop(feed, outcomes):
    """Chạy _thread_main đồng bộ: mỗi lần kết nối lấy một kết quả trong `outcomes`; ghi lại các lần chờ."""
    waits = []
    outcomes = list(outcomes)

    async def fake_session(symbols):
        exc = outcomes.pop(0)
        if exc:
            raise exc

    def fake_sleep(seconds):
        waits.append(seconds)
        if not outcomes:
            feed.close()

    feed._session = fake_session
    feed._sleep = fake_sleep
    feed.snapshot = lambda symbols: None
    feed._last_access = time.monotonic()
    feed._sleep_event = threading.Event()
    feed._thread_main()
    return waits


def test_reconnect_backoff_grows_and_blocked_waits_long():
    feed = VpsFeed(stable_after=60)
    waits = _run_loop(feed, [OSError("rớt")] * 6)
    assert waits == [3, 6, 15, 30, 60, 60]

    feed = VpsFeed(stable_after=60)
    waits = _run_loop(feed, [VpsBlocked("HTTP 429"), OSError("rớt")])
    assert waits == [vps.BLOCKED_WAIT, 60]  # sau khi bị chặn vẫn giữ bậc chờ cao nhất
    assert feed.status()["state"] == "idle"


def test_backoff_resets_after_a_stable_connection():
    feed = VpsFeed(stable_after=0)  # coi như mọi kết nối đã sống đủ lâu
    assert _run_loop(feed, [OSError("rớt")] * 3) == [3, 3, 3]


def test_server_closing_normally_still_backs_off():
    feed = VpsFeed(stable_after=60)
    assert _run_loop(feed, [None, None]) == [3, 6]  # server tự đóng: không kết nối lại ngay


def test_ensure_running_starts_a_single_thread(monkeypatch):
    feed = VpsFeed()
    release = threading.Event()
    started = []

    def fake_main():
        started.append(1)
        release.wait(5)

    monkeypatch.setattr(feed, "_thread_main", fake_main)
    assert feed.ensure_running(["fpt", "HPG", "FPT", ""]) is True
    assert feed.status()["state"] == "connecting"
    assert feed.ensure_running(["FPT"]) is False  # đang chạy: chỉ đổi danh sách
    assert feed._symbols == ["FPT"]
    release.set()
    feed._thread.join(2)
    assert started == [1]


def test_idle_feed_stops():
    feed = VpsFeed(idle_timeout=0)
    feed._last_access = time.monotonic() - 1
    feed._sleep_event = threading.Event()
    feed._thread_main()  # không ai dùng: thoát ngay, không kết nối
    assert feed.status()["state"] == "idle"


# ---------- Server Socket.IO giả ----------
class FakeVpsServer:
    """Engine.IO v4 tối giản: mở đầu, CONNECT, nhận regs, ping/pong, phát sự kiện stock/index."""

    def __init__(self, reject=None):
        self.reject = reject
        self.regs = []
        self.pongs = 0
        self.connections = 0
        self.port = None
        self._loop = None
        self._stop = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def __enter__(self):
        self._thread.start()
        assert self._ready.wait(5)
        return self

    def __exit__(self, *exc):
        self._loop.call_soon_threadsafe(self._stop.set_result, None)
        self._thread.join(5)

    def _run(self):
        asyncio.run(self._main())

    async def _main(self):
        from websockets.asyncio.server import serve

        self._loop = asyncio.get_running_loop()
        self._stop = self._loop.create_future()

        def process_request(connection, request):
            self.connections += 1
            assert request.headers.get("Origin") == "https://banggia.vps.com.vn"
            if self.reject:
                return connection.respond(self.reject, "slow down\n")
            return None

        async with serve(self._handler, "127.0.0.1", 0, process_request=process_request) as server:
            self.port = server.sockets[0].getsockname()[1]
            self._ready.set()
            await self._stop

    async def _handler(self, ws):
        await ws.send('0{"sid":"abc","upgrades":[],"pingInterval":25000,"pingTimeout":20000,"maxPayload":1000000}')
        assert await ws.recv() == "40"
        await ws.send('40{"sid":"xyz"}')
        async for msg in ws:
            if msg == "3":
                self.pongs += 1
                continue
            if msg.startswith("42"):
                name, payload = json.loads(msg[2:])
                assert name == "regs" and isinstance(payload, str)  # payload là chuỗi JSON
                self.regs.append(json.loads(payload))
                await ws.send('42["connection_status",{"rc":1,"rs":"Success"}]')
                if len(self.regs) == 3:
                    await ws.send("2")
                    await ws.send('42["stock",{"data":{"sym":"FPT","lastPrice":48.2,"r":47.5}}]')
                    await ws.send('42["index",{"data":{"mc":"10","cIndex":1675.5,"oIndex":1660.1}}]')
                    await ws.send('42["board",{"data":{"sym":"FPT"}}]')  # sự kiện khác: bỏ qua


def _wait(cond, timeout=5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_feed_against_fake_server_joins_in_chunks():
    with FakeVpsServer() as server:
        feed = VpsFeed(ws_url=f"ws://127.0.0.1:{server.port}/socket.io/?EIO=4&transport=websocket", chunk_size=3, chunk_delay=0.01)
        feed.snapshot = lambda symbols: None
        try:
            feed.ensure_running(["A", "B", "C", "D", "E", "F", "FPT"])
            assert _wait(lambda: feed.prices().get("FPT") == 48200)
            assert _wait(lambda: server.pongs == 1)
            assert feed.index("VNINDEX")["value"] == 1675.5
            st = feed.status()
            assert st["state"] == "connected" and st["symbols"] == 7 and st["last_event"]
            assert server.connections == 1
            assert server.regs == [
                {"action": "join", "list": "A,B,C"},
                {"action": "join", "list": "D,E,F"},
                {"action": "join", "list": "FPT"},
            ]
        finally:
            feed.close()
            feed._thread.join(10)
    assert not feed._thread.is_alive()


def test_connected_feed_takes_session_refs_without_reconnecting():
    with FakeVpsServer() as server:
        feed = VpsFeed(ws_url=f"ws://127.0.0.1:{server.port}/socket.io/?EIO=4&transport=websocket", chunk_size=1, chunk_delay=0.01)
        taken = []
        feed.snapshot = lambda symbols: taken.append(list(symbols))
        due = iter([False, True])  # lúc mới kết nối chưa tới giờ lấy tham chiếu, sau đó tới giờ
        feed._refs_due = lambda: next(due, False)
        try:
            feed.ensure_running(["A", "B", "FPT"])
            assert _wait(lambda: len(taken) == 2)  # ảnh chụp lúc kết nối + ảnh chụp tham chiếu trong khi vẫn nối
            assert _wait(lambda: server.pongs == 1)  # vẫn trả lời ping
            assert server.connections == 1 and taken[1] == ["A", "B", "FPT"]
        finally:
            feed.close()
            feed._thread.join(10)
    assert not feed._thread.is_alive()


def test_feed_reports_blocked_handshake():
    with FakeVpsServer(reject=HTTPStatus.TOO_MANY_REQUESTS) as server:
        feed = VpsFeed(ws_url=f"ws://127.0.0.1:{server.port}/socket.io/?EIO=4&transport=websocket")
        feed.snapshot = lambda symbols: None
        try:
            feed.ensure_running(["FPT"])
            assert _wait(lambda: feed.status()["state"] == "blocked")
            assert "429" in feed.status()["error"]
            time.sleep(0.3)
            assert server.connections == 1  # đang chờ 10 phút, không gõ cửa lại
        finally:
            feed.close()
            feed._thread.join(10)
    assert not feed._thread.is_alive()


def test_handle_parses_real_stock_packet_and_ignores_odd_lot():
    """Gói chụp từ VPS thật lúc 13:00 ngày 14/12/2026 (rút gọn)."""
    feed = VpsFeed()
    sent = []

    class WS:
        async def send(self, m):
            sent.append(m)

    stock = (
        '42["stock",{"data":{"id":3220,"boardId":"G1","marketId":"STO","hashValue":"VNM","sym":"VNM",'
        '"lastPrice":54.8,"lastVol":90,"change":"0.30","changePc":"0.55","totalVol":55350,"time":"13:00:30",'
        '"hp":55.3,"lp":54.7,"openPrice":55,"side":"S"}}]'
    )
    odd_lot = (
        '42["soddlot",{"data":{"id":9100,"marketId":"G4","hashValue":"VNM","c":58.6,"f":51,"r":54.5,'
        '"sym":"VNM","mc":"10","lastPrice":53.1,"lastVolume":9}}]'
    )
    stockps = '42["stockps",{"data":{"cmd":"ALGO.VN30","index":1772.28,"change":16.32}}]'

    async def run():
        feed._merge_stock({"sym": "VNM", "lastPrice": 54.5, "r": 54.5}, realtime=False)  # ảnh chụp REST
        for pkt in (stock, odd_lot, stockps, "2"):
            await feed._handle(WS(), pkt)

    asyncio.run(run())
    st = feed._stocks["VNM"]
    assert (st["price"], st["ref"], st["high"], st["low"]) == (54800, 54500, 55300, 54700)  # lô lẻ không đè
    assert sent == ["3"]
    assert "STOCKPS" not in feed._stocks and feed.index("VN30") is None


def test_unknown_namespace_packet_raises():
    feed = VpsFeed()

    class WS:
        async def send(self, m):
            pass

    with pytest.raises(VpsError):
        asyncio.run(feed._handle(WS(), "41"))


def test_session_refs_uses_the_snapshot_then_asks_rest_for_the_rest(monkeypatch):
    now = [vps.datetime(2026, 12, 14, 10, 0, tzinfo=vps.VN_TZ)]
    monkeypatch.setattr(vps, "_vn_now", lambda: now[0])
    feed, paths = VpsFeed(), []

    def get(path):
        paths.append(path)
        return [{"sym": "HPG", "r": 25.0, "c": 26.75, "f": 23.25}, {"sym": "VIC"}]

    monkeypatch.setattr(feed, "_get", get)
    feed._merge_stock({"sym": "FPT", "r": 47.6, "c": 50.9, "f": 44.3}, realtime=False, day="2026-12-14")
    refs = feed.session_refs(["FPT", "HPG", "VIC"])
    assert refs == {
        "FPT": {"day": "2026-12-14", "ref": 47600, "ceiling": 50900, "floor": 44300},
        "HPG": {"day": "2026-12-14", "ref": 25000, "ceiling": 26750, "floor": 23250},
    }
    assert paths == ["/getliststockdata/HPG,VIC"]
    assert "HPG" not in feed.prices() and feed._thread is None  # không lẫn vào giá của RRG, không mở kết nối

    def blocked(path):
        raise VpsBlocked("429")

    monkeypatch.setattr(feed, "_get", blocked)
    assert set(feed.session_refs(["FPT", "HPG"])) == {"FPT"}  # bị chặn vẫn trả phần đang có
    with pytest.raises(VpsBlocked):
        feed.session_refs(["HPG"])
    now[0] = now[0].replace(hour=21)  # tối: VPS có thể đã sang tham chiếu phiên sau
    assert feed.session_refs(["FPT"]) == {}
