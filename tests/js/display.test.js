/* ⚙ Hiển thị của trang biểu đồ (app/static/js/chart-display.js): bảng mục, giá trị hợp lệ, cài đặt gửi thư viện vẽ. */
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");

const Display = require(path.join(__dirname, "../../app/static/js/chart-display.js"));
const { FIELDS, defaults, clean, valid, chart, price, flags } = Display;
const BASE = { background: "#1e222d", text: "#b2b5be", grid: "#2a2e39", border: "#363a45" };

test("Mặc định giữ biểu đồ như khi chưa có bảng hiển thị", () => {
  const c = chart(defaults(), BASE, false);
  assert.equal(c.layout.fontSize, 11);
  assert.deepEqual([c.layout.textColor, c.grid.vertLines.color, c.rightPriceScale.borderColor], [BASE.text, BASE.grid, BASE.border]);
  assert.ok(c.grid.vertLines.visible && c.grid.horzLines.visible && c.rightPriceScale.visible && c.timeScale.visible);
  assert.deepEqual(c.crosshair.vertLine, { color: "#9598a1", style: 3, width: 1, visible: true, labelVisible: true });
  const { candle, other } = price(defaults(), { name: "FPT" });
  assert.equal(other, null);
  assert.deepEqual([candle.upColor, candle.downColor, candle.wickUpColor, candle.borderVisible, candle.title], [Display.UP, Display.DOWN, Display.UP, false, ""]);
  assert.equal(flags(defaults()), "");
});

test("Mỗi mục có khóa riêng, mặc định hợp lệ; bản lưu hỏng thì về mặc định", () => {
  assert.equal(new Set(FIELDS.map((f) => f.key)).size, FIELDS.length);
  for (const f of FIELDS) if (f.type !== "themed") assert.equal(valid(f, f.def), f.def, f.key);
  for (const bad of [null, "x", [], { font: 99, kind: "pie", up: "red", gridV: "có", dark: { text: "#12" }, light: 5 }]) assert.deepEqual(clean(bad), defaults());
  const kept = { ...defaults(), font: 14, kind: "line", mode: 1, dark: { ...defaults().dark, text: "#ffffff" } };
  assert.deepEqual(clean(JSON.parse(JSON.stringify(kept))), kept);
  const font = FIELDS.find((f) => f.key === "font");
  for (const v of ["", null, "abc", 7, 21, 11.5, true]) assert.equal(valid(font, v), undefined);
  assert.equal(valid(font, "12"), 12); // ô nhập, ô chọn của trình duyệt trả về chữ
  assert.equal(valid(FIELDS.find((f) => f.key === "thick"), "-1"), -1);
});

test("Màu chữ, lưới nhớ riêng cho giao diện tối và sáng", () => {
  const cfg = clean({ dark: { text: "#ffffff", grid: "#333333" } });
  assert.equal(chart(cfg, BASE, false).layout.textColor, "#ffffff");
  assert.equal(chart(cfg, BASE, true).layout.textColor, BASE.text);
  assert.equal(chart(cfg, BASE, false, { gridOn: false }).grid.vertLines.visible, false); // "Hiện lưới" ở nút bảng màu đang tắt
});

test("Đường dọc đang khóa thì đường chữ thập dọc không hiện dù cài đặt đang bật", () => {
  const { vertLine, horzLine } = chart(defaults(), BASE, false, { free: false }).crosshair;
  assert.deepEqual([vertLine.visible, vertLine.labelVisible, horzLine.visible], [false, false, true]);
});

test("Nến rỗng: thân tăng trong suốt nhưng nhãn giá vẫn có màu theo nến cuối", () => {
  const cfg = { ...defaults(), kind: "hollow" };
  const up = price(cfg, { rising: true }).candle;
  assert.match(up.upColor, /, 0\)$/);
  assert.deepEqual([up.borderVisible, up.borderUpColor, up.priceLineColor], [true, cfg.up, cfg.up]);
  assert.equal(price(cfg, { rising: false }).candle.priceLineColor, cfg.down);
});

test("Viền, râu cùng màu thân thì bỏ qua màu riêng", () => {
  const cfg = { ...defaults(), up: "#00ff00", wickUp: "#111111", border: true, borderUp: "#222222" };
  assert.deepEqual([price(cfg).candle.wickUpColor, price(cfg).candle.borderUpColor], ["#00ff00", "#00ff00"]);
  assert.deepEqual([price({ ...cfg, same: false }).candle.wickUpColor, price({ ...cfg, same: false }).candle.borderUpColor], ["#111111", "#222222"]);
});

test("Kiểu thanh, đường, vùng: nhãn giá chỉ ở series thay thế, không có hai nhãn", () => {
  for (const kind of ["bar", "line", "area"]) {
    const { candle, other } = price({ ...defaults(), kind, lastName: true }, { name: "FPT" });
    assert.equal(other.kind, kind);
    assert.deepEqual([candle.lastValueVisible, candle.priceLineVisible, candle.wickVisible, candle.title], [false, false, false, ""]);
    assert.deepEqual([other.options.lastValueVisible, other.options.title], [true, "FPT"]);
  }
});

test("Phần chú thích đang tắt được ghi cho CSS", () => {
  assert.equal(flags({ ...defaults(), lgOhlc: false, lgBack: false, lgValues: true }), "no-ohlc no-back values");
});
