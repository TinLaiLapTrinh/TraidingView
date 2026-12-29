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

test("đỉnh phiên không lấy giá đóng cửa hôm trước ở nến mở cửa có khoảng trống", () => {
  const time = Date.parse("2026-12-24") / 1000 + 2.25 * 3600, c = (i, open, high, low, close) => ({ time: time + i * 300, open, high, low, close, volume: 1 });
  const [s] = R.sessionsOf([c(0, 1605.59, 1605.59, 1590, 1594), c(1, 1594, 1597.47, 1593, 1595), c(2, 1595, 1595, 1566.08, 1571)]);
  assert.equal(s.high, 1597.47); assert.equal(s.low, 1566.08);
});

test("mốc phiên tới có xuất xứ, không chồng nhau, không lấy đáy đã thủng", () => {
  const lv = R.levels(1573.14, real.market.rows[0], R.sessionsOf(real.days5), real.story.outlook);
  assert.equal(lv.a.v, 1556.44); assert.equal(lv.c.v, 1583.95); assert.equal(lv.c2.v, 1597.47);
  assert.ok(lv.a2.v < lv.a.v && lv.a.v < 1573.14 && 1573.14 < lv.c.v && lv.c.v < lv.c2.v);
  assert.ok(lv.a2.round);
  for (const price of [900, 1573.14, 2100]) {
    const x = R.levels(price, { date: "2026-12-25", low: price, high: price }, [], null);
    assert.ok(x.a2.v < x.a.v && x.a.v < price && price < x.c.v && x.c.v < x.c2.v, `thứ tự mốc ở ${price}`);
  }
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
  // Mục chính đánh số theo thứ tự đọc, mục phụ (Basis) ghi "Phụ"
  const order = [...html.matchAll(/<i>(\d{2}|Phụ)<\/i><h2>([^<]+)<\/h2>/g)].map((m) => `${m[1]} ${m[2]}`);
  assert.deepEqual(order, ["01 Diễn biến trong phiên", "02 Độ rộng và các chỉ số", "03 Nhóm ngành trong phiên", "04 Tác động tới VN-Index", "05 Tâm lý thị trường",
    "06 Thanh khoản và dòng tiền", "07 Khối ngoại và tự doanh", "08 Tin đáng chú ý", "09 Mốc cần theo dõi phiên 28/12", "Phụ Basis VN30F1M − VN30"]);
});

test("Basis là mục phụ: VN30F1M − VN30, % so với VN30, giờ của nến và ngày đáo hạn", () => {
  const b = R.analyze(copy()), x = b.basis, html = R.buildHtml(b);
  assert.equal(x.basis, 4.03); near(x.pct, (4.03 / 1667.97) * 100, 1e-6);
  assert.equal(x.at, "14h45"); assert.ok(x.same);
  assert.equal(x.expiry, "2027-01-21"); assert.equal(x.days, 27);
  for (const part of ["+4,03 điểm · +0,24%", "F1M cao hơn VN30 lúc 14h45", "Đáo hạn 21/01/2027, còn 27 ngày"]) assert.ok(html.includes(part), "thiếu: " + part);
  assert.equal(R.basisFacts({ ...real.depth.basis, time: null }, "2026-12-17").expiry, "2026-12-17", "đúng ngày đáo hạn thì F1M vẫn là hợp đồng đáo hạn hôm đó");
  assert.equal(R.basisFacts({ basis: null }, "2026-12-25"), null);
  const old = R.basisFacts({ ...real.depth.basis, time: Date.parse("2026-12-24T14:45:00+07:00") }, "2026-12-25");
  assert.ok(!old.same && old.date === "2026-12-24");
});

