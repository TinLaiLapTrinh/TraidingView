"""Test phần database và API của trang Quản lý danh mục (services/clients.py, routes/portfolio.py). SQLite tạm, không mạng.

Thiết kế người dùng chốt 26/12/2026: tab Từng khách (sửa trực tiếp từng mã), tab Tổng hợp (mỗi mã một dòng, ghi chú riêng),
cột Việc cần xử lý (tự xếp thứ tự, sửa xóa tùy ý), ô tra cứu ở đầu trang. Đã xóa hẳn tín hiệu thị trường, cảnh báo và bộ lọc tín
hiệu. 28/12/2026 người dùng thêm lại tiền hai tiểu khoản, sổ lệnh Mua/Bán, ảnh chụp NAV, khung hạn mức, chế độ thị trường theo
VNINDEX (ảnh mẫu bảng PMS/RMS): VNINDEX lấy từ FakeHistory, không gọi mạng.
"""

import time
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app import create_app, db
from app.config import Config
from app.models import Candle, Client, ClientNavSnapshot, ClientPosition, ClientTrade, PortfolioTask, Symbol
from app.services import autoupdate, clients
from app.services.history import HistoryError

DAY = 86400
JSON = {"Content-Type": "application/json"}
LAST = (int(time.time()) // DAY - 1) * DAY  # 00:00 UTC hôm qua: nến trong khoảng HISTORY_DAYS
N = 200


class FakeHistory:
    """VNINDEX giả: tăng đều 1 điểm mỗi phiên (chế độ Bình thường); drop = phiên cuối rơi chừng đó điểm; error = nguồn lỗi."""

    def __init__(self):
        self.drop, self.error, self.calls = 0, None, 0

    def candles(self, symbol, resolution="D", start=None, end=None, *, is_index=False, adjusted=True):
        assert symbol == "VNINDEX" and resolution == "D" and is_index
        self.calls += 1
        if self.error:
            raise HistoryError(self.error)
        rows = []
        for i in range(N):
            c = 1000 + i - (self.drop if i == N - 1 else 0)
            rows.append({"time": LAST - (N - 1 - i) * DAY, "open": c, "high": c + 5, "low": c - 5, "close": c, "volume": 1})
        return {"candles": rows}


def make_app(tmp_path, password=""):
    cfg = type("TestConfig", (Config,), {
        "DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "t.db"), "VPS_ENABLED": False, "DNSE_API_KEY": "",
        "PORTFOLIO_PASSWORD": password, "SECRET_KEY": "test-secret",
    })
    app = create_app(cfg)
    app.extensions["history"] = FakeHistory()
    app.extensions["portfolio_limits"] = clients.PortfolioLimits(str(tmp_path / "instance"))
    with app.app_context():
        db.create_all()
        seed()
    return app


def seed():
    """FPT tăng đều 50 đồng mỗi phiên tới 19.950; HPG như FPT nhưng phiên cuối rơi 600 đồng (thủng Kijun, SuperTrend)."""
    db.session.add_all([
        Symbol(ticker="HOSE:FPT", symbol="FPT", exchange="HOSE", type="stock", name="FPT Corp", group_name="CNTT", active=True),
        Symbol(ticker="HOSE:HPG", symbol="HPG", exchange="HOSE", type="stock", name="Hòa Phát", group_name="Thép", active=True),
        Symbol(ticker="HOSE:VNM", symbol="VNM", exchange="HOSE", type="stock", name="Vinamilk", active=True),
    ])
    for i in range(N):
        t = LAST - (N - 1 - i) * DAY
        c = 10_000 + 50 * i
        h = c - 600 if i == N - 1 else c
        db.session.add(Candle(symbol="FPT", time=t, open=c, high=c + 60, low=c - 60, close=c, volume=1_000_000))
        db.session.add(Candle(symbol="HPG", time=t, open=h, high=h + 60, low=h - 60, close=h, volume=1_000_000))
    db.session.commit()


@pytest.fixture()
def app(tmp_path):
    return make_app(tmp_path)


@pytest.fixture()
def client(app):
    return app.test_client()


def post(c, url, body=None, method="post"):
    return getattr(c, method)(url, json=body if body is not None else {}, headers=JSON)


def add_client(c, code, note=None):
    r = post(c, "/api/clients", {"code": code, "note": note})
    assert r.status_code == 201, r.get_json()
    return r.get_json()["id"]


def add_pos(c, cid, **body):
    r = post(c, f"/api/clients/{cid}/positions", body)
    assert r.status_code == 201, r.get_json()
    return r.get_json()["id"]


# ---------- Trang, phần đã xóa ----------

def test_page_has_two_tabs_and_tasks(client):
    html = client.get("/quan-ly-danh-muc").get_data(as_text=True)
    assert "Từng khách" in html and "Tổng hợp" in html and "Việc cần xử lý" in html
    assert 'id="pf-search"' in html  # ô tra cứu thay cho ô chọn bộ lọc (người dùng chốt 26/12/2026)
    assert "Tín hiệu thị trường" not in html and "bản tạm" not in html and "pf-filter" not in html
    # Chọn khách bằng ô gõ có danh sách thả xuống, dòng Gần đây, chú thích màu ưu tiên (người dùng chốt 26/12/2026)
    assert 'id="pf-pick-input"' in html and 'role="combobox"' in html and 'id="pf-recent"' in html
    assert 'id="pf-prio-legend"' in html and "pf-clientbar" not in html


def test_removed_parts_are_gone(client, app):
    assert client.get("/api/market/signal").status_code == 404
    assert client.get("/api/clients/1/overview").status_code == 404
    assert client.post("/api/clients/1/check-order", json={}, headers=JSON).status_code == 404
    names = [name for name, _ in autoupdate.STEPS]
    assert "tín hiệu thị trường" not in names and "danh mục khách" not in names
    assert not {"market-signal", "market-signal-backfill", "client-daily"} & set(app.cli.commands)


# ---------- Đăng nhập ----------

def test_open_mode_without_password(client):
    s = client.get("/api/portfolio/session").get_json()
    assert s["mode"] == "open" and s["logged_in"] is False
    assert [x[0] for x in s["rules"]["levels"]] == ["cat_lo", "thung_ho_tro", "chu_y", "vuot_dinh", "giu"]
    assert client.get("/api/portfolio/board").status_code == 200
    assert post(client, "/api/portfolio/login", {"password": "x"}).status_code == 400


def test_password_mode_requires_login(tmp_path):
    c = make_app(tmp_path, password="mat-khau").test_client()
    assert c.get("/api/portfolio/board").status_code == 401
    assert c.get("/api/portfolio/tasks").status_code == 401
    assert post(c, "/api/portfolio/login", {"password": "sai"}).status_code == 401
    r = post(c, "/api/portfolio/login", {"password": "mat-khau"})
    assert r.status_code == 200 and r.get_json()["logged_in"] is True
    assert c.get("/api/portfolio/board").status_code == 200
    post(c, "/api/portfolio/logout")
    assert c.get("/api/portfolio/board").status_code == 401


def test_changes_need_json_from_same_origin(client):
    assert client.post("/api/clients", data={"code": "KH001"}).status_code == 415
    r = client.post("/api/clients", json={"code": "KH001"}, headers={**JSON, "Origin": "http://evil.example"})
    assert r.status_code == 415


# ---------- Khách ----------

def test_client_create_rename_and_validation(client):
    cid = add_client(client, "kh001", "khách quen")
    assert post(client, "/api/clients", {"code": "KH001"}).status_code == 400  # trùng mã
    r = post(client, "/api/clients", {"code": "KH002", "name": "Nguyễn Văn A"})
    assert r.status_code == 400 and "name" in r.get_json()["error"]
    assert post(client, "/api/clients", {"code": "a"}).status_code == 400
    r = post(client, f"/api/clients/{cid}", {"code": "KH009", "note": ""}, method="patch")
    assert r.status_code == 200 and r.get_json() == {"id": cid, "code": "KH009", "note": None, "cash_normal": None,
                                                     "cash_margin": None, "margin_debt": None}


def test_delete_client_needs_confirm_and_removes_everything(client, app):
    cid = add_client(client, "KH001")
    keep = add_client(client, "KH002")
    add_pos(client, cid, symbol="FPT", qty=100)
    add_pos(client, keep, symbol="FPT", qty=100)
    post(client, "/api/portfolio/tasks", {"title": "Gọi khách", "client_id": cid})
    post(client, "/api/portfolio/tasks", {"title": "Việc chung"})
    assert post(client, f"/api/clients/{cid}", {"confirm": "KH002"}, method="delete").status_code == 400
    r = post(client, f"/api/clients/{cid}", {"confirm": "kh001"}, method="delete")
    assert r.status_code == 200 and r.get_json() == {"deleted": "KH001", "positions": 1, "tasks": 1, "trades": 0}
    with app.app_context():
        assert db.session.get(Client, cid) is None
        assert db.session.scalar(select(func.count()).select_from(ClientPosition)) == 1
        assert [t.title for t in db.session.scalars(select(PortfolioTask))] == ["Việc chung"]


# ---------- Mã khách giữ ----------

def test_positions_add_edit_delete(client):
    cid = add_client(client, "KH001")
    pid = add_pos(client, cid, symbol="hose:fpt", qty="1000", avg_cost=18_000, stop_loss=17_000)
    assert post(client, f"/api/clients/{cid}/positions", {"symbol": "FPT"}).status_code == 400  # trùng (cùng TK thường)
    r = post(client, f"/api/clients/{cid}/positions", {"symbol": "ZZZ"})
    assert r.status_code == 400 and "ZZZ" in r.get_json()["error"]
    assert post(client, f"/api/clients/{cid}/positions", {"symbol": "HPG", "qty": -1}).status_code == 400
    assert post(client, f"/api/clients/{cid}/positions", {"symbol": "HPG", "avg_cost": 0}).status_code == 400
    assert post(client, f"/api/clients/{cid}/positions", {"symbol": "HPG", "qty": 1.5}).status_code == 400
    r = post(client, f"/api/client-positions/{pid}", {"take_profit": 25_000, "avg_cost": "", "note": "lướt"}, method="patch")
    p = r.get_json()
    assert p["symbol"] == "FPT" and p["qty"] == 1000 and p["avg_cost"] is None and p["stop_loss"] == 17_000
    assert p["account"] == "thuong"
    assert p["take_profit"] == 25_000 and p["note"] == "lướt"
    assert post(client, f"/api/client-positions/{pid}", method="delete").status_code == 200
    assert post(client, f"/api/client-positions/{pid}", method="delete").status_code == 404


# ---------- Bảng tổng ----------

def test_board_per_client_and_summary(client):
    a = add_client(client, "KH001")
    b = add_client(client, "KH002")
    add_client(client, "KH003")
    add_pos(client, a, symbol="FPT", qty=1000, avg_cost=18_000)
    add_pos(client, b, symbol="FPT", qty=3000, avg_cost=20_000, stop_loss=20_500)
    add_pos(client, a, symbol="HPG", qty=500)
    post(client, "/api/portfolio/notes/fpt", {"note": "giữ dài"}, method="put")

    data = client.get("/api/portfolio/board").get_json()
    last_day = datetime.fromtimestamp(LAST, timezone.utc).date().isoformat()
    assert data["data_date"] == last_day and "filter" not in data
    by_code = {c["code"]: c for c in data["clients"]}
    assert [p["symbol"] for p in by_code["KH001"]["positions"]] == ["FPT", "HPG"]
    assert by_code["KH003"]["positions"] == []

    fpt_a = by_code["KH001"]["positions"][0]
    assert fpt_a["close"] == 19_950 and fpt_a["level"] == "giu" and fpt_a["ticker"] == "HOSE:FPT"
    assert fpt_a["pnl"] == pytest.approx(1_950_000)
    fpt_b = by_code["KH002"]["positions"][0]
    assert fpt_b["level"] == "cat_lo" and fpt_b["summary"] == "Thủng cắt lỗ 20.500 (đóng cửa 19.950)"
    hpg = by_code["KH001"]["positions"][1]
    assert hpg["level"] == "thung_ho_tro" and hpg["summary"].startswith("Thủng Kijun 17")
    assert by_code["KH001"]["level_counts"] == {"giu": 1, "thung_ho_tro": 1}

    summary = {s["symbol"]: s for s in data["symbols"]}
    assert list(summary) == ["FPT", "HPG"]
    assert summary["FPT"]["client_count"] == 2 and summary["FPT"]["qty"] == 4000
    assert summary["FPT"]["avg_cost"] == pytest.approx(19_500)
    assert summary["FPT"]["stop_hits"] == ["KH002"] and summary["FPT"]["note"] == "giữ dài"
    assert summary["FPT"]["level"] == "giu" and summary["FPT"]["name"] == "FPT Corp"
    assert len(data["signals"]["FPT"]["supports"]) == 5 and len(data["signals"]["FPT"]["side"]) == 7


def test_board_marks_symbol_without_candles(client):
    cid = add_client(client, "KH001")
    add_pos(client, cid, symbol="VNM", qty=100)
    add_pos(client, cid, symbol="FPT", qty=100)
    data = client.get("/api/portfolio/board").get_json()
    vnm = data["signals"]["VNM"]
    assert vnm["level"] is None and vnm["summary"] == "Không có nến trong kho"
    assert data["clients"][0]["positions"][1]["level"] is None


def test_board_has_no_signal_filter(client):
    """Người dùng bỏ bộ lọc tín hiệu 26/12/2026: tín hiệu chỉ theo mốc hỗ trợ, tín hiệu phụ, vượt đỉnh, giá cắt lỗ."""
    cid = add_client(client, "KH001")
    add_pos(client, cid, symbol="FPT", qty=100)
    data = client.get("/api/portfolio/board").get_json()
    assert "filter" not in data["signals"]["FPT"]
    assert post(client, "/api/portfolio/board", {"filter": None}).status_code == 405


def test_symbol_note_set_and_clear(client):
    r = post(client, "/api/portfolio/notes/HOSE:FPT", {"note": "  chờ KQKD  "}, method="put")
    assert r.get_json() == {"symbol": "FPT", "note": "chờ KQKD"}
    r = post(client, "/api/portfolio/notes/FPT", {"note": ""}, method="put")
    assert r.get_json() == {"symbol": "FPT", "note": None}
    assert post(client, "/api/portfolio/notes/F@T", {"note": "x"}, method="put").status_code == 400


# ---------- Việc cần xử lý ----------

def test_tasks_crud_and_manual_order(client):
    cid = add_client(client, "KH001")
    ids = [post(client, "/api/portfolio/tasks", {"title": f"Việc {i}"}).get_json()["id"] for i in range(3)]
    tasks = client.get("/api/portfolio/tasks").get_json()["tasks"]
    assert [t["title"] for t in tasks] == ["Việc 2", "Việc 1", "Việc 0"]  # việc mới đứng đầu
    assert tasks[0]["status"] == "chua_lam" and tasks[0]["status_name"] == "Chưa làm"

    r = post(client, "/api/portfolio/tasks/order", {"ids": [ids[0], ids[2]]}, method="put")
    assert [t["id"] for t in r.get_json()["tasks"]] == [ids[0], ids[2], ids[1]]
    assert post(client, "/api/portfolio/tasks/order", {"ids": [999]}, method="put").status_code == 400
    assert post(client, "/api/portfolio/tasks/order", {"ids": [ids[0], ids[0]]}, method="put").status_code == 400

    r = post(client, f"/api/portfolio/tasks/{ids[1]}",
             {"title": "Gọi KH001 về HPG", "client_id": cid, "symbol": "hpg", "due_date": "2026-12-30",
              "status": "dang_lam", "content": "nhắc cắt lỗ"}, method="patch")
    t = r.get_json()
    assert t["client_code"] == "KH001" and t["symbol"] == "HPG" and t["due_date"] == "2026-12-30"
    assert t["status_name"] == "Đang làm" and t["content"] == "nhắc cắt lỗ"
    assert post(client, f"/api/portfolio/tasks/{ids[1]}", {"status": "xyz"}, method="patch").status_code == 400
    assert post(client, f"/api/portfolio/tasks/{ids[1]}", {"title": " "}, method="patch").status_code == 400
    assert post(client, f"/api/portfolio/tasks/{ids[1]}", {"client_id": 999}, method="patch").status_code == 400
    assert post(client, f"/api/portfolio/tasks/{ids[1]}", {"due_date": "30/12/2026"}, method="patch").status_code == 400
    assert post(client, "/api/portfolio/tasks", {"content": "thiếu tiêu đề"}).status_code == 400
    r = post(client, f"/api/portfolio/tasks/{ids[1]}", {"client_id": None, "symbol": ""}, method="patch")
    assert r.get_json()["client_id"] is None and r.get_json()["symbol"] is None

    assert post(client, f"/api/portfolio/tasks/{ids[2]}", method="delete").status_code == 200
    assert [t["id"] for t in client.get("/api/portfolio/tasks").get_json()["tasks"]] == [ids[0], ids[1]]


def test_symbol_helpers():
    assert clients.normalize_symbol(" hose:fpt ") == "FPT"
    with pytest.raises(ValueError):
        clients.normalize_symbol("")


# ---------- Tiền, NAV, rủi ro, sổ lệnh (người dùng chốt 28/12/2026 theo ảnh mẫu bảng PMS/RMS) ----------

LAST_DAY = datetime.fromtimestamp(LAST, timezone.utc).date()
FPT_CLOSE, HPG_CLOSE = 19_950, 19_350  # giá đóng cửa phiên cuối của seed()


@pytest.fixture()
def wednesday(monkeypatch):
    """Giờ Việt Nam cố định thứ Tư 23/12/2026 10:00: mua thứ Hai 21/12 thì 13:00 hôm nay mới về."""
    now = datetime(2026, 12, 23, 10, 0)
    monkeypatch.setattr(clients, "_now_vn", lambda: now)
    return now


def snaps(app, cid):
    with app.app_context():
        return [(s.day, s.nav, s.flow) for s in db.session.scalars(
            select(ClientNavSnapshot).where(ClientNavSnapshot.client_id == cid).order_by(ClientNavSnapshot.day))]


def trade(c, cid, **body):
    return post(c, f"/api/clients/{cid}/trades", body)


def test_page_has_risk_tab(client):
    html = client.get("/quan-ly-danh-muc").get_data(as_text=True)
    assert 'id="pf-tab-risk"' in html and "Rủi ro &amp; hiệu suất" in html
    names = [name for name, _ in autoupdate.STEPS]
    assert names.index("chụp NAV khách") == names.index("nến ngày") + 1  # chụp NAV sau khi có giá đóng cửa mới


def test_cash_edit_is_recorded_as_flow(client, app):
    cid = add_client(client, "KH001")
    assert snaps(app, cid) == []  # khách chưa có tiền, chưa có mã: không ghi ảnh chụp
    r = post(client, f"/api/clients/{cid}", {"cash_normal": 100_000_000}, method="patch")
    assert r.get_json()["cash_normal"] == 100_000_000
    post(client, f"/api/clients/{cid}", {"cash_margin": 50_000_000, "margin_debt": 20_000_000}, method="patch")
    assert snaps(app, cid) == [(LAST_DAY, 130_000_000, 130_000_000)]  # 100 + 50 − 20 triệu, cả phần là nạp/rút
    assert post(client, f"/api/clients/{cid}", {"cash_normal": -1}, method="patch").status_code == 400
    assert post(client, f"/api/clients/{cid}", {"cash_normal": "abc"}, method="patch").status_code == 400
    add_pos(client, cid, symbol="FPT", qty=1000)  # nhập tay mã có sẵn: coi như chuyển chứng khoán vào
    assert snaps(app, cid) == [(LAST_DAY, 130_000_000 + 19_950_000, 130_000_000 + 19_950_000)]


def test_same_symbol_in_two_accounts(client):
    cid = add_client(client, "KH001")
    add_pos(client, cid, symbol="FPT", qty=100)
    add_pos(client, cid, symbol="FPT", account="margin", qty=200)
    r = post(client, f"/api/clients/{cid}/positions", {"symbol": "FPT", "account": "margin"})
    assert r.status_code == 400 and "TK margin" in r.get_json()["error"]
    assert post(client, f"/api/clients/{cid}/positions", {"symbol": "HPG", "account": "ps"}).status_code == 400


def test_board_accounts_nav_heat_weights_and_limits(client):
    cid = add_client(client, "KH001")
    post(client, f"/api/clients/{cid}", {"cash_normal": 80_000_000, "cash_margin": 50_000_000, "margin_debt": 20_000_000},
         method="patch")
    add_pos(client, cid, symbol="FPT", qty=1000, avg_cost=19_000, stop_loss=19_000)
    add_pos(client, cid, symbol="HPG", account="margin", qty=1000)

    data = client.get("/api/portfolio/board").get_json()
    c = data["clients"][0]
    normal, margin = c["accounts"]
    # TK thường: NAV = 80tr + 1000 × 19.950; sức mua = tiền; rủi ro chạm cắt lỗ = (19.950 − 19.000) × 1000
    assert (normal["nav"], normal["buying_power"], normal["risk"]) == (99_950_000, 80_000_000, 950_000)
    # TK margin: NAV = 50tr + 19,35tr − 20tr; sức mua = NAV ÷ 50% − giá trị cổ phiếu = 98,7tr − 19,35tr
    assert (margin["nav"], margin["buying_power"], margin["no_stop"]) == (49_350_000, 79_350_000, 1)
    assert c["total"]["nav"] == 149_300_000 and c["total"]["heat_pct"] == pytest.approx(0.64)
    fpt = next(p for p in c["positions"] if p["symbol"] == "FPT")
    assert fpt["weight_pct"] == pytest.approx(13.36) and fpt["sector"] == "CNTT" and fpt["risk"] == 950_000
    assert fpt["account_name"] == "TK thường" and fpt["available_qty"] == 1000 and fpt["pending"] == []
    assert [(s["name"], s["pct"]) for s in c["sectors"]] == [("CNTT", 13.36), ("Thép", 12.96)]
    assert any("HPG" in w and "chưa đặt giá cắt lỗ" in w for w in c["warnings"])
    assert data["regime"]["code"] in ("binh_thuong",) and data["regime"]["risk_pct"] == 4.0
    assert data["totals"]["total"]["nav"] == 149_300_000 and data["limits"]["symbol_pct"] == 20.0
    fpt_sum = next(s for s in data["symbols"] if s["symbol"] == "FPT")
    assert fpt_sum["weight_pct"] == pytest.approx(13.36) and fpt_sum["risk"] == 950_000 and fpt_sum["no_stop"] == []

    r = post(client, "/api/portfolio/limits", {"symbol_pct": 10, "sector_pct": 12}, method="put")
    assert r.status_code == 200 and r.get_json()["symbol_pct"] == 10 and r.get_json()["risk_pct"] == 4.0
    c = client.get("/api/portfolio/board").get_json()["clients"][0]
    assert any(w.startswith("FPT: chiếm 13,4% NAV, vượt trần một mã 10,0%") for w in c["warnings"])
    assert any(w.startswith("Ngành CNTT: chiếm 13,4% NAV") for w in c["warnings"])
    assert not any("đ" in w.split() for w in c["warnings"])  # câu cảnh báo không có số tiền (ô AI dùng lại)


def test_limits_validation_and_file(client, tmp_path):
    assert client.get("/api/portfolio/limits").get_json() == {"risk_pct": 4.0, "heat_pct": 10.0, "symbol_pct": 20.0,
                                                               "sector_pct": 20.0}
    assert post(client, "/api/portfolio/limits", {"risk_pct": 0}, method="put").status_code == 400
    assert post(client, "/api/portfolio/limits", {"heat_pct": ""}, method="put").status_code == 400
    assert post(client, "/api/portfolio/limits", {"x": 1}, method="put").status_code == 400
    post(client, "/api/portfolio/limits", {"risk_pct": 1.5}, method="put")
    assert (tmp_path / "instance" / "portfolio_limits.json").exists()
    assert client.get("/api/portfolio/limits").get_json()["risk_pct"] == 1.5


def test_buy_sell_updates_cost_cash_and_realized(client, app, wednesday):
    cid = add_client(client, "KH001")
    post(client, f"/api/clients/{cid}", {"cash_normal": 100_000_000}, method="patch")
    r = trade(client, cid, side="mua", account="thuong", symbol="FPT", qty=1000, price=20_000, fee=30_000,
              trade_date="2026-12-15", stop_loss=18_500)
    assert r.status_code == 201, r.get_json()
    r = trade(client, cid, side="mua", account="thuong", symbol="fpt", qty=1000, price=19_000, trade_date="2026-12-21")
    buy2 = r.get_json()["id"]
    c = client.get("/api/portfolio/board").get_json()["clients"][0]
    p = c["positions"][0]
    # giá vốn bình quân gồm phí: (20.030.000 + 19.000.000) ÷ 2000; tiền: 100tr − 20,03tr − 19tr
    assert (p["qty"], p["avg_cost"], p["stop_loss"]) == (2000, 19_515, 18_500)
    assert c["cash_normal"] == 60_970_000
    # lô mua thứ Hai 21/12 về 13:00 thứ Tư 23/12: lúc 10:00 chưa bán được
    assert p["available_qty"] == 1000 and p["pending"] == [{"date": "2026-12-21", "qty": 1000, "ready": "23/12/2026 13:00"}]

    r = trade(client, cid, side="ban", account="thuong", symbol="FPT", qty=1500, price=21_000, trade_date="2026-12-22")
    assert r.status_code == 400 and "chỉ bán được 1.000 cp" in r.get_json()["error"]
    r = trade(client, cid, side="ban", account="thuong", symbol="FPT", qty=1000, price=21_000, fee=21_000)
    sell = r.get_json()
    assert sell["realized_pnl"] == 1_464_000 and sell["cost_basis"] == 19_515 and sell["removed"] is False
    c = client.get("/api/portfolio/board").get_json()["clients"][0]
    assert c["cash_normal"] == 60_970_000 + 20_979_000 and c["positions"][0]["qty"] == 1000
    assert c["trade_stats"]["winrate"] == 100 and c["trade_stats"]["profit_factor"] is None
    assert [t["side"] for t in c["trades"]] == ["ban", "mua", "mua"]

    # hủy lệnh bán rồi hủy lệnh mua thứ hai: về đúng như trước
    assert post(client, f"/api/client-trades/{sell['id']}", method="delete").status_code == 200
    assert post(client, f"/api/client-trades/{buy2}", method="delete").status_code == 200
    c = client.get("/api/portfolio/board").get_json()["clients"][0]
    assert (c["positions"][0]["qty"], c["positions"][0]["avg_cost"], c["cash_normal"]) == (1000, 20_030, 79_970_000)

    r = trade(client, cid, side="ban", account="thuong", symbol="FPT", qty=1000, price=20_000)
    assert r.get_json()["removed"] is True and r.get_json()["realized_pnl"] == -30_000
    assert client.get("/api/portfolio/board").get_json()["clients"][0]["positions"] == []
    # NAV không đổi vì lệnh (chỉ giá đổi): mọi thay đổi trong ngày gộp vào ảnh chụp phiên cuối, nạp/rút chỉ là 100tr tiền
    assert snaps(app, cid)[-1][2] == 100_000_000


def test_trade_validation(client, wednesday):
    cid = add_client(client, "KH001")
    post(client, f"/api/clients/{cid}", {"cash_normal": 1_000_000}, method="patch")
    base = {"side": "mua", "account": "thuong", "symbol": "FPT", "qty": 100, "price": 20_000}
    r = trade(client, cid, **base)
    assert r.status_code == 400 and "Tiền TK thường không đủ" in r.get_json()["error"]
    assert trade(client, cid, **{**base, "side": "x"}).status_code == 400
    assert trade(client, cid, **{**base, "account": "ps"}).status_code == 400
    assert trade(client, cid, **{**base, "qty": 0}).status_code == 400
    assert trade(client, cid, **{**base, "price": 0}).status_code == 400
    assert trade(client, cid, **{**base, "trade_date": "2026-12-24"}).status_code == 400  # ngày mai
    assert trade(client, cid, **{**base, "side": "ban"}).status_code == 400  # chưa có mã để bán
    assert post(client, "/api/client-trades/999", method="delete").status_code == 404


def test_margin_buy_borrows_and_sell_repays(client, wednesday):
    cid = add_client(client, "KH001")
    post(client, f"/api/clients/{cid}", {"cash_margin": 10_000_000}, method="patch")
    r = trade(client, cid, side="mua", account="margin", symbol="HPG", qty=1000, price=19_000, trade_date="2026-12-16")
    assert (r.get_json()["cash_change"], r.get_json()["debt_change"]) == (-10_000_000, 9_000_000)
    trade(client, cid, side="ban", account="margin", symbol="HPG", qty=500, price=20_000)
    c = client.get("/api/portfolio/board").get_json()["clients"][0]
    assert (c["cash_margin"], c["margin_debt"]) == (1_000_000, 0)  # 10tr tiền bán trả hết 9tr nợ trước


def test_sizing_follows_limits_and_regime(client, app):
    cid = add_client(client, "KH001")
    post(client, f"/api/clients/{cid}", {"cash_normal": 100_000_000}, method="patch")
    r = client.get(f"/api/clients/{cid}/sizing?account=thuong&symbol=FPT&price=20000&stop=19000").get_json()
    # rủi ro 4% × 100tr ÷ 1.000 = 4.000 cp; Heat 10tr ÷ 1.000 = 10.000; trần mã 20tr ÷ 20.000 = 1.000; sức mua 5.000
    assert {c["code"]: c["qty"] for c in r["checks"]} == {"risk": 4000, "heat": 10000, "symbol": 1000, "power": 5000}
    assert r["qty"] == 1000 and r["binding"] == "symbol" and r["lock_buy"] is False
    assert client.get(f"/api/clients/{cid}/sizing?account=thuong&price=20000&stop=21000").status_code == 400

    app.extensions["history"].drop = 200  # VNINDEX rơi mạnh phiên cuối: thủng hỗ trợ -> Phòng thủ, khóa mua
    app.extensions.pop("portfolio_index", None)  # bỏ bản giữ 30 phút
    r = client.get(f"/api/clients/{cid}/sizing?account=thuong&symbol=FPT&price=20000&stop=19000").get_json()
    assert r["regime"]["code"] == "phong_thu" and r["lock_buy"] is True and r["qty"] == 0


def test_regime_reports_source_error(client, app):
    app.extensions["history"].error = "hết giờ chờ"
    reg = client.get("/api/portfolio/board").get_json()["regime"]
    assert reg["code"] is None and reg["name"] == "Chưa rõ" and "hết giờ chờ" in reg["reason"]


def test_vnindex_is_cached(client, app):
    client.get("/api/portfolio/board")
    client.get("/api/portfolio/board")
    assert app.extensions["history"].calls == 1


def test_snapshot_button_and_performance(client, app):
    a = add_client(client, "KH001")
    add_client(client, "KH002")
    post(client, f"/api/clients/{a}", {"cash_normal": 100}, method="patch")
    r = post(client, "/api/portfolio/nav/snapshot")
    # phiên mới nhất của kho nến (kể cả khi khách chỉ có tiền); KH002 chưa có tiền, chưa có mã nên không chụp
    assert r.get_json() == {"day": LAST_DAY.isoformat(), "clients": 1}
    with app.app_context():  # thay bằng ba phiên dựng tay: +10%, rồi nạp 50 (không phải lãi)
        db.session.execute(ClientNavSnapshot.__table__.delete())
        for i, (nav, flow) in enumerate(((100, 0), (110, 0), (160, 50))):
            db.session.add(ClientNavSnapshot(client_id=a, day=LAST_DAY - timedelta(days=2 - i), nav=nav, cash=nav,
                                             stock_value=0, margin_debt=0, flow=flow, complete=True))
        db.session.commit()
    perf = client.get(f"/api/portfolio/performance?client={a}").get_json()
    assert [s["index"] for s in perf["series"]] == [100, 110, 110]
    # VNINDEX giả 1197 -> 1198 -> 1199 điểm ba phiên cuối: gốc 100
    assert [s["vni"] for s in perf["series"]] == [100, pytest.approx(100 * 1198 / 1197, abs=1e-4),
                                                  pytest.approx(100 * 1199 / 1197, abs=1e-4)]
    m = perf["metrics"]
    assert m["hwm"] == 160 and m["max_drawdown"] == 0 and m["return_pct"] == 10 and m["sharpe"] is None
    assert m["alpha"] == pytest.approx(10 - (100 * 1199 / 1197 - 100), abs=0.01) and m["allocation"] == {"cash_pct": 100.0, "stock_pct": 0.0}
    assert perf["last_day"] == LAST_DAY.isoformat() and any("Sharpe" in n for n in perf["notes"])
    assert client.get("/api/portfolio/performance").get_json()["metrics"]["sessions"] == 3
    assert client.get("/api/portfolio/performance?client=999").status_code == 404
