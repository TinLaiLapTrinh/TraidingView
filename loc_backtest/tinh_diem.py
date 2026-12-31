"""Bước 1 của backtest bộ lọc: chạy đúng code tiêu chí của trang Bộ lọc trên từng phiên quá khứ rồi ghi kết quả ra file.

    .venv\\Scripts\\python.exe loc_backtest/tinh_diem.py            # vài phút, chừa 4 nhân CPU
    .venv\\Scripts\\python.exe loc_backtest/danh_gia.py             # bước 2: ghép bộ lọc, đo, in bảng

Chỉ ĐỌC database trong .env (SELECT), lấy thêm nến VN-Index từ VNDirect. Kết quả ở loc_backtest/du_lieu/ (không commit).

Cách đo:
- Mỗi điểm = một mã ở một phiên có GTGD TB20 ≥ MIN_VALUE tỷ. Điều kiện chỉ thấy nến tới phiên đó (cắt 285 phiên như trang Bộ lọc).
- Mua ở giá MỞ CỬA phiên sau (bộ lọc chạy sau giờ đóng cửa), không phải giá đóng cửa phiên báo: cách này thật hơn, vì mã vừa phá đỉnh hay mở
  cửa nhảy lên. Phiên sau mở cửa kịch trần thì coi như không mua được, bỏ điểm đó.
- Bán sớm nhất từ T+3 (T+2.5: hàng về chiều T+2). Cách bán xem EXITS.
Không đo được: tiêu chí cơ bản (kho chỉ có số hiện tại, dùng cho quá khứ là nhìn trước tương lai) và khối ngoại (kho mới có ~60 phiên).
Kho chỉ có mã còn niêm yết: mã đã hủy niêm yết không có mặt nên kết quả hơi đẹp hơn thật.
"""

import json
import os
import pickle
import sys
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "loc_backtest", "du_lieu")

START = "2018-01-01"
MIN_VALUE = 3.0  # tỷ đồng, GTGD TB20: dưới mức này khó mua bán
TAIL = 285  # phiên: bằng đuôi nến của trang Bộ lọc
EARLIEST = 3  # phiên sau phiên mua mới bán được (T+2.5)
EXTRA = [  # điều kiện thêm ngoài các bộ lọc mẫu, để dò cách tinh chỉnh
    ("rs_rank", {"min": 70}), ("rs_rank", {"min": 80}), ("rs_rank", {"min": 90}), ("rs_index", {"n": 20, "min": 0}),
    ("rs_index", {"n": 60, "min": 0}), ("near_high", {"n": 250, "within": 5}), ("near_high", {"n": 250, "within": 15}),
    ("near_high", {"n": 250, "within": 25}), ("price_vs_ma", {"n": 20}), ("price_vs_ma", {"n": 50}), ("price_vs_ma", {"n": 200}),
    ("ma_vs_ma", {"short": 50, "long": 200}), ("ma_slope", {}), ("ma_distance", {"n": 20, "min": -100, "max": 5}),
    ("ma_distance", {"n": 20, "min": -100, "max": 10}), ("breakout_high", {"n": 20, "within": 1}), ("breakout_high", {"n": 50, "within": 1}),
    ("breakout_high", {"n": 100, "within": 1}), ("breakout_high", {"n": 250, "within": 1}), ("volume_spike", {"n": 20, "ratio": 1.2}),
    ("volume_spike", {"n": 20, "ratio": 1.5}), ("volume_spike", {"n": 20, "ratio": 2}), ("strong_candle", {"direction": "up", "min": 2}),
    ("money_flow", {"n": 20, "min": 0}), ("money_flow", {"n": 20, "min": 0.1}), ("money_flow", {"n": 20, "min": 0.2}),
    ("cmf", {"min": 0.05}), ("cmf", {"min": 0.1}), ("obv_trend", {"state": "above_ema", "period": 20}), ("mfi_range", {"min": 50, "max": 80}),
    ("rsi_range", {"min": 50, "max": 70}), ("rsi_range", {"min": 40, "max": 60}), ("rsi_range", {"min": 0, "max": 35}),
    ("macd_cross", {"direction": "up", "within": 3, "zone": "above"}), ("macd_zero", {}), ("atr_pct", {"min": 0, "max": 3}),
    ("atr_pct", {"min": 0, "max": 4.5}), ("change_n", {"n": 5, "min": -100, "max": 7}), ("change_n", {"n": 20, "min": -100, "max": 15}),
    ("value_avg", {"n": 20, "min": 5}), ("value_avg", {"n": 20, "min": 10}), ("value_avg", {"n": 20, "min": 30}),
    ("bb_squeeze", {"n": 60}), ("bb_expand", {}), ("value_ratio", {"n": 5, "base": 20, "min": 1.3}), ("volume_dry", {"short": 5, "long": 20, "max": 0.7}),
    ("supertrend", {"state": "up"}), ("dagger", {}), ("vpvr", {"state": "above_poc"}),
]


