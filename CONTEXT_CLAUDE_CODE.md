# CONTEXT – Dự phóng Ichimoku kiểu Trịnh Phát

> Tài liệu nạp context cho Claude Code. Cập nhật: 2026-12-21, gồm các cuộc trò chuyện 12/14–12/21.
> Yêu cầu và quyết định nằm ở mục 1–3, 8, 9. Code đổi nhanh hơn tài liệu này: lệch nhau thì tin code.

**Trạng thái:** đã chạy trên dữ liệu thật và đã có trên web StockBoard (repo này). Mở trang chi tiết một mã là thấy (bật sẵn từ 12/21); tắt, bật bằng nút **Dự phóng 10 / 26 / Tắt**. Bản backtest chạy bằng Python ở `ichimoku_forecast/mo_phong_backtest.py`. Các file Python khác nhắc ở mục 4b, 5, 7 nằm **ngoài repo**.

## 1. Người dùng & cách làm việc
- **Henry**, viết tiếng Việt → **trả lời tiếng Việt**, ngắn gọn, ít token, ví dụ dễ hiểu cho người không code. Múi giờ Asia/Bangkok.
- Module dự phóng đã tích hợp vào web StockBoard, lấy giá VNDirect qua `HistoryClient` của app. Henry còn có code Python riêng để lấy dữ liệu và vẽ chỉ báo, chưa chia sẻ.
- Ban đầu làm trên AmiBroker (AFL), sau chuyển sang **Python**. AFL chỉ còn là tham khảo.
- Luôn nói thẳng sai số / giới hạn; không hứa "sai số không đáng kể".

## 2. Mục tiêu
Vẽ **đường dự phóng nét đứt 10 phiên** (Henry rút từ 26 xuống ngày 12/20) cho từng đường Ichimoku, **mỗi đường MỘT dự báo khả dĩ nhất**, kèm **mũi tên chỉ hướng** ở cuối. Riêng **giá** thì từ 20/12 vẽ hai kịch bản kèm xác suất (xem dưới). Ưu tiên: sai số nhỏ nhất, tầm xa nhất, xác suất đúng ~70–80% trở lên. Dự báo phải là **giá trị cụ thể** (công thức), không chỉ hướng. Cập nhật lại mỗi phiên mới.

Henry yêu cầu thêm ngày 12/18 (đã làm hết trên web, trừ chỗ ghi chú):
- Backtest về quá khứ, so với giá thật sau đó; nhóm mã mạnh, được đánh giá cao (chỉ ở bản Python, `--manh`).
- Các khung 15m, 1h, 4h, tuần, tháng.
- **Khe mây:** giá vượt mây, mây phía trước xoắn đổi màu và mỏng thì giá có xu hướng về chỗ đó; xét đa khung, lấy hướng được nhiều khung thỏa nhất. Kèm trendline đỉnh/đáy, vùng đỡ, hỗ trợ/kháng cự, dao găm.
- Tất cả gói thành **một** chỉ báo trong danh sách của biểu đồ nến.
- Biểu đồ toàn màn hình, header là các khung thời gian; chỉ báo chồng lên nến với nền trong suốt, hoặc tách khung riêng, do người dùng chọn.
- Độ đậm nhạt của đường chỉnh được 4 mức. Vẽ thêm **đường giá** dự phóng tương lai.

Henry yêu cầu thêm ngày 12/19 (đã làm):
- Thấy mây khớp mà Tenkan, Kijun lệch. Lý do: 26 nến mây đầu là giá đã biết, không phải dự báo; Tenkan, Kijun lệch vì giá tương lai khác giả định, công thức không sai (số đo ở phụ lục công thức). Trang backtest giờ vẽ mờ đoạn không đáng tin như web.
- Rê chuột vào một đường thì hiện ô giải thích, có ở cả web và trang backtest (trang backtest kèm giá trị thật và độ lệch).
- Trang backtest có nút **Thử đoán 10 phiên**: lùi 10 nến, che phần sau, người dùng đoán tăng/giảm rồi kéo thanh tiến độ để mở từng nến và so với công thức. Chỉ có ở trang backtest, web chưa có.
- Tenkan, Kijun nét đứt đậm 10 nến đầu rồi nét đứt mảnh. Mây dự phóng 10 nến thay vì 26.
- Mây mỏng, khe mây của 5 khung 1h/4h/D/W/M vẽ lên biểu đồ tại đúng mốc dự báo, kèm bảng vùng cân bằng (trang backtest).
- Đường giá đi nửa quãng về Kijun trong 17 nến, thay đường theo đà. **Đã bỏ**, xem dưới.
- Nghiên cứu tăng độ chính xác Tenkan, Kijun: đổi sang cách "nới đỉnh/đáy", sai số 10 nến đầu giảm 3–4%. Học máy 71 tín hiệu không hơn, coi như gần trần.

