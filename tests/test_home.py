"""Test trang chủ Tổng quan (services/home.py, /api/home/...) với nguồn giả, không gọi mạng."""

import time
from datetime import datetime, timedelta, timezone

import pytest

from app import create_app, db
from app.config import Config
from app.models import Candle, Fundamental, Symbol
from app.services import home, store
from app.services.history import HistoryError
from tests.test_api import active_tab


def raw(code, day, close=100.0, change=0.0, nm=1e12, pt=0.0, adv=0, dec=0, flat=0, ceil=0, floor=0, high=None, low=None):
    return {"code": code, "date": day, "time": "15:12:08", "close": close, "change": change, "pctChange": change / (close - change) * 100,
            "high": high or close, "low": low or close, "nmValue": nm, "nmVolume": nm / 20000, "ptValue": pt, "advances": adv, "declines": dec, "noChange": flat,
            "ceilingStocks": ceil, "floorStocks": floor}


V24 = raw("VNINDEX", "2026-12-24", 1571.11, -34.48, 1.04264329212e13, 2.65e12, 41, 277, 34, 5, 11, 1597.47, 1566.05)
V23 = raw("VNINDEX", "2026-12-23", 1605.59, -14.0, 6.69199984085e12, 4.15e12, 87, 209, 63, 1, 10, 1619.31, 1597.58)


def test_vietnamese_numbers():
    assert home.vn(1571.11, 2) == "1.571,11"
    assert home.vn(-0.001, 2, True) == "0,00"
    assert home.bn(-229.83e9, True) == "−230 tỷ"
    assert home.bn(1.5e9) == "1,5 tỷ"


def test_floor_counts_include_ceiling_and_floor_stocks():
    row = home.floor_row(V24)
    assert (row["up"], row["flat"], row["down"], row["ceil"], row["floor"]) == (46, 34, 288, 5, 11)  # trùng số báo chí 24/12/2026
    vn30 = home.floor_row(raw("VN30", "2026-12-24", adv=4, dec=26))
    assert vn30["ceil"] is None and vn30["floor"] is None and vn30["up"] == 4


def test_hnx_is_closed_after_its_last_session_not_flat():
    rows = [V24, V23, raw("HNX", "2026-12-24", 245.72, 0, nm=0), raw("HNX", "2026-12-23", 245.72, 1.48, 4.8e11, adv=45),
            raw("UPCOM", "2026-12-24", 119.49, -0.72, 3e11)]
    table = home.floors_table(rows, {("HOSE", "2026-12-24"): 1.6e11})
    assert table["session"] == "2026-12-24"
    assert [r["code"] for r in table["rows"]] == ["VNINDEX", "UPCOM"]
    assert table["hnx"] == {"date": "2026-12-23", "close": 245.72, "moved": "2026-12-28", "ticker": "HNX:HNXINDEX"}
    assert table["rows"][0]["foreign"] == 1.6e11
    before = home.floors_table([V23, raw("HNX", "2026-12-23", 245.72, 1.48, 4.8e11)])
    assert before["hnx"] is None and [r["code"] for r in before["rows"]] == ["VNINDEX", "HNX"]


def test_session_before_opening_is_the_previous_one():
    table = home.floors_table([raw("VNINDEX", "2026-12-25", 1571.11, 0, nm=0), V24, V23])
    assert table["session"] == "2026-12-24"


def stock(sym, pct, cap=1e12, match=1e10, group="Ngân hàng", exchange="HOSE", **kw):
    return {"symbol": sym, "ticker": f"{exchange}:{sym}", "exchange": exchange, "name": sym, "group": group, "cap": cap, "price": 10000.0,
            "pct": pct, "tone": "up" if pct > 0 else "down" if pct < 0 else "flat", "volume": 1e6, "match": match, "deal": 0.0, **kw}


def test_stock_rows_keep_match_and_deal_apart_and_mark_limits():
    prices = [
        {"code": "AAA", "floor": "HOSE", "type": "STOCK", "basicPrice": 10, "ceilingPrice": 10.7, "floorPrice": 9.3, "close": 10.7, "nmValue": 5e9, "ptValue": 9e9, "nmVolume": 5},
        {"code": "E1", "floor": "HOSE", "type": "ETF", "basicPrice": 10, "close": 11},
        {"code": "BBB", "floor": "UPCOM", "type": "STOCK", "basicPrice": 10, "ceilingPrice": 11.5, "floorPrice": 8.5, "close": 8.5},
    ]
    a, b = home.stock_rows(prices, {"AAA": ("Thép", "Công ty A", 1e12)})
    assert (a["tone"], a["match"], a["deal"], a["price"], round(a["pct"], 2)) == ("ceil", 5e9, 9e9, 10700, 7.0)
    assert (b["tone"], b["group"], b["match"]) == ("floor", "Khác", 0)


def test_flow_map_keeps_the_biggest_nets_by_sector():
    stocks = [stock("VIC", 1, 3e12, group="Họ Vin"), stock("VHM", -1, 2e12, group="Họ Vin"), stock("BID", 2, 1e12), stock("FPT", 0, 1e12, group="Công nghệ")]
    out = home.flow_map(stocks, {"VIC": 5e9, "VHM": -2e10, "BID": 1e9, "FPT": 0, "XXX": 9e10}, size=2)
    assert [g["group"] for g in out] == ["Họ Vin"] and [(i["symbol"], i["net"]) for i in out[0]["items"]] == [("VHM", -2e10), ("VIC", 5e9)]
    assert home.flow_map(stocks, {}) == []


