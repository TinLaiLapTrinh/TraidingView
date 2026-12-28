"""Kiểm tra đăng nhập và quyền ở mọi yêu cầu (người dùng chốt 28/12/2026: chưa đăng nhập thì chỉ vào được trang Đăng nhập, Đăng ký).

install(app) gắn before_request, after_request, context_processor. AUTH_ENABLED=0 thì không chặn gì: app chạy như trước.

Ở mỗi yêu cầu:
1. Tìm tài khoản: header `Authorization: Bearer` (script, Swagger) hoặc cookie sb_access. Access token hết hạn mà cookie sb_refresh
   còn hạn thì cấp access token mới ngay trong yêu cầu đó (after_request ghi cookie): người dùng không thấy gì, kể cả với luồng
   SSE (EventSource không gửi được header, chỉ có cookie).
2. Endpoint công khai (services/permissions.PUBLIC): cho qua.
3. Chưa đăng nhập: trang -> chuyển tới /dang-nhap?next=<trang đang mở>; API -> 401 JSON.
4. Đăng nhập bằng cookie mà gửi POST, PUT, PATCH, DELETE: Origin (hoặc Referer) phải trùng máy chủ, chặn trang khác gửi thay
   (CSRF); cookie còn đặt SameSite=Lax. Bearer không cần kiểm: trình duyệt không tự gắn header Authorization.
5. Quyền: admin qua hết; client cần mục của endpoint (permissions.key_for) được cấp và đang mở, không thì 403.

Luồng SSE chỉ được kiểm lúc mở: admin khóa tài khoản thì luồng đang mở chạy tới khi trình duyệt nối lại.
"""

from urllib.parse import urlparse

from flask import current_app, g, jsonify, redirect, render_template, request, url_for
from sqlalchemy import inspect
from sqlalchemy.exc import OperationalError, ProgrammingError

from .. import db
from ..services import auth, permissions, user_settings

ACCESS_COOKIE = "sb_access"
REFRESH_COOKIE = "sb_refresh"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
SETUP_HINT = ("Chưa có bảng tài khoản trong database: chạy `flask --app run.py db upgrade`, rồi tạo admin bằng "
              "`flask --app run.py create-admin email@cua.ban`.")


def install(app):
    if not app.config.get("AUTH_ENABLED"):
        app.context_processor(lambda: {"current_user": None, "nav_allowed": lambda endpoint: True, "boot": None, "pending_users": 0})
        return
    app.before_request(_guard)
    app.after_request(_write_cookies)
    app.context_processor(_context)


# ---------- Ai đang gọi ----------

def enabled():
    return bool(current_app.config.get("AUTH_ENABLED"))


def current_user():
    """Tài khoản của yêu cầu này; None khi tắt đăng nhập (AUTH_ENABLED=0) hoặc chưa đăng nhập."""
    return g.get("user") if enabled() else None


def owner_id():
    """id chủ dữ liệu riêng (chat AI, bộ lọc...): None khi tắt đăng nhập, mọi thứ dùng chung như trước."""
    user = current_user()
    return user.id if user is not None else None


def is_admin():
    """Tắt đăng nhập thì coi như admin (một người dùng, toàn quyền như trước)."""
    user = current_user()
    return not enabled() or (user is not None and user.role == "admin")


def ready():
    """Database đã có bảng tài khoản chưa (chưa chạy db upgrade thì trang Đăng nhập hiện hướng dẫn)."""
    try:
        return inspect(db.engine).has_table("users")
    except (OperationalError, ProgrammingError):
        return False


def _identify():
    """(user, cách đăng nhập "bearer" | "cookie" | None)."""
    header = request.headers.get("Authorization", "")
    if header[:7].lower() == "bearer ":
        claims = auth.read_access(header[7:].strip())
        return (auth.user_of(claims) if claims else None), "bearer"
    token = request.cookies.get(ACCESS_COOKIE)
    if token:
        claims = auth.read_access(token)
        user = auth.user_of(claims) if claims else None
        if user is not None:
            return user, "cookie"
    raw = request.cookies.get(REFRESH_COOKIE)
    if raw:
        user = auth.refresh_user(raw)
        if user is not None:
            g.new_access = auth.issue_access(user)[0]
            return user, "cookie"
    if token or raw:
        g.clear_auth = True  # cookie cũ không dùng được nữa: xóa đi, khỏi tra database ở mọi yêu cầu sau
    return None, None


