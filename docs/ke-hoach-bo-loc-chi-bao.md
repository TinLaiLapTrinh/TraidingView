# Kế hoạch: bộ lọc cổ phiếu theo chỉ báo

> Trạng thái: **đã làm** ngày 25/12/2026, khác kế hoạch ở vài chỗ (đuôi nến giữ trong bộ nhớ, ghép giá trong phiên VPS, 63 tiêu chí
> ba nhóm, trang Tín hiệu). Bản mô tả đúng với code: [bo-loc-va-tin-hieu.md](bo-loc-va-tin-hieu.md). Viết ngày 13/12/2026.
> Mục tiêu: cho người dùng lọc ra danh sách cổ phiếu thỏa điều kiện chỉ báo kỹ thuật
> (SMA cắt nhau, giá cắt đường MA, RSI14 quá mua/quá bán…) và mở ra **tức thì**, không phải
> chờ tính toán.

## 0. Kết luận chốt trước (trả lời câu hỏi "có cần lưu cổ phiếu để tính không")

**Có — nhưng thứ cần lưu là _nến_, không phải từng giá trị chỉ báo.** Tách đôi theo chi phí:

- **Lấy nến = đắt** (gọi mạng ~1600 mã). Phải làm **trước, theo lịch**, không làm lúc người dùng bấm.
- **Tính chỉ báo + dò điều kiện = rẻ** (đã đo: 12 chỉ báo trên 3476 nến ≈ 13ms). Làm **tại chỗ** khi
  lọc, đọc từ **kho nến nội bộ** (không chạm mạng — đây là lý do nó nhanh).

```
[Lịch, sau 15h VN]  — phần ĐẮT, 1 lần/ngày
   universe (~1600 mã) -> lấy/cập nhật nến ngày (VNDirect, tăng dần)
                       -> ghi KHO NẾN (SQLite)          <- chỉ lưu OHLCV
[Lúc người dùng lọc]  — phần RẺ, tại chỗ, không gọi mạng
   đọc kho nến nội bộ
      -> tính SMA/RSI với THAM SỐ người dùng chọn (10/15, 14…)
      -> dò điều kiện (cắt lên/xuống, vùng quá mua/bán)
      -> trả danh sách mã khớp   (cache theo (bộ lọc, ngày) cho lần sau)
```

**Vì sao KHÔNG lưu sẵn cột `sma10`/`sma15`/`rsi14`…** (giải quyết đúng nỗi lo của bạn): người dùng
chỉnh được tham số — ảnh ví dụ là SMA(10) cắt SMA(15), số 15 không phổ biến. Lưu cứng từng cột là
tự trói vào vài tham số, lại nở ra tổ hợp vô hạn **×** 5 khung thời gian → đúng cái "phức tạp cho các
trường lưu dữ liệu" mà bạn nói, và cũng là kiểu "overfit schema vào vài chỉ báo hôm nay". **Giữ nến
thô, tính lúc lọc** vừa linh hoạt tham số, vừa thu schema về **một bảng OHLCV**. Chỉ nên bắt đầu với
nhóm **ít trọng số** (SMA/giá‑cắt‑MA/RSI như trong ảnh) để công thức dò đơn giản, chính xác.

## 1. Phạm vi lần đầu (khung Ngày)

Chỉ lưu **khung Ngày**. **Tuần/Tháng suy ra bằng cách gộp nến ngày** (resample) ngay lúc lọc —
không lưu riêng, không gọi thêm mạng. Chỉ **phút/giờ** mới cần kho riêng + nguồn realtime nên để
sau. Nhờ vậy "ngày/tuần/tháng" chỉ tốn **một** kho nến. Các tín hiệu (khung D/W/M):

