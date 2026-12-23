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
- `sectors`, `sector_candles`: chỉ số nhóm ngành tính sẵn (khóa `code` và `(code, time)`, `code` như `BDS_TM`), ghi bằng `refresh-sectors`.

### Quy tắc

- Chỉ báo **không** lưu thành cột. Lưu nến thô, tính lúc lọc, vì người dùng đổi được tham số.
- Ghi nhiều dòng thì qua `store._bulk_upsert` (tự chọn cú pháp MySQL hoặc SQLite), không `session.add` từng dòng.
- Đọc `candles` phải có điều kiện `time >= ...` và chỉ chọn cột cần. Không nạp cả bảng qua ORM.
- Bảng chỉ có khóa chính `(symbol, time)`, nên điều kiện chỉ theo `time` (kể cả `MAX(time)` của cả bảng) làm MySQL quét hết 4 triệu dòng, mất 4 đến 9 giây. Luôn lọc kèm `symbol IN (...)` hoặc `symbol = ?`. `MAX(time) WHERE symbol IN (...)` gộp một lần cũng chậm (184 mã: 430–930 ms), viết `GROUP BY symbol` rồi lấy max (11 ms). Phiên mới nhất lấy qua `store.latest_times()` (gom theo mã, 17 ms); đuôi nến của mọi mã lấy qua `store.candle_tails(days, *cột)`.
- `/api/groups` (trang Nhóm ngành) được giữ 10 phút trong `GroupBoard` (`services/groups.py`). Nạp kho hoặc `refresh-groups` xong thì phải chờ hết hạn, hoặc khởi động lại app. Chỉ số ngành đọc từ bảng `sectors`/`sector_candles` đã tính sẵn (xem `rrg.md`).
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

Thứ tự lần đầu: `db upgrade`, `refresh-universe`, `refresh-candles`, `refresh-fundamentals`, `refresh-groups`, `refresh-sectors`.

| Lệnh | Ghi chú |
|---|---|
| `refresh-universe` | Danh sách mã 3 sàn từ VNDirect, tự gán nhóm ngành sau khi xong |
| `refresh-candles` | Mặc định chỉ nạp lại khoảng 15 ngày gần nhất, tự nạp lại toàn bộ mã nào có giá điều chỉnh đổi; `--full` nạp toàn bộ; `--symbols A,B` chỉ các mã đó; `--limit N` để thử |
| `refresh-fundamentals` | TradingView trước, VNDirect lấp mã còn thiếu và vốn hóa còn trống; `--caps-only` chỉ lấp vốn hóa (RRG chọn mã theo vốn hóa) |
| `refresh-groups` | Gán lại nhóm. Chạy lại sau `refresh-fundamentals` lần đầu, vì ngành TradingView là nguồn dự phòng |
| `refresh-sectors` | Tính lại và lưu chỉ số nhóm ngành (39 nhóm, ~30 giây); `--codes BDS_TM,NGAN_HANG` chỉ các nhóm đó. Chạy sau `refresh-candles` hoặc `refresh-groups` chạy tay |
| `dnse-watch FPT HPG --seconds 20` | Xem giá realtime trên terminal |

**Giá điều chỉnh và nạp tăng dần:** khi một mã chia tách hoặc trả cổ tức, nguồn tính lại toàn bộ giá quá khứ. Từ 23/12/2026 `refresh-candles` so các nến cũ trong cửa sổ 15 ngày với kho: lệch quá `ADJUST_TOLERANCE` (0,1%) thì xóa và nạp lại toàn bộ lịch sử của mã đó (`collector.adjustment_changed`). Chỉ bắt được khi chạy lại trong vòng 15 ngày sau ngày giao dịch không hưởng quyền; kho đã lệch từ trước (kiểm 23/12/2026: TMB, CLM, VNM...) phải nạp `--full` một lần. Nếu SMA, bộ lọc hay RRG của một mã bất thường, so nến trong kho với `/api/history` trước khi nghi công thức.

**Tự cập nhật hằng ngày** (`services/autoupdate.py`, từ 23/12/2026): `run.py` bật một luồng chạy lần lượt `refresh-universe`, `refresh-fundamentals` (gồm lấp vốn hóa), `refresh-groups`, `refresh-candles`, `refresh-sectors` lúc `AUTO_UPDATE_AT` giờ VN (mặc định 15:30), lỡ giờ thì chạy bù một lần khi mở server. Mốc đã chạy và bước còn lỗi nằm ở `instance/auto_update.json`, file khóa `instance/auto_update.lock` chặn hai server chạy chồng. `create_app` không bật luồng này nên CLI và test không gọi mạng. Mở server thử nghiệm bằng `run.py` thì đặt `AUTO_UPDATE_AT=off` (cùng `VPS_ENABLED=0`), nếu không server đó có thể tự ghi vào database thật. `backfill_candles` bỏ nến của hôm nay khi phiên chưa đóng cửa (`SESSION_CLOSE` 15:00), vì nến dở trong kho làm lần nạp sau tưởng giá điều chỉnh đã đổi.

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
