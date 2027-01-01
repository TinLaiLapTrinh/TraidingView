"""Test giao diện: mở trang bằng trình duyệt thật rồi bấm, gõ như người dùng. Dữ liệu giả ở conftest.py.

Mọi test ở đây còn tự kiểm hai điều nữa: trang không có lỗi JavaScript, server không lỗi 500 (fixture no_page_errors).
"""

import re

import pytest
from playwright.sync_api import TimeoutError as Timeout
from playwright.sync_api import expect

PAGES = {  # đường dẫn: tên mục được tô trong danh mục bên trái
    "/": "Tổng quan",
    "/bang-gia": "Bảng giá",
    "/nhom-nganh": "Nhóm ngành",
    "/filter": "Bộ lọc",
    "/tin-hieu": "Tín hiệu",
    "/rrg": "RRG ngành",
    "/hang-hoa": "Hàng hóa",
    "/lai-suat": "Lãi suất và tỷ giá",
    "/quan-ly-danh-muc": "Quản lý danh mục",
    "/tin-tuc": "Tin tức",
}


# Nhiều trang tự bắt lỗi JavaScript rồi hiện câu lỗi trong trang, nên không thành lỗi của trình duyệt: phải tìm theo chữ.
SCRIPT_ERROR = re.compile(r"is not defined|is not a function|is not iterable|Cannot (read|set) propert")

# Lỗi đã biết (đo 28/12/2026), chưa sửa: sửa xong thì xóa khỏi đây để test canh lại.
WIDE_ON_PHONE = {
    "/lai-suat": "nguồn sập thì câu báo lỗi có địa chỉ dài, không xuống dòng",
    "/quan-ly-danh-muc": "ô tra cứu rộng hơn màn 2px",
}


# Phông cố định khi đo bề ngang. Trang dùng phông của máy: chữ trên Linux rộng hơn Windows, cùng một trang máy này đạt máy kia hỏng.
# Inter có sẵn trong dự án (ảnh bản tin), nên máy nào cũng đo ra một số.
FIXED_FONT = "".join(
    f'@font-face {{ font-family: "Inter {part}"; font-weight: {weight}; src: url(/static/vendor/fonts/inter-{part}-{weight}-normal.woff2); }}'
    for part in ("latin", "vietnamese") for weight in (400, 700)
) + '* { font-family: "Inter latin", "Inter vietnamese" !important; }'


def settle(page):
    """Chờ trang gọi xong API để bắt cả lỗi đến muộn. Trang có luồng SSE (Lãi suất, RRG) không bao giờ im: chờ tối đa 2,5 giây."""
    try:
        page.wait_for_load_state("networkidle", timeout=2500)
    except Timeout:
        pass


def symbols(page):
    """Mã đang hiện trên Bảng giá, theo thứ tự dòng."""
    return page.locator("#rows .sym").all_inner_texts()


# ---------- Khung chung ----------
@pytest.mark.parametrize("path", PAGES)
def test_every_page_opens_with_its_menu_item_marked(page, path):
    page.goto(path)
    expect(page.locator("#side-nav .tab.active")).to_have_text(re.compile(rf"^{PAGES[path]}"))
    settle(page)
    page.evaluate("SignalWatch.refresh()")  # bình thường tự chạy sau 1,5 giây: gọi luôn cho khỏi chờ
    expect(page.locator("body")).not_to_contain_text(SCRIPT_ERROR)


@pytest.mark.parametrize("path", [
    pytest.param(p, marks=pytest.mark.xfail(reason=WIDE_ON_PHONE[p])) if p in WIDE_ON_PHONE else p for p in [*PAGES, "/symbol/HOSE:FPT"]
])
def test_no_sideways_scroll_on_a_phone(page, path):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(path)
    settle(page)
    page.add_style_tag(content=FIXED_FONT)
    wide = page.evaluate("""() => {
      const root = document.documentElement;
      root.scrollWidth; // bắt trình duyệt dàn trang lại: lúc này nó mới bắt đầu tải phông
      return document.fonts.ready.then(() => root.scrollWidth - root.clientWidth);
    }""")
    assert wide <= 1, f"{path} tràn ngang {wide}px trên màn 390px"


