# Kiểm thử

```powershell
.venv\Scripts\python.exe -m pytest -q                    # khoảng 10 giây
.venv\Scripts\python.exe -m pytest tests/test_rrg.py -q  # một file
node --test "tests/js/*.test.js"                         # dưới 1 giây
```

## Ba điều không được vi phạm

1. **Không gọi mạng.** Thay lớp gọi nguồn bằng bản giả.
2. **Không đụng database thật.** `create_app()` mặc định đọc `.env`, tức có thể trỏ vào MySQL đang dùng. Test nào đọc hoặc ghi database phải tạo app với cấu hình SQLite tạm:

```python
cfg = type("TestConfig", (Config,), {
    "DB_BACKEND": "sqlite",
    "SQLITE_PATH": str(tmp_path / "t.db"),
    "VPS_ENABLED": False,
    "DNSE_API_KEY": "",
})
app = create_app(cfg)
with app.app_context():
    db.create_all()
```

3. **Không cần khóa DNSE.** Test phải chạy được trên máy không có `.env`.

Fixture `client` trong `test_api.py` dùng `create_app()` trần. Các test ở đó hiện không chạm database, nhưng `/api/symbol` với mã tìm thấy hoặc mã sàn VN TradingView tra không ra (đọc kho qua `store.listing`), `/api/history` của mã sàn VN TradingView tra không ra, `/api/screener` có dòng kết quả hoặc `market=vietnam` (giá VNDirect, tên và vốn hóa từ kho), `/api/groups` và `/api/filter` đều truy vấn. Test các route này thì phải dùng cấu hình SQLite tạm ở trên.

Muốn chắc không test nào chạm database thật, trỏ vào một địa chỉ không tồn tại rồi chạy lại, mọi test vẫn phải đạt:

```powershell
$env:DB_BACKEND='mysql'; $env:DATABASE_URL='mysql+pymysql://x:x@127.0.0.1:1/none'
.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:DB_BACKEND, Env:DATABASE_URL
```

## Cách làm giả từng nguồn

| Nguồn | Cách làm | Mẫu |
|---|---|---|
| TradingView | `app.extensions["tradingview"] = FakeTV()` | `test_api.py` |
| VNDirect | giữ `HistoryClient` thật, thay `_fetch` và `_fetch_finfo`, để phần quy đổi vẫn được test | `test_history.py` |
| DNSE | `FakeRest` và máy chủ WebSocket giả chạy cục bộ | `test_dnse.py` |
| VPS | máy chủ Socket.IO giả chạy cục bộ | `test_vps.py` |
| RRG ở route | `app.extensions["rrg"] = FakeRrg()` | `test_rrg.py` |

Dữ liệu mẫu nên chép từ phản hồi thật, ghi ngày lấy. Với thời gian, thay đồng hồ (`_clock`) hoặc truyền `now` vào hàm thay vì chờ thật.

## Nên test gì

- Quy đổi đơn vị và thời gian với con số cụ thể, ví dụ 47.8 nghìn thành 47800 đồng.
- Chỉ số không bị nhân 1000.
- Dữ liệu thiếu, đảo thứ tự, trùng, gói về muộn.
- Tham số sai trả 400, nguồn lỗi trả 502, chưa đủ dữ liệu trả 503.
- Chỉ báo: ít nhất một giá trị tính tay, độ dài mảng và các ô `null` đầu. Bản Python phải trùng bản JavaScript.
- Backtest: thêm nến tương lai không làm đổi kết quả quá khứ.

## Test JavaScript

Dùng `node:test` và `node:assert/strict`, không thư viện ngoài. Chỉ báo mới phải có tên trong mảng `ALL` ở đầu `tests/js/indicators.test.js`. Dữ liệu ngẫu nhiên dùng `fakeCandles(n, seed)` để lặp lại được. So số thực bằng hàm `close`.

Code đụng DOM (`rrg.js`, `screener.js`, `history-chart.js`) không có test tự động: sửa xong phải mở trang xem, kèm bảng lỗi (console) của trình duyệt.
