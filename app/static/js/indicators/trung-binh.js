/* Các đường trung bình khác, vẽ trên nến: DEMA, TEMA, Hull, KAMA, ALMA, VWMA, ZLEMA, LSMA, T3, McGinley, VIDYA, FRAMA, TRIMA,
 * cắt nhau, dải nhiều đường, Guppy. Thêm 01/01/2027 (người dùng yêu cầu thêm nhiều chỉ báo).
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#18-các-chỉ-báo-thêm-ngày-01012027
 */

(function (I) {
  "use strict";

  const { TA } = I;
  const int = (key, short, label, value, min = 1, max = 500) => ({ key, short, label, type: "int", default: value, min, max });
  const num = (key, short, label, value, min, max, step) => ({ key, short, label, type: "number", default: value, min, max, step });
  const length = (value, min = 1) => int("period", "n", "Số phiên (n)", value, min);
  const closes = (candles) => candles.map((c) => c.close);
  const TYPES = ["SMA", "EMA", "WMA", "RMA"];
  const average = (type, values, n) => TA[type.toLowerCase()](values, n);

  /* Đường chạy theo công thức "hôm trước + hệ số × (giá − hôm trước)", hệ số đổi từng phiên; seed: giá trị ở phiên đầu. */
  function adaptive(values, from, seed, alphaAt) {
    const out = new Array(values.length).fill(null);
    let prev = seed;
    for (let i = from; i < values.length; i++) {
      if (i > from) prev += alphaAt(i) * (values[i] - prev);
      out[i] = prev;
    }
    return out;
  }

  I.register({
    id: "dema",
    name: "Double EMA (DEMA)",
    short: "DEMA",
    desc: "đường trung bình mũ bớt trễ: 2 × EMA − EMA của EMA.",
    keywords: "double exponential moving average trung binh",
    pane: "price",
    params: [length(20)],
    plots: [{ key: "ma", label: "DEMA", color: "#26c6da" }],
    label: (p) => `DEMA ${p.period}`,
    compute(candles, p) {
      const a = TA.ema(closes(candles), p.period);
      return { ma: TA.zip((x, y) => 2 * x - y, a, TA.ema(a, p.period)) };
    },
  });

  I.register({
    id: "tema",
    name: "Triple EMA (TEMA)",
    short: "TEMA",
    desc: "đường trung bình mũ bám giá sát hơn DEMA.",
    keywords: "triple exponential moving average trung binh",
    pane: "price",
    params: [length(20)],
    plots: [{ key: "ma", label: "TEMA", color: "#ec407a" }],
    label: (p) => `TEMA ${p.period}`,
    compute(candles, p) {
      const a = TA.ema(closes(candles), p.period);
      const b = TA.ema(a, p.period);
      return { ma: TA.zip((x, y, z) => 3 * x - 3 * y + z, a, b, TA.ema(b, p.period)) };
    },
  });

  I.register({
    id: "hull",
    name: "Hull Moving Average (HMA)",
    short: "HMA",
    desc: "đường trung bình vừa mượt vừa ít trễ; xanh khi đi lên, đỏ khi đi xuống.",
    keywords: "hull hma moving average trung binh",
    pane: "price",
    params: [length(20, 2)],
    plots: [{ key: "ma", label: "HMA", color: "#26a69a", color2: "#ef5350", names: ["đi lên", "đi xuống"], colorBy: "rising", width: 2 }],
    label: (p) => `HMA ${p.period}`,
    compute(candles, p) {
      const c = closes(candles);
      const raw = TA.zip((x, y) => 2 * x - y, TA.wma(c, Math.max(1, Math.round(p.period / 2))), TA.wma(c, p.period));
      const ma = TA.wma(raw, Math.max(1, Math.round(Math.sqrt(p.period))));
      return { ma, rising: TA.zip((x, y) => (x >= y ? 1 : -1), ma, TA.ref(ma, 1)) };
    },
  });

  I.register({
    id: "kama",
    name: "Kaufman Adaptive MA (KAMA)",
    short: "KAMA",
    desc: "đường trung bình tự chỉnh: bám giá khi có xu hướng, gần như đứng yên khi giá đi ngang.",
    keywords: "kaufman adaptive moving average trung binh thich nghi",
    pane: "price",
    params: [length(10), int("fast", "Nhanh", "Số phiên nhanh", 2), int("slow", "Chậm", "Số phiên chậm", 30)],
    plots: [{ key: "ma", label: "KAMA", color: "#ffa726" }],
    label: (p) => `KAMA ${p.period} ${p.fast} ${p.slow}`,
    compute(candles, p) {
      const c = closes(candles);
      const n = p.period;
      const [fast, slow] = [2 / (p.fast + 1), 2 / (p.slow + 1)];
      const path = TA.sum(c.map((v, i) => (i ? Math.abs(v - c[i - 1]) : null)), n);
      return { ma: adaptive(c, n, c[n], (i) => ((path[i] ? Math.abs(c[i] - c[i - n]) / path[i] : 0) * (fast - slow) + slow) ** 2) };
    },
  });

  I.register({
    id: "alma",
    name: "Arnaud Legoux MA (ALMA)",
    short: "ALMA",
    desc: "đường trung bình trọng số hình chuông, lọc nhiễu mà ít trễ.",
    keywords: "arnaud legoux moving average trung binh",
    pane: "price",
    params: [length(9), num("offset", "Lệch", "Vị trí đỉnh chuông (0–1)", 0.85, 0, 1, 0.01), num("sigma", "Sigma", "Độ nhọn của chuông", 6, 0.1, 100, 0.1)],
    plots: [{ key: "ma", label: "ALMA", color: "#ab47bc" }],
    label: (p) => `ALMA ${p.period} ${p.offset} ${p.sigma}`,
    compute(candles, p) {
      const [m, s] = [p.offset * (p.period - 1), p.period / p.sigma];
      const weights = Array.from({ length: p.period }, (_, k) => Math.exp(-((k - m) ** 2) / (2 * s * s)));
      const total = weights.reduce((a, b) => a + b, 0);
      return { ma: TA.window(closes(candles), p.period, (w) => w.reduce((acc, v, k) => acc + v * weights[k], 0) / total) };
    },
  });

  I.register({
    id: "vwma",
    name: "Volume Weighted MA (VWMA)",
    short: "VWMA",
    desc: "đường trung bình tính theo khối lượng: phiên giao dịch nhiều thì nặng hơn.",
    keywords: "volume weighted moving average trung binh khoi luong",
    pane: "price",
    params: [length(20)],
    plots: [{ key: "ma", label: "VWMA", color: "#2962ff" }],
    label: (p) => `VWMA ${p.period}`,
    compute(candles, p) {
      const volume = candles.map((c) => c.volume || 0);
      return { ma: TA.zip((a, v) => (v ? a / v : null), TA.sum(candles.map((c, i) => c.close * volume[i]), p.period), TA.sum(volume, p.period)) };
    },
  });

  I.register({
    id: "zlema",
    name: "Zero Lag EMA (ZLEMA)",
    short: "ZLEMA",
    desc: "đường trung bình mũ đã bù phần trễ.",
    keywords: "zero lag exponential moving average trung binh",
    pane: "price",
    params: [length(20)],
    plots: [{ key: "ma", label: "ZLEMA", color: "#66bb6a" }],
    label: (p) => `ZLEMA ${p.period}`,
    compute(candles, p) {
      const c = closes(candles);
      return { ma: TA.ema(TA.zip((x, old) => 2 * x - old, c, TA.ref(c, Math.floor((p.period - 1) / 2))), p.period) };
    },
  });

  I.register({
    id: "lsma",
    name: "Least Squares MA (LSMA)",
    short: "LSMA",
    desc: "điểm cuối của đường hồi quy n phiên, cho biết xu hướng đang chỉ tới đâu.",
    keywords: "least squares linear regression moving average hoi quy trung binh",
    pane: "price",
    params: [length(25, 2)],
    plots: [{ key: "ma", label: "LSMA", color: "#ff7043" }],
    label: (p) => `LSMA ${p.period}`,
    compute: (candles, p) => ({ ma: TA.window(closes(candles), p.period, (w) => TA.fit(w).end) }),
  });

  I.register({
    id: "trima",
    name: "Triangular MA (TRIMA)",
    short: "TRIMA",
    desc: "đường trung bình rất mượt, nặng ở giữa chu kỳ.",
    keywords: "triangular moving average tam giac trung binh",
    pane: "price",
    params: [length(20)],
    plots: [{ key: "ma", label: "TRIMA", color: "#8d6e63" }],
    label: (p) => `TRIMA ${p.period}`,
    compute: (candles, p) => ({ ma: TA.sma(TA.sma(closes(candles), Math.ceil(p.period / 2)), Math.floor(p.period / 2) + 1) }),
  });

  I.register({
    id: "tillson",
    name: "Tillson T3",
    short: "T3",
    desc: "đường trung bình làm mượt sáu lần nhưng vẫn bám giá.",
    keywords: "tillson t3 moving average trung binh",
    pane: "price",
    params: [length(5), num("factor", "Hệ số", "Hệ số khối lượng (0–1)", 0.7, 0, 1, 0.05)],
    plots: [{ key: "ma", label: "T3", color: "#7e57c2" }],
    label: (p) => `T3 ${p.period} ${p.factor}`,
    compute(candles, p) {
      const e = [closes(candles)];
      for (let k = 0; k < 6; k++) e.push(TA.ema(e[k], p.period));
      const b = p.factor;
      const [c1, c2, c3, c4] = [-(b ** 3), 3 * b ** 2 + 3 * b ** 3, -6 * b ** 2 - 3 * b - 3 * b ** 3, 1 + 3 * b + b ** 3 + 3 * b ** 2];
      return { ma: TA.zip((e3, e4, e5, e6) => c1 * e6 + c2 * e5 + c3 * e4 + c4 * e3, ...e.slice(3)) };
    },
  });

  I.register({
    id: "mcginley",
    name: "McGinley Dynamic",
    short: "McGinley",
    desc: "đường trung bình tự đổi tốc độ theo giá, ít bị giá nhảy cắt qua.",
    keywords: "mcginley dynamic moving average trung binh",
    pane: "price",
    params: [length(14)],
    plots: [{ key: "ma", label: "McGinley", color: "#29b6f6" }],
    label: (p) => `McGinley ${p.period}`,
    compute(candles, p) {
      const c = closes(candles);
      const out = new Array(c.length).fill(null);
      const from = p.period - 1;
      let prev = TA.sma(c, p.period)[from];
      for (let i = from; i < c.length; i++) {
        if (i > from) prev += (c[i] - prev) / (p.period * (c[i] / prev) ** 4);
        out[i] = prev;
      }
      return { ma: out };
    },
  });

  I.register({
    id: "vidya",
    name: "Variable Index Dynamic Average (VIDYA)",
    short: "VIDYA",
    desc: "đường trung bình đi nhanh khi động lượng mạnh, đi chậm khi động lượng yếu.",
    keywords: "chande variable index dynamic average vidya trung binh",
    pane: "price",
    params: [length(14), int("cmo", "CMO", "Số phiên đo động lượng", 9)],
    plots: [{ key: "ma", label: "VIDYA", color: "#d4e157" }],
    label: (p) => `VIDYA ${p.period} ${p.cmo}`,
    compute(candles, p) {
      const c = closes(candles);
      const move = c.map((v, i) => (i ? v - c[i - 1] : null));
      const [net, all] = [TA.sum(move, p.cmo), TA.sum(move.map((v) => v && Math.abs(v)), p.cmo)];
      return { ma: adaptive(c, p.cmo, c[p.cmo], (i) => (2 / (p.period + 1)) * (all[i] ? Math.abs(net[i]) / all[i] : 0)) };
    },
  });

  I.register({
    id: "frama",
    name: "Fractal Adaptive MA (FRAMA)",
    short: "FRAMA",
    desc: "đường trung bình tự chỉnh theo độ gấp khúc của giá (Ehlers).",
    keywords: "fractal adaptive moving average ehlers trung binh",
    pane: "price",
    params: [length(16, 4)],
    plots: [{ key: "ma", label: "FRAMA", color: "#ffca28" }],
    label: (p) => `FRAMA ${p.period}`,
    compute(candles, p) {
      const half = Math.floor(p.period / 2);
      const n = 2 * half; // công thức cần chia đôi cửa sổ: số lẻ thì bớt một phiên
      const c = closes(candles);
      const range = (k) => TA.zip((h, l) => (h - l) / k, TA.highest(candles.map((x) => x.high), k), TA.lowest(candles.map((x) => x.low), k));
      const [near, whole] = [range(half), range(n)];
      return {
        ma: adaptive(c, n - 1, c[n - 1], (i) => {
          const [n1, n2, n3] = [near[i], near[i - half], whole[i]];
          const dimension = n1 > 0 && n2 > 0 && n3 > 0 ? (Math.log(n1 + n2) - Math.log(n3)) / Math.LN2 : 1;
          return Math.min(1, Math.max(0.01, Math.exp(-4.6 * (dimension - 1))));
        }),
      };
    },
  });

  I.register({
    id: "ma-cross",
    name: "MA Cross",
    short: "MA Cross",
    desc: "hai đường trung bình nhanh, chậm; chấm xanh là cắt lên, chấm đỏ là cắt xuống.",
    keywords: "moving average cross golden death giao cat vang tu than trung binh",
    pane: "price",
    params: [
      { key: "type", short: "Loại", label: "Loại đường trung bình", type: "select", default: "SMA", options: TYPES },
      int("fast", "Nhanh", "Đường nhanh – số phiên", 20), int("slow", "Chậm", "Đường chậm – số phiên", 50),
    ],
    plots: [
      { key: "fast", label: (p) => `${p.type} ${p.fast}`, color: "#26c6da" },
      { key: "slow", label: (p) => `${p.type} ${p.slow}`, color: "#ffa726" },
      { key: "up", label: "Cắt lên", color: "#00c853", dots: true },
      { key: "down", label: "Cắt xuống", color: "#ff1744", dots: true },
    ],
    label: (p) => `MA Cross ${p.fast} ${p.slow}`,
    compute(candles, p) {
      const c = closes(candles);
      const [fast, slow] = [average(p.type, c, p.fast), average(p.type, c, p.slow)];
      const gap = TA.zip((a, b) => a - b, fast, slow);
      const before = TA.ref(gap, 1);
      return {
        fast, slow,
        up: TA.zip((g, b, v) => (g > 0 && b <= 0 ? v : null), gap, before, slow),
        down: TA.zip((g, b, v) => (g < 0 && b >= 0 ? v : null), gap, before, slow),
      };
    },
  });

  const RIBBON = [[20, "#26c6da"], [50, "#66bb6a"], [100, "#ffa726"], [200, "#ef5350"]];
  I.register({
    id: "ma-ribbon",
    name: "MA Ribbon",
    short: "MA Ribbon",
    desc: "bốn đường trung bình 20, 50, 100, 200; xếp đều từ ngắn tới dài là xu hướng rõ.",
    keywords: "moving average ribbon dai trung binh 20 50 100 200",
    pane: "price",
    params: [
      { key: "type", short: "Loại", label: "Loại đường trung bình", type: "select", default: "SMA", options: TYPES },
      ...RIBBON.map(([n], k) => int(`n${k + 1}`, `n${k + 1}`, `Đường ${k + 1} – số phiên`, n, 1, 1000)),
    ],
    plots: RIBBON.map(([, color], k) => ({ key: `n${k + 1}`, label: (p) => `${p.type} ${p[`n${k + 1}`]}`, color })),
    label: (p) => `MA Ribbon ${p.n1} ${p.n2} ${p.n3} ${p.n4}`,
    compute: (candles, p) => Object.fromEntries(RIBBON.map((_, k) => [`n${k + 1}`, average(p.type, closes(candles), p[`n${k + 1}`])])),
  });

  const GUPPY = [3, 5, 8, 10, 12, 15, 30, 35, 40, 45, 50, 60]; // sáu đường đầu: người mua bán ngắn hạn; sáu đường sau: nhà đầu tư
  I.register({
    id: "gmma",
    name: "Guppy Multiple MA (GMMA)",
    short: "GMMA",
    desc: "hai chùm đường trung bình: chùm xanh là ngắn hạn, chùm đỏ là dài hạn; hai chùm tách xa là xu hướng mạnh.",
    keywords: "guppy multiple moving average gmma chum trung binh",
    pane: "price",
    params: [],
    plots: GUPPY.map((n, k) => ({ key: `e${n}`, label: `EMA ${n}`, color: k < 6 ? "#26c6da" : "#ef5350" })),
    label: () => "GMMA",
    compute: (candles) => Object.fromEntries(GUPPY.map((n) => [`e${n}`, TA.ema(closes(candles), n)])),
  });
})(globalThis.Indicators);
