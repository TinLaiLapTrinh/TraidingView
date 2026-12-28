"""Chỉ số nhóm ngành (NGANH:BDS_TM): công thức, tìm kiếm và API, trên SQLite tạm (không gọi mạng)."""

import calendar
import math
import random

import pytest

from app import create_app, db
from app.config import Config
from app.models import Candle, Fundamental, Sector, SectorCandle, Symbol
from app.routes.api import TICKER_RE
from app.services import sector_index as si
from app.services.groups import GROUPS

DAY = 86400
T0 = 1_700_006_400  # 00:00 UTC, như nến ngày trong kho


def _day(text):
    return calendar.timegm(tuple(map(int, text.split("-"))) + (0, 0, 0))


def _bar(c, v=100, o=None, h=None, l=None):
    return (o or c, h or c, l or c, c, v)


# ---------- Mã và tìm kiếm ----------
def test_every_group_has_a_valid_unique_ticker():
    assert len(si.SECTORS) == len(GROUPS)
    for name, _, _ in GROUPS:
        ticker = si.ticker_of(name)
        assert TICKER_RE.match(ticker), ticker
        assert si.SECTORS[ticker.split(":")[1]] == name
    assert si.ticker_of("BĐS_TM") == "NGANH:BDS_TM"
    assert si.ticker_of("Nước & Môi trường") == "NGANH:NUOC_MOI_TRUONG"
    assert si.ticker_of("ETF") is None and si.ticker_of("Khác") is None and si.ticker_of(None) is None


def test_canonical_accepts_accents_and_lower_case():
    assert si.canonical("NGANH:BĐS_TM") == "NGANH:BDS_TM"
    assert si.canonical("ngành:bđs_tm") == "NGANH:BDS_TM"
    assert si.canonical("NGANH:Nước & Môi trường") == "NGANH:NUOC_MOI_TRUONG"
    assert si.canonical("NGANH:KHONG_CO") is None
    assert si.canonical("HOSE:VIC") is None and si.canonical("NGANH") is None and si.canonical(None) is None


def test_search_ignores_accents_and_short_text_matches_whole_words():
    symbols = lambda q: [it["symbol"] for it in si.search(q)]  # noqa: E731
    assert symbols("bđs") == ["BDS_KCN", "BDS_TM"]
    assert symbols("ngân hàng") == ["NGAN_HANG"]
    assert symbols("NGANH:THEP") == ["THEP"]
    assert symbols("TM") == ["BDS_TM"]
    assert symbols("HA") == []  # gõ dở mã cổ phiếu: không chen tên ngành
    assert len(symbols("ngành")) == len(GROUPS)
    assert si.search("bđs")[1] == {
        "ticker": "NGANH:BDS_TM", "symbol": "BDS_TM", "description": "Chỉ số nhóm ngành BĐS_TM",
        "exchange": "NGANH", "currency": None,
    }


# ---------- Công thức ----------
def test_liquid_members_use_the_threshold_and_top_up_small_groups():
    days = [T0 + i * DAY for i in range(70)]
    recent = {
        "BIG": {t: (25_000, 1_000_000) for t in days},  # 25 tỷ/phiên
        "MID": {t: (20_000, 1_000_000) for t in days},  # đúng 20 tỷ
        "OLD": {t: (100_000, 1_000_000) for t in days[:10]},  # chỉ khớp ngoài 60 phiên cuối -> 0
        "HALF": {t: (40_000, 1_000_000) for t in days[-30:]},  # 30/60 phiên x 40 tỷ = 20 tỷ
        "LOW": {t: (10_000, 100) for t in days},
    }
    assert si.liquid_members(recent, least=2) == ["BIG", "HALF", "MID"]
    # Nhóm chưa đủ `least` mã đạt ngưỡng: lấy mã thanh khoản cao nhất, kể cả dưới ngưỡng.
    assert si.liquid_members(recent, least=5) == ["BIG", "HALF", "MID", "LOW", "OLD"]
    assert si.liquid_members(recent, value=30e9, least=1) == ["BIG"]
    assert si.liquid_members({}) == []


def _noise(seed, size, n=120):
    rng = random.Random(seed)  # cố định hạt giống: test lặp lại được
    return [rng.gauss(0, size) for _ in range(n)]


