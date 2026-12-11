/* Lõi chỉ báo kỹ thuật: hàm tính dùng chung (TA) + sổ đăng ký chỉ báo (Indicators).
 *
 * Không đụng tới DOM hay biểu đồ nên chạy được cả trên trình duyệt lẫn Node (test).
 * Quy ước: mọi hàm trả mảng cùng độ dài với đầu vào, ô chưa đủ dữ liệu = null.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md
 *
 * Mỗi chỉ báo nằm trong một file riêng (ichimoku.js, ma.js, ...) và tự đăng ký bằng
 * Indicators.register({...}) với các trường:
 *   id        mã định danh, ví dụ "ichimoku"
 *   name      tên đầy đủ (tên nhóm trong hộp chọn chỉ báo)
 *   short     tên ngắn (trên thanh tham số)
 *   pane      "price" = vẽ chồng lên biểu đồ giá, "own" = pane riêng bên dưới
 *   params    [{ key, short, label, type: "int" | "number" | "select", default, min, max, step, options }]
 *             short: nhãn trên thanh tham số; label: mô tả đầy đủ
 *   plots     [{ key, label, type: "line" | "cloud", color, color2, width, offset(p), upper, lower }]
 *             offset(p): số phiên dịch đi khi vẽ (dương = tới trước, âm = lùi lại)
 *   levels    [số] – đường ngang tham chiếu cho chỉ báo pane riêng (ví dụ RSI 70/30)
 *   label(p)  nhãn ngắn kèm tham số, ví dụ "RSI 14"
 *   compute(candles, p) → { [plot.key]: number[] }  – giá trị tại chính phiên tính, CHƯA dịch
 */

