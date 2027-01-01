import os
import threading
import time

from sqlalchemy import text

from app import create_app, database_label, db
from app.services import autoupdate, rates, signals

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


def warm_up():
    """Nạp trước ở luồng nền lúc khởi động để lần mở đầu tiên của các trang nặng hiện ngay (người dùng yêu cầu 26/12/2026; đo
    trên MySQL thật: RRG ~13 giây, bộ lọc ~3 giây, tin tức ~4 giây khi chưa nạp). Sau đó mỗi phần tự làm mới ngầm khi hết hạn
    (cache.Refresher). Đuôi nến đi trước vì trang chủ dùng chung với bộ lọc. Không mở DNSE, VPS: chỉ kết nối khi có người xem."""
    steps = (
        ("đuôi nến bộ lọc", lambda: app.extensions["filter_data"].tails()),
        ("trang chủ", lambda: app.extensions["home"].warm()),
        # Lần đầu (chưa có instance/market_mood.json) đọc ~6 năm nến cả sàn, 1–2 phút; sau đó chỉ nạp file.
        ("tâm lý thị trường", lambda: app.extensions["market_mood"].warm()),
        ("RRG", lambda: app.extensions["rrg"].warm()),
        ("tin tức", lambda: app.extensions["news"].latest()),
        # Phần Vĩ mô của trang Lãi suất: 24 chỉ tiêu TradingView, lần đầu ~6–7 giây (đo 01/01/2027).
        ("vĩ mô", lambda: app.extensions["tradingview"].economics_histories(rates.MACRO_TICKERS)),
        # Trang Hàng hóa: giá trong nước (Simplize) và nến ngày đồ thị nhỏ của ~40 mã TradingView.
        ("hàng hóa", lambda: app.extensions["commodities"].warm()),
    )
    with app.app_context():
        for name, step in steps:
            started = time.monotonic()
            try:
                step()
                print(f" * Nạp trước {name}: {time.monotonic() - started:.1f} giây", flush=True)
            except Exception as exc:  # noqa: BLE001  nguồn lỗi lúc khởi động: khi mở trang sẽ nạp lại
                print(f" * Chưa nạp trước được {name}: {exc}", flush=True)
            finally:
                db.session.remove()  # mỗi bước một giao dịch, không giữ kết nối DB mở suốt luồng


def start_background(page_url=None):
    """Bật mọi việc chạy nền: tự cập nhật hằng ngày, quét tín hiệu, nạp trước. run.py và wsgi.py (máy chủ) đều gọi hàm này: thêm
    việc nền thì thêm ở đây. Mỗi máy chỉ gọi một lần, trong đúng tiến trình phục vụ web (các việc này dùng chung bộ nhớ với trang)."""
    autoupdate.start(app)
    signals.start(app, page_url=page_url)
    threading.Thread(target=warm_up, name="warm-up", daemon=True).start()


if __name__ == "__main__":
    check_database()
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    host, port = os.getenv("HOST", "127.0.0.1"), int(os.getenv("PORT", "5000"))
    # Chế độ debug có tiến trình theo dõi file và tiến trình chạy app: chỉ tiến trình chạy app tự cập nhật.
    if not debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        local = "127.0.0.1" if host in ("", "0.0.0.0") else host  # bấm thông báo Windows mở trang Tín hiệu trên chính máy này
        start_background(page_url=f"http://{local}:{port}/tin-hieu")
    app.run(host=host, port=port, debug=debug)