def test_consensus_drops_stocks_moving_against_the_sector_and_tops_up():
    common = _noise(99, 0.01)  # nhịp chung của ngành
    with_sector = lambda k: [c + o for c, o in zip(common, _noise(k, 0.004))]  # noqa: E731
    returns = {
        "A": with_sector(1), "B": with_sector(2), "C": with_sector(3), "D": with_sector(4),
        "X": [-c + o for c, o in zip(common, _noise(5, 0.004))],  # đi ngược ngành, như NVL, VPI ở BĐS_TM
        "Y": _noise(6, 0.01),  # mã thanh khoản kế tiếp nhưng đi riêng: không bù
        "E": with_sector(7),  # mã kế tiếp cùng nhịp: bù vào cho đủ 5 mã
    }
    assert si.consensus_members(["A", "B", "C", "D", "X"], ["Y", "E"], returns) == ["A", "B", "C", "D", "E"]
    # Nhóm vốn không cùng nhịp (mỗi mã một kiểu): không lọc gì.
    apart = {s: _noise(10 + i, 0.01) for i, s in enumerate("ABCDXYE")}
    assert si.consensus_members(["A", "B", "C", "D", "X"], ["Y", "E"], apart) == ["A", "B", "C", "D", "X"]
    # Mã chưa đủ MIN_PAIRS phiên có lợi suất thì không bị xét (mã mới niêm yết).
    fresh = dict(returns, X=[None] * 100 + returns["X"][100:])
    assert "X" in si.consensus_members(["A", "B", "C", "D", "X"], [], fresh)



def test_a_price_bounce_within_a_month_adds_no_profit():
    # Mã kém thanh khoản nảy 10 -> 11 -> 10: chia lại tỉ trọng mỗi phiên sẽ cộng lãi ảo, trong tháng giữ nguyên phần thì không.
    days = [_day(f"2024-01-{d:02d}") for d in range(2, 23)]
    bounce = {t: _bar(11.0 if i % 2 else 10.0) for i, t in enumerate(days)}
    flat = {t: _bar(50.0) for t in days}
    out = si.composite_candles({"AAA": bounce, "BBB": flat})
    assert len(out) == len(days) and out[0]["close"] == si.BASE_VALUE
    assert out[-1]["close"] == pytest.approx(si.BASE_VALUE)  # phiên cuối AAA về 10


def test_equal_parts_are_reset_on_the_first_session_of_each_month():
    t = [_day("2023-11-29"), _day("2023-11-30"), _day("2023-12-01"), _day("2023-12-04")]
    bars = {
        "AAA": {t[0]: _bar(10, 1), t[1]: _bar(20, 2, o=15, h=21, l=14), t[3]: _bar(22, 4)},  # t[2] không khớp: đứng giá
        "BBB": {t[1]: _bar(10, 10), t[2]: _bar(5, 20), t[3]: _bar(10, 30)},  # niêm yết t[1]: vào từ tháng sau
    }
    out = si.composite_candles(bars, base=100)
    assert [c["time"] for c in out] == t
    assert [c["volume"] for c in out] == [1, 12, 20, 34]
    assert out[0] == {"time": t[0], "open": 100, "high": 100, "low": 100, "close": 100, "volume": 1}
    # t[1]: chỉ AAA có phiên trước: 10 -> 20, mở 15, cao 21, thấp 14.
    assert (out[1]["open"], out[1]["high"], out[1]["low"], out[1]["close"]) == (150, 210, 140, 200)
    # t[2] sang tháng 12: chia đều 200 cho AAA và BBB. AAA đứng giá, BBB 10 -> 5: 100 + 50.
    assert out[2]["close"] == 150
    # t[3]: AAA 20 -> 22 (100 -> 110), BBB 5 -> 10 (50 -> 100).
    assert out[3]["close"] == 210
    for c in out:
        assert c["low"] <= min(c["open"], c["close"]) and c["high"] >= max(c["open"], c["close"])


def test_capped_weights_clip_big_caps_and_share_the_rest_by_cap():
    # 7 mã, trần 15%: A (50%) kẹp ở 15%; chia lại phần dư thì B (20/50 × 85% = 34%) cũng vượt nên kẹp nốt;
    # 5 mã còn lại chia 70% theo vốn hóa, mỗi mã 14%.
    caps = {"A": 50, "B": 20, "C": 6, "D": 6, "E": 6, "F": 6, "G": 6}
    w = si.capped_weights(caps, 0.15)
    assert w["A"] == pytest.approx(0.15) and w["B"] == pytest.approx(0.15)
    assert all(w[s] == pytest.approx(0.14) for s in "CDEFG") and sum(w.values()) == pytest.approx(1)
    assert si.capped_weights({"A": 60, "B": 40}, 1) == {"A": 0.6, "B": 0.4}  # trần 100%: vốn hóa thuần