| Mã tín hiệu | Nghĩa | Công thức dò (tại phiên N) |
|---|---|---|
| `sma_cross_up` | SMA ngắn cắt **lên** SMA dài (vd 5 cắt 10, 5 cắt 20, 10 cắt 20) | `smaS[N-1] <= smaL[N-1]` **và** `smaS[N] > smaL[N]` |
| `sma_cross_down` | SMA ngắn cắt **xuống** SMA dài | `smaS[N-1] >= smaL[N-1]` **và** `smaS[N] < smaL[N]` |
| `price_cross_ma_up` | Giá cắt **lên** đường MA (vd close cắt SMA20) | `close[N-1] <= ma[N-1]` **và** `close[N] > ma[N]` |
| `price_cross_ma_down` | Giá cắt **xuống** đường MA | ngược lại |
| `rsi_overbought` | RSI14 ở vùng **quá mua** | `rsi[N] >= 70` |
| `rsi_oversold` | RSI14 ở vùng **quá bán** | `rsi[N] <= 30` |
| `rsi_enter_overbought` | RSI14 **vừa cắt vào** vùng quá mua (tín hiệu "mới") | `rsi[N-1] < 70` **và** `rsi[N] >= 70` |
| `rsi_enter_oversold` | RSI14 **vừa cắt vào** vùng quá bán | `rsi[N-1] > 30` **và** `rsi[N] <= 30` |

Chu kỳ SMA (5/10/20/50) và ngưỡng RSI (70/30) để **cấu hình được**, không chôn cứng.

Ngoài phạm vi lần đầu (ghi chú để làm sau): lọc khung **phút/giờ** (cần realtime, xem
[ke-hoach-thay-nguon-gia.md](ke-hoach-thay-nguon-gia.md)) và **kết hợp nhiều điều kiện** (AND/OR
giữa kỹ thuật + cơ bản).

### 1.A Danh mục bộ lọc phổ biến (tham chiếu TradingView/Finviz/FireAnt/Simplize/TCBS…)

Cột **Dữ liệu**: ✅ = tính từ kho nến (OHLCV) · 💾 = `WHERE` thẳng bảng `fundamentals` (không cần tính).

| Nhóm | Bộ lọc tiêu biểu | Dữ liệu |
|---|---|---|
| A. Giá & biến động | khoảng giá; % thay đổi (phiên/tuần/tháng/YTD/năm); gần đỉnh–đáy 52T; đỉnh/đáy mọi thời đại; gap; số phiên tăng/giảm liên tiếp; biên độ | ✅ |
| B. Khối lượng & thanh khoản | KL phiên; KL TB 10/20; KL tương đối (bùng nổ); giá trị GD (close×KL) | ✅ |
| C. Quy mô | vốn hóa (lớn/vừa/nhỏ/penny) | 💾 |
| D. Đường MA | giá trên/dưới SMA/EMA; MA ngắn cắt MA dài (golden/death); giá cắt MA; xếp tầng MA; độ dốc; khoảng cách giá–MA | ✅ |
| E. Dao động/động lượng | RSI; MACD; Stochastic; CCI; Williams %R; ROC; MFI; ADX/DMI | ✅ |
| F. Biến động/dải băng | Bollinger (chạm dải, squeeze, bứt phá); ATR; Keltner; Donchian | ✅ |
| G. Xu hướng & mẫu hình | SuperTrend; Ichimoku; Parabolic SAR; đánh giá kỹ thuật tổng hợp; mẫu hình nến | ✅ |
| H. Phân loại | sàn HOSE/HNX/UPCOM (bảng symbols); ngành/nhóm ngành (sector/industry) | ✅/💾 |
| **I. Định giá** ✓đã làm | **P/E, P/B, P/S, EV/EBITDA, PEG, tỷ suất cổ tức** | **💾** |
| J. Hiệu quả & tăng trưởng | ROE, ROA, EPS, tăng trưởng EPS/doanh thu, biên LN | 💾 |
| K. Sức khỏe tài chính | Nợ/VCSH (có); thanh toán hiện hành/nhanh (bổ sung sau) | 💾 |
| L. Dòng tiền/khối ngoại | mua/bán ròng khối ngoại, room ngoại | cần nguồn realtime |

**Hai loại chi phí lọc:** nhóm ✅ phải **tính SMA/RSI… từ nến** lúc lọc (rẻ, ~mili-giây/mã, cache theo
ngày); nhóm 💾 chỉ là **`WHERE` trên `fundamentals`** → tức thì. Kết hợp: tính tín hiệu kỹ thuật ở tầng
app rồi **giao** với kết quả SQL cơ bản. (Nhóm I/C/H/J/K lấy chung một lần gọi TradingView scanner.)

