"""Engine lọc cổ phiếu theo điều kiện kỹ thuật, tính trên kho nến (MySQL).

Đọc đuôi nến từ bảng candles (không gọi mạng) -> tính chỉ báo -> dò điều kiện tại
phiên mới nhất -> trả danh sách mã khớp kèm thông tin hiển thị.
"""

from sqlalchemy import func, select

from .. import db
from ..models import Candle, Fundamental, Symbol
from . import indicators

SMA_PERIODS = (5, 10, 15, 20, 45)


def _load_tails(period):
    """Nạp (close, volume) gần đây của mọi mã, đủ để tính SMA(period) + dò cắt 1 phiên."""
    maxt = db.session.scalar(select(func.max(Candle.time)))
    if not maxt:
        return {}
    days = int((period + 5) * 1.6) + 15  # đủ số phiên giao dịch cho SMA(period)+1
    cutoff = maxt - days * 86400
    rows = db.session.execute(
        select(Candle.symbol, Candle.close, Candle.volume)
        .where(Candle.time >= cutoff)
        .order_by(Candle.symbol, Candle.time)
    )
    series = {}
    for sym, close, vol in rows:
        series.setdefault(sym, []).append((float(close), int(vol or 0)))
    return series


def _meta():
    """symbol (trần) -> {ticker, exchange, name}; và ticker -> sector."""
    meta = {
        sym: {"ticker": ticker, "exchange": exch, "name": name}
        for ticker, sym, exch, name in db.session.execute(
            select(Symbol.ticker, Symbol.symbol, Symbol.exchange, Symbol.name)
        )
    }
    # Nhóm ngành kiểu CTCK (symbols.group_name); mã chưa gán nhóm dùng ngành TradingView.
    sectors = dict(db.session.execute(select(Fundamental.ticker, Fundamental.sector)).all())
    sectors.update(
        db.session.execute(
            select(Symbol.ticker, Symbol.group_name).where(Symbol.group_name.is_not(None))
        ).all()
    )
    return meta, sectors


def price_cross_sma(period, direction="up", limit=500):
    """Giá cắt lên/xuống đường SMA(period) tại phiên mới nhất của mỗi mã."""
    if period not in SMA_PERIODS:
        raise ValueError(f"period phải thuộc {SMA_PERIODS}")
    if direction not in ("up", "down"):
        raise ValueError("direction phải là 'up' hoặc 'down'")

    series = _load_tails(period)
    meta, sectors = _meta()
    cross = indicators.crossed_up if direction == "up" else indicators.crossed_down

    items = []
    for sym, bars in series.items():
        if len(bars) < period + 1:
            continue
        closes = [b[0] for b in bars]
        line = indicators.sma(closes, period)
        if cross(closes, line):
            m = meta.get(sym, {})
            items.append({
                "ticker": m.get("ticker") or sym,
                "symbol": sym,
                "exchange": m.get("exchange"),
                "name": m.get("name"),
                "sector": sectors.get(m.get("ticker")),
                "close": round(closes[-1], 2),
                "sma": round(line[-1], 2),
                "volume": bars[-1][1],
            })

    items.sort(key=lambda x: x["volume"], reverse=True)  # thanh khoản cao lên đầu
    return items[:limit]
