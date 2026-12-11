# StockBoard — bảng giá cổ phiếu từ TradingView (Flask)

Ứng dụng Flask lấy dữ liệu cổ phiếu từ TradingView và hiển thị ngay trong giao diện Flask (Jinja + JS thuần, không cần build).

- **Bảng giá**: chọn thị trường, lọc theo mã, sắp xếp, phân trang, tự làm mới.
- **Chi tiết mã**: giá, OHLC, vốn hóa, P/E, EPS, SMA, RSI, tín hiệu kỹ thuật.
- **Biểu đồ lịch sử** (HOSE, HNX, UPCOM): nến + khối lượng + chỉ báo (MA, RSI, Ichimoku Trịnh Phát) chỉnh được tham số, khung 1p/5p/15p/30p/1g/Ngày. Dữ liệu được **lấy theo yêu cầu** khi mở trang chi tiết (không lưu trữ sẵn).
- **Biểu đồ TradingView nhúng** cho các sàn còn lại (Mỹ, v.v.).
- **Tìm kiếm mã** toàn cục trên thanh trên cùng.

## Chạy dự án

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

copy .env.example .env      # tùy chọn
python run.py               # http://127.0.0.1:5000
```

Chạy test: `pip install -r requirements-dev.txt` rồi `pytest`. Test phần tính chỉ báo (cần Node 18+, không cài thêm gói): `node --test "tests/js/*.test.js"`.

## Cấu trúc

```
app/
  __init__.py              create_app(): đăng ký client, blueprint, xử lý lỗi
  config.py                cấu hình (đọc từ biến môi trường / .env)
  services/tradingview.py  TOÀN BỘ phần gọi TradingView (giá hiện tại, tìm kiếm)
  services/history.py      lịch sử giá OHLCV lấy theo yêu cầu (nguồn VNDirect)
  services/cache.py        cache TTL trong bộ nhớ
  routes/api.py            JSON API  (/api/...)
  routes/pages.py          trang HTML (/, /symbol/<ticker>)
  templates/               base.html, index.html, symbol.html
  static/css/style.css
  static/js/               common, screener, symbol, history-chart, chart-indicators
  static/js/indicators/    core.js (hàm tính dùng chung + sổ đăng ký) và mỗi chỉ báo một file
  static/vendor/           lightweight-charts (TradingView, Apache-2.0)
