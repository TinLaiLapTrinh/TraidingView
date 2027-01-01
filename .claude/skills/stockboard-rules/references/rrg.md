# RRG và nhóm ngành

`services/rrg.py` tính, `static/js/rrg.js` vẽ bằng SVG. Docstring đầu `rrg.py` ghi đủ công thức; đọc trước khi sửa và cập nhật cùng lúc với code.

## Công thức tóm tắt

1. `rs = 100 × giá / VNINDEX`
2. `ratio_raw` = EMA nhanh của `rs` cao hơn EMA chậm bao nhiêu phần trăm; `mom_raw` = `ratio_raw` trừ EMA của chính nó. Chu kỳ chậm là `window`, nhanh là `max(2, round(window / 3))`.
3. Chia cho **một thang chung cho cả biểu đồ** (`chart_scale`), nén phần xa tâm (`soft`), cộng 100.

## Những quyết định có lý do

Các điểm này đã được chọn để sửa vấn đề cụ thể. Đừng đổi lại nếu chưa hiểu vì sao:

- **Không dùng z-score riêng từng nhóm.** Cách đó làm nhóm vượt 1% và nhóm vượt 4% nằm cách tâm như nhau.
- **Mỗi mã tối đa 35% tỉ trọng** (`WEIGHT_CAP`). Không chặn thì FPT chiếm khoảng 83% nhóm Công nghệ. Đo 23/12/2026: trần 20%, căn bậc hai vốn hóa, bằng nhau, theo giá trị khớp đều không xếp ngành đúng hơn (IC chênh dưới 0,01). Giữ vốn hóa vì VNINDEX tính theo vốn hóa và người dùng muốn thấy mã lớn ảnh hưởng thị trường nhiều hơn.
- **Chu kỳ "1 ngày" dùng 5 nến giờ**, chỉ tính giờ giao dịch (người dùng chốt 01/01/2027). Trước đó dùng 12 nến vì 5 nến nhạy hơn; người dùng chấp nhận độ nhạy đó để 1 ngày đúng bằng một ngày giao dịch.
- **Không có giá realtime thì cắt VNINDEX về phiên cuối của kho.** Nếu không, mọi ngành trông như tụt hậu.
- **Leader chọn trong từng ngành**, không chọn từ cả thị trường. Điều kiện nằm ở `_pick_leaders`. Từ 23/12/2026 leader cần thêm dòng tiền xác nhận (`money_flow`: tiền khớp phiên tăng > phiên giảm và giá trị khớp cao hơn `FLOW_BASE` phiên trước chu kỳ): đo 2024-2026, leader 10 phiên sau vượt trung bình ngành +0,29%/+0,57% (chu kỳ tuần/tháng) so với +0,21%/+0,36%. Chấm điểm tổng hợp hay nghiêng vốn hóa không hơn; chỉ cho mã lớn làm leader thì kém hẳn. Tỉ lệ leader thắng ngành chỉ 44-48%: không trình bày leader như khuyến nghị mua. Script đo không nằm trong repo; muốn đo lại thì viết lại theo mô tả trong chú thích ở đầu `rrg.py`.
- **Đo lại leader 01/01/2027** (người dùng hỏi thêm trọng số dòng tiền, vốn hóa, tỷ trọng ảnh hưởng thị trường để phát hiện leader sớm hơn; 413 mã, dò trên 2024-2025, kiểm trên 2026, chu kỳ tuần và tháng; 1 ngày, 1 phiên không đo được vì nến giờ chỉ có khoảng 6 tháng). Phải dùng vốn hóa **tại từng thời điểm** (vốn hóa nay × giá lúc đó / giá nay): dùng vốn hóa hiện nay thì mã lớn trông vượt ngành rõ (IC +0,04 đến +0,05), nhưng đó là do nhìn trước; tính đúng thì IC quanh 0 và chỉ lấy mã lớn làm leader không hơn. Xếp leader theo điểm dòng tiền thay RS-Ratio: như cũ (chênh +0,01 ± 0,02%/10 phiên). Thêm điều kiện "tỷ trọng tiền của mã trong ngành tăng": +0,05 ± 0,03% ở chu kỳ tuần, không có ở chu kỳ tháng. Luật "sắp thành leader" (RS-Momentum ≥ 100 và tăng trong 3 phiên, điểm dòng tiền ≥ 30, tỷ trọng tiền trong ngành tăng, vượt ngành, góc nào cũng được): 81-83% mã được gắn cờ thành leader trong 10 phiên, sớm hơn trung vị 2-3 phiên, nhưng chỉ báo trước khoảng 20% số leader mới, và kết quả 10 phiên sau không hơn leader. Theo tầm nắm giữ (leader trừ mọi mã đủ thanh khoản, sai số theo tháng): rõ nhất ở T+10 đến T+20 (chu kỳ tháng +0,4 đến +0,9%, đúng cả hai giai đoạn); T+3, T+5 chỉ +0 đến +0,3%, nhỏ hơn phí một vòng mua bán; từ T+60 không phân biệt được với nhiễu, T+250 chỉ có khoảng 2 mẫu độc lập. Điều kiện dòng tiền chỉ giúp tới T+20, xa hơn thì bỏ đi lại tốt hơn. Lợi thế của mã lớn đổi chiều theo giai đoạn (2024-2025 hơn, 2026 thua tới −1,8% ở T+60). Script đo không nằm trong repo.
- **Trụ ngành** (`pillars_of`): các mã tỉ trọng lớn nhất cộng dồn tới `PILLAR_SHARE` (một nửa) chỉ số ngành. Leader là mã mạnh nhất, trụ là mã kéo ngành và VNINDEX nhiều nhất; hai thứ thường khác nhau (12/2026: leader ngân hàng KLB, NVB, SGB; trụ VCB, CTG, BID, TCB, VPB). Đừng định nghĩa trụ theo mức đóng góp vào biến động: mã nhỏ tăng gấp đôi sẽ thành "trụ".
- **Tỉ trọng và dòng tiền** gửi kèm mỗi điểm cuối: `market_weight` (% vốn hóa các mã trên RRG), `weight` (mã: % trong chỉ số ngành), `flow_pct`, `value_ratio`. Dòng tiền tính trên nến ngày đã đóng cửa trong kho, không có phiên đang chạy. Dòng tiền cấp ngành chỉ để hiển thị: không báo trước được ngành nào sẽ vượt.
- **Vùng trung tính** (cách tâm dưới `NEUTRAL`) và **dẫn dắt hẹp** được báo riêng, vì điểm sát tâm hoặc nhóm do một mã kéo rất dễ đọc nhầm.
- **Mã vào RRG là các mã đầu ngành theo vốn hóa** (`pick_members`, người dùng yêu cầu 23/12/2026): thanh khoản ≥ 1/5 `min_value`, vốn hóa ≥ `CAP_FLOOR` (300 tỷ); ngành chưa đủ `MIN_PER_SECTOR` (3) mã thì bù mã vốn hóa lớn nhất; tối đa `MAX_MEMBERS` (500). Khoảng 390 mã, 39 nhóm. Mã trống vốn hóa chỉ vào khi thanh khoản ≥ `min_value`, nên lấp vốn hóa bằng `refresh-fundamentals --caps-only`.
- ETF không vào RRG. Nhóm cần ít nhất 2 mã. Mã thiếu vốn hóa lấy vốn hóa trung vị của nhóm khi tính trọng số.

