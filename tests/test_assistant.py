"""Trợ lý AI: client NVIDIA/Gemini (luồng giả), dựng ngữ cảnh, chạy nền, lưu lịch sử, API. Không gọi mạng, SQLite tạm."""

import json
import re
import time

import pytest

from app import create_app, db
from app.config import Config
from app.models import AssistantChat, AssistantMessage, Fundamental, Symbol
from app.services import assistant as svc_mod
from app.services.assistant import AssistantService, build_context, build_messages, clean_view, num
from app.services.llm import GeminiClient, LlmError, NvidiaClient, ThinkFilter
from app.services.history import HistoryError
from app.services.tradingview import TradingViewError

DAY = 86400
T0 = 1766361600  # 22/12/2025 00:00 UTC


class FakeResp:
    def __init__(self, lines):
        self.lines = lines
        self.closed = False

    def iter_lines(self):
        yield from self.lines

    def close(self):
        self.closed = True


def sse(obj):
    return ("data: " + json.dumps(obj, ensure_ascii=False)).encode("utf-8")


# ---------- llm.py ----------

def test_nvidia_stream_decodes_utf8_and_skips_reasoning(monkeypatch):
    client = NvidiaClient("k", "https://x/v1/")
    sent = {}
    resp = FakeResp([
        b": keep-alive",
        sse({"choices": [{"delta": {"reasoning_content": "nháp"}}]}),
        sse({"choices": [{"delta": {"content": "Xu hướng "}}]}),
        "data: {hỏng".encode("utf-8"),
        sse({"choices": [{"delta": {"content": "tăng"}}]}),
        b"data: [DONE]",
        sse({"choices": [{"delta": {"content": "không đọc tới"}}]}),
    ])

    def fake_post(url, headers, payload):
        sent.update(url=url, headers=headers, payload=payload)
        return resp

    monkeypatch.setattr(client, "_post", fake_post)
    extra = {"chat_template_kwargs": {"enable_thinking": False}}
    out = "".join(client.stream("m", "dặn", [{"role": "user", "content": "hỏi"}], max_tokens=100, extra=extra))
    assert out == "Xu hướng tăng"
    assert sent["payload"]["chat_template_kwargs"] == {"enable_thinking": False}
    assert sent["url"] == "https://x/v1/chat/completions"
    assert sent["headers"]["Authorization"] == "Bearer k"
    assert sent["payload"]["messages"][0] == {"role": "system", "content": "dặn"}
    assert sent["payload"]["stream"] is True and sent["payload"]["max_tokens"] == 100
    assert resp.closed


def test_think_filter_strips_tags_split_across_chunks():
    f = ThinkFilter()
    parts = ["Chào <th", "ink>suy nghĩ</thi", "nk>\nKết luận", " <", "b>"]
    assert "".join(f.feed(p) for p in parts) + f.flush() == "Chào Kết luận <b>"


def test_gemini_stream_maps_roles_and_skips_thoughts(monkeypatch):
    client = GeminiClient("g", "https://g/v1beta")
    sent = {}
    resp = FakeResp([
        sse({"candidates": [{"content": {"parts": [{"text": "đang nghĩ", "thought": True}]}}]}),
        sse({"candidates": [{"content": {"parts": [{"text": "Hỗ trợ "}, {"text": "98.000"}]}}]}),
    ])

    def fake_post(url, headers, payload):
        sent.update(url=url, headers=headers, payload=payload)
        return resp

    monkeypatch.setattr(client, "_post", fake_post)
    msgs = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}, {"role": "user", "content": "c"}]
    assert "".join(client.stream("gemini-x", "dặn", msgs, max_tokens=10)) == "Hỗ trợ 98.000"
    assert sent["url"] == "https://g/v1beta/models/gemini-x:streamGenerateContent?alt=sse"
    assert sent["headers"] == {"x-goog-api-key": "g"}
    assert [c["role"] for c in sent["payload"]["contents"]] == ["user", "model", "user"]
    assert sent["payload"]["systemInstruction"]["parts"][0]["text"] == "dặn"


