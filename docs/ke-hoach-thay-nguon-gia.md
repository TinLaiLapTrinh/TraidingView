# Kế hoạch: thay nguồn giá TradingView

> Trạng thái: **Phương án 3 đã làm ngày 14/12/2026**, nhưng dùng **DNSE OpenAPI** (API chính thức, có
> API key, WebSocket `tick.G1`) thay cho VPS ở mục A. Xem [app/services/dnse.py](../app/services/dnse.py)
> và mục "Giá realtime DNSE" trong README. Phương án 1/2 (bỏ hẳn TradingView) vẫn chưa làm.
> Viết ngày 12/12/2026.
> Mục tiêu: thay nguồn giá hiện tại (TradingView, chậm ~15 phút) bằng nguồn Việt Nam cập nhật nhanh
> hơn (realtime hoặc gần realtime). Lịch sử nến (VNDirect) **không** đổi trong kế hoạch này.

## 1. TradingView đang lo những gì

Toàn bộ nằm trong [app/services/tradingview.py](../app/services/tradingview.py), gọi qua 4 hàm. Route
không gọi thẳng TradingView, nên nếu giữ **nguyên 4 hàm này** (cùng tên, cùng dạng trả về) thì
`routes/api.py` và frontend không phải sửa.

| Hàm | Dùng ở | Trả về (các field frontend đang đọc) |
|---|---|---|
| `screener(market, sort, order, page, limit, query)` | `/api/screener`, bảng giá | `items[]`: symbol, description, price, change, change_pct, volume, market_cap, exchange, sector, currency, ticker; kèm total/page/limit |
| `quotes(tickers)` | `/api/quotes` | như trên, cho danh sách mã |
| `symbol(ticker)` | `/api/symbol`, trang chi tiết, **và** `/api/history` (đọc `type` để chọn đơn vị giá) | thêm: type, industry, open, high, low, high_52w, low_52w, pe, eps, sma20, sma50, rsi, recommend |
| `search(text)` | ô tìm mã | ticker, symbol, description, exchange, currency |

**Điểm mấu chốt:**
- TradingView phủ **cả quốc tế** (Mỹ, Anh, Nhật… — xem `MARKETS`). Các nguồn Việt Nam chỉ có HOSE/HNX/UPCOM.
- `symbol()` trả **cơ bản doanh nghiệp** (P/E, EPS, vốn hóa, 52 tuần) và **chỉ số kỹ thuật** (SMA/RSI/`recommend`). Bảng giá VPS/SSI **không có** nhóm này.
- `type` (stock/index/fund) được `/api/history` dùng để chọn đơn vị giá — nguồn mới phải nói được mã là cổ phiếu hay chỉ số.

## 2. Nguồn thay thế (đều chưa kiểm tra cấu trúc trả về)

Mọi nguồn dưới đây là **API nội bộ**, miễn phí để xem trên web của họ, không công bố cho bên ngoài.
Rủi ro bị đổi/chặn như nguồn hiện tại, xem mục Rủi ro.

### A. VPS — realtime qua Socket.IO (giá khớp lệnh)
- Socket: `wss://bgdatafeed.vps.com.vn/socket.io/?EIO=4&transport=websocket`, header `Origin: https://banggia.vps.com.vn`.
- Đăng ký: emit `regs` với `{"action":"join","list":"FPT,HPG,..."}` (`"leave"` để hủy).
- Nhận: sự kiện `stock` (cổ phiếu), `index` (chỉ số). Máy chủ chủ động đẩy khi có khớp lệnh.
- Ảnh chụp lúc mở (REST, `bgapidatafeed.vps.com.vn`): `/getliststockdata/<list>`, `/getlistallstock`, `/getlistindexdetail/...`.
- **Có:** giá, tham chiếu/trần/sàn, khối lượng, 3 bước giá mua/bán, realtime. **Không có:** P/E, EPS, vốn hóa, sector, 52 tuần, `recommend`.

### B. SSI iBoard — REST (bảng giá)
- `GET https://iboard-query.ssi.com.vn/stock/exchange/hose` (cả sàn một lần gọi).
- `POST https://iboard-query.ssi.com.vn/stock/multiple` body `{"stocks":["VCB",...]}`, header `Referer: https://iboard.ssi.com.vn/`.
- **Có:** giá/tham chiếu/trần/sàn/khối lượng/giá trị/bước giá. **Không realtime** (phải hỏi lại định kỳ). Cơ bản doanh nghiệp: cần kiểm tra thêm.
- SSI còn có **FastConnect Data** (API chính thức, có đẩy realtime) nhưng cần tài khoản + khóa — nằm ngoài phạm vi "không cần key".