def test_impact_adds_up_to_the_index_change():
    # 2 mã HOSE vốn hóa 3:1, chỉ số 1000: VIC −4% => −30 điểm, BID +2% => +5 điểm. Mã UPCOM không tính.
    stocks = [stock("VIC", -4, 3e12, group="Họ Vin"), stock("BID", 2, 1e12), stock("ACV", 9, 9e12, exchange="UPCOM")]
    m = home.impact(stocks, 975.0, -25.0)
    assert [(x["symbol"], x["points"]) for x in m["down"] + m["up"]] == [("VIC", -30.0), ("BID", 5.0)]
    assert m["gap_ok"] and m["fitted"] and m["estimate"] == -25.0 and m["vin"] == -30.0 and m["ex_vin"] == 5.0
    # Chỉ số thật −10: phần lệch +15 chia theo độ lớn điểm (30 : 5), tổng các mã bằng đúng −10.
    fit = home.impact(stocks, 990.0, -10.0)
    assert fit["fitted"] and fit["estimate"] == -25.0 and fit["gap"] == 15.0
    assert [(x["symbol"], round(x["points"], 2)) for x in fit["down"] + fit["up"]] == [("VIC", -17.14), ("BID", 7.14)]
    assert fit["total_up"] + fit["total_down"] == -10.0 and fit["vin"] == -17.14 and fit["ex_vin"] == 7.14
    # Lệch quá nửa tổng độ lớn (chỉ số +10, ước tính −25): không chia, giữ số ước tính và báo lệch.
    off = home.impact(stocks, 1010.0, 10.0)
    assert not off["fitted"] and not off["gap_ok"] and off["down"][0]["points"] == -30.0
    assert home.impact([stock("X", 1, cap=None)], 100, 1) is None


def bars(day, hm, volumes, close=lambda i: 1600.0):
    """Nến 5 phút liên tiếp từ giờ `hm` (giờ Việt Nam) của ngày `day`."""
    t0 = int(datetime.fromisoformat(f"{day}T{hm}:00+07:00").timestamp())
    return [{"time": t0 + i * 300, "volume": v, "close": close(i)} for i, v in enumerate(volumes)]


def test_trading_minutes_skip_the_lunch_break():
    minute = lambda hm: home.trading_minute(bars("2026-12-25", hm, [1])[0]["time"])  # noqa: E731
    assert [minute(x) for x in ("08:55", "09:00", "11:25", "11:30", "12:55", "13:00", "14:45", "14:55", "15:05")] == [5, 5, 150, 150, 150, 155, 260, 270, 270]
    assert [home.clock_of(m) for m in (15, 60, 150, 155, 270)] == ["9h15", "10h", "11h30", "13h05", "15h"]


def test_liquidity_adds_the_floors_and_skips_the_open_candle():
    hose = bars("2026-12-22", "13:25", [1]) + bars("2026-12-23", "13:25", [100, 100, 100]) + bars("2026-12-24", "13:25", [200, 200, 200])
    upcom = bars("2026-12-23", "13:25", [10, 10, 10]) + bars("2026-12-24", "13:25", [20, 20, 20])
    today = bars("2026-12-25", "13:25", [90, 90, 3])  # nến 13h35 mới khớp vài giây
    floors = {"VNINDEX": hose + today, "UPCOM": upcom + bars("2026-12-25", "13:25", [9, 9, 1])}
    at = lambda hm: int(datetime.fromisoformat(f"2026-12-25T{hm}:00+07:00").timestamp())  # noqa: E731
    live = home.liquidity(floors, "2026-12-25", at("13:36"), True)
    # 13h36: nến 13h35 chưa đóng nên chỉ so 13h25–13h35: 198 / 440, không phải 202 / 660. Ngày đầu (22/12) có thể thiếu nên bỏ.
    assert (live["now"], live["same"], live["average_same"], live["until"]) == (198, 440, 330, "13h35")
    assert live["pct"] == -55.0 and live["pct_avg"] == -40.0 and live["prev"] == "2026-12-24" and live["avg_sessions"] == 2
    assert len(live["today"]) < len(live["before"]) == len(live["minutes"]) == 54 and live["total"] == 660
    # Đã xong: đủ mọi nến, điểm cuối là KL chính thức (nến UPCoM của nguồn thiếu vài phần trăm).
    done = home.liquidity(floors, "2026-12-25", at("16:00"), False, {"2026-12-25": 210, "2026-12-24": 700})
    assert (done["now"], done["total"], done["until"], done["pct"]) == (210, 700, "15h", -70.0)
    assert done["today"] == sorted(done["today"])
    assert home.liquidity({"VNINDEX": today}, "2026-12-25", at("16:00"), False) is None  # không có phiên trước để so
    assert home.liquidity(floors, "2026-12-25", at("13:26"), True) is None  # chưa có nến nào đóng
    # UPCoM có nến mới hơn HOSE một nhịp: dừng ở nến của HOSE
    late = {"VNINDEX": hose + today[:1], "UPCOM": floors["UPCOM"]}
    assert home.liquidity(late, "2026-12-25", at("13:36"), True)["until"] == "13h30"


def test_day_chart_ends_at_the_price_of_the_index_tile():
    candle = lambda hm, close: {**bars("2026-12-29", hm, [5])[0], "open": 1550, "high": 1556, "low": 1549, "close": close}  # noqa: E731
    candles = [candle("11:15", 1553.0), candle("11:20", 1555.4)]
    row = {"close": 1551.44, "time": "11:28"}
    out = home.end_at_price(candles, row)  # ô số mới hơn nến cuối một nhịp: nối thêm một điểm
    assert len(out) == 3 and out[-1]["time"] == candles[-1]["time"] + 300 and (out[-1]["close"], out[-1]["volume"]) == (1551.44, 0)
    for clock in ("11:23", "11:45", "15:12"):  # cùng nến, nghỉ trưa, đã đóng cửa: sửa giá nến cuối, không thêm nến
        out = home.end_at_price(candles, {**row, "time": clock})
        assert len(out) == 2 and out[-1]["close"] == 1551.44 and out[0] == candles[0]
    assert candles[-1]["close"] == 1555.4  # không sửa bộ nến gốc (giữ trong bộ nhớ, dùng chung)
    assert home.end_at_price(candles, {"close": None, "time": "11:28"}) == candles


