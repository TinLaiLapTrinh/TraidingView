"""Làm mới ngầm (services/cache.Refresher) và cách RRG, trang chủ, đuôi nến bộ lọc dùng nó: hết hạn thì trả bản cũ ngay, nạp
lại ở luồng nền; chỉ lần nạp đầu tiên phải chờ."""
import threading
import time

from flask import Flask, current_app

from app import db
from app.models import Candle
from app.services import filters, home
from app.services.cache import Refresher

from .test_filters import app as filters_app  # noqa: F401  fixture: kho SQLite tạm có nến
from .test_home import app as home_app  # noqa: F401  fixture: trang chủ với nguồn giả
from .test_rrg import BENCH, N, TIMES, UNIVERSE, FakeFeed, _price, _service, store  # noqa: F401  fixture: kho SQLite tạm cho RRG


def _wait(cond, timeout=5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_refresher_runs_in_place_without_app_or_when_testing():
    me, seen = threading.current_thread(), []
    r = Refresher("thử")
    assert r.run("k", lambda: seen.append(threading.current_thread()))  # không có app context: chạy tại chỗ
    app = Flask(__name__)
    app.testing = True
    with app.app_context():
        assert r.run("k", lambda: seen.append(threading.current_thread()))
    assert seen == [me, me] and not r.busy("k")


def test_refresher_runs_one_background_job_per_key_and_lets_go_after_an_error():
    app, gate, seen = Flask(__name__), threading.Event(), []
    r = Refresher("thử")

    def slow():
        seen.append(current_app.name)  # luồng nền có app context của app đang phục vụ
        gate.wait(5)
        raise RuntimeError("nguồn lỗi")

    with app.app_context():
        assert r.run("k", slow) is True
        assert r.run("k", slow) is False  # đang làm mới: không chạy trùng
        assert r.run("khác", lambda: None) is True  # khóa khác vẫn chạy
    gate.set()
    assert _wait(lambda: not r.busy("k"))  # lỗi ở luồng nền chỉ ghi log, nhả khóa để lần sau thử lại
    assert seen == [app.name]


def test_rrg_serves_the_old_store_while_it_reads_again_in_the_background(store):  # noqa: F811
    svc = _service()
    svc._refresh.threaded = True
    first = svc.compute(tail=5)
    old = svc._base[1]
    svc._base = (0, old)  # hết hạn
    gate, read = threading.Event(), svc._read_base

    def slow(cutoff):
        gate.wait(5)
        return read(cutoff)

    svc._read_base = slow
    started = time.monotonic()
    again = svc.compute(tail=5)
    assert time.monotonic() - started < 2 and svc._base[1] is old  # không chờ đọc kho: dùng bản cũ
    assert again["session"] == first["session"] == TIMES[-2]
    gate.set()
    assert _wait(lambda: svc._base[1] is not old)  # đọc xong ở luồng nền thì thay bản mới
    assert svc._base[0] > time.monotonic()


def test_rrg_keeps_the_old_index_and_waits_before_retrying_when_the_source_fails(store):  # noqa: F811
    svc = _service()
    svc._refresh.threaded = False  # nạp lại tại chỗ để thấy ngay kết quả của lần lỗi
    svc.compute(tail=5)
    times = svc._bench[1]
    svc._bench = (0, *svc._bench[1:])
    svc._history.candles = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("VNDirect lỗi"))
    assert svc.compute(tail=5)["session"] == TIMES[-2]  # nguồn lỗi: vẫn vẽ bằng VNINDEX lần trước
    assert svc._bench[1] is times and svc._bench[0] > time.monotonic() + 30  # chờ RETRY_SECONDS rồi mới hỏi lại