def test_capped_weights_split_equally_when_the_ceiling_has_no_room():
    # 5 mã × 15% = 75% < 100%: không chia được mà vẫn giữ trần, nên chia đều (nhóm 4-6 mã chạy theo cách này).
    w = si.capped_weights({"A": 90, "B": 4, "C": 3, "D": 2, "E": 1}, 0.15)
    assert w == {s: pytest.approx(0.2) for s in "ABCDE"}
    assert si.capped_weights({"A": 10, "B": None, "C": 0}, 0.15) == {"A": 1}  # thiếu vốn hóa: không có phần
    assert si.capped_weights({}, 0.15) == {}


def test_cap_weights_follow_market_cap_at_each_monthly_reset():
    t = [_day("2024-01-30"), _day("2024-01-31"), _day("2024-02-01")]
    bars = {"AAA": {t[0]: _bar(10), t[1]: _bar(20), t[2]: _bar(20)}, "BBB": {t[0]: _bar(10), t[1]: _bar(10), t[2]: _bar(20)}}
    # Vốn hóa 10 × 1 và 10 × 3: AAA 25%, BBB 75%. AAA gấp đôi: 25 -> 50, chỉ số 125.
    # Sang tháng 2 chia lại theo vốn hóa lúc đó (20 và 30), không về đều: BBB gấp đôi kéo 125 thành 200.
    out = si.composite_candles(bars, base=100, anchor=t[0], shares={"AAA": 1, "BBB": 3}, ceiling=1)
    assert [c["close"] for c in out] == [100, 125, 200]


def test_cap_weights_are_clipped_at_the_ceiling():
    t = [_day("2024-01-30"), _day("2024-01-31")]
    bars = {"BIG": {t[0]: _bar(10), t[1]: _bar(20)}, "SMALL": {t[0]: _bar(10), t[1]: _bar(10)}}
    # BIG chiếm 90% vốn hóa nhưng trần 60%: 60 × 2 + 40 = 160 (vốn hóa thuần sẽ là 190).
    out = si.composite_candles(bars, base=100, anchor=t[0], shares={"BIG": 9, "SMALL": 1}, ceiling=0.6)
    assert [c["close"] for c in out] == [100, 160]
    # Mã không có số cổ phiếu không vào chỉ số, khối lượng cũng không cộng.
    alone = si.composite_candles(bars, base=100, anchor=t[0], shares={"BIG": 9})
    assert [c["close"] for c in alone] == [100, 200] and alone[0]["volume"] == 100


def test_custom_weights_split_each_month():
    t = [_day("2024-01-02"), _day("2024-01-03")]
    bars = {"AAA": {t[0]: _bar(10), t[1]: _bar(20)}, "BBB": {t[0]: _bar(10), t[1]: _bar(10)}}
    # 3/4 ở AAA: AAA gấp đôi -> 75 thành 150, BBB giữ 25.
    assert si.composite_candles(bars, {"AAA": 3, "BBB": 1}, base=100)[1]["close"] == 175


def test_without_shares_every_stock_counts_the_same():
    # Không có số cổ phiếu (nhóm chưa có vốn hóa): chia đều, mã nào tăng gấp đôi cũng kéo chỉ số như nhau.
    t = [_day("2024-01-30"), _day("2024-01-31")]
    bars = {"BIG": {t[0]: _bar(10), t[1]: _bar(20)}, "SMALL": {t[0]: _bar(10), t[1]: _bar(10)}}
    assert [c["close"] for c in si.composite_candles(bars, base=100, anchor=t[0])] == [100, 150]


