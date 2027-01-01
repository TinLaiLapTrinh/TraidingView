/* Ichimoku dự phóng: Ichimoku Trịnh Phát (ichimoku.js) + đường dự phóng và các điều kiện đi kèm
 * Dùng để: xem các đường Ichimoku có thể đi tới đâu và giá đang có chỗ đỡ, chỗ cản nào.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#phụ-lục-ichimoku-dự-phóng
 *
 *   Bộ số mặc định giống Ichimoku Trịnh Phát: 9 – 17 – 26 – 26 – 26; 65 – 129, cùng màu và độ đậm (người dùng chọn ngày 22/12/2026,
 *     bỏ bộ 17 – 26 – 52 trước đây). Bộ 17 – 26 – 52 dễ đoán hơn vài phần nhưng lệch số với Ichimoku Trịnh Phát người dùng đang đọc.
 *     Trang backtest (mo_phong_backtest.py) vẫn chạy bộ 17 – 26 – 52 riêng của nó: các con số đo độ tin cậy dưới đây lấy từ đó.
 *   Tầm dự báo là một số chung cho mọi thứ: p.ahead, mặc định 10 nến (trước đây 26). Quá 10 nến thì đường Ichimoku sai nhanh:
 *     Kijun khung ngày trúng trong 1 ATR 79% số lần ở nến 10, còn 35% ở nến 26. Mây vẫn dịch tới p.shift = 26 nến theo luật
 *     Ichimoku, nên 26 nến mây đầu đã biết trước và mây dự phóng là p.ahead nến nối sau đó.
 *   Tenkan, Kijun dự phóng (cách M, "mô phỏng"): lấy 100 đoạn giá đã có của chính mã này và bản lật ngược của chúng
 *     (để không nghiêng sẵn về phía nào), đặt vào giá hiện tại, tính MID(n) trên từng đoạn rồi lấy trung vị.
 *     Mây cản giá: đoạn nào phải đi sâu vào mây d ATR thì trọng số còn e^(−0,2·d). Mây dày muốn xuyên qua phải đi sâu nên
 *     đường nghiêng ra xa mây (bật lại), mây mỏng hay khe mây thì gần như không cản. Trong 10 nến giá ít khi kịp vào sâu nên
 *     lực đẩy rất nhẹ: mây dày đẩy Kijun khung ngày khoảng 0,04 ATR, còn ở 26 nến là 0,5 ATR.
 *     RESIST chọn ở mức mạnh nhất mà sai số 10 nến đầu chưa tăng. Tỉ lệ đoạn giá xuyên hẳn qua mây = khả năng vượt mây.
 *   Đường khác, và khi mã có quá ít nến (cách N, "nới đỉnh/đáy"): không đoán giá lên hay xuống, chỉ tính hai việc chắc chắn:
 *     đỉnh/đáy cũ rơi dần khỏi cửa sổ n nến, và giá dao động nên lập đỉnh, đáy mới ở cả hai phía,
 *     cách giá một đoạn nửa chuẩn bề rộng 0,4·ATR·√h sau h nến. MID(n) = trung điểm hai mức kỳ vọng đó.
 *     Senkou B và dao găm cộng thêm một nửa phần do đà: giá đi tiếp theo độ dốc 20 nến, mỗi nến yếu đi còn 90%.
 *   Mọi đường dự phóng nét đứt, đậm 10 nến đầu, từ nến 11 mảnh và nhạt hơn (người dùng chọn). Từ 01/01/2027 Tenkan, Kijun, hai dao găm cũng có đầu mũi tên (ARROWED);
 *     trước đó chỉ mũi tên giá màu trắng có đầu
 *     mũi tên (người dùng yêu cầu 25/12/2026): đường Ichimoku, đường tới khe mây là mức giá của đường đó, không phải hướng giá,
 *     nên vẽ nét đứt không đầu mũi tên. Đoạn đáng tin theo backtest của từng đường thì ghi ở câu giải thích khi rê chuột.
 *   Tenkan, Kijun VẼ trên biểu đồ (người dùng chọn 01/01/2027, theo ảnh mẫu AmiBroker ngành Ngân hàng khung Tháng): không lấy trung vị của
 *     cách M nữa mà chỉ để nến cũ rơi dần khỏi cửa sổ (settle): sau k nến, MID tính trên n − k nến đã có gần nhất, không thêm nến giả định.
 *     Đường đi ngang rồi xuống / lên từng bậc tới nến n − 1 (Tenkan 9: 8 nến, Kijun 17: 16 nến), chỗ đó là giữa đỉnh và đáy của nến cuối; sau
 *     đó không còn nến cũ nên đi ngang tới hết tầm dự phóng (người dùng chọn 01/01/2027, trước đó dừng ở nến n − 1). Đoạn nối ngang này sai
 *     ngang với nối bằng giá hiện tại hay bằng cách M (Tenkan khung Ngày nến 26: đều 2,8 ATR), chỉ để xem.
 *     Đã so với ảnh mẫu: bộ 9 – 17 trùng số nến đi ngang và các bậc, bộ 17 – 26 thì Kijun đi lên, ngược với ảnh. Senkou A dự phóng là
 *     trung bình của hai đường này. Cách M vẫn chạy bên trong cho kịch bản giá, khả năng xuyên mây và trang backtest.
 *   Nét vẽ đường Ichimoku dự phóng đi ngang, chỉ bẻ chéo ở nến mà đỉnh hay đáy cũ rơi khỏi cửa sổ n nến (stepsOf), như đường trong
 *     lịch sử. Số dự phóng là trung vị nên đổi từ từ, nối từng nến thì thành đường cong. Chỉ đổi nét vẽ, con số giữ nguyên.
 *   Kịch bản giá (scenarioOf): không đoán một đường, mà đếm trong các kịch bản của cách M xem giá chạm vùng nào TRƯỚC.
 *     1. Mỗi phía của giá chọn một vùng đích, cách giá chừng 0,6 – 5 ATR (xem reachOf). Các mốc sát nhau gom thành một vùng. Điểm của vùng:
 *        Kijun, khe mây, mây mỏng của 5 khung 1 giờ, 4 giờ, Ngày, Tuần, Tháng: 1 điểm nếu thuộc ba khung ưu tiên (tầm 10 nến: các
 *        khung nhỏ, đang xem Ngày thì 1 giờ, 4 giờ, Ngày; tầm 26 nến: Ngày, Tuần, Tháng; xem favored), khung khác 0,5 điểm;
 *        mốc khác (dao găm, Senkou B mây dày, đỉnh/đáy cũ, vùng phân phối giá, hai dải Bollinger) mỗi mốc 0,25 điểm.
 *        Đích (người dùng chọn 22/12/2026): vùng có khe mây / mây mỏng đứng trước mọi vùng khác, xếp theo điểm phần mây × khả năng
 *        chạm; Kijun cùng vùng làm vùng nặng điểm hơn. Giá đã ở bên kia Kijun của khung ưu tiên (vừa vượt Kijun, hướng về mây) thì
 *        vùng mây phía đó thêm 0,5 điểm mỗi khung. Phía nào không có vùng mây thì đích là vùng có điểm × khả năng chạm lớn nhất.
 *        Đo trên 60 mã khung ngày 2014-2026 (kiểm từ 2023): xác suất báo ra vẫn khớp (báo 65% đúng 66% ở tầm 10 nến); phần cộng
 *        khi giá đã qua Kijun làm số báo ra kém đi chừng 0,1%, giữ vì là cách đọc người dùng chọn. Khung 1 giờ, 4 giờ chưa đo được
 *        trên quá khứ (web chỉ tải 180 ngày nến giờ).
 *     2. Kịch bản đi tới vùng nhiều điểm được nặng thêm e^(0,1·điểm); Tenkan, Kijun dùng chung trọng số này nên nghiêng cùng giá.
 *     3. Xác suất = trung bình của tỉ lệ kịch bản và tỉ lệ khoảng cách (vùng gần hơn dễ chạm trước hơn): chỉ 200 kịch bản nên
 *        tỉ lệ đếm được còn nhiễu, trộn như vậy thì số báo ra khớp với quá khứ (báo 64% thì đúng khoảng 63%).
 *        Riêng khung Tháng quá ít dữ liệu: báo 64% mà chỉ đúng 52%, nên độ tin cậy luôn ghi là thấp.
 *     Kịch bản chạm vùng nào trước không còn vẽ thành mũi tên (25/12/2026): nó vẫn chọn vùng đích, nghiêng trọng số các kịch bản
 *     và ghi ở chú thích (dòng "Chạm vùng trước").
 *   Mũi tên giá (người dùng chọn 25/12/2026, gộp mũi tên Tổng hợp và đường giữa vùng vào đây): mỗi mũi tên chỉ một mức giá ở phiên
 *     thứ N (p.ahead), luôn trong vùng vận động; % là khả năng giá đóng cửa phiên N cách đầu mũi tên trong ±p.tol% (tính trên các
 *     kịch bản đã cân trọng số). Mức trúng nhiều nhất là mũi tên chính, vẽ đậm; các mức sau không trùng phần trúng với mức trước,
 *     vẽ mảnh và nhạt dần, từ p.least% mới vẽ, tối đa p.arrows mũi tên (destinations). Mũi tên phụ là kịch bản dự phòng để bớt
 *     chủ quan, không bao giờ ghi % cao hơn mũi tên chính (xem CALIB).
 *     Vùng thời gian và Fibonacci (ctx.timing, web và trang backtest đều bật): đếm 9, 17, 26... từ đỉnh, đáy gần nhất để biết mũi
 *     tên dừng ở nến nào (turnsOf, arriveAt), thêm mức Fibonacci vào các mốc 0,25 điểm. Đưa lên web theo yêu cầu của người
 *     dùng, KHÔNG phải vì đoán đúng hơn: đo trên quá khứ chưa thấy đúng hơn.
 *     Bollinger chỉ làm đích và báo dải đang co hay phình: đo 5 khung, vị trí trong dải không báo trước được hướng.
 *   Vùng vận động: p.cover% kịch bản (mặc định 80%) nằm trong đó ở từng nến tới.
 *   Dự đoán AI (người dùng chọn 28/12/2026): trên biểu đồ, đường tím và dải tím ±0,67σ (lúc đầu ±2σ, rồi ±1σ, người dùng thu hẹp cùng ngày) thay
 *     cho mũi tên giá trắng và vùng vận động. Mũi tên trắng nét đứt đậm (trustArrow, cùng ngày) chỉ còn cho dự đoán uy tín: loại đã
 *     đo đúng từ 60/100, tới nay chỉ học máy tin cao (±1 ATR sau 10 phiên).
 *     Server tính bằng đúng code trang backtest (/api/forecast/ai, app/services/ai_forecast.py, ichimoku_forecast/cung_cau.py):
 *     theo xu hướng SMC, gặp vùng cản / hỗ trợ thì đi ngang 3–5 phiên rồi vượt hoặc quay đầu. Chỉ khung Ngày, như backtest. Dải tím
 *     như Bollinger quanh MA20 nhưng đường giữa là giá dự đoán. Đo trên 120 mã vẫn lệch nhiều hơn đoán giá đứng yên (AI_MEASURED).
 *     Mũi tên giá và vùng vận động vẫn được tính (ô Tổng hợp khi chưa có đường AI, dòng "Chạm vùng trước", dự phóng cũ), chỉ không vẽ.
 *   Mây mỏng: chỗ mây dày dưới 1 ATR hoặc đổi màu trong các nến dự phóng, xét đủ 5 khung dù đang xem khung nào.
 *   Khe mây:  giá vừa vượt mây, mây trong các nến dự phóng đổi màu ở chỗ mỏng → giá có thể hướng về chỗ đó.
 *   Dao găm:  DG dưới giá = hỗ trợ, trên giá = kháng cự.
 *     Khả năng vượt = tỉ lệ kịch bản của cách M đóng cửa qua khỏi mức hiện tại của DG trong các nến dự phóng.
 *   Vùng đỡ / vùng cản: từ 2 mốc trở lên (dao găm, Kijun, mép mây, đỉnh/đáy cũ) nằm sát nhau dưới / trên giá.
 *
 * Cùng công thức với ichimoku_forecast/mo_phong_backtest.py (bản có backtest). Bản này bỏ cách C (Ridge):
 * nó phải học trên nhiều mã cùng lúc nên không chạy được ở trình duyệt, và backtest cho thấy gần như không giúp thêm.
 * Ưu tiên Kijun, khe mây, mây mỏng là cách đọc người dùng chọn: backtest chưa thấy chúng hút giá hơn mốc khác cùng khoảng cách.
 * Đường khe mây (giá vừa vượt mây), hai trendline tự nối và dòng "Tín hiệu" chỉ để xem, không tham gia phần dự phóng.
 * Đã thử cho RSI, MACD, DMI, MFI, Aroon, Vortex, Supertrend, RVGI, Bollinger, MA200, vị trí so với Kijun, mây và nến + khối lượng
 * (nến nhấn chìm, búa / sao băng, nến tăng giảm kèm khối lượng lớn) nghiêng xác suất (22/12/2026, 60 mã khung ngày, chọn trên
 * 2019-2022, kiểm 2023-2025): 2023, 2024 kém đi (tới 0,9%), chỉ 2025 tốt hơn dưới 0,5%, nên không đưa vào công thức.
 * Trang backtest nhúng nguyên file này để tính lại khi người xem tự vẽ trendline. Các mục của ctx ngoài phần chung (core.js):
 *   ctx.drawn   [{ name, at: (nến) → giá }]: trendline vẽ tay, là mốc di chuyển theo từng nến như Kijun (xem DRAWN)
 *   ctx.timing  true: tính vùng thời gian và Fibonacci
 *   ctx.project false: không tính dự phóng, chỉ phần Ichimoku, mây mỏng, vùng đỡ / cản (dự phóng chỉ bật ở nút Dự phóng, 31/12/2026)
 *   ctx.frames  chỉ trang backtest: Kijun và mây mỏng của các khung đã tính sẵn (dạng multiFrame trả về), thay cho ctx.source
 *   ctx.ai      () → kết quả /api/forecast/ai của mã đang xem, null khi đang tải hoặc lỗi: đường Dự đoán AI (aiShapes), chỉ khung Ngày
 */

