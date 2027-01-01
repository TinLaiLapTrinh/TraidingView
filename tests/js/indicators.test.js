/* Test phần tính chỉ báo (không cần trình duyệt). Chạy: node --test "tests/js/*.test.js" */

const test = require("node:test");
const assert = require("node:assert/strict");

const JS = "../../app/static/js/";
require(JS + "indicators/core.js");
const ALL = ["volume", "ichimoku", "ichimoku-forecast", "ichimoku-goc", "ma", "rsi", "macd", "aroon", "dmi", "rvgi", "supertrend", "bollinger", "vpvr", "correlation", "fibonacci", "mfi", "vortex", "psy", "ulcer", "bachtuoc"];
const FAMILIES = ["trung-binh", "kenh-gia", "dao-dong", "bien-dong", "dong-tien"]; // thêm 01/01/2027: mỗi file nhiều chỉ báo
for (const name of [...ALL, ...FAMILIES]) require(JS + `indicators/${name}.js`);
const { makeTimeAxis, placeLine, placeCloud, placeHistogram, splitColors, fold, readPlaces, homesOf, readList, weightOf, mergeStyles, overlayBands, layoutLabels, priceAt, distanceToLine, straighten, stepLine, unitOf, inUnit, barLabel, toneColor, wavePeaks, readTone, readGroups, pickerState, ink, withAlpha, WEIGHTS } = require(JS + "chart-indicators.js");
const IndicatorGroups = require(JS + "indicators/groups.js");
const { ITEMS, GROUPS, PARTS, PAIRS, TONES, itemsOf, fits } = IndicatorGroups;
const { TA, Indicators } = globalThis;

const close = (actual, expected, eps = 1e-9) =>
  assert.ok(Math.abs(actual - expected) < eps, `${actual} ≠ ${expected}`);

/* Nến giả lập có giá ngẫu nhiên nhưng cố định (để test lặp lại được). */
function fakeCandles(n, seed = 7) {
  let s = seed;
  const rnd = () => ((s = (s * 16807) % 2147483647) / 2147483647);
  const out = [];
  let price = 100;
  for (let i = 0; i < n; i++) {
    const open = price;
    price = Math.max(1, price + (rnd() - 0.5) * 6);
    const high = Math.max(open, price) + rnd() * 2;
    const low = Math.min(open, price) - rnd() * 2;
    out.push({ time: 1700000000 + i * 86400, open, high, low, close: price, volume: 1000 });
  }
  return out;
}

const midOf = (candles, end, n) => {
  const win = candles.slice(end - n + 1, end + 1);
  return (Math.max(...win.map((c) => c.high)) + Math.min(...win.map((c) => c.low))) / 2;
};

test("SMA, WMA: n phiên gần nhất, ô thiếu dữ liệu là null", () => {
  assert.deepEqual(TA.sma([1, 2, 3, 4, 5], 3), [null, null, 2, 3, 4]);
  // WMA 3 tại phiên cuối: (3×5 + 2×4 + 1×3) ÷ 6
  assert.deepEqual(TA.wma([1, 2, 3, 4, 5], 3), [null, null, 14 / 6, 20 / 6, 26 / 6]);
});

test("EMA, RMA: khởi đầu bằng SMA rồi làm mượt", () => {
  const ema = TA.ema([1, 2, 3, 4, 5], 3); // α = 0.5
  assert.deepEqual(ema.slice(0, 2), [null, null]);
  close(ema[2], 2);
  close(ema[3], 2 + 0.5 * (4 - 2));
  close(ema[4], 3 + 0.5 * (5 - 3));

  const rma = TA.rma([1, 2, 3, 4, 5], 3); // α = 1/3
  close(rma[2], 2);
  close(rma[3], 2 + (4 - 2) / 3);
});

test("EMA bỏ qua đoạn null ở đầu (dùng cho chuỗi dẫn xuất như MACD)", () => {
  const ema = TA.ema([null, null, 1, 2, 3], 2);
  assert.deepEqual(ema.slice(0, 3), [null, null, null]);
  close(ema[3], 1.5);
});

test("Ichimoku khớp định nghĩa (Đỉnh cao nhất n phiên + Đáy thấp nhất n phiên) ÷ 2", () => {
  const candles = fakeCandles(300);
  const p = Indicators.defaults(Indicators.get("ichimoku"));
  assert.deepEqual(p, { tenkan: 9, kijun: 17, senkouB: 26, shift: 26, chikou: 26, dg1: 65, dg2: 129 });

  const out = Indicators.compute("ichimoku", candles, p);
  assert.equal(out.tenkan[7], null);
  assert.equal(out.kijun[15], null);
  assert.equal(out.dg2[127], null);
  for (const i of [8, 16, 25, 64, 128, 200, 299]) {
    if (i >= 8) close(out.tenkan[i], midOf(candles, i, 9));
    if (i >= 16) close(out.kijun[i], midOf(candles, i, 17));
    if (i >= 25) close(out.senkouB[i], midOf(candles, i, 26));
    if (i >= 64) close(out.dg1[i], midOf(candles, i, 65));
    if (i >= 128) close(out.dg2[i], midOf(candles, i, 129));
    if (i >= 16) close(out.senkouA[i], (out.tenkan[i] + out.kijun[i]) / 2);
    assert.equal(out.chikou[i], candles[i].close);
  }
});

test("Ichimoku nhận tham số riêng", () => {
  const candles = fakeCandles(100);
  const out = Indicators.compute("ichimoku", candles, { tenkan: 5, kijun: 10 });
  close(out.tenkan[50], midOf(candles, 50, 5));
  close(out.kijun[50], midOf(candles, 50, 10));
  close(out.senkouB[50], midOf(candles, 50, 26)); // không truyền → mặc định
});

test("Ichimoku: Senkou vẽ tới trước, Chikou vẽ lùi theo offset của plot", () => {
  const def = Indicators.get("ichimoku");
  const p = Indicators.defaults(def);
  const offset = (key) => def.plots.find((x) => x.key === key).offset(p);
  assert.equal(offset("senkouA"), 26);
  assert.equal(offset("senkouB"), 26);
  assert.equal(offset("cloud"), 26);
  assert.equal(offset("chikou"), -26);
});

test("Chuẩn hóa tham số: kẹp min/max, giá trị hỏng về mặc định", () => {
  const def = Indicators.get("ichimoku");
  const p = Indicators.normalize(def, { tenkan: 0, kijun: "abc", senkouB: 9999, shift: 12.6 });
  assert.equal(p.tenkan, 1);
  assert.equal(p.kijun, 17);
  assert.equal(p.senkouB, 500);
  assert.equal(p.shift, 13);

  const tenkan = def.params[0];
  assert.deepEqual(Indicators.check(tenkan, "12"), { ok: true, value: 12 });
  assert.equal(Indicators.check(tenkan, "").ok, false);
  assert.equal(Indicators.check(tenkan, "1.5").ok, false);
  assert.equal(Indicators.check(tenkan, "0").ok, false);

  const ma = Indicators.get("ma");
  assert.equal(Indicators.normalize(ma, { type: "XYZ" }).type, "SMA");
  assert.equal(Indicators.check(ma.params[0], "EMA").ok, true);
});

test("MA chọn được loại; RSI giữ nguyên cách tính cũ", () => {
  const candles = fakeCandles(60);
  const closes = candles.map((c) => c.close);
  assert.deepEqual(Indicators.compute("ma", candles, { type: "EMA", period: 10 }).ma, TA.ema(closes, 10));
  assert.deepEqual(Indicators.compute("rsi", candles, {}).rsi, TA.rsi(closes, 14));
});

test("Trục thời gian khung Ngày: phiên tương lai bỏ thứ Bảy, Chủ nhật", () => {
  const thu = Date.UTC(2026, 11, 10) / 1000; // thứ Năm 10/12/2026
  const fri = thu + 86400;
  const axis = makeTimeAxis([thu, fri], "D");
  const day = (i) => new Date(axis.at(i) * 1000).toISOString().slice(0, 10);
  assert.equal(axis.at(1), fri);
  assert.equal(day(2), "2026-12-14"); // thứ Hai
  assert.equal(day(6), "2026-12-18"); // thứ Sáu
  assert.equal(day(7), "2026-12-21"); // thứ Hai tuần sau
  assert.equal(axis.at(-1), undefined);
});

test("Trục thời gian khung phút: lặp lại giờ giao dịch đã thấy, sang ngày làm việc kế tiếp", () => {
  const fri = Date.UTC(2026, 11, 11) / 1000; // thứ Sáu, giờ đã cộng múi giờ VN
  const times = [9 * 3600, 9.5 * 3600, 14 * 3600, 14.5 * 3600].map((t) => fri + t);
  const axis = makeTimeAxis(times, "30");
  const at = (i) => new Date(axis.at(i) * 1000).toISOString().slice(0, 16);
  assert.equal(at(4), "2026-12-14T09:00"); // thứ Hai, mở phiên
  assert.equal(at(5), "2026-12-14T09:30");
  assert.equal(at(7), "2026-12-14T14:30");
  assert.equal(at(8), "2026-12-15T09:00");
});

test("Khung Tuần, Tháng: gộp từ nến ngày theo đầu kỳ, phiên nghỉ không làm lệch kỳ", () => {
  const day = (iso) => Date.parse(iso + "T00:00:00Z") / 1000;
  const bar = (iso, open, high, low, close, volume) => ({ time: day(iso), open, high, low, close, volume });
  const daily = [
    bar("2026-11-26", 10, 12, 9, 11, 100), // thứ Năm
    bar("2026-11-27", 11, 13, 10, 12, 200),
    bar("2026-12-01", 12, 12, 8, 9, 300), // thứ Hai 30/11 nghỉ
    bar("2026-12-02", 9, 15, 9, 14, 400),
  ];
  assert.deepEqual(TA.group(daily, "W"), [bar("2026-11-23", 10, 13, 9, 12, 300), bar("2026-11-30", 12, 15, 8, 14, 700)]);
  assert.deepEqual(TA.group(daily, "M"), [bar("2026-11-01", 10, 13, 9, 12, 300), bar("2026-12-01", 12, 15, 8, 14, 700)]);
  assert.equal(daily[0].high, 12); // không sửa nến ngày gốc
  for (const iso of ["2026-12-14", "2026-12-18", "2026-12-20"]) assert.equal(TA.periodStart(day(iso) + 3600, "W"), day("2026-12-14"));
  assert.equal(TA.periodStart(day("2024-02-29"), "M"), day("2024-02-01"));
  // Không có khối lượng (chỉ số cũ) thì không bịa ra số 0.
  assert.equal(TA.group([{ time: day("2026-12-01"), open: 1, high: 1, low: 1, close: 1 }], "M")[0].volume, undefined);
});

test("Heikin Ashi: đóng là trung bình 4 giá, mở nối từ nến HA trước, cao thấp bao cả mở đóng HA", () => {
  const ha = TA.heikinAshi([
    { time: 1, open: 10, high: 12, low: 9, close: 11 },
    { time: 2, open: 11, high: 11.2, low: 10, close: 10.4 },
  ]);
  // Nến 1: đóng (10 + 12 + 9 + 11) / 4 = 10,5; mở (10 + 11) / 2 = 10,5; cao 12, thấp 9
  assert.deepEqual(ha[0], { time: 1, open: 10.5, high: 12, low: 9, close: 10.5 });
  // Nến 2: đóng (11 + 11,2 + 10 + 10,4) / 4 = 10,65; mở (10,5 + 10,5) / 2 = 10,5; cao max(11,2; 10,5; 10,65) = 11,2
  close(ha[1].close, 10.65);
  assert.equal(ha[1].open, 10.5);
  assert.equal(ha[1].high, 11.2);
  assert.equal(ha[1].low, 10);
  assert.deepEqual(TA.heikinAshi([]), []);
});

test("Khung 4 giờ: mỗi phiên hai nến sáng, chiều, gộp từ nến nhỏ hơn; nến tương lai sang đúng buổi kế tiếp", () => {
  const at = (iso) => Date.parse(iso + ":00+07:00") / 1000; // giờ Việt Nam → unix giây UTC như nguồn trả
  const bar = (iso, open, high, low, close, volume) => ({ time: at(iso), open, high, low, close, volume });
  const source = [
    bar("2026-12-17T14:30", 9, 10, 8, 9.5, 50),
    bar("2026-12-18T09:00", 10, 12, 9, 11, 100),
    bar("2026-12-18T11:30", 11, 13, 10, 12, 200), // chỉ số có nến 11:30
    bar("2026-12-18T12:45", 12, 12, 11, 11, 300), // và 12:45: thuộc buổi chiều
    bar("2026-12-18T14:30", 11, 14, 7, 8, 400),
  ];
  const halves = TA.group(source, "240");
  assert.deepEqual(halves, [
    bar("2026-12-17T13:00", 9, 10, 8, 9.5, 50),
    bar("2026-12-18T09:00", 10, 13, 9, 12, 300),
    bar("2026-12-18T13:00", 12, 14, 7, 8, 700),
  ]);
  // Trục thời gian nhận giờ đã cộng 7 tiếng. 18/12/2026 là thứ Sáu: buổi kế tiếp là sáng thứ Hai.
  const axis = makeTimeAxis(halves.map((c) => c.time + 7 * 3600), "240");
  const clock = (i) => new Date(axis.at(i) * 1000).toISOString().slice(0, 16);
  assert.deepEqual([3, 4, 5].map(clock), ["2026-12-21T09:00", "2026-12-21T13:00", "2026-12-22T09:00"]);
});

test("Trục thời gian khung Tuần, Tháng: sang đầu kỳ kế tiếp, qua năm mới vẫn đúng", () => {
  const day = (iso) => Date.parse(iso + "T00:00:00Z") / 1000;
  const week = makeTimeAxis([day("2026-12-07"), day("2026-12-14")], "W");
  assert.deepEqual([2, 3, 4].map((i) => week.at(i)), ["2026-12-21", "2026-12-28", "2027-01-04"].map(day));
  const month = makeTimeAxis([day("2026-11-01"), day("2026-12-01")], "M");
  assert.deepEqual([2, 3, 4].map((i) => month.at(i)), ["2027-01-01", "2027-02-01", "2027-03-01"].map(day));
});

test("placeLine / placeCloud dịch giá trị đúng số phiên", () => {
  // Phiên tương lai lặp lại các mốc 10, 20, 30 giây của ngày làm việc kế tiếp (1970-01-02).
  const axis = makeTimeAxis([10, 20, 30], "1");
  assert.deepEqual(placeLine([1, null, 3], 2, axis), [
    { time: 30, value: 1 },
    { time: 86400 + 20, value: 3 },
  ]);
  assert.deepEqual(placeLine([1, 2, 3], -2, axis), [{ time: 10, value: 3 }]);
  assert.deepEqual(placeCloud([5, 6, null], [4, 7, 1], 1, axis), [
    { time: 20, upper: 5, lower: 4 },
    { time: 30, upper: 6, lower: 7 },
  ]);
});

test("Chồng lên nến: các dải xếp kín đáy khung nến, không đè nhau, cả cụm không quá 60%", () => {
  assert.deepEqual(overlayBands(0), []);
  for (const n of [1, 2, 3, 4, 8]) {
    const bands = overlayBands(n);
    assert.equal(bands.length, n);
    assert.equal(bands[n - 1].bottom, 0); // dải cuối (Khối lượng) sát đáy
    assert.ok(bands[0].top >= 0.4);
    bands.forEach((b, k) => {
      assert.ok(b.top < 1 - b.bottom, "dải phải có chiều cao");
      if (k) assert.ok(1 - bands[k - 1].bottom <= b.top, "dải trên phải kết thúc trước dải dưới");
    });
  }
});

test("Chỗ đặt chỉ báo: bản lưu cũ hoặc hỏng về mặc định, trang thường và toàn màn hình nhớ riêng", () => {
  const standard = { own: { page: "own", full: "over" }, price: { page: "over", full: "over" } };
  for (const pane of ["own", "price"]) {
    for (const saved of [undefined, null, "own", {}, { page: "x", full: 3 }]) assert.deepEqual(readPlaces(saved, pane), standard[pane]);
  }
  assert.deepEqual(readPlaces({ page: "over" }, "own"), { page: "over", full: "over" });
  assert.deepEqual(readPlaces({ full: "own", khac: 1 }, "own"), { page: "own", full: "own" });
  assert.deepEqual(readPlaces({ page: "own" }, "price"), { page: "own", full: "over" });
});

test("Bản lưu trước khi Ichimoku, MA tách khung được: chúng vẫn nằm trên nến, RSI giữ chỗ người dùng đã chọn", () => {
  const places = { page: "own", full: "over" };
  const list = [{ type: "ichimoku", places }, { type: "rsi", places: { page: "over", full: "own" } }, { type: "khong-co", places }, null];
  for (const old of [list, { version: 2, list }]) {
    const read = readList(old);
    assert.equal(readPlaces(read[0].places, "price").page, "over");
    assert.deepEqual(read.slice(1), list.slice(1));
  }
  for (const version of [3, 4]) { // từ bản 3: "own" là do người dùng chọn
    const read = readList({ version, list });
    assert.deepEqual([read[0].places, ...read.slice(1)], [places, ...list.slice(1)]);
  }
  for (const bad of [null, 5, "x", {}, { list: 1 }]) assert.equal(readList(bad), null);
});

test("Bản lưu trước bản 9: Ichimoku dự phóng về đúng 9 – 17 – 26 – 26 – 26; 65 – 129, kể cả số tự đặt, một lần; Ichimoku Trịnh Phát giữ số", () => {
  const def = Indicators.get("ichimoku-forecast");
  const open = (version, params, type = def.id) => {
    const [spec] = readList({ version, list: [{ type, params, places: { page: "over" } }] });
    const { tenkan, kijun, senkouB, shift, chikou, dg1, dg2, ahead } = Indicators.defaults(Indicators.get(type), spec.params);
    return [tenkan, kijun, senkouB, shift, chikou, dg1, dg2, ahead];
  };
  const old = { tenkan: 17, kijun: 26, senkouB: 52, shift: 30, chikou: 30, dg1: 60, dg2: 120, ahead: 15 };
  for (const version of [0, 3, 8]) assert.deepEqual(open(version, old), [9, 17, 26, 26, 26, 65, 129, 15]); // tầm dự phóng tự đặt vẫn giữ
  assert.deepEqual(open(9, old), [17, 26, 52, 30, 30, 60, 120, 15]); // đặt lại số khác sau khi đã chuyển thì giữ
  assert.deepEqual(open(3, { tenkan: 7 }, "ichimoku").slice(0, 3), [7, 17, 26]);
  // Hai Ichimoku cùng một bộ số mặc định.
  for (const id of ["ichimoku", "ichimoku-forecast"]) assert.deepEqual(open(9, {}, id).slice(0, 7), [9, 17, 26, 26, 26, 65, 129]);
});

test("Đường và dải tím Dự đoán AI mặc định hiện, thay mũi tên giá và vùng vận động trắng; bản lưu cũ còn kiểu của hai phần đó vẫn mở được, kiểu khác giữ", () => {
  const def = Indicators.get("ichimoku-forecast");
  for (const key of ["pricePath", "priceRange"]) assert.ok(!def.plots.some((x) => x.key === key), key); // không còn vẽ (28/12/2026)
  for (const version of [4, 11, 12]) {
    const saved = { priceRange: { visible: false }, pricePath: { visible: false }, kijun: { visible: false } };
    const [spec] = readList({ version, list: [{ type: def.id, params: { tenkan: 9, kijun: 17, senkouB: 26 }, styles: saved }] });
    const styles = mergeStyles(def, {}, spec.styles);
    assert.deepEqual([styles.aiPath.visible, styles.aiBand.visible, styles.kijun.visible, Indicators.defaults(def, spec.params).kijun], [true, true, false, 17]);
  }
});

test("Bản lưu trước bản 12 bỏ chỉ báo Tổng hợp riêng (đã gộp vào Ichimoku dự phóng), chỉ báo khác giữ nguyên", () => {
  assert.equal(Indicators.get("tong-hop"), undefined); // không còn trong hộp ƒx
  assert.deepEqual(readList({ version: 11, list: [{ type: "tong-hop" }, { type: "rsi" }] }).map((x) => x.type), ["rsi"]);
  const def = Indicators.get("ichimoku-forecast");
  for (const key of ["aiPath", "aiBand", "outlook"]) assert.ok(def.priceOnly.includes(key), key); // dự phóng chạy nền vẫn hiện
  // Mũi tên Tổng hợp và đường giữa vùng gộp vào mũi tên giá trắng (25/12/2026), rồi cả hai nhường chỗ cho Dự đoán AI: không còn phần vẽ riêng
  for (const key of ["priceMid", "lean"]) assert.ok(!def.plots.some((x) => x.key === key) && !def.priceOnly.includes(key), key);
  assert.equal(def.cardPlot, "outlook");
});

test("Bản lưu có dự phóng 26 nến (mặc định cũ) chuyển sang 10 nến một lần; số người dùng tự đặt thì giữ", () => {
  const def = Indicators.get("ichimoku-forecast");
  const open = (version, params) => {
    const [spec] = readList({ version, list: [{ type: def.id, params }] });
    const { tenkan, ahead, kumo, dg1 } = Indicators.defaults(def, spec.params);
    return [tenkan, ahead, kumo, dg1];
  };
  const old = { tenkan: 17, kijun: 26, senkouB: 52, ahead: 26, kumo: 12, dg1: 60 };
  assert.deepEqual(open(5, old), [9, 10, 12, 65]); // bộ số Ichimoku cũng về 9 – 17 – 26; 65 – 129 (bản 9)
  assert.deepEqual(open(6, old), [9, 26, 12, 65]); // chọn lại 26 sau khi đã chuyển
  assert.deepEqual(open(5, { ...old, ahead: 15 }), [9, 15, 12, 65]);
  assert.deepEqual(open(9, old), [17, 26, 12, 60]);
  assert.deepEqual(open(5), [9, 10, 26, 65]);
  // Mây dự phóng mặc định 10 nến trước bản 14: nay dài theo số nến dự phóng, số tự đặt khác 10 thì giữ.
  assert.deepEqual([open(13, { kumo: 10 })[2], open(13, { kumo: 12 })[2], open(14, { kumo: 10 })[2]], [26, 12, 10]);
});

test("Dự phóng chạy nền: các phần còn vẽ là plot có thật; bản lưu trước bản 11, dự phóng của người dùng thành chạy nền một lần", () => {
  const def = Indicators.get("ichimoku-forecast");
  const keys = def.plots.map((p) => p.key);
  for (const key of def.priceOnly) assert.ok(keys.includes(key), key);
  assert.ok(def.priceOnly.includes("aiPath") && !def.priceOnly.includes("tenkan") && !def.priceOnly.includes("cloudAhead"));
  const own = { type: def.id, params: { ahead: 15 } };
  const grouped = { type: def.id, item: "ichimoku", lent: null };
  const [mine, group, rsi] = readList({ version: 10, list: [own, grouped, { type: "rsi" }] });
  assert.equal(mine.priceOnly, true); // bật bằng nút Dự phóng: từ nay chạy nền khi không có nhóm Ichimoku
  assert.equal(group.priceOnly, undefined); // của nhóm: vẫn vẽ đủ
  assert.equal(rsi.priceOnly, undefined);
  assert.equal(readList({ version: 11, list: [own] })[0].priceOnly, undefined); // đã chuyển rồi thì để nguyên
});

test("Hai Ichimoku trong hộp ƒx: Trịnh Phát và bộ số gốc; bản lưu cũ có Ichimoku Trịnh Phát chuyển sang, không kèm dự phóng, vẫn vẽ như trước", () => {
  const merged = Indicators.get("ichimoku-forecast");
  assert.deepEqual(Indicators.list().filter((d) => /ichimoku/i.test(d.name)).map((d) => d.name), ["Ichimoku Trịnh Phát", "Ichimoku"]);
  assert.equal(merged.name, "Ichimoku Trịnh Phát");
  assert.deepEqual([Indicators.current("ichimoku"), Indicators.current("rsi"), Indicators.current("khong-co")], ["ichimoku-forecast", "rsi", "khong-co"]);
  const [spec, rsi] = readList({ version: 12, list: [{ type: "ichimoku", params: { kijun: 20 }, styles: { chikou: { visible: false }, dg1: { color: "#123456" } } }, { type: "rsi" }] });
  assert.deepEqual([spec.type, !!spec.project, !!spec.priceOnly, spec.params.kijun, "was" in spec, rsi.type], ["ichimoku-forecast", false, false, 20, false, "rsi"]);
  const styles = mergeStyles(merged, {}, spec.styles);
  assert.deepEqual([styles.chikou.visible, styles.dg1.color, styles.tenkan.visible, styles.thinClouds.visible, styles.zones.visible], [false, "#123456", true, false, false]);
});

