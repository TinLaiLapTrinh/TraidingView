"""Nơi duy nhất đọc tin tức: RSS của các báo, tin theo mã của CafeF và VNDirect (người dùng yêu cầu 26/12/2026).

Hai chỗ dùng:
- Trang Tin tức (/tin-tuc): tin tổng hợp của các báo. Tiêu đề, tóm tắt, ảnh giữ nguyên như RSS của báo; bài đăng lại ở
  nhiều báo chỉ hiện một lần, kèm tên các báo cùng đăng (`also`). Lọc theo nhóm ngành, theo báo, theo chữ, theo mã cổ phiếu
  (lọc theo mã thì dùng tin theo mã như mục Tin tức của trang biểu đồ, người dùng yêu cầu 28/12/2026).
- Mục Tin tức ở thanh bên phải trang biểu đồ: tin về doanh nghiệp đang xem (company).

Nguồn, đo ngày 26/12/2026:
- RSS (FEEDS): CafeF, Vietstock, VnEconomy, Thanh Niên, Tuổi Trẻ, Dân trí, VietnamNet. Mỗi feed 20–100 bài, tải 0,3–1,8 giây.
  VietnamNet trả 1000 bài từ 10/11 nên cắt còn MAX_PER_FEED bài, bỏ bài cũ hơn MAX_AGE. Không dùng VnExpress: feed Kinh doanh
  mất 19,9 giây, feed Chứng khoán hết giờ chờ. robots.txt của các báo trên không chặn file .rss.
- Tin theo mã của CafeF (COMPANY_URL): danh sách tin doanh nghiệp của trang CafeF Dữ liệu, có giờ đăng và tiêu đề, không có
  ảnh, tóm tắt. Mới hơn VNDirect: FPT có tin 25/12 trên CafeF, tin doanh nghiệp mới nhất của VNDirect là 10/11.
- Tin theo mã của VNDirect (HistoryClient.news, vì history.py là nơi duy nhất gọi VNDirect): tin gắn mã (tagCodes) gồm công
  bố thông tin của sàn kèm file PDF, quyền cổ đông, báo cáo phân tích, tin doanh nghiệp. Bỏ tin vĩ mô và thế giới: một bài gắn 3–6 mã
  không liên quan (bài về chuyến thăm Hoa Kỳ gắn FPT, VTP, HVN, STT, BSR, DDV).
- Không dùng: TCBS activity-news (trả 404 "Service not found"); Vietstock DataFeed (API trả phí, cần hợp đồng và khóa).

Lọc ở nguồn hay ở đây (đo 28/12/2026): RSS của báo bỏ qua mọi tham số (thêm ?symbol=FPT vẫn trả đủ 50 bài) nên lọc báo, chữ,
nhóm ngành, mã đều làm ở đây sau khi tải. CafeF nhận symbol (và PageIndex, PageSize); VNDirect nhận mã, nhóm tin, ngày
(q=tagCodes:FPT~newsGroup:disclosure~newsDate:gte:2026-12-01). Mã không có thì cả hai trả danh sách rỗng chứ không báo lỗi,
nên mã được kiểm với bảng symbols trước khi gọi.

Chỉ hiện tiêu đề, tóm tắt ngắn và ảnh nhỏ do báo đưa vào RSS, kèm tên báo và link về bài gốc: không chép nội dung bài.
cafef.py vẫn là nơi đọc lãi suất của CafeF; RSS các báo (cả CafeF) và trang tin doanh nghiệp của CafeF đọc ở file này để khi
một nguồn tin đổi chỉ phải sửa một chỗ. Riêng VNDirect đi qua history.py như mọi số liệu VNDirect khác.

Gắn mã và nhóm ngành cho bài RSS: mã là chuỗi 3 ký tự viết hoa trong tiêu đề hoặc tóm tắt có trong bảng symbols (bỏ
NOT_TICKERS); nhóm ngành là nhóm của các mã đó (symbols.group_name, services/groups.py) cộng nhóm có từ khóa (GROUP_KEYWORDS)
trong tiêu đề. Bài không nhắc mã hay từ khóa nào thì không thuộc nhóm nào: lọc theo nhóm sẽ sót những bài đó.

Chỉ gọi nguồn khi có người xem, giữ CACHE_TTL giây. Feed lỗi thì dùng bài lần trước của feed đó và báo `stale`; mọi feed lỗi
mà chưa có bài cũ thì ném NewsError (502).
"""

import html
import re
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, namedtuple
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit, urlunsplit

import requests

from .cache import TTLCache
from .groups import ETF_GROUP, GROUP_NAMES, OTHER_GROUP
from .history import HistoryError

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
VN_TZ = timezone(timedelta(hours=7))

