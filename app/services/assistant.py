"""Trợ lý AI của trang biểu đồ: dựng ngữ cảnh, gọi mô hình ở luồng nền, lưu lịch sử chat.

Luồng: người dùng bấm nút trợ lý -> trang gửi POST /api/assistant/chats với mã, khung và ảnh chụp số liệu của ô biểu đồ đang
chọn (`view`: nến, chỉ báo tính bằng đúng công thức của biểu đồ, giá realtime). Server ghép thêm thông tin mã (TradingView
hoặc chỉ số ngành) và số liệu cơ bản trong kho thành NGỮ CẢNH, lưu chat + câu hỏi + một tin trả lời trống (running), rồi chạy
mô hình ở một luồng nền. Trang theo dõi chữ qua SSE. Đóng khung chat hay rời trang thì luồng nền vẫn chạy tới khi xong và câu
trả lời vẫn được lưu: trang báo "Bản phân tích ... đã hoàn tất" khi xong, hoặc ở lần mở trang sau.

Câu trả lời đang viết chỉ nằm trong bộ nhớ (_Job); xong mới ghi vào database. Server tắt giữa chừng thì tin đó thành lỗi
(STALE_ERROR) ở lần đọc sau. App chỉ chạy một tiến trình (xem backend.md) nên bộ nhớ này dùng chung cho mọi người xem.
"""

import logging
import math
import re
import threading
import time
from datetime import datetime, timezone

from flask import current_app
from sqlalchemy import func, or_, select

from .. import db
from ..models import AssistantChat, AssistantMessage, Fundamental, Symbol
from . import sector_index
from .llm import LlmError

log = logging.getLogger(__name__)

# Model cho người dùng chọn. Chỉ hiện model của nhà cung cấp đã có khóa trong .env. Thời gian đo ngày 23/12/2026 với ngữ
# cảnh thật, xem llm.py. params: trường thêm vào yêu cầu gửi nhà cung cấp.
NO_THINKING = {"chat_template_kwargs": {"enable_thinking": False}}  # Nemotron: bỏ bước suy nghĩ, nếu không phải chờ vài phút
MODELS = [
    {"id": "nvidia/nemotron-3.5-super-vl-120b-a12b", "provider": "nvidia", "name": "Nemotron 3.5 Super 120B",
     "note": "NVIDIA · ~20 giây", "params": NO_THINKING},
    {"id": "nvidia/nemotron-3-ultra-550b-a55b", "provider": "nvidia", "name": "Nemotron 3 Ultra 550B",
     "note": "NVIDIA · rất chậm, 3–4 phút", "params": NO_THINKING},
    {"id": "gemini-3.5-flash-lite", "provider": "gemini", "name": "Gemini 3.5 Flash-Lite", "note": "Google · nhanh, ~2 giây"},
    {"id": "gemini-3.1-flash-lite", "provider": "gemini", "name": "Gemini 3.1 Flash-Lite", "note": "Google · nhanh, ~2 giây"},
    {"id": "gemini-3.8-flash", "provider": "gemini", "name": "Gemini 3.8 Flash", "note": "Google · suy nghĩ lâu, ~1 phút"},
]
PROVIDERS = {"nvidia": "NVIDIA", "gemini": "Google Gemini"}

MAX_RUNNING = 3  # câu trả lời chạy cùng lúc cho cả app: gói miễn phí giới hạn tốc độ gọi, bấm dồn thì báo bận thay vì xếp hàng
JOB_KEEP = 600  # giây giữ câu trả lời đã xong trong bộ nhớ cho trang đang theo dõi; sau đó đọc từ database
HISTORY_TURNS = 12  # số tin gần nhất gửi lại cho mô hình ở câu hỏi tiếp theo (cộng câu đầu có ngữ cảnh)
MAX_QUESTION = 2000  # ký tự một câu hỏi
MAX_VIEW_CANDLES = 250  # nến nhận từ trang: đủ tính biến động một năm phiên ngày
PROMPT_CANDLES = 30  # nến gần nhất in thành bảng trong ngữ cảnh
MAX_INDICATORS = 40
MAX_FORECAST_ROWS = 20
MAX_MEMBERS = 30  # mã thành phần của chỉ số ngành in ra
MAX_TEXT = 160  # ký tự một nhãn/chữ do trang gửi
VN_OFFSET = 7 * 3600  # giây: nến phút/giờ lưu UTC, in giờ Việt Nam
STALE_ERROR = "Server đã khởi động lại khi trợ lý đang trả lời. Bấm Phân tích mới để hỏi lại."