test("Bản lưu trước bản 13: dự phóng người dùng tự bật thì vẫn chạy, do nhóm bật hoặc đang ẩn thì thôi; từ bản 13 để nguyên", () => {
  const type = "ichimoku-forecast";
  const project = (spec) => !!readList({ version: 12, list: [{ type, ...spec }] })[0].project;
  assert.equal(project({ priceOnly: true }), true);
  assert.equal(project({ priceOnly: true, hidden: true }), false);
  assert.equal(project({ item: "ichimoku", lent: null }), false);
  assert.equal(project({ item: "ichimoku", lent: "shown" }), true);
  assert.equal(project({ item: "ichimoku", lent: "hidden" }), false);
  const now = [{ type, priceOnly: true }, { type, project: true }];
  assert.deepEqual(readList({ version: 13, list: now }), now);
  // Cài đặt của nhóm đang tắt: cả loại cũ lẫn mới, không mục nào bị mất, không kèm dự phóng.
  const { rest } = readGroups({ version: 12, groups: [], rest: { ichimoku: { type, params: { kijun: 20 }, item: "ichimoku", lent: null }, rsi: { type: "rsi" } } });
  assert.deepEqual([rest.ichimoku.params.kijun, rest.ichimoku.project, rest.rsi.type], [20, false, "rsi"]);
});

test("Biểu đồ cũ có cả hai Ichimoku cùng bộ số thì chỉ giữ một bản, đủ đường; khác bộ số thì giữ cả hai", () => {
  const type = "ichimoku-forecast";
  const plain = { type: "ichimoku" };
  const join = (...list) => readList({ version: 12, list });
  // Dự phóng chạy nền + Ichimoku tự thêm: một bản, thôi chạy nền, vẫn dự phóng.
  const both = join({ type, priceOnly: true, params: { ahead: 15 } }, plain);
  assert.deepEqual([both.length, both[0].type, !!both[0].priceOnly, both[0].project, both[0].params.ahead], [1, type, false, true, 15]);
  // Của nhóm: tắt nhóm thì Ichimoku người dùng tự thêm phải còn, nên bản giữ lại là bản mượn đang hiện.
  const grouped = join(plain, { type, item: "ichimoku", lent: null });
  assert.deepEqual([grouped.length, grouped[0].item, grouped[0].lent, !!grouped[0].project], [1, "ichimoku", "shown", false]);
  // Một bản đang ẩn nhường bản đang hiện.
  const hidden = join({ type, priceOnly: true, hidden: true }, plain);
  assert.deepEqual([hidden.length, !!hidden[0].hidden, !!hidden[0].project, !!hidden[0].priceOnly], [1, false, false, false]);
  const away = join({ type, priceOnly: true }, { ...plain, hidden: true });
  assert.deepEqual([away.length, !!away[0].priceOnly, away[0].project], [1, true, true]);
  assert.equal(join({ type, priceOnly: true }, { ...plain, params: { kijun: 20 } }).length, 2);
});

test("Dự phóng đang tắt: vẫn đủ đường Ichimoku, mây mỏng, vùng đỡ cản; không có đường, chú thích dự phóng, không hỏi dữ liệu AI, VNINDEX", () => {
  const def = Indicators.get("ichimoku-forecast");
  const candles = fakeCandles(300);
  const params = Indicators.defaults(def);
  const [on, out] = [{ res: "D" }, { res: "D", project: false }].map((ctx) => def.compute(candles, params, ctx));
  for (const key of ["tenkan", "kijun", "senkouA", "senkouB", "chikou", "dg1", "dg2"]) assert.deepEqual(out[key], on[key], key);
  assert.equal(out.gap, null); // vòng khoanh khe mây chỉ vẽ khi bật dự phóng
  for (const key of ["thinClouds", "zones", "trendlines"]) assert.equal(JSON.stringify(out[key]), JSON.stringify(on[key]), key);
  assert.ok(on.forecast.lines.length && on.senkouAAhead);
  assert.ok(!out.forecast.lines.length && !out.senkouAAhead && !out.pricePath && !out.aiPath && !out.drawnAhead && !out.past && !out.info.outlook);
  const labels = (o) => def.legend(o).map((r) => r.label);
  const [all, few] = [labels(on), labels(out)];
  assert.ok(few.length && few.length < all.length && few.every((label) => all.includes(label)));
  for (const label of ["Khe mây", "Kijun đa khung"]) assert.ok(few.includes(label), label);
  assert.ok(!few.includes("Chạm vùng trước"));
  // Khai báo phần dự phóng phải là phần vẽ, tham số có thật; mọi phần vẽ lúc chạy nền đều thuộc dự phóng.
  for (const key of def.forecastPlots) assert.ok(def.plots.some((p) => p.key === key), key);
  for (const key of def.forecastParams) assert.ok(def.params.some((p) => p.key === key), key);
  for (const key of def.priceOnly) assert.ok(def.forecastPlots.includes(key), key);
  assert.equal(def.compute(fakeCandles(12), params, { res: "D", project: false }).info, undefined); // mã mới niêm yết
});

test("Admin tắt hiển thị chỉ báo, dự phóng của một tài khoản: mất ở nhóm; nhóm không còn gì thì bỏ; admin và khi không đăng nhập thì không", () => {
  const { offDef, offForecast, lockedItem, list, itemsOf } = IndicatorGroups;
  const perms = [...GROUPS.map((g) => `ind.${g.id}`), "show.forecast", ...Indicators.list().map((d) => `show.${d.id}`)];
  const as = (role, without, check) => {
    globalThis.STOCKBOARD_USER = { role, perms: perms.filter((k) => !without.includes(k)) };
    try { check(); } finally { delete globalThis.STOCKBOARD_USER; }
  };
  assert.deepEqual([offDef("rsi"), offForecast(), lockedItem("rsi")], [false, false, false]);
  as("client", [], () => assert.deepEqual(list().map((g) => g.items), GROUPS.map((g) => g.items)));
  as("client", ["show.rsi", "show.forecast"], () => {
    assert.deepEqual([offDef("rsi"), offDef("mfi"), offForecast(), lockedItem("rsi"), lockedItem("mfi")], [true, false, true, true, false]);
    assert.ok(!itemsOf(["trade"]).includes("rsi") && itemsOf(["trade"]).includes("ichimoku")); // tắt dự phóng không làm mất Ichimoku
  });
  as("client", ["show.ichimoku-forecast"], () => assert.ok(!itemsOf(["trade"]).includes("ichimoku") && !offForecast()));
  as("client", ["show.psy", "show.ulcer", "show.bachtuoc"], () => assert.ok(!list().some((g) => g.id === "mood")));
  as("admin", ["show.rsi", "show.forecast"], () => assert.deepEqual([offDef("rsi"), offForecast()], [false, false]));
});

test("Hai Ichimoku chung màu, độ đậm (Chikou đậm nhất); bản lưu trước bản 9 về màu, độ đậm mới một lần, Chikou dự phóng hiện lên", () => {
  const color = (id, key) => Indicators.get(id).plots.find((x) => x.key === key).color;
  const LINES = ["tenkan", "kijun", "chikou", "dg1", "dg2"];
  assert.deepEqual(LINES.map((key) => color("ichimoku", key)), ["#2962ff", "#b71c1c", "#43a047", "#ffd600", "#ff8f00"]); // xanh biển, nâu đỏ, xanh lá, vàng, cam
  for (const key of LINES) assert.equal(color("ichimoku-forecast", key), color("ichimoku", key), key);
  const weights = (id) => LINES.map((key) => weightOf(Indicators.get(id).plots.find((x) => x.key === key)));
  for (const id of ["ichimoku", "ichimoku-forecast"]) assert.deepEqual(weights(id), [3, 3, 4, 3, 3]);

  const saved = { dg1: { visible: false, color: "#E040FB", weight: 2 }, dg2: { color: "#123456" }, chikou: { visible: false, weight: 1 }, senkouB: { color: "#654321" } };
  const open = (version, type) => mergeStyles(Indicators.get(type), {}, readList({ version, list: [{ type, styles: saved }] })[0].styles);
  for (const type of ["ichimoku-forecast", "ichimoku"]) {
    const s = open(8, type);
    // Ẩn / hiện các đường và màu của đường khác (mép mây) vẫn giữ.
    assert.deepEqual([s.dg1.visible, s.dg1.color, s.dg1.weight, s.dg2.color, s.chikou.weight, s.senkouB.color], [false, "#ffd600", 3, "#ff8f00", 4, "#654321"], type);
    const kept = open(9, type); // chọn lại sau khi đã chuyển thì giữ
    assert.deepEqual([kept.dg1.color, kept.dg1.weight, kept.dg2.color, kept.chikou.weight, kept.chikou.visible], ["#e040fb", 2, "#123456", 1, false], type);
  }
  assert.equal(open(8, "ichimoku-forecast").chikou.visible, true); // trước đây ẩn sẵn: nay hiện ở mọi nhóm có Ichimoku
  assert.equal(open(8, "ichimoku").chikou.visible, false); // Chikou Trịnh Phát vốn hiện: ai đã tắt thì giữ
  assert.equal(mergeStyles(Indicators.get("ichimoku-forecast"), {}, {}).chikou.visible, true);
  // Trendline tự nối: mặc định ẩn, bản lưu trước bản 7 ẩn theo một lần, bật lại thì giữ.
  const trend = (version) => mergeStyles(Indicators.get("ichimoku-forecast"), {}, readList({ version, list: [{ type: "ichimoku-forecast", styles: { trendlines: { visible: true } } }] })[0].styles).trendlines.visible;
  assert.deepEqual([trend(6), trend(7), trend(8)], [false, true, true]);
});

test("Khối lượng mặc định nằm trong khung nến ở cả trang thường và toàn màn hình; bản lưu trước bản 9 cũng về đó một lần", () => {
  const volume = Indicators.get("volume");
  assert.deepEqual(homesOf(volume, null), { page: "over", full: "over" });
  assert.deepEqual(homesOf(volume, ITEMS.volume), { page: "over", full: "over" }); // cả khi là mục của nhóm Khối lượng
  assert.deepEqual(homesOf(Indicators.get("rsi"), ITEMS.rsi), { page: "own", full: "own" }); // mục khác của nhóm vẫn có khung riêng
  assert.deepEqual(homesOf(Indicators.get("rsi"), null), { page: "own", full: "over" });
  const places = (version) => {
    const [spec] = readList({ version, list: [{ type: "volume", places: { page: "own", full: "own" } }] });
    return readPlaces(spec.places, volume.pane, homesOf(volume, null));
  };
  assert.deepEqual(places(8), { page: "over", full: "over" });
  assert.deepEqual(places(9), { page: "own", full: "own" }); // người dùng tách ra pane riêng sau đó thì giữ
  // Cột rõ như khi còn ở khung riêng, trong suốt và vẽ đè lên nến (người dùng yêu cầu 22/12/2026): chỗ giá và khối lượng chồng
  // nhau vẫn thấy cả hai; không bị làm nhạt thêm vì nằm trên nến (def.home).
  assert.equal(volume.plots.find((p) => p.key === "volume").alpha, 0.6);
  assert.equal(volume.home, "over");
  assert.equal(volume.front, true);
  assert.ok(ALL.filter((name) => name !== "volume").every((name) => !Indicators.get(name).front)); // chỉ báo khác vẫn nằm sau nến
});

test("Khối lượng: một đơn vị cho cả mã theo mức thường gặp 60 phiên gần nhất, trục và chú giải cùng đơn vị", () => {
  const unit = (values) => unitOf(values)[1];
  assert.equal(unit([...new Array(100).fill(5e6), ...new Array(60).fill(800)]), ""); // chỉ xét 60 phiên gần nhất
  assert.equal(unit(new Array(60).fill(12_500)), "K");
  assert.equal(unit([...new Array(31).fill(3e6), ...new Array(29).fill(900)]), "M"); // trung vị, không phải trung bình
  assert.equal(unit([2e9, 3e9, null, 0, 4e9]), "B"); // bỏ ô trống và phiên không khớp
  assert.equal(unit([]), "");
  assert.equal(inUnit(1_234_567, unitOf([2e6])), "1,23 M");
  assert.equal(inUnit(500, unitOf([2e6])), "0 M");
  assert.equal(inUnit(12_345, unitOf([9])), "12.345");
  assert.equal(inUnit(null, unitOf([2e6])), "—");
});

test("Nhãn cuối đường: không đè nhau, đúng thứ tự giá, và không tràn khỏi đáy khung", () => {
  const item = (name, y, x = 0) => ({ name, x, y, w: 50 });
  const check = (items, height) => {
    const out = layoutLabels(items, height);
    assert.equal(out.length, items.length);
    out.forEach((a, i) => out.slice(i + 1).forEach((b) => {
      if (a.x >= b.x + b.w || b.x >= a.x + a.w) return;
      assert.ok(b.y - a.y >= 15 - 1e-9, `${a.name} đè ${b.name}, hoặc sai thứ tự`);
    }));
    for (const l of out) assert.ok(l.y >= 0 && l.y + 15 <= height, `${l.name} ra ngoài khung`);
    return out.map((l) => l.name).join("");
  };
  const near = [item("d", 197), item("a", 150), item("c", 196), item("b", 195)];
  assert.equal(check(near, 400), "abcd"); // đủ chỗ: đẩy xuống
  assert.equal(check(near, 200), "abcd"); // sát đáy: cả cụm dồn lên, thứ tự giữ nguyên
  assert.deepEqual(layoutLabels([item("a", 50), item("b", 90)], 200).map((l) => l.y), [42.5, 82.5]); // không vướng: đứng yên
  // Nhãn xác suất cao hơn nhãn thường: khoảng cách tính theo chiều cao từng nhãn.
  const tall = (name, y) => ({ ...item(name, y), h: 19 });
  assert.deepEqual(layoutLabels([tall("a", 50), item("b", 52), tall("c", 53)], 200).map((l) => l.y), [40.5, 59.5, 74.5]);
  assert.deepEqual(layoutLabels([item("a", 195), tall("b", 196)], 200).map((l) => l.y), [166, 181]);
  for (let seed = 1; seed < 400; seed++) {
    const rnd = fakeCandles(8, seed).map((c) => c.close * 7.3 % 1);
    check(rnd.map((r, k) => item(String(k), 60 + r * 200, r * 80)), 260);
  }
});

test("Độ đậm nhạt: mọi đường chỉnh được 4 mức, mặc định giữ nét cũ; giá trị lưu hỏng về mặc định", () => {
  assert.deepEqual(Object.keys(WEIGHTS), ["1", "2", "3", "4"]);
  const plotsOf = (id) => Object.fromEntries(Indicators.get(id).plots.map((p) => [p.key, p]));
  const forecast = plotsOf("ichimoku-forecast");
  assert.equal(weightOf(forecast.tenkan), 3); // Tenkan, Kijun, dao găm Đậm; Chikou Rất đậm (người dùng chọn 22/12/2026)
  assert.equal(weightOf(forecast.chikou), 4);
  assert.equal(weightOf(forecast.forecast), 3);
  assert.equal(weightOf(plotsOf("supertrend").up), 3); // width 2
  for (const key of ["cloud", "cloudAhead", "zones"]) assert.equal(weightOf(forecast[key]), 0); // không phải đường
  for (const def of Indicators.list()) {
    for (const plot of def.plots) {
      if ((plot.type || "line") === "line" && !plot.weight) assert.equal(WEIGHTS[weightOf(plot)].width, plot.width || 1, `${def.id}.${plot.key}`); // đường không khai weight giữ nét cũ
    }
  }
  const def = Indicators.get("ichimoku-forecast");
  const weight = (saved) => mergeStyles(def, {}, { forecast: { weight: saved } }).forecast.weight;
  assert.deepEqual([1, 2, 3, 4, "4"].map(weight), [1, 2, 3, 4, 4]);
  for (const bad of [undefined, 0, 5, 2.5, "x", null, {}, "toString"]) assert.equal(weight(bad), 3);
  assert.equal("weight" in mergeStyles(def, {}, { zones: { weight: 4 } }).zones, false);
  // Đoạn dự phóng chỉ để tham khảo luôn mờ hơn đoạn đáng tin, và mức sau không mờ hơn mức trước.
  const levels = Object.values(WEIGHTS);
  levels.forEach((w, k) => {
    assert.ok(w.tail < w.alpha);
    if (k) assert.ok(w.draw > levels[k - 1].draw && w.alpha >= levels[k - 1].alpha && w.tail > levels[k - 1].tail);
  });
});

/* ---------- Các chỉ báo còn lại trong docs/cong-thuc-chi-bao-ky-thuat.md ---------- */

test("Khối lượng, Ichimoku dự phóng, MFI, Vortex + đủ 12 chỉ báo của tài liệu, mỗi chỉ báo có mô tả và nhãn tham số", () => {
  const old = ALL.filter((id) => id !== "ichimoku"); // đã nhập vào ichimoku-forecast (31/12/2026)
  assert.deepEqual(Indicators.list().map((d) => d.id).slice(0, old.length), old);
  for (const d of Indicators.list()) {
    assert.ok(d.desc, `${d.id} thiếu desc`);
    for (const p of d.params) assert.ok(p.label && p.short, `${d.id}.${p.key} thiếu nhãn`);
    const out = d.compute(fakeCandles(200), Indicators.defaults(d), { closes: () => fakeCandles(200, 3).map((c) => c.close) });
    assert.equal(typeof out, "object");
  }
});

/* ---------- Ichimoku dự phóng ---------- */

/* Bộ số của trang backtest (mo_phong_backtest.py, LINES). Từ 22/12/2026 web mặc định 9 – 17 – 26 như Ichimoku Trịnh Phát, nhưng
 * công thức không đổi: các test công thức dưới đây vẫn chạy trên bộ này để so được với bản Python và giữ mẫu thử có mây dày. */
const BACKTEST = { tenkan: 17, kijun: 26, senkouB: 52 };

/* source(khung): nến "60" hoặc "D" của cùng mã, như ctx.source trên web; không có thì chỉ gộp được từ nến đang xem. */
const forecastOf = (candles, params, res = "D", source) => Indicators.compute("ichimoku-forecast", candles, { ...BACKTEST, ...params }, { res, source });

/* Trung bình của max(a, s·|Z|) bằng tích phân số, để không dùng lại công thức trong code. */
function meanMax(a, s) {
  const dz = 0.001;
  let sum = 0;
  for (let z = dz / 2; z < 9; z += dz) sum += Math.max(a, s * z) * Math.exp(-(z * z) / 2);
  return (sum * dz * 2) / Math.sqrt(2 * Math.PI);
}
const within = (a, b, tol) => assert.ok(Math.abs(a - b) <= tol, `${a} khác ${b}`);

const still = (candles, path) => [...candles, ...path.map((v) => ({ open: v, high: v, low: v, close: v }))];

/* Trung điểm kỳ vọng của n nến, ở nến dự phóng thứ h, khi giá dao động quanh mức hiện tại. */
function wideOf(candles, atr, n, h) {
  const last = candles.length - 1;
  const price = candles[last].close;
  if (h >= n) return price; // cửa sổ không còn nến cũ
  const old = candles.slice(last + 1 - (n - h));
  const s = 0.4 * atr * Math.sqrt(h);
  return price + (meanMax(Math.max(...old.map((c) => c.high)) - price, s) - meanMax(price - Math.min(...old.map((c) => c.low)), s)) / 2;
}

test("Ichimoku dự phóng: Senkou B, dao găm = trung điểm kỳ vọng khi giá dao động hai phía, cộng nửa phần đà", () => {
  const candles = fakeCandles(300);
  const last = candles.length - 1;
  const price = candles[last].close;
  const closes = candles.slice(-20).map((c) => c.close);
  const slope = closes.reduce((acc, v, k) => acc + (k - 9.5) * v, 0) / closes.reduce((acc, _, k) => acc + (k - 9.5) ** 2, 0);

  let at = price;
  const trend = still(candles, Array.from({ length: 26 }, (_, k) => (at += slope * 0.9 ** (k + 1))));
  const flat = still(candles, new Array(26).fill(price));

  const out = forecastOf(candles);
  for (const { ahead, atr, p } of [out.info, forecastOf(candles, { ahead: 26 }).info]) {
    for (let h = 1; h <= p.ahead; h++) {
      const want = (n) => wideOf(candles, atr, n, h) + (midOf(trend, last + h, n) - midOf(flat, last + h, n)) / 2;
      const tol = atr * 1e-4;
      within(ahead.dg1[h - 1], want(65), tol);
      within(ahead.dg2[h - 1], want(129), tol);
      if (h > 10) continue; // mây chỉ dự phóng 10 nến
      within(ahead.senkouB[h - 1], want(52), tol);
      close(ahead.senkouA[h - 1], (ahead.tenkan[h - 1] + ahead.kijun[h - 1]) / 2);
    }
    assert.deepEqual([ahead.tenkan, ahead.dg2, ahead.range, ahead.senkouA, ahead.senkouB].map((v) => v.length), [p.ahead, p.ahead, p.ahead, p.ahead, p.ahead]);
  }
  assert.equal(out.info.p.ahead, 10);

  // Phần Ichimoku giữ nguyên như chỉ báo gốc.
  const origin = Indicators.compute("ichimoku", candles, { tenkan: 17, kijun: 26, senkouB: 52 });
  for (const key of Object.keys(origin)) assert.deepEqual(out[key], origin[key]);
});

/* Tính lại 200 kịch bản và hai vùng đích theo định nghĩa, từng đoạn một, để đối chiếu. Mọi mức tính bằng ATR quanh giá.
 * Đích: vùng có khe mây / mây mỏng (hoặc trendline vẽ tay) đứng trước, xếp theo điểm phần đó × sức nặng các đoạn chạm vùng.
 * Đang xem khung Ngày: tầm dưới 18 nến ưu tiên 1 giờ, 4 giờ, Ngày; tầm dài ưu tiên Ngày, Tuần, Tháng; khung khác nửa điểm.
 * line: trendline vẽ tay, mức ở nến cuối rồi ở từng nến tới; không có thì bỏ trống.
 * → { paths: [{ all: nến cũ rồi nến của đoạn, weight: theo mây, final: cộng phần ưu tiên, through }], aims: [trên, dưới], still } */
