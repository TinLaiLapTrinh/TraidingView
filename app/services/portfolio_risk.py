"""Phép tính thuần (không database, không mạng) cho phần tiền, NAV, rủi ro và hiệu suất của trang Quản lý danh mục.

Người dùng chốt 28/12/2026 theo ảnh mẫu bảng PMS/RMS: hai tiểu khoản cổ phiếu (TK thường, TK margin), ảnh chụp NAV mỗi ngày, sổ
lệnh Mua/Bán, chế độ thị trường theo tín hiệu VNINDEX. Mọi số quy tắc ở portfolio_rules.py (R). Giá, tiền là đồng; % là 0–100.

Định nghĩa:
- NAV tiểu khoản = tiền + giá trị cổ phiếu (khối lượng × giá đóng cửa trong kho) − dư nợ margin. NAV khách = cộng hai tiểu khoản.
- Sức mua: TK thường = tiền; TK margin = NAV ÷ tỷ lệ ký quỹ ban đầu − giá trị cổ phiếu đang giữ (không âm).
- Rủi ro chạm cắt lỗ của một mã = (giá − giá cắt lỗ) × khối lượng, không âm. Mã chưa đặt cắt lỗ: chưa biết (None), đếm riêng.
- Heat = tổng rủi ro chạm cắt lỗ ÷ NAV.
- Tỷ trọng = giá trị mã ÷ NAV (tab Từng khách: NAV khách; tab Tổng hợp: NAV mọi khách). Một mã ở hai tiểu khoản cộng lại khi so trần.
- Lợi nhuận một phiên = (NAV − nạp/rút trong phiên) ÷ NAV phiên trước − 1: bỏ ảnh hưởng của tiền nạp, rút.
"""

import bisect
import math
from datetime import datetime, timedelta

from . import portfolio_rules as R
from .portfolio import _n


def _r(x, digits=2):
    return None if x is None else round(x, digits)


def _z(x):
    return x or 0.0


# ---------- Tiểu khoản ----------

def stop_risk(close, stop, qty):
    """Số tiền mất thêm nếu giá về đúng giá cắt lỗ: (giá − cắt lỗ) × KL, không âm. Thiếu giá, KL hoặc cắt lỗ thì None."""
    if close is None or not qty or stop is None:
        return None
    return max(0.0, (close - stop) * qty)


def account_view(kind, cash, debt, rows):
    """Một tiểu khoản. rows: [{value, pnl, risk, qty, stop_loss}] các mã ở tiểu khoản này (số có thể None).

    Trả {kind, name, cash, debt, stock_value, nav, buying_power, pnl, risk, heat_pct, count, no_stop, cash_missing}."""
    held = [r for r in rows if r.get("qty")]
    stock = sum(_z(r.get("value")) for r in held)
    debt = _z(debt) if kind == R.ACCOUNT_MARGIN else 0.0
    nav = _z(cash) + stock - debt
    if kind == R.ACCOUNT_MARGIN:
        power = max(0.0, nav * 100 / R.MARGIN_INITIAL_PCT - stock) if nav > 0 else 0.0
    else:
        power = max(0.0, _z(cash))
    pnls = [r["pnl"] for r in held if r.get("pnl") is not None]
    risks = [r["risk"] for r in held if r.get("risk") is not None]
    risk = sum(risks)
    return {
        "kind": kind, "name": R.ACCOUNT_NAMES.get(kind, "Tổng"), "cash": cash, "debt": debt if kind == R.ACCOUNT_MARGIN else None,
        "stock_value": _r(stock, 0), "nav": _r(nav, 0), "buying_power": _r(power, 0),
        "pnl": _r(sum(pnls), 0) if pnls else None, "risk": _r(risk, 0),
        "heat_pct": _r(risk / nav * 100) if nav > 0 else None,
        "count": len(held), "no_stop": sum(1 for r in held if r.get("stop_loss") is None),
        "cash_missing": cash is None,
    }


