"""Trang Quản lý danh mục (trang quản trị, thiết kế người dùng chốt 26/12/2026): trang và API JSON.

Tách khỏi routes/api.py vì phần này có nhiều API riêng. Cùng quy ước: route chỉ kiểm tra tham số rồi gọi service
(services/clients.py), tham số sai thì ValueError (400), lỗi dạng {"error": "..."}.

- Đăng nhập tùy chọn: đặt PORTFOLIO_PASSWORD trong .env thì mọi API dữ liệu khách cần đăng nhập (một người dùng); chưa đặt thì
  không hỏi (người dùng chọn 25/12/2026).
- Chống gửi yêu cầu giả từ trang khác: API thay đổi dữ liệu chỉ nhận JSON, cookie phiên SameSite=Lax, Origin phải trùng máy chủ.
- SECRET_KEY còn mặc định thì tạo khóa ngẫu nhiên trong bộ nhớ (không ghi ra file): khởi động lại server là phải đăng nhập lại.
"""

import hmac
import secrets
import threading
import time
from functools import wraps
from urllib.parse import urlparse

from flask import Blueprint, current_app, jsonify, render_template, request, session

from ..services import clients
from ..services import portfolio_rules as R

bp = Blueprint("portfolio", __name__)

DEFAULT_SECRET = "dev-only-change-me"  # giá trị mặc định của SECRET_KEY trong config.py
SESSION_KEY = "portfolio_login_at"
_fails, _fails_lock = [], threading.Lock()  # thời điểm đăng nhập sai gần đây (bộ nhớ tiến trình)


@bp.record_once
def _setup(state):
    app = state.app
    if app.config.get("SECRET_KEY") in (None, "", DEFAULT_SECRET):
        app.config["SECRET_KEY"] = secrets.token_hex(32)
    if not app.config.get("SESSION_COOKIE_SAMESITE"):
        app.config["SESSION_COOKIE_SAMESITE"] = "Lax"


@bp.get("/quan-ly-danh-muc")
def page():
    return render_template("portfolio.html")


# ---------- Đăng nhập ----------

def _password():
    return current_app.config.get("PORTFOLIO_PASSWORD") or ""


def _logged_in():
    at = session.get(SESSION_KEY)
    return isinstance(at, (int, float)) and 0 <= time.time() - at < R.LOGIN_HOURS * 3600


def _same_origin():
    origin = request.headers.get("Origin")
    return not origin or urlparse(origin).netloc == request.host


def _session_info():
    return {"mode": "password" if _password() else "open", "logged_in": _logged_in() if _password() else False,
            "login_hours": R.LOGIN_HOURS,
            # Danh mục lựa chọn cho giao diện, dạng danh sách để giữ thứ tự (JSON của Flask sắp khóa dict theo bảng chữ cái).
            "rules": {"levels": [list(x) for x in R.LEVELS], "task_statuses": [list(x) for x in R.TASK_STATUSES],
                      "supports": [list(x) for x in R.SUPPORTS]}}


@bp.get("/api/portfolio/session")
def portfolio_session():
    return jsonify(_session_info())


@bp.post("/api/portfolio/login")
def portfolio_login():
    if not request.is_json or not _same_origin():
        return jsonify(error="Cần gửi JSON từ chính trang này"), 415
    password = _password()
    if not password:
        return jsonify(error="Chưa đặt PORTFOLIO_PASSWORD trong .env: không cần đăng nhập"), 400
    now = time.time()
    with _fails_lock:
        _fails[:] = [t for t in _fails if now - t < R.LOGIN_LOCK_MINUTES * 60]
        if len(_fails) >= R.LOGIN_MAX_FAILS:
            return jsonify(error=f"Sai quá {R.LOGIN_MAX_FAILS} lần: thử lại sau {R.LOGIN_LOCK_MINUTES} phút"), 429
    given = str((request.get_json(silent=True) or {}).get("password") or "")
    if not hmac.compare_digest(given.encode("utf-8"), password.encode("utf-8")):
        with _fails_lock:
            _fails.append(now)
        return jsonify(error="Sai mật khẩu"), 401
    session.clear()
    session[SESSION_KEY] = now
    return jsonify(_session_info())


@bp.post("/api/portfolio/logout")
def portfolio_logout():
    session.pop(SESSION_KEY, None)
    return jsonify(_session_info())


