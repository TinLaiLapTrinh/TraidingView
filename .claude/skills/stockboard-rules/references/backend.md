# Backend: route, CLI, database, cấu hình

## Thêm một endpoint

1. Đặt logic trong `app/services/`, hàm nhận tham số thường, không đọc `request`.
2. Trong `routes/api.py`: đọc tham số, kiểm tra, gọi service, `jsonify`.
3. Dùng lại các hàm có sẵn: `_int_arg` (số nguyên, tự kẹp trong khoảng), `_bool_arg`, `_optional_int_arg`, `_valid_ticker` (kiểm tra và viết hoa mã), `_attach_groups` (gắn nhóm ngành), `_sse`.
4. Docstring mở đầu bằng một ví dụ gọi thật: `GET /api/filter?type=price_cross_sma&period=5&direction=up`, rồi nêu đơn vị và ý nghĩa các trường.
5. Danh sách mã phải có giới hạn số lượng (`MAX_QUOTES`, `MAX_LIMIT`).

Import service hoặc model nặng có thể đặt trong thân hàm như code hiện tại.

### Exception thành mã HTTP

Xử lý tập trung ở `create_app()`:

| Ném | HTTP |
|---|---|
| `ValueError` | 400 |
| `TradingViewError`, `HistoryError` | 502 |
| `RrgError` | 503 |
| `AuthError` (`services/auth.py`) | mã mang theo (401 sai thông tin, 403 tài khoản chưa dùng được, 409 email đã gắn tài khoản Google khác, 429 sai quá nhiều lần), thêm trường `code`. Email đăng ký đã có là `ValueError` (400) |
| `QuotaError` (`services/ai_quota.py`) | 429: hết hạn mức token trợ lý AI trong ngày |
| Đường dẫn `/api/...` không tồn tại | 404 dạng JSON |

`DnseError` và `VpsError` **không** có handler chung: route gọi DNSE phải tự bắt và trả 502, như `_second_history`. Chưa có khóa DNSE thì `extensions["dnse"]` là `None`, trả 503.

Vì mọi `ValueError` đều thành 400, đừng để lỗi nội bộ (ví dụ `int("")` khi phân tích phản hồi của nguồn) lọt ra dưới dạng `ValueError`: người dùng sẽ bị báo là gửi tham số sai.

### Luồng SSE

Xem `/api/stream` và `/api/rrg/stream` làm mẫu:

- Kiểm tra tham số **trước** khi mở luồng, để còn trả được 400/503.
- Gửi dữ liệu đang có ngay khi mở, rồi gửi `: keep-alive` mỗi 15 giây khi im lặng.
- Đặt `Cache-Control: no-cache` và `X-Accel-Buffering: no`.
- Hủy đăng ký trong `finally` **và** trong `resp.call_on_close`. Trình duyệt đóng sớm thì `finally` không chạy.
- Gọi `db.session.remove()` sau mỗi lần tính, để luồng dài không giữ giao dịch database mở.

Mỗi người xem SSE giữ một luồng của server. Khi triển khai, chạy `wsgi.py` bằng gunicorn (lệnh ở đầu file) với đủ luồng và chỉ **một tiến trình**: mỗi tiến trình mở riêng một kết nối VPS và DNSE. Việc nền mới thêm vào `start_background` của `run.py`, `wsgi.py` gọi chung hàm đó.

## Đăng nhập và phân quyền

Từ 28/12/2026 (`AUTH_ENABLED=1`, mặc định): chưa đăng nhập thì chỉ mở được `/dang-nhap`, `/dang-ky` và các endpoint trong `PUBLIC` của `services/permissions.py`. Admin dùng mọi thứ; client chỉ dùng mục admin đã cấp. Chặn ở một chỗ: `before_request` của `routes/guard.py`.