def test_home_block_serves_the_old_copy_then_waits_when_it_is_too_old(home_app):  # noqa: F811
    svc = home_app.extensions["home"]
    svc._refresh.threaded = True
    assert svc._keep("thử", 60, lambda: {"n": 1}) == {"n": 1}
    svc._cache["thử"] = (time.monotonic() - 1, {"n": 1})  # vừa hết hạn
    gate = threading.Event()

    def slow():
        gate.wait(5)
        return {"n": 2}

    assert svc._keep("thử", 60, slow) == {"n": 1}  # không chờ nguồn
    gate.set()
    assert _wait(lambda: svc._cache["thử"][1] == {"n": 2})
    svc._cache["thử"] = (time.monotonic() - home.STALE_GRACE - 1, {"n": 2})  # lâu không ai mở trang: chờ số mới
    assert svc._keep("thử", 60, lambda: {"n": 3}) == {"n": 3}


def test_home_depth_reads_closes_from_the_shared_filter_tails(home_app):  # noqa: F811
    fd = home_app.extensions["filter_data"]
    calls = []
    real = fd.tails
    fd.tails = lambda: calls.append(1) or real()
    assert home_app.test_client().get("/api/home/depth").status_code == 200
    assert calls  # khối "Nặng đến đâu" không đọc kho riêng nữa


def test_filter_tails_reload_in_the_background_when_only_old(filters_app, monkeypatch):  # noqa: F811
    fd = filters_app.extensions["filter_data"]
    fd._refresh.threaded = True
    data1, t1 = fd.tails()
    fd._tails = (fd._tails[0], time.monotonic() - filters.TAIL_MAX_AGE - 1, *fd._tails[2:])  # quá 6 giờ, kho không đổi
    gate, read = threading.Event(), filters.store.candle_tails

    def slow(*args):
        gate.wait(5)
        return read(*args)

    monkeypatch.setattr(filters.store, "candle_tails", slow)
    assert fd.tails()[0] is data1  # trả bản đang có, không chờ
    gate.set()
    assert _wait(lambda: fd._tails[2] is not data1)


def test_filter_tails_wait_for_new_candles(filters_app):  # noqa: F811
    fd = filters_app.extensions["filter_data"]
    fd._refresh.threaded = True
    data1, t1 = fd.tails()
    nxt = t1 + 86400
    db.session.add(Candle(symbol="CCC", time=nxt, open=1, high=1, low=1, close=1, volume=1))
    db.session.commit()
    data2, t2 = fd.tails()  # kho có phiên mới: Tín hiệu quét ngay sau tự cập nhật nên phải chờ nạp bản mới
    assert data2 is not data1 and t2 == nxt


def test_rrg_still_uses_live_vps_prices_while_candles_reload_in_the_background(store):  # noqa: F811
    live = {sym: _price(sym, N - 2) * 1.05 for sym, *_ in UNIVERSE}
    svc = _service(FakeFeed(live, index_value=1700.0))
    svc._refresh.threaded = True
    svc.compute(tail=5)
    svc._base = (0, svc._base[1])  # kho nến, VNINDEX ngày, VNINDEX giờ, nến giờ từng mã cùng hết hạn
    svc._bench = (0, *svc._bench[1:])
    if svc._hbench:
        svc._hbench = (0, *svc._hbench[1:])
    svc._hourly = {k: (0, v[1]) for k, v in svc._hourly.items()}
    gate, read = threading.Event(), svc._read_base
    svc._read_base = lambda cutoff: gate.wait(5) and read(cutoff)
    res = svc.compute(tail=5)  # phần nến dùng bản cũ, nhưng giá phiên đang chạy vẫn là giá VPS mới nhất
    gate.set()
    assert res["live"] is True and res["session"] == TIMES[N - 1] and res["benchmark_value"] == 1700.0
    svc._feed._index = 1710.0  # giá realtime đổi: lần tính sau thấy ngay, không chờ bộ đệm nến
    assert svc.compute(tail=5)["benchmark_value"] == 1710.0


def test_home_live_blocks_always_wait_for_fresh_numbers(home_app):  # noqa: F811
    svc = home_app.extensions["home"]
    svc._refresh.threaded = True
    for ttl in (5, 20, 30):  # bản đồ, thống kê sàn và đồ thị trong ngày, giá từng mã (trong phiên)
        svc._cache["thử"] = (time.monotonic() - 1, {"n": 1})
        assert svc._keep("thử", ttl, lambda: {"n": 2}) == {"n": 2}
