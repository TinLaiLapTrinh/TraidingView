"""Quản trị tài khoản và quyền (người dùng chốt 28/12/2026).

Trang Quản trị /quan-tri (templates/admin.html, js/admin.js; người dùng yêu cầu cùng ngày, thay cho việc bấm từng API trên
Swagger): duyệt tài khoản, cấp quyền từng người, công tắc chung từng mục, hạn mức và số token trợ lý AI. Trang chỉ gọi các API
bên dưới. Mọi endpoint ở đây chỉ admin gọi được (routes/guard.py chặn theo tiền tố endpoint "admin."); tắt đăng nhập
(AUTH_ENABLED=0) thì không có tài khoản nào để quản lý: trang và API quản trị trả 404, chỉ còn tài liệu API. Swagger UI:
/api/docs; tài liệu OpenAPI 3: /api/openapi.json, sinh từ danh sách route của app nên API mới tự hiện, xếp nhóm theo mục quyền.

- Duyệt tài khoản: GET /api/admin/users?status=pending, rồi POST .../approve hoặc .../deny.
- Cấp quyền từng người: PUT /api/admin/users/<id>/permissions {"grant": [...], "revoke": [...]} (khóa ở GET /api/admin/catalog).
- Đóng, mở toàn hệ thống và gói cho tài khoản mới: PUT /api/admin/catalog {"enabled": [...]} hoặc {"default_grant": [...]} (cả danh
  sách), PUT /api/admin/catalog/<khóa> {"enabled": false} (một mục).
- Áp dụng quyền cho mọi người dùng: POST /api/admin/permissions/apply (dry_run để xem trước), POST /api/admin/permissions/undo.
"""

import inspect as pyinspect
import re

from flask import Blueprint, abort, current_app, g, jsonify, render_template, request
from sqlalchemy import func, or_, select

from .. import db
from ..models import User
from ..services import ai_quota, auth, permissions, user_settings
from . import guard

bp = Blueprint("admin", __name__)
DOCS_ENDPOINTS = frozenset({"admin.docs", "admin.openapi"})  # tài liệu API: vẫn mở khi tắt đăng nhập

SWAGGER_VERSION = "5.36.0"  # swagger-ui-dist trên jsDelivr, khóa phiên bản + mã SRI: CDN đổi file thì trình duyệt từ chối chạy
SWAGGER_CSS_SRI = "sha384-z/AtSaOHGn5MJ5auAHXUypohywlIWLBZo1jeGmhdpVIbCnFhxAH92cwdV41oyINc"
SWAGGER_JS_SRI = "sha384-fUpRgC19yPykTqzdrUbdAg8NTiu16NEKf9U12J+IJWCg8/1mEI8f2+PEIz60Wyd+"
USAGE_DAYS_MAX = 90


@bp.before_request
def _need_accounts():
    # Tắt đăng nhập thì guard không chạy, g.user không có: API quản trị sẽ lỗi 500 hoặc để lộ danh sách email cho mọi người.
    if not guard.enabled() and request.endpoint not in DOCS_ENDPOINTS:
        abort(404)


def _user(uid):
    user = db.session.get(User, uid)
    if user is None:
        abort(404)
    return user


# ---------- Trang Quản trị ----------

@bp.get("/quan-tri")
def settings_page():
    return render_template("admin.html", ai_limit=current_app.config["AI_TOKEN_LIMIT"], me=g.user.id)


def _body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Dữ liệu gửi lên phải là JSON object")
    return data


def _detail(user):
    out = auth.user_dict(user)
    out["permissions"] = sorted(permissions.granted(user.id)) if user.role != "admin" else ["*"]
    out["missing_api"] = permissions.missing_needs(user) if user.role != "admin" else {}
    out["ai"] = ai_quota.summary(user, current_app.config["AI_TOKEN_LIMIT"])
    return out


# ---------- Tài khoản ----------

