# Bản đồ backend

## Khung ứng dụng

| File | Vai trò | Điểm chính |
|---|---|---|
| `run.py` | Điểm chạy trên máy cá nhân | `check_database()` thử kết nối DB và dừng nếu sai cấu hình, `start_background()` bật việc nền (tự cập nhật, quét tín hiệu, `warm_up`), rồi `app.run` |
| `wsgi.py` | Điểm chạy trên máy chủ (gunicorn sau proxy HTTPS) | Dùng lại `check_database`, `start_background` của `run.py`; `ProxyFix` để nhận IP và HTTPS thật của khách. Lệnh chạy ở đầu file; test: `tests/test_wsgi.py` |
| `app/__init__.py` | `create_app()` | Chọn DB (`resolve_database_uri`), tạo service vào `app.extensions`, đăng ký blueprint, CLI, error handler (`AuthError` → mã của nó, `QuotaError` → 429), `guard.install(app)`. `database_label` in chuỗi kết nối đã che mật khẩu |
| `app/config.py` | `Config` | Mọi biến môi trường và mặc định; `_csv_set` đọc danh sách sàn. Đăng nhập: `AUTH_ENABLED`, `JWT_SECRET`, `ACCESS_TOKEN_TTL`, `REFRESH_TOKEN_TTL`, `AUTH_COOKIE_SECURE`, `GOOGLE_*`, `ADMIN_EMAILS`, `AI_TOKEN_LIMIT` |
| `app/models.py` | Schema | `Symbol`, `Candle`, `SignalCache` (chưa dùng), `Fundamental`; tài khoản: `User`, `UserPermission`, `PermissionSetting`, `RefreshToken`, `UserSetting`, `AiUsage` |
| `app/cli.py` | Lệnh `flask ...` | Xem bảng CLI |

`app.extensions`: `tradingview` → `TradingViewClient`, `history` → `HistoryClient`, `dnse` → `DnseStream` hoặc `None`, `dnse_chart` → `DnseChartClient` (nến 1 giờ, không cần key), `vps` → `VpsFeed` hoặc `None`, `rrg` → `RrgService`, `saved_filters_users` → `SavedFilterBook` (bộ lọc đã lưu riêng từng client), `google` → `GoogleOAuth`.

## Bảng DB

| Bảng | Khóa | Nội dung | Ghi bởi |
|---|---|---|---|
| `symbols` | `ticker` (`HOSE:FPT`) | mã trần, sàn, loại, tên, `group_name`, `active` | `refresh-universe`, `refresh-groups` |
| `candles` | (`symbol`, `time`) | nến ngày, giá điều chỉnh (đồng), mã trần | `refresh-candles` |
| `fundamentals` | `ticker` | P/E, P/B, vốn hóa, ngành, ROE... bản mới nhất | `refresh-fundamentals` |
| `signal_cache` | (`filter_key`, `date`) | để dành, chưa có code dùng | không có |
| `users` | `id` | email (chữ thường, duy nhất), `password_hash` (rỗng nếu chỉ đăng nhập Google), `google_sub`, `role` admin/client, `status` pending/active/denied/disabled, `ai_token_limit` (rỗng = theo `AI_TOKEN_LIMIT`), `token_version` (tăng là mọi access token cũ hết hiệu lực), `settings_version` | `services/auth.py`, CLI `create-admin` |
| `user_permissions` | (`user_id`, `perm`) | mục admin đã cấp cho client (`page.*`, `api.*`, `ind.*`); mục hiển thị ghi ngược: dòng `off:show.<id>` là đã tắt | `permissions.grant`/`revoke`/`set_grants` |
| `permission_settings` | `perm` | công tắc chung `enabled`, `default_grant` (cấp sẵn khi duyệt); thiếu dòng là theo `CATALOG` | `permissions.set_switch` |
| `refresh_tokens` | `id` | chỉ lưu SHA-256 của refresh token, hạn, lúc thu hồi, trình duyệt, IP | `auth.issue_refresh`, `rotate_refresh`, `revoke_*` |
| `user_settings` | (`user_id`, `name`) | bản sao các khóa localStorage `stockboard.*` của từng tài khoản | `user_settings.save` |
| `ai_usage` | (`user_id`, `day`) | token trợ lý AI theo ngày giờ Việt Nam, số lần hỏi, cờ `estimated` | `ai_quota.record` |

