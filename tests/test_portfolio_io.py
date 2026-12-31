"""Test nhập, xuất Excel/CSV và tham số phân hóa của trang Quản lý danh mục (portfolio_io.py, xlsx_lite.py, portfolio_spread.py).
SQLite tạm, không mạng."""

import base64
import io
import zipfile

import pytest

from app import db
from app.models import Client, ClientNavSnapshot, ClientPosition
from app.services import portfolio_io as IO
from app.services import portfolio_spread as S
from app.services import xlsx_lite as X
from tests.test_clients import add_client, add_pos, make_app, post


@pytest.fixture()
def app(tmp_path):
    return make_app(tmp_path)


@pytest.fixture()
def client(app):
    return app.test_client()


def upload(c, data, **kw):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return post(c, "/api/portfolio/import", {"name": "a.csv", "file": base64.b64encode(data).decode(), **kw})


def held(app):
    with app.app_context():
        codes = {c.id: c.code for c in db.session.query(Client)}
        return {(codes[p.client_id], p.account, p.symbol): (p.qty, p.avg_cost, p.stop_loss) for p in db.session.query(ClientPosition)}


# ---------- Excel ----------

def test_xlsx_round_trip_keeps_text_numbers_and_blanks():
    data = X.write([("A & B", ["Mã", "Số"], [["FPT <1>", 24300], [None, 1.5], ["  cách  ", None]]), ("Trống", ["x"], [])])
    assert X.read(data) == [("A & B", [["Mã", "Số"], ["FPT <1>", 24300.0], [None, 1.5], ["  cách  "]]), ("Trống", [["x"]])]


def test_xlsx_bad_files_are_value_errors():
    with pytest.raises(ValueError):
        X.read(b"PK\x03\x04hong")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/_rels/workbook.xml.rels", '<!DOCTYPE x [<!ENTITY a "b">]><x/>')
    with pytest.raises(ValueError, match="nội dung lạ"):
        X.read(buf.getvalue())


@pytest.mark.parametrize("raw,want", [("24.300", 24300), ("1.234.567,5", 1234567.5), ("1,234,567.5", 1234567.5), ("24,3", 24.3),
                                      ("24.3", 24.3), ("24,300", 24300), ("1 000 đ", 1000), ("", None), ("—", None), (12.0, 12.0)])
def test_number_reads_vietnamese_and_us_styles(raw, want):
    assert IO.number(raw) == want


def test_number_rejects_text():
    with pytest.raises(ValueError):
        IO.number("abc")


# ---------- Nhập ----------

def test_preview_writes_nothing_then_apply_creates_client_and_flow(client, app):
    csv = "Mã khách;Tiểu khoản;Mã CP;Khối lượng;Giá vốn;Cắt lỗ\nkh001;TK margin;FPT;1.000;18.000;17.000\nKH001;;HPG;500;;\n"
    r = upload(client, csv).get_json()
    assert r["can_apply"] and not r["errors"] and r["counts"]["add"] == 2 and r["counts"]["clients_new"] == 1
    assert held(app) == {}
    assert upload(client, csv, apply=True).get_json()["counts"]["add"] == 2
    assert held(app) == {("KH001", "margin", "FPT"): (1000, 18000, 17000), ("KH001", "thuong", "HPG"): (500, None, None)}
    with app.app_context():  # chuyển chứng khoán vào là nạp, không phải lãi
        snap = db.session.query(ClientNavSnapshot).one()
        assert snap.flow == snap.nav == 1000 * 19_950 + 500 * 19_350
    again = upload(client, csv).get_json()
    assert not again["can_apply"] and again["counts"]["same"] == 2


def test_broker_file_without_client_column_uses_chosen_client(client, app):
    add_client(client, "KH007")
    csv = "Công ty chứng khoán X\nNgày 30/12/2026\nSTT,Mã CK,Tổng KL,Giá vốn TB\n1,FPT,200,18.5\nTổng cộng,,200,\n"
    assert "thiếu mã khách" in upload(client, csv).get_json()["errors"][0]
    wrong = upload(client, csv, client="KH007").get_json()
    assert "sai đơn vị" in wrong["errors"][0] and not wrong["can_apply"]  # 18,5 đồng: không tự đoán
    ok = upload(client, csv, client="KH007", unit=1000, apply=True)
    assert ok.status_code == 200 and held(app) == {("KH007", "thuong", "FPT"): (200, 18500, None)}


def test_blank_keeps_old_and_replace_deletes_only_clients_in_file(client, app):
    a, b = add_client(client, "KH001"), add_client(client, "KH002")
    a, b = (x["id"] if isinstance(x, dict) else x for x in (a, b))
    add_pos(client, a, symbol="FPT", qty=100, avg_cost=15000, stop_loss=14000)
    add_pos(client, a, symbol="HPG", qty=100)
    add_pos(client, b, symbol="HPG", qty=100)
    csv = "Mã khách,Mã CP,Khối lượng,Giá vốn\nKH001,FPT,300,\n"
    assert upload(client, csv).get_json()["counts"] == {"add": 0, "update": 1, "same": 0, "delete": 0, "clients_new": 0, "cash": 0}
    assert upload(client, csv, mode="replace", apply=True).get_json()["counts"]["delete"] == 1
    assert held(app) == {("KH001", "thuong", "FPT"): (300, 15000, 14000), ("KH002", "thuong", "HPG"): (100, None, None)}