test("chỉ số tăng nhờ nhóm Vin: câu dẫn, bảng ngành, kết luận nói cùng một chuyện; không suy ra tiền rút khỏi ngành", () => {
  const d = copy();
  Object.assign(d.board.impact, { vin: 1.6, ex_vin: 0.43 });
  const b = R.analyze(d);
  assert.equal(b.title.hot, "tăng 2,03 điểm (+0,13%)");
  // Hai số lẻ, số thứ hai suy từ số đã làm tròn: 1,60 + 0,43 = 2,03 đúng mức đổi in ở ô số.
  assert.equal(b.title.text, "VN-Index {hot} nhờ nhóm Vin (+1,60 điểm), không kể Vin +0,43 điểm. HOSE có 180 mã tăng, 146 mã giảm.");
  assert.ok(b.sectors.rows.some((s) => s.group === "Họ Vin"), "bảng ngành có dòng Họ Vin");
  assert.match(b.end.points[0], /^\*\*Nhóm Vin đỡ chỉ số:\*\* \+1,60 điểm; không kể Vin, VN-Index \+0,43 điểm\./);
  const all = JSON.stringify(b);
  assert.ok(!/rút khỏi|rút ra|tiền ra khỏi|share_change/i.test(all), "không dùng tỷ trọng so với 20 phiên để nói tiền rút");
  assert.match(b.end.points[2], /Tiền khớp tập trung ở \*\*Ngân hàng\*\* \(31,3% giá trị khớp toàn thị trường, giá \+0,15%\)/);
});

test("nhóm Vin không dẫn dắt: câu dẫn nêu hai mã góp nhiều nhất", () => {
  const b = R.analyze(copy());
  // VIC +1,27, CTG +0,98 (như biểu đồ) = 2,25; phần còn lại −0,22 để cộng đúng +2,03.
  assert.equal(b.title.text, "VN-Index {hot}, VIC và CTG góp 2,25 điểm, các mã còn lại −0,22 điểm. HOSE có 180 mã tăng, 146 mã giảm.");
  assert.match(b.end.points[0], /^\*\*VIC, CTG kéo nhiều nhất:\*\* \+2,25 điểm; các mã còn lại −0,22, VN-Index \+2,03\. 180 mã tăng, 146 mã giảm: bên mua nhỉnh hơn trên diện rộng\./);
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
  Object.assign(d.board.impact, { vin: 9.63, actual: -3.64 });
  const b = R.analyze(d);
  assert.equal(b.title.text, "VN-Index {hot}; nhóm Vin +9,63 điểm, không kể Vin −13,27 điểm. HOSE có 338 mã giảm, 132 mã tăng.");
  assert.equal(b.end.points[0], "**Nhóm Vin giữ chỉ số:** +9,63 điểm; không kể Vin, VN-Index −13,27 điểm. 132 mã tăng, 338 mã giảm: bên bán áp đảo trên diện rộng.");
  Object.assign(d.market.rows[0], { up: 200, down: 150 }); Object.assign(d.board.impact, { vin: 0.5 });
  assert.match(R.analyze(d).end.points[0], /Số mã tăng \(200\) nhiều hơn mã giảm \(150\)/);
});

test("đồ thị trong phiên: nến 9h–15h có khớp, vạch tham chiếu, đỉnh và đáy có giờ", () => {
  const b = R.analyze(copy()), c = b.day.chart;
  assert.equal(c.bars.length, 15, "bỏ nến 9h chưa khớp");
  near(c.ref, 1571.11, 1e-9);
  assert.equal(c.highAt, "13h55"); assert.equal(c.lowAt, "13h");
  const svg = R.dayChart(c);
  for (const part of ["Cao 1.583,95 · 13h55", "Thấp 1.556,44 · 13h", ">1.571,11</text>", ">1.573,14</text>", ">9h</text>", ">14h</text>"]) assert.ok(svg.includes(part), "thiếu: " + part);
  assert.deepEqual(b.day.stats.map((s) => s.label), ["Cao nhất", "Thấp nhất", "Biên độ", "Từ 14h tới đóng cửa"]);
  assert.equal(b.day.stats[3].value, "−9,46 điểm");
  assert.deepEqual(b.day.indices.map((x) => x.name), ["VN-Index", "VN30", "UPCoM-Index"]);
  assert.equal(R.sessionBars(real.today, "2026-12-24").length, 0, "nến của phiên khác không lẫn vào");
});