def test_gemini_block_and_midstream_error_raise():
    client = GeminiClient("g", "https://g")
    client._post = lambda *a: FakeResp([sse({"promptFeedback": {"blockReason": "SAFETY"}})])
    with pytest.raises(LlmError, match="từ chối"):
        list(client.stream("m", "s", [{"role": "user", "content": "x"}]))
    client._post = lambda *a: FakeResp([sse({"error": {"message": "quota"}})])
    with pytest.raises(LlmError, match="quota"):
        list(client.stream("m", "s", [{"role": "user", "content": "x"}]))


def test_http_error_becomes_llm_error_with_hint(monkeypatch):
    class Resp:
        status_code = 429
        text = ""

        def json(self):
            return [{"error": {"code": 429, "message": "You exceeded your current quota"}}]

        def close(self):
            pass

    monkeypatch.setattr("app.services.llm.requests.post", lambda *a, **k: Resp())
    with pytest.raises(LlmError) as exc:
        list(GeminiClient("g", "https://g").stream("m", "s", [{"role": "user", "content": "x"}]))
    assert "429" in str(exc.value) and "hết hạn mức" in str(exc.value) and "exceeded" in str(exc.value)


# ---------- Ngữ cảnh ----------

def candles(n, start=95000.0, step=100.0):
    return [[T0 + i * DAY, start + i * step, start + i * step + 500, start + i * step - 500, start + i * step + 200, 1_000_000 + i]
            for i in range(n)]


def test_num_uses_vietnamese_separators():
    assert num(98500) == "98.500"
    assert num(1234.5, 2) == "1.234,50"
    assert num(None) == "—"


def test_clean_view_validates_and_caps():
    view = clean_view({"res": "D", "candles": candles(300), "indicators": [{"name": "RSI", "value": 55.5, "prev": "x"}],
                       "quote": {"price": 98500, "bad": 1, "ref": "1"}})
    assert len(view["candles"]) == svc_mod.MAX_VIEW_CANDLES
    assert view["indicators"] == [{"name": "RSI", "value": 55.5, "prev": None}]
    assert view["quote"] == {"price": 98500}
    assert clean_view(None)["candles"] == []
    for bad in ({"res": "X1"}, {"candles": "abc"}, {"candles": [[1, 2, 3]]}, {"indicators": [{"value": 1}]}, []):
        with pytest.raises(ValueError):
            clean_view(bad)


def test_outlook_rows_reach_the_context():
    rows = [{"label": f"Dòng {k}", "text": "x"} for k in range(svc_mod.MAX_OUTLOOK_ROWS + 3)]
    view = clean_view({"res": "D", "candles": candles(60), "outlook": [{"label": "", "text": "bỏ"}, *rows]})
    assert len(view["outlook"]) == svc_mod.MAX_OUTLOOK_ROWS - 1  # cắt trước, rồi mới bỏ dòng không nhãn
    assert clean_view({"outlook": "abc"})["outlook"] == []
    view = clean_view({"res": "D", "candles": candles(60),
                       "outlook": [{"label": "Hướng gộp 10 phiên", "text": "nghiêng tăng, tổng +3 trên thang −6 tới +6"}]})
    text = build_context("HOSE:FPT", view, now=T0 + 59 * DAY)
    assert "### Hướng gộp StockBoard" in text and "đúng chiều khoảng 50%" in text
    assert "- Hướng gộp 10 phiên: nghiêng tăng, tổng +3 trên thang −6 tới +6" in text
    assert "### Hướng gộp StockBoard" not in build_context("HOSE:FPT", clean_view({"candles": candles(60)}), now=T0 + 59 * DAY)


def test_learned_row_and_its_rule_reach_the_model():
    row = {"label": "Học máy (chạm ±1 ATR trước, 10 phiên)",
           "text": "tin cao: nghiêng chạm 27.300 (+1 ATR) trước 25.100 (−1 ATR), xác suất mô hình 66%; nhóm tin cao đo ngoài mẫu đúng 58.1/100"}
    text = build_context("HOSE:FPT", clean_view({"res": "D", "candles": candles(60), "outlook": [row]}), now=T0 + 59 * DAY)
    assert "- Học máy (chạm ±1 ATR trước, 10 phiên): tin cao: nghiêng chạm 27.300" in text
    assert "dòng Học máy ghi số đo riêng" in text
    assert "Dòng \"Học máy\"" in svc_mod.SYSTEM_PROMPT and "1 lần sai" in svc_mod.SYSTEM_PROMPT
    assert "bộ lọc khung lớn chặn" in svc_mod.SYSTEM_PROMPT
    assert "mỗi phương pháp một phiếu, không xếp hạng" in svc_mod.SYSTEM_PROMPT and "gấp đôi" not in svc_mod.SYSTEM_PROMPT


