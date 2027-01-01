"""Lãi suất và tỷ giá (trang /lai-suat, kiểu investing): danh sách theo mục, đồ thị đường lịch sử, thông tin cơ bản, thanh
khoản OMO, bảng lãi suất tiết kiệm các ngân hàng, tỷ giá với đồng Việt Nam và chỉ số DXY.

File này không gọi mạng. Nguồn (mỗi nguồn một file service):
- TradingView (``tradingview.py``): lợi suất TPCP VN, Mỹ, thế giới và lãi suất điều hành FED, ECB, BOJ, PBOC, NHNN (tái
  cấp vốn, số của Trading Economics), tỷ giá với VND, DXY. Số realtime qua ``QuoteStream`` (/api/rates/stream), lịch sử
  qua ``daily_history``.
- Dữ Liệu Kinh Tế (``dulieukinhte.py``, số gốc của NHNN, HNX, ngân hàng): lãi suất điều hành còn lại, OMO, liên ngân
  hàng 7 kỳ hạn, trúng thầu TPCP, cho vay bình quân. Cập nhật mỗi ngày (NHNN công bố liên ngân hàng của phiên trước).
- Stockbiz (``stockbiz.py``): lãi suất tiết kiệm từng ngân hàng, kèm ngày áp dụng.

Mục xếp theo đường đi của lãi suất: NHNN điều hành -> thị trường mở -> liên ngân hàng -> trái phiếu Chính phủ -> ngân
hàng thương mại -> Mỹ, thế giới. Tỷ giá là phần thứ hai của trang, tách khỏi các mục lãi suất (người dùng yêu cầu
29/12/2026). Phần Vĩ mô (MACRO_ITEMS, /api/rates/macro, người dùng yêu cầu 01/01/2027): lạm phát, tăng trưởng, thương mại,
việc làm của Việt Nam, Mỹ, Trung Quốc, số của Trading Economics qua TradingView, mỗi kỳ công bố một điểm.

Đơn vị: mức lãi suất là %/năm; mọi thay đổi và chênh lệch là điểm cơ bản (bp, 1 bp = 0,01 điểm %); khối lượng OMO là tỷ
đồng. Ngoại lệ: chỉ số DXY (kiểu "index") tính bằng điểm, tỷ giá (kiểu "fx") bằng đồng cho 1 đơn vị ngoại tệ, thay đổi cùng
đơn vị đó (xem ``unit`` trong KINDS, ``delta``). Thời gian là unix giây, 00:00 UTC của ngày (như nến ngày của app).
"""

import math
import re
import statistics
from collections import namedtuple
from datetime import datetime, timedelta, timezone

from .dulieukinhte import BASE_URL as DLKT_URL
from .dulieukinhte import TABLES as DLKT_TABLES

FX_GROUP = "ty-gia"  # mục có phần riêng trên trang (#ty-gia), không nằm trong "Các loại lãi suất" (rates.js, FX_GROUP)
# (khóa, tên mục, mô tả ngắn: lãi suất này là gì, vì sao nhà đầu tư cần xem)
GROUPS = (
    ("dieu-hanh", "Lãi suất điều hành NHNN",
     "Mức NHNN ấn định. Tái chiết khấu là sàn, cho vay qua đêm là trần của hành lang lãi suất liên ngân hàng."),
    ("omo", "Thị trường mở (OMO)",
     "NHNN mua giấy tờ có giá để bơm tiền cho ngân hàng; lãi suất trúng thầu là giá vốn ngắn hạn chính của hệ thống."),
    ("lien-ngan-hang", "Liên ngân hàng VND",
     "Lãi suất ngân hàng vay nhau, bình quân NHNN công bố mỗi ngày: thước đo thanh khoản, đi trước lãi suất huy động."),
    ("tpcp", "Trái phiếu Chính phủ Việt Nam",
     "Lợi suất thứ cấp (cập nhật trong phiên) và lãi suất trúng thầu sơ cấp (HNX): mặt bằng lãi suất dài hạn, phi rủi ro."),
    ("ngan-hang", "Ngân hàng thương mại",
     "Lãi suất cho vay bình quân ngân hàng tự công bố hằng tháng; lãi suất tiết kiệm từng ngân hàng ở bảng bên dưới."),
    ("my", "Mỹ", "Lãi suất FED, lợi suất trái phiếu Mỹ: ảnh hưởng tỷ giá USD/VND và dòng vốn ngoại."),
    ("the-gioi", "Thế giới", "Lãi suất điều hành và lợi suất 10 năm của các nền kinh tế lớn, khu vực."),
    (FX_GROUP, "Tỷ giá", "Tỷ giá với đồng Việt Nam trên thị trường quốc tế và chỉ số đô la DXY; khác giá mua, bán niêm yết ở ngân hàng."),
)

# Kiểu số liệu: step = vẽ bậc thang (mức giữ tới lần đổi sau); prev = so với gì (None: so với mức trước lần đổi gần
# nhất); digits = số lẻ khi hiện; live = có số realtime (QuoteStream); unit = đơn vị của mức: "%" (thay đổi tính bằng
# bp), "điểm" (chỉ số), "đồng" (tỷ giá); hai loại sau thay đổi tính bằng chính đơn vị đó. Giao diện vẽ mỗi tỷ giá, chỉ số ở
# khung riêng (USD/VND 26.000 và JPY/VND 160 chung một trục thì cả hai thành đường phẳng).
# market = giá thị trường TradingView: nến có mở/cao/thấp/đóng thật và có nến trong ngày (khung INTRADAY); loại khác chỉ có
# một số mỗi ngày (hoặc mỗi lần công bố) nên chỉ có khung ngày, tuần, tháng.
KINDS = {
    "bond": {"step": False, "prev": "Phiên trước", "digits": 3, "live": True, "unit": "%", "market": True},  # lợi suất
    "macro": {"step": True, "prev": None, "digits": 2, "live": True, "unit": "%", "market": False},  # ECONOMICS
    "policy": {"step": True, "prev": None, "digits": 2, "live": False, "unit": "%", "market": False},  # NHNN, OMO
    "daily": {"step": False, "prev": "Phiên trước", "digits": 2, "live": False, "unit": "%", "market": False},  # LNH
    "auction": {"step": False, "prev": "Phiên đấu thầu trước", "digits": 2, "live": False, "unit": "%", "market": False},
    "monthly": {"step": False, "prev": "Tháng trước", "digits": 2, "live": False, "unit": "%", "market": False},
    "index": {"step": False, "prev": "Phiên trước", "digits": 3, "live": True, "unit": "điểm", "market": True},  # DXY
    "fx": {"step": False, "prev": "Phiên trước", "digits": 0, "live": True, "unit": "đồng", "market": True},  # tỷ giá với VND
    # Chỉ tiêu vĩ mô (phần Vĩ mô): một điểm mỗi kỳ (tháng, quý, năm), không realtime. eco: % (lạm phát, tăng trưởng so cùng
    # kỳ; thay đổi vẫn tính bằng bp như lãi suất), eco_usd: tỷ USD, eco_jobs: nghìn việc làm, eco_pts: điểm (PMI).
    "eco": {"step": False, "prev": "Kỳ trước", "digits": 2, "live": False, "unit": "%", "market": False},
    "eco_usd": {"step": False, "prev": "Kỳ trước", "digits": 2, "live": False, "unit": "tỷ USD", "market": False},
    "eco_jobs": {"step": False, "prev": "Kỳ trước", "digits": 0, "live": False, "unit": "nghìn việc làm", "market": False},
    "eco_pts": {"step": False, "prev": "Kỳ trước", "digits": 1, "live": False, "unit": "điểm", "market": False},
}
# Khung nến trong ngày (số phút, như tham số resolution của TradingView) -> tên hiện. Khung tuần, tháng gộp ở trình duyệt từ
# nến ngày (TA.group của indicators/core.js, như biểu đồ cổ phiếu) nên API lịch sử chỉ nhận "D" và các khung này.
INTRADAY = {"15": "15 phút", "60": "1 giờ", "240": "4 giờ"}