test("khối ngoại: số ròng HOSE như bảng theo sàn, mua và bán ròng nhiều nhất, tự doanh sau phiên", () => {
  const b = R.analyze(copy()), x = b.foreign;
  assert.equal(x.net, -490.1e9);
  assert.deepEqual(x.buys.map((r) => r.symbol), ["VIC", "CTG", "HPG"]);
  assert.deepEqual(x.sells.map((r) => r.symbol), ["FPT", "VPB"]);
  near(x.prop, -67.9e9, 1);
  assert.equal(b.kpis[3].value, "−490 tỷ");
  const html = R.buildHtml(b);
  assert.ok(html.includes("Tự doanh HOSE bán ròng 68 tỷ (công bố sau phiên)."));
  assert.match(b.end.points[2], /^\*\*Khối ngoại bán ròng 490 tỷ\*\* trong khi chỉ số tăng; mua nhiều nhất VIC \(\+37 tỷ\), bán nhiều nhất FPT \(−120 tỷ\)\./);
  assert.deepEqual(x.flows.foreign.map((r) => r.date), ["2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25"]);
  const svg = R.netBars(x.flows.foreign);
  assert.equal((svg.match(/fill="#027a48"/g) || []).length, 2, "2 phiên mua ròng: cột xanh");
  assert.equal((svg.match(/fill="#b42318"/g) || []).length, 3, "3 phiên bán ròng: cột đỏ quay xuống");
  assert.ok(svg.includes(">−758</text>") && svg.includes(">25/12</text>"));
  assert.ok(html.includes("Khối ngoại ròng HOSE, tỷ") && html.includes("Tự doanh ròng HOSE, tỷ"));
  assert.equal(R.netBars([]), "");
  const live = copy(); live.story.live = true;
  assert.equal(R.analyze(live).foreign.prop, null, "trong phiên chưa có tự doanh của phiên");
});

test("mốc cần theo dõi: kháng cự, hiện tại, hỗ trợ kèm khoảng cách và căn cứ; lịch 7 ngày", () => {
  const n = R.analyze(copy()).next;
  assert.equal(n.title, "Mốc cần theo dõi phiên 28/12");
  assert.deepEqual(n.rows.map((r) => r.name), ["Kháng cự 2", "Kháng cự 1", "Đóng cửa", "Hỗ trợ 1", "Hỗ trợ 2"]);
  assert.deepEqual(n.rows.map((r) => r.v), [1597.47, 1583.95, 1573.14, 1556.44, n.rows[4].v]);
  near(n.rows[1].dist, (1583.95 / 1573.14 - 1) * 100, 1e-9);
  assert.equal(n.rows[2].dist, null);
  assert.equal(n.rows[4].from, "mốc tròn để ước lượng");
  assert.deepEqual(n.events.map((e) => `${e.day} ${e.date}`), ["Thứ Hai 2026-12-28"]);
});