function naiveScene(candles, out, line) {
  const last = candles.length - 1;
  const { price, atr, frames, res, p } = out.info;
  const H = p.ahead; // tầm dự báo chung; quãng giá đi được tỉ lệ với căn bậc hai của số nến: 26 nến là 1 – 8 ATR
  const [least, most] = [1, 8].map((v) => v * Math.sqrt(H / 26));
  const off = (v) => (v - price) / atr;
  const atrs = TA.rma(TA.trueRange(candles), 14);
  const before = candles.slice(-26).map((c) => ({ high: off(c.high), low: off(c.low), close: off(c.close) }));
  const cloud = (k) => [out.senkouA[last - 26 + k], out.senkouB[last - 26 + k]].map(off).sort((a, b) => a - b);
  const side = cloud(0)[1] < 0 ? 1 : cloud(0)[0] > 0 ? -1 : 0;

  const paths = [];
  for (let m = 0; m < 100; m++) {
    const j = last - H - 2 * m;
    for (const way of [1, -1]) {
      const move = (v) => (way * (v - candles[j].close)) / atrs[j];
      const bars = candles.slice(j + 1, j + 1 + H).map((c) => {
        const [x, y] = [move(c.high), move(c.low)];
        return { close: move(c.close), high: Math.max(x, y), low: Math.min(x, y) };
      });
      let depth = 0;
      let through = false;
      bars.forEach((b, k) => {
        const [low, high] = cloud(k + 1);
        const into = side > 0 ? high - b.close : b.close - low;
        if (side) depth = Math.max(depth, Math.min(into, high - low));
        through ||= side !== 0 && into > high - low;
      });
      paths.push({ all: [...before, ...bars], bars, weight: Math.exp(-0.2 * depth), through });
    }
  }

  const favored = H >= 18 ? ["D", "W", "M"] : ["60", "240", "D"];
  const pointOf = (f) => (favored.includes(f.key) ? 1 : 0.5);
  const marks = frames.flatMap((f) => [
    ...(f.key === res ? [] : [{ name: `Kijun ${f.label}`, at: off(f.kijun), point: pointOf(f) }]),
    ...(f.spot ? [{ name: `${f.spot.twist ? "khe mây" : "mây mỏng"} ${f.label}`, at: off((f.spot.from + f.spot.to) / 2), point: pointOf(f), cloud: true }] : []),
  ]);
  // Mỗi khung ưu tiên có Kijun ở phía ngược lại (cách giá 0,25 – 8 ATR theo tầm): vùng có mây phía này thêm nửa điểm.
  const behind = (way) => 0.5 * frames.filter((f) => favored.includes(f.key) && -way * off(f.kijun) >= 0.25 && -way * off(f.kijun) <= most).length;
  const minor = (name, v) => v !== null && marks.push({ name, at: v, point: 0.25 });
  const nearest = (list) => [1, -1].forEach((way) => {
    const [best] = list.filter((x) => way * x.at >= least).sort((x, y) => way * (x.at - y.at));
    if (best) minor(best.name, best.at);
  });
  for (const key of ["dg1", "dg2"]) minor(key === "dg1" ? "DG65" : "DG129", out[key][last] === null ? null : off(out[key][last]));
  nearest(Array.from({ length: H }, (_, k) => ({ name: "Senkou B mây dày", at: off(out.senkouB[last - 25 + k]), size: cloud(k + 1)[1] - cloud(k + 1)[0] })).filter((x) => x.size >= 1));
  const isPeak = (key, sign) => (j) => j >= 5 && [1, 2, 3, 4, 5].every((k) => sign * candles[j][key] > sign * candles[j - k][key] && sign * candles[j][key] >= sign * candles[j + k][key]);
  const bars = Array.from({ length: 124 }, (_, k) => last - 128 + k); // 5 nến cuối chưa biết chắc là đỉnh
  nearest([...bars.filter(isPeak("high", 1)).map((j) => ({ name: "đỉnh cũ", at: off(candles[j].high) })), ...bars.filter(isPeak("low", -1)).map((j) => ({ name: "đáy cũ", at: off(candles[j].low) }))]);
  const window = candles.slice(-129);
  const [top, floor] = [Math.max(...window.map((c) => c.high)), Math.min(...window.map((c) => c.low))];
  const step = (top - floor) / 24;
  const rows = new Array(24).fill(0);
  for (const c of window) rows[Math.min(23, Math.floor(((c.high + c.low + c.close) / 3 - floor) / step))] += c.volume;
  nearest(rows.flatMap((v, k) => (v >= (1.5 * window.reduce((a, c) => a + c.volume, 0)) / 24 ? [{ name: "vùng phân phối giá", at: off(floor + (k + 0.5) * step) }] : [])));
  const shut = candles.slice(-20).map((c) => off(c.close));
  const mean = shut.reduce((a, b) => a + b, 0) / 20;
  const sigma = Math.sqrt(shut.reduce((a, b) => a + (b - mean) ** 2, 0) / 20);
  if (mean + 2 * sigma > 0) minor("dải trên Bollinger", mean + 2 * sigma);
  if (mean - 2 * sigma < 0) minor("dải dưới Bollinger", mean - 2 * sigma);

  const sum = (list) => list.reduce((a, b) => a + b, 0);
  const middle = (list) => { // mức nhỏ nhất mà từ đó trở xuống nặng ít nhất một nửa
    const half = sum(list.map((x) => x.w)) / 2 - 1e-9;
    return [...list].sort((x, y) => x.v - y.v).find((x, k, all) => sum(all.slice(0, k + 1).map((y) => y.w)) >= half).v;
  };
  const kijunOf = paths.map((x) => Array.from({ length: H }, (_, k) => midOf(x.all, 26 + k, 26)));
  const now = off(out.kijun[last]);
  const first = (test) => { const k = Array.from({ length: H }, (_, i) => i).findIndex(test); return k < 0 ? 99 : k + 1; };
  const aims = [1, -1].map((way) => {
    const edge = (b) => (way > 0 ? b.high : -b.low);
    const group = marks.filter((x) => way * x.at >= least && way * x.at <= most).map((x) => ({ ...x, away: way * x.at }));
    const meet = paths.map((x, m) => (way * now < least ? 99 : first((k) => way * kijunOf[m][k] >= 0.25 && edge(x.bars[k]) >= way * kijunOf[m][k])));
    const met = paths.flatMap((x, m) => (meet[m] < 99 ? [{ v: way * kijunOf[m][meet[m] - 1], w: x.weight }] : []));
    if (met.length) group.push({ name: "Kijun Ngày", own: true, away: middle(met), point: 1 });
    const cross = paths.map((x) => (!line || way * line[0] < least ? 99 : first((k) => way * line[k + 1] >= 0.25 && edge(x.bars[k]) >= way * line[k + 1])));
    const crossed = paths.flatMap((x, m) => (cross[m] < 99 ? [{ v: way * line[cross[m]], w: x.weight }] : []));
    if (crossed.length) group.push({ name: "trendline", drawn: true, away: middle(crossed), point: 3 });
    group.sort((x, y) => x.away - y.away);
    const zones = [];
    for (const x of group) {
      const zone = zones[zones.length - 1];
      if (zone && x.away - zone[0].away <= 0.5) zone.push(x);
      else zones.push([x]);
    }
    const done = zones.map((zone) => {
      const still = zone.filter((x) => !x.own && !x.drawn).map((x) => x.away);
      const touch = paths.map((x, m) => Math.min(first((k) => edge(x.bars[k]) >= Math.min(...still)), zone.some((y) => y.own) ? meet[m] : 99, zone.some((y) => y.drawn) ? cross[m] : 99));
      const cloud = sum(zone.filter((x) => x.cloud).map((x) => x.point));
      const score = sum(zone.map((x) => x.point)) + (cloud ? behind(way) : 0);
      const lead = cloud + sum(zone.filter((x) => x.drawn).map((x) => x.point));
      const heavy = sum(paths.map((x, m) => (touch[m] < 99 ? x.weight : 0)));
      return { away: zone[0].away, names: zone.map((x) => x.name), score, lead, touch, heavy, worth: (lead || score) * heavy, plus: cloud ? behind(way) : 0 };
    });
    const away = Math.max(least, 2 * sigma);
    const [best] = [...done].sort((x, y) => (y.lead > 0) - (x.lead > 0) || y.worth - x.worth);
    // jumped: theo điểm × sức nặng như trước 22/12/2026 thì đã chọn vùng khác.
    if (best) best.jumped = best !== [...done].sort((x, y) => y.score * y.heavy - x.score * x.heavy)[0];
    return best || { away, names: [], score: 0, touch: paths.map((x) => first((k) => edge(x.bars[k]) >= away)) };
  });

  const went = paths.map((x, m) => {
    const [up, down] = aims.map((a) => a.touch[m]);
    return up === 99 && down === 99 ? null : up === down ? (x.bars[up - 1].close > 0 ? 0 : 1) : up < down ? 0 : 1;
  });
  paths.forEach((x, m) => (x.final = x.weight * (went[m] === null ? 1 : Math.exp(0.1 * Math.min(3, aims[went[m]].score)))));
  const total = sum(paths.map((x) => x.final));
  const part = [0, 1].map((q) => sum(paths.map((x, m) => (went[m] === q ? x.final : 0))) / total);
  const still = 1 - part[0] - part[1];
  aims.forEach((a, q) => {
    a.chance = (1 - still) * (part[q] / (part[0] + part[1]) / 2 + aims[1 - q].away / (a.away + aims[1 - q].away) / 2);
    const mine = paths.flatMap((x, m) => (went[m] === q ? [{ v: a.touch[m], w: x.final }] : []));
    a.at = mine.length ? middle(mine) : H;
  });
  return { paths, aims, still, side };
}

test("Ichimoku dự phóng: Tenkan, Kijun = trung vị khi nối 100 đoạn giá cũ và bản lật ngược vào giá hiện tại, đoạn vào sâu trong mây nhẹ hơn", () => {
  for (const [seed, side, reach] of [[7, 1, 10], [6, -1, 10], [7, 1, 26], [6, -1, 26]]) { // giá trên mây, giá dưới mây
    const candles = fakeCandles(300, seed);
    const last = candles.length - 1;
    const out = forecastOf(candles, { ahead: reach });
    const { ahead, atr, price } = out.info;
    const { paths, side: where } = naiveScene(candles, out);
    const total = paths.reduce((acc, x) => acc + x.final, 0);
    for (const [key, n] of [["tenkan", 17], ["kijun", 26]]) {
      for (const h of [1, 4, 10, 17, 18, 26].filter((v) => v <= reach)) {
        const guess = (ahead[key][h - 1] - price) / atr;
        const at = paths.map((x) => ({ v: midOf(x.all, 25 + h, n), w: x.final }));
        // Trung vị: không bên nào nặng quá nửa.
        const heavy = (test) => at.reduce((acc, x) => acc + (test(x.v) ? x.w : 0), 0) / total;
        assert.ok(heavy((v) => v < guess - 1e-9) <= 0.5 && heavy((v) => v > guess + 1e-9) <= 0.5, `${key} nến ${h}`);
      }
    }
    // Xuyên mây, vượt dao găm: chỉ tính lực cản của mây, không tính phần ưu tiên của vùng đích.
    const share = (test) => paths.reduce((acc, x) => acc + (test(x) ? x.weight : 0), 0) / paths.reduce((acc, x) => acc + x.weight, 0);
    close(ahead.cloud.through, share((x) => x.through));
    for (const key of ["dg1", "dg2"]) {
      const level = (out[key][last] - price) / atr;
      close(ahead.pass[key], share((x) => x.bars.some((c) => (level > 0 ? c.close > level : c.close < level))));
    }
    assert.deepEqual([ahead.cloud.side, where], [side, side]);
  }

  // Đoạn đầu bắt đầu ở nến 14 (có ATR), cách nhau 2 nến, dài 10 nến: đủ 30 đoạn khi nến cuối là nến 14 + 58 + 10 = 82.
  assert.deepEqual([82, 83].map((n) => forecastOf(fakeCandles(n)).info.ahead.scene !== null), [false, true]);
  // Chưa đủ 30 đoạn giá cũ: quay về cách nới đỉnh/đáy, và không báo khả năng xuyên mây.
  const young = fakeCandles(80);
  const info = forecastOf(young).info;
  assert.equal(info.ahead.cloud, null);
  assert.deepEqual(info.ahead.pass, { dg1: null, dg2: null });
  for (const h of [1, 5, 10]) {
    within(info.ahead.tenkan[h - 1], wideOf(young, info.atr, 17, h), info.atr * 1e-4);
    within(info.ahead.kijun[h - 1], wideOf(young, info.atr, 26, h), info.atr * 1e-4);
  }
});

test("Ichimoku dự phóng: mây dày đẩy Tenkan, Kijun ra xa, mây mỏng gần như không; mây càng dày càng khó xuyên qua", () => {
  // Trong 10 nến giá ít khi kịp vào sâu nên mây đẩy rất nhẹ; xa hơn thì rõ dần.
  for (const [reach, strong] of [[10, 0.03], [26, 0.3]]) checkPush(reach, strong);
});

function checkPush(reach, strong) {
  const tilt = { thick: [], thin: [] };
  const through = { thick: [], thin: [] };
  for (let seed = 1; seed <= 150; seed++) {
    const candles = fakeCandles(300, seed);
    const { ahead, atr, price } = forecastOf(candles, { ahead: reach }).info;
    const { side, thick } = ahead.cloud;
    const free = forecastOf(candles, { ahead: reach, shift: 0 }).info.ahead; // không dịch mây tới trước = không có mây phía trước
    if (!side) {
      assert.equal(ahead.cloud.through, null); // trong mây: không đẩy về phía nào
      continue;
    }
    const kind = thick >= 2 ? "thick" : thick < 0.5 ? "thin" : null;
    if (!kind) continue;
    for (const key of ["tenkan", "kijun"]) tilt[kind].push((side * (ahead[key].at(-1) - free[key].at(-1))) / atr);
    through[kind].push(ahead.cloud.through);

    // Lật ngược cả dãy nến thì mây nằm phía bên kia và mọi đường lật theo.
    const flip = (v) => 2 * price - v;
    const back = forecastOf(candles.map((c) => ({ ...c, open: flip(c.open), high: flip(c.low), low: flip(c.high), close: flip(c.close) })), { ahead: reach }).info.ahead;
    assert.equal(back.cloud.side, -side);
    within(back.cloud.through, ahead.cloud.through, 1e-9);
    for (const key of ["tenkan", "kijun"]) back[key].forEach((v, h) => within(flip(v), ahead[key][h], 1e-6));
    ahead.scene.aims.forEach((a, q) => {
      const b = back.scene.aims[1 - q];
      within(a.away, b.away, 1e-6);
      within(a.chance, b.chance, 1e-6);
      assert.equal(a.at, b.at);
    });
  }
  const mean = (list) => list.reduce((a, b) => a + b, 0) / list.length;
  assert.ok(tilt.thick.length > 10 && tilt.thin.length > 10, "mẫu thử phải có cả mây dày lẫn mây mỏng");
  assert.ok(Math.min(...tilt.thick) >= 0, "không bao giờ kéo giá vào mây dày");
  assert.ok(mean(tilt.thick) > strong && mean(tilt.thin) < strong / 2, `${mean(tilt.thick)} so với ${mean(tilt.thin)}`);
  assert.ok(mean(through.thick) < mean(through.thin) - 0.1);
}

test("Ichimoku dự phóng: chú thích ghi mây phía trước dày hay mỏng, nằm phía nào, khả năng xuyên qua; khung tháng không ghi khả năng", () => {
  const def = Indicators.get("ichimoku-forecast");
  const row = (out) => def.legend(out).find((r) => r.label === "Mây phía trước").text;
  const seen = new Set();
  for (let seed = 1; seed <= 60; seed++) {
    const candles = fakeCandles(300, seed);
    const out = forecastOf(candles);
    const { side, thick, through } = out.info.ahead.cloud;
    const text = row(out);
    const place = side > 0 ? "dưới giá" : side < 0 ? "trên giá" : "giá đang trong mây";
    assert.ok(text.startsWith(`${thick >= 1 ? "dày" : "mỏng"} ${thick.toLocaleString("vi-VN", { maximumFractionDigits: 1 })} ATR, ${place}`), text);
    const odds = text.match(/(khoảng|dưới|trên) (\d+)% xuyên qua trong 10 nến$/);
    assert.equal(!!odds, side !== 0, text);
    if (odds) within(Number(odds[2]), 100 * through, odds[1] === "khoảng" ? 2.5 + 1e-9 : 5);
    seen.add(side);
    assert.doesNotMatch(row(forecastOf(candles, {}, "M")), /%/);

    // Rê chuột vào đường dự phóng: chỉ tính từ nến đã có, không nói mây đẩy đường nữa (01/01/2027).
    const note = out.forecast.lines.find((l) => l.ref === "kijun").note(300);
    assert.match(note, /Chỉ tính từ nến đã có.*cửa sổ \d+ nến/);
    assert.doesNotMatch(note, /nghiêng|mây/i);
  }
  assert.equal(seen.size, 3);
  assert.equal(row(forecastOf(fakeCandles(40))), "chưa đủ nến");
});

test("Ichimoku dự phóng: cùng số với bản Python (tests/test_mo_phong_backtest.py)", () => {
  const at = (k) => 1000 + 200 * Math.sin(k / 23) + 60 * Math.sin(k / 7) + k;
  const rows = Array.from({ length: 300 }, (_, k) => {
    const [open, shut] = [at(k - 1), at(k)];
    return { time: k * 86400, open, close: shut, high: Math.max(open, shut) + 5 + (k % 4), low: Math.min(open, shut) - 5 - (k % 3), volume: 1 + (k % 5) };
  });
  // Nến giờ cũng là dãy này: 1 giờ, 4 giờ, Ngày có Kijun, mây mỏng ở cùng một chỗ; Tuần gộp từ dãy này; Tháng chưa đủ nến.
  // Trang backtest dùng tầm 26 nến kèm vùng thời gian, Fibonacci; tầm 10 nến của web có các test đếm tay ở trên và dưới.
  const outAt = (n) => Indicators.compute("ichimoku-forecast", rows.slice(0, n), { ...BACKTEST, ahead: 26, kumo: 26 }, { res: "D", source: () => rows.slice(0, n), timing: true });
  const seenAt = (n) => outAt(n).info;
  const { ahead } = seenAt(300);
  const expected = { // đường không đi theo kịch bản giá
    senkouB: [1160.4325, 1178.5609, 1282.0161],
    dg1: [1160.4325, 1168.9743, 1200.1719],
    dg2: [1217.0411, 1217.0411, 1182.4014],
  };
  for (const [key, want] of Object.entries(expected)) [1, 10, 26].forEach((h, k) => within(ahead[key][h - 1], want[k], 1e-3));
  // [số nến, Tenkan, Kijun, khả năng vượt hai dao găm, không chạm vùng nào, khoảng 80% ở nến 26, vùng trên, vùng dưới]
  // Vùng: [mép gần giá, xác suất, nến mô phỏng chạm, nến mũi tên dừng, giá mũi tên dừng, các mốc, mốc cản]
  const scenes = [
    [161, [1219.5574, 1240.929, 1253.9948], [1160.1116, 1224.0343, 1253.9948], [0.048594, 0.054408], 0.037715, [1152.4191, 1513.4731],
      [1260.4633, 0.516926, 4, 9, 1260.4633, "dải trên Bollinger + vùng phân phối giá", ""],
      [1214.9751, 0.445359, 7, 9, 1220.0318, "Kijun Ngày", ""]],
    // Vùng trên là khe mây dù vùng Kijun Ngày gần giá hơn: vùng có mây luôn đứng trước.
    [220, [1232.3256, 1190.3095, 1171.571], [1292.4176, 1227.0323, 1172.4332], [0.17053, 0.569965], 0.237971, [952.8737, 1401.2371],
      [1338.3278, 0.147798, 14, 12, 1338.3278, "khe mây 1 giờ, 4 giờ, Ngày", "DG65, Senkou B mây dày"],
      [1160.7757, 0.61423, 6, 8, 1160.7757, "Kijun Tuần + DG129 + Fibonacci 0,5", ""]],
    [231, [1188.4002, 1181.5838, 1141.6978], [1216.3884, 1182.2245, 1147.5038], [0.076396, 0.692956], 0.012128, [957.7634, 1272.4256],
      [1197.9918, 0.488835, 4, 3, 1204.5289, "Kijun Ngày + Fibonacci 0,786 + dải trên Bollinger + đỉnh cũ", ""],
      [1160.7757, 0.499037, 3, 3, 1160.7757, "Kijun Tuần + DG129", ""]],
    [276, [1124.9904, 1186.9261, 1227.0862], [1107.8022, 1129.2197, 1229.515], [0.317696, 0.614758], 0.111814, [962.294, 1498.5743],
      [1250.683, 0.654307, 4, 11, 1250.683, "dải trên Bollinger", ""],
      [1093.8602, 0.23388, 12, 11, 1093.8602, "khe mây 1 giờ, 4 giờ, Ngày", "DG65, Senkou B mây dày"]],
    [300, [1290.9949, 1307.7427, 1377.6935], [1269.3564, 1299.463, 1367.3829], [0.081953, 0.150325], 0.245163, [1190.0807, 1555.6638],
      [1438.4476, 0.34212, 12, 15, 1438.4476, "vùng phân phối giá", ""],
      [1265.173, 0.412716, 9, 15, 1265.173, "Kijun 1 giờ, 4 giờ + vùng phân phối giá", ""]],
  ];
  // Mũi tên giá [giá, % hiện ra, % mô phỏng] và vùng vận động [thấp, cao] ở nến 1, 10, 26
  const arrows = {
    161: [[[1291.3654, 0.232876, 0.303972], [1203.0733, 0.232876, 0.25582], [1508.5228, 0.128858, 0.128858]],
      [[1232.0306, 1249.941], [1173.0284, 1359.5736], [1152.4191, 1513.4731]]],
    220: [[[1139.4103, 0.169656, 0.20174], [1245.8286, 0.169656, 0.193523], [977.4203, 0.109073, 0.109073]],
      [[1181.1373, 1201.5987], [1080.067, 1291.393], [952.8737, 1401.2371]]],
    231: [[[1126.823, 0.210077, 0.267105], [1227.5365, 0.20584, 0.20584], [1028.1267, 0.132672, 0.132672]],
      [[1170.5342, 1188.3046], [1076.6988, 1244.8715], [957.7634, 1272.4256]]],
    276: [[[1317.4822, 0.155433, 0.17874], [1129.1286, 0.152986, 0.152986], [1455.8519, 0.141941, 0.141941]],
      [[1207.1917, 1234.0504], [1092.4603, 1359.6084], [962.294, 1498.5743]]],
    300: [[[1418.5126, 0.208451, 0.264475], [1518.2792, 0.208451, 0.226311], [1247.6991, 0.172142, 0.172142]],
      [[1315.4631, 1337.358], [1240.619, 1443.5717], [1190.0807, 1555.6638]]],
  };
  for (const [n, tenkan, kijun, pass, still, range, ...aims] of scenes) {
    const { ahead: a, price, atr, dest } = seenAt(n);
    const [wantDest, wantBand] = arrows[n];
    assert.equal(dest.length, wantDest.length);
    dest.forEach((d, k) => {
      within(d.price, wantDest[k][0], 1e-3);
      within(d.chance, wantDest[k][1], 1e-5);
      within(d.raw, wantDest[k][2], 1e-5);
    });
    [1, 10, 26].forEach((h, k) => {
      within(a.range[h - 1].from, wantBand[k][0], 1e-3);
      within(a.range[h - 1].to, wantBand[k][1], 1e-3);
    });
    [1, 10, 26].forEach((h, k) => {
      within(a.tenkan[h - 1], tenkan[k], 1e-3);
      within(a.kijun[h - 1], kijun[k], 1e-3);
    });
    ["dg1", "dg2"].forEach((key, k) => within(a.pass[key], pass[k], 1e-5));
    within(a.scene.still, still, 1e-5);
    within(a.range[25].from, range[0], 1e-3);
    within(a.range[25].to, range[1], 1e-3);
    aims.forEach(([level, chance, at, arrive, goal, names, walls], q) => {
      const aim = a.scene.aims[q];
      within(price + aim.way * aim.away * atr, level, 1e-3);
      within(aim.chance, chance, 1e-5);
      assert.deepEqual([aim.at, aim.arrive], [at, arrive]);
      within(price + aim.goal * atr, goal, 1e-3);
      assert.equal([...new Set(aim.walls.map((w) => w.name))].join(", "), walls);
      const touch = Indicators.get("ichimoku-forecast").legend(outAt(n)).find((r) => r.label === "Chạm vùng trước");
      assert.ok(touch.text.includes(`nến: ${names})`), touch.text);
    });
  }
  assert.equal(ahead.cloud.side, 1);
  within(ahead.cloud.thick, 3.086133, 1e-5);
  within(ahead.cloud.through, 0.077151, 1e-5);
  for (const [n, k, twist, from, to] of [[300, 1, false, 1102.4792, 1107.2725], [153, 9, true, 980.7199, 980.7199]]) {
    const spot = seenAt(n).frames.find((z) => z.label === "Ngày").spot;
    assert.deepEqual([spot.k, spot.twist], [k, twist]);
    within(spot.from, from, 1e-3);
    within(spot.to, to, 1e-3);
  }
});

test("Ichimoku dự phóng: vùng thời gian đếm đúng bộ số từ 3 đỉnh, 3 đáy gần nhất; đích dừng ở nến trùng số đếm; không bật thì không có", () => {
  const COUNTS = [9, 17, 26, 33, 42, 65, 76, 129, 172, 226, 257];
  const seen = { turn: 0, kijun: 0, fib: 0 };
  for (let seed = 1; seed <= 40; seed++) {
    const candles = fakeCandles(300, seed);
    const last = candles.length - 1;
    const swing = (key, sign, j) => [1, 2, 3, 4, 5].every((k) => sign * (candles[j][key] - candles[j - k][key]) > 0 && sign * (candles[j][key] - candles[j + k][key]) >= 0);
    const three = (key, sign) => Array.from({ length: last - 9 }, (_, k) => last - 5 - k).filter((j) => j >= 5 && swing(key, sign, j)).slice(0, 3);
    const marks = [...three("high", 1), ...three("low", -1)];
    const { info, pricePath } = Indicators.compute("ichimoku-forecast", candles, { ...BACKTEST, ahead: 26 }, { res: "D", timing: true });
    const { turns, ahead, frames, atr } = info;
    const spot = frames.find((f) => f.label === "Ngày").spot;
    // Đếm tay: nến đỉnh/đáy là nến số 1.
    const score = (h) => marks.reduce((n, j) => n + COUNTS.filter((c) => last + h === j + c - 1 || last + h === j + c - 2 || last + h === j + c).filter((c) => j + c - 1 > last && j + c - 1 <= last + 26).length, 0) + (spot && Math.abs(spot.k - h) <= 1 ? 1 : 0);
    const best = Math.max(...Array.from({ length: 24 }, (_, k) => score(k + 3)));
    assert.equal(turns.length ? turns[0].score : 0, best);
    for (const t of turns) assert.equal(t.score, score(t.h));
    assert.ok(turns.length <= 3 && turns.every((a) => turns.every((b) => a === b || Math.abs(a.h - b.h) >= 4)));
    for (const x of ahead.scene.aims) {
      assert.ok(turns.length ? turns.some((t) => t.h === x.arrive) : x.arrive === x.at);
      seen.turn += x.arrive !== x.at;
      if (x.marks.some((m) => m.own) && x.goal !== x.way * x.away) {
        seen.kijun++;
        within(x.goal, (ahead.kijun[x.arrive - 1] - candles[last].close) / Indicators.compute("ichimoku-forecast", candles, BACKTEST, { res: "D" }).info.atr, 1e-9);
      }
      seen.fib += x.marks.some((m) => m.name.startsWith("Fibonacci"));
    }
    for (const line of pricePath.lines) assert.equal(line.points[line.points.length - 1].i - last, 26); // mũi tên giá luôn chỉ giá ở nến thứ N
    const plain = Indicators.compute("ichimoku-forecast", candles, { ...BACKTEST, ahead: 26 }, { res: "D" }).info;
    assert.equal(plain.turns, null);
    assert.ok(plain.ahead.scene.aims.every((x) => x.arrive === undefined && !x.marks.some((m) => m.name.startsWith("Fibonacci"))));
  }
  assert.ok(Object.values(seen).every((n) => n > 5), JSON.stringify(seen)); // mẫu thử gặp đủ các trường hợp
});

