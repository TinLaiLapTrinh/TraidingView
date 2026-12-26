/* Moving Average (SMA, EMA, WMA, RMA) của giá đóng cửa.
 * Dùng để: làm mượt giá, nhìn xu hướng. n là số phiên (ví dụ 20, 50, 200).
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#2-moving-average
 */

(function (I) {
  "use strict";

  const TYPES = ["SMA", "EMA", "WMA", "RMA"];

  function movingAverage(candles, p) {
    const closes = candles.map((c) => c.close);
    return { ma: I.TA[p.type.toLowerCase()](closes, p.period) };
  }

  I.register({
    id: "ma",
    name: "Moving Average",
    short: "MA",
    desc: "làm mượt giá, nhìn xu hướng (SMA, EMA, WMA, RMA).",
    keywords: "duong trung binh moving average sma ema wma rma",
    pane: "price",
    params: [
      { key: "type", short: "Loại", label: "Loại đường trung bình", type: "select", default: "SMA", options: TYPES },
      { key: "period", short: "n", label: "Số phiên (n)", type: "int", default: 10, min: 1, max: 1000 }, // 10 theo yêu cầu người dùng 24/12/2026 (trước là 20)
    ],
    plots: [{ key: "ma", label: (p) => `${p.type} ${p.period}`, color: "#f5a623" }],
    label: (p) => `${p.type} ${p.period}`,
    compute: movingAverage,
  });
})(globalThis.Indicators);
