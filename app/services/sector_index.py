"""Chỉ số nhóm ngành: mỗi nhóm trong services/groups.py thành một "mã" vẽ được trên trang biểu đồ.

Mã có dạng NGANH:<CODE>, CODE là tên nhóm bỏ dấu, viết hoa, nối bằng "_" (BĐS_TM -> NGANH:BDS_TM,
Nước & Môi trường -> NGANH:NUOC_MOI_TRUONG). Không có cho "ETF" và "Khác" vì đó không phải ngành.

Người dùng muốn nến và khối lượng như một mã thường, thêm chỉ báo được, và khớp gần như tuyệt đối hai đồ thị nhóm ngành
AmiBroker họ gửi (yêu cầu 27/12/2026): ảnh ^BDS_TM (23/12/2026) và ảnh "8300 - Ngan hang" (27/12/2026, 8300 là mã ICB
của ngành Ngân hàng). Mức điểm trên trục tung ảnh chỉ là mức chỉ số: dòng "Avg Value" trong ảnh ^BDS_TM đúng bằng giá
đóng cửa × "Avg Vol" (4.463.759.872 / 69.264.289 = 64,4453), không phải thước đo sức mạnh.

Hai ảnh dựng theo hai cách khác nhau (dò ngược bằng trục tung và hoành, cách đo ở dưới), nên có hai cách dựng;
recipe_of(code) chọn cách của từng nhóm, không có danh sách mã gõ tay:

CAP, mặc định cho mọi nhóm (như ảnh 8300, một bộ chỉ số ngành có hệ thống theo mã ICB):
- Thành viên: mọi mã active của nhóm niêm yết HOSE, HNX (LISTED_EXCHANGES), có vốn hóa và có nến trong
  LOOKBACK_DAYS ngày; không lấy UPCOM. Xếp theo vốn hóa giảm dần.
- Tỉ trọng theo vốn hóa, mỗi mã tối đa WEIGHT_CEILING = 15%: phiên đầu mỗi tháng chia giá trị chỉ số theo vốn hóa
  lúc đó (số cổ phiếu × giá đóng cửa điều chỉnh phiên trước), mã vượt trần kẹp ở trần, phần dư chia cho các mã còn
  lại theo vốn hóa (capped_weights). Số cổ phiếu = vốn hóa (bảng fundamentals) / giá đóng cửa mới nhất trong kho.
  Nhóm có số mã × 15% ≤ 1 (4-6 mã: Họ Vin, Cao su, Cảng biển, Mía đường, Tài chính khác ngày 27/12/2026) thì trần ép
  thành chia đều; describe() ghi rõ. Cả nhóm chưa có vốn hóa (kho mới) thì lùi về thành viên và cách chia của CORE,
  describe() ghi "chưa có vốn hóa".
- Mốc BASE_VALUE ở phiên đầu tiên từ CAP_BASE_TIME (2/1/2020).
- Đo 27/12/2026 với ảnh 8300, KHÔNG co giãn (mốc 100 ngày 2/1/2020), số in trên tiêu đề ảnh:
    nến                  ảnh (O H L C)                        tính (O H L C)                   lệch
    tháng 12/2026        260,309 268,206 240,43 245,612       260,46 268,54 240,11 245,34      +0,06 +0,12 −0,13 −0,11%
    tuần 30/11-4/12      257,46 268,206 256,105 262,895       259,34 268,54 256,70 263,10      +0,73 +0,12 +0,23 +0,08%
  Thân 20 nến tuần đọc điểm ảnh (2026) lệch 0,31%, sát mức nhiễu đọc ảnh (0,3-0,5%). 58 giá mở/đóng của 29 nến tháng
  2021-2026 lệch 2,3%, lệch trung bình theo năm 0,0/+2,9/−2,1/−1,0/+0,6/−0,1% (2021→2026): phần lệch cũ nhiều khả năng
  do nguồn ảnh dùng số cổ phiếu và thành viên đúng từng thời điểm, còn kho chỉ có số cổ phiếu hiện tại.
  So các lựa chọn (cùng mốc 2/1/2020, lệch 4 giá tháng 12 / thân nến tuần):
    trần 14% / 16%: +1,6…+1,8% / −1,5…−1,8%, tuần 1,6% cả hai (trần quyết định mức: 15% là điểm khớp duy nhất)
    cả 28 mã (thêm UPCOM ABB PCB PGB SGB): −0,16…−0,27%, tuần 0,65%
    chỉ HOSE: +1,8…+2,8%, tuần 2,9%; 16 mã thanh khoản cùng nhịp (cách CORE): −0,7…−2,6%, tuần 1,7%
    vốn hóa thuần (không trần): mốc 2020 lệch 12%, dạng đường 1,0-2,9% tùy bộ mã; chia đều 16 mã: dạng 4,1%
  Ở trần 15%, phiên đầu năm 2020 quy về thang ảnh là 97,9-100,7 với mọi bộ mã thử, nên ảnh đặt mốc 100 ở đó.
  Đo thêm 1/1/2027 các cách của chỉ số sàn (người dùng hỏi), cùng 24 mã trừ kiểu VN30; lệch dạng đường sau co giãn /
  lệch lớn nhất 8 số tiêu đề không co giãn (cách đang dùng: 1,8% / 0,7%):
    kiểu VN-Index (vốn hóa thuần, hệ số chia): 2,0% / 13,5%; chỉ sàn HOSE 1,0% / 13,2% (phiên đầu 2020 ra 112)
    kiểu HOSE-Index (vốn hóa tự do chuyển nhượng, trần 10-20%, chia lại theo quý): 4,5-4,8% / 14-20%
    kiểu VN30 (top 10-15 vốn hóa, thanh khoản ≥ 10 tỷ, tự do chuyển nhượng, trần 10%): 6,2-13,5% / 34-43%
    bình quân đều % biến động (chia lại mỗi phiên hoặc mỗi tháng): 5,9% / 36%
    vốn hóa trần 15% nhưng chia lại theo quý: 1,8% / 0,8% (gần bằng, theo tháng vẫn khớp hơn)
  Số cổ phiếu tự do chuyển nhượng trong kho chỉ có 89/150 mã ngân hàng và BĐS, và chỉ là số hiện tại. Chia lại mỗi
  tháng mà giữ mức chỉ số liền mạch chính là "hệ số chia" của VN-Index: đổi thành viên không làm chỉ số nhảy.

CORE, riêng BĐS_TM (RECIPES; như ảnh ^BDS_TM, một chỉ số tự dựng cho nhóm không có trong ICB):
- Thành viên (choose_members) = mã thanh khoản cao VÀ cùng nhịp với ngành:
  1. liquid_members: giá trị khớp bình quân LIQUID_SESSIONS phiên gần nhất từ LIQUID_VALUE trở lên; nhóm chưa đủ
     MIN_MEMBERS mã thì lấy thêm mã thanh khoản cao nhất.
  2. consensus_members: ρ của một mã = tương quan lợi suất ngày CONSENSUS_SESSIONS phiên với trung bình các mã còn
     lại. Nếu trung vị ρ của nhóm từ COHERENT_MEDIAN trở lên (nhóm vốn cùng nhịp), bỏ dần mã có ρ thấp nhất khi ρ dưới
     CONSENSUS_RATIO × trung vị (tính lại sau mỗi lần bỏ, không xuống dưới MIN_CORE mã), rồi bù cho đủ MIN_MEMBERS
     bằng mã thanh khoản kế tiếp (trong TOP_UP_POOL mã) nếu mã đó cũng đạt ngưỡng.
  Chọn theo dữ liệu hiện tại rồi tính cho cả quá khứ, như một danh mục theo dõi.
  Đối chiếu 23/12/2026: BĐS_TM 11 mã ≥ 20 tỷ, ρ/trung vị: VPI 0,39, NVL 0,61, rồi HDG 0,80 trở lên, nên quy tắc
  ra đúng 9 mã khớp ảnh (trước đây phải gõ tay bỏ NVL, VPI). Ngưỡng 0,7 nằm giữa khoảng trống đó; xê dịch 200-300
  phiên, tỉ lệ 0,65-0,75 vẫn ra 9 mã. (Trước 27/12/2026 mọi nhóm dựng kiểu này: Họ Vin bỏ VEF; Ngân hàng bỏ LPB,
  STB, SSB, NVB; Đầu tư công bỏ HUT thêm FCN; Phân bón bỏ BFC; 26 nhóm trung vị dưới 0,55 không lọc.)
- Tỉ trọng đều: phiên đầu mỗi tháng chia đều giá trị chỉ số cho các mã đã có giá, trong tháng mỗi phần trôi theo giá
  mã đó (mua giữ).
- Mốc BASE_VALUE ở phiên đầu tiên từ CORE_BASE_TIME (2/1/2024): quy về thang của ảnh, chỉ số đúng 100,3 ở phiên này.
- Đo lại 27/12/2026, không co giãn: ngày 18/12/2026 lệch −0,10/−0,01/−0,14/−0,32% (O H L C), tuần 23-27/2/2026
  +1,0/+0,9/+0,7/+0,5%, tháng 2/2026 +1,8/+1,2/+1,3/+0,5%. Cách CAP không khớp ảnh này: 9 mã vốn hóa trần 15% đúng
  hình dạng hơn (12 số tiêu đề lệch 0,45% sau co giãn, chia đều 0,63%) nhưng mức tuyệt đối thấp hơn ảnh 3,1-4,3%
  và không có ngày mốc tròn nào cho 100; bộ mã của CAP (64 mã HOSE, HNX) lệch dạng 5,7%, cả nhóm 7,2%.
  Rà từng mã BĐS_TM (thêm/bớt một mã vào 9 mã): bớt KDH, DXG, TCH, CEO làm lệch tăng; thêm VPI +1,69, KOS +1,49,
  SJS +1,26, NVL +0,39 điểm %; thêm/bớt các mã khác đổi dưới 0,25, trong mức nhiễu.
  Cùng 9 mã, ngày 18/12/2026 không co giãn (1/1/2027): tự do chuyển nhượng trần 15% chia quý lệch 6,3%, vốn hóa thuần
  6,8%, bình quân đều chia lại mỗi phiên 1,6%, chia quý 0,7%; chia đều theo tháng (đang dùng) 0,32%.

Chung:
- Giá điều chỉnh (giá gốc khớp ảnh kém hơn). Giá làm tròn DECIMALS = 2 số lẻ; mức thấp nhất từ 2013 của 39 nhóm
  (27/12/2026) là 3,73 điểm (Hàng không), bước 0,01 vẫn dưới 0,3%.
- Khối lượng: tổng khối lượng các mã thành viên. Chưa khớp ảnh: tháng 12/2026 ảnh 8300 ghi 2,56 tỷ cổ phiếu, 24 mã
  cộng 4,60 tỷ (kho gồm cả thỏa thuận, có thể nguồn ảnh chỉ tính khớp lệnh); ảnh ^BDS_TM lại cao hơn 9 mã khoảng
  13-17 triệu mỗi phiên (dưới đây). Khối lượng không ảnh hưởng giá chỉ số.

Cách đo ảnh 8300 (27/12/2026, khung Tháng và Tuần, nến cuối tuần 21-25/12/2026): số chính xác lấy từ tiêu đề (nến
tháng 12 và nến tuần 30/11-4/12 đang chọn, bảng trên). Thân nến giảm đọc theo điểm ảnh: khung Tháng giá = 380 −
(y − 81) / 1,85, tháng 12/2026 ở x = 657, 6,635 điểm ảnh một tháng (đọc ra 260,27/245,68, tiêu đề 260,309/245,612);
khung Tuần giá = 320 − (y − 112,5) / 2,0167, tuần cuối ở x = 1187, 6,335 điểm ảnh một tuần.

Cách đo (23/12/2026, ảnh ^BDS_TM gồm ba khung Ngày, Tuần, Tháng). Nến cuối của ảnh là phiên 18/12/2026, không phải ngày
23/12 ở con trỏ: giá mở/cao/thấp/đóng so với phiên trước +0,40/+0,94/−2,21/−1,81% của 9 mã khớp tiêu đề ảnh
+0,42/+0,88/−2,17/−1,60%, còn các phiên khác lệch hẳn. Mốc chính xác lấy từ tiêu đề ba khung (nến đang chọn):
- Ngày 18/12/2026 O 65,7677 H 66,0647 L 64,0701 C 64,4453 (−1,6%): mốc mới lệch −0,1/0,0/−0,1/−0,3%.
- Tuần 23-27/2/2026 O 102,065 H 103,325 L 97,4308 C 98,1117 (−3,5%): lệch +1,0/+0,9/+0,7/+0,5%, đổi tuần −4,0%.
- Tháng 2/2026 O 101,459 H 103,337 L 95,1841 C 98,1117 (−3,2%): lệch +1,8/+1,2/+1,3/+0,5%, đổi tháng −4,5%.
- Tỉ số đóng cửa 27/2/2026 / 18/12/2026 lệch +0,8% với tỉ trọng đều (chia lại mỗi phiên +0,1%, vốn hóa +2,1%, cộng giá
  +2,3%).
Theo vốn hóa thuần (đo có co giãn về ảnh, cùng 9 mã): lệch nến tháng 3,1% → 4,4%, tỉ số dài hạn +0,8% → +2,1%; từ
2/1/2024 thấp hơn tỉ trọng đều 6,6% (lúc xa nhất 8,3%). Các số đo dưới đây (23/12/2026) là của tỉ trọng đều.
Đọc điểm ảnh khung Ngày (6-12/2026): màu 124 cột khối lượng và đóng cửa 54 nến giảm (8,633 điểm ảnh một điểm):
lệch log 1,30% (bỏ 10% phiên đọc nhầm), khớp tăng giảm 90%. 11 mã ≥ 20 tỷ lệch 2,2%; bỏ NVL và VPI (đi ngược nhóm:
NVL +3,6%, VPI +3,4% khi nhóm −25% tháng 7/2026) còn 9 mã. Thêm/bớt mã khác chỉ đổi dưới 0,4%, trong mức nhiễu.
Khung Tháng (0,934 điểm ảnh một điểm): vẽ nến tháng của công thức đè lên ảnh, cùng thang. 3/2024-5/2025 và 12/2025-12/2026
trùng thân nến trong khoảng 1 điểm ảnh (≈1%); 6-11/2025 cao hơn ảnh 4-6% rồi tự khớp lại, 7-9/2023 thấp hơn 5-10%.
Hai đoạn lệch tạm thời này không sửa được bằng đổi cách chia tỉ trọng hay thêm/bớt một mã (thêm NTL khớp 2025 nhưng
lệch 2023-2024 hơn), giống khác biệt dữ liệu giá của nguồn bên ảnh; giá điều chỉnh trong kho trùng VNDirect.
Cả nhóm (102 mã trừ NVL) theo mọi cách chia tỉ trọng lệch ngắn hạn 2,3-4,9%, kém hẳn 9 mã.
Chia lại mỗi tháng thay vì mỗi phiên dù lệch tương đương: chia lại mỗi phiên cộng lãi ảo từ giá nảy
của mã kém thanh khoản (+10% rồi −9%): nhóm Xây dựng đủ 184 mã tăng 112 lần từ 2013.
Khối lượng ảnh (đọc chiều cao 118 cột, 16 điểm ảnh mỗi 50 triệu) tương quan 0,91 với tổng 9 mã nhưng cao hơn đều
khoảng 13-17 triệu cổ phiếu mỗi phiên (18/12: ảnh 56,01 triệu, 9 mã 43,1 triệu). Phần dư gần như hằng số, không
khớp mã nào trên sàn (NVL bị loại: phiên 9/10/2026 NVL khớp 73 triệu mà phần dư chỉ 19 triệu), nên chưa thêm.
- Mã chỉ tham gia từ phiên thứ hai có nến (cần giá đóng cửa trước); phiên không có nến (không khớp lệnh) coi như
  đứng giá. Cao/thấp là trung bình % cao/thấp của từng mã (các mã không đạt đỉnh cùng lúc nên dải cao-thấp
  rộng hơn thật một chút), rồi nới để luôn chứa giá mở và đóng cửa.
- Nguồn là nến ngày giá điều chỉnh trong kho, nên chỉ có khung Ngày (Tuần, Tháng do biểu đồ gộp), không có nến
  phút/giờ và không chạy realtime: phiên đang giao dịch chỉ hiện sau khi kho nạp nến cuối ngày và chỉ số được tính
  lại (bảng sectors, sector_candles; tự chạy sau bước nạp nến hằng ngày, hoặc `flask refresh-sectors`).
"""

