/* Test phần tính của bảng điện (board-core.js). Chạy: node --test "tests/js/*.test.js" */
const test = require("node:test");
const assert = require("node:assert/strict");
const C = require("../../app/static/js/board-core.js");

const row = (symbol, pct, extra = {}) => ({ ticker: `HOSE:${symbol}`, symbol, name: "", pct, ...extra });
const codes = (rows) => rows.map((r) => r.symbol).join(" ");
const list = [row("AAA", 1), row("BBB", -3), row("CCC", null), row("DDD", 5, { name: "Ngân hàng Đông Á" })];

test("màu giá theo trần, sàn, tham chiếu", () => {
  const r = { ref: 18950, ceiling: 20250, floor: 17650 };
  assert.deepEqual([20250, 17650, 19000, 18900, 18950, "ATO", null].map((p) => C.tone(p, r)), ["ceil", "floor", "up", "down", "flat", "", ""]);
});

test("giá theo nghìn đồng, đồng và điểm", () => {
  assert.equal(C.priceText(18950, {}, "k"), "18,95");
  assert.equal(C.priceText(91101, {}, "k"), "91,101");
  assert.equal(C.priceText(129600, {}, "d"), "129.600");
  assert.equal(C.priceText(100, {}, "k", true), "+0,10");
  assert.equal(C.priceText(1675, { kind: "future" }, "k"), "1.675,0");
  assert.equal(C.priceText(null, {}, "k"), "");
  assert.equal(C.priceText("ATC", {}, "k"), "ATC");
});

test("nút + đưa mã tăng lên đầu, nút − đưa mã giảm lên đầu, mã chưa khớp luôn cuối", () => {
  const none = { sort: null, order: "desc" };
  const plus = C.gainSort(none, "desc"), minus = C.gainSort(plus, "asc");
  assert.equal(codes(C.arrange(list, plus)), "DDD AAA BBB CCC");
  assert.equal(codes(C.arrange(list, minus)), "BBB AAA DDD CCC");
  assert.deepEqual(C.gainSort(minus, "asc"), none);
});

test("mã ghim đứng đầu dù đang sắp xếp kiểu gì", () => {
  assert.equal(codes(C.arrange(list, { sort: "pct", order: "desc", pins: ["HOSE:CCC", "HOSE:BBB"] })), "CCC BBB DDD AAA");
});

test("lọc theo mã hoặc tên không dấu", () => {
  assert.equal(codes(C.arrange(list, { q: "bb" })), "BBB");
  assert.equal(codes(C.arrange(list, { q: "dong a" })), "DDD");
});

test("bấm tên cột: giảm, tăng, rồi về thứ tự ban đầu", () => {
  let s = C.nextSort({ sort: null, order: "desc" }, "volume");
  assert.deepEqual(s, { sort: "volume", order: "desc" });
  s = C.nextSort(s, "volume");
  assert.deepEqual(s, { sort: "volume", order: "asc" });
  assert.equal(C.nextSort(s, "volume").sort, null);
  assert.equal(C.nextSort(s, "symbol", true).order, "asc");
});

test("lệnh khớp DNSE cũ hơn bảng hoặc đã sang tham chiếu phiên sau thì bỏ", () => {
  const r = { ticker: "HOSE:FPT", ref: 44600, price: 44050, volume: 1000 };
  const q = { price: 44100, change: -500, change_pct: -1.12, volume: 1100, ref: 44600 };
  assert.equal(C.withQuote(r, q).price, 44100);
  assert.equal(C.withQuote(r, { ...q, volume: 900 }), r);
  assert.equal(C.withQuote(r, { ...q, change: null }), r);
  assert.equal(C.withQuote(r, { ...q, ref: 45000 }), r);
});

test("trục giờ của đồ thị chỉ số bỏ giờ nghỉ trưa và dài hết khung lúc 15:00", () => {
  const at = (h, m) => C.tradingMinute(Date.UTC(2026, 11, 31, h - 7, m) / 1000);
  assert.deepEqual([at(9, 0), at(11, 30), at(12, 0), at(13, 0), at(14, 30), at(15, 0), at(15, 5)], [0, 150, 150, 150, 240, 270, 270]);
});

test("chỉ vẽ dòng đang thấy, không vượt hai đầu", () => {
  assert.deepEqual(C.windowOf(0, 300, 30, 700), [0, 26]);
  assert.deepEqual(C.windowOf(3000, 300, 30, 700), [92, 118]);
  assert.deepEqual(C.windowOf(21000, 300, 30, 700), [674, 700]);
  assert.deepEqual(C.windowOf(0, 300, 30, 3), [0, 3]);
});

test("vừa khung: thu chữ trước, vẫn chật mới bỏ cột theo thứ tự; tắt thì giữ cỡ to", () => {
  const cols = [{ text: 5, head: 2 }, { part: "cap", text: 5, head: 2 }, { part: "group", text: 5, head: 2 }];
  const lead = () => 80;
  const sum = (r) => r.widths.reduce((a, b) => a + b, 80);
  const roomy = C.fitColumns(cols, 400, lead, ["group", "cap"]);
  assert.deepEqual([roomy.font, roomy.dropped], [13, []]);
  const tight = C.fitColumns(cols, 275, lead, ["group", "cap"]);
  assert.ok(tight.font < 13 && !tight.dropped.length && sum(tight) <= 275);
  const small = C.fitColumns(cols, 220, lead, ["group", "cap"]);
  assert.deepEqual(small.dropped, ["group"]);
  assert.ok(small.widths.length === 2 && sum(small) <= 220);
  assert.equal(C.fitColumns(cols, 220, lead, ["group"], false).widths.length, 3);
  assert.deepEqual(C.fitColumns(cols, 50, lead, ["group", "cap"]).dropped, ["group", "cap"]); // quá hẹp: dừng, không lặp mãi
});

test("phiên ATO, ATC: giá dự kiến khớp không bị lệnh khớp cũ đè", () => {
  const row = { price: 19100, ref: 18950, volume: 1000, expected: 1 };
  const q = { price: 18900, ref: 18950, change: -50, change_pct: -0.3, volume: 1000 };
  assert.equal(C.withQuote(row, q), row);
  assert.equal(C.withQuote({ ...row, expected: null }, q).price, 18900);
});
