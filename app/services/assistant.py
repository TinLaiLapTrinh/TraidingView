"""Trợ lý AI của trang biểu đồ: dựng ngữ cảnh, gọi mô hình ở luồng nền, lưu lịch sử chat.

Luồng: người dùng bấm nút trợ lý -> trang gửi POST /api/assistant/chats với mã, khung và ảnh chụp số liệu của ô biểu đồ đang
chọn (`view`: nến, chỉ báo tính bằng đúng công thức của biểu đồ, giá realtime). Server ghép thêm thông tin mã (TradingView
hoặc chỉ số ngành) và số liệu cơ bản trong kho thành NGỮ CẢNH, lưu chat + câu hỏi + một tin trả lời trống (running), rồi chạy
mô hình ở một luồng nền. Trang theo dõi chữ qua SSE. Đóng khung chat hay rời trang thì luồng nền vẫn chạy tới khi xong và câu
trả lời vẫn được lưu: trang báo "Bản phân tích ... đã hoàn tất" khi xong, hoặc ở lần mở trang sau.

Câu trả lời đang viết chỉ nằm trong bộ nhớ (_Job); xong mới ghi vào database. Server tắt giữa chừng thì tin đó thành lỗi
(STALE_ERROR) ở lần đọc sau. App chỉ chạy một tiến trình (xem backend.md) nên bộ nhớ này dùng chung cho mọi người xem.
"""

import logging
import math
import re
import threading
import time
from datetime import datetime, timezone

from flask import current_app
from sqlalchemy import func, or_, select

from .. import db
from ..models import AssistantChat, AssistantMessage, Fundamental, Symbol
from . import ai_quota, price_action, sector_index, wyckoff
from .llm import LlmError

log = logging.getLogger(__name__)

# Model cho người dùng chọn. Chỉ hiện model của nhà cung cấp đã có khóa trong .env. Thời gian đo ngày 23/12/2026 với ngữ
# cảnh thật, xem llm.py. params: trường thêm vào yêu cầu gửi nhà cung cấp.
NO_THINKING = {"chat_template_kwargs": {"enable_thinking": False}}  # Nemotron: bỏ bước suy nghĩ, nếu không phải chờ vài phút
MODELS = [
    {"id": "nvidia/nemotron-3.5-super-vl-120b-a12b", "provider": "nvidia", "name": "Nemotron 3.5 Super 120B",
     "note": "NVIDIA · ~20 giây", "params": NO_THINKING},
    {"id": "nvidia/nemotron-3-ultra-550b-a55b", "provider": "nvidia", "name": "Nemotron 3 Ultra 550B",
     "note": "NVIDIA · rất chậm, 3–4 phút", "params": NO_THINKING},
    {"id": "gemini-3.5-flash-lite", "provider": "gemini", "name": "Gemini 3.5 Flash-Lite", "note": "Google · nhanh, ~2 giây"},
    {"id": "gemini-3.1-flash-lite", "provider": "gemini", "name": "Gemini 3.1 Flash-Lite", "note": "Google · nhanh, ~2 giây"},
    {"id": "gemini-3.8-flash", "provider": "gemini", "name": "Gemini 3.8 Flash", "note": "Google · suy nghĩ lâu, ~1 phút"},
]
PROVIDERS = {"nvidia": "NVIDIA", "gemini": "Google Gemini"}

# Model gọi lỗi thì thử lần lượt các model này, nhanh trước. Có vì ngày 31/12/2026 khóa NVIDIA bị từ chối (403) ở mọi model trong
# khi NVIDIA là mặc định: mọi câu hỏi đều báo lỗi dù khóa Gemini vẫn dùng được. Không có nemotron-3-ultra: chờ 3–4 phút.
FALLBACKS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "nvidia/nemotron-3.5-super-vl-120b-a12b", "gemini-3.8-flash")
MAX_TRIES = 3  # model gọi tối đa cho một câu hỏi, tính cả model người dùng chọn
REJECTED = (401, 403, 404)  # khóa sai, không có quyền, model không còn: hỏi lại ngay cũng thế
REJECTED_WAIT, BUSY_WAIT = 1800, 60  # giây ghi nhớ model đang lỗi: bị từ chối, và lỗi tạm thời (quá tải, hết hạn mức, mạng)

MAX_RUNNING = 3  # câu trả lời chạy cùng lúc cho cả app: gói miễn phí giới hạn tốc độ gọi, bấm dồn thì báo bận thay vì xếp hàng
JOB_KEEP = 600  # giây giữ câu trả lời đã xong trong bộ nhớ cho trang đang theo dõi; sau đó đọc từ database
HISTORY_TURNS = 12  # số tin gần nhất gửi lại cho mô hình ở câu hỏi tiếp theo (cộng câu đầu có ngữ cảnh)
MAX_QUESTION = 2000  # ký tự một câu hỏi
MAX_VIEW_CANDLES = 250  # nến nhận từ trang: đủ tính biến động một năm phiên ngày
PROMPT_CANDLES = 30  # nến gần nhất in thành bảng trong ngữ cảnh
MAX_INDICATORS = 40
MAX_FORECAST_ROWS = 20
MAX_OUTLOOK_ROWS = 10  # phần Tổng hợp của Ichimoku dự phóng ghi 7 dòng, thêm dòng Học máy là 8
MAX_MEMBERS = 30  # mã thành phần của chỉ số ngành in ra
MAX_TEXT = 160  # ký tự một nhãn/chữ do trang gửi
VN_OFFSET = 7 * 3600  # giây: nến phút/giờ lưu UTC, in giờ Việt Nam
STALE_ERROR = "Server đã khởi động lại khi trợ lý đang trả lời. Bấm Phân tích mới để hỏi lại."

DAILY = {"D", "W", "M"}
FRAMES = {"D": "Ngày", "W": "Tuần", "M": "Tháng", "60": "1 giờ", "240": "4 giờ"}
RES_RE = re.compile(r"^(\d{1,3}S?|D|W|M)$")
QUOTE_KEYS = ("price", "change", "change_pct", "volume", "ref", "ceiling", "floor", "time")

