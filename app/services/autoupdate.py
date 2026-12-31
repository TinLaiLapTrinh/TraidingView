"""Tự cập nhật dữ liệu mỗi ngày: danh sách mã, dữ liệu cơ bản + vốn hóa, nhóm ngành, nến ngày, ảnh chụp NAV khách.

Giống chạy tay lần lượt `flask refresh-universe`, `refresh-fundamentals`, `refresh-groups`, `refresh-candles`,
`refresh-sectors`, nhưng server tự chạy:

- Mỗi ngày lúc AUTO_UPDATE_AT giờ Việt Nam (mặc định 15:30: phiên đóng cửa 15:00, lúc này VNDirect đã có nến hôm nay).
- Server tắt lúc tới giờ thì lần mở server kế tiếp chạy bù MỘT lần. Mốc đã chạy ghi ở instance/auto_update.json, nên
  khởi động lại server nhiều lần không chạy lại.
- Một bước lỗi (vd. TradingView không trả lời) không chặn bước sau. Bước lỗi được thử lại sau RETRY_AFTER, tối đa
  MAX_TRIES lần mỗi mốc, để không gọi nguồn dồn dập.
- Hai server cùng mở không chạy chồng nhau nhờ file khóa instance/auto_update.lock.
- Nạp bù (người dùng yêu cầu 31/12/2026: RRG trên máy chủ thiếu phiên mà không ai chạy refresh-candles): cứ FILL_EVERY xem kho
  nến có thiếu phiên không, thiếu thì nạp đúng các mã thiếu (fill_candles). Chạy được cả khi AUTO_UPDATE_AT=off, vì chỉ nến
  ngày là nhẹ so với cả bộ cập nhật; bật tắt bằng AUTO_FILL_CANDLES.

Chỉ run.py bật luồng này (create_app không bật), nên CLI và test không gọi mạng. Mỗi lần chạy mất khoảng 15-20 phút,
phần lớn là nến (~1.5k mã, mỗi mã một request, có nghỉ giữa các request).
"""

import contextlib
import json
import os
import threading
import time
from datetime import datetime, timedelta, timezone

from flask import current_app

from . import collector, groups, store

VN_TZ = timezone(timedelta(hours=7))
START_DELAY = 30  # giây sau khi mở server mới xét chạy bù: để server lên trước, cổng bận thì tiến trình đã thoát
CHECK_EVERY = 60  # giây giữa hai lần xem đã tới mốc chưa
RETRY_AFTER = 30 * 60  # giây chờ trước khi thử lại bước lỗi
MAX_TRIES = 3  # số lần thử mỗi bước trong một mốc
BEAT_EVERY = 60  # giây: đang chạy thì chạm file khóa định kỳ
STALE_LOCK = 5 * 60  # giây: file khóa lâu hơn chừng này không được chạm là của server đã tắt giữa chừng

FILL_EVERY = 10 * 60  # giây giữa hai lần xem kho nến có thiếu phiên không (một request VNINDEX, một truy vấn kho)
FILL_READY = (15, 45)  # giờ VN từ lúc này mới coi phiên hôm nay là "phải có": sau giờ chạy hằng ngày, để không giành việc của nó
FILL_CHUNK = 50  # mã mỗi lô: hết lô đầu mà chưa mã nào có phiên cần thì dừng, không hỏi tiếp cả nghìn mã
# Nguồn trả nến mọi phiên cho gần như mọi mã, kể cả mã không khớp lệnh (đo 31/12/2026, 12 phiên: 99,9–100% số mã), nên thiếu quá
# mức này là nạp thiếu hoặc nạp dở. Dưới mức này là vài mã nguồn không trả, nạp mãi cũng không có.
FILL_SHARE = 0.02
FILL_ALIVE = 30 * 86400  # giây: mã có nến cuối cũ hơn chừng này so với cả kho là mã ngừng giao dịch, không tính là thiếu


def _vn_now():
    """Giờ Việt Nam (tách hàm để test thay được)."""
    return datetime.now(VN_TZ)


def _log(msg):
    print(f" * Tự cập nhật: {msg}", flush=True)


def parse_at(text):
    """'15:30' -> (15, 30); trống, 'off', '0' -> None (tắt). Sai dạng thì ValueError."""
    text = (text or "").strip().lower()
    if text in ("", "off", "0", "no", "false"):
        return None
    try:
        hour, minute = (int(x) for x in text.split(":"))
    except ValueError:
        raise ValueError(f"AUTO_UPDATE_AT phải có dạng HH:MM (vd. 15:30), đang là '{text}'") from None
    if not (0 <= hour < 24 and 0 <= minute < 60):
        raise ValueError(f"AUTO_UPDATE_AT ngoài khoảng 00:00-23:59: '{text}'")
    return hour, minute


