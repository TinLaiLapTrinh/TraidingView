"""Trang Quản lý danh mục (trang quản trị): đọc, ghi database và gom dữ liệu cho các phép tính ở services/portfolio.py.

Thiết kế người dùng chốt 26/12/2026:
- Khách chỉ có mã (KH001) và ghi chú. Mã khách giữ người dùng sửa trực tiếp (client_positions), không có sổ giao dịch.
- Giá và tín hiệu: nến ngày trong bảng candles (đồng, giá điều chỉnh, cùng nguồn với các chức năng khác), không gọi mạng.
- Ghi chú mã (portfolio_symbol_notes) dùng chung cho mọi khách. Việc cần xử lý (portfolio_tasks): người dùng tự xếp thứ tự,
  sửa và xóa tùy ý.
- Xóa khách xóa hết mã và việc gắn với khách. Xóa tường minh vì SQLite không bật khóa ngoại.
"""

import re
import time
from datetime import date

from sqlalchemy import delete, func, select

from .. import db
from ..models import Candle, Client, ClientPosition, PortfolioTask, Symbol, SymbolNote
from . import portfolio as pf
from . import portfolio_rules as R

DAY = 86400
CODE_RE = re.compile(r"^[A-Z0-9_.-]{2,32}$")
SYMBOL_RE = re.compile(r"^[A-Z0-9]{1,20}$")
MAX_PRICE = 1e9  # đồng: chặn số nhập nhầm (giá cổ phiếu cao nhất cỡ vài trăm nghìn đồng)
MAX_QTY = 10 ** 12
CLIENT_FIELDS = {"code", "note"}
POSITION_FIELDS = {"symbol", "qty", "avg_cost", "stop_loss", "take_profit", "note"}
TASK_FIELDS = {"title", "content", "client_id", "symbol", "due_date", "status"}
TASK_STATUS_NAMES = dict(R.TASK_STATUSES)


# ---------- Kiểm tra dữ liệu vào ----------

def _only(data, allowed):
    if not isinstance(data, dict):
        raise ValueError("Dữ liệu gửi lên phải là JSON object")
    extra = sorted(set(data) - allowed)
    if extra:
        raise ValueError(f"Trường không hỗ trợ: {', '.join(extra)}")


def _num(data, key, label, lo=None, hi=None, integer=False):
    v = data.get(key)
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        raise ValueError(f"{label} phải là số")
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{label} phải là số") from None
    if v != v or v in (float("inf"), float("-inf")):
        raise ValueError(f"{label} phải là số")
    if integer:
        if v != int(v):
            raise ValueError(f"{label} phải là số nguyên")
        v = int(v)
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        raise ValueError(f"{label} nằm ngoài khoảng cho phép")
    return v


def _text(data, key, label, max_len, required=False):
    v = data.get(key)
    if v is None:
        v = ""
    if not isinstance(v, str):
        raise ValueError(f"{label} phải là chữ")
    v = v.strip()
    if required and not v:
        raise ValueError(f"Thiếu {label.lower()}")
    if len(v) > max_len:
        raise ValueError(f"{label} dài quá {max_len} ký tự")
    return v or None


def _date(data, key, label):
    v = data.get(key)
    if v in (None, ""):
        return None
    try:
        return date.fromisoformat(str(v))
    except ValueError:
        raise ValueError(f"{label} phải có dạng YYYY-MM-DD") from None


def normalize_symbol(raw):
    """"hose:fpt", " FPT " -> "FPT". Sai dạng thì ValueError."""
    s = str(raw or "").strip().upper()
    if ":" in s:
        s = s.split(":", 1)[1]
    if not SYMBOL_RE.match(s):
        raise ValueError("Mã chứng khoán không hợp lệ")
    return s


def _symbol_rows(symbols):
    """{mã: dòng symbols}: dòng đang giao dịch, mới cập nhật đứng sau nên ghi đè (mã đổi sàn lấy sàn mới)."""
    if not symbols:
        return {}
    rows = db.session.scalars(select(Symbol).where(Symbol.symbol.in_(list(symbols))).order_by(Symbol.active, Symbol.updated_at))
    return {s.symbol: s for s in rows}


