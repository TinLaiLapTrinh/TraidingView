# Bản đồ backend

## Khung ứng dụng

| File | Vai trò | Điểm chính |
|---|---|---|
| `run.py` | Điểm chạy | `check_database()` thử kết nối DB và dừng nếu sai cấu hình, rồi `app.run` |
| `app/__init__.py` | `create_app()` | Chọn DB (`resolve_database_uri`), tạo service vào `app.extensions`, đăng ký blueprint, CLI, error handler. `database_label` in chuỗi kết nối đã che mật khẩu |
| `app/config.py` | `Config` | Mọi biến môi trường và mặc định; `_csv_set` đọc danh sách sàn |
| `app/models.py` | Schema | `Symbol`, `Candle`, `SignalCache` (chưa dùng), `Fundamental` |
| `app/cli.py` | Lệnh `flask ...` | Xem bảng CLI |

`app.extensions`: `tradingview` → `TradingViewClient`, `history` → `HistoryClient`, `dnse` → `DnseStream` hoặc `None`, `dnse_chart` → `DnseChartClient` (nến 1 giờ, không cần key), `vps` → `VpsFeed` hoặc `None`, `rrg` → `RrgService`.

## Bảng DB

| Bảng | Khóa | Nội dung | Ghi bởi |
|---|---|---|---|
| `symbols` | `ticker` (`HOSE:FPT`) | mã trần, sàn, loại, tên, `group_name`, `active` | `refresh-universe`, `refresh-groups` |
| `candles` | (`symbol`, `time`) | nến ngày, giá điều chỉnh (đồng), mã trần | `refresh-candles` |
| `fundamentals` | `ticker` | P/E, P/B, vốn hóa, ngành, ROE... bản mới nhất | `refresh-fundamentals` |
| `signal_cache` | (`filter_key`, `date`) | để dành, chưa có code dùng | không có |

Migration: `70016b2e2981_` (bảng gốc) → `6064503c1db4_add_fundamentals_table` → `a1c3e5f7b902_add_symbol_group_name`.
Khung Alembic (`migrations/env.py`, `alembic.ini`, `script.py.mako`, `README`) là mặc định của Flask-Migrate.

## Routes

`app/routes/pages.py`: `/`, `/filter`, `/nhom-nganh`, `/rrg`, `/symbol/<ticker>`. Trang chi tiết chọn `chart_mode`: `history` (sàn VN), `widget` (nhúng TradingView), `link` (widget bị chặn).

`app/routes/api.py` (tiền tố `/api`):

| Endpoint | Hàm | Dữ liệu từ |
|---|---|---|
| `/markets` | `markets` | hằng `MARKETS` |
| `/screener` | `screener` | Việt Nam: VNDirect qua `home.price_board` (cả ba sàn, ~1.515 mã; VNDirect lỗi thì TradingView, có `fallback`); thị trường khác: TradingView + nhóm ngành từ DB |
| `/quotes` | `quotes` | TradingView |
| `/symbol/<ticker>` | `symbol` | TradingView + nhóm ngành từ DB |
| `/search` | `search` | TradingView |
| `/history/<ticker>` | `history` | VNDirect; khung giây → `_second_history` (DNSE) |
| `/groups` | `groups_list` | DB: `symbols`, `candles`, `fundamentals` |
| `/filter` | `filter_screen` | DB, qua `filters.price_cross_sma` |
| `/realtime` | `realtime_status` | trạng thái `DnseStream` |
| `/stream` | `stream` | SSE: sự kiện `quote`, `bar`, `status`; `bars` là danh sách `ticker@khung`, tối đa `MAX_BARS` cặp |
| `/rrg` | `rrg` | `RrgService.compute` |
| `/rrg/stream` | `rrg_stream` | SSE: sự kiện `rrg`, `rrg-error` |
| `/news` | `news_board` | `NewsService.board`: RSS các báo, lọc `group`, `source`, `q`, phân trang `offset`/`limit` |
| `/news/symbol/<ticker>` | `news_symbol` | `scope` company: `NewsService.company` (CafeF, VNDirect, bài báo nhắc mã); group (`NGANH:...`): `board(group=...)`; market (chỉ số): `board()` |

