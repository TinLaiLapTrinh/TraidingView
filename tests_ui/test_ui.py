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


# ---------- Bảng giá ----------
def test_price_board_shows_prices_in_dong_with_colors(page):
    page.goto("/bang-gia")
    row = page.locator('tr[data-ticker="HOSE:FPT"]')
    expect(row.locator('[data-f="price"]')).to_have_text("102.000")
    expect(row.locator('[data-f="pct"]')).to_have_text("+2,00%")
    expect(row.locator('[data-f="pct"]')).to_have_class(re.compile(r"\bup\b"))
    down = page.locator('tr[data-ticker="HOSE:VIC"] [data-f="chg"]')
    expect(down).to_have_text("-300")
    expect(down).to_have_class(re.compile(r"\bdown\b"))


def test_price_board_sorts_filters_and_pages(page):
    page.goto("/bang-gia")
    expect(page.locator("#page-info")).to_have_text("Trang 1 / 2 · 30 mã")
    assert symbols(page)[:3] == ["VIC", "HPG", "FPT"]  # vốn hóa giảm dần

    page.locator("#next").click()
    expect(page.locator("#page-info")).to_contain_text("Trang 2 / 2")
    expect(page.locator("#rows tr")).to_have_count(5)

    page.locator('th[data-sort="price"]').click()
    expect(page.locator("#page-info")).to_contain_text("Trang 1 / 2")
    expect(page.locator("#rows .sym").first).to_have_text("FPT")

    page.locator("#filter").fill("vi")
    expect(page.locator("#rows tr")).to_have_count(1)
    assert symbols(page) == ["VIC"]
    assert "q=vi" in page.url  # gửi link được
    page.locator("#filter").fill("khongco")
    expect(page.locator("#rows")).to_have_text("Không có dữ liệu")


def test_star_is_kept_after_reload(page):
    page.goto("/bang-gia")
    star = page.locator('tr[data-ticker="HOSE:FPT"] [data-star]')
    expect(star).to_have_attribute("aria-pressed", "false")
    star.click()
    page.reload()
    expect(star).to_have_attribute("aria-pressed", "true")


def test_price_board_row_opens_the_chart_in_a_new_tab(page):
    page.goto("/bang-gia")
    with page.expect_popup() as popup:
        page.locator('tr[data-ticker="HOSE:HPG"] .sym').click()
    expect(popup.value.locator("#sym-title")).to_have_text("HPG · HOSE")


def test_source_down_shows_a_message_instead_of_an_empty_board(page):
    page.route("**/api/screener?*", lambda route: route.fulfill(status=502, json={"error": "Nguồn đang lỗi"}))
    page.goto("/bang-gia")
    expect(page.locator("#error")).to_have_text("Nguồn đang lỗi")
    expect(page.locator("#status")).to_have_text("Lỗi tải dữ liệu")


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
    assert [s["type"] for s in saved["list"]] == ["volume", "ichimoku-forecast"] and saved["version"] == 13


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


# ---------- Lãi suất và tỷ giá ----------
def rates_api(route):
    """Danh sách và lịch sử giả của trang Lãi suất: hai lãi suất, hai tỷ giá."""
    items = {
        "tcv": {"name": "Tái cấp vốn", "unit": "%", "digits": 2, "value": 4.5, "change_bp": 0, "kind": "macro"},
        "fed": {"name": "Fed", "unit": "%", "digits": 2, "value": 3.75, "change_bp": 0, "kind": "macro"},
        "usd-vnd": {"name": "USD/VND", "unit": "đồng", "digits": 0, "value": 26000, "change_bp": 260, "kind": "fx"},
        "jpy-vnd": {"name": "JPY/VND", "unit": "đồng", "digits": 2, "value": 160, "change_bp": -1.6, "kind": "fx"},
    }
    items = {k: {"key": k, "live": True, "market": v["kind"] == "fx", "step": False, "ticker": None, "as_of": None, **v} for k, v in items.items()}
    path = route.request.url.split("?")[0]
    if path.endswith("/api/rates"):
        groups = [{"key": key, "name": key, "desc": "", "items": [items[k] for k in ks]}
                  for key, ks in (("dieu-hanh", ("tcv", "fed")), ("ty-gia", ("usd-vnd", "jpy-vnd")))]
        return route.fulfill(json={"default": {"main": "tcv", "compare": ["fed"]}, "errors": [], "missing": [], "max_compare": 3, "groups": groups})
    it = items[path.rsplit("/", 1)[1]]
    points = [{"time": 1798588800 + i * 86400, **dict.fromkeys(("value", "open", "high", "low"), it["value"])} for i in range(2)]
    stats = {"value": it["value"], "change_bp": it["change_bp"], "prev": it["value"], "as_of": points[-1]["time"], "first": points[0]["time"]}
    return route.fulfill(json={**it, "note": it["name"], "resolution": "D", "prev_label": "Phiên trước", "points": points, "stats": stats,
                               "source": {"name": "TradingView", "url": "https://www.tradingview.com"}})


def test_exchange_rates_are_tabs_of_the_rate_chart(page):
    page.route(re.compile(r"/api/rates(/history/.*)?(\?.*)?$"), rates_api)
    page.goto("/lai-suat")
    tabs = page.locator("#ty-gia [role=tab]")
    chosen = page.locator("#ty-gia [aria-selected=true]")
    lines = page.locator("#ls-series .ls-chip-name")
    expect(tabs).to_have_count(3)  # lãi suất đang xem, USD, JPY
    expect(chosen).to_contain_text("Tái cấp vốn")
    expect(lines).to_have_text(["Tái cấp vốn", "Fed"])
    tabs.nth(1).click()
    expect(page.locator("#ls-name")).to_have_text("USD/VND")
    expect(chosen).to_contain_text("+1,01%")
    expect(lines).to_have_text(["USD/VND"])  # mở một mình, không kéo đường so sánh của lãi suất sang
    page.keyboard.press("ArrowRight")
    expect(page.locator("#ls-name")).to_have_text("JPY/VND")
    expect(tabs.nth(2)).to_be_focused()
    page.keyboard.press("Home")  # quay lại tab lãi suất: còn nguyên đường so sánh
    expect(lines).to_have_text(["Tái cấp vốn", "Fed"])


def test_rate_tab_shows_the_default_when_the_link_opens_an_exchange_rate(page):
    page.route(re.compile(r"/api/rates(/history/.*)?(\?.*)?$"), rates_api)
    page.goto("/lai-suat?ma=jpy-vnd")
    expect(page.locator("#ty-gia [aria-selected=true]")).to_contain_text("JPY/VND")
    page.locator("#ty-gia [role=tab]").first.click()
    expect(page.locator("#ls-series .ls-chip-name")).to_have_text(["Tái cấp vốn", "Fed"])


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
