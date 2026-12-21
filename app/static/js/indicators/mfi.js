/* MFI (14)
 * Dùng để: như RSI nhưng tính cả khối lượng; trên 80 là quá mua, dưới 20 là quá bán.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#13-mfi
 *   Giá điển hình TP = (H + L + C) ÷ 3;  Dòng tiền = TP × V
 *   Dòng tiền vào = tổng n phiên của Dòng tiền ở các phiên TP tăng;  Dòng tiền ra = ở các phiên TP giảm
 *   MFI = 100 × Dòng tiền vào ÷ (Dòng tiền vào + Dòng tiền ra);  cả hai bằng 0 → null
 */

(function (I) {
  "use strict";

  function mfi(candles, p) {
    const n = p.period;
    const typical = candles.map((c) => (c.high + c.low + c.close) / 3);
    const flow = candles.map((c, i) => typical[i] * (c.volume || 0));
    const way = typical.map((v, i) => (i ? Math.sign(v - typical[i - 1]) : 0)); // TP không đổi thì không tính vào bên nào
    const out = new Array(candles.length).fill(null);
    for (let i = n; i < candles.length; i++) {
      let up = 0;
      let down = 0;
      for (let k = i - n + 1; k <= i; k++) {
        if (way[k] > 0) up += flow[k];
        else if (way[k] < 0) down += flow[k];
      }
      out[i] = up + down ? (100 * up) / (up + down) : null;
    }
    return { mfi: out };
  }

  I.register({
    id: "mfi",
    name: "MFI – Money Flow Index",
    short: "MFI",
    desc: "như RSI nhưng tính cả khối lượng; trên 80 là quá mua, dưới 20 là quá bán.",
    keywords: "money flow index dong tien khoi luong qua mua qua ban",
    pane: "own",
    paneHeight: 140,
    precision: 1,
    params: [{ key: "period", short: "n", label: "Số phiên (n)", type: "int", default: 14, min: 1, max: 500 }],
    plots: [{ key: "mfi", label: "MFI", color: "#26a69a" }],
    levels: [80, 20],
    label: (p) => `MFI ${p.period}`,
    compute: mfi,
  });
})(globalThis.Indicators);
