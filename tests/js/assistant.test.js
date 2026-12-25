/* Test phần lõi của trợ lý AI (assistant-core.js): ngữ cảnh từ biểu đồ và Markdown an toàn. Chạy: node --test "tests/js/*.test.js" */

const test = require("node:test");
const assert = require("node:assert/strict");

const JS = "../../app/static/js/";
require(JS + "indicators/core.js");
for (const name of ["volume", "ichimoku", "ma", "rsi", "macd", "bollinger", "dmi", "mfi", "supertrend"]) require(JS + `indicators/${name}.js`);
const Core = require(JS + "assistant-core.js");
const { TA } = globalThis;

function fakeCandles(n, seed = 11) {
  let s = seed;
  const rnd = () => ((s = (s * 16807) % 2147483647) / 2147483647);
  const out = [];
  let price = 50000;
  for (let i = 0; i < n; i++) {
    const open = price;
    price = Math.max(1000, price + (rnd() - 0.5) * 2000);
    out.push({ time: 1700000000 + i * 86400, open, high: Math.max(open, price) + 300, low: Math.min(open, price) - 300, close: price, volume: 1e6 + i });
  }
  return out;
}

test("snapshot: gửi 250 nến cuối dạng mảng, bỏ nến hỏng, chỉ giữ trường giá realtime cần", () => {
  const candles = fakeCandles(400);
  candles.push({ time: 1, open: null, high: 1, low: 1, close: 1 });
  const v = Core.snapshot({ res: "D", adjusted: false, candles, quote: { price: 98500, ticker: "HOSE:FPT", time: 1700000000000 } });
  assert.equal(v.candles.length, Core.SEND_CANDLES);
  assert.deepEqual(v.candles.at(-1), [candles[399].time, candles[399].open, candles[399].high, candles[399].low, candles[399].close, candles[399].volume]);
  assert.equal(v.adjusted, false);
  assert.deepEqual(v.quote, { price: 98500, time: 1700000000000 });
  assert.equal(Core.snapshot({}).quote, null);
});

test("snapshot: gửi dòng chú thích của Ichimoku dự phóng và của Tổng hợp, bỏ dòng không có nhãn", () => {
  const v = Core.snapshot({
    forecast: [{ label: "Kịch bản ▲ 40%", text: "Kijun" }],
    outlook: [{ label: "Hướng gộp 10 phiên", text: "nghiêng tăng, tổng +3" }, { label: "", text: "bỏ" }, { label: "Vùng vận động", text: 25100 }],
  });
  assert.deepEqual(v.forecast, [{ label: "Kịch bản ▲ 40%", text: "Kijun" }]);
  assert.deepEqual(v.outlook, [{ label: "Hướng gộp 10 phiên", text: "nghiêng tăng, tổng +3" }, { label: "Vùng vận động", text: "25100" }]);
  assert.deepEqual(Core.snapshot({}).outlook, []);
});

test("chỉ báo tại nến cuối trùng công thức của biểu đồ", () => {
  const candles = fakeCandles(300);
  const rows = Core.indicatorRows(candles);
  const get = (name) => rows.find((r) => r.name === name);
  const closes = candles.map((c) => c.close);
  const sma20 = TA.sma(closes, 20);
  assert.equal(get("SMA 20").value, Math.round(sma20.at(-1) * 100) / 100);
  assert.equal(get("SMA 20").prev, Math.round(sma20.at(-2) * 100) / 100);
  const rsi = TA.rsi(closes, 14);
  assert.equal(get("RSI").value, Math.round(rsi.at(-1) * 100) / 100);
  assert.ok(rows.some((r) => r.name.startsWith("MACD") && r.name.endsWith("Signal")));
});

test("mây Ichimoku: giá trị đang nằm ở nến cuối lấy từ 26 nến trước, Chikou bỏ", () => {
  const candles = fakeCandles(200);
  const def = Indicators.get("ichimoku");
  const p = Indicators.normalize(def, {});
  const out = def.compute(candles, p, {});
  const rows = Core.indicatorRows(candles);
  const now = rows.find((r) => r.name.includes("Senkou A") && r.name.endsWith("tại nến cuối"));
  const ahead = rows.find((r) => r.name.includes("Senkou A") && r.name.includes("nến tới"));
  assert.equal(now.value, Math.round(out.senkouA[199 - p.shift] * 100) / 100);
  assert.equal(ahead.value, Math.round(out.senkouA[199] * 100) / 100);
  assert.ok(!rows.some((r) => r.name.includes("Chikou")));
});

test("ít nến: chỉ báo chưa đủ dữ liệu không có dòng nào, không lỗi", () => {
  const rows = Core.indicatorRows(fakeCandles(10));
  assert.ok(!rows.some((r) => r.name === "SMA 200"));
  assert.deepEqual(Core.indicatorRows([]), []);
});

test("markdown: thoát HTML, không chạy được thẻ lạ", () => {
  const html = Core.markdown('<img src=x onerror="alert(1)"> **đậm** <script>x</script>');
  assert.ok(!html.includes("<img") && !html.includes("<script"));
  assert.ok(html.includes("&lt;img") && html.includes("<strong>đậm</strong>"));
});

test("markdown: tiêu đề, danh sách, bảng, code, nghiêng", () => {
  const html = Core.markdown([
    "### Xu hướng",
    "- Giá trên **SMA 20**",
    "  - mục con",
    "1. Một",
    "2. Hai",
    "",
    "| Mức | Giá |",
    "|---|---|",
    "| Hỗ trợ | 98.000 |",
    "",
    "Dùng `RSI` và *thận trọng*.",
  ].join("\n"));
  assert.ok(html.includes("<h5>Xu hướng</h5>"));
  assert.ok(html.includes("<ul><li>Giá trên <strong>SMA 20</strong></li><li class=\"sub\">mục con</li></ul>"));
  assert.ok(html.includes("<ol><li>Một</li><li>Hai</li></ol>"));
  assert.ok(html.includes("<th>Mức</th>") && html.includes("<td>98.000</td>"));
  assert.ok(html.includes("<code>RSI</code>") && html.includes("<em>thận trọng</em>"));
});

test("markdown: danh sách đánh số bắt đầu khác 1 giữ số", () => {
  assert.ok(Core.markdown("3. Ba\n4. Bốn").startsWith('<ol start="3">'));
});
