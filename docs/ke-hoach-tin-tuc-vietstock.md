# Kế hoạch: tích hợp tin tức Vietstock (RSS)

> Trạng thái: **đã làm phần chính ngày 26/12/2026**, rộng hơn kế hoạch này: RSS của 7 báo (không chỉ Vietstock), trang
> `/tin-tuc`, mục Tin tức ở thanh bên phải trang biểu đồ, tin theo mã lấy thêm từ CafeF và VNDirect. Code và số đo nguồn: docstring
> đầu `app/services/news.py`. Chưa làm: đánh dấu tin lên nến, lưu lịch sử tin. TCBS activity-news đã trả 404 (26/12/2026).
> Phần dưới là bản khảo sát ngày 12/12/2026, giữ để tham khảo.

## Tóm tắt

`https://vietstock.vn/830/chung-khoan/co-phieu.rss` là **RSS tin tức** (bài viết về cổ phiếu), **không phải dữ liệu giá**. Nó không làm giảm độ trễ giá của hệ thống. Dùng được để thêm mục **Tin tức theo mã** ở trang chi tiết, và tùy chọn đánh dấu tin lên biểu đồ.

## Kết quả khảo sát

| Mục | Thực tế (12/12/2026) |
|---|---|
| Nội dung | 20 bài mới nhất. Mỗi bài có `title`, `link`, `description` (HTML: ảnh nhỏ + tóm tắt), `pubDate`, `guid`. Không có giá, khối lượng. |
| Độ mới | 20 bài trải khoảng 2,5 ngày, 6–10 bài mỗi ngày. `lastBuildDate` là lúc server tạo file RSS, không phải giờ có tin. |
| Tốc độ | Lần gọi đầu 15 giây, các lần sau 0,04–0,1 giây (Vietstock có cache). |
| Feed khác | vietstock.vn/rss có 108 feed theo chuyên mục (ví dụ `/0/tin-moi.rss`, `/144/chung-khoan.rss`). Không có feed theo từng mã. |
| robots.txt | Không chặn `.rss`. |
| Bản quyền | Trang RSS mô tả đây là tiện ích cho bạn đọc, ghi "© Bản quyền thuộc về Vietstock". |

## Phạm vi

- **Làm:** đọc RSS ở server, gắn mã cổ phiếu cho từng bài, API `/api/news`, khung Tin tức ở trang chi tiết mã.
- **Tùy chọn (cần chốt):** đánh dấu tin lên nến; lưu lịch sử tin.
- **Không làm:** giá thời gian thực (cần nguồn khác, xem mục cuối).

## Thiết kế

### Server

- **`app/services/news.py`, lớp `NewsClient(timeout, cache_ttl, feeds)`:** làm giống `HistoryClient`, đăng ký `app.extensions["news"]` trong `create_app`. Lỗi ném `NewsError` và dùng chung handler 502.
- **Cấu hình (`app/config.py`, `.env.example`):**
  - `NEWS_FEEDS`: danh sách feed, mặc định `830/chung-khoan/co-phieu,0/tin-moi`.
  - `NEWS_CACHE_TTL`: mặc định 120 giây.
  - `NEWS_TIMEOUT`: mặc định 20 giây, vì lần gọi đầu có thể mất 15 giây.
- **Đọc feed:**
  - Dùng `xml.etree`, không thêm thư viện.
  - Tách ảnh và tóm tắt khỏi HTML của `description`.
  - `pubDate` đổi sang unix giây.
  - Gộp các feed, bỏ trùng theo `guid`, sắp xếp mới nhất trước.
- **Cache và xử lý lỗi:** hết hạn cache mà gọi lỗi hoặc chậm thì trả **bản cũ gần nhất** kèm `stale: true`, không để trang trống.
- **Gắn mã cho bài:**
  - Tìm `\b[A-Z][A-Z0-9]{2}\b` trong tiêu đề và tóm tắt.
  - Chỉ giữ những chuỗi có trong **danh sách mã thật**: lấy từ screener TradingView thị trường `vietnam`, cache 24 giờ.
  - Bỏ các từ như HNX, HSX, HOSE, ETF, VND.
- **API:** `GET /api/news?symbol=HOSE:VIC&limit=20`
  - Kiểm tra `symbol` bằng `_valid_ticker` như các route khác. `limit` tối đa 50. Không có `symbol` thì trả tin mới nhất.
  - Trả về `{ items: [{ title, link, summary, image, published, symbols }], source: "Vietstock", stale, fetched_at }`.

### Giao diện