Feed = namedtuple("Feed", "key source topic url")
FEEDS = (
    Feed("cafef-ck", "CafeF", "Chứng khoán", "https://cafef.vn/thi-truong-chung-khoan.rss"),
    Feed("cafef-dn", "CafeF", "Doanh nghiệp", "https://cafef.vn/doanh-nghiep.rss"),
    Feed("cafef-nh", "CafeF", "Tài chính - Ngân hàng", "https://cafef.vn/tai-chinh-ngan-hang.rss"),
    Feed("cafef-bds", "CafeF", "Bất động sản", "https://cafef.vn/bat-dong-san.rss"),
    Feed("cafef-vm", "CafeF", "Vĩ mô", "https://cafef.vn/vi-mo-dau-tu.rss"),
    Feed("vietstock-cp", "Vietstock", "Cổ phiếu", "https://vietstock.vn/830/chung-khoan/co-phieu.rss"),
    Feed("vietstock-ck", "Vietstock", "Chứng khoán", "https://vietstock.vn/144/chung-khoan.rss"),
    Feed("vietstock-dn", "Vietstock", "Doanh nghiệp", "https://vietstock.vn/737/doanh-nghiep/hoat-dong-kinh-doanh.rss"),
    Feed("vneconomy-ck", "VnEconomy", "Chứng khoán", "https://vneconomy.vn/chung-khoan.rss"),
    Feed("vneconomy-tc", "VnEconomy", "Tài chính", "https://vneconomy.vn/tai-chinh.rss"),
    Feed("thanhnien", "Thanh Niên", "Kinh tế", "https://thanhnien.vn/rss/kinh-te.rss"),
    Feed("tuoitre", "Tuổi Trẻ", "Kinh doanh", "https://tuoitre.vn/rss/kinh-doanh.rss"),
    Feed("dantri", "Dân trí", "Kinh doanh", "https://dantri.com.vn/rss/kinh-doanh.rss"),
    Feed("vietnamnet", "VietnamNet", "Kinh doanh", "https://vietnamnet.vn/rss/kinh-doanh.rss"),
)
SOURCES = tuple(dict.fromkeys(f.source for f in FEEDS))  # thứ tự chip Nguồn trên trang Tin tức

COMPANY_URL = "https://cafef.vn/du-lieu/Ajax/Events_RelatedNews_New.aspx"
COMPANY_BASE = "https://cafef.vn"
# Nhóm tin VNDirect được giữ -> chữ hiện trên giao diện. Bỏ macro_news, international_news (gắn mã lỏng, xem docstring).
VND_KINDS = {
    "company_news": "Tin doanh nghiệp",
    "disclosure": "Công bố thông tin",
    "rights_disclosure": "Quyền cổ đông",
    "analytic_report": "Báo cáo phân tích",
}
# newsSource của VNDirect -> tên hiện. Nguồn lạ hiện nguyên chữ.
VND_SOURCES = {
    "HOSE": "HOSE", "HNX": "HNX", "UPCOM": "HNX", "VSD": "VSDC", "SSC": "UBCKNN", "VNDIRECT": "VNDirect",
    "TAPCHICONGTHUONG": "Tạp chí Công Thương", "CAFEF": "CafeF", "VIETSTOCK": "Vietstock", "NDH": "NDH",
}
# Nguồn chỉ có trong tin theo mã (VNDirect): ô Nguồn của trang Tin tức chỉ cho chọn khi đang lọc theo mã
FILING_SOURCES = tuple(dict.fromkeys(v for v in VND_SOURCES.values() if v not in SOURCES))

# Báo đăng 6–10 bài mỗi giờ mỗi chuyên mục: giữ 3 phút là đủ mới mà mỗi lượt mở trang không phải đọc lại 14 feed.
CACHE_TTL = 180  # giây
COMPANY_TTL = 300  # giây: tin theo mã thưa hơn tin chung
SYMBOLS_TTL = 3600  # giây: bảng mã -> nhóm ngành chỉ đổi khi nạp kho mỗi ngày
FEED_TIMEOUT = 8.0  # giây: các feed đang dùng tải dưới 2 giây; feed chậm hơn thì bỏ lượt này, không bắt cả trang chờ
# Tin theo mã của CafeF: lượt đầu của một mã có lúc 15 giây (đo 26/12/2026: VNM 15,1 s, MWG 3,4 s, lượt sau dưới 0,3 s). Mục Tin
# tức ở thanh bên phải chờ được, còn hết giờ sớm thì báo lỗi oan. Tin VNDirect theo REQUEST_TIMEOUT của HistoryClient.
COMPANY_TIMEOUT = 20.0  # giây
FETCH_WORKERS = 8  # luồng đọc feed song song
MAX_FEED_BYTES = 8 * 1024 * 1024  # feed lớn nhất (VietnamNet, 1000 bài) khoảng 1 MB; lớn hơn thế là trả nhầm
MAX_PER_FEED = 60  # bài mới nhất mỗi feed
MAX_AGE = 7 * 86400  # giây: trang Tin tức là tin mới; bài cũ hơn 7 ngày bỏ
SUMMARY_CHARS = 280  # ký tự tóm tắt tối đa (RSS của Vietstock, CafeF chỉ có 1–2 câu)
COMPANY_SIZE = 20  # tin mỗi nguồn theo mã (CafeF, VNDirect)
COMPANY_MAX = 40  # tin tối đa trả cho một mã
PAGE_SIZE = 10  # tin mỗi trang của trang Tin tức (người dùng chọn 26/12/2026, thanh số trang 1..n)
MAX_PAGE = 100  # tin tối đa một lần gọi /api/news
# Hai tiêu đề có tỉ lệ từ chung (Jaccard) từ mức này là cùng một bài đăng lại; tiêu đề quá ngắn không so.
SIMILAR = 0.6
MIN_WORDS = 5

