"""Test giao diện của đăng nhập (người dùng chốt 28/12/2026): server riêng bật AUTH_ENABLED, cùng dữ liệu giả của conftest.py.

Kiểm bằng Chrome thật: bị đưa về trang Đăng nhập rồi quay lại đúng trang định mở, danh mục chỉ còn mục được cấp, cài đặt
(localStorage stockboard.*) chép lên server và về lại trình duyệt khi đăng nhập lần sau, nút Đăng xuất xóa cài đặt khỏi máy;
trang Quản trị: từ chối, duyệt kèm quyền, sửa quyền, công tắc chung.
"""

import functools
import socket
import threading

import pytest
from flask import Flask
from playwright.sync_api import expect
from werkzeug.security import generate_password_hash
from werkzeug.serving import make_server

from app import create_app, db
from app.config import Config
from app.models import User, UserPermission
from app.services import home, rates
from app.services.tradingview import QuoteStream
from tests import test_news

from .conftest import LOCAL_HOSTS, SESSION_CLOCK, FakeHistory, FakeTV, dchart_rows, finfo_rows, seed

PASSWORD = "mat-khau-thu-123"
CLIENT_PERMS = ["page.home", "page.board", "api.home", "api.market", "api.history", "ind.volume"]
CHART_PERMS = ["page.chart", "api.market", "api.history", "ind.trade"]


@pytest.fixture(scope="module")
def auth_url(tmp_path_factory):
    folder = tmp_path_factory.mktemp("ui-auth")
    cfg = type("UiAuthConfig", (Config,), {
        "DB_BACKEND": "sqlite", "SQLITE_PATH": str(folder / "ui.db"), "SECRET_KEY": "test", "VPS_ENABLED": False,
        "DNSE_API_KEY": "", "DNSE_API_SECRET": "", "NVIDIA_API_KEY": "", "GEMINI_API_KEY": "", "PORTFOLIO_PASSWORD": "",
        "DEFAULT_MARKET": "vietnam", "HISTORY_EXCHANGES": {"HOSE", "HNX", "UPCOM"}, "REFRESH_INTERVAL": 0,
        "AUTH_ENABLED": True, "GOOGLE_CLIENT_ID": "", "GOOGLE_CLIENT_SECRET": "", "AUTH_COOKIE_SECURE": "",
    })
    real_getaddrinfo = socket.getaddrinfo

    def local_only(host, *args, **kwargs):
        if host not in LOCAL_HOSTS:
            raise socket.gaierror(socket.EAI_NONAME, f"test giao diện không gọi mạng ({host})")
        return real_getaddrinfo(host, *args, **kwargs)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(socket, "getaddrinfo", local_only)
        mp.setattr("app.Flask", functools.partial(Flask, instance_path=str(folder / "instance")))
        app = create_app(cfg)
        tv = FakeTV()
        app.extensions["tradingview"] = tv
        app.extensions["home"] = home.HomeService(tv, FakeHistory(), app.instance_path, now=lambda: SESSION_CLOCK)
        app.extensions["history"]._fetch_finfo = finfo_rows
        app.extensions["history"]._fetch = dchart_rows
        app.extensions["news"] = test_news.service(test_news.PAGES)
        app.extensions["rate_quotes"] = QuoteStream(rates.TICKERS)
        with app.app_context():
            db.create_all()
            seed()
            for email, role, name in (("khach@vidu.vn", "client", "Khách Thử"), ("sep@vidu.vn", "admin", "Sếp")):
                user = User(email=email, role=role, status="active", name=name,
                            password_hash=generate_password_hash(PASSWORD, "pbkdf2:sha256:1000"))
                db.session.add(user)
                db.session.flush()
                if role == "client":
                    db.session.add_all(UserPermission(user_id=user.id, perm=p) for p in CLIENT_PERMS)
            db.session.commit()
        server = make_server("127.0.0.1", 0, app, threaded=True)
        threading.Thread(target=server.serve_forever, name="ui-auth-server", daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}"
        server.shutdown()


def sign_in(page, email="khach@vidu.vn"):
    page.fill("input[name=email]", email)
    page.fill("input[name=password]", PASSWORD)
    page.click("button[type=submit]")


def test_login_returns_to_the_page_asked_for_and_menu_shows_only_granted_pages(page, auth_url):
    page.goto(f"{auth_url}/bang-gia")
    expect(page).to_have_url(f"{auth_url}/dang-nhap?next=/bang-gia")
    page.fill("input[name=email]", "khach@vidu.vn")
    page.fill("input[name=password]", "sai-mat-khau")
    page.click("button[type=submit]")
    expect(page.locator("#auth-msg")).to_have_text("Sai email hoặc mật khẩu")
    sign_in(page)
    expect(page).to_have_url(f"{auth_url}/bang-gia")
    nav = page.locator("#side-nav")
    expect(nav.locator('a[href="/bang-gia"]')).to_have_class("tab active")
    expect(nav.locator('a[href="/filter"]')).to_have_count(0)
    expect(nav.locator('a[href="/quan-tri"]')).to_have_count(0)
    expect(nav.locator(".nav-user")).to_contain_text("Khách Thử")
    page.goto(f"{auth_url}/filter")
    expect(page.locator(".forbidden")).to_contain_text("Bộ lọc")


