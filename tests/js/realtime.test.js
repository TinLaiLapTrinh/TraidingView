/* Test giá realtime (realtime.js): đè giá DNSE lên số liệu TradingView. Chạy: node --test "tests/js/*.test.js" */

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

/* Nạp realtime.js trong môi trường trình duyệt tối thiểu; EventSource giả giữ lại để bắn sự kiện "quote". */
function load() {
  const sources = [];
  class FakeEventSource {
    constructor(url) {
      this.url = url;
      this.handlers = {};
      sources.push(this);
    }
    addEventListener(type, fn) { this.handlers[type] = fn; }
    close() { this.closed = true; }
    emit(type, data) { this.handlers[type]({ data: JSON.stringify(data) }); }
  }
  const ctx = vm.createContext({
    window: { REALTIME: { enabled: true, exchanges: ["HOSE", "HNX", "UPCOM"] } },
    document: { getElementById: () => null },
    EventSource: FakeEventSource,
    queueMicrotask,
    setTimeout,
    clearTimeout,
    URLSearchParams,
    isNum: (v) => typeof v === "number" && Number.isFinite(v),
    changeClass: (v) => (!v ? "flat" : v > 0 ? "up" : "down"),
  });
  const code = fs.readFileSync(path.join(__dirname, "../../app/static/js/realtime.js"), "utf8");
  vm.runInContext(`${code}\nglobalThis.Realtime = Realtime;`, ctx);
  return { Realtime: ctx.Realtime, sources };
}

// Số liệu TradingView của FPT lúc 2 giờ sáng 25/12/2026: phiên 24/12 đóng cửa 45.500, giảm 1.850 so với tham chiếu 47.350.
const TV_ROW = { ticker: "HOSE:FPT", price: 45500, change: -1850, change_pct: -3.91, volume: 9515869 };

test("trong phiên: đè giá, thay đổi, tham chiếu, trần, sàn của DNSE", async () => {
  const { Realtime, sources } = load();
  Realtime.watch(["HOSE:FPT"]);
  await Promise.resolve();
  sources[0].emit("quote", { ticker: "HOSE:FPT", price: 46000, change: 500, change_pct: 1.1, volume: 100, value: 4.6e6, ref: 45500, ceiling: 48650, floor: 42350 });
  const out = Realtime.overlay(TV_ROW);
  assert.equal(out.price, 46000);
  assert.equal(out.change, 500);
  assert.deepEqual([out.ref, out.ceiling, out.floor], [45500, 48650, 42350]);
});

test("DNSE đã sang ngày mới mà chưa khớp lệnh: giữ nguyên phiên trước, không lấy tham chiếu, trần, sàn của ngày mới", async () => {
  const { Realtime, sources } = load();
  Realtime.watch(["HOSE:FPT"]);
  await Promise.resolve();
  // Đo thật 25/12/2026 02:51: giá, khối lượng của phiên 24/12; tham chiếu, trần, sàn của ngày 25/12; change = null (dnse.build_quote).
  sources[0].emit("quote", {
    ticker: "HOSE:FPT", price: 45500, open: 47100, high: 47600, low: 45500, volume: 7456900, value: 350220110000,
    ref: 45500, ceiling: 48650, floor: 42350, change: null, change_pct: null,
  });
  const out = Realtime.overlay(TV_ROW);
  assert.equal(out.price, 45500);
  assert.equal(out.volume, 7456900); // khối lượng khớp lệnh của DNSE
  assert.equal(out.change, -1850); // thay đổi của phiên 24/12, không phải 0 so với tham chiếu ngày mới
  assert.equal(out.ref, undefined);
  assert.equal(out.ceiling, undefined);
  assert.equal(out.floor, undefined);
});

test("đầu trang và danh mục Theo dõi dùng chung một luồng; quá 50 mã thì ưu tiên mã của đầu trang", async () => {
  const { Realtime, sources } = load();
  const symbolsOf = (es) => new URL(es.url, "http://x").searchParams.get("symbols").split(",");
  Realtime.watch(["HOSE:FPT"]);
  Realtime.watch(["HOSE:VCB", "HNX:SHS", "HOSE:FPT", "NASDAQ:AAPL"], "watchlist");
  await Promise.resolve();
  assert.equal(sources.length, 1); // hai lần gọi liền nhau: mở luồng một lần
  assert.deepEqual(symbolsOf(sources[0]), ["HNX:SHS", "HOSE:FPT", "HOSE:VCB"]); // mã sàn nước ngoài bỏ qua
  Realtime.watch([], "watchlist");
  await Promise.resolve();
  assert.deepEqual(symbolsOf(sources.at(-1)), ["HOSE:FPT"]); // đóng Theo dõi: đầu trang vẫn có giá
  const many = Array.from({ length: 60 }, (_, i) => `HOSE:M${String(i).padStart(2, "0")}`);
  Realtime.watch(many, "watchlist");
  Realtime.watch(["HNX:ZZZ"]);
  await Promise.resolve();
  const got = symbolsOf(sources.at(-1));
  assert.equal(got.length, 50);
  assert.ok(got.includes("HNX:ZZZ"));
});

test("bảng giá bấm liên tục: lần đầu mở ngay, sau đó chỉ mở lại một lần khi đã ngừng bấm", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { Realtime, sources } = load();
  Realtime.watch(["HOSE:A"], "page", 1500);
  await Promise.resolve();
  assert.equal(sources.length, 1); // mở trang: không phải chờ
  for (const s of ["HOSE:B", "HOSE:C", "HOSE:D"]) {
    Realtime.watch([s], "page", 1500);
    t.mock.timers.tick(1000);
  }
  assert.equal(sources.length, 1);
  assert.ok(!sources[0].closed); // trong lúc chờ vẫn giữ luồng cũ
  t.mock.timers.tick(500);
  assert.equal(sources.length, 2);
  assert.ok(sources[0].closed && sources[1].url.includes("HOSE%3AD"));
});

test("bấm sang rồi quay về danh sách cũ trong lúc chờ: không mở lại luồng", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { Realtime, sources } = load();
  Realtime.watch(["HOSE:A"], "page", 1500);
  await Promise.resolve();
  Realtime.watch(["HOSE:B"], "page", 1500);
  Realtime.watch(["HOSE:A"], "page", 1500);
  t.mock.timers.tick(5000);
  assert.equal(sources.length, 1);
  assert.ok(!sources[0].closed);
});