def test_side_menu_opens_by_click_and_closes_by_escape(page):
    page.goto("/bang-gia")
    button, menu = page.locator("#nav-toggle"), page.locator("#side-nav")
    button.click()
    expect(button).to_have_attribute("aria-expanded", "true")
    expect(menu).to_be_in_viewport()
    page.keyboard.press("Escape")
    expect(button).to_have_attribute("aria-expanded", "false")
    button.click()
    menu.get_by_role("link", name="Bộ lọc").click()
    expect(page).to_have_url(re.compile("/filter"))


def test_theme_switch_is_remembered(page):
    page.goto("/bang-gia")
    html = page.locator("html")
    expect(html).to_have_attribute("data-theme", "dark")
    page.locator("#theme-switch").click()
    expect(html).to_have_attribute("data-theme", "light")
    page.reload()
    expect(html).to_have_attribute("data-theme", "light")


def test_search_box_lists_matches_and_enter_opens_the_first(page):
    page.goto("/bang-gia")
    page.locator("#global-search").fill("hpg")
    expect(page.locator("#search-results a").first).to_contain_text("HPG")
    page.keyboard.press("Enter")
    expect(page).to_have_url(re.compile(r"/symbol/HOSE(:|%3A)HPG"))


# ---------- Trang chủ ----------
def mood_gauge(label, score, prev, psy, ulcer, days):
    note = f"trong {days[0]} phiên gần nhất", f"Ulcer Index {days[1]} phiên của chỉ số"
    return {"group": label, "label": label, "note": f"Nhóm {label}", "score": score, "prev": prev, "parts": [
        {"key": "psy", "label": "PSY", "value": psy, "prev": psy, "note": note[0], "weight": 1.0},
        {"key": "ulcer", "label": "Ulcer", "value": ulcer, "prev": ulcer, "note": note[1], "weight": 1.0},
        {"key": "trend", "label": "Xu hướng giá", "value": 5.0, "prev": 5.0, "note": "", "weight": 0.0}]}


# Số thật /api/home/mood phiên 25/12/2026 (như tests/js/home-report.fixture.js); SmallCap trung hạn để trống như khi chưa đủ phiên
MOOD = {
    "session": "2026-12-25", "live": None, "zone_names": {"fear": "Sợ hãi", "neutral": "Trung tính", "greed": "Hưng phấn"},
    "frames": {
        "short": {"zones": [25, 75], "gauges": [
            mood_gauge("VN30", 36.4, 40.6, 33.3, 39.4, (12, 14)), mood_gauge("VNINDEX", 40.4, 42.4, 33.3, 47.4, (12, 14)),
            mood_gauge("MidCap", 41.4, 42.2, 33.3, 49.4, (12, 14)), mood_gauge("SmallCap", 34.7, 37.9, 41.7, 27.8, (12, 14))]},
        "mid": {"zones": [25, 75], "gauges": [
            mood_gauge("VN30", 18.0, 28.7, 21.0, 15.0, (24, 50)), mood_gauge("VNINDEX", 27.5, 25.6, 37.5, 17.4, (24, 50)),
            mood_gauge("MidCap", 81.5, 45.5, 83.0, 80.0, (24, 50)), {"group": "SMALLCAP", "label": "SmallCap", "note": "Nhóm", "score": None}]},
    },
}


