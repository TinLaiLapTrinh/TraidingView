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
app/models.py            symbols, candles, fundamentals, signal_cache, assistant_chats, assistant_messages, sectors, sector_candles, foreign_flows;
                         tài khoản: users, user_permissions, permission_settings, refresh_tokens, user_settings, ai_usage
app/routes/api.py        JSON và SSE; chỉ kiểm tra tham số rồi gọi service
app/routes/pages.py      trang HTML
app/routes/guard.py      chặn MỌI request (AUTH_ENABLED=1): nhận diện (Bearer, cookie JWT, cookie refresh), CSRF, quyền client;
                         menu theo quyền (nav_allowed), nhúng tài khoản + cài đặt vào trang (#sb-boot)
app/routes/auth.py       /dang-nhap, /dang-ky, /api/auth/* (login cookie, token kiểu OAuth2, logout, me), /api/me/settings, Google
app/routes/admin.py      trang Quản trị /quan-tri (admin.html, js/admin.js), /api/admin/* (duyệt, khóa, vai trò, cấp quyền, công tắc chung,
                         token AI), Swagger /api/docs, /api/openapi.json; AUTH_ENABLED=0 thì 404 (trừ Swagger)
app/services/
  tradingview.py         nơi duy nhất gọi TradingView
  history.py             nơi gọi VNDirect (nến, danh sách mã, chỉ số cơ bản)
  dnse.py                nơi duy nhất gọi DNSE (giá khớp lệnh realtime, nến giây)
  vps.py                 nơi duy nhất gọi VPS (giá toàn thị trường cho RRG, sổ lệnh 3 bước giá qua REST; phái sinh, trái phiếu của Bảng giá)
  ssi.py                 nơi duy nhất gọi SSI iBoard (REST, API nội bộ; người dùng cho phép 01/01/2027): bảng giá cả sàn, rổ, ETF, chứng quyền, lô lẻ
  board.py               trang Bảng giá kiểu bảng điện (/api/board): ghép SSI, VPS (dự phòng), VNDirect (thỏa thuận); mỗi bảng hỏi nguồn một
                         lần cho mọi người xem, trình duyệt gửi `since` và chỉ nhận dòng đổi; không có bảng HNX (sàn đã dồn về HOSE)
  stock_panel.py         thanh thông tin trang biểu đồ: chỉ tính (mua bán chủ động, mức giá, VWAP, POC), không gọi mạng
  collector.py, store.py nạp dữ liệu vào kho, ghi hàng loạt
  groups.py, rrg.py      nhóm ngành kiểu công ty chứng khoán, RRG
  sector_index.py        chỉ số nhóm ngành NGANH:BDS_TM vẽ trên trang biểu đồ như một mã
  market_index.py        chỉ số thị trường (VN30, VNMidcap, VNSmallcap, VN100, HNX30...): danh sách, tên mã ở DNSE/VNDirect,
                         có trên TradingView không, tìm kiếm, sửa nến lỗi; /api/history lấy nến qua _index_history
  commodities.py         trang Hàng hóa (/hang-hoa) và mục Hàng hóa thanh bên phải: 43 mặt hàng trong 11 nhóm theo ngành
                         (GROUPS, ITEMS: DN bán ra/mua vào), bảng Thế giới ↔ VN quy ra đồng (COMPARE), chấm độ mới
                         (delay_status: live/d10/d15/late/lost); ghép tradingview.futures (thị trường "global": CFD realtime +
                         hợp đồng tương lai trễ 10–30 phút), simplize.py, sjc.py; không gọi mạng trực tiếp
  simplize.py            nơi duy nhất gọi Simplize (API không chính thức, không khóa): giá trong nước theo ngày/tuần (cá tra,
                         tôm, heo hơi, thép D10, xăng dầu, vàng); quy nghìn đồng ra đồng trong SCALE
  sjc.py                 nơi duy nhất gọi sjc.com.vn: giá vàng miếng SJC niêm yết (đồng/lượng, giờ Việt Nam)
  rates.py               trang Lãi suất và tỷ giá (/lai-suat, kiểu investing): đồ thị đường lịch sử + tối đa 3 đường so sánh (nút ⊕),
                         thông tin cơ bản, danh sách; số mới từ tradingview.rates, lịch sử từ tradingview.daily_history
                         (websocket biểu đồ TradingView, nến ngày 00:00 UTC); thay đổi tính bằng bp, không gọi mạng.
                         Realtime: tradingview.QuoteStream (app.extensions["rate_quotes"], MỘT websocket báo giá cho cả
                         app, mở khi có người xem) -> SSE /api/rates/stream (sự kiện status, rate, line) -> rates.js.
                         8 mục (GROUPS), mục FX_GROUP (USD, EUR, JPY, CNY / VND và DXY; giá quốc tế ICE qua TradingView, KHÔNG
                         phải giá niêm yết ngân hàng; tách thành phần thứ hai của trang, người dùng yêu cầu 29/12/2026); mỗi dòng ITEMS là mã TradingView HOẶC (bảng, mã chuỗi) Dữ Liệu Kinh Tế; đơn vị
                         theo unit của KINDS: lãi suất "%" (thay đổi bp), DXY "điểm", tỷ giá "đồng" (các trường *_bp mang số điểm, số đồng, rates.delta;
                         rates.js vẽ đường khác đơn vị ở khung dưới, mỗi tỷ giá một khung, không tính chênh lệch); OMO
                         (/api/rates/omo), tiết kiệm (/api/rates/deposits), BCTC (/api/rates/banks), đường cong theo kỳ
                         hạn (/api/rates/curve/<kind>, CURVES: TPCP, liên ngân hàng; mốc CURVE_SNAPSHOTS); số realtime (mã
                         TradingView) có chấm xanh lá trên giao diện, số khác làm mới mỗi SLOW_REFRESH_SECONDS. Đầu trang:
                         mục lục bám trên, ô Tổng quan (mức then chốt, chênh lệch bp) dựng trong rates.js từ /api/rates.
                         Đồ thị chính: khung 15p/1h/4h (tradingview.intraday_history, chỉ mục có market=True trong KINDS:
                         TPCP, DXY; rates.check_resolution chặn mục khác), 1D, 1W/1M (gộp nến ngày bằng TA.group ở
                         rates.js); kiểu đường, vùng, nến, thanh, Heikin Ashi (TA.heikinAshi) chỉ cho đường chính, đường
                         bậc thang luôn vẽ bậc thang; thanh vẽ bên trái là chart-drawings.js (tab "laisuat", khóa
                         stockboard.drawings.v1@laisuat.<key>); URL nhớ khung (khung) và kiểu (kieu)
                         Giao diện gọn (người dùng chọn 28/12/2026): không đoạn giải thích trên trang, câu giải thích để ở
                         title; số nhỏ, ít khoảng trống; lớp dùng chung chỉ thu gọn trong .ls-page
                         Vĩ mô (#vi-mo, 01/01/2027): MACRO_ITEMS (ECONOMICS:* của Trading Economics, kiểu eco/eco_usd/
                         eco_jobs/eco_pts, Item.scale đổi USD -> tỷ USD) TÁCH khỏi ITEMS: không vào TICKERS/scanner/
                         QuoteStream/danh sách; /api/rates/macro (rates.macro: kỳ, kỳ trước, cùng kỳ, đường nhỏ) lấy qua
                         tradingview.economics_histories (song song, giữ 1 giờ, hết hạn nạp lại ngầm, nạp sẵn ở warm_up);
                         vẫn mở được trên đồ thị qua BY_KEY, /api/rates trả tên, đơn vị ở trường macro (URL, menu ⊕)
  dulieukinhte.py        nơi duy nhất gọi dulieukinhte.com (số NHNN, HNX, Vietcombank: liên ngân hàng, điều hành, OMO, trúng
                         thầu TPCP, cho vay bình quân); CC BY 4.0: giao diện PHẢI ghi nguồn kèm liên kết; giữ 5 phút, lưu
                         dần lịch sử vào instance/lai-suat-dulieukinhte.json (trang công khai chỉ có ~31 kỳ)
  stockbiz.py            nơi duy nhất gọi stockbiz.vn (lãi suất tiết kiệm từng ngân hàng, kèm ngày áp dụng); giữ 15 phút,
                         lỗi thì nhớ lỗi 5 phút
  news.py                tin tức: RSS các báo (FEEDS, cả CafeF) và tin doanh nghiệp CafeF đọc ở đây; tin VNDirect qua
                         HistoryClient.news; bỏ trùng, gắn mã (NOT_TICKERS) và nhóm (GROUP_KEYWORDS); giữ 3 phút, hết hạn thì
                         trả bản cũ và đọc lại ở luồng nền. /api/news (trang /tin-tuc), /api/news/symbol (mục Tin tức của
                         thanh bên phải, js/news-panel.js). Chỉ hiện tiêu đề, tóm tắt, ảnh của RSS kèm link bài gốc
  cafef.py               lãi suất CafeF (tin tức CafeF ở news.py): dự phòng của Stockbiz (chỉ tại quầy, không có ngày áp dụng), đọc JSON
                         API nhúng trong <script id="ng-state">; route /api/rates/deposits ghi lý do vào trường fallback
  bankreports.py         nơi duy nhất gọi Vietnam Bank Reports (trang tĩnh, window.RAW): số BCTC quý 27 ngân hàng ->
                         rates.bank_yields (lợi suất tài sản sinh lời, chi phí vốn, NIM) cho /api/rates/banks; giữ 6 giờ
  filters.py, indicators.py  bộ lọc (engine, giá trong phiên VPS) và công thức bản Python
  filter_criteria.py     danh mục tiêu chí lọc ba nhóm Kỹ thuật, Cơ bản, Dòng tiền và bộ lọc mẫu (docs/bo-loc-va-tin-hieu.md);
                         INDICATORS: chỉ báo biểu đồ -> tiêu chí (tab Nhóm chỉ báo)
  saved_filters.py       bộ lọc đã lưu (instance/saved_filters.json), dùng cho trang Bộ lọc, Tín hiệu, Quản lý danh mục; đó là bản
                         của admin, client có file riêng instance/users/u<id>/saved_filters.json (SavedFilterBook)
  scan_lock.py           khóa giữa các server dùng chung một kho: quét tín hiệu không chạy trùng (nguyên nhân mã bị lặp, 31/12/2026)
  sector_board.py        hai tab trang Nhóm ngành; strength_now() cho tab Phân hóa của Quản lý danh mục
  signals.py             trang Tín hiệu (/tin-hieu): luôn tự động (không cấu hình, không quét tay), quét định kỳ điểm mua Ichimoku,
                         gia tăng, cắt lỗ giá vào − 4% (stop_of), xem giá DNSE mỗi phút (watch_live); bảng signal_entries (khóa id,
                         một mã nhiều mục), lịch sử thay đổi signal_events; ô báo trong trang do signal-watch.js
  ai_forecast.py         đường Dự đoán AI (đường tím) của Ichimoku dự phóng trên web: chạy đúng code trang backtest
                         (mo_phong_backtest.ai_of, cung_cau.py) trên nến của /api/history, /api/forecast/ai trả về; web chỉ vẽ
  ichimoku_tp.py         Ichimoku Trịnh Phát theo tài liệu ITP: 5 chiến lược mua, cổng Chikou thoáng, luật thoát, mục tiêu
                         (target_of: cản cứng > đỉnh gần nhất > nhịp đo) (hàm thuần); cuối file (28/12/2026, chỉ bộ lọc dùng):
                         5 chiến lược bán, Khách sạn, định thời gian, 5 bước, khung tuần (tiêu chí itp_*)
  trade_levels.py        mốc giá thuần: trendline, hỗ trợ cứng, dao găm, VPVR, mây/Kijun, mục tiêu mục gia tăng
  os_notify.py           nơi duy nhất hiện thông báo Windows từ server (PowerShell + WinRT toast); chỉ signals.start (run.py) gắn
  llm.py                 nơi duy nhất gọi NVIDIA, Gemini (mô hình của trợ lý AI); báo số token qua tham số usage
  assistant.py           trợ lý AI: danh sách model, ngữ cảnh gửi mô hình, chạy nền, lịch sử chat (riêng từng tài khoản: owner)
  auth.py                tài khoản, mật khẩu, JWT access token + refresh token (DB chỉ giữ băm), duyệt/khóa, admin cuối không khóa được
  permissions.py         CATALOG: mục page.*, api.*, ind.* admin cấp cho client; show.* (từng chỉ báo, dự phóng) có sẵn, admin tắt được (DB ghi off:show.x); endpoint -> mục; công tắc chung, cấp sẵn khi duyệt
  user_settings.py       cài đặt giao diện (localStorage stockboard.*) lưu theo tài khoản; js/settings-sync.js là phía trình duyệt
  ai_quota.py            hạn mức token trợ lý AI mỗi ngày (giờ VN), admin không giới hạn; hết thì QuotaError -> 429
  google_oauth.py        nơi duy nhất gọi Google (đăng nhập bằng Google, authorization code + PKCE)
  wyckoff.py             số liệu Wyckoff tính sẵn cho trợ lý (sóng, nến KL lớn, so với VNINDEX); phương pháp ở docs/wyckoff-knowledge-base.md
  price_action.py        số liệu Price Action tính sẵn cho trợ lý (đỉnh đáy xoay, cấu trúc, vùng thanh khoản, quét/lấy rồi đi tiếp, B1–B5); phương pháp ở docs/price-action-knowledge-base.md
  portfolio_rules.py     trang Quản lý danh mục: MỌI con số quy tắc (tham số mốc hỗ trợ, tín hiệu phụ, mức tín hiệu; tiểu khoản,
                         ký quỹ 50%, T+2.5, khung hạn mức mặc định, chế độ thị trường, Sharpe); file khác chỉ đọc từ đây
  portfolio.py           quản lý danh mục: phép tính THUẦN (tín hiệu từng mã từ nến ngày, mức tín hiệu theo cắt lỗ của khách, gộp tổng hợp)
  portfolio_risk.py      quản lý danh mục, phép tính THUẦN thêm 28/12/2026 (ảnh mẫu bảng PMS/RMS): NAV, sức mua, Heat, tỷ trọng NAV,
                         ngành, cảnh báo, chế độ theo VNINDEX, gợi ý KL, T+2.5, giá vốn khi mua bán, hiệu suất từ ảnh chụp NAV
  portfolio_spread.py    quản lý danh mục, phép tính THUẦN tab Phân hóa: beta, biến động, hơn VN-Index, top 3, số mã hiệu dụng; tham số ở portfolio_rules.py
  portfolio_io.py        nhập / xuất Excel danh mục (plan xem trước, apply ghi cả lượt hoặc không ghi gì); xlsx_lite.py đọc ghi .xlsx không cần thư viện
  clients.py             quản lý danh mục: database (clients có tiền 2 tiểu khoản, client_positions theo tiểu khoản, client_trades sổ
                         lệnh, client_nav_snapshots ảnh chụp NAV mỗi phiên, portfolio_symbol_notes, portfolio_tasks), gom bảng tổng;
                         khung hạn mức ở instance/portfolio_limits.json (PortfolioLimits, app.extensions["portfolio_limits"]);
                         VNINDEX qua history (giữ INDEX_TTL); autoupdate chụp NAV sau bước nến ngày
app/routes/portfolio.py  trang /quan-ly-danh-muc (trang quản trị), đăng nhập /api/portfolio/*, /api/portfolio/board, /api/clients...,
                         /api/clients/<id>/trades, /api/clients/<id>/sizing, /api/client-trades/<id>, /api/portfolio/tasks,
                         /api/portfolio/limits, /api/portfolio/performance, /api/portfolio/nav/snapshot
app/static/js/           common.js, realtime.js dùng chung; mỗi trang một file; indicators/ mỗi chỉ báo một file
ichimoku_forecast/       script backtest chạy riêng, không đụng database
loc_backtest/            backtest bộ lọc (31/12/2026): tinh_diem.py (~25 phút, chỉ đọc kho) rồi danh_gia.py (do: dò tổ hợp, bang: bảng BACKTEST);
                         du_lieu/ là file sinh ra, không commit, không đọc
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
| `indicators/ichimoku-forecast.js` | `ichimoku_forecast/mo_phong_backtest.py` (cùng công thức); cuối `compute` gọi `TongHop.outlook` (tong-hop.js) khi có `ctx.closes`; mũi tên giá (`destinations`, `CALIB`, `MEASURED`) chỉ có ở bản web, là số đo: đổi cách tính thì đo lại; từ 28/12/2026 biểu đồ vẽ đường Dự đoán AI (`aiPath`, `aiBand`, từ `ctx.ai()`) thay mũi tên giá và vùng vận động (vẫn tính, không vẽ), và mũi tên trắng uy tín `trustArrow` (học máy tin cao, `TRUST_MIN` phải bằng script); `def.sections` (bảng ⚙) phải chứa mọi tham số và plot (test kiểm) |
| `ichimoku_forecast/cung_cau.py`, `ai_of` của `mo_phong_backtest.py` (đường Dự đoán AI) | Web dùng chung qua `services/ai_forecast.py` (`/api/forecast/ai`): đổi đường thì đường tím trên web đổi theo; số đo `AI_MEASURED` trong `ichimoku-forecast.js`, `MEASURED` của skill `du-doan-gia`, phụ lục tài liệu công thức phải đo lại; đổi khóa trả về của `ai_of` thì sửa `ai_forecast.py`, `aiShapes`, `tests/test_ai_forecast.py`; đổi `project` (và `verdict`, `side_bars`, `travel`) thì sửa `ichimoku_forecast/cung_cau.js` theo (trang backtest dựng lại đường khi có hình vẽ tay, `tests/test_cung_cau_js.py` so hai bản); đổi thứ tự khóa `ai` của `pack` thì sửa `aiAt`, `rebuild` trong `TEMPLATE` |
| `indicators/tong-hop.js` (phần Tổng hợp của Ichimoku dự phóng: phiếu, ngưỡng, ô nhỏ `def.card`) | `tests/js/tong-hop.test.js`; nhóm chỉ báo trong `groupRows` theo `GROUPS` của `groups.js`; số đo ghi ở đầu file và `README.md` phải đo lại nếu đổi luật; plot `aiPath`, `aiBand`, `trustArrow`, `outlook` phải có trong `priceOnly` và nút Giá của `chart-groups.js`; dòng gửi trợ lý: `card.rows` → `ChartPage.outlookRows` → `clean_view` (`outlook`) |
| `indicators/hoc-may.js` (học máy dự phóng: bảng đặc trưng, đọc mô hình) | Trình duyệt và `hoc_may/dac_trung.js` dùng chung file này: đổi đặc trưng (cột, công thức, làm tròn) thì phải chạy lại `hoc_may/dac_trung.js` rồi `huan_luyen.js`, mô hình cũ khác cột sẽ không đoán; `hoc-may-model.js` là file sinh ra, không sửa tay; dùng hàm của `tong-hop.js` (`prepare`, `wyckoffRows`, `paRows`, `groupRows`, `flowRows`): sửa chúng là đổi đặc trưng; cây gọn phải đọc giống `hoc_may/lib.js`; bộ lọc khung lớn `blocked`, `frames` (VNINDEX, mây Tuần) phải giống cột `market`, `weekCloud` của bảng và cách đo trong `huan_luyen.js`, `kiem_tra.js`; `tests/js/hoc-may.test.js` |
| `ITEMS`, `GROUPS` trong `indicators/groups.js` | cùng tên trong `mo_phong_backtest.py`, bảng nhóm trong `README.md` (`js/groups.js` là trang Nhóm ngành, không liên quan) |
| `rrg_series`, `quadrant` trong `rrg.py` | `mo_phong_backtest.py` import hai hàm này |
| `pivots`, `structure`, `zones`, `levels` trong `price_action.py` | `indicators/smc.js` (CHoCH, BOS, OB vẽ trên trang backtest, cùng số; `levels` chưa có bản JS), `tests/js/smc.test.js`; Dự đoán AI (`ai_of`) và skill `du-doan-gia` dùng cả bốn hàm |
| Tên nhóm trong `groups.py` | `SECTOR_COLORS` trong `rrg.js`; chạy lại `refresh-groups` rồi `refresh-sectors`; mã `NGANH:...` của nhóm đổi theo (link, tab đã lưu hỏng) |
| `Candle`, `Symbol`, `Fundamental` | migration, `store.py` (danh sách cột ghi), `collector.py` |
| Trường trả về của `/api/stream` | `realtime.js` (hàm `overlay`), `board-core.js` (`withQuote`), `history-chart.js`, `screener.js`, `symbol.js` |
| Biến trong `config.py` | `.env.example` |
| Tiêu chí, `PRESETS` trong `filter_criteria.py`; trường trả về của `filters.run` | `INDICATORS` (tab Nhóm chỉ báo), `saved_filters.py` (bộ lọc đã lưu chứa id tiêu chí: đổi id thì bộ đã lưu hỏng, báo 400), `portfolio.js` (`filterMark` đọc `tracked`), `filter.js`, `signals.py` (đọc `items`, `tracked`, `checks`, `score`, `liquidity`, `support`, `resistance`, `extra`; `GROUP_PRESETS` dùng id mẫu `group_*`), `tests/test_filters.py`, `docs/bo-loc-va-tin-hieu.md` |
| Điều kiện của bốn mẫu `bt_*`, luật thoát hoặc phí trong `loc_backtest/` | chạy lại `danh_gia.py bang` rồi sửa `BACKTEST` (`filter_criteria.py`), số trong chú thích `TESTED_PRESETS` (`signals.py`) và mục 7 của `docs/bo-loc-va-tin-hieu.md`; mẫu mới phải qua cả hai giai đoạn (`test_tested_presets_carry_measured_results`) |
| Trường trả về của `/api/filter/symbol/<ticker>` (`filters.symbol_presets`), `/api/signals`, `/api/commodities` | `signal-panel.js` (mục Tín hiệu, Hàng hóa của thanh bên phải trang biểu đồ) |
| `Theme.chart` trong `common.js` | `chart-background.js` ghi đè getter này ở trang biểu đồ (màu nền người dùng chọn, `stockboard.chartBg`); màu trả về phải là `#rrggbb` |
| Mục trong `TABS` của `chart-display.js` (⚙ Hiển thị) | `chart-cell.js` (`colors`, `dressPrice`, sự kiện `chartdisplay`), `chart-indicators.js` (`display`, `hasLabel`, `PLAIN` cho trang backtest), lớp `data-show` trong `style.css`, `tests/js/display.test.js`; mặc định phải giữ biểu đồ như khi chưa có bảng; trục giá tắt được nên hỏi bề rộng trục phải xem `options().visible` trước |
| `plan`, tên cột trong `portfolio_io.py` | `portfolio.js` (hộp nhập file đọc `plan`), `tests/test_portfolio_io.py`; nhập file là nạp/rút (flow) như sửa tay, không phải lệnh mua bán |
| `FALLBACKS` trong `assistant.py` (model bị từ chối hoặc quá tải thì thử model kế) | `tests/test_assistant.py`; chỉ thử khi chưa có chữ nào về, ghi model thật vào `msg.model` và lý do vào `note` |
| Trường `entries` của `/api/signals` (khóa là `id` mục, không phải mã) | `signal-core.js` (`keyOf`, `diff`), `signal-watch.js` (đổi cách khóa thì đổi tên `SEEN_KEY` để khỏi báo lại mục cũ), `signals.js`, `tests/js/signals.test.js` |
| `trade_levels.py`, tiêu chí `entry_*`, `BUY_SPEC`/`ADDON_SPEC` của `signals.py` | `docs/cong-thuc-chi-bao-ky-thuat.md` (phụ lục điểm mua), `docs/bo-loc-va-tin-hieu.md` mục 5, `tests/test_trade_levels.py`, `tests/test_signals.py`; `volume_profile` khớp `vpvr.js` |
| `ichimoku_tp.py` (`DEFAULTS`, chiến lược, `exit_check`, `target_of`), tiêu chí `ichimoku_tp` | `_exit`, `_fill_ichi`, `exit_rule`, `rules()` của `signals.py` (cùng luật thoát; cắt lỗ trang Tín hiệu là `stop_of`, không theo tài liệu); `tests/test_ichimoku_tp.py`, `tests/test_signals.py`; bảng số đo ở `docs/bo-loc-va-tin-hieu.md` mục 5 là của ngưỡng hiện tại: đổi ngưỡng thì đo lại; ngưỡng do người dùng chốt, không tự chỉnh |
| Chữ thông báo `SignalCore.message` (signal-core.js) | `os_messages` trong `signals.py` (thông báo Windows viết cùng kiểu), `tests/test_signals.py` |
| `portfolio.py`, `clients.py`, `portfolio_rules.py`, `portfolio_risk.py` (trang Quản lý danh mục, thiết kế người dùng chốt 26/12/2026, thêm tiền, sổ lệnh, tab Rủi ro & hiệu suất 28/12/2026) | `tests/test_portfolio.py`, `tests/test_clients.py`, `tests/test_portfolio_risk.py`; sửa tay tiền, dư nợ, KL là nạp/rút (flow), lệnh Mua/Bán thì không: đổi luật này thì lợi nhuận theo thời gian sai; ngày ảnh chụp NAV là phiên mới nhất của cả kho (`store.latest_times`); câu cảnh báo (`portfolio_risk.warnings`) chỉ chứa %, ô AI gửi nguyên văn nên không được thêm tiền vào; khung hạn mức thay trần cố định cũ (bỏ `CAP_*`), AI đọc khung này; tham số chỉ báo phải trùng `ITEMS` của `indicators/groups.js`; thủng cắt lỗ chỉ báo, KHÔNG tự xóa mã khỏi danh mục; đặt `PORTFOLIO_PASSWORD` thì cần đăng nhập, chưa đặt thì không hỏi; `js/portfolio.js` nhận danh sách mức tín hiệu, trạng thái việc từ `/api/portfolio/session`; không dùng bộ lọc tín hiệu (người dùng bỏ 26/12/2026; ô `pf-saved-filter` là bộ lọc đã lưu của trang Bộ lọc, người dùng yêu cầu cùng ngày, chỉ đánh dấu ✓/✗ cạnh mã), đầu trang là ô tra cứu chạy ở trình duyệt trên dữ liệu đã tải; tab Từng khách chọn khách bằng ô gõ có danh sách thả xuống, dòng 5 khách gần đây, ghim sao và 5 màu ưu tiên (xanh lam → đỏ → vàng → xanh lá → tím, tăng dần) lưu ở localStorage (`stockboard.portfolio.marks`, `stockboard.portfolio.recent`), chưa có cột database |
| `portfolio_ai.py` (ô Trợ lý danh mục, người dùng chốt 27/12/2026: một ô AI ở cột phải trang Quản lý danh mục) | `PORTFOLIO_PROMPT` là bản rút gọn của `docs/quan-tri-danh-muc-knowledge-base.md`; dùng chung `AssistantService` qua `register_kind` (ticker `DANHMUC:...`, không đụng `SYSTEM_PROMPT`); hàm lọc chỉ gửi mã khách, mã CP, ngành, số %, chữ tín hiệu do phần mềm sinh, KHÔNG gửi khối lượng, giá vốn, tiền, ghi chú; `tests/test_portfolio_ai.py`; API `/api/portfolio/ai/...` qua `admin_api`, API `/api/assistant/...` không trả chat loại này |
| `MODELS`, `SYSTEM_PROMPT`, `build_context` trong `assistant.py` | `tests/test_assistant.py`; model mới phải đo thử với ngữ cảnh thật (Nemotron cần tắt suy nghĩ, xem `llm.py`) |
| Phần Price Action của `SYSTEM_PROMPT`, `price_action.py` (đỉnh xoay N = 3, quét, dịch chuyển, chuỗi B1–B5) | `docs/price-action-knowledge-base.md` (bản gốc, prompt là bản rút gọn), `tests/test_price_action.py`; cùng định nghĩa với `indicators/tong-hop.js` (ô Tổng hợp trên biểu đồ) |
| Phần Wyckoff của `SYSTEM_PROMPT`, `wyckoff.py` (ngưỡng, sóng, so với VNINDEX) | `docs/wyckoff-knowledge-base.md` (bản gốc, prompt là bản rút gọn), `tests/test_wyckoff.py`; VNINDEX lấy ở `_assistant_market` trong `api.py`, chỉ khung Ngày |
| Trường `view` gửi trợ lý (`assistant-core.js`) | `clean_view` trong `assistant.py`, `tests/js/assistant.test.js` |
| `get candles()` của `chart-cell.js`, `window.ChartPage` của `history-chart.js` | `assistant.js` đọc hai chỗ này để dựng ngữ cảnh |
| Trường trả về của `/api/panel/*`, `stock_panel.py` | `stock-panel.js`, `tests/test_stock_panel.py` |
| Sự kiện `symboldata` (`symbol.js`), `chartinfo` (`history-chart.js`) | `stock-panel.js` (thanh Thông tin, gồm cả bảng Thông số cũ) |
| `setOpen`, `window.SidePanel`, sự kiện `sidepanel` của `stock-panel.js`; nút `data-side` trong `symbol.html` | `assistant.js` (mục Trợ lý AI của thanh bên phải), `tests/test_assistant.py` (thứ tự nút) |
| `FEEDS`, `NOT_TICKERS`, `GROUP_KEYWORDS`, trường trả về của `/api/news*` (`services/news.py`) | `tests/test_news.py`; `news-core.js` (`itemHtml` đọc `title`, `link`, `summary`, `image`, `published`, `source`, `topic`, `kind`, `files`, `also`, `symbols`), `news.js`, `news-panel.js` (`FILINGS` theo chữ của `VND_KINDS`), `tests/js/news.test.js`; feed mới phải đo lại giờ đăng (`parse_time`) và tốc độ tải; tên nhóm trong `GROUP_KEYWORDS` phải trùng `groups.py` |
| Nút `data-side` trong `symbol.html` (Tin tức ngay dưới Trợ lý AI) | `tests/test_assistant.py` (thứ tự nút), `news-panel.js`, danh sách mục mở lại được trong `state.open` của `stock-panel.js` |
| `ITEMS`, `OMO_SERIES`, `CURVES` trong `rates.py` (khóa của `CURVES` phải có trong `ITEMS`); trường trả về của `/api/rates*` (gồm `deposit_board`: summary, source, fallback) | `rates.js`, `tests/test_rates.py`, `tests/test_rate_sources.py`; `stockbiz.py` và `cafef.py` phải trả cùng dạng; mã chuỗi (sid) phải đo lại trên trang Dữ Liệu Kinh Tế (sai mã thì dòng trống, lịch sử 502); mã `MACRO_ITEMS` đo lại bằng `daily_history` trước khi thêm (symbol_error thì dòng Vĩ mô trống) |
| Danh sách chỉ số trong `market_index.py` | `tests/test_market_index.py`; đo lại tên mã ở DNSE, VNDirect, TradingView trước khi thêm (mã sai trả rỗng, không báo lỗi) |
| `indexes`, `top` của `board.py`, `board_index_fields` (vps.py, khác `index_fields` của RRG) | `indexCard`, `marketCards`, `drawTops` trong `board.js`; KL, GT của dải chỉ số phải GỒM thỏa thuận như bảng công ty chứng khoán; `tests/test_board.py` |
| `FIELDS`, `read` của `board.py`; `row_fields` (ssi.py), `board_fields` (vps.py): hai hàm phải trả cùng khóa | `board.js` (`COLUMNS` đọc theo tên trường), `board-core.js`, `tests/test_board.py`, `tests/js/board.test.js`, `FakeSsi` trong `tests_ui/conftest.py`; đơn vị VPS khác nhau theo loại mã (`BOARD_UNITS`); `--bd-row` trong `board.css` phải bằng `ROW_HEIGHT` |
| Khóa `stockboard.watchlists`, hàm của `watchlist.js` | `board.js`, `screener.js`, `symbol.js`, `stock-panel.js`, `tests/js/watchlist.test.js` |
| `MoodCore` trong `home-mood.js` (`dial`, `moved`, `COLORS`: đồng hồ tâm lý trang chủ) | Ảnh bản tin dùng chung: `moodHtml` và CSS `.hm-dial` trong `#bt` của `home-report.js`; màu cung ở `--dial-*` của `home.css` phải trùng `COLORS` (test kiểm); người dùng chốt 28/12/2026: màu đặc, không trong suốt, kim to, vạch phiên trước đậm và khác màu kim; `tests/js/home-mood.test.js`, `tests_ui/test_ui.py` |
| Brief, bố cục ảnh bản tin (`analyze`, `buildHtml`, `buildPages`, `buildShort` trong `home-report.js`) | `tests/js/home-report.test.js`, `doc-ma-nguon/references/frontend.md`; 01/01/2027: ô "Xuất ảnh bản tin ▾" chọn Ngắn (một ảnh 4:5 đúng 1080×1350, chỉ số quan trọng nhất) hoặc Dài (bản đủ chia hai ảnh, số mục liên tục); thêm mục vào bản đủ thì xem nó rơi vào ảnh nào (`LONG_SPLIT`); người dùng chốt 29/12/2026: thứ tự 9 mục + Phụ (Basis, chỉ con số) + Kết luận 3 phần (nhận định, điểm nhấn, quan điểm và hành động), số toàn thị trường, bỏ chú thích thừa, bỏ biểu đồ tròn tỷ trọng ngành; chốt 28/12/2026 vẫn giữ: không bản đồ nhiệt, Nhóm ngành in đủ ngành từ 1% giá trị khớp, tâm lý là 4 đồng hồ như trang (một hàng), không ghi nguồn; mốc và hành động là luật cố định (`levels`, `actions`), không phải dự báo; dựng thử PNG bằng `StockBrief.renderPng(StockBrief.analyze(số mẫu))` rồi xem ảnh |
| `whole_market`, `liquidity`, `surges`, `technicals` trong `services/home.py` (toàn thị trường = HOSE + UPCoM, cộng HNX tới khi HNX ngừng 28/12/2026) | Trang chủ (`home.js`: ô Toàn thị trường, đồ thị Thanh khoản) và ảnh điểm tin (`home-report.js`: `facts`, `paceChart`, `highlights`, `levels`) cùng đọc: đổi trường thì sửa cả hai, `tests/test_home.py`, `tests/js/home-report.fixture.js`; so thanh khoản luôn bằng KHỐI LƯỢNG vì nguồn không có giá trị khớp theo từng 5 phút; "tiền lớn vào / ra" là suy từ khung 30 phút khối lượng vượt thường lệ (`SURGE_RATIO`) kèm chỉ số đổi (`SURGE_MOVE`), không phải số đo dòng tiền thật |
| Thêm, đổi tên route (endpoint) | `CATALOG` trong `services/permissions.py`: route không thuộc mục nào thì client bị 403 (admin vẫn dùng được nên thử bằng admin không thấy); `test_every_endpoint_has_a_permission_place`; xem `references/backend.md` mục Đăng nhập |
| Thêm, bỏ một chỉ báo trong `js/indicators/` | mục `show.<id>` trong `CATALOG` của `permissions.py` (`test_every_chart_indicator_can_be_switched_off`) |
| Phần dự phóng của Ichimoku (`forecastPlots`, `forecastParams`, `ctx.project`) | cờ `project` và `turn` trong `chart-indicators.js` (chỉ nút Dự phóng bật), `forecastOf` trong `history-chart.js`, `sourceOf` trong `chart-groups.js`; test giao diện `test_forecast_lines_only_come_from_the_forecast_menu` |
| Id nhóm trong `GROUPS` của `indicators/groups.js` | mục `ind.<id>` trong `CATALOG` của `permissions.py` (`test_catalog_is_consistent_with_indicator_groups_of_the_chart`) |
| `SKIP` trong `services/user_settings.py` (khóa localStorage không đồng bộ theo tài khoản) | `SKIP` trong `js/settings-sync.js` (cùng danh sách) |
| Trường trả về của `/api/admin/*` (`_detail` trong `routes/admin.py`, `auth.user_dict`, `permissions.catalog`) | `js/admin.js` (trang Quản trị đọc `status_name`, `role_name`, `ai`, `section`, `granted`, `default_grant`, `needs`, `clients`...), `tests_ui/test_auth_ui.py` |
| Bảng, cột của `User`, `RefreshToken`, `UserSetting`, `AiUsage`... | migration, `delete_user` trong `services/auth.py` (xóa dữ liệu riêng), `tests/test_auth.py` |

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
