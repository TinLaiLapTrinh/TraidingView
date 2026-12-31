"""Test trang Tín hiệu: điểm mua Ichimoku Trịnh Phát (chiến lược chính, thoát theo tài liệu), cắt lỗ giá vào − 4% làm tròn bước
giá, nhóm chỉ báo, bán 1/2 / chốt lời hoàn toàn / chấm dứt theo từng chiến lược, mục gia tăng nằm trên mục cũ, giữ 20 mục đã
đóng, lịch sử thay đổi, xem giá realtime giữa hai lần quét (DNSE giả), sửa ghi chú / mục tiêu, lịch quét, các route
/api/signals* và trang /tin-hieu. Bộ lọc được thay bằng bản giả (trừ một test chạy engine thật trên SQLite tạm). Không gọi mạng,
không đụng database thật, không ghi instance/signals.json thật."""

import base64
import json
import math
import os
from datetime import date, datetime, timedelta, timezone

import pytest

from app import create_app, db
from app.config import Config
from app.models import Candle, SignalEntry, SignalEvent, Symbol
from app.services import ichimoku_tp, os_notify, scan_lock, signals
from app.services.saved_filters import SavedFilters
from app.services.signals import (ADDON_SPEC, BUY_SPEC, MAX_ACTIVE, MAX_CLOSED, MAX_NEW_PER_SCAN, SignalBusy, SignalError,
                                  SignalService, stop_of)

VN = timezone(timedelta(hours=7))
FRI = datetime(2026, 12, 25, 10, 0, tzinfo=VN)  # trong phiên
SAT = datetime(2026, 12, 26, 10, 0, tzinfo=VN)  # ngày nghỉ
LEVELS = [{"price": 26000, "src": "BB trên"}, {"price": 28500, "src": "dao găm 65"}, {"price": 30000, "src": "VPVR POC"}]


def utc(dt):
    """Giờ VN -> UTC không múi (cách bảng signal_entries lưu)."""
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


@pytest.fixture
def app(tmp_path):
    cfg = type("TestConfig", (Config,), {
        "DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "signals.db"), "VPS_ENABLED": False, "DNSE_API_KEY": "",
    })
    app = create_app(cfg)
    app.config["TESTING"] = True
    app.extensions["signals"] = SignalService(str(tmp_path / "instance"))
    app.extensions["saved_filters"] = SavedFilters(str(tmp_path / "instance"))  # không đọc instance/saved_filters.json thật
    with app.app_context():
        db.create_all()
        db.session.add(Symbol(ticker="HOSE:AAA", symbol="AAA", exchange="HOSE", type="stock", name="Công ty AAA"))
        db.session.commit()
        yield app


@pytest.fixture
def svc(app):
    return app.extensions["signals"]


def plan(atr=1000, levels=LEVELS):
    return {"atr": atr, "levels": levels}


def hit(sid, close):
    """Chi tiết một chiến lược đạt như ichimoku_tp trả (mốc tính theo giá đóng cửa cho dễ đọc)."""
    if sid == "dagger":
        return {"id": sid, "support": close * 0.96, "support_src": "dao găm 65 phẳng", "drop": 6.2, "stop": close * 0.96 * 0.96,
                "touch_ago": 0, "confirm": []}
    if sid == "weak":
        return {"id": sid, "support": close * 0.96, "support_src": "mây dày", "swords_gap": 2.4, "stop": close * 0.96 * 0.96,
                "touch_ago": 2, "confirm": ["macd"]}
    if sid in ("swords", "breakout"):
        out = {"id": "swords", "peak": close * 0.99, "peak_ago": 9, "base_low": close * 0.92, "stop": close * 0.92}
        return {**out, "id": "breakout", "strong": True} if sid == "breakout" else out
    return {"id": "cloud", "ago": 0, "stop": close * 0.97}


def snap(close=25000, hits=("cloud",), trend="tăng", **over):
    """Số liệu ichimoku_tp.snapshot giả: mục tiêu dao găm 65 ở 1,14 × giá (28.500 với giá 25.000)."""
    out = {"hits": {s: hit(s, close) for s in hits}, "clear": True, "blocker": None,
           "trend": {"trend": trend, "trend_gap": 1.0, "state": "tăng", "power": "vừa", "swords_gap": 0.5},
           "target": close * 1.14, "target_src": "dao găm 65", "atr": 1000, "kijun": close * 0.98, "chikou_cloud": close * 0.97,
           "close": close}
    return {**out, **over}


def buy_item(ticker, close, hits=("cloud",), liquidity=5.0, support=None, resistance=None, ichi=None):
    """Mã đạt điểm mua: kiểm tra 1 là tiêu chí ichimoku_tp (giá trị = số chiến lược đạt), kiểm tra 2 là thanh khoản."""
    checks = [{"ok": True, "value": len(hits), "text": "x"}, {"ok": True, "value": liquidity, "text": "GTGD"}]
    return {"ticker": ticker, "symbol": ticker.partition(":")[2], "close": close, "support": support, "resistance": resistance,
            "score": 2, "liquidity": liquidity, "checks": checks,
            "extra": {**plan(), "ichi": ichi or snap(close, hits)}}


def add_item(ticker, close, ratio=4.5, change=5.2, atr=1000):
    checks = [{"ok": True, "value": ratio, "text": "KL"}, {"ok": True, "value": change, "text": "nến"}, {"ok": True, "value": 5, "text": "GTGD"}]
    return {"ticker": ticker, "symbol": ticker.partition(":")[2], "close": close, "support": close - 2000,
            "resistance": close + 1000, "score": 3, "liquidity": 5.0, "checks": checks, "extra": plan(atr)}


def tracked(close, extra=None):
    return {"close": close, "passed": False, "checks": [], "in_scope": True, "extra": extra}


def fake_run(monkeypatch, buys=(), tracks=None, adds=(), groups=None):
    """Thay filters.run: trả điểm mua, mục gia tăng, nhóm chỉ báo tùy spec. groups: {preset: [ticker]}."""
    calls = []

    def run(spec, live="auto", now=None, live_max_age=None, track=(), only=None, extra=None):
        calls.append({"spec": spec, "track": set(track), "only": set(only) if only is not None else None, "live": live})
        base = {"tracked": {}, "scanned": 10, "store_time": 1766534400, "live": {"used": False}, "warnings": [], "elapsed_ms": 1}
        if spec is BUY_SPEC:
            return {**base, "items": list(buys), "count": len(buys), "tracked": tracks or {}}
        if spec is ADDON_SPEC:
            items = [it for it in adds if it["symbol"] in (only or set())]
            return {**base, "items": items, "count": len(items)}
        picked = [t for t in (groups or {}).get(spec.get("preset"), []) if t.partition(":")[2] in (only or set())]
        items = [{"ticker": t, "symbol": t.partition(":")[2]} for t in picked]
        return {**base, "items": items, "count": len(items)}

    monkeypatch.setattr(signals.filters, "run", run)
    return calls


def add_entry(ticker, status="active", price=100.0, at=None, removed_at=None, note="vào", kind="buy", stop=None, target=None,
              atr=None, target_manual=False, strategy=None, target_src=None):
    row = SignalEntry(ticker=ticker, kind=kind, status=status, price=price, last_price=price, note=note, stop=stop, target=target,
                      target_auto=target, atr=atr, target_manual=target_manual, strategy=strategy, target_src=target_src,
                      signaled_at=at or datetime(2026, 12, 20, 3, 0), removed_at=removed_at)
    db.session.add(row)
    db.session.commit()
    return row.id