def due_slot(now, at):
    """Ngày (ISO) của mốc chạy gần nhất đã qua: hôm nay nếu đã tới giờ chạy, không thì hôm qua."""
    day = now.date() if (now.hour, now.minute) >= at else now.date() - timedelta(days=1)
    return day.isoformat()


def _universe():
    market = current_app.config.get("DEFAULT_MARKET", "vietnam")
    if market != "vietnam":
        return f"{collector.refresh_universe(current_app.extensions['tradingview'], market=market)} mã"
    return f"{collector.refresh_universe_vn(current_app.extensions['history'])} mã"


def _fundamentals():
    history = current_app.extensions["history"]
    market = current_app.config.get("DEFAULT_MARKET", "vietnam")
    n = collector.refresh_fundamentals(current_app.extensions["tradingview"], market=market)
    missing = store.tickers_without_fundamentals()
    vnd = collector.refresh_fundamentals_vnd(history, missing) if missing else {"ok": 0}
    empty = store.tickers_without_market_cap()
    caps = collector.fill_market_caps(history, empty) if empty else {"ok": 0}
    return f"TradingView {n} mã, VNDirect lấp {vnd['ok']} mã, vốn hóa {caps['ok']} mã"


def _groups():
    """Sau bước cơ bản: ngành TradingView là nguồn dự phòng khi gán nhóm (mã mới niêm yết)."""
    if current_app.config.get("DEFAULT_MARKET", "vietnam") != "vietnam":
        return "bỏ qua (chỉ thị trường Việt Nam)"
    return f"{len(groups.refresh_groups(current_app.extensions['history']))} nhóm"


def _candles():
    res = collector.backfill_candles(current_app.extensions["history"], store.active_symbols())
    if res["fail"] and not res["ok"]:
        raise RuntimeError(f"không nạp được mã nào ({res['fail']} lỗi)")
    current_app.extensions["rrg"].expire_base()
    return f"{res['ok']} mã, lỗi {res['fail']}, nạp lại vì giá điều chỉnh đổi {res['reloaded']}"


def _nav():
    """Sau bước nến ngày: chụp NAV mọi khách của trang Quản lý danh mục theo giá đóng cửa vừa nạp (người dùng chốt 28/12/2026:
    chụp NAV mỗi ngày). Không gọi mạng."""
    from . import clients

    res = clients.snapshot_all()
    return f"{res['clients']} khách, phiên {res['day']}"


def _sectors():
    """Sau bước nến: tính sẵn chỉ số nhóm ngành để mở biểu đồ NGANH:... không phải tính lại."""
    done = current_app.extensions["sector_index"].refresh()
    return f"{len(done)} nhóm"


def _foreign():
    """Sau bước nến (phiên mới đã có trong kho): khối ngoại của các phiên còn thiếu trong 10 phiên gần nhất."""
    res = collector.refresh_foreign(current_app.extensions["history"], sessions=FOREIGN_SESSIONS)
    if res["fail"] and not res["ok"] and not res["skip"]:
        raise RuntimeError(f"không nạp được phiên nào ({res['fail']} lỗi)")
    return f"nạp {res['ok']} phiên, có sẵn {res['skip']}, lỗi {res['fail']}"


FOREIGN_SESSIONS = 10  # mỗi ngày chỉ thiếu phiên mới; 10 phiên để bù khi server tắt vài hôm

STEPS = (
    ("danh sách mã", _universe),
    ("cơ bản + vốn hóa", _fundamentals),
    ("nhóm ngành", _groups),
    ("nến ngày", _candles),
    ("chụp NAV khách", _nav),
    ("chỉ số ngành", _sectors),
    ("khối ngoại", _foreign),
)
# Việc đi sau nến ngày: nạp bù xong cũng phải làm, không thì chỉ số ngành và khối ngoại lệch phiên với kho nến.
FILL_NEXT = (("chụp NAV khách", _nav), ("chỉ số ngành", _sectors), ("khối ngoại", _foreign))


def expected_session():
    """Phiên mới nhất mà kho nến phải có (unix giây, 00:00 UTC): nến ngày cuối của VNINDEX, nên cuối tuần và ngày lễ tự đúng.
    Phiên hôm nay chỉ tính từ FILL_READY. None nếu nguồn không trả nến nào."""
    now = _vn_now()
    today = int(datetime(now.year, now.month, now.day, tzinfo=timezone.utc).timestamp())
    last = today if (now.hour, now.minute) >= FILL_READY else today - 86400
    candles = current_app.extensions["history"].candles("VNINDEX", "D", start=today - 30 * 86400, is_index=True)["candles"]
    return max((c["time"] for c in candles if c["time"] <= last), default=None)


