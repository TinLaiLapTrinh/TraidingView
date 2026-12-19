/* Test phần tính của thanh công cụ vẽ (không cần trình duyệt). Chạy: node --test "tests/js/*.test.js" */

const test = require("node:test");
const assert = require("node:assert/strict");

const JS = "../../app/static/js/";
require(JS + "indicators/core.js");
const { makeTimeAxis } = require(JS + "chart-indicators.js");
const { TOOLS, toIndex, toTime, roundPrice, magnetPrice, measure, positionStats, keepSides, simplify, rayEnd, shapeOf, hitShape, readDrawings, readPrefs } = require(JS + "chart-drawings.js");

// shapeOf ghi số bằng fmt của common.js (chỉ có trong trình duyệt).
globalThis.fmt = { num: (v, d = 2) => String(Number(v.toFixed(d))), pct: (v) => `${v > 0 ? "+" : ""}${v.toFixed(2)}%` };

const DAY = 86400;
const HOUR = 3600;
const at = (text) => Date.parse(text + "Z") / 1000; // giờ Việt Nam ghi như trục biểu đồ

/* 10 phiên từ thứ Hai 30/11/2026, bỏ thứ Bảy, Chủ nhật. */
const days = [];
for (let t = at("2026-11-30T00:00"); days.length < 10; t += DAY) if (![0, 6].includes(new Date(t * 1000).getUTCDay())) days.push(t);
const daily = makeTimeAxis(days, "D");
const fourHours = makeTimeAxis(days.flatMap((d) => [d + 9 * HOUR, d + 13 * HOUR]), "240");
const weekly = makeTimeAxis([at("2026-11-30T00:00"), at("2026-12-07T00:00")], "W");

test("Đổi khung thời gian: hình vẽ vẫn ở đúng ngày", () => {
  days.forEach((d, i) => {
    assert.equal(toIndex(d, daily, "D"), i);
    assert.equal(toIndex(d, fourHours, "240"), i * 2); // vẽ ở khung Ngày → nến sáng của ngày đó
    assert.equal(toIndex(d + 13 * HOUR, daily, "D"), i); // vẽ ở nến chiều 4h → nến ngày chứa nó
    assert.equal(toIndex(d + 14 * HOUR + 900, fourHours, "240"), i * 2 + 1); // vẽ ở nến 14:15 khung 15m
    assert.equal(toIndex(d, weekly, "W"), i < 5 ? 0 : 1); // khung Tuần: tuần chứa ngày đó
  });
});

test("Vẽ tới phiên tương lai và từ trước nến đầu tiên", () => {
  for (const [axis, res] of [[daily, "D"], [fourHours, "240"], [weekly, "W"]]) {
    for (const i of [0, 3, axis.length - 1, axis.length, axis.length + 7, axis.length + 40]) {
      assert.equal(toIndex(toTime(i, axis), axis, res), i, `${res} ${i}`);
    }
  }
  // Khung nhỏ chỉ có dữ liệu từ 30/11: điểm vẽ ở 10 ngày trước nằm bên trái, càng xa càng âm.
  const before = [10, 20].map((n) => toIndex(days[0] - n * DAY, daily, "D"));
  assert.ok(before[0] < -5 && before[1] < before[0]);
  assert.ok(Math.abs(toIndex(toTime(-8, daily), daily, "D") + 8) < 0.01);
  assert.equal(toIndex(days[0], fourHours, "240"), 0); // cùng ngày với nến đầu: không lệch sang trái
  assert.equal(toIndex(days[0], makeTimeAxis([], "D"), "D"), null);
});

test("Giá làm tròn theo độ mịn đang nhìn; nam châm hút vào giá gần con trỏ nhất", () => {
  assert.equal(roundPrice(19853.37, 32), 19850);
  assert.equal(roundPrice(1712.4567, 0.73), 1712.5);
  assert.equal(roundPrice(0.1 + 0.2, 0.01), 0.3);
  assert.equal(roundPrice(100.5, 0), 100.5);
  const candle = { open: 100, high: 110, low: 95, close: 104 };
  const yOf = (p) => 500 - p; // 1 điểm ảnh = 1 đồng
  assert.equal(magnetPrice(candle, yOf(108), yOf), 110);
  assert.equal(magnetPrice(candle, yOf(103), yOf), 104);
  assert.equal(magnetPrice(candle, yOf(150), yOf), null); // xa quá: không hút
  assert.equal(magnetPrice(undefined, 10, yOf), null); // phiên tương lai chưa có nến
});

test("Thước đo: thay đổi, số nến, số ngày lịch, khối lượng; đo ngược vẫn đúng", () => {
  const candles = days.map((time) => ({ time, volume: 10 }));
  const m = measure({ i: 1, p: 200 }, { i: 6, p: 210 }, candles, daily); // thứ Ba 1/12 → thứ Ba 8/12
  assert.deepEqual(m, { change: 10, pct: 5, bars: 5, days: 7, volume: 60 });
  const back = measure({ i: 6, p: 210 }, { i: 1, p: 200 }, candles, daily);
  assert.equal(back.bars, -5);
  assert.equal(back.volume, 60);
  assert.ok(back.pct < 0);
  assert.equal(measure({ i: 8, p: 1 }, { i: 15, p: 1 }, candles, daily).volume, 20); // nến tương lai không có khối lượng
});