Cột tên `perm`, `name` chứ không phải `key`: KEY là từ khóa của MySQL. `assistant_chats.user_id` là chủ chat (rỗng = chat từ trước khi có đăng nhập; `create-admin` lần đầu gán cho admin đó).

Migration: `70016b2e2981_` (bảng gốc) → `6064503c1db4_add_fundamentals_table` → `a1c3e5f7b902_add_symbol_group_name` → … → `c3e5a7b9d1f4_add_users_auth` (mới nhất: 6 bảng tài khoản, `assistant_chats.user_id`).
Khung Alembic (`migrations/env.py`, `alembic.ini`, `script.py.mako`, `README`) là mặc định của Flask-Migrate.

## Routes

`app/routes/pages.py`: `/`, `/filter`, `/nhom-nganh`, `/rrg`, `/symbol/<ticker>`. Trang chi tiết chọn `chart_mode`: `history` (sàn VN), `widget` (nhúng TradingView), `link` (widget bị chặn).

`app/routes/api.py` (tiền tố `/api`):

| Endpoint | Hàm | Dữ liệu từ |
|---|---|---|
| `/markets` | `markets` | hằng `MARKETS` |
| `/board`, `/board/views`, `/board/indexes`, `/board/top`, `/board/export` | `board`, `board_views`, `board_indexes`, `board_top`, `board_export` | Bảng điện Việt Nam (`services/board.py`): một bảng (`view`, `since`), danh sách rổ và ngành, dải chỉ số (VPS, gồm thỏa thuận), Top HOSE, file Excel |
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
| `/rrg/members` | `rrg_members` | `RrgService.members`: ngành, mã có trên RRG cho ô tra cứu |
| `/rrg/stream` | `rrg_stream` | SSE: sự kiện `rrg`, `rrg-error` |
| `/news` | `news_board` | `NewsService.board`: RSS các báo, lọc `group`, `source`, `q`, phân trang `offset`/`limit` |
| `/home/mood` | `home_mood` | `MarketMoodService.mood`: 4 đồng hồ tâm lý × 2 khung; chưa tính xong: 503 (`MoodError`) |
| `/home/derivatives` | `home_block` | `HomeService.derivatives` → `home.derivatives`: VN30F1M, tổng OI hợp đồng VN30, khối ngoại phái sinh theo phiên (VNDirect `derivative_prices`, `foreigns` mã `FU_HNX`), cộng từ sau đáo hạn; dùng cho ảnh bản tin |
| `/home/story`, `/home/market`, `/home/board`, `/home/depth` | `home_block` | `HomeService` (`services/home.py`): market có `rows` từng sàn và `total` (`whole_market`: HOSE + UPCoM + HNX nếu còn, kèm phiên trước, KL bình quân 20 phiên); story có `kpis` VN-Index, VN30 (kèm `basis` = `_basis`), khớp và tăng/giảm toàn thị trường, `technical` (`technicals`: MA20/50/200, đỉnh đáy 20 phiên, 52 tuần, 5 phiên gần nhất, từ `_long_history`); board có `impact` (tổng các mã đã chia phần lệch để bằng mức đổi thật của VN-Index, `fitted`, `IMPACT_FIT_MAX`), `flows` {foreign, prop: `flow_map` theo giá trị ròng từng mã; foreign_net, foreign_run, prop_date, prop_net}; depth có khối ngoại, tự doanh `FLOW_BARS` phiên. Tự doanh từng mã: `HistoryClient.proprietary_day` (phiên đã công bố). Nhịp hỏi nguồn trong phiên: `MARKET_TTL`, `STOCKS_TTL`, `BASIS_TTL`. Nến cuối của `/home/chart` VN-Index trong ngày được sửa bằng giá ô số (`end_at_price`) |
| `/home/liquidity` | `home_block` | `HomeService.liquidity` → `home.liquidity`: khối lượng khớp cộng dồn theo phút giao dịch (`trading_minute`, 270 phút, bỏ nghỉ trưa) toàn thị trường: `today`, `before` (phiên trước), `average` (TB `LIQUIDITY_AVG` phiên), so cùng giờ `pct`, `pct_avg`; chỉ cộng nến 5 phút đã đóng, phiên đã xong lấy KL chính thức; `surges` {in, out}: khung 30 phút khối lượng vượt thường lệ mà chỉ số đổi rõ |
| `/home/flow` | `home_flow` | `MarketMoodService.flow`: dòng tiền cộng dồn VN30, BLUECHIP, MIDCAP, SMALLCAP (`range` hoặc `from`/`to`) |
| `/panel/financials/<ticker>` | `panel_financials` | `financials.py`: tab Tài chính (5 quý, chỉ số, điểm, lưới lọc) |
| `/report/company/<ticker>` | `company_report` | `company_report.py` → `pdf_render.py`: tải PDF báo cáo doanh nghiệp |
| `/forecast/ai/<ticker>` | `forecast_ai` | đường Dự đoán AI (đường tím của Ichimoku dự phóng), khung Ngày: gọi thẳng hàm `history` (cùng bộ nến biểu đồ, cùng `adjust`) rồi `ai_forecast.py`; thiếu nến 503 |
| `/news/symbol/<ticker>` | `news_symbol` | `scope` company: `NewsService.company` (CafeF, VNDirect, bài báo nhắc mã); group (`NGANH:...`): `board(group=...)`; market (chỉ số): `board()` |

