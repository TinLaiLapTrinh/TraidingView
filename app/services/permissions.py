"""Danh mục quyền (người dùng chốt 28/12/2026): chức năng (trang), nhóm API, nhóm chỉ báo. Admin bật, tắt cho từng client qua
/api/admin/... (Swagger ở /api/docs); routes/guard.py kiểm ở mỗi yêu cầu.

Client dùng được một mục khi công tắc chung của mục đang bật VÀ client được cấp mục đó. Admin luôn dùng được mọi mục.
- Công tắc chung (bảng permission_settings, cột enabled): tắt là đóng với mọi client, kể cả người đã được cấp. Mặc định bật.
- Gói cho tài khoản mới (cột default_grant): chép cho tài khoản một lần lúc duyệt, sửa gói về sau không đổi tài khoản cũ. Mặc định
  theo `default` trong CATALOG.
- Áp dụng cho mọi người dùng (apply_all, người dùng yêu cầu 01/01/2027): chép gói, hay quyền của một tài khoản, cho các client đang
  dùng. "add" chỉ thêm mục còn thiếu, "replace" thay cho giống hệt. Ghi lại phần đã đổi để hoàn tác được lần gần nhất (UndoFile).
- grantable False: chỉ admin dùng, không cấp cho client được: phần lõi đang phát triển (Quản lý danh mục: dữ liệu khách chưa tách
  theo tài khoản) và việc sửa dữ liệu chung của mọi người (lịch sự kiện trang chủ, danh sách Tín hiệu).
- core: nhóm API lõi (giá, nến) mà hầu hết trang cần. Vẫn tắt, hạn chế được như nhóm khác.

Thêm mục: thêm một dòng vào CATALOG, kèm `endpoints` (tên endpoint Flask, cho phép * như "api.rate_*") nếu là trang hoặc API;
không cần migration. Endpoint không thuộc mục nào thì client bị chặn (mặc định từ chối); tests/test_auth.py kiểm mọi endpoint đều
đã xếp chỗ. Một endpoint khớp mục đầu tiên theo thứ tự CATALOG.

Mục hiển thị (kind "show", người dùng yêu cầu 31/12/2026: tắt riêng từng chỉ báo hay chức năng dự phóng của một tài khoản) ngược với các
mục khác: mặc định ai cũng có, admin TẮT thì mới mất, nên thêm mục này không làm tài khoản đang có mất chỉ báo nào. Bảng user_permissions
chỉ ghi lần tắt, khóa có OFF đứng trước ("off:show.rsi"); mọi hàm ở đây nhận và trả khóa thường, như thể đang bật là được cấp.
Tắt show.forecast thì đóng luôn nhóm API đường Dự đoán AI (api.forecast).

Trang Quản trị bày danh mục như thư mục (người dùng yêu cầu 31/12/2026): mỗi trang là một thư mục, bên trong là các mục của trang đó
(tabs_of): nhóm API mà trang cần (`needs`), mục khai `page`, còn nhóm chỉ báo và mục hiển thị thì thuộc trang Biểu đồ. Một nhóm API nhiều
trang cùng cần thì nằm ở cả các trang đó.

Nhóm chỉ báo và mục hiển thị tính ở trình duyệt từ nến: "chặn" ở đây là ẩn nhóm trên biểu đồ (js/indicators/groups.js đọc window.STOCKBOARD_USER),
không ngăn được người tự sửa JavaScript. Muốn chặn hẳn dữ liệu thì tắt nhóm API Nến (api.history).
"""

import fnmatch
import json
import logging
import os
import threading
import time
from datetime import datetime, timezone

from sqlalchemy import delete, func, select

from .. import db
from ..models import PermissionSetting, User, UserPermission

log = logging.getLogger(__name__)

SECTIONS = {"page": "Chức năng (trang)", "api": "Nhóm API", "indicator": "Nhóm chỉ báo biểu đồ",
            "show": "Hiển thị trên biểu đồ: dự phóng và từng chỉ báo"}
ADMIN_ONLY_NOTE = "Chỉ quản trị viên"

