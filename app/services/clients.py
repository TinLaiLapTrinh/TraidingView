"""Trang Quản lý danh mục (trang quản trị): đọc, ghi database và gom dữ liệu cho các phép tính ở services/portfolio.py.

Thiết kế người dùng chốt 26/12/2026:
- Khách chỉ có mã (KH001) và ghi chú. Mã khách giữ người dùng sửa trực tiếp (client_positions), không có sổ giao dịch.
- Giá và tín hiệu: nến ngày trong bảng candles (đồng, giá điều chỉnh, cùng nguồn với các chức năng khác), không gọi mạng.
- Ghi chú mã (portfolio_symbol_notes) dùng chung cho mọi khách. Việc cần xử lý (portfolio_tasks): người dùng tự xếp thứ tự,
  sửa và xóa tùy ý.
- Xóa khách xóa hết mã và việc gắn với khách. Xóa tường minh vì SQLite không bật khóa ngoại.

Thêm 28/12/2026 theo ảnh mẫu bảng PMS/RMS (người dùng đổi quyết định "xóa hẳn tiền/margin" của 26/12/2026):
- Tiền hai tiểu khoản (TK thường, TK margin kèm dư nợ) nhập tay; mỗi mã thuộc một tiểu khoản.
- Sổ lệnh (client_trades): Mua/Bán tự cập nhật khối lượng, giá vốn, tiền; hủy lệnh trả lại đúng phần đã đổi.
- Ảnh chụp NAV (client_nav_snapshots) theo phiên của giá đóng cửa: mỗi lần sửa dữ liệu khách, nút "Cập nhật NAV & Risk" và bước tự
  cập nhật sau phiên (autoupdate.py). Sửa tay tiền, dư nợ, khối lượng ghi thành nạp/rút (flow), không tính là lãi lỗ.
- Khung hạn mức rủi ro lưu ở instance/portfolio_limits.json (PortfolioLimits, app.extensions["portfolio_limits"]).
- Chế độ thị trường: tín hiệu VNINDEX (nến ngày VNDirect qua services/history.py, giữ R.INDEX_TTL giây). Nguồn lỗi thì chế độ
  "Chưa rõ" kèm lý do, bảng vẫn hiện.
Phép tính tiền, rủi ro, hiệu suất ở services/portfolio_risk.py (thuần).
"""

import json
import logging
import os
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone

from flask import current_app
from sqlalchemy import delete, func, select

from .. import db
from ..models import Candle, Client, ClientNavSnapshot, ClientPosition, ClientTrade, PortfolioTask, Symbol, SymbolNote
from . import portfolio as pf
from . import portfolio_risk as risk
from . import portfolio_rules as R
from . import portfolio_spread as spread
from . import store
from .history import HistoryError

log = logging.getLogger(__name__)

DAY = 86400
VN_TZ = timezone(timedelta(hours=7))
CODE_RE = re.compile(r"^[A-Z0-9_.-]{2,32}$")
SYMBOL_RE = re.compile(r"^[A-Z0-9]{1,20}$")
MAX_PRICE = 1e9  # đồng: chặn số nhập nhầm (giá cổ phiếu cao nhất cỡ vài trăm nghìn đồng)
MAX_QTY = 10 ** 12
MAX_MONEY = 1e15  # đồng: tiền, dư nợ, phí (1 triệu tỷ: chặn gõ thừa số 0)
CASH_FIELDS = (("cash_normal", "Tiền TK thường"), ("cash_margin", "Tiền TK margin"), ("margin_debt", "Dư nợ margin"))
CLIENT_FIELDS = {"code", "note"} | {k for k, _ in CASH_FIELDS}
POSITION_FIELDS = {"symbol", "account", "qty", "avg_cost", "stop_loss", "take_profit", "note"}
TRADE_FIELDS = {"account", "symbol", "side", "trade_date", "qty", "price", "fee", "stop_loss", "take_profit", "note"}
TASK_FIELDS = {"title", "content", "client_id", "symbol", "due_date", "status"}
TASK_STATUS_NAMES = dict(R.TASK_STATUSES)
SIDE_NAMES = dict(R.TRADE_SIDES)
CASH_OF = {R.ACCOUNT_NORMAL: "cash_normal", R.ACCOUNT_MARGIN: "cash_margin"}  # tiểu khoản -> cột tiền của Client
SETTLE_LOOKBACK = 10  # ngày lịch: lệnh mua cũ hơn chắc chắn đã về (T+2 ngày giao dịch, kể cả cuối tuần)


