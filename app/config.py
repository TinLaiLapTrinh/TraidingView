import os


def _csv_set(name, default):
    """Đọc biến môi trường dạng 'A,B,C' thành tập hợp chữ hoa."""
    return {e.strip().upper() for e in os.getenv(name, default).split(",") if e.strip()}


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
    JSON_AS_ASCII = False  # giữ nguyên tiếng Việt trong JSON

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

    # Sàn mà widget biểu đồ miễn phí của TradingView từ chối ("Mã giao dịch này chỉ có
    # trên TradingView") rồi tự đổi sang mã mặc định (Apple). Đã kiểm tra: HOSE bị chặn,
    # HNX và UPCOM thì không. Các sàn khác chưa kiểm tra — thêm vào đây nếu gặp lỗi tương tự.
    # Chỉ áp dụng cho sàn KHÔNG nằm trong HISTORY_EXCHANGES.
    WIDGET_UNSUPPORTED_EXCHANGES = _csv_set("WIDGET_UNSUPPORTED_EXCHANGES", "HOSE")
