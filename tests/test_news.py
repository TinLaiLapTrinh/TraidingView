"""Tin tức (services/news.py, /api/news, trang /tin-tuc, mục Tin tức của trang biểu đồ).

Feed và trang giả dựng theo đúng hình dạng nguồn thật đối chiếu ngày 26/12/2026 (RSS CafeF, Vietstock, Tuổi Trẻ, Thanh Niên;
danh sách tin doanh nghiệp của CafeF; API tin của VNDirect). Không gọi mạng; test trang dùng SQLite tạm.
"""

import re
from datetime import datetime, timezone

import pytest
import requests

from app import create_app, db
from app.config import Config
from app.models import Symbol
from app.services import news as nw
from app.services.history import HistoryError


def utc(*args):
    return int(datetime(*args, tzinfo=timezone.utc).timestamp())


NOW = utc(2026, 12, 26, 14, 0)  # 21:00 giờ Việt Nam
KNOWN = {  # {mã: (ticker, nhóm)} như bảng symbols
    "VIC": ("HOSE:VIC", "Họ Vin"), "HPG": ("HOSE:HPG", "Thép"), "MZG": ("UPCOM:MZG", "Khác"), "FPT": ("HOSE:FPT", "Công nghệ & Viễn thông"),
    "HCM": ("HOSE:HCM", "Chứng khoán"), "VND": ("HOSE:VND", "Chứng khoán"), "ACB": ("HOSE:ACB", "Ngân hàng"),
}

CAFEF = nw.Feed("cafef-ck", "CafeF", "Chứng khoán", "https://cafef.vn/thi-truong-chung-khoan.rss")
VS_CP = nw.Feed("vietstock-cp", "Vietstock", "Cổ phiếu", "https://vietstock.vn/830/chung-khoan/co-phieu.rss")
VS_CK = nw.Feed("vietstock-ck", "Vietstock", "Chứng khoán", "https://vietstock.vn/144/chung-khoan.rss")
TUOITRE = nw.Feed("tuoitre", "Tuổi Trẻ", "Kinh doanh", "https://tuoitre.vn/rss/kinh-doanh.rss")


def rss(*items):
    return ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/">'
            "<channel><title>x</title>" + "".join(items) + "</channel></rss>").encode("utf-8")


def item(title, link, pub, description="", extra=""):
    return (f"<item><title><![CDATA[{title}]]></title><link>{link}</link><guid>{link}</guid>"
            f"<pubDate>{pub}</pubDate><description><![CDATA[{description}]]></description>{extra}</item>")


CAFEF_RSS = rss(
    item("Miza (MZG) được UBCKNN thông báo đã nhận đầy đủ hồ sơ chào bán", "https://cafef.vn/miza-mzg-188261226164204053.chn",
         "Sat, 26 Dec 26 16:41:00 +0700",
         '<a href="https://cafef.vn/miza.chn"><img src="https://cafefcdn.com/zoom/600_315/mzg.jpg" /></a>Miza tăng vốn.'),
    item("Khối ngoại bán ròng, VIC giữ điểm cho VN-Index trong phiên cuối tuần", "https://cafef.vn/khoi-ngoai-188261226.chn",
         "Sat, 26 Dec 2026 15:10:00 +07", "Nhiều cổ phiếu ngân hàng giảm. Văn phòng tại TP.HCM, tỷ giá USD/VND ổn định."),
)
VS_RSS = rss(
    item("VN-Index mất mốc 1,600 dưới sức ép lan rộng, HPG giảm sâu", "http://vietstock.vn/2026/12/vn-index-mat-moc-1600.htm",
         "Sat, 26 Dec 2026 20:30:00 +0700",
         "<img alt='' width='120' height='90' src='https://image.vietstock.vn/2026/12/26/cp.png'/>VN-Index giảm hơn 70 điểm trong tuần."),
    item("", "http://vietstock.vn/2026/12/khong-tieu-de.htm", "Sat, 26 Dec 2026 20:00:00 +0700"),  # thiếu tiêu đề: bỏ qua
)
TUOITRE_RSS = rss(
    item("Giá thép xây dựng tăng lần thứ ba trong tháng", "https://tuoitre.vn/gia-thep-100261226.htm", "12/26/2026 7:03:00\u202fPM",
         "Các doanh nghiệp thép điều chỉnh giá.",
         '<enclosure url="https://cdn2.tuoitre.vn/thep.png" length="0" type="image/jpeg" />'),
    # Thanh Niên, Tuổi Trẻ có bài mã hóa thực thể hai lần: "ti&amp;ecirc;u" trong XML
    item("Doanh nghiệp phải ti&amp;ecirc;u hủy biên lai giấy", "https://tuoitre.vn/bien-lai.htm", "12/26/2026 6:00:00\u202fPM"),
)


