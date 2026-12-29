"""wsgi.py (điểm chạy trên máy chủ): việc nền bật một lần sau khi thử database, nhận đúng IP và HTTPS của khách qua proxy.

wsgi.py import run.py, mà run.py tạo app theo .env thật: test thay module run bằng bản giả, không đụng database thật, không gọi mạng."""

import importlib
import sys
import types

import pytest

from .test_auth import PASSWORD, app, make_user  # noqa: F401  (app: fixture SQLite tạm)

SITE = "https://app.vidu.vn"


@pytest.fixture
def load(app, monkeypatch):  # noqa: F811
    """Hàm nạp wsgi.py với run giả; trả (module wsgi, danh sách việc đã gọi theo thứ tự)."""
    calls = []

    def run_with(check=lambda: None):
        def check_database():
            calls.append("db")
            check()

        fake = types.ModuleType("run")
        fake.app, fake.check_database, fake.start_background = app, check_database, lambda: calls.append("nền")
        monkeypatch.setitem(sys.modules, "run", fake)
        monkeypatch.delitem(sys.modules, "wsgi", raising=False)
        return importlib.import_module("wsgi")

    yield run_with, calls
    sys.modules.pop("wsgi", None)


def login_from(app, forwarded, email, password=PASSWORD):  # noqa: F811
    """Đăng nhập như qua Caddy: kết nối tới từ 127.0.0.1 bằng http, IP và giao thức thật nằm trong X-Forwarded-*."""
    return app.test_client().post(
        "/api/auth/login", json={"email": email, "password": password}, base_url="http://app.vidu.vn",
        environ_base={"REMOTE_ADDR": "127.0.0.1"},
        headers={"X-Forwarded-For": forwarded, "X-Forwarded-Proto": "https", "Origin": SITE})


def test_background_starts_once_after_the_database_check(load, app):  # noqa: F811
    run_with, calls = load
    assert run_with().app is app
    assert calls == ["db", "nền"]


def test_wrong_database_stops_before_any_background_work(load):
    def fail():
        raise SystemExit("Không kết nối được DB")

    run_with, calls = load
    with pytest.raises(SystemExit):
        run_with(fail)
    assert calls == ["db"]


def test_failed_logins_of_one_visitor_do_not_lock_everyone_out(load, app):  # noqa: F811
    make_user(app, "chu@vidu.vn")
    load[0]()
    for i in range(20):  # kẻ lạ tự khai thêm một IP khác ở đầu: chỉ IP cuối (proxy ghi) được tính
        assert login_from(app, f"10.0.0.{i}, 203.0.113.9", f"la{i}@vidu.vn", "sai-mat-khau").status_code == 401
    assert login_from(app, "203.0.113.9", "chu@vidu.vn").status_code == 429
    assert login_from(app, "198.51.100.7", "chu@vidu.vn").status_code == 200


def test_login_cookies_are_https_only_behind_the_proxy(load, app):  # noqa: F811
    make_user(app, "chu@vidu.vn")
    load[0]()
    cookies = login_from(app, "198.51.100.7", "chu@vidu.vn").headers.getlist("Set-Cookie")
    assert cookies and all("Secure" in c for c in cookies)
