/* Bước 3 của học máy dự phóng: đo ngoài mẫu từng giai đoạn rồi huấn luyện mô hình cuối, ghi ra app/static/js/indicators/hoc-may-model.js.
 *
 * Chạy từ thư mục gốc dự án:  node --max-old-space-size=3000 hoc_may/huan_luyen.js [thư mục bảng]   (mặc định hoc_may/du_lieu)
 *   Thêm --chi-du-doan: chỉ đo ngoài mẫu và ghi du_doan.json (cho trang backtest), không học và không ghi đè mô hình cuối.
 * Lần nào cũng ghi [thư mục bảng]/du_doan.json: số đoán ngoài mẫu từng phiên, để ichimoku_forecast/mo_phong_backtest.py ghép học máy
 *   vào mức tin của Dự đoán AI mà không nhìn trước tương lai (mô hình cuối đã học cả những phiên đó nên không dùng được cho quá khứ).
 *
 * Câu hỏi: trong 10 phiên tới giá chạm +1 ATR trước (1) hay −1 ATR trước (0). Phiên không chạm bên nào hoặc chạm cả hai trong
 *   một nến không dùng để học; lúc đo vẫn tính là đoán sai, vì người dùng hỏi "đúng bao nhiêu lần trên 100 lần báo".
 * Mô hình: trung bình xác suất của cây tăng cường (GBM, BAG bộ cây khác hạt giống) và hồi quy logistic. Mọi phương pháp
 *   (Ichimoku, Wyckoff, Price Action, Fibonacci, 6 nhóm chỉ báo, dòng tiền nến + khối lượng) là cột ngang hàng, mô hình tự cân.
 * Bộ lọc khung lớn (HocMay.blocked): không báo lên khi VNINDEX đang giảm, không báo xuống khi VNINDEX đang tăng, không báo
 *   ngược mây Ichimoku khung Tuần. Chọn ngày 25/12/2026 trên 2018–2024 (Kaizen, xem hoc-may.js).
 *
 * Cách đo (walk-forward): mỗi giai đoạn REFIT_MONTHS tháng đoán bằng mô hình chỉ học các phiên trước đầu giai đoạn − PURGE_DAYS,
 *   nên mọi con số là ngoài mẫu. Ngưỡng "tin cao": trong SHARES (phần trăm trên TOÀN BỘ phiên đo, tức số lần báo), lấy mức
 *   nhiều lần báo nhất mà các năm đo (trừ CHECK_YEARS năm cuối) đúng ≥ TARGET_PCT/100 gộp chung và không năm nào (từ MIN_YEAR_N
 *   lần báo) dưới MIN_YEAR_PCT/100. Các năm cuối báo riêng (kiểm), là phần ngưỡng chưa thấy. Ô trên biểu đồ ghi hai con số này.
 */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const ml = require("./lib.js");

const ROOT = path.join(__dirname, "..");
const JS = path.join(ROOT, "app", "static", "js", "indicators");
const OUT = path.join(JS, "hoc-may-model.js");
const FIRST_TEST = 2018; // các năm trước đó chỉ để học (dữ liệu từ 2014)
const PURGE_DAYS = 30; // bỏ phiên sát ranh giới: nhãn của chúng nhìn 10 phiên sang phía bên kia
const REFIT_MONTHS = 3; // học lại mỗi quý khi đo (2018–2024: nhóm 2% đúng 67,8 so với 64,7 khi học lại mỗi năm); dùng thật cũng phải học lại ≤ 3 tháng
const CHECK_YEARS = 2; // các năm cuối không dùng để đặt ngưỡng, báo riêng
const TARGET_PCT = 65; // người dùng yêu cầu tối thiểu 65/100
const MIN_YEAR_PCT = 60; // không chọn ngưỡng có năm tụt sâu: chậm mà chính xác đều qua các năm
const MIN_YEAR_N = 30; // năm ít lần báo hơn thì con số còn dao động mạnh, không xét
const SHARES = [0.0025, 0.005, 0.01, 0.02, 0.03, 0.05];
const GATE = true; // bộ lọc khung lớn
const BAG = 1; // số bộ cây GBM (hạt giống seed + 7919·k)
const GBM = { rounds: 300, lr: 0.05, depth: 3, lambda: 10, minH: 100, sub: 0.5, seed: 1 };
const LAMBDA = 1; // phạt L2 của logistic
const ONLY_OOS = process.argv.includes("--chi-du-doan");

