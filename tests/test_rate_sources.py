"""Nguồn số liệu lãi suất ngoài TradingView: Dữ Liệu Kinh Tế (dulieukinhte.py), Stockbiz (stockbiz.py), CafeF (cafef.py).

Trang giả dựng theo đúng hình dạng trang thật (payload React Server Components; bảng HTML của CafeF), đối chiếu 26/12/2026;
không gọi mạng.
"""

import json

import pytest
import requests

from app.services import bankreports as br
from app.services import cafef as cf
from app.services import dulieukinhte as dk
from app.services import stockbiz as sb

DAY = 86400
D25 = 1798156800  # 00:00 UTC ngày 25/12/2026
D24, D23 = D25 - DAY, D25 - 2 * DAY


def vn_ms(day):
    """Mili giây kiểu Dữ Liệu Kinh Tế: 00:00 giờ Việt Nam của ngày (00:00 UTC − 7 giờ)."""
    return (day - 7 * 3600) * 1000


def next_html(*lines):
    """Trang Next.js giả: các dòng "<id>:<json>" của payload, cắt làm hai mảnh push (mảnh cắt giữa một dòng, như trang
    thật)."""
    payload = "\n".join(lines) + "\n"
    half = len(payload) // 2
    return "<html><body>" + "".join(
        f"<script>self.__next_f.push([1,{json.dumps(part, ensure_ascii=False)}])</script>"
        for part in (payload[:half], payload[half:])
    ) + "</body></html>"


def line(ref, value):
    return f"{ref}:{json.dumps(value, ensure_ascii=False, separators=(',', ':'))}"  # gọn như payload thật


# ---------- Dữ Liệu Kinh Tế ----------
def dlkt_page(overnight):
    """Bảng liên ngân hàng giả: chuỗi cha (không có số) và chuỗi Qua đêm (34248), điểm null bị bỏ."""
    rows = [
        {"id": 34247, "name": "Lãi suất liên ngân hàng", "slug": "x", "unit": "%", "level": 0, "parrentId": None,
         "data": []},
        {"id": 34248, "name": " Qua đêm ", "slug": "y", "unit": "%", "level": 1, "parrentId": 34247,
         "data": [[vn_ms(t), v] for t, v in overnight]},
    ]
    return next_html(line("1", "$Sreact.fragment"), line("5", ["$", "div", None, {"rows": rows}]))


def test_vn_day_turns_vietnam_midnight_into_utc_midnight():
    # Điểm thật "kỳ 24-12-2026" của OMO 7 ngày: 1798045200000 (đối chiếu 26/12/2026)
    assert dk.vn_day(1798045200000) == D24
    assert dk.vn_day(vn_ms(D25)) == D25


def test_parse_series_reads_rsc_payload():
    out = dk.parse_series(dlkt_page([(D23, 2.23), (D24, 4.27), (D25, None)]))
    assert set(out) == {34247, 34248}
    s = out[34248]
    assert (s["name"], s["unit"], s["parent"], s["level"]) == ("Qua đêm", "%", 34247, 1)
    assert s["points"] == [{"time": D23, "value": 2.23}, {"time": D24, "value": 4.27}]  # null bỏ, tăng dần
    assert out[34247]["points"] == []
    assert dk.parse_series("<html>không có payload</html>") == {}


class FakeResp:
    def __init__(self, text, status=200):
        self.text = text
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")


