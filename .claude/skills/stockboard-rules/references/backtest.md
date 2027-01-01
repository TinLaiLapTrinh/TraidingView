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

Riêng nét vẽ Tenkan, Kijun, hai dao găm (và Senkou A) dự phóng trên web từ 01/01/2027 dùng `settle` rồi `hold` (chỉ nến đã có còn trong cửa sổ, hết nến thì giữ mức cuối, đi từng bậc một chiều, đủ số nến dự phóng); `info.ahead` vẫn giữ số của cách M và trang backtest vẫn vẽ cách M, đừng “sửa cho giống”.

Mũi tên giá (`destinations`, `arrows_of`, `TOL`, `ARROWS`, `LEAST`, `CALIB`) giống hệt bản web; `test_same_numbers_as_the_web_version` và test JS "cùng số với bản Python" giữ hai bản chung số. Riêng trang backtest chỉ vẽ mũi tên đáng tin (`RELY`, `reliable`, từ 27/12/2026): `RELY` là số đo trên 120 mã (chưa tầm nào trúng hơn đoán giá đứng yên nên đang không vẽ mũi tên nào); đổi công thức mũi tên thì đo lại, không chỉnh tay. Mũi tên, vùng vận động và Dự đoán AI dùng chung tầm của hàng nút “Dự phóng 5 · 10 · 20 · 26” (`CURVES`; `plan_of` trả `dests` cho mọi tầm). Dự đoán AI (một đường giá theo cung cầu, từ 26/12/2026: `ai_zones`, `ai_of`, `leg_pace`, `score_ai`; vùng, mức đã đo, hợp lưu và đường ở `ichimoku_forecast/cung_cau.py`) chỉ có bản Python (web dùng chung qua `app/services/ai_forecast.py` và `/api/forecast/ai` từ 28/12/2026: đường tím của Ichimoku dự phóng, chỉ phiên đã đóng cửa gần nhất, không có nhịp học máy): trang tính sẵn từng mốc (khóa `ai` của `pack`: xu hướng, vùng, nhịp, đường) rồi chỉ vẽ; từ 28/12/2026 có hình vẽ tay dùng được ở mốc (hình chữ nhật, Fibonacci thoái lui, đường xu hướng / tia / đường kéo dài, kênh song song) thì trang dựng lại đường bằng `ichimoku_forecast/cung_cau.js` (bản JS của `cung_cau.project`, `tests/test_cung_cau_js.py` so hai bản; `aiRedo`, `drawnAt`, `rebuild` trong TEMPLATE): mỗi hình là vùng mạnh (3 điểm), trùng vùng của script thì gộp (+1 điểm), đường thẳng lấy giá ở nến đường tím gặp; áp theo lý thuyết, chưa đo. Vùng tuần chỉ dựng ở khung Ngày. Loại mức được tính (đỉnh/đáy, cản cứng, VPVR) và thời gian nhịp (`TRAVEL`) là số đo; Ichimoku, Bollinger 20, VAH/VAL, đỉnh/đáy 52 tuần đã đo và bỏ. Từ tối 27/12/2026 theo người dùng chọn (không gate bằng số đo): đỉnh/đáy là 5 đỉnh, 5 đáy cấu trúc SMC (`swing_levels`); động lượng yếu (`tired_of`; từ v7 chỉ ghi để xem, `ai_of` không truyền `tired` cho `project`); đường không ra ngoài vùng vận động (`band_at` → `project(bound=...)`); dải ±0,67σ (`sigma_of`, `AI_SIGMA_K`, từ 28/12/2026, lúc đầu ±1σ; số đo chứa giá `AI_BAND_IN`, web chép ở `AI_K`, `AI_MEASURED` và pytest đối chiếu). Vùng vận động không vẽ nữa (28/12/2026). Mũi tên trắng nét đứt đậm (`trustAt`, `trustNotes` trong TEMPLATE; `TRUST_MIN`, `TRUST_BARS`, `TRUST_ATR`; khóa `trust` của meta) chỉ vẽ dự đoán đã đo đúng từ 60/100, tới nay chỉ học máy tin cao: ±1 ATR sau 10 nến; đo lại `ML_RIGHT` dưới 60 thì mũi tên tự tắt. Web vẽ cùng luật (`trustShapes`, `TRUST_MIN` trong `ichimoku-forecast.js`, pytest đối chiếu ngưỡng). Học máy (v7): `ml_rows` đọc số đoán ngoài mẫu của `hoc_may/du_lieu/du_doan.json` (chỉ khung Ngày, truyền vào `run_frame` qua tham số `ml`), `ml_lead` → `ai_of(lead=...)` → `project(lead=...)`: mốc học máy tin cao thì nhịp đầu theo chiều học máy; file này là đoán ngoài mẫu (học lại mỗi quý) nên dùng cho quá khứ không nhìn trước tương lai, còn mô hình cuối `hoc-may-model.js` đã học cả các phiên đó nên không được dùng cho backtest. Đường đi v8 (28/12/2026, người dùng mô tả, luật theo lý thuyết rồi đo, không chỉnh ngưỡng theo kết quả): gặp vùng thì đi ngang 3–5 phiên (`side_bars`, `SIDE_DEPTH`) rồi vượt hoặc quay đầu theo điểm `verdict` (xu hướng SMC ±2 ưu tiên, vùng −1/−2, đã thử +1, thanh khoản và nến ±1 lấy từ `force_of` chỉ khi gặp vùng trong `FRESH` phiên); quay đầu về vùng bên kia, Kijun, giữa mây mỏng (`ai_aims`, `thin_cloud`) hoặc nhịp mẫu hình; giá đang ở vùng thì quyết ngay, bớt số phiên ngang theo `stay_of`. Kijun và mây chỉ làm đích, không làm vùng. Mỗi nhịp trong khóa `ai` của `pack` có thêm `why` (5 phần điểm: xu hướng, vùng, đã thử, thanh khoản, nến) và `aim` (tên đích); khóa `ai` của `pack` thêm phần tử `[σ, dấu hiệu tăng yếu, giảm yếu, p học máy ‰, tin cao, nhịp đầu theo học máy 0/1/2, thanh khoản, nến, tỉ lệ KL phiên tăng ‰, CLV ‰]` sau các nhịp: đổi thứ tự thì sửa `aiAt` trong TEMPLATE. Số đo trên 120 mã (28/12/2026 bản v8: vẫn chưa hơn đường đứng yên) ghi ở `docs/cong-thuc-chi-bao-ky-thuat.md` và `MEASURED` trong script skill `du-doan-gia`; đổi vùng hoặc đường thì đo lại, không đưa lại các giả định đã đo và bỏ, và sửa skill đó (script gọi `ai_of`). `CALIB` là số đo: đổi công thức thì đo lại.

Trang kết quả nhúng nguyên các file JS của web (`PAGE_JS`) và không có `require`: file web cần thêm file nào lúc nạp thì thêm file đó vào `PAGE_JS`, đứng trước (có test `test_page_embeds_every_file_a_web_script_needs_before_it`).

Chỉ đưa cách dự phóng mới lên web khi nó hơn bản cũ và hơn mốc giá đứng yên trên dữ liệu không dùng để chỉnh ngưỡng.

## Gộp khung

Chỉ tải nến ngày và nến 15 phút. Tuần và tháng gộp từ nến ngày; 1 giờ và 4 giờ gộp từ nến 15 phút. Không dùng nến 1 giờ của nguồn, vì có phiên thiếu đợt ATC nên sai giá đóng cửa.

Nến 15 phút quá cũ của nguồn chỉ còn vài phiên lẻ và giá chưa điều chỉnh. Luôn lọc qua `unbroken` để chỉ giữ đoạn liền mạch cuối cùng.

Docstring có nhắc `CONTEXT_CLAUDE_CODE.md`; file này không có trong repo. Công thức đang dùng nằm ngay trong docstring.
