---
name: du-doan-gia
description: Quy trình dự đoán giá một mã cổ phiếu hoặc chỉ số Việt Nam theo Dự đoán AI của trang backtest, bản một đường giá theo cung cầu: vùng hợp lưu từ 2 điểm (vùng cung cầu cổ điển RBR, DBR, DBD, RBD hoặc OB, FVG của SMC còn mới; đỉnh/đáy cũ, hỗ trợ/cản cứng; VPVR; khung tuần thêm điểm); đường đi theo xu hướng SMC, gặp vùng thì đi ngang 3–5 phiên rồi vượt hoặc quay đầu theo điểm (xu hướng SMC ưu tiên, độ mạnh vùng, thanh khoản, nến), quay đầu về vùng bên kia, Kijun, mây mỏng hoặc theo mẫu hình, mỗi nhịp từ 1 ATR, thời gian nhịp theo số đo; tầm T+5/10/20/26; kèm số đo thật trên 120 mã. Dùng khi người dùng hỏi "dự đoán giá X", "X T+10 về đâu", "X 26 phiên tới", "X tuần tới lên hay xuống", "đường dự đoán của X", "X vừa tăng/giảm đột biến thì sao", kể cả khi chỉ gửi mã kèm chữ "dự đoán". Không dùng khi viết hoặc sửa code (khi đó dùng stockboard-rules).
---

# Dự đoán giá một mã: Dự đoán AI (một đường giá theo cung cầu)

Người dùng chốt cách làm ngày 26/12/2026 (bỏ bản dải rộng trước đó):
- Dự phóng **một đường giá** theo cung cầu, mặc định 26 phiên.
- Vùng: cung cầu cổ điển cộng SMC, đa khung, chỉ vùng còn mới; từ 27/12/2026 chỉ vùng hợp lưu với đỉnh cũ, cản cứng, VPVR.
- Đường: theo vị trí giá và xu hướng. Từ 28/12/2026: gặp cản / hỗ trợ thì yếu lại, đi ngang 3–5 phiên rồi vượt hoặc quay đầu (đo bằng thanh khoản, nến, cung cầu; vẫn ưu tiên SMC), người dùng chọn áp theo lý thuyết rồi đo.
- Đo bằng sai lệch giữa đường và giá thật so với đường đứng yên, và tỉ lệ đúng nhịp.
- **Không trả về các giả định đã đo và loại.**

Trang backtest (`ichimoku_forecast/mo_phong_backtest.py`, hàm `ai_of`) và script của skill này dùng chung một công thức. Vùng và đường nằm ở `ichimoku_forecast/cung_cau.py`.

## Bước 1. Lấy số bằng script, không tự đếm

Chạy từ thư mục gốc dự án:

```powershell
.venv\Scripts\python.exe .claude\skills\du-doan-gia\scripts\du_doan.py HPG          # bản tóm tắt
.venv\Scripts\python.exe .claude\skills\du-doan-gia\scripts\du_doan.py HPG --json   # đủ số
```

- Script lấy nến ngày từ VNDirect, giống trang backtest. Nó không đọc hay ghi database và không đụng DNSE, VPS. Đang trong phiên thì nến hôm nay bị bỏ vì chưa đóng.
- Script lỗi (mất mạng, mã ít nến) thì nói rõ lỗi đó. **Không tự vẽ vùng, đếm đỉnh đáy bằng mắt để thay.**
- Giá là giá điều chỉnh, tính bằng đồng (chỉ số tính bằng điểm). Luôn ghi ngày của dữ liệu.
- Chỉ khung Ngày (vùng tuần dựng từ nến ngày).

## Bước 2. Vùng hợp lưu

- **Cổ điển:** nền 1–6 nến nhỏ (thân ≤ 50% biên độ) ngay trước cú dịch chuyển mạnh. Cú dịch chuyển: thân ≥ 1,5 ATR, hoặc 3 nến ≥ 2 ATR, đóng cửa sát cực trị, khối lượng ≥ 1,5 lần trung bình 20 phiên.
  - Nền trước cú tăng là cầu (RBR, DBR). Mép gần là đỉnh thân cao nhất, mép xa là đáy thấp nhất.
  - Nền trước cú giảm là cung (DBD, RBD).
