"""Nhập, xuất dữ liệu trang Quản lý danh mục bằng file Excel hoặc CSV (người dùng yêu cầu 31/12/2026).

Xuất: một file .xlsx bốn sheet: Khách, Mã giữ, Sổ lệnh, NAV. Hai sheet đầu nhập lại được; Sổ lệnh và NAV chỉ để xem, lưu trữ.
Nhập: đọc sheet Khách (tiền, dư nợ) và Mã giữ. File xuất từ công ty chứng khoán cũng dùng được nếu có cột mã chứng khoán và khối lượng:
tên cột so không dấu theo ALIASES, dòng tiêu đề không cần là dòng đầu; file không có cột mã khách thì gán cho khách đang chọn.

Luật nhập:
- Luôn xem trước (plan) rồi mới ghi. Còn một dòng lỗi là không ghi gì: tránh danh mục nửa cũ nửa mới.
- Ô trống giữ số cũ. Kiểu "gộp" không xóa mã nào; kiểu "thay" xóa mã của khách CÓ trong file mà file không nhắc tới.
- Coi như chuyển tiền, chuyển chứng khoán vào ra: phần NAV chênh ghi thành nạp/rút (flow), không tính lãi lỗ, giống sửa tay.
- Giá là đồng. File ghi nghìn đồng (24,3) thì người dùng chọn đơn vị; thấy giá có vẻ sai đơn vị thì báo lỗi, không tự nhân.
"""

import csv
import io
import re
import unicodedata

from sqlalchemy import select

from .. import db
from ..models import Client, ClientNavSnapshot, ClientPosition, ClientTrade
from . import clients as C
from . import portfolio_rules as R
from . import xlsx_lite

MAX_FILE = 3 * 1024 * 1024  # byte
MODES = ("merge", "replace")
UNITS = (1, 1000)
HEADER_SCAN = 20  # dòng đầu file tìm tiêu đề: file công ty chứng khoán thường có vài dòng tên, ngày ở trên

CLIENT_COLS = (("code", "Mã khách"), ("cash_normal", "Tiền TK thường"), ("cash_margin", "Tiền TK margin"),
               ("margin_debt", "Dư nợ margin"), ("note", "Ghi chú"))
POSITION_COLS = (("code", "Mã khách"), ("account", "Tiểu khoản"), ("symbol", "Mã CP"), ("qty", "Khối lượng"), ("avg_cost", "Giá vốn"),
                 ("stop_loss", "Cắt lỗ"), ("take_profit", "Chặn lãi"), ("note", "Ghi chú"))
# Cột chỉ để xem trong file xuất, lúc nhập bỏ qua
EXTRA_COLS = ("Giá", "Giá trị", "Lãi/lỗ", "Lãi/lỗ %", "Tỷ trọng NAV %", "Ngành", "Tín hiệu")
# Tên cột đã bỏ dấu, viết thường, bỏ ký tự lạ
ALIASES = {
    "code": ("ma khach", "ma khach hang", "khach", "khach hang", "ma kh", "client", "account code"),
    "account": ("tieu khoan", "tk", "loai tk", "loai tieu khoan"),
    "symbol": ("ma cp", "ma ck", "ma", "ma chung khoan", "ma co phieu", "chung khoan", "symbol", "ticker"),
    "qty": ("khoi luong", "kl", "so luong", "sl", "tong kl", "tong khoi luong", "so du", "qty", "quantity"),
    "avg_cost": ("gia von", "gia von bq", "gia von tb", "gia tb", "gia mua tb", "gia mua", "gia mua binh quan", "gia von binh quan",
                 "gia binh quan", "avg cost", "cost"),
    "stop_loss": ("cat lo", "gia cat lo", "stop loss"),
    "take_profit": ("chan lai", "gia chan lai", "chot loi", "take profit"),
    "note": ("ghi chu", "note"),
    "cash_normal": ("tien tk thuong", "tien thuong", "tien mat", "tien", "cash"),
    "cash_margin": ("tien tk margin", "tien margin"),
    "margin_debt": ("du no margin", "du no", "no margin", "debt"),
}
PRICES = ("avg_cost", "stop_loss", "take_profit")
LABELS = dict(POSITION_COLS) | dict(CLIENT_COLS)


