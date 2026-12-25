/* Tổng hợp hướng giá: phần gộp phương pháp của Ichimoku dự phóng (không phải chỉ báo riêng, không có trong hộp ƒx)
 * Dùng để: gom các phương pháp người dùng đang dùng thành một hướng nghiêng, kèm đường giá ước tính giữa vùng vận động
 *          và một ô nhỏ ghi vài ý chính. Để tham khảo, không phải tín hiệu mua bán.
 * Người dùng yêu cầu 25/12/2026: bỏ chỉ báo "Tổng hợp" khỏi ƒx, gộp vào Dự phóng giá. Ichimoku dự phóng (ichimoku-forecast.js) gọi
 *   TongHop.outlook ở cuối compute khi đang vẽ trên biểu đồ (có ctx.closes), dùng luôn kịch bản và vùng 80% nó vừa tính.
 *   Dự phóng cũ, test, backtest không có ctx.closes nên bỏ qua phần này.
 *
 * Cách gộp (người dùng chọn 25/12/2026): mọi phương pháp ngang hàng, riêng Ichimoku được tin hơn nên tính gấp đôi.
 *   Mỗi phương pháp một phiếu +1 (tăng), −1 (giảm) hoặc 0:
 *   - Ichimoku dự phóng (×2): hướng của vùng đích có xác suất cao nhất (đếm nến: nến cũ rơi khỏi cửa sổ làm Tenkan, Kijun đổi).
 *   - Wyckoff: 7 dấu hiệu khối lượng / biên độ / nền giá (như wyckoff.py), tổng |s| ≥ 4 mới tính phiếu.
 *   - Price Action (docs/price-action-knowledge-base.md): thiết lập LQ-3, LQ-2, LQ-5, LQ-1 theo thứ tự ưu tiên, không có thì theo cấu trúc.
 *   - Fibonacci: giá đang thoái lui 38,2–78,6% sóng 2 ATR gần nhất thì theo chiều sóng, lùi quá 100% thì ngược chiều.
 *   - 6 nhóm chỉ báo của người dùng (groups.js): mỗi nhóm cộng dấu các chỉ báo trong nhóm, phiếu theo đa số nhóm.
 *   - Dòng tiền: CMF 20 phiên và tỉ lệ KL phiên tăng / phiên giảm.
 *   Tổng = 2 × Ichimoku + 5 phiếu còn lại (−7 tới +7); tổng 0 thì theo Ichimoku.
 *
 * Vùng vận động: khoảng chứa 8/10 kịch bản của Ichimoku dự phóng ở từng nến (plot priceRange của nó).
 * Đường giá ước tính: giữa vùng vận động ở từng nến. Mũi tên: từ giá hiện tại tới vùng đích Ichimoku phía hướng gộp.
 *
 * Đo trên 120 mã thanh khoản, khung Ngày, mỗi phiên một mẫu từ 01/2020 tới 12/2026 (193 nghìn mẫu, script nghiên cứu ngoài repo):
 *   hướng gộp đúng chiều 49–50% ở cả 5, 10, 15, 20 phiên, không hơn tung đồng xu; phiên nhiều phiếu đồng thuận cũng vậy.
 *   Vùng vận động chứa giá thật 79–80% số lần, là con số duy nhất khớp với lời hứa của nó.
 *   Giữa vùng vận động cách giá thật trong ±3%: 49, 36, 29, 25 lần trên 100 sau 5, 10, 15, 20 phiên (bằng đoán "giá đứng yên").
 * Vì vậy chữ trên biểu đồ chỉ nói "nghiêng", hành động chỉ ghi dạng điều kiện theo dõi.
 *
 * Dòng "Học máy" (hoc-may.js, người dùng yêu cầu 25/12/2026): mô hình học từ quá khứ trả lời "10 phiên tới chạm +1 ATR hay −1 ATR
 *   trước". Chỉ nghiêng khi mô hình ở nhóm tin cao (5% phiên tự tin nhất, đo ngoài mẫu đúng khoảng 60/100); còn lại ghi chưa đủ tự
 *   tin. Chỉ tính ở khung Ngày cho cổ phiếu Việt Nam đủ thanh khoản như lúc học. Số đo lấy từ hoc-may-model.js.
 */

