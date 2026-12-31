/* Ichimoku Trịnh Phát (9 – 17 – 26 – 26 – 26; 65 – 129)
 * Dùng để: xác định xu hướng và các mức hỗ trợ, kháng cự.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#1-ichimoku-trịnh-phát
 *
 *   Tenkan   = MID(tenkan)                 MID(n) = (Đỉnh cao nhất n phiên + Đáy thấp nhất n phiên) ÷ 2
 *   Kijun    = MID(kijun)
 *   Senkou A = (Tenkan + Kijun) ÷ 2        vẽ tới trước `shift` phiên
 *   Senkou B = MID(senkouB)                vẽ tới trước `shift` phiên
 *   Chikou   = giá đóng cửa                vẽ lùi lại `chikou` phiên
 *   DG65     = MID(dg1), DG129 = MID(dg2)  hỗ trợ / kháng cự trung hạn, dài hạn
 *   Mây Kumo = vùng giữa Senkou A và Senkou B
 */

(function (I) {
  "use strict";

  const { TA } = I;
  // short: nhãn ngắn trên thanh tham số; label: mô tả đầy đủ (hiện khi rê chuột)
  const period = (key, short, label, value) => ({ key, short, label, type: "int", default: value, min: 1, max: 500 });
  const shift = (key, short, label, value) => ({ key, short, label, type: "int", default: value, min: 0, max: 500 });

  /* Câu giải thích khi rê chuột vào đường. */
  const middle = (n) => `Giữa đỉnh cao nhất và đáy thấp nhất của ${n} nến gần nhất.`;
  const cloudEdge = (text, p, ahead) =>
    `${text} Là một mép của mây, vẽ tới trước ${p.shift} nến.` +
    (ahead > 0 ? " Đoạn này tính từ giá đã có, không phải dự báo." : "");
  const dagger = (n) => `${middle(n)} Nằm dưới giá là hỗ trợ, nằm trên giá là kháng cự.`;

  /* Hàm tính thuần: nến → các đường, giá trị đặt tại phiên tính (chưa dịch). */
  function ichimoku(candles, p) {
    const high = candles.map((c) => c.high);
    const low = candles.map((c) => c.low);

    const tenkan = TA.midpoint(high, low, p.tenkan);
    const kijun = TA.midpoint(high, low, p.kijun);
    const senkouA = tenkan.map((t, i) => (t === null || kijun[i] === null ? null : (t + kijun[i]) / 2));

    return {
      tenkan,
      kijun,
      senkouA,
      senkouB: TA.midpoint(high, low, p.senkouB),
      chikou: candles.map((c) => c.close),
      dg1: TA.midpoint(high, low, p.dg1),
      dg2: TA.midpoint(high, low, p.dg2),
    };
  }

  I.register({
    id: "ichimoku",
    // Người dùng yêu cầu 31/12/2026: hai chỉ báo Ichimoku trùng nhau nên nhập làm một, hộp ƒx chỉ còn ichimoku-forecast.js. Bản này là
    // phần tính chung (chỉ báo kia, Tổng hợp, trợ lý AI gọi tới), không tự vẽ nữa; bản lưu cũ có nó được đổi sang ở readList.
    mergedInto: "ichimoku-forecast",
    name: "Ichimoku Trịnh Phát",
    short: "Ichimoku",
    desc: "xác định xu hướng và các mức hỗ trợ, kháng cự.",
    keywords: "tenkan kijun senkou chikou kumo may dg65 dg129",
    pane: "price",
    // Mặc định theo tài liệu: 9 – 17 – 26 – 26 – 26; 65 – 129
    params: [
      period("tenkan", "Tenkan", "Tenkan – số phiên", 9),
      period("kijun", "Kijun", "Kijun – số phiên", 17),
      period("senkouB", "Senkou B", "Senkou B – số phiên", 26),
      shift("shift", "Dịch tới", "Senkou A, B – vẽ tới trước (phiên)", 26),
      shift("chikou", "Dịch lùi", "Chikou – vẽ lùi lại (phiên)", 26),
      period("dg1", "DG trung", "DG trung hạn – số phiên", 65),
      period("dg2", "DG dài", "DG dài hạn – số phiên", 129),
    ],
    // Màu, độ đậm người dùng chọn ngày 22/12/2026, dùng chung cho Ichimoku dự phóng: Tenkan xanh biển, Kijun nâu đỏ, Chikou xanh lá,
    // DG65 vàng, DG129 cam. Tenkan, Kijun, hai dao găm Đậm (weight 3); Chikou đậm nhất (weight 4). Mức đậm: WEIGHTS trong chart-indicators.js.
    plots: [
      { key: "tenkan", label: "Tenkan", color: "#2962ff", weight: 3, note: (p) => middle(p.tenkan) },
      { key: "kijun", label: "Kijun", color: "#b71c1c", weight: 3, note: (p) => middle(p.kijun) },
      {
        key: "chikou",
        label: "Chikou",
        color: "#43a047",
        weight: 4,
        offset: (p) => -p.chikou,
        note: (p) => `Giá đóng cửa của ${p.chikou} nến sau, vẽ lùi về đây để so với giá lúc này.`,
      },
      {
        key: "senkouA",
        label: "Senkou A",
        color: "#a5d6a7",
        offset: (p) => p.shift,
        note: (p, ahead) => cloudEdge("Trung bình của Tenkan và Kijun.", p, ahead),
      },
      {
        key: "senkouB",
        label: "Senkou B",
        color: "#ef9a9a",
        offset: (p) => p.shift,
        note: (p, ahead) => cloudEdge(`Giữa đỉnh cao nhất và đáy thấp nhất của ${p.senkouB} nến.`, p, ahead),
      },
      {
        key: "cloud",
        label: "Mây Kumo",
        type: "cloud",
        upper: "senkouA",
        lower: "senkouB",
        color: "#43a047", // Senkou A trên Senkou B
        color2: "#f44336", // Senkou B trên Senkou A
        offset: (p) => p.shift,
      },
      { key: "dg1", label: (p) => `DG${p.dg1}`, color: "#ffd600", weight: 3, note: (p) => dagger(p.dg1) },
      { key: "dg2", label: (p) => `DG${p.dg2}`, color: "#ff8f00", weight: 3, note: (p) => dagger(p.dg2) },
    ],
    label: (p) => `Ichimoku ${p.tenkan} ${p.kijun} ${p.senkouB} ${p.shift} ${p.chikou} · ${p.dg1} ${p.dg2}`,
    compute: ichimoku,
  });
})(globalThis.Indicators);
