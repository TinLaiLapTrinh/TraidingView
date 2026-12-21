/* Vortex Indicator (14)
 * Dùng để: so lực đi lên (VI+) với lực đi xuống (VI−); VI+ cắt lên VI− là tín hiệu tăng.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#14-vortex-indicator
 *   Lực lên = |H − L hôm qua|;  Lực xuống = |L − H hôm qua|
 *   VI± = tổng n phiên của Lực lên / Lực xuống ÷ tổng n phiên của TR
 */

(function (I) {
  "use strict";

  const { TA } = I;

  function vortex(candles, p) {
    const move = (a, b) => candles.map((c, i) => (i ? Math.abs(c[a] - candles[i - 1][b]) : null));
    const range = TA.sum(TA.trueRange(candles), p.period);
    const over = (values) => TA.sum(values, p.period).map((v, i) => (v === null || !range[i] ? null : v / range[i]));
    return { viPlus: over(move("high", "low")), viMinus: over(move("low", "high")) };
  }

  I.register({
    id: "vortex",
    name: "Vortex Indicator (VI+, VI−)",
    short: "Vortex",
    desc: "so lực đi lên (VI+) với lực đi xuống (VI−); VI+ cắt lên VI− là tín hiệu tăng.",
    keywords: "vortex indicator vi+ vi- xoay chieu xu huong",
    pane: "own",
    paneHeight: 120,
    precision: 2,
    params: [{ key: "period", short: "n", label: "Số phiên (n)", type: "int", default: 14, min: 2, max: 500 }],
    plots: [
      { key: "viPlus", label: "VI+", color: "#2962ff" },
      { key: "viMinus", label: "VI−", color: "#e91e63" },
    ],
    levels: [1],
    label: (p) => `Vortex ${p.period}`,
    compute: vortex,
  });
})(globalThis.Indicators);
