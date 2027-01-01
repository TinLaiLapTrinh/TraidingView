import pytest

from app.services.history import HistoryClient, HistoryError

# Ngày 02/01/2013 của SAM: giá gốc 7,6 / điều chỉnh 2,959 (hệ số ~2,568), tính theo nghìn đồng.
SAM_ROWS = [
    {"date": "2013-01-02", "open": 7.4, "high": 7.7, "low": 7.4, "close": 7.6,
     "adOpen": 2.882, "adHigh": 2.998, "adLow": 2.882, "adClose": 2.959,
     "nmVolume": 2968240.0, "ptVolume": 0.0},
    {"date": "2013-01-03", "open": 7.5, "high": 7.6, "low": 7.3, "close": 7.3,
     "adOpen": 2.921, "adHigh": 2.959, "adLow": 2.843, "adClose": 2.843,
     "nmVolume": 3580690.0, "ptVolume": 1000.0},
]
T_0102 = 1357084800  # 2013-01-02 00:00 UTC


def dchart_ok(**overrides):
    raw = {"s": "ok", "t": [1, 2], "o": [10, 11], "h": [12, 13], "l": [9, 10], "c": [11, 12], "v": [5, 6]}
    raw.update(overrides)
    return raw


def make_client(dchart=None, finfo=None):
    """HistoryClient với hai lớp gọi mạng được thay bằng dữ liệu có sẵn."""
    client = HistoryClient(cache_ttl=60)
    client.dchart_calls, client.finfo_calls = [], []
    dchart = list(dchart or [])

    def fake_dchart(symbol, resolution, start, end):
        client.dchart_calls.append((symbol, resolution, start, end))
        return dchart.pop(0)

    def fake_finfo(symbol, from_date, to_date):
        client.finfo_calls.append((symbol, str(from_date), str(to_date)))
        if isinstance(finfo, Exception):
            raise finfo
        if finfo is None:
            raise AssertionError("finfo không được gọi trong trường hợp này")
        return finfo

    client._fetch = fake_dchart
    client._fetch_finfo = fake_finfo
    return client


# ---------- dchart (phút/giờ, chỉ số) ----------
def test_dchart_scales_stock_prices_and_keeps_volume():
    result = make_client(dchart=[dchart_ok()]).candles("VIC", "5", start=0, end=10)
    assert [c["close"] for c in result["candles"]] == [11000, 12000]
    assert [c["volume"] for c in result["candles"]] == [5, 6]
    # Giá phút/giờ luôn là giá điều chỉnh và không chuyển đổi được.
    assert result["adjusted"] is True and result["adjustable"] is False


def test_index_keeps_scale_and_never_touches_finfo():
    client = make_client(dchart=[dchart_ok()])
    result = client.candles("VN30", "D", start=0, end=10, is_index=True)
    assert [c["close"] for c in result["candles"]] == [11, 12]
    assert result["adjusted"] is False and result["adjustable"] is False
    assert client.finfo_calls == []


def test_dchart_rounds_float_noise():
    client = make_client(dchart=[dchart_ok(t=[1], o=[12.6], h=[12.6], l=[12.6], c=[12.6], v=[1])])
    assert client.candles("SHS", "5", 0, 10)["candles"][0]["close"] == 12600.0  # không phải 12600.000000000002


def test_dchart_drops_duplicates_and_null_bars_and_sorts():
    raw = dchart_ok(t=[3, 1, 1, 2], o=[1, 1, 1, None], h=[1, 1, 1, 1], l=[1, 1, 1, 1], c=[3, 1, 9, 1], v=[1, 1, 1, 1])
    candles = make_client(dchart=[raw]).candles("X", "5", 0, 10, is_index=True)["candles"]
    assert [c["time"] for c in candles] == [1, 3]  # nến thiếu giá (t=2) bị bỏ, trùng t=1 chỉ giữ một
    assert candles[0]["close"] == 9  # bản ghi sau ghi đè bản trước


def test_dchart_no_data_and_error_status():
    assert make_client(dchart=[{"s": "no_data"}]).candles("X", "5", 0, 10)["candles"] == []
    with pytest.raises(HistoryError):
        make_client(dchart=[{"s": "error"}]).candles("X", "5", 0, 10)