test("Ichimoku dự phóng: trendline vẽ tay là một mốc 3 điểm di chuyển theo từng nến, và kéo theo Tenkan, Kijun", () => {
  const seen = { aim: 0, other: 0, near: 0, moved: 0 };
  for (let seed = 1; seed <= 40; seed++) {
    const candles = fakeCandles(300, seed);
    const last = candles.length - 1;
    const plain = forecastOf(candles);
    const { price, atr } = plain.info;
    for (const [start, slope] of [[-1.5, 0.06], [1.2, -0.03], [2.5, 0], [-3.5, -0.1], [0.4, 0.02]]) {
      const at = (i) => price + atr * (start + slope * (i - last));
      const out = Indicators.compute("ichimoku-forecast", candles, BACKTEST, { res: "D", drawn: [{ name: "trendline", at }] });
      const { scene, drawn, kijun } = out.info.ahead;
      const line = Array.from({ length: 11 }, (_, k) => start + slope * k);
      const want = naiveScene(candles, plain, line);
      within(scene.still, want.still, 1e-9);
      scene.aims.forEach((x, q) => {
        within(x.away, want.aims[q].away, 1e-9);
        within(x.chance, want.aims[q].chance, 1e-9);
        assert.equal(x.at, want.aims[q].at);
        assert.deepEqual(x.marks.map((m) => m.drawn === true).filter(Boolean).length, want.aims[q].names.filter((n) => n === "trendline").length);
      });
      const total = want.paths.reduce((acc, x) => acc + x.weight, 0);
      const past = want.paths.filter((x) => x.bars.some((b, k) => (start > 0 ? b.close > line[k + 1] : b.close < line[k + 1]))).reduce((acc, x) => acc + x.weight, 0);
      // Đoạn kéo dài nằm đúng trên đường người dùng vẽ, chú thích ghi nó đang cản hay đỡ.
      assert.deepEqual(out.drawnAhead.lines[0].points, [{ i: last, price: at(last) }, { i: last + 10, price: at(last + 10) }]);
      assert.match(Indicators.get("ichimoku-forecast").legend(out).find((r) => r.label === "Trendline vẽ tay").text, start > 0 ? /^cản phía trên, vượt / : /^đỡ phía dưới, thủng /);
      within(drawn[0].now, start, 1e-9);
      within(drawn[0].chance, past / total, 1e-9);

      const mine = scene.aims[start > 0 ? 0 : 1];
      const target = mine.marks.some((m) => m.drawn);
      seen[target ? "aim" : Math.abs(start) < Math.sqrt(10 / 26) ? "near" : "other"]++;
      if (!target) assert.equal(mine.walls.some((w) => w.name === "trendline"), Math.abs(start) >= 0.25 && Math.abs(start) < mine.away); // không làm đích thì ghi là gặp giữa đường
      if (kijun.some((v, k) => Math.abs(v - plain.info.ahead.kijun[k]) > 1e-9)) seen.moved++;
    }
    // Không vẽ gì thì không đổi gì; đưa sẵn các khung đã tính cũng ra đúng như tự gộp khung.
    const same = Indicators.compute("ichimoku-forecast", candles, BACKTEST, { res: "D", drawn: [], frames: plain.info.frames });
    assert.deepEqual(same.info.ahead, plain.info.ahead);
    assert.equal(same.drawnAhead, null);
  }
  assert.ok(Object.values(seen).every((n) => n > 10), JSON.stringify(seen)); // mẫu thử gặp đủ các trường hợp
});

/* Gộp nến ngày thành nến tuần (thứ Hai tới Chủ nhật). */
const weeksOf = (candles) => {
  const map = new Map();
  for (const c of candles) {
    const key = Math.floor((c.time / 86400 + 3) / 7);
    const w = map.get(key);
    if (w) Object.assign(w, { high: Math.max(w.high, c.high), low: Math.min(w.low, c.low), close: c.close });
    else map.set(key, { ...c });
  }
  return [...map.values()];
};

test("Ichimoku dự phóng: mây mỏng là khe đổi màu gần nhất hoặc chỗ mỏng nhất, có cả ở khung tuần và tháng", () => {
  const kinds = new Set();
  for (let seed = 1; seed <= 60; seed++) {
    const candles = fakeCandles(700, seed);
    const last = candles.length - 1;
    const out = forecastOf(candles);
    const { frames, atr } = out.info;
    const width = (k) => out.senkouA[last - 26 + k] - out.senkouB[last - 26 + k];
    const spotOf = (label) => frames.find((f) => f.label === label).spot;
    const spot = spotOf("Ngày");
    const thinnest = Math.min(...Array.from({ length: 10 }, (_, k) => Math.abs(width(k + 1))));
    if (!spot) assert.ok(thinnest >= atr);
    else {
      assert.ok(spot.k >= 1 && spot.k <= 10, "mây đã biết tới 26 nến nhưng chỉ xét trong tầm dự báo");
      close(spot.to - spot.from, Math.abs(width(spot.k)));
      assert.ok(spot.to - spot.from < atr);
      if (!spot.twist) close(spot.to - spot.from, thinnest);
      kinds.add(spot.twist);
    }
    const week = forecastOf(weeksOf(candles), {}, "W").info.frames[0].spot;
    assert.deepEqual([spotOf("Tuần")?.k, spotOf("Tuần")?.twist], [week?.k, week?.twist]);
    assert.deepEqual(out.thinClouds.zones.map((z) => [z.from, z.to]), frames.filter((f) => f.spot).map(({ spot: z }) => [z.from, z.to]));
  }
  assert.deepEqual([...kinds].sort(), [false, true]); // mẫu thử gặp cả hai loại
});

test("Ichimoku dự phóng: mây dự phóng nối tiếp đúng vào mây đã biết, thêm 10 nến (tới +36)", () => {
  const candles = fakeCandles(300);
  const def = Indicators.get("ichimoku-forecast");
  const p = Indicators.defaults(def);
  const out = forecastOf(candles, p);
  const plot = def.plots.find((d) => d.key === "cloudAhead");
  const axis = makeTimeAxis(candles.map((c) => c.time), "D");
  const cloud = placeCloud(out[plot.upper], out[plot.lower], plot.offset(p), axis);
  assert.equal(cloud.length, 11);
  assert.deepEqual(cloud[0], { time: axis.at(299 + 26), upper: out.senkouA[299], lower: out.senkouB[299] });
  assert.equal(cloud[10].time, axis.at(299 + 36));
  // Nến +10: cửa sổ Kijun 17 còn 7 nến cũ; Tenkan 9 đã hết nến cũ nên giữ mức của nến cuối.
  close(cloud[10].upper, (midOf(candles, 299, 1) + midOf(candles, 299, 7)) / 2);

  for (const key of ["senkouA", "senkouB"]) {
    const { points } = out.forecast.lines.find((l) => l.ref === key);
    assert.deepEqual([points[0].i, points.at(-1).i, points.length], [299 + 26, 299 + 36, 11]);
  }
  const kijun = out.forecast.lines.find((l) => l.ref === "kijun").points;
  assert.deepEqual(kijun[0], { i: 299, price: out.kijun[299] });
  assert.equal(kijun.length, 11);

  // Mây dự phóng tính từ Tenkan, Kijun dự phóng nên không dài hơn chúng.
  for (const [params, count] of [[{ kumo: 26 }, 10], [{ kumo: 26, ahead: 5 }, 5], [{ kumo: 26, ahead: 26 }, 26], [{ kumo: 3 }, 3]]) {
    const some = forecastOf(candles, params);
    const ready = { ...p, ...params };
    assert.deepEqual([some.info.ahead.senkouB.length, some.info.ahead.tenkan.length], [count, ready.ahead]);
    const drawn = placeCloud(some[plot.upper], some[plot.lower], plot.offset(ready), axis);
    assert.deepEqual([drawn.length, drawn[0].time, drawn.at(-1).time], [count + 1, axis.at(299 + 26), axis.at(299 + 26 + count)]);
  }
});

test("Ichimoku dự phóng: khe mây là chỗ mây đổi màu và mỏng, khi giá vừa ra khỏi mây", () => {
  let found = 0;
  let rejected = 0;
  for (let seed = 1; seed <= 250; seed++) { // khe trong 10 nến tới hiếm nên phải thử nhiều dãy
    const candles = fakeCandles(200, seed);
    const out = forecastOf(candles);
    const { gap, atr, price } = out.info;
    if (!gap) continue;
    found++;
    assert.ok(gap.k <= 10, "chỉ xét khe trong tầm dự báo");
    const width = (k) => out.senkouA[199 - 26 + k] - out.senkouB[199 - 26 + k];
    assert.ok(width(gap.k) * width(gap.k - 1) <= 0, "mây phải đổi màu ở khe");
    assert.ok(Math.min(Math.abs(width(gap.k)), Math.abs(width(gap.k - 1))) < atr, "mây ở khe phải mỏng");
    assert.ok(Math.abs(width(0)) === 0 || Math.sign(price - out.senkouA[173]) === Math.sign(price - out.senkouB[173]), "giá phải ở ngoài mây");
    const edges = [gap.k, gap.k - 1].flatMap((k) => [out.senkouA[173 + k], out.senkouB[173 + k]]);
    close(gap.level, edges.reduce((a, b) => a + b, 0) / 4);
    assert.equal(gap.dir, Math.sign(gap.level - price));
    const side = (j) => Math.sign(candles[j].close - out.senkouA[j - 26]) + Math.sign(candles[j].close - out.senkouB[j - 26]);
    assert.ok(Array.from({ length: 26 }, (_, m) => side(198 - m)).some((v) => v !== side(199)), "giá phải vừa vượt mây");
    const strict = forecastOf(candles, { thin: 0.1 }).info.gap; // ngưỡng mây mỏng chặt hơn
    if (strict) assert.ok(Math.min(Math.abs(width(strict.k)), Math.abs(width(strict.k - 1))) < 0.1 * atr);
    else rejected++;
    // Vòng khoanh nằm đúng giao điểm hai mép mây: giữa nến k − 1 và k, và hai mép nội suy ở đó bằng nhau.
    const ring = out.gap.rings.find((x) => x.text === "khe mây" && x.i - 199 >= gap.k - 1 && x.i - 199 <= gap.k);
    if (!ring) { // đã gộp vào khe khác ở sát bên hoặc cùng đoạn mây cực mỏng
      assert.ok(out.gap.rings.some((x) => x.text === "khe mây"));
      continue;
    }
    const at = ring.i - 199;
    const edge = (row) => row[173 + gap.k - 1] + (at - gap.k + 1) * (row[173 + gap.k] - row[173 + gap.k - 1]);
    for (const row of [out.senkouA, out.senkouB]) close(ring.price, edge(row), 1e-6);
  }
  assert.ok(found > 5, `chỉ thấy ${found} khe`);
  assert.ok(rejected > 0, "ngưỡng mây mỏng phải loại bớt khe");
});

test("Ichimoku dự phóng: xét Kijun và mây mỏng của đủ 5 khung dù đang xem khung nào, ghi mốc của từng khung nằm trên hay dưới giá", () => {
  const FIVE = ["1 giờ", "4 giờ", "Ngày", "Tuần", "Tháng"];
  const start = 1262563200; // 04/01/2010, thứ Hai
  const daily = (n, seed) => fakeCandles(n, seed).map((c, i) => ({ ...c, time: start + i * 86400 }));
  const hourly = (n, seed) => fakeCandles(n, seed).map((c, i) => ({ ...c, time: start + Math.floor(i / 5) * 86400 + [9, 10, 11, 13, 14][i % 5] * 3600 }));
  const legend = Indicators.get("ichimoku-forecast").legend;
  const ways = new Set();
  for (let seed = 1; seed <= 40; seed++) {
    const days = daily(2600, seed);
    const hours = hourly(900, seed + 100);
    const asked = [];
    const out = forecastOf(days, {}, "D", (res) => (asked.push(res), res === "60" ? hours : days));
    const { frames, price, atr } = out.info;
    assert.deepEqual(frames.map((f) => f.label), FIVE);
    assert.deepEqual([...new Set(asked)].sort(), ["60", "D"]); // khung 4 giờ gộp từ nến giờ; Tuần, Tháng gộp từ nến ngày
    const weeks = weeksOf(days);
    assert.deepEqual(frames.filter((f) => ["60", "D", "W"].includes(f.key)).map((f) => f.kijun), [hours, days, weeks].map((list) => midOf(list, list.length - 1, 26)));

    const wayOf = (level) => { const far = Math.abs(level - price) / atr; return far >= 0.25 && far <= 8 * Math.sqrt(10 / 26) ? Math.sign(level - price) : 0; };
    for (const f of frames) {
      assert.equal(f.kijunWay, wayOf(f.kijun));
      assert.equal(f.spotWay, f.spot ? wayOf((f.spot.from + f.spot.to) / 2) : 0);
    }
    for (const [label, key] of [["Kijun đa khung", "kijunWay"], ["Mây mỏng đa khung", "spotWay"]]) {
      const { text } = legend(out).find((r) => r.label === label);
      const [up, down] = [1, -1].map((way) => frames.filter((f) => f[key] === way).length);
      assert.equal(text, `${up} trên giá, ${down} dưới giá (${frames.map((f) => `${f.label} ${f[key] > 0 ? "↑" : f[key] < 0 ? "↓" : "–"}`).join(", ")})`);
      frames.forEach((f) => ways.add(key + f[key]));
    }

    // Xem khung khác thì mỗi khung vẫn ra đúng Kijun và chỗ mây mỏng đó.
    const week = forecastOf(weeks, {}, "W", (res) => (res === "60" ? hours : days)).info.frames;
    assert.deepEqual(week.map((f) => [f.kijun, f.spot && f.spot.k]), frames.map((f) => [f.kijun, f.spot && f.spot.k]));
  }
  assert.equal(ways.size, 6);

  // Nến khung khác chưa tải xong: gộp tạm từ nến đang xem. Tuần không gộp lên Tháng được vì vắt qua hai tháng.
  const days = daily(2600, 3);
  const labels = (candles, res, source) => forecastOf(candles, {}, res, source).info.frames.map((f) => f.label);
  assert.deepEqual(labels(days, "D", () => null), ["Ngày", "Tuần", "Tháng"]);
  assert.deepEqual(labels(weeksOf(days), "W"), ["Tuần"]);
  assert.deepEqual(labels(hourly(900, 5), "60"), ["1 giờ", "4 giờ", "Ngày", "Tuần"]);
  assert.deepEqual(labels(hourly(900, 5), "15"), ["1 giờ", "4 giờ", "Ngày", "Tuần"]); // khung 15 phút không nằm trong 5 khung được xét
  // Khung mới đủ nến cho Kijun, chưa đủ cho mây: vẫn kể Kijun, không kể mây mỏng.
  const young = forecastOf(daily(220, 5));
  const week = young.info.frames.find((f) => f.label === "Tuần");
  assert.deepEqual([week.kijun > 0, week.spot, week.spotWay], [true, null, null]);
  const row = (label) => legend(young).find((r) => r.label === label).text;
  assert.match(row("Kijun đa khung"), /Tuần/);
  assert.doesNotMatch(row("Mây mỏng đa khung"), /Tuần/);
});

test("Ichimoku dự phóng: mọi mũi tên đậm đúng 10 nến đầu ở mọi khung, từ nến 11 nhạt", () => {
  const bold = (res, ahead = 26) => Object.fromEntries(forecastOf(fakeCandles(300), { ahead }, res).forecast.lines.map((l) => [l.ref, l.bold]));
  for (const res of ["60", "D", "W", "M"]) for (const ahead of [26, 10]) assert.deepEqual(bold(res, ahead), { tenkan: 10, kijun: 10, senkouA: 10, senkouB: 10, dg1: 10, dg2: 10 });
  assert.equal(bold("D", 4).kijun, 4); // tầm ngắn hơn thì đậm hết
});

test("Ichimoku dự phóng: vùng đỡ dưới giá, vùng cản trên giá, từ 2 mốc trở lên và không rộng quá ngưỡng", () => {
  let found = 0;
  for (let seed = 1; seed <= 40; seed++) {
    const { support, resistance, price, atr } = forecastOf(fakeCandles(300, seed), { zone: 0.4 }).info;
    for (const z of [...support, ...resistance]) {
      found++;
      assert.ok(z.size >= 2);
      assert.ok(z.to - z.from <= 0.4 * atr + 1e-9);
      assert.ok(z.dir > 0 ? z.from > price : z.to <= price);
    }
    if (support.length === 2) assert.ok(support[0].from > support[1].to, "vùng gần giá phải đứng trước");
  }
  assert.ok(found > 20);
});

test("Ichimoku dự phóng: dao găm dưới giá là hỗ trợ, trên giá là kháng cự; xu hướng theo đỉnh và đáy", () => {
  const wave = (drift) =>
    Array.from({ length: 300 }, (_, i) => {
      const v = 1000 + drift * i + 20 * Math.sin(i / 4);
      return { time: i * 86400, open: v, high: v + 2, low: v - 2, close: v };
    });
  const up = forecastOf(wave(2));
  const down = forecastOf(wave(-2));
  const label = (out, key) => out.forecast.lines.find((l) => l.ref === key).label;
  assert.equal(label(up, "dg1"), "DG65 hỗ trợ");
  assert.equal(label(up, "dg2"), "DG129 hỗ trợ");
  assert.equal(label(down, "dg1"), "DG65 kháng cự");
  assert.equal(up.info.trend.way, 1);
  assert.equal(down.info.trend.way, -1);
});

test("Nắn thẳng đường dự phóng: lắt nhắt thì đi ngang, dốc đều thì một đoạn chéo, chỗ gãy rõ thì giữ; lệch số gốc không quá vài px", () => {
  const line = (ys) => ys.map((y, k) => ({ x: k * 10, y }));
  const shape = (ys, keep) => straighten(line(ys), keep).map(({ k, y }) => [k, y]);
  // Đổi vài phần px mỗi nến: một đoạn nằm ngang hẳn.
  assert.deepEqual(shape([100, 100.8, 99.6, 101.2, 100.4, 101.9]), [[0, 100], [5, 100]]);
  // Đi xuống đều 4 px mỗi nến (kể cả lệch nhẹ): một đoạn chéo từ đầu tới cuối.
  assert.deepEqual(shape([100, 104, 108.6, 112, 116.3, 120]), [[0, 100], [5, 120]]);
  // Đi ngang rồi tụt ở nến cuối (Kijun khi đỉnh cũ rơi khỏi cửa sổ): đoạn ngang, rồi một đoạn chéo.
  assert.deepEqual(shape([100, 100.5, 100, 101, 100.5, 112]), [[0, 100], [4, 100], [5, 112]]);
  // Chỗ đổi nét đậm sang nhạt luôn là đỉnh, kể cả giữa đoạn thẳng.
  assert.deepEqual(shape([100, 104, 108, 112, 116, 120], [3]).map(([k]) => k), [0, 3, 5]);
  // Đường dài bất kỳ: mọi điểm gốc cách đường đã nắn không quá 2 lần STRAIGHT (3 px), vẫn trong tầm rê chuột HIT = 6 px.
  const ys = Array.from({ length: 27 }, (_, k) => 200 + 40 * Math.sin(k / 4) + ((k * 7) % 5) - 2);
  const path = straighten(line(ys));
  assert.ok(path.length < ys.length / 2);
  ys.forEach((y, k) => {
    const j = path.findIndex((p) => p.k >= k);
    const [a, b] = path[j].k === k ? [path[j], path[j]] : [path[j - 1], path[j]];
    const at = a === b ? a.y : a.y + ((b.y - a.y) * (k * 10 - a.x)) / (b.x - a.x);
    assert.ok(Math.abs(at - y) <= 6, `nến ${k}: ${at} khác ${y}`);
  });
});

test("Đường dự phóng đi ngang, bẻ chéo đúng nến công thức đổi: đứng yên thì nằm ngang hẳn, số trôi dần thì ngang + chéo, không cong", () => {
  const line = (ys) => ys.map((y, k) => ({ x: k * 10, y }));
  const shape = (ys, steps, keep) => stepLine(line(ys), steps, keep).map(({ k, y }) => [k, y]);
  // Số dự phóng nhích vài phần px rồi tụt ở nến 3, nhảy lên ở nến 6: ngang tới nến trước, bẻ chéo đúng một nến, lại ngang.
  assert.deepEqual(shape([100, 100.6, 101.2, 110, 110.8, 111, 95, 95.5], [3, 6]), [[0, 100], [2, 100], [3, 110], [5, 110], [6, 95], [7, 95]]);
  // Nến đổi đầu tiên ngay sau nến hiện tại: bẻ chéo ngay, không có đoạn ngang trước nó.
  assert.deepEqual(shape([100, 108, 108.5, 108], [1]), [[0, 100], [1, 108], [3, 108]]);
  // Nến công thức đổi mà số dự phóng gần như không đổi (đỉnh cũ rơi ra, đỉnh kế tiếp cao gần bằng): vẫn một đoạn ngang liền.
  assert.deepEqual(shape([100, 100.5, 101, 101.5, 100.8], [2]), [[0, 100], [4, 100]]);
  // Chỗ đổi nét đậm sang nhạt luôn là đỉnh, kể cả giữa đoạn ngang hay đoạn chéo, và nằm đúng trên đường (không làm gãy đường).
  assert.deepEqual(shape([100, 100, 100, 100, 100, 100], [], [3]), [[0, 100], [3, 100], [5, 100]]);
  assert.deepEqual(shape([100, 104, 108, 112, 116, 120], [], [3]), [[0, 100], [3, 112], [5, 120]]);
  // Không có nến đổi mà số trôi nhanh dần (dao găm nới dần ra): ngang rồi một đoạn chéo, không phải đường cong nhiều đoạn.
  const bend = shape(Array.from({ length: 11 }, (_, k) => 100 + 0.5 * k * k), []);
  assert.equal(bend.length, 3);
  assert.equal(bend[1][1], 100);
  assert.deepEqual(bend[2], [10, 150]);
  // Đi xuống nhanh rồi chậm dần: chéo rồi ngang.
  const ease = shape(Array.from({ length: 11 }, (_, k) => 150 - 0.5 * (10 - k) * (10 - k)), []);
  assert.equal(ease.length, 3);
  assert.equal(ease[1][1], 150);
  // Giá dự phóng tự lập đáy mới (số đổi đều mỗi nến): một đoạn chéo, không vẽ bậc thang. Mọi điểm gốc cách đường vẽ không quá 6 px.
  const ys = Array.from({ length: 27 }, (_, k) => 200 + (k < 8 ? 0.4 * k : 3 + 4 * (k - 8)) + ((k * 7) % 3) - 1);
  const path = stepLine(line(ys), [8, 17]);
  assert.ok(path.length < ys.length / 2);
  ys.forEach((y, k) => {
    const j = path.findIndex((p) => p.k >= k);
    const [a, b] = path[j].k === k ? [path[j], path[j]] : [path[j - 1], path[j]];
    const at = a === b ? a.y : a.y + ((b.y - a.y) * (k * 10 - a.x)) / (b.x - a.x);
    assert.ok(Math.abs(at - y) <= 6, `nến ${k}: ${at} khác ${y}`);
  });
});

test("Ichimoku dự phóng: nến bẻ chéo của từng đường là nến mà đỉnh, đáy cũ rơi khỏi cửa sổ, hoặc cửa sổ hết nến cũ", () => {
  // Cao 101, thấp 99 mọi nến; riêng nến cách nến cuối 12 nến có đỉnh 120.
  let seed = 3;
  const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const candles = Array.from({ length: 300 }, (_, i) => {
    const close = 99.5 + rnd();
    return { time: 1700000000 + i * 86400, open: close, high: i === 287 ? 120 : 101, low: 99, close, volume: 1000 };
  });
  const def = Indicators.get("ichimoku-forecast");
  const p = Indicators.defaults(def); // 9 – 17 – 26 – 26 – 26; 65 – 129, dự phóng 10 nến
  const out = Indicators.compute("ichimoku-forecast", candles, p, { res: "D" });
  const steps = (key) => out.forecast.lines.find((l) => l.ref === key).steps;
  // Kijun 17: ở nến dự phóng k cửa sổ còn 17 − k nến cũ, đỉnh 120 rơi ra ở k = 5.
  assert.deepEqual(steps("kijun"), [5]);
  // Tenkan 9: đỉnh, đáy cũ đều bằng nhau nên đi ngang hết tầm, không có chỗ bẻ.
  assert.deepEqual(steps("tenkan"), []);
  assert.deepEqual(steps("senkouA"), [5, 9]); // trung bình Tenkan và Kijun nên đổi theo cả hai
  for (const key of ["senkouB", "dg1", "dg2"]) assert.deepEqual(steps(key), [], key); // đỉnh 120 còn trong cửa sổ hết 10 nến
});

