# Tâm lý thị trường và dòng tiền (trang chủ)

Trạng thái: đã làm 27/12/2026; cùng ngày đổi điểm đồng hồ sang PSY + Ulcer theo lựa chọn của người dùng. Code: `app/services/market_mood.py`, `app/static/js/home-mood.js`. Code là chuẩn; đổi số trong
code thì sửa tài liệu này.

Người dùng yêu cầu theo ảnh mẫu của một trang dữ liệu khác: 4 đồng hồ (VN30, VNINDEX, MidCap, SmallCap) và biểu đồ đường
dòng tiền (VN30, BLUECHIP, MIDCAP, SMALLCAP). Trang đó không công bố công thức, nên công thức dưới đây là của StockBoard. Số
trên đồng hồ không so được với trang đó.

## 1. Nhóm cổ phiếu

| Nhóm | Thành viên |
|---|---|
| VN30 | rổ VN30 của VNDirect; lỗi thì 30 mã HOSE vốn hóa lớn nhất (phản hồi có cờ `info.vn30_fallback`, trang ghi rõ) |
| VNINDEX | mọi cổ phiếu HOSE |
| BLUECHIP | vốn hóa từ 10.000 tỷ đồng, cả 3 sàn |
| MIDCAP | vốn hóa từ 1.000 đến dưới 10.000 tỷ đồng, cả 3 sàn |
| SMALLCAP | vốn hóa dưới 1.000 tỷ đồng, cả 3 sàn |

- Vốn hóa lấy từ bảng `fundamentals` của kho.
- Thành viên lấy theo **hiện tại** rồi áp cho cả quá khứ. Mã nay to thì quá khứ vẫn tính là bluechip, nên lịch sử có phần
  "nhìn trước".
- Mã thanh khoản kém (giá trị bình quân 20 phiên dưới 300 triệu đồng, hoặc chưa đủ 10 phiên) không vào độ rộng, đỉnh/đáy
  mới. Mã đó vẫn vào giá trị giao dịch và dòng tiền, vì tính theo tiền nên mã nhỏ tự có trọng số nhỏ.

## 2. Đồng hồ tâm lý (0–100)

Từ 27/12/2026 điểm chỉ gồm hai chỉ báo người dùng chọn, cùng trọng số, tính trên **chỉ số chính thức** của VNDirect: VN30,
VNINDEX, VNMID (VNMidcap), VNSML (VNSmallcap). Thiếu một trong hai thì để trống.

| Thành phần | Cách tính | Ngắn hạn | Trung hạn |
|---|---|---|---|
| PSY (Psychological Line) | % số phiên chỉ số tăng (đóng cửa cao hơn phiên trước) trong N phiên | N = 12 | N = 24 |
| Ulcer Index | căn bậc hai trung bình bình phương % giá rơi khỏi đỉnh N phiên, trên N phiên gần nhất; đổi ra điểm = 100 − xếp hạng trong 250 phiên | N = 10 | N = 50 |

```
Điểm = (PSY + điểm Ulcer) / 2
```

- Công thức PSY và Ulcer giống hai chỉ báo cùng tên trong "Nhóm 3: Tâm lý thị trường" của trang biểu đồ
  (`docs/cong-thuc-chi-bao-ky-thuat.md` mục 15, 16). Ulcer ngắn hạn 10 phiên như mặc định của biểu đồ: 28/12/2026 người dùng
  đổi từ 14 sang 10 để đồng hồ nhạy hơn (phiên 28/12 điểm Ulcer VN30 / VNINDEX / Mid / Small: 14 phiên cho 31 / 38 / 42 / 26,
  10 phiên cho 14 / 21 / 21 / 17). Trước đó (27/12) giữ 14 vì bộ 10 / 20 lệch số TechProfit ngày 21/12 xa hơn.
  Chỉ báo thứ ba của nhóm (Bạch tuộc) không vào điểm.