### C. TCBS — REST
- Cơ bản doanh nghiệp theo mã (P/E, EPS, vốn hóa…): có các endpoint `tcanalysis`, **cần kiểm tra đường dẫn và field**.
- Nến lịch sử: trùng với VNDirect đang dùng, không cần.

#### Cấu trúc gói `stock` của VPS (đọc từ JS bảng giá, chưa xác minh bằng kết nối thật)
`stock` đẩy về là object có khóa tên (nên bám theo khóa, **không** bám thứ tự cột):

| Khóa | Nghĩa | Map sang field frontend |
|---|---|---|
| `sym` | mã | symbol |
| `lastPrice` / `lastVolume` | giá / KL khớp gần nhất | price / (— ) |
| `r` / `c` / `f` | tham chiếu / trần / sàn | (mới; frontend chưa có ô) |
| `highPrice` / `lowPrice` | cao / thấp | high / low |
| `avePrice` | giá trung bình | (— ) |
| `lot` | tổng khối lượng | volume |
| `change` / `changePc` | thay đổi / % | change / change_pct |
| `fBVol` / `fSVolume` | khối ngoại mua / bán | (mới) |
| `g1`…`g6` | 6 bước giá (3 mua, 3 bán), mỗi cái `giá\|KL\|màu` | bước giá mua/bán (mới) |
| `g7` | dư mua / dư bán | (mới) |

- REST `/getliststockdata/<list>` trả **chuỗi dẹt ngăn bằng `|`** (ví dụ `id|sym|<3 bước mua>|<khớp>|<3 bước bán>|tổngKL|TC|cao|thấp|TB`). **Thứ tự cột phải xác minh bằng mẫu thật**, không có tài liệu.
- **Đơn vị giá = nghìn đồng** (ví dụ `95.4` = 95.400đ) → nhân 1000 để khớp nến lịch sử (xem mục 4, Đơn vị giá).
- Không có: P/E, EPS, vốn hóa, sector, 52 tuần, `recommend`.

### Khoảng trống cần bù
| Nhóm field | Nguồn bù |
|---|---|
| Giá, khối lượng, trần/sàn, bước giá | VPS (realtime) hoặc SSI (REST) |
| open/high/low | có trong bảng giá VPS/SSI |
| vốn hóa, P/E, EPS, 52 tuần, sector, industry | **cần nguồn cơ bản riêng** (TCBS/SSI) — chưa xác minh |
| sma20, sma50, rsi | tự tính từ lịch sử VNDirect (đã có hàm trong `indicators/`), hoặc bỏ khỏi ô thống kê |
| recommend (khuyến nghị kỹ thuật) | **không có nguồn thay** — bỏ, hoặc tự suy ra từ chỉ báo |
| thị trường quốc tế | **chỉ TradingView có** |

## 3. Ba phương án

### Phương án 1 — Hybrid (khuyến nghị)
Giữ interface 4 hàm. Thêm lớp định tuyến theo sàn:
- Mã **HOSE/HNX/UPCOM** → nguồn Việt Nam (giá realtime/gần realtime).
- Mã khác và phần cơ bản chưa có nguồn thay → vẫn TradingView.
- Ưu: giữ thị trường quốc tế và cơ bản; mã Việt Nam có giá nhanh. Nhược: hai nguồn song song, phức tạp hơn.

### Phương án 2 — Việt Nam-only
Thay hẳn TradingView bằng VPS/SSI (+ TCBS cho cơ bản). Bỏ các thị trường quốc tế trong `MARKETS`.
- Ưu: một hệ nguồn, nhanh. Nhược: mất quốc tế, mất `recommend`, phụ thuộc hoàn toàn nguồn nội bộ VN.

### Phương án 3 — Chỉ nâng cấp realtime, giữ TradingView cho phần còn lại
TradingView vẫn lo screener/search/cơ bản. Thêm **một** kênh realtime VPS chỉ để cập nhật **giá** ở
bảng giá và trang chi tiết (đẩy qua SSE tới trình duyệt). Ít đụng tới code nhất, lợi ích rõ nhất
(giá hết chậm 15 phút) mà không mất gì. Xem [ke-hoach-realtime-vps.md](ke-hoach-realtime-vps.md) khi viết.

**Đề xuất:** làm Phương án 3 trước (giá nhanh, rủi ro thấp), rồi cân nhắc Phương án 1 nếu muốn bỏ hẳn TradingView.

## 4. Thiết kế (áp dụng cho Phương án 1/2)