- **Route mới phải thuộc một mục của `CATALOG`** (`endpoints`: tên endpoint Flask, cho phép `*` như `api.rate_*`). Không thuộc mục nào thì client nhận 403, admin vẫn dùng được, nên lỗi này không thấy khi thử bằng tài khoản admin. `test_every_endpoint_has_a_permission_place` bắt chỗ thiếu. Mục không phải trang còn phải thuộc ít nhất một trang (`needs` của trang, hoặc khai `page`): trang Quản trị bày quyền theo thư mục từng tab, thiếu thì admin không thấy mục đó (`test_every_item_sits_in_a_tab_of_the_admin_tree`). Chọn loại mục, ẩn ở giao diện, tài khoản đang có: `.claude/rules/quyen-admin.md`.
- Route chỉ admin: đặt trong blueprint `admin` (tiền tố endpoint `admin.`), hoặc mục có `grantable: False` (Quản lý danh mục, sửa Tín hiệu, sửa lịch sự kiện trang chủ: dữ liệu dùng chung, chưa tách theo người).
- Blueprint `admin` trả 404 khi `AUTH_ENABLED=0` (trừ Swagger, OpenAPI): khi đó guard không chạy, không có `g.user`. Trang Quản trị `/quan-tri` (`js/admin.js`) đọc thẳng JSON của `/api/admin/*`: đổi tên trường thì sửa cả JS và `tests_ui/test_auth_ui.py`. Ghi chú (`note`) của admin không trả cho chính người dùng (`/api/auth/me`).
- Trang, nút trong menu: `nav_item` tự ẩn mục chưa được cấp (`nav_allowed`). Script chỉ trang được cấp mới cần thì bọc `{% if nav_allowed('pages.<tên>') %}`.
- Dữ liệu riêng từng người: lấy chủ bằng `guard.owner_id()` (None khi tắt đăng nhập, để chạy như app một người dùng). Phần dùng chung mà chỉ admin được sửa: `guard.is_admin()`.
- Request ghi (POST, PUT, PATCH, DELETE) dùng cookie phải cùng Origin: `fetch` trong trang tự đạt; script ngoài dùng `Authorization: Bearer` (token từ `POST /api/auth/token`).
- Trợ lý AI: route tạo chat, hỏi tiếp gọi `check_ai_quota()` trước khi chạy; số token ghi trong `assistant._run` qua `ai_quota.record`.
- Khóa localStorage mới đặt tên `stockboard.*` là tự đồng bộ theo tài khoản (`services/user_settings.py`, `js/settings-sync.js`). Khóa tạm không nên đồng bộ thì thêm vào `SKIP` của `user_settings.py`.
- Test cũ chạy với `AUTH_ENABLED=0` (`tests/conftest.py`, `tests_ui/conftest.py`). Test đăng nhập (`tests/test_auth.py`, `tests_ui/test_auth_ui.py`) tự tạo app có bật.
- DB mới hoặc vừa thêm bảng: `db upgrade` rồi `create-admin EMAIL` (hỏi người dùng trước, ghi vào DB trong `.env`). Chưa có bảng `users` thì API trả 503, trang chuyển về `/dang-nhap` kèm hướng dẫn.
- Giới hạn đã biết: đếm lần sai mật khẩu và cache quyền (5 giây) nằm trong bộ nhớ một tiến trình; khóa nhóm chỉ báo chỉ chặn trên giao diện (chỉ báo tính ở trình duyệt); luồng SSE chỉ kiểm quyền lúc mở.

## Database

`DB_BACKEND` trong `.env` chọn database:

| Giá trị | Dùng |
|---|---|
| `mysql` | `DATABASE_URL`, bắt buộc. Thiếu hoặc sai thì báo lỗi, không lùi về SQLite |
| `sqlite` | `SQLITE_PATH`, mặc định `instance/stockboard.db` |
| trống | có `DATABASE_URL` thì dùng, không thì SQLite |

Đừng đoán, chạy `db-info`. Hai database không tự đồng bộ. Code phải chạy được trên cả MySQL và SQLite.

### Bảng

- `symbols`: khóa `ticker`. `group_name` là nhóm ngành kiểu công ty chứng khoán.
- `candles`: khóa `(symbol, time)`, `symbol` **không** có tiền tố sàn. Bảng hơn 4 triệu dòng.
- `fundamentals`: khóa `ticker`, mỗi mã một dòng mới nhất. `sector` là ngành của TradingView (tiếng Anh).
- Ngành hiển thị: ưu tiên `symbols.group_name`, thiếu thì mới dùng `fundamentals.sector`.
- `sectors`, `sector_candles`: chỉ số nhóm ngành tính sẵn (khóa `code` và `(code, time)`, `code` như `BDS_TM`), ghi bằng `refresh-sectors`.

### Quy tắc

