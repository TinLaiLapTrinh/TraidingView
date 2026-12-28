"""Bộ lọc người dùng đã lưu, dùng chung cho trang Bộ lọc, trang Tín hiệu và trang Quản lý danh mục (app.extensions["saved_filters"]).

Người dùng yêu cầu 26/12/2026: lưu bộ lọc theo thứ tự đánh số, đổi tên được như các nhóm chỉ báo, trình bày gọn trong một bảng nhỏ
hiện bằng popup; dùng được cho các chức năng khác (người dùng chọn Tín hiệu và Quản lý danh mục), lưu trên server.

Lưu ở instance/saved_filters.json (cùng kiểu instance/signals.json, không cần bảng database):

    {"version": 1, "seq": 3, "uses": {"signals": 2, "portfolio": null},
     "items": [{"id": 1, "name": "Bộ lọc 1", "spec": {...}, "created": "...", "updated": "..."}, ...]}

- Thứ tự trong `items` là số thứ tự hiện trên giao diện (1, 2, 3...); kéo lên xuống thì đổi thứ tự, `id` giữ nguyên.
- `id` không dùng lại sau khi xóa (seq tăng dần), để trang đang mở không lỡ áp bộ lọc khác cùng số.
- Tên mặc định "Bộ lọc N", N là số nhỏ nhất chưa có trong các tên dạng đó (như "Nhóm N" của nhóm chỉ báo).
- `uses`: bộ lọc đang dùng cho từng chức năng (mỗi chức năng một bộ lọc, hoặc null). Xóa bộ lọc thì bỏ luôn ở đây.
  signals: trang Tín hiệu lọc thêm ứng viên điểm mua bằng bộ lọc này (spec_for("signals")).
  portfolio: trang Quản lý danh mục đánh dấu mã đạt / không đạt bộ lọc này.
- spec đã qua filters.normalize_spec lúc lưu (bỏ name, limit); tiêu chí về sau bị bỏ thì lúc chạy báo lỗi 400 chứ không âm thầm bỏ qua.

Có đăng nhập (người dùng chốt 28/12/2026: mỗi người một bản riêng): admin dùng file chung ở trên (trang Tín hiệu quét bằng bộ lọc
admin chọn); mỗi client một file instance/users/u<id>/saved_filters.json (SavedFilterBook), không chọn bộ lọc cho Tín hiệu hay
Quản lý danh mục được vì hai chức năng đó dùng chung cho mọi người.
"""

import json
import logging
import os
import re
import shutil
import threading
from datetime import datetime, timezone

log = logging.getLogger(__name__)

FILE_NAME = "saved_filters.json"
VERSION = 1
MAX_SAVED = 30  # như giới hạn cũ của bộ lọc lưu trong trình duyệt
NAME_MAX = 60
DEFAULT_NAME = "Bộ lọc"
USES = {"signals": "Tín hiệu", "portfolio": "Quản lý danh mục"}
SPEC_KEYS = ("conditions", "logic", "min_match", "exchanges", "groups")  # phần của spec được lưu (tên lưu riêng, giới hạn do nơi chạy chọn)


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clean_name(name):
    return re.sub(r"\s+", " ", name).strip()[:NAME_MAX] if isinstance(name, str) else ""


