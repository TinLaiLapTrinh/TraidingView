# Kịch bản giá: đang dựa vào những yếu tố nào

> Nói về hai **đường trắng "Kịch bản giá"** của Ichimoku dự phóng, theo code ngày 20/12/2026. Web và trang backtest dùng cùng một công thức.
> Công thức các đường khác và toàn bộ số đo: [phụ lục Ichimoku dự phóng](cong-thuc-chi-bao-ky-thuat.md#phụ-lục-ichimoku-dự-phóng).

## 1. Tóm tắt

- **Không đoán một đường giá nữa, mà xét hai kịch bản: lên và xuống.** Mỗi kịch bản có vùng đích, xác suất và số nến để tới đó. Kịch bản xác suất cao hơn vẽ đậm, kịch bản kia vẽ mảnh.
- **Vùng đích ưu tiên Kijun, khe mây, mây mỏng** của đủ 5 khung 1 giờ, 4 giờ, Ngày, Tuần, Tháng. Mốc khác chỉ tính bằng 1/4.
- **Nhiều khung trùng nhau thì vùng mạnh hơn:** các mốc nằm sát nhau gom thành một vùng và cộng điểm.
- **Bollinger Bands (20, 2)** đã thêm vào: hai dải là mốc đích, và có dòng báo dải đang co hay phình.
- **Mức tin cậy:** kịch bản chính đúng khoảng **57%** số lần (khung Ngày). Khi báo từ 60% trở lên thì đúng 64%, nhưng chỉ 35% số lần báo được như vậy.
- **Xác suất này nói vùng nào bị chạm TRƯỚC, không nói giá cuối cùng tăng hay giảm.** Hướng sau 26 nến vẫn chỉ đúng khoảng một nửa. Đừng dùng làm tín hiệu mua bán.

## 2. Công thức

Khoảng cách tính bằng **ATR** (biên độ dao động trung bình một nến; HPG khung Ngày khoảng 369đ).

| Bước | Cách tính | Nói đơn giản |
|---|---|---|
| 1. Dựng kịch bản | Lấy 100 đoạn giá cũ dài 26 nến của chính mã đó và 100 bản lật ngược, đặt vào giá hiện tại | 200 cách giá có thể đi, theo đúng kiểu dao động của mã đó |
| 2. Mây cản | Đoạn nào đi sâu vào mây thì nhẹ ký hơn | Mây dày khó xuyên, mây mỏng gần như không cản |
| 3. Tìm vùng | Mốc cách nhau không quá 0,5 ATR gom thành một vùng. Kijun, khe mây, mây mỏng: 1 điểm mỗi khung. Mốc khác: 0,25 điểm | Vùng nhiều khung trùng nhau thì điểm cao |
| 4. Chọn đích | Mỗi phía lấy vùng có điểm × khả năng chạm lớn nhất, cách giá 1 tới 8 ATR | Mạnh mà quá xa thì không chọn |
| 5. Đếm | Trong 200 cách đi, bao nhiêu cách chạm vùng trên trước, bao nhiêu chạm vùng dưới trước. Đường đi tới vùng nhiều điểm được nặng thêm, khoảng 10% mỗi điểm | Nhiều mốc ưu tiên thì xác suất nhỉnh lên |
| 6. Xác suất | Trung bình của số đếm ở bước 5 và tỉ lệ khoảng cách | Vùng gần hơn thì dễ chạm trước hơn |

Số nến để tới đích là nến mà một nửa số đường của phía đó đã chạm. Hai xác suất cộng lại chưa đủ 100%: phần còn lại là không chạm vùng nào trong 26 nến.

### Ví dụ 1: HPG, khung Ngày, 18/12/2026, giá 19.800

| | Kịch bản chính ↑ | Kịch bản ngược ↓ |
|---|---|---|
| Vùng đích | 20.625 | 18.781 |
| Xác suất chạm trước | khoảng 45% | khoảng 35% |
| Khi nào tới | khoảng 9 nến | khoảng 12 nến |
| Vì sao chọn vùng này | Khe mây Ngày + dao găm DG65 + Senkou B của mây dày | Khe mây Tháng |

- Khoảng 20% là không chạm vùng nào, giá đi ngang.
- Độ tin cậy ghi **thấp**: hai phía gần ngang nhau. Nên đọc là "chưa rõ hướng, để ý hai mức này".
- Kijun của cả 5 khung đều nằm trên giá. Mây mỏng: 2 khung phía trên, 1 khung phía dưới.
- Bollinger 19.578 – 20.437, dải đang co hẹp.

### Ví dụ 2: VIC cùng ngày, giá 243.000

- Lên 250.760 (dải trên Bollinger + đỉnh cũ) khoảng 50%, xuống 235.400 (khe mây Ngày + Senkou B của mây dày + vùng phân phối giá) khoảng 50%. Cả hai đều khoảng 3 nến.
- Hai vùng cách giá gần bằng nhau nên công thức **không chọn được bên nào**. Đây là câu trả lời thật, không phải lỗi.

## 3. Các yếu tố và vai trò

| Yếu tố | Điểm | Vai trò |
|---|---|---|
| **Kijun của 5 khung** | 1 mỗi khung | Đích ưu tiên. Kijun của khung đang xem được cho di chuyển theo từng kịch bản, vì giá đi thì Kijun cũng đi và hai bên thường gặp nhau giữa đường |
| **Khe mây, mây mỏng của 5 khung** | 1 mỗi khung | Đích ưu tiên, tính ở giữa khe |
| **Dao găm DG65, DG129** | 0,25 | Đích phụ. Nằm giữa đường thì ghi "qua DG65" trong chú thích |
| **Senkou B** | 0,25 | Đích phụ, chỉ ở chỗ mây dày từ 1 ATR |
| **Đỉnh, đáy cũ** | 0,25 | Đích phụ: đỉnh hoặc đáy gần nhất mỗi phía, trong 129 nến |
| **Vùng phân phối giá** | 0,25 | Đích phụ: bậc giá có khối lượng từ 1,5 lần trung bình, gần nhất mỗi phía, trong 129 nến |
| **Hai dải Bollinger (20, 2)** | 0,25 | Đích phụ: dải trên khi giá còn dưới nó, dải dưới khi giá còn trên nó |
| **Mây phía trước** | – | Mây dày làm kịch bản xuyên mây nhẹ ký, nên xác suất phía đó giảm |

Tenkan và Kijun dự phóng dùng chung trọng số với kịch bản giá, nên nghiêng cùng phía.

### Đọc ở ô chú thích

| Dòng | Ví dụ HPG | Ý nghĩa |
|---|---|---|
| Kịch bản chính | 20.625 ↑ khoảng 45%, trong khoảng 9 nến | Vùng dễ bị chạm trước nhất |
| Kịch bản ngược | 18.781 ↓ khoảng 35%, trong khoảng 12 nến | Nếu sai thì giá dễ tới đâu |
| Độ tin cậy | thấp, hai phía gần ngang nhau; khoảng 20% không chạm vùng nào | Xác suất kịch bản chính từ 70% là cao, từ 60% là khá, dưới nữa là thấp |
| 80% số lần trong | 18.560 – 20.882 | 8 trên 10 kịch bản nằm trong khoảng này ở nến cuối. Hình đã ẩn, bật lại trong tab Hiển thị |
| Kijun đa khung, Mây mỏng đa khung | Kijun: 5 trên giá, 0 dưới giá | Mốc của từng khung nằm phía nào |
| Bollinger | 19.578 – 20.437, đang co hẹp, giá ở nửa dưới | Dải đang co, phình hay bình thường |
| Qua dao găm, Mây phía trước | | Khả năng vượt dao găm, xuyên mây trong 26 nến |

Muốn vẽ hai dải Bollinger lên biểu đồ: cài đặt chỉ báo → tab Hiển thị → bật hai dòng Bollinger. Mặc định tắt cho đỡ rối.

## 4. Khi nào kịch bản đổi

- **Có giá mới hoặc nến mới:** tính lại toàn bộ. Giá nhích gần một vùng thì xác suất phía đó tăng.
- **Giá tới sát vùng đích (dưới 1 ATR):** vùng đó coi như đã tới, công thức chuyển sang vùng kế tiếp.
- **Khung khác có nến mới:** Kijun, mây mỏng của khung đó đổi. Web tải lại nến 1 giờ và nến ngày mỗi 5 phút.
- **Mây, dao găm, dải Bollinger dời chỗ:** đích dời theo.

## 5. Số đo trên giá thật

### Báo bao nhiêu thì đúng bấy nhiêu

Đo trên khoảng 100 mã HOSE, HNX. "Báo 64 → thật 63" nghĩa là: những lần ghi khoảng 64% thì có 63% số lần giá chạm vùng đó trước.

| Khung | Số mốc đo | Kịch bản chính đúng | Báo ~55% | Báo ~64% | Báo ~73% | Số lần báo từ 60% |
|---|---|---|---|---|---|---|
| 15 phút | 32.104 | 58% | 54% | 64% | 71% | 37% |
| 1 giờ | 25.908 | 56% | 53% | 62% | 70% | 38% |
| 4 giờ | 13.185 | 56% | 53% | 63% | 68% | 36% |
| Ngày | 54.049 | 57% | 54% | 63% | 69% | 35% |
| Tuần | 23.285 | 56% | 53% | 61% | 65% | 33% |
| Tháng | 2.460 | 57% | 53% | 60% | 74% | 39% |

- Khung Ngày: năm nào cũng đúng 53–59%, từ 2013 tới 2026.
- Báo từ 70% trở lên chỉ có 6–9% số lần.
- **Xác suất đến chủ yếu từ khoảng cách**, không phải từ khả năng đoán hướng: vùng gần hơn thì hay bị chạm trước. Hướng giá sau 26 nến chỉ đúng 48–51%.
- Giá tới đích đúng lúc tới đâu: lệch trung bình 0 nến, một nửa số lần nằm trong khoảng sớm 2 tới trễ 3 nến.
- Khoảng 80% chứa 77–83% kết quả ở nến 26, riêng khung Tháng 94% (rộng quá mức cần).

### Ưu tiên Kijun, khe mây, mây mỏng và đa khung có giúp không

**Chưa thấy giúp.** Vẫn giữ vì đây là cách đọc người dùng chọn. Tỉ lệ đúng của kịch bản chính, chia theo số mốc ưu tiên trong vùng đích:

| Khung | Không có mốc ưu tiên | 1 mốc | 2 mốc | Từ 3 mốc |
|---|---|---|---|---|
| 1 giờ | 58% | 56% | 54% | 54% |
| 4 giờ | 59% | 59% | 54% | 51% |
| Ngày | 58% | 56% | 57% | 56% |
| Tuần | 57% | 56% | 55% | 50% |

Bốn cột đều được báo khoảng 56–60%. Nghĩa là **vùng có từ 3 mốc trùng nhau thì số báo đang lạc quan hơn thật**, rõ nhất ở khung Tuần và 4 giờ (báo 59–60%, thật 50–51%). Gặp vùng như vậy ở hai khung này thì nên tự trừ khoảng 10 điểm %.

### Từng yếu tố cản hay hút giá

Đo trên nến ngày từ 2013 (25.431 mốc). Mỗi mốc được so với **một mốc giả** cách giá đúng bằng vậy nhưng ở phía ngược lại. Mốc thật mà không khác mốc giả thì coi như không có tác dụng.

| Yếu tố | Kết quả | Kết luận |
|---|---|---|
| DG65 | Giá đi qua ít hơn mốc giả khoảng 15% | **Có cản** |
| DG129 | Ít hơn khoảng 17% | **Có cản** |
| Vùng phân phối giá | Ít hơn khoảng 14% (cứ mỗi 1/4 khối lượng phải đi qua) | **Có cản** |
| Đỉnh, đáy cũ | Ít hơn khoảng 8% mỗi đỉnh hoặc đáy | **Có cản** |
| Senkou B phẳng của mây dày | Ít hơn khoảng 10% | Đúng chiều, chưa đủ chắc |
| Mây ngày, tuần, tháng | Ít hơn khoảng 4–5% mỗi ATR đi sâu vào mây | Đúng chiều, chưa đủ chắc |
| Mây mỏng, khe mây | Giá tới đó **ít hơn** mốc giả khoảng 6–14% | Không thấy hút giá |
| Từ 2 khung cùng có mây mỏng một phía | Gần như không khác | Không thấy hút giá |
| Vị trí trong dải Bollinger | Không báo trước được lên hay xuống, ở cả 5 khung đã thử | Chỉ dùng làm đích |
| Dải Bollinger co hẹp | Gần như không báo trước được biến động lớn | Chỉ để xem |
| Vừa xuyên mây | Nhích thêm cùng chiều, rất nhỏ | Có, rất yếu |
| Giảm mạnh về hỗ trợ, tăng mạnh tới kháng cự | Gần như không khác | Không thấy |
| Biến động kèm khối lượng lớn | Gần như không khác | Không thấy |

### Có nằm trong ±2% không

Tỉ lệ số lần giá trị thật nằm trong ±2% của giá trị dự phóng, khung Ngày:

| Đường | Phiên 1 | Phiên 3 | Phiên 5 | Phiên 10 | Phiên 26 |
|---|---|---|---|---|---|
| Kijun | 97% | 91% | 85% | **68%** | 24% |
| Tenkan | 97% | 89% | 81% | 58% | 21% |
| Giá (kịch bản chính) | 66% | 35% | 27% | 22% | 16% |
| Coi như giá đứng yên | 72% | 50% | 41% | 29% | 18% |

**Đừng đọc đường trắng như giá của từng phiên.** Nó là mũi tên chỉ đích, nên lệch xa hơn cả cách coi như giá đứng yên: trung bình 1,57 so với 1,24 ATR trong 10 nến đầu. Đổi lại, nó nói rõ giá dễ tới đâu trước và khả năng bao nhiêu, điều mà một đường trung bình không nói được.

## 6. Muốn chỉnh thì sửa ở đâu

Tên hằng số giống nhau ở hai file: web `app/static/js/indicators/ichimoku-forecast.js`, backtest `ichimoku_forecast/mo_phong_backtest.py`.

| Muốn đổi | Hằng số |
|---|---|
| Đích gần nhất, xa nhất cách giá mấy ATR | `AWAY`, `FAR` |
| Điểm của mốc không ưu tiên | `OTHER` |
| Vùng nhiều điểm kéo xác suất mạnh hay nhẹ, tính tối đa mấy điểm | `PULL`, `MOST` |
| Xác suất dựa vào mô phỏng hay khoảng cách nhiều hơn | `BLEND` |
| Từ bao nhiêu % thì ghi "khá", "cao" | `SURE` (chỉ web) |
| Vùng phân phối giá: số bậc, khối lượng tối thiểu | `ROWS`, `CROWDED` |
| Bollinger: chu kỳ, độ lệch | `BAND_N`, `BAND_K` |
| Mây cản mạnh hay nhẹ | `RESIST` |
| Các mốc cách nhau bao xa thì gom một vùng | Web: trong cài đặt chỉ báo. Backtest: `ZONE` |
| Chu kỳ 17 – 26 – 52, mây mỏng là dưới mấy ATR | Web: trong cài đặt chỉ báo. Backtest: `LINES`, `THIN` |

Cách tính nằm ở `marksOf`, `aimOf`, `scenarioOf`, `multiFrame` (web) và `marks_of`, `aim_of`, `plan_of`, `zone_rows` (backtest). Sửa một bên thì phải sửa bên kia, rồi đo lại các số ở trên. `PULL` mạnh hơn 0,1 thì số báo ra bắt đầu lệch xa kết quả thật.

## 7. Giới hạn

- Chỉ đo trên các mã còn niêm yết.
- Nến phút và giờ chỉ có từ 06/2026, đúng lúc thị trường giảm.
- Khung Tháng ít dữ liệu, chỉ để tham khảo.
- Mã mới lên sàn, chưa đủ 98 nến ở khung đang xem, thì không có kịch bản nào.
- Các phép đo ở mục 5 chạy ngày 19 và 20/12/2026, không nằm trong repo. Trang backtest vẫn chấm lại kịch bản, khoảng 80%, khả năng xuyên mây và vượt dao găm mỗi lần chạy.
- Yếu tố chưa đo: VN-Index, Wyckoff, tin tức, số thời gian.