## Services

| File | Lớp / hàm chính | Ghi chú |
|---|---|---|
| `cache.py` | `TTLCache`, `Refresher` | Cache bộ nhớ có hạn, an toàn đa luồng; đầy thì xóa sạch. `Refresher`: làm mới ngầm (hết hạn thì trả bản cũ, nạp lại ở luồng nền, mỗi khóa một luồng; trong test chạy tại chỗ), dùng ở RRG (kho nến, VNINDEX, nến giờ), trang chủ (`_keep`, quá `STALE_GRACE` thì chờ), đuôi nến bộ lọc (chỉ khi cũ theo giờ; kho có nến mới thì chờ). `run.py` (`warm_up`) nạp trước đuôi nến, trang chủ, RRG, tin tức lúc khởi động |
| `tradingview.py` | `TradingViewClient`: `screener`, `scan`, `quotes`, `symbol`, `search` | `LIST_FIELDS`, `DETAIL_FIELDS` ánh xạ cột TradingView → field; `search` thêm chỉ số VN (`INDEXES`) và đưa mã VN trùng đúng từ khóa lên đầu |
| `history.py` | `HistoryClient`: `candles`, `list_stocks`, `ratios_latest` | `_daily_from_finfo`, `_parse_finfo` (ngày); `_fetch`, `_parse` (dchart) |
| `dnse.py` | `DnseStream`, `DnseRestClient`, `DnseChartClient`, `TradeTape`, `Subscriber` | Chi tiết bên dưới |
| `vps.py` | `VpsFeed`: `ensure_running`, `prices`, `index`, `version`, `status` | Một luồng nền `_thread_main` → `snapshot` (REST) → `_session` (WebSocket) |
| `rrg.py` | `RrgService.compute`, `rrg_series`, `composite_index` | Chi tiết bên dưới |
| `news.py` | `NewsService`: `latest`, `board`, `company`; hàm thuần `parse_feed`, `parse_time`, `parse_cafef_company`, `parse_vndirect`, `tag`, `dedupe` | Nơi đọc tin tức: RSS (`FEEDS`), tin doanh nghiệp CafeF; tin VNDirect qua `HistoryClient.news`. Hết `CACHE_TTL` thì trả bản cũ và đọc lại ở luồng nền. Gắn mã: `NOT_TICKERS`; nhóm: `symbols.group_name` + `GROUP_KEYWORDS` |
| `groups.py` | `GROUPS`, `assign`, `fetch_icb`, `refresh_groups`, `order_key` | Thứ tự gán: ETF → danh sách tay → tên công ty → ICB → ngành TradingView → "Khác" |
| `filters.py` | `price_cross_sma`, `_load_tails`, `_meta` | Bộ lọc duy nhất hiện có; `SMA_PERIODS` giới hạn chu kỳ |
| `indicators.py` | `sma`, `crossed_up`, `crossed_down` | Bản Python cho bộ lọc, khớp bản JS |
| `collector.py` | `refresh_universe_vn`, `refresh_universe`, `refresh_fundamentals`, `refresh_fundamentals_vnd`, `backfill_candles` | Chỉ CLI gọi |
| `store.py` | `_bulk_upsert`, `upsert_symbols`, `upsert_candles`, `upsert_fundamentals`, `active_symbols`, `move_listings`, `moved_tickers`, `listed_tickers`, `listing` | Upsert riêng cho MySQL và SQLite; `listing` là thông tin mã khi TradingView tra không ra |
| `home.py` | `HomeService` (các khối trang chủ, `price_board` cho Bảng giá Việt Nam, `stock_info` cho đầu trang mã TradingView không có), `stock_rows`, `board_page` | Giá phiên mọi mã từ VNDirect `session_prices`, giữ 30 giây trong phiên (`_stocks`) |

`app/routes/__init__.py`, `app/services/__init__.py`, `tests/__init__.py` để trống.