def test_build_context_stock_in_dong_with_utc_dates():
    view = clean_view({"res": "D", "candles": candles(60), "indicators": [{"name": "SMA 20", "value": 98123.4, "prev": 98000},
                                                                          {"name": "RSI", "value": 61.237}],
                       "quote": {"price": 101200, "change_pct": 1.5, "ref": 99700, "ceiling": 106600, "floor": 92800,
                                 "time": (T0 + 59 * DAY + 3 * 3600) * 1000}})
    text = build_context("HOSE:FPT", view, info={"type": "stock", "pe": 18.2, "high_52w": 130000},
                         stored={"name": "CTCP FPT", "group": "Công nghệ", "fundamentals": {"roe": 25.1, "pb": None}},
                         now=T0 + 59 * DAY)
    assert "HOSE:FPT — CTCP FPT" in text and "đơn vị giá: đồng" in text and "Nhóm ngành: Công nghệ" in text
    assert "**101.200 đồng**" in text and "lúc 10:00:00" in text  # 03:00 UTC = 10:00 giờ VN
    assert "SMA 20: 98.123 (nến trước 98.000)" in text and "RSI: 61,24" in text
    assert "ROE +25,10%" in text and "P/B" not in text
    assert "từ 22/12/2025 đến 19/02/2026" in text
    assert "19/02/2026 | 100.900 | 101.400 | 100.400 | 101.100 | 1,00 triệu" in text  # nến thứ 60: 95.000 + 59 × 100
    assert "P/E (TTM) 18,20" in text


def test_build_context_sector_index_keeps_points_and_lists_members():
    view = clean_view({"res": "W", "candles": [[T0, 101.5, 103.25, 100.1, 102.75, 5e6]]})
    text = build_context("NGANH:BDS_TM", view, info={"type": "index", "members": ["VHM", "KDH"], "price": 102.75},
                         stored={"name": "Chỉ số nhóm ngành BĐS_TM", "group": "BĐS_TM"}, now=T0)
    assert "chỉ số nhóm ngành do StockBoard tự tính" in text and "đơn vị giá: điểm" in text
    assert "Mã thành phần (2): VHM, KDH" in text
    assert "22/12/2025 | 101,50 | 103,25 | 100,10 | 102,75" in text  # điểm, không nhân 1000


def test_build_context_intraday_bars_in_vietnam_time():
    view = clean_view({"res": "60", "candles": [[T0 + 2 * 3600, 1, 2, 0.5, 1.5, 10]]})
    assert "22/12/2025 09:00 |" in build_context("HOSE:FPT", view, now=T0)


def test_build_messages_context_first_and_merges_unanswered():
    history = [("user", "Phân tích FPT khung Ngày", "done"), ("assistant", "Bài 1", "done"),
               ("user", "Hỏi 2", "done"), ("assistant", "", "error"), ("user", "Hỏi 3", "done")]
    msgs = build_messages("NGỮ", history)
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert msgs[0]["content"].startswith("NGỮ CẢNH") and "NGỮ" in msgs[0]["content"]
    assert msgs[2]["content"] == "Hỏi 2\n\nHỏi 3"


# ---------- Dịch vụ + API (SQLite tạm, mô hình giả) ----------

class FakeLlm:
    def __init__(self, chunks=("### Tóm tắt\n", "Giá trên **SMA 20**."), error=None, gate=None, usage=None):
        self.chunks, self.error, self.gate, self.usage = chunks, error, gate, usage
        self.calls = []

    def stream(self, model, system, messages, max_tokens=2048, extra=None, usage=None):
        self.calls.append({"model": model, "system": system, "messages": messages, "extra": extra})
        if usage is not None and self.usage:
            usage.update(self.usage)
        for c in self.chunks:
            if self.gate is not None:
                self.gate.wait(5)
            yield c
        if self.error:
            raise LlmError(self.error)


class FakeTV:
    def symbol(self, ticker):
        if ticker == "HOSE:BOOM":
            raise TradingViewError("tv down")
        return {"ticker": ticker, "symbol": ticker.split(":")[1], "type": "stock", "price": 98500, "change_pct": 1.2}