- Chỉ báo **không** lưu thành cột. Lưu nến thô, tính lúc lọc, vì người dùng đổi được tham số.
- Ghi nhiều dòng thì qua `store._bulk_upsert` (tự chọn cú pháp MySQL hoặc SQLite), không `session.add` từng dòng.
- Đọc `candles` phải có điều kiện `time >= ...` và chỉ chọn cột cần. Không nạp cả bảng qua ORM.
- Bảng chỉ có khóa chính `(symbol, time)`, nên điều kiện chỉ theo `time` (kể cả `MAX(time)` của cả bảng) làm MySQL quét hết 4 triệu dòng, mất 4 đến 9 giây. Luôn lọc kèm `symbol IN (...)` hoặc `symbol = ?`. `MAX(time) WHERE symbol IN (...)` gộp một lần cũng chậm (184 mã: 430–930 ms), viết `GROUP BY symbol` rồi lấy max (11 ms). Phiên mới nhất lấy qua `store.latest_times()` (gom theo mã, 17 ms); đuôi nến của mọi mã lấy qua `store.candle_tails(days, *cột)`.
- `/api/groups` (trang Nhóm ngành) được giữ 10 phút trong `GroupBoard` (`services/groups.py`). Nạp kho hoặc `refresh-groups` xong thì phải chờ hết hạn, hoặc khởi động lại app. Chỉ số ngành đọc từ bảng `sectors`/`sector_candles` đã tính sẵn (xem `rrg.md`).
- `upsert_fundamentals` ghi đè **mọi** cột, trường thiếu thành NULL. Vì vậy `refresh_fundamentals_vnd` chỉ được nhận mã chưa có dòng nào.
- Hàm trong `store.py` không commit, nơi gọi (`collector.py`) commit.
- Vòng lặp nhiều mã: một mã lỗi thì `rollback`, đếm `fail`, chạy tiếp; có nghỉ giữa các lần gọi và báo tiến độ.

### Migration

Sửa `app/models.py` rồi:

```powershell
.venv\Scripts\python.exe -m flask --app run.py db migrate -m "mô tả"
```

Đọc lại file vừa sinh, kiểm tra có `downgrade()`, và dùng `op.batch_alter_table` (SQLite cần). Không sửa migration đã đẩy lên. Migration chỉ dựng bảng, dữ liệu nạp bằng lệnh `refresh-*`. `db upgrade` đổi database thật: hỏi trước khi chạy.

## Lệnh nạp dữ liệu

Thứ tự lần đầu: `db upgrade`, `refresh-universe`, `refresh-candles`, `refresh-fundamentals`, `refresh-groups`, `refresh-sectors`.

| Lệnh | Ghi chú |
|---|---|
| `refresh-universe` | Danh sách mã 3 sàn từ VNDirect, tự gán nhóm ngành sau khi xong |
| `refresh-candles` | Mặc định chỉ nạp lại khoảng 15 ngày gần nhất, tự nạp lại toàn bộ mã nào có giá điều chỉnh đổi; `--full` nạp toàn bộ; `--symbols A,B` chỉ các mã đó; `--limit N` để thử |
| `refresh-fundamentals` | TradingView trước, VNDirect lấp mã còn thiếu và vốn hóa còn trống; `--caps-only` chỉ lấp vốn hóa (RRG chọn mã theo vốn hóa) |
| `refresh-groups` | Gán lại nhóm. Chạy lại sau `refresh-fundamentals` lần đầu, vì ngành TradingView là nguồn dự phòng |
| `refresh-foreign` | Khối ngoại mua/bán, room theo phiên vào bảng `foreign_flows` (VNDirect `/v4/foreigns` theo ngày); `--sessions 60` số phiên gần nhất, bỏ phiên đã đủ ≥ 500 dòng trừ khi `--force`. Bước tự cập nhật nạp 10 phiên |
| `refresh-sectors` | Tính lại và lưu chỉ số nhóm ngành (39 nhóm, ~30 giây); `--codes BDS_TM,NGAN_HANG` chỉ các nhóm đó. Chạy sau `refresh-candles` hoặc `refresh-groups` chạy tay |
| `dnse-watch FPT HPG --seconds 20` | Xem giá realtime trên terminal |

**Giá điều chỉnh và nạp tăng dần:** khi một mã chia tách hoặc trả cổ tức, nguồn tính lại toàn bộ giá quá khứ. Từ 23/12/2026 `refresh-candles` so các nến cũ trong cửa sổ 15 ngày với kho: lệch quá `ADJUST_TOLERANCE` (0,1%) thì xóa và nạp lại toàn bộ lịch sử của mã đó (`collector.adjustment_changed`). Chỉ bắt được khi chạy lại trong vòng 15 ngày sau ngày giao dịch không hưởng quyền; kho đã lệch từ trước (kiểm 23/12/2026: TMB, CLM, VNM...) phải nạp `--full` một lần. Nếu SMA, bộ lọc hay RRG của một mã bất thường, so nến trong kho với `/api/history` trước khi nghi công thức.

