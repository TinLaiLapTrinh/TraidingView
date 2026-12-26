"""Phép tính thuần (không database) của trang Quản lý danh mục: tín hiệu từng mã, mức tín hiệu của từng mã khách giữ, gộp tổng hợp.

Thiết kế người dùng chốt 26/12/2026. Mọi số quy tắc ở portfolio_rules.py (R). Tín hiệu chấm tại phiên cuối của nến ngày trong
kho (giá điều chỉnh, đồng), xét từ trên xuống, gặp điều kiện đúng đầu tiên thì dừng:

1. Thủng cắt lỗ: đóng cửa dưới giá cắt lỗ đặt cho khách (riêng từng khách). Chỉ báo, không tự xóa mã khỏi danh mục.
2. Thủng hỗ trợ: đóng cửa dưới Kijun, đáy cũ, dao găm 65, 129, hoặc SuperTrend đang giảm. Ghi rõ mốc nào, từ ngày nào.
3. Chú ý: từ SIDE_WARN_MIN tín hiệu phụ nghiêng giảm, hoặc vừa cắt xuống (MA10/20, MA50/200, Tenkan/Kijun).
4. Vượt đỉnh: đóng cửa vượt đỉnh 20 phiên trong vài phiên gần nhất và vẫn trên mức đó: có thể gia tăng, hỗ trợ dời lên mức vừa vượt.
5. Giữ: còn lại; ghi mốc hỗ trợ gần nhất và khoảng cách.

Các phương pháp nói ngược nhau thì ghi vào `notes` (người dùng 25/12/2026: "nếu xung đột hãy note thông báo").
Thiếu dữ liệu thì mức là None kèm lý do, không đoán.
"""

from datetime import datetime, timezone

from . import indicators as ta
from . import portfolio_rules as R

SUPPORT_KEYS = {"kijun": "kijun", "supertrend": "supertrend", "day_cu": "day_cu", "dao_gam_trung": "mid_medium",
                "dao_gam_dai": "mid_long"}
LONG_SUPPORTS = ("dao_gam_trung", "dao_gam_dai")
CROSS_CODES = ("ma10_20", "ma50_200", "tenkan_kijun")  # tín hiệu phụ có sự kiện cắt


# ---------- Định dạng ----------

def _day(ts):
    return datetime.fromtimestamp(ts, timezone.utc).date()


def _vn(ts):
    return _day(ts).strftime("%d/%m/%Y")


def _n(x, digits=0):
    """Số kiểu Việt Nam: 24300 -> "24.300", 3.25 (1 chữ số) -> "3,3"; None -> "—"."""
    if x is None:
        return "—"
    return f"{x:,.{digits}f}".replace(",", "\0").replace(".", ",").replace("\0", ".")


def _pct(x):
    return "—" if x is None else ("+" if x > 0 else "−" if x < 0 else "") + _n(abs(x), 1) + "%"


def _round(x, digits=2):
    return None if x is None else round(x, digits)


def _distance(value, close):
    return None if value is None or not close else (value / close - 1) * 100


def _shift(values):
    """Lùi một phiên: giá trị của phiên trước đặt vào phiên này."""
    return [None] + values[:-1]


# ---------- Chuỗi chỉ báo ----------

