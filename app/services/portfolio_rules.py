"""Mọi con số quy tắc của trang Quản lý danh mục (trang quản trị), ở MỘT chỗ. File khác chỉ đọc từ đây, không viết lại số.

Thiết kế người dùng chốt 26/12/2026: tab Từng khách (sửa trực tiếp từng mã), tab Tổng hợp (mỗi mã một dòng, ghi chú riêng),
cột phải Việc cần xử lý. Cột Tín hiệu của mỗi mã chấm theo giá đóng cửa ngày trong kho nến (cùng nguồn với các chức năng khác):
thủng giá cắt lỗ, thủng hỗ trợ, tín hiệu phụ, vượt đỉnh (services/portfolio.py tính). Người dùng bỏ bộ lọc tín hiệu 26/12/2026.
28/12/2026 thêm theo ảnh mẫu bảng PMS/RMS: tiền hai tiểu khoản, NAV, Heat, khung hạn mức, sổ lệnh Mua/Bán, hàng về T+2.5, ảnh
chụp NAV mỗi ngày, chế độ thị trường theo VNINDEX (services/portfolio_risk.py tính).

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

# ---------- Tiền, NAV, rủi ro (services/portfolio_risk.py; người dùng chốt 28/12/2026 theo ảnh mẫu bảng PMS/RMS) ----------
# Hai tiểu khoản cổ phiếu, chưa làm phái sinh. Tiền và dư nợ người dùng nhập tay; lệnh Mua/Bán tự trừ, cộng tiền tiểu khoản.
ACCOUNT_NORMAL = "thuong"
ACCOUNT_MARGIN = "margin"
ACCOUNTS = ((ACCOUNT_NORMAL, "TK thường"), (ACCOUNT_MARGIN, "TK margin"))
ACCOUNT_NAMES = dict(ACCOUNTS)
# Sức mua TK margin = NAV tiểu khoản ÷ tỷ lệ ký quỹ ban đầu − giá trị cổ phiếu đang giữ. 50% là mức phổ biến (vay 1 đồng trên
# 1 đồng vốn, ảnh mẫu: NAV 1,5 tỷ → sức mua 3 tỷ). Công ty chứng khoán cho vay theo từng mã nên sức mua thật có thể thấp hơn.
MARGIN_INITIAL_PCT = 50
LOT = 100  # lô chẵn HOSE, HNX, UPCoM: khối lượng gợi ý làm tròn xuống bội số 100

# Hàng về T+2.5: mua ngày T thì bán được từ phiên chiều (13:00 giờ Việt Nam) của ngày giao dịch thứ 2 sau T. Đếm ngày thứ Hai
# tới thứ Sáu, KHÔNG trừ ngày nghỉ lễ (kho chưa có lịch nghỉ): quanh Tết, 30/4, 2/9 hàng về muộn hơn số trang hiện.
SETTLE_DAYS = 2
SETTLE_HOUR = 13

TRADE_SIDES = (("mua", "Mua"), ("ban", "Bán"))
TRADE_NOTE_MAX = 200
TRADES_SHOWN = 200  # lệnh gần nhất của mỗi khách gửi về trang (sổ lệnh); Winrate, Profit factor vẫn tính trên mọi lệnh

# Khung hạn mức rủi ro: người dùng sửa ở tab Rủi ro & hiệu suất, lưu ở instance/portfolio_limits.json, dùng chung mọi khách.
# Mặc định lấy đúng ảnh mẫu người dùng gửi 28/12/2026 (4% mỗi lệnh, Heat 10%, một mã 20%, một ngành 20%). Tài liệu
# docs/quan-tri-danh-muc-knowledge-base.md gợi ý thấp hơn (1% mỗi lệnh, tổng rủi ro mở 6%): người dùng tự chỉnh.
LIMIT_FIELDS = (  # (khóa, tên, mặc định, nhỏ nhất, lớn nhất), đơn vị % NAV
    ("risk_pct", "% rủi ro mỗi lệnh", 4.0, 0.1, 20.0),
    ("heat_pct", "Trần Heat", 10.0, 0.5, 100.0),
    ("symbol_pct", "Trần một mã", 20.0, 1.0, 100.0),
    ("sector_pct", "Trần một ngành", 20.0, 1.0, 100.0),
)
LIMIT_DEFAULTS = {key: default for key, _, default, _, _ in LIMIT_FIELDS}
LIMITS_FILE = "portfolio_limits.json"

# Chế độ thị trường theo tín hiệu VNINDEX, chấm bằng đúng luật của trang (services/portfolio.technical), người dùng chọn
# 28/12/2026. (mã, tên, hệ số nhân % rủi ro mỗi lệnh): Phòng thủ khóa mua mới (hệ số 0).
REGIME_DEFENSE, REGIME_CAUTION, REGIME_NORMAL = "phong_thu", "than_trong", "binh_thuong"
REGIMES = ((REGIME_DEFENSE, "Phòng thủ", 0.0), (REGIME_CAUTION, "Thận trọng", 0.5), (REGIME_NORMAL, "Bình thường", 1.0))
REGIME_OF_LEVEL = {LEVEL_BROKEN: REGIME_DEFENSE, LEVEL_WATCH: REGIME_CAUTION, LEVEL_BREAKOUT: REGIME_NORMAL,
                   LEVEL_HOLD: REGIME_NORMAL}
INDEX_SYMBOL = "VNINDEX"  # nến ngày VNDirect (services/history.py), điểm, không nhân 1000
INDEX_TTL = 1800  # giây: giữ nến VNINDEX 30 phút (cùng INDEX_TTL của bộ lọc)

# Hiệu suất từ ảnh chụp NAV mỗi ngày (client_nav_snapshots). Sửa tay tiền, dư nợ, khối lượng coi như nạp/rút (dòng tiền), không
# tính là lãi lỗ; chỉ giá đổi và lệnh Mua/Bán tạo ra lãi lỗ.
TRADING_DAYS_YEAR = 252
MIN_RETURNS = 20  # dưới 20 phiên lợi nhuận thì chưa tính Sharpe, Sortino (quá ít số, kết quả nhảy lung tung)
RISK_FREE_PCT = 0.0  # %/năm trừ khỏi lợi nhuận khi tính Sharpe, Sortino; 0 = không trừ (bản đơn giản)

# Phân hóa: tham số đầu tư từng mã, từng khách (services/portfolio_spread.py, người dùng yêu cầu 31/12/2026)
SPREAD_SESSIONS = 120  # phiên gần nhất dùng tính beta, biến động: khoảng nửa năm, đủ dài để đỡ nhiễu mà vẫn theo kịp gần đây
SPREAD_MIN = 60  # ít hơn chừng này phiên lợi nhuận chung với VNINDEX thì chưa tính
RETURN_SHORT, RETURN_LONG = 20, 60  # phiên: khoảng 1 tháng, 3 tháng

# ---------- Ô Trợ lý danh mục (services/portfolio_ai.py, người dùng yêu cầu 27/12/2026) ----------
# Từ 28/12/2026 trần một mã, một ngành lấy từ khung hạn mức rủi ro (LIMIT_FIELDS, người dùng chỉnh được), tỷ trọng tính trên NAV
# (tiền + cổ phiếu − dư nợ). Phần mềm so trần, AI chỉ giải thích.
AI_MAX_CLIENTS = 40  # khách in vào ngữ cảnh khi hỏi toàn bộ danh mục (gấp trước); quá thì ghi số khách bị lược
AI_MAX_SYMBOLS = 60  # mã in vào bảng toàn bộ danh mục (tỷ trọng lớn trước)
AI_MAX_SECTORS = 8  # ngành in ra, lớn trước
AI_RECENT_CHATS = 15  # lịch sử hỏi đáp hiện trong ô
AI_SMALL_INT = 10  # dò số trong câu trả lời: số nguyên tới 10 không kèm % (thứ tự mục, "2 câu", T+2) không đánh dấu
