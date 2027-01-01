"""Trang Hàng hóa (/hang-hoa): danh mục mặt hàng theo ngành bị ảnh hưởng, cổ phiếu liên quan, trạng thái độ mới của giá,
đồ thị nhỏ 3 tháng và bảng so giá thế giới với Việt Nam.

File này không tự gọi mạng: lấy giá qua ba client (mỗi nguồn một file service):

- ``TradingViewClient.futures``: hợp đồng tương lai (trễ 10–30 phút tùy sàn, đọc từ ``update_mode``), giá giao ngay CFD
  realtime (TVC:GOLD, TVC:UKOIL, OANDA:XCUUSD...: "streaming", không trễ) và tỷ giá, một lần gọi. Mặt hàng có giá giao
  ngay realtime thì dùng giá đó (người dùng yêu cầu 01/01/2027 "realtime hoặc cập nhật mới nhất có thể"): CFD bám theo hợp
  đồng tương lai gần nhất nhưng không phải giá khớp trên sàn, không có khối lượng, OI. ``TradingViewClient.recent_daily``:
  nến ngày cho đồ thị nhỏ.
- ``SimplizeClient.history``: giá trong nước theo ngày (cá tra, tôm thẻ, heo hơi, thép D10, xăng RON92, dầu DO): không có
  sàn nên không có realtime; heo hơi chỉ có số theo tuần.
- ``SjcClient.gold_bar``: giá vàng miếng SJC đang niêm yết.

Chấm trạng thái (người dùng chọn 01/01/2027): xanh lá realtime, vàng trễ 10 phút, xám trễ 15 phút, đỏ trễ lâu hơn (20,
30 phút, giá theo ngày/tuần) hoặc mất kết nối; dòng đỏ ghi rõ là trường hợp nào (``status_text``).

- Cổ phiếu liên quan chia hai phía: ``sells`` bán ra mặt hàng này (hoặc sống nhờ giá nó: dịch vụ dầu khí, tự nuôi cá), giá
  tăng thường có lợi; ``buys`` mua làm nguyên liệu, giá tăng là chi phí tăng. Phân theo hoạt động chính của công ty, KHÔNG
  đo tương quan giá, chỉ để tham khảo. Ví dụ quặng sắt chỉ có HPG (lò cao); HSG, NKG mua HRC về cán, mạ nên nằm ở dòng HRC
  và kẽm.
- Một mặt hàng có thể thuộc nhiều ngành (nhôm: kim loại và lon bia): ``groups``, ngành đầu là ngành chính.
- Giá liên tục (``1!``) nhảy khi chuyển sang kỳ hạn mới: % ngày hôm đó gồm cả chênh lệch hai kỳ hạn, không phải giá đi thật.
- Không có giá bia giao dịch ở đâu: nhóm "Bia, đồ uống" là giá nguyên liệu chính có trên sàn (lúa mạch, nhôm làm lon).
- Đã xem và không dùng (31/12/2026–01/01/2027): heo hơi, PVC, cước container của sàn Trung Quốc (DCE, INE: nguồn miễn phí
  không trả); heo nạc Mỹ (không đi cùng giá heo Việt Nam); nhôm, HRC của COMEX (khớp 1 hợp đồng/phiên); cao su TSR20 của
  OSE (TOCOM:TSR21! không khớp, OI 0); sữa bột tách béo NZX (không khớp).
"""

import logging
import math
import threading
import time
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from .cache import Refresher
from .simplize import SimplizeError
from .sjc import SjcError
from .tradingview import TradingViewError

log = logging.getLogger(__name__)

# Ngành bị ảnh hưởng: khóa, tên, các ngành cổ phiếu (dòng nhỏ dưới tên nhóm).
GROUPS = (
    ("dau-khi", "Dầu khí, năng lượng", "Khai thác, dịch vụ dầu khí, lọc dầu, bán lẻ xăng, điện, than, hàng không"),
    ("thep", "Thép, kim loại", "Thép, tôn mạ, dây cáp điện, xây dựng"),
    ("vang", "Vàng, bạc", "Trang sức, vàng miếng"),
    ("phan-bon", "Phân bón", "Đạm, phân hỗn hợp"),
    ("chan-nuoi", "Chăn nuôi, thức ăn", "Chăn nuôi heo, thức ăn chăn nuôi, sữa đậu nành"),
    ("thuy-san", "Thủy sản", "Cá tra, tôm, thức ăn thủy sản"),
    ("nong-san", "Nông sản xuất khẩu", "Cà phê, gạo"),
    ("cao-su", "Cao su", "Trồng cao su, săm lốp"),
    ("thuc-pham", "Đường, sữa, dầu ăn", "Mía đường, sữa, bánh kẹo, dầu ăn"),
    ("bia", "Bia, đồ uống", "Bia (không có giá bia trên sàn: đây là nguyên liệu chính)"),
    ("det-may", "Dệt may", "Kéo sợi, dệt"),
)

