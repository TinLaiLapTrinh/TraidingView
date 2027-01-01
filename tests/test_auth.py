"""Đăng nhập, phân quyền admin / client, đồng bộ cài đặt, hạn mức token AI (người dùng chốt 28/12/2026). SQLite tạm, không gọi mạng:
Google, mô hình AI, TradingView đều là bản giả."""

import functools
import hashlib
import os
import re
import time
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from flask import Flask
from werkzeug.security import generate_password_hash

from app import create_app, db
from app.config import Config
from app.models import AiUsage, AssistantChat, Fundamental, PermissionSetting, Symbol, User, UserPermission
from app.routes.auth import safe_next
from app.services import ai_quota, auth, permissions
from app.services.google_oauth import AUTH_URL, GoogleOAuth
from tests import test_assistant

PASSWORD = "mat-khau-thu-123"
ORIGIN = {"Origin": "http://localhost"}  # máy chủ của test client Flask
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def app(tmp_path):
    cfg = type("AuthConfig", (Config,), {
        "DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "auth.db"), "SECRET_KEY": "test-secret", "VPS_ENABLED": False,
        "DNSE_API_KEY": "", "DNSE_API_SECRET": "", "NVIDIA_API_KEY": "", "GEMINI_API_KEY": "", "PORTFOLIO_PASSWORD": "",
        "AUTH_ENABLED": True, "JWT_SECRET": "", "GOOGLE_CLIENT_ID": "", "GOOGLE_CLIENT_SECRET": "", "ADMIN_EMAILS": set(),
        "AI_TOKEN_LIMIT": 1000, "AUTH_COOKIE_SECURE": "",
    })
    with pytest.MonkeyPatch.context() as mp:  # instance/ riêng của test: bộ lọc đã lưu của client ghi vào đây
        mp.setattr("app.Flask", functools.partial(Flask, instance_path=str(tmp_path / "instance")))
        app = create_app(cfg)
    app.config["TESTING"] = True
    app.extensions["tradingview"] = test_assistant.FakeTV()
    app.extensions["history"] = test_assistant.FakeHistory()
    with app.app_context():
        db.create_all()
    auth.FAILS.clear()
    permissions.forget()
    return app


def make_user(app, email, role="client", status="active", perms=(), password=PASSWORD, **extra):
    with app.app_context():
        # pbkdf2 ít vòng cho nhanh: test không đo độ khó của bản băm
        user = User(email=email, role=role, status=status, password_hash=generate_password_hash(password, "pbkdf2:sha256:1000"),
                    approved_at=auth._now() if status == "active" else None, **extra)
        db.session.add(user)
        db.session.commit()
        db.session.add_all(UserPermission(user_id=user.id, perm=p) for p in perms)
        db.session.commit()
        return user.id


def login(app, email, password=PASSWORD):
    c = app.test_client()
    r = c.post("/api/auth/login", json={"email": email, "password": password}, headers=ORIGIN)
    assert r.status_code == 200, r.get_json()
    return c


def admin_client(app, email="admin@vidu.vn"):
    make_user(app, email, role="admin")
    return login(app, email)


# ---------- Danh mục quyền ----------

def test_every_endpoint_has_a_permission_place(app):
    """Endpoint mới mà quên xếp mục thì client bị chặn (mặc định từ chối): test này nhắc xếp vào CATALOG."""
    missing = sorted({r.endpoint for r in app.url_map.iter_rules() if permissions.key_for(r.endpoint) is None})
    assert missing == []


def test_catalog_is_consistent_with_indicator_groups_of_the_chart():
    keys = [e["key"] for e in permissions.CATALOG]
    assert len(keys) == len(set(keys))
    for entry in permissions.CATALOG:
        assert entry["kind"] in permissions.SECTIONS
        assert all(n in permissions.BY_KEY and permissions.BY_KEY[n]["kind"] == "api" for n in entry.get("needs", ()))
        assert not (entry.get("default") and entry.get("grantable") is False)
    with open(os.path.join(ROOT, "app", "static", "js", "indicators", "groups.js"), encoding="utf-8") as f:
        js = f.read()
    block = js[js.index("const GROUPS = ["):js.index("];", js.index("const GROUPS = ["))]
    assert [f"ind.{i}" for i in re.findall(r'\{ id: "([a-z]+)"', block)] == [k for k in keys if k.startswith("ind.")]


def test_every_item_sits_in_a_tab_of_the_admin_tree():
    """Mục không thuộc trang nào thì không hiện trên trang Quản trị, admin không cấp được: khai `page` trong CATALOG."""
    pages = {e["key"] for e in permissions.CATALOG if e["kind"] == "page"}
    for entry in permissions.CATALOG:
        tabs = permissions.tabs_of(entry["key"])
        assert set(tabs) <= pages and bool(tabs) != (entry["kind"] == "page"), entry["key"]
    assert permissions.tabs_of("api.market") == ["page.home", "page.board", "page.chart"]
    assert permissions.tabs_of("show.rsi") == permissions.tabs_of("api.assistant") == ["page.chart"]


def test_every_sidebar_tab_is_a_page_in_the_admin_tree():
    """Tab mới ở thanh bên trái phải có mục page.* riêng (.claude/rules/quyen-admin.md); Biểu đồ mã mở từ ô tìm, không có trên thanh."""
    html = (Path(ROOT) / "app" / "templates" / "base.html").read_text(encoding="utf-8")
    nav = re.findall(r"nav_item\('([a-z_.]+)'", html)
    assert "pages.home" in nav and len(nav) == len(set(nav))
    pages = {e["key"] for e in permissions.CATALOG if e["kind"] == "page"}
    assert {permissions.key_for(endpoint) for endpoint in nav} == pages - {"page.chart"}


def test_every_chart_indicator_can_be_switched_off():
    """Mỗi chỉ báo trong js/indicators/ (trừ bản đã nhập vào chỉ báo khác) có một mục show.<id>, thêm mục Dự phóng."""
    ids = set()
    folder = Path(ROOT) / "app" / "static" / "js" / "indicators"
    for path in folder.glob("*.js"):
        block = re.search(r"\bI(?:ndicators)?\.register\(\{\s*id: \"([a-z-]+)\",(.{0,600})", path.read_text(encoding="utf-8"), re.S)
        if block and "mergedInto:" not in block[2]:
            ids.add(block[1])
    assert "rsi" in ids and "ichimoku" not in ids
    assert {f"show.{i}" for i in ids} | {"show.forecast"} == permissions.SHOWN


