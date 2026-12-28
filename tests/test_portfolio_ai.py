"""Test ô Trợ lý danh mục (services/portfolio_ai.py, API /api/portfolio/ai/... trong routes/portfolio.py). SQLite tạm, không mạng:
mô hình, trang chủ, đồng hồ tâm lý đều là bản giả.

Người dùng chốt 27/12/2026: một ô AI ở cột phải, dùng chung model với trợ lý biểu đồ, lời dặn riêng về quản trị rủi ro, quản lý
vốn, chiến lược, môi giới. Dữ liệu gửi mô hình chỉ gồm mã khách, mã cổ phiếu, ngành, số % và chữ tín hiệu do phần mềm sinh.
"""

import threading
import time

import pytest

from app import db
from app.models import AssistantChat, PortfolioTask
from app.services import assistant as A
from app.services import portfolio_ai as P
from app.services.assistant import AssistantService
from tests.test_assistant import FakeLlm
from tests.test_clients import JSON, make_app, post

MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"


class FakeHome:
    def __init__(self, error=None):
        self.error = error

    def story(self):
        if self.error:
            raise self.error
        return {
            "session": "2026-12-25", "live": False, "headline": "VN-Index tăng 2,0 điểm (+0,13%)",
            "kpis": [{"label": "VN-Index", "value": "1.573,14", "note": "+2,03 điểm (+0,13%)"}],
            "cards": [{"title": "Khối ngoại bán ròng lớn", "value": "−490 tỷ", "text": "Bằng khoảng 5% giá trị khớp lệnh HOSE."}],
            "outlook": {"price": 1573.14, "ma20": 1643.57,
                        "scenarios": [{"name": "Xấu", "range": "Dưới 1.556,44", "text": "Thủng đáy 20 phiên."}]},
        }


class FakeMood:
    def mood(self):
        return {"zone_names": {"fear": "Sợ hãi"}, "frames": {"mid": {"name": "Trung hạn", "gauges": [
            {"label": "VNINDEX", "score": 12.6, "zone": "fear"}]}}}


@pytest.fixture()
def app(tmp_path):
    app = make_app(tmp_path)
    app.extensions["home"] = FakeHome()
    app.extensions["market_mood"] = FakeMood()
    return app


def use(app, llm=None):
    svc = AssistantService({"nvidia": llm or FakeLlm(chunks=("### Việc hôm nay\n", "FPT chiếm 100%. Giảm 20%."))}, default_model=MODEL)
    app.extensions["assistant"] = svc
    return svc


def seed_client(c):
    """Khách KH9 giữ FPT với ghi chú, khối lượng, giá vốn dễ nhận ra để kiểm tra không lọt sang mô hình."""
    cid = post(c, "/api/clients", {"code": "KH9", "note": "SĐT 0909123456 anh Tuấn"}).get_json()["id"]
    r = post(c, f"/api/clients/{cid}/positions", {"symbol": "FPT", "qty": 12345, "avg_cost": 17321, "stop_loss": 18000,
                                                  "note": "bí mật xyz"})
    assert r.status_code == 201, r.get_json()
    post(c, f"/api/clients/{cid}/positions", {"symbol": "HPG", "qty": 700, "avg_cost": 15000})
    post(c, "/api/portfolio/notes/FPT", {"note": "ghi chú riêng abc"}, method="put")
    post(c, "/api/portfolio/tasks", {"title": "Gọi khách", "content": "việc kín 777", "client_id": cid})
    return cid