def test_mood_dials_point_at_the_score_and_follow_the_timeframe(page):
    page.route("**/api/home/mood", lambda route: route.fulfill(json=MOOD))
    page.goto("/")
    dials = page.locator("#hm-mood .hm-gauge")
    expect(dials).to_have_count(4)
    vn30 = page.locator('.hm-gauge[data-gauge="VN30"]')
    expect(vn30).to_contain_text("36")
    expect(vn30).to_contain_text("Trung tính")
    expect(vn30.locator(".needle")).to_have_attribute("style", re.compile(r"rotate\(65\.5deg\)"))
    faint = vn30.locator("svg *").evaluate_all("xs => xs.filter(x => getComputedStyle(x).opacity !== '1' || /rgba/.test(getComputedStyle(x).stroke)).length")
    assert faint == 0  # người dùng 28/12/2026: cung, kim và vạch phiên trước không dùng màu trong suốt
    expect(vn30).to_have_attribute("title", re.compile("PSY 12 phiên: 33,3 và Ulcer 14 phiên: 39,4"))
    expect(vn30).not_to_have_attribute("title", re.compile("Xu hướng giá"))  # phần tham khảo không vào điểm thì không kể

    page.locator('#hm-mood-frame [data-frame="mid"]').click()
    expect(vn30).to_contain_text("Sợ hãi")
    expect(vn30.locator(".needle")).to_have_attribute("style", re.compile(r"rotate\(32\.4deg\)"))
    expect(page.locator('.hm-gauge[data-gauge="MidCap"]')).to_contain_text("Hưng phấn")
    small = page.locator('.hm-gauge[data-gauge="SmallCap"]')
    expect(small).to_contain_text("Chưa đủ số")
    expect(small.locator(".needle")).to_have_count(0)


def test_brief_box_opens_short_and_long_and_closes(page):
    """Ô "Xuất ảnh bản tin ▾" (người dùng yêu cầu 01/01/2027): mũi tên mở danh sách Ngắn / Dài; Esc, bấm ra ngoài thì đóng."""
    page.goto("/")
    btn, menu = page.locator("#hm-export-btn"), page.locator("#hm-export-menu")
    expect(btn).to_contain_text("Xuất ảnh bản tin")
    expect(menu).to_be_hidden()
    btn.click()
    expect(btn).to_have_attribute("aria-expanded", "true")
    expect(menu.get_by_role("menuitem")).to_have_count(2)
    expect(menu.get_by_role("menuitem").nth(0)).to_contain_text("Ngắn")
    expect(menu.get_by_role("menuitem").nth(1)).to_contain_text("Dài")
    page.keyboard.press("Escape")
    expect(menu).to_be_hidden()
    expect(btn).to_have_attribute("aria-expanded", "false")
    btn.click()
    page.locator("main").first.click(position={"x": 5, "y": 5})
    expect(menu).to_be_hidden()
    btn.focus()
    page.keyboard.press("ArrowDown")
    expect(menu.get_by_role("menuitem").nth(0)).to_be_focused()


def test_short_brief_downloads_one_4x5_png(page):
    page.route("**/api/home/mood", lambda route: route.fulfill(json=MOOD))
    page.goto("/")
    settle(page)
    page.locator("#hm-export-btn").click()
    with page.expect_download(timeout=30000) as info:
        page.get_by_role("menuitem", name=re.compile("Ngắn")).click()
    assert re.fullmatch(r"Ban_tin_VNINDEX_\d{8}_ngan\.png", info.value.suggested_filename)
    png = open(info.value.path(), "rb").read()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")
    assert (width, height) == (2160, 2700)  # 1080 × 1350 ở tỷ lệ 2: khung 4:5
    expect(page.locator("#hm-export-btn")).to_be_enabled()


# ---------- Bảng giá ----------
def board_codes(page):
    return page.locator("#bd-rows .sym").all_inner_texts()


def test_price_board_shows_order_book_and_colors(page):
    page.goto("/bang-gia?view=HOSE")
    row = page.locator('tr[data-ticker="HOSE:FPT"]')
    expect(row.locator('[data-f="price"]')).to_have_text("102,00")
    expect(row.locator('[data-f="price"]')).to_have_class(re.compile(r"\bup\b"))
    expect(row.locator('[data-f="b1"]')).to_have_text("101,90")
    expect(row.locator('[data-f="bv1"]')).to_have_text("2.500")
    expect(row.locator('[data-f="pct"]')).to_have_text("+2,00%")
    down = page.locator('tr[data-ticker="HOSE:VIC"] [data-f="change"]')
    expect(down).to_have_text("-0,30")
    expect(down).to_have_class(re.compile(r"\bdown\b"))
    expect(page.locator("#status")).to_contain_text("SSI")
    expect(page.locator("#bd-tabs")).not_to_contain_text("HNX")  # cổ phiếu HNX đã sang HOSE