# source: "tv" (TradingView), "vn" (Simplize, giá trong nước theo ngày), "sjc" (SJC niêm yết; ticker là mã Simplize của
# chuỗi giá cũ để vẽ đồ thị). exchange: nơi có giá, hiện ở title. note: một câu ở title, chỉ khi cần.
Item = namedtuple("Item", "key name groups source ticker exchange unit sells buys note")


def _it(key, name, groups, source, ticker, exchange, unit, sells=(), buys=(), note=""):
    return Item(key, name, tuple(groups), source, ticker, exchange, unit, tuple(sells), tuple(buys), note)


SPOT = "Giá giao ngay (CFD) realtime, bám hợp đồng tương lai gần nhất; không phải giá khớp trên sàn."
RUBBER_SELLS = ("GVR", "PHR", "DPR", "DRI", "TRC", "TNC", "HRC", "RTB")
RUBBER_BUYS = ("DRC", "CSM", "SRC")
SUGAR_SELLS = ("SBT", "QNS", "LSS", "SLS", "KTS")
FEED_BUYS = ("DBC", "BAF", "HAG", "MML")
STEEL_SELLS = ("HPG", "TVN", "TIS", "POM")

# Mã TradingView đã gọi thử, tất cả đều trả giá (25/12/2026; SHFE, ZCE, GC, RB, ZR, NCF, ULS ngày 31/12/2026; giá giao
# ngay, SHFE:BU, SHFE:RU, NZX:WMP, ASX24:UB ngày 01/01/2027). Đơn vị đối chiếu với trường currency (USX = cent, CNY, MYR,
# JPY, AUD) và khoảng giá thật. Cao su RSS3 của sàn OSE nằm dưới tên TOCOM trên TradingView (TOCOM đã nhập vào OSE).
# "giạ" = bushel, "tấn ngắn" = short ton (907 kg).
ITEMS = (
    # ----- Dầu khí, năng lượng -----
    _it("brent", "Dầu Brent", ["dau-khi"], "tv", "TVC:UKOIL", "Giao ngay", "USD/thùng",
        ("PVD", "PVS", "GAS", "PVB", "PVC"), ("BSR",), SPOT + " Dầu thô Việt Nam bán theo giá Brent."),
    _it("wti", "Dầu WTI", ["dau-khi"], "tv", "TVC:USOIL", "Giao ngay", "USD/thùng", note=SPOT),
    _it("xang-the-gioi", "Xăng RBOB (Mỹ)", ["dau-khi"], "tv", "NYMEX:RB1!", "NYMEX", "USD/gallon", ("BSR",), ("PLX", "OIL")),
    _it("xang-vn", "Xăng RON92 (VN)", ["dau-khi"], "vn", "GAS:RON92:VN", "Việt Nam", "đ/lít", ("PLX", "OIL"),
        note="Giá bán lẻ trong nước, gồm thuế, phí; đổi theo kỳ điều hành."),
    _it("diesel", "Dầu diesel (gasoil)", ["dau-khi"], "tv", "ICEEUR:ULS1!", "ICE EU", "USD/tấn", ("BSR",),
        ("PLX", "OIL", "HVN", "VJC")),
    _it("do-vn", "Dầu DO (VN)", ["dau-khi"], "vn", "GAS:DO:VN", "Việt Nam", "đ/lít", ("PLX", "OIL"),
        note="Giá bán lẻ trong nước, gồm thuế, phí; đổi theo kỳ điều hành."),
    _it("khi", "Khí tự nhiên (Mỹ)", ["dau-khi"], "tv", "OANDA:NATGASUSD", "Giao ngay", "USD/MMBtu", ("GAS",),
        note=SPOT + " Giá khí Henry Hub của Mỹ, khí trong nước định giá theo dầu."),
    _it("than", "Than Newcastle", ["dau-khi"], "tv", "ICEEUR:NCF1!", "ICE EU", "USD/tấn",
        ("TVD", "NBC", "THT", "HLC", "MDC"), ("QTP", "PPC", "HND", "HT1", "BCC")),
    _it("nhua-duong", "Nhựa đường (TQ)", ["dau-khi"], "tv", "SHFE:BU1!", "SHFE", "CNY/tấn", ("PLC",), ("C4G", "HHV", "LCG"),
        note="Nhựa đường rải đường: công ty xây cầu đường mua vào."),
    # ----- Thép, kim loại -----
    _it("quang-sat", "Quặng sắt", ["thep"], "tv", "SGX:FEF1!", "SGX", "USD/tấn", (), ("HPG",)),
    _it("thep-hrc", "Thép cuộn HRC (TQ)", ["thep"], "tv", "SHFE:HC1!", "SHFE", "CNY/tấn", ("HPG",),
        ("HSG", "NKG", "GDA", "VGS", "TLH")),
    _it("thep-thanh", "Thép thanh (TQ)", ["thep"], "tv", "SHFE:RB1!", "SHFE", "CNY/tấn", STEEL_SELLS, ("CTD", "VCG")),
    _it("thep-d10", "Thép D10 (VN)", ["thep"], "vn", "STEEL:D10:VN", "Việt Nam", "đ/kg", STEEL_SELLS, ("CTD", "VCG"),
        note="Thép thanh vằn D10 giá trong nước."),
    _it("kem", "Kẽm (TQ)", ["thep"], "tv", "SHFE:ZN1!", "SHFE", "CNY/tấn", ("KSV",), ("HSG", "NKG", "GDA")),
    _it("nhom", "Nhôm (TQ)", ["thep", "bia"], "tv", "SHFE:AL1!", "SHFE", "CNY/tấn", (), ("SAB", "BHN", "SMB"),
        note="Nhôm làm lon bia, nước ngọt."),
    _it("dong", "Đồng", ["thep"], "tv", "OANDA:XCUUSD", "Giao ngay", "USD/pound", ("KSV", "MSR"), ("GEE",), SPOT),
    # ----- Vàng, bạc -----
    _it("vang", "Vàng thế giới", ["vang"], "tv", "TVC:GOLD", "Giao ngay", "USD/ounce", (), ("PNJ",), SPOT),
    _it("vang-sjc", "Vàng miếng SJC", ["vang"], "sjc", "GOLD:VN:SELL", "SJC", "đ/lượng",
        note="Giá bán ra vàng miếng SJC 1 lượng tại TP.HCM, SJC niêm yết."),
    _it("bac", "Bạc", ["vang"], "tv", "TVC:SILVER", "Giao ngay", "USD/ounce", note=SPOT),
    _it("bach-kim", "Bạch kim", ["vang"], "tv", "TVC:PLATINUM", "Giao ngay", "USD/ounce", note=SPOT),
    # ----- Phân bón -----
    _it("ure", "Urê (TQ)", ["phan-bon"], "tv", "ZCE:UR1!", "ZCE", "CNY/tấn", ("DPM", "DCM", "DHB"), ("BFC", "SFG")),
    # ----- Chăn nuôi, thức ăn -----
    _it("ngo", "Ngô", ["chan-nuoi"], "tv", "OANDA:CORNUSD", "Giao ngay", "USD/giạ", (), FEED_BUYS, SPOT),
    _it("kho-dau-tuong", "Khô đậu tương", ["chan-nuoi", "thuy-san"], "tv", "CBOT:ZM1!", "CBOT", "USD/tấn ngắn", (),
        FEED_BUYS + ("ANV",)),
    _it("dau-tuong", "Đậu tương", ["chan-nuoi"], "tv", "OANDA:SOYBNUSD", "Giao ngay", "USD/giạ", (), ("QNS",), SPOT),
    _it("lua-mi", "Lúa mì", ["chan-nuoi"], "tv", "OANDA:WHEATUSD", "Giao ngay", "USD/giạ", note=SPOT),
    _it("heo-vn", "Heo hơi miền Bắc", ["chan-nuoi"], "vn", "PIG:NORTH:VN", "Việt Nam", "đ/kg", FEED_BUYS,
        note="Giá khảo sát mỗi tuần một lần."),
    _it("heo-tq", "Heo hơi Trung Quốc", ["chan-nuoi"], "vn", "PIG:CHINA", "Trung Quốc", "CNY/kg",
        note="Giá khảo sát mỗi tuần một lần."),
    # ----- Thủy sản -----
    _it("ca-tra", "Cá tra tại ao", ["thuy-san"], "vn", "VN:CATRA", "Việt Nam", "đ/kg", ("VHC", "ANV", "IDI", "ACL", "ASM"),
        note="Giá thu mua cá nguyên liệu ở ao (ĐBSCL). Công ty tự nuôi phần lớn cá nên giá lên thường có lợi."),
    _it("tom-the", "Tôm thẻ tại ao", ["thuy-san"], "vn", "VN:TOMTHE", "Việt Nam", "đ/kg", (), ("FMC", "MPC", "CMX"),
        note="Giá thu mua tôm nguyên liệu ở ao: nhà chế biến mua vào."),
    # ----- Nông sản xuất khẩu -----
    _it("robusta", "Cà phê Robusta", ["nong-san"], "tv", "ICEEUR:RC1!", "ICE EU", "USD/tấn", ("CFV", "PCF"), ("VCF",)),
    _it("arabica", "Cà phê Arabica", ["nong-san"], "tv", "ICEUS:KC1!", "ICE US", "cent/pound"),
    _it("gao", "Gạo thô (Mỹ)", ["nong-san"], "tv", "CBOT:ZR1!", "CBOT", "USD/tạ Mỹ", ("PAN", "AFX", "VSF", "TAR"),
        note="Gạo Mỹ (tạ Mỹ = 45,36 kg), không phải giá gạo Việt Nam: chỉ để xem xu hướng."),
    # ----- Cao su -----
    _it("cao-su-rss3", "Cao su RSS3 (Nhật)", ["cao-su"], "tv", "TOCOM:TRB1!", "OSE", "JPY/kg", RUBBER_SELLS, RUBBER_BUYS),
    _it("cao-su-tsr20", "Cao su TSR20", ["cao-su"], "tv", "SGX:TF1!", "SGX", "cent/kg", RUBBER_SELLS, RUBBER_BUYS),
    _it("cao-su-tq", "Cao su (TQ)", ["cao-su"], "tv", "SHFE:RU1!", "SHFE", "CNY/tấn", RUBBER_SELLS, RUBBER_BUYS,
        note="Trung Quốc mua phần lớn cao su Việt Nam."),
    # ----- Đường, sữa, dầu ăn -----
    _it("duong-11", "Đường thô số 11", ["thuc-pham"], "tv", "OANDA:SUGARUSD", "Giao ngay", "USD/pound", SUGAR_SELLS,
        ("VNM",), SPOT),
    _it("duong-trang", "Đường trắng", ["thuc-pham"], "tv", "ICEEUR:W1!", "ICE EU", "USD/tấn", SUGAR_SELLS, ("VNM",)),
    _it("sua-bot", "Sữa bột nguyên kem", ["thuc-pham"], "tv", "NZX:WMP1!", "NZX", "USD/tấn", (), ("VNM", "IDP", "MCM", "HNM")),
    _it("dau-co", "Dầu cọ thô", ["thuc-pham"], "tv", "MYX:FCPO1!", "Bursa", "MYR/tấn", (), ("KDC",)),
    _it("dau-dau-tuong", "Dầu đậu tương", ["thuc-pham"], "tv", "CBOT:ZL1!", "CBOT", "cent/pound", (), ("KDC",)),
    _it("ca-cao", "Ca cao", ["thuc-pham"], "tv", "ICEUS:CC1!", "ICE US", "USD/tấn"),
    # ----- Bia, đồ uống (cùng nhôm ở trên) -----
    _it("lua-mach", "Lúa mạch (Úc)", ["bia"], "tv", "ASX24:UB1!", "ASX", "AUD/tấn", (), ("SAB", "BHN", "SMB", "HAD"),
        note="Lúa mạch làm thức ăn chăn nuôi miền Đông nước Úc: sàn không có lúa mạch làm malt. Ít khớp lệnh, giá là giá "
             "thanh toán cuối ngày."),
    # ----- Dệt may -----
    _it("bong", "Bông", ["det-may"], "tv", "ICEUS:CT1!", "ICE US", "cent/pound", (), ("ADS", "TCM", "HTG", "VGT")),
)

