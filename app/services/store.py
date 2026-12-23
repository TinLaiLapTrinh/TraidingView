"""Ghi/đọc kho dữ liệu bộ lọc (symbols, candles).

Upsert hàng loạt theo dialect (MySQL / SQLite) để backfill nhanh — KHÔNG dùng ORM
từng dòng. Xem docs/ke-hoach-bo-loc-chi-bao.md (mục 3, 12.1).
"""

import datetime as dt

from sqlalchemy import func, select

from .. import db
from ..models import Candle, Fundamental, Symbol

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