@bp.get("/api/admin/users")
def users():
    """GET /api/admin/users?status=pending&role=client&q=gmail — danh sách tài khoản (mới nhất trước), kèm số tài khoản mỗi
    trạng thái. status: pending (chờ duyệt) | active | denied | disabled."""
    stmt = select(User)
    status, role, q = request.args.get("status"), request.args.get("role"), (request.args.get("q") or "").strip()
    if status:
        if status not in auth.STATUSES:
            raise ValueError(f"status phải là {', '.join(auth.STATUSES)}")
        stmt = stmt.where(User.status == status)
    if role:
        if role not in auth.ROLES:
            raise ValueError("role phải là admin hoặc client")
        stmt = stmt.where(User.role == role)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(User.email).like(like), func.lower(User.name).like(like)))
    rows = db.session.scalars(stmt.order_by(User.id.desc())).all()
    counts = dict(db.session.execute(select(User.status, func.count()).group_by(User.status)).all())
    return jsonify(users=[_detail(u) for u in rows], counts={k: counts.get(k, 0) for k in auth.STATUSES},
                   statuses=auth.STATUSES, roles=auth.ROLES)


@bp.get("/api/admin/users/<int:uid>")
def user_get(uid):
    """GET /api/admin/users/12 — một tài khoản: quyền đã cấp, danh mục kèm granted, phiên đăng nhập, token AI 7 ngày."""
    user = _user(uid)
    return jsonify(user=_detail(user), catalog=permissions.catalog(user), sessions=auth.sessions(user),
                   usage=ai_quota.history([user.id], 7))


@bp.post("/api/admin/users/<int:uid>/approve")
def user_approve(uid):
    """POST /api/admin/users/12/approve {"grant_defaults": true, "permissions": ["page.news"], "note": ""} — duyệt tài khoản
    (cả tài khoản đã từ chối hoặc đã khóa). Duyệt lần đầu thì cấp các mục default_grant, rồi thêm `permissions` nếu gửi."""
    user, body = _user(uid), (request.get_json(silent=True) or {})
    first = auth.set_status(user, "active", g.user, body.get("note"))
    granted = permissions.grant_defaults(user, g.user) if first and body.get("grant_defaults", True) else []
    if body.get("permissions"):
        permissions.grant(user, body["permissions"], g.user)
    permissions.forget(user.id)
    return jsonify(user=_detail(user), granted_defaults=granted)


@bp.post("/api/admin/users/<int:uid>/deny")
def user_deny(uid):
    """POST /api/admin/users/12/deny {"note": "Không rõ danh tính"} — từ chối tài khoản đang chờ duyệt."""
    user = _user(uid)
    auth.set_status(user, "denied", g.user, (request.get_json(silent=True) or {}).get("note"))
    return jsonify(user=_detail(user))


@bp.post("/api/admin/users/<int:uid>/disable")
def user_disable(uid):
    """POST /api/admin/users/12/disable {"note": "..."} — khóa tài khoản: đăng xuất mọi nơi ngay, không đăng nhập lại được."""
    user = _user(uid)
    auth.set_status(user, "disabled", g.user, (request.get_json(silent=True) or {}).get("note"))
    permissions.forget(user.id)
    return jsonify(user=_detail(user))


@bp.patch("/api/admin/users/<int:uid>")
def user_update(uid):
    """PATCH /api/admin/users/12 {"name": "...", "role": "client" | "admin", "ai_token_limit": 50000 | null, "note": "..."} —
    sửa tài khoản. ai_token_limit: token AI mỗi ngày, null = mặc định AI_TOKEN_LIMIT, 0 = không cho dùng trợ lý."""
    user, body = _user(uid), _body()
    if "role" in body:
        auth.set_role(user, body["role"], g.user)
    if "name" in body:
        user.name = auth.clean_name(body["name"]) or None
    if "note" in body:
        user.note = auth.clean_name(body["note"])[:255] or None
    if "ai_token_limit" in body:
        limit = body["ai_token_limit"]
        if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or limit < 0):
            raise ValueError("ai_token_limit phải là số nguyên ≥ 0 hoặc null")
        user.ai_token_limit = limit
    db.session.commit()
    permissions.forget(user.id)
    return jsonify(user=_detail(user))


@bp.put("/api/admin/users/<int:uid>/permissions")
def user_permissions(uid):
    """PUT /api/admin/users/12/permissions {"grant": ["page.news"], "revoke": ["page.rrg"], "with_needs": true} — cấp, bỏ quyền
    từng mục. with_needs (mặc định true): cấp trang thì cấp luôn nhóm API trang đó cần. {"set": [...]} thay cả danh sách.
    Mục hiển thị (show.*, ví dụ show.rsi, show.forecast) ai cũng có sẵn: revoke để tắt, grant để bật lại; set mà thiếu là tắt."""
    user, body = _user(uid), _body()
    if user.role == "admin":
        raise ValueError("Admin đã có mọi quyền: không cần cấp")
    needs = body.get("with_needs", True) is not False
    if "set" in body:
        permissions.set_grants(user, body["set"], g.user, needs=needs)
    if body.get("revoke"):
        permissions.revoke(user, body["revoke"], g.user)
    if body.get("grant"):
        permissions.grant(user, body["grant"], g.user, needs=needs)
    return jsonify(user=_detail(user), catalog=permissions.catalog(user))