# ticker: mã TradingView; table, sid: bảng (dulieukinhte.TABLES) và mã chuỗi của Dữ Liệu Kinh Tế; origin: ai công bố số gốc;
# band: độ rộng biên độ mục tiêu (điểm %) khi số công bố là cận trên; digits: số lẻ riêng của dòng (None: theo KINDS);
# scale: nhân số gốc với chừng này trước khi dùng (TradingView ghi USD, người -> tỷ USD, nghìn việc làm), None: giữ nguyên.
Item = namedtuple("Item", "key name group kind note band ticker table sid origin digits scale",
                  defaults=("", None, None, None, None, None, None, None))


def _tv(key, name, group, ticker, kind, note="", band=None, digits=None, scale=None):
    return Item(key, name, group, kind, note, band, ticker=ticker, digits=digits, scale=scale)


def _dk(key, name, group, table, sid, kind, origin, note=""):
    return Item(key, name, group, kind, note, table=table, sid=sid, origin=origin)


# Mã chuỗi Dữ Liệu Kinh Tế đối chiếu ngày 26/12/2026 (tên chuỗi ghi kèm để nhận ra khi họ đổi).
ITEMS = (
    # Lãi suất điều hành. Tái cấp vốn lấy TradingView (lịch sử từ 2000); còn lại NHNN qua Dữ Liệu Kinh Tế.
    _tv("vn-tai-cap-von", "Tái cấp vốn", "dieu-hanh", "ECONOMICS:VNINTR", "macro",
        "Lãi suất NHNN cho ngân hàng vay tái cấp vốn: lãi suất điều hành chính"),
    _dk("vn-tai-chiet-khau", "Tái chiết khấu", "dieu-hanh", "dieu-hanh", 34255, "policy", "NHNN",
        "Sàn của hành lang lãi suất liên ngân hàng"),
    _dk("vn-cho-vay-qua-dem", "Cho vay qua đêm liên NH", "dieu-hanh", "dieu-hanh", 66529, "policy", "NHNN",
        "Cho vay qua đêm trong thanh toán điện tử liên ngân hàng: trần của hành lang lãi suất"),
    _dk("vn-tran-huy-dong", "Trần huy động 1–dưới 6 tháng", "dieu-hanh", "dieu-hanh", 66524, "policy", "NHNN",
        "Lãi suất tiền gửi VND tối đa, kỳ hạn từ 1 tháng đến dưới 6 tháng (ngân hàng, chi nhánh nước ngoài)"),
    _dk("vn-tran-khong-ky-han", "Trần huy động dưới 1 tháng", "dieu-hanh", "dieu-hanh", 66523, "policy", "NHNN",
        "Lãi suất tiền gửi VND tối đa, không kỳ hạn và kỳ hạn dưới 1 tháng"),
    _dk("vn-tran-cho-vay-uu-tien", "Trần cho vay ưu tiên", "dieu-hanh", "dieu-hanh", 66527, "policy", "NHNN",
        "Lãi suất cho vay ngắn hạn VND tối đa với các lĩnh vực ưu tiên"),
    # OMO: lãi suất trúng thầu mua (bơm tiền), mỗi phiên có kỳ hạn đó một điểm.
    _dk("omo-7", "OMO 7 ngày", "omo", "omo", 53611, "policy", "NHNN", "Lãi suất trúng thầu mua giấy tờ có giá, 7 ngày"),
    _dk("omo-14", "OMO 14 ngày", "omo", "omo", 53612, "policy", "NHNN", "Lãi suất trúng thầu mua giấy tờ có giá, 14 ngày"),
    _dk("omo-28", "OMO 28 ngày", "omo", "omo", 53614, "policy", "NHNN", "Lãi suất trúng thầu mua giấy tờ có giá, 28 ngày"),
    _dk("omo-91", "OMO 91 ngày", "omo", "omo", 53619, "policy", "NHNN", "Lãi suất trúng thầu mua giấy tờ có giá, 91 ngày"),
    # Liên ngân hàng: bình quân NHNN công bố mỗi ngày (thay ECONOMICS:VNINBR của TradingView: số cuối 10/11/2026).
    _dk("lnh-qua-dem", "Liên NH qua đêm", "lien-ngan-hang", "dieu-hanh", 34248, "daily", "NHNN",
        "Lãi suất bình quân liên ngân hàng VND kỳ hạn qua đêm"),
    _dk("lnh-1-tuan", "Liên NH 1 tuần", "lien-ngan-hang", "dieu-hanh", 34249, "daily", "NHNN",
        "Lãi suất bình quân liên ngân hàng VND kỳ hạn 1 tuần"),
    _dk("lnh-2-tuan", "Liên NH 2 tuần", "lien-ngan-hang", "dieu-hanh", 34250, "daily", "NHNN",
        "Lãi suất bình quân liên ngân hàng VND kỳ hạn 2 tuần"),
    _dk("lnh-1-thang", "Liên NH 1 tháng", "lien-ngan-hang", "dieu-hanh", 34251, "daily", "NHNN",
        "Lãi suất bình quân liên ngân hàng VND kỳ hạn 1 tháng"),
    _dk("lnh-3-thang", "Liên NH 3 tháng", "lien-ngan-hang", "dieu-hanh", 34252, "daily", "NHNN",
        "Lãi suất bình quân liên ngân hàng VND kỳ hạn 3 tháng"),
    _dk("lnh-6-thang", "Liên NH 6 tháng", "lien-ngan-hang", "dieu-hanh", 34253, "daily", "NHNN",
        "Lãi suất bình quân liên ngân hàng VND kỳ hạn 6 tháng"),
    _dk("lnh-9-thang", "Liên NH 9 tháng", "lien-ngan-hang", "dieu-hanh", 34254, "daily", "NHNN",
        "Lãi suất bình quân liên ngân hàng VND kỳ hạn 9 tháng"),
    # Trái phiếu Chính phủ: thứ cấp realtime (TradingView), sơ cấp trúng thầu (HNX).
    _tv("vn-1y", "TPCP VN 1 năm", "tpcp", "TVC:VN01Y", "bond"),
    _tv("vn-2y", "TPCP VN 2 năm", "tpcp", "TVC:VN02Y", "bond"),
    _tv("vn-3y", "TPCP VN 3 năm", "tpcp", "TVC:VN03Y", "bond"),
    _tv("vn-5y", "TPCP VN 5 năm", "tpcp", "TVC:VN05Y", "bond"),
    _tv("vn-7y", "TPCP VN 7 năm", "tpcp", "TVC:VN07Y", "bond"),
    _tv("vn-10y", "TPCP VN 10 năm", "tpcp", "TVC:VN10Y", "bond"),
    _tv("vn-15y", "TPCP VN 15 năm", "tpcp", "TVC:VN15Y", "bond"),
    _tv("vn-20y", "TPCP VN 20 năm", "tpcp", "TVC:VN20Y", "bond"),
    _tv("vn-30y", "TPCP VN 30 năm", "tpcp", "TVC:VN30Y", "bond"),
    _dk("tpcp-tt-5y", "Trúng thầu TPCP 5 năm", "tpcp", "tpcp", 33440, "auction", "HNX",
        "Lãi suất trúng thầu TPCP kỳ hạn 5 năm (thị trường sơ cấp), mỗi phiên đấu thầu một điểm"),
    _dk("tpcp-tt-10y", "Trúng thầu TPCP 10 năm", "tpcp", "tpcp", 33438, "auction", "HNX",
        "Lãi suất trúng thầu TPCP kỳ hạn 10 năm (thị trường sơ cấp), mỗi phiên đấu thầu một điểm"),
    _dk("tpcp-tt-15y", "Trúng thầu TPCP 15 năm", "tpcp", "tpcp", 37375, "auction", "HNX",
        "Lãi suất trúng thầu TPCP kỳ hạn 15 năm (thị trường sơ cấp), mỗi phiên đấu thầu một điểm"),
    # Ngân hàng thương mại: từ 4/2024 mỗi ngân hàng tự công bố lãi suất cho vay bình quân hằng tháng.
    _dk("vcb-cho-vay", "Cho vay bình quân Vietcombank", "ngan-hang", "cho-vay", 66531, "monthly", "Vietcombank",
        "Bình quân toàn danh mục cho vay của Vietcombank, không phải lãi suất một khoản vay cụ thể"),
    # Mỹ. Trading Economics ghi lãi suất FED bằng cận trên của biên độ mục tiêu (biên độ rộng 0,25 điểm %).
    _tv("fed", "Lãi suất FED", "my", "ECONOMICS:USINTR", "macro", "Cận trên biên độ mục tiêu của FED", 0.25),
    _tv("us-3m", "TPCP Mỹ 3 tháng", "my", "TVC:US03MY", "bond"),
    _tv("us-2y", "TPCP Mỹ 2 năm", "my", "TVC:US02Y", "bond"),
    _tv("us-10y", "TPCP Mỹ 10 năm", "my", "TVC:US10Y", "bond"),
    _tv("us-30y", "TPCP Mỹ 30 năm", "my", "TVC:US30Y", "bond"),
    # Thế giới
    _tv("ecb", "Lãi suất ECB", "the-gioi", "ECONOMICS:EUINTR", "macro", "Lãi suất tái cấp vốn chính, khu vực đồng euro"),
    _tv("boj", "Lãi suất BOJ (Nhật)", "the-gioi", "ECONOMICS:JPINTR", "macro", "Lãi suất điều hành của Ngân hàng Nhật Bản"),
    _tv("pboc", "LPR 1 năm (Trung Quốc)", "the-gioi", "ECONOMICS:CNINTR", "macro", "Lãi suất cho vay cơ bản 1 năm"),
    _tv("cn-10y", "TPCP Trung Quốc 10 năm", "the-gioi", "TVC:CN10Y", "bond"),
    _tv("jp-10y", "TPCP Nhật 10 năm", "the-gioi", "TVC:JP10Y", "bond"),
    _tv("th-10y", "TPCP Thái Lan 10 năm", "the-gioi", "TVC:TH10Y", "bond"),
    _tv("id-10y", "TPCP Indonesia 10 năm", "the-gioi", "TVC:ID10Y", "bond"),
    # Tỷ giá (người dùng yêu cầu 29/12/2026): FX_IDC là nguồn ICE của TradingView, bốn cặp đều "streaming", có nến ngày và nến
    # trong ngày. Đo 11h10 29/12/2026: USD/VND 25.970 (từ 1997), EUR/VND 27.697 (từ 2002), JPY/VND 159,26 (từ 1997), CNY/VND
    # 3.889,8 (từ 2015). USD/VND mỗi ngày chỉ vài lần đổi số (bước 10 đồng). Đây là giá trên thị trường quốc tế, không phải giá
    # mua, bán của ngân hàng hay tỷ giá trung tâm NHNN.
    _tv("usd-vnd", "USD/VND", FX_GROUP, "FX_IDC:USDVND", "fx", "Đô la Mỹ: số đồng cho 1 USD, giá thị trường quốc tế (ICE)"),
    _tv("eur-vnd", "EUR/VND", FX_GROUP, "FX_IDC:EURVND", "fx", "Euro: số đồng cho 1 EUR, giá thị trường quốc tế (ICE)"),
    _tv("jpy-vnd", "JPY/VND", FX_GROUP, "FX_IDC:JPYVND", "fx", "Yên Nhật: số đồng cho 1 JPY, giá thị trường quốc tế (ICE)", digits=2),
    _tv("cny-vnd", "CNY/VND", FX_GROUP, "FX_IDC:CNYVND", "fx", "Nhân dân tệ: số đồng cho 1 CNY, giá thị trường quốc tế (ICE)", digits=1),
    # TVC:DXY đối chiếu 27/12/2026: 106,123 điểm, cập nhật streaming, lịch sử nến ngày từ 15/7/1987.
    _tv("dxy", "Chỉ số DXY", FX_GROUP, "TVC:DXY", "index",
        "Sức mạnh đồng đô la Mỹ so với rổ 6 đồng tiền lớn (EUR, JPY, GBP, CAD, SEK, CHF), tính bằng điểm"),
)