def _now_vn():
    """Giờ Việt Nam, không kèm múi giờ (tách hàm để test thay được)."""
    return datetime.now(VN_TZ).replace(tzinfo=None)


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
    return {"id": c.id, "code": c.code, "note": c.note, "cash_normal": c.cash_normal, "cash_margin": c.cash_margin,
            "margin_debt": c.margin_debt}


def _nav_cash(c):
    """Phần NAV đến từ tiền: tiền hai tiểu khoản − dư nợ (đồng, trống tính 0)."""
    return (c.cash_normal or 0) + (c.cash_margin or 0) - (c.margin_debt or 0)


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
    """Sửa mã, ghi chú, tiền, dư nợ. Sửa tay tiền hoặc dư nợ ghi thành nạp/rút của phiên (không tính là lãi lỗ)."""
    _only(data, CLIENT_FIELDS)
    if "code" in data:
        code = _code(data)
        _unique_code(code, c.id)
        c.code = code
    if "note" in data:
        c.note = _text(data, "note", "Ghi chú", R.NOTE_MAX)
    before = _nav_cash(c)
    touched = False
    for key, label in CASH_FIELDS:
        if key in data:
            setattr(c, key, _num(data, key, label, 0, MAX_MONEY))
            touched = True
    if touched:
        _snapshot(c, flow=_nav_cash(c) - before)
    db.session.commit()
    return c


def delete_client(c, confirm):
    """Xóa khách cùng mọi mã, lệnh, ảnh chụp NAV và việc gắn với khách. confirm phải là đúng mã khách."""
    if str(confirm or "").strip().upper() != c.code:
        raise ValueError(f"Gõ đúng mã khách {c.code} để xác nhận xóa")
    positions = db.session.execute(delete(ClientPosition).where(ClientPosition.client_id == c.id)).rowcount
    tasks = db.session.execute(delete(PortfolioTask).where(PortfolioTask.client_id == c.id)).rowcount
    trades = db.session.execute(delete(ClientTrade).where(ClientTrade.client_id == c.id)).rowcount
    db.session.execute(delete(ClientNavSnapshot).where(ClientNavSnapshot.client_id == c.id))
    db.session.delete(c)
    db.session.commit()
    return {"positions": positions, "tasks": tasks, "trades": trades}


# ---------- Mã khách giữ ----------

def get_position(pid):
    return db.session.get(ClientPosition, pid)


def position_fields(p):
    return {"id": p.id, "client_id": p.client_id, "account": p.account or R.ACCOUNT_NORMAL, "symbol": p.symbol, "qty": p.qty,
            "avg_cost": p.avg_cost, "stop_loss": p.stop_loss, "take_profit": p.take_profit, "note": p.note}


def _account(data, default=None):
    v = data.get("account")
    if v in (None, ""):
        if default is None:
            raise ValueError("Thiếu tiểu khoản")
        return default
    if v not in R.ACCOUNT_NAMES:
        raise ValueError(f"Tiểu khoản phải là một trong: {', '.join(R.ACCOUNT_NAMES)}")
    return v


def _apply_levels(p, data):
    """Giá vốn, cắt lỗ, chặn lãi: số dương hoặc để trống."""
    for key, label in (("avg_cost", "Giá vốn"), ("stop_loss", "Giá cắt lỗ"), ("take_profit", "Giá chặn lãi")):
        if key in data:
            v = _num(data, key, label, 0, MAX_PRICE)
            if v == 0:
                raise ValueError(f"{label} phải lớn hơn 0 (bỏ trống nếu chưa có)")
            setattr(p, key, v)


def _apply_position(p, data):
    if "qty" in data:
        p.qty = _num(data, "qty", "Khối lượng", 0, MAX_QTY, integer=True)
    _apply_levels(p, data)
    if "note" in data:
        p.note = _text(data, "note", "Ghi chú", R.POSITION_NOTE_MAX)


def _find_position(client_id, account, sym):
    return db.session.scalar(select(ClientPosition).where(ClientPosition.client_id == client_id,
                                                          ClientPosition.account == account, ClientPosition.symbol == sym))


def _unique_position(client_id, account, sym, pid=None):
    other = _find_position(client_id, account, sym)
    if other is not None and other.id != pid:
        raise ValueError(f"Khách đã có mã {sym} ở {R.ACCOUNT_NAMES[account]}: sửa dòng đó")


def _value(sym, qty):
    """Giá trị theo giá đóng cửa mới nhất trong kho (đồng); thiếu giá hoặc KL thì 0."""
    if not qty:
        return 0.0
    q = _last_closes([sym]).get(sym)
    return qty * q[1] if q else 0.0