import calendar
import math
import re
import statistics
import threading
import time
import unicodedata

from datetime import datetime, timezone

from sqlalchemy import delete, func, select

from .. import db
from ..models import Candle, Fundamental, Sector, SectorCandle, Symbol
from . import store
from .groups import GROUPS
from .indicators import sma

EXCHANGE = "NGANH"  # phần trước dấu hai chấm của mã chỉ số ngành
BASE_VALUE = 100.0  # điểm của phiên mốc
DECIMALS = 2  # số lẻ của nến (người dùng yêu cầu 27/12/2026, như ảnh mẫu); mức thấp nhất từ 2013 các nhóm, xem docstring
# Hai cách dựng, mỗi cách khớp một ảnh mẫu (docstring). Nhóm nào dựng cách nào: RECIPES, còn lại là CAP.
CAP = "cap"  # gia quyền vốn hóa mọi mã niêm yết của nhóm, như ảnh "8300 - Ngan hang"
CORE = "core"  # chia đều các mã thanh khoản cao cùng nhịp ngành, như ảnh ^BDS_TM
RECIPES = {"BDS_TM": CORE}
LISTED_EXCHANGES = ("HOSE", "HNX")  # cách CAP chỉ lấy mã niêm yết, không lấy UPCOM: khớp ảnh 8300 nhất (docstring)
WEIGHT_CEILING = 0.15  # cách CAP: tỉ trọng tối đa của một mã mỗi lần chia lại (ảnh 8300: 14% hay 16% lệch hẳn)
CAP_BASE_TIME = calendar.timegm((2020, 1, 2, 0, 0, 0))  # cách CAP: mốc 100 ở phiên đầu tiên từ ngày này (ảnh 8300)
CORE_BASE_TIME = calendar.timegm((2024, 1, 2, 0, 0, 0))  # cách CORE: mốc 100 ở phiên đầu tiên từ ngày này (ảnh ^BDS_TM)
# Giây giữ bản trong RAM. Hết hạn thì đọc lại bảng sectors (~30 ms), nên lệnh refresh-sectors chạy ở tiến trình
# khác thì trang có số mới sau tối đa chừng này.
CACHE_TTL = 300
YEAR_SESSIONS = 250  # số phiên của "52 tuần" trên bảng thông số
LIQUID_VALUE = 20e9  # đồng/phiên: giá trị khớp bình quân tối thiểu để vào chỉ số (xem docstring: khớp ảnh nhất)
LIQUID_SESSIONS = 60  # số phiên gần nhất để tính thanh khoản
MIN_MEMBERS = 5  # nhóm ít mã thanh khoản (Đồ gỗ, Du lịch: 0 mã ≥ 20 tỷ) vẫn có chừng này mã
# Lọc cùng nhịp (consensus_members, số đo ở docstring)
CONSENSUS_SESSIONS = 250  # phiên (≈ 1 năm) đo tương quan lợi suất ngày
CONSENSUS_RATIO = 0.7  # bỏ mã có tương quan dưới tỉ lệ này × trung vị nhóm
COHERENT_MEDIAN = 0.55  # nhóm có trung vị tương quan thấp hơn thì không lọc: các mã vốn không đi cùng nhau
MIN_CORE = 3  # lọc không làm nhóm còn ít hơn chừng này mã
TOP_UP_POOL = 10  # số mã thanh khoản kế tiếp được xét để bù cho đủ MIN_MEMBERS
MIN_PAIRS = 40  # số phiên có lợi suất của cả hai bên tối thiểu để tính tương quan; ít hơn thì không xét mã đó
LOOKBACK_DAYS = 400  # ngày lịch đọc từ kho để chọn mã: đủ CONSENSUS_SESSIONS phiên (và LIQUID_SESSIONS)
# Chữ gõ ngắn hơn chừng này (bỏ dấu) chỉ khớp nguyên một từ của tên nhóm ("TM" -> BDS_TM): đang gõ dở mã cổ phiếu
# như "HO", "HA" thì danh sách gợi ý không bị chen đầy tên ngành.
MIN_QUERY = 3


