/* Test ảnh "BẢN TIN VNINDEX TRONG NGÀY" (home-report.js): số tự tính, nhận định, khung ảnh. Chạy: node --test "tests/js/*.test.js" */

const test = require("node:test");
const assert = require("node:assert/strict");

const R = require("../../app/static/js/home-report.js");
const real = require("./home-report.fixture.js");
const copy = () => structuredClone(real);
const near = (a, b, eps = 0.05) => assert.ok(Math.abs(a - b) < eps, `${a} ≠ ${b}`);

test("giờ tạo đáy, đỉnh bỏ nến tạm tính trước 9h15 và nến ATC", () => {
  const d = R.intraday(real.today, 1573.14);
  assert.equal(d.low, 1556.44); assert.equal(d.lowAt, "13h");
  assert.equal(d.high, 1583.95); assert.equal(d.highAt, "13h55");
});

test("mốc phiên tới: mốc gần là đỉnh, đáy vừa có; mốc sau là MA, đỉnh đáy lớn; không lấy đáy đã thủng", () => {
  const row = real.market.rows[0], lv = R.levels(1573.14, row, real.story.technical);
  assert.deepEqual(lv.res.map((x) => [x.v, x.from]), [[1583.95, "đỉnh phiên 25/12"], [1643.57, "MA20"], [1690.37, "MA50, đỉnh 20 phiên (02/12)"]]);
  assert.deepEqual(lv.sup.map((x) => [x.v, x.from]), [[1556.44, "đáy 52 tuần (25/12)"], [1550, "mốc tròn"]]);
  assert.ok(lv.sup[1].round, "chỉ số đang ở đáy 52 tuần: dưới đó không còn mốc cũ, chỉ có mốc tròn");
  for (const price of [900, 1573.14, 2100]) {
    const x = R.levels(price, { date: "2026-12-25", low: price, high: price }, null);
    assert.ok(x.sup[1].v < x.sup[0].v && x.sup[0].v < price && price < x.res[0].v && x.res[0].v < x.res[1].v, `thứ tự mốc ở ${price}`);
  }
  // MA dưới giá thành hỗ trợ; đáy phiên trước đã bị thủng trong phiên thì không còn là hỗ trợ.
  const t = { ma20: 1500, ma50: 1480, ma200: 1400, days: [{ date: "2026-12-24", high: 1600, low: 1550 }] };
  const up = R.levels(1555, { date: "2026-12-25", low: 1540, high: 1570 }, t);
  assert.deepEqual(up.sup.map((x) => x.from), ["đáy phiên 25/12", "MA20", "MA50"]);
});

test("phiên kế tiếp bỏ cuối tuần; đáo hạn phái sinh là thứ Năm lần thứ ba", () => {
  assert.equal(R.nextDay("2026-12-25"), "2026-12-28");
  assert.equal(R.nextDay("2026-12-23"), "2026-12-24");
  assert.equal(R.expiry("2026-12-25"), "2027-01-21");
  assert.equal(R.expiry("2026-12-10"), "2026-12-17");
});

test("tiêu đề BẢN TIN VNINDEX TRONG NGÀY dd/mm/yyyy; chỉ thị trường cơ sở, không có vị thế phái sinh", () => {
  const b = R.analyze(copy()), html = R.buildHtml(b);
  assert.equal(b.heading, "BẢN TIN VNINDEX TRONG NGÀY 25/12/2026");
  assert.ok(html.includes("BẢN TIN VNINDEX TRONG NGÀY <span>25/12/2026</span>"));
  assert.equal(R.fileName(b), "Ban_tin_VNINDEX_25122026.png");
  for (const gone of ["hợp đồng", "OI ", "vị thế", "Phái sinh VN30", "đáo hạn hợp đồng"]) assert.ok(!html.includes(gone), "còn: " + gone);
  // Thứ tự người dùng chốt 29/12/2026; mục phụ (Basis) ghi "Phụ", sau cùng là kết luận ba phần
  const order = [...html.matchAll(/<i>(\d{2}|Phụ)<\/i><h2>([^<]+)<\/h2>/g)].map((m) => `${m[1]} ${m[2]}`);
  assert.deepEqual(order, ["01 Diễn biến trong phiên", "02 Thanh khoản và dòng tiền", "03 Độ rộng và các chỉ số", "04 Tác động tới VN-Index", "05 Nhóm ngành trong phiên",
    "06 Khối ngoại và tự doanh", "07 Tâm lý thị trường", "08 Tin đáng chú ý", "09 Mốc cần theo dõi phiên 28/12", "Phụ Basis (VN30F1M − VN30)"]);
  assert.deepEqual([...html.matchAll(/<h4><i>(\d)<\/i>([^<]+)<\/h4>/g)].map((m) => `${m[1]} ${m[2]}`), ["1 Nhận định", "2 Điểm nhấn", "3 Quan điểm và hành động"]);
  assert.ok(html.indexOf("Phụ</i>") < html.indexOf('class="end"'));
});