def merge_views(views, name="Tổng"):
    """Cộng nhiều tiểu khoản (hoặc nhiều khách) thành một thẻ tổng; Heat tính lại trên NAV tổng."""
    def total(key):
        vals = [v[key] for v in views if v.get(key) is not None]
        return _r(sum(vals), 0) if vals else None

    nav = _z(total("nav"))
    risk = _z(total("risk"))
    return {
        "kind": None, "name": name, "cash": total("cash"), "debt": total("debt"), "stock_value": total("stock_value"),
        "nav": _r(nav, 0), "buying_power": total("buying_power"), "pnl": total("pnl"), "risk": _r(risk, 0),
        "heat_pct": _r(risk / nav * 100) if nav > 0 else None,
        "count": sum(v["count"] for v in views), "no_stop": sum(v["no_stop"] for v in views),
        "cash_missing": all(v["cash_missing"] for v in views) if views else True,
    }


# ---------- Tỷ trọng, ngành, cảnh báo ----------

def annotate(rows, nav, limits):
    """Thêm vào mỗi dòng (bản sao): weight_pct (% NAV), risk_pct (% NAV), contrib_pct (lãi/lỗ của mã góp bao nhiêu % NAV), symbol_pct (% NAV của mã đó cộng mọi tiểu khoản,
    mọi khách trong rows), over_cap (vượt trần một mã). rows cần {symbol, value, risk}."""
    by_symbol = {}
    for r in rows:
        by_symbol[r["symbol"]] = by_symbol.get(r["symbol"], 0.0) + _z(r.get("value"))
    out = []
    for r in rows:
        ok = nav is not None and nav > 0
        sym_pct = by_symbol[r["symbol"]] / nav * 100 if ok and r.get("value") is not None else None
        out.append({**r,
                    "weight_pct": _r(r["value"] / nav * 100) if ok and r.get("value") is not None else None,
                    "risk_pct": _r(r["risk"] / nav * 100) if ok and r.get("risk") is not None else None,
                    "contrib_pct": _r(r["pnl"] / nav * 100) if ok and r.get("pnl") is not None else None,
                    "symbol_pct": _r(sym_pct),
                    "over_cap": sym_pct is not None and sym_pct > limits["symbol_pct"]})
    return out


def sector_table(rows, nav, limits):
    """[{name, value, pct, over, symbols}] lớn trước; mã chưa có ngành gộp vào "Chưa phân ngành" (không so trần)."""
    groups = {}
    for r in rows:
        if not r.get("value"):
            continue
        g = groups.setdefault(r.get("sector") or "", {"value": 0.0, "symbols": set()})
        g["value"] += r["value"]
        g["symbols"].add(r["symbol"])
    out = []
    for name, g in groups.items():
        pct = g["value"] / nav * 100 if nav and nav > 0 else None
        out.append({"name": name or "Chưa phân ngành", "value": _r(g["value"], 0), "pct": _r(pct),
                    "over": bool(name) and pct is not None and pct > limits["sector_pct"], "symbols": sorted(g["symbols"])})
    return sorted(out, key=lambda x: -x["value"])


def _over(pct, cap):
    """% vượt trần: thêm chữ số lẻ khi làm tròn 1 chữ số ra bằng trần, để không có câu "chiếm 20,0% NAV, vượt trần 20,0%"."""
    d = 1
    while d < 3 and _n(pct, d) == _n(cap, d):
        d += 1
    return _n(pct, d)


def warnings(total, rows, sectors, limits):
    """Câu cảnh báo phần mềm tự so (chỉ có %, tên mã, ngành, số mã; không có tiền: ô AI dùng lại các câu này)."""
    out = []
    held = [r for r in rows if r.get("qty")]
    if held and total["cash_missing"]:
        out.append("Chưa nhập tiền: NAV chỉ gồm cổ phiếu nên tỷ trọng và Heat cao hơn thật")
    if held and (total["nav"] is None or total["nav"] <= 0):
        out.append("NAV không dương: kiểm tra lại tiền và dư nợ margin")
    no_price = sorted({r["symbol"] for r in held if r.get("value") is None})
    if no_price:
        out.append(f"Thiếu giá {', '.join(no_price)}: NAV thấp hơn thật")
    heat = total.get("heat_pct")
    if heat is not None and heat > limits["heat_pct"]:
        out.append(f"Heat {_over(heat, limits['heat_pct'])}% vượt trần {_n(limits['heat_pct'], 1)}% NAV")
    no_stop = sorted({r["symbol"] for r in held if r.get("stop_loss") is None})
    if no_stop:
        out.append(f"{len(no_stop)} mã chưa đặt giá cắt lỗ ({', '.join(no_stop)}): Heat chưa tính phần này")
    seen = set()
    for r in sorted(held, key=lambda r: -(r.get("symbol_pct") or 0)):
        if r.get("over_cap") and r["symbol"] not in seen:
            seen.add(r["symbol"])
            out.append(f"{r['symbol']}: chiếm {_over(r['symbol_pct'], limits['symbol_pct'])}% NAV, vượt trần một mã {_n(limits['symbol_pct'], 1)}%")
    for s in sectors:
        if s["over"]:
            out.append(f"Ngành {s['name']}: chiếm {_over(s['pct'], limits['sector_pct'])}% NAV, vượt trần một ngành {_n(limits['sector_pct'], 1)}%")
    return out


