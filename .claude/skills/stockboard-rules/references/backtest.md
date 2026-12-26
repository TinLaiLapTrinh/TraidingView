# Backtest và đường dự phóng Ichimoku

`ichimoku_forecast/mo_phong_backtest.py` chạy lại dự phóng 26 nến ở từng thời điểm quá khứ và xuất một trang HTML tự chứa vào `ichimoku_forecast/ket_qua/`. Script không đọc và không ghi database, nhưng có gọi VNDirect và TradingView.

```powershell
.venv\Scripts\python.exe ichimoku_forecast\mo_phong_backtest.py HPG SSI --phien 500
.venv\Scripts\python.exe ichimoku_forecast\mo_phong_backtest.py --manh
```

Chỉ dùng thư viện chuẩn và code của app: không thêm numpy hay pandas nếu chưa hỏi.

## Quy tắc số một: không nhìn trước tương lai

Vi phạm quy tắc này cho kết quả đẹp và vô giá trị, mà không có lỗi nào báo ra.

- Dự phóng tại nến `t` chỉ dùng nến `≤ t`.
- Một mẫu chỉ được đem đi học khi cả 26 nến kết quả của nó đã nằm trước `t`.
- Chọn cách tính A/T/C/B chỉ dựa trên các dự phóng đã có kết quả trước `t`.
- Đỉnh, đáy chỉ biết chắc sau `SWING` (5) nến. Không dùng sớm hơn.
- Nến đang chạy bị loại ở mọi khung.
- `--manh` chọn mã mạnh **tại hôm nay**, nên kết quả quá khứ của nhóm này bị thiên lệch. Không dùng để chứng minh phương pháp hiệu quả.

Thêm tín hiệu mới thì thêm test theo mẫu `test_forecast_does_not_see_the_future`: thêm nến sau `t` không được làm đổi dự phóng tại `t`.

## Ngưỡng và cách báo kết quả

- Các ngưỡng được đặt trước khi xem kết quả. Không dò ngưỡng trên chính dữ liệu dùng để báo cáo.
- Luôn so với mốc đơn giản nhất: giá đứng yên.
- Nêu số mã, số mốc và việc các mốc liền nhau chồng lên nhau, nên số mẫu độc lập ít hơn nhiều so với số dòng.
- Tới nay đường giá dự phóng đoán hướng đúng khoảng 51% sau 26 phiên, khe mây và trendline chưa hơn tung đồng xu. Giữ đúng giọng này trong chú thích và trên giao diện.

## Hai bản cùng công thức

`static/js/indicators/ichimoku-forecast.js` là bản chạy trên trình duyệt, không có cách C (hồi quy Ridge). Sửa công thức chung (`PHI`, `SLOPE_N`, `NEAR`, `SWING`, cách dự phóng) thì sửa cả hai. Các bảng `TRUST`, `PRICE_RANGE` và `METHOD` trong bản JavaScript là số đo từ backtest: đổi công thức thì phải đo lại, không chỉnh tay.

Mũi tên giá (`destinations`, `arrows_of`, `TOL`, `ARROWS`, `LEAST`, `CALIB`) giống hệt bản web; `test_same_numbers_as_the_web_version` và test JS "cùng số với bản Python" giữ hai bản chung số. Dự đoán AI (dự phóng cung cầu, từ 26/12/2026: `ai_of`, `ai_route`, `ai_odds`, `leg_pace`; quy luật và mốc ở `ichimoku_forecast/cung_cau.py`, dùng `ichimoku_tp.py`, `trade_levels.py`, `indicators.py` của app) chỉ có bản Python: trang tính sẵn từng mốc (khóa `ai` của `pack`: mốc, đường, mép dưới, mép trên của dải) rồi chỉ vẽ, nên đường AI không đổi theo đường xu hướng vẽ tay. Quy luật chỉ dùng ở khung Ngày (`AI_FRAME`). Bảng `AI_SIDE`, `AI_FIRST`, `AI_REACH`, `AI_BAND`, `AI_INSIDE` và `cung_cau.RULES` là số đo trên 120 mã khung Ngày; đổi quy luật, lộ trình hoặc dải thì đo lại, không đưa lại các giả định đã đo và bỏ (ghi trong docstring `ai_route`), và sửa skill `du-doan-gia` (script của nó gọi `ai_of`). `CALIB` là số đo: đổi công thức thì đo lại.

Trang kết quả nhúng nguyên các file JS của web (`PAGE_JS`) và không có `require`: file web cần thêm file nào lúc nạp thì thêm file đó vào `PAGE_JS`, đứng trước (có test `test_page_embeds_every_file_a_web_script_needs_before_it`).

Chỉ đưa cách dự phóng mới lên web khi nó hơn bản cũ và hơn mốc giá đứng yên trên dữ liệu không dùng để chỉnh ngưỡng.

## Gộp khung

Chỉ tải nến ngày và nến 15 phút. Tuần và tháng gộp từ nến ngày; 1 giờ và 4 giờ gộp từ nến 15 phút. Không dùng nến 1 giờ của nguồn, vì có phiên thiếu đợt ATC nên sai giá đóng cửa.

Nến 15 phút quá cũ của nguồn chỉ còn vài phiên lẻ và giá chưa điều chỉnh. Luôn lọc qua `unbroken` để chỉ giữ đoạn liền mạch cuối cùng.

Docstring có nhắc `CONTEXT_CLAUDE_CODE.md`; file này không có trong repo. Công thức đang dùng nằm ngay trong docstring.
