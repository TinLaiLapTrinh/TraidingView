---
name: stockboard-rules
description: Quy tắc code của dự án StockBoard (Flask + JS thuần, bảng giá, biểu đồ, chỉ báo, RRG, bộ lọc, backtest Ichimoku). Dùng skill này trước khi viết, sửa, review, debug hoặc giải thích bất kỳ code nào trong repo, kể cả khi người dùng chỉ nói ngắn như "thêm chỉ báo", "sửa RRG", "thêm bộ lọc RSI", "giá bị sai", "thêm cột", "thêm trang", "nạp dữ liệu", "realtime không chạy", "chạy backtest". Bao gồm đơn vị giá và múi giờ, ranh giới từng file, giới hạn kết nối DNSE/VPS, MySQL/SQLite, migration và cách test.
---

# StockBoard: quy tắc code

App Flask hiển thị cổ phiếu Việt Nam (và quốc tế qua TradingView). Giao diện là Jinja + JavaScript thuần, không có bước build, không npm. Server trả trang HTML rỗng, JavaScript lấy dữ liệu qua `/api/...` rồi vẽ.

Phần lớn lỗi khó thấy ở dự án này là **lệch đơn vị, lệch múi giờ, hoặc so dữ liệu cũ với dữ liệu mới**: code vẫn chạy, con số vẫn hợp lý, chỉ là sai. Các quy tắc dưới đây chủ yếu để chặn loại lỗi đó.

## Đọc thêm theo việc đang làm

| Đang làm gì | Đọc |
|---|---|
| Route, CLI, database, migration, cấu hình, bộ lọc | [references/backend.md](references/backend.md) |
| TradingView, VNDirect, DNSE, VPS; giá hoặc khối lượng sai; realtime | [references/nguon-du-lieu.md](references/nguon-du-lieu.md) |
| Trang, JavaScript, CSS, biểu đồ, thêm hoặc sửa chỉ báo | [references/frontend.md](references/frontend.md) |
| Trang RRG, nhóm ngành | [references/rrg.md](references/rrg.md) |
| `ichimoku_forecast/`, đường dự phóng | [references/backtest.md](references/backtest.md) |
| Viết hoặc chạy test | [references/kiem-thu.md](references/kiem-thu.md) |

Chỉ đọc file liên quan. Công thức chỉ báo nằm ở `docs/cong-thuc-chi-bao-ky-thuat.md`.

## Bản đồ

```
app/__init__.py          create_app(), chọn database, gắn service vào app.extensions, đổi exception thành mã HTTP
app/config.py            mọi biến môi trường
app/models.py            symbols, candles, fundamentals, signal_cache, assistant_chats, assistant_messages, sectors, sector_candles
app/routes/api.py        JSON và SSE; chỉ kiểm tra tham số rồi gọi service
app/routes/pages.py      trang HTML
app/services/
  tradingview.py         nơi duy nhất gọi TradingView
  history.py             nơi gọi VNDirect (nến, danh sách mã, chỉ số cơ bản)
  dnse.py                nơi duy nhất gọi DNSE (giá khớp lệnh realtime, nến giây)
  vps.py                 nơi duy nhất gọi VPS (giá toàn thị trường cho RRG, sổ lệnh 3 bước giá qua REST)
  stock_panel.py         thanh thông tin trang biểu đồ: chỉ tính (mua bán chủ động, mức giá, VWAP, POC), không gọi mạng
  collector.py, store.py nạp dữ liệu vào kho, ghi hàng loạt
  groups.py, rrg.py      nhóm ngành kiểu công ty chứng khoán, RRG
  sector_index.py        chỉ số nhóm ngành NGANH:BDS_TM vẽ trên trang biểu đồ như một mã
  market_index.py        chỉ số thị trường (VN30, VNMidcap, VNSmallcap, VN100, HNX30...): danh sách, tên mã ở DNSE/VNDirect,
                         có trên TradingView không, tìm kiếm, sửa nến lỗi; /api/history lấy nến qua _index_history
  commodities.py         trang Hàng hóa (/hang-hoa): 25 hợp đồng tương lai, nhóm, đơn vị, cổ phiếu liên quan; giá từ
                         TradingView (tradingview.futures), trễ 10–20 phút tùy sàn, không gọi mạng
  filters.py, indicators.py  bộ lọc và công thức bản Python
  llm.py                 nơi duy nhất gọi NVIDIA, Gemini (mô hình của trợ lý AI)
  assistant.py           trợ lý AI: danh sách model, ngữ cảnh gửi mô hình, chạy nền, lịch sử chat
  wyckoff.py             số liệu Wyckoff tính sẵn cho trợ lý (sóng, nến KL lớn, so với VNINDEX); phương pháp ở docs/wyckoff-knowledge-base.md
  price_action.py        số liệu Price Action tính sẵn cho trợ lý (đỉnh đáy xoay, cấu trúc, vùng thanh khoản, quét/lấy rồi đi tiếp, B1–B5); phương pháp ở docs/price-action-knowledge-base.md
app/static/js/           common.js, realtime.js dùng chung; mỗi trang một file; indicators/ mỗi chỉ báo một file
ichimoku_forecast/       script backtest chạy riêng, không đụng database
```

