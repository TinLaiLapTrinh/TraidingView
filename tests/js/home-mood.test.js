/* Test đồng hồ tâm lý (home-mood.js) và hàm số, biểu đồ của ảnh bản tin (nội dung ảnh: home-report.test.js). Chạy: node --test "tests/js/*.test.js" */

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

test("đồng hồ: kim quay đúng góc của điểm, chỉ cung của vùng hiện tại đậm", () => {
  const zones = [25, 75];
  const at = (v) => /class="needle" style="transform:rotate\(([\d.]+)deg\)"/.exec(MoodCore.dial(v, null, zones))[1];
  assert.equal(at(0), "0"); // nằm ngang bên trái
  assert.equal(at(50), "90"); // chỉ thẳng lên
  assert.equal(at(100), "180"); // nằm ngang bên phải
  assert.equal(at(36.4), "65.5"); // VN30 ngắn hạn phiên 25/12/2026: 36,4 × 1,8
  const on = (v) => [...MoodCore.dial(v, null, zones).matchAll(/class="z-(\w+) on"/g)].map((m) => m[1]);
  assert.deepEqual(on(25), ["fear"]);
  assert.deepEqual(on(36.4), ["neutral"]);
  assert.deepEqual(on(75), ["greed"]);
});

test("đồng hồ: ba cung chia đúng ở ngưỡng vùng", () => {
  // Cung bán kính 82 quanh tâm (100, 100): điểm 25 ở góc 45 độ là (42, 42), điểm 75 đối xứng là (158, 42); khe 0,8 điểm mỗi bên
  const ends = [...MoodCore.dial(50, null, [25, 75]).matchAll(/class="z-\w+(?: on)?" d="M([\d.]+) ([\d.]+)A82 82 0 0 1 ([\d.]+) ([\d.]+)"/g)].map((m) => m.slice(1).map(Number));
  assert.equal(ends.length, 3);
  assert.deepEqual(ends[0].slice(0, 2), [18, 100]);
  assert.deepEqual(ends[2].slice(2), [182, 100]);
  for (const [x, y] of [ends[0].slice(2), ends[1].slice(0, 2)]) assert.ok(Math.hypot(x - 42, y - 42) < 2.2, `${x}, ${y} sát ngưỡng 25`);
  for (const [x, y] of [ends[1].slice(2), ends[2].slice(0, 2)]) assert.ok(Math.hypot(x - 158, y - 42) < 2.2, `${x}, ${y} sát ngưỡng 75`);
});

test("đồng hồ: phiên trước gần trùng thì không vẽ vạch; ngoài 0–100 thì kẹp lại; thiếu điểm thì không có kim", () => {
  const zones = [25, 75];
  assert.ok(MoodCore.dial(41.7, 33.3, zones).includes('class="was"'));
  assert.ok(MoodCore.dial(41.7, 33.3, zones).includes('aria-label="điểm 41,7, phiên trước 33,3"'));
  assert.ok(!MoodCore.dial(45.8, 45.5, zones).includes('class="was"'));
  assert.ok(MoodCore.dial(130, -4, zones).includes("rotate(180deg)"));
  for (const missing of [null, undefined, NaN]) {
    const none = MoodCore.dial(missing, 40, zones);
    assert.ok(none.includes("hm-dial none") && none.includes("chưa có điểm"));
    assert.ok(!none.includes("needle") && !none.includes('class="was"') && !none.includes(" on"));
  }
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
