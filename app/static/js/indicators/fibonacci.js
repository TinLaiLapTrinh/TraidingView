/* Fibonacci thoái lui và mở rộng theo xu hướng
 * Dùng để: tìm vùng giá có thể điều chỉnh về (thoái lui) và mục tiêu giá tiếp theo (mở rộng).
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#12-fibonacci
 *   A = điểm đầu sóng, B = điểm cuối sóng, C = điểm kết thúc nhịp điều chỉnh
 *   Thoái lui: Mức giá = B − Tỷ lệ × (B − A)      Mở rộng: Mức giá = C + Tỷ lệ × (B − A)
 *
 * Tài liệu không nói cách chọn A, B, C. Ở đây tự tìm sóng gần nhất trong `lookback` phiên:
 *   đáy thấp nhất có trước đỉnh cao nhất → sóng tăng: A = đáy, B = đỉnh, C = đáy thấp nhất sau B;
 *   ngược lại → sóng giảm: A = đỉnh, B = đáy, C = đỉnh cao nhất sau B.
 *   B là phiên cuối cùng → chưa có C, chưa vẽ phần mở rộng.
 */

(function (I) {
  "use strict";

  const RETRACE = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
  const EXTEND = [0.618, 1, 1.272, 1.618, 2.618];

  function findWave(candles, lookback) {
    const start = Math.max(0, candles.length - lookback);
    let hi = start;
    let lo = start;
    for (let i = start + 1; i < candles.length; i++) {
      if (candles[i].high > candles[hi].high) hi = i;
      if (candles[i].low < candles[lo].low) lo = i;
    }
    if (hi === lo) return null;
    const up = lo < hi;
    const A = up ? { i: lo, price: candles[lo].low } : { i: hi, price: candles[hi].high };
    const B = up ? { i: hi, price: candles[hi].high } : { i: lo, price: candles[lo].low };
    let C = null;
    for (let i = B.i + 1; i < candles.length; i++) {
      const price = up ? candles[i].low : candles[i].high;
      if (!C || (up ? price < C.price : price > C.price)) C = { i, price };
    }
    return { up, A, B, C };
  }

  function fibonacci(candles, p) {
    const wave = findWave(candles, p.lookback);
    if (!wave) return {};
    const { A, B, C } = wave;
    const range = B.price - A.price;
    const point = (label, pt) => ({ label, time: candles[pt.i].time, price: pt.price });
    return {
      wave,
      retracement: {
        levels: RETRACE.map((r) => ({ price: B.price - r * range, label: String(r), from: candles[A.i].time })),
        points: [point("A", A), point("B", B)],
      },
      extension: C
        ? {
            levels: EXTEND.map((r) => ({ price: C.price + r * range, label: String(r), from: candles[C.i].time })),
            points: [point("C", C)],
          }
        : null,
    };
  }

  I.register({
    id: "fibonacci",
    name: "Fibonacci thoái lui và mở rộng",
    short: "Fibonacci",
    desc: "tìm vùng giá có thể điều chỉnh về (thoái lui) và mục tiêu giá tiếp theo (mở rộng).",
    keywords: "fibonacci fibo thoai lui mo rong retracement extension song",
    pane: "price",
    params: [
      { key: "lookback", short: "Tìm sóng", label: "Tìm sóng trong n phiên gần nhất", type: "int", default: 120, min: 5, max: 5000 },
    ],
    plots: [
      { key: "retracement", label: "Thoái lui", type: "levels", color: "#f5a623" },
      { key: "extension", label: "Mở rộng", type: "levels", color: "#26a69a" },
    ],
    label: (p) => `Fibonacci ${p.lookback}`,
    legend: (out) =>
      out.wave
        ? [
            { label: "A", value: out.wave.A.price },
            { label: "B", value: out.wave.B.price },
            { label: "C", value: out.wave.C ? out.wave.C.price : undefined },
          ]
        : [],
    compute: fibonacci,
  });
})(globalThis.Indicators);
