/* Ulcer Index – UI (10, ngưỡng 5)
 * Dùng để: đo mức sụt giảm so với đỉnh gần nhất, tức mức "đau" của người đang giữ hàng; trên ngưỡng là căng thẳng
 * (nhóm 3: Tâm lý thị trường, 24/12/2026). Đổi nhanh sang 14 phiên: gõ 14 vào ô số phiên.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#16-ulcer-index-ui
 */

(function (I) {
  "use strict";

  I.register({
    id: "ulcer",
    name: "Ulcer Index",
    short: "UI",
    desc: "mức sụt giảm bình quân (%) so với đỉnh N phiên gần nhất: đường đỏ khi vượt ngưỡng (căng thẳng), xanh khi dưới ngưỡng.",
    keywords: "ulcer index ui sut giam drawdown cang thang tam ly",
    pane: "own",
    precision: 4,
    params: [
      { key: "period", short: "n", label: "Số phiên (N)", type: "int", default: 10, min: 1, max: 500 },
      { key: "threshold", short: "ngưỡng", label: "Ngưỡng căng thẳng", type: "number", default: 5, min: 0, max: 100, step: 0.5 },
    ],
    // split: điểm có giá trị > ngưỡng tô color2 (đoạn từ điểm đó tới điểm sau mang màu của điểm đó).
    plots: [{ key: "ui", label: "UI", color: "#1565c0", color2: "#ef5350", names: ["≤ ngưỡng", "> ngưỡng"], split: (p) => p.threshold }],
    levels: (p) => [p.threshold],
    label: (p) => `UI ${p.period}`,

    /* Đỉnh = giá đóng cao nhất N phiên gần nhất, tính cả phiên hiện tại. r = 100 × (đóng − Đỉnh) / Đỉnh tại từng phiên.
     * UI = √(tổng r² của N phiên gần nhất / N). r cần N giá đóng, tổng N giá trị r cần thêm N − 1 phiên: giá trị đầu cần 2N − 1 giá. */
    compute(candles, p) {
      const close = candles.map((c) => c.close);
      const peak = I.TA.highest(close, p.period);
      const squares = close.map((c, i) => (peak[i] ? (100 * (c - peak[i])) / peak[i] : null)).map((r) => (r === null ? null : r * r));
      return { ui: I.TA.sum(squares, p.period).map((s) => (s === null ? null : Math.sqrt(s / p.period))) };
    },
  });
})(globalThis.Indicators);
