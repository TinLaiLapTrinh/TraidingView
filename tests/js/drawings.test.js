/* Test phần tính của thanh công cụ vẽ (không cần trình duyệt). Chạy: node --test "tests/js/*.test.js" */

const test = require("node:test");
const assert = require("node:assert/strict");

const JS = "../../app/static/js/";
require(JS + "indicators/core.js");
const { makeTimeAxis } = require(JS + "chart-indicators.js");
const Background = require(JS + "chart-background.js");
const { TOOLS, GROUPS, SOLO, ICONS, positionOf, regression, toIndex, toTime, roundPrice, magnetPrice, measure, positionStats, keepSides, simplify, rayEnd, offsetFromLine, insidePolygon, shapeOf, hitShape, overShape, readDrawings, readPrefs } = require(JS + "chart-drawings.js");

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

test("Giá làm tròn theo độ mịn đang nhìn", () => {
  assert.equal(roundPrice(19853.37, 32), 19850);
  assert.equal(roundPrice(1712.4567, 0.73), 1712.5);
  assert.equal(roundPrice(0.1 + 0.2, 0.01), 0.3);
  assert.equal(roundPrice(100.5, 0), 100.5);
});

const magnetCandle = { open: 100, high: 110, low: 95, close: 104 }; // giữa nến (từ chân tới đỉnh râu): 102,5
const magnetY = (p) => 500 - p; // 1 điểm ảnh = 1 đồng, y tăng xuống dưới

test("Nam châm hít nhẹ: nửa trên nến khớp đỉnh râu, nửa dưới khớp chân râu; ngoài nến gần thì hút, xa thì tự do", () => {
  const at = (p, mode) => magnetPrice(magnetCandle, magnetY(p), magnetY, mode);
  assert.equal(at(103), 110); // nửa trên, dù sát giá đóng 104
  assert.equal(at(102), 95); // nửa dưới
  assert.equal(at(125), 110); // trên đỉnh râu 15 px: vẫn hút
  assert.equal(at(80), 95); // dưới chân râu 15 px
  assert.equal(at(130), null); // trên đỉnh râu 20 px: tự do
  assert.equal(at(150, "weak"), null);
  assert.equal(magnetPrice(undefined, 10, magnetY), null); // phiên tương lai chưa có nến
});