# ---------- Hàm thuần ----------
@pytest.mark.parametrize("text, expected", [
    ("Sat, 26 Dec 2026 20:30:00 +0700", utc(2026, 12, 26, 13, 30)),
    ("Sat, 26 Dec 26 16:41:00 +0700", utc(2026, 12, 26, 9, 41)),  # năm 2 chữ số (CafeF)
    ("Sat, 26 Dec 2026 21:10:00 +07", utc(2026, 12, 26, 14, 10)),  # "+07" là 7 giờ, không phải 7 phút
    ("Sat, 26 Dec 2026 02:13:55 GMT", utc(2026, 12, 26, 2, 13, 55)),
    ("12/26/2026 7:03:00\u202fPM", utc(2026, 12, 26, 12, 3)),  # Tuổi Trẻ: kiểu Mỹ, không ghi múi giờ = giờ Việt Nam
    ("25/12/2026 18:53", utc(2026, 12, 25, 11, 53)),  # tin doanh nghiệp CafeF
    ("2026-12-23 00:00:46", utc(2026, 12, 22, 17, 0, 46)),  # VNDirect newsDate + newsTime
    ("", None),
    ("không phải ngày", None),
])
def test_parse_time_reads_every_format_the_papers_use(text, expected):
    assert nw.parse_time(text) == expected


def test_clean_text_unescapes_strips_tags_and_cuts_at_word():
    assert nw.clean_text("ti&amp;ecirc;u hủy") == "tiêu hủy"
    assert nw.clean_text('<a href="x"><img src="y"></a>  Một   câu <b>ngắn</b>.') == "Một câu ngắn ."
    assert nw.clean_text("một hai ba bốn năm", limit=10) == "một hai…"


def test_fold_ignores_accents_and_case():
    assert "ngan hang" in nw.fold("Lãi suất NGÂN HÀNG tăng")
    assert nw.fold("Đất nền") == "dat nen"


def test_parse_feed_keeps_title_image_summary_and_skips_broken_items():
    items = nw.parse_feed(CAFEF_RSS, CAFEF)
    assert [it["title"][:5] for it in items] == ["Miza ", "Khối "]  # mới nhất trước
    first = items[0]
    assert first["image"] == "https://cafefcdn.com/zoom/600_315/mzg.jpg"
    assert first["summary"] == "Miza tăng vốn."
    assert first["published"] == utc(2026, 12, 26, 9, 41)
    assert first["source"] == "CafeF" and first["topic"] == "Chứng khoán"
    assert first["id"] == "cafef.vn/miza-mzg-188261226164204053.chn"

    vs = nw.parse_feed(VS_RSS, VS_CP)
    assert len(vs) == 1  # bài thiếu tiêu đề bỏ qua, không làm hỏng cả feed
    assert vs[0]["image"] == "https://image.vietstock.vn/2026/12/26/cp.png"  # ảnh trong thẻ img dùng nháy đơn

    tt = nw.parse_feed(TUOITRE_RSS, TUOITRE)
    assert tt[0]["image"] == "https://cdn2.tuoitre.vn/thep.png"  # ảnh ở enclosure
    assert tt[1]["title"] == "Doanh nghiệp phải tiêu hủy biên lai giấy"


