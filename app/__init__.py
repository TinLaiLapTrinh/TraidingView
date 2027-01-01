import os

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.engine import make_url

load_dotenv()  # đọc .env (nếu có) trước khi Config đọc biến môi trường

# Extension dùng chung (khởi tạo rỗng, gắn vào app trong create_app).
db = SQLAlchemy()
migrate = Migrate()

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_BACKENDS = ("mysql", "sqlite")


def resolve_database_uri(config, instance_path):
    """Chọn chuỗi kết nối theo DB_BACKEND (đặt trong .env, xem .env.example).

    mysql  -> DATABASE_URL, bắt buộc có và phải là MySQL. Sai/thiếu thì báo lỗi ngay,
              KHÔNG lặng lẽ lùi về SQLite.
    sqlite -> file SQLITE_PATH (mặc định instance/stockboard.db; đường dẫn tương đối tính
              từ thư mục dự án), bỏ qua DATABASE_URL.
    trống  -> cách cũ: có DATABASE_URL thì dùng, không thì SQLite.
    """
    backend = (config.get("DB_BACKEND") or "").strip().lower()
    url = (config.get("DATABASE_URL") or "").strip()
    if backend and backend not in DB_BACKENDS:
        raise RuntimeError(f"DB_BACKEND={backend!r} không hợp lệ: chỉ nhận mysql hoặc sqlite.")

    if backend == "mysql":
        if not url:
            raise RuntimeError(
                "DB_BACKEND=mysql nhưng DATABASE_URL trống: điền DATABASE_URL trong .env "
                "hoặc đặt DB_BACKEND=sqlite."
            )
        if make_url(url).get_backend_name() != "mysql":
            raise RuntimeError(
                "DB_BACKEND=mysql nhưng DATABASE_URL không phải MySQL "
                "(cần dạng mysql+pymysql://user:mat_khau@host:3306/stockboard)."
            )
        return url
    if backend == "" and url:
        return url

    path = (config.get("SQLITE_PATH") or "").strip() or os.path.join(instance_path, "stockboard.db")
    if not os.path.isabs(path):
        path = os.path.join(PROJECT_ROOT, path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return "sqlite:///" + path


def database_label(app):
    """Chuỗi kết nối đang dùng, đã che mật khẩu (để in ra log / CLI)."""
    return make_url(app.config["SQLALCHEMY_DATABASE_URI"]).render_as_string(hide_password=True)


def create_app(config_object="app.config.Config"):
    app = Flask(__name__)
    app.config.from_object(config_object)

    # Cơ sở dữ liệu (code-first: schema ở app/models.py, migration do Flask-Migrate quản).
    # Chọn MySQL hay SQLite bằng DB_BACKEND trong .env (xem resolve_database_uri).
    os.makedirs(app.instance_path, exist_ok=True)
    db_uri = resolve_database_uri(app.config, app.instance_path)
    app.config["SQLALCHEMY_DATABASE_URI"] = db_uri
    app.config.setdefault("SQLALCHEMY_TRACK_MODIFICATIONS", False)
    db.init_app(app)
    # render_as_batch chỉ cần cho SQLite (ALTER hạn chế); MySQL/Postgres thì không.
    migrate.init_app(app, db, render_as_batch=db_uri.startswith("sqlite"))
    from . import models  # noqa: F401  (để Alembic "thấy" models khi autogenerate)

    from .services.history import HistoryClient, HistoryError
    from .services.tradingview import TradingViewClient, TradingViewError

    app.extensions["tradingview"] = TradingViewClient(
        timeout=app.config["REQUEST_TIMEOUT"],
        cache_ttl=app.config["CACHE_TTL"],
    )
    app.extensions["history"] = HistoryClient(
        timeout=app.config["REQUEST_TIMEOUT"],
        cache_ttl=app.config["HISTORY_CACHE_TTL"],
    )

    # Số lãi suất realtime (trang Lãi suất, /api/rates/stream): chỉ tạo đối tượng, CHƯA kết nối. Websocket báo giá
    # TradingView mở khi có người xem đầu tiên, đóng khi không còn ai xem.
    from .services import rates
    from .services.dulieukinhte import DlktClient, DlktError
    from .services.stockbiz import StockbizClient, StockbizError
    from .services.cafef import CafefClient, CafefError
    from .services.bankreports import BankReportsClient, BankReportsError
    from .services.tradingview import QuoteStream

    app.extensions["rate_quotes"] = QuoteStream(rates.TICKERS)
    # Số NHNN, HNX (Dữ Liệu Kinh Tế) và lãi suất tiết kiệm (Stockbiz) của trang Lãi suất: chỉ đọc khi có người xem.
    # Mọi điểm NHNN/HNX đã đọc được lưu thêm vào instance/ để lịch sử dài dần (trang công khai chỉ có ~31 kỳ).
    app.extensions["dulieukinhte"] = DlktClient(
        timeout=app.config["REQUEST_TIMEOUT"],
        archive_path=os.path.join(app.instance_path, "lai-suat-dulieukinhte.json"),
    )
    app.extensions["stockbiz"] = StockbizClient(timeout=app.config["REQUEST_TIMEOUT"])
    # Dự phòng của Stockbiz (chỉ lãi suất tại quầy); /api/rates/deposits ghi rõ khi phải dùng.
    app.extensions["cafef"] = CafefClient(timeout=app.config["REQUEST_TIMEOUT"])
    # Số báo cáo tài chính quý từng ngân hàng (lãi cho vay, chi phí vốn bình quân): trang tĩnh ~2,8 MB, chờ lâu hơn.
    app.extensions["bankreports"] = BankReportsClient(timeout=max(30, app.config["REQUEST_TIMEOUT"]))

    # Tin tức (trang /tin-tuc, mục Tin tức của trang biểu đồ): chỉ tạo đối tượng, đọc báo khi có người xem.
    from .services.news import NewsError, NewsService

    app.extensions["news"] = NewsService(app.extensions["history"])

    from .services.dnse import DnseChartClient

    # Nến 1 giờ của DNSE: không cần key, khác với giá realtime bên dưới.
    app.extensions["dnse_chart"] = DnseChartClient(
        timeout=app.config["REQUEST_TIMEOUT"],
        cache_ttl=app.config["HISTORY_CACHE_TTL"],
    )

    # Giá realtime DNSE: chỉ tạo đối tượng, CHƯA kết nối. WebSocket mở khi có người xem đầu
    # tiên (/api/stream), nên chạy CLI/test không đụng tới DNSE.
    app.extensions["dnse"] = None
    if app.config["DNSE_API_KEY"] and app.config["DNSE_API_SECRET"]:
        from .services.dnse import DnseRestClient, DnseStream

        key, secret = app.config["DNSE_API_KEY"], app.config["DNSE_API_SECRET"]
        app.extensions["dnse"] = DnseStream(
            key,
            secret,
            ws_url=app.config["DNSE_WS_URL"],
            rest=DnseRestClient(
                key, secret, base_url=app.config["DNSE_REST_URL"], timeout=app.config["REQUEST_TIMEOUT"]
            ),
            board=app.config["DNSE_BOARD"],
            max_symbols=app.config["DNSE_MAX_SYMBOLS"],
        )

    # RRG + nguồn giá VPS: chỉ tạo đối tượng; kết nối mở khi có người xem RRG đầu tiên.
    from .services.rrg import RrgService
    from .services.vps import VpsFeed

    feed = None
    if app.config["VPS_ENABLED"]:
        feed = VpsFeed(
            ws_url=app.config["VPS_WS_URL"], api_url=app.config["VPS_API_URL"], timeout=app.config["REQUEST_TIMEOUT"]
        )
    app.extensions["vps"] = feed
    if feed is not None and app.extensions["dnse"] is not None:
        app.extensions["dnse"].ref_fallback = feed.session_refs  # DNSE REST lỗi (máy chủ nước ngoài): % vẫn tính được
    app.extensions["rrg"] = RrgService(
        app.extensions["history"],
        feed,
        exchanges=sorted(app.config["RRG_EXCHANGES"]),
        min_value=app.config["RRG_MIN_VALUE"],
    )

    # Bộ lọc và trang Tín hiệu: đuôi nến trong bộ nhớ + giá trong phiên của VPS (REST), nạp khi lọc lần đầu.
    from .services.filters import FilterData

    app.extensions["filter_data"] = FilterData(vps=feed)

    # Bộ lọc người dùng đã lưu (instance/saved_filters.json), dùng chung cho trang Bộ lọc, Tín hiệu, Quản lý danh mục.
    from .services.saved_filters import SavedFilters

    app.extensions["saved_filters"] = SavedFilters(app.instance_path)
    # Có đăng nhập: mỗi client một bản bộ lọc đã lưu (instance/users/u<id>/); admin dùng bản chung ở trên.
    from .services.saved_filters import SavedFilterBook

    app.extensions["saved_filters_users"] = SavedFilterBook(app.instance_path)

    # Đăng nhập Google (services/google_oauth.py): chỉ tạo đối tượng, gọi Google khi có người bấm nút. Thiếu khóa thì ẩn nút.
    from .services.google_oauth import GoogleOAuth

    app.extensions["google"] = GoogleOAuth(app.config["GOOGLE_CLIENT_ID"], app.config["GOOGLE_CLIENT_SECRET"],
                                           timeout=app.config["REQUEST_TIMEOUT"])

    # Khung hạn mức rủi ro của trang Quản lý danh mục (instance/portfolio_limits.json, người dùng chốt 28/12/2026).
    from .services.clients import PortfolioLimits

    app.extensions["portfolio_limits"] = PortfolioLimits(app.instance_path)

    # Trang Tín hiệu: cấu hình ở instance/signals.json, danh sách ở bảng signal_entries. Luồng quét nền do run.py bật.
    from .services.signals import SignalService

    app.extensions["signals"] = SignalService(app.instance_path)

    # Chỉ số nhóm ngành (NGANH:BDS_TM...) cho trang biểu đồ: tính từ kho nến khi có người xem.
    from .services.sector_index import SectorIndexService

    app.extensions["sector_index"] = SectorIndexService()

    # Trang Nhóm ngành: bảng mọi mã theo nhóm, tính từ kho nến khi có người mở rồi giữ một lúc.
    from .services.groups import GroupBoard

    app.extensions["groups"] = GroupBoard()

    # Đường Dự đoán AI của Ichimoku dự phóng: tính bằng code trang backtest khi có người xem; module đó nạp ở lần đầu cần tới.
    from .services.ai_forecast import AiForecast

    app.extensions["ai_forecast"] = AiForecast()

    # Trang chủ Tổng quan thị trường: chỉ tạo đối tượng, gọi nguồn khi có người mở trang.
    from .services.home import HomeService

    app.extensions["home"] = HomeService(app.extensions["tradingview"], app.extensions["history"], app.instance_path)
    # Trang Bảng giá kiểu bảng điện: SSI iBoard (cổ phiếu, ETF, chứng quyền, lô lẻ), VPS (phái sinh, trái phiếu, dự phòng). Chỉ tạo đối tượng.
    from .services.board import BoardError, BoardService
    from .services.ssi import SsiClient

    app.extensions["board"] = BoardService(SsiClient(timeout=app.config["REQUEST_TIMEOUT"]), feed, app.extensions["home"])

    # Trang Hàng hóa: TradingView (thế giới), Simplize (giá trong nước theo ngày), SJC (vàng miếng). Chỉ tạo client.
    from .services.commodities import CommodityService
    from .services.simplize import SimplizeClient
    from .services.sjc import SjcClient

    app.extensions["commodities"] = CommodityService(
        app.extensions["tradingview"],
        SimplizeClient(timeout=app.config["REQUEST_TIMEOUT"]),
        SjcClient(timeout=app.config["REQUEST_TIMEOUT"]),
    )

    from .services.sector_board import SectorBoard

    # Hai tab của trang Nhóm ngành: dùng chung giá phiên của trang chủ và nến giờ của RRG
    app.extensions["sector_board"] = SectorBoard(app.extensions["history"], app.extensions["home"], app.extensions["rrg"])

    # Trang chủ: đồng hồ tâm lý thị trường, dòng tiền theo nhóm vốn hóa (đọc kho khi có người mở hoặc lúc warm_up).
    # Thanh Thông tin trang biểu đồ: BCTC 5 quý, điểm doanh nghiệp và báo cáo PDF. Chỉ tạo đối tượng, chưa gọi mạng.
    from .services.financials import FinancialService
    from .services.market_mood import MarketMoodService, MoodError

    app.extensions["market_mood"] = MarketMoodService(app.extensions["history"], app.extensions["home"], app.instance_path)
    app.extensions["financials"] = FinancialService(app.extensions["history"])

    # Trợ lý AI của trang biểu đồ: chỉ tạo client, chưa gọi mạng. Thiếu khóa nào thì model của nhà cung cấp đó không hiện.
    from .services.assistant import AssistantError, AssistantService
    from .services.llm import GeminiClient, NvidiaClient

    cfg = app.config
    app.extensions["assistant"] = AssistantService(
        {
            "nvidia": NvidiaClient(cfg["NVIDIA_API_KEY"], cfg["NVIDIA_API_URL"], cfg["ASSISTANT_TIMEOUT"])
            if cfg["NVIDIA_API_KEY"] else None,
            "gemini": GeminiClient(cfg["GEMINI_API_KEY"], cfg["GEMINI_API_URL"], cfg["ASSISTANT_TIMEOUT"])
            if cfg["GEMINI_API_KEY"] else None,
        },
        default_model=cfg["ASSISTANT_MODEL"],
        max_tokens=cfg["ASSISTANT_MAX_TOKENS"],
    )

    @app.context_processor
    def realtime_context():
        return {
            "realtime": {
                "enabled": app.extensions.get("dnse") is not None,
                "exchanges": sorted(app.config["REALTIME_EXCHANGES"]),
            }
        }

    from .routes import guard
    from .routes.admin import bp as admin_bp
    from .routes.api import bp as api_bp
    from .routes.auth import bp as auth_bp
    from .routes.pages import bp as pages_bp
    from .routes.portfolio import bp as portfolio_bp

    app.register_blueprint(pages_bp)
    app.register_blueprint(api_bp, url_prefix="/api")
    app.register_blueprint(portfolio_bp)  # trang /quan-ly-danh-muc và /api/portfolio/..., /api/clients...
    app.register_blueprint(auth_bp)  # /dang-nhap, /dang-ky, /api/auth/..., /api/me/settings, /auth/google...
    app.register_blueprint(admin_bp)  # /api/admin/..., Swagger /api/docs, /api/openapi.json (chỉ admin)
    # Đăng nhập, phân quyền ở mọi yêu cầu (AUTH_ENABLED=0: không chặn gì). Xem routes/guard.py.
    guard.install(app)

    # Đường dẫn file tĩnh kèm ?v=<giờ sửa file>: sửa JS, CSS xong thì trình duyệt tải bản mới ngay. Không có số này, trình duyệt
    # có thể dùng bản cũ trong bộ nhớ đệm cho vài file mà tải mới vài file khác, trang chạy lẫn hai phiên bản code.
    @app.url_defaults
    def static_version(endpoint, values):
        if endpoint != "static" or "v" in values or "filename" not in values:
            return
        try:
            values["v"] = int(os.stat(os.path.join(app.static_folder, values["filename"])).st_mtime)
        except OSError:
            pass  # file không có: để link như cũ, trình duyệt báo 404

    @app.after_request
    def static_cache(response):
        """Link có ?v= đổi theo giờ sửa file nên trình duyệt giữ được lâu: mở trang không phải tải lại JS, CSS."""
        if request.endpoint == "static" and request.args.get("v") and response.status_code == 200:
            response.cache_control.no_cache = None
            response.cache_control.public = True
            response.cache_control.max_age = 30 * 86400
            response.cache_control.immutable = True
        return response

    from .cli import register_cli

    register_cli(app)

    from .services.dnse import DnseError

    @app.errorhandler(TradingViewError)
    @app.errorhandler(DlktError)
    @app.errorhandler(StockbizError)
    @app.errorhandler(CafefError)
    @app.errorhandler(BankReportsError)
    @app.errorhandler(NewsError)
    @app.errorhandler(BoardError)
    @app.errorhandler(HistoryError)
    @app.errorhandler(DnseError)  # nến chỉ số chỉ có ở DNSE (VNXALLSHARE, VN50GROWTH): DNSE lỗi thì báo, không lùi nguồn khác
    def handle_upstream_error(exc):
        return jsonify(error=str(exc)), 502

    @app.errorhandler(ValueError)
    def handle_value_error(exc):
        return jsonify(error=str(exc)), 400

    from .services.ai_quota import QuotaError
    from .services.auth import AuthError

    @app.errorhandler(AuthError)
    def handle_auth_error(exc):
        return jsonify(error=str(exc), code=exc.code), exc.status

    @app.errorhandler(QuotaError)
    def handle_quota(exc):
        return jsonify(error=str(exc)), 429

    from .services.rrg import RrgError

    @app.errorhandler(RrgError)
    @app.errorhandler(AssistantError)
    @app.errorhandler(MoodError)
    def handle_unavailable(exc):
        return jsonify(error=str(exc)), 503

    @app.errorhandler(404)
    def handle_404(exc):
        if request.path.startswith("/api/"):
            return jsonify(error="Không tìm thấy"), 404
        return exc

    return app
