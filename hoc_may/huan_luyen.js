/* Bước 3 của học máy dự phóng: đo ngoài mẫu từng năm rồi huấn luyện mô hình cuối, ghi ra app/static/js/indicators/hoc-may-model.js.
 *
 * Chạy từ thư mục gốc dự án:  node hoc_may/huan_luyen.js [thư mục bảng]   (mặc định hoc_may/du_lieu, khoảng 10 phút)
 *
 * Câu hỏi: trong 10 phiên tới giá chạm +1 ATR trước (1) hay −1 ATR trước (0). Phiên không chạm bên nào hoặc chạm cả hai trong
 *   một nến không dùng để học; lúc đo vẫn tính là đoán sai, vì người dùng hỏi "đúng bao nhiêu lần trên 100 lần báo".
 * Mô hình: trung bình xác suất của cây tăng cường (GBM) và hồi quy logistic. Cấu hình chọn ngày 25/12/2026 trên 2018–2024
 *   (25 cấu hình: 5 câu hỏi, 2 bộ cột, GBM / logistic / gộp), kiểm một lần trên 2025–2026; sửa cấu hình thì phải đo lại như vậy.
 *
 * Cách đo (walk-forward): năm Y đoán bằng mô hình chỉ học các phiên trước 01/01/Y − PURGE_DAYS, nên mọi con số là ngoài mẫu.
 *   Ngưỡng "tin cao" là |p − 0,5| của TOP_SHARE phiên tự tin nhất trong các năm đo, trừ CHECK_YEARS năm cuối; các năm cuối đó
 *   báo riêng (kiểm), là phần ngưỡng chưa thấy. Ô trên biểu đồ ghi hai con số này.
 */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const ml = require("./lib.js");

const ROOT = path.join(__dirname, "..");
const OUT = path.join(ROOT, "app", "static", "js", "indicators", "hoc-may-model.js");
const FIRST_TEST = 2018; // các năm trước đó chỉ để học (dữ liệu từ 2014)
const PURGE_DAYS = 30; // bỏ phiên sát ranh giới: nhãn của chúng nhìn 10 phiên sang phía bên kia
const CHECK_YEARS = 2; // các năm cuối không dùng để đặt ngưỡng, báo riêng
const TOP_SHARE = 0.05; // nhóm "tin cao": 5% phiên tự tin nhất (nhóm 5–10% kế tiếp đo chỉ còn 53/100 nên không dùng)
const GBM = { rounds: 300, lr: 0.05, depth: 3, lambda: 10, minH: 100, sub: 0.5, seed: 1 };
const LAMBDA = 1; // phạt L2 của logistic

function loadTable(dir) {
  const meta = JSON.parse(fs.readFileSync(path.join(dir, "bang.json"), "utf8"));
  const buf = fs.readFileSync(path.join(dir, "bang.bin"));
  const X = new Float64Array(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.length));
  const N = meta.time.length;
  const F = meta.features.length;
  if (X.length !== N * F) throw new Error("bang.bin và bang.json không khớp: chạy lại hoc_may/dac_trung.js");
  const year = meta.time.map((t) => new Date(t * 1000).getUTCFullYear());
  return { meta, M: { X, N, F }, year };
}

const yOf = (first) => (first === 1 ? 1 : first === -1 ? 0 : null);
const right = (first, p) => first === (p >= 0.5 ? 1 : -1);
const pct = (a, n) => (n ? +((100 * a) / n).toFixed(1) : null);
const day = (t) => new Date(t * 1000).toISOString().slice(0, 10);
const maxOf = (list) => list.reduce((a, b) => (b > a ? b : a), -Infinity); // Math.max(...) tràn ngăn xếp với vài trăm nghìn số

function fit(M, Y, idx) {
  const g = ml.fitGbm(M, Y, idx, GBM);
  const l = ml.fitLogit(M, Y, idx, LAMBDA);
  return { gbm: g.model, logit: l.model, predict: (i) => (g.predict(i) + l.predict(i)) / 2 };
}