- PSY: 12 phiên là mặc định phổ biến; chỉ đếm số phiên tăng, không quan tâm tăng nhiều hay ít.
- Ulcer (Peter Martin, 1987): 0 là giá luôn ở đỉnh; càng lớn là rơi càng sâu, càng lâu. Ulcer của thị trường Việt Nam cao hơn
  Mỹ khoảng 1,5 lần (trung vị Ulcer 14 phiên: VN-Index 2,2, quỹ SPY 1,5; đo 27/12/2026), nên không dùng ngưỡng cố định của
  nước ngoài mà xếp hạng trong 250 phiên của chính chỉ số đó: Ulcer cao nhất năm thì điểm gần 0.
- "Xếp hạng trong 250 phiên" = phần trăm số phiên trong 250 phiên gần nhất có giá trị thấp hơn hôm nay (bằng nhau tính một
  nửa). Chưa đủ 120 phiên thì để trống.

Vùng: điểm ≤ 25 là **Sợ hãi**, ≥ 75 là **Hưng phấn** (ngưỡng quen dùng của PSY), còn lại **Trung tính**, cả hai khung. Mũi
tên so với phiên trước: thay đổi dưới 2 điểm hiện "=".

Ví dụ: VN30 có 5 phiên tăng trong 12 phiên gần nhất → PSY = 41,7. Ulcer 10 phiên hôm nay cao hơn 48% số phiên của 250
phiên qua → điểm Ulcer = 52. Điểm = (41,7 + 52) / 2 = 46,9 → Trung tính.

Các thành phần cũ vẫn hiện trong bảng, ghi "(tham khảo)", không cộng vào điểm. Giá tính trên chỉ số, phần còn lại tính trên
các mã của nhóm từ kho nến ngày (giá điều chỉnh, đồng); với MidCap, SmallCap phần theo mã dùng nhóm vốn hóa cả 3 sàn.

| Thành phần tham khảo | Cách tính | Ngắn hạn | Trung hạn |
|---|---|---|---|
| Xu hướng giá | chỉ số cách MA bao nhiêu %, xếp hạng 250 phiên | MA20 | MA100 |
| Động lượng (RSI) | RSI Wilder của chỉ số, xếp hạng 250 phiên | RSI 14 | RSI 28 |
| Độ rộng | % mã trong nhóm đóng cửa trên MA (2 MA thì lấy trung bình) | MA20 | MA50 và MA200 |
| Đỉnh mới / đáy mới | số lần lập đỉnh N phiên / (số lần lập đỉnh + đáy N phiên), cộng dồn M phiên; không có lần nào thì 50 | N 20, M 5 | N 250, M 20 |
| Giá trị mua lên | giá trị của mã tăng giá / (giá trị mã tăng + mã giảm), cộng dồn | 5 phiên | 20 phiên |
| Dòng tiền (CMF) | dòng tiền / giá trị giao dịch, cộng dồn, xếp hạng 250 phiên | 10 phiên | 40 phiên |
| Biến động thấp | 100 − xếp hạng độ lệch chuẩn lợi suất log của chỉ số | 10 phiên | 20 phiên |

- "Đỉnh mới N phiên": giá đóng cửa cao hơn mọi giá đóng cửa của N phiên trước (đáy mới ngược lại).

## 3. Dòng tiền

Dòng tiền một phiên của một mã = giá trị giao dịch × CLV (cách của Chaikin):

```
CLV = ((đóng − thấp) − (cao − đóng)) / (cao − thấp)      trong khoảng −1 đến 1; cao = thấp thì 0
giá trị giao dịch = giá đóng cửa × khối lượng             (đồng, giá điều chỉnh)
```

- Đóng cửa sát giá cao nhất ngày: gần như toàn bộ giá trị tính là tiền vào. Sát giá thấp nhất: tiền ra. Giữa biên độ: gần 0.
- Dòng tiền của nhóm = tổng các mã trong nhóm. Biểu đồ vẽ **tổng cộng dồn** (tỷ đồng) từ phiên đầu của khoảng chọn (1Y, 3Y, 5Y
  hoặc từ ngày – đến ngày), nên điểm đầu luôn gần 0. Đường đi lên là tiền vào nhiều hơn tiền ra trong khoảng đó.
