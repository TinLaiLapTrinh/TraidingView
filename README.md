# StockBoard — bảng giá cổ phiếu từ TradingView (Flask)

Ứng dụng Flask lấy dữ liệu cổ phiếu từ TradingView và hiển thị ngay trong giao diện Flask (Jinja + JS thuần, không cần build).

- **Tổng quan** (trang chủ `/`): thế giới, đồ thị VN-Index trong ngày, bản đồ thị trường, thống kê từng sàn, mã kéo đè chỉ số, ngành, nhận định, mốc phiên tới, danh sách nhanh (xem mục "Trang chủ Tổng quan").
- **Bảng giá** (`/bang-gia`): bảng điện Việt Nam (3 bước giá, khớp lệnh, khối ngoại, room) cho VN30 và các rổ, HOSE, UPCOM, ngành, ETF, chứng quyền, phái sinh, trái phiếu, thỏa thuận, lô lẻ; nút + / − xếp theo tăng / giảm, ghim mã, chọn cột, tải Excel. Thị trường nước ngoài ở mục Quốc tế. Bấm mã để mở trang biểu đồ ở tab mới.
- **Giá realtime (DNSE)** cho mã HOSE/HNX/UPCOM: giá khớp lệnh đẩy qua WebSocket chính thức của DNSE, cập nhật ngay trên bảng giá và trang chi tiết (nháy xanh/đỏ, màu trần/sàn), kèm giá tham chiếu/trần/sàn. **Biểu đồ nến chạy theo thời gian thực**: nến cuối (mọi khung 1s…Ngày) và các chỉ báo cập nhật theo từng lệnh khớp; thêm **nến giây** 1s/5s/15s/30s gom từ từng lệnh khớp. Cần API key DNSE; không có key thì app chạy như cũ.
- **RRG ngành** (trang `/rrg`): vòng quay sức mạnh tương đối của các nhóm ngành (hoặc cổ phiếu trong một ngành) so với VNINDEX, điểm cuối chạy theo giá realtime toàn thị trường lấy từ bảng giá VPS (~700 mã HOSE + HNX trên **một** kết nối).
- **Chi tiết mã**: giá, OHLC, vốn hóa, P/E, EPS, SMA, RSI, tín hiệu kỹ thuật.
- **Biểu đồ lịch sử** (HOSE, HNX, UPCOM): nến + khối lượng + 18 chỉ báo kỹ thuật (Khối lượng bật sẵn; các đường dự phóng chỉ hiện khi chọn 5/10/15/20/26 ở nút Dự phóng) (tìm và thêm, cài đặt riêng từng chỉ báo), thang giá Cố định / Tự động (nút A), khung 1m/5m/15m/30m/1h/Ngày/Tuần/Tháng (và 1s/5s/15s/30s cho mã có giá realtime DNSE). Dữ liệu được **lấy theo yêu cầu** khi mở trang chi tiết (không lưu trữ sẵn).
- **Biểu đồ TradingView nhúng** cho các sàn còn lại (Mỹ, v.v.).
- **Tìm kiếm mã** toàn cục trên thanh trên cùng.

## Chạy dự án

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

copy .env.example .env      # rồi chọn DB_BACKEND (mysql | sqlite), xem "Chọn cơ sở dữ liệu"
flask --app run.py db upgrade   # tạo/cập nhật bảng cho DB đang chọn
python run.py               # http://127.0.0.1:5000 (dòng " * DB: ..." cho biết đang dùng DB nào)
```

**Tự cập nhật dữ liệu:** `python run.py` tự chạy lần lượt danh sách mã, dữ liệu cơ bản + vốn hóa, nhóm ngành, nến ngày mỗi ngày lúc 15:30 giờ Việt Nam (`AUTO_UPDATE_AT`, `off` để tắt). Lúc tới giờ mà server đang tắt thì lần mở server kế tiếp chạy bù một lần, khởi động lại nhiều lần không chạy lại. Mỗi lần khoảng 15-20 phút, tiến độ in ra cửa sổ server (dòng ` * Tự cập nhật: ...`), mốc đã chạy ghi ở `instance/auto_update.json`. Bước lỗi được thử lại sau 30 phút, tối đa 3 lần mỗi ngày. Nạp trong phiên thì không lưu nến dở của hôm nay.

**Tự nạp bù nến thiếu:** cứ 10 phút server so kho nến với lịch phiên của VNINDEX. Thiếu phiên (server tắt vài hôm, lần nạp trước bị ngắt, nguồn trả trễ) thì tự nạp đúng các mã thiếu rồi chụp NAV khách, tính lại chỉ số ngành, nạp khối ngoại. Phiên hôm nay chỉ tính từ 15:45. Nguồn chưa có thì thử lại sau 30 phút, tối đa 3 lần mỗi ngày. `AUTO_FILL_CANDLES`: để trống thì bật tắt theo `AUTO_UPDATE_AT`, `1` để bật cả khi `AUTO_UPDATE_AT=off`, `0` để tắt.

Chạy test: `pip install -r requirements-dev.txt` rồi `pytest`. Test phần tính chỉ báo (cần Node 18+, không cài thêm gói): `node --test "tests/js/*.test.js"`. Test giao diện (mở Chrome thật, bấm thử các trang, dữ liệu giả): `pytest tests_ui`, thêm `--headed` để nhìn trình duyệt chạy.

Mỗi lần đẩy code lên GitHub, cả ba bộ test tự chạy ([.github/workflows/ci.yml](.github/workflows/ci.yml)); kết quả ở tab Actions và ở cuối trang PR. Test giao diện hỏng thì tải ảnh chụp `anh-chup-test-hong` ở cuối trang của lượt chạy đó.

## Cấu trúc

```
app/
  __init__.py              create_app(): đăng ký client, blueprint, xử lý lỗi
  config.py                cấu hình (đọc từ biến môi trường / .env)
  services/tradingview.py  TOÀN BỘ phần gọi TradingView (giá hiện tại, tìm kiếm)
  services/history.py      lịch sử giá OHLCV lấy theo yêu cầu (nguồn VNDirect)
  services/dnse.py         TOÀN BỘ phần gọi DNSE: WebSocket giá realtime + REST tham chiếu
  services/vps.py          TOÀN BỘ phần gọi VPS: một kết nối Socket.IO giá toàn thị trường (cho RRG) + ảnh chụp REST cho sổ lệnh
  services/ssi.py          TOÀN BỘ phần gọi SSI iBoard (bảng giá REST); services/board.py ghép thành trang Bảng giá
  services/stock_panel.py  số liệu thanh thông tin trang biểu đồ (chỉ tính, không gọi mạng): mua bán chủ động, mức giá, VWAP, POC
  services/rrg.py          tính RRG (chỉ số ngành, RS-Ratio, RS-Momentum) từ kho nến + giá VPS
  services/cache.py        cache TTL trong bộ nhớ
  services/autoupdate.py   tự cập nhật dữ liệu mỗi ngày lúc AUTO_UPDATE_AT (run.py bật)
  routes/api.py            JSON API  (/api/...)
  routes/pages.py          trang HTML (/, /filter, /rrg, /symbol/<ticker>)
  templates/               base.html, index.html, filter.html, rrg.html, symbol.html
  static/css/style.css
  static/js/               common, realtime (SSE giá DNSE), screener, symbol, history-chart (nối các phần của trang biểu đồ), chart-cell (một ô biểu đồ), chart-tabs (các tab), chart-layout (chia màn hình, kéo thả tab), chart-indicators, chart-groups (danh sách nhóm chỉ báo, nút ⚙ và bảng cài đặt), chart-drawings (thanh công cụ vẽ), stock-panel (thanh thông tin bên phải), watchlist (danh mục theo dõi, nút sao), filter, rrg (biểu đồ RRG SVG)
  static/js/indicators/    core.js (hàm tính dùng chung + sổ đăng ký), mỗi chỉ báo một file, groups.js (nhóm nào gồm chỉ báo nào)
  static/vendor/           lightweight-charts (TradingView, Apache-2.0)