test("Basis là mục phụ, chỉ con số: dương xanh, âm đỏ; số lệch phiên hoặc lệch phút thì ghi ra", () => {
  const b = R.analyze(copy()), x = b.basis, html = R.buildHtml(b);
  assert.equal(x.basis, 4.03); assert.equal(x.old, ""); assert.equal(x.at, "");
  assert.ok(html.includes('<h2>Basis (VN30F1M − VN30)</h2><span>1.672,0 − 1.667,97 =</span><b class="up">+4,03</b></div>'));
  for (const gone of ["cao hơn VN30", "Đáo hạn 21/01/2027"]) assert.ok(!html.includes(gone), "còn: " + gone);
  const d = copy(); Object.assign(d.depth.basis, { basis: -2.97, future: 1665 });
  assert.ok(R.buildHtml(R.analyze(d)).includes('<b class="dn">−2,97</b>'));
  assert.equal(R.basisFacts({ basis: null }, "2026-12-25"), null);
  const old = copy(); old.depth.basis.time = Date.parse("2026-12-24T14:45:00+07:00");
  assert.ok(R.buildHtml(R.analyze(old)).includes("<span>24/12 · 1.672,0 −"));
  // Đang giao dịch, bảng chỉ số đã có giá VN30 mới hơn nến của Basis: ghi giờ nến
  assert.equal(R.basisFacts({ ...real.depth.basis, time: Date.parse("2026-12-25T10:25:00+07:00") }, "2026-12-25", 1668.4).at, "10h30");
});

test("chỉ số tăng nhờ nhóm Vin: câu dẫn, bảng ngành, kết luận nói cùng một chuyện; không suy ra tiền rút khỏi ngành", () => {
  const d = copy();
  Object.assign(d.board.impact, { vin: 1.6, ex_vin: 0.43 });
  const b = R.analyze(d);
  assert.equal(b.title.hot, "tăng 2,03 điểm (+0,13%)");
  // Hai số lẻ, số thứ hai suy từ số đã làm tròn: 1,60 + 0,43 = 2,03 đúng mức đổi in ở ô số.
  assert.equal(b.title.text, "VN-Index {hot} nhờ nhóm Vin (+1,60 điểm), không kể Vin +0,43 điểm. Toàn thị trường 306 mã giảm, 300 tăng.");
  assert.ok(b.sectors.rows.some((s) => s.group === "Họ Vin"), "bảng ngành có dòng Họ Vin");
  assert.equal(b.end.verdict, "**Thị trường tăng nhẹ, bên bán nhỉnh hơn** (300 mã tăng, 306 mã giảm). Nhóm Vin đỡ chỉ số +1,60 điểm; không kể Vin, VN-Index +0,43 điểm.");
  const all = JSON.stringify(b);
  assert.ok(!/rút khỏi|rút ra|tiền ra khỏi|share_change/i.test(all), "không dùng tỷ trọng so với 20 phiên để nói tiền rút");
});

test("nhóm Vin không dẫn dắt: câu dẫn nêu hai mã góp nhiều nhất", () => {
  const b = R.analyze(copy());
  // VIC +1,27, CTG +0,98 (như biểu đồ) = 2,25; phần còn lại −0,22 để cộng đúng +2,03.
  assert.equal(b.title.text, "VN-Index {hot}, VIC và CTG góp 2,25 điểm, các mã còn lại −0,22 điểm. Toàn thị trường 306 mã giảm, 300 tăng.");
  assert.match(b.end.verdict, /Chỉ số tăng nhờ vài mã lớn, đà tăng chưa lan rộng\.$/, "chỉ số tăng mà số mã giảm nhiều hơn");
  const wide = copy(); Object.assign(wide.market.total, { up: 420, down: 190 });
  assert.match(R.analyze(wide).end.verdict, /^\*\*Thị trường tăng nhẹ, bên mua áp đảo\*\* \(420 mã tăng, 190 mã giảm\)\. VIC, CTG kéo chỉ số nhiều nhất, \+2,25 điểm\.$/);
});

test("bảng ngành: in đủ ngành từ 1% giá trị khớp, tăng mạnh nhất trước, kèm số mã tăng / giảm", () => {
  const d = copy();
  Object.assign(d.board.sectors[0], { up: 9, down: 2 });
  const b = R.analyze(d), s = b.sectors, html = R.buildHtml(b);
  assert.deepEqual(s.rows.map((x) => x.group), ["Công nghệ & Viễn thông", "Thép", "Dầu khí", "Bán lẻ", "Họ Vin", "Ngân hàng", "Chứng khoán", "Xây dựng", "Thực phẩm & Đồ uống", "BĐS_TM"]);
  assert.equal(s.rise, 6); assert.equal(s.fall, 4); assert.equal(s.max, 3.5);
  assert.equal(s.rows[0].foreign, -118e9);
  assert.ok(html.includes('<b class="up">6 ngành tăng</b>, <b class="dn">4 ngành giảm</b>'));
  // Cột lệch hai bên vạch 0, cùng thang: +3,50% đầy nửa phải; −1,30% dài 1,3 / 3,5 của nửa trái
  assert.ok(html.includes('<i class="gu" style="left:50.0%;width:50.0%"></i>') && html.includes('<i class="gd" style="left:31.4%;width:18.6%"></i>'));
  assert.ok(html.includes('<span class="up">9</span> / <span class="dn">2</span>'));
  assert.equal((html.match(/<td class="n">–<\/td>/g) || []).length, 9, "thiếu số mã tăng / giảm thì để –");
});

