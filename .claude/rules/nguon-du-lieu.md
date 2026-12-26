---
paths:
  - "app/services/tradingview.py"
  - "app/services/history.py"
  - "app/services/dnse.py"
  - "app/services/vps.py"
  - "app/services/rrg.py"
  - "app/services/collector.py"
  - "app/services/groups.py"
---

# Nguồn dữ liệu

## Đơn vị: quy đổi ngay trong file của nguồn

Ra khỏi service, giá luôn là **đồng**, khối lượng là **cổ phiếu**. Chỉ số giữ nguyên điểm.

| Nguồn | Giá gốc | Khối lượng gốc | Thời gian gốc |
|---|---|---|---|
| TradingView | tiền tệ gốc, đủ đơn vị | cổ phiếu | không có |
| VNDirect (`history.py`) | nghìn đồng → ×1000; chỉ số ×1 | cổ phiếu | unix giây UTC; nến ngày 00:00 UTC |
| DNSE khớp lệnh (`tick`) | nghìn đồng → ×1000 | lô 10 → ×10; giá trị: tỷ → ×1e9 | `epoch_ms` → unix **mili giây** |
| DNSE nến (`ohlc`) | nghìn đồng → ×1000; chỉ số ×1 | đã là cổ phiếu | unix **giây**; nến ngày 09:00 VN → kéo về 00:00 UTC |
| VPS | nghìn đồng → ×1000; chỉ số ×1; số 0 = chưa khớp → `None` | không dùng | giờ server nhận |

`quote.time` là mili giây, `bar.time` và `candles[].time` là giây. Đừng trộn.

## TradingView (không chính thức, chậm ~15 phút)

- Endpoint `global` phải kèm `price_conversion: {"to_symbol": True}`, nếu không vốn hóa/EPS bị đổi sang USD.
- Quét phân trang thì sắp theo `name`; sắp theo vốn hóa sẽ sót mã UPCOM bị null.

## VNDirect

- Nến ngày cổ phiếu/ETF: finfo, có cả giá gốc lẫn giá điều chỉnh. Phút/giờ và chỉ số: dchart.
- dchart phút/giờ chỉ liền mạch khoảng 6 tháng (đo 18/12/2026: 127 phiên). Xa hơn chỉ còn vài phiên cuối quý, giá **chưa** điều chỉnh, lệch tới 95%: phải cắt bỏ.
- Nến 60 phút của dchart có phiên thiếu đợt ATC nên sai giá đóng cửa (tới 4%); nến 15 phút thì khớp nến ngày. Cần chính xác thì gộp từ 15 phút.
- dchart ghi sai **giá mở cửa** của nến đầu mỗi buổi (đo 19/12/2026, 28 mã, 44 phiên): buổi sáng 7% phiên khác giá mở cửa chính thức, buổi chiều 22% khác DNSE. Đỉnh, đáy, đóng cửa thì khớp.
- finfo lỗi: giá điều chỉnh lùi về dchart, giá gốc thì báo lỗi vì không có nguồn khác.
- Kết quả phải kèm hai cờ `adjusted`, `adjustable` đúng với loại giá **thực sự** trả về.
- `list_stocks` phải sắp theo `code`, nếu không các trang chồng nhau và thiếu mã.

## DNSE (chính thức, cần key)

- **Một** WebSocket cho cả app, đăng ký theo số người xem, tối đa 100 subscription.
- Ảnh chụp REST về sau một lệnh khớp mới hơn thì không được ghi đè (`_merge(..., from_rest=True)`).
- Buổi tối DNSE công bố tham chiếu của phiên sau: `build_quote` để `change` là `None`, giữ nguyên cách này.
- Nến 1 giờ trong quá khứ: `DnseChartClient` (`services.entrade.com.vn`, công khai, không cần key, không cam kết chính thức), dùng cho khung 1 giờ và 4 giờ trên web; lỗi thì lùi về VNDirect. Có khoảng 3 năm, giá điều chỉnh.
- Nến **30 phút** của nguồn này mất gần hết buổi sáng ở 87% số phiên: không dùng. Nến 15 phút đúng nhưng chỉ có 3 tháng.
- Không có kênh nến giây: app tự gom từ lệnh khớp (`TradeTape`), bỏ trùng theo tổng khối lượng lũy kế.

## VPS (API nội bộ, chặn theo IP)

- **Một** kết nối duy nhất, đăng ký theo cụm 300 mã cách nhau 0,4 giây, chỉ lúc vừa kết nối.
- Giữ nguyên thời gian chờ kết nối lại (`BACKOFF`) và 10 phút khi gặp 429/403 (`BLOCKED_WAIT`). Đừng rút ngắn.
- Chỉ parse sự kiện `stock` và `index`. `soddlot` là giá lô lẻ, không phải giá khớp.
- Thử nghiệm bằng server giả trong `tests/test_vps.py`, không dùng server thật.

## RRG

- Không có giá realtime thì cắt timeline về phiên cuối của kho nến. Không so giá cổ phiếu cũ với VNINDEX mới.
- % thay đổi luôn tính theo nến ngày, kể cả khi đuôi vẽ theo giờ.
- Nhóm ngành lấy `symbols.group_name` trước, chưa gán mới dùng ngành TradingView (`group_of`).
- `_compute` chạy mỗi giây khi có người xem: không thêm truy vấn DB hay gọi mạng không cache vào đó.

## Thu thập (`collector.py`)

- Một mã lỗi không được chặn cả mẻ; giữ `throttle` giữa các lần gọi.
- `refresh_fundamentals_vnd` chỉ nhận mã **đang thiếu** fundamentals: upsert ghi đè mọi cột, chạy cho mã đã có sẽ xóa mất ngành và EV/EBITDA.
