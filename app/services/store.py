"""Ghi/đọc kho dữ liệu bộ lọc (symbols, candles).

Upsert hàng loạt theo dialect (MySQL / SQLite) để backfill nhanh — KHÔNG dùng ORM
từng dòng. Xem docs/ke-hoach-bo-loc-chi-bao.md (mục 3, 12.1).
"""

import datetime as dt

from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from .. import db
from ..models import Candle, ForeignFlow, Fundamental, Symbol

_CHUNK = 1000  # số dòng mỗi câu INSERT (tránh câu lệnh quá lớn)


def _bulk_upsert(table, rows, update_cols):
    """INSERT ... ON DUPLICATE/CONFLICT UPDATE. Trả số dòng bị ảnh hưởng."""
    if not rows:
        return 0
    name = db.session.get_bind().dialect.name
    affected = 0
    for i in range(0, len(rows), _CHUNK):
        chunk = rows[i : i + _CHUNK]
        if name == "mysql":
            from sqlalchemy.dialects.mysql import insert

            stmt = insert(table).values(chunk)
            stmt = stmt.on_duplicate_key_update({c: stmt.inserted[c] for c in update_cols})
        elif name == "sqlite":
            from sqlalchemy.dialects.sqlite import insert

            pk = [c.name for c in table.primary_key.columns]
            stmt = insert(table).values(chunk)
            stmt = stmt.on_conflict_do_update(
                index_elements=pk, set_={c: stmt.excluded[c] for c in update_cols}
            )
        else:
            raise RuntimeError(f"Chưa hỗ trợ upsert cho dialect {name!r}")
        affected += db.session.execute(stmt).rowcount or 0
    return affected


def upsert_symbols(items):
    """items: dict có ticker/symbol/exchange/type/name/active. Trả số dòng ảnh hưởng."""
    now = dt.datetime.now(dt.timezone.utc)
    rows = [
        {
            "ticker": it["ticker"],
            "symbol": it["symbol"],
            "exchange": it["exchange"],
            "type": it.get("type") or "stock",
            "name": it.get("name"),
            "active": it.get("active", True),
            "updated_at": now,
        }
        for it in items
    ]
    return _bulk_upsert(
        Symbol.__table__, rows, ["symbol", "exchange", "type", "name", "active", "updated_at"]
    )


def move_listings(current):
    """Mã đã đổi sàn: tắt dòng ở sàn cũ, chép nhóm ngành và dữ liệu cơ bản sang dòng ở sàn mới. Trả danh sách mã đã chuyển.

    current: {mã trần: 'SÀN:MÃ' đang niêm yết}. Khóa của bảng symbols là 'SÀN:MÃ' nên khi 299 mã HNX sang HOSE (28/12/2026),
    lần nạp danh sách mã chỉ thêm dòng HOSE:SHS mà vẫn để HNX:SHS đang bật: mã bị đếm hai lần. Chưa commit."""
    rows = {}
    for sym in db.session.scalars(select(Symbol).where(Symbol.active.is_(True))):
        rows.setdefault(sym.symbol, {})[sym.ticker] = sym
    moved = []
    for code, by_ticker in rows.items():
        target = current.get(code)
        if not target or all(t == target for t in by_ticker):
            continue
        new = by_ticker.get(target) or db.session.get(Symbol, target)
        for ticker, old in by_ticker.items():
            if ticker == target:
                continue
            if new is None:
                new = Symbol(ticker=target, symbol=code, exchange=target.split(":", 1)[0], type=old.type, name=old.name)
                db.session.add(new)
            new.active = True
            new.group_name = new.group_name or old.group_name
            old.active = False
            before = db.session.get(Fundamental, ticker)
            if before is not None and db.session.get(Fundamental, target) is None:
                db.session.add(Fundamental(ticker=target, **{f: getattr(before, f) for f in _FUND_FIELDS}))
        moved.append(code)
    db.session.flush()
    return moved


def moved_tickers():
    """{'HNX:SHS': 'HOSE:SHS'}: ticker ở sàn cũ (đã tắt) -> ticker đang bật của cùng mã."""
    old = aliased(Symbol)
    return dict(
        db.session.execute(
            select(old.ticker, Symbol.ticker)
            .join(Symbol, Symbol.symbol == old.symbol)
            .where(old.active.is_(False), Symbol.active.is_(True), Symbol.ticker != old.ticker)
        ).all()
    )


def listed_tickers():
    """{'SHS': 'HOSE:SHS'}: mã trần -> ticker đang bật (sàn đang niêm yết, theo VNDirect)."""
    return dict(db.session.execute(select(Symbol.symbol, Symbol.ticker).where(Symbol.active.is_(True))).all())


