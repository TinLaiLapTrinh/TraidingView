"""Tham số đầu tư để thấy sự phân hóa giữa các mã, các khách (người dùng yêu cầu 31/12/2026). Phép tính thuần: không database,
không mạng. Số quy tắc ở portfolio_rules.py. % là 0–100, giá là đồng (chỉ số là điểm).

Từng mã (symbol_metrics), từ nến ngày trong kho và nến ngày VNINDEX:
- ret_short, ret_long: % thay đổi 20, 60 phiên; vs_index: ret_long trừ % thay đổi của VNINDEX cùng hai ngày đó (điểm %).
- beta: VNINDEX đổi 1% thì mã thường đổi bao nhiêu %: hiệp phương sai ÷ phương sai của lợi nhuận ngày, SPREAD_SESSIONS phiên.
- vol: độ lệch chuẩn lợi nhuận ngày × căn 252, tức mức dao động quy về một năm.
Từng khách (book), theo tỷ trọng HIỆN TẠI:
- effective: số mã hiệu dụng = 1 ÷ tổng bình phương tỷ trọng. 5 mã mà một mã chiếm 80% thì chỉ bằng khoảng 1,5 mã chia đều.
- beta trên NAV: có tiền mặt thì thấp xuống, vay margin thì cao lên. vol: giả định giữ đúng tỷ trọng này suốt SPREAD_SESSIONS phiên.
- gap: % lãi/lỗ của mã tốt nhất trừ mã xấu nhất, số thấy rõ nhất danh mục đang phân hóa tới đâu.
Đây là số đo quá khứ: beta, biến động có thể đổi nhanh khi thị trường đổi chiều.
"""

import math

from . import portfolio_rules as R


def _returns(closes):
    """{thời điểm: lợi nhuận ngày} từ [(thời điểm, giá)]."""
    return {t1: c1 / c0 - 1 for (_, c0), (t1, c1) in zip(closes, closes[1:]) if c0 and c1}


def _change(closes, back):
    if len(closes) <= back or not closes[-1 - back][1]:
        return None
    return (closes[-1][1] / closes[-1 - back][1] - 1) * 100


def _std(xs):
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def _round(v, digits=2):
    return None if v is None else round(v, digits)


def symbol_metrics(closes, index=None, strength=None):
    """Tham số một mã. closes, index: [(unix giây 00:00 UTC, giá)] cũ -> mới. Thiếu dữ liệu thì None từng số."""
    rets = _returns(closes)
    window = sorted(rets)[-R.SPREAD_SESSIONS:]
    out = {"ret_short": _round(_change(closes, R.RETURN_SHORT)), "ret_long": _round(_change(closes, R.RETURN_LONG)),
           "vol": _round(_std([rets[t] for t in window]) * math.sqrt(R.TRADING_DAYS_YEAR) * 100, 1) if len(window) >= R.SPREAD_MIN else None,
           "beta": None, "vs_index": None, "strength": strength}
    if not index:
        return out
    market = _returns(index)
    both = [(rets[t], market[t]) for t in window if t in market]
    if len(both) >= R.SPREAD_MIN:
        ma, mb = (sum(x[i] for x in both) / len(both) for i in (0, 1))
        var = sum((b - mb) ** 2 for _, b in both)
        if var > 0:
            out["beta"] = round(sum((a - ma) * (b - mb) for a, b in both) / var, 2)
    if out["ret_long"] is not None:
        at = dict(index)
        start, end = at.get(closes[-1 - R.RETURN_LONG][0]), at.get(closes[-1][0])
        if start and end:  # hai đầu phải trùng ngày: lệch phiên thì thà để trống
            out["vs_index"] = round(out["ret_long"] - (end / start - 1) * 100, 2)
    return out


def book(rows, total, metrics, closes):
    """Tham số cả danh mục của một khách (hoặc mọi khách). rows: mã đang giữ {symbol, value, pnl}; total: thẻ tổng {nav, cash, debt,
    stock_value}; metrics: {mã: symbol_metrics}; closes: {mã: [(thời điểm, giá)]}. Không giữ mã nào có giá thì None."""
    value, cost, pnl = {}, {}, {}
    for r in rows:
        if r.get("value"):
            s = r["symbol"]
            value[s] = value.get(s, 0.0) + r["value"]
            if r.get("pnl") is not None:
                pnl[s] = pnl.get(s, 0.0) + r["pnl"]
                cost[s] = cost.get(s, 0.0) + r["value"] - r["pnl"]
    stock = sum(value.values())
    if not stock:
        return None
    nav, cash = total.get("nav") or 0, total.get("cash")
    parts = sorted((v / stock for v in value.values()), reverse=True)
    gains = {s: pnl[s] / cost[s] * 100 for s in pnl if cost[s] > 0}
    out = {
        "symbols": len(value), "effective": round(1 / sum(p * p for p in parts), 1), "top3_pct": round(sum(parts[:3]) * 100, 1),
        "cash_pct": _round(cash / (cash + stock) * 100, 1) if cash is not None and cash + stock > 0 else None,
        "debt_pct": round((total.get("debt") or 0) / nav * 100, 1) if nav > 0 else None,
        "pnl_pct": round(sum(pnl.values()) / sum(cost.values()) * 100, 2) if sum(cost.values()) > 0 else None,
        "winners": sum(1 for g in gains.values() if g > 0), "measured": len(gains),
        "best": None, "worst": None, "gap": None, "beta": None, "vol": None, "strength": None, "vs_index": None,
    }
    if gains:
        best, worst = max(gains, key=gains.get), min(gains, key=gains.get)
        out.update(best=[best, round(gains[best], 1)], worst=[worst, round(gains[worst], 1)])
        if len(gains) > 1:
            out["gap"] = round(gains[best] - gains[worst], 1)
    for key in ("strength", "vs_index"):  # bình quân theo giá trị, chỉ trên mã có số
        have = {s: metrics[s][key] for s in value if metrics.get(s) and metrics[s][key] is not None}
        if have:
            out[key] = round(sum(have[s] * value[s] for s in have) / sum(value[s] for s in have), 1)
    if nav > 0 and all(metrics.get(s) and metrics[s]["beta"] is not None for s in value):
        out["beta"] = round(sum(metrics[s]["beta"] * v for s, v in value.items()) / nav, 2)
    if nav > 0 and all(metrics.get(s) and metrics[s]["vol"] is not None for s in value):
        rets = {s: _returns(closes[s]) for s in value}
        days = sorted(set().union(*rets.values()))[-R.SPREAD_SESSIONS:]
        moves = [sum(v / nav * rets[s].get(t, 0.0) for s, v in value.items()) for t in days]  # mã không có nến hôm đó: giá đứng yên
        out["vol"] = round(_std(moves) * math.sqrt(R.TRADING_DAYS_YEAR) * 100, 1)
    return out