- **SMC:** order block, FVG mà giá đã rời đi.
- **Còn mới:** giá chưa quay lại chạm mép gần. Bỏ vùng giá đã đóng cửa qua mép xa.
- **Mức** (người dùng thêm 27/12/2026: tôn trọng đỉnh đáy lịch sử, VPVR, chỉ báo):
  - Đỉnh/đáy SMC: "khoảng 5 đỉnh 5 đáy gần nhất, theo chuẩn SMC". Đỉnh, đáy xoay 10 phiên mỗi bên từ đầu dữ liệu, xen kẽ đỉnh – đáy, lấy 5 đỉnh và 5 đáy gần nhất. Đỉnh mạnh (strong high): từ đỉnh đó giá đã đóng cửa thủng đáy cấu trúc trước nó; đáy mạnh ngược lại.
  - Hỗ trợ/cản cứng: đỉnh, đáy xoay 3 phiên gom trong 0,5 ATR, từ 2 lần.
  - VPVR 120 phiên: POC và các hàng giao dịch nhiều.
- **Điểm hợp lưu:** các vùng, mức cùng phía cách nhau ≤ 0,25 ATR gộp làm một. Mỗi nguồn 1 điểm: vùng cung cầu (cổ điển hoặc SMC); đỉnh/đáy SMC hoặc cản cứng (chung 1 điểm); VPVR. Vùng khung tuần thêm 1 điểm (tuần bắt đầu thứ Hai, chỉ dùng khi tuần bứt phá đã đóng). Có đỉnh/đáy SMC thêm 1 điểm (một mình đã đủ 2), đỉnh/đáy mạnh thêm 1 nữa.
- Chỉ vùng **từ 2 điểm**. Giữ 3 vùng cung, 3 vùng cầu gần giá nhất, trong 10 ATR.
- Không tính Ichimoku (Kijun, mây, dao găm), Bollinger 20, VAH/VAL, đỉnh/đáy 52 tuần làm vùng: đo không giữ giá hơn mức ngẫu nhiên (bước 4). Từ 28/12/2026 Kijun và mây mỏng chỉ làm đích của nhịp quay đầu (người dùng chọn), không làm vùng giữ giá.

## Bước 3. Đường giá

- **Xu hướng:** lần phá cấu trúc (BOS/CHoCH) gần nhất của SMC trên 300 phiên.
- **Nhịp đầu:**
  - Giá đang ở vùng thì quyết vượt hay quay đầu ngay; phần đi ngang bớt đi số phiên giá đã nằm ở vùng.
  - Không ở vùng thì theo xu hướng (không có xu hướng thì về vùng gần hơn). Nhịp đầu dừng cả ở vùng gần dưới 1 ATR.
- **Gặp vùng** (người dùng 28/12/2026): tới vùng thì chậm lại, đi ngang 3–5 phiên (lùi 0,5 ATR rồi thử lại mép vùng), rồi vượt hoặc quay đầu theo điểm, dương thì vượt:
  - Xu hướng SMC (ưu tiên): đi thuận xu hướng +2, ngược −2, không có 0.
  - Vùng −1; vùng mạnh (từ 3 điểm hoặc vùng tuần) −2; mỗi lần đã thử vùng +1.
  - Thanh khoản (phiên tăng chiếm từ 60% khối lượng 14 phiên là bên mua, ngược lại là bên bán) và nến (giá đóng cửa trung bình 5 phiên ở 1/4 trên biên độ nến, cân theo khối lượng, là nến của bên mua): cùng chiều đi +1, ngược −1; chỉ tính khi gặp vùng trong 10 phiên tới.
  - Hai bên càng cân thì đi ngang càng lâu (điểm 0: 5 phiên; chênh từ 2 điểm: 3 phiên).
  - Không có tin thêm: vùng ngược xu hướng bị vượt, vùng thuận xu hướng và vùng mạnh giữ.
