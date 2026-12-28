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
const { MAIN, tabKey, readTabs, chooseTab, patternOf, gather, leave, titles } = require(JS + "chart-tabs.js");
const indicators = require(JS + "chart-indicators.js").store;
const drawings = require(JS + "chart-drawings.js").store;

const tab = (id, ticker, more = {}) => ({ id, ticker, res: "D", raw: false, ...more });
const split = (kind, slots, last = 0) => ({ kind, last, slots: { [kind]: slots } });
/* Tab HPG ba ô Ngày, Tuần, Tháng; tab VIC một ô. */
const desk = () => [
  tab("h", "HOSE:HPG", { split: split("side", ["h", "hw", "hm"], 1) }), tab("hw", "HOSE:HPG", { res: "W", in: "h" }), tab("hm", "HOSE:HPG", { res: "M", in: "h" }),
  tab("v", "HOSE:VIC"),
];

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

test("Đồ thị nhúng đi liền sau đồ thị đầu tab; mất tab thì đứng riêng, không biến mất", () => {
  const [h, hw, hm, v] = desk();
  const state = readTabs({
    active: "hm",
    list: [hw, v, h, { ...hm, split: split("one", ["hm"]) }, tab("lạc", "HOSE:FPT"), tab("x", "HOSE:FPT", { in: "mất" }), tab("y", "HOSE:FPT", { in: "hw" })],
    closed: [{ ...tab("c", "HOSE:MWG", { at: 2 }), charts: [tab("cw", "HOSE:MWG", { res: "W", in: "c" }), tab("h", "HOSE:MWG")] }],
  });
  assert.deepEqual(state.list, [v, h, hw, hm, tab("x", "HOSE:FPT"), tab("y", "HOSE:FPT")]);
  assert.equal(state.active, "hm");
  assert.deepEqual(state.closed, [{ ...tab("c", "HOSE:MWG", { at: 2 }), charts: [tab("cw", "HOSE:MWG", { res: "W", in: "c" })] }]);
  assert.equal(readTabs({ list: [tab("a", "HOSE:VIC", { split: { kind: "side", slots: {} } })] }).list[0].split, undefined);
});

test("Bản lưu cũ: các tab đang chung màn hình gộp thành một tab, tab khác giữ nguyên trên dải", () => {
  const flat = [tab("main", "HOSE:HPG"), tab("w", "HOSE:HPG", { res: "W" }), tab("v", "HOSE:VCB"), tab("m", "HOSE:HPG", { res: "M" })];
  const old = split("side", ["main", "w", "m"]);
  const state = gather({ active: "w", list: flat, closed: [] }, old);
  assert.deepEqual(state.list.map((t) => [t.id, t.in]), [["main", undefined], ["w", "main"], ["m", "main"], ["v", undefined]]);
  assert.equal(state.list[0].split, old);
  assert.equal(state.active, "w");
  assert.deepEqual(gather({ active: "w", list: flat, closed: [] }, null).list, flat); // chưa từng chia màn hình
  assert.equal(flat[1].in, undefined);
});

test("Tách đồ thị khỏi tab: đồ thị đầu tab rời đi thì đồ thị kế tiếp đứng đầu, giữ tên và cách chia", () => {
  const s = { list: desk(), closed: [tab("c", "HOSE:HPG", { in: "h" })] };
  s.list[0].name = "Thép";
  assert.equal(leave(s, "hm"), "h"); // đồ thị nhúng: tab còn lại vẫn là h
  assert.equal(s.list[2].in, undefined);
  assert.equal(leave(s, "h"), "hw");
  const [h, hw] = s.list;
  assert.deepEqual([h.name, h.split, h.in], [undefined, undefined, undefined]);
  assert.deepEqual([hw.name, hw.split.kind, hw.in], ["Thép", "side", undefined]);
  assert.equal(s.closed[0].in, "hw"); // đồ thị đóng từ tab này vẫn mở lại được về đây
});

test("Mở một mã thì vào tab nào", () => {
  const state = { active: "a", list: [tab("a", "HOSE:VIC"), tab("b", "HOSE:HPG"), tab("c", "HOSE:HPG")] };
  assert.equal(chooseTab(state, "HOSE:VIC"), "a");
  assert.equal(chooseTab(state, "HOSE:HPG"), "b"); // đã có tab HPG: vào tab đó
  assert.equal(chooseTab({ ...state, active: "c" }, "HOSE:HPG"), "c"); // hai tab HPG: ưu tiên tab vừa dùng
  assert.equal(chooseTab(state, "HOSE:FPT"), null); // chưa có: thêm tab, tab đang xem không bị thay
  assert.equal(chooseTab(state, "HOSE:HPG", "c"), "c"); // tải lại trang: ở nguyên tab
  assert.equal(chooseTab(state, "HOSE:HPG", "đã đóng"), "b");
  assert.equal(chooseTab(state, "HOSE:HPG", "a"), "b"); // đồ thị cũ đã sang mã khác

  const two = { active: "v", list: desk() };
  assert.equal(chooseTab(two, "HOSE:HPG"), "hw"); // về đúng ô chọn lần trước của tab đó
  two.list[1].ticker = "HOSE:VNINDEX";
  assert.equal(chooseTab(two, "HOSE:HPG"), "h");
  assert.equal(chooseTab(two, "HOSE:VNINDEX"), null); // chỉ là khung phụ để so: không kéo người dùng sang tab HPG
  assert.equal(chooseTab({ ...two, active: "hw" }, "HOSE:VNINDEX"), "hw"); // đang xem chính nó thì ở yên
});