# ---------- finfo (khung Ngày của cổ phiếu) ----------
def test_daily_adjusted_uses_adjusted_prices_and_scales_volume():
    result = make_client(finfo=SAM_ROWS).candles("SAM", "D", start=0, end=10**10)
    first, second = result["candles"]
    assert result["adjusted"] is True and result["adjustable"] is True
    assert first["time"] == T_0102
    assert (first["open"], first["high"], first["low"], first["close"]) == (2882.0, 2998.0, 2882.0, 2959.0)
    # Khối lượng nhân theo hệ số close/adClose; khớp lệnh + thỏa thuận.
    assert first["volume"] == round(2968240.0 * (7.6 / 2.959))
    assert second["volume"] == round((3580690.0 + 1000.0) * (7.3 / 2.843))


def test_daily_raw_uses_original_prices_and_unscaled_volume():
    result = make_client(finfo=SAM_ROWS).candles("SAM", "D", start=0, end=10**10, adjusted=False)
    first, second = result["candles"]
    assert result["adjusted"] is False and result["adjustable"] is True
    assert (first["open"], first["high"], first["low"], first["close"]) == (7400.0, 7700.0, 7400.0, 7600.0)
    assert first["volume"] == 2968240
    assert second["volume"] == 3581690  # khớp lệnh 3.580.690 + thỏa thuận 1.000


def test_daily_skips_days_without_price_and_fills_missing_ohl():
    rows = [
        {"date": "2024-01-02", "close": 0, "adClose": 0, "nmVolume": 5},  # không có giá -> bỏ
        {"date": "2024-01-03", "open": None, "high": 0, "low": None, "close": 10.0, "adOpen": None,
         "adHigh": None, "adLow": None, "adClose": 10.0, "nmVolume": 1, "ptVolume": None},
    ]
    candles = make_client(finfo=rows).candles("X", "D", 0, 10**10)["candles"]
    assert len(candles) == 1
    assert candles[0]["open"] == candles[0]["high"] == candles[0]["low"] == 10000.0  # lấy giá đóng thay thế


def test_daily_falls_back_to_dchart_when_finfo_has_no_rows():
    client = make_client(dchart=[dchart_ok()], finfo=[])
    result = client.candles("E1VFVN30", "D", start=0, end=10**10, adjusted=False)
    assert result["adjustable"] is False and result["adjusted"] is True  # trả đúng loại giá thực tế
    assert [c["close"] for c in result["candles"]] == [11000, 12000]


def test_daily_adjusted_falls_back_to_dchart_when_finfo_fails_but_raw_raises():
    client = make_client(dchart=[dchart_ok()], finfo=HistoryError("finfo down"))
    assert client.candles("SAM", "D", 0, 10**10)["adjusted"] is True  # dchart vẫn có giá điều chỉnh
    with pytest.raises(HistoryError, match="finfo down"):
        make_client(finfo=HistoryError("finfo down")).candles("SAM", "D", 0, 10**10, adjusted=False)


def test_intraday_ignores_raw_request_and_does_not_use_finfo():
    client = make_client(dchart=[dchart_ok()])
    result = client.candles("SAM", "60", 0, 10, adjusted=False)
    assert result["adjusted"] is True and result["adjustable"] is False
    assert client.finfo_calls == []


def test_finfo_date_range_is_derived_from_unix_times():
    client = make_client(finfo=SAM_ROWS)
    client.candles("SAM", "D", start=T_0102, end=T_0102 + 86400 * 10)
    assert client.finfo_calls == [("SAM", "2013-01-02", "2013-01-12")]


def test_finfo_paging_merges_all_pages():
    pages = {
        1: {"data": [SAM_ROWS[0]], "totalPages": 2},
        2: {"data": [SAM_ROWS[1]], "totalPages": 2},
    }
    requested = []

    class FakeResp:
        def __init__(self, body): self.body = body
        def raise_for_status(self): pass
        def json(self): return self.body

    class FakeSession:
        headers = {}
        def get(self, url, params, timeout):
            requested.append(params["page"])
            return FakeResp(pages[params["page"]])

    client = HistoryClient()
    client._session = FakeSession()
    rows = client._fetch_finfo("SAM", "2013-01-01", "2013-01-31")
    assert requested == [1, 2] and [r["date"] for r in rows] == ["2013-01-02", "2013-01-03"]