def add_position(c, data):
    """Nhập tay một mã khách đã có (coi như chuyển chứng khoán vào: ghi thành nạp/rút). Mua mới thì dùng lệnh Mua (sổ lệnh)."""
    _only(data, POSITION_FIELDS)
    sym = _require_symbol(data.get("symbol"))
    account = _account(data, R.ACCOUNT_NORMAL)
    _unique_position(c.id, account, sym)
    p = ClientPosition(client_id=c.id, account=account, symbol=sym)
    _apply_position(p, data)
    db.session.add(p)
    _snapshot(c, flow=_value(sym, p.qty))
    db.session.commit()
    return p


def update_position(p, data):
    """Sửa tay; đổi khối lượng (hoặc mã) ghi phần giá trị chênh thành nạp/rút. Đổi tiểu khoản không đổi NAV."""
    _only(data, POSITION_FIELDS)
    before = _value(p.symbol, p.qty)
    sym = _require_symbol(data.get("symbol")) if "symbol" in data else p.symbol
    account = _account(data, p.account or R.ACCOUNT_NORMAL)
    if sym != p.symbol or account != p.account:
        _unique_position(p.client_id, account, sym, p.id)
    p.symbol, p.account = sym, account
    _apply_position(p, data)
    flow = _value(p.symbol, p.qty) - before
    c = get_client(p.client_id)
    if c is not None and ("qty" in data or "symbol" in data):
        _snapshot(c, flow=flow)
    db.session.commit()
    return p


def delete_position(p):
    """Xóa tay (coi như chuyển chứng khoán ra: ghi thành nạp/rút). Bán thì dùng lệnh Bán để có lãi/lỗ đã chốt."""
    c = get_client(p.client_id)
    flow = -_value(p.symbol, p.qty)
    db.session.delete(p)
    if c is not None:
        _snapshot(c, flow=flow)
    db.session.commit()


# ---------- Sổ lệnh (người dùng chốt 28/12/2026: nút Mua/Bán từng mã) ----------

def get_trade(tid):
    return db.session.get(ClientTrade, tid)


def trade_public(t):
    return {"id": t.id, "client_id": t.client_id, "account": t.account, "account_name": R.ACCOUNT_NAMES.get(t.account),
            "symbol": t.symbol, "side": t.side, "side_name": SIDE_NAMES.get(t.side), "trade_date": t.trade_date.isoformat(),
            "qty": t.qty, "price": t.price, "fee": t.fee, "value": t.qty * t.price, "cost_basis": t.cost_basis,
            "realized_pnl": t.realized_pnl, "cash_change": t.cash_change, "debt_change": t.debt_change, "note": t.note}


def _buys(client_id, account, sym, since):
    """[(ngày mua, KL)] các lệnh mua từ ngày since: để tính hàng chưa về T+2.5."""
    rows = db.session.execute(select(ClientTrade.trade_date, ClientTrade.qty).where(
        ClientTrade.client_id == client_id, ClientTrade.account == account, ClientTrade.symbol == sym,
        ClientTrade.side == "mua", ClientTrade.trade_date >= since))
    return [(d, q) for d, q in rows]


def _move_cash(c, account, amount):
    """Trừ/cộng tiền tiểu khoản theo lệnh; trả (cash_change, debt_change) đã áp dụng (None khi chưa nhập tiền)."""
    attr = CASH_OF[account]
    cash_change, debt_change = risk.cash_move(account, getattr(c, attr), c.margin_debt, amount)
    if cash_change is not None:
        setattr(c, attr, getattr(c, attr) + cash_change)
    if debt_change:
        c.margin_debt = max(0.0, (c.margin_debt or 0) + debt_change)
    return cash_change, debt_change