# Chữ viết hoa 3 ký tự trùng mã cổ phiếu mà trong tin thường mang nghĩa khác: tiền tệ, chức danh, tên sàn, viết tắt. Đo
# 26/12/2026 trên 590 bài: HCM khớp 31 lần mà gần hết là "TP HCM"; MTV là "TNHH MTV", VNI là VN-Index, NAV là giá trị tài
# sản ròng, VTV là đài truyền hình, SJC là vàng miếng, AAA là hạng tín nhiệm, API, ICT là thuật ngữ công nghệ, VPS là tên
# công ty chứng khoán (mã của VPS là VCK). Mã trong danh sách này vẫn có tin theo mã từ CafeF và VNDirect.
NOT_TICKERS = frozenset(
    "CEO CFO USD VND EUR GDP CPI FDI ODA IPO ETF VAT HNX HSX BOT PPP FTA WTO IMF ESG KCN "
    "HCM MTV VNI NAV VTV SJC AAA API ICT VPS INC".split()
)

# Từ khóa trong tiêu đề -> nhóm ngành (tên như services/groups.py). Chữ thường so không phân biệt hoa thường; chữ viết hoa
# (viết tắt) so đúng chữ hoa để "AI" không khớp chữ "ai". Từ quá chung ("điện", "giấy", "môi trường") không dùng một mình.
GROUP_KEYWORDS = {
    "Họ Vin": ("vingroup", "vinhomes", "vincom", "vinfast", "vinpearl"),
    "Ngân hàng": ("ngân hàng", "tín dụng", "nợ xấu", "lãi suất huy động", "lãi suất cho vay", "tiền gửi", "NHNN"),
    "Chứng khoán": ("công ty chứng khoán", "môi giới chứng khoán", "cho vay ký quỹ", "margin", "CTCK"),
    "Bảo hiểm": ("bảo hiểm",),
    "BĐS_KCN": ("khu công nghiệp", "KCN"),
    "BĐS_TM": ("bất động sản", "nhà ở", "căn hộ", "chung cư", "đất nền", "nhà phố", "BĐS"),
    "Đầu tư công": ("đầu tư công", "cao tốc", "vành đai", "giải ngân vốn", "hạ tầng giao thông"),
    "Xây dựng": ("xây dựng", "nhà thầu", "tổng thầu"),
    "Thép": ("thép", "quặng sắt"),
    "Vật liệu xây dựng": ("xi măng", "vật liệu xây dựng", "đá xây dựng"),
    "Dầu khí": ("dầu khí", "xăng dầu", "dầu thô", "giá dầu", "khí đốt", "lọc dầu", "LNG", "OPEC"),
    "Điện": ("giá điện", "nhiệt điện", "thủy điện", "điện gió", "điện mặt trời", "điện khí", "điện hạt nhân", "lưới điện",
             "nguồn điện", "năng lượng tái tạo", "EVN"),
    "Nước & Môi trường": ("nước sạch", "cấp nước", "thoát nước", "nước thải", "rác thải", "xử lý rác"),
    "Phân bón": ("phân bón", "urê", "DAP", "NPK"),
    "Hóa chất": ("hóa chất", "phốt pho", "photpho"),
    "Cao su": ("cao su",),
    "Nhựa & Bao bì": ("nhựa", "bao bì"),
    "Cảng biển": ("cảng biển", "bến cảng", "cảng container", "cảng nước sâu"),
    "Vận tải biển": ("vận tải biển", "tàu biển", "đội tàu", "cước tàu", "cước container"),
    "Hàng không": ("hàng không", "sân bay", "hãng bay", "chuyến bay", "vietjet", "vietnam airlines"),
    "Vận tải & Logistics": ("logistics", "vận tải", "chuyển phát", "kho bãi"),
    "Bán lẻ": ("bán lẻ", "siêu thị", "chuỗi cửa hàng", "thế giới di động", "bách hóa xanh"),
    "Thủy sản": ("thủy sản", "cá tra", "tôm", "hải sản"),
    "Mía đường": ("mía đường", "giá đường", "ngành đường", "mía"),
    "Thực phẩm & Đồ uống": ("thực phẩm", "đồ uống", "sữa", "bia", "nước giải khát"),
    "Nông nghiệp": ("nông nghiệp", "nông sản", "lúa gạo", "giá gạo", "cà phê", "hồ tiêu", "chăn nuôi", "heo hơi"),
    "Dệt may": ("dệt may", "may mặc", "da giày", "sợi"),
    "Đồ gỗ": ("đồ gỗ", "gỗ", "nội thất"),
    "Dược & Y tế": ("dược", "y tế", "bệnh viện", "vắc xin", "vaccine"),
    "Công nghệ & Viễn thông": ("công nghệ", "viễn thông", "phần mềm", "chuyển đổi số", "trí tuệ nhân tạo", "bán dẫn", "chip",
                               "trung tâm dữ liệu", "AI", "5G"),
    "Du lịch & Giải trí": ("du lịch", "du khách", "khách sạn", "lữ hành", "resort", "giải trí"),
    "Truyền thông & Giáo dục": ("giáo dục", "truyền thông", "quảng cáo", "xuất bản"),
    "Khoáng sản": ("khoáng sản", "than đá", "ngành than", "giá than", "đất hiếm", "quặng", "titan", "TKV"),
    "Lâm nghiệp & Giấy": ("bột giấy", "ngành giấy", "lâm nghiệp", "trồng rừng"),
    "Thiết bị điện": ("thiết bị điện", "cáp điện", "máy biến áp"),
    "Ô tô & Phụ tùng": ("ô tô", "xe hơi", "xe điện", "phụ tùng"),
    "Hàng tiêu dùng": ("hàng tiêu dùng", "đồ gia dụng", "điện máy"),
    "Công nghiệp & Dịch vụ": ("cơ khí", "sản xuất công nghiệp"),
    "Tài chính khác": ("công ty tài chính", "tài chính tiêu dùng", "quỹ đầu tư", "trái phiếu"),
}
NEWS_GROUPS = tuple(g for g in GROUP_NAMES if g not in (ETF_GROUP, OTHER_GROUP))  # nhóm lọc được, thứ tự như trang Nhóm ngành