def code_of(name):
    """Tên nhóm -> phần sau dấu hai chấm của mã: bỏ dấu, viết hoa, cụm ký tự khác chữ và số thành "_"."""
    text = unicodedata.normalize("NFD", name.replace("Đ", "D").replace("đ", "d"))
    text = "".join(c for c in text if not unicodedata.combining(c)).upper()
    return re.sub(r"[^A-Z0-9]+", "_", text).strip("_")


SECTORS = {code_of(name): name for name, _, _ in GROUPS}  # CODE -> tên nhóm, theo thứ tự GROUPS


def ticker_of(name):
    """Mã chỉ số của một nhóm (NGANH:BDS_TM), None nếu nhóm không có chỉ số (ETF, Khác, tên lạ)."""
    code = code_of(name or "")
    return f"{EXCHANGE}:{code}" if name and SECTORS.get(code) == name else None


def canonical(ticker):
    """Mã chỉ số ngành người dùng gõ tay (có dấu, chữ thường: "NGANH:BĐS_TM", "nganh:bds_tm") -> mã đúng
    ("NGANH:BDS_TM"); None nếu không phải mã ngành hoặc không có nhóm đó."""
    exchange, sep, code = (ticker or "").partition(":")
    if not sep or code_of(exchange) != EXCHANGE:
        return None
    code = code_of(code)
    return f"{EXCHANGE}:{code}" if code in SECTORS else None