test("Chữ trên tab: hai tab giống nhau được đánh số, tab có tên thì hiện tên", () => {
  const label = (res) => ({ 240: "4h" })[res] || res;
  const list = [tab("a", "HOSE:VIC"), tab("b", "HOSE:VIC"), tab("c", "HOSE:VIC", { res: "240" }), tab("d", "HOSE:VIC", { name: "Dài hạn" }), tab("e", "HOSE:VIC")];
  assert.deepEqual(titles(list, label), [
    { name: "VIC", note: "D" }, { name: "VIC", note: "D (2)" }, { name: "VIC", note: "4h" },
    { name: "Dài hạn", note: "VIC D" }, { name: "VIC", note: "D (3)" },
  ]);
});

test("Dải tab: mỗi tab một dòng, đồ thị nhúng chỉ góp khung thời gian hoặc mã vào dòng đó", () => {
  const list = desk();
  const notes = () => titles(list, (res) => res).map((t) => `${t.name} ${t.note}`);
  assert.deepEqual(notes(), ["HPG D·W·M", "VIC D"]);
  list[1].ticker = "HOSE:VNINDEX";
  assert.deepEqual(notes(), ["HPG D·M + VNINDEX", "VIC D"]);
  list[0].split = split("one", ["hm"]); // đang xem một ô: chỉ nói về ô đó
  assert.deepEqual(notes(), ["HPG M", "VIC D"]);
});

test("Tab của mã mới sắp xếp như tab đang mở, trừ khi đó chỉ là một ô vừa tách ra", () => {
  const list = [...desk(), tab("s", "HOSE:SSI"), tab("sw", "HOSE:SSI", { res: "W", in: "s" }), tab("r", "HOSE:SSI", { res: "M" })];
  assert.equal(patternOf(list, "h"), "h");
  assert.equal(patternOf(list, "r"), "s");
  assert.equal(patternOf([tab("a", "HOSE:VIC"), tab("b", "HOSE:HPG")], "a"), "a"); // ai cũng một ô: theo tab đang mở
});

test("Tab của mã mới lấy hình đã vẽ cho mã đó, không lấy hình của mã khác", () => {
  const storage = use(fakeStorage({ "stockboard.drawings.v1.HOSE:FPT": "[1]", "stockboard.drawings.v1@t1.HOSE:HPG": "[2]", "stockboard.drawings.v1@t1.HOSE:VCB": "[3]" }));
  drawings.carry("t1", "t2", "HOSE:FPT", ["main"]); // tab đang mở chưa vẽ FPT, tab đầu tiên thì có
  drawings.carry("t1", "t3", "HOSE:VCB", ["main"]);
  drawings.carry("t1", "t4", "HOSE:MWG", ["main"]);
  assert.deepEqual(drawings.keys("t2"), ["stockboard.drawings.v1@t2.HOSE:FPT"]);
  assert.equal(storage.getItem("stockboard.drawings.v1@t3.HOSE:VCB"), "[3]");
  assert.deepEqual(drawings.keys("t4"), []);
});

test("Tab đầu tiên dùng đúng khóa cũ: chỉ báo, hình vẽ có từ trước không mất", () => {
  assert.equal(tabKey("stockboard.indicators.v3", MAIN), "stockboard.indicators.v3");
  assert.equal(tabKey("stockboard.indicators.v3", "t1"), "stockboard.indicators.v3@t1");
  use(fakeStorage({ "stockboard.drawings.v1.HOSE:VIC": "[1]", "stockboard.drawings.v1@t1.HOSE:VIC": "[2]", "stockboard.drawTools": "{}" }));
  assert.deepEqual(drawings.keys(MAIN), ["stockboard.drawings.v1.HOSE:VIC"]);
  assert.deepEqual(drawings.keys("t1"), ["stockboard.drawings.v1@t1.HOSE:VIC"]);
});