def _keyword_pattern(words):
    lower = [re.escape(w) for w in words if not w.isupper()]
    upper = [re.escape(w) for w in words if w.isupper()]
    parts = []
    if lower:
        parts.append(f"(?i:{'|'.join(lower)})")
    if upper:
        parts.append("|".join(upper))
    return re.compile(rf"(?<!\w)(?:{'|'.join(parts)})(?!\w)")


_GROUP_RE = {g: _keyword_pattern(words) for g, words in GROUP_KEYWORDS.items()}
# Mã: 3 ký tự hoa đứng riêng. Không lấy khi dính "/", "&", "-" (USD/VND, M&A, HNX-Index) hay đứng sau dấu chấm (TP.HCM).
_TICKER = re.compile(r"(?<![\w/&.-])([A-Z][A-Z0-9]{2})(?![\w/&-])")
_TAG = re.compile(r"<[^>]*>")
_SPACE = re.compile(r"\s+")
_IMG = re.compile(r"""<img\b[^>]*?\bsrc\s*=\s*["']([^"']+)["']""", re.I)
_SHORT_TZ = re.compile(r"([+-])(\d{2})$")  # CafeF ghi "+07" thay vì "+0700"
_WORDS = re.compile(r"\w+")
MEDIA_NS = "{http://search.yahoo.com/mrss/}"


class NewsError(Exception):
    """Không đọc được nguồn tin nào (mạng, nguồn đổi cấu trúc)."""


# ---------- Hàm thuần (test không cần mạng) ----------
def clean_text(text, limit=None):
    """HTML hoặc chữ có thực thể -> chữ thường một dòng (NFC). Thanh Niên mã hóa thực thể hai lần ("ti&ecirc;u" trong XML)."""
    s = text or ""
    for _ in range(3):
        unescaped = html.unescape(s)
        if unescaped == s:
            break
        s = unescaped
    s = _SPACE.sub(" ", _TAG.sub(" ", s)).strip()
    s = unicodedata.normalize("NFC", s)
    if limit and len(s) > limit:
        cut = s[:limit].rsplit(" ", 1)[0]
        s = cut.rstrip(" ,.;:-") + "…"
    return s


def fold(text):
    """Chữ bỏ dấu, chữ thường: tìm "ngan hang" ra "Ngân hàng"."""
    s = unicodedata.normalize("NFD", (text or "").replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if not unicodedata.combining(c)).casefold()


def parse_time(text):
    """Giờ đăng các kiểu báo ghi -> unix giây. Không ghi múi giờ thì là giờ Việt Nam. Không đọc được -> None.

    Đã gặp (26/12/2026): "Sat, 26 Dec 2026 20:30:00 +0700"; "Sat, 26 Dec 26 16:41:00 +0700" (năm 2 số); "... +07" (CafeF);
    "... GMT" (VnEconomy); "12/26/2026 7:03:00 PM" (Tuổi Trẻ, kiểu Mỹ, khoảng trắng hẹp trước PM).
    """
    t = _SPACE.sub(" ", (text or "").replace("\u202f", " ")).strip()
    if not t:
        return None
    dt = None
    try:
        dt = parsedate_to_datetime(_SHORT_TZ.sub(r"\g<1>\g<2>00", t))
    except (TypeError, ValueError, IndexError):
        for pattern in ("%m/%d/%Y %I:%M:%S %p", "%d/%m/%Y %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
            try:
                dt = datetime.strptime(t, pattern)
                break
            except ValueError:
                continue
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=VN_TZ)
    return int(dt.timestamp())


def link_key(url):
    """Khóa so trùng của link: bỏ http/https, www, tham số (utm_source...), dấu "/" cuối."""
    parts = urlsplit((url or "").strip())
    host = parts.netloc.lower().removeprefix("www.")
    return urlunsplit(("", host, parts.path.rstrip("/"), "", "")).lstrip("/")