# Vĩ mô (phần #vi-mo): tách khỏi ITEMS nên không vào scanner, QuoteStream và danh sách "Các loại lãi suất"; vẫn mở được trên
# đồ thị (BY_KEY) và so sánh với lãi suất (cùng đơn vị % thì chung một khung). Mã đối chiếu ngày 01/01/2027 bằng
# daily_history: số cuối VNIRYY 3,14 (T11/2026), VNGDPYY 9,95 (Q3/2026), VNEXP 54,8 tỷ USD (T8/2026), VNGDG 30,48 (2025),
# USIRYY 3,7 (T11/2026), USPPIYY 5,7, USCCI 56,4 (T11/2026), CNBCOI 49,5 (T12/2026). Không có trên TradingView
# (symbol_error): PMI, tăng trưởng tín dụng, M2 mới của Việt Nam (VNMPMI, VNLOANS; VNM2 dừng ở 2024), PCE của Mỹ.
#
# (khóa, tên mục, hậu tố nước): tên chỉ tiêu có hậu tố để chú thích đồ thị, menu so sánh không lẫn CPI Việt Nam với CPI Mỹ;
# bảng Vĩ mô đã chia theo nước nên hiện tên ngắn (label, bỏ hậu tố).
MACRO_GROUPS = (("vi-mo-vn", "Việt Nam", "VN"), ("vi-mo-my", "Mỹ", "Mỹ"), ("vi-mo-cn", "Trung Quốc", "Trung Quốc"))
USD_BN = 1e-9  # TradingView ghi USD -> tỷ USD
MACRO_ITEMS = (
    _tv("vn-cpi", "Lạm phát CPI VN", "vi-mo-vn", "ECONOMICS:VNIRYY", "eco", "Chỉ số giá tiêu dùng so với cùng kỳ năm trước"),
    _tv("vn-cpi-core", "Lạm phát cơ bản VN", "vi-mo-vn", "ECONOMICS:VNCIR", "eco",
        "CPI bỏ lương thực, thực phẩm tươi sống, năng lượng, mặt hàng Nhà nước quản lý giá; so với cùng kỳ"),
    _tv("vn-gdp", "Tăng trưởng GDP VN", "vi-mo-vn", "ECONOMICS:VNGDPYY", "eco", "GDP thực của quý so với cùng kỳ năm trước"),
    _tv("vn-iip", "Sản xuất công nghiệp VN", "vi-mo-vn", "ECONOMICS:VNIPYY", "eco", "Chỉ số sản xuất công nghiệp (IIP) so với cùng kỳ"),
    _tv("vn-retail", "Bán lẻ hàng hóa, dịch vụ VN", "vi-mo-vn", "ECONOMICS:VNRSYY", "eco", "Tổng mức bán lẻ so với cùng kỳ"),
    _tv("vn-export", "Xuất khẩu VN", "vi-mo-vn", "ECONOMICS:VNEXP", "eco_usd", "Kim ngạch xuất khẩu hàng hóa của tháng", scale=USD_BN),
    _tv("vn-import", "Nhập khẩu VN", "vi-mo-vn", "ECONOMICS:VNIMP", "eco_usd", "Kim ngạch nhập khẩu hàng hóa của tháng", scale=USD_BN),
    _tv("vn-trade", "Cán cân thương mại VN", "vi-mo-vn", "ECONOMICS:VNBOT", "eco_usd",
        "Xuất khẩu trừ nhập khẩu hàng hóa của tháng; dương là xuất siêu", scale=USD_BN),
    _tv("vn-fdi", "FDI giải ngân lũy kế năm VN", "vi-mo-vn", "ECONOMICS:VNFDI", "eco_usd",
        "Vốn FDI thực hiện cộng dồn từ đầu năm tới tháng đó (về 0 mỗi tháng 1)", scale=USD_BN),
    _tv("vn-reserves", "Dự trữ ngoại hối VN", "vi-mo-vn", "ECONOMICS:VNFER", "eco_usd", "Dự trữ ngoại hối của NHNN", scale=USD_BN),
    _tv("vn-current", "Cán cân vãng lai VN", "vi-mo-vn", "ECONOMICS:VNCA", "eco_usd",
        "Cán cân tài khoản vãng lai của quý; dương là thặng dư", scale=USD_BN),
    _tv("vn-debt", "Nợ công/GDP VN", "vi-mo-vn", "ECONOMICS:VNGDG", "eco", "Nợ Chính phủ so với GDP, số cả năm"),
    _tv("vn-unemp", "Thất nghiệp VN", "vi-mo-vn", "ECONOMICS:VNUR", "eco", "Tỷ lệ thất nghiệp, số cả năm"),
    _tv("us-cpi", "Lạm phát CPI Mỹ", "vi-mo-my", "ECONOMICS:USIRYY", "eco", "CPI Mỹ so với cùng kỳ năm trước", digits=1),
    _tv("us-cpi-core", "Lạm phát lõi Mỹ", "vi-mo-my", "ECONOMICS:USCIR", "eco", "CPI bỏ thực phẩm và năng lượng, so với cùng kỳ", digits=1),
    _tv("us-ppi", "Giá sản xuất PPI Mỹ", "vi-mo-my", "ECONOMICS:USPPIYY", "eco",
        "Chỉ số giá sản xuất so với cùng kỳ: thường đi trước CPI", digits=1),
    _tv("us-unemp", "Thất nghiệp Mỹ", "vi-mo-my", "ECONOMICS:USUR", "eco", "Tỷ lệ thất nghiệp của Mỹ", digits=1),
    _tv("us-nfp", "Việc làm phi nông nghiệp Mỹ", "vi-mo-my", "ECONOMICS:USNFP", "eco_jobs",
        "Số việc làm phi nông nghiệp tăng thêm trong tháng (Nonfarm Payrolls)", scale=1e-3),
    _tv("us-gdp", "Tăng trưởng GDP Mỹ", "vi-mo-my", "ECONOMICS:USGDPQQ", "eco",
        "GDP thực của quý so với quý trước, đã quy ra năm", digits=1),
    _tv("us-pmi", "PMI sản xuất ISM Mỹ", "vi-mo-my", "ECONOMICS:USBCOI", "eco_pts", "Trên 50 điểm là khu vực sản xuất mở rộng"),
    _tv("us-sentiment", "Niềm tin tiêu dùng Mỹ", "vi-mo-my", "ECONOMICS:USCCI", "eco_pts",
        "Chỉ số tâm lý người tiêu dùng của Đại học Michigan"),
    _tv("cn-cpi", "Lạm phát CPI Trung Quốc", "vi-mo-cn", "ECONOMICS:CNIRYY", "eco", "CPI Trung Quốc so với cùng kỳ năm trước", digits=1),
    _tv("cn-gdp", "Tăng trưởng GDP Trung Quốc", "vi-mo-cn", "ECONOMICS:CNGDPYY", "eco", "GDP thực của quý so với cùng kỳ", digits=1),
    _tv("cn-pmi", "PMI sản xuất Trung Quốc", "vi-mo-cn", "ECONOMICS:CNBCOI", "eco_pts",
        "PMI sản xuất của Cục Thống kê Trung Quốc; trên 50 điểm là mở rộng"),
)
MACRO_TICKERS = tuple(it.ticker for it in MACRO_ITEMS)
# Kỳ của chỉ tiêu theo khoảng cách ngày giữa các lần công bố (trung vị của MACRO_GAPS khoảng cuối): tới 45 ngày là tháng,
# tới 135 ngày là quý, xa hơn là năm.
MACRO_GAPS = 6
FREQ_LIMITS = (("M", 45), ("Q", 135))
MACRO_SPARK = {"M": 24, "Q": 12, "Y": 10}  # số kỳ gần nhất của đường nhỏ trong bảng: 2 năm, 3 năm, 10 năm
YEAR_AGO_DAYS = 20  # điểm "cùng kỳ năm trước" phải cách đúng một năm trong chừng này ngày (tháng 28–31 ngày, năm nhuận)

