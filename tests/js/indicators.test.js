/* Test phần tính chỉ báo (không cần trình duyệt). Chạy: node --test "tests/js/*.test.js" */

const test = require("node:test");
const assert = require("node:assert/strict");

const JS = "../../app/static/js/";
require(JS + "indicators/core.js");
const ALL = ["volume", "ichimoku", "ma", "rsi", "macd", "aroon", "dmi", "rvgi", "supertrend", "bollinger", "vpvr", "correlation", "fibonacci"];
for (const name of ALL) require(JS + `indicators/${name}.js`);
const { makeTimeAxis, placeLine, placeCloud, placeHistogram, fold } = require(JS + "chart-indicators.js");
const { TA, Indicators } = globalThis;

const close = (actual, expected, eps = 1e-9) =>
  assert.ok(Math.abs(actual - expected) < eps, `${actual} ≠ ${expected}`);

/* Nến giả lập có giá ngẫu nhiên nhưng cố định (để test lặp lại được). */
function fakeCandles(n, seed = 7) {
  let s = seed;
  const rnd = () => ((s = (s * 16807) % 2147483647) / 2147483647);
  const out = [];
  let price = 100;
  for (let i = 0; i < n; i++) {
    const open = price;
    price = Math.max(1, price + (rnd() - 0.5) * 6);
    const high = Math.max(open, price) + rnd() * 2;
    const low = Math.min(open, price) - rnd() * 2;
    out.push({ time: 1700000000 + i * 86400, open, high, low, close: price, volume: 1000 });
  }
  return out;
}

const midOf = (candles, end, n) => {
  const win = candles.slice(end - n + 1, end + 1);
  return (Math.max(...win.map((c) => c.high)) + Math.min(...win.map((c) => c.low))) / 2;
};

test("SMA, WMA: n phiên gần nhất, ô thiếu dữ liệu là null", () => {
  assert.deepEqual(TA.sma([1, 2, 3, 4, 5], 3), [null, null, 2, 3, 4]);
  // WMA 3 tại phiên cuối: (3×5 + 2×4 + 1×3) ÷ 6
  assert.deepEqual(TA.wma([1, 2, 3, 4, 5], 3), [null, null, 14 / 6, 20 / 6, 26 / 6]);
});

test("EMA, RMA: khởi đầu bằng SMA rồi làm mượt", () => {
  const ema = TA.ema([1, 2, 3, 4, 5], 3); // α = 0.5
  assert.deepEqual(ema.slice(0, 2), [null, null]);
  close(ema[2], 2);
  close(ema[3], 2 + 0.5 * (4 - 2));
  close(ema[4], 3 + 0.5 * (5 - 3));

  const rma = TA.rma([1, 2, 3, 4, 5], 3); // α = 1/3
  close(rma[2], 2);
  close(rma[3], 2 + (4 - 2) / 3);
});

test("EMA bỏ qua đoạn null ở đầu (dùng cho chuỗi dẫn xuất như MACD)", () => {
  const ema = TA.ema([null, null, 1, 2, 3], 2);
  assert.deepEqual(ema.slice(0, 3), [null, null, null]);
  close(ema[3], 1.5);
});

test("Ichimoku khớp định nghĩa (Đỉnh cao nhất n phiên + Đáy thấp nhất n phiên) ÷ 2", () => {
  const candles = fakeCandles(300);
  const p = Indicators.defaults(Indicators.get("ichimoku"));
  assert.deepEqual(p, { tenkan: 9, kijun: 17, senkouB: 26, shift: 26, chikou: 26, dg1: 65, dg2: 129 });

  const out = Indicators.compute("ichimoku", candles, p);
  assert.equal(out.tenkan[7], null);
  assert.equal(out.kijun[15], null);
  assert.equal(out.dg2[127], null);
  for (const i of [8, 16, 25, 64, 128, 200, 299]) {
    if (i >= 8) close(out.tenkan[i], midOf(candles, i, 9));
    if (i >= 16) close(out.kijun[i], midOf(candles, i, 17));
    if (i >= 25) close(out.senkouB[i], midOf(candles, i, 26));
    if (i >= 64) close(out.dg1[i], midOf(candles, i, 65));
    if (i >= 128) close(out.dg2[i], midOf(candles, i, 129));
    if (i >= 16) close(out.senkouA[i], (out.tenkan[i] + out.kijun[i]) / 2);
    assert.equal(out.chikou[i], candles[i].close);
  }
});

