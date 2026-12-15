/* RSI (14)
 * Dùng để: đo sức tăng so với sức giảm; trên 70 là quá mua, dưới 30 là quá bán.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#3-rsi
 */

(function (I) {
  "use strict";

  function rsi(candles, p) {
    return { rsi: I.TA.rsi(candles.map((c) => c.close), p.period) };
  }

  I.register({
    id: "rsi",
    name: "RSI",
    short: "RSI",
    desc: "đo sức tăng so với sức giảm; trên 70 là quá mua, dưới 30 là quá bán.",
    keywords: "relative strength index qua mua qua ban",
    pane: "own",
    paneHeight: 140,
    precision: 1,
    params: [{ key: "period", short: "n", label: "Số phiên (n)", type: "int", default: 14, min: 2, max: 500 }],
    plots: [{ key: "rsi", label: "RSI", color: "#ab47bc" }],
    levels: [70, 30],
    label: (p) => `RSI ${p.period}`,
    compute: rsi,
  });
})(globalThis.Indicators);