tests/                     test API + lịch sử (không gọi mạng); tests/js: test chỉ báo
docs/                      công thức chỉ báo kỹ thuật
run.py                     entrypoint
```

## Trang chủ Tổng quan

`services/home.py` tính, `templates/home.html` + `static/js/home.js` + `static/css/home.css` hiển thị. Mỗi khối một API, lỗi khối nào chỉ khối đó báo; server giữ kết quả dùng chung nên mở nhiều tab không gọi nguồn nhiều hơn.

- **Nguồn:** VNDirect (chỉ số, giá mọi mã trong một lần gọi, khối ngoại, tự doanh), TradingView (thế giới, hàng hóa), kho nến (đỉnh 52 tuần, MA). Không gọi VPS. Giá trị khớp và thỏa thuận luôn tách riêng.
- **Mã tăng, giảm:** VNDirect tách mã trần, sàn ra khỏi số tăng, giảm; trang cộng lại (24/12/2026: 41 + 5 = 46 tăng, 277 + 11 = 288 giảm).
- **Điểm kéo đè** ước tính theo tổng vốn hóa trong kho; trang luôn ghi độ lệch so với chỉ số thật.
- **Tốc độ:** `run.py` tải trước mọi khối ở luồng nền (`HomeService.warm`); trình duyệt chỉ vẽ lại khối có số thay đổi; `board` chỉ gửi giá các mã đang theo dõi (`?watch=VIC,HPG`); file tĩnh có `?v=` được trình duyệt giữ 30 ngày.
- **20 phiên cũ** để so sánh tải một lần rồi giữ ở `instance/home_sessions.json`; lịch sự kiện ở `instance/home_events.json`.
- **Mã đổi sàn (HNX sang HOSE từ 28/12/2026):** khi nguồn giá cho thấy mã đã khớp ở sàn mới, hoặc khi cập nhật danh sách mã, `store.move_listings` ngưng dòng `HNX:XXX`, chép nhóm ngành và chỉ số cơ bản sang `HOSE:XXX`. Link cũ tự chuyển hướng; danh mục theo dõi và hình vẽ trong trình duyệt được đổi tên theo `/api/moved`.

## Chỉ báo kỹ thuật

Công thức: [docs/cong-thuc-chi-bao-ky-thuat.md](docs/cong-thuc-chi-bao-ky-thuat.md). Có Khối lượng (Volume) và đủ 12 chỉ báo của tài liệu: Ichimoku Trịnh Phát, Moving Average (SMA/EMA/WMA/RMA), RSI, MACD, Aroon, DMI, RVGI, SuperTrend, Bollinger Bands, VPVR, Correlation Coefficient, Fibonacci. Thêm MFI và Vortex Indicator.

- **Thêm chỉ báo:** nút **ƒx Chỉ báo** mở hộp tìm. Gõ để lọc (không cần dấu: "trung binh", "fibo"), bấm hoặc Enter để thêm. Thêm được nhiều lần cùng một chỉ báo (ví dụ hai đường MA); lần sau tự đổi màu cho dễ phân biệt.
- **Bật cả nhóm chỉ báo một lần:** nút thả xuống **Nhóm chỉ báo** trên thanh công cụ (rê chuột vào để mở) liệt kê 6 nhóm, giống trang backtest; bấm một dòng để bật / tắt, dấu ✓ là đang bật, bật được nhiều nhóm cùng lúc. Chữ trên nút là nhóm đang bật (nhiều nhóm thì ghi nhóm đầu và "+ số nhóm còn lại"). Áp dụng cho biểu đồ đang chọn, mỗi biểu đồ nhớ riêng. Khối lượng không còn nằm ở đây (28/12/2026): nó là chỉ báo mặc định, ẩn hiện và cài đặt ở dòng của nó trên chú thích.

  | Nút | Bật lên |
  |---|---|
  | Nhóm 1: Trade | Ichimoku, RSI và MFI chung một khung, MACD (mỗi sóng cột cao nhất đậm nhất, nhạt dần ra hai bên, cột đặc), Bollinger 20, VPVR 50 hàng |
  | Nhóm 2: Cường độ | Ichimoku, DMI, Aroon, Bollinger Bands, VPVR |
  | Nhóm 3: Tâm lý thị trường | Psychological Line 12 (nét đứt 75, 25), Ulcer Index 10 (đỏ khi vượt ngưỡng 5), Bạch tuộc (Earth-2: cặp trong đỏ, cặp ngoài hồng tím khi đi lên, xanh khi đi xuống, cột và chấm xanh lá) |
  | Nhóm 4: Tương quan | Ichimoku, Correlation, Bollinger Bands, VPVR |
  | Nhóm 5: Phương tây | MA 200, 100, 50, Bollinger 20, RSI và MFI, MACD, VPVR |
  | Nhóm 6: Thị trường | VPVR, Bollinger 22, SuperTrend 12 – 2, RVGI 10, Vortex 12 |

  - Chỉ báo có ở hai nhóm đang bật thì chỉ vẽ một lần. Bạn đã tự thêm sẵn (ví dụ MA 200) thì nhóm dùng luôn. Tắt nhóm thì biểu đồ về như trước khi bật.
  - Nút **⚙** cạnh nút Nhóm chỉ báo (một nút chung) mở bảng của nhóm bấm gần nhất: tham số, màu và độ đậm nét, nổi trên biểu đồ; sửa ô nào thấy ngay ô đó. Tắt nhóm rồi bật lại vẫn còn cài đặt. **Về mặc định** trả lại số, màu và độ đậm gốc. Vị trí và ẩn từng đường thì chỉnh ở popup của từng chỉ báo.
  - **Thêm, bớt chỉ báo trong nhóm** (bảng ⚙): nút **✕** cạnh tên bỏ chỉ báo đó khỏi nhóm; dòng **Thêm vào nhóm** ở cuối bảng chọn chỉ báo và tham số rồi bấm **Thêm**. Một chỉ báo thêm được nhiều lần với tham số khác (MA 20 và MA 50); bản sau cùng loại tự lấy màu khác. Thêm, bớt áp dụng cho mọi biểu đồ (mọi tab, mọi mã); tham số, màu, độ đậm vẫn riêng từng biểu đồ. **Lấy lại danh sách gốc** (chỉ hiện khi nhóm đã sửa) trả nhóm về như bảng trên. Trang backtest vẫn dùng nhóm gốc.
  - **Đổi tên nhóm** (bảng ⚙, ô **Tên nhóm**): gõ tên mới rồi Enter hoặc bấm ra ngoài; áp dụng cho mọi biểu đồ, tối đa 40 ký tự, để trống thì giữ tên cũ. Đổi được 6 nhóm gốc và nhóm tự tạo. Muốn về tên gốc thì gõ lại đúng tên gốc (ví dụ "Nhóm 1: Trade").
  - ⚙ của Nhóm 3 có bảng hệ số tương quan: mã đang xem so với VNINDEX, VN30 và các mã bạn gõ thêm. Bấm **Vẽ** ở dòng nào thì đường Tương quan theo mã đó. Khác trang backtest: chưa so được với chỉ số ngành.
- **Rê chuột vào một đường** (cách đường không quá 6 px) để xem giải thích: tên đường, giá trị và ngày của nến dưới con trỏ, đường đó tính thế nào. Đường dự phóng còn cho biết đoạn đang chỉ có đáng tin không. Dùng được cho mọi chỉ báo, ở khung nến, khung riêng và toàn màn hình; trên điện thoại thì nhấn giữ vào biểu đồ.
- **Nhãn chữ trên biểu đồ** (tên đường dự phóng, vùng đỡ / cản, mức Fibonacci, POC…) được ẩn cho đỡ rối: rê chuột vào đường hoặc vùng giá nào thì hiện nhãn của nó.
- **Chú thích ở góc** pane chứa chỉ báo (chỉ báo trên giá ở góc biểu đồ giá, RSI/MACD… ở góc pane riêng) chỉ ghi tên. Rê chuột vào tên để hiện giá trị ở nến cuối và nút **ẩn/hiện**, **cài đặt**, **xóa** (màn hình cảm ứng và chỉ báo Khối lượng thì giá trị luôn hiện); muốn xem giá trị ở nến khác thì rê vào chính đường đó; bấm vào tên cũng mở cài đặt. Chú thích các chỉ báo trên giá mặc định thu gọn (mỗi lần mở biểu đồ), chỉ còn nút **⌄ N chỉ báo**; bấm để mở ra, **⌃** để thu lại.
- **Popup cài đặt** riêng cho từng chỉ báo: chọn pane ở đầu popup, tab **Đầu vào** (tham số) và **Hiển thị** (hiện/ẩn từng đường, độ đậm nhạt, màu). **Áp dụng** vẽ lại mà vẫn giữ popup, **OK** vẽ lại rồi đóng, **Hủy** (hoặc Esc) trả về như lúc mở, **Mặc định** điền lại tham số gốc (vẫn cần Áp dụng / OK).
- Mỗi chỉ báo pane riêng làm khung biểu đồ cao thêm đúng phần của nó, nên pane giá không bị ép nhỏ.
- **Toàn màn hình là mặc định** khi mở trang biểu đồ. Bấm **Thu nhỏ** thì lần sau mở ra vẫn ở dạng nhỏ. Mũi tên **←** ở đầu dải tab về bảng giá. Biểu đồ phủ kín phần trang web, vẫn thấy các tab và thanh địa chỉ của trình duyệt; muốn tràn cả màn hình thì bấm thêm F11. Bấm **Thu nhỏ** hoặc Esc để thoát. **Ô tìm mã** và dải tab vẫn có trên header: chọn mã HOSE, HNX, UPCOM hoặc chỉ số (VNINDEX, VN30, VNMidcap, VNSmallcap, VN100, HNX30... gõ "chỉ số" để xem cả danh sách, hoặc bấm ở đầu trang Nhóm ngành) là sang ngay tab của mã đó, vẫn toàn màn hình, giữ cách chia ô và chỉ báo đang xem. Mã sàn nước ngoài dùng loại biểu đồ khác nên sẽ mở trang mới và thoát toàn màn hình.
- **Tạo pane mới hay ghép vào pane nến:** mọi chỉ báo chọn được một trong hai: ngay lúc thêm (dòng **Khi thêm** trong hộp tìm), ở đầu popup cài đặt, hoặc bằng nút trên chú thích. Chỉ báo có thang đo riêng (Khối lượng, RSI, MFI, MACD, Aroon, DMI, RVGI, Vortex, Correlation) đặt trên nến thì nền trong suốt, nằm thành dải ở đáy khung nến. Chỉ báo vẽ theo giá (Ichimoku, MA, Bollinger, SuperTrend, VPVR, Fibonacci) tách xuống khung riêng thì kèm đường giá đóng cửa màu xám để so với giá. Muốn tách vài đường thôi: thêm chỉ báo đó lần nữa, đặt bản thứ hai ở khung riêng rồi ẩn bớt đường ở mỗi bản. Trang thường và toàn màn hình nhớ riêng (chọn lúc thêm thì dùng cho cả hai); mặc định chỉ báo vẽ theo giá nằm trên nến, chỉ báo có thang đo riêng nằm khung riêng ở trang thường và trên nến ở toàn màn hình.
- **Độ đậm nhạt:** mỗi đường có 4 mức (Nhạt, Vừa, Đậm, Rất đậm) trong tab Hiển thị. Với Ichimoku dự phóng: mục **Đường Ichimoku dự phóng** chỉnh chung cho các đường Ichimoku kéo tới trước, mục **Giá dự phóng** chỉnh riêng đường giá.
- **Khối lượng** là chỉ báo mặc định, nằm ngay trong khung nến (dải dưới đáy, cột trong suốt vẽ đè lên nến nên chỗ chồng nhau vẫn thấy cả hai; số khối lượng tự chọn một đơn vị K / M / B theo mức thường gặp 60 phiên gần nhất của mã; nút tách pane trên chú thích đưa nó ra pane riêng dưới cùng): cài đặt được (màu cột, chu kỳ và màu đường trung bình) nhưng không xóa. Có sẵn **đường trung bình 20 nến** (MA 20, xanh dương); ẩn đường này trong tab Hiển thị. Số khối lượng và số MA của nến cuối luôn hiện trên chú thích, số khối lượng cùng màu với cột. Nến đang chạy chưa đủ khối lượng nên cột cuối thường thấp hơn đường trung bình. **Bật / tắt** bằng nút 👁 trên chú thích, hoặc bấm vào nó trong hộp tìm chỉ báo (nhãn "Mặc định"). Tắt là gỡ hẳn; dòng "Khối lượng" gạch ngang lên góc pane giá để bật lại. Cột tô theo nến tăng / giảm.
- Danh sách chỉ báo, tham số, màu, ẩn/hiện được nhớ trong trình duyệt (localStorage, khóa `stockboard.indicators.v3`), riêng cho từng tab, dùng chung cho mọi mã mở trong tab đó. Lần đầu chỉ có sẵn Khối lượng (từ 23/12/2026 Ichimoku dự phóng thôi bật sẵn, và được tắt một lần ở các tab đã lưu từ trước). Lựa chọn đã lưu nào thiếu Khối lượng (bản cũ hoặc đã lỡ xóa) thì được tự thêm lại khi mở trang.
- Chỉ báo tự tính lại khi đổi khung thời gian hoặc loại giá.
- **Khung 4h:** mỗi phiên hai nến, sáng (từ 9:00) và chiều (từ 13:00), gộp từ nến 1 giờ của DNSE ngay trên trình duyệt vì nguồn không có sẵn. Có khoảng 3 năm.
- **Khung Tuần, Tháng** gộp từ nến ngày ngay trên trình duyệt (nguồn không có sẵn), nên dùng được cả giá điều chỉnh lẫn giá gốc. Nến cuối là tuần / tháng đang chạy, cập nhật theo nến ngày realtime.
- **Thang giá:** nút **A** sát trái nút Toàn màn hình. A sáng là **Cố định** (mặc định): biểu đồ đứng yên theo chiều dọc, thang giá tự vừa với vùng đang xem. Tắt A là **Tự động**: kéo biểu đồ tự do theo cả chiều ngang lẫn chiều dọc, thang giá giữ nguyên trong lúc kéo. Kéo trục giá để co giãn tay cũng chuyển sang Tự động; nhấp đúp trục giá để về Cố định. Mỗi khung chỉ báo riêng (RSI, MACD…) có nút **A** ở góc dưới bên phải: A sáng là khung đó tự vừa và đứng yên, tắt A thì kéo, co giãn tay được. **⟲** đưa về các phiên gần nhất và vừa thang giá. Lựa chọn được nhớ (khóa `stockboard.priceScale`) cho ô đầu; khi chia màn hình, các ô thêm (ví dụ ô W, M) luôn mở ở Cố định.

### Bố cục trang biểu đồ

- **Đầu trang:** mã, tên công ty và giá một dòng; các chỉ số (mở cửa, cao, thấp, khối lượng, vốn hóa, P/E…) gom thành một dải ô nhỏ. Trang rộng tối đa 1720 px như trang RRG.
- **Thanh công cụ một hàng** (28/12/2026): khung thời gian (khi không chia ô), **ƒx Chỉ báo**, **Vẽ**, loại giá (Điều chỉnh / Gốc), **Nhóm chỉ báo** và ⚙, **Dự phóng** (hình ba gạch đứt) và ⚙; bên phải là **Mở trên TradingView**, bảng màu (nền và lưới biểu đồ, nhớ riêng cho giao diện tối, sáng), **⟲**, **A** (thang giá), **Toàn màn hình**. Khung thời gian, loại giá, nhóm chỉ báo, dự phóng là nút thả xuống: rê chuột vào thì mở danh sách, chọn khung hay loại giá xong thì tự đóng; cảm ứng, bàn phím thì bấm nút (Enter) để mở, Esc để đóng. Màn hình hẹp thì thanh xuống dòng chứ không cuộn ngang. Bảng Thông số cũ đã gộp vào mục Thông tin của thanh bên phải (24/12/2026).
- **Thanh dọc bên trái:** công cụ vẽ (rộng 56 px), có nút hoàn tác, làm lại (Ctrl+Z, Ctrl+Y); chọn một hình để đổi màu, độ dày, kiểu nét (liền, đứt, chấm), mỗi công cụ nhớ kiểu dùng gần nhất. **Thanh dọc bên phải:** các nút Thông tin, Theo dõi, Tín hiệu và Trợ lý AI (khi có khóa mô hình); bấm một nút thì mở bảng rộng 340 px (Trợ lý AI 400 px), bấm lại thì đóng. Kéo mép trái của bảng (hoặc chọn mép rồi bấm phím mũi tên) để đổi độ rộng, từ 280 px (Trợ lý AI 320 px) tới 720 px và không quá 60% cửa sổ; trình duyệt nhớ độ rộng, Trợ lý AI nhớ riêng. Bảng hẹp thì tên dòng, tên tab cắt bằng "…", số giữ đủ. Trình duyệt nhớ bảng nào đang mở, trừ Trợ lý AI: mở mục đó là tự gửi bản phân tích nên không tự mở lại khi tải trang.

### Thanh thông tin bên phải

Chỉ có cho mã sàn HOSE, HNX, UPCOM, chỉ số thị trường và chỉ số nhóm ngành. Mã đổi theo ô đang chọn. Chỉ số chỉ có Tổng quan (giao dịch, kỹ thuật) và Dự phóng.

- **Tổng quan:**
  - Trình bày theo dòng: tên bên trái, số bên phải; hai số cùng loại chung một dòng, cách nhau "/" (Trần / Sàn, Cao / Thấp).
  - Giao dịch hôm nay: tham chiếu, trần / sàn, mở cửa, cao / thấp, KL / GT khớp (giá realtime), KLTB 10 / 20 phiên (VNDirect, chưa tính hôm nay).
  - Kỹ thuật khung Ngày: cao, thấp 52 tuần, SMA 20, SMA 50, RSI 14, tín hiệu kỹ thuật (TradingView; chỉ số TradingView không có thì tính từ nến ngày).
  - Nước ngoài: mua, bán, ròng, room còn lại trong phiên. Tự doanh: phiên gần nhất, vì tự doanh công bố sau phiên.
  - Đồ thị cột 20 phiên (tỷ đồng), có lưới ngang và mốc ngày mỗi 5 phiên. Ba thẻ: Nước ngoài, Tự doanh (mua bán ròng), GTGD (giá trị khớp lệnh từ VNDirect). Rê chuột vào cột để xem chi tiết từng ngày (mua, bán; hoặc khớp lệnh và thỏa thuận).
  - Định giá: vốn hóa, P/E, P/B (mỗi chỉ số một dòng), EPS, cổ tức tiền 12 tháng và tỷ suất, ROE và ROA (bình quân 5 quý), biên lãi ròng, nợ trên vốn chủ.
  - Sở hữu: CP lưu hành, free float, nước ngoài / nhà nước.
  - Nguồn của phần này là VNDirect. Dòng cuối ghi nguồn nến của biểu đồ (khi toàn màn hình, dòng dưới biểu đồ bị che).
- **Dự phóng:** số liệu dự phóng của ô đang chọn (kịch bản, xác suất, độ tin cậy). Bật bằng nút Dự phóng 5 / 10 / 15 / 20 / 26.
- **Sổ lệnh:**
  - 3 bước giá mua, bán (VPS), tổng đặt mua so với đặt bán, chênh lệch giá, bên nào áp đảo.
  - Danh sách lệnh khớp (DNSE) với giờ, giá, +/− so với tham chiếu, KL, bên chủ động (M mua, B bán, ATO/ATC). Nút **Lệnh lớn** chỉ giữ lệnh từ 5 lần KL trung bình mỗi lệnh của phiên.
  - Cuối bảng: tỷ lệ mua và bán chủ động, tổng KL khớp, đường delta (mua trừ bán chủ động, cộng dồn) trong phiên.
  - Tự làm mới mỗi 5 giây.
- **Mức giá:**
  - Mỗi bước giá đã khớp trong phiên là một dòng, thanh chia phần mua chủ động (xanh), ATO/ATC (tím), bán chủ động (đỏ), kèm KL và % tổng KL.
  - Ô VWAP, POC, vùng 70% KL ở đầu. Dòng tham chiếu gắn nhãn TC, POC in đậm, vùng 70% tô nền, VWAP là vạch đứt giữa hai bước giá.
  - Lệnh khớp định kỳ: ATO của HOSE (lệnh ghi trước 9:15:02, cùng giá mở cửa) và ATC của HOSE, HNX (lệnh từ 14:45). Bên chủ động do DNSE ghi trên từng lệnh; lệnh khớp định kỳ không tính vào bên nào.
- **Thông tin liên quan:** chưa làm.
- **Tín hiệu:** tín hiệu của mã đang xem trên trang Tín hiệu, từng điều kiện của bốn bộ lọc đã backtest, các mẫu khác mã đang đạt.
- **Hàng hóa:** hợp đồng tương lai của mặt hàng doanh nghiệp bán ra hoặc mua làm nguyên liệu (trễ 10–20 phút).
- **Theo dõi:**
  - Danh sách mã đánh dấu sao. Nút sao nằm cạnh tên mã ở đầu trang biểu đồ, trong thanh thông tin và ở đầu mỗi dòng bảng giá.
  - Có thể tạo nhiều danh mục, đổi tên, xóa; nút sao thêm hoặc bỏ mã ở danh mục đang chọn. Thêm mã bằng ô "Thêm mã".
  - Danh mục chỉ ghi tên mã, không tải giá. Mỗi mã là link: bấm thì mở trang biểu đồ của mã đó ở tab mới, lúc đó mới tải dữ liệu.
  - Danh mục lưu trong trình duyệt (`stockboard.watchlists`), mỗi máy một bộ riêng.
- **Trợ lý AI** (cần `NVIDIA_API_KEY` hoặc `GEMINI_API_KEY`; trước 24/12/2026 là nút tròn góc trái dưới):
  - Bấm nút: chưa có chat của mã đang xem thì tự gửi "Phân tích <mã>" kèm số liệu ô biểu đồ đang chọn. Nút ✦ phân tích lại, nút đồng hồ mở lịch sử chat.
  - Câu trả lời chạy nền: đổi sang mục khác, đóng bảng, kể cả rời trang vẫn chạy tiếp. Đang chạy thì ba cây nến trên nút nhảy; xong mà bảng đang đóng thì nút hiện số đỏ và nổi thông báo ở góc phải dưới, bấm vào mở đúng chat đó.
  - Trang mã nước ngoài (biểu đồ nhúng TradingView, không có thanh bên phải) vẫn dùng nút tròn góc trái dưới.
  - Bản phân tích dùng hai phương pháp: Wyckoff (`docs/wyckoff-knowledge-base.md`) và Price Action trọng tâm thanh khoản (`docs/price-action-knowledge-base.md`, thêm 25/12/2026). Server tính sẵn số liệu cho từng phương pháp (`app/services/wyckoff.py`, `app/services/price_action.py`: sóng, nến khối lượng lớn, đỉnh đáy đã xác nhận, vùng thanh khoản chưa bị quét, phản ứng quét / lấy rồi đi tiếp, chuỗi B1–B5, FVG, order block, lọc thanh khoản GTGD20) để mô hình không phải tự đếm trên bảng nến. Trợ lý không nêu tỷ lệ thắng của thiết lập; đo trên 120 mã 2020–2026, hướng gộp các phương pháp chỉ đúng chiều khoảng 50%.
- Sổ lệnh cần nguồn VPS (`VPS_ENABLED=1`); lệnh khớp và mức giá cần khóa DNSE. Thiếu thì phần đó báo lỗi, phần khác vẫn chạy.

### Dự phóng trên biểu đồ

- Nút **Dự phóng** (hình ba gạch đứt trên thanh công cụ, sáng màu khi đang bật): rê chuột vào để mở số phiên **5 / 10 / 15 / 20 / 26 / Tắt** và các nút Giá, Ichimoku, Dự phóng cũ; áp dụng cho ô đang chọn. "Phiên" ở đây là nến của khung đang xem: 10 nến khung Tuần là 10 tuần. Chọn trên 10 thì 10 nến đầu vẽ mũi tên đậm, phần sau nhạt hơn.
- **Một chỉ báo Ichimoku** (từ 31/12/2026, người dùng yêu cầu): "Ichimoku Trịnh Phát" và "Ichimoku dự phóng" nhập làm một. Bật nhóm hay thêm từ ƒx chỉ có các đường Ichimoku, mây mỏng, vùng đỡ / cản; mọi đường dự phóng (kể cả nét đứt tới khe mây) chỉ hiện khi chọn số phiên ở nút Dự phóng, bấm Tắt thì các đường Ichimoku vẫn còn. Biểu đồ đã lưu tự chuyển: có cả hai thì còn một; dự phóng đang có nhờ bật nhóm thì tắt, chọn lại ở nút Dự phóng.
- **Dự phóng chạy nền:** bật bằng nút Dự phóng mà không nhóm nào đang bật có Ichimoku (ví dụ chỉ dùng Nhóm 5, 6) thì Ichimoku vẫn được tính nhưng không vẽ; chỉ hiện mũi tên giá, xác suất và số liệu ở mục Dự phóng của thanh Thông tin, chú thích ghi "Dự phóng giá … · Ichimoku chạy nền". Bật một nhóm có Ichimoku (Nhóm 1, 2, 4) thì hiện đủ đường; tắt nhóm đó thì dự phóng vẫn chạy nền. Dự phóng chỉ dựng từ Ichimoku như trang backtest đã kiểm, không dựng từ các chỉ báo khác đang bật.
- **Mũi tên trắng là giá sau N phiên** (sửa 25/12/2026, người dùng yêu cầu): mũi tên đi thẳng từ giá hiện tại tới mức giá mà nến thứ N dễ đóng cửa trong ±3% nhất, luôn nằm trong vùng vận động. Mũi tên chính nét đứt đậm; mũi tên phụ (không trùng khoảng ±3% của mũi tên trước) là kịch bản dự phòng, mảnh và nhạt dần, chỉ vẽ khi từ 10% trở lên, và không bao giờ ghi % cao hơn mũi tên chính. Mỗi mũi tên ghi xác suất làm tròn 5% (`≈35%`).
- **Xác suất là khả năng nến thứ N đóng cửa trong ±3% quanh đầu mũi tên, không phải xác suất tăng giá.** Mũi tên chính khung Ngày, ±3%, tầm từ 10 phiên đã hiệu chỉnh theo quá khứ (khớp trên 2020–2023, kiểm trên 2024–2026) vì số thô hơi cao. Giá dễ chạm vùng nào trước vẫn ghi ở dòng "Chạm vùng trước" của chú thích. Số này nhạy: giá nhích một bước giá có thể đổi vài điểm. Khung Tháng ít dữ liệu, chỉ để tham khảo.
- Bánh răng **⚙** cạnh nút Dự phóng (dự phóng đang tắt thì bật 10 phiên) mở bảng cài đặt 4 tab: **Dự phóng giá** (tầm N, sai số ±%, số mũi tên, xác suất tối thiểu của mũi tên phụ, độ rộng vùng vận động), **Ichimoku**, **Mốc và vùng**, **Đo trên quá khứ** (bảng số đo). Mỗi tham số ghi khoảng cho phép, mặc định và giải thích.
- Nút **Giá** (cạnh nút tầm dự phóng) ẩn hoặc hiện phần dự phóng giá (mũi tên, vùng vận động, ô Tổng hợp), các đường Ichimoku vẫn còn.
- Nút **Ichimoku** cạnh nút Giá ẩn hoặc hiện phần dự phóng của Tenkan, Kijun, mây, dao găm ở mọi biểu đồ trong tab đang mở. Mũi tên giá vẫn còn. Lúc dự phóng chạy nền nút này mờ đi.
- Đường Ichimoku dự phóng vẽ đi ngang rồi bẻ chéo ở đúng nến mà đỉnh hay đáy cũ rơi khỏi cửa sổ (chỗ công thức (cao nhất + thấp nhất) ÷ 2 đổi), như đường trong lịch sử. Chỉ đổi nét vẽ, con số dự phóng giữ nguyên.
- Nút **Dự phóng cũ** vẽ lại tối đa 40 dự phóng trong quá khứ, cách nhau đúng một tầm dự phóng, để so với giá thật sau đó. Mỗi dự phóng chỉ dùng nến có tới lúc đó; rê chuột vào để xem ngày tính, giá trị thật và lệch bao nhiêu. Không tính trendline vẽ tay. Lần bật đầu mất khoảng 0,2 giây.
- Trendline vẽ tay được kéo dài qua đoạn dự phóng, và được tính là một mốc nếu đủ gần giá. Chưa đo trên quá khứ xem có giúp đoán đúng hơn không.
- Số liệu dự phóng của ô đang chọn nằm ở mục **Thông tin → Dự phóng** của thanh bên phải.
- **Dự phóng giá có phần Tổng hợp** (gộp vào đây 25/12/2026, người dùng yêu cầu; không còn chỉ báo "Tổng hợp" riêng trong ƒx; `indicators/tong-hop.js`): bấm Dự phóng 5 / 10 / 15 / 20 / 26 là hiện thêm **vùng vận động** (dải 80% kịch bản, viền chấm, chỉnh % trong ⚙) cùng mũi tên giá trắng, kèm **ô nhỏ** ở góc trên bên phải khung giá: mũi tên giá (phiên N quanh mức nào, khả năng trúng ±3%), hướng, phiếu từng phương pháp, ý chính PA / Wyckoff, điều kiện theo dõi (phiên N đóng cửa trong khoảng ±3% là trúng) và mức làm nhận định sai; nút ⌃ thu gọn ô (được nhớ). Hướng gộp: Ichimoku dự phóng, Wyckoff, Price Action, Fibonacci, 6 nhóm chỉ báo, dòng tiền, **mỗi phương pháp 1 phiếu, không xếp hạng** (đổi 25/12/2026, trước đó Ichimoku 2 phiếu); thang −6 tới +6, hòa thì chưa nghiêng bên nào. Từ 25/12/2026 không còn đường giá ước tính vàng và mũi tên Tổng hợp xanh / đỏ: gộp vào mũi tên trắng. Nút **Giá** ẩn / hiện cả cụm này; từng phần ẩn được trong tab Hiển thị. Trợ lý AI nhận các số này (phần "Hướng gộp StockBoard"). Đo trên 120 mã khung Ngày 2020–2026 (cứ 10 phiên đo một lần, 19.169 lần mỗi tầm): mũi tên chính trúng ±3% ở 50 / 35 / 29 / 23 lần trên 100 sau 5 / 10 / 15 / 20 phiên, **ngang đoán "giá đứng yên"** (50 / 36 / 30 / 25); ít nhất một mũi tên trúng 72 / 65 / 60 / 53; vùng vận động chứa giá thật khoảng 80%; hướng gộp đúng chiều khoảng 50% (đo lại với 1 phiếu: 49–50%, khoảng 7% số phiên hòa). Chỉ để tham khảo.
- **Học máy trong ô Tổng hợp** (25/12/2026, người dùng yêu cầu gộp Dự phóng với Trợ lý AI; `indicators/hoc-may.js`, mô hình `indicators/hoc-may-model.js`): mô hình học từ quá khứ trả lời "10 phiên tới giá chạm +1 ATR hay −1 ATR trước", đọc ngang hàng mọi phương pháp và dòng tiền từ nến + khối lượng. Chỉ khi mô hình ở nhóm **tin cao** (2% phiên tự tin nhất) và **thuận khung lớn** (không báo lên khi VNINDEX đang giảm, không báo xuống khi VNINDEX đang tăng, không ngược mây Ichimoku khung Tuần) ô mới ghi dòng "▲/▼ Học máy … tin cao: nghiêng chạm X trước Y" lên đầu; tự tin mà ngược khung lớn thì ghi "không báo"; còn lại ghi "chưa đủ tự tin". Chỉ tính ở khung Ngày, cổ phiếu Việt Nam giao dịch từ 5 tỷ đồng/phiên. Đo ngoài mẫu (Kaizen 25/12/2026; học lại mỗi quý, chọn cấu hình trên 2018–2024): nhóm tin cao đúng 67,8 lần trên 100 (3.487 lần báo, năm thấp nhất 60); 2025–2026 đúng 66,3 (1.467 lần, riêng 2025 là 64,6). 2025–2026 đã dùng để kiểm hai lần nên không còn hoàn toàn mới. Khoảng 500 lần báo mỗi năm trên 120 mã; tính mọi phiên chỉ 51–53, nên không dùng. Đã thử và bỏ: đoán lên/xuống 5–20 phiên, mạnh/yếu hơn VNINDEX, vùng giá do học máy ước, gộp 3 bộ cây, khối lượng chuẩn hóa thêm. Nút **Hỏi AI** trên ô mở trợ lý và phân tích mã đang xem (chỉ gọi mô hình AI khi bấm); trợ lý nhận dòng Học máy cùng số đo.
- **Huấn luyện lại / đo lại học máy** (thư mục `hoc_may/`, Node + Python có sẵn, không cần cài thêm): `.venv\Scripts\python.exe hoc_may\xuat_nen.py` (xuất nến 120 mã từ kho, chỉ đọc; VNINDEX tải từ VNDirect, lỗi thì thêm `--vnindex <file>`), `node hoc_may/dac_trung.js` (bảng đặc trưng, ~10 phút), `node --max-old-space-size=3000 hoc_may/huan_luyen.js` (đo từng quý rồi ghi mô hình mới, ~45 phút), `node hoc_may/kiem_tra.js` (đo mô hình đang dùng trên các phiên sau ngày nó học xong; tụt dưới 60/100 hoặc cũ quá 45 ngày thì nhắc huấn luyện lại). Số đo dựa trên việc học lại mỗi quý, nên dùng thật cũng cần huấn luyện lại ít nhất mỗi quý. Số trên ô tự đổi theo mô hình mới. Dữ liệu xuất nằm ở `hoc_may/du_lieu/` (không commit).

### Các tab biểu đồ

Mỗi mã đang phân tích là một tab trên dải, gồm khung chính và các khung phụ của nó: `HPG D·W·M` là một tab ba ô. Khung nhúng trong tab không chiếm chỗ trên dải; kéo ra khỏi tab thì mới thành tab riêng.

Mỗi tab nhớ cách chia ô; mỗi ô nhớ mã, khung thời gian, loại giá, chỉ báo và hình vẽ. Về bảng giá, tải lại trang hay mở lại trình duyệt vẫn còn đủ các tab. Đoạn đang xem (kéo, phóng) nhớ tới khi đóng tab trình duyệt.

| Làm gì | Cách làm |
|---|---|
| Thêm tab trống | nút **+**: cùng mã, cùng khung, chỉ có nến và Khối lượng (giá và khối lượng luôn có sẵn, 28/12/2026) |
| Sao chép tab | nút hai ô vuông chồng nhau, hoặc chuột phải vào tab: chép mọi ô, chỉ báo và hình vẽ; sửa bản sao không đụng bản gốc |
| Tách một ô thành tab riêng | kéo tên ô lên dải tab, hoặc bấm nút tách ở góc ô; các ô còn lại tự dồn cho kín |
| Nhúng một tab vào tab đang mở | kéo tab đó thả vào ô; tab đang có một ô thì hai bên đứng cạnh nhau |
| Đổi tên | bấm đúp vào tab; xóa trắng tên thì về hiện mã |
| Đóng, mở lại | nút × trên tab (đóng cả tab) hoặc ở góc ô (đóng một ô), rồi **Mở lại** trong 6 giây; trễ hơn thì chuột phải vào tab bất kỳ → **Mở lại tab vừa đóng** (nhớ 20 lần đóng gần nhất) |

- Kéo một tab sang trái, phải trên dải để xếp lại thứ tự.
- Mở mã khác từ bảng giá hoặc ô tìm mã **không thay tab đang xem dở**: đã có tab của mã đó thì vào tab ấy; vừa đóng thì mở lại, còn nguyên hình vẽ; chưa có thì thêm tab mới, chia ô và chỉ báo như tab đang mở. Riêng tab trống vừa thêm bằng nút **+** thì nhận luôn mã vừa tìm.
- Cùng một mã ở hai ô, hai tab là hai bộ hình vẽ riêng: vẽ ở ô này, ô kia không thấy. Chỉ báo và hình vẽ có từ trước khi có tab nằm ở tab đầu tiên; tab mới của một mã được chép hình đã vẽ cho mã đó ở tab cũ.
- Dùng chung cho mọi tab: thang giá Cố định / Tự động, thanh vẽ đóng hay mở, màu và độ dày nét vẽ.
- Danh sách tab và cách chia ô ở khóa `stockboard.tabs.v1`; chỉ báo và hình vẽ của ô thêm sau có `@<id>` trong khóa. Bản cũ, mỗi ô một tab trên dải, được tự gộp lại khi mở trang.

### Chia màn hình

Lần đầu mở có ba ô: khung chính Ngày, hai khung phụ Tuần và Tháng. Bố cục một ô lưu từ bản trước cũng được chuyển sang ba ô, đúng một lần.

Nút ở góc phải dải tab mở bảng 6 kiểu chia: một ô; 2 cột, trái rộng; 3 cột đều nhau; 1 ô lớn và 2 ô xếp chồng; 4 ô; 3 cột, giữa rộng. Kiểu chia áp dụng cho tab đang mở.

| Làm gì | Cách làm |
|---|---|
| Chọn kiểu chia | bấm một hình trong bảng; bấm đúng vùng nào của hình thì ô đang chọn vào vùng đó. Thiếu ô thì tự thêm khung Tuần, Tháng, 1 giờ của mã đang xem |
| Đưa tab khác vào ô | kéo tab từ dải tab thả vào ô. Đồ thị bị thay vẫn ở trong tab nhưng ẩn: mở bảng kiểu chia để chọn lại |
| Đổi chỗ hai ô | kéo tên ô (góc trên bên trái) thả sang ô kia |
| Vừa kéo vừa chọn kiểu chia | đang kéo tab thì bảng kiểu chia hiện ở giữa phía trên: thả vào một vùng trong bảng |
| Đổi cỡ ô | kéo vạch ngăn giữa hai ô (nhỏ nhất 180 × 120 px); bấm đúp vạch để về cỡ ban đầu |
| Phóng to một ô | nút ⤢ ở góc ô, hoặc bấm đúp tên ô; bấm lại hoặc Esc để thu về |

- Mỗi ô có dãy nút khung thời gian riêng ở dòng tên. Ô hẹp thì các nút phút được ẩn bớt.
- Nút **mắt xích** cạnh nút chia màn hình: đang nối thì tìm mã là mở cả bộ ô của mã đó ở tab riêng; tách ra thì chỉ ô đang chọn đổi mã, ví dụ để VNINDEX đứng cạnh HPG. Mỗi tab nhớ riêng.
- Ô viền xanh là ô đang chọn: thanh công cụ, ô tìm mã, chỉ báo, thanh vẽ và phần đầu trang đều theo ô này. Bấm vào ô khác để chọn ô đó.
- Khi chia màn hình, chỉ báo dùng vị trí của chế độ toàn màn hình (RSI, MACD… nằm trên nến) vì ô thấp, không đủ chỗ cho nhiều pane.
- Mỗi tab có cách chia riêng; đổi về một ô rồi quay lại thì các ô vẫn như cũ.
- Màn hình từ 720 px trở xuống (điện thoại) chỉ hiện ô đang chọn, không có nút chia. Trên màn hình cảm ứng không kéo tab bằng ngón tay được (vuốt là cuộn dải tab).

### Giao diện sáng / tối

Nút gạt ở góc phải thanh trên cùng (mặt trăng – mặt trời): gạt sang phải là nền sáng. Áp dụng cho mọi trang, nhớ trong trình duyệt (`stockboard.theme`). Biểu đồ toàn màn hình mang nút gạt lên cuối dải tab. Khi nền sáng, đường và chữ màu trắng của chỉ báo tự đổi sang màu chữ; màu quá sáng (vàng MA 100, dao găm, VPVR, xanh lá nhạt…) tự đậm lên cho rõ trên nền trắng, vẫn giữ sắc màu; màu đã đủ rõ giữ nguyên. Màu bạn chọn ở cài đặt không bị sửa, chỉ hiển thị đậm hơn khi nền sáng. Khung trợ lý AI giữ nền tối. Biểu đồ nhúng của TradingView (mã nước ngoài) đổi theo sau khi tải lại trang.

### Thanh công cụ vẽ

Nằm dọc bên trái biểu đồ nến, bật / tắt bằng nút **Vẽ** (màn hình hẹp thì đóng sẵn). Có cả khi toàn màn hình.

Chia mục như TradingView, FireAnt. Mỗi mục là một nút mang công cụ bạn dùng gần nhất của mục đó (nhớ cho lần sau). Bấm nút để cầm công cụ đó; bấm **mũi tên nhỏ** bên phải nút, hoặc chuột phải lên nút, để mở danh sách công cụ của mục.

| Mục | Công cụ, cách dùng |
|---|---|
| Con trỏ | bấm vào hình để chọn, kéo để dời, kéo chấm tròn để sửa từng điểm |
| Đường kẻ | đường xu hướng (bấm hai điểm hoặc nhấn - kéo - thả; lúc vẽ và lúc chọn ghi % thay đổi, số nến), tia, đường kéo dài hai phía, đường ngang (giá hiện trên trục giá), tia ngang, đường dọc, kênh song song (bấm hai điểm cạnh đầu rồi chỗ đặt cạnh kia), **kênh hồi quy tuyến tính** (bấm nến đầu, nến cuối: đường giữa là hồi quy giá đóng cửa, hai đường kia cách 2 lần độ lệch chuẩn), **chĩa ba Andrews** (bấm điểm gốc, rồi đỉnh và đáy kế tiếp) |
| Fibonacci và Gann | Fibonacci thoái lui (đầu sóng rồi cuối sóng; 0 ở cuối sóng, 1 ở đầu sóng), Fibonacci mở rộng (đầu sóng, cuối sóng, điểm hồi → mức 0,382 … 2,618 tính từ điểm hồi), Fibonacci vùng thời gian (nến đầu, nến cách một đơn vị → đường dọc ở 1, 2, 3, 5, 8, 13… đơn vị), **quạt Fibonacci**, **quạt Gann** (đường 1/1 nối hai điểm bấm, thêm 8/1 … 1/8). Mỗi mức một màu, khoảng giữa hai mức tô nhạt |
| Mẫu hình | đánh sóng (bấm lần lượt đỉnh, đáy; bấm đúp, Enter hoặc chuột phải để kết thúc), ABCD, XABCD (ghi tỉ lệ các chân sóng theo giá), vai – đầu – vai (7 điểm, kẻ đường viền cổ), sóng Elliott 1 – 5, sóng điều chỉnh A – B – C |
| Dự báo và đo | **Vị thế mua (Long)**, **Vị thế bán (Short)**: bấm một lần vào giá vào, cắt lỗ đặt sẵn, chốt lời xa gấp 2 lần, kéo chấm để đổi; **vùng giá** (chênh lệch và %), **khoảng ngày** (số nến, số ngày, khối lượng) |
| Thước đo | nút riêng ngay trên nam châm (28/12/2026): bấm điểm đầu, điểm cuối để đo % thay đổi, số nến, số ngày, khối lượng; không lưu, bấm chỗ khác là mất |
| Hình và cọ | cọ vẽ (giữ chuột và kéo), **bút dạ quang** (nét to, trong, màu vàng), chữ nhật, tròn / elip, tam giác, mũi tên |
| Ghi chú | ghi chú (Enter để xong, Shift+Enter xuống dòng, bấm đúp để sửa), **nhãn giá** (bong bóng ghi giá ở điểm bấm) |
| Nam châm | bấm để bật/tắt, mũi tên bên cạnh chọn chế độ. Hít nhẹ: con trỏ ở nửa trên nến thì khớp đỉnh râu, nửa dưới thì khớp chân râu; ngoài nến dưới 20 px vẫn hút, xa hơn thì tự do. Hít mạnh: luôn khớp vào giá mở, cao, thấp, đóng gần con trỏ nhất |
| Khóa | không cho chọn, kéo nhầm hình đã vẽ |
| Con mắt | ẩn / hiện mọi hình vẽ (không nhớ qua lần mở sau) |
| Thùng rác | đang chọn hình nào thì xóa hình đó, không chọn thì xóa hết của mã đang xem (có nút Hoàn tác) |

- **Chuột phải** trên biểu đồ (khi không cầm công cụ vẽ) mở menu như FireAnt: khóa đường dọc của con trỏ tại phiên đó (đường đứng yên qua mọi khung chỉ báo, chú thích ghi số của phiên đó; đổi khung, đổi mã vẫn giữ, sang tab khác thì bỏ), sao chép / cắt hình đang chọn (chuột phải lên hình là chọn hình đó), dán hình, hoàn tác hình vẽ, xóa hình vẽ sau cùng, xóa tất cả hình vẽ (đều có Hoàn tác), đặt lại biểu đồ, quay lại mã trước (như nút Back của trình duyệt), tải lại trang.
- **Gõ mã ngay trên biểu đồ:** bấm vào biểu đồ (hay bất cứ đâu không phải ô nhập) rồi gõ chữ, chữ tự vào ô tìm mã; Enter là sang mã đầu danh sách.
- **Sao chép, cắt, dán hình vẽ:** chọn hình rồi **Ctrl+C** / **Ctrl+X** (hoặc nút Sao chép, Cắt trên thanh sửa hình, hoặc chuột phải), chọn ô biểu đồ cần dán rồi **Ctrl+V**. Hình dán vào đúng ngày, đúng giá của hình gốc, dán được sang ô khác, khung khác, mã khác; mã khác giá lệch thì hình có thể nằm ngoài vùng đang xem. Tải lại trang thì hình đã chép mất.
- Phím: **Delete** xóa hình đang chọn, **Ctrl+Z** hoàn tác, **Esc** hoặc chuột phải để thôi vẽ (Esc lần lượt: thôi vẽ, thu ô đang phóng to, rồi mới thoát toàn màn hình).
- Hình vẽ nhớ theo từng mã ở từng tab, trong trình duyệt này (khóa `stockboard.drawings.v1.<mã>`), máy khác không thấy. Đổi khung thời gian thì hình vẫn ở đúng ngày; xem khung nhỏ chỉ có vài tháng thì điểm nằm trước đó được ước vị trí, độ dốc chỉ gần đúng.
- Số của Fibonacci, quạt Fibonacci, quạt Gann và khung Mua / Bán chỉ hiện khi rê chuột vào hoặc đang chọn hình; ghi chú, số thứ tự sóng, số của vùng giá và khoảng ngày luôn hiện.
- Hình vẽ bằng công cụ **Lãi / lỗ** cũ tự thành Vị thế mua hoặc Vị thế bán theo chỗ đặt chốt lời.
- Chỉ vẽ được trên pane nến, không vẽ được lên pane RSI, MACD.
- Hình nằm theo mức giá đang hiện. Chuyển Điều chỉnh / Gốc, hoặc sau khi cổ phiếu chia cổ tức (giá điều chỉnh quá khứ đổi) thì hình cũ lệch khỏi nến.

Những điểm tài liệu không nói rõ, đang làm như sau:

- **Ichimoku** dịch Senkou tới trước và Chikou lùi lại đúng 26 phiên như tài liệu. Ichimoku mặc định của TradingView dịch 25 phiên (26 − 1); muốn khớp thì đặt hai tham số dịch = 25. Phiên tương lai: khung Ngày bỏ thứ Bảy, Chủ nhật nhưng **không biết ngày lễ**; khung phút/giờ lặp lại các mốc giờ giao dịch của 5 ngày gần nhất; khung giây cách đều một khung.
- **Phần dự phóng của Ichimoku** (không có trong tài liệu gốc): nằm trong chính chỉ báo Ichimoku Trịnh Phát, bật ở nút Dự phóng, cùng bộ số mặc định 9 – 17 – 26 – 26 – 26; 65 – 129 và cùng màu (Tenkan xanh biển, Kijun nâu đỏ, Chikou xanh lá đậm nhất, DG65 vàng, DG129 cam; trước 22/12/2026 là 17 – 26 – 52). **Tầm dự báo mặc định 10 nến** cho mọi đường (chỉnh được tới 26 trong cài đặt; càng xa càng sai). Vẽ thêm **mũi tên giá** (mũi tên trắng: nến thứ N dễ đóng cửa quanh mức nào trong ±3%, đậm là mũi tên chính) và ghi **kịch bản chạm vùng** ở chú thích: giá dễ chạm vùng nào trước, xác suất bao nhiêu, trong khoảng mấy nến. Vùng đích ưu tiên Kijun, khe mây, mây mỏng của 5 khung 1 giờ, 4 giờ, Ngày, Tuần, Tháng, sau đó mới tới dao găm, Senkou B của mây dày, đỉnh đáy cũ, vùng phân phối giá và hai dải Bollinger (20, 2). Khoảng chứa 80% kịch bản mặc định ẩn hình, số vẫn ghi ở ô chú thích. Kèm đường Ichimoku dự phóng (nét đứt, không đầu mũi tên vì chỉ mũi tên giá trắng mới là mũi tên; mọi đường đậm 10 nến đầu, sau đó nhạt), mây dự phóng 10 nến, khả năng xuyên mây và vượt dao găm, mây mỏng, khe mây, vai trò hỗ trợ / kháng cự của dao găm, vùng đỡ / vùng cản và trendline; ẩn từng phần trong tab Hiển thị (trendline tự nối ẩn sẵn). Kijun dự phóng khung Ngày ở nến thứ 10 lệch không quá 1 ATR trong 79% số lần. Kịch bản chính đúng khoảng 55% số lần (khung Tháng 49%, chỉ để tham khảo), và chỉ nói vùng nào bị chạm trước, không nói giá cuối cùng tăng hay giảm. Cách đọc: [Kịch bản giá](docs/ly-thuyet-duong-gia-du-phong.md). Công thức và số đo độ tin cậy: [phụ lục](docs/cong-thuc-chi-bao-ky-thuat.md#phụ-lục-ichimoku-dự-phóng).
- **RMA** (dùng trong RSI, DMI, ATR, SuperTrend) lấy giá trị đầu bằng SMA n phiên đầu, như TradingView.
- **SuperTrend:** phiên đầu tiên có ATR coi là xu hướng giảm (như TradingView).
- **Aroon:** nhiều phiên cùng là đỉnh (đáy) thì lấy phiên gần nhất.
- **VPVR** chỉ tính trên các nến đang hiện trên màn hình, tính lại mỗi khi kéo / thu phóng. Value Area: hai hàng kề bằng nhau thì lấy hàng trên.
- **Correlation** tải thêm lịch sử mã so sánh (mặc định `HOSE:VNINDEX`, đổi trong cài đặt; phải là sàn có lịch sử giá), ghép với nến chính theo phiên.
- **Fibonacci:** tài liệu không nói cách chọn A, B, C nên tự tìm sóng gần nhất trong n phiên (mặc định 120): đáy thấp nhất và đỉnh cao nhất trong khoảng đó, cái nào trước là A, cái sau là B; C là điểm ngược chiều xa nhất sau B. B nằm ở phiên cuối thì chưa có C, chưa vẽ phần mở rộng.

Thêm một chỉ báo mới:

1. Tạo `app/static/js/indicators/<ten>.js`, gọi `Indicators.register({...})` với `name`, `desc` ("Dùng để"), `params` (mặc định, min/max), `plots` (đường, histogram, mây, …; `offset` để dịch tới trước/lùi lại), `pane` (`"price"` hoặc `"own"`) và `compute(candles, params)`. Các trường được mô tả ở đầu `indicators/core.js`; xem `ichimoku.js`, `macd.js` làm mẫu.
2. Thêm thẻ `<script>` vào `templates/symbol.html` (sau `core.js`, trước `chart-indicators.js`). Chỉ báo tự xuất hiện trong hộp tìm.
3. Viết test cho `compute` trong `tests/js/`.

## API nội bộ

| Endpoint | Ví dụ |
|---|---|
| `GET /api/home/<khối>` | số liệu trang chủ: `world`, `market`, `board`, `depth`, `story`, `events` |
| `GET /api/home/chart/<mã>` | `VNINDEX`, `VN30`, `UPCOM`; `?days=1` hoặc `5` |
| `PUT /api/home/events` | lưu lịch sự kiện `{items: [{date, text}]}` |
| `GET /api/moved` | mã đã đổi sàn `{tickers: {"HNX:SHS": "HOSE:SHS"}}` |
| `GET /api/markets` | danh sách thị trường |
| `GET /api/screener` | `?market=vietnam&sort=market_cap&order=desc&page=1&limit=50&q=VN` |
| `GET /api/quotes` | `?symbols=HOSE:VNM,NASDAQ:AAPL` (tối đa 50 mã) |
| `GET /api/symbol/<ticker>` | `/api/symbol/HOSE:FPT` |
| `GET /api/history/<ticker>` | `/api/history/HOSE:VIC?resolution=D` (xem bên dưới) |
| `GET /api/search` | `?q=vnm` |
| `GET /api/stream` | `?symbols=HOSE:FPT,HNX:SHS[&bars=HOSE:FPT@5,HNX:SHS@D]` — Server-Sent Events, giá và nến realtime DNSE (xem bên dưới) |
| `GET /api/realtime` | realtime có bật không, trạng thái kết nối DNSE, các mã đang theo dõi |
| `GET /api/panel/overview/<ticker>` | `/api/panel/overview/HOSE:FPT` — chỉ số cơ bản, sở hữu, cổ tức tiền, khối ngoại, tự doanh và giá trị giao dịch 20 phiên (VNDirect) |
| `GET /api/panel/book/<ticker>` | 3 bước giá mua, bán và khối ngoại trong phiên (ảnh chụp REST của VPS, giữ 3 giây; 503 khi `VPS_ENABLED=0`) |
| `GET /api/panel/trades/<ticker>` | lệnh khớp phiên gần nhất kèm bên chủ động (REST DNSE, hỏi tối đa 3 giây một lần mỗi mã): mua bán chủ động, các mức giá, VWAP, POC, vùng 70% KL, 200 lệnh gần nhất |
| `GET /api/rrg` | `?group=sector` hoặc `?group=stock&sector=Banks,Securities` (một hoặc nhiều ngành), `&tf=D\|W&window=14&tail=10&limit=20` — RRG so với VNINDEX (xem bên dưới) |
| `GET /api/rrg/stream` | cùng tham số `/api/rrg` — Server-Sent Events, đẩy RRG mới mỗi khi có giá VPS mới (tối đa 1 lần/giây) |

`sort` nhận: `symbol`, `price`, `change_pct`, `volume`, `market_cap`.
Lỗi trả về JSON `{"error": "..."}` — 400 (tham số sai), 404 (không có mã), 502 (nguồn dữ liệu lỗi/timeout), 503 (RRG chưa đủ dữ liệu, ví dụ kho nến trống).

### `/api/history/<ticker>`
- `resolution`: `1`, `5`, `15`, `30`, `60` (phút) hoặc `D` (ngày). Không có tuần/tháng. Thêm `1S`, `5S`, `15S`, `30S` (giây, xem "Nến giây" bên dưới).
- `adjust`: `1` (mặc định) = giá điều chỉnh, `0` = giá gốc. Chỉ có hiệu lực với khung `D` của cổ phiếu/ETF.
- `from`, `to` (tùy chọn): unix giây. Bỏ trống thì lấy khoảng mặc định: 1m = 5 ngày, 5m = 30 ngày, 15m = 90 ngày, 30m = 180 ngày, 1h = 3 năm, Ngày = toàn bộ (~từ 2013).
- Trả về `candles: [{time, open, high, low, close, volume}]` tăng dần theo thời gian; `time` là unix giây UTC, giá theo đơn vị đầy đủ (VIC = 237000, cùng đơn vị với TradingView).
- Kèm hai cờ cho biết loại giá **thực sự** được trả về: `adjusted` (giá đã điều chỉnh?) và `adjustable` (người dùng có chuyển đổi được không). Ví dụ yêu cầu `adjust=0` cho khung phút sẽ nhận `adjusted: true, adjustable: false`.
- Chỉ áp dụng cho sàn trong `HISTORY_EXCHANGES` (mặc định HOSE, HNX, UPCOM).

| Trường hợp | `adjusted` | `adjustable` | Nguồn |
|---|---|---|---|
| Khung Ngày, cổ phiếu/ETF | theo `adjust` | `true` | VNDirect finfo |
| Khung phút | `true` | `false` | VNDirect dchart |
| Khung 1 giờ (và 4 giờ gộp từ đó) | `true`, chỉ số `false` | `false` | DNSE (`services.entrade.com.vn`, công khai, không chính thức); lỗi thì lùi về VNDirect. Trường `source` cho biết nguồn thực sự dùng |
| Chỉ số (VN30, VNINDEX...), khung Ngày (Tuần, Tháng gộp từ đó) | `false` | `false` | DNSE (cùng API công khai như khung 1 giờ): giá cao, thấp giống AmiBroker; VN30 có từ 05/2020. VN100 DNSE chỉ từ 27/08/2025 nên phần cũ hơn ghép từ VNDirect. Chỉ số DNSE không có (VNMidcap, VNSmallcap, VNX50, chỉ số ngành HOSE...) lấy VNDirect. Lỗi thì lùi về VNDirect dchart, trường `source` cho biết. Danh sách và tên ở từng nguồn: `app/services/market_index.py` |
| Chỉ số, khung phút | `false` | `false` | VNDirect dchart (VNXALLSHARE, VN50GROWTH không có) |
| Khung giây (cổ phiếu/ETF) | `false` | `false` | DNSE, nhật ký lệnh khớp |

### Giá realtime DNSE (`/api/stream`)

Server giữ **một** kết nối WebSocket tới DNSE (`wss://ws-openapi.dnse.com.vn`, xác thực HMAC-SHA256 bằng `DNSE_API_KEY`/`DNSE_API_SECRET`) dùng chung cho mọi người xem, rồi đẩy giá xuống trình duyệt bằng Server-Sent Events.