def _guard():
    g.user, g.via = None, None
    endpoint = request.endpoint
    key = permissions.key_for(endpoint)
    try:
        g.user, g.via = _identify()
    except (OperationalError, ProgrammingError):  # chưa có bảng users (chưa db upgrade) hoặc mất kết nối database
        db.session.rollback()
        if key == "public":
            return None
        if _wants_json():
            return jsonify(error=SETUP_HINT), 503
        return redirect(url_for("auth.login_page"))
    if key == "public" or endpoint is None:  # endpoint None: 404, 405 để Flask trả như thường
        return None
    user = g.user
    if user is None:
        return _unauthenticated()
    if g.via == "cookie" and request.method not in SAFE_METHODS and not same_origin():
        return jsonify(error="Yêu cầu gửi từ trang khác bị chặn: Origin không khớp máy chủ"), 403
    if key == "self" or user.role == "admin":
        return None
    if key == "admin" or not permissions.can(user, key):
        return _forbidden(key)
    return None


def same_origin():
    origin = request.headers.get("Origin") or request.headers.get("Referer")
    return bool(origin) and urlparse(origin).netloc == request.host


def _wants_json():
    return request.path.startswith("/api/")


def _unauthenticated():
    if _wants_json() or request.method not in SAFE_METHODS:
        resp = jsonify(error="Cần đăng nhập", login_required=True)
        resp.status_code = 401
        resp.headers["WWW-Authenticate"] = 'Bearer realm="stockboard"'
        return resp
    return redirect(url_for("auth.login_page", next=request.full_path.rstrip("?")))


def _forbidden(key):
    if key == "admin":
        msg = "Chỉ quản trị viên dùng được mục này"
    elif key is None:
        msg = "Mục này chưa mở cho tài khoản client"
    else:
        entry = permissions.BY_KEY.get(key, {})
        msg = (f"{permissions.label(key)}: chỉ quản trị viên dùng" if not entry.get("grantable", True)
               else f"Tài khoản chưa được cấp quyền: {permissions.label(key)}. Liên hệ quản trị viên để mở.")
    if _wants_json():
        return jsonify(error=msg, permission=key), 403
    return render_template("forbidden.html", message=msg, permission=key), 403


# ---------- Cookie ----------

def _secure():
    value = str(current_app.config.get("AUTH_COOKIE_SECURE") or "").lower()
    if value in ("1", "true"):
        return True
    if value in ("0", "false"):
        return False
    return request.is_secure


def set_auth_cookies(resp, access=None, refresh=None):
    cfg, secure = current_app.config, _secure()
    if access:
        resp.set_cookie(ACCESS_COOKIE, access, max_age=int(cfg["ACCESS_TOKEN_TTL"]), httponly=True, samesite="Lax",
                        secure=secure, path="/")
    if refresh:
        resp.set_cookie(REFRESH_COOKIE, refresh, max_age=int(cfg["REFRESH_TOKEN_TTL"]), httponly=True, samesite="Lax",
                        secure=secure, path="/")


def clear_auth_cookies(resp):
    for name in (ACCESS_COOKIE, REFRESH_COOKIE):
        resp.delete_cookie(name, path="/", httponly=True, samesite="Lax", secure=_secure())
    resp.delete_cookie(user_settings.COOKIE, path="/", samesite="Lax")


def _write_cookies(resp):
    if g.get("clear_auth"):
        clear_auth_cookies(resp)
    elif g.get("new_access"):
        set_auth_cookies(resp, access=g.new_access)
    return resp


# ---------- Dữ liệu cho template ----------

def boot_data(user):
    """window.STOCKBOARD_USER và bản cài đặt cho js/settings-sync.js. Trình duyệt đã có bản mới nhất (cookie sb_sync khớp) thì
    không kèm bản cài đặt, trang nhẹ như cũ."""
    snap = None if user_settings.current(user, request.cookies.get(user_settings.COOKIE)) else user_settings.snapshot(user)
    return {
        "user": {"id": user.id, "email": user.email, "name": user.name, "role": user.role, "role_name": auth.ROLES.get(user.role)},
        "perms": permissions.user_view(user),
        "sync": {"version": user.settings_version or 0, "snapshot": snap},
    }


def _context():
    user = g.get("user")
    if user is None:
        return {"current_user": None, "nav_allowed": lambda endpoint: False, "boot": None, "pending_users": 0}
    allowed = permissions.allowed_keys(user)

    def nav_allowed(endpoint):
        return user.role == "admin" or permissions.key_for(endpoint) in allowed

    # Số tài khoản chờ duyệt, hiện trên mục Quản trị của admin: người đăng ký không báo được cho admin bằng cách nào khác
    pending = auth.pending_count() if user.role == "admin" else 0
    return {"current_user": user, "nav_allowed": nav_allowed, "boot": boot_data(user), "pending_users": pending}