def by_ticker(svc):
    """{ticker: mục mới nhất} (đủ cho các test mỗi mã một mục)."""
    out = {}
    for e in svc.entries():
        out.setdefault(e["ticker"], e)
    return out


# ---------- Quét ----------
def test_scan_adds_ichimoku_buy_with_strategy_stop_target_and_groups(svc, monkeypatch):
    calls = fake_run(monkeypatch, [buy_item("HNX:BBB", 12000, hits=("cloud", "swords"), liquidity=50),
                                   buy_item("HOSE:AAA", 25000, hits=("dagger",), support=23500, resistance=27000,
                                            ichi=snap(25000, ("dagger",), trend="giảm"))],
                     groups={"group_trade": ["HOSE:AAA"], "group_market": ["HOSE:AAA"], "group_mood": []})
    summary = svc.scan("thử", now=SAT)
    # AAA có 2 nhóm đồng thuận nên xếp trước BBB dù BBB thanh khoản lớn hơn và đạt 2 chiến lược
    assert [(a["ticker"], a["strategy"]) for a in summary["added"]] == [("HOSE:AAA", "dagger"), ("HNX:BBB", "swords")]
    assert summary["closed"] == [] and "blocked" not in summary
    assert calls[0]["spec"] is BUY_SPEC and calls[0]["live"] == "auto" and calls[0]["track"] == set()
    assert BUY_SPEC["conditions"][0] == {"id": "ichimoku_tp", "params": {"strategy": "any", "gate": "yes"}}
    assert calls[1]["spec"] is signals.DRY_SPEC and calls[1]["only"] is None  # nguồn điểm mua thứ hai, lọc toàn thị trường
    assert [c["spec"]["preset"] for c in calls[2:]] == [p for p, _ in signals.GROUP_PRESETS + signals.TESTED_PRESETS]
    assert all(c["only"] == {"AAA", "BBB"} for c in calls[2:])
    e = by_ticker(svc)["HOSE:AAA"]
    assert (e["kind"], e["status"], e["price"], e["support"], e["resistance"]) == ("buy", "active", 25000, 23500, 27000)
    assert (e["strategy"], e["strategy_name"], e["atr"]) == ("dagger", "Mua tại dao găm", 1000)
    # Cắt lỗ quanh 4% giá vốn (mọi chiến lược); mục tiêu = dao găm gần nhất phía trên
    assert e["stop"] == 24000 and (e["target"], e["target_src"], e["target_manual"]) == (28500, "dao găm 65", False)
    assert e["note"] == "Mua tại dao găm (dao găm 65 phẳng 24.000, rơi 6,2 ATR) · Xu hướng giảm · Chikou thoáng · Nhóm 1, Nhóm 6"
    assert e["name"] == "Công ty AAA" and e["signaled_at"] == "2026-12-26T03:00:00Z"
    assert e["exit_rule"] == "Cắt lỗ giá vốn − 4%; chạm mục tiêu bán 1/2, sau đó giá cắt xuống Kijun thì bán hết"
    # Dữ liệu đã báo giữ trong lịch sử (mục tiêu, cắt lỗ, ghi chú về sau có thể đổi)
    assert e["history"] == [{"at": "2026-12-26T03:00:00Z", "kind": "buy", "text":
        "Báo mua Mua tại dao găm: giá vào 25.000, cắt lỗ 24.000 (giá vốn − 4%), mục tiêu 28.500 (dao găm 65), hỗ trợ 23.500, "
        "kháng cự 27.000 — Mua tại dao găm (dao găm 65 phẳng 24.000, rơi 6,2 ATR) · Xu hướng giảm · Chikou thoáng · Nhóm 1, Nhóm 6"}]
    b = by_ticker(svc)["HNX:BBB"]
    # Đạt hai chiến lược: thoát theo chiến lược đứng trước trong PRIMARY (song kiếm); HNX bước giá 100: 11.520 -> 11.500
    assert (b["strategy"], b["strategy_name"], b["stop"]) == ("swords", "Song kiếm hợp bích", 11500)
    assert b["note"] == "Song kiếm hợp bích, Vượt mây · Xu hướng tăng · Chikou thoáng"
    st = svc.state()
    assert st["last_scan_ts"] == SAT.timestamp() and st["store_time"] == 1766534400 and st["error"] is None
    assert st["last"]["reason"] == "thử"


def test_new_buys_sorted_by_groups_then_strategies_then_liquidity(svc, monkeypatch):
    fake_run(monkeypatch, [buy_item("HOSE:DDD", 1000, liquidity=100), buy_item("HOSE:CCC", 1000, ("cloud", "dagger"), liquidity=1),
                           buy_item("HOSE:BBB", 1000, ("cloud", "dagger"), liquidity=50), buy_item("HOSE:AAA", 1000, liquidity=2)],
             groups={"group_west": ["HOSE:AAA"]})
    assert [a["ticker"] for a in svc.scan(now=SAT)["added"]] == ["HOSE:AAA", "HOSE:BBB", "HOSE:CCC", "HOSE:DDD"]


def test_buys_matching_tested_filters_come_first(svc, monkeypatch):
    fake_run(monkeypatch, [buy_item("HOSE:AAA", 1000, liquidity=100), buy_item("HOSE:BBB", 1000, liquidity=1),
                           buy_item("HOSE:CCC", 1000, liquidity=2)],
             groups={"group_west": ["HOSE:AAA"], "bt_leader": ["HOSE:BBB", "HOSE:CCC"], "bt_money": ["HOSE:BBB"]})
    added = svc.scan(now=SAT)["added"]
    assert [a["ticker"] for a in added] == ["HOSE:BBB", "HOSE:CCC", "HOSE:AAA"]
    assert added[0]["note"].endswith("Đã backtest: Sát đỉnh, Tiền vào") and "Đã backtest" not in added[2]["note"]


def test_dry_base_is_second_source_and_exits_below_ma20(svc, monkeypatch):
    """Nền khô: thêm mã Ichimoku không báo, không thêm hai lần mã cả hai cùng báo; giá dưới MA20 thì bán hết."""
    fake_run(monkeypatch, [buy_item("HOSE:AAA", 25000)])
    base, dry = signals.filters.run, [buy_item("HOSE:AAA", 25000), {**buy_item("HOSE:BBB", 30000), "extra": {**plan(), "ichi": snap(30000, ())}}]

    def run(spec, **kw):
        out = base(spec, **kw)
        return {**out, "items": dry, "count": 2} if spec is signals.DRY_SPEC else out

    monkeypatch.setattr(signals.filters, "run", run)
    summary = svc.scan(now=SAT)
    assert sorted((a["ticker"], a["strategy"]) for a in summary["added"]) == [("HOSE:AAA", "cloud"), ("HOSE:BBB", "dry_base")]
    assert summary["matched"] == 2
    e = by_ticker(svc)["HOSE:BBB"]
    assert (e["strategy_name"], e["stop"]) == ("Nền khô gần đỉnh", 28800) and "MA20" in e["exit_rule"]
    row = signals.db.session.get(SignalEntry, e["id"])
    assert svc._exit(row, 30500, {"ma20": 30000}) == (None, None)
    assert svc._exit(row, 29900, {"ma20": 30000}) == ("removed", "Giá xuống dưới MA20 30.000, giá 29.900")
    assert svc._exit(row, 30500, {"ma20": 30600})[0] == "target"  # còn lời: chốt lời hoàn toàn
    assert svc._exit(row, 29900, None) == (None, None)  # xem giá realtime không có MA20: chỉ xét cắt lỗ, mục tiêu