# Endpoint không cần đăng nhập: trang và API đăng nhập, đăng ký, Google, file tĩnh.
PUBLIC = frozenset({
    "static", "auth.login_page", "auth.register_page", "auth.api_login", "auth.api_register", "auth.api_token",
    "auth.api_logout", "auth.google_start", "auth.google_callback",
})
# Endpoint mọi tài khoản đang dùng đều gọi được: thông tin của chính mình, cài đặt riêng.
SELF = frozenset({"auth.api_me", "auth.settings_get", "auth.settings_put"})
ADMIN_PREFIX = "admin."  # mọi endpoint của routes/admin.py (kể cả Swagger): chỉ admin

CATALOG = [
    # ----- Chức năng (trang) -----
    {"key": "page.home", "kind": "page", "label": "Tổng quan thị trường", "endpoints": ["pages.home"],
     "needs": ["api.home", "api.market", "api.history"], "default": True},
    {"key": "page.board", "kind": "page", "label": "Bảng giá", "endpoints": ["pages.index"], "needs": ["api.market"], "default": True},
    {"key": "page.chart", "kind": "page", "label": "Biểu đồ mã (tab, vẽ, chỉ báo)", "endpoints": ["pages.symbol"],
     "needs": ["api.market", "api.history"], "default": True},
    {"key": "page.groups", "kind": "page", "label": "Nhóm ngành", "endpoints": ["pages.groups_page"], "needs": ["api.groups"]},
    {"key": "page.filter", "kind": "page", "label": "Bộ lọc", "endpoints": ["pages.filter_page"], "needs": ["api.filter"]},
    {"key": "page.signals", "kind": "page", "label": "Tín hiệu", "endpoints": ["pages.signals_page"], "needs": ["api.signals"]},
    {"key": "page.rrg", "kind": "page", "label": "RRG ngành", "endpoints": ["pages.rrg_page"], "needs": ["api.rrg"]},
    {"key": "page.commodities", "kind": "page", "label": "Hàng hóa", "endpoints": ["pages.commodities_page"],
     "needs": ["api.commodities"]},
    {"key": "page.rates", "kind": "page", "label": "Lãi suất và tỷ giá", "endpoints": ["pages.rates_page"], "needs": ["api.rates"]},
    {"key": "page.news", "kind": "page", "label": "Tin tức", "endpoints": ["pages.news_page"], "needs": ["api.news"]},
    {"key": "page.portfolio", "kind": "page", "label": "Quản lý danh mục", "endpoints": ["portfolio.page"], "grantable": False,
     "note": "Lõi đang phát triển: dữ liệu khách chưa tách theo tài khoản, chỉ quản trị viên dùng"},

    # ----- Nhóm API -----
    {"key": "api.market", "kind": "api", "label": "Giá, bảng giá, tìm mã, giá realtime", "core": True, "default": True,
     "endpoints": ["api.search", "api.symbol", "api.quotes", "api.screener", "api.markets", "api.moved", "api.realtime_status",
                   "api.stream"]},
    {"key": "api.history", "kind": "api", "label": "Nến, lịch sử giá", "core": True, "default": True, "endpoints": ["api.history"]},
    {"key": "api.home", "kind": "api", "label": "Tổng quan thị trường", "default": True,
     "endpoints": ["api.home_block", "api.home_chart", "api.home_flow", "api.home_mood"]},
    {"key": "api.home_events", "kind": "api", "label": "Sửa lịch sự kiện trang chủ", "endpoints": ["api.home_save_events"],
     "grantable": False, "note": "Lịch dùng chung cho mọi người: chỉ quản trị viên sửa", "page": "page.home"},
    {"key": "api.panel", "kind": "api", "label": "Thông tin doanh nghiệp, BCTC, báo cáo PDF",
     "endpoints": ["api.panel_*", "api.company_report"], "page": "page.chart"},
    {"key": "api.forecast", "kind": "api", "label": "Dự đoán AI (đường dự phóng)", "endpoints": ["api.forecast_ai"],
     "page": "page.chart"},
    {"key": "api.filter", "kind": "api", "label": "Bộ lọc, bộ lọc đã lưu", "endpoints": ["api.filter_*", "api.saved_filters_*"]},
    {"key": "api.signals", "kind": "api", "label": "Tín hiệu (xem)", "endpoints": ["api.signals_overview"]},
    {"key": "api.signals_edit", "kind": "api", "label": "Tín hiệu: sửa ghi chú, mục tiêu, xóa mục",
     "endpoints": ["api.signals_remove", "api.signals_note", "api.signals_target"], "grantable": False,
     "note": "Danh sách Tín hiệu dùng chung, mục tiêu quyết định lúc chốt lời: chỉ quản trị viên sửa", "page": "page.signals"},
    {"key": "api.groups", "kind": "api", "label": "Nhóm ngành", "endpoints": ["api.groups_list", "api.groups_board", "api.groups_charts"]},
    {"key": "api.rrg", "kind": "api", "label": "RRG ngành", "endpoints": ["api.rrg", "api.rrg_stream", "api.rrg_members"]},
    {"key": "api.commodities", "kind": "api", "label": "Hàng hóa", "endpoints": ["api.commodities"]},
    {"key": "api.rates", "kind": "api", "label": "Lãi suất và tỷ giá", "endpoints": ["api.rates", "api.rate_*"]},
    {"key": "api.news", "kind": "api", "label": "Tin tức", "endpoints": ["api.news_*"]},
    {"key": "api.assistant", "kind": "api", "label": "Trợ lý AI trên biểu đồ (tính hạn mức token)", "endpoints": ["api.assistant_*"],
     "page": "page.chart"},
    {"key": "api.portfolio", "kind": "api", "label": "Quản lý danh mục (khách, mã, lệnh, việc, AI)", "endpoints": ["portfolio.*"],
     "page": "page.portfolio", "grantable": False, "note": "Lõi đang phát triển: dữ liệu khách chưa tách theo tài khoản, chỉ quản trị viên dùng"},

    # ----- Nhóm chỉ báo (id nhóm trong GROUPS của js/indicators/groups.js) -----
    {"key": "ind.volume", "kind": "indicator", "label": "Khối lượng", "default": True},
    {"key": "ind.trade", "kind": "indicator", "label": "Nhóm 1: Trade"},
    {"key": "ind.strength", "kind": "indicator", "label": "Nhóm 2: Cường độ"},
    {"key": "ind.mood", "kind": "indicator", "label": "Nhóm 3: Tâm lý thị trường"},
    {"key": "ind.relation", "kind": "indicator", "label": "Nhóm 4: Tương quan"},
    {"key": "ind.west", "kind": "indicator", "label": "Nhóm 5: Phương tây"},
    {"key": "ind.market", "kind": "indicator", "label": "Nhóm 6: Thị trường"},

    # ----- Hiển thị trên biểu đồ: có sẵn, tắt được riêng từng tài khoản (show.<id chỉ báo> trong js/indicators/) -----
    {"key": "show.forecast", "kind": "show", "label": "Dự phóng", "default": True,
     "note": "Nút Dự phóng: đường Dự đoán AI, đường Ichimoku dự phóng, ô Tổng hợp. Các đường Ichimoku thường không bị ảnh hưởng"},
    *({"key": f"show.{i}", "kind": "show", "label": name, "default": True} for i, name in (
        ("ichimoku-forecast", "Ichimoku Trịnh Phát"), ("volume", "Khối lượng"), ("ma", "Moving Average"), ("rsi", "RSI"),
        ("mfi", "MFI"), ("macd", "MACD"), ("bollinger", "Bollinger Bands"), ("vpvr", "VPVR"), ("dmi", "DMI"), ("aroon", "Aroon"),
        ("supertrend", "SuperTrend"), ("rvgi", "RVGI"), ("vortex", "Vortex"), ("correlation", "Tương quan"),
        ("fibonacci", "Fibonacci"), ("psy", "Psychological Line"), ("ulcer", "Ulcer Index"), ("bachtuoc", "Bạch tuộc"))),
]
BY_KEY = {e["key"]: e for e in CATALOG}
ALL_KEYS = frozenset(BY_KEY)
SHOWN = frozenset(k for k, e in BY_KEY.items() if e["kind"] == "show")  # mục có sẵn, bảng chỉ ghi lần tắt
OFF = "off:"
CACHE_SECONDS = 5  # quyền đọc lại từ database sau chừng này giây; admin sửa thì xóa ngay (cùng tiến trình)