Henry yêu cầu thêm ngày 12/19–12/20 (đã làm, cả web và backtest):
- Tăng độ trễ bộ số của dự phóng: Tenkan 9→17, Kijun 17→26, Senkou B 26→52. Chỉ đổi mặc định của **Ichimoku dự phóng**; chỉ báo Ichimoku Trịnh Phát giữ Mẫu 1.
- Tenkan, Kijun phải phản ứng với mây: mây dày thì bật lại, mây mỏng hoặc khe thì có xác suất vượt.
- Quy tắc "nửa quãng" và "17 nến" là **sai**: đường giá phải chạm Kijun (từ chiều 12/20 thay bằng hai kịch bản, Kijun vẫn là đích ưu tiên). Giữa đường gặp dao găm, hoặc Senkou B của mây dày (nhất là mây phẳng) thì dừng ở đó.
- Ẩn hình khoảng 80% quanh đường giá.
- Hướng giá tích hợp đủ 5 khung 1h/4h/D/W/M: nhiều khung cùng có mây mỏng hoặc khe ở một phía thì giá, Tenkan, Kijun nghiêng về phía đó. **Luôn xét đa khung.**
- Đỉnh đáy cũ và vùng phân phối giá cũng là mốc cản. Dao găm là chỗ giá dễ chững; giảm mạnh về đó thì dễ bật, tăng mạnh tới đó thì dễ chững. Xuyên xuống mây là xấu ngắn hạn, tăng kèm khối lượng lớn là tốt.
- Sai số mong muốn ±2% hoặc nhỏ nhất có thể. Kijun đạt 85% số lần ở phiên 5, 68% ở phiên 10 (khung Ngày); giá chỉ 29% ở phiên 10.

Henry yêu cầu thêm ngày 12/20 (đã làm, cả web và backtest):
- Thêm **Bollinger Bands** vào phần mô phỏng giá. Nguyên văn là "bb ph"; không tìm thấy chỉ báo nào tên "PH" nên hiểu là Bollinger Bands (20, 2), **chưa được Henry xác nhận**.
- Giá phụ thuộc nhiều nhất vào **khe mây, mây mỏng và Kijun**, ưu tiên cao hơn mọi yếu tố khác; vẫn xét độ tương đồng của đa khung.
- Mô phỏng hướng giá theo **các khả năng có thể xảy ra kèm xác suất, hướng nào đáng tin hơn**, thay cho một đường giá duy nhất.

Henry yêu cầu thêm tối 12/20 (đã làm, cả web và backtest):
- **Lấy 10 phiên làm tầm dự báo chung thay vì 26**; làm ở backtest trước, xác suất cao thì đưa lên web. Đã đo và đưa lên: ở nến cuối, Kijun trúng trong 1 ATR 79% (26 nến: 35%), Tenkan 72% (29%); kịch bản giá gần như cũ (55% so với 57%). Web vẫn chọn lại được tới 26.
- Khung Tháng ở tầm 10 nến báo cao hơn thật (báo 64, thật 52) nên web luôn ghi độ tin cậy thấp.