- **Trọng số và số đo dòng tiền** (người dùng yêu cầu 31/12/2026 "thêm trọng số để đo rõ hơn, nhìn rõ dòng tiền hơn"): `compute(weight=)` là `cap` (mặc định, vốn hóa) hoặc `value` (giá trị khớp): chỉ đổi cách trộn đường của ngành, trụ ngành luôn theo vốn hóa. `money_metrics` gắn vào mỗi điểm cuối `net_b` (giá trị phiên tăng trừ phiên giảm, tỷ/phiên), `value_b`, `share` (% tiền cả rổ), `share_shift` (điểm % so với nền), `flow_score` (−100..100, xếp hạng). Là suy từ nến ngày, KHÔNG phải lệnh mua chủ động; theo giá trị khớp cũng không báo trước tốt hơn (IC chênh dưới 0,01), giao diện không được nói ngược lại.

## Ô tra cứu và ghim

Gợi ý lấy từ `/api/rrg/members` (mọi mã, ngành trên RRG), khớp không dấu. Đang gõ: mọi mục khớp trên biểu đồ sáng lên. Chọn: ghim (`state.pin`, URL `focus`), chọn mã thì sang chế độ Cổ phiếu của ngành đó; `focus` gửi lên server để mã ngoài danh sách leader vẫn được vẽ. Bấm ✕ hoặc Esc bỏ ghim. Vòng tròn quanh mũi tên = độ lớn tiền ròng (xanh vào, đỏ ra), tắt được trong ⚙.