test("ảnh không còn bản đồ nhiệt theo mã (người dùng bỏ 28/12/2026)", () => {
  const b = R.analyze(copy()), html = R.buildHtml(b);
  assert.ok(copy().board.map.length, "server vẫn trả bản đồ cho trang chủ");
  assert.ok(!("map" in b) && !html.includes("Bản đồ") && !html.includes(">SAB<"));
});

test("tâm lý: bốn đồng hồ ngắn hạn như trang chủ, màu chữ đỏ là sợ hãi, xanh là hưng phấn", () => {
  const b = R.analyze(copy()), html = R.buildHtml(b);
  assert.deepEqual(b.mood.gauges.map((g) => [g.label, g.score, g.prev]), [["VN30", 36.4, 40.6], ["VN-Index", 40.4, 42.4], ["MidCap", 41.4, 42.2], ["SmallCap", 34.7, 37.9]]);
  assert.equal((html.match(/class="hm-dial"/g) || []).length, 4);
  assert.ok(html.includes("rotate(65.5deg)") && html.includes('aria-label="điểm 36,4, phiên trước 40,6"'));
  assert.ok(html.includes('<p class="z-neutral"><b>36</b><small class="dn">▼4</small><span>Trung tính</span></p>'), "số in giống trang chủ");
  for (const gone of ["PSY", "Ulcer"]) assert.ok(!html.includes(gone), "còn: " + gone);
  assert.ok(html.includes("#bt .z-fear{color:#b42318}") && html.includes("#bt .z-greed{color:#027a48}"));
  const d = copy(), g = d.mood.frames.short.gauges;
  d.mood.session = "2026-12-24"; g[3].score = null;
  const old = R.buildHtml(R.analyze(d));
  assert.ok(old.includes("số phiên 24/12"), "tâm lý lệch phiên với bản tin thì ghi ra");
  assert.ok(old.includes('class="hm-dial none"') && old.includes("Chưa đủ số"));
  g.forEach((x) => { x.score = null; });
  assert.equal(R.analyze(d).mood, null, "không chỉ số nào có điểm thì bỏ mục");
});

test("tác động: bướm mã kéo / đè, thác cộng dồn ra đúng mức đổi của chỉ số; lệch lớn thì ghi chú", () => {
  const b = R.analyze(copy()), m = b.impact;
  assert.equal(m.up[0].symbol, "VIC"); assert.equal(m.down[0].symbol, "VPL");
  assert.deepEqual(m.chips.map((c) => `${c.label} ${c.value}`), ["Nhóm Vin +0,78", "Không kể Vin +1,25"]);
  assert.deepEqual(m.flow, { up: 8.94, down: -6.91, net: 2.03, fitted: true });
  assert.equal(m.note, "");
  const svg = R.impactSvg(m);
  for (const part of [">+1,27</text>", ">VIC</text>", ">−1,34</text>", ">VPL</text>", "KÉO TĂNG", "KÉO GIẢM"]) assert.ok(svg.includes(part), "thiếu: " + part);
  const fall = R.waterfall(m.flow);
  for (const part of [">Các mã kéo tăng</text>", ">+8,94</text>", ">−6,91</text>", ">VN-Index</text>", ">+2,03</text>"]) assert.ok(fall.includes(part), "thiếu: " + part);
  // Số in trên thác cộng lại đúng: kéo giảm suy từ số đã làm tròn (8,944 − 6,914 làm tròn riêng sẽ ra 8,94 − 6,91 = 2,03 hoặc lệch 0,01).
  const odd = copy(); Object.assign(odd.board.impact, { total_up: 8.946, total_down: -6.916, actual: 2.03 });
  const f = R.analyze(odd).impact.flow;
  assert.equal(Math.round((f.up + f.down) * 100) / 100, f.net); assert.equal(f.net, 2.03);
  const d = copy(); Object.assign(d.board.impact, { fitted: false, gap_ok: false, estimate: 5.06, actual: 2.42 });
  const off = R.analyze(d).impact;
  assert.equal(off.note, "Cộng các mã ra +5,06 điểm, chỉ số đổi thật +2,42: chỉ nên xem tương đối.");
  assert.ok(R.waterfall(off.flow).includes(">Cộng các mã</text>"), "chưa chia phần lệch thì cột cuối không gọi là VN-Index");
});

test("nhóm Vin đi ngược phần còn lại: câu dẫn, kết luận ghi rõ; độ rộng nói đúng mức chênh", () => {
  const d = copy();
  Object.assign(d.market.rows[0], { close: 1569.5, change: -3.64, pct: -0.23, up: 132, down: 338 });
  Object.assign(d.market.total, { up: 252, down: 498 });
  Object.assign(d.board.impact, { vin: 9.63, actual: -3.64 });
  const b = R.analyze(d);
  assert.equal(b.title.text, "VN-Index {hot}; nhóm Vin +9,63 điểm, không kể Vin −13,27 điểm. Toàn thị trường 498 mã giảm, 252 tăng.");
  assert.equal(b.end.verdict, "**Thị trường giảm nhẹ, bên bán chiếm ưu thế** (252 mã tăng, 498 mã giảm). Nhóm Vin giữ chỉ số +9,63 điểm; không kể Vin, VN-Index −13,27 điểm.");
  Object.assign(d.market.total, { up: 400, down: 150 }); Object.assign(d.board.impact, { vin: 0.5 });
  assert.match(R.analyze(d).end.verdict, /Chỉ số giảm do vài mã lớn, không phải giảm diện rộng\./);
});

