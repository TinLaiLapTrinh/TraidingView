/* Test phần Tổng hợp của Ichimoku dự phóng (indicators/tong-hop.js) và ô nhỏ trên biểu đồ (cardHtml). Chạy: node --test "tests/js/*.test.js" */

const test = require("node:test");
const assert = require("node:assert/strict");

const JS = "../../app/static/js/";
require(JS + "indicators/core.js");
const TongHop = require(JS + "indicators/tong-hop.js");
for (const name of ["ichimoku", "ichimoku-forecast", "ma", "rsi", "macd", "aroon", "dmi", "rvgi", "supertrend", "bollinger", "correlation", "mfi", "vortex", "psy", "ulcer", "bachtuoc"]) {
  require(JS + `indicators/${name}.js`);
}
globalThis.esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const { cardHtml } = require(JS + "chart-indicators.js");
const { Indicators } = globalThis;
const def = Indicators.get("ichimoku-forecast");

/* Nến giả lập giá đồng chẵn, cố định theo seed. */
function fakeCandles(n, seed = 11) {
  let s = seed;
  const rnd = () => ((s = (s * 16807) % 2147483647) / 2147483647);
  const out = [];
  let price = 30000;
  for (let i = 0; i < n; i++) {
    const open = price;
    price = Math.max(1000, Math.round(price * (1 + (rnd() - 0.5) * 0.05)));
    const high = Math.max(open, price) + Math.round(rnd() * 400);
    const low = Math.min(open, price) - Math.round(rnd() * 400);
    out.push({ time: 1500000000 + i * 86400, open, high, low, close: price, volume: Math.round(1e6 * (0.5 + rnd())) });
  }
  return out;
}

/* Dự phóng như trên biểu đồ: có ctx.closes (VNINDEX) thì mới tính phần Tổng hợp. */
const onChart = (candles, params = {}, res = "D", vni = null) => {
  const p = Indicators.defaults(def, params);
  return { p, out: def.compute(candles, p, { res, timing: true, closes: () => vni }) };
};

const blankVotes = { w: [0, 0, 0, 0, 0, 0, 0], fibDir: 0, fibR: null, struct: 0, lq1: 0, lq2: 0, lq3: 0, lq5: 0, g: [0, 0, 0, 0, 0, 0], cmf: 0, updown: 1 };

test("gộp phiếu: mỗi phương pháp 1 phiếu kể cả Ichimoku, hòa thì chưa nghiêng", () => {
  const one = { ...blankVotes, struct: -1 }; // PA giảm
  assert.deepEqual([TongHop.combo(one, 1).total, TongHop.combo(one, 1).dir], [0, 0]); // Ichimoku tăng 1 − PA 1 = 0: không thắng khi hòa
  const two = { ...one, cmf: -0.2, updown: 0.5 }; // thêm dòng tiền giảm
  assert.deepEqual([TongHop.combo(two, 1).total, TongHop.combo(two, 1).dir], [-1, -1]); // 1 − 1 − 1: Ichimoku không gấp đôi
  const all = { ...blankVotes, w: [1, 1, 1, 1, 0, 0, 0], lq3: 1, fibDir: 1, fibR: 0.5, g: [1, 1, 1, 0, 0, 0], cmf: 0.2, updown: 2 };
  assert.equal(TongHop.combo(all, 1).total, 6); // thang −6 tới +6
  assert.equal(TongHop.combo(blankVotes, 0).dir, 0); // không phiếu nào: chưa nghiêng
});

test("gộp phiếu: Wyckoff cần tổng 7 dấu hiệu từ ±4, PA ưu tiên thiết lập trước cấu trúc", () => {
  assert.equal(TongHop.combo({ ...blankVotes, w: [1, 1, 1, 0, 0, 0, 0] }, 0).wyckoff, 0);
  assert.equal(TongHop.combo({ ...blankVotes, w: [1, 1, 1, 1, 0, 0, 0] }, 0).wyckoff, 1);
  assert.equal(TongHop.combo({ ...blankVotes, struct: -1, lq3: 1 }, 0).pa, 1); // LQ-3 tăng thắng cấu trúc giảm
  // Fibonacci: thoái lui 38,2–78,6% theo chiều sóng; lùi quá 100% là ngược chiều.
  assert.equal(TongHop.combo({ ...blankVotes, fibDir: 1, fibR: 0.5 }, 0).fib, 1);
  assert.equal(TongHop.combo({ ...blankVotes, fibDir: 1, fibR: 1.2 }, 0).fib, -1);
  assert.equal(TongHop.combo({ ...blankVotes, fibDir: 1, fibR: 0.2 }, 0).fib, 0);
});