def fold(text):
    """'Mã Khách (*)' -> 'ma khach'."""
    s = unicodedata.normalize("NFD", str(text or "").replace("đ", "d").replace("Đ", "D"))
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


FIELD_OF = {name: field for field, names in ALIASES.items() for name in names}


def number(raw):
    """Số từ ô Excel hoặc chữ kiểu Việt Nam, kiểu Mỹ: '24.300' -> 24300, '1.234.567,5', '24,3' -> 24.3. Trống: None. Sai: ValueError."""
    if raw is None or isinstance(raw, (int, float)):
        return raw
    s = re.sub(r"[\s\u00a0₫đ%]|vnd", "", str(raw), flags=re.I)
    if s in ("", "-", "—"):
        return None
    if re.fullmatch(r"[-+]?\d{1,3}(\.\d{3})+|[-+]?\d{1,3}(,\d{3})+", s):
        return float(re.sub(r"[.,]", "", s))
    if "." in s and "," in s:  # dấu đứng sau cùng là dấu lẻ
        thousand = "." if s.rfind(",") > s.rfind(".") else ","
        s = s.replace(thousand, "")
    s = s.replace(",", ".")
    if not re.fullmatch(r"[-+]?\d+(\.\d+)?", s):
        raise ValueError(f"“{raw}” không phải là số")
    return float(s)


# ---------- Xuất ----------

def export(board, client_id=None):
    """bytes của file .xlsx từ bảng tổng (clients.board()); client_id: chỉ một khách."""
    chosen = [c for c in board["clients"] if client_id is None or c["id"] == client_id]
    codes = {c["id"]: c["code"] for c in chosen}
    people = [[c[k] for k, _ in CLIENT_COLS] for c in chosen]
    held = [[c["code"], p["account_name"], p["symbol"], p["qty"], p["avg_cost"], p["stop_loss"], p["take_profit"], p["note"],
             p["close"], p["value"], p["pnl"], p["pnl_pct"], p["weight_pct"], p["sector"], p["level_name"]]
            for c in chosen for p in c["positions"]]
    trades = [[codes[t.client_id], t.trade_date.isoformat(), R.ACCOUNT_NAMES.get(t.account), C.SIDE_NAMES.get(t.side), t.symbol, t.qty,
               t.price, t.fee, t.cost_basis, t.realized_pnl, t.note]
              for t in db.session.scalars(select(ClientTrade).order_by(ClientTrade.trade_date, ClientTrade.id)) if t.client_id in codes]
    navs = [[codes[s.client_id], s.day.isoformat(), s.nav, s.cash, s.stock_value, s.margin_debt, s.flow]
            for s in db.session.scalars(select(ClientNavSnapshot).order_by(ClientNavSnapshot.client_id, ClientNavSnapshot.day))
            if s.client_id in codes]
    return xlsx_lite.write([
        ("Khách", [n for _, n in CLIENT_COLS], people),
        ("Mã giữ", [n for _, n in POSITION_COLS] + list(EXTRA_COLS), held),
        ("Sổ lệnh", ["Mã khách", "Ngày", "Tiểu khoản", "Lệnh", "Mã CP", "Khối lượng", "Giá", "Phí, thuế", "Giá vốn lúc bán",
                     "Lãi/lỗ đã chốt", "Ghi chú"], trades),
        ("NAV", ["Mã khách", "Phiên", "NAV", "Tiền", "Giá trị cổ phiếu", "Dư nợ", "Nạp/rút"], navs),
    ])


