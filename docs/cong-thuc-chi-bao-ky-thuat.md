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
| 2 | [Moving Average](#2-moving-average) (SMA, EMA, WMA, RMA) | n (ví dụ 20, 50, 200) | Làm mượt giá, nhìn xu hướng |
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
- **Tham số mặc định:** `n` là số phiên (ví dụ 20, 50, 200). Chuỗi đầu vào mặc định là giá đóng cửa `C`.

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

POC = giá giữa của hàng có Vol lớn nhất

VA = { hàng POC }
Lặp cho đến khi tổng Vol của VA >= 70% tổng Vol:
    so hàng ngay trên VA với hàng ngay dưới VA, thêm hàng có Vol lớn hơn vào VA

VAH = mép trên của VA
VAL = mép dưới của VA
```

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
