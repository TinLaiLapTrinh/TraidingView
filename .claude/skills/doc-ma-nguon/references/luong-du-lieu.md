# Luồng dữ liệu

```
TradingView ──REST──► tradingview.py ──► /api/screener, /symbol, /quotes, /search ──► bảng giá, đầu trang chi tiết
VNDirect ────REST──► history.py ─────► /api/history ──► biểu đồ nến
                          ├──► collector.py (CLI) ──► DB: symbols, candles, fundamentals
                          └──► rrg.py (VNINDEX, nến giờ)
DNSE ──WebSocket + REST──► dnse.py ──► /api/stream (SSE), nến giây của /api/history
VPS ───Socket.IO + REST──► vps.py ───► rrg.py ──► /api/rrg, /api/rrg/stream (SSE) ──► trang RRG
DB ──► filters.py ──► /api/filter        DB ──► /api/groups        DB ──► rrg.py
RSS các báo, CafeF tin DN ──► news.py ◄── history.py (tin VNDirect) ──► /api/news, /api/news/symbol ──► trang Tin tức, mục Tin tức
```

## 1. Bảng giá

Việt Nam: `board.js` hỏi `/api/board` mỗi 2 giây trong phiên (30 giây ngoài giờ) → `BoardService` (SSI; VPS cho phái sinh, trái phiếu, dự phòng; VNDirect cho thỏa thuận), chỉ nhận dòng đổi; mã đang hiện nhận thêm lệnh khớp DNSE qua `/api/stream`. Dải chỉ số: `/api/board/indexes` mỗi 3 giây, số từ VPS `getlistindexdetail` (KL, GT gồm thỏa thuận), VPS lỗi thì VNDirect kèm `fallback`; đồ thị, khối ngoại, thỏa thuận từ `home.market()`.

Quốc tế: `screener.js` gọi `/api/screener` mỗi `REFRESH_INTERVAL` giây. Thị trường Việt Nam → `HomeService.price_board` (services/home.py): giá phiên cả ba sàn từ VNDirect `session_prices`, cùng bản giữ của trang chủ; tên, nhóm ngành, vốn hóa từ kho. Đổi từ TradingView ngày 28/12/2026 vì bộ quét TradingView chỉ liệt kê 1.221 mã (VNDirect 1.515) và còn ghi sàn cũ cho 299 mã đã sang HOSE. VNDirect lỗi mà chưa có bản nào thì route lùi về TradingView, ghi `fallback`. Thị trường khác → `TradingViewClient.screener` (cache `CACHE_TTL`) → `_attach_groups` gắn nhóm ngành từ DB. Cùng lúc `Realtime.watch` đăng ký các mã của trang đang xem; giá DNSE về thì `Realtime.overlay` đè lên dữ liệu TradingView.

## 2. Biểu đồ nến

Mỗi ô biểu đồ (`chart-cell.js`) tự tải: `load(res)` → `/api/history/<ticker>`:

- Hỏi TradingView trước để biết mã là chỉ số hay cổ phiếu (đơn vị giá khác nhau).
- Khung `D` của cổ phiếu: finfo, lỗi hoặc không có thì dchart. Phút và chỉ số: dchart. Khung `60`: DNSE (`DnseChartClient`), lỗi thì dchart; `source` trong phản hồi cho biết nguồn thực sự dùng. RRG vẫn lấy nến giờ từ dchart.
- Khung giây: `DnseStream.trade_bars` tải nhật ký lệnh khớp của phiên gần nhất rồi gom nến.
- Khung 4 giờ, Tuần, Tháng: server không có; trình duyệt hỏi nến `60` (4 giờ) hoặc `D` rồi gộp (`TA.group`).

Sau đó nến cuối chạy theo sự kiện `bar` của `/api/stream` (một luồng chung cho mọi ô, đăng ký bằng danh sách `ticker@khung`); chỉ báo, kể cả Ichimoku dự phóng, tính lại ngay trên trình duyệt. Server không tính chỉ báo cho biểu đồ. Ichimoku dự phóng cần mây của 5 khung nên tự tải thêm nến `60` và `D` của mã đang xem qua cùng `/api/history`, chạy nền, làm mới mỗi 5 phút.

## 3. Giá realtime DNSE

Trình duyệt mở `/api/stream` → `DnseStream.subscribe` tăng bộ đếm (kênh, mã) → luồng nền `_sync` gửi đăng ký lên WebSocket và lấy ảnh chụp REST (tham chiếu, trần, sàn, lệnh gần nhất) → lệnh khớp vào `_merge` → `Subscriber.notify` → SSE đẩy giá mới nhất. Đóng tab thì giảm bộ đếm; hết người xem 2 phút thì đóng WebSocket.

## 4. RRG

`rrg.js` mở `/api/rrg/stream` → `RrgService.compute`:

1. VNINDEX ngày từ VNDirect; nến cuối cho biết phiên hiện tại.
2. Mã, nhóm ngành, vốn hóa, giá đóng cửa từ DB (cache 30 phút).
3. `VpsFeed.ensure_running` bật nguồn VPS nếu chưa chạy; giá VPS thay giá đóng cửa của phiên hiện tại.
4. Lọc thanh khoản → chỉ số ngành theo vốn hóa, hoặc từng cổ phiếu → RS-Ratio, RS-Momentum.

Mỗi giây route so `version()`; nguồn có giá mới thì tính và đẩy, không thì chỉ giữ kết nối.

## 5. Kho dữ liệu

CLI `refresh-*` → `collector.py` → `store.py` → DB. App web không tự nạp kho và không có lịch tự chạy: kho cũ thì Bộ lọc, Nhóm ngành và RRG cũng cũ theo.

## Chỗ README và docs cũ hơn code

Đối chiếu ngày 18/12/2026. Kiểm tra lại code trước khi dựa vào danh sách này.

- README, mục Cấu trúc: thiếu `groups.py`, `store.py`, `collector.py`, `filters.py`, `indicators.py`, `cli.py`, `models.py`, trang `/nhom-nganh`; bảng API thiếu `/api/groups` và `/api/filter`.
- README ghi RRG chỉ có khung `D|W`; code có thêm `H`, và đuôi của khung Ngày lấy mẫu theo giờ.
- README ghi RRG dùng ngành TradingView, ví dụ `sector=Banks,Securities`; code ưu tiên nhóm kiểu CTCK (`symbols.group_name`), nên khóa thường là `Ngân hàng`, `Chứng khoán`.
- README ghi bỏ ngành dưới 3 mã; code dùng `MIN_GROUP` = 2 và bù thêm mã cho nhóm nhỏ.
- README ghi độ dày nét RRG 1–6; giao diện có 4 mức.
- README ghi giá VPS cho mã HOSE + HNX; mặc định `RRG_EXCHANGES` có cả UPCOM.
- `docs/ke-hoach-bo-loc-chi-bao.md` ghi "chưa làm"; kho nến và bộ lọc giá cắt SMA đã có. Phần còn lại của kế hoạch chưa làm.

## Lỗi đã biết, chưa sửa

Thấy ngày 18/12/2026. Sửa xong thì xóa dòng đó.

- **SuperTrend nối chéo khi đảo chiều:** `placeLine` chèn điểm trống cho `gaps`, nhưng LineSeries của Lightweight Charts vẫn nối hai đầu.
- **Ngày lễ:** nến tương lai trên biểu đồ chỉ bỏ thứ Bảy, Chủ nhật.