def test_price_board_plus_minus_sort_and_pin(page):
    page.goto("/bang-gia?view=HOSE")
    expect(page.locator("#bd-rows .sym")).to_have_count(4)
    page.locator('[data-gain="desc"]').click()
    assert board_codes(page) == ["FPT", "SHS", "HPG", "VIC"]
    page.locator('[data-gain="asc"]').click()
    assert board_codes(page) == ["VIC", "HPG", "FPT", "SHS"]
    page.locator('tr[data-ticker="HOSE:SHS"] .bd-pin').click()
    assert board_codes(page) == ["SHS", "VIC", "HPG", "FPT"]
    page.reload()
    expect(page.locator("#bd-rows .sym").first).to_have_text("SHS")
    assert board_codes(page) == ["SHS", "VIC", "HPG", "FPT"]  # ghim nằm trong trình duyệt, cách sắp xếp nằm trên URL
    page.locator('[data-gain="asc"]').click()
    expect(page.locator('[data-gain="asc"]')).to_have_attribute("aria-pressed", "false")


def test_price_board_filters_sectors_and_scrolls(page):
    page.goto("/bang-gia?view=UPCOM")
    expect(page.locator("#bd-count")).to_have_text("26 mã")
    page.locator("#bd-scroll").evaluate("el => el.scrollTo(0, el.scrollHeight)")
    expect(page.locator('tr[data-ticker="UPCOM:T25"]')).to_be_in_viewport()
    page.locator("#bd-sector").select_option(label="Thép (1)")
    expect(page.locator("#bd-rows .sym")).to_have_text(["HPG"])
    page.locator('[data-view="HOSE"]').click()
    page.locator("#bd-filter").fill("hoa phat")
    expect(page.locator("#bd-rows .sym")).to_have_text(["HPG"])
    expect(page).to_have_url(re.compile("q=hoa"))  # gửi link được
    page.locator("#bd-filter").fill("khongco")
    expect(page.locator("#bd-rows")).to_contain_text("Không có mã khớp")


def test_price_board_updates_changed_rows_during_the_session(page):
    """Trong phiên: trang tự hỏi lại kèm since, chỉ nhận dòng đổi; ô đổi số nháy, dòng khác giữ nguyên, đang sắp theo % thì xếp lại."""
    asked = []

    def board(route):
        asked.append(route.request.url)
        data = route.fetch().json()
        data["trading"] = True
        if len(asked) > 1:
            full = page.request.get("/api/board?view=HOSE").json()
            at = {f: i for i, f in enumerate(full["fields"])}
            vic = next(r for r in full["rows"] if r[at["symbol"]] == "VIC")
            vic[at["price"]], vic[at["change"]], vic[at["pct"]] = 10_600, 600, 6.0
            data.update(full=False, rows=[vic], seq=full["seq"])
        route.fulfill(json=data)

    page.route("**/api/board?*", board)
    page.goto("/bang-gia?view=HOSE&sort=pct&order=desc")
    expect(page.locator("#bd-rows .sym").first).to_have_text("FPT")
    price = page.locator('tr[data-ticker="HOSE:VIC"] [data-f="price"]')
    expect(price).to_have_text("10,60")
    expect(price).to_have_class(re.compile("flash-up"))
    assert board_codes(page) == ["VIC", "FPT", "SHS", "HPG"]
    assert "since=" in asked[1] and not asked[1].endswith("since=0")


def test_price_board_on_a_phone_shows_the_price_next_to_the_code(page):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("/bang-gia?view=HOSE")
    row = page.locator('tr[data-ticker="HOSE:FPT"]')
    expect(row.locator('[data-f="price"]')).to_be_in_viewport(ratio=1)
    expect(row.locator('[data-f="pct"]')).to_be_in_viewport(ratio=1)