def series(candles):
    """Nến ngày cũ -> mới [{time, high, low, close}] -> dict các mảng dài bằng số nến (ô chưa đủ dữ liệu là None)."""
    t = [x["time"] for x in candles]
    h, lo, c = ([x[k] for x in candles] for k in ("high", "low", "close"))
    st_line, st_trend = ta.supertrend(h, lo, c, R.SUPERTREND_PERIOD, R.SUPERTREND_FACTOR)
    macd, macd_signal, _ = ta.macd(c, R.MACD_FAST, R.MACD_SLOW, R.MACD_SIGNAL)
    di_plus, di_minus, _, adx = ta.dmi(h, lo, c, R.DMI_PERIOD)
    aroon_up, aroon_down = ta.aroon(h, lo, R.AROON_PERIOD)
    return {
        "time": t, "high": h, "low": lo, "close": c,
        "kijun": ta.midpoint(h, lo, R.KIJUN_PERIOD), "tenkan": ta.midpoint(h, lo, R.TENKAN_PERIOD),
        "mid_medium": ta.midpoint(h, lo, R.MID_MEDIUM), "mid_long": ta.midpoint(h, lo, R.MID_LONG),
        "day_cu": _shift(ta.lowest(lo, R.OLD_LOW_SESSIONS)),  # đáy cũ: không tính phiên đang xét
        "high_prev": _shift(ta.highest(h, R.BREAKOUT_HIGH_SESSIONS)),  # đỉnh 20 phiên trước phiên đang xét
        "supertrend": st_line, "supertrend_trend": st_trend,
        "sma": {n: ta.sma(c, n) for fast, slow, *_ in R.CROSS_PAIRS for n in (fast, slow)},
        "rsi": ta.rsi(c, R.RSI_PERIOD), "macd": macd, "macd_signal": macd_signal,
        "di_plus": di_plus, "di_minus": di_minus, "adx": adx, "aroon_up": aroon_up, "aroon_down": aroon_down,
    }


# ---------- Mốc hỗ trợ ----------

def _held(s, code, i):
    """Còn giữ mốc tại phiên i: đóng cửa ≥ mốc; SuperTrend thì xu hướng đang tăng (đường nằm dưới giá). None khi thiếu dữ liệu."""
    if code == "supertrend":
        trend = s["supertrend_trend"][i]
        return None if trend is None else trend == 1
    v = s[SUPPORT_KEYS[code]][i]
    return None if v is None else s["close"][i] >= v


def supports_of(s, i):
    """[{code, name, value, distance_pct, held, since, sessions}] tại phiên i. Mốc đã thủng: since là ngày bắt đầu nằm dưới mốc
    (dd/mm/yyyy), sessions là số phiên đã nằm dưới tính cả phiên i; since None khi thủng từ trước khoảng dữ liệu."""
    close = s["close"][i]
    out = []
    for code, name in R.SUPPORTS:
        v = s[SUPPORT_KEYS[code]][i]
        held = _held(s, code, i)
        since = sessions = None
        if held is False:
            j = i
            while j > 0 and _held(s, code, j - 1) is False:
                j -= 1
            if j > 0 and _held(s, code, j - 1) is True:
                since = _vn(s["time"][j])
            sessions = i - j + 1
        out.append({"code": code, "name": name, "value": _round(v), "distance_pct": _round(_distance(v, close)),
                    "held": held, "since": since, "sessions": sessions})
    return out


def nearest_support(supports, close):
    """Mốc còn giữ cao nhất nằm dưới giá (gần giá nhất), None khi không có."""
    held = [x for x in supports if x["held"] and x["value"] is not None and x["value"] <= close]
    return max(held, key=lambda x: x["value"]) if held else None


# ---------- Vượt đỉnh ----------

def breakout_of(s, i):
    """Cú vượt đỉnh 20 phiên gần nhất trong BREAKOUT_RECENT phiên, giá vẫn trên mức vừa vượt: {date, level, distance_pct} | None."""
    for j in range(i, max(0, i - R.BREAKOUT_RECENT + 1) - 1, -1):
        level = s["high_prev"][j]
        if level is not None and s["close"][j] > level:
            if s["close"][i] <= level:
                return None
            return {"date": _vn(s["time"][j]), "level": _round(level), "distance_pct": _round(_distance(level, s["close"][i]))}
    return None


# ---------- Tín hiệu phụ ----------

def _lean(a, b):
    if a is None or b is None:
        return None
    return "tang" if a > b else "giam" if a < b else "trung_tinh"


def _last_cross(a, b, i, within):
    """(phiên, 'len' | 'xuong') của lần a cắt b gần nhất trong `within` phiên tính tới i (cả phiên i), không có thì None."""
    for j in range(i, max(0, i - within + 1) - 1, -1):
        if j < 1 or None in (a[j - 1], b[j - 1], a[j], b[j]):
            return None
        if a[j - 1] <= b[j - 1] and a[j] > b[j]:
            return j, "len"
        if a[j - 1] >= b[j - 1] and a[j] < b[j]:
            return j, "xuong"
    return None


