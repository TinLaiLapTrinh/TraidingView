# Công thức chỉ báo kỹ thuật

> Tác giả: Henry · Ngày: 09/12/2026 · Nguồn: `Công thức chỉ báo kỹ thuật.docx`

Mỗi chỉ báo được mô tả theo cùng một khuôn:

- **Dùng để**: chỉ báo trả lời câu hỏi gì.
- **Tham số mặc định**.
- **Công thức**: bảng công thức viết bằng lời (giữ nguyên theo tài liệu gốc).
- **Biểu thức**: cùng công thức đó viết bằng ký hiệu (xem [Quy ước chung](#quy-ước-chung)) để tiện lập trình. Nếu hai phần lệch nhau, lấy bảng viết bằng lời làm chuẩn.

## Mục lục

| # | Chỉ báo | Tham số mặc định | Dùng để |
|---|---------|------------------|---------|
| 1 | [Ichimoku Trịnh Phát](#1-ichimoku-trịnh-phát) | 9 – 17 – 26 – 26 – 26; 65 – 129 | Xu hướng, hỗ trợ / kháng cự |
| 2 | [Moving Average](#2-moving-average) (SMA, EMA, WMA, RMA) | n (mặc định 10; hay dùng 20, 50, 200) | Làm mượt giá, nhìn xu hướng |
| 3 | [RSI](#3-rsi) | 14 | Sức tăng so với sức giảm |
| 4 | [MACD](#4-macd) | 12, 26, 9 | Động lượng |
| 5 | [Aroon](#5-aroon) | 14 | Đỉnh / đáy gần nhất cách đây bao lâu |
| 6 | [DMI](#6-dmi) (DI+, DI−, DX) | 14 | Phe mua so với phe bán |
| 7 | [RVGI](#7-rvgi) | 10 | "Sức sống" của xu hướng |
| 8 | [SuperTrend](#8-supertrend) | 10, 3 | Xu hướng, dừng lỗ động |
| 9 | [Bollinger Bands](#9-bollinger-bands) | 20, 2 | Biến động |
| 10 | [VPVR](#10-vpvr) | 24 hàng, Value Area 70% | Khối lượng theo vùng giá |
| 11 | [Correlation Coefficient](#11-correlation-coefficient) | 20 | Mức đi cùng chiều của hai mã |
| 12 | [Fibonacci](#12-fibonacci) | Tỷ lệ cố định | Vùng điều chỉnh, mục tiêu giá |

Ngoài 12 chỉ báo của tài liệu gốc, app có thêm:

| # | Chỉ báo | Tham số mặc định | Dùng để |
|---|---------|------------------|---------|
| 13 | [MFI](#13-mfi) | 14 | Dòng tiền vào so với dòng tiền ra |
| 14 | [Vortex Indicator](#14-vortex-indicator) (VI+, VI−) | 14 | Lực đi lên so với lực đi xuống |
| 15 | [Psychological Line](#15-psychological-line-psy) (PSY) | 12; ngưỡng 75, 25 | Tâm lý hưng phấn hay bi quan |
| 16 | [Ulcer Index](#16-ulcer-index-ui) (UI) | 10; ngưỡng 5 | Mức sụt giảm so với đỉnh gần nhất |
| 17 | [Bạch tuộc](#17-bạch-tuộc) (Earth-2) | 15, 10, 27 | Thị trường đang thắt hay đang mở |
| | [Ichimoku dự phóng](#phụ-lục-ichimoku-dự-phóng) | 9 – 17 – 26 – 26 – 26; 65 – 129 | Các đường và giá có thể đi tới đâu |
| | [Chỉ báo chỉ dùng trong bộ lọc](#phụ-lục-chỉ-báo-chỉ-dùng-trong-bộ-lọc) (Stochastic, ADX, ATR, OBV, CMF) | | Bộ lọc nhiều điều kiện |

---

## Quy ước chung

### Ký hiệu giá

| Ký hiệu | Ý nghĩa |
|---------|---------|
| `O` | Giá mở cửa |
| `H` | Đỉnh – giá cao nhất của phiên |
| `L` | Đáy – giá thấp nhất của phiên |
| `C` | Giá đóng cửa |
| `V` | Khối lượng |
| `x[t]` | Giá trị của chuỗi `x` ở phiên hôm nay |
| `x[t-k]` | Giá trị của chuỗi `x` ở `k` phiên trước |

**"n phiên gần nhất" luôn tính cả phiên hôm nay**, tức là các phiên `t-n+1 … t`.

### Hàm dùng chung

| Hàm | Ý nghĩa |
|-----|---------|
| `HHV(x, n)` | Giá trị lớn nhất của `x` trong n phiên gần nhất |
| `LLV(x, n)` | Giá trị nhỏ nhất của `x` trong n phiên gần nhất |
| `SUM(x, n)` | Tổng của `x` trong n phiên gần nhất |
| `MID(n)` | `(HHV(H, n) + LLV(L, n)) / 2` – điểm giữa của đỉnh cao nhất và đáy thấp nhất n phiên |
| `SMA`, `EMA`, `WMA`, `RMA` | Các đường trung bình, xem [Moving Average](#2-moving-average) |
| `TR` | True Range, xem [DMI](#6-dmi) |
| `SWMA4(x)` | `(x[t] + 2*x[t-1] + 2*x[t-2] + x[t-3]) / 6` – trung bình trọng số 4 phiên, dùng trong [RVGI](#7-rvgi) |

---

## 1. Ichimoku Trịnh Phát

- **Dùng để:** xác định xu hướng và các mức hỗ trợ, kháng cự.
- **Tham số mặc định:** `9 – 17 – 26 – 26 – 26; 65 – 129`

| Tham số | Giá trị | Dùng cho |
|---------|---------|----------|
| Chu kỳ Tenkan | 9 | Tenkan |
| Chu kỳ Kijun | 17 | Kijun |
| Chu kỳ Senkou B | 26 | Senkou B |
| Độ dịch tới trước | 26 | Senkou A, Senkou B |
| Độ dịch lùi | 26 | Chikou |
| Chu kỳ đường DG | 65; 129 | DG65, DG129 |

### Công thức

| Đường | Công thức | Ghi chú |
|-------|-----------|---------|
| Tenkan | (Đỉnh cao nhất 9 phiên + Đáy thấp nhất 9 phiên) ÷ 2 | Đường nhanh |
| Kijun | (Đỉnh cao nhất 17 phiên + Đáy thấp nhất 17 phiên) ÷ 2 | Đường chuẩn |
| Senkou A | (Tenkan + Kijun) ÷ 2 | Vẽ tới trước 26 phiên |
| Senkou B | (Đỉnh cao nhất 26 phiên + Đáy thấp nhất 26 phiên) ÷ 2 | Vẽ tới trước 26 phiên |
| Chikou | Giá đóng cửa hôm nay | Vẽ lùi lại 26 phiên |
| DG65 | (Đỉnh cao nhất 65 phiên + Đáy thấp nhất 65 phiên) ÷ 2 | Hỗ trợ / kháng cự trung hạn |
| DG129 | (Đỉnh cao nhất 129 phiên + Đáy thấp nhất 129 phiên) ÷ 2 | Hỗ trợ / kháng cự dài hạn |

**Mây Kumo** là vùng nằm giữa Senkou A và Senkou B.

### Biểu thức

```text
Tenkan[t]     = MID(9)
Kijun[t]      = MID(17)
SenkouA[t+26] = (Tenkan[t] + Kijun[t]) / 2     # vẽ tới trước 26 phiên
SenkouB[t+26] = MID(26)                        # vẽ tới trước 26 phiên
Chikou[t-26]  = C[t]                           # vẽ lùi lại 26 phiên
DG65[t]       = MID(65)
DG129[t]      = MID(129)
Kumo          = vùng giữa SenkouA và SenkouB
```

---

## 2. Moving Average

- **Dùng để:** làm mượt giá, nhìn xu hướng.
- **Tham số mặc định:** SMA, `n` = 10 phiên (từ 24/12/2026; trước đó 20). `n` thường dùng: 20, 50, 200. Chuỗi đầu vào mặc định là giá đóng cửa `C`.

### Công thức

| Loại | Công thức | Ghi chú |
|------|-----------|---------|
| SMA | Tổng giá đóng cửa n phiên ÷ n | Các phiên nặng như nhau |
| EMA | EMA hôm qua + α × (Giá hôm nay − EMA hôm qua), với α = 2 ÷ (n + 1) | Phiên gần nặng hơn; EMA đầu tiên = SMA |
| WMA | (n × giá hôm nay + (n − 1) × giá hôm qua + … + 1 × giá cũ nhất) ÷ (1 + 2 + … + n) | Trọng số giảm đều |
| RMA (Wilder) | RMA hôm qua + (Giá trị hôm nay − RMA hôm qua) ÷ n | Dùng cho RSI, DMI, ATR |

### Biểu thức

```text
SMA(x, n)[t] = SUM(x, n) / n

EMA(x, n)[t] = EMA[t-1] + a * (x[t] - EMA[t-1])
               a = 2 / (n + 1)
               giá trị EMA đầu tiên = SMA(x, n)

WMA(x, n)[t] = (n*x[t] + (n-1)*x[t-1] + ... + 1*x[t-n+1]) / (n*(n+1)/2)

RMA(x, n)[t] = RMA[t-1] + (x[t] - RMA[t-1]) / n
```

---

## 3. RSI

- **Dùng để:** đo sức tăng so với sức giảm; trên 70 là quá mua, dưới 30 là quá bán.
- **Tham số mặc định:** 14 phiên.

### Công thức

| Bước | Công thức |
|------|-----------|
| Mức tăng | Nếu đóng cửa hôm nay > hôm qua: Mức tăng = phần chênh lệch; ngược lại = 0 |
| Mức giảm | Nếu đóng cửa hôm nay < hôm qua: Mức giảm = phần chênh lệch (số dương); ngược lại = 0 |
| TB tăng, TB giảm | Trung bình RMA 14 phiên của Mức tăng và của Mức giảm |
| RSI | 100 × TB tăng ÷ (TB tăng + TB giảm) |

### Biểu thức

```text
Gain[t]  = max(C[t] - C[t-1], 0)
Loss[t]  = max(C[t-1] - C[t], 0)
AvgGain  = RMA(Gain, 14)
AvgLoss  = RMA(Loss, 14)
RSI      = 100 * AvgGain / (AvgGain + AvgLoss)
```

---

## 4. MACD

- **Dùng để:** đo động lượng; MACD cắt lên Signal là tín hiệu tăng.
- **Tham số mặc định:** EMA nhanh 12, EMA chậm 26, Signal 9.

### Công thức

| Đường | Công thức |
|-------|-----------|
| MACD | EMA 12 phiên − EMA 26 phiên (của giá đóng cửa) |
| Signal | EMA 9 phiên của đường MACD |
| Histogram | MACD − Signal |

### Biểu thức

```text
MACD      = EMA(C, 12) - EMA(C, 26)
Signal    = EMA(MACD, 9)
Histogram = MACD - Signal
```

---

## 5. Aroon

- **Dùng để:** xem đỉnh, đáy gần nhất cách đây bao lâu; số càng gần 100 thì xu hướng đó càng mạnh.
- **Tham số mặc định:** 14 phiên.

### Công thức

| Đường | Công thức |
|-------|-----------|
| Aroon Up | 100 × (14 − Số phiên kể từ đỉnh cao nhất) ÷ 14 |
| Aroon Down | 100 × (14 − Số phiên kể từ đáy thấp nhất) ÷ 14 |

Đỉnh, đáy tìm trong **hôm nay và 14 phiên trước** (tức 15 phiên). Đỉnh nằm đúng hôm nay thì số phiên = 0, Aroon Up = 100.

### Biểu thức

```text
# Cửa sổ tìm kiếm: các phiên t-14 … t (15 phiên)
BarsSinceHigh = t - (phiên có H cao nhất trong cửa sổ)     # 0 … 14
BarsSinceLow  = t - (phiên có L thấp nhất trong cửa sổ)    # 0 … 14
AroonUp       = 100 * (14 - BarsSinceHigh) / 14
AroonDown     = 100 * (14 - BarsSinceLow) / 14
```

---

## 6. DMI

**DI+, DI−, DX**

- **Dùng để:** so phe mua (DI+) với phe bán (DI−); DX cho biết một phe áp đảo mạnh đến đâu.
- **Tham số mặc định:** 14 phiên.

### Công thức

| Bước | Công thức |
|------|-----------|
| Lực lên | Đỉnh hôm nay − Đỉnh hôm qua |
| Lực xuống | Đáy hôm qua − Đáy hôm nay |
| +DM | = Lực lên nếu Lực lên > Lực xuống và > 0; ngược lại = 0 |
| −DM | = Lực xuống nếu Lực xuống > Lực lên và > 0; ngược lại = 0 |
| TR | Số lớn nhất trong 3 số: (Đỉnh − Đáy hôm nay), trị tuyệt đối (Đỉnh hôm nay − Đóng cửa hôm qua), trị tuyệt đối (Đáy hôm nay − Đóng cửa hôm qua) |
| DI+ | 100 × RMA 14 phiên của +DM ÷ RMA 14 phiên của TR |
| DI− | 100 × RMA 14 phiên của −DM ÷ RMA 14 phiên của TR |
| DX | 100 × trị tuyệt đối (DI+ − DI−) ÷ (DI+ + DI−) |

### Biểu thức

```text
UpMove   = H[t] - H[t-1]
DownMove = L[t-1] - L[t]

DM_plus  = UpMove   nếu UpMove > DownMove và UpMove > 0,   ngược lại 0
DM_minus = DownMove nếu DownMove > UpMove và DownMove > 0, ngược lại 0

TR       = max(H[t] - L[t], abs(H[t] - C[t-1]), abs(L[t] - C[t-1]))

DI_plus  = 100 * RMA(DM_plus, 14)  / RMA(TR, 14)
DI_minus = 100 * RMA(DM_minus, 14) / RMA(TR, 14)
DX       = 100 * abs(DI_plus - DI_minus) / (DI_plus + DI_minus)
```

---

## 7. RVGI

- **Dùng để:** đo "sức sống" của xu hướng – xu hướng tăng thường đóng cửa cao hơn mở cửa. RVGI cắt lên Signal là tín hiệu tăng.
- **Tham số mặc định:** 10 phiên.

### Công thức

| Bước | Công thức |
|------|-----------|
| Thân nến làm mượt | [(C − O) hôm nay + 2 × (C − O) 1 phiên trước + 2 × (C − O) 2 phiên trước + (C − O) 3 phiên trước] ÷ 6 |
| Biên độ làm mượt | [(H − L) hôm nay + 2 × (H − L) 1 phiên trước + 2 × (H − L) 2 phiên trước + (H − L) 3 phiên trước] ÷ 6 |
| RVGI | Tổng 10 phiên của Thân nến làm mượt ÷ Tổng 10 phiên của Biên độ làm mượt |
| Signal | [RVGI hôm nay + 2 × RVGI 1 phiên trước + 2 × RVGI 2 phiên trước + RVGI 3 phiên trước] ÷ 6 |

### Biểu thức

```text
Body   = SWMA4(C - O)
Range  = SWMA4(H - L)
RVGI   = SUM(Body, 10) / SUM(Range, 10)
Signal = SWMA4(RVGI)
```

---

## 8. SuperTrend

- **Dùng để:** xác định xu hướng và đặt mức dừng lỗ động.
- **Tham số mặc định:** ATR 10 phiên, hệ số 3.

### Công thức

| Bước | Công thức |
|------|-----------|
| Giá giữa | (Đỉnh + Đáy) ÷ 2 |
| ATR | RMA 10 phiên của TR (TR xem mục [DMI](#6-dmi)) |
| Dải trên | Giá giữa + 3 × ATR. Chỉ được hạ xuống, không được nâng lên (trừ khi đóng cửa hôm qua đã vượt lên trên nó) |
| Dải dưới | Giá giữa − 3 × ATR. Chỉ được nâng lên, không được hạ xuống (trừ khi đóng cửa hôm qua đã thủng xuống dưới nó) |
| Đảo chiều | Đóng cửa vượt lên Dải trên → chuyển sang tăng; đóng cửa thủng Dải dưới → chuyển sang giảm |
| SuperTrend | Xu hướng tăng: = Dải dưới. Xu hướng giảm: = Dải trên |

### Biểu thức

```text
Mid        = (H + L) / 2
ATR        = RMA(TR, 10)
UpperBasic = Mid + 3 * ATR
LowerBasic = Mid - 3 * ATR

Upper[t] = UpperBasic[t]  nếu UpperBasic[t] < Upper[t-1] hoặc C[t-1] > Upper[t-1]
           Upper[t-1]     ngược lại
Lower[t] = LowerBasic[t]  nếu LowerBasic[t] > Lower[t-1] hoặc C[t-1] < Lower[t-1]
           Lower[t-1]     ngược lại

Đang giảm và C[t] > Upper[t]  →  chuyển sang tăng
Đang tăng và C[t] < Lower[t]  →  chuyển sang giảm

SuperTrend[t] = Lower[t]  nếu xu hướng tăng
                Upper[t]  nếu xu hướng giảm
```

---

## 9. Bollinger Bands

- **Dùng để:** đo biến động; dải co hẹp thường đi trước một đợt biến động mạnh.
- **Tham số mặc định:** 20 phiên, hệ số độ lệch chuẩn 2.

### Công thức

| Đường | Công thức |
|-------|-----------|
| Dải giữa | SMA 20 phiên |
| Độ lệch chuẩn σ | √[Tổng 20 phiên của (Giá đóng cửa − Dải giữa)² ÷ 20] |
| Dải trên | Dải giữa + 2 × σ |
| Dải dưới | Dải giữa − 2 × σ |

### Biểu thức

```text
Middle = SMA(C, 20)
Sigma  = sqrt( sum_{k=0..19} (C[t-k] - Middle[t])^2 / 20 )   # chia cho 20, không phải 19
Upper  = Middle + 2 * Sigma
Lower  = Middle - 2 * Sigma
```

---

## 10. VPVR

**Volume Profile Visible Range**

- **Dùng để:** xem khối lượng tập trung ở vùng giá nào trong đoạn biểu đồ đang xem.
- **Tham số mặc định:** 24 hàng giá, Value Area 70%.

### Công thức

| Bước | Công thức |
|------|-----------|
| Chiều cao 1 hàng | (Giá cao nhất − Giá thấp nhất của đoạn đang xem) ÷ 24 |
| Khối lượng mỗi hàng | Cộng khối lượng các phiên; khối lượng mỗi phiên chia đều theo đoạn Đỉnh–Đáy, phần nào rơi vào hàng nào thì cộng vào hàng đó |
| Mua / bán của mỗi hàng | Phần khối lượng của phiên tăng (Đóng cửa ≥ Mở cửa, như cột Khối lượng) là mua, của phiên giảm là bán; mua + bán = khối lượng hàng |
| POC | Giá giữa của hàng có khối lượng lớn nhất |
| Value Area | Bắt đầu từ hàng POC, lần lượt thêm hàng kề bên (trên hoặc dưới) có khối lượng lớn hơn, đến khi đủ 70% tổng khối lượng |
| VAH / VAL | Mép trên / mép dưới của Value Area |

### Biểu thức

```text
# MaxH, MinL: giá cao nhất / thấp nhất của đoạn biểu đồ đang xem
RowHeight = (MaxH - MinL) / 24

Với mỗi phiên i trong đoạn đang xem:
    Với mỗi hàng r giao với khoảng [L_i, H_i]:
        Vol[r] += V_i * (phần của [L_i, H_i] nằm trong hàng r) / (H_i - L_i)
        cộng cùng phần đó vào Buy[r] nếu C_i >= O_i, không thì vào Sell[r]

POC = giá giữa của hàng có Vol lớn nhất

VA = { hàng POC }
Lặp cho đến khi tổng Vol của VA >= 70% tổng Vol:
    so hàng ngay trên VA với hàng ngay dưới VA, thêm hàng có Vol lớn hơn vào VA

VAH = mép trên của VA
VAL = mép dưới của VA
```

Trên biểu đồ (người dùng chọn ngày 22/12/2026): mỗi hàng gồm phần mua màu xanh biển bám mép khung, nối tiếp phần bán màu vàng; hàng trong Value Area rõ hơn. POC là nét liền đỏ tươi, đậm hơn VAH / VAL. Tham số **Vị trí** chọn hồ sơ bám mép phải hay trái; trong nhóm chỉ báo mặc định bám trái để không che đường dự phóng.

---

## 11. Correlation Coefficient

- **Dùng để:** đo hai mã (ví dụ cổ phiếu X và VN-Index Y) có đi cùng chiều không. Kết quả từ −1 đến 1: gần 1 là cùng chiều, gần −1 là ngược chiều, gần 0 là không liên quan.
- **Tham số mặc định:** 20 phiên.

### Công thức

| Bước | Công thức |
|------|-----------|
| Độ lệch từng phiên | a = X − trung bình 20 phiên của X; b = Y − trung bình 20 phiên của Y |
| Hệ số r | Tổng 20 phiên của (a × b) ÷ √(Tổng 20 phiên của a² × Tổng 20 phiên của b²) |

### Biểu thức

```text
# Cửa sổ: 20 phiên gần nhất, k = 0 … 19
mX  = SMA(X, 20)[t]
mY  = SMA(Y, 20)[t]
a_k = X[t-k] - mX
b_k = Y[t-k] - mY
r   = sum(a_k * b_k) / sqrt( sum(a_k^2) * sum(b_k^2) )
```

---

## 12. Fibonacci

**Fibonacci thoái lui và mở rộng theo xu hướng**

- **Dùng để:** tìm vùng giá có thể điều chỉnh về (thoái lui) và mục tiêu giá tiếp theo (mở rộng).
- **Điểm mốc:**
  - `A` = điểm đầu sóng
  - `B` = điểm cuối sóng
  - `C` = điểm kết thúc nhịp điều chỉnh (trong mục này `C` **không** phải giá đóng cửa)

### Công thức

| Loại | Công thức | Tỷ lệ hay dùng |
|------|-----------|----------------|
| Thoái lui | Mức giá = B − Tỷ lệ × (B − A) | 0.236; 0.382; 0.5; 0.618; 0.786 |
| Mở rộng theo xu hướng | Mức giá = C + Tỷ lệ × (B − A) | 0.618; 1; 1.272; 1.618; 2.618 |

### Biểu thức

```text
Retracement(ratio) = B - ratio * (B - A)    ratio ∈ {0.236, 0.382, 0.5, 0.618, 0.786}
Extension(ratio)   = C + ratio * (B - A)    ratio ∈ {0.618, 1, 1.272, 1.618, 2.618}
```

### Ví dụ

Sóng tăng từ A = 20 lên B = 30, điều chỉnh về C = 26 (B − A = 10):

| Mức | Cách tính | Kết quả |
|-----|-----------|---------|
| Thoái lui 0.618 | 30 − 0.618 × 10 | 23.82 |
| Mở rộng 1.618 | 26 + 1.618 × 10 | 42.18 |

---

## 13. MFI

> Không có trong tài liệu gốc. Công thức Money Flow Index thông dụng.

- **Dùng để:** như RSI nhưng tính cả khối lượng; trên 80 là quá mua, dưới 20 là quá bán.
- **Tham số mặc định:** 14 phiên.

### Công thức

| Bước | Công thức |
|------|-----------|
| Giá điển hình | TP = (Đỉnh + Đáy + Đóng cửa) ÷ 3 |
| Dòng tiền | TP × Khối lượng |
| Dòng tiền vào, ra | Tổng 14 phiên của Dòng tiền ở các phiên TP cao hơn hôm qua (vào), thấp hơn hôm qua (ra). TP không đổi thì không tính |
| MFI | 100 × Dòng tiền vào ÷ (Dòng tiền vào + Dòng tiền ra) |

Giá trị đầu tiên ở phiên thứ 15, vì phiên đầu chưa có TP hôm qua. Không có dòng tiền nào thì để trống.

### Biểu thức

```text
TP       = (H + L + C) / 3
MF       = TP * V
MFin     = SUM(MF nếu TP[t] > TP[t-1], ngược lại 0, 14)
MFout    = SUM(MF nếu TP[t] < TP[t-1], ngược lại 0, 14)
MFI      = 100 * MFin / (MFin + MFout)
```

---

## 14. Vortex Indicator

> Không có trong tài liệu gốc. Công thức Vortex thông dụng (Botes, Siepman 2010).

- **Dùng để:** so lực đi lên (VI+) với lực đi xuống (VI−); VI+ cắt lên VI− là tín hiệu tăng.
- **Tham số mặc định:** 14 phiên.

### Công thức

| Bước | Công thức |
|------|-----------|
| Lực lên | \|Đỉnh hôm nay − Đáy hôm qua\| |
| Lực xuống | \|Đáy hôm nay − Đỉnh hôm qua\| |
| VI+ | Tổng 14 phiên của Lực lên ÷ Tổng 14 phiên của True Range |
| VI− | Tổng 14 phiên của Lực xuống ÷ Tổng 14 phiên của True Range |

### Biểu thức

```text
VM+  = abs(H[t] - L[t-1])
VM-  = abs(L[t] - H[t-1])
VI+  = SUM(VM+, 14) / SUM(TR, 14)
VI-  = SUM(VM-, 14) / SUM(TR, 14)
```

---

## 15. Psychological Line (PSY)

> Không có trong tài liệu gốc. Công thức người dùng đưa ngày 24/12/2026 (nhóm 3: Tâm lý thị trường).

- **Dùng để:** đo tâm lý qua tỷ lệ phiên tăng; từ 75 trở lên là hưng phấn, từ 25 trở xuống là bi quan.
- **Tham số mặc định:** N = 12 phiên, ngưỡng trên 75, ngưỡng dưới 25 (đều chỉnh được).

### Công thức

| Bước | Công thức |
|------|-----------|
| Phiên tăng | Giá đóng cửa hôm nay > giá đóng cửa phiên trước. Đứng giá không tính là tăng |
| PSY | 100 × số phiên tăng trong N phiên gần nhất ÷ N |

Giá trị đầu tiên cần N + 1 giá đóng cửa (phiên đầu chưa có phiên trước để so). Giá đi ngang thì PSY = 0. Hiển thị: đường xanh đậm, hai đường nét đứt tại ngưỡng trên và dưới.

### Biểu thức

```text
UP[t] = 1 nếu C[t] > C[t-1], ngược lại 0
PSY   = 100 * SUM(UP, N) / N
```

---

## 16. Ulcer Index (UI)

> Không có trong tài liệu gốc. Công thức người dùng đưa ngày 24/12/2026 (nhóm 3: Tâm lý thị trường).

- **Dùng để:** đo mức sụt giảm bình quân so với đỉnh gần nhất; trên ngưỡng là căng thẳng.
- **Tham số mặc định:** N = 10 phiên (đổi sang 14 thì gõ 14), ngưỡng 5.

### Công thức

| Bước | Công thức |
|------|-----------|
| Đỉnh | Giá đóng cửa cao nhất N phiên gần nhất, tính cả phiên hiện tại |
| Mức sụt | r = 100 × (Giá đóng cửa − Đỉnh) ÷ Đỉnh, tính riêng tại từng phiên |
| UI | Căn bậc hai của (tổng r² trong N phiên gần nhất ÷ N) |

Giá trị đầu tiên cần 2N − 1 giá đóng cửa. Giá đi ngang thì UI = 0. Hiển thị: đỏ khi UI > ngưỡng, xanh đậm khi UI ≤ ngưỡng, nét đứt tại ngưỡng. Đoạn nối hai phiên mang màu của phiên sau, như AmiBroker. Ví dụ VN30 tuần: đoạn 13/07 → 20/07/2026 đi từ 4,36 lên 5,20 tô đỏ. Ví dụ N = 5, giá đóng 100, 100, 100, 100, 100, 98, 96, 96, 98: r của 5 phiên cuối là 0, −2, −4, −4, −2, UI = √(40 ÷ 5) = 2,8284.

### Biểu thức

```text
PEAK[t] = HHV(C, N)
R[t]    = 100 * (C[t] - PEAK[t]) / PEAK[t]
UI      = SQRT(SUM(R^2, N) / N)
```

---

## 17. Bạch tuộc

> Không có trong tài liệu gốc. Người dùng nhờ tra công thức ngày 24/12/2026. Đây là mục **"Earth-2"** (ghi "Copyright 9Trading.com") trong code AFL AmiBroker người dùng Việt Nam chia sẻ: file `Earth-2.afl` ([kakata.vn, 19/12/2021](http://kakata.vn/help-code.t4716.html), trả lời câu hỏi xin "code chỉ báo bạch tuộc") và mục `Earth-2` trong file `CON BACH TUOT.afl` ([kakata.vn, 04/11/2023](http://kakata.vn/chia-se-code-amibroker-bat-day-hieu-qua-con-bach-tuot-trading-the-macd-ver-1-0-by-karthik-marar.t9387.html)). Hai file cùng công thức. Chuyển đúng từng dòng, giữ nguyên hằng số. Không phải "Octopus Indicator" của TradingView.

- **Dùng để:** xem thị trường đang "thắt" (các đường co về 0) hay đang "mở" (tách xa 0). Người dùng chia sẻ cách đọc: thắt lại rồi bắt đầu mở ra thì dễ đảo chiều tăng, nên xem cùng RSI. Đây là cách đọc của người chia sẻ, chưa được kiểm định.
- **Tham số mặc định:** 15 phiên cho cặp trong, 10 phiên cho cặp ngoài, 27 phiên cho chấm xanh (AFL không có ô chỉnh; web cho chỉnh ba số này, mặc định giữ đúng AFL).

### Công thức

| Phần | Công thức (AFL) | Nói dễ hiểu |
|------|-----------------|-------------|
| VAR2 | (Cao + Thấp + 2 × Đóng) ÷ 4 | Giá đại diện của phiên, nặng về giá đóng cửa |
| Cặp trong, đường trên (B) | EMA((VAR2 − LLV(VAR2, 15)) ÷ (HHV(Thấp, 15) − LLV(VAR2, 15)), 2) × 38 | VAR2 đang cách đáy 15 phiên bao xa. Mẫu số dùng giá **thấp** cao nhất 15 phiên, đúng như AFL |
| Cặp trong, đường dưới (bot1) | (−EMA(…, 2) + 0,01) × 38 | Gần như đối xứng với đường trên: hai đường luôn cộng lại bằng 0,38 |
| VAR22 | (Đóng − LLV(Thấp, 10)) ÷ (HHV(Cao, 10) − LLV(Thấp, 10)) × 100 | Giá đóng nằm ở đâu trong biên độ 10 phiên (0 – 100), như Stochastic %K |
| VAR33, VAR44 | EMA(VAR22, 10); EMA(VAR33, 10) | Làm mượt hai lần |
| VAR55 | 3 × VAR33 − 2 × VAR44 | Bớt độ trễ của đường đã làm mượt |
| Cặp ngoài (BridgeT) | EMA(EMA(VAR55, 5), 1) = EMA(VAR55, 5); vẽ BridgeT và −BridgeT | Thang khoảng −100 tới 100 |
| Màu cặp ngoài | Hồng tím khi BridgeT > BridgeT phiên trước, xanh khi không | Đi lên = đang mở, đi xuống = đang thắt |
| trend | 5 × EMA(K27, 5) − 3 × EMA(EMA(K27, 5), 3) − EMA(EMA(EMA(K27, 5), 3), 2), K27 như VAR22 nhưng 27 phiên | |
| Chấm xanh (Buy1) | trend cắt lên 5: hôm nay > 5, hôm qua ≤ 5. Chấm tại mức 0 | |
| VARA1 | Mẫu giá đóng 4 – 6 phiên: giảm rồi nhích lên (điều kiện AND, OR đúng như AFL) | |
| VARA4, VARA5 | VARA4 = EMA(%K 5 phiên, 4); VARA5 = EMA(0,66699999 × VARA4 phiên trước + 0,333 × VARA4, 2) | Giữ nguyên 0,66699999 và 0,333 như AFL |
| Cột xanh (Buy2) | 30 khi VARA1, VARA5 < 24 và Mở cửa < MA(Đóng, 20); không thì 0 (web để trống, cột 0 không thấy). Vẽ cột +30 và −30 | Hay hiện sau đoạn thắt |

Màu theo AFL và mô tả của người dùng: cặp trong đỏ (màu 4), cặp ngoài hồng tím hoặc xanh, cột và chấm xanh lá (màu 8). AFL bản `Earth-2.afl` vẽ cặp ngoài một màu (màu 7); bản `CON BACH TUOT.afl` đổi màu theo điều kiện BridgeT > BridgeT phiên trước (xanh, vàng). Web dùng điều kiện đó với hai màu hồng tím và xanh, theo mô tả "đổi từ xanh nước biển sang hồng" của người dùng AmiBroker. Đổi màu được ở ⚙. Như đường UI, đoạn nối mang màu của phiên sau.

Chỗ chia cho 0 (giá đi ngang cả cửa sổ) để trống, đường làm mượt tính lại từ đầu sau chỗ trống. EMA đầu tiên là SMA như các chỉ báo khác của web; AmiBroker có thể khởi tạo khác, chỉ ảnh hưởng vài chục nến đầu.

Đối chiếu ảnh AmiBroker VN30 tuần ngày 24/12/2026, nến đóng 1681,39 (ảnh chụp lúc 9h36: theo nến 1 phút DNSE, giá chạm 1681,39 khi đáy trong ngày nằm giữa 1679,51 và 1679,77):

| Đường | Ảnh AmiBroker | Web, nến DNSE (đáy tuần 1679,68) | Web, nến VNDirect |
|-------|---------------|----------------------------------|-------------------|
| Cặp trong | 0,33948 và 0,0405 | 0,33948 và 0,04052 | 0,33335 và 0,04665 |
| Cặp ngoài | ±1,33189 | ±1,33189 | từ ±1,48 trở lên |

Công thức khớp AmiBroker tới 5 chữ số khi dùng cùng dữ liệu (test "Đối chiếu AmiBroker" trong `tests/js/indicators.test.js`). Chỗ khác là giá cao, thấp của chỉ số: DNSE và AmiBroker của người dùng giống nhau; VNDirect và TradingView ghi giá thấp thấp hơn ở phần lớn phiên (ví dụ 24/12/2026: 1657,81 so với 1661,39 của DNSE). Từ 24/12/2026 (người dùng chọn), trang biểu đồ lấy nến ngày của chỉ số từ DNSE nên Bạch tuộc trên web khớp AmiBroker; DNSE lỗi thì lùi về VNDirect và ghi chú dưới biểu đồ ghi "Nguồn: VNDirect". PSY và UI chỉ dùng giá đóng cửa nên nguồn nào cũng khớp.

### Biểu thức

```text
VAR2    = (H + L + 2*C) / 4
E       = EMA((VAR2 - LLV(VAR2,15)) / (HHV(L,15) - LLV(VAR2,15)), 2)
B       = E * 38
BOT1    = (-E + 0.01) * 38
VAR22   = (C - LLV(L,10)) / (HHV(H,10) - LLV(L,10)) * 100
VAR33   = EMA(VAR22, 10);  VAR44 = EMA(VAR33, 10)
BRIDGET = EMA(3*VAR33 - 2*VAR44, 5)            ; vẽ BRIDGET và -BRIDGET
K27     = (C - LLV(L,27)) / (HHV(H,27) - LLV(L,27)) * 100
TREND   = 5*EMA(K27,5) - 3*EMA(EMA(K27,5),3) - EMA(EMA(EMA(K27,5),3),2)
BUY1    = CROSS(TREND, 5)                      ; chấm tại 0
VARA4   = EMA((C - LLV(L,5)) / (HHV(H,5) - LLV(L,5)) * 100, 4)
VARA5   = EMA(0.66699999*REF(VARA4,-1) + 0.333*VARA4, 2)
BUY2    = IF(VARA1 AND VARA5 < 24 AND O < MA(C,20), 30, 0)   ; cột +30 và -30
```

---

## Phụ lục: Chỉ báo chỉ dùng trong bộ lọc

> Không có trên biểu đồ, chỉ có bản Python ở `app/services/indicators.py` (thêm ngày 25/12/2026 cho bộ lọc, xem [bo-loc-va-tin-hieu.md](bo-loc-va-tin-hieu.md)). Các chỉ báo khác của bộ lọc dùng đúng công thức các mục trên và đã đối chiếu với bản JavaScript (`tests/test_filters.py`).

| Chỉ báo | Tham số mặc định | Biểu thức |
|---|---|---|
| Stochastic chậm | 14, 3, 3 | `%K thô = 100 * (C - LLV(L,n)) / (HHV(H,n) - LLV(L,n))` (biên độ 0 thì 50); `%K = SMA(%K thô, 3)`; `%D = SMA(%K, 3)` |
| ADX | 14 | `ADX = RMA(DX, n)`, DX như [DMI](#6-dmi) |
| ATR | 14 | `ATR = RMA(TR, n)` |
| OBV | — | `OBV[t] = OBV[t-1] + V` nếu `C > C[t-1]`, `- V` nếu `C < C[t-1]`, giữ nguyên nếu bằng; phiên đầu 0 |
| CMF | 20 | `hệ số = ((C - L) - (H - C)) / (H - L)` (H = L thì 0); `CMF = SUM(hệ số * V, n) / SUM(V, n)`, từ −1 tới 1 |
| %B Bollinger | 20, 2 | `%B = 100 * (C - dải dưới) / (dải trên - dải dưới)`: 0 ở dải dưới, 100 ở dải trên (thêm 26/12/2026) |
| Bollinger mở rộng | 20, 2 | độ rộng `(trên - dưới) / giữa` phiên cuối ≥ k lần độ rộng nhỏ nhất N phiên trước |
| Phân kỳ | RSI 14 / MFI 14 / MACD | đáy (đỉnh) xoay 3 nến hai bên của giá trong `lookback` phiên: hai đáy gần nhất, giá đáy sau thấp hơn mà chỉ báo cao hơn là phân kỳ tăng (đỉnh: ngược lại); đáy sau cách phiên cuối ≤ `within` phiên |
| Sức mạnh giá RS | 63/126/189/252 phiên | `điểm = 0,4 * %thay đổi 63 phiên + 0,2 * (%126 + %189 + %252)`; xếp hạng `1 + 98 * thứ tự / (số mã - 1)` trong mọi cổ phiếu đủ 252 phiên |
| Mạnh hơn VN-Index | 20 | `% thay đổi n phiên của mã - % thay đổi của VN-Index`, trên n + 1 phiên chung (ghép theo ngày) |

Bản Python của chỉ báo có trên biểu đồ, thêm 26/12/2026 cho bộ lọc: WMA (`wma`, trọng số n…1 như `TA.wma`, trượt O(n)), MA theo
loại SMA/EMA/WMA/RMA (`ma`), Tương quan (`correlation`, như [correlation.js](../app/static/js/indicators/correlation.js)), Bạch tuộc
(`bachtuoc`, như mục 17; đối chiếu AmiBroker VN30 tuần 24/12/2026: |cặp ngoài| 1,33189, cặp trong 0,04052, `tests/test_filters.py`).
Sửa công thức bên JavaScript thì sửa cả bản Python.

### Điểm mua Ichimoku Trịnh Phát (trang Tín hiệu)

> Theo tài liệu đào tạo ITP (người dùng gửi 26/12/2026), người dùng chốt cách đọc cùng ngày. Code: `app/services/ichimoku_tp.py`
> (hằng số ở `DEFAULTS`), tiêu chí `ichimoku_tp` của bộ lọc. Tenkan = MID(9), Kijun = MID(17), Span A = (Tenkan + Kijun) / 2 và
> Span B = MID(26) dịch 26 nến tới trước, Chikou = C dịch 26 nến lùi, DG65 = MID(65), DG129 = MID(129), MID(n) = (HHV(H, n) +
> LLV(L, n)) / 2. Ao sen = vùng giữa Tenkan và Kijun. Khoảng cách đo bằng ATR14 ở phiên đang xét. Số đo: [bo-loc-va-tin-hieu.md](bo-loc-va-tin-hieu.md) mục 5.

| Phần | Biểu thức |
|---|---|
| 2 kiếm chập | `Tenkan = Kijun` (trùng hẳn, người dùng chọn) |
| Dao găm phẳng | DG giữ nguyên giá ≥ 5 phiên liền |
| Mây / ao sen dày | Bề dày ≥ 1 ATR |
| Chikou thoáng (bắt buộc) | Ở vị trí Chikou (t − 26) và 5 vị trí kế tiếp: không có mây / ao sen dày nào có đỉnh trên Chikou và đáy ≤ Chikou + 1 ATR, không có dao găm phẳng trong (Chikou, Chikou + 1 ATR] |
| Mua tại dao găm | Chạm: `L ≤ DG + 0,25 ATR`, `C ≥ DG − 0,25 ATR`, DG phẳng, `HHV(H, 20 phiên trước) − DG ≥ 5 ATR` (rơi mạnh). Mua ngay phiên chạm. Cắt lỗ: đóng cửa dưới `DG × 0,96` |
| Song kiếm hợp bích | 2 kiếm chập ở phiên trước; phiên này đóng cửa vượt đỉnh xoay gần nhất (N = 3, đã biết) lần đầu; Tenkan và Kijun không giảm, ít nhất một đường tăng. Cắt lỗ: đáy nền `LLV(L)` từ đỉnh tới phiên trước; thoát khi đóng cửa dưới Kijun |
| Vượt mây | Trong 3 phiên gần nhất có phiên C vượt lên trên `max(đỉnh mây, đỉnh ao sen)` ở vị trí Chikou (phiên trước còn ≤), nay vẫn ở trên. Thoát khi C dưới đỉnh mây ở vị trí Chikou (Chikou chui mây) |
| Breakout | Song kiếm hợp bích mà 2 kiếm chập suốt nền (từ đỉnh tới phiên trước, ≥ 5 phiên) và C trên mây, ao sen ở vị trí Chikou. "Mạnh" khi `DG65 = Kijun` (theo ngưỡng 2 kiếm chập) và DG65 không giảm. Cắt lỗ, thoát như song kiếm |
| Cường độ yếu | Chạm (trong 10 phiên gần nhất): `Kijun − Tenkan ≥ 2 ATR`, giá chạm dao găm phẳng hoặc đỉnh mây dày như trên. Mua ở phiên đầu tiên có một tín hiệu đảo chiều (RSI vượt lên 30, MFI vượt lên 20, MACD cắt lên Signal, giá trở lại trong BB dưới, DI+ cắt lên DI−, Aroon Up cắt lên Down, SuperTrend (12, 2) đảo tăng, RVGI 10 cắt lên Signal, VI+ cắt lên VI− (12)); đóng cửa thủng cắt lỗ trước đó thì bỏ. Cắt lỗ: dưới hỗ trợ 4% |
| Không còn dao găm kháng cự (bước 4) | Song kiếm, vượt mây, breakout chỉ tính khi `C > DG65` và `C > DG129` (thêm 26/12/2026 sau khi đo, `DEFAULTS["roof"]`) |
| Mục tiêu (luôn đặt) | Mốc gần nhất phía trên C của bậc đầu tiên có mốc: (1) cản cứng = vùng ≥ 2 đỉnh / đáy xoay (N = 3, đã biết, trong 250 phiên) gom trong 0,5 ATR, lấy mép dưới vùng; hoặc DG65 / DG129 > C; (2) đỉnh xoay > C, hoặc `HHV(H, 250)` > C (không tính nến đang xét); (3) nhịp đo = `P + (P − LLV(L) từ P)` với P là đỉnh xoay gần nhất đã vượt, nếu ≤ C thì `C + (P − LLV(L))`. Giá chạm mục tiêu thì bán 1/2 ở mục tiêu; phần còn lại bán khi có tín hiệu thoát của chiến lược, dao găm / cường độ yếu thêm `C < Kijun` sau khi đã bán 1/2. Lời / lỗ = `(giá bán 1/2 + giá) / 2 ÷ giá vào − 1`. Trang Tín hiệu (26/12/2026) không dùng cắt lỗ của từng chiến lược ở trên mà cắt lỗ chung `giá vào × 0,96` làm tròn bước giá (HOSE < 10.000: 10, < 50.000: 50, còn lại 100; HNX, UPCoM 100), giá chạm là bán |
| Chiến lược chính | Mã đạt nhiều chiến lược: theo thứ tự breakout, song kiếm, vượt mây, dao găm, cường độ yếu |

### Điểm mua khác của bộ lọc, mục gia tăng

> Người dùng chốt ngày 26/12/2026. Code: `app/services/trade_levels.py` (mốc, ngưỡng), `filter_criteria.py` mục "entry" (tiêu chí).
> Đỉnh/đáy xoay N = 3 như Price Action (`price_action.pivots`). Ngưỡng là giá trị khởi điểm, chưa đo tỉ lệ thắng. Từ 26/12/2026
> trang Tín hiệu không dùng năm điểm mua này nữa (chỉ Ichimoku ở trên); cắt lỗ, cản, mục tiêu dưới đây còn dùng cho mục gia tăng.

| Mốc / tiêu chí | Biểu thức |
|---|---|
| Trendline dưới | Nối hai đáy xoay gần nhất trong 120 phiên, đáy sau cao hơn đáy trước; còn hiệu lực khi chưa phiên nào (sau đáy thứ hai) đóng cửa dưới đường |
| Chạm trendline có lực đỡ | `L ≤ đường + 0,25 * ATR14`, `C ≥ đường`, `(C - L) / (H - L) ≥ 0,5` |
| Hỗ trợ cứng | Mọi đỉnh và đáy xoay trong 250 phiên, gom các mốc cách nhau ≤ 0,5 ATR14; vùng có ≥ 2 mốc là hỗ trợ cứng, giá = trung bình các mốc |
| Giảm mạnh về hỗ trợ cứng | `HHV(H, 10) - L ≥ 3 * ATR14`, `L ≤ vùng + 0,25 * ATR14`, `C ≥ vùng`, `(C - L) / (H - L) ≥ 0,5` |
| Đang rơi, dòng tiền vào | Phiên trước: `C < SMA(C, 20)` và `HHV(H, 10) - C ≥ 2 * ATR14`; phiên cuối: `V ≥ 1,5 * TB20`, `C > O`, đóng ở nửa trên biên độ |
| Rơi mạnh về dao găm | `DG = (HHV(H, n) + LLV(L, n)) / 2`, n = 65 hoặc 129; `HHV(H, 10) - L ≥ 3 * ATR14`, `L ≤ DG + 0,25 * ATR14`, `C ≥ DG`, `(C - L) / (H - L) ≥ 0,5`, DG dưới đỉnh 10 phiên |
| Outband dưới | Đóng cửa dưới dải Bollinger dưới (20, 2), tiêu chí `bb_position` |
| Mua gia tăng | `V ≥ 4 * TB20` và nến mạnh: tăng ≥ 3%, đóng ở 30% trên cùng biên độ |
| VPVR (bản Python) | Như [VPVR](#10-vpvr), 120 phiên, 50 hàng, Value Area 70%; vùng giao dịch nhiều = hàng có KL ≥ 1,5 lần trung bình các hàng và là đỉnh cục bộ |
| Cắt lỗ (mục gia tăng, mục cũ) | `giá vào - 2 * ATR14 lúc báo` |
| Cản | Đỉnh xoay, đỉnh 52 tuần, mép dưới order block / FVG giảm của SMC, VPVR POC / VAH / vùng giao dịch nhiều, DG65, DG129, Kijun (17), hai mép mây ở nến cuối (Senkou A = (Tenkan 9 + Kijun 17) / 2 và Senkou B = MID(26), cả hai tính 26 phiên trước), BB trên |
| Mục tiêu mua gia tăng | Cản thấp nhất mà `≥ giá vào + 1,5 * 2 * ATR14` (cản gần hơn bỏ qua); không có thì đúng mức đó |

---

## Phụ lục: Ichimoku dự phóng

> Không có trong tài liệu gốc. Code ở `app/static/js/indicators/ichimoku-forecast.js`, cùng công thức với `ichimoku_forecast/mo_phong_backtest.py` (bản có backtest). Giải thích dễ hiểu về kịch bản giá: [Kịch bản giá](ly-thuyet-duong-gia-du-phong.md).

- **Dùng để:** xem các đường Ichimoku có thể đi tới đâu, giá dễ chạm vùng nào trước, và đang có chỗ đỡ, chỗ cản nào. Để tham khảo, không phải tín hiệu mua bán.
- **Tham số mặc định:** giống [Ichimoku Trịnh Phát](#1-ichimoku-trịnh-phát): Tenkan **9**, Kijun **17**, Senkou B **26**, dịch mây 26, Chikou 26, dao găm 65 và 129 (trên web từ 22/12/2026, trước đó 17 – 26 – 52; trang backtest vẫn chạy 17 – 26 – 52 nên các số đo trong phụ lục này là của bộ đó). Cùng màu với Ichimoku Trịnh Phát: Tenkan xanh biển, Kijun nâu đỏ, Chikou xanh lá (đậm nhất), DG65 vàng, DG129 cam. **Dự phóng 10 nến** (H, chỉnh được 1 – 26; trước 20/12/2026 là 26), dùng chung cho mọi đường, kịch bản giá và các khả năng; mây dự phóng 10 nến, không dài hơn H; mây mỏng khi dày dưới 1 ATR; các mốc của một vùng cách nhau tối đa 0,5 ATR.
- `ATR` = RMA(TR, 14). Mọi khoảng cách đều đo bằng ATR ở nến cuối. `h` = số nến tính từ nến cuối.

### Công thức

**Các đường Ichimoku**

| Phần | Công thức | Ghi chú |
|------|-----------|---------|
| Tenkan, Kijun: mô phỏng | Lấy 100 đoạn giá cũ dài H nến (cách nhau 2 nến) và bản lật ngược của chúng, tính bằng ATR, đặt vào giá hiện tại. Tính MID(n) trên từng đoạn rồi lấy **trung vị có trọng số** | Bản lật ngược để không nghiêng sẵn về phía nào. Dưới 30 đoạn thì dùng cách nới đỉnh/đáy |
| Mây cản | Trọng số mỗi đoạn = e^(−0,2 × d), d = đoạn đó phải đi sâu vào mây phía trước bao nhiêu ATR | Mây dày: đường nghiêng ra xa mây (bật lại). Mây mỏng, khe mây: gần như không cản. Trong 10 nến lực đẩy rất nhẹ, xem số đo bên dưới. 0,2 là mức mạnh nhất mà sai số chưa tăng |
| Nới đỉnh/đáy | `giá + [E(a) − E(b)] ÷ 2` | a, b = khoảng cách từ giá tới đỉnh cao nhất, đáy thấp nhất của n − h nến cũ còn trong cửa sổ. h ≥ n thì bằng giá hiện tại |
| E(x) | Trung bình của max(x, s × \|Z\|) = `x·erf(x ÷ s√2) + s·√(2 ÷ π)·e^(−x² ÷ 2s²)`, s = 0,4 × ATR × √h | Đỉnh/đáy mới cách giá một đoạn ngẫu nhiên cỡ s, Z là biến chuẩn |
| Phần đà | MID(n) tính trên giá theo đà − MID(n) tính trên giá đứng yên | Giá theo đà = giá đóng cửa + a × (0,9 + 0,9² + … + 0,9ʰ), a = độ dốc hồi quy 20 nến |
| Senkou B, DG65, DG129 | Nới đỉnh/đáy + ½ phần đà | |
| Senkou A | (Tenkan + Kijun) ÷ 2 | |
| Mây dự phóng | 10 nến, nối sau 26 nến mây đã biết | Tới nến +36; chỉnh được trong cài đặt |

Mọi đường vẽ đậm 10 nến đầu, từ nến 11 nhạt và mảnh hơn. Đậm ở đây là theo tầm 10 nến người dùng chọn, không phải theo độ tin cậy: rê chuột vào đường để xem đường đó đáng tin tới nến thứ mấy.

Nét vẽ (người dùng chọn ngày 24/12/2026): các đường trên là trung vị nên đổi từ từ, nối từng nến thì thành đường cong. Nét vẽ đi ngang, chỉ bẻ chéo một nến ở nến h mà MID(n) đổi ngay cả khi giá đứng yên: đỉnh hoặc đáy của n − h nến cũ còn trong cửa sổ khác ở nến h − 1, hoặc h = n (cửa sổ hết nến cũ). Senkou A bẻ ở nến đổi của cả Tenkan và Kijun. Giữa hai nến đổi mà số vẫn trôi quá 3 px thì vẽ một đoạn chéo, ngang rồi chéo, hoặc chéo rồi ngang, lệch số tính ra không quá 6 px. Chỉ đổi nét vẽ, con số dự phóng và độ tin cậy giữ nguyên.

**Kịch bản giá (hai đường trắng)**

Hai kịch bản: giá chạm vùng phía trên trước, hoặc vùng phía dưới trước. Dùng chung 200 đoạn mô phỏng (100 đoạn giá cũ và bản lật ngược) và trọng số mây cản của Tenkan, Kijun ở trên.

| Bước | Công thức | Ghi chú |
|------|-----------|---------|
| Mốc ưu tiên (1 hoặc 0,5 điểm) | Kijun của 5 khung; khe mây hoặc mây mỏng của 5 khung, lấy ở giữa khe. Mốc của ba khung ưu tiên 1 điểm, khung khác 0,5 điểm. Ba khung ưu tiên: H dưới 18 nến lấy khung đang xem và hai khung nhỏ hơn liền kề, từ 18 nến lấy khung đang xem và hai khung lớn hơn liền kề; thiếu thì bù ở đầu hoặc cuối dãy 1 giờ, 4 giờ, Ngày, Tuần, Tháng (đang xem Ngày: tầm 10 nến là 1 giờ, 4 giờ, Ngày; tầm 26 nến là Ngày, Tuần, Tháng). Khung phút, giây xét như 1 giờ | Kijun của khung đang xem tính lại trên từng đoạn mô phỏng: chạm khi giá gặp nó mà nó còn cách giá hiện tại từ 0,25 ATR về phía đó. Chỉ dùng khi đang cách giá từ √(H ÷ 26) ATR. Kijun này luôn 1 điểm |
| Mốc khác (0,25 điểm mỗi mốc) | DG65, DG129; Senkou B ở chỗ mây phía trước dày từ 1 ATR; đỉnh hoặc đáy cũ gần nhất và vùng phân phối giá gần nhất ở mỗi phía, trong 129 nến; hai dải Bollinger (20, 2) | Vùng phân phối giá: chia khoảng giá của 129 nến thành 24 bậc, lấy bậc có khối lượng từ 1,5 lần trung bình |
| Vùng | Các mốc cách nhau không quá 0,5 ATR gom thành một vùng; điểm v = tổng điểm các mốc | Chỉ lấy mốc cách giá từ √(H ÷ 26) tới 8 × √(H ÷ 26) ATR: 10 nến là **0,62 – 4,96**, 26 nến là 1 – 8. Quãng giá đi được tỉ lệ với căn bậc hai của số nến; đo với H = 5, 10, 15, 20, 26 thì xác suất đều khớp. Mức của vùng là mép gần giá nhất |
| Vùng đích mỗi phía | Vùng có khe mây hoặc mây mỏng đứng trước mọi vùng khác: trong các vùng đó lấy vùng có (điểm phần mây) × (tổng trọng số các đoạn chạm vùng) lớn nhất. Không vùng nào có mây thì lấy vùng có v × (tổng trọng số các đoạn chạm vùng) lớn nhất | Người dùng chọn ngày 22/12/2026: đích là chỗ nhiều khung có mây mỏng hoặc khe mây, Kijun cùng chỗ thì vùng nặng điểm hơn. Trendline vẽ tay đứng cùng hàng với vùng mây. Không có mốc nào thì lấy mức cách giá max(√(H ÷ 26) ATR, nửa bề rộng dải Bollinger) |
| Giá đã qua Kijun | Mỗi khung ưu tiên có Kijun ở phía ngược lại, cách giá 0,25 tới 8 × √(H ÷ 26) ATR: vùng mây phía này thêm 0,5 điểm vào v | Cách đọc của người dùng: giá vượt Kijun rồi hướng về mây thì đáng tin hơn. Đo thì không giúp (xem phần đo luật chọn đích) |
| Xếp loại từng đoạn | Chạm vùng trên trước, vùng dưới trước, hoặc không chạm bên nào trong H nến | Chạm cả hai trong một nến thì theo giá đóng cửa của nến đó |
| Ưu tiên | Trọng số đoạn × e^(0,1 × min(3, v)), v là điểm của vùng mà đoạn đó chạm trước | Tenkan, Kijun lấy trung vị bằng đúng trọng số này nên nghiêng cùng phía |
| Xác suất | P(phía này) = C × [½ × N + ½ × D]. C = tỉ lệ trọng số các đoạn có chạm một bên; N = phần của phía này trong số đó; D = khoảng cách vùng bên kia ÷ tổng hai khoảng cách | 1 − C là khả năng không chạm vùng nào. Chỉ đếm (bỏ D) thì số báo ra quá tự tin |
| Số nến tới đích | Trung vị có trọng số của nến chạm đầu tiên | |
| Kịch bản chính | Phía có xác suất lớn hơn; không có nếu khả năng không chạm vùng nào còn lớn hơn | Độ tin cậy: từ 70% là cao, từ 60% là khá, dưới nữa là thấp. Khung Tháng luôn ghi thấp vì số báo ra cao hơn thực tế |

Kịch bản chạm vùng chỉ ghi ở chú thích (dòng "Chạm vùng trước"), không vẽ. Mã có dưới 30 đoạn giá cũ (83 nến khi H = 10) thì không có kịch bản.

**Mũi tên giá** (đường trắng, từ 25/12/2026; trước đó là mũi tên tới đích của kịch bản chạm vùng). `mo_phong_backtest.py` có cùng công thức (`destinations`, `arrows_of`, test đối chiếu số với web); trang kết quả chấm mũi tên trên giá đóng cửa thật ở nến 26.

| Bước | Cách tính | Ghi chú |
|---|---|---|
| Giá cuối mỗi đoạn | c = giá + ATR × (giá đóng cửa ở nến H của đoạn, tính bằng ATR), cùng trọng số cuối như trên | |
| Điểm của mức X | Tổng trọng số các đoạn có \|c − X\| ≤ tol × c, chia tổng trọng số. tol mặc định 3% | Đúng định nghĩa "trúng": giá thật phiên H trong ±tol quanh X |
| Mũi tên chính | X điểm cao nhất trong vùng vận động ở nến H. Chỉ cần thử điểm giữa các mốc c × (1 ± tol) liền nhau nên tìm được đúng cực đại; nhiều mức bằng điểm thì lấy mức giữa | Luôn nằm trong vùng vận động |
| Mũi tên phụ | X điểm cao nhất kế tiếp mà khoảng trúng [X ÷ (1 + tol), X ÷ (1 − tol)] không chồng mũi tên trước; tối đa `arrows` mũi tên (mặc định 3), vẽ khi từ `least`% (mặc định 10%). % hiện ra = min(số thô, % mũi tên chính) | Số thô trung bình đã khớp (báo ~20% thì trúng ~20%). Lần số thô vượt % đã hiệu chỉnh của mũi tên chính thì mũi tên chính vẫn trúng nhiều hơn (H = 20: 20,8 so với 19,0/100); hạ về bằng làm % sát thật hơn ở mọi tầm, cả 2024–2026 |
| Hiệu chỉnh | Chỉ mũi tên chính, khung Ngày, tol 3%: a + b × số thô, giới hạn 1–99%. H = 5: giữ số thô; H = 10: 0,040 + 0,763p; H = 15: 0,057 + 0,674p; H = 20: 0,045 + 0,618p; giữa các mốc nội suy, trên 20 dùng hệ số của 20 | Khớp trên 2020–2023, kiểm trên 2024–2026: số thô ở H ≥ 10 cao hơn thực tế. Hiệu chỉnh H = 5 và mũi tên phụ làm số kém đi nên không dùng |
| Nét vẽ | Đi thẳng từ giá hiện tại tới X ở nến H. Mũi tên chính nét đứt đậm (10 nến đầu đậm, sau nhạt); mũi tên phụ mảnh, nhạt dần (độ đậm 1; 0,7; 0,5; 0,35). Đầu mũi tên ghi xác suất làm tròn 5% | |

Đo 120 mã khung Ngày 2020–2026, cứ 10 phiên đo một lần (19.169 lần mỗi tầm): mũi tên chính trúng ±3% ở 50 / 35 / 29 / 23% sau H = 5 / 10 / 15 / 20, coi như giá đứng yên trúng 50 / 36 / 30 / 25%, tức **không hơn đoán giá đứng yên**; ít nhất một mũi tên trúng 72 / 65 / 60 / 53%; vùng vận động 80% chứa giá thật 79–80%.

**Dự đoán AI: dự phóng cung cầu** (từ 26/12/2026, người dùng chọn: dự phóng theo quy luật cung cầu, đọc biểu đồ bằng SMC, kiểm lại bằng Ichimoku Trịnh Phát, có xác suất, không dùng giả định đã đo và loại; chỉ có trên trang `mo_phong_backtest.py`, tính sẵn bằng Python ở `ai_of`, quy luật và mốc ở `ichimoku_forecast/cung_cau.py`, chưa vẽ trên web).

| Phần | Cách tính | Ghi chú |
|---|---|---|
| Tầm N | Chọn ở ⚙ Dự đoán: 5 / 10 / 15 / 20 / 26 nến, mặc định 26 | |
| Hướng | 20 quy luật cung cầu (`cung_cau.RULES`), mỗi quy luật một cặp điều kiện từ RSI 14, MFI 14, Bollinger 20, kênh hồi quy 20, vùng giá trị 60 phiên, nền 20 phiên, nến xả khối lượng, hiệu suất 20 phiên, upthrust, hỗ trợ cứng, dao găm và xu hướng Ichimoku Trịnh Phát, Chikou; phần lớn kèm mây tuần cùng chiều (giá đóng cửa tuần đã đóng so với mây 9-26-52 dịch 26 tuần, như học máy Kaizen). Từ hai quy luật cùng chiều là mức tin 2, một quy luật là mức 1; không có quy luật nào mà học máy Kaizen tin cao cùng chiều mây tuần cũng là mức 1; còn lại là cân bằng (mức 0) | Chọn trên 2014–2019 (≥ 58%, ≥ 100 lần), giữ khi 2020–2022 ≥ 62%, kiểm một lần trên 2023–2026; dưới 55% ở 2023–2026 thì bỏ. Chỉ khung Ngày (`AI_FRAME`) |
| Mục tiêu | Ichimoku Trịnh Phát: lên = `target_of` (cản cứng > đỉnh gần nhất > nhịp đo), xuống = `support_of` (hỗ trợ cứng hoặc dao găm > đáy gần nhất > nhịp đo xuống). Mây dày ≥ 1 ATR hoặc vật cản chặn Chikou nằm giữa thì dừng ở đó | |
| Lộ trình (`ai_route`) | Đi thẳng tới mục tiêu với tốc độ nhịp đẩy SMC của mã (`leg_pace`, 300 nến); mây tuần cùng chiều thì đi tiếp tới mục tiêu kế tiếp, không thì đứng. Không có mục tiêu: đi một quãng nhịp đẩy. Cân bằng: đường đứng yên. Mỗi chặng uốn smoothstep | Đã đo và bỏ: về vùng ngược chiều gần trước (giá chạm vùng đó trước 38–40%, đi ngẫu nhiên 48%), tới mục tiêu thì lùi (56% vẫn vượt mục tiêu), cân bằng thì về mốc gần rồi quay lại (kém đi ngẫu nhiên) |
| Mốc bên kia | Mốc cung cầu gần nhất ngược chiều, cách giá từ 0,25 ATR: OB/FVG (`price_action.zones`), Kijun, mép mây, dao găm, hỗ trợ/cản cứng (`trade_levels.hard_supports`) | |
| Dải | Đối xứng quanh đường, nửa bề dày `AI_BAND[mức tin][nến]` (ATR) sao cho 75% giá thật nằm trong | |
| Xác suất | `AI_SIDE`: % đúng phía sau N nến (2023–2026); `AI_REACH`: % chạm mục tiêu trong 26 nến theo khoảng cách; `AI_FIRST`: % chạm mục tiêu (cân bằng: mốc gần) trước mốc bên kia theo tỉ lệ khoảng cách | |
| Hình vẽ | Đường nét đứt tím (đậm tới nến 10 rồi nhạt), nhãn `T+N giá (±%) · đúng hướng ≈x%` (cân bằng: `· cân bằng`), dải tím, vạch chấm ở mục tiêu, mục tiêu kế tiếp, mốc cung/cầu gần nhất, nhãn quy luật đang đúng ở nến mốc | |

Đo 26/12/2026, 120 mã khung Ngày 2016–2026, mỗi 2 phiên một mốc (148.823 mốc). Mức 2 chiếm 1–2% số mốc, mức 1 chiếm 3–4%, cân bằng 94–95%. Đúng hướng 2023–2026 ở T+5 / T+10 / T+15 / T+20 / T+26: mức 2 là 55,1 / 58,8 / 59,0 / 55,5 / 54,4%, mức 1 là 55,7 / 56,8 / 56,6 / 54,7 / 53,4% (2016–2022: mức 2 là 56,3 / 62,7 / 62,3 / 61,3 / 62,3%). Đường cùng nhịp với giá thật (tương quan > 0), mức 2: 60 / 62% ở T+10 / T+26 trong 2016–2022, 56 / 58% trong 2023–2026. Dải chứa giá thật 73% (2016–2022) và 78% (2023–2026). Chạm mục tiêu trong 26 nến: 92–93% khi cách dưới 1 ATR, 77–81% khi 1–2 ATR, 59–66% khi 2–4 ATR. Đã đo và bỏ thêm: chạm trendline dưới, đường cầu thì bật (47–52%); học máy trên 80 cột cung cầu (vùng, kênh, cân bằng, nỗ lực–kết quả) 51–52% sau 10 phiên; bản trước (DMI–Aroon, MACD sớm, mây ngày, SMC dẫn hướng) mức tin −1 đến 1 chỉ 49–52%.

**SMC: CHoCH, BOS, order block** (từ 26/12/2026, nút “SMC: CHoCH, OB” trên trang `mo_phong_backtest.py`; `indicators/smc.js`, cùng số với `app/services/price_action.py`). Đỉnh, đáy xoay cao (thấp) hơn 3 nến mỗi bên, chỉ biết chắc sau 3 nến. Giá đóng cửa vượt đỉnh xoay gần nhất chưa bị phá là phá lên, thủng đáy xoay là phá xuống: CHoCH khi ngược xu hướng đang có, BOS khi cùng chiều. Order block: nến ngược màu cuối cùng trong 5 nến trước nến dịch chuyển mạnh (thân ≥ 1,5 ATR14, hoặc 3 nến cộng lại ≥ 2 ATR14, đóng cửa ở 25% cuối biên độ) của một lần phá cấu trúc trong 120 nến gần nhất; vùng là biên độ nến đó, hết hiệu lực khi giá đóng cửa vượt mép xa; giữ tối đa 2 vùng mỗi chiều. Vùng thanh khoản (`levels`, chỉ bản Python; đích của Dự đoán AI): đỉnh/đáy bằng nhau lệch ≤ 0,25 ATR14 và cực trị 52 tuần (ưu tiên 1), đỉnh/đáy xoay trong 120 nến chưa bị râu quét (ưu tiên 2), số tròn cách giá ≤ 2 ATR14 (ưu tiên 3), tối đa 4 mức gần giá nhất mỗi phía. Ngưỡng là giá trị khởi điểm, chưa kiểm định: mô tả cấu trúc, không phải tín hiệu.

**Phần còn lại**

| Phần | Công thức | Ghi chú |
|------|-----------|---------|
| Khoảng giá 80% | Phân vị 10% và 90% có trọng số của giá đóng cửa các đoạn mô phỏng, ở từng nến | Mặc định **ẩn hình**, số của nến cuối vẫn ghi ở ô chú thích |
| Bollinger (20, 2) | Trung bình 20 giá đóng cửa ± 2 độ lệch chuẩn, như chỉ báo [Bollinger Bands](#9-bollinger-bands). Bề rộng so với trung bình 126 nến: dưới 0,75 lần là co hẹp, trên 1,25 lần là phình rộng | Là mốc của kịch bản giá. Hai đường mặc định ẩn |
| Mây mỏng | Trong H nến mây tới: chỗ đổi màu gần nhất dày dưới 1 ATR, không có thì chỗ mỏng nhất nếu dưới 1 ATR | |
| Đa khung | Xét Kijun và mây mỏng ở 5 khung 1 giờ, 4 giờ, Ngày, Tuần, Tháng dù đang xem khung nào. Kijun và mây mỏng của mỗi khung là một mốc của kịch bản giá; nhiều khung trùng chỗ thì vùng đó cao điểm hơn. Chú thích ghi mỗi khung nằm trên hay dưới giá | Web tải thêm nến 1 giờ và nến ngày của mã đang xem, làm mới mỗi 5 phút. Khung thiếu nến thì bỏ ra |
| Khả năng xuyên mây | Tổng trọng số các đoạn mô phỏng đóng cửa ra khỏi phía bên kia mây trong H nến | Khung Tháng không hiện vì ít dữ liệu |
| Khả năng vượt dao găm | Tổng trọng số các đoạn mô phỏng đóng cửa qua khỏi mức hiện tại của DG trong H nến | Như trên |
| Khe mây | Giá đang đóng cửa ngoài mây và trong 26 nến qua từng ở trong mây hoặc phía bên kia; mây trong H nến tới đổi màu ở chỗ mỏng | Chỉ vẽ. Giá khe = trung bình 4 mép mây ở hai nến quanh chỗ đổi màu; khe cách giá dưới 0,25 ATR thì bỏ |
| Dao găm | DG65, DG129 dưới giá = hỗ trợ, trên giá = kháng cự | "kháng cự → hỗ trợ": dự phóng sẽ sang phía bên kia giá |
| Vùng đỡ / vùng cản | Từ 2 mốc trở lên cách nhau không quá 0,5 ATR, nằm dưới / trên giá | Chỉ vẽ. Mốc: DG65, DG129, Kijun, hai mép mây, đỉnh và đáy cũ trong 129 nến. Vẽ 2 vùng gần nhất mỗi phía |
| Đỉnh / đáy cũ | Cao / thấp nhất trong 5 nến mỗi bên | Chỉ biết chắc sau 5 nến |
| Trendline tự nối | Nối 2 đỉnh gần nhất, nối 2 đáy gần nhất | Chỉ vẽ, mặc định ẩn. Cùng cao dần = tăng, cùng thấp dần = giảm |
| Vùng thời gian | Đếm 9, 17, 26, 33, 42, 65, 76, 129, 172, 226, 257 từ 3 đỉnh và 3 đáy gần nhất đã xác nhận, nến đỉnh/đáy là nến số 1. Điểm của nến h = số lần đếm rơi vào h ± 1, cộng 1 nếu khe mây hoặc mây mỏng của khung đang xem cũng ở đó. Lấy tối đa 3 nến điểm cao nhất, từ h = 3, cách nhau ít nhất 4 nến | Nến kịch bản chạm vùng tới đích (dòng "Chạm vùng trước"): vùng gần nhất với lúc mô phỏng chạm đích, ưu tiên nến không đòi giá đi quá 1 ATR mỗi nến. Không đổi xác suất |
| Mức đích của kịch bản chạm vùng | Đích có Kijun của khung đang xem: Kijun dự phóng ở nến tới đích, nếu còn cách giá từ 0,25 ATR về phía đó. Không thì mép vùng đích gần giá | Giá ghi ở dòng "Chạm vùng trước". Trước 25/12/2026 là chỗ mũi tên trắng dừng |
| Các dự phóng cũ | Tính lại toàn bộ dự phóng tại các nến cách nhau H, chỉ với nến có tới lúc đó; nến khung khác cũng chỉ lấy nến đã đóng cửa | Chỉ vẽ, mặc định ẩn, tối đa 40 mốc. Lệch ghi theo ATR ở mốc đó. Không tính trendline vẽ tay |
| Fibonacci | Mức 0,236; 0,382; 0,5; 0,618; 0,786 giữa đáy và đỉnh gần nhất đã xác nhận | Mỗi mức là một mốc 0,25 điểm của kịch bản giá |
| Trendline vẽ tay | Công cụ “Đường xu hướng” ở thanh vẽ: đường thẳng qua hai điểm người xem bấm, kéo dài thêm H nến. Điểm đặt trên nến sau mốc dự báo được dời về mốc, giữ nguyên đường; lùi mốc về trước điểm cuối thì không tính. Chưa vẽ thì không có trendline nào trong phép tính | Là một mốc di chuyển của kịch bản giá, 3 điểm, nên đổi cả Tenkan, Kijun. Chưa đo trên quá khứ |
| Tín hiệu | Vừa xuyên mây trong 5 nến; nến cuối đi hơn 0,5 ATR với khối lượng trên 1,5 lần trung bình 20 nến; đi hơn 2,5 ATR trong 10 nến về sát (dưới 0,7 ATR) DG hoặc Senkou B | Chỉ ghi chữ, không đổi đường dự phóng |

### Độ tin cậy

#### Dự báo 10 nến so với 26 nến

Đo ngày 20/12/2026, cùng các mốc. "Trúng" = lệch không quá 1 ATR ở **nến cuối của tầm dự báo**.

| Khung | Kijun trúng, 26 → 10 nến | Tenkan trúng, 26 → 10 nến | Kịch bản chính đúng, 26 → 10 nến | Khoảng 80% rộng (ATR), 26 → 10 nến |
|-------|------|------|------|------|
| 15 phút | 36% → **79%** | 31% → **72%** | 57,5% → 55,2% | 8,6 → 5,2 |
| 1 giờ | 36% → **80%** | 30% → **73%** | 55,9% → 55,3% | 8,9 → 5,3 |
| 4 giờ | 36% → **82%** | 30% → **75%** | 56,1% → 55,0% | 9,0 → 5,4 |
| Ngày | 35% → **79%** | 29% → **72%** | 56,9% → 55,0% | 9,1 → 5,4 |
| Tuần | 33% → **76%** | 28% → **70%** | 55,7% → 54,3% | 10,3 → 5,7 |
| Tháng | 43% → **71%** | 38% → **63%** | 57,3% → **49,0%** | 18,1 → 8,3 |

- Ở cùng nến 10, hai tầm cho đường Ichimoku sai như nhau. Cái được là bỏ phần nến 11 – 26, nơi sai số tăng nhanh.
- Kịch bản chính trông kém đi 2 điểm % vì "không chạm vùng nào" nay là kết quả thật sự hay xảy ra (12% thay vì 5%, khung Ngày). Chỉ tính lúc có chạm thì đúng 61,6% (26 nến: 60,0%).
- Khung Tháng: xác suất kịch bản không còn khớp ở tầm 10 nến, nên web ghi độ tin cậy thấp.

#### Từng đường

Đo ngày 19/12/2026 trên nến ngày từ 2013 của 100 mã HOSE, HNX giao dịch nhiều nhất (52.005 mốc; bỏ mốc có ATR dưới 0,6% giá vì giá gần như đóng băng; DG65, DG129 đo trên 262.386 mốc). "Đáng tin tới" = từ 75% số lần lệch dưới 1 ATR. Sai số là lệch trung bình, tính bằng ATR.

| Đường | Đáng tin tới nến | Trong 1 ATR ở nến 10 | Sai số 10 nến đầu | Sai số 26 nến | Nếu coi đường giữ nguyên (26 nến) |
|-------|------|------|------|------|------|
| Tenkan 9 (bộ cũ) | 6 | 53% | 0,63 | 1,56 | 1,80 |
| **Tenkan 17** | 9 | 72% | 0,44 | 1,22 | 1,61 |
| Kijun 17 (bộ cũ) | 9 | 72% | 0,44 | 1,21 | 1,60 |
| **Kijun 26** | 11 | 79% | 0,36 | 0,95 | 1,44 |
| **Senkou A** | 10 | 76% | 0,40 | 1,08 | 1,48 |
| Senkou B 26 (bộ cũ) | 11 | 79% | 0,36 | 0,94 | 1,44 |
| **Senkou B 52** | 16 | 85% | 0,26 | 0,67 | 1,17 |
| DG65 | 18 | 87% | 0,23 | 0,60 | 1,07 |
| DG129 | 25 | 90% | 0,17 | 0,43 | 0,84 |

**Phần lớn cải thiện đến từ chu kỳ dài hơn, không phải từ công thức hay hơn.** Đường chậm thì dễ đoán hơn, đổi lại báo trễ hơn vài nến. Cùng chu kỳ, cách mô phỏng chỉ ít sai hơn cách nới đỉnh/đáy khoảng 1%, đúng ở cả 14 năm.

**Tenkan vẽ đậm 10 nến theo yêu cầu của người dùng, đáng tin 9 nến.** Rê chuột vào đường thì câu giải thích theo số đo.

Đáng tin tới nến thứ mấy, theo khung:

| Khung | Tenkan 17 | Kijun 26 | Senkou A | Senkou B 52 | DG65 | DG129 | Mẫu đo bốn đường đầu |
|-------|------|------|------|------|------|------|------|
| Ngày | 9 | 11 | 10 | 16 | 18 | 25 | 100 mã, 52.005 mốc |
| Tuần | 8 | 10 | 9 | 14 | 16 | 22 | 97 mã, 25.467 mốc |
| Tháng | 7 | 9 | 8 | 13 | 12 | 19 | 89 mã, 6.139 mốc |
| 15 phút | 9 | 11 | 10 | 17 | 19 | 26 | 102 mã, 39.528 mốc từ 06/2026 |
| 1 giờ | 9 | 11 | 10 | 16 | 19 | 26 | 102 mã, 28.254 mốc từ 06/2026 |
| 4 giờ | 10 | 13 | 11 | 20 | 22 | 26 | 102 mã, 17.877 mốc từ 06/2026 |

Web dùng số của khung Ngày cho khung phút/giờ, và khung Tháng ghi thấp hơn bảng này 1 nến.

#### Có nằm trong ±2% giá không

Tỉ lệ số lần giá trị thật nằm trong ±2% của giá trị dự phóng, ở nến 3 / 5 / 10. Cột "Giá" là đường của kịch bản chính:

| Khung | Kijun | Tenkan | Giá | Coi giá đứng yên |
|-------|------|------|------|------|
| 15 phút | 100 / 99 / 97 | 100 / 99 / 96 | 94 / 89 / 81 | 96 / 93 / 84 |
| 1 giờ | 98 / 97 / 91 | 98 / 96 / 87 | 74 / 66 / 55 | 84 / 76 / 61 |
| 4 giờ | 96 / 93 / 83 | 96 / 91 / 76 | 55 / 47 / 39 | 68 / 57 / 43 |
| Ngày | 91 / 85 / 68 | 89 / 81 / 58 | 37 / 31 / 25 | 50 / 41 / 29 |
| Tuần | 80 / 69 / 45 | 75 / 61 / 32 | 16 / 14 / 11 | 24 / 18 / 12 |
| Tháng | 66 / 53 / 28 | 56 / 40 / 14 | 5 / 5 / 3 | 9 / 8 / 5 |

Với tầm 26 nến cũ, ở nến 26 khung Ngày: Kijun 24%, Tenkan 20%.

#### Mây dày, mây mỏng có ảnh hưởng không

Tỉ lệ giá xuyên hẳn qua mây phía trước trong 26 phiên, nến ngày:

| Mây dày | dưới 0,5 ATR | 0,5 – 1 | 1 – 2 | từ 2 |
|------|------|------|------|------|
| Xuyên qua | 43% | 40% | 35% | 29% |

Mây dày đúng là cản nhiều hơn, nhưng chỉ thấy rõ ở tầm xa. Mức đẩy trung bình lên nến cuối của đường dự phóng, nến ngày, khoảng 370 mốc mỗi ô:

| Tầm dự báo | Mây dày từ 1 ATR: Tenkan / Kijun | Mây mỏng: Tenkan / Kijun |
|------|------|------|
| 10 nến | 0,06 / 0,04 ATR | 0,02 / 0,01 ATR |
| 26 nến | 0,56 / 0,47 ATR | 0,21 / 0,18 ATR |

Trong 10 nến giá ít khi kịp đi sâu vào mây. Với bộ cũ 9 – 17 – 26 gần như không bao giờ có mây dày từ 2 ATR nên không phân biệt được.

Khả năng báo ra trong 10 nến so với thực tế, nến ngày (trong ngoặc: phần số lần rơi vào mức đó):

| Báo ra | 6–7% | 28% | 49% | 68% | 82–87% |
|------|------|------|------|------|------|
| Xuyên mây | 6% (74%) | 29% (16%) | 48% (7%) | 68% (2%) | 89% (1%) |
| Vượt dao găm | 7% (58%) | 29% (19%) | 48% (12%) | 69% (10%) | 76% (1%) |

Mỗi cột là một nhóm 20 điểm % (0–20, 20–40…), số ghi là mức báo trung bình của nhóm. Phần lớn số lần câu trả lời là "khó xuyên qua", và nói vậy thì đúng khoảng 93–94%.

#### Đã thử gì để Tenkan, Kijun chính xác hơn

Đo với bộ cũ 9 – 17: chọn cách trên dữ liệu trước 2023 (164.288 mốc, 99 mã), bảng dưới là kết quả từ 2023 (92.344 mốc). Lệch trung bình (ATR) ở nến thứ:

| Cách | Tenkan 3 | 5 | 8 | 10 | Kijun 3 | 5 | 8 | 10 | 15 | 26 |
|------|------|------|------|------|------|------|------|------|------|------|
| Trung bình đứng yên với đà (trước 19/12/2026) | 0,32 | 0,55 | 0,89 | 1,16 | 0,23 | 0,39 | 0,64 | 0,81 | 1,24 | 2,32 |
| Nới đỉnh/đáy | 0,30 | 0,51 | 0,87 | 1,16 | 0,22 | 0,37 | 0,60 | 0,77 | 1,21 | 2,28 |
| + hồi quy Ridge, 71 tín hiệu | 0,32 | 0,52 | 0,88 | 1,17 | 0,25 | 0,40 | 0,63 | 0,79 | 1,23 | 2,33 |
| + cây tăng cường, 71 tín hiệu | 0,29 | 0,51 | 0,88 | 1,17 | 0,21 | 0,36 | 0,60 | 0,77 | 1,23 | 2,32 |

- Học máy với 71 tín hiệu (đà, dao găm, Kijun và mây ba khung ngày/tuần/tháng, tuổi của đỉnh đáy…) không hơn được đáng kể. Công thức coi như **đã gần trần**: khi cửa sổ không còn nến cũ, đường chỉ còn phụ thuộc giá tương lai. Vì vậy muốn chính xác hơn thì phải tăng chu kỳ.
- 26 nến mây đầu tiên tính từ nến đã có nên luôn khớp, không phải dự báo.

#### Kịch bản giá

Đo ngày 20/12/2026 trên khoảng 100 mã, tầm 10 nến. Đúng = giá chạm vùng đích của kịch bản chính trước vùng phía kia. "Báo → thật": trong những lần báo quanh mức đó, bao nhiêu phần trăm đúng; trong ngoặc là phần trăm số lần rơi vào mức đó.

| Khung | Số mốc | Kịch bản chính đúng | Báo 45% | 54–55% | 64% | 73–74% | Báo từ 60%: số lần, đúng | Cùng phía sau 10 nến |
|-------|------|------|------|------|------|------|------|------|
| 15 phút | 32.410 | 55,2% | 45% (25%) | 55% (47%) | 64% (24%) | 71% (4%) | 28%, đúng 65,2% | 45,5% |
| 1 giờ | 26.724 | 55,3% | 45% (21%) | 54% (45%) | 63% (27%) | 67% (6%) | 33%, đúng 63,9% | 46,8% |
| 4 giờ | 14.817 | 55,0% | 45% (16%) | 53% (53%) | 63% (27%) | 66% (5%) | 31%, đúng 63,3% | 48,2% |
| Ngày | 54.347 | 55,0% | 44% (22%) | 54% (47%) | 63% (27%) | 67% (5%) | 31%, đúng 63,8% | 48,9% |
| Tuần | 24.047 | 54,3% | 45% (19%) | 53% (52%) | 62% (26%) | 66% (3%) | 29%, đúng 62,2% | 48,8% |
| **Tháng** | 3.452 | **49,0%** | 37% (15%) | 49% (51%) | 52% (27%) | 60% (8%) | 35%, đúng 53,9% | 45,7% |

- Khung Ngày đúng 53–56% ở từng năm 2013–2026.
- **Khung Tháng không khớp:** báo cao hơn thật 6–13 điểm %, điểm Brier 0,583 còn tệ hơn luôn báo tỉ lệ trung bình (0,563).
- **Xác suất đến chủ yếu từ khoảng cách.** Điểm Brier (càng nhỏ càng tốt) khung Ngày là 0,545, so với 0,598 nếu luôn báo tỉ lệ trung bình. Hướng giá sau 10 nến vẫn gần 50%.
- Không chạm vùng nào: báo trung bình 12%, thật 12% (khung Ngày). Khi công thức cho là dễ đi ngang nhất thì báo lạc quan: báo 54%, thật 44%.
- Đích cách giá 0,81 ATR, chạm ở nến thứ 2 (trung vị). Giờ chạm thật lệch số báo ra trung vị 0 nến, nửa số lần trong khoảng −1 tới +2 nến.
- **Đường trắng là đích đến, không phải giá trung bình của từng nến**, nên lệch nhiều hơn cách coi giá đứng yên: khung Ngày 1,46 so với 1,24 ATR.
- Sai số trung bình 10 nến, khung Ngày: Kijun 0,356 ATR, Tenkan 0,438 ATR.

Ưu tiên Kijun, khe mây, mây mỏng chưa thấy làm tỉ lệ đúng tăng. Kịch bản chính, báo → thật, theo số mốc ưu tiên trong vùng đích:

| Khung | Không có | 1 mốc | 2 mốc | Từ 3 mốc |
|-------|------|------|------|------|
| 15 phút | 55 → 56 | 56 → 56 | 55 → 56 | 55 → 57 |
| 1 giờ | 57 → 58 | 57 → 55 | 57 → 55 | 56 → 55 |
| 4 giờ | 56 → 59 | 57 → 55 | 56 → 52 | 57 → 54 |
| Ngày | 56 → 58 | 56 → 54 | 56 → 53 | 56 → 53 |
| Tuần | 55 → 58 | 57 → 56 | 56 → 52 | 57 → 51 |
| Tháng | 56 → 48 | 58 → 53 | 58 → 50 | 60 → 52 |

Vùng có từ 2 mốc trùng nhau đang được báo cao hơn thật 3–6 điểm % ở khung 4 giờ, Ngày, Tuần (khung Tháng 8 điểm %), gần như không lệch ở khung 15 phút và 1 giờ. `PULL` = 0,1 hầu như không đổi độ khớp chung: Brier khung Ngày 0,5445 → 0,5447.

Bollinger: vị trí trong dải không báo trước được hướng ở cả 5 khung đã thử, dải co hẹp gần như không báo trước được biến động lớn. Làm đích thì được: báo 48,6%, thật 50% (đo với tầm 26 nến).

Khoảng 80% chứa bao nhiêu phần trăm giá thật, ở nến 3 / 5 / 10:

| 15 phút | 1 giờ | 4 giờ | Ngày | Tuần | Tháng |
|------|------|------|------|------|------|
| 80 / 79 / 79 | 80 / 80 / 79 | 80 / 80 / 81 | 79 / 79 / 79 | 79 / 79 / 78 | 78 / 79 / 78 |

Tính riêng từng năm ở nến 10: khung Ngày từ 74% (2020) tới 81%, khung Tuần từ 60% (2020) tới 89%.

#### Tầm 26 nến của trang backtest

Trang backtest dự phóng 26 nến, có thêm Fibonacci và vùng thời gian. Đo ngày 20/12/2026 trên 100 mã HOSE, HNX giao dịch nhiều nhất, nến ngày từ kho. Không đo được khung 15 phút, 1 giờ, 4 giờ vì kho chỉ có nến ngày.

| | Ngày | Tuần | Tháng |
|------|------|------|------|
| Số mốc | 26.574 | 10.864 | 558 |
| Kịch bản chính: báo → thật, tất cả | 58% → 57% | 58% → 56% | 59% → 62% |
| Những lần báo quanh 54% | 54% | 53% | 55% |
| Những lần báo quanh 64% | 63% | 60% | 69% |
| Những lần báo quanh 73% | 70% | 64% | 86% (56 mốc) |
| Cùng phía sau 26 nến | 50% | 48% | 50% |
| Đích có Kijun / không có: đúng | 57% / 57% | 55% / 57% | 69% / 57% |
| Đích có Fibonacci / không có: đúng | 57% / 57% | 54% / 57% | 61% / 63% |
| Nến trùng số đếm có đỉnh hoặc đáy (± 1 nến) / nến bất kỳ | 33,2% / 33,9% | 31,5% / 32,8% | 28,4% / 32,0% |
| Lúc chạm đích lệch vùng thời gian: trung vị, trong ± 3 nến | 3 nến, 60% | 3 nến, 61% | 4 nến, 44% |
| Lúc chạm đích lệch mô phỏng (không đếm số) | 2 nến, 69% | 2 nến, 71% | 4 nến, 45% |

- **Số đếm Ichimoku chưa giúp đoán lúc nào chính xác hơn:** đỉnh, đáy không rơi vào nến trùng số đếm nhiều hơn nến bất kỳ. Trang backtest và web (từ 21/12/2026) dùng vì người dùng chọn.
- Fibonacci và Kijun trong vùng đích cũng không làm tỉ lệ đúng tăng rõ ở khung Ngày, Tuần. Khung Tháng có quá ít mốc để kết luận.

#### Luật chọn đích ưu tiên mây (22/12/2026)

Đo ngày 22/12/2026 bằng chính code của web, trên 60 mã HOSE, HNX giao dịch nhiều nhất 2016–2020, nến ngày từ kho 2014–2026, mỗi 5 nến một mốc: khoảng 35.000 mốc mỗi tầm (các mốc gối lên nhau nên số mẫu độc lập ít hơn). Ngưỡng chọn trên dữ liệu trước 2023, kiểm từ 2023. Chỉ có khung Ngày và Tuần, Tháng gộp từ đó; khung 1 giờ, 4 giờ chưa đo được vì web chỉ tải 180 ngày nến giờ.

| | Tầm 10 nến | Tầm 26 nến |
|------|------|------|
| Có vùng mây làm đích ở ít nhất một phía | 81% số mốc | 92% số mốc |
| Kịch bản chính từ 2023, báo → thật | 46 → 48, 55 → 53, 65 → 66, 75 → 72 | 55 → 52, 65 → 64, 75 → 72 |
| Kết quả thật từ 2023: chạm trên trước / dưới trước / không chạm | 41 / 36 / 23% | |
| Log loss thấp hơn cách chỉ dùng khoảng cách tới hai đích | 12,6% | 8,6% |
| Bỏ phần cộng khi giá đã qua Kijun thì | tốt hơn 0,03% | tốt hơn 0,13% |

- Xác suất báo ra vẫn khớp, riêng những lần báo từ 75% thì thật thấp hơn khoảng 3 điểm %.
- Không so thẳng được với luật cũ: đích khác nên sự kiện cần đoán khác (luật cũ chọn đích gần hơn, chỉ 9% không chạm vùng nào ở tầm 10 nến). Cách chỉ dùng khoảng cách cũng yếu hơn khi có nhiều lần không chạm, nên 12,6% không có nghĩa là tốt gấp đôi luật cũ (5,4%).
- Phần cộng khi giá đã qua Kijun làm số báo ra kém đi chút ít; vẫn giữ vì là cách đọc người dùng chọn.
- **Chỉ báo khác không đưa vào công thức.** Đã thử dùng RSI, MACD, DMI, MFI, Aroon, Vortex, Supertrend, RVGI, Bollinger, MA200, vị trí giá so với Kijun và mây, và tín hiệu nến + khối lượng (nến nhấn chìm, búa hoặc sao băng, nến tăng giảm kèm khối lượng từ 1,5 lần trung bình 20 phiên) để nghiêng xác suất, chọn chỉ báo trên 2019–2022. Kiểm 2023 / 2024 / 2025, log loss tầm 10 nến: kém đi 0,37% / 0,01%, tốt hơn 0,46%; tầm 26 nến: kém đi 0,81% / 0,57%, tốt hơn 0,21%. Hệ số của các tín hiệu nến + khối lượng gần 0. Dòng "Tín hiệu" vẫn hiện để tham khảo, không tham gia phần dự phóng.

#### Mốc nào có thật, mốc nào không

So với một mốc giả cách giá đúng bằng vậy nhưng ở phía ngược lại, nến ngày từ 2013, 25.431 mốc, xét 26 nến sau. Hệ số dương = mốc cản được giá (hoặc hút được giá, với mây mỏng); lớn hơn 2 lần sai số thì mới chắc.

| Yếu tố | Hệ số ± sai số | Kết luận |
|------|------|------|
| DG65 | +0,161 ± 0,054 | Có cản |
| DG129 | +0,182 ± 0,054 | Có cản |
| Vùng phân phối giá | +0,148 ± 0,033 | Có cản |
| Đỉnh, đáy cũ | +0,080 ± 0,026 | Có cản |
| Senkou B phẳng, mây dày | +0,101 ± 0,086 | Đúng chiều, chưa chắc |
| Mây ngày | +0,056 ± 0,034 | Đúng chiều, chưa chắc |
| Mây mỏng ngày | −0,129 ± 0,064 | Không hút giá |
| Giảm mạnh về hỗ trợ | +0,011 ± 0,033 | Không thấy |
| Biến động kèm khối lượng lớn | +0,003 ± 0,015 | Không thấy |
| Vừa xuyên mây | +0,037 ± 0,017 | Có, rất yếu |
| Phía trên ít cản | +0,017 ± 0,011 | Không thấy |

Đọc hệ số: +0,161 nghĩa là giá đi qua DG65 thêm 1 ATR ít xảy ra hơn khoảng 15% so với đi qua mốc giả.

- **Kijun và mây mỏng không kéo giá về.** Trong 10 phiên, giá chạm Kijun 17 ở 47–49% số lần, chạm mức đối xứng 51–52%; mây mỏng ngày 33–34% so với 37–38%. Giá và Kijun vẫn gặp nhau thường xuyên vì **Kijun tìm về giá**: khi cách nhau từ 1 ATR, sau 17 phiên Kijun đi về phía giá 2,14 ATR, còn giá đi ra xa thêm 0,39 ATR.
- **Đa khung:** mây mỏng của từ 2 khung trở lên cùng một phía thì hướng đúng 46–50% số lần ở khung Ngày, 45–49% ở khung Tuần. Vẫn được cộng điểm trong kịch bản giá vì người dùng chọn.
- **Khe mây:** trong 10 nến, giá chạm khe 25% số lần, chạm mức đối xứng 30% (97 mã, 38.043 lần). Trong 26 nến: 43% so với 49%. Chỉ vẽ ra.
- **Vùng đỡ / vùng cản:** khi giá chạm vùng, tỷ lệ bật lại cao hơn một mức giá ngẫu nhiên khoảng 1 điểm %; vùng từ 3 mốc trở lên khoảng 2 điểm %. Có nhưng nhỏ.