test("Ichimoku nhận tham số riêng", () => {
  const candles = fakeCandles(100);
  const out = Indicators.compute("ichimoku", candles, { tenkan: 5, kijun: 10 });
  close(out.tenkan[50], midOf(candles, 50, 5));
  close(out.kijun[50], midOf(candles, 50, 10));
  close(out.senkouB[50], midOf(candles, 50, 26)); // không truyền → mặc định
});

test("Ichimoku: Senkou vẽ tới trước, Chikou vẽ lùi theo offset của plot", () => {
  const def = Indicators.get("ichimoku");
  const p = Indicators.defaults(def);
  const offset = (key) => def.plots.find((x) => x.key === key).offset(p);
  assert.equal(offset("senkouA"), 26);
  assert.equal(offset("senkouB"), 26);
  assert.equal(offset("cloud"), 26);
  assert.equal(offset("chikou"), -26);
});

test("Chuẩn hóa tham số: kẹp min/max, giá trị hỏng về mặc định", () => {
  const def = Indicators.get("ichimoku");
  const p = Indicators.normalize(def, { tenkan: 0, kijun: "abc", senkouB: 9999, shift: 12.6 });
  assert.equal(p.tenkan, 1);
  assert.equal(p.kijun, 17);
  assert.equal(p.senkouB, 500);
  assert.equal(p.shift, 13);

  const tenkan = def.params[0];
  assert.deepEqual(Indicators.check(tenkan, "12"), { ok: true, value: 12 });
  assert.equal(Indicators.check(tenkan, "").ok, false);
  assert.equal(Indicators.check(tenkan, "1.5").ok, false);
  assert.equal(Indicators.check(tenkan, "0").ok, false);

  const ma = Indicators.get("ma");
  assert.equal(Indicators.normalize(ma, { type: "XYZ" }).type, "SMA");
  assert.equal(Indicators.check(ma.params[0], "EMA").ok, true);
});

test("MA chọn được loại; RSI giữ nguyên cách tính cũ", () => {
  const candles = fakeCandles(60);
  const closes = candles.map((c) => c.close);
  assert.deepEqual(Indicators.compute("ma", candles, { type: "EMA", period: 10 }).ma, TA.ema(closes, 10));
  assert.deepEqual(Indicators.compute("rsi", candles, {}).rsi, TA.rsi(closes, 14));
});

test("Trục thời gian khung Ngày: phiên tương lai bỏ thứ Bảy, Chủ nhật", () => {
  const thu = Date.UTC(2026, 11, 10) / 1000; // thứ Năm 10/12/2026
  const fri = thu + 86400;
  const axis = makeTimeAxis([thu, fri], "D");
  const day = (i) => new Date(axis.at(i) * 1000).toISOString().slice(0, 10);
  assert.equal(axis.at(1), fri);
  assert.equal(day(2), "2026-12-14"); // thứ Hai
  assert.equal(day(6), "2026-12-18"); // thứ Sáu
  assert.equal(day(7), "2026-12-21"); // thứ Hai tuần sau
  assert.equal(axis.at(-1), undefined);
});

test("Trục thời gian khung phút: lặp lại giờ giao dịch đã thấy, sang ngày làm việc kế tiếp", () => {
  const fri = Date.UTC(2026, 11, 11) / 1000; // thứ Sáu, giờ đã cộng múi giờ VN
  const times = [9 * 3600, 9.5 * 3600, 14 * 3600, 14.5 * 3600].map((t) => fri + t);
  const axis = makeTimeAxis(times, "30");
  const at = (i) => new Date(axis.at(i) * 1000).toISOString().slice(0, 16);
  assert.equal(at(4), "2026-12-14T09:00"); // thứ Hai, mở phiên
  assert.equal(at(5), "2026-12-14T09:30");
  assert.equal(at(7), "2026-12-14T14:30");
  assert.equal(at(8), "2026-12-15T09:00");
});