def listing(ticker):
    """Mã đang bật trong kho kèm vài số cơ bản: {ticker, symbol, exchange, type, name, group_name, market_cap, pe, eps, sector,
    industry}, None nếu không có. Dùng khi TradingView tra không ra mã (mã mới niêm yết TradingView chưa thêm)."""
    row = db.session.execute(
        select(Symbol.ticker, Symbol.symbol, Symbol.exchange, Symbol.type, Symbol.name, Symbol.group_name,
               Fundamental.market_cap, Fundamental.pe, Fundamental.eps, Fundamental.sector, Fundamental.industry)
        .outerjoin(Fundamental, Fundamental.ticker == Symbol.ticker)
        .where(Symbol.ticker == ticker.upper(), Symbol.active.is_(True))
    ).first()
    return dict(row._mapping) if row else None


def upsert_candles(symbol, candles):
    """candles: list {time, open, high, low, close, volume} (như services/history.py)."""
    rows = [
        {
            "symbol": symbol,
            "time": c["time"],
            "open": c["open"],
            "high": c["high"],
            "low": c["low"],
            "close": c["close"],
            "volume": int(c.get("volume") or 0),
        }
        for c in candles
    ]
    return _bulk_upsert(Candle.__table__, rows, ["open", "high", "low", "close", "volume"])


_FUND_FIELDS = [
    "pe", "pb", "ps", "ev_ebitda", "peg", "dividend_yield", "market_cap", "sector",
    "industry", "roe", "roa", "eps", "eps_growth", "revenue_growth", "net_margin",
    "debt_to_equity",
    # thêm 26/12/2026 (bộ lọc kiểu Vietstock / FireAnt)
    "gross_margin", "operating_margin", "roic", "current_ratio", "quick_ratio", "beta", "bvps", "p_fcf", "payout_ratio",
    "net_income_growth", "net_income_growth_q", "revenue_growth_q", "eps_growth_q", "revenue", "net_income",
    "total_assets", "total_equity", "total_debt", "free_cash_flow", "shares_outstanding", "float_shares",
]


def upsert_fundamentals(items):
    """items: dict có 'ticker' + các field trong _FUND_FIELDS (thiếu thì NULL)."""
    now = dt.datetime.now(dt.timezone.utc)
    rows = []
    for it in items:
        row = {"ticker": it["ticker"], "updated_at": now}
        for f in _FUND_FIELDS:
            row[f] = it.get(f)
        rows.append(row)
    return _bulk_upsert(Fundamental.__table__, rows, _FUND_FIELDS + ["updated_at"])


def tickers_without_market_cap():
    """Ticker ('SÀN:MÃ') của mã active đã có dòng fundamentals nhưng trống vốn hóa (TradingView không trả)."""
    return list(
        db.session.scalars(
            select(Symbol.ticker)
            .join(Fundamental, Fundamental.ticker == Symbol.ticker)
            .where(Symbol.active.is_(True), Fundamental.market_cap.is_(None))
            .order_by(Symbol.ticker)
        )
    )


def set_market_caps(caps):
    """Chỉ ghi cột market_cap cho {ticker: vốn hóa (đồng)}, giữ nguyên các trường khác. Chưa commit."""
    now = dt.datetime.now(dt.timezone.utc)
    for ticker, cap in caps.items():
        db.session.query(Fundamental).filter(Fundamental.ticker == ticker).update(
            {"market_cap": int(cap), "updated_at": now}, synchronize_session=False
        )
    return len(caps)


def fundamental_count():
    return db.session.scalar(select(func.count()).select_from(Fundamental))


def symbol_count():
    return db.session.scalar(select(func.count()).select_from(Symbol))


def candle_count():
    return db.session.scalar(select(func.count()).select_from(Candle))


def latest_candle_time(symbol):
    return db.session.scalar(select(func.max(Candle.time)).where(Candle.symbol == symbol))


def latest_times():
    """{symbol: time của nến mới nhất} của mọi mã có nến trong kho.

    Gom theo mã để MySQL nhảy trên khóa chính (symbol, time): 17 ms cho 1.538 mã, trong khi MAX(time)
    trên cả bảng phải quét hết 4,1 triệu dòng, mất 4,2 giây (đo trên MySQL thật ngày 23/12/2026)."""
    return dict(db.session.execute(select(Candle.symbol, func.max(Candle.time)).group_by(Candle.symbol)).all())


def candle_tails(days, *columns):
    """Nến `days` ngày lịch gần nhất của mọi mã -> (phiên mới nhất, các dòng (symbol, *columns)).

    Dòng sắp theo symbol rồi time. Mốc thời gian tính từ phiên mới nhất của cả kho; mã có nến cuối cũ
    hơn mốc thì không có dòng nào. Luôn lọc kèm danh sách mã: chỉ lọc theo time thì khóa chính
    (symbol, time) không dùng được và MySQL quét cả bảng (8,7 giây, so với ~130 ms khi có mã)."""
    latest = latest_times()
    if not latest:
        return None, []
    maxt = max(latest.values())
    since = maxt - days * 86400
    symbols = [s for s, t in latest.items() if t >= since]
    rows = db.session.execute(
        select(Candle.symbol, *columns)
        .where(Candle.symbol.in_(symbols), Candle.time >= since)
        .order_by(Candle.symbol, Candle.time)
    ).all()
    return maxt, rows