def test_one_bad_row_blocks_everything(client, app):
    csv = "Mã khách,Mã CP,Khối lượng\nKH001,FPT,100\nKH001,XXX,100\nKH001,HPG,-5\nKH001,FPT,1\n"
    r = upload(client, csv).get_json()
    assert len(r["errors"]) == 3 and any("dòng 3" in e and "XXX" in e for e in r["errors"])
    bad = upload(client, csv, apply=True)
    assert bad.status_code == 400 and "chưa ghi gì" in bad.get_json()["error"]
    with app.app_context():
        assert db.session.query(Client).count() == 0


def test_unknown_columns_and_broken_base64_are_400(client):
    assert upload(client, "a,b\n1,2\n").status_code == 400
    assert post(client, "/api/portfolio/import", {"name": "x", "file": "###"}).status_code == 400


def test_export_can_be_imported_back(client, app):
    c = add_client(client, "KH001", note="Ghi chú khách")
    cid = c["id"] if isinstance(c, dict) else c
    add_pos(client, cid, symbol="FPT", qty=100, avg_cost=15000, note="giữ")
    r = client.get("/api/portfolio/export")
    assert r.status_code == 200 and "attachment" in r.headers["Content-Disposition"]
    sheets = dict(X.read(r.data))
    assert list(sheets) == ["Khách", "Mã giữ", "Sổ lệnh", "NAV"] and sheets["Mã giữ"][1][:5] == ["KH001", "TK thường", "FPT", 100.0, 15000.0]
    back = upload(client, r.data).get_json()
    assert not back["errors"] and not back["can_apply"] and back["counts"]["same"] == 1
    assert client.get("/api/portfolio/export?client=999").status_code == 404
    assert not upload(client, client.get("/api/portfolio/export?template=1").data).get_json()["errors"]


def test_import_needs_login(tmp_path):
    c = make_app(tmp_path, password="x").test_client()
    assert upload(c, "Mã khách,Mã CP\nA1,FPT\n").status_code == 401 and c.get("/api/portfolio/export").status_code == 401


# ---------- Phân hóa ----------

def series(moves, start=100.0):
    out, p = [(0, start)], start
    for i, m in enumerate(moves, 1):
        p *= 1 + m
        out.append((i * 86400, p))
    return out


def test_beta_and_relative_return():
    moves = [0.01, -0.005, 0.002, -0.01] * 30
    m = S.symbol_metrics(series([2 * x for x in moves]), series(moves), 80)
    assert m["beta"] == 2.0 and m["strength"] == 80 and m["vol"] > 0
    flat = S.symbol_metrics(series([0.0] * 100), series([0.001] * 100))
    assert flat["ret_long"] == 0 and flat["vs_index"] == round(-(1.001 ** 60 - 1) * 100, 2)
    short = S.symbol_metrics(series([0.01] * 10), None)
    assert short["beta"] is short["vol"] is short["ret_long"] is None


def test_book_shows_concentration_and_gap():
    moves = [0.01, -0.005, 0.002, -0.01] * 30
    closes = {"A": series(moves), "B": series(moves)}
    metrics = {s: S.symbol_metrics(c, series(moves), 50) for s, c in closes.items()}
    rows = [{"symbol": "A", "value": 800.0, "pnl": 300.0}, {"symbol": "B", "value": 200.0, "pnl": -50.0}]
    b = S.book(rows, {"nav": 2000.0, "cash": 1000.0, "debt": 0}, metrics, closes)
    assert b["effective"] == round(1 / (0.8 ** 2 + 0.2 ** 2), 1) and b["cash_pct"] == 50.0
    assert b["best"] == ["A", 60.0] and b["worst"] == ["B", -20.0] and b["gap"] == 80.0 and b["winners"] == 1
    assert b["beta"] == 0.5  # một nửa NAV là tiền
    assert b["vol"] == pytest.approx(metrics["A"]["vol"] / 2, abs=0.1)
    assert S.book([{"symbol": "A", "value": None}], {"nav": 1}, metrics, closes) is None


def test_board_has_spread(client):
    c = add_client(client, "KH001")
    add_pos(client, c["id"] if isinstance(c, dict) else c, symbol="FPT", qty=100, avg_cost=15000)
    b = client.get("/api/portfolio/board").get_json()
    assert b["clients"][0]["spread"]["effective"] == 1.0 and b["totals"]["spread"]["symbols"] == 1
    assert b["metrics"]["FPT"]["beta"] is not None and b["clients"][0]["positions"][0]["contrib_pct"] == 24.81