BY_KEY = {it.key: it for it in ITEMS + MACRO_ITEMS}
TICKERS = tuple(it.ticker for it in ITEMS if it.ticker)  # mã TradingView: scanner, QuoteStream (không gồm vĩ mô)
TABLES_USED = tuple(dict.fromkeys(it.table for it in ITEMS if it.table))  # bảng Dữ Liệu Kinh Tế cần cho danh sách

# Mở trang lần đầu: lãi suất điều hành VN so với FED (ví dụ người dùng nêu ngày 26/12/2026).
DEFAULT_MAIN = "vn-tai-cap-von"
DEFAULT_COMPARE = ("fed",)
MAX_COMPARE = 3  # tối đa 3 đường so sánh (4 đường cả thảy): 4 màu đầu của bảng màu đã chạy kiểm tra mù màu

DAY = 86400
WINDOWS = {"m1_bp": 30, "y1_bp": 365}  # thay đổi trong 1 tháng, 1 năm: số ngày lùi lại tính từ điểm cuối

# Dự phòng khi luồng realtime (/api/rates/stream) lỗi: danh sách tự làm mới mỗi chừng này giây khi tab đang hiện.
# TradingViewClient giữ kết quả scanner CACHE_TTL giây.
REFRESH_SECONDS = 60
# Số NHNN, HNX, tiết kiệm không có nguồn realtime (NHNN công bố một lần mỗi ngày, giờ không cố định): trang hỏi lại mỗi
# chừng này giây kể cả khi realtime chạy, server giữ 5–15 phút (dulieukinhte.CACHE_TTL, stockbiz.CACHE_TTL,
# cafef.CACHE_TTL), nên số mới hiện chậm nhất khoảng 10–20 phút sau khi nguồn đăng.
SLOW_REFRESH_SECONDS = 300

DLKT_NAME = "Dữ Liệu Kinh Tế"
STOCKBIZ = {"name": "Stockbiz (số liệu FireAnt)", "url": "https://stockbiz.vn/lai-suat"}
# Nguồn dự phòng khi Stockbiz lỗi (services/cafef.py): chỉ có lãi suất tại quầy, không có ngày áp dụng từng ngân hàng.
CAFEF = {"name": "CafeF", "url": "https://cafef.vn/du-lieu/lai-suat-ngan-hang.chn"}
# Đường cong lãi suất (/api/rates/curve/<kind>): kỳ hạn theo thứ tự ngắn -> dài, nhãn trên trục ngang.
CURVES = {
    "tpcp": {"name": "Lợi suất TPCP Việt Nam", "tenors": (
        ("vn-1y", "1 năm"), ("vn-2y", "2 năm"), ("vn-3y", "3 năm"), ("vn-5y", "5 năm"), ("vn-7y", "7 năm"),
        ("vn-10y", "10 năm"), ("vn-15y", "15 năm"), ("vn-20y", "20 năm"), ("vn-30y", "30 năm"))},
    "lnh": {"name": "Lãi suất liên ngân hàng VND", "tenors": (
        ("lnh-qua-dem", "Qua đêm"), ("lnh-1-tuan", "1 tuần"), ("lnh-2-tuan", "2 tuần"), ("lnh-1-thang", "1 tháng"),
        ("lnh-3-thang", "3 tháng"), ("lnh-6-thang", "6 tháng"), ("lnh-9-thang", "9 tháng"))},
}
# Các mốc so sánh của đường cong: (mã, nhãn, số ngày lùi từ ngày mới nhất). Liên ngân hàng mới có lịch sử từ 25/11/2026
# (trang công khai của Dữ Liệu Kinh Tế chỉ có ~31 kỳ, kho tự lưu dài dần) nên mốc 1 năm trước chưa có số.
CURVE_SNAPSHOTS = (("w1", "1 tuần trước", 7), ("m1", "1 tháng trước", 30), ("y1", "1 năm trước", 365))

