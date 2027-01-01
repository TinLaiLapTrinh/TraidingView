# Giao diện: trang, biểu đồ, chỉ báo

JavaScript thuần chạy thẳng trên trình duyệt: không module ES, không TypeScript, không bundler. Mỗi file bọc trong một hàm tự gọi `(function () { ... })();`.

## Thứ tự nạp

`base.html` nạp `common.js` rồi `realtime.js` cho mọi trang, sau đó tới khối `scripts` của trang. Cấu hình từ server đi qua `window.APP` và `window.REALTIME`, luôn dùng `| tojson`.

Trang chi tiết: `vendor` → `indicators/core.js` → các chỉ báo → `indicators/groups.js` → `chart-tabs.js` → `chart-indicators.js` → `chart-drawings.js` → `chart-cell.js` → `chart-layout.js` → `chart-groups.js` → `history-chart.js` → `symbol.js`. Thứ tự thẻ `<script>` của chỉ báo cũng là thứ tự trong hộp tìm. `ichimoku-forecast.js` phải đứng sau `ichimoku.js`.

## Dùng lại hàm có sẵn

| Cần | Dùng | Ở |
|---|---|---|
| Chèn dữ liệu vào `innerHTML` | `esc()` | `common.js` |
| Gọi API | `api("screener", {...})`, lỗi ném ra kèm `err.status` | `common.js` |
| Định dạng số | `fmt.price`, `fmt.signed`, `fmt.pct`, `fmt.num`, `fmt.compact` | `common.js` |
| Ô nhập số (giá, khối lượng, tiền) | `<input type="text" data-num>` (`data-num="int"` nếu số nguyên), đặt sẵn bằng `vnNum.input(v)`, đọc bằng `vnNum.parse(text)`: tự chèn dấu chấm ngăn nghìn khi gõ, dấu phẩy thập phân. Không dùng `Number(input.value)` ("1.000" thành 1) | `common.js` |
| Màu tăng/giảm | `changeClass(v)`; có trần/sàn thì `Realtime.colorClass(q)` | `common.js`, `realtime.js` |
| Kiểm tra số | `isNum(v)` | `common.js` |
| Báo lỗi trên trang | `showError(msg)`, cần phần tử `#error` | `common.js` |
| Chờ người dùng gõ xong | `debounce(fn, ms)` | `common.js` |
| Giá realtime | `Realtime.watch`, `onQuote`, `overlay` | `realtime.js` |

`filter.js` còn bản `esc` và định dạng riêng, đừng chép theo. Bản `esc` đó thiếu dấu nháy đơn.

Mọi chuỗi từ API (tên công ty, mã, nhóm ngành) phải qua `esc()` trước khi vào `innerHTML`; mã đưa vào đường dẫn phải qua `encodeURIComponent()`.

## Mẫu đã dùng trong repo

- **Bỏ phản hồi cũ:** `const mine = ++seq;` trước khi gọi, sau `await` kiểm tra `if (mine !== seq) return;`.
- **Trạng thái trang nằm trên URL** (bộ lọc, chu kỳ, ngành), sở thích cá nhân nằm trong localStorage.
- **localStorage** đặt khóa `stockboard.<tên>`, luôn bọc `try/catch`, kiểm tra lại giá trị đọc ra. Đổi cấu trúc chỉ báo đã lưu thì tăng số phiên bản của `STORAGE_KEY`; việc này xóa lựa chọn của người dùng, nên cố gắng đọc được dữ liệu cũ trước.
- **Tự làm mới** chỉ khi tab đang hiện: `if (!document.hidden)`.
- **Giá TradingView chậm hơn DNSE:** khi vẽ lại bằng dữ liệu TradingView, đè giá realtime lên bằng `Realtime.overlay(row)`, nếu không giá sẽ nhảy lùi.
- **Múi giờ:** nến ngày hiển thị với `timeZone: "UTC"`; giờ khớp lệnh với `"Asia/Ho_Chi_Minh"`.
- **File tĩnh luôn qua `url_for('static', ...)`:** `app/__init__.py` tự gắn `?v=<giờ sửa file>`, nên sửa JS/CSS xong trình duyệt tải bản mới, không trộn file cũ với file mới. Đừng viết tay `/static/...`.
- **Đặt khung nhìn biểu đồ khi đã có bề rộng:** trang mở ở tab nền có `timeScale().width()` bằng 0; `showView()` của `chart-cell.js` chờ `subscribeSizeChange` rồi mới đặt, nếu không cả lịch sử bị dồn lại.
- **`chart.priceScale("right").applyOptions(...)` ghi cả vào cài đặt chung của biểu đồ**, và pane tạo sau đó lấy theo cài đặt chung. Vì vậy nút Tự động (`autoScale: false` ở pane giá) từng làm pane chỉ báo mới trống. `attach()` trong `chart-indicators.js` bật lại `autoScale` cho pane mới. Đặt tùy chọn thang giá khác thì nhớ chỗ này.
- **Một chỉ báo lỗi không kéo theo chỉ báo khác:** `Instance.recompute` (`chart-indicators.js`) bắt lỗi từng chỉ báo, ghi `console.error` và hiện "lỗi khi tính" ở chú thích; trước đây một chỉ báo ném lỗi làm các pane sau trống đường.