def test_surges_find_when_big_money_came_and_left():
    # Bình thường 100 mỗi nến. 10h–10h30 khớp gấp đôi và chỉ số tăng 12 điểm; 13h30–14h gấp ba và giảm 18 điểm.
    usual = [bar for d in ("2026-12-22", "2026-12-23", "2026-12-24") for bar in bars(d, "09:00", [100] * 30) + bars(d, "13:00", [100] * 24)]
    price = lambda i: 1600 + 2 * min(max(i - 11, 0), 6)  # noqa: E731
    morning = bars("2026-12-25", "09:00", [100] * 12 + [200] * 6 + [100] * 12, price)
    fall = lambda i: 1612 - 3 * min(max(i - 5, 0), 6)  # noqa: E731
    noon = bars("2026-12-25", "13:00", [100] * 6 + [300] * 6 + [100] * 12, fall)
    candles = morning + noon
    liq = home.liquidity({"VNINDEX": usual + candles}, "2026-12-25", 2e9, False)
    out = home.surges(liq, candles, 1600.0)
    assert out["in"] == {"from": "10h", "to": "10h30", "minutes": [60, 90], "volume": 1200, "ratio": 2.0, "points": 12.0, "pct": 0.75}
    assert out["out"] == {"from": "13h30", "to": "14h", "minutes": [180, 210], "volume": 1800, "ratio": 3.0, "points": -18.0, "pct": -1.12}
    # Hai khung không chồng giờ: khung tăng sát ngay trước khung giảm mạnh hơn thì lùi ra, không lấy hai khung gần trùng nhau.
    near = home.surges(liq, morning + bars("2026-12-25", "13:00", [100] * 6 + [300] * 6 + [100] * 12, lambda i: 1612 + 5 * (i == 7) - 3 * max(i - 7, 0)), 1600.0)
    assert near["out"]["from"] == "13h40" and near["in"]["to"] == "10h30"
    # Khối lượng như thường ngày: không có khung nào gọi là tiền lớn dù chỉ số đổi.
    calm = [{**c, "volume": 100} for c in candles]
    quiet = home.liquidity({"VNINDEX": usual + calm}, "2026-12-25", 2e9, False)
    assert home.surges(quiet, calm, 1600.0) == {"in": None, "out": None}


def test_whole_market_adds_the_floors_but_not_vn30():
    rows = [V24, V23, raw("VN30", "2026-12-24", 1661.39, -38.89, adv=4, dec=26), raw("UPCOM", "2026-12-24", 119.49, -0.72, 3e11, adv=51, dec=107, flat=67, ceil=6, floor=19),
            raw("UPCOM", "2026-12-23", 120.21, 0, 2.4e11), raw("HNX", "2026-12-23", 245.72, 1.48, 4.8e11)]
    table = home.floors_table(rows, {("HOSE", "2026-12-24"): 1.667e11, ("UPCOM", "2026-12-24"): 2.2e10, ("UPCOM", "2026-12-25"): 5e9})
    total = table["total"]
    assert total["match"] == V24["nmValue"] + 3e11 and total["exchanges"] == ["HOSE", "UPCOM"]
    assert (total["up"], total["flat"], total["down"], total["ceil"], total["floor"]) == (46 + 57, 34 + 67, 288 + 126, 11, 30)
    assert total["foreign"] == 1.667e11 + 2.2e10 == table["foreign"][-1]["net"]
    assert table["foreign"][-1]["date"] == "2026-12-24"  # ngày chỉ có UPCoM thì chưa đủ số, không lấy
    # Phiên trước còn sàn HNX: cộng cả ba sàn
    assert total["prev"]["date"] == "2026-12-23" and total["prev"]["match"] == pytest.approx(V23["nmValue"] + 2.4e11 + 4.8e11)
    assert total["avg_volume"] is None and table["volumes"]["2026-12-23"] == total["prev"]["volume"]
    many = [raw("VNINDEX", (datetime(2026, 12, 24) - timedelta(days=i)).date().isoformat(), nm=2e12) for i in range(21)]
    assert home.floors_table(many)["total"]["avg_volume"] == 1e8


def test_technical_levels_need_enough_sessions():
    rows = [home.floor_row(raw("VNINDEX", (datetime(2026, 12, 24) - timedelta(days=i)).date().isoformat(), 1500.0 + i, high=1510.0 + i, low=1490.0 + i)) for i in range(250)]
    t = home.technicals(rows)
    assert (t["ma20"], t["ma50"], t["ma200"]) == (1509.5, 1524.5, 1599.5)
    assert t["low52w"] == {"v": 1490.0, "date": "2026-12-24"} and t["high52w"]["v"] == 1759.0 and t["high20"]["v"] == 1529.0
    assert [d["low"] for d in t["days"]] == [1490.0, 1491.0, 1492.0, 1493.0, 1494.0, 1495.0]
    short = home.technicals(rows[:60])
    assert short["ma50"] == 1524.5 and short["ma200"] is None and short["high52w"] is None
    assert home.technicals([]) is None


def test_sector_share_change_compares_with_past_sessions():
    stocks = [stock("A", 1, match=3e9, group="Thép"), stock("B", -1, match=1e9, group="Điện")]
    rows = {r["group"]: r for r in home.sector_table(stocks, {"A": 5e8}, {"A": 10, "B": 10})}
    assert rows["Thép"]["share"] == 75 and rows["Thép"]["share_change"] == 25 and rows["Điện"]["share_change"] == -25
    assert rows["Thép"]["foreign"] == 5e8 and rows["Thép"]["lead"] == "A"
    assert home.sector_table(stocks)[0]["share_change"] is None


def test_quick_lists_drop_illiquid_stocks():
    stocks = [stock("A", 6, match=2e9), stock("B", 9, match=1e8), stock("C", -3, match=9e9), stock("D", 0.0, match=2e9, deal=5e10)]
    lists = {x["key"]: [i["symbol"] for i in x["items"]] for x in home.quick_lists(stocks, {"A": -1e9, "C": 2e9}, {"C": 2e5})}
    assert lists["gain"] == ["A"] and lists["lose"] == ["C"] and lists["deal"] == ["D"]
    assert lists["surge"] == ["C"] and lists["fbuy"] == ["C"] and lists["fsell"] == ["A"]