Henry yêu cầu thêm ngày 12/21 (đã làm trên web; trang backtest giữ nguyên, kể cả nút mã mẫu, vì trang đó chỉ có nến của các mã đã chạy):
- Đưa giao diện của trang backtest vào biểu đồ web: ô tìm mã thay cho nút mã mẫu; toàn màn hình mặc định; khung chính Ngày và hai khung phụ Tuần, Tháng, mỗi khung có nút thời gian riêng; thông số gom vào bảng bên phải mở / tắt được; công cụ vẽ dùng được ở cả khung chính lẫn khung phụ.
- Dự phóng chọn 10 hoặc 26 phiên. Với 26: 10 phiên đầu mũi tên đứt đậm, phiên 11–26 nhạt hơn. Hiện xác suất ngay ở mũi tên giá.
- **Nhớ các tab đang phân tích:** mỗi mã một tab trên dải, mở mã khác thì thêm tab chứ không thay. Khung nhúng trong tab không hiện trên dải, kéo tách ra mới thành tab.
- Kèm theo, do người làm chọn (Henry chưa xác nhận): web dùng cả vùng thời gian, Fibonacci và trendline vẽ tay như trang backtest; ẩn sẵn Chikou và trendline tự nối; màu đường theo trang backtest.
- Đo độ nhạy trên 60 ngày của HPG, FPT, VCB, MWG: giá nhích một bước giá thì xác suất thường đổi 2–8 điểm, 5–30% số ngày đổi hơn 10 điểm, nhiều nhất 21–33 điểm. Đừng coi chênh lệch vài điểm là có ý nghĩa.

Mức "xác suất đúng 70–80%" nay đạt ở nến 10 cho Tenkan, Kijun (lệch không quá 1 ATR); kịch bản giá thì không đạt.

## 3. Quy ước Trịnh Phát (ĐÃ CHỐT)
- **Mẫu 1 (Henry chọn giữ, mặc định của chỉ báo Ichimoku Trịnh Phát; Ichimoku dự phóng thì từ 12/19 mặc định 17-26-52):** 2 bộ Ichimoku chạy song song
  - Bộ 1: **Tenkan 9 · Kijun 17 · Span B 26 · dịch mây 26 · Chikou 26**.
  - Bộ 2: chỉ **Tenkan 65 & Kijun 129**, tắt hết phần còn lại (không mây khung lớn). Gọi là **"dao găm"**: nằm **dưới giá = hỗ trợ**, **trên giá = kháng cự**. 65/129 ≈ Tenkan/Kijun của khung lớn hơn.
- **Mẫu 2:** Ichimoku cổ điển 9-26-52, dịch 26 (chỉ để so sánh, `--mau 2` / `Params.mau(2)`).
- Mỗi đường = (HHV + LLV của N phiên)/2. Span A = (Tenkan+Kijun)/2. Cùng công thức cho cả 2 mẫu, chỉ khác bộ số.
- Số cơ bản thời gian (Kihon Suchi): `9, 17, 26, 33, 42, 52, 65, 76, 83, 97, 101, 129, 172, 200, 257` (đếm từ đỉnh/đáy). Đối xứng sóng (Taito). Mục tiêu giá từ A-B-C: **N = C+(B−A), V = B+(B−C), E = B+(B−A), NT = C+(C−A)**.
- Ngày tương lai: bỏ T7, CN, lễ VN. Bản Python đã có Tết 2027 trong `VN_HOLIDAYS`, theo lịch nghỉ hành chính **dự kiến**; HOSE chưa công bố lịch giao dịch. Web chỉ bỏ T7, CN, **không biết ngày lễ**. Sai ngày lễ chỉ lệch nhãn ngày, không đổi con số.

## 4. File

### 4a. Trong repo này
| File | Vai trò |
|---|---|
| `app/static/js/indicators/ichimoku-forecast.js` | ⭐ Chỉ báo trên web: dự phóng, giá dự phóng, khe mây, vùng đỡ/cản, trendline. |
| `app/static/js/indicators/ichimoku.js` | Ichimoku Mẫu 1; file trên dùng lại. |
| `app/static/js/chart-indicators.js` | Vẽ, popup cài đặt, vị trí, độ đậm. |
| `ichimoku_forecast/mo_phong_backtest.py` | ⭐ Backtest trên giá thật, 6 khung, xuất trang HTML vào `ichimoku_forecast/ket_qua/` (không commit). |
| `ichimoku_forecast/cung_cau.py`, `app/services/ai_forecast.py` | Đường Dự đoán AI (cung cầu, SMC): backtest tính từng mốc; web gọi `/api/forecast/ai`, server chạy đúng `ai_of` đó cho phiên đã đóng cửa gần nhất. |
| `docs/cong-thuc-chi-bao-ky-thuat.md`, phụ lục cuối | Công thức đang dùng và toàn bộ số đo. Số đo mới ghi ở đây trước. |
| `docs/ly-thuyet-duong-gia-du-phong.md` | Giải thích kịch bản giá cho Henry: yếu tố nào tham gia, ví dụ, số đo, sửa ở đâu. |
| `tests/js/indicators.test.js`, `tests/test_mo_phong_backtest.py` | Test. |