def missing_candles(session):
    """Mã đang niêm yết chưa có nến phiên `session`; rỗng nếu kho coi như đủ (FILL_SHARE).

    Đếm theo mã, không nhìn phiên mới nhất của cả kho: nạp bị ngắt giữa chừng thì vài trăm mã đầu đã có phiên mới, cả kho trông
    như đủ. Kho chưa có nến nào thì để người dùng tự chạy `refresh-candles` (nạp cả lịch sử, rất lâu)."""
    latest, symbols = store.latest_times(), store.active_symbols()
    if not latest:
        return []
    alive = [s for s in symbols if latest.get(s, 0) >= max(latest.values()) - FILL_ALIVE]
    late = [s for s in alive if latest[s] < session]
    return late if len(late) > FILL_SHARE * len(alive) else []


def fill_candles(session, symbols):
    """Nạp nến ngày cho các mã thiếu, từng lô. Trả câu tóm tắt; nguồn chưa có phiên này thì RuntimeError để lần sau thử lại."""
    ok = fail = 0
    for i in range(0, len(symbols), FILL_CHUNK):
        chunk = symbols[i:i + FILL_CHUNK]
        res = collector.backfill_candles(current_app.extensions["history"], chunk)
        ok, fail = ok + res["ok"], fail + res["fail"]
        latest = store.latest_times()
        if not any(latest.get(s, 0) >= session for s in chunk):
            raise RuntimeError(f"nguồn chưa trả nến phiên này (đã hỏi {ok + fail}/{len(symbols)} mã, lỗi {fail})")
    return f"{ok} mã, lỗi {fail}"