test("Ichimoku dự phóng: Tenkan, Kijun, hai dao găm đi ngang từng bậc, một chiều, chỉ từ nến đã có, đủ số nến đã chọn; có đầu mũi tên", () => {
  let moved = 0;
  for (let seed = 1; seed <= 25; seed++) {
    const candles = fakeCandles(300, seed);
    for (const params of [{ ahead: 10 }, { ahead: 26 }, { ahead: 26, tenkan: 17, kijun: 26 }]) {
      const out = Indicators.compute("ichimoku-forecast", candles, params, { res: "M" });
      const tiny = 0.1 * out.info.atr;
      for (const key of ["tenkan", "kijun", "dg1", "dg2"]) {
        const { points, arrow, steps } = out.forecast.lines.find((l) => l.ref === key);
        const n = out.info.p[key];
        assert.equal(arrow, true);
        assert.equal(points.length, params.ahead + 1, key);
        assert.deepEqual(points[0], { i: 299, price: out[key][299] });
        const raw = points.map((_, k) => midOf(candles, 299, Math.max(1, n - k)));
        assert.ok(Math.abs(points.at(-1).price - raw.at(-1)) < tiny + 1e-9, `${key}: cuối đường là số tính, lệch dưới 0,1 ATR`);
        const moves = points.slice(1).map((v, k) => v.price - points[k].price);
        assert.ok(moves.every((d) => d >= 0) || moves.every((d) => d <= 0), `${key}: không quay ngược`);
        assert.ok(moves.every((d) => d === 0 || Math.abs(d) >= tiny - 1e-9), `${key}: không có bậc li ti`);
        assert.deepEqual(steps, moves.flatMap((d, k) => (d ? [k + 1] : []))); // chỉ bẻ đúng ở nến đổi bậc, còn lại nằm ngang
        moved += steps.length;
      }
    }
  }
  assert.ok(moved > 100);
});

test("Vòng khoanh: chỉ mây của khung đang xem trong 26 nến tới, khe mây hoặc mây cực mỏng, không theo số nến dự phóng", () => {
  const seen = { "khe mây": 0, "mây cực mỏng": 0, "mây mỏng": 0 };
  let steep = 0; // mây dốc đứng: đo dọc thì dày, đo theo mọi hướng mới thấy mỏng
  for (let seed = 1; seed <= 60; seed++) {
    const candles = fakeCandles(300, seed);
    const run = (ahead, source) => Indicators.compute("ichimoku-forecast", candles, { ahead }, { res: "D", source });
    const out = run(5, () => null);
    assert.deepEqual(run(26, () => fakeCandles(900, seed + 99)).gap, out.gap); // tầm dự phóng và nến khung khác không đổi vòng khoanh
    const rings = out.gap ? out.gap.rings : [];
    // Khoảng cách (ATR, một nến ngang = 0,15 ATR) từ một điểm tới mép mây, dò trên các điểm rất sát nhau của mép.
    const edgeAt = (row, m) => { const [a, b] = [row[273 + Math.floor(m)], row[273 + Math.ceil(m)]]; return a + (b - a) * (m - Math.floor(m)); };
    const away = (row, m, level) => Math.min(...Array.from({ length: 2601 }, (_, t) => Math.hypot((t / 100 - m) * 0.15, (edgeAt(row, t / 100) - level) / out.info.atr)));
    const wide = (m) => Math.min(away(out.senkouB, m, out.senkouA[273 + m]), away(out.senkouA, m, out.senkouB[273 + m]));
    rings.forEach((ring, k) => {
      const at = ring.i - 299;
      assert.ok(at >= 0 && at <= 26, `${at}`);
      if (k) {
        assert.ok(ring.i - rings[k - 1].i >= 4);
        const between = Array.from({ length: 27 }, (_, m) => m).filter((m) => m >= rings[k - 1].i - 299 && m <= at);
        assert.ok(between.some((m) => wide(m) >= 0.25 - 1e-3), "một đoạn mây cực mỏng chỉ một vòng");
      }
      seen[ring.text]++;
      if (ring.text === "mây mỏng") { // eo mây: hẹp dưới 0,4 ATR, hai bên đều có chỗ rộng hơn từ 1,3 lần
        const all = Array.from({ length: 27 }, (_, m) => wide(m));
        const here = Math.min(...all.filter((_, m) => Math.abs(m - at) <= 2 && all[m] >= 0.25 - 1e-3));
        assert.ok(here < 0.4 + 1e-3);
        for (const side of [all.filter((_, m) => m < at), all.filter((_, m) => m > at)]) assert.ok(Math.max(...side) >= 1.3 * here - 5e-3);
      }
      if (ring.text !== "mây cực mỏng") return;
      for (const row of [out.senkouA, out.senkouB]) assert.ok(away(row, at, ring.price) < 0.125 + 2e-3, "vòng nằm giữa hai mép cách nhau dưới 0,25 ATR");
      if (Math.abs(edgeAt(out.senkouA, at) - edgeAt(out.senkouB, at)) > 0.4 * out.info.atr) steep++;
    });
  }
  assert.ok(seen["khe mây"] > 5 && seen["mây cực mỏng"] > 5 && seen["mây mỏng"] > 5, JSON.stringify(seen));
  assert.ok(steep > 0, "có vòng ở đoạn mây dốc đứng");
});

test("Vùng đỡ, vùng cản, khe mây theo đúng bước giá của sàn", () => {
  const { snapTo } = ChartIndicators;
  const cases = [["HOSE:HPG", 9996, 10000], ["HOSE:HPG", 9994, 9990], ["HOSE:HPG", 24374, 24350], ["HOSE:HPG", 24376, 24400], ["HOSE:FPT", 102349, 102300],
    ["HNX:SHS", 10149, 10100], ["UPCOM:BSR", 20050, 20100], ["HOSE:E1VFVN30", 33344, 33340], ["HOSE:CHPG2601", 1234, 1230]];
  for (const [ticker, price, want] of cases) assert.equal(snapTo(price, ticker, false), want, `${ticker} ${price}`);
  assert.equal(snapTo(1789.126, "HOSE:VNINDEX", true), 1789.13);

  const candles = fakeCandles(900).map((c) => ({ ...c, open: c.open * 300, high: c.high * 300, low: c.low * 300, close: c.close * 300 }));
  const out = Indicators.compute("ichimoku-forecast", candles, {}, { res: "D", source: () => candles, snap: (v) => snapTo(v, "HOSE:HPG", false) });
  const bands = [...out.zones.zones, ...out.thinClouds.zones];
  assert.ok(out.zones.zones.length > 0);
  for (const v of [...bands.flatMap((z) => [z.from, z.to]), ...(out.gap ? out.gap.rings.map((r) => r.price) : [])]) assert.equal(snapTo(v, "HOSE:HPG", false), v);
  // Đang xem khung Ngày: mốc của Tuần, Tháng góp vào vùng; khung nhỏ hơn thì không.
  const levels = out.info.frames.map((f) => [f.key, f.levels.length > 0]);
  assert.deepEqual(levels.filter(([, some]) => some).map(([key]) => key), ["W", "M"]);
});

test("Rê chuột vào đường: giá tại nến, khoảng cách tới đường, tên nến theo khung", () => {
  const points = [{ i: 2, price: 10 }, { i: 6, price: 18 }, { i: 7, price: 18 }];
  assert.deepEqual([1, 2, 4, 6, 7, 8].map((i) => priceAt(points, i)), [null, 10, 14, 18, 18, null]);

  // Nến cách nhau 10 px, đường đi ngang ở y = 50 từ nến 3 tới nến 8.
  const flat = (k) => (k < 3 || k > 8 ? null : { x: k * 10, y: 50 });
  close(distanceToLine({ x: 52, y: 46 }, 5, 2, flat), 4);
  close(distanceToLine({ x: 83, y: 54 }, 8, 2, flat), 5); // quá đầu mút 3 px, lệch 4 px
  assert.equal(distanceToLine({ x: 10, y: 50 }, 1, 1, flat), Infinity); // chỗ không có đường
  // Đoạn dốc đứng giữa hai nến: con trỏ ở lưng chừng vẫn nhận ra, dù cách xa giá trị của cả hai nến.
  const steep = (k) => ({ x: k * 10, y: k < 5 ? 0 : 200 });
  assert.ok(distanceToLine({ x: 45, y: 100 }, 5, 1, steep) < 1);

  const t = Date.UTC(2026, 11, 14, 9, 15, 30) / 1000;
  assert.deepEqual(["D", "W", "M", "15", "60", "5S"].map((res) => barLabel(t, res)), [
    "14/12/2026", "tuần từ 14/12/2026", "tháng 12/2026", "09:15 14/12/2026", "09:15 14/12/2026", "09:15:30 14/12/2026",
  ]);
});

test("Ichimoku dự phóng: mọi đường và hình đều có tên, câu giải thích; đoạn mờ nói rõ chỉ để tham khảo", () => {
  const def = Indicators.get("ichimoku-forecast");
  const p = Indicators.defaults(def);
  const note = (key, ahead) => def.plots.find((x) => x.key === key).note(p, ahead);
  for (const plot of def.plots.filter((x) => !x.type)) assert.ok(note(plot.key, 0).length > 20, plot.key);
  assert.match(note("kijun", 0), /17 nến/); // Kijun mặc định 17, như Ichimoku Trịnh Phát
  assert.match(note("senkouB", 10), /không phải dự báo/); // 26 nến mây đầu tiên tính từ giá đã có
  assert.doesNotMatch(note("senkouB", 0), /không phải dự báo/);

  const candles = fakeCandles(300);
  const out = forecastOf(candles);
  for (const line of out.pricePath.lines) assert.ok(!line.straight); // mũi tên giá vốn đã thẳng tới đích
  for (const line of out.forecast.lines) {
    const start = line.points[0].i - (candles.length - 1); // Senkou nối từ nến +26
    assert.match(line.name, /dự phóng$/);
    assert.equal(line.straight, true, line.ref); // vẽ thành vài đoạn ngang / chéo thẳng như đường trong lịch sử
    // Tenkan, Kijun đậm 10 nến nhưng câu giải thích vẫn theo số đo: quá đoạn đáng tin là nói rõ.
    const sure = { tenkan: 8, kijun: 9, senkouA: 8, senkouB: 16, dg1: 13, dg2: 20 }[line.ref];
    assert.match(line.note(start + sure), /Đoạn đáng tin/);
    assert.match(line.note(start + sure + 1), new RegExp(`Chỉ để tham khảo.*${sure} nến đầu`));
    assert.doesNotMatch(line.note(start + 1), /undefined|NaN/);
  }
  const shapes = [...out.thinClouds.zones, ...out.pricePath.lines, ...out.priceRange.bands, ...out.zones.zones, ...(out.trendlines ? out.trendlines.lines : [])];
  for (const shape of shapes) assert.ok((shape.name || shape.label) && shape.note, JSON.stringify(shape));
});

test("Ichimoku dự phóng: mã mới niêm yết, ít nến vẫn tính được", () => {
  const def = Indicators.get("ichimoku-forecast");
  for (const n of [1, 5, 14, 20, 26, 27, 60, 100]) {
    const out = forecastOf(fakeCandles(n));
    def.legend(out);
    if (n < 26) assert.equal(out.forecast ?? out.pricePath, undefined);
    else assert.deepEqual(out.forecast.lines.map((l) => l.ref), ["tenkan", "kijun", "senkouA", ...(n < 52 ? [] : ["senkouB"]), ...(n < 65 ? [] : ["dg1"])]);
  }
  assert.equal(def.legend(forecastOf(fakeCandles(40))).find((r) => r.label === "Khe mây").text, "chưa đủ nến");
});

test("Ichimoku dự phóng: hai kịch bản giá đúng như đếm trên từng đoạn giá; mũi tên giá chỉ mức trúng ±3% nhiều nhất ở nến thứ N; Kijun, mây mỏng của nhiều khung trùng nhau thì nặng điểm hơn", () => {
  const def = Indicators.get("ichimoku-forecast");
  const seen = new Set();
  let [shared, flat, hidden, jumped, plus, capped] = [0, 0, 0, 0, 0, 0];
  for (let seed = 1; seed <= 30; seed++) {
    const candles = fakeCandles(300, seed).map((c, k) => ({ ...c, volume: 1000 + 137 * ((k * seed) % 11) }));
    const last = candles.length - 1;
    // Lẻ: chỉ có nến ngày. Chẵn: 1 giờ, 4 giờ, Ngày là cùng một dãy nên mốc của ba khung trùng nhau.
    const reach = [10, 10, 10, 26, 3][seed % 5];
    const out = forecastOf(candles, { ahead: reach }, "D", seed % 2 ? undefined : () => candles);
    const { ahead, price, atr } = out.info;
    const want = naiveScene(candles, out);
    const { aims, still } = ahead.scene;
    within(still, want.still, 1e-9);
    within(aims[0].chance + aims[1].chance + still, 1, 1e-9);
    aims.forEach((a, q) => {
      const b = want.aims[q];
      within(a.away, b.away, 1e-9);
      within(a.chance, b.chance, 1e-9);
      assert.equal(a.at, b.at);
      const names = a.marks.map((m) => (m.own ? "Kijun Ngày" : m.frame ? `${m.name} ${m.frame}` : m.name));
      assert.deepEqual(names.sort(), b.names.sort());
      names.forEach((name) => seen.add(name.replace(/ (1 giờ|4 giờ|Ngày|Tuần)$/, "")));
      if (b.score > 2) shared++;
      jumped += Boolean(b.jumped);
      plus += b.plus > 0;
    });

    // Mũi tên giá: chỉ giá ở nến thứ N, trong vùng vận động. % = phần kịch bản (đếm tay, đã cân trọng số) có giá đóng cửa nến N
    // cách đầu mũi tên trong ±3% giá thật. Mũi tên chính trúng nhiều nhất; mũi tên sau không chồng phần trúng, từ 10% mới vẽ, tối đa 3.
    const zone = ahead.range[reach - 1];
    const total = want.paths.reduce((a, x) => a + x.final, 0);
    const share = (tip) => want.paths.reduce((a, x) => {
      const c = Math.max(0, price + atr * x.bars[reach - 1].close);
      return Math.abs(tip - c) <= 0.03 * c + 1e-9 ? a + x.final : a;
    }, 0) / total;
    const lines = out.pricePath.lines;
    assert.ok(lines.length >= 1 && lines.length <= 3);
    // Tenkan, Kijun, hai dao găm có đầu mũi tên (người dùng chọn 01/01/2027); hai mép mây thì không.
    assert.ok(out.forecast.lines.length && out.forecast.lines.every((l) => l.dash && l.arrow === !l.ref.startsWith("senkou")));
    const tips = lines.map((line) => line.points[line.points.length - 1].price);
    lines.forEach((line, k) => {
      const [from, end] = [line.points[0], line.points[line.points.length - 1]];
      assert.deepEqual([from.i, from.price, end.i, line.points.length], [last, price, last + reach, reach + 1]);
      assert.ok(end.price >= zone.from - 1e-9 && end.price <= zone.to + 1e-9, "đầu mũi tên trong vùng vận động");
      const { raw, chance } = out.info.dest[k]; // raw: phần trúng đếm được; chance: % hiện ra, đã hiệu chỉnh theo số đo quá khứ
      within(share(end.price), raw, 1e-9);
      if (k) assert.ok(chance >= 0.1 - 1e-12 && raw <= out.info.dest[k - 1].raw + 1e-12);
      // Mũi tên phụ không ghi % cao hơn mũi tên chính (mũi tên chính đã hiệu chỉnh nên có lúc số thô của mũi tên phụ cao hơn).
      if (k) within(chance, Math.min(raw, out.info.dest[0].chance), 1e-12);
      capped += k > 0 && raw > out.info.dest[0].chance;
      assert.deepEqual([line.bold, line.thin, line.fade, line.arrow, line.dash, line.tag], [10, k > 0, [1, 1, 0.7][k], true, true, `≈${Math.round(chance * 20) * 5}%`]);
      assert.equal(line.name, k ? "Mũi tên giá phụ" : "Mũi tên giá chính");
    });
    for (let j = 0; j <= 400; j++) assert.ok(share(zone.from + ((zone.to - zone.from) * j) / 400) <= out.info.dest[0].raw + 1e-9); // không mức nào trúng hơn
    tips.forEach((a, k) => tips.slice(k + 1).forEach((b) => assert.ok(Math.min(a, b) / 0.97 < Math.max(a, b) / 1.03, "phần trúng không chồng nhau")));
    flat += lines.length === 1;
    hidden += lines.length > 1;

    const rows = def.legend(out);
    const percent = (v) => { const c = Math.round(v * 20) * 5; return c < 5 ? "dưới 5%" : c > 95 ? "trên 95%" : `khoảng ${c}%`; };
    // Mũi tên giá và vùng vận động vẫn tính nhưng không còn vẽ (Dự đoán AI thay, 28/12/2026): chú thích không còn dòng của chúng.
    assert.ok(!rows.some((r) => /^Mũi tên|số lần trong$/.test(r.label)), rows.map((r) => r.label).join(" | "));
    const touch = rows[0];
    assert.equal(touch.label, "Chạm vùng trước");
    const order = [...aims].sort((a, b) => b.chance - a.chance);
    order.forEach((a) => assert.ok(touch.text.includes(`${a.way > 0 ? "↑" : "↓"} `) && touch.text.includes(`${percent(a.chance)} (khoảng ${a.at} nến: `), touch.text));
    assert.ok(touch.text.endsWith(`không chạm vùng nào ${percent(still)}`), touch.text);
    // Khung Tháng: đo lại thì số báo ra cao hơn thực tế, nên ghi rõ là ít dữ liệu. Đường Dự đoán AI chỉ có ở khung Ngày.
    const month = forecastOf(candles, {}, "M");
    assert.deepEqual(def.legend(month)[0], { label: "Dự đoán AI", text: "chỉ có ở khung Ngày" });
    month.pricePath.lines.forEach((line, k) => assert.match(line.tag, k ? /^≈\d+%$/ : /^≈\d+% · ít dữ liệu$/));
  }
  assert.ok(flat > 0 && hidden > 0, `mẫu thử phải có cả lúc chỉ một mũi tên (${flat}) lẫn lúc nhiều mũi tên (${hidden})`);
  assert.ok(capped > 0, "mẫu thử phải có lúc mũi tên phụ bị hạ về bằng % mũi tên chính");
  for (const name of ["Kijun", "mây mỏng", "khe mây", "DG65", "DG129", "Senkou B mây dày", "đỉnh cũ", "đáy cũ", "vùng phân phối giá", "dải trên Bollinger", "dải dưới Bollinger"]) {
    assert.ok(seen.has(name), `mẫu thử chưa gặp ${name}`);
  }
  assert.ok(shared > 3, "mẫu thử phải có vùng mà nhiều khung trùng nhau");
  assert.ok(jumped > 3 && plus > 0, `mẫu thử phải có lúc vùng mây được chọn thay vùng nhiều điểm hơn (${jumped}) và lúc Kijun ở sau giá (${plus})`);
});

test("Ichimoku dự phóng: kịch bản giá rút ngắn theo số nến dự phóng; chưa đủ nến thì nói rõ, không vẽ; có dòng Bollinger", () => {
  const def = Indicators.get("ichimoku-forecast");
  const candles = fakeCandles(300);
  const last = candles.length - 1;
  const { pricePath, info } = forecastOf(candles, { ahead: 4 });
  for (const line of pricePath.lines) assert.ok(line.points[line.points.length - 1].i <= last + 4);
  for (const a of info.ahead.scene.aims) assert.ok(a.at <= 4 && a.away <= 8 * Math.sqrt(4 / 26)); // tầm ngắn thì vùng đích cũng gần hơn

  const young = forecastOf(fakeCandles(80));
  assert.deepEqual([young.pricePath, young.priceRange, young.info.ahead.scene], [null, null, null]);
  assert.deepEqual(def.legend(young)[0], { label: "Kịch bản giá", text: "chưa đủ nến để mô phỏng" });

  const out = forecastOf(candles);
  const bands = Indicators.compute("bollinger", candles, {});
  assert.deepEqual([out.bandUpper, out.bandLower], [bands.upper, bands.lower]);
  for (const key of ["bandUpper", "bandLower"]) assert.equal(mergeStyles(def, {}, {})[key].visible, false);
  const row = (list) => def.legend(forecastOf(list)).find((r) => r.label === "Bollinger");
  within(row(candles).value, bands.lower[last], 1e-9);
  within(row(candles).to, bands.upper[last], 1e-9);
  // Giá lắc đều quanh 100: dải hẹp lại khi lắc yếu đi, phình ra khi lắc mạnh lên; giá vọt thì ra ngoài dải.
  const shake = (size, jump = 0) => Array.from({ length: 300 }, (_, k) => 100 + (k % 2 ? 1 : -1) * (k > 275 ? size : 4) + (k === 299 ? jump : 0))
    .map((v, k) => ({ time: k * 86400, open: v, high: v + 1, low: v - 1, close: v, volume: 1000 }));
  assert.match(row(shake(1)).text, /^đang co hẹp, giá ở nửa trên$/);
  assert.match(row(shake(4)).text, /^rộng bình thường, giá ở nửa trên$/);
  assert.match(row(shake(9)).text, /^đang phình rộng, giá ở nửa trên$/);
  assert.match(row(shake(1, 20)).text, /giá vượt dải trên$/);
  assert.match(row(shake(1, -20)).text, /giá thủng dải dưới$/);
});

test("Ichimoku dự phóng: chú thích ghi khả năng vượt dao găm (trừ khung tháng) và tín hiệu khối lượng, xuyên mây, chạm mốc sau đà mạnh", () => {
  const def = Indicators.get("ichimoku-forecast");
  const text = (out, label) => def.legend(out).find((r) => r.label === label)?.text;
  const candles = fakeCandles(300);
  const out = forecastOf(candles);
  const { pass } = out.info.ahead;
  assert.match(text(out, "Qua dao găm"), /^DG65 (cản phía trên, vượt|đỡ phía dưới, thủng) (khoảng|dưới|trên) \d+%; DG129 .*% \(trong 10 nến\)$/);
  assert.equal(text(out, "Qua dao găm").startsWith("DG65 cản"), out.dg1[299] > out.info.price);
  assert.ok(pass.dg1 >= 0 && pass.dg1 <= 1);
  assert.equal(text(forecastOf(candles, {}, "M"), "Qua dao găm"), undefined);

  // Nến lặng quanh 100, rồi đổi nến cuối.
  const quiet = Array.from({ length: 300 }, (_, k) => ({ time: k * 86400, open: 100, high: 101, low: 99, close: 100, volume: 1000 }));
  const end = (...bars) => forecastOf([...quiet, ...bars.map(([shut, volume], k) => ({ time: (300 + k) * 86400, open: 100, high: Math.max(100, shut) + 1, low: Math.min(100, shut) - 1, close: shut, volume }))]);
  assert.equal(text(end([100, 5000]), "Tín hiệu"), undefined); // khối lượng lớn mà giá đứng yên
  assert.match(text(end([103, 5000]), "Tín hiệu"), /vừa vượt lên trên mây \(tốt\); tăng kèm khối lượng lớn \(tốt\)/);
  assert.match(text(end([97, 5000]), "Tín hiệu"), /vừa rơi xuống dưới mây \(xấu ngắn hạn\); giảm kèm khối lượng lớn \(xấu\)/);
  assert.doesNotMatch(text(end([103, 1000]), "Tín hiệu"), /khối lượng/);

  // Giá lên xuống đều quanh 100 nên dao găm cũng ở 100: dừng lúc vừa rơi về, rồi lúc vừa lên tới đó.
  const wave = Array.from({ length: 300 }, (_, k) => 100 + 12 * Math.sin(k / 9)).map((v, k) => ({ time: k * 86400, open: v, high: v + 1, low: v - 1, close: v, volume: 1000 }));
  assert.match(text(forecastOf(wave.slice(0, 255)), "Tín hiệu"), /giảm mạnh về sát DG65.*: dễ chững hoặc bật lại/);
  assert.match(text(forecastOf(wave.slice(0, 283)), "Tín hiệu"), /tăng mạnh lên sát DG65.*: dễ chững lại/);
});