test("đồ thị trong phiên: nến 9h–15h có khớp, vạch tham chiếu, đỉnh và đáy có giờ", () => {
  const b = R.analyze(copy()), c = b.day.chart;
  assert.equal(c.bars.length, 15, "bỏ nến 9h chưa khớp");
  near(c.ref, 1571.11, 1e-9);
  assert.equal(c.highAt, "13h55"); assert.equal(c.lowAt, "13h");
  const svg = R.dayChart(c);
  for (const part of ["Cao 1.583,95 · 13h55", "Thấp 1.556,44 · 13h", ">1.571,11</text>", ">1.573,14</text>", ">9h</text>", ">14h</text>"]) assert.ok(svg.includes(part), "thiếu: " + part);
  assert.deepEqual(b.day.stats.map((s) => s.label), ["Biên độ", "Sau 14h", "Thỏa thuận"], "cao, thấp đã ghi trên đồ thị");
  assert.deepEqual(b.day.stats.map((s) => s.value), ["27,51 điểm", "−9,46 điểm", "3.956 tỷ"]);
  assert.deepEqual(b.day.breadth, { up: 300, flat: 119, down: 306, ceil: 21, floor: 13 }, "độ rộng là toàn thị trường");
  assert.ok(R.buildHtml(b).includes('<b class="up">120</b><b class="dn">160</b>'), "từng chỉ số có số mã tăng, giảm riêng");
  assert.deepEqual(b.day.indices.map((x) => x.name), ["VN-Index", "VN30", "UPCoM-Index"]);
  assert.equal(R.sessionBars(real.today, "2026-12-24").length, 0, "nến của phiên khác không lẫn vào");
});

test("khối ngoại: số ròng toàn thị trường như ô số, mua và bán ròng nhiều nhất, tự doanh sau phiên", () => {
  const b = R.analyze(copy()), x = b.foreign;
  assert.equal(x.net, -468.1e9);
  assert.deepEqual(x.buys.map((r) => r.symbol), ["VIC", "CTG", "HPG"]);
  assert.deepEqual(x.sells.map((r) => r.symbol), ["FPT", "VPB"]);
  near(x.prop, -67.9e9, 1);
  assert.equal(b.kpis[3].value, "−468 tỷ");
  const html = R.buildHtml(b);
  assert.ok(html.includes('khối ngoại <b class="dn">−468 tỷ</b> · tự doanh <b class="dn">−68 tỷ</b>'));
  assert.equal(b.end.highlights[2], "**Khối ngoại bán ròng** 468 tỷ, phiên trước mua ròng; nhiều nhất FPT −120 tỷ.");
  assert.deepEqual(x.flows.foreign.map((r) => r.date), ["2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25"]);
  const svg = R.netBars(x.flows.foreign);
  assert.equal((svg.match(/fill="#027a48"/g) || []).length, 2, "2 phiên mua ròng: cột xanh");
  assert.equal((svg.match(/fill="#b42318"/g) || []).length, 3, "3 phiên bán ròng: cột đỏ quay xuống");
  assert.ok(svg.includes(">−758</text>") && svg.includes(">25/12</text>"));
  assert.ok(html.includes("<h3>Khối ngoại ròng, tỷ</h3>") && html.includes("<h3>Tự doanh ròng, tỷ</h3>"));
  assert.equal(R.netBars([]), "");
  const live = copy(); live.story.live = true;
  assert.equal(R.analyze(live).foreign.prop, null, "trong phiên chưa có tự doanh của phiên");
});

test("mốc cần theo dõi: kháng cự, hiện tại, hỗ trợ kèm khoảng cách và căn cứ; lịch 7 ngày", () => {
  const n = R.analyze(copy()).next;
  assert.equal(n.title, "Mốc cần theo dõi phiên 28/12");
  assert.deepEqual(n.rows.map((r) => r.name), ["Kháng cự 3", "Kháng cự 2", "Kháng cự 1", "Đóng cửa", "Hỗ trợ 1", "Hỗ trợ 2"]);
  assert.deepEqual(n.rows.map((r) => r.v), [1690.37, 1643.57, 1583.95, 1573.14, 1556.44, 1550]);
  near(n.rows[2].dist, (1583.95 / 1573.14 - 1) * 100, 1e-9);
  assert.equal(n.rows[3].dist, null);
  assert.equal(n.rows[5].from, "mốc tròn");
  assert.deepEqual(n.events.map((e) => `${e.day} ${e.date}`), ["Thứ Hai 2026-12-28"]);
});