def test_buy_note_details():
    weak = snap(25000, ("weak", "breakout"), trend="không rõ")
    assert signals.buy_note(weak, ["Nhóm 2"]) == (
        "Breakout mạnh, Cường độ yếu (mây dày 24.000, MACD cắt lên Signal) · Xu hướng không rõ · Chikou thoáng · Nhóm 2")
    assert signals.buy_note(None, ["Nhóm 1"]) == "Nhóm 1"


def ichi_extra(close, **over):
    """extra của mã đang theo dõi: snapshot ở giá hiện tại (không đạt chiến lược nào), Kijun, đỉnh mây ở vị trí Chikou."""
    return {**plan(), "ichi": snap(close, (), **over)}


def user_run(monkeypatch, calls, keep=(), error=None):
    """Thêm vào filters.run giả: spec của bộ lọc đã lưu (tên "1. ...") trả các mã trong keep, hoặc ValueError(error)."""
    base = signals.filters.run

    def run(spec, **kw):
        if not str(spec.get("name", "")).startswith("1. "):
            return base(spec, **kw)
        calls.append({"user": spec, "only": set(kw["only"])})
        if error:
            raise ValueError(error)
        items = [{"ticker": t, "symbol": t.partition(":")[2]} for t in keep]
        return {"items": items, "count": len(items), "tracked": {}, "warnings": ["Thiếu số khối ngoại"], "scanned": len(kw["only"])}

    monkeypatch.setattr(signals.filters, "run", run)


def test_scan_without_chosen_saved_filter_keeps_all_buys(app, svc, monkeypatch):
    app.extensions["saved_filters"].create({"conditions": [{"id": "value_avg", "params": {"n": 20, "min": 5}}]}, "Thanh khoản")
    calls = fake_run(monkeypatch, [buy_item("HNX:BBB", 12000), buy_item("HOSE:AAA", 25000)])
    summary = svc.scan("thử", now=SAT)  # đã lưu bộ lọc nhưng chưa chọn cho trang Tín hiệu
    assert {a["ticker"] for a in summary["added"]} == {"HOSE:AAA", "HNX:BBB"}
    assert summary["filter"] is None and not any(str(c["spec"].get("name", "")).startswith("1. ") for c in calls)


def test_scan_applies_saved_filter_chosen_for_signals(app, svc, monkeypatch):
    saved = app.extensions["saved_filters"]
    item = saved.create({"conditions": [{"id": "value_avg", "params": {"n": 20, "min": 5}}]}, "Thanh khoản")
    saved.set_uses({"signals": item["id"]})
    calls = fake_run(monkeypatch, [buy_item("HNX:BBB", 12000), buy_item("HOSE:AAA", 25000), buy_item("HOSE:CCC", 9000)])
    add_entry("HOSE:CCC")  # đang theo dõi: không xét lại là điểm mua mới, không đưa vào bộ lọc của người dùng
    user_run(monkeypatch, calls, keep=["HOSE:AAA"])
    summary = svc.scan("thử", now=SAT)
    assert [a["ticker"] for a in summary["added"]] == ["HOSE:AAA"]
    assert summary["filter"] == {"name": "1. Thanh khoản", "kept": 1, "of": 2}
    user = [c for c in calls if "user" in c]
    assert len(user) == 1 and user[0]["only"] == {"AAA", "BBB"}
    assert [(c["id"], c["params"]) for c in user[0]["user"]["conditions"]] == [("value_avg", {"n": 20, "min": 5})]
    assert "Thiếu số khối ngoại" in summary["warnings"]


def test_scan_broken_saved_filter_adds_no_new_buys(app, svc, monkeypatch):
    saved = app.extensions["saved_filters"]
    saved.set_uses({"signals": saved.create({"conditions": [{"id": "value_avg", "params": {}}]}, "Hỏng")["id"]})
    calls = fake_run(monkeypatch, [buy_item("HOSE:AAA", 25000)])
    user_run(monkeypatch, calls, error="Không có tiêu chí xyz")
    summary = svc.scan("thử", now=SAT)
    assert summary["added"] == [] and summary["filter"]["error"] == "Không có tiêu chí xyz"
    assert any("1. Hỏng không chạy được" in w for w in summary["warnings"])


def test_scan_exits_by_strategy(svc, monkeypatch):
    add_entry("HOSE:AAA", price=25000, stop=23040, target=28500, strategy="dagger", note="Mua tại dao găm")
    add_entry("HOSE:BBB", price=25000, stop=24000, target=28500, strategy="cloud")
    add_entry("HOSE:CCC", price=20000, stop=19000, target=28500, strategy="cloud")
    add_entry("HOSE:DDD", price=25000, stop=23000, target=28500, strategy="swords")
    add_entry("HOSE:EEE", price=20000, stop=18400, target=28500, strategy="breakout")
    add_entry("HOSE:FFF", price=25000, stop=23040, target=27000, strategy="weak", target_manual=True)
    add_entry("HOSE:GGG", price=25000, stop=23040, target=27000, strategy="dagger", target_src="dao găm 129")
    add_entry("HOSE:HHH", price=25000, stop=23000, target=28500)  # mục cũ / gia tăng: cắt lỗ giá vào − 2 ATR
    add_entry("HOSE:III", price=25000, stop=23000, target=28500, strategy="dagger")  # không còn trong kho: giữ nguyên
    add_entry("HOSE:JJJ", price=25000, stop=23000, target=27000, target_src="VPVR POC")  # mục gia tăng: bán hết ở mục tiêu
    calls = fake_run(monkeypatch, tracks={
        "JJJ": tracked(27200, ichi_extra(27200)),
        "AAA": tracked(23000, ichi_extra(23000)),
        "BBB": tracked(24400, ichi_extra(24400, chikou_cloud=24500)),
        "CCC": tracked(21000, ichi_extra(21000, chikou_cloud=20500)),
        "DDD": tracked(24400, ichi_extra(24400, kijun=24500)),
        "EEE": tracked(24400, ichi_extra(24400, kijun=24500)),
        "FFF": tracked(27100, ichi_extra(27100)),
        "GGG": tracked(27000, ichi_extra(27000)),
        "HHH": tracked(23000, ichi_extra(23000)),
    })
    summary = svc.scan(now=FRI)
    assert calls[0]["track"] == {"AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH", "III", "JJJ"}
    got = by_ticker(svc)
    note = {t[5:]: (e["status"], e["note"]) for t, e in got.items()}
    # cắt lỗ cũ (dưới dao găm 4%) đổi về giá vào − 4%, chạm là chấm dứt; ghi chú cũ giữ phía sau lý do đóng
    assert note["AAA"] == ("removed", "Chạm cắt lỗ 24.000 (giá vốn − 4%), giá 23.000 · Mua tại dao găm")
    assert got["HOSE:AAA"]["change"] == -8.0 and got["HOSE:AAA"]["removed_at"] == "2026-12-25T03:00:00Z"
    assert [(h["kind"], h["text"]) for h in got["HOSE:AAA"]["history"]] == [
        ("stop", "Cắt lỗ 23.040 → 24.000 (giá vốn − 4%)"),
        ("close", "Chấm dứt: Chạm cắt lỗ 24.000 (giá vốn − 4%), giá 23.000")]
    # vượt mây: Chikou chui lại vào mây; cắt lỗ là giá vào − 4%, không đổi theo mây
    assert note["BBB"] == ("removed", "Chikou chui mây (đỉnh mây ở vị trí Chikou 24.500), giá 24.400 · vào")
    assert note["CCC"][0] == "active" and got["HOSE:CCC"]["stop"] == 19200 and got["HOSE:CCC"]["change"] == 5.0
    # song kiếm, breakout: giá cắt xuống Kijun; còn lời thì là đạt mục tiêu
    assert note["DDD"] == ("removed", "Giá cắt xuống Kijun 24.500, giá 24.400 · vào")
    assert note["EEE"] == ("target", "Giá cắt xuống Kijun 24.500, giá 24.400 · vào")
    # điểm mua Ichimoku chạm mục tiêu: bán 1/2 ở mục tiêu, mục vẫn theo dõi; % tính trên giá bình quân hai nửa
    assert note["FFF"] == ("active", "Bán 1/2 ở mục tiêu 27.000 (tự chỉnh), giá 27.100 · vào")
    assert got["HOSE:FFF"]["half_price"] == 27000 and got["HOSE:FFF"]["half_at"] == "2026-12-25T03:00:00Z"
    assert got["HOSE:FFF"]["change"] == 8.2  # (27.000 + 27.100) / 2 so với 25.000
    assert note["GGG"] == ("active", "Bán 1/2 ở mục tiêu 27.000 (dao găm 129), giá 27.000 · vào")
    assert [(p["ticker"][5:], p["change"]) for p in summary["partial"]] == [("FFF", 8.0), ("GGG", 8.0)]
    assert note["HHH"] == ("removed", "Chạm cắt lỗ 24.000 (giá vốn − 4%), giá 23.000 · vào")
    # không còn trong kho: giữ nguyên, kể cả cắt lỗ cũ (đổi ở lần có giá)
    assert note["III"] == ("active", "vào") and got["HOSE:III"]["last_price"] == 25000 and got["HOSE:III"]["stop"] == 23000
    assert note["JJJ"] == ("target", "Chốt lời hoàn toàn ở mục tiêu 27.000 (VPVR POC), giá 27.200 · vào")
    assert got["HOSE:JJJ"]["half_price"] is None
    assert got["HOSE:FFF"]["history"][-1] == {"at": "2026-12-25T03:00:00Z", "kind": "half",
                                              "text": "Bán 1/2 ở mục tiêu 27.000 (tự chỉnh), giá 27.100"}
    assert [c["ticker"][5:] for c in summary["closed"]] == ["AAA", "BBB", "DDD", "EEE", "HHH", "JJJ"]
    assert summary["updated"] == 9
    assert [e["status"] for e in svc.entries()][:2] == ["active", "active"]  # mục đang theo dõi lên trước