```powershell
.venv\Scripts\python.exe ichimoku_forecast\mo_phong_backtest.py HPG SSI VCB --phien 500
.venv\Scripts\python.exe ichimoku_forecast\mo_phong_backtest.py --manh     # tự chọn mã mạnh
```

### 4b. Ngoài repo (bản Python cũ của Henry, thư mục `ichimoku_forecast/` ở nơi khác)
| File | Vai trò |
|---|---|
| **`ichimoku_du_phong.py`** | ⭐ **BẢN CUỐI**, 1 file độc lập (pandas, numpy, matplotlib). Công thức ghi ở docstring đầu file. |
| `ichimoku_forecast.py` | Bản phát triển (v2→v5): `backtest_full`, `forecast_lines`, `daily_update`, `reliability`, `horizon_for_hit`, `online_correct`… Vẫn chạy, `reversal_candles.py` import nó. |
| `demo.py` | Chạy thử `ichimoku_forecast.py` (giả lập / CSV thật, `--ablation`). |
| `reversal_candles.py` | Nến tím/cam báo đảo chiều (mục 7). |
| `HUONG_DAN_TICH_HOP.md` | Hướng dẫn tích hợp cho Henry (v2–v5, Plotly snippet). |
| `ket_qua_demo/` | Kết quả mẫu của `ichimoku_du_phong.py` (Mẫu 1 và `_mau2`). |
| `*_GIA_LAP.csv/png` ở gốc | Kết quả mẫu của `demo.py` / bản phát triển. |

## 5. Công thức dự phóng

**Đang chạy trên web** (cách cố định cho từng đường, chọn theo backtest giá thật):

| Đường | Cách |
|---|---|
| Tenkan, Kijun | mô phỏng: 100 đoạn giá cũ của chính mã đó + bản lật ngược, lấy trung vị; đoạn nào đi sâu vào mây thì nhẹ ký hơn (`RESIST`) |
| Span B, DG65, DG129 | nới đỉnh/đáy (như ① nhưng tính cả đỉnh, đáy mới ở hai phía, cỡ 0,4·ATR·√h) + nửa phần chênh giữa ② và ① |
| Span A | (Tenkan + Kijun) ÷ 2 |
| Kịch bản giá (hai đường trắng) | trong 200 đoạn mô phỏng, đếm xem giá chạm vùng phía trên hay phía dưới trước. Vùng đích: Kijun, khe mây, mây mỏng của 5 khung 1 điểm mỗi mốc; dao găm, Senkou B mây dày, đỉnh đáy cũ, vùng phân phối giá, dải Bollinger 0,25 điểm; vùng nhiều điểm được nặng thêm (`PULL`). Xác suất = nửa số đếm + nửa tỉ lệ khoảng cách. Khoảng chứa 80% kịch bản ẩn hình |
| Khả năng xuyên mây, vượt dao găm | tỉ lệ kịch bản mô phỏng qua được; đã đối chiếu với quá khứ, lệch vài điểm % |

Web **không có ③ Ridge**: nó phải học trên nhiều mã cùng lúc, và backtest giá thật cho thấy gần như không giúp thêm. Bản Python trong repo có ③ với bộ tín hiệu rút gọn từ nến ngày (chưa có Wyckoff, số thời gian, N/V/E/NT).

Công thức gốc (`ichimoku_du_phong.py`, ngoài repo):

