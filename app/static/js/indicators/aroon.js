/* Aroon (14)
 * Dùng để: xem đỉnh, đáy gần nhất cách đây bao lâu; số càng gần 100 thì xu hướng đó càng mạnh.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#5-aroon
 *   Aroon Up   = 100 × (n − Số phiên kể từ đỉnh cao nhất) ÷ n
 *   Aroon Down = 100 × (n − Số phiên kể từ đáy thấp nhất) ÷ n
 *   Đỉnh, đáy tìm trong hôm nay và n phiên trước (n + 1 phiên). Nhiều phiên bằng nhau → lấy phiên gần nhất.
 */

(function (I) {
  "use strict";

  function aroon(candles, p) {
    const n = p.period;
    const up = new Array(candles.length).fill(null);
    const down = new Array(candles.length).fill(null);
    for (let i = n; i < candles.length; i++) {
      let hi = i;
      let lo = i;
      for (let k = i - 1; k >= i - n; k--) {
        if (candles[k].high > candles[hi].high) hi = k;
        if (candles[k].low < candles[lo].low) lo = k;
      }
      up[i] = (100 * (n - (i - hi))) / n;
      down[i] = (100 * (n - (i - lo))) / n;
    }
    return { up, down };
  }

  I.register({
    id: "aroon",
    name: "Aroon",
    short: "Aroon",
    desc: "xem đỉnh, đáy gần nhất cách đây bao lâu; số càng gần 100 thì xu hướng đó càng mạnh.",
    keywords: "aroon up down xu huong dinh day",
    pane: "own",
    paneHeight: 120,
    params: [{ key: "period", short: "n", label: "Số phiên (n)", type: "int", default: 14, min: 1, max: 500 }],
    plots: [
      { key: "up", label: "Aroon Up", color: "#ff6d00" },
      { key: "down", label: "Aroon Down", color: "#2962ff" },
    ],
    label: (p) => `Aroon ${p.period}`,
    compute: aroon,
  });
})(globalThis.Indicators);
