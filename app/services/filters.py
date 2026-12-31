"""Engine lọc cổ phiếu theo nhiều điều kiện của ba nhóm Kỹ thuật, Cơ bản, Dòng tiền (danh mục: services/filter_criteria.py).

Luồng một lần lọc:
    spec (điều kiện + logic + sàn + nhóm ngành) -> normalize_spec kiểm tra, kẹp tham số
    -> đuôi nến ngày của mọi mã (kho candles, giữ trong bộ nhớ, xem FilterData)
    -> [tùy chọn] ghép nến hôm nay từ giá trong phiên của VPS (REST, giữ vài phút)
    -> chạy từng tiêu chí cho từng mã -> đạt/không, điểm = số điều kiện đạt -> sắp theo điểm rồi thanh khoản.

Vì sao giữ đuôi nến trong bộ nhớ: đọc 420 ngày nến của ~1.500 mã từ MySQL mất ~6,6 giây (đo 25/12/2026, 436 nghìn dòng; 120 ngày
mất 1,7 giây), còn tính chỉ báo trên bộ nhớ chỉ vài trăm mili giây. Bản trong bộ nhớ được nạp lại khi kho có nến mới (mốc
store.latest_times đổi) hoặc sau TAIL_MAX_AGE. Mỗi cột lưu bằng array('d') (~25 MB cho cả thị trường) thay vì list số Python.

Nến trong phiên (live): giá VPS là giá gốc, kho là giá điều chỉnh. Chỉ ghép khi nến cuối của mã trong kho là phiên mới nhất của kho,
kho chưa có nến hôm nay, và giá tham chiếu VPS không lệch giá đóng cửa trong kho quá LIVE_REF_GAP (lệch nhiều là vừa chia
cổ tức/tách cổ phiếu, kho chưa điều chỉnh). Ngày nghỉ, hoặc trước giờ khớp lệnh, VPS vẫn trả phiên cuối: nhận ra khi phần lớn mã
có nến VPS trùng nến cuối trong kho (STALE_SHARE), lúc đó không ghép. Mọi trường hợp không ghép đều ghi rõ trong `live` của kết quả.
"""

import copy
import logging
import threading
import time
from array import array
from datetime import datetime, timedelta, timezone

from flask import current_app
from sqlalchemy import select

from .. import db
from ..models import Candle, Fundamental, Symbol
from . import price_action, store
from .cache import Refresher
from .filter_criteria import CRITERIA, PRESET_IDS, PRESETS, SELL_PRESETS, TESTED, Series, backtest_of, rs_score, sector_medians, vn
from .history import HistoryError
from .vps import VpsError

log = logging.getLogger(__name__)

VN_TZ = timezone(timedelta(hours=7))
TAIL_DAYS = 420  # ngày lịch: ~285 phiên, đủ cho đỉnh 52 tuần (250 phiên), MA200 và để EMA/RSI hội tụ
TAIL_MAX_AGE = 6 * 3600  # giây: nạp lại đuôi nến dù mốc kho không đổi (phòng nạp lại một mã vì giá điều chỉnh đổi)
MAX_NEED = 250  # phiên: số nến tối đa một tiêu chí đòi (EMA dài chỉ kém hội tụ chứ không bỏ mã)
MAX_CONDITIONS = 12
MAX_GROUPS = 50
DEFAULT_LIMIT = 200
MAX_LIMIT = 500
EXCHANGES = ("HOSE", "HNX", "UPCOM")
LOGICS = ("all", "any", "min")

LIVE_TTL = 600  # giây: trang Bộ lọc dùng lại giá trong phiên lấy trong 10 phút gần nhất
LIVE_FROM, LIVE_UNTIL = (9, 0), (20, 0)  # giờ VN: ngoài khoảng này không lấy giá trong phiên (VPS chưa/không còn là phiên hôm nay)
SESSION_PARTS = (((9, 0), (11, 30)), ((13, 0), (14, 45)))  # khớp lệnh liên tục + ATC; 14:45–15:00 chỉ còn thỏa thuận
MIN_FRACTION = 0.1  # đầu phiên: chia KL cho ít nhất 10% để ước tính cả phiên khỏi phóng đại
LIVE_REF_GAP = 0.07  # tham chiếu VPS lệch giá đóng cửa trong kho quá 7%: kho chưa điều chỉnh, không ghép (UPCOM tham chiếu = giá TB)
STALE_SHARE = 0.5  # quá nửa số mã có nến VPS trùng nến cuối trong kho: VPS chưa có phiên mới (ngày nghỉ, trước giờ khớp)
LEVEL_BARS = 120  # nến gần nhất tìm đỉnh, đáy xoay cho hỗ trợ, kháng cự
INDEX_SYMBOL = "VNINDEX"  # tiêu chí so với thị trường (tương quan, mạnh hơn VN-Index): nến ngày VNDirect, điểm
INDEX_TTL = 1800  # giây: giữ nến VN-Index 30 phút (trong phiên nguồn cập nhật nến hôm nay)
FOREIGN_DAYS = 120  # ngày lịch đọc từ foreign_flows: đủ 60 phiên (tham số tối đa của tiêu chí khối ngoại N phiên)
FOREIGN_TTL = 300  # giây: nạp lại khối ngoại sau 5 phút (bước tự cập nhật ghi khối ngoại sau nến ngày vài phút)

