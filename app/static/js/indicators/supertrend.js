/* SuperTrend (10, 3)
 * Dùng để: xác định xu hướng và đặt mức dừng lỗ động.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#8-supertrend
 *   Giá giữa = (H + L) ÷ 2;  ATR = RMA(TR, n)
 *   Dải trên = Giá giữa + hệ số × ATR, chỉ được hạ xuống (trừ khi C hôm qua đã vượt lên trên nó)
 *   Dải dưới = Giá giữa − hệ số × ATR, chỉ được nâng lên (trừ khi C hôm qua đã thủng xuống dưới nó)
 *   Đang giảm và C > Dải trên → tăng;  đang tăng và C < Dải dưới → giảm
 *   SuperTrend = Dải dưới khi tăng, Dải trên khi giảm
 *   Phiên đầu tiên có ATR coi là xu hướng giảm (như TradingView) – tài liệu không nêu.
 */

(function (I) {
  "use strict";

  const { TA } = I;

  function supertrend(candles, p) {
    const len = candles.length;
    const atr = TA.rma(TA.trueRange(candles), p.period);
    const up = new Array(len).fill(null);
    const down = new Array(len).fill(null);
    const trend = new Array(len).fill(null); // 1 = tăng, −1 = giảm

    let upper = null;
    let lower = null;
    let dir = 0;
    for (let i = 1; i < len; i++) {
      if (atr[i] === null) continue;
      const c = candles[i];
      const mid = (c.high + c.low) / 2;
      const basicUpper = mid + p.factor * atr[i];
      const basicLower = mid - p.factor * atr[i];
      const prevClose = candles[i - 1].close;

      upper = upper === null || basicUpper < upper || prevClose > upper ? basicUpper : upper;
      lower = lower === null || basicLower > lower || prevClose < lower ? basicLower : lower;

      if (dir === 0) dir = -1;
      else if (dir === -1 && c.close > upper) dir = 1;
      else if (dir === 1 && c.close < lower) dir = -1;

      trend[i] = dir;
      if (dir === 1) up[i] = lower;
      else down[i] = upper;
    }
    return { up, down, trend };
  }

  I.register({
    id: "supertrend",
    name: "SuperTrend",
    short: "SuperTrend",
    desc: "xác định xu hướng và đặt mức dừng lỗ động.",
    keywords: "super trend atr dung lo xu huong",
    pane: "price",
    params: [
      { key: "period", short: "ATR", label: "ATR – số phiên", type: "int", default: 10, min: 1, max: 500 },
      { key: "factor", short: "Hệ số", label: "Hệ số nhân ATR", type: "number", default: 3, min: 0.1, max: 50, step: 0.1 },
    ],
    plots: [
      { key: "up", label: "Xu hướng tăng", color: "#26a69a", width: 2, gaps: true },
      { key: "down", label: "Xu hướng giảm", color: "#ef5350", width: 2, gaps: true },
    ],
    label: (p) => `SuperTrend ${p.period} ${p.factor}`,
    compute: supertrend,
  });
})(globalThis.Indicators);
