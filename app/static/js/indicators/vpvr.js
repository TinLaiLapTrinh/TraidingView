/* VPVR – Volume Profile Visible Range (24 hàng, Value Area 70%)
 * Dùng để: xem khối lượng tập trung ở vùng giá nào trong đoạn biểu đồ đang xem.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#10-vpvr
 *   Chiều cao 1 hàng = (Giá cao nhất − Giá thấp nhất của đoạn đang xem) ÷ số hàng
 *   Khối lượng mỗi phiên chia đều theo đoạn Đỉnh–Đáy, phần rơi vào hàng nào cộng vào hàng đó
 *   POC = giá giữa của hàng nhiều khối lượng nhất
 *   Value Area: từ hàng POC, lần lượt thêm hàng kề bên (trên hoặc dưới) có khối lượng lớn hơn
 *               đến khi đủ va% tổng khối lượng (bằng nhau → lấy hàng trên). VAH / VAL = mép trên / dưới.
 * Chỉ tính trên các nến đang hiện (scope: "visible"), tính lại mỗi khi kéo / thu phóng biểu đồ.
 */

(function (I) {
  "use strict";

  function vpvr(candles, p) {
    if (!candles.length) return {};
    let max = -Infinity;
    let min = Infinity;
    for (const c of candles) {
      if (c.high > max) max = c.high;
      if (c.low < min) min = c.low;
    }
    const rows = p.rows;
    const step = (max - min) / rows;
    if (!(step > 0)) return {};

    const volume = new Array(rows).fill(0);
    const rowOf = (price) => Math.min(rows - 1, Math.max(0, Math.floor((price - min) / step)));
    for (const c of candles) {
      if (!c.volume) continue;
      const span = c.high - c.low;
      if (span <= 0) {
        volume[rowOf(c.close)] += c.volume;
        continue;
      }
      for (let r = rowOf(c.low); r <= rowOf(c.high); r++) {
        const lo = Math.max(c.low, min + r * step);
        const hi = Math.min(c.high, min + (r + 1) * step);
        if (hi > lo) volume[r] += (c.volume * (hi - lo)) / span;
      }
    }

    const total = volume.reduce((a, b) => a + b, 0);
    let poc = 0;
    for (let r = 1; r < rows; r++) if (volume[r] > volume[poc]) poc = r;
    let lo = poc;
    let hi = poc;
    let acc = volume[poc];
    const target = (total * p.va) / 100;
    while (acc < target && (lo > 0 || hi < rows - 1)) {
      const below = lo > 0 ? volume[lo - 1] : -1;
      const above = hi < rows - 1 ? volume[hi + 1] : -1;
      if (above >= below) acc += volume[++hi];
      else acc += volume[--lo];
    }

    const pocPrice = min + (poc + 0.5) * step;
    const vah = min + (hi + 1) * step;
    const val = min + lo * step;
    return {
      profile: {
        rows: volume.map((v, r) => ({ from: min + r * step, to: min + (r + 1) * step, volume: v, inValueArea: r >= lo && r <= hi })),
        maxVolume: Math.max(...volume),
      },
      lines: {
        levels: [
          { price: pocPrice, label: "POC" },
          { price: vah, label: "VAH", dash: true },
          { price: val, label: "VAL", dash: true },
        ],
      },
      poc: pocPrice,
      vah,
      val,
    };
  }

  I.register({
    id: "vpvr",
    name: "VPVR – Volume Profile",
    short: "VPVR",
    desc: "xem khối lượng tập trung ở vùng giá nào trong đoạn biểu đồ đang xem.",
    keywords: "volume profile visible range khoi luong poc value area vah val",
    pane: "price",
    scope: "visible",
    params: [
      { key: "rows", short: "Hàng", label: "Số hàng giá", type: "int", default: 24, min: 4, max: 200 },
      { key: "va", short: "VA %", label: "Value Area (% tổng khối lượng)", type: "int", default: 70, min: 1, max: 100 },
    ],
    plots: [
      { key: "profile", label: "Khối lượng theo giá", type: "profile", color: "#787b86", color2: "#2962ff" },
      { key: "lines", label: "POC, VAH, VAL", type: "levels", color: "#ef5350" },
    ],
    label: (p) => `VPVR ${p.rows} · ${p.va}%`,
    legend: (out) =>
      out.poc === undefined
        ? []
        : [
            { label: "POC", value: out.poc },
            { label: "VAH", value: out.vah },
            { label: "VAL", value: out.val },
          ],
    compute: vpvr,
  });
})(globalThis.Indicators);
