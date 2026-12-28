import os


def _csv_set(name, default):
    """Đọc biến môi trường dạng 'A,B,C' thành tập hợp chữ hoa."""
    return {e.strip().upper() for e in os.getenv(name, default).split(",") if e.strip()}


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
    JSON_AS_ASCII = False  # giữ nguyên tiếng Việt trong JSON

    # Cơ sở dữ liệu (SQLAlchemy). DB_BACKEND chọn DB (xem resolve_database_uri trong
    # app/__init__.py): mysql -> DATABASE_URL | sqlite -> SQLITE_PATH | trống -> như cũ.
    DB_BACKEND = os.getenv("DB_BACKEND", "")
    DATABASE_URL = os.getenv("DATABASE_URL")
    SQLITE_PATH = os.getenv("SQLITE_PATH", "")  # trống -> instance/stockboard.db
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # TradingView
    DEFAULT_MARKET = os.getenv("DEFAULT_MARKET", "vietnam")
    REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", "10"))  # giây
    CACHE_TTL = int(os.getenv("CACHE_TTL", "15"))  # giây, 0 = tắt cache

    # Giao diện: chu kỳ tự động làm mới bảng giá (giây)
    REFRESH_INTERVAL = int(os.getenv("REFRESH_INTERVAL", "15"))

    # Lịch sử giá lấy theo yêu cầu khi mở chi tiết mã (nguồn VNDirect, chỉ phủ 3 sàn VN).
    # Mã thuộc các sàn này được vẽ bằng biểu đồ riêng (Lightweight Charts) thay vì widget.
    HISTORY_EXCHANGES = _csv_set("HISTORY_EXCHANGES", "HOSE,HNX,UPCOM")
    HISTORY_CACHE_TTL = int(os.getenv("HISTORY_CACHE_TTL", "60"))  # giây, 0 = tắt cache

    # Nút "Xuất báo cáo doanh nghiệp" in PDF bằng Chrome/Edge chạy ẩn (services/pdf_render.py). Trống = tự tìm ở chỗ cài
    # mặc định của Windows (Program Files) và PATH.
    BROWSER_PATH = os.getenv("BROWSER_PATH", "").strip()

    # DNSE OpenAPI: giá khớp lệnh realtime (WebSocket) cho mã sàn Việt Nam.
    # Để trống key/secret -> tắt realtime, app chạy như cũ (chỉ TradingView).
    DNSE_API_KEY = os.getenv("DNSE_API_KEY", "").strip()
    DNSE_API_SECRET = os.getenv("DNSE_API_SECRET", "").strip()
    DNSE_WS_URL = os.getenv("DNSE_WS_URL", "wss://ws-openapi.dnse.com.vn")  # sandbox: wss://ws-sb-openapi.dnse.com.vn
    DNSE_REST_URL = os.getenv("DNSE_REST_URL", "https://openapi.dnse.com.vn")
    DNSE_BOARD = os.getenv("DNSE_BOARD", "G1")  # G1 = bảng lô chẵn
    # Số mã tối đa theo dõi cùng lúc (DNSE hiện giới hạn 100 subscription mỗi kết nối).
    DNSE_MAX_SYMBOLS = int(os.getenv("DNSE_MAX_SYMBOLS", "100"))
    REALTIME_EXCHANGES = _csv_set("REALTIME_EXCHANGES", "HOSE,HNX,UPCOM")

    # RRG (xoay vòng ngành so với VNINDEX): giá realtime toàn thị trường từ VPS — API nội bộ của
    # bảng giá VPS, chặn theo IP nên app chỉ mở MỘT kết nối. VPS_ENABLED=0 -> RRG chỉ dùng kho nến.
    VPS_ENABLED = os.getenv("VPS_ENABLED", "1") == "1"
    VPS_WS_URL = os.getenv("VPS_WS_URL", "wss://bgdatafeed.vps.com.vn/socket.io/?EIO=4&transport=websocket")
    VPS_API_URL = os.getenv("VPS_API_URL", "https://bgapidatafeed.vps.com.vn")
    RRG_EXCHANGES = _csv_set("RRG_EXCHANGES", "HOSE,HNX,UPCOM")
    # Mã vào chỉ số ngành phải có giá trị giao dịch bình quân 20 phiên >= mức này (VND).
    RRG_MIN_VALUE = float(os.getenv("RRG_MIN_VALUE", "1e9"))

    # Trợ lý AI trên trang biểu đồ: services/llm.py gọi NVIDIA và Gemini, services/assistant.py dựng ngữ cảnh và lưu lịch sử.
    # Thiếu cả hai khóa -> tắt trợ lý. Model chọn được nằm ở MODELS trong services/assistant.py (chỉ hiện model có khóa).
    NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY", "").strip()
    NVIDIA_API_URL = os.getenv("NVIDIA_API_URL", "https://integrate.api.nvidia.com/v1")
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_API_URL = os.getenv("GEMINI_API_URL", "https://generativelanguage.googleapis.com/v1beta")
    ASSISTANT_MODEL = os.getenv("ASSISTANT_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b")  # model chọn sẵn
    # Giây chờ tối đa giữa hai đoạn chữ của mô hình. Gemini 3.8 Flash suy nghĩ ~60 giây mới ra chữ đầu (đo 23/12/2026).
    ASSISTANT_TIMEOUT = float(os.getenv("ASSISTANT_TIMEOUT", "180"))
    ASSISTANT_MAX_TOKENS = int(os.getenv("ASSISTANT_MAX_TOKENS", "2048"))  # độ dài tối đa một câu trả lời

    # Server tự cập nhật danh sách mã, cơ bản, vốn hóa, nến ngày mỗi ngày lúc này (giờ VN, HH:MM); lỡ giờ thì chạy bù khi
    # mở server. "off" = tắt. Chỉ run.py bật (xem services/autoupdate.py), CLI và test không chạy.
    AUTO_UPDATE_AT = os.getenv("AUTO_UPDATE_AT", "15:30")

    # Trang Tín hiệu: luồng nền lọc lại 15–30 phút một lần trong phiên (services/signals.py). Chỉ run.py bật; 0 = tắt.
    SIGNAL_SCAN = os.getenv("SIGNAL_SCAN", "1") == "1"

    # Quản lý danh mục khách: mật khẩu đăng nhập của một người dùng (routes/portfolio.py). Trống = không hỏi đăng nhập (người
    # dùng chọn 25/12/2026: tạm thời chưa cần), ai dùng máy chạy server đều xem được dữ liệu khách. Nên đặt thêm SECRET_KEY:
    # không có thì mỗi lần khởi động lại server phải đăng nhập lại.
    PORTFOLIO_PASSWORD = os.getenv("PORTFOLIO_PASSWORD", "")

    # Sàn mà widget biểu đồ miễn phí của TradingView từ chối ("Mã giao dịch này chỉ có
    # trên TradingView") rồi tự đổi sang mã mặc định (Apple). Đã kiểm tra: HOSE bị chặn,
    # HNX và UPCOM thì không. Các sàn khác chưa kiểm tra — thêm vào đây nếu gặp lỗi tương tự.
    # Chỉ áp dụng cho sàn KHÔNG nằm trong HISTORY_EXCHANGES.
    WIDGET_UNSUPPORTED_EXCHANGES = _csv_set("WIDGET_UNSUPPORTED_EXCHANGES", "HOSE")