def _require_symbol(raw):
    sym = normalize_symbol(raw)
    if sym not in _symbol_rows([sym]):
        raise ValueError(f"Không có mã {sym} trong danh sách mã")
    return sym


# ---------- Khách ----------

def get_client(cid):
    return db.session.get(Client, cid)


def client_public(c):
    return {"id": c.id, "code": c.code, "note": c.note}


def _code(data):
    code = str(data.get("code") or "").strip().upper()
    if not CODE_RE.match(code):
        raise ValueError("Mã khách 2–32 ký tự: chữ không dấu, số, dấu chấm, gạch ngang, gạch dưới (ví dụ KH001)")
    return code


def _unique_code(code, cid=None):
    other = db.session.scalar(select(Client).where(Client.code == code))
    if other is not None and other.id != cid:
        raise ValueError(f"Đã có khách mã {code}")


def create_client(data):
    _only(data, CLIENT_FIELDS)
    code = _code(data)
    _unique_code(code)
    c = Client(code=code, note=_text(data, "note", "Ghi chú", R.NOTE_MAX))
    db.session.add(c)
    db.session.commit()
    return c


def update_client(c, data):
    _only(data, CLIENT_FIELDS)
    if "code" in data:
        code = _code(data)
        _unique_code(code, c.id)
        c.code = code
    if "note" in data:
        c.note = _text(data, "note", "Ghi chú", R.NOTE_MAX)
    db.session.commit()
    return c


def delete_client(c, confirm):
    """Xóa khách cùng mọi mã và việc gắn với khách. confirm phải là đúng mã khách."""
    if str(confirm or "").strip().upper() != c.code:
        raise ValueError(f"Gõ đúng mã khách {c.code} để xác nhận xóa")
    positions = db.session.execute(delete(ClientPosition).where(ClientPosition.client_id == c.id)).rowcount
    tasks = db.session.execute(delete(PortfolioTask).where(PortfolioTask.client_id == c.id)).rowcount
    db.session.delete(c)
    db.session.commit()
    return {"positions": positions, "tasks": tasks}


# ---------- Mã khách giữ ----------

def get_position(pid):
    return db.session.get(ClientPosition, pid)


def position_fields(p):
    return {"id": p.id, "client_id": p.client_id, "symbol": p.symbol, "qty": p.qty, "avg_cost": p.avg_cost,
            "stop_loss": p.stop_loss, "take_profit": p.take_profit, "note": p.note}


def _apply_position(p, data):
    if "qty" in data:
        p.qty = _num(data, "qty", "Khối lượng", 0, MAX_QTY, integer=True)
    for key, label in (("avg_cost", "Giá vốn"), ("stop_loss", "Giá cắt lỗ"), ("take_profit", "Giá chặn lãi")):
        if key in data:
            v = _num(data, key, label, 0, MAX_PRICE)
            if v == 0:
                raise ValueError(f"{label} phải lớn hơn 0 (bỏ trống nếu chưa có)")
            setattr(p, key, v)
    if "note" in data:
        p.note = _text(data, "note", "Ghi chú", R.POSITION_NOTE_MAX)


def _unique_position(client_id, sym, pid=None):
    other = db.session.scalar(select(ClientPosition).where(ClientPosition.client_id == client_id, ClientPosition.symbol == sym))
    if other is not None and other.id != pid:
        raise ValueError(f"Khách đã có mã {sym}: sửa dòng đó")


def add_position(c, data):
    _only(data, POSITION_FIELDS)
    sym = _require_symbol(data.get("symbol"))
    _unique_position(c.id, sym)
    p = ClientPosition(client_id=c.id, symbol=sym)
    _apply_position(p, data)
    db.session.add(p)
    db.session.commit()
    return p