_cache, _cache_lock = {}, threading.Lock()
_endpoint_keys = {}


def grantable(key):
    return BY_KEY[key].get("grantable", True)


def key_for(endpoint):
    """Mục của một endpoint: khóa CATALOG, "public", "self", "admin", hoặc None (chưa xếp: client bị chặn)."""
    if endpoint is None:
        return None
    if endpoint in _endpoint_keys:
        return _endpoint_keys[endpoint]
    if endpoint in PUBLIC:
        key = "public"
    elif endpoint in SELF:
        key = "self"
    elif endpoint.startswith(ADMIN_PREFIX):
        key = "admin"
    else:
        key = next((e["key"] for e in CATALOG if any(fnmatch.fnmatchcase(endpoint, p) for p in e.get("endpoints", ()))), None)
    _endpoint_keys[endpoint] = key
    return key


def tabs_of(key):
    """Trang chứa một mục (khóa page.*, theo thứ tự CATALOG); mục là trang thì rỗng."""
    entry = BY_KEY[key]
    if entry["kind"] == "page":
        return []
    own = entry.get("page") or ("page.chart" if entry["kind"] in ("indicator", "show") else None)
    return [e["key"] for e in CATALOG if e["key"] == own or key in e.get("needs", ())]


def label(key):
    entry = BY_KEY.get(key)
    return entry["label"] if entry else key