- **Vượt:** đi tiếp tới vùng kế (ghi là phá). **Quay đầu:** về đích gần nhất cách từ 1 ATR: vùng phía bên kia (cung cầu, SMC; tới đó lại đi ngang và quyết), Kijun, giữa chỗ mây mỏng / khe mây; không có thì mẫu hình hai đỉnh / hai đáy (đi hai lần độ sâu nhịp đi ngang). Về Kijun, mây, mẫu hình xong thì đi tiếp theo xu hướng SMC.
- **Các nhịp sau đi ít nhất 1 ATR:** vùng gần hơn bị đi xuyên qua (ghi là phá).
- **Hết vùng phía trước:** đi một nhịp đẩy rồi hồi.
- **Động lượng yếu** chỉ ghi để xem, không rút ngắn nhịp (người dùng chọn "để học máy quyết" ngày 27/12/2026, vì số đo ngược lý thuyết khi xu hướng tăng): đà tăng yếu khi RSI14 từ 70 trong 5 phiên, MACD cắt xuống đường tín hiệu trong 5 phiên, cột MACD dương nhỏ dần 3 phiên (đà giảm ngược lại).
- **Học máy** (chỉ trang backtest, khung Ngày, 120 mã thanh khoản có số đoán ngoài mẫu của `hoc_may/`): mốc học máy tin cao (khoảng 2% số mốc) thì nhịp đầu theo chiều học máy, các nhịp sau vẫn theo cung cầu. Script này không có học máy; muốn xem thì dùng dòng "Học máy" trên ô Tổng hợp của web.
- **Không ra ngoài vùng vận động** 80% của mô phỏng (trang backtest): điểm đổi nhịp ngoài vùng bị kéo về mép.
- **Dải ±0,67σ** quanh đường, như Bollinger: đường ± 0,67 × σ × √số phiên, σ là độ lệch chuẩn 20 thay đổi giá gần nhất (người dùng 28/12/2026 thu từ ±2σ về ±1σ cho sát đường giá, rồi bóp thêm 2/3). Chưa hiệu chỉnh theo số đo; khoảng 2/3 số lần giá ra ngoài dải.
- **Thời gian nhịp:** số phiên trung vị giá thật cần để đi d ATR (đo trên 120 mã): 1 ATR khoảng 4 phiên, 2 ATR 11, 3 ATR 17, 4 ATR 22, 6 ATR 28; nhanh chậm theo nhịp SMC của mã trong 300 phiên (hệ số 0,7–1,4).
- **Tầm:** T+5 / 10 / 20 / 26, như hàng nút Dự phóng của trang backtest.

## Bước 4. Số đo trên quá khứ: nói thẳng với người dùng

Đo ngày 28/12/2026, bản v8 (gặp vùng thì đi ngang rồi vượt / quay đầu theo điểm; còn lại như v7: đỉnh/đáy SMC, chặn trong vùng vận động, động lượng chỉ để xem, nhịp đầu theo học máy ở mốc học máy tin cao), trên 120 mã khung Ngày 2016–2026, mỗi 3 phiên một mốc (98.573 mốc, cùng mốc với v7; mốc liền nhau chồng lên nhau nên số mẫu độc lập ít hơn nhiều). **Bản này vẫn chưa đạt**: đường chưa sát giá thật hơn đường đứng yên.

**Sai lệch trung bình giữa đường và giá thật** (% giá):

| | T+5 | T+10 | T+20 | T+26 |
| --- | --- | --- | --- | --- |
| Đường (v8) | 3,31% | 4,82% | 7,51% | 8,83% |
| v7, cùng mốc | 3,37% | 5,00% | 7,55% | 8,67% |
| Bản có luật động lượng, cùng mốc | 3,39% | 5,04% | 7,49% | 8,49% |
| Đường đứng yên | 3,03% | 4,15% | 5,89% | 6,76% |
| Số mốc đường sát hơn | 38% | 37% | 33% | 32% |