Cho mỗi đường L ∈ {Tenkan, Kijun, Span B, DG65, DG129}, h = 1…26:
1. **① A – giá đi ngang:** `L_A(t+h) = [max(HHV(N−h), close) + min(LLV(N−h), close)]/2`; h ≥ N → close.
2. **② T – công thức chuẩn (Holt damped):** `Giá(t+k) = Giá(t) + a·(φ+…+φᵏ)`, a = độ dốc hồi quy 20 phiên, φ = 0.9 → tính lại Ichimoku trên đường giá đó.
3. **③ C – mô hình Ridge:** `L_C = L_A + ATR·λ_h·[b_h + Σ w_i,h·z_i]`, ~100 tín hiệu chuẩn hoá. λ_h ∈ [0,1] hiệu chỉnh trên 30% dữ liệu gần nhất (λ=0 → về ①, nên không tệ hơn gốc). Trọng số xuất ra `cong_thuc_<mã>.csv`.
4. **④ B – kết hợp:** `(L_C + L_T)/2`.
- **Backtest walk-forward chọn cách tốt nhất cho TỪNG đường** (`choose_methods`, MAE trung bình 26 tầm). Giả lập: Tenkan/Kijun/DG129 → ④, Span B/DG65 → ③.
- Mây 26 phiên đầu đã biết chắc; phần dự phóng nối tiếp tới **+52**.
- Nhóm tín hiệu: Ichimoku đa khung 1h/4h/D/W/M; **đồng thuận ≥3/5 khung** (`mtf_mode="clear_path"`: khung thoả nếu phía trước theo hướng giá không có mây hoặc mây mỏng < 1 ATR; tuỳ chọn `"toward"`); trendline (nối 2 đỉnh/2 đáy, phá trendline); **Wyckoff chỉ theo giá** (range, Spring, Upthrust, SOS, SOW, LPS, LPSY – chưa có volume); dao găm (khoảng cách tới hỗ trợ/kháng cự gần nhất, số dao găm đỡ giá, 65 vs 129, độ dốc); thời gian & N/V/E/NT; RSI/MACD/ADX/Bollinger; đỉnh/đáy sắp rơi khỏi cửa sổ 9/17/26/65/129 (nguyên nhân chính làm đường nhảy bậc).

### API chính (`ichimoku_du_phong.py`, ngoài repo)
```python
p = Params()                 # Mẫu 1; Params.mau(2) = cổ điển
recs  = [backtest(daily, hourly, p, extra_train=[...], step=1)]   # 4 cách A/T/C/B, mỗi tầm
err   = error_table(recs);  choice = choose_methods(err)
rel   = reliability(recs, final_preds(recs, choice), p);  horizon_for(rel, 75)
fc, info, model = forecast(daily, hourly, choice=choice, p=p, datasets=pool)
export_formula(model);  plot(daily, fc, info, p, savepath="x.png", rel=rel)
```
- Input: CSV cột `date|time|datetime|tradingdate, open, high, low, close` (`normalize_ohlc` tự chuẩn hoá). 1h tuỳ chọn (None → bỏ khung 1h/4h).
- `fc`: index = ngày giao dịch tương lai (52 dòng); cột `close` (tham khảo, theo ②), `tenkan, kijun, dg65, dg129` (26 phiên), `span_a, span_b` (tới +52).
- `info`: `atr`, `choice`, `mtf` (từng khung), `mtf_consensus`, `wyckoff`.

### Chạy
```bash
python ichimoku_du_phong.py                          # demo giả lập (12 bộ, test 3)
python ichimoku_du_phong.py --csv HPG.csv [--csv1h HPG_1h.csv] --pool FPT.csv VNM.csv [--mau 2] [--fast] [--out dir]
```
Output: `du_phong_<mã>.png/.csv`, `backtest_<mã>.csv` (cột `A_/T_/C_/B_<đường>`, đơn vị ATR, index h=1..26), `xac_suat_<mã>.csv` (`trúng_vùng_%` lệch ≤0.5 ATR, `trúng_1ATR_%`, `MAE_ATR`, `đúng_hướng_%`, `chắc_đúng_hướng_%`, `chắc_báo_%`), `cong_thuc_<mã>.csv` (λ, hằng số, trọng số từng tín hiệu theo đường/tầm). Biểu đồ: nét đứt + mũi tên + nhãn giá trị bên phải.