## 2. Công thức chỉ báo ở backend

Công thức hiện là **JS** ([app/static/js/indicators/](../app/static/js/indicators/)), backend là
**Python** → cần một bản Python của vài hàm cần dùng. SMA và RSI (Wilder) rất đơn giản.

- Thêm `app/services/indicators.py`: `sma(values, period)`, `ema(...)`, `rsi(closes, period=14)`
  — **khớp đúng** cách tính trong JS (RSI seed bằng trung bình `period` phiên đầu, sau đó RMA;
  xem [cong-thuc-chi-bao-ky-thuat.md](cong-thuc-chi-bao-ky-thuat.md)).
- Thêm test parity: cùng một mảng giá, kết quả Python == kết quả JS (lấy vài giá trị mốc từ
  `tests/js/indicators.test.js` làm chuẩn). Tránh lệch do làm tròn/seed khác nhau.
- Dùng **giá điều chỉnh** (adjusted, mặc định của `HistoryClient.candles`) để khớp với biểu đồ
  người dùng thấy. Ghi rõ quy ước này.

## 3. Kho dữ liệu (DB)

Đề xuất **SQLite** (thư viện chuẩn, không cần dịch vụ ngoài, hợp với app Flask một tiến trình,
đọc là chính). Nâng lên Postgres chỉ khi thật sự cần nhiều tiến trình ghi song song.

Chỉ cần **hai bảng gốc** — không có cột chỉ báo nào:

```
symbols(ticker PK, symbol, exchange, type, name, active, updated_at)
    -- universe: danh sách mã cần quét; làm mới hàng tuần.

candle(symbol, date, open, high, low, close, volume, PRIMARY KEY(symbol,date))
    -- kho nến NGÀY (giá điều chỉnh). Cập nhật tăng dần mỗi ngày.
    -- Lưu TOÀN BỘ lịch sử từ khi lên sàn (nguồn VNDirect ~từ 2013). Rẻ (mục 9) và dùng
    --   chung làm nguồn cho BIỂU ĐỒ chi tiết. Lọc "tín hiệu phiên mới nhất" chỉ đọc phần
    --   đuôi (~chu kỳ+2 nến)/mã nên lưu đầy đủ KHÔNG làm lọc chậm. Tuần/Tháng gộp từ đây.

fundamentals(ticker PK, pe, pb, ps, ev_ebitda, peg, dividend_yield,
             market_cap, sector, industry, roe, roa, eps, eps_growth,
             revenue_growth, net_margin, debt_to_equity, updated_at)
    -- ảnh chụp cơ bản/định giá mỗi mã (bản mới nhất). Nguồn: TradingView scanner.
    -- Phục vụ bộ lọc nhóm I/C/H/J/K bằng WHERE trực tiếp (không tính). Cập nhật hằng ngày.
```

> Đã hiện thực (code-first, MySQL): bảng thật là `symbols`, `candles` (cột thời gian `time` = unix
> giây), `fundamentals`, `signal_cache`. Xem [app/models.py](../app/models.py).

Tất cả chỉ báo (SMA bất kỳ chu kỳ, RSI bất kỳ ngưỡng) **tính từ `candle` lúc lọc**. Không lưu
`sma10/sma15/rsi14` để khỏi trói vào tham số cố định và khỏi nở cột theo khung thời gian.

**Tùy chọn** (chỉ thêm khi một bộ lọc quá phổ biến cần nhanh hơn nữa):

```
signal_cache(filter_key, date, result_json, computed_at, PRIMARY KEY(filter_key,date))
    -- kết quả đã dò của một bộ lọc hay dùng (filter_key = loại+tham số), để lần sau khỏi
    --   tính lại trong ngày. KHÔNG bắt buộc — tính on-demand từ `candle` đã đủ nhanh (mục 9).
```

## 4. Nguồn universe (danh sách mã)

