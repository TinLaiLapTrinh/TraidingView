# Bản đồ frontend

Đường dẫn: template ở `app/templates/`, JS ở `app/static/js/`, CSS ở `app/static/css/style.css`.

## Trang

| URL | Template | JS | API |
|---|---|---|---|
| `/bang-gia` | `index.html` | `board-core.js`, `board.js` (Việt Nam); `screener.js` (`?market=america`...) | `/api/board*`, `/api/stream`; `/api/markets`, `/api/screener` |
| `/nhom-nganh` | `groups.html` | `groups.js` (hai tab: Phân nhóm, Biểu đồ nhỏ) | `/api/groups/board`, `/api/groups/charts` |
| `/filter` | `filter.html` | `filter.js` | `/api/filter/catalog`, `/api/filter/run`, `/api/filters/saved` |
| `/rrg` | `rrg.html` | `rrg.js` | `/api/rrg/stream`, `/api/rrg` (dự phòng) |
| `/tin-tuc` | `news.html` | `news-core.js`, `news.js` | `/api/news`, `APP.pageSize` tin mỗi trang (`news.PAGE_SIZE`), thanh số trang dựng bằng `NewsCore.pageList`; lọc mã cổ phiếu (ô `#nw-symbol`, gửi `symbol`: tin theo mã như mục Tin tức trang biểu đồ; nhóm nguồn VNDirect `#nw-filing` trong ô Nguồn chỉ bật khi có mã), nguồn (ô chọn), nhóm ngành (ô gõ có danh sách), chữ, trang trên URL (`?ma`, `?nguon`, `?nhom`, `?q`, `?trang`); trang 1 tự làm mới theo `APP.refreshInterval`; mục "Tin tức" ở cuối danh mục thanh bên trái, dưới "Quản lý danh mục" (đáy thanh là `.side-nav-account`: ô tài khoản) |
| `/symbol/<ticker>` | `symbol.html` | `symbol.js`, `history-chart.js`, `chart-cell.js`, `chart-layout.js`, `chart-tabs.js`, `chart-indicators.js`, `chart-drawings.js`, `indicators/*.js` | `/api/symbol`, `/api/history`, `/api/stream` |
| `/dang-nhap`, `/dang-ky` | `login.html` (đứng riêng, không kế thừa `base.html`; `mode` login/register) | `auth.js`, `css/auth.css` | `/api/auth/login`, `/api/auth/register`, nút Google → `/auth/google` (chỉ hiện khi có `GOOGLE_CLIENT_ID`) |
| `/quan-tri` (chỉ admin) | `admin.html` | `admin.js`, `css/admin.css`. Ba tab, tab đang mở nhớ trên `#hash` (`#tai-khoan`, `#chuc-nang`, `#token-ai`). **Tài khoản**: tải cả danh sách một lần rồi lọc trạng thái (mặc định Chờ duyệt nếu có), tìm không dấu ngay trên trình duyệt; dòng chờ duyệt có Duyệt nhanh (cấp mục "cấp sẵn khi duyệt") và Từ chối (hộp `<dialog>` hỏi lý do). Bấm dòng mở bảng chi tiết (cạnh danh sách từ 1100 px, hẹp hơn thì bên dưới): ô tích quyền là bản nháp `st.draft` (tích trang thì tự tích nhóm API trang đó cần; tài khoản chờ duyệt, bị từ chối bắt đầu từ mục cấp sẵn, nút Duyệt cấp đúng các ô đang tích; tài khoản đang dùng: Lưu gửi cả danh sách), khóa, mở khóa, vai trò, hạn mức token, ghi chú, phiên đăng nhập, token 7 ngày, xóa cài đặt, xóa tài khoản. Danh sách bỏ bớt cột theo bề rộng của chính nó (container query). **Chức năng & quyền**: công tắc chung và "cấp sẵn khi duyệt" từng mục, gửi ngay khi gạt (tắt nhóm lõi thì hỏi lại). **Token AI**: 7, 30, 90 ngày | `/api/admin/users`, `/api/admin/users/<id>` (+ `approve`, `deny`, `disable`, `permissions`, `logout`, `settings`), `/api/admin/catalog`, `/api/admin/usage` |
| `/api/docs` (chỉ admin; link "Tài liệu API" trên trang Quản trị) | `swagger.html` | Swagger UI từ jsDelivr (khóa phiên bản bằng SRI); không tải được thì hiện link `/api/openapi.json` | `/api/openapi.json`, `/api/admin/*` |

Client mở trang chưa được cấp thì thấy `forbidden.html` (403, kế thừa `base.html`).

`base.html`: thanh trên, ô tìm mã, danh mục bên trái (macro `nav_item`: biểu tượng SVG + tên; luôn là cột biểu tượng, rê chuột vào một biểu tượng thì tên nổi cạnh cột; nút tròn nhỏ `#nav-toggle` trên mép phải cột (thẻ ngay sau `<nav>`) mở, thu cột kèm tên, không mở khi rê chuột; nút `#nav-hide` bên dưới ẩn hẳn cột ở mọi trang (lớp `nav-off` trên `<html>`, `--rail-w: 0px`, nhớ ở `stockboard.nav`), `initSideNav` trong `common.js`; không còn nút ba gạch trên thanh trên), nạp `common.js` và `realtime.js` cho mọi trang. Khi bật đăng nhập: mục menu chỉ hiện nếu `nav_allowed(endpoint)`; `.side-nav-account` ở đáy thanh có mục Quản trị (admin; số tài khoản chờ duyệt `#admin-badge` từ `pending_users`, `admin.js` cập nhật khi duyệt), tên + vai trò (`.nav-user`), nút `#nav-logout`; `<script id="sb-boot">` (JSON: user, quyền, bản cài đặt khi cần) và `settings-sync.js` nạp trong `<head>` trước script theme, để cài đặt của tài khoản có trước khi trang đọc localStorage; `signal-core.js`, `signal-watch.js` chỉ nạp khi được dùng trang Tín hiệu.
`_skeleton.html`: macro khung xương lúc tải (`rows`, `line_rows`, `cards`, `news`) đặt sẵn trong bảng, lưới, danh sách; JS của trang thay cả vùng bằng số thật như cũ, không cần sửa JS.