def _cross_event(s, cross, up_name=None, down_name=None):
    if cross is None:
        return None
    j, way = cross
    return {"date": _vn(s["time"][j]), "direction": way, "label": up_name if way == "len" else down_name}


def _with_event(text, event):
    if not event or not text:
        return text
    text += f"; vừa cắt {'lên' if event['direction'] == 'len' else 'xuống'} ngày {event['date']}"
    return text + (f" ({event['label']})" if event["label"] else "")


def side_signals(s, i):
    """Bảy tín hiệu phụ tại phiên i: [{code, name, lean ('tang' | 'giam' | 'trung_tinh' | None), event, text}].
    SuperTrend không nằm ở đây vì đã là mốc hỗ trợ."""
    out = []

    def add(code, name, lean, text, event=None):
        out.append({"code": code, "name": name, "lean": lean, "event": event, "text": text})

    for fast, slow, up_name, down_name in R.CROSS_PAIRS:
        a, b = s["sma"][fast], s["sma"][slow]
        lean = _lean(a[i], b[i])
        event = _cross_event(s, _last_cross(a, b, i, R.CROSS_WARN_RECENT), up_name, down_name)
        text = None if lean is None else f"MA{fast} {'trên' if lean == 'tang' else 'dưới'} MA{slow}"
        add(f"ma{fast}_{slow}", f"MA{fast} / MA{slow}", lean, _with_event(text, event), event)

    lean = _lean(s["tenkan"][i], s["kijun"][i])
    event = _cross_event(s, _last_cross(s["tenkan"], s["kijun"], i, R.CROSS_WARN_RECENT))
    text = None if lean is None else f"Tenkan {'trên' if lean == 'tang' else 'dưới'} Kijun"
    add("tenkan_kijun", f"Tenkan {R.TENKAN_PERIOD} / Kijun {R.KIJUN_PERIOD}", lean, _with_event(text, event), event)

    rsi = s["rsi"][i]
    zone = None if rsi is None else ("quá mua" if rsi >= R.RSI_HIGH else "quá bán" if rsi <= R.RSI_LOW else None)
    add("rsi", f"RSI {R.RSI_PERIOD}", _lean(rsi, R.RSI_MID),
        None if rsi is None else f"RSI {_n(rsi, 1)} {'trên' if rsi > R.RSI_MID else 'dưới'} {R.RSI_MID}" + (f", vùng {zone}" if zone else ""))

    m, sig = s["macd"][i], s["macd_signal"][i]
    add("macd", f"MACD {R.MACD_FAST}, {R.MACD_SLOW}, {R.MACD_SIGNAL}", _lean(m, sig),
        None if m is None or sig is None else f"MACD {'trên' if m > sig else 'dưới'} đường tín hiệu, {'trên' if m > 0 else 'dưới'} 0")

    dip, dim, adx = s["di_plus"][i], s["di_minus"][i], s["adx"][i]
    add("dmi", f"DMI {R.DMI_PERIOD}", _lean(dip, dim),
        None if dip is None or dim is None else f"DI+ {'trên' if dip > dim else 'dưới'} DI−" +
        ("" if adx is None else f", ADX {_n(adx, 1)} ({'có xu hướng' if adx >= R.ADX_TREND else 'xu hướng yếu'})"))

    up, down = s["aroon_up"][i], s["aroon_down"][i]
    add("aroon", f"Aroon {R.AROON_PERIOD}", _lean(up, down),
        None if up is None or down is None else f"Aroon Up {_n(up)}, Down {_n(down)}")
    return out


# ---------- Tín hiệu một mã ----------

def _support_text(x):
    if x["code"] == "supertrend":
        text = x["name"] + " đảo giảm" + (f" ({_n(x['value'])})" if x["value"] is not None else "")
    else:
        text = f"{x['name']} {_n(x['value'])}"
    if x["since"]:
        text += f" từ {x['since']}"
    elif x["sessions"]:
        text += f" ({x['sessions']} phiên)"
    return text