def test_rest_after_half_sale_closes_on_weakness(svc, monkeypatch):
    half = {"half_price": 27000.0}
    ids = {t: add_entry(f"HOSE:{t}", price=25000, stop=s, target=27000, strategy=sid)
           for t, s, sid in (("AAA", 24000, "cloud"), ("BBB", 23040, "dagger"), ("CCC", 23040, "dagger"), ("DDD", 23040, "weak"),
                             ("EEE", 23000, "swords"))}
    for t in ("AAA", "BBB", "DDD", "EEE"):
        row = db.session.get(SignalEntry, ids[t])
        row.half_price, row.half_at = half["half_price"], datetime(2026, 12, 24, 3, 0)
    db.session.commit()
    fake_run(monkeypatch, tracks={
        "AAA": tracked(25800, ichi_extra(25800, chikou_cloud=26000)),  # vượt mây: Chikou chui mây
        "BBB": tracked(25500, ichi_extra(25500, kijun=25600)),  # dao găm đã bán 1/2: cắt xuống Kijun là yếu
        "CCC": tracked(25500, ichi_extra(25500, kijun=25600)),  # dao găm chưa bán 1/2: chưa xét Kijun
        "DDD": tracked(23000, ichi_extra(23000, kijun=25600)),  # cường độ yếu đã bán 1/2 rồi thủng cắt lỗ: cả mục hòa vốn
    })
    summary = svc.scan(now=FRI)
    got = by_ticker(svc)
    assert (got["HOSE:AAA"]["status"], got["HOSE:AAA"]["change"]) == ("target", 5.6)  # (27.000 + 25.800) / 2 so với 25.000
    assert got["HOSE:AAA"]["note"].startswith("Chikou chui mây")
    assert (got["HOSE:BBB"]["status"], got["HOSE:BBB"]["change"]) == ("target", 5.0)
    assert got["HOSE:BBB"]["note"].startswith("Giá cắt xuống Kijun 25.600")
    assert got["HOSE:CCC"]["status"] == "active"
    assert (got["HOSE:DDD"]["status"], got["HOSE:DDD"]["change"]) == ("removed", 0.0)  # (27.000 + 23.000) / 2 = giá vào
    assert {c["ticker"][5:]: c["change"] for c in summary["closed"]} == {"AAA": 5.6, "BBB": 5.0, "DDD": 0.0}
    assert summary["partial"] == []
    with pytest.raises(ValueError, match="đã bán 1/2"):  # EEE không còn trong kho: vẫn theo dõi, đã bán 1/2
        svc.set_target(ids["EEE"], 30000)


def test_old_rows_get_atr_stop_and_target_once(svc, monkeypatch):
    add_entry("HOSE:AAA", price=25000)  # mục trước 26/12/2026: chưa có ATR, chưa có chiến lược
    fake_run(monkeypatch, tracks={"AAA": tracked(25500, plan(1000))})
    svc.scan(now=SAT)
    e = by_ticker(svc)["HOSE:AAA"]
    # cắt lỗ giá vào − 4%; mục tiêu là cản đầu tiên cách ≥ 1,5 × 2 ATR (28.000): dao găm 65 28.500, bỏ BB trên 26.000
    assert (e["stop"], e["target"], e["target_src"], e["status"]) == (24000, 28500, "dao găm 65", "active")
    assert e["strategy"] is None and e["strategy_name"] is None and e["exit_rule"] == "Cắt lỗ giá vốn − 4%; chạm mục tiêu bán hết"
    assert [h["text"] for h in e["history"]] == ["Mục tiêu tự tính 28.500 (dao găm 65)", "Cắt lỗ 24.000 (giá vốn − 4%)"]
    fake_run(monkeypatch, tracks={"AAA": tracked(25500, plan(5000))})
    svc.scan(now=SAT)
    e = by_ticker(svc)["HOSE:AAA"]
    assert (e["stop"], e["target"], len(e["history"])) == (24000, 28500, 2)  # tính một lần: không tính lại theo ATR mới


def test_addon_creates_new_row_above_old(svc, monkeypatch):
    add_entry("HOSE:AAA", price=20000, stop=18000, target=26000, at=datetime(2026, 12, 20, 3))
    add_entry("HOSE:BBB", price=10000, stop=9500, target=13000, at=datetime(2026, 12, 21, 3))
    add_entry("HOSE:CCC", price=10000, stop=9500, target=13000, at=datetime(2026, 12, 19, 3))
    calls = fake_run(monkeypatch, tracks={"AAA": tracked(22000), "BBB": tracked(9400), "CCC": tracked(10500)},
                     adds=[add_item("HOSE:AAA", 22000), add_item("HOSE:BBB", 9400)], groups={"group_west": ["HOSE:AAA"]})
    summary = svc.scan(now=SAT)
    add_call = next(c for c in calls if c["spec"] is ADDON_SPEC)
    assert add_call["only"] == {"AAA", "CCC"}  # BBB vừa chạm cắt lỗ: không xét gia tăng
    assert [(a["ticker"], a["kind"]) for a in summary["added"]] == [("HOSE:AAA", "add")]
    rows = svc.entries()
    assert [(e["ticker"], e["kind"]) for e in rows if e["status"] == "active"] == [
        ("HOSE:AAA", "add"), ("HOSE:AAA", "buy"), ("HOSE:CCC", "buy")]  # mục gia tăng nằm ngay trên mục cũ cùng mã
    new = rows[0]
    # giá vào, cắt lỗ (giá vào − 4%: 21.120 -> bước giá 50: 21.100), mục tiêu mới (cản đầu tiên cách ≥ 3 ATR: 26.000)
    assert (new["price"], new["stop"], new["target"]) == (22000, 21100, 26000)
    assert new["note"] == "Gia tăng: KL 4,5× TB20, +5,2% · Nhóm 5"
    assert new["history"][0]["kind"] == "add" and new["history"][0]["text"].startswith(
        "Báo gia tăng: giá vào 22.000, cắt lỗ 21.100 (giá vốn − 4%), mục tiêu 26.000 (BB trên)")
    assert rows[1]["price"] == 20000 and rows[1]["stop"] == 19200  # mục cũ giữ giá vào, cắt lỗ theo giá vào của nó
    fake_run(monkeypatch, tracks={"AAA": tracked(22500)}, adds=[add_item("HOSE:AAA", 22500)])
    assert svc.scan(now=SAT)["added"] == []  # đã có mục mới hôm nay: không báo thêm trong ngày