def test_index_is_based_on_the_first_session_from_the_anchor():
    t = [_day("2023-12-28"), _day("2023-12-29"), _day("2024-01-02"), _day("2024-01-03")]
    bars = {"AAA": {t[0]: _bar(10), t[1]: _bar(20), t[2]: _bar(25, o=24, h=26, l=23), t[3]: _bar(30)}}
    # Mốc 2/1/2024 của cách CORE (phiên đầu năm 2024) là BASE_VALUE, các phiên khác theo tỉ lệ giá.
    out = si.composite_candles(bars, anchor=si.CORE_BASE_TIME)
    assert [c["close"] for c in out] == [40, 80, 100, 120]
    assert (out[2]["open"], out[2]["high"], out[2]["low"]) == (96, 104, 92)
    # Mốc rơi vào ngày nghỉ: lấy phiên đầu tiên sau đó.
    assert [c["close"] for c in si.composite_candles(bars, base=50, anchor=_day("2023-12-30"))] == [20, 40, 50, 60]
    # Dữ liệu kết thúc trước mốc: phiên đầu tiên là mốc.
    assert si.composite_candles({"AAA": {t[0]: _bar(10), t[1]: _bar(15)}}, anchor=si.CORE_BASE_TIME)[0]["close"] == si.BASE_VALUE
    # Mốc mặc định là của cách CAP: phiên đầu năm 2020.
    early = {"AAA": {_day("2019-12-31"): _bar(8), _day("2020-01-02"): _bar(10), _day("2020-01-03"): _bar(11)}}
    assert [c["close"] for c in si.composite_candles(early)] == [80, 100, 110]
    # Giá luôn làm tròn 2 số lẻ (người dùng yêu cầu 27/12/2026): mức rất nhỏ thành bậc thang, mức thấp nhất của
    # các nhóm thật từ 2013 là 3,73 điểm nên bước 0,01 vẫn dưới 0,3%.
    tiny = si.composite_candles({"AAA": {t[0]: _bar(1), t[1]: _bar(1.01), t[2]: _bar(3000)}}, anchor=si.CORE_BASE_TIME)
    assert (tiny[0]["close"], tiny[1]["close"]) == (0.03, 0.03)
    assert si.composite_candles({"AAA": {t[2]: _bar(3), t[3]: _bar(3.0001)}}, anchor=t[2])[1]["close"] == 100


def test_bad_close_is_treated_as_missing():
    t = [_day("2024-01-02"), _day("2024-01-03"), _day("2024-01-04")]
    bars = {
        "AAA": {t[0]: _bar(10), t[1]: _bar(0), t[2]: _bar(11)},  # giá 0 ở t[1]: coi như không khớp, đứng giá
        "BBB": {t[0]: _bar(10), t[1]: _bar(10), t[2]: _bar(10)},
    }
    assert [c["close"] for c in si.composite_candles(bars, base=100)] == [100, 100, 105]


# ---------- Dịch vụ và API ----------
class FakeTV:
    def search(self, text):
        return [{"ticker": "HOSE:VIN", "symbol": "VIN"}, {"ticker": "NASDAQ:BDSX", "symbol": "BDSX"}]

    def symbol(self, ticker):  # mã ngành không được hỏi TradingView
        raise AssertionError(f"không được hỏi TradingView: {ticker}")


@pytest.fixture
def client(tmp_path):
    cfg = type("TestConfig", (Config,), {
        "DB_BACKEND": "sqlite",  # luôn SQLite tạm, bất kể .env đang chọn DB nào
        "SQLITE_PATH": str(tmp_path / "sector.db"),
        "VPS_ENABLED": False,
        "DNSE_API_KEY": "",
    })
    app = create_app(cfg)
    app.config["TESTING"] = True
    app.extensions["tradingview"] = FakeTV()
    with app.app_context():
        db.create_all()
        # Cả bốn dưới ngưỡng thanh khoản nên nhóm lấy cả, xếp theo giá trị khớp. DXG, API, PDR cùng một nhịp dao động
        # quanh xu hướng tăng; NVL đi ngược nên quy tắc cùng nhịp phải bỏ NVL.
        members = [("HOSE", "NVL", 30e12, 1000, -1), ("HOSE", "DXG", 10e12, 3000, 1), ("UPCOM", "API", 2e12, 2000, 1),
                   ("HOSE", "PDR", 5e12, 1500, 1)]
        for k, (ex, sym, cap, vol, side) in enumerate(members):
            db.session.add(Symbol(ticker=f"{ex}:{sym}", symbol=sym, exchange=ex, type="stock", name=sym, group_name="BĐS_TM"))
            db.session.add(Fundamental(ticker=f"{ex}:{sym}", market_cap=int(cap) if cap else None))
            own = _noise(k, 0.003, 60)
            p = 10_000.0
            for i in range(60):
                if i:
                    p *= 1 + side * (0.015 + 0.008 * math.sin(2.3 * i)) + own[i]
                db.session.add(Candle(symbol=sym, time=T0 + i * DAY, open=p, high=p + 50, low=p - 50, close=p, volume=vol))
        db.session.add(Symbol(ticker="HOSE:VCB", symbol="VCB", exchange="HOSE", type="stock", name="VCB", group_name="Ngân hàng"))
        db.session.add(Symbol(ticker="HOSE:OLD", symbol="OLD", exchange="HOSE", type="stock", name="Đã hủy",
                              group_name="BĐS_TM", active=False))
        db.session.add(Candle(symbol="OLD", time=T0, open=1, high=1, low=1, close=1, volume=1))
        db.session.commit()
        yield app.test_client()


