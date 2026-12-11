/* Test phần tính chỉ báo (không cần trình duyệt). Chạy: node --test "tests/js/*.test.js" */

const test = require("node:test");
const assert = require("node:assert/strict");

const JS = "../../app/static/js/";
require(JS + "indicators/core.js");
require(JS + "indicators/ma.js");
require(JS + "indicators/rsi.js");
require(JS + "indicators/ichimoku.js");
const { makeTimeAxis, placeLine, placeCloud } = require(JS + "chart-indicators.js");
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