def test_dlkt_table_caches_and_keeps_archive(tmp_path, monkeypatch):
    path = str(tmp_path / "lai-suat.json")
    urls = []
    first = dk.DlktClient(archive_path=path)
    monkeypatch.setattr(first._session, "get", lambda url, timeout: urls.append(url) or FakeResp(
        dlkt_page([(D23, 2.23), (D24, 4.0)])))
    assert [p["value"] for p in first.table("dieu-hanh")[34248]["points"]] == [2.23, 4.0]
    first.table("dieu-hanh")
    assert urls == [dk.BASE_URL + dk.TABLES["dieu-hanh"]]  # lần hai lấy từ bộ nhớ

    # Hôm sau trang chỉ còn các kỳ gần nhất: điểm cũ lấy từ file lưu, điểm vừa đọc thắng nếu trùng ngày.
    second = dk.DlktClient(archive_path=path)
    monkeypatch.setattr(second._session, "get", lambda url, timeout: FakeResp(dlkt_page([(D24, 4.27), (D25, 4.1)])))
    pts = second.table("dieu-hanh")[34248]["points"]
    assert pts == [{"time": D23, "value": 2.23}, {"time": D24, "value": 4.27}, {"time": D25, "value": 4.1}]
    saved = json.load(open(path, encoding="utf-8"))
    assert saved["34248"] == {str(D23): 2.23, str(D24): 4.27, str(D25): 4.1}


def test_dlkt_errors(monkeypatch):
    client = dk.DlktClient()
    with pytest.raises(ValueError):
        client.table("khong-co")
    monkeypatch.setattr(client._session, "get", lambda url, timeout: FakeResp("", 503))
    with pytest.raises(dk.DlktError, match="Không đọc được"):
        client.table("omo")
    monkeypatch.setattr(client._session, "get", lambda url, timeout: FakeResp("<html>trang mới</html>"))
    with pytest.raises(dk.DlktError, match="đổi cấu trúc"):
        client.table("omo")


def test_dlkt_tables_reports_failed_table_and_keeps_others(monkeypatch):
    client = dk.DlktClient()

    def table(key):
        if key == "omo":
            raise dk.DlktError("hết giờ")
        return {1: key}

    monkeypatch.setattr(client, "table", table)
    out, errors = client.tables(["dieu-hanh", "omo", "dieu-hanh"])
    assert out == {"dieu-hanh": {1: "dieu-hanh"}}
    assert errors == [f"hết giờ (bảng {dk.TABLES['omo']})"]


# ---------- Stockbiz ----------
def td(tenor, text):
    return ["$", "td", str(tenor), {"className": "py-2", "children": text}]


def bank_head(name, applied, href=None):
    label = ["$", "$L2c", None, {"href": href, "children": name}] if href else name
    return ["$", "th", None, {"scope": "row", "children": [
        label, ["$", "span", None, {"className": "block", "children": f"Áp dụng từ {applied}"}]]}]


def stockbiz_page():
    """Hai kênh như trang thật: dòng nằm ngay trong bảng, dòng và ô chỉ ghi tham chiếu "$L<id>" tới dòng khác của
    payload; ô "—" là không có số; tên ngân hàng có thể là liên kết (thẻ "$L2c")."""
    online_rows = [
        ["$", "tr", "MBV", {"children": [bank_head("MBV", "09/12/2026"), [td(1, "4,60"), td(12, "7,00")]]}],
        ["$", "tr", "VCBNEO", {"children": [bank_head("VCBNeo", "21/09/2026"), [td(1, "4,75"), "$L2e"]]}],
        "$L35",
    ]
    table = lambda rows: ["$", "table", None, {"children": [
        ["$", "thead", None, {"children": ["$", "tr", None, {"children": [
            ["$", "th", None, {"children": "Ngân hàng"}], [["$", "th", "1", {"children": "1 tháng"}]]]}]}],
        ["$", "tbody", None, {"children": rows}]]}]
    page = ["$", "div", None, {"children": [
        ["$", "p", None, {"children": ["%/năm", " · ", "Cập nhật", " ", "12/12/2026"]}],
        ["$", "$L2d", None, {"label": "Kênh gửi", "children": [
            ["$", "div", None, {"data-seg": "online", "children": table(online_rows)}],
            ["$", "div", None, {"data-seg": "counter", "children": table(["$L47"])}],
        ]}],
    ]}]
    return next_html(
        line("1", "$Sreact.fragment"),
        "2c:I[1,[\"x\"],\"default\"]",  # dòng module, không phải JSON
        line("5", page),
        line("2e", td(12, "7,00")),
        line("35", ["$", "tr", "BID", {"children": [bank_head("BIDV", "28/08/2026"), [td(1, "4,75"), td(12, "6,80")]]}]),
        line("47", ["$", "tr", "VCB", {"children": [
            bank_head("Vietcombank", "20/10/2026", href="/lai-suat/vietcombank"),
            [td(1, "2,10"), td(12, "5,40"), td(18, "—")]]}]),
    )


