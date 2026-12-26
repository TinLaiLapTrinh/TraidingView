---
paths:
  - "app/models.py"
  - "app/services/store.py"
  - "app/services/filters.py"
  - "migrations/**"
---

# Cơ sở dữ liệu

- Phải chạy được trên **cả MySQL lẫn SQLite**. `DB_BACKEND` trong `.env` quyết định; logic ở `resolve_database_uri` (`app/__init__.py`). Cấu hình MySQL sai thì báo lỗi, không tự lùi về SQLite.
- Hai DB không tự đồng bộ dữ liệu.

## Đổi schema

1. Sửa `app/models.py`.
2. Thêm migration trong `migrations/versions/`, nối `down_revision` vào bản mới nhất. Sửa bảng có sẵn thì dùng `op.batch_alter_table` (SQLite hạn chế ALTER); mẫu: `a1c3e5f7b902_add_symbol_group_name.py`.
3. Thử trên SQLite tạm, không đụng DB thật:

```powershell
$env:DB_BACKEND='sqlite'; $env:SQLITE_PATH="$env:TEMP\stockboard-thu.db"
.venv\Scripts\flask.exe --app run.py db upgrade
Remove-Item Env:DB_BACKEND, Env:SQLITE_PATH
```

4. Hỏi người dùng rồi mới `db upgrade` trên DB trong `.env`.

Không sửa migration đã commit. Migration chỉ dựng/sửa bảng, không nạp dữ liệu.

## Ghi và đọc

- Ghi hàng loạt qua `_bulk_upsert` trong `store.py` (xử lý riêng từng dialect), không ghi ORM từng dòng.
- `store.py` không tự commit; người gọi (`collector.py`) commit.
- `candles` chỉ chứa nến **ngày**, giá điều chỉnh, đơn vị đồng, `time` = unix giây UTC, khóa `(symbol, time)` với mã trần.
- `symbols` và `fundamentals` khóa bằng `ticker` dạng `SÀN:MÃ`. Nối với `candles` qua `symbols.symbol`.
- Không lưu SMA/RSI... thành cột: tính từ `candles` lúc lọc.
- Bảng `candles` rất nhiều dòng: luôn lọc theo `symbol` hoặc khoảng `time`, không quét cả bảng.