def test_settings_follow_the_account_and_logout_clears_them_from_the_browser(page, auth_url):
    page.goto(f"{auth_url}/dang-nhap")
    sign_in(page)
    expect(page).to_have_url(f"{auth_url}/")
    page.locator("#theme-switch").click()  # gạt sang nền sáng: common.js ghi stockboard.theme
    expect(page.locator("html")).to_have_attribute("data-theme", "light")
    page.wait_for_function("""async () => {
        const r = await fetch('/api/me/settings');
        return (await r.json()).items['stockboard.theme'] === 'light';
    }""")
    page.locator("#nav-logout").click()
    expect(page).to_have_url(f"{auth_url}/dang-nhap")
    assert page.evaluate("localStorage.getItem('stockboard.theme')") is None
    sign_in(page)
    expect(page).to_have_url(f"{auth_url}/")
    expect(page.locator("html")).to_have_attribute("data-theme", "light")  # bản trên server chép về trước khi trang vẽ


def test_register_says_the_account_waits_for_approval(page, auth_url):
    page.goto(f"{auth_url}/dang-ky")
    page.fill("input[name=name]", "Người Mới")
    page.fill("input[name=email]", "moi@vidu.vn")
    page.fill("input[name=password]", PASSWORD)
    page.fill("input[name=password2]", PASSWORD)
    page.click("button[type=submit]")
    expect(page.locator("#auth-msg")).to_contain_text("chờ quản trị viên duyệt")
    expect(page.locator("#auth-form")).to_be_hidden()


def register(page, auth_url, email, name):
    r = page.request.post(f"{auth_url}/api/auth/register", headers={"Origin": auth_url},
                          data={"email": email, "password": PASSWORD, "name": name})
    assert r.status == 201, r.text()


def admin_user(page, auth_url, email):
    users = page.request.get(f"{auth_url}/api/admin/users").json()["users"]
    return next(u for u in users if u["email"] == email)


def test_admin_page_approves_accounts_and_sets_features(page, auth_url):
    register(page, auth_url, "duyet@vidu.vn", "Chờ Duyệt")
    register(page, auth_url, "tuchoi@vidu.vn", "Bị Từ Chối")
    page.goto(f"{auth_url}/dang-nhap")
    sign_in(page, "sep@vidu.vn")
    expect(page).to_have_url(f"{auth_url}/")
    expect(page.locator("#admin-badge")).to_be_visible()  # số tài khoản chờ duyệt trên mục Quản trị
    page.locator('#side-nav a[href="/quan-tri"]').click()
    expect(page).to_have_url(f"{auth_url}/quan-tri")

    # Từ chối ngay trên dòng: hộp xác nhận hỏi lý do
    page.locator("#qt-user-rows tr", has_text="tuchoi@vidu.vn").get_by_role("button", name="Từ chối").click()
    dialog = page.locator("#qt-confirm")
    expect(dialog).to_be_visible()
    dialog.locator("#qt-confirm-note").fill("Không rõ danh tính")
    dialog.get_by_role("button", name="Từ chối").click()
    expect(page.locator("#qt-flash")).to_contain_text("Đã từ chối tuchoi@vidu.vn")
    expect(page.locator("#qt-user-rows tr", has_text="tuchoi@vidu.vn")).to_have_count(0)  # đang lọc Chờ duyệt
    assert admin_user(page, auth_url, "tuchoi@vidu.vn")["note"] == "Không rõ danh tính"

    # Duyệt từ bảng chi tiết: tích trang Tin tức thì nhóm API Tin tức được tích kèm, Duyệt cấp đúng các ô đang tích
    page.locator("#qt-user-rows tr", has_text="duyet@vidu.vn").locator("td").first.click()  # ô tên, tránh nút Duyệt nhanh
    detail = page.locator("#qt-detail")
    expect(detail.locator("h2")).to_have_text("Chờ Duyệt")
    expect(detail.locator('input[data-key="page.home"]')).to_be_checked()  # mục cấp sẵn khi duyệt
    detail.locator('input[data-key="page.news"]').check()
    expect(detail.locator('input[data-key="api.news"]')).to_be_checked()
    expect(detail.locator("#qt-perm-auto")).to_contain_text("Đã tích kèm")
    detail.get_by_role("button", name="Duyệt tài khoản").click()
    expect(page.locator("#qt-flash")).to_contain_text("Đã duyệt duyet@vidu.vn")
    expect(detail.locator(".qt-dhead .qt-badge")).to_have_text("Đang dùng")
    who = admin_user(page, auth_url, "duyet@vidu.vn")
    assert who["status"] == "active" and {"page.home", "page.news", "api.news"} <= set(who["permissions"])

    # Bỏ một quyền rồi Lưu
    save = detail.get_by_role("button", name="Lưu quyền")
    expect(save).to_be_disabled()
    detail.locator('input[data-key="page.news"]').uncheck()
    expect(save).to_be_enabled()
    save.click()
    expect(page.locator("#qt-flash")).to_contain_text("Đã lưu quyền")
    assert "page.news" not in admin_user(page, auth_url, "duyet@vidu.vn")["permissions"]

    # Công tắc chung: đóng Tin tức với mọi người dùng rồi mở lại
    page.get_by_role("tab", name="Chức năng & quyền").click()
    expect(page).to_have_url(f"{auth_url}/quan-tri#chuc-nang")
    switch = page.locator('#qt-cat-rows tr[data-key="page.news"] label.qt-switch').first
    switch.click()
    expect(page.locator("#qt-flash")).to_contain_text("đã đóng với mọi người dùng")
    items = page.request.get(f"{auth_url}/api/admin/catalog").json()["items"]
    assert next(it for it in items if it["key"] == "page.news")["enabled"] is False
    switch.click()
    expect(page.locator("#qt-flash")).to_contain_text("đã mở lại")