`ichimoku_forecast.py` (bản phát triển) thêm: `daily_update(ds, daily, hourly, rel_table=rel, horizons=hz)` → bảng LÊN/XUỐNG/ĐI NGANG + xác suất cho h = 3/5/10/17/26; `horizons_per_line(s, tol_atr)`; `online_correct` (**mặc định TẮT**, làm sai số tăng).

## 6. Kết quả backtest

### 6a. Dữ liệu thật (đo 18/12/2026, công thức CŨ, bộ 9-17-26) – số của công thức mới: phụ lục `docs/cong-thuc-chi-bao-ky-thuat.md`
Nến ngày 96 mã HOSE, HNX, 47.768 mốc. "Đáng tin tới" = từ 75% số lần lệch dưới 1 ATR.

| Đường | Đáng tin tới nến | ≤1 ATR ở nến 26 | MAE (ATR) | MAE nếu giữ nguyên |
|---|---|---|---|---|
| Tenkan | 6 | 27% | 1,56 | 1,80 |
| Kijun | 8 | 29% | 1,23 | 1,60 |
| Span B | 10 | 35% | 0,97 | 1,43 |
| DG65 | 16 | 61% | 0,61 | 1,07 |
| DG129 | 23 | 73% | 0,44 | 0,84 |

- **Giá không đoán được hướng:** đúng 51% (ngày), 53% (tuần), 43% (tháng), 48% (15m), 49% (1h) sau 26 nến. Sai số còn lớn hơn giá đứng yên một chút (2,19 so với 2,04 ATR, khung ngày). Cái đáng đọc là khoảng 80%: tính từng năm, nó chứa 72–85% kết quả ở khung ngày.
- **Khe mây không có lợi thế:** giá chạm khe 45%, chạm mức đối xứng 51%. Nhiều khung đồng thuận thì đúng hướng khoảng 48%. Kéo đường giá về khe mây làm sai số tăng từ 2,15 lên 3,12 ATR.
- **Vùng đỡ/cản** hơn mức giá ngẫu nhiên 1–2 điểm %. Đo kỹ hơn ngày 12/19: dao găm, đỉnh đáy cũ, vùng phân phối giá **có cản thật** (giá đi qua ít hơn mốc giả 8–17%); mây mỏng, đa khung, đà mạnh về hỗ trợ, khối lượng lớn thì không thấy tác dụng.
- Khung tháng ít dữ liệu, chỉ để tham khảo. Mẫu chỉ gồm mã còn niêm yết nên hơi lạc quan về phía tăng.
- Khung tuần, tháng và khoảng 80% theo từng khung: xem phụ lục trong `docs/cong-thuc-chi-bao-ky-thuat.md`.

### 6b. Dữ liệu giả lập (bản cũ, 12 chuỗi, test 3, 3.195 lần walk-forward) – chỉ để tra lại
**Đừng dùng các số này để nói về độ chính xác.** Dữ liệu thật không xác nhận phần đa khung và dao găm bên dưới.

Sandbox không lấy được dữ liệu VN. Giả lập có pha xu hướng → kết quả có thể lạc quan; thời gian/Wyckoff/trendline không kiểm chứng được.
- Dự báo cuối tốt hơn giá đi ngang **8–24%**, hơn công thức chuẩn 0–10% (dao găm h ≤ 10 thua ② chút ít).
- Ablation: chỉ **dao găm** giúp rõ (1–3%); đa khung, trendline, Wyckoff, thời gian ≈ 0 trên giả lập.
- Đồng thuận ≥3/5 khung: giá đúng hướng sau 10 phiên **64.6%** (nền ~51%).
- Học lại mỗi phiên vs mỗi 20 phiên: không khác.