class FakeHistory:
    """Nến ngày VNINDEX cho phần thị trường chung: 30 phiên cùng ngày với candles(30), điểm, không nhân 1000."""

    def __init__(self, error=None):
        self.error, self.calls = error, []

    def candles(self, symbol, resolution="D", start=None, end=None, *, is_index=False, adjusted=True):
        self.calls.append((symbol, resolution, is_index))
        if self.error:
            raise HistoryError(self.error)
        rows = [{"time": T0 + i * DAY, "open": 1500.0 + i, "high": 1505.0 + i, "low": 1495.0 + i, "close": 1500.0 + i,
                 "volume": 1e8} for i in range(30)]
        return {"candles": rows, "adjusted": False, "adjustable": False}


@pytest.fixture
def app(tmp_path):
    cfg = type("TestConfig", (Config,), {
        "DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "t.db"), "VPS_ENABLED": False, "DNSE_API_KEY": "",
        "NVIDIA_API_KEY": "", "GEMINI_API_KEY": "",
    })
    app = create_app(cfg)
    app.config["TESTING"] = True
    app.extensions["tradingview"] = FakeTV()
    app.extensions["history"] = FakeHistory()  # test không gọi VNDirect thật
    with app.app_context():
        db.create_all()
        db.session.add(Symbol(ticker="HOSE:FPT", symbol="FPT", exchange="HOSE", name="CTCP FPT", group_name="Công nghệ"))
        db.session.add(Fundamental(ticker="HOSE:FPT", roe=25.0))
        db.session.commit()
    return app


def use(app, **clients):
    svc = AssistantService(clients, default_model="nvidia/nemotron-3.5-super-vl-120b-a12b")
    app.extensions["assistant"] = svc
    return svc


