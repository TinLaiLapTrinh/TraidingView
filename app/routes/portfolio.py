"""Trang Quản lý danh mục (trang quản trị, thiết kế người dùng chốt 26/12/2026): trang và API JSON.

Tách khỏi routes/api.py vì phần này có nhiều API riêng. Cùng quy ước: route chỉ kiểm tra tham số rồi gọi service
(services/clients.py), tham số sai thì ValueError (400), lỗi dạng {"error": "..."}.

- Đăng nhập tùy chọn: đặt PORTFOLIO_PASSWORD trong .env thì mọi API dữ liệu khách cần đăng nhập (một người dùng); chưa đặt thì
  không hỏi (người dùng chọn 25/12/2026).
- Chống gửi yêu cầu giả từ trang khác: API thay đổi dữ liệu chỉ nhận JSON, cookie phiên SameSite=Lax, Origin phải trùng máy chủ.
- SECRET_KEY còn mặc định thì tạo khóa ngẫu nhiên trong bộ nhớ (không ghi ra file): khởi động lại server là phải đăng nhập lại.
"""

import base64
import binascii
import hmac
import logging
import secrets
import threading
import time
from datetime import date
from functools import wraps
from urllib.parse import urlparse

from flask import Blueprint, Response, current_app, jsonify, render_template, request, session

from ..services import clients, portfolio_ai, portfolio_io
from . import guard
from ..services import portfolio_rules as R

bp = Blueprint("portfolio", __name__)
log = logging.getLogger(__name__)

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
                      "supports": [list(x) for x in R.SUPPORTS], "accounts": [list(x) for x in R.ACCOUNTS],
                      "trade_sides": [list(x) for x in R.TRADE_SIDES], "limit_fields": clients.limit_fields(),
                      "regimes": [list(x) for x in R.REGIMES], "settle": f"T+{R.SETTLE_DAYS} từ {R.SETTLE_HOUR}:00",
                      "min_returns": R.MIN_RETURNS, "margin_initial_pct": R.MARGIN_INITIAL_PCT}}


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
    """GET /api/portfolio/board — khách và mã từng khách (kèm tiền, NAV, Heat, tỷ trọng, sổ lệnh), bảng tổng hợp (mỗi mã một
    dòng), tín hiệu chi tiết từng mã (signals), data_date (phiên nến mới nhất), limits, regime (chế độ theo VNINDEX), totals (thẻ
    tổng mọi khách). Không ghi gì vào database."""
    return jsonify(clients.board())