## Trợ lý AI

Mục thứ 4 "Trợ lý AI" của thanh bên phải trang biểu đồ (`assistant.js`, phần thuần ở `assistant-core.js`; nút do `symbol.html` dựng khi trợ lý bật). Khung chat do `assistant.js` dựng một lần, gắn vào `#side-panel` cạnh `.sp-body`; mở, đóng qua `window.SidePanel` và sự kiện `sidepanel` của `stock-panel.js`. Trang không có thanh đó (widget TradingView) thì vẫn là nút tròn góc trái dưới. Ngữ cảnh lấy từ ô đang chọn qua `window.ChartPage.active` (nến của ô: `cell.candles`), chỉ báo tính lại bằng chính `Indicators` với tham số mặc định. Nút cách đáy 72px để không che logo TradingView. Câu trả lời chạy nền trên server: tin chưa xong nằm ở localStorage `stockboard.assistant.pending`, mở trang lần sau thì hỏi lại và báo. Chữ của mô hình chỉ vào trang qua `AssistantCore.markdown` (đã thoát HTML).

Chat tự do (từ 28/12/2026): ô nhập mở ngay cả khi chưa có chat. Câu đầu tiên gõ vào sẽ tạo chat mới kèm số liệu biểu đồ: `startChat(câu)`, gửi `POST /api/assistant/chats` với `content`. Nút "Phân tích <mã>" là `startChat(null)`. Ở server, `first_prompt` xem câu đầu: khớp `ANALYSIS_RE` (dạng "Phân tích FPT khung Ngày") thì đòi bản phân tích đủ cấu trúc (`FIRST_REQUEST`), câu khác thì chỉ trả lời đúng câu hỏi (`FREE_REQUEST`). Câu hỏi tiếp theo dựng lại tin đầu từ câu đã lưu, nên chat tự do không biến thành bản phân tích dài.

## Thêm một trang

1. Route trong `routes/pages.py`, template kế thừa `base.html`.
2. Thêm mục vào danh mục bên trái trong `base.html` bằng macro `nav_item(endpoint, tên, biểu tượng)` (biểu tượng là nội dung SVG 24×24 vẽ nét), đặt trên `.side-nav-account`; macro tự so `request.endpoint` để tô mục đang mở. Bình thường chỉ hiện cột biểu tượng (cả trên điện thoại) nên mục nào cũng phải có biểu tượng; tên hiện khi bấm nút tròn trên mép phải cột hoặc khi rê chuột vào biểu tượng.
3. Thêm mục `page.*` (và mục `api.*` cho API của trang, ghi vào `needs`) trong `CATALOG` của `services/permissions.py`. Khi bật đăng nhập, `nav_item` chỉ hiện mục với người được cấp; route không thuộc mục nào thì client bị 403.
4. File JavaScript riêng, nạp trong khối `scripts`. Khóa localStorage đặt tên `stockboard.*` là tự lưu theo tài khoản (`js/settings-sync.js`).
5. Test trang trả về 200 trong `tests/test_api.py`; `tests/test_auth.py` kiểm route đã có mục quyền.

## CSS

