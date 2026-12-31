"""Bước 2 của backtest bộ lọc: ghép điều kiện thành bộ lọc rồi đo trên kết quả của tinh_diem.py.

    .venv\\Scripts\\python.exe loc_backtest/danh_gia.py             # các bộ lọc mẫu đang có, từng điều kiện riêng
    .venv\\Scripts\\python.exe loc_backtest/danh_gia.py do          # dò mọi bộ 2–3 điều kiện trong CANDIDATES (khoảng 2 phút)
    .venv\\Scripts\\python.exe loc_backtest/danh_gia.py bang        # in bảng BACKTEST để chép vào filter_criteria.py

Cách đo, cố ý chặt để không tự lừa mình:
- Chọn trên TRAIN (2018–2022), kiểm trên TEST (2023 tới nay). Số TEST không được dùng để chọn.
- Đã trừ phí, thuế FEE một vòng mua bán. Bỏ phiên mở cửa kịch trần (không mua được). Một mã đang giữ thì không mua chồng.
- `vuot` = lãi bình quân trừ lãi bình quân của MỌI mã đủ thanh khoản mua cùng ngày, bán cùng cách: thị trường tăng chung không được tính là
  tài của bộ lọc. `t` tính trên số bình quân từng THÁNG (các mã báo cùng ngày đi cùng nhau, tính từng lệnh sẽ thổi phồng độ tin).
"""

import os
import pickle
import sys
from collections import defaultdict
from datetime import datetime, timezone
from itertools import combinations
from statistics import mean, median, stdev

import json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from loc_backtest.tinh_diem import MIN_VALUE, OUT, key_of  # noqa: E402

FEE = 0.0035  # phí hai chiều ~0,25% + thuế bán 0,1%
SPLIT = datetime(2023, 1, 1, tzinfo=timezone.utc).timestamp()