### Đăng nhập và phân quyền (`AUTH_ENABLED=1`, mặc định)

| File | Vai trò |
|---|---|
| `app/routes/guard.py` | `before_request` cho mọi request: nhận diện (Bearer → cookie `sb_access` → cookie `sb_refresh`, cấp lại access cookie ngay trong request) → endpoint công khai cho qua → chưa đăng nhập: trang chuyển `/dang-nhap?next=`, API 401 → chống CSRF (cookie + phương thức ghi: Origin/Referer phải cùng host) → kiểm quyền (`permissions.can`). Đọc lại user từ DB mỗi request nên khóa, đổi vai trò có hiệu lực ngay. Chưa `db upgrade`: API 503, trang về `/dang-nhap` kèm hướng dẫn. Context processor: `current_user`, `nav_allowed(endpoint)`, `boot` (bản cài đặt nhúng vào trang), `pending_users` (số tài khoản chờ duyệt, chỉ admin; số trên mục Quản trị). `owner_id()`: chủ dữ liệu riêng (chat AI). `AUTH_ENABLED=0`: không chặn gì, `is_admin()` luôn đúng |
| `app/routes/auth.py` | `/dang-nhap`, `/dang-ky`, `POST /api/auth/login` (cookie), `/api/auth/register` (chờ duyệt), `/api/auth/token` (OAuth2: grant password, refresh_token; lỗi kiểu RFC 6749), `/api/auth/logout` (`everywhere`), `/api/auth/me` (không trả `note`: ghi chú của admin), `GET/PUT /api/me/settings`, `/auth/google` + `/auth/google/callback` (PKCE, state trong session). `safe_next` chỉ nhận đường dẫn trong site |
| `app/routes/admin.py` | Chỉ admin (tiền tố endpoint `admin.`): trang Quản trị `/quan-tri` (`admin.html`, `js/admin.js`, thay việc bấm Swagger); duyệt/từ chối/khóa/xóa tài khoản, đổi vai trò, hạn mức token, cấp quyền, đăng xuất từ xa, xóa cài đặt; `/api/admin/catalog` (công tắc chung), `/api/admin/usage`; Swagger `/api/docs` (CDN jsDelivr + SRI) và `/api/openapi.json` (`build_spec` sinh từ url_map, tóm tắt lấy từ docstring, nhóm theo mục quyền). `AUTH_ENABLED=0`: mọi route của blueprint trừ Swagger trả 404 (không có `g.user`, và khỏi lộ danh sách email) |

## Services