def wait_done(c, mid, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        msg = c.get(f"/api/portfolio/ai/messages/{mid}").get_json()
        if msg["status"] != "running":
            return msg
        time.sleep(0.02)
    raise AssertionError("câu trả lời không xong")


# ---------- Hàm lọc dữ liệu ----------

def test_context_sends_only_allowed_fields(app):
    c = app.test_client()
    cid = seed_client(c)
    with app.app_context():
        from app.services import clients
        board = clients.board()
        for scope in (cid, None):
            text = P.build_context(board, scope, story=FakeHome().story(), mood=FakeMood().mood())
            assert "KH9" in text and "FPT" in text and "Tỷ trọng" in text
            for secret in ("0909123456", "Tuấn", "bí mật xyz", "ghi chú riêng abc", "việc kín", "777",
                           "12.345", "12345", "17.321", "17321"):
                assert secret not in text, (scope, secret)
            assert "Chưa có dữ liệu: hồ sơ rủi ro" in text  # nói rõ phần trang không có, không để AI đoán
            assert "chưa nhập tiền" in text and "trần một mã 20%" in text and "Chế độ thị trường" in text
            assert "VN-Index 1.573,14 dưới MA20 1.643,57" in text and "VNINDEX 12,6 (Sợ hãi)" in text
        one = P.build_context(board, cid)
        assert "1 mã chưa đặt giá cắt lỗ (HPG)" in one  # cảnh báo do phần mềm tính (clients.board)
        assert "Ngành CNTT: chiếm 94,8% NAV, vượt trần một ngành 20,0%" in one  # 12.345 × 19.950 ÷ NAV chỉ gồm cổ phiếu
        assert "FPT: chiếm 94,8% NAV, vượt trần một mã 20,0%" in one and "Heat 9,3% NAV" in one
        assert "Mốc hỗ trợ:" in one


def test_context_notes_missing_market(app):
    with app.app_context():
        from app.services import clients
        text = P.build_context(clients.board(), None, market_notes=["số liệu phiên của trang chủ (HistoryError)"])
    assert "Thiếu: số liệu phiên của trang chủ (HistoryError)" in text


# ---------- Dò số trong câu trả lời ----------

def test_unverified_numbers():
    sources = ["FPT | 100% | −60,8% | +133,6% | ngày 25/12/2026 | VN-Index 1.573,14", P.PORTFOLIO_PROMPT]
    answer = ("### 1. Việc hôm nay\nFPT chiếm 100%, lỗ 61%, cách cắt lỗ 133,6%. VN-Index 1.573,14 điểm, phiên 25/12. "
              "Rủi ro mỗi cổ phiếu ít nhất 6,5%. Nên giảm 20% và giữ 2 câu hỏi; T+2. Khách 13546Q, VN30, MA20. Giá mục tiêu 52.300.")
    assert P.unverified(answer, sources) == ["20%", "52.300"]
    assert P.unverified("Ngày 24/12/2026 thị trường giảm 1.2%.", sources) == ["24/12/2026", "1.2%"]
    assert P.unverified("", sources) == []


# ---------- API ----------

def test_ai_chat_uses_own_prompt_and_stays_out_of_chart_history(app):
    llm = FakeLlm(chunks=("### Việc hôm nay\n", "FPT chiếm 100%. Giảm 37%.\n", "Bản nháp cho người tư vấn duyệt, không gửi thẳng cho khách."))
    use(app, llm)
    c = app.test_client()
    cid = seed_client(c)
    info = c.get("/api/portfolio/ai").get_json()
    assert info["enabled"] and info["default"] == MODEL and info["chats"] == []

    r = post(c, "/api/portfolio/ai/chats", {"scope": cid, "question": "Rà soát rủi ro danh mục của khách này hôm nay.", "model": MODEL})
    assert r.status_code == 201, r.get_json()
    chat = r.get_json()
    assert chat["ticker"] == f"DANHMUC:{cid}" and chat["title"].startswith("Khách KH9 · Rà soát")
    reply = wait_done(c, chat["messages"][-1]["id"])
    # FPT thật ra chiếm ~95% (khách còn HPG), 37% không có trong dữ liệu: cả hai bị đánh dấu (20% nay là trần một mã trong
    # ngữ cảnh nên không dùng làm số lạ)
    assert reply["status"] == "done" and reply["unverified"] == ["100%", "37%"]

    call = llm.calls[0]
    assert call["system"] == P.PORTFOLIO_PROMPT and call["system"] != A.SYSTEM_PROMPT
    sent = call["messages"][0]["content"]
    assert sent.startswith("NGỮ CẢNH (dữ liệu danh mục đã lọc") and "0909123456" not in sent and "bí mật xyz" not in sent

    # Hỏi tiếp: cùng lời dặn, cùng ngữ cảnh
    r = post(c, f"/api/portfolio/ai/chats/{chat['id']}/messages", {"content": "Vì sao phải giảm FPT?", "model": MODEL})
    assert r.status_code == 201
    wait_done(c, r.get_json()["messages"][-1]["id"])
    assert llm.calls[1]["system"] == P.PORTFOLIO_PROMPT and llm.calls[1]["messages"][0]["content"] == sent

    # Không lẫn vào trợ lý biểu đồ, không đọc được qua API của trang biểu đồ
    assert c.get("/api/assistant/chats").get_json()["items"] == []
    assert c.get(f"/api/assistant/chats/{chat['id']}").status_code == 404
    assert c.get(f"/api/assistant/messages/{reply['id']}").status_code == 404
    assert c.get(f"/api/assistant/messages/{reply['id']}/stream").status_code == 404
    assert post(c, f"/api/assistant/chats/{chat['id']}/messages", {"content": "hỏi"}).status_code == 404
    full = c.get(f"/api/portfolio/ai/chats/{chat['id']}").get_json()
    assert len(full["messages"]) == 4 and full["messages"][1]["unverified"] == ["100%", "37%"]
    assert [x["id"] for x in c.get("/api/portfolio/ai").get_json()["chats"]] == [chat["id"]]
    stream = c.get(f"/api/portfolio/ai/messages/{reply['id']}/stream").get_data(as_text=True)
    assert "event: end" in stream


def test_ai_chat_all_scope_and_errors(app):
    use(app)
    c = app.test_client()
    seed_client(c)
    r = post(c, "/api/portfolio/ai/chats", {"scope": "all", "question": "Khách nào cần xem trước?"})
    assert r.status_code == 201 and r.get_json()["ticker"] == "DANHMUC:ALL"
    assert "Toàn bộ danh mục: 1 khách" in r.get_json()["context"]
    wait_done(c, r.get_json()["messages"][-1]["id"])
    assert post(c, "/api/portfolio/ai/chats", {"scope": 999, "question": "x"}).status_code == 400
    assert post(c, "/api/portfolio/ai/chats", {"scope": "all", "question": "  "}).status_code == 400
    assert post(c, "/api/portfolio/ai/chats", {"scope": True, "question": "x"}).status_code == 400


def test_ai_market_source_down_still_answers(app):
    from app.services.history import HistoryError

    app.extensions["home"] = FakeHome(error=HistoryError("vndirect down"))
    use(app)
    c = app.test_client()
    seed_client(c)
    r = post(c, "/api/portfolio/ai/chats", {"scope": "all", "question": "Rà soát rủi ro"})
    assert r.status_code == 201
    assert "Thiếu: số liệu phiên của trang chủ (HistoryError)" in r.get_json()["context"]
    wait_done(c, r.get_json()["messages"][-1]["id"])


def test_ai_disabled_without_keys(app):
    app.extensions["assistant"] = AssistantService({"nvidia": None, "gemini": None})
    c = app.test_client()
    seed_client(c)
    assert c.get("/api/portfolio/ai").get_json()["enabled"] is False
    r = post(c, "/api/portfolio/ai/chats", {"scope": "all", "question": "Rà soát"})
    assert r.status_code == 503 and "NVIDIA_API_KEY" in r.get_json()["error"]


def test_ai_needs_login_when_password_set(tmp_path):
    app = make_app(tmp_path, password="mat-khau")
    use(app)
    c = app.test_client()
    assert c.get("/api/portfolio/ai").status_code == 401
    assert post(c, "/api/portfolio/ai/chats", {"scope": "all", "question": "x"}).status_code == 401


def test_page_has_ai_box_above_tasks(app):
    html = app.test_client().get("/quan-ly-danh-muc").get_data(as_text=True)
    assert html.index('id="pf-ai"') < html.index('id="pf-tasks-h"')
    assert "assistant-core.js" in html and 'id="pf-ai-model"' in html
    assert 'data-tab="ai"' not in html  # chỉ một ô AI, không có tab Trợ lý AI (người dùng chốt 27/12/2026)
    # bố cục gọn (người dùng yêu cầu 27/12/2026): phạm vi hỏi nằm trong ô gõ; bỏ Cuộc mới, Lịch sử, hỏi nhanh, dòng nhắc
    form = html[html.index('id="pf-ai-form"'):html.index("</form>", html.index('id="pf-ai-form"'))]
    assert 'id="pf-ai-scope"' in form and 'id="pf-ai-send"' in form
    for gone in ('id="pf-ai-new"', 'id="pf-ai-history"', 'id="pf-ai-quick"', "Không gõ tên, số điện thoại"):
        assert gone not in html
