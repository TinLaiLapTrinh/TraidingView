# Bộ lọc nhiều điều kiện và trang Tín hiệu

> Trạng thái: **đã làm** ngày 25/12/2026 (thay bộ lọc một điều kiện "giá cắt SMA" cũ); trang Tín hiệu làm lại ngày 26/12/2026 (mục 5). Kế hoạch gốc: [ke-hoach-bo-loc-chi-bao.md](ke-hoach-bo-loc-chi-bao.md).
> Mở rộng 26/12/2026 (người dùng yêu cầu): 112 tiêu chí (thêm mọi chỉ báo của nhóm chỉ báo biểu đồ, dòng tiền, khối ngoại nhiều
> phiên, cơ bản kiểu Vietstock / FireAnt), bộ lọc đã lưu trên server dùng chung cho trang Tín hiệu và Quản lý danh mục (mục 6).
> Mở rộng 28/12/2026 (người dùng yêu cầu): 124 tiêu chí, thêm mục Ichimoku Trịnh Phát theo toàn bộ tài liệu ITP (5 chiến lược bán,
> 5 bước, Khách sạn, định thời gian, khung tuần; ngưỡng chỉnh được ở ô "Tùy chỉnh ngưỡng"), tâm lý ngược dòng PSY + Ulcer (mã và
> VN-Index), Fibonacci tỷ lệ vàng hỗ trợ – kháng cự. Trang Tín hiệu không đổi.
> Mở rộng 31/12/2026 (người dùng yêu cầu): backtest mọi bộ lọc mẫu, thêm nhóm "Đã backtest", trang Tín hiệu dùng nhóm này (mục 7).
> Code: `app/services/filter_criteria.py` (danh mục), `app/services/filters.py` (engine), `app/services/signals.py` (Tín hiệu),
> `app/services/saved_filters.py` (bộ lọc đã lưu),
> `app/services/trade_levels.py` (mốc giá của điểm mua, mục tiêu),
> `app/static/js/filter.js`, `signals.js`, `signal-core.js`, `signal-watch.js`. Test: `tests/test_filters.py`, `tests/test_saved_filters.py`, `tests/test_signals.py`,
> `tests/test_trade_levels.py`, `tests/js/signals.test.js`.

Kết quả lọc là danh sách mã thỏa điều kiện người dùng tự đặt, **không phải khuyến nghị mua bán**.

## 1. Cách chạy một lần lọc

```
spec (điều kiện + logic + sàn + nhóm ngành)
  -> normalize_spec: kiểm tham số, kẹp vào khoảng cho phép, sai thì ValueError (400)
  -> đuôi nến ~420 ngày (~285 phiên) của mọi mã, giữ trong bộ nhớ, nạp lại khi kho đổi (FilterData.tails)
  -> [trong giờ giao dịch] ghép nến hôm nay từ giá VPS (FilterData.live_bars, giữ 10 phút)
  -> từng mã: xét điều kiện rẻ trước, nặng sau (COST); chắc chắn trượt thì dừng sớm
  -> mã đạt: điểm (số điều kiện đạt), hỗ trợ / kháng cự, sắp theo điểm rồi GTGD TB20
```

Đo trên MySQL thật 25/12/2026 (1.516 mã): lần đầu nạp đuôi nến ~9 giây (436 nghìn dòng), sau đó mỗi bộ lọc mẫu 0,2 – 1,5 giây.

**Logic:** `all` (thỏa tất cả), `any` (ít nhất một), `min` (ít nhất `min_match`). Điều kiện có `"required": true` luôn phải đạt dù logic là `any`/`min` (bộ lọc mẫu dùng cho thanh khoản tối thiểu).

**Thiếu dữ liệu không tính là đạt:** mã chưa đủ nến cho điều kiện nào thì điều kiện đó ghi "Chưa đủ nến (cần N phiên)"; mã thiếu chỉ số cơ bản thì "Chưa có P/E"...

### Giá trong phiên (VPS)

`live: "auto"` dùng giá trong phiên khi: thứ Hai – thứ Sáu 9:00 – 20:00 giờ VN, VPS bật, và kho chưa có nến hôm nay. Mỗi mã được ghép thêm một nến hôm nay (mở, cao, thấp, khớp gần nhất, KL) từ REST `getliststockdata` (`VpsFeed.market_bars`, 100 mã mỗi cụm, một kết nối như phần còn lại của app).

| Tình huống | Xử lý |
|---|---|
| Đang trong phiên | KL hôm nay được **ước tính cả phiên** = KL đã khớp ÷ phần phiên đã qua (9:00 – 11:30, 13:00 – 14:45; tối thiểu 10%). Chữ của điều kiện ghi "ước tính cả phiên" |
| ≥ 50% mã có giá VPS trùng nến cuối của kho | Ngày nghỉ hoặc chưa vào phiên: bỏ giá VPS, lọc trên nến cuối ngày, ghi lý do ở `live.note` |
| Giá tham chiếu VPS lệch giá đóng cửa trong kho > 7% | Có thể vừa chia cổ tức/tách cổ phiếu, kho chưa điều chỉnh: mã đó không ghép (cảnh báo số mã) |
| VPS lỗi | Lọc trên nến cuối ngày, cảnh báo rõ trong `warnings` |

Khối ngoại: lịch sử theo phiên ở bảng `foreign_flows` (VNDirect `/v4/foreigns` theo ngày, đồng; `flask refresh-foreign
--sessions 60`, bước tự cập nhật 15:30 nạp lại 10 phiên gần nhất). Trong phiên, phiên hôm nay lấy từ bảng giá VPS. Bảng chưa nạp
hoặc chưa tới phiên cuối của kho thì `warnings` nói rõ, điều kiện cần phiên đó không đạt.

### VN-Index, xếp hạng sức mạnh giá

Tiêu chí có `needs: "index"` (tương quan, mạnh hơn VN-Index) lấy nến ngày VN-Index qua `services/history.py` (VNDirect, giữ 30
phút) và **ghép theo ngày chung**: nguồn chưa có chỉ số hôm nay thì so tới phiên chung gần nhất và ghi "(tới phiên dd/mm)", không so
giá mã hôm nay với chỉ số hôm qua. Lỗi nguồn: cảnh báo, điều kiện không đạt. Xếp hạng RS 1–99 (`needs: "rank"`): điểm = 40% thay
đổi 3 tháng + 20% mỗi kỳ 6, 9, 12 tháng, xếp trong mọi cổ phiếu có nến tới phiên cuối của kho và đủ 12 tháng.

### Hỗ trợ, kháng cự

