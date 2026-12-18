/* Ichimoku dự phóng: Ichimoku Trịnh Phát (ichimoku.js) + đường dự phóng và các điều kiện đi kèm
 * Dùng để: xem các đường Ichimoku có thể đi tới đâu và giá đang có chỗ đỡ, chỗ cản nào.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#phụ-lục-ichimoku-dự-phóng
 *
 *   Dự phóng: giả định đường giá tương lai rồi tính lại MID(n) trên nến cũ nối với đường giá đó.
 *     flat  = giá đứng yên ở giá đóng cửa cuối (đường vẫn đổi vì đỉnh/đáy cũ rơi khỏi cửa sổ n nến)
 *     trend = giá đi tiếp theo độ dốc 20 nến, mỗi nến yếu đi còn 90%
 *     both  = trung bình hai cách trên
 *     Đoạn đậm = đoạn đáng tin theo backtest, đoạn mờ = chỉ để tham khảo.
 *   Giá dự phóng: chính là đường giá `trend` ở trên, kèm khoảng chứa 80% kết quả thật đã đo được.
 *     Đường này KHÔNG đoán giỏi hơn giá đứng yên (đúng hướng 51% sau 26 phiên): đọc khoảng 80%, đừng đọc mình đường.
 *   Khe mây:  giá vừa vượt mây, mây phía trước đổi màu ở chỗ mỏng → giá có thể hướng về chỗ đó.
 *   Dao găm:  DG dưới giá = hỗ trợ, trên giá = kháng cự.
 *   Vùng đỡ / vùng cản: từ 2 mốc trở lên (dao găm, Kijun, mép mây, đỉnh/đáy cũ) nằm sát nhau dưới / trên giá.
 *
 * Cùng công thức với ichimoku_forecast/mo_phong_backtest.py (bản có backtest). Bản này bỏ cách C (Ridge):
 * nó phải học trên nhiều mã cùng lúc nên không chạy được ở trình duyệt, và backtest cho thấy gần như không giúp thêm.
 * Khe mây và trendline KHÔNG làm đổi đường dự phóng: backtest chưa thấy chúng đoán đúng hơn tung đồng xu.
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

  // Cách dự phóng ít sai nhất của từng đường theo backtest.
  const METHOD = { tenkan: "flat", kijun: "both", senkouB: "both", dg1: "trend", dg2: "trend" };

  // Đường MID(n) giữ được ≥ 75% số lần lệch dưới 1 ATR tới nến thứ mấy: [n, nến]. Đo trên tối đa 96 mã HOSE, HNX.
  // Khung phút/giờ dùng số của khung Ngày.
  const TRUST = {
    D: [[1, 1], [9, 6], [17, 8], [26, 10], [65, 16], [129, 23]],
    W: [[1, 1], [9, 6], [17, 8], [26, 9], [65, 15], [129, 21]],
    M: [[1, 1], [9, 5], [17, 7], [26, 9], [65, 13], [129, 20]],
  };

  // Giá thật lệch khỏi giá dự phóng bao nhiêu ATR: [nến thứ, mức 10%, mức 90%], tức 80% số lần nằm giữa hai mức.
  // Cùng mẫu đo với TRUST. Lệch lên nhiều hơn lệch xuống vì mẫu là các mã còn niêm yết, giá dài hạn đã tăng.
  const PRICE_RANGE = {
    D: [[1, -0.81, 0.86], [2, -1.2, 1.26], [3, -1.5, 1.59], [5, -1.95, 2.15], [10, -2.85, 3.26], [15, -3.44, 4.12], [20, -3.93, 4.91], [26, -4.35, 5.79]],
    W: [[1, -0.78, 0.84], [2, -1.14, 1.28], [3, -1.43, 1.67], [5, -1.91, 2.3], [10, -2.73, 3.7], [15, -3.19, 4.91], [20, -3.5, 6.01], [26, -3.85, 7.41]],
    M: [[1, -0.91, 1], [2, -1.31, 1.53], [3, -1.57, 2.03], [5, -2.15, 3.05], [10, -3.17, 5.91], [15, -3.74, 8.51], [20, -3.92, 10.84], [26, -3.92, 12.7]],
  };
  const FIT = 5; // khoảng 80% chỉ được nới thang giá tối đa 5 ATR mỗi phía: khung Tháng rộng tới 13 ATR, nới hết thì nến bị ép dẹt

  /* ---------- Dự phóng ---------- */

  /* Số nến dự phóng đáng tin của đường chu kỳ n (nội suy từ TRUST), vẽ đậm; phần sau vẽ mờ. */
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

  /* { tenkan, kijun, senkouA, senkouB, dg1, dg2, price } → p.ahead giá trị tới; null nếu đường chưa đủ nến. */
  function forecast(s, p) {
    const price = s.close[s.close.length - 1];
    const flat = new Array(p.ahead).fill(price);
    const trend = trendPath(s.close, p.ahead);
    const out = {};
    for (const [key, method] of Object.entries(METHOD)) {
      const n = p[key];
      if (s.close.length < n) out[key] = null;
      else if (method === "both") out[key] = average(project(s.high, s.low, flat, n), project(s.high, s.low, trend, n));
      else out[key] = project(s.high, s.low, method === "flat" ? flat : trend, n);
    }
    out.senkouA = out.tenkan && out.kijun ? average(out.tenkan, out.kijun) : null;
    out.price = trend;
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

  /* Khe mây ở khung đang xem và các khung lớn hơn, kèm hướng được nhiều khung chọn nhất (hòa = 0).
   * Khung chưa đủ nến thì không có tên trong danh sách. */
  function multiFrame(candles, res, gap, p) {
    const frames = [];
    if (gap !== undefined) frames.push({ label: FRAMES[res] ? FRAMES[res].label : "Khung này", gap });
    const most = 2 * p.shift + Math.max(p.kijun, p.senkouB) + 150; // dư 150 nến cho ATR ổn định
    for (const key of LARGER[res] || []) {
      const found = cloudGap(cloudOf(merge(candles, FRAMES[key].key, most), p), p);
      if (found !== undefined) frames.push({ label: FRAMES[key].label, gap: found });
    }
    const sum = frames.reduce((acc, f) => acc + (f.gap ? f.gap.dir : 0), 0);
    return { frames, dir: Math.sign(sum) };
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
      lines.push({
        ref: key,
        points: [out[key][last], ...values].map((v, h) => ({ i: i0 + h, price: v })),
        label: label[key] + role,
        bold: key === "senkouA" ? Math.round((trusted(p.tenkan, res) + trusted(p.kijun, res)) / 2) : trusted(p[key], res),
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
        },
      ],
    };

    /* Mây dự phóng: đặt p.ahead + 1 giá trị ở cuối mảng, vẽ lệch tới p.shift + p.ahead nến. */
    if (ahead.senkouA && ahead.senkouB && n > p.ahead) {
      for (const key of ["senkouA", "senkouB"]) {
        const row = new Array(n).fill(null);
        [out[key][last], ...ahead[key]].forEach((v, h) => (row[last - p.ahead + h] = v));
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
              dash: true,
              arrow: true,
              fit: true,
            },
          ],
        }
      : null;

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
      })),
    };

    const trend = trendOf(s, tops, bottoms);
    out.trendlines = trend
      ? { lines: trend.lines.map((l) => ({ points: [l.from, last + p.ahead].map((i) => ({ i, price: l.at(i) })) })) }
      : null;

    out.info = { price, atr, ahead, range, gap, support, resistance, trend, multi: multiFrame(candles, res, gap, p) };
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
      "Ichimoku Trịnh Phát kèm đường dự phóng và giá dự phóng 26 nến tới, khe mây (có xét đa khung), dao găm và vùng đỡ / vùng cản. " +
      "Để tham khảo, không phải tín hiệu mua bán.",
    keywords:
      "tenkan kijun senkou chikou kumo may khe may dao gam dg65 dg129 ho tro khang cu vung do vung can trendline xu huong du bao du doan gia tuong lai forecast",
    pane: "price",
    params: [
      ...base.params,
      { key: "ahead", short: "Dự phóng", label: "Dự phóng tới trước (nến)", type: "int", default: 26, min: 1, max: 26 },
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
        offset: (p) => p.shift + p.ahead,
      },
      { key: "gap", label: "Khe mây", type: "draw", weight: 2, color: "#ffb300" },
      { key: "zones", label: "Vùng đỡ / vùng cản", type: "draw", color: "#26a69a", color2: "#ef5350", reach: (p) => p.ahead },
      { key: "trendlines", label: "Trendline (2 đỉnh, 2 đáy)", type: "draw", weight: 2, color: "#78909c" },
    ],
    label: (p) => `Ichimoku dự phóng ${p.tenkan} ${p.kijun} ${p.senkouB} ${p.shift} ${p.chikou} · ${p.dg1} ${p.dg2}`,
    legend,
    compute,
  });
})(globalThis.Indicators);