def test_drawdown_thresholds_and_breadth():
    flat = [100.0] * 250
    d = home.drawdowns({"A": flat[:-2] + [90, 80], "B": flat[:-2] + [72, 70], "C": flat, "NEW": [1, 2]}, ["A", "B", "C", "NEW"])
    assert round(home.CALL_DROP, 1) == 16.7 and round(home.FORCE_DROP, 1) == 28.6
    assert d["pool"] == 3 and [i["symbol"] for i in d["items"]] == ["B", "A", "C"]
    assert d["call"] == [2, 1] and d["force"] == [1, 0]  # B −28% phiên trước chưa tới 28,6%
    b = home.breadth({"UP": [float(i) for i in range(1, 251)], "DOWN": [float(i) for i in range(250, 0, -1)]})
    assert b["ma20"] == 50 and b["high"] == 1 and b["low"] == 1


def test_breadth_counts_close_equal_to_old_low_despite_float_noise():
    # HUB 25/12/2026: đáy cũ 9.640, đóng cửa 9.640 nhưng nối bằng % thay đổi ra 9.640,000000000002
    past = [12000.0] * 120 + [9640.0] + [11000.0] * 128
    hub = past + [9640.000000000002]
    assert hub[-1] > 9640.0
    top = [9.0] * 100 + [10.0] + [9.5] * 148 + [10.0 - 1e-12]
    b = home.breadth({"HUB": hub, "TOP": top, "FLAT": [10.0] * 250})
    assert b["low"] == 1 and b["high"] == 1  # FLAT đứng giá cả năm: không là đỉnh, không là đáy


def days(n, close=lambda i: 1600.0, **kw):
    """n phiên mới -> cũ."""
    end = datetime(2026, 12, 24)
    out = []
    for i in range(n):
        c = close(i)
        out.append(home.floor_row(raw("VNINDEX", (end - timedelta(days=i)).date().isoformat(), c, 1.0, 1e13, high=c + 10, low=c - 10, **kw)))
    return out


def test_levels_never_overlap():
    falling = home.levels(days(25, lambda i: 1500 + 5 * i))  # mới nhất thấp nhất
    assert falling["a"] == 1490 and falling["c"] == 1547.5 and "MA20" in falling["c_from"]
    rising = home.levels(days(25, lambda i: 1700 - 5 * i))
    assert rising["c"] == 1710 and rising["a"] == 1595 and rising["a"] < rising["price"] < rising["c"]
    assert home.levels(days(10)) is None


def test_streak():
    assert home.streak([5, 1, -2]) == 2 and home.streak([-1, -1, -1]) == -3 and home.streak([0, 1]) == 0 and home.streak([]) == 0


def test_headline_and_cards_match_the_24_december_session():
    cur, prev = home.floor_row(V24), home.floor_row(V23)
    total = {"up": 103, "down": 414, "volume": 5.78e8, "prev": {"volume": 3.93e8}}
    assert home.headline(cur, False, total) == "VN-Index mất 34,5 điểm (−2,15%), khối lượng khớp tăng 47% so với phiên trước"
    assert "414 mã giảm so với 103 mã tăng" in home.headline(cur, True, total)  # trong phiên không so với cả phiên trước
    imp = {"down": [{"symbol": s, "points": -5.0} for s in "ABCDE"], "up": [], "vin": -9.0, "ex_vin": -25.5}
    foreign = {"date": "2026-12-24", "net": 1.67e11}
    cards = home.why_cards(cur, [cur, prev], False, imp, [], foreign, None)
    assert [c["title"] for c in cards] == ["Vài mã lớn chi phối", "Bán lan rộng", "Khớp lệnh tăng khi giá giảm"]
    assert "Khớp lệnh tăng khi giá giảm" not in [c["title"] for c in home.why_cards(cur, [cur, prev], True, imp, [], foreign, None)]
    out = home.not_because(cur, imp, foreign, None)
    assert out[0] == "khối ngoại: phiên này mua ròng 167 tỷ" and "25,5 điểm" in out[1]
    assert home.not_because(cur, None, {"date": "2026-12-23", "net": 1e11}, None) == []  # số của phiên khác thì không dùng


def test_breadth_and_money_flow_cards():
    cur = home.floor_row(V24)
    wide = {"count": 412, "low": 116, "high": 3, "ma20": 17.7, "ma200": 15.7}
    sector = {"group": "Chứng khoán", "pct": -1.7, "share": 16.1, "share_change": 3.4, "up": 1, "down": 20}
    cards = {c["title"]: c for c in home.why_cards(cur, [cur], True, None, [sector], None, None, wide)}
    assert cards["Nhiều mã thủng đáy 52 tuần"]["value"] == "116 / 412 mã"
    assert "3,4 điểm %" in cards["Ngành hút tiền hơn thường lệ"]["text"]
    calm = home.why_cards(cur, [cur], True, None, [{**sector, "share_change": 0.4}], None, None, {**wide, "low": 9})
    assert not {"Nhiều mã thủng đáy 52 tuần", "Ngành hút tiền hơn thường lệ"} & {c["title"] for c in calm}


def test_one_session_is_not_a_streak():
    texts = lambda nets: " ".join(s["if"] for s in home.outlook(days(25), nets)["signals"])  # noqa: E731
    assert "khối ngoại" not in texts([1e9, -1e9]) and "khối ngoại" in texts([1e9, 2e9])


def test_versioned_static_files_are_cached_and_warm_never_fails(app):
    c = app.test_client()
    assert "immutable" in c.get("/static/js/home.js?v=1").headers["Cache-Control"]
    assert "immutable" not in (c.get("/static/js/home.js").headers.get("Cache-Control") or "")
    svc = app.extensions["home"]
    svc.warm()
    assert "depth" in svc._cache
    svc._cache.clear()
    svc.history.down = True
    svc.warm()