class SavedFilters:
    def __init__(self, folder, uses=USES):
        self.path = os.path.join(folder, FILE_NAME)
        self.uses = dict(uses)  # chức năng chọn được bộ lọc (client: không có)
        self._lock = threading.Lock()

    # ---------- File ----------
    def _read(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            data = {}
        except (OSError, ValueError):
            log.warning("Bộ lọc đã lưu: %s hỏng, coi như chưa có", self.path)
            data = {}
        if not isinstance(data, dict):
            data = {}
        items = [x for x in data.get("items") or [] if isinstance(x, dict) and isinstance(x.get("id"), int)
                 and isinstance(x.get("spec"), dict)]
        uses = data.get("uses") if isinstance(data.get("uses"), dict) else {}
        ids = {x["id"] for x in items}
        return {
            "version": VERSION,
            "seq": max([data.get("seq") if isinstance(data.get("seq"), int) else 0] + list(ids)),
            "uses": {k: uses.get(k) if uses.get(k) in ids else None for k in self.uses},
            "items": items,
        }

    def _write(self, data):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    # ---------- Đọc ----------
    def overview(self):
        """{items: [{id, no, name, spec, text, count, created, updated, uses: [chức năng]}], uses, max, functions}."""
        from .filters import describe, normalize_spec

        data = self._read()
        out = []
        for no, x in enumerate(data["items"], 1):
            try:
                text = describe(normalize_spec(x["spec"]))
            except ValueError as exc:
                text = f"Bộ lọc hỏng: {exc}"
            out.append({"id": x["id"], "no": no, "name": x.get("name") or f"{DEFAULT_NAME} {no}", "spec": x["spec"], "text": text,
                        "count": len(x["spec"].get("conditions") or []), "created": x.get("created"), "updated": x.get("updated"),
                        "uses": [k for k, v in data["uses"].items() if v == x["id"]]})
        return {"items": out, "uses": data["uses"], "max": MAX_SAVED, "functions": self.uses}

    def get(self, fid):
        """Bộ lọc theo id: {id, no, name, spec}; không có thì ValueError (400)."""
        data = self._read()
        for no, x in enumerate(data["items"], 1):
            if x["id"] == fid:
                return {"id": fid, "no": no, "name": x.get("name") or f"{DEFAULT_NAME} {no}", "spec": x["spec"]}
        raise ValueError(f"Không có bộ lọc đã lưu số {fid}")

    def spec_for(self, use):
        """Spec (kèm tên "3. Tên") của bộ lọc đang dùng cho chức năng `use`, hoặc None nếu chưa chọn."""
        fid = self._read()["uses"].get(use)
        if fid is None:
            return None
        item = self.get(fid)
        return {**item["spec"], "name": f"{item['no']}. {item['name']}"}

    # ---------- Ghi ----------
    @staticmethod
    def _spec(raw):
        from .filters import normalize_spec

        if not isinstance(raw, dict):
            raise ValueError("Thiếu bộ lọc (spec)")
        spec = normalize_spec(raw)
        return {k: spec[k] for k in SPEC_KEYS}

    @staticmethod
    def _default_name(items):
        used = {int(m.group(1)) for x in items if (m := re.fullmatch(rf"{DEFAULT_NAME} (\d+)", x.get("name") or ""))}
        n = 1
        while n in used:
            n += 1
        return f"{DEFAULT_NAME} {n}"

    def create(self, spec, name=None):
        spec = self._spec(spec)
        with self._lock:
            data = self._read()
            if len(data["items"]) >= MAX_SAVED:
                raise ValueError(f"Tối đa {MAX_SAVED} bộ lọc đã lưu: xóa bớt trước khi lưu mới")
            data["seq"] += 1
            item = {"id": data["seq"], "name": clean_name(name) or self._default_name(data["items"]), "spec": spec,
                    "created": _now(), "updated": _now()}
            data["items"].append(item)
            self._write(data)
        return self.get(item["id"])

    def update(self, fid, name=None, spec=None):
        """Đổi tên và/hoặc ghi đè điều kiện. Tên trống thì giữ tên cũ."""
        clean = self._spec(spec) if spec is not None else None
        with self._lock:
            data = self._read()
            item = next((x for x in data["items"] if x["id"] == fid), None)
            if item is None:
                raise ValueError(f"Không có bộ lọc đã lưu số {fid}")
            if clean_name(name):
                item["name"] = clean_name(name)
            if clean is not None:
                item["spec"] = clean
            item["updated"] = _now()
            self._write(data)
        return self.get(fid)

    def delete(self, fid):
        with self._lock:
            data = self._read()
            if not any(x["id"] == fid for x in data["items"]):
                raise ValueError(f"Không có bộ lọc đã lưu số {fid}")
            data["items"] = [x for x in data["items"] if x["id"] != fid]
            data["uses"] = {k: (None if v == fid else v) for k, v in data["uses"].items()}
            self._write(data)

    def reorder(self, ids):
        """Đặt lại thứ tự theo danh sách id (phải đủ mọi bộ lọc, không trùng)."""
        if not isinstance(ids, list) or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
            raise ValueError("ids phải là danh sách số")
        with self._lock:
            data = self._read()
            by_id = {x["id"]: x for x in data["items"]}
            if sorted(ids) != sorted(by_id):
                raise ValueError("Danh sách thứ tự phải gồm đúng mọi bộ lọc đã lưu, không trùng")
            data["items"] = [by_id[i] for i in ids]
            self._write(data)

    def set_uses(self, changes):
        """{"signals": id | null, "portfolio": id | null}: gửi chức năng nào đổi chức năng đó."""
        if not self.uses:
            raise ValueError("Chỉ quản trị viên chọn bộ lọc cho trang Tín hiệu, Quản lý danh mục (hai trang dùng chung cho mọi người)")
        if not isinstance(changes, dict) or not changes:
            raise ValueError("Gửi {\"signals\": số | null} hoặc {\"portfolio\": số | null}")
        bad = [k for k in changes if k not in self.uses]
        if bad:
            raise ValueError(f"Chức năng không có: {', '.join(bad)} (chọn {', '.join(self.uses)})")
        with self._lock:
            data = self._read()
            ids = {x["id"] for x in data["items"]}
            for key, fid in changes.items():
                if fid is not None and (isinstance(fid, bool) or not isinstance(fid, int) or fid not in ids):
                    raise ValueError(f"Không có bộ lọc đã lưu số {fid}")
                data["uses"][key] = fid
            self._write(data)
        return self._read()["uses"]


class SavedFilterBook:
    """Bộ lọc đã lưu riêng của từng client: mỗi người một SavedFilters (giữ lại để khóa ghi file của người đó dùng chung giữa các
    yêu cầu), file ở instance/users/u<id>/."""

    def __init__(self, instance_path):
        self.root = os.path.join(instance_path, "users")
        self._books, self._lock = {}, threading.Lock()

    def folder(self, user_id):
        return os.path.join(self.root, f"u{int(user_id)}")

    def get(self, user_id):
        with self._lock:
            book = self._books.get(user_id)
            if book is None:
                book = self._books[user_id] = SavedFilters(self.folder(user_id), uses={})
            return book

    def drop(self, user_id):
        """Xóa bộ lọc của tài khoản đã xóa."""
        with self._lock:
            self._books.pop(user_id, None)
        shutil.rmtree(self.folder(user_id), ignore_errors=True)