Một file `style.css`, chia phần bằng chú thích `/* ---------- Tên ---------- */`. Có hai giao diện: tối (`:root`) và sáng (`[data-theme="light"]`), đổi bằng nút gạt trên thanh trên cùng (từ 24/12/2026).

- Dùng biến màu ở `:root` (`--bg`, `--panel`, `--border`, `--text`, `--muted`, `--accent`, `--up`, `--down`, `--flat`, `--ceil`, `--floor`, `--shadow`, `--overlay`, `--pressed`...), không viết mã màu mới nếu đã có biến tương ứng. Thêm biến mới thì khai báo ở cả hai khối, và nếu nằm trong phần CSS trang backtest chép (thanh vẽ, bảng chia khung) thì thêm vào `:root` của `mo_phong_backtest.py` (có test kiểm tra).
- Màu vẽ bằng canvas, JavaScript: nền biểu đồ lấy từ `Theme.chart` (`common.js`), màu của chỉ báo đi qua `ink()` (`chart-indicators.js`): khi nền sáng, trắng và xám nhạt đổi sang màu chữ, màu quá sáng (vàng, xanh lá nhạt) tối dần tới khi nổi trên nền trắng 3:1, giữ sắc. Màu mặc định của chỉ báo vẫn chọn cho nền tối. `Theme` khai báo bằng `const` nên không có trên `window`: đọc bằng `typeof Theme !== "undefined" && Theme.light`. Đổi giao diện bắn sự kiện `themechange` trên `window`.
- Quy ước bảng giá Việt Nam: tăng xanh, giảm đỏ, đứng giá vàng, trần tím, sàn xanh lơ.
- Không chỉ dùng màu để truyền thông tin, luôn kèm chữ hoặc dấu.
- Cột số dùng lớp `num` (căn phải, chữ số đều nhau).
- Tôn trọng `prefers-reduced-motion`, kiểm tra màn hẹp.
- Giao diện tím đen (28/12/2026): khung (thẻ, bảng, bộ lọc) viền `--frame`, rê chuột `--frame-hover`; phần tử trong khung nền `--panel-2`. Nền nhấn trong suốt viết `rgba(var(--accent-rgb), .2)`. Màu chính `--accent` là tím đậm (nền nút, viền, vạch); chữ màu nhấn dùng `--accent-text` (nền tối là tím sáng hơn cho đủ tương phản). Hiệu ứng, khung xương lúc tải ở phần "Giao diện tím đen" cuối `style.css`; macro khung xương ở `templates/_skeleton.html`. `Theme.chart` (`common.js`) đọc `--panel`, `--chart-grid`, `--border`, `--text`, `--legend-bg`: các biến này phải là mã màu thuần (`#rrggbb`, `rgba()`), không lồng `var()`.
- Không đặt `transform`, `filter`, `backdrop-filter`, `contain` lâu dài lên khung chứa phần tử `position: fixed` (chú thích `.hm-tip` trang chủ, phần nổi trên biểu đồ, nhãn nổi tên mục trong `.side-nav .tab`): phần tử đó sẽ bám theo khung thay vì màn hình, và bị khung cắt.

## Thêm một chỉ báo

1. Viết công thức vào `docs/cong-thuc-chi-bao-ky-thuat.md`, gồm tham số mặc định và cách khởi tạo.
2. Tạo `static/js/indicators/<id>.js`. Mẫu đơn giản: `ma.js` (vẽ trên giá), `rsi.js` (pane riêng). Có mây và dịch phiên: `ichimoku.js`. Có hình vẽ tự do: `ichimoku-forecast.js`. Danh sách trường đầy đủ ở đầu `core.js`.
3. Thêm thẻ `<script>` vào `templates/symbol.html`, sau `core.js`, trước `chart-indicators.js`.
4. Thêm tên file vào mảng `ALL` trong `tests/js/indicators.test.js` rồi viết test, có ít nhất một giá trị tính tay.
5. Thêm mục `show.<id>` trong `services/permissions.py`.

Chỉ báo nhỏ cùng họ thì thêm vào file họ sẵn có (`trung-binh.js`, `kenh-gia.js`, `dao-dong.js`, `bien-dong.js`, `dong-tien.js`, mảng `FAMILIES` của test), khỏi tạo file mới. Id chỉ gồm chữ thường và gạch nối (test quyền đọc theo mẫu đó).