def test_parse_deposits_resolves_references_and_reads_both_channels():
    out = sb.parse_deposits(stockbiz_page())
    assert out["updated"] == 1797033600  # 12/12/2026
    assert out["tenors"] == [1, 12]
    assert [(r["code"], r["name"]) for r in out["online"]] == [("MBV", "MBV"), ("VCBNEO", "VCBNeo"), ("BID", "BIDV")]
    assert out["online"][1]["rates"] == {"1": 4.75, "12": 7.0}  # ô 12 tháng là tham chiếu
    assert out["online"][2]["applied"] == 1787875200  # 28/08/2026
    vcb = out["counter"][0]
    assert (vcb["code"], vcb["name"], vcb["applied"]) == ("VCB", "Vietcombank", 1792454400)  # 20/10/2026
    assert vcb["rates"] == {"1": 2.1, "12": 5.4}  # "—" không có khóa


def test_stockbiz_client_caches_and_reports_errors(monkeypatch):
    client = sb.StockbizClient()
    calls = []
    monkeypatch.setattr(client._session, "get", lambda url, timeout: calls.append(url) or FakeResp(stockbiz_page()))
    assert len(client.deposits()["online"]) == 3
    client.deposits()
    assert calls == [sb.URL]

    client = sb.StockbizClient(error_ttl=0)
    monkeypatch.setattr(client._session, "get", lambda url, timeout: FakeResp("<html></html>"))
    with pytest.raises(sb.StockbizError, match="đổi cấu trúc"):
        client.deposits()
    monkeypatch.setattr(client._session, "get", lambda url, timeout: FakeResp("", 500))
    with pytest.raises(sb.StockbizError, match="Không đọc được"):
        client.deposits()


def test_stockbiz_client_remembers_error_before_retrying(monkeypatch):
    client = sb.StockbizClient(error_ttl=300)
    calls = []
    monkeypatch.setattr(client._session, "get", lambda url, timeout: calls.append(url) or FakeResp("error code: 502", 502))
    for _ in range(2):
        with pytest.raises(sb.StockbizError, match="502"):
            client.deposits()
    assert len(calls) == 1  # lần hai báo lại lỗi cũ, không gọi trang
    client._failed = (client._failed[0], client._failed[1] - 301)  # quá ERROR_TTL: thử lại, được thì xóa lỗi
    monkeypatch.setattr(client._session, "get", lambda url, timeout: calls.append(url) or FakeResp(stockbiz_page()))
    assert len(client.deposits()["online"]) == 3
    assert len(calls) == 2 and client._failed is None


# ---------- CafeF: kết quả API nhúng trong <script id="ng-state"> (Angular SSR), đối chiếu 26/12/2026 ----------
def cafef_page():
    def bank(name, symbol, *values):
        tenors = (0, 1, 6, 12)
        return {"id": symbol.lower(), "name": name, "symbol": symbol, "icon": "https://cafef1.mediacdn.vn/x.png",
                "interestRates": [{"time": f"{t}T", "deposit": t, "value": v} for t, v in zip(tenors, values)]}

    state = {
        "runtimeConfig": {"platform": {"baseUrl": "https://apiweb.cafef.vn/cafefdata/api/v1"}},
        "a1": {"b": {"success": True, "data": {"items": [{"title": "Tin lãi suất"}]}}, "u": "/news/interest-rate"},
        "b2": {"b": {"success": True, "data": [
            bank("Vietcombank", "VCB", 0.1, 2.1, 3, 5.4),
            bank("Agribank", "AGB", 0.2, 2.6, 3.5, 5.4),
            bank("TPBank", "TPB", None, 4.1, 4.75, None),
            bank("Không số", "KS", None, None, None, None),
        ]}, "u": "https://apiweb.cafef.vn/cafefdata/api/v1/interest-rate"},
    }
    return ('<html><body><span>Cập nhật ngày: Thứ Bảy, 26 Tháng 12, 2026</span>'
            f'<script id="ng-state" type="application/json">{json.dumps(state, ensure_ascii=False)}</script></body></html>')