- Kết nối chỉ mở khi có người xem đầu tiên, tự kết nối lại khi rớt mạng (chờ 1, 2, 4… tối đa 60 giây), tự đóng khi không còn ai xem quá 2 phút. Mã được đăng ký/hủy theo trang đang mở (bảng giá: các mã của trang hiện tại; chi tiết: mã ở các ô đang hiện, tối đa 4).
- Kênh `tick.G1` (khớp lệnh, bảng lô chẵn) cho giá; kênh `ohlc.<khung>` cho nến của biểu đồ. Khi bắt đầu theo dõi một mã, server gọi REST `/price/<mã>/secdef` (tham chiếu/trần/sàn) và `/price/<mã>/trades/latest` để có giá ngay, không phải chờ lệnh khớp kế tiếp.
- Sự kiện `quote`: `{ticker, symbol, price, change, change_pct, open, high, low, volume, value, ref, ceiling, floor, time}`; giá theo **đồng** (cùng đơn vị TradingView/lịch sử), `time` là unix mili giây. Sự kiện `status`: `{state: idle|connecting|connected|error, error, limited}`.
- Sự kiện `bar` (khi gửi `bars`: danh sách `ticker@khung`, khung là `1|5|15|30|60|D` hoặc khung giây; chỉ ghi khung, ví dụ `bars=5`, thì áp dụng cho mọi mã trong `symbols`; tối đa 5 cặp mã và khung): nến đang `{ticker, symbol, resolution, time, open, high, low, close, volume}`, cùng quy ước `/api/history` (`time` = unix giây UTC đầu nến; nến ngày DNSE đặt 09:00 giờ VN được đưa về 00:00 UTC; chỉ số giữ nguyên điểm). Trang chi tiết dùng nó để thay nến cuối hoặc thêm nến mới khi sang phút/phiên mới, rồi tính lại mọi chỉ báo (vẽ tối đa ~4 lần/giây). Đổi khung thời gian thì đăng ký lại khung mới.
- Dấu hiệu realtime trên biểu đồ nến: chấm nhấp nháy ở giá cuối mỗi lần có lệnh khớp (xanh/đỏ theo hướng giá; tắt nếu hệ điều hành bật "giảm chuyển động"), chú thích ghi "Realtime · khớp hh:mm:ss" và giá C nháy khi đổi.
- **Tự lấp nến thiếu:** biểu đồ tải lại lịch sử khung đang xem (tối đa một lần mỗi 30 giây, giữ nguyên vùng đang xem) khi luồng realtime nối lại sau lúc mất kết nối (rớt mạng, máy ngủ, server khởi động lại), khi quay lại tab sau hơn 1 phút ẩn, hoặc khi nến phút mới cách nến trước hơn một khung (nguồn lịch sử trễ, lỡ mất vài phút). Khối lượng nến ngày giữ số lớn hơn giữa lịch sử (có thỏa thuận) và DNSE (chỉ khớp lệnh).
- Mỗi trình duyệt chỉ nhận giá **mới nhất** của mỗi mã (gộp các lệnh khớp dồn dập), không dồn hàng đợi.
- **Chỉ theo dõi đúng mã đang xem:** DNSE đăng ký theo từng mã (danh sách mã của mỗi kênh), nên trang chi tiết chỉ nhận lệnh khớp và nến của các mã đang hiện trong ô.