def test_parse_feed_cuts_long_feeds():
    many = rss(*(item(f"Bài số {i}", f"https://x.vn/{i}.htm", f"Sat, 26 Dec 2026 {i % 24:02d}:00:00 +0700")
                 for i in range(nw.MAX_PER_FEED + 20)))
    assert len(nw.parse_feed(many, TUOITRE)) == nw.MAX_PER_FEED


def test_tag_symbols_only_keeps_real_tickers_standing_alone():
    assert nw.tag_symbols("VIC giữ điểm cho VN-Index", KNOWN) == ["VIC"]
    assert nw.tag_symbols("Tự doanh mua ròng cổ phiếu HNX", KNOWN) == []  # tên sàn
    assert nw.tag_symbols("Tỷ giá USD/VND, văn phòng TP.HCM, TP HCM", KNOWN) == []  # tiền tệ, thành phố
    assert nw.tag_symbols("Miza (MZG) và XYZ", KNOWN) == ["MZG"]  # XYZ không phải mã thật
    assert nw.tag_symbols("HPG, FPT tăng", KNOWN) == ["FPT", "HPG"]


def test_keyword_groups_match_whole_words_and_case_of_acronyms():
    assert nw.keyword_groups("Giá thép xây dựng tăng") == ["Xây dựng", "Thép"]
    assert "Công nghệ & Viễn thông" not in nw.keyword_groups("Ai sẽ mua cổ phiếu cuối năm?")  # "ai" không phải AI
    assert "Công nghệ & Viễn thông" in nw.keyword_groups("Doanh nghiệp đầu tư AI")
    assert nw.keyword_groups("Lãi suất NGÂN HÀNG giảm") == ["Ngân hàng"]  # chữ thường so không phân biệt hoa thường


def test_tag_sets_groups_from_tickers_and_keywords():
    items = nw.tag(nw.parse_feed(CAFEF_RSS, CAFEF) + nw.parse_feed(TUOITRE_RSS, TUOITRE), KNOWN)
    by = {it["title"][:5]: it for it in items}
    assert by["Miza "]["symbols"] == ["MZG"] and by["Miza "]["groups"] == []  # "Khác" không phải nhóm lọc được
    assert by["Khối "]["symbols"] == ["VIC"] and by["Khối "]["groups"] == ["Họ Vin"]  # "ngân hàng" chỉ có ở tóm tắt
    assert by["Giá t"]["groups"] == ["Xây dựng", "Thép"]


def test_dedupe_merges_same_link_and_reposted_titles():
    a = nw.parse_feed(VS_RSS, VS_CP)[0]
    b = dict(nw.parse_feed(VS_RSS, VS_CK)[0], topic="Chứng khoán")  # cùng bài ở hai chuyên mục Vietstock
    c = nw._item("VN-Index mất mốc 1.600 dưới sức ép lan rộng, HPG giảm sâu", "https://cafef.vn/vn-index-mat-moc.chn",
                 source="CafeF", topic="Chứng khoán", published=a["published"] + 600, symbols=["HPG"])
    d = nw._item("Giá vàng hôm nay tăng mạnh sau kỳ nghỉ lễ Giáng sinh", "https://cafef.vn/gia-vang.chn",
                 source="CafeF", topic="Vĩ mô", published=a["published"] + 60)
    out = nw.dedupe([c, a, d, b])
    assert [it["title"][:8] for it in out] == ["Giá vàng", "VN-Index"]  # mới nhất trước
    kept = out[1]
    assert kept["source"] == "Vietstock"  # bản đăng sớm nhất là bài chính
    assert kept["also"] == [{"source": "CafeF", "link": "https://cafef.vn/vn-index-mat-moc.chn"}]  # không lặp Vietstock
    assert kept["symbols"] == ["HPG"]