def fut(code, deri, day, close, change, oi, volume=1000):
    return {"code": code, "deri_code": deri, "date": day, "close": close, "change": change, "open_interest": oi,
            "volume": volume, "value": None}


# Số thật VNDirect quanh kỳ đáo hạn 17/12/2026 (rút gọn, mới -> cũ như nguồn): hôm đáo hạn hợp đồng cũ ghi OI 0.
FUTURES = [
    fut("41I1H1000", "VN30F1M", "2026-12-25", 1672.0, 6.0, 36888), fut("41I1H2000", "VN30F2M", "2026-12-25", 1672.0, 0, 512),
    fut("41I2H1000", "V100F1M", "2026-12-25", 1594.9, 0, 41), fut("41BAH3000", "GB10F2Q", "2026-12-25", 104.0, 0, 0, 0),
    fut("41I1H1000", "VN30F1M", "2026-12-24", 1666.0, -33.6, 36256), fut("41I1H2000", "VN30F2M", "2026-12-24", 1670.0, 0, 500),
    fut("41I1H1000", "VN30F1M", "2026-12-18", 1740.0, 0.0, 28878), fut("41I1H2000", "VN30F2M", "2026-12-18", 1740.0, 0, 710),
    fut("41I1GC000", "VN30F1M", "2026-12-17", 1747.7, -6.3, 0, 148902), fut("41I1H1000", "VN30F2M", "2026-12-17", 1740.0, -12, 19350),
    fut("41I1H2000", "VN30F1Q", "2026-12-17", 1740.0, 0, 0, 3),  # hợp đồng quý mở rồi đóng trong ngày: không phải đáo hạn
    fut("41I1GC000", "VN30F1M", "2026-12-16", 1754.0, -16.0, 22154), fut("41I1H1000", "VN30F2M", "2026-12-16", 1752.0, -18.7, 9495),
]
# Khối ngoại từng hợp đồng: mã KRX của F1M từng phiên, thêm một hợp đồng VN100 (41I2...) không được cộng vào.
_F1 = {"2026-12-25": "41I1H1000", "2026-12-24": "41I1H1000", "2026-12-18": "41I1H1000", "2026-12-17": "41I1GC000", "2026-12-16": "41I1GC000"}
FUTURES_FOREIGN = [{"code": _F1[d], "date": d, "net_volume": v, "net_value": v * 1.7e8} for d, v in
                   (("2026-12-25", 1178), ("2026-12-24", -3712), ("2026-12-18", 356), ("2026-12-17", 178), ("2026-12-16", 329))]
FUTURES_FOREIGN += [{"code": "41I1H2000", "date": "2026-12-25", "net_volume": -2, "net_value": -2 * 1.7e8},
                    {"code": "41I2H1000", "date": "2026-12-25", "net_volume": -2, "net_value": -3e8}]


def test_derivatives_sum_vn30_open_interest_and_count_foreign_since_expiry():
    d = home.derivatives(FUTURES, FUTURES_FOREIGN)
    assert d["session"] == "2026-12-25" and d["expiry"] == "2026-12-17"
    f = d["front"]
    assert (f["code"], f["close"], f["change"], f["front_oi"]) == ("41I1H1000", 1672.0, 6.0, 36888)
    assert f["oi"] == 36888 + 512, "OI cộng mọi hợp đồng VN30, không cộng VN100 hay trái phiếu"
    assert f["oi_change"] == (36888 + 512) - (36256 + 500)
    assert f["foreign"] == 1178 - 2, "cộng mọi hợp đồng VN30 (F1M, F2M), bỏ VN100"
    by = {x["date"]: x for x in d["days"]}
    assert [x["date"] for x in d["days"]] == ["2026-12-16", "2026-12-17", "2026-12-18", "2026-12-24", "2026-12-25"]
    assert by["2026-12-17"]["oi_change"] is None and by["2026-12-18"]["oi_change"] is None, "đáo hạn làm OI tụt rồi nhảy lại"
    assert d["since_expiry"] == {"from": "2026-12-18", "sessions": 3, "net_volume": 356 - 3712 + 1176,
                                 "net_value": pytest.approx((356 - 3712 + 1176) * 1.7e8)}
    assert home.derivatives([fut("41BAH3000", "GB10F2Q", "2026-12-25", 104.0, 0, 0)], FUTURES_FOREIGN) == {}


def test_derivatives_skip_session_not_yet_traded():
    # 08:30 28/12/2026: nguồn đã có dòng phiên 28/12, mọi hợp đồng khớp 0, OI 0, giá bằng tham chiếu
    early = [fut("41I1H1000", "VN30F1M", "2026-12-28", 1672.0, 0.0, 0, 0), fut("41I1H2000", "VN30F2M", "2026-12-28", 1672.0, 0.0, 0, 0)]
    d = home.derivatives(early + FUTURES, FUTURES_FOREIGN)
    assert d["session"] == "2026-12-25" and d["front"]["oi"] == 36888 + 512
    assert d["days"][-1]["date"] == "2026-12-25" and d["since_expiry"]["sessions"] == 3


def test_events_are_checked():
    assert home.clean_events([{"date": "2027-01-02", "text": " b "}, {"date": "2026-12-28", "text": "a"}])[0]["text"] == "a"
    for bad in ("x", [{"date": "28/12", "text": "a"}], [{"date": "2026-12-28", "text": ""}], [1]):
        with pytest.raises(ValueError):
            home.clean_events(bad)