# ---------- Đọc quyền ----------

def _switches():
    """{khóa: (enabled, default_grant)} cho mọi mục, gộp bảng permission_settings với mặc định của CATALOG."""
    rows = {r.perm: r for r in db.session.scalars(select(PermissionSetting))}
    out = {}
    for key, entry in BY_KEY.items():
        row = rows.get(key)
        out[key] = (row.enabled, row.default_grant) if row is not None else (True, bool(entry.get("default")))
    return out


def granted(user_id):
    """Khóa đã cấp cho user (chưa xét công tắc chung, grantable), gồm các mục hiển thị chưa bị tắt."""
    rows = set(db.session.scalars(select(UserPermission.perm).where(UserPermission.user_id == user_id)))
    return {p for p in rows if not p.startswith(OFF)} | {k for k in SHOWN if OFF + k not in rows}


def _rows(keys):
    """Khóa ghi vào user_permissions để user có đúng `keys`: mục thường ghi khi cấp, mục hiển thị ghi khi tắt."""
    keys = set(keys)
    return sorted(keys - SHOWN) + sorted(OFF + k for k in SHOWN - keys)


def allowed_keys(user):
    """Tập khóa user dùng được lúc này. Admin: mọi khóa. Client: khóa được cấp, cấp được, công tắc chung đang bật."""
    if user.role == "admin":
        return ALL_KEYS
    now = time.monotonic()
    with _cache_lock:
        hit = _cache.get(user.id)
        if hit and hit[0] > now:
            return hit[1]
    switches = _switches()
    keys = frozenset(k for k in granted(user.id) if k in BY_KEY and grantable(k) and switches[k][0])
    if "show.forecast" not in keys:
        keys -= {"api.forecast"}
    with _cache_lock:
        _cache[user.id] = (now + CACHE_SECONDS, keys)
    return keys


def can(user, key):
    if key in ("public", "self"):
        return True
    if user is None:
        return False
    if user.role == "admin":
        return True
    return key not in (None, "admin") and key in allowed_keys(user)


def forget(user_id=None):
    """Xóa bộ nhớ đệm quyền (một người hoặc mọi người) sau khi admin sửa."""
    with _cache_lock:
        if user_id is None:
            _cache.clear()
        else:
            _cache.pop(user_id, None)


# ---------- Admin sửa quyền ----------