(function (I) {
  "use strict";

  const TA = globalThis.TA;
  const ok = (v) => typeof v === "number" && Number.isFinite(v);
  const sign = (v) => (v > 0 ? 1 : v < 0 ? -1 : 0);
  const cmp = (a, b) => (ok(a) && ok(b) ? sign(a - b) : 0); // dấu của a − b; thiếu số thì 0
  const arrow = (way) => (way > 0 ? "▲" : way < 0 ? "▼" : "–");

  const MIN_BARS = 260; // MA200 cộng 60 phiên nền giá của Wyckoff
  // Phiếu chỉ cần phiên cuối: tính trên 600 nến gần nhất (MA200 + 1 năm Wyckoff + phần làm nóng RSI, MACD), nhanh gấp mấy lần
  // tính cả chuỗi 14 năm mà phiếu không đổi. Ichimoku dự phóng bên trong vẫn tính trên cả chuỗi, như khi bật chỉ báo đó.
  const VOTE_BARS = 600;
  const MARKET = "HOSE:VNINDEX";
  const ICHIMOKU_WEIGHT = 2; // người dùng chọn: tin Ichimoku hơn
  const WYCKOFF_WINDOW = 250; // một năm giao dịch, như wyckoff.py
  const ZIGZAG_ATR = 2; // sóng Wyckoff: đảo chiều từ 2 ATR, như wyckoff.py swings()
  const WYCKOFF_STRONG = 4; // tổng 7 dấu hiệu từ ±4 mới tính phiếu (đo 2023–2026: khoảng 7% số phiên)
  const VOL_AVG = 20; // KL trung bình 20 phiên trước đó
  const BIG_VOL = 1.5; // nến KL lớn: ≥ 1,5 lần TB20
  const SWING_N = 3; // đỉnh/đáy xoay của Price Action: 3 nến mỗi bên
  const DISPLACE_BODY = 1.5; // nến dịch chuyển: thân ≥ 1,5 ATR, hoặc 3 nến cộng lại ≥ 2 ATR
  const DISPLACE_SUM = 2;
  const CLOSE_EDGE = 0.25; // ...và đóng cửa trong 25% sát mép theo chiều đi
  const BREAK_ATR = 0.25; // LQ-2: đóng cửa vượt mức từ 0,25 ATR
  const SQUEEZE = 0.7; // LQ-5: biên độ TB 5 phiên ≤ 0,7 ATR là nén
  const FIB_FROM = 0.382; // vùng thoái lui Fibonacci theo chiều sóng
  const FIB_TO = 0.786;
  const POC_BARS = 120; // VPVR của nhóm chỉ báo: 120 phiên, 50 mức giá
  const POC_ROWS = 50;
  const FLOW_DAYS = 20;
  const CMF_EDGE = 0.05;
  const UPDOWN_EDGE = 1.2;
  const MARKET_MA = 50; // VNINDEX trên MA50 và MA50 cao hơn 10 phiên trước: thị trường tăng
  const MARKET_SLOPE = 10;
  const ML_MIN_VALUE = 5e9; // đồng/phiên, trung bình 20 phiên: học máy chỉ học các phiên từ mức này (hoc_may/dac_trung.js)
  const VN_OFFSET = 7 * 3600; // giờ Việt Nam so với UTC
  const SESSION_END = 15 * 3600; // sau 15:00 nến ngày coi như đã đóng (ATC 14:45)

  // Số đo 2020–2026 (xem đầu file), theo tầm dự phóng. band: vùng chứa giá thật; mid: giữa vùng trong ±3% giá thật (lần trên 100).
  const MEASURED = { 5: { band: 80, mid: 49 }, 10: { band: 79, mid: 36 }, 15: { band: 79, mid: 29 }, 20: { band: 79, mid: 25 } };

  /* ---------- Chuẩn bị chuỗi số ---------- */

  function wilderAtr(c, n = 14) {
    const out = new Array(c.length).fill(null);
    const first = [];
    let value = null;
    for (let i = 0; i < c.length; i++) {
      const prev = i ? c[i - 1].close : null;
      const tr = prev === null ? c[i].high - c[i].low : Math.max(c[i].high - c[i].low, Math.abs(c[i].high - prev), Math.abs(c[i].low - prev));
      if (value === null) {
        first.push(tr);
        if (first.length === n) value = first.reduce((a, b) => a + b, 0) / n;
      } else value += (tr - value) / n;
      out[i] = value;
    }
    return out;
  }

  /* Trung bình n phiên TRƯỚC phiên i (không tính phiên i). */
  function prevAvg(values, n) {
    const out = new Array(values.length).fill(null);
    let s = 0;
    for (let i = 0; i < values.length; i++) {
      if (i >= n) out[i] = s / n;
      s += values[i] || 0;
      if (i >= n) s -= values[i - n] || 0;
    }
    return out;
  }

  /* Đỉnh/đáy n nến hai bên (≥ bên trái, > bên phải); chỉ biết chắc ở nến j + n. */
  function pivots(c, n) {
    const hi = new Array(c.length).fill(false);
    const lo = new Array(c.length).fill(false);
    for (let j = n; j + n < c.length; j++) {
      let h = true;
      let l = true;
      for (let k = 1; k <= n; k++) {
        if (!(c[j].high >= c[j - k].high && c[j].high > c[j + k].high)) h = false;
        if (!(c[j].low <= c[j - k].low && c[j].low < c[j + k].low)) l = false;
      }
      hi[j] = h;
      lo[j] = l;
    }
    return { hi, lo };
  }

  /* Zigzag k ATR trên đoạn [from, to], như wyckoff.py swings(). done = false: đỉnh/đáy đang chạy, chưa xác nhận. */
  function zigzag(c, atr, from, to, k = ZIGZAG_ATR) {
    let start = from;
    while (start <= to && !ok(atr[start])) start++;
    if (start > to) return [];
    const out = [];
    let up = null;
    let ext = null;
    let hi = start;
    let lo = start;
    for (let i = start; i <= to; i++) {
      const h = c[i].high;
      const l = c[i].low;
      const gap = k * atr[i];
      if (up === null) {
        if (h > c[hi].high) hi = i;
        if (l < c[lo].low) lo = i;
        if (hi !== lo && c[hi].high - c[lo].low >= gap) {
          up = hi > lo;
          out.push(up ? { i: lo, p: c[lo].low, t: "L", done: true } : { i: hi, p: c[hi].high, t: "H", done: true });
          ext = up ? hi : lo;
        }
      } else if (up) {
        if (h >= c[ext].high) ext = i;
        else if (c[ext].high - l >= gap) {
          out.push({ i: ext, p: c[ext].high, t: "H", done: true });
          up = false;
          ext = i;
        }
      } else if (l <= c[ext].low) ext = i;
      else if (h - c[ext].low >= gap) {
        out.push({ i: ext, p: c[ext].low, t: "L", done: true });
        up = true;
        ext = i;
      }
    }
    if (up !== null) out.push({ i: ext, p: up ? c[ext].high : c[ext].low, t: up ? "H" : "L", done: false });
    return out;
  }

  /* Xu hướng VNINDEX ở từng phiên của mã đang xem: 1 trên MA50 và MA50 đi lên, −1 dưới MA50 và MA50 đi xuống, 0 còn lại.
   * vni: giá đóng cửa VNINDEX ghép theo phiên của mã (ctx.closes), phiên thiếu là null; MA50 tính trên các phiên có số. */
  function marketTrend(vni, n) {
    const out = new Array(n).fill(0);
    if (!vni) return out;
    const at = [];
    const values = [];
    vni.forEach((v, i) => {
      if (ok(v)) {
        at.push(i);
        values.push(v);
      }
    });
    const ma = TA.sma(values, MARKET_MA);
    for (let k = MARKET_SLOPE; k < values.length; k++) {
      const [m, before] = [ma[k], ma[k - MARKET_SLOPE]];
      if (!ok(m) || !ok(before)) continue;
      out[at[k]] = values[k] > m && m > before ? 1 : values[k] < m && m < before ? -1 : 0;
    }
    return out;
  }

  function run(id, candles, params, ctx) {
    const def = I.get(id);
    return def.compute(candles, I.defaults(def, params || {}), ctx);
  }

  function prepare(c, vni) {
    const n = c.length;
    const close = c.map((x) => x.close);
    const ichiParams = I.defaults(I.get("ichimoku"), {});
    const market = { closes: () => vni };
    const ind = {
      shift: ichiParams.shift,
      ichi: run("ichimoku", c, {}),
      rsi: run("rsi", c, {}).rsi,
      mfi: run("mfi", c, {}).mfi,
      macd: run("macd", c, {}).hist,
      bb20: run("bollinger", c, {}).middle,
      bb22: run("bollinger", c, { period: 22 }).middle,
      dmi: run("dmi", c, {}),
      aroon: run("aroon", c, {}),
      psy: run("psy", c, {}).psy,
      ulcer: run("ulcer", c, {}).ui,
      bt: run("bachtuoc", c, {}),
      st: run("supertrend", c, { period: 12, factor: 2 }).trend,
      rvgi: run("rvgi", c, { period: 10 }),
      vortex: run("vortex", c, { period: 12 }),
      corr: vni ? run("correlation", c, { symbol: MARKET }, market).r : new Array(n).fill(null),
      ma50: TA.sma(close, 50),
      ma100: TA.sma(close, 100),
      ma200: TA.sma(close, 200),
    };
    // Cấu trúc Price Action (N = 3): đóng cửa vượt đỉnh xoay gần nhất chưa bị phá → tăng, thủng đáy → giảm.
    const p3 = pivots(c, SWING_N);
    const p1 = pivots(c, 1);
    const struct = new Array(n).fill(0);
    let lastHigh = null;
    let lastLow = null;
    let trend = 0;
    for (let k = 0; k < n; k++) {
      const j = k - SWING_N;
      if (j >= 0 && p3.hi[j]) lastHigh = { p: c[j].high, broken: false };
      if (j >= 0 && p3.lo[j]) lastLow = { p: c[j].low, broken: false };
      if (lastHigh && !lastHigh.broken && close[k] > lastHigh.p) {
        trend = 1;
        lastHigh.broken = true;
      }
      if (lastLow && !lastLow.broken && close[k] < lastLow.p) {
        trend = -1;
        lastLow.broken = true;
      }
      struct[k] = trend;
    }
    // Phiên đầu tiên râu quét qua / đóng cửa qua từng đỉnh, đáy N = 3: tính một lần cho cả chuỗi.
    const first = (j, test) => {
      for (let i = j + 1; i < n; i++) if (test(i)) return i;
      return n;
    };
    const sweptLo = [];
    const sweptHi = [];
    const closeUp = [];
    const closeDown = [];
    for (let j = 0; j < n; j++) {
      if (p3.lo[j]) {
        sweptLo[j] = first(j, (i) => c[i].low < c[j].low);
        closeDown[j] = first(j + SWING_N, (i) => close[i] < c[j].low);
      }
      if (p3.hi[j]) {
        sweptHi[j] = first(j, (i) => c[i].high > c[j].high);
        closeUp[j] = first(j + SWING_N, (i) => close[i] > c[j].high);
      }
    }
    return {
      atr: wilderAtr(c), vavg: prevAvg(c.map((x) => x.volume), VOL_AVG), ind, p3, p1, struct,
      market: marketTrend(vni, n), sweptLo, sweptHi, closeUp, closeDown,
    };
  }

  /* ---------- Từng phương pháp, tại phiên t ---------- */

  function wyckoffRows(c, pre, t) {
    const { atr, vavg } = pre;
    const zz = zigzag(c, atr, Math.max(0, t - WYCKOFF_WINDOW + 1), t);
    const pts = zz.map((z) => ({ i: z.i, p: z.p, state: z.done ? "done" : "extreme" }));
    if (pts.length && pts[pts.length - 1].i < t) pts.push({ i: t, p: c[t].close, state: "tail" });
    const waves = [];
    for (let k = 1; k < pts.length; k++) {
      const [a, b] = [pts[k - 1], pts[k]];
      let s = 0;
      let m = 0;
      for (let i = a.i + 1; i <= b.i; i++) {
        s += c[i].volume || 0;
        m++;
      }
      waves.push({ up: b.p > a.p, avg: m ? s / m : 0, state: b.state });
    }
    const full = waves.filter((w) => w.state !== "tail");
    // So KL trung bình hai sóng cùng chiều gần nhất: sóng giảm nhỏ dần là tốt, sóng tăng lớn dần là tốt.
    const volumeTrend = (list, better) => {
      if (list.length < 2) return 0;
      const [a, b] = [list[list.length - 2].avg, list[list.length - 1].avg];
      if (!a) return 0;
      return better ? (b > 1.1 * a ? 1 : b < 0.9 * a ? -1 : 0) : b < 0.9 * a ? 1 : b > 1.1 * a ? -1 : 0;
    };
    const downs = volumeTrend(full.filter((w) => !w.up), false);
    const ups = volumeTrend(full.filter((w) => w.up), true);
    const meanRange = (a, b) => {
      let s = 0;
      for (let i = a; i <= b; i++) s += c[i].high - c[i].low;
      return s / (b - a + 1);
    };
    const rr = meanRange(t - 9, t) / meanRange(t - 60, t - 10);
    const narrowing = rr < 0.8 ? 1 : rr > 1.25 ? -1 : 0;
    const lows = zz.filter((z) => z.t === "L" && z.done);
    const higherLow = lows.length >= 2 ? sign(lows[lows.length - 1].p - lows[lows.length - 2].p) : 0;
    // Nền giá 50 phiên trước (t − 60 tới t − 11) so với 11 phiên gần nhất: thủng đáy nền rồi lấy lại (dạng Spring), vượt đỉnh nền...
    let baseHigh = -Infinity;
    let baseLow = Infinity;
    for (let i = t - 60; i <= t - 11; i++) {
      baseHigh = Math.max(baseHigh, c[i].high);
      baseLow = Math.min(baseLow, c[i].low);
    }
    let minLow = Infinity;
    let maxHigh = -Infinity;
    for (let i = t - 10; i <= t; i++) {
      minLow = Math.min(minLow, c[i].low);
      maxHigh = Math.max(maxHigh, c[i].high);
    }
    const spring = minLow < baseLow ? (c[t].close > baseLow ? 1 : -1) : 0;
    const upthrust = maxHigh > baseHigh ? (c[t].close > baseHigh ? 1 : -1) : 0;
    // Nến giảm KL lớn trong 10 phiên: đóng cửa ở nửa trên thân nến là có người đỡ.
    const pos = [];
    for (let i = t - 9; i <= t; i++) {
      if (ok(vavg[i]) && c[i].volume >= BIG_VOL * vavg[i] && c[i].close < c[i - 1].close && c[i].high > c[i].low) {
        pos.push((c[i].close - c[i].low) / (c[i].high - c[i].low));
      }
    }
    const mp = pos.length ? pos.reduce((a, b) => a + b, 0) / pos.length : null;
    const absorb = mp === null ? 0 : mp >= 0.5 ? 1 : mp <= 0.3 ? -1 : 0;
    // Fibonacci: sóng 2 ATR đã xong gần nhất (A → B), giá đang thoái lui bao nhiêu phần.
    const done = zz.filter((z) => z.done);
    let fibDir = 0;
    let fibR = null;
    if (done.length >= 2) {
      const [A, B] = [done[done.length - 2], done[done.length - 1]];
      fibDir = B.p > A.p ? 1 : -1;
      fibR = (B.p - c[t].close) / (B.p - A.p);
    }
    return { w: [downs, ups, narrowing, higherLow, spring, upthrust, absorb], spring, upthrust, fibDir, fibR, baseHigh, baseLow };
  }

  /* Đỉnh/đáy N = 1 gần nhất trước phiên `before` (trong 40 phiên). */
  function lastMinor(marks, before) {
    for (let j = before - 1; j >= Math.max(1, before - 40); j--) if (marks[j]) return j;
    return -1;
  }

  function paRows(c, pre, t) {
    const { atr, vavg, p3, p1, struct } = pre;
    const close = (i) => c[i].close;
    const out = { struct: struct[t], lq1: 0, lq2: 0, lq3: 0, lq5: 0 };
    const highs = [];
    const lows = [];
    for (let j = Math.max(SWING_N, t - 150); j <= t - SWING_N; j++) {
      if (p3.hi[j]) highs.push(j);
      if (p3.lo[j]) lows.push(j);
    }
    // LQ-1: lần đầu quét đáy N = 3, đóng cửa lại trong 1–2 phiên, có nến dịch chuyển, đóng cửa vượt đỉnh phụ (B1–B4), trong 10 phiên.
    for (const way of [1, -1]) {
      const levels = way > 0 ? lows : highs;
      for (let s = t; s >= Math.max(t - 20, 1) && !out.lq1; s--) {
        let best = null;
        for (const j of levels) {
          if (j + SWING_N > s - 1 || (way > 0 ? pre.sweptLo[j] : pre.sweptHi[j]) !== s) continue;
          const L = way > 0 ? c[j].low : c[j].high;
          if (best === null || (way > 0 ? L < best : L > best)) best = L;
        }
        if (best === null) continue;
        const back = (i) => (way > 0 ? close(i) > best : close(i) < best);
        if (!(back(s) || (s + 1 <= t && back(s + 1)))) continue;
        const ext = way > 0 ? c[s].low : c[s].high;
        let disp = -1;
        let shift = -1;
        let broken = false;
        const minor = way > 0 ? lastMinor(p1.hi, s) : lastMinor(p1.lo, s);
        const mLevel = minor >= 0 ? (way > 0 ? c[minor].high : c[minor].low) : null;
        for (let k = s; k <= Math.min(t, s + 10); k++) {
          if (way > 0 ? close(k) < ext : close(k) > ext) {
            broken = true;
            break;
          }
          const a = atr[k - 1];
          const range = c[k].high - c[k].low;
          const cp = range > 0 ? (c[k].close - c[k].low) / range : 0.5;
          const body = (c[k].close - c[k].open) * way;
          const three = k >= 2 ? (c[k].close - c[k - 2].open) * way : 0;
          if (disp < 0 && ok(a) && (body >= DISPLACE_BODY * a || three >= DISPLACE_SUM * a) && (way > 0 ? cp >= 1 - CLOSE_EDGE : cp <= CLOSE_EDGE)) disp = k;
          if (shift < 0 && mLevel !== null && k > s && (way > 0 ? close(k) > mLevel : close(k) < mLevel)) shift = k;
        }
        for (let k = s + 1; k <= t && !broken; k++) if (way > 0 ? close(k) < ext : close(k) > ext) broken = true;
        if (!broken && disp >= 0 && shift >= 0 && t - shift <= 10) out.lq1 = way;
      }
    }
    // LQ-2 (lấy rồi đi tiếp): lần đầu đóng cửa vượt đỉnh/đáy N = 3 từ 0,25 ATR, KL ≥ 1,5 TB20, phiên sau vẫn bên ngoài, nay vẫn giữ.
    for (let s = t - 1; s >= t - 5 && !out.lq2; s--) {
      for (const way of [1, -1]) {
        const list = way > 0 ? highs : lows;
        for (let q = list.length - 1; q >= 0; q--) {
          const j = list[q];
          if (j + SWING_N > s - 1) continue;
          const L = way > 0 ? c[j].high : c[j].low;
          if ((way > 0 ? pre.closeUp[j] : pre.closeDown[j]) !== s) continue;
          const a = atr[s - 1];
          if (!ok(a) || !ok(vavg[s])) continue;
          if ((close(s) - L) * way >= BREAK_ATR * a && c[s].volume >= BIG_VOL * vavg[s] && (close(s + 1) - L) * way > 0 && (close(t) - L) * way > 0) {
            out.lq2 = way;
            break;
          }
        }
        if (out.lq2) break;
      }
    }
    // LQ-3: cấu trúc cùng chiều, giá ở nửa rẻ (đắt) của nhịp gần nhất, 3 phiên gần đây quét đáy (đỉnh) phụ N = 1 rồi đóng cửa lại.
    if (struct[t] !== 0 && highs.length && lows.length) {
      const way = struct[t];
      const [h, l] = [highs[highs.length - 1], lows[lows.length - 1]];
      const mid = (c[h].high + c[l].low) / 2;
      const cheap = way > 0 ? close(t) < mid : close(t) > mid;
      const minor = way > 0 ? lastMinor(p1.lo, t - 3) : lastMinor(p1.hi, t - 3);
      if (cheap && minor >= 0) {
        const L = way > 0 ? c[minor].low : c[minor].high;
        let swept = false;
        for (let k = t - 2; k <= t; k++) if (way > 0 ? c[k].low < L : c[k].high > L) swept = true;
        if (swept && (way > 0 ? close(t) > L : close(t) < L)) out.lq3 = way;
      }
    }
    // LQ-5: nén (biên độ TB 5 phiên ≤ 0,7 ATR đo trước đó), phá giả một bên không có nến theo, đóng cửa thoát phía ngược lại.
    for (let e = t - 2; e >= t - 15 && !out.lq5; e--) {
      const a = atr[e - 5];
      if (!ok(a)) continue;
      let s = 0;
      let bh = -Infinity;
      let bl = Infinity;
      for (let i = e - 4; i <= e; i++) {
        s += c[i].high - c[i].low;
        bh = Math.max(bh, c[i].high);
        bl = Math.min(bl, c[i].low);
      }
      if (s / 5 > SQUEEZE * a) continue;
      let fakeUp = false;
      let fakeDown = false;
      for (let f = e + 1; f < t; f++) {
        if (c[f].high > bh && close(f) <= bh && close(f + 1) <= bh) fakeUp = true;
        if (c[f].low < bl && close(f) >= bl && close(f + 1) >= bl) fakeDown = true;
      }
      if (fakeUp && close(t) < bl) out.lq5 = -1;
      else if (fakeDown && close(t) > bh) out.lq5 = 1;
      break; // chỉ xét vùng nén gần nhất
    }
    return out;
  }

  /* Mức giá có nhiều khối lượng nhất 120 phiên (POC của VPVR), giá điển hình (H + L + C) ÷ 3. */
  function poc(c, t) {
    let hi = -Infinity;
    let lo = Infinity;
    for (let i = t - POC_BARS + 1; i <= t; i++) {
      hi = Math.max(hi, c[i].high);
      lo = Math.min(lo, c[i].low);
    }
    if (!(hi > lo)) return null;
    const bins = new Array(POC_ROWS).fill(0);
    for (let i = t - POC_BARS + 1; i <= t; i++) {
      const tp = (c[i].high + c[i].low + c[i].close) / 3;
      bins[Math.min(POC_ROWS - 1, Math.floor(((tp - lo) / (hi - lo)) * POC_ROWS))] += c[i].volume || 0;
    }
    const k = bins.indexOf(Math.max(...bins));
    return lo + ((k + 0.5) / POC_ROWS) * (hi - lo);
  }

  /* 6 nhóm chỉ báo của groups.js: Trade, Cường độ, Tâm lý, Tương quan, Phương tây, Thị trường. */
  function groupRows(c, pre, t) {
    const I0 = pre.ind;
    const close = c[t].close;
    const [a, b] = [I0.ichi.senkouA[t - I0.shift], I0.ichi.senkouB[t - I0.shift]];
    const cloud = ok(a) && ok(b) ? (close > Math.max(a, b) ? 1 : close < Math.min(a, b) ? -1 : 0) : 0;
    const ichi = sign(cloud + cmp(I0.ichi.tenkan[t], I0.ichi.kijun[t]));
    const rsi = cmp(I0.rsi[t], 50);
    const mfi = cmp(I0.mfi[t], 50);
    const macd = cmp(I0.macd[t], 0);
    const bb = cmp(close, I0.bb20[t]);
    const pc = poc(c, t);
    const vpvr = cmp(close, pc);
    const dmi = cmp(I0.dmi.diPlus[t], I0.dmi.diMinus[t]);
    const aroon = cmp(I0.aroon.up[t], I0.aroon.down[t]);
    const psy = !ok(I0.psy[t]) ? 0 : I0.psy[t] >= 75 ? -1 : I0.psy[t] <= 25 ? 1 : 0;
    const ulcer = -cmp(I0.ulcer[t], I0.ulcer[t - 5]);
    let octopus = I0.bt.rising[t] || 0;
    for (let k = t - 2; k <= t; k++) if (I0.bt.column[k] !== null || I0.bt.dot[k] !== null) octopus = 1;
    const market = pre.market[t];
    const corr = ok(I0.corr[t]) && I0.corr[t] > 0.5 ? market : 0;
    const ma = cmp(close, I0.ma50[t]) + cmp(I0.ma50[t], I0.ma100[t]) + cmp(I0.ma100[t], I0.ma200[t]);
    const bb22 = cmp(close, I0.bb22[t]);
    const st = I0.st[t] || 0;
    const rvgi = cmp(I0.rvgi.rvgi[t], I0.rvgi.signal[t]);
    const vortex = cmp(I0.vortex.viPlus[t], I0.vortex.viMinus[t]);
    return {
      g: [
        ichi + rsi + mfi + macd + bb + vpvr, // Trade
        ichi + dmi + aroon + bb + vpvr, // Cường độ
        psy + ulcer + octopus, // Tâm lý
        ichi + corr + bb + vpvr, // Tương quan
        ma + bb + rsi + mfi + macd + vpvr, // Phương tây
        vpvr + bb22 + st + rvgi + vortex, // Thị trường
      ],
      market,
    };
  }

  /* Dòng tiền 20 phiên: CMF và tỉ lệ KL phiên tăng / phiên giảm. */
  function flowRows(c, t) {
    let mf = 0;
    let vs = 0;
    let upV = 0;
    let dnV = 0;
    for (let i = t - FLOW_DAYS + 1; i <= t; i++) {
      const r = c[i].high - c[i].low;
      const v = c[i].volume || 0;
      if (r > 0) mf += ((c[i].close - c[i].low - (c[i].high - c[i].close)) / r) * v;
      vs += v;
      if (c[i].close > c[i - 1].close) upV += v;
      else if (c[i].close < c[i - 1].close) dnV += v;
    }
    return { cmf: vs ? mf / vs : 0, updown: dnV ? upV / dnV : upV ? 9 : 1 };
  }

  /* Phiếu của từng phương pháp và hướng gộp. arrow: hướng Ichimoku dự phóng (−1, 0, 1). */
  function combo(f, arrowWay) {
    const wsum = f.w.reduce((a, b) => a + b, 0);
    const wyckoff = Math.abs(wsum) >= WYCKOFF_STRONG ? sign(wsum) : 0;
    const pa = f.lq3 || f.lq2 || f.lq5 || f.lq1 || f.struct;
    let fib = 0;
    if (ok(f.fibR) && f.fibDir) fib = f.fibR >= FIB_FROM && f.fibR <= FIB_TO ? f.fibDir : f.fibR > 1 ? -f.fibDir : 0;
    const indicators = sign(f.g.reduce((a, x) => a + sign(x), 0));
    const cm = f.cmf > CMF_EDGE ? 1 : f.cmf < -CMF_EDGE ? -1 : 0;
    const ud = f.updown > UPDOWN_EDGE ? 1 : f.updown < 1 / UPDOWN_EDGE ? -1 : 0;
    const flow = sign(cm + ud);
    const total = ICHIMOKU_WEIGHT * arrowWay + wyckoff + pa + fib + indicators + flow;
    return { dir: total ? sign(total) : arrowWay, total, ichimoku: arrowWay, wyckoff, wsum, pa, fib, indicators, flow };
  }

  /* ---------- Chữ ---------- */

  // Giá cổ phiếu là đồng chẵn: ghi số nguyên; chỉ số (VNINDEX 1.250,35) giữ 2 số lẻ. digits lấy theo nến ở compute.
  const roundTo = (v, digits) => Math.round(v * 10 ** digits) / 10 ** digits;
  const money = (v, digits) => roundTo(v, digits).toLocaleString("vi-VN", { maximumFractionDigits: digits });
  const leanText = (dir) => (dir > 0 ? "nghiêng tăng" : dir < 0 ? "nghiêng giảm" : "chưa nghiêng bên nào");
  const score = (total) => (total > 0 ? `+${total}` : String(total));

  /* Ý chính của Price Action. */
  function paNote(f) {
    const up = (way, a, b) => (way > 0 ? a : b);
    if (f.lq3) return up(f.lq3, "PA: xu hướng tăng, giá ở nửa rẻ, vừa quét đáy phụ rồi đóng cửa lại (LQ-3)", "PA: xu hướng giảm, giá ở nửa đắt, vừa quét đỉnh phụ rồi rơi lại (LQ-3)");
    if (f.lq2) return up(f.lq2, "PA: đóng cửa vượt đỉnh cũ có KL lớn và vẫn giữ được (LQ-2)", "PA: đóng cửa thủng đáy cũ có KL lớn và chưa lấy lại (LQ-2)");
    if (f.lq5) return up(f.lq5, "PA: nén, phá giả xuống rồi đóng cửa thoát lên (LQ-5)", "PA: nén, phá giả lên rồi đóng cửa thoát xuống (LQ-5)");
    if (f.lq1) return up(f.lq1, "PA: quét đáy cũ rồi đóng cửa lại, đổi cấu trúc lên (LQ-1)", "PA: quét đỉnh cũ rồi rơi lại, đổi cấu trúc xuống (LQ-1)");
    if (f.struct) return up(f.struct, "PA: cấu trúc tăng, chưa có thiết lập", "PA: cấu trúc giảm, chưa có thiết lập");
    return "PA: chưa có cấu trúc rõ";
  }

  /* Ý chính của Wyckoff; không có gì nổi bật thì null. */
  function wyckoffNote(f, v) {
    if (f.spring > 0) return "Wyckoff: thủng đáy nền 50 phiên rồi đóng cửa lại trong nền (dạng Spring)";
    if (f.upthrust < 0) return "Wyckoff: vượt đỉnh nền 50 phiên rồi đóng cửa lại dưới (dạng UT)";
    if (f.spring < 0) return "Wyckoff: thủng đáy nền 50 phiên, chưa lấy lại";
    if (f.upthrust > 0) return "Wyckoff: vượt đỉnh nền 50 phiên và giữ trên đó";
    if (v.wyckoff) return `Wyckoff: khối lượng và biên độ ${v.wyckoff > 0 ? "nghiêng tăng" : "nghiêng giảm"} (${score(v.wsum)}/7)`;
    return null;
  }

  function marketNote(way) {
    if (way > 0) return "VNINDEX trên MA50, MA50 đang lên";
    if (way < 0) return "VNINDEX dưới MA50, MA50 đang xuống";
    return null;
  }

  /* ---------- Tính ---------- */

  /* Phần Tổng hợp của dự phóng. candles: nến đang vẽ; fc: out.info của Ichimoku dự phóng (cần ahead.scene, ahead.range);
   * p.ahead: tầm dự phóng; ctx.closes(VNINDEX): giá VNINDEX ghép theo phiên, chưa có thì null.
   * → { path, lean, info } (path, lean: dữ liệu vẽ "draw"); null nếu thiếu nến hoặc dự phóng chưa có kịch bản. */
  /* Học máy ở nến cuối: null khi chưa nạp mô hình; { skip } khi mô hình chưa học loại dữ liệu này; còn lại HocMay.predictLast,
   * thêm live = true khi nến cuối là phiên hôm nay chưa đóng cửa (mô hình học và đo trên nến đã đóng, nên số còn đổi theo giá).
   * now: unix mili giây, để test đặt giờ. */
  function learned(candles, vni, res, digits, now = Date.now()) {
    const HM = globalThis.HocMay;
    const model = globalThis.HocMayModel;
    if (!HM || !model) return null;
    if (res !== "D") return { skip: "chỉ tính ở khung Ngày" };
    // Giá đồng chẵn: cổ phiếu Việt Nam (chỉ số, mã nước ngoài có số lẻ). VNINDEX chưa tải được thì nói đúng lý do đó.
    if (digits !== 0) return { skip: "chỉ tính cho cổ phiếu Việt Nam" };
    if (!vni || !vni.some(ok)) return { skip: "chưa có dữ liệu VNINDEX (mô hình cần xu hướng thị trường chung)" };
    const last20 = candles.slice(-20);
    const value = last20.reduce((a, x) => a + x.close * (x.volume || 0), 0) / last20.length;
    if (value < ML_MIN_VALUE) return { skip: "giao dịch dưới 5 tỷ đồng/phiên, mô hình chưa học loại mã này" };
    const r = HM.predictLast(candles, vni, model);
    if (!r) return { skip: "chưa đủ dữ liệu" };
    const vnNow = now / 1000 + VN_OFFSET;
    const today = Math.floor(vnNow / 86400) * 86400; // nến ngày đặt lúc 00:00 UTC của ngày giao dịch
    r.live = Math.floor(candles[candles.length - 1].time / 86400) * 86400 === today && vnNow - today < SESSION_END;
    return r;
  }

  // Khoảng tỷ lệ đúng đo ngoài mẫu của nhóm tin cao, ví dụ "58–61/100".
  function strongSpan(m) {
    const a = Math.round(m.strong.dev.pct);
    const b = Math.round(m.strong.check.pct);
    return a === b ? `${a}/100` : `${Math.min(a, b)}–${Math.max(a, b)}/100`;
  }

  // Câu khi mô hình tự tin nhưng ngược khung lớn, kèm tỷ lệ đúng đo được của loại lần báo này (nếu mô hình có số đo).
  function blockedText(ml) {
    const b = ml.model.measured.blocked;
    const was = b && b.dev.pct !== null ? ` (lần báo ngược khung lớn chỉ đúng ~${Math.round(b.dev.pct)}/100)` : "";
    return `nghiêng ${ml.side > 0 ? "lên" : "xuống"} nhưng ${ml.blocked} nên không báo${was}`;
  }

  /* Dòng "Học máy" trên ô nhỏ. */
  function learnedLine(ml, digits) {
    if (!ml) return null;
    if (ml.skip) return `Học máy: ${ml.skip}`;
    const m = ml.model.measured;
    if (!ml.strong && ml.confident && ml.blocked) return `Học máy ${ml.model.h} phiên: ${blockedText(ml)}`;
    if (!ml.strong) return `Học máy ${ml.model.h} phiên: chưa đủ tự tin, không nghiêng bên nào (phiên kiểu này chỉ đúng ~${Math.round(m.all.dev.pct)}/100)`;
    const [first, then] = ml.side > 0 ? [ml.up, ml.down] : [ml.down, ml.up];
    const live = ml.live ? "; nến hôm nay chưa đóng cửa nên còn đổi" : "";
    return `${arrow(ml.side)} Học máy ${ml.model.h} phiên, tin cao: nghiêng chạm ${money(first, digits)} trước ${money(then, digits)} (đo được đúng ${strongSpan(m)}${live})`;
  }

  /* Dòng "Học máy" gửi trợ lý AI: đủ số để trợ lý nói đúng mức tin cậy. */
  function learnedRow(ml, digits) {
    if (!ml) return null;
    const label = "Học máy (chạm ±1 ATR trước, 10 phiên)";
    if (ml.skip) return { label, text: `không tính: ${ml.skip}` };
    const m = ml.model.measured;
    const price = (x) => money(x, digits);
    const [first, then] = ml.side > 0 ? [`${price(ml.up)} (+1 ATR)`, `${price(ml.down)} (−1 ATR)`] : [`${price(ml.down)} (−1 ATR)`, `${price(ml.up)} (+1 ATR)`];
    const chance = Math.round(100 * Math.max(ml.p, 1 - ml.p));
    const live = ml.live ? "tính trên nến hôm nay chưa đóng cửa (số đo dưới đây là của nến đã đóng); " : "";
    const gate = ml.model.gate ? " (chỉ khi thuận VNINDEX và mây Ichimoku khung Tuần)" : "";
    const tested = `${live}nhóm tin cao${gate} đo ngoài mẫu đúng ${m.strong.dev.pct}/100 (${m.devYears}, ${m.strong.dev.n} lần) và ${m.strong.check.pct}/100 (${m.checkYears}, ${m.strong.check.n} lần); mọi phiên chỉ ${m.all.dev.pct}/100; mô hình học tới ${ml.model.trainedTo}`;
    if (ml.strong) return { label, text: `tin cao: nghiêng chạm ${first} trước ${then}, xác suất mô hình ${chance}%; ${tested}` };
    if (ml.confident && ml.blocked) return { label, text: `${blockedText(ml)}, không dùng (mô hình ${chance}% nghiêng chạm ${first} trước); ${tested}` };
    return { label, text: `chưa đủ tự tin (${chance}% nghiêng chạm ${first} trước), không dùng; ${tested}` };
  }

  function outlook(candles, fc, p, ctx) {
    if (candles.length < MIN_BARS || !fc || !fc.ahead || !fc.ahead.scene || !fc.ahead.range) return null;
    const last = candles.length - 1;
    const res = fc.res || "";
    const vni = ctx && ctx.closes ? ctx.closes(MARKET) : null;
    const { price, level } = fc;
    const { aims } = fc.ahead.scene;
    const main = [...aims].sort((a, b) => b.chance - a.chance)[0];

    const from = Math.max(0, candles.length - VOTE_BARS);
    const recent = candles.slice(from);
    const t = recent.length - 1;
    const pre = prepare(recent, vni ? vni.slice(from) : null);
    const wy = wyckoffRows(recent, pre, t);
    const pa = paRows(recent, pre, t);
    const gr = groupRows(recent, pre, t);
    const fl = flowRows(recent, t);
    const f = { w: wy.w, spring: wy.spring, upthrust: wy.upthrust, fibDir: wy.fibDir, fibR: wy.fibR, ...pa, g: gr.g, cmf: fl.cmf, updown: fl.updown };
    const v = combo(f, main ? main.way : 0);

    const range = fc.ahead.range;
    const end = range[range.length - 1];
    const mid = (r) => (r.from + r.to) / 2;
    const aim = v.dir ? aims.find((x) => x.way === v.dir) : null;
    const target = aim ? level(aim) : v.dir > 0 ? end.to : v.dir < 0 ? end.from : null;
    const reach = aim ? Math.max(1, Math.min(p.ahead, aim.arrive ?? aim.at ?? p.ahead)) : p.ahead;
    const measured = res === "D" ? MEASURED[p.ahead] : null;
    const digits = candles.slice(-20).every((x) => Number.isInteger(x.close)) ? 0 : 2;
    const ml = learned(candles, vni, res, digits);

    const path = {
      lines: [
        {
          points: [{ from: price, to: price }, ...range].map((r, h) => ({ i: last + h, price: mid(r) })),
          name: "Đường giá ước tính",
          note: `Giữa vùng vận động ở từng nến tới.${measured ? ` Đo 2020–2026: sau ${p.ahead} phiên, giá thật cách đường này trong ±3% ${measured.mid}/100 lần, bằng đoán giá đứng yên.` : ""} Không phải đường giá sẽ đi.`,
          dash: true,
          fit: true,
        },
      ],
    };
    const lean = target === null
      ? null
      : {
          lines: [
            {
              points: Array.from({ length: reach + 1 }, (_, h) => ({ i: last + h, price: price + ((target - price) * h) / reach })),
              alt: v.dir < 0,
              tag: `Tổng hợp ${arrow(v.dir)}`, // phân biệt với mũi tên trắng của kịch bản Ichimoku
              label: `Tổng hợp ${arrow(v.dir)}`,
              name: "Mũi tên Tổng hợp",
              note: `Hướng gộp: tổng ${score(v.total)} trên thang −7 tới +7 (Ichimoku tính 2 phiếu). Đầu mũi tên là vùng đích Ichimoku phía ${v.dir > 0 ? "tăng" : "giảm"}. Đo 2020–2026: đúng chiều khoảng 50/100 lần, chỉ là hướng nghiêng.`,
              arrow: true,
              fit: true,
            },
          ],
        };
    return {
      path,
      lean,
      info: { res, votes: v, f, market: gr.market, range: { from: end.from, to: end.to, mid: mid(end) }, target, measured, digits, ml },
    };
  }

  /* Dòng gửi trợ lý AI (phần "Hướng gộp StockBoard"). o: outlook(...).info. */
  function rows(o, p) {
    const { votes: v, f, range, target, measured, digits } = o;
    const price = (x) => money(x, digits);
    const word = (x) => (x > 0 ? "tăng" : x < 0 ? "giảm" : "0");
    const out = [
      { label: `Hướng gộp ${p.ahead} phiên`, text: `${leanText(v.dir)}, tổng ${score(v.total)} trên thang −7 tới +7${v.total === 0 && v.dir ? " (hòa nên theo Ichimoku)" : ""}` },
      {
        label: "Phiếu",
        text: `Ichimoku dự phóng ${word(v.ichimoku)} (×2), Wyckoff ${word(v.wyckoff)} (tổng 7 dấu hiệu ${score(v.wsum)}), Price Action ${word(v.pa)}, Fibonacci ${word(v.fib)}, 6 nhóm chỉ báo ${word(v.indicators)}, dòng tiền ${word(v.flow)}`,
      },
      { label: "Vùng vận động (80% kịch bản)", text: `${price(range.from)} – ${price(range.to)}, giữa ${price(range.mid)}` },
    ];
    if (target !== null) out.push({ label: `Vùng đích Ichimoku phía ${v.dir > 0 ? "tăng" : "giảm"}`, text: price(target) });
    if (v.dir) out.push({ label: "Nhận định sai khi", text: `đóng cửa ${v.dir > 0 ? `dưới ${price(range.from)}` : `trên ${price(range.to)}`}` });
    out.push({ label: "Ý chính", text: [paNote(f), wyckoffNote(f, v), marketNote(o.market)].filter(Boolean).join("; ") });
    const mlRow = learnedRow(o.ml, digits);
    if (mlRow) out.push(mlRow);
    out.push({
      label: "Đo trên quá khứ",
      text: measured
        ? `120 mã, khung Ngày, 2020–2026: đúng chiều khoảng 50/100; vùng vận động chứa giá thật ${measured.band}/100; giữa vùng trong ±3% giá thật ${measured.mid}/100`
        : "khung / tầm này chưa đo; khung Ngày 5–20 phiên đúng chiều khoảng 50/100",
    });
    return out;
  }

  /* Ô nhỏ trên biểu đồ: { tone, title, lines, foot, rows }; rows là dòng gửi trợ lý AI, ô không hiện. o: outlook(...).info. */
  function card(o, p) {
    const { votes: v, f, range, target, measured, res, digits } = o;
    const price = (x) => money(x, digits);
    const chips = [
      `Ichimoku ${arrow(v.ichimoku)}×2`, `Wyckoff ${arrow(v.wyckoff)}`, `PA ${arrow(v.pa)}`,
      `Fib ${arrow(v.fib)}`, `Chỉ báo ${arrow(v.indicators)}`, `Dòng tiền ${arrow(v.flow)}`,
    ].join(" · ");
    const notes = [paNote(f), wyckoffNote(f, v) || marketNote(o.market)].filter(Boolean);
    const watch =
      v.dir > 0
        ? `Theo dõi: hướng về ${price(target)}; đóng cửa dưới ${price(range.from)} thì sai`
        : v.dir < 0
          ? `Theo dõi: hướng về ${price(target)}; đóng cửa trên ${price(range.to)} thì sai`
          : `Theo dõi: giá trong ${price(range.from)} – ${price(range.to)}; ra khỏi vùng mới rõ hướng`;
    const foot = measured
      ? `Đo 2020–2026: đúng chiều ~50/100, vùng chứa giá ${measured.band}/100. Chỉ tham khảo.`
      : `${res === "D" ? `Tầm ${p.ahead} phiên` : "Khung này"} chưa đo; khung Ngày đúng chiều ~50/100. Chỉ tham khảo.`;
    const mlText = learnedLine(o.ml, digits);
    const zone = `Vùng vận động: ${price(range.from)} – ${price(range.to)}, giữa ${price(range.mid)}`;
    const strong = o.ml && o.ml.strong; // học máy tin cao là số đáng tin nhất trên ô: đặt lên đầu
    return {
      tone: v.dir,
      title: `${arrow(v.dir)} Tổng hợp ${p.ahead} phiên: ${leanText(v.dir)} ${v.total === 0 && v.dir ? "(hòa, theo Ichimoku)" : score(v.total)}`,
      lines: [...(strong ? [mlText] : []), zone, chips, ...notes, watch, ...(mlText && !strong ? [mlText] : [])],
      foot,
      ask: "Hỏi AI", // nút mở trợ lý AI phân tích dự phóng này (host chỉ hiện khi trợ lý đang bật)
      rows: rows(o, p),
    };
  }

  globalThis.TongHop = { MIN_BARS, MARKET, outlook, card, rows, combo, pivots, zigzag, marketTrend, paRows, wyckoffRows, groupRows, flowRows, prepare, learned };
  if (typeof module !== "undefined" && module.exports) module.exports = globalThis.TongHop;
})(globalThis.Indicators);
