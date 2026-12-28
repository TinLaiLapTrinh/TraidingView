/* Test tab Tài chính của thanh Thông tin (finance-panel.js): định dạng số, mạng nhện, tên file báo cáo. Chạy: node --test "tests/js/*.test.js" */

const test = require("node:test");
const assert = require("node:assert/strict");

const F = require("../../app/static/js/finance-panel.js");

test("số kiểu Việt Nam, thiếu số hiện gạch", () => {
  assert.equal(F.vn(1234.5, 1), "1.234,5");
  assert.equal(F.vn(null), "—");
  assert.equal(F.bn(12345e9), "12.345");
  assert.equal(F.bn(3.42e9), "3,4");
  assert.equal(F.pct(12.34), "12,3%");
  assert.equal(F.pct(5, 1, true), "+5,0%");
});

test("mạng nhện: trục đầu hướng lên, điểm 10 chạm vòng ngoài, thiếu số vẽ ở tâm", () => {
  const pts = F.radarPoints([10, 10, 10, 10, null], 100, 100, 50);
  assert.deepEqual(pts[0].map((v) => Math.round(v)), [100, 50]);
  assert.ok(pts[1][0] > 100, "trục thứ hai bên phải (chiều kim đồng hồ)");
  assert.deepEqual(pts[4], [100, 100]);
  const over = F.radarPoints([15], 0, 0, 10)[0];
  assert.equal(Math.round(over[1]), -10, "quá 10 thì kẹp về 10");
});

test("tên file lấy từ Content-Disposition, kể cả dạng UTF-8", () => {
  assert.equal(F.fileNameOf('attachment; filename="PNJ_Phan_tich_co_ban_25122026.pdf"', "x.pdf"), "PNJ_Phan_tich_co_ban_25122026.pdf");
  assert.equal(F.fileNameOf("attachment; filename*=UTF-8''VCB_Phan_tich_co_ban_25122026.pdf", "x.pdf"), "VCB_Phan_tich_co_ban_25122026.pdf");
  assert.equal(F.fileNameOf(null, "x.pdf"), "x.pdf");
});

test("mạng nhện đủ 5 trục, cột 5 kỳ vẽ cột âm màu riêng", () => {
  const svg = F.radarSvg({ valuation: 7, efficiency: 5, health: 8, rs: 2, flow: null });
  for (const name of ["Định giá", "Hiệu quả", "Sức khỏe TC", "Sức mạnh RS", "Dòng tiền"]) assert.ok(svg.includes(name));
  const bars = F.barsSvg([1e9, -2e9, null, 3e9, 4e9], ["Q4/25", "Q1/26", "Q2/26", "Q3/26", "Q4/26"]);
  assert.equal((bars.match(/class="fp-neg"/g) || []).length, 1);
  assert.equal((bars.match(/<rect/g) || []).length, 4);
  assert.equal(F.barsSvg([null, null], ["a", "b"]), "");
});