# ---------- Chung ----------
def test_invalid_resolution_and_range():
    client = make_client()
    with pytest.raises(ValueError):
        client.candles("X", "W")
    with pytest.raises(ValueError):
        client.candles("X", "5", start=10, end=10)


def test_default_window_depends_on_resolution():
    client = make_client(dchart=[dchart_ok(), dchart_ok()])
    client.candles("X", "1")
    client.candles("X", "60")
    (_, _, s1, e1), (_, _, s2, e2) = client.dchart_calls
    assert round((e1 - s1) / 86400) == 5
    assert round((e2 - s2) / 86400) == 180  # xa hơn chỉ còn vài phiên lẻ chưa điều chỉnh giá


def test_results_are_cached_per_price_mode():
    client = make_client(finfo=SAM_ROWS)
    adj1 = client.candles("SAM", "D")
    adj2 = client.candles("SAM", "D")
    raw = client.candles("SAM", "D", adjusted=False)
    assert adj1 is adj2 and len(client.finfo_calls) == 2  # giá gốc và điều chỉnh không dùng chung cache
    assert raw["candles"][0]["close"] != adj1["candles"][0]["close"]


# ---------- Phái sinh (ảnh bản tin trang chủ) ----------
def test_futures_keep_index_points_and_contract_counts():
    """Bản ghi thật VNDirect phiên 25/12/2026: giá hợp đồng tương lai là điểm chỉ số, không nhân 1000; OI, KL theo hợp đồng."""
    asked = []

    def fake_get(url, params):
        asked.append((url.rsplit("/", 1)[1], params["q"]))
        if url.endswith("derivative_prices"):
            return {"data": [{"code": "41I1H1000", "deriCode": "VN30F1M", "date": "2026-12-25", "close": 1672.0, "change": 6.0,
                              "openInterest": 36888.0, "nmVolume": 231653.0, "nmValue": 38646819880000.0}], "totalPages": 1}
        return {"data": [{"code": "41I1H1000", "type": "FU", "tradingDate": "2026-12-25", "buyVol": 4241.0, "sellVol": 3063.0,
                          "netVol": 1178.0, "netVal": 1.972e11}], "totalPages": 1}

    client = HistoryClient()
    client._get_json = fake_get
    [row] = client.futures_prices("2026-11-10")
    assert row == {"code": "41I1H1000", "deri_code": "VN30F1M", "date": "2026-12-25", "close": 1672.0, "change": 6.0,
                   "open_interest": 36888, "volume": 231653, "value": 38646819880000.0}
    [flow] = client.futures_foreign("2026-11-10")
    assert flow == {"code": "41I1H1000", "date": "2026-12-25", "buy_volume": 4241, "sell_volume": 3063, "net_volume": 1178,
                    "net_value": 1.972e11}
    assert asked == [("derivative_prices", "type:FU~date:gte:2026-11-10"), ("foreigns", "type:FU~tradingDate:gte:2026-11-10")]


def test_foreign_by_floor_uses_the_whole_floor_when_the_stock_row_is_empty(monkeypatch):
    """HOSE 31/12/2026: dòng cổ phiếu mua bán đều 0, dòng VNINDEX có đủ. Phiên đủ số thì vẫn lấy dòng cổ phiếu."""
    def row(code, floor, day, buy, sell):
        return {"code": code, "floor": floor, "tradingDate": day, "buyVal": buy, "sellVal": sell, "netVal": buy - sell}

    client = HistoryClient()
    monkeypatch.setattr(client, "_get_json", lambda url, params: {"data": [
        row("STOCK_HOSE", "HOSE", "2026-12-31", 0.0, 0.0), row("VNINDEX", "HOSE", "2026-12-31", 1307.0, 992.0),
        row("VNINDEX", "HOSE", "2026-12-30", 1365.0, 1128.0), row("STOCK_HOSE", "HOSE", "2026-12-30", 1359.0, 1124.0)]})
    assert client.foreign_by_floor() == {("HOSE", "2026-12-31"): 315.0, ("HOSE", "2026-12-30"): 235.0}