## Quy ước dữ liệu (áp dụng ở mọi lớp)

1. **Giá cổ phiếu luôn là đồng, số đầy đủ** (VIC = 237000). VNDirect, DNSE, VPS đều trả nghìn đồng. Nhân 1000 đúng một lần, ngay trong file gọi nguồn đó. Chỉ số (VNINDEX, VN30) giữ nguyên điểm, không nhân.
2. **Thời gian của nến là unix giây, UTC.** Nến ngày đặt lúc 00:00 UTC của ngày giao dịch. Chỉ cộng 7 giờ khi hiển thị nến phút/giờ/giây. Giờ của giá khớp lệnh (`quote.time`) là unix **mili giây**.
3. **Hai dạng mã.** `ticker` = `HOSE:FPT` (URL, API, khóa của `symbols` và `fundamentals`). `symbol` = `FPT` (bảng `candles`, tham số gửi VNDirect/DNSE/VPS). Nối nhầm hai dạng cho kết quả rỗng chứ không báo lỗi.
4. **Nến trong kho là nến ngày, giá điều chỉnh.** Đừng so với giá gốc.
5. **Thiếu dữ liệu là `None`/`null`**, không phải 0. Mảng chỉ báo luôn dài bằng mảng đầu vào, ô chưa đủ dữ liệu là `null`/`None`. Giao diện hiện `—`.
6. **Không so hai nguồn lệch phiên.** Khi thiếu giá realtime, RRG cắt VNINDEX về phiên cuối của kho thay vì so giá cổ phiếu hôm qua với chỉ số hôm nay. Tính năng mới ghép hai nguồn cũng phải xử lý chỗ này.

## Quy tắc khi sửa code

- **Giữ ranh giới file.** Route không gọi mạng và không chứa công thức. Gọi nguồn ngoài chỉ nằm trong file service của nguồn đó, vì phần lớn là API không chính thức: khi nguồn đổi, chỉ phải sửa một chỗ.
- **Service lấy qua `current_app.extensions[...]`**, không tự tạo client trong route. Test thay bản giả bằng chính chỗ này.
- **Khởi động app không được mở kết nối.** DNSE và VPS chỉ kết nối khi có người xem đầu tiên, nhờ vậy CLI và test không đụng tới chúng.
- **DNSE và VPS: một kết nối cho cả app.** VPS chặn IP nếu mở nhiều hoặc nối lại dồn dập. Không hạ thời gian chờ, không thêm kết nối thứ hai, không chạy app nhiều tiến trình khi bật VPS.
- **Tham số sai thì `raise ValueError`** kèm lời báo tiếng Việt; app tự đổi thành 400. Nguồn ngoài lỗi là 502, chưa đủ dữ liệu hoặc chưa cấu hình là 503. Lỗi luôn có dạng `{"error": "..."}`.
- **Không nuốt lỗi rồi dùng nguồn khác trong im lặng.** Nếu có lùi về nguồn dự phòng thì phản hồi phải nói rõ, như cờ `adjusted` và `adjustable` của `/api/history`.
- **Cùng một công thức có thể nằm ở hai nơi** (JavaScript và Python). Sửa một bên thì kiểm tra bên kia, xem bảng dưới.
- **Không thêm thư viện hay công cụ build** nếu chưa hỏi. File trong `static/vendor/` để nguyên.
- **Ngôn ngữ:** chú thích, docstring, thông báo lỗi, chữ trên giao diện và tên test JavaScript viết tiếng Việt; tên biến, hàm, tên test Python viết tiếng Anh. Chú thích nói *vì sao* và ghi đơn vị, ngày đã đối chiếu dữ liệu thật nếu có.
- **Hằng số có lý do thì đặt tên ở đầu file** kèm chú thích, không rải số trong thân hàm.

