# Nguồn dữ liệu

## Ai cung cấp gì

| Nguồn | File | Dùng cho | Đặc điểm |
|---|---|---|---|
| TradingView scanner | `tradingview.py` | Bảng giá quốc tế (Việt Nam chỉ khi VNDirect lỗi: bộ quét thiếu gần 300 mã), chi tiết mã (mã vừa đổi sàn tra qua sàn cũ, `_vn_moved`), tìm kiếm, cơ bản; giá hàng hóa (`futures()` hỏi thị trường `global`, trang Hàng hóa) | Không chính thức, chậm khoảng 15 phút, có quốc tế; CFD giao ngay (TVC:, OANDA:) và FX_IDC realtime, khối lượng 0; hợp đồng tương lai trễ 10–30 phút tùy sàn (`update_mode`); websocket biểu đồ báo symbol_error cho mọi mã SHFE |
| Simplize | `simplize.py` | Giá hàng hóa trong nước cho trang Hàng hóa: cá tra, tôm, heo hơi, thép D10, xăng dầu, vàng | Không chính thức, không khóa; giá theo ngày (heo hơi theo tuần), điểm lúc 00:00 UTC; phần lớn là nghìn đồng, nhân trong `SCALE` |
| SJC | `sjc.py` | Giá vàng miếng SJC niêm yết | Trang công khai của SJC; giờ niêm yết là giờ Việt Nam, đổi ra unix ms |
| VNDirect finfo | `history.py` | Giá phiên cả thị trường (`stock_prices`, trang chủ, tab Thỏa thuận của Bảng giá, `/api/screener`), nến ngày cổ phiếu/ETF, danh sách mã, chỉ số cơ bản; khối ngoại, tự doanh, giá trị giao dịch (`stock_prices`: `nmValue`, `ptValue` là đồng), cổ tức, sở hữu cho thanh thông tin | Không chính thức; có cả giá gốc và giá điều chỉnh; không có chỉ số |
| VNDirect dchart | `history.py` | Nến phút; nến giờ và nến ngày của chỉ số khi DNSE lỗi | Không chính thức; chỉ có giá điều chỉnh; đôi lúc chậm 10–25 giây; giá thấp của chỉ số khác DNSE |
| DNSE | `dnse.py` | Giá khớp lệnh, nến đang chạy, nến giây, lệnh khớp có chiều (sổ lệnh, mức giá) | Chính thức, cần khóa; tối đa 100 đăng ký mỗi kết nối |
| DNSE chart-api | `dnse.py` (`DnseChartClient`) | Nến 1 giờ; nến ngày của chỉ số (giá cao, thấp giống AmiBroker của người dùng, chọn ngày 24/12/2026) | Công khai, không cần khóa, không chính thức; VN30 khung ngày chỉ có từ 05/2020 |
| VPS | `vps.py` | Giá toàn thị trường cho RRG; sổ lệnh 3 bước giá; phái sinh, trái phiếu đại chúng của Bảng giá và dự phòng khi SSI lỗi | API nội bộ, chặn theo IP |
| SSI iBoard | `ssi.py` | Bảng giá Việt Nam: HOSE, UPCOM, rổ chỉ số, ETF, chứng quyền, lô lẻ HOSE | API nội bộ, cả sàn một lần gọi; không có phái sinh, trái phiếu, thỏa thuận; HTTP 403/429 thì nghỉ 10 phút |

Phân ngành ICB của VNDirect được gọi từ `groups.py`, qua `HistoryClient`.

Docstring đầu `dnse.py` và `vps.py` mô tả đầy đủ giao thức, đã đối chiếu với dữ liệu thật. Đọc trước khi sửa, cập nhật khi phát hiện thay đổi.

## Bảng quy đổi đơn vị