def admin_api(fn):
    """Bắt buộc đăng nhập (khi đã đặt mật khẩu); API thay đổi dữ liệu chỉ nhận JSON cùng nguồn."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if request.method != "GET" and (not request.is_json or not _same_origin()):
            return jsonify(error="Cần gửi JSON (Content-Type: application/json) từ chính trang này"), 415
        if _password() and not _logged_in():
            return jsonify(error="Cần đăng nhập", login_required=True), 401
        return fn(*args, **kwargs)
    return wrapper


def _body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Dữ liệu gửi lên phải là JSON object")
    return data


def _not_found(what):
    return jsonify(error=f"Không tìm thấy {what}"), 404


# ---------- Bảng tổng ----------

@bp.get("/api/portfolio/board")
@admin_api
def portfolio_board():
    """Khách và mã từng khách, bảng tổng hợp (mỗi mã một dòng), tín hiệu chi tiết từng mã (signals), data_date (phiên nến mới
    nhất). Không ghi gì vào database."""
    return jsonify(clients.board())


# ---------- Khách ----------

@bp.post("/api/clients")
@admin_api
def client_create():
    """{"code": "KH001", "note"}."""
    return jsonify(clients.client_public(clients.create_client(_body()))), 201


@bp.patch("/api/clients/<int:cid>")
@admin_api
def client_update(cid):
    c = clients.get_client(cid)
    if c is None:
        return _not_found("khách")
    return jsonify(clients.client_public(clients.update_client(c, _body())))


@bp.delete("/api/clients/<int:cid>")
@admin_api
def client_delete(cid):
    """Xóa khách cùng mọi mã và việc gắn với khách. Gửi {"confirm": "<mã khách>"} để xác nhận."""
    c = clients.get_client(cid)
    if c is None:
        return _not_found("khách")
    code = c.code
    removed = clients.delete_client(c, _body().get("confirm"))
    return jsonify(deleted=code, **removed)


@bp.post("/api/clients/<int:cid>/positions")
@admin_api
def position_create(cid):
    """{"symbol", "qty", "avg_cost", "stop_loss", "take_profit" (đồng), "note"}; chỉ symbol bắt buộc."""
    c = clients.get_client(cid)
    if c is None:
        return _not_found("khách")
    return jsonify(clients.position_fields(clients.add_position(c, _body()))), 201


@bp.patch("/api/client-positions/<int:pid>")
@admin_api
def position_update(pid):
    """Gửi trường nào sửa trường đó; để trống (null, "") là xóa giá trị."""
    p = clients.get_position(pid)
    if p is None:
        return _not_found("mã của khách")
    return jsonify(clients.position_fields(clients.update_position(p, _body())))


@bp.delete("/api/client-positions/<int:pid>")
@admin_api
def position_delete(pid):
    p = clients.get_position(pid)
    if p is None:
        return _not_found("mã của khách")
    clients.delete_position(p)
    return jsonify(deleted=pid)


# ---------- Ghi chú mã (tab Tổng hợp) ----------

@bp.put("/api/portfolio/notes/<symbol>")
@admin_api
def note_set(symbol):
    """{"note": "..."}; để trống thì xóa ghi chú."""
    sym, note = clients.set_note(symbol, _body())
    return jsonify(symbol=sym, note=note)


# ---------- Việc cần xử lý ----------

@bp.get("/api/portfolio/tasks")
@admin_api
def tasks_list():
    return jsonify(tasks=clients.list_tasks())


@bp.post("/api/portfolio/tasks")
@admin_api
def task_create():
    """{"title" (bắt buộc), "content", "client_id", "symbol", "due_date": YYYY-MM-DD, "status"}. Việc mới đứng đầu."""
    t = clients.create_task(_body())
    return jsonify(clients.task_public(t)), 201


@bp.put("/api/portfolio/tasks/order")
@admin_api
def tasks_order():
    """{"ids": [...]} theo thứ tự mới từ trên xuống."""
    return jsonify(tasks=clients.reorder_tasks(_body()))


@bp.patch("/api/portfolio/tasks/<int:tid>")
@admin_api
def task_update(tid):
    t = clients.get_task(tid)
    if t is None:
        return _not_found("việc")
    return jsonify(clients.task_public(clients.update_task(t, _body())))


@bp.delete("/api/portfolio/tasks/<int:tid>")
@admin_api
def task_delete(tid):
    t = clients.get_task(tid)
    if t is None:
        return _not_found("việc")
    clients.delete_task(t)
    return jsonify(deleted=tid)
