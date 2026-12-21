/* Test phần tính của màn hình chia ô (không cần trình duyệt). Chạy: node --test "tests/js/*.test.js" */

const test = require("node:test");
const assert = require("node:assert/strict");
const { KINDS, START, slotsOf, defaultSizes, readOld, readLayout, without, within, geometry, moveSplit, putTab, arrange } = require("../../app/static/js/chart-layout.js");

const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} khác ${b}`);
const sum = (list) => list.reduce((a, b) => a + b, 0);

test("Các kiểu chia: đúng số ô, ô lấp kín khung và không chồng nhau", () => {
  assert.deepEqual(Object.keys(KINDS).map((k) => slotsOf(k).length), [1, 2, 3, 3, 4, 3]);
  for (const kind of Object.keys(KINDS)) {
    const { cells, splits } = geometry(kind, defaultSizes(kind));
    near(sum(cells.map((c) => c.w * c.h)), 1);
    cells.forEach((a, i) => cells.slice(i + 1).forEach((b) => {
      const wide = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
      const high = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
      assert.ok(wide < 1e-9 || high < 1e-9, `${kind}: hai ô chồng nhau`);
    }));
    assert.equal(splits.length, cells.length - 1, kind); // kéo được mọi ranh giới giữa hai ô
  }
});

test("Thứ tự ô là thứ tự đọc: trái sang phải, rồi xuống hàng dưới", () => {
  const { cells } = geometry("four", defaultSizes("four"));
  assert.deepEqual(cells.map(({ x, y }) => [x, y]), [[0, 0], [0.5, 0], [0, 0.5], [0.5, 0.5]]);
  assert.deepEqual(geometry("wide", defaultSizes("wide")).cells.map((c) => Math.round(c.w * 100)), [67, 33]);
});

test("Kéo vạch ngăn: chỉ hai bên vạch đổi cỡ, không ô nào nhỏ quá mức", () => {
  const start = defaultSizes("center"); // 1 : 2 : 1
  const { splits } = geometry("center", start);
  const moved = moveSplit(start, splits[1], 0.6, 0.1);
  near(moved.cols[0], 0.25);
  near(moved.cols[1], 0.35);
  near(sum(moved.cols), 1);
  near(moveSplit(start, splits[1], 5, 0.1).cols[2], 0.1); // kéo quá mép phải
  near(moveSplit(start, splits[0], -5, 0.1).cols[0], 0.1); // kéo quá mép trái
  near(moveSplit(start, splits[0], 0.9, 0.6).cols[0], 0.375); // khung quá nhỏ: chia đôi phần của hai ô
  assert.deepEqual(start, defaultSizes("center")); // không sửa vào bản gốc

  const four = defaultSizes("four");
  const right = geometry("four", four).splits.find((s) => s.axis === "y" && s.col === 1);
  const tall = moveSplit(four, right, 0.7, 0.1);
  near(tall.rows[1][0], 0.7);
  assert.deepEqual(tall.rows[0], four.rows[0]); // cột trái đứng yên
});

test("Thả tab vào ô: tab đang ở ô khác thì hai ô đổi chỗ", () => {
  assert.deepEqual(putTab(["a", "b", null], "a", 1), ["b", "a", null]);
  assert.deepEqual(putTab(["a", "b", null], "a", 2), [null, "b", "a"]);
  assert.deepEqual(putTab(["a", "b", null], "c", 0), ["c", "b", null]); // tab a rời ô, vẫn còn trên dải tab
  assert.deepEqual(putTab(["a", "b", null], "b", 1), ["a", "b", null]);
});

test("Xếp tab vào ô", () => {
  const ids = ["a", "b", "c", "d", "e"];
  const none = [null, null, null, null];
  assert.deepEqual(arrange(none, ids, "c", { fill: true }), ["c", "d", "e", "a"]); // tab đang mở trước, rồi các tab sau nó
  assert.deepEqual(arrange(none, ["a", "b"], "b", { fill: true }), ["b", "a", null, null]); // ít tab: còn ô trống
  assert.deepEqual(arrange(["a", "b", "c", "d"], ids, "c"), ["a", "b", "c", "d"]); // đã hiện: không đổi gì
  assert.deepEqual(arrange(["a", "b", null, "d"], ids, "e", { last: 0 }), ["a", "b", "e", "d"]); // còn ô trống: vào đó
  assert.deepEqual(arrange(["a", "b", "c", "d"], ids, "e", { last: 1 }), ["a", "e", "c", "d"]); // hết ô trống: thay ô đang chọn
  assert.deepEqual(arrange(["a", "mất", "a", "d"], ids, "d"), ["a", null, null, "d"]); // tab đã đóng, tab lặp
  assert.deepEqual(arrange(["a"], ids, "b", { last: 9 }), ["b"]);
});

test("Đọc bản lưu: hỏng phần nào thì phần đó về mặc định", () => {
  for (const hỏng of [null, 5, "x", [], { kind: "constructor" }]) assert.deepEqual([readLayout(hỏng).kind, readOld(hỏng)], ["one", null]);
  const v = readLayout({
    kind: "side", last: 2,
    slots: { side: ["a", 5, "b", "thừa"], four: "x" },
    sizes: { side: { cols: [3, 1], rows: [[1], [1, NaN]] }, wide: { cols: [1, 0], rows: [[1], [1]] } },
  });
  assert.deepEqual([v.kind, v.linked], ["side", true]);
  assert.deepEqual(v.slots.side, ["a", null, "b"]);
  assert.deepEqual(v.slots.four, [null, null, null, null]);
  assert.deepEqual(v.sizes.side, { cols: [0.75, 0.25], rows: [[1], [0.5, 0.5]] });
  assert.deepEqual(v.sizes.wide, defaultSizes("wide"));
  assert.deepEqual(readLayout(JSON.parse(JSON.stringify(v))), v); // lưu rồi đọc lại không đổi
});

test("Cách chia chung của bản cũ: một ô từ trước khi có bố cục ba ô thì coi như chưa chia, còn lại giữ nguyên", () => {
  const old = { kind: "one", last: 0, slots: { one: ["a"] } };
  assert.deepEqual([readOld(null), readOld(old)], [null, null]);
  assert.equal(readOld({ ...old, version: 2 }).kind, "one"); // đã chọn lại một ô sau đó
  for (const kind of ["four", "wide", "side"]) assert.equal(readOld({ kind }).kind, kind); // đã tự chia màn hình
  assert.equal(readLayout({ kind: "four", linked: false }).linked, false);
  assert.equal(START, "side");
  const { cells } = geometry("side", defaultSizes("side")); // khung chính 2/3 bề ngang, hai khung phụ chồng nhau bên phải
  assert.deepEqual(cells.map((c) => [c.x, c.y, c.w, c.h].map((v) => Math.round(v * 100))), [[0, 0, 67, 100], [67, 0, 33, 50], [67, 50, 33, 50]]);
});

test("Đồ thị rời tab thì các ô còn lại dồn vào kiểu chia vừa đủ, quay lại thì chia thêm ô", () => {
  const side = readLayout({ kind: "side", last: 2, slots: { side: ["a", "b", "c"] } });
  const two = without(side, "b");
  assert.deepEqual([two.kind, two.slots.wide, two.last], ["wide", ["a", "c"], 1]);
  const alone = without(two, "a");
  assert.deepEqual([alone.kind, alone.slots.one, alone.last], ["one", ["c"], 0]);
  assert.deepEqual(without(side, "đang ẩn"), side);
  assert.deepEqual(side.slots.side, ["a", "b", "c"]); // không sửa vào bản gốc

  const back = within(two, "b");
  assert.deepEqual([back.kind, back.slots.side], ["side", ["a", "c", "b"]]);
  const four = readLayout({ kind: "four", slots: { four: ["a", "b", "c", "d"] } });
  assert.deepEqual(within(four, "e"), four); // đủ bốn ô: thay ô đang chọn, việc của arrange()
  assert.deepEqual([within(undefined, "b").kind, within({ kind: "one", slots: { one: ["a"] } }, "b").slots.wide], ["one", ["a", "b"]]);
});