test("KPI: số toàn thị trường; phiên đã đóng so với phiên trước và TB20, phiên đang chạy so với cùng giờ", () => {
  const b = R.analyze(copy());
  assert.deepEqual(b.kpis.map((k) => k.label), ["VN-Index", "Khớp toàn thị trường", "Mã tăng / giảm", "Khối ngoại"]);
  assert.deepEqual(b.kpis.slice(1, 3).map((k) => k.value), ["9.427 tỷ", "300 / 306"]);
  assert.equal(b.kpis[1].note, "KL −5% so phiên trước · +16% so TB20");
  const d = copy(); d.story.live = true; Object.assign(d.liquidity, { live: true, until: "13h30", minute: 180, now: 331e6, same: 261.7e6, average_same: 267.5e6, pct: 26.4, pct_avg: 23.7 });
  for (const k of ["today"]) d.liquidity[k] = d.liquidity[k].slice(0, 12);
  const live = R.analyze(d), html = R.buildHtml(live);
  assert.equal(live.kpis[1].note, "KL +26% so với cùng giờ phiên trước");
  assert.ok(html.includes("Tạm tính lúc 15:12"));
  assert.ok(html.includes("triệu CP tới 13h30") && html.includes('<b class="up">+26%</b> so với cùng giờ 24/12'));
  assert.equal(live.next.rows[3].name, "Hiện tại");
  assert.match(live.end.highlights[1], /^\*\*Thanh khoản cao nổi bật:\*\* 331,0 triệu CP tới 13h30, \+24% so với TB 5 phiên;/);
  const old = copy(); old.story.live = true; old.liquidity.session = "2026-12-24";
  assert.equal(R.analyze(old).flow, null, "thanh khoản của phiên khác thì bỏ, không ghép vào ảnh"); assert.equal(R.analyze(old).kpis[1].note, "");
  const lunch = copy(); lunch.story.live = true; lunch.market.rows[0].time = "12:09";
  assert.ok(R.buildHtml(R.analyze(lunch)).includes("Hết phiên sáng · 12:09"));
});

test("kết luận: điểm nhấn có giờ tiền vào, ra, thanh khoản, khối ngoại, tin; hành động theo mốc và MA", () => {
  const b = R.analyze(copy()), { highlights: h, actions: a } = b.end;
  assert.equal(h[0], "**Tiền lớn** ra mạnh nhất 11h–11h30 (54,3 triệu CP, gấp 1,6 lần thường lệ, VN-Index −5,18); vào mạnh nhất 13h–13h30 (91,2 triệu CP, gấp 1,2 lần thường lệ, VN-Index +16,54).");
  assert.equal(h[1], "**Thanh khoản cao hơn thường lệ:** 550,3 triệu CP, +16% so với TB20; nhiều nhất ở Ngân hàng (31,3%).");
  assert.match(h[3], /^\*\*Tin:\*\* /);
  assert.deepEqual(a.map((x) => x.when), ["Phiên tới", "Ngắn hạn", "Trung hạn", "Dài hạn"]);
  assert.match(a[0].text, /^Thủng \[-1\.556,44-\]: .+ mốc kế 1\.550\. Vượt \[\+1\.583,95\+\]/);
  assert.match(a[1].text, /^Dưới MA20 \(1\.643,57\) 4,3%, xu hướng giảm/); assert.match(a[2].text, /^Dưới MA50 .+ 18% mã HOSE trên MA50/); assert.match(a[3].text, /^Dưới MA200 .+ P\/E 9,9/);
  // Trên các MA thì lời đổi theo; thiếu MA thì bỏ dòng, không đoán
  const d = copy(); Object.assign(d.story.technical, { ma20: 1500, ma50: 1480, ma200: null }); d.liquidity.surges = { in: null, out: null }; d.news = [];
  const up = R.analyze(d).end;
  assert.deepEqual(up.actions.map((x) => x.text.slice(0, 8)), ["Thủng [-", "Trên MA2", "Trên MA5"]);
  assert.equal(up.highlights[0], "**Tiền lớn:** không có khung giờ nào khối lượng tăng vọt kèm chỉ số đổi rõ."); assert.equal(up.highlights.length, 3);
  const turn = copy(); Object.assign(turn.market.total, { foreign: 120e9 }); turn.depth.foreign.forEach((x) => { x.net = -100e9; });
  assert.match(R.analyze(turn).end.highlights[2], /^\*\*Khối ngoại ngưng bán:\*\* mua ròng 120 tỷ sau từ 4 phiên bán ròng liên tiếp/);
  Object.assign(turn.market.total, { foreign: -120e9 });
  assert.match(R.analyze(turn).end.highlights[2], /^\*\*Khối ngoại chưa ngưng bán:\*\* bán ròng 120 tỷ, phiên thứ 5 trở lên liên tiếp/);
});

test("nhận định: phiên đi ngang mà khối lượng lớn không gọi là giá lên có khối lượng đi cùng", () => {
  const d = copy(); Object.assign(d.market.rows[0], { change: 0.17, pct: 0.01 }); d.market.total.volume = 900e6;
  assert.match(R.analyze(d).end.verdict, /^\*\*Thị trường đi ngang, bên bán nhỉnh hơn\*\* \(300 mã tăng, 306 mã giảm\), khối lượng lớn mà chỉ số không đi xa\./);
});

