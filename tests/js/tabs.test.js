/* Test phần tính và phần lưu của các tab biểu đồ (không cần trình duyệt). Chạy: node --test "tests/js/*.test.js" */

const test = require("node:test");
const assert = require("node:assert/strict");

/* localStorage giả: chỉ những hàm code dùng tới. room: số khóa chứa được, để thử lúc hết chỗ. */
function fakeStorage(items = {}, room = Infinity) {
  const map = new Map(Object.entries(items));
  return {
    get length() { return map.size; },
    key: (i) => [...map.keys()][i] ?? null,
    getItem: (k) => map.get(k) ?? null,
    setItem(k, v) {
      if (!map.has(k) && map.size >= room) throw new Error("QuotaExceededError");
      map.set(k, String(v));
    },
    removeItem: (k) => map.delete(k),
    all: () => Object.fromEntries(map),
  };
}
const use = (storage) => {
  Object.defineProperty(globalThis, "localStorage", { value: storage, configurable: true });
  return storage;
};

const JS = "../../app/static/js/";
require(JS + "indicators/core.js");
require(JS + "indicators/volume.js");
const { MAIN, tabKey, readTabs, chooseTab, titles } = require(JS + "chart-tabs.js");
const indicators = require(JS + "chart-indicators.js").store;
const drawings = require(JS + "chart-drawings.js").store;

const tab = (id, ticker, more = {}) => ({ id, ticker, res: "D", raw: false, ...more });

test("Đọc danh sách tab: bỏ riêng tab hỏng, giữ tab lành", () => {
  const state = readTabs({
    active: "t2",
    list: [
      tab("main", "HOSE:VIC"), tab("t2", "HOSE:HPG", { res: "240", raw: true, name: "  Ngắn hạn  " }),
      tab("main", "HOSE:FPT"), tab("a.b", "HOSE:FPT"), tab("t3", "khong phai ma"), { ticker: "HOSE:FPT" }, null, "x",
      tab("t4", "HNX:SHS", { res: "<b>", raw: "1", name: 5 }),
    ],
    closed: [tab("t5", "HOSE:MWG", { at: 1 }), tab("t2", "HOSE:HPG")],
  });
  assert.deepEqual(state, {
    active: "t2",
    list: [tab("main", "HOSE:VIC"), tab("t2", "HOSE:HPG", { res: "240", raw: true, name: "Ngắn hạn" }), tab("t4", "HNX:SHS")],
    closed: [tab("t5", "HOSE:MWG", { at: 1 })], // t2 đang mở thì không thể vừa đóng
  });
  assert.equal(readTabs({ active: "mất", list: [tab("t9", "HOSE:VIC")] }).active, "t9");
  for (const hỏng of [null, 3, "x", [], {}]) assert.deepEqual(readTabs(hỏng), { active: null, list: [], closed: [] });
});

test("Mở một mã thì vào tab nào", () => {
  const state = { active: "a", list: [tab("a", "HOSE:VIC"), tab("b", "HOSE:HPG"), tab("c", "HOSE:HPG")] };
  assert.equal(chooseTab(state, "HOSE:VIC"), "a");
  assert.equal(chooseTab(state, "HOSE:HPG"), "b"); // đã có tab HPG: vào tab đó
  assert.equal(chooseTab({ ...state, active: "c" }, "HOSE:HPG"), "c"); // hai tab HPG: ưu tiên tab vừa dùng
  assert.equal(chooseTab(state, "HOSE:FPT"), "a"); // chưa có: tab vừa dùng đổi sang FPT
  assert.equal(chooseTab(state, "HOSE:HPG", "c"), "c"); // tải lại trang: ở nguyên tab
  assert.equal(chooseTab(state, "HOSE:HPG", "đã đóng"), "b");
});

test("Chữ trên tab: hai tab giống nhau được đánh số, tab có tên thì hiện tên", () => {
  const label = (res) => ({ 240: "4h" })[res] || res;
  const list = [tab("a", "HOSE:VIC"), tab("b", "HOSE:VIC"), tab("c", "HOSE:VIC", { res: "240" }), tab("d", "HOSE:VIC", { name: "Dài hạn" }), tab("e", "HOSE:VIC")];
  assert.deepEqual(titles(list, label), [
    { name: "VIC", note: "D" }, { name: "VIC", note: "D (2)" }, { name: "VIC", note: "4h" },
    { name: "Dài hạn", note: "VIC D" }, { name: "VIC", note: "D (3)" },
  ]);
});

test("Tab đầu tiên dùng đúng khóa cũ: chỉ báo, hình vẽ có từ trước không mất", () => {
  assert.equal(tabKey("stockboard.indicators.v3", MAIN), "stockboard.indicators.v3");
  assert.equal(tabKey("stockboard.indicators.v3", "t1"), "stockboard.indicators.v3@t1");
  use(fakeStorage({ "stockboard.drawings.v1.HOSE:VIC": "[1]", "stockboard.drawings.v1@t1.HOSE:VIC": "[2]", "stockboard.drawTools": "{}" }));
  assert.deepEqual(drawings.keys(MAIN), ["stockboard.drawings.v1.HOSE:VIC"]);
  assert.deepEqual(drawings.keys("t1"), ["stockboard.drawings.v1@t1.HOSE:VIC"]);
});

test("Tab trống: không hình vẽ, chỉ báo duy nhất là Khối lượng và đang tắt", () => {
  const storage = use(fakeStorage({ "stockboard.drawings.v1.HOSE:VIC": "[1]" }));
  indicators.blank("t1");
  drawings.blank("t1");
  assert.deepEqual(JSON.parse(storage.getItem("stockboard.indicators.v3@t1")).list, [{ type: "volume", hidden: true }]);
  assert.deepEqual(drawings.keys("t1"), []);
});

test("Sao chép tab: chép chỉ báo và hình vẽ của mọi mã, hai bên độc lập; xóa bản sao không đụng bản gốc", () => {
  const before = {
    "stockboard.indicators.v3": `{"version":3,"list":[{"type":"rsi"}]}`,
    "stockboard.drawings.v1.HOSE:VIC": "[1]",
    "stockboard.drawings.v1.HOSE:HPG": "[2]",
    "stockboard.priceScale": "auto",
  };
  const storage = use(fakeStorage(before));
  for (const store of [indicators, drawings]) store.copy(MAIN, "t1");
  for (const store of [indicators, drawings]) store.copy("t1", "t2");
  assert.equal(storage.getItem("stockboard.indicators.v3@t2"), before["stockboard.indicators.v3"]);
  assert.equal(storage.getItem("stockboard.drawings.v1@t2.HOSE:HPG"), "[2]");
  storage.setItem("stockboard.drawings.v1@t2.HOSE:VIC", "[9]");
  assert.equal(storage.getItem("stockboard.drawings.v1@t1.HOSE:VIC"), "[1]");
  for (const id of ["t1", "t2"]) for (const store of [indicators, drawings]) store.drop(id);
  assert.deepEqual(storage.all(), before);
});

test("Hết chỗ lưu thì báo lỗi ra ngoài, không im lặng tạo bản sao thiếu hình", () => {
  use(fakeStorage({ "stockboard.drawings.v1.HOSE:VIC": "[1]", "stockboard.drawings.v1.HOSE:HPG": "[2]" }, 3));
  assert.throws(() => drawings.copy(MAIN, "t1"), /Quota/);
});
