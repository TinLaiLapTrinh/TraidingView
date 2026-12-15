/* Bollinger Bands (20, 2)
 * Dùng để: đo biến động; dải co hẹp thường đi trước một đợt biến động mạnh.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#9-bollinger-bands
 *   Dải giữa = SMA(C, n);  σ = √[Tổng n phiên của (C − Dải giữa)² ÷ n]  (chia n, không phải n − 1)
 *   Dải trên / dưới = Dải giữa ± hệ số × σ
 */

(function (I) {
  "use strict";

  const { TA } = I;

  function bollinger(candles, p) {
    const n = p.period;
    const closes = candles.map((c) => c.close);
    const middle = TA.sma(closes, n);
    const upper = new Array(closes.length).fill(null);
    const lower = new Array(closes.length).fill(null);
    for (let i = n - 1; i < closes.length; i++) {
      if (middle[i] === null) continue;
      let acc = 0;
      for (let k = 0; k < n; k++) acc += (closes[i - k] - middle[i]) ** 2;
      const sigma = Math.sqrt(acc / n);
      upper[i] = middle[i] + p.mult * sigma;
      lower[i] = middle[i] - p.mult * sigma;
    }
    return { middle, upper, lower };
  }

  I.register({
    id: "bollinger",
    name: "Bollinger Bands",
    short: "BB",
    desc: "đo biến động; dải co hẹp thường đi trước một đợt biến động mạnh.",
    keywords: "bollinger bands bb bien dong do lech chuan",
    pane: "price",
    params: [
      { key: "period", short: "n", label: "Số phiên (n)", type: "int", default: 20, min: 2, max: 500 },
      { key: "mult", short: "Hệ số", label: "Hệ số độ lệch chuẩn", type: "number", default: 2, min: 0.1, max: 10, step: 0.1 },
    ],
    plots: [
      { key: "band", label: "Vùng giữa hai dải", type: "cloud", upper: "upper", lower: "lower", color: "#2962ff", alpha: 0.08 },
      { key: "middle", label: "Dải giữa", color: "#ff6d00" },
      { key: "upper", label: "Dải trên", color: "#2962ff" },
      { key: "lower", label: "Dải dưới", color: "#2962ff" },
    ],
    label: (p) => `BB ${p.period} ${p.mult}`,
    compute: bollinger,
  });
})(globalThis.Indicators);
