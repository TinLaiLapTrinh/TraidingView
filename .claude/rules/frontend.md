---
paths:
  - "app/static/js/**/*.js"
  - "app/static/css/**/*.css"
  - "app/templates/**/*.html"
---

# Frontend (Jinja + JS thuần)

## Nạp script

- Không có module hay bundler: mỗi file là một `<script>`, dùng biến toàn cục, **thứ tự thẻ quyết định**.
- Mọi trang: `common.js` → `realtime.js` → block `scripts` của trang.
- `symbol.html`: lightweight-charts → `indicators/core.js` → các chỉ báo → `indicators/groups.js` → `chart-tabs.js` → `chart-indicators.js` → `chart-drawings.js` → `chart-background.js` → `chart-cell.js` → `chart-layout.js` → `chart-groups.js` → `history-chart.js` → `symbol.js`.
- Server truyền cấu hình qua `window.REALTIME` (mọi trang) và `window.APP` (bảng giá, chi tiết mã).
- Code của trang nằm trong IIFE, không tạo thêm biến toàn cục.

## Dùng lại hàm có sẵn

- `common.js`: `esc`, `isNum`, `fmt`, `changeClass`, `api`, `showError`, `debounce`.
- `realtime.js`: `Realtime`, `flashCell`.
- `filter.js` tự định nghĩa `esc`/`fmt` riêng (code cũ). File mới thì dùng bản chung.

## Quy ước

- Chuỗi đưa vào `innerHTML` phải qua `esc()`. Ticker trong URL phải qua `encodeURIComponent`.
- Không đặt class, id bắt đầu bằng `ad-`, `ads-`, `banner-`, `sponsor-`: tiện ích chặn quảng cáo ẩn mất (trang Quản trị từng trống trơn, nay dùng `qt-`).
- Gọi API bất đồng bộ: dùng biến `seq` để bỏ kết quả của yêu cầu cũ.
- Tự làm mới hoặc giữ luồng thì kiểm tra `document.hidden`. Hiệu ứng chuyển động phải tôn trọng `prefers-reduced-motion`.
- Số, ngày hiển thị kiểu `vi-VN`. Màu tăng/giảm/trần/sàn dùng class `up`, `down`, `flat`, `ceil`, `floor` và biến CSS ở `:root` trong `style.css`.
- Đổi cấu trúc dữ liệu lưu trong localStorage thì đổi khóa hoặc đọc được bản cũ. Khóa đang dùng: `stockboard.indicators.v3`, `stockboard.priceScale`, `stockboard.rrg`, `stockboard.drawTools`, `stockboard.tabs.v1` (gồm cả cách chia ô của từng tab; `stockboard.layout.v1` là bản cũ, chỉ đọc để chuyển sang), `stockboard.views` (sessionStorage), `stockboard.infoPanel`, `stockboard.chartFull`, `stockboard.newsPanel` (bộ lọc mục Tin tức), `stockboard.chartBg` (màu nền, lưới biểu đồ, riêng cho giao diện tối và sáng), `stockboard.drawings.v1.<mã>` (trang Lãi suất: `stockboard.drawings.v1@laisuat.<key>`). Chỉ báo và hình vẽ của đồ thị khác đồ thị đầu tiên có `@<id>` sau tên khóa: luôn ghép khóa bằng `ChartTabs.tabKey`.

## Biểu đồ nến

- Nến phút/giờ/giây cộng 7 giờ khi vẽ (`timeOf`), nến ngày/tuần/tháng thì không. Hỏi `isDaily(res)`, đừng so `res === "D"`. Dữ liệu trong `state.candles` vẫn là UTC.
- Không đặt `localization.priceFormatter`: nó đè định dạng riêng của mọi series.
- Mã đang xem đổi được mà không tải lại trang (tìm mã, đổi tab, bấm sang ô khác): đừng giữ `ticker` trong hằng số; cần biết lúc đổi thì nghe sự kiện `symbolchange`.
- Trang có tới 4 biểu đồ cùng lúc (ô), mỗi ô một đồ thị của tab đang mở; `cell.tab` là id đồ thị, không phải id tab. Trong `chart-cell.js`, `chart-indicators.js`, `chart-drawings.js` đừng dùng `document.getElementById` cho phần của ô: tìm bằng class trong `el` của ô. Phần của ô nằm trong `#cell-template`, dùng class, không dùng id.
- Thanh công cụ, thanh vẽ, phím tắt, đầu trang dùng chung: chỉ tác động ô đang chọn (`active`, `isActive()`).
- Đưa đồ thị vào ô chỉ qua `arrange()` của `history-chart.js`. Ô không hủy mà cất đi dùng lại: `close()` phải dọn hết những gì của tab cũ.
- Mở mã khác không được thay tab đang xem dở: đi qua `tabs.go`, đừng gọi `setSymbol` cho cả tab.
- Thêm thứ gì cần nhớ riêng từng đồ thị thì lưu theo `tabKey`, đổi trong `open` của ô, và khai báo `blank`/`copy`/`beside`/`carry`/`drop` cho `chart-tabs.js`; thiếu thì tab mới không trống, bản sao không đủ (`beside`: phần khung phụ lấy theo khung chính).
- Đăng ký nến realtime chỉ qua `syncBars` (danh sách đủ của mọi ô): gọi `Realtime.setBars` từ từng ô thì ô sau xóa đăng ký của ô trước. Server nhận tối đa `MAX_BARS` cặp (`app/routes/api.py`).
- Đổi mã, đổi tab không được làm phần trên biểu đồ co lại: biểu đồ nhảy dưới con trỏ.
- Phần nổi trên biểu đồ phải nằm trong `.hist-card`: khi toàn màn hình thẻ này che hết phần còn lại của trang (hộp thoại `showModal()` thì ở đâu cũng được).
- Toàn màn hình chỉ phủ kín phần trang web, không gọi `requestFullscreen()`: người dùng muốn vẫn thấy các tab của trình duyệt.
- Hình vẽ tay lưu theo thời điểm hiển thị (`timeOf`) và giá, không lưu số thứ tự nến.
- Không tắt logo TradingView trên biểu đồ: giấy phép yêu cầu.

