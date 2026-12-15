/* MACD (12, 26, 9)
 * Dùng để: đo động lượng; MACD cắt lên Signal là tín hiệu tăng.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#4-macd
 *   MACD = EMA(C, nhanh) − EMA(C, chậm);  Signal = EMA(MACD, signal);  Histogram = MACD − Signal
 */

(function (I) {
  "use strict";

  const { TA } = I;

  function macd(candles, p) {
    const closes = candles.map((c) => c.close);
    const fast = TA.ema(closes, p.fast);
    const slow = TA.ema(closes, p.slow);
    const line = fast.map((f, i) => (f === null || slow[i] === null ? null : f - slow[i]));
    const signal = TA.ema(line, p.signal);
    const hist = line.map((m, i) => (m === null || signal[i] === null ? null : m - signal[i]));
    return { macd: line, signal, hist };
  }

  I.register({
    id: "macd",
    name: "MACD",
    short: "MACD",
    desc: "đo động lượng; MACD cắt lên Signal là tín hiệu tăng.",
    keywords: "dong luong moving average convergence divergence histogram",
    pane: "own",
    paneHeight: 140,
    params: [
      { key: "fast", short: "Nhanh", label: "EMA nhanh (phiên)", type: "int", default: 12, min: 1, max: 500 },
      { key: "slow", short: "Chậm", label: "EMA chậm (phiên)", type: "int", default: 26, min: 1, max: 500 },
      { key: "signal", short: "Signal", label: "Signal – EMA của MACD (phiên)", type: "int", default: 9, min: 1, max: 500 },
    ],
    plots: [
      { key: "hist", label: "Histogram", type: "histogram", color: "#26a69a", color2: "#ef5350" },
      { key: "macd", label: "MACD", color: "#2962ff" },
      { key: "signal", label: "Signal", color: "#ff6d00" },
    ],
    label: (p) => `MACD ${p.fast} ${p.slow} ${p.signal}`,
    compute: macd,
  });
})(globalThis.Indicators);