# ---------- Dịch vụ và API ----------
class FakeHistory:
    def __init__(self):
        self.calls, self.down = [], False

    def market_prices(self, codes, size=20):
        self.calls.append(codes)
        if self.down:
            raise HistoryError("vndirect down")
        if codes == ["VNINDEX"]:
            older = [raw("VNINDEX", (datetime(2026, 12, 22) - timedelta(days=i)).date().isoformat(), 1620.0, 1, 8e12, high=1630, low=1610) for i in range(40)]
            return [V24, V23, *older]
        return [raw("VN30", "2026-12-24", 1661.39, -38.89, adv=4, dec=26), raw("HNX", "2026-12-24", 245.72, 0, nm=0),
                raw("HNX", "2026-12-23", 245.72, 1.48, 4.8e11), raw("UPCOM", "2026-12-24", 119.49, -0.72, 3e11)]

    def foreign_by_floor(self, size=9):
        return {("HOSE", "2026-12-24"): 1.667e11, ("HOSE", "2026-12-23"): -2.2e11, ("UPCOM", "2026-12-24"): 2.2e10}

    def session_prices(self, day, fields=None):
        self.calls.append((day, bool(fields)))
        if self.down:
            raise HistoryError("vndirect down")
        base = {"type": "STOCK", "ceilingPrice": 99, "floorPrice": 1, "nmVolume": 1e6, "ptValue": 0}
        return [{**base, "code": "VIC", "floor": "HOSE", "basicPrice": 10, "close": 9.7, "nmValue": 5e10},
                {**base, "code": "SHS", "floor": "HOSE", "basicPrice": 10, "close": 10.2, "nmValue": 2e10}]

    def session_foreign(self, day):
        return {"VIC": -3e9, "SHS": 1e9}

    def proprietary_flow(self, code, days):
        return {"VNINDEX": [{"date": "2026-12-23", "net_value": 6e11}], "UPCOM": [{"date": "2026-12-23", "net_value": -9e9}, {"date": "2026-12-24", "net_value": 1e9}]}.get(code, [])

    def proprietary_day(self, day):
        return {"VIC": 4e9, "SHS": -1e9} if day == "2026-12-23" else {}

    def ratios_latest(self, code, codes):
        return {"PRICE_TO_EARNINGS": 9.89, "PRICE_TO_BOOK": 1.68}

    def futures_prices(self, since):
        return FUTURES

    def futures_foreign(self, since):
        return FUTURES_FOREIGN

    def candles(self, code, resolution, start=None, end=None, is_index=False):
        t0 = int(datetime(2026, 12, 23, 2, 15, tzinfo=timezone.utc).timestamp())
        out = [{"time": t0 + i * 300, "open": 1600, "high": 1600, "low": 1600, "close": 1600 + i, "volume": 100} for i in range(5)]
        first = [{**out[0], "time": t0 - 86400}]  # ngày đầu của khoảng tải về, có thể bị cắt giữa phiên
        return {"candles": first + out + [{**c, "time": c["time"] + 86400, "volume": 150} for c in out[:3]]}


class FakeTV:
    def world(self, tickers):
        return [{"ticker": "TVC:DJI", "price": 50544.0, "change": 433.0, "change_pct": 0.86, "price_time": None, "session": None, "update_mode": None},
                {"ticker": "TVC:US10Y", "price": 5.03, "change": 0.01, "change_pct": 0.2, "price_time": 1798160000, "session": "market", "update_mode": "streaming"}]

    def futures(self, tickers):
        return [{"ticker": "ICEEUR:BRN1!", "price": 70.0, "change": 1.0, "change_pct": 1.4, "update_mode": "delayed_streaming_600"}]


@pytest.fixture
def app(tmp_path):
    cfg = type("TestConfig", (Config,), {
        "DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "home.db"), "VPS_ENABLED": False, "DNSE_API_KEY": "",
    })
    app = create_app(cfg)
    clock = datetime(2026, 12, 24, 16, 0, tzinfo=home.VN_TZ)
    app.extensions["home"] = home.HomeService(FakeTV(), FakeHistory(), str(tmp_path), now=lambda: clock)
    with app.app_context():
        db.create_all()
        db.session.add_all([
            Symbol(ticker="HOSE:VIC", symbol="VIC", exchange="HOSE", type="stock", name="Vingroup", group_name="Họ Vin", active=True),
            Symbol(ticker="HNX:SHS", symbol="SHS", exchange="HNX", type="stock", name="SHS", group_name="Chứng khoán", active=True),
            Fundamental(ticker="HOSE:VIC", market_cap=int(9e14)), Fundamental(ticker="HNX:SHS", market_cap=int(1e13), pe=8.0),
        ])
        t0 = int(datetime(2026, 3, 1, tzinfo=timezone.utc).timestamp())
        for sym in ("VIC", "SHS"):
            db.session.add_all([Candle(symbol=sym, time=t0 + i * 86400, open=1, high=1, low=1, close=100, volume=1) for i in range(290)])
        db.session.commit()
        yield app