# ---------- Chế độ thị trường, định cỡ lệnh ----------

def regime(tech, limits, error=None):
    """Chế độ theo tín hiệu VNINDEX (tech = portfolio.technical(nến VNINDEX)). Chưa chấm được thì code None, % rủi ro giữ mức gốc
    và reason nói vì sao. Trả {code, name, factor, base_risk_pct, risk_pct, lock_buy, level, level_name, summary, date, close,
    reason}."""
    base = limits["risk_pct"]
    out = {"code": None, "name": "Chưa rõ", "factor": None, "base_risk_pct": base, "risk_pct": base, "lock_buy": False,
           "level": None, "level_name": None, "summary": None, "date": None, "close": None, "reason": None}
    if error:
        return {**out, "reason": f"Không lấy được VNINDEX ({error}): định cỡ theo % rủi ro gốc"}
    tech = tech or {}
    out.update(level=tech.get("level"), level_name=tech.get("level_name"), summary=tech.get("summary"),
               date=tech.get("date"), close=tech.get("close"))
    code = R.REGIME_OF_LEVEL.get(tech.get("level"))
    if code is None:
        return {**out, "reason": f"Chưa chấm được tín hiệu VNINDEX ({tech.get('summary') or 'không có nến'}): định cỡ theo % rủi ro gốc"}
    name, factor = next((n, f) for c, n, f in R.REGIMES if c == code)
    return {**out, "code": code, "name": name, "factor": factor, "risk_pct": _r(base * factor), "lock_buy": factor == 0,
            "reason": f"VNINDEX {tech.get('level_name')}: {tech.get('summary')}"}


def _lot(x):
    return max(0, int(math.floor(x / R.LOT)) * R.LOT) if x is not None and x > 0 else 0


def sizing(nav, buying_power, price, stop, limits, reg, open_risk, symbol_value):
    """Khối lượng gợi ý cho một lệnh mua: nhỏ nhất trong các giới hạn, làm tròn xuống lô 100.

    - Rủi ro mỗi lệnh: NAV × % rủi ro (đã nhân hệ số chế độ) ÷ (giá − cắt lỗ).
    - Heat còn lại: (NAV × trần Heat − rủi ro đang mở) ÷ (giá − cắt lỗ).
    - Trần một mã: (NAV × trần một mã − giá trị mã đang giữ) ÷ giá.
    - Sức mua tiểu khoản: sức mua ÷ giá.
    Thiếu cắt lỗ thì bỏ hai giới hạn đầu và ghi chú. Trả {qty, risk_pct, checks: [{code, name, qty, text}], binding, notes, lock_buy}."""
    if price is None or price <= 0:
        raise ValueError("Giá mua phải lớn hơn 0")
    if stop is not None and stop >= price:
        raise ValueError("Giá cắt lỗ phải thấp hơn giá mua")
    risk_pct = reg["risk_pct"]
    notes, checks = [], []
    if reg.get("lock_buy"):
        notes.append(f"Chế độ {reg['name']}: khóa mua mới" + (f" ({reg['reason']})" if reg.get("reason") else ""))
    elif reg.get("code") is None and reg.get("reason"):
        notes.append(reg["reason"])
    if nav is None or nav <= 0:
        return {"qty": 0, "risk_pct": risk_pct, "checks": [], "binding": None, "lock_buy": reg.get("lock_buy", False),
                "notes": notes + ["NAV không dương: chưa định cỡ được (nhập tiền tiểu khoản trước)"]}
    if stop is not None:
        per = price - stop
        budget = nav * risk_pct / 100
        checks.append({"code": "risk", "name": f"Rủi ro {_n(risk_pct, 1)}% NAV/lệnh", "qty": _lot(budget / per),
                       "text": f"{_n(budget)} đ ÷ {_n(per)} đ/cp"})
        room = nav * limits["heat_pct"] / 100 - _z(open_risk)
        checks.append({"code": "heat", "name": f"Heat còn lại (trần {_n(limits['heat_pct'], 1)}%)", "qty": _lot(room / per),
                       "text": f"còn {_n(max(room, 0))} đ rủi ro"})
    else:
        notes.append("Nhập giá cắt lỗ để định cỡ theo rủi ro và Heat")
    cap_room = nav * limits["symbol_pct"] / 100 - _z(symbol_value)
    checks.append({"code": "symbol", "name": f"Trần một mã {_n(limits['symbol_pct'], 1)}%", "qty": _lot(cap_room / price),
                   "text": f"còn {_n(max(cap_room, 0))} đ"})
    checks.append({"code": "power", "name": "Sức mua tiểu khoản", "qty": _lot(_z(buying_power) / price),
                   "text": f"{_n(_z(buying_power))} đ"})
    binding = min(checks, key=lambda c: c["qty"])
    qty = 0 if reg.get("lock_buy") else binding["qty"]
    return {"qty": qty, "risk_pct": risk_pct, "checks": checks, "binding": binding["code"], "notes": notes,
            "lock_buy": reg.get("lock_buy", False)}