def test_closed_today_and_open_symbols_not_readded(svc, monkeypatch):
    add_entry("HOSE:AAA", status="removed", removed_at=utc(SAT.replace(hour=8)), note="Chạm cắt lỗ")
    add_entry("HOSE:BBB", status="target", removed_at=utc(FRI.replace(hour=14)), note="Đạt mục tiêu")
    add_entry("HOSE:CCC", price=100, stop=90, target=130)
    fake_run(monkeypatch, [buy_item("HOSE:AAA", 110), buy_item("HOSE:BBB", 120), buy_item("HOSE:CCC", 101)],
             tracks={"CCC": tracked(101)})
    summary = svc.scan(now=SAT)
    assert [a["ticker"] for a in summary["added"]] == ["HOSE:BBB"]
    got = [e for e in svc.entries() if e["ticker"] == "HOSE:BBB"]
    assert [(e["status"], e["price"]) for e in got] == [("active", 120), ("target", 100)]  # mục cũ còn trong danh sách đã đóng


def test_new_per_scan_max_active_and_max_closed(svc, monkeypatch):
    for i in range(MAX_CLOSED + 5):  # mục đã đóng, cũ dần
        add_entry(f"HOSE:R{i:02d}", status="removed", removed_at=datetime(2026, 12, 25, 3) - timedelta(hours=i))
    fake_run(monkeypatch, [buy_item(f"HOSE:N{i}", 1000 + i, liquidity=10 - i) for i in range(7)])
    summary = svc.scan(now=SAT)
    assert [a["ticker"] for a in summary["added"]] == [f"HOSE:N{i}" for i in range(MAX_NEW_PER_SCAN)]
    rows = svc.entries()
    closed = [e["ticker"] for e in rows if e["status"] != "active"]
    assert len(closed) == MAX_CLOSED and closed[0] == "HOSE:R00" and "HOSE:R20" not in closed  # xóa mục đóng cũ nhất
    assert db.session.query(SignalEntry).filter(SignalEntry.status != "active").count() == MAX_CLOSED

    for i in range(MAX_ACTIVE - MAX_NEW_PER_SCAN - 2):
        add_entry(f"HOSE:A{i:02d}", price=100, stop=1, target=1e6)
    fake_run(monkeypatch, [buy_item(f"HOSE:M{i}", 2000 + i) for i in range(5)])
    summary = svc.scan(now=SAT)
    assert len(summary["added"]) == 2 and any("tối đa 30" in w for w in summary["warnings"])


def test_scan_busy_and_old_config_dropped(svc, monkeypatch):
    os.makedirs(os.path.dirname(svc.path), exist_ok=True)
    with open(svc.path, "w", encoding="utf-8") as f:  # file trước 26/12/2026: còn chu kỳ, tự quét, bật thông báo
        json.dump({"config": {"interval": 30, "enabled": False, "notify_os": False}}, f)
    fake_run(monkeypatch)
    svc.scan(now=SAT)
    with open(svc.path, encoding="utf-8") as f:
        assert "config" not in json.load(f)  # luôn tự động: bỏ cấu hình cũ
    svc._scan_lock.acquire()
    try:
        with pytest.raises(SignalBusy, match="Đang quét"):
            svc.scan(now=SAT)
    finally:
        svc._scan_lock.release()


