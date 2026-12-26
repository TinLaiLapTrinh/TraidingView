---
paths:
  - "tests/**"
---

# Kiểm thử

- Test không gọi mạng và không ghi vào DB thật.
- `create_app()` không tham số sẽ dùng DB trong `.env` (có thể là MySQL). Test nào đọc/ghi bảng phải tạo app với SQLite tạm, như fixture `store` trong `tests/test_rrg.py`: lớp con của `Config` với `DB_BACKEND="sqlite"`, `SQLITE_PATH` trong `tmp_path`, rồi `db.create_all()`.
- Thay nguồn ngoài bằng bản giả, có sẵn:
  - `FakeTV` và fixture `client` (`test_api.py`): thay `app.extensions["tradingview"]`, và `_fetch`, `_fetch_finfo` của `HistoryClient`.
  - `FakeRest`, `FakeWs`, `FakeDnseServer`, `FakeStream` (`test_dnse.py`).
  - `FakeVpsServer` (`test_vps.py`); `FakeHistory`, `FakeFeed`, `FakeRrg` (`test_rrg.py`).
- Chờ luồng nền bằng hàm chờ điều kiện (`wait_for` trong `test_dnse.py`, `_wait` trong `test_vps.py`), không `sleep` cố định.
- Test luồng SSE: dùng `monkeypatch` giảm `RRG_PUSH_INTERVAL`, `SSE_KEEPALIVE`.
- Tên test và chú thích mô tả hành vi. Đổi quy đổi đơn vị phải có test với số cụ thể.
- JS: test hàm `compute` và các hàm `place*` bằng `node:test`, kỳ vọng tính tay theo `docs/cong-thuc-chi-bao-ky-thuat.md`.