def test_admin_only_items_are_not_grantable():
    for key in ("page.portfolio", "api.portfolio", "api.signals_edit", "api.home_events"):
        assert permissions.grantable(key) is False
    assert permissions.key_for("portfolio.page") == "page.portfolio"
    assert permissions.key_for("portfolio.client_create") == "api.portfolio"
    assert permissions.key_for("api.signals_overview") == "api.signals"
    assert permissions.key_for("api.signals_note") == "api.signals_edit"
    assert permissions.key_for("admin.users") == "admin"
    assert permissions.key_for("auth.api_login") == "public"


# ---------- Chưa đăng nhập ----------

def test_without_login_only_login_and_register_pages_open(app):
    c = app.test_client()
    r = c.get("/bang-gia?san=HOSE")
    where = urlparse(r.headers["Location"])
    assert r.status_code == 302 and where.path == "/dang-nhap" and parse_qs(where.query)["next"] == ["/bang-gia?san=HOSE"]
    r = c.get("/api/groups")
    assert r.status_code == 401 and r.get_json()["login_required"] is True
    assert r.headers["WWW-Authenticate"].startswith("Bearer")  # js/settings-sync.js nhận ra 401 này để chuyển trang đăng nhập
    assert c.get("/dang-nhap").status_code == 200
    html = c.get("/dang-ky").get_data(as_text=True)
    assert 'name="password2"' in html and "Google" not in html  # chưa cấu hình Google thì không có nút
    assert c.get("/static/css/auth.css").status_code == 200
    assert c.get("/api/docs").status_code == 401


def test_tab_logo_opens_without_login_on_every_page_shell(app):
    """Logo trên tab trình duyệt: base.html, login.html, swagger.html dùng chung _icons.html, ảnh tải được khi chưa đăng nhập."""
    visitor, boss = app.test_client(), admin_client(app)
    for client, path in ((visitor, "/dang-nhap"), (boss, "/quan-tri"), (boss, "/api/docs")):
        html = client.get(path).get_data(as_text=True)
        icons = re.findall(r'<link rel="(?:icon|apple-touch-icon)" href="([^"]+)"', html)
        assert len(icons) == 3, path
        for url in icons:
            r = visitor.get(url)
            assert r.status_code == 200 and r.mimetype.startswith("image/"), url


def test_login_page_explains_missing_tables(tmp_path):
    cfg = type("NoTables", (Config,), {"DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "empty.db"), "AUTH_ENABLED": True,
                                       "VPS_ENABLED": False, "DNSE_API_KEY": ""})
    app = create_app(cfg)
    c = app.test_client()
    assert "create-admin" in c.get("/dang-nhap").get_data(as_text=True)
    with app.app_context():  # token đúng chữ ký: server phải tra bảng users, mà bảng chưa có
        token, _ = auth.issue_access(SimpleNamespace(id=1, role="admin", token_version=0))
    c.set_cookie("sb_access", token)
    r = c.get("/api/auth/me")
    assert r.status_code == 503 and "db upgrade" in r.get_json()["error"]


def test_safe_next_only_allows_paths_of_this_site():
    assert safe_next("/symbol/HOSE:FPT?res=D") == "/symbol/HOSE:FPT?res=D"
    for bad in ("https://evil.vn", "//evil.vn", "/\\evil.vn", "/api/news", "/dang-nhap", "javascript:alert(1)", None, "/a\r\nb"):
        assert safe_next(bad) is None


# ---------- Đăng ký, duyệt, đăng nhập ----------

def test_register_waits_for_admin_approval_then_login_works(app):
    c = app.test_client()
    r = c.post("/api/auth/register", json={"email": "  Khach@ViDu.vn ", "password": PASSWORD, "name": "Khách"}, headers=ORIGIN)
    assert r.status_code == 201 and r.get_json()["user"]["status"] == "pending"
    assert c.post("/api/auth/register", json={"email": "khach@vidu.vn", "password": PASSWORD}, headers=ORIGIN).status_code == 400
    assert c.post("/api/auth/register", json={"email": "ngan@vidu.vn", "password": "1234567"}, headers=ORIGIN).status_code == 400
    r = c.post("/api/auth/login", json={"email": "khach@vidu.vn", "password": PASSWORD}, headers=ORIGIN)
    assert r.status_code == 403 and r.get_json()["code"] == "pending"

    boss = admin_client(app)
    pending = boss.get("/api/admin/users?status=pending").get_json()
    assert [u["email"] for u in pending["users"]] == ["khach@vidu.vn"] and pending["counts"]["pending"] == 1
    uid = pending["users"][0]["id"]
    r = boss.post(f"/api/admin/users/{uid}/approve", json={"grant_defaults": True}, headers=ORIGIN)
    assert r.status_code == 200
    defaults = sorted(e["key"] for e in permissions.CATALOG if e.get("default"))
    assert sorted(r.get_json()["granted_defaults"]) == defaults

    r = c.post("/api/auth/login", json={"email": "KHACH@vidu.vn", "password": PASSWORD, "next": "/bang-gia"}, headers=ORIGIN)
    assert r.status_code == 200 and r.get_json()["next"] == "/bang-gia"
    cookies = r.headers.getlist("Set-Cookie")
    assert any(h.startswith("sb_access=") and "HttpOnly" in h and "SameSite=Lax" in h for h in cookies)
    assert any(h.startswith("sb_refresh=") and "HttpOnly" in h for h in cookies)
    me = c.get("/api/auth/me").get_json()
    assert me["user"]["email"] == "khach@vidu.vn" and me["permissions"] == defaults
    assert me["ai"] == {"limit": 1000, "used": 0, "left": 1000, "day": ai_quota.today().isoformat()}


def test_deny_only_pending_accounts(app):
    boss = admin_client(app)
    uid = make_user(app, "a@vidu.vn", status="pending")
    assert boss.post(f"/api/admin/users/{uid}/deny", json={"note": "Không rõ"}, headers=ORIGIN).get_json()["user"]["status"] == "denied"
    assert boss.post(f"/api/admin/users/{uid}/deny", json={}, headers=ORIGIN).status_code == 400
    r = app.test_client().post("/api/auth/login", json={"email": "a@vidu.vn", "password": PASSWORD}, headers=ORIGIN)
    assert r.status_code == 403 and r.get_json()["code"] == "denied"


def test_wrong_password_is_locked_after_five_tries(app):
    make_user(app, "a@vidu.vn")
    c = app.test_client()
    for _ in range(auth.LOGIN_MAX_FAILS):
        assert c.post("/api/auth/login", json={"email": "a@vidu.vn", "password": "sai-mat-khau"}, headers=ORIGIN).status_code == 401
    r = c.post("/api/auth/login", json={"email": "a@vidu.vn", "password": PASSWORD}, headers=ORIGIN)
    assert r.status_code == 429 and r.get_json()["code"] == "locked"


def test_login_from_another_site_is_refused(app):
    make_user(app, "a@vidu.vn")
    r = app.test_client().post("/api/auth/login", json={"email": "a@vidu.vn", "password": PASSWORD},
                               headers={"Origin": "https://evil.vn"})
    assert r.status_code == 403