def test_history_of_a_sector(client):
    res = client.get("/api/history/NGANH:BDS_TM")
    assert res.status_code == 200
    body = res.get_json()
    assert body["kind"] == "sector" and body["adjusted"] is True and body["adjustable"] is False
    assert body["members"] == 3  # NVL bị loại vì đi ngược nhóm, mã đã hủy niêm yết không vào
    assert body["count"] == 60
    base = next(c for c in body["candles"] if c["time"] == _day("2024-01-02"))  # phiên mốc
    assert base["close"] == si.BASE_VALUE and body["candles"][0]["close"] < si.BASE_VALUE  # giá tăng đều
    assert body["candles"][1]["volume"] == 6500  # DXG + API + PDR
    ranged = client.get(f"/api/history/nganh:bds_tm?from={T0 + 10 * DAY}&to={T0 + 19 * DAY}").get_json()
    assert ranged["count"] == 10


def test_sector_history_rejects_intraday_and_unknown_groups(client):
    res = client.get("/api/history/NGANH:BDS_TM?resolution=60")
    assert res.status_code == 400 and "Ngày, Tuần, Tháng" in res.get_json()["error"]
    assert client.get("/api/history/NGANH:KHONG_CO").status_code == 404
    assert client.get("/api/symbol/NGANH:KHONG_CO").status_code == 404


def test_symbol_info_of_a_sector(client):
    info = client.get("/api/symbol/NGANH:BDS_TM").get_json()
    assert info["ticker"] == "NGANH:BDS_TM" and info["type"] == "index"
    # BĐS_TM dựng như ảnh mẫu ^BDS_TM: mã thanh khoản cao cùng nhịp ngành, chia đều, mốc 2/1/2024.
    assert info["description"] == ("Chỉ số nhóm ngành BĐS_TM · 3 mã thanh khoản cao cùng nhịp ngành, tỉ trọng đều, "
                                   "mốc 100 ngày 2/1/2024")
    assert info["members"] == ["DXG", "API", "PDR"]  # thanh khoản giảm dần, không có NVL
    assert info["market_cap"] == 17e12
    assert info["price"] > info["sma20"] > info["sma50"]  # giá tăng đều
    assert info["change_pct"] > 0


def test_search_puts_sectors_after_an_exact_ticker(client):
    found = [it["ticker"] for it in client.get("/api/search?q=bđs").get_json()["items"]]
    assert found == ["NGANH:BDS_KCN", "NGANH:BDS_TM", "HOSE:VIN", "NASDAQ:BDSX"]
    found = [it["ticker"] for it in client.get("/api/search?q=vin").get_json()["items"]]
    assert found == ["HOSE:VIN", "NGANH:HO_VIN", "NASDAQ:BDSX"]


def test_groups_list_carries_the_sector_ticker(client):
    groups = {g["name"]: g for g in client.get("/api/groups").get_json()["groups"]}
    assert groups["BĐS_TM"]["ticker"] == "NGANH:BDS_TM"
    assert groups["Ngân hàng"]["ticker"] == "NGANH:NGAN_HANG"


def test_symbol_page_of_a_sector_uses_the_history_chart(client):
    html = client.get("/symbol/NGANH:BDS_TM").get_data(as_text=True)
    assert 'chartMode: "history"' in html and 'id="hist-grid"' in html
    assert '"NGANH"' in html  # historyExchanges và sectorExchange: đổi sang mã ngành tại chỗ
    assert 'id="tv-link"' in html and "noreferrer\" hidden>" in html  # TradingView không có mã này
    stock = client.get("/symbol/HOSE:VIC").get_data(as_text=True)
    assert "noreferrer\" hidden>" not in stock


