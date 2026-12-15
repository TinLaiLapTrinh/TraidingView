/* DMI (14): DI+, DI−, DX
 * Dùng để: so phe mua (DI+) với phe bán (DI−); DX cho biết một phe áp đảo mạnh đến đâu.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#6-dmi
 *   Lực lên = H − H hôm qua;  Lực xuống = L hôm qua − L
 *   +DM = Lực lên nếu Lực lên > Lực xuống và > 0, ngược lại 0;  −DM tương tự
 *   DI± = 100 × RMA(±DM, n) ÷ RMA(TR, n);  DX = 100 × |DI+ − DI−| ÷ (DI+ + DI−)
 */

(function (I) {
  "use strict";

  const { TA } = I;

  function dmi(candles, p) {
    const len = candles.length;
    const plusDM = new Array(len).fill(null);
    const minusDM = new Array(len).fill(null);
    for (let i = 1; i < len; i++) {
      const up = candles[i].high - candles[i - 1].high;
      const down = candles[i - 1].low - candles[i].low;
      plusDM[i] = up > down && up > 0 ? up : 0;
      minusDM[i] = down > up && down > 0 ? down : 0;
    }
    const atr = TA.rma(TA.trueRange(candles), p.period);
    const smPlus = TA.rma(plusDM, p.period);
    const smMinus = TA.rma(minusDM, p.period);

    const di = (sm) => atr.map((a, i) => (a && sm[i] !== null ? (100 * sm[i]) / a : null));
    const diPlus = di(smPlus);
    const diMinus = di(smMinus);
    const dx = diPlus.map((d, i) => {
      if (d === null || diMinus[i] === null) return null;
      const total = d + diMinus[i];
      return total === 0 ? 0 : (100 * Math.abs(d - diMinus[i])) / total;
    });
    return { diPlus, diMinus, dx };
  }

  I.register({
    id: "dmi",
    name: "DMI (DI+, DI−, DX)",
    short: "DMI",
    desc: "so phe mua (DI+) với phe bán (DI−); DX cho biết một phe áp đảo mạnh đến đâu.",
    keywords: "directional movement index di+ di- dx adx phe mua ban",
    pane: "own",
    paneHeight: 130,
    params: [{ key: "period", short: "n", label: "Số phiên (n)", type: "int", default: 14, min: 1, max: 500 }],
    plots: [
      { key: "diPlus", label: "DI+", color: "#2962ff" },
      { key: "diMinus", label: "DI−", color: "#ff6d00" },
      { key: "dx", label: "DX", color: "#f50057" },
    ],
    label: (p) => `DMI ${p.period}`,
    compute: dmi,
  });
})(globalThis.Indicators);
