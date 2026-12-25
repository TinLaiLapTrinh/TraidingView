/* Học máy dự phóng: phần mô hình học từ dữ liệu quá khứ của Ichimoku dự phóng (không phải chỉ báo riêng, không có trong hộp ƒx)
 * Câu hỏi mô hình trả lời (tiêu chí người dùng chọn): trong 10 phiên tới, giá chạm mức +1 ATR trước hay chạm −1 ATR trước.
 * Người dùng yêu cầu 25/12/2026: gộp Dự phóng với Trợ lý AI, dùng học máy huấn luyện trên quá khứ, đo lại liên tục, nâng xác suất
 *   đúng lên mức cao nhất đo được. Ô Tổng hợp (tong-hop.js) ghi thêm một dòng "Học máy"; dòng gửi trợ lý AI cũng có số này.
 *
 * File này dùng chung cho trình duyệt và cho bộ huấn luyện (hoc_may/ chạy bằng Node): bảng đặc trưng tính ở một chỗ duy nhất
 *   nên mô hình đọc đúng thứ nó đã học. Mô hình (cây tăng cường + hồi quy logistic, lấy trung bình hai xác suất) nằm ở
 *   hoc-may-model.js do hoc_may/huan_luyen.js sinh ra; file đó cũng ghi ngưỡng "tin cao" và số đo ngoài mẫu.
 *
 * Kết quả (120 mã thanh khoản, khung Ngày, 25/12/2026; chọn cấu hình trên 2018–2024; 2025–2026 đã dùng kiểm hai lần):
 *   - Tính chung mọi phiên: đúng 51–53/100, không hơn tung đồng xu. Vì vậy chỉ nói khi mô hình "tin cao".
 *   - Bản đầu (55 cột, học lại mỗi năm, 5% phiên tự tin nhất): đúng 58/100 (2018–2024), 61/100 (2025–2026).
 *   - Kaizen 25/12/2026 (người dùng yêu cầu ≥ 65/100, chậm mà chính xác, đa khung, dòng tiền từ nến + khối lượng, các phương pháp
 *     ngang hàng): thêm 16 cột dòng tiền (nhóm 2% tự tin nhất 57,9 → 59,9); khung lớn làm bộ lọc chứ không làm cột (blocked:
 *     không báo ngược xu hướng VNINDEX, ngược mây Ichimoku khung Tuần); học lại mỗi quý. Nhóm tin cao = 2% số phiên tự tin nhất
 *     sau bộ lọc: đúng 67,8/100 (2018–2024, năm thấp nhất 60) và 66,3/100 (2025–2026, 1.467 lần), khoảng 500 lần báo mỗi năm.
 *   - Đã thử và bỏ: cột khung Tuần / Tháng / sức mạnh so với VNINDEX đưa thẳng vào mô hình (kém đi 2–4 điểm), biến động của
 *     VNINDEX (cao nhưng dồn vào một năm), ghép 3 bộ cây (gần như không thêm), biến động riêng mã; đoán lên/xuống 5–20 phiên
 *     (49–51/100), đoán mạnh/yếu hơn VNINDEX, vùng giá do học máy ước.
 * Con số trên ô lấy từ hoc-may-model.js nên tự đổi theo mỗi lần huấn luyện lại. Không phải khuyến nghị mua bán.
 */

