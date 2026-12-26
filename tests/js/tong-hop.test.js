/* Test chỉ báo Tổng hợp hướng giá (indicators/tong-hop.js) và ô nhỏ trên biểu đồ (cardHtml). Chạy: node --test "tests/js/*.test.js" */

const test = require("node:test");
const assert = require("node:assert/strict");

const JS = "../../app/static/js/";
require(JS + "indicators/core.js");
for (const name of ["ichimoku", "ichimoku-forecast", "ma", "rsi", "macd", "aroon", "dmi", "rvgi", "supertrend", "bollinger", "correlation", "mfi", "vortex", "psy", "ulcer", "bachtuoc"]) {
  require(JS + `indicators/${name}.js`);
}
const TongHop = require(JS + "indicators/tong-hop.js");
globalThis.esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const { cardHtml } = require(JS + "chart-indicators.js");
const { Indicators } = globalThis;
const def = Indicators.get("tong-hop");

/* Nến giả lập giá đồng chẵn, cố định theo seed. */
function fakeCandles(n, seed = 11, drift = 0) {
  let s = seed;
  const rnd = () => ((s = (s * 16807) % 2147483647) / 2147483647);
  const out = [];
  let price = 30000;
  for (let i = 0; i < n; i++) {
    const open = price;
    price = Math.max(1000, Math.round(price * (1 + (rnd() - 0.5) * 0.05 + drift)));
    const high = Math.max(open, price) + Math.round(rnd() * 400);
    const low = Math.min(open, price) - Math.round(rnd() * 400);
    out.push({ time: 1500000000 + i * 86400, open, high, low, close: price, volume: Math.round(1e6 * (0.5 + rnd())) });
  }
  return out;
}

const blankVotes = { w: [0, 0, 0, 0, 0, 0, 0], fibDir: 0, fibR: null, struct: 0, lq1: 0, lq2: 0, lq3: 0, lq5: 0, g: [0, 0, 0, 0, 0, 0], cmf: 0, updown: 1 };

test("gộp phiếu: Ichimoku tính gấp đôi, hòa thì theo Ichimoku", () => {
  const two = { ...blankVotes, struct: -1, cmf: -0.2, updown: 0.5 }; // PA giảm, dòng tiền giảm
  assert.deepEqual([TongHop.combo(two, 1).total, TongHop.combo(two, 1).dir], [0, 1]); // 2 × 1 − 1 − 1 = 0 → theo Ichimoku
  const three = { ...two, g: [-1, -1, -1, -1, 0, 0] }; // thêm nhóm chỉ báo giảm
  assert.deepEqual([TongHop.combo(three, 1).total, TongHop.combo(three, 1).dir], [-1, -1]);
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

test("Tổng hợp: vùng vận động, đường giữa vùng, mũi tên tới vùng đích phía hướng gộp", () => {
  const candles = fakeCandles(420);
  const vni = fakeCandles(420, 5).map((c) => c.close / 30);
  const p = Indicators.defaults(def, {});
  const out = def.compute(candles, p, { res: "D", closes: () => vni });
  const last = candles.length - 1;
  const band = out.zone.bands[0].points;
  assert.equal(band.length, p.ahead + 1);
  assert.deepEqual([band[0].i, band.at(-1).i], [last, last + p.ahead]);
  const path = out.path.lines[0].points;
  path.forEach((pt, h) => assert.ok(Math.abs(pt.price - (band[h].from + band[h].to) / 2) < 1e-6));
  const { votes, target, range } = out.info;
  assert.ok(votes.dir !== 0 && out.lean);
  const tip = out.lean.lines[0].points.at(-1);
  assert.equal(tip.price, target);
  assert.ok(tip.i <= last + p.ahead);
  assert.equal(out.lean.lines[0].alt, votes.dir < 0); // mũi tên giảm dùng màu thứ hai
  assert.ok(range.from <= range.mid && range.mid <= range.to);
});

test("ô nhỏ: ngắn, ghi điều kiện theo dõi chứ không ra lệnh mua bán, có số đo trên quá khứ", () => {
  const candles = fakeCandles(420, 23);
  const p = Indicators.defaults(def, {});
  const out = def.compute(candles, p, { res: "D", closes: () => null });
  const card = def.card(out, p);
  assert.match(card.title, /^[▲▼–] Tổng hợp 10 phiên: (nghiêng tăng|nghiêng giảm|chưa nghiêng bên nào)/);
  assert.ok(card.lines.length <= 6);
  assert.match(card.lines[0], /^Vùng vận động: [\d.]+ – [\d.]+, giữa [\d.]+$/); // giá đồng: số nguyên, dấu chấm ngăn nghìn
  assert.match(card.lines.at(-1), /^Theo dõi: /);
  if (out.info.votes.dir) assert.match(card.lines.at(-1), /thì sai$/);
  assert.match(card.foot, /đúng chiều ~50\/100.*Chỉ tham khảo/);
  const all = [card.title, ...card.lines, card.foot].join(" ").toLowerCase();
  assert.ok(!/\b(mua|bán|khuyến nghị)\b/.test(all), all);
  // Chú thích (cũng là phần gửi trợ lý AI) có hướng, phiếu, vùng vận động, mức sai và số đo.
  const labels = def.legend(out, p).map((r) => r.label);
  for (const want of ["Hướng gộp 10 phiên", "Phiếu", "Vùng vận động (80% kịch bản)", "Ý chính", "Đo trên quá khứ"]) assert.ok(labels.includes(want), want);
});

test("ô nhỏ: thiếu nến thì báo, khung khác Ngày thì ghi chưa đo", () => {
  const p = Indicators.defaults(def, {});
  const short = def.compute(fakeCandles(200), p, { res: "D" });
  assert.match(def.card(short, p).lines[0], /chưa đủ nến/);
  const hourly = def.compute(fakeCandles(420, 31), p, { res: "60", closes: () => null });
  assert.match(def.card(hourly, p).foot, /^Khung này chưa đo/);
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