def create_trade(c, data):
    """Ghi một lệnh Mua/Bán: {"side": "mua"|"ban", "account", "symbol", "qty", "price", "fee", "trade_date": YYYY-MM-DD (trống =
    hôm nay), "note"}; lệnh mua nhận thêm "stop_loss", "take_profit" cho mã đó. Trả (lệnh, {"removed": bán hết thì True}).

    Mua: KL cộng thêm, giá vốn bình quân gia quyền (gồm phí), tiền tiểu khoản trừ (margin thiếu tiền thì thành dư nợ).
    Bán: chỉ bán phần đã về (T+2.5 tính theo ngày lệnh), lãi/lỗ đã chốt = (giá bán − giá vốn) × KL − phí, tiền cộng (margin trả nợ
    trước). Bán hết thì mã rời danh mục. Chế độ Phòng thủ không chặn ghi lệnh: đây là sổ ghi lệnh khách đã đặt thật."""
    _only(data, TRADE_FIELDS)
    side = data.get("side")
    if side not in SIDE_NAMES:
        raise ValueError(f"Lệnh phải là một trong: {', '.join(SIDE_NAMES)}")
    account = _account(data)
    sym = _require_symbol(data.get("symbol"))
    qty = _num(data, "qty", "Khối lượng", 1, MAX_QTY, integer=True)
    price = _num(data, "price", "Giá", 0, MAX_PRICE)
    if qty is None:
        raise ValueError("Thiếu khối lượng")
    if not price:
        raise ValueError("Giá phải lớn hơn 0")
    fee = _num(data, "fee", "Phí, thuế", 0, MAX_MONEY)
    today = _now_vn().date()
    day = _date(data, "trade_date", "Ngày lệnh") or today
    if day > today:
        raise ValueError("Ngày lệnh ở tương lai")
    note = _text(data, "note", "Ghi chú", R.TRADE_NOTE_MAX)
    p = _find_position(c.id, account, sym)
    removed = False
    cost_basis = realized = None
    if side == "mua":
        if p is None:
            p = ClientPosition(client_id=c.id, account=account, symbol=sym)
            db.session.add(p)
        p.qty, p.avg_cost = risk.apply_buy(p.qty, p.avg_cost, qty, price, fee)
        _apply_levels(p, {k: data[k] for k in ("stop_loss", "take_profit") if data.get(k) not in (None, "")})
        amount = -(qty * price + (fee or 0))
    else:
        if any(data.get(k) not in (None, "") for k in ("stop_loss", "take_profit")):
            raise ValueError("Lệnh bán không nhận giá cắt lỗ, chặn lãi")
        if p is None or not p.qty:
            raise ValueError(f"Khách không có {sym} ở {R.ACCOUNT_NAMES[account]} để bán")
        sellable = risk.sellable_on(p.qty, _buys(c.id, account, sym, day - timedelta(days=SETTLE_LOOKBACK)), day)
        if qty > sellable:
            raise ValueError(f"Ngày {day:%d/%m/%Y} chỉ bán được {pf._n(sellable)} cp {sym} (hàng mua gần đây chưa về T+2.5)")
        cost_basis = p.avg_cost
        left, realized = risk.apply_sell(p.qty, p.avg_cost, qty, price, fee)
        if left == 0:
            db.session.delete(p)
            removed = True
        else:
            p.qty = left
        amount = qty * price - (fee or 0)
    cash_change, debt_change = _move_cash(c, account, amount)
    t = ClientTrade(client_id=c.id, account=account, symbol=sym, side=side, trade_date=day, qty=qty, price=price, fee=fee,
                    cost_basis=cost_basis, realized_pnl=realized, cash_change=cash_change, debt_change=debt_change, note=note)
    db.session.add(t)
    _snapshot(c)
    db.session.commit()
    return t, {"removed": removed}


def delete_trade(t):
    """Hủy một lệnh ghi nhầm: trả khối lượng, giá vốn, tiền, dư nợ về như trước lệnh đó (không tính là nạp/rút)."""
    c = get_client(t.client_id)
    p = _find_position(t.client_id, t.account, t.symbol)
    if t.side == "mua":
        left, avg = risk.undo_buy(p.qty if p else 0, p.avg_cost if p else None, t.qty, t.price, t.fee)
        if left == 0:
            db.session.delete(p)
        else:
            p.qty, p.avg_cost = left, avg
    else:
        if p is None:
            p = ClientPosition(client_id=t.client_id, account=t.account, symbol=t.symbol)
            db.session.add(p)
        p.qty, p.avg_cost = risk.undo_sell(p.qty, p.avg_cost, t.qty, t.cost_basis)
    if c is not None:
        attr = CASH_OF.get(t.account)
        if t.cash_change is not None and attr:
            setattr(c, attr, (getattr(c, attr) or 0) - t.cash_change)
        if t.debt_change:
            c.margin_debt = max(0.0, (c.margin_debt or 0) - t.debt_change)
    db.session.delete(t)
    if c is not None:
        _snapshot(c)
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


def _day_of(ts):
    return datetime.fromtimestamp(ts, timezone.utc).date()


def _last_closes(symbols, now=None):
    """{mã: (unix giây, giá đóng cửa)} của nến mới nhất trong HISTORY_DAYS ngày (giá điều chỉnh, đồng)."""
    syms = sorted({s for s in symbols if s})
    if not syms:
        return {}
    start = int(now or time.time()) - R.HISTORY_DAYS * DAY
    last = (select(Candle.symbol, func.max(Candle.time).label("t"))
            .where(Candle.symbol.in_(syms), Candle.time >= start).group_by(Candle.symbol).subquery())
    rows = db.session.execute(select(Candle.symbol, Candle.time, Candle.close)
                              .join(last, (Candle.symbol == last.c.symbol) & (Candle.time == last.c.t)))
    return {sym: (t, c) for sym, t, c in rows}