def test_admin_hides_an_indicator_and_the_forecast_for_one_account(page, auth_url):
    register(page, auth_url, "tat@vidu.vn", "Bị Tắt Bớt")
    page.goto(f"{auth_url}/dang-nhap")
    sign_in(page, "sep@vidu.vn")
    expect(page).to_have_url(f"{auth_url}/")
    page.goto(f"{auth_url}/quan-tri")
    page.locator("#qt-user-rows tr", has_text="tat@vidu.vn").locator("td").first.click()
    detail = page.locator("#qt-detail")
    expect(detail.locator('input[data-key="show.rsi"]')).to_be_checked()  # ai cũng có sẵn
    for key in CHART_PERMS:
        detail.locator(f'input[data-key="{key}"]').check()
    detail.get_by_role("button", name="Tắt hết").click()
    expect(detail.locator('input[data-key="show.macd"]')).not_to_be_checked()
    expect(detail.locator('input[data-key="page.chart"]')).to_be_checked()  # chỉ khung Hiển thị
    detail.get_by_role("button", name="Bật hết").click()
    for key in ("show.rsi", "show.forecast"):
        detail.locator(f'input[data-key="{key}"]').uncheck()
    detail.get_by_role("button", name="Duyệt tài khoản").click()
    expect(page.locator("#qt-flash")).to_contain_text("Đã duyệt tat@vidu.vn")
    have = set(admin_user(page, auth_url, "tat@vidu.vn")["permissions"])
    assert not {"show.rsi", "show.forecast"} & have and {"show.macd", *CHART_PERMS} <= have

    expect(detail.locator(".qt-dhead .qt-badge")).to_have_text("Đang dùng")
    page.goto("about:blank")  # rời trang trước khi xóa phiên: yêu cầu còn dở mà gặp 401 thì trang tự chuyển về Đăng nhập
    page.context.clear_cookies()
    page.goto(f"{auth_url}/dang-nhap")
    sign_in(page, "tat@vidu.vn")
    page.wait_for_url(lambda url: "dang-nhap" not in url)
    page.goto(f"{auth_url}/symbol/HOSE:FPT")
    page.locator("#hist-grid canvas").first.wait_for()
    expect(page.locator("#forecast-btn")).to_be_hidden()
    expect(page.locator("#forecast-gear")).to_be_hidden()
    page.locator("#ind-picker-btn").click()
    names = page.locator(".ind-picker[open] .ip-name").all_inner_texts()
    assert "RSI" not in names and "MACD" in names and names.count("Ichimoku Trịnh Phát") == 1


def test_admin_reaches_swagger_from_the_admin_page(page, auth_url):
    page.goto(f"{auth_url}/dang-nhap")
    sign_in(page, "sep@vidu.vn")
    expect(page).to_have_url(f"{auth_url}/")
    page.goto(f"{auth_url}/quan-tri")
    with page.expect_popup() as popup:
        page.get_by_role("link", name="Tài liệu API (Swagger) ↗").click()
    docs = popup.value
    # test chặn mạng ngoài nên Swagger UI trên CDN không tải được: trang phải nói rõ và chỉ tới bản JSON
    expect(docs.locator(".sb-offline")).to_contain_text("/api/openapi.json")