test("Tab trống: không hình vẽ, chỉ báo duy nhất là Khối lượng và đang hiện (giá và khối lượng luôn có sẵn)", () => {
  const storage = use(fakeStorage({ "stockboard.drawings.v1.HOSE:VIC": "[1]" }));
  indicators.blank("t1");
  drawings.blank("t1");
  assert.deepEqual(JSON.parse(storage.getItem("stockboard.indicators.v3@t1")).list, [{ type: "volume" }]);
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

test("Khung phụ: lấy chỉ báo của khung chính, hình vẽ để riêng", () => {
  const storage = use(fakeStorage({ "stockboard.indicators.v3": `{"version":7,"list":[{"type":"rsi"}]}`, "stockboard.drawings.v1.HOSE:VIC": "[1]" }));
  for (const store of [indicators, drawings]) store.beside(MAIN, "t1");
  assert.equal(storage.getItem("stockboard.indicators.v3@t1"), storage.getItem("stockboard.indicators.v3"));
  assert.deepEqual(drawings.keys("t1"), []);
});

test("Hết chỗ lưu thì báo lỗi ra ngoài, không im lặng tạo bản sao thiếu hình", () => {
  use(fakeStorage({ "stockboard.drawings.v1.HOSE:VIC": "[1]", "stockboard.drawings.v1.HOSE:HPG": "[2]" }, 3));
  assert.throws(() => drawings.copy(MAIN, "t1"), /Quota/);
});

test("Thôi bật sẵn Ichimoku dự phóng: gỡ khỏi mọi tab đã lưu, cài đặt của nhóm cất lại, chỉ báo khác và khóa khác để nguyên", () => {
  const forecast = { type: "ichimoku-forecast", params: { ahead: 26 } };
  const grouped = { type: "ichimoku-forecast", params: { ahead: 10 }, item: "ichimoku", lent: null };
  const storage = use(fakeStorage({
    "stockboard.indicators.v3": JSON.stringify({ version: 3, list: [{ type: "volume" }, forecast] }),
    "stockboard.indicators.v3@t2": JSON.stringify({ version: 3, list: [{ type: "volume" }, grouped, { type: "rsi" }], groups: ["trade"], rest: { bb: { type: "bollinger" } } }),
    "stockboard.indicators.v3@t3": JSON.stringify({ version: 3, list: [{ type: "volume" }] }),
    "stockboard.indicators.v3@t4": "{hỏng",
    "stockboard.drawings.v1.HOSE:FPT": JSON.stringify([{ type: "ichimoku-forecast" }]),
  }));
  assert.equal(indicators.forget("ichimoku-forecast"), 2);
  const all = storage.all();
  assert.deepEqual(JSON.parse(all["stockboard.indicators.v3"]).list, [{ type: "volume" }]);
  const t2 = JSON.parse(all["stockboard.indicators.v3@t2"]);
  assert.deepEqual(t2.list, [{ type: "volume" }, { type: "rsi" }]);
  assert.deepEqual(t2.groups, ["trade"]); // nhóm vẫn bật, chỉ Ichimoku tắt
  assert.deepEqual(t2.rest, { bb: { type: "bollinger" }, ichimoku: grouped }); // bật lại nhóm thì còn nguyên tầm 10 nến
  assert.equal(all["stockboard.indicators.v3@t3"], JSON.stringify({ version: 3, list: [{ type: "volume" }] }));
  assert.equal(all["stockboard.indicators.v3@t4"], "{hỏng");
  assert.equal(all["stockboard.drawings.v1.HOSE:FPT"], JSON.stringify([{ type: "ichimoku-forecast" }]));
  assert.equal(indicators.forget("ichimoku-forecast"), 0); // chạy lại không đổi gì
});

test("Nút Ichimoku đồng bộ cả tab: đồ thị đang ẩn được sửa thẳng bản lưu, chỉ đổi đúng các đường đó của Ichimoku dự phóng", () => {
  const forecast = { type: "ichimoku-forecast", params: { ahead: 10 }, styles: { forecast: { visible: true, color: "#fff" }, past: { visible: true } } };
  const storage = use(fakeStorage({
    "stockboard.indicators.v3@t2": JSON.stringify({ version: 10, list: [{ type: "volume" }, forecast], groups: ["trade"] }),
    "stockboard.indicators.v3@t3": JSON.stringify({ version: 10, list: [{ type: "volume" }] }),
    "stockboard.indicators.v3@t4": "{hỏng",
  }));
  const before = storage.all();
  indicators.show("t2", "ichimoku-forecast", ["forecast", "cloudAhead"], false);
  const t2 = JSON.parse(storage.all()["stockboard.indicators.v3@t2"]);
  assert.deepEqual(t2.list[1].styles, { forecast: { visible: false, color: "#fff" }, past: { visible: true }, cloudAhead: { visible: false } });
  assert.deepEqual([t2.list[0], t2.groups, t2.version, t2.list[1].params], [{ type: "volume" }, ["trade"], 10, { ahead: 10 }]);
  // Đồ thị không có Ichimoku dự phóng, bản lưu hỏng hay chưa lưu: để nguyên, không tạo khóa mới.
  for (const tab of ["t3", "t4", "t5"]) indicators.show(tab, "ichimoku-forecast", ["forecast"], false);
  for (const key of ["stockboard.indicators.v3@t3", "stockboard.indicators.v3@t4"]) assert.equal(storage.all()[key], before[key]);
  assert.equal(storage.getItem("stockboard.indicators.v3@t5"), null);
});
