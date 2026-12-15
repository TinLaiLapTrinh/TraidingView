/* Correlation Coefficient (20)
 * Dùng để: đo hai mã (ví dụ cổ phiếu X và VN-Index Y) có đi cùng chiều không. Kết quả từ −1 đến 1:
 *          gần 1 là cùng chiều, gần −1 là ngược chiều, gần 0 là không liên quan.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#11-correlation-coefficient
 *   a = X − trung bình n phiên của X;  b = Y − trung bình n phiên của Y  (trung bình tại hôm nay)
 *   r = Tổng n phiên của (a × b) ÷ √(Tổng n phiên của a² × Tổng n phiên của b²)
 * X = giá đóng cửa mã đang xem, Y = giá đóng cửa mã so sánh (tải thêm, ghép theo phiên).
 */

(function (I) {
  "use strict";

  function correlation(candles, p, ctx) {
    const n = p.period;
    const x = candles.map((c) => c.close);
    const y = ctx ? ctx.closes(p.symbol) : null;
    const r = new Array(x.length).fill(null);
    if (!y) return { r };

    for (let i = n - 1; i < x.length; i++) {
      let sx = 0;
      let sy = 0;
      let ok = true;
      for (let k = 0; k < n; k++) {
        if (y[i - k] === null) { ok = false; break; }
        sx += x[i - k];
        sy += y[i - k];
      }
      if (!ok) continue;
      const mx = sx / n;
      const my = sy / n;
      let sab = 0;
      let saa = 0;
      let sbb = 0;
      for (let k = 0; k < n; k++) {
        const a = x[i - k] - mx;
        const b = y[i - k] - my;
        sab += a * b;
        saa += a * a;
        sbb += b * b;
      }
      r[i] = saa && sbb ? sab / Math.sqrt(saa * sbb) : null;
    }
    return { r };
  }

  I.register({
    id: "correlation",
    name: "Correlation Coefficient",
    short: "Tương quan",
    desc: "đo hai mã (ví dụ cổ phiếu và VN-Index) có đi cùng chiều không; gần 1 cùng chiều, gần −1 ngược chiều.",
    keywords: "correlation coefficient he so tuong quan vnindex cung chieu",
    pane: "own",
    paneHeight: 110,
    needs: (p) => [p.symbol],
    params: [
      { key: "symbol", short: "So với", label: "Mã so sánh (SÀN:MÃ, ví dụ HOSE:VNINDEX)", type: "symbol", default: "HOSE:VNINDEX" },
      { key: "period", short: "n", label: "Số phiên (n)", type: "int", default: 20, min: 2, max: 500 },
    ],
    plots: [{ key: "r", label: "r", color: "#2962ff" }],
    levels: [0],
    label: (p) => `Tương quan ${p.symbol} ${p.period}`,
    compute: correlation,
  });
})(globalThis.Indicators);