test("placeLine / placeCloud dịch giá trị đúng số phiên", () => {
  // Phiên tương lai lặp lại các mốc 10, 20, 30 giây của ngày làm việc kế tiếp (1970-01-02).
  const axis = makeTimeAxis([10, 20, 30], "1");
  assert.deepEqual(placeLine([1, null, 3], 2, axis), [
    { time: 30, value: 1 },
    { time: 86400 + 20, value: 3 },
  ]);
  assert.deepEqual(placeLine([1, 2, 3], -2, axis), [{ time: 10, value: 3 }]);
  assert.deepEqual(placeCloud([5, 6, null], [4, 7, 1], 1, axis), [
    { time: 20, upper: 5, lower: 4 },
    { time: 30, upper: 6, lower: 7 },
  ]);
});

/* ---------- Các chỉ báo còn lại trong docs/cong-thuc-chi-bao-ky-thuat.md ---------- */

test("Khối lượng + đủ 12 chỉ báo của tài liệu, mỗi chỉ báo có mô tả và nhãn tham số", () => {
  assert.deepEqual(Indicators.list().map((d) => d.id), ALL);
  for (const d of Indicators.list()) {
    assert.ok(d.desc, `${d.id} thiếu desc`);
    for (const p of d.params) assert.ok(p.label && p.short, `${d.id}.${p.key} thiếu nhãn`);
    const out = d.compute(fakeCandles(200), Indicators.defaults(d), { closes: () => fakeCandles(200, 3).map((c) => c.close) });
    assert.equal(typeof out, "object");
  }
});

test("MACD = EMA nhanh − EMA chậm; Signal = EMA của MACD; Histogram = MACD − Signal", () => {
  const candles = fakeCandles(120);
  const closes = candles.map((c) => c.close);
  const out = Indicators.compute("macd", candles, {});
  const fast = TA.ema(closes, 12);
  const slow = TA.ema(closes, 26);
  assert.equal(out.macd[24], null);
  close(out.macd[25], fast[25] - slow[25]);
  const signal = TA.ema(out.macd, 9);
  assert.equal(out.signal[32], null);
  close(out.signal[33], signal[33]);
  close(out.hist[100], out.macd[100] - out.signal[100]);
});

test("Aroon: đỉnh / đáy trong hôm nay và n phiên trước", () => {
  const mk = (high, low) => ({ open: 1, high, low, close: 1, volume: 1 });
  // n = 4: cửa sổ 5 phiên. Đỉnh cao nhất ở 2 phiên trước, đáy thấp nhất là hôm nay.
  const candles = [mk(5, 3), mk(6, 3), mk(9, 2), mk(7, 2), mk(6, 1)];
  const out = Indicators.compute("aroon", candles, { period: 4 });
  assert.equal(out.up[3], null);
  close(out.up[4], (100 * (4 - 2)) / 4);
  close(out.down[4], 100);
});

test("DMI: +DM / −DM, TR, DI = 100 × RMA(DM) ÷ RMA(TR), DX", () => {
  const candles = fakeCandles(80);
  const out = Indicators.compute("dmi", candles, { period: 5 });
  const plus = [null];
  const minus = [null];
  for (let i = 1; i < candles.length; i++) {
    const up = candles[i].high - candles[i - 1].high;
    const down = candles[i - 1].low - candles[i].low;
    plus.push(up > down && up > 0 ? up : 0);
    minus.push(down > up && down > 0 ? down : 0);
  }
  const tr = TA.rma(TA.trueRange(candles), 5);
  const i = 60;
  const p = (100 * TA.rma(plus, 5)[i]) / tr[i];
  const m = (100 * TA.rma(minus, 5)[i]) / tr[i];
  close(out.diPlus[i], p);
  close(out.diMinus[i], m);
  close(out.dx[i], (100 * Math.abs(p - m)) / (p + m));
  assert.ok(out.dx.every((v) => v === null || (v >= 0 && v <= 100)));
});