## Chu kỳ trên giao diện

`PERIODS` trong `rrg.js`:

| Nút | `tf` | `window` |
|---|---|---|
| 1 phiên (khóa `1P`) | `30` | 5 |
| 1D (mặc định từ 01/01/2027) | `H` | 5 |
| 1 tuần (`1W`) | `D` | 5 |
| 1 tháng (`1M`) | `D` | 22 |

Nhãn nút đổi 01/01/2027 theo yêu cầu người dùng ("2,5h" thành "1 phiên", "1W" thành "1 tuần", "1M" thành "1 tháng"; "1D" giữ nguyên). Khóa trong URL (`period=`) là cột khóa ở trên.

Độ dài đuôi là ô gõ tay, đơn vị **giờ giao dịch** (người dùng đổi từ thanh kéo 01/01/2027): nhận "2,5" hoặc "2.5", URL `tail=` cũng là giờ (mặc định 5). Chu kỳ 1 phiên một chấm mỗi 30 phút, các chu kỳ khác một chấm mỗi giờ; số giờ làm tròn theo chấm và kẹp trong 1..`TAIL_MAX` chấm (`tailPoints` trong `rrg.js`), gõ xong thì ô hiện lại số giờ thật sự vẽ.

1 phiên (người dùng yêu cầu 01/01/2027) = chu kỳ một buổi: 5 nến 30 phút = buổi sáng 9:00–11:30; mỗi chấm trên đuôi là 30 phút (`point_tf` = `30`). Nến 30 phút lấy từ VNDirect (đo 01/01/2027: 12 mã × 31 phiên, nến cuối phiên khớp giá đóng cửa ngày, không thiếu buổi sáng; nến 30 phút của DNSE thì mất buổi sáng nên không dùng), giữ như nến giờ (`_INTRA` trong `rrg.py`), chỉ tải khi có người mở khung này. Dòng tiền của khung này lấy phiên đã đóng cửa gần nhất vì một buổi nằm trong ngày đang giao dịch.

Với `tf=D`, đuôi vẫn lấy mẫu theo **giờ** (5 điểm mỗi phiên, trường `point_tf` = `H`). `change_pct` luôn là % của phiên, bất kể chu kỳ: so với giá tham chiếu VPS của chính phiên đó khi có (`session_quotes`, như bảng giá, đúng cả ngày không hưởng quyền), không thì so với giá đóng cửa phiên trước trong kho. Mã có tham chiếu thì có thêm `tone` (`ceil`, `floor`, `up`, `down`, `flat`) để tô màu như bảng giá. Đang có giá realtime mà mã chưa có giá phiên thì `change_pct` là `None`, không lấy % của hôm qua.

`mo_phong_backtest.py` đặt `RRG_WINDOW = 22` theo nút "1 tháng"; đổi nút này thì đổi cả hai.

## Hiệu năng và cache

- `/api/rrg/stream` đẩy tối đa một lần mỗi giây, mỗi lần tính khoảng 50 ms. Đo lại nếu thêm việc nặng vào `_compute`.
- Dữ liệu nền từ database được cache 30 phút: nạp nến hoặc đổi nhóm xong phải chờ hoặc khởi động lại app mới thấy.
- Nến giờ lấy song song từ VNDirect, cache 5 phút mỗi mã.
- Thêm tham số tính toán mới thì thêm vào khóa cache trong `compute()`, nếu không hai người xem khác tham số sẽ nhận chung kết quả. Giới hạn giá trị ở `_rrg_params`.
- Kéo độ dài đuôi, độ dày nét và lọc ngành ở chế độ Nhóm ngành chỉ vẽ lại, không hỏi server. Giữ như vậy.

## Giao diện