test("xu hướng VNINDEX bỏ qua phiên thiếu số thay vì coi là 0", () => {
  const vni = Array.from({ length: 80 }, (_, i) => 1000 + i * 5);
  vni[70] = null; // phiên mã có mà VNINDEX thiếu
  const trend = TongHop.marketTrend(vni, vni.length);
  assert.equal(trend[79], 1);
  assert.equal(trend[70], 0);
  assert.equal(trend[71], 1); // MA50 không bị kéo tụt vì ô trống
  assert.deepEqual(TongHop.marketTrend(null, 3), [0, 0, 0]);
});

test("Dự phóng giá: mũi tên Tổng hợp và đường giữa vùng đã gộp vào mũi tên giá trắng; ô Tổng hợp theo mũi tên chính", () => {
  const candles = fakeCandles(420);
  const { p, out } = onChart(candles, {}, "D", fakeCandles(420, 5).map((c) => c.close / 30));
  const band = out.priceRange.bands[0].points;
  assert.equal(band.length, p.ahead + 1);
  assert.deepEqual([out.priceMid, out.lean], [undefined, undefined]); // không còn phần vẽ riêng
  const { votes, range, dest } = out.info.outlook;
  assert.equal(dest, out.info.dest[0]);
  assert.equal(out.pricePath.lines[0].points.at(-1).price, dest.price);
  assert.ok(range.from <= dest.price && dest.price <= range.to); // mũi tên chính không ra khỏi vùng vận động
  assert.ok(range.from <= range.mid && range.mid <= range.to);
  assert.equal(votes.ichimoku, [...out.info.ahead.scene.aims].sort((a, b) => b.chance - a.chance)[0].way); // phiếu Ichimoku = kịch bản chính
});

test("ngoài biểu đồ (dự phóng cũ, test, backtest không có ctx.closes) thì không tính phần Tổng hợp", () => {
  const p = Indicators.defaults(def, {});
  const out = def.compute(fakeCandles(420), p, { res: "D", timing: true });
  assert.deepEqual([out.info.outlook, def.card(out, p)], [null, null]);
  assert.ok(out.priceRange && out.pricePath); // vùng vận động và mũi tên giá vẫn là của dự phóng
});

test("ô nhỏ: ngắn, ghi điều kiện theo dõi chứ không ra lệnh mua bán, có số đo trên quá khứ và dòng gửi trợ lý", () => {
  const { p, out } = onChart(fakeCandles(420, 23));
  const card = def.card(out, p);
  assert.match(card.title, /^[▲▼–] Tổng hợp 10 phiên: (nghiêng tăng|nghiêng giảm|chưa nghiêng bên nào)/);
  assert.ok(card.lines.length <= 6);
  // Chưa có đường Dự đoán AI (ngoài biểu đồ thật): ghi vùng vận động; mũi tên giá không còn vẽ nên không còn dòng (28/12/2026)
  assert.match(card.lines[0], /^Vùng vận động: [\d.]+ – [\d.]+, giữa [\d.]+$/); // giá đồng: số nguyên, dấu chấm ngăn nghìn
  assert.match(card.lines.at(-1), /^Theo dõi: giá trong [\d.]+ – [\d.]+; ra khỏi vùng mới rõ hướng$/);
  assert.match(card.foot, /đúng chiều ~50\/100.*Chỉ tham khảo/);
  const all = [card.title, ...card.lines, card.foot].join(" ").toLowerCase();
  assert.ok(!/\b(mua|bán|khuyến nghị)\b/.test(all), all);
  const labels = card.rows.map((r) => r.label);
  for (const want of ["Hướng gộp 10 phiên", "Phiếu", "Vùng vận động (80% kịch bản)", "Ý chính", "Đo trên quá khứ"]) assert.ok(labels.includes(want), want);
  assert.ok(!labels.some((l) => l.startsWith("Mũi tên")), labels.join(" | "));
  // Mỗi phương pháp 1 phiếu: không còn dấu ×2 của Ichimoku, thang −6 tới +6.
  assert.ok(card.lines.some((l) => /^Ichimoku [▲▼–] · Wyckoff [▲▼–] · PA /.test(l)), card.lines.join(" | "));
  assert.ok(!all.includes("×2") && !card.rows.some((r) => r.text.includes("×2")));
  assert.match(card.rows.find((r) => r.label === "Hướng gộp 10 phiên").text, /trên thang −6 tới \+6 \(mỗi phương pháp 1 phiếu\)$/);
});

