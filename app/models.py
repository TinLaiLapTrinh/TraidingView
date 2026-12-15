"""Schema kho dữ liệu bộ lọc chỉ báo (code-first qua SQLAlchemy + Flask-Migrate/Alembic).

Xem docs/ke-hoach-bo-loc-chi-bao.md (mục 3). Hai bảng gốc — `symbols` (universe) và
`candles` (kho nến ngày) — cộng `signal_cache` tùy chọn. Chỉ báo (SMA/RSI...) KHÔNG lưu
thành cột mà tính lúc lọc từ `candles`. Dữ liệu nến do job backfill nạp, KHÔNG nằm trong
migration (migration chỉ dựng/sửa bảng).
"""

from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, Column, DateTime, Double, Integer, String, Text

from . import db


def _utcnow():
    return datetime.now(timezone.utc)


class Symbol(db.Model):
    """Universe: danh sách mã cần quét. Làm mới định kỳ (hàng tuần)."""

    __tablename__ = "symbols"

    ticker = Column(String(32), primary_key=True)             # "HOSE:FPT"
    symbol = Column(String(20), nullable=False, index=True)   # "FPT"
    exchange = Column(String(16), nullable=False)             # "HOSE"
    type = Column(String(16))                                 # stock / etf / index / fund
    name = Column(String(255))
    group_name = Column(String(64), index=True)               # nhóm ngành kiểu CTCK (services/groups.py)
    active = Column(Boolean, nullable=False, default=True)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class Candle(db.Model):
    """Nến NGÀY (giá điều chỉnh). `time` = unix giây UTC — khớp services/history.py.

    PK (symbol, time) đã là index phục vụ mọi truy vấn: đọc đuôi để lọc
    (WHERE symbol=? ORDER BY time DESC LIMIT n) và quét khoảng cho biểu đồ.
    """

    __tablename__ = "candles"

    symbol = Column(String(20), primary_key=True)             # "FPT" (không tiền tố sàn)
    time = Column(Integer, primary_key=True)                  # unix giây UTC
    open = Column(Double, nullable=False)
    high = Column(Double, nullable=False)
    low = Column(Double, nullable=False)
    close = Column(Double, nullable=False)
    volume = Column(BigInteger, nullable=False, default=0)


class SignalCache(db.Model):
    """Tùy chọn: kết quả một bộ lọc hay dùng, cache theo (filter_key, phiên).

    Không bắt buộc — lọc on-demand từ `candles` đã đủ nhanh cho quy mô ít người dùng.
    """

    __tablename__ = "signal_cache"

    filter_key = Column(String(128), primary_key=True)        # "sma_cross_up:10x15:D"
    date = Column(Integer, primary_key=True)                  # phiên (unix giây UTC)
    result_json = Column(Text, nullable=False)
    computed_at = Column(DateTime, default=_utcnow)


class Fundamental(db.Model):
    """Ảnh chụp dữ liệu cơ bản/định giá (mỗi mã một dòng, bản mới nhất).

    Nguồn: TradingView scanner (cùng chỗ với universe). Phục vụ bộ lọc định giá (P/E,
    P/B...), quy mô, ngành và hiệu quả — nhóm I/C/H/J/K trong docs. Cập nhật hằng ngày
    (P/E... đổi theo giá). Trường nào nguồn không có thì để NULL (vd EV/EBITDA của ngân hàng).
    """

    __tablename__ = "fundamentals"

    ticker = Column(String(32), primary_key=True)             # "HOSE:FPT"
    # Định giá (nhóm I)
    pe = Column(Double)
    pb = Column(Double)
    ps = Column(Double)
    ev_ebitda = Column(Double)
    peg = Column(Double)
    dividend_yield = Column(Double)                           # %
    # Quy mô / phân loại (nhóm C, H)
    market_cap = Column(BigInteger)                           # VND
    sector = Column(String(64))
    industry = Column(String(128))
    # Hiệu quả / tăng trưởng / sức khỏe (nhóm J, K)
    roe = Column(Double)                                      # %
    roa = Column(Double)                                      # %
    eps = Column(Double)                                      # VND (TTM)
    eps_growth = Column(Double)                               # % YoY
    revenue_growth = Column(Double)                           # % YoY
    net_margin = Column(Double)                               # %
    debt_to_equity = Column(Double)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)