def _item(title, link, *, source, topic, summary="", image=None, published=None, kind=None, files=(), symbols=()):
    return {
        "id": link_key(link),
        "title": title,
        "link": link,
        "summary": summary,
        "image": image,
        "published": published,
        "source": source,
        "topic": topic,
        "kind": kind,  # tin theo mã của VNDirect: Công bố thông tin, Quyền cổ đông...; tin báo: None
        "files": list(files),  # [{name, url}] file đính kèm (PDF công bố thông tin)
        "symbols": sorted(set(symbols)),
        "groups": [],
        "also": [],  # [{source, link}] báo khác đăng cùng bài
    }


def _image(node, description):
    enclosure = node.find("enclosure")
    if enclosure is not None and enclosure.get("url") and (enclosure.get("type") or "image").startswith("image"):
        return enclosure.get("url").strip()
    for tag in ("thumbnail", "content"):
        media = node.find(MEDIA_NS + tag)
        if media is not None and media.get("url"):
            return media.get("url").strip()
    m = _IMG.search(html.unescape(description or ""))
    return m.group(1).strip() if m else None


def parse_feed(raw, feed):
    """XML RSS -> bài (mới nhất trước, tối đa MAX_PER_FEED). Bài thiếu tiêu đề hoặc link bỏ qua, không làm hỏng cả feed."""
    root = ET.fromstring(raw)
    out = []
    for node in root.iter("item"):
        title = clean_text(node.findtext("title"))
        link = (node.findtext("link") or "").strip()
        if not link.startswith("http"):
            guid = (node.findtext("guid") or "").strip()
            link = guid if guid.startswith("http") else ""
        if not title or not link:
            continue
        description = node.findtext("description") or ""
        out.append(_item(
            title, link, source=feed.source, topic=feed.topic,
            summary=clean_text(description, SUMMARY_CHARS),
            image=_image(node, description),
            published=parse_time(node.findtext("pubDate")),
        ))
    out.sort(key=lambda it: -(it["published"] or 0))
    return out[:MAX_PER_FEED]


_CAFEF_ROW = re.compile(r"<li\b.*?</li>", re.S | re.I)
_CAFEF_TIME = re.compile(r'class="timeTitle">\s*(\d{1,2}/\d{1,2}/\d{4}\s+\d{1,2}:\d{2})')
_CAFEF_LINK = re.compile(r"""class=['"]docnhanhTitle['"][^>]*?\bhref="([^"]+)\"""")
_CAFEF_TEXT = re.compile(r"""class=['"]docnhanhTitle['"].*?>([^<]+)</a>""", re.S)


def parse_cafef_company(page):
    """Danh sách tin doanh nghiệp của CafeF Dữ liệu (HTML) -> bài. Thuộc tính title của link có dấu nháy không thoát nên
    đọc chữ giữa thẻ <a>, không đọc thuộc tính (đo 26/12/2026)."""
    out = []
    for row in _CAFEF_ROW.findall(page or ""):
        when, href, text = _CAFEF_TIME.search(row), _CAFEF_LINK.search(row), _CAFEF_TEXT.search(row)
        title = clean_text(text.group(1)) if text else ""
        if not href or not title:
            continue
        link = urljoin(COMPANY_BASE, href.group(1).split("?", 1)[0])  # bỏ ?utm_source=du-lieu.chn
        out.append(_item(title, link, source="CafeF", topic="Tin doanh nghiệp",
                         published=parse_time(when.group(1)) if when else None))
    return out


def parse_vndirect(rows):
    """Bản ghi API tin của VNDirect -> bài. Chỉ giữ các nhóm trong VND_KINDS và bản tiếng Việt (báo cáo phân tích có thêm bản
    tiếng Anh trùng nội dung). newsDate, newsTime là giờ Việt Nam."""
    out = []
    for r in rows or []:
        kind = VND_KINDS.get(r.get("newsGroup"))
        if not kind or (r.get("locale") or "VN") != "VN":
            continue
        title = clean_text(r.get("newsTitle"))
        link = next((u.strip() for u in (r.get("newsUrl"), r.get("dstockUrl")) if u and u.strip().startswith("http")), "")
        if not title or not link:
            continue
        files = [
            {"name": clean_text(a.get("name")) or "Tệp đính kèm", "url": a["url"].strip()}
            for a in r.get("attachments") or []
            if isinstance(a, dict) and str(a.get("url") or "").strip().startswith("http")
        ]
        source = (r.get("newsSource") or "").strip().upper()
        out.append(_item(
            title, link, source=VND_SOURCES.get(source, source or "VNDirect"), topic=kind, kind=kind, files=files,
            summary=clean_text(r.get("newsAbstract"), SUMMARY_CHARS),
            image=(r.get("thumbnailUrl") or "").strip() or None,
            published=parse_time(f"{r.get('newsDate') or ''} {r.get('newsTime') or '00:00:00'}".strip()),
            symbols=[s.strip().upper() for s in (r.get("tagCodes") or "").split(",") if s.strip()],
        ))
    return out


def tag_symbols(text, known):
    """Mã cổ phiếu nhắc trong chữ: chỉ chuỗi có trong `known` (mã thật), bỏ NOT_TICKERS."""
    return sorted({m for m in _TICKER.findall(text or "") if m in known and m not in NOT_TICKERS})


def keyword_groups(title):
    return [g for g, pattern in _GROUP_RE.items() if pattern.search(title or "")]