def template():
    """File mẫu để điền: đúng tên cột, mỗi sheet một dòng ví dụ (giá là đồng)."""
    return xlsx_lite.write([
        ("Khách", [n for _, n in CLIENT_COLS], [["KH001", 50_000_000, None, None, "Dòng ví dụ, xóa trước khi nhập"]]),
        ("Mã giữ", [n for _, n in POSITION_COLS], [["KH001", "TK thường", "FPT", 1000, 100_000, 93_000, 120_000, None]]),
    ])


# ---------- Đọc file ----------

def _tables(name, data):
    """[(tên sheet, [dòng])] từ file .xlsx hoặc .csv (phẩy, chấm phẩy, tab; UTF-8 hoặc bảng mã Windows tiếng Việt)."""
    if data[:2] == b"PK":
        return xlsx_lite.read(data)
    if data[:4] == b"\xd0\xcf\x11\xe0":
        raise ValueError("File .xls đời cũ chưa đọc được: mở bằng Excel rồi lưu lại dạng .xlsx")
    text = None
    for enc in ("utf-8-sig", "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "cp1258"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None or "\x00" in text:
        raise ValueError("Không đọc được file: cần .xlsx hoặc .csv")
    lines = [ln for ln in text.splitlines() if ln.strip()][:HEADER_SCAN]
    sep = max(";\t,", key=lambda ch: max((ln.count(ch) for ln in lines), default=0))
    rows = [[c.strip() or None for c in r] for r in csv.reader(io.StringIO(text), delimiter=sep)]
    if len(rows) > xlsx_lite.MAX_ROWS:
        raise ValueError(f"File quá {xlsx_lite.MAX_ROWS} dòng")
    return [(name or "CSV", rows)]


def _records(rows):
    """Tìm dòng tiêu đề rồi trả (tập trường có cột, [(số dòng trong file, {trường: ô})]); không thấy tiêu đề thì (rỗng, [])."""
    best, at = {}, None
    for i, row in enumerate(rows[:HEADER_SCAN]):
        cols = {}
        for j, cell in enumerate(row):
            field = FIELD_OF.get(fold(cell)) if isinstance(cell, str) else None
            if field and field not in cols:
                cols[field] = j
        if len(cols) > len(best):
            best, at = cols, i
    if at is None or not ({"symbol", "code"} & set(best)) or len(best) < 2:
        return set(), []
    out = []
    for i, row in enumerate(rows[at + 1:], at + 2):
        rec = {f: row[j] if j < len(row) else None for f, j in best.items()}
        if any(v not in (None, "") for v in rec.values()):
            out.append((i, rec))
    return set(best), out


def _account_code(raw):
    if raw in (None, ""):
        return R.ACCOUNT_NORMAL
    s = fold(raw)
    if "margin" in s or "ky quy" in s:
        return R.ACCOUNT_MARGIN
    if s in ("thuong", "tk thuong", "co so", "tien mat", "cash", "normal"):
        return R.ACCOUNT_NORMAL
    raise ValueError(f"Tiểu khoản “{raw}” phải là {' hoặc '.join(R.ACCOUNT_NAMES.values())}")


# ---------- Xem trước, ghi ----------

def _state(client):
    return {k: getattr(client, k) for k, _ in CLIENT_COLS if k != "code"}


def plan(name, data, mode="merge", unit=1, client_code=None):
    """Đọc file, so với danh mục đang có, KHÔNG ghi gì. Trả {clients, rows, errors, notes, counts, ...}:

    clients: [{code, new, fields: {trường: số mới}, changes: [[tên, cũ, mới]]}]; rows: [{code, account, symbol, action, fields, changes}]
    với action "add" | "update" | "same" | "delete"; errors: ["Mã giữ, dòng 5: ..."]."""
    if mode not in MODES or unit not in UNITS:
        raise ValueError("Kiểu nhập hoặc đơn vị giá không hợp lệ")
    if not data:
        raise ValueError("File trống")
    if len(data) > MAX_FILE:
        raise ValueError(f"File quá {MAX_FILE // 1024 // 1024} MB")
    people, held, errors, notes = {}, {}, [], []
    for sheet, rows in _tables(name, data):
        fields, records = _records(rows)
        if "symbol" in fields and fold(sheet) not in ("so lenh", "nav"):
            for line, rec in records:
                _read(held, rec, f"{sheet}, dòng {line}", errors, client_code, unit)
        elif "code" in fields and fields & {"cash_normal", "cash_margin", "margin_debt", "note"} and fold(sheet) != "nav":
            for line, rec in records:
                _read_client(people, rec, f"{sheet}, dòng {line}", errors)
    if not people and not held and not errors:
        raise ValueError("Không thấy cột nào nhận ra được. Cần cột Mã CP và Khối lượng (thêm Mã khách nếu file có nhiều khách); "
                         "tải File mẫu để xem đúng tên cột")
    return _compare(people, held, errors, notes, mode)


def _read_client(people, rec, where, errors):
    try:
        code = C._code({"code": _text_code(rec.get("code"))})
        if code in people:
            raise ValueError(f"khách {code} có hai dòng")
        fields = {}
        for key, label in C.CASH_FIELDS:
            v = C._num({key: number(rec.get(key))}, key, label, 0, C.MAX_MONEY)
            if v is not None:
                fields[key] = v
        note = C._text({"note": _str(rec.get("note"))}, "note", "Ghi chú", R.NOTE_MAX)
        if note:
            fields["note"] = note
        people[code] = fields
    except ValueError as exc:
        errors.append(f"{where}: {exc}")


def _str(v):
    return None if v is None else str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)