def test_parse_cafef_company_reads_text_between_tags():
    page = """<div id="divEvents"><ul class="News_Title_Link">
      <li style="x"><span class="timeTitle">25/12/2026 18:53</span><img src="red_bull.gif">
        <a class='docnhanhTitle' href="/chuyen-gia-fpt-188261225183105.chn?utm_source=du-lieu.chn"
           title="Chuyên gia FPT dùng AI "soi" phần mềm">Chuyên gia FPT dùng AI &quot;soi&quot; phần mềm</a></li>
      <li style="y"><span class="timeTitle">17/12/2026 09:04</span>
        <a class='docnhanhTitle' href="/fpt-bao-tin-vui-18826121709021018.chn" title="FPT báo tin vui">FPT báo tin vui</a></li>
      <li>không có link</li></ul></div>"""
    items = nw.parse_cafef_company(page)
    assert [it["title"] for it in items] == ['Chuyên gia FPT dùng AI "soi" phần mềm', "FPT báo tin vui"]
    assert items[0]["link"] == "https://cafef.vn/chuyen-gia-fpt-188261225183105.chn"  # bỏ ?utm_source
    assert items[0]["published"] == utc(2026, 12, 25, 11, 53)
    assert items[0]["source"] == "CafeF" and items[0]["kind"] is None


VND_ROWS = [
    {"newsGroup": "international_news", "tagCodes": "FPT,VTP,HVN", "newsTitle": "Chuyến thăm Hoa Kỳ", "newsDate": "2026-12-14",
     "newsTime": "00:00:46", "newsSource": "TAPCHICONGTHUONG", "newsUrl": "https://tapchicongthuong.vn/a", "locale": "VN"},
    {"newsGroup": "rights_disclosure", "tagCodes": "FPT", "newsTitle": "FPT: Thông báo ngày đăng ký cuối cùng tạm ứng cổ tức",
     "newsAbstract": "", "newsDate": "2026-11-19", "newsTime": "13:35:39", "newsSource": "HOSE",
     "newsUrl": "https://www.hsx.vn/vi/tin-tuc/fpt-thong-bao", "locale": "VN",
     "attachments": [{"name": "20261118 - FPT - TB.pdf", "url": "https://www.vndirect.com.vn/a.pdf"}, {"name": "x", "url": ""}]},
    {"newsGroup": "analytic_report", "tagCodes": "FPT", "newsTitle": "FPT - 3Q26 earning review", "newsDate": "2026-11-19",
     "newsTime": "13:44:40", "newsSource": "VNDIRECT", "newsUrl": "https://www.vndirect.com.vn/?p=1", "locale": "EN_GB"},
    {"newsGroup": "company_news", "tagCodes": "FPT", "newsTitle": "Tập đoàn FPT mở rộng hợp tác với Nhật Bản",
     "newsAbstract": "Tại Diễn đàn hợp tác", "thumbnailUrl": "https://img/x.jpg", "newsDate": "2026-11-10",
     "newsTime": "00:00:06", "newsSource": "TAPCHICONGTHUONG", "newsUrl": "https://tapchicongthuong.vn/b", "locale": "VN"},
]


def test_parse_vndirect_keeps_company_groups_in_vietnamese():
    items = nw.parse_vndirect(VND_ROWS)
    assert [it["kind"] for it in items] == ["Quyền cổ đông", "Tin doanh nghiệp"]  # bỏ tin thế giới, bản tiếng Anh
    rights = items[0]
    assert rights["source"] == "HOSE"
    assert rights["published"] == utc(2026, 11, 19, 6, 35, 39)  # 13:35:39 giờ Việt Nam
    assert rights["files"] == [{"name": "20261118 - FPT - TB.pdf", "url": "https://www.vndirect.com.vn/a.pdf"}]
    assert items[1]["source"] == "Tạp chí Công Thương" and items[1]["image"] == "https://img/x.jpg"
    assert items[1]["symbols"] == ["FPT"]


