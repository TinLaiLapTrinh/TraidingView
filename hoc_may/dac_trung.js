/* Bước 2 của học máy dự phóng: dựng bảng đặc trưng từ nến đã xuất (xuat_nen.py), dùng đúng hoc-may.js mà trình duyệt dùng.
 *
 * Chạy từ thư mục gốc dự án:  node hoc_may/dac_trung.js [thư mục nến] [số luồng]
 *   mặc định hoc_may/du_lieu, 4 luồng (máy ít RAM thì giảm). 120 mã mất khoảng 10 phút.
 * Ra: <thư mục>/bang.bin (Float64, N × F, thiếu số là NaN) và <thư mục>/bang.json (tên cột, thời gian, giá, ATR, nhãn, mã).
 *
 * Mẫu: mỗi phiên từ FROM của mỗi mã, đủ MIN_BARS nến trước đó, giá trị giao dịch trung bình 20 phiên ≥ MIN_VALUE.
 * Nhãn (first): trong H phiên sau, giá chạm +1 ATR trước (1), chạm −1 ATR trước (−1), không chạm (0), cùng một nến chạm cả hai (2),
 *   chưa đủ H phiên (null). ATR là Wilder 14 của phiên đó, mốc là giá đóng cửa phiên đó.
 * Bộ lọc khung lớn (market, weekCloud): HocMay.frames của phiên đó, bộ huấn luyện và kiem_tra.js dùng như trình duyệt.
 */
"use strict";
const { Worker, isMainThread, parentPort, workerData } = require("node:worker_threads");
const fs = require("node:fs");
const path = require("node:path");

const ROOT = path.join(__dirname, "..");
const JS = path.join(ROOT, "app", "static", "js");
const FROM = Date.UTC(2014, 0, 1) / 1000;
const MIN_VALUE = 5e9; // đồng/phiên: bỏ phiên mã còn kém thanh khoản (giá nhảy cóc, ATR không đại diện)
const INDICATORS = ["core", "ichimoku", "rsi", "mfi", "macd", "bollinger", "dmi", "aroon", "psy", "ulcer", "bachtuoc", "supertrend",
  "rvgi", "vortex", "correlation", "ma", "tong-hop", "ichimoku-forecast", "hoc-may"];

function loadModules() {
  for (const name of INDICATORS) require(path.join(JS, "indicators", `${name}.js`));
  return globalThis.HocMay;
}

/* VNINDEX ghép theo phiên của mã, như ctx.closes của biểu đồ: phiên thiếu là null. */
function alignMarket(c, market) {
  const at = new Map(market.map((x) => [x.time, x.close]));
  return c.map((x) => at.get(x.time) ?? null);
}

function labelOf(c, t, atr, H) {
  if (t + H >= c.length) return null;
  const P = c[t].close;
  for (let h = 1; h <= H; h++) {
    const b = c[t + h];
    const up = b.high >= P + atr;
    const down = b.low <= P - atr;
    if (up && down) return 2;
    if (up) return 1;
    if (down) return -1;
  }
  return 0;
}

function runSymbol(HM, file, market) {
  const c = JSON.parse(fs.readFileSync(file, "utf8"));
  const pre = HM.prepare(c, alignMarket(c, market));
  const rows = [];
  let value = 0;
  for (let t = 0; t < c.length; t++) {
    value += c[t].close * c[t].volume;
    if (t >= 20) value -= c[t - 20].close * c[t - 20].volume;
    if (t < HM.MIN_BARS || c[t].time < FROM || value / 20 < MIN_VALUE) continue;
    const x = HM.features(c, pre, t, HM.forecastAt(c, t));
    if (!x) continue;
    const f = HM.frames(c, pre, t);
    rows.push({ time: c[t].time, close: c[t].close, atr: pre.atr[t], first: labelOf(c, t, pre.atr[t], HM.H), market: f.market, weekCloud: f.weekCloud, x });
  }
  return rows;
}

if (isMainThread) {
  const dir = path.resolve(process.argv[2] || path.join(__dirname, "du_lieu"));
  const threads = Math.max(1, Number(process.argv[3]) || 4);
  const files = fs.readdirSync(dir).filter((f) => f.endsWith(".json") && !f.startsWith("_") && f !== "bang.json").sort();
  if (!files.length) throw new Error(`Không có file nến trong ${dir}: chạy hoc_may/xuat_nen.py trước`);
  const HM = loadModules();
  const F = HM.FEATURES.length;
  const parts = new Map();
  let next = 0;
  let done = 0;
  const t0 = Date.now();
  console.log(`${files.length} mã, ${threads} luồng`);
  const finish = () => {
    const meta = { features: HM.FEATURES, h: HM.H, symbols: [], time: [], close: [], atr: [], first: [], sym: [], market: [], weekCloud: [] };
    const blocks = [];
    files.forEach((f, k) => {
      const rows = parts.get(f) || [];
      meta.symbols.push(path.basename(f, ".json"));
      for (const r of rows) {
        meta.time.push(r.time);
        meta.close.push(r.close);
        meta.atr.push(+r.atr.toPrecision(8));
        meta.first.push(r.first);
        meta.sym.push(k);
        meta.market.push(r.market ?? null);
        meta.weekCloud.push(r.weekCloud ?? null);
        blocks.push(r.x);
      }
    });
    const X = new Float64Array(blocks.length * F);
    blocks.forEach((x, i) => x.forEach((v, f) => (X[i * F + f] = v === null ? NaN : v)));
    fs.writeFileSync(path.join(dir, "bang.bin"), Buffer.from(X.buffer));
    fs.writeFileSync(path.join(dir, "bang.json"), JSON.stringify(meta));
    console.log(`xong: ${blocks.length} phiên, ${F} cột, ${((Date.now() - t0) / 1000).toFixed(0)} giây → ${dir}`);
  };
  for (let k = 0; k < Math.min(threads, files.length); k++) {
    const w = new Worker(__filename, { workerData: { market: path.join(dir, "_VNINDEX.json") } });
    const feed = () => w.postMessage(next < files.length ? path.join(dir, files[next++]) : null);
    w.on("message", (msg) => {
      if (msg.error) console.log("LỖI", msg.file, msg.error);
      else parts.set(path.basename(msg.file), msg.rows);
      done++;
      if (done % 10 === 0 || done === files.length) console.log(`${done}/${files.length} mã, ${((Date.now() - t0) / 1000).toFixed(0)} giây`);
      if (done === files.length) finish();
      feed();
    });
    w.on("error", (e) => console.log("LỖI luồng", e));
    feed();
  }
} else {
  const HM = loadModules();
  const market = fs.existsSync(workerData.market) ? JSON.parse(fs.readFileSync(workerData.market, "utf8")) : [];
  parentPort.on("message", (file) => {
    if (file === null) return process.exit(0);
    try {
      parentPort.postMessage({ file, rows: runSymbol(HM, file, market) });
    } catch (e) {
      parentPort.postMessage({ file, error: String(e.stack || e) });
    }
  });
}