- **`templates/symbol.html` + `static/js/news.js`:** khung "Tin tức" dưới biểu đồ.
  - Mỗi tin hiện ảnh nhỏ, tiêu đề (link mở tab mới, `rel="noopener noreferrer"`), giờ đăng kiểu "2 giờ trước", và dòng "Nguồn: Vietstock".
  - Mã không có tin thì hiện tin thị trường chung, có ghi rõ là tin chung.
  - Tự làm mới mỗi 5 phút, chỉ khi tab đang mở.
- **Tùy chọn, đánh dấu tin lên biểu đồ:**
  - Dùng `createSeriesMarkers` của Lightweight Charts, giống biểu tượng F/S trên TradingView. Rê chuột hiện tiêu đề.
  - Bật/tắt như một chỉ báo trong hộp **ƒx Chỉ báo**.

### Tùy chọn: lưu lịch sử tin

Feed chỉ giữ 20 bài (khoảng 2–3 ngày). Muốn xem tin cũ hơn của một mã thì phải:

- Chạy tác vụ nền đọc feed mỗi 5–10 phút, lưu vào SQLite: bảng `news(guid PK, title, link, summary, image, published)` và bảng `news_symbols(guid, symbol)`. Giữ 90 ngày.
- Lưu ý: app hiện không lưu gì. Tác vụ nền cần chạy ở **một** tiến trình riêng (cron hoặc lệnh `flask`), không chạy trong mỗi worker của WSGI.

## Các bước

1. `NewsClient`, cấu hình và test đọc feed bằng file mẫu `tests/fixtures/vietstock_co_phieu.xml` (lưu từ feed thật, không gọi mạng khi test).
2. Route `/api/news` và test API (mock `NewsClient` như `test_api.py`).
3. Khung Tin tức ở trang chi tiết mã.
4. (Tùy chọn) Đánh dấu tin lên biểu đồ.
5. (Tùy chọn) Lưu lịch sử bằng SQLite và tác vụ nền.
6. Cập nhật README: nguồn, độ trễ, bản quyền.

## Kiểm thử

- **Đọc feed:** đúng 20 bài; bỏ trùng giữa 2 feed; sắp xếp theo giờ; tách được ảnh và tóm tắt; `description` hỏng không làm lỗi cả feed.
- **Gắn mã:** "VIC giữ điểm cho VN-Index" → `VIC`; "Tự doanh mua ròng cổ phiếu HNX" → không gắn mã nào.
- **Cache:** gọi lần hai trong thời hạn cache thì không gọi mạng; mạng lỗi thì trả bản cũ với `stale: true`.
- **API:** `symbol` sai định dạng trả 400; `limit` vượt quá thì bị kẹp ở 50.
- **Thủ công:** mở trang VIC, FPT thấy tin đúng mã; ngắt mạng vẫn thấy tin cũ.

## Rủi ro và điều khoản

- **Bản quyền:** chỉ hiện tiêu đề, tóm tắt ngắn, ảnh nhỏ và **link về bài gốc**, luôn ghi "Nguồn: Vietstock". **Hỏi Vietstock trước khi dùng thương mại.**
- **Feed đổi định dạng:** đọc phòng thủ, thiếu trường thì bỏ qua bài đó.
- **Tần suất gọi:** chỉ server gọi (có cache), trình duyệt không gọi thẳng Vietstock.
- **Gắn nhầm mã:** chỉ giữ mã có trong danh sách thật; chấp nhận sót tin không ghi mã trong tiêu đề hoặc tóm tắt.

## Nguồn thay thế cần đánh giá

- **TCBS, tin theo từng mã:** `GET https://apipubaws.tcbs.com.vn/tcanalysis/v1/ticker/{MÃ}/activity-news?page=0&size=20` (người dùng gửi ngày 12/12/2026, **chưa kiểm tra**).
  - Nếu chạy được thì tốt hơn RSS ở hai điểm: tin đã gắn sẵn theo mã (không phải tự đoán mã), và có phân trang nên xem được tin cũ mà không cần tự lưu lịch sử.
  - Đây là API nội bộ của TCBS, không công bố cho bên ngoài. Cần cân nhắc quyền sử dụng như với RSS.

## Cần chốt trước khi làm

1. Có làm đánh dấu tin lên biểu đồ không?
2. Có lưu lịch sử tin (SQLite + tác vụ nền) không?
3. Dùng những feed nào ngoài "Cổ phiếu"?
4. Dự án có dùng thương mại không? Nếu có thì cần xin phép Vietstock.