def technical(candles):
    """Tín hiệu kỹ thuật của một mã tại phiên cuối (chưa xét giá cắt lỗ của khách).

    candles: nến ngày cũ -> mới.
    Trả {date, time, close, change_pct, level, level_name, summary, supports, nearest_support, side, breakout, watch, notes,
    missing}."""
    n = len(candles)
    base = {"date": None, "time": None, "close": None, "change_pct": None, "level": None, "level_name": None, "supports": [],
            "nearest_support": None, "side": [], "breakout": None, "watch": [], "notes": [], "missing": []}
    if n == 0:
        return {**base, "summary": "Không có nến trong kho", "missing": ["Không có nến trong kho"]}
    last = candles[-1]
    close = last["close"]
    prev = candles[-2]["close"] if n > 1 else None
    base.update(date=_day(last["time"]).isoformat(), time=last["time"], close=close,
                change_pct=_round((close / prev - 1) * 100) if prev else None)
    if n < R.MIN_SESSIONS:
        reason = f"Chưa đủ nến (có {n}, cần {R.MIN_SESSIONS} phiên)"
        return {**base, "summary": reason, "missing": [reason]}

    s = series(candles)
    i = n - 1
    supports = supports_of(s, i)
    broken = [x for x in supports if x["held"] is False]
    side = side_signals(s, i)
    known = [x for x in side if x["lean"] is not None]
    downs = [x for x in known if x["lean"] == "giam"]
    ups = [x for x in known if x["lean"] == "tang"]
    breakout = breakout_of(s, i)
    nearest = nearest_support(supports, close)
    missing = [f"{x['name']}: chưa đủ nến" for x in supports if x["held"] is None]
    missing += [f"{x['name']}: chưa đủ nến" for x in side if x["lean"] is None]
    side_down = len(downs) >= R.SIDE_WARN_MIN

    watch = []
    if side_down:
        watch.append(f"{len(downs)}/{len(known)} tín hiệu phụ nghiêng giảm: {', '.join(x['name'] for x in downs)}")
    for x in side:
        ev = x["event"]
        if x["code"] in CROSS_CODES and ev and ev["direction"] == "xuong":
            watch.append(f"{x['name']}: cắt xuống ngày {ev['date']}" + (f" ({ev['label']})" if ev["label"] else ""))

    if broken:
        level = R.LEVEL_BROKEN
        summary = "Thủng " + "; ".join(_support_text(x) for x in broken)
    elif watch:
        level = R.LEVEL_WATCH
        summary = watch[0] + (f" (+{len(watch) - 1} lý do)" if len(watch) > 1 else "")
    elif breakout:
        level = R.LEVEL_BREAKOUT
        summary = (f"Vượt đỉnh {R.BREAKOUT_HIGH_SESSIONS} phiên {_n(breakout['level'])} ngày {breakout['date']}: có thể gia tăng, "
                   f"hỗ trợ dời lên {_n(breakout['level'])}")
    else:
        level = R.LEVEL_HOLD
        summary = (f"Giữ: hỗ trợ gần nhất {nearest['name']} {_n(nearest['value'])} ({_pct(nearest['distance_pct'])})"
                   if nearest else "Giữ: chưa thủng mốc nào")

    notes = []
    if broken and len(ups) > len(downs):
        notes.append(f"Thủng hỗ trợ nhưng {len(ups)}/{len(known)} tín hiệu phụ còn nghiêng tăng")
    if broken and all(x["code"] in R.SHORT_SUPPORTS for x in broken) and \
            all(x["held"] for x in supports if x["code"] in LONG_SUPPORTS):
        notes.append("Mới thủng mốc ngắn hạn, giá còn trên hai dao găm")
    if breakout and (broken or side_down):
        notes.append(f"Vừa vượt đỉnh {R.BREAKOUT_HIGH_SESSIONS} phiên ngày {breakout['date']} nhưng "
                     + ("đang thủng hỗ trợ" if broken else f"{len(downs)}/{len(known)} tín hiệu phụ nghiêng giảm"))
    if not broken and not watch and len(downs) > len(ups):
        notes.append(f"Chưa vi phạm mốc nào nhưng {len(downs)}/{len(known)} tín hiệu phụ nghiêng giảm")

    return {**base, "level": level, "level_name": R.LEVEL_NAMES[level], "summary": summary, "supports": supports,
            "nearest_support": nearest, "side": side, "breakout": breakout, "watch": watch, "notes": notes, "missing": missing}