| Nguồn | Trường | Đơn vị gốc | Nhân |
|---|---|---|---|
| VNDirect | giá cổ phiếu/ETF | nghìn đồng | 1000 |
| VNDirect | giá chỉ số | điểm | 1 |
| VNDirect ratios | cổ tức, biên lợi nhuận ròng | phân số | 100 (kho lưu %) |
| DNSE tick | `matchPrice` và các giá khác | nghìn đồng | 1000 |
| DNSE tick | `totalVolumeTraded`, `matchQtty` | lô 10 cổ phiếu | 10 |
| DNSE tick | `grossTradeAmount` | tỷ đồng | 1e9 |
| DNSE nến | giá cổ phiếu / chỉ số | nghìn đồng / điểm | 1000 / 1 |
| DNSE nến | `volume` | **đã là cổ phiếu** | 1 |
| VPS | giá cổ phiếu / chỉ số | nghìn đồng / điểm | 1000 / 1 |
| VPS ảnh chụp | `lot`, KL trong `g1`-`g6`, `fBVol`, `fSVolume`, `fRoom` | lô 10 cổ phiếu | 10 |
| VPS ảnh chụp | `fBValue`, `fSValue` | nghìn đồng | 1000 |
| VPS ảnh chụp, phái sinh | giá / khối lượng | điểm / hợp đồng | 1 / 1 |
| VPS ảnh chụp, trái phiếu | giá / khối lượng | nghìn đồng / **từng trái phiếu** | 1000 / 1 |
| SSI | giá / khối lượng / giá trị | đồng / cổ phiếu / đồng | 1 |
| VNDirect foreigns, proprietary_trading | KL / giá trị | cổ phiếu / đồng | 1 |
| TradingView | giá mã Việt Nam | đồng | 1 |

Khối lượng trong gói tick và gói nến của DNSE khác đơn vị, rất dễ nhầm.

Với TradingView, giữ `price_conversion: {"to_symbol": True}` khi hỏi nhiều thị trường. Thiếu dòng này vốn hóa và EPS bị đổi sang USD trong khi giá vẫn là đồng.

## Thời gian

- Nến ngày của DNSE đặt 09:00 giờ Việt Nam, app làm tròn xuống 00:00 UTC cho khớp lịch sử.
- REST của DNSE trả chuỗi giờ Việt Nam không kèm múi giờ; WebSocket trả `{"Seconds", "Nanos"}`. Dùng `epoch_ms` cho cả hai.
- dchart có nến rỗng ngoài giờ giao dịch của chỉ số (khối lượng 0): bỏ các nến này.
- "Hôm nay" là ngày theo giờ Việt Nam (`today_vn`), không phải ngày của máy chủ.

## Giá điều chỉnh

- Khung Ngày của cổ phiếu chọn được giá gốc hoặc điều chỉnh. Khung phút/giờ chỉ có điều chỉnh. Nến giây là giá khớp thật.
- `HistoryClient.candles` trả kèm `adjusted` và `adjustable`, tức loại giá **thực sự** nhận được. Truyền hai cờ này tới giao diện.
- finfo lỗi thì giá điều chỉnh lùi về dchart; giá gốc không có nguồn dự phòng nên báo lỗi.
- Khối lượng khung Ngày gồm khớp lệnh và thỏa thuận; khung phút/giờ chỉ có khớp lệnh. Đừng cộng hay so hai loại.
- Giá quá khứ lệch so với TradingView là do hệ số điều chỉnh khác nhau, không phải lỗi.

## Lấy danh sách nhiều trang

VNDirect không sắp xếp thì các trang có thể chồng lên nhau: đếm đủ số dòng nhưng thiếu mã. Luôn truyền `sort`, gộp theo mã, rồi so với tổng và báo lỗi nếu thiếu, như `list_stocks`. Với TradingView, sắp theo mã (`name`), không theo vốn hóa vì nhiều mã để trống.

## DNSE (`DnseStream`)