# Lãi suất bình quân từng ngân hàng tính từ báo cáo tài chính quý (services/bankreports.py, thử nghiệm theo lựa chọn của
# người dùng ngày 26/12/2026).
BANK_REPORTS = {"name": "Vietnam Bank Reports", "url": "https://vietnam-bank-dashboard.nguyen-thaison87.chatgpt.site/"}
# Công thức theo SPECS của trang (đối chiếu 26/12/2026), số mục là "no" trong items của window.RAW:
#   lợi suất tài sản sinh lời (CI) = thu nhập lãi (2) x 4 / tài sản sinh lời bình quân
#   chi phí vốn (CE)               = chi phí lãi (3) x 4 / nguồn huy động bình quân
#   NIM                            = thu nhập lãi ròng (1) x 4 / tài sản sinh lời bình quân
# Tài sản sinh lời: tiền gửi NHNN (40), gửi và cho vay TCTD (42), cho vay khách hàng (46), chứng khoán kinh doanh (59),
# chứng khoán đầu tư (62), phái sinh và tài sản tài chính khác (66). Nguồn huy động: nợ Chính phủ, NHNN (92), tiền gửi và
# vay TCTD (95), tiền gửi khách hàng (98), phái sinh và nợ tài chính khác (99), vốn tài trợ ủy thác (100), giấy tờ có giá
# (101), nợ khác (108). Đối chiếu Q3/2026: Vietcombank CI 6,15%, CE 3,25%, NIM 3,13%.
BR_INCOME, BR_EXPENSE, BR_NET = 2, 3, 1
BR_EARNING = (40, 42, 46, 59, 62, 66)
BR_FUNDING = (92, 95, 98, 99, 100, 101, 108)
BR_TOI = 14            # tổng thu nhập kinh doanh: ngân hàng đã có báo cáo của quý
BR_MIN_BANKS = 20      # quý mới nhất phải có chừng này ngân hàng báo cáo (như trang gốc) mới dùng
BR_STATE_GROUP = "1."  # nhóm NHTM Nhà nước (grp bắt đầu bằng "1.")

# OMO (bảng "omo" của Dữ Liệu Kinh Tế), đối chiếu 26/12/2026. Khối lượng: tỷ đồng.
OMO_SERIES = {
    "net": 53630,  # Bơm/hút ròng của NHNN (OMO ròng + tín phiếu ròng); dương là bơm
    "injected": 27690,  # Tổng trúng thầu — Mua (bơm)
    "matured": 53583,  # Tổng đáo hạn (Mua): tiền ngân hàng trả lại NHNN
    "omo_outstanding": 53602,  # Tổng OMO đang lưu hành
    "bills_outstanding": 53609,  # Tổng tín phiếu đang lưu hành (NHNN hút tiền)
}
OMO_RATE_PARENT = 53610  # Lãi suất trúng thầu — Mua (OMO): các chuỗi con "- Kỳ hạn 7"...
OMO_SESSIONS = 60  # số phiên gần nhất gửi giao diện (lịch sử lưu dần nên có thể nhiều hơn 31)
OMO_SUMS = (5, 20)  # cộng dồn bơm/hút ròng 5 và 20 phiên gần nhất

# Mã ngân hàng của Stockbiz cho nhóm Big4 (đối chiếu 26/12/2026): Vietcombank, BIDV, VietinBank, Agribank.
BIG4 = ("VCB", "BID", "CTG", "AGRIBANK")


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def to_bp(diff):
    """Điểm % -> bp, 1 số lẻ: 0,25 -> 25,0. None giữ None; −0,0 thành 0,0 (giao diện không hiện "-0")."""
    diff = _num(diff)
    return None if diff is None else round(diff * 100, 1) + 0.0


def digits_of(item):
    return KINDS[item.kind]["digits"] if item.digits is None else item.digits


def delta(item, diff):
    """Thay đổi theo đơn vị của item: lãi suất (unit "%") -> bp như ``to_bp``; chỉ số (điểm), tỷ giá (đồng) -> giữ nguyên, 3
    số lẻ.

    Các trường change_bp, m1_bp, y1_bp mang giá trị này; giao diện đọc ``unit`` để ghi đơn vị."""
    if KINDS[item.kind]["unit"] == "%":
        return to_bp(diff)
    diff = _num(diff)
    return None if diff is None else round(diff, 3) + 0.0


def check_resolution(item, resolution):
    """Khung của /api/rates/history: "D" hoặc một khóa của INTRADAY; khung trong ngày chỉ có với giá thị trường
    (KINDS market). Sai -> ValueError (400)."""
    if resolution == "D":
        return resolution
    if resolution not in INTRADAY:
        raise ValueError(f"Khung phải là D hoặc một trong: {', '.join(INTRADAY)} (tuần, tháng gộp từ nến ngày)")
    if not KINDS[item.kind]["market"]:
        raise ValueError(f"{item.name} chỉ có số theo ngày, không có nến {INTRADAY[resolution]}")
    return resolution


def get(key):
    """Item theo khóa; khóa lạ -> ValueError (app đổi thành 400)."""
    item = BY_KEY.get(key)
    if item is None:
        raise ValueError(f"Không có loại lãi suất {key!r}")
    return item


def source_of(item):
    """Nguồn hiện ở ô thông tin: {"name", "url"}. Số qua Dữ Liệu Kinh Tế phải ghi nguồn kèm liên kết (CC BY 4.0)."""
    if item.table:
        return {"name": f"{item.origin} qua {DLKT_NAME}", "url": DLKT_URL + DLKT_TABLES[item.table]}
    name = "Trading Economics qua TradingView" if item.ticker.startswith("ECONOMICS:") else "TradingView"
    return {"name": name, "url": "https://www.tradingview.com/chart/?symbol=" + item.ticker}


def dlkt_points(item, tables):
    """Điểm [{time, value}] của một item Dữ Liệu Kinh Tế trong các bảng đã đọc; bảng lỗi hoặc thiếu chuỗi -> None."""
    series = (tables.get(item.table) or {}).get(item.sid)
    return series["points"] if series else None


# ---------- Danh sách ----------
def _row(item, value, change_bp, as_of=None):
    kind = KINDS[item.kind]
    return {
        "key": item.key,
        "name": item.name,
        "ticker": item.ticker,
        "kind": item.kind,
        "step": kind["step"],
        "live": kind["live"],
        "value": _num(value),
        "digits": digits_of(item),
        "unit": kind["unit"],
        "market": kind["market"],  # có nến trong ngày, nến mở/cao/thấp/đóng thật
        "change_bp": change_bp,  # so với phiên/kỳ trước (số công bố: so với kỳ công bố trước); chỉ số: điểm, tỷ giá: đồng
        "as_of": as_of,  # ngày của số (số realtime: None, giờ đi theo luồng)
    }