def test_price_board_columns_and_unit_are_remembered(page):
    page.goto("/bang-gia?view=HOSE")
    expect(page.locator('tr[data-ticker="HOSE:FPT"] [data-f="b3"]')).to_have_count(1)
    page.locator("#bd-gear").click()
    page.locator('[data-part="depth"]').uncheck()
    page.locator('[name="bd-unit"][value="d"]').check()
    page.reload()
    expect(page.locator('tr[data-ticker="HOSE:FPT"] [data-f="price"]')).to_have_text("102.000")
    expect(page.locator('tr[data-ticker="HOSE:FPT"] [data-f="b3"]')).to_have_count(0)


def test_price_board_fits_the_screen(page):
    """Không cuộn ngang, không cuộn trang, không chân trang; đủ cột cơ bản ở màn 1366, màn rộng có thêm cột."""
    counts = []
    for width, height in ((1366, 650), (1870, 900)):
        page.set_viewport_size({"width": width, "height": height})
        page.goto("/bang-gia?view=UPCOM")
        expect(page.locator("#bd-rows .sym").first).to_be_visible()
        expect(page.locator(".footer")).to_be_hidden()
        over = page.evaluate("""() => { const t = document.querySelector("#bd-scroll"), d = document.documentElement;
            return [t.scrollWidth - t.clientWidth, d.scrollHeight - innerHeight, d.scrollWidth - innerWidth]; }""")
        assert max(over) <= 1, f"màn {width}: {over}"
        expect(page.locator('#bd-rows [data-f="av3"]').first).to_be_in_viewport(ratio=1)
        counts.append(page.locator("#bd-cols col").count())
    assert counts[0] <= counts[1]


def test_price_board_fills_the_space_under_a_short_table(page):
    page.set_viewport_size({"width": 1536, "height": 860})
    page.goto("/bang-gia?view=HOSE")  # 4 mã
    expect(page.locator("#bd-more .bd-top-list")).to_have_count(5)
    expect(page.locator("#bd-more .bd-top-list").first).to_contain_text("FPT")
    page.locator('[data-view="UPCOM"]').click()  # 26 mã: hết chỗ
    expect(page.locator("#bd-more")).to_be_hidden()


def test_side_menu_can_be_hidden_and_stays_hidden(page):
    page.goto("/bang-gia")
    nav, board = page.locator("#side-nav"), page.locator("#bd-scroll")
    before = board.bounding_box()["width"]
    page.locator("#nav-hide").click()
    expect(nav).to_be_hidden()
    assert board.bounding_box()["width"] >= before + 60
    page.goto("/filter")
    expect(nav).to_be_hidden()
    page.locator("#nav-hide").click()
    expect(nav).to_be_visible()
    page.reload()
    expect(nav).to_be_visible()


def test_star_is_kept_after_reload_and_fills_the_watchlist_board(page):
    page.goto("/bang-gia?view=HOSE")
    star = page.locator('tr[data-ticker="HOSE:FPT"] [data-star]')
    expect(star).to_have_attribute("aria-pressed", "false")
    star.click()
    page.reload()
    expect(star).to_have_attribute("aria-pressed", "true")
    page.locator("#bd-list").select_option(label="Theo dõi (1)")
    expect(page.locator("#bd-rows .sym")).to_have_text(["FPT"])


def test_price_board_row_opens_the_chart_in_a_new_tab(page):
    page.goto("/bang-gia?view=HOSE")
    with page.expect_popup() as popup:
        page.locator('tr[data-ticker="HOSE:HPG"] .sym').click()
    expect(popup.value.locator("#sym-title")).to_have_text("HPG · HOSE")


def test_source_down_shows_a_message_instead_of_an_empty_board(page):
    page.goto("/bang-gia?view=CW")
    expect(page.locator("#error")).to_contain_text("SSI giả không có bảng này")
    expect(page.locator("#status")).to_have_text("Lỗi tải dữ liệu")


