/* Test phần thuần của thông báo trang Tín hiệu (signal-core.js). Chạy: node --test "tests/js/*.test.js" */

const test = require("node:test");
const assert = require("node:assert/strict");
const SignalCore = require("../../app/static/js/signal-core.js");

const active = (id, ticker, at, extra = {}) => ({ id, ticker, symbol: ticker.split(":")[1], status: "active", signaled_at: at, ...extra });
const closed = (id, ticker, at, status = "removed", extra = {}) =>
  ({ id, ticker, symbol: ticker.split(":")[1], status, removed_at: at, ...extra });

test("lần đầu chỉ ghi nhận, không báo", () => {
  const { events, seen } = SignalCore.diff(null, [active(1, "HOSE:FPT", "t1"), closed(2, "HOSE:HPG", "t0")]);
  assert.deepEqual(events, []);
  assert.deepEqual(seen, { 1: "active@t1", 2: "removed@t0" });
});

test("báo mục mới, mục vừa đạt mục tiêu hoặc bị loại, bỏ qua mục không đổi", () => {
  const seen = { 1: "active@t1", 2: "active@t0", 3: "removed@t0", 4: "active@t0" };
  const entries = [active(1, "HOSE:FPT", "t1"), closed(2, "HOSE:HPG", "t2"), active(5, "HOSE:MWG", "t3"), closed(3, "HOSE:VIC", "t0"),
    closed(4, "HOSE:VCB", "t2", "target")];
  const { events, seen: next } = SignalCore.diff(seen, entries);
  assert.deepEqual(events.map((e) => [e.kind, e.entry.id]), [["closed", 2], ["added", 5], ["closed", 4]]);
  assert.equal(next[2], "removed@t2");
  assert.equal(next[4], "target@t2");
});

test("cùng mã có mục gia tăng mới (id mới) thì báo mục đó, mục cũ không đổi thì không báo", () => {
  const { events } = SignalCore.diff({ 1: "active@t1" }, [active(7, "HOSE:FPT", "t5", { kind: "add" }), active(1, "HOSE:FPT", "t1")]);
  assert.deepEqual(events.map((e) => [e.kind, e.entry.id]), [["added", 7]]);
});

test("mục đã đóng mà chưa từng thấy thì không báo; bỏ qua dòng hỏng", () => {
  const { events, seen } = SignalCore.diff({}, [null, { status: "active", ticker: "HOSE:A" }, closed(9, "HOSE:SSI", "t5"), active(3, "HNX:SHS", "t1")]);
  assert.deepEqual(events.map((e) => e.entry.id), [3]);
  assert.deepEqual(Object.keys(seen).sort(), ["3", "9"]);
});

test("% thay đổi so với giá vào: dương lời, âm lỗ, thiếu số thì null", () => {
  const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} ≠ ${b}`);
  near(SignalCore.changeOf({ price: 20000, last_price: 21000 }), 5);
  near(SignalCore.changeOf({ price: 20000, last_price: 21000 }, 19000), -5);
  assert.equal(SignalCore.changeOf({ price: 20000, last_price: null }), null);
  assert.equal(SignalCore.changeOf({ price: null, last_price: 1 }), null);
  // Đã bán 1/2 ở 22.000: tính trên giá bình quân hai nửa, (22.000 + 19.000) / 2 = 20.500 -> +2,5%
  near(SignalCore.changeOf({ price: 20000, last_price: 21000, half_price: 22000 }, 19000), 2.5);
});

test("bán 1/2 ở mục tiêu: báo một lần, mục vẫn đang theo dõi; đóng hẳn sau đó vẫn báo; mục chưa từng thấy thì báo như mục mới", () => {
  const half = active(1, "HOSE:FPT", "t1", { half_at: "t4", half_price: 101000, price: 95000, note: "Bán 1/2 ở mục tiêu 101.000" });
  const first = SignalCore.diff({ 1: "active@t1" }, [half]);
  assert.deepEqual(first.events.map((e) => [e.kind, e.entry.id]), [["half", 1]]);
  assert.equal(first.seen[1], "half@t4");
  assert.deepEqual(SignalCore.diff(first.seen, [half]).events, []);
  const done = closed(1, "HOSE:FPT", "t6", "target", { half_price: 101000, price: 95000, last_price: 97000 });
  assert.deepEqual(SignalCore.diff(first.seen, [done]).events.map((e) => e.kind), ["closed"]);
  assert.deepEqual(SignalCore.diff({}, [half]).events.map((e) => e.kind), ["added"]);
  const msg = SignalCore.message({ kind: "half", entry: half });
  assert.deepEqual(msg, { title: "Bán 1/2 FPT (+6,32%)", body: "Bán 1/2 ở mục tiêu 101.000", tone: "up" });
  assert.equal(SignalCore.message({ kind: "closed", entry: done }).title, "Chốt lời hoàn toàn FPT (+4,21%)");  // (101.000 + 97.000) / 2
});

test("chữ thông báo: điểm mua / gia tăng có giá, cắt lỗ, mục tiêu, lý do; mục đóng có % và màu", () => {
  const buy = SignalCore.message({ kind: "added", entry: active(1, "HOSE:FPT", "t1", { kind: "buy", price: 95000, stop: 90000, target: 101000, note: "Về dao găm · Nhóm 1" }) });
  assert.equal(buy.tone, "up");
  assert.equal(buy.title, "Điểm mua: FPT giá 95.000");
  assert.equal(buy.body, "Cắt lỗ 90.000 · Mục tiêu 101.000 — Về dao găm · Nhóm 1");
  const add = SignalCore.message({ kind: "added", entry: active(2, "HOSE:FPT", "t2", { kind: "add", price: 99000 }) });
  assert.equal(add.title, "Gia tăng: FPT giá 99.000");
  assert.equal(add.body, "");
  const loss = SignalCore.message({ kind: "closed", entry: closed(3, "HOSE:HPG", "t2", "removed", { price: 30000, last_price: 27600, note: "Chạm cắt lỗ" }) });
  assert.equal(loss.tone, "down");
  assert.equal(loss.title, "Chấm dứt HPG (-8%)");
  assert.equal(loss.body, "Chạm cắt lỗ");
  const win = SignalCore.message({ kind: "closed", entry: closed(4, "HOSE:VCB", "t2", "target", { price: 100, last_price: 102.5 }) });
  assert.equal(win.tone, "up");
  assert.equal(win.title, "Chốt lời hoàn toàn VCB (+2,5%)");
});