Mẫu 1, xác suất (`ket_qua_demo/so_sanh_mau1.csv`):
| Đường | h | Lệch ≤0.5 ATR | ≤1 ATR | Đúng hướng | MAE (ATR) |
|---|---|---|---|---|---|
| Tenkan | 5 / 10 / 26 | 63 / 27 / 12% | 89 / 52 / 23% | 92 / 83 / 74% | 0.5 / 1.1 / 2.9 |
| Kijun | 5 / 10 / 26 | 74 / 44 / 14% | 92 / 72 / 26% | 96 / 91 / 80% | 0.4 / 0.7 / 2.4 |
| Span B | 5 / 10 / 26 | 80 / 53 / 16% | 95 / 80 / 32% | 98 / 94 / 85% | 0.3 / 0.6 / 1.9 |
| DG65 | 5 / 10 / 26 | 84 / 67 / 30% | 95 / 88 / 56% | 100 / 99 / 94% | 0.3 / 0.5 / 1.2 |
| DG129 | 5 / 10 / 26 | 86 / 74 / 49% | 95 / 88 / 69% | 100 / 99 / 97% | 0.2 / 0.4 / 1.0 |

- Giữ ≥75% trúng vùng 0.5 ATR tới: Tenkan 3, Kijun 4, Span B 5–6, DG65 7, DG129 9 phiên.
- Đúng hướng cao một phần do cơ học (đường = trung điểm đỉnh/đáy cũ; giá đi ngang cũng đúng hướng 72–100%).
- Mẫu 2 vs Mẫu 1 (`so_sanh_mau1_mau2.csv`): Mẫu 2 dễ đoán hơn ở Kijun/Span B (cửa sổ dài hơn): ≤1 ATR ≥75% Kijun 9→11, Span B 11→15 phiên; Tenkan như nhau. Henry vẫn **giữ Mẫu 1**.

## 7. Nến đảo chiều (`reversal_candles.py`, ngoài repo, chưa đưa lên web)
5 nhóm, mỗi nhóm 0/1 điểm, riêng chiều tăng/giảm: **thời gian** (số cơ bản/đối xứng ±1 phiên), **giá** (chạm N/V/E/NT, dao găm đúng vai trò, Kijun, mép mây trong 1 ATR), **nến** (búa/sao băng/nhấn chìm/vượt Tenkan), **động lượng** (RSI quay đầu/phân kỳ), **quá đà** (cách Kijun > 2 ATR / thủng Bollinger). Điểm ≥ 4/5 → **nến TÍM** (đảo chiều tăng) / **CAM** (giảm). `trend_filter`: DG65 > DG129 chỉ lấy tím, ngược lại chỉ lấy cam. API: `reversal_scores`, `reversal_signals`, `evaluate`, `plot_reversal`; mỗi tín hiệu có cột `reasons`. Giả lập: **kém hơn ngẫu nhiên** (~33% vs 45% sau 10 phiên) vì giá giả lập không có đảo chiều thật.

