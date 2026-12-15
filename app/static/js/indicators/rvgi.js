/* RVGI (10)
 * Dùng để: đo "sức sống" của xu hướng – xu hướng tăng thường đóng cửa cao hơn mở cửa.
 *          RVGI cắt lên Signal là tín hiệu tăng.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#7-rvgi
 *   Thân nến làm mượt = SWMA4(C − O);  Biên độ làm mượt = SWMA4(H − L)
 *   RVGI = Tổng n phiên của Thân ÷ Tổng n phiên của Biên độ;  Signal = SWMA4(RVGI)
 */

(function (I) {
  "use strict";

  const { TA } = I;

  function rvgi(candles, p) {
    const body = TA.sum(TA.swma4(candles.map((c) => c.close - c.open)), p.period);
    const range = TA.sum(TA.swma4(candles.map((c) => c.high - c.low)), p.period);
    const line = body.map((b, i) => (b === null || !range[i] ? null : b / range[i]));
    return { rvgi: line, signal: TA.swma4(line) };
  }

  I.register({
    id: "rvgi",
    name: "RVGI",
    short: "RVGI",
    desc: "đo \"sức sống\" của xu hướng; RVGI cắt lên Signal là tín hiệu tăng.",
    keywords: "relative vigor index suc song xu huong",
    pane: "own",
    paneHeight: 120,
    precision: 3,
    params: [{ key: "period", short: "n", label: "Số phiên (n)", type: "int", default: 10, min: 1, max: 500 }],
    plots: [
      { key: "rvgi", label: "RVGI", color: "#26a69a" },
      { key: "signal", label: "Signal", color: "#ef5350" },
    ],
    levels: [0],
    label: (p) => `RVGI ${p.period}`,
    compute: rvgi,
  });
})(globalThis.Indicators);