test("ảnh không ghi nguồn; có logo khi được truyền vào; chữ được escape", () => {
  const d = copy();
  d.events[0].text = "<img src=x onerror=alert(1)> **đậm**";
  const b = R.analyze(d), html = R.buildHtml(b);
  for (const gone of ["Nguồn", "VNDirect", "DNSE", "CafeF", "Vietstock", "VnEconomy", "StockBoard", "<img"]) assert.ok(!html.includes(gone), "còn: " + gone);
  assert.ok(b.source.startsWith("**Nguồn:**"), "brief vẫn giữ nguồn để đối chiếu");
  assert.ok(html.includes("Thứ Hai 28/12: &lt;img src=x onerror=alert(1)&gt; **đậm**."), "chữ người dùng gõ giữ nguyên, không thành thẻ");
  assert.ok(html.includes("không phải khuyến nghị mua bán"));
  assert.ok(!/undefined|NaN|\{hot\}|\*\*/.test(R.buildHtml(R.analyze(copy()))), "dấu ** của brief đã thành chữ đậm");
  const logo = R.buildHtml(b, { logo: "data:image/png;base64,iVBORw0KGgo=" });
  assert.ok(logo.includes('<img class="logo" src="data:image/png;base64,iVBORw0KGgo=" alt="KIS">'));
});

test("thiếu nguồn nào thì bỏ phần đó, không vỡ ảnh", () => {
  for (const gone of ["market", "liquidity", "board", "depth", "mood", "today", "events", "news"]) {
    const html = R.buildHtml(R.analyze({ ...copy(), [gone]: null }));
    assert.ok(html.includes("không phải khuyến nghị mua bán") && html.includes("BẢN TIN VNINDEX TRONG NGÀY"), gone);
    assert.ok(!/undefined|NaN|\{hot\}/.test(html), gone);
  }
  const bare = R.buildHtml(R.analyze({ story: copy().story }));
  assert.ok(bare.includes("VN-Index tăng 2,0 điểm") && !bare.includes("NaN"));
});

test("tin: chỉ trong khung giờ của phiên, ưu tiên tin thị trường, bỏ tin lặp mỗi ngày và bài nhận định", () => {
  const w = R.newsWindow("2026-12-25");
  assert.equal(new Date(w.from * 1000).toISOString(), "2026-12-24T08:00:00.000Z", "15h phiên trước, giờ VN");
  assert.equal(new Date(w.to * 1000).toISOString(), "2026-12-28T02:00:00.000Z", "9h thứ Hai, phiên kế tiếp");
  const xs = R.pickNews(real.news, { ...w, hot: ["TCB"] }), titles = xs.map((x) => x.title).join(" | ");
  assert.equal(xs.length, 4, titles);
  for (const want of ["bơm ròng", "Prime Board", "FTSE", "Techcombank"]) assert.ok(titles.includes(want), "thiếu: " + want);
  for (const bad of ["Vietlott", "Lãi suất tiết kiệm ngày", "Góc nhìn", "lấy lại mốc 1.600"]) assert.ok(!titles.includes(bad), "không được có: " + bad);
  assert.ok(!titles.includes("khối ngoại tiếp tục"), "đã có một tin khối ngoại thì tin cùng chủ đề bị trừ điểm");
  assert.ok(Object.values(xs.reduce((a, x) => ({ ...a, [x.source]: (a[x.source] || 0) + 1 }), {})).every((n) => n <= 2), "mỗi báo tối đa 2 tin");
  assert.deepEqual(xs.map((x) => x.published), [...xs.map((x) => x.published)].sort((a, b) => b - a), "mới nhất trước");
  assert.equal(xs.find((x) => x.title.includes("Prime")).time, "10h30 26/12");
  assert.deepEqual(R.pickNews(null, w), []);
  const gold = { title: "Giá vàng tiếp tục bị chi phối bởi triển vọng lãi suất Fed trong tuần giao dịch cuối cùng của năm", source: "VnEconomy",
    topic: "Chứng khoán", published: 1798421363, symbols: [], also: [] };
  assert.ok(!R.pickNews([gold], w).length, "bài giá vàng không vào tin chứng khoán dù có chữ Fed");
});

// Đầu nến (unix giây, UTC) theo giờ Việt Nam, như VNDirect.
const at = (iso, hm) => Date.parse(`${iso}T${hm}:00+07:00`) / 1000;

