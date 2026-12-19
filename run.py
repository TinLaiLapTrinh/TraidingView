import os

from sqlalchemy import text

from app import create_app, database_label, db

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
    app.run(
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "0") == "1",
    )