#### Nến giây (1s/5s/15s/30s)

DNSE **không có kênh nến giây** (kênh `ohlc` nhỏ nhất là 1 phút), nên app tự gom từng lệnh khớp thành nến:

- **Lịch sử:** `/api/history/<ticker>?resolution=5S` tải nhật ký lệnh khớp lô chẵn của **phiên gần nhất có giao dịch** qua REST `/price/<mã>/trades` (1000 lệnh/trang, lật trang tự động; cả phiên của một mã sôi động ~3 trang, ~0,6 giây) rồi gom theo khung. Lần sau chỉ tải phần còn thiếu (~0,03 giây). Trước giờ mở cửa hoặc cuối tuần thì hiện phiên trước.
- **Realtime:** `/api/stream?...&bars=5S` dùng kênh `tick.G1` (không cần kênh riêng); mỗi lệnh khớp cập nhật nến giây đang chạy. Sự kiện `bar` của nến giây kèm `prev` (nến liền trước, đã đóng) để trình duyệt không lỡ lệnh khớp cuối của nến đó; biểu đồ giữ hàng đợi mọi lần cập nhật nên tab ẩn lâu cũng không mất nến.
- Hai nguồn chồng lấn được ghép bằng tổng khối lượng lũy kế (`totalVolumeTraded` tăng đúng bằng `matchQtty` mỗi lệnh — đã đối chiếu toàn phiên VIC, SHB 14/12/2026: không sót lệnh nào), nên không trùng, không sót; WebSocket rớt mạng thì lần tải sau lấp đúng đoạn thiếu.
- Giá gốc (không điều chỉnh), giờ Việt Nam, **chỉ có nến ở những giây có khớp lệnh** (như nến giây của TradingView). Không có cho chỉ số (chỉ số không có lệnh khớp). Nút 1s/5s/15s/30s chỉ hiện với mã có giá realtime.
- Giao diện đè giá realtime lên dữ liệu TradingView; lần tự làm mới 15 giây sau vẫn giữ giá realtime. Vốn hóa, P/E, EPS, ngành… vẫn từ TradingView.
- Xem nhanh trên terminal, không cần mở web: `flask --app run.py dnse-watch FPT HPG` (Ctrl+C để dừng).