def test_every_block_answers(app):
    c = app.test_client()
    market = c.get("/api/home/market").get_json()
    assert market["session"] == "2026-12-24" and not market["live"] and market["hnx"]["close"] == 245.72 and not market["moved"]
    story = c.get("/api/home/story").get_json()
    assert story["headline"].startswith("VN-Index mất 34,5 điểm") and len(story["kpis"]) == 4 and len(story["outlook"]["scenarios"]) == 3
    assert story["kpis"][2] == {"label": "Khớp toàn thị trường", "value": "10.726 tỷ", "tone": "", "note": "KL khớp +50% so với phiên trước"}
    assert story["technical"]["ma20"] and story["technical"]["ma200"] is None
    assert not c.get("/api/home/board").get_json()["compared"]
    depth = c.get("/api/home/depth").get_json()
    assert depth["drawdown"]["pool"] == 2 and depth["valuation"]["pe"] == 9.89 and depth["breadth"]["count"] == 2
    board = c.get("/api/home/board").get_json()
    assert board["compared"]
    assert board["sectors"][0]["ticker"].startswith("NGANH:")
    # Ô VN30 kèm Basis (VN30F1M − VN30 cùng nến 5 phút) thay cho ô khối ngoại.
    vn30 = story["kpis"][1]
    assert vn30["label"] == "VN30" and vn30["value"] == "1.661,39" and vn30["basis"]["basis"] == 0 and market["basis"] == vn30["basis"]
    # Một số khối ngoại toàn thị trường: bản đồ, ô Toàn thị trường, biểu đồ cột; cộng các sàn ra đúng số đó.
    flows = board["flows"]
    assert flows["foreign_net"] == market["total"]["foreign"] == depth["foreign"][-1]["net"] == 1.667e11 + 2.2e10 and flows["foreign_run"] == 1
    assert sum(r["foreign"] for r in market["rows"] if r["foreign"] is not None) == market["total"]["foreign"]
    assert [i["symbol"] for g in flows["foreign"] for i in g["items"]] == ["VIC", "SHS"]
    assert flows["prop_date"] == "2026-12-23" and flows["prop_net"] == 6e11 - 9e9 and flows["prop"][0]["items"][0]["net"] == 4e9
    world = c.get("/api/home/world").get_json()["regions"]
    assert world[0]["items"][0]["name"] == "Dow Jones" and [i["name"] for i in world[1]["items"]] == ["Mỹ 10 năm", "Dầu Brent"]
    chart = c.get("/api/home/chart/vnindex?days=1").get_json()
    assert len(chart["candles"]) == 3 and chart["ref"] == 1605.59 and chart["candles"][-1]["close"] == market["rows"][0]["close"]
    # Thanh khoản: ba sàn cộng lại (bản giả trả cùng bộ nến cho mỗi sàn); điểm cuối là KL chính thức cả ngày
    liq = c.get("/api/home/liquidity").get_json()
    assert liq["session"] == "2026-12-24" and liq["prev"] == "2026-12-23" and liq["until"] == "15h"
    assert liq["today"][3] == 450 and liq["now"] == market["total"]["volume"] and liq["total"] == market["total"]["prev"]["volume"]
    assert liq["pct"] == round((liq["now"] / liq["total"] - 1) * 100, 1) and set(liq["surges"]) == {"in", "out"}
    assert c.get("/api/home/chart/ABC").status_code == 400 and c.get("/api/home/nope").status_code == 404
    deri = c.get("/api/home/derivatives").get_json()
    assert deri["front"]["close"] == 1672.0 and deri["since_expiry"]["sessions"] == 3


def test_source_down_keeps_the_last_numbers(app):
    c, svc = app.test_client(), app.extensions["home"]
    assert c.get("/api/home/market").status_code == 200
    svc.history.down = True
    # Hết hạn lâu hơn STALE_GRACE. Không đặt 0: time.monotonic() đếm từ lúc bật máy, máy vừa bật (GitHub Actions) thì 0 vẫn còn mới.
    svc._cache = {k: (time.monotonic() - home.STALE_GRACE - 1, v[1]) for k, v in svc._cache.items()}
    body = c.get("/api/home/market")
    assert body.status_code == 200 and body.get_json()["stale"] and body.get_json()["rows"][0]["close"] == 1571.11
    svc._cache.clear()
    assert c.get("/api/home/market").status_code == 502


def test_past_sessions_are_fetched_once_and_kept_on_disk(app):
    svc = app.extensions["home"]
    svc.depth()
    past = [x for x in svc.history.calls if isinstance(x, tuple) and x[1]]
    assert len(past) == home.AVG_SESSIONS and "2026-12-24" not in [d for d, _ in past]
    again = home.HomeService(FakeTV(), FakeHistory(), svc.folder, now=svc._now)
    again.depth()
    assert not [x for x in again.history.calls if isinstance(x, tuple) and x[1]]


def test_events_can_be_edited(app):
    c = app.test_client()
    assert c.get("/api/home/events").get_json()["items"][0]["date"] == "2026-12-28"
    assert c.put("/api/home/events", json={"items": [{"date": "2027-01-21", "text": "Đáo hạn phái sinh"}]}).status_code == 200
    assert c.get("/api/home/events").get_json()["items"] == [{"date": "2027-01-21", "text": "Đáo hạn phái sinh"}]
    assert c.put("/api/home/events", json={"items": "x"}).status_code == 400


def test_stock_that_changed_floor_is_moved_not_duplicated(app):
    c = app.test_client()
    c.get("/api/home/board")  # nguồn giá báo SHS đã khớp ở HOSE
    rows = {t: (a, g) for t, a, g in db.session.query(Symbol.ticker, Symbol.active, Symbol.group_name).filter(Symbol.symbol == "SHS")}
    assert rows == {"HNX:SHS": (False, "Chứng khoán"), "HOSE:SHS": (True, "Chứng khoán")}
    assert db.session.get(Fundamental, "HOSE:SHS").pe == 8.0
    assert c.get("/api/moved").get_json() == {"tickers": {"HNX:SHS": "HOSE:SHS"}}
    assert c.get("/symbol/HNX:SHS").headers["Location"].endswith("/symbol/HOSE:SHS")
    assert store.move_listings({"SHS": "HOSE:SHS"}) == []


def test_universe_refresh_moves_listings(app):
    class Listing:
        def list_stocks(self, floors=None):
            return [{"code": "VIC", "floor": "HOSE", "type": "STOCK"}, {"code": "SHS", "floor": "HOSE", "type": "STOCK"}]

    from app.services import collector

    collector.refresh_universe_vn(Listing())
    assert sorted(store.active_symbols()) == ["SHS", "VIC"]


def test_home_is_the_front_page_and_price_board_moves(app):
    c = app.test_client()
    front = c.get("/").get_data(as_text=True)
    assert 'id="hm-map"' in front and active_tab(front) == "Tổng quan"
    board = c.get("/bang-gia").get_data(as_text=True)
    assert 'id="bd-table"' in board and active_tab(board) == "Bảng giá"
    assert 'href="/bang-gia" title="Về bảng giá"' in c.get("/symbol/HOSE:VIC").get_data(as_text=True)


