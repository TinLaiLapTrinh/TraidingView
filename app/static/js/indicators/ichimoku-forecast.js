/* Ichimoku dự phóng: Ichimoku Trịnh Phát (ichimoku.js) + đường dự phóng và các điều kiện đi kèm
 * Dùng để: xem các đường Ichimoku có thể đi tới đâu và giá đang có chỗ đỡ, chỗ cản nào.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#phụ-lục-ichimoku-dự-phóng
 *
 *   Dự phóng (cách N, "nới đỉnh/đáy"): không đoán giá lên hay xuống, chỉ tính hai việc chắc chắn xảy ra:
 *     đỉnh/đáy cũ rơi dần khỏi cửa sổ n nến, và giá dao động nên lập đỉnh, đáy mới ở cả hai phía,
 *     cách giá một đoạn nửa chuẩn bề rộng 0,4·ATR·√h sau h nến. MID(n) = trung điểm hai mức kỳ vọng đó.
 *     Senkou B và dao găm cộng thêm một nửa phần do đà: giá đi tiếp theo độ dốc 20 nến, mỗi nến yếu đi còn 90%.
 *     Tenkan, Kijun vẽ đậm 10 nến đầu; đường khác đậm ở đoạn đáng tin theo backtest. Phần sau mảnh và mờ.
 *   Giá dự phóng: đi nửa quãng về Kijun trong đúng một chu kỳ Kijun rồi đi ngang, kèm khoảng chứa 80% kết quả thật.
 *     Đường này KHÔNG đoán đúng hướng hơn tung đồng xu (48% sau 26 phiên): đọc khoảng 80%, đừng đọc mình đường.
 *   Mây mỏng: chỗ mây dày dưới 1 ATR hoặc đổi màu trong các nến tới, ở khung đang xem và các khung lớn hơn.
 *   Khe mây:  giá vừa vượt mây, mây phía trước đổi màu ở chỗ mỏng → giá có thể hướng về chỗ đó.
 *   Dao găm:  DG dưới giá = hỗ trợ, trên giá = kháng cự.
 *   Vùng đỡ / vùng cản: từ 2 mốc trở lên (dao găm, Kijun, mép mây, đỉnh/đáy cũ) nằm sát nhau dưới / trên giá.
 *
 * Cùng công thức với ichimoku_forecast/mo_phong_backtest.py (bản có backtest). Bản này bỏ cách C (Ridge):
 * nó phải học trên nhiều mã cùng lúc nên không chạy được ở trình duyệt, và backtest cho thấy gần như không giúp thêm.
 * Mây mỏng, khe mây và trendline KHÔNG làm đổi đường dự phóng: backtest chưa thấy chúng đoán đúng hơn tung đồng xu.
 */

