---
paths:
  - "app/**/*.py"
  - "run.py"
---

# Backend (Flask)

## Phân lớp

- `app/routes/` chỉ đọc tham số, gọi service, trả JSON/HTML. Không gọi mạng và không chứa công thức.
- Mỗi nguồn ngoài nằm trọn trong một file ở `app/services/`: `tradingview.py`, `history.py` (VNDirect), `dnse.py`, `vps.py`. Không gọi các nguồn này từ chỗ khác. Ngoại lệ đang có: `groups.py` gọi VNDirect qua `HistoryClient._get_json`.
- Service dùng chung tạo một lần trong `create_app()` và lấy qua `current_app.extensions[...]`: `tradingview`, `history`, `dnse`, `vps`, `rrg`.
  - `dnse` là `None` khi thiếu key; `vps` là `None` khi `VPS_ENABLED=0`. Luôn xử lý trường hợp `None`.
- `create_app()` không được mở kết nối mạng: test và CLI đều gọi nó. DNSE và VPS chỉ kết nối khi có người xem đầu tiên.
- Cấu hình mới: thêm vào `Config` trong `app/config.py` (đọc biến môi trường, có mặc định), rồi ghi vào `.env.example`.

## Lỗi → mã HTTP

| Ném ra | Trả về |
|---|---|
| `ValueError` | 400 (tham số sai) |
| `TradingViewError`, `HistoryError`, `NewsError` | 502 (nguồn ngoài lỗi) |
| `RrgError` | 503 (chưa đủ dữ liệu) |
| `DnseError` | route tự bắt, trả 502; chưa có key thì 503 |

Error handler nằm cuối `create_app()`. Mọi lỗi API có dạng `{"error": "..."}`, câu tiếng Việt người dùng hiểu được.

## Endpoint mới

- Kiểm tra tham số bằng hàm có sẵn trong `app/routes/api.py`: `_int_arg` (tự kẹp min/max), `_bool_arg`, `_optional_int_arg`, `_valid_ticker`.
- Ticker từ frontend luôn có dạng `SÀN:MÃ` (`HOSE:FPT`). Bảng `candles`, VNDirect, DNSE và VPS dùng mã trần (`FPT`).
- Docstring mở đầu bằng ví dụ URL, như các endpoint hiện có.

## Server-Sent Events (`/api/stream`, `/api/rrg/stream`)

- Kiểm tra tham số và dữ liệu **trước** khi mở luồng, để lỗi trả đúng mã HTTP.
- `/api/stream`: hủy theo dõi ở cả `finally` của generator lẫn `resp.call_on_close`. Trình duyệt đóng sớm thì `finally` không chạy.
- Luồng dài có dùng DB phải gọi `db.session.remove()` sau mỗi lần tính, không giữ giao dịch mở.
- Im lặng quá `SSE_KEEPALIVE` giây thì gửi dòng `: keep-alive`.

## Đa luồng

- `DnseStream`, `VpsFeed`, `RrgService`, `TTLCache` được gọi từ nhiều request cùng lúc: trạng thái chung chỉ đọc/ghi khi giữ `self._lock`.
- Số liệu nặng không realtime (đọc kho cả sàn, gọi nguồn hàng trăm mã): hết hạn thì trả bản cũ và nạp lại ngầm bằng `cache.Refresher`, không bắt người xem chờ. Việc nạp lại ngầm gọi mạng, đọc kho ngoài khóa, chỉ giữ khóa khi ghi kết quả. Giá realtime (DNSE, VPS, SSE) không dùng cách này. Phần cần nạp sẵn lúc khởi động thêm vào `warm_up` của `run.py` (không mở DNSE, VPS).
- Trong `dnse.py`, `_tape_tick` và `_claim_snapshot` yêu cầu người gọi **đang giữ** khóa; không khóa lại bên trong (Lock thường, sẽ treo).
- Không gọi mạng và không `notify` người theo dõi trong lúc giữ `self._lock` của `DnseStream`/`VpsFeed`.