def test_last_admin_and_own_account_are_protected(app):
    boss = admin_client(app)
    with app.app_context():
        me = db.session.scalar(db.select(User).where(User.email == "admin@vidu.vn"))
        uid = me.id
    assert boss.post(f"/api/admin/users/{uid}/disable", json={}, headers=ORIGIN).status_code == 400
    assert boss.patch(f"/api/admin/users/{uid}", json={"role": "client"}, headers=ORIGIN).status_code == 400
    assert boss.delete(f"/api/admin/users/{uid}", headers=ORIGIN).status_code == 400
    other = make_user(app, "b@vidu.vn", role="admin")
    assert boss.patch(f"/api/admin/users/{other}", json={"role": "client"}, headers=ORIGIN).status_code == 200


# ---------- Quyền của client ----------

def test_client_only_uses_granted_features(app):
    make_user(app, "a@vidu.vn", perms=["page.home", "api.home"])
    c = login(app, "a@vidu.vn")
    html = c.get("/filter").get_data(as_text=True)
    assert "Chưa được cấp quyền" in html and "Bộ lọc" in html
    r = c.get("/api/filter/catalog")
    assert r.status_code == 403 and r.get_json()["permission"] == "api.filter"
    assert c.get("/api/admin/users").status_code == 403

    boss = admin_client(app)
    uid = boss.get("/api/admin/users?q=a@vidu").get_json()["users"][0]["id"]
    r = boss.put(f"/api/admin/users/{uid}/permissions", json={"grant": ["page.filter"]}, headers=ORIGIN)
    assert {"page.filter", "api.filter"} <= set(r.get_json()["user"]["permissions"])  # with_needs: cấp luôn nhóm API trang cần
    assert c.get("/filter").status_code == 200
    assert c.get("/api/filter/catalog").status_code == 200

    r = boss.put(f"/api/admin/users/{uid}/permissions", json={"grant": ["api.portfolio"]}, headers=ORIGIN)
    assert r.status_code == 400 and "Chỉ quản trị viên" in r.get_json()["error"]
    assert c.get("/quan-ly-danh-muc").status_code == 403


def test_global_switch_closes_an_item_for_every_client_but_not_admin(app):
    make_user(app, "a@vidu.vn", perms=["page.filter", "api.filter"])
    c = login(app, "a@vidu.vn")
    boss = admin_client(app)
    assert c.get("/api/filter/catalog").status_code == 200
    r = boss.put("/api/admin/catalog/api.filter", json={"enabled": False}, headers=ORIGIN)
    assert r.status_code == 200 and r.get_json()["item"]["enabled"] is False and r.get_json()["item"]["clients"] == 1
    assert c.get("/api/filter/catalog").status_code == 403
    assert boss.get("/api/filter/catalog").status_code == 200
    assert boss.put("/api/admin/catalog/khong.co", json={"enabled": False}, headers=ORIGIN).status_code == 400
    assert boss.put("/api/admin/catalog/api.portfolio", json={"default_grant": True}, headers=ORIGIN).status_code == 400


def test_indicators_and_forecast_can_be_hidden_for_one_account(app):
    """Mục hiển thị: tài khoản có từ trước vẫn thấy đủ; admin tắt ai thì chỉ người đó mất; tắt dự phóng thì đóng cả API đường AI."""
    ua = make_user(app, "a@vidu.vn", perms=["page.chart", "api.market", "api.history", "api.forecast"])
    make_user(app, "b@vidu.vn", perms=["api.forecast"])
    a, b, boss = login(app, "a@vidu.vn"), login(app, "b@vidu.vn"), admin_client(app)
    perms = lambda c: set(c.get("/api/auth/me").get_json()["permissions"])  # noqa: E731
    assert permissions.SHOWN <= perms(a)

    url = f"/api/admin/users/{ua}/permissions"
    r = boss.put(url, json={"revoke": ["show.rsi", "show.forecast"]}, headers=ORIGIN)
    assert r.status_code == 200 and not {"show.rsi", "show.forecast"} & set(r.get_json()["user"]["permissions"])
    items = {x["key"]: x for x in r.get_json()["catalog"]}
    assert (items["show.rsi"]["granted"], items["show.ma"]["granted"], items["show.rsi"]["clients"], items["show.ma"]["clients"]) == (False, True, 1, 2)
    assert not {"show.rsi", "show.forecast", "api.forecast"} & perms(a) and {"show.ma", "page.chart"} <= perms(a)
    assert a.get("/api/forecast/ai/HOSE:FPT").status_code == 403
    assert {"show.rsi", "show.forecast", "api.forecast"} <= perms(b)

    # Bật lại; lưu cả danh sách như trang Quản trị: mục hiển thị thiếu trong danh sách là tắt
    boss.put(url, json={"grant": ["show.forecast"]}, headers=ORIGIN)
    assert {"show.forecast", "api.forecast"} <= perms(a) and "show.rsi" not in perms(a)
    keep = sorted((permissions.SHOWN - {"show.macd"}) | {"page.chart"})
    r = boss.put(url, json={"set": keep, "with_needs": False}, headers=ORIGIN)
    assert r.get_json()["user"]["permissions"] == keep and perms(a) == set(keep)

    # Công tắc chung đóng với mọi người dùng, admin vẫn có; bỏ cấp sẵn thì tài khoản duyệt sau đó mới bị tắt
    boss.put("/api/admin/catalog/show.vpvr", json={"enabled": False}, headers=ORIGIN)
    assert "show.vpvr" not in perms(b) and "show.vpvr" in perms(boss)
    boss.put("/api/admin/catalog/show.psy", json={"default_grant": False}, headers=ORIGIN)
    uid = make_user(app, "c@vidu.vn", status="pending")
    r = boss.post(f"/api/admin/users/{uid}/approve", json={}, headers=ORIGIN).get_json()
    assert "show.psy" not in r["granted_defaults"] and "show.psy" not in r["user"]["permissions"] and "show.ulcer" in r["user"]["permissions"]
    assert "show.psy" in perms(b)


def test_default_grant_setting_changes_what_new_accounts_get(app):
    boss = admin_client(app)
    boss.put("/api/admin/catalog/page.news", json={"default_grant": True}, headers=ORIGIN)
    boss.put("/api/admin/catalog/page.board", json={"default_grant": False}, headers=ORIGIN)
    uid = make_user(app, "a@vidu.vn", status="pending")
    granted = boss.post(f"/api/admin/users/{uid}/approve", json={}, headers=ORIGIN).get_json()["granted_defaults"]
    assert "page.news" in granted and "page.board" not in granted
    with app.app_context():
        assert db.session.get(PermissionSetting, "page.news").default_grant is True


