"""Schema kho dữ liệu bộ lọc chỉ báo (code-first qua SQLAlchemy + Flask-Migrate/Alembic).

Xem docs/ke-hoach-bo-loc-chi-bao.md (mục 3). Hai bảng gốc — `symbols` (universe) và
`candles` (kho nến ngày) — cộng `signal_cache` tùy chọn. Chỉ báo (SMA/RSI...) KHÔNG lưu
thành cột mà tính lúc lọc từ `candles`. Dữ liệu nến do job backfill nạp, KHÔNG nằm trong
migration (migration chỉ dựng/sửa bảng).
"""

from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, Column, DateTime, Double, ForeignKey, Integer, String, Text
from sqlalchemy.dialects import mysql

from . import db

# TEXT của MySQL chỉ chứa 64 KB: ngữ cảnh và câu trả lời của trợ lý dùng MEDIUMTEXT (16 MB). SQLite không phân biệt.
LONG_TEXT = Text().with_variant(mysql.MEDIUMTEXT(), "mysql")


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


class AssistantChat(db.Model):
    """Một cuộc trò chuyện với trợ lý AI trên trang biểu đồ (services/assistant.py).

    `context` là NGỮ CẢNH đã gửi kèm câu hỏi đầu (số liệu biểu đồ lúc bấm), giữ nguyên để xem lại và truy vấn được:
    câu hỏi sau trong cùng chat vẫn dùng đúng ngữ cảnh đó.
    """

    __tablename__ = "assistant_chats"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(32), nullable=False, index=True)   # "HOSE:FPT" hoặc "NGANH:BDS_TM"
    title = Column(String(255), nullable=False)               # "FPT · Ngày"
    frame = Column(String(16))                                # khung biểu đồ lúc dựng ngữ cảnh: D, W, 60...
    model = Column(String(96))                                # model của câu trả lời gần nhất
    context = Column(LONG_TEXT, nullable=False)
    created_at = Column(DateTime, default=_utcnow, index=True)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, index=True)


class AssistantMessage(db.Model):
    """Một tin nhắn trong chat. Tin của trợ lý được tạo ngay khi gửi (status running), luồng nền điền nội dung khi xong."""

    __tablename__ = "assistant_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(Integer, ForeignKey("assistant_chats.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(16), nullable=False)                 # user / assistant
    content = Column(LONG_TEXT, nullable=False, default="")
    model = Column(String(96))                                # model đã trả lời (tin của trợ lý)
    status = Column(String(16), nullable=False, default="done")  # running / done / error
    error = Column(String(500))
    created_at = Column(DateTime, default=_utcnow)
    finished_at = Column(DateTime)


class Sector(db.Model):
    """Chỉ số nhóm ngành đã tính sẵn (services/sector_index.py), để mở biểu đồ NGANH:... không phải tính lại.

    Tính lại bằng `flask refresh-sectors`, và tự chạy sau bước nạp nến hằng ngày. Nến của chỉ số nằm ở sector_candles.
    """

    __tablename__ = "sectors"

    code = Column(String(64), primary_key=True)               # "BDS_TM" (mã đầy đủ NGANH:BDS_TM)
    name = Column(String(64), nullable=False)                 # "BĐS_TM", tên nhóm trong services/groups.py
    members = Column(Text, nullable=False, default="")        # mã thành viên cách nhau dấu cách, thanh khoản giảm dần
    market_cap = Column(BigInteger)                           # VND, tổng vốn hóa các mã thành viên
    last_time = Column(Integer)                               # unix giây: nến mới nhất trong kho của các mã nhóm lúc tính
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class SectorCandle(db.Model):
    """Nến ngày của chỉ số nhóm ngành (điểm, không phải đồng). `time` = unix giây UTC như bảng candles."""

    __tablename__ = "sector_candles"

    code = Column(String(64), primary_key=True)               # "BDS_TM", khớp sectors.code
    time = Column(Integer, primary_key=True)
    open = Column(Double, nullable=False)
    high = Column(Double, nullable=False)
    low = Column(Double, nullable=False)
    close = Column(Double, nullable=False)
    volume = Column(BigInteger, nullable=False, default=0)    # tổng khối lượng các mã thành viên (cổ phiếu)