# Tỷ giá quy giá thế giới ra đồng (bảng so sánh): TradingView FX_IDC, "streaming".
FX = {"USD": "FX_IDC:USDVND", "CNY": "FX_IDC:CNYVND"}

TV_ITEMS = tuple(it.ticker for it in ITEMS if it.source == "tv")
TICKERS = TV_ITEMS + tuple(FX.values())  # một lần gọi TradingView
DOMESTIC = tuple(it.ticker for it in ITEMS if it.source in ("vn", "sjc"))  # chuỗi Simplize
RELATED_SYMBOLS = tuple(sorted({s for it in ITEMS for s in it.sells + it.buys}))

# So giá thế giới với Việt Nam: khóa, tên, mặt hàng VN, mặt hàng thế giới, tiền tệ của giá thế giới, hệ số đổi đơn vị
# (nhân với giá × tỷ giá), đơn vị so sánh, chú thích (title).
OUNCES_PER_LUONG = 37.5 / 31.1034768  # 1 lượng (cây) = 37,5 g; 1 ounce troy = 31,1034768 g
LITERS_PER_GALLON = 3.785411784
LITERS_PER_TONNE_GASOIL = 7.45 * 158.987294928  # ICE quy gasoil 7,45 thùng/tấn; 1 thùng = 158,987 lít
Pair = namedtuple("Pair", "key name vn world currency factor unit note")
COMPARE = (
    Pair("vang", "Vàng", "vang-sjc", "vang", "USD", OUNCES_PER_LUONG, "đ/lượng",
         "Vàng thế giới × tỷ giá USD/VND × 1,2057 ounce/lượng; chưa gồm thuế, phí nhập khẩu, gia công."),
    Pair("thep", "Thép thanh", "thep-d10", "thep-thanh", "CNY", 1 / 1000, "đ/kg",
         "Thép thanh Thượng Hải × tỷ giá CNY/VND; giá Trung Quốc đã gồm thuế GTGT 13%, chưa gồm vận chuyển."),
    Pair("xang", "Xăng", "xang-vn", "xang-the-gioi", "USD", 1 / LITERS_PER_GALLON, "đ/lít",
         "Xăng RBOB Mỹ (bán buôn) × tỷ giá ÷ 3,785 lít/gallon. Giá trong nước là bán lẻ, gồm thuế, phí, quỹ: xem xu hướng."),
    Pair("dau-do", "Dầu diesel", "do-vn", "diesel", "USD", 1 / LITERS_PER_TONNE_GASOIL, "đ/lít",
         "Gasoil ICE (bán buôn châu Âu) × tỷ giá ÷ 1.184 lít/tấn. Giá trong nước là bán lẻ, gồm thuế, phí: xem xu hướng."),
    Pair("heo", "Heo hơi", "heo-vn", "heo-tq", "CNY", 1, "đ/kg",
         "Heo hơi Trung Quốc × tỷ giá CNY/VND; cả hai là giá khảo sát theo tuần."),
)