test("Ichimoku dự phóng: khoảng 80% bỏ ra đúng 10% kịch bản ở mỗi đầu, mở rộng dần", () => {
  const candles = fakeCandles(300);
  const last = candles.length - 1;
  for (const reach of [10, 4]) {
    const out = forecastOf(candles, { ahead: reach });
    const { atr, price, ahead } = out.info;
    const { paths } = naiveScene(candles, out);
    const total = paths.reduce((acc, x) => acc + x.final, 0);
    const share = (h, test) => paths.reduce((acc, x) => acc + (test(price + atr * x.bars[h].close) ? x.final : 0), 0) / total;
    ahead.range.forEach(({ from, to }, h) => {
      assert.ok(share(h, (v) => v < from - 1e-9) < 0.1 + 1e-9 && share(h, (v) => v <= from + 1e-9) >= 0.1 - 1e-9);
      assert.ok(share(h, (v) => v < to - 1e-9) < 0.9 + 1e-9 && share(h, (v) => v <= to + 1e-9) >= 0.9 - 1e-9);
    });
    assert.equal(ahead.range.length, reach);
    const end = ahead.range.at(-1);
    assert.ok(end.to - end.from > 1.5 * (ahead.range[0].to - ahead.range[0].from));
    const [band] = out.priceRange.bands;
    assert.deepEqual(band.points.slice(1).map(({ from, to }) => ({ from, to })), ahead.range);
    assert.deepEqual(band.points[0], { i: last, from: price, to: price }); // nối liền với nến cuối
  }
  const cheap = candles.map((c) => ({ ...c, open: c.open - 60, high: c.high + 90, low: Math.max(0.1, c.low - 90), close: Math.max(1, c.close - 60) }));
  assert.ok(forecastOf(cheap).info.ahead.range.every((r) => r.from >= 0)); // giá không xuống dưới 0
});

test("MACD = EMA nhanh − EMA chậm; Signal = EMA của MACD; Histogram = MACD − Signal", () => {
  const candles = fakeCandles(120);
  const closes = candles.map((c) => c.close);
  const out = Indicators.compute("macd", candles, {});
  const fast = TA.ema(closes, 12);
  const slow = TA.ema(closes, 26);
  assert.equal(out.macd[24], null);
  close(out.macd[25], fast[25] - slow[25]);
  const signal = TA.ema(out.macd, 9);
  assert.equal(out.signal[32], null);
  close(out.signal[33], signal[33]);
  close(out.hist[100], out.macd[100] - out.signal[100]);
});

test("Aroon: đỉnh / đáy trong hôm nay và n phiên trước", () => {
  const mk = (high, low) => ({ open: 1, high, low, close: 1, volume: 1 });
  // n = 4: cửa sổ 5 phiên. Đỉnh cao nhất ở 2 phiên trước, đáy thấp nhất là hôm nay.
  const candles = [mk(5, 3), mk(6, 3), mk(9, 2), mk(7, 2), mk(6, 1)];
  const out = Indicators.compute("aroon", candles, { period: 4 });
  assert.equal(out.up[3], null);
  close(out.up[4], (100 * (4 - 2)) / 4);
  close(out.down[4], 100);
});

test("DMI: +DM / −DM, TR, DI = 100 × RMA(DM) ÷ RMA(TR), DX", () => {
  const candles = fakeCandles(80);
  const out = Indicators.compute("dmi", candles, { period: 5 });
  const plus = [null];
  const minus = [null];
  for (let i = 1; i < candles.length; i++) {
    const up = candles[i].high - candles[i - 1].high;
    const down = candles[i - 1].low - candles[i].low;
    plus.push(up > down && up > 0 ? up : 0);
    minus.push(down > up && down > 0 ? down : 0);
  }
  const tr = TA.rma(TA.trueRange(candles), 5);
  const i = 60;
  const p = (100 * TA.rma(plus, 5)[i]) / tr[i];
  const m = (100 * TA.rma(minus, 5)[i]) / tr[i];
  close(out.diPlus[i], p);
  close(out.diMinus[i], m);
  close(out.dx[i], (100 * Math.abs(p - m)) / (p + m));
  assert.ok(out.dx.every((v) => v === null || (v >= 0 && v <= 100)));
});

test("RVGI: tổng n phiên thân nến làm mượt ÷ tổng n phiên biên độ làm mượt", () => {
  const candles = fakeCandles(60);
  const out = Indicators.compute("rvgi", candles, { period: 10 });
  const sw = (f, i) => (f(candles[i]) + 2 * f(candles[i - 1]) + 2 * f(candles[i - 2]) + f(candles[i - 3])) / 6;
  const body = (c) => c.close - c.open;
  const range = (c) => c.high - c.low;
  const at = (i) => {
    let b = 0;
    let r = 0;
    for (let k = 0; k < 10; k++) {
      b += sw(body, i - k);
      r += sw(range, i - k);
    }
    return b / r;
  };
  assert.equal(out.rvgi[11], null);
  close(out.rvgi[12], at(12));
  close(out.signal[40], (at(40) + 2 * at(39) + 2 * at(38) + at(37)) / 6);
});

test("MFI: dòng tiền vào ÷ tổng dòng tiền; phiên giá điển hình không đổi không tính", () => {
  const flat = (v, volume) => ({ high: v, low: v, close: v, volume }); // giá điển hình đúng bằng v
  const out = Indicators.compute("mfi", [flat(10, 1), flat(11, 2), flat(10, 3), flat(10, 9), flat(12, 5)], { period: 3 }).mfi;
  assert.deepEqual(out.slice(0, 3), [null, null, null]);
  close(out[3], (100 * 22) / (22 + 30)); // vào 11 × 2, ra 10 × 3, phiên đứng giá bỏ
  close(out[4], (100 * 60) / (60 + 30)); // phiên 11 × 2 rơi khỏi cửa sổ, thêm 12 × 5
  assert.deepEqual(Indicators.compute("mfi", [10, 10, 10].map((v) => flat(v, 5)), { period: 2 }).mfi, [null, null, null]);
});

test("Vortex: VI± = tổng lực lên, xuống ÷ tổng True Range", () => {
  const bar = (high, low, shut) => ({ high, low, close: shut });
  const { viPlus, viMinus } = Indicators.compute("vortex", [bar(10, 8, 9), bar(12, 9, 11), bar(11, 7, 8)], { period: 2 });
  assert.deepEqual([viPlus.slice(0, 2), viMinus.slice(0, 2)], [[null, null], [null, null]]);
  // Lực lên |12 − 8|, |11 − 9|; lực xuống |9 − 10|, |7 − 12|; TR 3 và 4
  close(viPlus[2], 6 / 7);
  close(viMinus[2], 6 / 7);
  const rise = Indicators.compute("vortex", Array.from({ length: 20 }, (_, i) => bar(10 + i, 8 + i, 9 + i)), { period: 12 });
  close(rise.viPlus[19], 1.5); // lên đều 1: lực lên 3, lực xuống 1, TR 2
  close(rise.viMinus[19], 0.5);
});

/* ---------- Nhóm 3: Tâm lý thị trường (yêu cầu 24/12/2026, mục 7 "Kiểm tra bắt buộc") ---------- */

const closes = (values) => values.map((v) => ({ open: v, high: v, low: v, close: v, volume: 1 }));
/* 13 giá đóng (N + 1 với N = 12) có đúng `ups` phiên tăng; phiên không tăng thì giảm 1. */
const withUps = (ups) => closes([100, ...Array.from({ length: 12 }, (_, k) => (k < ups ? 1 : -1))].reduce((a, step, k) => (k ? [...a, a[k - 1] + step] : [step]), []));

test("PSY: 100 × số phiên tăng trong N phiên ÷ N; giá trị đầu cần N + 1 giá đóng", () => {
  close(Indicators.compute("psy", withUps(9), {}).psy[12], 75);
  close(Indicators.compute("psy", withUps(2), {}).psy[12], 16.6667, 1e-4);
  const out = Indicators.compute("psy", withUps(9), {}).psy;
  assert.deepEqual(out.slice(0, 12), new Array(12).fill(null)); // 12 giá đóng chưa đủ
  const flat = Indicators.compute("psy", closes(new Array(20).fill(100)), {}).psy;
  assert.equal(flat[19], 0); // đứng giá không tính là tăng
  assert.deepEqual(Indicators.compute("psy", closes([1, 2, 3]), { period: 12 }).psy, [null, null, null]); // quá ngắn: để trống, không ra 0
  assert.deepEqual(Indicators.get("psy").levels({ upper: 80, lower: 20 }), [80, 20]);
});

test("Ulcer Index: √(tổng r² của N phiên ÷ N), r so với đỉnh N phiên tính cả phiên hiện tại", () => {
  const out = Indicators.compute("ulcer", closes([100, 100, 100, 100, 100, 98, 96, 96, 98]), { period: 5 }).ui;
  assert.deepEqual(out.slice(0, 8), new Array(8).fill(null)); // giá trị đầu cần 2N − 1 = 9 giá đóng
  close(out[8], 2.8284, 1e-4); // r = 0, −2, −4, −4, −2: √(40 ÷ 5)
  close(out[8], Math.sqrt(8));
  assert.equal(Indicators.compute("ulcer", closes(new Array(30).fill(100)), {}).ui[29], 0);
  assert.equal(Indicators.compute("ulcer", closes([100, 99]), {}).ui.every((v) => v === null), true);
  assert.deepEqual(Indicators.get("ulcer").levels({ threshold: 7 }), [7]);
  assert.deepEqual(Indicators.defaults(Indicators.get("ulcer")), { period: 10, threshold: 5 });
});

test("PSY, Ulcer Index, Bạch tuộc: thêm nến mới không đổi giá trị của các nến đã có", () => {
  const prices = Array.from({ length: 80 }, (_, i) => 100 + 10 * Math.sin(i / 4) + (i % 3));
  const wavy = (list) => list.map((v, i) => ({ open: v - 0.3, high: v + 1 + (i % 2), low: v - 1 - (i % 3) / 2, close: v, volume: 1 }));
  for (const id of ["psy", "ulcer", "bachtuoc"]) {
    const before = Indicators.compute(id, wavy(prices.slice(0, 60)), {});
    const after = Indicators.compute(id, wavy(prices), {});
    for (const key of Object.keys(before)) assert.deepEqual(after[key].slice(0, 60), before[key], `${id}.${key}`);
  }
});

/* Bạch tuộc = mục Earth-2 của AFL (tra ngày 24/12/2026). Giá tăng đều 1 mỗi phiên, cao = đóng + 1, thấp = đóng − 1 thì mọi tỷ lệ là hằng số:
 * VAR2 = đóng; cặp trong: (VAR2 − LLV(VAR2,15)) ÷ (HHV(thấp,15) − LLV(VAR2,15)) = 14 ÷ 13; VAR22 = 10 ÷ 11 × 100, nên cặp ngoài = 90,909. */
const steady = (n) => Array.from({ length: n }, (_, i) => ({ open: 100 + i, high: 101 + i, low: 99 + i, close: 100 + i, volume: 1 }));

test("Bạch tuộc: cặp trong = EMA(tỷ lệ 15 phiên, 2) × 38 và (−EMA + 0,01) × 38; cặp ngoài = ±EMA(3·VAR33 − 2·VAR44, 5)", () => {
  const out = Indicators.compute("bachtuoc", steady(60), {});
  assert.equal(out.inner[14], null); // tỷ lệ có từ phiên 15 (chỉ số 14), EMA 2 phiên cần thêm một phiên
  close(out.inner[15], (38 * 14) / 13);
  close(out.innerLow[59], (-14 / 13 + 0.01) * 38);
  assert.equal(out.outer[30], null); // VAR22 từ chỉ số 9, VAR33 18, VAR44 27, EMA 5 phiên: 31
  close(out.outer[31], 1000 / 11);
  close(out.outerLow[59], -1000 / 11);
  assert.equal(out.rising[59], -1); // đứng yên không phải đi lên: màu đi xuống như IIf(bridget > Ref(bridget,-1), ...)
  assert.deepEqual(Indicators.defaults(Indicators.get("bachtuoc")), { inner: 15, outer: 10, trend: 27 });
});

test("Bạch tuộc: hiện số nguyên ở mọi chỗ nhưng giá trị tính ra giữ nguyên phần lẻ", () => {
  assert.equal(Indicators.get("bachtuoc").precision, 0);
  const out = Indicators.compute("bachtuoc", steady(60), {});
  assert.ok(!Number.isInteger(out.inner[15])); // (38 × 14) / 13 = 40,92…: chỉ làm tròn lúc hiện
});

test("Bạch tuộc: hai đường đỏ cộng lại 0,38, cặp ngoài đối xứng, cột chỉ ±30 (không có thì trống), chấm nằm ở 0", () => {
  const candles = Array.from({ length: 200 }, (_, i) => {
    const v = 100 + 15 * Math.sin(i / 9) + 4 * Math.sin(i / 2.3);
    return { open: v + Math.sin(i), high: v + 1.5, low: v - 1.5, close: v, volume: 1 };
  });
  const out = Indicators.compute("bachtuoc", candles, {});
  for (let i = 0; i < candles.length; i++) {
    if (out.inner[i] !== null) close(out.inner[i] + out.innerLow[i], 0.38);
    if (out.outer[i] !== null) assert.equal(out.outerLow[i], -out.outer[i]);
    if (out.outer[i] !== null && out.outer[i - 1] !== null && i > 0) assert.equal(out.rising[i], out.outer[i] > out.outer[i - 1] ? 1 : -1);
    assert.ok([null, 30].includes(out.column[i]), `cột ${i}`);
    assert.equal(out.columnLow[i], out.column[i] === null ? null : -30);
    assert.ok([null, 0].includes(out.dot[i]), `chấm ${i}`);
  }
});

test("Bạch tuộc: cột xanh khi có mẫu giảm rồi nhích lên ở vùng thấp; chấm xanh khi trend cắt lên 5", () => {
  const bar = (c) => ({ open: c, high: c + 0.5, low: c - 0.5, close: c, volume: 1 });
  const fall = Array.from({ length: 30 }, (_, i) => 40 - i); // 40 → 11
  // Phiên cuối 11 sau 12, 11, 10: đóng ≥ hôm qua, hôm qua ≤ hôm kia, đóng ≥ hôm kia, 3 phiên trước > hôm qua (nhánh sau của VARA1)
  assert.equal(Indicators.compute("bachtuoc", [...fall, 12, 11, 10, 11].map(bar), {}).column[33], 30);
  assert.equal(Indicators.compute("bachtuoc", [...fall, 12, 11, 10, 9.5].map(bar), {}).column[33], null); // vẫn giảm: không có cột
  // Giảm đều 40 phiên rồi bật mạnh: đúng một chấm, ở phiên bật lên đầu tiên
  const bounce = [...Array.from({ length: 40 }, (_, i) => 100 - i), ...Array.from({ length: 15 }, (_, i) => 65 + 4 * i)];
  const dots = Indicators.compute("bachtuoc", bounce.map(bar), {}).dot.flatMap((d, i) => (d === 0 ? [i] : []));
  assert.deepEqual(dots, [40]);
});

test("Đối chiếu AmiBroker: VN30 tuần, nến đóng 1681,39 (ảnh người dùng gửi 24/12/2026), dữ liệu DNSE", () => {
  // Ảnh AmiBroker: PSY 16,6667; UI 8,08549; Bạch tuộc ±1,33189, 0,33948 và khoảng 0,0405. Dữ liệu VNDirect ghi giá thấp của chỉ số
  // khác DNSE nên cặp trong ra 0,33335 / 0,04665: AmiBroker của người dùng dùng giá cao, thấp giống DNSE.
  const { bars } = JSON.parse(require("fs").readFileSync(require("path").join(__dirname, "fixtures", "vn30-tuan-dnse.json"), "utf8"));
  const weeks = bars.map(([time, open, high, low, shut]) => ({ time, open, high, low, close: shut, volume: 1 }));
  const n = weeks.length - 1;
  close(Indicators.compute("psy", weeks, {}).psy[n], 16.6667, 1e-4);
  close(Indicators.compute("ulcer", weeks, {}).ui[n], 8.08549, 1e-5);
  const out = Indicators.compute("bachtuoc", weeks, {});
  close(Math.abs(out.outer[n]), 1.33189, 1e-5);
  close(out.outerLow[n], -out.outer[n]);
  close(out.innerLow[n], 0.33948, 1e-5);
  close(out.inner[n], 0.04052, 1e-5);
});

test("Bạch tuộc: giá đi ngang (chia cho 0) thì để trống, không ra 0 hay NaN; quá ngắn cũng để trống", () => {
  const out = Indicators.compute("bachtuoc", closes(new Array(60).fill(100)), {});
  for (const key of ["inner", "innerLow", "outer", "outerLow", "rising", "dot"]) assert.equal(out[key].every((v) => v === null), true, key);
  const short = Indicators.compute("bachtuoc", steady(5), {});
  assert.equal(Object.values(short).every((list) => list.every((v) => v === null)), true);
});

test("Đường hai màu: đoạn nối mang màu phiên cuối đoạn như AmiBroker, chỗ hở giữ trong suốt", () => {
  const data = [{ time: 1, value: 4 }, { time: 2, value: 5 }, { time: 3, value: 6, color: "transparent" }, { time: 4 }, { time: 5, value: 7 }, { time: 6, value: 3 }];
  const above = splitColors(data, (d) => d.value > 5, { color: "#1565c0", color2: "#ef5350" }); // ngưỡng 5 như Ulcer Index
  // Đoạn 1→2 kết thúc ở 5 (= ngưỡng, vẫn là dưới): xanh. Đoạn 2→3 kết thúc ở 6: đỏ dù bắt đầu ở 5. Đoạn 5→6 kết thúc ở 3: xanh.
  assert.deepEqual(data.map((d) => d.color), ["#1565c0", "#ef5350", "transparent", undefined, "#1565c0", "#1565c0"]);
  assert.deepEqual([...above], [3, 5]); // số trên chú thích: tô theo chính phiên đó
});

test("SuperTrend: đảo chiều khi đóng cửa vượt dải; đường ở dải dưới khi tăng, dải trên khi giảm", () => {
  // Giảm đều rồi tăng mạnh: phải có lúc chuyển sang tăng.
  const candles = [];
  for (let i = 0; i < 40; i++) {
    const base = i < 20 ? 100 - i : 80 + (i - 20) * 4;
    candles.push({ open: base, high: base + 1, low: base - 1, close: base, volume: 1 });
  }
  const out = Indicators.compute("supertrend", candles, { period: 5, factor: 2 });
  const firstTrend = out.trend.findIndex((t) => t !== null);
  assert.equal(out.trend[firstTrend], -1); // phiên đầu có ATR: giảm
  const flip = out.trend.findIndex((t) => t === 1);
  assert.ok(flip > 20, "phải chuyển sang tăng sau khi giá bật lên");
  for (let i = 0; i < candles.length; i++) {
    if (out.trend[i] === 1) assert.ok(out.up[i] < candles[i].close && out.down[i] === null);
    if (out.trend[i] === -1) assert.ok(out.down[i] !== null && out.up[i] === null);
  }
  // Khi đang giảm, dải trên chỉ được hạ xuống (giá không vượt lên trên nó).
  for (let i = firstTrend + 1; i < flip; i++) assert.ok(out.down[i] <= out.down[i - 1] + 1e-9);
});

test("Bollinger: σ chia n (không phải n − 1)", () => {
  const candles = fakeCandles(50);
  const out = Indicators.compute("bollinger", candles, { period: 20, mult: 2 });
  const win = candles.slice(11, 31).map((c) => c.close);
  const mean = win.reduce((a, b) => a + b, 0) / 20;
  const sigma = Math.sqrt(win.reduce((a, b) => a + (b - mean) ** 2, 0) / 20);
  close(out.middle[30], mean);
  close(out.upper[30], mean + 2 * sigma);
  close(out.lower[30], mean - 2 * sigma);
});

test("VPVR: chia khối lượng theo đoạn Đỉnh–Đáy, POC và Value Area", () => {
  const candles = [
    { open: 10, high: 14, low: 10, close: 14, volume: 400 }, // trải đều 4 hàng: 100 mỗi hàng
    { open: 11, high: 12, low: 11, close: 12, volume: 300 }, // dồn vào hàng 11–12
  ];
  const out = Indicators.compute("vpvr", candles, { rows: 4, va: 70 });
  assert.deepEqual(out.profile.rows.map((r) => r.volume), [100, 400, 100, 100]);
  close(out.poc, 11.5);
  // Tổng 700, cần 490: hàng POC 400 + hàng trên (bằng hàng dưới → lấy hàng trên) 100 = 500.
  assert.deepEqual(out.profile.rows.map((r) => r.inValueArea), [false, true, true, false]);
  close(out.vah, 13);
  close(out.val, 11);
  // POC vẽ nét liền, đậm; VAH, VAL nét đứt.
  assert.deepEqual(out.lines.levels.map((l) => [l.label, !!l.bold, !!l.dash]), [["POC", true, false], ["VAH", false, true], ["VAL", false, true]]);
});

test("VPVR: khối lượng phiên tăng là mua, phiên giảm là bán; vị trí trái / phải; màu xanh biển, vàng, POC đỏ tươi", () => {
  const candles = [
    { open: 10, high: 14, low: 10, close: 14, volume: 400 }, // phiên tăng: mua 100 mỗi hàng
    { open: 12, high: 12, low: 11, close: 11, volume: 300 }, // phiên giảm: bán 300 ở hàng 11–12
    { open: 13, high: 13, low: 13, close: 13, volume: 50 }, // C = O tính là mua, như cột Khối lượng
  ];
  const def = Indicators.get("vpvr");
  const out = Indicators.compute("vpvr", candles, Indicators.defaults(def, { rows: 4 }));
  assert.deepEqual(out.profile.rows.map((r) => [r.buy, r.sell, r.volume]), [[100, 0, 100], [100, 300, 400], [100, 0, 100], [150, 0, 150]]);
  assert.equal(out.profile.left, false); // mặc định bám phải
  assert.equal(Indicators.compute("vpvr", candles, Indicators.defaults(def, { rows: 4, side: "Trái" })).profile.left, true);
  assert.equal(ITEMS.vpvr.params.side, "Trái"); // trong nhóm chỉ báo bám trái, không che đường dự phóng

  const plot = (key) => def.plots.find((x) => x.key === key);
  assert.deepEqual([plot("profile").color, plot("profile").color2, plot("profile").names], ["#2962ff", "#fdd835", ["mua", "bán"]]);
  assert.equal(plot("lines").color, "#ff3b3b");
  const red = (hex) => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16));
  const [poc, candle] = [red("#ff3b3b"), red("#ef5350")];
  assert.ok(poc[0] > candle[0] && poc[1] < candle[1] && poc[2] < candle[2]); // đỏ tươi hơn màu nến giảm
});

test("Bản lưu VPVR trước bản 10: hai màu cũ (ngoài / trong vùng chính) về mua / bán mới, POC đỏ cũ về đỏ tươi; màu tự chọn khác thì giữ", () => {
  const def = Indicators.get("vpvr");
  const open = (version, styles) => mergeStyles(def, {}, readList({ version, list: [{ type: "vpvr", styles }] })[0].styles);
  const saved = { profile: { visible: true, color: "#5d606b", color2: "#2962ff" }, lines: { visible: false, color: "#EF5350" } };
  const s = open(9, saved);
  assert.deepEqual([s.profile.color, s.profile.color2, s.profile.visible, s.lines.color, s.lines.visible], ["#2962ff", "#fdd835", true, "#ff3b3b", false]);
  assert.equal(open(9, { lines: { color: "#00ff00" } }).lines.color, "#00ff00");
  const kept = open(10, saved); // chọn lại sau khi đã chuyển thì giữ
  assert.deepEqual([kept.profile.color, kept.profile.color2, kept.lines.color], ["#5d606b", "#2962ff", "#ef5350"]);
});

test("Correlation: cùng chiều → 1, ngược chiều → −1, thiếu dữ liệu so sánh → null", () => {
  const candles = fakeCandles(40);
  const x = candles.map((c) => c.close);
  const same = Indicators.compute("correlation", candles, { period: 10 }, { closes: () => x.map((v) => 2 * v + 5) });
  close(same.r[30], 1);
  const opposite = Indicators.compute("correlation", candles, { period: 10 }, { closes: () => x.map((v) => -v) });
  close(opposite.r[30], -1);
  const missing = Indicators.compute("correlation", candles, { period: 10 }, { closes: () => null });
  assert.ok(missing.r.every((v) => v === null));
  assert.equal(Indicators.normalize(Indicators.get("correlation"), { symbol: "hose:vn30" }).symbol, "HOSE:VN30");
  assert.equal(Indicators.check(Indicators.get("correlation").params[0], "VNINDEX").ok, false);
});

