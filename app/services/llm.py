"""Nơi duy nhất gọi mô hình ngôn ngữ cho trợ lý AI: NVIDIA (API kiểu OpenAI) và Gemini (API gốc của Google).

Hai client có cùng một hàm:
    stream(model, system, messages, max_tokens, extra, usage) -> từng đoạn chữ (str) ngay khi mô hình viết ra; usage (dict, tùy
    chọn) được điền {prompt, output, total} số token nếu mô hình báo (hạn mức token mỗi tài khoản, services/ai_quota.py)
messages: [{"role": "user" | "assistant", "content": str}]; system: lời dặn của trợ lý; extra: trường thêm vào thân yêu cầu
(params của model trong MODELS, services/assistant.py).
Lỗi mạng, khóa sai, hết hạn mức... đều thành LlmError với lời báo tiếng Việt để hiện cho người dùng.

Đo ngày 23/12/2026 với khóa của dự án (gói miễn phí), câu hỏi thật kèm ngữ cảnh ~4.500 ký tự:
- Nemotron là model suy nghĩ trước khi viết: để mặc định thì nemotron-3-ultra-550b-a55b suy nghĩ hết 2.048 token trong
  333 giây mà chưa viết chữ nào. Tắt bằng chat_template_kwargs.enable_thinking = false ("/no_think" và
  reasoning_effort không có tác dụng). Khi đã tắt: nemotron-3.5-super-vl-120b-a12b chữ đầu ~1 giây, xong ~19 giây;
  nemotron-3-ultra-550b-a55b chữ đầu ~55 giây, quá 200 giây chưa xong.
- kimi-k3.1-pro, qwen4-35b-a3b, glm-5.3-flash, minimax-m3.1-flash, step-5-preview: không trả lời sau 150 giây nên
  không có trong danh sách chọn.
- Gemini 3.5 Flash-Lite, 3.1 Flash-Lite: ~2 giây. Gemini 3.8 Flash: suy nghĩ ~60 giây. Bản Pro: 429 hết hạn mức.
- SSE của NVIDIA không ghi charset: phải tự giải mã UTF-8. Để requests tự đoán thì ra ISO-8859-1, vỡ hết tiếng Việt.
"""

import json

import requests

CONNECT_TIMEOUT = 10  # giây: chỉ phần mở kết nối; chờ chữ dùng timeout của client (mô hình suy nghĩ lâu)
TEMPERATURE = 0.4  # thấp: phân tích bám số liệu, ít bay bổng
# Gemini tính cả phần suy nghĩ vào maxOutputTokens: chừa thêm chỗ, nếu không câu trả lời bị cắt giữa chừng.
GEMINI_THINKING_ROOM = 8192

STATUS_HINTS = {
    401: "khóa API sai hoặc đã hết hạn",
    403: "khóa API không được dùng model này",
    404: "model không còn hoặc sai tên",
    429: "hết hạn mức gọi, thử lại sau hoặc chọn model khác",
    500: "máy chủ của mô hình lỗi",
    503: "model đang quá tải, thử lại sau",
}