def put(c, path, body):
    return c.put(path, json=body, headers=ORIGIN)


def post(c, path, body=None):
    return c.post(path, json=body or {}, headers=ORIGIN)


def perms_of(app, uid):
    with app.app_context():
        return permissions.granted(uid) - permissions.SHOWN, permissions.SHOWN - permissions.granted(uid)


def test_saving_the_whole_bundle_changes_new_accounts_only(app):
    boss = admin_client(app)
    old = make_user(app, "cu@vidu.vn", perms=["page.news"])
    r = put(boss, "/api/admin/catalog", {"default_grant": ["page.home", "api.home", "show.macd"]})
    assert r.status_code == 200
    items = {x["key"]: x for x in r.get_json()["items"]}
    assert items["page.home"]["default_grant"] and not items["page.board"]["default_grant"] and not items["show.rsi"]["default_grant"]
    assert items["page.board"]["enabled"]  # chỉ lưu gói, không đụng tới đóng / mở
    new = make_user(app, "moi@vidu.vn", status="pending")
    assert post(boss, f"/api/admin/users/{new}/approve").status_code == 200
    have, hidden = perms_of(app, new)
    assert have == {"page.home", "api.home"} and hidden == permissions.SHOWN - {"show.macd"}
    assert perms_of(app, old) == ({"page.news"}, set())
    for bad in ({}, {"default_grant": ["khong.co"]}, {"default_grant": ["api.portfolio"]}, {"enabled": "page.home"}):
        assert put(boss, "/api/admin/catalog", bad).status_code == 400, bad


def test_saving_the_system_list_closes_missing_items_and_keeps_grants(app):
    boss = admin_client(app)
    make_user(app, "khach@vidu.vn", perms=["page.filter", "api.filter"])
    c = login(app, "khach@vidu.vn")
    every = [k for k in permissions.ALL_KEYS if permissions.grantable(k)]
    r = put(boss, "/api/admin/catalog", {"enabled": [k for k in every if k != "api.filter"]})
    assert [x["key"] for x in r.get_json()["items"] if not x["enabled"]] == ["api.filter"]
    assert c.get("/api/filter/catalog").status_code == 403
    with app.app_context():
        assert [s.perm for s in db.session.scalars(db.select(PermissionSetting))] == ["api.filter"]  # mục không đổi thì không ghi dòng
    put(boss, "/api/admin/catalog", {"enabled": every})
    assert c.get("/api/filter/catalog").status_code == 200


def test_apply_to_everyone_adds_or_replaces_and_can_be_undone(app):
    boss = admin_client(app)
    put(boss, "/api/admin/catalog", {"default_grant": ["page.home", "api.home", *(permissions.SHOWN - {"show.rsi"})]})
    a = make_user(app, "a@vidu.vn", perms=["page.home", "api.home", "page.news", "off:show.macd"])
    b = make_user(app, "b@vidu.vn", perms=["page.board"])
    others = [make_user(app, f"{s}@vidu.vn", status=s, perms=["page.board"]) for s in ("pending", "denied", "disabled")]
    before = {u: perms_of(app, u) for u in (a, b, *others)}
    url = "/api/admin/permissions/apply"

    # Xem trước: chỉ đếm, không ghi
    r = post(boss, url, {"source": "default", "mode": "add", "dry_run": True}).get_json()
    assert (r["total"], r["changed"], r["added_users"], r["removed_users"]) == (2, 2, 2, 0)
    assert {x["key"]: x["add"] for x in r["items"]} == {"page.home": 1, "api.home": 1, "show.macd": 1}
    r = post(boss, url, {"source": "default", "mode": "replace", "dry_run": True}).get_json()
    assert (r["added_users"], r["removed_users"]) == (2, 2)
    assert {x["key"]: x["remove"] for x in r["items"] if x["remove"]} == {"page.news": 1, "page.board": 1, "show.rsi": 2}
    assert {u: perms_of(app, u) for u in before} == before
    assert boss.get("/api/admin/catalog").get_json()["undo"] is None

    # Chỉ thêm: không ai mất gì; chỉ báo tắt riêng mà gói có thì bật lại
    r = post(boss, url, {"source": "default", "mode": "add"}).get_json()
    assert r["changed"] == 2 and r["undo"]["users"] == 2 and r["undo"]["source"] == "gói cho tài khoản mới"
    assert perms_of(app, a) == ({"page.home", "api.home", "page.news"}, set())
    assert perms_of(app, b) == ({"page.home", "api.home", "page.board"}, set())
    assert {u: perms_of(app, u) for u in others} == {u: before[u] for u in others}
    assert post(boss, url, {"source": "default", "mode": "add"}).get_json()["changed"] == 0
    assert boss.get("/api/admin/catalog").get_json()["undo"]["users"] == 2  # lần không đổi ai thì không đè bản hoàn tác

    # Hoàn tác: trả phần đã đổi, giữ mục admin sửa tay sau đó; chỉ hoàn tác được một lần
    put(boss, f"/api/admin/users/{b}/permissions", {"grant": ["page.rates"], "with_needs": False})
    r = post(boss, "/api/admin/permissions/undo").get_json()
    assert r["restored"] == 2 and r["undo"] is None
    assert perms_of(app, a) == before[a] and perms_of(app, b) == ({"page.board", "page.rates"}, set())
    assert post(boss, "/api/admin/permissions/undo").status_code == 400


def test_apply_one_account_to_the_others(app):
    boss = admin_client(app)
    src = make_user(app, "mau@vidu.vn", perms=["page.news", "api.news", "off:show.rsi"])
    dst = make_user(app, "khach@vidu.vn", perms=["page.board"])
    gone = make_user(app, "xoa@vidu.vn", perms=["page.board"])
    locked = make_user(app, "khoa@vidu.vn", status="disabled")
    c = login(app, "khach@vidu.vn")
    assert c.get("/api/news").status_code == 403
    url = "/api/admin/permissions/apply"
    r = post(boss, url, {"source": src, "mode": "replace"}).get_json()
    assert r["total"] == 2 and r["undo"]["source"] == "mau@vidu.vn"  # không tính chính tài khoản nguồn
    assert perms_of(app, dst) == perms_of(app, src) == ({"page.news", "api.news"}, {"show.rsi"})
    assert "api.news" in c.get("/api/auth/me").get_json()["permissions"]  # có hiệu lực ngay, không chờ bộ nhớ đệm
    assert boss.delete(f"/api/admin/users/{gone}", headers=ORIGIN).status_code == 200
    assert post(boss, "/api/admin/permissions/undo").get_json()["restored"] == 1  # tài khoản đã xóa thì bỏ qua
    assert perms_of(app, dst) == ({"page.board"}, set())
    with app.app_context():
        admin = db.session.scalar(db.select(User.id).where(User.role == "admin"))
    for bad in ({"source": locked}, {"source": admin}, {"source": 999}, {"source": True}, {}, {"source": "default", "mode": "xoa"}):
        assert post(boss, url, bad).status_code == 400, bad
    assert post(c, url, {"source": "default"}).status_code == 403