**Tự cập nhật hằng ngày** (`services/autoupdate.py`, từ 23/12/2026): `run.py` bật một luồng chạy lần lượt `refresh-universe`, `refresh-fundamentals` (gồm lấp vốn hóa), `refresh-groups`, `refresh-candles`, `refresh-sectors` lúc `AUTO_UPDATE_AT` giờ VN (mặc định 15:30), lỡ giờ thì chạy bù một lần khi mở server. Mốc đã chạy và bước còn lỗi nằm ở `instance/auto_update.json`, file khóa `instance/auto_update.lock` chặn hai server chạy chồng. `create_app` không bật luồng này nên CLI và test không gọi mạng. Mở server thử nghiệm bằng `run.py` thì đặt `AUTO_UPDATE_AT=off` (cùng `VPS_ENABLED=0`), nếu không server đó có thể tự ghi vào database thật. `backfill_candles` bỏ nến của hôm nay khi phiên chưa đóng cửa (`SESSION_CLOSE` 15:00), vì nến dở trong kho làm lần nạp sau tưởng giá điều chỉnh đã đổi.

**Nạp bù nến thiếu** (cùng file, cùng luồng và file khóa, từ 31/12/2026): cứ `FILL_EVERY` (10 phút) `expected_session` lấy phiên cuối của VNINDEX (hôm nay chỉ tính từ 15:45), `missing_candles` đếm mã chưa có phiên đó; quá `FILL_SHARE` (2%) thì `fill_candles` nạp đúng các mã thiếu, rồi chụp NAV, chỉ số ngành, khối ngoại (`FILL_NEXT`) và `rrg.expire_base()`. Đếm theo mã chứ không theo phiên mới nhất của kho, vì nạp bị ngắt giữa chừng thì kho vẫn trông như đủ. `AUTO_FILL_CANDLES` trống thì theo `AUTO_UPDATE_AT`, nên server thử nghiệm đặt `AUTO_UPDATE_AT=off` vẫn không ghi database; `1` bật riêng (máy chủ EC2). Trang RRG đọc cờ `auto_fill` để đổi lời cảnh báo.

Thêm lệnh mới: viết trong `app/cli.py`, gắn `@with_appcontext`, đăng ký ở `register_cli`, thêm vào docstring đầu file.

## Cấu hình

- Biến mới khai báo trong `Config` (`app/config.py`) với giá trị mặc định chạy được, ép kiểu tại chỗ, thêm vào `.env.example` kèm giải thích tiếng Việt.
- Danh sách sàn dùng `_csv_set`.
- Code khác đọc `current_app.config[...]`, không gọi `os.getenv`. `run.py` là ngoại lệ, cho `HOST`, `PORT`, `FLASK_DEBUG`.

## Bộ lọc và trang Tín hiệu

Từ 25/12/2026 bộ lọc là engine nhiều điều kiện, mô tả đầy đủ ở `docs/bo-loc-va-tin-hieu.md`:

- `services/filter_criteria.py`: danh mục tiêu chí (ba nhóm Kỹ thuật, Cơ bản, Dòng tiền), mỗi tiêu chí một hàm gắn `@criterion(...)`, và `PRESETS` (bộ lọc mẫu). Không đọc DB, không gọi mạng.
- `services/filters.py`: chuẩn hóa spec (`normalize_spec`), giữ đuôi nến ~420 ngày trong bộ nhớ (`FilterData`, `app.extensions["filter_data"]`), ghép nến trong phiên từ VPS (`VpsFeed.market_bars`), chạy (`run`).
- `services/signals.py`: trang Tín hiệu (từ 26/12/2026: điểm mua tạm chỉ theo 5 chiến lược Ichimoku Trịnh Phát của `services/ichimoku_tp.py`, bắt buộc Chikou thoáng, cắt lỗ giá vào − 4% làm tròn bước giá cho mọi mục, thoát khác theo chiến lược chính lưu ở cột `strategy`; nhóm chỉ báo xác nhận; mua gia tăng mục tiêu cản đầu tiên cách ≥ 3 ATR), bảng `signal_entries` (khóa `id`, một mã nhiều mục; mọi mục đang theo dõi + 20 mục đã đóng) và `signal_events` (lịch sử thay đổi, xóa theo mục), mốc quét ở `instance/signals.json` (không còn cấu hình: luôn tự động), luồng quét do `run.py` bật (`SIGNAL_SCAN`): quét 15 phút một lần trong phiên, giữa hai lần quét `watch_live` đọc giá DNSE (một `Subscriber` trên kết nối chung) để cắt lỗ / chốt lời ngay. Server thử nghiệm đặt `SIGNAL_SCAN=0` cùng `AUTO_UPDATE_AT=off`.
- `services/trade_levels.py`: mốc giá thuần cho điểm mua và mục tiêu (trendline, hỗ trợ cứng, dao găm, VPVR bản Python, chọn mục tiêu). VPVR phải chia khối lượng giống `static/js/indicators/vpvr.js` (test đối chiếu trong `tests/test_trade_levels.py`).
- `filters.run(..., only=, extra=)`: `only` chỉ xét vài mã, `extra(s)` gắn số liệu thêm vào mỗi mã đạt và mã theo dõi.
- `services/saved_filters.py` (từ 26/12/2026): bộ lọc người dùng đã lưu ở `instance/saved_filters.json` (`app.extensions["saved_filters"]`; từ 28/12/2026 đó là bản của admin, mỗi client một file `instance/users/u<id>/saved_filters.json` qua `app.extensions["saved_filters_users"]`, lấy đúng bản bằng `saved_filters_svc()` trong `api.py`, client không chọn được `uses`), đánh số theo thứ tự, `uses` chọn bộ lọc cho trang Tín hiệu (`spec_for("signals")`, `SignalService._user_filter` lọc thêm điểm mua mới) và Quản lý danh mục (`POST /api/filter/run {saved, symbols}` trả `tracked`). Test tạo app nhớ thay `app.extensions["saved_filters"]` bằng bản ở `tmp_path`: mặc định nó đọc `instance/` thật.
- Tiêu chí có `needs`: `"index"` (VN-Index qua `FilterData.index_closes` → `app.extensions["history"]`, test phải thay bằng bản giả kẻo gọi VNDirect), `"rank"` (xếp hạng RS tính trong `run`), `"foreign"` (bảng `foreign_flows`, `FilterData.foreign`), `"fundamental"`, `"live"`. Thêm loại `needs` mới thì nạp dữ liệu một lần trong `run` rồi để vào `ctx` hoặc `Series`, đừng gọi DB / mạng trong hàm tiêu chí.
- `INDICATORS` trong `filter_criteria.py`: id chỉ báo biểu đồ → tiêu chí và cách đổi tham số, cho tab Nhóm chỉ báo của trang Bộ lọc. Thêm chỉ báo vào `ITEMS` của `indicators/groups.js` thì thêm dòng ở đây (test `test_indicator_map_covers_chart_groups`).

Thêm một tiêu chí:

1. Công thức cần dùng: thêm vào `services/indicators.py`, kết quả phải trùng bản JavaScript (nếu chỉ báo có trên biểu đồ), kể cả cách khởi tạo. EMA và RMA lấy SMA của n phiên đầu làm giá trị đầu tiên. Cửa sổ trượt dùng `highest`/`lowest`/`window_sum` (O(n)), đừng cắt lát từng phiên.
2. Viết hàm trong `filter_criteria.py` với `@criterion(id, nhóm, mục, nhãn, mô tả, params, bars=..., unit=...)`; hàm nhận `(s, fund, p, ctx)` và trả `(ok, value, text)`; thiếu dữ liệu trả `(None, None, lý do)`. `bars` là số nến cần, quá thì mã bị báo "Chưa đủ nến". Dùng `s.calc(key, fn)` để nhớ chuỗi chỉ báo giữa các điều kiện của cùng mã.
3. Tiêu chí nặng (dùng cả đuôi nến) thêm vào `COST` trong `filters.py` để xét sau cùng. Ràng buộc giữa tham số (ngắn < dài) kiểm ở `normalize_condition`.
4. Không cần sửa route hay giao diện: `/api/filter/catalog` tự liệt kê. Test: `tests/test_filters.py` (`test_every_criterion_runs_without_error` chạy mọi tiêu chí với tham số mặc định).

Cắt lên là `a[-2] <= b[-2]` và `a[-1] > b[-1]`: dùng `crossed_up`, `crossed_down`, `crossed_within`. Mỗi mã được xét ở nến cuối của riêng nó, nên mã ngừng giao dịch vài ngày (dưới 14 ngày) vẫn có thể lọt vào kết quả.