def tag(items, known):
    """Gắn `symbols`, `groups` cho bài RSS. known: {mã: (ticker, nhóm ngành hoặc None)}."""
    for it in items:
        found = tag_symbols(f"{it['title']} {it['summary']}", known)
        it["symbols"] = sorted(set(it["symbols"]) | set(found))
        groups = {known[s][1] for s in it["symbols"] if s in known} | set(keyword_groups(it["title"]))
        it["groups"] = [g for g in NEWS_GROUPS if g in groups]
    return items


def _merge(keep, dup):
    """Gộp bài trùng vào bài giữ lại: thêm báo cùng đăng, mã, nhóm; lấy ảnh, tóm tắt nếu bài giữ lại thiếu."""
    seen = {keep["source"]} | {a["source"] for a in keep["also"]}
    for other in [{"source": dup["source"], "link": dup["link"]}, *dup["also"]]:
        if other["source"] not in seen:
            keep["also"].append(other)
            seen.add(other["source"])
    keep["symbols"] = sorted(set(keep["symbols"]) | set(dup["symbols"]))
    keep["groups"] = [g for g in NEWS_GROUPS if g in set(keep["groups"]) | set(dup["groups"])]
    keep["image"] = keep["image"] or dup["image"]
    keep["summary"] = keep["summary"] or dup["summary"]
    keep["files"] = keep["files"] or dup["files"]


def dedupe(items):
    """Bỏ bài trùng: cùng link (một báo đăng ở hai chuyên mục), hoặc tiêu đề gần giống (báo khác đăng lại). Bài giữ lại là
    bản đăng sớm nhất, kèm `also`. Trả mới nhất trước."""
    kept, words_of, postings, by_link = [], [], {}, {}
    for it in sorted(items, key=lambda x: x["published"] or 0):
        if it["id"] in by_link:
            _merge(by_link[it["id"]], it)
            continue
        words = frozenset(_WORDS.findall(it["title"].lower()))
        twin = None
        if len(words) >= MIN_WORDS:
            shared = Counter(i for w in words for i in postings.get(w, ()))
            for i, n in shared.most_common():
                if n / len(words) < SIMILAR:
                    break  # Jaccard <= n / |words|: các bài sau còn ít từ chung hơn
                if n / len(words | words_of[i]) >= SIMILAR:
                    twin = kept[i]
                    break
        if twin is not None:
            _merge(twin, it)
            by_link[it["id"]] = twin
            continue
        index = len(kept)
        kept.append(it)
        words_of.append(words)
        by_link[it["id"]] = it
        if len(words) >= MIN_WORDS:
            for w in words:
                postings.setdefault(w, []).append(index)
    kept.sort(key=lambda x: -(x["published"] or 0))
    return kept


def _short_error(exc):
    text = str(exc)
    return text if len(text) <= 160 else text[:157] + "…"


def _db_symbols():
    """{mã: (ticker, nhóm ngành)} của mã đang giao dịch trong bảng symbols (ETF không phải doanh nghiệp nên bỏ)."""
    from sqlalchemy import select

    from .. import db
    from ..models import Symbol

    rows = db.session.execute(
        select(Symbol.symbol, Symbol.ticker, Symbol.group_name, Symbol.type).where(Symbol.active.is_(True))
    ).all()
    return {s: (t, g) for s, t, g, kind in rows if (kind or "").lower() != "etf"}