- 2023–2026: T+10 là 4,33%, đường đứng yên 3,65%. 2025–2026: 4,51% (v7 4,69%, đứng yên 3,84%).
- **Luật vượt / quay đầu** (các lần giá thật chạm vùng gần nhất mỗi phía trong 26 phiên; vượt là đóng cửa qua mép gần 1 ATR trước khi lùi 1 ATR, trong 15 phiên sau phiên chạm): đúng 51,5% (2016–2024) và 52,1% (2025–2026); luật v7 51,5% và 51,7%; luôn đoán quay đầu 50,9% và 50,4%. Lúc giá đang ở vùng: 50,7% và 52,5%, không hơn luôn đoán quay đầu (52,9% và 52,8%). Từng yếu tố đúng chiều lý thuyết nhưng nhỏ (thuận xu hướng vượt 50,4%, ngược 47,9%; bên bán chiếm ưu thế lúc dự báo 46,8%). Nến và thanh khoản ngay lúc chạm vùng rõ hơn nhiều (nến của bên mua vượt 56%, của bên bán 41%) nhưng lúc dự báo chưa có nến đó.
- Bỏ phần đi ngang thì đường lệch hơn (T+10 2018–2024: 5,34% so với 5,17%).
- **Học máy ở mốc tin cao** (1,7% số mốc 2018–2024, 2,5% số mốc 2025–2026): nhịp đầu theo học máy chạm ±1 ATR đúng chiều trước 67,9% (2018–2024) và 63,8% (2025–2026), nhịp đầu theo cung cầu ở cùng mốc 54,4% và 50,9%. Sau 10 phiên không sát hơn (giá đóng cửa T+10 đúng phía 60% rồi 51%). Tính chung mọi mốc học máy đúng 52,6% và 50,9%. Cột cung cầu, động lượng, Ichimoku mô phỏng đưa vào học máy một mình chỉ đúng 50,8%.
- **Nhịp đầu đúng hướng** (bỏ qua nhịp đi ngang ở vùng đang đứng): 48,4% (2023–2026: 47,5%).
- **Xu hướng SMC một mình:** sau 10 phiên giá theo chiều xu hướng 48,9%, không có lợi thế.
- **Biên độ:** trung vị ở T+26, đường cách giá hiện tại 8,3%, giá thật 7,1% (v7 5,8%).
- **Động lượng yếu:** 74% số mốc có ít nhất 1 dấu hiệu.
  - Xu hướng tăng, số đo ngược lý thuyết: có 0 / 1 / 2 / 3 dấu hiệu đà tăng yếu thì sau 10 phiên giá còn ở trên giá lúc dự báo 49 / 51 / 53 / 55% số mốc.
  - Xu hướng giảm, đúng lý thuyết: giá còn ở dưới 49 / 46 / 46 / 45%.
- **Dải ±0,67σ:** chứa giá đóng cửa thật 45 / 38 / 33 / 33% số mốc ở T+5 / 10 / 20 / 26, rộng trung vị 6,0 / 8,5 / 12,0 / 13,7% giá (đo v8 28/12/2026; ±1σ chứa 62 / 55 / 48 / 48%, rộng 9,0 / 12,7 / 17,9 / 20,5%; ±2σ cũ chứa 89 / 85 / 80 / 80%, rộng 17,9 / 25,4 / 35,9 / 40,9%). Vùng vận động 80% chứa 78–79%, rộng 11,7 / 16,9 / 24,9 / 28,8%.
- **Vùng hợp lưu chạm rồi lùi 1 ATR trước khi bị vượt 1 ATR** (≤ 1 / 1–2 / 2–4 / 4–6 ATR):
  - Tất cả: 52,7 / 66,5 / 69,7 / 70,1%, mức ngẫu nhiên 54,4 / 65,3 / 67,8 / 70,1%.
  - Có đỉnh/đáy SMC mạnh: −1,8 / +1,0 / +2,4 / +1,7 điểm so với mức ngẫu nhiên. Sát giá thì kém.
  - Vùng 3 điểm hơn vùng 2 điểm ở 2–6 ATR.
- **Từng loại mức** (đo bản sáng, đỉnh/đáy xoay trong 250 nến) (lùi trước khi bị vượt, hơn mức ngẫu nhiên, điểm %, ở 0,3–1 / 1–2 / 2–4 / 4–6 ATR): đỉnh/đáy cũ +1,9 / +1,6 / +3,1 / +3,4; cản cứng +0,2 / −0,2 / +1,8 / +2,8; VPVR POC −0,4 / +0,1 / +1,8 / +3,3. Bollinger 20 −1,6 / −3,2 / −1,8 / −1,0 (bỏ); Kijun, mây, dao găm hơn từ 1,5 điểm ở nhiều nhất một khoảng cách (bỏ).
- **Mũi tên giá trắng** (trang backtest): ở mọi tầm, mũi tên chính trúng ±3% kém đoán giá đứng yên 0,5–2 điểm nên trang không vẽ.

**Khi trả lời:** đưa đường như lộ trình minh họa theo cung cầu. Luôn kèm câu: "đo trên 120 mã, đường này chưa sát giá thật hơn đường đứng yên". Không nói xác suất đúng hướng trên 50%. Có dấu hiệu đà tăng yếu ở xu hướng tăng thì nói thêm: "đo trên 120 mã, lúc này giá thường vẫn lên tiếp".

