import os
import threading

from sqlalchemy import text

from app import create_app, database_label, db
from app.services import autoupdate, signals

app = create_app()


def check_database():
    """In DB đang dùng (che mật khẩu) và thử kết nối: sai cấu hình thì dừng, không chạy với DB khác."""
    label = database_label(app)
    with app.app_context():
        try:
            db.session.execute(text("SELECT 1"))
        except Exception as exc:
            reason = getattr(exc, "orig", None) or exc
            raise SystemExit(f" * Không kết nối được DB {label}: {reason}") from None
    print(f" * DB: {label}")


def warm_home():
    """Tải trước số liệu trang chủ ở luồng nền để lần mở đầu tiên hiện ngay."""
    with app.app_context():
        app.extensions["home"].warm()


if __name__ == "__main__":
    check_database()
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    host, port = os.getenv("HOST", "127.0.0.1"), int(os.getenv("PORT", "5000"))
    # Chế độ debug có tiến trình theo dõi file và tiến trình chạy app: chỉ tiến trình chạy app tự cập nhật.
    if not debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        autoupdate.start(app)
        local = "127.0.0.1" if host in ("", "0.0.0.0") else host  # bấm thông báo Windows mở trang Tín hiệu trên chính máy này
        signals.start(app, page_url=f"http://{local}:{port}/tin-hieu")
        threading.Thread(target=warm_home, name="home-warm", daemon=True).start()
    app.run(host=host, port=port, debug=debug)
