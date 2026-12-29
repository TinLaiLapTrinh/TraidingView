"""Điểm chạy trên máy chủ (gunicorn đứng sau Caddy hoặc nginx). Trên máy cá nhân vẫn dùng `python run.py`.

    gunicorn wsgi:app --workers 1 --worker-class gthread --threads 100 --bind 127.0.0.1:5000

Khác `gunicorn "app:create_app()"`: có bật tự cập nhật hằng ngày, quét tín hiệu, nạp trước (create_app không bật để CLI và test khỏi
gọi mạng), và nhận đúng IP, HTTPS của khách.

- `--workers 1`, không dùng `--preload`: mỗi tiến trình mở riêng một kết nối VPS, DNSE và tự quét tín hiệu một lần nữa, mà VPS chặn IP
  mở nhiều kết nối; `--preload` thì việc nền chạy ở tiến trình cha, trang không thấy kết quả.
- `--threads 100`: mỗi tab đang xem giá realtime giữ một luồng.
- `--bind 127.0.0.1`: chỉ proxy trên cùng máy gọi được. Mở thẳng cổng này ra ngoài thì ai cũng tự khai được X-Forwarded-For.
"""

from werkzeug.middleware.proxy_fix import ProxyFix

from run import app, check_database, start_background

# Proxy gọi app bằng http từ 127.0.0.1. Không đọc X-Forwarded-*, app coi mọi khách là một IP (một người gõ sai mật khẩu 20 lần là khóa
# đăng nhập của tất cả) và tưởng trang chạy http (cookie thiếu Secure, sai địa chỉ quay về của Google). Số 1: chỉ tin giá trị do proxy
# ngay trước app ghi, là giá trị cuối; phần đứng trước do khách tự gửi. Chèn thêm một lớp proxy (vd. Cloudflare) thì phải xem lại.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

check_database()
start_background()