def update_position(p, data):
    _only(data, POSITION_FIELDS)
    if "symbol" in data:
        sym = _require_symbol(data.get("symbol"))
        _unique_position(p.client_id, sym, p.id)
        p.symbol = sym
    _apply_position(p, data)
    db.session.commit()
    return p


def delete_position(p):
    db.session.delete(p)
    db.session.commit()


# ---------- Ghi chú mã (tab Tổng hợp) ----------

def notes_map():
    return {n.symbol: n.note for n in db.session.scalars(select(SymbolNote))}


def set_note(raw_symbol, data):
    """{"note": "..."}; để trống thì xóa ghi chú. Trả ghi chú sau khi lưu (None khi đã xóa)."""
    _only(data, {"note"})
    sym = normalize_symbol(raw_symbol)
    text = _text(data, "note", "Ghi chú", R.NOTE_MAX)
    row = db.session.get(SymbolNote, sym)
    if text is None:
        if row is not None:
            db.session.delete(row)
    elif row is None:
        db.session.add(SymbolNote(symbol=sym, note=text))
    else:
        row.note = text
    db.session.commit()
    return sym, text


# ---------- Việc cần xử lý ----------

def get_task(tid):
    return db.session.get(PortfolioTask, tid)


def task_public(t, codes=None):
    if codes is None:
        c = get_client(t.client_id) if t.client_id else None
        code = c.code if c else None
    else:
        code = codes.get(t.client_id)
    return {"id": t.id, "title": t.title, "content": t.content, "client_id": t.client_id, "client_code": code,
            "symbol": t.symbol, "due_date": t.due_date.isoformat() if t.due_date else None, "status": t.status,
            "status_name": TASK_STATUS_NAMES.get(t.status), "position": t.position,
            "updated_at": t.updated_at.isoformat() if t.updated_at else None}


def list_tasks():
    codes = {c.id: c.code for c in db.session.scalars(select(Client))}
    rows = db.session.scalars(select(PortfolioTask).order_by(PortfolioTask.position, PortfolioTask.id))
    return [task_public(t, codes) for t in rows]


def _apply_task(t, data):
    if "title" in data or t.title is None:
        t.title = _text(data, "title", "Tiêu đề", R.TASK_TITLE_MAX, required=True)
    if "content" in data:
        t.content = _text(data, "content", "Nội dung", R.NOTE_MAX)
    if "client_id" in data:
        cid = _num(data, "client_id", "Khách", 1, integer=True)
        if cid is not None and get_client(cid) is None:
            raise ValueError("Không tìm thấy khách")
        t.client_id = cid
    if "symbol" in data:
        t.symbol = normalize_symbol(data["symbol"]) if data["symbol"] not in (None, "") else None
    if "due_date" in data:
        t.due_date = _date(data, "due_date", "Hạn")
    if "status" in data:
        status = data["status"] or R.TASK_DEFAULT_STATUS
        if status not in TASK_STATUS_NAMES:
            raise ValueError(f"Trạng thái phải là một trong: {', '.join(TASK_STATUS_NAMES)}")
        t.status = status


def create_task(data):
    """Việc mới đứng đầu danh sách."""
    _only(data, TASK_FIELDS)
    t = PortfolioTask(status=R.TASK_DEFAULT_STATUS)
    _apply_task(t, data)
    top = db.session.scalar(select(func.min(PortfolioTask.position)))
    t.position = (top if top is not None else 1) - 1
    db.session.add(t)
    db.session.commit()
    return t


def update_task(t, data):
    _only(data, TASK_FIELDS)
    _apply_task(t, data)
    db.session.commit()
    return t


def delete_task(t):
    db.session.delete(t)
    db.session.commit()


