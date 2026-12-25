/* Test học máy dự phóng (indicators/hoc-may.js), bộ huấn luyện (hoc_may/lib.js) và dòng "Học máy" trên ô Tổng hợp.
 * Chạy: node --test "tests/js/*.test.js" */

const test = require("node:test");
const assert = require("node:assert/strict");

const JS = "../../app/static/js/";
require(JS + "indicators/core.js");
const TongHop = require(JS + "indicators/tong-hop.js");
for (const name of ["ichimoku", "ichimoku-forecast", "ma", "rsi", "macd", "aroon", "dmi", "rvgi", "supertrend", "bollinger", "correlation", "mfi", "vortex", "psy", "ulcer", "bachtuoc"]) {
  require(JS + `indicators/${name}.js`);
}
const HocMay = require(JS + "indicators/hoc-may.js");
const lib = require("../../hoc_may/lib.js");
globalThis.esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const { cardHtml } = require(JS + "chart-indicators.js");
const { Indicators } = globalThis;
const def = Indicators.get("ichimoku-forecast");

/* Nến giả lập giá đồng chẵn, cố định theo seed; khối lượng đủ để qua ngưỡng 5 tỷ đồng/phiên. */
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
const fakeVni = (n) => Array.from({ length: n }, (_, i) => 1000 + 50 * Math.sin(i / 30) + i * 0.2);

const F = HocMay.FEATURES.length;
const measured = {
  devYears: "2018–2024", checkYears: "2025–2026",
  all: { dev: { pct: 52.1 }, check: { pct: 50.9 } }, strong: { dev: { pct: 58.1 }, check: { pct: 60.6 } },
};
/* Mô hình nhỏ: một cây theo cột rsi (≤ ô 1 → giảm mạnh, còn lại tăng mạnh), không có logistic. */
function tinyModel(edge = 0.1) {
  const rsi = HocMay.FEATURES.indexOf("rsi");
  const cuts = HocMay.FEATURES.map(() => []);
  cuts[rsi] = [50];
  return { h: 10, features: HocMay.FEATURES, trainedTo: "2026-12-10", tier: { edge, share: 0.05 }, measured, gbm: { base: 0, lr: 1, cuts, trees: [[rsi, 1, 1, -2, 2]] } };
}

test("cây gọn: ô 0 là thiếu số, ngưỡng so như lúc học; mô hình khác cột thì không đoán", () => {
  assert.equal(HocMay.binOf(null, [1, 2]), 0);
  assert.deepEqual([0.5, 1, 1.5, 2, 9].map((v) => HocMay.binOf(v, [1, 2])), [1, 1, 2, 2, 3]);
  const m = tinyModel();
  const x = new Array(F).fill(0);
  x[HocMay.FEATURES.indexOf("rsi")] = 40;
  assert.ok(Math.abs(HocMay.probability(m, x) - 1 / (1 + Math.exp(2))) < 1e-12);
  x[HocMay.FEATURES.indexOf("rsi")] = 60;
  assert.ok(HocMay.probability(m, x) > 0.85);
  x[HocMay.FEATURES.indexOf("rsi")] = null; // thiếu số đi nhánh trái
  assert.ok(HocMay.probability(m, x) < 0.15);
  assert.equal(HocMay.probability({ ...m, features: ["khác"] }, x), null);
});

test("trình duyệt đọc mô hình của bộ huấn luyện ra đúng xác suất lúc học (cây tăng cường + logistic)", () => {
  let s = 7;
  const rnd = () => ((s = (s * 16807) % 2147483647) / 2147483647);
  const N = 3000;
  const X = new Float64Array(N * F);
  const Y = [];
  for (let i = 0; i < N; i++) {
    for (let f = 0; f < F; f++) X[i * F + f] = rnd() < 0.05 ? NaN : Math.round((rnd() * 4 - 2) * 1e4) / 1e4;
    Y.push(X[i * F + 3] + 0.5 * (rnd() - 0.5) > 0 ? 1 : 0);
  }
  const M = { X, N, F };
  const idx = Array.from({ length: N }, (_, i) => i);
  const g = lib.fitGbm(M, Y, idx, { rounds: 20, minH: 20 });
  const l = lib.fitLogit(M, Y, idx, 1);
  const model = { features: HocMay.FEATURES, gbm: g.model, logit: l.model };
  for (let i = 0; i < 200; i++) {
    const x = Array.from(X.subarray(i * F, (i + 1) * F), (v) => (Number.isNaN(v) ? null : v));
    assert.ok(Math.abs(HocMay.probability(model, x) - (g.predict(i) + l.predict(i)) / 2) < 1e-12, `dòng ${i}`);
  }
  // Mô hình học được tín hiệu thật của cột 3
  const ps = idx.map((i) => (g.predict(i) + l.predict(i)) / 2);
  assert.ok(lib.auc(ps, Y) > 0.8);
});

test("bảng đặc trưng: đủ cột, cách trình duyệt (600 nến cuối) cho cùng số với cách bộ huấn luyện (cả chuỗi)", () => {
  const c = fakeCandles(900);
  const vni = fakeVni(900);
  const t = 899;
  const fc = HocMay.forecastAt(c, t);
  const full = HocMay.features(c, HocMay.prepare(c, vni), t, fc);
  const recent = c.slice(300);
  const tail = HocMay.features(recent, HocMay.prepare(recent, vni.slice(300)), recent.length - 1, fc);
  assert.equal(full.length, F);
  assert.deepEqual(tail, full);
  assert.ok(full.every((v) => v === null || Number.isFinite(v)));
  assert.equal(HocMay.features(c, HocMay.prepare(c, vni), 100, fc), null); // chưa đủ nến
});