@bp.post("/api/admin/users/<int:uid>/logout")
def user_logout(uid):
    """POST /api/admin/users/12/logout — đăng xuất tài khoản này ở mọi nơi (thu hồi mọi phiên, access token cũ hết hiệu lực)."""
    user = _user(uid)
    auth.revoke_all(user)
    return jsonify(user=_detail(user), sessions=auth.sessions(user))


@bp.delete("/api/admin/users/<int:uid>/settings")
def user_settings_clear(uid):
    """DELETE /api/admin/users/12/settings — xóa cài đặt giao diện đã đồng bộ (tab, hình vẽ...) của tài khoản: lần mở trang sau
    trình duyệt của người đó cũng xóa theo."""
    user = _user(uid)
    user_settings.clear(user)
    return jsonify(ok=True)


@bp.delete("/api/admin/users/<int:uid>")
def user_delete(uid):
    """DELETE /api/admin/users/12 — xóa hẳn tài khoản và dữ liệu riêng (quyền, phiên, cài đặt, chat AI, bộ lọc đã lưu)."""
    user = _user(uid)
    auth.delete_user(user, g.user)
    permissions.forget(uid)
    current_app.extensions["saved_filters_users"].drop(uid)
    return jsonify(ok=True)


# ---------- Danh mục quyền ----------

@bp.get("/api/admin/catalog")
def catalog():
    """GET /api/admin/catalog — mọi mục cấp được: chức năng (page.*), nhóm API (api.*), nhóm chỉ báo (ind.*), hiển thị (show.*), kèm công tắc chung
    (enabled), cấp sẵn khi duyệt (default_grant), số client đã được cấp; grantable false là mục chỉ admin dùng;
    tabs là các trang chứa mục đó; undo là lần áp dụng cho mọi người dùng gần nhất còn hoàn tác được."""
    return _catalog_json()


def _catalog_json(**extra):
    return jsonify(sections=permissions.SECTIONS, items=permissions.catalog(), undo=permissions.undo_info(_undo()), **extra)


def _undo():
    return current_app.extensions["permission_undo"]


@bp.put("/api/admin/catalog")
def catalog_save():
    """PUT /api/admin/catalog {"default_grant": ["page.home", "api.home"]} — lưu cả danh sách một lần. default_grant: gói cho tài khoản
    mới; enabled: các mục đang mở cho người dùng. Mục cấp được mà thiếu trong danh sách là tắt; trường không gửi thì giữ nguyên."""
    body = _body()
    permissions.save_switches(enabled=body.get("enabled"), default_grant=body.get("default_grant"))
    return _catalog_json()


@bp.post("/api/admin/permissions/apply")
def permissions_apply():
    """POST /api/admin/permissions/apply {"source": "default", "mode": "add", "dry_run": true} — chép quyền cho mọi người dùng đang dùng
    (trừ quản trị viên, tài khoản chờ duyệt, bị từ chối, bị khóa). source: "default" là gói cho tài khoản mới, hoặc id một tài
    khoản. mode: add chỉ thêm mục còn thiếu, replace thay cho giống hệt. dry_run true: chỉ đếm, không ghi."""
    body = _body()
    source, mode = body.get("source"), body.get("mode", "add")
    if body.get("dry_run"):
        return jsonify(**permissions.preview_all(source, mode))
    done = permissions.apply_all(source, mode, g.user, _undo())
    return jsonify(**done, undo=permissions.undo_info(_undo()))


@bp.post("/api/admin/permissions/undo")
def permissions_undo():
    """POST /api/admin/permissions/undo — hoàn tác lần áp dụng cho mọi người dùng gần nhất; mục admin sửa tay sau đó giữ nguyên."""
    return _catalog_json(restored=permissions.undo_all(g.user, _undo()))