DAILY = {"D", "W", "M"}
FRAMES = {"D": "Ngày", "W": "Tuần", "M": "Tháng", "60": "1 giờ", "240": "4 giờ"}
RES_RE = re.compile(r"^(\d{1,3}S?|D|W|M)$")
QUOTE_KEYS = ("price", "change", "change_pct", "volume", "ref", "ceiling", "floor", "time")

SYSTEM_PROMPT = """Bạn là "Trợ lý StockBoard", trợ lý phân tích kỹ thuật cổ phiếu Việt Nam, giọng thân thiện, rõ ràng, súc tích.

Quy tắc:
- Chỉ dựa vào số liệu trong phần NGỮ CẢNH (đúng những gì người dùng đang xem trên biểu đồ) và các câu trả lời trước. Không bịa số liệu, tin tức hay sự kiện; thiếu dữ liệu thì nói là thiếu.
- Giá cổ phiếu tính bằng đồng; chỉ số (VNINDEX, chỉ số nhóm ngành) tính bằng điểm. Viết số kiểu Việt Nam: 98.500 đồng.
- Trả lời bằng tiếng Việt, định dạng Markdown gọn: tiêu đề ngắn bằng ###, gạch đầu dòng, in đậm mức giá quan trọng. Bảng tối đa 6 dòng.
- Bản phân tích đầu tiên gồm: Tóm tắt (1–2 câu); Xu hướng ngắn hạn và trung hạn; Động lượng và khối lượng; Hỗ trợ / kháng cự (mức giá cụ thể lấy từ số liệu); Kịch bản tích cực và tiêu cực kèm điều kiện xác nhận; Rủi ro cần theo dõi.
- Với chỉ số nhóm ngành: nhận định sức mạnh của cả nhóm, nhắc tới các mã thành phần khi hữu ích.
- Đây là thông tin tham khảo: không ra lệnh mua hay bán, không hứa lợi nhuận. Số liệu dự phóng Ichimoku là kịch bản thống kê, không phải khuyến nghị.
- Kết thúc mỗi bản phân tích bằng một dòng in nghiêng: *Chỉ mang tính tham khảo, không phải khuyến nghị đầu tư.*"""

FIRST_REQUEST = "Viết bản phân tích đầu tiên theo đúng cấu trúc đã dặn."


class AssistantError(Exception):
    """Trợ lý chưa dùng được (chưa có khóa) hoặc đang bận: trả 503."""


class _Job:
    """Câu trả lời đang viết của một tin: luồng nền ghi, các luồng SSE đọc."""

    def __init__(self, message_id, chat_id):
        self.message_id = message_id
        self.chat_id = chat_id
        self.text = ""
        self.final = ""  # nội dung đã lưu vào database khi xong
        self.status = "running"
        self.error = None
        self.version = 0
        self.ended = None  # time.monotonic() lúc xong
        self._cond = threading.Condition()

    def add(self, chunk):
        with self._cond:
            self.text += chunk
            self.version += 1
            self._cond.notify_all()

    def finish(self, status, error, final):
        with self._cond:
            self.status, self.error, self.final = status, error, final
            self.version += 1
            self.ended = time.monotonic()
            self._cond.notify_all()

    def wait(self, seen, timeout):
        """Chờ tới khi có chữ mới (version khác seen) hoặc hết timeout giây. Trả (version, text, status, error, final)."""
        with self._cond:
            if self.version == seen:
                self._cond.wait(timeout)
            return self.version, self.text, self.status, self.error, self.final


# ---------- Định dạng số cho ngữ cảnh ----------