Cần danh sách tất cả mã để quét. Hai lựa chọn:
- **TradingView screener** (đã có sẵn `tv().screener`, phân trang tới hết) — không cần nguồn mới.
- VPS `/getlistallstock` (thuộc kế hoạch thay nguồn giá; chỉ dùng nếu đã mở kết nối VPS).

Làm mới `symbols` **hàng tuần** là đủ (mã mới niêm yết hiếm). Lọc `type=stock` (bỏ chỉ số/quỹ nếu
chưa muốn). Lưu `type` để biết đơn vị giá.

## 5. Tác vụ chạy theo lịch

- Viết dưới dạng **lệnh CLI** `flask screener-refresh` (một hàm trong app context), KHÔNG để
  scheduler chạy trong tiến trình web (tránh chạy trùng khi có nhiều worker, và để lịch do OS lo).
- Trên Windows (máy này là win32): dùng **Task Scheduler** gọi `flask screener-refresh` lúc ~16:00
  (sau khi HOSE/HNX/UPCOM đóng cửa 15:00 + đệm). Có thể thêm 1 lần ~09:30 cho phiên kế tiếp nếu cần.
- Phương án thay thế gọn hơn nhưng kém bền: **APScheduler** `BackgroundScheduler` trong app — chỉ
  nên dùng khi chạy đúng 1 tiến trình.
- Việc chính của lệnh: **cập nhật kho nến** — lấy tăng dần cho từng mã (chỉ ~10 phiên gần nhất, trừ
  lần backfill đầu lấy đủ lịch sử từ khi lên sàn). Dò điều kiện **không** nằm ở đây mà chạy lúc người dùng lọc
  (mục 6). Tùy chọn: hâm nóng `signal_cache` cho vài bộ lọc phổ biến ngay sau khi cập nhật nến.
- **Cập nhật `fundamentals`** (lệnh `refresh-fundamentals`, nguồn TradingView scanner) chạy cùng nhịp
  hằng ngày — P/E, P/B… đổi theo giá nên cần làm mới mỗi phiên.
- **Lịch sự với nguồn**: có `time.sleep` nhỏ giữa các mã / giới hạn song song, tái dùng `requests.Session`.
  Lần backfill đầu nặng (một lần duy nhất); ngày thường chỉ cập nhật phần mới nên nhẹ.
- Ghi lại thời điểm chạy và số mã lỗi để theo dõi; mã lỗi thì bỏ qua, giữ nến cũ.

## 6. API đọc kết quả

```
GET /api/screener/signals?type=sma_cross_up&short=10&long=15&tf=D&exchange=HOSE&page=1&limit=50
    -> đọc kho `candle` -> tính SMA/RSI theo tham số -> dò điều kiện -> trả mã khớp + con số.
    -> nhanh vì tính trên dữ liệu NỘI BỘ (không gọi mạng); kết quả cache theo (bộ lọc, ngày).
    -> type=rsi_overbought&period=14&threshold=70 ; tf=D|W|M (W/M gộp từ nến ngày).

GET /api/screener/types   -> danh mục tín hiệu + tham số mặc định (cho UI dựng bộ lọc).
```

Trả về gồm: ticker, symbol, exchange, close, các giá trị chỉ báo liên quan, ngày tín hiệu. Chặn tham
số (chu kỳ 1–400, ngưỡng 0–100, danh sách `type` cho sẵn) để không ai ép tính nặng tùy ý. Tái dùng
kiểu phản hồi JSON hiện có; thêm blueprint hoặc route trong [app/routes/api.py](../app/routes/api.py).

## 7. Giao diện

- Thêm một tab/panel "Bộ lọc" (hoặc mở rộng bảng giá hiện tại): chọn loại tín hiệu + tham số →
  gọi `/api/screener/signals` → bảng kết quả, bấm vào mã mở biểu đồ (dùng lại trang chi tiết).
- Hiển thị **ngày của tín hiệu** và trạng thái dữ liệu ("cập nhật lúc …") để người dùng biết độ mới.

## 8. Các điểm cần xử lý

