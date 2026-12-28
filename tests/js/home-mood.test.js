/* Test thanh nhiệt tâm lý (home-mood.js) và hàm số, biểu đồ của ảnh bản tin (nội dung ảnh: home-report.test.js). Chạy: node --test "tests/js/*.test.js" */

const test = require("node:test");
const assert = require("node:assert/strict");

const MoodCore = require("../../app/static/js/home-mood.js");
const ReportCore = require("../../app/static/js/home-report.js");

test("vùng theo ngưỡng: bằng ngưỡng tính vào vùng ngoài", () => {
  const zones = [20, 75];
  assert.equal(MoodCore.zoneOf(20, zones), "fear");
  assert.equal(MoodCore.zoneOf(20.1, zones), "neutral");
  assert.equal(MoodCore.zoneOf(75, zones), "greed");
  assert.equal(MoodCore.zoneOf(null, zones), null);
});

test("số phiên đọc từ ghi chú của server", () => {
  // ghi chú thật của /api/home/mood ngày 28/12/2026
  assert.equal(MoodCore.spanOf("% số phiên chỉ số tăng trong 12 phiên gần nhất (Psychological Line)"), 12);
  assert.equal(MoodCore.spanOf("100 − xếp hạng Ulcer Index 14 phiên của chỉ số trong 250 phiên: giá rơi khỏi đỉnh 14 phiên"), 14);
  assert.equal(MoodCore.spanOf("không ghi số"), null);
  assert.equal(MoodCore.spanOf(undefined), null);
});

test("thanh nhiệt: chấm ở điểm nay theo vùng, gạch dọc ở phiên trước, vạch ngưỡng theo vùng", () => {
  const zones = [25, 75];
  const bar = MoodCore.heatBar(41.7, 33.3, zones);
  assert.ok(bar.includes("--a:25%;--b:75%"), "vạch ngưỡng ở 25 và 75");
  assert.ok(bar.includes('class="dot z-neutral" style="left:41.7%"'), "chấm ở 41,7, vùng Trung tính");
  assert.ok(bar.includes('class="was" style="left:33.3%"'), "gạch dọc ở điểm phiên trước");
  assert.ok(bar.includes('aria-label="điểm 41.7, phiên trước 33.3"'));
  assert.ok(MoodCore.heatBar(15, 14, zones).includes("dot z-fear"));
  assert.ok(MoodCore.heatBar(80, null, zones).includes("dot z-greed"));
});

test("thanh nhiệt: phiên trước gần trùng thì không vẽ gạch; ngoài 0–100 thì kẹp lại; thiếu điểm thì không có chấm", () => {
  const zones = [25, 75];
  assert.ok(!MoodCore.heatBar(45.8, 45.8, zones).includes('class="was"'));
  assert.ok(!MoodCore.heatBar(45.8, 45.5, zones).includes('class="was"'));
  assert.ok(MoodCore.heatBar(130, -4, zones).includes('style="left:100%"'));
  assert.ok(MoodCore.heatBar(130, -4, zones).includes('class="was" style="left:0%"'));
  const none = MoodCore.heatBar(null, 40, zones);
  assert.ok(none.includes("hm-heat none") && !none.includes("dot"));
});

test("ngày kiểu ảnh mẫu dd-mm-yyyy", () => {
  assert.equal(MoodCore.dmy("2026-06-22"), "22-06-2026");
  assert.equal(MoodCore.dmy(null), "");
});

test("số kiểu Việt Nam trong ảnh bản tin", () => {
  assert.equal(ReportCore.vn(1234567.891, 2), "1.234.567,89");
  assert.equal(ReportCore.vn(-490.1, 0), "−490");
  assert.equal(ReportCore.vn(-0.04, 1), "0,0"); // làm tròn về 0 thì không mang dấu trừ
  assert.equal(ReportCore.vn(null), "–");
  assert.equal(ReportCore.sv(2.03, 2), "+2,03");
  assert.equal(ReportCore.ty(-490102570470), "−490 tỷ");
  assert.equal(ReportCore.ty(3.4e9), "+3,4 tỷ");
});

test("bước chia trục tròn số", () => {
  assert.equal(ReportCore.niceStep(37), 50);
  assert.equal(ReportCore.niceStep(1800), 2000);
  assert.equal(ReportCore.niceStep(0.7), 1);
});

test("tên file theo ngày phiên", () => {
  assert.equal(ReportCore.fileName({ session: "2026-12-25" }), "Ban_tin_VNINDEX_25122026.png");
});
