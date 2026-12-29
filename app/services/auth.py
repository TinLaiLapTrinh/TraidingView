"""Tài khoản, mật khẩu và token đăng nhập (người dùng chốt 28/12/2026).

Route: routes/auth.py (đăng nhập, đăng ký, Google), routes/admin.py (duyệt tài khoản, cấp quyền); kiểm tra mỗi yêu cầu ở
routes/guard.py; quyền từng mục ở services/permissions.py.

- Hai vai trò: admin dùng mọi trang, mọi API; client chỉ dùng mục admin cấp. Tài khoản tự đăng ký (mật khẩu hoặc Google) ở trạng
  thái pending tới khi admin duyệt (active) hoặc từ chối (denied). Admin đầu tiên tạo bằng `flask create-admin`.
- Mật khẩu băm bằng werkzeug.security (scrypt), không lưu bản gốc. Sai quá LOGIN_MAX_FAILS lần trong LOGIN_WINDOW với một email
  (hoặc IP_MAX_FAILS lần từ một IP) thì tạm khóa, chống dò mật khẩu. Đếm trong bộ nhớ tiến trình: khởi động lại là xóa.
- Đăng ký bằng mật khẩu không xác minh email: ai cũng đăng ký trước được bằng email của người khác. Vì vậy khi chủ thật của email
  xuất hiện (gắn Google lần đầu, hoặc `flask create-admin`) thì mật khẩu và phiên cũ bị bỏ (_drop_password); chỉ giữ mật khẩu do
  người giữ máy chủ đặt bằng lệnh create-admin.
- Access token: JWT HS256 (PyJWT), sống ACCESS_TOKEN_TTL (15 phút); claim sub (id tài khoản), role, ver (token_version), typ.
  Mỗi yêu cầu vẫn đọc lại tài khoản trong database: khóa tài khoản, đổi vai trò có tác dụng ngay, không chờ token hết hạn.
- Refresh token: chuỗi ngẫu nhiên 256 bit, database chỉ giữ SHA-256; sống REFRESH_TOKEN_TTL (7 ngày), thu hồi được từng phiên.
- Trình duyệt giữ hai token trong cookie HttpOnly (JavaScript của trang không đọc được); script và Swagger gửi
  `Authorization: Bearer <access_token>`, xin token ở POST /api/auth/token kiểu OAuth2 (grant_type password, refresh_token).
"""

import hashlib
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone

import jwt
from flask import current_app
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from .. import db
from ..models import AiUsage, AssistantChat, AssistantMessage, RefreshToken, User, UserPermission, UserSetting

ROLES = {"admin": "Quản trị viên", "client": "Người dùng"}
STATUSES = {"pending": "Chờ duyệt", "active": "Đang dùng", "denied": "Bị từ chối", "disabled": "Đã khóa"}
REFUSED = {  # trạng thái chưa dùng được -> lời báo khi đăng nhập
    "pending": "Tài khoản đang chờ quản trị viên duyệt. Duyệt xong bạn đăng nhập lại là dùng được.",
    "denied": "Quản trị viên đã từ chối tài khoản này.",
    "disabled": "Tài khoản đã bị khóa. Liên hệ quản trị viên.",
}
PASSWORD_MIN = 8
PASSWORD_MAX = 128  # băm scrypt cố ý chậm: chặn chuỗi dài bất thường để không ai dùng việc băm làm chậm server
NAME_MAX = 100
EMAIL_MAX = 255
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
LOGIN_MAX_FAILS = 5   # sai liên tiếp với một email
IP_MAX_FAILS = 20     # sai từ một IP (nhiều email): cao hơn vì nhiều người có thể chung một IP
LOGIN_WINDOW = 15 * 60  # giây
JWT_ALG = "HS256"
# Khóa không được dùng để ký: chuỗi trống và giá trị mặc định của SECRET_KEY trong config.py (có trong mã nguồn công khai, ai đọc
# được cũng tự ký được token admin).
PUBLIC_SECRETS = frozenset({"", "dev-only-change-me"})
TOUCH_EVERY = 300  # giây: ghi last_used_at của phiên tối đa 5 phút một lần, khỏi ghi database mỗi yêu cầu
ACCESS_TYPE = "access"


