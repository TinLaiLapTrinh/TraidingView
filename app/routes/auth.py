"""Đăng nhập, đăng ký, Google, thông tin và cài đặt của chính mình (người dùng chốt 28/12/2026). Logic ở services/auth.py.

Trang: /dang-nhap, /dang-ky (chỉ hai trang này mở khi chưa đăng nhập). Trình duyệt đăng nhập qua POST /api/auth/login: server ghi
cookie HttpOnly sb_access + sb_refresh. Script, Swagger xin token kiểu OAuth2 ở POST /api/auth/token rồi gửi
`Authorization: Bearer <access_token>`. Đăng nhập Google: /auth/google -> Google -> /auth/google/callback -> trang `next`.
"""

from flask import Blueprint, current_app, g, jsonify, redirect, render_template, request, session, url_for

from ..services import ai_quota, auth, permissions, user_settings
from ..services.google_oauth import GoogleError
from . import guard

bp = Blueprint("auth", __name__)

FLOW_KEY = "google_flow"  # state, code_verifier, next của lượt đăng nhập Google đang dở (cookie phiên đã ký của Flask)
BLOCKED_NEXT = ("/api/", "/auth/", "/static/", "/dang-nhap", "/dang-ky")


def safe_next(value):
    """Đường dẫn trong chính trang này để quay về sau khi đăng nhập; None nếu không an toàn (chặn chuyển sang trang khác)."""
    if not isinstance(value, str) or not value.startswith("/") or value.startswith(("//", "/\\")):
        return None
    if any(c in value for c in "\r\n\t") or value.startswith(BLOCKED_NEXT):
        return None
    return value


def _next():
    return safe_next(request.args.get("next")) or "/"


def _client_ip():
    return request.remote_addr or ""


def _google():
    return current_app.extensions["google"]


def _redirect_uri():
    return current_app.config.get("GOOGLE_REDIRECT_URI") or url_for("auth.google_callback", _external=True)


def _page(mode, error=None, notice=None, status=200, next_url=None):
    return render_template(
        "login.html", mode=mode, next=next_url or _next(), google=_google().enabled, error=error, notice=notice,
        setup=None if guard.ready() else guard.SETUP_HINT,
    ), status


def _login_response(user, next_url):
    """Đăng nhập xong: ghi hai cookie, trả tài khoản và trang sẽ mở."""
    access, _ = auth.issue_access(user)
    refresh = auth.issue_refresh(user, request.headers.get("User-Agent"), _client_ip())
    resp = jsonify(user=auth.user_dict(user), next=next_url)
    guard.set_auth_cookies(resp, access, refresh)
    return resp


def _body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Dữ liệu gửi lên phải là JSON object")
    return data


def _from_this_site():
    """Chặn trang khác đăng nhập hộ vào tài khoản của kẻ xấu (login CSRF): trình duyệt luôn gửi Origin với POST."""
    origin = request.headers.get("Origin")
    return origin is None or guard.same_origin()


# ---------- Trang ----------

@bp.get("/dang-nhap")
def login_page():
    if guard.current_user() is not None:
        return redirect(_next())
    return _page("login", error=request.args.get("error"))


@bp.get("/dang-ky")
def register_page():
    if guard.current_user() is not None:
        return redirect(_next())
    return _page("register")


# ---------- API đăng nhập ----------

@bp.post("/api/auth/login")
def api_login():
    """POST /api/auth/login {"email": "...", "password": "...", "next": "/bang-gia"} — đăng nhập trình duyệt: ghi cookie
    HttpOnly sb_access (15 phút) và sb_refresh (7 ngày). Sai: 401; tài khoản chờ duyệt, bị từ chối, bị khóa: 403; sai quá nhiều: 429."""
    if not _from_this_site():
        return jsonify(error="Yêu cầu gửi từ trang khác bị chặn"), 403
    body = _body()
    user = auth.authenticate(body.get("email"), body.get("password"), ip=_client_ip())
    return _login_response(user, safe_next(body.get("next")) or "/")


@bp.post("/api/auth/register")
def api_register():
    """POST /api/auth/register {"email": "...", "password": "...", "name": "..."} — đăng ký tài khoản client. Tài khoản chờ
    admin duyệt, chưa đăng nhập được ngay."""
    if not _from_this_site():
        return jsonify(error="Yêu cầu gửi từ trang khác bị chặn"), 403
    body = _body()
    user = auth.register(body.get("email"), body.get("password"), body.get("name"))
    return jsonify(user=auth.user_dict(user), message="Đã đăng ký. Tài khoản đang chờ quản trị viên duyệt, duyệt xong là đăng nhập được."), 201


def _oauth_error(code, description, status=400):
    """Lỗi theo chuẩn OAuth2 (RFC 6749 mục 5.2): thư viện OAuth đọc trường error; error_description là câu tiếng Việt."""
    resp = jsonify(error=code, error_description=description)
    resp.status_code = status
    resp.headers["Cache-Control"] = "no-store"
    return resp


