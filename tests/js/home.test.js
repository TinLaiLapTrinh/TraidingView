// Trang chủ: chia ô bản đồ thị trường, cột ngành, đổi tên mã đã chuyển sàn trong localStorage.
const test = require("node:test");
const assert = require("node:assert");
const path = require("node:path");

const { squarify, barScale } = require(path.join(__dirname, "../../app/static/js/home.js"));

test("bản đồ: các ô phủ kín khung, đúng tỉ lệ, không tràn", () => {
  const items = [600, 300, 200, 100, 50, 50, 5].map((size) => ({ size }));
  const boxes = squarify(items, 10, 20, 400, 300);
  const total = items.reduce((a, x) => a + x.size, 0);
  boxes.forEach((b, i) => {
    assert.ok(Math.abs(b.w * b.h - (items[i].size / total) * 400 * 300) < 1e-6);
    assert.ok(b.x >= 10 - 1e-6 && b.y >= 20 - 1e-6 && b.x + b.w <= 410 + 1e-6 && b.y + b.h <= 320 + 1e-6);
  });
  assert.deepStrictEqual(squarify([], 0, 0, 10, 10), []);
});

test("cột ngành: chung một thang, cột âm nằm trái vạch 0, cột dương nằm phải, cùng dấu thì vạch 0 ở mép", () => {
  const { zero, bars } = barScale([3, 1, 0, -1]);
  assert.strictEqual(zero, 25);
  assert.deepStrictEqual(bars, [{ left: 25, width: 75 }, { left: 25, width: 25 }, { left: 25, width: 0 }, { left: 0, width: 25 }]);
  assert.strictEqual(barScale([2, 4]).zero, 0);
  assert.deepStrictEqual(barScale([-2, -4]), { zero: 100, bars: [{ left: 50, width: 50 }, { left: 0, width: 100 }] });
  assert.deepStrictEqual(barScale([0]).bars, [{ left: 0, width: 0 }], "mọi ngành đứng giá: không chia cho 0");
});

test("mã đổi sàn: sửa danh mục theo dõi và hình vẽ, giữ chỉ số HNX và dữ liệu đã có của mã mới", () => {
  global.document = { getElementById: () => null, documentElement: { dataset: {} } };
  const { moveTickers } = require(path.join(__dirname, "../../app/static/js/common.js"));
  const data = new Map([
    ["stockboard.watchlists", '{"tickers":["HNX:SHS","HNX:HNXINDEX","HOSE:VIC"]}'],
    ["stockboard.drawings.v1.HNX:SHS", "[1]"],
    ["stockboard.drawings.v1.HNX:CEO", "[2]"],
    ["stockboard.drawings.v1.HOSE:CEO", "[3]"],
    ["khac", "HNX:SHS"],
  ]);
  const storage = {
    get length() { return data.size; }, key: (i) => [...data.keys()][i], getItem: (k) => data.get(k) ?? null,
    setItem: (k, v) => data.set(k, v), removeItem: (k) => data.delete(k),
  };
  const map = { "HNX:SHS": "HOSE:SHS", "HNX:CEO": "HOSE:CEO" };
  assert.strictEqual(moveTickers(storage, map), 2);
  assert.strictEqual(data.get("stockboard.watchlists"), '{"tickers":["HOSE:SHS","HNX:HNXINDEX","HOSE:VIC"]}');
  assert.strictEqual(data.get("stockboard.drawings.v1.HOSE:SHS"), "[1]");
  assert.strictEqual(data.get("stockboard.drawings.v1.HOSE:CEO"), "[3]");
  assert.strictEqual(data.get("stockboard.drawings.v1.HNX:CEO"), "[2]");
  assert.strictEqual(data.get("khac"), "HNX:SHS");
  assert.strictEqual(moveTickers(storage, map), 0);
});