class AuthError(Exception):
    """Lỗi đăng nhập. status: mã HTTP (401 sai thông tin, 403 tài khoản chưa dùng được, 429 sai quá nhiều lần); code: lý do ngắn
    cho trang (invalid, pending, denied, disabled, locked, google)."""

    def __init__(self, message, status=401, code="invalid"):
        super().__init__(message)
        self.status, self.code = status, code


def _now():
    """Giờ UTC không kèm múi: cột DateTime của MySQL và SQLite trả về dạng này, so sánh trực tiếp được."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------- Kiểm tra dữ liệu nhập ----------

def clean_email(email):
    email = email.strip().lower() if isinstance(email, str) else ""
    if not email or len(email) > EMAIL_MAX or not EMAIL_RE.match(email):
        raise ValueError("Email không hợp lệ")
    return email


def clean_name(name):
    return re.sub(r"\s+", " ", name).strip()[:NAME_MAX] if isinstance(name, str) else ""


def check_password_rules(password):
    if not isinstance(password, str) or len(password) < PASSWORD_MIN:
        raise ValueError(f"Mật khẩu cần ít nhất {PASSWORD_MIN} ký tự")
    if len(password) > PASSWORD_MAX:
        raise ValueError(f"Mật khẩu dài tối đa {PASSWORD_MAX} ký tự")
    if len(set(password)) < 3:
        raise ValueError("Mật khẩu quá dễ đoán: dùng ít nhất 3 ký tự khác nhau")


# ---------- Đếm lần đăng nhập sai ----------

class _Fails:
    """Thời điểm đăng nhập sai gần đây theo từng khóa ("email:...", "ip:...")."""

    def __init__(self):
        self._hits, self._lock = {}, threading.Lock()

    def _recent(self, key, now):
        hits = [t for t in self._hits.get(key, ()) if now - t < LOGIN_WINDOW]
        if hits:
            self._hits[key] = hits
        else:
            self._hits.pop(key, None)
        return hits

    def blocked(self, limits):
        now = time.monotonic()
        with self._lock:
            return any(len(self._recent(key, now)) >= limit for key, limit in limits)

    def add(self, keys):
        now = time.monotonic()
        with self._lock:
            for key in keys:
                self._hits.setdefault(key, []).append(now)

    def clear(self, key=None):
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)


FAILS = _Fails()
_dummy = []  # bản băm mẫu, tạo lần đầu cần: so mật khẩu cả khi email không có để thời gian trả lời như nhau


def _dummy_hash():
    if not _dummy:
        _dummy.append(generate_password_hash(secrets.token_hex(8)))
    return _dummy[0]


# ---------- Tài khoản ----------

def user_by_email(email):
    return db.session.scalar(select(User).where(User.email == email))


def register(email, password, name=None):
    """Tài khoản client mới, chờ duyệt. Email đã có thì ValueError (400)."""
    email = clean_email(email)
    check_password_rules(password)
    if user_by_email(email) is not None:
        raise ValueError("Email này đã có tài khoản: đăng nhập, hoặc chờ quản trị viên duyệt nếu vừa đăng ký")
    user = User(email=email, name=clean_name(name) or None, password_hash=generate_password_hash(password),
                role="client", status="pending")
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:  # hai yêu cầu cùng email gửi cùng lúc
        db.session.rollback()
        raise ValueError("Email này đã có tài khoản") from None
    return user


def authenticate(email, password, ip=None):
    """Tài khoản đúng email + mật khẩu và đang dùng được; không thì AuthError."""
    email = email.strip().lower() if isinstance(email, str) else ""
    password = password if isinstance(password, str) else ""
    keys = [(f"email:{email}", LOGIN_MAX_FAILS)] + ([(f"ip:{ip}", IP_MAX_FAILS)] if ip else [])
    if FAILS.blocked(keys):
        raise AuthError(f"Sai quá nhiều lần: thử lại sau {LOGIN_WINDOW // 60} phút", 429, "locked")
    user = user_by_email(email) if email else None
    ok = len(password) <= PASSWORD_MAX and check_password_hash(
        user.password_hash if user is not None and user.password_hash else _dummy_hash(), password)
    if user is None or not user.password_hash or not ok:
        FAILS.add([k for k, _ in keys])
        if user is not None and not user.password_hash:
            raise AuthError("Tài khoản này đăng nhập bằng Google: bấm nút Google", 401, "google")
        raise AuthError("Sai email hoặc mật khẩu", 401, "invalid")
    FAILS.clear(f"email:{email}")
    if user.status != "active":
        raise AuthError(REFUSED.get(user.status, "Tài khoản chưa dùng được"), 403, user.status)
    user.last_login_at = _now()
    db.session.commit()
    return user


def _password_from_cli(user):
    """Mật khẩu do lệnh create-admin đặt (đã duyệt mà không có admin nào đứng tên duyệt). Tự đăng ký thì phải có admin duyệt."""
    return user.approved_at is not None and user.approved_by is None


def _drop_password(user):
    """Bỏ mật khẩu chưa chắc của chủ email và đăng xuất mọi nơi: người đặt mật khẩu đó có thể đang mở sẵn phiên."""
    if user.password_hash:
        user.password_hash = None
        revoke_all(user, commit=False)


def google_user(info, admin_emails=()):
    """Tài khoản của người vừa đăng nhập Google (info: sub, email, email_verified, name từ Google).

    Tìm theo google_sub, rồi theo email đã xác minh (gắn Google vào tài khoản mật khẩu có sẵn, bỏ mật khẩu tự đăng ký: xem đầu
    file). Chưa có thì tạo client chờ duyệt; email nằm trong ADMIN_EMAILS thì thành admin dùng được ngay. Tài khoản chưa dùng được
    thì AuthError, nhưng đăng ký vẫn được lưu."""
    sub = str(info.get("sub") or "").strip()
    email = str(info.get("email") or "").strip().lower()
    verified = info.get("email_verified") in (True, "true", "True")
    if not sub:
        raise AuthError("Google không trả mã tài khoản", 502, "google")
    user = db.session.scalar(select(User).where(User.google_sub == sub))
    linked = False
    if user is None and email and verified:
        user = user_by_email(email)
        if user is not None:
            if user.google_sub and user.google_sub != sub:
                raise AuthError("Email này đã gắn với một tài khoản Google khác", 409, "google")
            user.google_sub, linked = sub, True
    if user is None:
        if not email or not verified:
            raise AuthError("Tài khoản Google chưa xác minh email: không tạo tài khoản được", 403, "unverified")
        user = User(email=clean_email(email), name=clean_name(info.get("name")) or None, google_sub=sub, role="client",
                    status="pending")
        db.session.add(user)
    promote = verified and email in admin_emails and user.status == "pending"
    if (linked or promote) and not _password_from_cli(user):
        _drop_password(user)
    if promote:  # email admin đã được Google xác minh: không cần ai duyệt
        user.role, user.status, user.approved_at = "admin", "active", _now()
    db.session.commit()
    if user.status != "active":
        raise AuthError(REFUSED.get(user.status, "Tài khoản chưa dùng được"), 403, user.status)
    user.last_login_at = _now()
    db.session.commit()
    return user


def create_admin(email, password=None, name=None):
    """Tạo admin (hoặc nâng tài khoản có sẵn lên admin, mở khóa). password None: chỉ đăng nhập Google; tài khoản đã là admin thì
    giữ mật khẩu đang dùng, tài khoản tự đăng ký thì bỏ mật khẩu cũ (không biết ai đặt). Nâng tài khoản thì đăng xuất mọi nơi."""
    email = clean_email(email)
    if password is not None:
        check_password_rules(password)
    user = user_by_email(email)
    if user is None:
        user = User(email=email, role="admin", status="active")
        db.session.add(user)
    else:
        if user.role != "admin":
            _drop_password(user)
        user.role, user.status = "admin", "active"
        revoke_all(user, commit=False)
    if name:
        user.name = clean_name(name) or user.name
    if password is not None:
        user.password_hash = generate_password_hash(password)
        user.approved_by = None  # mật khẩu do lệnh này đặt: gắn Google sau này không bỏ (_password_from_cli)
    user.approved_at = user.approved_at or _now()
    db.session.commit()
    return user


def claim_legacy(user):
    """Gán dữ liệu từ trước khi có tài khoản (chat trợ lý AI chưa có chủ) cho user. Trả số chat đã gán."""
    n = db.session.execute(update(AssistantChat).where(AssistantChat.user_id.is_(None)).values(user_id=user.id)).rowcount
    db.session.commit()
    return n or 0


def active_admins():
    return db.session.scalar(select(func.count()).select_from(User).where(User.role == "admin", User.status == "active")) or 0


def pending_count():
    return db.session.scalar(select(func.count()).select_from(User).where(User.status == "pending")) or 0


def set_status(user, status, admin, note=None):
    """Duyệt (active), từ chối (denied, chỉ với tài khoản chờ duyệt), khóa (disabled). Trả True nếu tài khoản vừa được duyệt
    lần đầu (người gọi cấp quyền mặc định)."""
    if status not in STATUSES or status == "pending":
        raise ValueError("Trạng thái phải là active, denied hoặc disabled")
    if user.id == admin.id:
        raise ValueError("Không tự đổi trạng thái tài khoản của mình")
    if status == "denied" and user.status != "pending":
        raise ValueError("Chỉ từ chối được tài khoản đang chờ duyệt; tài khoản đang dùng thì khóa (disabled)")
    if status == "disabled" and user.role == "admin" and user.status == "active" and active_admins() <= 1:
        raise ValueError("Không khóa được admin cuối cùng")
    first = status == "active" and user.approved_at is None
    user.status = status
    if note is not None:
        user.note = clean_name(note)[:255] or None
    if status in ("active", "denied"):
        user.approved_at, user.approved_by = user.approved_at if user.approved_at and status == "active" else _now(), admin.id
    if status != "active":
        revoke_all(user, commit=False)
    db.session.commit()
    return first


def set_role(user, role, admin):
    if role not in ROLES:
        raise ValueError("Vai trò phải là admin hoặc client")
    if user.id == admin.id:
        raise ValueError("Không tự đổi vai trò của mình")
    if user.role == "admin" and role != "admin" and user.status == "active" and active_admins() <= 1:
        raise ValueError("Không hạ được admin cuối cùng")
    if user.role != role:
        user.role = role
        user.token_version = (user.token_version or 0) + 1
        db.session.commit()


def delete_user(user, admin):
    """Xóa tài khoản và mọi dữ liệu riêng trong database (quyền, phiên, cài đặt, hạn mức, chat AI). Xóa từng bảng thay vì trông
    vào ON DELETE CASCADE: SQLite mặc định không bật khóa ngoại."""
    if user.id == admin.id:
        raise ValueError("Không tự xóa tài khoản của mình")
    if user.role == "admin" and user.status == "active" and active_admins() <= 1:
        raise ValueError("Không xóa được admin cuối cùng")
    chats = select(AssistantChat.id).where(AssistantChat.user_id == user.id)
    db.session.execute(delete(AssistantMessage).where(AssistantMessage.chat_id.in_(chats)))
    db.session.execute(delete(AssistantChat).where(AssistantChat.user_id == user.id))
    for model in (UserPermission, RefreshToken, UserSetting, AiUsage):
        db.session.execute(delete(model).where(model.user_id == user.id))
    db.session.delete(user)
    db.session.commit()


def user_dict(user):
    return {
        "id": user.id, "email": user.email, "name": user.name, "role": user.role, "role_name": ROLES.get(user.role, user.role),
        "status": user.status, "status_name": STATUSES.get(user.status, user.status), "note": user.note,
        "password": bool(user.password_hash), "google": bool(user.google_sub), "ai_token_limit": user.ai_token_limit,
        "created_at": _iso(user.created_at), "approved_at": _iso(user.approved_at), "last_login_at": _iso(user.last_login_at),
    }


def _iso(dt):
    return dt.replace(tzinfo=timezone.utc).isoformat(timespec="seconds") if dt else None


# ---------- Token ----------

def _key():
    """Khóa ký JWT 32 byte suy từ JWT_SECRET (hoặc SECRET_KEY): đủ dài cho HS256 dù chuỗi cấu hình ngắn, và khác khóa ký cookie
    phiên của Flask. Chưa đặt khóa riêng (PUBLIC_SECRETS) thì dùng khóa ngẫu nhiên của tiến trình này, không dựa vào việc
    routes/portfolio.py đã thay SECRET_KEY mặc định: khởi động lại thì access token cũ hết hiệu lực, trình duyệt tự xin lại
    bằng refresh token (lưu database)."""
    cfg = current_app.config
    secret = cfg.get("JWT_SECRET") or cfg.get("SECRET_KEY") or ""
    if secret in PUBLIC_SECRETS:
        secret = current_app.extensions.setdefault("jwt_random_secret", secrets.token_hex(32))
    return hashlib.sha256(f"stockboard-jwt:{secret}".encode("utf-8")).digest()


def issue_access(user):
    """(access token, số giây sống)."""
    ttl = int(current_app.config.get("ACCESS_TOKEN_TTL") or 900)
    now = int(time.time())
    claims = {"sub": str(user.id), "role": user.role, "ver": user.token_version or 0, "typ": ACCESS_TYPE, "iat": now, "exp": now + ttl}
    return jwt.encode(claims, _key(), algorithm=JWT_ALG), ttl


def read_access(token):
    """Claim của access token còn hạn, đúng chữ ký; None nếu không dùng được."""
    if not token or len(token) > 2000:
        return None
    try:
        claims = jwt.decode(token, _key(), algorithms=[JWT_ALG], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        return None
    return claims if claims.get("typ") == ACCESS_TYPE else None


def user_of(claims):
    """Tài khoản của token, đọc lại trong database: đã khóa, đã đổi token_version thì None."""
    try:
        uid = int(claims["sub"])
    except (KeyError, TypeError, ValueError):
        return None
    user = db.session.get(User, uid)
    if user is None or user.status != "active" or claims.get("ver") != (user.token_version or 0):
        return None
    return user


def _digest(raw):
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def issue_refresh(user, user_agent=None, ip=None):
    ttl = int(current_app.config.get("REFRESH_TOKEN_TTL") or 7 * 86400)
    raw = secrets.token_urlsafe(32)
    db.session.add(RefreshToken(user_id=user.id, token_hash=_digest(raw), expires_at=_now() + timedelta(seconds=ttl),
                                user_agent=(user_agent or "")[:255] or None, ip=(ip or "")[:64] or None))
    db.session.commit()
    return raw


def _refresh_row(raw):
    if not raw or not isinstance(raw, str) or len(raw) > 200:
        return None
    return db.session.scalar(select(RefreshToken).where(RefreshToken.token_hash == _digest(raw)))


def refresh_user(raw):
    """Tài khoản của refresh token còn hạn, chưa thu hồi, tài khoản đang dùng; None nếu không."""
    row = _refresh_row(raw)
    now = _now()
    if row is None or row.revoked_at is not None or row.expires_at <= now:
        return None
    user = db.session.get(User, row.user_id)
    if user is None or user.status != "active":
        return None
    if row.last_used_at is None or (now - row.last_used_at).total_seconds() > TOUCH_EVERY:
        row.last_used_at = now
        db.session.commit()
    return user


def rotate_refresh(raw, user_agent=None, ip=None):
    """grant_type=refresh_token của /api/auth/token: thu hồi token cũ, cấp token mới (token bị lộ chỉ dùng được một lần).
    Trả (user, refresh token mới) hoặc AuthError."""
    user = refresh_user(raw)
    if user is None:
        raise AuthError("Refresh token không hợp lệ hoặc đã hết hạn: đăng nhập lại", 401, "invalid")
    _refresh_row(raw).revoked_at = _now()
    return user, issue_refresh(user, user_agent, ip)


def revoke_refresh(raw):
    row = _refresh_row(raw)
    if row is not None and row.revoked_at is None:
        row.revoked_at = _now()
        db.session.commit()


def revoke_all(user, commit=True):
    """Đăng xuất mọi nơi: thu hồi mọi phiên, access token cũ hết hiệu lực (token_version tăng)."""
    user.token_version = (user.token_version or 0) + 1
    db.session.execute(update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
                       .values(revoked_at=_now()))
    if commit:
        db.session.commit()


def sessions(user):
    """Phiên còn hạn, chưa thu hồi của một tài khoản, mới nhất trước."""
    rows = db.session.scalars(select(RefreshToken).where(
        RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None), RefreshToken.expires_at > _now(),
    ).order_by(RefreshToken.id.desc())).all()
    return [{"id": r.id, "created_at": _iso(r.created_at), "last_used_at": _iso(r.last_used_at), "expires_at": _iso(r.expires_at),
             "user_agent": r.user_agent, "ip": r.ip} for r in rows]