### RRG ngành (`/rrg`, `/api/rrg`)

Trang **RRG ngành** vẽ mỗi nhóm ngành thành một "đuôi" trên mặt phẳng RS-Ratio (ngang) × RS-Momentum (dọc), tâm (100, 100) chia bốn góc: **Dẫn dắt** (mạnh hơn VNINDEX và đang mạnh lên), **Suy yếu**, **Tụt hậu**, **Cải thiện**. Các nhóm thường quay theo chiều kim đồng hồ. Bấm một ngành để xem RRG các cổ phiếu vốn hóa lớn nhất trong ngành; bấm một mã để mở trang chi tiết. Bảng bên dưới có đủ số liệu của biểu đồ.

**Hiển thị:**
- **Màu theo nhóm ngành:** mỗi nhóm ngành một màu cố định (màu đi theo ngành, không đổi khi lọc hay khi thứ hạng đổi). Ở chế độ Cổ phiếu, mỗi mã mang màu ngành của nó; danh sách lọc, bảng và tooltip cùng dùng màu đó. Màu luôn đi kèm tên (nhãn trên biểu đồ, danh sách, bảng): khi hiện nhiều ngành cùng lúc vẫn có vài cặp màu gần nhau, nhất là với người mù màu — rê chuột lên một ngành trong danh sách để làm nổi nó, hoặc bỏ bớt ngành.
- **Danh sách lọc bên phải:** tích chọn nhóm ngành hiện trên biểu đồ và bảng (có "Tất cả" / "Bỏ chọn"); trục tự co theo các ngành đang hiện. Lựa chọn được nhớ trong trình duyệt. Ở chế độ **Cổ phiếu**, danh sách chọn các ngành cần xem cổ phiếu — xem được nhiều ngành cùng lúc để so sánh (mỗi ngành tối đa 40 mã vốn hóa lớn nhất; từ 4 ngành trở lên thì bớt còn ~120 mã chia đều, tối thiểu 5 mã mỗi ngành).
- **Leader, trụ ngành, tỷ trọng, dòng tiền** (chế độ Cổ phiếu): leader (tô tím, tối đa 3 mã mỗi ngành) là mã mạnh nhất ngành: ở góc Dẫn dắt so với VNINDEX, vượt chỉ số ngành trong chu kỳ, đủ thanh khoản và có dòng tiền xác nhận (giá trị khớp phiên tăng nhiều hơn phiên giảm, giá trị khớp cao hơn 20 phiên trước). Trụ ngành (nhãn gạch chân vàng) là các mã vốn hóa lớn nhất, cộng lại chiếm một nửa chỉ số ngành: mã kéo ngành và VNINDEX nhiều nhất. Cột Tỷ trọng: ngành = % vốn hóa các mã trên RRG, mã = % trong chỉ số ngành. Cột Dòng tiền: (giá trị khớp phiên tăng − phiên giảm) / tổng giá trị khớp của chu kỳ, kèm giá trị khớp so với 20 phiên trước; tính trên các phiên đã đóng cửa. Đo trên kho 2024–2026: thêm điều kiện dòng tiền làm leader vượt trung bình ngành 10 phiên sau tốt hơn (+0,29% so với +0,21% ở chu kỳ tuần, +0,57% so với +0,36% ở chu kỳ tháng), nhưng chỉ 44–48% leader thắng ngành, nên leader không phải khuyến nghị mua.
- **Đuôi** (thanh kéo 1–20 điểm) và **Độ dày nét** (1–6 px): chỉ vẽ lại, không tải lại dữ liệu (server luôn gửi 20 điểm). Mỗi điểm gãy trên đuôi là một chấm viền màu nền (đoạn và chấm cũ nhạt dần), chấm lớn là điểm mới nhất; rê chuột lên chấm nào cũng xem được số liệu của phiên/tuần đó.