def _item(code):
    return {
        "ticker": f"{EXCHANGE}:{code}",
        "symbol": code,
        "description": f"Chỉ số nhóm ngành {SECTORS[code]}",
        "exchange": EXCHANGE,
        "currency": None,
    }


def search(text):
    """Gợi ý chỉ số ngành theo chữ người dùng gõ, không phân biệt dấu: "bđs", "ngan hang", "NGANH:THEP".

    Gõ "ngành" (có hoặc không dấu) thì ra cả danh sách."""
    norm = code_of(text or "")
    if norm == EXCHANGE or norm.startswith(EXCHANGE + "_"):
        q = norm[len(EXCHANGE) + 1:].replace("_", "")
        return [_item(code) for code in SECTORS if q in code.replace("_", "")]
    q = norm.replace("_", "")
    if not q:
        return []
    if len(q) < MIN_QUERY:
        return [_item(code) for code in SECTORS if q in code.split("_")]
    return [_item(code) for code in SECTORS if q in code.replace("_", "")]


def rank_by_liquidity(recent, sessions=LIQUID_SESSIONS):
    """[(mã, giá trị khớp bình quân)] giảm dần. recent: {mã: {time: (giá đóng cửa, khối lượng)}} các phiên gần đây;
    thanh khoản = tổng giá trị khớp trong `sessions` phiên cuối của nhóm chia cho số phiên (phiên không khớp tính 0)."""
    days = set(sorted({t for by in recent.values() for t in by})[-sessions:])
    if not days:
        return []
    liq = {s: sum(c * (v or 0) for t, (c, v) in by.items() if t in days) / len(days) for s, by in recent.items()}
    return sorted(liq.items(), key=lambda item: (-item[1], item[0]))