def _check_keys(keys):
    if not isinstance(keys, list) or not all(isinstance(k, str) for k in keys):
        raise ValueError("Danh sách mục phải là mảng chuỗi khóa, vd [\"page.news\", \"api.news\"]")
    unknown = [k for k in keys if k not in BY_KEY]
    if unknown:
        raise ValueError(f"Không có mục: {', '.join(unknown)} (xem GET /api/admin/catalog)")
    locked = [k for k in keys if not grantable(k)]
    if locked:
        raise ValueError(f"Chỉ quản trị viên dùng, không cấp cho client được: {', '.join(label(k) for k in locked)}")
    return list(dict.fromkeys(keys))


def with_needs(keys):
    """Thêm nhóm API mà các trang trong keys cần (cấp trang Tin tức thì cấp luôn nhóm API Tin tức)."""
    out = list(keys)
    for k in keys:
        out += [n for n in BY_KEY[k].get("needs", ()) if grantable(n)]
    return list(dict.fromkeys(out))


def missing_needs(user):
    """Trang đã cấp mà thiếu nhóm API nó cần: {khóa trang: [khóa API thiếu]} (trang mở ra sẽ báo lỗi quyền)."""
    have = granted(user.id)
    out = {}
    for k in sorted(have):
        entry = BY_KEY.get(k)
        if entry and entry["kind"] == "page":
            lack = [n for n in entry.get("needs", ()) if n not in have]
            if lack:
                out[k] = lack
    return out


def grant(user, keys, admin, needs=True):
    keys = _check_keys(keys)
    if needs:
        keys = with_needs(keys)
    _save(user, granted(user.id) | set(keys), admin)


def _save(user, keys, admin):
    _write(user, keys, admin)
    db.session.commit()
    forget(user.id)


def _write(user, keys, admin):
    """Ghi (chưa commit) để user có đúng `keys`; mục không đổi giữ nguyên dòng cũ (ai cấp, lúc nào)."""
    want = _rows(keys)
    old = set(db.session.scalars(select(UserPermission.perm).where(UserPermission.user_id == user.id)))
    gone = old - set(want)
    if gone:
        db.session.execute(delete(UserPermission).where(UserPermission.user_id == user.id, UserPermission.perm.in_(gone)))
    db.session.add_all(UserPermission(user_id=user.id, perm=k, granted_by=admin.id) for k in want if k not in old)


def revoke(user, keys, admin):
    if not isinstance(keys, list) or not all(isinstance(k, str) for k in keys):
        raise ValueError("Danh sách mục phải là mảng chuỗi khóa")
    _save(user, granted(user.id) - set(keys), admin)


def set_grants(user, keys, admin, needs=False):
    """Thay cả danh sách mục của user bằng keys; mục hiển thị không có trong keys là tắt."""
    keys = _check_keys(keys)
    if needs:
        keys = with_needs(keys)
    _save(user, keys, admin)


def grant_defaults(user, admin):
    """Cấp các mục có default_grant (lúc duyệt tài khoản lần đầu); mục hiển thị bỏ cấp sẵn thì tắt ở tài khoản mới."""
    keys = [k for k, (_, default) in _switches().items() if default and grantable(k)]
    _save(user, (granted(user.id) - SHOWN) | set(keys), admin)
    return keys


def set_switch(key, enabled=None, default_grant=None):
    if key not in BY_KEY:
        raise ValueError(f"Không có mục {key} (xem GET /api/admin/catalog)")
    if enabled is None and default_grant is None:
        raise ValueError("Gửi enabled và/hoặc default_grant (true | false)")
    for name, v in (("enabled", enabled), ("default_grant", default_grant)):
        if v is not None and not isinstance(v, bool):
            raise ValueError(f"{name} phải là true hoặc false")
    if default_grant and not grantable(key):
        raise ValueError(f"{label(key)}: chỉ quản trị viên dùng, không cấp sẵn cho client được")
    row = db.session.get(PermissionSetting, key)
    if row is None:
        cur_enabled, cur_default = _switches()[key]
        row = PermissionSetting(perm=key, enabled=cur_enabled, default_grant=cur_default)
        db.session.add(row)
    if enabled is not None:
        row.enabled = enabled
    if default_grant is not None:
        row.default_grant = default_grant
    db.session.commit()
    forget()