# Thứ tự xét tiêu chí (0 = rẻ nhất). Chỉ ảnh hưởng tốc độ, không đổi kết quả. Không có tên ở đây là 1.
COST = {cid: 0 for cid, c in CRITERIA.items() if c["needs"] in ("fundamental", "live")}
COST.update({cid: 0 for cid in ("value_avg", "volume_avg", "price_range", "change_n", "near_high", "near_low", "breakout_high",
                                "breakdown_low", "streak", "gap", "strong_candle", "volume_spike", "price_volume_up",
                                "volume_dry", "value_ratio", "money_flow")})
COST.update({cid: 2 for cid in ("ichimoku", "pa_structure", "pa_sweep", "adx_trend", "di_cross", "supertrend", "bb_squeeze",
                                "aroon", "stoch_cross", "stoch_range", "rvgi", "vortex", "entry_trendline", "entry_hard_support",
                                "entry_dagger")})
COST.update({cid: 0 for cid in ("value_last", "perf", "ceiling_floor", "rs_rank")})
COST.update({cid: 2 for cid in ("divergence", "vpvr", "bachtuoc", "smc_zone", "adx_move", "aroon_signal", "dagger", "fib_zone",
                                "correlation", "rs_index", "bb_expand")})
COST["ichimoku_tp"] = 3  # dựng cả khung Ichimoku, đỉnh xoay, dao găm của mã: xét sau các điều kiện rẻ
# Các tiêu chí Ichimoku TP thêm 28/12/2026 dùng chung khung đó (dựng một lần mỗi mã); khung tuần gộp lại nến cả đuôi.
COST.update({cid: 3 for cid in ("itp_sell", "itp_trend", "itp_state", "itp_hotel", "itp_chikou", "itp_level", "itp_steps",
                                "itp_timing", "itp_weekly")})
COST.update({cid: 2 for cid in ("mood_contrarian", "fib_level")})
COST["market_mood"] = 0  # cùng một kết quả cho mọi mã (tính một lần mỗi lần lọc)


def _vn_now():
    return datetime.now(VN_TZ)


def day_start(d):
    """Ngày giao dịch -> unix giây 00:00 UTC (quy ước nến ngày trong kho)."""
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())


def session_fraction(now):
    """Phần thời gian khớp lệnh đã qua của phiên (0–1), để ước tính KL cả phiên. Sau 14:45 là 1."""
    minutes = now.hour * 60 + now.minute
    done = total = 0
    for (h1, m1), (h2, m2) in SESSION_PARTS:
        a, b = h1 * 60 + m1, h2 * 60 + m2
        total += b - a
        done += max(0, min(minutes, b) - a)
    return done / total


def live_window(now):
    return now.weekday() < 5 and LIVE_FROM <= (now.hour, now.minute) < LIVE_UNTIL