def liquid_members(recent, value=LIQUID_VALUE, sessions=LIQUID_SESSIONS, least=MIN_MEMBERS):
    """Bước 1: mã có thanh khoản từ `value`, xếp giảm dần; chưa đủ `least` mã thì lấy `least` mã thanh khoản cao nhất."""
    ranked = rank_by_liquidity(recent, sessions)
    chosen = [s for s, liq in ranked if liq >= value]
    return chosen if len(chosen) >= least else [s for s, _ in ranked[:least]]


def daily_returns(recent, symbols, sessions=CONSENSUS_SESSIONS):
    """{mã: [lợi suất ngày]} trên `sessions` phiên cuối của nhóm; phiên mã đó hoặc phiên trước không khớp là None."""
    days = sorted({t for by in recent.values() for t in by})[-(sessions + 1):]
    out = {}
    for sym in symbols:
        px = {t: c for t, (c, _) in recent.get(sym, {}).items() if c and c > 0}
        out[sym] = [px[d] / px[p] - 1 if d in px and p in px else None for p, d in zip(days, days[1:])]
    return out


def _mean_rows(rows):
    out = []
    for values in zip(*rows):
        known = [v for v in values if v is not None]
        out.append(sum(known) / len(known) if known else None)
    return out


def _corr(a, b, min_pairs=MIN_PAIRS):
    pairs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    if len(pairs) < min_pairs:
        return None
    n = len(pairs)
    mx, my = sum(x for x, _ in pairs) / n, sum(y for _, y in pairs) / n
    sx = math.sqrt(sum((x - mx) ** 2 for x, _ in pairs))
    sy = math.sqrt(sum((y - my) ** 2 for _, y in pairs))
    return sum((x - mx) * (y - my) for x, y in pairs) / (sx * sy) if sx and sy else None


def _rhos(members, returns):
    """ρ của từng mã với trung bình các mã còn lại (None: chưa đủ dữ liệu, không xét)."""
    return {s: _corr(returns[s], _mean_rows([returns[o] for o in members if o != s])) for s in members}


def _median(rhos):
    known = [v for v in rhos.values() if v is not None]
    return statistics.median(known) if known else None


def consensus_members(base, pool, returns, ratio=CONSENSUS_RATIO, coherent=COHERENT_MEDIAN, least=MIN_MEMBERS,
                      floor=MIN_CORE):
    """Bước 2: bỏ mã không cùng nhịp với ngành rồi bù bằng mã trong `pool` (thanh khoản giảm dần), xem docstring đầu file.

    base: mã của bước 1; returns: {mã: [lợi suất ngày]} cho cả base và pool. Trả danh sách mã (chưa sắp xếp lại)."""
    current = list(base)
    first = _median(_rhos(current, returns))
    if first is None or first < coherent:
        return current  # nhóm vốn không cùng nhịp: tương quan thấp là bình thường, không lọc
    while len(current) > floor:
        rhos = _rhos(current, returns)
        cut = ratio * _median(rhos)
        low = [s for s in current if rhos[s] is not None and rhos[s] < cut]
        if not low:
            break
        current.remove(min(low, key=rhos.get))
    for sym in pool:
        if len(current) >= least:
            break
        rho = _corr(returns[sym], _mean_rows([returns[o] for o in current]))
        if rho is not None and rho >= ratio * _median(_rhos(current, returns)):
            current.append(sym)
    return current