## File dùng chung

- `common.js`: `esc`, `isNum`, `fmt` (`price`, `signed`, `pct`, `num`, `compact`), `changeClass`, `api`, `showError`, `debounce`, và ô tìm mã toàn cục (Enter bấm vào kết quả đầu của đúng từ khóa vừa gõ).
- `realtime.js`: đối tượng `Realtime` giữ một `EventSource` tới `/api/stream`. Bảng giá gọi `watch` kèm `delay` 1,5 giây (`REALTIME_DELAY` trong `screener.js`): bấm liên tục chỉ mở lại luồng một lần.
  - `watch`, `setBars`, `onQuote`, `onBar`, `onStatus`, `get`, `overlay`, `colorClass`, `supports`.
  - `setBars` nhận danh sách `[ticker, khung]` của mọi ô. Đổi danh sách mã hoặc nến là mở lại luồng; nhiều lần đổi trong một lượt chỉ mở lại một lần (`schedule`).
  - `flashCell` làm nháy ô khi giá đổi.
- `settings-sync.js` (chỉ khi bật đăng nhập): đọc `#sb-boot` → `window.STOCKBOARD_USER`; cài đặt giao diện (mọi khóa `stockboard.*` của localStorage: tab, hình vẽ, chỉ báo, theme...) theo tài khoản. Server chỉ nhúng bản cài đặt khi cookie `sb_sync` lệch phiên bản; khi đó máy đã đánh dấu cùng tài khoản thì thay bằng bản server, tài khoản khác thì xóa bản cũ rồi nạp, máy chưa đánh dấu thì gộp và gửi lên khóa chỉ máy này có. Vá `Storage.prototype.setItem`/`removeItem` để gửi thay đổi (`PUT /api/me/settings`, gom 800 ms, gửi nốt khi rời trang); đánh dấu máy ở khóa `sb.sync` {uid, version}. Nút `#nav-logout`: gửi nốt, đăng xuất, xóa `stockboard.*` trên máy. `window.SettingsSync`.
- `auth.js`: gửi form đăng nhập, đăng ký dạng JSON, hiện lỗi tiếng Việt.

## Từng trang