`filters.levels`: đỉnh/đáy xoay N = 3 (cùng định nghĩa Price Action của trợ lý) trong 120 phiên gần nhất. Hỗ trợ = đáy xoay gần nhất dưới giá (không có thì đáy 20 phiên). Kháng cự = đỉnh xoay gần nhất trên giá, tính cả giá cao của 3 phiên gần nhất (chưa đủ nến bên phải để thành đỉnh xoay). Đóng cửa đúng ở giá cao nhất mọi thời đoạn thì không có kháng cự.

## 2. Danh mục tiêu chí (124)

Tham số mặc định và khoảng cho phép: `GET /api/filter/catalog`. Công thức chỉ báo: [cong-thuc-chi-bao-ky-thuat.md](cong-thuc-chi-bao-ky-thuat.md) (Stochastic, ADX, OBV, CMF ở phụ lục "Chỉ báo chỉ dùng trong bộ lọc").

| Nhóm | Mục | Tiêu chí |
|---|---|---|
| Kỹ thuật | Giá & biến động | Khoảng giá, % thay đổi N phiên, gần đỉnh / vượt đỉnh N phiên, gần đáy / thủng đáy N phiên, chuỗi phiên tăng/giảm, gap, nến mạnh |
| | Đường trung bình | Giá so với MA, giá cắt MA, MA ngắn so với / cắt MA dài, MA xếp tầng, khoảng cách giá – MA, độ dốc MA (SMA, EMA, WMA, RMA) |
| | Động lượng | RSI trong khoảng / cắt ngưỡng, MACD cắt Signal (vùng trên/dưới 0), trạng thái MACD (thêm histogram đổi chiều), MACD cắt 0, phân kỳ RSI / MFI / MACD (đáy, đỉnh xoay), Stochastic cắt / trong khoảng |
| | Xu hướng | ADX (kèm DI+ > DI−), DI+ cắt DI−, ADX tăng / DI mở rộng, Aroon, Aroon cắt / vượt ngưỡng, SuperTrend (tăng, giảm, vừa đảo), Vortex, RVGI |
| | Ichimoku Trịnh Phát (28/12/2026) | Theo tài liệu ITP Club (10/2025), luật ở cuối `services/ichimoku_tp.py`: 5 chiến lược mua kèm cổng Chikou thoáng (trang Tín hiệu dùng tiêu chí này, ngưỡng mặc định), 5 chiến lược bán (chạm dao găm phẳng từ dưới, song kiếm giảm, chui mây, breakdown, cường độ yếu phía tăng), bước 1 xu hướng (tăng / giảm / mạnh / không xu hướng / vừa chuyển giao), bước 2 trạng thái và cường độ 2 kiếm, bước 3 Chikou (trên / dưới / trong mây, thoáng, bị chặn, sắp gặp chỗ mỏng, dao găm phẳng đỡ / cản), bước 4 hỗ trợ - kháng cự (chạm, chạm mốc mạnh, dư địa, trên / dưới mọi mốc), 5 bước đồng thuận (đếm bước thuận chiều), Khách sạn TH1 / TH2 (xa Kijun, đang về, chạm Kijun), định thời gian (điểm gãy tương lai của Tenkan, Kijun, dao găm khi giá đứng yên; 2 kiếm sắp chập / cắt), khung tuần (nến tuần gộp từ nến ngày); Ichimoku 19 trạng thái (mây, Tenkan–Kijun, Chikou, kumo twist, khoảng trống mây như Ichimoku dự phóng), dao găm 65/129. Ngưỡng ATR, số phiên của từng khái niệm chỉnh ở ô "Tùy chỉnh ngưỡng" của mỗi điều kiện; câu mô tả chỉ ghi ngưỡng đã đổi |
| | Biến động & dải băng | Vị trí giá trong Bollinger, %B, Bollinger co hẹp nhất N phiên, Bollinger mở rộng, ATR theo % giá |
| | Hồ sơ khối lượng | VPVR: giá trên / dưới POC, trong vùng giá trị, vượt VAH, thủng VAL, gần POC, cắt lên POC / VAH (`trade_levels.volume_profile`, khớp `vpvr.js`) |
| | Tâm lý | PSY, PSY cắt ngưỡng, Ulcer Index (cắt ngưỡng; thêm 28/12: hạ nhiệt, đang tăng), Bạch tuộc (chấm, cột, cặp ngoài lên/xuống, đổi chiều, co hẹp, mở; thêm 28/12: thắt rồi mở, chấm hoặc cột; bản Python khớp `bachtuoc.js` và AmiBroker), ngược dòng tâm lý PSY 12 + Ulcer 10 của mã (hoảng loạn, qua hoảng loạn, hưng phấn, hết hưng phấn, ngại rủi ro, an toàn, bình thường; ngưỡng 25 / 75 / 5 như tài liệu ITP), cùng các trạng thái đó trên VN-Index (tâm lý thị trường chung) |
| | So với thị trường | Tương quan với VN-Index, mạnh hơn VN-Index N phiên, xếp hạng sức mạnh giá RS 1–99 |
| | Phương pháp | Price Action: cấu trúc (tăng, giảm, BOS, đảo chiều), quét đáy rồi quay lên (dùng `price_action.py`, `wyckoff.py`); SMC: giá về order block / FVG; Fibonacci: giá trong vùng thoái lui; Fibonacci tỷ lệ vàng hỗ trợ – kháng cự (thêm 28/12: chạm hỗ trợ / kháng cự, vừa vượt / thủng một mức, sát một mức, lời / lỗ tới mức kế tiếp; bộ mức tỷ lệ vàng 0,382 / 0,618 / mở rộng 0,618 / 1,618 / 2,618, thoái lui chính hoặc mọi mức; sóng và mức như `fibonacci.js`, bản Python `indicators.fibonacci`) |
| | Điểm mua | Chạm trendline dưới có lực đỡ, giảm mạnh về hỗ trợ cứng, đang rơi có dòng tiền vào, rơi mạnh về dao găm (công thức ở phụ lục [cong-thuc-chi-bao-ky-thuat.md](cong-thuc-chi-bao-ky-thuat.md)) |
| | Giá & biến động (thêm) | Hiệu suất 1 tuần / 1 / 3 / 6 tháng / 1 năm / từ đầu năm, tăng trần / giảm sàn (HOSE 7%, HNX 10%, UPCOM 15%) |
| Cơ bản | Định giá | P/E, P/B, P/S, EV/EBITDA, PEG, P/FCF, BVPS, tỷ suất cổ tức, tỷ lệ chi trả cổ tức, định giá so với trung vị nhóm ngành (cần ≥ 5 mã cùng nhóm) |
| | Quy mô | Vốn hóa, doanh thu, lợi nhuận ròng, tổng tài sản, vốn chủ sở hữu (tỷ đồng) |
| | Hiệu quả | ROE, ROA, ROIC, biên gộp, biên hoạt động, biên ròng, EPS |
| | Tăng trưởng | EPS, doanh thu, lợi nhuận ròng: năm (TTM) và quý so với cùng kỳ |
| | Sức khỏe tài chính | Nợ / vốn chủ, nợ / tổng tài sản, thanh toán hiện hành, thanh toán nhanh, dòng tiền tự do |
| | Cổ phiếu & rủi ro | Beta 1 năm, cổ phiếu lưu hành, tỷ lệ free float |
| Dòng tiền | Thanh khoản | GTGD bình quân, GTGD phiên cuối (tỷ đồng), KL bình quân, vòng quay cổ phiếu (KL ÷ free float) |
| | Khối lượng | KL đột biến, giá tăng kèm KL lớn, KL cạn kiệt |
| | Chỉ báo dòng tiền | Dòng tiền vào (GTGD phiên tăng − phiên giảm) / tổng, tiền vào nhiều lên (GTGD TB ngắn ÷ dài), MFI trong khoảng / cắt ngưỡng, OBV so với EMA, CMF |
| | Khối ngoại | Mua/bán ròng hôm nay (trong phiên), mua/bán ròng N phiên, số phiên mua/bán ròng liên tiếp, tỷ lệ sở hữu nước ngoài, room còn lại |

