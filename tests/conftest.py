"""Cấu hình chung của test trong tests/.

Đăng nhập (AUTH_ENABLED) mặc định bật ở app thật; các test cũ viết cho app một người dùng nên tắt ở đây, trước khi app.config
được nạp (Config đọc biến môi trường lúc import, load_dotenv không ghi đè biến đã có). Test đăng nhập (test_auth.py) bật lại
bằng lớp con của Config.
"""

import os

os.environ["AUTH_ENABLED"] = "0"