- `board.js` (phần thuần ở `board-core.js`): bảng điện Việt Nam từ 01/01/2027. Trang cao đúng bằng màn hình, không chân trang: `fit` đo chữ dài nhất mỗi cột rồi `BoardCore.fitColumns` chọn cỡ chữ 13 → 11, vẫn chật thì bỏ cột theo `DROP` (tắt được trong ⚙); `layout` hiện khối Top (`/api/board/top`) khi bảng ngắn. `COLUMNS` khai báo cột; chỉ vẽ dòng đang thấy, giữ `<tr>` theo mã nên chỉ ô đổi số bị sửa và nháy; bảng đang xem, sắp xếp, lọc nằm trên URL; ghim, cột ẩn, đơn vị giá ở localStorage `stockboard.board.*`. Nút `+` / `−` ở cột % đưa mã tăng / giảm nhiều nhất lên đầu, mã ghim luôn trên cùng. Lệnh khớp DNSE chỉ đè khi tổng khối lượng không nhỏ hơn số của bảng (`withQuote`).
- `screener.js`: bảng thị trường nước ngoài, trạng thái nằm trên URL.
- `symbol.js`: đầu trang và bảng thông số; `mountChart` nhúng widget TradingView cho sàn nước ngoài; nghe `symbolchange` để sang mã mới.
- `filter.js`: gọi API một lần rồi vẽ bảng; tự có `esc`/`fmt` riêng.
- Trang chủ (`home.html`, `home.js`, `css/home.css`): `window.HomeBlocks` là số liệu các khối đã tải. Bố cục (29/12/2026): dải số gộp bảng theo sàn (VN-Index, VN30 kèm ô vuông Basis VN30F1M − VN30 xanh/đỏ, UPCoM, toàn thị trường; mỗi ô có thanh tăng/giảm, khớp, thỏa thuận, ngoại), đồ thị trong ngày + đồ thị Thanh khoản (`liquidity`: khối lượng cộng dồn phiên này, phiên trước, TB 5 phiên; triệu CP), bản đồ cả khổ (cỡ ô: vốn hóa, giá trị khớp, khối ngoại, tự doanh từ `board.flows`; số ròng HOSE ở đầu bản đồ; các nhóm ngành cách nhau 3 px), tâm lý 4 đồng hồ một hàng, Nhóm ngành dạng cột (`barScale`, đổi thước đo giá / tỷ trọng / dòng tiền / khối ngoại) cạnh mã ảnh hưởng và Danh sách nhanh, dòng tiền + Lịch sự kiện, Nặng đến đâu (cột khối ngoại, tự doanh ròng 10 phiên: xanh lên, đỏ xuống, `netBars`), thế giới cuối trang (3 ô bảng riêng + dải tiền tệ, hàng hóa). Bảng `.hm-table` kẻ dọc giữa các cột và tô xen kẽ hàng. Mỗi khối có chấm `.hm-dot[data-src=<khối>]`: xanh lá số mới (nhấp nháy trong phiên), vàng nguồn lỗi, đỏ mất kết nối (`setDot`, `window.HomeStatus`, `window.HomeDot`); Lịch sự kiện không có chấm. Trong phiên hỏi lại 10–15 giây (story, market 10; board, chart 15; depth 60). `block(..., {lazy})` chỉ tải khi cuộn gần (thế giới); bảng Theo dõi và Hàng hóa người dùng bỏ khỏi trang chủ 29/12/2026; `window.HomeReveal` hiện dần lần đầu. Nút xuất ảnh nằm ở block `topbar_actions` của `base.html`. Nhận định và mốc phiên tới chỉ có trong ảnh.
  - `home-mood.js`: `MoodCore` (hàm thuần: `dial` đồng hồ nửa vòng 0–100, `moved` điểm đổi so với phiên trước, `spanOf`, `zoneOf`, `COLORS`) và phần trang: 4 đồng hồ kim chỉ `score` của từng chỉ số (28/12/2026 thay thanh nhiệt; PSY, Ulcer ở chú thích khi rê chuột, bỏ thành phần tham khảo; `swing` quay kim từ chỗ cũ; hình dạng nằm hết trong `dial`, màu cung, vạch phiên trước ở `--dial-*` của `home.css`, toàn màu đặc), biểu đồ dòng tiền (Lightweight Charts); `/api/home/mood`, `/api/home/flow`; khung lưu ở `stockboard.moodFrame`.
  - `home-report.js`: ô "Xuất ảnh bản tin ▾" trên thanh StockBoard (`#hm-export`, danh sách `#hm-export-menu`, 01/01/2027): **Ngắn** = một ảnh 4:5 1080×1350 (`buildShort`: câu dẫn, 4 ô số, đồ thị trong phiên, 5 mã tác động mỗi bên + cộng dồn, 5 mã khối ngoại mỗi bên, 2 mốc mỗi bên, nhận định + 2 dòng hành động; trình duyệt đo một lượt rồi co giãn chiều cao đồ thị `SHORT_DAY_MIN`–`SHORT_DAY_MAX` cho vừa khung), **Dài** = bản đủ chia hai ảnh ở mục Khối ngoại (`buildPages`, `LONG_SPLIT`; số mục liên tục, ảnh 2 không lặp câu dẫn và 4 ô số; file `_1`, `_2`); `buildHtml` vẫn là bản đủ một ảnh. Ảnh "BẢN TIN VNINDEX TRONG NGÀY dd/mm/yyyy" (chỉ thị trường cơ sở, Basis là mục phụ, số trong phiên). `collect` hỏi lại `/api/home/story|market|board|depth|liquidity` cùng lúc, hỏi lại tối đa `SYNC_TRIES` lần khi giờ bảng theo sàn và giờ khối board lệch nhau; thêm mood, nến 5 phút VN-Index trong ngày, lịch, `/api/news`. `ReportCore.analyze` (hàm thuần) ra brief: `heading`, `title`, `kpis`, `day`, `impact` (bướm + thác `flow`), `sectors` (`rows`: mọi ngành từ 1% giá trị khớp, kèm số mã tăng/giảm; `rise`, `fall`, `max`), `flow` (nguyên khối `liquidity` của server, lệch phiên thì bỏ), `foreign` (`flows` 10 phiên ghép ngày bằng `alignFlows`), `basis`, `mood` (`gauges`: điểm ngắn hạn 4 chỉ số), `news`, `next` (`levels`: tối đa 3 kháng cự, 3 hỗ trợ có căn cứ MA, đỉnh đáy), `end` {`verdict`, `highlights`, `actions`}. Mọi số chung là toàn thị trường (`market.total`). Quy tắc nhất quán: một thời điểm cho cả ảnh (nến cắt theo giờ ô VN-Index, điểm cuối đồ thị là giá ô số), điểm tác động 2 số lẻ và số thứ hai suy từ số đã làm tròn, Basis lệch phút với bảng chỉ số thì ghi giờ nến; không suy ra tiền rút khỏi ngành từ tỷ trọng. `buildHtml` dựng 1080 px, mục 01–09 (người dùng chốt 29/12/2026: Diễn biến, Thanh khoản và dòng tiền, Độ rộng và các chỉ số, Tác động, Nhóm ngành, Khối ngoại và tự doanh, Tâm lý 4 đồng hồ một hàng bằng `MoodCore.dial`, Tin, Mốc) + Phụ (Basis chỉ con số) + Kết luận 3 phần, vẽ `dayChart`, `donut`, `paceChart`, `impactSvg`, `waterfall`, `netBars`; bản đồ nhiệt theo mã người dùng bỏ 28/12/2026, chỉ còn trên trang; ra PNG ngay trong trình duyệt (iframe → SVG foreignObject → canvas). Logo KIS góc phải, phông nhúng data URL; ảnh không ghi nguồn (`brief.source` vẫn giữ). Test: `tests/js/home-report.test.js` (dữ liệu `home-report.fixture.js`).
- `finance-panel.js` (`css/finance.css`): tab Tài chính trong mục Thông tin của `stock-panel.js` (`/api/panel/financials`); nút "Báo cáo DN" ở đầu mục tải `/api/report/company/<ticker>`.

### `history-chart.js`