# Một mã có ở nhiều sàn (hiếm) thì lấy sàn đứng trước.
EXCHANGE_ORDER = ("HOSE", "HNX", "UPCOM")

DELAY_PREFIX = "delayed_streaming_"
DEFAULT_DIGITS = 2  # pricescale không phải lũy thừa 10 (nông sản CBOT tính theo 1/8 cent)

# Trang tự làm mới mỗi chừng này giây (khi tab đang hiện). Nguồn trễ sẵn 10–30 phút, làm mới nhanh để không cộng thêm;
# TradingViewClient giữ kết quả FUTURES_CACHE_TTL giây nên nhiều người xem vẫn chỉ một lần gọi.
REFRESH_SECONDS = 5

# Trạng thái phiên TradingView trả (current_session). Đã gặp ngày 25/12/2026: market, out_of_session, holiday.
SESSIONS = ("market", "pre_market", "post_market", "out_of_session", "holiday")

# Đồ thị nhỏ: nến ngày 3 tháng (~63 phiên). Nến ngày ít đổi nên nạp lại ngầm mỗi 30 phút; lấy song song SPARK_WORKERS mã
# (mỗi mã một kết nối websocket 0,4–1,7 giây, đo 26/12/2026).
SPARK_BARS = 66
SPARK_DAYS = 92
SPARK_TTL = 1800
SPARK_WORKERS = 4
# Websocket biểu đồ của TradingView báo symbol_error với mọi mã SHFE khi chưa đăng nhập (SHFE:RB1!, RB2!, RBF2027, HC1!,
# ZN1!, AL1!, RU1!, BU1!; đo 01/01/2027; ZCE, SGX, OSE, Bursa thì được), Simplize cũng không có: không gọi thử nữa.
NO_SPARK = ("SHFE:",)
NO_SPARK_TEXT = "TradingView không cho xem nến sàn Thượng Hải khi chưa đăng nhập"
# Giá trong nước (Simplize) đổi tối đa vài lần mỗi ngày: nạp lại ngầm mỗi 10 phút.
DOMESTIC_TTL = 600
DOMESTIC_WORKERS = 4
DAY = 86400
VN_OFFSET = 7 * 3600