(function (I) {
  "use strict";

  const TA = globalThis.TA;
  const ok = (v) => typeof v === "number" && Number.isFinite(v);

  const H = 10; // tầm: 10 phiên, chạm ±1 ATR (Wilder 14) tính từ giá đóng cửa phiên cuối
  const WINDOW = 400; // Ichimoku dự phóng 10 nến tính trên 400 nến cuối, như lúc huấn luyện
  const MIN_BARS = 300; // MA200, đỉnh đáy 250 phiên của Wyckoff, phần làm nóng RSI / MACD
  const LOOK = 600; // trình duyệt tính phần chuẩn bị trên 600 nến cuối (như tong-hop.js); bộ huấn luyện tính cả chuỗi
  const ROUND = 4; // làm tròn đặc trưng 4 số lẻ, như bảng huấn luyện
  const KIJUN_SPAN = 17; // đếm nến: Kijun / Tenkan sau 10 và 5 nến nếu giá đứng yên (như bảng nghiên cứu)
  const TENKAN_SPAN = 9;
  const BIG_VOL = 1.5; // phiên KL lớn: ≥ 1,5 lần KL TB 20 phiên trước đó (như tong-hop.js)

  // Thứ tự cột của bảng đặc trưng. Mô hình lưu danh sách tên riêng; tên phải khớp, không khớp thì không dự đoán.
  const FEATURES = [
    "iWay", "iCh", "iStill", "iUpCh", "iDnCh", "iUpD", "iDnD", "iLo", "iHi", "kS", "tS",
    "w0", "w1", "w2", "w3", "w4", "w5", "w6", "fibDir", "fibR",
    "struct", "hhhl", "lq1", "lq2", "lq3", "lq5",
    "g0", "g1", "g2", "g3", "g4", "g5", "vt", "cmf", "udvr",
    "r1", "r5", "r10", "r20", "r60", "r120", "m20", "m50", "m200", "atrp", "rsi", "vr", "pos250", "d20h", "d20l", "cpos", "body",
    "vr5", "vr20", "vm50",
    // Dòng tiền đọc từ nến + khối lượng (thêm 25/12/2026, vòng Kaizen: nhóm 2% tự tin nhất 57,9 → 59,9/100 trên 2018–2024)
    "cmf5", "cmf60", "obv20", "ud5", "ud60", "vtr", "effort5", "hv20", "vw20", "vw60", "climax5", "wickU", "wickL", "body3", "nr7", "inside",
  ];

  const round = (v) => (ok(v) ? Math.round(v * 10 ** ROUND) / 10 ** ROUND : null);
  const sign = (v) => (v > 0 ? 1 : v < 0 ? -1 : 0);

  /* ---------- Cửa sổ hữu hạn trên dãy nến { o, h, l, c, v } (ngày hoặc tuần) ---------- */

  const mean = (b, i, n, f) => {
    if (i - n + 1 < 0) return null;
    let s = 0;
    for (let k = i - n + 1; k <= i; k++) s += f(b[k]);
    return s / n;
  };
  const highest = (b, i, n) => {
    let v = -Infinity;
    for (let k = Math.max(0, i - n + 1); k <= i; k++) v = Math.max(v, b[k].h);
    return v;
  };
  const lowest = (b, i, n) => {
    let v = Infinity;
    for (let k = Math.max(0, i - n + 1); k <= i; k++) v = Math.min(v, b[k].l);
    return v;
  };
  /* Chaikin money flow n kỳ: vị trí giá đóng cửa trong biên độ × khối lượng. */
  function cmfOf(b, i, n) {
    if (i - n + 1 < 0) return null;
    let mf = 0;
    let vs = 0;
    for (let k = i - n + 1; k <= i; k++) {
      const r = b[k].h - b[k].l;
      if (r > 0) mf += ((b[k].c - b[k].l - (b[k].h - b[k].c)) / r) * b[k].v;
      vs += b[k].v;
    }
    return vs ? mf / vs : 0;
  }
  /* log(KL phiên tăng / KL phiên giảm) n kỳ, kẹp 0,05–20. */
  function upDownOf(b, i, n) {
    if (i - n < 0) return null;
    let u = 0;
    let d = 0;
    for (let k = i - n + 1; k <= i; k++) {
      if (b[k].c > b[k - 1].c) u += b[k].v;
      else if (b[k].c < b[k - 1].c) d += b[k].v;
    }
    return Math.log(Math.max(0.05, Math.min(20, d > 0 ? u / d : u > 0 ? 20 : 1)));
  }

  /* Nến tuần ĐÃ ĐÓNG từ nến ngày (tuần bắt đầu thứ Hai); lastWeek[t]: chỉ số tuần đã đóng gần nhất trước tuần của phiên t. */
  const weekKey = (time) => Math.floor((time / 86400 + 3) / 7);
  function weeks(c) {
    const bars = [];
    const lastWeek = new Int32Array(c.length).fill(-1);
    for (let i = 0; i < c.length; i++) {
      const k = weekKey(c[i].time);
      const b = bars[bars.length - 1];
      if (b && b.k === k) {
        b.h = Math.max(b.h, c[i].high);
        b.l = Math.min(b.l, c[i].low);
        b.c = c[i].close;
      } else bars.push({ k, h: c[i].high, l: c[i].low, c: c[i].close });
      lastWeek[i] = bars.length - 2;
    }
    return { bars, lastWeek };
  }
  /* Giá đóng cửa tuần đã đóng so với mây Ichimoku khung Tuần (9 – 26 – 52, mây dịch 26 tuần): 1 trên, −1 dưới, 0 trong, null thiếu. */
  function weeklyCloud(W, w) {
    const s = w - 26;
    if (s < 52) return null;
    const mid = (i, n) => (highest(W, i, n) + lowest(W, i, n)) / 2;
    const a = (mid(s, 9) + mid(s, 26)) / 2;
    const b = mid(s, 52);
    return W[w].c > Math.max(a, b) ? 1 : W[w].c < Math.min(a, b) ? -1 : 0;
  }

  /* Giữa đỉnh và đáy n nến sau h nến nữa nếu giá đứng yên ở giá đóng cửa hiện tại (nến cũ rơi khỏi cửa sổ). */
  function projectedMid(c, t, n, h) {
    let hi = c[t].close;
    let lo = c[t].close;
    for (let k = Math.max(0, t + h - n + 1); k <= t; k++) {
      hi = Math.max(hi, c[k].high);
      lo = Math.min(lo, c[k].low);
    }
    return (hi + lo) / 2;
  }

  /* VNINDEX theo phiên của mã: lợi suất 5, 20 phiên và khoảng cách tới MA50 (log), tính trên các phiên có số. vni: ctx.closes. */
  function marketSeries(vni, n) {
    const out = { vr5: new Array(n).fill(null), vr20: new Array(n).fill(null), vm50: new Array(n).fill(null) };
    if (!vni) return out;
    const at = [];
    const values = [];
    vni.forEach((v, i) => {
      if (ok(v) && v > 0) {
        at.push(i);
        values.push(v);
      }
    });
    const ma = TA.sma(values, 50);
    for (let k = 0; k < values.length; k++) {
      const i = at[k];
      if (k >= 5) out.vr5[i] = Math.log(values[k] / values[k - 5]);
      if (k >= 20) out.vr20[i] = Math.log(values[k] / values[k - 20]);
      if (ok(ma[k])) out.vm50[i] = Math.log(values[k] / ma[k]);
    }
    return out;
  }

  /* Phần chuẩn bị cho cả chuỗi: của tong-hop.js cộng MA20 và VNINDEX. c: nến ngày; vni: VNINDEX ghép theo phiên của c (null chỗ thiếu). */
  function prepare(c, vni) {
    const pre = globalThis.TongHop.prepare(c, vni);
    pre.ma20 = TA.sma(c.map((x) => x.close), 20);
    pre.mk = marketSeries(vni, c.length);
    pre.day = c.map((x) => ({ o: x.open, h: x.high, l: x.low, c: x.close, v: x.volume || 0 }));
    pre.obv = new Float64Array(c.length);
    for (let i = 1; i < c.length; i++) {
      const d = c[i].close - c[i - 1].close;
      pre.obv[i] = pre.obv[i - 1] + (d > 0 ? pre.day[i].v : d < 0 ? -pre.day[i].v : 0);
    }
    pre.week = weeks(c);
    return pre;
  }

  /* Ichimoku dự phóng 10 nến ở phiên t, tham số mặc định, như lúc huấn luyện (không theo tham số người dùng đang đặt). */
  function forecastAt(c, t) {
    const def = I.get("ichimoku-forecast");
    try {
      const out = def.compute(c.slice(Math.max(0, t + 1 - WINDOW), t + 1), I.defaults(def, { ahead: H }), {
        res: "D",
        timing: true,
        source: (frame) => (frame === "D" ? c.slice(0, t + 1) : null),
      });
      const info = out && out.info;
      return info && info.ahead && info.ahead.scene && info.ahead.range ? info : null;
    } catch (e) {
      return null;
    }
  }

  /* Đỉnh cao dần / đáy cao dần của 2 đỉnh, 2 đáy xoay N = 3 gần nhất (150 phiên): 1, −1 hoặc 0. */
  function higherHighs(c, pre, t) {
    const highs = [];
    const lows = [];
    for (let j = Math.max(3, t - 150); j <= t - 3; j++) {
      if (pre.p3.hi[j]) highs.push(j);
      if (pre.p3.lo[j]) lows.push(j);
    }
    if (highs.length < 2 || lows.length < 2) return 0;
    const [h1, h2] = [c[highs[highs.length - 2]].high, c[highs[highs.length - 1]].high];
    const [l1, l2] = [c[lows[lows.length - 2]].low, c[lows[lows.length - 1]].low];
    return h2 > h1 && l2 > l1 ? 1 : h2 < h1 && l2 < l1 ? -1 : 0;
  }

  /* Bảng đặc trưng ở phiên t (mảng theo FEATURES, thiếu số là null). fc: forecastAt(c, t). Trả null khi chưa đủ dữ liệu. */
  function features(c, pre, t, fc) {
    const atr = pre.atr[t];
    if (t < 250 || !(atr > 0) || !fc) return null;
    const T = globalThis.TongHop;
    const P = c[t].close;
    const { aims, still } = fc.ahead.scene;
    const main = [...aims].sort((a, b) => b.chance - a.chance)[0];
    const up = aims.find((x) => x.way > 0);
    const dn = aims.find((x) => x.way < 0);
    const rg = fc.ahead.range[H - 1];
    const wy = T.wyckoffRows(c, pre, t);
    const pa = T.paRows(c, pre, t);
    const gr = T.groupRows(c, pre, t);
    const fl = T.flowRows(c, t);
    const ichi = pre.ind.ichi;
    const lr = (k) => (t - k >= 0 ? Math.log(P / c[t - k].close) : null);
    let hi250 = -Infinity;
    let lo250 = Infinity;
    let hi20 = -Infinity;
    let lo20 = Infinity;
    for (let k = Math.max(0, t - 249); k <= t; k++) {
      hi250 = Math.max(hi250, c[k].high);
      lo250 = Math.min(lo250, c[k].low);
      if (k > t - 20) {
        hi20 = Math.max(hi20, c[k].high);
        lo20 = Math.min(lo20, c[k].low);
      }
    }
    const range = c[t].high - c[t].low;
    const vol = c[t].volume || 0;
    const x = {
      iWay: main ? main.way : 0,
      iCh: main ? main.chance : null,
      iStill: still,
      iUpCh: up ? up.chance : 0,
      iDnCh: dn ? dn.chance : 0,
      iUpD: up ? (fc.level(up) - P) / atr : null,
      iDnD: dn ? (P - fc.level(dn)) / atr : null,
      iLo: rg ? (P - rg.from) / atr : null,
      iHi: rg ? (rg.to - P) / atr : null,
      kS: (projectedMid(c, t, KIJUN_SPAN, H) - ichi.kijun[t]) / atr,
      tS: (projectedMid(c, t, TENKAN_SPAN, H / 2) - ichi.tenkan[t]) / atr,
      fibDir: wy.fibDir,
      fibR: ok(wy.fibR) ? Math.max(-1, Math.min(2, wy.fibR)) : null,
      struct: pa.struct,
      hhhl: higherHighs(c, pre, t),
      lq1: pa.lq1,
      lq2: pa.lq2,
      lq3: pa.lq3,
      lq5: pa.lq5,
      vt: gr.market,
      cmf: fl.cmf,
      udvr: Math.log(Math.max(0.05, Math.min(20, fl.updown))),
      r1: lr(1),
      r5: lr(5),
      r10: lr(10),
      r20: lr(20),
      r60: lr(60),
      r120: lr(120),
      m20: (P - pre.ma20[t]) / atr,
      m50: (P - pre.ind.ma50[t]) / atr,
      m200: (P - pre.ind.ma200[t]) / atr,
      atrp: atr / P,
      rsi: pre.ind.rsi[t],
      vr: pre.vavg[t] ? Math.log(Math.max(1, vol) / pre.vavg[t]) : null,
      pos250: hi250 > lo250 ? (P - lo250) / (hi250 - lo250) : null,
      d20h: (hi20 - P) / atr,
      d20l: (P - lo20) / atr,
      cpos: range > 0 ? (P - c[t].low) / range : 0.5,
      body: (P - c[t].open) / atr,
      vr5: pre.mk.vr5[t],
      vr20: pre.mk.vr20[t],
      vm50: pre.mk.vm50[t],
    };
    wy.w.forEach((v, k) => (x[`w${k}`] = v));
    gr.g.forEach((v, k) => (x[`g${k}`] = v));
    Object.assign(x, flowFeatures(c, pre, t, atr));
    return FEATURES.map((k) => round(x[k]));
  }

  /* Dòng tiền từ nến + khối lượng ở phiên t (mọi cửa sổ hữu hạn, ≤ 60 phiên). */
  function flowFeatures(c, pre, t, atr) {
    const d = pre.day;
    const P = c[t].close;
    const x = {
      cmf5: cmfOf(d, t, 5),
      cmf60: cmfOf(d, t, 60),
      ud5: upDownOf(d, t, 5),
      ud60: upDownOf(d, t, 60),
    };
    let v20 = 0;
    for (let k = t - 19; k <= t; k++) v20 += d[k].v;
    x.obv20 = v20 ? (pre.obv[t] - pre.obv[t - 20]) / v20 : 0; // OBV 20 phiên so với tổng KL: tiền vào ròng
    const v5 = mean(d, t, 5, (b) => b.v);
    const v20a = mean(d, t, 20, (b) => b.v);
    x.vtr = v20a ? Math.log(Math.max(1, v5) / v20a) : null; // KL 5 phiên so với 20 phiên
    // 5 phiên gần nhất: nỗ lực (KL so với TB) trừ kết quả (biên độ so với ATR) — Wyckoff "effort vs result";
    // phiên KL lớn nhất 5 phiên kèm chiều nến; 20 phiên: số phiên KL lớn tăng trừ số phiên KL lớn giảm.
    let effort = 0;
    let result = 0;
    let net = 0;
    let climax = 0;
    let climaxRel = 0;
    for (let k = t - 19; k <= t; k++) {
      const avg = pre.vavg[k];
      if (!avg) continue;
      const rel = d[k].v / avg;
      if (k > t - 5) {
        effort += rel / 5;
        result += (d[k].h - d[k].l) / atr / 5;
        if (rel > climaxRel) {
          climaxRel = rel;
          climax = rel * sign(d[k].c - d[k].o);
        }
      }
      if (rel >= BIG_VOL) net += sign(d[k].c - d[k].o);
    }
    x.effort5 = effort - result;
    x.hv20 = net;
    x.climax5 = climax;
    const vwap = (n) => {
      let pv = 0;
      let vs = 0;
      for (let k = t - n + 1; k <= t; k++) {
        pv += ((d[k].h + d[k].l + d[k].c) / 3) * d[k].v;
        vs += d[k].v;
      }
      return vs ? pv / vs : null;
    };
    const w20 = vwap(20);
    const w60 = vwap(60);
    x.vw20 = w20 ? (P - w20) / atr : null;
    x.vw60 = w60 ? (P - w60) / atr : null;
    x.wickU = (d[t].h - Math.max(d[t].o, d[t].c)) / atr; // râu trên: bị bán xuống
    x.wickL = (Math.min(d[t].o, d[t].c) - d[t].l) / atr; // râu dưới: được đỡ lên
    x.body3 = (d[t].c - d[t - 2].o) / atr;
    const range = (k) => d[k].h - d[k].l;
    let narrowest = 1;
    for (let k = t - 6; k < t; k++) if (range(k) <= range(t)) narrowest = 0;
    x.nr7 = narrowest; // biên độ hẹp nhất 7 phiên: nén
    x.inside = d[t].h <= d[t - 1].h && d[t].l >= d[t - 1].l ? 1 : 0;
    return x;
  }

  /* Bộ lọc đa khung ở phiên t: xu hướng VNINDEX (1 tăng, −1 giảm, 0) và mây Ichimoku khung Tuần (tuần đã đóng). */
  function frames(c, pre, t) {
    return { market: pre.market[t], weekCloud: weeklyCloud(pre.week.bars, pre.week.lastWeek[t]) };
  }

  /* Báo theo phía side (1 lên, −1 xuống) có ngược khung lớn không. Trả null khi được báo, còn lại là lý do bị chặn. */
  function blocked(side, f) {
    if (side > 0 && f.market === -1) return "VNINDEX đang giảm";
    if (side < 0 && f.market === 1) return "VNINDEX đang tăng";
    if (f.weekCloud === -side) return side > 0 ? "giá dưới mây Ichimoku khung Tuần" : "giá trên mây Ichimoku khung Tuần";
    return null;
  }

  /* ---------- Mô hình ---------- */

  /* Ô của cây: 0 là thiếu số, còn lại 1 + số ngưỡng nhỏ hơn giá trị (như lúc học). */
  function binOf(v, cuts) {
    if (!ok(v)) return 0;
    let lo = 0;
    let hi = cuts.length;
    while (lo < hi) {
      const m = (lo + hi) >> 1;
      if (v > cuts[m]) lo = m + 1;
      else hi = m;
    }
    return lo + 1;
  }

  /* Cây lưu gọn: lá là số; nút là [cột, ô, thiếu số đi trái (1/0), trái, phải]. */
  function leaf(node, bins) {
    let t = node;
    while (Array.isArray(t)) {
      const b = bins[t[0]];
      t = (b === 0 ? t[2] === 1 : b <= t[1]) ? t[3] : t[4];
    }
    return t;
  }

  function gbmProb(g, x) {
    const bins = x.map((v, f) => binOf(v, g.cuts[f]));
    let s = g.base;
    for (const tree of g.trees) s += g.lr * leaf(tree, bins);
    return 1 / (1 + Math.exp(-s));
  }

  function logitProb(m, x) {
    let s = m.w[0];
    for (let f = 0; f < x.length; f++) {
      const z = ok(x[f]) ? Math.max(-5, Math.min(5, (x[f] - m.mu[f]) / m.sd[f])) : 0;
      s += m.w[f + 1] * z;
    }
    return 1 / (1 + Math.exp(-s));
  }

  /* Xác suất chạm +1 ATR trước (0–1): trung bình của cây tăng cường và logistic. null khi mô hình không khớp bảng đặc trưng. */
  function probability(model, x) {
    if (!model || !x || !Array.isArray(model.features) || model.features.join() !== FEATURES.join()) return null;
    const parts = [];
    // gbm: một mô hình hoặc nhiều mô hình học với hạt giống khác nhau (lấy trung bình trước, rồi mới gộp với logistic)
    if (Array.isArray(model.gbm)) parts.push(model.gbm.reduce((a, g) => a + gbmProb(g, x), 0) / model.gbm.length);
    else if (model.gbm) parts.push(gbmProb(model.gbm, x));
    if (model.logit) parts.push(logitProb(model.logit, x));
    return parts.length ? parts.reduce((a, b) => a + b, 0) / parts.length : null;
  }

  /* Nến tuần đã đóng và chỉ số tuần đã đóng gần nhất trước tuần của nến cuối. */
  function weekAt(candles) {
    const { bars, lastWeek } = weeks(candles);
    return [bars, lastWeek[candles.length - 1]];
  }

  /* Dự đoán ở nến cuối. candles: nến ngày (cả chuỗi đang có); vni: VNINDEX ghép theo phiên (ctx.closes). Trả null khi không đủ
   * dữ liệu hoặc chưa có mô hình; { p, side, strong, price, atr, up, down, model } khi có. */
  function predictLast(candles, vni, model = globalThis.HocMayModel) {
    if (!model || !globalThis.TongHop || candles.length < MIN_BARS) return null;
    const from = Math.max(0, candles.length - LOOK);
    const recent = candles.slice(from);
    const pre = prepare(recent, vni ? vni.slice(from) : null);
    const t = recent.length - 1;
    const x = features(recent, pre, t, forecastAt(candles, candles.length - 1));
    const p = probability(model, x);
    if (p === null) return null;
    const atr = pre.atr[t];
    const price = recent[t].close;
    const side = p >= 0.5 ? 1 : -1;
    // Khung lớn: tuần lấy từ cả chuỗi (mây tuần cần ~80 tuần), thị trường từ phần chuẩn bị
    const f = { market: pre.market[t], weekCloud: weeklyCloud(...weekAt(candles)) };
    const gate = model.gate ? blocked(side, f) : null;
    return {
      p,
      side,
      confident: Math.abs(p - 0.5) >= model.tier.edge,
      blocked: gate,
      strong: !gate && Math.abs(p - 0.5) >= model.tier.edge,
      price,
      atr,
      up: price + atr,
      down: price - atr,
      model,
    };
  }

  globalThis.HocMay = { H, WINDOW, MIN_BARS, FEATURES, prepare, forecastAt, features, frames, blocked, probability, predictLast, binOf, leaf };
  if (typeof module !== "undefined" && module.exports) module.exports = globalThis.HocMay;
})(globalThis.Indicators);