Nối các phần của trang biểu đồ: dải tab, màn hình chia ô, thanh công cụ, ô tìm mã. Biểu đồ thật nằm ở `chart-cell.js`.

1. `cells`: các ô đã dựng, tối đa 4; ô không dùng thì cất đi (`tab = null`) rồi lấy ra dùng lại. `cell.tab` là id đồ thị trong ô. `active`: ô đang chọn. `opened`: tab mà `layout` đang giữ cách chia.
2. Đổi tab: `show` → `layout.enter` (cách chia của tab đó) → `layout.show` → `arrange` (chỗ duy nhất đưa đồ thị vào ô) → `activate`. Ô đang có sẵn nến của đúng mã, khung thì được ưu tiên (`holds`), khỏi hỏi server.
3. `activate`: chuyển thanh công cụ, thanh vẽ, đầu trang, địa chỉ sang ô đó; đang cầm công cụ vẽ thì mang theo (`release`, `take`).
4. `changed`: ô báo đổi mã, khung, loại giá → ghi vào tab, cập nhật thanh công cụ, đăng ký lại nến (`syncBars`).
5. `syncHead` phát `symbolchange` cho `symbol.js` khi mã của ô đang chọn đổi.
6. Ô tìm mã (`.topbar .search`): chọn mã thuộc `APP.historyExchanges` thì `openSymbol`: sang tab của mã đó (`tabs.go`), hoặc chỉ đổi ô đang chọn khi mắt xích đang tách (`layout.linked`), kèm `pushState`; nút Lùi đi qua `popstate`, `history.state.tab` cho biết lúc đó ở đồ thị nào.
7. Toàn màn hình: `setFull` thêm lớp `.hist-card.full` phủ kín phần trang web, mang ô tìm mã vào thanh công cụ, mang `#quote-head`, `#stats`, `#hist-note` vào bảng thông số; mặc định bật, người dùng tự bấm (`chooseFull`) thì nhớ ở `stockboard.chartFull`; cố ý không dùng toàn màn hình của trình duyệt để vẫn thấy các tab. Nút khung giây ẩn bằng CSS.
8. Esc theo thứ tự: hộp thoại, danh sách tìm, nét đang vẽ → thu ô đang phóng to → thoát toàn màn hình.
9. Khung thời gian: `#tf-group` là danh sách trong nút thả xuống `#tf-drop` của thanh công cụ (chữ trên nút: `#tf-label`); `.cell-tf` trên dòng tên của mỗi ô là bản chép các nút đó; `syncFrames` tô nút đang chọn. Nút thả xuống (`.tb-drop`: khung thời gian, loại giá `#adj-drop`, nhóm chỉ báo `#group-drop`, dự phóng `#forecast-drop`) mở khi rê chuột, đóng mở bằng `setDrop`; `data-pick` = chọn xong thì đóng. Nút A `#scale-btn` (sáng = chế độ "auto", người dùng gọi là Cố định) đổi `setScaleMode` của ô đang chọn.
10. Dự phóng: `#ahead-group` (5 / 10 / 15 / 20 / 26 / Tắt, trong danh sách của `#forecast-drop`) gọi `indicators.turn` của ô đang chọn; `#forecast-btn` sáng (lớp `on`) khi đang bật; `syncForecast` cập nhật nút và bảng thông số (`#info-panel`, `setInfo`, nhớ ở `stockboard.infoPanel`), lấy số từ `indicators.find`.
11. Mở trang: `setInfo` → `setFull` → lần đầu thì `layout.choose(START)` (một khung Ngày, hai khung phụ Tuần và Tháng do `onFill` tạo) → `show` hoặc `tabs.go`. Rời trang: `ChartCell.saveViews` nhớ đoạn đang xem ở sessionStorage.

### `chart-cell.js`

Một ô: nến, chú thích, chỉ báo, hình vẽ của một tab. `create` trả về `open(tab)`, `close`, `setSymbol`, `load`, `setRaw`, `setScaleMode`, `resetView` và các trường để thanh công cụ đọc (`res`, `adjusted`, `scale`, `note`, `bars`…).

1. Biểu đồ, series nến, chấm nhấp nháy `pulse`; tìm phần tử bằng class trong `el` của ô.
2. Chú thích OHLC: `showLegend`, `refreshLegend`, `liveTag`.
3. `ChartIndicators` và `ChartDrawings` riêng của ô.
4. Thang giá Tự động / Cố định: `setScaleMode`, `fitPrice`, `resetView`.
5. Dữ liệu: `load` → `render` → `setCandles`. Khung nguồn không có (bảng `GROUPED`: 4 giờ từ nến 1 giờ, Tuần/Tháng từ nến ngày): hỏi nến nhỏ, giữ ở `state.source`, gộp bằng `TA.group` ra `state.candles`. `isDaily(res)` đúng cho cả Ngày, Tuần, Tháng.
6. Realtime: `onLiveBar` xếp hàng → `mergeBars` ghép vào cuối; `backfill` tải lại lịch sử để lấp nến thiếu. Khung phải gộp nghe nến nhỏ (`60` hoặc `D`): ghép vào `state.source` rồi gộp lại kỳ cuối.
7. `setSymbol` → `loadSymbol`: xóa nến cũ, đổi hình vẽ, tải nến mới. `live` (mã có realtime không) tính lại theo mã (`setTicker`).
8. `open`: đưa một tab vào ô. Cùng mã, khung, loại giá (thêm, sao chép tab) thì giữ nến đang có. `views` nhớ đoạn đang xem của từng tab (`keepView`, `restoreView`, `copyView`).

