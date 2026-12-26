---
name: du-doan-gia
description: Quy trình dự đoán giá một mã cổ phiếu hoặc chỉ số Việt Nam theo Dự đoán AI (dự phóng cung cầu) của trang backtest. Hướng chỉ lấy từ các quy luật cung cầu đã qua kiểm tra (RSI, MFI, Bollinger, dao găm và xu hướng Ichimoku Trịnh Phát, nền giá, hỗ trợ cứng, kèm mây tuần) hoặc học máy Kaizen tin cao cùng mây tuần; không có thì cân bằng. Lộ trình đọc trên biểu đồ theo SMC (OB, FVG, tốc độ nhịp của mã) tới mục tiêu Ichimoku Trịnh Phát; dải 75% quanh đường T+N; xác suất đo trên 120 mã. Dùng khi người dùng hỏi "dự đoán giá X", "X T+10 về đâu", "X 26 phiên tới", "X tuần tới lên hay xuống", "đường dự đoán của X", "X vừa tăng/giảm đột biến thì sao", kể cả khi chỉ gửi mã kèm chữ "dự đoán". Không dùng khi viết hoặc sửa code (khi đó dùng stockboard-rules).
---

# Dự đoán giá một mã: Dự đoán AI (dự phóng cung cầu)

Người dùng chốt cách làm ngày 26/12/2026:
- Dự phóng theo quy luật cung cầu, đọc biểu đồ bằng SMC, kiểm lại bằng Ichimoku Trịnh Phát.
- Mặc định 26 phiên. Có thể báo xác suất.
- **Không trả về các giả định đã đo và loại.** Chỉ dùng những gì đã kiểm trên quá khứ.

Trang backtest (`ichimoku_forecast/mo_phong_backtest.py`, hàm `ai_of`) và script của skill này dùng chung một công thức. Quy luật và mốc cung cầu nằm ở `ichimoku_forecast/cung_cau.py`.

## Bước 1. Lấy số bằng script, không tự đếm

Chạy từ thư mục gốc dự án:

```powershell
.venv\Scripts\python.exe .claude\skills\du-doan-gia\scripts\du_doan.py HPG          # bản tóm tắt
.venv\Scripts\python.exe .claude\skills\du-doan-gia\scripts\du_doan.py HPG --json   # đủ số
```

- Script lấy nến ngày từ VNDirect, giống trang backtest. Nó không đọc hay ghi database và không đụng DNSE, VPS. Đang trong phiên thì nến hôm nay bị bỏ vì chưa đóng.
- Script lỗi (mất mạng, mã ít nến) thì nói rõ lỗi đó. **Không tự đếm chỉ báo, mây, đỉnh đáy bằng mắt để thay.** Con số tự đếm dễ sai và không khớp biểu đồ.
- Giá là giá điều chỉnh, tính bằng đồng (chỉ số tính bằng điểm). Luôn ghi ngày của dữ liệu.
- Chỉ khung Ngày. Quy luật chưa đo trên khung khác.

## Bước 2. Hướng và mức tin

**Quy luật cung cầu** (`cung_cau.RULES`, 20 quy luật). Mỗi quy luật là một cặp điều kiện, phần lớn kèm "mây tuần cùng chiều" (giá đóng cửa tuần đã đóng so với mây 9-26-52 dịch 26 tuần, như học máy Kaizen).
- Cách chọn: tìm trên 2014–2019 (đúng ≥ 58%, ≥ 100 lần), giữ khi 2020–2022 còn ≥ 62%, rồi kiểm một lần trên 2023–2026. Quy luật nào dưới 55% ở 2023–2026 đã bỏ.
- Ví dụ: mây tuần tăng mà giá về dao găm Ichimoku Trịnh Phát (Chikou thoáng) và dưới vùng giá trị 60 phiên thì bật lên. Mây tuần tăng mà RSI > 65, MFI cắt xuống 80, hoặc nến xả khối lượng lớn, thì giá vẫn đi tiếp. Mây tuần giảm mà giá rơi ≥ 3 ATR về hỗ trợ cứng kèm upthrust thì hay thủng.