class FilterData:
    """Dữ liệu dùng chung của các lần lọc (app.extensions["filter_data"]): đuôi nến trong bộ nhớ và giá trong phiên của VPS.

    Không mở kết nối khi tạo: đuôi nến nạp lúc lọc lần đầu, VPS chỉ được hỏi khi lọc có dùng giá trong phiên."""

    def __init__(self, vps=None):
        self.vps = vps
        self._lock = threading.Lock()
        self._tails = None  # (khóa, time.monotonic() lúc nạp, {mã: (t, o, h, l, c, v)}, phiên mới nhất)
        self._refresh = Refresher("Bộ lọc")
        self._live_lock = threading.Lock()
        self._live = None  # (time.monotonic(), ngày ISO, {mã: nến}, giờ lấy ISO)
        self._index_lock = threading.Lock()
        self._index = None  # (time.monotonic(), since, {time: giá đóng cửa VN-Index})
        self._foreign_lock = threading.Lock()
        self._foreign = None  # (khóa, time.monotonic(), ({mã: {time: mua − bán}}, {mã: (room tối đa, room còn)}), phiên mới nhất)

    def tails(self):
        """({mã: (t, o, h, l, c, v)} cũ tới mới, unix giây phiên mới nhất của kho). Dùng chung cho Bộ lọc, Tín hiệu và khối
        "Nặng đến đâu" của trang chủ (home.py), để kho chỉ phải đọc một lần.

        Kho có nến mới (mốc đổi): chờ nạp lại, vì trang Tín hiệu quét ngay sau bước tự cập nhật và cần phiên mới. Mốc không đổi
        mà bản đã quá TAIL_MAX_AGE: trả bản đang có và nạp lại ngầm (người dùng yêu cầu 26/12/2026; mỗi lần nạp 2–3 giây)."""
        latest = store.latest_times()
        key = (str(db.engine.url), max(latest.values()) if latest else None, len(latest), sum(latest.values()))
        hit = self._tails
        if hit and hit[0] == key:
            if time.monotonic() - hit[1] >= TAIL_MAX_AGE:
                self._refresh.run("tails", lambda: self._reload(key, force=True))
            hit = self._tails  # nạp lại chạy tại chỗ thì đã có bản mới
            return hit[2], hit[3]
        return self._reload(key)

    def _reload(self, key, force=False):
        """Nạp đuôi nến vào self._tails (giữ self._lock: nhiều request cùng lúc chỉ nạp một lần). Request khác đọc bản cũ
        không cần khóa nên không phải chờ khi đang nạp lại ngầm."""
        with self._lock:
            hit = self._tails
            if hit and hit[0] == key and (not force or time.monotonic() - hit[1] < TAIL_MAX_AGE):
                return hit[2], hit[3]  # luồng khác vừa nạp xong
            started = time.monotonic()
            maxt, rows = store.candle_tails(TAIL_DAYS, Candle.time, Candle.open, Candle.high, Candle.low, Candle.close, Candle.volume)
            data = {}
            for sym, t, o, h, l, c, v in rows:
                cols = data.get(sym)
                if cols is None:
                    cols = data[sym] = (array("q"), array("d"), array("d"), array("d"), array("d"), array("d"))
                cols[0].append(int(t))
                cols[1].append(float(o))
                cols[2].append(float(h))
                cols[3].append(float(l))
                cols[4].append(float(c))
                cols[5].append(float(v or 0))
            self._tails = (key, time.monotonic(), data, maxt)
            log.info("Bộ lọc: nạp đuôi nến %d mã, %d dòng, %.1f giây", len(data), len(rows), time.monotonic() - started)
            return data, maxt

    def index_closes(self, since):
        """{unix giây 00:00 UTC: giá đóng cửa} nến ngày VN-Index từ `since` (VNDirect qua services/history.py), giữ INDEX_TTL
        giây. Chỉ gọi khi bộ lọc có tiêu chí so với thị trường; ném HistoryError khi nguồn lỗi."""
        with self._index_lock:
            hit = self._index
            if hit and time.monotonic() - hit[0] < INDEX_TTL and hit[1] <= since:
                return hit[2]
            res = current_app.extensions["history"].candles(INDEX_SYMBOL, "D", start=since, is_index=True)
            closes = {int(c["time"]): float(c["close"]) for c in res["candles"] if c.get("close") is not None}
            self._index = (time.monotonic(), since, closes)
            return closes

    def foreign(self, store_time):
        """(({mã: {time: mua − bán (đồng)}}, {mã: (room tối đa, room còn)}), phiên mới nhất đã nạp) từ bảng foreign_flows."""
        key = (str(db.engine.url), store_time)
        with self._foreign_lock:
            hit = self._foreign
            if hit and hit[0] == key and time.monotonic() - hit[1] < FOREIGN_TTL:
                return hit[2], hit[3]
            nets, rooms, latest = {}, {}, None
            for sym, t, net, total, left in store.foreign_tails(store_time - FOREIGN_DAYS * 86400):
                nets.setdefault(sym, {})[int(t)] = net
                rooms[sym] = (total, left)  # sắp theo time: phiên mới nhất ghi đè
                latest = t if latest is None or t > latest else latest
            self._foreign = (key, time.monotonic(), (nets, rooms), latest)
            return self._foreign[2], latest

    def live_bars(self, symbols, now, max_age=LIVE_TTL):
        """(ngày ISO, {mã: nến VPS}, giờ lấy ISO) dùng lại nếu lấy trong max_age giây cùng ngày; ném VpsError khi lỗi."""
        if self.vps is None:
            raise VpsError("VPS đang tắt (VPS_ENABLED=0)")
        day = now.date().isoformat()
        with self._live_lock:
            hit = self._live
            if hit and hit[1] == day and time.monotonic() - hit[0] < max_age:
                return hit[1], hit[2], hit[3]
            bars = self.vps.market_bars(symbols)
            self._live = (time.monotonic(), day, bars, now.strftime("%H:%M"))
            return day, bars, self._live[3]


