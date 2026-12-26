/* SMC (indicators/smc.js): cùng số với app/services/price_action.py (tests/test_price_action.py, cùng dãy giá). */
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const SMC = require("../../app/static/js/indicators/smc.js");

/* Dãy giá có nhiều lần phá cấu trúc; flip: lật ngược (300 − giá) để có cả chiều tăng. */
function series(flip) {
  const out = [];
  let prev = 100;
  for (let k = 0; k < 260; k++) {
    let close = 100 + 15 * Math.sin(k / 9) + 6 * Math.sin(k / 3.1) + 0.05 * k + 9 * Math.tanh((k % 41 - 20) / 2) * (k % 82 < 41 ? 1 : 0)
      - 9 * Math.tanh((k % 31 - 15) / 2) * (k % 62 >= 31 ? 1 : 0);
    if (flip) close = 300 - close;
    const open = k ? prev : close;
    out.push({ open, high: Math.max(open, close) + 1 + (k % 3) * 0.5, low: Math.min(open, close) - 1 - (k % 2) * 0.5, close });
    prev = close;
  }
  return out;
}
const near = (a, b) => assert.ok(Math.abs(a - b) <= 1e-4, `${a} ≠ ${b}`);

test("SMC: CHoCH, BOS và order block cùng số với bản Python", () => {
  const cases = [
    [0, 100, -1, [[19, 1, "first", 108.5134, 8], [41, -1, "choch", 102.0546, 37], [45, -1, "bos", 98.2897, 41], [82, -1, "bos", 110.4786, 75]],
      [["FVG", -1, 107.5388, 113.7685, 82], ["OB", -1, 114.0557, 117.4024, 80]]],
    [1, 60, 1, [[19, -1, "first", 191.9866, 7], [41, 1, "choch", 198.1864, 35], [45, 1, "bos", 202.2103, 41]],
      [["FVG", 1, 195.416, 198.2184, 41], ["OB", 1, 191.5261, 195.416, 40]]],
  ];
  for (const [flip, cut, trend, breaks, zones] of cases) {
    const out = SMC.analyze(series(flip).slice(0, cut + 1));
    assert.equal(out.trend, trend);
    assert.deepEqual(out.breaks.map((b) => [b.i, b.way, b.kind, b.pivot]), breaks.map(([i, w, k, , p]) => [i, w, k, p]));
    out.breaks.forEach((b, k) => near(b.level, breaks[k][3]));
    assert.deepEqual(out.zones.map((z) => [z.kind, z.way, z.i]), zones.map(([k, w, , , i]) => [k, w, i]));
    out.zones.forEach((z, k) => { near(z.low, zones[k][2]); near(z.high, zones[k][3]); });
  }
  const kinds = SMC.analyze(series(0)).breaks.map((b) => b.kind);
  assert.equal(kinds.length, 12);
  assert.equal(kinds.filter((k) => k === "choch").length, 7);
});

test("SMC: không nhìn trước tương lai — thêm nến sau mốc không đổi các lần phá cấu trúc tới mốc đó", () => {
  const all = series(0);
  for (const cut of [60, 120, 200]) {
    const now = SMC.analyze(all.slice(0, cut + 1)).breaks;
    const later = SMC.analyze(all.slice(0, cut + 40)).breaks.filter((b) => b.i <= cut);
    assert.deepEqual(later, now);
  }
});

test("SMC: order block hết hiệu lực khi giá đóng cửa vượt qua mép xa của nó", () => {
  const all = series(0);
  const zone = SMC.analyze(all.slice(0, 101)).zones.find((z) => z.kind === "OB");
  const end = all.findIndex((bar, i) => i > 100 && bar.close > zone.high);
  assert.ok(end > 100);
  assert.ok(SMC.analyze(all.slice(0, end)).zones.some((z) => z.kind === "OB" && z.i === zone.i)); // tới trước nến vượt: còn
  assert.ok(!SMC.analyze(all.slice(0, end + 1)).zones.some((z) => z.kind === "OB" && z.i === zone.i)); // nến vượt: hết
});