def wait_done(client, message_id, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        msg = client.get(f"/api/assistant/messages/{message_id}").get_json()
        if msg["status"] != "running":
            return msg
        time.sleep(0.02)
    raise AssertionError("câu trả lời không xong")


VIEW = {"res": "D", "candles": candles(30), "indicators": [{"name": "RSI", "value": 55}]}


def test_disabled_without_keys(app):
    c = app.test_client()
    assert app.extensions["assistant"].public()["enabled"] is False
    r = c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": VIEW})
    assert r.status_code == 503 and "NVIDIA_API_KEY" in r.get_json()["error"]
    html = c.get("/symbol/HOSE:FPT").get_data(as_text=True)
    assert "ai-fab" not in html and "assistant.js" not in html
    assert 'data-side="ai"' not in html  # thanh bên phải không có mục Trợ lý AI


def test_symbol_page_includes_assistant_when_enabled(app):
    use(app, gemini=FakeLlm())
    html = app.test_client().get("/symbol/HOSE:FPT").get_data(as_text=True)
    assert "assistant.js" in html and "gemini-3.5-flash-lite" in html
    assert "nemotron" not in html  # không có khóa NVIDIA: không hiện model NVIDIA
    # Trợ lý sau Thông tin, Theo dõi, Tín hiệu, Hàng hóa; Tin tức ngay dưới Trợ lý (người dùng yêu cầu 26/12/2026)
    sides = re.findall(r'data-side="(\w+)"', html)
    assert sides == ["info", "watch", "signal", "goods", "ai", "news"]


def test_new_chat_runs_in_background_and_saves_history(app):
    import threading

    gate = threading.Event()  # giữ mô hình lại: phản hồi POST phải tới trước khi câu trả lời xong
    llm = FakeLlm(gate=gate)
    use(app, nvidia=llm)
    c = app.test_client()
    r = c.post("/api/assistant/chats", json={"ticker": "hose:fpt", "view": VIEW})
    assert r.status_code == 201
    chat = r.get_json()
    assert chat["ticker"] == "HOSE:FPT" and chat["title"] == "FPT · Ngày"
    user, reply = chat["messages"]
    assert user["content"] == "Phân tích FPT khung Ngày" and reply["status"] == "running"
    assert "CTCP FPT" in chat["context"] and "Nhóm ngành: Công nghệ" in chat["context"] and "ROE +25,00%" in chat["context"]
    assert c.get(f"/api/assistant/messages/{reply['id']}").get_json()["status"] == "running"

    gate.set()
    done = wait_done(c, reply["id"])
    assert done["status"] == "done" and done["content"] == "### Tóm tắt\nGiá trên **SMA 20**."
    assert done["ticker"] == "HOSE:FPT" and done["model_name"] == "Nemotron 3.5 Super 120B"
    sent = llm.calls[0]
    assert sent["model"] == "nvidia/nemotron-3.5-super-vl-120b-a12b"
    assert sent["extra"] == {"chat_template_kwargs": {"enable_thinking": False}}  # Nemotron: tắt bước suy nghĩ
    assert sent["messages"][0]["content"].startswith("NGỮ CẢNH") and "98.500 đồng" in sent["messages"][0]["content"]
    with app.app_context():
        assert db.session.get(AssistantMessage, reply["id"]).content.endswith("SMA 20**.")

    # Hỏi tiếp: dùng lại ngữ cảnh, gửi kèm câu trả lời trước.
    r = c.post(f"/api/assistant/chats/{chat['id']}/messages", json={"content": "Kháng cự?", "model": "nvidia/nemotron-3-ultra-550b-a55b"})  # đổi model giữa chat
    assert r.status_code == 201
    second = r.get_json()["messages"][1]
    wait_done(c, second["id"])
    roles = [m["role"] for m in llm.calls[1]["messages"]]
    assert roles == ["user", "assistant", "user"] and llm.calls[1]["messages"][2]["content"] == "Kháng cự?"

    full = c.get(f"/api/assistant/chats/{chat['id']}").get_json()
    assert [m["role"] for m in full["messages"]] == ["user", "assistant", "user", "assistant"]
    items = c.get("/api/assistant/chats?ticker=HOSE:FPT").get_json()["items"]
    assert items[0]["id"] == chat["id"] and items[0]["count"] == 4 and items[0]["preview"].startswith("### Tóm tắt")
    assert c.get("/api/assistant/chats?q=kháng").get_json()["items"][0]["id"] == chat["id"]
    assert c.get("/api/assistant/chats?q=không có chữ này").get_json()["items"] == []
    assert c.get("/api/assistant/chats?ticker=HOSE:VCB").get_json()["items"] == []


def test_first_prompt_asks_full_analysis_only_for_the_analysis_request():
    full = svc_mod.first_prompt("NGỮ", "Phân tích FPT khung Ngày")
    assert "YÊU CẦU: Phân tích FPT khung Ngày." in full and svc_mod.FIRST_REQUEST in full
    assert svc_mod.FIRST_REQUEST in svc_mod.first_prompt("NGỮ", "Phân tích Bất động sản khung Tuần")
    free = svc_mod.first_prompt("NGỮ", "Vùng 95.000 có phải hỗ trợ mạnh không?")
    assert "CÂU HỎI: Vùng 95.000 có phải hỗ trợ mạnh không?" in free
    assert svc_mod.FREE_REQUEST in free and svc_mod.FIRST_REQUEST not in free
    assert free.startswith("NGỮ CẢNH") and "NGỮ" in free
    assert svc_mod.FIRST_REQUEST not in svc_mod.first_prompt("NGỮ", "Phân tích khối lượng giúp tôi")


def test_typed_question_opens_a_free_chat_with_the_chart_context(app):
    llm = FakeLlm()
    use(app, nvidia=llm)
    c = app.test_client()
    question = "Khối lượng hôm nay có bất thường không?"
    r = c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": VIEW, "content": f"  {question}  "})
    assert r.status_code == 201
    chat = r.get_json()
    user, reply = chat["messages"]
    assert user["content"] == question and chat["title"] == "FPT · Ngày" and "CTCP FPT" in chat["context"]
    wait_done(c, reply["id"])
    first = llm.calls[0]["messages"][0]["content"]
    assert first.startswith("NGỮ CẢNH") and "98.500 đồng" in first  # vẫn gửi kèm số liệu biểu đồ
    assert f"CÂU HỎI: {question}" in first and svc_mod.FIRST_REQUEST not in first

    # Hỏi tiếp: tin đầu dựng lại từ câu đã lưu, vẫn là câu hỏi tự do.
    second = c.post(f"/api/assistant/chats/{chat['id']}/messages", json={"content": "Còn RSI?"}).get_json()["messages"][1]
    wait_done(c, second["id"])
    again = llm.calls[1]["messages"]
    assert f"CÂU HỎI: {question}" in again[0]["content"] and again[2]["content"] == "Còn RSI?"

    assert c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": VIEW, "content": "   "}).status_code == 400
    assert c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": VIEW, "content": 5}).status_code == 400
    long = c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": VIEW, "content": "x" * 2001})
    assert long.status_code == 400 and "2000" in long.get_json()["error"]
    assert len(llm.calls) == 2  # câu hỏi sai không gọi mô hình


def test_stream_sends_snapshot_deltas_and_end(app):
    import threading

    gate = threading.Event()
    use(app, nvidia=FakeLlm(chunks=("A", "B"), gate=gate))
    c = app.test_client()
    reply = c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": VIEW}).get_json()["messages"][1]
    gate.set()
    body = c.get(f"/api/assistant/messages/{reply['id']}/stream").get_data(as_text=True)
    events = [(b.split("\n")[0][7:], json.loads(b.split("\n")[1][6:])) for b in body.split("\n\n") if b.startswith("event:")]
    assert events[0][0] in ("snapshot", "end")
    assert events[-1][0] == "end" and events[-1][1]["status"] == "done" and events[-1][1]["content"] == "AB"
    text = "".join(e[1]["text"] for e in events if e[0] in ("snapshot", "delta"))
    assert text in ("", "AB")
    # Đã xong từ trước: gửi "end" ngay.
    again = c.get(f"/api/assistant/messages/{reply['id']}/stream").get_data(as_text=True)
    assert "event: end" in again and '"content": "AB"' in again


def test_model_error_is_saved_as_error(app):
    use(app, gemini=FakeLlm(chunks=("nửa chừng",), error="Gemini báo lỗi 429 (hết hạn mức gọi)"))
    c = app.test_client()
    r = c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "model": "gemini-3.5-flash-lite", "view": VIEW})
    done = wait_done(c, r.get_json()["messages"][1]["id"])
    assert done["status"] == "error" and "429" in done["error"] and done["content"] == "nửa chừng"