Ba trường trong `state` dễ nhầm: `res` là khung người dùng chọn, `loaded` là khung của nến đang vẽ, `wantRaw` là người dùng muốn xem giá gốc.

### `chart-tabs.js`

Dải tab trên cùng thẻ biểu đồ. **Đồ thị** là một bộ ghi nhớ (mã, khung, loại giá, chỉ báo, hình vẽ); **tab** là một hay nhiều đồ thị chia nhau màn hình. Dải chỉ có một dòng cho mỗi tab.

1. Bản lưu là danh sách phẳng các đồ thị. `in`: đồ thị đứng đầu tab mà nó nhúng trong đó; không có `in` là đứng đầu tab, giữ `name` và `split` (cách chia ô). `current` là đồ thị đang chọn, `head` là tab của nó.
2. Hàm thuần: `readTabs`, `tidy` (đồ thị nhúng đi sau đồ thị đầu tab), `shownOf`/`faceOf` (đồ thị đang hiện, khung chính), `chooseTab` (mở mã thì vào đâu), `patternOf` (tab mới bắt chước tab nào), `leave` (rời tab, nhường chỗ đứng đầu), `gather` (gộp bản lưu cũ), `titles` (chữ trên dải), `tabKey` (khóa lưu theo đồ thị; `MAIN` dùng khóa cũ).
3. `create`: `commit` là chỗ duy nhất ghi danh sách, luôn đọc lại bản lưu trước (có thể mở hai cửa sổ); `sync` nhận thay đổi từ cửa sổ khác.
4. `go(mã)`: về tab đang có, mở lại tab đã đóng, hoặc thêm tab. `embed` nhúng cả tab, `detach` tách đồ thị, `closeChart` đóng một ô, `beside` thêm khung phụ.
5. Nội dung đồ thị nằm ở module khác, đi qua `stores`: mỗi nơi có `blank`, `copy`, `beside`, `carry`, `drop`. Đóng chưa xóa nội dung: chuyển sang `closed`, quá `CLOSED_MAX` mới `drop`.

### `chart-layout.js`

Chia màn hình của tab đang mở thành ô: kiểu chia, đồ thị nào ở ô nào, vạch ngăn, kéo thả. Không tự lưu: `onSave` ghi `split` vào tab.

1. Hàm thuần (có test): `KINDS` (6 kiểu: `cols` là tỉ lệ cột, `rows` là số ô mỗi cột), `slotsOf`, `geometry` (vị trí ô, vạch ngăn theo phần 0–1), `moveSplit`, `putTab`, `arrange`, `readLayout`, `without`/`within` (dồn ô khi một đồ thị rời đi, quay lại), `readOld` (bản lưu cũ, chung cho mọi tab). Thêm kiểu chia: chỉ khai báo trong `KINDS`.
2. Ô đặt bằng tọa độ phần trăm (`place`), không lồng vào cột: đổi kiểu chia không phải dựng lại biểu đồ.
3. Vạch ngăn: `addBar`, `resize`; nhỏ nhất `MIN_W` × `MIN_H`.
4. Kéo thả: `draggable` (nơi kéo được: tab trên dải, tên ô), `targetAt` (đang trỏ vào bảng kiểu chia, dải tab hay ô), dùng sự kiện con trỏ; ngón tay không kéo. Tên ô thả lên dải → `onDetach`; tab thả vào ô → `onBring`.
5. `linked`: tìm mã thì mở cả bộ ô ở tab riêng; tách ra thì chỉ ô đang chọn đổi mã.
6. `hidden`: đồ thị của tab mà không ô nào hiện, liệt kê ở bảng kiểu chia. Ô trống (`emptyBox`, `drawSpare`) chỉ còn gặp khi hết chỗ lưu hoặc cửa sổ khác lấy đồ thị đi.

### `chart-indicators.js`

1. Trục thời gian có phiên tương lai: `makeTimeAxis`, `sessionTemplate`.
2. Đặt giá trị vào trục: `placeLine`, `placeHistogram`, `placeCloud`.
3. Vẽ riêng: `CloudSeries` (mây) và `OverlayPrimitive` với `drawProfile` (VPVR), `drawLevels` (Fibonacci, POC), `drawShapes` (kiểu `draw`).
   - Hình `draw` gồm `lines` (đường gấp khúc), `zones` (vùng giá), `bands` (dải rộng hẹp theo nến). Vị trí ngang là chỉ số nến, không phải thời gian.
   - Đường có `bold` (đậm mấy nến đầu, sau đó nhạt), `thin`, `tag` (nhãn luôn hiện, ví dụ `≈65%`).
   - `fit` và `autoscaleInfo`: phần hình được nới thang giá tự động.
   - Nhãn chỉ hiện khi rê chuột: `showTip` → `light` đặt `prim.hover` = hình đang trỏ. Mức giá (`levels`) thì hiện nhãn của cả bộ.
   - Nhãn: cả chỉ báo xếp chung một lượt (`group`, `layoutLabels`), luôn đúng thứ tự giá; hình cuối của nhóm vẽ nhãn ở lớp trên cùng.