def day(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")


def conditions():
    """[(khóa, điều kiện đã chuẩn hóa)] mọi điều kiện đo được của các bộ lọc mẫu + EXTRA, không lặp."""
    from app.services import filters
    from app.services.filter_criteria import CRITERIA, PRESETS

    raw = [c for p in PRESETS for c in p["spec"]["conditions"]] + [{"id": i, "params": p} for i, p in EXTRA]
    out = {}
    for c in raw:
        if CRITERIA[c["id"]]["needs"] in ("fundamental", "live", "foreign"):
            continue
        n = filters.normalize_condition({"id": c["id"], "params": c.get("params")})
        out.setdefault(key_of(n), n)
    return list(out.items())


def key_of(cond):
    return cond["id"] + json.dumps(cond["params"], sort_keys=True)


# ---------- Cách bán: (tên, hàm(o, h, l, c, i mua, chỉ báo) -> (giá bán, vị trí bán)) ----------
def exits(o, h, l, c, ma20, kijun, buy, n):
    """{tên: (lợi suất chưa phí, số phiên giữ)}. buy: vị trí phiên mua (mua ở giá mở cửa). None nếu chưa đủ nến phía sau."""
    p = o[buy]
    out = {}
    for hold in (5, 10, 20):
        out[f"giu{hold}"] = (c[buy + hold] / p - 1, hold) if buy + hold < n else None

    def walk(stop, most, weak=None, trail=None):
        top = p
        for j in range(buy, min(n, buy + most + 1)):
            top = max(top, c[j])
            if j - buy < EARLIEST:
                continue
            # Xét giá đóng cửa, bán ở đúng giá đóng cửa đó (đặt lệnh ATC); gap qua mức cắt lỗ vì thế được tính đủ
            if c[j] <= p * (1 - stop) or (weak and weak[j] is not None and c[j] < weak[j]) or (trail and c[j] <= top * (1 - trail)):
                return c[j] / p - 1, j - buy
        return (c[buy + most] / p - 1, most) if buy + most < n else None

    out["lo7_giu20"] = walk(0.07, 20)
    out["lo7_ma20"] = walk(0.07, 60, weak=ma20)
    out["lo7_kijun"] = walk(0.07, 60, weak=kijun)
    out["lo7_dich10"] = walk(0.07, 60, trail=0.10)
    out["lo4_ma20"] = walk(0.04, 60, weak=ma20)
    return out


EXIT_NAMES = ("giu5", "giu10", "giu20", "lo7_giu20", "lo7_ma20", "lo7_kijun", "lo7_dich10", "lo4_ma20")


def _worker(args):
    symbols, index, start_ts = args
    from sqlalchemy import select

    from app import create_app, db
    from app.models import Candle
    from app.services import filters
    from app.services.filter_criteria import Series, rs_score

    app = create_app()
    conds = conditions()
    ranked = {k for k, c in conds if c["id"] == "rs_rank"}
    ctxs = {}
    rows = []
    with app.app_context():
        for sym, exch in symbols:
            data = db.session.execute(select(Candle.time, Candle.open, Candle.high, Candle.low, Candle.close, Candle.volume)
                                      .where(Candle.symbol == sym).order_by(Candle.time)).all()
            db.session.rollback()
            if len(data) < 260:
                continue
            t, o, h, l, c, v = ([x[i] for x in data] for i in range(6))
            n = len(t)
            ma20 = [sum(c[i - 19:i + 1]) / 20 if i >= 19 else None for i in range(n)]
            kijun = [(max(h[i - 25:i + 1]) + min(l[i - 25:i + 1])) / 2 if i >= 25 else None for i in range(n)]
            val = [a * b for a, b in zip(c, v)]
            limit = {"HOSE": 0.066, "HNX": 0.095}.get(exch, 0.14)  # hơi thấp hơn biên độ vì giá làm tròn bước giá
            for i in range(260, n - 1):
                if t[i] < start_ts or sum(val[i - 19:i + 1]) / 20 < MIN_VALUE * 1e9 or not o[i + 1]:
                    continue
                score = rs_score(c[max(0, i - 260):i + 1])
                ctx = ctxs.setdefault(t[i], {"index": index})
                ctx["group"], ctx["exchange"] = None, exch
                a = max(0, i + 1 - TAIL)
                s = Series(sym, t[a:i + 1], o[a:i + 1], h[a:i + 1], l[a:i + 1], c[a:i + 1], v[a:i + 1])
                bits = 0
                for b, (k, cond) in enumerate(conds):
                    if k in ranked:
                        continue  # hạng cần cả thị trường: ghép ở main
                    try:
                        if filters._evaluate(cond, s, None, ctx)[0]:
                            bits |= 1 << b
                    except Exception:  # noqa: BLE001  tiêu chí lỗi ở một mã: tính là không đạt như trang Bộ lọc
                        pass
                res = exits(o, h, l, c, ma20, kijun, i + 1, n)
                locked = o[i + 1] / c[i] - 1 >= limit
                rows.append((t[i], sym, bits, score, locked, val[i] / 1e9, tuple(res[k] for k in EXIT_NAMES)))
    return rows


def main():
    from sqlalchemy import select

    from app import create_app, db
    from app.models import Symbol

    app = create_app()
    start_ts = int(datetime.fromisoformat(START).replace(tzinfo=timezone.utc).timestamp())
    with app.app_context():
        syms = db.session.execute(select(Symbol.symbol, Symbol.exchange).where(Symbol.active.is_(True), Symbol.type == "stock")
                                  .order_by(Symbol.symbol)).all()
        res = app.extensions["history"].candles("VNINDEX", "D", start=start_ts - 500 * 86400, is_index=True)
        index = {int(c["time"]): float(c["close"]) for c in res["candles"]}
    syms = [tuple(s) for s in syms]
    if len(sys.argv) > 1:
        syms = syms[:: int(sys.argv[1])]  # chạy thử trên 1/N số mã
    print(f"{len(syms)} mã, VN-Index {len(index)} phiên từ {day(min(index))}, {len(conditions())} điều kiện", flush=True)
    started = time.time()
    workers = max(1, (os.cpu_count() or 2) - 4)  # chừa CPU cho app và người dùng
    parts = [syms[i::workers * 12] for i in range(workers * 12)]
    rows = []
    with ProcessPoolExecutor(workers) as pool:
        for k, got in enumerate(pool.map(_worker, [(p, index, start_ts) for p in parts if p])):
            rows += got
            print(f"{k + 1}/{len(parts)} phần, {len(rows)} điểm, {time.time() - started:.0f} giây", flush=True)
    # Hạng sức mạnh giá: xếp trong các mã đủ thanh khoản của phiên (trang Bộ lọc xếp trong cả sàn; ở đây đủ gần và chặt hơn)
    keys = [k for k, _ in conditions()]
    conds = conditions()
    by_day = defaultdict(list)
    for i, r in enumerate(rows):
        if r[3] is not None:
            by_day[r[0]].append((r[3], i))
    rank = {}
    for items in by_day.values():
        items.sort()
        for j, (_, i) in enumerate(items):
            rank[i] = 1 + 98 * j // max(1, len(items) - 1)
    out = []
    for i, r in enumerate(rows):
        bits = r[2]
        for b, (_, cond) in enumerate(conds):
            if cond["id"] == "rs_rank" and rank.get(i, 0) >= cond["params"]["min"]:
                bits |= 1 << b
        out.append((r[0], r[1], bits, r[4], r[5], r[6]))
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "diem.pkl"), "wb") as f:
        pickle.dump({"keys": keys, "index": index, "rows": out, "exits": EXIT_NAMES}, f, protocol=5)
    print(f"Xong {len(out)} điểm trong {time.time() - started:.0f} giây", flush=True)


if __name__ == "__main__":
    main()