**Đã đo và bỏ (không dùng, không trả về):**
- Bản dải rộng (quy luật cung cầu + mục tiêu Ichimoku + dải 75%): người dùng bỏ ngày 26/12/2026 vì dải quá rộng.
- Về vùng ngược chiều gần trước rồi mới đi: 38–40%, đi ngẫu nhiên 48%.
- Tới mục tiêu thì lùi một nhịp: 56% vẫn vượt mục tiêu.
- Chạm trendline dưới, đường cầu thì bật: 47–52%.
- Học máy trên 80 cột cung cầu: 51–52% sau 10 phiên.
- Bản trước nữa (DMI–Aroon, MACD sớm, mây ngày, SMC dẫn hướng): 49–52%.
- Ichimoku, Bollinger 20, VAH/VAL, đỉnh/đáy 52 tuần làm vùng hỗ trợ/kháng cự.

## Bước 5. Bối cảnh phụ (không đổi đường)

Nguồn nào nói ngược với đường thì ghi vào "điều chưa chắc".

- **Wyckoff:** `docs/wyckoff-knowledge-base.md`, mẫu ở mục 13.
- **Price Action:** lọc thanh khoản (mục 2.3), khung tuần (mục 9) trong `docs/price-action-knowledge-base.md`.
- **Phiên đột biến:** ở Việt Nam, FVG do ngày giao dịch không hưởng quyền hoặc phiên trần/sàn cần tự kiểm tra.

## Mẫu trả lời

Trả lời bằng tiếng Việt, ngắn:

```
<MÃ> · dữ liệu tới dd/mm/yyyy (giá điều chỉnh)
Xu hướng SMC: tăng | giảm | chưa rõ (gần nhất CHoCH/BOS ↑/↓ ngày ...)
Vùng hợp lưu: cung <các nguồn> <giá–giá> (n điểm, tuần?), cầu <...>
Động lượng (chỉ để xem): đà tăng/giảm yếu n/3 dấu hiệu (nếu có)
Thanh khoản, nến: bên mua / bán / chưa rõ (chỉ tính cho lần gặp vùng trong 10 phiên)
Lộ trình: 1. lên tới cung ... khoảng dd/mm; 2. đi ngang n phiên rồi vượt / quay đầu (điểm ...); 3. quay đầu về Kijun / cầu ... hoặc phá qua ... tới ...
T+5 / T+10 / T+20 / T+26: giá (±%), dải ±0,67σ thấp–cao
Số đo: trên 120 mã, đường này chưa sát giá thật hơn đường đứng yên (T+10 lệch 4,8% so với 4,2%); nhịp đầu đúng 48,4%; luật vượt / quay đầu đúng 51–52%
Nhận định sai khi: đóng cửa qua <mép xa của vùng gần nhất>
Điều chưa biết: ...
```

## Không được

- Không dùng các từ "mua", "bán", "khuyến nghị", "chắc chắn". Không đưa điểm vào lệnh.
- Không dùng lại các giả định ở mục "Đã đo và bỏ", kể cả để giải thích.
- Không bỏ dòng số đo khi trả lời.
- Không chạy lệnh `refresh-*` hay `db upgrade`, không đụng database, DNSE hay VPS.

## Sửa công thức

Dự đoán AI chỉ có bản Python. Trang backtest tính sẵn từng mốc rồi nhúng vào trang.

- Vùng, mức, hợp lưu, đường: `ichimoku_forecast/cung_cau.py` (`base_zones`, `week_zones`, `first_touch`, `swing_levels`, `levels`, `merge`, `points_of`, `travel`, `force_of`, `verdict`, `side_bars`, `project`).
- Động lượng, dải, chặn vùng vận động: `tired_of`, `sigma_of`, `band_at` trong `ichimoku_forecast/mo_phong_backtest.py`.
- Chọn vùng, gọi đường, chấm điểm: `ai_zones`, `ai_of`, `stay_of`, `ai_aims` (Kijun, mây mỏng làm đích quay đầu), `leg_pace`, `score_ai` trong `ichimoku_forecast/mo_phong_backtest.py`.
- Số đo trong script: `MEASURED` ở `scripts/du_doan.py`.
- Test: `tests/test_mo_phong_backtest.py`.

SMC dùng `app/services/price_action.py`; biểu đồ vẽ bằng `app/static/js/indicators/smc.js`.

Đổi vùng hoặc đường thì phải đo lại trên 120 mã rồi cập nhật `MEASURED` và bước 4.