4. `Instance`: một chỉ báo trên biểu đồ; `attach`, `detach`, `applyStyles`, `recompute`, `renderRow`.
   - **Vị trí:** `places` nhớ riêng trang thường (`page`) và toàn màn hình (`full`), giá trị `own` (khung riêng) hoặc `over` (trên nến). Hỏi chỗ hiện tại bằng `inst.place`, đừng dùng `def.pane`: đó chỉ là loại thang đo và mặc định (`PLACES`).
   - `banded`: có thang đo riêng và đang trên nến → dùng thang giá ẩn, nằm ở một dải đáy khung (`overlayBands`, `layoutBands`).
   - `ref`: chỉ báo vẽ theo giá mà ở khung riêng → thêm đường giá đóng cửa, primitive gắn vào đường này thay vì series nến; `fitLegend` chừa chỗ cho chú thích.
   - **Độ đậm:** `styles[key].weight` 1–4 (`WEIGHTS`), chỉ có ở plot là đường (`weightOf`).
5. `create`: danh sách chỉ báo, pane, hộp tìm, popup cài đặt.
   - Rê chuột vào đường: `Instance.traces()` liệt kê những gì rê vào được, `lineUnder` tìm đường gần con trỏ nhất (trong `HIT` px, dùng `distanceToLine`, `priceAt`), `showTip` dựng ô giải thích và chấm đánh dấu. Lời giải thích do chỉ báo khai báo bằng `note`. Trang backtest có bản riêng cùng cách làm, nằm trong `TEMPLATE`.
   - Chọn pane: `PLACE_NAMES`, `placeChoice` (nhóm nút ở hộp tìm và đầu popup cài đặt). Chọn lúc thêm thì ghi cho cả `page` lẫn `full`.
   - Đổi vị trí là gỡ ra dựng lại: `setPlace` → `rebuild`. `repinBottom` giữ Khối lượng ở dưới cùng.
   - Bản lưu localStorage: `{ version, list, groups, rest, pairs }` (ba phần sau: `readGroups`, nhóm đang bật, cài đặt đã cất, các mã trong bảng tương quan); `readList` đọc bản cũ (bản trước 3 ghi nhầm vị trí của chỉ báo vẽ theo giá).
   - `sourceOf`: nến khung `60`, `D` của mã đang xem cho chỉ báo có `frames` (`ctx.source`). Tải nền qua `ownSource` của ô, giữ 5 phút, tải xong thì tính lại chỉ báo.
   - Nhóm chỉ báo: `toggleGroup` → `bring` / `putAway`; `Instance.item` là mục mà chỉ báo đang giữ chỗ, `lent` là chỉ báo của người dùng được nhóm mượn, `look` là nét riêng của mục (khung chung `slot`, VPVR bám trái, MACD tô theo độ cao `paintTone`). `editItem`, `relate`, `holdView` (đổi mà giữ đoạn đang xem).
   - `turn(loại, tham số | null)` bật, chỉnh, tắt một chỉ báo từ ngoài; `show(loại, đường, hiện)`; `find(loại)` → `{ params, styles, rows }`; `redraw` tính lại khi trendline vẽ tay đổi.
   - Trả về `setData` (nạp nến mới), `updateData` (nến cuối đổi, giữ dữ liệu mã so sánh), `updateLegend`, `setFull`, `futureBars`, `open(tab)` (gỡ hết, dựng chỉ báo của tab khác).

### `chart-groups.js`

Danh sách nhóm `#study-groups` (trong nút thả xuống `#group-drop`, dấu ✓ = đang bật, không có nhóm Khối lượng), chữ trên nút `#group-label`, một nút ⚙ chung `#group-gear` mở bảng `#study-set` của nhóm bấm gần nhất (`target`, `recent`), cho ô đang chọn: `sync` (gọi từ `syncForecast` mỗi khi chỉ báo đổi, kể cả mỗi lệnh khớp), `drawPanel` (chỉ dựng lại khi cài đặt đổi), `tableRows` (bảng tương quan), `close` (Esc).

### `chart-background.js`, `signal-panel.js`

- `chart-display.js`: ⚙ Hiển thị cạnh nút bảng màu (trục, kiểu và màu nến, lưới, con trỏ, chú thích, nét chỉ báo), khóa `stockboard.chartDisplay`. Thêm mục = thêm một dòng trong `TABS`; `chart-cell.js`, `chart-indicators.js` đọc `ChartDisplay.now()` và nghe sự kiện `chartdisplay`. Kiểu thanh, đường, vùng là series thêm trên series nến trong suốt. Hàm thuần có test trong `tests/js/display.test.js`.
- `chart-background.js`: nút bảng màu trên thanh công cụ; ghi đè `Theme.chart` rồi bắn `themechange`. Hàm thuần `readable`, `paint`, `clean` có test trong `tests/js/drawings.test.js`.
- `signal-panel.js`: mục Tín hiệu (`/api/signals`, `/api/filter/symbol/<ticker>`) và Hàng hóa (`/api/commodities`) của thanh bên phải; `stock-panel.js` chỉ dựng khung `#sp-extra`.

### `chart-drawings.js`

Thanh công cụ vẽ bên trái biểu đồ. Nút nằm trong `symbol.html` (`#draw-bar`), JS gắn theo `data-tool`, `data-act`.

1. `TOOLS`: số điểm phải bấm, số điểm được lưu, câu gợi ý. Thêm công cụ: khai báo ở đây, thêm nhánh trong `shapeOf`, thêm nút.
2. `toIndex` / `toTime`: thời điểm ↔ số thứ tự nến. Hình vẽ ở khung này phải rơi đúng nến ở khung khác, kể cả nến tương lai và điểm trước nến đầu.
3. `shapeOf`: hình → nét, ô tô, chữ, chấm kéo; dùng chung cho `drawShape` (vẽ) và `hitShape` (dò chuột). Ruột khung tô màu không bắt chuột.
4. `create`: một primitive vẽ mọi hình; `change` chụp (`snap`) để hoàn tác, làm lại rồi lưu; `style` của hình là kiểu nét (`DASHES`), `prefs.looks` nhớ màu, nét theo từng công cụ; `sync` đồng bộ nút, gợi ý, thanh sửa hình.
5. Chuột: `onDown` chạy ở pha capture, đặt `eaten`; `mousedown`/`touchstart` bị chặn khi `eaten` để thư viện không kéo biểu đồ.