## Chỉ báo

- Chỉ báo có thể nằm ở pane bất kỳ: hình vẽ bằng primitive phải lấy tọa độ giá qua `prim.series`, không dùng series nến trực tiếp.
- Đổi cấu trúc một chỉ báo trong bản lưu thì tăng `VERSION` và sửa `readList` (`chart-indicators.js`) để đọc được bản cũ.
- Mỗi chỉ báo một file trong `indicators/`, đăng ký bằng `Indicators.register`. Các trường được mô tả ở đầu `core.js`.
- `compute` là hàm thuần, không đụng DOM (Node chạy test được). Mảng trả về dài bằng số nến, ô thiếu là `null`, giá trị đặt tại phiên tính. Dịch tới/lùi khai báo bằng `offset` của plot.
- Đường mới phải có câu giải thích khi rê chuột: khai báo `note(p, ahead)` ở plot, hoặc `name` + `note` ở từng hình trong plot `draw`. Thiếu thì hiện `desc` của chỉ báo.
- Thêm chỉ báo: tạo file → thêm `<script>` vào `symbol.html` → thêm tên vào `ALL` và viết test trong `tests/js/indicators.test.js`.
- Trên web chỉ có một chỉ báo Ichimoku (31/12/2026): `ichimoku-forecast`; `ichimoku` có `mergedInto`, chỉ để tính. Phần vẽ mới thuộc dự phóng phải khai trong `forecastPlots` (tham số: `forecastParams`): chỉ vẽ khi `inst.project`, mà cờ này chỉ nút Dự phóng (`turn`) bật được.
- Chỉ báo mới phải có mục `show.<id>` trong `CATALOG` của `permissions.py` để admin tắt riêng từng tài khoản (pytest báo nếu thiếu).
- Ichimoku dự phóng có hai bản: `indicators/ichimoku-forecast.js` (web) và `ichimoku_forecast/mo_phong_backtest.py` (backtest). Sửa công thức dự phóng, mức cản của mây (`RESIST`), tầm dự báo (web: tham số `ahead`, mặc định 10; Python: `H`), khoảng cách vùng đích (web: `reachOf`; Python: `AWAY`, `FAR`), kịch bản giá (`OTHER`, `PULL`, `MOST`, `BLEND`, `ROWS`, `CROWDED`, `BAND_N`, `BAND_K`; các mốc đích), Kijun và mây mỏng đa khung, khe mây hay trendline thì sửa cả hai; bảng `TRUST` và số đo trong phụ lục của tài liệu công thức phải đo lại.
- Khối lượng và 5 nhóm chỉ báo cũng có hai bản: `indicators/groups.js` (web) và `ITEMS`, `GROUPS` trong `mo_phong_backtest.py`. Sửa thì sửa cả hai, pytest sẽ báo nếu lệch. `js/groups.js` là trang Nhóm ngành, không liên quan.
- Tắt một nhóm thì biểu đồ phải về như trước khi bật: chỉ báo người dùng tự thêm (`lent`) được trả lại, không bị gỡ.
- Chỉ báo cần nến khung khác của chính mã đang xem: khai báo `frames: true`, lấy qua `ctx.source("60")` hoặc `ctx.source("D")`. Trả `null` khi chưa tải xong, nên `compute` phải tính được cả khi thiếu; tải xong thì chỉ báo được tính lại.
- SMA có hai bản: `core.js` và `app/services/indicators.py`. Sửa cách tính thì sửa cả hai.

## Thử trên trình duyệt

Chạy bản riêng ở cổng khác, không mở VPS và DNSE (VPS chặn theo IP). Dùng Git Bash: PowerShell gán biến rỗng là xóa biến, nên key thật trong `.env` lại được đọc.

```bash
PORT=5057 VPS_ENABLED=0 DNSE_API_KEY= DNSE_API_SECRET= .venv/Scripts/python.exe run.py
```

- Xong thì tắt đúng tiến trình vừa mở; cổng 5000 thường là app của người dùng.
- Sửa `app/templates/` thì phải khởi động lại app; sửa JS, CSS thì chỉ cần Ctrl+F5.
- Đổi phần vẽ thì xem cả: trang thường, toàn màn hình, chia 4 ô, trên nến, khung riêng, khung Tuần/Tháng, màn hình hẹp 420 px.

## Trang mới

Route trong `app/routes/pages.py` → template kế thừa `base.html` → thêm mục vào `<nav class="side-nav">` của `base.html` bằng macro `nav_item(endpoint, tên, biểu tượng SVG)`, đặt trên `.side-nav-account` (ô tài khoản ở đáy thanh: mục Quản trị của admin, tên, Đăng xuất) → thêm mục `page.*` vào `CATALOG` của `app/services/permissions.py` (khi bật đăng nhập, client chỉ thấy và mở được trang đã được cấp; route không thuộc mục nào thì client bị 403) → file JS riêng. Vùng tải chậm thì đặt khung xương bằng macro trong `templates/_skeleton.html`.

## Màu nhóm ngành

Khóa của `SECTOR_COLORS` trong `rrg.js` phải trùng tên nhóm trong `GROUPS` của `app/services/groups.py`. Đổi tên nhóm thì sửa cả hai.