@bp.put("/api/admin/catalog/<key>")
def catalog_set(key):
    """PUT /api/admin/catalog/api.news {"enabled": false, "default_grant": true} — công tắc chung của một mục. enabled false:
    đóng mục với mọi client (kể cả người đã được cấp); default_grant: cấp sẵn mục này khi duyệt tài khoản mới."""
    body = _body()
    permissions.set_switch(key, enabled=body.get("enabled"), default_grant=body.get("default_grant"))
    return jsonify(item=next(x for x in permissions.catalog() if x["key"] == key))


@bp.get("/api/admin/usage")
def usage():
    """GET /api/admin/usage?days=7 — token trợ lý AI từng tài khoản từng ngày (giờ Việt Nam), mới nhất trước."""
    try:
        days = min(USAGE_DAYS_MAX, max(1, int(request.args.get("days", 7))))
    except ValueError:
        raise ValueError("days phải là số nguyên") from None
    rows = ai_quota.history(None, days)
    emails = dict(db.session.execute(select(User.id, User.email).where(User.id.in_({r["user_id"] for r in rows}))).all()) if rows else {}
    return jsonify(days=days, rows=[r | {"email": emails.get(r["user_id"])} for r in rows])


# ---------- Swagger ----------

@bp.get("/api/docs")
def docs():
    """GET /api/docs — trang Swagger UI này (thư viện tải từ jsDelivr, khóa phiên bản bằng SRI)."""
    return render_template("swagger.html", version=SWAGGER_VERSION, css_sri=SWAGGER_CSS_SRI, js_sri=SWAGGER_JS_SRI)


@bp.get("/api/openapi.json")
def openapi():
    """GET /api/openapi.json — tài liệu OpenAPI 3.0 của mọi API, sinh từ route; dùng được khi không tải được Swagger UI."""
    return jsonify(build_spec())


_PARAM = re.compile(r"<(?:(\w+)(?:\([^)]*\))?:)?(\w+)>")
_QUERY = re.compile(r"[?&]([a-z_][a-z0-9_]*)=", re.I)

# Thân yêu cầu mẫu của các API quản trị, đăng nhập: Swagger hiện sẵn khung để sửa rồi bấm Execute.
BODIES = {
    "auth.api_login": {"email": "ban@vidu.vn", "password": "mat-khau", "next": "/"},
    "auth.api_register": {"email": "ban@vidu.vn", "password": "mat-khau-it-nhat-8-ky-tu", "name": "Nguyễn Văn A"},
    "auth.api_logout": {"everywhere": False},
    "auth.settings_put": {"set": {"stockboard.theme": "dark"}, "remove": [], "base": 0},
    "admin.user_approve": {"grant_defaults": True, "permissions": ["page.news"], "note": ""},
    "admin.user_deny": {"note": "Lý do từ chối"},
    "admin.user_disable": {"note": "Lý do khóa"},
    "admin.user_update": {"role": "client", "ai_token_limit": 50000, "name": "Nguyễn Văn A", "note": ""},
    "admin.user_permissions": {"grant": ["page.news", "api.news"], "revoke": [], "with_needs": True},
    "admin.catalog_save": {"default_grant": ["page.home", "page.board", "page.chart", "api.home", "api.market", "api.history"]},
    "admin.permissions_apply": {"source": "default", "mode": "add", "dry_run": True},
    "admin.catalog_set": {"enabled": True, "default_grant": False},
}


_METHOD = re.compile(r"^(GET|POST|PUT|PATCH|DELETE)\s+")
_SENTENCE = re.compile(r"(?<=[.!?])\s")
SUMMARY_MAX = 110


def _summary(doc, endpoint):
    """Dòng tóm tắt cạnh đường dẫn trong Swagger. Docstring route mở đầu bằng ví dụ "GET /api/... — mô tả": Swagger đã
    hiện phương thức và đường dẫn nên bỏ phần ví dụ, giữ câu mô tả đầu tiên; không có mô tả thì để lại ví dụ."""
    text = " ".join(doc.split("\n\n")[0].split())
    if _METHOD.match(text):
        head, sep, rest = text.partition(" — ")
        text = rest if sep else "Ví dụ: " + _METHOD.sub("", head)
    text = _SENTENCE.split(text, maxsplit=1)[0]
    if len(text) > SUMMARY_MAX:
        text = text[:SUMMARY_MAX].rsplit(" ", 1)[0] + "…"
    return text[:1].upper() + text[1:] if text else endpoint