# Trạng thái -> chữ (chấm xanh lá, vàng, xám không cần chữ: chú giải ở đầu trang).
LIVE, D10, D15, LATE, LOST = "live", "d10", "d15", "late", "lost"


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def _pct(new, old):
    return round((new / old - 1) * 100, 2) if _num(new) is not None and _num(old) else None


def delay_minutes(update_mode):
    """Độ trễ (phút) từ update_mode của TradingView: 'delayed_streaming_600' -> 10, 'streaming' -> 0, khác -> None."""
    if update_mode == "streaming":
        return 0
    if isinstance(update_mode, str) and update_mode.startswith(DELAY_PREFIX):
        seconds = update_mode[len(DELAY_PREFIX):]
        if seconds.isdigit():
            return int(seconds) // 60
    return None


def delay_status(minutes):
    """Phút trễ -> (trạng thái, chữ): 0 realtime, tới 10 phút vàng, tới 15 phút xám, lâu hơn hoặc không rõ là đỏ."""
    if minutes == 0:
        return LIVE, "Realtime"
    if minutes is None:
        return LATE, "Chưa rõ độ trễ"
    if minutes <= 10:
        return D10, f"Trễ {minutes} phút"
    if minutes <= 15:
        return D15, f"Trễ {minutes} phút"
    return LATE, f"Trễ {minutes} phút"


def price_digits(pricescale):
    """Số chữ số thập phân để hiện giá: pricescale 1000 -> 3; không phải lũy thừa 10 -> 2."""
    scale = _num(pricescale)
    if scale and scale >= 1:
        digits = round(math.log10(scale))
        if 10 ** digits == scale:
            return digits
    return DEFAULT_DIGITS


def position_52w(price, low, high):
    """Vị trí của giá trong khoảng thấp - cao 52 tuần, tính bằng % (0 = đáy, 100 = đỉnh). Thiếu số -> None."""
    price, low, high = _num(price), _num(low), _num(high)
    if price is None or low is None or high is None or high <= low:
        return None
    return round(min(max((price - low) / (high - low), 0.0), 1.0) * 100, 1)