- Một kết nối chạy trong luồng nền, mở khi có `subscribe()` đầu tiên, tự đóng khi không còn ai xem.
- Mọi `subscribe()` phải có `unsubscribe()` tương ứng, nếu không sẽ giữ chỗ trong giới hạn 100.
- Trạng thái dùng chung được bảo vệ bằng `self._lock`. Không gọi mạng và không `notify` khi đang giữ khóa.
- Trình duyệt chỉ nhận giá mới nhất của mỗi mã, không xếp hàng từng lệnh.
- Gói cũ về muộn phải bỏ: ảnh chụp REST không được đè lên lệnh khớp mới hơn.
- Khoảng 20:45 DNSE công bố giá tham chiếu của phiên **sau**. Lúc đó `change` là `None` có chủ ý, đừng "sửa" thành số.
- Nến giây app tự gom từ từng lệnh khớp, lọc trùng theo tổng khối lượng lũy kế.
- Khóa sai thì chờ 60 giây mới thử lại.
- REST không nối được từ máy chủ nước ngoài (EC2 Sydney, 31/12/2026) dù WebSocket là địa chỉ khác. Lỗi mạng liền `REST_DOWN_AFTER` lần thì `DnseRestClient` báo `DnseDown` ngay trong `REST_DOWN_FOR` giây. Tham chiếu, trần, sàn khi đó lấy từ `ref_fallback` (`VpsFeed.session_refs`, chỉ khi `VPS_ENABLED=1`), hỏi gộp mọi mã đang xem một lần mỗi ngày; nến giây và mua bán chủ động không có nguồn thay thế.
- Bên chủ động (`side` = `BUY` | `SELL`) chỉ có trong REST `/price/<mã>/trades`; gói tick WebSocket mẫu không có. Vì vậy sổ lệnh dùng nhật ký riêng `_sided`, chỉ lấp từ REST, mỗi mã hỏi tối đa 3 giây một lần (`day_trades`). Lệnh ATO, ATC cũng mang `side` nhưng không có nghĩa: `stock_panel.auction_marks` tách riêng.

## VPS (`VpsFeed`)

Nguồn này dễ bị chặn nhất. Giữ nguyên các giới hạn:

- một kết nối cho cả app; chỉ gửi đăng ký lúc vừa kết nối, theo cụm, có nghỉ giữa các cụm;
- nối lại sau 3, 6, 15, 30, 60 giây; gặp HTTP 403 hoặc 429 thì chờ 10 phút;
- ảnh chụp REST tối đa 5 phút một lần; riêng sổ lệnh (`order_book`) mỗi mã tối đa 3 giây một lần, bị chặn thì nghỉ 10 phút;
- tự đóng sau 15 phút không ai dùng.

Gói realtime chỉ chứa trường vừa đổi: trường thiếu thì giữ giá trị cũ. Giá 0 nghĩa là chưa khớp, không phải giá bằng 0. Chỉ dùng sự kiện `stock` và `index`; `soddlot` là lô lẻ, giá khác giá khớp.

Tham chiếu, trần, sàn chỉ có trong ảnh chụp REST. Tham chiếu của phiên (`session_quotes`) chỉ nhận từ ảnh chụp trong 08:45 – 20:00 giờ Việt Nam và ghi kèm ngày, vì sáng sớm có thể còn tham chiếu phiên trước, tối có thể đã có tham chiếu phiên sau. Kết nối mở từ trước 08:45 thì tự chụp lại một lần khi tới giờ, không nối lại.

Không viết script thử kết nối thật tới VPS khi app đang chạy, vì đó là kết nối thứ hai từ cùng IP.

## Thêm một nguồn mới

1. Một file trong `services/`, docstring ghi: endpoint, có chính thức không, đơn vị từng trường, ngày kiểm tra bằng dữ liệu thật.
2. Một lớp lỗi riêng, lời báo tiếng Việt; bọc lỗi `requests` và lỗi JSON.
3. Luôn có `timeout`, dùng `requests.Session`, cache bằng `TTLCache`.
4. Quy đổi đơn vị và thời gian ngay tại đây, phần còn lại của app không biết đơn vị gốc.
5. Tách phần gọi mạng thành phương thức nhỏ (`_fetch`, `_get`) để test thay được.
6. Nếu trả nến thì dùng đúng dạng `{time, open, high, low, close, volume}`, tăng dần, không trùng.