def test_world_market_keeps_the_old_table(page):
    item = {"ticker": "NASDAQ:AAPL", "symbol": "AAPL", "description": "Apple", "price": 200.5, "change_pct": 1.5, "change": 3.0,
            "volume": 1e6, "market_cap": 3e12, "exchange": "NASDAQ", "currency": "USD", "sector": "Tech"}
    page.route("**/api/screener?*", lambda route: route.fulfill(json={"total": 30, "items": [item], "source": "TradingView"}))
    page.goto("/bang-gia?market=america")
    expect(page.locator("#rows .sym")).to_have_text(["AAPL"])
    expect(page.locator("#page-info")).to_have_text("Trang 1 / 2 · 30 mã")
    page.locator("#market").select_option("vietnam")
    expect(page.locator("#bd")).to_be_visible()


# ---------- Trang biểu đồ ----------
def test_symbol_page_draws_the_chart_and_changes_timeframe(page):
    page.goto("/symbol/HOSE:FPT")
    expect(page.locator("#sym-title")).to_have_text("FPT · HOSE")
    expect(page.locator("#sym-price")).to_have_text("102.000 VND")
    expect(page.locator("#hist-grid canvas").first).to_be_visible()
    page.wait_for_function("window.ChartPage.active.candles.length === 300")
    assert page.evaluate("window.ChartPage.active.candles.at(-1).close") == 102_000

    week = page.locator('.cell.active .cell-tf [data-res="W"]')
    week.click()
    expect(week).to_have_class(re.compile("active"))
    page.wait_for_function("window.ChartPage.active.candles.length < 70")  # 300 phiên gộp thành khoảng 60 tuần


def test_add_and_remove_an_indicator(page):
    page.goto("/symbol/HOSE:FPT")
    page.wait_for_function("window.ChartPage.active.candles.length === 300")
    page.locator("#ind-picker-btn").click()
    picker = page.locator("dialog.ind-picker[open]")
    picker.locator('input[type="search"]').fill("rsi")
    item = picker.locator('.ip-item[data-id="rsi"]')
    item.get_by_role("button", name="Thêm").click()
    expect(item).to_contain_text("Đang bật 1")
    item.get_by_role("button", name="Tắt").click()
    expect(item).not_to_contain_text("Đang bật")


def test_indicator_box_is_plain_and_settings_have_two_tabs(page):
    """Hộp ƒx không có câu giải thích, dòng nền xen kẽ; ⚙ gọn: tab Thông số (màu, ô nhập bên phải), tab Chức năng (01/01/2027)."""
    page.goto("/symbol/HOSE:FPT")
    page.wait_for_function("window.ChartPage.active.candles.length === 300")
    page.locator("#ind-picker-btn").click()
    picker = page.locator("dialog.ind-picker[open]")
    assert picker.locator(".ip-item").count() > 120
    expect(picker).not_to_contain_text("quá mua")
    colors = picker.locator(".ip-item").evaluate_all("els => els.slice(0, 4).map((e) => getComputedStyle(e).backgroundColor)")
    assert colors[0] == colors[2] != colors[1] == colors[3]
    picker.locator('.ip-item[data-id="ichimoku-goc"]').get_by_role("button", name="Thêm").click()
    page.keyboard.press("Escape")

    page.locator('.lg-ind', has_text="Ichimoku 9 26").locator('button[data-act="settings"]').dispatch_event("click")
    box = page.locator("dialog.ind-settings[open]")
    expect(box.locator("h3")).to_have_text("Ichimoku")
    expect(box.get_by_role("tab")).to_have_text(["Thông số", "Chức năng"])
    kijun = box.locator('[data-param="kijun"]')
    expect(kijun).to_have_value("26")
    left, right = box.get_by_text("Kijun – số phiên").bounding_box(), kijun.bounding_box()
    assert left["x"] + left["width"] < box.locator('[data-color="kijun"]').bounding_box()["x"] < right["x"]
    kijun.fill("0")
    expect(box.get_by_role("button", name="OK")).to_be_disabled()
    kijun.fill("30")
    box.get_by_role("tab", name="Chức năng").click()
    expect(kijun).to_be_hidden()
    box.locator('[data-visible="chikou"]').uncheck()
    box.get_by_role("button", name="OK").click()
    found = page.evaluate("(() => { const f = window.ChartPage.active.indicators.find('ichimoku-goc'); return [f.params.kijun, f.styles.chikou.visible]; })()")
    assert found == [30, False]