def test_parse_cafef_reads_counter_rates():
    out = cf.parse_deposits(cafef_page())
    assert out["updated"] == D25 + DAY and out["tenors"] == [1, 6, 12] and out["online"] == []
    assert out["counter"] == [
        {"code": "VCB", "name": "Vietcombank", "applied": None, "rates": {"1": 2.1, "6": 3.0, "12": 5.4}},
        {"code": "AGRIBANK", "name": "Agribank", "applied": None, "rates": {"1": 2.6, "6": 3.5, "12": 5.4}},
        {"code": "TPB", "name": "TPBank", "applied": None, "rates": {"1": 4.1, "6": 4.75}},
    ]  # "0T" (không kỳ hạn) bỏ, ô null bỏ, ngân hàng không có số bỏ; AGB đổi sang mã Big4 của Stockbiz
    assert cf.parse_deposits("<html>trang mới</html>")["counter"] == []
    assert cf.parse_deposits('<script id="ng-state" type="application/json">{hỏng</script>')["counter"] == []


def test_cafef_client_caches_and_reports_errors(monkeypatch):
    client = cf.CafefClient()
    calls = []
    monkeypatch.setattr(client._session, "get", lambda url, timeout: calls.append(url) or FakeResp(cafef_page()))
    assert len(client.deposits()["counter"]) == 3
    client.deposits()
    assert calls == [cf.URL]

    client = cf.CafefClient()
    monkeypatch.setattr(client._session, "get", lambda url, timeout: FakeResp("<html></html>"))
    with pytest.raises(cf.CafefError, match="đổi cấu trúc"):
        client.deposits()
    monkeypatch.setattr(client._session, "get", lambda url, timeout: FakeResp("", 503))
    with pytest.raises(cf.CafefError, match="Không đọc được CafeF"):
        client.deposits()


# ---------- Vietnam Bank Reports: window.RAW trong index.html (trang tĩnh), đối chiếu 26/12/2026 ----------
RAW = {"banks": [{"id": "VCB", "grp": "1. Nhóm NHTM Nhà nước"}], "periods": [{"id": "2026_Q3", "q": "3", "y": "2026"}],
       "items": [{"no": 2, "name": "Thu nhập lãi"}], "d": {"2": {"0": [[40014.561, 0.0, 36472.753]]}}}


def bank_page(raw=RAW):
    return f"<html><script>window.RAW = {json.dumps(raw, ensure_ascii=False)};\nwindow.BANKX = {{}};</script></html>"


def test_parse_bank_reports_raw():
    assert br.parse_raw(bank_page()) == RAW
    assert br.parse_raw("<html>không có</html>") is None
    assert br.parse_raw("<script>window.RAW = {hỏng</script>") is None
    assert br.parse_raw(bank_page({"banks": []})) is None  # thiếu periods, d


def test_bank_reports_client_caches_and_reports_errors(monkeypatch):
    client = br.BankReportsClient()
    calls = []
    monkeypatch.setattr(client._session, "get", lambda url, timeout: calls.append(url) or FakeResp(bank_page()))
    assert client.raw()["banks"][0]["id"] == "VCB"
    client.raw()
    assert calls == [br.URL]

    client = br.BankReportsClient()
    monkeypatch.setattr(client._session, "get", lambda url, timeout: FakeResp("<html></html>"))
    with pytest.raises(br.BankReportsError, match="đổi cấu trúc"):
        client.raw()
    monkeypatch.setattr(client._session, "get", lambda url, timeout: FakeResp("", 503))
    with pytest.raises(br.BankReportsError, match="Không đọc được Vietnam Bank Reports"):
        client.raw()