- **Mã mới / thiếu dữ liệu**: dưới số phiên tối thiểu (vd < 50 phiên cho SMA50) thì bỏ qua, không báo sai.
- **Ngày nghỉ / chưa có nến mới**: không có phiên mới thì bỏ qua lần chạy, giữ nguyên tín hiệu cũ và
  đánh dấu "chưa cập nhật".
- **Giá điều chỉnh vs giá gốc**: thống nhất dùng giá điều chỉnh (khớp biểu đồ); ghi rõ để khỏi lệch
  so với con số người dùng tự nhìn trên chart.
- **Đồng bộ công thức JS/Python**: ràng buộc bằng test parity, nếu sau này sửa công thức một bên phải
  sửa bên kia.
- **Múi giờ**: VN là UTC+7; nến ngày của nguồn mốc 00:00 UTC (xem `_date_to_ts`) — thống nhất "ngày
  giao dịch" khi so sánh và khi đặt lịch.

## 9. Dung lượng & chi phí (ước lượng — có đủ cho "ít người dùng" không?)

Trả lời ngắn: **ổn, rất thoải mái**, vì phần đắt (gọi mạng) có chi phí **cố định theo ngày, không theo
số người dùng**. Mỗi lần lọc chỉ tính trên dữ liệu nội bộ nên gần như miễn phí.

Ước lượng theo phương án **lưu toàn bộ lịch sử từ khi lên sàn** (nguồn ~từ 2013, mã cũ nhất ~3500 phiên):

| Khoản | Ước lượng | Ghi chú |
|---|---|---|
| Kho nến (toàn bộ lịch sử) | ~1600 mã × TB ~2000 phiên ≈ **3,2 triệu dòng**, kèm chỉ mục ≈ **~200–400 MB** (tối đa nếu mã nào cũng ~3500 phiên ≈ ~0,5 GB) | SQLite dư sức (chịu nhiều GB) |
| Backfill lần đầu | ~1600 request (finfo trả cả lịch sử trong ~1 trang/mã) | **một lần**; nặng nhưng chạy nền |
| Làm mới/ngày | ~1600 request tăng dần (~10 phiên), off-peak | **1 lần/ngày**, không phụ thuộc người dùng |
| 1 lần lọc | quét ~1600 mã, mỗi mã đọc **phần đuôi** (~vài trăm nến gần nhất) | tốc độ **không đổi** dù lưu đầy đủ; ~0,1–0,5s lần đầu (1 luồng), **cache** theo (bộ lọc, ngày) nên lần sau tức thì |

Kết luận cho mô hình **tính phí, ít người dùng**: một VPS nhỏ (1–2 vCPU) chạy dư. Chi phí nặng là
backfill lần đầu (một lần) và ~1600 request mỗi ngày — **không đổi dù 1 hay 1000 người dùng**. Khi
đông hơn thì nhờ cache theo ngày, phần lớn lượt lọc không phải tính lại. Đúng như bạn hình dung:
**server đã lưu/tính sẵn nền dữ liệu trước khi người dùng vẽ chỉ báo đó trên frontend**, và frontend
vẽ chart từ **chính kho nến này** nên lọc và biểu đồ dùng chung một nguồn.

**Lưu đầy đủ lịch sử còn lợi:** kho này **thay luôn** việc gọi VNDirect mỗi lần mở biểu đồ chi tiết
→ mở chart nhanh hơn, một nguồn cho cả lọc lẫn vẽ; và mở đường **backtest** (dò tín hiệu trong quá
khứ). *Lưu ý:* chỉ khi quét tín hiệu **xuyên suốt toàn chuỗi** (backtest) thì chi phí tính mới tăng
theo độ dài lịch sử — khi đó precompute riêng vào `signal_cache`; còn bộ lọc "tín hiệu tại phiên mới
nhất" thì độ dài lịch sử **không** ảnh hưởng.

## 10. Các bước làm (đề xuất thứ tự)

