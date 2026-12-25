/* Học máy dự phóng: phần mô hình học từ dữ liệu quá khứ của Ichimoku dự phóng (không phải chỉ báo riêng, không có trong hộp ƒx)
 * Câu hỏi mô hình trả lời (tiêu chí người dùng chọn): trong 10 phiên tới, giá chạm mức +1 ATR trước hay chạm −1 ATR trước.
 * Người dùng yêu cầu 25/12/2026: gộp Dự phóng với Trợ lý AI, dùng học máy huấn luyện trên quá khứ, đo lại liên tục, nâng xác suất
 *   đúng lên mức cao nhất đo được. Ô Tổng hợp (tong-hop.js) ghi thêm một dòng "Học máy"; dòng gửi trợ lý AI cũng có số này.
 *
 * File này dùng chung cho trình duyệt và cho bộ huấn luyện (hoc_may/ chạy bằng Node): bảng đặc trưng tính ở một chỗ duy nhất
 *   nên mô hình đọc đúng thứ nó đã học. Mô hình (cây tăng cường + hồi quy logistic, lấy trung bình hai xác suất) nằm ở
 *   hoc-may-model.js do hoc_may/huan_luyen.js sinh ra; file đó cũng ghi ngưỡng "tin cao" và số đo ngoài mẫu.
 *
 * Kết quả nghiên cứu (120 mã thanh khoản, khung Ngày, 25/12/2026; chọn cấu hình trên 2018–2024, kiểm MỘT lần trên 2025–2026):
 *   - Tính chung mọi phiên: đúng 50–52/100, không hơn tung đồng xu. Vì vậy chỉ nói khi mô hình "tin cao".
 *   - 5% số phiên mô hình tự tin nhất: đúng 58/100 (2018–2024) và 61/100 (2025–2026, dữ liệu mô hình chưa thấy). Không đạt
 *     65–70 như người dùng đặt ra ban đầu; đây là mức cao nhất đo được thật. Nhóm 5–10% kế tiếp chỉ còn 53/100 nên không dùng.
 *   - Đã thử và bỏ: đoán lên/xuống 5–20 phiên (49–51/100), đoán mạnh/yếu hơn VNINDEX (trượt ở 2025–2026), vùng giá do học máy
 *     ước (không hẹp hơn vùng theo ATR ở cùng độ phủ 80%).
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

  // Thứ tự cột của bảng đặc trưng. Mô hình lưu danh sách tên riêng; tên phải khớp, không khớp thì không dự đoán.
  const FEATURES = [
    "iWay", "iCh", "iStill", "iUpCh", "iDnCh", "iUpD", "iDnD", "iLo", "iHi", "kS", "tS",
    "w0", "w1", "w2", "w3", "w4", "w5", "w6", "fibDir", "fibR",
    "struct", "hhhl", "lq1", "lq2", "lq3", "lq5",
    "g0", "g1", "g2", "g3", "g4", "g5", "vt", "cmf", "udvr",
    "r1", "r5", "r10", "r20", "r60", "r120", "m20", "m50", "m200", "atrp", "rsi", "vr", "pos250", "d20h", "d20l", "cpos", "body",
    "vr5", "vr20", "vm50",
  ];

  const round = (v) => (ok(v) ? Math.round(v * 10 ** ROUND) / 10 ** ROUND : null);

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
    return FEATURES.map((k) => round(x[k]));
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
    if (model.gbm) parts.push(gbmProb(model.gbm, x));
    if (model.logit) parts.push(logitProb(model.logit, x));
    return parts.length ? parts.reduce((a, b) => a + b, 0) / parts.length : null;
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
    return {
      p,
      side: p >= 0.5 ? 1 : -1,
      strong: Math.abs(p - 0.5) >= model.tier.edge,
      price,
      atr,
      up: price + atr,
      down: price - atr,
      model,
    };
  }

  globalThis.HocMay = { H, WINDOW, MIN_BARS, FEATURES, prepare, forecastAt, features, probability, predictLast, binOf, leaf };
  if (typeof module !== "undefined" && module.exports) module.exports = globalThis.HocMay;
})(globalThis.Indicators);
