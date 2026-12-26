// Số kiểu Việt Nam trong ô nhập (common.js, vnNum): dấu chấm ngăn nghìn 3 số một dấu, dấu phẩy thập phân (người dùng yêu cầu 26/12/2026).
const test = require("node:test");
const assert = require("node:assert");
const path = require("node:path");

global.document = global.document || { getElementById: () => null, documentElement: { dataset: {} } };
const { vnNum } = require(path.join(__dirname, "../../app/static/js/common.js"));

test("đang gõ: tự chèn dấu chấm mỗi 3 số, dấu phẩy là số lẻ", () => {
  assert.strictEqual(vnNum.tidy("120000"), "120.000");
  assert.strictEqual(vnNum.tidy("1234567"), "1.234.567");
  assert.strictEqual(vnNum.tidy("999"), "999");
  assert.strictEqual(vnNum.tidy("1.0000"), "10.000"); // dấu chấm cũ bỏ đi, chèn lại đúng chỗ
  assert.strictEqual(vnNum.tidy("24,5"), "24,5");
  assert.strictEqual(vnNum.tidy("1234,56"), "1.234,56");
  assert.strictEqual(vnNum.tidy("-5000"), "-5.000");
  assert.strictEqual(vnNum.tidy("12a3 4"), "1.234");
  assert.strictEqual(vnNum.tidy("007"), "7");
  assert.strictEqual(vnNum.tidy("0,5"), "0,5");
  assert.strictEqual(vnNum.tidy("10,5", true), "105"); // ô số nguyên (khối lượng) không nhận số lẻ
  assert.strictEqual(vnNum.tidy(""), "");
});

test("đọc số: dấu chấm ngăn nghìn, dấu phẩy thập phân; trống là null, sai dạng là NaN", () => {
  assert.strictEqual(vnNum.parse("120.000"), 120000);
  assert.strictEqual(vnNum.parse("1.234.567"), 1234567);
  assert.strictEqual(vnNum.parse("1234"), 1234);
  assert.strictEqual(vnNum.parse("24,5"), 24.5);
  assert.strictEqual(vnNum.parse("-5.000"), -5000);
  assert.strictEqual(vnNum.parse(" 1 000 "), 1000);
  assert.strictEqual(vnNum.parse(""), null);
  assert.ok(Number.isNaN(vnNum.parse("12.34"))); // dấu chấm sai chỗ: không đoán
  assert.ok(Number.isNaN(vnNum.parse("abc")));
  assert.ok(Number.isNaN(vnNum.parse("-")));
});

test("đặt sẵn vào ô: số thành chữ kiểu Việt Nam, đọc lại ra đúng số", () => {
  assert.strictEqual(vnNum.input(120000), "120.000");
  assert.strictEqual(vnNum.input(24.5), "24,5");
  assert.strictEqual(vnNum.input(null), "");
  for (const v of [0, 7, 1000, 31500, 1234567.25, -2.5]) assert.strictEqual(vnNum.parse(vnNum.input(v)), v);
});

test("ô đang gõ: con trỏ đứng sau đúng chữ số vừa gõ", () => {
  const box = (value, caret, num = "") => ({
    value, selectionStart: caret, dataset: { num },
    setSelectionRange(a) { this.caret = a; },
  });
  const a = box("12000", 5);
  vnNum.live(a);
  assert.strictEqual(a.value, "12.000");
  assert.strictEqual(a.caret, 6);
  const b = box("1.2345.000", 6); // gõ thêm số 5 sau "1.234"
  vnNum.live(b);
  assert.strictEqual(b.value, "12.345.000");
  assert.strictEqual(b.value.slice(0, b.caret), "12.345");
  const c = box("10,5", 4, "int");
  vnNum.live(c);
  assert.strictEqual(c.value, "105");
});
