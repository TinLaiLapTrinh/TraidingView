"""Trang Nhóm ngành (/api/groups), đuôi nến của kho và bộ lọc giá cắt SMA, trên SQLite tạm (không gọi mạng)."""

import pytest

from app import create_app, db
from app.config import Config
from app.models import Candle, Fundamental, Symbol
from app.services import filters, store
from app.services.groups import GroupBoard

DAY = 86400
T0 = 1_700_006_400  # 00:00 UTC, như nến ngày trong kho
LAST = T0 + 29 * DAY  # phiên mới nhất của kho trong test


def _candles(sym, closes, end=LAST):
    """Nến ngày liên tiếp, nến cuối rơi vào `end`."""
    start = end - (len(closes) - 1) * DAY
    for i, c in enumerate(closes):
        db.session.add(Candle(symbol=sym, time=start + i * DAY, open=c, high=c, low=c, close=c, volume=1000 + i))


@pytest.fixture
def app(tmp_path):
    cfg = type("TestConfig", (Config,), {
        "DB_BACKEND": "sqlite",  # luôn SQLite tạm, bất kể .env đang chọn DB nào
        "SQLITE_PATH": str(tmp_path / "groups.db"),
        "VPS_ENABLED": False,
        "DNSE_API_KEY": "",
    })
    app = create_app(cfg)
    app.config["TESTING"] = True
    with app.app_context():
        db.create_all()
        for ticker, group, cap in [("HOSE:AAA", "Ngân hàng", 10e12), ("HOSE:BBB", "Ngân hàng", 20e12),
                                   ("HOSE:CCC", None, None), ("UPCOM:DDD", "Thép", 1e12)]:
            ex, sym = ticker.split(":")
            db.session.add(Symbol(ticker=ticker, symbol=sym, exchange=ex, type="stock", name=f"Công ty {sym}", group_name=group))
            db.session.add(Fundamental(ticker=ticker, market_cap=int(cap) if cap else None))
        db.session.add(Symbol(ticker="HOSE:OLD", symbol="OLD", exchange="HOSE", type="stock", name="Đã hủy",
                              group_name="Ngân hàng", active=False))
        _candles("AAA", [90_000.0] * 28 + [100_000.0, 110_000.0])
        _candles("BBB", [50_000.0, 49_000.0])
        _candles("DDD", [20_000.0, 21_000.0], end=LAST - 30 * DAY)  # ngừng giao dịch: nến cuối cũ hơn 14 ngày
        _candles("OLD", [1_000.0], end=LAST - 400 * DAY)
        db.session.commit()
        yield app


@pytest.fixture
def client(app):
    return app.test_client()


def test_candle_tails_reads_only_recent_rows_of_symbols_still_trading(app):
    with app.app_context():
        assert store.latest_times() == {"AAA": LAST, "BBB": LAST, "DDD": LAST - 30 * DAY, "OLD": LAST - 400 * DAY}
        session, rows = store.candle_tails(2, Candle.time, Candle.close)
    assert session == LAST
    assert [tuple(r) for r in rows] == [
        ("AAA", LAST - 2 * DAY, 90_000.0), ("AAA", LAST - DAY, 100_000.0), ("AAA", LAST, 110_000.0),
        ("BBB", LAST - DAY, 50_000.0), ("BBB", LAST, 49_000.0),
    ]


def test_candle_tails_of_an_empty_store(app):
    with app.app_context():
        Candle.query.delete()
        db.session.commit()
        assert store.candle_tails(14, Candle.close) == (None, [])


def test_groups_list_has_latest_close_and_change_per_member(client):
    body = client.get("/api/groups").get_json()
    assert body["session"] == LAST and body["total"] == 4  # mã đã hủy niêm yết không vào
    groups = {g["name"]: g for g in body["groups"]}
    assert [g["name"] for g in body["groups"]] == ["Ngân hàng", "Thép", "Khác"]  # theo thứ tự GROUPS, Khác cuối
    bank = groups["Ngân hàng"]
    assert bank["ticker"] == "NGANH:NGAN_HANG" and bank["count"] == 2
    bbb, aaa = bank["members"]  # vốn hóa giảm dần
    assert bbb["symbol"] == "BBB" and bbb["change_pct"] == -2.0 and bbb["market_cap"] == 20e12
    assert aaa == {"ticker": "HOSE:AAA", "symbol": "AAA", "exchange": "HOSE", "name": "Công ty AAA",
                   "close": 110_000.0, "change_pct": 10.0, "market_cap": 10e12, "time": LAST}
    ddd = groups["Thép"]["members"][0]
    assert ddd["close"] is None and ddd["change_pct"] is None and ddd["time"] is None  # không có nến trong 14 ngày
    other = groups["Khác"]
    assert other["ticker"] is None and other["members"][0]["symbol"] == "CCC"
    assert other["members"][0]["close"] is None and other["members"][0]["market_cap"] is None