test("ô nhỏ: có đường Dự đoán AI thì ghi giá đường tím và dải tím thay cho vùng vận động; dòng gửi trợ lý có các nhịp", () => {
  const candles = fakeCandles(420, 23);
  const at = candles.length - 1;
  const path = Array.from({ length: 26 }, (_, k) => Math.round(candles[at].close * 1000) + 100 * (k + 1));
  const ai = {
    day: "2026-12-26", time: candles[at].time, close: Math.round(candles[at].close * 1000), atr: 800, digits: 0, trend: 1, sigma_k: 0.67, path,
    band: path.map((v) => [v - 1500, v + 1500]),
    legs: [{ act: "tới", way: 1, from: 0, to: 12, price: path[11], aim: "", why: [], text: "Nhịp 1: lên tới vùng, chậm dần khi tới gần: 30.000 sau khoảng 12 phiên." }],
  };
  // Giá đồng như trên biểu đồ thật để ô nhỏ in số nguyên có dấu chấm ngăn nghìn
  const real = candles.map((c) => ({ ...c, open: c.open * 1000, high: c.high * 1000, low: c.low * 1000, close: c.close * 1000 }));
  real[at].close = ai.close;
  const p = Indicators.defaults(def, {});
  const out = def.compute(real, p, { res: "D", timing: true, closes: () => null, ai: () => ai });
  const card = def.card(out, p);
  assert.match(card.lines[0], /^Dự đoán AI: phiên 10 quanh [\d.]+ \(\+[\d,]+%\), dải tím [\d.]+ – [\d.]+$/);
  assert.ok(!card.lines.some((l) => l.startsWith("Vùng vận động")), card.lines.join(" | ")); // vùng vận động không còn vẽ
  assert.equal(card.lines.at(-1), "Theo dõi: dải tím chỉ chứa giá khoảng 38/100 lần; giá đi xa hẳn khỏi dải là đường AI đã sai");
  assert.match(card.foot, /đường AI lệch 4,82% \(đứng yên 4,15%\)\. Chỉ tham khảo\.$/);
  const row = card.rows.find((r) => r.label === "Dự đoán AI (đường tím, phiên 10)");
  assert.match(row.text, /^[\d.]+ \(\+[\d,]+%\), dải ±0,67σ [\d.]+ – [\d.]+\. Nhịp 1: lên tới vùng.*đoán giá đứng yên 4,15%$/);
});

test("ô nhỏ: theo tầm dự phóng; thiếu nến thì không có; khung khác Ngày hoặc tầm 26 thì ghi chưa đo", () => {
  const p20 = onChart(fakeCandles(420, 7), { ahead: 20 });
  assert.match(def.card(p20.out, p20.p).title, /Tổng hợp 20 phiên/);
  const short = onChart(fakeCandles(TongHop.MIN_BARS - 1, 7));
  assert.equal(def.card(short.out, short.p), null);
  const hourly = onChart(fakeCandles(420, 31), {}, "60");
  assert.match(def.card(hourly.out, hourly.p).foot, /^Khung này chưa đo/);
  const far = onChart(fakeCandles(420, 31), { ahead: 26 });
  assert.match(def.card(far.out, far.p).foot, /^Tầm 26 phiên chưa đo/);
});

test("cardHtml: thoát HTML, thu gọn thì chỉ còn tiêu đề", () => {
  const info = { tone: -1, title: "▼ <b>x</b>", lines: ["a & b"], foot: "chú" };
  const open = cardHtml(info, false);
  assert.match(open, /ind-card-head down/);
  assert.match(open, /&lt;b&gt;x&lt;\/b&gt;/);
  assert.match(open, /<li>a &amp; b<\/li>/);
  assert.match(open, /aria-expanded="true"/);
  const folded = cardHtml(info, true);
  assert.ok(!folded.includes("<li>") && !folded.includes("chú"));
  assert.match(folded, /aria-expanded="false"/);
});