### `rrg.js`

1. Bảng màu `SECTOR_COLORS`, chu kỳ `PERIODS`.
2. Trạng thái: `readUrl`/`writeUrl` (URL), `prefs` (localStorage).
3. Danh sách lọc ngành: `renderSide`, `setPicked`.
4. Luồng: `connect` → `apply` → `render`; `fallback` khi server từ chối mở luồng.
5. Vẽ SVG: `drawChart`, `setPts`, `arrowPath`, `tween`, `placeLabels`; bảng: `drawTable`.
6. Chuột, bàn phím: `hitTest`, `highlight`, `showTip`, `activate`.

Server luôn trả đuôi dài tối đa (`TAIL_MAX`); ô gõ độ dài đuôi (số giờ giao dịch) chỉ vẽ lại. Chu kỳ trên giao diện: `1P` (nút "1 phiên") = 30 phút/5, `1D` = giờ/5, `1W` ("1 tuần") = ngày/5, `1M` ("1 tháng") = ngày/22.

## Chỉ báo (`indicators/`)

`core.js`: `TA` và `Indicators` (`register`, `normalize`, `check`, `compute`). Đầu file mô tả mọi trường của một chỉ báo. Hàm của `TA`:

- Khung thời gian: `periodStart`, `group` (nến ngày → tuần/tháng, nến phút/giờ → 4 giờ).
- Trung bình, cửa sổ: `sma`, `ema`, `rma`, `wma`, `swma4`, `sum`, `highest`, `lowest`, `midpoint`.
- Khác: `trueRange`, `atr`, `rsi`, `stdev`, `percentIn`, `fit` (hồi quy), `ref`, `zip` (ghép chuỗi, trống thì null), `window` (cửa sổ, chịu được null).

Cột "Vẽ ở" là chỗ mặc định; người dùng đổi được cho mọi chỉ báo.

| File | Chỉ báo | Vẽ ở | Đặc biệt |
|---|---|---|---|
| `volume.js` | Khối lượng | pane riêng | mặc định, ghim dưới cùng, không xóa được; MA 20 hiện sẵn, số luôn hiện trên chú thích (`pinValues`) |
| `ichimoku.js` | (đã nhập vào `ichimoku-forecast`, `mergedInto`) | không tự vẽ | phần tính chung; 9-17-26-26-26, DG 65/129; mẫu cho `offset` và mây |
| `ichimoku-forecast.js` | Ichimoku Trịnh Phát (kèm phần dự phóng bật ở nút Dự phóng) | trên giá | dùng lại `ichimoku.js` nên phải nạp sau nó; gọi `bollinger.js` lúc tính; mẫu cho kiểu vẽ `draw`; xem bên dưới |
| `ma.js` | SMA, EMA, WMA, RMA | trên giá | mẫu đơn giản nhất |
| `rsi.js` | RSI | pane riêng | |
| `macd.js` | MACD | pane riêng | mẫu nhiều đường + histogram |
| `aroon.js` | Aroon | pane riêng | |
| `dmi.js` | DMI | pane riêng | |
| `rvgi.js` | RVGI | pane riêng | |
| `supertrend.js` | SuperTrend | trên giá | đường ngắt đoạn (`gaps`) |
| `bollinger.js` | Bollinger Bands | trên giá | |
| `vpvr.js` | VPVR | trên giá | chỉ tính nến đang hiện (`scope: "visible"`) |
| `correlation.js` | Correlation | pane riêng | cần dữ liệu mã khác (`needs`, `ctx.closes`) |
| `fibonacci.js` | Fibonacci | trên giá | tự tìm sóng A, B, C |
| `ichimoku-goc.js` | Ichimoku (bộ số gốc 9 – 26 – 52, người dùng yêu cầu 01/01/2027) | trên giá | dùng lại `ichimoku.js`; không dao găm, không dự phóng |
| `trung-binh.js`, `kenh-gia.js` | 16 loại trung bình; 19 kênh, dừng lỗ, mốc giá | trên giá | mỗi file nhiều chỉ báo; `kenh-gia.js` có kỳ Ngày, Tuần, Tháng, Năm (VWAP, Pivot) |
| `dao-dong.js`, `bien-dong.js`, `dong-tien.js` | 41 dao động; 17 biến động, so với VNINDEX; 21 khối lượng, dòng tiền | pane riêng | gọi `dmi.js`, `aroon.js`, `bollinger.js` lúc tính |

Quyền nhóm chỉ báo (khi bật đăng nhập): `groups.js` có `blocked(id)` (client chưa được cấp `ind.<id>`) và `lockedItem(key)` (mục gốc chỉ thuộc nhóm bị khóa). `list()` bỏ nhóm và mục bị khóa; `chart-indicators.js` không dựng lại chúng từ bản lưu (chỉ báo `lent` người dùng tự thêm vẫn giữ). Chỉ chặn trên giao diện: chỉ báo thêm lẻ từ ô tìm chỉ báo không bị chặn. `offDef(id)`, `offForecast()`: admin tắt hiển thị riêng một chỉ báo (`show.<id>`) hay cả dự phóng (`show.forecast`); chỉ báo bị tắt mất khỏi ƒx, nhóm, biểu đồ đã lưu, nhưng `addSaved` giữ nó ở `parked`, `rest` để bật lại là có như cũ.

