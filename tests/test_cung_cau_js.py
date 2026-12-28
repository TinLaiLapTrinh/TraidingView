"""ichimoku_forecast/cung_cau.js phải dựng cùng đường giá với cung_cau.project của Python: trang backtest dùng bản JS để tính lại
đường tím khi người dùng vẽ hình (28/12/2026). Chạy hai bản trên cùng các bộ đầu vào rồi so từng nhịp, từng điểm của đường."""
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from ichimoku_forecast import cung_cau

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "ichimoku_forecast" / "cung_cau.js"
CONSTANTS = {k: getattr(cung_cau, k) for k in ("TOUCH", "MIN_LEG", "MAX_LEGS", "SIDE_BARS", "SIDE_DEPTH", "TREND_W", "FRESH", "STRONG",
                                               "TRAVEL", "PACE_CLIP", "TIRED_CUT", "TIRED_HOLD")}
RUN = """
const api = require(process.argv[1]);
const { K, cases } = JSON.parse(require("fs").readFileSync(0, "utf8"));
const out = cases.map((c) => api.project(c.trend, c.zones, c.pace, c.horizon, { tired: c.tired, bound: c.bound, lead: c.lead, force: c.force, aims: c.aims }, K));
process.stdout.write(JSON.stringify(out));
"""


def random_case(rng):
    """Một bộ đầu vào giống ai_of: vùng cung trên giá (có khi giá đang ở trong), vùng cầu dưới giá, ATR quanh giá."""
    zones = []
    for _ in range(rng.randint(0, 8)):
        way = rng.choice((-1, 1))
        prox = rng.uniform(-0.6, 8) * -way if rng.random() < 0.9 else rng.uniform(-0.3, 0.3)
        width = rng.choice((0.0, rng.uniform(0, 1.5)))
        zones.append({"way": way, "prox": prox, "dist": prox - way * width, "week": rng.random() < 0.2, "kind": "x",
                      "points": rng.randint(2, 5), "stay": rng.randint(0, 5)})
    zones.sort(key=lambda z: (z["way"], abs(z["prox"])))
    push, pull = rng.uniform(0.2, 1.0), rng.uniform(0.2, 1.0)
    pace = {"push": push if rng.random() < 0.95 else 0.0, "pull": pull, "size": rng.uniform(1, 7), "back": rng.uniform(0.5, 3.5),
            "push_ref": 0.58, "pull_ref": 0.55}
    bound = None
    if rng.random() < 0.6:
        lo, hi = rng.uniform(0.5, 1.5), rng.uniform(0.5, 1.5)
        bound = [[-lo * (h ** 0.5), hi * (h ** 0.5)] for h in range(1, 27)]
    aims = [{"price": rng.uniform(-6, 6), "kind": rng.choice(("Kijun", "mây mỏng", "khe mây"))} for _ in range(rng.randint(0, 2))]
    tired = {1: rng.randint(0, 3), -1: rng.randint(0, 3)} if rng.random() < 0.3 else None
    return {"trend": rng.choice((-1, 0, 1)), "zones": zones, "pace": pace, "horizon": 26, "bound": bound, "aims": aims, "tired": tired,
            "lead": rng.choice((None, None, 1, -1)), "force": {"flow": rng.choice((-1, 0, 1)), "candle": rng.choice((-1, 0, 1))}}


def close(a, b):
    return abs(a - b) <= 1e-9


def test_js_project_matches_python():
    node = shutil.which("node")
    if not node:
        pytest.skip("không có node")
    rng = random.Random(20261228)
    cases = [random_case(rng) for _ in range(1500)]
    # Nhịp dài đúng nửa nến: round() của Python làm tròn về số chẵn, bản JS phải chọn cùng nến của vùng vận động
    cases.append({**random_case(rng), "zones": [], "trend": 1, "pace": {"push": 0.58, "pull": 0.55, "size": 1.25, "back": 1.0,
                                                                         "push_ref": 0.58, "pull_ref": 0.55}})
    js_in = {"K": CONSTANTS, "cases": [dict(c, tired=c["tired"] and {str(k): v for k, v in c["tired"].items()}) for c in cases]}
    run = subprocess.run([node, "-e", RUN, str(SCRIPT)], input=json.dumps(js_in), capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert run.returncode == 0, run.stderr
    got = json.loads(run.stdout)
    acts = set()
    for case, js in zip(cases, got):
        py = cung_cau.project(case["trend"], case["zones"], case["pace"], case["horizon"], tired=case["tired"], bound=case["bound"],
                              lead=case["lead"], force=case["force"], aims=case["aims"])
        assert js["lead"] == py["lead"]
        assert len(js["path"]) == len(py["path"]) and all(close(a, b) for a, b in zip(js["path"], py["path"])), case
        assert len(js["legs"]) == len(py["legs"]), case
        for a, b in zip(js["legs"], py["legs"]):
            assert (a["act"], a["way"], a["zone"], a["through"], a["capped"], a["why"], a["aim"]) == \
                   (b["act"], b["way"], b["zone"], b["through"], b["capped"], b["why"], b["aim"]), case
            assert all(close(a[k], b[k]) for k in ("h0", "h1", "v0", "v1")), case
            acts.add(b["act"])
    # Bộ đầu vào đủ rộng để đi qua mọi loại nhịp của project
    assert acts >= {"tới", "ngang vượt", "ngang giữ", "quay đầu", "tự do", "yếu", "hồi"}