test("RVGI: tổng n phiên thân nến làm mượt ÷ tổng n phiên biên độ làm mượt", () => {
  const candles = fakeCandles(60);
  const out = Indicators.compute("rvgi", candles, { period: 10 });
  const sw = (f, i) => (f(candles[i]) + 2 * f(candles[i - 1]) + 2 * f(candles[i - 2]) + f(candles[i - 3])) / 6;
  const body = (c) => c.close - c.open;
  const range = (c) => c.high - c.low;
  const at = (i) => {
    let b = 0;
    let r = 0;
    for (let k = 0; k < 10; k++) {
      b += sw(body, i - k);
      r += sw(range, i - k);
    }
    return b / r;
  };
  assert.equal(out.rvgi[11], null);
  close(out.rvgi[12], at(12));
  close(out.signal[40], (at(40) + 2 * at(39) + 2 * at(38) + at(37)) / 6);
});

test("SuperTrend: đảo chiều khi đóng cửa vượt dải; đường ở dải dưới khi tăng, dải trên khi giảm", () => {
  // Giảm đều rồi tăng mạnh: phải có lúc chuyển sang tăng.
  const candles = [];
  for (let i = 0; i < 40; i++) {
    const base = i < 20 ? 100 - i : 80 + (i - 20) * 4;
    candles.push({ open: base, high: base + 1, low: base - 1, close: base, volume: 1 });
  }
  const out = Indicators.compute("supertrend", candles, { period: 5, factor: 2 });
  const firstTrend = out.trend.findIndex((t) => t !== null);
  assert.equal(out.trend[firstTrend], -1); // phiên đầu có ATR: giảm
  const flip = out.trend.findIndex((t) => t === 1);
  assert.ok(flip > 20, "phải chuyển sang tăng sau khi giá bật lên");
  for (let i = 0; i < candles.length; i++) {
    if (out.trend[i] === 1) assert.ok(out.up[i] < candles[i].close && out.down[i] === null);
    if (out.trend[i] === -1) assert.ok(out.down[i] !== null && out.up[i] === null);
  }
  // Khi đang giảm, dải trên chỉ được hạ xuống (giá không vượt lên trên nó).
  for (let i = firstTrend + 1; i < flip; i++) assert.ok(out.down[i] <= out.down[i - 1] + 1e-9);
});

test("Bollinger: σ chia n (không phải n − 1)", () => {
  const candles = fakeCandles(50);
  const out = Indicators.compute("bollinger", candles, { period: 20, mult: 2 });
  const win = candles.slice(11, 31).map((c) => c.close);
  const mean = win.reduce((a, b) => a + b, 0) / 20;
  const sigma = Math.sqrt(win.reduce((a, b) => a + (b - mean) ** 2, 0) / 20);
  close(out.middle[30], mean);
  close(out.upper[30], mean + 2 * sigma);
  close(out.lower[30], mean - 2 * sigma);
});

test("VPVR: chia khối lượng theo đoạn Đỉnh–Đáy, POC và Value Area", () => {
  const candles = [
    { open: 10, high: 14, low: 10, close: 14, volume: 400 }, // trải đều 4 hàng: 100 mỗi hàng
    { open: 11, high: 12, low: 11, close: 12, volume: 300 }, // dồn vào hàng 11–12
  ];
  const out = Indicators.compute("vpvr", candles, { rows: 4, va: 70 });
  assert.deepEqual(out.profile.rows.map((r) => r.volume), [100, 400, 100, 100]);
  close(out.poc, 11.5);
  // Tổng 700, cần 490: hàng POC 400 + hàng trên (bằng hàng dưới → lấy hàng trên) 100 = 500.
  assert.deepEqual(out.profile.rows.map((r) => r.inValueArea), [false, true, true, false]);
  close(out.vah, 13);
  close(out.val, 11);
});

