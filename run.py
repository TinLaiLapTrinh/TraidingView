import os

from sqlalchemy import text

from app import create_app, database_label, db
from app.services import autoupdate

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


if __name__ == "__main__":
    check_database()
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    # Chế độ debug có tiến trình theo dõi file và tiến trình chạy app: chỉ tiến trình chạy app tự cập nhật.
    if not debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        autoupdate.start(app)
    app.run(
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "5000")),
        debug=debug,
    )
