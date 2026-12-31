"""Cấu hình chung của test trong tests/.

Đăng nhập (AUTH_ENABLED) mặc định bật ở app thật; các test cũ viết cho app một người dùng nên tắt ở đây, trước khi app.config
được nạp (Config đọc biến môi trường lúc import, load_dotenv không ghi đè biến đã có). Test đăng nhập (test_auth.py) bật lại
bằng lớp con của Config.

Database cũng ép sang SQLite tạm: test nào quên đặt DB_BACKEND thì không thể nối vào MySQL thật trong .env (ngày 31/12/2026 một
test mới suýt ghi mã giả vào đó).
"""

import os
import tempfile

os.environ["AUTH_ENABLED"] = "0"
os.environ["DB_BACKEND"] = "sqlite"
os.environ["SQLITE_PATH"] = os.path.join(tempfile.mkdtemp(prefix="stockboard-test-"), "test.db")