def test_symbol_page_redirects_a_hand_typed_sector_ticker(client):
    res = client.get("/symbol/NGANH:B%C4%90S_TM")  # NGANH:BĐS_TM
    assert res.status_code == 302 and res.headers["Location"].endswith("/symbol/NGANH:BDS_TM")
    assert client.get("/symbol/nganh:bds_tm").headers["Location"].endswith("/symbol/NGANH:BDS_TM")
    assert client.get("/symbol/NGANH:BDS_TM").status_code == 200


def test_sector_index_is_saved_then_read_back_without_computing(client, monkeypatch):
    app = client.application
    first = client.get("/api/history/NGANH:BDS_TM").get_json()
    with app.app_context():
        row = db.session.get(Sector, "BDS_TM")
        assert row.name == "BĐS_TM" and row.members == "DXG API PDR" and row.market_cap == 17_000_000_000_000
        assert row.last_time == T0 + 59 * DAY
        assert SectorCandle.query.filter_by(code="BDS_TM").count() == 60

        def no_build(*args):
            raise AssertionError("đã có bản lưu, không được tính lại")

        monkeypatch.setattr(si.SectorIndexService, "_build", staticmethod(no_build))
        fresh = si.SectorIndexService()  # RAM trống, như vừa khởi động lại server
        data = fresh.data("BDS_TM")
    assert data["members"] == ["DXG", "API", "PDR"] and data["market_cap"] == 17e12
    assert data["candles"] == first["candles"]


def test_sector_index_serves_the_saved_copy_until_it_is_refreshed(client):
    app = client.application
    client.get("/api/history/NGANH:BDS_TM")
    with app.app_context():
        for sym in ("NVL", "DXG", "API", "PDR"):  # nạp thêm một phiên
            db.session.add(Candle(symbol=sym, time=T0 + 60 * DAY, open=1e4, high=1e4, low=1e4, close=1e4, volume=100))
        db.session.commit()
        service = si.SectorIndexService()
        assert service.data("BDS_TM")["candles"][-1]["time"] == T0 + 59 * DAY  # lúc xem chỉ đọc bản lưu
        [(code, _, count)] = service.refresh(["BDS_TM"])  # số mã có thể đổi: phiên mới làm đổi tương quan
        assert (code, count) == ("BDS_TM", 61)
        assert service.data("BDS_TM")["candles"][-1]["time"] == T0 + 60 * DAY  # RAM cũng có bản mới ngay
        assert db.session.get(Sector, "BDS_TM").last_time == T0 + 60 * DAY
        assert SectorCandle.query.filter_by(code="BDS_TM").count() == 61


def test_refresh_sectors_command_saves_the_chosen_groups(client):
    app = client.application
    runner = app.test_cli_runner()
    res = runner.invoke(args=["refresh-sectors", "--codes", "bds_tm,ngan_hang"])
    assert res.exit_code == 0, res.output
    assert "BDS_TM" in res.output and "3 mã     60 nến" in res.output and "Xong 2 nhóm" in res.output
    with app.app_context():
        assert db.session.get(Sector, "NGAN_HANG").members == ""  # VCB không có nến
        assert db.session.get(Sector, "THEP") is None
    bad = runner.invoke(args=["refresh-sectors", "--codes", "KHONG_CO"])
    assert bad.exit_code == 2 and "KHONG_CO" in bad.output



def _add_group(group, rows, days):
    """Thêm mã của một nhóm: rows = [(sàn, mã, vốn hóa hoặc None, hệ số giá)], nến ngày `days` giá 10.000 × hệ số^i."""
    for ex, sym, cap, step in rows:
        db.session.add(Symbol(ticker=f"{ex}:{sym}", symbol=sym, exchange=ex, type="stock", name=sym, group_name=group))
        db.session.add(Fundamental(ticker=f"{ex}:{sym}", market_cap=int(cap) if cap else None))
        for i, t in enumerate(days):
            p = 10_000.0 * step ** i
            db.session.add(Candle(symbol=sym, time=t, open=p, high=p, low=p, close=p, volume=100))
    db.session.commit()


