# Backend: route, CLI, database, cấu hình

## Thêm một endpoint

1. Đặt logic trong `app/services/`, hàm nhận tham số thường, không đọc `request`.
2. Trong `routes/api.py`: đọc tham số, kiểm tra, gọi service, `jsonify`.
3. Dùng lại các hàm có sẵn: `_int_arg` (số nguyên, tự kẹp trong khoảng), `_bool_arg`, `_optional_int_arg`, `_valid_ticker` (kiểm tra và viết hoa mã), `_attach_groups` (gắn nhóm ngành), `_sse`.
4. Docstring mở đầu bằng một ví dụ gọi thật: `GET /api/filter?type=price_cross_sma&period=5&direction=up`, rồi nêu đơn vị và ý nghĩa các trường.
5. Danh sách mã phải có giới hạn số lượng (`MAX_QUOTES`, `MAX_LIMIT`).

Import service hoặc model nặng có thể đặt trong thân hàm như code hiện tại.

### Exception thành mã HTTP

Xử lý tập trung ở `create_app()`:

| Ném | HTTP |
|---|---|
| `ValueError` | 400 |
| `TradingViewError`, `HistoryError` | 502 |
| `RrgError` | 503 |
| Đường dẫn `/api/...` không tồn tại | 404 dạng JSON |

`DnseError` và `VpsError` **không** có handler chung: route gọi DNSE phải tự bắt và trả 502, như `_second_history`. Chưa có khóa DNSE thì `extensions["dnse"]` là `None`, trả 503.

Vì mọi `ValueError` đều thành 400, đừng để lỗi nội bộ (ví dụ `int("")` khi phân tích phản hồi của nguồn) lọt ra dưới dạng `ValueError`: người dùng sẽ bị báo là gửi tham số sai.

### Luồng SSE

Xem `/api/stream` và `/api/rrg/stream` làm mẫu:

- Kiểm tra tham số **trước** khi mở luồng, để còn trả được 400/503.
- Gửi dữ liệu đang có ngay khi mở, rồi gửi `: keep-alive` mỗi 15 giây khi im lặng.
- Đặt `Cache-Control: no-cache` và `X-Accel-Buffering: no`.
- Hủy đăng ký trong `finally` **và** trong `resp.call_on_close`. Trình duyệt đóng sớm thì `finally` không chạy.
- Gọi `db.session.remove()` sau mỗi lần tính, để luồng dài không giữ giao dịch database mở.

Mỗi người xem SSE giữ một luồng của server. Khi triển khai, WSGI server cần đủ luồng và chỉ **một tiến trình**: mỗi tiến trình mở riêng một kết nối VPS và DNSE.

## Database

`DB_BACKEND` trong `.env` chọn database:

| Giá trị | Dùng |
|---|---|
| `mysql` | `DATABASE_URL`, bắt buộc. Thiếu hoặc sai thì báo lỗi, không lùi về SQLite |
| `sqlite` | `SQLITE_PATH`, mặc định `instance/stockboard.db` |
| trống | có `DATABASE_URL` thì dùng, không thì SQLite |

Đừng đoán, chạy `db-info`. Hai database không tự đồng bộ. Code phải chạy được trên cả MySQL và SQLite.

### Bảng

- `symbols`: khóa `ticker`. `group_name` là nhóm ngành kiểu công ty chứng khoán.
- `candles`: khóa `(symbol, time)`, `symbol` **không** có tiền tố sàn. Bảng hơn 4 triệu dòng.
- `fundamentals`: khóa `ticker`, mỗi mã một dòng mới nhất. `sector` là ngành của TradingView (tiếng Anh).
- Ngành hiển thị: ưu tiên `symbols.group_name`, thiếu thì mới dùng `fundamentals.sector`.

### Quy tắc

