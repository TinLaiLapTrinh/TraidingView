"""Mọi con số quy tắc của trang Quản lý danh mục (trang quản trị), ở MỘT chỗ. File khác chỉ đọc từ đây, không viết lại số.

Thiết kế người dùng chốt 26/12/2026: tab Từng khách (sửa trực tiếp từng mã), tab Tổng hợp (mỗi mã một dòng, ghi chú riêng),
cột phải Việc cần xử lý. Cột Tín hiệu của mỗi mã chấm theo giá đóng cửa ngày trong kho nến (cùng nguồn với các chức năng khác):
thủng giá cắt lỗ, thủng hỗ trợ, tín hiệu phụ, vượt đỉnh (services/portfolio.py tính). Người dùng bỏ bộ lọc tín hiệu 26/12/2026.

Tham số chỉ báo lấy đúng như các nhóm chỉ báo người dùng đã cài (static/js/indicators/groups.js, người dùng yêu cầu
25/12/2026): đổi tham số ở groups.js thì đổi cả ở đây. Giá là đồng, % là 0–100.
"""

# ---------- Mốc hỗ trợ (người dùng 25/12/2026: thủng đáy cũ, dao găm, Kijun, SuperTrend là vi phạm, xem xét bán) ----------
OLD_LOW_SESSIONS = 20  # đáy cũ = đáy thấp nhất của 20 phiên ngay trước phiên đang xét (không tính phiên đó)
MID_MEDIUM = 65  # dao găm trung hạn của Ichimoku Trịnh Phát: (đỉnh cao nhất + đáy thấp nhất 65 phiên) ÷ 2
MID_LONG = 129  # dao găm dài hạn
TENKAN_PERIOD = 9  # Ichimoku Trịnh Phát 9, 17, 26 (indicators/ichimoku.js)
KIJUN_PERIOD = 17
SUPERTREND_PERIOD = 12  # Nhóm 6: SuperTrend 12, 2 (không phải mặc định 10, 3 của chỉ báo)
SUPERTREND_FACTOR = 2

# Thứ tự hiện trên giao diện: mốc ngắn hạn trước
SUPPORTS = (
    ("kijun", f"Kijun {KIJUN_PERIOD}"),
    ("supertrend", f"SuperTrend {SUPERTREND_PERIOD}, {SUPERTREND_FACTOR}"),
    ("day_cu", f"Đáy cũ {OLD_LOW_SESSIONS} phiên"),
    ("dao_gam_trung", f"Dao găm {MID_MEDIUM}"),
    ("dao_gam_dai", f"Dao găm {MID_LONG}"),
)
SUPPORT_NAMES = dict(SUPPORTS)
SHORT_SUPPORTS = ("kijun", "supertrend")  # mốc ngắn hạn: chỉ thủng mốc này mà còn trên hai dao găm thì ghi chú

# ---------- Vượt đỉnh (người dùng 25/12/2026: phá vỡ thì gia tăng, dời hỗ trợ lên) ----------
BREAKOUT_HIGH_SESSIONS = 20  # đóng cửa vượt đỉnh cao nhất 20 phiên trước đó
BREAKOUT_RECENT = 3  # cú vượt trong 3 phiên gần nhất (tính cả phiên cuối) và giá vẫn trên mức vừa vượt

# ---------- Tín hiệu phụ (người dùng 25/12/2026: MA10/20, MA50/200, Tenkan/Kijun, RSI, MACD, DMI, Aroon) ----------
# (MA nhanh, MA chậm, tên khi cắt lên, tên khi cắt xuống); MA50/200 theo Nhóm 5
CROSS_PAIRS = ((10, 20, None, None), (50, 200, "golden cross", "death cross"))
RSI_PERIOD, RSI_HIGH, RSI_LOW, RSI_MID = 14, 70, 30, 50  # Nhóm 1, 5: RSI 14
MACD_FAST, MACD_SLOW, MACD_SIGNAL = 12, 26, 9  # Nhóm 1, 5
DMI_PERIOD, ADX_TREND = 14, 25  # Nhóm 2: DMI 14; ADX từ 25 coi là có xu hướng
AROON_PERIOD = 14  # Nhóm 2
SIDE_WARN_MIN = 4  # Chú ý khi từ 4 tín hiệu phụ (trong 7) nghiêng giảm
CROSS_WARN_RECENT = 5  # Chú ý khi trong 5 phiên gần nhất có cắt xuống: MA10/MA20, MA50/MA200, Tenkan/Kijun

# ---------- Mức tín hiệu: xét từ trên xuống, gặp điều kiện đúng đầu tiên thì dừng ----------
LEVEL_STOP = "cat_lo"  # đóng cửa dưới giá cắt lỗ khách đặt (chưa tự làm gì: không xóa mã khỏi danh mục)
LEVEL_BROKEN = "thung_ho_tro"
LEVEL_WATCH = "chu_y"
LEVEL_BREAKOUT = "vuot_dinh"
LEVEL_HOLD = "giu"
LEVELS = (  # (mã, tên, ý nghĩa) — giao diện tô màu theo mã
    (LEVEL_STOP, "Thủng cắt lỗ", "Đóng cửa dưới giá cắt lỗ đã đặt"),
    (LEVEL_BROKEN, "Thủng hỗ trợ", "Đóng cửa dưới Kijun, SuperTrend đảo giảm, dưới đáy cũ hoặc dưới dao găm: xem xét bán"),
    (LEVEL_WATCH, "Chú ý", f"Từ {SIDE_WARN_MIN}/7 tín hiệu phụ nghiêng giảm hoặc vừa cắt xuống trong {CROSS_WARN_RECENT} phiên"),
    (LEVEL_BREAKOUT, "Vượt đỉnh", f"Đóng cửa vượt đỉnh {BREAKOUT_HIGH_SESSIONS} phiên: có thể gia tăng, hỗ trợ dời lên mức vừa vượt"),
    (LEVEL_HOLD, "Giữ", "Chưa vi phạm mốc nào"),
)
LEVEL_NAMES = {code: name for code, name, _ in LEVELS}

# ---------- Dữ liệu ----------
HISTORY_DAYS = 420  # ngày lịch nến đọc cho mỗi mã: ~285 phiên, đủ cho MA200 và dao găm 129 (cùng TAIL_DAYS của trang Bộ lọc)
MIN_SESSIONS = KIJUN_PERIOD + 1  # dưới chừng này phiên thì chưa chấm tín hiệu

# ---------- Việc cần xử lý ----------
TASK_STATUSES = (("chua_lam", "Chưa làm"), ("dang_lam", "Đang làm"), ("xong", "Xong"))
TASK_DEFAULT_STATUS = "chua_lam"
TASK_TITLE_MAX = 200
NOTE_MAX = 2000  # ghi chú khách, ghi chú mã, nội dung việc
POSITION_NOTE_MAX = 500

# ---------- Đăng nhập (tùy chọn: chỉ khi đặt PORTFOLIO_PASSWORD trong .env) ----------
LOGIN_HOURS = 12  # phiên đăng nhập hết hạn sau 12 giờ
LOGIN_MAX_FAILS = 5  # sai 5 lần trong 15 phút thì khóa 15 phút
LOGIN_LOCK_MINUTES = 15
