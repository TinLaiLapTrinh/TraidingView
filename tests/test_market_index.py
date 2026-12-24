"""Chỉ số thị trường (services/market_index.py): tìm kiếm, ghép nến, thông số tính từ nến. Không gọi mạng."""

from app.services import market_index
from app.services.indicators import rsi


def test_every_index_has_a_source_and_a_unique_ticker():
    assert len(market_index.TICKERS) == len(set(market_index.TICKERS))
    for ix in market_index.INDEXES.values():
        assert ix.dnse or ix.vnd, ix.ticker
        assert ix.exchange in {"HOSE", "HNX", "UPCOM"}
    # Tab và link đã lưu trước đây vẫn là chỉ số
    assert {"HOSE:VNINDEX", "HOSE:VN30", "HOSE:VN100"} <= set(market_index.TICKERS)
    assert market_index.get("hose:vnmidcap").vnd == "VNMID"  # VNDirect đặt tên khác TradingView
    assert market_index.get("HOSE:FPT") is None


def test_search_finds_market_indexes_by_size_name():
    first = lambda text: [it["ticker"] for it in market_index.search(text)][:1]  # noqa: E731
    assert first("mid cap") == first("midcap") == first("Vốn hóa vừa") == ["HOSE:VNMIDCAP"]
    assert first("small cap") == first("vốn hóa nhỏ") == ["HOSE:VNSMALLCAP"]
    assert first("large cap") == ["HOSE:VN30"]  # "large cap" của HOSE chính là VN30
    assert first("hnx30") == ["HNX:HNX30"] and first("upcom") == ["UPCOM:UPCOMINDEX"]
    assert len(market_index.search("vn")) == market_index.MAX_SUGGEST  # gõ dở: không chen đầy danh sách
    assert len(market_index.search("chỉ số")) == len(market_index.INDEXES)  # gõ "chỉ số": cả danh sách
    assert market_index.search("nha") == []  # mã cổ phiếu gõ dở không khớp nhầm vào giữa chữ
    assert market_index.search("v") == []


def test_splice_puts_only_older_candles_in_front():
    recent = [{"time": 1797984000, "close": 2}, {"time": 1798070400, "close": 3}]
    older = [{"time": 1700000000, "close": 1}, {"time": 1797984000, "close": 9}]
    candles, since = market_index.splice(recent, older)
    assert [c["close"] for c in candles] == [1, 2, 3] and since == "23/12/2026"  # phiên trùng giữ nến DNSE
    assert market_index.splice(recent, []) == (recent, None)


def test_repair_cuts_broken_wicks_to_the_body():
    good = {"time": 1, "open": 100, "high": 105, "low": 96, "close": 102}
    high = {"time": 2, "open": 1755.42, "high": 4357.26, "low": 1755.42, "close": 1792.43}  # VNMID 05/05/2025 (VNDirect)
    low = {"time": 3, "open": 2203.86, "high": 2214.35, "low": 1282.37, "close": 2211.84}  # VNX50 07/05/2025 (VNDirect)
    out, fixed = market_index.repair([good, high, low])
    assert fixed == 2 and out[0] is good
    assert (out[1]["high"], out[1]["low"]) == (1792.43, 1755.42)
    assert (out[2]["high"], out[2]["low"]) == (2214.35, 2203.86)
    assert high["high"] == 4357.26  # không sửa tại chỗ: bản của nguồn nằm trong bộ nhớ đệm


def test_info_from_daily_candles():
    candles = [{"time": 86400 * i, "open": 100 + i, "high": 101 + i, "low": 99 + i, "close": 100 + i, "volume": i}
               for i in range(60)]
    info = market_index.info(market_index.get("HNX:HNX30"), candles, "VNDirect")
    assert info["type"] == "index" and info["currency"] is None and info["source"] == "VNDirect"
    assert (info["price"], info["change"], info["open"], info["volume"]) == (159, 1, 159, 59)
    assert info["change_pct"] == round(1 / 158 * 100, 2)
    assert (info["high_52w"], info["low_52w"]) == (160, 99)
    assert info["sma20"] == 149.5 and info["sma50"] == 134.5  # trung bình 20, 50 phiên cuối tính cả phiên cuối
    assert info["rsi"] == 100  # chỉ tăng
    empty = market_index.info(market_index.get("HNX:HNX30"), [], "VNDirect")
    assert empty["price"] is None and empty["rsi"] is None


def test_rsi_matches_wilder_by_hand():
    # n = 2: phiên 2 trung bình lãi 0,5, lỗ 0,5 -> 50; phiên 3 lãi (0,5 + 2) / 2 = 1,25, lỗ 0,25 -> 100 − 100/6
    out = rsi([10, 11, 10, 12], 2)
    assert out[:2] == [None, None] and out[2] == 50
    assert round(out[3], 6) == round(100 - 100 / 6, 6)
    assert rsi([1, 2], 14) == [None, None]