test("Nam châm hít mạnh: luôn khớp giá mở/cao/thấp/đóng gần con trỏ nhất, xa nến bao nhiêu cũng vậy", () => {
  const at = (p) => magnetPrice(magnetCandle, magnetY(p), magnetY, "strong");
  assert.equal(at(103), 104);
  assert.equal(at(99), 100);
  assert.equal(at(400), 110); // cao hơn đỉnh râu 290 px
  assert.equal(at(-200), 95);
  assert.equal(magnetPrice(undefined, 10, magnetY, "strong"), null);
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
  const points = {
    hline: 1, hray: 1, vline: 1, text: 1, pricelabel: 1, wave: 4, brush: 5, highlighter: 5, long: 3, short: 3, channel: 3, pitchfork: 3, fibext: 3,
    triangle: 3, abcd: 4, xabcd: 5, hs: 7, elliott: 6, elliottabc: 4,
  };
  const prices = [100, 60, 180, 140, 160, 120, 150];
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

test("Thanh công cụ chia mục: mỗi công cụ có đúng một chỗ, đủ tên, gợi ý, biểu tượng; đủ các mục và công cụ người dùng muốn", () => {
  const listed = [...GROUPS.flatMap((g) => g.tools), ...SOLO]; // SOLO: công cụ có nút riêng, ngoài các mục
  assert.deepEqual(SOLO, ["ruler"]); // thước đo đứng riêng một nút (người dùng yêu cầu 28/12/2026)
  assert.equal(new Set(listed).size, listed.length);
  assert.deepEqual(new Set(listed), new Set(Object.keys(TOOLS))); // công cụ nào cũng có mục, không mục nào có công cụ lạ
  for (const key of listed) assert.ok(TOOLS[key].name && TOOLS[key].hint && ICONS[key], key);
  assert.deepEqual(GROUPS.map((g) => g.name), ["Đường kẻ", "Fibonacci và Gann", "Mẫu hình", "Dự báo và đo", "Hình và cọ", "Ghi chú"]);
  for (const key of ["long", "short", "pricerange", "daterange", "pricelabel", "regression", "fibfan", "gannfan", "pitchfork", "highlighter"]) assert.ok(listed.includes(key), key);
  assert.deepEqual(GROUPS.find((g) => g.name === "Mẫu hình").tools, ["wave", "abcd", "xabcd", "hs", "elliott", "elliottabc"]);
  for (const key of ["cursor", "magnet", "magnetStrong", "lock", "unlock", "eye", "eyeOff", "trash", "chevron"]) assert.ok(ICONS[key], key);
});

test("Fibonacci nhiều màu: mỗi mức một màu, tô nhạt giữa hai mức liền nhau, nhãn cùng màu với mức", () => {
  const shape = draw("fib", [pt(100, 100), pt(200, 300)]);
  const levels = shape.lines.slice(1); // bỏ nét đứt nối hai điểm
  assert.equal(levels.length, 7);
  assert.equal(new Set(levels.map((l) => l.color)).size, 6); // 0 và 1 cùng màu xám, như TradingView
  assert.equal(shape.fills.length, 6); // 7 mức, 6 khoảng
  assert.ok(shape.fills.every((f) => f.color && f.alpha < 0.2));
  const half = shape.texts.find((t) => t.text.startsWith("0.5 "));
  assert.equal(half.color, levels[3].color);
  const ext = draw("fibext", [pt(100, 100), pt(200, 200), pt(300, 150)]);
  assert.equal(new Set(ext.lines.slice(1).map((l) => l.color)).size, 7); // 8 mức mở rộng: 0 và 1 cùng màu
  const time = draw("fibtime", [pt(100, 100), pt(150, 100)]).lines.slice(1);
  assert.equal(new Set(time.map((l) => l.color)).size, time.length);
});

test("Mua, Bán: một lần bấm ra khung đủ ba điểm; Mua cắt lỗ dưới, chốt lời trên; Bán ngược lại", () => {
  const entry = { t: 5 * DAY, p: 100 };
  assert.deepEqual(positionOf("long", entry, 4, 9 * DAY), [entry, { t: 9 * DAY, p: 96 }, { t: 9 * DAY, p: 108 }]);
  assert.deepEqual(positionOf("short", entry, 4, 9 * DAY), [entry, { t: 9 * DAY, p: 104 }, { t: 9 * DAY, p: 92 }]);
  assert.equal(TOOLS.long.count, 1);
  const texts = (tool, prices) => draw(tool, prices.map((p, k) => pt(100 + k * 100, p))).texts.map((t) => t.text);
  assert.ok(texts("long", [100, 96, 108]).some((t) => t.startsWith("Mua 100")));
  assert.ok(texts("short", [100, 104, 92]).some((t) => t.startsWith("Bán 100")));
});

test("Bản lưu cũ có khung Lãi / lỗ (position): đọc thành Mua hoặc Bán theo chỗ đặt chốt lời", () => {
  const base = { color: "#ff0000", width: 2, res: "D" };
  const points = (stop, target) => [{ t: 1, p: 100 }, { t: 2, p: stop }, { t: 2, p: target }];
  const [up, down] = readDrawings([{ ...base, tool: "position", points: points(95, 110) }, { ...base, tool: "position", points: points(105, 90) }]);
  assert.deepEqual([up.tool, down.tool], ["long", "short"]);
  assert.deepEqual(up.points, points(95, 110));
  assert.deepEqual(readDrawings([{ ...base, tool: "position", points: points(95, 110).slice(0, 2) }]), []);
});

test("Kênh hồi quy: đường giữa là hồi quy giá đóng cửa, hai đường kia cách 2 lần độ lệch chuẩn", () => {
  const closes = [10, 12, 14, 16, 18, 20];
  assert.deepEqual(regression((i) => closes[i], 0, 5), { slope: 2, intercept: 10, dev: 0 });
  const zigzag = [10, 14, 10, 14]; // hồi quy: 10,8 + 0,8 × i; phần dư -0,8; 2,4; -2,4; 0,8 → độ lệch chuẩn √3,2
  const fit = regression((i) => zigzag[i], 0, 3);
  assert.ok(Math.abs(fit.slope - 0.8) < 1e-9 && Math.abs(fit.intercept - 10.8) < 1e-9 && Math.abs(fit.dev - Math.sqrt(3.2)) < 1e-9);
  assert.equal(regression((i) => [5][i], 0, 3), null); // chỉ một nến có giá
  // Trên biểu đồ: nến i ở x = 10 × i, giá đóng cửa 100 + 10 × i ± 10 xen kẽ
  const prices = Array.from({ length: 21 }, (_, i) => 100 + 10 * i + (i % 2 ? 10 : -10));
  const shape = shapeOf({ tool: "regression", color: "#ffffff", width: 2 }, [pt(0, 50), pt(200, 50)], { ...view, close: (i) => prices[i] });
  const [top, bottom, mid] = shape.lines;
  assert.equal(shape.lines.length, 3);
  assert.equal(mid.dash, true);
  const priceAt = (q) => view.y(0) - q.y;
  assert.ok(priceAt(top.pts[0]) > priceAt(mid.pts[0]) && priceAt(mid.pts[0]) > priceAt(bottom.pts[0]));
  assert.ok(Math.abs(priceAt(top.pts[0]) - priceAt(mid.pts[0]) - (priceAt(mid.pts[0]) - priceAt(bottom.pts[0]))) < 1e-9); // cách đều đường giữa
  assert.equal(shape.handles[0].y, mid.pts[0].y); // chấm kéo nằm trên đường giữa
  assert.equal(draw("regression", [pt(0, 50), pt(200, 50)]).lines.length, 1); // chưa có giá đóng cửa: chỉ nối hai điểm
});

test("Quạt Fibonacci, quạt Gann: tia 0 (Fibonacci), 1/1 (Gann) đi qua điểm thứ hai; mỗi tia một màu", () => {
  const slope = (l) => (l.pts[1].y - l.pts[0].y) / (l.pts[1].x - l.pts[0].x);
  const fib = draw("fibfan", [pt(100, 100), pt(200, 200)]);
  const rays = fib.lines.slice(1);
  assert.equal(rays.length, 7);
  assert.equal(slope(rays[0]), -1); // qua điểm cuối sóng: giá lên 100 trong 100 px
  assert.equal(slope(rays[6]), 0); // mức 1: nằm ngang ở giá đầu sóng
  assert.ok(Math.abs(slope(rays[3]) + 0.5) < 1e-9); // mức 0.5: nửa đường
  assert.equal(new Set(rays.map((l) => l.color)).size, 6);
  const gann = draw("gannfan", [pt(100, 100), pt(200, 200)]);
  assert.equal(gann.lines.length, 9);
  [-8, -4, -3, -2, -1, -0.5, -1 / 3, -0.25, -0.125].forEach((k, n) => assert.ok(Math.abs(slope(gann.lines[n]) - k) < 1e-9, `${n}`));
  assert.deepEqual(gann.texts.map((t) => t.text), ["8/1", "4/1", "3/1", "2/1", "1/1", "1/2", "1/3", "1/4", "1/8"]);
  assert.equal(new Set(gann.lines.map((l) => l.color)).size, 9);
});

test("Chĩa ba Andrews: đường giữa từ điểm gốc qua trung điểm đỉnh – đáy, hai răng song song với nó", () => {
  const shape = draw("pitchfork", [pt(100, 100), pt(200, 200), pt(200, 100)]);
  const [median, upper, lower] = shape.lines;
  const slope = (l) => (l.pts[1].y - l.pts[0].y) / (l.pts[1].x - l.pts[0].x);
  assert.equal(median.pts[0].x, 100);
  assert.equal(slope(median), -0.5); // trung điểm (200, giá 150)
  assert.equal(slope(upper), -0.5);
  assert.equal(slope(lower), -0.5);
  assert.deepEqual(upper.pts[0], pt(200, 200));
  assert.equal(shape.fills.length, 1);
  assert.equal(draw("pitchfork", [pt(100, 100), pt(200, 200)]).lines.length, 1); // đang vẽ dở
});

test("Vùng giá, khoảng ngày: khung giữa hai điểm, mũi tên dọc (giá) hoặc ngang (ngày), số đo ghi ở dưới", () => {
  const price = shapeOf({ tool: "pricerange", color: "#2962ff", width: 2 }, [pt(100, 100), pt(200, 150)], view, "+50 (+50.00%)");
  assert.equal(price.lines[2].arrow, true);
  assert.equal(price.lines[2].pts[0].x, price.lines[2].pts[1].x); // dọc
  assert.equal(price.texts[0].text, "+50 (+50.00%)");
  const date = shapeOf({ tool: "daterange", color: "#2962ff", width: 2 }, [pt(100, 100), pt(200, 150)], view, ["10 nến · 14 ngày"]);
  assert.equal(date.lines[2].pts[0].y, date.lines[2].pts[1].y); // ngang
  assert.equal(date.fills.length, 1);
});

test("Nhãn giá: bong bóng ghi giá, đuôi chỉ đúng điểm bấm; sát mép trên thì lật xuống dưới", () => {
  const shape = draw("pricelabel", [pt(100, 150)]);
  assert.equal(shape.texts[0].text, "150");
  assert.deepEqual(shape.fills[0].poly[0], { x: 100, y: view.y(150) });
  assert.ok(shape.area.y + shape.area.h < view.y(150)); // nằm trên điểm
  assert.ok(hitShape(shape, shape.area.x + 5, shape.area.y + 5, 1));
  const top = draw("pricelabel", [pt(100, 395)]); // y = 5: sát mép trên
  assert.ok(top.area.y > view.y(395));
});

test("Bút dạ quang: nét to, trong; bấm vào mép nét to vẫn trúng", () => {
  const pts = [pt(100, 100), pt(200, 100)];
  const shape = draw("highlighter", pts);
  assert.ok(shape.lines[0].w > 10 && shape.lines[0].alpha < 0.5);
  assert.equal(shape.handles.length, 0);
  assert.ok(hitShape(shape, 150, view.y(100) - 8, 2)); // cách tâm nét 8 px
  assert.equal(hitShape(draw("brush", pts), 150, view.y(100) - 8, 2), false);
  assert.equal(TOOLS.highlighter.color, "#ffd600");
});

test("Mẫu hình ABCD, XABCD: tên ở đúng điểm, đỉnh ghi phía trên, đáy phía dưới; tỉ lệ hai chân sóng theo giá", () => {
  const named = (shape) => Object.fromEntries(shape.texts.filter((t) => t.bold).map((t) => [t.text, t.side]));
  const ratios = (shape) => shape.texts.filter((t) => !t.bold).map((t) => t.text);
  // A 100 → B 200 → C 138.2 (hồi 0,618 sóng AB) → D 238.2 (CD dài 1,618 lần BC)
  const abcd = draw("abcd", [pt(100, 100), pt(200, 200), pt(300, 138.2), pt(400, 238.2)]);
  assert.deepEqual(named(abcd), { A: "below", B: "above", C: "below", D: "above" });
  assert.deepEqual(ratios(abcd), ["0.618", "1.618"]);
  // X 100 → A 300 → B 176.4 (hồi 0,618 XA) → C 250 (hồi 73,6 ÷ 123,6 = 0,595 AB) → D 142.8 (hồi 0,786 XA, CD = 107,2 ÷ 73,6 = 1,457 BC)
  const xabcd = draw("xabcd", [pt(100, 100), pt(200, 300), pt(300, 176.4), pt(400, 250), pt(500, 142.8)]);
  assert.deepEqual(Object.keys(named(xabcd)), ["X", "A", "B", "C", "D"]);
  assert.deepEqual(ratios(xabcd), ["0.618", "0.595", "1.457", "0.786"]);
  assert.equal(xabcd.fills.length, 2); // hai tam giác XAB, BCD
  // Đang vẽ dở (mới bấm A, B, chưa có C): chỉ đường AB và tên A, B; chưa có tỉ lệ.
  const half = draw("abcd", [pt(100, 100), pt(200, 200)]);
  assert.deepEqual([Object.keys(named(half)), ratios(half)], [["A", "B"], []]);
});

test("Vai – đầu – vai: đường viền cổ qua hai chân cổ, kéo từ điểm đầu tới điểm cuối; vai đầu ngược (đáy) thì tên ở dưới", () => {
  const prices = [100, 160, 120, 200, 130, 150, 90];
  const shape = draw("hs", prices.map((p, k) => pt(100 + k * 50, p)));
  const names = shape.texts.map((t) => [t.text, t.side]);
  assert.deepEqual(names, [["Vai trái", "above"], ["Đầu", "above"], ["Vai phải", "above"]]);
  const neck = shape.lines.find((l) => l.pts.length === 2);
  // Chân cổ (200, 120) và (300, 130): giá lên 0,1 mỗi px, ở x = 100 là 110, ở x = 400 là 140.
  assert.deepEqual(neck.pts.map((p) => [p.x, view.y(0) - p.y]), [[100, 110], [400, 140]]);
  assert.equal(shape.fills.length, 3);
  const inverse = draw("hs", prices.map((p, k) => pt(100 + k * 50, 300 - p)));
  assert.deepEqual(inverse.texts.map((t) => t.side), ["below", "below", "below"]);
});

test("Sóng Elliott: tên (1) tới (5) và (A) (B) (C) ở cuối từng sóng, chỗ bắt đầu không có tên", () => {
  const impulse = draw("elliott", [100, 150, 120, 220, 190, 250].map((p, k) => pt(100 + k * 50, p)));
  assert.deepEqual(impulse.texts.map((t) => `${t.text} ${t.side}`), ["(1) above", "(2) below", "(3) above", "(4) below", "(5) above"]);
  const fix = draw("elliottabc", [250, 180, 220, 150].map((p, k) => pt(100 + k * 50, p)));
  assert.deepEqual(fix.texts.map((t) => `${t.text} ${t.side}`), ["(A) below", "(B) above", "(C) below"]);
});

test("Sao chép rồi dán: bản dán đọc lại đúng như hình gốc (cùng ngày, giá, màu, chữ), hình hỏng thì không dán", () => {
  const original = { tool: "xabcd", points: [1, 2, 3, 4, 5].map((t) => ({ t: t * DAY, p: 100 + t })), color: "#ff9800", width: 3, res: "W" };
  const clip = JSON.parse(JSON.stringify(original));
  assert.deepEqual(readDrawings([clip]), [original]);
  const note = { tool: "text", points: [{ t: DAY, p: 50, f: 0.25 }], color: "#ffffff", width: 2, res: "D", text: "vùng mua" };
  assert.deepEqual(readDrawings([JSON.parse(JSON.stringify(note))]), [note]);
  assert.deepEqual(readDrawings([{ ...original, points: original.points.slice(0, 4) }]), []);
});

test("Đường kéo dài và tia ngang: chạm hai mép, tia ngang chỉ sang phải", () => {
  const ext = draw("extended", [pt(300, 100), pt(400, 150)]).lines[0].pts;
  assert.deepEqual(ext, [{ x: 0, y: 450 }, { x: 800, y: 50 }]); // đi qua cả hai điểm, kéo tới mép trái và mép phải
  const ray = draw("hray", [pt(300, 100)]);
  assert.deepEqual(ray.lines[0].pts.map((q) => q.x), [300, 800]);
  assert.equal(hitShape(ray, 200, view.y(100), 2), false); // bên trái điểm gốc không có tia
  assert.equal(hitShape(ray, 600, view.y(100), 2), true);
});

test("Kênh song song: cạnh thứ hai cách cạnh đầu đúng bằng chỗ bấm thứ ba, đường giữa nằm chính giữa", () => {
  assert.equal(offsetFromLine({ x: 0, y: 100 }, { x: 100, y: 0 }, { x: 50, y: 90 }), 40);
  const shape = draw("channel", [pt(100, 100), pt(300, 200), pt(200, 100)]); // cạnh đầu: giá 150 ở x 200 → cạnh kia thấp hơn 50
  const [, second, mid] = shape.lines;
  assert.deepEqual(second.pts.map((q) => 400 - q.y), [50, 150]);
  assert.deepEqual(mid.pts.map((q) => 400 - q.y), [75, 175]);
  assert.equal(overShape(shape, 200, view.y(140), 1), true); // trong lòng kênh (giữa cạnh đầu và đường giữa): đang trên hình (để hiện số)
  assert.equal(hitShape(shape, 200, view.y(140), 1), false); // nhưng không bắt chuột, biểu đồ vẫn kéo được
  assert.equal(draw("channel", [pt(100, 100), pt(300, 200)]).lines.length, 1); // đang vẽ dở: mới có cạnh đầu
});

test("Fibonacci mở rộng: mức 0 ở điểm hồi, 1 cách điểm hồi đúng một con sóng, 1.618 là mục tiêu xa hơn", () => {
  const texts = draw("fibext", [pt(100, 100), pt(200, 200), pt(300, 150)]).texts.map((t) => t.text);
  assert.equal(texts[0], "0 (150)");
  assert.ok(texts.includes("1 (250)") && texts.includes("1.618 (311.8)"), texts.join(", "));
  const down = draw("fibext", [pt(100, 300), pt(200, 200), pt(300, 250)]).texts.map((t) => t.text); // sóng giảm: mục tiêu ở dưới
  assert.ok(down.includes("1 (150)"));
});

test("Fibonacci vùng thời gian: đường dọc ở 0, 1, 2, 3, 5, 8… đơn vị, phần ra ngoài khung thì bỏ", () => {
  const shape = draw("fibtime", [pt(100, 100), pt(150, 100)]);
  const xs = shape.lines.slice(1).map((l) => l.pts[0].x);
  assert.deepEqual(xs, [100, 150, 200, 250, 350, 500, 750]); // 13 đơn vị = 750; 21 đơn vị = 1150 ra ngoài khung
  assert.deepEqual(shape.texts.map((t) => t.text), ["0", "1", "2", "3", "5", "8", "13"]);
  assert.equal(draw("fibtime", [pt(100, 100), pt(100, 120)]).lines.length, 1); // hai điểm cùng nến: chưa có đơn vị
});

test("Elip, tam giác: bấm trúng viền, ruột thì không; mũi tên có đầu nhọn", () => {
  const ring = draw("ellipse", [pt(100, 100), pt(300, 300)]);
  assert.equal(hitShape(ring, 300, view.y(200), 2), true); // điểm phải của elip
  assert.equal(hitShape(ring, 200, view.y(200), 2), false); // tâm
  assert.equal(overShape(ring, 200, view.y(200), 2), true);
  assert.equal(overShape(ring, 110, view.y(110), 2), false); // góc khung bao nằm ngoài elip
  const tri = draw("triangle", [pt(100, 100), pt(300, 100), pt(200, 300)]);
  assert.equal(tri.lines[0].pts.length, 4); // khép kín
  assert.ok(insidePolygon(tri.fills[0].poly, 200, view.y(150)));
  assert.ok(!insidePolygon(tri.fills[0].poly, 110, view.y(290)));
  assert.equal(draw("arrow", [pt(100, 100), pt(200, 200)]).lines[0].arrow, true);
});

test("Bản lưu của công cụ mới: đủ số điểm thì đọc được, thiếu thì bỏ", () => {
  const p = (t) => ({ t, p: 10 });
  const base = { color: "#ff0000", width: 2, res: "D" };
  const ok = [
    { tool: "channel", points: [p(1), p(2), p(3)] }, { tool: "fibext", points: [p(1), p(2), p(3)] }, { tool: "triangle", points: [p(1), p(2), p(3)] },
    { tool: "hray", points: [p(1)] }, { tool: "extended", points: [p(1), p(2)] }, { tool: "fibtime", points: [p(1), p(2)] },
    { tool: "arrow", points: [p(1), p(2)] }, { tool: "ellipse", points: [p(1), p(2)] },
    { tool: "abcd", points: [p(1), p(2), p(3), p(4)] }, { tool: "xabcd", points: [p(1), p(2), p(3), p(4), p(5)] },
    { tool: "hs", points: [1, 2, 3, 4, 5, 6, 7].map(p) }, { tool: "elliott", points: [1, 2, 3, 4, 5, 6].map(p) },
    { tool: "elliottabc", points: [p(1), p(2), p(3), p(4)] },
    { tool: "long", points: [p(1), p(2), { t: 2, p: 20 }] }, { tool: "short", points: [p(1), p(2), { t: 2, p: 5 }] },
    { tool: "pricerange", points: [p(1), p(2)] }, { tool: "daterange", points: [p(1), p(2)] }, { tool: "pricelabel", points: [p(1)] },
    { tool: "regression", points: [p(1), p(2)] }, { tool: "fibfan", points: [p(1), p(2)] }, { tool: "gannfan", points: [p(1), p(2)] },
    { tool: "pitchfork", points: [p(1), p(2), p(3)] }, { tool: "highlighter", points: [{ t: 1, p: 10, f: 0.5 }, p(2)] },
  ].map((d) => ({ ...d, ...base }));
  assert.deepEqual(readDrawings(ok), ok);
  assert.deepEqual(readDrawings([{ ...base, tool: "channel", points: [p(1), p(2)] }, { ...base, tool: "hray", points: [p(1), p(2)] }, { ...base, tool: "hs", points: [p(1), p(2), p(3)] }]), []);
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
  assert.equal(readPrefs(null, true).magnetMode, "weak"); // bản lưu cũ chưa có chế độ nam châm: hít nhẹ
  assert.equal(readPrefs({ magnetMode: "strong" }, true).magnetMode, "strong");
  assert.equal(readPrefs({ magnetMode: "x" }, true).magnetMode, "weak");
});

test("Mỗi mục nhớ công cụ dùng gần nhất; chưa chọn hoặc bản lưu sai thì là công cụ đầu mục", () => {
  const fresh = readPrefs(null, true).recent;
  assert.deepEqual(fresh, { lines: "trend", fib: "fib", patterns: "wave", measure: "long", shapes: "brush", notes: "text" });
  const saved = readPrefs({ recent: { lines: "pitchfork", fib: "trend", notes: "toString" } }, true).recent;
  assert.equal(saved.lines, "pitchfork");
  assert.equal(saved.fib, "fib"); // đường xu hướng không thuộc mục Fibonacci
  assert.equal(saved.notes, "text");
});

test("Kiểu nét: bản lưu cũ là nét liền, nét đứt / chấm đọc lại đúng, giá trị lạ thì bỏ", () => {
  const line = { tool: "trend", points: [{ t: 1, p: 2 }, { t: 3, p: 4 }], color: "#ff0000", width: 2, res: "D" };
  assert.equal("style" in readDrawings([line])[0], false);
  assert.equal(readDrawings([{ ...line, style: "dashed" }])[0].style, "dashed");
  assert.equal("style" in readDrawings([{ ...line, style: "solid" }])[0], false);
  assert.equal("style" in readDrawings([{ ...line, style: "toString" }])[0], false);
});

test("Mỗi công cụ nhớ màu, độ dày, kiểu nét riêng; bản lưu sai thì bỏ riêng công cụ đó", () => {
  const good = { color: "#ff0000", width: 3, style: "dotted" };
  const { looks } = readPrefs({ looks: { trend: good, hline: { ...good, style: "x" }, vline: { color: "red", width: 2 }, lạ: good } }, true);
  assert.deepEqual(looks, { trend: good, hline: { ...good, style: "solid" } });
  assert.deepEqual(readPrefs(null, true).looks, {});
});

test("Màu nền biểu đồ: màu mẫu giữ nguyên, màu làm chữ khó đọc thì pha về mức đọc được", () => {
  const { PRESETS, readable, paint, clean, luminance } = Background;
  for (const [side, list] of Object.entries(PRESETS)) for (const [hex, name] of list) assert.equal(readable(hex, side === "light"), hex, name);
  assert.ok(luminance(readable("#ffee00", false)) <= 0.06);
  assert.ok(luminance(readable("#102030", true)) >= 0.75);
  const base = { background: "#101010", label: "#101010", grid: "#202020", border: "#303030", text: "#eeeeee", legend: "rgba(1, 2, 3, 0.8)" };
  assert.equal(paint(base, null, false, true), base); // chưa chọn gì: đúng màu giao diện
  const off = paint(base, null, false, false);
  assert.deepEqual([off.grid, off.background, off.border], ["#101010", "#101010", "#303030"]); // tắt lưới: trùng nền
  const night = paint(base, "#0b1a2b", false, true);
  assert.equal(night.background, "#0b1a2b");
  for (const key of ["background", "label", "grid", "border", "text"]) assert.match(night[key], /^#[0-9a-f]{6}$/); // Lightweight Charts đọc thẳng
  assert.deepEqual(clean({ dark: "red", light: "#FFFFFF", grid: 0 }), { dark: null, light: "#ffffff", grid: true });
});