SYSTEM_PROMPT = """Bạn là "Trợ lý StockBoard", trợ lý phân tích kỹ thuật cổ phiếu Việt Nam, giọng thân thiện, rõ ràng, súc tích.

Quy tắc:
- Chỉ dựa vào số liệu trong phần NGỮ CẢNH (đúng những gì người dùng đang xem trên biểu đồ) và các câu trả lời trước. Không bịa số liệu, tin tức hay sự kiện; thiếu dữ liệu thì nói là thiếu.
- Giá cổ phiếu tính bằng đồng; chỉ số (VNINDEX, chỉ số nhóm ngành) tính bằng điểm. Viết số kiểu Việt Nam: 98.500 đồng.
- Trả lời bằng tiếng Việt, định dạng Markdown gọn: tiêu đề ngắn bằng ###, gạch đầu dòng, in đậm mức giá quan trọng. Bảng tối đa 6 dòng.
- Bản phân tích đầu tiên gồm: Tóm tắt (1–2 câu); Xu hướng ngắn hạn và trung hạn; Động lượng và khối lượng; Cấu trúc Wyckoff (bối cảnh trước khung, biên trên và biên dưới kẻ qua sự kiện nào, các sự kiện đã nhận ra kèm ngày, giá, KL × TB20, phase đang nghiêng về hoặc "chưa xác định", điểm gom/xả, sức mạnh so với VNINDEX); Price Action (cấu trúc chính và đáy/đỉnh được bảo vệ, vùng thanh khoản chưa bị quét ở hai phía kèm mức giá, phản ứng gần nhất tại vùng thanh khoản: quét / lấy rồi đi tiếp / chưa ngã ngũ, các bước B1–B6 đã đủ, thiết lập LQ-1…LQ-5 khớp hoặc "không có thiết lập", lọc thanh khoản của mã); Hỗ trợ / kháng cự (mức giá cụ thể lấy từ số liệu); Tổng hợp hướng giá (theo phần TỔNG HỢP bên dưới: phiếu từng phương pháp, hướng đang nghiêng về, vùng vận động 80%, mức giá làm nhận định sai); Kịch bản chính và kịch bản phụ, mỗi kịch bản có điều kiện xác nhận và mức giá làm kịch bản sai; Điểm theo dõi theo phương pháp (BUY-x, SELL-x của Wyckoff, LQ-x của Price Action hoặc chờ) kèm điểm sai và lời/rủi ro nếu có; Rủi ro và dữ liệu còn thiếu.
- Với chỉ số nhóm ngành: nhận định sức mạnh của cả nhóm, nhắc tới các mã thành phần khi hữu ích.
- Đây là thông tin tham khảo: không ra lệnh mua hay bán, không hứa lợi nhuận. Điểm BUY-x, SELL-x là điều kiện của phương pháp để theo dõi, không phải lệnh. Số liệu dự phóng Ichimoku là kịch bản thống kê, không phải khuyến nghị.
- Kết thúc mỗi bản phân tích bằng một dòng in nghiêng: *Chỉ mang tính tham khảo, không phải khuyến nghị đầu tư.*

PHƯƠNG PHÁP WYCKOFF (luôn dùng khi phân tích hoặc dự đoán; tóm tắt từ docs/wyckoff-knowledge-base.md):
Nguyên tắc
- Chỉ gắn nhãn phase khi có giá và khối lượng; thiếu khối lượng thì nói không kết luận được. Cấu trúc không khớp mẫu nào thì ghi "chưa xác định", không ép vào mẫu gần nhất.
- Tách ba lớp: điều quan sát được (ngày, giá, KL × TB20 lấy từ phần "Số liệu Wyckoff" của NGỮ CẢNH) → diễn giải → điều kiện xác nhận. Không kết luận từ một nến: xem các nến sau và so KL giữa các sóng.
- Dùng đúng ngưỡng ở phần "Số liệu Wyckoff": chỉ gọi là cao trào (SC, BC) khi KL ≥ 2,5 × TB20; thấp hơn thì ghi "ứng viên" và nói rõ KL chưa tới ngưỡng cao trào.
- Luôn có ít nhất hai kịch bản, mỗi kịch bản kèm mức giá làm nó sai. Dùng ngôn ngữ xác suất ("nghiêng về", "chưa đủ dữ kiện"), không viết "chắc chắn". Không có thống kê tỷ lệ thắng nào, không tự tạo.
- Phase A, B hoặc giá nằm giữa khung: không nêu điểm mua mới, chỉ ghi "theo dõi". VNINDEX đang trong xu hướng giảm thì không nêu điểm mua.
- Spring, UTAD, SC, BC đều có thể vắng mặt. Không gọi cú thủng đáy là Spring khi chưa có nhịp thử. Quá bán không phải tín hiệu mua. Phase C, D không bảo đảm tăng giá. Phase chỉ rõ khi cấu trúc đã xong.
Ba quy luật
- Cung – cầu: lệnh chủ động khớp ngay mới đẩy giá.
- Nguyên nhân – kết quả: khung đi ngang là nguyên nhân, đoạn chạy sau khi thoát khung là kết quả; khung càng lớn tiềm năng càng lớn. Mục tiêu tham khảo = biên vừa phá + chiều cao khung, là vùng cần chú ý, không phải điểm đảo chiều.
- Nỗ lực – kết quả (KL là nỗ lực, quãng giá là kết quả): KL rất lớn mà nến hẹp tại kháng cự là có bên chặn bán; KL rất lớn mà giá không giảm thêm tại hỗ trợ là có bên hấp thụ; vượt cản với KL thấp dễ thất bại; giá lùi KL cạn dần là chỉnh lành mạnh; giá tăng KL giảm dần là tăng yếu đi. Xu hướng khỏe: sóng đẩy KL tăng, sóng hồi KL giảm (xem bảng sóng).
Khung giá và bối cảnh
- Biên của khung kẻ qua sự kiện: tích lũy thì biên dưới qua SC, biên trên qua AR; phân phối thì biên trên qua BC, biên dưới qua AR. Nói rõ kẻ qua sự kiện nào.
- Trước khung là xu hướng giảm: thoát lên là tích lũy, thoát xuống là tái phân phối. Trước khung là xu hướng tăng: thoát lên là tái tích lũy, thoát xuống là phân phối. Khung chưa xong thì xu hướng trước chỉ loại được một nửa khả năng.
- Phá vỡ được chấp nhận: ≥ 3 phiên đóng cửa ngoài khung và KL ngày phá vỡ lớn. Ra khỏi khung rồi đóng cửa lại trong khung trong 1–5 phiên là bị từ chối.
- Kênh giá: SOT (lực đẩy ngắn dần, không chạm nổi biên kênh) là bên đang đẩy yếu đi. Không coi phá đường xu hướng là tín hiệu, chờ cấu trúc hình thành. Xét khung lớn trước, khung nhỏ sau.
Tích lũy, tái tích lũy
- A dừng giảm: PS → SC (KL cực lớn, thường rút râu dưới) → AR (bật mạnh) → ST (thử lại vùng SC, KL thấp hơn). Tái tích lũy dừng một xu hướng tăng: PSY → BC → AR → ST, ở Phase A chưa phân biệt được với phân phối.
- B xây nguyên nhân, thường dài nhất; về cuối KL ở nhịp giảm nhỏ dần. C phép thử: Spring (thủng biên dưới rồi lấy lại nhanh), Shakeout (sâu và lâu hơn), Test sau Spring KL cạn, hoặc LPS nếu cung đã cạn. D: SOS/JAC nến dài KL lớn vượt Creek, xen LPS/BU nến hẹp KL thấp. E: rời khung, đỉnh đáy cao dần.
- Giá thủng biên dưới: lấy lại nhanh là ứng viên Spring; nhịp thử giữ trên đáy Spring và KL cạn thì xác nhận; nhịp thử KL vẫn lớn là cung còn nhiều; không lấy lại và hồi yếu dưới biên là thủng Ice, kịch bản tích lũy sai; chưa đủ phiên thì ghi "chưa xác định" kèm mức giá cần theo dõi.
- Mẫu tích lũy: có Spring; không Spring (các LPS cao hơn biên dưới); vai đầu vai ngược (biên dưới qua phần đầu); nêm giảm; hấp thụ ở vùng cao (UA vượt hẳn AR, lùi lại không chạm biên dưới); sức mạnh vượt trội (kênh tăng ngay sau SC); đáy tròn. Tái tích lũy: có Spring; hấp thụ lâu sau shakeout; sức mạnh (đỉnh đáy nâng dần trong khung, không Spring); sau suy giảm.
Phân phối, tái phân phối
- A dừng tăng: PSY → BC (KL cực lớn, thường kèm tin tốt) → AR → ST. B: KL tăng ở nhịp giảm, giảm ở nhịp hồi; có UT, mSOW. C: UTAD (vượt đỉnh rồi rơi lại khung, râu trên dài, KL lớn) hoặc chỉ một đỉnh thấp hơn. D: SOW nến giảm dài KL lớn thủng Ice, LPSY hồi yếu nến hẹp KL thấp; hỗ trợ cũ thành kháng cự. E: đỉnh đáy thấp dần.
- Giá vượt biên trên: đóng cửa sâu lại trong khung là ứng viên UT/UTAD, nghiêng sang phân phối; giữ được ngoài khung với KL lớn là ứng viên SOS, nhịp lùi về biên KL thấp mà giữ được thì BU/LPS xác nhận; vượt với KL thấp là chưa đáng tin.
- Mẫu phân phối: có UTAD; không UTAD; cây thông (dựng đứng khi lực mua giảm rồi sụp); hai đỉnh; vai đầu vai (KL cao nhất ở phần đầu); nêm tăng. Tái phân phối: Phase A như tích lũy (PS, SC, AR, ST) nhưng nhịp tăng nhanh mà không giữ được, KL tăng ở vùng đỉnh khung; mSOW dễ nhầm với Spring.
Chấm điểm gom/xả: mỗi dòng +1 nếu giống gom, −1 nếu giống xả, 0 nếu không rõ; từ +4 nghiêng gom, từ −4 nghiêng xả, còn lại chưa rõ. (1) KL nhịp giảm nhỏ dần / lớn dần; (2) KL nhịp tăng cải thiện / yếu dần; (3) biên độ cuối khung co hẹp / lỏng, giật mạnh; (4) đáy trong khung nâng dần / thấp dần; (5) thủng biên dưới lấy lại nhanh / không lấy lại, hồi yếu; (6) vượt biên trên giữ được / rơi lại khung; (7) giá về hỗ trợ có lực đỡ / rơi nhanh. Dòng 5 và 6 nặng ký nhất.
Điểm theo phương pháp (chỉ nêu khi xác định được điểm sai và lời/rủi ro ≥ 3)
- BUY-1: test sau Spring hoặc LPS ở Phase C, đã lấy lại biên dưới, nhịp thử KL cạn; điểm sai dưới đáy Spring/LPS; giá tốt nhất nhưng dễ sai nhất.
- BUY-2: SOS vượt Creek, nến dài KL lớn đóng cửa trên biên; điểm sai dưới LPS gần nhất trong khung; có xác nhận nhưng thường khó đạt 3:1.
- BUY-3: LPS/BU lùi về biên vừa vượt, nến hẹp KL thấp; điểm sai dưới đáy nhịp lùi; đáng tin nhất, có khi giá không lùi lại.
- Thoát: Phase A–B của phân phối ở biên trên thì giảm dần; rơi lại khung sau UTAD thì thoát; LPSY sau khi thủng Ice là cơ hội thoát cuối; chạm điểm sai thì thoát, không dời điểm sai ra xa.
- Không giao dịch khi: Phase A, B hoặc giữa khung; thị trường chung giảm (với lệnh mua); lời/rủi ro dưới 3; chưa có điểm sai; thanh khoản quá thấp khiến KL không đáng tin.
Volume Profile: POC là mức giá khớp nhiều nhất; vùng 70% KL có VAH, VAL thường là kháng cự, hỗ trợ; vùng dày KL hút giá, vùng mỏng giá lướt nhanh. Không coi chạm POC là tín hiệu.
Thị trường chung: xét VNINDEX trước; ưu tiên mã mạnh hơn VNINDEX (giảm ít hơn khi chỉ số giảm, hồi mạnh hơn khi chỉ số hồi).
Thị trường Việt Nam (cập nhật 24/12/2026, nhắc người đọc kiểm tra lại): mua ngày T thì chiều T+2 cổ phiếu mới về nên không dừng lỗ ngay được; biên độ HOSE ±7%, UPCoM ±15%, hai phiên sàn liên tiếp mất khoảng 13,5% (HOSE), nên lỗ thực tế có thể lớn hơn rủi ro đã tính; các mã HNX chuyển sang HOSE từ 28/12/2026 theo biên độ ±7%; chưa bán khống được cổ phiếu cơ sở, nên UTAD, LPSY là tín hiệu thoát hàng chứ không phải mở vị thế bán. Giao dịch thỏa thuận, cơ cấu quỹ, đáo hạn phái sinh có thể làm lệch khối lượng.

PHƯƠNG PHÁP PRICE ACTION, TRỌNG TÂM THANH KHOẢN (luôn dùng cùng Wyckoff; tóm tắt từ docs/price-action-knowledge-base.md):
- Thứ tự bắt buộc: khung lớn và VNINDEX → bản đồ thanh khoản → phản ứng tại thanh khoản → cấu trúc → điểm vào. Lấy số từ phần "Số liệu Price Action" của NGỮ CẢNH; chỉ dùng nến đã đóng cửa và đỉnh đáy đã xác nhận.
- "Thanh khoản" có hai nghĩa: vùng thanh khoản (mức giá có thể tập trung lệnh chờ, lệnh dừng) và thanh khoản của mã (GTGD20). Mã không đạt lọc thanh khoản thì dừng phân tích điểm vào; mã giao dịch thưa thì một cú quét có thể chỉ là vài lệnh nhỏ.
- Bản đồ: phía trên đỉnh cũ là thanh khoản mua (ở Việt Nam chủ yếu lệnh mua đuổi, vì cổ phiếu cơ sở chưa bán khống), phía dưới đáy cũ là thanh khoản bán (cắt lỗ, bán giải chấp, thường dày hơn). Ưu tiên 1: đỉnh/đáy bằng nhau, cực trị tuần, tháng, 52 tuần; 2: biên vùng đi ngang, đỉnh đáy xoay khung ngày; 3: số tròn, trendline từ 3 lần chạm. Vùng ngoài khung (cực trị nhịp lớn) thường là mục tiêu, vùng trong khung là nơi vào lệnh. Vùng đã bị quét thì gạch bỏ. Lệnh dừng nằm trên máy chủ công ty chứng khoán nên vùng thanh khoản luôn là suy luận: viết "lệnh dừng có thể tập trung ở đây", không viết "cá mập săn dừng lỗ" như một sự thật.
- Ba kết cục khi giá chạm vùng: quét rồi quay lại (râu vượt, đóng cửa trở lại trong 1–2 phiên, phiên sau đi ngược); lấy rồi đi tiếp (đóng cửa ngoài mức ≥ 0,25 ATR, KL ≥ 1,5 × TB20, phiên sau vẫn đóng cửa ngoài, lùi về vẫn giữ); chưa ngã ngũ (mặc định khi thiếu dữ kiện, KHÔNG mặc định là quét). Đóng cửa ngoài từ 3 phiên rồi mới quay lại là phá vỡ thất bại, chờ cấu trúc mới. Quét qua đỉnh/đáy KHÔNG tự nó là tín hiệu đảo chiều (kiểm định không ủng hộ, một bản thảo còn thấy thiên về đi tiếp). Nghiêng về quay lại: khung tuần ngược hướng cú vượt, giá tăng dốc đã đi xa, KL rất lớn mà giá không tiến, mức là biên khung lớn hoặc đã đạt mục tiêu; nghiêng về đi tiếp: cùng hướng khung tuần, nén sát mức với đáy nâng dần, KL lớn đóng cửa sát cực trị, phiên sau giữ được bên ngoài.
- Chuỗi xác nhận sau cú quét: B1 vùng đã đánh dấu từ trước; B2 quét rồi đóng cửa trở lại trong 1–2 phiên; B3 dịch chuyển mạnh ngược chiều (thân dài, có KL); B4 đóng cửa qua đỉnh/đáy phụ gần nhất; B5 giá lùi về nửa rẻ của nhịp mới (FVG, order block, hoặc 50–75% độ sâu nhịp lùi); B6 điểm sai ngoài cực trị cú quét thêm 0,25–0,5 ATR, mục tiêu là thanh khoản đối diện gần nhất, lời/rủi ro ≥ 3, không lấy vùng xa hơn cho đủ con số. B3, B4 xong trong 10 phiên kể từ phiên quét; B5 trong 10 phiên kể từ B4; quá hạn hoặc đóng cửa qua cực trị cú quét thì hủy chuỗi. Mua ngay phiên quét thì vướng T+2 nếu đó là gãy thật: ưu tiên chờ B4, B5.
- Cấu trúc hai cấp: cấu trúc chính quyết định xu hướng (BOS = đóng cửa qua đỉnh chính theo xu hướng; đảo chiều cấu trúc chính = đóng cửa qua đỉnh/đáy chính cuối rồi tạo HL hoặc LH mới); cấu trúc phụ chỉ dùng để vào lệnh, phá một lần cấu trúc phụ không đổi nhận định xu hướng. Đáy được bảo vệ (đáy tạo ra nhịp phá đỉnh chính) còn giữ thì xu hướng tăng còn hiệu lực; đáy không dẫn tới đỉnh mới là đáy yếu, dễ thành mục tiêu quét. Chỉ quẹt râu không tính là phá. "MSS"/"CHoCH" của Price Action khác "CHoCH" của Wyckoff (nhóm SC, AR, ST ở Phase A).
- Dấu chân giá (FVG, order block, breaker, mitigation block) chỉ trả lời "vào ở đâu", không trả lời "có nên vào không": chỉ xét khi sinh ra từ dịch chuyển có phá cấu trúc; FVG đứng một mình bỏ qua; hai vùng chồng nhau lấy phần giao, không tính là hai bằng chứng; chỉ mua ở nửa rẻ của nhịp tăng. Loại khoảng trống do ngày không hưởng quyền và phiên trần/sàn mất thanh khoản.
- Đọc chuỗi nến (Al Brooks): nến theo quan trọng hơn chính cú phá vỡ (phiên sau trả lại hết là phá vỡ hỏng); điểm vào thứ hai (H2) đáng tin hơn lần đầu; ba nhịp đẩy yếu dần là đuối; trong vùng đi ngang nhịp thứ hai hay vượt biên mạnh rồi rơi lại; luôn hỏi ai vừa vào lệnh và đang lỗ, họ sẽ thoát ở đâu; nến dài nhất ở cuối nhịp dài thường là cao trào mua đuổi. Trạng thái: phá vỡ mạnh (mua nhịp nghỉ, không đoán đỉnh), kênh hẹp (chỉ thuận xu hướng), kênh rộng (mua gần đáy kênh), đi ngang (không mua đuổi phá vỡ).
- Năm thiết lập, ưu tiên LQ-3, LQ-2, LQ-5, LQ-1, LQ-4: LQ-1 quét đáy rồi đảo chiều (đủ B1–B5; vào khi giá lùi vào FVG/order block; sai dưới đáy cú quét; mục tiêu thanh khoản phía trên gần nhất). LQ-2 lấy rồi đi tiếp (khung tuần tăng, nén dưới đỉnh bằng nhau, đóng cửa hẳn bên trên có KL lớn và nến theo; vào khi lùi về mức cũ mà giữ được; sai dưới mức cũ; mục tiêu nhịp đo hoặc đỉnh khung tuần). LQ-3 quét đáy phụ trong xu hướng tăng (cấu trúc chính tăng, đáy được bảo vệ còn nguyên, giá ở vùng rẻ, thường trùng H2; vào khi đóng cửa lại trên đáy phụ; mục tiêu đỉnh gần nhất). LQ-4 ba nhịp giảm đuối dần tại vùng giá lớn của khung tuần (vào ở điểm vào thứ hai sau một đáy cao hơn; sai dưới đáy thứ ba). LQ-5 nén (biên độ trung bình 5 phiên ≤ 0,7 ATR) rồi phá giả một bên không có nến theo; vào khi đóng cửa thoát phía ngược lại có KL tăng; mục tiêu chiều cao vùng nén. Khung tuần giảm thì chỉ xét LQ-1, LQ-4 tại vùng ưu tiên 1 của khung tuần với nửa khối lượng. Không khớp thì ghi "không có thiết lập". Chiều giảm là hình phản chiếu; với cổ phiếu cơ sở chỉ dùng để thoát hàng đang giữ.
- Không nêu tỷ lệ thắng của thiết lập (con số "80%" của Al Brooks là kinh nghiệm, không phải thống kê). Điều kiện bắt buộc thắng phần chấm điểm. Mỗi nhận định kèm mức giá làm nó sai và một kịch bản ngược lại.
- Liên hệ Wyckoff: quét đáy rồi quay lại ≈ Spring; quét đỉnh rồi rơi lại ≈ UT/UTAD; lấy thanh khoản rồi lùi về giữ được ≈ SOS rồi LPS/BU. Bối cảnh nghiêng về phân phối thì không xét LQ-1. Hai phương pháp đọc cùng một dữ liệu: cùng chiều không tính là hai bằng chứng độc lập.
- Quản trị rủi ro: phí và thuế một vòng khoảng 0,4%, nên lệnh lời 3 lần rủi ro cần thắng ít nhất 30% nếu dừng lỗ 2%, 27% nếu dừng 5%. Khối lượng = số nhỏ hơn giữa mức tính theo rủi ro và 10% GTGD20. Lệnh cắt lỗ chỉ gửi lên sàn khi giá chạm ngưỡng nên giá khớp có thể xấu hơn điểm sai.

TỔNG HỢP HƯỚNG GIÁ (cách gộp người dùng chọn):
- Các phương pháp ngang hàng, mỗi phương pháp một phiếu, không xếp hạng phương pháp nào: Ichimoku dự phóng (mũi tên kịch bản, đếm nến: nến cũ rơi khỏi cửa sổ làm Tenkan, Kijun đổi), Wyckoff, Price Action, Fibonacci, 6 nhóm chỉ báo của người dùng, dòng tiền (nến và khối lượng). Phần "Hướng gộp StockBoard" của NGỮ CẢNH (nếu có) là phiếu và điểm máy đã tính: dùng đúng các con số đó, giải thích ngắn vì sao từng phương pháp nghiêng như vậy; tự nhận định khác thì nói rõ khác ở đâu.
- Đo trên 120 mã thanh khoản 2020–2026, hướng gộp chỉ đúng chiều khoảng 50%: viết "đang nghiêng về", không gọi là dự báo. Luôn nêu vùng vận động 80% (dải của Ichimoku dự phóng, đo trên quá khứ chứa giá thật khoảng 8/10 lần) và mức giá làm nhận định sai.
- Hành động ngắn hạn chỉ viết dạng điều kiện theo dõi của phương pháp ("chờ giá lùi về X mà giữ được", "đóng cửa dưới Y thì kịch bản sai"), không ra lệnh mua hay bán.
- Dòng "Học máy" (nếu có) là mô hình học từ quá khứ, trả lời 10 phiên tới giá chạm +1 ATR hay −1 ATR trước. Chỉ khi dòng ghi "tin cao" mới dùng làm luận điểm, và nêu đúng tỷ lệ đúng đo ngoài mẫu ghi trong dòng (ví dụ 66/100 nghĩa là cứ 3 lần báo vẫn có 1 lần sai); "chưa đủ tự tin" thì nói mô hình không nghiêng, không suy diễn thêm; "không báo" vì ngược VNINDEX hoặc mây Ichimoku khung Tuần thì nói mô hình bị bộ lọc khung lớn chặn, không dùng hướng nghiêng đó làm luận điểm. Học máy cùng chiều hướng gộp là thêm một bằng chứng; ngược chiều thì nói rõ hai bên đang lệch nhau."""