### `dnse.py` theo thứ tự trong file

1. Docstring: giao thức WebSocket, REST, đơn vị.
2. Ký: `ws_auth_message`, `rest_headers`.
3. Chuẩn hóa: `epoch_ms`, `trade_fields`, `secdef_fields`, `build_quote`, `bar_fields`.
4. Nến giây: `tape_trade`, `aggregate`, `TradeTape`.
5. `DnseRestClient`: `security_definition`, `latest_trade`, `trades`.
6. `Subscriber`: mỗi kết nối SSE một đối tượng, chỉ giữ giá mới nhất của mỗi mã.
7. `DnseStream`:
   - Công khai: `subscribe`, `unsubscribe`, `quote`, `bar`, `trade_bars`, `status`, `watched`, `close`.
   - Trạng thái: `_merge`, `_merge_bar`, `_tape_tick`, `_sync_tape`, `_load_snapshot`.
   - Luồng nền: `_main` → `_session` → `_handshake`, `_sync`, `_reader`, `_handle`.

### `rrg.py` theo thứ tự trong file

1. Docstring: công thức RS-Ratio, RS-Momentum.
2. Toán thuần: `_rolling_z`, `rrg_series`, `quadrant`, `weekly_last`, `forward_fill`, `composite_index`.
3. `RrgService`, phần nguồn: `_benchmark`, `_load_base`, `_benchmark_hourly`, `_hourly_closes`.
4. `compute` (cache theo tham số, có khóa) → `_compute`: chọn mã → ghép giá realtime → chỉ số ngành hoặc cổ phiếu → điểm RRG.
5. `_intraday_points`: khung Ngày nhưng đuôi lấy mẫu theo giờ giao dịch.

Khung: `H` (giờ), `D` (ngày), `W` (tuần). Ngưỡng: `MIN_GROUP`, `TOP_STRONG`, `RRG_MIN_VALUE`.

## CLI (`flask --app run.py <lệnh>`)

| Lệnh | Việc | Ghi DB |
|---|---|---|
| `refresh-universe` | danh sách mã + gán nhóm ngành | có |
| `refresh-groups` | chỉ gán lại nhóm ngành | có |
| `refresh-fundamentals` | dữ liệu cơ bản: TradingView, rồi lấp bằng VNDirect | có |
| `refresh-candles [--limit N] [--full]` | nến ngày | có |
| `dnse-watch FPT HPG [--seconds N]` | in giá realtime ra terminal | không |
| `db-info` | DB đang dùng, migration, số dòng | không |

Kho trống thì chạy: `db upgrade` → `refresh-universe` → `refresh-fundamentals` → `refresh-groups` → `refresh-candles --full`. Gán nhóm lại sau `refresh-fundamentals` vì bước gán có dùng ngành TradingView.

## Dự phóng Ichimoku (`ichimoku_forecast/mo_phong_backtest.py`)

Script độc lập, không thuộc app web, không dùng DB: lấy nến ngày và nến 15 phút qua `HistoryClient`, gộp thành 6 khung (15 phút, 1 giờ, 4 giờ, ngày, tuần, tháng), dự phóng `H` = 10 nến của mỗi khung (mây vẫn dịch tới `SHIFT` = 26), chạy lại từng nến quá khứ, xuất trang tự chứa vào `ichimoku_forecast/ket_qua/` (không commit): `mo_phong_backtest.html`, hoặc `ma_manh.html` khi chạy `--manh`. Chỉ dùng Python thuần.