# ---------- Hàng về T+2.5 ----------

def add_weekdays(d, n):
    """Ngày giao dịch thứ n sau d, chỉ bỏ thứ Bảy, Chủ nhật (chưa trừ ngày nghỉ lễ)."""
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def settle_day(trade_date):
    """Ngày hàng mua về tài khoản (bán được từ phiên chiều ngày này)."""
    return add_weekdays(trade_date, R.SETTLE_DAYS)


def pending_lots(buys, now_vn):
    """Lô mua chưa về lúc now_vn (giờ Việt Nam, datetime không múi giờ). buys: [(ngày mua, KL)].
    Trả [{date, qty, ready}] với ready = 'dd/mm/yyyy 13:00' ngày về."""
    out = []
    for d, q in sorted(buys):
        ready = datetime.combine(settle_day(d), datetime.min.time()).replace(hour=R.SETTLE_HOUR)
        if now_vn < ready:
            out.append({"date": d.isoformat(), "qty": q, "ready": f"{ready:%d/%m/%Y} {R.SETTLE_HOUR:02d}:00"})
    return out


def available_qty(qty, buys, now_vn):
    """(KL bán được ngay, lô chưa về). Lô chưa về không vượt quá KL đang giữ (KL có thể đã sửa tay)."""
    lots = pending_lots(buys, now_vn)
    waiting = min(_z(qty), sum(x["qty"] for x in lots))
    return int(max(0, _z(qty) - waiting)), lots


def sellable_on(qty, buys, sell_date):
    """KL bán được trong ngày sell_date (lô về đúng ngày đó bán được ở phiên chiều)."""
    waiting = sum(q for d, q in buys if settle_day(d) > sell_date)
    return int(max(0, _z(qty) - min(_z(qty), waiting)))


# ---------- Sổ lệnh: giá vốn, tiền ----------

def apply_buy(qty, avg, q, price, fee):
    """(KL mới, giá vốn mới) sau lệnh mua; giá vốn bình quân gia quyền, tính cả phí mua. Giá vốn cũ chưa nhập (mà đang có KL)
    thì không biết giá vốn mới: None."""
    cost = q * price + _z(fee)
    new_qty = _z(qty) + q
    if not qty:
        return int(new_qty), cost / q
    if avg is None:
        return int(new_qty), None
    return int(new_qty), (qty * avg + cost) / new_qty


def apply_sell(qty, avg, q, price, fee):
    """(KL còn lại, lãi/lỗ đã chốt sau phí) sau lệnh bán; giá vốn không đổi. Chưa có giá vốn thì lãi/lỗ None."""
    if q > _z(qty):
        raise ValueError(f"Bán {_n(q)} cp nhưng chỉ có {_n(_z(qty))} cp")
    realized = None if avg is None else (price - avg) * q - _z(fee)
    return int(qty - q), realized


