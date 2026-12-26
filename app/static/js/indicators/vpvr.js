/* VPVR – Volume Profile Visible Range (24 hàng, Value Area 70%)
 * Dùng để: xem khối lượng tập trung ở vùng giá nào trong đoạn biểu đồ đang xem.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#10-vpvr
 *   Chiều cao 1 hàng = (Giá cao nhất − Giá thấp nhất của đoạn đang xem) ÷ số hàng
 *   Khối lượng mỗi phiên chia đều theo đoạn Đỉnh–Đáy, phần rơi vào hàng nào cộng vào hàng đó
 *   Mua / bán: khối lượng của phiên tăng (C ≥ O, như cột Khối lượng) tính là mua, phiên giảm tính là bán
 *   POC = giá giữa của hàng nhiều khối lượng nhất
 *   Value Area: từ hàng POC, lần lượt thêm hàng kề bên (trên hoặc dưới) có khối lượng lớn hơn
 *               đến khi đủ va% tổng khối lượng (bằng nhau → lấy hàng trên). VAH / VAL = mép trên / dưới.
 * Chỉ tính trên các nến đang hiện (scope: "visible"), tính lại mỗi khi kéo / thu phóng biểu đồ.
 * Hình (người dùng chọn ngày 22/12/2026): mỗi hàng là phần mua xanh biển bám mép, nối tiếp phần bán vàng; hàng trong Value Area rõ
 * hơn hàng ngoài (PROFILE_ALPHA trong chart-indicators.js). POC nét liền đỏ tươi hơn màu nến giảm một chút, đậm hơn (bold); VAH, VAL
 * nét đứt mảnh. Tham số Vị trí: hồ sơ bám mép phải hay trái của khung.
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
    const buy = new Array(rows).fill(0);
    const sell = new Array(rows).fill(0);
    const rowOf = (price) => Math.min(rows - 1, Math.max(0, Math.floor((price - min) / step)));
    for (const c of candles) {
      if (!c.volume) continue;
      const bucket = c.close >= c.open ? buy : sell;
      const add = (r, v) => {
        volume[r] += v;
        bucket[r] += v;
      };
      const span = c.high - c.low;
      if (span <= 0) {
        add(rowOf(c.close), c.volume);
        continue;
      }
      for (let r = rowOf(c.low); r <= rowOf(c.high); r++) {
        const lo = Math.max(c.low, min + r * step);
        const hi = Math.min(c.high, min + (r + 1) * step);
        if (hi > lo) add(r, (c.volume * (hi - lo)) / span);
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
        rows: volume.map((v, r) => ({ from: min + r * step, to: min + (r + 1) * step, volume: v, buy: buy[r], sell: sell[r], inValueArea: r >= lo && r <= hi })),
        maxVolume: Math.max(...volume),
        left: p.side === "Trái", // bám mép trái thay vì mép phải
      },
      lines: {
        levels: [
          { price: pocPrice, label: "POC", bold: true }, // mức nhiều khối lượng nhất: nét liền, đậm hơn VAH / VAL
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
      { key: "side", short: "Vị trí", label: "Vị trí hồ sơ khối lượng (bám mép nào của khung)", type: "select", default: "Phải", options: ["Phải", "Trái"] },
    ],
    plots: [
      { key: "profile", label: "Khối lượng theo giá", type: "profile", color: "#2962ff", color2: "#fdd835", names: ["mua", "bán"] },
      // Đỏ tươi hơn màu nến giảm (#ef5350) một chút để đường POC nổi trên nến
      { key: "lines", label: "POC, VAH, VAL", type: "levels", color: "#ff3b3b" },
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