(function (I) {
  "use strict";

  const { TA } = I;
  const base = I.get("ichimoku");

  const SLOPE_N = 20; // độ dốc giá: hồi quy trên 20 nến
  const PHI = 0.9; // đà giá mỗi nến còn 90% nến trước
  const ATR_N = 14;
  const NEAR = 0.25; // khe cách giá dưới 0,25 ATR: coi như đã tới nơi, không còn hướng
  const SWING = 5; // đỉnh/đáy cũ: cao/thấp nhất trong 5 nến mỗi bên
  const MAX_ZONES = 2; // chỉ vẽ 2 vùng gần giá nhất ở mỗi phía
  const DAY = 86400;

  // Chọn trên nến ngày trước 2023 của 99 mã rồi kiểm từ 2023: ít sai hơn cách cũ ở mọi năm 2014-2026.
  const WIDE = 0.4; // sau h nến, đỉnh/đáy mới cách giá cỡ WIDE·ATR·√h
  const LEAN = { tenkan: 0, kijun: 0, senkouB: 0.5, dg1: 0.5, dg2: 0.5 }; // phần đà cộng thêm của từng đường
  const PULL = 0.5; // đường giá đi nửa quãng về Kijun, vì trong lúc đó Kijun cũng đi về phía giá
  const BOLD = 10; // Tenkan, Kijun vẽ đậm 10 nến đầu, dù TRUST bên dưới ngắn hơn

  // Đường MID(n) giữ được ≥ 75% số lần lệch dưới 1 ATR tới nến thứ mấy: [n, nến]. Đo trên tối đa 100 mã HOSE, HNX từ 2013.
  // Khung phút/giờ dùng số của khung Ngày.
  const TRUST = {
    D: [[1, 1], [9, 6], [17, 9], [26, 11], [65, 18], [129, 25]],
    W: [[1, 1], [9, 6], [17, 8], [26, 10], [65, 16], [129, 22]],
    M: [[1, 1], [9, 5], [17, 6], [26, 8], [65, 12], [129, 19]],
  };

  // Giá thật lệch khỏi giá dự phóng bao nhiêu ATR: [nến thứ, mức 10%, mức 90%], tức 80% số lần nằm giữa hai mức.
  // Cùng mẫu đo với TRUST. Lệch lên nhiều hơn lệch xuống vì mẫu là các mã còn niêm yết, giá dài hạn đã tăng.
  const PRICE_RANGE = {
    D: [[1, -0.77, 0.87], [2, -1.09, 1.27], [3, -1.34, 1.59], [5, -1.73, 2.13], [10, -2.48, 3.24], [15, -3.05, 4.22], [20, -3.49, 5.12], [26, -3.91, 6.07]],
    W: [[1, -0.69, 0.88], [2, -1, 1.33], [3, -1.22, 1.74], [5, -1.56, 2.47], [10, -2.13, 4.09], [15, -2.52, 5.66], [20, -2.86, 6.95], [26, -3.17, 8.36]],
    M: [[1, -0.74, 1.09], [2, -1.01, 1.74], [3, -1.18, 2.38], [5, -1.47, 3.51], [10, -1.91, 6.43], [15, -2.03, 8.69], [20, -2, 10.74], [26, -1.9, 12.05]],
  };
  const FIT = 5; // khoảng 80% chỉ được nới thang giá tối đa 5 ATR mỗi phía: khung Tháng rộng tới 13 ATR, nới hết thì nến bị ép dẹt

  /* ---------- Dự phóng ---------- */

  /* Số nến dự phóng đáng tin của đường chu kỳ n (nội suy từ TRUST). */
  function trusted(n, res) {
    const table = TRUST[res] || TRUST.D;
    const k = table.findIndex(([period]) => period >= n);
    if (k < 1) return k === 0 ? table[0][1] : table[table.length - 1][1];
    const [[n0, t0], [n1, t1]] = [table[k - 1], table[k]];
    return Math.round(t0 + ((t1 - t0) * (n - n0)) / (n1 - n0));
  }

  /* Giá n nến tới khi đà hiện tại yếu dần. */
  function trendPath(close, count) {
    const price = close[close.length - 1];
    if (close.length < SLOPE_N) return new Array(count).fill(price);
    const mid = (SLOPE_N - 1) / 2;
    let top = 0;
    let bottom = 0;
    for (let k = 0; k < SLOPE_N; k++) {
      top += (k - mid) * close[close.length - SLOPE_N + k];
      bottom += (k - mid) ** 2;
    }
    let step = top / bottom;
    let at = price;
    return Array.from({ length: count }, () => (at += step *= PHI));
  }

  /* MID(n) tại từng nến tương lai: nến cũ còn trong cửa sổ + phần đường giá đã đi qua. */
  function project(high, low, path, n) {
    const last = high.length - 1;
    return path.map((_, k) => {
      let hi = -Infinity;
      let lo = Infinity;
      for (let j = Math.max(0, k + 1 - n); j <= k; j++) {
        hi = Math.max(hi, path[j]);
        lo = Math.min(lo, path[j]);
      }
      for (let m = 0; m < n - k - 1; m++) {
        hi = Math.max(hi, high[last - m]);
        lo = Math.min(lo, low[last - m]);
      }
      return (hi + lo) / 2;
    });
  }

  /* Hàm sai số, xấp xỉ Abramowitz–Stegun 7.1.26 (lệch dưới 2 phần 10 triệu), x ≥ 0. JS không có sẵn. */
  function erf(x) {
    const t = 1 / (1 + 0.3275911 * x);
    return 1 - t * (0.254829592 + t * (-0.284496736 + t * (1.421413741 + t * (-1.453152027 + t * 1.061405429)))) * Math.exp(-x * x);
  }

  /* Trung bình của max(a, s·|Z|), Z chuẩn tắc: đỉnh cũ cách giá a, đỉnh mới cách giá một đoạn ngẫu nhiên cỡ s. */
  const expectedMax = (a, s) => a * erf(a / (s * Math.SQRT2)) + s * Math.sqrt(2 / Math.PI) * Math.exp(-((a / s) ** 2) / 2);

  /* MID(n) ở `count` nến tới khi giá dao động quanh mức hiện tại, không nghiêng về phía nào.
   * Hết n nến thì cửa sổ không còn nến cũ: giá trị khả dĩ nhất là chính giá hiện tại. */
  function projectWide(high, low, price, atr, n, count) {
    const last = high.length - 1;
    return Array.from({ length: count }, (_, k) => {
      if (n <= k + 1) return price;
      let up = 0;
      let down = 0;
      for (let m = 0; m < n - k - 1; m++) {
        up = Math.max(up, high[last - m] - price);
        down = Math.max(down, price - low[last - m]);
      }
      const s = WIDE * atr * Math.sqrt(k + 1);
      return price + (expectedMax(up, s) - expectedMax(down, s)) / 2;
    });
  }

  /* Đường giá về vùng cân bằng Kijun: đi đều trong `bars` nến (chu kỳ Kijun), rồi đi ngang. */
  function balancePath(price, kijun, bars, count) {
    const step = kijun === null ? 0 : PULL * (kijun - price);
    return Array.from({ length: count }, (_, k) => price + step * Math.min(1, (k + 1) / bars));
  }

  /* Khoảng chứa 80% kết quả quanh đường giá dự phóng: [{ from, to }] cho từng nến tới. */
  function priceRange(path, atr, res) {
    const table = [[0, 0, 0], ...(PRICE_RANGE[res] || PRICE_RANGE.D)];
    return path.map((price, k) => {
      const h = k + 1;
      const at = table.findIndex(([n]) => n >= h);
      const [[n0, lo0, hi0], [n1, lo1, hi1]] = [table[at - 1], table[at]];
      const part = (h - n0) / (n1 - n0);
      return {
        from: Math.max(0, price + atr * (lo0 + (lo1 - lo0) * part)),
        to: price + atr * (hi0 + (hi1 - hi0) * part),
      };
    });
  }

  const average = (a, b) => a.map((v, k) => (v + b[k]) / 2);

  /* { tenkan, kijun, dg1, dg2, price } → p.ahead giá trị tới; { senkouA, senkouB } → p.kumo giá trị; null nếu đường chưa đủ nến. */
  function forecast(s, p) {
    const last = s.close.length - 1;
    const price = s.close[last];
    const count = Math.max(p.ahead, p.kumo);
    const flat = new Array(count).fill(price);
    const trend = trendPath(s.close, count);
    const out = {};
    for (const [key, lean] of Object.entries(LEAN)) {
      const n = p[key];
      if (s.close.length < n) {
        out[key] = null;
        continue;
      }
      out[key] = projectWide(s.high, s.low, price, s.atr[last], n, count);
      if (!lean) continue;
      const [still, moving] = [flat, trend].map((path) => project(s.high, s.low, path, n));
      out[key] = out[key].map((v, k) => v + lean * (moving[k] - still[k]));
    }
    out.senkouA = out.tenkan && out.kijun ? average(out.tenkan, out.kijun) : null;
    out.price = balancePath(price, s.kijun[last], p.kijun, count);
    for (const key of Object.keys(out)) {
      if (out[key]) out[key] = out[key].slice(0, key === "senkouA" || key === "senkouB" ? p.kumo : p.ahead);
    }
    return out;
  }

  /* ---------- Khe mây ---------- */

  /* s: { close, senkouA, senkouB, atr }. Trả { k: số nến nữa tới khe, level, dir: 1 khe trên giá / −1 dưới giá };
   * null = không có khe; undefined = chưa đủ nến để xét.
   * Mây p.shift nến tới tính từ nến đã có nên không phải dự phóng. */
  function cloudGap(s, p) {
    const { close, senkouA: a, senkouB: b } = s;
    const last = close.length - 1;
    const H = p.shift;
    const atr = s.atr[last];
    if (H < 1) return null; // không dịch mây tới trước thì không có mây phía trước để xét
    if (last < 2 * H || a[last - 2 * H] === null || b[last - 2 * H] === null || !atr) return undefined;

    // "Vừa vượt mây": đang đóng cửa ngoài mây, và trong H nến qua từng nằm trong mây hoặc ở phía bên kia.
    const side = (j) => {
      const [x, y] = [a[j - H], b[j - H]];
      return close[j] > Math.max(x, y) ? 1 : close[j] < Math.min(x, y) ? -1 : 0;
    };
    const here = side(last);
    let crossed = false;
    for (let j = last - H; j < last && !crossed; j++) crossed = side(j) !== here;
    if (!here || !crossed) return null;

    const width = (k) => a[last - H + k] - b[last - H + k]; // bề dày có dấu của mây ở k nến tới
    let color = width(0);
    for (let k = 1; k <= H; k++) {
      if (width(k) * color < 0) {
        // Đổi màu bằng một bước nhảy thì không có chỗ mây mỏng.
        if (Math.min(Math.abs(width(k)), Math.abs(width(k - 1))) >= p.thin * atr) return null;
        const j = last - H + k;
        const level = (a[j] + b[j] + a[j - 1] + b[j - 1]) / 4;
        if (Math.abs(level - close[last]) < NEAR * atr) return null;
        return { k, level, dir: level > close[last] ? 1 : -1 };
      }
      color = width(k) || color;
    }
    return null;
  }

  /* Chỗ mây mỏng trong p.shift nến tới: khe đổi màu gần nhất, không có thì chỗ mỏng nhất.
   * Trả { k: số nến nữa, from, to: hai mép mây ở đó, twist: có đổi màu không }; null = không có hoặc chưa đủ nến.
   * Khác cloudGap: không đòi giá vừa vượt mây. */
  function thinCloud(s, p) {
    const { senkouA: a, senkouB: b } = s;
    const last = s.close.length - 1;
    const H = p.shift;
    const limit = p.thin * s.atr[last];
    if (H < 1 || last < H || a[last - H] === null || b[last - H] === null || !limit) return null;
    const width = (k) => a[last - H + k] - b[last - H + k];
    const thick = (k) => Math.abs(width(k));
    let spot = 1;
    for (let k = 2; k <= H; k++) if (thick(k) < thick(spot)) spot = k;
    let twist = false;
    let color = width(0);
    for (let k = 1; k <= H && !twist; k++) {
      if (width(k) * color < 0) {
        const near = thick(k) <= thick(k - 1) || k === 1 ? k : k - 1;
        if (thick(near) < limit) [spot, twist] = [near, true];
      }
      color = width(k) || color;
    }
    if (thick(spot) >= limit) return null;
    const edges = [a[last - H + spot], b[last - H + spot]];
    return { k: spot, from: Math.min(...edges), to: Math.max(...edges), twist };
  }

  /* ---------- Đa khung: gộp nến đang xem thành nến khung lớn hơn ---------- */

  const HOUR = (t) => Math.floor((t % DAY) / 3600);
  const FRAMES = {
    "1": { label: "1 phút" },
    "30": { label: "30 phút" },
    "5": { label: "5 phút", key: (t) => Math.floor(t / 300) },
    "15": { label: "15 phút", key: (t) => Math.floor(t / 900) },
    "60": { label: "1 giờ", key: (t) => Math.floor(t / 3600) + (HOUR(t) === 12 ? 1 : 0) }, // chỉ số có nến 12:45: tính vào 13 giờ
    "240": { label: "4 giờ", key: (t) => Math.floor(t / DAY) * 2 + (HOUR(t) < 12 ? 0 : 1) }, // sáng / chiều
    D: { label: "Ngày", key: (t) => Math.floor(t / DAY) },
    W: { label: "Tuần", key: (t) => TA.periodStart(t, "W") },
    M: { label: "Tháng", key: (t) => TA.periodStart(t, "M") },
  };
  // Khung Tuần không gộp lên Tháng: tuần vắt qua hai tháng nên nến tháng sẽ sai. Muốn xem cả ba thì mở khung Ngày.
  const LARGER = {
    "1": ["5", "15", "60"],
    "5": ["15", "60", "240"],
    "15": ["60", "240", "D"],
    "30": ["60", "240", "D"],
    "60": ["240", "D"],
    "240": ["D"],
    D: ["W", "M"],
  };

  function merge(candles, keyOf, most) {
    const out = []; // dựng từ nến mới về nến cũ, đủ `most` nến thì thôi
    let key;
    for (let i = candles.length - 1; i >= 0; i--) {
      const c = candles[i];
      const k = keyOf(c.time);
      if (k !== key) {
        if (out.length === most) break;
        out.push({ high: c.high, low: c.low, close: c.close });
        key = k;
      } else {
        const bar = out[out.length - 1];
        bar.high = Math.max(bar.high, c.high);
        bar.low = Math.min(bar.low, c.low);
      }
    }
    return out.reverse();
  }

  /* Các mảng mà khe mây cần, cho nến một khung. */
  function cloudOf(candles, p) {
    const high = candles.map((c) => c.high);
    const low = candles.map((c) => c.low);
    const tenkan = TA.midpoint(high, low, p.tenkan);
    const kijun = TA.midpoint(high, low, p.kijun);
    return {
      close: candles.map((c) => c.close),
      senkouA: tenkan.map((t, i) => (t === null || kijun[i] === null ? null : (t + kijun[i]) / 2)),
      senkouB: TA.midpoint(high, low, p.senkouB),
      atr: TA.rma(TA.trueRange(candles), ATR_N),
    };
  }

  /* Khe mây ở khung đang xem và các khung lớn hơn, kèm hướng được nhiều khung chọn nhất (hòa = 0);
   * thin: chỗ mây mỏng của từng khung. Khung chưa đủ nến thì không có tên trong danh sách. */
  function multiFrame(candles, res, s, gap, p) {
    const frames = [];
    const thin = [];
    const own = FRAMES[res] ? FRAMES[res].label : "Khung này";
    const addThin = (label, spot) => spot && thin.push({ label, ...spot });
    if (gap !== undefined) frames.push({ label: own, gap });
    addThin(own, thinCloud(s, p));
    const most = 2 * p.shift + Math.max(p.kijun, p.senkouB) + 150; // dư 150 nến cho ATR ổn định
    for (const key of LARGER[res] || []) {
      const larger = cloudOf(merge(candles, FRAMES[key].key, most), p);
      const found = cloudGap(larger, p);
      if (found !== undefined) frames.push({ label: FRAMES[key].label, gap: found });
      addThin(FRAMES[key].label, thinCloud(larger, p));
    }
    const sum = frames.reduce((acc, f) => acc + (f.gap ? f.gap.dir : 0), 0);
    return { frames, dir: Math.sign(sum), thin };
  }

  /* ---------- Đỉnh, đáy, trendline ---------- */

  /* Chỉ số các đỉnh (đáy) từ mới về cũ: cao (thấp) nhất trong SWING nến mỗi bên, dừng khi gặp nến `from`. */
  function swings(values, sign, from) {
    const out = [];
    for (let j = values.length - 1 - SWING; j >= Math.max(from, SWING); j--) {
      let ok = true;
      for (let k = 1; k <= SWING && ok; k++) {
        ok = sign * values[j] > sign * values[j - k] && sign * values[j] >= sign * values[j + k];
      }
      if (ok) out.push(j);
    }
    return out;
  }

  /* Hai trendline: nối 2 đỉnh và nối 2 đáy gần nhất.
   * way: 1 đỉnh và đáy đều cao dần, −1 đều thấp dần, 0 lẫn lộn. broke: 1 giá trên cả hai đường, −1 dưới cả hai. */
  function trendOf(s, tops, bottoms) {
    if (tops.length < 2 || bottoms.length < 2) return null;
    const last = s.close.length - 1;
    const line = (values, [j1, j0]) => ({ j0, p0: values[j0], p1: values[j1], slope: (values[j1] - values[j0]) / (j1 - j0) });
    const at = (l, i) => l.p0 + l.slope * (i - l.j0);
    const top = line(s.high, tops);
    const bottom = line(s.low, bottoms);
    const now = [at(top, last), at(bottom, last)];
    const price = s.close[last];
    const steps = [Math.sign(top.slope), Math.sign(bottom.slope)];
    return {
      way: steps[0] === steps[1] ? steps[0] : 0,
      broke: price > Math.max(...now) ? 1 : price < Math.min(...now) ? -1 : 0,
      lines: [top, bottom].map((l) => ({ from: l.j0, at: (i) => at(l, i) })),
    };
  }

  /* ---------- Vùng đỡ, vùng cản ---------- */

  /* Mốc giá có thể đỡ hoặc cản: dao găm, Kijun, hai mép mây đang nằm ở nến cuối, đỉnh/đáy cũ. */
  function levelsOf(s, p, tops, bottoms) {
    const last = s.close.length - 1;
    const out = [];
    const add = (name, price, i = last) => {
      if (price !== null && price !== undefined) out.push({ name, price, i });
    };
    add(`DG${p.dg1}`, s.dg1[last]);
    add(`DG${p.dg2}`, s.dg2[last]);
    add("Kijun", s.kijun[last]);
    add("mép mây", s.senkouA[last - p.shift]);
    add("mép mây", s.senkouB[last - p.shift]);
    for (const j of tops) add("đỉnh cũ", s.high[j], j);
    for (const j of bottoms) add("đáy cũ", s.low[j], j);
    return out;
  }

  /* Gom các mốc cách nhau không quá p.zone ATR, đi từ giá ra xa. Một mốc đứng lẻ chưa thành vùng. */
  function zonesOf(levels, price, dir, width) {
    const side = levels
      .filter((l) => (dir > 0 ? l.price > price : l.price <= price))
      .sort((x, y) => dir * (x.price - y.price));
    const out = [];
    for (let i = 0; i < side.length && out.length < MAX_ZONES; ) {
      let j = i + 1;
      while (j < side.length && Math.abs(side[j].price - side[i].price) <= width) j++;
      if (j - i > 1) {
        const group = side.slice(i, j);
        const edge = [group[0].price, group[group.length - 1].price];
        const count = new Map();
        for (const l of group) count.set(l.name, (count.get(l.name) || 0) + 1);
        out.push({
          dir,
          from: Math.min(...edge),
          to: Math.max(...edge),
          i: Math.min(...group.map((l) => l.i)),
          size: group.length,
          names: [...count].map(([name, c]) => (c > 1 ? `${c} ${name}` : name)).join(" + "),
        });
        i = j;
      } else {
        i++;
      }
    }
    return out;
  }

  /* ---------- Tính và dựng hình ---------- */

  /* Vai trò của dao găm so với giá hiện tại; đường sẽ cắt sang phía bên kia giá thì ghi cả hai. */
  function roles(now, later, price) {
    const [a, b] = [now, later].map((v) => (v <= price ? "hỗ trợ" : "kháng cự"));
    return a === b ? a : `${a} → ${b}`;
  }

  const arrow = (dir) => (dir > 0 ? "↑" : dir < 0 ? "↓" : "–");

  /* Câu giải thích khi rê chuột: đường dự phóng tính với giả định nào về giá... */
  const guessOf = (key) =>
    key === "senkouA"
      ? "Trung bình của Tenkan dự phóng và Kijun dự phóng."
      : "Tính với giả định giá dao động quanh mức hiện tại, biên nới dần theo biến động gần đây" +
        (LEAN[key] ? ", cộng một nửa đà 20 nến qua." : ".");

  /* ...và ở nến dự phóng thứ h còn đáng tin không. TRUST: ít nhất 75% số lần lệch dưới 1 ATR. */
  function trustNote(h, sure, atr, price) {
    if (h > sure) return `Chỉ để tham khảo: đường này chỉ đáng tin trong ${sure} nến đầu, càng xa sai số càng tăng nhanh.`;
    const size = atr.toLocaleString("vi-VN", { maximumFractionDigits: price >= 10000 ? 0 : 2 });
    return `Đoạn đáng tin: trong quá khứ, ít nhất 3 trên 4 lần lệch không quá ${size} (1 ATR).`;
  }

  function compute(candles, p, ctx) {
    const out = base.compute(candles, p, ctx);
    const n = candles.length;
    const last = n - 1;
    const res = ctx ? String(ctx.res) : "";
    const s = {
      ...out,
      high: candles.map((c) => c.high),
      low: candles.map((c) => c.low),
      close: candles.map((c) => c.close),
      atr: TA.rma(TA.trueRange(candles), ATR_N),
    };
    const price = s.close[last];
    const atr = s.atr[last];
    if (n < p.senkouB || !atr) return out; // mã mới niêm yết: chỉ vẽ phần Ichimoku

    /* Đường dự phóng: nối từ giá trị hiện tại; Senkou nối từ đầu mút đã biết (p.shift nến tới). */
    const ahead = forecast(s, p);
    const start = { senkouA: last + p.shift, senkouB: last + p.shift };
    const label = {
      tenkan: "Tenkan", kijun: "Kijun", senkouA: "Senkou A", senkouB: "Senkou B",
      dg1: `DG${p.dg1}`, dg2: `DG${p.dg2}`,
    };
    const lines = [];
    for (const key of Object.keys(label)) {
      const values = ahead[key];
      if (!values) continue;
      const i0 = start[key] ?? last;
      const role = key === "dg1" || key === "dg2" ? ` ${roles(out[key][last], values[values.length - 1], price)}` : "";
      const sure = key === "senkouA" ? Math.floor((trusted(p.tenkan, res) + trusted(p.kijun, res)) / 2) : trusted(p[key], res);
      lines.push({
        ref: key,
        points: [out[key][last], ...values].map((v, h) => ({ i: i0 + h, price: v })),
        label: label[key] + role,
        name: `${label[key]} dự phóng`,
        note: (ahead) => `${guessOf(key)} ${trustNote(ahead - (i0 - last), sure, atr, price)}`,
        bold: Math.min(key === "tenkan" || key === "kijun" ? BOLD : sure, values.length),
        dash: true,
        arrow: true,
        fit: true,
      });
    }
    out.forecast = { lines };

    const range = priceRange(ahead.price, atr, res);
    out.pricePath = {
      lines: [
        {
          points: [price, ...ahead.price].map((v, h) => ({ i: last + h, price: v })),
          label: "Giá dự phóng",
          note: `Giá đi nửa quãng về Kijun trong ${p.kijun} nến (bằng chu kỳ Kijun), rồi đi ngang. Trong quá khứ giá không về phía Kijun nhiều hơn đi ra xa, nên xem khoảng 80% quanh đường này.`,
          bold: trusted(1, res),
          dash: true,
          arrow: true,
          fit: true,
        },
      ],
    };
    out.priceRange = {
      bands: [
        {
          points: [{ from: price, to: price }, ...range].map((r, h) => ({ i: last + h, ...r })),
          fit: { from: price - FIT * atr, to: price + FIT * atr },
          name: "Khoảng giá dự phóng",
          note: "Trong quá khứ, 8 trên 10 lần giá thật nằm giữa hai mép của khoảng này.",
        },
      ],
    };

    /* Mây dự phóng: đặt p.kumo + 1 giá trị ở cuối mảng, vẽ lệch tới p.shift + p.kumo nến. */
    if (ahead.senkouA && ahead.senkouB && n > p.kumo) {
      for (const key of ["senkouA", "senkouB"]) {
        const row = new Array(n).fill(null);
        [out[key][last], ...ahead[key]].forEach((v, h) => (row[last - p.kumo + h] = v));
        out[`${key}Ahead`] = row;
      }
    }

    const gap = cloudGap(s, p);
    out.gap = gap
      ? {
          lines: [
            {
              points: [{ i: last, price }, { i: last + gap.k, price: gap.level }],
              label: `Khe mây ${arrow(gap.dir)}`,
              name: "Đường tới khe mây",
              note: `Giá vừa vượt mây, mây phía trước mỏng và đổi màu sau ${gap.k} nến. Đo trên quá khứ, giá đi về khe không nhiều hơn đi hướng ngược lại.`,
              dash: true,
              arrow: true,
              fit: true,
            },
          ],
        }
      : null;

    const multi = multiFrame(candles, res, s, gap, p);
    out.thinClouds = {
      zones: multi.thin.map((z) => ({
        i: last,
        until: last + p.ahead,
        from: z.from,
        to: z.to,
        label: `${z.twist ? "Khe mây" : "Mây mỏng"} ${z.label}`,
        note: `Khung ${z.label}: ${z.k} nến nữa mây ${z.twist ? "đổi màu" : "chỉ còn rất mỏng"} ở vùng giá này. Đo trên quá khứ, giá không tìm về đây nhiều hơn đi hướng ngược lại.`,
      })),
    };

    const old = Math.max(0, n - p.dg2); // đỉnh/đáy cũ: trong chiều dài dao găm dài hạn
    const tops = swings(s.high, 1, 0);
    const bottoms = swings(s.low, -1, 0);
    const recent = (list) => list.filter((j) => j >= old);
    const levels = levelsOf(s, p, recent(tops), recent(bottoms));
    const support = zonesOf(levels, price, -1, p.zone * atr);
    const resistance = zonesOf(levels, price, 1, p.zone * atr);
    out.zones = {
      zones: [...support, ...resistance].map((z) => ({
        i: z.i,
        until: last + p.ahead,
        from: z.from,
        to: z.to,
        alt: z.dir > 0,
        label: z.dir > 0 ? "Vùng cản" : "Vùng đỡ",
        detail: z.names,
        note: `Các mốc nằm sát nhau: ${z.names}.`,
      })),
    };

    const trend = trendOf(s, tops, bottoms);
    out.trendlines = trend
      ? {
          lines: trend.lines.map((l, k) => ({
            points: [l.from, last + p.ahead].map((i) => ({ i, price: l.at(i) })),
            name: k ? "Trendline đáy" : "Trendline đỉnh",
            note: `Nối hai ${k ? "đáy" : "đỉnh"} gần nhất rồi kéo dài.`,
          })),
        }
      : null;

    out.info = { price, atr, ahead, range, gap, support, resistance, trend, multi };
    return out;
  }

  function legend(out) {
    if (!out.info) return [];
    const { ahead, range, gap, support, resistance, trend, multi } = out.info;
    const rows = [];
    const round = (v) => (v >= 10000 ? Math.round(v) : v); // giá cổ phiếu tính bằng đồng: bỏ số lẻ
    const n = range.length;
    rows.push({ label: `Giá sau ${n} nến`, value: round(ahead.price[n - 1]) });
    rows.push({ label: "80% số lần trong", value: round(range[n - 1].from), to: round(range[n - 1].to) });
    rows.push(
      gap
        ? { label: "Khe mây", value: round(gap.level), text: `${arrow(gap.dir)} sau ${gap.k} nến` }
        : { label: "Khe mây", text: gap === null ? "không có" : "chưa đủ nến" }
    );
    if (multi.frames.length > 1 && multi.frames.some((f) => f.gap)) {
      const each = multi.frames.map((f) => `${f.label} ${arrow(f.gap ? f.gap.dir : 0)}`).join(", ");
      const votes = multi.frames.filter((f) => f.gap && f.gap.dir === multi.dir).length;
      rows.push({ label: "Đa khung", text: `${multi.dir ? `${arrow(multi.dir)} ${votes}/${multi.frames.length} khung` : "trái chiều"} (${each})` });
    }
    if (multi.thin.length) {
      const price = out.info.price;
      const each = multi.thin.map((z) => `${z.label} ${arrow((z.from + z.to) / 2 - price)}`).join(", ");
      rows.push({ label: "Mây mỏng", text: each });
    }
    for (const [label, list] of [["Vùng đỡ", support], ["Vùng cản", resistance]]) {
      if (!list.length) continue;
      const [from, to] = [round(list[0].from), round(list[0].to)];
      rows.push(from === to ? { label, value: from } : { label, value: from, to });
    }
    if (trend) {
      const way = trend.way > 0 ? "tăng" : trend.way < 0 ? "giảm" : "chưa rõ";
      const broke = trend.broke > 0 ? ", giá trên cả hai trendline" : trend.broke < 0 ? ", giá dưới cả hai trendline" : "";
      rows.push({ label: "Xu hướng", text: way + broke });
    }
    return rows;
  }

  I.register({
    id: "ichimoku-forecast",
    name: "Ichimoku dự phóng",
    short: "Ichimoku dự phóng",
    desc:
      "Ichimoku Trịnh Phát kèm đường dự phóng và giá dự phóng 26 nến tới, mây mỏng và khe mây (có xét đa khung), dao găm và vùng đỡ / vùng cản. " +
      "Để tham khảo, không phải tín hiệu mua bán.",
    keywords:
      "tenkan kijun senkou chikou kumo may khe may may mong dao gam can bang dg65 dg129 ho tro khang cu vung do vung can trendline xu huong du bao du doan gia tuong lai forecast",
    pane: "price",
    params: [
      ...base.params,
      { key: "ahead", short: "Dự phóng", label: "Dự phóng tới trước (nến)", type: "int", default: 26, min: 1, max: 26 },
      { key: "kumo", short: "Mây tới", label: "Mây dự phóng, nối sau phần mây đã biết (nến)", type: "int", default: 10, min: 1, max: 26 },
      { key: "thin", short: "Mây mỏng", label: "Mây mỏng khi dày dưới (ATR)", type: "number", default: 1, min: 0.1, max: 5, step: 0.1 },
      { key: "zone", short: "Vùng", label: "Vùng đỡ/cản: các mốc cách nhau tối đa (ATR)", type: "number", default: 0.5, min: 0.1, max: 3, step: 0.1 },
    ],
    plots: [
      ...base.plots,
      { key: "priceRange", label: "Khoảng giá dự phóng (80% số lần)", type: "draw", color: "#ffffff", reach: (p) => p.ahead },
      { key: "pricePath", label: "Giá dự phóng", type: "draw", weight: 4, color: "#ffffff", reach: (p) => p.ahead },
      { key: "forecast", label: "Đường Ichimoku dự phóng", type: "draw", weight: 3, reach: (p) => p.ahead },
      {
        key: "cloudAhead",
        label: "Mây dự phóng",
        type: "cloud",
        upper: "senkouAAhead",
        lower: "senkouBAhead",
        color: "#43a047",
        color2: "#f44336",
        alpha: 0.09,
        offset: (p) => p.shift + p.kumo,
      },
      { key: "thinClouds", label: "Mây mỏng đa khung", type: "draw", color: "#9ccc65", reach: (p) => p.ahead },
      { key: "gap", label: "Khe mây", type: "draw", weight: 2, color: "#ffb300" },
      { key: "zones", label: "Vùng đỡ / vùng cản", type: "draw", color: "#26a69a", color2: "#ef5350", reach: (p) => p.ahead },
      { key: "trendlines", label: "Trendline (2 đỉnh, 2 đáy)", type: "draw", weight: 2, color: "#78909c" },
    ],
    label: (p) => `Ichimoku dự phóng ${p.tenkan} ${p.kijun} ${p.senkouB} ${p.shift} ${p.chikou} · ${p.dg1} ${p.dg2}`,
    legend,
    compute,
  });
})(globalThis.Indicators);