def undo_buy(qty, avg, q, price, fee):
    """Hủy một lệnh mua đã ghi: (KL, giá vốn) như trước lệnh đó (đúng tuyệt đối khi chưa sửa tay giá vốn sau lệnh)."""
    if q > _z(qty):
        raise ValueError("Không hủy được lệnh mua này: khối lượng hiện có ít hơn lệnh (đã bán bớt). Hủy lệnh bán sau trước")
    left = int(qty - q)
    if left == 0:
        return 0, None
    if avg is None:
        return left, None
    before = (qty * avg - (q * price + _z(fee))) / left
    return left, before if before > 0 else None


def undo_sell(qty, avg, q, cost_basis):
    """Hủy một lệnh bán đã ghi: trả KL lại với giá vốn lúc bán."""
    new_qty = int(_z(qty) + q)
    if not qty:
        return new_qty, cost_basis
    if avg is None or cost_basis is None:
        return new_qty, avg if cost_basis is None else None
    return new_qty, (qty * avg + q * cost_basis) / new_qty


def cash_move(kind, cash, debt, amount):
    """Tiền đổi của một lệnh: amount > 0 là tiền về (bán), < 0 là tiền ra (mua). Trả (cash_change, debt_change); chưa nhập tiền
    tiểu khoản (cash None) thì (None, None): không đụng tiền.

    TK thường: không đủ tiền thì ValueError. TK margin: mua thiếu tiền thì phần thiếu thành dư nợ; bán thì trả nợ trước."""
    if cash is None:
        return None, None
    if kind == R.ACCOUNT_NORMAL:
        if cash + amount < -0.5:  # 0,5 đồng: sai số làm tròn
            raise ValueError(f"Tiền TK thường không đủ: còn {_n(cash)} đ, lệnh cần {_n(-amount)} đ. Sửa tiền trước nếu số đang lệch")
        return amount, None
    if amount < 0:
        use = min(max(cash, 0.0), -amount)
        return -use, -amount - use
    pay = min(_z(debt), amount)
    return amount - pay, -pay if pay else None


# ---------- Hiệu suất ----------

def combine(by_client):
    """Gộp ảnh chụp NAV nhiều khách thành một chuỗi. by_client: {id: [{day (date), nav, flow, complete}]}.

    Mỗi phiên: nav = tổng NAV các khách có ảnh chụp phiên đó; ret = lợi nhuận so với phiên trước, chỉ tính khách có ảnh chụp đủ
    giá ở cả hai phiên (khách mới thêm không bị coi là lãi). Trả [{day, nav, ret, complete}] cũ -> mới."""
    maps = {cid: {s["day"]: s for s in rows} for cid, rows in by_client.items()}
    days = sorted({d for m in maps.values() for d in m})
    out, prev = [], None
    for d in days:
        here = [m[d] for m in maps.values() if d in m]
        ret = None
        if prev is not None:
            num = den = 0.0
            for m in maps.values():
                a, b = m.get(prev), m.get(d)
                if a and b and a["complete"] and b["complete"] and a["nav"] > 0:
                    num += b["nav"] - b["flow"]
                    den += a["nav"]
            if den > 0:
                ret = num / den - 1
        out.append({"day": d, "nav": sum(s["nav"] for s in here), "ret": ret, "complete": all(s["complete"] for s in here)})
        prev = d
    return out


def _close_on(days, closes, d):
    """Giá đóng cửa gần nhất tới ngày d (ngày nghỉ lấy phiên trước)."""
    i = bisect.bisect_right(days, d) - 1
    return closes[days[i]] if i >= 0 else None


def trade_stats(realized):
    """Winrate, Profit factor từ lãi/lỗ đã chốt của các lệnh bán (đồng; lệnh không có giá vốn đã bỏ ra trước)."""
    wins = [x for x in realized if x > 0]
    losses = [x for x in realized if x < 0]
    gross_loss = -sum(losses)
    return {"trades": len(realized), "wins": len(wins), "losses": len(losses),
            "winrate": _r(len(wins) / len(realized) * 100) if realized else None,
            "profit_factor": _r(sum(wins) / gross_loss) if gross_loss > 0 else None,
            "realized": _r(sum(realized), 0) if realized else None}


