"""Khóa "mỗi lúc một server quét" cho việc nền ghi vào database dùng chung (trang Tín hiệu).

Khóa threading chỉ chặn trong một tiến trình. Ngày 29/12/2026 hai server cùng trỏ vào một MySQL đã quét cách nhau 7 giây và ghi mỗi điểm mua
hai lần (VIC, MKP, TLD, VGR). MySQL có sẵn khóa theo tên (GET_LOCK), đúng cả khi hai server nằm ở hai thư mục hay hai máy. SQLite thì
khóa một file cạnh file trạng thái. Cả hai loại tự nhả khi tiến trình chết, nên không cần xét khóa bỏ quên.
"""

import os
from contextlib import contextmanager

from sqlalchemy import text

from .. import db


@contextmanager
def exclusive(name, folder):
    """`with exclusive("signals", instance) as ok:` ok = False nếu server khác đang giữ khóa (không chờ)."""
    if db.engine.dialect.name == "mysql":
        with _mysql(name) as ok:
            yield ok
    else:
        with _file(os.path.join(folder, f"{name}.lock")) as ok:
            yield ok


@contextmanager
def _mysql(name):
    # Khóa gắn với kết nối: dùng kết nối riêng, vì session commit giữa chừng có thể trả kết nối về pool. Tên khóa chung cho cả máy chủ
    # MySQL nên ghép tên database.
    params = {"name": f"stockboard.{name}"}
    with db.engine.connect() as conn:
        ok = conn.execute(text("SELECT GET_LOCK(CONCAT(DATABASE(), '.', :name), 0)"), params).scalar() == 1
        try:
            yield ok
        finally:
            if ok:
                conn.execute(text("SELECT RELEASE_LOCK(CONCAT(DATABASE(), '.', :name))"), params)


@contextmanager
def _file(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a+b") as f:
        ok = _try_lock(f)
        try:
            yield ok
        finally:
            if ok:
                _unlock(f)


if os.name == "nt":
    import msvcrt

    def _try_lock(f):
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True

    def _unlock(f):
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _try_lock(f):
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        return True

    def _unlock(f):
        fcntl.flock(f, fcntl.LOCK_UN)
