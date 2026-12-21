# Kỹ thuật vẽ đường dự đoán giá

> Ngày: 19/12/2026 · Code hiện tại: [mo_phong_backtest.py](../ichimoku_forecast/mo_phong_backtest.py), [ichimoku-forecast.js](../app/static/js/indicators/ichimoku-forecast.js) · Công thức nền: [cong-thuc-chi-bao-ky-thuat.md](cong-thuc-chi-bao-ky-thuat.md)

Tài liệu mô tả cách vẽ đường giá dự đoán 26 nến tới. Đường giá là một **đường gấp khúc** đi qua vài điểm đảo chiều, giống nét của Chikou-sen:

- **Khi nào đảo chiều**: vùng thời gian Ichimoku, đếm nến từ các đỉnh, đáy cũ.
- **Đi tới giá nào**: khe mây, mây mỏng, Fibonacci và dao găm.
- **Đi hướng nào**: các tín hiệu trên bỏ phiếu cùng xu hướng và khung thời gian lớn hơn.

**Trạng thái: thiết kế, chưa có trong code.** Bản nháp của quy tắc này chưa đoán đúng hơn việc giữ nguyên giá hiện tại (xem [mục 10](#10-kết-quả-thử-ban-đầu)). Chỉ dùng nó như một kịch bản để quan sát, không dùng làm tín hiệu mua bán.

## Mục lục

1. [Khác gì cách vẽ hiện tại](#1-khác-gì-cách-vẽ-hiện-tại)
2. [Quy trình](#2-quy-trình)
3. [Vùng thời gian](#3-vùng-thời-gian)
4. [Khe mây và mây mỏng](#4-khe-mây-và-mây-mỏng)
5. [Fibonacci](#5-fibonacci)
6. [Chọn hướng và giá đích](#6-chọn-hướng-và-giá-đích)
7. [Vẽ đường giá kiểu Chikou-sen](#7-vẽ-đường-giá-kiểu-chikou-sen)
8. [Đa khung và cập nhật trendline](#8-đa-khung-và-cập-nhật-trendline)
9. [Ví dụ: VNINDEX ngày 18/12/2026](#9-ví-dụ-vnindex-ngày-18122026)
10. [Kết quả thử ban đầu](#10-kết-quả-thử-ban-đầu)
11. [Đưa vào code](#11-đưa-vào-code)
12. [Các ngưỡng](#12-các-ngưỡng)

---

## 1. Khác gì cách vẽ hiện tại

Cột “Hiện tại” là lúc viết tài liệu này. Từ 21/12/2026 web và trang backtest đã dùng vùng thời gian, Fibonacci và trendline vẽ tay trong kịch bản giá, theo yêu cầu của người dùng chứ không phải vì đo thấy đoán đúng hơn; đường giá là mũi tên thẳng tới đích, chưa gấp khúc.

| | Hiện tại | Kỹ thuật mới |
|---|---|---|
| Hình dạng đường giá | Vòng cung: độ dốc 20 nến, mỗi nến yếu còn 90% (`project_price`) | Gấp khúc, đổi hướng tại các điểm đảo chiều |
| Vùng thời gian | Chưa có | Quyết định điểm đảo chiều nằm ở nến nào |
| Khe mây, trendline | Chỉ vẽ và chấm điểm, không đổi đường giá | Tham gia chọn hướng; khe mây còn là giá đích |
| Fibonacci | Chỉ báo riêng trên web | Cung cấp giá đích, cản và hỗ trợ |
| Khung thời gian | 15p, 1h, 4h, 1D, 1W, 1M, tính độc lập | Thêm 1p; khung lớn ảnh hưởng hướng của khung nhỏ |

Giữ nguyên: tham số Ichimoku 9 – 17 – 26, dịch mây 26, dao găm 65 và 129; cách tính lại các đường Ichimoku tương lai từ đường giá; nguyên tắc chỉ dùng nến đã đóng.

## 2. Quy trình

Chạy lại mỗi khi một nến của khung đang xét đóng cửa. Gọi nến vừa đóng là `t`, giá đóng cửa của nó là `P`. Nến thứ `h` trong tương lai là `t + h`, với `h = 1 … 26`.

1. Tính Ichimoku, ATR 14, các đỉnh và đáy đã xác nhận.
2. Đếm vùng thời gian, tìm các nến dễ đảo chiều.
3. Tìm khe mây hoặc mây mỏng trong 26 nến tới.
4. Xác định giá đang trong nền hay trong xu hướng, rồi đo Fibonacci theo trường hợp đó.
5. Bỏ phiếu chọn hướng, chọn giá đích.
6. Nối các điểm đảo chiều thành đường gấp khúc.
7. Tính lại Tenkan, Kijun, mây và dao găm trên đường giá đó.

**Đỉnh / đáy** là nến có giá cao / thấp nhất so với 5 nến mỗi bên. Vì phải chờ 5 nến sau nó, tại nến `t` chỉ được dùng đỉnh, đáy nằm từ `t − 5` trở về trước.

## 3. Vùng thời gian

Từ mỗi đỉnh, đáy quan trọng, đếm tới theo bộ số Ichimoku. Nến rơi đúng số đếm là nến dễ đảo chiều.

Đếm **nến** chỉ dùng bộ số Ichimoku. Các tỷ lệ Fibonacci chỉ dùng để đo **giá** (mục 5), không dùng để đếm nến.

| Số | Cách tạo thành |
|---|---|
| 9, 17, 26 | Số cơ bản |
| 33 | 17 + 17 − 1 |
| 42 | 17 + 26 − 1 |
| 65 | 33 + 33 − 1 |
| 76 | 26 × 3 − 2 |
| 129 | 65 + 65 − 1 |
| 172 | Số mở rộng |
| 226 | 76 × 3 − 2 |
| 257 | 129 + 129 − 1 |

Trừ 1 hoặc 2 là vì hai chu kỳ nối nhau dùng chung một nến. Cũng vì vậy, **nến đỉnh / đáy được đếm là nến số 1**:

```text
Đỉnh/đáy ở nến p, số đếm N  →  h = p + N − 1 − t        (chỉ giữ 1 ≤ h ≤ 26)
```

Chấm điểm từng nến tương lai:

```text
Điểm(h) = số đỉnh/đáy khác nhau có số đếm rơi vào h − 1, h hoặc h + 1
        + 1 nếu khe mây / mây mỏng nằm ở h − 1, h hoặc h + 1
```

- Chỉ đếm từ 3 đỉnh và 3 đáy gần nhất.
- Chọn tối đa 3 nến có điểm cao nhất, cách nhau ít nhất 4 nến, từ `h = 3` trở đi. Bằng điểm thì lấy nến gần hơn.
- Vùng thời gian chỉ nói **khi nào** dễ đảo chiều, không nói đảo lên hay xuống.

Với 6 đỉnh, đáy và 11 số đếm, gần như lúc nào cũng có nến trùng số. Vì vậy chỉ nến có **nhiều số đếm hội tụ** mới đáng chú ý; một số đếm lẻ không có nhiều ý nghĩa.

## 4. Khe mây và mây mỏng

Giả thuyết: giá có xu hướng đi về phía chỗ mây mỏng hoặc khe mây. Mây 26 nến tới đã tính được từ nến hiện có, nên vị trí của chúng là biết trước.

```text
Độ dày(k) = |Senkou A − Senkou B| tại nến t + k,   k = 1 … 26
```

| Loại | Điều kiện | Mốc giá |
|---|---|---|
| **Khe mây** (ưu tiên) | Mây đổi màu giữa `k − 1` và `k`, và chỗ đó dày dưới 1 ATR | Trung bình của Senkou A, B ở hai nến này |
| **Mây mỏng** (khi không có khe) | Chỗ mỏng nhất trong 26 nến tới, dày dưới 1 ATR | Giữa Senkou A và B tại nến đó |

Nhiều khe thì lấy khe gần nhất. Khe cách giá dưới 0,25 ATR coi như đã tới nơi, không còn cho hướng.

Khác code hiện tại: `cloud_gap` chỉ nhận khe khi giá **vừa vượt mây**. Kỹ thuật mới bỏ điều kiện này để khớp với giả thuyết ở trên.

## 5. Fibonacci

### 5.1. Khung nền: bỏ đỉnh cao nhất và đáy thấp nhất

Trong nền tích lũy hoặc phân phối, hai điểm cực trị thường là bẫy:

- **Bear trap** (Wyckoff gọi là *spring*): giá thủng hỗ trợ rồi đóng cửa trở lại trong nền, để lại đáy thấp nhất.
- **Bull trap** (*upthrust*): giá vượt kháng cự rồi đóng cửa trở lại trong nền, để lại đỉnh cao nhất.

Các điểm này cho thấy giá từng bị đẩy tới đâu, không phải vùng mua bán cân bằng của nền. Nếu dùng chúng làm mép, khung nền bị kéo giãn và mọi mức Fibonacci đều lệch. Vì vậy khung nền chỉ lấy từ các đỉnh, đáy còn lại:

```text
Bỏ 1 đỉnh cao nhất và 1 đáy thấp nhất trong nền, rồi:
Đỉnh khung = đỉnh cao nhất trong các đỉnh còn lại
Đáy khung  = đáy thấp nhất trong các đáy còn lại
R          = Đỉnh khung − Đáy khung
```

Luôn bỏ hai điểm này, không cần chứng minh từng điểm là bẫy. Nếu nền không có bẫy thì điểm bị bỏ nằm sát các điểm còn lại, nên khung gần như không đổi.

| Nền, tính tới 18/12/2026 | Bị bỏ | Khung nền |
|---|---|---|
| VNM, 129 phiên | Đỉnh 59.899 (24/08), đáy 49.188 (20/11) | 50.784 – 58.876 |
| MWG, 65 phiên | Đỉnh 77.300 (08/10), đáy 67.000 (26/11) | 67.000 – 77.200 |

Ở MWG, đáy 67.000 được chạm lại ngày 04/12 nên mép dưới giữ nguyên: mức được kiểm tra nhiều lần không bị mất.

**Giới hạn:** mỗi phía chỉ bỏ một điểm. Nếu nền có hai cú bẫy cùng phía, cú nông hơn vẫn nằm lại và nới rộng khung.

**Giá đang ở đâu so với nền**

| Vị trí giá đóng cửa | Cách hiểu |
|---|---|
| Trong khung nền | Còn trong nền |
| Ngoài khung nhưng chưa vượt điểm cao nhất / thấp nhất của nền | **Vùng bẫy**: chưa coi là thoát nền |
| Vượt hẳn điểm cao nhất / thấp nhất của nền | Thoát nền |

**Điều kiện để coi là nền.** Xét các cửa sổ kết thúc ở `t − 5`, dài 129, 76, 65, 42, 33, 26 nến. Lấy cửa sổ dài nhất thỏa cả bốn điều kiện:

1. Có từ 3 đỉnh và từ 3 đáy, để sau khi bỏ cực trị còn ít nhất 2 điểm mỗi bên.
2. `R` từ 1 ATR tới `√n × ATR`, với `n` là số nến của cửa sổ.
3. Giá đóng cửa đầu và cuối cửa sổ lệch nhau không quá 25% của `R`.
4. Không quá 20% số nến đóng cửa ngoài khung. Giá ở ngoài lâu hơn thì đó không phải bẫy.

Năm nến cuối không nằm trong cửa sổ, nên chúng cho biết giá còn trong nền hay đã thoát ra. Tích lũy và phân phối đo giống nhau; chỉ gọi tên được sau khi giá thoát lên hoặc xuống.

### 5.2. Chọn cách đo

| Trường hợp | Điểm đo | Mức giá |
|---|---|---|
| **Trong nền hoặc phân phối** | `Đỉnh` và `Đáy` của **khung nền** (mục 5.1), đã bỏ đỉnh cao nhất và đáy thấp nhất | Trong nền: `Đáy + r × R`<br>Phía trên: `Đỉnh + r × R`<br>Phía dưới: `Đáy − r × R` |
| **Không có nền**: theo xu hướng | Sóng lớn trong 129 nến: `A` đầu sóng, `B` cuối sóng, `C` cuối nhịp điều chỉnh | Thoái lui: `B − r × (B − A)`<br>Mở rộng: `C + r × (B − A)` |
| **Đo khoảng ngắn** | Đỉnh gần nhất và đáy gần nhất đã xác nhận | `Đáy + r × (Đỉnh − Đáy)` |

Tỷ lệ `r`:

- Bên trong nền, thoái lui và khoảng ngắn: 0,236; 0,382; 0,5; 0,618; 0,786. Nền và khoảng ngắn dùng thêm hai mép 0 và 1.
- Mở rộng và bên ngoài nền: 0,618; 1; 1,272; 1,618; 2,618.

Quy tắc kèm theo:

- Chỉ nền mới bỏ cực trị. Sóng xu hướng và khoảng ngắn vẫn đo từ đỉnh, đáy thật.
- `A`, `B`, `C` tìm như [fibonacci.js](../app/static/js/indicators/fibonacci.js), chỉ đổi cửa sổ từ 120 thành 129 nến. Nếu `B` chính là nến cuối thì chưa có `C`, chỉ dùng thoái lui.
- Bỏ các mức có giá từ 0 trở xuống.
- Nền và xu hướng cho **giá đích**. Khoảng ngắn cho **cản và hỗ trợ trên đường đi**.

## 6. Chọn hướng và giá đích

### 6.1. Bỏ phiếu chọn hướng

Mỗi dòng cho một phiếu: +1 lên, −1 xuống, 0 không rõ.

| Phiếu | +1 | −1 |
|---|---|---|
| Khe mây / mây mỏng | Nằm trên giá | Nằm dưới giá |
| Đỉnh và đáy | 2 đỉnh và 2 đáy gần nhất đều cao dần | Đều thấp dần |
| Trendline | Giá trên cả hai trendline | Giá dưới cả hai |
| Nền hoặc sóng lớn | Giá vượt điểm cao nhất của nền; hoặc sóng tăng chưa điều chỉnh quá 0,618 | Giá thủng điểm thấp nhất của nền; hoặc sóng giảm chưa hồi quá 0,618 |
| Khung lớn hơn kế tiếp | Tổng 4 phiếu trên của khung đó dương | Tổng âm |

Giá còn trong khung nền hoặc trong vùng bẫy thì phiếu nền bằng 0.

Tổng dương là hướng lên, âm là hướng xuống, bằng 0 là **đi ngang**.

### 6.2. Giá đích

Ứng viên: mức Fibonacci của nền hoặc xu hướng, khe mây / mây mỏng, DG65, DG129. Ứng viên phải:

- nằm đúng phía của hướng đã chọn, cách giá ít nhất 1 ATR;
- không xa quá mức giá thường đi được trong 26 nến. Giới hạn lấy từ bảng `PRICE_RANGE` của code web; khung ngày là 5,79 ATR phía trên và 4,35 ATR phía dưới.

Chọn ứng viên có nhiều mốc khác nằm trong 0,5 ATR quanh nó nhất. Bằng nhau thì lấy mốc gần giá hơn. Không có ứng viên nào thì chuyển sang **đi ngang**, không cố vẽ một đích.

## 7. Vẽ đường giá kiểu Chikou-sen

Chikou-sen là giá đóng cửa vẽ lùi 26 nến, nên nét của nó là các đoạn thẳng nối nhau, gãy góc khi giá đảo chiều. Đường dự đoán vẽ đúng như vậy:

```text
Cách cũ (vòng cung)                Cách mới (gấp khúc)

             _______                          D
        ___--                        P1      / \
     _--                             /\     /   \
   _-                               /  \   /
  /                                /    \ /
 P                                P      P2
```

### 7.1. Các điểm gấp khi có hướng

Gọi `D` là giá đích, `Δ = D − P`. Ba nến đã chọn ở mục 3, xếp theo thời gian, là `h1 < h2 < h3`.

| Điểm | Nến | Giá |
|---|---|---|
| `P1`: nhịp đi đầu | `h1` | Mức cản / hỗ trợ gần `P + 0,618Δ` nhất, trong khoảng 0,382 – 0,786 |
| `P2`: nhịp điều chỉnh | `h2` | Lùi về mức gần 50% của nhịp đầu nhất, trong khoảng 38,2% – 61,8% |
| `D`: nhịp tới đích | `h3` | Giá đích |
| Nhịp phản ứng | 26 | Lùi 38,2% của `Δ`, nếu sau `h3` còn ít nhất 4 nến; nếu không thì đi ngang |

- Khoảng nào không có mức cản / hỗ trợ thì dùng thẳng tỷ lệ 0,618 hoặc 50%.
- Chỉ có 2 nến đảo chiều: giá lùi nhẹ ngược hướng (10% – 38,2% của `Δ`) rồi đi tới đích.
- Chỉ có 1 nến: đi thẳng tới đích.
- Giá đích chính là khe mây / mây mỏng: điểm cuối đặt đúng nến của khe. Nếu tới đó phải đi nhanh hơn 1 ATR mỗi nến, hoặc khe cách dưới 3 nến, thì dùng vùng thời gian như thường.

### 7.2. Khi đi ngang

Lấy cản và hỗ trợ ngắn gần nhất, cách giá 0,5 – 3 ATR (không có thì lấy 1 ATR). Giá chạm mốc gần hơn trước, quay sang mốc kia, rồi về giữa.

### 7.3. Quy tắc vẽ

- Nối các điểm bằng **đoạn thẳng**. Không làm mượt, không dùng đường cong, không dùng đà giảm dần `φ`.
- Mỗi nến đi không quá 1 ATR. Đoạn nào dốc hơn thì rút ngắn giá của điểm cuối đoạn.
- Không thêm dao động ngẫu nhiên cho giống giá thật: các chi tiết đó không có cơ sở.
- Vẽ nét đứt, kèm khoảng giá chứa 80% kết quả đo từ backtest. Khoảng hiện có đo cho đường cũ nên phải đo lại.

## 8. Đa khung và cập nhật trendline

### 8.1. Các khung

| Khung | 26 nến dài khoảng | Lấy nến từ | Khung lớn hơn kế tiếp |
|---|---|---|---|
| 1p | 26 phút giao dịch | Nến 1 phút (**mới**) | 15p |
| 15p | 1,6 phiên | Nến 15 phút | 1h |
| 1h | 5 phiên | Gộp từ 15 phút | 4h |
| 4h | 13 phiên | Gộp từ 15 phút (sáng, chiều) | 1D |
| 1D | Hơn 1 tháng | Nến ngày | 1W |
| 1W | Nửa năm | Gộp từ nến ngày | 1M |
| 1M | Hơn 2 năm | Gộp từ nến ngày | Không có |

Nguồn VNDirect có nến 1 phút: thử ngày 19/12/2026 lấy được 82 phiên liên tiếp của HPG và VNINDEX. Phút không có giao dịch thì không có nến, nên đếm theo **số nến**, không theo số phút.

### 8.2. Khung lớn dẫn khung nhỏ

Tính từ 1M xuống 1p:

1. **Hướng**: khung lớn góp một phiếu cho khung nhỏ kế tiếp (mục 6.1).
2. **Thời gian**: điểm gấp của khung lớn nếu rơi vào 26 nến của khung nhỏ thì cộng 1 điểm cho nến đó (mục 3).
3. **Hiển thị**: trên mỗi khung vẽ đậm đường của khung đó, vẽ mờ đường của khung lớn kế tiếp.

Khi hai khung ngược hướng, khung nhỏ được đọc là nhịp điều chỉnh bên trong khung lớn, và đích của khung lớn vẫn giữ nguyên. Chỉ dùng nến **đã đóng** của khung lớn; nến tuần đang chạy chưa được tính.

### 8.3. Khi nào vẽ lại trendline

Trendline của mỗi khung nối 2 đỉnh gần nhất và 2 đáy gần nhất đã xác nhận.

| Sự kiện | Việc cần làm |
|---|---|
| Một đỉnh / đáy mới được xác nhận | Vẽ lại trendline, đếm lại vùng thời gian từ điểm mới |
| Giá tới nến có vùng thời gian hội tụ | Chờ xác nhận: đảo chiều thì có đỉnh / đáy mới; đi tiếp thì giữ trendline, chuyển sang vùng kế tiếp |
| Giá đóng cửa vượt ra ngoài cả hai trendline | Đổi phiếu trendline, tính lại hướng |
| Giá thoát nền (vượt cả vùng bẫy) | Chuyển giá đích sang mức ngoài nền |
| Giá vào vùng bẫy rồi đóng cửa trở lại trong khung | Coi là bẫy, chưa đổi hướng. Khi đỉnh / đáy của cú bẫy được xác nhận thì tính lại khung nền |
| Nến của khung lớn đóng cửa | Cập nhật phiếu và điểm gấp truyền xuống các khung nhỏ |

Khi chấm điểm, luôn dùng đường dự đoán đã vẽ **tại thời điểm đó**, không thay bằng đường đã cập nhật về sau.

### 8.4. Khi nào đường dự đoán mất hiệu lực

- Giá đóng cửa đi ngược hướng, vượt mức cản / hỗ trợ ngắn gần nhất quá 0,5 ATR.
- Đã qua nến của điểm gấp 3 nến mà giá chưa đi theo nhịp đó.
- Khung lớn hơn đổi hướng.

## 9. Ví dụ: VNINDEX ngày 18/12/2026

Khung ngày, đóng cửa 1.643,33, ATR khoảng 27 điểm.

**Vùng thời gian**

| Nến tới | Ngày | Điểm | Các số đếm hội tụ |
|---|---|---|---|
| 3 | 23/12/2026 | 3 | 42 từ đỉnh 26/10; 26 từ đỉnh 16/11; khe mây ở nến 4 |
| 10 | 04/01/2027 | 5 | 76 từ đỉnh 18/09; 42 từ đáy 03/11; 33 từ đỉnh 16/11; 26 từ đáy 26/11; 17 từ đáy 09/12 |
| 17 | 13/01/2027 | 3 | 42 từ đỉnh 16/11; 33 từ đáy 26/11; 26 từ đáy 09/12 |

**Fibonacci.** Không có nền. Sóng lớn là sóng giảm từ 1.894,75 (24/06) xuống 1.611,72 (18/12). Đáy nằm ngay nến cuối nên chưa có điểm `C`, chỉ dùng thoái lui; mức 0,382 là 1.719,84.

**Hướng**

| Khe mây | Đỉnh và đáy | Trendline | Sóng lớn | Khung tuần | Tổng |
|---|---|---|---|---|---|
| +1 (khe ở 1.729,56) | 0 | 0 | −1 | +1 | **+1: lên** |

**Giá đích.** Ba mốc nằm sát nhau: thoái lui 0,382 (1.719,84), DG65 (1.726,46), khe mây (1.729,56). Lấy mốc gần giá nhất: **1.719,84**.

**Đường vẽ ra**

| Điểm | Ngày | Giá | Lý do |
|---|---|---|---|
| `P` | 18/12/2026 | 1.643 | Giá hiện tại |
| `P1` | 23/12/2026 | 1.693 | Mức 0,5 của khoảng ngắn (đáy 1.632,20 – đỉnh 1.753,01) |
| `P2` | 04/01/2027 | 1.668 | Lùi 50% nhịp đầu |
| `D` | 13/01/2027 | 1.720 | Giá đích |
| Phản ứng | 26/01/2027 | 1.691 | Lùi 38,2% của `Δ` |

Đây là nhịp hồi trong một sóng giảm, với tỷ lệ phiếu chỉ 2 – 1. Một phiếu đổi là hướng đổi, nên ví dụ này minh họa cách tính, không phải nhận định thị trường. Ngày tương lai là tạm tính theo lịch nghỉ dự kiến.

## 10. Kết quả thử ban đầu

Bản nháp được chạy lại trên quá khứ: 5 mã (HPG, FPT, VNM, MWG, VNINDEX), khung ngày có thêm phiếu khung tuần, 13.494 mốc dự đoán. Các ngưỡng đặt một lần, không dò theo kết quả.

**Sai số của đường giá** (ATR, càng thấp càng tốt)

| Cách vẽ | Sau 5 phiên | Sau 10 phiên | Sau 26 phiên |
|---|---|---|---|
| Gấp khúc (mới) | 1,58 | 2,17 | 3,62 |
| Vòng cung (hiện tại) | 1,41 | 2,07 | 3,49 |
| Giữ nguyên giá | **1,33** | **1,94** | **3,40** |

**Từng giả thuyết**

| Giả thuyết | Kết quả | Mức để so |
|---|---|---|
| Hướng đúng sau 26 phiên | 48,3% (6.710 lần có hướng) | Luôn đoán tăng: 57,9% |
| Giá chạm đích trong 26 phiên | 50,2% | Mức đối xứng ở phía ngược lại: 53,0% |
| Có đỉnh / đáy gần vùng thời gian (±1 nến) | 34,0% | Nến chọn ngẫu nhiên: 34,7% |

Kết quả khớp với backtest có sẵn của dự án trên 102 mã: giá chạm khe mây 45%, chạm mức đối xứng 51%; hướng được nhiều khung đồng ý nhất đúng 48,8%.

Bỏ hai cực trị của nền được chọn theo lý thuyết, không phải vì kết quả: bản thử trước, giữ cả đỉnh cao nhất và đáy thấp nhất, có hướng đúng 49,0%, gần như không khác.

**Kết luận:** trên khung ngày, chưa thấy vùng thời gian, khe mây hay Fibonacci cho lợi thế. Đường gấp khúc giống chuyển động giá thật hơn, nhưng sai số lớn hơn vì đoán sai một nhịp là lệch theo cả hai chiều.

**Giới hạn của phép thử:** chỉ 5 mã; các mốc liền nhau chồng lên nhau; chưa thử 1p – 4h và 1M; chưa có phần truyền điểm gấp từ khung lớn (mục 8.2) và điều kiện mất hiệu lực (mục 8.4).

## 11. Đưa vào code

| Việc | Nơi sửa |
|---|---|
| Thêm khung 1p | `FRAMES`, `INTRADAY`, `all_frames` |
| Vùng thời gian, mây mỏng, nền giá, Fibonacci | Hàm mới cạnh `cloud_gap`, `trend` |
| Đường giá gấp khúc | Hàm mới đặt cạnh `project_price`, trả về 26 giá trị |
| Tính lại các đường Ichimoku | `project_trend` đã nhận đường giá bất kỳ, không cần sửa |
| Chạy từ khung lớn xuống nhỏ | `main`: hiện các khung chạy song song và độc lập, cần truyền phiếu và điểm gấp của khung lớn |
| Hiển thị trên web | `ichimoku-forecast.js`, sau khi backtest đạt |

Thêm đường gấp khúc thành **một cách tính mới**, giữ cách cũ để so sánh. Chỉ thay đường mặc định trên web khi đường mới đạt cả hai điều kiện, trên dữ liệu không dùng để chỉnh ngưỡng:

1. Sai số thấp hơn cả đường vòng cung lẫn việc giữ nguyên giá.
2. Tỉ lệ chạm đích cao hơn hẳn mức đối xứng.

Kiểm thử cần có: dự đoán tại `t` không đổi khi thêm nến sau `t`; số đếm 9 rơi đúng nến thứ 8 sau đỉnh; đường luôn đủ 26 giá trị dương; không nến nào đi quá 1 ATR; cú bẫy sâu hơn 1% không làm đổi khung nền.

## 12. Các ngưỡng

Ngưỡng ghi "đề xuất" là giá trị khởi đầu, chưa được kiểm chứng.

| Ngưỡng | Giá trị | Nguồn |
|---|---|---|
| Số nến xác nhận đỉnh / đáy | 5 | Code hiện tại |
| Mây mỏng | Dưới 1 ATR | Code hiện tại |
| Khe coi như đã tới nơi | Dưới 0,25 ATR | Code hiện tại |
| Các mốc giá hội tụ | Trong 0,5 ATR | Code web hiện tại |
| Sai lệch vùng thời gian | ±1 nến | Đề xuất |
| Khoảng cách giữa hai điểm gấp | Từ 4 nến | Đề xuất |
| Số điểm cực trị bỏ đi trong nền | 1 đỉnh, 1 đáy | Người đề ra phương pháp |
| Biên độ khung nền | 1 ATR tới `√n × ATR` | Đề xuất |
| Số nến đóng cửa ngoài khung nền | Tối đa 20% | Đề xuất |
| Tốc độ tối đa của đường giá | 1 ATR mỗi nến | Đề xuất |
| Trọng số các phiếu | Bằng nhau | Đề xuất |

## Tham khảo

Về bẫy giá trong nền (nguồn thứ cấp, không phải tài liệu gốc của Wyckoff):

- [LuxAlgo: False Breakout](https://www.luxalgo.com/library/indicator/false-breakout.md)
- [LuxAlgo: Upthrust](https://www.luxalgo.com/library/concept/upthrust.md)
- [TradingView: The Wyckoff Trading Method](https://www.tradingview.com/education/wyckoffmethod)