**Mức tin:**
- **2:** từ hai quy luật cùng chiều, không có quy luật ngược.
- **1:** một quy luật; hoặc không có quy luật nào nhưng học máy Kaizen tin cao cùng chiều mây tuần.
- **0 (cân bằng):** còn lại, khoảng 95% số phiên. Không báo hướng, đường đứng yên. Nói thẳng với người dùng là phiên này chưa có lợi thế đo được.

Học máy Kaizen nằm ở `hoc_may/du_lieu/du_doan.json` (tạo bằng `node hoc_may/huan_luyen.js --chi-du-doan`). File chỉ có tới phiên học lần cuối, script ghi rõ khi phiên này chưa có số.

## Bước 3. Lộ trình, mốc và dải

- **Mục tiêu (Ichimoku Trịnh Phát):** lên thì cản cứng > đỉnh gần nhất > nhịp đo; xuống thì hỗ trợ cứng hoặc dao găm > đáy gần nhất > nhịp đo xuống. Kiểm lại: mây dày (≥ 1 ATR) hoặc vật cản chặn Chikou nằm giữa đường thì dừng ở đó.
- **Đường:** đi thẳng tới mục tiêu với tốc độ nhịp đẩy SMC của mã (300 phiên). Mây tuần cùng chiều thì đi tiếp tới mục tiêu kế tiếp, không thì đứng ở mục tiêu. Không có mục tiêu thì đi một quãng nhịp đẩy thường gặp của mã.
- **Mốc bên kia:** mốc cung cầu gần nhất ngược chiều (OB/FVG, Kijun, mép mây, dao găm, hỗ trợ/cản cứng), cách giá từ 0,25 ATR.
- **Cân bằng:** đường đứng yên; script báo mốc cung, mốc cầu gần nhất và % giá chạm mốc gần trước.
- **Dải 75%:** đối xứng quanh đường, bề dày theo mức tin và số phiên (`AI_BAND`). Đường nằm giữa dải.

## Bước 4. Số đo trên quá khứ: nói thẳng với người dùng

Đo ngày 26/12/2026: 120 mã khung Ngày 2016–2026, mỗi 2 phiên một mốc (148.823 mốc). Mức 2 chiếm 1–2% số phiên, mức 1 chiếm 3–4%.

**Đúng hướng** (giá thật nằm về phía đường báo). Bảng lấy 2023–2026, giai đoạn kiểm sạch:

| Mức tin | T+5 | T+10 | T+15 | T+20 | T+26 |
| --- | --- | --- | --- | --- | --- |
| 2 | 55,1% | 58,8% | 59,0% | 55,5% | 54,4% |
| 1 | 55,7% | 56,8% | 56,6% | 54,7% | 53,4% |

2016–2022 cao hơn (mức 2: 62–63% từ T+10) vì gần giai đoạn chọn quy luật. Lợi thế rõ nhất ở T+10–T+15 và giảm dần tới T+26.

**Cùng nhịp** (đường và giá thật đi cùng chiều, tương quan > 0), mức 2: 2016–2022 là 60% ở T+10, 62% ở T+26; 2023–2026 là 56% và 58%. Mức 1: 55–58%.

**Dải 75%:** chứa giá thật 73% số lần ở 2016–2022 và 78% ở 2023–2026.

**Chạm mục tiêu trong 26 phiên:** 92–93% khi mục tiêu cách dưới 1 ATR, 77–81% khi cách 1–2 ATR, 59–66% khi cách 2–4 ATR. Mục tiêu phần lớn cách dưới 2 ATR.

**Chạm mục tiêu trước mốc bên kia:** hơn đi ngẫu nhiên 6–11 điểm khi mục tiêu không quá gần, kém 9 điểm khi mục tiêu rất gần (tỉ lệ d1/(d1+d2) < 0,2). Cân bằng: chạm mốc gần trước kém đi ngẫu nhiên 4 điểm. Chỉ là số để báo, không đổi lộ trình.