function loadTable(dir) {
  const meta = JSON.parse(fs.readFileSync(path.join(dir, "bang.json"), "utf8"));
  const buf = fs.readFileSync(path.join(dir, "bang.bin"));
  const X = new Float64Array(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.length));
  const N = meta.time.length;
  const F = meta.features.length;
  if (X.length !== N * F) throw new Error("bang.bin và bang.json không khớp: chạy lại hoc_may/dac_trung.js");
  if (GATE && (!meta.market || !meta.weekCloud)) throw new Error("Bảng chưa có cột bộ lọc khung lớn: chạy lại hoc_may/dac_trung.js");
  const year = meta.time.map((t) => new Date(t * 1000).getUTCFullYear());
  return { meta, M: { X, N, F }, year };
}

const yOf = (first) => (first === 1 ? 1 : first === -1 ? 0 : null);
const right = (first, p) => first === (p >= 0.5 ? 1 : -1);
const pct = (a, n) => (n ? +((100 * a) / n).toFixed(1) : null);
const day = (t) => new Date(t * 1000).toISOString().slice(0, 10);
const maxOf = (list) => list.reduce((a, b) => (b > a ? b : a), -Infinity); // Math.max(...) tràn ngăn xếp với vài trăm nghìn số

function fit(M, Y, idx) {
  const gbms = [];
  for (let b = 0; b < BAG; b++) gbms.push(ml.fitGbm(M, Y, idx, { ...GBM, seed: GBM.seed + 7919 * b }));
  const l = ml.fitLogit(M, Y, idx, LAMBDA);
  return {
    gbm: BAG === 1 ? gbms[0].model : gbms.map((g) => g.model),
    logit: l.model,
    predict: (i) => (gbms.reduce((a, g) => a + g.predict(i), 0) / BAG + l.predict(i)) / 2,
  };
}