test("Fibonacci: ví dụ trong tài liệu (A = 20, B = 30, C = 26)", () => {
  const mk = (high, low) => ({ open: low, high, low, close: high, volume: 1 });
  const candles = [mk(22, 20), mk(25, 21), mk(30, 24), mk(29, 26), mk(28, 27)];
  const out = Indicators.compute("fibonacci", candles, { lookback: 50 });
  assert.equal(out.wave.up, true);
  assert.deepEqual([out.wave.A.price, out.wave.B.price, out.wave.C.price], [20, 30, 26]);
  close(out.retracement.levels.find((l) => l.label === "0.618").price, 23.82);
  close(out.extension.levels.find((l) => l.label === "1.618").price, 42.18);
  assert.equal(out.retracement.levels[0].from, candles[0].time); // vẽ từ điểm A
});

test("Histogram tô màu theo dấu; tìm chỉ báo không dấu", () => {
  const axis = makeTimeAxis([1, 2, 3], "D");
  assert.deepEqual(placeHistogram([1, -2, null], 0, axis, "up", "down"), [
    { time: 1, value: 1, color: "up" },
    { time: 2, value: -2, color: "down" },
  ]);
  // Khoảng hở: thư viện nối thẳng qua ô trống, nên điểm trước đó phải mang màu trong suốt.
  assert.deepEqual(placeLine([1, null, 3], 0, axis, true), [{ time: 1, value: 1, color: "transparent" }, { time: 2 }, { time: 3, value: 3 }]);
  assert.equal(fold("Đường Trung Bình"), "duong trung binh");
});

test("MA khối lượng: bản lưu trước bản 8 còn ghi là ẩn thì hiện lên một lần, sau đó tắt đi thì giữ", () => {
  const styles = { volume: { visible: true, color: "#00ff00", color2: "#ef5350" }, ma: { visible: false, color: "#ff8800", weight: 2 } };
  const read = (version) => mergeStyles(Indicators.get("volume"), {}, readList({ version, list: [{ type: "volume", styles }] })[0].styles);
  for (const version of [0, 3, 7]) assert.deepEqual([read(version).ma.visible, read(version).ma.color, read(version).volume.color], [true, "#ff8800", "#00ff00"]); // màu tự chọn vẫn còn
  assert.equal(read(8).ma.visible, false);
  // Chikou của Ichimoku dự phóng: từ bản 9 mặc định hiện, bản lưu nào cũng hiện; sau đó người dùng tắt thì giữ.
  const chikou = (version, visible) => mergeStyles(Indicators.get("ichimoku-forecast"), {}, readList({ version, list: [{ type: "ichimoku-forecast", styles: { chikou: { visible } } }] })[0].styles).chikou.visible;
  assert.deepEqual([6, 7, 8].map((v) => chikou(v, false)), [true, true, true]);
  assert.equal(chikou(9, false), false);
});

test("Khối lượng: cột tô theo hướng nến, MA khối lượng là SMA", () => {
  const mk = (open, close, volume) => ({ open, high: Math.max(open, close), low: Math.min(open, close), close, volume });
  const candles = [mk(10, 11, 100), mk(11, 10, 200), mk(10, 10, 300)];
  const out = Indicators.compute("volume", candles, { maLength: 2 });
  assert.deepEqual(out.volume, [100, 200, 300]);
  assert.deepEqual(out.direction, [1, -1, 1]); // C = O tính là phiên tăng
  assert.deepEqual(out.ma, [null, 150, 250]);
  const axis = makeTimeAxis([1, 2, 3], "D");
  // Màu theo hướng nến, không theo dấu khối lượng (luôn dương).
  assert.deepEqual(
    placeHistogram(out.volume, 0, axis, "up", "down", out.direction).map((d) => d.color),
    ["up", "down", "up"]
  );
  const def = Indicators.get("volume");
  assert.notEqual(def.plots.find((p) => p.key === "ma").visible, false); // MA mặc định hiện
  assert.match(def.plots.find((p) => p.key === "ma").note({ maLength: 20 }), /trung bình của 20 nến/);
  assert.equal(def.pane, "own"); // pane riêng…
  assert.equal(def.pinBottom, true); // …luôn nằm dưới cùng
  assert.equal(def.builtin, true); // chỉ báo mặc định: luôn có, không xóa
  assert.equal(def.collapseHidden, true); // tắt là gỡ hẳn pane
});

/* ---------- Các nhóm chỉ báo ---------- */

test("Nhóm chỉ báo: mục nào cũng trỏ tới chỉ báo, tham số, màu có thật", () => {
  for (const { name, items } of GROUPS) for (const key of items) assert.ok(ITEMS[key], `${name}: không có mục ${key}`);
  for (const [key, { def: id, params = {}, colors = {} }] of Object.entries(ITEMS)) {
    const def = Indicators.get(id);
    assert.ok(def, key);
    for (const [name, value] of Object.entries(params)) assert.ok(Indicators.check(def.params.find((p) => p.key === name), value).ok, `${key}.${name}`);
    const allowed = def.plots.flatMap((p) => [p.key, ...(p.color2 ? [p.key + "2"] : [])]);
    for (const name of Object.keys(colors)) assert.ok(allowed.includes(name), `${key}: không có đường ${name}`);
    assert.ok(GROUPS.some((g) => g.items.includes(key)), `${key} không thuộc nhóm nào`);
  }
  // Các phần của Ichimoku: "Về mặc định" là hiện hết, nên phần nào cũng phải mặc định hiện.
  const plots = Indicators.get("ichimoku-forecast").plots;
  for (const key of PARTS.flatMap((p) => p.keys)) assert.notEqual(plots.find((p) => p.key === key).visible, false, key);
  assert.deepEqual(itemsOf(["west", "trade"]).filter((k) => k === "vpvr"), ["vpvr"]); // hai nhóm cùng có thì chỉ một bản
});

test("Nhóm chỉ báo: nhận ra chỉ báo người dùng đã tự thêm", () => {
  const ma = (params) => Indicators.defaults(Indicators.get("ma"), params);
  assert.equal(fits("ma200", "ma", ma({ period: 200 })), true);
  assert.equal(fits("ma50", "ma", ma({ period: 200 })), false); // MA 200 không thay được MA 50
  assert.equal(fits("rsi", "rsi", { period: 21 }), true); // RSI chu kỳ nào cũng là RSI
  assert.equal(fits("bb", "bollinger", { period: 20, mult: 2.5 }), true);
  assert.equal(fits("bb22", "bollinger", { period: 20, mult: 2 }), false);
  assert.equal(fits("mfi", "rsi", { period: 14 }), false);
});

test("Nhóm chỉ báo: đọc bản lưu", () => {
  const base = Object.fromEntries(GROUPS.map((g) => [g.id, g.items]));
  const none = { groups: [], rest: {}, pairs: PAIRS, members: base };
  for (const old of [null, [], [{ type: "rsi" }], { version: 8, list: [] }]) assert.deepEqual(readGroups(old), none); // bản lưu trước khi có nhóm
  const got = readGroups({
    version: 8,
    list: [],
    groups: ["west", "trade", "la"],
    rest: { rsi: { type: "rsi", params: { period: 21 } }, mfi: { type: "rsi" }, la: { type: "rsi" }, macd: null },
    pairs: ["HOSE:VCB", "HOSE:VCB", "vcb", 3, "<b>:X"],
  });
  assert.deepEqual(got, { groups: ["trade", "west"], rest: { rsi: { type: "rsi", params: { period: 21 } } }, pairs: ["HOSE:VCB"], members: base });
  assert.deepEqual(readGroups({ pairs: [] }).pairs, []); // đã xóa hết thì để trống, không tự thêm lại
  // Danh sách nhóm lúc lưu: nhóm nào thiếu hoặc hỏng thì coi là bản gốc (bản lưu trước khi sửa được nhóm).
  const { members } = readGroups({ members: { trade: ["rsi", 3, "ma#2"], west: "hỏng" } });
  assert.deepEqual([members.trade, members.west, members.market], [["rsi", "ma#2"], base.west, base.market]);
});

test("Nhóm chỉ báo: thêm, bỏ chỉ báo trong nhóm, mọi biểu đồ cùng theo", () => {
  const map = new Map();
  globalThis.localStorage = { getItem: (k) => map.get(k) ?? null, setItem: (k, v) => map.set(k, String(v)) };
  const heard = [];
  globalThis.dispatchEvent = (e) => heard.push(e.type);
  const G = IndicatorGroups;
  try {
    G.reload();
    assert.deepEqual(G.groupOf("trade").items, GROUPS.find((g) => g.id === "trade").items); // chưa sửa: bản gốc
    // Thêm MA 50 vào nhóm 1: đã có mục ma50 (nhóm 4) thì dùng lại, bật hai nhóm vẫn chỉ một đường.
    assert.equal(G.add("trade", "ma", { period: 50 }), "ma50");
    // Cùng loại, tham số khác thì thêm được nhiều lần; bản thứ hai cùng loại trong nhóm lấy màu khác.
    assert.equal(G.add("market", "ma", { period: 20 }), "ma#1");
    assert.equal(G.add("market", "ma", { period: 30, type: "EMA" }), "ma#2");
    assert.deepEqual(G.item("ma#1").colors, {});
    assert.match(G.item("ma#2").colors.ma, /^#[0-9a-f]{6}$/);
    assert.deepEqual(G.item("ma#2").params, { type: "EMA", period: 30 });
    assert.equal(G.add("market", "ma", { period: 20 }), null); // đúng chỉ báo, đúng tham số: nhóm có rồi
    assert.equal(G.add("volume", "rsi"), null); // nhóm Khối lượng không sửa
    assert.equal(G.add("trade", "volume"), null); // chỉ báo mặc định không thêm vào nhóm
    assert.deepEqual(G.groupOf("market").items.slice(-2), ["ma#1", "ma#2"]);
    assert.deepEqual(G.itemsOf(["trade", "west"]).filter((k) => k === "ma50"), ["ma50"]);
    // Bỏ mục gốc khỏi một nhóm: nhóm khác vẫn còn.
    G.remove("trade", "vpvr");
    assert.equal(G.groupOf("trade").items.includes("vpvr"), false);
    assert.equal(G.groupOf("west").items.includes("vpvr"), true);
    // Chỉ báo người dùng tự thêm, trùng hết tham số với mục tự thêm, thì nhóm dùng luôn.
    assert.equal(G.fits("ma#1", "ma", Indicators.defaults(Indicators.get("ma"), { period: 20 })), true);
    assert.equal(G.fits("ma#1", "ma", Indicators.defaults(Indicators.get("ma"), { period: 21 })), false);
    // Lưu lại: mở cửa sổ khác (đọc lại) vẫn thấy như vậy; mỗi lần đổi đều báo cho các biểu đồ.
    G.reload();
    assert.deepEqual(G.groupOf("market").items.slice(-2), ["ma#1", "ma#2"]);
    assert.equal(G.edited("trade") && G.edited("market") && !G.edited("west"), true);
    assert.ok(heard.length >= 5 && heard.every((type) => type === G.CHANGE));
    // Bỏ rồi thêm lại đúng như cũ: lại là bản gốc. Lấy lại danh sách gốc: mục tự thêm vẫn giữ, thêm lại thì dùng tên cũ.
    G.remove("market", "ma#1");
    G.remove("market", "ma#2");
    assert.equal(G.edited("market"), false);
    G.restore("trade");
    assert.equal(G.edited("trade"), false);
    assert.equal(G.add("west", "ma", { period: 20 }), "ma#1");
  } finally {
    delete globalThis.localStorage;
    delete globalThis.dispatchEvent;
    G.reload();
  }
});

test("Nhóm chỉ báo: bản lưu danh sách nhóm hỏng thì bỏ phần hỏng", () => {
  const got = IndicatorGroups.readCustom({
    groups: { trade: ["rsi", "rsi", "la", 3, "ma#1", "x#9"], volume: ["rsi"], west: "hỏng" },
    items: {
      "ma#1": { def: "ma", params: { period: 99999 }, colors: { ma: "#ABCDEF", x: "đỏ" } },
      "x#9": { def: "không-có" },
      "volume#2": { def: "volume" },
      "<b>": { def: "rsi" },
    },
  });
  assert.deepEqual(Object.keys(got.items), ["ma#1"]);
  assert.deepEqual(got.items["ma#1"].params, { type: "SMA", period: 1000 }); // tham số kẹp trong giới hạn
  assert.deepEqual(got.items["ma#1"].colors, { ma: "#ABCDEF" });
  assert.deepEqual(got.groups, { trade: ["rsi", "ma#1"] }); // nhóm Khối lượng không sửa được
  // Nhóm người dùng tự sửa có Ichimoku cũ: cùng tên mục, nay là chỉ báo Ichimoku chung.
  const old = IndicatorGroups.readCustom({ items: { "ichimoku#1": { def: "ichimoku", params: { kijun: 20 } } }, groups: { west: ["ichimoku#1"] } });
  assert.deepEqual([old.items["ichimoku#1"].def, old.items["ichimoku#1"].params.kijun, old.groups.west], ["ichimoku-forecast", 20, ["ichimoku#1"]]);
  assert.deepEqual(IndicatorGroups.readCustom(null), { groups: {}, items: {}, names: {}, made: [], seq: 0 });
  // Tên nhóm gốc đã đổi: bỏ khoảng trắng thừa, cắt 40 ký tự; Khối lượng, nhóm lạ, tên trống, tên trùng tên gốc thì bỏ.
  const names = IndicatorGroups.readCustom({
    names: { trade: "  Lướt   sóng ", strength: "x".repeat(60), volume: "KL", la: "y", mood: "   ", relation: "Nhóm 4: Tương quan", west: 5 },
  });
  assert.deepEqual(names.names, { trade: "Lướt sóng", strength: "x".repeat(40) });
  // Nhóm tự tạo: id phải đúng dạng own + số, không trùng; tên trống thì đặt tạm; mục lạ bỏ; seq không nhỏ hơn id đã có.
  const made = IndicatorGroups.readCustom({
    items: { "ma#1": { def: "ma", params: { period: 10 } } },
    made: [{ id: "own3", name: "  Lướt   sóng ", items: ["rsi", "ma#1", "la", "rsi"] }, { id: "own3", name: "trùng" }, { id: "trade", name: "x" }, { id: "own4" }, "hỏng"],
    seq: 2,
  });
  assert.deepEqual(made.made, [{ id: "own3", name: "Lướt sóng", items: ["rsi", "ma#1"] }, { id: "own4", name: "Nhóm mới", items: [] }]);
  assert.equal(made.seq, 4);
});

test("Nhóm chỉ báo tự tạo: tạo, thêm chỉ báo, đổi tên, xóa; mọi biểu đồ cùng theo", () => {
  const map = new Map();
  globalThis.localStorage = { getItem: (k) => map.get(k) ?? null, setItem: (k, v) => map.set(k, String(v)) };
  const heard = [];
  globalThis.dispatchEvent = (e) => heard.push(e.type);
  const G = IndicatorGroups;
  try {
    G.reload();
    const id = G.createGroup();
    assert.equal(id, "own1");
    assert.deepEqual(G.groupOf(id), { id, name: "Nhóm 7", items: [] }); // sau 6 nhóm gốc
    assert.deepEqual(G.list().map((g) => g.id), [...GROUPS.map((g) => g.id), id]); // đứng sau các nhóm gốc
    assert.equal(G.editable(id) && G.isMade(id) && !G.isMade("trade") && !G.edited(id), true);
    // Thêm chỉ báo như nhóm gốc: MA 10 mới thì thành mục tự thêm, RSI thì dùng lại mục gốc.
    assert.equal(G.add(id, "ma", { period: 10 }), "ma#1");
    assert.equal(G.add(id, "rsi"), "rsi");
    assert.deepEqual(G.members()[id], ["ma#1", "rsi"]);
    assert.deepEqual(G.itemsOf(["trade", id]).filter((k) => k === "rsi"), ["rsi"]); // bật cùng nhóm 1: RSI vẫn một đường
    G.remove(id, "rsi");
    assert.deepEqual(G.groupOf(id).items, ["ma#1"]);
    // Đổi tên: bỏ khoảng trắng thừa, tên trống thì không đổi.
    assert.equal(G.renameGroup(id, "  Lướt   sóng  "), true);
    assert.equal(G.renameGroup(id, "   "), false);
    assert.equal(G.groupOf(id).name, "Lướt sóng");
    // Nhóm thứ hai lấy số nhóm nhỏ nhất chưa dùng; lưu lại rồi đọc lại (cửa sổ khác) vẫn còn.
    const second = G.createGroup();
    assert.equal(G.groupOf(second).name, "Nhóm 7");
    G.reload();
    assert.deepEqual(G.list().slice(-2).map((g) => [g.id, g.name, g.items]), [[id, "Lướt sóng", ["ma#1"]], [second, "Nhóm 7", []]]);
    // Xóa: không còn trong danh sách; id của nhóm đã xóa không dùng lại (tab đang đóng có thể còn ghi nó đang bật).
    G.deleteGroup(id);
    assert.equal(G.groupOf(id), null);
    assert.equal(Object.hasOwn(G.members(), id), false);
    G.deleteGroup("trade"); // nhóm gốc không xóa được
    assert.ok(G.groupOf("trade"));
    assert.equal(G.createGroup(), "own3");
    assert.ok(heard.length >= 8 && heard.every((type) => type === G.CHANGE));
  } finally {
    delete globalThis.localStorage;
    delete globalThis.dispatchEvent;
    G.reload();
  }
});

test("Nhóm chỉ báo gốc: đổi tên ở mọi biểu đồ, trừ Khối lượng; đặt lại tên gốc thì như chưa đổi", () => {
  const map = new Map();
  globalThis.localStorage = { getItem: (k) => map.get(k) ?? null, setItem: (k, v) => map.set(k, String(v)) };
  const heard = [];
  globalThis.dispatchEvent = (e) => heard.push(e.type);
  const G = IndicatorGroups;
  try {
    G.reload();
    heard.length = 0;
    assert.equal(G.renameGroup("trade", "  Lướt   sóng T+ "), true);
    assert.deepEqual(heard, [G.CHANGE]); // hàng nút, menu ƒx của mọi ô dựng lại theo
    assert.equal(G.groupOf("trade").name, "Lướt sóng T+");
    assert.deepEqual(G.groupOf("trade").items, GROUPS.find((g) => g.id === "trade").items); // chỉ đổi tên, danh sách giữ nguyên
    assert.equal(G.list().find((g) => g.id === "trade").name, "Lướt sóng T+");
    assert.equal(GROUPS.find((g) => g.id === "trade").name, "Nhóm 1: Trade"); // bản gốc không bị sửa
    assert.equal(G.edited("trade"), false); // "Lấy lại danh sách gốc" chỉ hiện khi danh sách đổi, không phải khi đổi tên
    // Đổi tên và sửa danh sách cùng lúc, đọc lại (cửa sổ khác) vẫn còn cả hai.
    G.add("trade", "ma", { period: 20 });
    G.reload();
    assert.equal(G.groupOf("trade").name, "Lướt sóng T+");
    assert.ok(G.groupOf("trade").items.includes("ma#1"));
    // Tên trống, tên như cũ: không đổi; Khối lượng, nhóm lạ: không đổi được.
    assert.equal(G.renameGroup("trade", "  "), false);
    assert.equal(G.renameGroup("trade", "Lướt sóng T+"), false);
    assert.equal(G.renameGroup("volume", "KL"), false);
    assert.equal(G.groupOf("volume").name, "Khối lượng");
    assert.equal(G.renameGroup("la", "x"), false);
    // Đặt lại đúng tên gốc: xóa khỏi bản lưu, như chưa từng đổi.
    assert.equal(G.renameGroup("trade", "Nhóm 1: Trade"), true);
    assert.equal(Object.hasOwn(JSON.parse(map.get(G.CUSTOM_KEY)).names, "trade"), false);
    // Nhóm tự tạo lấy số nhóm chưa có trong tên đang hiện, kể cả tên nhóm gốc đã đổi: khỏi hai nút cùng tên.
    G.renameGroup("market", "Nhóm 7");
    assert.equal(G.groupOf(G.createGroup()).name, "Nhóm 8");
  } finally {
    delete globalThis.localStorage;
    delete globalThis.dispatchEvent;
    G.reload();
  }
});

test("Nhóm chỉ báo tự tạo: bản lưu của biểu đồ bật nhóm đã bị xóa thì vẫn giữ để gỡ chỉ báo của nó", () => {
  const map = new Map();
  globalThis.localStorage = { getItem: (k) => map.get(k) ?? null, setItem: (k, v) => map.set(k, String(v)) };
  globalThis.dispatchEvent = () => {};
  const G = IndicatorGroups;
  try {
    G.reload();
    const id = G.createGroup();
    G.add(id, "rsi");
    const got = readGroups({ groups: [id, "own9", "la", "trade"], members: { [id]: ["rsi"], own9: ["ma#4", 5] } });
    // own1 còn, own9 đã xóa: cả hai giữ id; own9 giữ danh sách mục lúc lưu để syncMembers gỡ ra. "la" không phải nhóm: bỏ.
    assert.deepEqual(got.groups, ["trade", id, "own9"]);
    assert.deepEqual([got.members[id], got.members.own9], [["rsi"], ["ma#4"]]);
    assert.deepEqual(readGroups({ groups: [id] }).members[id], ["rsi"]); // bản lưu chưa ghi nhóm này: lấy danh sách hiện tại
  } finally {
    delete globalThis.localStorage;
    delete globalThis.dispatchEvent;
    G.reload();
  }
});

test("Hộp ƒx: nút Thêm, Tắt của từng chỉ báo", () => {
  const ma = Indicators.get("ma");
  const volume = Indicators.get("volume");
  assert.deepEqual(pickerState(ma, []), { shown: 0, hidden: 0, canAdd: true, canOff: false }); // chưa có: chỉ Thêm
  // MA thêm mấy lần vẫn một dòng; Tắt gỡ hết, kể cả bản đang ẩn.
  assert.deepEqual(pickerState(ma, [{ hidden: false }, { hidden: true }, { hidden: false }]), { shown: 2, hidden: 1, canAdd: true, canOff: true });
  // Khối lượng (chỉ báo mặc định) luôn một bản: đang hiện thì chỉ Tắt (ẩn), đang ẩn thì chỉ Thêm (hiện lại).
  assert.deepEqual(pickerState(volume, [{ hidden: false }]), { shown: 1, hidden: 0, canAdd: false, canOff: true });
  assert.deepEqual(pickerState(volume, [{ hidden: true }]), { shown: 0, hidden: 1, canAdd: true, canOff: false });
  assert.equal(Indicators.defaults(ma, {}).period, 10); // MA mặc định 10 phiên (người dùng yêu cầu 24/12/2026)
});

test("Cột MACD: cột cao nhất giữ nguyên màu, cột càng thấp càng nhạt", () => {
  const [clear, blend] = TONES;
  const alphaOf = (part) => Number(toneColor("#00c853", "#fff59d", part, { kind: clear, faint: 96 }).match(/([\d.]+)\)$/)[1]);
  assert.equal(alphaOf(1), 1);
  close(alphaOf(0), 0.04, 1e-3);
  assert.ok(alphaOf(0.3) < alphaOf(0.6) && alphaOf(0.6) < 1);
  const rgb = (part) => toneColor("#000000", "#ffffff", part, { kind: blend, faint: 96 }).match(/\d+/g).slice(0, 3).map(Number);
  assert.deepEqual([rgb(1), rgb(0)], [[0, 0, 0], [255, 255, 255]]);
  assert.ok(rgb(0.5)[0] > 127); // cao nửa chừng thì đã nhạt quá nửa

  // Mặc định (người dùng chọn 28/12/2026): cột đặc, đổi gam sang màu nhạt cùng sắc, không trong suốt.
  const base = ITEMS.macd.tone;
  assert.equal(base.kind, blend);
  assert.deepEqual([base.pale, base.pale2], ["#b9f6ca", "#ffcdd2"]);
  assert.match(toneColor("#00c853", base.pale, 0.2, base), /^rgba\(\d+, \d+, \d+, 1\)$/); // cột đặc: độ trong suốt luôn 1
  const v = 2; // bản lưu kiểu tô từ 28/12/2026
  assert.equal(readTone(undefined, { faint: 10 }), null); // chỉ báo không tô theo độ cao
  assert.deepEqual(readTone(base, { v, kind: "lạ", faint: 300, pale: "đỏ", pale2: "#ABCDEF" }), { ...base, v, pale2: "#abcdef" });
  assert.deepEqual(readTone(base, { v, kind: clear, faint: 0 }), { ...base, v, kind: clear, faint: 0 });
  // Bản lưu cũ (chưa có v) ghi sẵn kiểu trong suốt, gam vàng cam: bỏ, lấy mặc định mới.
  assert.deepEqual(readTone(base, { kind: clear, faint: 96, pale: "#fff59d", pale2: "#ffcc80" }), { ...base, v });
});

test("Cột MACD: đỉnh của từng sóng (dãy cột liền nhau cùng dấu), sóng nhỏ cũng có cột đậm nhất của nó", () => {
  assert.deepEqual(wavePeaks([null, 1, 3, 2, -1, -4, -2, 0.5, null, 2, 1]), [null, 3, 3, 3, 4, 4, 4, 0.5, null, 2, 2]);
  assert.deepEqual(wavePeaks([0, 2, -1]), [2, 2, 1]); // 0 tính là cột dương, như màu cột
  assert.deepEqual(wavePeaks([]), []);
});