def test_nav_lists_only_granted_pages_and_the_account_box(app):
    make_user(app, "a@vidu.vn", perms=["page.home", "api.home", "page.news", "api.news"], name="Khách A")
    html = login(app, "a@vidu.vn").get("/").get_data(as_text=True)
    nav = html[html.index('<nav class="side-nav"'):html.index("</nav>")]
    assert 'href="/tin-tuc"' in nav and 'href="/filter"' not in nav and 'href="/quan-ly-danh-muc"' not in nav
    assert "Khách A" in nav and 'id="nav-logout"' in nav and 'href="/quan-tri"' not in nav
    assert "signal-watch.js" not in html  # không được xem Tín hiệu thì không hỏi /api/signals mỗi phút
    admin_html = admin_client(app).get("/").get_data(as_text=True)
    assert 'href="/quan-tri"' in admin_html and 'href="/quan-ly-danh-muc"' in admin_html and "signal-watch.js" in admin_html


# ---------- Token ----------

def test_oauth2_password_grant_gives_bearer_token_and_refresh_rotates(app):
    make_user(app, "a@vidu.vn", perms=["page.filter", "api.filter"])
    c = app.test_client()
    r = c.post("/api/auth/token", data={"grant_type": "password", "username": "a@vidu.vn", "password": PASSWORD})
    tok = r.get_json()
    assert r.status_code == 200 and tok["token_type"] == "bearer" and tok["expires_in"] == 900
    assert "Set-Cookie" not in r.headers  # token cho script: không ghi cookie trình duyệt
    bearer = {"Authorization": f"Bearer {tok['access_token']}"}
    assert app.test_client().get("/api/filter/catalog", headers=bearer).status_code == 200
    assert app.test_client().get("/api/filter/catalog", headers={"Authorization": "Bearer sai"}).status_code == 401
    # Bearer không cần Origin: trình duyệt không tự gắn header này nên trang khác không giả được
    assert app.test_client().put("/api/me/settings", json={"set": {"stockboard.theme": "light"}}, headers=bearer).status_code == 200

    r = c.post("/api/auth/token", data={"grant_type": "refresh_token", "refresh_token": tok["refresh_token"]})
    assert r.status_code == 200 and r.get_json()["refresh_token"] != tok["refresh_token"]
    r = c.post("/api/auth/token", data={"grant_type": "refresh_token", "refresh_token": tok["refresh_token"]})
    assert r.status_code == 400 and r.get_json()["error"] == "invalid_grant"  # refresh token cũ chỉ dùng một lần
    r = c.post("/api/auth/token", json={"grant_type": "password", "username": "a@vidu.vn", "password": "sai"})
    assert r.status_code == 400 and r.get_json()["error"] == "invalid_grant"
    assert c.post("/api/auth/token", data={"grant_type": "client_credentials"}).get_json()["error"] == "unsupported_grant_type"


def test_expired_access_cookie_is_renewed_from_refresh_cookie(app):
    make_user(app, "a@vidu.vn", perms=["page.filter", "api.filter"])
    c = login(app, "a@vidu.vn")
    c.set_cookie("sb_access", "het-han")
    r = c.get("/api/filter/catalog")
    assert r.status_code == 200
    assert any(h.startswith("sb_access=") and "het-han" not in h for h in r.headers.getlist("Set-Cookie"))