# ---------- Dịch vụ (nguồn giả) ----------
class FakeResponse:
    def __init__(self, body):
        self.content = body if isinstance(body, bytes) else body.encode("utf-8")
        self.text = self.content.decode("utf-8")

    def raise_for_status(self):
        pass


class FakeSession:
    """url -> nội dung (bytes/str) hoặc Exception; ghi lại các lần gọi."""

    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append(url)
        page = self.pages.get(url)
        if isinstance(page, Exception):
            raise page
        if page is None:
            raise requests.ConnectionError(f"không có {url}")
        return FakeResponse(page)


class FakeHistory:
    def __init__(self, rows=VND_ROWS, fail=False):
        self.rows, self.fail, self.calls = rows, fail, []

    def news(self, code, size=20, groups=()):
        self.calls.append((code, size, groups))
        if self.fail:
            raise HistoryError("Không lấy được lịch sử giá: timeout") from requests.Timeout("đọc quá 10 giây")
        return self.rows


def service(pages, feeds=(CAFEF, VS_CP, VS_CK, TUOITRE), history=None, ttl=180):
    svc = nw.NewsService(history or FakeHistory(), cache_ttl=ttl, feeds=feeds, symbols=lambda: KNOWN,
                         now=lambda: NOW, background=False)
    svc._session = FakeSession(pages)
    return svc


PAGES = {CAFEF.url: CAFEF_RSS, VS_CP.url: VS_RSS, VS_CK.url: VS_RSS, TUOITRE.url: TUOITRE_RSS}


def test_latest_merges_feeds_drops_duplicates_and_caches():
    svc = service(dict(PAGES))
    data = svc.latest()
    titles = [it["title"] for it in data["items"]]
    assert len(titles) == 5  # bài Vietstock ở hai chuyên mục chỉ còn một
    assert titles[0].startswith("VN-Index")  # 20:30 là bài mới nhất
    assert all(s["ok"] for s in data["sources"]) and data["fetched_at"] == NOW
    calls = len(svc._session.calls)
    svc.latest()
    assert len(svc._session.calls) == calls  # còn hạn: không đọc lại


def test_latest_keeps_last_good_items_of_a_failing_feed():
    svc = service(dict(PAGES), ttl=0)  # hết hạn ngay: mỗi lần gọi đọc lại
    svc.latest()
    svc._session.pages[CAFEF.url] = requests.Timeout("quá giờ")
    data = svc.latest()
    cafef = next(s for s in data["sources"] if s["key"] == "cafef-ck")
    assert not cafef["ok"] and cafef["stale"] and "quá giờ" in cafef["error"]
    assert any(it["source"] == "CafeF" for it in data["items"])  # vẫn hiện bài lần trước


def test_latest_raises_when_no_paper_was_ever_read():
    svc = service({})
    with pytest.raises(nw.NewsError, match="Không đọc được báo nào"):
        svc.latest()


def test_latest_drops_items_older_than_a_week():
    old = rss(item("Bài cũ từ tháng trước về VIC", "https://tuoitre.vn/cu.htm", "Sat, 21 Nov 2026 08:00:00 +0700"))
    svc = service({TUOITRE.url: old}, feeds=(TUOITRE,))
    assert svc.latest()["items"] == []