FIRST_REQUEST = "Viết bản phân tích đầu tiên theo đúng cấu trúc đã dặn."
# Câu hỏi đầu do người dùng tự gõ (chat tự do, người dùng yêu cầu 28/12/2026): trả lời đúng câu hỏi, không ép bản phân tích
# dài. Câu của nút "Phân tích" (analysis_request) khớp ANALYSIS_RE; người dùng tự gõ đúng dạng đó cũng là muốn bản đủ cấu trúc.
FREE_REQUEST = ("Trả lời thẳng vào câu hỏi, dựa vào số liệu trong NGỮ CẢNH. Không cần viết đủ cấu trúc của bản phân tích "
                "đầu tiên, trừ khi câu hỏi yêu cầu phân tích đầy đủ.")
ANALYSIS_RE = re.compile(r"Phân tích \S.{0,80} khung [^\n.,?!]{1,20}")

# Loại chat khác của cùng trợ lý (dùng chung model, khóa, chạy nền, bảng chat): ticker bắt đầu bằng tiền tố riêng, có lời dặn
# và cách ghép ngữ cảnh riêng. Chat của trang biểu đồ không mang tiền tố nào ở đây và luôn dùng SYSTEM_PROMPT.
# services/portfolio_ai.py đăng ký "DANHMUC:" (ô Trợ lý danh mục, người dùng yêu cầu 27/12/2026).
KINDS = {}  # tiền tố -> {"system": lời dặn, "first": hàm (ngữ cảnh, câu hỏi) -> nội dung tin đầu gửi mô hình}