1. Cách A, T: `project_flat`, `project_price`, `project_trend`. Cách N (nới đỉnh/đáy): `project_wide`, `LEAN`. Cách M (Tenkan, Kijun; mô phỏng từ giá cũ, có mây cản): `Series._cut_segments` tính sẵn mọi đoạn giá, `cloud_ahead`, `weigh`, `weighted_median`, `quantile`, `scenarios`, `lines_of`. Kịch bản giá: `marks_of` (mốc, kèm dải từ `bollinger`) → `aim_of` (vùng đích, `touch_of`, `meet_kijun`) → `plan_of` (xác suất) → `path_of`, `main_aim`; `chance_of` tính khả năng vượt dao găm. M, N và kịch bản giá cùng công thức với web. Hai bản được khóa với nhau bằng test cùng số ở cả hai bộ test.
2. Cách C: tín hiệu `Series._features`, hồi quy `Sums` → `solve_ridge` → `fit`.
3. `walk_forward`: đi từng phiên, chỉ dùng dữ liệu đã có tại phiên đó. Sửa hàm này thì phải kiểm lại bằng cách cắt dữ liệu tại ngày X: dự phóng ngày X không được đổi.
4. `--manh` → `pick_strong`: `rated_high` (điểm `Recommend.All` của TradingView, thanh khoản) rồi `strength` (so VNINDEX 3 và 6 tháng, góc RRG). Chọn theo sức mạnh hôm nay, nên backtest của nhóm này không chứng minh mã mạnh thì tăng tiếp.
5. `all_frames`: gộp khung. `calendar_frame` (tuần, tháng), `intraday_frame` (trong phiên), `unbroken` (bỏ phiên lẻ cũ). Chỉ giữ nến đã đóng.
6. `thin_cloud`, `zone_rows`: Kijun và mây mỏng của 5 khung (`ZONE_FRAMES`), tính trước rồi truyền vào từng khung (`Series.frames_at`), khớp theo giờ đóng nến `closed_at` để không nhìn trước tương lai; `pack_zones` đóng gói cho trang. `cloud_gap`, `trend`: khe mây, trendline, chỉ vẽ và chấm điểm.
7. `run_frame`: backtest một khung, chạy trong tiến trình riêng. `add_scores`, `summarize`, `score_gaps`: chấm điểm; `first_touch`, `score_scene` đối chiếu xác suất kịch bản với vùng bị chạm trước thật; `score_cross`, `score_pass` đối chiếu khả năng xuyên mây, vượt dao găm báo ra với kết quả thật.
8. `pack` và `TEMPLATE`: trang HTML. Mỗi khung là một khối gzip, chỉ giải nén khi mở. Nút "Thử đoán 10 phiên" (`TRY`; JS: `state.trial`, `setOpen`, `drawTrial`) che phần sau mốc rồi mở dần: chỗ nào vẽ hay đọc kết quả thật phải dừng ở `seen()`, không dùng `last()`; thẻ có giá mới nhất thì gắn class `spoil`.

## Test

| File | Phạm vi |
|---|---|
| `tests/test_api.py` | trang HTML, endpoint, kiểm tra tham số, lịch sử giá |
| `tests/test_history.py` | `HistoryClient`: đơn vị, giá điều chỉnh, phân trang, lùi nguồn |
| `tests/test_dnse.py` | chữ ký, đơn vị, đăng ký, nến giây, server giả, SSE |
| `tests/test_vps.py` | đơn vị, kết nối lại, bị chặn, server giả |
| `tests/test_rrg.py` | công thức, service với SQLite tạm, API và SSE |
| `tests/test_mo_phong_backtest.py` | dự phóng Ichimoku: gộp khung, nến chưa đóng, không nhìn trước tương lai, kịch bản giá và các mốc, dải Bollinger, mây mỏng đa khung, khe mây, trendline |
| `tests/test_db_config.py` | chọn DB, lệnh `db-info` |
| `tests/test_news.py` | đọc RSS và giờ đăng các báo, gắn mã và nhóm, bỏ trùng, tin theo mã, giữ bài cũ khi feed lỗi, API, trang `/tin-tuc` |
| `tests/js/indicators.test.js` | công thức mọi chỉ báo, dự phóng Ichimoku, trục thời gian, gộp tuần/tháng, vị trí, độ đậm, xếp nhãn, đọc bản lưu cũ |

Thư viện: `requirements.txt` (chạy), `requirements-dev.txt` (thêm pytest). Mẫu cấu hình: `.env.example`.