function main() {
  const dir = path.resolve(process.argv.slice(2).find((a) => !a.startsWith("--")) || path.join(__dirname, "du_lieu"));
  const t0 = Date.now();
  require(path.join(JS, "core.js"));
  const HM = require(path.join(JS, "hoc-may.js"));
  const { meta, M, year } = loadTable(dir);
  if (meta.features.join() !== HM.FEATURES.join()) throw new Error("Bảng đặc trưng khác cột với hoc-may.js: chạy lại hoc_may/dac_trung.js");
  const Y = meta.first.map(yOf);
  const lastYear = maxOf(year.filter((_, i) => meta.first[i] !== null));
  const years = [];
  for (let y = FIRST_TEST; y <= lastYear; y++) years.push(y);
  console.log(`${M.N} phiên, ${meta.symbols.length} mã, ${M.F} cột; đo ngoài mẫu ${FIRST_TEST}–${lastYear}, học lại mỗi ${REFIT_MONTHS} tháng`);

  // 1. Đo ngoài mẫu từng giai đoạn
  const oos = []; // [p, i, năm]
  for (const y of years) {
    for (let mo = 0; mo < 12; mo += REFIT_MONTHS) {
      const from = Date.UTC(y, mo, 1) / 1000;
      const to = Date.UTC(y, mo + REFIT_MONTHS, 1) / 1000;
      const train = [];
      const test = [];
      for (let i = 0; i < M.N; i++) {
        if (meta.time[i] < from - PURGE_DAYS * 86400 && Y[i] !== null) train.push(i);
        else if (meta.time[i] >= from && meta.time[i] < to && meta.first[i] !== null) test.push(i);
      }
      if (!test.length) continue;
      const m = fit(M, Y, train);
      for (const i of test) oos.push([m.predict(i), i, y]);
      console.log(`  ${day(from)}: học ${train.length}, đo ${test.length} (${((Date.now() - t0) / 1000).toFixed(0)} giây)`);
    }
  }

  // 2. Bộ lọc khung lớn, rồi ngưỡng tin cao trên các năm không phải năm kiểm
  const blockedAt = (p, i) => (GATE ? HM.blocked(p >= 0.5 ? 1 : -1, { market: meta.market[i], weekCloud: meta.weekCloud[i] }) : null);
  const checkFrom = lastYear - CHECK_YEARS + 1;
  const dev = oos.filter((o) => o[2] < checkFrom);
  const check = oos.filter((o) => o[2] >= checkFrom);
  const conf = ([p]) => Math.abs(p - 0.5);
  const tally = (list) => {
    let ok = 0;
    for (const [p, i] of list) if (right(meta.first[i], p)) ok++;
    return { n: list.length, right: ok, pct: pct(ok, list.length) };
  };
  const yearsOf = (list) => {
    const by = {};
    for (const o of list) (by[o[2]] = by[o[2]] || []).push(o);
    return by;
  };
  const passed = dev.filter(([p, i]) => !blockedAt(p, i)).sort((a, b) => conf(b) - conf(a));
  const grid = SHARES.filter((share) => Math.round(share * dev.length) > 0).map((share) => {
    const k = Math.min(passed.length, Math.round(share * dev.length));
    const top = passed.slice(0, k);
    const ys = Object.values(yearsOf(top)).filter((l) => l.length >= MIN_YEAR_N).map((l) => tally(l).pct);
    return { share, edge: +conf(top[k - 1]).toFixed(4), ...tally(top), worst: ys.length ? Math.min(...ys) : null };
  });
  const fits = grid.filter((g) => g.pct >= TARGET_PCT && (g.worst === null || g.worst >= MIN_YEAR_PCT));
  const pick = fits.length ? fits[fits.length - 1] : grid.reduce((a, b) => (b.pct > a.pct ? b : a));
  const edge = pick.edge;
  console.log(`\nChọn ngưỡng trên ${FIRST_TEST}–${checkFrom - 1} (sau bộ lọc khung lớn; % lần báo tính trên mọi phiên đo):`);
  for (const g of grid) console.log(`  ${String(g.share * 100).padStart(4)}%: |p − 0,5| ≥ ${g.edge}, ${g.n} lần, đúng ${g.pct}/100, năm thấp nhất ${g.worst ?? "—"}${g === pick ? "  ← chọn" : ""}`);
  if (!fits.length) console.log(`→ Không mức nào đạt ${TARGET_PCT}/100 với mọi năm ≥ ${MIN_YEAR_PCT}: lấy mức đúng cao nhất, ô trên biểu đồ ghi đúng số đo.`);

  // 3. Đúng / sai
  const strong = (list) => list.filter((o) => conf(o) >= edge && !blockedAt(o[0], o[1]));
  const stopped = (list) => list.filter((o) => conf(o) >= edge && blockedAt(o[0], o[1]));
  const aucOf = (list) => {
    const keep = list.filter(([, i]) => Y[i] !== null);
    return +ml.auc(keep.map(([p]) => p), keep.map(([, i]) => Y[i])).toFixed(4);
  };
  const byYear = {};
  const oosByYear = yearsOf(oos);
  for (const y of years) {
    const list = oosByYear[y] || [];
    byYear[y] = { all: tally(list), strong: tally(strong(list)), blocked: tally(stopped(list)) };
  }
  const measured = {
    share: pick.share,
    edge,
    target: TARGET_PCT,
    gate: GATE,
    refitMonths: REFIT_MONTHS,
    bag: BAG,
    devYears: `${FIRST_TEST}–${checkFrom - 1}`,
    checkYears: `${checkFrom}–${lastYear}`,
    all: { dev: tally(dev), check: tally(check) },
    strong: { dev: tally(strong(dev)), check: tally(strong(check)) },
    blocked: { dev: tally(stopped(dev)), check: tally(stopped(check)) },
    auc: { dev: aucOf(dev), check: aucOf(check) },
    grid,
    byYear,
  };
  console.log(`\nNgưỡng tin cao |p − 0,5| ≥ ${edge}`);
  console.log("năm   | mọi phiên        | tin cao          | tự tin nhưng bị bộ lọc chặn");
  for (const y of years) {
    const r = byYear[y];
    const cell = (t) => `${t.pct ?? "—"}% (${t.n})`.padEnd(16);
    console.log(`${y}  | ${cell(r.all)} | ${cell(r.strong)} | ${cell(r.blocked)}`);
  }
  for (const k of ["dev", "check"]) {
    const span = k === "dev" ? measured.devYears : measured.checkYears;
    console.log(`${span}: mọi phiên ${measured.all[k].pct}%, tin cao ${measured.strong[k].pct}% (${measured.strong[k].n}), bị chặn ${measured.blocked[k].pct}% (${measured.blocked[k].n}), AUC ${measured.auc[k]}`);
  }

  // Số đoán ngoài mẫu từng phiên: mỗi mã [ngày, p, tin cao?]; tin cao như trên biểu đồ (qua ngưỡng, không bị bộ lọc khung lớn chặn)
  const rows = {};
  for (const [p, i] of oos) (rows[meta.symbols[meta.sym[i]]] ||= []).push([day(meta.time[i]), +p.toFixed(4), conf([p]) >= edge && !blockedAt(p, i) ? 1 : 0]);
  for (const list of Object.values(rows)) list.sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));
  const saved = { built: new Date().toISOString().slice(0, 10), h: meta.h, edge, refitMonths: REFIT_MONTHS, purgeDays: PURGE_DAYS, gate: GATE, rows };
  fs.writeFileSync(path.join(dir, "du_doan.json"), JSON.stringify(saved));
  console.log(`\nĐã ghi ${path.relative(ROOT, path.join(dir, "du_doan.json"))}: ${oos.length} phiên ngoài mẫu của ${Object.keys(rows).length} mã`);
  if (ONLY_OOS) return;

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
    gate: GATE,
    tier: { edge, share: pick.share },
    measured,
    gbm: final.gbm,
    logit: final.logit,
  };
  const head = `/* Mô hình học máy dự phóng (hoc-may.js đọc). File SINH TỰ ĐỘNG bởi hoc_may/huan_luyen.js ngày ${model.built}, đừng sửa tay.
 * Học ${all.length} phiên của ${meta.symbols.length} mã thanh khoản tới ${model.trainedTo}. Đo ngoài mẫu: tin cao đúng
 * ${measured.strong.dev.pct}/100 (${measured.devYears}, ${measured.strong.dev.n} lần) và ${measured.strong.check.pct}/100 (${measured.checkYears}, ${measured.strong.check.n} lần); mọi phiên ${measured.all.dev.pct} và ${measured.all.check.pct}.
 */\n`;
  fs.writeFileSync(
    OUT,
    `${head}globalThis.HocMayModel = ${JSON.stringify(model)};\nif (typeof module !== "undefined" && module.exports) module.exports = globalThis.HocMayModel;\n`,
  );
  console.log(`\nĐã ghi ${path.relative(ROOT, OUT)} (${(fs.statSync(OUT).size / 1024).toFixed(0)} KB), học tới ${model.trainedTo}, ${((Date.now() - t0) / 1000).toFixed(0)} giây`);
}

main();