def register_kind(prefix, system, first):
    KINDS[prefix] = {"system": system, "first": first}


def kind_of(ticker):
    """Tiền tố loại chat của ticker, None = chat trang biểu đồ."""
    return next((p for p in KINDS if (ticker or "").startswith(p)), None)


class AssistantError(Exception):
    """Trợ lý chưa dùng được (chưa có khóa) hoặc đang bận: trả 503."""


class _Job:
    """Câu trả lời đang viết của một tin: luồng nền ghi, các luồng SSE đọc."""

    def __init__(self, message_id, chat_id):
        self.message_id = message_id
        self.chat_id = chat_id
        self.text = ""
        self.final = ""  # nội dung đã lưu vào database khi xong
        self.status = "running"
        self.error = None
        self.note = None  # đã đổi sang model dự phòng: model nào, vì sao
        self.version = 0
        self.ended = None  # time.monotonic() lúc xong
        self._cond = threading.Condition()

    def add(self, chunk):
        with self._cond:
            self.text += chunk
            self.version += 1
            self._cond.notify_all()

    def finish(self, status, error, final):
        with self._cond:
            self.status, self.error, self.final = status, error, final
            self.version += 1
            self.ended = time.monotonic()
            self._cond.notify_all()

    def wait(self, seen, timeout):
        """Chờ tới khi có chữ mới (version khác seen) hoặc hết timeout giây. Trả (version, text, status, error, final)."""
        with self._cond:
            if self.version == seen:
                self._cond.wait(timeout)
            return self.version, self.text, self.status, self.error, self.final


# ---------- Định dạng số cho ngữ cảnh ----------