def save_switches(enabled=None, default_grant=None):
    """Lưu cả danh sách một lần (trang Quản trị): `enabled` là các mục đang mở, `default_grant` là các mục trong gói cho tài khoản
    mới; mục cấp được mà không có trong danh sách là đóng, là không cấp sẵn. None: không đổi."""
    if enabled is None and default_grant is None:
        raise ValueError("Gửi enabled và/hoặc default_grant (mảng khóa)")
    want = [(name, set(_check_keys(keys))) for name, keys in (("enabled", enabled), ("default_grant", default_grant))
            if keys is not None]
    rows = {r.perm: r for r in db.session.scalars(select(PermissionSetting))}
    for key, (on, default) in _switches().items():
        if not grantable(key):
            continue
        new = {"enabled": on, "default_grant": default, **{name: key in keys for name, keys in want}}
        if (new["enabled"], new["default_grant"]) == (on, default):
            continue  # chưa đổi thì không ghi dòng: mục vẫn theo mặc định trong CATALOG
        row = rows.get(key)
        if row is None:
            db.session.add(PermissionSetting(perm=key, **new))
        else:
            row.enabled, row.default_grant = new["enabled"], new["default_grant"]
    db.session.commit()
    forget()


# ---------- Áp dụng cho mọi người dùng ----------

MODES = ("add", "replace")
DEFAULT_SOURCE = "default"  # nguồn là gói cho tài khoản mới; nguồn khác là id một tài khoản
_apply_lock = threading.Lock()


class UndoFile:
    """Lần áp dụng gần nhất (app.extensions["permission_undo"]), ở instance/permission_undo.json để khỏi thêm bảng:

        {"at": "...", "source": "default" | 12, "mode": "add", "users": {"7": {"created": "...", "add": [...], "remove": [...]}}}

    Chỉ ghi phần đã đổi của từng người, nên hoàn tác không đụng tới mục admin sửa tay sau đó. created: giờ tạo tài khoản, để
    không nhầm sang người khác khi SQLite dùng lại id của tài khoản đã xóa."""

    def __init__(self, folder):
        self.path = os.path.join(folder, "permission_undo.json")

    def read(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            log.warning("Hoàn tác quyền: %s hỏng, coi như chưa có", self.path)
            return None
        return data if isinstance(data, dict) and isinstance(data.get("users"), dict) else None

    def write(self, data):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, self.path)

    def clear(self):
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass


def source_keys(source):
    """Khóa của nguồn áp dụng: gói cho tài khoản mới, hoặc quyền đã lưu của một client đang dùng."""
    if source == DEFAULT_SOURCE:
        return {k for k, (_, default) in _switches().items() if default and grantable(k)}
    user = db.session.get(User, source) if isinstance(source, int) and not isinstance(source, bool) else None
    if user is None or user.role != "client" or user.status != "active":
        raise ValueError('source phải là "default" hoặc id một tài khoản người dùng đang dùng')
    return {k for k in granted(user.id) if k in BY_KEY and grantable(k)}


def _plan(source, mode):
    """[(user, quyền mới, khóa thêm, khóa bớt)] cho mọi client đang dùng, trừ chính tài khoản nguồn. Chờ duyệt, bị từ chối, bị khóa
    thì không đụng: người chờ duyệt nhận gói lúc duyệt."""
    if mode not in MODES:
        raise ValueError("mode phải là add hoặc replace")
    keys = source_keys(source)
    users = db.session.scalars(select(User).where(User.role == "client", User.status == "active", User.id != (
        0 if source == DEFAULT_SOURCE else source)).order_by(User.id)).all()
    out = []
    for user in users:
        have = granted(user.id)
        new = have | keys if mode == "add" else keys
        out.append((user, new, new - have, have - new))
    return out