test("KPI: phiên đã đóng so với phiên trước và TB20; phiên đang chạy so với cùng giờ", () => {
  const b = R.analyze(copy());
  assert.deepEqual(b.kpis.map((k) => k.label), ["VN-Index", "Giá trị khớp HOSE", "Tăng / giảm", "Khối ngoại HOSE"]);
  assert.equal(b.kpis[1].note, "−12% so với phiên trước · +5% so với TB20");
  const d = copy(); d.story.live = true; d.story.kpis[1].note = "KL khớp −8% so với cùng giờ phiên trước";
  const live = R.analyze(d), html = R.buildHtml(live);
  // Nhịp khối lượng tính từ chính bộ nến của đồ thị lũy kế (1,5e8 / 1,8e8), không lấy chữ của server.
  assert.equal(live.kpis[1].note, "KL −17% so với cùng giờ phiên trước");
  assert.ok(html.includes("Tạm tính lúc 15:12") && html.includes("tạm tính lúc 15:12"));
  assert.equal(live.next.rows[2].name, "Hiện tại");
  const noBars = copy(); noBars.story.live = true; noBars.story.kpis[1].note = "KL khớp −8% so với cùng giờ phiên trước"; noBars.days5 = null;
  assert.equal(R.analyze(noBars).kpis[1].note, "KL −8% so với cùng giờ phiên trước", "thiếu nến thì dùng số của server");
  const lunch = copy(); lunch.story.live = true; lunch.market.rows[0].time = "12:09";
  assert.ok(R.buildHtml(R.analyze(lunch)).includes("Hết phiên sáng · 12:09"));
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
  for (const gone of ["market", "board", "depth", "mood", "today", "days5", "events", "news"]) {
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

// Nến 5 phút giả của hai phiên: đầu nến (unix giây, UTC) theo giờ Việt Nam, như VNDirect.
const at = (iso, hm) => Date.parse(`${iso}T${hm}:00+07:00`) / 1000;
const bar = (iso, hm, volume, close = 1580) => ({ time: at(iso, hm), open: close, high: close, low: close, close, volume });

test("nhịp khối lượng: chỉ cộng nến đã đóng, so với phiên trước tới cùng giờ, giống volume_pace của server", () => {
  const xs = [bar("2026-12-24", "09:15", 100), bar("2026-12-24", "09:20", 100), bar("2026-12-24", "09:25", 100),
    bar("2026-12-25", "09:15", 90), bar("2026-12-25", "09:20", 90), bar("2026-12-25", "09:25", 500)];
  // Nến 9h25 đóng lúc 9h30: lúc 9h29 chưa tính, lúc 9h31 thì tính.
  const open = R.paceFacts(xs, "2026-12-25", at("2026-12-25", "09:29"));
  assert.equal(open.now, 180); assert.equal(open.same, 200); near(open.pct, -10, 1e-9);
  assert.equal(open.upTo, "9h25"); assert.equal(open.full, false);
  const closed = R.paceFacts(xs, "2026-12-25", at("2026-12-25", "09:31"));
  assert.equal(closed.now, 680); assert.equal(closed.same, 300);
  assert.deepEqual(R.paceFacts(xs, "2026-12-25"), closed, "không có giờ cắt thì coi mọi nến đã đóng");
  assert.equal(R.paceFacts(xs, "2026-12-25", at("2026-12-25", "09:16")), null, "chưa có nến nào đóng");
  assert.equal(R.paceFacts(xs.slice(3), "2026-12-25"), null, "không có phiên trước");
  const day = R.paceFacts(real.days5, "2026-12-25");
  assert.equal(day.full, true); assert.equal(day.prev, "2026-12-24"); near(day.pct, -16.67, 0.01);
  assert.equal(day.today.at(-1).v, day.now); assert.ok(day.today.every((p, i, a) => !i || p.v >= a[i - 1].v), "đường lũy kế không đi xuống");
  const svg = R.paceChart(day);
  assert.ok(svg.includes("<path") && svg.includes(">9h</text>"));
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

test("tỷ trọng ngành: số in giống trang chủ, phần còn lại để tổng đúng 100,0; bảng ngành và kết luận dùng cùng số", () => {
  const d = copy();
  d.board.sectors = [["Ngân hàng", 27.14], ["Bất động sản", 16.14], ["Chứng khoán", 10.14], ["Thép", 7.74], ["Họ Vin", 4.04], ["Dầu khí", 3.1], ["Bán lẻ", 31.7]]
    .map(([group, share], i) => ({ group, share, pct: [0.15, -1, 0.5, 1.2, 0.17, 0.8, 0.4][i], foreign: null, share_change: null }));
  const b = R.analyze(d), s = b.flow.share;
  assert.deepEqual(s.top.map((x) => [x.group, x.shown]), [["Bán lẻ", 31.7], ["Ngân hàng", 27.1], ["Bất động sản", 16.1], ["Chứng khoán", 10.1], ["Thép", 7.7]]);
  assert.equal(s.used, 92.7); assert.equal(s.restShown, 7.3);
  assert.equal(Math.round((s.used + s.restShown) * 10) / 10, 100);
  const bank = b.sectors.rows.find((x) => x.group === "Ngân hàng");
  assert.equal(bank.share, 27.1, "bảng ngành in đúng số của biểu đồ tròn");
  const svg = R.donut([{ value: 70, color: "#2c4a9e" }, { value: 30, color: "#cfd3da" }], { top: "92,7%", sub: "5 ngành" });
  assert.equal((svg.match(/<path/g) || []).length, 2); assert.ok(svg.includes(">92,7%</text>"));
});

test("mã ngoài HOSE trong danh sách khối ngoại có ghi sàn", () => {
  const d = copy();
  d.board.lists[0].items[0].ticker = "UPCOM:ACV"; d.board.lists[0].items[0].symbol = "ACV";
  const b = R.analyze(d), html = R.buildHtml(b);
  assert.equal(b.foreign.buys[0].exch, "UPCOM");
  assert.match(b.end.points[2], /mua nhiều nhất ACV \(UPCoM\) \(\+37 tỷ\)/);
  assert.ok(html.includes("ACV<small>UPCoM</small>"));
});