- **Giữ nguyên interface:** thêm client mới (`app/services/vnquote.py`) có đúng 4 hàm `screener/quotes/symbol/search`,
  trả về đúng các field ở mục 1. Đổi nguồn = đổi dòng đăng ký trong `create_app`, hoặc một lớp router chọn client theo sàn.
- **Chuẩn hóa dữ liệu ở client**, không để lọt dạng riêng của VPS/SSI ra route. Thiếu field thì để `None`
  (frontend đã hiển thị `—` cho giá trị thiếu).
- **Cache** bằng `TTLCache` sẵn có, giống `TradingViewClient`.
- **Cấu hình** (`config.py`, `.env.example`):
  - `QUOTE_SOURCE`: `tradingview` (mặc định) | `vps` | `ssi` | `hybrid`. Mặc định giữ nguyên để không đổi hành vi khi chưa bật.
  - Timeout, cache TTL, danh sách sàn Việt Nam.
- **Đơn vị giá:** VNDirect/TradingView đang quy ước đơn vị đầy đủ (VIC = 237000). Bảng giá VPS/SSI thường tính theo **nghìn đồng** → client mới phải quy đổi để khớp với lịch sử nến, nếu không giá hiện tại và biểu đồ lệch 1000 lần.
- **Fallback:** nguồn mới lỗi/timeout → quay về TradingView (hoặc báo lỗi 502 như hiện tại). Không để trang trắng.

## 5. Các bước

1. **Khảo sát thật (cần được cấp quyền gọi mạng):** gọi thử `/getliststockdata`, `/stock/multiple`,
   endpoint cơ bản của TCBS; lưu mẫu JSON vào `tests/fixtures/`; lập bảng field thật → field frontend.
   Đo đơn vị giá, đo độ trễ trong phiên.
2. **`vnquote.py`** với 4 hàm, chuẩn hóa field, cache; test bằng fixture (không gọi mạng).
3. **Cấu hình `QUOTE_SOURCE`** và lớp router (Phương án 1) hoặc đổi đăng ký (Phương án 2).
4. **Bù cơ bản** (vốn hóa, P/E, EPS…) từ TCBS/SSI, hoặc ẩn các ô chưa có nguồn.
5. **(Realtime, Phương án 3)** kênh SSE đẩy giá — tách sang [ke-hoach-realtime-vps.md].
6. **README:** cập nhật nguồn, độ trễ, đơn vị giá, rủi ro.

## 6. Kiểm thử

- **Chuẩn hóa:** từ fixture của nguồn mới dựng đúng các field frontend; thiếu field → `None`, không lỗi.
- **Đơn vị giá:** giá hiện tại của VIC cùng đơn vị với nến lịch sử (không lệch 1000 lần).
- **screener:** sort/order/page/limit/query hoạt động; `market` không hỗ trợ → 400 như cũ.
- **symbol:** mã không tồn tại → `None` → route trả 404 như cũ; `type` phân biệt được cổ phiếu/chỉ số (để `/api/history` chọn đúng đơn vị).
- **Fallback:** nguồn mới lỗi → quay về TradingView hoặc 502; test bằng cách mock client ném lỗi.
- **Không hồi quy:** `test_api.py` cũ vẫn xanh.

## 7. Rủi ro

- **API nội bộ, không cam kết:** VPS/SSI/TCBS có thể đổi định dạng hoặc chặn IP bất cứ lúc nào. Gói mọi chỗ gọi trong một file để dễ sửa, như `tradingview.py` hiện nay.
- **Bản quyền dữ liệu realtime:** giá khớp lệnh HOSE/HNX là dữ liệu có bản quyền; phân phối lại thường cần giấy phép. Dùng cá nhân/nội bộ rủi ro thấp; công khai/thương mại cần cân nhắc pháp lý và nên hỏi nhà cung cấp.
- **Mất tính năng:** bỏ TradingView là mất thị trường quốc tế và `recommend`. Nêu rõ trong README nếu chọn Phương án 2.
- **Đơn vị và múi giờ:** dễ sai đơn vị giá (nghìn đồng vs đồng) và giờ phiên — phải kiểm tra bằng fixture thật.

## 8. Cần chốt trước khi làm

1. Chọn phương án nào (1 hybrid / 2 VN-only / 3 chỉ thêm realtime)?
2. Có cần giữ thị trường quốc tế không? (nếu có → không bỏ hẳn TradingView)
3. Nguồn cho cơ bản doanh nghiệp (vốn hóa, P/E, EPS): TCBS, SSI, hay tạm ẩn các ô đó?
4. Dùng cá nhân/nội bộ hay công khai? (quyết định mức rủi ro chấp nhận được)
5. Cấp quyền gọi tới các máy chủ VPS/SSI/TCBS để khảo sát (bước 1).