def choose_members(recent):
    """Thành viên chỉ số của một nhóm, xếp theo thanh khoản giảm dần. recent: {mã: {time: (đóng cửa, khối lượng)}}
    khoảng LOOKBACK_DAYS ngày gần nhất."""
    ranked = [s for s, _ in rank_by_liquidity(recent)]
    base = liquid_members(recent)
    pool = [s for s in ranked if s not in base][:TOP_UP_POOL]
    chosen = set(consensus_members(base, pool, daily_returns(recent, base + pool)))
    return [s for s in ranked if s in chosen]


def _month(t):
    return time.gmtime(t)[:2]  # (năm, tháng) của nến ngày (00:00 UTC)


def capped_weights(caps, ceiling=WEIGHT_CEILING):
    """{mã: tỉ trọng, tổng 1} theo `caps` ({mã: vốn hóa > 0}), không mã nào quá `ceiling`.

    Mã vượt trần bị kẹp ở trần, phần dư chia cho các mã còn lại theo vốn hóa; lặp lại vì chia xong có thể thêm mã vượt.
    Số mã × trần ≤ 1 thì không đủ chỗ cho trần: chia đều."""
    caps = {s: c for s, c in caps.items() if c and c > 0}
    if not caps:
        return {}
    if ceiling * len(caps) <= 1:
        return {s: 1 / len(caps) for s in caps}
    fixed = set()
    while True:
        free = {s: c for s, c in caps.items() if s not in fixed}
        room = 1 - ceiling * len(fixed)
        total = sum(free.values())
        over = {s for s, c in free.items() if c / total * room > ceiling + 1e-12}
        if not over:  # mã cuối cùng không bao giờ vượt: room = 1 - trần × (n-1) < trần khi trần × n > 1
            return {**{s: ceiling for s in fixed}, **{s: c / total * room for s, c in free.items()}}
        fixed |= over


def composite_candles(bars, weights=None, base=BASE_VALUE, anchor=CAP_BASE_TIME, shares=None, ceiling=WEIGHT_CEILING):
    """Nến ngày của chỉ số ngành từ nến các mã, xem docstring đầu file.

    bars: {mã: {time: (open, high, low, close, volume)}}.
    shares: {mã: số cổ phiếu}: tỉ trọng theo vốn hóa = số cổ phiếu × giá đóng cửa phiên trước, kẹp trần `ceiling`
    (capped_weights). Không có shares thì dùng weights: {mã: tỉ trọng cố định}, bỏ trống = đều. Mã có tỉ trọng
    (hoặc số cổ phiếu) 0 hoặc không có trong đó thì không vào chỉ số (khối lượng cũng không cộng).
    Phiên đầu mỗi tháng chia lại giá trị chỉ số theo tỉ trọng cho các mã đã có giá; trong tháng mỗi phần trôi theo giá
    của mã đó (mua giữ). Mã mới có giá vào từ tháng sau. Giá đóng cửa của phiên đầu tiên từ `anchor` là `base`
    (dữ liệu kết thúc trước `anchor` thì phiên đầu tiên là `base`).
    Trả danh sách nến {time, open, high, low, close, volume}, giá làm tròn DECIMALS số lẻ."""
    clean = {}  # bỏ nến có giá đóng cửa hỏng: coi như phiên đó không có nến
    for sym, by in bars.items():
        good = {t: bar for t, bar in by.items() if bar[3] and bar[3] > 0}
        if good:
            clean[sym] = good
    if shares is None:
        weights = weights or {sym: 1.0 for sym in clean}
        clean = {s: by for s, by in clean.items() if weights.get(s)}  # mã không có tỉ trọng: bỏ hẳn
    else:
        clean = {s: by for s, by in clean.items() if (shares.get(s) or 0) > 0}
    timeline = sorted({t for by in clean.values() for t in by})
    last = {}  # mã -> giá đóng cửa gần nhất
    hold = {}  # mã -> phần giá trị chỉ số đang nằm ở mã đó
    month = None
    level = 1.0  # tính với mốc 1 ở phiên đầu, cuối hàm mới đổi thang về `base` ở phiên mốc
    out = []
    for t in timeline:
        if _month(t) != month or not hold:
            if shares is None:
                parts = {s: weights[s] for s in clean if s in last and weights[s] > 0}
            else:
                parts = capped_weights({s: shares[s] * last[s] for s in clean if s in last}, ceiling)
            total = sum(parts.values())
            if total > 0:
                hold = {s: level * w / total for s, w in parts.items()}
                month = _month(t)
        o_sum = h_sum = l_sum = c_sum = 0.0
        volume = 0
        for sym, by in clean.items():
            bar = by.get(t)
            prev = last.get(sym)
            if bar is not None:
                volume += bar[4] or 0
                last[sym] = bar[3]
            if sym not in hold:
                continue
            o, h, l, c = (prev,) * 4 if bar is None else (v if v and v > 0 else bar[3] for v in bar[:4])
            part = hold[sym]
            o_sum += part * o / prev
            h_sum += part * h / prev
            l_sum += part * l / prev
            c_sum += part * c / prev
            hold[sym] = part * c / prev
        if hold:
            o, c = o_sum, c_sum
            h, l = max(h_sum, o, c), min(l_sum, o, c)
        else:
            o = h = l = c = level  # chưa mã nào có phiên trước
        out.append((t, o, h, l, c, volume))
        level = c
    if not out:
        return []
    mark = next((bar for bar in out if bar[0] >= anchor), out[0])
    k = base / mark[4]
    return [
        {"time": t, "open": round(o * k, DECIMALS), "high": round(h * k, DECIMALS), "low": round(l * k, DECIMALS),
         "close": round(c * k, DECIMALS), "volume": volume}
        for t, o, h, l, c, volume in out
    ]