@bp.post("/api/auth/token")
def api_token():
    """POST /api/auth/token — cấp token kiểu OAuth2 cho script, Swagger (form hoặc JSON).

    grant_type=password&username=<email>&password=...  |  grant_type=refresh_token&refresh_token=...
    Trả {access_token, token_type: "bearer", expires_in, refresh_token}; gửi tiếp `Authorization: Bearer <access_token>`.
    Refresh token dùng một lần: đổi xong thì token cũ bị thu hồi, lưu token mới. Lỗi dạng OAuth2: {error, error_description}."""
    data = request.form if request.form else (request.get_json(silent=True) or {})
    if not isinstance(data, dict) and not hasattr(data, "get"):
        return _oauth_error("invalid_request", "Gửi form hoặc JSON")
    grant = data.get("grant_type")
    try:
        if grant == "password":
            user = auth.authenticate(data.get("username"), data.get("password"), ip=_client_ip())
            refresh = auth.issue_refresh(user, request.headers.get("User-Agent"), _client_ip())
        elif grant == "refresh_token":
            user, refresh = auth.rotate_refresh(data.get("refresh_token"), request.headers.get("User-Agent"), _client_ip())
        else:
            return _oauth_error("unsupported_grant_type", "grant_type phải là password hoặc refresh_token")
    except auth.AuthError as exc:
        return _oauth_error("invalid_grant", str(exc), 429 if exc.status == 429 else 400)
    access, ttl = auth.issue_access(user)
    resp = jsonify(access_token=access, token_type="bearer", expires_in=ttl, refresh_token=refresh)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@bp.post("/api/auth/logout")
def api_logout():
    """POST /api/auth/logout — thu hồi phiên (cookie sb_refresh, hoặc {"refresh_token": "..."} của script), xóa cookie.
    {"everywhere": true}: đăng xuất mọi nơi (mọi phiên, mọi access token của tài khoản)."""
    body = request.get_json(silent=True) or {}
    raw = request.cookies.get(guard.REFRESH_COOKIE) or (body.get("refresh_token") if isinstance(body, dict) else None)
    if isinstance(body, dict) and body.get("everywhere"):
        user = g.get("user") or (auth.refresh_user(raw) if raw else None)
        if user is not None:
            auth.revoke_all(user)
    elif raw:
        auth.revoke_refresh(raw)
    resp = jsonify(ok=True)
    guard.clear_auth_cookies(resp)
    return resp


@bp.get("/api/auth/me")
def api_me():
    """GET /api/auth/me — tài khoản đang đăng nhập, các mục được dùng (permissions), hạn mức trợ lý AI hôm nay."""
    user = g.user
    mine = {k: v for k, v in auth.user_dict(user).items() if k != "note"}  # ghi chú (lý do khóa...) chỉ quản trị viên xem
    return jsonify(user=mine, permissions=permissions.user_view(user), ai=ai_quota.summary(user, current_app.config["AI_TOKEN_LIMIT"]))


# ---------- Cài đặt riêng (js/settings-sync.js) ----------

@bp.get("/api/me/settings")
def settings_get():
    """GET /api/me/settings — mọi cài đặt giao diện đã lưu của tài khoản: {version, items: {khóa localStorage: chuỗi}}."""
    return jsonify(user_settings.snapshot(g.user))


@bp.put("/api/me/settings")
def settings_put():
    """PUT /api/me/settings {"set": {"stockboard.tabs.v1": "..."}, "remove": ["stockboard.drawings.v1.FPT"], "base": 12} —
    lưu thay đổi cài đặt. base: version trình duyệt đang có; trả stale true nếu máy khác vừa ghi (trang nạp lại bản đầy đủ)."""
    body = _body()
    return jsonify(user_settings.save(g.user, body.get("set"), body.get("remove"), body.get("base")))


# ---------- Google ----------

@bp.get("/auth/google")
def google_start():
    """Chuyển sang trang chọn tài khoản Google. ?next=/trang-se-mo-sau-khi-dang-nhap"""
    google = _google()
    if not google.enabled:
        return _page("login", error="Chưa cấu hình đăng nhập Google (GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET trong .env)", status=503)
    flow = google.new_flow()
    session[FLOW_KEY] = {**flow, "next": _next()}
    return redirect(google.authorize_url(_redirect_uri(), flow["state"], flow["verifier"]))


@bp.get("/auth/google/callback")
def google_callback():
    """Google gọi lại sau khi người dùng chọn tài khoản: ?code=...&state=... (hoặc ?error=access_denied)."""
    flow = session.pop(FLOW_KEY, None)
    next_url = safe_next((flow or {}).get("next")) or "/"
    if request.args.get("error"):
        return _page("login", error="Đã hủy đăng nhập Google", next_url=next_url)
    if not flow or not request.args.get("state") or request.args.get("state") != flow.get("state"):
        return _page("login", error="Phiên đăng nhập Google không khớp hoặc đã hết hạn: bấm lại nút Google", status=400,
                     next_url=next_url)
    try:
        info = _google().user_from_code(request.args.get("code", ""), _redirect_uri(), flow["verifier"])
        user = auth.google_user(info, current_app.config.get("ADMIN_EMAILS") or ())
    except GoogleError as exc:
        return _page("login", error=str(exc), status=502, next_url=next_url)
    except auth.AuthError as exc:
        if exc.code == "pending":
            return _page("login", notice=str(exc), status=403, next_url=next_url)
        return _page("login", error=str(exc), status=exc.status, next_url=next_url)
    access, _ = auth.issue_access(user)
    refresh = auth.issue_refresh(user, request.headers.get("User-Agent"), _client_ip())
    resp = redirect(next_url)
    guard.set_auth_cookies(resp, access, refresh)
    return resp