test("Các dự phóng cũ: đúng như đã tính lúc đó, không nhìn trước tương lai, nến mới không làm hình cũ dời chỗ", () => {
  const candles = fakeCandles(700);
  const run = (rows, memo, params = {}) => Indicators.compute("ichimoku-forecast", rows, params, { res: "D", timing: true, source: () => rows, past: memo });
  const at = (out, ref, i) => out.past.lines.find((l) => l.ref === ref && l.points[0].i === i);
  for (const ahead of [10, 26]) {
    const memo = new Map();
    const out = run(candles, memo, { ahead });
    assert.equal(run(candles, null, { ahead }).past, null); // đang ẩn thì không tính
    assert.equal(memo.size, Math.min(40, Math.floor((699 - ahead) / ahead) + 1));
    for (const k of [1, 2, 7, 13]) {
      const cut = 699 - k * ahead;
      const then = run(candles.slice(0, cut + 1), null, { ahead }); // cả dãy, dừng ở nến đó
      for (const { ref, points } of then.forecast.lines) {
        const line = at(out, ref, points[0].i);
        assert.equal(line.points.length, points.length);
        points.forEach((p, h) => close(line.points[h].price, p.price, 1e-6));
      }
      const [main] = then.pricePath.lines;
      const old = at(out, "pricePath", cut);
      close(old.points[old.points.length - 1].price, main.points[main.points.length - 1].price, 1e-6);
    }
    // Giá sau mốc đổi hẳn: dự phóng tính trước đó không được đổi theo.
    const cut = 699 - 3 * ahead;
    const wild = candles.map((c, i) => (i > cut ? { ...c, open: c.open * 3, high: c.high * 3, low: c.low * 3, close: c.close * 3 } : c));
    assert.deepEqual(at(run(wild, new Map(), { ahead }), "kijun", cut).points, at(out, "kijun", cut).points);

    // Thêm một nến: các mốc cũ đứng yên, chỉ khi đủ một tầm dự báo mới có thêm mốc.
    const more = [...candles, ...fakeCandles(701 + ahead, 11).slice(700).map((c, k) => ({ ...c, time: candles[699].time + (k + 1) * 86400 }))];
    const kept = [...memo.keys()];
    run(more.slice(0, 701), memo, { ahead });
    assert.deepEqual([...memo.keys()], kept);
    run(more.slice(0, 700 + ahead), memo, { ahead });
    assert.equal(Math.max(...memo.keys()), candles[699].time);
  }
});

test("Các dự phóng cũ: khung khác chỉ lấy nến đã đóng cửa; câu giải thích nêu ngày tính và độ lệch", () => {
  const HOUR = 3600;
  // Mỗi ngày 5 nến giờ 9, 10, 11, 13, 14; nến Ngày đặt lúc 0 giờ.
  const days = fakeCandles(140).map((c, i) => ({ ...c, time: (19700 + i) * 86400 }));
  const hours = days.flatMap((d) => [9, 10, 11, 13, 14].map((h) => ({ ...d, time: d.time + h * HOUR })));
  const lastDay = [];
  const source = (frame) => (frame === "D" ? new Proxy(days, { get: (o, k) => (k === "slice" ? (a, b) => { lastDay.push(o[b - 1].time); return o.slice(a, b); } : o[k]) }) : hours);
  const memo = new Map();
  const out = Indicators.compute("ichimoku-forecast", hours, {}, { res: "60", source, past: memo });
  assert.equal(lastDay.length, 3 * memo.size); // mỗi mốc hỏi nến Ngày ba lần: cho khung Ngày, Tuần, Tháng
  // Mốc 14 giờ thì ngày đó đã xong, mốc sớm hơn thì nến Ngày mới nhất được dùng là của hôm trước.
  [...memo.keys()].forEach((time, k) => {
    const day = time - (time % 86400);
    assert.equal(lastDay[3 * k], time - day === 14 * HOUR ? day : day - 86400);
  });
  const line = out.past.lines.find((l) => l.ref === "kijun");
  const { i, price } = line.points[3];
  const text = line.note(i - (hours.length - 1));
  assert.match(text, /Tính lúc .*\d{4}/);
  assert.match(text, /Thực tế là .*lệch .* ATR/);
  assert.equal(line.dot && line.dash, true);
  assert.ok(Number.isFinite(price));
  // Dự phóng cũ cũng nắn thẳng như dự phóng mới; mũi tên giá cũ vốn đã thẳng.
  assert.ok(out.past.lines.every((l) => l.straight === (l.ref !== "pricePath")));
});

test("Giao diện sáng: đường trắng, xám nhạt đổi sang màu chữ; màu quá sáng tối đi đủ nổi trên nền trắng, giữ sắc; giao diện tối giữ nguyên", () => {
  const rgb = (hex) => [1, 3, 5].map((k) => parseInt(hex.slice(k, k + 2), 16));
  const lum = (hex) => {
    const c = rgb(hex).map((v) => ((v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
  };
  const contrast = (hex) => 1.05 / (lum(hex) + 0.05); // so với nền trắng
  assert.equal(ink("#ffffff"), "#ffffff"); // không có Theme (Node, trang backtest): nền tối
  globalThis.Theme = { light: true };
  try {
    assert.equal(ink("#ffffff"), "#131722");
    assert.equal(ink("#d1d4dc"), "#131722");
    assert.equal(ink("#2962ff"), "#2962ff"); // đã đủ đậm: giữ nguyên
    assert.equal(ink("#ef5350"), "#ef5350");
    // Vàng MA 100, vàng DG65, vàng VPVR, xanh lá SuperTrend, vàng nhạt cột MACD: tối đi tới khi đủ 3:1, sắc giữ nguyên (thứ tự các kênh không đổi).
    for (const hex of ["#ffeb3b", "#ffd600", "#fdd835", "#1fd66b", "#fff59d", "#00c853"]) {
      const out = ink(hex);
      assert.ok(contrast(hex) < 3 && contrast(out) >= 3 && contrast(out) < 3.6, `${hex} → ${out}`);
      const [a, b] = [rgb(hex), rgb(out)];
      assert.ok([0, 1, 2].every((i) => [0, 1, 2].every((k) => a[i] <= a[k] || b[i] >= b[k])), `${hex} → ${out} đổi sắc`);
    }
    assert.equal(withAlpha("#ffffff", 0.5), "rgba(19, 23, 34, 0.5)");
    globalThis.Theme.light = false;
    assert.equal(ink("#ffffff"), "#ffffff");
    assert.equal(ink("#ffeb3b"), "#ffeb3b");
  } finally {
    delete globalThis.Theme;
  }
});

/* Kết quả /api/forecast/ai giả (dạng app/services/ai_forecast.py) cho phiên `at` của nến. */
function fakeAi(candles, at) {
  const close = candles[at].close;
  const path = Array.from({ length: 26 }, (_, k) => close + (k + 1) * 0.5);
  return {
    day: new Date(candles[at].time * 1000).toISOString().slice(0, 10), time: candles[at].time, close, atr: 2, digits: 2, trend: 1,
    path, band: path.map((v, k) => [v - Math.sqrt(k + 1), v + Math.sqrt(k + 1)]), sigma_k: 0.67, dropped: true,
    legs: [
      { act: "ngang giữ", way: 0, from: 0, to: 3, price: close, aim: "", why: [-2, -2, 0, 0, 1], text: "Nhịp 1: đi ngang 3 phiên ở cung OB 110–112, rồi quay đầu (điểm −3)." },
      { act: "quay đầu", way: 1, from: 3, to: 26, price: path[25], aim: "Kijun", why: [], text: "Nhịp 2: lên quay đầu về Kijun: 113 sau khoảng 26 phiên." },
    ],
  };
}

test("Dự đoán AI: đường tím bắt đầu ở phiên server dùng, dài đúng số nến dự phóng, dải ±0,67σ quanh đường; khung khác Ngày thì không có", () => {
  const def = Indicators.get("ichimoku-forecast");
  const candles = fakeCandles(300);
  const last = candles.length - 1;
  const data = fakeAi(candles, last - 1); // phiên hôm nay đang giao dịch: server tính tới phiên trước
  const compute = (params, res = "D", ai = () => data) => Indicators.compute("ichimoku-forecast", candles, { ...BACKTEST, ...params }, { res, ai });
  const out = compute({ ahead: 10 });
  const [line] = out.aiPath.lines;
  assert.deepEqual(line.points[0], { i: last - 1, price: data.close }); // nối liền giá đóng cửa của phiên đó
  assert.deepEqual(line.points.slice(1).map((x) => x.i), Array.from({ length: 10 }, (_, k) => last + k)); // phiên 1…10 sau phiên đó
  assert.deepEqual(line.points.slice(1).map((x) => x.price), data.path.slice(0, 10));
  assert.deepEqual([line.name, line.fit, line.arrow, line.dash], ["Dự đoán AI", true, undefined, undefined]); // đường liền như MA, không mũi tên
  assert.match(line.label, /^Dự đoán AI phiên 10 \(\+\d+(,\d)?%\)$/);
  // Rê chuột: câu của nhịp đang đi ở nến đó (số nến tính từ nến cuối; phiên server dùng lùi 1 nến)
  assert.match(line.note(1), /^Nhịp 1: đi ngang 3 phiên/);
  assert.match(line.note(5), /^Nhịp 2: lên quay đầu về Kijun/);
  assert.match(line.note(5), /lệch trung bình 4,82% giá, đoán giá đứng yên lệch 4,15%; đường chưa hơn đứng yên/);
  const [band] = out.aiBand.bands;
  assert.deepEqual(band.points[0], { i: last - 1, from: data.close, to: data.close });
  assert.deepEqual(band.points.slice(1).map(({ from, to }) => [from, to]), data.band.slice(0, 10));
  assert.equal(band.name, "Dải ±0,67σ quanh Dự đoán AI");
  assert.match(band.note, /^Như dải Bollinger quanh đường giữa: ±0,67 lần độ lệch chuẩn/);
  assert.match(band.note, /Đường giữa là giá dự đoán, không phải trung bình 20 phiên. Đo trên 120 mã: giá đóng cửa thật nằm trong dải 38\/100 lần ở phiên 10, tức khoảng 2\/3 số lần giá ra ngoài dải\.$/);
  // Server đổi bề rộng dải mà web chưa đo lại: tên theo server, không ghi số đo của bề rộng cũ
  const wide = compute({ ahead: 10 }, "D", () => ({ ...data, sigma_k: 2 })).aiBand.bands[0];
  assert.equal(wide.name, "Dải ±2σ quanh Dự đoán AI");
  assert.doesNotMatch(wide.note, /Đo trên 120 mã/);
  const row = def.legend(out).find((r) => r.label === "Dự đoán AI");
  assert.equal(row.value, data.path[9]);
  assert.match(row.text, /^phiên 10 \(\+[\d,]+%\), dải ±0,67σ [\d.,]+ – [\d.,]+$/);
  // Tầm 26: dài 26 phiên; tầm 15 chưa đo riêng thì nói rõ
  assert.equal(compute({ ahead: 26 }).aiPath.lines[0].points.length, 27);
  assert.match(compute({ ahead: 15 }).aiPath.lines[0].note(3), /Tầm này chưa đo riêng/);
  // Chưa tải xong, nến không có phiên đó (đổi mã, đổi loại giá), khung khác Ngày: không vẽ
  assert.equal(compute({}, "D", () => null).aiPath, null);
  assert.equal(compute({}, "D", () => ({ ...data, time: 1 })).aiPath, null);
  const weekly = compute({}, "W");
  assert.deepEqual([weekly.aiPath, weekly.aiBand], [null, null]);
  assert.deepEqual(def.legend(weekly)[0], { label: "Dự đoán AI", text: "chỉ có ở khung Ngày" });
});

test("Ichimoku dự phóng: bảng cài đặt chia mục chứa đủ mọi tham số và phần vẽ, mỗi thứ đúng một lần; mục số đo đủ cột", () => {
  const def = Indicators.get("ichimoku-forecast");
  const params = def.sections.flatMap((x) => x.params || []);
  const plots = def.sections.flatMap((x) => x.plots || []);
  assert.deepEqual([...params].sort(), def.params.map((x) => x.key).sort());
  assert.deepEqual([...plots].sort(), def.plots.map((x) => x.key).sort());
  assert.equal(def.sections[0].title, "Dự phóng giá");
  assert.deepEqual(def.sections[0].params, ["ahead"]);
  assert.deepEqual(def.sections[0].plots, ["aiPath", "aiBand", "trustArrow", "outlook", "past"]);
  const { head, rows, notes } = def.sections.find((x) => x.table).table();
  assert.equal(rows.length, 4);
  rows.forEach((r) => assert.equal(r.length, head.length));
  assert.ok(notes.length >= 3 && notes.every((n) => typeof n === "string" && n.length > 10));
  // Sai số, số mũi tên, độ phủ bỏ khỏi bảng ⚙ khi mũi tên và vùng vận động thôi vẽ (28/12/2026); phần tính bên trong vẫn dùng ±3%, 80%
  const p = Indicators.defaults(def, {});
  assert.deepEqual([p.tol, p.arrows, p.least, p.cover], [undefined, undefined, undefined, undefined]);
  assert.deepEqual(rows.map((r) => r[0]), ["5 phiên", "10 phiên", "20 phiên", "26 phiên"]); // số đo của đường AI
});

/* ---------- Chỉ báo thêm ngày 01/01/2027 ---------- */

const bars = (closes, spread = 0) => closes.map((close, i) => ({ time: 1700006400 + i * 86400, open: i ? closes[i - 1] : close, high: close + spread, low: close - spread, close, volume: 100 }));
const lastOf = (id, candles, params, ctx) => Object.fromEntries(Object.entries(Indicators.compute(id, candles, params, ctx)).map(([k, v]) => [k, v[v.length - 1]]));

test("Mọi chỉ báo: đường nào cũng dài bằng nến, ô thiếu là null, không NaN; kể cả ít nến, giá đứng yên, không có khối lượng", () => {
  const still = bars(new Array(300).fill(50)).map((c) => ({ ...c, volume: 0 }));
  for (const d of Indicators.list().filter((x) => x.id !== "ichimoku-forecast" && x.id !== "fibonacci" && x.id !== "vpvr")) {
    for (const candles of [fakeCandles(400), fakeCandles(30), fakeCandles(2), fakeCandles(1), [], still]) {
      const out = d.compute(candles, Indicators.defaults(d), { closes: () => candles.map((c) => c.close) });
      for (const plot of d.plots.filter((x) => x.type !== "cloud")) {
        const values = out[plot.key];
        assert.equal(values.length, candles.length, `${d.id}.${plot.key}`);
        assert.ok(values.every((v) => v === null || Number.isFinite(v)), `${d.id}.${plot.key} có số hỏng`);
        if (candles.length === 400) assert.ok(values.some((v) => v !== null), `${d.id}.${plot.key} trống`);
      }
    }
    for (const plot of d.plots) for (const key of [plot.colorBy, plot.upper, plot.lower]) if (key) assert.ok(key in d.compute(fakeCandles(60), Indicators.defaults(d), { closes: () => null }), `${d.id}: ${key}`);
  }
});

test("Chỉ báo thêm: thêm nến mới không đổi giá trị của nến cũ, trừ loại vẽ lại theo nến mới", () => {
  const REDRAW = ["reg-channel", "zigzag", "fractals"]; // đã ghi rõ trong câu giải thích của từng chỉ báo
  const all = fakeCandles(420);
  const names = Indicators.list().map((d) => d.id);
  for (const id of names.slice(names.indexOf("bachtuoc") + 1).filter((x) => !REDRAW.includes(x))) {
    const ctx = (n) => ({ closes: () => fakeCandles(n, 3).map((c) => c.close) });
    const [before, after] = [380, 420].map((n) => Indicators.compute(id, all.slice(0, n), {}, ctx(n)));
    for (const [key, values] of Object.entries(before)) assert.deepEqual(after[key].slice(0, 380), values, `${id}.${key}`);
  }
});

test("Ichimoku gốc: 9 – 26 – 52 – 26 – 26, năm đường và mây, không dao găm", () => {
  const def = Indicators.get("ichimoku-goc");
  const p = Indicators.defaults(def);
  assert.equal(def.name, "Ichimoku");
  assert.deepEqual(p, { tenkan: 9, kijun: 26, senkouB: 52, shift: 26, chikou: 26 });
  assert.deepEqual(def.plots.map((x) => x.key), ["tenkan", "kijun", "chikou", "senkouA", "senkouB", "cloud"]);
  const candles = fakeCandles(200);
  const out = def.compute(candles, p);
  close(out.kijun[150], midOf(candles, 150, 26));
  close(out.senkouB[150], midOf(candles, 150, 52));
  close(out.senkouA[150], (midOf(candles, 150, 9) + midOf(candles, 150, 26)) / 2);
  assert.ok(!("dg1" in out) && !("dg2" in out));
  assert.equal(Indicators.get("ichimoku").params.find((x) => x.key === "kijun").default, 17); // bản Trịnh Phát giữ nguyên
});

test("Trung bình thêm: số tính tay", () => {
  const c = bars([1, 2, 3, 4, 5]);
  // Giá tăng đều thì các đường bù trễ nằm đúng trên giá
  close(lastOf("lsma", c, { period: 3 }).ma, 5);
  close(lastOf("hull", bars([1, 2, 3, 4, 5, 6, 7, 8]), { period: 4 }).ma, 8); // WMA2 = 7⅔, WMA4 = 7 → 8⅓; phiên trước 7⅓; WMA 2 của hai số đó = 8
  const vw = bars([10, 20]); vw[1].volume = 300;
  close(lastOf("vwma", vw, { period: 2 }).ma, (10 * 100 + 20 * 300) / 400);
  close(lastOf("trima", c, { period: 3 }).ma, 4); // SMA 2 của SMA 2: (3,5 + 4,5) ÷ 2
  // KAMA: giá đi thẳng nên hệ số hiệu quả = 1, α = (2/3)²; bắt đầu ở phiên thứ 3 = 3
  const k3 = 3 + (4 / 9) * (4 - 3);
  close(lastOf("kama", c, { period: 2 }).ma, k3 + (4 / 9) * (5 - k3));
});

test("Kênh, dừng lỗ: số tính tay", () => {
  const c = bars([10, 11, 12, 13], 1);
  assert.deepEqual(lastOf("donchian", c, { period: 3 }), { upper: 14, lower: 10, middle: 12 });
  // VWAP kỳ Tháng cùng khối lượng = trung bình giá điển hình; dải = độ lệch chuẩn
  const v = lastOf("vwap", c, { anchor: "Năm", mult: 1 });
  close(v.vwap, 11.5);
  close(v.upper, 11.5 + Math.sqrt(1.25));
  // SAR: chấm đầu 9 (đáy phiên 1), EP 11; phiên 2: 9 + 0,02 × 2 = 9,04 nhưng không vượt đáy 9 → 9
  assert.equal(Indicators.compute("psar", c).up[1], 9);
  // Pivot của kỳ trước: cao 14, thấp 9, đóng 13 → P = 12
  const two = [...c, { ...c[3], time: c[3].time + 86400 * 40 }];
  const pivot = lastOf("pivots", two, { anchor: "Tháng" });
  assert.deepEqual([pivot.p, pivot.r1, pivot.s1, pivot.r2, pivot.s2], [12, 15, 10, 17, 7]);
  assert.deepEqual(lastOf("prev-period", two, { anchor: "Tháng" }), { high: 14, low: 9, close: 13 });
  // ZigZag 10%: 100 → 120 → 100 → 130, nối bốn điểm
  const zz = Indicators.compute("zigzag", bars([100, 110, 120, 110, 100, 115, 130]), { percent: 10 }).line;
  assert.deepEqual(zz, [100, null, 120, null, 100, null, 130]);
  assert.deepEqual(Indicators.compute("fractals", bars([1, 2, 5, 2, 1]), { period: 2 }).top, [null, null, 5, null, null]);
});

test("Dao động: số tính tay", () => {
  const c = bars([10, 11, 12, 13], 1); // biên độ 3 phiên cuối: 10–14, đóng 13
  close(lastOf("stochastic", c, { period: 3, smooth: 1, d: 1 }).k, 75);
  close(lastOf("williams-r", c, { period: 3 }).r, -25);
  close(lastOf("roc", c, { period: 2 }).roc, (100 * 2) / 11);
  close(lastOf("momentum", c, { period: 3 }).mom, 3);
  close(lastOf("cci", c, { period: 3 }).cci, 1 / (0.015 * (2 / 3)));
  close(lastOf("cmo", bars([10, 12, 11]), { period: 2 }).cmo, 100 / 3); // +2 −1 → 1 ÷ 3
  close(lastOf("rci", c, { period: 4 }).rci, 100);
  close(lastOf("rci", bars([4, 3, 2, 1]), { period: 4 }).rci, -100);
  close(lastOf("zscore", c, { period: 3 }).z, 1 / Math.sqrt(2 / 3));
  close(lastOf("disparity", c, { period: 3 }).bias, (100 * 1) / 12);
  // KDJ: phiên 3 RSV = (12 − 9) ÷ 4 = 75 → K 58⅓, D 52,78; J = 3K − 2D
  const kdj = lastOf("kdj", c.slice(0, 3), { period: 3, k: 3, d: 3 });
  close(kdj.kLine, 50 + 25 / 3);
  close(kdj.j, 3 * kdj.kLine - 2 * kdj.dLine);
  // ADX là RMA của DX trong chỉ báo DMI
  const candles = fakeCandles(200);
  close(lastOf("adx", candles, { period: 14 }).adx, TA.rma(Indicators.compute("dmi", candles, { period: 14 }).dx, 14)[199]);
});

test("Biến động, so với thị trường: số tính tay", () => {
  const c = bars([10, 11, 12, 13], 1); // True Range mỗi phiên = 2
  close(lastOf("atr", c, { period: 2 }).atr, 2);
  close(lastOf("atr-percent", c, { period: 2 }).atr, 200 / 13);
  close(lastOf("choppiness", c, { period: 3 }).chop, (100 * Math.log10(6 / 4)) / Math.log10(3));
  close(lastOf("vhf", c, { period: 3 }).vhf, 2 / 3); // (13 − 11) ÷ tổng ba lần đổi giá
  close(lastOf("r-squared", c, { period: 3 }).r, 1);
  close(lastOf("drawdown", c, { period: 3 }).dd, (100 * (13 - 14)) / 14);
  // Cổ phiếu luôn đổi gấp đôi chỉ số → Beta 2; đi y hệt chỉ số → sức mạnh tương đối 0
  const moves = [0.01, -0.02, 0.015, 0.03, -0.01, 0.005];
  const walk = (k) => moves.reduce((acc, m) => [...acc, acc[acc.length - 1] * (1 + k * m)], [100]);
  close(lastOf("beta", bars(walk(2)), { period: 5 }, { closes: () => walk(1) }).beta, 2);
  close(lastOf("rel-strength", bars(walk(1)), { period: 5 }, { closes: () => walk(1).map((v) => v * 7) }).rs, 0);
  assert.equal(lastOf("rel-strength", bars(walk(1)), { period: 5 }, { closes: () => null }).rs, null); // chưa tải xong
});

test("Dòng tiền: số tính tay", () => {
  const c = bars([10, 12, 11, 11, 13], 1);
  assert.deepEqual(Indicators.compute("obv", c, { ma: 1 }).obv, [0, 100, 0, 0, 100]);
  assert.deepEqual(Indicators.compute("net-volume", c).net, [0, 100, -100, 0, 100]);
  close(lastOf("updown-volume", c, { period: 4 }).ud, 2);
  close(lastOf("rel-volume", c.map((x, i) => ({ ...x, volume: i === 4 ? 300 : 100 })), { period: 3 }).rvol, 3); // so với ba phiên TRƯỚC đó
  // Đóng ở đỉnh phiên: A/D cộng đủ khối lượng, CMF = 1
  const top = c.map((x) => ({ ...x, high: x.close }));
  assert.equal(lastOf("acc-dist", top).ad, 500);
  close(lastOf("cmf", top, { period: 3 }).cmf, 1);
  // NVI chỉ đổi ở phiên khối lượng giảm, PVI ở phiên khối lượng tăng
  const v = bars([10, 11, 22]); [v[1].volume, v[2].volume] = [50, 80];
  close(lastOf("nvi", v, { ema: 1 }).nvi, 1100);
  close(lastOf("pvi", v, { ema: 1 }).pvi, 2000);
  // Weis: giảm hai phiên liền mới đổi sóng, khối lượng cộng lại từ đầu
  const w = Indicators.compute("weis-wave", bars([10, 11, 12, 11, 10, 9]), { turn: 2 });
  assert.deepEqual(w.wave, [100, 200, 300, 400, 100, 200]);
  assert.deepEqual(w.side, [1, 1, 1, 1, -1, -1]);
});