**Chạy realtime:** trang mở một luồng Server-Sent Events (`/api/rrg/stream`). Server tính lại RRG và đẩy xuống mỗi khi nguồn VPS có giá mới, tối đa 1 lần/giây (mỗi lần tính ~50 ms, kết quả dùng chung cho mọi người xem cùng tham số). Trên biểu đồ, các điểm trượt mượt từ vị trí cũ sang vị trí mới (tắt nếu hệ điều hành bật "giảm chuyển động"); ô RS-Ratio, RS-Momentum, % và giá VNINDEX nháy xanh/đỏ khi đổi. Tab ẩn thì đóng luồng; thị trường im thì server chỉ gửi keep-alive, không tính lại. Mỗi tab RRG đang mở giữ một luồng của server (như `/api/stream`).

- **Công thức** (xấp xỉ JdK; bản gốc không công bố): `rs = 100·giá/VNINDEX`; `RS-Ratio = 100 + (rs − SMA(rs, n)) / STD(rs, n)`; `roc = 100·(ratio/ratio_trước − 1)`; `RS-Momentum = 100 + (roc − SMA(roc, n)) / STD(roc, n)`, STD tổng thể, `n` = tham số "Chu kỳ" (mặc định 14). Khung Tuần lấy phiên cuối mỗi tuần (tuần đang chạy lấy phiên mới nhất).
- **Mã vào RRG**: các mã đầu ngành theo vốn hóa, khoảng 390 mã trong 39 nhóm ngành (đo 23/12/2026). Điều kiện: giá trị giao dịch bình quân 20 phiên ≥ 1/5 `RRG_MIN_VALUE` (mặc định 0,2 tỷ đồng) và vốn hóa ≥ 300 tỷ đồng; mã chưa có số vốn hóa thì cần thanh khoản ≥ `RRG_MIN_VALUE`. Ngành ít mã đạt ngưỡng được bù mã vốn hóa lớn nhất còn lại cho đủ 3 mã; tối đa 500 mã. Vốn hóa còn trống lấp bằng `flask refresh-fundamentals --caps-only`.
- **Chỉ số ngành**: lợi suất ngày bình quân gia quyền theo vốn hóa của các mã trên (mỗi mã tối đa 35%, mã thiếu số vốn hóa lấy trung vị của ngành), nối từ 100. Nhóm ngành theo kiểu công ty chứng khoán (`services/groups.py`). Ngành có dưới 2 mã bị bỏ qua.
- **Dữ liệu**: nến ngày cổ phiếu từ kho `candles` (nạp bằng `flask refresh-candles`); VNINDEX từ lịch sử VNDirect. Phiên hiện tại dùng giá realtime VPS cho cả cổ phiếu và VNINDEX; % phiên tính theo giá tham chiếu của VPS như bảng giá (đúng cả ngày giao dịch không hưởng quyền), cột % tô màu trần tím, sàn xanh lơ, tham chiếu vàng. Không có giá realtime (VPS tắt, chưa kết nối) thì RRG dừng ở phiên cuối của kho nến, không ghép giá cổ phiếu cũ với VNINDEX mới. Nếu kho nến thiếu phiên trước phiên hiện tại, trang cảnh báo kèm số phiên thiếu.
- **Kết nối VPS** (`services/vps.py`): `wss://bgdatafeed.vps.com.vn` (Socket.IO / Engine.IO v4) là API **nội bộ** của bảng giá VPS, không công bố, và VPS chặn theo IP (khoảng 5–10 kết nối, hoặc kết nối lại dồn dập → HTTP 429/timeout trong 5–15 phút). App vì vậy:
  - chỉ mở **một** kết nối cho cả server, và chỉ khi có người mở RRG;
  - đăng ký mã bằng `regs` theo cụm 300 mã, cách nhau 0,4 giây, chỉ lúc vừa kết nối;
  - chờ 3 → 6 → 15 → 30 → 60 giây giữa các lần kết nối lại (chỉ reset khi kết nối đã sống ≥ 60 giây). Bị từ chối 429/403 thì chờ hẳn 10 phút;
  - lấy ảnh chụp REST (`/getliststockdata`, 100 mã/lần) tối đa 5 phút một lần, để có giá ngay cả giờ nghỉ trưa hay sau phiên;
  - tự đóng khi không ai xem RRG quá 15 phút.
  
  Giá VPS theo nghìn đồng, app quy đổi về đồng. Đặt `VPS_ENABLED=0` để tắt hẳn (RRG chỉ dùng kho nến).