test("thanh khoản: chỉ còn đồ thị đường ba phiên, khung giờ tiền vào, ra; không còn biểu đồ tròn", () => {
  const b = R.analyze(copy()), html = R.buildHtml(b), svg = R.paceChart(b.flow);
  assert.equal((svg.match(/fill="none"/g) || []).length, 3, "ba đường: phiên này, phiên trước, bình quân");
  assert.equal((svg.match(/stroke-dasharray/g) || []).length, 1, "chỉ đường bình quân đứt nét");
  assert.equal((svg.match(/<rect/g) || []).length, 2, "hai khung giờ tiền vào, ra"); assert.ok(svg.includes(">13h</text>") && svg.includes(">15h</text>"));
  assert.ok(!svg.includes("<circle cx") || (svg.match(/<circle/g) || []).length === 1, "hết phiên thì không có chấm cùng giờ của phiên trước");
  assert.equal((R.paceChart({ ...b.flow, live: true, minute: 180, today: b.flow.today.slice(0, 12) }).match(/<circle/g) || []).length, 2);
  for (const part of ["25/12 <b>550,3</b>", "24/12 <b>577,9</b>", "TB 5 phiên <b>529,4</b>", "13h–13h30", "11h–11h30", '<b class="dn">−5%</b> so với phiên 24/12']) assert.ok(html.includes(part), "thiếu: " + part);
  assert.ok(!html.includes("Ngành khác") && !("share" in b.flow));
  assert.equal(R.paceChart(null), ""); assert.equal(R.paceChart({ today: [] }), "");
  const calm = copy(); calm.liquidity.surges = { in: null, out: null };
  assert.ok(R.buildHtml(R.analyze(calm)).includes("không có"));
});

test("đồ thị phiên: một thời điểm cho cả ảnh, cắt nến theo giờ ô VN-Index và nối giá ô số vào cuối", () => {
  const d = copy();
  d.story.live = true;
  Object.assign(d.market.rows[0], { time: "13:39", close: 1570.5, change: -0.61, pct: -0.04, low: 1556.44, high: 1583.95 });
  const c = R.analyze(d).day.chart, last = c.bars.at(-1);
  assert.ok(c.bars.slice(0, -1).every((x) => x.time + 300 <= at("2026-12-25", "13:39")), "không lấy nến mở sau giờ của ô số");
  assert.equal(last.close, 1570.5, "điểm cuối là giá của ô VN-Index"); assert.equal(c.last, 1570.5);
  assert.ok(c.bars.every((x) => x.close >= c.low - 1e-9 && x.close <= c.high + 1e-9), "đồ thị không ra ngoài cao/thấp của ô số");
});

test("khối ngoại và tự doanh: cùng các phiên, thiếu số thì ghi chưa có, phiên đang xem lấy số ô Khối ngoại", () => {
  const f = [{ date: "2026-12-23", net: 1 }, { date: "2026-12-24", net: 2 }, { date: "2026-12-25", net: 3 }, { date: "2026-12-26", net: 9 }];
  const p = [{ date: "2026-12-22", net: 5 }, { date: "2026-12-24", net: 6 }];
  const x = R.alignFlows(f, p, "2026-12-25", 4);
  assert.deepEqual(x.foreign.map((r) => r.date), ["2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25"], "bỏ ngày sau phiên đang xem");
  assert.deepEqual(x.foreign.map((r) => r.net), [null, 1, 2, 4]);
  assert.deepEqual(x.prop.map((r) => r.net), [5, null, 6, null]);
  const svg = R.netBars(x.prop, { live: true });
  assert.ok(svg.includes(">chưa có</text>"), "phiên đang chạy chưa có tự doanh"); assert.ok(svg.includes(">–</text>"));
  const many = Array.from({ length: 14 }, (_, i) => ({ date: `2026-12-${String(i + 1).padStart(2, "0")}`, net: i }));
  assert.equal(R.alignFlows(many, [], "2026-12-14").foreign.length, 10, "chỉ 10 phiên gần nhất");
});

test("mã ngoài HOSE trong danh sách khối ngoại có ghi sàn", () => {
  const d = copy();
  d.board.lists[0].items[0].ticker = "UPCOM:ACV"; d.board.lists[0].items[0].symbol = "ACV";
  const b = R.analyze(d), html = R.buildHtml(b);
  assert.equal(b.foreign.buys[0].exch, "UPCOM");
  d.market.total.foreign = 200e9;
  assert.match(R.analyze(d).end.highlights[2], /nhiều nhất ACV \(UPCoM\) \+37 tỷ/);
  assert.ok(html.includes("ACV<small>UPCoM</small>"));
});

// ---------- Ô "Xuất ảnh bản tin ▾": Ngắn (1 ảnh 4:5) và Dài (2 ảnh), người dùng yêu cầu 01/01/2027 ----------
const sections = (html) => [...html.matchAll(/<i>(\d{2}|Phụ)<\/i><h2>([^<]+)<\/h2>/g)].map((m) => `${m[1]} ${m[2]}`);

