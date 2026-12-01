import threading
import time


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
