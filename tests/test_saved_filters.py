"""Test bộ lọc đã lưu (services/saved_filters.py) và các route /api/filters/saved*, /api/filter/run với saved, symbols.
Ghi vào thư mục tạm, không đụng instance/saved_filters.json thật, không gọi mạng."""

import json

import pytest

from app import create_app
from app.config import Config
from app.services import filters
from app.services.saved_filters import MAX_SAVED, SavedFilters

RSI = {"conditions": [{"id": "rsi_range", "params": {}}]}
LIQ = {"conditions": [{"id": "value_avg", "params": {"n": 20, "min": 5}}], "logic": "all", "exchanges": ["HOSE"]}


@pytest.fixture
def svc(tmp_path):
    return SavedFilters(str(tmp_path))


@pytest.fixture
def app(tmp_path):
    cfg = type("TestConfig", (Config,), {
        "DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "x.db"), "VPS_ENABLED": False, "DNSE_API_KEY": "",
    })
    app = create_app(cfg)
    app.config["TESTING"] = True
    app.extensions["saved_filters"] = SavedFilters(str(tmp_path / "instance"))
    return app


def test_create_numbers_and_default_names(svc):
    a = svc.create(RSI)
    b = svc.create(LIQ, "  Thanh   khoản  ")
    c = svc.create(RSI)
    assert (a["no"], a["name"]) == (1, "Bộ lọc 1")
    assert (b["no"], b["name"]) == (2, "Thanh khoản")  # gọn khoảng trắng
    assert c["name"] == "Bộ lọc 2"  # số nhỏ nhất chưa dùng trong các tên "Bộ lọc N"
    svc.delete(a["id"])
    d = svc.create(RSI)
    assert d["name"] == "Bộ lọc 1" and d["id"] == 4  # id không dùng lại
    over = svc.overview()
    assert [(x["no"], x["name"]) for x in over["items"]] == [(1, "Thanh khoản"), (2, "Bộ lọc 2"), (3, "Bộ lọc 1")]
    assert over["max"] == MAX_SAVED and over["functions"] == {"signals": "Tín hiệu", "portfolio": "Quản lý danh mục"}
    item = over["items"][0]
    assert item["count"] == 1 and item["text"]
    assert set(item["spec"]) == {"conditions", "logic", "min_match", "exchanges", "groups"}  # spec đã chuẩn hóa, bỏ name


def test_spec_is_validated(svc):
    with pytest.raises(ValueError):
        svc.create({"conditions": [{"id": "khong_co"}]})
    with pytest.raises(ValueError):
        svc.create("x")
    with pytest.raises(ValueError):
        svc.update(99, name="a")


def test_update_rename_and_overwrite(svc):
    a = svc.create(RSI)
    svc.update(a["id"], name="RSI quá bán")
    assert svc.get(a["id"])["name"] == "RSI quá bán"
    svc.update(a["id"], name="   ")  # tên trống: giữ tên cũ
    assert svc.get(a["id"])["name"] == "RSI quá bán"
    svc.update(a["id"], spec=LIQ)
    assert svc.get(a["id"])["spec"]["conditions"][0]["id"] == "value_avg"
    assert svc.get(a["id"])["spec"]["exchanges"] == ["HOSE"]


def test_reorder(svc):
    ids = [svc.create(RSI)["id"] for _ in range(3)]
    svc.reorder([ids[2], ids[0], ids[1]])
    assert [x["id"] for x in svc.overview()["items"]] == [ids[2], ids[0], ids[1]]
    with pytest.raises(ValueError):
        svc.reorder(ids[:2])  # thiếu một bộ
    with pytest.raises(ValueError):
        svc.reorder([ids[0], ids[0], ids[1]])


def test_uses_and_spec_for(svc):
    a = svc.create(RSI, "RSI")
    b = svc.create(LIQ, "Thanh khoản")
    assert svc.spec_for("signals") is None
    svc.set_uses({"signals": b["id"], "portfolio": a["id"]})
    spec = svc.spec_for("signals")
    assert spec["name"] == "2. Thanh khoản" and spec["conditions"][0]["id"] == "value_avg"
    assert [x["uses"] for x in svc.overview()["items"]] == [["portfolio"], ["signals"]]
    svc.reorder([b["id"], a["id"]])
    assert svc.spec_for("signals")["name"] == "1. Thanh khoản"  # số thứ tự theo vị trí hiện tại
    svc.delete(b["id"])  # xóa bộ đang dùng: chức năng thôi dùng
    assert svc.spec_for("signals") is None and svc.overview()["uses"] == {"signals": None, "portfolio": a["id"]}
    for bad in ({"khac": a["id"]}, {"signals": 999}, {"signals": True}, {}):
        with pytest.raises(ValueError):
            svc.set_uses(bad)


