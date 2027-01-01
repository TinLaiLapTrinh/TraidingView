/* Các chỉ báo dao động, động lượng ở khung riêng: Stochastic, StochRSI, KDJ, Williams %R, CCI, ROC, AO, ADX, TRIX, TSI, WaveTrend, QQE...
 * Thêm 01/01/2027. Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#18-các-chỉ-báo-thêm-ngày-01012027
 * Chia cho 0 (giá đứng yên cả cửa sổ) thì lấy mức giữa của thang đo, để chuỗi làm mượt phía sau không bị đứt.
 */

(function (I) {
  "use strict";

  const { TA } = I;
  const int = (key, short, label, value, min = 1, max = 500) => ({ key, short, label, type: "int", default: value, min, max });
  const num = (key, short, label, value, min, max, step) => ({ key, short, label, type: "number", default: value, min, max, step });
  const length = (value, min = 1) => int("period", "n", "Số phiên (n)", value, min);
  const signalParam = (value) => int("signal", "Signal", "Signal – số phiên", value);
  const of = (candles, key) => candles.map((c) => c[key]);
  const closes = (candles) => of(candles, "close");
  const mid = (candles) => candles.map((c) => (c.high + c.low) / 2);
  const typical = (candles) => candles.map((c) => (c.high + c.low + c.close) / 3);
  const blank = (n) => new Array(n).fill(null);
  const diff = (values, k = 1) => TA.zip((a, b) => a - b, values, TA.ref(values, k));
  const roc = (values, k) => TA.zip((a, b) => (b ? (100 * (a - b)) / b : null), values, TA.ref(values, k));
  const minus = (a, b) => TA.zip((x, y) => x - y, a, b);
  const abs = (values) => values.map((v) => v && Math.abs(v));
  const rising = (values) => TA.zip((d) => (d >= 0 ? 1 : -1), diff(values));
  const maxOf = (values, n) => TA.window(values, n, (w) => Math.max(...w));
  const minOf = (values, n) => TA.window(values, n, (w) => Math.min(...w));
  /* 100 × phần lên ÷ (phần lên + phần xuống). */
  const share = (up, down) => TA.zip((u, d) => (u + d ? (100 * u) / (u + d) : 50), up, down);
  const raw = (candles, n) => TA.percentIn(closes(candles), TA.lowest(of(candles, "low"), n), TA.highest(of(candles, "high"), n));

  const [BLUE, ORANGE, GREEN, RED, PURPLE] = ["#2962ff", "#ff6d00", "#26a69a", "#ef5350", "#ab47bc"];
  const line = (key, label, color = BLUE) => ({ key, label, color });
  const signal = line("signal", "Signal", ORANGE);
  const columns = (key, label) => ({ key, label, type: "histogram", color: GREEN, color2: RED });
  const risingColumns = (key, label) => ({ ...columns(key, label), names: ["cao hơn phiên trước", "thấp hơn phiên trước"], colorBy: "rising" });

  I.register({
    id: "stochastic",
    name: "Stochastic",
    short: "Stoch",
    desc: "giá đóng cửa nằm ở đâu trong biên độ n phiên; trên 80 là quá mua, dưới 20 là quá bán.",
    keywords: "stochastic oscillator %k %d qua mua qua ban",
    pane: "own",
    precision: 1,
    params: [length(14), int("smooth", "K", "Làm mượt %K – số phiên", 3), int("d", "D", "Đường %D – số phiên", 3)],
    plots: [line("k", "%K"), line("d", "%D", ORANGE)],
    levels: [80, 20],
    label: (p) => `Stoch ${p.period} ${p.smooth} ${p.d}`,
    compute(candles, p) {
      const k = TA.sma(raw(candles, p.period), p.smooth);
      return { k, d: TA.sma(k, p.d) };
    },
  });

  I.register({
    id: "stoch-rsi",
    name: "Stochastic RSI",
    short: "StochRSI",
    desc: "Stochastic tính trên RSI, nhạy hơn RSI; trên 80 là quá mua, dưới 20 là quá bán.",
    keywords: "stochastic rsi stochrsi qua mua qua ban",
    pane: "own",
    precision: 1,
    params: [int("rsi", "RSI", "RSI – số phiên", 14, 2), length(14), int("smooth", "K", "Làm mượt %K – số phiên", 3), int("d", "D", "Đường %D – số phiên", 3)],
    plots: [line("k", "%K"), line("d", "%D", ORANGE)],
    levels: [80, 20],
    label: (p) => `StochRSI ${p.rsi} ${p.period} ${p.smooth} ${p.d}`,
    compute(candles, p) {
      const rsi = TA.rsi(closes(candles), p.rsi);
      const k = TA.sma(TA.percentIn(rsi, minOf(rsi, p.period), maxOf(rsi, p.period)), p.smooth);
      return { k, d: TA.sma(k, p.d) };
    },
  });

  I.register({
    id: "kdj",
    name: "KDJ",
    short: "KDJ",
    desc: "Stochastic kiểu châu Á có thêm đường J nhạy hơn; J trên 100 hoặc dưới 0 là quá đà.",
    keywords: "kdj stochastic qua mua qua ban",
    pane: "own",
    precision: 1,
    params: [length(9), int("k", "K", "K – số phiên làm mượt", 3), int("d", "D", "D – số phiên làm mượt", 3)],
    plots: [line("kLine", "K"), line("dLine", "D", ORANGE), line("j", "J", PURPLE)],
    levels: [80, 20],
    label: (p) => `KDJ ${p.period} ${p.k} ${p.d}`,
    compute(candles, p) {
      // K, D bắt đầu từ 50 theo quy ước của KDJ, không lấy SMA.
      const smooth = (values, n) => {
        let prev = 50;
        return values.map((v) => (v === null ? null : (prev += (v - prev) / n)));
      };
      const kLine = smooth(raw(candles, p.period), p.k);
      const dLine = smooth(kLine, p.d);
      return { kLine, dLine, j: TA.zip((k, d) => 3 * k - 2 * d, kLine, dLine) };
    },
  });

  I.register({
    id: "williams-r",
    name: "Williams %R",
    short: "%R",
    desc: "giá cách đỉnh n phiên bao xa; trên −20 là quá mua, dưới −80 là quá bán.",
    keywords: "williams percent r %r qua mua qua ban",
    pane: "own",
    precision: 1,
    params: [length(14)],
    plots: [line("r", "%R", PURPLE)],
    levels: [-20, -80],
    label: (p) => `%R ${p.period}`,
    compute: (candles, p) => ({ r: raw(candles, p.period).map((v) => (v === null ? null : v - 100)) }),
  });

  I.register({
    id: "cci",
    name: "Commodity Channel Index (CCI)",
    short: "CCI",
    desc: "giá lệch khỏi mức trung bình bao nhiêu; trên 100 là mạnh bất thường, dưới −100 là yếu bất thường.",
    keywords: "commodity channel index cci",
    pane: "own",
    precision: 1,
    params: [length(20, 2)],
    plots: [line("cci", "CCI")],
    levels: [100, 0, -100],
    label: (p) => `CCI ${p.period}`,
    compute: (candles, p) => ({
      cci: TA.window(typical(candles), p.period, (w) => {
        const mean = w.reduce((a, b) => a + b, 0) / w.length;
        const spread = w.reduce((a, b) => a + Math.abs(b - mean), 0) / w.length;
        return spread ? (w[w.length - 1] - mean) / (0.015 * spread) : 0;
      }),
    }),
  });

  I.register({
    id: "roc",
    name: "Rate of Change (ROC)",
    short: "ROC",
    desc: "giá đổi bao nhiêu phần trăm so với n phiên trước.",
    keywords: "rate of change roc phan tram thay doi dong luong",
    pane: "own",
    params: [length(9)],
    plots: [line("roc", "ROC")],
    levels: [0],
    label: (p) => `ROC ${p.period}`,
    compute: (candles, p) => ({ roc: roc(closes(candles), p.period) }),
  });

  I.register({
    id: "momentum",
    name: "Momentum",
    short: "MOM",
    desc: "giá hôm nay trừ giá n phiên trước; trên 0 là đang đi lên.",
    keywords: "momentum mom dong luong",
    pane: "own",
    params: [length(10)],
    plots: [line("mom", "Momentum")],
    levels: [0],
    label: (p) => `MOM ${p.period}`,
    compute: (candles, p) => ({ mom: diff(closes(candles), p.period) }),
  });

  const awesome = (candles, p) => minus(TA.sma(mid(candles), p.fast), TA.sma(mid(candles), p.slow));
  I.register({
    id: "awesome",
    name: "Awesome Oscillator (AO)",
    short: "AO",
    desc: "động lượng ngắn hạn so với dài hạn; cột vượt lên 0 là phe mua thắng thế.",
    keywords: "awesome oscillator ao williams dong luong",
    pane: "own",
    params: [int("fast", "Nhanh", "Nhanh – số phiên", 5), int("slow", "Chậm", "Chậm – số phiên", 34)],
    plots: [risingColumns("ao", "AO")],
    label: (p) => `AO ${p.fast} ${p.slow}`,
    compute(candles, p) {
      const ao = awesome(candles, p);
      return { ao, rising: rising(ao) };
    },
  });

  I.register({
    id: "accelerator",
    name: "Accelerator Oscillator (AC)",
    short: "AC",
    desc: "động lượng đang tăng tốc hay giảm tốc, thường đổi màu trước AO.",
    keywords: "accelerator oscillator ac williams gia toc",
    pane: "own",
    params: [int("fast", "Nhanh", "Nhanh – số phiên", 5), int("slow", "Chậm", "Chậm – số phiên", 34), int("smooth", "Mượt", "Trung bình AO – số phiên", 5)],
    plots: [risingColumns("ac", "AC")],
    label: (p) => `AC ${p.fast} ${p.slow} ${p.smooth}`,
    compute(candles, p) {
      const ao = awesome(candles, p);
      const ac = minus(ao, TA.sma(ao, p.smooth));
      return { ac, rising: rising(ac) };
    },
  });

  I.register({
    id: "ultimate",
    name: "Ultimate Oscillator",
    short: "UO",
    desc: "sức mua gộp ba chu kỳ ngắn, vừa, dài; trên 70 là quá mua, dưới 30 là quá bán.",
    keywords: "ultimate oscillator uo williams qua mua qua ban",
    pane: "own",
    precision: 1,
    params: [int("n1", "Ngắn", "Ngắn – số phiên", 7), int("n2", "Vừa", "Vừa – số phiên", 14), int("n3", "Dài", "Dài – số phiên", 28)],
    plots: [line("uo", "UO", RED)],
    levels: [70, 30],
    label: (p) => `UO ${p.n1} ${p.n2} ${p.n3}`,
    compute(candles, p) {
      const buying = candles.map((c, i) => (i ? c.close - Math.min(c.low, candles[i - 1].close) : null));
      const range = TA.trueRange(candles);
      const part = (n) => TA.zip((a, b) => (b ? a / b : 0.5), TA.sum(buying, n), TA.sum(range, n));
      return { uo: TA.zip((a, b, c) => (100 * (4 * a + 2 * b + c)) / 7, part(p.n1), part(p.n2), part(p.n3)) };
    },
  });

  I.register({
    id: "adx",
    name: "ADX",
    short: "ADX",
    desc: "độ mạnh của xu hướng, không nói hướng; trên 25 là có xu hướng rõ, dưới 20 là đi ngang.",
    keywords: "average directional index adx di xu huong manh",
    pane: "own",
    precision: 1,
    params: [length(14)],
    plots: [{ ...line("adx", "ADX", "#ffa726"), width: 2 }, { ...line("diPlus", "DI+", GREEN), visible: false }, { ...line("diMinus", "DI−", RED), visible: false }],
    levels: [25],
    label: (p) => `ADX ${p.period}`,
    compute(candles, p) {
      const { diPlus, diMinus, dx } = I.compute("dmi", candles, { period: p.period });
      return { adx: TA.rma(dx, p.period), diPlus, diMinus };
    },
  });

  I.register({
    id: "aroon-osc",
    name: "Aroon Oscillator",
    short: "Aroon Osc",
    desc: "Aroon Up trừ Aroon Down; trên 0 là đỉnh mới gần hơn đáy mới.",
    keywords: "aroon oscillator xu huong",
    pane: "own",
    precision: 0,
    params: [length(14)],
    plots: [line("osc", "Aroon Osc", ORANGE)],
    levels: [0],
    label: (p) => `Aroon Osc ${p.period}`,
    compute(candles, p) {
      const { up, down } = I.compute("aroon", candles, p);
      return { osc: minus(up, down) };
    },
  });

  I.register({
    id: "trix",
    name: "TRIX",
    short: "TRIX",
    desc: "nhịp đổi của giá đã làm mượt ba lần; cắt lên 0 hoặc cắt lên Signal là tín hiệu tăng.",
    keywords: "trix triple exponential dong luong",
    pane: "own",
    precision: 3,
    params: [length(15), signalParam(9)],
    plots: [line("trix", "TRIX"), signal],
    levels: [0],
    label: (p) => `TRIX ${p.period} ${p.signal}`,
    compute(candles, p) {
      const trix = roc(TA.ema(TA.ema(TA.ema(closes(candles), p.period), p.period), p.period), 1);
      return { trix, signal: TA.ema(trix, p.signal) };
    },
  });

  I.register({
    id: "tsi",
    name: "True Strength Index (TSI)",
    short: "TSI",
    desc: "động lượng làm mượt hai lần; cắt lên Signal là tín hiệu tăng.",
    keywords: "true strength index tsi smi ergodic dong luong",
    pane: "own",
    precision: 1,
    params: [int("long", "Dài", "Làm mượt dài – số phiên", 25), int("short", "Ngắn", "Làm mượt ngắn – số phiên", 13), signalParam(13)],
    plots: [line("tsi", "TSI"), signal],
    levels: [0],
    label: (p) => `TSI ${p.long} ${p.short} ${p.signal}`,
    compute(candles, p) {
      const move = diff(closes(candles));
      const smooth = (values) => TA.ema(TA.ema(values, p.long), p.short);
      const tsi = TA.zip((a, b) => (b ? (100 * a) / b : 0), smooth(move), smooth(abs(move)));
      return { tsi, signal: TA.ema(tsi, p.signal) };
    },
  });

  I.register({
    id: "smi",
    name: "Stochastic Momentum Index (SMI)",
    short: "SMI",
    desc: "giá đóng cửa so với điểm giữa biên độ; trên 40 là quá mua, dưới −40 là quá bán.",
    keywords: "stochastic momentum index smi blau",
    pane: "own",
    precision: 1,
    params: [length(10), int("smooth", "Mượt", "Làm mượt – số phiên", 3), signalParam(3)],
    plots: [line("smi", "SMI"), signal],
    levels: [40, 0, -40],
    label: (p) => `SMI ${p.period} ${p.smooth} ${p.signal}`,
    compute(candles, p) {
      const [high, low] = [TA.highest(of(candles, "high"), p.period), TA.lowest(of(candles, "low"), p.period)];
      const smooth = (values) => TA.ema(TA.ema(values, p.smooth), p.smooth);
      const away = TA.zip((c, h, l) => c - (h + l) / 2, closes(candles), high, low);
      const smi = TA.zip((a, b) => (b ? (200 * a) / b : 0), smooth(away), smooth(minus(high, low)));
      return { smi, signal: TA.ema(smi, p.signal) };
    },
  });

  I.register({
    id: "ppo",
    name: "Percentage Price Oscillator (PPO)",
    short: "PPO",
    desc: "MACD tính theo phần trăm, so được giữa các mã giá khác nhau.",
    keywords: "percentage price oscillator ppo macd phan tram",
    pane: "own",
    params: [int("fast", "Nhanh", "EMA nhanh – số phiên", 12), int("slow", "Chậm", "EMA chậm – số phiên", 26), signalParam(9)],
    plots: [columns("hist", "Histogram"), line("ppo", "PPO"), signal],
    label: (p) => `PPO ${p.fast} ${p.slow} ${p.signal}`,
    compute(candles, p) {
      const c = closes(candles);
      const ppo = TA.zip((a, b) => (b ? (100 * (a - b)) / b : null), TA.ema(c, p.fast), TA.ema(c, p.slow));
      const sig = TA.ema(ppo, p.signal);
      return { ppo, signal: sig, hist: minus(ppo, sig) };
    },
  });

  I.register({
    id: "pmo",
    name: "Price Momentum Oscillator (PMO)",
    short: "PMO",
    desc: "nhịp đổi hằng phiên làm mượt hai lần; cắt lên Signal là tín hiệu tăng.",
    keywords: "price momentum oscillator pmo decisionpoint dong luong",
    pane: "own",
    params: [int("first", "Lần 1", "Làm mượt lần 1 – số phiên", 35, 3), int("second", "Lần 2", "Làm mượt lần 2 – số phiên", 20, 3), signalParam(10)],
    plots: [line("pmo", "PMO"), signal],
    levels: [0],
    label: (p) => `PMO ${p.first} ${p.second} ${p.signal}`,
    compute(candles, p) {
      // PMO làm mượt với α = 2 ÷ n, bằng EMA n − 1 phiên.
      const pmo = TA.ema(TA.ema(roc(closes(candles), 1).map((v) => v && v * 10), p.first - 1), p.second - 1);
      return { pmo, signal: TA.ema(pmo, p.signal) };
    },
  });

  I.register({
    id: "dpo",
    name: "Detrended Price Oscillator (DPO)",
    short: "DPO",
    desc: "bỏ xu hướng dài ra khỏi giá để thấy chu kỳ ngắn.",
    keywords: "detrended price oscillator dpo chu ky",
    pane: "own",
    params: [length(21)],
    plots: [line("dpo", "DPO")],
    levels: [0],
    label: (p) => `DPO ${p.period}`,
    compute(candles, p) {
      const c = closes(candles);
      return { dpo: minus(c, TA.ref(TA.sma(c, p.period), Math.floor(p.period / 2) + 1)) };
    },
  });

  I.register({
    id: "kst",
    name: "Know Sure Thing (KST)",
    short: "KST",
    desc: "gộp bốn nhịp đổi của giá thành một đường; cắt lên Signal là tín hiệu tăng.",
    keywords: "know sure thing kst pring dong luong",
    pane: "own",
    precision: 1,
    params: [signalParam(9)],
    plots: [line("kst", "KST", GREEN), { ...signal, color: RED }],
    levels: [0],
    label: (p) => `KST ${p.signal}`,
    compute(candles, p) {
      const c = closes(candles);
      const part = (n, smooth) => TA.sma(roc(c, n), smooth);
      const kst = TA.zip((a, b, d, e) => a + 2 * b + 3 * d + 4 * e, part(10, 10), part(15, 10), part(20, 10), part(30, 15));
      return { kst, signal: TA.sma(kst, p.signal) };
    },
  });

  I.register({
    id: "coppock",
    name: "Coppock Curve",
    short: "Coppock",
    desc: "tìm đáy lớn, hay dùng ở khung Tháng: đường quay lên từ dưới 0 là tín hiệu mua dài hạn.",
    keywords: "coppock curve day dai han",
    pane: "own",
    params: [length(10), int("long", "Dài", "ROC dài – số phiên", 14), int("short", "Ngắn", "ROC ngắn – số phiên", 11)],
    plots: [line("coppock", "Coppock")],
    levels: [0],
    label: (p) => `Coppock ${p.period} ${p.long} ${p.short}`,
    compute(candles, p) {
      const c = closes(candles);
      return { coppock: TA.wma(TA.zip((a, b) => a + b, roc(c, p.long), roc(c, p.short)), p.period) };
    },
  });

  I.register({
    id: "cmo",
    name: "Chande Momentum Oscillator (CMO)",
    short: "CMO",
    desc: "phần tăng trừ phần giảm trong n phiên; trên 50 là quá mua, dưới −50 là quá bán.",
    keywords: "chande momentum oscillator cmo qua mua qua ban",
    pane: "own",
    precision: 1,
    params: [length(9)],
    plots: [line("cmo", "CMO")],
    levels: [50, 0, -50],
    label: (p) => `CMO ${p.period}`,
    compute(candles, p) {
      const move = diff(closes(candles));
      return { cmo: TA.zip((a, b) => (b ? (100 * a) / b : 0), TA.sum(move, p.period), TA.sum(abs(move), p.period)) };
    },
  });

  I.register({
    id: "fisher",
    name: "Fisher Transform",
    short: "Fisher",
    desc: "làm rõ điểm đảo chiều; đường chính cắt Trigger ở vùng xa 0 là giá dễ quay đầu.",
    keywords: "fisher transform ehlers dao chieu",
    pane: "own",
    params: [length(9)],
    plots: [line("fisher", "Fisher"), line("trigger", "Trigger", ORANGE)],
    levels: [1.5, 0, -1.5],
    label: (p) => `Fisher ${p.period}`,
    compute(candles, p) {
      const m = mid(candles);
      let [x, f] = [0, 0];
      const fisher = TA.percentIn(m, TA.lowest(m, p.period), TA.highest(m, p.period)).map((v) => {
        if (v === null) return null;
        x = Math.max(-0.999, Math.min(0.999, 0.66 * (v / 100 - 0.5) + 0.67 * x));
        return (f = 0.5 * Math.log((1 + x) / (1 - x)) + 0.5 * f);
      });
      return { fisher, trigger: TA.ref(fisher, 1) };
    },
  });

  I.register({
    id: "connors-rsi",
    name: "Connors RSI",
    short: "CRSI",
    desc: "RSI rất ngắn gộp chuỗi phiên tăng giảm; trên 90 là quá mua, dưới 10 là quá bán.",
    keywords: "connors rsi crsi ngan han qua mua qua ban",
    pane: "own",
    precision: 1,
    params: [int("rsi", "RSI", "RSI – số phiên", 3, 2), int("streak", "Chuỗi", "RSI của chuỗi tăng giảm – số phiên", 2, 2), int("rank", "Hạng", "Xếp hạng mức đổi – số phiên", 100)],
    plots: [line("crsi", "CRSI")],
    levels: [90, 10],
    label: (p) => `CRSI ${p.rsi} ${p.streak} ${p.rank}`,
    compute(candles, p) {
      const c = closes(candles);
      let run = 0; // số phiên tăng (dương) hoặc giảm (âm) liên tiếp
      const streak = c.map((v, i) => {
        const d = i ? Math.sign(v - c[i - 1]) : 0;
        return (run = d === 0 ? 0 : Math.sign(run) === d ? run + d : d);
      });
      const rank = TA.window(roc(c, 1), p.rank + 1, (w) => (100 * w.slice(0, -1).filter((v) => v < w[p.rank]).length) / p.rank);
      return { crsi: TA.zip((a, b, d) => (a + b + d) / 3, TA.rsi(c, p.rsi), TA.rsi(streak, p.streak), rank) };
    },
  });

  I.register({
    id: "laguerre-rsi",
    name: "Laguerre RSI",
    short: "LRSI",
    desc: "RSI lọc nhiễu, phản ứng nhanh; rời vùng dưới 20 đi lên là tín hiệu mua, rời vùng trên 80 đi xuống là bán.",
    keywords: "laguerre rsi ehlers qua mua qua ban",
    pane: "own",
    precision: 1,
    params: [num("gamma", "γ", "Độ mượt (0–1)", 0.7, 0, 0.99, 0.01)],
    plots: [line("lrsi", "Laguerre RSI", PURPLE)],
    levels: [80, 20],
    label: (p) => `LRSI ${p.gamma}`,
    compute(candles, p) {
      let l = null;
      const g = p.gamma;
      return {
        lrsi: closes(candles).map((v) => {
          if (!l) l = [v, v, v, v];
          const l0 = (1 - g) * v + g * l[0];
          const l1 = -g * l0 + l[0] + g * l[1];
          const l2 = -g * l1 + l[1] + g * l[2];
          l = [l0, l1, l2, -g * l2 + l[2] + g * l[3]];
          const gaps = [l[0] - l[1], l[1] - l[2], l[2] - l[3]];
          const all = gaps.reduce((a, b) => a + Math.abs(b), 0);
          return all ? (100 * gaps.reduce((a, b) => a + Math.max(0, b), 0)) / all : 50;
        }),
      };
    },
  });

  I.register({
    id: "rmi",
    name: "Relative Momentum Index (RMI)",
    short: "RMI",
    desc: "RSI so với giá nhiều phiên trước thay vì hôm qua; ở lâu trên 70 là xu hướng tăng mạnh.",
    keywords: "relative momentum index rmi rsi",
    pane: "own",
    precision: 1,
    params: [length(14), int("lag", "Lùi", "So với giá mấy phiên trước", 5)],
    plots: [line("rmi", "RMI", PURPLE)],
    levels: [70, 30],
    label: (p) => `RMI ${p.period} ${p.lag}`,
    compute(candles, p) {
      const move = diff(closes(candles), p.lag);
      const part = (sign) => TA.rma(move.map((v) => (v === null ? null : Math.max(0, sign * v))), p.period);
      return { rmi: share(part(1), part(-1)) };
    },
  });

  I.register({
    id: "imi",
    name: "Intraday Momentum Index (IMI)",
    short: "IMI",
    desc: "RSI tính theo thân nến (đóng cửa so với mở cửa); trên 70 là quá mua, dưới 30 là quá bán.",
    keywords: "intraday momentum index imi than nen",
    pane: "own",
    precision: 1,
    params: [length(14)],
    plots: [line("imi", "IMI", PURPLE)],
    levels: [70, 30],
    label: (p) => `IMI ${p.period}`,
    compute(candles, p) {
      const part = (sign) => TA.sum(candles.map((c) => Math.max(0, sign * (c.close - c.open))), p.period);
      return { imi: share(part(1), part(-1)) };
    },
  });

  I.register({
    id: "demarker",
    name: "DeMarker",
    short: "DeM",
    desc: "đỉnh, đáy hôm nay so với hôm qua; trên 0,7 là quá mua, dưới 0,3 là quá bán.",
    keywords: "demarker tom demark qua mua qua ban",
    pane: "own",
    params: [length(14)],
    plots: [line("dem", "DeMarker")],
    levels: [0.7, 0.3],
    label: (p) => `DeM ${p.period}`,
    compute(candles, p) {
      const up = diff(of(candles, "high")).map((v) => v && Math.max(0, v));
      const down = diff(of(candles, "low")).map((v) => v && Math.max(0, -v));
      return { dem: share(TA.sma(up, p.period), TA.sma(down, p.period)).map((v) => v && v / 100) };
    },
  });

  I.register({
    id: "balance-power",
    name: "Balance of Power (BOP)",
    short: "BOP",
    desc: "phe nào kiểm soát phiên: gần 1 là phe mua, gần −1 là phe bán.",
    keywords: "balance of power bop can bang luc",
    pane: "own",
    params: [int("smooth", "Mượt", "Làm mượt – số phiên", 14)],
    plots: [columns("bop", "BOP")],
    label: (p) => `BOP ${p.smooth}`,
    compute: (candles, p) => ({ bop: TA.sma(candles.map((c) => (c.high > c.low ? (c.close - c.open) / (c.high - c.low) : 0)), p.smooth) }),
  });

  I.register({
    id: "elder-ray",
    name: "Elder Ray (Bull / Bear Power)",
    short: "Elder Ray",
    desc: "phe mua đẩy giá lên trên EMA bao xa, phe bán dìm xuống dưới EMA bao xa.",
    keywords: "elder ray bull bear power phe mua phe ban",
    pane: "own",
    params: [length(13)],
    plots: [
      { key: "bull", label: "Phe mua", type: "histogram", color: GREEN, color2: "#80cbc4" },
      { key: "bear", label: "Phe bán", type: "histogram", color: "#ef9a9a", color2: RED },
    ],
    label: (p) => `Elder Ray ${p.period}`,
    compute(candles, p) {
      const ema = TA.ema(closes(candles), p.period);
      return { bull: minus(of(candles, "high"), ema), bear: minus(of(candles, "low"), ema) };
    },
  });

  I.register({
    id: "gator",
    name: "Gator Oscillator",
    short: "Gator",
    desc: "ba đường Alligator đang xoắn hay mở: cột dài ra là xu hướng đang mở.",
    keywords: "gator oscillator williams alligator ca sau",
    pane: "own",
    params: [],
    plots: [
      { key: "upper", label: "Hàm – Răng", type: "histogram", color: GREEN, color2: RED, names: ["dài ra", "ngắn lại"], colorBy: "upperGrow" },
      { key: "lower", label: "Răng – Môi", type: "histogram", color: GREEN, color2: RED, names: ["dài ra", "ngắn lại"], colorBy: "lowerGrow" },
    ],
    label: () => "Gator",
    compute(candles) {
      // So ba đường tại đúng chỗ chúng được vẽ (đã dịch tới 8, 5, 3 phiên), nên phải dịch trước khi trừ.
      const m = mid(candles);
      const [jaw, teeth, lips] = [[13, 8], [8, 5], [5, 3]].map(([n, ahead]) => TA.ref(TA.rma(m, n), ahead));
      const [upper, lower] = [abs(minus(jaw, teeth)), abs(minus(teeth, lips))];
      return { upper, lower: lower.map((v) => (v === null ? null : -v)), upperGrow: rising(upper), lowerGrow: rising(lower) };
    },
  });

  I.register({
    id: "schaff",
    name: "Schaff Trend Cycle (STC)",
    short: "STC",
    desc: "MACD đưa về thang 0–100; rời 25 đi lên là tín hiệu tăng, rời 75 đi xuống là giảm.",
    keywords: "schaff trend cycle stc macd",
    pane: "own",
    precision: 1,
    params: [length(10), int("fast", "Nhanh", "EMA nhanh – số phiên", 23), int("slow", "Chậm", "EMA chậm – số phiên", 50), num("factor", "Mượt", "Hệ số làm mượt (0–1)", 0.5, 0.01, 1, 0.01)],
    plots: [{ key: "stc", label: "STC", color: GREEN, color2: RED, names: ["đi lên", "đi xuống"], colorBy: "rising", width: 2 }],
    levels: [75, 25],
    label: (p) => `STC ${p.period} ${p.fast} ${p.slow}`,
    compute(candles, p) {
      const c = closes(candles);
      // Stochastic của một chuỗi rồi làm mượt; biên độ 0 thì giữ số phiên trước.
      const cycle = (values) => {
        const [low, high] = [minOf(values, p.period), maxOf(values, p.period)];
        let [k, out] = [0, null];
        return values.map((v, i) => {
          if (low[i] === null) return null;
          if (high[i] > low[i]) k = (100 * (v - low[i])) / (high[i] - low[i]);
          return (out = out === null ? k : out + p.factor * (k - out));
        });
      };
      const stc = cycle(cycle(minus(TA.ema(c, p.fast), TA.ema(c, p.slow))));
      return { stc, rising: rising(stc) };
    },
  });

  I.register({
    id: "wavetrend",
    name: "WaveTrend",
    short: "WT",
    desc: "sóng động lượng; cắt lên ở dưới −60 là tín hiệu mua, cắt xuống ở trên 60 là bán.",
    keywords: "wavetrend wave trend oscillator lazybear song",
    pane: "own",
    precision: 1,
    params: [int("channel", "Kênh", "Kênh – số phiên", 10), int("average", "TB", "Trung bình – số phiên", 21)],
    plots: [line("wt1", "WT1", GREEN), line("wt2", "WT2", RED), { ...columns("gap", "WT1 − WT2"), alpha: 0.4 }],
    levels: [60, 0, -60],
    label: (p) => `WT ${p.channel} ${p.average}`,
    compute(candles, p) {
      const x = typical(candles);
      const esa = TA.ema(x, p.channel);
      const d = TA.ema(abs(minus(x, esa)), p.channel);
      const wt1 = TA.ema(TA.zip((v, e, w) => (w ? (v - e) / (0.015 * w) : 0), x, esa, d), p.average);
      const wt2 = TA.sma(wt1, 4);
      return { wt1, wt2, gap: minus(wt1, wt2) };
    },
  });

  I.register({
    id: "qqe",
    name: "QQE",
    short: "QQE",
    desc: "RSI làm mượt kèm đường bám; RSI cắt lên đường bám là tín hiệu tăng.",
    keywords: "quantitative qualitative estimation qqe rsi",
    pane: "own",
    precision: 1,
    params: [int("period", "RSI", "RSI – số phiên", 14, 2), int("smooth", "Mượt", "Làm mượt RSI – số phiên", 5), num("factor", "Hệ số", "Hệ số QQE", 4.236, 0.1, 50, 0.001)],
    plots: [line("rsi", "RSI mượt"), line("trail", "Đường bám", ORANGE)],
    levels: [50],
    label: (p) => `QQE ${p.period} ${p.smooth} ${p.factor}`,
    compute(candles, p) {
      const rsi = TA.ema(TA.rsi(closes(candles), p.period), p.smooth);
      const wilder = 2 * p.period - 1;
      const width = TA.ema(TA.ema(abs(diff(rsi)), wilder), wilder);
      const trail = blank(rsi.length);
      let [long, short, up] = [null, null, true];
      rsi.forEach((v, i) => {
        if (width[i] === null) return;
        const [a, b, before] = [v - p.factor * width[i], v + p.factor * width[i], rsi[i - 1]];
        if (long !== null) up = v > short ? true : v < long ? false : up;
        long = long !== null && before > long && v > long ? Math.max(long, a) : a;
        short = short !== null && before < short && v < short ? Math.min(short, b) : b;
        trail[i] = up ? long : short;
      });
      return { rsi, trail };
    },
  });

  I.register({
    id: "squeeze",
    name: "Squeeze Momentum",
    short: "SQZ",
    desc: "chấm cam là giá đang bị nén, chấm xám là đã bung ra; cột cho biết bung lên hay xuống.",
    keywords: "squeeze momentum ttm lazybear nen gia bung",
    pane: "own",
    params: [length(20, 2), num("bb", "BB", "Hệ số Bollinger", 2, 0.1, 10, 0.1), num("kc", "KC", "Hệ số Keltner", 1.5, 0.1, 10, 0.1)],
    plots: [columns("mom", "Động lượng"), { ...line("on", "Đang nén", "#ff9800"), dots: true, axisLabel: false }, { ...line("off", "Đã bung", "#9e9e9e"), dots: true, axisLabel: false }],
    label: (p) => `SQZ ${p.period} ${p.bb} ${p.kc}`,
    compute(candles, p) {
      const c = closes(candles);
      const center = TA.zip((h, l, m) => ((h + l) / 2 + m) / 2, TA.highest(of(candles, "high"), p.period), TA.lowest(of(candles, "low"), p.period), TA.sma(c, p.period));
      // Cả hai dải cùng tâm SMA nên Bollinger nằm gọn trong Keltner khi nửa bề rộng nhỏ hơn.
      const tight = TA.zip((s, r) => (p.bb * s < p.kc * r ? 1 : 0), TA.stdev(c, p.period), TA.sma(TA.trueRange(candles), p.period));
      return {
        mom: TA.window(minus(c, center), p.period, (w) => TA.fit(w).end),
        on: tight.map((v) => (v === 1 ? 0 : null)),
        off: tight.map((v) => (v === 0 ? 0 : null)),
      };
    },
  });

  I.register({
    id: "disparity",
    name: "Disparity Index (BIAS)",
    short: "BIAS",
    desc: "giá cách đường trung bình bao nhiêu phần trăm; càng xa càng dễ bị kéo về.",
    keywords: "disparity index bias kairi do lech trung binh",
    pane: "own",
    params: [length(20)],
    plots: [line("bias", "BIAS")],
    levels: [0],
    label: (p) => `BIAS ${p.period}`,
    compute: (candles, p) => ({ bias: TA.zip((c, m) => (100 * (c - m)) / m, closes(candles), TA.sma(closes(candles), p.period)) }),
  });

  I.register({
    id: "rci",
    name: "Rank Correlation Index (RCI)",
    short: "RCI",
    desc: "giá xếp theo thứ tự tăng dần đều hay không; gần 100 là tăng đều, gần −100 là giảm đều.",
    keywords: "rank correlation index rci spearman",
    pane: "own",
    precision: 1,
    params: [length(9, 2)],
    plots: [line("rci", "RCI", RED)],
    levels: [80, 0, -80],
    label: (p) => `RCI ${p.period}`,
    compute: (candles, p) => ({
      rci: TA.window(closes(candles), p.period, (w) => {
        const n = w.length;
        // Hạng của từng giá; bằng nhau thì lấy hạng trung bình.
        const rank = (v) => w.filter((x) => x < v).length + (w.filter((x) => x === v).length + 1) / 2;
        return 100 * (1 - (6 * w.reduce((acc, v, k) => acc + (k + 1 - rank(v)) ** 2, 0)) / (n * (n * n - 1)));
      }),
    }),
  });

  I.register({
    id: "trend-intensity",
    name: "Trend Intensity Index (TII)",
    short: "TII",
    desc: "giá nằm trên hay dưới trung bình nhiều hơn; trên 80 là tăng mạnh, dưới 20 là giảm mạnh.",
    keywords: "trend intensity index tii cuong do xu huong",
    pane: "own",
    precision: 1,
    params: [int("major", "SMA", "SMA – số phiên", 60), int("minor", "Xét", "Số phiên xét độ lệch", 30)],
    plots: [line("tii", "TII")],
    levels: [80, 50, 20],
    label: (p) => `TII ${p.major} ${p.minor}`,
    compute(candles, p) {
      const c = closes(candles);
      const away = minus(c, TA.sma(c, p.major));
      const part = (sign) => TA.sum(away.map((v) => (v === null ? null : Math.max(0, sign * v))), p.minor);
      return { tii: share(part(1), part(-1)) };
    },
  });

  I.register({
    id: "qstick",
    name: "Qstick",
    short: "Qstick",
    desc: "trung bình thân nến; trên 0 là các phiên gần đây chủ yếu đóng cao hơn mở.",
    keywords: "qstick chande than nen",
    pane: "own",
    params: [length(14)],
    plots: [columns("qstick", "Qstick")],
    label: (p) => `Qstick ${p.period}`,
    compute: (candles, p) => ({ qstick: TA.sma(candles.map((c) => c.close - c.open), p.period) }),
  });

  I.register({
    id: "chande-forecast",
    name: "Chande Forecast Oscillator",
    short: "CFO",
    desc: "giá cao hay thấp hơn mức hồi quy bao nhiêu phần trăm.",
    keywords: "chande forecast oscillator cfo hoi quy",
    pane: "own",
    params: [length(14, 2)],
    plots: [columns("cfo", "CFO")],
    label: (p) => `CFO ${p.period}`,
    compute: (candles, p) => ({ cfo: TA.window(closes(candles), p.period, (w) => (100 * (w[w.length - 1] - TA.fit(w).end)) / w[w.length - 1]) }),
  });

  I.register({
    id: "pretty-good",
    name: "Pretty Good Oscillator (PGO)",
    short: "PGO",
    desc: "giá cách trung bình mấy lần biên độ thường ngày; trên 3 là bứt lên, dưới −3 là rơi mạnh.",
    keywords: "pretty good oscillator pgo atr",
    pane: "own",
    params: [length(14)],
    plots: [line("pgo", "PGO")],
    levels: [3, 0, -3],
    label: (p) => `PGO ${p.period}`,
    compute: (candles, p) => ({
      pgo: TA.zip((c, m, r) => (r ? (c - m) / r : 0), closes(candles), TA.sma(closes(candles), p.period), TA.ema(TA.trueRange(candles), p.period)),
    }),
  });

  I.register({
    id: "zscore",
    name: "Z-Score",
    short: "Z-Score",
    desc: "giá cách trung bình mấy độ lệch chuẩn; ngoài ±2 là hiếm gặp.",
    keywords: "z-score zscore do lech chuan thong ke",
    pane: "own",
    params: [length(20, 2)],
    plots: [line("z", "Z-Score")],
    levels: [2, 0, -2],
    label: (p) => `Z-Score ${p.period}`,
    compute(candles, p) {
      const c = closes(candles);
      return { z: TA.zip((v, m, s) => (s ? (v - m) / s : 0), c, TA.sma(c, p.period), TA.stdev(c, p.period)) };
    },
  });
})(globalThis.Indicators);