class LlmError(Exception):
    """Gọi mô hình thất bại. Lời báo đã là tiếng Việt, hiện thẳng cho người dùng. status: mã HTTP nếu máy chủ của mô hình có trả lời."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def _sse_data(lines):
    """Phần sau `data:` của từng dòng SSE, giải mã UTF-8."""
    for raw in lines:
        if not raw:
            continue
        line = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw
        if line.startswith("data:"):
            yield line[5:].strip()


def _error_text(resp):
    """Lời báo lỗi trong thân phản hồi (NVIDIA: {"detail"} hoặc {"error"}, Gemini: [{"error": {"message"}}])."""
    try:
        body = resp.json()
    except ValueError:
        return (resp.text or "").strip()[:200]
    if isinstance(body, list) and body:
        body = body[0]
    if not isinstance(body, dict):
        return str(body)[:200]
    err = body.get("error")
    if isinstance(err, dict):
        err = err.get("message")
    return str(err or body.get("detail") or body.get("message") or body)[:200]


def _partial(text, tag):
    """Số ký tự cuối của text trùng phần đầu của tag: thẻ có thể bị cắt đôi giữa hai đoạn chữ."""
    for n in range(min(len(tag) - 1, len(text)), 0, -1):
        if tag.startswith(text[-n:]):
            return n
    return 0


class ThinkFilter:
    """Bỏ đoạn <think>...</think> mà vài model viết thẳng vào câu trả lời (phần nháp, người dùng không cần đọc)."""

    OPEN, CLOSE = "<think>", "</think>"

    def __init__(self):
        self._buf = ""
        self._inside = False

    def feed(self, text):
        self._buf += text
        out = []
        while True:
            if self._inside:
                k = self._buf.find(self.CLOSE)
                if k < 0:
                    self._buf = self._buf[len(self._buf) - _partial(self._buf, self.CLOSE):]
                    break
                self._buf = self._buf[k + len(self.CLOSE):].lstrip("\n")
                self._inside = False
            else:
                k = self._buf.find(self.OPEN)
                if k < 0:
                    keep = _partial(self._buf, self.OPEN)
                    out.append(self._buf[: len(self._buf) - keep])
                    self._buf = self._buf[len(self._buf) - keep:]
                    break
                out.append(self._buf[:k])
                self._buf = self._buf[k + len(self.OPEN):]
                self._inside = True
        return "".join(out)

    def flush(self):
        rest = "" if self._inside else self._buf
        self._buf = ""
        return rest


class _Client:
    name = ""

    def __init__(self, api_key, base_url, timeout=180):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _post(self, url, headers, payload):
        """Mở phản hồi dạng luồng; mã khác 200 thành LlmError kèm gợi ý. Test thay hàm này bằng bản giả."""
        try:
            resp = requests.post(url, headers=headers, json=payload, stream=True, timeout=(CONNECT_TIMEOUT, self.timeout))
        except requests.Timeout as exc:
            raise LlmError(f"{self.name} không trả lời sau {self.timeout:.0f} giây") from exc
        except requests.RequestException as exc:
            raise LlmError(f"Không kết nối được {self.name}: {exc.__class__.__name__}") from exc
        if resp.status_code != 200:
            hint = STATUS_HINTS.get(resp.status_code)
            detail = _error_text(resp)
            resp.close()
            raise LlmError(f"{self.name} báo lỗi {resp.status_code}" + (f" ({hint})" if hint else "") + (f": {detail}" if detail else ""),
                           resp.status_code)
        return resp

    def _lines(self, resp):
        try:
            yield from resp.iter_lines()
        except requests.Timeout as exc:
            raise LlmError(f"{self.name} ngừng trả lời quá {self.timeout:.0f} giây") from exc
        except requests.RequestException as exc:
            raise LlmError(f"{self.name} ngắt kết nối giữa chừng: {exc.__class__.__name__}") from exc
        finally:
            resp.close()

    @staticmethod
    def _chunks(data_lines):
        """JSON của từng sự kiện; dòng hỏng bỏ qua (một đoạn chữ hỏng không đáng bỏ cả câu trả lời)."""
        for data in data_lines:
            if data == "[DONE]":
                return
            try:
                chunk = json.loads(data)
            except ValueError:
                continue
            if isinstance(chunk, dict):
                yield chunk


class NvidiaClient(_Client):
    """build.nvidia.com: POST {base}/chat/completions, dạng OpenAI, stream=true."""

    name = "NVIDIA"

    def stream(self, model, system, messages, max_tokens=2048, extra=None, usage=None):
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system}, *messages],
            "max_tokens": max_tokens,
            "temperature": TEMPERATURE,
            "stream": True,
            **(extra or {}),
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Accept": "text/event-stream"}
        resp = self._post(f"{self.base_url}/chat/completions", headers, payload)
        think = ThinkFilter()
        for chunk in self._chunks(_sse_data(self._lines(resp))):
            if chunk.get("error"):
                raise LlmError(f"NVIDIA báo lỗi giữa chừng: {_error_text_of(chunk)}")
            _usage(usage, chunk.get("usage"), "prompt_tokens", "completion_tokens", "total_tokens")
            for choice in chunk.get("choices") or []:
                # reasoning_content (phần suy nghĩ của model) cố ý bỏ qua: chỉ lấy câu trả lời.
                text = (choice.get("delta") or {}).get("content")
                if text:
                    out = think.feed(text)
                    if out:
                        yield out
        rest = think.flush()
        if rest:
            yield rest


class GeminiClient(_Client):
    """Gemini API: POST {base}/models/{model}:streamGenerateContent?alt=sse."""

    name = "Gemini"

    def stream(self, model, system, messages, max_tokens=2048, extra=None, usage=None):
        payload = {
            **(extra or {}),
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [
                {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                for m in messages
            ],
            "generationConfig": {"temperature": TEMPERATURE, "maxOutputTokens": max_tokens + GEMINI_THINKING_ROOM},
        }
        url = f"{self.base_url}/models/{model}:streamGenerateContent?alt=sse"
        resp = self._post(url, {"x-goog-api-key": self.api_key}, payload)
        for chunk in self._chunks(_sse_data(self._lines(resp))):
            if chunk.get("error"):
                raise LlmError(f"Gemini báo lỗi giữa chừng: {_error_text_of(chunk)}")
            # usageMetadata có ở các sự kiện, sự kiện cuối là số đủ (gồm cả token suy nghĩ, cũng tính tiền)
            _usage(usage, chunk.get("usageMetadata"), "promptTokenCount", "candidatesTokenCount", "totalTokenCount")
            blocked = (chunk.get("promptFeedback") or {}).get("blockReason")
            if blocked:
                raise LlmError(f"Gemini từ chối trả lời ({blocked})")
            for cand in chunk.get("candidates") or []:
                for part in (cand.get("content") or {}).get("parts") or []:
                    if part.get("text") and not part.get("thought"):  # thought: phần suy nghĩ, không hiện
                        yield part["text"]


def _usage(out, data, prompt, output, total):
    """Chép số token mô hình báo vào out (sự kiện sau ghi đè sự kiện trước: số cuối là số đủ)."""
    if out is None or not isinstance(data, dict):
        return
    vals = {k: data.get(src) for k, src in (("prompt", prompt), ("output", output), ("total", total))}
    if isinstance(vals["total"], int) and vals["total"] > 0:
        out.update({k: v for k, v in vals.items() if isinstance(v, int)})


def _error_text_of(chunk):
    err = chunk.get("error")
    if isinstance(err, dict):
        return str(err.get("message") or err)[:200]
    return str(err)[:200]