tests/                     test API + lịch sử (không gọi mạng); tests/js: test chỉ báo
docs/                      công thức chỉ báo kỹ thuật
run.py                     entrypoint
```

## Chỉ báo kỹ thuật

Công thức: [docs/cong-thuc-chi-bao-ky-thuat.md](docs/cong-thuc-chi-bao-ky-thuat.md). Hiện có MA (SMA/EMA/WMA/RMA), RSI và Ichimoku Trịnh Phát.

- **Hộp chọn "Chỉ báo ▾"** gom các đường theo nhóm chỉ báo (Moving Average: SMA 20, SMA 50; RSI; Ichimoku: Tenkan, Kijun, Chikou, Senkou A/B, mây Kumo, DG65, DG129). Tích vào đường nào thì vẽ đường đó; tích tên nhóm để bật/tắt cả nhóm.
- **Thanh tham số** (dưới thanh công cụ) hiện ô nhập cho mỗi chỉ báo đang vẽ. Sửa xong bấm **Áp dụng** (hoặc Enter) mới tính và vẽ lại; ô đã sửa viền vàng, ô sai viền đỏ (khi đó không áp dụng được). **Hủy** bỏ các thay đổi chưa áp dụng, **↺** điền lại tham số mặc định (vẫn cần bấm Áp dụng).
- Tham số mặc định của Ichimoku Trịnh Phát: 9 – 17 – 26 – 26 – 26; 65 – 129.
- Đường đã chọn và tham số đã áp dụng được nhớ trong trình duyệt (localStorage, khóa `stockboard.indicators.v2`), dùng chung cho mọi mã.
- Chỉ báo tự tính lại khi đổi khung thời gian hoặc loại giá.
- Đường vẽ tới trước (Senkou A/B, mây Kumo) cần thêm phiên tương lai: khung Ngày bỏ thứ Bảy, Chủ nhật nhưng **không biết ngày lễ**; khung phút/giờ lặp lại các mốc giờ giao dịch của 5 ngày gần nhất.
- Ichimoku dịch Senkou tới trước và Chikou lùi lại đúng 26 phiên như tài liệu. Ichimoku mặc định của TradingView dịch cả hai 25 phiên (26 − 1); muốn khớp thì đặt hai tham số dịch = 25.

Thêm một chỉ báo mới:

1. Tạo `app/static/js/indicators/<ten>.js`, gọi `Indicators.register({...})` với `params` (tham số, mặc định, min/max, `short` = nhãn trên thanh tham số), `plots` (các đường; `offset` để dịch tới trước/lùi lại; `type: "cloud"` để tô vùng giữa hai đường), `pane` (`"price"` hoặc `"own"` cho pane riêng) và `compute(candles, params)` trả về mảng giá trị cho từng đường. Các trường được mô tả ở đầu `indicators/core.js`, xem `ichimoku.js` làm mẫu.
2. Thêm thẻ `<script>` vào `templates/symbol.html` (sau `core.js`, trước `chart-indicators.js`).
3. Thêm một dòng vào `presets` trong `history-chart.js` để nó hiện trong hộp chọn chỉ báo.
4. Viết test cho `compute` trong `tests/js/`.

## API nội bộ

| Endpoint | Ví dụ |
|---|---|
| `GET /api/markets` | danh sách thị trường |
| `GET /api/screener` | `?market=vietnam&sort=market_cap&order=desc&page=1&limit=50&q=VN` |
| `GET /api/quotes` | `?symbols=HOSE:VNM,NASDAQ:AAPL` (tối đa 50 mã) |
| `GET /api/symbol/<ticker>` | `/api/symbol/HOSE:FPT` |
| `GET /api/history/<ticker>` | `/api/history/HOSE:VIC?resolution=D` (xem bên dưới) |
| `GET /api/search` | `?q=vnm` |

`sort` nhận: `symbol`, `price`, `change_pct`, `volume`, `market_cap`.
Lỗi trả về JSON `{"error": "..."}` — 400 (tham số sai), 404 (không có mã), 502 (nguồn dữ liệu lỗi/timeout).

### `/api/history/<ticker>`
- `resolution`: `1`, `5`, `15`, `30`, `60` (phút) hoặc `D` (ngày). Không có tuần/tháng.
- `adjust`: `1` (mặc định) = giá điều chỉnh, `0` = giá gốc. Chỉ có hiệu lực với khung `D` của cổ phiếu/ETF.
- `from`, `to` (tùy chọn): unix giây. Bỏ trống thì lấy khoảng mặc định: 1p = 5 ngày, 5p = 30 ngày, 15p = 90 ngày, 30p = 180 ngày, 1g = 2 năm, Ngày = toàn bộ (~từ 2013).
- Trả về `candles: [{time, open, high, low, close, volume}]` tăng dần theo thời gian; `time` là unix giây UTC, giá theo đơn vị đầy đủ (VIC = 237000, cùng đơn vị với TradingView).
- Kèm hai cờ cho biết loại giá **thực sự** được trả về: `adjusted` (giá đã điều chỉnh?) và `adjustable` (người dùng có chuyển đổi được không). Ví dụ yêu cầu `adjust=0` cho khung phút sẽ nhận `adjusted: true, adjustable: false`.
- Chỉ áp dụng cho sàn trong `HISTORY_EXCHANGES` (mặc định HOSE, HNX, UPCOM).

| Trường hợp | `adjusted` | `adjustable` | Nguồn |
|---|---|---|---|
| Khung Ngày, cổ phiếu/ETF | theo `adjust` | `true` | VNDirect finfo |
| Khung phút/giờ | `true` | `false` | VNDirect dchart |
| Chỉ số (VN30, VNINDEX...) | `false` | `false` | VNDirect dchart |

## Cấu hình (`.env`)

Xem [.env.example](.env.example): `DEFAULT_MARKET`, `CACHE_TTL`, `REFRESH_INTERVAL`, `REQUEST_TIMEOUT`, `HISTORY_EXCHANGES`, `HISTORY_CACHE_TTL`, `WIDGET_UNSUPPORTED_EXCHANGES`, `SECRET_KEY`, `PORT`...

## Lưu ý quan trọng

- Giá hiện tại lấy từ endpoint **không chính thức** của TradingView (`scanner.tradingview.com`, `symbol-search.tradingview.com`). TradingView có thể đổi hoặc chặn bất kỳ lúc nào; mọi chỗ gọi nằm trong một file nên dễ sửa. Dữ liệu **chậm khoảng 15 phút** với hầu hết các sàn (HOSE/HNX/UPCOM, NASDAQ, NYSE...). Việc dùng cho mục đích thương mại cần xem điều khoản của TradingView.
- **Lịch sử giá** lấy từ hai API công khai của VNDirect (`api-finfo.vndirect.com.vn` cho khung Ngày, `dchart-api.vndirect.com.vn` cho khung phút/giờ và chỉ số), đều **không chính thức** và chưa kiểm tra điều khoản sử dụng — cân nhắc trước khi dùng thương mại. Điểm cần biết:
  - **Giá điều chỉnh và giá gốc.** Khung Ngày có nút chuyển. *Điều chỉnh* (mặc định) đã trừ các đợt thưởng/chia tách/cổ tức bằng cổ phiếu nên liền mạch qua các đợt đó, nhưng giá quá khứ thấp hơn giá giao dịch thực tế (SAM 02/01/2013: gốc 7.600, điều chỉnh 2.959). *Gốc* khớp bảng giá/sao kê nhưng có khoảng nhảy giá vào ngày không hưởng quyền, làm SMA/RSI méo. Khung phút/giờ chỉ có giá điều chỉnh.
  - **Không khớp TradingView.** TradingView dùng hệ số điều chỉnh riêng (không công bố), nên giá quá khứ của cùng một mã có thể lệch ~vài–chục % so với biểu đồ trên TradingView, và hiện tại vẫn khớp. Đây là khác biệt về phương pháp, không phải lỗi dữ liệu.
  - **Khối lượng khung Ngày** = khớp lệnh + thỏa thuận (cùng cách tính với ô "Khối lượng" ở đầu trang). Ở chế độ giá điều chỉnh, khối lượng được nhân theo hệ số `close/adClose` của ngày đó; khung phút/giờ chỉ gồm khớp lệnh và không điều chỉnh.
  - Nguồn trả giá cổ phiếu/ETF theo nghìn đồng, chỉ số giữ nguyên; server tự quy đổi dựa trên loại mã (`type` từ TradingView).
  - Nến phút/giờ là UTC; giao diện cộng 7 giờ để hiển thị giờ Việt Nam.
  - Mỗi lần mở trang/đổi khung/đổi loại giá là một lần gọi nguồn ngoài (có cache `HISTORY_CACHE_TTL`, mặc định 60 giây). finfo (khung Ngày) ổn định, thường dưới 2 giây. **dchart đôi lúc chậm 10–25 giây hoặc timeout** (đã gặp khi kiểm thử); khi đó giao diện hiện thông báo lỗi và bạn bấm lại khung để thử lại.
  - Nếu finfo lỗi, giá điều chỉnh khung Ngày tự lùi về dchart (khi đó khối lượng không nhân hệ số và không chuyển sang giá gốc được).
- Biểu đồ nhúng của TradingView không hiển thị được sàn **HOSE** ("Mã giao dịch này chỉ có trên TradingView", rồi tự đổi sang Apple) — vì vậy mã Việt Nam dùng biểu đồ lịch sử ở trên. Nếu bạn tắt `HISTORY_EXCHANGES`, HOSE sẽ hiện nút mở biểu đồ trên TradingView. Các sàn ngoài Việt Nam chưa kiểm tra; nếu gặp lỗi tương tự, thêm sàn đó vào `WIDGET_UNSUPPORTED_EXCHANGES`.
- `python run.py` dùng server phát triển của Flask. Khi triển khai thật, dùng WSGI server (ví dụ `waitress-serve --call app:create_app` trên Windows, `gunicorn "app:create_app()"` trên Linux).

## Ghi nhận

Biểu đồ lịch sử dùng [TradingView Lightweight Charts™](https://www.tradingview.com/lightweight-charts/) (Apache-2.0, bản 5.3.0 đặt trong `app/static/vendor/`); logo TradingView hiển thị trên biểu đồ là yêu cầu ghi nguồn của giấy phép, đừng tắt.