test("Correlation: cùng chiều → 1, ngược chiều → −1, thiếu dữ liệu so sánh → null", () => {
  const candles = fakeCandles(40);
  const x = candles.map((c) => c.close);
  const same = Indicators.compute("correlation", candles, { period: 10 }, { closes: () => x.map((v) => 2 * v + 5) });
  close(same.r[30], 1);
  const opposite = Indicators.compute("correlation", candles, { period: 10 }, { closes: () => x.map((v) => -v) });
  close(opposite.r[30], -1);
  const missing = Indicators.compute("correlation", candles, { period: 10 }, { closes: () => null });
  assert.ok(missing.r.every((v) => v === null));
  assert.equal(Indicators.normalize(Indicators.get("correlation"), { symbol: "hose:vn30" }).symbol, "HOSE:VN30");
  assert.equal(Indicators.check(Indicators.get("correlation").params[0], "VNINDEX").ok, false);
});

test("Fibonacci: ví dụ trong tài liệu (A = 20, B = 30, C = 26)", () => {
  const mk = (high, low) => ({ open: low, high, low, close: high, volume: 1 });
  const candles = [mk(22, 20), mk(25, 21), mk(30, 24), mk(29, 26), mk(28, 27)];
  const out = Indicators.compute("fibonacci", candles, { lookback: 50 });
  assert.equal(out.wave.up, true);
  assert.deepEqual([out.wave.A.price, out.wave.B.price, out.wave.C.price], [20, 30, 26]);
  close(out.retracement.levels.find((l) => l.label === "0.618").price, 23.82);
  close(out.extension.levels.find((l) => l.label === "1.618").price, 42.18);
  assert.equal(out.retracement.levels[0].from, candles[0].time); // vẽ từ điểm A
});

test("Histogram tô màu theo dấu; tìm chỉ báo không dấu", () => {
  const axis = makeTimeAxis([1, 2, 3], "D");
  assert.deepEqual(placeHistogram([1, -2, null], 0, axis, "up", "down"), [
    { time: 1, value: 1, color: "up" },
    { time: 2, value: -2, color: "down" },
  ]);
  assert.deepEqual(placeLine([1, null, 3], 0, axis, true), [{ time: 1, value: 1 }, { time: 2 }, { time: 3, value: 3 }]);
  assert.equal(fold("Đường Trung Bình"), "duong trung binh");
});

test("Khối lượng: cột tô theo hướng nến, MA khối lượng là SMA", () => {
  const mk = (open, close, volume) => ({ open, high: Math.max(open, close), low: Math.min(open, close), close, volume });
  const candles = [mk(10, 11, 100), mk(11, 10, 200), mk(10, 10, 300)];
  const out = Indicators.compute("volume", candles, { maLength: 2 });
  assert.deepEqual(out.volume, [100, 200, 300]);
  assert.deepEqual(out.direction, [1, -1, 1]); // C = O tính là phiên tăng
  assert.deepEqual(out.ma, [null, 150, 250]);
  const axis = makeTimeAxis([1, 2, 3], "D");
  // Màu theo hướng nến, không theo dấu khối lượng (luôn dương).
  assert.deepEqual(
    placeHistogram(out.volume, 0, axis, "up", "down", out.direction).map((d) => d.color),
    ["up", "down", "up"]
  );
  const def = Indicators.get("volume");
  assert.equal(def.plots.find((p) => p.key === "ma").visible, false); // MA mặc định ẩn
  assert.equal(def.pane, "own"); // pane riêng…
  assert.equal(def.pinBottom, true); // …luôn nằm dưới cùng
  assert.equal(def.builtin, true); // chỉ báo mặc định: luôn có, không xóa
  assert.equal(def.collapseHidden, true); // tắt là gỡ hẳn pane
});