Chỉ số cơ bản lấy từ bảng `fundamentals` (TradingView, VNDirect lấp chỗ thiếu; cập nhật hằng ngày lúc 15:30): tỷ số giữ nguyên, phần trăm là %, vốn hóa và số tiền đổi sang tỷ đồng. 21 cột thêm 26/12/2026 (migration `f6a8c0e2b4d9`, `flask refresh-fundamentals` lấp số).

**32 bộ lọc mẫu** (`PRESETS`): 9 kỹ thuật (vượt đỉnh kèm KL, golden cross, RSI thoát quá bán, MACD cắt dưới 0, xu hướng tăng mạnh, vượt mây Ichimoku, nền chặt, Price Action phá đỉnh, quét đáy), 6 Ichimoku Trịnh Phát (điểm mua, 5 bước đồng thuận tăng, khách sạn về Kijun, sắp song kiếm, thuận khung tuần, tín hiệu thoát), 3 tâm lý & Fibonacci (qua hoảng loạn kèm Bạch tuộc mở, thị trường hoảng loạn mà mã chạm hỗ trợ mạnh, bật từ Fibonacci tỷ lệ vàng), 6 theo nhóm chỉ báo của biểu đồ (Trade, Cường độ, Tâm lý bi quan, Tương quan, Phương tây, Thị trường), 4 cơ bản, 3 dòng tiền, 1 kết hợp ba nhóm. Mẫu nhận thêm sàn, nhóm ngành, giới hạn; điều kiện và logic giữ của mẫu.

## 3. API

| Route | Dùng để |
|---|---|
| `GET /api/filter/catalog` | Nhóm, mục, tiêu chí (`id, group, section, label, desc, unit, needs, params[{key, label, type, default, min, max, step, options, optional}]`), bộ lọc mẫu, sàn, nhóm ngành, giới hạn (12 điều kiện, 500 kết quả), `indicators` (id chỉ báo biểu đồ → `[[id tiêu chí, {tham số chỉ báo: tham số tiêu chí}], ...]` theo thứ tự hiện, cho tab Nhóm chỉ báo) |
| `POST /api/filter/run` | Chạy lọc. Body: `{"conditions": [...], "logic": "all", "min_match": 2, "exchanges": ["HOSE"], "groups": ["Ngân hàng"], "limit": 200, "live": "auto"}` hoặc `{"preset": "breakout_volume"}` |
| `POST /api/filter/run` `{"saved": 3, "symbols": ["FPT", "HOSE:VNM"], "live": false}` | Chạy bộ lọc đã lưu số 3; `symbols` (tối đa 500): chỉ xét các mã này, `tracked` có kết quả từng mã kể cả mã trượt (trang Quản lý danh mục) |
| `GET /api/filters/saved` | Bộ lọc đã lưu theo thứ tự: `items[{id, no, name, spec, text, count, created, updated, uses}]`, `uses{signals, portfolio}`, `max`, `functions` |
| `POST /api/filters/saved` | `{"spec": {...}, "name": "..."}` lưu thành bộ mới (tên trống: "Bộ lọc N"); trả `item` và danh sách |
| `PUT /api/filters/saved/3` | `{"name": "..."}` đổi tên, `{"spec": {...}}` ghi đè điều kiện |
| `DELETE /api/filters/saved/3` | Xóa; chức năng đang dùng bộ này thì thôi dùng |
| `PUT /api/filters/saved/order` | `{"ids": [3, 1, 2]}` đặt lại số thứ tự (phải đủ mọi bộ) |
| `PUT /api/filters/saved/uses` | `{"signals": 3}`, `{"portfolio": null}`: chọn bộ lọc cho trang Tín hiệu / Quản lý danh mục |
| `GET /api/filter?type=price_cross_sma&period=5&direction=up` | Dạng cũ, giữ cho link cũ (chạy bằng engine mới, không dùng giá trong phiên) |
| `GET /api/signals` | Luật (`rules`), các mục (`entries`, mỗi mục kèm `history` lịch sử thay đổi, `exit_rule`, `now_price`), lần quét gần nhất, lần quét kế tiếp, lần xem giá realtime gần nhất (`state.live_check`). Không còn cấu hình, không quét tay (26/12/2026) |
| `DELETE /api/signals/12` | Xóa một mục (theo `id`) khỏi danh sách |
| `PUT /api/signals/12/note` | `{"note": "..."}` người dùng tự sửa ghi chú (tối đa 255 ký tự, rỗng = xóa); khi mục đóng, lý do đóng thêm vào trước |
| `PUT /api/signals/12/target` | `{"target": 31500}` sửa tay mục tiêu (đồng) của mục đang theo dõi, phải trên giá cắt lỗ; `null` = trả về số tự tính |

Kết quả `POST /api/filter/run`: `name, description` (câu mô tả bộ lọc), `conditions[{id, label, text, unit, group}]`, `count, scanned`, `items[{ticker, symbol, name, exchange, group, close, change, volume, value, liquidity, live, time, score, total, checks[{ok, value, text}], support, resistance}]`, `store_time`, `live{used, day, time, merged, partial, fraction, note, error}`, `warnings`, `elapsed_ms`. Giá theo đồng, GTGD TB20 (`liquidity`) theo tỷ đồng. `checks` theo thứ tự `conditions`; `text` là câu tiếng Việt kèm số (ví dụ "RSI14 = 62,4"), `null` khi điều kiện không cần xét nữa (mã đã chắc trượt).

