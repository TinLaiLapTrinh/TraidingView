"""Schema kho dữ liệu bộ lọc chỉ báo (code-first qua SQLAlchemy + Flask-Migrate/Alembic).

Xem docs/ke-hoach-bo-loc-chi-bao.md (mục 3). Hai bảng gốc — `symbols` (universe) và
`candles` (kho nến ngày) — cộng `signal_cache` tùy chọn. Chỉ báo (SMA/RSI...) KHÔNG lưu
thành cột mà tính lúc lọc từ `candles`. Dữ liệu nến do job backfill nạp, KHÔNG nằm trong
migration (migration chỉ dựng/sửa bảng).
"""

from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, Column, Date, DateTime, Double, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import relationship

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
    # Thêm 26/12/2026 cho bộ lọc kiểu Vietstock / FireAnt (TradingView, đã dò có số cho mã VN; ngân hàng thiếu biên LN gộp,
    # thanh toán nhanh). Tiền theo đồng; % là phần trăm; "_q" = quý gần nhất so với cùng kỳ năm trước, còn lại 4 quý gần nhất.
    gross_margin = Column(Double)                             # %
    operating_margin = Column(Double)                         # %
    roic = Column(Double)                                     # %
    current_ratio = Column(Double)                            # lần
    quick_ratio = Column(Double)                              # lần
    beta = Column(Double)                                     # 1 năm, so với thị trường
    bvps = Column(Double)                                     # VND, giá trị sổ sách mỗi cổ phiếu
    p_fcf = Column(Double)                                    # giá ÷ dòng tiền tự do mỗi cổ phiếu
    payout_ratio = Column(Double)                             # %, cổ tức ÷ lợi nhuận
    net_income_growth = Column(Double)                        # % YoY, 4 quý
    net_income_growth_q = Column(Double)                      # % YoY, quý gần nhất
    revenue_growth_q = Column(Double)                         # % YoY, quý gần nhất
    eps_growth_q = Column(Double)                             # % YoY, quý gần nhất
    revenue = Column(Double)                                  # VND, 4 quý
    net_income = Column(Double)                               # VND, 4 quý
    total_assets = Column(Double)                             # VND
    total_equity = Column(Double)                             # VND
    total_debt = Column(Double)                               # VND, nợ vay
    free_cash_flow = Column(Double)                           # VND, 4 quý
    shares_outstanding = Column(Double)                       # cổ phiếu đang lưu hành
    float_shares = Column(Double)                             # cổ phiếu tự do chuyển nhượng
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class ForeignFlow(db.Model):
    """Giao dịch khối ngoại từng phiên của từng mã (VNDirect finfo /v4/foreigns, nạp bằng `flask refresh-foreign`).

    Giá trị theo đồng (nguồn trả đồng, không phải nghìn đồng: FPT 25/12/2026 mua 125 tỷ), khối lượng theo cổ phiếu.
    total_room: số cổ phiếu tối đa nhà đầu tư nước ngoài được nắm; current_room: phần còn được mua. Nước ngoài đang nắm
    = total_room − current_room. Có index theo `time` vì bộ lọc đọc N phiên gần nhất của mọi mã (bảng nhỏ, ~1.600 dòng mỗi phiên).
    """

    __tablename__ = "foreign_flows"

    symbol = Column(String(20), primary_key=True)             # "FPT" (không tiền tố sàn, như candles)
    time = Column(Integer, primary_key=True, index=True)      # unix giây UTC 00:00 của ngày giao dịch
    buy_value = Column(Double)
    sell_value = Column(Double)
    net_value = Column(Double)
    buy_volume = Column(BigInteger)
    sell_volume = Column(BigInteger)
    total_room = Column(BigInteger)
    current_room = Column(BigInteger)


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
    # Chủ của chat (users.id). None: chat từ trước khi có tài khoản (flask create-admin gán cho admin đầu tiên) hoặc lúc tắt đăng
    # nhập (AUTH_ENABLED=0, mọi chat dùng chung như cũ).
    user_id = Column(Integer, index=True)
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
    members = Column(Text, nullable=False, default="")        # mã thành viên cách nhau dấu cách (vốn hóa hoặc thanh khoản giảm dần)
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