## Cấu hình (`.env`)

### Chọn cơ sở dữ liệu (MySQL ↔ SQLite)

Đặt `DB_BACKEND` trong `.env`:

| `DB_BACKEND` | Dùng DB |
|---|---|
| `mysql` | `DATABASE_URL` (bắt buộc, phải là MySQL). Thiếu, sai hoặc không kết nối được thì app báo lỗi và dừng, **không** tự lùi về SQLite. |
| `sqlite` | File `SQLITE_PATH` (mặc định `instance/stockboard.db`; đường dẫn tương đối tính từ thư mục dự án). Bỏ qua `DATABASE_URL`. |
| để trống | Cách cũ: có `DATABASE_URL` thì dùng, không thì SQLite. |

- Đổi tạm cho một lần chạy, không sửa `.env` (biến đặt trong shell được ưu tiên hơn `.env`): `$env:DB_BACKEND='sqlite'; python run.py`. Bỏ đặt: `Remove-Item Env:DB_BACKEND`.
- Xem đang dùng DB nào, migration nào, bao nhiêu dòng mỗi bảng: `flask --app run.py db-info`. `python run.py` cũng in dòng ` * DB: ...` (đã che mật khẩu) khi khởi động.
- Hai DB **không** tự đồng bộ dữ liệu. Lần đầu dùng một DB (hoặc sau khi có migration mới) chạy `flask --app run.py db upgrade`, rồi nạp dữ liệu bằng `flask refresh-universe`, `flask refresh-candles`...