def recipe_of(code):
    """Cách dựng chỉ số của nhóm `code`: CORE nếu nhóm có trong RECIPES, còn lại CAP."""
    return RECIPES.get(code, CAP)


def _date(t):
    g = time.gmtime(t)
    return f"{g.tm_mday}/{g.tm_mon}/{g.tm_year}"


def describe(code, data):
    """Câu mô tả cách dựng thực tế của một nhóm cho đầu trang (không lùi về chia đều trong im lặng)."""
    n = len(data["members"])
    if recipe_of(code) == CORE:
        return f"{n} mã thanh khoản cao cùng nhịp ngành, tỉ trọng đều, mốc 100 ngày {_date(CORE_BASE_TIME)}"
    base = f"mốc 100 ngày {_date(CAP_BASE_TIME)}"
    if not data["market_cap"]:
        return f"{n} mã thanh khoản cao cùng nhịp ngành, tỉ trọng đều (chưa có vốn hóa), {base}"
    listed = f"{n} mã niêm yết {', '.join(LISTED_EXCHANGES)}"
    if n * WEIGHT_CEILING <= 1:
        return f"{listed}, tỉ trọng đều (ít mã, trần {WEIGHT_CEILING:.0%} mỗi mã), {base}"
    return f"{listed}, gia quyền vốn hóa (trần {WEIGHT_CEILING:.0%} mỗi mã), {base}"


def _r2(v):
    return None if v is None else round(v, 2)


def _last(values):
    return _r2(values[-1] if values else None)


def _group_symbols(name):
    """{symbol: (sàn, vốn hóa (đồng) hoặc None)} của các mã active thuộc nhóm `name`."""
    return {
        sym: (exchange, cap)
        for sym, exchange, cap in db.session.execute(
            select(Symbol.symbol, Symbol.exchange, Fundamental.market_cap)
            .outerjoin(Fundamental, Fundamental.ticker == Symbol.ticker)
            .where(Symbol.active.is_(True), Symbol.group_name == name)
        )
    }


def _latest(symbols):
    """Thời gian nến mới nhất trong kho của các mã `symbols`, None nếu không mã nào có nến.

    Gom theo mã để MySQL nhảy trên khóa chính: nhóm Xây dựng (184 mã) mất 11 ms, còn MAX(time) gộp một lần với
    symbol IN (...) mất 430-930 ms (đo trên MySQL thật ngày 23/12/2026)."""
    if not symbols:
        return None
    return max(
        db.session.scalars(select(func.max(Candle.time)).where(Candle.symbol.in_(list(symbols))).group_by(Candle.symbol)),
        default=None,
    )