**Đã đo và bỏ (không dùng, không trả về):**
- Chạm trendline dưới hoặc đường cầu thì bật lên: 47–52%.
- Chạm kháng cự, quá mua thì quay xuống: đo thấy ngược lại khi mây tuần tăng (giá đi tiếp).
- Về vùng ngược chiều gần (≤ 1 ATR) trước rồi mới đi: giá chạm vùng đó trước chỉ 38–40%, đi ngẫu nhiên 48%.
- Tới mục tiêu thì lùi một nhịp hồi: sau khi chạm, 56% đóng cửa vẫn vượt mục tiêu, 70% có lúc vượt thêm từ 1 ATR.
- Cân bằng thì về mốc gần rồi quay lại: kém đi ngẫu nhiên.
- Học máy trên 80 cột cung cầu (vùng, kênh, cân bằng, nỗ lực–kết quả): 51–52% sau 10 phiên.
- Bản trước (DMI–Aroon, MACD sớm, mây ngày, SMC dẫn hướng): mức tin −1 đến 1 chỉ đúng hướng 49–52%.

## Bước 5. Bối cảnh phụ (không đổi hướng của đường)

Nguồn nào nói ngược với đường thì ghi vào "điều chưa chắc".

- **Wyckoff:** `docs/wyckoff-knowledge-base.md`, mẫu ở mục 13.
- **Price Action:** lọc thanh khoản (mục 2.3), khung tuần (mục 9) trong `docs/price-action-knowledge-base.md`.
- **Phiên đột biến** (thân ≥ 1,5 ATR hoặc 3 nến ≥ 2 ATR, đóng cửa sát cực trị): script báo. Ở Việt Nam, FVG do ngày giao dịch không hưởng quyền hoặc phiên trần/sàn cần tự kiểm tra.

## Mẫu trả lời

Trả lời bằng tiếng Việt, ngắn:

```
<MÃ> · dữ liệu tới dd/mm/yyyy (giá điều chỉnh)
Hướng: lên | xuống | cân bằng, vì <quy luật ... | học máy Kaizen + mây tuần | không có quy luật nào đang đúng>
Mức tin <0..2>: quá khứ (2023–2026) đúng hướng ~<x>% sau 10 phiên, ~<y>% sau 26 phiên
Quy luật đang đúng: <tên> (đúng 2014–19 / 2020–22 / 2023–26: a / b / c%)
Mốc: mục tiêu <loại giá> (chạm trong 26 phiên ~<r>%), tiếp <...>; mốc bên kia <...> (chạm mục tiêu trước ~<f>%)
Đường: T+5 / T+10 / T+26: giá (±%), dải 75%: thấp – cao
SMC: gần nhất CHoCH/BOS ↑/↓ ngày ...; OB/FVG còn hiệu lực ...
Nhận định sai khi: đóng cửa qua <mốc bên kia>
Điều chưa biết: ...
```

Cân bằng thì bỏ dòng mức tin và quy luật, ghi mốc cung, mốc cầu gần nhất cùng dải.

## Không được

- Không dùng các từ "mua", "bán", "khuyến nghị", "chắc chắn". Không đưa điểm vào lệnh. Đây là dự phóng có xác suất, không phải lời khuyên giao dịch.
- Không dùng lại các giả định ở mục "Đã đo và bỏ", kể cả để giải thích.
- Không trình bày số của 2016–2022 như độ tin; độ tin là bảng 2023–2026.
- Không chạy lệnh `refresh-*` hay `db upgrade`, không đụng database, DNSE hay VPS.

## Sửa công thức

Dự đoán AI chỉ có bản Python. Trang backtest tính sẵn từng mốc rồi nhúng vào trang, nên không có bản JavaScript phải giữ khớp.

- Quy luật, mốc cung cầu, mục tiêu Ichimoku: `ichimoku_forecast/cung_cau.py` (`RULES`, `Book`, `week_gate`, `support_of`). Dùng `app/services/ichimoku_tp.py`, `trade_levels.py`, `indicators.py`.
- Hướng, lộ trình, dải: `ai_of`, `ai_route`, `ai_odds`, `leg_pace` trong `ichimoku_forecast/mo_phong_backtest.py`.
- Bảng số: `AI_SIDE`, `AI_FIRST`, `AI_REACH`, `AI_BAND`, `AI_INSIDE` ở đầu file đó.
- Test: `tests/test_mo_phong_backtest.py`.

SMC dùng `app/services/price_action.py`; biểu đồ vẽ bằng `app/static/js/indicators/smc.js`.

Đổi quy luật hoặc lộ trình thì phải đo lại trên 120 mã rồi cập nhật các bảng số và bước 4.
