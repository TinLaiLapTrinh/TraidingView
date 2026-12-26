/* Test danh mục theo dõi (watchlist.js): lưu trình duyệt, nhiều danh mục, nút sao. Chạy: node --test "tests/js/*.test.js" */

const test = require("node:test");
const assert = require("node:assert/strict");

// Môi trường trình duyệt tối thiểu: localStorage, sự kiện trên window, esc() của common.js.
const store = new Map();
globalThis.localStorage = {
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
};
const bus = new EventTarget();
globalThis.addEventListener = bus.addEventListener.bind(bus);
globalThis.dispatchEvent = bus.dispatchEvent.bind(bus);
globalThis.esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const Watchlist = require("../../app/static/js/watchlist.js");
const KEY = "stockboard.watchlists";
const fromStorage = (value) => {
  store.set(KEY, typeof value === "string" ? value : JSON.stringify(value));
  dispatchEvent(Object.assign(new Event("storage"), { key: KEY }));
};

test("mặc định một danh mục trống; sao thêm, bỏ mã ở danh mục đang chọn và lưu lại", () => {
  let changes = 0;
  addEventListener(Watchlist.CHANGE, () => changes++);
  assert.deepEqual(Watchlist.lists, [{ id: "l1", name: "Theo dõi", tickers: [] }]);
  assert.equal(Watchlist.toggle("hose:fpt"), true); // viết thường vẫn nhận
  assert.equal(Watchlist.has("HOSE:FPT"), true);
  assert.equal(Watchlist.add("HOSE:FPT"), false); // đã có
  assert.equal(Watchlist.add("FPT"), false); // thiếu sàn: bỏ qua
  Watchlist.add("HNX:SHS");
  assert.equal(Watchlist.toggle("HOSE:FPT"), false);
  assert.deepEqual(Watchlist.active.tickers, ["HNX:SHS"]);
  assert.deepEqual(JSON.parse(store.get(KEY)).lists[0].tickers, ["HNX:SHS"]);
  assert.equal(changes, 3);
});

test("tạo, đổi tên, chọn, xóa danh mục; còn một danh mục thì xóa là làm trống", () => {
  const id = Watchlist.create("  Ngân hàng  ");
  assert.equal(Watchlist.active.id, id);
  assert.equal(Watchlist.active.name, "Ngân hàng");
  Watchlist.add("HOSE:VCB");
  assert.equal(Watchlist.has("HNX:SHS"), false); // sao theo danh mục đang chọn
  assert.throws(() => Watchlist.rename(id, "   "), /không được để trống/);
  Watchlist.rename(id, "Bank");
  Watchlist.select("l1");
  assert.deepEqual(Watchlist.lists.map((l) => [l.name, l.tickers]), [["Theo dõi", ["HNX:SHS"]], ["Bank", ["HOSE:VCB"]]]);
  Watchlist.drop("l1");
  assert.equal(Watchlist.active.id, id); // xóa danh mục đang chọn: sang danh mục còn lại
  Watchlist.drop(id);
  assert.deepEqual(Watchlist.lists, [{ id, name: "Bank", tickers: [] }]);
  assert.notEqual(Watchlist.create("Mới"), id); // id không trùng danh mục đang có
});

test("đọc lại khi cửa sổ khác đổi; dữ liệu hỏng thì làm sạch hoặc về mặc định", () => {
  fromStorage({ active: "x", lists: [{ id: "a", name: "A", tickers: ["HOSE:FPT", "hose:fpt", "bad", 5] }, { id: "a", name: "trùng" }, null] });
  assert.deepEqual(Watchlist.lists, [{ id: "a", name: "A", tickers: ["HOSE:FPT"] }]);
  assert.equal(Watchlist.active.id, "a"); // active không có thật: lấy danh mục đầu
  fromStorage("{không phải JSON");
  assert.deepEqual(Watchlist.lists, [{ id: "l1", name: "Theo dõi", tickers: [] }]);
});

test("nút sao: trạng thái, chữ gợi ý theo danh mục, mã được thoát HTML", () => {
  fromStorage({ active: "l1", lists: [{ id: "l1", name: 'Tôi "chọn"', tickers: ["HOSE:FPT"] }] });
  const on = Watchlist.star("HOSE:FPT");
  assert.match(on, /data-star="HOSE:FPT"/);
  assert.match(on, /aria-pressed="true"/);
  assert.match(on, /Bỏ khỏi danh mục &quot;Tôi &quot;chọn&quot;&quot;/);
  const off = Watchlist.star('HOSE:"X');
  assert.match(off, /aria-pressed="false"/);
  assert.match(off, /data-star="HOSE:&quot;X"/);
});

test("kéo đổi thứ tự: chuyển mã tới vị trí mới, ngoài khoảng thì kẹp về đầu hoặc cuối, mã không có thì bỏ qua", () => {
  fromStorage({ active: "l1", lists: [{ id: "l1", name: "Theo dõi", tickers: ["HOSE:FPT", "HOSE:VCB", "HNX:SHS", "HOSE:GVR"] }] });
  assert.equal(Watchlist.move("hose:gvr", 0), true);
  assert.deepEqual(Watchlist.active.tickers, ["HOSE:GVR", "HOSE:FPT", "HOSE:VCB", "HNX:SHS"]);
  assert.equal(Watchlist.move("HOSE:GVR", 99), true);
  assert.deepEqual(Watchlist.active.tickers, ["HOSE:FPT", "HOSE:VCB", "HNX:SHS", "HOSE:GVR"]);
  assert.equal(Watchlist.move("HOSE:VCB", -3), true);
  assert.deepEqual(Watchlist.active.tickers, ["HOSE:VCB", "HOSE:FPT", "HNX:SHS", "HOSE:GVR"]);
  assert.equal(Watchlist.move("HOSE:VCB", 0), false); // đứng yên
  assert.equal(Watchlist.move("HOSE:XXX", 1), false);
  assert.deepEqual(JSON.parse(store.get(KEY)).lists[0].tickers, ["HOSE:VCB", "HOSE:FPT", "HNX:SHS", "HOSE:GVR"]);
});