## Sửa chỗ này thì phải xem chỗ kia

| Sửa | Xem thêm |
|---|---|
| Công thức trong `static/js/indicators/` | `docs/cong-thuc-chi-bao-ky-thuat.md`, `services/indicators.py`, `tests/js/indicators.test.js` |
| `indicators/ichimoku-forecast.js` | `ichimoku_forecast/mo_phong_backtest.py` (cùng công thức); cuối `compute` gọi `TongHop.outlook` (tong-hop.js) khi có `ctx.closes`; mũi tên giá (`destinations`, `CALIB`, `MEASURED`) chỉ có ở bản web, là số đo: đổi cách tính thì đo lại; `def.sections` (bảng ⚙) phải chứa mọi tham số và plot (test kiểm) |
| `indicators/tong-hop.js` (phần Tổng hợp của Ichimoku dự phóng: phiếu, ngưỡng, ô nhỏ `def.card`) | `tests/js/tong-hop.test.js`; nhóm chỉ báo trong `groupRows` theo `GROUPS` của `groups.js`; số đo ghi ở đầu file và `README.md` phải đo lại nếu đổi luật; plot `pricePath`, `priceRange`, `outlook` phải có trong `priceOnly` và nút Giá của `chart-groups.js`; dòng gửi trợ lý: `card.rows` → `ChartPage.outlookRows` → `clean_view` (`outlook`) |
| `indicators/hoc-may.js` (học máy dự phóng: bảng đặc trưng, đọc mô hình) | Trình duyệt và `hoc_may/dac_trung.js` dùng chung file này: đổi đặc trưng (cột, công thức, làm tròn) thì phải chạy lại `hoc_may/dac_trung.js` rồi `huan_luyen.js`, mô hình cũ khác cột sẽ không đoán; `hoc-may-model.js` là file sinh ra, không sửa tay; dùng hàm của `tong-hop.js` (`prepare`, `wyckoffRows`, `paRows`, `groupRows`, `flowRows`): sửa chúng là đổi đặc trưng; cây gọn phải đọc giống `hoc_may/lib.js`; bộ lọc khung lớn `blocked`, `frames` (VNINDEX, mây Tuần) phải giống cột `market`, `weekCloud` của bảng và cách đo trong `huan_luyen.js`, `kiem_tra.js`; `tests/js/hoc-may.test.js` |
| `ITEMS`, `GROUPS` trong `indicators/groups.js` | cùng tên trong `mo_phong_backtest.py`, bảng nhóm trong `README.md` (`js/groups.js` là trang Nhóm ngành, không liên quan) |
| `rrg_series`, `quadrant` trong `rrg.py` | `mo_phong_backtest.py` import hai hàm này |
| `pivots`, `structure`, `zones` trong `price_action.py` | `indicators/smc.js` (CHoCH, BOS, OB vẽ trên trang backtest, cùng số), `tests/js/smc.test.js` |
| Tên nhóm trong `groups.py` | `SECTOR_COLORS` trong `rrg.js`; chạy lại `refresh-groups` rồi `refresh-sectors`; mã `NGANH:...` của nhóm đổi theo (link, tab đã lưu hỏng) |
| `Candle`, `Symbol`, `Fundamental` | migration, `store.py` (danh sách cột ghi), `collector.py` |
| Trường trả về của `/api/stream` | `realtime.js` (hàm `overlay`), `history-chart.js`, `screener.js`, `symbol.js` |
| Biến trong `config.py` | `.env.example` |
| `MODELS`, `SYSTEM_PROMPT`, `build_context` trong `assistant.py` | `tests/test_assistant.py`; model mới phải đo thử với ngữ cảnh thật (Nemotron cần tắt suy nghĩ, xem `llm.py`) |
| Phần Price Action của `SYSTEM_PROMPT`, `price_action.py` (đỉnh xoay N = 3, quét, dịch chuyển, chuỗi B1–B5) | `docs/price-action-knowledge-base.md` (bản gốc, prompt là bản rút gọn), `tests/test_price_action.py`; cùng định nghĩa với `indicators/tong-hop.js` (ô Tổng hợp trên biểu đồ) |
| Phần Wyckoff của `SYSTEM_PROMPT`, `wyckoff.py` (ngưỡng, sóng, so với VNINDEX) | `docs/wyckoff-knowledge-base.md` (bản gốc, prompt là bản rút gọn), `tests/test_wyckoff.py`; VNINDEX lấy ở `_assistant_market` trong `api.py`, chỉ khung Ngày |
| Trường `view` gửi trợ lý (`assistant-core.js`) | `clean_view` trong `assistant.py`, `tests/js/assistant.test.js` |
| `get candles()` của `chart-cell.js`, `window.ChartPage` của `history-chart.js` | `assistant.js` đọc hai chỗ này để dựng ngữ cảnh |
| Trường trả về của `/api/panel/*`, `stock_panel.py` | `stock-panel.js`, `tests/test_stock_panel.py` |
| Sự kiện `symboldata` (`symbol.js`), `chartinfo` (`history-chart.js`) | `stock-panel.js` (thanh Thông tin, gồm cả bảng Thông số cũ) |
| `setOpen`, `window.SidePanel`, sự kiện `sidepanel` của `stock-panel.js`; nút `data-side` trong `symbol.html` | `assistant.js` (mục Trợ lý AI của thanh bên phải), `tests/test_assistant.py` (thứ tự nút) |
| Danh sách chỉ số trong `market_index.py` | `tests/test_market_index.py`; đo lại tên mã ở DNSE, VNDirect, TradingView trước khi thêm (mã sai trả rỗng, không báo lỗi) |
| Khóa `stockboard.watchlists`, hàm của `watchlist.js` | `screener.js`, `symbol.js`, `stock-panel.js`, `tests/js/watchlist.test.js` |

