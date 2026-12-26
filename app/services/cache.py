import logging
import threading
import time

from flask import current_app, has_app_context

log = logging.getLogger(__name__)


class TTLCache:
    """Cache trong bộ nhớ, an toàn đa luồng; mỗi mục hết hạn sau `ttl` giây (ttl <= 0 = tắt)."""

    def __init__(self, ttl, max_entries=500):
        self.ttl = ttl
        self.max_entries = max_entries
        self._data = {}
        self._lock = threading.Lock()

    def get(self, key):
        if self.ttl <= 0:
            return None
        with self._lock:
            hit = self._data.get(key)
            if hit and hit[0] > time.monotonic():
                return hit[1]
            self._data.pop(key, None)
            return None

    def set(self, key, value):
        if self.ttl <= 0:
            return
        with self._lock:
            if len(self._data) >= self.max_entries:  # tránh phình bộ nhớ
                self._data.clear()
            self._data[key] = (time.monotonic() + self.ttl, value)


class Refresher:
    """Làm mới ngầm (stale-while-revalidate, người dùng yêu cầu 26/12/2026): số liệu hết hạn mà còn bản cũ thì người gọi trả
    bản cũ ngay, việc nạp lại chạy ở luồng nền. Nhờ vậy chỉ lần nạp đầu tiên phải chờ; trước đây cứ hết hạn là một người xem
    phải đợi nạp lại (RRG 7–13 giây mỗi 30 phút, đo 26/12/2026).

    Mỗi khóa tối đa một luồng cùng lúc: nhiều người cùng mở trang không nạp trùng. Việc cần database chạy trong app context
    của app đang phục vụ. Lỗi ở luồng nền chỉ ghi log: người gọi vẫn giữ bản cũ, `job` tự quyết khi nào thử lại.
    Không dùng cho giá realtime (DNSE, VPS, luồng SSE): những phần đó luôn phải là số mới nhất.

    threaded=None: chạy ngay trong luồng gọi khi app đang test (app.testing) hoặc không có app context, để test thấy kết quả
    ngay mà không phải chờ luồng; còn lại chạy luồng nền."""

    def __init__(self, name, threaded=None):
        self.name = name
        self.threaded = threaded
        self._running = set()
        self._lock = threading.Lock()

    def run(self, key, job):
        """Chạy job() để làm mới `key`; trả False nếu khóa này đang được làm mới (không chạy thêm)."""
        with self._lock:
            if key in self._running:
                return False
            self._running.add(key)
        app = current_app._get_current_object() if has_app_context() else None
        threaded = self.threaded if self.threaded is not None else app is not None and not app.testing

        def work():
            try:
                if not threaded or app is None:
                    job()  # chạy tại chỗ thì dùng luôn app context của người gọi; việc không cần app thì khỏi tạo
                else:
                    with app.app_context():  # luồng mới chưa có app context; ra khỏi with thì phiên DB được trả lại
                        job()
            except Exception:  # noqa: BLE001  luồng nền không có ai bắt lỗi: ghi log, người gọi giữ bản cũ
                log.warning("%s: làm mới ngầm %r lỗi, giữ bản cũ", self.name, key, exc_info=True)
            finally:
                with self._lock:
                    self._running.discard(key)

        if threaded:
            threading.Thread(target=work, name=f"{self.name}-refresh", daemon=True).start()
        else:
            work()
        return True

    def busy(self, key):
        """Khóa này đang được làm mới không (test và log dùng)."""
        with self._lock:
            return key in self._running