def test_board_filters_by_source_text_and_group_and_pages():
    svc = service(dict(PAGES))
    allb = svc.board(limit=2)
    assert allb["total"] == 5 and len(allb["items"]) == 2 and allb["next"] == 2
    assert {g["name"]: g["count"] for g in allb["groups"]} == {"Họ Vin": 1, "Xây dựng": 1, "Thép": 2}
    assert all("_text" not in it for it in allb["items"])  # khóa nội bộ không ra ngoài
    assert svc.board(offset=4, limit=2)["next"] is None

    thep = svc.board(group="Thép")
    assert [it["title"][:8] for it in thep["items"]] == ["VN-Index", "Giá thép"]
    assert thep["total"] == 2 and thep["all"] == 5  # "all": số tin khi chưa lọc nhóm, cho dòng "Tất cả nhóm ngành"
    assert thep["tickers"] == {"HPG": "HOSE:HPG"}  # chip mã mở trang biểu đồ

    assert svc.board(q="gia thep")["total"] == 1  # không dấu vẫn tìm được
    tt = svc.board(source="Tuổi Trẻ")
    assert {it["source"] for it in tt["items"]} == {"Tuổi Trẻ"} and tt["total"] == 2
    assert [s["name"] for s in tt["sources"]] == ["CafeF", "Vietstock", "Tuổi Trẻ"]


def test_company_merges_cafef_vndirect_and_papers_and_caches():
    cafef_page = """<li><span class="timeTitle">26/12/2026 08:00</span>
        <a class='docnhanhTitle' href="/hpg-188.chn">Hòa Phát khởi công dự án mới</a></li>"""
    pages = dict(PAGES, **{nw.COMPANY_URL: cafef_page})
    hist = FakeHistory(rows=[dict(VND_ROWS[3], tagCodes="HPG", newsTitle="Hòa Phát được vinh danh")])
    svc = service(pages, history=hist)
    out = svc.company("hpg")
    assert out["symbol"] == "HPG"
    assert [it["title"][:12] for it in out["items"]] == ["VN-Index mất", "Hòa Phát khở", "Hòa Phát đượ"]
    assert {s["name"]: s["count"] for s in out["sources"]} == {"Báo (RSS)": 1, "CafeF": 1, "VNDirect": 1}
    assert hist.calls == [("HPG", nw.COMPANY_SIZE, tuple(nw.VND_KINDS))]  # nhóm tin lọc ngay ở VNDirect
    svc.company("HPG")
    assert len(hist.calls) == 1  # giữ COMPANY_TTL giây


def test_company_reports_failed_source_and_does_not_cache_it():
    hist = FakeHistory(fail=True)
    svc = service(dict(PAGES, **{nw.COMPANY_URL: ""}), history=hist)
    out = svc.company("FPT")
    vnd = next(s for s in out["sources"] if s["name"] == "VNDirect")
    assert not vnd["ok"] and vnd["error"] == "Không đọc được tin VNDirect: đọc quá 10 giây"  # lý do gốc, không nói "lịch sử giá"
    svc.company("FPT")
    assert len(hist.calls) == 2  # có nguồn lỗi: lần sau thử lại ngay


def test_company_drops_vndirect_items_not_tagged_with_the_symbol():
    svc = service(dict(PAGES, **{nw.COMPANY_URL: ""}), history=FakeHistory(rows=[dict(VND_ROWS[3], tagCodes="VNM")]))
    assert all(it["source"] != "Tạp chí Công Thương" for it in svc.company("FPT")["items"])


def test_company_raises_when_every_source_fails():
    svc = service({}, history=FakeHistory(fail=True))
    with pytest.raises(nw.NewsError):
        svc.company("FPT")


def test_history_news_asks_vndirect_for_symbol_and_news_groups(monkeypatch):
    from app.services.history import NEWS_URL, HistoryClient

    seen = []
    client = HistoryClient()
    monkeypatch.setattr(client, "_get_json", lambda url, params: seen.append((url, params)) or {"data": []})
    client.news("FPT", 20)
    client.news("FPT", 20, groups=("disclosure", "company_news"))
    # Cú pháp q của VNDirect, đo 28/12/2026: "~" là "và", "," là "hoặc"
    assert [p["q"] for _, p in seen] == ["tagCodes:FPT", "tagCodes:FPT~newsGroup:disclosure,company_news"]
    assert seen[0][0] == NEWS_URL