def board(quotes, tables):
    """Danh sách theo mục. quotes: dòng của ``TradingViewClient.rates``; tables: {bảng: chuỗi} của ``DlktClient.tables``.

    Mã không có số vẫn có dòng (value None) và nằm trong `missing`.
    """
    by_ticker = {q.get("ticker"): q for q in quotes}
    rows = {}
    for it in ITEMS:
        if it.ticker:
            q = by_ticker.get(it.ticker, {})
            rows[it.key] = _row(it, q.get("price"), delta(it, q.get("change")))
        else:
            pts = dlkt_points(it, tables) or []
            last = pts[-1] if pts else {}
            prev = pts[-2]["value"] if len(pts) > 1 else None
            change = delta(it, last["value"] - prev) if last and prev is not None else None
            rows[it.key] = _row(it, last.get("value"), change, last.get("time"))
    groups = [
        {"key": key, "name": name, "desc": desc, "items": [rows[it.key] for it in ITEMS if it.group == key]}
        for key, name, desc in GROUPS
    ]
    return {
        "groups": groups,
        "missing": [it.key for it in ITEMS if rows[it.key]["value"] is None],
        "default": {"main": DEFAULT_MAIN, "compare": list(DEFAULT_COMPARE)},
        "max_compare": MAX_COMPARE,
        "macro": macro({})["groups"],  # tên, đơn vị các chỉ tiêu vĩ mô (chưa có số): mở được từ URL, menu so sánh
    }


def live_row(item, quote):
    """Dòng danh sách từ báo giá realtime (``QuoteStream.quote``): cùng khóa giá trị với dòng của ``board``, thêm time
    (unix giây của số cuối, số vĩ mô là None) và session."""
    return {
        "key": item.key,
        "value": _num(quote.get("price")),
        "change_bp": delta(item, quote.get("change")),
        "time": _num(quote.get("time")),
        "session": quote.get("session"),
    }


# ---------- Lịch sử và thông tin cơ bản ----------
def bars_of(points):
    """Điểm Dữ Liệu Kinh Tế [{time, value}] -> nến ngày (mở = cao = thấp = đóng) để dùng chung stats, history."""
    return [{"time": p["time"], "open": p["value"], "high": p["value"], "low": p["value"], "close": p["value"]}
            for p in points if _num(p.get("value")) is not None]


def value_at(points, t):
    """Mức đang có hiệu lực tại thời điểm t: điểm cuối cùng có time <= t (đúng cho cả dạng bậc thang). Không có -> None."""
    lo, hi = 0, len(points)
    while lo < hi:
        mid = (lo + hi) // 2
        if points[mid]["time"] <= t:
            lo = mid + 1
        else:
            hi = mid
    return points[lo - 1]["close"] if lo else None


def last_change(points):
    """Lần đổi mức gần nhất: {"time", "prev", "bp"}; chưa từng đổi -> None. Dùng cho số công bố theo kỳ."""
    for i in range(len(points) - 1, 0, -1):
        prev, cur = points[i - 1]["close"], points[i]["close"]
        if cur != prev:
            return {"time": points[i]["time"], "prev": prev, "bp": to_bp(cur - prev)}
    return None


def stats(item, points, updated_at=None):
    """Thông tin cơ bản của một loại lãi suất từ nến ngày. Không có nến -> None.

    Chung: value, as_of (ngày của điểm cuối), first (ngày của điểm đầu: dữ liệu có từ đâu), updated_at (unix giây của số
    cuối khi điểm cuối là số realtime, không thì None), high_52w, low_52w, m1_bp, y1_bp (so với mức đang có 30, 365 ngày
    trước điểm cuối; không đủ dữ liệu thì None). Không bậc thang: prev (điểm trước), change_bp; giá thị trường TradingView
    thêm day_low, day_high. Các trường *_bp là bp với lãi suất, điểm với chỉ số, đồng với tỷ giá (``delta``). Bậc thang: prev
    (mức trước lần đổi gần nhất), change_bp, changed_at (ngày đổi; không đổi trong dữ liệu đang có thì None). band_low: cận dưới biên độ (lãi suất FED).
    """
    if not points:
        return None
    step = KINDS[item.kind]["step"]
    last = points[-1]
    value, t = last["close"], last["time"]
    start = t - 365 * DAY
    year = [p["close"] for p in points if p["time"] > start]
    if step:
        before = value_at(points, start)  # bậc thang: mức đang có hiệu lực ở đầu 52 tuần cũng tính
        if before is not None:
            year.append(before)
    out = {
        "value": value,
        "as_of": t,
        "first": points[0]["time"],
        "updated_at": _num(updated_at),
        "high_52w": max(year),
        "low_52w": min(year),
        "band_low": round(value - item.band, 4) if item.band else None,
    }
    for key, days in WINDOWS.items():
        past = value_at(points, t - days * DAY)
        out[key] = delta(item, value - past) if past is not None else None
    if not step:
        prev = points[-2]["close"] if len(points) > 1 else None
        out.update(prev=prev, change_bp=delta(item, value - prev) if prev is not None else None)
        if KINDS[item.kind]["market"]:  # nến TradingView có thấp, cao trong phiên
            out.update(day_low=last["low"], day_high=last["high"])
    else:
        lc = last_change(points)
        out.update(prev=lc and lc["prev"], change_bp=lc and lc["bp"], changed_at=lc and lc["time"])
    return out


def merge_live(bars, bar):
    """Ghép nến ngày đang chạy (``QuoteStream.quote()["bar"]``) vào nến lịch sử. Trả (nến, có dùng nến đang chạy không).

    Cùng ngày với nến cuối thì thay (lịch sử giữ trong bộ nhớ vài phút, báo giá mới hơn), ngày mới thì nối thêm (phiên mới
    mở, số vĩ mô vừa công bố), cũ hơn thì bỏ qua.
    """
    if not bar or _num(bar.get("close")) is None:
        return bars, False
    if bars and bar["time"] < bars[-1]["time"]:
        return bars, False
    if bars and bar["time"] == bars[-1]["time"]:
        return bars[:-1] + [bar], True
    return bars + [bar], True


def _points(bars, market):
    """Nến -> điểm của đồ thị {time, value (= đóng)}; giá thị trường thêm open, high, low để vẽ nến."""
    if not market:
        return [{"time": b["time"], "value": b["close"]} for b in bars]
    return [{"time": b["time"], "value": b["close"], "open": b["open"], "high": b["high"], "low": b["low"]} for b in bars]


def scaled(item, bars):
    """Nến theo đơn vị hiện (Item.scale: USD -> tỷ USD...); item không có scale thì trả nguyên danh sách."""
    if not item.scale:
        return bars
    # Làm tròn 6 số lẻ: 53,095 x 1e-9 ra 53,095000000000006 (sai số dấu phẩy động).
    return [{**b, **{k: round(b[k] * item.scale, 6) for k in ("open", "high", "low", "close") if _num(b.get(k)) is not None}}
            for b in bars]


def _utc(t):
    """unix giây -> datetime UTC; chạy cả với t âm (chuỗi của Mỹ có từ trước 1970, Windows không đổi được t âm)."""
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=t)


def freq_of(points):
    """Kỳ công bố của chuỗi: "M" (tháng), "Q" (quý), "Y" (năm); chưa đủ hai điểm thì None."""
    times = [p["time"] for p in points[-(MACRO_GAPS + 1):]]
    if len(times) < 2:
        return None
    gap = statistics.median(b - a for a, b in zip(times, times[1:])) / DAY
    return next((f for f, limit in FREQ_LIMITS if gap <= limit), "Y")