## Lệnh thường dùng

Chạy từ thư mục gốc, PowerShell:

```powershell
.venv\Scripts\python.exe run.py                              # http://127.0.0.1:5000
.venv\Scripts\python.exe -m pytest -q                        # không gọi mạng
node --test "tests/js/*.test.js"                             # cần Node 18+, không cần npm install
.venv\Scripts\python.exe -m flask --app run.py db-info       # đang dùng database nào, bao nhiêu dòng
```

Trước khi chạy server, xem cổng 5000 đã có người dùng chưa (`netstat -ano | findstr :5000`). Không tắt tiến trình mình không khởi động.

## An toàn

- Không in, không chép, không commit nội dung `.env` (mật khẩu MySQL, khóa DNSE). Muốn biết đang dùng database nào thì chạy `db-info`, lệnh này đã che mật khẩu.
- Lệnh `refresh-*` và `db upgrade` ghi vào database thật và gọi mạng, có lệnh chạy hơn 10 phút. Chỉ chạy khi người dùng yêu cầu.
- `run.py` tự chạy các bước `refresh-*` mỗi ngày (`AUTO_UPDATE_AT`, xem `references/backend.md`). Server thử nghiệm phải đặt `AUTO_UPDATE_AT=off`.
- Không commit hoặc push khi chưa được yêu cầu.
- Không trình bày kết quả dự phóng như khuyến nghị mua bán.

## Trước khi báo xong

1. Chạy bộ test tương ứng: `pytest` nếu sửa Python, `node --test` nếu sửa `static/js/indicators/` hoặc `chart-indicators.js`.
2. Hành vi mới có test mới, test không gọi mạng và không đụng database thật.
3. Sửa giao diện thì mở trang thật để xem. Không mở được thì nói rõ là chưa xem.
4. Đối chiếu bảng "Sửa chỗ này thì phải xem chỗ kia".

## README đang cũ

Khi README và code khác nhau, tin code. Những chỗ đã biết là sai (kiểm tra ngày 19/12/2026):

- Bước "thêm một dòng vào `presets` trong `history-chart.js`" không còn đúng: chỉ báo tự hiện trong hộp tìm sau khi đăng ký.
- Khóa localStorage của chỉ báo là `stockboard.indicators.v3`, không phải `v2`.
- README chưa nhắc tới RRG, nhóm ngành, bộ lọc, DNSE, VPS, MySQL và các lệnh `flask`. Xem docstring đầu mỗi file service và `.env.example`.

Các file `docs/ke-hoach-*.md` là bản kế hoạch, có phần đã làm và phần chưa. Đọc dòng "Trạng thái" ở đầu file và kiểm tra lại trong code.