# ---------- Ảnh chụp NAV ----------

def _market_day():
    """Phiên của giá dùng cho ảnh chụp NAV: phiên mới nhất của cả kho nến (store.latest_times gom theo mã, 17 ms trên MySQL,
    không quét cả bảng). Không lấy theo mã khách giữ: khách chỉ có tiền vẫn phải chụp cùng phiên, ảnh chụp mới đúng thứ tự.
    Kho trống thì hôm nay giờ Việt Nam."""
    latest = store.latest_times()
    return _day_of(max(latest.values())) if latest else _now_vn().date()


def _snapshot(c, flow=0.0, day=None, quotes=None):
    """Ghi hoặc cập nhật ảnh chụp NAV của khách ở phiên `day` theo dữ liệu hiện tại (chưa commit); flow cộng dồn vào nạp/rút
    của phiên. Khách chưa nhập tiền và không giữ mã nào thì không ghi, trừ khi phiên này đã có ảnh chụp."""
    positions = [p for p in db.session.scalars(select(ClientPosition).where(ClientPosition.client_id == c.id)) if p.qty]
    if quotes is None:
        quotes = _last_closes([p.symbol for p in positions])
    if day is None:
        day = _market_day()
    stock, complete = 0.0, True
    for p in positions:
        q = quotes.get(p.symbol)
        if q is None:
            complete = False
        else:
            stock += p.qty * q[1]
    row = db.session.scalar(select(ClientNavSnapshot).where(ClientNavSnapshot.client_id == c.id, ClientNavSnapshot.day == day))
    if row is None:
        if not positions and c.cash_normal is None and c.cash_margin is None and not c.margin_debt:
            return None
        row = ClientNavSnapshot(client_id=c.id, day=day, flow=0.0)
        db.session.add(row)
    cash = (c.cash_normal or 0) + (c.cash_margin or 0)
    row.cash, row.stock_value, row.margin_debt = cash, stock, c.margin_debt or 0
    row.nav = cash + stock - (c.margin_debt or 0)
    row.complete = complete
    row.flow = (row.flow or 0) + (flow or 0)
    return row


def snapshot_all():
    """Chụp NAV mọi khách ở phiên mới nhất trong kho (nút "Cập nhật NAV & Risk", bước tự cập nhật sau phiên). Trả {day, clients}."""
    quotes = _last_closes(db.session.scalars(select(ClientPosition.symbol).distinct()))
    day = _market_day()
    n = sum(1 for c in db.session.scalars(select(Client)).all() if _snapshot(c, day=day, quotes=quotes) is not None)
    db.session.commit()
    return {"day": day.isoformat(), "clients": n}


# ---------- Khung hạn mức rủi ro ----------