def period_label(t, freq):
    """Nhãn kỳ của một điểm (time là ngày cuối kỳ): T11/2026, Q3/2026, 2025; không rõ kỳ thì ngày dd/mm/yyyy."""
    if t is None:
        return None
    d = _utc(t)
    if freq == "M":
        return f"T{d.month}/{d.year}"
    if freq == "Q":
        return f"Q{(d.month - 1) // 3 + 1}/{d.year}"
    if freq == "Y":
        return str(d.year)
    return d.strftime("%d/%m/%Y")


def _year_ago(points, t):
    """Điểm cách t đúng một năm (sai số YEAR_AGO_DAYS ngày), gần nhất; không có -> None."""
    target = t - 365 * DAY
    near = [p for p in points if abs(p["time"] - target) <= YEAR_AGO_DAYS * DAY]
    return min(near, key=lambda p: abs(p["time"] - target)) if near else None


def macro(bars_by_key):
    """Bảng Vĩ mô (/api/rates/macro): groups [{key, name, items}] theo MACRO_GROUPS.

    ``bars_by_key``: {key: nến ngày của ``economics_histories``, None khi lỗi}; khóa thiếu coi như chưa có số. Mỗi dòng:
    key, name (có hậu tố nước), label (tên ngắn trong bảng), note, ticker, kind, unit, digits, step, live, market (như
    dòng của ``board``), value, as_of (ngày cuối kỳ),
    freq (M/Q/Y), period ("T11/2026"), prev + prev_period (kỳ trước), year_ago + year_ago_period (cùng kỳ năm trước;
    chuỗi theo năm thì None vì trùng kỳ trước), change_bp (so với kỳ trước, theo ``delta``), spark (MACRO_SPARK kỳ gần
    nhất). Số đã nhân Item.scale. `missing`: khóa không có số.
    """
    rows = {}
    suffix = {key: " " + suf for key, _, suf in MACRO_GROUPS}
    for it in MACRO_ITEMS:
        points = [b for b in scaled(it, bars_by_key.get(it.key) or []) if _num(b.get("close")) is not None]
        last = points[-1] if points else None
        prev = points[-2] if len(points) > 1 else None
        freq = freq_of(points)
        ago = _year_ago(points, last["time"]) if last and freq in ("M", "Q") else None
        row = _row(it, last and last["close"], delta(it, last["close"] - prev["close"]) if prev else None,
                   last and last["time"])
        row.update(
            label=it.name.removesuffix(suffix[it.group]), note=it.note, group=it.group, freq=freq, period=period_label(last and last["time"], freq),
            prev=prev and prev["close"], prev_period=period_label(prev and prev["time"], freq),
            year_ago=ago and ago["close"], year_ago_period=period_label(ago and ago["time"], freq),
            spark=[round(p["close"], 4) for p in points[-MACRO_SPARK.get(freq, 12):]],
        )
        rows[it.key] = row
    return {
        "groups": [{"key": key, "name": name, "items": [rows[it.key] for it in MACRO_ITEMS if it.group == key]}
                   for key, name, _ in MACRO_GROUPS],
        "missing": [k for k, r in rows.items() if r["value"] is None],
        "source": {"name": "Trading Economics qua TradingView", "url": "https://www.tradingview.com/markets/world-economy/"},
    }


def history(item, bars, quote=None, resolution="D", intraday=None):
    """Dữ liệu cho đồ thị và ô thông tin: points [{time, value}] tăng dần, step (vẽ bậc thang), stats.

    bars: nến ngày (``daily_history`` hoặc ``bars_of``). quote: báo giá realtime (``QuoteStream.quote``) nếu có.
    Giá thị trường (KINDS market) thêm open, high, low ở mỗi điểm. resolution khác "D" (khóa của INTRADAY): points là
    ``intraday`` (nến trong ngày, time = unix giây UTC lúc mở nến, chưa cộng múi giờ); stats vẫn tính từ nến ngày.
    Chỉ tiêu vĩ mô: số đã nhân Item.scale, thêm freq và period (kỳ của điểm cuối, ví dụ "T11/2026").
    """
    bars, live = merge_live(scaled(item, bars), quote and quote.get("bar"))
    points = [b for b in bars if _num(b.get("close")) is not None]
    kind = KINDS[item.kind]
    shown = points if resolution == "D" else [b for b in intraday or [] if _num(b.get("close")) is not None]
    return {
        "key": item.key,
        "name": item.name,
        "ticker": item.ticker,
        "kind": item.kind,
        "note": item.note,
        "source": source_of(item),
        "digits": digits_of(item),
        "unit": kind["unit"],
        "market": kind["market"],
        "resolution": resolution,
        "step": kind["step"],
        "live": kind["live"],
        "prev_label": kind["prev"],
        "points": _points(shown, kind["market"]),
        "stats": stats(item, points, updated_at=quote.get("time") if live else None),
        **({"freq": freq_of(points), "period": period_label(points[-1]["time"], freq_of(points)) if points else None}
           if item.kind.startswith("eco") else {}),
    }


def line(item, bars, quote):
    """Sự kiện ``line`` của /api/rates/stream: nến ngày cuối {time, value; giá thị trường thêm open, high, low} và thông
    tin cơ bản sau khi ghép số realtime. Trình duyệt thay điểm cuối (cùng ngày) hoặc nối thêm (ngày mới)."""
    h = history(item, bars, quote)
    return {"key": item.key, "point": h["points"][-1] if h["points"] else None, "stats": h["stats"]}


# ---------- Thanh khoản OMO ----------
def _values(series, sid):
    s = series.get(sid)
    return {p["time"]: p["value"] for p in s["points"]} if s else {}


def omo(series):
    """Tóm tắt thị trường mở từ bảng "omo" của Dữ Liệu Kinh Tế. Khối lượng: tỷ đồng; lãi suất: %/năm.

    sessions: [{time, net, injected, matured}] OMO_SESSIONS phiên gần nhất (net dương là bơm ròng); sums: {"5": ..,
    "20": ..} cộng dồn bơm/hút ròng; outstanding: {time, omo, bills} (đang lưu hành); rates: [{tenor (ngày), value,
    time}] lãi suất trúng thầu phiên gần nhất của mỗi kỳ hạn, tăng theo kỳ hạn.
    """
    vals = {k: _values(series, sid) for k, sid in OMO_SERIES.items()}
    times = sorted(vals["net"])[-OMO_SESSIONS:]
    sessions = [{"time": t, "net": vals["net"][t], "injected": vals["injected"].get(t),
                 "matured": vals["matured"].get(t)} for t in times]
    nets = [s["net"] for s in sessions]
    sums = {str(n): round(sum(nets[-n:]), 2) if len(nets) >= n else None for n in OMO_SUMS}
    out_time = max(vals["omo_outstanding"], default=None)
    rates = []
    for s in series.values():
        m = re.search(r"(\d+)", s["name"])
        if s.get("parent") == OMO_RATE_PARENT and m and s["points"]:
            last = s["points"][-1]
            rates.append({"tenor": int(m.group(1)), "value": last["value"], "time": last["time"]})
    return {
        "as_of": times[-1] if times else None,
        "sessions": sessions,
        "sums": sums,
        "outstanding": {
            "time": out_time,
            "omo": vals["omo_outstanding"].get(out_time),
            "bills": vals["bills_outstanding"].get(max(vals["bills_outstanding"], default=None)),
        },
        "rates": sorted(rates, key=lambda r: r["tenor"]),
        "source": {"name": f"NHNN qua {DLKT_NAME}", "url": DLKT_URL + DLKT_TABLES["omo"]},
    }


