# Kiểm thử

```powershell
.venv\Scripts\python.exe -m pytest -q                    # khoảng 10 giây
.venv\Scripts\python.exe -m pytest tests/test_rrg.py -q  # một file
node --test "tests/js/*.test.js"                         # dưới 1 giây
.venv\Scripts\python.exe -m pytest tests_ui -q           # giao diện, khoảng 1 phút, cần Chrome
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

Code đụng DOM (`rrg.js`, `screener.js`, `history-chart.js`) test ở `tests_ui/` (mục dưới). Bộ đó chỉ phủ các thao tác chính: sửa giao diện xong vẫn phải mở trang xem.

## Test giao diện (`tests_ui/`)

Playwright (người dùng duyệt 28/12/2026, chỉ nằm trong `requirements-dev.txt`) mở Chrome có sẵn trên máy, chạy app thật với SQLite tạm và nguồn giả (`tests_ui/conftest.py`, dùng lại bản giả của `test_home.py`, `test_news.py`). Server và trình duyệt đều bị chặn mạng ngoài: nguồn không có bản giả coi như đang sập.

- Mọi test tự hỏng nếu trang có lỗi JavaScript hoặc server trả 500 (502, 503 là nguồn lỗi, được phép). Thêm trang mới thì thêm vào `PAGES` trong `test_ui.py` là có ngay test mở trang và test tràn ngang trên điện thoại.
- Chờ bằng `expect(...)`, không `sleep`. Server dùng chung cho cả bộ: test nào ghi dữ liệu thì đừng để test khác phụ thuộc vào nó.
- Để ngoài `tests/` vì Playwright giữ vòng lặp asyncio, chạy chung thì các test dùng `asyncio.run` lỗi; `pytest.ini` cho `pytest` không tham số chỉ chạy `tests/`.
- `WIDE_ON_PHONE`: các trang còn tràn ngang trên điện thoại (`xfail`). Sửa CSS xong thì xóa khỏi đó. Test này đo bằng phông cố định (Inter) vì chữ trên Linux rộng hơn Windows.

## GitHub Actions

`.github/workflows/ci.yml` chạy ba bộ test ở mỗi lần đẩy code và mỗi PR vào `main`, trên Linux, giờ UTC, không có `.env`. Máy ảo vừa bật nên `time.monotonic()` chỉ vài phút: trong test, muốn giả "đã hết hạn" thì lấy `time.monotonic()` trừ đi, không đặt `0`.