def test_every_indicator_can_be_drawn(page):
    """Thêm lần lượt mọi chỉ báo trong hộp ƒx lên biểu đồ thật của thư viện: không cái nào báo lỗi khi tính hoặc khi vẽ."""
    page.goto("/symbol/HOSE:FPT")
    page.wait_for_function("window.ChartPage.active.candles.length === 300")
    page.locator("#ind-picker-btn").click()
    failed = page.evaluate("""async () => {
      const failed = [];
      const row = (id) => document.querySelector(`dialog.ind-picker[open] .ip-item[data-id="${id}"]`);
      for (const id of Indicators.list().filter((d) => !d.builtin).map((d) => d.id)) {
        row(id).querySelector('[data-do="add"]').click();
        await new Promise(requestAnimationFrame);
        if (!window.ChartPage.active.indicators.find(id) || document.body.innerText.includes("lỗi khi tính")) failed.push(id);
        row(id).querySelector('[data-do="off"]').click();
      }
      return failed;
    }""")
    assert failed == []


ICHIMOKU = """() => {
  const f = window.ChartPage.active.indicators.find("ichimoku-forecast");
  return f && [f.quiet ? "nền" : "đủ đường", f.project ? f.params.ahead : 0];
}"""


def test_forecast_lines_only_come_from_the_forecast_menu(page):
    """Một chỉ báo Ichimoku (31/12/2026): nhóm, ƒx chỉ bật các đường Ichimoku; dự phóng chỉ bật, tắt ở nút Dự phóng."""
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "/api/forecast/ai/" in r.url else None)
    page.goto("/symbol/HOSE:FPT")
    page.wait_for_function("window.ChartPage.active.candles.length === 300")
    state = lambda: page.evaluate(ICHIMOKU)  # noqa: E731
    click = lambda sel: page.evaluate("(s) => document.querySelector(s).click()", sel)  # noqa: E731
    trade, ahead10, off = '#study-groups [data-group="trade"]', '#ahead-group [data-ahead="10"]', '#ahead-group [data-ahead="0"]'
    assert state() is None

    click(trade)
    assert state() == ["đủ đường", 0] and page.evaluate("window.ChartPage.forecastRows()") == [] and not asked
    expect(page.locator(off)).to_have_class(re.compile("active"))
    click(ahead10)
    assert state() == ["đủ đường", 10] and page.evaluate("window.ChartPage.forecastRows().length") > 3
    click(off)
    assert state() == ["đủ đường", 0]  # tắt dự phóng, Ichimoku của nhóm vẫn còn
    click(trade)
    assert state() is None  # tắt nhóm: về như trước khi bật

    click(ahead10)
    assert state() == ["nền", 10]  # chỉ có đường giá, các đường Ichimoku chạy nền
    click(trade)
    assert state() == ["đủ đường", 10]
    click(trade)
    assert state() == ["nền", 10]

    # ƒx: Thêm lúc đang chạy nền thì hiện các đường của chính bản đó, không vẽ bản thứ hai
    page.locator("#ind-picker-btn").click()
    item = page.locator('dialog.ind-picker[open] .ip-item[data-id="ichimoku-forecast"]')
    expect(item).not_to_contain_text("Đang bật")
    item.get_by_role("button", name="Thêm").click()
    expect(item).to_contain_text("Đang bật 1")
    assert state() == ["đủ đường", 10]
    page.keyboard.press("Escape")
    click(off)
    page.reload()
    page.wait_for_function("window.ChartPage.active.candles.length === 300")
    assert state() == ["đủ đường", 0]  # mở lại vẫn nhớ