1. `app/services/indicators.py` + test parity với bản JS.
2. Lớp DB SQLite + schema `symbols` + `candle` (tạo bảng khi khởi động).
3. `universe`: lấy danh sách mã (dùng `tv().screener` phân trang) → ghi `symbols`.
4. Kho nến: lấy/cập nhật `candle` (dùng lại `HistoryClient`), backfill toàn bộ lịch sử.
5. Hàm lọc on-demand: đọc `candle` → (gộp W/M nếu cần) → tính SMA/RSI theo tham số → dò điều kiện.
6. Gói việc cập nhật nến thành lệnh `flask screener-refresh`; đặt Task Scheduler (~16:00).
7. API `/api/screener/signals` + `/types` (+ `signal_cache` nếu cần tăng tốc).
8. Giao diện bộ lọc.
9. Test (pytest cho dò tín hiệu với dữ liệu dựng sẵn; node test cho parity công thức).

## 11. Cần chốt trước khi làm

- Danh mục tín hiệu & tham số mặc định ở mục 1 có đúng ý không (cặp SMA nào, ngưỡng RSI nào).
- Universe: chỉ HOSE/HNX/UPCOM? có gồm chỉ số/quỹ không?
- Khung D (lưu) + W/M (gộp lại) đủ cho giai đoạn đầu chưa, hay cần intraday ngay (phải gắn nguồn realtime).
- Cho phép gọi nguồn để backfill lịch sử (VNDirect — đã dùng sẵn cho biểu đồ, không phải nguồn mới).

## 12. Triển khai & chi phí (hosting)

> Khảo sát giá **cuối 2026**, lấy từ blog bên thứ ba — hosting hay đổi giá, **xác nhận lại trên trang
> pricing chính thức** trước khi chốt (nhất là free plan Fly.io đổi 11/2026, chính sách thu hồi máy
> "rảnh" của Oracle, và mốc ngày của tài khoản AWS).

### 12.1 App cần bao nhiêu tài nguyên (khung Ngày)

| Tài nguyên | Nhu cầu thực | Vì sao |
|---|---|---|
| Đĩa | ~0.4 GB hiện tại, **+~24 MB/năm** | 1600 mã × ~250 phiên/năm × ~60 byte; vài GB là thừa chục năm |
| RAM | ~150–300 MB (web) + vài chục MB (lọc) | lọc **stream từng mã** (đọc đuôi → tính → bỏ) nên RAM phẳng, không theo kích thước DB |
| CPU | ~0.1–0.5s/lần lọc; backfill **nghẽn ở mạng** | backfill chủ yếu *chờ* HTTP (ít CPU); lọc là burst ngắn |

→ **512 MB RAM + 0.5 vCPU + vài GB đĩa là dư.** *Cảnh báo:* nếu sau này lưu nến **phút/giờ cho toàn bộ
mã** thì khác hẳn (~100 triệu dòng/năm → nhiều GB/năm) → phải tính lại; khung Ngày thì mãi nhỏ.

### 12.2 So sánh nền tảng (cho app 1 web 24/7 + SQLite + 1 cron/ngày, ít người dùng)

| Nền tảng | Chi phí/tháng | Ngủ khi rảnh? | Đĩa cho SQLite | Ghi chú |
|---|---|---|---|---|
| **Oracle Cloud Always Free** (VM ARM A1) | **0đ** vĩnh viễn | Không | Có (tới ~200 GB) | Dư sức (2 OCPU/12 GB). **Tự quản VM**; A1 hay "hết chỗ"; cần thẻ. Có thể bị thu hồi nếu CPU <20% suốt 7 ngày |
| **Fly.io** (máy 512 MB) | ~**0đ** (trong $5 free) → ~$3.7 | Không | Volume $0.15/GB | Deploy Docker; chọn **region Singapore** gần VN. *Đừng lấy máy 256 MB* |
| **Render Starter** | ~**$7.5** | Không (bản trả phí) | Có ($0.25/GB) | DX mượt, hóa đơn ổn định. Bản free **ngủ + không gắn được đĩa** |
| **PythonAnywhere Developer** | **$10** | Không | Có sẵn | Đơn giản nhất cho Python; có always-on task + task theo lịch |
| **Railway Hobby** | ~**$10–15** | Không | Volume | Container rảnh vẫn tốn tiền → đắt hơn cho 24/7 |
| **Hetzner VPS** (CAX11) | ~**€3.8 (~$4)** | Không | Có | Giá cố định, ổn định. Đặt EU → trễ hơn tới VN |