def data():
    return current_app.extensions["filter_data"]


# ---------- Kiểm tra spec ----------
def _param(spec, raw):
    key, kind = spec["key"], spec["type"]
    value = raw.get(key, spec["default"]) if isinstance(raw, dict) else spec["default"]
    if value in (None, ""):
        if spec.get("optional"):
            return None
        value = spec["default"]
    if kind == "choice":
        allowed = [o["value"] for o in spec["options"]]
        if value not in allowed:
            raise ValueError(f"{spec['label']}: '{value}' không hợp lệ (chọn {', '.join(map(str, allowed))})")
        return value
    try:
        num = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{spec['label']} phải là số") from None
    if num != num or num in (float("inf"), float("-inf")):
        raise ValueError(f"{spec['label']} phải là số")
    num = max(spec.get("min", num), min(spec.get("max", num), num))
    return int(round(num)) if kind == "int" else num


def normalize_condition(raw):
    """{id, params, required} -> bản đã kiểm tra, tham số đủ (mặc định cho phần thiếu, kẹp trong khoảng hợp lệ)."""
    if not isinstance(raw, dict) or raw.get("id") not in CRITERIA:
        cid = raw.get("id") if isinstance(raw, dict) else raw
        raise ValueError(f"Tiêu chí không có: {cid!r}")
    c = CRITERIA[raw["id"]]
    params = {p["key"]: _param(p, raw.get("params") or {}) for p in c["params"]}
    if "min" in params and "max" in params and None not in (params["min"], params["max"]) and params["min"] > params["max"]:
        raise ValueError(f"{c['label']}: 'Từ' phải nhỏ hơn hoặc bằng 'Đến'")
    if "short" in params and "long" in params and params["short"] >= params["long"]:
        raise ValueError(f"{c['label']}: MA ngắn phải nhỏ hơn MA dài")
    if "mid" in params and not params["short"] < params["mid"] < params["long"]:
        raise ValueError(f"{c['label']}: phải có MA ngắn < MA vừa < MA dài")
    if raw["id"] == "macd_cross" or raw["id"] == "macd_state":
        if params["fast"] >= params["slow"]:
            raise ValueError(f"{c['label']}: EMA nhanh phải nhỏ hơn EMA chậm")
    return {"id": raw["id"], "params": params, "required": bool(raw.get("required"))}


def normalize_spec(raw):
    """Spec người dùng (hoặc trợ lý AI) gửi -> spec đầy đủ đã kiểm tra. Sai thì ValueError kèm lời báo tiếng Việt.

    raw: {preset?, name?, conditions: [{id, params, required?}], logic: all|any|min, min_match?, exchanges?, groups?, limit?}.
    Có preset thì lấy điều kiện của mẫu đó, các trường khác gửi kèm (sàn, nhóm ngành, giới hạn) vẫn áp dụng."""
    if not isinstance(raw, dict):
        raise ValueError("Bộ lọc phải là một đối tượng JSON")
    merged = raw
    if raw.get("preset"):
        preset = PRESET_IDS.get(raw["preset"])
        if not preset:
            raise ValueError(f"Bộ lọc mẫu không có: {raw['preset']!r}")
        merged = copy.deepcopy(preset["spec"])
        merged["name"] = preset["name"]
        merged.update({k: raw[k] for k in ("exchanges", "groups", "limit") if raw.get(k) is not None})
    conds = merged.get("conditions") or []
    if not isinstance(conds, list) or not conds:
        raise ValueError("Chưa có điều kiện nào")
    if len(conds) > MAX_CONDITIONS:
        raise ValueError(f"Tối đa {MAX_CONDITIONS} điều kiện")
    conditions = [normalize_condition(c) for c in conds]
    logic = merged.get("logic", "all")
    if logic not in LOGICS:
        raise ValueError("logic phải là all (tất cả), any (ít nhất một) hoặc min (ít nhất K)")
    try:
        min_match = int(merged.get("min_match") or 1)
    except (TypeError, ValueError):
        raise ValueError("min_match phải là số nguyên") from None
    min_match = max(1, min(len(conditions), min_match))
    exchanges = merged.get("exchanges") or list(EXCHANGES)
    if not isinstance(exchanges, list) or any(e not in EXCHANGES for e in exchanges):
        raise ValueError(f"Sàn phải thuộc {', '.join(EXCHANGES)}")
    groups = merged.get("groups") or []
    if not isinstance(groups, list) or len(groups) > MAX_GROUPS or any(not isinstance(g, str) or len(g) > 64 for g in groups):
        raise ValueError("Danh sách nhóm ngành không hợp lệ")
    try:
        limit = int(merged.get("limit") or DEFAULT_LIMIT)
    except (TypeError, ValueError):
        raise ValueError("limit phải là số nguyên") from None
    name = str(merged.get("name") or "").strip()[:80]
    return {"name": name, "conditions": conditions, "logic": logic, "min_match": min_match,
            "exchanges": [e for e in EXCHANGES if e in exchanges], "groups": groups, "limit": max(1, min(MAX_LIMIT, limit))}