def resolve_related(rows):
    """[(symbol, ticker)] từ bảng symbols -> {symbol: ticker}, ưu tiên sàn theo EXCHANGE_ORDER."""
    rank = {ex: i for i, ex in enumerate(EXCHANGE_ORDER)}
    out = {}
    for symbol, ticker in rows:
        exchange = ticker.split(":", 1)[0]
        old = out.get(symbol)
        if old is None or rank.get(exchange, 99) < rank.get(old.split(":", 1)[0], 99):
            out[symbol] = ticker
    return out


def _day_text(t):
    """Unix giây 00:00 UTC của ngày -> '31/12'."""
    return datetime.fromtimestamp(t, timezone.utc).strftime("%d/%m")


def _value_before(points, t):
    """Giá của điểm cuối cùng có time <= t; không có -> None."""
    found = None
    for p in points:
        if p["time"] > t:
            break
        found = p["close"]
    return found


def _spark(points, last_time):
    return [[p["time"], p["close"]] for p in points if p["time"] >= last_time - SPARK_DAYS * DAY]


def _base(item):
    return {
        "key": item.key, "name": item.name, "ticker": item.ticker, "exchange": item.exchange, "unit": item.unit,
        "note": item.note, "source": {"tv": "TradingView", "vn": "Simplize", "sjc": "SJC"}[item.source],
        "spot": item.exchange == "Giao ngay",
        "price": None, "change": None, "change_pct": None, "perf_w": None, "perf_1m": None, "perf_3m": None,
        "high_52w": None, "low_52w": None, "pos_52w": None, "volume": None, "open_interest": None,
        "delay_min": None, "price_time": None, "as_of": None, "session": None, "digits": DEFAULT_DIGITS,
        "status": LOST, "status_text": "Mất kết nối", "spark": None,
        "no_spark": NO_SPARK_TEXT if item.ticker.startswith(NO_SPARK) else None,
    }


def tv_row(item, quote, connected=True):
    """Dòng của mặt hàng TradingView. quote rỗng (mã không có trong phản hồi) -> mất kết nối. connected=False: lần gọi
    vừa rồi lỗi, quote là số của lần trước."""
    row = _base(item)
    price = _num(quote.get("price"))
    if price is None:
        row["status_text"] = "Mất kết nối" if not connected else "Nguồn không trả giá"
        return row
    high, low = _num(quote.get("high_52w")), _num(quote.get("low_52w"))
    price_time = _num(quote.get("price_time"))
    session = quote.get("session")
    delay = delay_minutes(quote.get("update_mode"))
    status, text = delay_status(delay) if connected else (LOST, "Mất kết nối")
    if connected and quote.get("volume") == 0 and _num(quote.get("open_interest")) is not None:
        # Hợp đồng không khớp lệnh nào trong phiên gần nhất (lúa mạch ASX 01/01/2027): giá là giá thanh toán cũ, dù nguồn chỉ
        # trễ 10 phút. Sàn nghỉ lễ thì TradingView vẫn trả khối lượng của phiên trước nên không lẫn với ngày nghỉ. Chỉ xét hợp
        # đồng tương lai (có OI): giá giao ngay CFD luôn có khối lượng 0 (TVC:GOLD, TVC:UKOIL) mà vẫn realtime.
        status, text = LATE, "Không khớp lệnh phiên gần nhất"
    row.update({
        "price": price, "change": _num(quote.get("change")), "change_pct": _num(quote.get("change_pct")),
        "perf_w": _num(quote.get("perf_w")), "perf_1m": _num(quote.get("perf_1m")), "perf_3m": _num(quote.get("perf_3m")),
        "high_52w": high, "low_52w": low, "pos_52w": position_52w(price, low, high),
        "volume": _num(quote.get("volume")), "open_interest": _num(quote.get("open_interest")),
        "delay_min": delay,
        # Unix mili giây (như quote.time của DNSE): giờ thị trường của giá đang hiện, đã trễ delay_min phút.
        "price_time": round(price_time * 1000) if price_time else None,
        "session": session if session in SESSIONS else None,
        "digits": price_digits(quote.get("pricescale")),
        "status": status, "status_text": text,
    })
    return row


def series_row(item, points):
    """Dòng của mặt hàng trong nước từ chuỗi giá theo ngày [{"time", "close"}] (tăng dần). Rỗng -> mất kết nối.
    Giá theo ngày/tuần luôn là chấm đỏ "trễ lâu", chữ ghi ngày của giá."""
    row = _base(item)
    if not points:
        return row
    last = points[-1]
    t, price = last["time"], last["close"]
    prev = points[-2]["close"] if len(points) > 1 else None
    year = [p["close"] for p in points if p["time"] >= t - 365 * DAY]
    high, low = max(year), min(year)
    row.update({
        "price": price, "change": round(price - prev, 6) if prev is not None else None, "change_pct": _pct(price, prev),
        "perf_w": _pct(price, _value_before(points, t - 7 * DAY)),
        "perf_1m": _pct(price, _value_before(points, t - 30 * DAY)),
        "perf_3m": _pct(price, _value_before(points, t - 91 * DAY)),
        "high_52w": high, "low_52w": low, "pos_52w": position_52w(price, low, high),
        "as_of": t, "digits": 0 if item.unit.startswith("đ/") else DEFAULT_DIGITS,
        "status": LATE, "status_text": f"Giá ngày {_day_text(t)}", "spark": _spark(points, t),
    })
    return row