def performance(points, index_closes=None, realized=(), allocation=None):
    """Chỉ số hiệu suất từ chuỗi combine(...).

    index_closes: {date: điểm VNINDEX} (None khi không lấy được). realized: lãi/lỗ đã chốt từng lệnh bán. allocation: {cash, stock}
    của phiên mới nhất. Trả {series: [{day, nav, index, vni}], metrics, monthly: [{year, months: [12], ytd}], notes}."""
    notes = []
    idx_days = sorted(index_closes) if index_closes else []
    series, level, base_vni = [], 100.0, None
    for p in points:
        if p["ret"] is not None:
            level *= 1 + p["ret"]
        vni = _close_on(idx_days, index_closes, p["day"]) if idx_days else None
        if vni is not None and base_vni is None:
            base_vni = vni
        series.append({"day": p["day"].isoformat(), "nav": _r(p["nav"], 0), "index": _r(level, 4),
                       "vni": _r(vni / base_vni * 100, 4) if vni is not None and base_vni else None})

    rets = [p["ret"] for p in points if p["ret"] is not None]
    peak, max_dd = None, None
    for s in series:
        peak = s["index"] if peak is None else max(peak, s["index"])
        dd = (s["index"] / peak - 1) * 100
        max_dd = dd if max_dd is None else min(max_dd, dd)

    sharpe = sortino = None
    if len(rets) >= R.MIN_RETURNS:
        rf = R.RISK_FREE_PCT / 100 / R.TRADING_DAYS_YEAR
        ex = [r - rf for r in rets]
        mean = sum(ex) / len(ex)
        sd = math.sqrt(sum((r - mean) ** 2 for r in ex) / (len(ex) - 1))
        down = math.sqrt(sum(min(r, 0.0) ** 2 for r in ex) / len(ex))
        scale = math.sqrt(R.TRADING_DAYS_YEAR)
        sharpe = mean / sd * scale if sd > 0 else None
        sortino = mean / down * scale if down > 0 else None
    elif points:
        notes.append(f"Có {len(rets)} phiên lợi nhuận, cần từ {R.MIN_RETURNS} phiên mới tính Sharpe, Sortino")

    alpha = None
    with_vni = [s for s in series if s["vni"] is not None]
    if with_vni and len(series) > 1:
        alpha = (series[-1]["index"] - 100) - (with_vni[-1]["vni"] - 100)
    if index_closes is None and points:
        notes.append("Không lấy được VNINDEX: chưa so sánh được với thị trường")

    months = {}
    for p in points:
        if p["ret"] is not None:
            key = (p["day"].year, p["day"].month)
            months[key] = months.get(key, 1.0) * (1 + p["ret"])
    years = sorted({y for y, _ in months})
    monthly = []
    for y in years:
        row = [_r((months[(y, m)] - 1) * 100) if (y, m) in months else None for m in range(1, 13)]
        ytd = 1.0
        for m in range(1, 13):
            ytd *= months.get((y, m), 1.0)
        monthly.append({"year": y, "months": row, "ytd": _r((ytd - 1) * 100)})

    stats = trade_stats(list(realized))
    alloc = None
    if allocation:
        gross = _z(allocation.get("cash")) + _z(allocation.get("stock"))
        if gross > 0:
            alloc = {"cash_pct": _r(_z(allocation.get("cash")) / gross * 100, 1),
                     "stock_pct": _r(_z(allocation.get("stock")) / gross * 100, 1)}
    if any(not p["complete"] for p in points):
        notes.append("Có phiên thiếu giá một số mã: lợi nhuận các phiên đó không tính")
    metrics = {
        "hwm": _r(max((p["nav"] for p in points), default=None), 0) if points else None,
        "max_drawdown": _r(max_dd), "sharpe": _r(sharpe), "sortino": _r(sortino), "alpha": _r(alpha),
        "return_pct": _r(series[-1]["index"] - 100) if len(series) > 1 else None,
        "sessions": len(points), "returns": len(rets), **stats, "allocation": alloc,
    }
    return {"series": series, "metrics": metrics, "monthly": monthly, "notes": notes}
