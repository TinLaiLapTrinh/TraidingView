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
- **Chu kỳ "1 ngày" dùng 12 nến giờ**, vì 5 nến giờ quá nhạy.
- **Không có giá realtime thì cắt VNINDEX về phiên cuối của kho.** Nếu không, mọi ngành trông như tụt hậu.
- **Leader chọn trong từng ngành**, không chọn từ cả thị trường. Điều kiện nằm ở `_pick_leaders`. Từ 23/12/2026 leader cần thêm dòng tiền xác nhận (`money_flow`: tiền khớp phiên tăng > phiên giảm và giá trị khớp cao hơn `FLOW_BASE` phiên trước chu kỳ): đo 2024-2026, leader 10 phiên sau vượt trung bình ngành +0,29%/+0,57% (chu kỳ tuần/tháng) so với +0,21%/+0,36%. Chấm điểm tổng hợp hay nghiêng vốn hóa không hơn; chỉ cho mã lớn làm leader thì kém hẳn. Tỉ lệ leader thắng ngành chỉ 44-48%: không trình bày leader như khuyến nghị mua. Script đo không nằm trong repo; muốn đo lại thì viết lại theo mô tả trong chú thích ở đầu `rrg.py`.
- **Trụ ngành** (`pillars_of`): các mã tỉ trọng lớn nhất cộng dồn tới `PILLAR_SHARE` (một nửa) chỉ số ngành. Leader là mã mạnh nhất, trụ là mã kéo ngành và VNINDEX nhiều nhất; hai thứ thường khác nhau (12/2026: leader ngân hàng KLB, NVB, SGB; trụ VCB, CTG, BID, TCB, VPB). Đừng định nghĩa trụ theo mức đóng góp vào biến động: mã nhỏ tăng gấp đôi sẽ thành "trụ".
- **Tỉ trọng và dòng tiền** gửi kèm mỗi điểm cuối: `market_weight` (% vốn hóa các mã trên RRG), `weight` (mã: % trong chỉ số ngành), `flow_pct`, `value_ratio`. Dòng tiền tính trên nến ngày đã đóng cửa trong kho, không có phiên đang chạy. Dòng tiền cấp ngành chỉ để hiển thị: không báo trước được ngành nào sẽ vượt.
- **Vùng trung tính** (cách tâm dưới `NEUTRAL`) và **dẫn dắt hẹp** được báo riêng, vì điểm sát tâm hoặc nhóm do một mã kéo rất dễ đọc nhầm.
- **Mã vào RRG là các mã đầu ngành theo vốn hóa** (`pick_members`, người dùng yêu cầu 23/12/2026): thanh khoản ≥ 1/5 `min_value`, vốn hóa ≥ `CAP_FLOOR` (300 tỷ); ngành chưa đủ `MIN_PER_SECTOR` (3) mã thì bù mã vốn hóa lớn nhất; tối đa `MAX_MEMBERS` (500). Khoảng 390 mã, 39 nhóm. Mã trống vốn hóa chỉ vào khi thanh khoản ≥ `min_value`, nên lấp vốn hóa bằng `refresh-fundamentals --caps-only`.
- ETF không vào RRG. Nhóm cần ít nhất 2 mã. Mã thiếu vốn hóa lấy vốn hóa trung vị của nhóm khi tính trọng số.

## Chu kỳ trên giao diện

`PERIODS` trong `rrg.js`:

| Nút | `tf` | `window` |
|---|---|---|
| 1 ngày | `H` | 12 |
| 1 tuần (mặc định) | `D` | 5 |
| 1 tháng | `D` | 22 |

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
- Màu luôn đi kèm tên, vì nhiều ngành cùng lúc sẽ có cặp màu gần nhau.
- Cập nhật giá thì điểm trượt mượt; đổi nhóm, chu kỳ hoặc ngành thì vẽ lại từ đầu (xem `apply`).
- Thêm trường mới vào phản hồi thì hiện cả ở tooltip và bảng nếu người dùng cần đọc.

## Nhóm ngành (`services/groups.py`)

Thứ tự gán: ETF → danh sách chọn tay trong `GROUPS` → tên công ty → mã ICB của VNDirect → ngành TradingView → "Khác".

- Chuyển một mã sang nhóm khác: thêm mã vào danh sách tay của nhóm đó, xóa khỏi nhóm cũ, rồi chạy `refresh-groups`. Nhóm đứng trước thắng nếu mã nằm ở hai nơi.
- Thứ tự trong `GROUPS` cũng là thứ tự hiển thị.
- Đổi tên nhóm thì sửa `SECTOR_COLORS`. Link cũ dạng `/rrg?sector=Tên` và lựa chọn đã lưu trong trình duyệt sẽ không còn khớp.
- Tên nhóm không được chứa dấu phẩy, vì tham số `sector` tách các ngành bằng dấu phẩy.