def sjc_row(item, bar, points, connected=True):
    """Dòng vàng miếng SJC: giá bán ra đang niêm yết (bar) là số hiện hành; chuỗi Simplize (points) cho đồ thị, % và 52 tuần.
    Không có bar: dùng điểm cuối của chuỗi như giá trong nước khác."""
    if not bar or _num(bar.get("sell")) is None:
        row = series_row(item, points)
        if points:
            row["status_text"] = f"Mất kết nối SJC, {row['status_text'].lower()}"
        return row
    ms = _num(bar.get("time"))
    day = int(ms // 1000 + VN_OFFSET) // DAY * DAY if ms else None  # ngày theo giờ Việt Nam, như time của chuỗi
    merged = [p for p in points or [] if day is None or p["time"] < day]
    merged.append({"time": day if day is not None else (merged[-1]["time"] + DAY if merged else 0), "close": bar["sell"]})
    row = series_row(item, merged)
    if not connected:
        text = "Mất kết nối"
    else:
        text = f"SJC niêm yết {_vn_clock(ms)}" if ms else "SJC niêm yết"
    row.update({"price": bar["sell"], "price_time": ms, "as_of": None,
                "status": LIVE if connected else LOST, "status_text": text})
    return row


def _vn_clock(ms):
    """Unix mili giây -> '10:04 31/12' giờ Việt Nam."""
    return datetime.fromtimestamp(ms / 1000 + VN_OFFSET, timezone.utc).strftime("%H:%M %d/%m")


def _related(item, tickers, changes):
    # Mã không có trong bảng symbols (chưa nạp, hủy niêm yết) thì bỏ, không đoán sàn.
    return [{"symbol": s, "ticker": tickers[s], "role": role, "change_pct": changes.get(s)}
            for role in ("sells", "buys") for s in getattr(item, role) if s in tickers]


def _side(row):
    return {k: row[k] for k in ("key", "name", "unit", "price", "digits", "perf_1m", "status", "status_text")}


def compare_rows(rows, fx):
    """Bảng so giá thế giới (quy ra đồng) với Việt Nam. rows: {khóa mặt hàng: dòng}; fx: {"USD": tỷ giá, "CNY": ...}."""
    out = []
    for pair in COMPARE:
        vn, world = rows.get(pair.vn), rows.get(pair.world)
        if vn is None or world is None:
            continue
        rate = _num(fx.get(pair.currency))
        world_vnd = world["price"] * rate * pair.factor if world["price"] is not None and rate else None
        diff = vn["price"] - world_vnd if vn["price"] is not None and world_vnd is not None else None
        out.append({
            "key": pair.key, "name": pair.name, "unit": pair.unit, "note": pair.note,
            "vn": _side(vn), "world": {**_side(world), "price_vnd": round(world_vnd) if world_vnd is not None else None},
            "fx": rate, "fx_pair": f"{pair.currency}/VND",
            "diff": round(diff) if diff is not None else None, "diff_pct": _pct(vn["price"], world_vnd),
        })
    return out


def board(rows, related_tickers=None, changes=None):
    """Nhóm theo ngành: mỗi nhóm danh sách dòng (một mặt hàng có thể ở nhiều nhóm), gắn cổ phiếu liên quan."""
    tickers, changes = related_tickers or {}, changes or {}
    groups = []
    for key, name, sectors in GROUPS:
        items = []
        for it in ITEMS:
            if key in it.groups:
                items.append({**rows[it.key], "related": _related(it, tickers, changes), "main": it.groups[0] == key})
        groups.append({"key": key, "name": name, "sectors": sectors, "items": items})
    return groups


class CommodityService:
    """Gom giá của ba nguồn thành bảng trang Hàng hóa. Giá TradingView và SJC lấy mỗi lần hỏi (client giữ vài giây); chuỗi
    giá trong nước và nến đồ thị nhỏ ít đổi nên giữ lâu, hết hạn thì trả bản cũ và nạp lại ngầm (cache.Refresher). Nguồn lỗi
    thì các dòng của nó hiện số lần trước với chấm đỏ "Mất kết nối"."""

    def __init__(self, tv, simplize, sjc, spark_ttl=SPARK_TTL, domestic_ttl=DOMESTIC_TTL):
        self.tv, self.simplize, self.sjc = tv, simplize, sjc
        self.ttl = {"sparks": spark_ttl, "domestic": domestic_ttl}
        self._store = {}  # "sparks" | "domestic" -> (time.monotonic() lúc nạp, {mã: dữ liệu hoặc None})
        self._last = {}  # số lần gọi thành công gần nhất: "quotes", "sjc"
        self._lock = threading.Lock()
        self._refresh = Refresher("Hàng hóa")

    # ----- Giữ số liệu chậm -----
    def _keep(self, key, load, wait):
        """{mã: ...} của `key`. Còn hạn thì trả ngay; hết hạn thì trả bản cũ, nạp lại ngầm. Chưa có: wait=True thì nạp tại
        chỗ, wait=False thì nạp ngầm và trả None (trang hiện trước, đồ thị nhỏ đến sau)."""
        with self._lock:
            hit = self._store.get(key)
        if hit is not None and time.monotonic() - hit[0] < self.ttl[key]:
            return hit[1]

        def job():
            with self._lock:
                old = (self._store.get(key) or (0, {}))[1]
            got = load()
            # Mã lỗi lần này thì giữ số lần trước: đồ thị, giá theo ngày cũ vẫn đúng ngày của nó.
            merged = {t: v if v is not None else old.get(t) for t, v in got.items()}
            with self._lock:
                self._store[key] = (time.monotonic(), merged)

        if hit is None and wait:
            job()
        else:
            self._refresh.run(key, job)
        with self._lock:
            hit = self._store.get(key)
        return hit[1] if hit else None

    @staticmethod
    def _parallel(fetch, keys, workers, errors_of):
        """fetch(mã) cho từng mã, song song; mã lỗi -> None và ghi log."""

        def one(key):
            try:
                return key, fetch(key)
            except errors_of as exc:
                log.warning("Hàng hóa: không lấy được %s: %s", key, exc)
                return key, None

        if not keys:
            return {}
        with ThreadPoolExecutor(max_workers=max(1, min(workers, len(keys)))) as pool:
            return dict(pool.map(one, keys))

    def _load_domestic(self):
        return self._parallel(self.simplize.history, DOMESTIC, DOMESTIC_WORKERS, SimplizeError)

    def _load_sparks(self):
        def fetch(ticker):
            return [{"time": b["time"], "close": b["close"]} for b in self.tv.recent_daily(ticker, SPARK_BARS)]

        keys = tuple(t for t in TV_ITEMS if not t.startswith(NO_SPARK))
        return self._parallel(fetch, keys, SPARK_WORKERS, TradingViewError)

    def warm(self):
        """Nạp trước chuỗi trong nước và nến đồ thị nhỏ (run.py, luồng nền lúc khởi động)."""
        self._keep("domestic", self._load_domestic, wait=True)
        self._keep("sparks", self._load_sparks, wait=True)

    # ----- Bảng -----
    def snapshot(self, related_tickers=None, changes=None):
        """Dữ liệu cho /api/commodities. Mọi nguồn đều lỗi và chưa từng có số -> TradingViewError (502)."""
        errors = []
        tv_ok = True
        try:
            quotes = self.tv.futures(TICKERS)
            self._last["quotes"] = quotes
        except TradingViewError as exc:
            errors.append(f"TradingView: {exc}")
            quotes, tv_ok = self._last.get("quotes") or [], False
        sjc_ok = True
        try:
            bar = self.sjc.gold_bar()
            self._last["sjc"] = bar
        except SjcError as exc:
            errors.append(f"SJC: {exc}")
            bar, sjc_ok = self._last.get("sjc"), False
        domestic = self._keep("domestic", self._load_domestic, wait=True) or {}
        if DOMESTIC and not any(domestic.get(t) for t in DOMESTIC):
            errors.append("Simplize: không lấy được giá trong nước")
        sparks = self._keep("sparks", self._load_sparks, wait=False)

        by_ticker = {q.get("ticker"): q for q in quotes}
        rows = {}
        for it in ITEMS:
            if it.source == "tv":
                row = tv_row(it, by_ticker.get(it.ticker, {}), connected=tv_ok)
                pts = (sparks or {}).get(it.ticker)
                if pts:
                    row["spark"] = _spark(pts, pts[-1]["time"])
            elif it.source == "sjc":
                row = sjc_row(it, bar, domestic.get(it.ticker), connected=sjc_ok)
            else:
                row = series_row(it, domestic.get(it.ticker))
            rows[it.key] = row
        if not any(r["price"] is not None for r in rows.values()):
            raise TradingViewError("; ".join(errors) or "Không có giá hàng hóa nào")
        fx = {cur: _num(by_ticker.get(t, {}).get("price")) for cur, t in FX.items()}
        return {
            "groups": board(rows, related_tickers, changes),
            "count": len(ITEMS),
            "compare": compare_rows(rows, fx),
            "missing": [t for t in TV_ITEMS if tv_ok and t not in by_ticker],
            "errors": errors,
            "pending": sparks is None,  # đồ thị nhỏ đang nạp lần đầu: trang hỏi lại sau vài giây như mọi lần làm mới
        }