# ---------- Dịch vụ ----------
class NewsService:
    def __init__(self, history, timeout=FEED_TIMEOUT, cache_ttl=CACHE_TTL, feeds=FEEDS, symbols=_db_symbols, now=time.time,
                 background=True):
        self._history = history  # HistoryClient: tin gắn mã của VNDirect
        self.timeout = timeout
        self.feeds = tuple(feeds)
        self._ttl = cache_ttl
        self._symbols_of = symbols  # hàm trả {mã: (ticker, nhóm)}; test thay bản giả, khỏi cần database
        self._now = now
        self._background = background  # False: hết hạn thì đọc lại ngay trong request (test cần kết quả chắc chắn)
        self._refreshing = False  # đang có luồng nền đọc lại feed
        self._first = threading.Lock()  # lượt đọc đầu tiên (chưa có bản nào để trả)
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "vi-VN,vi;q=0.9"})
        self._lock = threading.Lock()
        self._latest = None  # (time.monotonic() hết hạn, kết quả latest)
        self._last_good = {}  # feed.key -> bài lần đọc được gần nhất
        self._symbols = None  # (time.monotonic() hết hạn, {mã: (ticker, nhóm)})
        self._company = TTLCache(COMPANY_TTL, max_entries=200)

    # ----- mạng -----
    def _get(self, url, params=None, timeout=None):
        resp = self._session.get(url, params=params, timeout=timeout or self.timeout)
        resp.raise_for_status()
        if len(resp.content) > MAX_FEED_BYTES:
            raise NewsError(f"Nguồn trả quá lớn ({len(resp.content) // 1024} KB): {url}")
        return resp

    def _fetch_feed(self, feed):
        try:
            return parse_feed(self._get(feed.url).content, feed), None
        except (requests.RequestException, ET.ParseError, NewsError) as exc:
            return None, _short_error(exc)

    def _cafef_company(self, symbol):
        params = {"symbol": symbol, "floorID": 0, "configID": 0, "PageIndex": 1, "PageSize": COMPANY_SIZE, "Type": 2}
        try:
            got = parse_cafef_company(self._get(COMPANY_URL, params, timeout=COMPANY_TIMEOUT).text)
        except requests.RequestException as exc:
            raise NewsError(f"Không đọc được tin CafeF: {_short_error(exc)}") from exc
        for it in got:  # trang tin doanh nghiệp của CafeF là tin của chính mã đó
            it["symbols"] = [symbol]
        return got

    def _vnd_company(self, symbol):
        try:
            rows = self._history.news(symbol, COMPANY_SIZE, groups=tuple(VND_KINDS))
        except HistoryError as exc:
            # Lời báo của HistoryClient nói về lịch sử giá: thay bằng lời của mục Tin tức, giữ nguyên lý do gốc.
            raise NewsError(f"Không đọc được tin VNDirect: {_short_error(exc.__cause__ or exc)}") from exc
        # VNDirect gắn mã theo tagCodes; một bài gắn nhiều mã thì chỉ giữ khi mã đang xem đứng trong danh sách đó.
        return [it for it in parse_vndirect(rows) if symbol in it["symbols"]]

    def _known(self):
        now = time.monotonic()
        if self._symbols is None or self._symbols[0] <= now:
            self._symbols = (now + SYMBOLS_TTL, self._symbols_of())
        return self._symbols[1]

    def _tickers(self, items):
        """{mã: ticker} của các mã nhắc trong `items`, để giao diện mở trang biểu đồ (mã lạ, đã hủy niêm yết thì không có)."""
        known = self._known()
        return {s: known[s][0] for it in items for s in it["symbols"] if s in known}

    # ----- tin chung -----
    def latest(self):
        """Tin mọi feed đã gắn mã, nhóm, bỏ trùng, mới nhất trước:
        {"items", "sources": [{key, source, topic, ok, stale, error, count}], "fetched_at"}.

        Giữ CACHE_TTL giây. Hết hạn thì trả ngay bản đang có và đọc lại ở luồng nền: mạng lúc chậm (đo 26/12/2026: cả 14 feed
        mất 4–14 giây) không bắt người mở trang chờ. Chỉ lượt đầu tiên sau khi bật server phải chờ đọc xong."""
        with self._lock:
            hit = self._latest
            fresh = hit is not None and hit[0] > time.monotonic()
            start = hit is not None and not fresh and self._background and not self._refreshing
            if start:
                self._refreshing = True
        if fresh:
            return hit[1]
        if start:
            try:
                known = self._known()  # database: đọc ở luồng của request (luồng nền không có app context)
            except Exception:
                with self._lock:
                    self._refreshing = False
                raise
            threading.Thread(target=self._refresh_later, args=(known,), daemon=True, name="news-refresh").start()
            return hit[1]
        if hit is not None and self._background:
            return hit[1]  # luồng nền đang đọc
        with self._first:  # nhiều người mở cùng lúc thì chỉ một lượt đọc feed, các lượt khác chờ kết quả đó
            with self._lock:
                hit = self._latest
            if hit is not None and (self._background or hit[0] > time.monotonic()):
                return hit[1]
            return self._store(self._refresh(self._known()))

    def _store(self, out):
        with self._lock:
            self._latest = (time.monotonic() + self._ttl, out)
        return out

    def _refresh_later(self, known):
        try:
            self._store(self._refresh(known))
        except NewsError:
            with self._lock:  # mọi feed lỗi: giữ bản cũ, thử lại sau CACHE_TTL
                self._latest = (time.monotonic() + self._ttl, self._latest[1])
        finally:
            with self._lock:
                self._refreshing = False

    def _refresh(self, known):
        now = self._now()
        with ThreadPoolExecutor(max_workers=max(1, min(FETCH_WORKERS, len(self.feeds)))) as pool:
            results = list(pool.map(self._fetch_feed, self.feeds))
        items, status = [], []
        for feed, (got, error) in zip(self.feeds, results):
            stale = got is None and feed.key in self._last_good
            if got is None:
                got = self._last_good.get(feed.key, [])
            else:
                self._last_good[feed.key] = got
            status.append({"key": feed.key, "source": feed.source, "topic": feed.topic, "ok": error is None,
                           "stale": stale, "error": error, "count": len(got)})
            items += [dict(it, also=list(it["also"])) for it in got
                      if it["published"] is None or now - it["published"] <= MAX_AGE]
        if not any(s["ok"] or s["stale"] for s in status):
            raise NewsError("Không đọc được báo nào: " + "; ".join(f"{s['source']} ({s['topic']}): {s['error']}"
                                                              for s in status[:3]))
        items = dedupe(tag(items, known))
        for it in items:
            it["_text"] = fold(f"{it['title']} {it['summary']}")
        return {"items": items, "sources": status, "fetched_at": int(now)}

    def board(self, group=None, source=None, q="", offset=0, limit=PAGE_SIZE, symbol=None):
        """Trang Tin tức: tin lọc theo báo (`source`, tính cả bài báo đó đăng lại), chữ (`q`, không dấu cũng được), nhóm ngành.
        `groups`: số tin mỗi nhóm sau khi lọc báo và chữ (danh sách chọn nhóm), theo thứ tự nhóm của trang Nhóm ngành;
        `all`: số tin khi chưa lọc nhóm (dòng "Tất cả nhóm ngành"); `total`: số tin sau mọi bộ lọc (số trang).

        symbol ("FPT"): chỉ tin về mã đó, lấy như company() (CafeF, VNDirect, bài báo nhắc mã; tối đa COMPANY_MAX tin), rồi
        lọc tiếp báo, chữ, nhóm như trên; `sources` khi đó là trạng thái ba nguồn này. Mã không có trong bảng symbols ->
        ValueError (nguồn trả rỗng chứ không báo lỗi, nên phải tự kiểm)."""
        if symbol:
            symbol = symbol.upper()
            if symbol not in self._known():
                raise ValueError(f"Không có mã {symbol} trên HOSE, HNX, UPCOM")
            data = self._company_data(symbol)
            status = [{"name": s["name"], "ok": s["ok"], "stale": False, "count": s.get("count", 0),
                       "errors": [s["error"]] if s.get("error") else []} for s in data["sources"]]
        else:
            data = self.latest()
            status = _source_status(data["sources"])
        items = data["items"]
        if source:
            items = [it for it in items if it["source"] == source or any(a["source"] == source for a in it["also"])]
        if q:
            needle = fold(q.strip())
            items = [it for it in items if needle in it["_text"]]
        counts = Counter(g for it in items for g in it["groups"])
        everything = len(items)
        if group:
            items = [it for it in items if group in it["groups"]]
        page = items[offset:offset + limit]
        return {
            "items": [_public(it) for it in page],
            "tickers": self._tickers(page),
            "total": len(items),
            "all": everything,
            "next": offset + limit if offset + limit < len(items) else None,
            "groups": [{"name": g, "count": counts[g]} for g in NEWS_GROUPS if counts[g]],
            "sources": status,
            "fetched_at": data["fetched_at"],
        }

    # ----- tin theo mã -----
    def company(self, symbol):
        """Tin về một doanh nghiệp (symbol dạng "FPT"): tin doanh nghiệp CafeF + tin gắn mã VNDirect + bài báo RSS nhắc mã,
        bỏ trùng, mới nhất trước. `sources`: từng nguồn đọc được không. Mọi nguồn lỗi -> NewsError."""
        symbol = symbol.upper()
        data = self._company_data(symbol)
        return {
            "symbol": symbol,
            "items": [_public(it) for it in data["items"]],
            "tickers": self._tickers(data["items"]),
            "sources": data["sources"],
            "fetched_at": data["fetched_at"],
        }

    def _company_data(self, symbol):
        """{items (còn khóa nội bộ _text), sources, fetched_at} tin về một mã; giữ COMPANY_TTL giây khi mọi nguồn đọc được."""
        cached = self._company.get(symbol)
        if cached is not None:
            return cached
        status, items = [], []
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [("CafeF", pool.submit(self._cafef_company, symbol)), ("VNDirect", pool.submit(self._vnd_company, symbol))]
            try:  # bài báo RSS: dùng chung bản tin của trang Tin tức (cần database để gắn mã, nên chạy ở luồng của request)
                rss = [dict(it, also=list(it["also"])) for it in self.latest()["items"] if symbol in it["symbols"]]
                status.append({"name": "Báo (RSS)", "ok": True, "count": len(rss)})
                items += rss
            except NewsError as exc:
                status.append({"name": "Báo (RSS)", "ok": False, "error": str(exc)})
            for name, job in jobs:
                try:
                    got = job.result()
                    status.append({"name": name, "ok": True, "count": len(got)})
                    items += got
                except NewsError as exc:
                    status.append({"name": name, "ok": False, "error": str(exc)})
        if not any(s["ok"] for s in status):
            raise NewsError("; ".join(s["error"] for s in status))
        known = self._known()
        for it in items:  # tin CafeF, VNDirect chưa có nhóm ngành; bài báo RSS đã gắn ở latest()
            if "_text" not in it:
                tag([it], known)
                it["_text"] = fold(f"{it['title']} {it['summary']}")
        out = {"items": dedupe(items)[:COMPANY_MAX], "sources": status, "fetched_at": int(self._now())}
        if all(s["ok"] for s in status):  # có nguồn lỗi thì không giữ: lần mở sau thử lại ngay
            self._company.set(symbol, out)
        return out


def _public(it):
    return {k: v for k, v in it.items() if not k.startswith("_")}


def _source_status(feeds):
    """Trạng thái theo báo (gộp các chuyên mục): ok khi mọi feed đọc được, stale khi có feed đang dùng bài lần trước."""
    out = {}
    for s in feeds:
        row = out.setdefault(s["source"], {"name": s["source"], "ok": True, "stale": False, "count": 0, "errors": []})
        row["count"] += s["count"]
        row["ok"] = row["ok"] and s["ok"]
        row["stale"] = row["stale"] or s["stale"]
        if s["error"]:
            row["errors"].append(f"{s['topic']}: {s['error']}")
    return list(out.values())