def candle_rows(symbols, since, *columns):
    """Nến từ `since` (unix giây) của các mã đưa vào -> các dòng (symbol, *columns), sắp theo symbol rồi time.

    Người gọi chia mã thành lô (tâm lý thị trường đọc 6 năm cả sàn, ~2,3 triệu dòng): một câu cho cả sàn giữ hết kết quả trong
    bộ nhớ cùng lúc. Luôn lọc theo mã để MySQL dùng khóa chính (symbol, time), xem candle_tails."""
    if not symbols:
        return []
    return db.session.execute(
        select(Candle.symbol, *columns).where(Candle.symbol.in_(list(symbols)), Candle.time >= since)
        .order_by(Candle.symbol, Candle.time)
    ).all()


def last_closes(symbols):
    """{symbol: giá đóng cửa (đồng) của nến mới nhất trong kho} cho các mã đưa vào (trang Tín hiệu: giá hiện tại của mục đã đóng
    khi không có giá realtime)."""
    symbols = sorted(set(symbols))
    if not symbols:
        return {}
    last = (select(Candle.symbol, func.max(Candle.time).label("t")).where(Candle.symbol.in_(symbols))
            .group_by(Candle.symbol).subquery())
    return dict(db.session.execute(
        select(Candle.symbol, Candle.close).join(last, (Candle.symbol == last.c.symbol) & (Candle.time == last.c.t))).all())


def candle_closes(symbol, start):
    """{time: close} của một mã từ `start` (unix giây) trở đi."""
    return dict(db.session.execute(select(Candle.time, Candle.close).where(Candle.symbol == symbol, Candle.time >= start)).all())


def replace_candles(symbol, candles):
    """Xóa hết nến cũ của mã rồi ghi `candles`: dùng khi nạp lại toàn bộ lịch sử vì giá điều chỉnh đã đổi,
    để không còn nến nào giữ hệ số điều chỉnh cũ. Chưa commit."""
    db.session.query(Candle).filter(Candle.symbol == symbol).delete(synchronize_session=False)
    return upsert_candles(symbol, candles)


def active_symbols():
    """Mã trần (không tiền tố sàn) của các mã active, sắp theo ticker."""
    return list(
        db.session.scalars(
            select(Symbol.symbol).where(Symbol.active.is_(True)).order_by(Symbol.ticker)
        )
    )


def tickers_without_fundamentals():
    """Ticker ('SÀN:MÃ') của mã active chưa có dòng fundamentals (để lấp từ nguồn phụ)."""
    sub = select(Fundamental.ticker)
    return list(
        db.session.scalars(
            select(Symbol.ticker)
            .where(Symbol.active.is_(True), Symbol.ticker.notin_(sub))
            .order_by(Symbol.ticker)
        )
    )


# ---------- Khối ngoại (bảng foreign_flows, services/collector.refresh_foreign) ----------
FOREIGN_FIELDS = ["buy_value", "sell_value", "net_value", "buy_volume", "sell_volume", "total_room", "current_room"]


def upsert_foreign(time, items):
    """Ghi khối ngoại một phiên: items [{symbol, ...FOREIGN_FIELDS}], time = unix giây 00:00 UTC của phiên."""
    rows = [{"symbol": it["symbol"], "time": time, **{f: it.get(f) for f in FOREIGN_FIELDS}} for it in items]
    return _bulk_upsert(ForeignFlow.__table__, rows, FOREIGN_FIELDS)


def foreign_day_counts(since):
    """{time: số mã} của các phiên đã có khối ngoại từ `since` (dùng index theo time)."""
    return dict(db.session.execute(
        select(ForeignFlow.time, func.count()).where(ForeignFlow.time >= since).group_by(ForeignFlow.time)).all())


def foreign_tails(since):
    """Khối ngoại từ `since` của mọi mã: dòng (symbol, time, net_value, total_room, current_room), theo mã rồi time."""
    return db.session.execute(
        select(ForeignFlow.symbol, ForeignFlow.time, ForeignFlow.net_value, ForeignFlow.total_room, ForeignFlow.current_room)
        .where(ForeignFlow.time >= since).order_by(ForeignFlow.symbol, ForeignFlow.time)).all()


# Mã thanh khoản cao luôn có nến mỗi phiên: lấy danh sách phiên từ đây, nhảy trên khóa chính (symbol, time) của candles.
SESSION_PROBES = ("FPT", "HPG", "VNM", "SSI", "VCB", "MWG")


def trading_days(since):
    """Các phiên (unix giây 00:00 UTC) có trong kho nến từ `since`, tăng dần."""
    return sorted(db.session.execute(
        select(Candle.time).where(Candle.symbol.in_(SESSION_PROBES), Candle.time >= since).distinct()).scalars())