- Màu đi theo ngành, cố định trong `SECTOR_COLORS`. Nhóm chưa có trong bảng nhận màu sinh từ tên. Leader màu tím.
- Mũi tên và đuôi (người dùng yêu cầu "mũi tên đẹp, rõ hơn" 01/01/2027): mũi tên có khía ở đáy, hướng theo tiếp tuyến cuối của đường cong (không theo dây cung); đuôi nhạt và thon dần về phía cũ (`--k` mỗi đoạn); viền màu nền dưới cả đuôi (`.rrg-case`) tách các đuôi cắt nhau; chấm điểm gãy nhỏ.
- Cột phải chế độ Cổ phiếu chỉ có công tắc "Chỉ hiện leader ngành" (người dùng bỏ ô liệt kê leader, trụ ngành 01/01/2027); leader, trụ vẫn thấy trên biểu đồ, tooltip, bảng.
- Màu luôn đi kèm tên, vì nhiều ngành cùng lúc sẽ có cặp màu gần nhau.
- Cập nhật giá thì điểm trượt mượt; đổi nhóm, chu kỳ hoặc ngành thì vẽ lại từ đầu (xem `apply`).
- Thêm trường mới vào phản hồi thì hiện cả ở tooltip và bảng nếu người dùng cần đọc.

## Nhóm ngành (`services/groups.py`)

Thứ tự gán: ETF → danh sách chọn tay trong `GROUPS` → tên công ty → mã ICB của VNDirect → ngành TradingView → "Khác".

- Chuyển một mã sang nhóm khác: thêm mã vào danh sách tay của nhóm đó, xóa khỏi nhóm cũ, rồi chạy `refresh-groups`. Nhóm đứng trước thắng nếu mã nằm ở hai nơi.
- Thứ tự trong `GROUPS` cũng là thứ tự hiển thị.
- Đổi tên nhóm thì sửa `SECTOR_COLORS`. Link cũ dạng `/rrg?sector=Tên` và lựa chọn đã lưu trong trình duyệt sẽ không còn khớp.
- Tên nhóm không được chứa dấu phẩy, vì tham số `sector` tách các ngành bằng dấu phẩy.
- Trang Nhóm ngành (người dùng yêu cầu hai tab 31/12/2026, `services/sector_board.py`, `js/groups.js`): tab **Phân nhóm** (`/api/groups/board`) xếp cột như bảng điện sstock.vn: % chỉ số ngành, sức mạnh 5 phiên, mỗi mã SM, giá, %, KL, nền đậm theo %; tab **Biểu đồ nhỏ** (`/api/groups/charts?span=2h|1d|1w|1m`): điểm, thay đổi so với phiên gần nhất, đường nhỏ. SM = thứ hạng lợi suất 20 và 60 phiên (0–100), công thức của mình vì sstock.vn không công bố. Điểm trong phiên dựng từ `weights_before` (đúng tỉ trọng tháng của `composite_candles`; đo 31/12/2026 trên 39 ngành × 25 phiên: lệch trung bình 0,002 điểm %, tối đa 0,013): đổi cách chia tỉ trọng ở `sector_index.py` thì sửa hàm này. Đường trong phiên chỉ dùng 12 mã nặng nhất mỗi ngành, ~350 lần gọi nến 5 phút VNDirect mỗi 4 phút và chỉ khi có người mở khung đó. `/api/groups` (theo trang) còn giữ nhưng trang không gọi nữa.

## Chỉ số nhóm ngành trên trang biểu đồ (`services/sector_index.py`)

Mỗi nhóm trong `GROUPS` (trừ ETF, Khác) là một mã `NGANH:<tên bỏ dấu>` (`NGANH:BDS_TM`), mở ở `/symbol/NGANH:BDS_TM`, tìm được bằng ô tìm mã ("bđs", "ngành") và nút mũi tên cạnh tên nhóm ở trang Nhóm ngành (mở tab mới). Docstring đầu file ghi đủ cách tính.