class SignalEntry(db.Model):
    """Một mục trên trang Tín hiệu (services/signals.py). Người dùng chốt 26/12/2026: một mã có thể có nhiều mục (mục "gia tăng"
    nằm trên mục cũ, giá vào, hỗ trợ, kháng cự mới); trang hiện mọi mục đang theo dõi và signals.MAX_CLOSED mục đã đóng gần nhất.

    % thay đổi = last_price ÷ price − 1: dương là lời, âm là lỗ; đã bán 1/2 (half_price) thì giá bình quân hai nửa
    (half_price + last_price) ÷ 2 thay cho last_price. Mục đã đóng giữ last_price lúc đóng (giá đóng)."""

    __tablename__ = "signal_entries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(32), nullable=False, index=True)   # "HOSE:FPT"
    kind = Column(String(8), nullable=False, default="buy")   # buy (điểm mua) / add (mua gia tăng)
    strategy = Column(String(16))  # chiến lược Ichimoku chính của điểm mua (ichimoku_tp.PRIMARY); None: mục gia tăng, mục cũ
    status = Column(String(16), nullable=False, default="active")  # active (đang theo dõi) / target (chốt lời hoàn toàn) / removed (chấm dứt)
    price = Column(Double, nullable=False)                    # giá vào (đồng): giá lúc báo
    support = Column(Double)                                  # hỗ trợ (đồng), đáy xoay gần nhất dưới giá vào
    resistance = Column(Double)                               # kháng cự (đồng), đỉnh xoay gần nhất trên giá vào
    last_price = Column(Double)                               # giá lúc quét gần nhất (đồng)
    atr = Column(Double)                                      # ATR14 lúc báo (đồng)
    stop = Column(Double)                                     # cắt lỗ (đồng): giá vào − 4%, làm tròn bước giá (signals.stop_of)
    target = Column(Double)                                   # mục tiêu đang dùng (đồng): tự tính hoặc người dùng sửa
    target_auto = Column(Double)                              # mục tiêu tự tính (để trả lại khi người dùng xóa số tự sửa)
    target_src = Column(String(64))                           # nguồn mục tiêu tự tính: "dao găm 65", "VPVR POC"...
    target_manual = Column(Boolean, nullable=False, default=False)  # người dùng tự sửa mục tiêu
    half_price = Column(Double)  # điểm mua Ichimoku: giá chạm mục tiêu thì bán 1/2 ở mục tiêu (đồng); None: chưa bán
    half_at = Column(DateTime)   # UTC, lúc bán 1/2; phần còn lại giữ tới tín hiệu yếu (signals._exit)
    note = Column(String(255))                                # lý do vào; khi đóng thì lý do đóng đứng trước
    signaled_at = Column(DateTime, nullable=False, default=_utcnow, index=True)  # UTC
    removed_at = Column(DateTime)                             # UTC, lúc đóng (chốt lời hoàn toàn hoặc chấm dứt)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)
    # Lịch sử thay đổi (báo, cắt lỗ, mục tiêu, bán 1/2, đóng, ghi chú), cũ -> mới; xóa mục thì xóa theo
    events = relationship("SignalEvent", cascade="all, delete-orphan", lazy="selectin", order_by="SignalEvent.id")


class SignalEvent(db.Model):
    """Một thay đổi của mục trên trang Tín hiệu (người dùng yêu cầu 26/12/2026: bấm vào mã xem dữ liệu đã báo và lịch sử thay
    đổi). Chữ viết sẵn tiếng Việt, giá theo đồng."""

    __tablename__ = "signal_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    entry_id = Column(Integer, ForeignKey("signal_entries.id", ondelete="CASCADE"), nullable=False, index=True)
    at = Column(DateTime, nullable=False)        # UTC
    kind = Column(String(16), nullable=False)    # buy / add (báo), stop, target, half, close, note
    text = Column(String(255), nullable=False)


# ---------- Quản lý danh mục (trang quản trị; services/clients.py, quy tắc ở services/portfolio_rules.py) ----------
# Thiết kế người dùng chốt 26/12/2026. Giá là đồng. Xóa khách thì xóa hết mã và việc gắn với khách (clients.delete_client).