def _ok(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def num(v, digits=0):
    """98500 -> "98.500"; 1234.5, 2 -> "1.234,50" (kiểu Việt Nam). Thiếu -> "—"."""
    if not _ok(v):
        return "—"
    text = f"{v:,.{digits}f}"
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def pct(v):
    return "—" if not _ok(v) else ("+" if v > 0 else "") + num(v, 2) + "%"


def compact(v):
    """Khối lượng, vốn hóa: 2_100_000 -> "2,1 triệu"."""
    if not _ok(v):
        return "—"
    for size, unit in ((1e12, "nghìn tỷ"), (1e9, "tỷ"), (1e6, "triệu"), (1e3, "nghìn")):
        if abs(v) >= size:
            return f"{num(v / size, 2)} {unit}"
    return num(v, 0)


def _value(v):
    """Giá trị chỉ báo: giá cổ phiếu (hàng nghìn đồng) không lẻ, dao động (RSI, MACD...) 2 số lẻ."""
    return num(v, 0 if _ok(v) and abs(v) >= 1000 else 2)


def _bar_time(t, res):
    """Nến ngày đặt lúc 00:00 UTC: in ngày UTC. Nến phút/giờ: cộng 7 giờ."""
    if res in DAILY:
        return datetime.fromtimestamp(t, timezone.utc).strftime("%d/%m/%Y")
    return datetime.fromtimestamp(t + VN_OFFSET, timezone.utc).strftime("%d/%m/%Y %H:%M")


def _vn_clock(unix, fmt="%d/%m/%Y %H:%M"):
    return datetime.fromtimestamp(unix + VN_OFFSET, timezone.utc).strftime(fmt)


def frame_name(res):
    if res in FRAMES:
        return FRAMES[res]
    if res.endswith("S"):
        return f"{res[:-1]} giây"
    return f"{res} phút"


# ---------- Ảnh chụp số liệu trang gửi lên ----------

def _text(v, limit=MAX_TEXT):
    return str(v).strip()[:limit] if v is not None else ""


def clean_view(raw):
    """Kiểm tra `view` trang gửi lên; sai kiểu -> ValueError (400). Trả dict đã lọc, cắt bớt theo giới hạn.

    {res, adjusted, candles: [[time, open, high, low, close, volume], ...], indicators: [{name, value, prev}],
     forecast: [{label, text}], quote: {price, change, change_pct, volume, ref, ceiling, floor, time (ms)}}
    """
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError("view phải là object")
    res = _text(raw.get("res") or "D", 8)
    if not RES_RE.match(res):
        raise ValueError(f"Khung biểu đồ không hợp lệ: {res!r}")

    candles = raw.get("candles") or []
    if not isinstance(candles, list):
        raise ValueError("view.candles phải là mảng")
    rows = []
    for row in candles[-MAX_VIEW_CANDLES:]:
        if not isinstance(row, list) or len(row) != 6 or not all(_ok(x) for x in row[:5]):
            raise ValueError("Mỗi nến phải là [time, open, high, low, close, volume]")
        rows.append([int(row[0]), *map(float, row[1:5]), float(row[5]) if _ok(row[5]) else None])
    rows.sort(key=lambda r: r[0])

    indicators = []
    for item in (raw.get("indicators") or [])[:MAX_INDICATORS]:
        if not isinstance(item, dict) or not _text(item.get("name")):
            raise ValueError("Mỗi chỉ báo phải có name")
        value = item.get("value")
        indicators.append({
            "name": _text(item.get("name")),
            "value": value if _ok(value) else _text(value) or None,
            "prev": item.get("prev") if _ok(item.get("prev")) else None,
        })

    forecast = []
    for item in (raw.get("forecast") or [])[:MAX_FORECAST_ROWS]:
        if isinstance(item, dict) and _text(item.get("label")):
            forecast.append({"label": _text(item.get("label")), "text": _text(item.get("text"))})

    quote = raw.get("quote") if isinstance(raw.get("quote"), dict) else {}
    quote = {k: quote[k] for k in QUOTE_KEYS if _ok(quote.get(k))}

    return {"res": res, "adjusted": raw.get("adjusted") is not False, "candles": rows,
            "indicators": indicators, "forecast": forecast, "quote": quote}


# ---------- Ngữ cảnh gửi mô hình ----------

def _change(closes, k):
    return (closes[-1] / closes[-1 - k] - 1) * 100 if len(closes) > k and closes[-1 - k] else None


def build_context(ticker, view, info=None, info_note=None, stored=None, now=None):
    """Chữ NGỮ CẢNH (Markdown) từ số liệu trang gửi, thông tin mã và số liệu trong kho. Hàm thuần, không đọc database.

    info: kết quả /api/symbol (TradingView, hoặc chỉ số ngành có `members`); stored: {name, group, fundamentals} từ kho.
    """
    info, stored = info or {}, stored or {}
    exchange, symbol = ticker.split(":", 1)
    is_sector = exchange == sector_index.EXCHANGE
    is_index = is_sector or info.get("type") == "index"
    digits = 2 if is_index else 0
    unit = "điểm" if is_index else "đồng"
    price = lambda v: num(v, digits)  # noqa: E731
    res = view.get("res", "D")
    now = time.time() if now is None else now

    out = ["### Mã đang xem"]
    name = stored.get("name") or info.get("description")
    out.append(f"- Mã: {ticker}" + (f" — {name}" if name else ""))
    kind = "chỉ số nhóm ngành do StockBoard tự tính" if is_sector else "chỉ số" if is_index else "cổ phiếu/ETF"
    out.append(f"- Loại: {kind}; đơn vị giá: {unit}")
    if stored.get("group"):
        out.append(f"- Nhóm ngành: {stored['group']}")
    if info.get("sector") or info.get("industry"):
        out.append(f"- Ngành theo TradingView: {' / '.join(x for x in (info.get('sector'), info.get('industry')) if x)}")
    members = info.get("members") or []
    if is_sector and members:
        more = f" và {len(members) - MAX_MEMBERS} mã khác" if len(members) > MAX_MEMBERS else ""
        out.append(f"- Mã thành phần ({len(members)}): {', '.join(members[:MAX_MEMBERS])}{more}")
    out.append(f"- Thời điểm dựng ngữ cảnh: {_vn_clock(now)} giờ Việt Nam")
    if info_note:
        out.append(f"- Lưu ý: {info_note}")

    out.append("\n### Giá")
    q = view.get("quote") or {}
    if _ok(q.get("price")):
        at = f" lúc {_vn_clock(q['time'] / 1000, '%H:%M:%S %d/%m')}" if _ok(q.get("time")) else ""
        line = f"- Giá khớp realtime (DNSE){at}: **{price(q['price'])} {unit}**"
        if _ok(q.get("change_pct")):
            line += f", {pct(q['change_pct'])} so với tham chiếu {price(q.get('ref'))}"
        if _ok(q.get("ceiling")):
            line += f"; trần {price(q['ceiling'])}, sàn {price(q.get('floor'))}"
        if _ok(q.get("volume")):
            line += f"; khối lượng {compact(q['volume'])}"
        out.append(line)
    if _ok(info.get("price")):
        src = "kho nến StockBoard" if is_sector else "TradingView, có thể chậm"
        out.append(f"- Giá phiên gần nhất ({src}): {price(info['price'])} {unit} ({pct(info.get('change_pct'))}); "
                   f"mở {price(info.get('open'))}, cao {price(info.get('high'))}, thấp {price(info.get('low'))}; "
                   f"khối lượng {compact(info.get('volume'))}")
    extra = [
        ("Vốn hóa", compact(info.get("market_cap")) + (" đồng" if _ok(info.get("market_cap")) else "")),
        ("Cao nhất 52 tuần", price(info.get("high_52w"))),
        ("Thấp nhất 52 tuần", price(info.get("low_52w"))),
        ("P/E (TTM)", num(info.get("pe"), 2)),
        ("EPS (TTM)", num(info.get("eps"), 0)),
    ]
    extra = [f"{k} {v}" for k, v in extra if not v.startswith("—")]
    if extra:
        out.append("- " + "; ".join(extra))

    fund = stored.get("fundamentals") or {}
    rows = [
        ("P/B", num(fund.get("pb"), 2)), ("P/S", num(fund.get("ps"), 2)), ("EV/EBITDA", num(fund.get("ev_ebitda"), 2)),
        ("ROE", pct(fund.get("roe"))), ("ROA", pct(fund.get("roa"))), ("Tăng trưởng EPS", pct(fund.get("eps_growth"))),
        ("Tăng trưởng doanh thu", pct(fund.get("revenue_growth"))), ("Biên lãi ròng", pct(fund.get("net_margin"))),
        ("Nợ/Vốn chủ", num(fund.get("debt_to_equity"), 2)), ("Tỷ suất cổ tức", pct(fund.get("dividend_yield"))),
    ]
    rows = [f"{k} {v}" for k, v in rows if not v.startswith("—")]
    if rows:
        out.append("\n### Cơ bản (kho StockBoard, bản mới nhất)")
        out.append("- " + "; ".join(rows))

    candles = view.get("candles") or []
    out.append("\n### Biểu đồ đang xem")
    price_kind = "giá điều chỉnh theo cổ tức, chia tách" if view.get("adjusted", True) else "giá gốc từng phiên"
    if not candles:
        out.append(f"- Khung {frame_name(res)}; chưa có nến (biểu đồ chưa tải xong hoặc mã không có lịch sử giá).")
    else:
        closes = [c[4] for c in candles]
        out.append(f"- Khung {frame_name(res)}, {price_kind}; {len(candles)} nến từ {_bar_time(candles[0][0], res)} "
                   f"đến {_bar_time(candles[-1][0], res)} (nến cuối có thể là phiên đang chạy)")
        changes = [f"{k} nến {pct(_change(closes, k))}" for k in (1, 5, 20, 60, 250) if _change(closes, k) is not None]
        if changes:
            out.append("- Thay đổi giá đóng cửa: " + " · ".join(changes))
        ranges = []
        for k in (20, 60, 250):
            if len(candles) >= k:
                part = candles[-k:]
                ranges.append(f"{k} nến {price(max(c[2] for c in part))} / {price(min(c[3] for c in part))}")
        if ranges:
            out.append("- Cao nhất / thấp nhất: " + " · ".join(ranges))
        vols = [c[5] for c in candles[-20:] if _ok(c[5])]
        if len(vols) >= 5 and _ok(candles[-1][5]) and sum(vols):
            out.append(f"- Khối lượng nến cuối {compact(candles[-1][5])} = {num(candles[-1][5] / (sum(vols) / len(vols)), 2)} "
                       f"lần trung bình {len(vols)} nến")

    inds = view.get("indicators") or []
    if inds:
        out.append("\n### Chỉ báo tại nến cuối (cùng công thức với biểu đồ StockBoard)")
        for item in inds:
            value = _value(item["value"]) if _ok(item["value"]) else (item["value"] or "—")
            prev = f" (nến trước {_value(item['prev'])})" if _ok(item.get("prev")) else ""
            out.append(f"- {item['name']}: {value}{prev}")

    forecast = view.get("forecast") or []
    if forecast:
        out.append("\n### Ichimoku dự phóng của StockBoard (kịch bản thống kê, không phải khuyến nghị)")
        out.extend(f"- {f['label']}: {f['text']}" for f in forecast)

    if candles:
        last = candles[-PROMPT_CANDLES:]
        out.append(f"\n### {len(last)} nến gần nhất (thời gian | mở | cao | thấp | đóng | khối lượng)")
        for t, o, h, l, c, v in last:
            out.append(f"{_bar_time(t, res)} | {price(o)} | {price(h)} | {price(l)} | {price(c)} | {compact(v)}")
    return "\n".join(out)


def first_prompt(context, request_text):
    """Nội dung gửi mô hình cho câu hỏi đầu: ngữ cảnh + yêu cầu. Câu hiện trên khung chat chỉ là request_text."""
    return (f"NGỮ CẢNH (số liệu người dùng đang xem trên biểu đồ):\n\n{context}\n\n---\n"
            f"YÊU CẦU: {request_text}. {FIRST_REQUEST}")


def build_messages(context, history, turns=HISTORY_TURNS):
    """Danh sách tin gửi mô hình từ lịch sử chat [(role, content, status)], tin đầu luôn kèm ngữ cảnh.

    Bỏ câu trả lời lỗi hoặc trống; hai tin liền cùng vai (câu hỏi chưa được trả lời) gộp làm một, vì Gemini cần xen kẽ.
    """
    msgs = []
    for i, (role, content, status) in enumerate(history):
        if role == "assistant" and (status != "done" or not content):
            continue
        msgs.append({"role": role, "content": first_prompt(context, content) if i == 0 else content})
    if len(msgs) > turns + 1:
        msgs = [msgs[0], *msgs[-turns:]]
    merged = []
    for m in msgs:
        if merged and merged[-1]["role"] == m["role"]:
            merged[-1]["content"] += "\n\n" + m["content"]
        else:
            merged.append(dict(m))
    return merged


# ---------- Đổi sang JSON ----------

def _ms(dt):
    """datetime trong database (UTC, MySQL bỏ múi giờ) -> unix mili giây."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def _model_name(model_id):
    return next((m["name"] for m in MODELS if m["id"] == model_id), model_id)


def message_dict(m, live=None):
    d = {
        "id": m.id, "chat_id": m.chat_id, "role": m.role, "content": m.content or "", "model": m.model,
        "model_name": _model_name(m.model) if m.model else None, "status": m.status, "error": m.error,
        "created_at": _ms(m.created_at), "finished_at": _ms(m.finished_at),
    }
    if live is not None and live.status == "running":
        d["content"] = live.text
    return d


def chat_dict(c, messages=None, jobs=None, context=True):
    d = {
        "id": c.id, "ticker": c.ticker, "symbol": c.ticker.split(":", 1)[-1], "title": c.title, "frame": c.frame,
        "model": c.model, "model_name": _model_name(c.model) if c.model else None,
        "created_at": _ms(c.created_at), "updated_at": _ms(c.updated_at),
    }
    if context:
        d["context"] = c.context
    if messages is not None:
        jobs = jobs or {}
        d["messages"] = [message_dict(m, jobs.get(m.id)) for m in messages]
    return d


def _like(text):
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


class AssistantService:
    """Chọn model, lưu chat, chạy câu trả lời ở luồng nền. clients: {"nvidia": NvidiaClient | None, "gemini": ...}."""

    def __init__(self, clients, default_model=None, max_tokens=2048, max_running=MAX_RUNNING):
        self._clients = {k: v for k, v in clients.items() if v is not None}
        self._default = default_model
        self.max_tokens = max_tokens
        self.max_running = max_running
        self._jobs = {}  # id tin trả lời -> _Job
        self._lock = threading.Lock()

    # ----- Model -----

    def models(self):
        return [
            {k: v for k, v in m.items() if k != "params"} | {"provider_name": PROVIDERS[m["provider"]]}
            for m in MODELS if m["provider"] in self._clients
        ]

    @property
    def enabled(self):
        return bool(self._clients)

    def default_model(self):
        ids = [m["id"] for m in self.models()]
        return self._default if self._default in ids else (ids[0] if ids else None)

    def public(self):
        """Cấu hình cho trang (window.ASSISTANT)."""
        return {"enabled": self.enabled, "default": self.default_model(), "models": self.models()}

    def pick_model(self, model_id):
        if not self.enabled:
            raise AssistantError("Chưa bật trợ lý: thiếu NVIDIA_API_KEY hoặc GEMINI_API_KEY trong .env")
        model_id = model_id or self.default_model()
        entry = next((m for m in MODELS if m["id"] == model_id), None)
        if entry is None:
            raise ValueError(f"Model không có trong danh sách: {model_id}")
        if entry["provider"] not in self._clients:
            raise ValueError(f"Chưa có khóa API của {PROVIDERS[entry['provider']]} cho model {entry['name']}")
        return entry

    # ----- Câu trả lời chạy nền -----

    def job(self, message_id):
        return self._jobs.get(message_id)

    def _reserve(self, message_id, chat_id):
        """Giữ chỗ trước khi lưu tin: trang hỏi trạng thái ngay sau đó thì thấy tin đang chạy, không tưởng là tin bỏ dở."""
        with self._lock:
            now = time.monotonic()
            for key, job in list(self._jobs.items()):
                if job.ended is not None and now - job.ended > JOB_KEEP:
                    del self._jobs[key]
            busy = sum(1 for j in self._jobs.values() if j.status == "running")
            if busy >= self.max_running:
                raise AssistantError(f"Trợ lý đang trả lời {busy} câu cùng lúc, đợi vài giây rồi thử lại")
            job = self._jobs[message_id] = _Job(message_id, chat_id)
            return job

    def _release(self, message_id):
        with self._lock:
            self._jobs.pop(message_id, None)

    def _check_capacity(self):
        with self._lock:
            busy = sum(1 for j in self._jobs.values() if j.status == "running")
        if busy >= self.max_running:
            raise AssistantError(f"Trợ lý đang trả lời {busy} câu cùng lúc, đợi vài giây rồi thử lại")

    def _launch(self, job, entry, messages):
        app = current_app._get_current_object()
        client = self._clients[entry["provider"]]
        threading.Thread(
            target=self._run, args=(app, job, client, entry, messages), daemon=True, name=f"assistant-{job.message_id}"
        ).start()

    def _run(self, app, job, client, entry, messages):
        try:
            for chunk in client.stream(entry["id"], SYSTEM_PROMPT, messages, max_tokens=self.max_tokens, extra=entry.get("params")):
                job.add(chunk)
            if not job.text.strip():
                raise LlmError("Mô hình không trả về chữ nào. Thử lại hoặc chọn model khác.")
            status, error = "done", None
        except LlmError as exc:
            status, error = "error", str(exc)[:500]
        except Exception as exc:  # noqa: BLE001  luồng nền: lỗi gì cũng phải ghi lại, không để tin treo "running"
            log.exception("Trợ lý: lỗi khi trả lời tin %s", job.message_id)
            status, error = "error", f"Lỗi nội bộ: {exc.__class__.__name__}"
        final = job.text.strip()
        with app.app_context():
            try:
                msg = db.session.get(AssistantMessage, job.message_id)
                if msg is not None:
                    msg.content, msg.status, msg.error = final, status, error
                    msg.finished_at = datetime.now(timezone.utc)
                    chat = db.session.get(AssistantChat, msg.chat_id)
                    if chat is not None:
                        chat.updated_at = msg.finished_at
                    db.session.commit()
            except Exception:  # noqa: BLE001
                log.exception("Trợ lý: không lưu được tin %s", job.message_id)
                db.session.rollback()
                status, error = "error", "Không lưu được câu trả lời vào database"
            finally:
                db.session.remove()
        job.finish(status, error, final)  # sau khi ghi database: trang đọc lại sau sự kiện "end" thấy bản cuối

    # ----- Chat -----

    @staticmethod
    def _stored(ticker):
        sym = db.session.get(Symbol, ticker)
        fund = db.session.get(Fundamental, ticker)
        cols = ("pe", "pb", "ps", "ev_ebitda", "dividend_yield", "roe", "roa", "eps", "eps_growth",
                "revenue_growth", "net_margin", "debt_to_equity")
        return {
            "name": sym.name if sym else None,
            "group": sym.group_name if sym else None,
            "fundamentals": {c: getattr(fund, c) for c in cols} if fund else {},
        }

    def start_chat(self, ticker, view, info=None, info_note=None, model_id=None):
        """Chat mới cho mã đang xem, kèm ngữ cảnh, rồi gửi ngay câu "Phân tích ... khung ...". Trả chat kèm hai tin."""
        entry = self.pick_model(model_id)
        self._check_capacity()
        exchange, symbol = ticker.split(":", 1)
        if exchange == sector_index.EXCHANGE:
            name = sector_index.SECTORS.get(symbol)
            stored = {"name": f"Chỉ số nhóm ngành {name}" if name else None, "group": name, "fundamentals": {}}
        else:
            stored = self._stored(ticker)
        context = build_context(ticker, view, info=info, info_note=info_note, stored=stored)
        frame = frame_name(view.get("res", "D"))
        label = (stored.get("group") or symbol) if exchange == sector_index.EXCHANGE else symbol
        request_text = f"Phân tích {label} khung {frame}"

        chat = AssistantChat(ticker=ticker, title=f"{label} · {frame}", frame=view.get("res"), model=entry["id"], context=context)
        db.session.add(chat)
        db.session.flush()
        user = AssistantMessage(chat_id=chat.id, role="user", content=request_text, status="done")
        reply = AssistantMessage(chat_id=chat.id, role="assistant", content="", model=entry["id"], status="running")
        db.session.add_all([user, reply])
        db.session.flush()
        job = self._reserve(reply.id, chat.id)
        try:
            db.session.commit()
        except Exception:
            self._release(reply.id)
            raise
        self._launch(job, entry, build_messages(context, [("user", request_text, "done")]))
        return chat_dict(chat, [user, reply], self._jobs)

    def ask(self, chat_id, question, model_id=None):
        """Câu hỏi tiếp theo trong chat; None nếu không có chat."""
        question = (question or "").strip()
        if not question:
            raise ValueError("Câu hỏi đang trống")
        if len(question) > MAX_QUESTION:
            raise ValueError(f"Câu hỏi dài quá {MAX_QUESTION} ký tự")
        chat = db.session.get(AssistantChat, chat_id)
        if chat is None:
            return None
        entry = self.pick_model(model_id)
        history = db.session.scalars(
            select(AssistantMessage).where(AssistantMessage.chat_id == chat_id).order_by(AssistantMessage.id)
        ).all()
        if any(m.status == "running" and m.id in self._jobs for m in history):
            raise ValueError("Trợ lý đang trả lời câu trước, đợi xong rồi hỏi tiếp")
        self._check_capacity()
        user = AssistantMessage(chat_id=chat.id, role="user", content=question, status="done")
        reply = AssistantMessage(chat_id=chat.id, role="assistant", content="", model=entry["id"], status="running")
        db.session.add_all([user, reply])
        chat.model = entry["id"]
        chat.updated_at = datetime.now(timezone.utc)
        db.session.flush()
        job = self._reserve(reply.id, chat.id)
        try:
            db.session.commit()
        except Exception:
            self._release(reply.id)
            raise
        turns = [(m.role, m.content, m.status) for m in history] + [("user", question, "done")]
        self._launch(job, entry, build_messages(chat.context, turns))
        return {"chat": chat_dict(chat, context=False), "messages": [message_dict(user), message_dict(reply, job)]}

    def _settle(self, messages):
        """Tin còn "running" mà bộ nhớ không có câu trả lời nào đang chạy: server đã tắt giữa chừng -> lỗi."""
        stale = [m for m in messages if m.status == "running" and m.id not in self._jobs]
        for m in stale:
            m.status, m.error, m.finished_at = "error", STALE_ERROR, datetime.now(timezone.utc)
        if stale:
            db.session.commit()

    def message(self, message_id):
        msg = db.session.get(AssistantMessage, message_id)
        if msg is None:
            return None
        self._settle([msg])
        chat = db.session.get(AssistantChat, msg.chat_id)
        return dict(message_dict(msg, self._jobs.get(message_id)), ticker=chat.ticker if chat else None,
                    title=chat.title if chat else None)

    def chat(self, chat_id):
        chat = db.session.get(AssistantChat, chat_id)
        if chat is None:
            return None
        messages = db.session.scalars(
            select(AssistantMessage).where(AssistantMessage.chat_id == chat_id).order_by(AssistantMessage.id)
        ).all()
        self._settle(messages)
        return chat_dict(chat, messages, self._jobs)

    def chats(self, ticker=None, query=None, limit=30):
        """Danh sách chat mới nhất trước; lọc theo mã, tìm chữ trong tiêu đề, mã hoặc nội dung tin."""
        stmt = select(AssistantChat)
        if ticker:
            stmt = stmt.where(AssistantChat.ticker == ticker)
        if query:
            like = _like(query)
            hits = select(AssistantMessage.chat_id).where(AssistantMessage.content.ilike(like, escape="\\"))
            stmt = stmt.where(or_(
                AssistantChat.title.ilike(like, escape="\\"),
                AssistantChat.ticker.ilike(like, escape="\\"),
                AssistantChat.id.in_(hits),
            ))
        chats = db.session.scalars(stmt.order_by(AssistantChat.updated_at.desc(), AssistantChat.id.desc()).limit(limit)).all()
        ids = [c.id for c in chats]
        counts, previews = {}, {}
        if ids:
            counts = dict(db.session.execute(
                select(AssistantMessage.chat_id, func.count()).where(AssistantMessage.chat_id.in_(ids))
                .group_by(AssistantMessage.chat_id)
            ).all())
            # Đoạn đầu câu trả lời gần nhất đã xong của mỗi chat (chỉ đọc 200 ký tự, cột nội dung có thể dài).
            for chat_id, text in db.session.execute(
                select(AssistantMessage.chat_id, func.substr(AssistantMessage.content, 1, 200))
                .where(AssistantMessage.chat_id.in_(ids), AssistantMessage.role == "assistant", AssistantMessage.status == "done")
                .order_by(AssistantMessage.id)
            ):
                previews[chat_id] = text
        return [dict(chat_dict(c, context=False), count=counts.get(c.id, 0), preview=previews.get(c.id)) for c in chats]