**Khuyến nghị:** 0đ thật + chịu tự quản VM → **Oracle Always Free**; gần 0đ ít vận hành → **Fly.io
512 MB (Singapore)**; dễ nhất chấp nhận ~$7–10 → **Render Starter / PythonAnywhere**.

**Tiết kiệm:** dùng **SQLite, KHÔNG mua managed Postgres** (bớt ~$6–7/tháng); **cron** có thể để
GitHub Actions/cron-job.org gọi endpoint có khóa (0đ) — nhưng đĩa bền thì vẫn phải có.

### 12.3 Phương án AWS (tài khoản hiện có — $100 credit / 166 ngày)

Dùng **EC2 (ARM Graviton) + SQLite trên EBS + cron** — ánh xạ 1:1 với kế hoạch, **không khóa vào AWS**:

| Thành phần | Chọn | Ghi chú |
|---|---|---|
| Máy chủ | **EC2 `t4g.small`** (2 vCPU/2 GB) | `t4g.micro` (1 GB) cũng đủ; `small` thoải mái lúc backfill |
| Đĩa SQLite | **EBS gp3 ~20 GB** | bền qua restart |
| Job/ngày | **cron** gọi `flask screener-refresh` ~16:00 | không cần dịch vụ riêng |
| Web | gunicorn + nginx + systemd | app Flask y nguyên |
| Region | **Singapore `ap-southeast-1`** | gần VN hơn Sydney (~30–60ms vs ~130–170ms); credit dùng chung mọi region |

**Tránh:** RDS/Aurora (SQLite đủ; RDS nhỏ nhất ~$12–15/tháng ngốn credit), **Amplify/Lambda** (không hợp
SQLite+always-on, lại khóa vào AWS).

**Chi phí (xấp xỉ, xác nhận ở AWS Pricing Calculator):** `t4g.small` ≈ ~$12–14/tháng, `t4g.micro` ≈
~$6–7/tháng; EBS 20 GB ≈ ~$2/tháng; egress ~0đ. Suốt ~5,5 tháng còn lại đều **lọt trong $100** →
chạy free tới khi hết credit.

**Vòng đời credit (quan trọng):** gói free kết thúc khi **đến 6 tháng/166 ngày HOẶC hết $100 — cái nào
trước** (với instance nhỏ thì **thời gian là trần**). Hết hạn: tài khoản **đóng**, EC2 **tắt** (app
ngừng), **dữ liệu giữ thêm 90 ngày**. Trong 90 ngày: **nâng gói trả phí** (mở lại, lấy lại nguyên trạng
+ credit dư) *hoặc* **tải data đi** dựng nơi khác. 90 ngày chỉ để *cứu data*, **không** phải app chạy
tiếp → muốn liên tục phải quyết **trước ngày ~150**. (AWS không có EC2 free vĩnh viễn như Oracle.)

### 12.4 Backup & đường dời dữ liệu

Toàn bộ data nằm trong **một file SQLite** → dời = **copy file đó** sang máy mới, chạy lại app trỏ vào
nó là xong (SQLite chạy mọi OS/CPU). Nền mới bắt buộc Postgres → `sqlite3 .dump` / `pgloader` một lần.

Ba lớp an toàn (bật ngay từ đầu, đừng đợi hết hạn):
1. **Sao lưu định kỳ** file SQLite ra S3 (hoặc scp về máy/Drive) sau mỗi lần cron — file ~0.4 GB trên
   S3 ≈ ~$0.01/tháng.
2. **Code đã ở Git** → chỉ cần backup *file DB + config/secrets*.
3. **Nến tái tạo được** từ VNDirect (chạy lại backfill là có lại) → thứ *bắt buộc* backup chỉ là **dữ
   liệu người dùng** (bộ lọc đã lưu, tài khoản sau này) vì cái đó không tái tạo được.
```
