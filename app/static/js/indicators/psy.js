/* Psychological Line – PSY (12, 75, 25)
 * Dùng để: đo tâm lý thị trường qua tỷ lệ phiên tăng; ≥ 75 là hưng phấn, ≤ 25 là bi quan (nhóm 3: Tâm lý thị trường, 24/12/2026).
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#15-psychological-line-psy
 */

(function (I) {
  "use strict";

  const ok = (v) => typeof v === "number" && Number.isFinite(v);

  I.register({
    id: "psy",
    name: "Psychological Line",
    short: "PSY",
    desc: "tỷ lệ phiên tăng trong N phiên gần nhất (%): từ 75 trở lên là hưng phấn, từ 25 trở xuống là bi quan.",
    keywords: "psy psychological line tam ly thi truong hung phan bi quan",
    pane: "own",
    precision: 2,
    params: [
      { key: "period", short: "n", label: "Số phiên (N)", type: "int", default: 12, min: 1, max: 500 },
      { key: "upper", short: "trên", label: "Ngưỡng trên", type: "number", default: 75, min: 0, max: 100, step: 1 },
      { key: "lower", short: "dưới", label: "Ngưỡng dưới", type: "number", default: 25, min: 0, max: 100, step: 1 },
    ],
    plots: [{ key: "psy", label: "PSY", color: "#1565c0" }],
    levels: (p) => [p.upper, p.lower],
    label: (p) => `PSY ${p.period}`,

    /* Phiên tăng: đóng cửa > đóng cửa phiên trước (đứng giá không tính). PSY = 100 × số phiên tăng trong N phiên / N.
     * Phiên đầu tiên không có phiên trước để so, nên giá trị đầu cần N + 1 giá đóng cửa. */
    compute(candles, p) {
      const close = candles.map((c) => c.close);
      const up = close.map((c, i) => (i > 0 && ok(c) && ok(close[i - 1]) ? (c > close[i - 1] ? 1 : 0) : null));
      return { psy: I.TA.sum(up, p.period).map((s) => (s === null ? null : (100 * s) / p.period)) };
    },
  });
})(globalThis.Indicators);