| File | Lớp / hàm chính | Ghi chú |
|---|---|---|
| `cache.py` | `TTLCache`, `Refresher` | Cache bộ nhớ có hạn, an toàn đa luồng; đầy thì xóa sạch. `Refresher`: làm mới ngầm (hết hạn thì trả bản cũ, nạp lại ở luồng nền, mỗi khóa một luồng; trong test chạy tại chỗ), dùng ở RRG (kho nến, VNINDEX, nến giờ), trang chủ (`_keep`, quá `STALE_GRACE` thì chờ), đuôi nến bộ lọc (chỉ khi cũ theo giờ; kho có nến mới thì chờ). `run.py` (`warm_up`) nạp trước đuôi nến, trang chủ, RRG, tin tức lúc khởi động |
| `tradingview.py` | `TradingViewClient`: `screener`, `scan`, `quotes`, `symbol`, `search` | `LIST_FIELDS`, `DETAIL_FIELDS` ánh xạ cột TradingView → field; `search` thêm chỉ số VN (`INDEXES`) và đưa mã VN trùng đúng từ khóa lên đầu |
| `history.py` | `HistoryClient`: `candles`, `list_stocks`, `ratios_latest` | `_daily_from_finfo`, `_parse_finfo` (ngày); `_fetch`, `_parse` (dchart) |
| `dnse.py` | `DnseStream`, `DnseRestClient`, `DnseChartClient`, `TradeTape`, `Subscriber` | Chi tiết bên dưới |
| `vps.py` | `VpsFeed`: `ensure_running`, `prices`, `index`, `version`, `status` | Một luồng nền `_thread_main` → `snapshot` (REST) → `_session` (WebSocket) |
| `ssi.py` | `SsiClient.rows`, `row_fields` | Bảng giá SSI iBoard, đường dẫn đã thử ghi ở docstring |
| `board.py` | `BoardService`: `read`, `views`, `indexes`, `top`, `export` | `_source` làm mới bảng nguồn, `_plan` chọn nguồn cho từng bảng, `_store` đánh số dòng đổi |
| `commodities.py` | `CommodityService`: `snapshot`, `warm`; thuần: `delay_status`, `tv_row`, `series_row`, `sjc_row`, `compare_rows`, `board` | Trang Hàng hóa và mục Hàng hóa thanh bên phải (`/api/commodities`). `ITEMS` (43 mặt hàng, DN bán ra/mua vào), `GROUPS` (11 nhóm theo ngành, một mặt hàng có thể ở 2 nhóm, `main` đánh dấu nhóm chính), `COMPARE` (Thế giới ↔ VN quy ra đồng). Nguồn: `tradingview.futures` + `recent_daily` (đồ thị nhỏ, bỏ SHFE), `simplize.py`, `sjc.py`; nguồn lỗi thì giữ giá cũ, chấm đỏ "Mất kết nối" |
| `simplize.py`, `sjc.py` | `SimplizeClient.history`, `parse_chart`; `SjcClient.gold_bar`, `parse_prices`, `parse_time` | Giá hàng hóa trong nước (ngày/tuần) và vàng miếng SJC niêm yết |
| `sector_board.py` | `SectorBoard.board`, `charts`; thuần: `strength`, `weights_before`, `path` | Hai tab trang Nhóm ngành; giá phiên từ `home.session_stocks`, nến giờ từ `RrgService.hourly` |
| `portfolio_spread.py` | `symbol_metrics`, `book` | Tab Phân hóa trang Quản lý danh mục (beta, biến động, hơn VN-Index, độ tập trung), thuần |
| `portfolio_io.py`, `xlsx_lite.py` | `export`, `template`, `plan`, `apply`; `write`, `read` | Nhập / xuất Excel danh mục: `GET /api/portfolio/export`, `POST /api/portfolio/import` |
| `scan_lock.py` | `exclusive` | Khóa giữa các máy chủ dùng chung một kho: quét tín hiệu không chạy trùng (MySQL `GET_LOCK`, SQLite khóa file) |
| `rrg.py` | `RrgService.compute`, `rrg_series`, `composite_index` | Chi tiết bên dưới |
| `news.py` | `NewsService`: `latest`, `board`, `company`; hàm thuần `parse_feed`, `parse_time`, `parse_cafef_company`, `parse_vndirect`, `tag`, `dedupe` | Nơi đọc tin tức: RSS (`FEEDS`), tin doanh nghiệp CafeF; tin VNDirect qua `HistoryClient.news`. Hết `CACHE_TTL` thì trả bản cũ và đọc lại ở luồng nền. Gắn mã: `NOT_TICKERS`; nhóm: `symbols.group_name` + `GROUP_KEYWORDS`. `board(symbol=)` dùng `_company_data` (chung với `company`), mã kiểm với bảng symbols trước khi gọi nguồn. Lọc ở nguồn (đo 28/12/2026): RSS bỏ qua mọi tham số; CafeF nhận mã; VNDirect nhận mã, `newsGroup`, ngày (`HistoryClient.news(groups=)`) |
| `market_mood.py` | `MarketMoodService`: `mood`, `flow`, `warm`; hàm thuần `day_row`, `members_of`, `build_days`, `live_cell`, `frame_series`, `psy_series`, `ulcer_series`, `score_of`, `cumulative` | Tâm lý thị trường và dòng tiền trang chủ; điểm đồng hồ = PSY + Ulcer Index (người dùng chọn 27/12/2026). Công thức, nhóm, backtest: `docs/tam-ly-va-dong-tien.md`. Số từng phiên giữ ở `instance/market_mood.json`, phiên mới từ `FilterData.tails`, phiên đang chạy từ `HomeService.session_stocks` |
| `financials.py` | BCTC quý VNDirect (`KEYS` mã chỉ tiêu), tỷ lệ, `ttm`, điểm, lưới lọc | Tab Tài chính của thanh bên phải; số tự tính từ BCTC |
| `company_report.py` | gom dữ liệu (`financials`, kho, VNDirect) và `render` HTML slide 1280×720 theo skill ptcb | Báo cáo PDF tải về; dòng nguồn dưới mỗi khối; số của chính mã luôn là số tự tính |
| `pdf_render.py` | in HTML ra PDF bằng Chrome/Edge không giao diện (`BROWSER_PATH`) | Không thêm thư viện; test thay bằng bản giả |
| `ai_forecast.py` | `AiForecast.forecast`, `backtest`, `leg_text`, `closed_candles` | Đường Dự đoán AI cho web bằng đúng code trang backtest (`mo_phong_backtest`: `Series`, `forecast_at`, `ai_of`; nạp ở lần đầu cần tới); bỏ phiên đang giao dịch trước 15:00; giá ở phiên 1…26, dải ±kσ (`AI_SIGMA_K`, ±0,67σ), câu từng nhịp; giữ theo bộ nến (`TTLCache`). Không có nhịp học máy |
| `groups.py` | `GROUPS`, `assign`, `fetch_icb`, `refresh_groups`, `order_key` | Thứ tự gán: ETF → danh sách tay → tên công ty → ICB → ngành TradingView → "Khác" |
| `filters.py`, `filter_criteria.py` | `run`, `normalize_spec`, `symbol_presets`; `CRITERIA`, `PRESETS`, `BACKTEST` | Bộ lọc nhiều điều kiện; số đo quá khứ của từng mẫu lấy từ `loc_backtest/` |
| `indicators.py` | `sma`, `crossed_up`, `crossed_down` | Bản Python cho bộ lọc, khớp bản JS |
| `collector.py` | `refresh_universe_vn`, `refresh_universe`, `refresh_fundamentals`, `refresh_fundamentals_vnd`, `backfill_candles` | Chỉ CLI gọi |
| `store.py` | `_bulk_upsert`, `upsert_symbols`, `upsert_candles`, `upsert_fundamentals`, `active_symbols`, `move_listings`, `moved_tickers`, `listed_tickers`, `listing` | Upsert riêng cho MySQL và SQLite; `listing` là thông tin mã khi TradingView tra không ra |
| `home.py` | `HomeService` (các khối trang chủ, `price_board` cho Bảng giá Việt Nam, `stock_info` cho đầu trang mã TradingView không có), `stock_rows`, `board_page` | Giá phiên mọi mã từ VNDirect `session_prices`, giữ 30 giây trong phiên (`_stocks`) |
| `auth.py` | `register`, `authenticate`, `google_user`, `create_admin`, `claim_legacy`, `set_status`, `set_role`, `delete_user`; token: `issue_access`, `read_access` (JWT HS256, PyJWT), `issue_refresh`, `rotate_refresh`, `revoke_refresh`, `revoke_all`; `pending_count` (số chờ duyệt cho menu) | Khóa ký = SHA-256 của `JWT_SECRET` (hoặc `SECRET_KEY`); khóa là giá trị mặc định công khai (`PUBLIC_SECRETS`) thì dùng khóa ngẫu nhiên mỗi lần chạy app. Refresh token ngẫu nhiên, DB chỉ giữ băm. Sai mật khẩu: 5 lần/email, 20 lần/IP trong 15 phút (`FAILS`, bộ nhớ một tiến trình). Không khóa/hạ vai trò admin cuối cùng, không tự khóa mình. Đăng ký không xác minh email nên gắn Google lần đầu hoặc `create-admin` sẽ bỏ mật khẩu tự đăng ký và phiên cũ (`_drop_password`); mật khẩu do `create-admin` đặt thì giữ (`_password_from_cli`: có `approved_at`, không có `approved_by`) |
| `permissions.py` | `CATALOG` (mục `page.*`, `api.*`, `ind.*`, và `show.<id chỉ báo>`, `show.forecast`: mặc định ai cũng có, admin tắt riêng từng người, tắt `show.forecast` đóng luôn `api.forecast`: nhãn, mẫu endpoint fnmatch, `needs`, `default`, `grantable`), `key_for`, `can`, `allowed_keys`, `grant`, `revoke`, `set_grants`, `grant_defaults`, `set_switch`, `catalog` | Client dùng được mục khi: được cấp VÀ công tắc chung bật VÀ `grantable`. Endpoint không có trong danh mục thì client bị chặn. Cache 5 giây, `forget()` khi admin sửa |
| `user_settings.py` | `snapshot`, `current`, `save`, `clear` | Cài đặt giao diện theo tài khoản: khóa `stockboard.*` (trừ `SKIP`), giới hạn cỡ (`MAX_VALUE`, `MAX_TOTAL`, `MAX_KEYS`); `users.settings_version` + cookie `sb_sync` để chỉ nhúng bản cài đặt vào trang khi trình duyệt chưa có |
| `ai_quota.py` | `check`, `record`, `summary`, `history`, `estimate` | Hạn mức token trợ lý AI mỗi ngày (giờ Việt Nam), admin không giới hạn; mô hình không báo số token thì ước 3 ký tự = 1 token (`estimated`). Hết hạn mức: `QuotaError` → 429 |
| `google_oauth.py` | `GoogleOAuth`: `new_flow`, `authorize_url`, `user_from_code` | Nơi duy nhất gọi Google (authorization code + PKCE S256, lấy email ở userinfo) |
| `saved_filters.py` | `SavedFilters`, `SavedFilterBook` | Admin dùng `instance/saved_filters.json` (chung, chọn bộ lọc cho Tín hiệu, Quản lý danh mục); mỗi client một file `instance/users/u<id>/saved_filters.json`, không chọn bộ lọc dùng chung được |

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
| `create-admin EMAIL [--name] [--password] [--google-only] [--claim/--no-claim]` | tạo (hoặc nâng) tài khoản admin đang hoạt động; hỏi mật khẩu ẩn; admin đầu tiên nhận các chat AI cũ | có |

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
8. `cung_cau.js`: bản JavaScript của `cung_cau.project` (cùng số, `tests/test_cung_cau_js.py` so hai bản), nhúng vào trang (`PAGE_JS`, hằng số qua meta `cc`); trang dùng để dựng lại đường Dự đoán AI khi có hình vẽ tay (`aiRedo`, `drawnAt`, `rebuild` trong `TEMPLATE`; khóa `ai` của `pack` có thêm phần đầu vào: tốc độ, quãng nhịp, đích quay đầu, `stay` của vùng).
9. `pack` và `TEMPLATE`: trang HTML. Mỗi khung là một khối gzip, chỉ giải nén khi mở. Nút "Thử đoán 10 phiên" (`TRY`; JS: `state.trial`, `setOpen`, `drawTrial`) che phần sau mốc rồi mở dần: chỗ nào vẽ hay đọc kết quả thật phải dừng ở `seen()`, không dùng `last()`; thẻ có giá mới nhất thì gắn class `spoil`.