## 4. Tích hợp AI sau này

Engine được thiết kế để mô hình gọi như một công cụ, không cần sửa engine:

1. **Mô hình đọc danh mục**: đưa `GET /api/filter/catalog` (rút gọn `id, label, desc, params`) vào prompt hoặc định nghĩa tool. Mọi tham số có khoảng và giá trị mặc định nên mô hình chỉ cần chọn `id` và vài số.
2. **Câu hỏi → spec**: "mã ngân hàng vượt mây, dòng tiền vào, P/E dưới 12" → `{"conditions": [{"id": "ichimoku", "params": {"state": "break_cloud_up"}}, {"id": "money_flow"}, {"id": "pe", "params": {"max": 12}}], "groups": ["Ngân hàng"]}`. Spec sai thì 400 kèm lời báo tiếng Việt để mô hình tự sửa.
3. **Giải thích kết quả**: mỗi mã có `checks[].text` (đạt/không đạt kèm số) và hỗ trợ/kháng cự, đủ để mô hình viết nhận xét mà không phải tự tính chỉ báo.
4. **Kết hợp phân tích sâu**: chọn vài mã điểm cao rồi gọi trợ lý hiện có (Wyckoff, Price Action) cho từng mã.
5. Bộ lọc mô hình tạo lưu được như bộ lọc của người dùng (`POST /api/filters/saved`).

Muốn thêm tiêu chí mới: xem `.claude/skills/stockboard-rules/references/backend.md`, mục "Bộ lọc và trang Tín hiệu".

## 5. Trang Tín hiệu (`/tin-hieu`)

Người dùng chốt ngày 25/12/2026: lọc trong phiên bằng giá trong phiên; thông báo Windows. Làm lại ngày 26/12/2026 (bản beta,
đang nghiên cứu): tự lọc điểm mua theo Ichimoku Trịnh Phát. Cuối ngày 26/12 người dùng bảo bỏ hẳn khung cấu hình trên đầu trang
("giá đã theo dõi realtime… không cần chỉnh tay phần quét, mục này luôn auto, chỉ khi vi phạm thì thông báo và chuyển đổi"): trang
chỉ còn hai thẻ **Đang theo dõi** và **Đã loại gần đây** (20 mục gần nhất đã chốt lời hoàn toàn hoặc chấm dứt, vẫn theo dõi giá sau
khi đóng), không chỉnh chu kỳ, không quét tay, không nút bật/tắt thông báo.

- **Quét định kỳ** (luồng nền do `run.py` bật, tắt bằng `SIGNAL_SCAN=0`): trong phiên 9:00 – 15:00 mỗi 15 phút (cố định); ngoài giờ
  chỉ quét lại một lần khi kho có phiên mới (sau bước tự cập nhật 15:30).
- **Xem giá realtime giữa hai lần quét** (`watch_live`): mỗi phút trong phiên, luồng nền đọc giá khớp DNSE của các mã đang theo dõi
  (một `Subscriber` trên kết nối DNSE chung của app, ngoài phiên thì bỏ đăng ký; app không có khóa DNSE thì bỏ qua). Giá khớp hôm
  nay chạm cắt lỗ thì chấm dứt, chạm mục tiêu thì bán 1/2 (hoặc chốt lời hoàn toàn với mục gia tăng) và báo ngay. Tín hiệu yếu theo
  Kijun / mây cần số liệu nến nên vẫn xét ở các lần quét.
- **Điểm mua** (`BUY_SPEC`, người dùng chốt 26/12/2026 sau khi gửi tài liệu ITP): tạm **chỉ theo Ichimoku Trịnh Phát**, một trong
  5 chiến lược của tài liệu (tiêu chí `ichimoku_tp`, luật ở `services/ichimoku_tp.py`, công thức ở phụ lục
  [cong-thuc-chi-bao-ky-thuat.md](cong-thuc-chi-bao-ky-thuat.md)): mua tại dao găm, song kiếm hợp bích, vượt mây, breakout, cường
  độ yếu. **Bắt buộc Chikou thoáng** (bước 3 của 5 bước). Song kiếm, vượt mây, breakout chỉ tính khi **giá đã trên cả hai
  dao găm** (bước 4 "kháng cự dao găm", thêm 26/12/2026 khi người dùng bảo cải tiến; số đo ở cuối mục). Kèm GTGD TB20 ≥ 1 tỷ. Năm điểm mua cũ (trendline, outband, hỗ trợ cứng,
  rơi có dòng tiền, dao găm) vẫn có ở trang Bộ lọc; luật "cản gần nhất ≥ 3 ATR" (thêm sáng 26/12 sau GEE) đã bỏ, cổng Chikou
  thoáng thay chỗ đó. Mỗi lần quét thêm tối đa 5 mã mới, tổng mục đang theo dõi tối đa 30.
- **Nhóm chỉ báo xác nhận**: với mã đạt điểm mua, chạy 5 bộ lọc mẫu nhóm (Nhóm 1 Trade, 2 Cường độ, 3 Tâm lý, 5 Phương tây,
  6 Thị trường). Nhóm đạt ghi vào ghi chú ("Vượt mây · Xu hướng tăng · Chikou thoáng · Nhóm 1, Nhóm 6"); mã nhiều nhóm xếp trước,
  rồi tới nhiều chiến lược, rồi thanh khoản. Nhóm 4 Tương quan cần VNINDEX trong kho nên chưa có.
- **Bộ lọc đã backtest** (31/12/2026, `TESTED_PRESETS`): mã đạt điểm mua mà trùng bộ lọc nhóm "Đã backtest" được xếp trước nhất, ghi chú
  ghi tên bộ. Bộ "Nền khô gần đỉnh" là nguồn điểm mua thứ hai (strategy `dry_base`): cắt lỗ 4% như mọi mục, giá xuống dưới MA20 thì
  bán hết, chạm mục tiêu bán 1/2. Số đo ở mục 7.
- **Mua gia tăng** (`ADDON_SPEC`): mã đang theo dõi có phiên KL ≥ 4 lần TB20 kèm nến xanh mạnh (tăng ≥ 3%) thì thêm mục mới nằm
  ngay trên mục cũ, với giá vào, hỗ trợ, kháng cự, cắt lỗ, mục tiêu mới; mục cũ giữ nguyên. Mỗi mã tối đa một mục mới mỗi ngày.
- **Cắt lỗ quanh 4% giá vốn cho mọi mục** (người dùng chốt 26/12/2026; `signals.stop_of`): giá vào − 4%, làm tròn tới bước giá
  gần nhất của sàn (HOSE dưới 10.000 bước 10, dưới 50.000 bước 50, từ 50.000 bước 100; HNX, UPCoM bước 100). Mục thêm trước luật
  này (cắt lỗ theo tài liệu hoặc 2 ATR) đổi ở lần quét / lần xem giá đầu tiên, có ghi lịch sử. Số đo ở cuối mục.