BROKERS = [("HOSE", "SSI", 50e12, 1.01), ("HOSE", "VND", 20e12, 1.0), ("HNX", "SHS", 10e12, 1.0),
           ("HOSE", "VCI", 9e12, 1.0), ("HOSE", "HCM", 8e12, 1.0), ("HNX", "MBS", 7e12, 1.0),
           ("HOSE", "VIX", 6e12, 1.0), ("UPCOM", "TCX", 90e12, 1.5),  # UPCOM: không vào dù vốn hóa lớn
           ("HOSE", "NOC", None, 2.0)]  # chưa có vốn hóa: không vào


def test_cap_recipe_weights_listed_stocks_by_capped_market_cap(client, monkeypatch):
    seen = {}
    real = si.composite_candles

    def spy(bars, **kwargs):
        seen.update(kwargs)
        return real(bars, **kwargs)

    monkeypatch.setattr(si, "composite_candles", spy)
    days = [_day("2019-12-30"), _day("2019-12-31"), _day("2020-01-02"), _day("2020-01-03")]
    with client.application.app_context():
        _add_group("Chứng khoán", BROKERS, days)
        si.SectorIndexService().refresh(["CHUNG_KHOAN"])
    info = client.get("/api/symbol/NGANH:CHUNG_KHOAN").get_json()
    # Như ảnh 8300: mọi mã niêm yết HOSE, HNX có vốn hóa, xếp theo vốn hóa giảm dần; không UPCOM.
    assert info["members"] == ["SSI", "VND", "SHS", "VCI", "HCM", "MBS", "VIX"]
    assert info["description"] == ("Chỉ số nhóm ngành Chứng khoán · 7 mã niêm yết HOSE, HNX, gia quyền vốn hóa "
                                   "(trần 15% mỗi mã), mốc 100 ngày 2/1/2020")
    assert seen["anchor"] == si.CAP_BASE_TIME
    last = 10_000.0 * 1.01 ** 3  # số cổ phiếu = vốn hóa / giá mới nhất
    assert seen["shares"]["SSI"] == pytest.approx(50e12 / last) and seen["shares"]["VND"] == pytest.approx(2e9)
    candles = client.get("/api/history/NGANH:CHUNG_KHOAN").get_json()["candles"]
    assert [c["time"] for c in candles] == days and candles[2]["close"] == 100  # phiên mốc 2/1/2020
    # Chỉ SSI tăng 1%/phiên và bị kẹp ở 15% (vốn hóa thuần sẽ là 45%): chỉ số tăng 0,15%/phiên.
    assert candles[3]["close"] == pytest.approx(100.15, abs=0.01)


def test_cap_recipe_with_few_listed_stocks_says_the_ceiling_splits_equally(client):
    days = [_day("2020-01-02"), _day("2020-01-03")]
    with client.application.app_context():
        _add_group("Cao su", [("HOSE", "GVR", 80e12, 1.0), ("HOSE", "PHR", 8e12, 1.0), ("HNX", "DPR", 3e12, 1.0)], days)
        si.SectorIndexService().refresh(["CAO_SU"])
    info = client.get("/api/symbol/NGANH:CAO_SU").get_json()
    assert info["description"] == ("Chỉ số nhóm ngành Cao su · 3 mã niêm yết HOSE, HNX, tỉ trọng đều "
                                   "(ít mã, trần 15% mỗi mã), mốc 100 ngày 2/1/2020")


def test_cap_recipe_without_any_market_cap_falls_back_to_equal_parts_and_says_so(client):
    days = [_day("2020-01-02"), _day("2020-01-03")]
    with client.application.app_context():
        _add_group("Chứng khoán", [(ex, sym, None, step) for ex, sym, _, step in BROKERS[:3]], days)
        si.SectorIndexService().refresh(["CHUNG_KHOAN"])
    info = client.get("/api/symbol/NGANH:CHUNG_KHOAN").get_json()
    assert info["market_cap"] is None and sorted(info["members"]) == ["SHS", "SSI", "VND"]
    assert info["description"].endswith("tỉ trọng đều (chưa có vốn hóa), mốc 100 ngày 2/1/2020")


def test_only_bds_tm_follows_the_equal_weight_sample():
    assert si.recipe_of("BDS_TM") == si.CORE
    assert all(si.recipe_of(code) == si.CAP for code in si.SECTORS if code != "BDS_TM")