test("dự đoán nến cuối: cần mô hình và đủ nến; tin cao theo ngưỡng của mô hình; mốc ±1 ATR", () => {
  const c = fakeCandles(700);
  const vni = fakeVni(700);
  assert.equal(HocMay.predictLast(c, vni, null), null);
  assert.equal(HocMay.predictLast(c.slice(0, 200), vni, tinyModel()), null);
  const r = HocMay.predictLast(c, vni, tinyModel(0.1));
  assert.ok(r.strong);
  assert.equal(r.price, c[699].close);
  assert.ok(Math.abs(r.up - r.price - r.atr) < 1e-9 && Math.abs(r.price - r.down - r.atr) < 1e-9);
  assert.equal(HocMay.predictLast(c, vni, tinyModel(0.49)).strong, false);
});

test("ô Tổng hợp: học máy tin cao lên dòng đầu, có số đo; chưa đủ tự tin thì ghi rõ; không ra lệnh mua bán", () => {
  const c = fakeCandles(700);
  const vni = fakeVni(700);
  const run = (model, res = "D") => {
    globalThis.HocMayModel = model;
    const p = Indicators.defaults(def, {});
    const out = def.compute(c, p, { res, timing: true, closes: () => vni });
    return { info: out.info.outlook, card: def.card(out, p) };
  };
  try {
    const strong = run(tinyModel(0.1));
    assert.match(strong.card.lines[0], /Học máy 10 phiên, tin cao: nghiêng chạm .+ trước .+ \(đo được đúng 58–61\/100\)/);
    const row = strong.card.rows.find((r) => r.label.startsWith("Học máy"));
    assert.match(row.text, /tin cao: .*xác suất mô hình \d+%; nhóm tin cao đo ngoài mẫu đúng 58.1\/100 \(2018–2024\) và 60.6\/100 \(2025–2026\)/);
    assert.equal(strong.card.ask, "Hỏi AI");
    const weak = run(tinyModel(0.49));
    assert.ok(!weak.card.lines[0].startsWith("Học máy"));
    assert.match(weak.card.lines.at(-1), /chưa đủ tự tin, không nghiêng bên nào \(phiên kiểu này chỉ đúng ~52\/100\)/);
    assert.match(run(tinyModel(), "60").card.lines.at(-1), /Học máy: chỉ tính ở khung Ngày/);
    const all = [...strong.card.lines, ...weak.card.lines, ...strong.card.rows.map((r) => r.text)].join(" ");
    assert.ok(!/\b(mua|bán|khuyến nghị)\b/.test(all), all);
    // Không có mô hình: ô như cũ, không có dòng học máy
    const none = run(undefined);
    assert.ok(!none.card.lines.some((l) => l.includes("Học máy")));
    assert.equal(none.info.ml, null);
  } finally {
    delete globalThis.HocMayModel;
  }
});

test("học máy bỏ qua mã kém thanh khoản, chỉ số / mã nước ngoài (giá lẻ); thiếu VNINDEX thì nói đúng lý do", () => {
  globalThis.HocMayModel = tinyModel();
  try {
    const c = fakeCandles(700);
    const vni = fakeVni(700);
    const thin = c.map((x) => ({ ...x, volume: 1000 }));
    assert.match(TongHop.learned(thin, vni, "D", 0).skip, /dưới 5 tỷ đồng/);
    assert.match(TongHop.learned(c, vni, "D", 2).skip, /cổ phiếu Việt Nam/);
    assert.match(TongHop.learned(c, new Array(700).fill(null), "D", 0).skip, /chưa có dữ liệu VNINDEX/);
    assert.match(TongHop.learned(c, null, "D", 0).skip, /chưa có dữ liệu VNINDEX/);
    assert.ok(TongHop.learned(c, vni, "D", 0).p > 0);
    // Nến cuối là phiên hôm nay: trước 15:00 giờ Việt Nam thì còn đổi theo giá, sau đó coi như đã đóng
    const day = Math.floor(c[699].time / 86400) * 86400; // 00:00 UTC của ngày giao dịch = 07:00 giờ Việt Nam
    assert.equal(TongHop.learned(c, vni, "D", 0, (day + 3 * 3600) * 1000).live, true); // 10:00 giờ Việt Nam
    assert.equal(TongHop.learned(c, vni, "D", 0, (day + 9 * 3600) * 1000).live, false); // 16:00
    assert.equal(TongHop.learned(c, vni, "D", 0, (day + 86400 + 3 * 3600) * 1000).live, false); // hôm sau
  } finally {
    delete globalThis.HocMayModel;
  }
});

test("cardHtml: nút Hỏi AI chỉ hiện khi trợ lý bật và ô đang mở", () => {
  const info = { tone: 1, title: "T", lines: ["a"], ask: "Hỏi AI" };
  assert.match(cardHtml(info, false, true), /<button type="button" class="ind-card-ask" data-act="ask">Hỏi AI<\/button>/);
  assert.ok(!cardHtml(info, false, false).includes("ind-card-ask"));
  assert.ok(!cardHtml(info, true, true).includes("ind-card-ask"));
  assert.ok(!cardHtml(info, false).includes("ind-card-ask"));
});