### `ichimoku-forecast.js`

1. Bảng đo từ backtest: `TRUST` (đường đáng tin tới nến thứ mấy), có riêng cho D, W, M; khung phút/giờ dùng số của D.
2. Bộ số mặc định riêng: `PERIODS` (17 – 26 – 52), đè lên tham số của `ichimoku.js`. Tầm dự báo là tham số `ahead` (mặc định 10), dùng chung cho mọi thứ nhìn tới trước; `reachOf` co khoảng cách vùng đích theo nó, `kumoOf` giữ mây dự phóng không dài hơn nó. Bản lưu cũ còn 9 – 17 – 26 hoặc dự phóng 26 nến được `readList` của `chart-indicators.js` đổi một lần.
3. Tenkan, Kijun dự phóng (`SIMULATED`): `samplesOf` lấy 100 đoạn giá cũ và bản lật ngược, `cloudToCome` đọc mây phía trước, `weigh` giảm trọng số đoạn đi sâu vào mây (`RESIST`) và tính khả năng xuyên mây, `chanceOf` tính khả năng vượt dao găm, `linesOf` + `weightedMedian` ra đường, dùng trọng số cuối của kịch bản giá. Thiếu nến thì dùng `projectWide` như các đường khác.
4. Đường khác: `projectWide` (nới đỉnh/đáy, dùng `erf`, `expectedMax`), cộng phần đà theo `LEAN` (`trendPath`, `project`). `BOLD`: số nến vẽ đậm của mọi đường. Tham số `kumo`: số nến mây dự phóng.
5. Kịch bản giá: `marksOf` gom mọi mốc (Kijun, khe mây, mây mỏng của 5 khung; dao găm, Senkou B mây dày, đỉnh đáy cũ, vùng phân phối giá, dải Bollinger từ `bandsOf`) → `aimOf` chọn vùng đích mỗi phía (`touchOf`, `touchKijun`: nến chạm của từng đoạn) → `scenarioOf` ra xác suất, số nến và trọng số cuối. `forecast` ghép lại; kèm `cloud`, `pass`, `scene`, `range` (khoảng 80%, từ `quantiles`).
6. `cloudGap` (khe mây). `thinCloud` (mây mỏng) → `multiFrame` trả Kijun và mây mỏng của đủ 5 khung (`FRAMES`, `ORDER`); nến `60` và `D` lấy qua `ctx.source`, chưa tải xong thì gộp tạm từ nến đang xem.
7. `swings`, `trendOf` (trendline); `levelsOf`, `zonesOf` (vùng đỡ/cản).
8. Mũi tên giá: `turnsOf` (vùng thời gian), `pathsOf` (lên, xuống, đi ngang; ngoài kịch bản chính chỉ vẽ khi ≥ `SHOWN`), `tagOf` (`≈65%`). Trendline vẽ tay vào qua `ctx.drawn`, ra plot `drawnAhead`.
9. Chữ ở ô chú thích: `sceneRows`, `sceneNote`, `namesOf`, `mainOf`, `cloudRow`, `passRow`, `framesRow`, `bandRow`, `oddsOf`, `signalsOf`.
10. `compute` ghép tất cả thành các plot `aiPath`, `aiBand`, `drawnAhead`, `forecast`, `cloudAhead`, `thinClouds`, `gap`, `zones`, `trendlines`, `bandUpper`, `bandLower`; `info` giữ số liệu cho `legend` và test. `pricePath`, `priceRange` (mũi tên giá, vùng vận động) vẫn tính nhưng không còn là plot từ 28/12/2026.
11. Dự đoán AI: `aiShapes` đọc `ctx.ai()` (kết quả `/api/forecast/ai`, server tính bằng code trang backtest; `chart-indicators.js` tải nền như `ctx.source`, `chart-cell.js` cấp `aiSource`) → đường tím `aiPath` và dải tím `aiBand` (±`sigma_k`σ của server, hiện ±0,67σ; `AI_K` phải bằng `AI_SIGMA_K`), chỉ khung Ngày; `AI_MEASURED` là số đo của bản Python; `aiRow` là dòng chú thích; ô Tổng hợp (`tong-hop.js`) ghi theo `info.ai`. Mũi tên trắng uy tín: `trustShapes` đọc `out.info.outlook.ml` (học máy tin cao ở nến cuối, `TongHop.learned`) → plot `trustArrow` (±1 ATR sau 10 phiên, chỉ khi số đo nhóm tin cao từ `TRUST_MIN` = 60).

Mây của khung đang xem làm nhẹ các đoạn phải xuyên mây; vùng nhiều mốc ưu tiên làm nặng các đoạn đi tới nó. Cả hai cùng đổi xác suất kịch bản lẫn Tenkan, Kijun. Đường khe mây (`cloudGap`), hình vùng đỡ/cản, trendline tự nối và dòng "Tín hiệu" chỉ để xem. Lý do và số đo: phụ lục của tài liệu công thức; giải thích kịch bản giá: `docs/ly-thuyet-duong-gia-du-phong.md`.

Công thức gốc: `docs/cong-thuc-chi-bao-ky-thuat.md`. `app/static/vendor/lightweight-charts.standalone.production.js` là Lightweight Charts v5, không đọc.

## CSS

Một file `style.css`, chia mục bằng chú thích `/* ---------- Tên ---------- */`; biến màu ở `:root`. Giao diện chỉ có nền tối.
