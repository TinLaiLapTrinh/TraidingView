"""Test phần database và API của trang Quản lý danh mục (services/clients.py, routes/portfolio.py). SQLite tạm, không mạng.

Thiết kế người dùng chốt 26/12/2026: tab Từng khách (sửa trực tiếp từng mã), tab Tổng hợp (mỗi mã một dòng, ghi chú riêng),
cột Việc cần xử lý (tự xếp thứ tự, sửa xóa tùy ý), ô tra cứu ở đầu trang. Đã xóa hẳn tín hiệu thị trường, sổ giao dịch,
tiền/margin, cảnh báo và bộ lọc tín hiệu.
"""

import time
from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select

from app import create_app, db
from app.config import Config
from app.models import Candle, Client, ClientPosition, PortfolioTask, Symbol
from app.services import autoupdate, clients

DAY = 86400
JSON = {"Content-Type": "application/json"}
LAST = (int(time.time()) // DAY - 1) * DAY  # 00:00 UTC hôm qua: nến trong khoảng HISTORY_DAYS
N = 200


def make_app(tmp_path, password=""):
    cfg = type("TestConfig", (Config,), {
        "DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "t.db"), "VPS_ENABLED": False, "DNSE_API_KEY": "",
        "PORTFOLIO_PASSWORD": password, "SECRET_KEY": "test-secret",
    })
    app = create_app(cfg)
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
    assert r.status_code == 200 and r.get_json() == {"id": cid, "code": "KH009", "note": None}


def test_delete_client_needs_confirm_and_removes_everything(client, app):
    cid = add_client(client, "KH001")
    keep = add_client(client, "KH002")
    add_pos(client, cid, symbol="FPT", qty=100)
    add_pos(client, keep, symbol="FPT", qty=100)
    post(client, "/api/portfolio/tasks", {"title": "Gọi khách", "client_id": cid})
    post(client, "/api/portfolio/tasks", {"title": "Việc chung"})
    assert post(client, f"/api/clients/{cid}", {"confirm": "KH002"}, method="delete").status_code == 400
    r = post(client, f"/api/clients/{cid}", {"confirm": "kh001"}, method="delete")
    assert r.status_code == 200 and r.get_json() == {"deleted": "KH001", "positions": 1, "tasks": 1}
    with app.app_context():
        assert db.session.get(Client, cid) is None
        assert db.session.scalar(select(func.count()).select_from(ClientPosition)) == 1
        assert [t.title for t in db.session.scalars(select(PortfolioTask))] == ["Việc chung"]


# ---------- Mã khách giữ ----------

def test_positions_add_edit_delete(client):
    cid = add_client(client, "KH001")
    pid = add_pos(client, cid, symbol="hose:fpt", qty="1000", avg_cost=18_000, stop_loss=17_000)
    assert post(client, f"/api/clients/{cid}/positions", {"symbol": "FPT"}).status_code == 400  # trùng
    r = post(client, f"/api/clients/{cid}/positions", {"symbol": "ZZZ"})
    assert r.status_code == 400 and "ZZZ" in r.get_json()["error"]
    assert post(client, f"/api/clients/{cid}/positions", {"symbol": "HPG", "qty": -1}).status_code == 400
    assert post(client, f"/api/clients/{cid}/positions", {"symbol": "HPG", "avg_cost": 0}).status_code == 400
    assert post(client, f"/api/clients/{cid}/positions", {"symbol": "HPG", "qty": 1.5}).status_code == 400
    r = post(client, f"/api/client-positions/{pid}", {"take_profit": 25_000, "avg_cost": "", "note": "lướt"}, method="patch")
    p = r.get_json()
    assert p["symbol"] == "FPT" and p["qty"] == 1000 and p["avg_cost"] is None and p["stop_loss"] == 17_000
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