class SectorIndexService:
    """Chỉ số của từng nhóm ngành: đọc bản đã tính sẵn trong bảng sectors và sector_candles, giữ thêm trong RAM.

    Lúc mở biểu đồ chỉ đọc bản lưu (~30 ms), không tính và không đụng bảng candles: chỉ kiểm tra kho có nến mới hơn
    hay không cũng đã mất tới 435 ms khi MySQL chưa nạp các trang khóa chính đó vào bộ nhớ (nhóm Xây dựng, đo ngày
    23/12/2026). Bản lưu được tính lại sau bước nạp nến hằng ngày (refresh(), lệnh `flask refresh-sectors`); nhóm
    chưa có bản lưu thì tính ngay lần đầu rồi lưu.
    """

    def __init__(self, ttl=CACHE_TTL):
        self._ttl = ttl
        self._locks = {code: threading.Lock() for code in SECTORS}  # mỗi nhóm một khóa: nhóm khác không phải chờ
        self._cache = {}  # CODE -> (hết hạn, dữ liệu)

    def data(self, code):
        """{name, members, market_cap, candles} của một nhóm; None nếu không có nhóm đó.

        Giữ khóa cả lúc đọc hoặc tính: ba ô biểu đồ (Ngày, Tuần, Tháng) và đầu trang mở cùng lúc chỉ làm một lần."""
        name = SECTORS.get(code)
        if name is None:
            return None
        with self._locks[code]:
            now = time.monotonic()
            hit = self._cache.get(code)
            if hit and hit[0] > now:
                return hit[1]
            row = db.session.get(Sector, code)
            if row is not None and row.name == name:
                data = self._read(row)
            else:
                group = _group_symbols(name)
                data = self._save(code, name, group, _latest(group))
            self._cache[code] = (now + self._ttl, data)
            return data

    def refresh(self, codes=None):
        """Tính lại và lưu chỉ số của các nhóm `codes` (mặc định tất cả). Trả [(code, số mã, số nến)]."""
        out = []
        for code in codes or list(SECTORS):
            name = SECTORS.get(code)
            if name is None:
                raise ValueError(f"Không có nhóm ngành {code!r}")
            with self._locks[code]:
                group = _group_symbols(name)
                data = self._save(code, name, group, _latest(group))
                self._cache[code] = (time.monotonic() + self._ttl, data)
            out.append((code, len(data["members"]), len(data["candles"])))
        return out

    @staticmethod
    def _read(row):
        candles = [
            {"time": t, "open": o, "high": h, "low": l, "close": c, "volume": v}
            for t, o, h, l, c, v in db.session.execute(
                select(SectorCandle.time, SectorCandle.open, SectorCandle.high, SectorCandle.low, SectorCandle.close,
                       SectorCandle.volume)
                .where(SectorCandle.code == row.code)
                .order_by(SectorCandle.time)
            )
        ]
        return {"name": row.name, "members": row.members.split(), "market_cap": row.market_cap, "candles": candles}

    def _save(self, code, name, group, last):
        """Tính rồi ghi đè bản lưu của nhóm (xóa nến cũ trước: công thức hoặc thành viên đổi thì phiên đầu cũng đổi)."""
        data = self._build(code, name, group, last)
        db.session.execute(delete(SectorCandle).where(SectorCandle.code == code))
        store._bulk_upsert(
            SectorCandle.__table__,
            [{"code": code, **c} for c in data["candles"]],
            ["open", "high", "low", "close", "volume"],
        )
        row = {"code": code, "name": name, "members": " ".join(data["members"]), "market_cap": data["market_cap"],
               "last_time": last, "updated_at": datetime.now(timezone.utc)}
        store._bulk_upsert(Sector.__table__, [row], ["name", "members", "market_cap", "last_time", "updated_at"])
        db.session.commit()
        return data

    @staticmethod
    def _build(code, name, group, last):
        """Thành viên và nến chỉ số của một nhóm theo cách dựng của nhóm (recipe_of, docstring).

        group: {symbol: (sàn, vốn hóa)} như _group_symbols; last: nến mới nhất của nhóm trong kho (None = chưa có nến)."""
        caps = {sym: cap for sym, (_, cap) in group.items()}
        recipe = recipe_of(code)
        members, bars, shares = [], {}, {}
        if last is not None:
            # Hai bước: chọn mã theo khoảng một năm gần nhất, rồi mới đọc cả lịch sử của riêng các mã được chọn.
            recent = {}
            for sym, t, c, v in db.session.execute(
                select(Candle.symbol, Candle.time, Candle.close, Candle.volume)
                .where(Candle.symbol.in_(list(group)), Candle.time >= last - LOOKBACK_DAYS * 86400)
            ):
                recent.setdefault(sym, {})[t] = (c, v)
            listed = [s for s in recent if caps.get(s) and group[s][0] in LISTED_EXCHANGES]
            if recipe == CAP and listed:
                for sym in listed:
                    close = recent[sym][max(recent[sym])][0]
                    if close and close > 0:
                        shares[sym] = caps[sym] / close  # vốn hóa / giá mới nhất: giá điều chỉnh × số này = vốn hóa lúc đó
                members = sorted(shares, key=lambda s: -caps[s])  # nặng trước
            else:
                # Cách CORE; nhóm CAP mà chưa mã niêm yết nào có vốn hóa (kho mới, chưa nạp fundamentals) cũng lùi về
                # đây, describe() ghi rõ.
                members = choose_members(recent)
            for sym, t, o, h, l, c, v in db.session.execute(
                select(Candle.symbol, Candle.time, Candle.open, Candle.high, Candle.low, Candle.close, Candle.volume)
                .where(Candle.symbol.in_(members))
            ):
                bars.setdefault(sym, {})[t] = (o, h, l, c, v)
        anchor = CORE_BASE_TIME if recipe == CORE else CAP_BASE_TIME
        return {
            "name": name,
            "members": members,
            "market_cap": sum(caps[s] or 0 for s in members) or None,
            "candles": composite_candles(bars, shares=shares or None, anchor=anchor) if members else [],
        }

    def history(self, code, start=None, end=None):
        """Như data() nhưng chỉ giữ nến trong [start, end] (unix giây, bỏ trống = không giới hạn)."""
        data = self.data(code)
        if data is None:
            return None
        candles = [
            c for c in data["candles"]
            if (start is None or c["time"] >= start) and (end is None or c["time"] <= end)
        ]
        return {**data, "candles": candles}

    def info(self, code):
        """Thông số cho đầu trang biểu đồ, cùng tên trường với /api/symbol của mã thường; None nếu không có nhóm."""
        data = self.data(code)
        if data is None:
            return None
        candles = data["candles"]
        last = candles[-1] if candles else {}
        prev = candles[-2] if len(candles) > 1 else None
        closes = [c["close"] for c in candles]
        year = candles[-YEAR_SESSIONS:]
        change = round(last["close"] - prev["close"], 2) if prev else None
        return {
            "ticker": f"{EXCHANGE}:{code}",
            "symbol": code,
            "exchange": EXCHANGE,
            "type": "index",
            "currency": None,
            "description": f"Chỉ số nhóm ngành {data['name']} · {describe(code, data)}",
            "members": data["members"],
            "time": last.get("time"),
            "price": _r2(last.get("close")),
            "change": change,
            "change_pct": round((last["close"] - prev["close"]) / prev["close"] * 100, 2) if prev else None,
            "open": _r2(last.get("open")),
            "high": _r2(last.get("high")),
            "low": _r2(last.get("low")),
            "volume": last.get("volume"),
            "market_cap": data["market_cap"],
            "high_52w": _r2(max((c["high"] for c in year), default=None)),
            "low_52w": _r2(min((c["low"] for c in year), default=None)),
            "sma20": _last(sma(closes, 20)),
            "sma50": _last(sma(closes, 50)),
        }