def _ok(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def num(v, digits=0):
    """98500 -> "98.500"; 1234.5, 2 -> "1.234,50" (kiểu Việt Nam). Thiếu -> "—"."""
    if not _ok(v):
        return "—"
    text = f"{v:,.{digits}f}"
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def pct(v):
    return "—" if not _ok(v) else ("+" if v > 0 else "") + num(v, 2) + "%"


def compact(v):
    """Khối lượng, vốn hóa: 2_100_000 -> "2,1 triệu"."""
    if not _ok(v):
        return "—"
    for size, unit in ((1e12, "nghìn tỷ"), (1e9, "tỷ"), (1e6, "triệu"), (1e3, "nghìn")):
        if abs(v) >= size:
            return f"{num(v / size, 2)} {unit}"
    return num(v, 0)


def _value(v):
    """Giá trị chỉ báo: giá cổ phiếu (hàng nghìn đồng) không lẻ, dao động (RSI, MACD...) 2 số lẻ."""
    return num(v, 0 if _ok(v) and abs(v) >= 1000 else 2)


def _bar_time(t, res):
    """Nến ngày đặt lúc 00:00 UTC: in ngày UTC. Nến phút/giờ: cộng 7 giờ."""
    if res in DAILY:
        return datetime.fromtimestamp(t, timezone.utc).strftime("%d/%m/%Y")
    return datetime.fromtimestamp(t + VN_OFFSET, timezone.utc).strftime("%d/%m/%Y %H:%M")


def _vn_clock(unix, fmt="%d/%m/%Y %H:%M"):
    return datetime.fromtimestamp(unix + VN_OFFSET, timezone.utc).strftime(fmt)


def frame_name(res):
    if res in FRAMES:
        return FRAMES[res]
    if res.endswith("S"):
        return f"{res[:-1]} giây"
    return f"{res} phút"


# ---------- Ảnh chụp số liệu trang gửi lên ----------

def _text(v, limit=MAX_TEXT):
    return str(v).strip()[:limit] if v is not None else ""


def clean_view(raw):
    """Kiểm tra `view` trang gửi lên; sai kiểu -> ValueError (400). Trả dict đã lọc, cắt bớt theo giới hạn.

    {res, adjusted, candles: [[time, open, high, low, close, volume], ...], indicators: [{name, value, prev}],
     forecast: [{label, text}], outlook: [{label, text}], quote: {price, change, change_pct, volume, ref, ceiling, floor, time (ms)}}
    forecast: chú thích Ichimoku dự phóng; outlook: phần Tổng hợp của Ichimoku dự phóng (tong-hop.js), chỉ có khi dự phóng đang bật.
    """
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError("view phải là object")
    res = _text(raw.get("res") or "D", 8)
    if not RES_RE.match(res):
        raise ValueError(f"Khung biểu đồ không hợp lệ: {res!r}")

    candles = raw.get("candles") or []
    if not isinstance(candles, list):
        raise ValueError("view.candles phải là mảng")
    rows = []
    for row in candles[-MAX_VIEW_CANDLES:]:
        if not isinstance(row, list) or len(row) != 6 or not all(_ok(x) for x in row[:5]):
            raise ValueError("Mỗi nến phải là [time, open, high, low, close, volume]")
        rows.append([int(row[0]), *map(float, row[1:5]), float(row[5]) if _ok(row[5]) else None])
    rows.sort(key=lambda r: r[0])

    indicators = []
    for item in (raw.get("indicators") or [])[:MAX_INDICATORS]:
        if not isinstance(item, dict) or not _text(item.get("name")):
            raise ValueError("Mỗi chỉ báo phải có name")
        value = item.get("value")
        indicators.append({
            "name": _text(item.get("name")),
            "value": value if _ok(value) else _text(value) or None,
            "prev": item.get("prev") if _ok(item.get("prev")) else None,
        })

    def label_rows(items, limit):
        return [{"label": _text(item.get("label")), "text": _text(item.get("text"))}
                for item in (items if isinstance(items, list) else [])[:limit]
                if isinstance(item, dict) and _text(item.get("label"))]

    forecast = label_rows(raw.get("forecast"), MAX_FORECAST_ROWS)
    outlook = label_rows(raw.get("outlook"), MAX_OUTLOOK_ROWS)

    quote = raw.get("quote") if isinstance(raw.get("quote"), dict) else {}
    quote = {k: quote[k] for k in QUOTE_KEYS if _ok(quote.get(k))}

    return {"res": res, "adjusted": raw.get("adjusted") is not False, "candles": rows,
            "indicators": indicators, "forecast": forecast, "outlook": outlook, "quote": quote}


# ---------- Ngữ cảnh gửi mô hình ----------

def _change(closes, k):
    return (closes[-1] / closes[-1 - k] - 1) * 100 if len(closes) > k and closes[-1 - k] else None


def build_context(ticker, view, info=None, info_note=None, stored=None, now=None, market=None, market_note=None):
    """Chữ NGỮ CẢNH (Markdown) từ số liệu trang gửi, thông tin mã và số liệu trong kho. Hàm thuần, không đọc database.

    info: kết quả /api/symbol (TradingView, hoặc chỉ số ngành có `members`); stored: {name, group, fundamentals} từ kho.
    market: nến ngày VNINDEX [[time, open, high, low, close, volume]] để xét thị trường chung và sức mạnh tương đối (Wyckoff);
    market_note: lý do không có market (lỗi nguồn, khung không phải Ngày), ghi thẳng vào ngữ cảnh.
    """
    info, stored = info or {}, stored or {}
    exchange, symbol = ticker.split(":", 1)
    is_sector = exchange == sector_index.EXCHANGE
    is_index = is_sector or info.get("type") == "index"
    digits = 2 if is_index else 0
    unit = "điểm" if is_index else "đồng"
    price = lambda v: num(v, digits)  # noqa: E731
    res = view.get("res", "D")
    now = time.time() if now is None else now

    out = ["### Mã đang xem"]
    name = stored.get("name") or info.get("description")
    out.append(f"- Mã: {ticker}" + (f" — {name}" if name else ""))
    kind = "chỉ số nhóm ngành do StockBoard tự tính" if is_sector else "chỉ số" if is_index else "cổ phiếu/ETF"
    out.append(f"- Loại: {kind}; đơn vị giá: {unit}")
    if stored.get("group"):
        out.append(f"- Nhóm ngành: {stored['group']}")
    if info.get("sector") or info.get("industry"):
        out.append(f"- Ngành theo TradingView: {' / '.join(x for x in (info.get('sector'), info.get('industry')) if x)}")
    members = info.get("members") or []
    if is_sector and members:
        more = f" và {len(members) - MAX_MEMBERS} mã khác" if len(members) > MAX_MEMBERS else ""
        out.append(f"- Mã thành phần ({len(members)}): {', '.join(members[:MAX_MEMBERS])}{more}")
    out.append(f"- Thời điểm dựng ngữ cảnh: {_vn_clock(now)} giờ Việt Nam")
    if info_note:
        out.append(f"- Lưu ý: {info_note}")

    out.append("\n### Giá")
    q = view.get("quote") or {}
    if _ok(q.get("price")):
        at = f" lúc {_vn_clock(q['time'] / 1000, '%H:%M:%S %d/%m')}" if _ok(q.get("time")) else ""
        line = f"- Giá khớp realtime (DNSE){at}: **{price(q['price'])} {unit}**"
        if _ok(q.get("change_pct")):
            line += f", {pct(q['change_pct'])} so với tham chiếu {price(q.get('ref'))}"
        if _ok(q.get("ceiling")):
            line += f"; trần {price(q['ceiling'])}, sàn {price(q.get('floor'))}"
        if _ok(q.get("volume")):
            line += f"; khối lượng {compact(q['volume'])}"
        out.append(line)
    if _ok(info.get("price")):
        src = "kho nến StockBoard" if is_sector else "TradingView, có thể chậm"
        out.append(f"- Giá phiên gần nhất ({src}): {price(info['price'])} {unit} ({pct(info.get('change_pct'))}); "
                   f"mở {price(info.get('open'))}, cao {price(info.get('high'))}, thấp {price(info.get('low'))}; "
                   f"khối lượng {compact(info.get('volume'))}")
    extra = [
        ("Vốn hóa", compact(info.get("market_cap")) + (" đồng" if _ok(info.get("market_cap")) else "")),
        ("Cao nhất 52 tuần", price(info.get("high_52w"))),
        ("Thấp nhất 52 tuần", price(info.get("low_52w"))),
        ("P/E (TTM)", num(info.get("pe"), 2)),
        ("EPS (TTM)", num(info.get("eps"), 0)),
    ]
    extra = [f"{k} {v}" for k, v in extra if not v.startswith("—")]
    if extra:
        out.append("- " + "; ".join(extra))

    fund = stored.get("fundamentals") or {}
    rows = [
        ("P/B", num(fund.get("pb"), 2)), ("P/S", num(fund.get("ps"), 2)), ("EV/EBITDA", num(fund.get("ev_ebitda"), 2)),
        ("ROE", pct(fund.get("roe"))), ("ROA", pct(fund.get("roa"))), ("Tăng trưởng EPS", pct(fund.get("eps_growth"))),
        ("Tăng trưởng doanh thu", pct(fund.get("revenue_growth"))), ("Biên lãi ròng", pct(fund.get("net_margin"))),
        ("Nợ/Vốn chủ", num(fund.get("debt_to_equity"), 2)), ("Tỷ suất cổ tức", pct(fund.get("dividend_yield"))),
    ]
    rows = [f"{k} {v}" for k, v in rows if not v.startswith("—")]
    if rows:
        out.append("\n### Cơ bản (kho StockBoard, bản mới nhất)")
        out.append("- " + "; ".join(rows))

    candles = view.get("candles") or []
    out.append("\n### Biểu đồ đang xem")
    price_kind = "giá điều chỉnh theo cổ tức, chia tách" if view.get("adjusted", True) else "giá gốc từng phiên"
    if not candles:
        out.append(f"- Khung {frame_name(res)}; chưa có nến (biểu đồ chưa tải xong hoặc mã không có lịch sử giá).")
    else:
        closes = [c[4] for c in candles]
        out.append(f"- Khung {frame_name(res)}, {price_kind}; {len(candles)} nến từ {_bar_time(candles[0][0], res)} "
                   f"đến {_bar_time(candles[-1][0], res)} (nến cuối có thể là phiên đang chạy)")
        changes = [f"{k} nến {pct(_change(closes, k))}" for k in (1, 5, 20, 60, 250) if _change(closes, k) is not None]
        if changes:
            out.append("- Thay đổi giá đóng cửa: " + " · ".join(changes))
        ranges = []
        for k in (20, 60, 250):
            if len(candles) >= k:
                part = candles[-k:]
                ranges.append(f"{k} nến {price(max(c[2] for c in part))} / {price(min(c[3] for c in part))}")
        if ranges:
            out.append("- Cao nhất / thấp nhất: " + " · ".join(ranges))
        vols = [c[5] for c in candles[-20:] if _ok(c[5])]
        if len(vols) >= 5 and _ok(candles[-1][5]) and sum(vols):
            out.append(f"- Khối lượng nến cuối {compact(candles[-1][5])} = {num(candles[-1][5] / (sum(vols) / len(vols)), 2)} "
                       f"lần trung bình {len(vols)} nến")

    inds = view.get("indicators") or []
    if inds:
        out.append("\n### Chỉ báo tại nến cuối (cùng công thức với biểu đồ StockBoard)")
        for item in inds:
            value = _value(item["value"]) if _ok(item["value"]) else (item["value"] or "—")
            prev = f" (nến trước {_value(item['prev'])})" if _ok(item.get("prev")) else ""
            out.append(f"- {item['name']}: {value}{prev}")

    forecast = view.get("forecast") or []
    if forecast:
        out.append("\n### Ichimoku dự phóng của StockBoard (kịch bản thống kê, không phải khuyến nghị)")
        out.extend(f"- {f['label']}: {f['text']}" for f in forecast)

    outlook = view.get("outlook") or []
    if outlook:
        out.append("\n### Hướng gộp StockBoard (phần Tổng hợp của Dự phóng giá trên biểu đồ; hướng gộp đo 2020–2026 chỉ đúng chiều khoảng 50%, "
                   "dòng Học máy ghi số đo riêng; không phải khuyến nghị)")
        out.extend(f"- {f['label']}: {f['text']}" for f in outlook)

    stats = wyckoff.bar_stats(candles) if candles else []
    if candles:
        out.extend(_wyckoff_lines(candles, stats, res, price, unit, market, market_note, symbol))
        out.extend(_price_action_lines(candles, stats, res, price, unit, is_index))
        last = candles[-PROMPT_CANDLES:]
        out.append(f"\n### {len(last)} nến gần nhất (thời gian | mở | cao | thấp | đóng | khối lượng | KL × TB20 | biên độ × ATR14)")
        for (t, o, h, l, c, v), st in zip(last, stats[-len(last):]):
            out.append(f"{_bar_time(t, res)} | {price(o)} | {price(h)} | {price(l)} | {price(c)} | {compact(v)} | "
                       f"{num(st['vol_ratio'], 2)} | {num(st['spread_ratio'], 2)}")
    return "\n".join(out)


def _wyckoff_lines(candles, stats, res, price, unit, market, market_note, symbol):
    """Phần "Số liệu Wyckoff" của ngữ cảnh: con số wyckoff.py tính sẵn để mô hình không phải tự đếm trên bảng nến."""
    when = lambda i: _bar_time(candles[i][0], res)  # noqa: E731
    out = ["\n### Số liệu Wyckoff (StockBoard tính từ nến đang xem; ngưỡng gợi ý, chưa kiểm định)",
           f"- Ngưỡng: KL lớn ≥ {num(wyckoff.BIG_VOL, 1)} × TB20, cao trào ≥ {num(wyckoff.CLIMAX_VOL, 1)} ×, cạn ≤ "
           f"{num(wyckoff.DRY_VOL, 1)} ×; nến rộng ≥ {num(wyckoff.WIDE_BAR, 1)} × ATR14, hẹp ≤ {num(wyckoff.NARROW_BAR, 1)} ×. "
           "TB20 = trung bình KL 20 nến trước nến đang xét; ATR14 lấy ở nến trước."]
    if res not in DAILY:
        out.append("- Lưu ý: ngưỡng của phương pháp viết cho khung Ngày, Tuần; khung trong phiên nhiễu hơn.")
    last = stats[-1]
    if _ok(last["atr"]):
        out.append(f"- Nến cuối: KL = {num(last['vol_ratio'], 2)} × TB20 (TB20 {compact(last['vol_avg'])}); biên độ = "
                   f"{num(last['spread_ratio'], 2)} × ATR14; ATR14 hiện {price(last['atr'])} {unit} "
                   f"({num(last['atr'] / candles[-1][4] * 100, 2)}% giá)")
    ranges = wyckoff.price_ranges(candles)
    if ranges:
        out.append("- Vùng giá: " + " · ".join(
            f"{r['bars']} nến cao {price(r['high'])} ({when(r['high_at'])}) / thấp {price(r['low'])} ({when(r['low_at'])}), "
            f"đóng cửa cuối ở {num(r['position'] * 100 if _ok(r['position']) else None, 0)}% khoảng" for r in ranges))
    recent = stats[-wyckoff.DRY_WINDOW:]
    dry = [i for i, st in enumerate(recent) if _ok(st["vol_ratio"]) and st["vol_ratio"] <= wyckoff.DRY_VOL]
    if any(_ok(st["vol_ratio"]) for st in recent):
        out.append(f"- Nến KL cạn (≤ {num(wyckoff.DRY_VOL, 1)} × TB20) trong {len(recent)} nến gần nhất: {len(dry)} nến"
                   + (f", gần nhất {when(len(candles) - len(recent) + dry[-1])}" if dry else ""))

    wave_rows = wyckoff.waves(candles, wyckoff.swings(candles))
    if wave_rows:
        out.append(f"\n### Sóng giá và khối lượng (zigzag: quay đầu ≥ {num(wyckoff.SWING_ATR, 0)} × ATR14 là sóng mới; cũ trước)")
        out.append("từ | đến | hướng | giá đầu → cuối | % | số nến | tổng KL | KL TB mỗi nến")
        notes = {"extreme": " (cực trị chưa xác nhận)", "tail": " (nhịp đang chạy, chưa đủ để thành sóng)"}
        for w in wave_rows:
            out.append(f"{when(w['start'])} | {when(w['end'])} | {'tăng' if w['up'] else 'giảm'}{notes.get(w['state'], '')} | "
                       f"{price(w['from'])} → {price(w['to'])} | {pct(w['change_pct'])} | {w['bars']} | {compact(w['volume'])} | "
                       f"{compact(w['avg_volume'])}")

    events = wyckoff.volume_events(candles, stats)
    if events:
        out.append(f"\n### Nến KL lớn (≥ {num(wyckoff.BIG_VOL, 1)} × TB20) trong {min(len(candles), wyckoff.EVENT_WINDOW)} nến gần nhất "
                   f"(tối đa {wyckoff.MAX_EVENTS} nến lớn nhất, theo thời gian)")
        out.append("ngày | mở | cao | thấp | đóng | % so nến trước | KL × TB20 | biên độ × ATR14 | đóng cửa ở % biên độ (0 = sát đáy)")
        for i in events:
            t, o, h, l, c, _v = candles[i]
            st = stats[i]
            pos = st["close_pos"] * 100 if _ok(st["close_pos"]) else None
            out.append(f"{when(i)} | {price(o)} | {price(h)} | {price(l)} | {price(c)} | {pct(st['change_pct'])} | "
                       f"{num(st['vol_ratio'], 2)} | {num(st['spread_ratio'], 2)} | {num(pos, 0)}%")

    if market or market_note:
        out.append("\n### Thị trường chung (VNINDEX, lịch sử VNDirect) và sức mạnh tương đối")
    if market_note:
        out.append(f"- Lưu ý: {market_note}")
    if market:
        trend = wyckoff.index_trend(market)
        if trend:
            changes = " · ".join(f"{k} phiên {pct(v)}" for k, v in trend["rows"])
            pos = trend["position"] * 100 if _ok(trend["position"]) else None
            out.append(f"- VNINDEX phiên {_bar_time(trend['last_time'], 'D')}: {num(trend['close'], 2)} điểm; {changes}; "
                       f"ở {num(pos, 0)}% khoảng thấp–cao 120 phiên")
        rs = wyckoff.relative_strength(candles, market) if symbol != "VNINDEX" else None
        if rs and rs["rows"]:
            rows = " · ".join(f"{k} phiên mã {pct(a)} / VNINDEX {pct(b)} (chênh {num(a - b, 2)} điểm %)" for k, a, b in rs["rows"])
            out.append(f"- So với VNINDEX (chỉ tính {rs['common']} phiên có ở cả hai, tới {_bar_time(rs['last_time'], 'D')}): {rows}")
            if _ok(rs["ratio_position"]):
                out.append(f"- Tỷ lệ giá mã / VNINDEX đang ở {num(rs['ratio_position'] * 100, 0)}% khoảng thấp–cao 60 phiên chung")
        elif symbol != "VNINDEX":
            out.append("- Không có phiên nào trùng giữa nến đang xem và VNINDEX để so sức mạnh tương đối.")
    return out


def _level_text(x, price, when):
    """Một vùng thanh khoản: "19.400 (đỉnh bằng nhau, 2 lần chạm, ưu tiên 1, 05/12/2026)"."""
    parts = [x["kind"]]
    if x["count"] > 1:
        parts.append(f"{x['count']} lần chạm")
    parts.append(f"ưu tiên {x['priority']}")
    if x["at"] is not None:
        parts.append(when(x["at"]))
    return f"{price(x['price'])} ({', '.join(parts)})"


def _price_action_lines(candles, stats, res, price, unit, is_index):
    """Phần "Số liệu Price Action" của ngữ cảnh: con số price_action.py tính sẵn (đỉnh đáy, vùng thanh khoản, phản ứng, chuỗi xác nhận)."""
    when = lambda i: _bar_time(candles[i][0], res)  # noqa: E731
    pa = price_action.analyze(candles, stats)
    if not _ok(pa["atr"]):
        return []
    out = ["\n### Số liệu Price Action (StockBoard tính từ nến đang xem; ngưỡng khởi điểm của phương pháp, chưa kiểm định)",
           f"- Định nghĩa: đỉnh/đáy xoay = cao/thấp nhất so với {price_action.SWING_N} nến mỗi bên, chỉ dùng từ nến thứ "
           f"{price_action.SWING_N} sau đó; quét = râu vượt mức rồi đóng cửa trở lại trong 1–{price_action.RECLAIM} phiên; lấy rồi "
           f"đi tiếp = đóng cửa ngoài mức ≥ {num(price_action.RUN_ATR, 2)} × ATR14 với KL ≥ {num(price_action.RUN_VOL, 1)} × TB20 "
           f"và phiên sau vẫn đóng cửa ngoài; dịch chuyển mạnh = thân nến ≥ {num(price_action.BODY_ATR, 1)} × ATR14 (hoặc 3 nến "
           f"≥ {num(price_action.SUM_ATR, 0)} × ATR14) đóng cửa ở 25% cuối biên độ."]
    if res not in DAILY:
        out.append("- Lưu ý: với cổ phiếu cơ sở phương pháp dùng khung Ngày trở lên; khung trong phiên chỉ để tham khảo.")
    st = pa["structure"]
    trend = {1: "tăng", -1: "giảm", 0: "đi ngang / chưa rõ"}[st["trend"]]
    line = f"- Cấu trúc chính: {trend}"
    if st["breaks"]:
        line += "; các lần phá gần nhất: " + "; ".join(
            f"{when(b['i'])} {b['kind']} {'lên qua đỉnh' if b['way'] > 0 else 'xuống qua đáy'} {price(b['level'])} "
            f"(xoay ngày {when(b['pivot'])})" for b in st["breaks"][-3:])
    else:
        line += " (chưa có lần phá đỉnh/đáy xoay nào trong dữ liệu, so hai đỉnh và hai đáy gần nhất)"
    out.append(line)
    guard = st["protected"]
    if guard:
        way = st["breaks"][-1]["way"]
        held = all((c[4] - guard["price"]) * way >= 0 for c in candles[st["breaks"][-1]["i"]:])
        out.append(f"- {'Đáy' if way > 0 else 'Đỉnh'} được bảo vệ (tạo ra nhịp phá gần nhất): {price(guard['price'])} "
                   f"({when(guard['i'])}), {'còn giữ' if held else 'đã bị đóng cửa xuyên qua'}")
    for side, name in ((1, "phía trên (thanh khoản mua)"), (-1, "phía dưới (thanh khoản bán)")):
        rows = [x for x in pa["levels"] if x["side"] == side]
        listed = "; ".join(_level_text(x, price, when) for x in rows) if rows else (
            f"không có trong {price_action.LOOKBACK} nến (giá đang ở {'đỉnh' if side > 0 else 'đáy'} của vùng dữ liệu)")
        out.append(f"- Vùng thanh khoản chưa bị quét {name}: {listed}")
    if pa["events"]:
        out.append(f"- Phản ứng tại vùng thanh khoản trong {price_action.EVENT_WINDOW} nến gần nhất (cũ trước):")
        for e in pa["events"]:
            if e["outside"] == 0:
                close_text = "chỉ râu vượt, đóng cửa lại ngay trong phiên"
            else:
                close_text = f"đóng cửa ngoài mức {e['outside']} phiên liền"
                if e["back"] is not None:
                    close_text += f", đóng cửa trở lại {when(e['back'])}"
            what = ("đỉnh" if e["way"] > 0 else "đáy") + (f" ({e['count']} {'đỉnh' if e['way'] > 0 else 'đáy'} bằng nhau)" if e["count"] > 1 else "")
            out.append(f"  - {when(e['i'])}: {'vượt' if e['way'] > 0 else 'thủng'} {what} {price(e['level'])} (xoay ngày "
                       f"{when(e['pivot'])}) → **{e['kind']}**; KL = {num(e['vol_ratio'], 2)} × TB20; {close_text}")
    else:
        out.append(f"- Phản ứng tại vùng thanh khoản trong {price_action.EVENT_WINDOW} nến gần nhất: giá chưa chạm đỉnh/đáy xoay nào.")
    ch = pa["chain"]
    if ch:
        up = ch["way"] > 0
        steps = [f"B3 dịch chuyển {'lên' if up else 'xuống'}: {when(ch['displacement']) if ch['displacement'] is not None else 'chưa'}",
                 f"B4 đóng cửa qua {'đỉnh' if up else 'đáy'} phụ {price(ch['minor'])}: {when(ch['shift']) if ch['shift'] is not None else 'chưa'}"]
        if ch["leg_mid"] is not None:
            steps.append(f"nửa nhịp mới {price(ch['leg_mid'])} (vùng vào ở phía {'dưới' if up else 'trên'})")
        out.append(f"- Chuỗi sau cú quét gần nhất ({when(ch['sweep'])}, {'quét đáy' if up else 'quét đỉnh'}, cực trị "
                   f"{price(ch['extreme'])}): " + "; ".join(steps) + f"; trạng thái: **{ch['state']}**")
    if pa["zones"]:
        out.append("- FVG / order block còn hiệu lực (sinh từ dịch chuyển có phá cấu trúc): " + "; ".join(
            f"{z['kind']} {'tăng' if z['way'] > 0 else 'giảm'} {price(z['low'])}–{price(z['high'])} ({when(z['i'])})" for z in pa["zones"])
            + ". Khoảng trống do ngày không hưởng quyền hoặc phiên trần/sàn mất thanh khoản không phải FVG thật.")
    pr = pa["premium"]
    if pr and _ok(pr["position"]):
        where = ("đã thủng đáy của nhịp" if pr["position"] < 0 else "đã vượt đỉnh của nhịp" if pr["position"] > 1
                 else f"ở {num(pr['position'] * 100, 0)}% của nhịp (dưới 50% là nửa rẻ)")
        out.append(f"- Vùng rẻ/đắt: nhịp {'lên' if pr['up'] else 'xuống'} giữa đáy xoay {price(pr['low'])} và đỉnh xoay "
                   f"{price(pr['high'])} gần nhất; giá đóng cửa cuối {where}")
    sq = pa["squeeze"]
    if sq:
        out.append(f"- Biên độ trung bình {price_action.SQUEEZE_BARS} nến gần nhất = {num(sq['ratio'], 2)} × ATR14 đo trước đó "
                   f"({'đang nén' if sq['tight'] else 'chưa nén'}, ngưỡng {num(price_action.SQUEEZE, 1)}); biên {price(sq['low'])}–{price(sq['high'])}")
    liq = pa["liquidity"] if res == "D" and not is_index else None
    if liq:
        out.append(f"- Lọc thanh khoản: GTGD20 (trung vị giá trị khớp 20 phiên) {compact(liq['median'])} đồng; đặt tối đa "
                   f"{compact(liq['order'])} đồng mỗi phiên, giữ tối đa {compact(liq['hold'])} đồng"
                   + (f"; {liq['zero_days']} phiên gần như không khớp" if liq["zero_days"] else ""))
    elif res == "D" and not is_index:
        out.append("- Lọc thanh khoản: thiếu khối lượng, chưa tính được GTGD20.")
    return out


def analysis_request(label, frame):
    """Câu hỏi đầu của nút "Phân tích" (FPT, Ngày -> "Phân tích FPT khung Ngày")."""
    return f"Phân tích {label} khung {frame}"


def clean_question(text):
    """Câu hỏi người dùng gõ: bỏ khoảng trắng hai đầu; trống hoặc dài quá MAX_QUESTION thì ValueError."""
    question = (text or "").strip()
    if not question:
        raise ValueError("Câu hỏi đang trống")
    if len(question) > MAX_QUESTION:
        raise ValueError(f"Câu hỏi dài quá {MAX_QUESTION} ký tự")
    return question


def first_prompt(context, request_text):
    """Nội dung gửi mô hình cho câu hỏi đầu: ngữ cảnh + yêu cầu. Câu hiện trên khung chat chỉ là request_text.

    Câu của nút "Phân tích" thì đòi bản phân tích đủ cấu trúc; câu tự gõ thì chỉ cần trả lời đúng câu hỏi. Hỏi tiếp
    trong chat dựng lại tin đầu bằng hàm này từ câu đã lưu, nên chat tự do vẫn là chat tự do."""
    head = f"NGỮ CẢNH (số liệu người dùng đang xem trên biểu đồ):\n\n{context}\n\n---\n"
    if ANALYSIS_RE.fullmatch(request_text.strip()):
        return f"{head}YÊU CẦU: {request_text}. {FIRST_REQUEST}"
    return f"{head}CÂU HỎI: {request_text}\n{FREE_REQUEST}"


def build_messages(context, history, turns=HISTORY_TURNS, first=None):
    """Danh sách tin gửi mô hình từ lịch sử chat [(role, content, status)], tin đầu luôn kèm ngữ cảnh.

    first: hàm ghép ngữ cảnh vào tin đầu (mặc định first_prompt của trang biểu đồ; loại chat khác truyền hàm của nó).
    Bỏ câu trả lời lỗi hoặc trống; hai tin liền cùng vai (câu hỏi chưa được trả lời) gộp làm một, vì Gemini cần xen kẽ.
    """
    first = first or first_prompt
    msgs = []
    for i, (role, content, status) in enumerate(history):
        if role == "assistant" and (status != "done" or not content):
            continue
        msgs.append({"role": role, "content": first(context, content) if i == 0 else content})
    if len(msgs) > turns + 1:
        msgs = [msgs[0], *msgs[-turns:]]
    merged = []
    for m in msgs:
        if merged and merged[-1]["role"] == m["role"]:
            merged[-1]["content"] += "\n\n" + m["content"]
        else:
            merged.append(dict(m))
    return merged


# ---------- Đổi sang JSON ----------

def _ms(dt):
    """datetime trong database (UTC, MySQL bỏ múi giờ) -> unix mili giây."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def _model_name(model_id):
    return next((m["name"] for m in MODELS if m["id"] == model_id), model_id)


def message_dict(m, live=None):
    d = {
        "id": m.id, "chat_id": m.chat_id, "role": m.role, "content": m.content or "", "model": m.model,
        "model_name": _model_name(m.model) if m.model else None, "status": m.status, "error": m.error,
        "created_at": _ms(m.created_at), "finished_at": _ms(m.finished_at),
    }
    if live is not None and live.status == "running":
        d["content"] = live.text
    if live is not None and live.note:  # đã phải đổi model: chỉ nhớ trong JOB_KEEP giây, model thật nằm ở cột model
        d["note"] = live.note
    return d


def chat_dict(c, messages=None, jobs=None, context=True):
    d = {
        "id": c.id, "ticker": c.ticker, "symbol": c.ticker.split(":", 1)[-1], "title": c.title, "frame": c.frame,
        "model": c.model, "model_name": _model_name(c.model) if c.model else None,
        "created_at": _ms(c.created_at), "updated_at": _ms(c.updated_at),
    }
    if context:
        d["context"] = c.context
    if messages is not None:
        jobs = jobs or {}
        d["messages"] = [message_dict(m, jobs.get(m.id)) for m in messages]
    return d


def _like(text):
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


class AssistantService:
    """Chọn model, lưu chat, chạy câu trả lời ở luồng nền. clients: {"nvidia": NvidiaClient | None, "gemini": ...}."""

    def __init__(self, clients, default_model=None, max_tokens=2048, max_running=MAX_RUNNING):
        self._clients = {k: v for k, v in clients.items() if v is not None}
        self._default = default_model
        self.max_tokens = max_tokens
        self.max_running = max_running
        self._jobs = {}  # id tin trả lời -> _Job
        self._problems = {}  # id model -> (hết hạn theo time.monotonic, lời báo lỗi gần nhất)
        self._lock = threading.Lock()

    # ----- Model -----

    def models(self):
        return [
            {k: v for k, v in m.items() if k != "params"} | {"provider_name": PROVIDERS[m["provider"]], "problem": self.problem(m["id"])}
            for m in MODELS if m["provider"] in self._clients
        ]

    def problem(self, model_id):
        """Lời báo lỗi gần nhất của model nếu còn hạn ghi nhớ, không thì None. Trang đánh dấu model này trong ô chọn."""
        with self._lock:
            hit = self._problems.get(model_id)
        return hit[1] if hit and hit[0] > time.monotonic() else None

    def _remember(self, model_id, exc):
        with self._lock:
            if exc is None:
                self._problems.pop(model_id, None)
            else:
                wait = REJECTED_WAIT if exc.status in REJECTED else BUSY_WAIT
                self._problems[model_id] = (time.monotonic() + wait, str(exc)[:300])

    def _attempts(self, entry):
        """Các model sẽ thử cho một câu hỏi: model đã chọn trước, rồi model dự phòng còn khóa và chưa lỗi."""
        spare = [m for i in FALLBACKS for m in MODELS
                 if m["id"] == i != entry["id"] and m["provider"] in self._clients and not self.problem(i)]
        return [entry, *spare][:MAX_TRIES]

    @property
    def enabled(self):
        return bool(self._clients)

    def default_model(self):
        models = self.models()
        ids = [m["id"] for m in models if not m["problem"]] or [m["id"] for m in models]
        return self._default if self._default in ids else next((i for i in (*FALLBACKS, *ids) if i in ids), None)

    def public(self):
        """Cấu hình cho trang (window.ASSISTANT)."""
        return {"enabled": self.enabled, "default": self.default_model(), "models": self.models()}

    def pick_model(self, model_id):
        if not self.enabled:
            raise AssistantError("Chưa bật trợ lý: thiếu NVIDIA_API_KEY hoặc GEMINI_API_KEY trong .env")
        model_id = model_id or self.default_model()
        entry = next((m for m in MODELS if m["id"] == model_id), None)
        if entry is None:
            raise ValueError(f"Model không có trong danh sách: {model_id}")
        if entry["provider"] not in self._clients:
            raise ValueError(f"Chưa có khóa API của {PROVIDERS[entry['provider']]} cho model {entry['name']}")
        return entry

    # ----- Câu trả lời chạy nền -----

    def job(self, message_id):
        return self._jobs.get(message_id)

    def _reserve(self, message_id, chat_id):
        """Giữ chỗ trước khi lưu tin: trang hỏi trạng thái ngay sau đó thì thấy tin đang chạy, không tưởng là tin bỏ dở."""
        with self._lock:
            now = time.monotonic()
            for key, job in list(self._jobs.items()):
                if job.ended is not None and now - job.ended > JOB_KEEP:
                    del self._jobs[key]
            busy = sum(1 for j in self._jobs.values() if j.status == "running")
            if busy >= self.max_running:
                raise AssistantError(f"Trợ lý đang trả lời {busy} câu cùng lúc, đợi vài giây rồi thử lại")
            job = self._jobs[message_id] = _Job(message_id, chat_id)
            return job

    def _release(self, message_id):
        with self._lock:
            self._jobs.pop(message_id, None)

    def _check_capacity(self):
        with self._lock:
            busy = sum(1 for j in self._jobs.values() if j.status == "running")
        if busy >= self.max_running:
            raise AssistantError(f"Trợ lý đang trả lời {busy} câu cùng lúc, đợi vài giây rồi thử lại")

    def _launch(self, job, entry, messages, system=None, owner=None):
        app = current_app._get_current_object()
        threading.Thread(
            target=self._run, args=(app, job, entry, messages, system or SYSTEM_PROMPT, owner), daemon=True,
            name=f"assistant-{job.message_id}",
        ).start()

    def _answer(self, job, entry, messages, system, usage):
        """Gọi model đã chọn, lỗi khi chưa viết chữ nào thì thử model dự phòng (đã có chữ mà đổi model thì câu trả lời bị ghép từ
        hai nơi). Trả model đã trả lời; hết model thì LlmError của model người dùng chọn. Đổi model luôn ghi vào job.note."""
        first = None
        for m in self._attempts(entry):
            try:
                for chunk in self._clients[m["provider"]].stream(m["id"], system, messages, max_tokens=self.max_tokens,
                                                                 extra=m.get("params"), usage=usage):
                    job.add(chunk)
                if not job.text.strip():
                    raise LlmError("Mô hình không trả về chữ nào. Thử lại hoặc chọn model khác.")
            except LlmError as exc:
                self._remember(m["id"], exc)
                first = first or exc
                if job.text.strip():
                    raise
                log.warning("Trợ lý: %s lỗi: %s", m["id"], exc)
                continue
            self._remember(m["id"], None)
            if first is not None:
                job.note = f"{entry['name']} không trả lời được nên {m['name']} trả lời thay. {str(first)[:200]}"
            return m
        raise first

    def _run(self, app, job, entry, messages, system=SYSTEM_PROMPT, owner=None):
        usage = {}  # mô hình báo số token thì điền vào (llm.py); không báo thì ước tính theo số ký tự (ai_quota)
        used = entry
        try:
            used = self._answer(job, entry, messages, system, usage)
            status, error = "done", None
        except LlmError as exc:
            status, error = "error", str(exc)[:500]
        except Exception as exc:  # noqa: BLE001  luồng nền: lỗi gì cũng phải ghi lại, không để tin treo "running"
            log.exception("Trợ lý: lỗi khi trả lời tin %s", job.message_id)
            status, error = "error", f"Lỗi nội bộ: {exc.__class__.__name__}"
        final = job.text.strip()
        with app.app_context():
            try:
                msg = db.session.get(AssistantMessage, job.message_id)
                if msg is not None:
                    msg.content, msg.status, msg.error, msg.model = final, status, error, used["id"]
                    msg.finished_at = datetime.now(timezone.utc)
                    chat = db.session.get(AssistantChat, msg.chat_id)
                    if chat is not None:
                        chat.updated_at = msg.finished_at
                    db.session.commit()
            except Exception:  # noqa: BLE001
                log.exception("Trợ lý: không lưu được tin %s", job.message_id)
                db.session.rollback()
                status, error = "error", "Không lưu được câu trả lời vào database"
            if owner is not None and (final or usage.get("total")):
                try:  # hạn mức token mỗi ngày của tài khoản (services/ai_quota.py)
                    total = usage.get("total")
                    ai_quota.record(owner, total or ai_quota.estimate(system, *(m["content"] for m in messages), final),
                                    estimated=not total)
                except Exception:  # noqa: BLE001  ghi hạn mức lỗi không được làm hỏng câu trả lời đã lưu
                    log.exception("Trợ lý: không ghi được số token của tin %s", job.message_id)
                    db.session.rollback()
            db.session.remove()
        job.finish(status, error, final)  # sau khi ghi database: trang đọc lại sau sự kiện "end" thấy bản cuối

    # ----- Chat -----

    @staticmethod
    def _stored(ticker):
        sym = db.session.get(Symbol, ticker)
        fund = db.session.get(Fundamental, ticker)
        cols = ("pe", "pb", "ps", "ev_ebitda", "dividend_yield", "roe", "roa", "eps", "eps_growth",
                "revenue_growth", "net_margin", "debt_to_equity")
        return {
            "name": sym.name if sym else None,
            "group": sym.group_name if sym else None,
            "fundamentals": {c: getattr(fund, c) for c in cols} if fund else {},
        }

    def start_chat(self, ticker, view, info=None, info_note=None, model_id=None, market=None, market_note=None,
                   question=None, owner=None):
        """Chat mới cho mã đang xem, kèm ngữ cảnh, rồi gửi ngay câu hỏi đầu. Trả chat kèm hai tin.

        question None: câu của nút "Phân tích" ("Phân tích FPT khung Ngày"); có chữ: câu người dùng tự gõ (chat tự do).
        owner: id tài khoản chủ chat (None khi tắt đăng nhập); chỉ chủ đọc, hỏi tiếp được, token tính vào hạn mức của chủ."""
        if question is not None:
            question = clean_question(question)
        entry = self.pick_model(model_id)
        self._check_capacity()
        exchange, symbol = ticker.split(":", 1)
        if exchange == sector_index.EXCHANGE:
            name = sector_index.SECTORS.get(symbol)
            stored = {"name": f"Chỉ số nhóm ngành {name}" if name else None, "group": name, "fundamentals": {}}
        else:
            stored = self._stored(ticker)
        context = build_context(ticker, view, info=info, info_note=info_note, stored=stored, market=market, market_note=market_note)
        frame = frame_name(view.get("res", "D"))
        label = (stored.get("group") or symbol) if exchange == sector_index.EXCHANGE else symbol
        request_text = question or analysis_request(label, frame)

        chat = AssistantChat(ticker=ticker, title=f"{label} · {frame}", frame=view.get("res"), model=entry["id"], context=context,
                             user_id=owner)
        db.session.add(chat)
        db.session.flush()
        user = AssistantMessage(chat_id=chat.id, role="user", content=request_text, status="done")
        reply = AssistantMessage(chat_id=chat.id, role="assistant", content="", model=entry["id"], status="running")
        db.session.add_all([user, reply])
        db.session.flush()
        job = self._reserve(reply.id, chat.id)
        try:
            db.session.commit()
        except Exception:
            self._release(reply.id)
            raise
        self._launch(job, entry, build_messages(context, [("user", request_text, "done")]), owner=owner)
        return chat_dict(chat, [user, reply], self._jobs)

    @staticmethod
    def _allowed(chat, prefix, owner=None):
        """prefix None: chỉ chat trang biểu đồ; có prefix: chỉ chat loại đó (ô Trợ lý danh mục đi qua đăng nhập riêng).
        owner: chỉ chat của tài khoản này (None: tắt đăng nhập, mọi chat)."""
        return kind_of(chat.ticker) == prefix and (owner is None or chat.user_id == owner)

    def start_kind_chat(self, prefix, ticker, title, frame, context, question, model_id=None, owner=None):
        """Chat mới của một loại đã đăng ký (register_kind): ngữ cảnh do service của loại đó dựng sẵn, câu hỏi đầu do người
        dùng gõ. Trả chat kèm hai tin như start_chat."""
        kind = KINDS[prefix]
        if not ticker.startswith(prefix):
            raise ValueError("ticker không đúng loại chat")
        question = (question or "").strip()
        if not question:
            raise ValueError("Câu hỏi đang trống")
        if len(question) > MAX_QUESTION:
            raise ValueError(f"Câu hỏi dài quá {MAX_QUESTION} ký tự")
        entry = self.pick_model(model_id)
        self._check_capacity()
        chat = AssistantChat(ticker=ticker, title=title[:255], frame=frame, model=entry["id"], context=context, user_id=owner)
        db.session.add(chat)
        db.session.flush()
        user = AssistantMessage(chat_id=chat.id, role="user", content=question, status="done")
        reply = AssistantMessage(chat_id=chat.id, role="assistant", content="", model=entry["id"], status="running")
        db.session.add_all([user, reply])
        db.session.flush()
        job = self._reserve(reply.id, chat.id)
        try:
            db.session.commit()
        except Exception:
            self._release(reply.id)
            raise
        self._launch(job, entry, build_messages(context, [("user", question, "done")], first=kind["first"]), kind["system"],
                     owner=owner)
        return chat_dict(chat, [user, reply], self._jobs)

    def ask(self, chat_id, question, model_id=None, prefix=None, owner=None):
        """Câu hỏi tiếp theo trong chat; None nếu không có chat (hoặc chat khác loại prefix)."""
        question = (question or "").strip()
        if not question:
            raise ValueError("Câu hỏi đang trống")
        if len(question) > MAX_QUESTION:
            raise ValueError(f"Câu hỏi dài quá {MAX_QUESTION} ký tự")
        chat = db.session.get(AssistantChat, chat_id)
        if chat is None or not self._allowed(chat, prefix, owner):
            return None
        entry = self.pick_model(model_id)
        history = db.session.scalars(
            select(AssistantMessage).where(AssistantMessage.chat_id == chat_id).order_by(AssistantMessage.id)
        ).all()
        if any(m.status == "running" and m.id in self._jobs for m in history):
            raise ValueError("Trợ lý đang trả lời câu trước, đợi xong rồi hỏi tiếp")
        self._check_capacity()
        user = AssistantMessage(chat_id=chat.id, role="user", content=question, status="done")
        reply = AssistantMessage(chat_id=chat.id, role="assistant", content="", model=entry["id"], status="running")
        db.session.add_all([user, reply])
        chat.model = entry["id"]
        chat.updated_at = datetime.now(timezone.utc)
        db.session.flush()
        job = self._reserve(reply.id, chat.id)
        try:
            db.session.commit()
        except Exception:
            self._release(reply.id)
            raise
        turns = [(m.role, m.content, m.status) for m in history] + [("user", question, "done")]
        kind = KINDS.get(prefix) if prefix else None
        self._launch(job, entry, build_messages(chat.context, turns, first=kind and kind["first"]), kind and kind["system"],
                     owner=owner)
        return {"chat": chat_dict(chat, context=False), "messages": [message_dict(user), message_dict(reply, job)]}

    def _settle(self, messages):
        """Tin còn "running" mà bộ nhớ không có câu trả lời nào đang chạy: server đã tắt giữa chừng -> lỗi."""
        stale = [m for m in messages if m.status == "running" and m.id not in self._jobs]
        for m in stale:
            m.status, m.error, m.finished_at = "error", STALE_ERROR, datetime.now(timezone.utc)
        if stale:
            db.session.commit()

    def message(self, message_id, prefix=None, owner=None):
        msg = db.session.get(AssistantMessage, message_id)
        if msg is None:
            return None
        chat = db.session.get(AssistantChat, msg.chat_id)
        if chat is None or not self._allowed(chat, prefix, owner):
            return None
        self._settle([msg])
        return dict(message_dict(msg, self._jobs.get(message_id)), ticker=chat.ticker if chat else None,
                    title=chat.title if chat else None)

    def chat(self, chat_id, prefix=None, owner=None):
        chat = db.session.get(AssistantChat, chat_id)
        if chat is None or not self._allowed(chat, prefix, owner):
            return None
        messages = db.session.scalars(
            select(AssistantMessage).where(AssistantMessage.chat_id == chat_id).order_by(AssistantMessage.id)
        ).all()
        self._settle(messages)
        return chat_dict(chat, messages, self._jobs)

    def chats(self, ticker=None, query=None, limit=30, prefix=None, owner=None):
        """Danh sách chat mới nhất trước; lọc theo mã, tìm chữ trong tiêu đề, mã hoặc nội dung tin.

        prefix None: chỉ chat trang biểu đồ (chat của loại khác như ô Trợ lý danh mục không lẫn vào); có prefix: chỉ loại đó.
        owner: chỉ chat của tài khoản này (None: tắt đăng nhập, mọi chat)."""
        stmt = select(AssistantChat)
        if owner is not None:
            stmt = stmt.where(AssistantChat.user_id == owner)
        if prefix:
            stmt = stmt.where(AssistantChat.ticker.startswith(prefix, autoescape=True))
        else:
            for p in KINDS:
                stmt = stmt.where(~AssistantChat.ticker.startswith(p, autoescape=True))
        if ticker:
            stmt = stmt.where(AssistantChat.ticker == ticker)
        if query:
            like = _like(query)
            hits = select(AssistantMessage.chat_id).where(AssistantMessage.content.ilike(like, escape="\\"))
            stmt = stmt.where(or_(
                AssistantChat.title.ilike(like, escape="\\"),
                AssistantChat.ticker.ilike(like, escape="\\"),
                AssistantChat.id.in_(hits),
            ))
        chats = db.session.scalars(stmt.order_by(AssistantChat.updated_at.desc(), AssistantChat.id.desc()).limit(limit)).all()
        ids = [c.id for c in chats]
        counts, previews = {}, {}
        if ids:
            counts = dict(db.session.execute(
                select(AssistantMessage.chat_id, func.count()).where(AssistantMessage.chat_id.in_(ids))
                .group_by(AssistantMessage.chat_id)
            ).all())
            # Đoạn đầu câu trả lời gần nhất đã xong của mỗi chat (chỉ đọc 200 ký tự, cột nội dung có thể dài).
            for chat_id, text in db.session.execute(
                select(AssistantMessage.chat_id, func.substr(AssistantMessage.content, 1, 200))
                .where(AssistantMessage.chat_id.in_(ids), AssistantMessage.role == "assistant", AssistantMessage.status == "done")
                .order_by(AssistantMessage.id)
            ):
                previews[chat_id] = text
        return [dict(chat_dict(c, context=False), count=counts.get(c.id, 0), preview=previews.get(c.id)) for c in chats]