- Ví dụ: mã khớp 100 tỷ, giá thấp 10.000, cao 11.000, đóng 10.800: CLV = (800 − 200) / 1.000 = 0,6, dòng tiền = +60 tỷ.

## 4. Dữ liệu và độ trễ

- Số liệu từng phiên của mỗi nhóm tính một lần từ kho (đọc khoảng 6 năm cả sàn, đo 109 giây trên MySQL ngày 27/12/2026, 2.001
  phiên), giữ ở `instance/market_mood.json`. Sau khi server khởi động, lần đầu mở trang có thể phải chờ 2–3 phút (API trả 503,
  trang tự hỏi lại mỗi 15 giây).
- Phiên mới nối thêm từ đuôi nến của bộ lọc (`FilterData.tails`) trong bộ nhớ. Mỗi 30 ngày tính lại toàn bộ ở luồng nền để
  cập nhật thành viên nhóm và giá điều chỉnh.
- **Phiên đang chạy**: khi bảng giá VNDirect có phiên mới hơn kho, tính thêm một phiên tạm từ giá trong phiên
  (`HomeService.session_stocks`, giá trị khớp lệnh + thỏa thuận), chỉ khi kho đã có đúng phiên liền trước (không ghép hai
  nguồn lệch phiên). Trong giờ giao dịch kết quả giữ 30 giây, ngoài giờ 10 phút.
- Nguồn: giá chỉ số VNDirect; độ rộng, dòng tiền từ kho nến ngày StockBoard; công thức StockBoard.

## 5. Backtest và chọn công thức (27/12/2026)

Cách làm:

- Điểm từng phiên của 4 đồng hồ, so với lợi suất **chỉ số của chính đồng hồ đó** (VN30, VN-Index, VNMidcap, VNSmallcap) từ
  phiên t đến t + h (ngắn hạn h = 20 phiên, trung hạn h = 60).
- Chia hai giai đoạn: 1/2020 – 2/2024 và 3/2024 – 12/2026 (giai đoạn sau không dùng để chỉnh gì).
- Thước đo: IC = tương quan hạng Spearman giữa điểm và lợi suất sau đó, trung bình 4 đồng hồ.

Ba phương án so ngày 27/12/2026, kèm số của TechProfit (trang dữ liệu trong ảnh mẫu, công thức không công bố) ngày 21/12/2026:

| Phương án | Ngắn hạn 21/12 (VN30 / VNINDEX / Mid / Small) | Lệch TB so TechProfit | IC 60 phiên (2 giai đoạn) |
|---|---|---|---|
| TechProfit | 28 / 45 / 45 / 44 | – | – |
| 5 thành phần cũ (xu hướng, RSI, độ rộng, đỉnh/đáy, giá trị mua lên) | 17 / 26 / 27 / 37 | 14 điểm | +0,256 / +0,113 |
| Độ rộng + bán tháo + PSY + Ulcer | 37 / 38 / 36 / 44 | 6 điểm | +0,261 / +0,011 |
| **PSY + Ulcer (đang dùng, người dùng chọn)** | **47 / 43 / 38 / 36** | **9 điểm** | **+0,259 / −0,016** |

- Chỉ có một ngày số của TechProfit nên "gần" có thể là trùng hợp; không suy ra được công thức của họ.
- IC ngắn hạn 20 phiên: Ulcer 10 (đang dùng từ 28/12/2026) +0,101 / −0,153; Ulcer 14 +0,103 / −0,185; 5 thành phần cũ
  +0,114 / −0,013. Bảng so sánh phía trên đo ngày 27/12 với Ulcer 14.

Lợi suất chỉ số trung bình sau đó theo vùng 25 / 75 (gộp 4 đồng hồ, giai đoạn đầu / giai đoạn sau):

