/* Kênh giá, điểm dừng lỗ, mốc giá, vẽ trên nến: VWAP, Parabolic SAR, Keltner, Donchian, Envelope, STARC, Acceleration Bands, hồi quy,
 * Chandelier, ATR Trailing Stop, Chande Kroll, Gann HiLo, Alligator, Fractals, ZigZag, Pivot Points, đỉnh đáy kỳ trước, đỉnh đáy 52 tuần.
 * Thêm 01/01/2027. Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#18-các-chỉ-báo-thêm-ngày-01012027
 */

(function (I) {
  "use strict";

  const { TA } = I;
  const int = (key, short, label, value, min = 1, max = 500) => ({ key, short, label, type: "int", default: value, min, max });
  const num = (key, short, label, value, min, max, step) => ({ key, short, label, type: "number", default: value, min, max, step });
  const length = (value, min = 1) => int("period", "n", "Số phiên (n)", value, min);
  const mult = (value) => num("mult", "Hệ số", "Hệ số nhân", value, 0.1, 50, 0.1);
  const of = (candles, key) => candles.map((c) => c[key]);
  const blank = (n) => new Array(n).fill(null);
  const [GREEN, RED, BLUE, ORANGE] = ["#26a69a", "#ef5350", "#2962ff", "#ff9800"];

  /* Ba đường của một kênh: vùng tô, giữa, trên, dưới. */
  const band = (color, middle = "Đường giữa") => [
    { key: "band", label: "Vùng trong kênh", type: "cloud", upper: "upper", lower: "lower", color, alpha: 0.08 },
    { key: "middle", label: middle, color: ORANGE },
    { key: "upper", label: "Dải trên", color },
    { key: "lower", label: "Dải dưới", color },
  ];
  const around = (middle, width) => ({
    middle,
    upper: TA.zip((m, w) => m + w, middle, width),
    lower: TA.zip((m, w) => m - w, middle, width),
  });
  /* Đường dừng lỗ hai màu: dưới giá khi tăng, trên giá khi giảm. */
  const stops = [
    { key: "up", label: "Khi tăng", color: GREEN, width: 2, gaps: true },
    { key: "down", label: "Khi giảm", color: RED, width: 2, gaps: true },
  ];

  /* ---------- Kỳ (ngày, tuần, tháng, năm) của VWAP, Pivot, đỉnh đáy kỳ trước ---------- */

  const DAY = 86400;
  const PERIODS = ["Tự động", "Ngày", "Tuần", "Tháng", "Năm"];
  const periodParam = { key: "anchor", short: "Kỳ", label: "Tính theo kỳ", type: "select", default: PERIODS[0], options: PERIODS };
  /* Tự động: khung phút, giờ theo Ngày; khung Ngày theo Tháng; khung Tuần, Tháng theo Năm. Khung đoán từ khoảng cách nhỏ nhất giữa hai
   * nến gần đây, để chạy được cả khi không có ctx.res. */
  function periodOf(candles, anchor) {
    if (anchor !== PERIODS[0]) return anchor;
    let step = Infinity;
    for (let i = Math.max(1, candles.length - 20); i < candles.length; i++) step = Math.min(step, candles[i].time - candles[i - 1].time);
    return step < DAY ? "Ngày" : step < 5 * DAY ? "Tháng" : "Năm";
  }
  function keysOf(candles, anchor) {
    const period = periodOf(candles, anchor);
    return candles.map(({ time }) => {
      if (period === "Ngày") return Math.floor(time / DAY);
      if (period === "Tuần") return TA.periodStart(time, "W");
      const d = new Date(time * 1000);
      return period === "Năm" ? d.getUTCFullYear() : d.getUTCFullYear() * 12 + d.getUTCMonth();
    });
  }
  /* Với mỗi nến: { open, high, low, close } của trọn kỳ liền trước, null ở kỳ đầu tiên (có thể bị cắt giữa chừng nên kỳ sau nó vẫn
   * tính theo phần có dữ liệu). */
  function previous(candles, anchor) {
    const keys = keysOf(candles, anchor);
    let [now, before] = [null, null];
    return candles.map((c, i) => {
      if (!now || keys[i] !== keys[i - 1]) {
        before = now;
        now = { open: c.open, high: c.high, low: c.low, close: c.close };
      } else now = { open: now.open, high: Math.max(now.high, c.high), low: Math.min(now.low, c.low), close: c.close };
      return before;
    });
  }

  I.register({
    id: "vwap",
    name: "VWAP",
    short: "VWAP",
    desc: "giá trung bình theo khối lượng tính từ đầu kỳ; giá nằm trên là bên mua đang có lãi.",
    keywords: "volume weighted average price gia trung binh khoi luong anchored",
    pane: "price",
    params: [periodParam, mult(1)],
    plots: [
      { key: "vwap", label: "VWAP", color: BLUE, width: 2 },
      { key: "upper", label: "Dải trên", color: "#66bb6a", visible: false },
      { key: "lower", label: "Dải dưới", color: "#66bb6a", visible: false },
    ],
    label: (p) => `VWAP ${p.anchor}`,
    compute(candles, p) {
      const keys = keysOf(candles, p.anchor);
      const [vwap, width] = [blank(candles.length), blank(candles.length)];
      let [pv, ppv, v] = [0, 0, 0];
      candles.forEach((c, i) => {
        if (i && keys[i] !== keys[i - 1]) pv = ppv = v = 0;
        const typical = (c.high + c.low + c.close) / 3;
        const volume = c.volume || 0;
        pv += typical * volume;
        ppv += typical * typical * volume;
        v += volume;
        if (!v) return;
        vwap[i] = pv / v;
        width[i] = p.mult * Math.sqrt(Math.max(0, ppv / v - vwap[i] ** 2));
      });
      const { upper, lower } = around(vwap, width);
      return { vwap, upper, lower };
    },
  });

  I.register({
    id: "psar",
    name: "Parabolic SAR",
    short: "PSAR",
    desc: "chấm dưới giá là đang tăng, trên giá là đang giảm; dùng làm điểm dừng lỗ dời dần.",
    keywords: "parabolic sar stop and reverse dung lo",
    pane: "price",
    params: [
      num("start", "Đầu", "Hệ số ban đầu", 0.02, 0.001, 1, 0.001), num("step", "Bước", "Bước tăng", 0.02, 0.001, 1, 0.001),
      num("max", "Tối đa", "Hệ số tối đa", 0.2, 0.001, 1, 0.01),
    ],
    plots: [{ key: "up", label: "Khi tăng", color: GREEN, dots: true }, { key: "down", label: "Khi giảm", color: RED, dots: true }],
    label: (p) => `PSAR ${p.start} ${p.step} ${p.max}`,
    compute(candles, p) {
      const [up, down] = [blank(candles.length), blank(candles.length)];
      if (candles.length < 2) return { up, down };
      let rising = candles[1].close >= candles[0].close;
      let sar = rising ? candles[0].low : candles[0].high;
      let extreme = rising ? candles[0].high : candles[0].low;
      let speed = p.start;
      for (let i = 1; i < candles.length; i++) {
        const c = candles[i];
        const back = [candles[i - 1], candles[Math.max(0, i - 2)]];
        sar += speed * (extreme - sar);
        // Không được lấn vào biên độ của hai phiên trước.
        sar = rising ? Math.min(sar, ...back.map((b) => b.low)) : Math.max(sar, ...back.map((b) => b.high));
        if (rising ? c.low < sar : c.high > sar) {
          rising = !rising;
          sar = rising ? Math.min(extreme, c.low) : Math.max(extreme, c.high);
          extreme = rising ? c.high : c.low;
          speed = p.start;
        } else if (rising ? c.high > extreme : c.low < extreme) {
          extreme = rising ? c.high : c.low;
          speed = Math.min(p.max, speed + p.step);
        }
        (rising ? up : down)[i] = sar;
      }
      return { up, down };
    },
  });

  I.register({
    id: "keltner",
    name: "Keltner Channels",
    short: "KC",
    desc: "kênh quanh EMA, rộng theo biến động ATR; đóng cửa ngoài kênh là lực mạnh.",
    keywords: "keltner channel kenh atr",
    pane: "price",
    params: [length(20), mult(2), int("atr", "ATR", "ATR – số phiên", 10)],
    plots: band(BLUE, "EMA giữa"),
    label: (p) => `KC ${p.period} ${p.mult} ${p.atr}`,
    compute: (candles, p) => around(TA.ema(of(candles, "close"), p.period), TA.atr(candles, p.atr).map((v) => v && v * p.mult)),
  });

  I.register({
    id: "donchian",
    name: "Donchian Channels",
    short: "DC",
    desc: "đỉnh cao nhất và đáy thấp nhất n phiên; chạm dải trên là lập đỉnh mới.",
    keywords: "donchian channel kenh dinh day breakout turtle",
    pane: "price",
    params: [length(20)],
    plots: band("#29b6f6"),
    label: (p) => `DC ${p.period}`,
    compute(candles, p) {
      const [upper, lower] = [TA.highest(of(candles, "high"), p.period), TA.lowest(of(candles, "low"), p.period)];
      return { upper, lower, middle: TA.zip((a, b) => (a + b) / 2, upper, lower) };
    },
  });

  I.register({
    id: "envelope",
    name: "MA Envelope",
    short: "ENV",
    desc: "hai dải cách đường trung bình một tỷ lệ phần trăm cố định.",
    keywords: "envelope moving average phong bi kenh",
    pane: "price",
    params: [length(20), num("percent", "%", "Cách đường trung bình (%)", 10, 0.1, 100, 0.1)],
    plots: band("#26c6da", "SMA giữa"),
    label: (p) => `ENV ${p.period} ${p.percent}%`,
    compute(candles, p) {
      const middle = TA.sma(of(candles, "close"), p.period);
      return around(middle, middle.map((v) => v && (v * p.percent) / 100));
    },
  });

  I.register({
    id: "starc",
    name: "STARC Bands",
    short: "STARC",
    desc: "kênh quanh SMA ngắn, rộng theo ATR; giá gần dải là vùng dễ hồi lại.",
    keywords: "starc stoller average range channel kenh atr",
    pane: "price",
    params: [length(6), mult(2), int("atr", "ATR", "ATR – số phiên", 15)],
    plots: band("#7e57c2", "SMA giữa"),
    label: (p) => `STARC ${p.period} ${p.mult} ${p.atr}`,
    compute: (candles, p) => around(TA.sma(of(candles, "close"), p.period), TA.atr(candles, p.atr).map((v) => v && v * p.mult)),
  });

  I.register({
    id: "accel-bands",
    name: "Acceleration Bands",
    short: "ABANDS",
    desc: "kênh rộng theo biên độ phiên; đóng cửa liên tiếp ngoài dải là giá đang tăng tốc.",
    keywords: "acceleration bands headley kenh tang toc",
    pane: "price",
    params: [length(20), mult(4)],
    plots: band("#ec407a", "SMA giữa"),
    label: (p) => `ABANDS ${p.period} ${p.mult}`,
    compute(candles, p) {
      const wide = candles.map((c) => (p.mult * (c.high - c.low)) / (c.high + c.low));
      return {
        middle: TA.sma(of(candles, "close"), p.period),
        upper: TA.sma(candles.map((c, i) => c.high * (1 + wide[i])), p.period),
        lower: TA.sma(candles.map((c, i) => c.low * (1 - wide[i])), p.period),
      };
    },
  });

  I.register({
    id: "reg-channel",
    name: "Linear Regression Channel",
    short: "LRC",
    desc: "đường thẳng khớp nhất với n phiên gần nhất và hai dải song song; có nến mới thì cả kênh vẽ lại.",
    keywords: "linear regression channel kenh hoi quy tuyen tinh",
    pane: "price",
    params: [length(100, 3), mult(2)],
    plots: band(BLUE, "Đường hồi quy"),
    label: (p) => `LRC ${p.period} ${p.mult}`,
    compute(candles, p) {
      const n = Math.min(p.period, candles.length);
      const middle = blank(candles.length);
      if (n < 3) return around(middle, middle);
      const { end, slope, error } = TA.fit(of(candles, "close").slice(-n));
      for (let k = 0; k < n; k++) middle[candles.length - 1 - k] = end - slope * k;
      return around(middle, middle.map((v) => v && p.mult * error));
    },
  });

  I.register({
    id: "error-bands",
    name: "Standard Error Bands",
    short: "SEB",
    desc: "dải quanh đường hồi quy; dải hẹp là xu hướng đều, dải giãn ra là xu hướng lung lay.",
    keywords: "standard error bands sai so chuan hoi quy kenh",
    pane: "price",
    params: [length(21, 3), mult(2), int("smooth", "Mượt", "Làm mượt – số phiên", 3)],
    plots: band("#66bb6a", "Đường hồi quy"),
    label: (p) => `SEB ${p.period} ${p.mult} ${p.smooth}`,
    compute(candles, p) {
      const c = of(candles, "close");
      const width = TA.window(c, p.period, (w) => p.mult * TA.fit(w).error * Math.sqrt(p.period / (p.period - 2))); // sai số chuẩn: chia n − 2
      return around(TA.sma(TA.window(c, p.period, (w) => TA.fit(w).end), p.smooth), TA.sma(width, p.smooth));
    },
  });

  I.register({
    id: "chandelier",
    name: "Chandelier Exit",
    short: "CE",
    desc: "điểm dừng lỗ treo dưới đỉnh cao nhất (khi tăng) hoặc trên đáy thấp nhất (khi giảm) vài lần ATR.",
    keywords: "chandelier exit dung lo atr den chum",
    pane: "price",
    params: [length(22), mult(3)],
    plots: stops,
    label: (p) => `CE ${p.period} ${p.mult}`,
    compute(candles, p) {
      const atr = TA.atr(candles, p.period);
      const [high, low] = [TA.highest(of(candles, "high"), p.period), TA.lowest(of(candles, "low"), p.period)];
      const [up, down] = [blank(candles.length), blank(candles.length)];
      let [long, short, rising] = [null, null, true];
      candles.forEach((c, i) => {
        if (atr[i] === null) return;
        const [a, b] = [high[i] - p.mult * atr[i], low[i] + p.mult * atr[i]];
        if (long !== null) rising = c.close > short ? true : c.close < long ? false : rising; // so với mức của phiên trước
        const before = candles[i - 1].close;
        long = long !== null && before > long ? Math.max(a, long) : a;
        short = short !== null && before < short ? Math.min(b, short) : b;
        if (rising) up[i] = long;
        else down[i] = short;
      });
      return { up, down };
    },
  });

  I.register({
    id: "atr-stop",
    name: "ATR Trailing Stop",
    short: "ATR Stop",
    desc: "điểm dừng lỗ dời theo giá đóng cửa, cách vài lần ATR.",
    keywords: "atr trailing stop ut bot dung lo doi",
    pane: "price",
    params: [int("period", "ATR", "ATR – số phiên", 10), mult(3)],
    plots: stops,
    label: (p) => `ATR Stop ${p.period} ${p.mult}`,
    compute(candles, p) {
      const atr = TA.atr(candles, p.period);
      const [up, down] = [blank(candles.length), blank(candles.length)];
      let stop = null;
      candles.forEach((c, i) => {
        if (atr[i] === null) return;
        const gap = p.mult * atr[i];
        const before = candles[i - 1].close;
        if (stop === null) stop = c.close - gap;
        else if (c.close > stop && before > stop) stop = Math.max(stop, c.close - gap);
        else if (c.close < stop && before < stop) stop = Math.min(stop, c.close + gap);
        else stop = c.close > stop ? c.close - gap : c.close + gap;
        (c.close >= stop ? up : down)[i] = stop;
      });
      return { up, down };
    },
  });

  I.register({
    id: "chande-kroll",
    name: "Chande Kroll Stop",
    short: "CKS",
    desc: "hai đường dừng lỗ cho vị thế mua và vị thế bán, tính theo ATR.",
    keywords: "chande kroll stop dung lo atr",
    pane: "price",
    params: [length(10), mult(1), int("smooth", "q", "Số phiên lấy đỉnh, đáy lần hai", 9)],
    plots: [{ key: "long", label: "Dừng lỗ mua", color: GREEN }, { key: "short", label: "Dừng lỗ bán", color: RED }],
    label: (p) => `CKS ${p.period} ${p.mult} ${p.smooth}`,
    compute(candles, p) {
      const atr = TA.atr(candles, p.period);
      const high = TA.zip((h, a) => h - p.mult * a, TA.highest(of(candles, "high"), p.period), atr);
      const low = TA.zip((l, a) => l + p.mult * a, TA.lowest(of(candles, "low"), p.period), atr);
      // Dừng lỗ mua nằm dưới đỉnh, dừng lỗ bán nằm trên đáy.
      return { long: TA.window(high, p.smooth, (w) => Math.max(...w)), short: TA.window(low, p.smooth, (w) => Math.min(...w)) };
    },
  });

  I.register({
    id: "gann-hilo",
    name: "Gann HiLo Activator",
    short: "HiLo",
    desc: "đường bám theo giá: nằm dưới giá khi tăng, nhảy lên trên giá khi giảm.",
    keywords: "gann hilo high low activator xu huong",
    pane: "price",
    params: [length(3)],
    plots: stops,
    label: (p) => `HiLo ${p.period}`,
    compute(candles, p) {
      const [high, low] = [TA.sma(of(candles, "high"), p.period), TA.sma(of(candles, "low"), p.period)];
      const [up, down] = [blank(candles.length), blank(candles.length)];
      let rising = null;
      for (let i = p.period; i < candles.length; i++) {
        const close = candles[i].close;
        if (close > high[i - 1]) rising = true;
        else if (close < low[i - 1]) rising = false;
        if (rising === true) up[i] = low[i];
        else if (rising === false) down[i] = high[i];
      }
      return { up, down };
    },
  });

  I.register({
    id: "alligator",
    name: "Williams Alligator",
    short: "Alligator",
    desc: "ba đường hàm, răng, môi: xoắn vào nhau là đi ngang, mở ra là có xu hướng.",
    keywords: "williams alligator ca sau ham rang moi",
    pane: "price",
    params: [int("jaw", "Hàm", "Hàm – số phiên", 13), int("teeth", "Răng", "Răng – số phiên", 8), int("lips", "Môi", "Môi – số phiên", 5)],
    plots: [
      { key: "jaw", label: "Hàm", color: BLUE, offset: () => 8 },
      { key: "teeth", label: "Răng", color: RED, offset: () => 5 },
      { key: "lips", label: "Môi", color: "#66bb6a", offset: () => 3 },
    ],
    label: (p) => `Alligator ${p.jaw} ${p.teeth} ${p.lips}`,
    compute(candles, p) {
      const middle = candles.map((c) => (c.high + c.low) / 2);
      return Object.fromEntries(["jaw", "teeth", "lips"].map((key) => [key, TA.rma(middle, p[key])]));
    },
  });

  I.register({
    id: "fractals",
    name: "Williams Fractals",
    short: "Fractals",
    desc: "chấm ở các đỉnh, đáy xoay; phải chờ thêm n phiên mới biết chắc.",
    keywords: "williams fractals dinh day xoay swing",
    pane: "price",
    params: [int("period", "n", "Số phiên mỗi bên", 2, 1, 50)],
    plots: [{ key: "top", label: "Đỉnh", color: RED, dots: true }, { key: "bottom", label: "Đáy", color: GREEN, dots: true }],
    label: (p) => `Fractals ${p.period}`,
    compute(candles, p) {
      const at = (key, beats) => candles.map((c, i) => {
        if (i < p.period || i + p.period >= candles.length) return null;
        for (let k = 1; k <= p.period; k++) if (!beats(c[key], candles[i - k][key]) || !beats(c[key], candles[i + k][key])) return null;
        return c[key];
      });
      return { top: at("high", (a, b) => a > b), bottom: at("low", (a, b) => a < b) };
    },
  });

  I.register({
    id: "zigzag",
    name: "ZigZag",
    short: "ZigZag",
    desc: "nối các đỉnh, đáy lớn, bỏ các nhịp nhỏ hơn ngưỡng; đoạn cuối còn đổi khi có nến mới.",
    keywords: "zigzag zig zag song dinh day",
    pane: "price",
    params: [num("percent", "%", "Nhịp nhỏ nhất (%)", 5, 0.1, 100, 0.1)],
    plots: [{ key: "line", label: "ZigZag", color: BLUE, width: 2 }], // chỉ có giá trị ở đỉnh, đáy: biểu đồ tự nối thẳng qua ô trống
    label: (p) => `ZigZag ${p.percent}%`,
    compute(candles, p) {
      const line = blank(candles.length);
      if (!candles.length) return { line };
      const ratio = p.percent / 100;
      let [hi, lo, rising] = [0, 0, null]; // rising: nhịp đang chạy; null: chưa biết
      candles.forEach((c, i) => {
        if (rising !== false && c.high >= candles[hi].high) hi = i;
        if (rising !== true && c.low <= candles[lo].low) lo = i;
        if (rising !== false && hi < i && c.low <= candles[hi].high * (1 - ratio)) {
          line[hi] = candles[hi].high;
          [rising, lo] = [false, i];
        } else if (rising !== true && lo < i && c.high >= candles[lo].low * (1 + ratio)) {
          line[lo] = candles[lo].low;
          [rising, hi] = [true, i];
        }
      });
      if (rising === true) line[hi] = candles[hi].high;
      if (rising === false) line[lo] = candles[lo].low;
      const last = candles.length - 1;
      if (rising !== null && line[last] === null) line[last] = candles[last].close;
      return { line };
    },
  });

  const PIVOTS = {
    "Cổ điển": ({ high: h, low: l, close: c }) => {
      const p = (h + l + c) / 3;
      return { p, r1: 2 * p - l, s1: 2 * p - h, r2: p + h - l, s2: p - h + l, r3: h + 2 * (p - l), s3: l - 2 * (h - p) };
    },
    Fibonacci: ({ high: h, low: l, close: c }) => {
      const p = (h + l + c) / 3;
      const at = (k) => k * (h - l);
      return { p, r1: p + at(0.382), s1: p - at(0.382), r2: p + at(0.618), s2: p - at(0.618), r3: p + at(1), s3: p - at(1) };
    },
    Camarilla: ({ high: h, low: l, close: c }) => {
      const at = (k) => (1.1 * (h - l)) / k;
      return { p: (h + l + c) / 3, r1: c + at(12), s1: c - at(12), r2: c + at(6), s2: c - at(6), r3: c + at(4), s3: c - at(4) };
    },
  };
  const PIVOT_LINES = [["r3", "#b71c1c"], ["r2", RED], ["r1", "#ff8a65"], ["p", ORANGE], ["s1", "#81c784"], ["s2", GREEN], ["s3", "#1b8a5a"]];
  I.register({
    id: "pivots",
    name: "Pivot Points",
    short: "Pivot",
    desc: "mốc hỗ trợ, kháng cự tính từ đỉnh, đáy, đóng cửa của kỳ trước.",
    keywords: "pivot points standard fibonacci camarilla ho tro khang cu",
    pane: "price",
    params: [{ key: "type", short: "Kiểu", label: "Cách tính", type: "select", default: "Cổ điển", options: Object.keys(PIVOTS) }, periodParam],
    plots: PIVOT_LINES.map(([key, color]) => ({ key, label: key.toUpperCase(), color })),
    label: (p) => `Pivot ${p.type} ${p.anchor}`,
    compute(candles, p) {
      const rows = previous(candles, p.anchor).map((bar) => bar && PIVOTS[p.type](bar));
      return Object.fromEntries(PIVOT_LINES.map(([key]) => [key, rows.map((r) => r && r[key])]));
    },
  });

  I.register({
    id: "prev-period",
    name: "Previous High / Low / Close",
    short: "Kỳ trước",
    desc: "đỉnh, đáy, giá đóng cửa của kỳ trước (hôm qua, tuần trước, tháng trước, năm trước).",
    keywords: "previous day week month high low close dinh day ky truoc hom qua pdh pdl",
    pane: "price",
    params: [periodParam],
    plots: [
      { key: "high", label: "Đỉnh kỳ trước", color: RED }, { key: "low", label: "Đáy kỳ trước", color: GREEN },
      { key: "close", label: "Đóng cửa kỳ trước", color: ORANGE },
    ],
    label: (p) => `Kỳ trước ${p.anchor}`,
    compute(candles, p) {
      const rows = previous(candles, p.anchor);
      return Object.fromEntries(["high", "low", "close"].map((key) => [key, rows.map((r) => r && r[key])]));
    },
  });

  I.register({
    id: "year-range",
    name: "52 Week High / Low",
    short: "52 tuần",
    desc: "đỉnh cao nhất và đáy thấp nhất khoảng một năm (250 phiên ở khung Ngày).",
    keywords: "52 week high low dinh day 52 tuan mot nam",
    pane: "price",
    params: [{ ...length(250), max: 1000 }],
    plots: [{ key: "high", label: "Đỉnh", color: RED }, { key: "low", label: "Đáy", color: GREEN }],
    label: (p) => `Đỉnh đáy ${p.period}`,
    compute: (candles, p) => ({ high: TA.highest(of(candles, "high"), p.period), low: TA.lowest(of(candles, "low"), p.period) }),
  });
})(globalThis.Indicators);