class Client(db.Model):
    """Một khách: mã (KH001), ghi chú, tiền hai tiểu khoản (người dùng chốt 28/12/2026); người dùng tự giữ bảng đối chiếu tên,
    số tài khoản bên ngoài. Tiền trống (None) = chưa nhập, khác 0."""

    __tablename__ = "clients"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(32), nullable=False, unique=True)    # "KH001"
    note = Column(Text)
    cash_normal = Column(Double)                              # tiền TK thường, đồng
    cash_margin = Column(Double)                              # tiền TK margin, đồng
    margin_debt = Column(Double)                              # dư nợ margin, đồng (≥ 0)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class ClientPosition(db.Model):
    """Một mã khách đang giữ ở một tiểu khoản: người dùng nhập, sửa trực tiếp, hoặc lệnh Mua/Bán tự cập nhật. Mỗi khách một dòng
    mỗi mã mỗi tiểu khoản."""

    __tablename__ = "client_positions"
    __table_args__ = (UniqueConstraint("client_id", "account", "symbol", name="uq_client_positions_account_symbol"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    client_id = Column(Integer, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    account = Column(String(8), nullable=False, default="thuong", server_default="thuong")  # portfolio_rules.ACCOUNTS
    symbol = Column(String(20), nullable=False)               # "FPT" (dạng của bảng candles)
    qty = Column(BigInteger)                                  # khối lượng, cổ phiếu
    avg_cost = Column(Double)                                 # giá vốn, đồng
    stop_loss = Column(Double)                                # giá cắt lỗ, đồng: đóng cửa dưới mức này thì báo Thủng cắt lỗ
    take_profit = Column(Double)                              # giá chặn lãi, đồng: chạm thì ghi chú
    note = Column(String(500))
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class SymbolNote(db.Model):
    """Ghi chú riêng của người dùng cho một mã ở tab Tổng hợp (chung cho mọi khách)."""

    __tablename__ = "portfolio_symbol_notes"

    symbol = Column(String(20), primary_key=True)             # "FPT"
    note = Column(Text, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class PortfolioTask(db.Model):
    """Một việc ở cột Việc cần xử lý. Thứ tự do người dùng tự xếp (position nhỏ đứng trên); sửa, xóa tùy ý."""

    __tablename__ = "portfolio_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(200), nullable=False)
    content = Column(Text)
    client_id = Column(Integer, ForeignKey("clients.id", ondelete="CASCADE"), index=True)  # có thể trống: việc chung
    symbol = Column(String(20))                               # có thể trống
    due_date = Column(Date)
    status = Column(String(16), nullable=False, default="chua_lam")  # portfolio_rules.TASK_STATUSES
    position = Column(Integer, nullable=False, default=0, index=True)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class ClientTrade(db.Model):
    """Sổ lệnh (người dùng chốt 28/12/2026): mỗi lần Mua/Bán một mã ở một tiểu khoản. Ghi lệnh thì giá vốn, khối lượng, tiền tự
    cập nhật; cash_change, debt_change lưu đúng phần tiền đã đổi để hủy lệnh trả lại chính xác."""

    __tablename__ = "client_trades"

    id = Column(Integer, primary_key=True, autoincrement=True)
    client_id = Column(Integer, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    account = Column(String(8), nullable=False)               # portfolio_rules.ACCOUNTS
    symbol = Column(String(20), nullable=False)               # "FPT"
    side = Column(String(4), nullable=False)                  # "mua" | "ban"
    trade_date = Column(Date, nullable=False)
    qty = Column(BigInteger, nullable=False)                  # cổ phiếu
    price = Column(Double, nullable=False)                    # đồng
    fee = Column(Double)                                      # phí + thuế, đồng
    cost_basis = Column(Double)                               # lệnh bán: giá vốn bình quân lúc bán, đồng
    realized_pnl = Column(Double)                             # lệnh bán: lãi/lỗ đã chốt sau phí, đồng
    cash_change = Column(Double)                              # tiền tiểu khoản đã cộng (+) / trừ (−), đồng; None = chưa nhập tiền
    debt_change = Column(Double)                              # dư nợ margin đã tăng (+) / giảm (−), đồng
    note = Column(String(200))
    created_at = Column(DateTime, default=_utcnow)


class ClientNavSnapshot(db.Model):
    """Ảnh chụp NAV một khách tại một phiên (người dùng chốt 28/12/2026: chụp mỗi ngày, không tính ngược). `day` là ngày của giá
    đóng cửa đã dùng (phiên mới nhất trong kho), không phải ngày bấm. `flow` = nạp/rút ròng trong phiên (sửa tay tiền, dư nợ,
    khối lượng), trừ ra khi tính lợi nhuận."""

    __tablename__ = "client_nav_snapshots"
    __table_args__ = (UniqueConstraint("client_id", "day", name="uq_client_nav_day"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    client_id = Column(Integer, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    day = Column(Date, nullable=False)
    nav = Column(Double, nullable=False)                      # tiền + giá trị cổ phiếu − dư nợ, đồng
    cash = Column(Double, nullable=False, default=0)
    stock_value = Column(Double, nullable=False, default=0)
    margin_debt = Column(Double, nullable=False, default=0)
    flow = Column(Double, nullable=False, default=0)          # đồng
    complete = Column(Boolean, nullable=False, default=True)  # False: có mã thiếu giá, NAV thấp hơn thật
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


# ---------- Tài khoản và quyền (services/auth.py, services/permissions.py; người dùng chốt 28/12/2026) ----------
# Hai vai trò: admin dùng được mọi trang, mọi API; client chỉ dùng mục admin đã cấp. Tài khoản tự đăng ký chờ admin duyệt.
# Cột tên `perm`, `name` thay cho `key`: KEY là từ khóa của MySQL.

class User(db.Model):
    """Một tài khoản. Đăng nhập bằng email + mật khẩu, hoặc bằng Google (google_sub). Mật khẩu chỉ lưu bản băm (werkzeug,
    scrypt). token_version tăng khi khóa tài khoản, đổi vai trò, đổi mật khẩu hay đăng xuất mọi nơi: access token cũ hết hiệu lực
    ngay ở yêu cầu kế tiếp, không phải chờ hết 15 phút."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String(255), nullable=False, unique=True)  # luôn chữ thường
    name = Column(String(100))
    password_hash = Column(String(255))                       # None: tài khoản chỉ đăng nhập bằng Google
    google_sub = Column(String(64), unique=True)              # mã tài khoản Google ("sub"): không đổi kể cả khi người dùng đổi email
    role = Column(String(16), nullable=False, default="client")      # admin / client
    status = Column(String(16), nullable=False, default="pending")   # pending (chờ duyệt) / active / denied / disabled
    note = Column(String(255))                                # ghi chú của admin, lý do từ chối
    ai_token_limit = Column(Integer)                          # token AI mỗi ngày; None = AI_TOKEN_LIMIT trong .env; 0 = không dùng AI
    token_version = Column(Integer, nullable=False, default=0)
    settings_version = Column(Integer, nullable=False, default=0)  # tăng mỗi lần lưu user_settings: trình duyệt biết bản mình cũ
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)
    approved_at = Column(DateTime)                            # UTC, lúc admin duyệt hoặc từ chối
    approved_by = Column(Integer)                             # id admin đã duyệt / từ chối
    last_login_at = Column(DateTime)


class UserPermission(db.Model):
    """Một mục admin cấp cho một client: khóa trong services/permissions.CATALOG (page.news, api.news, ind.trade...).
    Mục hiển thị (show.*) ai cũng có sẵn nên ghi ngược: dòng "off:show.rsi" là đã tắt."""

    __tablename__ = "user_permissions"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    perm = Column(String(64), primary_key=True)
    granted_at = Column(DateTime, default=_utcnow)
    granted_by = Column(Integer)                              # id admin đã cấp


class PermissionSetting(db.Model):
    """Công tắc chung của một mục. enabled False: đóng với mọi client, kể cả người đã được cấp (admin vẫn dùng). default_grant:
    cấp sẵn khi duyệt tài khoản mới. Mục chưa có dòng ở đây dùng mặc định trong CATALOG: thêm mục mới không cần migration."""

    __tablename__ = "permission_settings"

    perm = Column(String(64), primary_key=True)
    enabled = Column(Boolean, nullable=False, default=True)
    default_grant = Column(Boolean, nullable=False, default=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class RefreshToken(db.Model):
    """Một phiên đăng nhập. Chỉ lưu SHA-256 của refresh token: lộ database cũng không dùng lại được token."""

    __tablename__ = "refresh_tokens"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True)
    created_at = Column(DateTime, default=_utcnow)
    expires_at = Column(DateTime, nullable=False)             # UTC
    last_used_at = Column(DateTime)
    revoked_at = Column(DateTime)                             # đăng xuất, admin thu hồi
    user_agent = Column(String(255))
    ip = Column(String(64))


class UserSetting(db.Model):
    """Cài đặt giao diện riêng từng tài khoản (người dùng chốt 28/12/2026): bản trên server của các khóa localStorage
    "stockboard.*" (tab biểu đồ, hình vẽ, chỉ báo, danh mục theo dõi...). js/settings-sync.js chép qua lại."""

    __tablename__ = "user_settings"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    name = Column(String(128), primary_key=True)              # khóa localStorage, vd "stockboard.tabs.v1"
    value = Column(LONG_TEXT, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class AiUsage(db.Model):
    """Token trợ lý AI một tài khoản đã dùng trong một ngày (giờ Việt Nam). Hạn mức: users.ai_token_limit."""

    __tablename__ = "ai_usage"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    day = Column(Date, primary_key=True)
    tokens = Column(BigInteger, nullable=False, default=0)
    requests = Column(Integer, nullable=False, default=0)
    estimated = Column(Integer, nullable=False, default=0)    # số câu phải ước tính theo số ký tự vì mô hình không báo số token