## Test

| File | Phạm vi |
|---|---|
| `tests/test_api.py` | trang HTML, endpoint, kiểm tra tham số, lịch sử giá |
| `tests/test_history.py` | `HistoryClient`: đơn vị, giá điều chỉnh, phân trang, lùi nguồn |
| `tests/test_dnse.py` | chữ ký, đơn vị, đăng ký, nến giây, server giả, SSE |
| `tests/test_vps.py` | đơn vị, kết nối lại, bị chặn, server giả |
| `tests/test_board.py` | bảng điện: đơn vị SSI và VPS, chỉ gửi dòng đổi, dự phòng, danh mục, thỏa thuận, API |
| `tests/test_rrg.py` | công thức, service với SQLite tạm, API và SSE |
| `tests/test_ai_forecast.py` | Dự đoán AI trên web: trùng đường `ai_of`, bỏ phiên đang giao dịch, cache, câu nhịp, API |
| `tests/test_cung_cau_js.py` | `ichimoku_forecast/cung_cau.js` dựng cùng đường với `cung_cau.project` (1.500 bộ đầu vào ngẫu nhiên, cần Node) |
| `tests/test_mo_phong_backtest.py` | dự phóng Ichimoku: gộp khung, nến chưa đóng, không nhìn trước tương lai, kịch bản giá và các mốc, dải Bollinger, mây mỏng đa khung, khe mây, trendline |
| `tests/test_db_config.py` | chọn DB, lệnh `db-info` |
| `tests/test_news.py` | đọc RSS và giờ đăng các báo, gắn mã và nhóm, bỏ trùng, tin theo mã, giữ bài cũ khi feed lỗi, API, trang `/tin-tuc` |
| `tests/test_market_mood.py` | tâm lý và dòng tiền: số từng phiên, nhóm, thành phần, vùng, phiên đang chạy, API (SQLite tạm, nguồn giả) |
| `tests/test_financials.py`, `tests/test_company_report.py` | BCTC, tỷ lệ, điểm; báo cáo PDF (dữ liệu mẫu `tests/fixtures/company_report_pnj.json`, PDF giả) |
| `tests/js/home-mood.test.js`, `tests/js/home-report.test.js`, `tests/js/finance.test.js` | đồng hồ tâm lý, ảnh bản tin (`ReportCore`, số thật phiên 25/12 trong `home-report.fixture.js`), tab Tài chính |
| `tests/js/indicators.test.js` | công thức mọi chỉ báo, dự phóng Ichimoku, trục thời gian, gộp tuần/tháng, vị trí, độ đậm, xếp nhãn, đọc bản lưu cũ |
| `tests_ui/test_ui.py` (`conftest.py`: máy chủ thử, nguồn giả) | giao diện bằng Chrome qua Playwright: mở mọi trang, bảng giá, biểu đồ, bộ lọc, tin tức, danh mục khách |
| `tests/test_auth.py` | đăng nhập, đăng ký, duyệt, khóa, OAuth2 token, cookie tự gia hạn, CSRF, quyền client, công tắc chung, menu, cài đặt đồng bộ, bộ lọc đã lưu riêng, chat AI riêng và hạn mức, Swagger, trang Quản trị (chỉ admin, số chờ duyệt trên menu, 404 khi tắt đăng nhập), ghi chú admin không lộ qua `me`, khóa ký không dùng mặc định công khai, Google (giả), `create-admin`; mọi `CATALOG` khớp route và `GROUPS` của `groups.js` |
| `tests/conftest.py` | đặt `AUTH_ENABLED=0` cho các test cũ (test đăng nhập tự bật lại) |
| `tests_ui/test_auth_ui.py` | máy chủ thử riêng có bật đăng nhập: chuyển về trang đăng nhập, menu theo quyền, cài đặt theo tài khoản, đăng xuất, đăng ký chờ duyệt; trang Quản trị: từ chối qua hộp xác nhận, duyệt kèm quyền đang tích, sửa quyền, công tắc chung; Swagger mở từ trang Quản trị |

CI: `.github/workflows/ci.yml` chạy ba bộ test khi đẩy code và khi mở PR.

Thư viện: `requirements.txt` (chạy), `requirements-dev.txt` (thêm pytest, pytest-playwright). Mẫu cấu hình: `.env.example`.