_text_code = _str  # mã khách toàn số (12345) Excel đưa về 12345.0


def _read(held, rec, where, errors, client_code, unit):
    sym_raw = _str(rec.get("symbol"))
    if not sym_raw or fold(sym_raw) in ("tong", "tong cong", "total"):  # dòng cộng cuối bảng
        return
    try:
        code = _text_code(rec.get("code")) if rec.get("code") not in (None, "") else client_code
        if not code:
            raise ValueError("thiếu mã khách (file không có cột Mã khách thì chọn khách trước khi nhập)")
        code = C._code({"code": code})
        sym = C.normalize_symbol(sym_raw)
        key = (code, _account_code(rec.get("account")), sym)
        if key in held:
            raise ValueError(f"{sym} của khách {code} có hai dòng cùng tiểu khoản")
        fields = {}
        for f in ("qty", *PRICES):
            v = number(rec.get(f))
            if v is not None and f in PRICES:
                v = round(v * unit, 4)
                if v == 0:  # file công ty chứng khoán hay ghi 0 khi không có giá vốn
                    v = None
            if v is not None:
                fields[f] = v
        note = _str(rec.get("note"))
        if note:
            fields["note"] = note
        C._apply_position(ClientPosition(), fields)  # cùng luật kiểm tra với sửa tay
        if "qty" in fields:
            fields["qty"] = int(fields["qty"])
        held[key] = (where, fields)
    except ValueError as exc:
        errors.append(f"{where}: {exc}")


