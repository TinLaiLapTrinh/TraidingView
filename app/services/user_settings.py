"""Cài đặt giao diện riêng từng tài khoản (người dùng chốt 28/12/2026: tab biểu đồ nến, hình vẽ, chỉ báo... mỗi người một bản).

Trang vẫn đọc, ghi localStorage như trước. js/settings-sync.js chép các khóa "stockboard.*" lên server (PUT /api/me/settings) và
chép bản của server về trình duyệt khi cần (đổi tài khoản trên cùng trình duyệt, máy khác vừa sửa). Bảng user_settings: mỗi khóa
một dòng; users.settings_version tăng sau mỗi lần ghi, cookie sb_sync ("<id>.<version>") cho server biết trình duyệt đang có bản
nào: khớp thì trang không phải kèm cả bản cài đặt.
"""

import re
from datetime import datetime, timezone

from sqlalchemy import delete, func, select

from .. import db
from ..models import UserSetting

NAME_RE = re.compile(r"^stockboard\.[A-Za-z0-9_.:\-]{1,110}$")
# Khóa riêng từng trình duyệt, không chép: câu trả lời AI đang chờ của chính tab đó.
SKIP = frozenset({"stockboard.assistant.pending"})
MAX_VALUE = 1024 * 1024        # ký tự một khóa (hình vẽ dày đặc của một mã vẫn dưới mức này)
MAX_TOTAL = 8 * 1024 * 1024    # ký tự cả tài khoản (localStorage của trình duyệt thường chứa 5–10 MB)
MAX_KEYS = 3000
COOKIE = "sb_sync"


def synced(name):
    return isinstance(name, str) and name not in SKIP and bool(NAME_RE.match(name))


def snapshot(user):
    """{version, items: {khóa: chuỗi}}: toàn bộ cài đặt đã lưu của user."""
    rows = db.session.execute(select(UserSetting.name, UserSetting.value).where(UserSetting.user_id == user.id)).all()
    return {"version": user.settings_version or 0, "items": {name: value for name, value in rows}}


def current(user, cookie):
    """Trình duyệt (cookie sb_sync) đã có đúng bản mới nhất của user chưa."""
    return cookie == f"{user.id}.{user.settings_version or 0}"


def save(user, items=None, remove=None, base=None):
    """Ghi các khóa trong items, xóa các khóa trong remove. base: version trình duyệt đang có; khác version trên server (máy khác
    vừa ghi) thì trả stale True để trình duyệt nạp lại bản đầy đủ ở lần mở trang sau. Trả {version, stale, saved, removed}."""
    items = items if items is not None else {}
    remove = remove if remove is not None else []
    if not isinstance(items, dict) or not isinstance(remove, list):
        raise ValueError("Gửi {\"set\": {khóa: chuỗi}, \"remove\": [khóa]}")
    bad = [k for k in list(items) + remove if not synced(k)]
    if bad:
        raise ValueError(f"Khóa không lưu được: {', '.join(map(str, bad[:5]))} (chỉ khóa stockboard.* của trang)")
    for k, v in items.items():
        if not isinstance(v, str):
            raise ValueError(f"Giá trị của {k} phải là chuỗi (như localStorage)")
        if len(v) > MAX_VALUE:
            raise ValueError(f"{k} dài quá {MAX_VALUE // 1024} KB")
    old = user.settings_version or 0
    names = set(items) | set(remove)
    if names:
        existing = {r.name: r for r in db.session.scalars(
            select(UserSetting).where(UserSetting.user_id == user.id, UserSetting.name.in_(names)))}
        other = db.session.execute(
            select(func.count(), func.coalesce(func.sum(func.length(UserSetting.value)), 0))
            .where(UserSetting.user_id == user.id, UserSetting.name.notin_(names))
        ).one()
        if other[0] + len(items) > MAX_KEYS:
            raise ValueError(f"Quá {MAX_KEYS} khóa cài đặt")
        if int(other[1]) + sum(len(v) for v in items.values()) > MAX_TOTAL:
            raise ValueError(f"Cài đặt quá {MAX_TOTAL // (1024 * 1024)} MB: xóa bớt hình vẽ hoặc tab cũ")
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        for k, v in items.items():
            row = existing.get(k)
            if row is None:
                db.session.add(UserSetting(user_id=user.id, name=k, value=v, updated_at=now))
            elif row.value != v:
                row.value, row.updated_at = v, now
        gone = [k for k in remove if k not in items]
        if gone:
            db.session.execute(delete(UserSetting).where(UserSetting.user_id == user.id, UserSetting.name.in_(gone)))
        user.settings_version = old + 1
        db.session.commit()
    stale = isinstance(base, int) and not isinstance(base, bool) and base != old
    return {"version": user.settings_version or 0, "stale": stale, "saved": len(items), "removed": len(remove)}


def clear(user):
    db.session.execute(delete(UserSetting).where(UserSetting.user_id == user.id))
    user.settings_version = (user.settings_version or 0) + 1
    db.session.commit()