def _param_text(p, v):
    if v is None:
        return None
    if p["type"] == "choice":
        return next(o["label"] for o in p["options"] if o["value"] == v)
    if p["type"] == "int":
        return vn(v)
    return vn(v, 2).rstrip("0").rstrip(",")  # 1,50 -> 1,5; 5.000,00 -> 5.000


def condition_text(cond):
    """"RSI trong khoảng (số phiên 14, từ 50, đến 70)" — để hiện trên giao diện, ghi chú tín hiệu và về sau gửi trợ lý AI."""
    c = CRITERIA[cond["id"]]
    # Ngưỡng tùy chỉnh (advanced) chỉ ghi khi người dùng đổi khỏi mặc định, để câu mô tả không dài cả chục ô.
    parts = [f"{p['label'].lower()} {t}" for p in c["params"]
             if not (p.get("advanced") and cond["params"].get(p["key"]) == p["default"])
             and (t := _param_text(p, cond["params"].get(p["key"])))]
    return f"{c['label']} ({', '.join(parts)})" + (" [bắt buộc]" if cond.get("required") else "")


def describe(spec):
    head = {"all": "Thỏa tất cả", "any": "Thỏa ít nhất một", "min": f"Thỏa ít nhất {spec['min_match']}/{len(spec['conditions'])}"}
    return f"{head[spec['logic']]}: " + "; ".join(condition_text(c) for c in spec["conditions"])


# ---------- Dữ liệu ----------
def _universe():
    """[(ticker, symbol, exchange, name, nhóm ngành)] của cổ phiếu đang giao dịch, và {ticker: dòng fundamentals}."""
    funds = {}
    cols = [c.name for c in Fundamental.__table__.columns]
    for row in db.session.execute(select(Fundamental)).scalars():
        funds[row.ticker] = {c: getattr(row, c) for c in cols}
    rows = db.session.execute(
        select(Symbol.ticker, Symbol.symbol, Symbol.exchange, Symbol.name, Symbol.group_name)
        .where(Symbol.active.is_(True), Symbol.type == "stock")
    ).all()
    out = [(t, s, e, n, g or (funds.get(t) or {}).get("sector")) for t, s, e, n, g in rows]
    return out, funds


def _merge_live(cols, store_time, bar, day_ts, partial, fraction):
    """Nến kho + nến VPS hôm nay -> Series, hoặc lý do không ghép (chuỗi)."""
    t, o, h, l, c, v = cols
    if t[-1] >= day_ts:
        return "store"  # kho đã có nến hôm nay
    if t[-1] != store_time:
        return "stale"  # mã thiếu phiên mới nhất của kho (ngừng giao dịch, nạp lỗi)
    if bar["ref"] and abs(bar["ref"] / c[-1] - 1) > LIVE_REF_GAP:
        return "ref"
    return Series(None, t.tolist() + [day_ts], o.tolist() + [bar["open"]], h.tolist() + [bar["high"]], l.tolist() + [bar["low"]],
                  c.tolist() + [bar["close"]], v.tolist() + [float(bar["volume"])], live=True, partial=partial,
                  fraction=fraction, foreign_net=bar.get("foreign_net"))


def _same_bar(cols, bar):
    """Nến VPS trùng nến cuối trong kho (cùng giá đóng cửa, KL lệch dưới 2%): VPS còn là phiên cũ."""
    c, v = cols[4][-1], cols[5][-1]
    return bar["close"] == c and v > 0 and abs(bar["volume"] - v) / v < 0.02