- Chỉ báo **không** lưu thành cột. Lưu nến thô, tính lúc lọc, vì người dùng đổi được tham số.
- Ghi nhiều dòng thì qua `store._bulk_upsert` (tự chọn cú pháp MySQL hoặc SQLite), không `session.add` từng dòng.
- Đọc `candles` phải có điều kiện `time >= ...` và chỉ chọn cột cần. Không nạp cả bảng qua ORM.
- `upsert_fundamentals` ghi đè **mọi** cột, trường thiếu thành NULL. Vì vậy `refresh_fundamentals_vnd` chỉ được nhận mã chưa có dòng nào.
- Hàm trong `store.py` không commit, nơi gọi (`collector.py`) commit.
- Vòng lặp nhiều mã: một mã lỗi thì `rollback`, đếm `fail`, chạy tiếp; có nghỉ giữa các lần gọi và báo tiến độ.

### Migration

Sửa `app/models.py` rồi:

```powershell
.venv\Scripts\python.exe -m flask --app run.py db migrate -m "mô tả"
```

Đọc lại file vừa sinh, kiểm tra có `downgrade()`, và dùng `op.batch_alter_table` (SQLite cần). Không sửa migration đã đẩy lên. Migration chỉ dựng bảng, dữ liệu nạp bằng lệnh `refresh-*`. `db upgrade` đổi database thật: hỏi trước khi chạy.

## Lệnh nạp dữ liệu

Thứ tự lần đầu: `db upgrade`, `refresh-universe`, `refresh-candles`, `refresh-fundamentals`, `refresh-groups`.

| Lệnh | Ghi chú |
|---|---|
| `refresh-universe` | Danh sách mã 3 sàn từ VNDirect, tự gán nhóm ngành sau khi xong |
| `refresh-candles` | Mặc định chỉ nạp lại khoảng 15 ngày gần nhất; `--full` nạp toàn bộ; `--limit N` để thử |
| `refresh-fundamentals` | TradingView trước, VNDirect lấp mã còn thiếu |
| `refresh-groups` | Gán lại nhóm. Chạy lại sau `refresh-fundamentals` lần đầu, vì ngành TradingView là nguồn dự phòng |
| `dnse-watch FPT HPG --seconds 20` | Xem giá realtime trên terminal |

**Giá điều chỉnh và nạp tăng dần:** khi một mã chia tách hoặc trả cổ tức bằng cổ phiếu, nguồn tính lại toàn bộ giá quá khứ, còn `refresh-candles` chỉ ghi đè 15 ngày cuối. Nến cũ hơn giữ hệ số cũ, tạo một bước nhảy giá giả trong kho. Nếu SMA, bộ lọc hay RRG của một mã bất thường, so nến trong kho với `/api/history` trước khi nghi công thức; cách sửa là nạp lại với `--full`.

Thêm lệnh mới: viết trong `app/cli.py`, gắn `@with_appcontext`, đăng ký ở `register_cli`, thêm vào docstring đầu file.

## Cấu hình

- Biến mới khai báo trong `Config` (`app/config.py`) với giá trị mặc định chạy được, ép kiểu tại chỗ, thêm vào `.env.example` kèm giải thích tiếng Việt.
- Danh sách sàn dùng `_csv_set`.
- Code khác đọc `current_app.config[...]`, không gọi `os.getenv`. `run.py` là ngoại lệ, cho `HOST`, `PORT`, `FLASK_DEBUG`.

## Thêm một bộ lọc

1. Công thức cần dùng: thêm vào `services/indicators.py`, kết quả phải trùng bản JavaScript, kể cả cách khởi tạo. EMA và RMA lấy SMA của n phiên đầu làm giá trị đầu tiên.
2. Hàm lọc trong `services/filters.py`: dùng `_load_tails` và `_meta`, bỏ mã chưa đủ nến, sắp theo khối lượng giảm dần. `_load_tails` chỉ nạp vừa đủ cho SMA; EMA, RMA và RSI cần đuôi dài hơn nhiều để hội tụ về giá trị trên biểu đồ.
3. Cắt lên là `a[-2] <= b[-2]` và `a[-1] > b[-1]`: dùng `crossed_up`, `crossed_down`.
4. Nhận `type` mới trong route `/api/filter`, thêm điều khiển trong `filter.html` và `filter.js`.
5. Test so với giá trị mốc trong `tests/js/indicators.test.js`.

Mỗi mã hiện được xét ở nến cuối của riêng nó, nên mã ngừng giao dịch vài ngày vẫn có thể lọt vào kết quả "phiên mới nhất".