class AutoUpdater:
    """at=None: không chạy bộ cập nhật hằng ngày; fill: có nạp bù nến thiếu không."""

    def __init__(self, app, at, steps=STEPS, folder=None, fill=False):
        self.app, self.at, self.steps, self.fill = app, at, steps, fill
        folder = folder or app.instance_path
        self.state_path = os.path.join(folder, "auto_update.json")
        self.lock_path = os.path.join(folder, "auto_update.lock")
        self._retry_at = 0.0
        self._fill_at = 0.0  # time.monotonic() của lần xem kho nến kế tiếp
        self._fill_tries = (None, 0)  # ((phiên, ngày thử), số lần đã thử): sang ngày khác thì được thử lại

    def _state(self, slot):
        """{slot, done: [bước xong], tries: {bước: số lần thử}} của mốc `slot`; mốc mới thì rỗng."""
        try:
            with open(self.state_path, encoding="utf-8") as f:
                state = json.load(f)
        except (OSError, ValueError):
            state = {}
        if state.get("slot") != slot:
            state = {"slot": slot, "done": [], "tries": {}}
        return state

    def _save(self, state):
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.state_path)

    def _left(self, state):
        return [
            (name, step) for name, step in self.steps
            if name not in state["done"] and state["tries"].get(name, 0) < MAX_TRIES
        ]

    def run_if_due(self):
        """Chạy các bước còn thiếu của mốc gần nhất. Trả {bước: kết quả hoặc 'lỗi: ...'}, hoặc None nếu không chạy."""
        if self.at is None or time.monotonic() < self._retry_at or not self._left(self._state(due_slot(_vn_now(), self.at))):
            return None
        with self._hold() as mine:
            if not mine:
                return None
            slot = due_slot(_vn_now(), self.at)
            state = self._state(slot)  # đọc lại khi đã giữ khóa: server khác có thể vừa chạy xong
            started, out = time.monotonic(), {}
            for name, step in self._left(state):
                state["tries"][name] = state["tries"].get(name, 0) + 1
                self._save(state)
                _log(f"{name}... (mốc {slot} {self.at[0]:02d}:{self.at[1]:02d})")
                try:
                    with self.app.app_context():
                        out[name] = step()
                    state["done"].append(name)
                except Exception as ex:  # noqa: BLE001 — bước lỗi không chặn bước sau
                    out[name] = f"lỗi: {type(ex).__name__}: {str(ex)[:120]}"
                self._save(state)
                _log(f"{name}: {out[name]}")
            if self._left(state):
                self._retry_at = time.monotonic() + RETRY_AFTER
                _log(f"còn bước lỗi, thử lại sau {RETRY_AFTER // 60} phút")
            if out:
                _log(f"xong sau {(time.monotonic() - started) / 60:.0f} phút")
            return out

    def fill_if_missing(self):
        """Kho nến thiếu phiên thì nạp bù rồi làm các việc đi sau nến. Trả câu tóm tắt, hoặc None nếu không có gì để nạp."""
        if not self.fill or time.monotonic() < self._fill_at:
            return None
        self._fill_at = time.monotonic() + FILL_EVERY
        with self.app.app_context():
            session = expected_session()
            if session is None or not missing_candles(session):
                return None
        key = (session, _vn_now().date())
        tries = self._fill_tries[1] if self._fill_tries[0] == key else 0
        if tries >= MAX_TRIES:
            return None
        with self._hold() as mine:
            if not mine:
                return None
            self._fill_tries = (key, tries + 1)
            day = datetime.fromtimestamp(session, timezone.utc).strftime("%d/%m/%Y")
            with self.app.app_context():
                symbols = missing_candles(session)  # xem lại khi đã giữ khóa: server khác có thể vừa nạp xong
                if not symbols:
                    return None
                _log(f"kho thiếu nến phiên {day} của {len(symbols)} mã, đang nạp bù...")
                try:
                    out = fill_candles(session, symbols)
                except Exception as ex:  # noqa: BLE001 — nguồn lỗi: giữ nguyên kho, lát nữa thử lại
                    self._fill_at = time.monotonic() + RETRY_AFTER
                    out = f"lỗi: {type(ex).__name__}: {str(ex)[:120]}"
                    _log(f"nạp bù phiên {day}: {out}")
                    return out
                current_app.extensions["rrg"].expire_base()
            _log(f"nạp bù phiên {day}: {out}")
            for name, step in FILL_NEXT:
                try:
                    with self.app.app_context():
                        _log(f"{name}: {step()}")
                except Exception as ex:  # noqa: BLE001 — bước lỗi không chặn bước sau
                    _log(f"{name}: lỗi: {type(ex).__name__}: {str(ex)[:120]}")
            return out

    @contextlib.contextmanager
    def _hold(self):
        """Giữ file khóa trong lúc làm việc, chạm định kỳ. Trả False nếu server khác đang giữ."""
        if not self._lock():
            yield False
            return
        stop = threading.Event()
        threading.Thread(target=self._beat, args=(stop,), name="auto-update-lock", daemon=True).start()
        try:
            yield True
        finally:
            stop.set()
            self._unlock()

    def _lock(self):
        """Tạo file khóa (độc quyền). Khóa của server khác còn được chạm gần đây thì bỏ qua lượt này."""
        os.makedirs(os.path.dirname(self.lock_path), exist_ok=True)
        try:
            if time.time() - os.path.getmtime(self.lock_path) > STALE_LOCK:
                os.remove(self.lock_path)
        except OSError:
            pass
        try:
            fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w") as f:
            f.write(str(os.getpid()))
        return True

    def _beat(self, stop):
        while not stop.wait(BEAT_EVERY):
            try:
                os.utime(self.lock_path)
            except OSError:
                pass

    def _unlock(self):
        try:
            os.remove(self.lock_path)
        except OSError:
            pass

    def loop(self):
        time.sleep(START_DELAY)
        while True:
            try:
                self.run_if_due()
            except Exception as ex:  # noqa: BLE001 — luồng nền không được chết
                _log(f"lỗi: {type(ex).__name__}: {ex}")
                self._retry_at = time.monotonic() + RETRY_AFTER
            try:
                self.fill_if_missing()
            except Exception as ex:  # noqa: BLE001 — tách riêng: lỗi ở đây không được hoãn bộ cập nhật hằng ngày
                _log(f"chưa kiểm tra được kho nến: {type(ex).__name__}: {str(ex)[:120]}")
            time.sleep(CHECK_EVERY)


def fill_enabled(text, at):
    """AUTO_FILL_CANDLES: "1" bật, "0" tắt; để trống thì theo AUTO_UPDATE_AT, nhờ vậy server thử nghiệm đã đặt
    AUTO_UPDATE_AT=off vẫn không tự ghi vào database."""
    text = (text or "").strip().lower()
    return at is not None if not text else text not in ("off", "0", "no", "false")


def start(app):
    """Bật luồng tự cập nhật theo AUTO_UPDATE_AT, AUTO_FILL_CANDLES (run.py gọi). Trả AutoUpdater, hoặc None nếu tắt cả hai."""
    at = parse_at(app.config.get("AUTO_UPDATE_AT"))
    fill = fill_enabled(app.config.get("AUTO_FILL_CANDLES"), at)
    if at is None:
        print(" * Tự cập nhật dữ liệu: tắt (AUTO_UPDATE_AT)")
    else:
        print(f" * Tự cập nhật dữ liệu: {at[0]:02d}:{at[1]:02d} mỗi ngày (giờ VN), lỡ giờ thì chạy bù khi mở server")
    print(f" * Nạp bù nến khi kho thiếu phiên: {'bật' if fill else 'tắt (AUTO_FILL_CANDLES)'}")
    if at is None and not fill:
        return None
    updater = AutoUpdater(app, at, fill=fill)
    app.extensions["rrg"].auto_fill = fill
    threading.Thread(target=updater.loop, name="auto-update", daemon=True).start()
    return updater
