/* Lõi chỉ báo kỹ thuật: hàm tính dùng chung (TA) + sổ đăng ký chỉ báo (Indicators).
 *
 * Không đụng tới DOM hay biểu đồ nên chạy được cả trên trình duyệt lẫn Node (test).
 * Quy ước: mọi hàm trả mảng cùng độ dài với đầu vào, ô chưa đủ dữ liệu = null.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md
 *
 * Mỗi chỉ báo nằm trong một file riêng (ichimoku.js, ma.js, ...) và tự đăng ký bằng
 * Indicators.register({...}) với các trường:
 *   id        mã định danh, ví dụ "ichimoku"
 *   name      tên đầy đủ (hộp tìm chỉ báo, tiêu đề popup cài đặt)
 *   short     tên ngắn
 *   desc      "Dùng để" theo tài liệu; keywords: từ khóa tìm kiếm thêm
 *   pane      "price" = vẽ theo mức giá (mặc định nằm trên nến), "own" = có thang đo riêng (mặc định pane riêng bên dưới).
 *             Người dùng đổi chỗ được cho cả hai loại (chart-indicators.js lo, chỉ báo không cần biết)
 *   home      chỗ đặt mặc định khác với pane: "over" = chồng lên khung nến, nền trong suốt (Khối lượng); "own" = pane riêng
 *   format   "volume" = số dạng gọn (8,77 M) trên chú thích và trục; precision: số chữ số thập phân
 *   front    true – chồng lên nến thì nằm trên nến (Khối lượng); không có thì cột chồng lên nến nằm sau nến
 *   paneHeight chiều cao pane riêng (px); pinBottom: pane riêng luôn nằm dưới cùng (Khối lượng)
 *   builtin   chỉ báo mặc định: luôn có trên biểu đồ, chỉ một bản, ẩn được nhưng không xóa
 *   pinValues giá trị luôn hiện trên chú thích; không khai báo thì chỉ hiện khi rê chuột, cho đỡ rối
 *   hideValues chú thích chỉ ghi tên, không ghi số kể cả khi rê chuột (Bạch tuộc: bảy con số che hết khung); số vẫn có ở ô giải thích
 *   collapseHidden  ẩn = tắt hẳn: gỡ pane riêng thay vì để trống
 *   params    [{ key, short, label, type: "int" | "number" | "select" | "symbol", default, min, max, step, options, hint }]
 *             symbol: mã dạng SÀN:MÃ (ví dụ HOSE:VNINDEX); hint: câu giải thích khi rê chuột vào dòng ở bảng ⚙
 *   sections  [{ title, note, params: [key], plots: [key], table() }] – cài đặt chia nhiều tab thay cho một tab Thông số (Ichimoku Trịnh
 *             Phát); note: title của tab; table() → { head, rows, notes } là bảng chỉ đọc. Tab Chức năng (ẩn hiện, vị trí) luôn có.
 *             Tham số, plot không nằm trong tab nào thì vào tab đầu. forecast: true – tab chỉ có khi dự phóng đang bật
 *   mergedInto id chỉ báo mà chỉ báo này đã nhập vào: không còn trong danh sách để chọn, chỉ giữ phần tính
 *   forecastPlots, forecastParams  phần vẽ, tham số của dự phóng: chỉ có tác dụng khi bật ở nút Dự phóng (Ichimoku)
 *   plots     [{ key, label, type, color, color2, names, alpha, width, weight, offset(p), gaps, upper, lower,
 *                colorBy, split(p), dots, bare, visible, reach(p) }]
 *             names: [tên màu chính, tên màu thứ hai] hiện ở hộp chỉnh màu (VPVR: mua, bán)
 *             type: "line" (mặc định) | "histogram" (color: dương, color2: âm) | "cloud" (tô giữa upper, lower)
 *                   | "profile" (hồ sơ khối lượng; color: mua, color2: bán) | "levels" (các mức giá nằm ngang)
 *                   | "draw" (hình vẽ tự do: đường gấp khúc, vùng giá; xem drawShapes trong chart-indicators.js)
 *             offset(p): số phiên dịch đi khi vẽ (dương = tới trước, âm = lùi lại)
 *             weight: mức đậm mặc định 1–4 của đường trong hình "draw"; không khai báo = hình không có đường nào.
 *                     Plot "line" lấy theo weight nếu có, không thì theo width (1 px = mức 2)
 *             gaps: ngắt đường ở chỗ không có giá trị (SuperTrend)
 *             colorBy: tô theo dấu của chuỗi khác, âm → color2. Histogram: từng cột (Khối lượng: hướng nến); đường: từng đoạn
 *                     theo phiên cuối đoạn như split (cặp ngoài Bạch tuộc: đi xuống)
 *             dots: chỉ chấm tại các điểm có giá trị, không nối thành đường (chấm xanh Bạch tuộc)
 *             axisLabel: false = không ghi số cuối trên trục giá (cột, chấm thưa: số cuối là của phiên cũ)
 *             split(p): đường đổi màu theo ngưỡng: đoạn có phiên cuối > split(p) tô color2, còn lại color (Ulcer Index)
 *             bare: chú thích chỉ ghi số; visible: false = mặc định ẩn
 *             note(p, ahead): câu giải thích hiện khi rê chuột vào đường, ahead = số nến kể từ nến cuối (> 0 là tương lai).
 *                     Không khai báo thì hiện `desc` của chỉ báo. Đường trong hình "draw" tự mang name, note
 *             reach(p): số phiên tương lai mà hình "draw" chiếm (để chừa chỗ bên phải biểu đồ)
 *   levels    [số] hoặc (p) → [số] – đường ngang tham chiếu nét đứt cho chỉ báo pane riêng (RSI 70/30; PSY theo tham số)
 *   scope     "visible" = chỉ tính trên các nến đang hiện (VPVR), tính lại khi kéo biểu đồ
 *   needs(p)  [mã] – dữ liệu mã khác cần tải (Correlation); lấy qua ctx.closes(mã)
 *   frames    true – cần nến khung khác của chính mã đang xem; lấy qua ctx.source("60" hoặc "D"), chưa có thì null
 *   ctx       ngoài closes, source: timing = true thì Ichimoku dự phóng tính cả vùng thời gian, Fibonacci; drawn = các
 *             trendline người xem vẽ tay, [{ name, at: (nến) → giá }]. Thiếu thì bỏ qua (test, đo trên quá khứ)
 *   label(p)  nhãn ngắn kèm tham số, ví dụ "RSI 14"
 *   legend(out, p) → [{ label, value, to, text }] – giá trị cố định cho chú thích (ví dụ POC của VPVR);
 *             có `to` thì ghi khoảng value–to, có `text` thì ghi thêm chữ phía sau
 *   card(out, p) → { tone, title, lines, foot, rows } | null – ô nhỏ nổi ở góc trên bên phải pane (Tổng hợp của Ichimoku dự phóng);
 *             tone 1 / −1 / 0 tô màu tiêu đề; rows không hiện, để nơi khác đọc qua find(type).card
 *   cardPlot  key của plot giữ việc ẩn hiện ô nhỏ (plot "draw" không vẽ gì); không khai báo thì ô hiện khi chỉ báo hiện
 *   compute(candles, p, ctx) → { [plot.key]: number[] | dữ liệu vẽ }
 *             giá trị đặt tại chính phiên tính, CHƯA dịch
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

  const DAY = 86400;
  const HOUR = 3600;

  const TA = {
    /* Đầu tuần (thứ Hai, "W"), đầu tháng (mùng 1, "M") hoặc đầu buổi giao dịch ("240") chứa thời điểm t, unix giây UTC.
     * Khung 4 giờ: mỗi phiên hai nến, sáng từ 9:00 và chiều từ 13:00 giờ Việt Nam (2:00 và 6:00 UTC). Mốc chia là
     * 12:00 chứ không phải 13:00 vì chỉ số có nến mở lúc 12:45. */
    periodStart(t, res) {
      const day = Math.floor(t / DAY);
      if (res === "240") return day * DAY + (t % DAY < 5 * HOUR ? 2 : 6) * HOUR;
      if (res === "W") return (day - ((day + 3) % 7)) * DAY; // 01/01/1970 là thứ Năm
      const d = new Date(day * DAY * 1000);
      return Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1) / 1000;
    },

    /* Nến ngày → nến tuần ("W") / tháng ("M"); nến phút/giờ → nến 4 giờ ("240"). Thời điểm của nến là đầu kỳ, để hai mã luôn ghép được với nhau
     * kể cả khi một mã nghỉ giao dịch phiên đầu kỳ. Nến cuối là kỳ đang chạy. */
    group(candles, res) {
      const out = [];
      for (const c of candles) {
        const time = TA.periodStart(c.time, res);
        const bar = out[out.length - 1];
        if (!bar || bar.time !== time) {
          out.push({ ...c, time });
          continue;
        }
        bar.high = Math.max(bar.high, c.high);
        bar.low = Math.min(bar.low, c.low);
        bar.close = c.close;
        if (valid(c.volume)) bar.volume = (bar.volume || 0) + c.volume;
      }
      return out;
    },

    /* Nến Heikin Ashi (kiểu vẽ của trang Lãi suất): đóng = (O + H + L + C) / 4; mở = (mở HA trước + đóng HA trước) / 2, nến
     * đầu là (O + C) / 2; cao, thấp = cao nhất, thấp nhất trong H, L thật và mở, đóng HA. Trả mảng mới, giữ time. */
    heikinAshi(candles) {
      const out = [];
      for (const c of candles) {
        const close = (c.open + c.high + c.low + c.close) / 4;
        const prev = out[out.length - 1];
        const open = prev ? (prev.open + prev.close) / 2 : (c.open + c.close) / 2;
        out.push({ time: c.time, open, high: Math.max(c.high, open, close), low: Math.min(c.low, open, close), close });
      }
      return out;
    },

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

    /* Tổng n phiên gần nhất; null nếu trong cửa sổ có ô thiếu. */
    sum(values, n) {
      const out = blank(values.length);
      for (let i = n - 1; i < values.length; i++) {
        let acc = 0;
        let ok = true;
        for (let k = 0; k < n; k++) {
          if (!valid(values[i - k])) { ok = false; break; }
          acc += values[i - k];
        }
        if (ok) out[i] = acc;
      }
      return out;
    },

    /* (x hôm nay + 2 × x 1 phiên trước + 2 × x 2 phiên trước + x 3 phiên trước) ÷ 6 – dùng cho RVGI. */
    swma4(values) {
      return values.map((v, i) => {
        if (i < 3) return null;
        const w = [v, values[i - 1], values[i - 2], values[i - 3]];
        return w.every(valid) ? (w[0] + 2 * w[1] + 2 * w[2] + w[3]) / 6 : null;
      });
    },

    /* True Range: số lớn nhất trong (H − L), |H − C hôm qua|, |L − C hôm qua|. Phiên đầu chưa có C hôm qua → null. */
    trueRange(candles) {
      return candles.map((c, i) => {
        if (i === 0) return null;
        const prev = candles[i - 1].close;
        return Math.max(c.high - c.low, Math.abs(c.high - prev), Math.abs(c.low - prev));
      });
    },

    /* ATR: RMA của True Range. */
    atr(candles, n) {
      return TA.rma(TA.trueRange(candles), n);
    },

    /* Từng cửa sổ n phiên đủ dữ liệu → fn(các giá trị từ cũ tới mới). Dùng được cho chuỗi có null (highest, lowest thì không). */
    window(values, n, fn) {
      const out = blank(values.length);
      let run = 0; // số phiên có giá trị liền nhau tính tới i
      for (let i = 0; i < values.length; i++) {
        run = valid(values[i]) ? run + 1 : 0;
        if (run >= n) out[i] = fn(values.slice(i - n + 1, i + 1));
      }
      return out;
    },

    /* Ghép nhiều chuỗi cùng độ dài theo từng phiên; phiên nào có chuỗi trống hoặc kết quả không phải số thì null. */
    zip(fn, ...lists) {
      return lists[0].map((_, i) => {
        const row = lists.map((l) => l[i]);
        if (!row.every(valid)) return null;
        const v = fn(...row);
        return valid(v) ? v : null;
      });
    },

    /* Giá trị của k phiên trước. */
    ref(values, k) {
      return values.map((_, i) => (i >= k ? values[i - k] : null));
    },

    /* Độ lệch chuẩn n phiên, chia n (như Bollinger). */
    stdev(values, n) {
      return TA.window(values, n, (w) => {
        const mean = w.reduce((a, b) => a + b, 0) / n;
        return Math.sqrt(w.reduce((a, b) => a + (b - mean) ** 2, 0) / n);
      });
    },

    /* Vị trí của x trong biên độ [thấp, cao], 0–100; biên độ 0 thì 50 (như Stochastic của services/indicators.py). */
    percentIn(x, low, high) {
      return TA.zip((v, l, h) => (h === l ? 50 : (100 * (v - l)) / (h - l)), x, low, high);
    },

    /* Đường hồi quy của n giá trị (cũ tới mới): { end: mức ở phiên cuối, slope: độ dốc mỗi phiên, r2, error: độ lệch chuẩn phần dư (chia n) }. */
    fit(w) {
      const n = w.length;
      const mx = (n - 1) / 2;
      const my = w.reduce((a, b) => a + b, 0) / n;
      let [xy, xx, yy] = [0, 0, 0];
      w.forEach((y, x) => {
        xy += (x - mx) * (y - my);
        xx += (x - mx) ** 2;
        yy += (y - my) ** 2;
      });
      const slope = xx ? xy / xx : 0;
      const rest = Math.max(0, yy - slope * xy);
      return { end: my + slope * (n - 1 - mx), slope, r2: yy ? 1 - rest / yy : 0, error: Math.sqrt(rest / n) };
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

    /* Các chỉ báo người dùng chọn được; bỏ chỉ báo đã nhập vào chỉ báo khác (def.mergedInto: vẫn tính được qua get, compute). */
    list() {
      return [...defs.values()].filter((d) => !d.mergedInto);
    },

    /* Id đang dùng của một chỉ báo trong bản lưu cũ: chỉ báo đã nhập vào chỉ báo khác thì là chỉ báo kia. */
    current(id) {
      return defs.get(id)?.mergedInto || id;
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
      if (param.type === "symbol") {
        const value = String(rawValue ?? "").trim().toUpperCase();
        const ok = SYMBOL.test(value);
        return { ok, value: ok ? value : param.default };
      }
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

    /* Tính một chỉ báo theo id với tham số (thiếu thì lấy mặc định); ctx: dữ liệu thêm (Correlation). */
    compute(id, candles, params, ctx) {
      const def = defs.get(id);
      if (!def) throw new Error(`Chưa có chỉ báo ${id}`);
      return def.compute(candles, Indicators.normalize(def, params), ctx);
    },
  };

  const optionValue = (o) => (typeof o === "object" ? o.value : o);
  const SYMBOL = /^[A-Z0-9_.!\-]+:[A-Z0-9_.!\-]+$/;

  function normalizeParam(p, value) {
    if (p.type === "symbol") {
      const text = String(value ?? "").trim().toUpperCase();
      return SYMBOL.test(text) ? text : p.default;
    }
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