## 8. Quyết định đã chốt
- Một dự báo cho mỗi đường Ichimoku. Riêng **giá có hai kịch bản kèm xác suất** (Henry đổi ngày 12/20; trước đó là một đường, không kịch bản bull/bear).
- Đã có dữ liệu thật: mọi số đo mới phải đo trên giá thật.
- Ichimoku Trịnh Phát: Mẫu 1 (9-17-26-26-26 + dao găm 65/129). Ichimoku dự phóng: 17-26-52 + dao găm 65/129 (12/19). Không mây cho bộ 65/129.
- Tầm dự báo **10 phiên** cho mọi thứ (12/20; trước đó 26 phiên, mây tới +52). Mây vẫn dịch 26 theo luật Ichimoku nên mây dự phóng là nến 27 – 36. Khoảng cách vùng đích co theo √(số nến ÷ 26). Bản cũ: nét đứt = sai số TB ≤ 0.5 ATR, nét chấm = xa hơn (bản phát triển); bản cuối vẽ nét đứt + mũi tên. Web: nét đứt + mũi tên, đậm = đoạn đáng tin, mờ và mảnh hơn = chỉ để tham khảo.
- Ưu tiên Kijun, khe mây, mây mỏng và cộng điểm khi nhiều khung trùng nhau là Henry chọn (12/20). Số đo: kịch bản chính đúng khoảng 55%, số báo ra khớp thực tế (báo 64 → thật 63, khung Ngày; trừ khung Tháng); nhưng vùng có mốc ưu tiên không bị chạm nhiều hơn vùng thường, và vùng từ 2 mốc đang báo lạc quan 3–6 điểm % ở khung 4 giờ, Ngày, Tuần (khung Tuần từ 3 mốc: báo 57, thật 51). Giữ `PULL` = 0,1 vì mạnh hơn thì số báo sai lệch.
- **Xác suất hiện ra là "chạm vùng nào trước", không phải "tăng hay giảm":** hướng sau 10 nến (và 26 nến) vẫn đúng khoảng 50% dù gộp mọi yếu tố. Đừng đổi chữ thành "xác suất tăng".
- Đường trắng là mũi tên chỉ đích, sai số theo từng nến lớn hơn giá đứng yên (1,46 so với 1,24 ATR trong 10 nến). Đã nói với Henry.
- 28/12/2026: biểu đồ web bỏ mũi tên giá và vùng vận động trắng, thay bằng đường Dự đoán AI tím (server tính bằng code backtest, chỉ khung Ngày) và dải tím quanh nó, như Bollinger quanh MA20 nhưng đường giữa là giá dự đoán. Đo trên 120 mã đường vẫn lệch nhiều hơn đoán giá đứng yên (T+10: 4,82% so với 4,15%). Cùng ngày người dùng thu dải về ±1σ (web và trang backtest; chứa giá thật 62 / 55 / 48 / 48% ở T+5 / 10 / 20 / 26), bỏ vùng vận động trắng trên trang backtest, và thêm mũi tên trắng nét đứt đậm cho dự đoán uy tín (đo đúng từ 60/100: tới nay chỉ học máy tin cao, ±1 ATR sau 10 phiên) trên trang backtest rồi trên web (plot `trustArrow` của Ichimoku dự phóng; người dùng: “luôn chỉ làm trên dự phóng”). Sau đó cùng ngày: dải tím bóp còn ±0,67σ (web và trang backtest; chứa giá thật 45 / 38 / 33 / 33%), và trên trang backtest đường tím tính lại theo hình vẽ tay (hình chữ nhật là vùng, Fibonacci là mức chững, đường xu hướng và kênh song song là cản / hỗ trợ đi theo đường; mỗi hình là vùng mạnh; `ichimoku_forecast/cung_cau.js`, chưa đo trên quá khứ). File dự phóng mới nhất: `ichimoku_forecast/ket_qua/du_doan_ai_v9.html`.
- Bollinger chỉ làm đích và báo co/phình: vị trí trong dải không đoán được hướng.
- Đường khe mây (giá vừa vượt mây), trendline, hình vùng đỡ/cản, dòng "Tín hiệu" chỉ để xem, không làm đổi kịch bản.
- Web và bản Python trong repo phải cùng công thức. Sửa một bên thì sửa bên kia, đo lại `TRUST` và phụ lục.
- Chọn tầm/cách bằng backtest, không cảm tính. `online_correct` tắt.

## 9. Việc còn dở / bước tiếp theo
Đã xong (12/18): chạy trên dữ liệu thật; tích hợp vào web; đa khung cho phần vẽ; Tết 2027 dự kiến ở bản Python.

1. Sửa lại `VN_HOLIDAYS` khi HOSE công bố lịch Tết 2027. Nếu cần đúng ngày lễ trên web thì phải thêm lịch vào `makeTimeAxis`.
2. Đo Wyckoff (thêm **khối lượng**), số thời gian, N/V/E/NT trên giá thật: chưa có trong repo nên chưa biết có giúp không.
3. Nến tím/cam (mục 7): đo trên giá thật trước, có ích mới đưa lên web. Học trọng số từng nhóm thay vì 1 điểm đều; tuỳ chọn bản **AFL** cho AmiBroker.
4. Thử nến realtime với DNSE thật trong phiên (mới thử bằng dữ liệu giả lập).
5. Chưa đo cho kịch bản giá: VN-Index, Wyckoff, tin tức, số thời gian.
6. Hỏi lại Henry "bb ph" có đúng là Bollinger Bands không.
7. Vùng từ 2 mốc ưu tiên đang báo lạc quan ở khung Tuần, 4 giờ và Ngày: có thể giảm `MOST` hoặc `PULL` riêng cho hai khung này.