# ---------- Nhập, xuất file (người dùng yêu cầu 31/12/2026) ----------

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _file(data, name):
    return Response(data, mimetype=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


@bp.get("/api/portfolio/export")
@admin_api
def portfolio_export():
    """GET /api/portfolio/export?client=3 — file Excel: Khách, Mã giữ (nhập lại được), Sổ lệnh, NAV; bỏ client là mọi khách.
    ?template=1: file mẫu để điền."""
    if request.args.get("template"):
        return _file(portfolio_io.template(), "mau-nhap-danh-muc.xlsx")
    raw = request.args.get("client", "").strip()
    c = clients.get_client(int(raw)) if raw.isdigit() else None
    if raw and c is None:
        return _not_found("khách")
    return _file(portfolio_io.export(clients.board(), c.id if c else None),
                 f"danh-muc-{c.code + '-' if c else ''}{date.today().isoformat()}.xlsx")


@bp.post("/api/portfolio/import")
@admin_api
def portfolio_import():
    """POST /api/portfolio/import {"name", "file": base64, "mode": "merge"|"replace", "unit": 1|1000, "client": "KH001", "apply": false}

    apply false: chỉ xem trước (không ghi); true: ghi tất cả hoặc không ghi gì. client: khách nhận mã khi file không có cột mã khách."""
    body = _body()
    try:
        data = base64.b64decode(str(body.get("file") or ""), validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("File gửi lên bị hỏng, chọn lại file") from None
    args = (str(body.get("name") or ""), data, body.get("mode", "merge"), body.get("unit", 1), body.get("client") or None)
    if body.get("apply") is True:
        return jsonify(applied=True, counts=portfolio_io.apply(*args))
    return jsonify(portfolio_io.plan(*args))


# ---------- Rủi ro & hiệu suất (người dùng chốt 28/12/2026 theo ảnh mẫu bảng PMS/RMS) ----------

@bp.get("/api/portfolio/performance")
@admin_api
def portfolio_performance():
    """GET /api/portfolio/performance?client=3 — đường NAV so VNINDEX (gốc 100), Max drawdown, Sharpe, Sortino, Alpha, Winrate,
    Profit factor, bảng lợi nhuận tháng từ ảnh chụp NAV; bỏ client là mọi khách."""
    raw = request.args.get("client", "").strip()
    cid = None
    if raw and raw != "all":
        if not raw.isdigit() or clients.get_client(int(raw)) is None:
            return _not_found("khách")
        cid = int(raw)
    return jsonify(clients.performance(cid))


@bp.post("/api/portfolio/nav/snapshot")
@admin_api
def portfolio_snapshot():
    """POST /api/portfolio/nav/snapshot — nút "Cập nhật NAV & Risk": chụp NAV mọi khách ở phiên mới nhất trong kho."""
    return jsonify(clients.snapshot_all())


@bp.get("/api/portfolio/limits")
@admin_api
def limits_get():
    """GET /api/portfolio/limits — khung hạn mức rủi ro {risk_pct, heat_pct, symbol_pct, sector_pct} (% NAV)."""
    return jsonify(clients.limits())


@bp.put("/api/portfolio/limits")
@admin_api
def limits_set():
    """PUT /api/portfolio/limits {"risk_pct": 2, ...} — lưu khung hạn mức (dùng chung mọi khách)."""
    return jsonify(current_app.extensions["portfolio_limits"].save(_body()))


# ---------- Khách ----------

@bp.post("/api/clients")
@admin_api
def client_create():
    """{"code": "KH001", "note"}."""
    return jsonify(clients.client_public(clients.create_client(_body()))), 201


@bp.patch("/api/clients/<int:cid>")
@admin_api
def client_update(cid):
    """PATCH /api/clients/3 {"code", "note", "cash_normal", "cash_margin", "margin_debt"} — sửa tay tiền, dư nợ ghi thành nạp/rút."""
    c = clients.get_client(cid)
    if c is None:
        return _not_found("khách")
    return jsonify(clients.client_public(clients.update_client(c, _body())))


@bp.delete("/api/clients/<int:cid>")
@admin_api
def client_delete(cid):
    """Xóa khách cùng mọi mã, lệnh, ảnh chụp NAV và việc gắn với khách. Gửi {"confirm": "<mã khách>"} để xác nhận."""
    c = clients.get_client(cid)
    if c is None:
        return _not_found("khách")
    code = c.code
    removed = clients.delete_client(c, _body().get("confirm"))
    return jsonify(deleted=code, **removed)


@bp.get("/api/clients/<int:cid>/sizing")
@admin_api
def client_sizing(cid):
    """GET /api/clients/3/sizing?account=thuong&symbol=FPT&price=120000&stop=112000 — khối lượng gợi ý cho lệnh mua theo % rủi ro,
    Heat còn lại, trần một mã, sức mua và chế độ thị trường."""
    c = clients.get_client(cid)
    if c is None:
        return _not_found("khách")
    return jsonify(clients.sizing(c, request.args.to_dict()))


@bp.post("/api/clients/<int:cid>/trades")
@admin_api
def trade_create(cid):
    """POST /api/clients/3/trades {"side": "mua"|"ban", "account", "symbol", "qty", "price", "fee", "trade_date", "note"} (lệnh mua
    nhận thêm "stop_loss", "take_profit") — ghi sổ lệnh; khối lượng, giá vốn, tiền tự cập nhật."""
    c = clients.get_client(cid)
    if c is None:
        return _not_found("khách")
    t, info = clients.create_trade(c, _body())
    return jsonify(clients.trade_public(t) | info), 201


@bp.delete("/api/client-trades/<int:tid>")
@admin_api
def trade_delete(tid):
    """DELETE /api/client-trades/12 — hủy lệnh ghi nhầm: trả khối lượng, giá vốn, tiền về như trước lệnh."""
    t = clients.get_trade(tid)
    if t is None:
        return _not_found("lệnh")
    clients.delete_trade(t)
    return jsonify(deleted=tid)


@bp.post("/api/clients/<int:cid>/positions")
@admin_api
def position_create(cid):
    """{"symbol", "account", "qty", "avg_cost", "stop_loss", "take_profit" (đồng), "note"}; chỉ symbol bắt buộc, tiểu khoản mặc
    định TK thường. Nhập tay mã khách đã có (ghi thành nạp/rút); mua mới thì dùng /trades."""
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


# ---------- Ô Trợ lý danh mục (services/portfolio_ai.py, người dùng yêu cầu 27/12/2026) ----------
# Dùng chung trợ lý của trang biểu đồ (model, khóa, chạy nền, bảng chat) nhưng lời dặn riêng; chat loại này chỉ đọc qua các API
# dưới đây (đi qua đăng nhập), API /api/assistant/... của trang biểu đồ không trả chat loại này.

def _check_ai_quota():
    from .api import check_ai_quota

    check_ai_quota()


def _ai():
    return current_app.extensions["assistant"]


def _market():
    """Số liệu thị trường đã có ở trang chủ cho ngữ cảnh: (story, mood, phần thiếu). Nguồn lỗi thì vẫn hỏi được, ngữ cảnh
    ghi rõ thiếu phần nào (không im lặng bỏ qua)."""
    story = mood = None
    notes = []
    try:
        story = current_app.extensions["home"].story()
    except Exception as exc:  # noqa: BLE001  mọi lỗi nguồn của trang chủ: ghi vào ngữ cảnh
        log.warning("Trợ lý danh mục: không lấy được số liệu trang chủ", exc_info=True)
        notes.append(f"số liệu phiên của trang chủ ({exc.__class__.__name__})")
    try:
        mood = current_app.extensions["market_mood"].mood()
    except Exception as exc:  # noqa: BLE001  đồng hồ tâm lý chưa tính xong (lần đầu 1–2 phút) hoặc lỗi nguồn
        log.warning("Trợ lý danh mục: chưa có đồng hồ tâm lý", exc_info=True)
        notes.append(f"đồng hồ tâm lý thị trường ({exc.__class__.__name__})")
    return story, mood, notes


def _with_checks(chat):
    """Thêm `unverified` (số trong câu trả lời không có trong dữ liệu đã gửi) cho mỗi câu trả lời đã xong."""
    for m in chat.get("messages") or []:
        if m["role"] == "assistant" and m["status"] == "done":
            m["unverified"] = portfolio_ai.check_message(m["id"]) or []
    return chat


@bp.get("/api/portfolio/ai")
@admin_api
def ai_info():
    """GET /api/portfolio/ai — model cho chọn (chung với trợ lý biểu đồ), model mặc định, lịch sử hỏi đáp gần đây của ô."""
    svc = _ai()
    return jsonify(svc.public() | {"chats": svc.chats(prefix=portfolio_ai.PREFIX, limit=R.AI_RECENT_CHATS, owner=guard.owner_id())})


@bp.post("/api/portfolio/ai/chats")
@admin_api
def ai_new_chat():
    """POST /api/portfolio/ai/chats {scope: "all" | id khách, question, model} — hỏi mới, kèm ngữ cảnh đã lọc của phạm vi đó.

    Trả chat (kèm `context` đã gửi, để người dùng xem AI nhận gì) và hai tin; câu trả lời theo dõi qua
    /api/portfolio/ai/messages/<id>/stream. 503: chưa có khóa NVIDIA/Gemini hoặc trợ lý đang bận.
    """
    body = _body()
    svc = _ai()
    model = body.get("model")
    svc.pick_model(model)  # báo thiếu khóa, model sai trước khi đọc kho
    _check_ai_quota()
    question = body.get("question") if isinstance(body.get("question"), str) else ""
    board = clients.board()
    scope, ticker, label = portfolio_ai.scope_of(body.get("scope"), board)
    story, mood, notes = _market()
    context = portfolio_ai.build_context(board, scope, story=story, mood=mood, market_notes=notes)
    title = f"{label} · {' '.join(question.split())[:80]}"
    chat = svc.start_kind_chat(portfolio_ai.PREFIX, ticker, title, "all" if scope is None else "client", context, question, model,
                               owner=guard.owner_id())
    return jsonify(chat), 201


@bp.get("/api/portfolio/ai/chats/<int:chat_id>")
@admin_api
def ai_chat(chat_id):
    """GET /api/portfolio/ai/chats/12 — một cuộc hỏi đáp của ô, kèm ngữ cảnh và mọi tin."""
    data = _ai().chat(chat_id, prefix=portfolio_ai.PREFIX, owner=guard.owner_id())
    return jsonify(_with_checks(data)) if data else _not_found("cuộc hỏi đáp")


@bp.post("/api/portfolio/ai/chats/<int:chat_id>/messages")
@admin_api
def ai_ask(chat_id):
    """POST /api/portfolio/ai/chats/12/messages {content, model} — hỏi tiếp, dùng lại ngữ cảnh lúc bắt đầu cuộc hỏi đáp."""
    body = _body()
    content = body.get("content") if isinstance(body.get("content"), str) else ""
    _check_ai_quota()
    data = _ai().ask(chat_id, content, body.get("model"), prefix=portfolio_ai.PREFIX, owner=guard.owner_id())
    return (jsonify(data), 201) if data else _not_found("cuộc hỏi đáp")


@bp.get("/api/portfolio/ai/messages/<int:message_id>")
@admin_api
def ai_message(message_id):
    """GET /api/portfolio/ai/messages/34 — trạng thái một câu trả lời, kèm `unverified` khi đã xong."""
    data = _ai().message(message_id, prefix=portfolio_ai.PREFIX, owner=guard.owner_id())
    if data is None:
        return _not_found("tin")
    if data["role"] == "assistant" and data["status"] == "done":
        data["unverified"] = portfolio_ai.check_message(message_id) or []
    return jsonify(data)


@bp.get("/api/portfolio/ai/messages/<int:message_id>/stream")
@admin_api
def ai_stream(message_id):
    """GET /api/portfolio/ai/messages/34/stream — Server-Sent Events như /api/assistant/messages/<id>/stream (snapshot, delta,
    end); sau `end` trang hỏi /api/portfolio/ai/messages/<id> để lấy số chưa kiểm chứng."""
    from .api import assistant_sse

    return assistant_sse(message_id, prefix=portfolio_ai.PREFIX)