function main() {
  const dir = path.resolve(process.argv[2] || path.join(__dirname, "du_lieu"));
  const t0 = Date.now();
  const { meta, M, year } = loadTable(dir);
  const Y = meta.first.map(yOf);
  const lastYear = maxOf(year.filter((_, i) => meta.first[i] !== null));
  const years = [];
  for (let y = FIRST_TEST; y <= lastYear; y++) years.push(y);
  console.log(`${M.N} phiên, ${meta.symbols.length} mã, ${M.F} cột; đo ngoài mẫu ${FIRST_TEST}–${lastYear}`);

  // 1. Đo ngoài mẫu từng năm
  const oos = []; // [p, i, năm]
  for (const y of years) {
    const start = Date.UTC(y, 0, 1) / 1000 - PURGE_DAYS * 86400;
    const train = [];
    const test = [];
    for (let i = 0; i < M.N; i++) {
      if (meta.time[i] < start && Y[i] !== null) train.push(i);
      else if (year[i] === y && meta.first[i] !== null) test.push(i);
    }
    const m = fit(M, Y, train);
    for (const i of test) oos.push([m.predict(i), i, y]);
    console.log(`  ${y}: học ${train.length}, đo ${test.length} (${((Date.now() - t0) / 1000).toFixed(0)} giây)`);
  }

  // 2. Ngưỡng tin cao trên các năm không phải năm kiểm
  const checkFrom = lastYear - CHECK_YEARS + 1;
  const dev = oos.filter((o) => o[2] < checkFrom);
  const confs = dev.map(([p]) => Math.abs(p - 0.5)).sort((a, b) => b - a);
  const edge = +confs[Math.floor(TOP_SHARE * (confs.length - 1))].toFixed(4);

  // 3. Đúng / sai
  const tally = (list) => {
    let n = 0;
    let ok = 0;
    for (const [p, i] of list) {
      n++;
      if (right(meta.first[i], p)) ok++;
    }
    return { n, right: ok, pct: pct(ok, n) };
  };
  const strong = (list) => list.filter(([p]) => Math.abs(p - 0.5) >= edge);
  const aucOf = (list) => {
    const keep = list.filter(([, i]) => Y[i] !== null);
    return +ml.auc(keep.map(([p]) => p), keep.map(([, i]) => Y[i])).toFixed(4);
  };
  const check = oos.filter((o) => o[2] >= checkFrom);
  const byYear = {};
  for (const y of years) {
    const list = oos.filter((o) => o[2] === y);
    byYear[y] = { all: tally(list), strong: tally(strong(list)) };
  }
  const measured = {
    share: TOP_SHARE,
    edge,
    devYears: `${FIRST_TEST}–${checkFrom - 1}`,
    checkYears: `${checkFrom}–${lastYear}`,
    all: { dev: tally(dev), check: tally(check) },
    strong: { dev: tally(strong(dev)), check: tally(strong(check)) },
    auc: { dev: aucOf(dev), check: aucOf(check) },
    byYear,
  };
  console.log(`\nNgưỡng tin cao |p − 0,5| ≥ ${edge} (top ${TOP_SHARE * 100}% của ${measured.devYears})`);
  console.log("năm   | mọi phiên        | tin cao");
  for (const y of years) {
    const r = byYear[y];
    console.log(`${y}  | ${String(r.all.pct).padEnd(5)}% (${String(r.all.n).padStart(6)}) | ${r.strong.pct ?? "—"}% (${r.strong.n})`);
  }
  console.log(`${measured.devYears}: mọi phiên ${measured.all.dev.pct}%, tin cao ${measured.strong.dev.pct}% (${measured.strong.dev.n}), AUC ${measured.auc.dev}`);
  console.log(`${measured.checkYears}: mọi phiên ${measured.all.check.pct}%, tin cao ${measured.strong.check.pct}% (${measured.strong.check.n}), AUC ${measured.auc.check}`);

  // 4. Mô hình cuối: mọi phiên có nhãn
  const all = [];
  for (let i = 0; i < M.N; i++) if (Y[i] !== null) all.push(i);
  const final = fit(M, Y, all);
  const trainedTo = maxOf(all.map((i) => meta.time[i]));
  const model = {
    target: "Chạm +1 ATR trước −1 ATR trong 10 phiên (khung Ngày)",
    h: meta.h,
    features: meta.features,
    built: new Date().toISOString().slice(0, 10),
    trainedTo: day(trainedTo),
    symbols: meta.symbols.length,
    rows: all.length,
    tier: { edge, share: TOP_SHARE },
    measured,
    gbm: final.gbm,
    logit: final.logit,
  };
  const head = `/* Mô hình học máy dự phóng (hoc-may.js đọc). File SINH TỰ ĐỘNG bởi hoc_may/huan_luyen.js ngày ${model.built}, đừng sửa tay.
 * Học ${all.length} phiên của ${meta.symbols.length} mã thanh khoản tới ${model.trainedTo}. Đo ngoài mẫu: tin cao đúng
 * ${measured.strong.dev.pct}/100 (${measured.devYears}) và ${measured.strong.check.pct}/100 (${measured.checkYears}); mọi phiên ${measured.all.dev.pct} và ${measured.all.check.pct}.
 */\n`;
  fs.writeFileSync(
    OUT,
    `${head}globalThis.HocMayModel = ${JSON.stringify(model)};\nif (typeof module !== "undefined" && module.exports) module.exports = globalThis.HocMayModel;\n`,
  );
  console.log(`\nĐã ghi ${path.relative(ROOT, OUT)} (${(fs.statSync(OUT).size / 1024).toFixed(0)} KB), học tới ${model.trainedTo}, ${((Date.now() - t0) / 1000).toFixed(0)} giây`);
}

main();