### Các biến khác

Xem [.env.example](.env.example): `DNSE_API_KEY`, `DNSE_API_SECRET` (bật giá realtime), `DNSE_WS_URL`, `DNSE_REST_URL`, `DNSE_MAX_SYMBOLS`, `REALTIME_EXCHANGES`, `VPS_ENABLED`, `RRG_EXCHANGES`, `RRG_MIN_VALUE`, `DEFAULT_MARKET`, `CACHE_TTL`, `REFRESH_INTERVAL`, `REQUEST_TIMEOUT`, `HISTORY_EXCHANGES`, `HISTORY_CACHE_TTL`, `WIDGET_UNSUPPORTED_EXCHANGES`, `SECRET_KEY`, `PORT`...

## Lưu ý quan trọng

- Giá hiện tại lấy từ endpoint **không chính thức** của TradingView (`scanner.tradingview.com`, `symbol-search.tradingview.com`). TradingView có thể đổi hoặc chặn bất kỳ lúc nào; mọi chỗ gọi nằm trong một file nên dễ sửa. Dữ liệu **chậm khoảng 15 phút** với hầu hết các sàn (HOSE/HNX/UPCOM, NASDAQ, NYSE...). Việc dùng cho mục đích thương mại cần xem điều khoản của TradingView.
- **Lịch sử giá** lấy từ hai API công khai của VNDirect (`api-finfo.vndirect.com.vn` cho khung Ngày, `dchart-api.vndirect.com.vn` cho khung phút; khung 1 giờ và nến ngày của chỉ số lấy từ DNSE), đều **không chính thức** và chưa kiểm tra điều khoản sử dụng — cân nhắc trước khi dùng thương mại. Điểm cần biết:
  - **Giá điều chỉnh và giá gốc.** Khung Ngày có nút chuyển. *Điều chỉnh* (mặc định) đã trừ các đợt thưởng/chia tách/cổ tức bằng cổ phiếu nên liền mạch qua các đợt đó, nhưng giá quá khứ thấp hơn giá giao dịch thực tế (SAM 02/01/2013: gốc 7.600, điều chỉnh 2.959). *Gốc* khớp bảng giá/sao kê nhưng có khoảng nhảy giá vào ngày không hưởng quyền, làm SMA/RSI méo. Khung phút/giờ chỉ có giá điều chỉnh.
  - **Không khớp TradingView.** TradingView dùng hệ số điều chỉnh riêng (không công bố), nên giá quá khứ của cùng một mã có thể lệch ~vài–chục % so với biểu đồ trên TradingView, và hiện tại vẫn khớp. Đây là khác biệt về phương pháp, không phải lỗi dữ liệu.
  - **Khối lượng khung Ngày** = khớp lệnh + thỏa thuận (cùng cách tính với ô "Khối lượng" ở đầu trang). Ở chế độ giá điều chỉnh, khối lượng được nhân theo hệ số `close/adClose` của ngày đó; khung phút/giờ chỉ gồm khớp lệnh và không điều chỉnh.
  - Nguồn trả giá cổ phiếu/ETF theo nghìn đồng, chỉ số giữ nguyên; server tự quy đổi dựa trên loại mã (`type` từ TradingView).
  - Nến phút/giờ là UTC; giao diện cộng 7 giờ để hiển thị giờ Việt Nam.
  - Mỗi lần mở trang/đổi khung/đổi loại giá là một lần gọi nguồn ngoài (có cache `HISTORY_CACHE_TTL`, mặc định 60 giây). finfo (khung Ngày) ổn định, thường dưới 2 giây. **dchart đôi lúc chậm 10–25 giây hoặc timeout** (đã gặp khi kiểm thử); khi đó giao diện hiện thông báo lỗi và bạn bấm lại khung để thử lại.
  - Nếu finfo lỗi, giá điều chỉnh khung Ngày tự lùi về dchart (khi đó khối lượng không nhân hệ số và không chuyển sang giá gốc được).
- Biểu đồ nhúng của TradingView không hiển thị được sàn **HOSE** ("Mã giao dịch này chỉ có trên TradingView", rồi tự đổi sang Apple) — vì vậy mã Việt Nam dùng biểu đồ lịch sử ở trên. Nếu bạn tắt `HISTORY_EXCHANGES`, HOSE sẽ hiện nút mở biểu đồ trên TradingView. Các sàn ngoài Việt Nam chưa kiểm tra; nếu gặp lỗi tương tự, thêm sàn đó vào `WIDGET_UNSUPPORTED_EXCHANGES`.
- **Giá realtime DNSE** dùng API chính thức (DNSE OpenAPI) với key của bạn. Điểm cần biết:
  - Đơn vị gốc của DNSE (đã đối chiếu dữ liệu thật 14/12/2026): giá theo **nghìn đồng**, khối lượng theo **lô 10 cổ phiếu**, giá trị theo **tỷ đồng**; server quy đổi hết về đồng/cổ phiếu.
  - DNSE giới hạn **100 subscription** mỗi kết nối và 100 tin/giây. Quá 100 mã cùng lúc thì các mã thêm sau không có realtime (huy hiệu "Realtime" ghi chú điều này). Chỉnh bằng `DNSE_MAX_SYMBOLS`.
  - Thay đổi (+/−, %) tính theo giá tham chiếu của DNSE. Buổi tối (~20h45) DNSE đã công bố tham chiếu cho phiên **sau**, lúc đó giao diện giữ số thay đổi của TradingView.
  - Khối lượng realtime là **khớp lệnh lô chẵn** (không gồm thỏa thuận), có thể thấp hơn ô khối lượng của TradingView.
  - Giữ bí mật `DNSE_API_SECRET` (chỉ nằm trong `.env`, không commit; code không ghi key/secret ra log). Dữ liệu giá realtime của sở có bản quyền: dùng cá nhân/nội bộ; công khai lại cần xem điều khoản DNSE.
  - Mỗi tab đang mở giữ một kết nối SSE (một luồng của server). Server phát triển (`python run.py`) chạy đa luồng nên không sao; khi triển khai bằng gunicorn hãy dùng worker có luồng (`--threads`) hoặc gevent, nếu không mỗi tab sẽ chiếm trọn một worker.
- **Giá VPS cho RRG** dùng API nội bộ của bảng giá VPS, **không chính thức**, có thể đổi hoặc chặn bất cứ lúc nào. Đừng chạy nhiều tiến trình app (nhiều worker gunicorn, nhiều máy sau cùng một IP) cùng bật `VPS_ENABLED`: mỗi tiến trình mở một kết nối riêng và cộng dồn vào giới hạn theo IP. Khi triển khai nhiều worker, chỉ bật ở một nơi hoặc tắt hẳn.
- `python run.py` dùng server phát triển của Flask. Khi triển khai thật, dùng WSGI server (ví dụ `waitress-serve --call app:create_app` trên Windows, `gunicorn "app:create_app()"` trên Linux).

## Ghi nhận

Biểu đồ lịch sử dùng [TradingView Lightweight Charts™](https://www.tradingview.com/lightweight-charts/) (Apache-2.0, bản 5.3.0 đặt trong `app/static/vendor/`); logo TradingView hiển thị trên biểu đồ là yêu cầu ghi nguồn của giấy phép, đừng tắt.
