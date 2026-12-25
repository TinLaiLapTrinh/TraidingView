# Kịch bản giá: đang dựa vào những yếu tố nào

> Nói về hai **đường trắng "Kịch bản giá"** của Ichimoku dự phóng, theo code ngày 22/12/2026. Web và trang backtest dùng cùng một công thức. Từ 25/12/2026 kịch bản này không vẽ nữa mà ghi ở dòng "Chạm vùng trước" của chú thích; đường trắng là mũi tên giá (xem cuối mục 5).
> Công thức các đường khác và toàn bộ số đo: [phụ lục Ichimoku dự phóng](cong-thuc-chi-bao-ky-thuat.md#phụ-lục-ichimoku-dự-phóng).

## 1. Tóm tắt

- **Chỉ dự báo 10 nến tới** (trước 20/12/2026 là 26), cho cả kịch bản giá lẫn các đường Ichimoku. Xa hơn thì đường Ichimoku sai nhanh: Kijun khung Ngày trúng 79% ở nến 10, chỉ còn 35% ở nến 26 (trúng = lệch không quá 1 ATR).
- **Không đoán một đường giá nữa, mà xét hai kịch bản: lên và xuống.** Mỗi kịch bản có vùng đích, xác suất và số nến để tới đó. Kịch bản xác suất cao hơn vẽ đậm, kịch bản kia vẽ mảnh.
- **Vùng đích ưu tiên Kijun, khe mây, mây mỏng** của đủ 5 khung 1 giờ, 4 giờ, Ngày, Tuần, Tháng. Mốc khác chỉ tính bằng 1/4.
- **Từ 22/12/2026, đích luôn là chỗ có khe mây hoặc mây mỏng nếu có**, xét trước ba khung ưu tiên: dự phóng 10 nến xét các khung nhỏ (đang xem Ngày thì 1 giờ, 4 giờ, Ngày), 26 nến xét các khung lớn (Ngày, Tuần, Tháng). Khung khác vẫn tính, bằng nửa điểm. Kijun cùng chỗ làm vùng nặng điểm hơn; giá đã vượt Kijun và hướng về mây thì thêm điểm.
- **Nhiều khung trùng nhau thì vùng mạnh hơn:** các mốc nằm sát nhau gom thành một vùng và cộng điểm.
- **Bollinger Bands (20, 2)** đã thêm vào: hai dải là mốc đích, và có dòng báo dải đang co hay phình.
- **Mức tin cậy:** kịch bản chính đúng khoảng **55%** số lần (khung Ngày). Khi báo từ 60% trở lên thì đúng 64%, nhưng chỉ 31% số lần báo được như vậy. **Khung Tháng không đáng tin:** báo 64% mà chỉ đúng 52%.
- **Xác suất này nói vùng nào bị chạm TRƯỚC, không nói giá cuối cùng tăng hay giảm.** Hướng sau 10 nến vẫn chỉ đúng khoảng một nửa. Đừng dùng làm tín hiệu mua bán.

## 2. Công thức

Khoảng cách tính bằng **ATR** (biên độ dao động trung bình một nến; HPG khung Ngày khoảng 369đ).

| Bước | Cách tính | Nói đơn giản |
|---|---|---|
| 1. Dựng kịch bản | Lấy 100 đoạn giá cũ dài 10 nến của chính mã đó và 100 bản lật ngược, đặt vào giá hiện tại | 200 cách giá có thể đi, theo đúng kiểu dao động của mã đó |
| 2. Mây cản | Đoạn nào đi sâu vào mây thì nhẹ ký hơn | Mây dày khó xuyên, mây mỏng gần như không cản |
| 3. Tìm vùng | Mốc cách nhau không quá 0,5 ATR gom thành một vùng. Kijun, khe mây, mây mỏng: 1 điểm mỗi khung ưu tiên, 0,5 điểm khung khác. Mốc khác: 0,25 điểm | Vùng nhiều khung trùng nhau thì điểm cao |
| 4. Chọn đích | Mỗi phía, cách giá khoảng 0,6 tới 5 ATR: vùng có khe mây, mây mỏng đứng trước, lấy vùng có điểm phần mây × khả năng chạm lớn nhất. Không có vùng mây thì lấy vùng có điểm × khả năng chạm lớn nhất. Giá đã ở bên kia Kijun của khung ưu tiên thì vùng mây phía đó thêm 0,5 điểm mỗi khung | Mạnh mà quá xa thì không chọn |
| 5. Đếm | Trong 200 cách đi, bao nhiêu cách chạm vùng trên trước, bao nhiêu chạm vùng dưới trước. Đường đi tới vùng nhiều điểm được nặng thêm, khoảng 10% mỗi điểm | Nhiều mốc ưu tiên thì xác suất nhỉnh lên |
| 6. Xác suất | Trung bình của số đếm ở bước 5 và tỉ lệ khoảng cách | Vùng gần hơn thì dễ chạm trước hơn |

Số nến để tới đích là nến mà một nửa số đường của phía đó đã chạm. Hai xác suất cộng lại chưa đủ 100%: phần còn lại là không chạm vùng nào trong 10 nến.

**Vì sao 0,6 tới 5 ATR:** trong 26 nến, giá đi được khoảng gấp 1,6 lần so với 10 nến (căn bậc hai của 26 ÷ 10). Vùng đích lúc trước là 1 tới 8 ATR, rút theo đúng tỉ lệ đó. Đổi số nến dự phóng trong cài đặt thì khoảng này tự đổi theo.

### Ví dụ 1: HPG, khung Ngày, 18/12/2026, giá 19.800

| | Kịch bản chính ↑ | Kịch bản ngược ↓ |
|---|---|---|
| Vùng đích | 20.100 | 18.781 |
| Xác suất chạm trước | khoảng 65% | khoảng 15% |
| Khi nào tới | khoảng 3 nến | khoảng 6 nến |
| Vì sao chọn vùng này | Kijun Ngày + đáy cũ | Khe mây Tháng |

- Khoảng 20% là không chạm vùng nào, giá đi ngang.
- Độ tin cậy ghi **khá**. Phần lớn vì vùng trên chỉ cách giá 300đ, vùng dưới cách hơn 1.000đ: gần thì dễ chạm trước. Đừng đọc thành "65% là giá tăng".
- Kijun của 4 khung nằm trên giá, khung Tháng quá xa nên không tính. Mây mỏng: 2 khung phía trên, 1 khung phía dưới.
- Dao găm DG65 cản phía trên, khả năng vượt trong 10 nến khoảng 15%; DG129 dưới 5%.
- Bollinger 19.578 – 20.437, dải đang co hẹp.

### Ví dụ 2: VIC cùng ngày, giá 243.000

- Xuống 238.500 (mây mỏng 4 giờ + đỉnh cũ + Senkou B của mây dày) khoảng 60%, lên 250.760 (dải trên Bollinger + đỉnh cũ) khoảng 35%. Cả hai đều khoảng 2 nến.
- Vùng dưới gần hơn nên xác suất cao hơn. Chạm 238.500 rồi bật lên lại vẫn tính là đúng kịch bản này.

## 3. Các yếu tố và vai trò

| Yếu tố | Điểm | Vai trò |
|---|---|---|
| **Kijun của 5 khung** | 1 mỗi khung ưu tiên, 0,5 khung khác | Đích ưu tiên. Kijun của khung đang xem được cho di chuyển theo từng kịch bản, vì giá đi thì Kijun cũng đi và hai bên thường gặp nhau giữa đường |
| **Khe mây, mây mỏng của 5 khung** | 1 mỗi khung ưu tiên, 0,5 khung khác | Đích đứng trước mọi mốc khác, tính ở giữa khe |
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
| Kịch bản chính | 20.100 ↑ khoảng 65%, trong khoảng 3 nến | Vùng dễ bị chạm trước nhất |
| Kịch bản ngược | 18.781 ↓ khoảng 15%, trong khoảng 6 nến | Nếu sai thì giá dễ tới đâu |
| Độ tin cậy | khá; khoảng 20% không chạm vùng nào trong 10 nến | Xác suất kịch bản chính từ 70% là cao, từ 60% là khá, dưới nữa là thấp. Khung Tháng luôn ghi thấp |
| 80% số lần trong | 18.996 – 20.602 | 8 trên 10 kịch bản nằm trong khoảng này ở nến cuối. Hình đã ẩn, bật lại trong tab Hiển thị |
| Kijun đa khung, Mây mỏng đa khung | Kijun: 4 trên giá, 0 dưới giá | Mốc của từng khung nằm phía nào |
| Bollinger | 19.578 – 20.437, đang co hẹp, giá ở nửa dưới | Dải đang co, phình hay bình thường |
| Qua dao găm, Mây phía trước | | Khả năng vượt dao găm, xuyên mây trong 10 nến |

Muốn vẽ hai dải Bollinger lên biểu đồ: cài đặt chỉ báo → tab Hiển thị → bật hai dòng Bollinger. Mặc định tắt cho đỡ rối.

## 4. Khi nào kịch bản đổi

- **Có giá mới hoặc nến mới:** tính lại toàn bộ. Giá nhích gần một vùng thì xác suất phía đó tăng.
- **Giá tới sát vùng đích (dưới khoảng 0,6 ATR):** vùng đó coi như đã tới, công thức chuyển sang vùng kế tiếp.
- **Khung khác có nến mới:** Kijun, mây mỏng của khung đó đổi. Web tải lại nến 1 giờ và nến ngày mỗi 5 phút.
- **Mây, dao găm, dải Bollinger dời chỗ:** đích dời theo.

## 5. Số đo trên giá thật

### Báo bao nhiêu thì đúng bấy nhiêu

Đo trên khoảng 100 mã HOSE, HNX. "Báo 64 → thật 63" nghĩa là: những lần ghi khoảng 64% thì có 63% số lần giá chạm vùng đó trước.

| Khung | Số mốc đo | Kịch bản chính đúng | Báo ~55% | Báo ~64% | Báo ~73% | Số lần báo từ 60% |
|---|---|---|---|---|---|---|
| 15 phút | 32.410 | 55% | 55% | 64% | 71% | 28% |
| 1 giờ | 26.724 | 55% | 54% | 63% | 67% | 33% |
| 4 giờ | 14.817 | 55% | 53% | 63% | 66% | 31% |
| Ngày | 54.347 | 55% | 54% | 63% | 67% | 31% |
| Tuần | 24.047 | 54% | 53% | 62% | 66% | 29% |
| **Tháng** | 3.452 | **49%** | **49%** | **52%** | **60%** | 35% |

- Khung Ngày: năm nào cũng đúng 53–56%, từ 2013 tới 2026.
- **Khung Tháng báo cao hơn thật 6–13 điểm %**, nên chỉ để tham khảo. Năm khung kia thì khớp; riêng những lần báo từ 70% thì thật thấp hơn 3–7 điểm %.
- Báo từ 70% trở lên chỉ có 3–6% số lần.
- **Xác suất đến chủ yếu từ khoảng cách**, không phải từ khả năng đoán hướng: vùng gần hơn thì hay bị chạm trước. Hướng giá sau 10 nến chỉ đúng 46–49%.
- Giá tới đích đúng lúc tới đâu: lệch trung bình 0 nến, một nửa số lần nằm trong khoảng sớm 1 tới trễ 2 nến.
- Khoảng 80% chứa 78–81% kết quả ở nến 10, đủ cả 6 khung.

### Rút từ 26 xuống 10 nến thì được gì, mất gì

Khung Ngày, cùng một bộ mốc đo:

| | 26 nến | 10 nến | |
|---|---|---|---|
| Kijun trúng ở nến cuối (lệch không quá 1 ATR) | 35% | **79%** | Tốt hơn hẳn |
| Tenkan trúng ở nến cuối | 29% | **72%** | Tốt hơn hẳn |
| Khoảng 80% ở nến cuối rộng | 27% giá | **16% giá** | Hẹp hơn 40% |
| Số lần nói được "khó xuyên mây" (khả năng dưới 20%) | 29% số lần, đúng 83% | **74% số lần, đúng 94%** | Câu chắc nhất của chỉ báo |
| Kịch bản chính đúng | 57% | 55% | Gần như cũ |
| Đúng, chỉ tính lúc giá có chạm một vùng | 60% | 62% | Gần như cũ |
| Không chạm vùng nào | 5% | 12% | Nhiều lần đi ngang hơn |

Kijun, Tenkan ở nến 10 vốn đã đúng như vậy từ trước; cái mới là **bỏ phần nến 11 tới 26**, chỗ sai nhiều, nên mọi thứ còn lại trên biểu đồ đều đáng tin hơn. Kịch bản giá không tự nhiên đoán giỏi hơn. Muốn xem xa hơn thì chọn lại tới 26 trong cài đặt.

### Ưu tiên Kijun, khe mây, mây mỏng và đa khung có giúp không

**Chưa thấy giúp.** Vẫn giữ vì đây là cách đọc người dùng chọn. Tỉ lệ đúng của kịch bản chính, chia theo số mốc ưu tiên trong vùng đích:

| Khung | Không có mốc ưu tiên | 1 mốc | 2 mốc | Từ 3 mốc |
|---|---|---|---|---|
| 1 giờ | 58% | 55% | 55% | 55% |
| 4 giờ | 59% | 55% | 52% | 54% |
| Ngày | 58% | 54% | 53% | 53% |
| Tuần | 58% | 56% | 52% | 51% |

Bốn cột đều được báo khoảng 55–57%. Nghĩa là **vùng có từ 2 mốc trùng nhau thì số báo đang lạc quan hơn thật**: khoảng 3–6 điểm % ở khung 4 giờ, Ngày, Tuần; 1–2 điểm % ở khung 1 giờ.

### Luật "mây trước" từ 22/12/2026

Đo trên 60 mã, nến ngày, kiểm từ 2023 (khung 1 giờ, 4 giờ chưa đo được trên quá khứ):

- **Xác suất báo ra vẫn khớp.** Tầm 10 nến: báo 55% thật 53%, báo 65% thật 66%, báo 75% thật 72%. Tầm 26 nến: báo 65% thật 64%, báo 75% thật 72%.
- Đích xa hơn trước (mây thường xa hơn mốc gần nhất), nên **không chạm vùng nào trong 10 nến tăng lên khoảng 23%**, trước đây 9%.
- **Cộng điểm khi giá đã vượt Kijun không giúp**, làm số báo ra kém đi chừng 0,1%. Vẫn giữ vì đây là cách đọc người dùng chọn.
- **Thêm chỉ báo khác hay tín hiệu nến + khối lượng vào xác suất cũng không giúp:** 2023, 2024 kém đi, 2025 tốt hơn chưa tới 0,5%. Nên không đưa vào công thức; dòng "Tín hiệu" chỉ để tham khảo.

### Từng yếu tố cản hay hút giá

Đo trên nến ngày từ 2013 (25.431 mốc), lúc còn dự báo 26 nến. Mỗi mốc được so với **một mốc giả** cách giá đúng bằng vậy nhưng ở phía ngược lại. Mốc thật mà không khác mốc giả thì coi như không có tác dụng.

| Yếu tố | Kết quả | Kết luận |
|---|---|---|
| DG65 | Giá đi qua ít hơn mốc giả khoảng 15% | **Có cản** |
| DG129 | Ít hơn khoảng 17% | **Có cản** |
| Vùng phân phối giá | Ít hơn khoảng 14% (cứ mỗi 1/4 khối lượng phải đi qua) | **Có cản** |
| Đỉnh, đáy cũ | Ít hơn khoảng 8% mỗi đỉnh hoặc đáy | **Có cản** |
| Senkou B phẳng của mây dày | Ít hơn khoảng 10% | Đúng chiều, chưa đủ chắc |
| Mây ngày, tuần, tháng | Ít hơn khoảng 4–5% mỗi ATR đi sâu vào mây | Đúng chiều, chưa đủ chắc. Trong 10 nến giá ít khi kịp vào sâu, nên mây dày chỉ đẩy Kijun dự phóng khoảng 0,04 ATR |
| Mây mỏng, khe mây | Giá tới đó **ít hơn** mốc giả khoảng 6–14% | Không thấy hút giá |
| Từ 2 khung cùng có mây mỏng một phía | Gần như không khác | Không thấy hút giá |
| Vị trí trong dải Bollinger | Không báo trước được lên hay xuống, ở cả 5 khung đã thử | Chỉ dùng làm đích |
| Dải Bollinger co hẹp | Gần như không báo trước được biến động lớn | Chỉ để xem |
| Vừa xuyên mây | Nhích thêm cùng chiều, rất nhỏ | Có, rất yếu |
| Giảm mạnh về hỗ trợ, tăng mạnh tới kháng cự | Gần như không khác | Không thấy |
| Biến động kèm khối lượng lớn | Gần như không khác | Không thấy |

### Có nằm trong ±2% không

Tỉ lệ số lần giá trị thật nằm trong ±2% của giá trị dự phóng, khung Ngày:

| Đường | Phiên 3 | Phiên 5 | Phiên 10 |
|---|---|---|---|
| Kijun | 91% | 85% | **68%** |
| Tenkan | 89% | 81% | 58% |
| Giá (kịch bản chính) | 37% | 31% | 25% |
| Coi như giá đứng yên | 50% | 41% | 29% |

**Đừng đọc đường trắng như giá của từng phiên.** Nó là mũi tên chỉ đích, nên lệch xa hơn cả cách coi như giá đứng yên: trung bình 1,46 so với 1,24 ATR trong 10 nến. Đổi lại, nó nói rõ giá dễ tới đâu trước và khả năng bao nhiêu, điều mà một đường trung bình không nói được.

Từ 25/12/2026 đường trắng trên biểu đồ là **mũi tên giá**: mức mà nến thứ H dễ đóng cửa trong ±3% nhất, luôn nằm trong vùng vận động; kịch bản chạm vùng trước chỉ còn ghi ở chú thích. Đo 120 mã khung Ngày 2020–2026: mũi tên chính trúng ±3% ở 35% sau 10 phiên, ngang coi như giá đứng yên (36%); ít nhất một trong các mũi tên trúng 65%. Cách tính: [phụ lục](cong-thuc-chi-bao-ky-thuat.md#phụ-lục-ichimoku-dự-phóng).

## 6. Muốn chỉnh thì sửa ở đâu

Tên hằng số giống nhau ở hai file: web `app/static/js/indicators/ichimoku-forecast.js`, backtest `ichimoku_forecast/mo_phong_backtest.py`.

| Muốn đổi | Hằng số |
|---|---|
| Dự báo mấy nến | Web: trong cài đặt chỉ báo ("Dự phóng tới trước", 1 – 26). Backtest: `H` |
| Đích gần nhất, xa nhất cách giá mấy ATR | Web: `reachOf`. Backtest: `AWAY`, `FAR`. Cả hai tính theo số nến dự báo |
| Điểm của mốc không ưu tiên | `OTHER` |
| Điểm của Kijun, mây ngoài ba khung ưu tiên; từ mấy nến thì ưu tiên khung lớn | `AWAY_FRAME`, `LONG_FROM` |
| Điểm cộng cho vùng mây khi giá đã vượt Kijun | `BEYOND` |
| Vùng nhiều điểm kéo xác suất mạnh hay nhẹ, tính tối đa mấy điểm | `PULL`, `MOST` |
| Xác suất dựa vào mô phỏng hay khoảng cách nhiều hơn | `BLEND` |
| Từ bao nhiêu % thì ghi "khá", "cao" | `SURE` (chỉ web) |
| Vùng phân phối giá: số bậc, khối lượng tối thiểu | `ROWS`, `CROWDED` |
| Bollinger: chu kỳ, độ lệch | `BAND_N`, `BAND_K` |
| Mây cản mạnh hay nhẹ | `RESIST` |
| Các mốc cách nhau bao xa thì gom một vùng | Web: trong cài đặt chỉ báo. Backtest: `ZONE` |
| Chu kỳ (web mặc định 9 – 17 – 26, backtest 17 – 26 – 52), mây mỏng là dưới mấy ATR | Web: trong cài đặt chỉ báo. Backtest: `LINES`, `THIN` |

Cách tính nằm ở `marksOf`, `aimOf`, `scenarioOf`, `multiFrame` (web) và `marks_of`, `aim_of`, `plan_of`, `zone_rows` (backtest). Sửa một bên thì phải sửa bên kia, rồi đo lại các số ở trên. `PULL` mạnh hơn 0,1 thì số báo ra bắt đầu lệch xa kết quả thật.

## 7. Giới hạn

- Chỉ đo trên các mã còn niêm yết.
- Nến phút và giờ chỉ có từ 06/2026, đúng lúc thị trường giảm.
- Khung Tháng ít dữ liệu và báo cao hơn thật, chỉ để tham khảo.
- Mã mới lên sàn, chưa đủ 83 nến ở khung đang xem, thì không có kịch bản nào.
- Các phép đo ở mục 5 chạy ngày 19 và 20/12/2026, không nằm trong repo. Trang backtest vẫn chấm lại kịch bản, khoảng 80%, khả năng xuyên mây và vượt dao găm mỗi lần chạy.
- Yếu tố chưa đo: VN-Index, Wyckoff, tin tức, số thời gian.