class PortfolioLimits:
    """Khung hạn mức rủi ro (người dùng sửa ở tab Rủi ro & hiệu suất), một file JSON dùng chung mọi khách
    (instance/portfolio_limits.json, cùng kiểu instance/saved_filters.json, không cần bảng database)."""

    def __init__(self, folder):
        self.folder = folder
        self.path = os.path.join(folder, R.LIMITS_FILE)
        self._lock = threading.Lock()

    def get(self):
        """{risk_pct, heat_pct, symbol_pct, sector_pct}; chưa lưu (hoặc số ngoài khoảng) thì lấy mặc định của portfolio_rules."""
        data = {}
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            log.warning("File hạn mức rủi ro %s hỏng: dùng mặc định", self.path, exc_info=True)
        data = data if isinstance(data, dict) else {}
        out = {}
        for key, _, default, lo, hi in R.LIMIT_FIELDS:
            v = data.get(key)
            ok = isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi
            out[key] = float(v) if ok else default
        return out

    def save(self, data):
        """Lưu các trường gửi lên (trường khác giữ nguyên). Số ngoài khoảng cho phép thì ValueError."""
        _only(data, set(R.LIMIT_DEFAULTS))
        cur = self.get()
        for key, label, _, lo, hi in R.LIMIT_FIELDS:
            if key in data:
                v = _num(data, key, label, lo, hi)
                if v is None:
                    raise ValueError(f"Thiếu {label.lower()} (từ {pf._n(lo, 1)} đến {pf._n(hi, 1)}%)")
                cur[key] = v
        with self._lock:
            os.makedirs(self.folder, exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(cur, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
        return cur


def limits():
    return current_app.extensions["portfolio_limits"].get()


def limit_fields():
    """Danh mục ô của khung hạn mức cho giao diện: [[khóa, tên, mặc định, nhỏ nhất, lớn nhất]]."""
    return [list(x) for x in R.LIMIT_FIELDS]


# ---------- Chế độ thị trường (VNINDEX) ----------

def _index_candles(start):
    """Nến ngày VNINDEX (điểm) từ `start` (unix giây), cũ -> mới, giữ R.INDEX_TTL giây trong app.extensions. Nguồn lỗi:
    HistoryError. Gọi mạng ngoài khóa, chỉ giữ khóa khi đọc, ghi bản giữ."""
    box = current_app.extensions.setdefault("portfolio_index", {"lock": threading.Lock(), "hit": None})
    with box["lock"]:
        hit = box["hit"]
        if hit and time.monotonic() - hit[0] < R.INDEX_TTL and hit[1] <= start:
            return hit[2]
    res = current_app.extensions["history"].candles(R.INDEX_SYMBOL, "D", start=start, is_index=True)
    rows = [{"time": int(c["time"]), "high": float(c["high"]), "low": float(c["low"]), "close": float(c["close"])}
            for c in res.get("candles") or [] if None not in (c.get("time"), c.get("high"), c.get("low"), c.get("close"))]
    with box["lock"]:
        box["hit"] = (time.monotonic(), start, rows)
    return rows


def regime(lim=None, now=None):
    """Chế độ thị trường theo tín hiệu VNINDEX (cùng luật chấm mã của trang). Nguồn lỗi thì "Chưa rõ" kèm lý do."""
    lim = lim or limits()
    start = (int(now or time.time()) // DAY - R.HISTORY_DAYS) * DAY
    try:
        candles = _index_candles(start)
    except HistoryError as exc:
        log.warning("Quản lý danh mục: không lấy được VNINDEX: %s", exc)
        return risk.regime(None, lim, error=str(exc))
    return risk.regime(pf.technical(candles), lim)


# ---------- Phân hóa (services/portfolio_spread.py) ----------

def _spread_metrics(candles, now=None):
    """({mã: tham số đầu tư}, {mã: [(thời điểm, giá)]}). VNINDEX lỗi thì thiếu beta và so với VNINDEX, các số khác vẫn có."""
    closes = {s: [(c["time"], c["close"]) for c in rows] for s, rows in candles.items()}
    try:
        index = [(c["time"], c["close"]) for c in _index_candles((int(now or time.time()) // DAY - R.HISTORY_DAYS) * DAY)]
    except HistoryError:
        index = None  # lý do đã hiện ở dòng Chế độ thị trường (regime)
    board = current_app.extensions.get("sector_board")
    strength = board.strength_now() if board and closes else {}
    return {s: spread.symbol_metrics(cs, index, strength.get(s)) for s, cs in closes.items()}, closes


# ---------- Bảng tổng ----------

def _client_book(c, quotes=None):
    """Số tiền, rủi ro của một khách theo giá đóng cửa mới nhất (không chấm tín hiệu): (rows, {tiểu khoản: view}, view tổng)."""
    positions = list(db.session.scalars(select(ClientPosition).where(ClientPosition.client_id == c.id)))
    quotes = quotes if quotes is not None else _last_closes([p.symbol for p in positions])
    rows = []
    for p in positions:
        q = quotes.get(p.symbol)
        close = q[1] if q else None
        rows.append({"account": p.account or R.ACCOUNT_NORMAL, "symbol": p.symbol, "qty": p.qty, "stop_loss": p.stop_loss,
                     "value": close * p.qty if close is not None and p.qty else None, "pnl": None,
                     "risk": risk.stop_risk(close, p.stop_loss, p.qty)})
    views = {kind: risk.account_view(kind, getattr(c, CASH_OF[kind]), c.margin_debt, [r for r in rows if r["account"] == kind])
             for kind, _ in R.ACCOUNTS}
    return rows, views, risk.merge_views(list(views.values()), "Tổng hợp nhất")


def sizing(c, args):
    """Khối lượng gợi ý cho lệnh mua: args {account, symbol, price, stop} (đồng). Xem portfolio_risk.sizing."""
    account = _account(args)
    sym = normalize_symbol(args.get("symbol")) if args.get("symbol") else None
    price = _num(args, "price", "Giá mua", 0, MAX_PRICE)
    stop = _num(args, "stop", "Giá cắt lỗ", 0, MAX_PRICE) or None
    lim = limits()
    rows, views, total = _client_book(c)
    held = sum(r["value"] or 0 for r in rows if r["symbol"] == sym)
    reg = regime(lim)
    out = risk.sizing(total["nav"], views[account]["buying_power"], price, stop, lim, reg, total["risk"], held)
    return {**out, "regime": reg}


def _trades_by_client():
    """({id khách: [lệnh gần nhất, tối đa TRADES_SHOWN]}, {id khách: [lãi/lỗ đã chốt mọi lệnh bán]})."""
    shown, realized = {}, {}
    for t in db.session.scalars(select(ClientTrade).order_by(ClientTrade.trade_date.desc(), ClientTrade.id.desc())):
        rows = shown.setdefault(t.client_id, [])
        if len(rows) < R.TRADES_SHOWN:
            rows.append(trade_public(t))
        if t.side == "ban" and t.realized_pnl is not None:
            realized.setdefault(t.client_id, []).append(t.realized_pnl)
    return shown, realized


def board(now=None):
    """Mọi thứ trang cần (trừ việc cần xử lý): khách và mã từng khách (kèm tiền, NAV, rủi ro, sổ lệnh), bảng tổng hợp, tín hiệu
    chi tiết từng mã, khung hạn mức, chế độ thị trường, thẻ tổng mọi khách."""
    clients = list(db.session.scalars(select(Client).order_by(Client.code)))
    positions = list(db.session.scalars(select(ClientPosition).order_by(ClientPosition.symbol, ClientPosition.account)))
    symbols = sorted({p.symbol for p in positions})
    candles = _candles(symbols, now)
    meta = _symbol_rows(symbols)
    techs = {sym: pf.technical(candles[sym]) for sym in symbols}
    metrics, closes = _spread_metrics(candles, now)

    dates = [t["date"] for t in techs.values() if t["date"]]
    data_date = max(dates) if dates else None
    for sym, t in techs.items():
        m = meta.get(sym)
        t.update(symbol=sym, ticker=m.ticker if m else None, name=m.name if m else None, stale=False)
        if t["date"] and t["date"] < data_date:
            t["stale"] = True
            t["notes"].insert(0, f"Nến cuối ngày {date.fromisoformat(t['date']):%d/%m/%Y}, cũ hơn phiên "
                                 f"{date.fromisoformat(data_date):%d/%m/%Y} của các mã khác")

    lim = limits()
    now_vn = _now_vn()
    buys = {}
    for cid, acc, sym, d, q in db.session.execute(
            select(ClientTrade.client_id, ClientTrade.account, ClientTrade.symbol, ClientTrade.trade_date, ClientTrade.qty)
            .where(ClientTrade.side == "mua", ClientTrade.trade_date >= now_vn.date() - timedelta(days=SETTLE_LOOKBACK))):
        buys.setdefault((cid, acc, sym), []).append((d, q))
    trades, realized = _trades_by_client()

    codes = {c.id: c.code for c in clients}
    by_client = {c.id: [] for c in clients}
    for p in positions:
        fields = position_fields(p)
        view = pf.position_view(fields, techs.get(p.symbol))
        t = techs.get(p.symbol) or {}
        m = meta.get(p.symbol)
        avail, lots = risk.available_qty(p.qty, buys.get((p.client_id, fields["account"], p.symbol), []), now_vn)
        by_client.setdefault(p.client_id, []).append({
            **fields, "account_name": R.ACCOUNT_NAMES.get(fields["account"]), "ticker": t.get("ticker"), "name": t.get("name"),
            "sector": m.group_name if m else None, "change_pct": t.get("change_pct"), **view,
            "risk": risk.stop_risk(view["close"], p.stop_loss, p.qty), "available_qty": avail if p.qty else None,
            "pending": lots})

    out_clients, all_rows, kind_views, client_totals = [], [], {k: [] for k, _ in R.ACCOUNTS}, []
    for c in clients:
        rows = by_client.get(c.id, [])
        views = [risk.account_view(kind, getattr(c, CASH_OF[kind]), c.margin_debt, [r for r in rows if r["account"] == kind])
                 for kind, _ in R.ACCOUNTS]
        total = risk.merge_views(views, "Tổng hợp nhất")
        rows = risk.annotate(rows, total["nav"], lim)
        sectors = risk.sector_table(rows, total["nav"], lim)
        counts = {}
        for r in rows:
            if r["level"]:
                counts[r["level"]] = counts.get(r["level"], 0) + 1
        values = [r["value"] for r in rows if r["value"] is not None]
        out_clients.append({**client_public(c), "positions": rows, "level_counts": counts,
                            "value": sum(values) if values else None, "accounts": views, "total": total, "sectors": sectors,
                            "spread": spread.book(rows, total, metrics, closes),
                            "warnings": risk.warnings(total, rows, sectors, lim), "trades": trades.get(c.id, []),
                            "trade_stats": risk.trade_stats(realized.get(c.id, []))})
        all_rows += [{**r, "client_code": c.code} for r in rows]
        for v in views:
            kind_views[v["kind"]].append(v)
        client_totals.append(total)

    # Thẻ tổng mọi khách: cộng thẻ từng khách (sức mua margin tính riêng từng khách rồi mới cộng)
    grand = risk.merge_views(client_totals, "Tổng mọi khách")
    all_rows = risk.annotate(all_rows, grand["nav"], lim)
    all_sectors = risk.sector_table(all_rows, grand["nav"], lim)
    totals = {"accounts": [risk.merge_views(kind_views[k], R.ACCOUNT_NAMES[k]) | {"kind": k} for k, _ in R.ACCOUNTS],
              "total": grand, "sectors": all_sectors, "warnings": risk.warnings(grand, all_rows, all_sectors, lim),
              "spread": spread.book(all_rows, grand, metrics, closes),
              "clients": len(clients), "trade_stats": risk.trade_stats([x for v in realized.values() for x in v])}

    agg_rows = [{"client_id": r["client_id"], "client_code": codes.get(r["client_id"], "?"), "symbol": r["symbol"],
                 "qty": r["qty"], "avg_cost": r["avg_cost"], "view": r} for c in out_clients for r in c["positions"]]
    summary = pf.aggregate(agg_rows, techs, notes_map())
    for s in summary:
        t = techs.get(s["symbol"]) or {}
        rows = [r for r in all_rows if r["symbol"] == s["symbol"]]
        risks = [r["risk"] for r in rows if r["risk"] is not None]
        nav = grand["nav"]
        s.update(ticker=t.get("ticker"), name=t.get("name"), change_pct=t.get("change_pct"),
                 sector=(meta.get(s["symbol"]).group_name if meta.get(s["symbol"]) else None),
                 weight_pct=round(s["value"] / nav * 100, 2) if s["value"] is not None and nav and nav > 0 else None,
                 risk=round(sum(risks)) if risks else None,
                 no_stop=[r["client_code"] for r in rows if r.get("qty") and r["stop_loss"] is None],
                 over_cap=any(r["over_cap"] for r in rows))
    return {"data_date": data_date, "clients": out_clients, "symbols": summary, "signals": techs, "metrics": metrics, "limits": lim,
            "regime": regime(lim, now), "totals": totals}


# ---------- Hiệu suất (tab Rủi ro & hiệu suất) ----------

def performance(client_id=None):
    """Đường NAV so với VNINDEX, Max drawdown, Sharpe, Sortino, Alpha, Winrate, Profit factor, bảng lợi nhuận tháng, từ ảnh chụp
    NAV của một khách (client_id) hoặc mọi khách (None). Xem portfolio_risk.performance."""
    q = select(ClientNavSnapshot).order_by(ClientNavSnapshot.day)
    tq = select(ClientTrade.realized_pnl).where(ClientTrade.side == "ban", ClientTrade.realized_pnl.is_not(None))
    if client_id is not None:
        q = q.where(ClientNavSnapshot.client_id == client_id)
        tq = tq.where(ClientTrade.client_id == client_id)
    by = {}
    for s in db.session.scalars(q):
        by.setdefault(s.client_id, []).append({"day": s.day, "nav": s.nav, "flow": s.flow or 0.0, "complete": s.complete,
                                               "cash": s.cash, "stock": s.stock_value})
    points = risk.combine(by)
    closes = error = None
    if points:
        first = points[0]["day"] - timedelta(days=SETTLE_LOOKBACK)  # lùi vài ngày để phiên đầu có điểm VNINDEX (ngày nghỉ)
        start = int(datetime(first.year, first.month, first.day, tzinfo=timezone.utc).timestamp())
        try:
            closes = {_day_of(c["time"]): c["close"] for c in _index_candles(start)}
        except HistoryError as exc:
            error = str(exc)
    last = points[-1]["day"] if points else None
    latest = [rows[-1] for rows in by.values() if rows and rows[-1]["day"] == last]
    alloc = {"cash": sum(x["cash"] for x in latest), "stock": sum(x["stock"] for x in latest)} if latest else None
    out = risk.performance(points, closes, list(db.session.scalars(tq)), alloc)
    if error:
        out["notes"].append(f"Lỗi nguồn VNINDEX: {error}")
    return {**out, "scope": client_id, "last_day": last.isoformat() if last else None}