def test_scan_error_is_saved_in_state(svc, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("hỏng")

    monkeypatch.setattr(signals.filters, "run", boom)
    with pytest.raises(RuntimeError):
        svc.scan(now=SAT)
    assert svc.state()["error"] == "RuntimeError: hỏng"


# ---------- Sửa ghi chú, mục tiêu ----------
def test_set_note_and_target(svc):
    i = add_entry("HOSE:AAA", price=25000, stop=23000, target=28500)
    svc.set_note(i, "  Chờ test lại\nnền 24  ")
    assert by_ticker(svc)["HOSE:AAA"]["note"] == "Chờ test lại nền 24"
    svc.set_target(i, 31500)
    e = by_ticker(svc)["HOSE:AAA"]
    assert (e["target"], e["target_auto"], e["target_manual"]) == (31500, 28500, True)
    svc.set_target(i, None)
    e = by_ticker(svc)["HOSE:AAA"]
    assert (e["target"], e["target_manual"]) == (28500, False)  # xóa số tự sửa: trả về mục tiêu tự tính
    svc.set_note(i, "Chờ test lại nền 24")  # không đổi: không ghi lịch sử
    assert [(h["kind"], h["text"]) for h in e["history"]] == [
        ("note", "Sửa ghi chú: Chờ test lại nền 24"), ("target", "Sửa tay mục tiêu 28.500 → 31.500"),
        ("target", "Trả về mục tiêu tự tính 28.500")]
    for bad, msg in [(31.5, "trên giá cắt lỗ"), ("x", "phải là số"), (-1, "lớn hơn 0"), (float("inf"), "lớn hơn 0")]:
        with pytest.raises(ValueError, match=msg):
            svc.set_target(i, bad)
    closed = add_entry("HOSE:BBB", status="target", removed_at=datetime(2026, 12, 24, 3))
    with pytest.raises(ValueError, match="đang theo dõi"):
        svc.set_target(closed, 1000)
    with pytest.raises(ValueError, match="không có"):
        svc.set_note(999, "a")


# ---------- Lịch quét ----------
def test_due_and_next_scan(svc, app):
    t0 = int(datetime(2026, 12, 24, tzinfo=timezone.utc).timestamp())
    db.session.add(Candle(symbol="AAA", time=t0, open=1, high=1, low=1, close=1, volume=1))
    db.session.commit()
    assert svc.due(FRI) == "định kỳ trong phiên"
    assert svc.next_scan(FRI) == "10:00"
    svc._save_state(last_scan_ts=(FRI - timedelta(minutes=5)).timestamp(), store_time=t0)
    assert svc.due(FRI) is None and svc.next_scan(FRI) == "10:10"
    assert svc.due(FRI + timedelta(minutes=10)) == "định kỳ trong phiên"
    assert svc.due(SAT) is None and svc.next_scan(SAT) is None
    db.session.add(Candle(symbol="AAA", time=t0 + 86400, open=1, high=1, low=1, close=1, volume=1))
    db.session.commit()
    assert svc.due(SAT) == "kho có phiên mới"  # sau bước tự cập nhật: quét lại một lần dù ngoài giờ
    late = datetime(2026, 12, 25, 14, 50, tzinfo=VN)
    svc._save_state(last_scan_ts=late.timestamp())
    assert svc.next_scan(late) is None  # lần kế tiếp rơi sau 15:00


def test_start_respects_signal_scan_flag_and_attaches_notifier(app, monkeypatch):
    monkeypatch.setattr(os_notify, "available", lambda: True)
    app.config["SIGNAL_SCAN"] = False
    assert signals.start(app, page_url="http://127.0.0.1:5000/tin-hieu") is None  # không quét tự động
    notifier = app.extensions["signals"].notifier
    assert isinstance(notifier, os_notify.WindowsToast) and notifier.launch == "http://127.0.0.1:5000/tin-hieu"


# ---------- Thông báo Windows ----------
class FakeNotifier:
    def __init__(self, ready=True, fail=False):
        self.ready, self.fail, self.shown = ready, fail, []

    def available(self):
        return self.ready

    def show(self, messages):
        if self.fail:
            raise RuntimeError("không có PowerShell")
        self.shown.append(messages)


def test_os_messages_match_page_wording():
    msgs = signals.os_messages(
        [{"ticker": "HOSE:FPT", "kind": "buy", "price": 95000, "stop": 90000, "target": 101000, "note": "Về dao găm · Nhóm 1"},
         {"ticker": "HOSE:FPT", "kind": "add", "price": 99000, "stop": None, "target": None, "note": ""}],
        [{"ticker": "HOSE:HPG", "status": "removed", "note": "Chạm cắt lỗ", "change": -8.0},
         {"ticker": "HOSE:VCB", "status": "target", "note": "", "change": 2.5},
         {"ticker": "HOSE:MWG", "status": "removed", "note": "", "change": -1.0}])
    assert msgs[0] == {"title": "Điểm mua: FPT giá 95.000", "body": "Cắt lỗ 90.000 · Mục tiêu 101.000 — Về dao găm · Nhóm 1",
                       "tag": "FPT-buy"}
    assert msgs[1]["title"] == "Gia tăng: FPT giá 99.000" and msgs[1]["body"] == ""
    assert msgs[2]["title"] == "Chấm dứt HPG (-8,00%)" and msgs[2]["body"] == "Chạm cắt lỗ"
    assert len(msgs) == signals.MAX_OS_TOASTS and msgs[-1]["title"] == "Tín hiệu: thêm 2 thay đổi khác"
    assert msgs[-1]["body"] == "Chốt lời hoàn toàn VCB (+2,50%); Chấm dứt MWG (-1,00%)"
    few = signals.os_messages([], [{"ticker": "HOSE:VCB", "status": "target", "note": "x", "change": 2.5}])
    assert few == [{"title": "Chốt lời hoàn toàn VCB (+2,50%)", "body": "x", "tag": "VCB-target"}]
    half = signals.os_messages([], [], [{"ticker": "HOSE:FPT", "note": "Bán 1/2 ở mục tiêu 101.000", "change": 6.32}])
    assert half == [{"title": "Bán 1/2 FPT (+6,32%)", "body": "Bán 1/2 ở mục tiêu 101.000", "tag": "FPT-half"}]


def test_scan_sends_windows_notification(svc, monkeypatch):
    svc.notifier = FakeNotifier()
    add_entry("HOSE:BBB", price=100, stop=95, target=130)
    fake_run(monkeypatch, [buy_item("HOSE:AAA", 25000)], tracks={"BBB": tracked(90)})
    svc.scan(now=FRI)
    assert [m["title"] for m in svc.notifier.shown[0]] == ["Điểm mua: AAA giá 25.000", "Chấm dứt BBB (-10,00%)"]
    fake_run(monkeypatch)  # không có gì đổi: không báo
    svc.scan(now=FRI)
    assert len(svc.notifier.shown) == 1
    svc.notifier = FakeNotifier(fail=True)
    fake_run(monkeypatch, [buy_item("HOSE:DDD", 1000)])
    assert svc.scan(now=FRI)["added"][0]["ticker"] == "HOSE:DDD"  # thông báo lỗi không làm hỏng lần quét
    assert by_ticker(svc)["HOSE:DDD"]["status"] == "active"


def test_os_notify_limit_follows_notifier(app, svc):
    c = app.test_client()
    assert c.get("/api/signals").get_json()["limits"]["os_notify"] is False  # chưa gắn notifier (CLI, test)
    svc.notifier = FakeNotifier()
    assert c.get("/api/signals").get_json()["limits"]["os_notify"] is True
    svc.notifier = FakeNotifier(ready=False)  # không phải Windows
    assert c.get("/api/signals").get_json()["limits"]["os_notify"] is False


def test_windows_toast_script_and_command(monkeypatch):
    xml = os_notify.toast_xml("Loại A&B <x>", "Nháy ' và \"", launch='http://127.0.0.1:5000/tin-hieu?a="1"')
    assert "<text>Loại A&amp;B &lt;x&gt;</text>" in xml and 'launch="http://127.0.0.1:5000/tin-hieu?a=&quot;1&quot;"' in xml
    assert 'activationType="protocol"' in xml
    text = os_notify.script([{"title": "Nháy ' phá lệnh", "body": "x", "tag": "FPT-a'; rm"}], "http://h/tin-hieu")
    assert "Nháy" not in text and "$t.Tag = 'FPT-arm'" in text  # chữ đi qua base64; tag chỉ giữ chữ, số, '-'
    calls = []
    monkeypatch.setattr(os_notify, "available", lambda: True)
    monkeypatch.setattr(os_notify.subprocess, "run",
                        lambda cmd, **kw: calls.append((cmd, kw)) or type("R", (), {"returncode": 0, "stderr": b""})())
    os_notify.WindowsToast("http://h/tin-hieu").show([{"title": "Tín hiệu mới: FPT", "body": "b"}]).join(5)
    cmd, kw = calls[0]
    assert cmd[0] == "powershell.exe" and cmd[-2] == "-EncodedCommand" and kw["timeout"] == os_notify.RUN_TIMEOUT
    decoded = base64.b64decode(cmd[-1]).decode("utf-16-le")
    assert "CreateToastNotifier" in decoded and decoded.count("$n.Show($t)") == 1
    monkeypatch.setattr(os_notify, "available", lambda: False)
    assert os_notify.WindowsToast().show([{"title": "x"}]) is None


# ---------- Engine thật ----------
def _cloud_candles(n=189, turn=160):
    """Giảm đều từ 20.000 về 19.000 trong 160 phiên rồi đi lên 20 đồng/phiên, dao động ±300; GTGD ~6 tỷ/phiên. Cắt ở phiên 189
    (tìm bằng ichimoku_tp ngày 26/12/2026): phiên cuối Chikou vừa vượt lên trên mây và ao sen, Chikou thoáng, giá đã trên cả hai
    dao găm, không chiến lược nào khác đạt."""
    out, d = [], date(2026, 12, 24)
    days = []
    while len(days) < n:
        if d.weekday() < 5:
            days.append(int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp()))
        d -= timedelta(days=1)
    for i, t in enumerate(sorted(days)):
        c = (20000 - 1000 * i / turn if i < turn else 19000 + 20 * (i - turn)) + math.sin(i / 2) * 300
        o = out[-1][4] if out else c
        out.append((t, o, max(o, c) + 50, min(o, c) - 50, c, 300_000))
    return out