def _summary(plan):
    """Số liệu để admin xem trước: bao nhiêu người được thêm, bị bớt, và từng mục đổi ở bao nhiêu người."""
    items = [{"key": k, "label": label(k), "kind": BY_KEY[k]["kind"], "needs": BY_KEY[k].get("needs", []), "add": sum(k in add for _, _, add, _ in plan),
              "remove": sum(k in gone for _, _, _, gone in plan)} for k in BY_KEY]
    return {"total": len(plan), "changed": sum(bool(add or gone) for _, _, add, gone in plan),
            "added_users": sum(bool(add) for _, _, add, _ in plan), "removed_users": sum(bool(gone) for _, _, _, gone in plan),
            "items": [x for x in items if x["add"] or x["remove"]]}


def preview_all(source, mode):
    return _summary(_plan(source, mode))


def apply_all(source, mode, admin, undo):
    """Chép quyền của nguồn cho mọi client đang dùng, một giao dịch: lỗi giữa chừng thì không ai bị đổi."""
    with _apply_lock:
        plan = _plan(source, mode)
        changed = [p for p in plan if p[2] or p[3]]
        if changed:  # không đổi ai thì giữ bản hoàn tác của lần trước
            for user, new, _, _ in changed:
                _write(user, new, admin)
            db.session.flush()
            undo.write({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": source, "mode": mode,
                        "users": {str(u.id): {"created": str(u.created_at), "add": sorted(add), "remove": sorted(gone)}
                                  for u, _, add, gone in changed}})
            try:
                db.session.commit()
            except Exception:
                undo.clear()  # chưa ai bị đổi: để lại bản này thì bấm Hoàn tác sẽ sửa sai
                raise
            forget()
        return _summary(plan)


def undo_all(admin, undo):
    """Trả lại đúng phần lần áp dụng gần nhất đã đổi. Trả số tài khoản được trả lại (tài khoản đã xóa thì bỏ qua)."""
    with _apply_lock:
        data = undo.read()
        if data is None:
            raise ValueError("Không có lần áp dụng nào để hoàn tác")
        n = 0
        for uid, change in data["users"].items():
            user = db.session.get(User, int(uid))
            if user is None or str(user.created_at) != change["created"]:
                continue
            _write(user, (granted(user.id) - set(change["add"])) | (set(change["remove"]) & ALL_KEYS), admin)
            n += 1
        db.session.commit()
        undo.clear()
        forget()
        return n


def undo_info(undo):
    """Lần áp dụng gần nhất còn hoàn tác được, cho trang Quản trị; không có thì None."""
    data = undo.read()
    if data is None:
        return None
    source = data.get("source")
    user = db.session.get(User, source) if isinstance(source, int) else None
    name = "gói cho tài khoản mới" if source == DEFAULT_SOURCE else user.email if user else "một tài khoản đã xóa"
    return {"at": data.get("at"), "mode": data.get("mode"), "source": name, "users": len(data["users"])}


def catalog(user=None):
    """Danh mục cho admin: mỗi mục kèm công tắc chung, số client đã được cấp; có user thì thêm granted (user đã được cấp chưa)."""
    switches = _switches()
    counts = dict(db.session.execute(
        select(UserPermission.perm, func.count()).join(User, User.id == UserPermission.user_id)
        .where(User.role == "client").group_by(UserPermission.perm)
    ).all())
    clients = db.session.scalar(select(func.count()).select_from(User).where(User.role == "client"))
    counts.update({k: clients - counts.get(OFF + k, 0) for k in SHOWN})
    have = granted(user.id) if user is not None else set()
    out = []
    for entry in CATALOG:
        k = entry["key"]
        item = {"key": k, "kind": entry["kind"], "section": SECTIONS[entry["kind"]], "label": entry["label"],
                "core": bool(entry.get("core")), "grantable": grantable(k), "note": entry.get("note"),
                "needs": entry.get("needs", []), "tabs": tabs_of(k), "enabled": switches[k][0], "default_grant": switches[k][1],
                "clients": counts.get(k, 0)}
        if user is not None:
            item["granted"] = user.role == "admin" or k in have
        out.append(item)
    return out


def user_view(user):
    """Quyền gửi cho trang (window.STOCKBOARD_USER.perms) và /api/auth/me."""
    return sorted(allowed_keys(user))
