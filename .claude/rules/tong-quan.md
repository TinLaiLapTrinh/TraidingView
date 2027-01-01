# StockBoard: quy tắc chung

Bảng giá cổ phiếu Việt Nam: Flask + Jinja + JS thuần (không build), SQLAlchemy (MySQL hoặc SQLite).

## Đọc mã nguồn

- Trước khi giải thích kiến trúc, hoặc sửa việc chạm từ hai module trở lên, gọi skill `doc-ma-nguon`: có bản đồ mọi file, luồng dữ liệu và danh sách file cần đọc theo từng loại việc.
- Code là chuẩn. `README.md` và `docs/ke-hoach-*.md` có chỗ cũ hơn code; lệch nhau thì tin code và báo cho người dùng.
- Riêng công thức chỉ báo: chuẩn là `docs/cong-thuc-chi-bao-ky-thuat.md`.
- Không đọc:
  - `.env`: có mật khẩu DB và key DNSE. Cần tên biến thì xem `.env.example` và `app/config.py`.
  - `app/static/vendor/`: thư viện nén gần 200 KB.
  - `.venv/`, `instance/`, `__pycache__/`.
  - `Công thức chỉ báo kỹ thuật.docx`: đã có bản `.md` trong `docs/`.
- Dự phóng Ichimoku: đọc `CONTEXT_CLAUDE_CODE.md` trước (yêu cầu, quyết định, kết quả đo, việc còn dở). Code: `app/static/js/indicators/ichimoku-forecast.js` (web) và `ichimoku_forecast/mo_phong_backtest.py` (backtest trên giá thật). Các file ở mục 4b của CONTEXT **không có trong repo này**. Không đọc `ichimoku_forecast/ket_qua/`: file sinh ra, hơn 4 MB.

## Cách làm việc

- Trả lời bằng tiếng Việt, ngắn gọn, ví dụ dễ hiểu cho người không lập trình. Nói thẳng sai số và giới hạn.
- Docstring, chú thích, thông báo lỗi và chữ trên giao diện viết tiếng Việt. Chú thích nêu *lý do*, theo giọng của code xung quanh.
- Không thêm thư viện, framework hay bước build khi chưa hỏi.
- Thêm chức năng ở một tab của thanh bên trái thì khai luôn vào `CATALOG` của `app/services/permissions.py` để admin bật, tắt được; cách làm ở `.claude/rules/quyen-admin.md`.

## Lệnh (PowerShell, từ thư mục gốc)

```powershell
.venv\Scripts\python.exe run.py                      # http://127.0.0.1:5000
.venv\Scripts\python.exe -m pytest -q                # test Python, không gọi mạng
node --test "tests/js/*.test.js"                     # test chỉ báo JS, không cần cài gói
.venv\Scripts\python.exe -m pytest tests_ui -q       # test giao diện bằng Chrome, dữ liệu giả
.venv\Scripts\flask.exe --app run.py db-info         # đang dùng DB nào, bao nhiêu dòng
```

## Phải hỏi trước khi làm

- `flask db upgrade`, `flask db downgrade`, các lệnh `flask refresh-*`: ghi vào DB đang chọn trong `.env`, có thể là MySQL thật. Lệnh `refresh-*` còn gọi nguồn ngoài hàng loạt.
- Mở kết nối thật tới VPS để thử: VPS chặn theo IP.
- Không in, ghi log hay commit giá trị trong `.env`.