def test_scan_with_real_filter_engine(svc):
    candles = _cloud_candles()
    for t, o, h, l, c, v in candles:
        db.session.add(Candle(symbol="AAA", time=t, open=o, high=h, low=l, close=c, volume=v))
    db.session.commit()
    want = ichimoku_tp.snapshot(candles)
    assert set(want["hits"]) == {"cloud"} and want["clear"] and want["target_src"].startswith("cản cứng")
    summary = svc.scan(now=SAT)
    assert [a["ticker"] for a in summary["added"]] == ["HOSE:AAA"] and summary["live"]["used"] is False
    e = by_ticker(svc)["HOSE:AAA"]
    assert e["price"] == pytest.approx(candles[-1][4]) and e["kind"] == "buy" and e["strategy"] == "cloud"
    assert e["note"].startswith("Vượt mây · Xu hướng tăng · Chikou thoáng")
    # Cắt lỗ giá vào − 4% làm tròn bước giá; mục tiêu luôn đặt: ở đây là cản cứng (vùng đỉnh / đáy cũ) gần nhất phía trên
    assert e["stop"] == stop_of(e["price"], "HOSE:AAA") and e["stop"] == pytest.approx(e["price"] * 0.96, abs=25)
    assert e["target"] == pytest.approx(want["target"], abs=0.01) and e["target"] > e["price"]
    assert e["target_src"] == want["target_src"]
    assert e["atr"] == pytest.approx(want["atr"], abs=0.01)


def test_scan_fills_missing_target_of_ichimoku_rows(svc, monkeypatch):
    # Mục Ichimoku thêm trước luật "luôn đặt mục tiêu": lần quét sau tính mục tiêu theo giá vào; mục tự sửa thì giữ
    candles = _cloud_candles()
    price = candles[-1][4]
    add_entry("HOSE:AAA", price=price, stop=price * 0.97, strategy="cloud")
    add_entry("HNX:BBB", price=price, stop=price * 0.97, strategy="cloud", target=None, target_manual=True)
    extra = {**plan(), "ichi": snap(price, hits=()), "candles": candles}
    fake_run(monkeypatch, tracks={"AAA": tracked(price, extra), "BBB": tracked(price, extra)})
    svc.scan(now=SAT)
    got = by_ticker(svc)
    want = ichimoku_tp.target_at(candles, price)
    assert want[0] > price and want[1].startswith("cản cứng")
    a = got["HOSE:AAA"]
    assert (a["status"], a["target"], a["target_auto"], a["target_src"]) == ("active", pytest.approx(want[0], abs=0.01),
                                                                            pytest.approx(want[0], abs=0.01), want[1])
    assert got["HNX:BBB"]["target"] is None


# ---------- Cắt lỗ giá vốn − 4%, giá realtime, giá sau khi đóng ----------
def test_stop_of_rounds_to_exchange_tick():
    # Bước giá HOSE: dưới 10.000 là 10, dưới 50.000 là 50, từ 50.000 là 100; HNX, UPCoM 100
    assert stop_of(25000, "HOSE:AAA") == 24000
    assert stop_of(10200, "HOSE:AAA") == 9790  # 9.792 nằm ở khoảng dưới 10.000: bước 10
    assert stop_of(20380, "HOSE:AAA") == 19550  # 19.564,8
    assert stop_of(60000, "HOSE:AAA") == 57600
    assert stop_of(12000, "HNX:BBB") == 11500 and stop_of(7300, "UPCOM:CCC") == 7000
    assert stop_of(1000, "HNX:BBB") == 900  # làm tròn lên chạm giá vào: lấy bước dưới
    assert signals.exit_rule("cloud") == "Cắt lỗ giá vốn − 4%; Chikou chui lại vào mây thì bán hết; chạm mục tiêu bán 1/2"
    assert signals.exit_rule("swords").startswith("Cắt lỗ giá vốn − 4%; giá cắt xuống Kijun thì bán hết")


class FakeStream:
    """DnseStream giả: subscribe / unsubscribe / quote."""

    def __init__(self, quotes=None):
        self.quotes, self.subs, self.unsubs = quotes or {}, [], []

    def subscribe(self, tickers, bars=()):
        self.subs.append(dict(tickers))
        return len(self.subs)

    def unsubscribe(self, sub):
        self.unsubs.append(sub)

    def quote(self, symbol):
        return self.quotes.get(symbol)


def ms(dt):
    return int(dt.timestamp() * 1000)


def test_watch_live_acts_on_realtime_stop_and_target(app, svc):
    assert svc.watch_live(FRI) is None  # app không có DNSE: chỉ xử lý ở các lần quét
    ids = {t: add_entry(f"HOSE:{t}", price=25000, stop=s, target=27000, strategy=sid)
           for t, s, sid in (("AAA", 24000, "cloud"), ("BBB", 23040, "dagger"), ("CCC", 24000, "swords"), ("DDD", 24000, "cloud"),
                             ("EEE", 24000, "cloud"))}
    svc.notifier = FakeNotifier()
    stream = FakeStream({
        "AAA": {"price": 23950, "time": ms(FRI)},  # chạm cắt lỗ trong phiên: chấm dứt ngay
        "BBB": {"price": 27050, "time": ms(FRI)},  # chạm mục tiêu: bán 1/2 (cắt lỗ cũ đổi về giá vào − 4% trước)
        "CCC": {"price": 23000, "time": ms(FRI - timedelta(days=1))},  # giá khớp phiên trước: bỏ qua
        "DDD": {"price": 25500, "time": ms(FRI)},  # chưa chạm gì (Kijun, mây chờ lần quét)
    })
    app.extensions["dnse"] = stream
    out = svc.watch_live(FRI)
    assert stream.subs == [{t: f"HOSE:{t}" for t in ("AAA", "BBB", "CCC", "DDD", "EEE")}]
    assert out["checked"] == 3 and [c["ticker"] for c in out["closed"]] == ["HOSE:AAA"]
    assert [p["ticker"] for p in out["partial"]] == ["HOSE:BBB"]
    got = by_ticker(svc)
    assert (got["HOSE:AAA"]["status"], got["HOSE:AAA"]["last_price"], got["HOSE:AAA"]["change"]) == ("removed", 23950, -4.2)
    assert got["HOSE:AAA"]["note"] == "Chạm cắt lỗ 24.000 (giá vốn − 4%), giá 23.950 · vào"
    assert (got["HOSE:BBB"]["status"], got["HOSE:BBB"]["half_price"], got["HOSE:BBB"]["stop"]) == ("active", 27000, 24000)
    assert [h["kind"] for h in got["HOSE:BBB"]["history"]] == ["stop", "half"]
    assert got["HOSE:CCC"]["status"] == "active" and got["HOSE:DDD"]["status"] == "active"
    assert [m["title"] for m in svc.notifier.shown[0]] == ["Bán 1/2 BBB (+8,00%)", "Chấm dứt AAA (-4,20%)"]
    assert app.test_client().get("/api/signals").get_json()["state"]["live_check"]["checked"] == 3
    # Danh sách mã đổi (AAA đã đóng): đăng ký lại; không đổi thì giữ đăng ký cũ
    svc.watch_live(FRI + timedelta(minutes=1))
    assert stream.unsubs == [1] and list(stream.subs[-1]) == ["BBB", "CCC", "DDD", "EEE"]
    svc.watch_live(FRI + timedelta(minutes=2))
    assert len(stream.subs) == 2 and len(svc.notifier.shown) == 1  # không có gì mới: không báo lại
    # Ngoài phiên: bỏ đăng ký, không xem
    assert svc.watch_live(SAT) is None and stream.unsubs == [1, 2]
    # Đang quét: bỏ lượt này
    svc._scan_lock.acquire()
    try:
        assert svc.watch_live(FRI) is None
    finally:
        svc._scan_lock.release()
    assert ids