- **Thoát khác của điểm mua** theo tài liệu, theo **chiến lược chính** của mục (cột `strategy`; mã đạt nhiều chiến lược lấy theo
  thứ tự breakout, song kiếm, vượt mây, dao găm, cường độ yếu): song kiếm, breakout khi giá cắt xuống Kijun; vượt mây khi Chikou
  chui lại vào mây (giá dưới đỉnh mây ở vị trí Chikou). **Mục tiêu luôn đặt** (người dùng chốt 26/12/2026: "đỉnh gần nhất
  hoặc cản cứng, ưu tiên cản cứng, theo Price Action / SMC"; `ichimoku_tp.target_of`), lấy mốc gần nhất vì Price Action không nới
  mục tiêu: (1) cản cứng phía trên = vùng ≥ 2 đỉnh / đáy xoay trong 52 tuần gom trong 0,5 ATR (mép dưới vùng), hoặc dao găm;
  (2) không có thì đỉnh gần nhất (đỉnh xoay, đỉnh 52 tuần); (3) giá đã vượt mọi đỉnh 52 tuần thì nhịp đo = đỉnh vừa vượt + chiều cao
  nền. **Chạm mục tiêu thì bán 1/2** ở mục tiêu, phần còn lại bán hết khi có **tín hiệu yếu** (người dùng chốt 26/12/2026: "theo
  lý thuyết trading, thông thường bán 1 nửa, đến khi yếu thì bán hết"): tín hiệu yếu là luật thoát ở trên; dao găm, cường độ yếu
  (chỉ có cắt lỗ) thêm giá đóng cửa cắt xuống Kijun sau khi đã bán 1/2. Lời / lỗ của mục tính trên giá bình quân hai nửa. Số đo ở
  cuối mục.
- **Mục gia tăng và mục cũ** (strategy trống): cắt lỗ như trên; mục tiêu = cản đầu tiên cách giá vào ≥ 3 ATR (cản: đỉnh Price
  Action, đỉnh 52 tuần, order block / FVG giảm, VPVR, dao găm, Kijun, hai mép mây, BB trên), không có thì đúng mức 3 ATR; chạm là
  bán hết. Người dùng sửa tay mục tiêu được (nút ✎ ở góc số), lần quét sau không ghi đè.
- **Đóng mục** (chữ của người dùng): lỗ thì "Chấm dứt", lời thì "Chốt lời hoàn toàn" (cả khi đóng vì Chikou chui mây hay cắt Kijun
  mà giá còn trên giá vào; đã bán 1/2 thì xét giá bình quân hai nửa). Lý do đóng thêm vào trước ghi chú. Mã vừa đóng trong ngày không vào lại ngay trong ngày
  đó. Bán 1/2 cũng ghi lý do vào ghi chú, báo bằng thông báo Windows và ô nhỏ trong trang ("Bán 1/2 FPT (+6,32%)"); mục đã bán
  1/2 không sửa mục tiêu được nữa.
- **Bảng** `signal_entries` (migration `d2f4a6b8c0e1`, đổi khóa sang `id` ở `a6c8e0f2b4d7`, thêm `strategy` ở `c8e0a2b4d6f8`,
  `half_price`, `half_at` ở `d9f1b3c5e7a0`): `kind` buy/add, `strategy`, `status` active/target/removed, `atr`, `stop`, `target`,
  `target_auto`, `target_src`, `target_manual`, `half_price` (giá đã bán 1/2), `half_at`.
  Mục trước 26/12/2026 chưa có ATR: lần quét đầu lấy ATR hiện tại để điền mục tiêu theo giá vào cũ. Mốc quét ở
  `instance/signals.json` (khóa `config` của bản cũ bị xóa ở lần ghi đầu).
- **Lịch sử thay đổi**: bảng `signal_events` (migration `e2a4c6e8f0b3`; `entry_id`, `at` UTC, `kind`, `text` viết sẵn): báo mua /
  gia tăng (giữ nguyên dữ liệu đã báo: giá vào, cắt lỗ, mục tiêu, hỗ trợ, kháng cự, ghi chú lúc báo), đổi cắt lỗ, mục tiêu tự tính
  bổ sung, sửa tay / trả về mục tiêu, bán 1/2, đóng, sửa ghi chú. Xóa mục (nút ✕ hoặc mục đóng quá 20) thì xóa theo.
- **Hiển thị** (người dùng chọn 26/12/2026): hai thẻ; kẻ dọc giữa các cột; số căn giữa (cả tiêu đề), chữ căn trái. Thẻ Đang
  theo dõi: Mã (dưới là tên công ty và ngày báo), Giá vào, Mục tiêu (kèm %, nút ✎), Hỗ trợ (vàng), Kháng cự (đỏ), Cắt lỗ (kèm %),
  Giá hiện tại (trắng, RT khi có giá realtime) với % lời / lỗ ngay dưới, Ghi chú, ✕. Thẻ Đã loại gần đây: Mã (kèm ngày báo), Kết
  quả (dưới là ngày đóng), Giá vào, Giá đóng với % lời / lỗ dưới, Giá hiện tại với % sau khi đóng dưới, Lý do / ghi chú, ✕. Chiến
  lược và giá đã bán 1/2 không có cột riêng: xem khi bấm vào mã. Ô vuông nhỏ có mũi tên chỉ lên góc cạnh mã mở biểu đồ
  ở tab mới; bấm vào mã thì xem dữ liệu đã báo, cách thoát, ghi chú và lịch sử thay đổi của mã (địa chỉ `#HOSE:FPT`; ô nào không có
  số, lịch sử trống thì không hiện). Bấm ô ghi chú để sửa (Enter lưu, Esc bỏ). Mục gia tăng có vạch xanh bên trái.
- **Thông báo Windows** (người dùng chọn 25/12/2026): ngay khi lần quét hoặc lần xem giá realtime có mục mới, bán 1/2 hoặc đóng,
  server tự hiện thông báo Windows (`services/os_notify.py`: PowerShell 5.1 gọi WinRT toast, không thêm thư viện). Tối đa 4 thông
  báo mỗi lần, nhiều hơn thì gộp. Luôn bật; chỉ có khi server chạy bằng `run.py` trên Windows.
- **Ô nhỏ góc phải trong trang**: mọi trang của app hỏi `/api/signals` mỗi phút (`signal-watch.js`), so với danh sách đã thấy
  (localStorage `stockboard.signals.seen.v2`, khóa theo `id` mục).
- Đo trên MySQL thật 26/12/2026 (1.516 mã, nến cuối 25/12): 118 mã đạt điểm mua (outband 60, hỗ trợ cứng 43, trendline 14, rơi có
  dòng tiền 14, dao găm 7), lọc điểm mua ~5,6 giây gồm nạp đuôi nến, 5 nhóm chỉ báo cho 118 mã ~1,2 giây. Ngưỡng chưa đo tỉ lệ thắng.
  Sau khi thêm nến đỡ và luật cản gần nhất (cùng ngày): 112 mã đạt điểm mua, chỉ 2 mã đủ xa cản (KAI, HAX); cản chặn nhiều nhất là
  Kijun (59 mã), đỉnh Price Action (16), vùng VPVR (14). Người dùng đã được báo trước luật này chặt.
- **Đo 5 chiến lược Ichimoku** (26/12/2026, chỉ đọc kho MySQL): 2 năm gần nhất, nến 3 năm, GTGD TB20 ≥ 1 tỷ, vào ở giá đóng cửa
  phiên báo, thoát theo `ichimoku_tp.exit_check`, giữ tối đa 60 phiên, mỗi mã một lệnh mỗi chiến lược tới khi thoát, đã qua cổng
  Chikou thoáng, **chưa trừ phí** (~0,3 – 0,4%/vòng). Lãi trung bình mỗi lệnh:

  | Chiến lược | Lệnh | Thắng | TB/lệnh |
  |---|---|---|---|
  | Mua tại dao găm, rơi ≥ 3 / 5 / 8 ATR, cắt lỗ 4% | 1.712 / 316 / 16 | 44% / 43% / — | −1,42% / −0,32% / −0,23% |
  | Song kiếm hợp bích (trùng hẳn) | 421 | 37,5% | +0,72% |
  | Vượt mây | 2.658 | 31,8% | +1,17% |
  | Breakout (trùng hẳn) | 43 | — | +0,74% |
  | Cường độ yếu (một tín hiệu đảo chiều, cắt lỗ 4%) | 46 | 45,7% | −0,05% |

  Dao găm: cắt lỗ 3% / 6% (rơi ≥ 3 ATR) cho −1,39% / −1,73%; chờ xác nhận đáy làm kém đi (rơi ≥ 5 ATR: không chờ −0,93%, một tín
  hiệu −1,96%, Nhóm 6 −3,13%, với cắt lỗ cũ) nên người dùng chọn mua ngay phiên chạm. 2 kiếm "gần nhau" ≤ 0,25 ATR cho song kiếm
  +0,89%, ≤ 0,5 ATR cho breakout +1,04%; người dùng chọn trùng hẳn. Ngưỡng rơi 5 ATR do Claude chọn theo bảng trên. Nến 25/12:
  dao găm 6 mã (5 qua cổng), song kiếm 1 (0), vượt mây 9 (7), breakout 0, cường độ yếu 0.
- **Cải tiến theo 5 bước** (26/12/2026, người dùng bảo "cải tiến dựa trên những gì đã biết và tài liệu"): đo lại từ 2017 trên
  1.538 mã (nến kho từ 2013, VNINDEX lấy ở `hoc_may/du_lieu/_VNINDEX.json`), dò trên 2017–2022 rồi kiểm trên 2023–2026, mỗi lệnh ghi
  các yếu tố của tài liệu: xu hướng và cường độ (bước 1, 2), Chikou so mây (bước 3), dao găm / Kijun quanh giá, lời so rủi ro (bước
  4, 5), mây tuần (đa khung), VNINDEX theo 5 bước kèm PSY12 / Ulcer10 (trang 122), KL, Nhóm 6, dao găm / kiếm đi lên. Chỉ một yếu tố
  đúng ở cả hai giai đoạn và có trong tài liệu: **dao găm phía trên giá làm hỏng các chiến lược theo đà** (song kiếm, vượt mây,
  breakout), kể cả khi không chốt ở dao găm mà giữ tới 120 phiên. Nên thêm luật giá phải trên cả hai dao găm. Kết quả sau phí
  0,35%/vòng (trong ngoặc: TB khi cắt mỗi lệnh ở ±30% để bớt ảnh hưởng vài lệnh lời gấp đôi):

  | Chiến lược | 2017–2022 trước → sau | 2023–2026 trước → sau |
  |---|---|---|
  | Song kiếm | 959 lệnh +3,42% (+1,54) → 787 lệnh +4,06% (+1,78) | 914 lệnh +0,52% (−0,22) → 701 lệnh +0,95% (−0,00) |
  | Vượt mây | 6.479 lệnh +3,00% (+0,42) → 4.801 lệnh +4,60% (+1,10) | 5.495 lệnh +1,24% (+0,05) → 3.886 lệnh +1,94% (+0,23) |
  | Breakout | 79 lệnh +2,20% → 75 lệnh +2,29% | 88 lệnh +0,08% → 77 lệnh +0,35% |
  | Mua tại dao găm (không đổi) | 1.190 lệnh +0,62% (−1,04) | 750 lệnh +0,06% (−0,94) |
  | Cường độ yếu (không đổi) | 158 lệnh +1,88% (−0,09) | 100 lệnh −0,62% (−1,83) |

  Trung vị mỗi lệnh của các chiến lược theo đà vẫn âm (nhiều lệnh lỗ nhỏ, ít lệnh lời lớn); năm thị trường xấu (2018, 2022, 2026)
  vẫn lỗ. Đã thử và không đưa vào vì không đúng ở cả hai giai đoạn: xu hướng ao sen so mây, cường độ, mây tuần, VNINDEX trên/dưới
  mây, Chikou VNINDEX, lời/rủi ro tới dao găm, cách Kijun, KL, PSY mã. Dao găm: VNINDEX Ulcer10 ≥ 5 (thị trường hoảng loạn, trang
  122) tốt hơn ở cả hai giai đoạn (138 / 78 lệnh, cắt ±30%: −0,29% / +2,18%) nhưng mẫu nhỏ và trang Tín hiệu chưa có nến VNINDEX
  trong kho; rơi ≥ 8 ATR lại kém hơn (36 lệnh) nên chưa đổi ngưỡng. Nến 25/12 với luật mới: vượt mây 7 mã, các chiến lược khác 0.
- **Đo cách đặt mục tiêu** (26/12/2026, cùng cách đo, 12.299 lệnh, cùng lệnh cho mọi cách, chạm mục tiêu trước tín hiệu thoát thì bán
  ở mục tiêu, sau phí 0,35%/vòng, trong ngoặc TB khi cắt ±30%). Với chiến lược theo đà, 70% lệnh có cản cứng gần nhất cách giá vào
  dưới 1 ATR (42% dưới 0,5 ATR), nên mục tiêu gần làm tỉ lệ thắng tăng gấp đôi mà lời trung bình về quanh 0:

  | Cách đặt mục tiêu | Theo đà 2017–2022 | Theo đà 2023–2026 | Dao găm + yếu 2017–2022 | Dao găm + yếu 2023–2026 |
  |---|---|---|---|---|
  | Không mục tiêu, giữ tới tín hiệu thoát | 31% thắng, +4,50% (+1,19) | 28%, +1,76% (+0,19) | 27%, +2,75% (−1,00) | 26%, −0,36% (−1,94) |
  | Dao găm phía trên (bản trước) | như trên | như trên | 46%, +0,83% (−0,84) | 46%, +0,15% (−0,97) |
  | **Cản cứng ≥ 2 lần chạm, mép dưới (đang dùng)** | 63%, −0,10% (−0,10) | 63%, −0,15% (−0,17) | 60%, −0,26% (−0,37) | 62%, −0,42% (−0,54) |
  | Cản cứng ≥ 3 lần chạm | 62%, −0,09% | 61%, +0,03% | 59%, −0,18% | 60%, −0,60% |
  | Chỉ đỉnh gần nhất | 62%, −0,17% | 61%, −0,34% | 59%, −0,30% | 60%, −0,55% |
  | Đỉnh 52 tuần / nhịp đo | 43%, +1,21% (+0,87) | 38%, +0,88% (+0,52) | 47%, −0,08% | 48%, −0,21% |

  Lệnh theo đà: 5.663 / 4.664; dao găm + yếu: 1.200 / 772. Bỏ lệnh có lời/rủi ro tới mục tiêu dưới 3 (luật Price Action) chỉ còn
  ~10% lệnh theo đà, kết quả −0,50% / +0,88%, không đúng ở cả hai giai đoạn. Script đo: `measure_target2.py`, `variants_target.py`
  (scratchpad của phiên, không nằm trong repo).
- **Đo bán 1/2 ở mục tiêu** (cùng lệnh, cùng cách đo; mục tiêu = cản cứng như trên; giữ tối đa 60 phiên, trang thật không giới
  hạn): người dùng chọn bán 1/2 sau bảng này.

  | Cách bán | Theo đà 2017–2022 | Theo đà 2023–2026 | Dao găm + yếu 2017–2022 | Dao găm + yếu 2023–2026 |
  |---|---|---|---|---|
  | Bán hết ở mục tiêu | 63% thắng, −0,10% (−0,10) | 63%, −0,15% (−0,17) | 60%, −0,26% (−0,37) | 62%, −0,42% (−0,54) |
  | Bán 1/2, phần còn lại theo luật thoát | 36%, +2,20% (+1,41) | 33%, +0,80% (+0,44) | 31%, +1,25% (+0,14) | 30%, −0,39% (−0,86) |
  | **Như trên, dao găm + yếu thêm cắt Kijun (đang dùng)** | như trên | như trên | 52%, +0,47% (−0,05) | 56%, +0,18% (−0,38) |
  | Bán 1/2 rồi dời cắt lỗ lên giá vào (tham khảo) | 37%, +1,45% (+0,87) | 35%, +0,66% (+0,41) | 36%, +1,26% (+0,25) | 35%, −0,04% (−0,51) |

  Cắt Kijun cho dao găm + yếu tốt hơn ở 2023–2026, kém hơn ở 2017–2022 (TB thô); chọn vì hai chiến lược này không có tín hiệu yếu
  nào khác ngoài cắt lỗ. Dời cắt lỗ về giá vào làm kém đi nên không dùng. Script: `measure_half.py`, `summary_half.py`.
- **Đo cắt lỗ quanh 4% giá vốn** (26/12/2026, cùng lệnh, bán 1/2 ở mục tiêu, phần còn lại theo tín hiệu yếu như bản đang chạy;
  12.648 lệnh; sau phí, trong ngoặc TB khi cắt ±30%). Cắt lỗ theo tài liệu trung vị cách giá vào 5,1% (song kiếm, breakout 10,5%):

  | Cắt lỗ | Theo đà 2017–2022 | Theo đà 2023–2026 | Dao găm + yếu 2017–2022 | Dao găm + yếu 2023–2026 | Tất cả 2017–2022 | Tất cả 2023–2026 |
  |---|---|---|---|---|---|---|
  | Theo tài liệu, xét giá đóng cửa | 36%, +2,20% (+1,41) | 33%, +0,80% (+0,44) | 53%, +0,33% | 56%, +0,11% | 39%, +1,82% (+1,10) | 36%, +0,69% (+0,31) |
  | Giá vào − 4%, xét giá đóng cửa | 31%, +1,75% (+1,08) | 30%, +0,79% (+0,51) | 49%, +0,17% | 53%, −0,10% | 34%, +1,44% (+0,82) | 34%, +0,65% (+0,39) |
  | **Giá vào − 4%, chạm trong phiên là bán (đang dùng, như xem giá realtime)** | 25%, +0,96% (+0,45) | 26%, +0,37% (+0,14) | 40%, −0,48% | 46%, −0,37% | 28%, +0,67% (+0,21) | 29%, +0,25% (+0,03) |

  Cắt 4% theo giá đóng cửa gần bằng cắt lỗ của tài liệu ở 2023–2026; chạm trong phiên là bán thì bị rung lắc trong phiên quét ra
  nhiều hơn, kém rõ ở cả hai giai đoạn. Đã báo người dùng để chọn. Script: `measure_stop4.py`, `summary_stop4.py`.

## 6. Bộ lọc đã lưu, tab Nhóm chỉ báo (26/12/2026)

Người dùng yêu cầu: lưu bộ lọc theo thứ tự đánh số, đổi tên được như nhóm chỉ báo, trình bày gọn trong một bảng nhỏ hiện bằng
popup; dùng được cho chức năng khác (người dùng chọn Tín hiệu và Quản lý danh mục); lưu trên server.

- **Lưu ở `instance/saved_filters.json`** (`services/saved_filters.py`, `app.extensions["saved_filters"]`), không cần bảng
  database. Tối đa 30 bộ. Thứ tự trong file là số thứ tự (1, 2, 3...); `id` không dùng lại sau khi xóa. Tên mặc định "Bộ lọc N"
  (N nhỏ nhất chưa dùng). spec lưu đã qua `normalize_spec` (bỏ tên, giới hạn).
- **Trang Bộ lọc**: nút "Bộ lọc đã lưu (n)" mở popup bảng (#, Tên, Điều kiện, Tín hiệu, Danh mục, Mở / Ghi đè / ✕). Bấm tên để đổi
  tên (Enter lưu, Esc bỏ), ▲▼ đổi thứ tự. Nút "Lưu" ghi vào bộ đang mở; chưa mở bộ nào thì lưu thành bộ mới và cho đặt tên ngay.
  URL `?saved=3` mở bộ đã lưu (`&q=` khi đã sửa chưa lưu). Bộ lọc cũ trong trình duyệt (localStorage `stockboard.filters.saved`)
  được chuyển lên server một lần rồi xóa khỏi trình duyệt. Nút "Dùng cho Tín hiệu" cũ bỏ: chọn ở cột Tín hiệu của popup.
- **Trang Tín hiệu**: bộ lọc chọn ở cột Tín hiệu lọc thêm **điểm mua mới** (`SignalService._user_filter`, sau điểm mua Ichimoku);
  mục đang theo dõi không bị lọc. Chưa chọn: như cũ. Bộ lọc không chạy được: lần quét đó không thêm điểm mua mới, ghi `warnings`.
  `last.filter` của lần quét: `{name, kept, of}`.
- **Trang Quản lý danh mục**: ô "Bộ lọc" ở đầu trang (cột Danh mục của popup, chọn ở trang nào cũng được) đánh dấu ✓ đạt / ✗ không
  đạt cạnh tên mã ở cả hai tab, rê chuột xem từng điều kiện. Lọc theo nến đóng cửa của kho (`live: false`), cùng phiên với giá
  của trang. Khác ô lọc tín hiệu người dùng đã bỏ cùng ngày.
- **Tab Nhóm chỉ báo** (cột trái trang Bộ lọc): đọc các nhóm chỉ báo người dùng cài trên biểu đồ (`indicators/groups.js` và bản đã
  sửa trong localStorage `stockboard.indicatorGroups`, kể cả nhóm tự tạo); mỗi chỉ báo trong nhóm hiện các tiêu chí của nó theo
  bảng `INDICATORS` (`filter_criteria.py`), bấm thêm thì điền sẵn tham số của chỉ báo (MA 200 → n = 200). Test
  `test_indicator_map_covers_chart_groups` bắt thêm chỉ báo vào `groups.js` mà quên bảng này.

## 7. Backtest bộ lọc (31/12/2026)

Code: `loc_backtest/tinh_diem.py` (chạy đúng hàm của trang Bộ lọc trên từng phiên quá khứ, khoảng 25 phút, chỉ đọc kho), rồi
`loc_backtest/danh_gia.py` (`do`: dò tổ hợp, khoảng 2 phút; `bang`: in bảng `BACKTEST` của `filter_criteria.py`).

**Cách đo.** 515.269 điểm (mã × phiên) từ 2018, GTGD TB20 ≥ 3 tỷ. Mua giá mở cửa phiên sau, mở cửa kịch trần thì bỏ; bán sớm nhất T+3, khi
đóng cửa lỗ 4% hoặc dưới MA20, tối đa 60 phiên; trừ phí, thuế 0,35%. Dò 5.148 tổ hợp 2–3 điều kiện, **chọn trên 2018–2022, kiểm trên
2023–2026**. "Vượt" = lãi bình quân trừ lãi của mọi mã đủ thanh khoản mua cùng ngày.

| Bộ lọc | 2018–2022: lãi/lệnh, lời ÷ lỗ, vượt | 2023–2026: lãi/lệnh, lời ÷ lỗ, vượt | Mã mỗi phiên |
|---|---|---|---|
| Mua mọi mã | +0,28%, 1,10, −0,43 | −0,25%, 0,88, −0,06 | — |
| **Nền khô gần đỉnh** | +2,56%, 2,29, +1,06 | +1,09%, 1,66, +1,12 | 1–2 |
| **Tiền vào, trên hai dao găm** | +2,51%, 1,84, +0,51 | +0,33%, 1,11, +0,26 | ~29 |
| **Mạnh hơn VN-Index, dải BB mở** | +3,16%, 1,96, +1,02 | +0,25%, 1,07, +0,17 | ~15 |
| **Sát đỉnh 52 tuần, ít giật** | +3,48%, 2,24, +1,19 | +0,17%, 1,06, +0,53 | ~23 |
| Nền tích lũy chặt (mẫu cũ) | +1,95%, 1,84, +0,60 | +0,83%, 1,47, +0,36 | |
| ITP: 5 chiến lược mua | +1,60%, 1,52, −0,20 | +0,53%, 1,19, +0,48 | |

**Ghép với điểm mua Ichimoku của trang Tín hiệu:**

| Điểm mua Ichimoku | 2018–2022 | 2023–2026 |
|---|---|---|
| Không trùng bộ nào | +1,34% (3.003 lệnh) | +0,33% (2.509 lệnh) |
| Trùng ít nhất một bộ | +2,46% (1.930 lệnh) | +0,66% (2.063 lệnh) |
| Trùng từ hai bộ | +3,03% (941 lệnh) | +0,77% (1.034 lệnh) |

**Điều cần nhớ:**

- Phần lớn mẫu cũ **lỗ sau phí ở 2023–2026** (vượt đỉnh 20 phiên −0,44%, phá đỉnh cấu trúc −0,49%, RSI thoát quá bán −0,37%, Nhóm 1–6 quanh
  −0,1 tới −0,3%). Mẫu vẫn giữ để tìm mã, trang Bộ lọc ghi số đo ngay dưới tên mẫu.
- Lãi 2023–2026 của ba bộ sau chỉ nhỉnh hơn phí và chưa vượt ngưỡng tin cậy thống kê (t theo tháng −0,1 tới 1,7); Nền khô t = 2,2.
  Chỉ khoảng một phần ba số lệnh lời: lãi đến từ ít lệnh lớn. 2018, 2022 và 2026 thị trường xấu thì phần lớn các bộ vẫn lỗ.
- Nền khô gần đỉnh là biến thể của mẫu Nền tích lũy chặt, được thử thêm sau khi đã xem số 2023–2026 của mẫu đó, nên số thật có thể kém hơn bảng.
- Lọc thêm "VN-Index trên MA50" không giúp gì rõ ở 2023–2026 nên không đưa vào.
- `market_panic_dagger` đẹp ở 2023–2026 (+3,85%) nhưng âm ở 2018–2022 và chỉ gồm vài đợt hoảng loạn: không coi là đã kiểm chứng.
- Không đo được: tiêu chí cơ bản, khối ngoại, giá trong phiên (kho không có số quá khứ). Kho không có mã đã hủy niêm yết nên mọi số hơi đẹp hơn
  thật. Trang Tín hiệu bán ngay khi giá chạm cắt lỗ trong phiên và chốt 1/2 ở mục tiêu, khác cách đo ở đây.
