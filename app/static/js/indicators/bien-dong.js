/* Biến động, thống kê, so với thị trường: ATR, biến động lịch sử, %B, bề rộng Bollinger, Choppiness, Mass Index, độ dốc, R², sụt giảm,
 * sức mạnh so với VN-Index, Beta. Thêm 01/01/2027.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#18-các-chỉ-báo-thêm-ngày-01012027
 */

(function (I) {
  "use strict";

  const { TA } = I;
  const int = (key, short, label, value, min = 1, max = 500) => ({ key, short, label, type: "int", default: value, min, max });
  const num = (key, short, label, value, min, max, step) => ({ key, short, label, type: "number", default: value, min, max, step });
  const length = (value, min = 1) => int("period", "n", "Số phiên (n)", value, min);
  const of = (candles, key) => candles.map((c) => c[key]);
  const closes = (candles) => of(candles, "close");
  const [BLUE, ORANGE, GREEN, RED] = ["#2962ff", "#ff6d00", "#26a69a", "#ef5350"];

  I.register({
    id: "atr",
    name: "Average True Range (ATR)",
    short: "ATR",
    desc: "một phiên thường dao động bao nhiêu đồng; dùng để đặt khoảng cắt lỗ.",
    keywords: "average true range atr bien dong bien do",
    pane: "own",
    params: [length(14)],
    plots: [{ key: "atr", label: "ATR", color: RED }],
    label: (p) => `ATR ${p.period}`,
    compute: (candles, p) => ({ atr: TA.atr(candles, p.period) }),
  });

  I.register({
    id: "atr-percent",
    name: "ATR %",
    short: "ATR%",
    desc: "ATR tính theo phần trăm giá, so được giữa các mã.",
    keywords: "atr percent normalized natr phan tram bien dong",
    pane: "own",
    params: [length(14)],
    plots: [{ key: "atr", label: "ATR %", color: RED }],
    label: (p) => `ATR% ${p.period}`,
    compute: (candles, p) => ({ atr: TA.zip((a, c) => (100 * a) / c, TA.atr(candles, p.period), closes(candles)) }),
  });

  I.register({
    id: "hist-vol",
    name: "Historical Volatility",
    short: "HV",
    desc: "biến động của giá quy ra phần trăm một năm.",
    keywords: "historical volatility hv bien dong lich su",
    pane: "own",
    precision: 1,
    params: [length(20, 2), int("year", "Năm", "Số nến trong một năm (Ngày 250, Tuần 52, Tháng 12)", 250, 1, 100000)],
    plots: [{ key: "hv", label: "HV %", color: BLUE }],
    label: (p) => `HV ${p.period}`,
    compute(candles, p) {
      const c = closes(candles);
      const change = TA.zip((a, b) => Math.log(a / b), c, TA.ref(c, 1));
      return { hv: TA.stdev(change, p.period).map((v) => v && 100 * v * Math.sqrt(p.year)) };
    },
  });

  I.register({
    id: "std-dev",
    name: "Standard Deviation",
    short: "StdDev",
    desc: "giá đóng cửa tản ra quanh mức trung bình bao nhiêu.",
    keywords: "standard deviation do lech chuan bien dong",
    pane: "own",
    params: [length(20, 2)],
    plots: [{ key: "sd", label: "Độ lệch chuẩn", color: BLUE }],
    label: (p) => `StdDev ${p.period}`,
    compute: (candles, p) => ({ sd: TA.stdev(closes(candles), p.period) }),
  });

  const bandParams = [length(20, 2), num("mult", "Hệ số", "Hệ số độ lệch chuẩn", 2, 0.1, 10, 0.1)];
  I.register({
    id: "bb-percent",
    name: "Bollinger %B",
    short: "%B",
    desc: "giá nằm ở đâu trong dải Bollinger: 1 là dải trên, 0 là dải dưới.",
    keywords: "bollinger percent b %b",
    pane: "own",
    params: bandParams,
    plots: [{ key: "b", label: "%B", color: BLUE }],
    levels: [1, 0.5, 0],
    label: (p) => `%B ${p.period} ${p.mult}`,
    compute(candles, p) {
      const { upper, lower } = I.compute("bollinger", candles, p);
      return { b: TA.percentIn(closes(candles), lower, upper).map((v) => v && v / 100) };
    },
  });

  I.register({
    id: "bb-width",
    name: "Bollinger BandWidth",
    short: "BBW",
    desc: "dải Bollinger rộng bao nhiêu phần trăm; xuống mức thấp là giá đang nén.",
    keywords: "bollinger bandwidth bbw be rong nen gia",
    pane: "own",
    params: bandParams,
    plots: [{ key: "width", label: "Bề rộng %", color: BLUE }],
    label: (p) => `BBW ${p.period} ${p.mult}`,
    compute(candles, p) {
      const { upper, lower, middle } = I.compute("bollinger", candles, p);
      return { width: TA.zip((u, l, m) => (100 * (u - l)) / m, upper, lower, middle) };
    },
  });

  I.register({
    id: "chaikin-vol",
    name: "Chaikin Volatility",
    short: "CHV",
    desc: "biên độ phiên đang giãn ra hay hẹp lại so với trước, tính theo phần trăm.",
    keywords: "chaikin volatility bien dong",
    pane: "own",
    precision: 1,
    params: [length(10), int("roc", "So", "So với mấy phiên trước", 10)],
    plots: [{ key: "chv", label: "CHV %", color: "#ab47bc" }],
    levels: [0],
    label: (p) => `CHV ${p.period} ${p.roc}`,
    compute(candles, p) {
      const width = TA.ema(candles.map((c) => c.high - c.low), p.period);
      return { chv: TA.zip((a, b) => (b ? (100 * (a - b)) / b : null), width, TA.ref(width, p.roc)) };
    },
  });

  I.register({
    id: "rel-volatility",
    name: "Relative Volatility Index (RVI)",
    short: "RVI",
    desc: "biến động đang nghiêng về phía tăng (trên 50) hay phía giảm (dưới 50).",
    keywords: "relative volatility index rvi dorsey bien dong",
    pane: "own",
    precision: 1,
    params: [length(10, 2), int("smooth", "Mượt", "Làm mượt – số phiên", 14)],
    plots: [{ key: "rvi", label: "RVI", color: "#7e57c2" }],
    levels: [80, 50, 20],
    label: (p) => `RVI ${p.period} ${p.smooth}`,
    compute: (candles, p) => ({ rvi: volatilityIndex(candles, p) }),
  });
  function volatilityIndex(candles, p) {
    const c = closes(candles);
    const sd = TA.stdev(c, p.period);
    const part = (up) => TA.ema(sd.map((v, i) => (v === null || i === 0 ? null : c[i] > c[i - 1] === up ? v : 0)), p.smooth);
    return TA.zip((u, d) => (u + d ? (100 * u) / (u + d) : 50), part(true), part(false));
  }

  I.register({
    id: "inertia",
    name: "Inertia",
    short: "Inertia",
    desc: "quán tính của xu hướng: trên 50 là nghiêng lên, dưới 50 là nghiêng xuống.",
    keywords: "inertia dorsey quan tinh xu huong",
    pane: "own",
    precision: 1,
    params: [length(20, 2)],
    plots: [{ key: "inertia", label: "Inertia", color: ORANGE }],
    levels: [50],
    label: (p) => `Inertia ${p.period}`,
    compute: (candles, p) => ({ inertia: TA.window(volatilityIndex(candles, { period: 10, smooth: 14 }), p.period, (w) => TA.fit(w).end) }),
  });

  I.register({
    id: "choppiness",
    name: "Choppiness Index",
    short: "CHOP",
    desc: "thị trường đi ngang hay có xu hướng: trên 61,8 là đi ngang, dưới 38,2 là có xu hướng.",
    keywords: "choppiness index chop di ngang xu huong",
    pane: "own",
    precision: 1,
    params: [length(14, 2)],
    plots: [{ key: "chop", label: "CHOP", color: BLUE }],
    levels: [61.8, 38.2],
    label: (p) => `CHOP ${p.period}`,
    compute: (candles, p) => ({
      chop: TA.zip((s, h, l) => (h > l ? (100 * Math.log10(s / (h - l))) / Math.log10(p.period) : null), TA.sum(TA.trueRange(candles), p.period),
        TA.highest(of(candles, "high"), p.period), TA.lowest(of(candles, "low"), p.period)),
    }),
  });

  I.register({
    id: "mass-index",
    name: "Mass Index",
    short: "Mass",
    desc: "biên độ phồng lên trên 27 rồi về dưới 26,5 là dấu hiệu sắp đảo chiều.",
    keywords: "mass index dorsey dao chieu bien do",
    pane: "own",
    params: [length(25), int("ema", "EMA", "EMA – số phiên", 9)],
    plots: [{ key: "mass", label: "Mass", color: BLUE }],
    levels: [27, 26.5],
    label: (p) => `Mass ${p.period} ${p.ema}`,
    compute(candles, p) {
      const e = TA.ema(candles.map((c) => c.high - c.low), p.ema);
      return { mass: TA.sum(TA.zip((a, b) => (b ? a / b : 1), e, TA.ema(e, p.ema)), p.period) };
    },
  });

  I.register({
    id: "vhf",
    name: "Vertical Horizontal Filter (VHF)",
    short: "VHF",
    desc: "giá đi thẳng hay đi vòng; số càng cao xu hướng càng rõ.",
    keywords: "vertical horizontal filter vhf xu huong di ngang",
    pane: "own",
    params: [length(28, 2)],
    plots: [{ key: "vhf", label: "VHF", color: BLUE }],
    label: (p) => `VHF ${p.period}`,
    compute(candles, p) {
      const c = closes(candles);
      const path = TA.sum(c.map((v, i) => (i ? Math.abs(v - c[i - 1]) : null)), p.period);
      return { vhf: TA.zip((h, l, s) => (s ? (h - l) / s : 0), TA.highest(c, p.period), TA.lowest(c, p.period), path) };
    },
  });

  I.register({
    id: "reg-slope",
    name: "Linear Regression Slope",
    short: "Slope",
    desc: "đường hồi quy dốc bao nhiêu phần trăm giá mỗi phiên.",
    keywords: "linear regression slope do doc hoi quy",
    pane: "own",
    precision: 3,
    params: [length(20, 2)],
    plots: [{ key: "slope", label: "Độ dốc %", type: "histogram", color: GREEN, color2: RED }],
    label: (p) => `Slope ${p.period}`,
    compute: (candles, p) => ({ slope: TA.window(closes(candles), p.period, (w) => (100 * TA.fit(w).slope) / w[w.length - 1]) }),
  });

  I.register({
    id: "r-squared",
    name: "R-Squared",
    short: "R²",
    desc: "giá bám đường thẳng chặt tới đâu: gần 1 là xu hướng rất đều, gần 0 là lộn xộn.",
    keywords: "r squared r2 hoi quy xu huong",
    pane: "own",
    params: [length(14, 3)],
    plots: [{ key: "r", label: "R²", color: ORANGE }],
    label: (p) => `R² ${p.period}`,
    compute: (candles, p) => ({ r: TA.window(closes(candles), p.period, (w) => TA.fit(w).r2) }),
  });

  I.register({
    id: "drawdown",
    name: "Drawdown",
    short: "Drawdown",
    desc: "giá đang thấp hơn đỉnh n phiên bao nhiêu phần trăm.",
    keywords: "drawdown sut giam tu dinh",
    pane: "own",
    precision: 1,
    params: [{ ...length(250), max: 1000 }],
    plots: [{ key: "dd", label: "Từ đỉnh %", color: RED }],
    levels: [0, -20],
    label: (p) => `Drawdown ${p.period}`,
    compute: (candles, p) => ({ dd: TA.zip((c, h) => (100 * (c - h)) / h, closes(candles), TA.highest(of(candles, "high"), p.period)) }),
  });

  /* ---------- So với mã khác (mặc định VN-Index) ---------- */

  const symbolParam = { key: "symbol", short: "So với", label: "Mã so sánh (SÀN:MÃ, ví dụ HOSE:VNINDEX)", type: "symbol", default: "HOSE:VNINDEX" };
  const needs = (p) => [p.symbol];
  /* Giá đóng cửa của mã so sánh; phiên mã đó nghỉ thì lấy giá phiên trước, chưa tải xong thì mọi ô trống. */
  function other(candles, p, ctx) {
    const values = ctx && ctx.closes ? ctx.closes(p.symbol) : null;
    let last = null;
    return candles.map((_, i) => (last = (values && values[i]) ?? last));
  }

  I.register({
    id: "rel-strength",
    name: "Relative Strength (Mansfield)",
    short: "RS",
    desc: "cổ phiếu mạnh hay yếu hơn VN-Index: trên 0 là đang mạnh hơn mức thường thấy của chính nó.",
    keywords: "relative strength mansfield rs suc manh tuong doi vnindex",
    pane: "own",
    needs,
    params: [symbolParam, length(52)],
    plots: [{ key: "rs", label: "RS", type: "histogram", color: GREEN, color2: RED }],
    label: (p) => `RS ${p.symbol} ${p.period}`,
    compute(candles, p, ctx) {
      const ratio = TA.zip((a, b) => a / b, closes(candles), other(candles, p, ctx));
      return { rs: TA.zip((r, m) => 100 * (r / m - 1), ratio, TA.sma(ratio, p.period)) };
    },
  });

  I.register({
    id: "beta",
    name: "Beta",
    short: "Beta",
    desc: "VN-Index đổi 1% thì cổ phiếu thường đổi bao nhiêu phần trăm.",
    keywords: "beta vnindex do nhay thi truong",
    pane: "own",
    needs,
    params: [symbolParam, length(60, 2)],
    plots: [{ key: "beta", label: "Beta", color: BLUE }],
    levels: [1, 0],
    label: (p) => `Beta ${p.symbol} ${p.period}`,
    compute(candles, p, ctx) {
      const change = (values) => TA.zip((a, b) => a / b - 1, values, TA.ref(values, 1));
      const [x, y] = [change(other(candles, p, ctx)), change(closes(candles))];
      const mean = (values) => TA.window(values, p.period, (w) => w.reduce((a, b) => a + b, 0) / w.length);
      const times = (a, b) => TA.zip((u, v) => u * v, a, b);
      return {
        beta: TA.zip((xy, xx, mx, my) => (xx - mx * mx > 1e-15 ? (xy - mx * my) / (xx - mx * mx) : null),
          mean(times(x, y)), mean(times(x, x)), mean(x), mean(y)),
      };
    },
  });
})(globalThis.Indicators);