def test_groups_list_comes_in_pages_with_every_group_in_the_index(client):
    first = client.get("/api/groups?limit=2").get_json()
    assert [g["name"] for g in first["groups"]] == ["Ngân hàng", "Thép"]
    assert first["offset"] == 0 and first["next"] == 2 and first["groups_total"] == 3
    assert first["index"] == [{"name": "Ngân hàng", "matched": 2}, {"name": "Thép", "matched": 1},
                              {"name": "Khác", "matched": 1}]
    last = client.get("/api/groups?offset=2&limit=2").get_json()
    assert [g["name"] for g in last["groups"]] == ["Khác"] and last["next"] is None
    assert client.get("/api/groups?offset=9").get_json()["groups"] == []
    assert len(client.get("/api/groups").get_json()["groups"]) == 3  # mặc định 6 nhóm một trang
    assert client.get("/api/groups?limit=0").get_json()["next"] == 1  # limit kẹp về 1
    assert client.get("/api/groups?offset=x").status_code == 400


def test_groups_list_filters_on_the_server_and_keeps_the_whole_group_change(client):
    body = client.get("/api/groups?q=aaa").get_json()
    assert body["matched"] == 1 and body["groups_total"] == 1 and body["total"] == 4
    bank = body["groups"][0]
    assert [m["symbol"] for m in bank["members"]] == ["AAA"]
    assert bank["count"] == 2 and bank["matched"] == 1
    assert bank["change_pct"] == 2.0  # cả nhóm: (20 nghìn tỷ × −2% + 10 nghìn tỷ × 10%) / 30 nghìn tỷ
    steel = client.get("/api/groups?q=THÉP").get_json()["groups"]  # khớp tên nhóm: giữ đủ mã
    assert [m["symbol"] for m in steel[0]["members"]] == ["DDD"] and steel[0]["change_pct"] is None
    assert client.get("/api/groups?q=công ty").get_json()["matched"] == 4  # khớp tên công ty
    none = client.get("/api/groups?q=zzz").get_json()
    assert none["groups"] == [] and none["index"] == [] and none["next"] is None and none["matched"] == 0


def test_groups_list_is_kept_until_the_ttl_runs_out(app, client):
    assert client.get("/api/groups").get_json()["groups"][0]["members"][1]["close"] == 110_000.0
    with app.app_context():
        db.session.get(Candle, ("AAA", LAST)).close = 120_000.0
        db.session.commit()
    assert client.get("/api/groups").get_json()["groups"][0]["members"][1]["close"] == 110_000.0  # còn trong cache
    app.extensions["groups"] = GroupBoard(ttl=0)
    aaa = client.get("/api/groups").get_json()["groups"][0]["members"][1]
    assert aaa["close"] == 120_000.0 and aaa["change_pct"] == 20.0


def test_price_cross_sma_reads_the_latest_session(app):
    with app.app_context():
        db.session.add(Symbol(ticker="HOSE:EEE", symbol="EEE", exchange="HOSE", type="stock", name="Công ty EEE"))
        _candles("EEE", [50_000.0] * 30 + [60_000.0], end=LAST)  # phiên cuối vượt SMA5 = 52.000
        db.session.commit()
        def cross(direction):
            spec = {"conditions": [{"id": "price_cross_ma", "params": {"kind": "SMA", "n": 5, "direction": direction, "within": 1}}]}
            return filters.run(spec, live=False)["items"]

        # AAA đã vượt SMA5 từ phiên trước nên không tính; BBB chưa đủ 6 phiên; DDD ngừng giao dịch.
        found = cross("up")
        assert [(it["ticker"], it["close"]) for it in found] == [("HOSE:EEE", 60_000.0)]
        assert found[0]["checks"][0]["text"] == "Giá cắt lên SMA5 (phiên cuối)"
        assert cross("down") == []