def levels(s, lookback=LEVEL_BARS):
    """(hỗ trợ, kháng cự) theo đỉnh, đáy xoay (N = 3, như Price Action của trợ lý) quanh giá hiện tại.

    Hỗ trợ: đáy xoay gần nhất nằm dưới giá; không có thì đáy thấp nhất 20 phiên (nếu dưới giá). Kháng cự: đỉnh xoay gần nhất nằm
    trên giá, tính cả đỉnh 3 phiên gần nhất (chưa đủ nến bên phải để thành đỉnh xoay); giá đang ở đỉnh thì None."""
    candles = s.tuples(lookback)
    if len(candles) < 10:
        return None, None
    price = s.c[-1]
    piv = price_action.pivots(candles)
    lows = [p["price"] for p in piv if p["kind"] == "L" and p["price"] < price]
    highs = [p["price"] for p in piv if p["kind"] == "H" and p["price"] > price]
    recent = max(s.h[-3:])
    if recent > price:
        highs.append(recent)
    floor20 = min(s.l[-20:])
    support = max(lows) if lows else (floor20 if floor20 < price else None)
    return support, (min(highs) if highs else None)


# ---------- Chạy ----------
def _extra(fn, s):
    try:
        return fn(s)
    except Exception:  # noqa: BLE001 — số liệu thêm của một mã lỗi không làm hỏng cả lần lọc
        log.exception("Bộ lọc: tính số liệu thêm lỗi ở mã %s", s.symbol)
        return None


def _evaluate(cond, s, fund, ctx):
    c = CRITERIA[cond["id"]]
    need = min(c["bars"](cond["params"]), MAX_NEED)
    if len(s) < max(need, 2):
        return None, None, f"Chưa đủ nến (cần {need} phiên)"
    return c["test"](s, fund, cond["params"], ctx)