def test_old_saved_chart_with_both_ichimoku_shows_one(page):
    page.goto("/symbol/HOSE:FPT")
    page.wait_for_function("window.ChartPage.active.candles.length === 300")
    page.evaluate("""() => localStorage.setItem("stockboard.indicators.v3", JSON.stringify({
      version: 12, list: [{ type: "volume" }, { type: "ichimoku" }, { type: "ichimoku-forecast", priceOnly: true, params: { ahead: 15 } }],
    }))""")
    page.reload()
    page.wait_for_function("window.ChartPage.active.candles.length === 300")
    assert page.evaluate(ICHIMOKU) == ["đủ đường", 15]
    page.evaluate("document.querySelector('#ahead-group [data-ahead=\"5\"]').click()")
    saved = page.evaluate('JSON.parse(localStorage.getItem("stockboard.indicators.v3"))')
    assert [s["type"] for s in saved["list"]] == ["volume", "ichimoku-forecast"] and saved["version"] == 14


def test_unknown_symbol_says_so(page):
    page.goto("/symbol/HOSE:ZZZ")
    expect(page.locator("#error")).to_contain_text("Không tìm thấy mã HOSE:ZZZ")


# ---------- Bộ lọc ----------
def test_filter_finds_the_stock_above_its_average(page):
    page.goto("/filter")
    expect(page.locator("#fl-list .fl-item").first).to_be_visible()
    page.locator("#fl-clear").click()
    page.locator("#fl-search").fill("price_vs_ma")
    page.locator('.fl-item[data-add="price_vs_ma"]').click()
    expect(page.locator("#fl-conds .fl-cond")).to_have_count(1)
    page.locator("#fl-run").click()
    expect(page.locator("#f-status")).to_contain_text("mã đạt")
    rows = page.locator("#f-rows")
    expect(rows).to_contain_text("FPT")  # FPT tăng đều nên trên MA; VIC giảm đều nên dưới MA
    expect(rows).not_to_contain_text("VIC")


def test_save_a_filter_then_delete_it(page):
    page.goto("/filter?preset=golden_cross")
    expect(page.locator("#fl-conds .fl-cond").first).to_be_visible()
    page.locator("#fl-save").click()
    page.locator(".fl-rename").fill("Bộ lọc thử")
    page.keyboard.press("Enter")
    row = page.locator("#fl-saved-rows tr", has_text="Bộ lọc thử")
    expect(row).to_be_visible()
    expect(page.locator("#fl-saved-count")).to_have_text("1")
    page.on("dialog", lambda d: d.accept())
    row.locator("[data-remove]").click()
    expect(page.locator("#fl-saved-count")).to_have_text("0")


# ---------- Tin tức, danh mục khách ----------
def test_news_search_and_group_filter(page):
    page.goto("/tin-tuc")
    items = page.locator("#nw-list .nw-item")
    expect(items.first).to_be_visible()
    everything = items.count()
    page.locator("#nw-q").fill("gia thep")  # gõ không dấu vẫn ra
    expect(items).to_have_count(1)
    expect(items).to_contain_text("Giá thép xây dựng")
    page.locator("#nw-q").fill("")
    expect(items).to_have_count(everything)
    page.locator("#nw-group").click()
    page.locator("#nw-group").press_sequentially("thep")
    page.keyboard.press("Enter")
    expect(page.locator("#nw-group")).to_have_value("Thép")
    expect(items).to_have_count(2)
    assert "nhom=" in page.url


def test_add_a_client_with_a_position(page):
    page.goto("/quan-ly-danh-muc")
    page.locator("#pf-client-add").click()
    page.locator("#pf-client-code").fill("KH001")
    page.locator('#pf-client-form button[type="submit"]').click()
    box = page.locator(".pf-cbox", has=page.get_by_role("heading", name="KH001"))
    box.locator('[data-act="add-pos"]').click()  # ô nhập mã chỉ mở khi cần
    form = box.locator("form.pf-add-pos")
    form.locator('[name="symbol"]').fill("FPT")
    form.locator('[name="qty"]').press_sequentially("1000")
    form.locator('[name="avg_cost"]').press_sequentially("90000")
    expect(form.locator('[name="avg_cost"]')).to_have_value("90.000")  # ô số tự chèn dấu chấm
    form.locator('button[type="submit"]').click()
    row = box.locator(".pf-table tbody tr", has_text="FPT").first
    expect(row).to_contain_text("1.000")
    expect(row).to_contain_text("90.000")
    expect(row).to_contain_text("102.000")