# ---------- Lãi suất tiết kiệm ----------
def deposit_board(raw, source=STOCKBIZ, fallback=None):
    """Bảng tiết kiệm từ ``StockbizClient.deposits`` (hoặc ``CafefClient.deposits``, cùng dạng), thêm tóm tắt mỗi kỳ
    hạn (tháng) cho mỗi kênh gửi: min + min_banks (thấp nhất), max + max_banks (cao nhất), median (trung vị các ngân
    hàng có niêm yết), big4 (bình quân Big4 có niêm yết), count (số ngân hàng có niêm yết kỳ hạn đó).
    ``fallback``: lời báo khi đang dùng nguồn dự phòng (None: nguồn chính)."""
    tenors = raw.get("tenors") or []
    channels = {}
    for ch in ("online", "counter"):
        rows = raw.get(ch) or []
        summary = {}
        for t in tenors:
            vals = [(r["rates"][str(t)], r) for r in rows if str(t) in r["rates"]]
            if not vals:
                continue
            low = min(v for v, _ in vals)
            top = max(v for v, _ in vals)
            big4 = [v for v, r in vals if r["code"] in BIG4]
            summary[str(t)] = {
                "min": low,
                "min_banks": [r["name"] for v, r in vals if v == low],
                "max": top,
                "max_banks": [r["name"] for v, r in vals if v == top],
                "median": round(statistics.median(v for v, _ in vals), 2),
                "big4": round(sum(big4) / len(big4), 2) if big4 else None,
                "count": len(vals),
            }
        channels[ch] = {"rows": rows, "summary": summary}
    return {
        "updated": raw.get("updated"),
        "tenors": tenors,
        "channels": channels,
        "big4": list(BIG4),
        "source": source,
        "fallback": fallback,
    }


def _br_cell(raw, no, bank, period):
    try:
        cell = raw["d"][str(no)][str(bank)][period]
    except (KeyError, IndexError, TypeError):
        return None
    return cell if isinstance(cell, list) and len(cell) >= 2 else None


def _br_sum(raw, nos, bank, period, slot):
    """Tổng một ô (0: số của kỳ, 1: số dư bình quân) của các mục; mục thiếu bỏ qua, không mục nào có số thì None."""
    xs = [c[slot] for no in nos if (c := _br_cell(raw, no, bank, period)) is not None and _num(c[slot]) is not None]
    return sum(xs) if xs else None


def _br_label(p):
    return f"Q{p['q']}/{p['y']}"


def bank_yields(raw):
    """Lợi suất tài sản sinh lời (ci), chi phí vốn (ce), NIM (%/năm) từng ngân hàng ở quý mới nhất có đủ BR_MIN_BANKS
    ngân hàng báo cáo, kèm thay đổi so với quý trước (bp); dòng toàn ngành = tổng tử / tổng mẫu (như trang gốc).
    ``raw``: window.RAW của BankReportsClient. Không có quý nào đủ thì rows rỗng, period None."""
    banks = raw.get("banks") or []
    quarters = sorted(((i, p) for i, p in enumerate(raw.get("periods") or []) if str(p.get("q")) in ("1", "2", "3", "4")),
                      key=lambda x: (int(x[1]["y"]), int(x[1]["q"])))
    ready = [(i, p) for i, p in quarters
             if sum(_br_cell(raw, BR_TOI, b, i) is not None for b in range(len(banks))) >= BR_MIN_BANKS]
    out = {"period": None, "prev_period": None, "industry": None, "rows": [], "source": BANK_REPORTS}
    if not ready:
        return out
    cur, cur_p = ready[-1]
    pos = [i for i, _ in quarters].index(cur)
    prev, prev_p = quarters[pos - 1] if pos > 0 else (None, None)

    def parts(b, period):
        """(tử ci, tử ce, tử nim, mẫu tài sản sinh lời, mẫu huy động) của một ngân hàng; tử đã quy năm (x4)."""
        if period is None:
            return None
        num = [_br_sum(raw, (no,), b, period, 0) for no in (BR_INCOME, BR_EXPENSE, BR_NET)]
        return [x * 4 if x is not None else None for x in num] + [
            _br_sum(raw, BR_EARNING, b, period, 1), _br_sum(raw, BR_FUNDING, b, period, 1)]

    def ratios(pt):
        if pt is None:
            return {"ci": None, "ce": None, "nim": None}
        ci, ce, nim, earning, funding = pt
        div = lambda a, b: round(a / b * 100, 2) if a is not None and b else None  # noqa: E731
        return {"ci": div(ci, earning), "ce": div(ce, funding), "nim": div(nim, earning)}

    def with_change(now, before):
        row = dict(now)
        for k in ("ci", "ce", "nim"):
            row[k + "_bp"] = round((now[k] - before[k]) * 100, 1) if now[k] is not None and before[k] is not None else None
        return row

    totals = {"cur": [0.0] * 5, "prev": [0.0] * 5}
    for b, bank in enumerate(banks):
        now_pt, before_pt = parts(b, cur), parts(b, prev)
        now = ratios(now_pt)
        if now["ci"] is None and now["ce"] is None:
            continue
        row = with_change(now, ratios(before_pt))
        row.update(code=bank.get("id"), state=str(bank.get("grp", "")).startswith(BR_STATE_GROUP))
        out["rows"].append(row)
        # Toàn ngành chỉ cộng ngân hàng có đủ tử và mẫu ở cả hai quý, để thay đổi không lệch vì thiếu ngân hàng.
        if before_pt and all(x is not None for x in now_pt + before_pt):
            totals["cur"] = [a + x for a, x in zip(totals["cur"], now_pt)]
            totals["prev"] = [a + x for a, x in zip(totals["prev"], before_pt)]
    if totals["cur"][3]:
        out["industry"] = with_change(ratios(totals["cur"]), ratios(totals["prev"]) if totals["prev"][3] else ratios(None))
    out.update(period=_br_label(cur_p), prev_period=_br_label(prev_p) if prev_p else None)
    return out


def curve_items(kind):
    """Các Item của một đường cong theo thứ tự kỳ hạn; kind lạ -> ValueError (400)."""
    if kind not in CURVES:
        raise ValueError(f"Không có đường cong '{kind}': chọn một trong {', '.join(CURVES)}")
    return [BY_KEY[key] for key, _ in CURVES[kind]["tenors"]]


def curve(kind, bars_by_key):
    """Đường cong lãi suất: mỗi kỳ hạn có mức mới nhất (now) và mức đang có hiệu lực ở các mốc CURVE_SNAPSHOTS tính lùi
    từ ngày mới nhất của cả đường (để mọi kỳ hạn so cùng một ngày). ``bars_by_key``: {key: nến ngày} (None: nguồn lỗi).
    Mốc không kỳ hạn nào có số thì bỏ khỏi snapshots."""
    spec = CURVES[kind]
    bars_by_key = {k: v or [] for k, v in bars_by_key.items()}
    lasts = [b[-1]["time"] for b in bars_by_key.values() if b]
    anchor = max(lasts) if lasts else None
    snaps = [("now", "Mới nhất", anchor)] + [(sid, label, anchor - days * DAY if anchor else None)
                                              for sid, label, days in CURVE_SNAPSHOTS]
    tenors = []
    for key, label in spec["tenors"]:
        bars = bars_by_key.get(key) or []
        item = BY_KEY[key]
        row = {"key": key, "label": label, "name": item.name, "digits": KINDS[item.kind]["digits"],
               "live": KINDS[item.kind]["live"] and bool(item.ticker)}
        for sid, _, t in snaps:
            if sid == "now":
                row[sid] = {"time": bars[-1]["time"], "value": bars[-1]["close"]} if bars else None
            else:
                v = value_at(bars, t) if bars and t is not None else None
                row[sid] = {"time": t, "value": v} if v is not None else None
        tenors.append(row)
    used = [(sid, label, t) for sid, label, t in snaps if sid == "now" or any(r[sid] for r in tenors)]
    return {"kind": kind, "name": spec["name"], "tenors": tenors,
            "snapshots": [{"id": sid, "label": label, "time": t} for sid, label, t in used]}
