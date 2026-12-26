// Tin tức: giờ đăng kiểu "2 giờ trước" và HTML một bài (app/static/js/news-core.js), dùng chung cho trang Tin tức và thanh bên phải.
const test = require("node:test");
const assert = require("node:assert");
const path = require("node:path");

const { when, fullTime, itemHtml, fold, pageList } = require(path.join(__dirname, "../../app/static/js/news-core.js"));

const vn = (y, m, d, hh = 0, mm = 0) => Date.UTC(y, m - 1, d, hh - 7, mm) / 1000; // unix giây của giờ Việt Nam
const NOW = vn(2026, 12, 26, 21, 0) * 1000;

test("giờ đăng: mới thì đếm phút, giờ; xa hơn ghi hôm nay, hôm qua, ngày", () => {
  assert.strictEqual(when(vn(2026, 12, 26, 20, 59, 30) + 30, NOW), "Vừa xong");
  assert.strictEqual(when(vn(2026, 12, 26, 20, 15), NOW), "45 phút trước");
  assert.strictEqual(when(vn(2026, 12, 26, 18, 30), NOW), "2 giờ trước");
  assert.strictEqual(when(vn(2026, 12, 26, 8, 5), NOW), "Hôm nay 08:05");
  assert.strictEqual(when(vn(2026, 12, 25, 23, 40), NOW), "Hôm qua 23:40");
  assert.strictEqual(when(vn(2026, 12, 12, 9, 4), NOW), "12/12 09:04");
  assert.strictEqual(when(vn(2025, 3, 2, 9, 4), NOW), "02/03/2025");
  assert.strictEqual(when(null, NOW), "");
});

test("giờ đăng: tin chỉ có ngày (ghi 00:00) thì không hiện giờ, kể cả tin vừa qua nửa đêm", () => {
  const morning = vn(2026, 12, 27, 0, 30) * 1000;
  assert.strictEqual(when(vn(2026, 12, 27), morning), "Hôm nay");
  assert.strictEqual(when(vn(2026, 12, 23), NOW), "23/12");
  assert.strictEqual(when(vn(2026, 12, 25), NOW), "Hôm qua");
});

test("giờ đầy đủ theo giờ Việt Nam, không theo múi giờ của máy", () => {
  assert.strictEqual(fullTime(vn(2026, 12, 26, 16, 41)), "26/12/2026 16:41");
});

const ITEM = {
  title: 'Cổ phiếu <b>"nóng"</b> & FPT', link: "https://cafef.vn/a.chn", summary: "Tóm tắt <i>ngắn</i>", image: "https://img/a.jpg",
  published: vn(2026, 12, 26, 20, 0), source: "CafeF", topic: "Chứng khoán", kind: null, symbols: ["FPT", "VIC", "XYZ"],
  also: [{ source: "VietnamNet", link: "https://vietnamnet.vn/a.html" }, { source: "Xấu", link: "javascript:alert(1)" }],
  files: [{ name: "Thông báo.pdf", url: "https://x/a.pdf" }],
};

test("một bài: thoát HTML, mở bài gốc ở tab mới, chip mã có ticker, bỏ link không phải http", () => {
  const html = itemHtml(ITEM, { tickers: { FPT: "HOSE:FPT", VIC: "HOSE:VIC" }, now: NOW, self: "VIC" });
  assert.ok(html.includes("Cổ phiếu &lt;b&gt;&quot;nóng&quot;&lt;/b&gt; &amp; FPT"));
  assert.ok(html.includes('href="https://cafef.vn/a.chn" target="_blank" rel="noopener noreferrer"'));
  assert.ok(html.includes("Tóm tắt &lt;i&gt;ngắn&lt;/i&gt;"));
  assert.ok(html.includes('<img src="https://img/a.jpg"'));
  assert.ok(html.includes("1 giờ trước"));
  assert.ok(html.includes(">VietnamNet</a>") && !html.includes("javascript:"));
  assert.ok(html.includes('href="/symbol/HOSE%3AFPT"'));
  assert.ok(!html.includes("HOSE%3AVIC") && !html.includes(">XYZ<")); // mã đang xem, mã không có ticker: không thành chip
  assert.ok(html.includes("Tệp: Thông báo.pdf"));
});

test("một bài ở thanh bên phải: không ảnh, không chip mã; ghi nhóm tin của VNDirect", () => {
  const html = itemHtml({ ...ITEM, kind: "Công bố thông tin", source: "HOSE" }, { compact: true, tickers: { FPT: "HOSE:FPT" }, now: NOW });
  assert.ok(!html.includes("<img") && !html.includes("nw-sym"));
  assert.ok(html.includes('<span class="nw-kind">Công bố thông tin</span>'));
});

test("một bài thiếu link hoặc link lạ thì bỏ", () => {
  assert.strictEqual(itemHtml({ ...ITEM, link: "javascript:alert(1)" }), "");
  assert.strictEqual(itemHtml({ ...ITEM, title: "" }), "");
});

test("thanh số trang: ít trang hiện hết, nhiều trang thì giữ trang đầu, cuối và hai trang mỗi bên", () => {
  assert.deepStrictEqual(pageList(1, 1), [1]);
  assert.deepStrictEqual(pageList(1, 0), [1]); // không có tin vẫn có trang 1
  assert.deepStrictEqual(pageList(3, 9), [1, 2, 3, 4, 5, 6, 7, 8, 9]);
  assert.deepStrictEqual(pageList(1, 59), [1, 2, 3, 4, 5, 6, 7, null, 59]);
  assert.deepStrictEqual(pageList(5, 59), [1, 2, 3, 4, 5, 6, 7, null, 59]); // "…" không thay đúng một trang
  assert.deepStrictEqual(pageList(6, 59), [1, null, 4, 5, 6, 7, 8, null, 59]);
  assert.deepStrictEqual(pageList(55, 59), [1, null, 53, 54, 55, 56, 57, 58, 59]);
  assert.deepStrictEqual(pageList(54, 59), [1, null, 52, 53, 54, 55, 56, null, 59]);
  for (let p = 1; p <= 59; p++) assert.strictEqual(pageList(p, 59).length, 9, `trang ${p}`); // thanh không đổi độ dài
});

test("bỏ dấu để tìm nhóm ngành", () => {
  assert.strictEqual(fold("Ngân hàng"), "ngan hang");
  assert.strictEqual(fold("Điện, Nước"), "dien, nuoc");
  assert.strictEqual(fold(null), "");
});