def _compare(people, held, errors, notes, mode):
    codes = set(people) | {k[0] for k in held}
    existing = {c.code: c for c in db.session.scalars(select(Client).where(Client.code.in_(codes)))} if codes else {}
    by_key = {}
    ids = {c.id: c.code for c in existing.values()}
    if ids:
        for p in db.session.scalars(select(ClientPosition).where(ClientPosition.client_id.in_(ids))):
            by_key[(ids[p.client_id], p.account or R.ACCOUNT_NORMAL, p.symbol)] = p
    known = C._symbol_rows({k[2] for k in held})
    closes = C._last_closes({k[2] for k in held})

    out_clients = []
    for code in sorted(codes):
        c, fields = existing.get(code), people.get(code, {})
        old = _state(c) if c else {}
        changes = [[LABELS[k], old.get(k), v] for k, v in fields.items() if old.get(k) != v]
        out_clients.append({"code": code, "new": c is None, "fields": fields, "changes": changes})
    rows = []
    for key in sorted(held):
        where, fields = held[key]
        code, account, sym = key
        if sym not in known:
            errors.append(f"{where}: không có mã {sym} trong danh sách mã")
            continue
        close = closes.get(sym, (None, None))[1]
        odd = next((LABELS[f] for f in PRICES if close and f in fields and not close / 100 < fields[f] < close * 100), None)
        if odd:
            errors.append(f"{where}: {odd.lower()} {sym} lệch giá thị trường trên 100 lần, có vẻ sai đơn vị: đổi ô Đơn vị giá")
            continue
        p = by_key.get(key)
        old = {f: getattr(p, f) for f in ("qty", *PRICES, "note")} if p else {}
        changes = [[LABELS[f], old.get(f), v] for f, v in fields.items() if old.get(f) != v]
        rows.append({"code": code, "account": account, "account_name": R.ACCOUNT_NAMES[account], "symbol": sym, "fields": fields,
                     "action": "add" if p is None else "update" if changes else "same", "changes": changes})
    if mode == "replace":
        in_file = {k[0] for k in held}  # khách chỉ có dòng tiền thì không đụng mã: file có thể chỉ để cập nhật tiền
        for key, p in sorted(by_key.items()):
            if key[0] in in_file and key not in held:
                rows.append({"code": key[0], "account": key[1], "account_name": R.ACCOUNT_NAMES[key[1]], "symbol": key[2], "fields": {},
                             "action": "delete", "changes": [[LABELS["qty"], p.qty, None]]})
    counts = {a: sum(1 for r in rows if r["action"] == a) for a in ("add", "update", "same", "delete")}
    counts["clients_new"] = sum(1 for c in out_clients if c["new"])
    counts["cash"] = sum(1 for c in out_clients if c["changes"])
    changed = any(counts[k] for k in ("add", "update", "delete", "clients_new", "cash"))
    if not changed and not errors:
        notes.append("File giống dữ liệu đang có, không có gì để ghi")
    return {"clients": out_clients, "rows": rows, "errors": errors, "notes": notes, "counts": counts, "can_apply": changed and not errors}


def apply(name, data, mode="merge", unit=1, client_code=None):
    """Đọc lại file, so lại với danh mục lúc này rồi ghi tất cả trong một lần (lỗi thì không ghi gì). Trả counts."""
    p = plan(name, data, mode, unit, client_code)
    if p["errors"]:
        raise ValueError(f"File còn {len(p['errors'])} lỗi, chưa ghi gì. {p['errors'][0]}")
    if not p["can_apply"]:
        raise ValueError("File giống dữ liệu đang có, không có gì để ghi")
    try:
        for item in p["clients"]:
            rows = [r for r in p["rows"] if r["code"] == item["code"] and r["action"] != "same"]
            if not (rows or item["changes"] or item["new"]):
                continue
            c = db.session.scalar(select(Client).where(Client.code == item["code"]))
            if c is None:
                c = Client(code=item["code"])
                db.session.add(c)
                db.session.flush()
            flow = -C._nav_cash(c)
            for key, value in item["fields"].items():
                setattr(c, key, value)
            flow += C._nav_cash(c)
            for r in rows:
                pos = C._find_position(c.id, r["account"], r["symbol"])
                before = C._value(r["symbol"], pos.qty) if pos else 0.0
                if r["action"] == "delete":
                    db.session.delete(pos)
                    flow -= before
                    continue
                if pos is None:
                    pos = ClientPosition(client_id=c.id, account=r["account"], symbol=r["symbol"])
                    db.session.add(pos)
                C._apply_position(pos, r["fields"])
                flow += C._value(r["symbol"], pos.qty) - before
            db.session.flush()
            C._snapshot(c, flow=flow)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return p["counts"]