def test_tokens_are_never_signed_with_the_public_default_secret(app):
    # The default SECRET_KEY is in the public source code: a token signed with it would let anyone act as admin.
    uid = make_user(app, "boss@vidu.vn", role="admin")
    app.config.update(SECRET_KEY="dev-only-change-me", JWT_SECRET="")
    now = int(time.time())
    claims = {"sub": str(uid), "role": "admin", "ver": 0, "typ": "access", "iat": now, "exp": now + 600}
    forged = jwt.encode(claims, hashlib.sha256(b"stockboard-jwt:dev-only-change-me").digest(), algorithm="HS256")
    assert app.test_client().get("/api/admin/users", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    tok = app.test_client().post("/api/auth/token", data={"grant_type": "password", "username": "boss@vidu.vn",
                                                         "password": PASSWORD}).get_json()
    assert app.test_client().get("/api/admin/users", headers={"Authorization": f"Bearer {tok['access_token']}"}).status_code == 200


def test_disable_and_logout_everywhere_cut_existing_sessions(app):
    uid = make_user(app, "a@vidu.vn", perms=["page.filter", "api.filter"])
    c = login(app, "a@vidu.vn")
    tok = app.test_client().post("/api/auth/token", data={"grant_type": "password", "username": "a@vidu.vn",
                                                          "password": PASSWORD}).get_json()
    boss = admin_client(app)
    assert len(boss.get(f"/api/admin/users/{uid}").get_json()["sessions"]) == 2
    assert boss.post(f"/api/admin/users/{uid}/disable", json={"note": "thử"}, headers=ORIGIN).status_code == 200
    r = c.get("/api/filter/catalog")
    assert r.status_code == 401 and any(h.startswith("sb_refresh=;") for h in r.headers.getlist("Set-Cookie"))
    assert app.test_client().get("/api/auth/me", headers={"Authorization": f"Bearer {tok['access_token']}"}).status_code == 401
    r = app.test_client().post("/api/auth/login", json={"email": "a@vidu.vn", "password": PASSWORD}, headers=ORIGIN)
    assert r.status_code == 403 and r.get_json()["code"] == "disabled"


def test_logout_revokes_the_browser_session(app):
    make_user(app, "a@vidu.vn", perms=["page.filter", "api.filter"])
    c = login(app, "a@vidu.vn")
    refresh = c.get_cookie("sb_refresh").value
    assert c.post("/api/auth/logout", json={}, headers=ORIGIN).status_code == 200
    other = app.test_client()
    other.set_cookie("sb_refresh", refresh)
    assert other.get("/api/filter/catalog").status_code == 401


# ---------- CSRF ----------

def test_cookie_writes_need_the_same_origin(app):
    make_user(app, "a@vidu.vn")
    c = login(app, "a@vidu.vn")
    body = {"set": {"stockboard.theme": "light"}}
    assert c.put("/api/me/settings", json=body, headers={"Origin": "https://evil.vn"}).status_code == 403
    assert c.put("/api/me/settings", json=body).status_code == 403  # không có Origin lẫn Referer
    assert c.put("/api/me/settings", json=body, headers={"Referer": "http://localhost/bang-gia"}).status_code == 200
    assert c.put("/api/me/settings", json=body, headers=ORIGIN).status_code == 200


# ---------- Cài đặt riêng ----------

def test_settings_are_saved_per_account_and_stale_writes_are_reported(app):
    make_user(app, "a@vidu.vn")
    make_user(app, "b@vidu.vn")
    a, b = login(app, "a@vidu.vn"), login(app, "b@vidu.vn")
    r = a.put("/api/me/settings", json={"set": {"stockboard.tabs.v1": "[1]", "stockboard.drawings.v1.FPT": "{}"}, "base": 0},
              headers=ORIGIN)
    assert r.get_json() == {"version": 1, "stale": False, "saved": 2, "removed": 0}
    r = a.put("/api/me/settings", json={"remove": ["stockboard.drawings.v1.FPT"], "base": 0}, headers=ORIGIN)
    assert r.get_json()["version"] == 2 and r.get_json()["stale"] is True  # máy khác đã ghi bản 1 xen giữa
    assert a.get("/api/me/settings").get_json() == {"version": 2, "items": {"stockboard.tabs.v1": "[1]"}}
    assert b.get("/api/me/settings").get_json() == {"version": 0, "items": {}}
    for bad in ({"set": {"khac.key": "x"}}, {"set": {"stockboard.assistant.pending": "1"}}, {"set": {"stockboard.x": 5}},
                {"set": {"stockboard.x": "x" * (1024 * 1024 + 1)}}, {"remove": "stockboard.x"}):
        assert a.put("/api/me/settings", json=bad, headers=ORIGIN).status_code == 400


def test_pages_embed_the_settings_only_when_the_browser_copy_is_old(app):
    uid = make_user(app, "a@vidu.vn", perms=["page.home", "api.home"])
    c = login(app, "a@vidu.vn")
    c.put("/api/me/settings", json={"set": {"stockboard.theme": "light"}}, headers=ORIGIN)
    html = c.get("/").get_data(as_text=True)
    assert '"snapshot": {"items": {"stockboard.theme": "light"}, "version": 1}' in html and "settings-sync.js" in html
    c.set_cookie("sb_sync", f"{uid}.1")
    assert '"snapshot": null' in c.get("/").get_data(as_text=True)


# ---------- Dữ liệu riêng ----------

SPEC = {"conditions": [{"id": "rsi_range", "params": {}}]}  # như RSI của test_saved_filters.py


def test_saved_filters_are_separate_for_each_client(app):
    ua = make_user(app, "a@vidu.vn", perms=["api.filter"])
    make_user(app, "b@vidu.vn", perms=["api.filter"])
    a, b, boss = login(app, "a@vidu.vn"), login(app, "b@vidu.vn"), admin_client(app)
    r = a.post("/api/filters/saved", json={"spec": SPEC, "name": "Của A"}, headers=ORIGIN)
    assert r.status_code == 201, r.get_json()
    assert [x["name"] for x in a.get("/api/filters/saved").get_json()["items"]] == ["Của A"]
    assert os.path.isfile(os.path.join(app.instance_path, "users", f"u{ua}", "saved_filters.json"))
    assert b.get("/api/filters/saved").get_json()["items"] == []
    assert boss.get("/api/filters/saved").get_json()["items"] == []  # admin dùng bản chung (instance/saved_filters.json)
    assert a.get("/api/filters/saved").get_json()["functions"] == {}
    fid = r.get_json()["item"]["id"]
    r = a.put("/api/filters/saved/uses", json={"signals": fid}, headers=ORIGIN)
    assert r.status_code == 400 and "Chỉ quản trị viên" in r.get_json()["error"]
    boss.delete(f"/api/admin/users/{ua}", headers=ORIGIN)
    assert not os.path.exists(os.path.join(app.instance_path, "users", f"u{ua}"))


def test_assistant_chats_are_private_and_tokens_count_against_the_daily_limit(app):
    with app.app_context():
        db.session.add(Symbol(ticker="HOSE:FPT", symbol="FPT", exchange="HOSE", name="CTCP FPT", group_name="Công nghệ"))
        db.session.add(Fundamental(ticker="HOSE:FPT", roe=25.0))
        db.session.commit()
    llm = test_assistant.FakeLlm(usage={"prompt": 600, "output": 100, "total": 700})
    test_assistant.use(app, nvidia=llm)
    ua = make_user(app, "a@vidu.vn", perms=["api.assistant"])
    make_user(app, "b@vidu.vn", perms=["api.assistant"])
    a, b = login(app, "a@vidu.vn"), login(app, "b@vidu.vn")
    r = a.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": test_assistant.VIEW}, headers=ORIGIN)
    assert r.status_code == 201, r.get_json()
    chat = r.get_json()
    assert test_assistant.wait_done(a, chat["messages"][1]["id"])["status"] == "done"
    with app.app_context():
        assert db.session.get(AssistantChat, chat["id"]).user_id == ua
        row = db.session.get(AiUsage, (ua, ai_quota.today()))
        assert (row.tokens, row.requests, row.estimated) == (700, 1, 0)
    assert [c["id"] for c in a.get("/api/assistant/chats").get_json()["items"]] == [chat["id"]]
    assert b.get("/api/assistant/chats").get_json()["items"] == []
    assert b.get(f"/api/assistant/chats/{chat['id']}").status_code == 404
    assert b.post(f"/api/assistant/chats/{chat['id']}/messages", json={"content": "Hỏi ké"}, headers=ORIGIN).status_code == 404

    llm.usage = None  # mô hình không báo số token: ước tính theo số ký tự
    r = a.post(f"/api/assistant/chats/{chat['id']}/messages", json={"content": "Tiếp"}, headers=ORIGIN)
    assert test_assistant.wait_done(a, r.get_json()["messages"][1]["id"])["status"] == "done"
    with app.app_context():
        row = db.session.get(AiUsage, (ua, ai_quota.today()))
        assert row.requests == 2 and row.estimated == 1 and row.tokens > 1000
    r = a.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": test_assistant.VIEW}, headers=ORIGIN)
    assert r.status_code == 429 and "hạn mức" in r.get_json()["error"]
    assert a.get("/api/auth/me").get_json()["ai"]["left"] == 0

    boss = admin_client(app)
    usage = boss.get("/api/admin/usage?days=3").get_json()
    assert usage["rows"][0]["email"] == "a@vidu.vn" and usage["rows"][0]["requests"] == 2
    boss.patch(f"/api/admin/users/{ua}", json={"ai_token_limit": 0}, headers=ORIGIN)
    r = a.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": test_assistant.VIEW}, headers=ORIGIN)
    assert r.status_code == 429 and "chưa được dùng" in r.get_json()["error"]


def test_delete_user_removes_private_data(app):
    uid = make_user(app, "a@vidu.vn", perms=["page.home"])
    c = login(app, "a@vidu.vn")
    c.put("/api/me/settings", json={"set": {"stockboard.theme": "light"}}, headers=ORIGIN)
    with app.app_context():
        db.session.add(AssistantChat(ticker="HOSE:FPT", title="x", context="c", user_id=uid))
        db.session.commit()
    boss = admin_client(app)
    assert boss.delete(f"/api/admin/users/{uid}", headers=ORIGIN).get_json() == {"ok": True}
    with app.app_context():
        assert db.session.get(User, uid) is None
        assert db.session.scalar(db.select(db.func.count()).select_from(AssistantChat)) == 0
        assert db.session.scalar(db.select(db.func.count()).select_from(UserPermission)) == 0


# ---------- Trang Quản trị ----------

def test_admin_page_is_only_for_admins_and_the_menu_counts_pending_accounts(app):
    make_user(app, "a@vidu.vn", perms=["page.home", "api.home", "api.market", "api.history"])
    pending = make_user(app, "cho@vidu.vn", status="pending")
    client = login(app, "a@vidu.vn")
    r = client.get("/quan-tri")
    assert r.status_code == 403 and "Chỉ quản trị viên" in r.get_data(as_text=True)
    assert client.get("/api/admin/users").status_code == 403

    boss = admin_client(app)
    html = boss.get("/quan-tri").get_data(as_text=True)
    assert 'id="qt-app"' in html and "js/admin.js" in html and "css/admin.css" in html and 'href="/api/docs"' in html
    nav = html[html.index('<nav class="side-nav"'):html.index("</nav>")]
    assert 'href="/quan-tri" class="tab active"' in nav and 'id="admin-badge"' in nav and "1 tài khoản chờ duyệt" in nav

    assert boss.post(f"/api/admin/users/{pending}/approve", json={"grant_defaults": True}, headers=ORIGIN).status_code == 200
    assert 'id="admin-badge"' not in boss.get("/").get_data(as_text=True)  # hết người chờ duyệt thì không còn số


def test_admin_note_is_not_shown_to_the_account_itself(app):
    uid = make_user(app, "a@vidu.vn", perms=["page.home"])
    boss = admin_client(app)
    r = boss.patch(f"/api/admin/users/{uid}", json={"note": "Khách VIP, theo dõi thêm"}, headers=ORIGIN)
    assert r.status_code == 200 and r.get_json()["user"]["note"] == "Khách VIP, theo dõi thêm"
    me = login(app, "a@vidu.vn").get("/api/auth/me").get_json()
    assert "note" not in me["user"] and me["user"]["email"] == "a@vidu.vn"


def test_admin_pages_and_api_are_off_when_login_is_disabled(tmp_path):
    cfg = type("NoAuth", (Config,), {"DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "noauth.db"), "AUTH_ENABLED": False,
                                     "VPS_ENABLED": False, "DNSE_API_KEY": "", "DNSE_API_SECRET": ""})
    app = create_app(cfg)
    with app.app_context():
        db.create_all()
    c = app.test_client()
    # không có tài khoản nào để quản lý; để mở thì ai cũng xem được danh sách email
    assert c.get("/quan-tri").status_code == 404 and c.get("/api/admin/users").status_code == 404
    assert c.get("/api/openapi.json").status_code == 200  # tài liệu API vẫn xem được


# ---------- Swagger ----------

def test_openapi_lists_every_api_route_and_docs_are_admin_only(app):
    make_user(app, "a@vidu.vn", perms=["page.home"])
    assert login(app, "a@vidu.vn").get("/api/openapi.json").status_code == 403
    boss = admin_client(app)
    spec = boss.get("/api/openapi.json").get_json()
    api_rules = {re.sub(r"<(?:\w+:)?(\w+)>", r"{\1}", r.rule) for r in app.url_map.iter_rules() if r.rule.startswith("/api/")}
    assert api_rules <= set(spec["paths"])
    op = spec["paths"]["/api/admin/users/{uid}/permissions"]["put"]
    assert op["requestBody"]["content"]["application/json"]["example"]["grant"] and op["parameters"][0]["schema"]["type"] == "integer"
    assert spec["paths"]["/api/auth/token"]["post"]["security"] == []
    assert spec["components"]["securitySchemes"]["oauth2"]["flows"]["password"]["tokenUrl"] == "/api/auth/token"
    news = spec["paths"]["/api/news"]["get"]
    assert news["tags"] == ["Nhóm API: Tin tức (api.news)"] and "api.news" in news["description"]
    # Swagger already shows method and path, so the summary keeps only the first sentence after "GET /api/... — ".
    assert news["summary"] == "Tin tổng hợp các báo (trang /tin-tuc)."
    assert spec["paths"]["/api/quotes"]["get"]["summary"].startswith("Ví dụ: /api/quotes?symbols=")
    tags = [t["name"] for t in spec["tags"]]
    assert tags[:3] == ["Đăng nhập, tài khoản của tôi", "Quản trị: tài khoản, quyền",
                        "Nhóm API: Giá, bảng giá, tìm mã, giá realtime (api.market)"] and tags[-1] == "Tài liệu API"
    assert {t for ops in spec["paths"].values() for op in ops.values() for t in op["tags"]} == set(tags)
    html = boss.get("/api/docs").get_data(as_text=True)
    assert 'integrity="sha384-' in html and "swagger-ui-dist@" in html


# ---------- Google ----------

class FakeGoogle(GoogleOAuth):
    def __init__(self, info):
        super().__init__("client-id", "client-secret")
        self.info, self.calls = info, []

    def user_from_code(self, code, redirect_uri, verifier):
        self.calls.append((code, redirect_uri, verifier))
        return self.info


def google_round(app, info, next_url="/bang-gia"):
    google = app.extensions["google"] = FakeGoogle(info)
    c = app.test_client()
    r = c.get(f"/auth/google?next={next_url}")
    assert r.status_code == 302 and r.headers["Location"].startswith(AUTH_URL)
    query = parse_qs(urlparse(r.headers["Location"]).query)
    assert query["code_challenge_method"] == ["S256"] and query["redirect_uri"] == ["http://localhost/auth/google/callback"]
    return c, google, query["state"][0]


def test_google_sign_up_waits_for_approval(app):
    c, google, state = google_round(app, {"sub": "g-1", "email": "Moi@Gmail.com", "email_verified": True, "name": "Người Mới"})
    assert c.get("/auth/google/callback?code=abc&state=sai").status_code == 400
    c, google, state = google_round(app, {"sub": "g-1", "email": "Moi@Gmail.com", "email_verified": True, "name": "Người Mới"})
    r = c.get(f"/auth/google/callback?code=abc&state={state}")
    assert r.status_code == 403 and "chờ quản trị viên duyệt" in r.get_data(as_text=True)
    assert google.calls[0][0] == "abc"
    with app.app_context():
        user = db.session.scalar(db.select(User).where(User.email == "moi@gmail.com"))
        assert (user.status, user.google_sub, user.password_hash) == ("pending", "g-1", None)


def test_google_admin_email_signs_in_at_once_and_returns_to_next(app):
    app.config["ADMIN_EMAILS"] = {"sep@gmail.com"}
    c, _, state = google_round(app, {"sub": "g-9", "email": "sep@gmail.com", "email_verified": True, "name": "Sếp"})
    r = c.get(f"/auth/google/callback?code=abc&state={state}")
    assert r.status_code == 302 and r.headers["Location"] == "/bang-gia"
    assert c.get("/api/auth/me").get_json()["user"]["role"] == "admin"


def test_google_links_an_existing_password_account_with_the_same_verified_email(app):
    make_user(app, "a@gmail.com", perms=["page.home"])
    c, _, state = google_round(app, {"sub": "g-2", "email": "a@gmail.com", "email_verified": True})
    assert c.get(f"/auth/google/callback?code=x&state={state}").status_code == 302
    c, _, state = google_round(app, {"sub": "g-3", "email": "b@gmail.com", "email_verified": False})
    assert c.get(f"/auth/google/callback?code=x&state={state}").status_code == 403


def google_login(app, sub, email):
    c, _, state = google_round(app, {"sub": sub, "email": email, "email_verified": True})
    return c, c.get(f"/auth/google/callback?code=x&state={state}")


def try_password(app, email, password=PASSWORD):
    r = app.test_client().post("/api/auth/login", json={"email": email, "password": password}, headers=ORIGIN)
    return r.status_code, r.get_json().get("code")


def test_google_admin_does_not_inherit_a_password_registered_by_someone_else(app):
    """Kẻ lạ đăng ký trước bằng email admin: chủ thật vào bằng Google thành admin thì mật khẩu của kẻ lạ phải hết dùng được."""
    r = app.test_client().post("/api/auth/register", json={"email": "sep@gmail.com", "password": PASSWORD}, headers=ORIGIN)
    assert r.status_code in (200, 201)
    app.config["ADMIN_EMAILS"] = {"sep@gmail.com"}
    c, r = google_login(app, "g-9", "sep@gmail.com")
    assert r.status_code == 302 and c.get("/api/auth/me").get_json()["user"]["role"] == "admin"
    assert try_password(app, "sep@gmail.com") == (401, "google")


def test_first_google_link_drops_a_self_registered_password_and_its_sessions(app):
    make_user(app, "a@gmail.com", perms=["page.home"], approved_by=1)  # admin duyệt nhầm tài khoản kẻ lạ đăng ký hộ
    stranger = login(app, "a@gmail.com")
    assert stranger.get("/api/auth/me").status_code == 200
    owner, r = google_login(app, "g-2", "a@gmail.com")
    assert r.status_code == 302 and owner.get("/api/auth/me").status_code == 200
    assert stranger.get("/api/auth/me").status_code == 401
    assert try_password(app, "a@gmail.com") == (401, "google")
    again, r = google_login(app, "g-2", "a@gmail.com")  # lần sau không phải gắn mới: phiên đang mở của chủ thật giữ nguyên
    assert r.status_code == 302 and owner.get("/api/auth/me").status_code == 200


def test_google_link_keeps_the_password_set_by_the_create_admin_command(app):
    result = app.test_cli_runner().invoke(args=["create-admin", "sep@gmail.com", "--password", PASSWORD])
    assert result.exit_code == 0, result.output
    before = login(app, "sep@gmail.com")
    _, r = google_login(app, "g-5", "sep@gmail.com")
    assert r.status_code == 302 and before.get("/api/auth/me").status_code == 200
    assert try_password(app, "sep@gmail.com")[0] == 200


# ---------- CLI ----------

def test_create_admin_command_claims_chats_from_before_accounts(app):
    with app.app_context():
        db.session.add(AssistantChat(ticker="HOSE:FPT", title="cũ", context="c"))
        db.session.commit()
    result = app.test_cli_runner().invoke(args=["create-admin", "Sep@ViDu.vn", "--password", PASSWORD, "--name", "Sếp"])
    assert result.exit_code == 0, result.output
    assert "Đã gán 1 chat" in result.output
    with app.app_context():
        user = db.session.scalar(db.select(User).where(User.email == "sep@vidu.vn"))
        assert (user.role, user.status, user.name) == ("admin", "active", "Sếp")
        assert db.session.scalar(db.select(AssistantChat.user_id)) == user.id
    assert login(app, "sep@vidu.vn").get("/api/admin/users").status_code == 200
    bad = app.test_cli_runner().invoke(args=["create-admin", "khong-phai-email", "--password", PASSWORD])
    assert bad.exit_code != 0 and "Email không hợp lệ" in bad.output


def test_create_admin_does_not_promote_a_stranger_who_registered_first(app):
    make_user(app, "sep@gmail.com", perms=["page.home"], approved_by=1)
    stranger = login(app, "sep@gmail.com")
    run = app.test_cli_runner().invoke
    assert run(args=["create-admin", "sep@gmail.com", "--google-only"]).exit_code == 0
    assert stranger.get("/api/auth/me").status_code == 401
    assert try_password(app, "sep@gmail.com") == (401, "google")
    # đặt mật khẩu bằng lệnh rồi mới gắn Google: mật khẩu do người giữ máy chủ đặt thì giữ
    assert run(args=["create-admin", "sep@gmail.com", "--password", "MatKhauMoi-456"]).exit_code == 0
    assert google_login(app, "g-7", "sep@gmail.com")[1].status_code == 302
    assert try_password(app, "sep@gmail.com", "MatKhauMoi-456")[0] == 200
    # đã là admin thì --google-only chỉ mở khóa, không xóa mật khẩu đang dùng
    assert run(args=["create-admin", "sep@gmail.com", "--google-only"]).exit_code == 0
    assert try_password(app, "sep@gmail.com", "MatKhauMoi-456")[0] == 200


def test_no_class_or_id_looks_like_an_advert():
    """Tiện ích chặn quảng cáo (EasyList) ẩn .ad-top, .ad-tabs, .ad-panel, #ad-bar...: trang Quản trị từng trống trơn vì vậy."""
    root = Path(__file__).resolve().parents[1] / "app"
    files = [*root.glob("templates/**/*.html"), *root.glob("static/js/**/*.js"), *root.glob("static/css/**/*.css")]
    assert files
    advert = re.compile(r"""(?<=[.#"'` ])(?:ads?|advert|banner|sponsor)-[a-z][\w-]*|class="ads?["\s]""")
    found = {f"{f.name}: {m}" for f in files for m in advert.findall(f.read_text(encoding="utf-8"))}
    assert not found
