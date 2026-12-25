/* SMC: cấu trúc giá (BOS, CHoCH) và order block, để vẽ kiểu FireAnt (người dùng yêu cầu 26/12/2026).
 *
 * Cùng định nghĩa và cùng số với app/services/price_action.py (pivots, structure, _displaced, zones; mục 3 và 6 của
 * docs/price-action-knowledge-base.md); tests/js/smc.test.js và tests/test_price_action.py đối chiếu hai bản. Trang backtest
 * (ichimoku_forecast/mo_phong_backtest.py) vẽ trước, web chưa vẽ.
 *
 * Không nhìn trước tương lai: đỉnh, đáy xoay chỉ biết chắc sau SWING_N nến, nên gọi analyze với nến tới mốc nào thì kết quả chỉ dùng
 * nến tới mốc đó. Ngưỡng là giá trị khởi điểm của file tri thức, chưa kiểm định (đo 25/12/2026: các thiết lập máy dò được chỉ thắng
 * 48–51%), nên đây là mô tả cấu trúc, không phải tín hiệu.
 *
 * Nến: [{ open, high, low, close }] tăng dần theo thời gian.
 */
(function (root) {
  "use strict";

  const SWING_N = 3; // đỉnh xoay: cao hơn 3 nến mỗi bên (mục 3.1), chỉ biết chắc sau 3 nến
  const ATR_N = 14; // ATR Wilder, như wyckoff.atr
  const BODY_ATR = 1.5; // dịch chuyển mạnh: thân nến ≥ 1,5 ATR (mục 6)
  const SUM_ATR = 2.0; // hoặc 3 nến cùng chiều cộng lại ≥ 2 ATR
  const CLOSE_EDGE = 0.25; // và đóng cửa ở 25% cuối biên độ theo chiều dịch chuyển
  const OB_BACK = 5; // order block: nến ngược màu cuối cùng trong 5 nến trước cú dịch chuyển
  const LOOKBACK = 120; // chỉ xét FVG, order block sinh trong 120 nến gần nhất
  const MAX_ZONES = 2; // FVG, order block còn hiệu lực gần nhất mỗi chiều

  const ok = (v) => typeof v === "number" && Number.isFinite(v);

  /* ATR Wilder: TR đầu = cao − thấp, ATR đầu = trung bình n TR đầu, sau đó RMA. Ô chưa đủ n nến là null. */
  function atrOf(c, n = ATR_N) {
    const out = new Array(c.length).fill(null);
    let value = null;
    let sum = 0;
    c.forEach((bar, i) => {
      const prev = i ? c[i - 1].close : null;
      const tr = prev === null ? bar.high - bar.low : Math.max(bar.high - bar.low, Math.abs(bar.high - prev), Math.abs(bar.low - prev));
      if (value === null) {
        sum += tr;
        if (i === n - 1) value = sum / n;
      } else value += (tr - value) / n;
      out[i] = value;
    });
    return out;
  }

  /* Đỉnh, đáy xoay: cao (thấp) nhất so với n nến mỗi bên; bằng nến bên trái vẫn tính để hai đỉnh bằng nhau không mất cả hai. Chỉ trả
   * điểm đã có đủ n nến bên phải. [{ i, price, kind: "H" | "L" }] theo thời gian. */
  function pivots(c, n = SWING_N) {
    const out = [];
    for (let j = n; j < c.length - n; j++) {
      const left = c.slice(j - n, j);
      const right = c.slice(j + 1, j + n + 1);
      if (left.every((x) => c[j].high >= x.high) && right.every((x) => c[j].high > x.high)) out.push({ i: j, price: c[j].high, kind: "H" });
      if (left.every((x) => c[j].low <= x.low) && right.every((x) => c[j].low < x.low)) out.push({ i: j, price: c[j].low, kind: "L" });
    }
    return out;
  }

  /* Cấu trúc: đóng cửa vượt đỉnh xoay gần nhất chưa bị phá là phá lên, thủng đáy xoay gần nhất là phá xuống. kind: "bos" khi cùng
   * chiều xu hướng đang có (tiếp diễn), "choch" khi ngược (đổi tính chất), "first" là lần phá đầu tiên. Đỉnh đáy chỉ dùng từ nến
   * thứ n sau nó. → { trend: 1 | −1 | 0, breaks: [{ i, way, kind, level, pivot }] }; chưa có lần phá nào thì so hai đỉnh, hai đáy. */
  function structure(c, swings, n = SWING_N) {
    const ready = new Map();
    for (const p of swings) ready.set(p.i + n, [...(ready.get(p.i + n) || []), p]);
    const last = { H: null, L: null };
    const broken = new Set();
    let trend = 0;
    const breaks = [];
    c.forEach((bar, k) => {
      for (const p of ready.get(k) || []) last[p.kind] = p;
      for (const [kind, way] of [["H", 1], ["L", -1]]) {
        const p = last[kind];
        if (!p || broken.has(p.i) || (bar.close - p.price) * way <= 0) continue;
        broken.add(p.i);
        breaks.push({ i: k, way, kind: trend === way ? "bos" : trend === -way ? "choch" : "first", level: p.price, pivot: p.i });
        trend = way;
      }
    });
    if (!breaks.length) {
      const highs = swings.filter((p) => p.kind === "H").slice(-2).map((p) => p.price);
      const lows = swings.filter((p) => p.kind === "L").slice(-2).map((p) => p.price);
      if (highs.length === 2 && lows.length === 2) trend = highs[1] > highs[0] && lows[1] > lows[0] ? 1 : highs[1] < highs[0] && lows[1] < lows[0] ? -1 : 0;
    }
    return { trend, breaks };
  }

  /* Nến k là dịch chuyển mạnh theo chiều way: thân ≥ 1,5 ATR (ATR của nến trước) hoặc 3 nến tới k cộng lại ≥ 2 ATR, và đóng cửa ở
   * 25% cuối biên độ theo chiều đó. */
  function displaced(c, atrs, k, way) {
    if (k < 1 || !ok(atrs[k - 1])) return false;
    const { open, high, low, close } = c[k];
    if (high <= low) return false;
    const pos = (close - low) / (high - low);
    if (way > 0 ? pos < 1 - CLOSE_EDGE : pos > CLOSE_EDGE) return false;
    if ((close - open) * way >= BODY_ATR * atrs[k - 1]) return true;
    return k >= 3 && ok(atrs[k - 3]) && (close - c[k - 2].open) * way >= SUM_ATR * atrs[k - 3];
  }

  /* FVG và order block sinh từ cú phá cấu trúc có dịch chuyển mạnh, còn hiệu lực ở nến cuối. Order block chiều tăng: nến giảm cuối
   * cùng trong 5 nến trước cú dịch chuyển, vùng = biên độ nến đó, hết hiệu lực khi đóng cửa dưới đáy nến; FVG chiều tăng: [đỉnh nến
   * trước, đáy nến sau] của nến dịch chuyển, hết khi đóng cửa dưới đỉnh nến trước. Chiều giảm phản chiếu.
   * → [{ kind: "OB" | "FVG", way, low, high, i }], gần nhất trước, tối đa MAX_ZONES mỗi loại mỗi chiều. */
  function zones(c, atrs, struct) {
    const t = c.length - 1;
    const found = [];
    for (const { i: k, way } of struct.breaks) {
      if (k < t - LOOKBACK) continue;
      let m = -1;
      for (let x = Math.max(1, k - 2); x <= k && m < 0; x++) if (displaced(c, atrs, x, way)) m = x;
      if (m < 0) continue; // phá cấu trúc không kèm dịch chuyển mạnh: không có dấu chân giá đáng xét
      if (m + 1 <= t) {
        const [before, after] = [c[m - 1], c[m + 1]];
        const [low, high] = way > 0 ? [before.high, after.low] : [after.high, before.low];
        if (high > low) found.push({ kind: "FVG", way, low, high, i: m });
      }
      for (let j = m - 1; j > Math.max(-1, m - 1 - OB_BACK); j--) {
        if ((c[j].close - c[j].open) * way < 0) {
          found.push({ kind: "OB", way, low: c[j].low, high: c[j].high, i: j });
          break;
        }
      }
    }
    const alive = found.filter((z) => {
      const edge = z.way > 0 ? z.low : z.high;
      for (let k = z.i + (z.kind === "FVG" ? 2 : 1); k <= t; k++) if ((c[k].close - edge) * z.way < 0) return false;
      return true;
    });
    const out = [];
    const seen = new Set();
    for (const z of [...alive].sort((a, b) => b.i - a.i)) {
      const same = out.filter((x) => x.kind === z.kind && x.way === z.way).length;
      if (same < MAX_ZONES && !seen.has(`${z.kind}:${z.i}`)) {
        out.push(z);
        seen.add(`${z.kind}:${z.i}`);
      }
    }
    return out;
  }

  /* Mọi thứ cần vẽ ở nến cuối: { trend, breaks, zones }. */
  function analyze(c) {
    const atrs = atrOf(c);
    const struct = structure(c, pivots(c));
    return { ...struct, zones: zones(c, atrs, struct) };
  }

  root.SMC = { SWING_N, atrOf, pivots, structure, displaced, zones, analyze };
  if (typeof module !== "undefined" && module.exports) module.exports = root.SMC;
})(typeof globalThis !== "undefined" ? globalThis : this);