def test_board_by_symbol_uses_company_news_then_filters_source_and_text():
    cafef_page = """<li><span class="timeTitle">26/12/2026 08:00</span>
        <a class='docnhanhTitle' href="/hpg-188.chn">Hòa Phát khởi công dự án mới</a></li>"""
    hist = FakeHistory(rows=[dict(VND_ROWS[1], tagCodes="HPG", newsTitle="HPG: Thông báo ngày đăng ký cuối cùng")])
    svc = service(dict(PAGES, **{nw.COMPANY_URL: cafef_page}), history=hist)
    out = svc.board(symbol="hpg")
    assert out["total"] == 3  # bài báo nhắc HPG + tin CafeF + công bố thông tin của HOSE (qua VNDirect)
    assert {it["source"] for it in out["items"]} == {"Vietstock", "CafeF", "HOSE"}
    assert all("HPG" in it["symbols"] for it in out["items"])
    assert all("_text" not in it for it in out["items"])
    assert {g["name"]: g["count"] for g in out["groups"]} == {"Thép": 3}  # tin CafeF, VNDirect cũng có nhóm ngành của mã
    assert [s["name"] for s in out["sources"]] == ["Báo (RSS)", "CafeF", "VNDirect"]
    assert all(s["ok"] and s["errors"] == [] for s in out["sources"])

    assert [it["source"] for it in svc.board(symbol="HPG", source="HOSE")["items"]] == ["HOSE"]
    assert svc.board(symbol="HPG", q="khoi cong")["total"] == 1  # không dấu vẫn tìm được
    assert svc.board(symbol="HPG", group="Ngân hàng")["total"] == 0
    assert len(hist.calls) == 1  # bốn lần lọc dùng chung một lần đọc nguồn (giữ COMPANY_TTL giây)


def test_board_by_symbol_rejects_symbol_not_on_the_exchanges():
    hist = FakeHistory()
    svc = service(dict(PAGES), history=hist)
    with pytest.raises(ValueError, match="Không có mã ZZZ"):
        svc.board(symbol="ZZZ")
    assert hist.calls == []  # nguồn trả rỗng chứ không báo lỗi với mã sai: kiểm trước, không gọi


# ---------- API và trang ----------
class FakeNews:
    def __init__(self, fail=False):
        self.fail, self.calls = fail, []

    def board(self, **kwargs):
        self.calls.append(("board", kwargs))
        if self.fail:
            raise nw.NewsError("Không đọc được báo nào")
        return {"items": [], "tickers": {}, "total": 0, "next": None, "groups": [], "sources": [], "fetched_at": NOW}

    def company(self, symbol):
        self.calls.append(("company", symbol))
        return {"symbol": symbol, "items": [], "tickers": {}, "sources": [], "fetched_at": NOW}


@pytest.fixture
def app(tmp_path):
    cfg = type("TestConfig", (Config,), {
        "DB_BACKEND": "sqlite",  # luôn SQLite tạm, bất kể .env đang chọn DB nào
        "SQLITE_PATH": str(tmp_path / "news.db"),
        "VPS_ENABLED": False,
        "DNSE_API_KEY": "",
    })
    app = create_app(cfg)
    app.config["TESTING"] = True
    with app.app_context():
        db.create_all()
        db.session.add(Symbol(ticker="HOSE:FPT", symbol="FPT", exchange="HOSE", type="stock", name="FPT", active=True))
        db.session.commit()
    app.extensions["news"] = FakeNews()
    return app


def test_api_news_passes_filters_and_clamps_limit(app):
    r = app.test_client().get("/api/news?group=Ngân hàng&source=CafeF&q=lãi suất&offset=30&limit=500")
    assert r.status_code == 200
    assert app.extensions["news"].calls == [
        ("board", {"group": "Ngân hàng", "source": "CafeF", "q": "lãi suất", "offset": 30, "limit": nw.MAX_PAGE})]