def test_validation_errors(app):
    use(app, nvidia=FakeLlm())
    c = app.test_client()
    assert c.post("/api/assistant/chats", json={"ticker": "FPT", "view": VIEW}).status_code == 400
    assert c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "model": "gpt-x", "view": VIEW}).status_code == 400
    r = c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "model": "gemini-3.5-flash-lite", "view": VIEW})
    assert r.status_code == 400 and "Google Gemini" in r.get_json()["error"]  # có model nhưng chưa có khóa Gemini
    assert c.post("/api/assistant/chats", data="x", content_type="text/plain").status_code == 400
    assert c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": {"candles": "x"}}).status_code == 400
    assert c.post("/api/assistant/chats/999/messages", json={"content": "hi"}).status_code == 404
    assert c.get("/api/assistant/chats/999").status_code == 404
    assert c.get("/api/assistant/messages/999").status_code == 404
    assert c.get("/api/assistant/messages/999/stream").status_code == 404


def test_tradingview_failure_is_written_into_context(app):
    use(app, nvidia=FakeLlm())
    r = app.test_client().post("/api/assistant/chats", json={"ticker": "HOSE:BOOM", "view": VIEW})
    assert r.status_code == 201 and "không lấy được thông tin mã từ TradingView" in r.get_json()["context"]


def test_busy_limit_and_one_question_at_a_time(app):
    import threading

    gate = threading.Event()
    svc = use(app, nvidia=FakeLlm(gate=gate))
    svc.max_running = 1
    c = app.test_client()
    first = c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": VIEW}).get_json()
    assert c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": VIEW}).status_code == 503
    r = c.post(f"/api/assistant/chats/{first['id']}/messages", json={"content": "tiếp"})
    assert r.status_code == 400 and "đang trả lời" in r.get_json()["error"]
    gate.set()
    wait_done(c, first["messages"][1]["id"])
    assert c.post(f"/api/assistant/chats/{first['id']}/messages", json={"content": "tiếp"}).status_code == 201


def test_message_left_running_by_restart_becomes_error(app):
    use(app, nvidia=FakeLlm())
    with app.app_context():
        chat = AssistantChat(ticker="HOSE:FPT", title="FPT · Ngày", context="x")
        db.session.add(chat)
        db.session.flush()
        msg = AssistantMessage(chat_id=chat.id, role="assistant", content="", status="running")
        db.session.add(msg)
        db.session.commit()
        mid = msg.id
    data = app.test_client().get(f"/api/assistant/messages/{mid}").get_json()
    assert data["status"] == "error" and "khởi động lại" in data["error"]