# ---------- Bảng giá (/api/screener?market=vietnam) ----------
def test_board_page_sorts_filters_and_pages():
    stocks = [stock("ACB", 1.0, cap=3e12, ref=9900.0), stock("BID", -2.0, cap=None, ref=10200.0),
              stock("VCB", 0.5, cap=5e12, exchange="UPCOM", ref=9950.0)]
    desc = home.board_page(stocks, "market_cap", "desc", 1, 10)
    assert desc["total"] == 3 and [r["symbol"] for r in desc["items"]] == ["VCB", "ACB", "BID"]  # thiếu vốn hóa luôn cuối
    asc = home.board_page(stocks, "market_cap", "asc", 1, 10)
    assert [r["symbol"] for r in asc["items"]] == ["ACB", "VCB", "BID"]
    row = desc["items"][1]
    assert row == {"ticker": "HOSE:ACB", "symbol": "ACB", "description": "ACB", "exchange": "HOSE", "price": 10000.0,
                   "change_pct": 1.0, "change": 100.0, "volume": 1e6, "market_cap": 3e12, "group": "Ngân hàng", "currency": "VND",
                   # các cột bảng điện; chưa khớp hoặc nguồn thiếu thì None
                   "value": stocks[0]["match"], "ref": 9900.0, "ceiling": None, "floor": None, "high": None, "low": None}
    found = home.board_page(stocks, "change_pct", "desc", 1, 10, query=" c ")
    assert found["total"] == 2 and [r["symbol"] for r in found["items"]] == ["ACB", "VCB"]  # chữ gõ nằm trong mã
    page2 = home.board_page(stocks, "symbol", "asc", 2, 2)
    assert page2["total"] == 3 and [r["symbol"] for r in page2["items"]] == ["VCB"]


class BoardTV:
    """TradingView giả cho Bảng giá, trang mã: tra mã nào cũng không ra (như mã mới niêm yết TradingView chưa thêm)."""

    def __init__(self):
        self.calls = []

    def screener(self, **kw):
        self.calls.append(kw)
        return {"market": kw["market"], "total": 1221, "page": kw["page"], "limit": kw["limit"],
                "items": [{"ticker": "HOSE:VIC", "symbol": "VIC"}]}

    def symbol(self, ticker):
        return None


def test_price_board_lists_every_floor_from_vndirect(app):
    tv = app.extensions["tradingview"] = BoardTV()
    c = app.test_client()
    data = c.get("/api/screener?market=vietnam&sort=change_pct&order=desc&limit=10").get_json()
    assert (data["source"], data["session"], data["total"]) == ("VNDirect", "2026-12-24", 2) and not tv.calls
    shs, vic = data["items"]
    # SHS: sàn theo VNDirect (đã sang HOSE), tham chiếu 10 nghìn, đóng 10,2 nghìn -> +200 đồng, +2%; nhóm, P/E từ kho.
    assert (shs["ticker"], shs["price"], shs["change"], shs["change_pct"], shs["group"]) == ("HOSE:SHS", 10200.0, 200.0, 2.0, "Chứng khoán")
    assert (vic["ticker"], vic["change"], vic["market_cap"], vic["description"]) == ("HOSE:VIC", -300.0, 9e14, "Vingroup")
    assert c.get("/api/screener?market=vietnam&q=sh").get_json()["total"] == 1
    assert c.get("/api/screener?market=vietnam&sort=pe").status_code == 400
    assert c.get("/api/screener?market=vietnam&order=up").status_code == 400


def test_price_board_falls_back_to_tradingview_and_says_so(app):
    tv = app.extensions["tradingview"] = BoardTV()
    app.extensions["home"].history.down = True  # VNDirect lỗi, chưa có bản nào
    data = app.test_client().get("/api/screener?market=vietnam&page=1&limit=25").get_json()
    assert data["source"] == "TradingView" and "VNDirect đang lỗi" in data["fallback"] and data["total"] == 1221
    assert tv.calls[0]["market"] == "vietnam" and data["items"][0]["group"] == "Họ Vin"


def test_symbol_tradingview_lacks_comes_from_store_and_vndirect(app, monkeypatch):
    app.extensions["tradingview"] = BoardTV()
    c = app.test_client()
    info = c.get("/api/symbol/HOSE:VIC").get_json()
    assert (info["description"], info["group"], info["market_cap"], info["type"], info["currency"]) == ("Vingroup", "Họ Vin", 9e14, "stock", "VND")
    # Giá phiên từ VNDirect (nghìn đồng -> đồng): tham chiếu 10.000, đóng 9.700, trần 99.000, sàn 1.000.
    assert (info["price"], info["change"], info["change_pct"], info["ref"], info["ceiling"], info["floor"]) == (9700.0, -300.0, -3.0, 10000.0, 99000.0, 1000.0)
    assert info["source"] == "VNDirect" and "TradingView chưa có mã này" in info["fallback"]
    assert c.get("/api/symbol/HOSE:ZZZ").status_code == 404

    finfo = [{"date": "2026-12-23", "open": 10, "high": 10.5, "low": 9.8, "close": 10, "adOpen": 10, "adHigh": 10.5, "adLow": 9.8,
              "adClose": 10, "nmVolume": 1000.0, "ptVolume": 0.0}]
    monkeypatch.setattr(app.extensions["history"], "_fetch_finfo", lambda symbol, start, end: finfo)
    hist = c.get("/api/history/HOSE:VIC?resolution=D").get_json()
    assert hist["count"] == 1 and hist["candles"][0]["close"] == 10000 and hist["source"] == "VNDirect"
    assert c.get("/api/history/HOSE:ZZZ?resolution=D").status_code == 404

    app.extensions["home"].history.down = True
    app.extensions["home"]._cache.clear()
    down = c.get("/api/symbol/HOSE:VIC").get_json()  # VNDirect lỗi: vẫn có tên, ngành, chỉ thiếu giá, và nói rõ
    assert down["description"] == "Vingroup" and "price" not in down and "VNDirect đang lỗi" in down["fallback"]