def test_api_news_passes_symbol_without_exchange(app):
    r = app.test_client().get("/api/news?symbol=hose:fpt&source=HOSE")
    assert r.status_code == 200
    assert app.extensions["news"].calls == [
        ("board", {"group": None, "source": "HOSE", "q": "", "offset": 0, "limit": nw.PAGE_SIZE, "symbol": "FPT"})]


@pytest.mark.parametrize("query", ["group=Không có", "source=VnExpress", "limit=abc", "symbol=F", "symbol=FPT;DROP",
                                   "source=HOSE"])  # nguồn của VNDirect chỉ có khi lọc theo mã
def test_api_news_rejects_unknown_filters(app, query):
    r = app.test_client().get(f"/api/news?{query}")
    assert r.status_code == 400 and "error" in r.get_json()


def test_api_news_reports_source_error_as_502(app):
    app.extensions["news"] = FakeNews(fail=True)
    r = app.test_client().get("/api/news")
    assert r.status_code == 502 and "Không đọc được" in r.get_json()["error"]


def test_api_news_symbol_picks_scope_by_ticker(app):
    c, fake = app.test_client(), app.extensions["news"]
    assert c.get("/api/news/symbol/hose:fpt").get_json()["scope"] == "company"
    assert fake.calls[-1] == ("company", "FPT")
    body = c.get("/api/news/symbol/NGANH:NGAN_HANG").get_json()
    assert body["scope"] == "group" and body["group"] == "Ngân hàng"
    assert fake.calls[-1] == ("board", {"group": "Ngân hàng", "limit": nw.COMPANY_MAX})
    assert c.get("/api/news/symbol/HOSE:VNINDEX").get_json()["scope"] == "market"


@pytest.mark.parametrize("ticker", ["NASDAQ:AAPL", "FPT", "NGANH:KHONG_CO"])
def test_api_news_symbol_rejects_other_tickers(app, ticker):
    assert app.test_client().get(f"/api/news/symbol/{ticker}").status_code in (400, 404)


def test_news_page_and_nav_link_above_account_slot(app):
    html = app.test_client().get("/tin-tuc").get_data(as_text=True)
    assert "js/news.js" in html and "js/news-core.js" in html
    nav = re.search(r'<nav class="side-nav".*?</nav>', html, re.S).group(0)
    links = re.findall(r'<a href="([^"]+)" class="tab([^"]*)"', nav)
    # Tin tức là mục cuối, ngay dưới Quản lý danh mục; đáy thanh là chỗ trống dành cho tài khoản
    assert links[-1][0] == "/tin-tuc" and "active" in links[-1][1]
    assert nav.index('href="/tin-tuc"') < nav.index('class="side-nav-account"')


def test_news_page_has_compact_filters_and_pager(app):
    html = app.test_client().get("/tin-tuc").get_data(as_text=True)
    select = re.search(r'<select id="nw-source".*?</select>', html, re.S).group(0)
    options = re.findall(r'<option value="([^"]*)">', select.split("<optgroup")[0])
    assert options == [""] + list(nw.SOURCES)  # nguồn là ô chọn, dòng đầu "Tất cả nguồn"
    filing = re.findall(r'<option value="([^"]*)">', select.split("<optgroup")[1])
    assert filing == list(nw.FILING_SOURCES) and "HOSE" in filing and "CafeF" not in filing
    assert 'id="nw-symbol"' in html  # ô mã cổ phiếu
    assert 'id="nw-group"' in html and 'role="combobox"' in html and 'id="nw-group-list"' in html
    assert 'id="nw-pager"' in html and 'id="nw-more"' not in html  # thanh số trang thay nút "Xem thêm"
    assert f'pageSize: {nw.PAGE_SIZE}' in html and nw.PAGE_SIZE == 10


def test_symbol_page_has_news_side_panel(app):
    html = app.test_client().get("/symbol/HOSE:FPT").get_data(as_text=True)
    assert 'data-side="news"' in html and "js/news-panel.js" in html
    assert html.index("js/stock-panel.js") < html.index("js/news-panel.js")  # news-panel.js cần window.SidePanel