# ---------- Một mã khách giữ ----------

def position_view(pos, tech):
    """Ghép tín hiệu kỹ thuật với số của khách. pos: {qty, avg_cost, stop_loss, take_profit} (đồng, có thể None).

    Trả {close, value, pnl, pnl_pct, stop_hit, stop_distance_pct, take_profit_hit, level, level_name, summary, notes}."""
    tech = tech or {}
    close = tech.get("close")
    qty, cost = pos.get("qty"), pos.get("avg_cost")
    stop, take = pos.get("stop_loss"), pos.get("take_profit")
    stop_hit = None if close is None or stop is None else close < stop
    take_hit = None if close is None or take is None else close >= take
    level, summary = tech.get("level"), tech.get("summary")
    notes = list(tech.get("notes") or [])
    if stop_hit:
        level = R.LEVEL_STOP
        summary = f"Thủng cắt lỗ {_n(stop)} (đóng cửa {_n(close)})"
    if take_hit:
        notes.insert(0, f"Chạm giá chặn lãi {_n(take)}")
    return {
        "close": close,
        "value": _round(close * qty, 0) if close is not None and qty else None,
        "pnl": _round((close - cost) * qty, 0) if close is not None and cost and qty else None,
        "pnl_pct": _round((close / cost - 1) * 100) if close is not None and cost else None,
        "stop_hit": stop_hit,
        "stop_distance_pct": _round(_distance(stop, close)),
        "take_profit_hit": take_hit,
        "level": level,
        "level_name": R.LEVEL_NAMES.get(level),
        "summary": summary,
        "notes": notes,
    }


# ---------- Tổng hợp ----------

def aggregate(rows, techs, notes=None):
    """Gộp mã của mọi khách, mỗi mã một dòng.

    rows: [{client_id, client_code, symbol, qty, avg_cost, view}] với view = position_view(...). techs: {mã: technical(...)}.
    notes: {mã: ghi chú riêng}. Giá vốn bình quân gia quyền theo khối lượng, chỉ tính dòng có đủ khối lượng và giá vốn.
    Trả [{symbol, clients: [{id, code, qty, level}], client_count, qty, avg_cost, close, value, pnl_pct, level, level_name,
    summary, stop_hits: [mã khách], take_profit_hits: [mã khách], note}], sắp theo mã."""
    notes = notes or {}
    by = {}
    for r in rows:
        by.setdefault(r["symbol"], []).append(r)
    out = []
    for sym in sorted(by):
        items = sorted(by[sym], key=lambda r: r["client_code"])
        tech = techs.get(sym) or {}
        qty = sum(r["qty"] or 0 for r in items)
        costed = [r for r in items if r["qty"] and r["avg_cost"]]
        cost_qty = sum(r["qty"] for r in costed)
        avg_cost = sum(r["qty"] * r["avg_cost"] for r in costed) / cost_qty if cost_qty else None
        close = tech.get("close")
        out.append({
            "symbol": sym,
            "clients": [{"id": r["client_id"], "code": r["client_code"], "qty": r["qty"], "level": r["view"]["level"]}
                        for r in items],
            "client_count": len(items),
            "qty": qty,
            "avg_cost": _round(avg_cost),
            "close": close,
            "value": _round(close * qty, 0) if close is not None and qty else None,
            "pnl_pct": _round((close / avg_cost - 1) * 100) if close is not None and avg_cost else None,
            "level": tech.get("level"),
            "level_name": tech.get("level_name"),
            "summary": tech.get("summary"),
            "stop_hits": [r["client_code"] for r in items if r["view"]["stop_hit"]],
            "take_profit_hits": [r["client_code"] for r in items if r["view"]["take_profit_hit"]],
            "note": notes.get(sym),
        })
    return out
