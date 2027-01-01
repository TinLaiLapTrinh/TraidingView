/* Khối lượng, dòng tiền ở khung riêng: OBV, A/D, CMF, Chaikin, PVT, Force Index, EOM, Klinger, NVI, PVI, PVO, RVOL, Weis Wave...
 * Thêm 01/01/2027. Mã không có khối lượng (một số chỉ số) thì các đường để trống hoặc nằm ở 0.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#18-các-chỉ-báo-thêm-ngày-01012027
 */

(function (I) {
  "use strict";

  const { TA } = I;
  const int = (key, short, label, value, min = 1, max = 500) => ({ key, short, label, type: "int", default: value, min, max });
  const length = (value, min = 1) => int("period", "n", "Số phiên (n)", value, min);
  const signalParam = (value) => int("signal", "Signal", "Signal – số phiên", value);
  const volumes = (candles) => candles.map((c) => c.volume || 0);
  const ratio = (a, b) => TA.zip((x, y) => (y ? x / y : null), a, b);
  const minus = (a, b) => TA.zip((x, y) => x - y, a, b);
  const change = (candles) => candles.map((c, i) => (i ? c.close - candles[i - 1].close : 0));
  const total = (values) => { let sum = 0; return values.map((v) => (sum += v)); };
  /* Khối lượng nhân vị trí đóng cửa trong phiên: đóng ở đỉnh +V, ở đáy −V. */
  const moneyFlow = (candles) => candles.map((c) => (c.high > c.low ? ((2 * c.close - c.low - c.high) / (c.high - c.low)) * (c.volume || 0) : 0));

  const [BLUE, ORANGE, GREEN, RED] = ["#2962ff", "#ff6d00", "#26a69a", "#ef5350"];
  const line = (key, label, color = BLUE) => ({ key, label, color });
  const signal = line("signal", "Signal", ORANGE);
  const columns = (key, label) => ({ key, label, type: "histogram", color: GREEN, color2: RED });
  const byDay = (key, label) => ({ ...columns(key, label), names: ["phiên tăng", "phiên giảm"], colorBy: "direction" });
  const direction = (candles) => candles.map((c) => (c.close >= c.open ? 1 : -1));

  I.register({
    id: "obv",
    name: "On Balance Volume (OBV)",
    short: "OBV",
    desc: "cộng dồn khối lượng phiên tăng, trừ phiên giảm; OBV đi lên trước giá là tiền đang vào.",
    keywords: "on balance volume obv dong tien khoi luong",
    pane: "own",
    format: "volume",
    params: [int("ma", "MA", "Trung bình OBV – số phiên", 20)],
    plots: [line("obv", "OBV"), line("signal", "Trung bình", ORANGE)],
    label: (p) => `OBV ${p.ma}`,
    compute(candles, p) {
      const volume = volumes(candles);
      const obv = total(change(candles).map((d, i) => Math.sign(d) * volume[i]));
      return { obv, signal: TA.sma(obv, p.ma) };
    },
  });

  I.register({
    id: "acc-dist",
    name: "Accumulation / Distribution (A/D)",
    short: "A/D",
    desc: "tích lũy hay phân phối: đóng cửa gần đỉnh phiên thì cộng khối lượng, gần đáy thì trừ.",
    keywords: "accumulation distribution line ad adl tich luy phan phoi dong tien",
    pane: "own",
    format: "volume",
    params: [],
    plots: [line("ad", "A/D")],
    label: () => "A/D",
    compute: (candles) => ({ ad: total(moneyFlow(candles)) }),
  });

  I.register({
    id: "cmf",
    name: "Chaikin Money Flow (CMF)",
    short: "CMF",
    desc: "dòng tiền n phiên: trên 0 là bên mua, dưới 0 là bên bán; ngoài ±0,2 là mạnh.",
    keywords: "chaikin money flow cmf dong tien",
    pane: "own",
    params: [length(20)],
    plots: [line("cmf", "CMF", "#43a047")],
    levels: [0],
    label: (p) => `CMF ${p.period}`,
    compute: (candles, p) => ({ cmf: ratio(TA.sum(moneyFlow(candles), p.period), TA.sum(volumes(candles), p.period)) }),
  });

  I.register({
    id: "chaikin-osc",
    name: "Chaikin Oscillator",
    short: "CHO",
    desc: "đường A/D đang tăng tốc lên (trên 0) hay xuống (dưới 0).",
    keywords: "chaikin oscillator dong tien",
    pane: "own",
    format: "volume",
    params: [int("fast", "Nhanh", "EMA nhanh – số phiên", 3), int("slow", "Chậm", "EMA chậm – số phiên", 10)],
    plots: [line("cho", "CHO")],
    levels: [0],
    label: (p) => `CHO ${p.fast} ${p.slow}`,
    compute(candles, p) {
      const ad = total(moneyFlow(candles));
      return { cho: minus(TA.ema(ad, p.fast), TA.ema(ad, p.slow)) };
    },
  });

  I.register({
    id: "twiggs",
    name: "Twiggs Money Flow",
    short: "TMF",
    desc: "dòng tiền có tính cả khoảng trống giá giữa hai phiên; trên 0 là tích lũy.",
    keywords: "twiggs money flow tmf dong tien",
    pane: "own",
    precision: 3,
    params: [length(21)],
    plots: [line("tmf", "TMF", "#43a047")],
    levels: [0],
    label: (p) => `TMF ${p.period}`,
    compute(candles, p) {
      const flow = candles.map((c, i) => {
        if (!i) return null;
        const [high, low] = [Math.max(c.high, candles[i - 1].close), Math.min(c.low, candles[i - 1].close)];
        return high > low ? ((2 * c.close - low - high) / (high - low)) * (c.volume || 0) : 0;
      });
      const volume = volumes(candles).map((v, i) => (i ? v : null));
      return { tmf: ratio(TA.rma(flow, p.period), TA.rma(volume, p.period)) };
    },
  });

  I.register({
    id: "pvt",
    name: "Price Volume Trend (PVT)",
    short: "PVT",
    desc: "như OBV nhưng phiên đổi giá nhiều mới được cộng nhiều.",
    keywords: "price volume trend pvt dong tien khoi luong",
    pane: "own",
    format: "volume",
    params: [],
    plots: [line("pvt", "PVT")],
    label: () => "PVT",
    compute(candles) {
      const volume = volumes(candles);
      return { pvt: total(change(candles).map((d, i) => (i ? (d / candles[i - 1].close) * volume[i] : 0))) };
    },
  });

  I.register({
    id: "force-index",
    name: "Elder Force Index",
    short: "EFI",
    desc: "lực đẩy giá: mức đổi giá nhân khối lượng; trên 0 là phe mua mạnh hơn.",
    keywords: "elder force index efi luc",
    pane: "own",
    format: "volume",
    params: [length(13)],
    plots: [columns("efi", "EFI")],
    label: (p) => `EFI ${p.period}`,
    compute(candles, p) {
      const volume = volumes(candles);
      return { efi: TA.ema(change(candles).map((d, i) => (i ? d * volume[i] : null)), p.period) };
    },
  });

  I.register({
    id: "ease-movement",
    name: "Ease of Movement (EOM)",
    short: "EOM",
    desc: "giá đi dễ hay khó: cao trên 0 là tăng mà không cần nhiều khối lượng.",
    keywords: "ease of movement eom khoi luong",
    pane: "own",
    format: "volume",
    params: [length(14)],
    plots: [line("eom", "EOM")],
    levels: [0],
    label: (p) => `EOM ${p.period}`,
    compute: (candles, p) => ({
      // Hệ số 10 000 như TradingView, chỉ để số dễ đọc.
      eom: TA.sma(candles.map((c, i) => (i ? (c.volume ? (1e4 * ((c.high + c.low - candles[i - 1].high - candles[i - 1].low) / 2) * (c.high - c.low)) / c.volume : 0) : null)), p.period),
    }),
  });

  I.register({
    id: "klinger",
    name: "Klinger Oscillator",
    short: "KVO",
    desc: "dòng tiền ngắn hạn so với dài hạn; cắt lên Signal là tín hiệu tăng.",
    keywords: "klinger volume oscillator kvo dong tien",
    pane: "own",
    format: "volume",
    params: [int("fast", "Nhanh", "EMA nhanh – số phiên", 34), int("slow", "Chậm", "EMA chậm – số phiên", 55), signalParam(13)],
    plots: [line("kvo", "KVO"), signal],
    levels: [0],
    label: (p) => `KVO ${p.fast} ${p.slow} ${p.signal}`,
    compute(candles, p) {
      const sum = (c) => c.high + c.low + c.close;
      const signed = candles.map((c, i) => (i ? (sum(c) >= sum(candles[i - 1]) ? 1 : -1) * (c.volume || 0) : null));
      const kvo = minus(TA.ema(signed, p.fast), TA.ema(signed, p.slow));
      return { kvo, signal: TA.ema(kvo, p.signal) };
    },
  });

  /* NVI, PVI: chỉ tính phiên khối lượng giảm / tăng so với hôm trước, bắt đầu từ 1000. */
  function volumeIndex(candles, counts) {
    let value = 1000;
    return candles.map((c, i) => {
      if (i && counts(c.volume || 0, candles[i - 1].volume || 0)) value *= c.close / candles[i - 1].close;
      return value;
    });
  }
  I.register({
    id: "nvi",
    name: "Negative Volume Index (NVI)",
    short: "NVI",
    desc: "giá đi đâu vào những phiên vắng, hay coi là dấu chân của tiền lớn; trên trung bình là tốt.",
    keywords: "negative volume index nvi tien lon",
    pane: "own",
    params: [int("ema", "EMA", "Trung bình – số phiên", 255)],
    plots: [line("nvi", "NVI"), line("signal", "Trung bình", ORANGE)],
    label: (p) => `NVI ${p.ema}`,
    compute(candles, p) {
      const nvi = volumeIndex(candles, (now, before) => now < before);
      return { nvi, signal: TA.ema(nvi, p.ema) };
    },
  });

  I.register({
    id: "pvi",
    name: "Positive Volume Index (PVI)",
    short: "PVI",
    desc: "giá đi đâu vào những phiên đông, hay coi là dấu chân của đám đông.",
    keywords: "positive volume index pvi dam dong",
    pane: "own",
    params: [int("ema", "EMA", "Trung bình – số phiên", 255)],
    plots: [line("pvi", "PVI"), line("signal", "Trung bình", ORANGE)],
    label: (p) => `PVI ${p.ema}`,
    compute(candles, p) {
      const pvi = volumeIndex(candles, (now, before) => now > before);
      return { pvi, signal: TA.ema(pvi, p.ema) };
    },
  });

  I.register({
    id: "pvo",
    name: "Percentage Volume Oscillator (PVO)",
    short: "PVO",
    desc: "MACD của khối lượng, tính theo phần trăm; trên 0 là giao dịch đang sôi động hơn.",
    keywords: "percentage volume oscillator pvo macd khoi luong",
    pane: "own",
    precision: 1,
    params: [int("fast", "Nhanh", "EMA nhanh – số phiên", 12), int("slow", "Chậm", "EMA chậm – số phiên", 26), signalParam(9)],
    plots: [columns("hist", "Histogram"), line("pvo", "PVO"), signal],
    label: (p) => `PVO ${p.fast} ${p.slow} ${p.signal}`,
    compute(candles, p) {
      const volume = volumes(candles);
      const pvo = TA.zip((a, b) => (b ? (100 * (a - b)) / b : null), TA.ema(volume, p.fast), TA.ema(volume, p.slow));
      const sig = TA.ema(pvo, p.signal);
      return { pvo, signal: sig, hist: minus(pvo, sig) };
    },
  });

  I.register({
    id: "volume-osc",
    name: "Volume Oscillator",
    short: "VO",
    desc: "khối lượng ngắn hạn cao hay thấp hơn dài hạn bao nhiêu phần trăm.",
    keywords: "volume oscillator vo khoi luong",
    pane: "own",
    precision: 1,
    params: [int("fast", "Nhanh", "EMA nhanh – số phiên", 5), int("slow", "Chậm", "EMA chậm – số phiên", 10)],
    plots: [line("vo", "VO %")],
    levels: [0],
    label: (p) => `VO ${p.fast} ${p.slow}`,
    compute: (candles, p) => ({ vo: TA.zip((a, b) => (b ? (100 * (a - b)) / b : null), TA.ema(volumes(candles), p.fast), TA.ema(volumes(candles), p.slow)) }),
  });

  I.register({
    id: "volume-roc",
    name: "Volume Rate of Change (VROC)",
    short: "VROC",
    desc: "khối lượng đổi bao nhiêu phần trăm so với n phiên trước.",
    keywords: "volume rate of change vroc khoi luong",
    pane: "own",
    precision: 1,
    params: [length(14)],
    plots: [line("vroc", "VROC %")],
    levels: [0],
    label: (p) => `VROC ${p.period}`,
    compute(candles, p) {
      const volume = volumes(candles);
      return { vroc: TA.zip((a, b) => (b ? (100 * (a - b)) / b : null), volume, TA.ref(volume, p.period)) };
    },
  });

  I.register({
    id: "rel-volume",
    name: "Relative Volume (RVOL)",
    short: "RVOL",
    desc: "khối lượng gấp mấy lần trung bình n phiên trước đó; từ 2 lần trở lên là đột biến.",
    keywords: "relative volume rvol khoi luong dot bien",
    pane: "own",
    params: [length(20)],
    plots: [byDay("rvol", "RVOL")],
    levels: [1, 2],
    label: (p) => `RVOL ${p.period}`,
    compute(candles, p) {
      const volume = volumes(candles);
      return { rvol: ratio(volume, TA.ref(TA.sma(volume, p.period), 1)), direction: direction(candles) };
    },
  });

  I.register({
    id: "net-volume",
    name: "Net Volume",
    short: "Net Vol",
    desc: "khối lượng phiên tăng mang dấu cộng, phiên giảm mang dấu trừ.",
    keywords: "net volume khoi luong rong",
    pane: "own",
    format: "volume",
    params: [],
    plots: [columns("net", "Net Volume")],
    label: () => "Net Volume",
    compute(candles) {
      const volume = volumes(candles);
      return { net: change(candles).map((d, i) => (d ? Math.sign(d) * volume[i] : 0)) };
    },
  });

  I.register({
    id: "updown-volume",
    name: "Up / Down Volume Ratio",
    short: "U/D Vol",
    desc: "khối lượng phiên tăng gấp mấy lần phiên giảm; trên 1 là có lực gom (CANSLIM).",
    keywords: "up down volume ratio canslim oneil khoi luong gom",
    pane: "own",
    params: [length(50)],
    plots: [line("ud", "U/D")],
    levels: [1],
    label: (p) => `U/D Vol ${p.period}`,
    compute(candles, p) {
      const volume = volumes(candles);
      const moves = change(candles);
      const part = (sign) => TA.sum(volume.map((v, i) => (i ? (Math.sign(moves[i]) === sign ? v : 0) : null)), p.period);
      return { ud: ratio(part(1), part(-1)) };
    },
  });

  I.register({
    id: "vzo",
    name: "Volume Zone Oscillator (VZO)",
    short: "VZO",
    desc: "khối lượng nghiêng về phiên tăng hay phiên giảm; trên 40 là quá mua, dưới −40 là quá bán.",
    keywords: "volume zone oscillator vzo khoi luong",
    pane: "own",
    precision: 1,
    params: [length(14)],
    plots: [line("vzo", "VZO")],
    levels: [40, 0, -40],
    label: (p) => `VZO ${p.period}`,
    compute(candles, p) {
      const volume = volumes(candles);
      const signed = change(candles).map((d, i) => Math.sign(d) * volume[i]);
      return { vzo: TA.zip((a, b) => (b ? (100 * a) / b : null), TA.ema(signed, p.period), TA.ema(volume, p.period)) };
    },
  });

  I.register({
    id: "williams-ad",
    name: "Williams A/D",
    short: "WAD",
    desc: "tích lũy, phân phối chỉ tính bằng giá; giá lập đỉnh mà đường này không theo là yếu.",
    keywords: "williams accumulation distribution wad tich luy phan phoi",
    pane: "own",
    params: [],
    plots: [line("wad", "WAD")],
    label: () => "WAD",
    compute: (candles) => ({
      wad: total(candles.map((c, i) => {
        const before = i ? candles[i - 1].close : c.close;
        return c.close > before ? c.close - Math.min(c.low, before) : c.close < before ? c.close - Math.max(c.high, before) : 0;
      })),
    }),
  });

  I.register({
    id: "facilitation",
    name: "Market Facilitation Index (BW MFI)",
    short: "BW MFI",
    desc: "một đơn vị khối lượng đẩy giá đi được bao xa; khác với MFI dòng tiền.",
    keywords: "market facilitation index bill williams bw mfi",
    pane: "own",
    format: "volume",
    params: [],
    plots: [byDay("bw", "BW MFI")],
    label: () => "BW MFI",
    compute: (candles) => ({ bw: candles.map((c) => (c.volume ? (1e6 * (c.high - c.low)) / c.volume : null)), direction: direction(candles) }), // mỗi một triệu cổ phiếu
  });

  I.register({
    id: "weis-wave",
    name: "Weis Wave Volume",
    short: "Weis",
    desc: "cộng dồn khối lượng theo từng sóng tăng, sóng giảm (Wyckoff); so sóng nào có nhiều khối lượng hơn.",
    keywords: "weis wave volume wyckoff song khoi luong",
    pane: "own",
    format: "volume",
    params: [int("turn", "Đảo", "Số phiên liên tiếp để đổi sóng", 2, 1, 20)],
    plots: [{ ...columns("wave", "KL sóng"), names: ["sóng tăng", "sóng giảm"], colorBy: "side" }],
    label: (p) => `Weis ${p.turn}`,
    compute(candles, p) {
      const moves = change(candles).map(Math.sign);
      const side = [];
      let [now, run, sum] = [1, 0, 0]; // run: số phiên liên tiếp đi cùng một chiều
      const wave = candles.map((c, i) => {
        run = moves[i] && moves[i] === moves[i - 1] ? run + 1 : moves[i] ? 1 : 0;
        if (moves[i] && moves[i] !== now && run >= p.turn) [now, sum] = [moves[i], 0];
        side.push(now);
        return (sum += c.volume || 0);
      });
      return { wave, side };
    },
  });
})(globalThis.Indicators);
