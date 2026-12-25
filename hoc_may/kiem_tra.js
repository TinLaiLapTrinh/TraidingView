/* Bước 4 của học máy dự phóng: đo lại mô hình đang dùng trên các phiên SAU ngày nó học xong (dữ liệu nó chưa thấy).
 *
 * Chạy từ thư mục gốc dự án, sau khi xuất nến mới và dựng lại bảng (bước 1, 2):  node hoc_may/kiem_tra.js [thư mục bảng]
 *
 * Phiên chỉ được tính khi đã có đủ 10 phiên sau đó để biết đúng sai. "Tin cao" tính như trên biểu đồ: qua ngưỡng và không bị bộ lọc
 * khung lớn chặn (HocMay.blocked). Nhóm tin cao tụt dưới WARN_PCT/100 (từ MIN_STRONG lần báo)
 * hoặc mô hình cũ quá STALE_DAYS ngày thì in lời nhắc huấn luyện lại (bước 3). Lệnh không tự sửa mô hình.
 */
"use strict";
const fs = require("node:fs");
const path = require("node:path");

const ROOT = path.join(__dirname, "..");
const MODEL = path.join(ROOT, "app", "static", "js", "indicators", "hoc-may-model.js");
const WARN_PCT = 60; // mục tiêu 65/100; tụt dưới 60 thì đã xa mức đo lúc huấn luyện (hòa vốn sau phí khoảng 56–57 với ATR ~3%)
const MIN_STRONG = 100; // ít lần báo hơn thì con số còn dao động mạnh, chưa kết luận
const STALE_DAYS = 45; // khoảng hai tháng giao dịch

function main() {
  const dir = path.resolve(process.argv[2] || path.join(__dirname, "du_lieu"));
  require(path.join(ROOT, "app", "static", "js", "indicators", "core.js"));
  const HM = require(path.join(ROOT, "app", "static", "js", "indicators", "hoc-may.js"));
  const model = require(MODEL);
  const meta = JSON.parse(fs.readFileSync(path.join(dir, "bang.json"), "utf8"));
  const buf = fs.readFileSync(path.join(dir, "bang.bin"));
  const X = new Float64Array(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.length));
  const F = meta.features.length;
  if (meta.features.join() !== model.features.join()) throw new Error("Bảng đặc trưng khác cột với mô hình: huấn luyện lại (bước 3)");
  if (model.gate && (!meta.market || !meta.weekCloud)) throw new Error("Bảng chưa có cột bộ lọc khung lớn: chạy lại hoc_may/dac_trung.js");
  const after = Date.parse(model.trainedTo) / 1000;
  let n = 0;
  let ok = 0;
  let sn = 0;
  let sok = 0;
  let last = 0;
  for (let i = 0; i < meta.time.length; i++) {
    last = Math.max(last, meta.time[i]);
    if (meta.time[i] <= after || meta.first[i] === null) continue;
    const x = Array.from(X.subarray(i * F, (i + 1) * F), (v) => (Number.isNaN(v) ? null : v));
    const p = HM.probability(model, x);
    const hit = meta.first[i] === (p >= 0.5 ? 1 : -1);
    n++;
    if (hit) ok++;
    const gate = model.gate ? HM.blocked(p >= 0.5 ? 1 : -1, { market: meta.market[i], weekCloud: meta.weekCloud[i] }) : null;
    if (!gate && Math.abs(p - 0.5) >= model.tier.edge) {
      sn++;
      if (hit) sok++;
    }
  }
  const pct = (a, b) => (b ? `${((100 * a) / b).toFixed(1)}/100` : "—");
  const m = model.measured;
  console.log(`Mô hình học tới ${model.trainedTo} (dựng ${model.built}); dữ liệu tới ${new Date(last * 1000).toISOString().slice(0, 10)}`);
  console.log(`Lúc huấn luyện đo được: tin cao ${m.strong.dev.pct}/100 (${m.devYears}), ${m.strong.check.pct}/100 (${m.checkYears})`);
  console.log(`Sau ngày học: ${n} phiên đã biết kết quả; mọi phiên đúng ${pct(ok, n)}; tin cao ${sn} lần, đúng ${pct(sok, sn)}`);
  const age = (Date.now() / 1000 - after) / 86400;
  if (sn >= MIN_STRONG && (100 * sok) / sn < WARN_PCT) console.log(`→ Nhóm tin cao dưới ${WARN_PCT}/100: nên huấn luyện lại (node hoc_may/huan_luyen.js).`);
  else if (age > STALE_DAYS) console.log(`→ Mô hình đã ${Math.round(age)} ngày: nên xuất nến mới và huấn luyện lại.`);
  else if (sn < MIN_STRONG) console.log(`→ Chưa đủ ${MIN_STRONG} lần báo tin cao sau ngày học để kết luận.`);
  else console.log("→ Mô hình vẫn giữ được mức đã đo.");
}

main();