Hộp ƒx và bảng ⚙ (người dùng chốt 01/01/2027): hộp ƒx không hiện câu giải thích, dòng nền xen kẽ có kẻ mờ; `desc` chỉ hiện khi rê chuột. Bảng ⚙ có tiêu đề, tab Thông số (trái: tên mục, phải: màu và ô nhập; đường trùng khóa với tham số thì chung dòng) và tab Chức năng (ẩn hiện, vị trí).

Không cần sửa `history-chart.js`. Chỉ sửa `defaults` ở đó nếu muốn chỉ báo hiện sẵn cho người dùng mới.

Khung chuẩn:

```js
/* Tên chỉ báo (tham số)
 * Dùng để: ...
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#muc
 */

(function (I) {
  "use strict";

  I.register({
    id: "xyz", name: "Tên đầy đủ", short: "XYZ",
    desc: "dùng để làm gì.",
    keywords: "tu khoa khong dau",
    pane: "own",                 // "price" = vẽ theo mức giá
    params: [{ key: "period", short: "n", label: "Số phiên (n)", type: "int", default: 14, min: 2, max: 500 }],
    plots: [{ key: "xyz", label: "XYZ", color: "#ab47bc" }],
    label: (p) => `XYZ ${p.period}`,
    compute: (candles, p) => ({ xyz: I.TA.sma(candles.map((c) => c.close), p.period) }),
  });
})(globalThis.Indicators);
```

Quy tắc của `compute`:

- Hàm thuần: không DOM, không gọi mạng, không phụ thuộc biểu đồ. File phải chạy được trong Node để test.
- Trả mảng dài bằng `candles`, ô chưa đủ dữ liệu là `null`.
- Giá trị đặt tại đúng phiên tính ra nó. Muốn vẽ dịch tới hoặc lùi thì khai báo `offset`, không tự dịch mảng.
- Dùng lại `TA` (`sma`, `ema`, `rma`, `wma`, `rsi`, ...) thay vì viết lại.
- "n phiên gần nhất" luôn tính cả phiên hiện tại.
- Phải nhanh: hàm chạy lại mỗi khi nến cuối đổi, tối đa khoảng 4 lần mỗi giây trên vài nghìn nến.

Khác biệt có chủ ý, đừng "sửa" cho giống TradingView: Ichimoku Trịnh Phát dùng 9, 17, 26 và dịch đúng 26 phiên, kèm hai đường "dao găm" 65 và 129; Bollinger chia cho n.

## Biểu đồ lịch sử

- Dùng Lightweight Charts v5 (`chart.addSeries(LW.LineSeries, ...)`). API v4 như `addLineSeries` không còn.
- Không đặt `localization.priceFormatter`: nó đè định dạng riêng của mọi series. Đặt `priceFormat` trên từng series.
- Khung Tuần, Tháng server không có: gộp từ nến ngày bằng `TA.group`. Nến realtime ghép vào nến ngày trước rồi mới gộp.
- `time` của nến phút/giờ/giây được cộng 7 giờ khi đưa vào biểu đồ. Dùng `timeOf(c)`, không dùng thẳng `c.time`.
- Phiên tương lai cho mây Ichimoku bỏ thứ Bảy, Chủ nhật nhưng không biết ngày lễ.
- Logo TradingView trên biểu đồ là yêu cầu của giấy phép, giữ nguyên.
- Nhóm chỉ báo: người dùng thêm, bỏ được mục của nhóm, lưu chung cho mọi biểu đồ ở `stockboard.indicatorGroups` (`indicators/groups.js`). Đọc mục và nhóm qua `IndicatorGroups.item()`, `groupOf()`, `itemsOf()`; `ITEMS`, `GROUPS` chỉ là bản gốc (trang backtest dùng bản này). Mỗi biểu đồ ghi `members` (danh sách nhóm lúc lưu) để lần mở sau thêm, gỡ phần nhóm đã đổi (`syncMembers` trong `chart-indicators.js`); danh sách đổi thì có sự kiện `indicatorgroups` trên window.