def test_new_chat_adds_vnindex_for_daily_frame_only(app):
    use(app, nvidia=FakeLlm())
    c = app.test_client()
    ctx = c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": VIEW}).get_json()["context"]
    assert "### Thị trường chung (VNINDEX" in ctx and "VNINDEX phiên 20/01/2026: 1.529,00 điểm" in ctx
    assert "So với VNINDEX (chỉ tính 30 phiên có ở cả hai" in ctx and "20 phiên mã" in ctx
    assert app.extensions["history"].calls == [("VNINDEX", "D", True)]

    weekly = c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": {**VIEW, "res": "W"}}).get_json()["context"]
    assert "chỉ so với VNINDEX ở khung Ngày" in weekly and len(app.extensions["history"].calls) == 1

    app.extensions["history"] = FakeHistory(error="HTTP 503")
    broken = c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": VIEW}).get_json()["context"]
    assert "không lấy được VNINDEX từ VNDirect (HTTP 503)" in broken  # nguồn lỗi: ghi vào ngữ cảnh, không im lặng


def test_system_prompt_carries_wyckoff_rules(app):
    llm = FakeLlm()
    use(app, nvidia=llm)
    c = app.test_client()
    reply = c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": VIEW}).get_json()["messages"][1]
    wait_done(c, reply["id"])
    system = llm.calls[0]["system"]
    assert "PHƯƠNG PHÁP WYCKOFF" in system and "Cấu trúc Wyckoff" in system and "chưa xác định" in system
    assert "PHƯƠNG PHÁP PRICE ACTION" in system and "không có thiết lập" in system and "KHÔNG tự nó là tín hiệu đảo chiều" in system
    assert "TỔNG HỢP HƯỚNG GIÁ" in system and "đúng chiều khoảng 50%" in system
    assert "không phải lệnh" in system and "không ra lệnh mua hay bán" in system


# ---------- Model dự phòng (31/12/2026: khóa NVIDIA bị 403, mọi câu hỏi đều lỗi) ----------

class RejectedLlm(FakeLlm):
    def __init__(self, status=403, chunks=()):
        super().__init__(chunks=chunks)
        self.status = status

    def stream(self, *args, **kwargs):
        yield from super().stream(*args, **kwargs)
        raise LlmError(f"NVIDIA báo lỗi {self.status}", self.status)


def test_rejected_model_falls_back_and_says_so(app):
    nvidia, gemini = RejectedLlm(), FakeLlm()
    svc = use(app, nvidia=nvidia, gemini=gemini)
    c = app.test_client()
    chat = c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": VIEW}).get_json()
    done = wait_done(c, chat["messages"][1]["id"])
    assert done["status"] == "done" and done["model"] == "gemini-3.5-flash-lite"  # ghi model thật đã trả lời
    assert "Nemotron 3.5 Super 120B không trả lời được" in done["note"] and "403" in done["note"]
    public = svc.public()
    assert public["default"] == "gemini-3.5-flash-lite"  # model mặc định đang lỗi thì không mời chọn nữa
    assert {m["id"]: bool(m["problem"]) for m in public["models"]}["nvidia/nemotron-3.5-super-vl-120b-a12b"]


def test_no_fallback_after_text_and_first_error_kept(app):
    nvidia, gemini = RejectedLlm(500, chunks=("Đang viết dở",)), FakeLlm()
    use(app, nvidia=nvidia, gemini=gemini)
    c = app.test_client()
    chat = c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": VIEW}).get_json()
    done = wait_done(c, chat["messages"][1]["id"])
    assert done["status"] == "error" and done["content"] == "Đang viết dở" and not gemini.calls

    use(app, nvidia=RejectedLlm(403), gemini=RejectedLlm(429))  # mọi model lỗi: báo lỗi của model đã chọn
    chat = c.post("/api/assistant/chats", json={"ticker": "HOSE:FPT", "view": VIEW}).get_json()
    done = wait_done(c, chat["messages"][1]["id"])
    assert done["status"] == "error" and "403" in done["error"]
