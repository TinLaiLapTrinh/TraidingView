"""Test giao diện của đăng nhập (người dùng chốt 28/12/2026): server riêng bật AUTH_ENABLED, cùng dữ liệu giả của conftest.py.

Kiểm bằng Chrome thật: bị đưa về trang Đăng nhập rồi quay lại đúng trang định mở, danh mục chỉ còn mục được cấp, cài đặt
(localStorage stockboard.*) chép lên server và về lại trình duyệt khi đăng nhập lần sau, nút Đăng xuất xóa cài đặt khỏi máy;
trang Quản trị: từ chối, duyệt kèm quyền, sửa quyền, đóng mở toàn hệ thống, gói cho tài khoản mới và áp dụng cho mọi người dùng.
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


def perm(detail, key):
    """Ô của một mục trong cây quyền: công tắc (tab) hay ô tích (chức năng). Mục nhiều tab cùng cần có nhiều ô, bấm một ô là đủ."""
    return detail.locator(f'input[data-key="{key}"]').first


def flip(detail, key):
    """Gạt công tắc như người dùng: mở thư mục của mục nếu đang đóng, rồi bấm vào nhãn (ô tích thật bị ẩn)."""
    switch = perm(detail, key)
    folder = switch.locator("xpath=ancestor::*[@data-dir]").locator(".qt-dir-btn")
    if not switch.locator("xpath=..").is_visible():
        folder.click()
    switch.locator("xpath=..").click()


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

    # Duyệt từ bảng chi tiết: bật tab Tin tức thì nhóm API Tin tức được bật kèm, Duyệt cấp đúng các mục đang bật
    page.locator("#qt-user-rows tr", has_text="duyet@vidu.vn").locator("td").first.click()  # ô tên, tránh nút Duyệt nhanh
    detail = page.locator("#qt-detail")
    expect(detail.locator("h2")).to_have_text("Chờ Duyệt")
    expect(perm(detail, "page.home")).to_be_checked()  # mục cấp sẵn khi duyệt
    flip(detail, "page.news")
    expect(perm(detail, "api.news")).to_be_checked()
    expect(detail.locator("#qt-perm-auto")).to_contain_text("Đã bật kèm")
    detail.get_by_role("button", name="Duyệt tài khoản").click()
    expect(page.locator("#qt-flash")).to_contain_text("Đã duyệt duyet@vidu.vn")
    expect(detail.locator(".qt-dhead .qt-badge")).to_have_text("Đang dùng")
    who = admin_user(page, auth_url, "duyet@vidu.vn")
    assert who["status"] == "active" and {"page.home", "page.news", "api.news"} <= set(who["permissions"])

    # Bỏ một quyền rồi Lưu
    save = detail.get_by_role("button", name="Lưu quyền")
    expect(save).to_be_disabled()
    flip(detail, "page.news")
    expect(save).to_be_enabled()
    save.click()
    expect(page.locator("#qt-flash")).to_contain_text("Đã lưu quyền")
    expect(detail.locator("#qt-perm-state")).to_contain_text("Đang có")
    assert not {"page.news", "api.news"} & set(admin_user(page, auth_url, "duyet@vidu.vn")["permissions"])

    # Toàn hệ thống: đóng Tin tức với mọi người dùng (có hỏi lại) rồi mở lại
    page.get_by_role("tab", name="Đóng / mở toàn hệ thống").click()
    expect(page).to_have_url(f"{auth_url}/quan-tri#dong-mo")
    system = page.locator("#qt-tab-system")
    expect(system.locator("#qt-system-state")).to_have_text("Đang mở hết")
    flip(system, "page.news")
    expect(perm(system, "api.news")).not_to_be_checked()
    system.get_by_role("button", name="Lưu", exact=True).click()
    expect(dialog.locator("#qt-confirm-text")).to_contain_text("Tin tức")
    dialog.get_by_role("button", name="Đóng").click()
    expect(system.locator("#qt-system-state")).to_have_text("Đang đóng 2 mục")
    assert closed(page, auth_url) == {"page.news", "api.news"}
    flip(system, "page.news")
    system.get_by_role("button", name="Lưu", exact=True).click()
    expect(system.locator("#qt-system-state")).to_have_text("Đang mở hết")
    assert closed(page, auth_url) == set()


def closed(page, auth_url):
    return {it["key"] for it in page.request.get(f"{auth_url}/api/admin/catalog").json()["items"] if not it["enabled"]}


def open_folders(box, attr):
    return box.locator(".qt-dir-btn[aria-expanded=true]").locator(f"xpath=ancestor::*[@{attr}][1]").evaluate_all(
        "(els, a) => els.map((el) => el.getAttribute(a))", attr)


def test_permissions_are_a_tree_of_tabs(page, auth_url):
    register(page, auth_url, "cay@vidu.vn", "Cây Quyền")
    page.goto(f"{auth_url}/dang-nhap")
    sign_in(page, "sep@vidu.vn")
    expect(page).to_have_url(f"{auth_url}/")
    page.goto(f"{auth_url}/quan-tri")
    page.locator("#qt-user-rows tr", has_text="cay@vidu.vn").locator("td").first.click()
    detail = page.locator("#qt-detail")
    folders = detail.locator(".qt-dir")
    expect(folders.nth(0)).to_have_attribute("data-dir", "page.home")
    expect(folders.nth(1)).to_have_attribute("data-dir", "page.board")
    assert open_folders(detail, "data-dir") == ["page.home"]  # lúc đầu chỉ mở Tổng quan
    folders.nth(1).locator(".qt-dir-btn").click()
    assert open_folders(detail, "data-dir") == ["page.home", "page.board"]
    expect(folders.nth(1).locator(".qt-dir-count")).to_have_text("1/1 chức năng")

    # Tab là công tắc, chức năng bên trong là ô tích thấy được, một hàng 3 cột
    expect(perm(detail, "page.chart")).to_have_attribute("role", "switch")
    folders.locator("xpath=self::*[@data-dir='page.chart']").locator(".qt-dir-btn").click()
    expect(perm(detail, "show.rsi")).to_be_visible()
    assert perm(detail, "show.rsi").get_attribute("role") is None
    lefts = detail.locator('[data-dir="page.chart"] .kind-show .qt-leaf').evaluate_all(
        "(els) => els.map((el) => Math.round(el.getBoundingClientRect().left))")
    assert len(set(lefts)) == 3 and lefts[3] == lefts[0]

    # Mục dùng chung: tắt ở Bảng giá thì ở Tổng quan cũng tắt, và có lời báo tab thiếu dữ liệu
    market = detail.locator('input[data-key="api.market"]')
    expect(market).to_have_count(3)
    folders.nth(1).locator(".qt-leaf").click()
    expect(market.nth(0)).not_to_be_checked()
    expect(detail.locator("#qt-perm-warn")).to_contain_text("Bảng giá")
    folders.nth(1).locator(".qt-leaf").click()

    # Tắt tab: nhóm API riêng của tab tắt theo, nhóm tab khác còn dùng thì giữ; bật lại thì trả về như trước
    flip(detail, "api.assistant")
    flip(detail, "page.chart")
    expect(perm(detail, "api.assistant")).not_to_be_checked()
    expect(perm(detail, "api.market")).to_be_checked()
    expect(perm(detail, "show.rsi")).to_be_checked()
    flip(detail, "page.chart")
    expect(perm(detail, "api.assistant")).to_be_checked()

    # Hai tab kia cùng một cây, mở sẵn Tổng quan, không bày mục chỉ quản trị viên dùng
    page.get_by_role("tab", name="Gói cho tài khoản mới").click()
    fresh = page.locator("#qt-tab-fresh")
    expect(perm(fresh, "page.home")).to_be_checked()
    assert open_folders(fresh, "data-dir") == ["page.home"]
    expect(fresh.locator('[data-dir="page.portfolio"]')).to_have_count(0)


def test_admin_edits_the_bundle_and_applies_it_to_everyone(page, auth_url):
    page.goto(f"{auth_url}/dang-nhap")
    sign_in(page, "sep@vidu.vn")
    expect(page).to_have_url(f"{auth_url}/")
    before = set(admin_user(page, auth_url, "khach@vidu.vn")["permissions"])
    assert "page.rates" not in before and "page.chart" not in before
    page.goto(f"{auth_url}/quan-tri#goi-moi")
    fresh = page.locator("#qt-tab-fresh")
    expect(fresh.locator("#qt-undo")).to_be_hidden()

    # Chưa lưu thì chưa áp dụng được; qua tab khác rồi quay lại vẫn giữ phần đang sửa
    bulk = fresh.get_by_role("button", name="Áp dụng cho người dùng đang có")
    flip(fresh, "page.rates")
    expect(bulk).to_be_disabled()
    page.get_by_role("tab", name="Token AI").click()
    page.get_by_role("tab", name="Gói cho tài khoản mới").click()
    expect(fresh.locator("#qt-fresh-state")).to_have_text("Có thay đổi chưa lưu")
    fresh.get_by_role("button", name="Lưu gói").click()
    expect(page.locator("#qt-flash")).to_contain_text("Đã lưu gói")
    assert set(admin_user(page, auth_url, "khach@vidu.vn")["permissions"]) == before  # lưu gói không đổi người cũ

    # Xem trước hai kiểu, rồi áp dụng kiểu chỉ thêm
    bulk.click()
    box = page.locator("#qt-apply")
    expect(box.locator("#qt-apply-preview")).to_contain_text("được thêm quyền")
    expect(box.locator("#qt-apply-preview")).not_to_contain_text("bị bớt quyền")
    box.get_by_text("Thay toàn bộ cho giống hệt").click()
    expect(box.locator("#qt-apply-ok")).to_be_enabled()
    box.get_by_role("button", name="Hủy").click()
    assert set(admin_user(page, auth_url, "khach@vidu.vn")["permissions"]) == before
    bulk.click()
    expect(box.get_by_label("Chỉ thêm quyền còn thiếu")).to_be_checked()
    box.locator("#qt-apply-ok").click()
    expect(page.locator("#qt-flash")).to_contain_text("Đã đổi quyền của")
    after = set(admin_user(page, auth_url, "khach@vidu.vn")["permissions"])
    assert before | {"page.rates", "api.rates", "page.chart"} <= after

    # Hoàn tác
    expect(fresh.locator("#qt-undo")).to_contain_text("gói cho tài khoản mới")
    fresh.get_by_role("button", name="Hoàn tác lần này").click()
    page.locator("#qt-confirm").get_by_role("button", name="Hoàn tác").click()
    expect(fresh.locator("#qt-undo")).to_be_hidden()
    assert set(admin_user(page, auth_url, "khach@vidu.vn")["permissions"]) == before
    flip(fresh, "page.rates")  # trả gói về như cũ cho các test khác
    fresh.get_by_role("button", name="Lưu gói").click()
    expect(fresh.locator("#qt-fresh-state")).to_contain_text("Gói có")


def test_admin_hides_an_indicator_and_the_forecast_for_one_account(page, auth_url):
    register(page, auth_url, "tat@vidu.vn", "Bị Tắt Bớt")
    page.goto(f"{auth_url}/dang-nhap")
    sign_in(page, "sep@vidu.vn")
    expect(page).to_have_url(f"{auth_url}/")
    page.goto(f"{auth_url}/quan-tri")
    page.locator("#qt-user-rows tr", has_text="tat@vidu.vn").locator("td").first.click()
    detail = page.locator("#qt-detail")
    expect(perm(detail, "show.rsi")).to_be_checked()  # ai cũng có sẵn
    for key in CHART_PERMS:
        if not perm(detail, key).is_checked():
            flip(detail, key)
    group = detail.locator(".kind-show")
    group.get_by_role("button", name="Tắt hết").click()
    expect(perm(detail, "show.macd")).not_to_be_checked()
    expect(perm(detail, "page.chart")).to_be_checked()  # chỉ nhóm từng chỉ báo
    group.get_by_role("button", name="Bật hết").click()
    for key in ("show.rsi", "show.forecast"):
        flip(detail, key)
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