- **Hai cách dựng, mỗi cách khớp một ảnh mẫu AmiBroker người dùng gửi** (`recipe_of`, `RECIPES`; người dùng yêu cầu 27/12/2026 khớp ảnh mẫu gần như tuyệt đối). Không có danh sách mã gõ tay.
  - **CAP, mặc định** (ảnh "8300 - Ngan hang", mã ICB): mọi mã active niêm yết HOSE, HNX của nhóm có vốn hóa (không UPCOM), tỉ trọng theo vốn hóa, mỗi mã tối đa 15% (`WEIGHT_CEILING`, `capped_weights`), mốc 100 ở phiên 2/1/2020 (`CAP_BASE_TIME`). Khớp tiêu đề ảnh tháng 12/2026 trong ±0,13% không co giãn (260,46/268,54/240,11/245,34, ảnh 260,309/268,206/240,43/245,612). Trần 14% hay 16%, thêm UPCOM, chỉ HOSE, hoặc thành viên kiểu CORE đều lệch hơn (số đo trong docstring). Nhóm 4–6 mã có số mã × 15% < 100% nên thành chia đều; `describe()` ghi rõ. Nhóm chưa có vốn hóa thì lùi về CORE và ghi "chưa có vốn hóa".
  - **CORE, riêng BĐS_TM** (ảnh ^BDS_TM): `choose_members` = thanh khoản (giá trị khớp TB 60 phiên ≥ 20 tỷ, ít nhất 5 mã) rồi lọc cùng nhịp (`consensus_members`: trung vị tương quan ≥ 0,55 thì bỏ mã < 0,7 × trung vị, không dưới 3 mã). Quy tắc tự bỏ NVL, VPI, ra đúng 9 mã của ảnh (CEO, DIG, DXG, HDC, HDG, KDH, NLG, PDR, TCH). Chia đều, mốc 100 ở phiên 2/1/2024 (`CORE_BASE_TIME`). Ngày 18/12/2026 lệch −0,10/−0,01/−0,14/−0,32% không co giãn. CAP không khớp ảnh này (mức thấp hơn 3–4%, không có mốc tròn); rà từng mã: thêm VPI, KOS, SJS, NVL làm lệch tăng, mã khác đổi dưới 0,25 điểm %.
  - Đổi trần, bộ mã, mốc hay cách chia thì đo lại với cả hai ảnh (cách đọc điểm ảnh ghi trong docstring). Không tái cân bằng mỗi ngày như `rrg.composite_index`: cách đó biến giá nảy của mã kém thanh khoản thành lãi ảo (nhóm Xây dựng ×112 từ 2013). Đừng đổi sang dùng `composite_index`.
- Nến làm tròn 2 số lẻ (`DECIMALS`, người dùng yêu cầu 27/12/2026; mức thấp nhất từ 2013 của các nhóm là 3,73 điểm). Trục tung chỉ là mức chỉ số, không phải số đo sức mạnh; "Avg Value" trên ảnh = giá đóng cửa × "Avg Vol". Khối lượng (tổng các mã) chưa khớp cả hai ảnh: ảnh 8300 thấp hơn, ảnh ^BDS_TM cao hơn.
- Ảnh ^BDS_TM có nến cuối là 18/12/2026 (ngày 23/12 chỉ là con trỏ); ảnh 8300 có tuần cuối 21–25/12/2026. Mốc chính xác để đo lại nằm trên tiêu đề ba khung (nến đang chọn: ngày 18/12/2026, tuần 23–27/2/2026, tháng 2/2026; số trong docstring). Khung Tháng đo bằng cách vẽ nến tháng của công thức đè lên ảnh, cùng thang.
- Chỉ có khung D từ kho nến (Tuần, Tháng do biểu đồ gộp); server trả 400 với khung khác, giao diện tắt nút phút/giờ. Không realtime.
- `/api/history` trả thêm `kind: "sector"` để biểu đồ hiện 2 số lẻ và ghi chú riêng. `/api/symbol` của mã ngành không hỏi TradingView.
- **Tính sẵn rồi lưu** vào bảng `sectors` (thành viên, vốn hóa, `last_time`) và `sector_candles` (nến chỉ số, điểm). Lúc mở biểu đồ chỉ đọc bản lưu (~40 ms, so với 0,6–1,5 giây khi tính) rồi giữ trong RAM 5 phút; request không đụng bảng `candles`. Bản lưu được tính lại bằng `refresh-sectors` (39 nhóm, ~40 giây đo trên MySQL 27/12/2026), và tự chạy sau bước nạp nến hằng ngày. Nhóm chưa có bản lưu thì request đầu tự tính rồi lưu. Sửa công thức, ngưỡng chọn mã, hoặc nạp nến/gán nhóm bằng lệnh tay thì phải chạy `refresh-sectors`, nếu không biểu đồ vẫn hiện bản cũ.
- Lúc tính, đọc kho hai bước (vài tháng gần nhất để chọn mã, rồi cả lịch sử của mã được chọn) để nhóm nhiều mã như Xây dựng không phải đọc hơn nửa triệu nến.