class Data:
    def __init__(self):
        with open(os.path.join(OUT, "diem.pkl"), "rb") as f:
            d = pickle.load(f)
        self.keys, self.index, self.exits = d["keys"], d["index"], list(d["exits"])
        self.bit = {k: i for i, k in enumerate(self.keys)}
        self.rows = sorted((r for r in d["rows"] if not r[3]), key=lambda r: (r[0], r[1]))
        self.days = sorted({r[0] for r in d["rows"]})
        self.pos = {t: i for i, t in enumerate(self.days)}
        self.month = {t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m") for t in self.days}
        # Thị trường: VN-Index trên MA50 tại phiên báo (biết trước lúc mua)
        ts = sorted(self.index)
        closes = [self.index[t] for t in ts]
        self.up = {t: i >= 49 and closes[i] > sum(closes[i - 49:i + 1]) / 50 for i, t in enumerate(ts)}
        self.base = {}  # cách bán -> {phiên: lãi bình quân mọi mã}
        for e in range(len(self.exits)):
            box = defaultdict(list)
            for r in self.rows:
                if r[5][e]:
                    box[r[0]].append(r[5][e][0])
            self.base[e] = {t: mean(v) for t, v in box.items()}

    def picks(self, need, market=False):
        mask = sum(1 << self.bit[k] for k in set(need))
        return [r for r in self.rows if r[2] & mask == mask and (not market or self.up.get(r[0]))]

    def trades(self, picks, e):
        """[(phiên, mã, lãi sau phí, phiên giữ, vượt)] không chồng lệnh cùng mã."""
        free, out = {}, []
        for r in picks:
            x = r[5][e]
            i = self.pos[r[0]]
            if x is None or free.get(r[1], -1) > i:
                continue
            free[r[1]] = i + 1 + x[1]
            out.append((r[0], r[1], x[0] - FEE, x[1], x[0] - self.base[e][r[0]]))
        return out


def stats(trades, month):
    if len(trades) < 30:
        return None
    r = [t[2] for t in trades]
    win = [x for x in r if x > 0]
    loss = -sum(x for x in r if x <= 0)
    by = defaultdict(list)
    for t in trades:
        by[month[t[0]]].append(t[4])
    m = [mean(v) for v in by.values()]
    return {"n": len(r), "win": len(win) / len(r) * 100, "avg": mean(r) * 100, "med": median(r) * 100, "pf": sum(win) / loss if loss else 99,
            "hold": mean(t[3] for t in trades), "vuot": mean(t[4] for t in trades) * 100, "months": len(m),
            "t": mean(m) / (stdev(m) / len(m) ** 0.5) if len(m) > 2 and stdev(m) else 0}


def split(trades):
    return [t for t in trades if t[0] < SPLIT], [t for t in trades if t[0] >= SPLIT]


def line(name, s):
    if s is None:
        return f"{name:<58} ít hơn 30 lệnh"
    return (f"{name:<58} n={s['n']:>6} thắng {s['win']:4.1f}% bq {s['avg']:+5.2f}% giữa {s['med']:+5.2f}% PF {s['pf']:4.2f} giữ {s['hold']:4.1f} "
            f"vượt {s['vuot']:+5.2f} t {s['t']:+4.1f} ({s['months']} th)")


def presets(d):
    """(mẫu, các điểm đạt đúng logic của mẫu) hoặc (mẫu, None) khi có điều kiện không đo được (cơ bản, khối ngoại, giá trong phiên).
    Điều kiện GTGD thấp hơn mức của tinh_diem.py thì điểm nào cũng đạt."""
    from app.services import filters
    from app.services.filter_criteria import CRITERIA, PRESETS

    for p in PRESETS:
        spec = filters.normalize_spec({"preset": p["id"]})
        if any(CRITERIA[c["id"]]["needs"] in ("fundamental", "live", "foreign") for c in spec["conditions"]):
            yield p, None
            continue
        must, count = 0, []
        for c in spec["conditions"]:
            floor = c["id"] == "value_avg" and (c["params"]["min"] or 0) <= MIN_VALUE
            b = None if floor else 1 << d.bit[key_of(c)]
            if spec["logic"] == "all" or c.get("required"):
                must |= b or 0
            count.append(b)
        least = {"all": 0, "any": 1}.get(spec["logic"], spec.get("min_match") or 0)
        yield p, [r for r in d.rows if r[2] & must == must and (not least or sum(b is None or bool(r[2] & b) for b in count) >= least)]


def table():
    """Bảng BACKTEST của filter_criteria.py: cách bán như trang Tín hiệu (cắt lỗ 4%, hoặc đóng cửa dưới MA20)."""
    d = Data()
    e = d.exits.index("lo4_ma20")
    row = lambda part: (lambda s: None if s is None else (s["n"], round(s["win"]), round(s["avg"], 2), round(s["pf"], 2), round(s["vuot"], 2)))(  # noqa: E731
        stats(part, d.month))
    print('    "":', tuple(row(x) for x in split(d.trades(d.rows, e))), " # mua mọi mã")
    for p, got in presets(d):
        if got is not None:
            print(f'    "{p["id"]}":', str(tuple(row(x) for x in split(d.trades(got, e)))) + ",")


# Điều kiện đem ghép: mỗi nhóm lấy vài mức, không lấy hết để bớt cơ hội trúng do may (dò càng nhiều càng dễ ra bộ đẹp giả)
CANDIDATES = [
    ("near_high", {"n": 250, "within": 5}), ("near_high", {"n": 250, "within": 15}), ("breakout_high", {"n": 50, "within": 1}),
    ("breakout_high", {"n": 100, "within": 1}), ("breakout_high", {"n": 250, "within": 1}), ("rs_rank", {"min": 70}), ("rs_rank", {"min": 80}),
    ("rs_index", {"n": 20, "min": 0}), ("rs_index", {"n": 60, "min": 0}), ("price_vs_ma", {"n": 20}), ("price_vs_ma", {"n": 200}),
    ("ma_vs_ma", {"short": 50, "long": 200}), ("ma_distance", {"n": 20, "min": -100, "max": 5}), ("volume_spike", {"n": 20, "ratio": 1.5}),
    ("volume_spike", {"n": 20, "ratio": 2}), ("strong_candle", {"direction": "up", "min": 2}), ("money_flow", {"n": 20, "min": 0.1}),
    ("money_flow", {"n": 20, "min": 0.2}), ("cmf", {"min": 0.1}), ("atr_pct", {"min": 0, "max": 3}), ("atr_pct", {"min": 0, "max": 4.5}),
    ("change_n", {"n": 20, "min": -100, "max": 15}), ("value_avg", {"n": 20, "min": 10}), ("bb_squeeze", {"n": 60}), ("bb_expand", {}),
    ("value_ratio", {"n": 5, "base": 20, "min": 1.3}), ("volume_dry", {"short": 5, "long": 20, "max": 0.7}), ("supertrend", {"state": "up"}),
    ("dagger", {}), ("macd_cross", {"direction": "up", "within": 3, "zone": "above"}), ("macd_zero", {}), ("rsi_range", {"min": 50, "max": 70}),
]
SEARCH_EXITS = ("giu10", "giu20", "lo7_ma20", "lo7_dich10")
_d = None


def _search(args):
    """Chấm một phần các bộ trên TRAIN. Số nhị phân mỗi điều kiện dài bằng số điểm: ghép bằng phép AND, nhanh hơn quét từng dòng."""
    global _d
    part, of, keys = args
    if _d is None:
        _d = Data()
    d = _d
    rows = [r for r in d.rows if r[0] < SPLIT]
    sets = {}
    for k in keys:
        b = d.bit[k]
        sets[k] = int("".join("1" if r[2] >> b & 1 else "0" for r in reversed(rows)), 2)
    up = int("".join("1" if d.up.get(r[0]) else "0" for r in reversed(rows)), 2)
    combos = [c for n in (2, 3) for c in combinations(keys, n) if len({k.split("{")[0] for k in c}) == n]
    out = []
    for c in combos[part::of]:
        got = sets[c[0]]
        for k in c[1:]:
            got &= sets[k]
        if got.bit_count() < 400:
            continue
        for market in (False, True):
            g = got & up if market else got
            if not 400 <= g.bit_count() <= 40000:  # quá nhiều thì không còn là bộ lọc
                continue
            text = bin(g)[:1:-1]
            picks, i = [], text.find("1")
            while i >= 0:
                picks.append(rows[i])
                i = text.find("1", i + 1)
            for name in SEARCH_EXITS:
                s = stats(d.trades(picks, d.exits.index(name)), d.month)
                if s and s["n"] >= 250 and s["months"] >= 36 and s["avg"] > 0 and s["t"] > 2:
                    out.append((round(s["t"], 2), c, market, name))
    return len(combos[part::of]), out


def search():
    from concurrent.futures import ProcessPoolExecutor

    from app.services import filters

    keys = [key_of(filters.normalize_condition({"id": i, "params": p})) for i, p in CANDIDATES]
    workers = max(1, (os.cpu_count() or 2) - 4)
    with ProcessPoolExecutor(workers) as pool:
        got = list(pool.map(_search, [(i, workers, keys) for i in range(workers)]))
    out = sorted((x for _, part in got for x in part), key=lambda x: -x[0])
    with open(os.path.join(OUT, "do.json"), "w", encoding="utf-8") as f:
        json.dump(out, f)
    print(f"{sum(n for n, _ in got)} bộ đã thử, {len(out)} (bộ, cách bán) đạt trên train")


def main():
    if "do" in sys.argv[1:]:
        return search()
    if "bang" in sys.argv[1:]:
        return table()
    d = Data()
    e = d.exits.index(sys.argv[1]) if len(sys.argv) > 1 else d.exits.index("lo7_ma20")
    print("Cách bán:", d.exits[e], "| điểm:", len(d.rows))
    for market in (False, True):
        print("\n=== Mọi mã", "(VN-Index trên MA50)" if market else "")
        for label, part in zip(("train", "test"), split(d.trades(d.picks([], market), e))):
            print(line("  " + label, stats(part, d.month)))
    print("\n=== Bộ lọc mẫu đang có")
    for p, got in presets(d):
        if got is not None:
            tr, te = split(d.trades(got, e))
            print(line(f"{p['id'][:26]} train", stats(tr, d.month)))
            print(line(f"{'':<26} test", stats(te, d.month)))
    print("\n=== Từng điều kiện (train), xếp theo vượt")
    singles = []
    for k in d.keys:
        s = stats(split(d.trades(d.picks([k]), e))[0], d.month)
        if s:
            singles.append((s["vuot"], k, s))
    for _, k, s in sorted(singles, reverse=True):
        print(line(k[:58], s))


if __name__ == "__main__":
    main()