| Khung | Sợ hãi | Trung tính | Hưng phấn |
|---|---|---|---|
| Trung hạn, 60 phiên sau | +3,8% / +6,6% (6% / 6% số phiên) | +3,1% / +1,0% | +10,6% / +2,1% (17% / 10%) |
| Ngắn hạn, 20 phiên sau (Ulcer 10, đo 28/12) | +1,5% / +4,0% (9% / 10%) | +0,7% / −0,5% | +3,5% / +2,0% (20% / 14%) |

Đọc kết quả:

- Hai giai đoạn khác nhau: trước 2024 thị trường đang mạnh hay mạnh tiếp; từ 2024 Sợ hãi lại hay có nhịp hồi.
- IC thấp và đổi dấu giữa hai giai đoạn: điểm **mô tả** tâm lý, không dự báo được giá. Các khoảng gối lên nhau nên số lần độc
  lập ít hơn nhiều so với số phiên. Không dùng làm tín hiệu mua bán.
- Ulcer đứng riêng trên VN-Index 2006–2026 (đo cùng ngày): không dự báo được lợi suất; báo rủi ro kém hơn độ biến động 20 phiên;
  chỉ có ích ở trường hợp Ulcer 14 phiên vọt lên mức 5% cao nhất rồi quay đầu (VN30: 9/13 lần chỉ số cao hơn sau 60 phiên).
- Đo lại khi đổi thành phần, trọng số hay ngưỡng; sửa cùng lúc `WEIGHTS`, `ZONES`, `BACKTEST` trong `market_mood.py` và mục
  này. Script đo không nằm trong repo (chạy một lần, đọc kho, không ghi DB).

## 6. Giới hạn

- Thành viên nhóm hiện tại áp cho quá khứ (mục 1).
- Giá trị giao dịch gồm cả thỏa thuận (nến của kho), và dùng giá điều chỉnh: phiên xa trong quá khứ thấp hơn thật một chút.
- CLV chỉ dùng giá cao, thấp, đóng cửa của ngày, không phải lệnh mua bán chủ động thật.
- MidCap, SmallCap: thành phần giá theo chỉ số HOSE, thành phần còn lại theo nhóm vốn hóa cả 3 sàn.

## 7. API và file

| Địa chỉ | Trả về |
|---|---|
| `GET /api/home/mood` | `session`, `live`, `frames` (mỗi khung: các đồng hồ với `score`, điểm phiên trước, `zone`, `parts` kèm cách tính và trọng số, đường điểm 250 phiên, số mã tăng/giảm), `zone_names`, `groups`, `info` (số mã từng nhóm, `vn30_fallback`), `backtest`, `source`. Chưa có số liệu: 503 |
| `GET /api/home/flow?range=1Y\|3Y\|5Y` hoặc `?from=YYYY-MM-DD&to=YYYY-MM-DD` | `series`: đường cộng dồn `points` [[t, tỷ đồng]] và `total` của VN30, BLUECHIP, MIDCAP, SMALLCAP; `from`, `to`, `live`. Ngày sai dạng hoặc khoảng lạ: 400 |

- `app/services/market_mood.py`: công thức, `MarketMoodService` (gắn ở `app.extensions["market_mood"]`), nạp sẵn trong
  `warm_up` của `run.py`.
- `app/static/js/home-mood.js`: `MoodCore` (hàm thuần: `dial` vẽ đồng hồ, `zoneOf`; test ở `tests/js/home-mood.test.js`), phần
  trang (4 đồng hồ kim chỉ `score`, số PSY và Ulcer ở chú thích khi rê chuột, biểu đồ dòng tiền). Lựa chọn khung lưu ở localStorage
  `stockboard.moodFrame`.
- Ảnh bản tin trang chủ (`home-report.js`): mục Tâm lý thị trường vẽ 4 đồng hồ khung ngắn hạn trên một hàng bằng đúng `MoodCore.dial`, số in như
  trang; số lệch phiên với bản tin thì ghi "số phiên dd/mm" ở đầu mục.
- Test: `tests/test_market_mood.py` (SQLite tạm, nguồn giả, không gọi mạng).