def reorder_tasks(data):
    """{"ids": [id, ...]} theo thứ tự mới từ trên xuống; việc không có trong danh sách xếp sau, giữ thứ tự cũ."""
    _only(data, {"ids"})
    ids = data.get("ids")
    if not isinstance(ids, list) or any(isinstance(i, bool) or not isinstance(i, int) for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("ids phải là danh sách mã việc, không trùng")
    rows = list(db.session.scalars(select(PortfolioTask).order_by(PortfolioTask.position, PortfolioTask.id)))
    by_id = {t.id: t for t in rows}
    unknown = [i for i in ids if i not in by_id]
    if unknown:
        raise ValueError(f"Không có việc: {', '.join(map(str, unknown))}")
    ordered = [by_id[i] for i in ids] + [t for t in rows if t.id not in set(ids)]
    for pos, t in enumerate(ordered):
        t.position = pos
    db.session.commit()
    return list_tasks()


# ---------- Tín hiệu và bảng tổng ----------

def _candles(symbols, now=None):
    """{mã: [{time, high, low, close}] cũ -> mới} trong HISTORY_DAYS ngày lịch gần nhất."""
    out = {s: [] for s in symbols}
    if not symbols:
        return out
    start = int(now or time.time()) - R.HISTORY_DAYS * DAY
    rows = db.session.execute(select(Candle.symbol, Candle.time, Candle.high, Candle.low, Candle.close)
                              .where(Candle.symbol.in_(list(symbols)), Candle.time >= start)
                              .order_by(Candle.symbol, Candle.time))
    for sym, t, h, lo, c in rows:
        out[sym].append({"time": t, "high": h, "low": lo, "close": c})
    return out


def board(now=None):
    """Mọi thứ trang cần (trừ việc cần xử lý): khách và mã từng khách, bảng tổng hợp, tín hiệu chi tiết từng mã."""
    clients = list(db.session.scalars(select(Client).order_by(Client.code)))
    positions = list(db.session.scalars(select(ClientPosition).order_by(ClientPosition.symbol)))
    symbols = sorted({p.symbol for p in positions})
    candles = _candles(symbols, now)
    meta = _symbol_rows(symbols)
    techs = {sym: pf.technical(candles[sym]) for sym in symbols}

    dates = [t["date"] for t in techs.values() if t["date"]]
    data_date = max(dates) if dates else None
    for sym, t in techs.items():
        m = meta.get(sym)
        t.update(symbol=sym, ticker=m.ticker if m else None, name=m.name if m else None, stale=False)
        if t["date"] and t["date"] < data_date:
            t["stale"] = True
            t["notes"].insert(0, f"Nến cuối ngày {date.fromisoformat(t['date']):%d/%m/%Y}, cũ hơn phiên "
                                 f"{date.fromisoformat(data_date):%d/%m/%Y} của các mã khác")

    codes = {c.id: c.code for c in clients}
    by_client = {c.id: [] for c in clients}
    agg_rows = []
    for p in positions:
        fields = position_fields(p)
        view = pf.position_view(fields, techs.get(p.symbol))
        t = techs.get(p.symbol) or {}
        row = {**fields, "ticker": t.get("ticker"), "name": t.get("name"), "change_pct": t.get("change_pct"), **view}
        by_client.setdefault(p.client_id, []).append(row)
        agg_rows.append({"client_id": p.client_id, "client_code": codes.get(p.client_id, "?"), "symbol": p.symbol,
                         "qty": p.qty, "avg_cost": p.avg_cost, "view": view})

    out_clients = []
    for c in clients:
        rows = by_client.get(c.id, [])
        counts = {}
        for r in rows:
            if r["level"]:
                counts[r["level"]] = counts.get(r["level"], 0) + 1
        values = [r["value"] for r in rows if r["value"] is not None]
        out_clients.append({**client_public(c), "positions": rows, "level_counts": counts,
                            "value": sum(values) if values else None})

    summary = pf.aggregate(agg_rows, techs, notes_map())
    for s in summary:
        t = techs.get(s["symbol"]) or {}
        s.update(ticker=t.get("ticker"), name=t.get("name"), change_pct=t.get("change_pct"))
    return {"data_date": data_date, "clients": out_clients, "symbols": summary, "signals": techs}