(function (root) {
  "use strict";

  const valid = (v) => typeof v === "number" && Number.isFinite(v);
  const blank = (n) => new Array(n).fill(null);

  /* Vị trí phần tử hợp lệ đầu tiên (chuỗi như MACD có đoạn null ở đầu). */
  function firstValid(values) {
    for (let i = 0; i < values.length; i++) if (valid(values[i])) return i;
    return values.length;
  }

  const TA = {
    /* SMA: tổng n phiên ÷ n. */
    sma(values, n) {
      const out = blank(values.length);
      const start = firstValid(values);
      let sum = 0;
      for (let i = start; i < values.length; i++) {
        sum += values[i];
        if (i - start >= n) sum -= values[i - n];
        if (i - start >= n - 1) out[i] = sum / n;
      }
      return out;
    },

    /* EMA: EMA hôm qua + α × (giá hôm nay − EMA hôm qua), α = 2 ÷ (n + 1); EMA đầu tiên = SMA. */
    ema(values, n) {
      return smoothed(values, n, 2 / (n + 1));
    },

    /* RMA (Wilder): RMA hôm qua + (giá trị hôm nay − RMA hôm qua) ÷ n.
     * Tài liệu không nêu giá trị đầu; dùng SMA n phiên đầu như TradingView. */
    rma(values, n) {
      return smoothed(values, n, 1 / n);
    },

    /* WMA: trọng số n, n−1, …, 1 (phiên gần nhất nặng nhất) ÷ (1 + 2 + … + n). */
    wma(values, n) {
      const out = blank(values.length);
      const start = firstValid(values);
      const denom = (n * (n + 1)) / 2;
      for (let i = start + n - 1; i < values.length; i++) {
        let acc = 0;
        for (let k = 0; k < n; k++) acc += (n - k) * values[i - k];
        out[i] = acc / denom;
      }
      return out;
    },

    /* Giá trị lớn nhất / nhỏ nhất trong n phiên gần nhất (tính cả phiên hôm nay). */
    highest(values, n) {
      return windowed(values, n, (a, b) => (b > a ? b : a));
    },
    lowest(values, n) {
      return windowed(values, n, (a, b) => (b < a ? b : a));
    },

    /* (Đỉnh cao nhất n phiên + Đáy thấp nhất n phiên) ÷ 2 – dùng cho Ichimoku. */
    midpoint(high, low, n) {
      const hh = TA.highest(high, n);
      const ll = TA.lowest(low, n);
      return hh.map((h, i) => (h === null || ll[i] === null ? null : (h + ll[i]) / 2));
    },

    /* RSI theo Wilder (cùng cách tính với TradingView). */
    rsi(values, n = 14) {
      const out = blank(values.length);
      if (values.length <= n) return out;

      const toRsi = (gain, loss) => (loss === 0 ? 100 : 100 - 100 / (1 + gain / loss));

      let gain = 0;
      let loss = 0;
      for (let i = 1; i <= n; i++) {
        const d = values[i] - values[i - 1];
        if (d >= 0) gain += d; else loss -= d;
      }
      gain /= n;
      loss /= n;
      out[n] = toRsi(gain, loss);

      for (let i = n + 1; i < values.length; i++) {
        const d = values[i] - values[i - 1];
        gain = (gain * (n - 1) + (d > 0 ? d : 0)) / n;
        loss = (loss * (n - 1) + (d < 0 ? -d : 0)) / n;
        out[i] = toRsi(gain, loss);
      }
      return out;
    },
  };

  /* Trung bình mũ dùng chung cho EMA/RMA: khởi đầu bằng SMA n phiên hợp lệ đầu tiên. */
  function smoothed(values, n, alpha) {
    const out = blank(values.length);
    const start = firstValid(values);
    const seedAt = start + n - 1;
    if (seedAt >= values.length) return out;
    let acc = 0;
    for (let i = start; i <= seedAt; i++) acc += values[i];
    let prev = acc / n;
    out[seedAt] = prev;
    for (let i = seedAt + 1; i < values.length; i++) {
      prev = prev + alpha * (values[i] - prev);
      out[i] = prev;
    }
    return out;
  }

  function windowed(values, n, pick) {
    const out = blank(values.length);
    for (let i = n - 1; i < values.length; i++) {
      let best = values[i];
      for (let k = 1; k < n; k++) best = pick(best, values[i - k]);
      out[i] = best;
    }
    return out;
  }

  /* ---------- Sổ đăng ký chỉ báo ---------- */

  const defs = new Map();

  const Indicators = {
    TA,

    register(def) {
      if (!def || !def.id) throw new Error("Chỉ báo cần có id");
      if (defs.has(def.id)) throw new Error(`Chỉ báo ${def.id} đã được đăng ký`);
      defs.set(def.id, def);
      return def;
    },

    get(id) {
      return defs.get(id);
    },

    list() {
      return [...defs.values()];
    },

    /* Tham số mặc định của một chỉ báo, có thể đè bằng overrides (đã kiểm tra hợp lệ). */
    defaults(def, overrides) {
      const base = {};
      for (const p of def.params) base[p.key] = p.default;
      return overrides ? Indicators.normalize(def, { ...base, ...overrides }) : base;
    },

    /* Chuẩn hóa tham số: ép kiểu, kẹp trong [min, max]; giá trị hỏng → mặc định. */
    normalize(def, raw) {
      const out = {};
      for (const p of def.params) out[p.key] = normalizeParam(p, raw ? raw[p.key] : undefined);
      return out;
    },

    /* Kiểm tra một giá trị người dùng nhập; trả { ok, value }. */
    check(param, rawValue) {
      if (param.type === "select") {
        const ok = param.options.some((o) => optionValue(o) === rawValue);
        return { ok, value: ok ? rawValue : param.default };
      }
      const num = typeof rawValue === "number" ? rawValue : Number(String(rawValue ?? "").trim() || NaN);
      if (!valid(num)) return { ok: false, value: param.default };
      if (param.type === "int" && !Number.isInteger(num)) return { ok: false, value: param.default };
      if ((param.min !== undefined && num < param.min) || (param.max !== undefined && num > param.max)) {
        return { ok: false, value: param.default };
      }
      return { ok: true, value: num };
    },

    /* Tính một chỉ báo theo id với tham số (thiếu thì lấy mặc định). */
    compute(id, candles, params) {
      const def = defs.get(id);
      if (!def) throw new Error(`Chưa có chỉ báo ${id}`);
      return def.compute(candles, Indicators.normalize(def, params));
    },
  };

  const optionValue = (o) => (typeof o === "object" ? o.value : o);

  function normalizeParam(p, value) {
    if (p.type === "select") {
      return p.options.some((o) => optionValue(o) === value) ? value : p.default;
    }
    let num = typeof value === "number" ? value : Number(value);
    if (!valid(num)) return p.default;
    if (p.type === "int") num = Math.round(num);
    if (p.min !== undefined) num = Math.max(p.min, num);
    if (p.max !== undefined) num = Math.min(p.max, num);
    return num;
  }

  root.TA = TA;
  root.Indicators = Indicators;
  if (typeof module !== "undefined" && module.exports) module.exports = { TA, Indicators };
})(globalThis);