def test_limit(svc):
    for _ in range(MAX_SAVED):
        svc.create(RSI)
    with pytest.raises(ValueError, match="Tối đa"):
        svc.create(RSI)


def test_broken_file_is_empty(svc):
    with open(svc.path, "w", encoding="utf-8") as f:
        f.write("{hỏng")
    assert svc.overview()["items"] == []
    svc.create(RSI)  # ghi đè được
    with open(svc.path, encoding="utf-8") as f:
        assert json.load(f)["items"][0]["name"] == "Bộ lọc 1"


def test_saved_routes(app):
    c = app.test_client()
    assert c.get("/api/filters/saved").get_json()["items"] == []
    r = c.post("/api/filters/saved", json={"spec": RSI})
    assert r.status_code == 201
    first = r.get_json()["item"]["id"]
    r = c.post("/api/filters/saved", json={"spec": LIQ, "name": "Thanh khoản"})
    second = r.get_json()["item"]["id"]
    assert [x["name"] for x in r.get_json()["items"]] == ["Bộ lọc 1", "Thanh khoản"]
    assert c.post("/api/filters/saved", json={"spec": {"conditions": [{"id": "x"}]}}).status_code == 400
    r = c.put(f"/api/filters/saved/{first}", json={"name": "RSI"})
    assert r.status_code == 200 and r.get_json()["item"]["name"] == "RSI"
    r = c.put("/api/filters/saved/order", json={"ids": [second, first]})
    assert [x["id"] for x in r.get_json()["items"]] == [second, first]
    r = c.put("/api/filters/saved/uses", json={"portfolio": first})
    assert r.get_json()["uses"] == {"signals": None, "portfolio": first}
    assert c.put("/api/filters/saved/uses", json={"portfolio": 999}).status_code == 400
    assert c.delete(f"/api/filters/saved/{first}").get_json()["uses"]["portfolio"] is None
    assert c.delete(f"/api/filters/saved/{first}").status_code == 400


def test_run_saved_with_symbols(app, monkeypatch):
    calls = []

    def run(spec, live="auto", only=None, track=()):
        calls.append({"spec": spec, "live": live, "only": only, "track": track})
        return {"items": [], "tracked": {}}

    monkeypatch.setattr(filters, "run", run)
    c = app.test_client()
    fid = c.post("/api/filters/saved", json={"spec": LIQ}).get_json()["item"]["id"]
    r = c.post("/api/filter/run", json={"saved": fid, "symbols": ["hose:fpt", "VNM", "FPT"], "live": False})
    assert r.status_code == 200
    call = calls[-1]
    assert call["spec"]["conditions"][0]["id"] == "value_avg" and call["spec"]["name"].endswith("Bộ lọc 1")
    assert call["only"] == call["track"] == ["FPT", "VNM"] and call["live"] is False
    assert c.post("/api/filter/run", json={"saved": 999}).status_code == 400
    assert c.post("/api/filter/run", json={"saved": "a"}).status_code == 400
    assert c.post("/api/filter/run", json={"preset": "quality", "symbols": ["A B"]}).status_code == 400
    assert c.post("/api/filter/run", json={"preset": "quality", "symbols": ["X"] * 501}).status_code == 400


def test_pages_have_saved_filter_controls(app):
    c = app.test_client()
    html = c.get("/filter").get_data(as_text=True)
    assert 'id="fl-dlg"' in html and 'id="fl-saved-rows"' in html and 'id="fl-open-saved"' in html
    assert "css/filter.css" in html and "js/indicators/groups.js" in html  # tab Nhóm chỉ báo đọc nhóm của biểu đồ
    assert 'id="fl-to-signals"' not in html  # chọn bộ lọc cho trang Tín hiệu nằm trong popup (cột Tín hiệu)
    page = c.get("/quan-ly-danh-muc").get_data(as_text=True)
    assert 'id="pf-saved-filter"' in page