def test_closed_rows_follow_price_after_close(svc):
    t0 = int(datetime(2026, 12, 23, tzinfo=timezone.utc).timestamp())
    for k, c in enumerate((24000, 24500, 26000)):
        db.session.add(Candle(symbol="AAA", time=t0 + k * 86400, open=c, high=c, low=c, close=c, volume=1))
    db.session.commit()
    add_entry("HOSE:AAA", status="removed", price=25000, removed_at=datetime(2026, 12, 23, 7))
    add_entry("HOSE:BBB", status="target", price=10000, removed_at=datetime(2026, 12, 24, 7))  # chưa có nến: không có giá
    got = by_ticker(svc)
    assert got["HOSE:AAA"]["now_price"] == 26000 and got["HOSE:AAA"]["last_price"] == 25000  # giá đóng giữ nguyên
    assert got["HOSE:BBB"]["now_price"] is None


# ---------- Route, trang ----------
def test_signal_routes(app, monkeypatch):
    c = app.test_client()
    ov = c.get("/api/signals").get_json()
    assert ov["entries"] == [] and len(ov["rules"]) == 6 and "Mua tại dao găm (rơi ≥ 5 ATR" in ov["rules"][0]
    assert "Chikou thoáng" in ov["rules"][1] and "Cắt lỗ quanh 4% giá vốn" in ov["rules"][3] and "chạm là bán hết" in ov["rules"][4]
    assert "Mục tiêu luôn đặt" in ov["rules"][3] and "cản cứng gần nhất" in ov["rules"][3]
    assert "Luôn tự động: quét 15 phút" in ov["rules"][5] and "giá realtime chạm cắt lỗ" in ov["rules"][5]
    assert "config" not in ov and ov["limits"]["max_closed"] == MAX_CLOSED and ov["state"]["running"] is False
    assert (ov["limits"]["scan_every"], ov["limits"]["stop_pct"], ov["limits"]["live"]) == (15, 4.0, False)
    # Không còn cấu hình, không quét tay (người dùng 26/12/2026: luôn tự động)
    assert c.put("/api/signals/config", json={"interval": 20}).status_code in (404, 405)
    assert c.post("/api/signals/scan").status_code in (404, 405)
    fake_run(monkeypatch, [buy_item("HOSE:AAA", 25000, support=24000)])
    app.extensions["signals"].scan(now=SAT)
    entry = c.get("/api/signals").get_json()["entries"][0]
    assert entry["ticker"] == "HOSE:AAA" and entry["target"] == 28500
    i = entry["id"]
    r = c.put(f"/api/signals/{i}/note", json={"note": "Theo dõi nền 24"})
    assert r.status_code == 200 and r.get_json()["entries"][0]["note"] == "Theo dõi nền 24"
    assert c.put(f"/api/signals/{i}/note", json={"note": "x" * 256}).status_code == 400
    r = c.put(f"/api/signals/{i}/target", json={"target": 30000})
    assert r.status_code == 200 and r.get_json()["entries"][0]["target_manual"] is True
    assert c.put(f"/api/signals/{i}/target", json={"target": 25}).status_code == 400  # nhầm nghìn đồng
    assert c.put(f"/api/signals/{i}/target", json={"target": None}).get_json()["entries"][0]["target"] == 28500
    assert db.session.query(SignalEvent).filter_by(entry_id=i).count() == 4  # báo, ghi chú, sửa mục tiêu, trả về tự tính
    assert c.delete(f"/api/signals/{i}").get_json()["entries"] == []
    assert db.session.query(SignalEvent).count() == 0  # xóa mục thì xóa lịch sử
    assert c.delete(f"/api/signals/{i}").status_code == 400
    assert c.put("/api/signals/999/note", json={"note": "a"}).status_code == 400


def test_missing_table_returns_503(app, svc):
    SignalEntry.__table__.drop(db.engine)
    r = app.test_client().get("/api/signals")
    assert r.status_code == 503 and "db upgrade" in r.get_json()["error"]
    with pytest.raises(SignalError):
        svc.entries()


def test_signals_page_and_side_nav(app):
    c = app.test_client()
    html = c.get("/tin-hieu").get_data(as_text=True)
    assert "Tín hiệu" in html and 'id="sg-rows"' in html and 'id="sg-detail"' in html and "Đã loại gần đây" in html
    assert 'id="sg-scan"' not in html and 'id="sg-interval"' not in html  # bỏ khung cấu hình, không quét tay
    page = c.get("/filter").get_data(as_text=True)
    assert 'href="/tin-hieu"' in page and 'id="signal-badge"' in page
    assert "signal-core.js" in page and "signal-watch.js" in page


# ---------- Không trùng mã (31/12/2026: hai server quét cùng database, mã đổi sàn HNX -> HOSE) ----------
def test_scan_deletes_double_written_entry_and_keeps_the_first(svc, monkeypatch):
    fake_run(monkeypatch, tracks={"AAA": tracked(25000)})
    first = add_entry("HOSE:AAA", price=24900, at=datetime(2026, 12, 24, 2, 0, 19), strategy="cloud", target=30000)
    add_entry("HOSE:AAA", price=24900, at=datetime(2026, 12, 24, 2, 0, 26), strategy="cloud", target=30000)
    assert [e["id"] for e in svc.entries()] == [first]  # trang không hiện mục trùng ngay cả khi chưa tới lượt quét
    svc.scan(now=FRI)
    assert [r.id for r in db.session.query(SignalEntry).all()] == [first]


def test_duplicate_with_hand_edited_target_is_the_one_kept(svc):
    add_entry("HOSE:AAA", at=datetime(2026, 12, 24, 2, 0, 19))
    edited = add_entry("HOSE:AAA", at=datetime(2026, 12, 24, 2, 0, 26), target=120, target_manual=True)
    assert [e["id"] for e in svc.entries()] == [edited]


def test_rebuy_after_close_and_addon_are_not_duplicates(svc):
    add_entry("HOSE:AAA", status="removed", at=datetime(2026, 12, 22, 3, 0), removed_at=datetime(2026, 12, 23, 3, 0))
    add_entry("HOSE:AAA", at=datetime(2026, 12, 24, 3, 0))
    add_entry("HOSE:AAA", at=datetime(2026, 12, 24, 4, 0), kind="add")
    assert len(svc.entries()) == 3


def test_symbol_moved_to_another_exchange_is_not_bought_again(svc, monkeypatch):
    db.session.add(Symbol(ticker="HNX:NTP", symbol="NTP", exchange="HNX", type="stock", name="Nhựa", active=False))
    db.session.add(Symbol(ticker="HOSE:NTP", symbol="NTP", exchange="HOSE", type="stock", name="Nhựa"))
    db.session.commit()
    add_entry("HNX:NTP", price=54600, strategy="cloud", target=60000)
    fake_run(monkeypatch, [buy_item("HOSE:NTP", 54600)], tracks={"NTP": tracked(54700)})
    assert svc.entries()[0]["ticker"] == "HOSE:NTP"  # link và giá realtime theo sàn mới
    assert svc.scan(now=FRI)["added"] == []
    assert [r.ticker for r in db.session.query(SignalEntry).all()] == ["HOSE:NTP"]


def test_second_server_on_same_database_skips_the_scan(svc, monkeypatch):
    fake_run(monkeypatch, [buy_item("HOSE:AAA", 25000)])
    with scan_lock.exclusive("signals", os.path.dirname(svc.path)) as ok:
        assert ok
        with pytest.raises(SignalBusy):
            svc.scan(now=FRI)
    assert not svc.entries()
    assert "error" not in svc.state()  # bỏ lượt không phải là lỗi
    svc.scan(now=FRI)
    assert len(svc.entries()) == 1