(function (I) {
  "use strict";

  const { TA } = I;
  const base = I.get("ichimoku");

  const SLOPE_N = 20; // độ dốc giá: hồi quy trên 20 nến
  const PHI = 0.9; // đà giá mỗi nến còn 90% nến trước
  const ATR_N = 14;
  const NEAR = 0.25; // khe cách giá dưới 0,25 ATR: coi như đã tới nơi, không còn hướng
  const SWING = 5; // đỉnh/đáy cũ: cao/thấp nhất trong 5 nến mỗi bên
  const MAX_ZONES = 2; // chỉ vẽ 2 vùng gần giá nhất ở mỗi phía
  const DAY = 86400;

  // Tenkan, Kijun, Chikou, hai dao găm lấy nguyên màu và độ đậm của Ichimoku Trịnh Phát (ichimoku.js). Riêng mép mây trầm hơn để
  // nhường chỗ cho đường dự phóng. Trendline tự nối mặc định ẩn: dễ lẫn với trendline vẽ tay, là đường duy nhất có tham gia phép tính.
  const COLORS = { senkouA: "#8a93a6", senkouB: "#d28e05" };

  // Chọn trên nến ngày trước 2023 của 99 mã rồi kiểm từ 2023: ít sai hơn cách cũ ở mọi năm 2014-2026.
  const WIDE = 0.4; // sau h nến, đỉnh/đáy mới cách giá cỡ WIDE·ATR·√h
  const LEAN = { tenkan: 0, kijun: 0, senkouB: 0.5, dg1: 0.5, dg2: 0.5 }; // phần đà cộng thêm của từng đường

  // Mô phỏng: 100 đoạn dài p.ahead nến, bắt đầu cách nhau 2 nến. 200 đoạn sát nhau cho cùng sai số mà nặng máy gấp đôi.
  const SIMULATED = ["tenkan", "kijun"];
  // Bốn đường vẽ từng bậc như trong lịch sử (settle, hold: chỉ đi một chiều), luôn có đầu mũi tên ở cuối (người dùng chọn 01/01/2027). Mây không nằm trong này.
  const STEPPED = ["tenkan", "kijun", "dg1", "dg2"];
  const HAIR = 0.25; // ATR: mây có chỗ hẹp dưới mức này (đo theo mọi hướng) là cực mỏng, được khoanh tròn
  // Eo mây: chỗ mây thắt lại, hẹp dưới NECK ATR và hai bên đều rộng hơn từ NECK_RATIO lần (người dùng khoanh trên DXG 1h, 01/01/2027).
  const NECK = 0.4;
  const NECK_RATIO = 1.3;
  const BAR_WIDE = 0.15; // một nến theo chiều ngang tính bằng bao nhiêu ATR khi đo bề dày mây: cỡ tỷ lệ nhìn thấy khi phóng to vừa phải
  const TINY_STEP = 0.1; // ATR: Tenkan, Kijun dự phóng đổi ít hơn mức này thì vẽ ngang tiếp, khỏi thành mũi nhọn ở chỗ nối (01/01/2027)
  const SAMPLES = 100;
  const EVERY = 2;
  const MIN_SAMPLES = 30; // ít hơn thì trung vị nhảy lung tung: dùng cách nới đỉnh/đáy
  const RESIST = 0.2;

  // Kịch bản giá, khoảng cách tính bằng ATR; chọn trên nến ngày của khoảng 100 mã, kiểm lại trên đủ 6 khung.
  // Đích không quá gần (một hai nến dao động thường là chạm, không nói lên điều gì) và không quá xa (ngoài tầm đi của giá).
  // 26 nến là 1 – 8 ATR; quãng giá đi được tỉ lệ với căn bậc hai của số nến, nên 10 nến là 0,62 – 4,96 ATR.
  // Đo trên nến ngày với 5, 10, 15, 20, 26 nến: xác suất báo ra đều khớp.
  const reachOf = (p) => ({ least: Math.sqrt(p.ahead / 26), most: 8 * Math.sqrt(p.ahead / 26) });
  const OTHER = 0.25; // điểm của mốc không thuộc nhóm ưu tiên (Kijun, khe mây, mây mỏng = 1 điểm)
  // Chọn đích (người dùng chọn ngày 22/12/2026): vùng có khe mây / mây mỏng của nhiều khung đứng trước mọi vùng khác, Kijun cùng chỗ
  // làm vùng nặng điểm hơn, tức xác suất cao hơn. Ba khung quanh khung đang xem được ưu tiên: tầm ngắn lấy các khung nhỏ (đang xem
  // Ngày thì 1 giờ, 4 giờ, Ngày), tầm dài lấy các khung lớn (Ngày, Tuần, Tháng); khung khác vẫn tính, nhẹ hơn. Giá đã ở bên kia Kijun
  // so với đích (vừa vượt Kijun, hướng về mây) thì phía đó nặng thêm. Phía nào không có vùng mây thì lùi về cách chọn theo điểm.
  const LONG_FROM = 18; // tầm từ 18 nến trở lên là dài hạn: nút 5, 10, 15 là tầm ngắn, nút 20, 26 là tầm dài
  const AWAY_FRAME = 0.5; // điểm của Kijun, mây ở khung ngoài ba khung ưu tiên
  const BEYOND = 0.5; // mỗi khung ưu tiên có Kijun nằm sau giá (giá đi về phía đích đã qua Kijun) cộng chừng này điểm cho vùng mây phía đó
  const DRAWN = 3; // điểm của trendline người xem tự vẽ: bằng mức tối đa MOST, vì họ đã chủ động chọn đường này
  const PULL = 0.1; // mỗi điểm làm kịch bản nặng thêm chừng 10%, mức mạnh nhất mà xác suất báo ra còn khớp quá khứ
  const MOST = 3; // chỉ tính tới 3 điểm
  const BLEND = 0.5; // phần của mô phỏng trong xác suất, còn lại là tỉ lệ khoảng cách
  const SURE = [0.6, 0.7]; // độ tin cậy của kịch bản chính: từ 60% là khá, từ 70% là cao
  const ROWS = 24; // vùng phân phối giá: chia đoạn giá của DG dài hạn thành 24 bậc như VPVR
  const CROWDED = 1.5; // bậc có khối lượng từ 1,5 lần trung bình
  const BAND_N = 20; // Bollinger Bands mặc định (20, 2), xem bollinger.js
  const BAND_K = 2;
  const BAND_PAST = 126; // dải co hay phình: so với trung bình khoảng nửa năm nến ngày

  // Vùng thời gian Ichimoku và Fibonacci ngắn, chỉ dùng khi có ctx.timing. Số lấy từ docs/ky-thuat-ve-duong-du-doan.md, mục 3 và 5.
  const COUNTS = [9, 17, 26, 33, 42, 65, 76, 129, 172, 226, 257];
  const COUNTED = 3; // đếm từ 3 đỉnh và 3 đáy gần nhất
  const SLIP = 1; // số đếm rơi lệch 1 nến vẫn tính
  const TURNS = 3; // lấy tối đa 3 nến nhiều số đếm hội tụ nhất...
  const APART = 4; // ...cách nhau ít nhất 4 nến...
  const SOONEST = 3; // ...từ nến thứ 3 trở đi
  const FIB = [0.236, 0.382, 0.5, 0.618, 0.786];

  const BOLD = 10; // mọi mũi tên đậm 10 nến đầu, dù TRUST bên dưới ngắn hay dài hơn; phần sau chỉ có khi người dùng chọn dự phóng xa hơn
  const FADES = [1, 1, 0.7, 0.5, 0.35]; // độ đậm của mũi tên giá theo thứ hạng (từ mũi tên thứ 2 đã vẽ mảnh, xem thin)

  // Đường MID(n) giữ được ≥ 75% số lần lệch dưới 1 ATR tới nến thứ mấy: [n, nến]. Đo trên tối đa 100 mã HOSE, HNX từ 2013.
  // Khung phút/giờ dùng số của khung Ngày.
  const TRUST = {
    D: [[1, 1], [9, 6], [17, 9], [26, 11], [52, 16], [65, 18], [129, 25]],
    W: [[1, 1], [9, 6], [17, 8], [26, 10], [52, 14], [65, 16], [129, 22]],
    M: [[1, 1], [9, 5], [17, 6], [26, 8], [52, 12], [65, 12], [129, 19]],
  };

  // Cùng cách đọc, cho bốn đường vẽ từng bậc (STEPPED): đo 01/01/2027 trên 50 mã từ 2014. Khung Tháng ít nến nên lấy số thấp hơn của Tuần
  // và bảng trên.
  const STEP_TRUST = {
    D: [[1, 1], [9, 6], [17, 8], [65, 13], [129, 20]],
    W: [[1, 1], [9, 6], [17, 8], [65, 12], [129, 18]],
    M: [[1, 1], [9, 5], [17, 6], [65, 12], [129, 18]],
  };

  const FIT = 5; // khoảng 80% chỉ được nới thang giá tối đa 5 ATR mỗi phía: khung Tháng dự phóng 26 nến rộng tới 13 ATR, nới hết thì nến bị ép dẹt

  // Mây dự phóng không dài hơn tầm dự báo: nó tính từ Tenkan, Kijun, Senkou B dự phóng.
  const kumoOf = (p) => Math.min(p.kumo, p.ahead);

  /* ---------- Dự phóng ---------- */

  /* Số nến dự phóng đáng tin của đường chu kỳ n (nội suy từ TRUST). */
  function trusted(n, res, tables = TRUST) {
    const table = tables[res] || tables.D;
    const k = table.findIndex(([period]) => period >= n);
    if (k < 1) return k === 0 ? table[0][1] : table[table.length - 1][1];
    const [[n0, t0], [n1, t1]] = [table[k - 1], table[k]];
    return Math.round(t0 + ((t1 - t0) * (n - n0)) / (n1 - n0));
  }

  /* Giá n nến tới khi đà hiện tại yếu dần. */
  function trendPath(close, count) {
    const price = close[close.length - 1];
    if (close.length < SLOPE_N) return new Array(count).fill(price);
    const mid = (SLOPE_N - 1) / 2;
    let top = 0;
    let bottom = 0;
    for (let k = 0; k < SLOPE_N; k++) {
      top += (k - mid) * close[close.length - SLOPE_N + k];
      bottom += (k - mid) ** 2;
    }
    let step = top / bottom;
    let at = price;
    return Array.from({ length: count }, () => (at += step *= PHI));
  }

  /* MID(n) tại từng nến tương lai: nến cũ còn trong cửa sổ + phần đường giá đã đi qua. */
  function project(high, low, path, n) {
    const last = high.length - 1;
    return path.map((_, k) => {
      let hi = -Infinity;
      let lo = Infinity;
      for (let j = Math.max(0, k + 1 - n); j <= k; j++) {
        hi = Math.max(hi, path[j]);
        lo = Math.min(lo, path[j]);
      }
      for (let m = 0; m < n - k - 1; m++) {
        hi = Math.max(hi, high[last - m]);
        lo = Math.min(lo, low[last - m]);
      }
      return (hi + lo) / 2;
    });
  }

  /* MID(n) ở `count` nến tới khi chỉ tính các nến đã có còn trong cửa sổ; hết nến cũ (từ nến n) thì giữ mức cuối. Xem đầu file. */
  function settle(high, low, n, count) {
    const last = high.length - 1;
    const mids = []; // mids[m]: trung điểm đỉnh, đáy của m + 1 nến gần nhất
    let hi = -Infinity;
    let lo = Infinity;
    for (let m = 0; m < n && m <= last; m++) {
      hi = Math.max(hi, high[last - m]);
      lo = Math.min(lo, low[last - m]);
      mids.push((hi + lo) / 2);
    }
    return Array.from({ length: count }, (_, k) => mids[Math.max(0, n - k - 2)]);
  }

  /* Đi ngang rồi đổi bậc, chỉ theo một chiều từ giá trị thật ở nến cuối (`start`) tới mức cuối tầm: đáy cũ rơi ra trước đỉnh cũ vài nến
   * thì số tính nhô lên rồi xuống ngay, vẽ đúng như vậy thành gấp khúc (người dùng không muốn, 01/01/2027). Bậc dưới `tiny` cũng bỏ. */
  function hold(values, start, tiny) {
    const end = values[values.length - 1];
    const way = Math.abs(end - start) < tiny ? 0 : Math.sign(end - start);
    let level = start;
    return values.map((v) => {
      const next = way > 0 ? Math.min(v, end) : Math.max(v, end);
      if (way * (next - level) >= tiny) level = next;
      return level;
    });
  }

  /* Các nến dự phóng mà MID(n) đổi ngay cả khi giá đứng yên: đỉnh hoặc đáy cũ rơi khỏi cửa sổ n nến, hoặc cửa sổ hết nến cũ.
   * Ở nến dự phóng k (1..count) cửa sổ còn n − k nến cũ, như project(). Trả các k đó, tăng dần. Đường dự phóng vẽ đi ngang rồi bẻ chéo
   * đúng ở những nến này như Tenkan, Kijun trong lịch sử (người dùng chọn ngày 24/12/2026). Chỉ đổi nét vẽ, không đổi số dự phóng. */
  function stepsOf(high, low, n, count) {
    const last = high.length - 1;
    const oldAt = (k) => {
      let hi = -Infinity;
      let lo = Infinity;
      for (let m = 0; m < n - k && m <= last; m++) {
        hi = Math.max(hi, high[last - m]);
        lo = Math.min(lo, low[last - m]);
      }
      return [hi, lo];
    };
    const steps = [];
    let before = oldAt(0);
    for (let k = 1; k <= Math.min(count, n); k++) {
      const now = oldAt(k);
      if (now[0] !== before[0] || now[1] !== before[1]) steps.push(k);
      before = now;
    }
    return steps;
  }

  /* Hàm sai số, xấp xỉ Abramowitz–Stegun 7.1.26 (lệch dưới 2 phần 10 triệu), x ≥ 0. JS không có sẵn. */
  function erf(x) {
    const t = 1 / (1 + 0.3275911 * x);
    return 1 - t * (0.254829592 + t * (-0.284496736 + t * (1.421413741 + t * (-1.453152027 + t * 1.061405429)))) * Math.exp(-x * x);
  }

  /* Trung bình của max(a, s·|Z|), Z chuẩn tắc: đỉnh cũ cách giá a, đỉnh mới cách giá một đoạn ngẫu nhiên cỡ s. */
  const expectedMax = (a, s) => a * erf(a / (s * Math.SQRT2)) + s * Math.sqrt(2 / Math.PI) * Math.exp(-((a / s) ** 2) / 2);

  /* MID(n) ở `count` nến tới khi giá dao động quanh mức hiện tại, không nghiêng về phía nào.
   * Hết n nến thì cửa sổ không còn nến cũ: giá trị khả dĩ nhất là chính giá hiện tại. */
  function projectWide(high, low, price, atr, n, count) {
    const last = high.length - 1;
    return Array.from({ length: count }, (_, k) => {
      if (n <= k + 1) return price;
      let up = 0;
      let down = 0;
      for (let m = 0; m < n - k - 1; m++) {
        up = Math.max(up, high[last - m] - price);
        down = Math.max(down, price - low[last - m]);
      }
      const s = WIDE * atr * Math.sqrt(k + 1);
      return price + (expectedMax(up, s) - expectedMax(down, s)) / 2;
    });
  }

  /* ---------- Mô phỏng từ giá cũ, có mây cản ---------- */

  /* Các đoạn giá `span` nến đã xong trước nến cuối, tính bằng ATR quanh giá lúc bắt đầu đoạn; kèm bản lật ngược. */
  function samplesOf(s, span) {
    const { close, atr } = s;
    const out = [];
    for (let m = 0, j = close.length - 1 - span; m < SAMPLES && j >= ATR_N - 1; m++, j -= EVERY) {
      if (!atr[j]) continue; // giá đóng băng
      const [c, h, l] = [close, s.high, s.low].map((v) => Float64Array.from({ length: span }, (_, k) => (v[j + 1 + k] - close[j]) / atr[j]));
      const flip = (v) => v.map((x) => -x);
      out.push({ close: c, high: h, low: l }, { close: flip(c), high: flip(l), low: flip(h) });
    }
    return out.length >= 2 * MIN_SAMPLES ? out : null;
  }

  /* Mây từ nến cuối (k = 0) tới p.ahead nến sau, tính bằng ATR quanh giá; đã biết trước nên không phải dự phóng.
   * side: 1 giá trên mây, −1 dưới mây, 0 trong mây; thick: bề dày trung bình; spanB: Senkou B. null = không có mây phía trước. */
  function cloudToCome(s, p) {
    const last = s.close.length - 1;
    const from = last - p.shift;
    const reach = Math.min(p.ahead, p.shift);
    if (reach < 1 || from < 0 || s.senkouA[from] === null || s.senkouB[from] === null) return null;
    const top = [];
    const bottom = [];
    const spanB = [];
    let thick = 0;
    for (let k = 0; k <= reach; k++) {
      const [a, b] = [s.senkouA[from + k], s.senkouB[from + k]].map((v) => (v - s.close[last]) / s.atr[last]);
      top.push(Math.max(a, b));
      bottom.push(Math.min(a, b));
      spanB.push(b);
      if (k) thick += Math.abs(a - b) / reach;
    }
    return { top, bottom, spanB, thick, side: top[0] < 0 ? 1 : bottom[0] > 0 ? -1 : 0 };
  }

  /* Trọng số của từng đoạn giá theo độ sâu phải đi vào mây, và tỉ lệ đoạn xuyên hẳn sang phía bên kia (through). */
  function weigh(samples, cloud) {
    const weights = new Float64Array(samples.length).fill(1);
    if (!cloud || !cloud.side) return { weights, through: null };
    let passed = 0;
    let total = 0;
    samples.forEach(({ close }, m) => {
      let depth = 0;
      let out = false;
      for (let k = 1; k < cloud.top.length; k++) {
        const width = cloud.top[k] - cloud.bottom[k];
        const into = cloud.side > 0 ? cloud.top[k] - close[k - 1] : close[k - 1] - cloud.bottom[k];
        depth = Math.max(depth, Math.min(into, width));
        out = out || into > width;
      }
      weights[m] = Math.exp(-RESIST * depth);
      total += weights[m];
      if (out) passed += weights[m];
    });
    return { weights, through: passed / total };
  }

  /* Khả năng giá đóng cửa vượt qua mức cách giá `level` ATR trong các nến dự phóng: tỉ lệ đoạn giá qua được, theo trọng số.
   * path: mức đó ở từng nến tới, khi nó di chuyển (trendline); không có thì đứng yên ở `level`. */
  function chanceOf(samples, weights, level, path) {
    let passed = 0;
    let total = 0;
    samples.forEach(({ close }, m) => {
      total += weights[m];
      if (close.some((v, k) => (level > 0 ? v > (path ? path[k] : level) : v < (path ? path[k] : level)))) passed += weights[m];
    });
    return passed / total;
  }

  /* Trung vị có trọng số: mức mà hai bên nặng bằng nhau. Nhiều giá trị trùng nhau thì xếp trước sau thế nào cũng ra một số.
   * Đoạn gốc và đoạn lật ngược nặng như nhau nên hay chia đôi đúng bằng nhau; cộng số thực thì lệch ở chữ số cuối,
   * coi là bằng (tiny) để kết quả không phụ thuộc thứ tự cộng. */
  function weightedMedian(values, weights) {
    const order = Array.from(values, (_, i) => i).sort((i, j) => values[i] - values[j]);
    const half = weights.reduce((a, b) => a + b, 0) / 2;
    const tiny = 1e-9 * half;
    let sum = 0;
    let k = 0;
    while ((sum += weights[order[k]]) < half - tiny) k++;
    return sum > half + tiny ? values[order[k]] : (values[order[k]] + values[order[k + 1]]) / 2;
  }

  /* Các mức mà phần `parts` của tổng trọng số nằm từ đó trở xuống. */
  function quantiles(values, weights, parts) {
    const order = Array.from(values, (_, i) => i).sort((i, j) => values[i] - values[j]);
    const total = weights.reduce((a, b) => a + b, 0);
    return parts.map((part) => {
      let sum = 0;
      return values[order.find((i) => (sum += weights[i]) >= part * total - 1e-9) ?? order[order.length - 1]];
    });
  }

  /* MID(n) của từng đoạn giá nối vào nến cũ, tính bằng ATR quanh giá: [nến tới thứ k][đoạn]. */
  function linesOf(s, samples, n) {
    const last = s.close.length - 1;
    const [price, atr] = [s.close[last], s.atr[last]];
    const tops = [-Infinity]; // tops[m]: đỉnh của m nến gần nhất
    const bottoms = [Infinity];
    for (let m = 1; m < n; m++) {
      tops.push(Math.max(tops[m - 1], (s.high[last + 1 - m] - price) / atr));
      bottoms.push(Math.min(bottoms[m - 1], (s.low[last + 1 - m] - price) / atr));
    }
    return Array.from({ length: samples[0].close.length }, (_, k) => {
      const old = Math.max(0, n - k - 1); // số nến cũ còn trong cửa sổ
      return Float64Array.from(samples, ({ high, low }) => {
        let hi = tops[old];
        let lo = bottoms[old];
        for (let j = Math.max(0, k + 1 - n); j <= k; j++) {
          hi = Math.max(hi, high[j]);
          lo = Math.min(lo, low[j]);
        }
        return (hi + lo) / 2;
      });
    });
  }

  /* ---------- Kịch bản giá: chạm vùng nào trước ---------- */

  /* Bollinger Bands của mọi nến; ratio: dải cuối rộng gấp mấy lần trung bình BAND_PAST nến (null = chưa đủ nến). */
  function bandsOf(close) {
    const { middle, upper, lower } = I.get("bollinger").compute(close.map((v) => ({ close: v })), { period: BAND_N, mult: BAND_K });
    const width = upper.map((v, i) => (v === null ? null : v - lower[i])).slice(-BAND_PAST).filter((v) => v !== null);
    const usual = width.reduce((a, b) => a + b, 0) / width.length;
    return { middle, upper, lower, ratio: usual ? width[width.length - 1] / usual : null };
  }

  /* Mọi mốc có thể làm đích. off: cách giá bao nhiêu ATR (dương = trên giá); main: nhóm ưu tiên; wall: dao găm, Senkou B mây dày,
   * gặp giữa đường thì ghi chú; skip: chỉ để ghi chú, không làm đích.
   * Kijun của khung đang xem và trendline vẽ tay không nằm ở đây: chúng di chuyển, xem touchMoving. */
  /* Ba khung được ưu tiên khi chọn đích, theo khung đang xem và tầm dự báo (xem LONG_FROM). Khung phút, giây xét như 1 giờ. */
  function favored(res, p) {
    const at = Math.max(0, ORDER.indexOf(String(res)));
    const from = p.ahead >= LONG_FROM ? Math.min(at, 2) : Math.max(at, 2) - 2;
    return ORDER.slice(from, from + 3);
  }

  function marksOf(s, p, res, frames, cloud, bands, tops, bottoms, from, timing) {
    const last = s.close.length - 1;
    const price = s.close[last];
    const off = (v) => (v - price) / s.atr[last];
    const { least: start } = reachOf(p);
    const out = [];
    const add = (name, v, more) => v !== null && v !== undefined && out.push({ name, off: off(v), ...more });
    /* Mốc gần giá nhất ở mỗi phía, cách giá từ `least` ATR. */
    const nearest = (list, least, more) => {
      for (const way of [1, -1]) {
        const side = list.filter((m) => way * off(m.price) >= least);
        if (side.length) {
          const best = side.reduce((a, b) => (way * (b.price - a.price) < 0 ? b : a));
          add(best.name, best.price, more);
        }
      }
    };

    const top = favored(res, p);
    for (const f of frames) {
      const pts = top.includes(f.key) ? 1 : AWAY_FRAME;
      if (f.key !== res) add("Kijun", f.kijun, { main: true, pts, frame: f.label });
      if (f.spot) add(f.spot.twist ? "khe mây" : "mây mỏng", (f.spot.from + f.spot.to) / 2, { main: true, cloud: true, pts, frame: f.label });
    }
    for (const key of ["dg1", "dg2"]) add(`DG${p[key]}`, s[key][last], { wall: true });
    if (cloud) {
      const edge = [];
      for (let k = 1; k < cloud.spanB.length; k++) {
        if (cloud.top[k] - cloud.bottom[k] >= p.thin) edge.push({ name: "Senkou B mây dày", price: price + cloud.spanB[k] * s.atr[last] });
      }
      nearest(edge, start);
      nearest(edge, NEAR, { wall: true, skip: true });
    }
    nearest([...tops.map((j) => ({ name: "đỉnh cũ", price: s.high[j] })), ...bottoms.map((j) => ({ name: "đáy cũ", price: s.low[j] }))], start);
    if (timing && tops.length && bottoms.length) {
      const [high, low] = [s.high[tops[0]], s.low[bottoms[0]]];
      if (high > low) nearest(FIB.map((r) => ({ name: `Fibonacci ${String(r).replace(".", ",")}`, price: low + r * (high - low) })), start);
    }

    let hi = -Infinity;
    let lo = Infinity;
    for (let j = from; j <= last; j++) {
      hi = Math.max(hi, s.high[j]);
      lo = Math.min(lo, s.low[j]);
    }
    const step = (hi - lo) / ROWS;
    const rows = new Array(ROWS).fill(0);
    for (let j = from; j <= last && step; j++) {
      rows[Math.min(ROWS - 1, Math.floor(((s.high[j] + s.low[j] + s.close[j]) / 3 - lo) / step))] += s.volume[j];
    }
    const enough = (CROWDED * rows.reduce((a, b) => a + b, 0)) / ROWS;
    nearest(rows.flatMap((v, r) => (v && v >= enough ? [{ name: "vùng phân phối giá", price: lo + (r + 0.5) * step }] : [])), start);

    // Dải trên nằm dưới giá (giá đã vượt dải) thì không còn là đích.
    if (off(bands.upper[last]) > 0) add("dải trên Bollinger", bands.upper[last]);
    if (off(bands.lower[last]) < 0) add("dải dưới Bollinger", bands.lower[last]);
    return out;
  }

  const NEVER = Infinity;

  /* Nến đầu tiên từng kịch bản chạm mức cách giá `away` ATR về phía `way`; NEVER = không chạm. */
  const touchOf = (samples, way, away) =>
    samples.map(({ high, low }) => {
      const edge = way > 0 ? high : low;
      let k = 0;
      while (k < edge.length && way * edge[k] < away) k++;
      return k < edge.length ? k + 1 : NEVER;
    });

  /* Như touchOf, nhưng đích di chuyển. rows: [nến tới thứ k][kịch bản], là Kijun của chính kịch bản đó (linesOf): giá đi thì
   * Kijun cũng đi, thường hai bên gặp nhau giữa đường; hoặc là trendline, giống nhau ở mọi kịch bản.
   * Chỉ tính khi chỗ gặp vẫn ở phía `way` của giá hiện tại. level: các chỗ gặp, null = không gặp. */
  function touchMoving(samples, rows, way) {
    const level = [];
    const touch = samples.map(({ high, low }, m) => {
      const edge = way > 0 ? high : low;
      let k = 0;
      while (k < edge.length && !(way * rows[k][m] >= NEAR && way * (edge[k] - rows[k][m]) >= 0)) k++;
      const met = k < edge.length;
      level.push(met ? way * rows[k][m] : null);
      return met ? k + 1 : NEVER;
    });
    return { touch, level };
  }

  /* Vùng đích ở phía `way`: { away: mép gần giá nhất, marks, score, cloud, touch: nến từng kịch bản chạm vùng }.
   * moving: các mốc di chuyển [{ name, now: mức hiện tại, ATR quanh giá, rows: xem touchMoving, score, own | drawn }].
   * reach: reachOf. width: các mốc của một vùng cách nhau tối đa. half: nửa bề rộng dải Bollinger.
   * Điểm của mốc: score, không có thì pts (Kijun, mây theo khung, xem favored), không có nữa thì OTHER. cloud: điểm phần khe mây,
   * mây mỏng. Vùng có mây hoặc trendline vẽ tay (người xem đã chủ động chọn) luôn đứng trước, xếp theo điểm phần đó × sức nặng các
   * kịch bản chạm vùng; không vùng nào như vậy thì theo score × sức nặng. beyond: điểm cộng cho vùng có mây (BEYOND, xem forecast). */
  function aimOf(way, samples, weights, moving, marks, reach, width, half, beyond = 0) {
    const side = marks.filter((m) => !m.skip && way * m.off >= reach.least && way * m.off <= reach.most).map((m) => ({ ...m, away: way * m.off }));
    for (const { rows, now, ...mark } of moving) {
      if (way * now < reach.least) continue;
      const { touch, level } = touchMoving(samples, rows, way);
      const met = level.flatMap((v, m) => (v === null ? [] : [m]));
      if (met.length) side.push({ ...mark, main: true, touch, away: quantiles(met.map((m) => level[m]), met.map((m) => weights[m]), [0.5])[0] });
    }
    side.sort((a, b) => a.away - b.away);
    let best = null;
    for (let i = 0; i < side.length; ) {
      const list = side.slice(i).filter((m) => m.away - side[i].away <= width);
      i += list.length;
      const fixed = list.find((m) => !m.touch);
      const each = [...(fixed ? [touchOf(samples, way, fixed.away)] : []), ...list.flatMap((m) => (m.touch ? [m.touch] : []))];
      const touch = each.reduce((a, b) => a.map((k, m) => Math.min(k, b[m])));
      const cloud = list.reduce((acc, m) => acc + (m.cloud ? m.pts : 0), 0);
      const score = list.reduce((acc, m) => acc + (m.score || m.pts || (m.main ? 1 : OTHER)), 0) + (cloud ? beyond : 0);
      const heavy = touch.reduce((acc, k, m) => acc + (k < NEVER ? weights[m] : 0), 0); // sức nặng của các kịch bản chạm vùng
      const lead = cloud + list.reduce((acc, m) => acc + (m.drawn ? m.score : 0), 0);
      const worth = (lead || score) * heavy;
      if (!best || (lead > 0 && !best.lead) || (lead > 0 === best.lead > 0 && worth > best.worth)) best = { away: list[0].away, marks: list, score, cloud, lead, touch, heavy, worth };
    }
    if (best) return best;
    const away = Math.max(reach.least, half); // không có mốc nào ở phía này
    return { away, marks: [], score: 0, cloud: 0, lead: 0, touch: touchOf(samples, way, away) };
  }

  /* Xác suất giá chạm vùng đích phía trên trước, phía dưới trước, hoặc không chạm bên nào trong các nến dự phóng.
   * → { aims: [trên, dưới] gồm { way, away, marks, chance, at: nến mà một nửa kịch bản của phía đó đã chạm, walls: mốc cản giữa đường },
   *     still: xác suất không chạm, weights: trọng số cuối của các kịch bản } */
  function scenarioOf(samples, weights, moving, marks, reach, width, half, beyond = {}) {
    const aims = [1, -1].map((way) => ({ way, ...aimOf(way, samples, weights, moving, marks, reach, width, half, beyond[way]) }));
    const side = samples.map(({ close }, m) => {
      const [up, down] = aims.map((x) => x.touch[m]);
      if (up === down) return up === NEVER ? null : close[up - 1] > 0 ? 0 : 1; // chạm cả hai trong một nến: theo giá đóng cửa
      return up < down ? 0 : 1;
    });
    const final = weights.map((w, m) => (side[m] === null ? w : w * Math.exp(PULL * Math.min(MOST, aims[side[m]].score))));
    const share = [0, 0];
    final.forEach((w, m) => side[m] !== null && (share[side[m]] += w));
    const total = final.reduce((a, b) => a + b, 0);
    const any = (share[0] + share[1]) / total;
    aims.forEach((x, q) => {
      const near = aims[1 - q].away / (x.away + aims[1 - q].away);
      x.chance = any && any * (BLEND * (share[q] / (share[0] + share[1])) + (1 - BLEND) * near);
      const mine = side.flatMap((v, m) => (v === q ? [m] : []));
      x.at = mine.length ? quantiles(mine.map((m) => x.touch[m]), mine.map((m) => final[m]), [0.5])[0] : samples[0].close.length;
      x.walls = marks.filter((m) => m.wall && x.way * m.off >= NEAR && x.way * m.off < x.away && !x.marks.some((y) => y.name === m.name));
    });
    return { aims, still: 1 - any, weights: final };
  }

  /* ---------- Vùng thời gian Ichimoku: giá dễ tới đích ở nến nào ---------- */

  /* Đếm tới từ 3 đỉnh, 3 đáy gần nhất theo COUNTS, nến đỉnh/đáy là nến số 1. tops, bottoms: chỉ số nến, mới về cũ. spot: thinCloud.
   * → tối đa TURNS nến có nhiều số đếm hội tụ nhất, điểm cao đứng trước:
   *   [{ h: số nến nữa, score, cloud: khe mây hoặc mây mỏng cũng ở đó, from: [{ i: nến đỉnh/đáy, n: số đếm, top }] }] */
  function turnsOf(tops, bottoms, spot, last, count) {
    const hits = [tops, bottoms].flatMap((list, k) =>
      list.slice(0, COUNTED).flatMap((i) => COUNTS.map((n) => ({ i, n, top: k === 0, h: i + n - 1 - last }))).filter(({ h }) => h >= 1 && h <= count)
    );
    const all = [];
    for (let h = SOONEST; h <= count; h++) {
      const from = hits.filter((x) => Math.abs(x.h - h) <= SLIP);
      const cloud = Boolean(spot) && Math.abs(spot.k - h) <= SLIP;
      if (from.length || cloud) all.push({ h, score: from.length + (cloud ? 1 : 0), cloud, from });
    }
    const out = [];
    for (const t of all.sort((a, b) => b.score - a.score || a.h - b.h)) {
      if (out.length < TURNS && out.every((x) => Math.abs(x.h - t.h) >= APART)) out.push(t);
    }
    return out;
  }

  /* Nến tới đích: trong các nến của turnsOf, lấy nến gần nhất với lúc mô phỏng chạm đích (at). away: đích cách giá bao nhiêu ATR.
   * Ưu tiên nến mà tới đó giá không phải đi quá 1 ATR mỗi nến. null = không có nến nào trùng số đếm. */
  function arriveAt(turns, at, away) {
    const fit = turns.filter((t) => t.h >= away);
    return (fit.length ? fit : turns).reduce((a, b) => {
      const gap = a && Math.abs(b.h - at) - Math.abs(a.h - at);
      return !a || gap < 0 || (gap === 0 && b.score > a.score) ? b : a;
    }, null);
  }

  /* Chỗ kịch bản chạm vùng tới đích (dòng "Chạm vùng trước"): nến arrive và mức goal (ATR quanh giá). Đích có mốc di chuyển (trendline vẽ tay, rồi tới Kijun của khung đang
   * xem) thì dừng đúng trên đường đó ở nến ấy, miễn là nó còn nằm về phía đó của giá; không thì ở mép vùng gần giá. */
  function landing(x, moving, weights, turns) {
    const turn = arriveAt(turns, x.at, x.away);
    const arrive = turn ? turn.h : x.at;
    const mark = x.marks.find((m) => m.drawn) || x.marks.find((m) => m.own);
    const level = mark ? x.way * weightedMedian(moving.find((m) => m.name === mark.name).rows[arrive - 1], weights) : 0;
    return { turn, arrive, goal: x.way * (level >= NEAR ? level : x.away) };
  }

  const average = (a, b) => a.map((v, k) => (v + b[k]) / 2);

  /* Mũi tên giá: [{ price, chance }], trúng nhiều nhất đứng đầu. ends: giá đóng cửa cuối tầm của từng kịch bản (ATR quanh giá) và
   * trọng số; zone: vùng vận động ở nến cuối tầm; tol: sai số (0,03 = ±3%); most: tối đa mấy mũi tên; least: mũi tên phụ từ mức này.
   * Mức X trúng kịch bản có giá thật c khi |X − c| ≤ tol·c (như số đo "trong ±3% giá thật"). Phần trúng chỉ đổi khi X đi qua
   * c·(1 − tol) hoặc c·(1 + tol), nên thử điểm giữa của mọi đoạn giữa hai mốc đó trong vùng là tìm được đúng mức trúng nhiều nhất.
   * Nhiều đoạn liền nhau cùng trúng nhiều nhất thì lấy đoạn giữa. Mũi tên sau không được có phần trúng chồng lên mũi tên trước, nên
   * các % là những chuyện tách rời nhau, cộng lại không quá 100%. */
  function destinations(ends, price, atr, zone, tol, most, least) {
    const total = ends.weights.reduce((a, w) => a + w, 0);
    if (!(total > 0)) return [];
    const real = ends.close.map((x) => Math.max(0, price + atr * x));
    const cuts = [zone.from, zone.to];
    for (const c of real) for (const x of [c * (1 - tol), c * (1 + tol)]) if (x > zone.from && x < zone.to) cuts.push(x);
    cuts.sort((a, b) => a - b);
    const grid = cuts.length > 1 ? cuts.slice(1).map((x, k) => (cuts[k] + x) / 2) : [zone.from];
    const hit = grid.map((x) => real.reduce((a, c, m) => (Math.abs(x - c) <= tol * c ? a + ends.weights[m] : a), 0) / total);
    const [lo, hi] = [(x) => x / (1 + tol), (x) => x / (1 - tol)]; // giá thật trúng mức x nằm trong [lo, hi]
    const free = grid.map(() => true);
    const out = [];
    while (out.length < most) {
      let best = -1;
      for (let k = 0; k < grid.length; k++) if (free[k] && (best < 0 || hit[k] > hit[best] + 1e-12)) best = k;
      if (best < 0 || (out.length && hit[best] < least)) break;
      let end = best;
      while (end + 1 < grid.length && free[end + 1] && Math.abs(hit[end + 1] - hit[best]) < 1e-12) end++;
      const k = Math.floor((best + end) / 2);
      out.push({ price: grid[k], chance: hit[k] });
      for (let j = 0; j < grid.length; j++) if (lo(grid[j]) <= hi(grid[k]) && hi(grid[j]) >= lo(grid[k])) free[j] = false;
    }
    return out;
  }

  /* { tenkan, kijun, dg1, dg2 } → p.ahead giá trị tới; { senkouA, senkouB } → kumoOf(p) giá trị; null nếu đường chưa đủ nến.
   * cloud: mây phía trước (cloudToCome) kèm through, khả năng giá xuyên hẳn qua mây; null nếu không mô phỏng được.
   * pass: khả năng vượt từng dao găm. scene: scenarioOf, range: khoảng chứa 80% kịch bản ở từng nến; null nếu không mô phỏng được.
   * marksAt(cloud) → marksOf. half: nửa bề rộng dải Bollinger, tính bằng ATR. lines: ctx.drawn.
   * drawn: [{ name, now: trendline cách giá bao nhiêu ATR, chance: khả năng giá đóng cửa sang bên kia }].
   * turns: turnsOf, có thì mỗi vùng đích trong scene.aims thêm { turn, arrive, goal } (xem landing).
   * beyond: { 1: điểm, −1: điểm } cộng cho vùng mây ở phía trên / dưới, xem BEYOND. */
  function forecast(s, p, marksAt, half, lines = [], turns = null, beyond = {}) {
    const last = s.close.length - 1;
    const price = s.close[last];
    const atr = s.atr[last];
    const flat = new Array(p.ahead).fill(price);
    const trend = trendPath(s.close, p.ahead);
    const samples = samplesOf(s, p.ahead);
    const ahead = cloudToCome(s, p);
    const off = (v) => (v - price) / atr;
    const enough = (key) => s.close.length >= p[key];
    const out = {};
    for (const key of ["tenkan", "kijun", "senkouB", "dg1", "dg2"]) {
      if (!enough(key)) out[key] = null;
      else if (samples && SIMULATED.includes(key)) out[key] = linesOf(s, samples, p[key]); // đợi có trọng số cuối mới lấy trung vị
      else {
        const wide = projectWide(s.high, s.low, price, atr, p[key], p.ahead);
        const [still, moving] = [flat, trend].map((path) => (LEAN[key] ? project(s.high, s.low, path, p[key]) : wide));
        out[key] = wide.map((v, k) => v + LEAN[key] * (moving[k] - still[k]));
      }
    }
    out.cloud = null;
    out.pass = { dg1: null, dg2: null };
    out.scene = null;
    out.range = null;
    out.ends = null;
    out.drawn = [];
    if (samples) {
      const { weights, through } = weigh(samples, ahead);
      if (ahead) out.cloud = { ...ahead, through };
      for (const key of ["dg1", "dg2"]) {
        if (s[key][last] !== null) out.pass[key] = chanceOf(samples, weights, off(s[key][last]));
      }
      const moving = out.kijun ? [{ name: "Kijun", own: true, now: off(s.kijun[last]), rows: out.kijun }] : [];
      const marks = marksAt(ahead);
      for (const { name, at } of lines) {
        const now = off(at(last));
        const path = Array.from({ length: p.ahead }, (_, k) => off(at(last + 1 + k)));
        moving.push({ name, drawn: true, score: DRAWN, now, rows: path.map((v) => new Array(samples.length).fill(v)) });
        marks.push({ name, off: now, wall: true, skip: true }); // không làm đích thì vẫn có thể cản giữa đường
        out.drawn.push({ name, now, chance: chanceOf(samples, weights, now, path) });
      }
      out.scene = scenarioOf(samples, weights, moving, marks, reachOf(p), p.zone, half, beyond);
      const final = out.scene.weights;
      if (turns) for (const x of out.scene.aims) Object.assign(x, landing(x, moving, final, turns));
      for (const key of SIMULATED) out[key] = out[key] && out[key].map((row) => price + atr * weightedMedian(row, final));
      const cover = p.cover ?? 80; // %: chia 200 cho ra đúng 0,1 và 0,9 ở mặc định (học máy dùng vùng này làm đặc trưng)
      out.range = Array.from({ length: p.ahead }, (_, k) => {
        const [from, to] = quantiles(samples.map(({ close }) => close[k]), final, [(100 - cover) / 200, (100 + cover) / 200]);
        return { from: Math.max(0, price + atr * from), to: price + atr * to };
      });
      out.ends = { close: samples.map(({ close }) => close[p.ahead - 1]), weights: final }; // giá cuối tầm của từng kịch bản, cho mũi tên giá
    }
    out.senkouA = out.tenkan && out.kijun ? average(out.tenkan, out.kijun) : null;
    for (const key of ["senkouA", "senkouB"]) out[key] = out[key] && out[key].slice(0, kumoOf(p));
    return out;
  }

  /* ---------- Khe mây ---------- */

  /* s: { close, senkouA, senkouB, atr }. Trả { k: số nến nữa tới khe, level, dir: 1 khe trên giá / −1 dưới giá };
   * null = không có khe; undefined = chưa đủ nến để xét.
   * Mây p.shift nến tới tính từ nến đã có nên không phải dự phóng; chỉ xét tới hết tầm dự báo. */
  function cloudGap(s, p) {
    const { close, senkouA: a, senkouB: b } = s;
    const last = close.length - 1;
    const H = p.shift;
    const atr = s.atr[last];
    if (H < 1) return null; // không dịch mây tới trước thì không có mây phía trước để xét
    if (last < 2 * H || a[last - 2 * H] === null || b[last - 2 * H] === null || !atr) return undefined;

    // "Vừa vượt mây": đang đóng cửa ngoài mây, và trong H nến qua từng nằm trong mây hoặc ở phía bên kia.
    const side = (j) => {
      const [x, y] = [a[j - H], b[j - H]];
      return close[j] > Math.max(x, y) ? 1 : close[j] < Math.min(x, y) ? -1 : 0;
    };
    const here = side(last);
    let crossed = false;
    for (let j = last - H; j < last && !crossed; j++) crossed = side(j) !== here;
    if (!here || !crossed) return null;

    const width = (k) => a[last - H + k] - b[last - H + k]; // bề dày có dấu của mây ở k nến tới
    let color = width(0);
    for (let k = 1; k <= Math.min(H, p.ahead); k++) {
      if (width(k) * color < 0) {
        // Đổi màu bằng một bước nhảy thì không có chỗ mây mỏng.
        if (Math.min(Math.abs(width(k)), Math.abs(width(k - 1))) >= p.thin * atr) return null;
        const j = last - H + k;
        const level = (a[j] + b[j] + a[j - 1] + b[j - 1]) / 4;
        if (Math.abs(level - close[last]) < NEAR * atr) return null;
        return { k, level, dir: level > close[last] ? 1 : -1 };
      }
      color = width(k) || color;
    }
    return null;
  }

  /* Chỗ mây mỏng trong p.ahead nến tới: khe đổi màu gần nhất, không có thì chỗ mỏng nhất.
   * Trả { k: số nến nữa, from, to: hai mép mây ở đó, twist: có đổi màu không }; null = không có hoặc chưa đủ nến.
   * Khác cloudGap: không đòi giá vừa vượt mây. */
  function thinCloud(s, p) {
    const { senkouA: a, senkouB: b } = s;
    const last = s.close.length - 1;
    const from = last - p.shift;
    const reach = Math.min(p.ahead, p.shift); // mây xa hơn p.shift nến thì chưa biết
    const limit = p.thin * s.atr[last];
    if (reach < 1 || from < 0 || a[from] === null || b[from] === null || !limit) return null;
    const width = (k) => a[from + k] - b[from + k];
    const thick = (k) => Math.abs(width(k));
    let spot = 1;
    for (let k = 2; k <= reach; k++) if (thick(k) < thick(spot)) spot = k;
    let twist = false;
    let color = width(0);
    for (let k = 1; k <= reach && !twist; k++) {
      if (width(k) * color < 0) {
        const near = thick(k) <= thick(k - 1) || k === 1 ? k : k - 1;
        if (thick(near) < limit) [spot, twist] = [near, true];
      }
      color = width(k) || color;
    }
    if (thick(spot) >= limit) return null;
    const edges = [a[from + spot], b[from + spot]];
    return { k: spot, from: Math.min(...edges), to: Math.max(...edges), twist };
  }

  /* ---------- Đa khung: 1 giờ, 4 giờ, Ngày, Tuần, Tháng, dù đang xem khung nào ---------- */

  const HOUR = (t) => Math.floor((t % DAY) / 3600);
  // from: khung phải tải để gộp ra khung này (Tháng gộp từ Ngày, vì tuần vắt qua hai tháng).
  const FRAMES = {
    "60": { label: "1 giờ", key: (t) => Math.floor(t / 3600) + (HOUR(t) === 12 ? 1 : 0), from: "60" }, // chỉ số có nến 12:45: tính vào 13 giờ
    "240": { label: "4 giờ", key: (t) => Math.floor(t / DAY) * 2 + (HOUR(t) < 12 ? 0 : 1), from: "60" }, // sáng / chiều
    D: { label: "Ngày", key: (t) => Math.floor(t / DAY), from: "D" },
    W: { label: "Tuần", key: (t) => TA.periodStart(t, "W"), from: "D" },
    M: { label: "Tháng", key: (t) => TA.periodStart(t, "M"), from: "D" },
  };
  const ORDER = ["60", "240", "D", "W", "M"]; // Object.keys(FRAMES) xếp khóa số lên trước, đừng dựa vào

  function merge(candles, keyOf, most) {
    const out = []; // dựng từ nến mới về nến cũ, đủ `most` nến thì thôi
    let key;
    for (let i = candles.length - 1; i >= 0; i--) {
      const c = candles[i];
      const k = keyOf(c.time);
      if (k !== key) {
        if (out.length === most) break;
        out.push({ high: c.high, low: c.low, close: c.close });
        key = k;
      } else {
        const bar = out[out.length - 1];
        bar.high = Math.max(bar.high, c.high);
        bar.low = Math.min(bar.low, c.low);
      }
    }
    return out.reverse();
  }

  /* Kijun và các mảng mà mây mỏng cần, cho nến một khung. */
  function cloudOf(candles, p) {
    const high = candles.map((c) => c.high);
    const low = candles.map((c) => c.low);
    const tenkan = TA.midpoint(high, low, p.tenkan);
    const kijun = TA.midpoint(high, low, p.kijun);
    return {
      close: candles.map((c) => c.close),
      kijun,
      senkouA: tenkan.map((t, i) => (t === null || kijun[i] === null ? null : (t + kijun[i]) / 2)),
      senkouB: TA.midpoint(high, low, p.senkouB),
      dg1: TA.midpoint(high, low, p.dg1),
      dg2: TA.midpoint(high, low, p.dg2),
      atr: TA.rma(TA.trueRange(candles), ATR_N),
    };
  }

  /* Bề dày mây quanh nến k đo theo mọi hướng, tính bằng ATR: từ điểm k trên mép này tới chỗ gần nhất của mép kia, một nến ngang =
   * BAR_WIDE ATR. Chỉ đo chiều dọc thì đoạn mây dốc đứng trông như dày dù hai mép gần dính nhau (người dùng chỉ ra 01/01/2027).
   * at, level: giữa đoạn nối ngắn nhất, tức là nằm trong mây. edge: nến đầu và cuối có hai mép. */
  function narrowest(a, b, k, atr, [first, end]) {
    let best = null;
    for (const [mine, far] of [[a, b], [b, a]]) {
      for (let j = first; j < end; j++) {
        const [dx, dy] = [BAR_WIDE, (far(j + 1) - far(j)) / atr];
        const [x, y] = [(k - j) * BAR_WIDE, (mine(k) - far(j)) / atr];
        const t = Math.max(0, Math.min(1, (x * dx + y * dy) / (dx * dx + dy * dy)));
        const wide = Math.hypot(x - t * dx, y - t * dy);
        if (!best || wide < best.wide) best = { wide, at: (k + j + t) / 2, level: (mine(k) + far(j) + t * (far(j + 1) - far(j))) / 2 };
      }
    }
    return best;
  }

  /* Chỗ khoanh tròn trên mây đã biết của khung đang xem, p.shift (26) nến tới, không phụ thuộc số nến dự phóng (người dùng chọn 01/01/2027,
   * không lấy khe của khung khác): khe mây = giao điểm hai mép mây; mây cực mỏng = chỗ hẹp nhất của đoạn mây dày dưới HAIR ATR (đo theo
   * mọi hướng, xem narrowest) mà không cắt; mây mỏng = eo mây, chỗ thắt lại so với hai bên (NECK, NECK_RATIO).
   * → [{ at: số nến nữa (lẻ được), level, twist, neck }], từ gần tới xa. */
  function pinches(s, p) {
    const { senkouA: a, senkouB: b } = s;
    const from = s.close.length - 1 - p.shift;
    const atr = s.atr[s.close.length - 1];
    if (p.shift < 1 || from < 0 || a[from] === null || b[from] === null || !atr) return [];
    const width = (k) => a[from + k] - b[from + k];
    const ends = [0, p.shift];
    const thin = Array.from({ length: p.shift + 1 }, (_, k) => narrowest((m) => a[from + m], (m) => b[from + m], k, atr, ends));
    const found = [];
    let color = width(0);
    for (let k = 1; k <= p.shift; k++) {
      const [w0, w1] = [width(k - 1), width(k)];
      if (w1 * color < 0) {
        const t = w0 / (w0 - w1);
        found.push({ at: k - 1 + t, level: a[from + k - 1] + t * (a[from + k] - a[from + k - 1]), twist: true, wide: 0 });
      }
      color = w1 || color;
    }
    let run = null; // chỗ hẹp nhất của đoạn mây cực mỏng đang đi qua
    for (const x of [...thin, { wide: Infinity }]) {
      if (x.wide < HAIR) run = run && run.wide <= x.wide ? run : x;
      else if (run) {
        found.push({ ...run, twist: false });
        run = null;
      }
    }
    // Đi về một phía từ nến k tới khi gặp chỗ hẹp hơn: trên đường đó mây có lúc rộng ra hẳn không.
    const opens = (k, step) => {
      for (let j = k + step; thin[j] && thin[j].wide >= thin[k].wide; j += step) if (thin[j].wide >= NECK_RATIO * thin[k].wide) return true;
      return false;
    };
    thin.forEach((x, k) => {
      if (x.wide >= HAIR && x.wide < NECK && opens(k, -1) && opens(k, 1)) found.push({ ...x, twist: false, neck: true });
    });
    // Khe đứng trước mây mỏng, hẹp đứng trước rộng. Cách nhau dưới APART nến, hoặc cùng một đoạn mây cực mỏng (mép mây đan nhau nhiều
    // lần) thì chỉ khoanh một chỗ.
    const joined = (x, y) => {
      const [i, j] = [Math.min(x.at, y.at), Math.max(x.at, y.at)];
      if (j - i < APART) return true;
      for (let k = Math.ceil(i); k <= j; k++) if (thin[k].wide >= HAIR) return false;
      return true;
    };
    const kept = [];
    for (const x of found.sort((x, y) => y.twist - x.twist || x.wide - y.wide || x.at - y.at)) if (!kept.some((y) => joined(x, y))) kept.push(x);
    return kept.sort((x, y) => x.at - y.at);
  }

  /* Kijun và chỗ mây mỏng của 5 khung. source(khung) → nến "60" hoặc "D" của mã đang xem, null khi chưa tải xong;
   * chưa có thì gộp tạm từ nến đang xem nếu khung đó lớn hơn. Khung chưa đủ nến thì không có tên trong danh sách.
   * → [{ key, label, kijun, kijunWay, spot: thinCloud, spotWay }], way: 1 trên giá / −1 dưới giá / 0 sát giá hoặc quá xa;
   * spotWay = 0 khi không có mây mỏng, null khi khung chưa đủ nến để có mây. */
  function multiFrame(candles, res, s, p, source) {
    const last = s.close.length - 1;
    const [price, atr] = [s.close[last], s.atr[last]];
    const most = p.shift + Math.max(p.tenkan, p.kijun, p.senkouB) + 150; // dư 150 nến cho ATR ổn định
    const { most: far } = reachOf(p);
    const wayOf = (level) => {
      const away = (level - price) / atr;
      return Math.abs(away) >= NEAR && Math.abs(away) <= far ? Math.sign(away) : 0;
    };
    const frames = [];
    for (const [k, key] of ORDER.entries()) {
      const { label, key: keyOf, from } = FRAMES[key];
      let view = s;
      if (key !== res) {
        const rows = (source && source(from)) || (res !== "W" && k > ORDER.indexOf(res) ? candles : null);
        if (!rows || !rows.length) continue;
        view = cloudOf(merge(rows, keyOf, most), p);
      }
      const end = view.close.length - 1;
      const kijun = view.kijun[end];
      if (kijun === null) continue;
      const ready = end >= p.shift && view.senkouA[end - p.shift] !== null && view.senkouB[end - p.shift] !== null;
      const spot = thinCloud(view, p);
      const edge = (row) => (end >= p.shift ? row[end - p.shift] : null);
      // Mốc của khung lớn hơn cho vùng đỡ / cản; khung nhỏ hơn nằm sát giá nên không tính.
      const levels = k > ORDER.indexOf(res) ? [["Kijun", kijun], [`DG${p.dg1}`, view.dg1[end]], [`DG${p.dg2}`, view.dg2[end]], ["mép mây", edge(view.senkouA)], ["mép mây", edge(view.senkouB)]] : [];
      frames.push({ levels, key, label, kijun, kijunWay: wayOf(kijun), spot, spotWay: spot ? wayOf((spot.from + spot.to) / 2) : ready ? 0 : null });
    }
    return frames;
  }

  /* ---------- Đỉnh, đáy, trendline ---------- */

  /* Chỉ số các đỉnh (đáy) từ mới về cũ: cao (thấp) nhất trong SWING nến mỗi bên, dừng khi gặp nến `from`. */
  function swings(values, sign, from) {
    const out = [];
    for (let j = values.length - 1 - SWING; j >= Math.max(from, SWING); j--) {
      let ok = true;
      for (let k = 1; k <= SWING && ok; k++) {
        ok = sign * values[j] > sign * values[j - k] && sign * values[j] >= sign * values[j + k];
      }
      if (ok) out.push(j);
    }
    return out;
  }

  /* Hai trendline: nối 2 đỉnh và nối 2 đáy gần nhất.
   * way: 1 đỉnh và đáy đều cao dần, −1 đều thấp dần, 0 lẫn lộn. broke: 1 giá trên cả hai đường, −1 dưới cả hai. */
  function trendOf(s, tops, bottoms) {
    if (tops.length < 2 || bottoms.length < 2) return null;
    const last = s.close.length - 1;
    const line = (values, [j1, j0]) => ({ j0, p0: values[j0], p1: values[j1], slope: (values[j1] - values[j0]) / (j1 - j0) });
    const at = (l, i) => l.p0 + l.slope * (i - l.j0);
    const top = line(s.high, tops);
    const bottom = line(s.low, bottoms);
    const now = [at(top, last), at(bottom, last)];
    const price = s.close[last];
    const steps = [Math.sign(top.slope), Math.sign(bottom.slope)];
    return {
      way: steps[0] === steps[1] ? steps[0] : 0,
      broke: price > Math.max(...now) ? 1 : price < Math.min(...now) ? -1 : 0,
      lines: [top, bottom].map((l) => ({ from: l.j0, at: (i) => at(l, i) })),
    };
  }

  /* ---------- Vùng đỡ, vùng cản ---------- */

  /* Mốc giá có thể đỡ hoặc cản: dao găm, Kijun, hai mép mây đang nằm ở nến cuối, đỉnh/đáy cũ; từ 01/01/2027 thêm dao găm, Kijun, mép mây
   * của các khung lớn hơn. Đo 50 mã khung Ngày: vùng có mốc Tuần chạm rồi bật 53,6%, vùng đối chứng cùng khoảng cách 52,3%. */
  function levelsOf(s, p, tops, bottoms, frames) {
    const last = s.close.length - 1;
    const out = [];
    const add = (name, price, i = last) => {
      if (price !== null && price !== undefined) out.push({ name, price, i });
    };
    add(`DG${p.dg1}`, s.dg1[last]);
    add(`DG${p.dg2}`, s.dg2[last]);
    add("Kijun", s.kijun[last]);
    add("mép mây", s.senkouA[last - p.shift]);
    add("mép mây", s.senkouB[last - p.shift]);
    for (const j of tops) add("đỉnh cũ", s.high[j], j);
    for (const j of bottoms) add("đáy cũ", s.low[j], j);
    for (const f of frames) for (const [name, level] of f.levels || []) add(`${name} ${f.label}`, level);
    return out;
  }

  /* Gom các mốc cách nhau không quá p.zone ATR, đi từ giá ra xa. Một mốc đứng lẻ chưa thành vùng. */
  function zonesOf(levels, price, dir, width) {
    const side = levels
      .filter((l) => (dir > 0 ? l.price > price : l.price <= price))
      .sort((x, y) => dir * (x.price - y.price));
    const out = [];
    for (let i = 0; i < side.length && out.length < MAX_ZONES; ) {
      let j = i + 1;
      while (j < side.length && Math.abs(side[j].price - side[i].price) <= width) j++;
      if (j - i > 1) {
        const group = side.slice(i, j);
        const edge = [group[0].price, group[group.length - 1].price];
        const count = new Map();
        for (const l of group) count.set(l.name, (count.get(l.name) || 0) + 1);
        out.push({
          dir,
          from: Math.min(...edge),
          to: Math.max(...edge),
          i: Math.min(...group.map((l) => l.i)),
          size: group.length,
          names: [...count].map(([name, c]) => (c > 1 ? `${c} ${name}` : name)).join(" + "),
        });
        i = j;
      } else {
        i++;
      }
    }
    return out;
  }

  /* ---------- Tính và dựng hình ---------- */

  /* Vai trò của dao găm so với giá hiện tại; đường sẽ cắt sang phía bên kia giá thì ghi cả hai. */
  function roles(now, later, price) {
    const [a, b] = [now, later].map((v) => (v <= price ? "hỗ trợ" : "kháng cự"));
    return a === b ? a : `${a} → ${b}`;
  }

  const arrow = (dir) => (dir > 0 ? "↑" : dir < 0 ? "↓" : "–");

  const sizeOf = (v) => v.toLocaleString("vi-VN", { maximumFractionDigits: 1 });

  /* Các mốc của một vùng đích: "Kijun 4 giờ, Ngày + mây mỏng Tuần + DG65". Mốc ưu tiên đứng trước. */
  function namesOf(marks, res) {
    const each = new Map();
    for (const m of [...marks].sort((a, b) => (b.main ? 1 : 0) - (a.main ? 1 : 0))) {
      const frame = m.own ? (FRAMES[res] ? FRAMES[res].label : "khung này") : m.frame;
      each.set(m.name, [...(each.get(m.name) || []), ...(frame ? [frame] : [])]);
    }
    return [...each].map(([name, frames]) => (frames.length ? `${name} ${frames.join(", ")}` : name)).join(" + ") || "biên dao động, chưa có mốc nào";
  }

  /* Tỉ lệ từ mô phỏng, làm tròn 5%: đo lại trên quá khứ, số này lệch thực tế vài điểm %. */
  function oddsOf(part) {
    const chance = Math.round(part * 20) * 5;
    return chance < 5 ? "dưới 5%" : chance > 95 ? "trên 95%" : `khoảng ${chance}%`;
  }

  /* Câu giải thích khi rê chuột: đường dự phóng tính với giả định nào về giá... */
  const guessOf = (key, p) =>
    key === "senkouA"
      ? "Trung bình của Tenkan dự phóng và Kijun dự phóng."
      : STEPPED.includes(key)
        ? `Chỉ tính từ nến đã có: mỗi nến tới, nến cũ nhất rơi khỏi cửa sổ ${p[key]} nến, không đoán giá lên hay xuống.${p[key] <= p.ahead ? ` Từ nến thứ ${p[key]} hết nến cũ nên đường đi ngang.` : ""} Giá lập đỉnh, đáy mới thì đường sẽ khác.`
        : "Tính với giả định giá dao động quanh mức hiện tại, biên nới dần theo biến động gần đây" +
          (LEAN[key] ? ", cộng một nửa đà 20 nến qua." : ".");

  /* Dòng "Mây phía trước" của chú thích.
   * Khung Tháng không ghi khả năng xuyên mây: quá ít dữ liệu, số báo ra không khớp thực tế. */
  function cloudRow(cloud, res, p) {
    const label = "Mây phía trước";
    if (!cloud) return { label, text: "chưa đủ nến" };
    const size = `${cloud.thick >= p.thin ? "dày" : "mỏng"} ${sizeOf(cloud.thick)} ATR`;
    if (!cloud.side) return { label, text: `${size}, giá đang trong mây` };
    const place = cloud.side > 0 ? "dưới giá" : "trên giá";
    return { label, text: `${size}, ${place}` + (res === "M" ? "" : `; ${oddsOf(cloud.through)} xuyên qua trong ${p.ahead} nến`) };
  }

  /* Dòng "Qua dao găm": DG trên giá là cản, dưới giá là đỡ, kèm khả năng giá đóng cửa qua khỏi mức đó. null = không có số. */
  function passRow({ pass }, now, price, res, p) {
    if (res === "M") return null;
    const each = ["dg1", "dg2"].filter((key) => pass[key] !== null).map((key) => `DG${p[key]} ${now[key] > price ? "cản phía trên, vượt" : "đỡ phía dưới, thủng"} ${oddsOf(pass[key])}`);
    return each.length ? { label: "Qua dao găm", text: `${each.join("; ")} (trong ${p.ahead} nến)` } : null;
  }

  /* Dòng của từng trendline vẽ tay: đang cản hay đỡ, khả năng giá đóng cửa sang bên kia đường. Khung Tháng không ghi số, như dao găm. */
  const drawnText = ({ now, chance }, res, p) =>
    `${now > 0 ? "cản phía trên" : "đỡ phía dưới"}` + (res === "M" ? "" : `, ${now > 0 ? "vượt" : "thủng"} ${oddsOf(chance)} (trong ${p.ahead} nến)`);

  /* Kịch bản chính và các dòng của nó trong chú thích. aims xếp theo xác suất; main: null khi dễ xảy ra nhất là không chạm bên nào. */
  function mainOf({ aims, still }) {
    const order = [...aims].sort((a, b) => b.chance - a.chance);
    return { order, main: order[0].chance >= still ? order[0] : null };
  }

  // Mũi tên giá chính đo trên quá khứ (khung Ngày, mặc định ±3%): { tầm: [trúng ±3%, đoán giá đứng yên trúng ±3%] } trên 100 lần.
  // 120 mã thanh khoản, 2020–2026, mỗi mã cách 10 phiên một lần đo (19.169 lần mỗi tầm), chỉ dùng nến có tới lúc đó (25/12/2026).
  // Mũi tên chính trúng ngang đoán giá đứng yên: ở sai số ±3% chưa dự phóng tốt hơn được. "Có ít nhất một mũi tên trúng": 72, 65,
  // 60, 53/100 ở tầm 5, 10, 15, 20.
  const MEASURED = { 5: [50, 50], 10: [35, 36], 15: [29, 30], 20: [23, 25] };
  // Hiệu chỉnh % của mũi tên giá chính (khung Ngày, ±3%): % thật ≈ a + b × % mô phỏng. Học trên 2020–2023, kiểm 2024–2026: ở tầm
  // 10, 15, 20 số mô phỏng báo cao hơn thật 5–8 điểm, hiệu chỉnh còn lệch 1–2 điểm. Tầm 5 và mũi tên phụ số mô phỏng đã khớp
  // (lệch dưới 1,5 điểm), hiệu chỉnh lại làm lệch hơn, nên giữ nguyên ([0, 1]). Mũi tên phụ không ghi cao hơn mũi tên chính
  // (người dùng yêu cầu: mũi tên trúng nhiều nhất là dự phóng chính): ở các lần số thô của mũi tên phụ vượt số đã hiệu chỉnh của
  // mũi tên chính, mũi tên chính vẫn trúng nhiều hơn (tầm 20: 20,8 so với 19,0/100), và hạ về bằng số mũi tên chính làm % sát thật
  // hơn ở mọi tầm, cả trên 2024–2026 (đo 25/12/2026).
  const CALIB = { 5: [0, 1], 10: [0.0397, 0.7634], 15: [0.0569, 0.6741], 20: [0.0449, 0.6184] };

  // Đường Dự đoán AI v8 đo trên quá khứ (bản Python, 120 mã khung Ngày 2016–2026, mỗi 3 phiên một mốc, 98.573 mốc; docs/cong-thuc-
  // chi-bao-ky-thuat.md, "Đo v8"): { tầm: [lệch trung bình của đường, của đoán giá đứng yên (% giá lúc dự báo), % mốc đường sát hơn,
  // % giá đóng cửa thật nằm trong dải ± AI_K σ (AI_BAND_IN của script)] }. Đổi cung_cau.py hay ai_of thì đo lại.
  const AI_MEASURED = { 5: [3.31, 3.03, 38, 45], 10: [4.82, 4.15, 37, 38], 20: [7.51, 5.89, 33, 33], 26: [8.83, 6.76, 32, 33] };
  // Bề rộng dải tím: ± AI_K lần σ, phải bằng AI_SIGMA_K của mo_phong_backtest.py (server dùng số đó, pytest đối chiếu). Người dùng 28/12/2026
  // chọn ±1σ cho "hẹp hơn, fit với đường giá hơn", rồi ±0,67σ ("bóp hẹp lại 2/3"): đổi lại thì AI_MEASURED cột cuối phải đo lại.
  const AI_K = 0.67;
  const kOf = (k) => k.toLocaleString("vi-VN", { maximumFractionDigits: 2 }); // ±0,67σ: dấu phẩy thập phân như chữ trên trang
  const AI_SIGMA = `±${kOf(AI_K)}σ`;
  // Mũi tên trắng nét đứt đậm (người dùng 28/12/2026: "mũi tên đứt màu trắng, đậm đối với các dự đoán uy tín", chọn "đo từ 60%",
  // "luôn chỉ làm trên dự phóng"): chỉ vẽ loại dự đoán đã đo đúng từ TRUST_MIN/100 ở cả hai giai đoạn đo ngoài mẫu. Tới nay chỉ học
  // máy tin cao đạt (hoc-may-model.js, measured.strong 67,8 và 66,3/100): mũi tên tới ±1 ATR sau model.h = 10 phiên, đúng nhãn học máy.
  // Phải bằng TRUST_MIN của mo_phong_backtest.py (trang backtest vẽ cùng luật; pytest đối chiếu).
  const TRUST_MIN = 60;
  const TRUST_COLOR = "#ffffff";
  const AI_COLOR = "#8b7cf6"; // như đường tím trên trang backtest
  const measuredOf = (v) => v.toLocaleString("vi-VN", { maximumFractionDigits: 2 }); // số đo giữ đủ 2 chữ số lẻ như đã đo

  /* Hàm đổi % mô phỏng sang % hiện ra của mũi tên thứ k (chỉ mũi tên chính được hiệu chỉnh), hoặc null khi chưa đo (khung khác
   * Ngày, sai số khác 3%). Tầm nằm giữa hai tầm đã đo thì nội suy; ngắn hơn / dài hơn tầm đã đo thì lấy tầm gần nhất. */
  function calibrationOf(res, p) {
    if (res !== "D" || (p.tol ?? 3) !== 3) return null;
    const spans = Object.keys(CALIB).map(Number).sort((a, b) => a - b);
    const n = Math.min(spans[spans.length - 1], Math.max(spans[0], p.ahead));
    const hi = spans.find((x) => x >= n);
    const lo = [...spans].reverse().find((x) => x <= n);
    const w = hi === lo ? 0 : (n - lo) / (hi - lo);
    const [a, b] = CALIB[lo].map((v, j) => v + w * (CALIB[hi][j] - v));
    return (raw, k) => (k ? raw : Math.min(0.99, Math.max(0.01, a + b * raw)));
  }

  /* Câu giải thích của một mũi tên giá. */
  function destNote(d, k, price, res, p) {
    const tol = p.tol ?? 3;
    const way = d.price > price * (1 + tol / 100) ? "cao hơn" : d.price < price * (1 - tol / 100) ? "thấp hơn" : "quanh";
    const m = res === "D" && tol === 3 ? MEASURED[p.ahead] : null;
    return (
      `Giá đóng cửa phiên thứ ${p.ahead} cách đầu mũi tên trong ±${tol}%: ${oddsOf(d.chance)} (đếm trên các đoạn giá cũ giống lúc này, ` +
      `cân theo các mốc Ichimoku). Đầu mũi tên ${way} giá hiện tại.` +
      (k ? " Mũi tên phụ không trùng phần trúng với mũi tên trước nên các % không chồng lên nhau." : "") +
      (m ? ` Đo trên quá khứ: mũi tên chính trúng ±3% ${m[0]}/100 lần (đoán giá đứng yên: ${m[1]}/100).` : "") +
      " Mũi tên chỉ nơi đến, giá không đi thẳng như vậy."
    );
  }

  /* Chữ luôn hiện ở đầu mũi tên giá. Khung Tháng ghi rõ là ít dữ liệu: số báo ra ở khung này cao hơn thực tế. */
  const tagOf = (chance, res, top) => `≈${Math.round(chance * 20) * 5}%${res === "M" && top ? " · ít dữ liệu" : ""}`;

  /* Dòng chú thích của kịch bản chạm vùng nào trước. Mũi tên giá và vùng vận động không còn dòng riêng: biểu đồ không vẽ chúng
   * nữa (người dùng thay bằng đường Dự đoán AI ngày 28/12/2026, xem aiRow). round: làm tròn giá để hiện. */
  function sceneRows({ ahead, level, res }, round) {
    if (!ahead.scene) return [{ label: "Kịch bản giá", text: "chưa đủ nến để mô phỏng" }];
    const rows = [];
    const { order } = mainOf(ahead.scene);
    const touch = order.map((x) => `${arrow(x.way)} ${sizeOf(round(level(x)))} ${oddsOf(x.chance)} (khoảng ${x.at} nến: ${namesOf(x.marks, res)})`);
    rows.push({ label: "Chạm vùng trước", text: [...touch, `không chạm vùng nào ${oddsOf(ahead.scene.still)}`].join("; ") });
    return rows;
  }

  /* Dòng "Dự đoán AI": giá của đường tím ở phiên cuối và dải tím. null khi đang tải (trạng thái hiện ở chú thích) hoặc lỗi. */
  function aiRow({ ai, res }, round) {
    if (res !== "D") return { label: "Dự đoán AI", text: "chỉ có ở khung Ngày" };
    if (!ai) return null;
    const band = ai.band ? `, dải ${ai.sigma} ${ai.money(ai.band[0])} – ${ai.money(ai.band[1])}` : "";
    return { label: "Dự đoán AI", value: round(ai.price), text: `phiên ${ai.n} (${ai.pct})${band}` };
  }

  /* Dòng "Bollinger": hai mép dải, dải đang co hay phình, giá ở đâu trong dải. null = chưa đủ nến. */
  function bandRow({ middle, upper, lower, ratio }, price, round) {
    const last = middle.length - 1;
    if (middle[last] === null || !ratio) return null;
    const size = ratio < 0.75 ? "đang co hẹp" : ratio > 1.25 ? "đang phình rộng" : "rộng bình thường";
    const place = price > upper[last] ? "giá vượt dải trên" : price < lower[last] ? "giá thủng dải dưới" : `giá ở nửa ${price >= middle[last] ? "trên" : "dưới"}`;
    return { label: "Bollinger", value: round(lower[last]), to: round(upper[last]), text: `${size}, ${place}` };
  }

  /* Dòng đa khung: mỗi khung một mũi tên chỉ mốc của nó nằm trên hay dưới giá. */
  function framesRow(label, frames, key) {
    const list = frames.filter((f) => f[key] !== null);
    if (!list.length) return null;
    const count = (way) => list.filter((f) => f[key] === way).length;
    return { label, text: `${count(1)} trên giá, ${count(-1)} dưới giá (${list.map((f) => `${f.label} ${arrow(f[key])}`).join(", ")})` };
  }

  /* Dấu hiệu kỹ thuật vừa có, chỉ để đọc: đo trên quá khứ, chúng hầu như không báo trước được giá 26 nến sau. */
  function signalsOf(s, p) {
    const last = s.close.length - 1;
    const [price, atr] = [s.close[last], s.atr[last]];
    const out = [];
    const side = (j) => {
      const [a, b] = [s.senkouA[j - p.shift] ?? null, s.senkouB[j - p.shift] ?? null];
      if (a === null || b === null) return null;
      return s.close[j] > Math.max(a, b) ? 1 : s.close[j] < Math.min(a, b) ? -1 : 0;
    };
    const here = side(last);
    const before = Array.from({ length: 5 }, (_, k) => side(last - 1 - k)); // "vừa" = trong 5 nến
    if (here && before.some((v) => v !== null && v !== here)) out.push(here > 0 ? "vừa vượt lên trên mây (tốt)" : "vừa rơi xuống dưới mây (xấu ngắn hạn)");

    const move = price - s.close[last - 1];
    const usual = s.volume.slice(-21, -1).reduce((a, b) => a + b, 0) / 20;
    if (last >= 20 && usual && Math.abs(move) > 0.5 * atr && s.volume[last] > 1.5 * usual) {
      out.push(move > 0 ? "tăng kèm khối lượng lớn (tốt)" : "giảm kèm khối lượng lớn (xấu)");
    }

    const run = (price - s.close[last - 10]) / atr;
    if (Math.abs(run) > 2.5) {
      const levels = [["DG" + p.dg1, s.dg1[last]], ["DG" + p.dg2, s.dg2[last]], ["Senkou B", s.senkouB[last - p.shift]]];
      const near = levels.filter(([, v]) => v !== null && v !== undefined && (run < 0 ? v <= price : v >= price) && Math.abs(v - price) < 0.7 * atr);
      if (near.length) {
        const names = near.map(([name]) => name).join(", ");
        out.push(run < 0 ? `giảm mạnh về sát ${names}: dễ chững hoặc bật lại` : `tăng mạnh lên sát ${names}: dễ chững lại`);
      }
    }
    return out;
  }

  /* ...và ở nến dự phóng thứ h còn đáng tin không. TRUST: ít nhất 75% số lần lệch dưới 1 ATR. */
  function trustNote(h, sure, atr, price) {
    if (h > sure) return `Chỉ để tham khảo: đường này chỉ đáng tin trong ${sure} nến đầu, càng xa sai số càng tăng nhanh.`;
    const size = atr.toLocaleString("vi-VN", { maximumFractionDigits: price >= 10000 ? 0 : 2 });
    return `Đoạn đáng tin: trong quá khứ, ít nhất 3 trên 4 lần lệch không quá ${size} (1 ATR).`;
  }

  function compute(candles, p, ctx) {
    const out = base.compute(candles, p, ctx);
    const n = candles.length;
    const last = n - 1;
    const res = ctx ? String(ctx.res) : "";
    const s = {
      ...out,
      high: candles.map((c) => c.high),
      low: candles.map((c) => c.low),
      close: candles.map((c) => c.close),
      volume: candles.map((c) => c.volume || 0),
      atr: TA.rma(TA.trueRange(candles), ATR_N),
    };
    const price = s.close[last];
    const atr = s.atr[last];
    if (n < Math.min(p.kijun, p.senkouB) || !atr) return out; // mã mới niêm yết: chỉ vẽ phần Ichimoku

    const old = Math.max(0, n - p.dg2); // đỉnh/đáy cũ, vùng phân phối giá: trong chiều dài dao găm dài hạn
    const tops = swings(s.high, 1, 0);
    const bottoms = swings(s.low, -1, 0);
    const recent = [tops, bottoms].map((list) => list.filter((j) => j >= old));
    const frames = (ctx && ctx.frames) || multiFrame(candles, res, s, p, ctx && ctx.source);
    const bands = bandsOf(s.close);
    [out.bandUpper, out.bandLower] = [bands.upper, bands.lower];

    /* Đường dự phóng: nối từ giá trị hiện tại; Senkou nối từ đầu mút đã biết (p.shift nến tới). */
    const project = !ctx || ctx.project !== false;
    const timing = Boolean(ctx && ctx.timing);
    const turns = project && timing ? turnsOf(tops, bottoms, thinCloud(s, p), last, p.ahead) : null;
    // Kijun của các khung ưu tiên nằm dưới giá thì giá đi lên là đi tiếp sau khi đã vượt Kijun, và ngược lại (xem BEYOND).
    const top = favored(res, p);
    const behind = (way) => BEYOND * frames.filter((f) => top.includes(f.key) && f.kijunWay === -way).length;
    const ahead = !project ? { drawn: [] } : forecast(s, p, (cloud) => marksOf(s, p, res, frames, cloud, bands, ...recent, old, timing), (bands.upper[last] - bands.lower[last]) / 2 / atr, (ctx && ctx.drawn) || [], turns, { 1: behind(1), [-1]: behind(-1) });
    const start = { senkouA: last + p.shift, senkouB: last + p.shift };
    const label = {
      tenkan: "Tenkan", kijun: "Kijun", senkouA: "Senkou A", senkouB: "Senkou B",
      dg1: `DG${p.dg1}`, dg2: `DG${p.dg2}`,
    };
    // Chu kỳ MID(n) của từng đường, để biết nến nào công thức đổi (stepsOf). Senkou A là trung bình Tenkan và Kijun nên đổi theo cả hai.
    const periods = { tenkan: [p.tenkan], kijun: [p.kijun], senkouA: [p.tenkan, p.kijun], senkouB: [p.senkouB], dg1: [p.dg1], dg2: [p.dg2] };
    // Tenkan, Kijun vẽ theo settle, đủ p.ahead nến (hết nến cũ thì đi ngang); Senkou A vẽ là trung bình của chúng (ahead giữ số của cách M).
    const shown = { ...ahead };
    for (const key of STEPPED) if (ahead[key]) shown[key] = settle(s.high, s.low, p[key], p.ahead);
    if (ahead.senkouA) shown.senkouA = average(shown.tenkan, shown.kijun).slice(0, kumoOf(p));
    const lines = [];
    for (const key of Object.keys(label)) {
      const values = STEPPED.includes(key) && shown[key] ? hold(shown[key], out[key][last], TINY_STEP * atr) : shown[key];
      if (!values || !values.length) continue;
      const drawn = [out[key][last], ...values];
      const steps = STEPPED.includes(key) ? values.map((_, k) => k + 1).filter((k) => drawn[k] !== drawn[k - 1]) : [...new Set(periods[key].flatMap((n) => stepsOf(s.high, s.low, n, values.length)))].sort((a, b) => a - b);
      const i0 = start[key] ?? last;
      const role = key === "dg1" || key === "dg2" ? ` ${roles(out[key][last], values[values.length - 1], price)}` : "";
      const sure = key === "senkouA" ? Math.floor((trusted(p.tenkan, res, STEP_TRUST) + trusted(p.kijun, res, STEP_TRUST)) / 2) : trusted(p[key], res, STEPPED.includes(key) ? STEP_TRUST : TRUST);
      lines.push({
        ref: key,
        points: [out[key][last], ...values].map((v, h) => ({ i: i0 + h, price: v })),
        label: label[key] + role,
        name: `${label[key]} dự phóng`,
        note: (at) => `${guessOf(key, p)} ${trustNote(at - (i0 - last), sure, atr, price)}`,
        bold: Math.min(BOLD, values.length),
        dash: true,
        arrow: STEPPED.includes(key),
        straight: true, // vẽ thành vài đoạn ngang / chéo thẳng như đường trong lịch sử (người dùng chọn ngày 22/12/2026)
        steps, // ...và chỉ bẻ chéo ở nến mà công thức đổi (24/12/2026), xem stepsOf
        fit: true,
      });
    }
    out.forecast = { lines };

    out.pricePath = null;
    out.priceRange = null;
    const level = (x) => Math.max(0, price + (x.goal ?? x.way * x.away) * atr); // goal: chỉ có khi tính vùng thời gian
    let dest = [];
    if (ahead.scene) {
      const tol = (p.tol ?? 3) / 100;
      // % hiện ra đã hiệu chỉnh theo số đo quá khứ (CALIB); mũi tên phụ lọc theo % hiện ra, như người dùng đặt ở "Vẽ từ"
      const fix = calibrationOf(res, p);
      dest = destinations(ahead.ends, price, atr, ahead.range[p.ahead - 1], tol, p.arrows ?? 3, 0)
        .map((d, k) => ({ ...d, raw: d.chance, chance: fix ? fix(d.chance, k) : d.chance }))
        .map((d, k, all) => (k ? { ...d, chance: Math.min(d.chance, all[0].chance) } : d)) // mũi tên chính luôn ghi % cao nhất
        .filter((d, k) => !k || d.chance >= (p.least ?? 10) / 100);
      out.pricePath = {
        lines: dest.map((d, k) => ({
          points: Array.from({ length: p.ahead + 1 }, (_, h) => ({ i: last + h, price: price + ((d.price - price) * h) / p.ahead })),
          tag: tagOf(d.chance, res, !k),
          label: `${k ? "Mũi tên phụ" : "Mũi tên chính"} ${oddsOf(d.chance)}, giá phiên ${p.ahead}`,
          name: k ? "Mũi tên giá phụ" : "Mũi tên giá chính",
          note: destNote(d, k, price, res, p),
          bold: BOLD, // 10 nến đầu đậm, sau đó nhạt (người dùng chọn)
          thin: k > 0, // chỉ mũi tên trúng nhiều nhất được vẽ dày
          fade: FADES[Math.min(k, FADES.length - 1)],
          dash: true,
          arrow: true,
          fit: true,
        })),
      };
      out.priceRange = {
        bands: [
          {
            points: [{ from: price, to: price }, ...ahead.range].map((r, h) => ({ i: last + h, ...r })),
            fit: { from: price - FIT * atr, to: price + FIT * atr },
            name: "Vùng vận động",
            note: `${(p.cover ?? 80) / 10} trên 10 kịch bản có giá nằm giữa hai mép của vùng này. Đo trên quá khứ với vùng 80%: cũng khoảng 8 trên 10 lần.`,
          },
        ],
      };
    }

    // Đường Dự đoán AI do server tính (chỉ khung Ngày, chỉ khi đang vẽ trên biểu đồ): thay mũi tên giá và vùng vận động khi vẽ.
    const ai = res === "D" && ctx && typeof ctx.ai === "function" ? aiShapes(ctx.ai(), candles, p) : null;
    out.aiPath = ai ? ai.path : null;
    out.aiBand = ai ? ai.band : null;

    /* Mây dự phóng: đặt kumoOf(p) + 1 giá trị ở cuối mảng, vẽ lệch tới p.shift + kumoOf(p) nến. */
    if (shown.senkouA && shown.senkouB && n > kumoOf(p)) {
      for (const key of ["senkouA", "senkouB"]) {
        const row = new Array(n).fill(null);
        [out[key][last], ...shown[key]].forEach((v, h) => (row[last - kumoOf(p) + h] = v));
        out[`${key}Ahead`] = row;
      }
    }

    const snap = (ctx && ctx.snap) || ((v) => v); // về bước giá của sàn; không có (test, trang backtest) thì giữ nguyên
    const gap = cloudGap(s, p);
    if (gap) gap.level = snap(gap.level);
    // Vòng khoanh khe mây, mây cực mỏng (thay đường nét đứt từ giá tới khe, người dùng chọn 01/01/2027).
    const rings = project ? pinches(s, p) : [];
    out.gap = rings.length
      ? {
          rings: rings.map(({ at, level, twist, neck }) => ({
            i: last + at,
            price: snap(level),
            text: twist ? "khe mây" : neck ? "mây mỏng" : "mây cực mỏng",
            name: twist ? "Khe mây" : neck ? "Mây mỏng" : "Mây cực mỏng",
            note: `${twist ? "Hai mép mây cắt nhau ở đây" : neck ? "Mây thắt lại ở đây, hẹp hơn hẳn hai bên" : `Chỗ hẹp nhất của mây, dày dưới ${HAIR.toLocaleString("vi-VN")} ATR`}, khoảng ${Math.max(1, Math.round(at))} nến nữa. Đo trên quá khứ, giá không tìm về đây nhiều hơn đi hướng ngược lại.`,
            fit: Math.abs(level - price) <= FIT * atr,
          })),
        }
      : null;

    out.thinClouds = {
      zones: frames.filter((f) => f.spot).map(({ label: frame, spot: z }) => ({
        i: last,
        until: last + p.ahead,
        from: snap(z.from),
        to: snap(z.to),
        label: `${z.twist ? "Khe mây" : "Mây mỏng"} ${frame}`,
        note: `Khung ${frame}: ${z.k} nến nữa mây ${z.twist ? "đổi màu" : "chỉ còn rất mỏng"} ở vùng giá này. Đo trên quá khứ, giá không tìm về đây nhiều hơn đi hướng ngược lại.`,
      })),
    };

    const levels = levelsOf(s, p, ...recent, frames);
    const snapped = (z) => ({ ...z, from: snap(z.from), to: snap(z.to) });
    const support = zonesOf(levels, price, -1, p.zone * atr).map(snapped);
    const resistance = zonesOf(levels, price, 1, p.zone * atr).map(snapped);
    out.zones = {
      zones: [...support, ...resistance].map((z) => ({
        i: z.i,
        until: last + p.ahead,
        from: z.from,
        to: z.to,
        alt: z.dir > 0,
        label: z.dir > 0 ? "Vùng cản" : "Vùng đỡ",
        detail: z.names,
        note: `Các mốc nằm sát nhau: ${z.names}.`,
      })),
    };

    const trend = trendOf(s, tops, bottoms);
    out.trendlines = trend
      ? {
          lines: trend.lines.map((l, k) => ({
            points: [l.from, last + p.ahead].map((i) => ({ i, price: l.at(i) })),
            name: k ? "Trendline đáy" : "Trendline đỉnh",
            note: `Nối hai ${k ? "đáy" : "đỉnh"} gần nhất rồi kéo dài.`,
          })),
        }
      : null;

    /* Trendline vẽ tay kéo dài qua các nến dự phóng, để thấy đúng đường mà phép tính dùng. */
    const drawn = (ctx && ctx.drawn) || [];
    out.drawnAhead = ahead.drawn.length
      ? {
          lines: ahead.drawn.map((d, k) => ({
            points: [last, last + p.ahead].map((i) => ({ i, price: drawn[k].at(i) })),
            name: `${d.name[0].toUpperCase()}${d.name.slice(1)} vẽ tay, kéo dài`,
            note: `Đang ${drawnText(d, res, p)}. Đường này được tính 3 điểm khi chọn vùng đích của giá, ngang mức cao nhất, nên có thể đổi kịch bản giá. Chưa đo trên quá khứ.`,
            dash: true,
          })),
        }
      : null;

    const now = { dg1: out.dg1[last], dg2: out.dg2[last] };
    out.past = ctx && ctx.past ? { lines: pastOf(candles, p, ctx, out) } : null;
    const hit = res === "D" && (p.tol ?? 3) === 3 ? MEASURED[p.ahead] || null : null; // số đo của mũi tên chính, chỉ có ở khung Ngày, ±3%
    out.info = { project, res, p, price, atr, now, ahead, turns, level, dest, hit, gap, support, resistance, trend, frames, bands, signals: signalsOf(s, p), ai: ai ? ai.info : null };

    // Tổng hợp hướng giá (tong-hop.js): phiếu các phương pháp, học máy, ô nhỏ. Mũi tên và đường giữa vùng của nó gộp vào mũi tên giá
    // trắng ngày 25/12/2026 (người dùng yêu cầu). Chỉ tính khi đang vẽ trên biểu đồ (có ctx.closes để lấy VNINDEX); dự phóng cũ, test,
    // backtest bỏ qua cho nhẹ.
    const extra = globalThis.TongHop && ctx && typeof ctx.closes === "function" ? globalThis.TongHop.outlook(candles, out.info, p, ctx) : null;
    out.outlook = null; // plot chỉ để bật tắt ô nhỏ, không vẽ gì
    out.info.outlook = extra ? extra.info : null;
    out.trustArrow = trustShapes(extra && extra.info.ml, last);
    return out;
  }

  /* ---------- Dự đoán AI ---------- */

  /* Đường Dự đoán AI và dải tím của nó từ kết quả /api/forecast/ai (`data`, xem app/services/ai_forecast.py). Đường bắt đầu ở phiên
   * đã đóng cửa mà server dùng (phiên đang giao dịch chưa tính), dài p.ahead phiên. → { path, band, info }, hoặc null khi chưa có
   * dữ liệu hay nến trên biểu đồ không có phiên đó (đã đổi mã, đổi loại giá). */
  function aiShapes(data, candles, p) {
    if (!data || !Array.isArray(data.path) || !data.path.length) return null;
    let start = candles.length - 1;
    while (start >= 0 && candles[start].time !== data.time) start--;
    if (start < 0) return null;
    const n = Math.min(p.ahead, data.path.length);
    const back = candles.length - 1 - start; // số phiên sau phiên server dùng (phiên đang giao dịch)
    const end = data.path[n - 1];
    const digits = data.digits ?? 0;
    const money = (v) => v.toLocaleString("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
    const change = (100 * (end - data.close)) / data.close;
    const pct = `${change >= 0 ? "+" : "−"}${sizeOf(Math.abs(change))}%`;
    const day = data.day.split("-").reverse().join("/");
    const m = AI_MEASURED[n];
    const measured = m
      ? `Đo trên 120 mã (khung Ngày 2016–2026): ở phiên ${n} đường lệch trung bình ${measuredOf(m[0])}% giá, đoán giá đứng yên lệch ${measuredOf(m[1])}%; đường chưa hơn đứng yên.`
      : "Tầm này chưa đo riêng; ở 5, 10, 20, 26 phiên đường đều lệch nhiều hơn đoán giá đứng yên.";
    const legs = data.legs || [];
    const legAt = (h) => legs.find((l) => h > l.from && h <= l.to) || legs[legs.length - 1] || null;
    const band = data.band ? data.band[n - 1] : null;
    const k = data.sigma_k ?? AI_K, sigma = `±${kOf(k)}σ`;
    return {
      path: {
        lines: [
          {
            points: [{ i: start, price: data.close }, ...data.path.slice(0, n).map((price, h) => ({ i: start + h + 1, price }))],
            label: `Dự đoán AI phiên ${n} (${pct})`,
            name: "Dự đoán AI",
            note: (ahead) => {
              const leg = legAt(Math.max(1, Math.min(n, ahead + back)));
              return `${leg ? leg.text + " " : ""}Tính trên phiên ${day} bằng code trang backtest. ${measured} Chỉ tham khảo.`;
            },
            bold: BOLD,
            fit: true,
          },
        ],
      },
      band: data.band
        ? {
            bands: [
              {
                points: [{ i: start, from: data.close, to: data.close }, ...data.band.slice(0, n).map(([from, to], h) => ({ i: start + h + 1, from, to }))],
                fit: { from: data.close - FIT * data.atr, to: data.close + FIT * data.atr },
                name: `Dải ${sigma} quanh Dự đoán AI`,
                note:
                  `Như dải Bollinger quanh đường giữa: ±${kOf(k)} lần độ lệch chuẩn của thay đổi giá 20 phiên gần nhất, nở theo căn bậc hai số phiên. ` +
                  `Đường giữa là giá dự đoán, không phải trung bình 20 phiên.` +
                  (m && k === AI_K ? ` Đo trên 120 mã: giá đóng cửa thật nằm trong dải ${m[3]}/100 lần ở phiên ${n}, tức khoảng 2/3 số lần giá ra ngoài dải.` : ""),
              },
            ],
          }
        : null,
      info: { n, day, price: end, pct, money, band, sigma, legs, trend: data.trend, measured: m || null, dropped: Boolean(data.dropped) },
    };
  }

  /* ---------- Mũi tên trắng: dự đoán uy tín ---------- */

  /* Mũi tên trắng từ giá nến cuối tới ±1 ATR sau model.h phiên theo chiều học máy, khi học máy tin cao (tong-hop.js learned:
   * HocMay.predictLast, đã qua bộ lọc VNINDEX và mây tuần) và nhóm tin cao đo đúng từ TRUST_MIN/100 ở cả hai giai đoạn. Cùng luật
   * với trustAt của trang backtest. → { lines } hoặc null. */
  function trustShapes(ml, last) {
    if (!ml || ml.skip || !ml.strong) return null;
    const m = ml.model.measured;
    const [lo, hi] = [m.strong.dev.pct, m.strong.check.pct].map(Math.round).sort((a, b) => a - b);
    if (lo < TRUST_MIN) return null;
    const n = ml.model.h;
    const up = ml.side > 0;
    const [to, other] = up ? [ml.up, ml.down] : [ml.down, ml.up];
    const money = (v) => Math.round(v).toLocaleString("vi-VN"); // học máy chỉ tính cho cổ phiếu Việt Nam, giá đồng chẵn
    const span = lo === hi ? `${lo}` : `${lo}–${hi}`;
    const chance = Math.round(100 * Math.max(ml.p, 1 - ml.p));
    const live = ml.live ? " Nến hôm nay chưa đóng cửa nên mũi tên còn đổi theo giá." : "";
    return {
      lines: [
        {
          points: [{ i: last, price: ml.price }, { i: last + n, price: to }],
          tag: `${up ? "▲" : "▼"} đo đúng ${span}/100`,
          label: `Mũi tên trắng: chạm ${up ? "+" : "−"}1 ATR trước, ${n} phiên`,
          name: "Mũi tên trắng: dự đoán uy tín",
          note:
            `Học máy tin cao (mô hình cho ${chance}%): giá dễ chạm ${money(to)} (${up ? "+" : "−"}1 ATR) trước ${money(other)} (${up ? "−" : "+"}1 ATR) trong ${n} phiên. ` +
            `Chỉ vẽ loại dự đoán đã đo đúng từ ${TRUST_MIN}/100: đo ngoài mẫu, nhóm tin cao đúng ${measuredOf(m.strong.dev.pct)}/100 (${m.devYears}) và ${measuredOf(m.strong.check.pct)}/100 (${m.checkYears}); khoảng 2% số phiên có mũi tên. ` +
            `Mũi tên chỉ nói bên nào dễ bị chạm trước, giá không đi thẳng như mũi tên.${live} Chỉ tham khảo.`,
          dash: true,
          arrow: true,
          fit: true,
        },
      ],
    };
  }

  /* ---------- Các dự phóng cũ ---------- */

  const PAST = 40; // nhiều nhất 40 dự phóng cũ, cách nhau đúng một tầm dự báo: tính lần đầu khoảng 0,2 giây, sau đó dùng lại
  const WARM = 270; // nến dư trước cửa sổ dài nhất, để ATR, đỉnh đáy cũ và 100 đoạn giá mẫu ra y như tính trên cả dãy
  const SPAN = { "60": 3600, D: DAY }; // giây: nến của khung đi kèm kéo dài bao lâu

  /* Dự phóng như khi đứng ở nến `cut`: chỉ dùng nến tới đó, khung khác cũng chỉ lấy nến đã đóng cửa trước nến kế tiếp.
   * → { atr, lines: [{ ref, points: [{ h: cách nến cut bao nhiêu nến, price }] }] }, đường nào chưa đủ nến thì không có. */
  function forecastAt(candles, cut, p, ctx) {
    const from = Math.max(0, cut + 1 - Math.max(400, WARM + Math.max(p.dg1, p.dg2, p.senkouB + p.shift)));
    const next = candles[cut + 1].time;
    const source = (frame) => {
      const rows = ctx.source && ctx.source(frame);
      let end = rows ? rows.length : 0;
      while (end && rows[end - 1].time + SPAN[frame] > next) end--;
      return end ? rows.slice(0, end) : null;
    };
    const out = compute(candles.slice(from, cut + 1), p, { res: ctx.res, timing: ctx.timing, source });
    const lines = [...(out.forecast ? out.forecast.lines : []), ...(out.pricePath ? [{ ref: "pricePath", points: out.pricePath.lines[0].points }] : [])];
    return {
      atr: out.info ? out.info.atr : null,
      lines: lines.map(({ ref, points, steps }) => ({ ref, steps, points: points.map(({ i, price }) => ({ h: i - (cut - from), price })) })),
    };
  }

  /* Đường của các dự phóng cũ, để so với giá và các đường đã xảy ra. ctx.past: Map do nơi gọi giữ hộ, thời điểm nến → forecastAt.
   * Các mốc tính lùi từ mốc mới nhất đã có, không phải từ nến cuối: có nến mới thì hình cũ đứng yên và không phải tính lại.
   * Trendline vẽ tay không tính vào đây: không biết lúc đó người xem đã vẽ hay chưa. */
  function pastOf(candles, p, { past: memo, ...ctx }, real) {
    const last = candles.length - 1;
    const at = new Map(candles.map((c, i) => [c.time, i]));
    let cut = Math.max(-1, ...[...memo.keys()].map((time) => at.get(time) ?? -1));
    if (cut < 0 || cut > last - p.ahead) cut = last - p.ahead;
    while (cut + p.ahead <= last - p.ahead) cut += p.ahead;

    const daily = ["D", "W", "M"].includes(String(ctx.res));
    const dayOf = (t) => new Date(t * 1000).toLocaleString("vi-VN", { timeZone: "UTC", day: "2-digit", month: "2-digit", year: "numeric", ...(daily ? {} : { hour: "2-digit", minute: "2-digit" }) });
    const names = { tenkan: "Tenkan", kijun: "Kijun", senkouA: "Senkou A", senkouB: "Senkou B", dg1: `DG${p.dg1}`, dg2: `DG${p.dg2}`, pricePath: "Kịch bản giá chính" };
    const happened = (ref, i) => {
      if (i > last) return null;
      return ref === "pricePath" ? candles[i].close : real[ref][i - (ref.startsWith("senkou") ? p.shift : 0)] ?? null;
    };
    const lines = [];
    const kept = new Set();
    for (let k = 0; k < PAST && cut >= 0; k++, cut -= p.ahead) {
      const { time } = candles[cut];
      kept.add(time);
      if (!memo.has(time)) memo.set(time, forecastAt(candles, cut, p, ctx));
      const { atr, lines: old } = memo.get(time);
      const start = cut;
      for (const { ref, points, steps } of old) {
        const line = points.map(({ h, price }) => ({ i: start + h, price }));
        lines.push({
          ref,
          points: line,
          name: `${names[ref]} dự phóng cũ`,
          note: (ahead) => {
            const i = last + ahead;
            const [guess, fact] = [line[i - line[0].i], happened(ref, i)];
            const off = guess && fact !== null ? `Thực tế là ${sizeOf(fact >= 10000 ? Math.round(fact) : fact)}, lệch ${sizeOf(Math.abs(fact - guess.price) / atr)} ATR. ` : "";
            return `Tính ${daily ? "ngày" : "lúc"} ${dayOf(time)}, chỉ bằng nến có tới lúc đó. ${off}` + (ref === "pricePath" ? "Mũi tên chỉ nơi đến, giá không đi thẳng như vậy." : "Chấm tròn là chỗ bắt đầu dự phóng.");
          },
          dash: true,
          dot: true,
          straight: ref !== "pricePath", // mũi tên giá vốn đã thẳng tới đích
          steps,
        });
      }
    }
    for (const time of memo.keys()) if (!kept.has(time)) memo.delete(time);
    return lines;
  }

  /* Mục "Đo trên quá khứ" của bảng cài đặt: số đo của từng phần, để người dùng biết nên tin tới đâu. */
  function measuredTable() {
    const rows = Object.entries(AI_MEASURED).map(([h, m]) => [`${h} phiên`, `${measuredOf(m[0])}%`, `${measuredOf(m[1])}%`, `${m[2]}/100`, `${m[3]}/100`]);
    const ml = globalThis.HocMayModel && globalThis.HocMayModel.measured;
    const notes = [
      "Đường Dự đoán AI: 120 mã thanh khoản, khung Ngày 2016–2026, mỗi 3 phiên một mốc (98.573 mốc); mỗi lần đo chỉ dùng nến có tới lúc đó. Lệch: trung bình |đường − giá đóng cửa thật|, % giá lúc dự báo. Khung khác không có đường AI.",
      "Luật vượt hay quay đầu khi gặp vùng đúng 51–52/100 lần, luôn đoán quay đầu đúng 50–51/100: mới nhỉnh hơn rất ít.",
      "Hướng gộp của ô Tổng hợp (phiếu các phương pháp): đúng chiều sau N phiên khoảng 50/100.",
      "Kịch bản chạm vùng nào trước (dòng Chạm vùng trước): báo 65% thì đúng khoảng 66% (tầm 10 nến, 60 mã 2014–2026).",
    ];
    if (ml) notes.push(`Học máy, tin cao (chạm +1 ATR trước −1 ATR trong 10 phiên): đúng ${ml.strong.dev.pct}/100 (${ml.devYears}), ${ml.strong.check.pct}/100 (${ml.checkYears}).`);
    return { head: ["Tầm", "Đường AI lệch", "Đứng yên lệch", "Mốc đường sát hơn", `Dải ${AI_SIGMA} chứa giá`], rows, notes };
  }

  function legend(out) {
    if (!out.info) return [];
    const { project, res, p, price, now, ahead, gap, support, resistance, trend, frames, bands, signals } = out.info;
    const round = (v) => (v >= 10000 ? Math.round(v) : v); // giá cổ phiếu tính bằng đồng: bỏ số lẻ
    const rows = !project ? [] : [
      aiRow(out.info, round), ...sceneRows(out.info, round), cloudRow(ahead.cloud, res, p), passRow(ahead, now, price, res, p),
    ].filter(Boolean);
    for (const d of ahead.drawn) rows.push({ label: `${d.name[0].toUpperCase()}${d.name.slice(1)} vẽ tay`, text: drawnText(d, res, p) });
    rows.push(
      gap
        ? { label: "Khe mây", value: round(gap.level), text: `${arrow(gap.dir)} sau ${gap.k} nến` }
        : { label: "Khe mây", text: gap === null ? "không có" : "chưa đủ nến" }
    );
    rows.push(...[framesRow("Kijun đa khung", frames, "kijunWay"), framesRow("Mây mỏng đa khung", frames, "spotWay"), bandRow(bands, price, round)].filter(Boolean));
    for (const [label, list] of [["Vùng đỡ", support], ["Vùng cản", resistance]]) {
      if (!list.length) continue;
      const [from, to] = [round(list[0].from), round(list[0].to)];
      rows.push(from === to ? { label, value: from } : { label, value: from, to });
    }
    if (trend) {
      const way = trend.way > 0 ? "tăng" : trend.way < 0 ? "giảm" : "chưa rõ";
      const broke = trend.broke > 0 ? ", giá trên cả hai trendline" : trend.broke < 0 ? ", giá dưới cả hai trendline" : "";
      rows.push({ label: "Xu hướng", text: way + broke });
    }
    if (signals.length) rows.push({ label: "Tín hiệu", text: signals.join("; ") });
    return rows;
  }

  I.register({
    id: "ichimoku-forecast",
    name: "Ichimoku Trịnh Phát",
    short: "Ichimoku",
    desc:
      "xác định xu hướng và các mức hỗ trợ, kháng cự: bộ số 9 – 17 – 26, dao găm 65 – 129, mây mỏng của 5 khung từ 1 giờ tới Tháng, vùng đỡ / vùng cản. " +
      "Các đường dự phóng chỉ hiện khi chọn số phiên ở nút Dự phóng trên thanh công cụ; để tham khảo, không phải tín hiệu mua bán.",
    keywords:
      "tenkan kijun senkou chikou kumo may khe may may mong dao gam can bang dg65 dg129 ho tro khang cu vung do vung can trendline xu huong du bao du doan gia tuong lai forecast kich ban xac suat bollinger",
    pane: "price",
    frames: true,
    // Dự phóng chạy nền (người dùng yêu cầu 24/12/2026): bật bằng nút Dự phóng mà không nhóm nào đang bật có Ichimoku thì vẫn tính đủ,
    // nhưng chỉ vẽ các phần này; các đường Ichimoku ẩn đi. Xem priceOnly, quiet trong chart-indicators.js.
    priceOnly: ["aiPath", "aiBand", "trustArrow", "outlook", "past", "drawnAhead"],
    // Phần dự phóng (người dùng yêu cầu 31/12/2026): chỉ vẽ khi đã chọn số phiên ở nút Dự phóng, bật nhóm hay thêm từ ƒx thì không có.
    // Khe mây cũng ở đây vì nó là một đường nét đứt kéo từ giá hiện tại tới trước. Xem project trong chart-indicators.js.
    forecastPlots: ["aiPath", "aiBand", "trustArrow", "outlook", "past", "drawnAhead", "forecast", "cloudAhead", "gap"],
    forecastParams: ["ahead", "kumo"],
    needs: () => ["HOSE:VNINDEX"], // phiếu VNINDEX và tương quan của phần Tổng hợp
    // Ô nhỏ Tổng hợp ở góc khung giá; ẩn hiện theo plot "outlook" (nút Giá, tab Hiển thị).
    card: (out, p) => (out.info && out.info.outlook && globalThis.TongHop ? globalThis.TongHop.card(out.info.outlook, p) : null),
    cardPlot: "outlook",
    params: [
      ...base.params,
      { key: "ahead", short: "Dự phóng", label: "Dự phóng tới trước (nến)", type: "int", default: 10, min: 1, max: 26, hint: "N: đường Dự đoán AI và các đường dự phóng dài N nến; 10 nến đầu vẽ đậm" },
      { key: "kumo", short: "Mây tới", label: "Mây dự phóng, nối sau phần mây đã biết (nến, không dài hơn số nến dự phóng)", type: "int", default: 26, min: 1, max: 26 },
      { key: "thin", short: "Mây mỏng", label: "Mây mỏng khi dày dưới (ATR)", type: "number", default: 1, min: 0.1, max: 5, step: 0.1 },
      { key: "zone", short: "Vùng", label: "Vùng đỡ/cản: các mốc cách nhau tối đa (ATR)", type: "number", default: 0.5, min: 0.1, max: 3, step: 0.1 },
      // Sai số, số mũi tên, độ phủ vùng vận động bỏ khỏi bảng ⚙ ngày 28/12/2026 (mũi tên và vùng không còn vẽ); phần tính bên trong
      // vẫn dùng mặc định ±3%, 3 mũi tên, 10%, 80% (p.tol ?? 3...).
    ],
    // Bảng cài đặt chia mục (nút ⚙ cuối thanh Dự phóng, người dùng yêu cầu 25/12/2026 "một bảng khoa học"): mỗi mục một tab gồm tham số
    // và phần vẽ của nó; mục có table chỉ để đọc. Tham số, phần vẽ không nằm trong mục nào thì hiện ở mục đầu (chart-indicators.js).
    sections: [
      {
        title: "Dự phóng giá",
        forecast: true, // chỉ có khi dự phóng đang bật
        note: "Đường tím là Dự đoán AI, do server tính bằng đúng code trang backtest (chỉ khung Ngày): theo xu hướng SMC, gặp vùng cản hay hỗ trợ thì đi ngang 3–5 phiên rồi vượt hoặc quay đầu. Dải tím là ±0,67σ quanh đường, như Bollinger quanh MA20 nhưng đường giữa là giá dự đoán; khoảng 2/3 số lần giá ra ngoài dải. Đo trên 120 mã: đường chưa hơn đoán giá đứng yên. Mũi tên trắng nét đứt chỉ hiện khi có dự đoán uy tín (đo đúng từ 60/100; tới nay chỉ học máy tin cao): giá dễ chạm ±1 ATR trước trong 10 phiên.",
        params: ["ahead"],
        plots: ["aiPath", "aiBand", "trustArrow", "outlook", "past"],
      },
      {
        title: "Thông số",
        main: true, // mở mục này trước khi dự phóng đang tắt
        note: "Bộ số và đường dự phóng của Tenkan, Kijun, mây, dao găm. Đổi bộ số thì vùng đích, kịch bản và mũi tên giá đều tính lại.",
        params: [...base.params.map((x) => x.key), "kumo"],
        plots: [...base.plots.map((x) => x.key), "forecast", "cloudAhead"],
      },
      {
        title: "Mốc và vùng",
        note: "Các mốc giá dùng để chọn vùng đích và cân trọng số kịch bản.",
        params: ["thin", "zone"],
        plots: ["thinClouds", "gap", "zones", "trendlines", "drawnAhead", "bandUpper", "bandLower"],
      },
      { title: "Đo trên quá khứ", forecast: true, table: () => measuredTable() },
    ],
    plots: [
      ...base.plots.map((x) => (COLORS[x.key] ? { ...x, color: COLORS[x.key] } : x)),
      { key: "aiBand", label: `Dải ${AI_SIGMA} quanh Dự đoán AI`, type: "draw", color: AI_COLOR, reach: (p) => p.ahead },
      { key: "aiPath", label: (p) => `Dự đoán AI (${p.ahead} phiên, khung Ngày)`, type: "draw", weight: 3, color: AI_COLOR, reach: (p) => p.ahead },
      { key: "trustArrow", label: `Mũi tên trắng: dự đoán uy tín (đo đúng từ ${TRUST_MIN}/100)`, type: "draw", weight: 4, color: TRUST_COLOR, reach: () => 10 },
      { key: "outlook", label: "Ô Tổng hợp", type: "draw" },
      { key: "forecast", label: "Đường Ichimoku dự phóng", type: "draw", weight: 3, reach: (p) => p.ahead },
      {
        key: "cloudAhead",
        label: "Mây dự phóng",
        type: "cloud",
        upper: "senkouAAhead",
        lower: "senkouBAhead",
        color: "#43a047",
        color2: "#f44336",
        alpha: 0.09,
        offset: (p) => p.shift + kumoOf(p),
      },
      { key: "thinClouds", label: "Mây mỏng đa khung", type: "draw", color: "#9ccc65", reach: (p) => p.ahead },
      { key: "gap", label: "Khe mây, mây cực mỏng", type: "draw", color: "#7c3aed", color2: "#ffffff", names: ["nền sáng", "nền tối"], reach: (p) => p.shift },
      { key: "zones", label: "Vùng đỡ / vùng cản", type: "draw", color: "#26a69a", color2: "#ef5350", reach: (p) => p.ahead },
      { key: "trendlines", label: "Trendline tự nối (2 đỉnh, 2 đáy)", type: "draw", weight: 2, color: "#78909c", visible: false },
      { key: "past", label: "Các dự phóng cũ", type: "draw", weight: 2, color: "#ffffff", visible: false },
      { key: "drawnAhead", label: "Trendline vẽ tay, đoạn kéo dài", type: "draw", weight: 2, color: "#9fb4d8", reach: (p) => p.ahead },
      ...["Upper", "Lower"].map((side, k) => ({
        key: `band${side}`,
        label: `Dải ${k ? "dưới" : "trên"} Bollinger (${BAND_N}, ${BAND_K})`,
        color: "#2962ff",
        visible: false,
        note: () => `Trung bình ${BAND_N} giá đóng cửa ${k ? "trừ" : "cộng"} ${BAND_K} lần độ lệch chuẩn. Là một mốc của kịch bản giá; nằm ở đâu trong dải không báo trước được giá lên hay xuống.`,
      })),
    ],
    label: (p) => `Ichimoku ${p.tenkan} ${p.kijun} ${p.senkouB} ${p.shift} ${p.chikou} · ${p.dg1} ${p.dg2}`,
    legend,
    compute,
  });
})(globalThis.Indicators);
