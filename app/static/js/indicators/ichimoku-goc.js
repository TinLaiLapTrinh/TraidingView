/* Ichimoku (9 – 26 – 52 – 26 – 26)
 * Dùng để: xem xu hướng, hỗ trợ và kháng cự theo bộ số gốc của Ichimoku (Hosoda), cũng là bộ mặc định của TradingView.
 * Người dùng yêu cầu 01/01/2027: thêm riêng cạnh Ichimoku Trịnh Phát (9 – 17 – 26, có dao găm, dự phóng). Bản này chỉ có năm đường và
 * mây, không dao găm, không dự phóng. Công thức dùng chung ichimoku.js nên phải nạp sau file đó.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#1-ichimoku-trịnh-phát
 */

(function (I) {
  "use strict";

  const base = I.get("ichimoku");
  const PERIODS = { tenkan: 9, kijun: 26, senkouB: 52, shift: 26, chikou: 26 };

  I.register({
    id: "ichimoku-goc",
    name: "Ichimoku",
    short: "Ichimoku",
    desc: "xem xu hướng, hỗ trợ và kháng cự theo bộ số gốc 9 – 26 – 52.",
    keywords: "ichimoku kinko hyo tenkan kijun senkou chikou kumo may mac dinh 9 26 52",
    pane: "price",
    params: base.params.filter((p) => p.key in PERIODS).map((p) => ({ ...p, default: PERIODS[p.key] })),
    plots: base.plots.filter((p) => !p.key.startsWith("dg")),
    label: (p) => `Ichimoku ${p.tenkan} ${p.kijun} ${p.senkouB}`,
    compute: (candles, p) => {
      const { dg1, dg2, ...out } = base.compute(candles, { ...p, dg1: 1, dg2: 1 }); // bỏ hai dao găm
      return out;
    },
  });
})(globalThis.Indicators);
