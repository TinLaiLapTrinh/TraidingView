# RRG và nhóm ngành

`services/rrg.py` tính, `static/js/rrg.js` vẽ bằng SVG. Docstring đầu `rrg.py` ghi đủ công thức; đọc trước khi sửa và cập nhật cùng lúc với code.

## Công thức tóm tắt

1. `rs = 100 × giá / VNINDEX`
2. `ratio_raw` = EMA nhanh của `rs` cao hơn EMA chậm bao nhiêu phần trăm; `mom_raw` = `ratio_raw` trừ EMA của chính nó. Chu kỳ chậm là `window`, nhanh là `max(2, round(window / 3))`.
3. Chia cho **một thang chung cho cả biểu đồ** (`chart_scale`), nén phần xa tâm (`soft`), cộng 100.

## Những quyết định có lý do

Các điểm này đã được chọn để sửa vấn đề cụ thể. Đừng đổi lại nếu chưa hiểu vì sao:

- **Không dùng z-score riêng từng nhóm.** Cách đó làm nhóm vượt 1% và nhóm vượt 4% nằm cách tâm như nhau.
- **Mỗi mã tối đa 35% tỉ trọng** (`WEIGHT_CAP`). Không chặn thì FPT chiếm khoảng 83% nhóm Công nghệ.
- **Chu kỳ "1 ngày" dùng 12 nến giờ**, vì 5 nến giờ quá nhạy.
- **Không có giá realtime thì cắt VNINDEX về phiên cuối của kho.** Nếu không, mọi ngành trông như tụt hậu.
- **Leader chọn trong từng ngành**, không chọn từ cả thị trường. Điều kiện nằm ở `_pick_leaders`.
- **Vùng trung tính** (cách tâm dưới `NEUTRAL`) và **dẫn dắt hẹp** được báo riêng, vì điểm sát tâm hoặc nhóm do một mã kéo rất dễ đọc nhầm.
- ETF không vào RRG. Nhóm cần ít nhất 2 mã. Nhóm nhỏ được bù mã thanh khoản thấp hơn.

## Chu kỳ trên giao diện

`PERIODS` trong `rrg.js`:

| Nút | `tf` | `window` |
|---|---|---|
| 1 ngày | `H` | 12 |
| 1 tuần (mặc định) | `D` | 5 |
| 1 tháng | `D` | 22 |

Với `tf=D`, đuôi vẫn lấy mẫu theo **giờ** (5 điểm mỗi phiên, trường `point_tf` = `H`). `change_pct` luôn so với phiên trước, bất kể chu kỳ.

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