test("bản Dài: bản đủ chia hai ảnh, số mục liên tục, ảnh 2 không lặp câu dẫn và 4 ô số", () => {
  const b = R.analyze(copy()), [one, two, ...rest] = R.buildPages(b, { logo: "data:image/png;base64,iVBORw0KGgo=" });
  assert.equal(rest.length, 0);
  assert.deepEqual(sections(one), ["01 Diễn biến trong phiên", "02 Thanh khoản và dòng tiền", "03 Độ rộng và các chỉ số", "04 Tác động tới VN-Index", "05 Nhóm ngành trong phiên"]);
  assert.deepEqual(sections(two), ["06 Khối ngoại và tự doanh", "07 Tâm lý thị trường", "08 Tin đáng chú ý", "09 Mốc cần theo dõi phiên 28/12", "Phụ Basis (VN30F1M − VN30)"]);
  assert.deepEqual(sections(one).concat(sections(two)), sections(R.buildHtml(b)), "hai ảnh cộng lại đúng bản đủ");
  for (const html of [one, two]) {
    assert.ok(html.includes("BẢN TIN VNINDEX TRONG NGÀY <span>25/12/2026</span>") && html.includes('class="logo"'), "ảnh nào cũng có tiêu đề, logo");
    assert.ok(html.includes("không phải khuyến nghị mua bán"));
  }
  assert.ok(one.includes("Phần 1/2") && two.includes("Phần 2/2"));
  assert.ok(one.includes('class="kp"') && one.includes('class="lead"'));
  assert.ok(!two.includes('class="kp"') && !two.includes('class="lead"'), "ảnh 2 không lặp 4 ô số, câu dẫn");
  assert.ok(!one.includes('class="end"') && two.includes('class="end"'), "kết luận ở cuối ảnh 2");
  assert.ok(one.includes("<title>Ban_tin_VNINDEX_25122026_1.png</title>") && two.includes("<title>Ban_tin_VNINDEX_25122026_2.png</title>"));
  assert.equal(R.fileName(b, "ngan"), "Ban_tin_VNINDEX_25122026_ngan.png");
  // Thiếu cả phần sau (chỉ có số của story) thì không ra ảnh 2 trống
  assert.equal(R.buildPages(R.analyze({ story: copy().story })).length, 1);
});

test("bản Ngắn: một ảnh 4:5, chỉ đồ thị, mã tác động, khối ngoại, mốc gần nhất và kết luận gọn; số như bản Dài", () => {
  const d = copy();
  const im = (symbol, points) => ({ symbol, pct: 1, points, price: 10000 });
  d.board.impact.up = ["VIC", "CTG", "VHM", "HPG", "FPT", "MWG", "ACB"].map((s, i) => im(s, 1.3 - i * 0.15));
  d.board.impact.down = ["VPL", "TCB", "MCH", "BID", "VCB", "SSI", "GAS"].map((s, i) => im(s, -1.3 + i * 0.15));
  const b = R.analyze(d), html = R.buildShort(b), long = R.buildHtml(b);
  assert.deepEqual(sections(html), ["01 Diễn biến trong phiên", "02 Tác động tới VN-Index", "03 Khối ngoại", "04 Mốc cần theo dõi phiên 28/12"]);
  assert.ok(html.includes('<div id="bt" class="sh">'), "khung 1350 px");
  assert.match(html, /#bt\.sh\{min-height:1350px/);
  for (const gone of ["Nhóm ngành", "Tâm lý thị trường", "Tin đáng chú ý", "Basis", "Thanh khoản và dòng tiền", "Điểm nhấn", "Trung hạn:", "Dài hạn:"]) assert.ok(!html.includes(gone), "bản Ngắn còn: " + gone);
  const names = [...html.matchAll(/font-weight="800"(?: text-anchor="end")? fill="#111a2e">([A-Z]{3})<\/text>/g)].map((m) => m[1]);
  assert.deepEqual(names.sort(), ["BID", "CTG", "FPT", "HPG", "MCH", "TCB", "VCB", "VHM", "VIC", "VPL"], "5 mã mỗi bên");
  assert.ok(html.includes(">Các mã kéo tăng</text>") && html.includes("Nhóm Vin<b"), "có cộng dồn điểm và nhóm Vin");
  const levels = [...html.matchAll(/<td class="nm">([^<]+)<\/td>/g)].map((m) => m[1]);
  assert.deepEqual(levels, ["Kháng cự 2", "Kháng cự 1", "Đóng cửa", "Hỗ trợ 1", "Hỗ trợ 2"]);
  assert.deepEqual([...html.matchAll(/<b class="when">([^<]+):<\/b>/g)].map((m) => m[1]), ["Phiên tới", "Ngắn hạn"]);
  assert.ok(html.includes(R.rich(b.end.verdict)), "nhận định như bản Dài");
  // Cùng brief: 4 ô số, câu dẫn giống hệt bản Dài
  const kp = (h) => h.slice(h.indexOf('<div class="kp">'), h.indexOf("<main>"));
  assert.equal(kp(html), kp(long));
  assert.equal(html.match(/<p class="lead">.*?<\/p>/)[0], long.match(/<p class="lead">.*?<\/p>/)[0]);
  assert.ok(html.includes("<title>Ban_tin_VNINDEX_25122026_ngan.png</title>"));
});

test("bản Ngắn: đồ thị co giãn trong giới hạn để ảnh vừa khung; lượt đo bỏ khung 1350", () => {
  const b = R.analyze(copy()), svgH = (html) => Number(html.match(/<svg width="466" height="(\d+)"/)[1]);
  assert.equal(svgH(R.buildShort(b)), R.SHORT_DAY_H);
  assert.equal(svgH(R.buildShort(b, { dayH: 401.8 })), 401, "làm tròn xuống để ảnh không thành 1351");
  assert.equal(svgH(R.buildShort(b, { dayH: 50 })), 220, "không thấp hơn 220");
  assert.equal(svgH(R.buildShort(b, { dayH: 2000 })), 470, "không cao hơn 470");
  assert.ok(R.buildShort(b, { free: true }).includes('<div id="bt" class="sh free">'));
});