def _tag(key, endpoint, order):
    """(thứ tự, tên nhóm) của một route: đăng nhập, quản trị, rồi các nhóm API theo thứ tự danh mục quyền."""
    if endpoint in ("admin.docs", "admin.openapi"):
        return len(order) + 3, "Tài liệu API"
    if key in ("public", "self"):
        return 0, "Đăng nhập, tài khoản của tôi"
    if key == "admin":
        return 1, "Quản trị: tài khoản, quyền"
    entry = permissions.BY_KEY.get(key)
    if entry is None:
        return len(order) + 2, "Chưa xếp mục (client bị chặn)"
    return order[key] + 2, f"{permissions.SECTIONS[entry['kind']]}: {entry['label']} ({key})"


def build_spec():
    """OpenAPI 3.0 sinh từ url_map: mọi route /api/... (và hai route Google), mô tả lấy từ docstring của hàm route."""
    paths, tags = {}, {}
    order = {k: i for i, k in enumerate(permissions.BY_KEY)}
    for rule in sorted(current_app.url_map.iter_rules(), key=lambda r: r.rule):
        if not (rule.rule.startswith("/api/") or rule.rule.startswith("/auth/")):
            continue
        endpoint = rule.endpoint
        key = permissions.key_for(endpoint)
        rank, tag = _tag(key, endpoint, order)
        tags[tag] = rank
        doc = pyinspect.getdoc(current_app.view_functions[endpoint]) or ""
        path = _PARAM.sub(lambda m: "{" + m.group(2) + "}", rule.rule)
        params = [{"name": m.group(2), "in": "path", "required": True,
                   "schema": {"type": "integer" if m.group(1) == "int" else "string"}} for m in _PARAM.finditer(rule.rule)]
        first = doc.split("\n\n")[0]
        names = {p["name"] for p in params}
        for name in dict.fromkeys(_QUERY.findall(first)):
            if name not in names:
                params.append({"name": name, "in": "query", "required": False, "schema": {"type": "string"}})
        for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
            op = {"tags": [tag], "summary": _summary(doc, endpoint),
                  "description": doc + (f"\n\nMục quyền: `{key}`" if key not in ("public", "self", "admin", None) else ""),
                  "operationId": f"{endpoint}_{method.lower()}", "parameters": params,
                  "responses": {"200": {"description": "Thành công"}, "400": {"description": "Tham số sai"},
                                "401": {"description": "Cần đăng nhập"}, "403": {"description": "Chưa được cấp quyền"}}}
            if method in ("POST", "PUT", "PATCH"):
                if endpoint == "auth.api_token":
                    op["requestBody"] = {"content": {"application/x-www-form-urlencoded": {"schema": {
                        "type": "object", "required": ["grant_type"], "properties": {
                            "grant_type": {"type": "string", "enum": ["password", "refresh_token"]},
                            "username": {"type": "string", "description": "email"}, "password": {"type": "string"},
                            "refresh_token": {"type": "string"}}}}}}
                else:
                    example = BODIES.get(endpoint)
                    op["requestBody"] = {"required": example is not None, "content": {"application/json": {
                        "schema": {"type": "object"}, **({"example": example} if example is not None else {})}}}
            if key == "public":
                op["security"] = []
            paths.setdefault(path, {})[method.lower()] = op
    return {
        "openapi": "3.0.3",
        "info": {"title": "StockBoard API", "version": "1.0",
                 "description": "API của StockBoard. Đang đăng nhập ở trình duyệt bằng tài khoản admin thì Swagger gửi kèm cookie, "
                                "bấm Execute là chạy. Script ngoài: xin token ở POST /api/auth/token (nút Authorize, kiểu OAuth2 "
                                "password, username là email), rồi gửi `Authorization: Bearer <access_token>`. Mỗi API thuộc một "
                                "mục quyền (ghi ở cuối mô tả); client chỉ gọi được mục admin đã cấp."},
        "servers": [{"url": "/"}],
        # Swagger xếp nhóm theo danh sách này; thiếu nó thì theo đường dẫn đầu tiên gặp, các nhóm lộn xộn.
        "tags": [{"name": name} for name in sorted(tags, key=tags.get)],
        "paths": paths,
        "components": {"securitySchemes": {
            "oauth2": {"type": "oauth2", "flows": {"password": {"tokenUrl": "/api/auth/token", "refreshUrl": "/api/auth/token", "scopes": {}}}},
            "bearer": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"},
            "cookie": {"type": "apiKey", "in": "cookie", "name": "sb_access"},
        }},
        "security": [{"oauth2": []}, {"bearer": []}, {"cookie": []}],
    }