test("Lãi/lỗ: tỉ lệ đúng, chốt lời và cắt lỗ không sang cùng một phía", () => {
  assert.deepEqual(positionStats(100, 95, 110), { stop: -5, target: 10, ratio: 2 });
  assert.equal(positionStats(100, 100, 110).ratio, null);
  const prices = [100, 95, 110];
  assert.equal(keepSides(prices, 1, 103), 100); // kéo cắt lỗ vượt giá vào: dừng ở giá vào
  assert.equal(keepSides(prices, 1, 90), 90);
  assert.equal(keepSides(prices, 2, 98), 100);
  assert.equal(keepSides(prices, 0, 120), 110);
  assert.equal(keepSides([100, 105, 90], 1, 98), 100); // bán trước: cắt lỗ nằm trên
});

test("Nét cọ bỏ bớt điểm thừa mà giữ hai đầu và chỗ gãy", () => {
  const points = Array.from({ length: 101 }, (_, x) => ({ x, y: x < 50 ? x : 100 - x }));
  assert.deepEqual(simplify(points, 1), [points[0], points[50], points[100]]);
  assert.equal(simplify(points.slice(0, 2), 1).length, 2);
});

const view = { width: 800, height: 400, y: (p) => 400 - p, textWidth: (s) => s.length * 7 };
const pt = (x, p) => ({ x, y: view.y(p), i: x / 10, p });
const draw = (tool, points, more) => shapeOf({ tool, color: "#ffffff", width: 2, ...more }, points, view);

test("Mọi công cụ đều vẽ ra được và bấm trúng được chính nét của nó", () => {
  const points = { hline: 1, vline: 1, text: 1, wave: 4, brush: 5, position: 3 };
  const prices = [100, 60, 180, 140, 160];
  for (const tool of Object.keys(TOOLS)) {
    const pts = prices.slice(0, points[tool] || 2).map((p, k) => pt(100 + k * 50, p));
    const shape = draw(tool, pts, { text: "đỉnh cũ" });
    assert.ok(shape.lines.length || shape.area, tool);
    for (const l of shape.lines) {
      const [p, q] = l.pts;
      assert.ok(hitShape(shape, (p.x + q.x) / 2, (p.y + q.y) / 2, 1), tool);
    }
    assert.equal(hitShape(shape, 799, tool === "hline" || tool === "fib" ? 10 : 1, 1), false, tool);
  }
});

test("Bấm vào ruột khung tô màu không tính là trúng, để còn kéo được biểu đồ", () => {
  const shape = draw("rect", [pt(100, 100), pt(500, 300)]);
  assert.equal(hitShape(shape, 300, view.y(200), 6), false);
  assert.equal(hitShape(shape, 300, view.y(300), 6), true);
});

test("Fibonacci vẽ tay: 0 ở cuối sóng, 1 ở đầu sóng, như chỉ báo Fibonacci", () => {
  const texts = draw("fib", [pt(100, 100), pt(200, 300)]).texts.map((t) => t.text);
  assert.equal(texts[0], "0 (300)");
  assert.ok(texts.includes("0.5 (200)") && texts.includes("0.618 (176.4)"));
  assert.equal(texts[texts.length - 1], "1 (100)");
});

test("Tia kéo tới mép khung theo đúng hướng", () => {
  assert.deepEqual(rayEnd({ x: 100, y: 100 }, { x: 200, y: 110 }, view), { x: 800, y: 170 });
  assert.deepEqual(rayEnd({ x: 200, y: 110 }, { x: 100, y: 100 }, view), { x: 0, y: 90 });
  assert.deepEqual(rayEnd({ x: 100, y: 100 }, { x: 100, y: 50 }, view), { x: 100, y: 0 });
});

test("Bản lưu hỏng: chỉ bỏ hình hỏng, hình còn lại vẫn đọc được", () => {
  const good = { tool: "trend", points: [{ t: 1, p: 2 }, { t: 3, p: 4 }], color: "#ff0000", width: 3, res: "D" };
  const bad = [
    null, 5, {}, { ...good, tool: "toString" }, { ...good, tool: "ruler" }, { ...good, points: [{ t: 1, p: 2 }] },
    { ...good, points: [{ t: 1, p: null }, { t: 3, p: 4 }] }, { tool: "text", points: [{ t: 1, p: 2 }], text: " " },
  ];
  assert.deepEqual(readDrawings([...bad, good]), [good]);
  assert.deepEqual(readDrawings([{ ...good, color: "javascript:", width: 99, res: 1 }])[0], { ...good, color: "#64b5f6", width: 2 });
  for (const value of [null, undefined, "x", {}]) assert.deepEqual(readDrawings(value), []);
  assert.deepEqual(readDrawings(JSON.parse(JSON.stringify([good]))), [good]);
});

test("Lựa chọn của thanh công cụ: màn hình hẹp thì đóng sẵn, người dùng đã chọn thì theo người dùng", () => {
  assert.equal(readPrefs(null, true).open, true);
  assert.equal(readPrefs(null, false).open, false);
  assert.equal(readPrefs({ open: true }, false).open, true);
  assert.deepEqual(readPrefs({ magnet: "x", color: "red", width: 9 }, true), readPrefs(null, true));
});