def run(raw_spec, live="auto", now=None, live_max_age=LIVE_TTL, track=(), only=None, extra=None):
    """Lọc toàn thị trường theo spec. live: "auto" (dùng giá trong phiên VPS khi đang trong giờ và VPS bật), True, False.

    Trả {name, description, spec, count, scanned, items, store_time, live, warnings, elapsed_ms}. Mỗi item: ticker, symbol, name,
    exchange, group, close (đồng), change (% so với phiên trước), volume, value (GTGD phiên cuối, đồng), liquidity (GTGD TB20, tỷ),
    live (nến cuối từ giá trong phiên), score / total (số điều kiện đạt / tổng), passed, checks [{ok, value, text}] theo thứ tự
    điều kiện, support, resistance (đồng).

    track: mã (dạng FPT) cần theo dõi dù đạt hay không (trang Tín hiệu): tính đủ mọi điều kiện, trả thêm `tracked`
    {mã: {ticker, close, time, live, passed, score, checks, in_scope}}; in_scope False là mã ngoài sàn/nhóm ngành của bộ lọc.

    only: chỉ xét các mã này (dạng FPT), ví dụ trang Tín hiệu hỏi "mã nào trong mấy mã này đạt Nhóm 1". extra: hàm nhận Series,
    trả dict gắn vào `extra` của mỗi item và mỗi mã theo dõi (trang Tín hiệu tính ATR, cản phía trên); lỗi thì `extra` là None."""
    started = time.monotonic()
    track = set(track)
    spec = normalize_spec(raw_spec)
    now = now or _vn_now()
    fd = data()
    tails, store_time = fd.tails()
    universe, funds = _universe()
    warnings = []
    if not tails:
        raise LookupError("Kho nến trống: chạy flask refresh-candles trước")

    allowed = set(spec["exchanges"])
    groups = set(spec["groups"])
    picked = [u for u in universe if u[2] in allowed and (not groups or u[4] in groups) and u[1] in tails]
    if only is not None:
        only = set(only)
        picked = [u for u in picked if u[1] in only]

    # Giá trong phiên
    live_info = {"used": False, "day": None, "time": None, "merged": 0, "partial": False, "note": None, "error": None}
    want_live = live is True or (live == "auto" and fd.vps is not None and live_window(now))
    bars, day_ts, partial, fraction = {}, None, False, 1.0
    if want_live:
        day_ts = day_start(now.date())
        if store_time and store_time >= day_ts:
            live_info["note"] = "Kho đã có nến hôm nay, không cần giá trong phiên"
        elif not live_window(now):
            live_info["note"] = "Ngoài giờ giao dịch (thứ Hai – thứ Sáu, 9:00 – 20:00), dùng nến cuối ngày"
        else:
            try:
                day, bars, fetched = fd.live_bars([u[1] for u in universe], now, live_max_age)
                live_info.update(day=day, time=fetched)
                pairs = [(tails[sym], bars[sym]) for sym in bars if sym in tails]
                if pairs and sum(_same_bar(c, b) for c, b in pairs) / len(pairs) >= STALE_SHARE:
                    live_info["note"] = "Giá VPS trùng phiên cuối trong kho (ngày nghỉ hoặc chưa vào phiên), dùng nến cuối ngày"
                    bars = {}
                else:
                    fraction = max(MIN_FRACTION, session_fraction(now))
                    partial = fraction < 1
                    live_info.update(used=True, partial=partial, fraction=round(fraction, 3))
            except VpsError as exc:
                live_info["error"] = str(exc)
                warnings.append(f"Không lấy được giá trong phiên từ VPS ({exc}): lọc trên nến cuối ngày của kho")
                bars = {}

    ctx = {}
    if any(c["id"] == "valuation_vs_sector" for c in spec["conditions"]):
        ctx["sector_median"] = sector_medians(funds, {u[0]: u[4] for u in universe})
    needs = {CRITERIA[c["id"]]["needs"] for c in spec["conditions"]}
    if "index" in needs:
        try:
            ctx["index"] = fd.index_closes(store_time - TAIL_DAYS * 86400)
        except HistoryError as exc:
            ctx["index_error"] = "Không lấy được nến VN-Index"
            warnings.append(f"Không lấy được nến VN-Index từ VNDirect ({exc}): các điều kiện so với thị trường không đạt")
    if "rank" in needs:
        stocks = {u[1] for u in universe}
        scores = {sym: sc for sym, cols in tails.items()
                  if sym in stocks and cols[0][-1] == store_time and (sc := rs_score(cols[4])) is not None}
        ordered = sorted(scores, key=scores.get)
        ctx["rs_rank"] = {sym: 1 + (98 * i // max(1, len(ordered) - 1)) for i, sym in enumerate(ordered)}
    fnets = rooms = None
    if "foreign" in needs:
        (fnets, rooms), flatest = fd.foreign(store_time)
        if flatest is None:
            warnings.append("Chưa có dữ liệu khối ngoại theo phiên: chạy flask refresh-foreign")
        elif flatest < store_time:
            day = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%d/%m")  # noqa: E731
            warnings.append(f"Khối ngoại mới nạp tới phiên {day(flatest)}, kho nến tới {day(store_time)}: điều kiện cần phiên "
                            f"{day(store_time)} không đạt (chạy flask refresh-foreign)")

    conds = spec["conditions"]
    # Xét tiêu chí rẻ trước (cơ bản, thanh khoản), tiêu chí nặng (Ichimoku, Price Action, DMI) sau; mã chắc chắn trượt thì dừng sớm.
    order = sorted(range(len(conds)), key=lambda i: (not conds[i]["required"], COST.get(conds[i]["id"], 1)))
    max_fails = {"all": 0, "any": len(conds) - 1, "min": len(conds) - spec["min_match"]}[spec["logic"]]
    skipped = {"ref": 0, "stale": 0}
    errors = {}
    items = []
    picked_set = {u[1] for u in picked}
    rows = picked + [u for u in universe if u[1] in track and u[1] not in picked_set and u[1] in tails]
    tracked = {}
    for ticker, sym, exch, name, group in rows:
        cols = tails[sym]
        s = None
        bar = bars.get(sym)
        if bar:
            merged = _merge_live(cols, store_time, bar, day_ts, partial, fraction)
            if isinstance(merged, Series):
                s = merged
                s.symbol = sym
                live_info["merged"] += 1
            elif merged in skipped:
                skipped[merged] += 1
        if s is None:
            s = Series(sym, *cols)
        if fnets is not None:
            nets = fnets.get(sym, {})
            s.fnet = [nets.get(int(t)) for t in s.t]
            if s.live:
                s.fnet[-1] = s.foreign_net  # phiên hôm nay chưa có trong bảng: lấy của bảng giá VPS
            s.room = rooms.get(sym)
        full = sym in track  # mã đang theo dõi ở trang Tín hiệu: tính đủ mọi điều kiện để ghi lý do khi loại
        in_scope = sym in picked_set
        fund = funds.get(ticker)
        ctx["group"] = group
        ctx["exchange"] = exch
        checks = [None] * len(conds)
        fails, failed = 0, not in_scope
        for idx in order:
            cond = conds[idx]
            try:
                ok, value, text = _evaluate(cond, s, fund, ctx)
            except Exception:  # noqa: BLE001 — một tiêu chí lỗi không làm hỏng cả lần lọc
                if cond["id"] not in errors:
                    log.exception("Bộ lọc: tiêu chí %s lỗi ở mã %s", cond["id"], sym)
                errors[cond["id"]] = errors.get(cond["id"], 0) + 1
                ok, value, text = None, None, "Lỗi khi tính"
            checks[idx] = {"ok": ok, "value": None if value is None else round(float(value), 4), "text": text}
            if not ok:
                fails += 1
                if cond["required"] or fails > max_fails:
                    failed = True
                    if not full:
                        break  # chắc chắn không đạt: khỏi tính các tiêu chí còn lại (thường là tiêu chí nặng)
        score = sum(1 for ch in checks if ch and ch["ok"])
        more = _extra(extra, s) if extra and (full or not failed) else None
        if full:
            tracked[sym] = {"ticker": ticker, "close": s.c[-1], "time": int(s.t[-1]), "live": s.live, "passed": not failed,
                            "score": score, "checks": checks, "in_scope": in_scope, "extra": more}
        if failed:
            continue
        close, prev = s.c[-1], s.c[-2] if len(s) > 1 else None
        vals = s.values
        liquidity = sum(vals[-20:]) / min(20, len(vals)) / 1e9
        support, resistance = levels(s)
        items.append({
            "ticker": ticker, "symbol": sym, "name": name, "exchange": exch, "group": group,
            "close": round(close, 2), "change": round((close / prev - 1) * 100, 2) if prev else None,
            "volume": int(s.v[-1]), "value": round(close * s.v[-1]), "liquidity": round(liquidity, 2),
            "live": s.live, "time": int(s.t[-1]), "score": score, "total": len(checks), "passed": True, "checks": checks,
            "support": round(support, 2) if support else None, "resistance": round(resistance, 2) if resistance else None,
            **({"extra": more} if extra else {}),
        })

    if skipped["ref"]:
        warnings.append(f"{skipped['ref']} mã không ghép giá trong phiên vì tham chiếu VPS lệch kho > {round(LIVE_REF_GAP * 100)}% "
                        "(có thể vừa chia cổ tức, tách cổ phiếu; kho cập nhật sau 15:30)")
    for cid, n in errors.items():
        warnings.append(f"Tiêu chí '{CRITERIA[cid]['label']}' lỗi khi tính ở {n} mã")
    if any(c["id"] == "foreign_net" for c in spec["conditions"]) and not live_info["used"]:
        warnings.append("Điều kiện khối ngoại chỉ có dữ liệu khi lọc bằng giá trong phiên")

    items.sort(key=lambda it: (-it["score"], -it["liquidity"]))
    return {
        "name": spec["name"], "description": describe(spec), "spec": spec,
        "conditions": [{"id": c["id"], "label": CRITERIA[c["id"]]["label"], "text": condition_text(c),
                        "unit": CRITERIA[c["id"]]["unit"], "group": CRITERIA[c["id"]]["group"]} for c in spec["conditions"]],
        "count": len(items), "scanned": len(picked), "items": items[:spec["limit"]], "tracked": tracked,
        "store_time": store_time, "live": live_info, "warnings": warnings,
        "elapsed_ms": round((time.monotonic() - started) * 1000),
    }


def symbol_presets(symbol):
    """Một mã (dạng FPT) so với mọi bộ lọc mẫu, trên nến cuối ngày của kho: bốn bộ đã backtest kèm từng điều kiện, các mẫu khác chỉ kê
    mẫu đang đạt. ValueError nếu kho không có nến của mã."""
    tested, others, last = [], [], None
    for p in PRESETS:
        got = run({"preset": p["id"]}, live=False, only={symbol}, track={symbol})["tracked"].get(symbol)
        if got is None:
            raise ValueError(f"Kho chưa có nến của mã {symbol}")
        last = got["time"]
        head = {"id": p["id"], "name": p["name"], "backtest": backtest_of(p["id"])}
        if p["category"] == TESTED:
            tested.append({**head, "passed": got["passed"], "met": got["score"], "checks": [{"ok": bool(c["ok"]), "text": c["text"]} for c in got["checks"]]})
        elif got["passed"] and p["id"] not in SELL_PRESETS:
            others.append(head)
    day = datetime.fromtimestamp(last, timezone.utc)
    return {"symbol": symbol, "tested": tested, "others": others, "basis": f"Xét trên nến phiên {day:%d/%m/%Y}."}
