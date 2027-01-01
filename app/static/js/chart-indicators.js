/* Vẽ chỉ báo (indicators/*.js) lên TradingView Lightweight Charts v5.
 *
 * Mỗi chỉ báo trên biểu đồ là một "instance": định nghĩa + tham số + kiểu vẽ + ẩn/hiện.
 * Thêm được nhiều lần cùng một chỉ báo (ví dụ SMA 20 và SMA 50). Lớp này dựng:
 *   - hộp tìm chỉ báo (nút "ƒx Chỉ báo"): gõ để lọc, bấm để thêm vào biểu đồ;
 *   - chú thích ở góc trái mỗi pane: chỉ có tên; rê chuột vào mới hiện giá trị và nút ẩn/hiện, cài đặt, xóa;
 *   - nhãn chữ trên đường, vùng giá, mức giá: ẩn, rê chuột vào hình nào thì hiện nhãn của hình đó;
 *   - ô giải thích khi rê chuột vào một đường: tên, giá trị, cách tính (note của plot);
 *   - khối lượng và 6 nhóm chỉ báo bật một lần cả nhóm (khai báo ở indicators/groups.js, hàng nút ở chart-groups.js);
 *   - popup cài đặt riêng cho từng chỉ báo: chọn pane ở đầu popup, tab Đầu vào (tham số) và Hiển thị (đường, độ đậm, màu),
 *     Áp dụng / OK mới vẽ lại, Hủy trả về như lúc mở;
 * và lo phần vẽ: series cho đường / histogram / mây, primitive cho hồ sơ khối lượng, các mức giá và hình vẽ tự do,
 * chỗ đặt do người dùng chọn cho mọi chỉ báo (trên khung nến hoặc pane riêng), dịch đường theo offset (sinh phiên tương lai khi cần),
 * tính lại khi dữ liệu đổi, lưu danh sách chỉ báo vào localStorage (mỗi tab biểu đồ một danh sách, xem chart-tabs.js).
 */

(function (root) {
  "use strict";

  const { tabKey } = root.ChartTabs || require("./chart-tabs.js");
  const Groups = root.IndicatorGroups || require("./indicators/groups.js");

  const DAY = 86400;
  const STORAGE_KEY = "stockboard.indicators.v3"; // bản cũ (v1, v2) bỏ qua: bắt đầu lại từ mặc định
  const HEX = /^#[0-9a-f]{6}$/i;
  const PALETTE = ["#f5a623", "#2962ff", "#e040fb", "#00bcd4", "#ff7043", "#8bc34a", "#ffeb3b", "#ab47bc"];
  const PANE_SEPARATOR = 1; // px giữa hai pane
  const AUTO_SIZE = 20; // px: cỡ nút A ở đáy trục giá của khung chỉ báo, khớp .pane-auto trong style.css
  const REF = "~close"; // đường giá đóng cửa trong pane riêng của chỉ báo vẽ theo giá
  const REF_COLOR = "#9598a1";
  const DOT_RADIUS = 3; // px: bán kính chấm của plot.dots (chấm xanh Bạch tuộc), thấy rõ mà không che đường
  // Chỉ báo có thang riêng (MACD của cổ phiếu ~1.500): từ mức này trở lên trục bỏ phần lẻ. Trục giá rộng theo nhãn dài nhất của mọi
  // khung, thêm ",25" là cả cột giá rộng ra (người dùng muốn cột giá gọn, 22/12/2026).
  const WHOLE_FROM = 100;
  // Khối lượng: một đơn vị cho mọi con số của một mã, chọn theo mức thường thấy (trung vị UNIT_BARS nến gần nhất), để cột hôm nay
  // và MA đọc cùng một thước (trước đây "769,1 K" đứng cạnh "11,72 M"). Người dùng yêu cầu ngày 22/12/2026.
  const UNIT_BARS = 60;
  const UNITS = [[1e9, "B"], [1e6, "M"], [1e3, "K"], [1, ""]]; // cùng chữ với fmt.compact

  /* Đơn vị [cỡ, chữ] cho dãy khối lượng: theo trung vị các nến gần nhất có khối lượng. */
  function unitOf(values) {
    const recent = values.slice(-UNIT_BARS).filter((v) => finite(v) && v > 0).sort((a, b) => a - b);
    const usual = recent.length ? recent[Math.floor(recent.length / 2)] : 0;
    return UNITS.find(([size]) => usual >= size) || UNITS[UNITS.length - 1];
  }

  /* Khối lượng ghi theo một đơn vị cố định, ví dụ 0,77 M khi mã thường giao dịch hàng triệu cổ phiếu. */
  function inUnit(v, [size, suffix]) {
    if (!finite(v)) return "—";
    const text = (v / size).toLocaleString("vi-VN", { maximumFractionDigits: size === 1 ? 0 : 2 });
    return suffix ? `${text} ${suffix}` : text;
  }

  /* ---------- Trục thời gian, kéo dài về tương lai khi cần ---------- */

  const isWeekend = (t) => {
    const d = new Date(t * 1000).getUTCDay();
    return d === 0 || d === 6;
  };

  /* Các mốc giờ trong ngày có nến (lấy từ 5 ngày gần nhất), để nến tương lai khung phút/giờ
   * rơi đúng giờ giao dịch thay vì sang giờ nghỉ hay ban đêm. */
  function sessionTemplate(times) {
    const days = new Set();
    const tods = new Set();
    for (let i = times.length - 1; i >= 0; i--) {
      const day = Math.floor(times[i] / DAY);
      if (!days.has(day)) {
        if (days.size === 5) break;
        days.add(day);
      }
      tods.add(times[i] - day * DAY);
    }
    const list = [...tods].sort((a, b) => a - b);
    return list.length > 1 ? list : null;
  }

  /* at(i): thời điểm của phiên thứ i. i ≥ số nến → phiên tương lai: khung Ngày bỏ thứ Bảy, Chủ nhật
   * (không biết ngày lễ); khung Tuần, Tháng sang đầu kỳ kế tiếp; khung phút/giờ lặp lại các mốc giờ giao dịch đã thấy;
   * khung giây cách đều. */
  function makeTimeAxis(times, res) {
    const n = times.length;
    const future = [];
    const intraday = !["D", "W", "M"].includes(res);
    // Nến giây (1S, 5S…) chỉ có ở giây có khớp lệnh và chỉ một phiên: nến tương lai cứ cách đều một khung.
    const seconds = /^\d+S$/.test(String(res)) ? parseInt(res, 10) : 0;
    const template = intraday && !seconds ? sessionTemplate(times) : null;

    function next(t) {
      // 32 ngày kể từ mùng 1 luôn rơi vào tháng sau.
      if (res === "W" || res === "M") return Indicators.TA.periodStart(t + (res === "W" ? 7 : 32) * DAY, res);
      if (!intraday) {
        do t += DAY; while (isWeekend(t));
        return t;
      }
      if (seconds) return t + seconds;
      if (!template) return t + (Number(res) || 1) * 60;
      const day = t - (t % DAY);
      for (const tod of template) if (day + tod > t) return day + tod;
      let d = day;
      do d += DAY; while (isWeekend(d));
      return d + template[0];
    }

    return {
      length: n,
      at(i) {
        if (i < 0 || n === 0) return undefined;
        if (i < n) return times[i];
        while (future.length <= i - n) future.push(next(future.length ? future[future.length - 1] : times[n - 1]));
        return future[i - n];
      },
    };
  }

  const finite = (v) => typeof v === "number" && Number.isFinite(v);

  /* Đặt giá trị tính tại phiên i vào phiên i + offset.
   * gaps: ô trống giữa chừng thành khoảng hở thay vì nối liền hai đầu. Thư viện vẫn nối qua chỗ trống, nên đoạn đó phải vẽ trong
   * suốt: màu của một điểm là màu của đoạn từ điểm đó tới điểm sau. */
  function placeLine(values, offset, axis, gaps) {
    const out = [];
    if (!values) return out;
    let started = false;
    for (let i = 0; i < values.length; i++) {
      const time = axis.at(i + offset);
      if (time === undefined) continue;
      if (finite(values[i])) {
        out.push({ time, value: values[i] });
        started = true;
      } else if (gaps && started) {
        const before = out[out.length - 1];
        if (before.value !== undefined) before.color = "transparent";
        out.push({ time });
      }
    }
    return out;
  }

  /* Đường hai màu: điểm thỏa second(điểm) mang color2, còn lại color. Dùng cho đường đổi màu theo ngưỡng (plot.split, Ulcer Index)
   * và đường tô theo dấu của chuỗi khác (plot.colorBy trên đường, cặp ngoài của Bạch tuộc).
   * Đoạn nối mang màu của phiên CUỐI đoạn, như AmiBroker (đối chiếu ảnh VN30 tuần ngày 24/12/2026: đoạn 13/07 → 20/07/2026 của
   * UI đi từ 4,36 lên 5,20 đã đỏ). Thư viện tô đoạn nối theo màu điểm đầu đoạn, nên màu của điểm k lấy theo điểm k + 1; điểm cuối
   * theo chính nó. Điểm trong suốt (chỗ hở) giữ nguyên. Trả thời điểm của các điểm mang color2 (số trên chú thích tô theo chính phiên đó). */
  function splitColors(data, second, st, alpha = 1) {
    const paint = (c) => (alpha < 1 ? withAlpha(c, alpha) : ink(c));
    const [first, other] = [paint(st.color), paint(st.color2 || st.color)];
    const real = (d) => d !== undefined && d.value !== undefined;
    const marked = new Set();
    for (let k = 0; k < data.length; k++) {
      const d = data[k];
      if (!real(d)) continue;
      if (second(d)) marked.add(d.time);
      if (d.color === "transparent") continue;
      d.color = second(real(data[k + 1]) ? data[k + 1] : d) ? other : first;
    }
    return marked;
  }

  /* Điều kiện color2 của đường hai màu: vượt ngưỡng (split) hoặc chuỗi colorBy của phiên đó < 0. null = đường một màu. */
  function secondOf(plot, params, out, offset, axis) {
    if (plot.split) {
      const threshold = plot.split(params);
      return (d) => d.value > threshold;
    }
    if (!plot.colorBy || typeOf(plot) !== "line") return null;
    const signs = new Map();
    (out[plot.colorBy] || []).forEach((s, i) => {
      const time = axis.at(i + offset);
      if (time !== undefined) signs.set(time, s);
    });
    return (d) => signs.get(d.time) < 0;
  }

  /* Cột tô màu theo dấu của chính giá trị, hoặc của chuỗi `signs` nếu có (khối lượng: hướng nến). */
  function placeHistogram(values, offset, axis, upColor, downColor, signs) {
    const out = [];
    if (!values) return out;
    for (let i = 0; i < values.length; i++) {
      if (!finite(values[i])) continue;
      const time = axis.at(i + offset);
      if (time === undefined) continue;
      const sign = signs ? signs[i] : values[i];
      out.push({ time, value: values[i], color: sign >= 0 ? upColor : downColor });
    }
    return out;
  }

  function placeCloud(upper, lower, offset, axis) {
    const out = [];
    if (!upper || !lower) return out;
    for (let i = 0; i < upper.length; i++) {
      if (!finite(upper[i]) || !finite(lower[i])) continue;
      const time = axis.at(i + offset);
      if (time !== undefined) out.push({ time, upper: upper[i], lower: lower[i] });
    }
    return out;
  }

  /* Giao diện sáng (common.js, Theme): màu trắng hoặc xám rất nhạt (MA200, kịch bản giá, các dự phóng cũ, chữ trên nhãn) đổi sang
   * màu chữ, nếu không thì mất hút trên nền trắng. Màu có sắc (vàng nhạt, xanh nhạt...) giữ nguyên: người dùng tự chọn được.
   * Trong Node (test) không có Theme: luôn là nền tối. */
  const isLight = () => typeof Theme !== "undefined" && Theme.light; // Theme khai báo bằng const nên không nằm trên window
  const INK = "#131722"; // = --text của giao diện sáng
  // Giao diện sáng (người dùng yêu cầu 24/12/2026): màu chọn cho nền tối mà quá sáng (vàng MA 100, DG65, xanh lá nhạt, vàng VPVR...)
  // gần như mất trên nền trắng. Đường, cột, chữ phải nổi trên nền trắng ít nhất MIN_CONTRAST lần (WCAG 2.1, phần không phải chữ là 3:1):
  // thiếu thì tối dần từng bước DARKEN, giữ nguyên sắc màu. Màu xám sáng (trắng của MA 200, mũi tên giá) đổi hẳn sang màu chữ.
  const MIN_CONTRAST = 3;
  const DARKEN = 0.92;
  const inked = new Map(); // màu gốc → màu cho nền sáng; cột MACD tô từng cột nên phải nhớ
  const channel = (v) => ((v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
  const luminance = ([r, g, b]) => 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
  function ink(hex) {
    if (!isLight() || !HEX.test(hex)) return hex;
    const key = hex.toLowerCase();
    if (inked.has(key)) return inked.get(key);
    const n = parseInt(key.slice(1), 16);
    let rgb = [(n >> 16) & 255, (n >> 8) & 255, n & 255];
    const [r, g, b] = rgb;
    let out = INK;
    if (Math.max(r, g, b) - Math.min(r, g, b) >= 40 || 0.3 * r + 0.59 * g + 0.11 * b <= 180) {
      while (1.05 / (luminance(rgb) + 0.05) < MIN_CONTRAST) rgb = rgb.map((v) => Math.floor(v * DARKEN));
      out = `#${rgb.map((v) => v.toString(16).padStart(2, "0")).join("")}`;
    }
    inked.set(key, out);
    return out;
  }

  function withAlpha(hex, alpha) {
    const n = parseInt(ink(hex).slice(1), 16);
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
  }

  /* ---------- Mây (vùng tô giữa hai đường), custom series ---------- */

  class CloudRenderer {
    update(data, options) {
      this.data = data;
      this.options = options;
    }

    draw(target, priceToCoordinate) {
      const data = this.data;
      if (!data || !data.visibleRange || !data.bars.length) return;
      const opts = this.options;

      target.useBitmapCoordinateSpace(({ context: ctx, horizontalPixelRatio: hr, verticalPixelRatio: vr }) => {
        const { bars, visibleRange } = data;
        const from = Math.max(0, visibleRange.from - 1);
        const to = Math.min(bars.length, visibleRange.to + 1);

        // Gom các đoạn liên tiếp cùng màu thành một đa giác để mép giữa các đoạn không bị vệt.
        let run = null; // { sign, pts: [{ x, ya, yb }] }
        let prev = null;
        const flush = () => {
          if (run && run.pts.length > 1) {
            const pts = run.pts;
            ctx.beginPath();
            ctx.moveTo(pts[0].x, pts[0].ya);
            for (let k = 1; k < pts.length; k++) ctx.lineTo(pts[k].x, pts[k].ya);
            for (let k = pts.length - 1; k >= 0; k--) ctx.lineTo(pts[k].x, pts[k].yb);
            ctx.closePath();
            ctx.fillStyle = run.sign >= 0 ? opts.upColor : opts.downColor;
            ctx.fill();
          }
          run = null;
        };

        for (let i = from; i < to; i++) {
          const d = bars[i].originalData;
          const ya = finite(d.upper) ? priceToCoordinate(d.upper) : null;
          const yb = finite(d.lower) ? priceToCoordinate(d.lower) : null;
          if (ya === null || yb === null) {
            flush();
            prev = null;
            continue;
          }
          const cur = { x: bars[i].x * hr, ya: ya * vr, yb: yb * vr, diff: d.upper - d.lower };
          const sign = Math.sign(cur.diff);
          if (!run) run = { sign, pts: [] };
          if (prev && sign !== 0 && run.sign !== 0 && sign !== run.sign) {
            // Hai đường cắt nhau giữa prev và cur: tách mây tại giao điểm.
            const t = prev.diff / (prev.diff - cur.diff);
            const cross = { x: prev.x + t * (cur.x - prev.x), ya: 0, yb: 0 };
            cross.ya = cross.yb = prev.ya + t * (cur.ya - prev.ya);
            run.pts.push(cross);
            flush();
            run = { sign, pts: [cross] };
          }
          if (run.sign === 0) run.sign = sign;
          run.pts.push(cur);
          prev = cur;
        }
        flush();
      });
    }
  }

  class CloudSeries {
    constructor() {
      this._renderer = new CloudRenderer();
    }
    renderer() {
      return this._renderer;
    }
    update(data, options) {
      this._renderer.update(data, options);
    }
    priceValueBuilder(d) {
      return [d.upper, d.lower];
    }
    isWhitespace(d) {
      return !(finite(d.upper) && finite(d.lower));
    }
    defaultOptions() {
      return { upColor: "rgba(67, 160, 71, 0.2)", downColor: "rgba(244, 67, 54, 0.2)" };
    }
  }

  /* ---------- Primitive gắn vào series giá: hồ sơ khối lượng (VPVR), các mức giá (Fibonacci),
   * hình vẽ tự do (Ichimoku dự phóng) ---------- */

  class OverlayPrimitive {
    /* group: các primitive của cùng chỉ báo, theo thứ tự vẽ; nhãn của cả nhóm xếp chung một lượt cho khỏi đè nhau. */
    constructor(drawFn, group) {
      this.drawFn = drawFn;
      this.group = group;
      group.push(this);
      this.data = null;
      this.options = {};
      this.labels = []; // nhãn của hình vẽ tự do, vẽ ở lớp trên cùng để đường giá không gạch ngang chữ
      this.hover = null; // hình (mức giá, đường, vùng) đang có con trỏ: chỉ nhãn của nó được hiện, cho biểu đồ đỡ rối
      this.views = [
        { zOrder: () => "normal", renderer: () => ({ draw: (target) => this.draw(target) }) },
        { zOrder: () => "top", renderer: () => ({ draw: (target) => this.drawTop(target) }) },
      ];
    }
    attached({ chart, series, requestUpdate }) {
      this.chart = chart;
      this.series = series;
      this.requestUpdate = requestUpdate;
    }
    detached() {
      this.chart = this.series = this.requestUpdate = null;
    }
    updateAllViews() {}
    /* Đường gấp khúc đánh dấu `fit` và dải giá (dự phóng) có thể vượt đỉnh/đáy của nến: nới thang giá cho khỏi bị cắt. */
    autoscaleInfo(from, to) {
      let minValue = Infinity;
      let maxValue = -Infinity;
      const { lines = [], bands = [], rings = [] } = this.data || {};
      for (const ring of rings) {
        if (!ring.fit || ring.i < from || ring.i > to) continue;
        minValue = Math.min(minValue, ring.price);
        maxValue = Math.max(maxValue, ring.price);
      }
      for (const line of lines) {
        if (!line.fit || !lineStyle(line, this.options)) continue;
        for (const p of line.points) {
          if (p.i < from || p.i > to) continue;
          minValue = Math.min(minValue, p.price);
          maxValue = Math.max(maxValue, p.price);
        }
      }
      for (const band of bands) {
        for (const p of band.points) {
          if (p.i < from || p.i > to) continue;
          minValue = Math.min(minValue, Math.max(p.from, band.fit.from));
          maxValue = Math.max(maxValue, Math.min(p.to, band.fit.to));
        }
      }
      return minValue <= maxValue ? { priceRange: { minValue, maxValue } } : null;
    }
    paneViews() {
      return this.views;
    }
    setHover(shape) {
      if (shape === this.hover) return;
      this.hover = shape;
      if (this.requestUpdate) this.requestUpdate();
    }
    set(data, options) {
      this.data = data;
      this.options = options;
      if (this.requestUpdate) this.requestUpdate();
    }
    draw(target) {
      this.labels = [];
      if (!this.data || !this.series) return;
      target.useMediaCoordinateSpace((scope) => this.drawFn(scope, this));
    }
    drawTop(target) {
      if (this.group[this.group.length - 1] !== this) return; // hình cuối vẽ nhãn cho cả nhóm
      const labels = this.group.flatMap((p) => p.labels);
      if (labels.length) target.useMediaCoordinateSpace(({ context, mediaSize }) => drawLabels(context, mediaSize, labels));
    }
  }

  // Độ rõ của hàng khối lượng ngoài / trong vùng chính (Value Area). Trước 22/12/2026 là 0,3 / 0,4: người dùng thấy quá mờ.
  const PROFILE_ALPHA = [0.42, 0.58];
  const BOLD_EXTRA = 2; // px: mức giá đánh dấu bold (POC của VPVR) dày hơn các mức khác của cùng chỉ báo

  /* Các hàng khối lượng nằm ngang, bám mép phải, rộng tối đa 30% pane; left (tham số Vị trí = Trái, mặc định của VPVR trong nhóm
   * chỉ báo): bám mép trái và hẹp hơn, để không che đường dự phóng. Mỗi hàng: phần mua (color) bám mép, phần bán (color2) nối tiếp
   * vào trong. Hàng trong Value Area rõ hơn hàng ngoài. */
  function drawProfile({ context: ctx, mediaSize }, prim) {
    const { rows, maxVolume, left } = prim.data;
    if (!rows || !maxVolume) return;
    const maxWidth = mediaSize.width * (left ? 0.22 : 0.3);
    for (const row of rows) {
      const yTop = prim.series.priceToCoordinate(row.to);
      const yBottom = prim.series.priceToCoordinate(row.from);
      if (yTop === null || yBottom === null || !row.volume) continue;
      const top = Math.min(yTop, yBottom) + 0.5;
      const height = Math.max(1, Math.abs(yBottom - yTop) - 1);
      const alpha = PROFILE_ALPHA[row.inValueArea ? 1 : 0];
      let from = 0; // px tính từ mép đang bám
      for (const [part, color] of [[row.buy, prim.options.color], [row.sell, prim.options.color2]]) {
        const width = (part / maxVolume) * maxWidth;
        if (!(width > 0)) continue;
        ctx.fillStyle = withAlpha(color, alpha);
        ctx.fillRect(left ? from : mediaSize.width - from - width, top, width, height);
        from += width;
      }
    }
  }

  /* Đường giá nằm ngang từ thời điểm `from` (không có → mép trái) tới mép phải,
   * và các điểm mốc (A, B, C của Fibonacci). Rê chuột vào một mức thì hiện nhãn của cả bộ, để so các mức với nhau.
   * level.dash: nét đứt; level.bold: nét liền, dày hơn và rõ hẳn (POC của VPVR). */
  function drawLevels({ context: ctx, mediaSize }, prim) {
    const { levels = [], points = [] } = prim.data;
    const { color, weight } = prim.options;
    const ts = prim.chart.timeScale();
    const font = "11px -apple-system, 'Segoe UI', Roboto, sans-serif";
    for (const level of levels) {
      const y = prim.series.priceToCoordinate(level.price);
      if (y === null) continue;
      const fromX = level.from === undefined ? 0 : ts.timeToCoordinate(level.from);
      const x = Math.max(0, fromX === null ? 0 : fromX);
      if (x >= mediaSize.width) continue;
      const width = weight.width + (level.bold ? BOLD_EXTRA : 0);
      ctx.lineWidth = width;
      const yy = Math.round(y) + (width % 2 ? 0.5 : 0); // nét nằm trọn trong hàng điểm ảnh thì mới sắc
      ctx.strokeStyle = withAlpha(color, level.bold ? 1 : 0.85 * weight.alpha);
      ctx.setLineDash(level.dash && !level.bold ? [4, 3] : []);
      ctx.beginPath();
      ctx.moveTo(x, yy);
      ctx.lineTo(mediaSize.width, yy);
      ctx.stroke();
      if (!prim.hover) continue;
      ctx.font = font;
      ctx.fillStyle = ink(color);
      ctx.textBaseline = "bottom";
      const text = `${level.label} (${fmt.num(level.price, 2)})`;
      // Gần mép phải (ví dụ C nằm ở mấy phiên cuối) thì lùi nhãn vào trong cho khỏi bị cắt.
      const tx = Math.max(2, Math.min(x + 4, mediaSize.width - ctx.measureText(text).width - 4));
      ctx.fillText(text, tx, yy - 2);
    }
    ctx.setLineDash([]);
    for (const p of points) {
      const x = ts.timeToCoordinate(p.time);
      const y = prim.series.priceToCoordinate(p.price);
      if (x === null || y === null) continue;
      ctx.fillStyle = ink(color);
      ctx.beginPath();
      ctx.arc(x, y, 3, 0, Math.PI * 2);
      ctx.fill();
      if (!prim.hover) continue;
      ctx.font = "bold 12px -apple-system, 'Segoe UI', Roboto, sans-serif";
      ctx.textBaseline = "middle";
      ctx.fillText(p.label, x + 6, y);
    }
  }

  /* Màu của một đường trong hình vẽ tự do: theo đường chỉ báo `ref` (đường đó ẩn → null, không vẽ), hoặc màu của plot. */
  function lineStyle(line, options) {
    const ref = line.ref ? options.styles[line.ref] : null;
    if (ref && !ref.visible) return null;
    return ref ? ref.color : line.alt ? options.color2 || options.color : options.color;
  }

  // px: đường dự phóng gộp thành vài đoạn thẳng thì lệch số tính ra tối đa chừng này ở mỗi đỉnh. Số dự phóng đổi chút ít mỗi nến:
  // nối thẳng từng nến thì méo, vẽ bậc thang thì lắt nhắt (người dùng chọn kiểu ngang + chéo thẳng ngày 22/12/2026).
  const STRAIGHT = 3;

  /* Gộp đường gấp khúc [{ x, y }] (px, x tăng dần) thành vài đoạn thẳng: Ramer–Douglas–Peucker theo độ lệch dọc STRAIGHT px, rồi
   * đoạn nào gần như không lên xuống (dưới STRAIGHT px) thì nằm ngang hẳn, như Tenkan, Kijun trong lịch sử. keep: chỉ số điểm luôn
   * giữ làm đỉnh (chỗ đổi nét đậm sang nhạt). Trả các đỉnh [{ k, x, y }], k: chỉ số điểm gốc. */
  function straighten(pts, keep = []) {
    const last = pts.length - 1;
    const marks = new Set([0, last, ...keep.filter((k) => k > 0 && k < last)]);
    const split = (a, b) => {
      const [p, q] = [pts[a], pts[b]];
      let far = -1;
      let most = STRAIGHT;
      for (let k = a + 1; k < b; k++) {
        const off = Math.abs(pts[k].y - (p.y + ((q.y - p.y) * (pts[k].x - p.x)) / (q.x - p.x || 1)));
        if (off > most) [far, most] = [k, off];
      }
      if (far < 0) return;
      marks.add(far);
      split(a, far);
      split(far, b);
    };
    const fixed = [...marks].sort((a, b) => a - b);
    for (let j = 1; j < fixed.length; j++) split(fixed[j - 1], fixed[j]);
    const out = [...marks].sort((a, b) => a - b).map((k) => ({ k, x: pts[k].x, y: pts[k].y }));
    // So với mức đã nắn của đỉnh trước, không phải số gốc của nó: nhiều đoạn gần phẳng liền nhau cũng không trôi dần.
    for (let j = 1; j < out.length; j++) if (Math.abs(out[j].y - out[j - 1].y) < STRAIGHT) out[j].y = out[j - 1].y;
    return out;
  }

  // px: giữa hai nến công thức đổi mà số dự phóng vẫn trôi dần (giá dự phóng tự lập đỉnh, đáy mới; dao găm nới dần) thì vẽ một đoạn
  // chéo, hoặc ngang rồi chéo, hoặc chéo rồi ngang, nếu mọi điểm lệch không quá chừng này. Bằng HIT: rê chuột vẫn trúng đường.
  const FIT = 2 * STRAIGHT;

  /* Đoạn pts[a..b] không có nến đổi ở giữa, bắt đầu ở mức `from` (px) → các đỉnh sau a: một đoạn chéo, ngang rồi chéo, hoặc chéo rồi
   * ngang, chọn cách ít đoạn nhất rồi ít lệch nhất mà mọi điểm lệch không quá FIT px. Không cách nào vừa thì nắn như straighten. */
  function fitRun(pts, a, b, from) {
    const end = pts[b].y;
    const along = (k, i, j, y0, y1) => y0 + ((y1 - y0) * (pts[k].x - pts[i].x)) / (pts[j].x - pts[i].x);
    // corner: đỉnh giữa (null = một đoạn chéo); flat: đoạn ngang đứng trước đoạn chéo
    const shapeAt = (k, corner, flat) =>
      corner === null ? along(k, a, b, from, end)
        : flat ? (k <= corner ? from : along(k, corner, b, from, end))
        : k >= corner ? end : along(k, a, corner, from, end);
    const errorOf = (corner, flat) => {
      let worst = 0;
      for (let k = a + 1; k <= b; k++) worst = Math.max(worst, Math.abs(pts[k].y - shapeAt(k, corner, flat)));
      return worst;
    };
    if (errorOf(null) <= FIT) return [{ k: b, x: pts[b].x, y: end }];
    let best = null;
    for (let corner = a + 1; corner < b; corner++) {
      for (const flat of [true, false]) {
        const error = errorOf(corner, flat);
        if (error <= FIT && (!best || error < best.error)) best = { corner, flat, error };
      }
    }
    if (best) return [{ k: best.corner, x: pts[best.corner].x, y: best.flat ? from : end }, { k: b, x: pts[b].x, y: end }];
    return straighten(pts.slice(a, b + 1)).slice(1).map((v) => ({ ...v, k: a + v.k }));
  }

  /* Đường dự phóng Ichimoku: đi ngang rồi bẻ chéo ở các điểm `steps`, như MID(n) trong lịch sử, chỉ đổi khi đỉnh hay đáy cũ rơi khỏi
   * cửa sổ (người dùng chọn ngày 24/12/2026). pts: [{ x, y }] (px, mỗi nến một điểm); steps: chỉ số điểm mà công thức đổi.
   * Trước mỗi điểm đổi: số dự phóng lệch mức đầu đoạn dưới STRAIGHT px thì nằm ngang hẳn, không thì ngang + chéo (fitRun); rồi bẻ
   * chéo một nến tới số mới. keep: chỉ số điểm luôn là đỉnh (chỗ đổi nét đậm sang nhạt), chèn đúng trên đường đã vẽ nên không làm gãy
   * đường. Trả các đỉnh [{ k, x, y }] như straighten. */
  function stepLine(pts, steps, keep = []) {
    const last = pts.length - 1;
    const turns = new Set(steps.filter((k) => k > 0 && k <= last));
    const out = [{ k: 0, x: pts[0].x, y: pts[0].y }];
    let a = 0;
    for (const b of [...new Set([...turns, last])].sort((x, y) => x - y)) {
      if (b <= a) continue;
      const turn = turns.has(b);
      const end = turn ? b - 1 : b; // nến đổi: đường đi tới nến trước nó rồi mới bẻ chéo
      const from = out[out.length - 1].y;
      if (end > a) {
        if (pts.slice(a + 1, end + 1).every((p) => Math.abs(p.y - from) < STRAIGHT)) out.push({ k: end, x: pts[end].x, y: from });
        else out.push(...fitRun(pts, a, end, from));
      }
      if (turn) out.push({ k: b, x: pts[b].x, y: pts[b].y });
      a = b;
    }
    // Nến đổi mà số gần như không đổi (đỉnh cũ rơi ra, đỉnh kế tiếp cao gần bằng): giữ mức cũ, khỏi gãy vài px.
    for (let j = 1; j < out.length; j++) {
      const prev = out[j - 1].y;
      if (Math.abs(out[j].y - prev) < STRAIGHT && Math.abs(pts[out[j].k].y - prev) < STRAIGHT) out[j].y = prev;
    }
    // Ba đỉnh liền nhau cùng mức: bỏ đỉnh giữa, cho đoạn ngang liền một nét.
    const path = out.filter((v, j) => j === 0 || j === out.length - 1 || !(out[j - 1].y === v.y && out[j + 1].y === v.y));
    for (const k of keep) {
      if (k <= 0 || k >= last || path.some((v) => v.k === k)) continue;
      const j = path.findIndex((v) => v.k > k);
      const [p, q] = [path[j - 1], path[j]];
      const x = pts[k].x;
      path.splice(j, 0, { k, x, y: p.y + ((q.y - p.y) * (x - p.x)) / (q.x - p.x) });
    }
    return path;
  }

  /* Hình vẽ tự do. Vị trí ngang là chỉ số nến i (i ≥ số nến = nến tương lai), không phải thời gian.
   * name, note (chuỗi hoặc hàm của số nến kể từ nến cuối): tên và câu giải thích khi rê chuột, dùng được cho cả ba loại.
   *   lines: [{ points: [{ i, price }], ref, alt, dash, dot, bold, thin, fade, arrow, straight, steps, label, tag, fit }]
   *          ref: lấy màu và ẩn/hiện theo đường chỉ báo có key này (độ đậm vẫn theo plot của hình vẽ); alt: dùng màu thứ hai;
   *          dot: chấm tròn ở đầu đường, chỗ bắt đầu dự phóng; bold: số nến đầu vẽ đậm, phần sau (kể cả đầu mũi tên) vẽ nhạt; thin: cả đường mảnh và dịu hơn đường chính;
   *          fade: nhân độ đậm (0–1), mũi tên xếp sau nhạt dần;
   *          arrow: mũi tên ở cuối; straight: gộp thành vài đoạn thẳng, ngang hoặc chéo (straighten); steps: chỉ số điểm mà đường
   *          bẻ chéo, còn lại đi ngang (stepLine, thay cho straight); label: nhãn cuối đường,
   *          tự kèm giá, chỉ hiện khi rê chuột vào;
   *          tag: chữ ngắn luôn hiện ở cuối đường (xác suất), rê chuột vào thì nhường chỗ cho label; fit: tính vào thang giá tự động
   *   zones: [{ i, until, from, to, alt, label, detail }] vùng giá from–to, từ nến i tới nến until;
   *          alt: dùng màu thứ hai; detail: phần nhãn bỏ bớt khi biểu đồ hẹp
   *   bands: [{ points: [{ i, from, to }], fit: { from, to } }] dải giá rộng hẹp theo từng nến;
   *          fit: phần dải được tính vào thang giá tự động
   *   rings: [{ i, price, text, fit }] vòng tròn phát sáng kèm chữ luôn hiện (khe mây); i lẻ được */
  const RING = 10; // px, bán kính vòng khoanh khe mây
  function drawShapes({ context: ctx, mediaSize }, prim) {
    const { lines = [], zones = [], bands = [], rings = [] } = prim.data;
    const ts = prim.chart.timeScale();
    const xOf = (i) => ts.logicalToCoordinate(i);
    const yOf = (price) => prim.series.priceToCoordinate(price);
    const labels = [];

    for (const z of zones) {
      const [x0, x1, y0, y1] = [xOf(z.i), xOf(z.until), yOf(z.to), yOf(z.from)];
      if (x0 === null || x1 === null || y0 === null || y1 === null) continue;
      if (y1 < 0 || y0 > mediaSize.height || x1 < 0) continue;
      const color = z.alt ? prim.options.color2 : prim.options.color;
      const left = Math.max(0, x0);
      const height = Math.max(3, y1 - y0);
      const top = (y0 + y1 - height) / 2;
      ctx.fillStyle = withAlpha(color, 0.18);
      ctx.fillRect(left, top, x1 - left, height);
      const text = z.detail && mediaSize.width >= 600 ? `${z.label}: ${z.detail}` : z.label;
      if (text && prim.hover === z) labels.push({ text, color, x: left + 4, y: top + height / 2 });
    }

    for (const band of bands) {
      const pts = band.points.map((p) => ({ x: xOf(p.i), top: yOf(p.to), bottom: yOf(p.from) }));
      if (pts.some((p) => p.x === null || p.top === null || p.bottom === null)) continue;
      const edge = (key) => pts.forEach((p, k) => (k ? ctx.lineTo(p.x, p[key]) : ctx.moveTo(p.x, p[key])));
      ctx.fillStyle = withAlpha(prim.options.color, 0.07);
      ctx.beginPath();
      edge("top");
      for (const p of [...pts].reverse()) ctx.lineTo(p.x, p.bottom);
      ctx.fill();
      ctx.lineWidth = 1;
      ctx.strokeStyle = withAlpha(prim.options.color, 0.35);
      ctx.setLineDash([2, 3]);
      ctx.beginPath();
      edge("top");
      edge("bottom");
      ctx.stroke();
    }

    const weight = prim.options.weight;
    ctx.lineJoin = "round";
    for (const line of lines) {
      const color = lineStyle(line, prim.options);
      if (!color) continue;
      const pts = line.points.map((p) => ({ x: xOf(p.i), y: yOf(p.price) }));
      if (pts.length < 2 || pts.some((p) => p.x === null || p.y === null)) continue;
      if (line.dot) {
        if (pts[pts.length - 1].x < 0 || pts[0].x > mediaSize.width) continue; // dự phóng cũ có cả trăm đường, phần lớn nằm ngoài khung
        ctx.fillStyle = withAlpha(color, weight.alpha);
        ctx.beginPath();
        ctx.arc(pts[0].x, pts[0].y, 2.5, 0, Math.PI * 2);
        ctx.fill();
      }
      const bold = line.bold === undefined ? pts.length - 1 : Math.min(line.bold, pts.length - 1);
      const path = line.steps ? stepLine(pts, line.steps, [bold]) : line.straight ? straighten(pts, [bold]) : pts; // các đỉnh sẽ nối thẳng với nhau
      const split = line.steps || line.straight ? path.findIndex((p) => p.k === bold) : bold;
      const look = line.thin ? { draw: weight.draw * 0.6, alpha: weight.alpha * 0.75, tail: weight.tail * 0.75 } : weight;
      const fade = line.fade ?? 1; // mũi tên giá xếp sau nhạt dần theo thứ hạng (ichimoku-forecast.js, FADES)
      const { draw } = look;
      const [alpha, tail] = [look.alpha * fade, look.tail * fade];
      const stroke = (from, to, width, alpha) => {
        if (to <= from) return;
        ctx.lineWidth = width;
        ctx.strokeStyle = withAlpha(color, alpha);
        ctx.setLineDash(line.dash ? [4 + width, 3 + width] : []); // nét dày thì khe cũng rộng, khỏi dính thành nét liền
        ctx.beginPath();
        ctx.moveTo(path[from].x, path[from].y);
        for (let k = from + 1; k <= to; k++) ctx.lineTo(path[k].x, path[k].y);
        ctx.stroke();
      };
      stroke(0, split, draw, alpha);
      stroke(split, path.length - 1, Math.max(1, draw * 0.75), tail);
      const end = path[path.length - 1];
      if (line.arrow) {
        // Hướng mũi tên lấy theo đoạn cuối dài ít nhất 12px, vì đường Ichimoku đi từng bậc.
        let k = path.length - 2;
        while (k > 0 && end.x - path[k].x < 12) k--;
        const angle = Math.atan2(end.y - path[k].y, end.x - path[k].x);
        ctx.setLineDash([]);
        ctx.fillStyle = withAlpha(color, split < path.length - 1 ? Math.min(1, tail + 0.15) : alpha); // đầu nhỏ, nhạt bằng thân thì khó thấy
        const size = line.tag ? 9 + 2 * draw : 7 + draw / 1.5; // mũi tên giá to hơn mũi tên các đường khác. Đầu thon dài: đích cách vài nến thì thân rất ngắn, hướng phải đọc được từ đầu mũi tên
        ctx.beginPath();
        ctx.moveTo(end.x + 4 * Math.cos(angle), end.y + 4 * Math.sin(angle));
        for (const turn of [2.75, -2.75]) ctx.lineTo(end.x + size * Math.cos(angle + turn), end.y + size * Math.sin(angle + turn));
        ctx.closePath();
        ctx.fill();
      }
      if (line.label && prim.hover === line) {
        const price = line.points[line.points.length - 1].price;
        labels.push({ text: `${line.label} ${fmt.num(price, price >= 10000 ? 0 : 2)}`, color, x: end.x + 8, y: end.y });
      } else if (line.tag) {
        labels.push({ text: line.tag, x: end.x + 10, y: end.y, size: line.thin ? 12 : 15, strong: !line.thin });
      }
    }
    ctx.setLineDash([]);
    // Nền sáng: màu thứ nhất, nền tối: màu thứ hai. Vẽ hai lượt: quầng sáng trước, nét sắc đè lên sau.
    const glow = isLight() ? prim.options.color : prim.options.color2;
    for (const ring of rings) {
      const [i0, i1] = [Math.floor(ring.i), Math.ceil(ring.i)].map(xOf); // nến lẻ: nội suy giữa hai nến
      const y = yOf(ring.price);
      if (i0 === null || i1 === null || y === null) continue;
      const x = i0 + (i1 - i0) * (ring.i - Math.floor(ring.i));
      if (x < -RING || x > mediaSize.width + RING) continue;
      ctx.save();
      ctx.strokeStyle = ctx.fillStyle = ctx.shadowColor = glow;
      ctx.lineWidth = 2;
      ctx.font = `600 12px ${getComputedStyle(document.body).fontFamily}`;
      ctx.textBaseline = "middle";
      const wide = ctx.measureText(ring.text).width;
      const at = Math.max(4, Math.min(x - wide / 2, mediaSize.width - wide - 4)); // chữ nằm trên vòng: các đường ngang (POC, vùng giá) hay đi qua giữa vòng
      for (const blur of [10, 0]) { // lượt sau không quầng để chữ và nét vòng sắc
        ctx.shadowBlur = blur;
        ctx.beginPath();
        ctx.arc(x, y, RING, 0, Math.PI * 2);
        ctx.stroke();
        ctx.fillText(ring.text, at, y - RING - 10);
      }
      ctx.restore();
    }
    prim.labels = labels;
  }

  /* ---------- Dò đường dưới con trỏ ---------- */

  const HIT = 6; // px: con trỏ cách đường chừng này trở xuống là đang chỉ vào đường

  /* Giá của đường gấp khúc [{ i, price }] tại nến i, nội suy giữa hai điểm; null khi i nằm ngoài đường. */
  function priceAt(points, i) {
    const k = points.findIndex((p) => p.i >= i);
    if (k < 0 || (k === 0 && points[0].i > i)) return null;
    if (points[k].i === i) return points[k].price;
    const [a, b] = [points[k - 1], points[k]];
    return a.price + ((b.price - a.price) * (i - a.i)) / (b.i - a.i);
  }

  /* Khoảng cách (px) từ con trỏ tới một đường, xét các đoạn trong vòng `span` nến quanh nến i.
   * at(k): { x, y } của đường tại nến k, null = chỗ đó không có đường. Không có đoạn nào → Infinity.
   * Đường đã nắn thẳng (straighten, stepLine) lệch đường gốc vài px, vẫn trong tầm HIT nên dò theo đường gốc. */
  function distanceToLine(point, i, span, at) {
    let best = Infinity;
    let a = at(i - span);
    for (let k = i - span + 1; k <= i + span; k++) {
      const b = at(k);
      if (a && b) {
        const [dx, dy] = [b.x - a.x, b.y - a.y];
        const t = ((point.x - a.x) * dx + (point.y - a.y) * dy) / (dx * dx + dy * dy || 1);
        const s = Math.max(0, Math.min(1, t));
        best = Math.min(best, Math.hypot(point.x - a.x - s * dx, point.y - a.y - s * dy));
      }
      a = b;
    }
    return best;
  }

  /* Tên gọi của nến theo khung; time đã cộng múi giờ như trên trục. */
  function barLabel(time, res) {
    const [date, clock] = new Date(time * 1000).toISOString().slice(0, 19).split("T");
    const day = date.split("-").reverse().join("/");
    if (res === "D") return day;
    if (res === "W") return `tuần từ ${day}`;
    if (res === "M") return `tháng ${day.slice(3)}`;
    return `${clock.slice(0, /S$/.test(res) ? 8 : 5)} ${day}`;
  }

  const LABEL_H = 15; // chiều cao một nhãn (px)

  /* Xếp nhãn [{ x, y, w, h }] (y: giữa nhãn; h không có thì LABEL_H) cho khỏi đè nhau, giữ đúng thứ tự trên dưới (tức thứ tự giá):
   * nhãn vướng thì đẩy xuống, tràn đáy khung thì dồn cả cụm lên. Trả các bản sao với y là mép trên. */
  function layoutLabels(items, height) {
    const tall = (l) => l.h || LABEL_H;
    const placed = [];
    const across = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w;
    for (const l of [...items].sort((a, b) => a.y - b.y)) {
      const above = placed.filter((p) => across(l, p)).map((p) => p.y + tall(p));
      placed.push({ ...l, y: Math.max(l.y - tall(l) / 2, ...above) });
    }
    for (let k = placed.length - 1; k >= 0; k--) {
      const below = placed.slice(k + 1).filter((p) => across(placed[k], p)).map((p) => p.y - tall(placed[k]));
      placed[k].y = Math.min(placed[k].y, height - tall(placed[k]), ...below);
    }
    return placed;
  }

  /* Nhãn chữ sáng trên nền tối. color: vạch màu bên trái (không có thì thôi); size, strong: cỡ chữ (px), chữ đậm. */
  function drawLabels(ctx, size, labels) {
    const fontOf = (l) => `${l.strong ? "bold " : ""}${l.size || 11}px -apple-system, 'Segoe UI', Roboto, sans-serif`;
    ctx.textBaseline = "middle";
    const items = labels
      .filter((l) => l.y >= 0 && l.y <= size.height && l.x <= size.width + 40)
      .map((l) => {
        ctx.font = fontOf(l);
        const w = ctx.measureText(l.text).width + 9;
        return { ...l, w, h: (l.size || 11) + 4, x: Math.max(2, Math.min(l.x, size.width - w - 2)) };
      });
    for (const l of layoutLabels(items, size.height)) {
      const { x, y, w, h, color, text } = l;
      // Nền nhãn theo nền biểu đồ của giao diện đang dùng (Theme.chart.legend = --legend-bg); Node không có Theme.
      ctx.fillStyle = typeof Theme !== "undefined" && Theme.chart ? Theme.chart.legend : isLight() ? "rgba(255, 255, 255, 0.88)" : "rgba(30, 34, 45, 0.82)";
      ctx.fillRect(x, y, w, h - 1);
      if (color) {
        ctx.fillStyle = ink(color);
        ctx.fillRect(x, y, 3, h - 1);
      }
      ctx.font = fontOf(l);
      ctx.fillStyle = ink(l.strong ? "#ffffff" : "#d1d4dc");
      ctx.fillText(text, x + (color ? 6 : 4.5), y + h / 2);
    }
  }

  const DRAWERS = { profile: drawProfile, levels: drawLevels, draw: drawShapes }; // các kiểu vẽ bằng primitive

  /* Ô nhỏ nổi trên biểu đồ của chỉ báo có def.card (Tổng hợp): { tone, title, lines, foot, ask }. tone: 1 tăng, −1 giảm, 0 chưa rõ
   * (màu tiêu đề). folded: chỉ còn dòng tiêu đề. ask: chữ của nút mở trợ lý AI, chỉ hiện khi askable (trợ lý đang bật trên trang). */
  function cardHtml(info, folded, askable) {
    const tone = info.tone > 0 ? "up" : info.tone < 0 ? "down" : "flat";
    const fold = folded ? "Mở ô" : "Thu gọn ô";
    return (
      `<div class="ind-card-head ${tone}"><span class="ind-card-title">${esc(info.title)}</span>` +
      `<button type="button" class="ind-card-fold" data-act="fold" title="${fold}" aria-label="${fold}" aria-expanded="${!folded}">${folded ? ICONS.down : ICONS.up}</button></div>` +
      (folded
        ? ""
        : `<ul class="ind-card-body">${(info.lines || []).map((l) => `<li>${esc(l)}</li>`).join("")}</ul>` +
          (info.foot ? `<div class="ind-card-foot">${esc(info.foot)}</div>` : "") +
          (info.ask && askable ? `<button type="button" class="ind-card-ask" data-act="ask">${esc(info.ask)}</button>` : ""))
    );
  }

  /* ---------- Biểu tượng (SVG nét, theo màu chữ) ---------- */

  const svg = (body) =>
    `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" ` +
    `stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
  const ICONS = {
    eye: svg('<path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z"/><circle cx="12" cy="12" r="3"/>'),
    eyeOff: svg(
      '<path d="M17.94 17.94A10.07 10.07 0 0 1 12 19c-7 0-11-7-11-7a18.45 18.45 0 0 1 5.06-5.94"/>' +
        '<path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 7 11 7a18.5 18.5 0 0 1-2.16 3.19"/>' +
        '<path d="M14.12 14.12a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/>'
    ),
    gear: svg(
      '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.6 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.6a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>'
    ),
    over: svg('<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 17l5-4 4 2 9-6"/>'), // chồng lên nến
    split: svg('<rect x="3" y="3" width="18" height="18" rx="2"/><line x1="3" y1="14" x2="21" y2="14"/>'), // khung riêng
    close: svg('<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>'),
    up: svg('<polyline points="18 15 12 9 6 15"/>'),
    down: svg('<polyline points="6 9 12 15 18 9"/>'),
  };

  /* So khớp không dấu: "trung binh" khớp "trung bình". */
  const fold = (s) =>
    String(s ?? "")
      .normalize("NFD")
      .replace(/[̀-ͯ]/g, "")
      .replace(/đ/gi, "d")
      .toLowerCase();

  /* ---------- Kiểu vẽ: hiện / ẩn từng đường, độ đậm, màu ---------- */

  /* Bốn mức đậm nhạt của một đường. width: độ dày (px) của đường chỉ báo; draw: độ dày của hình vẽ tự do;
   * alpha: độ rõ; tail: độ rõ của đoạn dự phóng xa (từ nến 11), mảnh và mờ hơn đoạn 10 nến đầu một chút (người dùng chọn 01/01/2027). */
  // Cài đặt ⚙ Hiển thị của trang biểu đồ; trang backtest và Node không nạp chart-display.js thì dùng kiểu mặc định.
  const PLAIN = { indLabels: true, overLabels: false, levels: true, thick: 0, cloud: 100 };
  const display = () => (typeof ChartDisplay !== "undefined" && ChartDisplay.now ? ChartDisplay.now() : PLAIN);

  const WEIGHTS = {
    1: { name: "Nhạt", width: 1, draw: 1, alpha: 0.45, tail: 0.25 },
    2: { name: "Vừa", width: 1, draw: 1.5, alpha: 1, tail: 0.6 },
    3: { name: "Đậm", width: 2, draw: 2, alpha: 1, tail: 0.65 },
    4: { name: "Rất đậm", width: 3, draw: 3, alpha: 1, tail: 0.7 },
  };

  /* Mức đậm mặc định của plot; 0 = plot không phải đường (mây, cột, vùng giá) nên không có mức đậm. */
  function weightOf(plot) {
    if (plot.weight) return plot.weight;
    return ["line", "levels"].includes(typeOf(plot)) ? (plot.width || 1) + 1 : 0;
  }

  /* colors: { tên đường: màu, tên đường + "2": màu thứ hai }; weight: độ đậm chung của các đường. Cả hai có thể thiếu. */
  function styleDefaults(def, colors, weight) {
    const out = {};
    for (const plot of def.plots) {
      out[plot.key] = { visible: plot.visible !== false, color: (colors && colors[plot.key]) || plot.color };
      if (plot.color2) out[plot.key].color2 = (colors && colors[plot.key + "2"]) || plot.color2;
      if (weightOf(plot)) out[plot.key].weight = (typeOf(plot) === "line" && weight) || weightOf(plot);
    }
    return out;
  }

  function mergeStyles(def, colors, saved, weight) {
    const out = styleDefaults(def, colors, weight);
    if (!saved || typeof saved !== "object") return out;
    for (const key of Object.keys(out)) {
      const s = saved[key];
      if (!s || typeof s !== "object") continue;
      if (typeof s.visible === "boolean") out[key].visible = s.visible;
      if (HEX.test(s.color)) out[key].color = s.color.toLowerCase();
      if ("color2" in out[key] && HEX.test(s.color2)) out[key].color2 = s.color2.toLowerCase();
      if ("weight" in out[key] && Object.hasOwn(WEIGHTS, s.weight)) out[key].weight = Number(s.weight);
    }
    return out;
  }

  /* ---------- Cột tô theo độ cao (MACD của nhóm chỉ báo) ----------
   * Từ 28/12/2026 (người dùng chọn): mỗi sóng (dãy cột liền nhau cùng dấu) đậm nhất ở cột cao nhất của chính sóng đó, nhạt dần ra hai bên;
   * mặc định đổi gam sang màu nhạt cùng sắc, cột đặc, vì cột trong suốt khó nhìn. Trước đó: so với cột cao nhất đang xem, trong suốt dần. */

  const STEEP = 1.7; // > 1: cột thấp ở hai rìa mỗi nhịp nhạt đi nhanh hơn hẳn so với đi đều theo độ cao
  // Bản lưu kiểu tô có số này từ 28/12/2026. Bản cũ chưa có thì bỏ, lấy mặc định mới: mọi biểu đồ đã lưu đều ghi sẵn kiểu cũ
  // (trong suốt, gam vàng cam), giữ lại thì người dùng không thấy gì đổi.
  const TONE_V = 2;

  /* Đỉnh của sóng chứa từng cột: |giá trị| lớn nhất trong dãy cột liền nhau cùng dấu (≥ 0 là dương, như màu cột). Ô không phải số thì
   * null và cắt sóng. Mảng trả về dài bằng mảng vào. */
  function wavePeaks(values) {
    const out = values.map(() => null);
    let i = 0;
    while (i < values.length) {
      if (!finite(values[i])) {
        i++;
        continue;
      }
      const up = values[i] >= 0;
      let j = i;
      let peak = 0;
      while (j < values.length && finite(values[j]) && (values[j] >= 0) === up) peak = Math.max(peak, Math.abs(values[j++]));
      out.fill(peak, i, j);
      i = j;
    }
    return out;
  }

  /* Màu của cột cao bằng `part` (0–1) lần cột cao nhất của sóng: nhạt dần sang trong suốt, hoặc sang gam `pale`. */
  function toneColor(color, pale, part, { kind, faint }, alpha = 1) {
    const k = Math.min(1, part) ** STEEP;
    if (kind === Groups.TONES[0]) return withAlpha(color, alpha * (1 - ((1 - k) * faint) / 100));
    const channel = (hex, at) => parseInt(hex.slice(at, at + 2), 16);
    const mixed = [1, 3, 5].map((at) => Math.round(channel(pale, at) + (channel(color, at) - channel(pale, at)) * k));
    return withAlpha("#" + mixed.map((v) => v.toString(16).padStart(2, "0")).join(""), alpha);
  }

  /* Cách tô đã lưu, chỗ nào thiếu hoặc hỏng thì lấy mặc định; bản lưu trước TONE_V thì lấy mặc định cả. */
  function readTone(base, saved) {
    if (!base) return null;
    const out = { ...base, v: TONE_V };
    if (!saved || typeof saved !== "object" || saved.v !== TONE_V) return out;
    if (Groups.TONES.includes(saved.kind)) out.kind = saved.kind;
    if (finite(saved.faint) && saved.faint >= 0 && saved.faint <= 100) out.faint = saved.faint;
    for (const key of ["pale", "pale2"]) if (HEX.test(saved[key])) out[key] = saved[key].toLowerCase();
    return out;
  }

  /* ---------- Chỗ đặt chỉ báo ---------- */

  /* "own": khung riêng dưới nến. "over": trên khung nến, nền trong suốt; chỉ báo có thang đo riêng (RSI, MACD...)
   * nằm ở một dải dưới đáy khung, chỉ báo vẽ theo giá (Ichimoku, MA...) nằm đúng mức giá của nó.
   * Nhớ riêng cho trang thường (page) và toàn màn hình (full); bản lưu cũ chưa có thì lấy mặc định. */
  const PLACES = {
    own: { page: "own", full: "over" },
    price: { page: "over", full: "over" },
  };

  const PLACE_NAMES = { own: "Tạo pane mới", over: "Ghép vào pane nến" };

  /* Nhóm nút chọn một trong nhiều chỗ đặt: name là tên nhóm radio, options là [[giá trị, chữ]]. Mỗi biểu đồ có hộp tìm và popup cài đặt
   * riêng, mà radio cùng tên ngoài form thì chung một nhóm trên cả trang: tên phải riêng từng biểu đồ (placeSeq), không thì chỉ hộp
   * dựng sau cùng còn nút được chọn và hộp ƒx của ô khác không thêm được chỉ báo (lỗi người dùng báo 24/12/2026). */
  let placeSeq = 0;
  const placeChoice = (name, options, value) =>
    `<span class="place-choice" role="radiogroup" aria-label="Chỗ đặt chỉ báo">` +
    options
      .map(([v, text]) => `<label><input type="radio" name="${name}" value="${v}"${v === value ? " checked" : ""}><span>${text}</span></label>`)
      .join("") +
    `</span>`;

  /* Hộp ƒx: chỉ báo `def` đang có mấy bản hiện, mấy bản ẩn trên biểu đồ (mine: các bản đó), và hai nút Thêm, Tắt bấm được không.
   * Chỉ báo mặc định (Khối lượng) luôn có đúng một bản: Thêm là hiện lại, Tắt là ẩn. */
  function pickerState(def, mine) {
    const shown = mine.filter((i) => !i.hidden).length;
    const hidden = mine.length - shown;
    return def.builtin ? { shown, hidden, canAdd: hidden > 0, canOff: shown > 0 } : { shown, hidden, canAdd: true, canOff: mine.length > 0 };
  }

  /* Chỗ đặt mặc định của một chỉ báo: def.home nếu có (Khối lượng nằm trong khung nến); mục có thang riêng của nhóm chỉ báo
   * (RSI, MACD...) luôn có khung riêng, như trang backtest; còn lại theo PLACES. look: nét riêng của mục nhóm, null nếu không phải. */
  function homesOf(def, look) {
    if (def.home) return { page: def.home, full: def.home };
    return look && def.pane === "own" ? { page: "own", full: "own" } : PLACES[def.pane];
  }

  function readPlaces(saved, pane, homes = PLACES[pane]) {
    const out = { ...homes };
    for (const mode of Object.keys(out)) {
      if (saved && ["own", "over"].includes(saved[mode])) out[mode] = saved[mode];
    }
    return out;
  }

  /* Chia đáy khung nến cho n chỉ báo chồng lên, từ trên xuống dưới. Trả lề trên / dưới (tỉ lệ chiều cao khung):
   * mỗi dải 18%, nhiều chỉ báo thì các dải hẹp lại để cả cụm không quá 60%. */
  function overlayBands(n) {
    const height = Math.min(0.18, 0.6 / n);
    const gap = 0.01; // khe giữa hai dải cho khỏi dính nhau
    return Array.from({ length: n }, (_, k) => {
      const below = n - 1 - k;
      return { top: 1 - (below + 1) * height + gap, bottom: below * height };
    });
  }

  function typeOf(plot) {
    return plot.type || "line";
  }
  const hasValues = (plot) => typeOf(plot) === "line" || typeOf(plot) === "histogram";

  /* ---------- Một chỉ báo trên biểu đồ ---------- */

  let uidSeq = 0;

  class Instance {
    constructor(host, spec) {
      this.host = host;
      this.uid = `ind${++uidSeq}`;
      this.type = spec.type;
      this.def = Indicators.get(spec.type);
      this.item = typeof spec.item === "string" && Groups.item(spec.item) ? spec.item : null; // mục của nhóm chỉ báo; null = người dùng tự thêm
      this.lent = this.item && ["shown", "hidden"].includes(spec.lent) ? spec.lent : null; // chỉ báo của người dùng mà nhóm mượn, xem toggleGroup
      this.look = this.item && !this.lent ? Groups.item(this.item) : null; // nét riêng của mục: slot, tone, màu...
      // Tham số mặc định riêng (ví dụ SMA 50), dùng cho nút Mặc định. Mục của nhóm luôn lấy theo groups.js, để bản đã lưu
      // nhận mặc định mới (ví dụ VPVR bám trái từ 22/12/2026); tham số người dùng đã chỉnh nằm ở spec.params, không mất.
      this.base = (this.look && this.look.params) || spec.base || {};
      this.colors = spec.colors || (this.look && this.look.colors) || {}; // màu mặc định riêng
      this.weight = this.look ? this.look.weight : undefined; // độ đậm mặc định riêng
      this.params = Indicators.defaults(this.def, { ...this.base, ...spec.params });
      this.styles = mergeStyles(this.def, this.colors, spec.styles, this.weight);
      this.tone = readTone(this.look && this.look.tone, spec.tone); // cột tô theo độ cao; null = tô đều
      this.past = new Map(); // các dự phóng cũ đã tính, Ichimoku dự phóng tự ghi vào
      this.hidden = !!spec.hidden;
      // Bật bằng nút Dự phóng: không nhóm nào đang bật có Ichimoku thì chạy nền (quiet), chỉ vẽ def.priceOnly. quiet do syncQuiet đặt.
      // Admin tắt hiển thị Ichimoku của tài khoản mà vẫn cho dự phóng (groups.js, offDef) thì luôn chạy nền.
      this.priceOnly = !!(this.def.priceOnly && (spec.priceOnly || Groups.offDef(this.type)));
      this.quiet = false;
      // Dự phóng đang bật (người dùng yêu cầu 31/12/2026): chỉ nút Dự phóng bật được, xem turn. Tắt thì không tính, không vẽ def.forecastPlots.
      this.project = !!(this.def.forecastPlots && spec.project && !Groups.offForecast());
      this.homes = homesOf(this.def, this.look);
      this.places = readPlaces(spec.places, this.def.pane, this.homes);
      this.band = null; // dải đang chiếm ở đáy khung nến khi chồng lên nến
      this.handles = new Map(); // plot.key → series hoặc primitive
      this.ref = null; // đường giá đóng cửa, chỉ có khi chỉ báo vẽ theo giá nằm ở pane riêng
      this.refData = null; // dữ liệu nến mà đường giá đang vẽ
      this.legendRoom = null; // phần trên của khung riêng đang chừa cho chú thích
      this.priceLines = [];
      this.values = new Map(); // plot.key → Map(time → giá trị)
      this.downs = new Map(); // plot.key → Set(time của các điểm tô color2: cột âm của histogram, điểm trên ngưỡng của plot.split)
      this.statics = []; // giá trị cố định cho chú thích (POC, A/B/C...)
      this.status = ""; // ví dụ "đang tải HOSE:VNINDEX…"
      this.cardInfo = null; // nội dung ô nhỏ (def.card) theo lần tính gần nhất
      this.folded = !!spec.folded; // ô nhỏ đang thu gọn
      this.card = null; // phần tử của ô nhỏ, host đặt ở placeCards
      this.row = document.createElement("div");
      this.row.className = "lg-ind";
      this.row.dataset.uid = this.uid;
    }

    toJSON() {
      return { type: this.type, params: this.params, styles: this.styles, hidden: this.hidden, base: this.base, colors: this.colors, places: this.places,
        ...(this.item ? { item: this.item, lent: this.lent } : {}), ...(this.tone ? { tone: this.tone } : {}), ...(this.priceOnly ? { priceOnly: true } : {}), ...(this.project ? { project: true } : {}),
        ...(this.folded ? { folded: true } : {}) };
    }

    /* Các mục cùng slot (RSI và MFI) nằm chung một khung riêng. */
    get slot() {
      return this.look ? this.look.slot : undefined;
    }

    /* Chỉ báo có thang đo riêng (RSI 0–100), không vẽ theo mức giá. */
    get ownScale() {
      return this.def.pane === "own";
    }

    /* Số kiểu Việt Nam trên trục / nhãn: khối lượng dạng gọn (40 M); chỉ báo vẽ theo giá cùng số lẻ với nến (mây Ichimoku nằm
     * dưới cùng nên trục giá lấy định dạng của nó); còn lại theo độ chính xác, số lớn thì bỏ phần lẻ (WHOLE_FROM). */
    priceFormat() {
      if (this.def.format === "volume") return { type: "custom", formatter: (v) => (this.unit ? inUnit(v, this.unit) : fmt.compact(v)), minMove: 1 };
      if (!this.ownScale) {
        const digits = this.host.priceDigits();
        return { type: "custom", formatter: (v) => fmt.num(v, digits), minMove: 1 / 10 ** digits };
      }
      const precision = this.def.precision ?? 2;
      return { type: "custom", formatter: (v) => fmt.num(v, Math.abs(v) >= WHOLE_FROM ? 0 : precision), minMove: 1 / 10 ** precision };
    }

    /* Áp lại định dạng số sau khi đổi mã (cổ phiếu ↔ chỉ số đổi số lẻ). */
    reformat() {
      if (!this.attached) return;
      const priceFormat = this.priceFormat();
      for (const handle of [this.ref, ...this.handles.values()]) {
        if (handle && !(handle instanceof OverlayPrimitive)) handle.applyOptions({ priceFormat });
      }
    }

    get mode() {
      return this.host.full ? "full" : "page";
    }

    get place() {
      return this.places[this.mode];
    }

    /* Đang chiếm một dải ở đáy khung nến. */
    get banded() {
      return this.ownScale && this.place === "over";
    }

    defaultParams() {
      return Indicators.defaults(this.def, this.base);
    }

    defaultStyles() {
      return styleDefaults(this.def, this.colors, this.weight);
    }

    label() {
      if (this.quiet) return `Dự phóng giá ${this.params.ahead} nến · Ichimoku chạy nền`;
      return this.def.label(this.params) + (this.project ? ` · dự phóng ${this.params.ahead} nến` : "");
    }

    plotLabel(plot, params = this.params) {
      return typeof plot.label === "function" ? plot.label(params) : plot.label;
    }

    isShown(plot) {
      return !this.hidden && this.styles[plot.key].visible && this.drawable(plot.key);
    }

    /* Phần vẽ này có được vẽ lúc này không: chạy nền thì chỉ def.priceOnly, dự phóng đang tắt thì bỏ def.forecastPlots. */
    drawable(key) {
      return (!this.quiet || this.def.priceOnly.includes(key)) && (this.project || !this.def.forecastPlots?.includes(key));
    }

    /* Kiểu vẽ đưa cho hình vẽ tự do: các đường không vẽ coi như ẩn, để nét của dự phóng cũ theo chúng cũng không vẽ. */
    shownStyles() {
      return Object.fromEntries(Object.entries(this.styles).map(([key, st]) => [key, this.drawable(key) ? st : { ...st, visible: false }]));
    }

    mainColor() {
      const plot = this.def.plots.find((p) => typeOf(p) === "line") || this.def.plots[0];
      return this.styles[plot.key].color;
    }

    /* Pane đang chứa chỉ báo; −1 nếu series không còn nằm trong pane nào. */
    paneIndex() {
      const first = this.ref || [...this.handles.values()].find((h) => h.getPane);
      if (!first) return 0;
      try {
        return first.getPane().paneIndex();
      } catch (_) {
        return -1;
      }
    }

    /* Số phiên tương lai lớn nhất mà chỉ báo đang chiếm (ví dụ Senkou: 26). */
    futureBars() {
      let max = 0;
      for (const plot of this.def.plots) {
        const bars = plot.reach || plot.offset;
        if (bars && this.isShown(plot)) max = Math.max(max, bars(this.params));
      }
      return max;
    }

    /* Áp dụng tham số / kiểu vẽ mới rồi tính và vẽ lại. */
    update(params, styles) {
      this.params = Indicators.normalize(this.def, params);
      this.styles = mergeStyles(this.def, this.colors, styles, this.weight);
      this.past.clear();
      this.applyStyles();
      this.recompute();
    }

    /* Đang có series / pane trên biểu đồ. Chỉ báo collapseHidden bị tắt thì không. */
    get attached() {
      return this.handles.size > 0;
    }

    /* Ẩn / hiện. Chỉ báo collapseHidden (Khối lượng) thì tắt hẳn: gỡ pane, bật lại thì dựng lại
     * (pane mới nằm cuối, tức dưới cùng). Chỉ báo khác giữ pane, chỉ ẩn đường. */
    setHidden(hidden) {
      this.hidden = hidden;
      if (this.def.collapseHidden) {
        if (hidden) {
          if (this.attached) this.detach();
          return;
        }
        if (!this.attached) {
          this.attach();
          this.recompute();
          return;
        }
      }
      this.applyStyles();
      this.recompute();
    }

    /* Số cuối của đường, cột trên trục. Trên nến mặc định tắt: cả chục nhãn Ichimoku thì che hết trục; bật ở ⚙ Hiển thị. */
    hasLabel(plot) {
      if (plot.axisLabel === false) return false;
      const d = display();
      if (this.place !== "own") return d.overLabels && !this.banded && typeOf(plot) === "line";
      return d.indLabels && (this.ownScale || typeOf(plot) === "histogram");
    }

    attach() {
      const { chart, LW, priceSeries } = this.host;
      const own = this.place === "own";
      const over = this.banded;
      const mate = own ? this.host.mateOf(this) : null;
      const pane = own && !mate ? chart.addPane() : null;
      const paneIndex = mate ? mate.paneIndex() : pane ? pane.paneIndex() : 0;
      const priceFormat = this.priceFormat();

      // Chồng lên nến: thang giá ẩn của riêng chỉ báo (RSI 0–100 không kéo méo thang giá cổ phiếu).
      const scale = over ? { priceScaleId: this.uid } : {};
      // Khung nhỏ của nhóm chỉ báo: mức tham chiếu (70/30, 0) luôn nằm trong khung dù đường chưa tới đó; tương quan luôn từ −1 tới 1.
      // Đọc lại mỗi lần đo: ngưỡng theo tham số (PSY, Ulcer Index) đổi được ở ⚙ mà không dựng lại series.
      const marks = this.look && this.ownScale ? () => (this.type === "correlation" ? [-1, 1] : this.levelValues()) : null;
      if (marks) {
        scale.autoscaleInfoProvider = (measure) => {
          const info = measure();
          const at = marks();
          if (!info || !info.priceRange || !at.length) return info;
          const { minValue, maxValue } = info.priceRange;
          return { ...info, priceRange: { minValue: Math.min(minValue, ...at), maxValue: Math.max(maxValue, ...at) } };
        };
      }

      // Chỉ báo vẽ theo giá tách ra pane riêng: kèm đường giá đóng cửa để biết giá đang ở đâu so với các đường;
      // hình vẽ (vùng đỡ, đường dự phóng) cũng bám vào thang giá của đường này.
      if (own && !this.ownScale) {
        this.ref = chart.addSeries(
          LW.LineSeries,
          { color: REF_COLOR, lineWidth: 1, priceLineVisible: false, crosshairMarkerVisible: false, priceFormat },
          paneIndex
        );
      }

      const group = [];
      for (const plot of this.def.plots) {
        const type = typeOf(plot);
        let handle;
        if (type === "cloud") {
          // Mây nằm dưới cùng nên trục giá lấy định dạng số của nó: thiếu priceFormat thì trục hiện 19800.00.
          handle = chart.addCustomSeries(
            new CloudSeries(),
            { lastValueVisible: false, priceLineVisible: false, priceFormat },
            paneIndex
          );
          handle.setSeriesOrder(0); // dưới nến
        } else if (type === "histogram") {
          // plot.axisLabel === false: không ghi số cuối trên trục (cột thưa như cột xanh Bạch tuộc: số cuối là cột cũ, dễ hiểu lầm).
          handle = chart.addSeries(
            LW.HistogramSeries,
            { priceLineVisible: false, lastValueVisible: this.hasLabel(plot), priceFormat, ...scale },
            paneIndex
          );
          if (over && !this.def.front) handle.setSeriesOrder(0); // cột nằm sau nến; Khối lượng (front) nằm trên nến
        } else if (DRAWERS[type]) {
          handle = new OverlayPrimitive(DRAWERS[type], group);
          (this.ref || priceSeries).attachPrimitive(handle);
        } else {
          handle = chart.addSeries(
            LW.LineSeries,
            {
              priceLineVisible: false,
              lastValueVisible: this.hasLabel(plot),
              crosshairMarkerVisible: false,
              priceFormat,
              ...scale,
              // plot.dots: chỉ chấm tại các điểm có giá trị, không nối (chấm xanh của Bạch tuộc).
              ...(plot.dots ? { lineVisible: false, pointMarkersVisible: true, pointMarkersRadius: DOT_RADIUS } : {}),
            },
            paneIndex
          );
        }
        this.handles.set(plot.key, handle);
      }

      // Pane mới lấy thang giá theo cài đặt chung của biểu đồ, mà thư viện ghi đè mỗi lần chart-cell.js đặt thang của pane giá
      // (chart.priceScale("right")). Đang chọn nút Tự động (chế độ "fixed") thì pane mới sinh ra với autoScale tắt: thang không bao
      // giờ vừa với đường, khung trống, trục không có số, phải tắt bật lại mới hiện (tái hiện 25/12/2026). Khung mới luôn ở A sáng.
      // Thang logarit, lề trên dưới (⚙ Hiển thị) cũng chỉ của khung giá: khung mới về thang thường, lề mặc định.
      if (pane) chart.priceScale("right", paneIndex).applyOptions({ autoScale: true, mode: 0, scaleMargins: { top: 0.08, bottom: 0.08 } });

      if (this.def.levels) {
        const first = [...this.handles.values()].find((h) => h.createPriceLine);
        this.priceLines = this.levelValues().map((price) =>
          first.createPriceLine({ price, color: "#787b86", lineWidth: 1, lineStyle: LW.LineStyle.Dashed, axisLabelVisible: false })
        );
      }
      this.applyStyles();
    }

    detach() {
      const { chart, priceSeries } = this.host;
      const paneIndex = this.place === "own" ? this.paneIndex() : 0;
      for (const handle of this.handles.values()) {
        if (handle instanceof OverlayPrimitive) (this.ref || priceSeries).detachPrimitive(handle);
        else chart.removeSeries(handle);
      }
      if (this.ref) chart.removeSeries(this.ref);
      this.ref = this.refData = this.legendRoom = null;
      this.handles.clear();
      this.priceLines = [];
      this.band = null;
      const pane = paneIndex > 0 ? chart.panes()[paneIndex] : null;
      if (pane && pane.getSeries().length === 0) chart.removePane(paneIndex);
    }

    /* Đặt chỉ báo chồng lên nến vào một dải ở đáy khung nến. */
    setBand(band) {
      if (this.band && this.band.top === band.top && this.band.bottom === band.bottom) return;
      this.band = band;
      const series = [...this.handles.values()].find((h) => h.priceScale);
      series.priceScale().applyOptions({ scaleMargins: band });
    }

    /* Khung riêng theo giá: chừa phía trên cho dòng chú thích (Ichimoku dài tới 3 dòng), phía dưới cho nhãn cuối đường. */
    fitLegend(paneHeight) {
      // Đang rê chuột thì dòng chú thích mở rộng tạm thời: chừa chỗ theo nó thì cả khung nhảy dưới con trỏ.
      if (!this.ref || !paneHeight || this.row.matches(":hover, :focus-within")) return;
      const top = Math.round(Math.min(0.4, (this.row.offsetHeight + 8) / paneHeight) * 100) / 100;
      if (top === this.legendRoom) return;
      this.legendRoom = top;
      this.ref.priceScale().applyOptions({ scaleMargins: { top, bottom: 0.1 } });
    }

    applyStyles() {
      const d = display();
      for (const plot of this.def.plots) {
        const handle = this.handles.get(plot.key);
        if (!handle) continue; // đang tắt hẳn (collapseHidden)
        const st = this.styles[plot.key];
        const shown = this.isShown(plot);
        const type = typeOf(plot);
        if (type === "line") {
          const { width, alpha } = WEIGHTS[st.weight];
          handle.applyOptions({ visible: shown, lastValueVisible: this.hasLabel(plot), lineWidth: Math.min(4, Math.max(1, width + d.thick)), color: alpha < 1 ? withAlpha(st.color, alpha) : ink(st.color) });
        }
        else if (type === "histogram") handle.applyOptions({ visible: shown, lastValueVisible: this.hasLabel(plot) });
        else if (type === "cloud") {
          const alpha = Math.min(1, ((plot.alpha ?? 0.2) * d.cloud) / 100);
          handle.applyOptions({
            visible: shown,
            upColor: withAlpha(st.color, alpha),
            downColor: withAlpha(st.color2 || st.color, alpha),
          });
        }
      }
      const levels = this.levelValues();
      this.priceLines.forEach((line, k) => line.applyOptions({ lineVisible: d.levels && !this.hidden, ...(k < levels.length ? { price: levels[k] } : {}) }));
    }

    /* Mức tham chiếu nét đứt: mảng cố định (RSI 70/30) hoặc hàm của tham số (PSY 75/25, ngưỡng Ulcer Index). */
    levelValues() {
      const { levels } = this.def;
      return (typeof levels === "function" ? levels(this.params) : levels) || [];
    }

    /* Tính lại từ nến hiện có. Đường đang ẩn nhận dữ liệu rỗng để không kéo dài trục thời gian. */
    recompute() {
      if (!this.handles.size) return;
      const { candles, axis } = this.host.data;
      this.values.clear();
      this.downs.clear();
      this.statics = [];
      this.cardInfo = null;
      this.status = "";
      let active = candles.length > 0 && this.def.plots.some((p) => this.isShown(p));
      let out = {};
      if (active) {
        // Một chỉ báo tính lỗi (dữ liệu lạ, tham số lạ) chỉ làm trống chính nó: lỗi lọt ra ngoài thì vòng tính lại ở setData,
        // updateData dừng giữa chừng, mọi chỉ báo xếp sau còn khung mà không có đường, phải tắt bật lại mới hiện.
        try {
          const input = this.def.scope === "visible" ? this.host.visibleCandles() : candles;
          if (input.length) out = this.def.compute(input, this.params, this.host.context(this)) || {};
          if (this.def.legend) this.statics = this.def.legend(out, this.params);
          if (this.def.card) this.cardInfo = this.def.card(out, this.params);
        } catch (err) {
          console.error(`Chỉ báo ${this.def.id} tính lỗi`, err);
          out = {};
          this.statics = [];
          this.cardInfo = null;
          this.status = "lỗi khi tính";
          active = false;
        }
      }
      if (this.def.format === "volume") this.unit = out.volume ? unitOf(out.volume) : null; // null: chưa có nến, ghi kiểu gọn

      // Chỉ báo chỉ tính trên đoạn đang xem (VPVR) tính lại mỗi lần kéo biểu đồ: nến không đổi thì khỏi vẽ lại đường giá.
      if (this.ref) {
        const data = active ? this.host.data : null;
        if (data !== this.refData || !data) {
          const rows = data ? placeLine(candles.map((c) => c.close), 0, axis) : [];
          this.ref.setData(rows);
          this.refData = data;
        }
        if (data) this.values.set(REF, new Map(candles.map((c) => [c.time, c.close])));
      }

      // Cột chồng lên nến thì nhạt bớt để nến vẫn rõ; chỉ báo vốn đặt sẵn trên nến (def.home, Khối lượng) giữ nguyên độ rõ của nó.
      const fade = this.banded && !this.def.home ? 0.6 : 1;
      for (const plot of this.def.plots) {
        const handle = this.handles.get(plot.key);
        const st = this.styles[plot.key];
        const type = typeOf(plot);
        const show = active && this.isShown(plot);
        const offset = plot.offset ? plot.offset(this.params) : 0;

        if (DRAWERS[type]) {
          handle.set(show ? out[plot.key] || null : null, {
            color: st.color,
            color2: st.color2,
            weight: WEIGHTS[st.weight],
            styles: this.shownStyles(),
          });
        } else if (!show) {
          handle.setData([]);
        } else if (type === "cloud") {
          handle.setData(placeCloud(out[plot.upper], out[plot.lower], offset, axis));
        } else {
          const [up, down] = [st.color, st.color2].map((c) => c && withAlpha(c, (plot.alpha ?? 1) * fade));
          const data =
            type === "histogram"
              ? placeHistogram(out[plot.key], offset, axis, up, down, plot.colorBy ? out[plot.colorBy] : null)
              : placeLine(out[plot.key], offset, axis, plot.gaps);
          const second = secondOf(plot, this.params, out, offset, axis);
          const above = second ? splitColors(data, second, st, WEIGHTS[st.weight].alpha) : null;
          handle.setData(type === "histogram" && this.tone ? this.toneData(plot.key, data) : data);
          if (type === "histogram") this.downs.set(plot.key, new Set(data.filter((d) => d.color === down).map((d) => d.time)));
          if (above) this.downs.set(plot.key, above); // số trên chú thích cùng màu với đoạn đường (UI trên ngưỡng, cặp ngoài Bạch tuộc đi xuống)
          this.values.set(plot.key, new Map(data.filter((d) => d.value !== undefined).map((d) => [d.time, d.value])));
        }
      }
    }

    /* Các cột của đường `key` tô theo độ cao so với cột cao nhất của sóng chứa nó: không phụ thuộc đoạn đang xem, kéo hay thu phóng
     * không phải tô lại. Chồng lên nến thì vẫn nhạt bớt (alpha) để nến còn rõ. */
    toneData(key, data) {
      const peaks = wavePeaks(data.map((d) => d.value));
      const st = this.styles[key];
      const { tone } = this;
      const alpha = this.banded ? 0.6 : 1;
      return data.map((d, i) => {
        const [color, pale] = d.value < 0 ? [st.color2, tone.pale2] : [st.color, tone.pale];
        return { ...d, color: toneColor(color, pale, peaks[i] ? Math.abs(d.value) / peaks[i] : 1, tone, alpha) };
      });
    }

    /* Dựng lại dòng chú thích (tên, nút, chỗ chứa giá trị). Giá trị theo thời gian điền ở updateValues. */
    /* Số trên chú thích: khối lượng dạng gọn (8,77 M), còn lại theo độ chính xác của chỉ báo. */
    formatValue(value) {
      if (this.def.format === "volume") return this.unit ? inUnit(value, this.unit) : fmt.compact(value);
      return fmt.num(value, this.def.precision ?? 2);
    }

    staticText(s) {
      const number = "value" in s ? this.formatValue(s.value) + (s.to === undefined ? "" : `–${this.formatValue(s.to)}`) : "";
      return [number, s.text].filter(Boolean).join(" ");
    }

    renderRow() {
      const nameOnly = Boolean(this.def.hideValues); // chú thích chỉ ghi tên
      const lines = nameOnly ? [] : this.def.plots.filter((p) => hasValues(p) && this.isShown(p));
      const named = this.def.plots.filter(hasValues).length > 1;
      const values = lines.map(
        (plot) =>
          `<span class="lg-val">${named && !plot.bare ? `<span class="muted">${esc(this.plotLabel(plot))}</span> ` : ""}` +
          `<b data-plot="${esc(plot.key)}" style="color:${ink(this.styles[plot.key].color)}">—</b></span>`
      );
      if (this.ref && !this.hidden && !nameOnly) {
        values.unshift(`<span class="lg-val"><span class="muted">Giá</span> <b data-plot="${REF}" style="color:${REF_COLOR}">—</b></span>`);
      }
      const statics = (nameOnly ? [] : this.statics).map(
        (s) => `<span class="lg-val"><span class="muted">${esc(s.label)}</span> <b>${esc(this.staticText(s))}</b></span>`
      );
      const button = (act, title, icon) =>
        `<button type="button" class="lg-btn" data-act="${act}" title="${title}" aria-label="${title} ${esc(this.label())}">${icon}</button>`;

      this.row.classList.toggle("off", this.hidden);
      this.row.classList.toggle("pinned", Boolean(this.def.pinValues || (this.look && this.ownScale && this.place === "own"))); // khung riêng của nhóm: góc khung còn chỗ, ghi luôn số
      this.row.innerHTML =
        `<span class="lg-ind-name" data-act="settings">${esc(this.label())}</span>` +
        `<span class="lg-ctl">` +
        button(
          "toggle",
          this.def.collapseHidden ? (this.hidden ? "Bật" : "Tắt") : this.hidden ? "Hiện" : "Ẩn",
          this.hidden ? ICONS.eyeOff : ICONS.eye
        ) +
        (this.attached
          ? this.place === "own" ? button("place", PLACE_NAMES.over, ICONS.over) : button("place", PLACE_NAMES.own, ICONS.split)
          : "") +
        button("settings", "Cài đặt", ICONS.gear) +
        (this.def.builtin ? "" : button("remove", "Xóa", ICONS.close)) +
        `</span>` +
        `<span class="lg-vals">${values.join("")}${statics.join("")}` +
        (this.status ? `<span class="lg-status muted">${esc(this.status)}</span>` : "") +
        `</span>`;
      this.valueEls = [...this.row.querySelectorAll("[data-plot]")];
    }

    /* Những gì rê chuột vào được: { name, color, series, value(i), paths, note(ahead), rough }.
     * value(i): giá trị tại nến i để ghi ra, số hoặc { from, to }; paths: các nét của nó, mỗi nét là hàm nến → giá;
     * rough: giá trị ước lượng (hình vẽ), ghi tròn số; fill: rê vào giữa hai nét cũng tính (vùng giá);
     * prim, shape: primitive và hình trong đó, để bật nhãn của hình. */
    traces() {
      const { axis, candles } = this.host.data;
      const out = [];
      const line = (series, color, name, at, note, more) => out.push({ series, color, name, value: at, paths: [at], note, ...more });
      const saved = (key) => (i) => this.values.get(key)?.get(axis.at(i)) ?? null;
      if (this.hidden || !this.attached) return out;
      if (this.ref) line(this.ref, REF_COLOR, "Giá", saved(REF), () => "Giá đóng cửa, vẽ kèm để so với các đường.");

      const named = this.def.plots.filter(hasValues).length > 1;
      const about = this.def.desc ? `Dùng để ${this.def.desc}` : "";
      for (const plot of this.def.plots) {
        const handle = this.handles.get(plot.key);
        if (!this.isShown(plot) || !handle) continue;
        const type = typeOf(plot);
        const { color, color2 } = this.styles[plot.key];
        const label = this.plotLabel(plot);
        if (type === "line") {
          const note = plot.note ? (ahead) => plot.note(this.params, ahead) : () => about;
          line(handle, color, named && !plot.bare ? label : this.label(), saved(plot.key), note);
          continue;
        }
        if (!(handle instanceof OverlayPrimitive) || !handle.data) continue;
        const noteOf = (shape) => (ahead) => (typeof shape.note === "function" ? shape.note(ahead) : shape.note || about);
        const { levels = [], lines = [], zones = [], bands = [], rings = [] } = handle.data;
        for (const ring of rings) {
          const shade = isLight() ? color : color2;
          line(handle.series, shade, ring.name, (i) => (i === Math.round(ring.i) ? ring.price : null), noteOf(ring), { prim: handle, shape: ring });
        }
        for (const level of levels) {
          const at = (i) => (i >= 0 && (level.from === undefined || axis.at(i) >= level.from) ? level.price : null);
          line(handle.series, color, `${label} ${level.label}`, at, noteOf(level), { prim: handle, shape: handle });
        }
        for (const shape of lines) {
          const own = lineStyle(shape, handle.options);
          if (own) line(handle.series, own, shape.name || shape.label || label, (i) => priceAt(shape.points, i), noteOf(shape), { rough: true, prim: handle, shape });
        }
        const area = (shape, shade, from, to, fill) =>
          out.push({
            series: handle.series,
            color: shade,
            name: shape.name || shape.label || label,
            value: (i) => (from(i) === null ? null : { from: from(i), to: to(i) }),
            paths: [from, to],
            note: noteOf(shape),
            rough: true,
            fill,
            prim: handle,
            shape,
          });
        for (const z of zones) {
          const edge = (price) => (i) => (i >= z.i && i <= z.until ? price : null);
          area(z, z.alt ? color2 : color, edge(z.from), edge(z.to), true);
        }
        for (const band of bands) {
          const edge = (key) => (i) => priceAt(band.points.map((p) => ({ i: p.i, price: p[key] })), i);
          area(band, color, edge("from"), edge("to"));
        }
      }
      return out;
    }

    updateValues(time) {
      for (const el of this.valueEls || []) {
        const map = this.values.get(el.dataset.plot);
        el.textContent = this.formatValue(map ? map.get(time) : undefined);
        const downs = this.downs.get(el.dataset.plot); // số cùng màu với cột của nó
        if (downs) el.style.color = ink(this.styles[el.dataset.plot][downs.has(time) ? "color2" : "color"]);
      }
    }
  }

  /* Giá gần nhất đặt lệnh được. HOSE: dưới 10.000 đồng bước 10, dưới 50.000 bước 50, từ 50.000 bước 100; ETF, chứng quyền luôn 10; HNX,
   * UPCoM: 100 (cùng luật tick_of trong signals.py). Chỉ số: 2 số lẻ. */
  function snapTo(price, ticker, isIndex) {
    if (isIndex) return Math.round(price * 100) / 100;
    const [exchange, symbol = ""] = String(ticker).split(":");
    const fund = /^(E1VFVN30|FUE\w+|C[A-Z]{3}\d{4})$/.test(symbol);
    const tick = exchange !== "HOSE" ? (fund ? 1 : 100) : fund || price < 10000 ? 10 : price < 50000 ? 50 : 100;
    return Math.round(price / tick) * tick;
  }

  /* ---------- Lưu danh sách chỉ báo ---------- */

  const VERSION = 14;

  // Bản 9: hai Ichimoku chỉ dùng một bộ số, một bộ màu và độ đậm (xem ichimoku.js).
  const ICHIMOKU_PERIODS = ["tenkan", "kijun", "senkouB", "shift", "chikou", "dg1", "dg2"];
  const ICHIMOKU_LINES = ["tenkan", "kijun", "chikou", "dg1", "dg2"];
  const OLD_POC = "#ef5350"; // bản 10: màu POC cũ của VPVR, trùng màu nến giảm

  /* Thay các mục `keys` của một nhóm trong bản lưu (params hoặc styles) bằng pick(mục cũ), để lấy mặc định mới. */
  const unset = (saved, keys, pick) =>
    Object.fromEntries(Object.entries(saved).map(([key, v]) => [key, keys.includes(key) ? pick(v) : v]));

  /* Bản lưu (bản cũ là mảng, bản mới là { version, list }) → danh sách chỉ báo; null nếu chưa lưu / hỏng.
   * Trước bản 3, chỉ báo vẽ theo giá chưa tách khung được mà vẫn bị ghi kèm chỗ đặt "khung riêng":
   * bỏ giá trị đó đi, nếu không Ichimoku, MA của người dùng tự nhảy xuống khung dưới.
   * Trước bản 5, khoảng giá dự phóng 80% mặc định hiện: nay mặc định ẩn, bản lưu cũ cũng ẩn theo, bật lại thì giữ.
   * Trước bản 6, dự phóng mặc định 26 nến: nay là 10, ai chưa tự đổi thì chuyển theo một lần, chọn lại 26 thì giữ.
   * Trước bản 7, trendline tự nối mặc định hiện: nay mặc định ẩn, bản lưu cũ cũng ẩn theo, bật lại thì giữ.
   * Trước bản 8, MA khối lượng mặc định ẩn: nay mặc định hiện, bản lưu cũ cũng hiện theo, tắt đi thì giữ.
   * Trước bản 9 (22/12/2026, người dùng yêu cầu): Ichimoku dự phóng có bộ số 17 – 26 – 52 và màu riêng. Nay cả hai Ichimoku về
   * đúng 9 – 17 – 26 – 26 – 26; 65 – 129 (số tự đặt cũng bỏ), Tenkan, Kijun, Chikou, hai dao găm về màu và độ đậm mới, Chikou
   * hiện. Khối lượng về nằm trong khung nến. Chỉ một lần: sau đó người dùng đổi lại thì giữ.
   * Trước bản 10 (22/12/2026, người dùng yêu cầu): hai màu của VPVR là ngoài / trong vùng chính, nay là mua / bán (xanh biển,
   * vàng) nên màu cũ bỏ đi; đường POC đỏ cũ trùng màu nến giảm về đỏ tươi mới, màu tự chọn khác thì giữ.
   * Trước bản 11 (24/12/2026, người dùng yêu cầu): Ichimoku dự phóng của người dùng (bật bằng nút Dự phóng, không thuộc nhóm) luôn vẽ đủ
   * các đường Ichimoku. Nay nó là dự phóng chạy nền: không nhóm nào đang bật có Ichimoku thì chỉ hiện mũi tên giá.
   * Trước bản 12 (25/12/2026, người dùng yêu cầu): có chỉ báo "Tổng hợp" (tong-hop) riêng trong hộp ƒx; nay gộp vào Ichimoku dự phóng nên
   * bỏ khỏi bản lưu. Vùng vận động (khoảng giá 80%) của dự phóng mặc định hiện lại, bản lưu cũ cũng hiện theo một lần, tắt đi thì giữ.
   * Trước bản 13 (31/12/2026, người dùng yêu cầu): xem oneIchimoku, joinIchimoku. */
  function readList(value) {
    const list = upgrade(value);
    return list && !Array.isArray(value) && value.version >= 13 ? list : list && joinIchimoku(list);
  }

  const MERGED = "ichimoku-forecast"; // chỉ báo Ichimoku duy nhất từ bản 13

  /* Bản 13, một chỉ báo: "Ichimoku Trịnh Phát" cũ thành chỉ báo Ichimoku chung, không dự phóng, vẫn chỉ vẽ những gì nó từng vẽ (mây mỏng,
   * vùng đỡ / cản ẩn, bật ở ⚙). "Ichimoku dự phóng" cũ: do nhóm bật thì thôi kèm dự phóng, người dùng tự bật thì dự phóng vẫn chạy. */
  function oneIchimoku(spec) {
    if (!spec) return spec;
    if (spec.type === MERGED) return { ...spec, project: !spec.hidden && (!spec.item || spec.lent === "shown") };
    if (Indicators.current(spec.type) !== MERGED) return spec;
    const quietly = Object.fromEntries(["thinClouds", "zones"].map((key) => [key, { visible: false }]));
    return { ...spec, type: MERGED, was: spec.type, styles: { ...spec.styles, ...quietly } };
  }

  /* Bản 13, cả danh sách: biểu đồ từng có cả hai chỉ báo cùng bộ số thì chỉ giữ một, để không vẽ chồng hai lần. Bản đang ẩn nhường bản đang
   * hiện; cả hai đang hiện thì giữ bản dự phóng, coi như người dùng tự thêm và cho hiện đủ các đường. */
  function joinIchimoku(list) {
    const periods = (spec) => JSON.stringify(ICHIMOKU_PERIODS.map((key) => Indicators.defaults(Indicators.get(MERGED), { ...spec.base, ...spec.params })[key]));
    const out = [...list];
    for (const plain of list.filter((s) => s && s.was)) {
      const twin = out.findIndex((s) => s && s.type === MERGED && !s.was && periods(s) === periods(plain));
      if (twin < 0 || plain.item) continue;
      if (out[twin].hidden && !out[twin].item && !plain.hidden) {
        out.splice(twin, 1);
        continue;
      }
      if (!plain.hidden) out[twin] = { ...out[twin], priceOnly: undefined, ...(out[twin].item ? { lent: "shown" } : {}) };
      out.splice(out.indexOf(plain), 1);
    }
    return out.map((spec) => {
      if (!spec || !spec.was) return spec;
      const { was, ...kept } = spec;
      return kept;
    });
  }

  /* Đổi từng chỉ báo của bản lưu cũ sang cách lưu hiện tại, không gộp chỉ báo nào (rest của nhóm cần đúng số phần tử). */
  function upgrade(value) {
    const list = Array.isArray(value) ? value : value && Array.isArray(value.list) ? value.list : null;
    const version = list && (value.version || 0);
    if (!list || version >= VERSION) return list;
    return list.filter((spec) => !(version < 12 && spec && spec.type === "tong-hop")).map((spec) => {
      const def = spec && Indicators.get(spec.type);
      if (!def) return spec;
      const out = { ...spec };
      if (version < 3 && def.pane === "price") out.places = undefined;
      if (def.id === "volume") {
        if (spec.styles && spec.styles.ma && spec.styles.ma.visible === false && version < 8) out.styles = { ...spec.styles, ma: { ...spec.styles.ma, visible: undefined, weight: undefined } };
        if (version < 9) delete out.places;
      }
      if (def.id === "vpvr" && version < 10 && out.styles) {
        const { profile, lines } = out.styles;
        out.styles = { ...out.styles };
        if (profile) out.styles.profile = { ...profile, color: undefined, color2: undefined };
        if (lines && String(lines.color).toLowerCase() === OLD_POC) out.styles.lines = { ...lines, color: undefined };
      }
      if (def.id === "ichimoku-forecast") {
        const p = spec.params;
        if (version < 11 && !spec.item) out.priceOnly = true;
        if (version < 6 && p && p.ahead === 26) out.params = { ...p, ahead: undefined };
        if (version < 5 && spec.styles) out.styles = { ...spec.styles, priceRange: undefined };
        if (version < 7 && out.styles && out.styles.trendlines) out.styles = { ...out.styles, trendlines: { ...out.styles.trendlines, visible: undefined } };
        // Trước bản 14: mây dự phóng mặc định 10 nến, nay dài theo số nến dự phóng; khe mây đổi từ đường vàng sang vòng tròn tím / trắng.
        if (version < 14 && out.params && out.params.kumo === 10) out.params = { ...out.params, kumo: undefined };
        if (version < 14 && out.styles && out.styles.gap) out.styles = { ...out.styles, gap: { ...out.styles.gap, color: undefined, color2: undefined } };
        if (out.params && version < 9) out.params = unset(out.params, ICHIMOKU_PERIODS, () => undefined);
        if (version < 12 && out.styles && out.styles.priceRange) out.styles = { ...out.styles, priceRange: { ...out.styles.priceRange, visible: undefined } };
      }
      if ((def.id === "ichimoku-forecast" || def.id === "ichimoku") && out.styles && version < 9) {
        out.styles = unset(out.styles, ICHIMOKU_LINES, (st) => st && { ...st, color: undefined, weight: undefined });
        // Chikou của Ichimoku dự phóng trước đây mặc định ẩn; của Ichimoku Trịnh Phát vẫn hiện, ai đã tắt thì giữ.
        if (def.id === "ichimoku-forecast" && out.styles.chikou) out.styles.chikou = { ...out.styles.chikou, visible: undefined };
      }
      return version < 13 ? oneIchimoku(out) : out;
    });
  }

  /* Các nhóm chỉ báo của bản lưu: groups: nhóm đang bật; rest: { mục: cài đặt đã cất khi tắt nhóm }; pairs: các mã trong bảng tương quan;
   * members: { nhóm: [mục] } lúc lưu, để biết từ đó tới giờ nhóm đã thêm bỏ gì (syncMembers). Bản lưu trước khi có nhóm thì chưa bật
   * nhóm nào; trước khi sửa được nhóm (24/12/2026) thì nhóm là bản gốc. Nhóm tự tạo đã bị xóa (ở biểu đồ khác) mà bản lưu còn bật thì
   * vẫn giữ id và danh sách mục lúc lưu, để syncMembers gỡ các chỉ báo của nó. */
  function readGroups(value) {
    const { GROUPS, PAIRS } = Groups;
    const { groups, rest, pairs, members, version } = value && !Array.isArray(value) ? value : {};
    const kept = Object.entries(rest || {}).filter(([key, spec]) => Groups.item(key) && spec && Indicators.current(spec.type) === Groups.item(key).def);
    const specs = upgrade({ version, list: kept.map(([, spec]) => spec) }).map((spec) => {
      if (!spec.was) return spec;
      const { was, ...clean } = spec;
      return clean;
    });
    const had = (id) => members && typeof members === "object" && Array.isArray(members[id]) && members[id].filter((key) => typeof key === "string");
    const all = Groups.list();
    const on = Array.isArray(groups) ? groups.filter((id) => typeof id === "string") : [];
    const lost = [...new Set(on.filter((id) => Groups.MADE_RE.test(id) && !all.some((g) => g.id === id)))];
    const base = (g) => (GROUPS.find((b) => b.id === g.id) || g).items; // nhóm gốc: bản gốc; nhóm tự tạo: danh sách hiện tại
    return {
      groups: [...all.map((g) => g.id), ...lost].filter((id) => on.includes(id)),
      rest: Object.fromEntries(kept.map(([key], k) => [key, specs[k]])),
      pairs: Array.isArray(pairs) ? [...new Set(pairs.filter((s) => typeof s === "string" && /^[A-Z0-9]+:[A-Z0-9]+$/.test(s)))] : [...PAIRS],
      members: Object.fromEntries([...all.map((g) => [g.id, had(g.id) || [...base(g)]]), ...lost.map((id) => [id, had(id) || []])]),
    };
  }

  function loadSaved(tab) {
    let saved = null;
    try {
      saved = JSON.parse(localStorage.getItem(tabKey(STORAGE_KEY, tab)) || "null");
    } catch (_) { /* hỏng → như chưa lưu */ }
    return { list: readList(saved), ...readGroups(saved) };
  }

  /* Danh sách chỉ báo của từng tab, cho chart-tabs.js. Trình duyệt hết chỗ lưu thì ném lỗi. */
  const store = {
    /* Tab trống: chỉ còn nến và khối lượng (chỉ báo builtin): người dùng yêu cầu 28/12/2026 giá và khối lượng luôn có sẵn. */
    blank(tab) {
      const list = Indicators.list().filter((d) => d.builtin).map((d) => ({ type: d.id }));
      localStorage.setItem(tabKey(STORAGE_KEY, tab), JSON.stringify({ version: VERSION, list }));
    },
    copy(from, to) {
      const saved = localStorage.getItem(tabKey(STORAGE_KEY, from));
      if (saved !== null) localStorage.setItem(tabKey(STORAGE_KEY, to), saved); // chưa lưu: cả hai cùng dùng bộ có sẵn
    },
    beside: (from, to) => store.copy(from, to),
    carry: (from, to) => store.copy(from, to),
    drop(tab) {
      localStorage.removeItem(tabKey(STORAGE_KEY, tab));
    },
    /* Ẩn / hiện các đường `plots` của chỉ báo loại `type` trong bản lưu của một đồ thị chưa mở (đang ẩn trong tab), để nút đồng bộ
     * cả tab không bỏ sót nó. Đồ thị đang mở thì đổi qua show() của nó, đừng gọi hàm này: nó lưu đè lên. */
    show(tab, type, plots, visible) {
      const key = tabKey(STORAGE_KEY, tab);
      let saved = null;
      try { saved = JSON.parse(localStorage.getItem(key)); } catch (_) { return; }
      if (!saved || typeof saved !== "object" || !Array.isArray(saved.list) || !saved.list.some((s) => s && s.type === type)) return;
      const list = saved.list.map((s) => {
        if (!s || s.type !== type) return s;
        const styles = { ...(s.styles && typeof s.styles === "object" ? s.styles : {}) };
        for (const plot of plots) styles[plot] = { ...(styles[plot] || {}), visible };
        return { ...s, styles };
      });
      localStorage.setItem(key, JSON.stringify({ ...saved, list }));
    },
    /* Gỡ chỉ báo loại `type` khỏi bản lưu của mọi tab, dùng một lần khi thôi bật sẵn nó. Bản đang thuộc một nhóm thì cất cài đặt vào
     * `rest` như khi người dùng tự xóa, bật lại nhóm hay nút riêng vẫn còn nguyên. Trả về số tab đã sửa. */
    forget(type) {
      const keys = Array.from({ length: localStorage.length }, (_, i) => localStorage.key(i))
        .filter((key) => key === STORAGE_KEY || key.startsWith(STORAGE_KEY + "@"));
      let count = 0;
      for (const key of keys) {
        let saved = null;
        try { saved = JSON.parse(localStorage.getItem(key)); } catch (_) { continue; }
        if (!saved || typeof saved !== "object" || !Array.isArray(saved.list)) continue;
        const gone = saved.list.filter((s) => s && s.type === type);
        if (!gone.length) continue;
        const rest = { ...(saved.rest && typeof saved.rest === "object" ? saved.rest : {}) };
        for (const s of gone) if (s.item && !s.lent) rest[s.item] = s;
        localStorage.setItem(key, JSON.stringify({ ...saved, list: saved.list.filter((s) => !gone.includes(s)), rest }));
        count++;
      }
      return count;
    },
  };

  /**
   * create({ chart, LW, priceSeries, wrap, legendBox, defaults, loadSymbol, ownSource, aiSource, trendlines, onChange }) – chưa có chỉ báo nào, open(tab) mới nạp.
   *   priceSeries:  series nến (gắn primitive VPVR, Fibonacci)
   *   wrap:         khung chứa biểu đồ (đặt chú thích của các pane riêng)
   *   legendBox:    chỗ đặt chú thích chỉ báo vẽ trên giá (dưới dòng OHLC)
   *   defaults:     [{ type, base, colors }] – chỉ báo có sẵn khi người dùng chưa có lựa chọn đã lưu.
 *                 Chỉ báo builtin (Khối lượng) luôn có mặt: thiếu trong bản lưu thì tự thêm lại.
   *   loadSymbol(symbol, res) → Promise<candles> (time đã cộng múi giờ như nến chính) – cho Correlation
   *   ownSource(khung) → { key, load }: nến khung khác của chính mã đang xem, load() trả như loadSymbol; null nếu chưa có mã.
   *                 key đổi khi đổi mã hoặc loại giá
   *   trendlines(): [{ name, at: (nến) → giá }] – trendline vẽ tay đang hiện, là mốc của Ichimoku dự phóng
   *   onChange():   gọi sau mỗi thay đổi (để vẽ lại chú thích)
   *   priceDigits(): số chữ số lẻ của giá nến đang xem (cổ phiếu 0, chỉ số 2), chỉ báo vẽ theo giá dùng cùng số này
   * Trả về { setData(candles, times, res), updateData(candles, times), updateLegend(time), futureBars(), setFull(on), open(tab), openPicker(),
   *          find(type), turn(type, params), show(type, plot, on), redraw(), groups }. groups: khối lượng và các nhóm chỉ báo, xem chart-groups.js.
   */
  function create({ chart, LW, priceSeries, wrap, legendBox, defaults, loadSymbol, ownSource, aiSource = () => null, trendlines = () => [], onChange, priceDigits = () => 2, snapPrice = (v) => v }) {
    const host = { chart, LW, priceSeries, data: { candles: [], axis: makeTimeAxis([], "D"), res: "D" }, full: false, priceDigits };
    let digits = priceDigits(); // số lẻ lúc các series được định dạng lần cuối
    const instances = [];
    let tab = null; // tab đang hiện, chọn danh sách chỉ báo nào được dùng
    const byUid = (uid) => instances.find((i) => i.uid === uid);
    let lastTime;

    /* Số nến tương lai mà các chỉ báo đang hiện cần tới. */
    const futureBars = () => Math.max(0, ...instances.map((i) => (i.hidden ? 0 : i.futureBars())));

    /* ---------- Dữ liệu cho chỉ báo ---------- */

    host.visibleCandles = () => {
      const { candles } = host.data;
      const range = chart.timeScale().getVisibleLogicalRange();
      if (!range || !candles.length) return candles;
      const from = Math.max(0, Math.floor(range.from));
      const to = Math.min(candles.length - 1, Math.ceil(range.to));
      return from > to ? [] : candles.slice(from, to + 1);
    };

    // Dữ liệu mã khác (Correlation): tải một lần cho mỗi lần nạp nến chính.
    const extra = new Map(); // symbol → { state: "loading" | "ok" | "error", candles }
    const dayKey = (t) => (host.data.res === "D" ? Math.floor(t / DAY) : t);

    // Nến khung khác của mã đang xem (Ichimoku dự phóng xét đa khung): tải nền, cũ quá thì tải lại mà vẫn dùng bản
    // đang có, để hình trên biểu đồ không nhấp nháy mỗi lần nạp lại nến chính.
    const sources = new Map(); // key của ownSource → { at, busy, candles }
    const SOURCE_AGE = 5 * 60 * 1000;
    const MAX_SOURCES = 12;

    /* Tính lại các chỉ báo xét nhiều khung (Ichimoku dự phóng) trên nến đang có. */
    function redraw() {
      for (const i of instances) {
        if (!i.def.frames) continue;
        i.recompute();
        i.renderRow();
      }
      refresh();
    }

    function sourceOf(res) {
      if (res === host.data.res) return host.data.candles;
      const own = ownSource(res);
      if (!own) return null;
      let entry = sources.get(own.key);
      if (!entry) {
        if (sources.size >= MAX_SOURCES) sources.delete(sources.keys().next().value);
        sources.set(own.key, (entry = { at: 0, busy: false, candles: null }));
      }
      if (!entry.busy && Date.now() - entry.at > SOURCE_AGE) {
        entry.busy = true;
        own.load()
          .then((candles) => {
            entry.candles = candles;
            if (ownSource(res)?.key !== own.key) return; // đã sang mã khác trong lúc tải
            for (const i of instances) i.past.clear(); // các dự phóng cũ cũng xét khung này
            redraw();
          })
          .catch(() => {}) // thiếu khung nào thì xét các khung còn lại, lần sau thử tiếp
          .finally(() => {
            entry.at = Date.now();
            entry.busy = false;
          });
      }
      return entry.candles;
    }

    // Đường Dự đoán AI của mã đang xem (/api/forecast/ai, server tính bằng code trang backtest): tải nền như sourceOf; cũ quá thì
    // tải lại, nhờ vậy qua 15:00 đường tự tính lại trên phiên vừa đóng cửa mà vẫn vẽ bản đang có trong lúc chờ.
    const forecasts = new Map(); // key của aiSource → { at, busy, data, error }
    const AI_AGE = 10 * 60 * 1000;

    function aiOf(inst) {
      const own = aiSource();
      if (!own) return null;
      let entry = forecasts.get(own.key);
      if (!entry) {
        if (forecasts.size >= MAX_SOURCES) forecasts.delete(forecasts.keys().next().value);
        forecasts.set(own.key, (entry = { at: 0, busy: false, data: null, error: "" }));
      }
      if (!entry.busy && Date.now() - entry.at > AI_AGE) {
        entry.busy = true;
        own.load()
          .then(
            (data) => {
              entry.data = data;
              entry.error = "";
            },
            (err) => {
              entry.error = (err && err.message) || "không tải được";
            }
          )
          .finally(() => {
            entry.at = Date.now();
            entry.busy = false;
            if (aiSource()?.key === own.key) redraw(); // đã sang mã khác trong lúc tải thì thôi
          });
      }
      if (!entry.data) inst.status = entry.error ? `Dự đoán AI: ${entry.error}` : "đang tính Dự đoán AI…";
      return entry.data;
    }

    /* Dữ liệu cho một lần tính. Dự phóng đang tắt thì bỏ hết phần chỉ nó cần: không hỏi server đường AI, không tải VNINDEX. */
    host.context = (inst) => {
      const ctx = contextOf(inst);
      return inst.def?.forecastPlots && !inst.project ? { res: ctx.res, source: ctx.source, snap: ctx.snap, project: false } : ctx;
    };

    const contextOf = (inst) => ({
      res: host.data.res,
      source: sourceOf,
      snap: snapPrice,
      ai: () => aiOf(inst), // chỉ Ichimoku dự phóng hỏi tới, và chỉ ở khung Ngày
      timing: true, // như trang backtest: mũi tên giá dừng ở vùng thời gian Ichimoku
      get drawn() { return trendlines(); }, // chỉ Ichimoku dự phóng hỏi tới
      past: inst.styles && inst.styles.past && inst.styles.past.visible ? inst.past : null, // tính lại từng mốc cũ khá nặng: chỉ khi đang hiện
      closes(symbol) {
        let entry = extra.get(symbol);
        if (!entry) {
          entry = { state: "loading" };
          extra.set(symbol, entry);
          Promise.resolve()
            .then(() => loadSymbol(symbol, host.data.res))
            .then(
              (candles) => {
                entry.state = "ok";
                entry.candles = candles;
              },
              () => {
                entry.state = "error";
              }
            )
            .then(() => {
              if (extra.get(symbol) !== entry) return; // dữ liệu chính đã đổi trong lúc tải
              for (const i of instances) {
                if (i.def.needs && i.def.needs(i.params).includes(symbol)) {
                  i.recompute();
                  i.renderRow();
                }
              }
              refresh();
            });
        }
        if (entry.state === "loading") {
          inst.status = `đang tải ${symbol}…`;
          return null;
        }
        if (entry.state === "error") {
          inst.status = `không tải được ${symbol}`;
          return null;
        }
        const byKey = new Map(entry.candles.map((c) => [dayKey(c.time), c.close]));
        return host.data.candles.map((c) => byKey.get(dayKey(c.time)) ?? null);
      },
    });

    function save() {
      try {
        localStorage.setItem(tabKey(STORAGE_KEY, tab), JSON.stringify({ version: VERSION, list: [...instances.map((i) => i.toJSON()), ...parked], groups: [...groupsOn], rest, pairs, members }));
      } catch (_) {
        /* trình duyệt chặn localStorage: chỉ mất phần ghi nhớ */
      }
    }

    /* ---------- Chú thích ở góc mỗi pane ---------- */

    const collapseBtn = document.createElement("button");
    collapseBtn.type = "button";
    collapseBtn.className = "lg-collapse";
    legendBox.appendChild(collapseBtn);
    // Chú thích chỉ báo trên khung giá mặc định thu gọn, mỗi lần mở biểu đồ đều vậy (người dùng yêu cầu 24/12/2026); bấm vẫn mở ra xem được.
    // Thu gọn thì tên ở góc các khung chỉ báo riêng (Bạch tuộc, RSI...) cũng ẩn theo (người dùng yêu cầu 25/12/2026): nút đếm cả chúng.
    let collapsed = true;
    collapseBtn.addEventListener("click", () => {
      collapsed = !collapsed;
      syncCollapse();
      positionPaneLegends(); // khung riêng theo giá chừa chỗ cho chú thích: hiện lại thì đo lại
    });

    function syncCollapse() {
      const count = instances.length; // mỗi chỉ báo một dòng, ở khung giá hoặc góc khung riêng
      collapseBtn.hidden = count === 0;
      legendBox.classList.toggle("collapsed", collapsed);
      wrap.classList.toggle("lg-collapsed", collapsed);
      collapseBtn.innerHTML = collapsed ? `${ICONS.down}<span>${count} chỉ báo</span>` : ICONS.up;
      collapseBtn.title = collapsed ? "Hiện chú thích chỉ báo" : "Thu gọn chú thích chỉ báo";
      collapseBtn.setAttribute("aria-expanded", String(!collapsed));
    }

    function mountRow(inst) {
      inst.paneBox = document.createElement("div");
      inst.paneBox.className = "lg-pane";
      wrap.appendChild(inst.paneBox);
      placeRow(inst);
      inst.renderRow();
    }

    /* Dòng chú thích ở góc pane riêng của chỉ báo, hoặc góc dải của nó khi chồng lên nến.
     * Chỉ báo vẽ theo giá nằm trên nến thì ở chú thích của pane giá. Đang tắt hẳn (không còn pane) hoặc đang ẩn mà chồng lên nến (không còn dải) thì đưa lên chú thích
     * của pane giá, để vẫn bấm bật lại được ngay trên biểu đồ. */
    function placeRow(inst) {
      if (inst.attached && (inst.place === "own" || (inst.banded && !inst.hidden))) {
        inst.paneBox.hidden = false;
        inst.paneBox.appendChild(inst.row);
      } else {
        inst.paneBox.hidden = true;
        legendBox.insertBefore(inst.row, collapseBtn);
      }
    }

    // pane.getHeight() đọc từ mô hình; chart.paneSize() lỗi ngay sau addPane (pane chưa dựng xong).
    const paneHeights = () => chart.panes().map((p) => p.getHeight());
    const paneTop = (heights, idx) => heights.slice(0, idx).reduce((sum, h) => sum + h + PANE_SEPARATOR, 0);

    /* Đặt chú thích của chỉ báo pane riêng vào góc trên bên trái pane đó; hai chỉ báo chung một pane thì đứng cạnh nhau. */
    function positionPaneLegends() {
      const heights = paneHeights();
      const taken = new Map(); // pane → bề ngang các chú thích đã đặt
      for (const inst of instances) {
        if (!inst.paneBox || inst.paneBox.hidden) continue;
        const idx = inst.paneIndex();
        if (idx < 0) continue;
        const top = paneTop(heights, idx) + (inst.band ? inst.band.top * heights[0] : 0);
        inst.paneBox.style.top = `${top + 4}px`;
        if (inst.slot) {
          const left = taken.get(idx) || 0;
          inst.paneBox.style.left = left ? `${12 + left}px` : "";
          // Đang rê vào thì dòng này dài ra tạm thời: tính theo tên thôi, để dòng bên cạnh không nhảy đi.
          const wide = inst.row.matches(":hover, :focus-within") ? inst.row.firstElementChild.offsetWidth + 20 : inst.row.offsetWidth;
          taken.set(idx, left + wide + 4);
        }
        inst.fitLegend(heights[idx]);
      }
      placeAutoButtons(heights);
      placeCards(heights);
    }

    /* ---------- Nút A ở đáy trục giá của mỗi khung chỉ báo riêng ----------
     * Nằm trong trục giá, mờ tới khi rê chuột vào, để không đè lên đường chỉ báo (người dùng yêu cầu 25/12/2026; trước đó nằm trong khung,
     * sát mép trái trục).
     * Như nút A của TradingView (người dùng yêu cầu 24/12/2026): sáng là thang của khung đó tự vừa với đường đang thấy, khung đứng yên
     * khi kéo biểu đồ; tắt là thang giữ nguyên, kéo lên xuống hay kéo trục để co giãn tay. Kéo trục của khung cũng tắt A (thư viện tự
     * tắt autoScale), nhấp đúp trục thì bật lại. Không nhớ qua lần tải trang: dựng lại khung là về A sáng. */
    const autoButtons = new Map(); // chỉ báo giữ khung → nút A
    const scaleOf = (inst) => {
      const series = [inst.ref, ...inst.handles.values()].find((h) => h && typeof h.priceScale === "function");
      return series ? series.priceScale() : null;
    };

    /* Bề rộng trục giá. Trục đang tắt (⚙ Hiển thị), hoặc vừa bật lại mà chưa vẽ khung hình nào, thì thư viện báo lỗi: coi như 0,
     * chart-cell.js đặt lại chú thích ở khung hình sau. */
    function axisWidth() {
      try { return chart.priceScale("right").width(); } catch (_) { return 0; }
    }

    /* Ô nhỏ của chỉ báo có def.card: góc trên bên phải pane của nó, sát trục giá; nhiều ô cùng pane thì xếp chồng xuống. */
    function placeCards(heights = paneHeights()) {
      const axis = axisWidth();
      const taken = new Map(); // pane → chiều cao các ô đã đặt
      for (const inst of instances) {
        if (!inst.def.card) continue;
        const plot = inst.def.cardPlot && inst.def.plots.find((x) => x.key === inst.def.cardPlot); // plot giữ việc ẩn hiện ô
        const info = inst.attached && !inst.hidden && (!plot || inst.isShown(plot)) ? inst.cardInfo : null;
        if (!inst.card) {
          inst.card = document.createElement("div");
          inst.card.className = "ind-card";
          inst.card.dataset.uid = inst.uid;
          inst.card.setAttribute("role", "note");
          inst.card.setAttribute("aria-label", inst.def.name);
          wrap.appendChild(inst.card);
        }
        const idx = info ? inst.paneIndex() : -1;
        inst.card.hidden = idx < 0;
        if (idx < 0) continue;
        const html = cardHtml(info, inst.folded, !!(root.ASSISTANT && root.ASSISTANT.enabled));
        if (html !== inst.cardShown) {
          inst.card.innerHTML = html;
          inst.cardShown = html;
        }
        inst.card.style.top = `${paneTop(heights, idx) + 6 + (taken.get(idx) || 0)}px`;
        inst.card.style.right = `${axis + 8}px`;
        taken.set(idx, (taken.get(idx) || 0) + inst.card.offsetHeight + 6);
      }
    }

    function placeAutoButtons(heights = paneHeights()) {
      const owners = instances.filter((i) => i.place === "own" && i.attached && !host.mateOf(i, true));
      for (const [inst, button] of autoButtons) {
        if (owners.includes(inst)) continue;
        button.remove();
        autoButtons.delete(inst);
      }
      const axis = axisWidth();
      for (const inst of owners) {
        const idx = inst.paneIndex();
        const scale = scaleOf(inst);
        let button = autoButtons.get(inst);
        if (!button) {
          button = document.createElement("button");
          button.type = "button";
          button.className = "pane-auto";
          button.textContent = "A";
          button.addEventListener("click", () => {
            const now = scaleOf(inst);
            if (!now) return;
            now.applyOptions({ autoScale: !now.options().autoScale });
            placeAutoButtons();
          });
          wrap.appendChild(button);
          autoButtons.set(inst, button);
        }
        button.hidden = idx < 1 || !scale || !heights[idx];
        if (button.hidden) continue;
        const on = scale.options().autoScale;
        button.classList.toggle("active", on);
        button.setAttribute("aria-pressed", String(on));
        button.title = on
          ? "Tự vừa: khung chỉ báo này đứng yên khi kéo biểu đồ. Bấm để kéo lên xuống, co giãn tay"
          : "Đang kéo tay: bấm để khung chỉ báo này tự vừa và đứng yên";
        button.setAttribute("aria-label", `Tự vừa khung ${inst.label()}`);
        button.style.top = `${paneTop(heights, idx) + heights[idx] - AUTO_SIZE - 4}px`;
        // Sát mép phải trục giá: số trên trục căn trái nên nhãn ngắn (0, −100) không bị nút đè.
        button.style.right = `${Math.max(2, Math.min(4, (axis - AUTO_SIZE) / 2))}px`;
      }
    }
    // Kéo hay nhấp đúp trục của một khung làm thư viện đổi autoScale: đọc lại sau khi thả chuột.
    ["pointerup", "dblclick"].forEach((ev) => wrap.addEventListener(ev, () => setTimeout(() => placeAutoButtons(), 0)));

    /* ---------- Ô giải thích khi rê chuột vào một đường ---------- */

    const tipBox = document.createElement("div");
    tipBox.className = "line-tip";
    const tipDot = document.createElement("div"); // chấm đánh dấu đúng chỗ trên đường, vì nhiều đường nằm sát nhau
    tipDot.className = "line-dot";
    tipBox.hidden = tipDot.hidden = true;
    wrap.append(tipDot, tipBox);
    let pointer = null; // vị trí con trỏ gần nhất; null = ngoài biểu đồ

    /* Đường gần con trỏ nhất trong vòng HIT px: { inst, trace, i, x, y, twins }; null = không có.
     * twins: các đường khác nằm đè lên nó ở nến đó (Tenkan và Kijun hay trùng nhau khi giá đi ngang). */
    function lineUnder({ point, paneIndex }) {
      const ts = chart.timeScale();
      const bar = ts.coordinateToLogical(point.x);
      if (bar === null || !host.data.candles.length) return null;
      const span = Math.ceil(HIT / ts.options().barSpacing) + 1;
      const found = [];
      for (const inst of instances) {
        if (inst.hidden || !inst.attached || inst.paneIndex() !== paneIndex) continue;
        for (const trace of inst.traces()) {
          const spot = (path) => (k) => {
            const price = path(k);
            const y = price === null ? null : trace.series.priceToCoordinate(price);
            return y === null ? null : { x: ts.logicalToCoordinate(k), y };
          };
          if (trace.fill) {
            // Trong ruột vùng giá: tính là xa nhất trong tầm, để đường nào chạy ngang qua vùng vẫn được ưu tiên.
            const edges = trace.paths.map((path) => spot(path)(bar));
            if (edges.every(Boolean)) {
              const [a, b] = edges;
              if (point.y > Math.min(a.y, b.y) && point.y < Math.max(a.y, b.y)) {
                found.push({ inst, trace, i: bar, distance: HIT, ...(Math.abs(a.y - point.y) < Math.abs(b.y - point.y) ? a : b) });
              }
            }
          }
          for (const path of trace.paths) {
            const distance = distanceToLine(point, bar, span, spot(path));
            if (distance > HIT) continue;
            // Lấy đúng nến dưới con trỏ để số khớp với chú thích ở góc; con trỏ vừa quá đầu mút thì lấy nến cuối của đường.
            let i = bar;
            for (let k = 1; path(i) === null; k++) i = path(bar - k) !== null ? bar - k : bar + k;
            found.push({ inst, trace, i, distance, ...spot(path)(i) });
          }
        }
      }
      if (!found.length) return null;
      const best = found.reduce((a, b) => (b.distance < a.distance ? b : a));
      const twins = new Set(found.filter((f) => f.trace !== best.trace && f.i === best.i && Math.abs(f.y - best.y) < 1.5).map((f) => f.trace.name));
      twins.delete(best.trace.name);
      return { ...best, twins: [...twins] };
    }

    let lit = null; // primitive đang hiện nhãn vì con trỏ ở trên hình của nó
    function light(prim, shape) {
      if (lit && lit !== prim) lit.setHover(null);
      lit = prim || null;
      if (lit) lit.setHover(shape);
    }

    function showTip() {
      const hit = pointer && !wrap.closest(".drawing") && lineUnder(pointer); // đang cầm công cụ vẽ: đừng che chỗ vẽ
      light(hit && hit.trace.prim, hit && hit.trace.shape);
      tipBox.hidden = tipDot.hidden = !hit;
      if (!hit) return;
      const { inst, trace, i, x, y, twins } = hit;
      const { axis, candles, res } = host.data;
      const value = trace.value(i);
      const ahead = i - (candles.length - 1);
      // Hình vẽ (dự phóng, vùng giá) là số ước lượng: giá cổ phiếu tính bằng đồng thì bỏ số lẻ, như nhãn cuối đường.
      const say = (v) => (trace.rough && v >= 10000 ? fmt.num(v, 0) : inst.formatValue(v));
      const [from, to] = typeof value === "number" ? [say(value), say(value)] : [say(value.from), say(value.to)];
      const text = from === to ? from : `${from}–${to}`;
      const owner = inst.def.short || inst.def.name;
      const where = [[inst.label(), owner].includes(trace.name) ? "" : owner, barLabel(axis.at(i), res), ahead > 0 ? `${ahead} nến nữa` : ""];
      tipBox.innerHTML =
        `<div class="tip-title"><span class="line-key" style="background:${ink(trace.color)}"></span>${esc(trace.name)} <b>${esc(text)}</b></div>` +
        `<div class="muted">${esc(where.filter(Boolean).join(" · "))}</div>` +
        `<div>${esc(trace.note(ahead))}</div>` +
        (twins.length ? `<div class="muted">Đang trùng với: ${esc(twins.join(", "))}</div>` : "");

      const top = paneTop(paneHeights(), pointer.paneIndex);
      tipDot.style.left = `${x}px`;
      tipDot.style.top = `${top + y}px`;
      tipDot.style.background = ink(trace.color);
      // Đặt lệch xuống bên phải con trỏ; sát mép phải hoặc mép dưới thì lật sang phía kia.
      const place = (at, size, room) => Math.max(0, at + 14 + size > room ? at - 14 - size : at + 14);
      tipBox.style.left = `${place(pointer.point.x, tipBox.offsetWidth, wrap.clientWidth)}px`;
      tipBox.style.top = `${place(top + pointer.point.y, tipBox.offsetHeight, wrap.clientHeight)}px`;
    }

    chart.subscribeCrosshairMove((param) => {
      pointer = param.point && param.paneIndex !== undefined ? { point: param.point, paneIndex: param.paneIndex } : null;
      showTip();
    });

    /* Nến và mọi pane riêng nằm chung một khung cao cố định (chiều cao do CSS lo), ở cả trang thường, toàn màn hình và màn hình
     * chia ô: pane giá nhường chỗ cho các pane riêng, các pane riêng chia nhau tối đa PANES_SHARE khung. Trước 22/12/2026, ở trang
     * thường mỗi pane riêng làm khung cao thêm, phải cuộn trang mới thấy hết; người dùng muốn thấy cả trong một khung hình.
     * Chỉ chạy khi danh sách pane đổi, nên kích thước người dùng kéo tay giữa các pane được giữ. */
    const PANES_SHARE = 0.5;
    let paneLayout = null;
    function layoutPanes() {
      layoutBands();
      const own = instances.filter((i) => i.place === "own" && i.attached && !host.mateOf(i, true)); // chung khung thì chỉ tính một lần
      const key = [host.full, ...own.map((i) => i.uid)].join(",");
      if (key === paneLayout) return;
      paneLayout = key;
      let heights = own.map((i) => i.def.paneHeight || (i.ownScale ? 120 : 260)); // đường theo giá cần khung cao mới tách được nhau
      const sum = heights.reduce((a, b) => a + b, 0);
      const room = Math.max(100, (wrap.clientHeight || 560) - 30); // trừ trục thời gian
      const shrink = Math.min(1, (room * PANES_SHARE) / (sum || 1));
      heights = heights.map((h) => h * shrink);
      const price = room - sum * shrink;
      // Chiều cao pane theo tỉ lệ (stretch factor).
      const panes = chart.panes();
      if (panes[0]) panes[0].setStretchFactor(price);
      own.forEach((inst, k) => {
        const idx = inst.paneIndex();
        if (idx > 0 && panes[idx]) panes[idx].setStretchFactor(heights[k]);
      });
      requestAnimationFrame(positionPaneLegends);
    }

    /* Chỉ báo khác đang giữ khung riêng mà `inst` vào chung (cùng slot); before: chỉ tìm trong những cái đứng trước nó. */
    host.mateOf = (inst, before = false) =>
      (inst.slot && (before ? instances.slice(0, instances.indexOf(inst)) : instances).find((i) => i !== inst && i.slot === inst.slot && i.place === "own" && i.attached)) || null;

    /* Xếp các chỉ báo chồng lên nến thành từng dải ở đáy khung nến; chỉ báo ghim (Khối lượng) nằm dưới cùng. */
    function layoutBands() {
      const over = instances.filter((i) => i.banded && i.attached && !i.hidden);
      over.sort((a, b) => !!a.def.pinBottom - !!b.def.pinBottom);
      overlayBands(over.length).forEach((band, k) => over[k].setBand(band));
    }

    /* Dựng lại các chỉ báo trong `list` sau khi `change` đổi chỗ đặt của chúng. */
    function rebuild(list, change) {
      const live = list.filter((i) => i.attached);
      for (const i of live) i.detach();
      change();
      for (const i of live) {
        i.attach();
        i.recompute();
      }
      repinBottom();
      for (const i of list) {
        placeRow(i);
        i.renderRow();
      }
    }

    function setPlace(inst, place) {
      if (inst.place === place) return;
      rebuild([inst], () => { inst.places[inst.mode] = place; });
    }

    function refresh() {
      syncQuiet();
      layoutPanes();
      positionPaneLegends();
      syncCollapse();
      showTip(); // con trỏ đứng yên mà nến cuối chạy thì số trong ô giải thích cũng phải đổi
      if (onChange) onChange();
    }

    if (typeof ResizeObserver !== "undefined") new ResizeObserver(() => positionPaneLegends()).observe(wrap);

    // Nút "Hỏi AI" của ô nhỏ: assistant.js mở khung trợ lý và phân tích mã đang xem (ngữ cảnh có dòng của ô).
    wrap.addEventListener("click", (e) => {
      if (e.target.closest(".ind-card [data-act='ask']")) document.dispatchEvent(new CustomEvent("assistant-ask"));
    });

    wrap.addEventListener("click", (e) => {
      const fold = e.target.closest(".ind-card [data-act='fold']");
      const inst = fold && byUid(fold.closest(".ind-card").dataset.uid);
      if (!inst) return;
      inst.folded = !inst.folded;
      save();
      placeCards();
    });

    wrap.addEventListener("click", (e) => {
      const target = e.target.closest(".lg-ind [data-act]");
      if (!target) return;
      const inst = byUid(target.closest(".lg-ind").dataset.uid);
      if (!inst) return;
      const act = target.dataset.act;
      if (act === "toggle") {
        toggleHidden(inst);
      } else if (act === "place") {
        setPlace(inst, inst.place === "own" ? "over" : "own");
        save();
        refresh();
      } else if (act === "settings") {
        openSettings(inst);
      } else if (act === "remove" && !inst.def.builtin) {
        removeInstance(inst);
      }
    });

    /* ---------- Thêm / xóa chỉ báo ---------- */

    /* Thêm cùng một chỉ báo lần nữa → đổi màu đường chính để dễ phân biệt. */
    function pickColors(def) {
      const plot = def.plots.find((p) => typeOf(p) === "line");
      if (!plot) return {};
      const used = new Set(instances.filter((i) => i.def === def).map((i) => i.mainColor()));
      if (!used.has(plot.color)) return {};
      const free = PALETTE.find((c) => !used.has(c));
      return free ? { [plot.key]: free } : {};
    }

    function addInstance(spec, silent) {
      const def = Indicators.get(spec.type);
      if (!def) {
        console.warn(`Bỏ qua chỉ báo chưa đăng ký: ${spec.type}`);
        return null;
      }
      const inst = new Instance(host, { ...spec, colors: spec.colors || (spec.item ? undefined : pickColors(def)) });
      inst.quiet = inst.priceOnly && !ichimokuOn(); // đặt trước khi tính lần đầu, khỏi tính hai lần
      if (inst.quiet && !inst.project) inst.hidden = true; // không vẽ gì: xem syncQuiet
      instances.push(inst);
      if (!(inst.hidden && def.collapseHidden)) {
        inst.attach();
        inst.recompute();
      }
      mountRow(inst);
      if (inst.place === "own" && !def.pinBottom) repinBottom();
      if (!silent) {
        save();
        refresh();
      }
      return inst;
    }

    /* Pane ghim dưới cùng (Khối lượng): pane mới luôn được thêm ở cuối, nên dựng lại pane ghim
     * ở cuối để nó vẫn nằm dưới cùng. Dựng lại thay vì pane.moveTo() vì ngay sau addPane thư viện
     * chưa có phần hiển thị của pane mới và moveTo báo sai chỉ số. */
    function repinBottom() {
      for (const inst of instances) {
        if (!inst.def.pinBottom || inst.place !== "own" || !inst.attached || inst.paneIndex() === chart.panes().length - 1) continue;
        inst.detach();
        inst.attach();
        inst.recompute();
      }
    }

    /* Chỉ báo chỉ còn giữ cài đặt của lần dự phóng trước: không đường nào được vẽ. */
    const idle = (inst) => inst.priceOnly && !inst.project && (inst.hidden || inst.quiet);

    function toggleHidden(inst) {
      if (inst.hidden && idle(inst)) wake(inst); // người dùng bấm Hiện: hiện các đường Ichimoku, không hiện dự phóng
      inst.setHidden(!inst.hidden);
      placeRow(inst);
      inst.renderRow();
      save();
      refresh();
    }

    /* Cho chỉ báo đang chạy nền vẽ đủ các đường của nó. Tài khoản bị tắt hiển thị chỉ báo này thì vẫn chạy nền. */
    function wake(inst) {
      if (Groups.offDef(inst.type)) return;
      inst.priceOnly = false;
      inst.quiet = false;
    }

    /* Chỉ báo loại này trong ô, ưu tiên bản đang dự phóng, rồi bản đang hiện. */
    const firstOf = (type) => {
      const all = instances.filter((i) => i.type === type);
      return all.find((i) => !i.hidden && i.project) || all.find((i) => !i.hidden) || all[0];
    };

    /* Nút Dự phóng, nơi duy nhất bật tắt dự phóng của chỉ báo `type`. params: bật với các tham số này; chưa có chỉ báo thì thêm, chạy nền
     * (chỉ đường giá). null: tắt; các đường Ichimoku mà nhóm hay người dùng đang bật vẫn ở lại, đang chạy nền thì ẩn, giữ cài đặt. */
    function turn(type, params) {
      const inst = firstOf(type);
      if (!params) {
        if (!inst || !inst.project) return;
        inst.project = false;
        if (inst.quiet && !inst.hidden) return toggleHidden(inst);
        inst.applyStyles();
        inst.recompute();
        inst.renderRow();
        save();
        refresh();
      } else if (Groups.offForecast()) {
        return; // admin đã tắt dự phóng của tài khoản này
      } else if (!inst) {
        addInstance({ type, params, priceOnly: true, project: true }); // không có nhóm Ichimoku thì chạy nền
      } else {
        // Của nhóm, hoặc người dùng đang ẩn: dự phóng không tự làm các đường Ichimoku hiện ra hay ở lại sau khi tắt nhóm.
        if (inst.hidden || (inst.item && inst.lent !== "shown")) inst.priceOnly = !!inst.def.priceOnly;
        release(inst); // người dùng tự bật: tắt nhóm thì dự phóng vẫn ở lại
        inst.project = true;
        inst.quiet = inst.priceOnly && !ichimokuOn();
        inst.applyStyles();
        inst.update({ ...inst.params, ...params }, inst.styles);
        if (inst.hidden) return toggleHidden(inst);
        inst.renderRow();
        save();
        refresh();
      }
    }

    /* Ẩn / hiện riêng một đường (hoặc mảng các đường) của chỉ báo loại này. */
    function show(type, plot, visible) {
      const inst = firstOf(type);
      if (inst) editItem(inst, { styles: Object.fromEntries([plot].flat().map((key) => [key, { visible }])) });
    }

    function drop(inst) {
      inst.detach();
      inst.row.remove();
      inst.paneBox.remove();
      if (inst.card) inst.card.remove();
      if (autoButtons.has(inst)) autoButtons.get(inst).remove();
      autoButtons.delete(inst);
      instances.splice(instances.indexOf(inst), 1);
    }

    function removeInstance(inst) {
      drop(inst);
      if (inst.item && !inst.lent) rest[inst.item] = inst.toJSON();
      // Xóa tay tới chỉ báo cuối cùng của nhóm thì nhóm đó thành tắt. Ichimoku không tính: nó có nút riêng (Dự phóng).
      for (const id of [...groupsOn]) if (!(Groups.groupOf(id)?.items || []).some((key) => key !== "ichimoku" && itemOf(key))) groupsOn.delete(id);
      const forecast = instances.find((i) => i.item === "ichimoku");
      if (forecast && !Groups.itemsOf([...groupsOn]).includes("ichimoku")) release(forecast);
      save();
      refresh();
    }

    /* ---------- Khối lượng và các nhóm chỉ báo ----------
     * Bật nhóm: mục nào chưa có thì thêm, người dùng đã tự thêm rồi thì dùng luôn, đang ẩn thì hiện lên. Tắt nhóm: biểu đồ về như trước
     * khi bật, trừ mục mà nhóm khác đang bật vẫn cần. inst.item: mục mà chỉ báo này đang giữ chỗ; inst.lent: chỉ báo vốn là của người
     * dùng, lúc mượn đang hiện ("shown") hay ẩn ("hidden"), nên tắt nhóm thì trả về như vậy chứ không gỡ.
     * Mục gỡ ra được cất ở `rest`, lần sau bật lại còn nguyên cài đặt. */

    const groupsOn = new Set();
    let rest = {};
    let parked = []; // chỉ báo trong bản lưu mà tài khoản đang bị tắt hiển thị, xem addSaved
    let pairs = [];
    let members = Groups.members(); // danh sách nhóm mà biểu đồ này đã theo, xem syncMembers

    const itemOf = (key) => instances.find((i) => i.item === key) || instances.find((i) => !i.item && Groups.fits(key, i.type, i.params));
    const specOf = (key) => ({ type: Groups.item(key).def, ...rest[key], item: key, lent: null, hidden: false, project: false, priceOnly: false });

    function setHidden(inst, hidden) {
      inst.setHidden(hidden);
      placeRow(inst);
      inst.renderRow();
    }

    function borrow(inst, key) {
      if (!inst.item) inst.item = key;
      else if (!inst.lent) return; // của chính nhóm
      inst.lent = inst.hidden ? "hidden" : inst.lent || "shown";
    }

    /* Trả chỉ báo lại cho người dùng: nhóm không quản lý nó nữa. Mục có khung, màu riêng của nhóm thì vẫn là của nhóm. */
    function release(inst) {
      if (!inst.lent && inst.item !== "ichimoku") return;
      inst.item = null;
      inst.lent = null;
    }

    function bring(key) {
      const inst = itemOf(key);
      if (!inst) {
        addInstance(specOf(key), true);
        delete rest[key];
        return;
      }
      borrow(inst, key);
      if (inst.hidden) setHidden(inst, false);
    }

    function putAway(key) {
      const inst = instances.find((i) => i.item === key);
      if (!inst) return;
      if (inst.lent) {
        const hide = inst.lent === "hidden";
        release(inst);
        if (hide && !inst.hidden) setHidden(inst, true);
      } else {
        rest[key] = inst.toJSON();
        drop(inst);
      }
    }

    /* Đổi gì đó mà giữ nguyên đoạn đang xem: thêm bớt phần vẽ ở tương lai thì thư viện tự dời biểu đồ. Riêng khi đang xem tới nến cuối
     * mà phần dự phóng vừa dài ra thì dời vừa đủ để thấy hết nó. */
    function holdView(change) {
      const view = chart.timeScale().getVisibleLogicalRange();
      const before = futureBars();
      change();
      if (!view) return;
      const last = host.data.candles.length - 1;
      const ahead = futureBars();
      const shift = ahead > before && view.to >= last ? Math.max(0, last + ahead + 5 - view.to) : 0;
      chart.timeScale().setVisibleLogicalRange({ from: view.from + shift, to: view.to + shift });
    }

    /* Có nhóm nào đang bật chứa Ichimoku dự phóng không: có thì dự phóng hiện đủ đường, không thì dự phóng của người dùng chạy nền. */
    const ichimokuOn = () => Groups.itemsOf([...groupsOn]).includes("ichimoku");

    /* Đặt lại chế độ chạy nền của từng chỉ báo theo các nhóm đang bật; đổi thì vẽ lại. Chạy nền mà dự phóng đã tắt thì không còn gì
     * để vẽ: ẩn hẳn, bật lại nhóm hay nút Dự phóng thì hiện. */
    function syncQuiet() {
      const on = ichimokuOn();
      for (const inst of instances) {
        const quiet = inst.priceOnly && !on;
        if (quiet === inst.quiet) continue;
        inst.quiet = quiet;
        if (quiet && !inst.project && !inst.hidden) {
          setHidden(inst, true);
          continue;
        }
        inst.applyStyles();
        inst.recompute();
        placeRow(inst);
        inst.renderRow();
      }
    }

    const isGroupOn = (id) => {
      if (id !== "volume") return groupsOn.has(id);
      const volume = itemOf("volume"); // ô đang cất thì chưa có chỉ báo nào
      return !!volume && !volume.hidden;
    };

    function toggleGroup(id) {
      if (id === "volume") return toggleHidden(itemOf("volume")); // chỉ báo mặc định, chỉ ẩn được
      const on = !groupsOn.has(id);
      if (on) groupsOn.add(id);
      else groupsOn.delete(id);
      const needed = Groups.itemsOf([...groupsOn]);
      holdView(() => {
        for (const key of Groups.groupOf(id).items) {
          if (on) bring(key);
          else if (!needed.includes(key)) putAway(key);
        }
        syncQuiet(); // trong holdView: hiện, ẩn mây dự phóng làm phần tương lai dài, ngắn đi
        repinBottom();
      });
      save();
      refresh();
    }

    /* Danh sách nhóm vừa đổi (bảng ⚙ của biểu đồ nào cũng được, hoặc cửa sổ khác), hay biểu đồ vừa mở mà lần trước theo danh sách khác:
     * nhóm đang bật thì thêm mục mới vào, gỡ mục đã bỏ (trừ mục mà nhóm khác đang bật vẫn cần); nhóm tự tạo vừa bị xóa thì tắt, gỡ mọi
     * mục của nó. Chỉ so với lần trước, nên mục người dùng tự gỡ khỏi biểu đồ không bị thêm lại. quiet: đang mở biểu đồ, việc lưu và
     * vẽ lại để addSaved làm. */
    function syncMembers(quiet) {
      if (!tab) return; // ô đang cất
      const [before, now] = [members, Groups.members()];
      members = now;
      const lost = [...groupsOn].filter((id) => !now[id]);
      for (const id of lost) groupsOn.delete(id);
      const on = [...groupsOn];
      const added = [...new Set(on.flatMap((id) => now[id].filter((key) => !(before[id] || []).includes(key))))];
      const needed = Groups.itemsOf(on);
      const gone = [...new Set([...on, ...lost].flatMap((id) => before[id] || []))].filter((key) => !needed.includes(key));
      if (added.length || gone.length) {
        holdView(() => {
          for (const key of gone) putAway(key);
          for (const key of added) bring(key);
          syncQuiet();
          repinBottom();
        });
      }
      if (quiet || JSON.stringify(before) === JSON.stringify(now)) return;
      save();
      refresh();
    }

    /* Đổi cài đặt một mục: change = { params, styles: { đường: {...} }, tone }, chỉ ghi phần đổi. Mục chưa có trên biểu đồ thì sửa bản đã cất. */
    function editItem(target, { params, styles, tone }) {
      const inst = typeof target === "string" ? peek(target) : target;
      if (typeof target === "string" && target !== "volume") borrow(inst, target); // đổi chu kỳ MA 200 thành 150 thì nó vẫn là mục đó
      if (tone && inst.tone) inst.tone = readTone(inst.look.tone, { ...inst.tone, ...tone });
      const merged = Object.fromEntries(Object.entries(inst.styles).map(([key, st]) => [key, { ...st, ...(styles && styles[key]) }]));
      holdView(() => inst.update({ ...inst.params, ...params }, merged));
      if (instances.includes(inst)) inst.renderRow();
      else rest[inst.item] = inst.toJSON();
      save();
      refresh();
    }

    /* Mục đang có trên biểu đồ, hoặc dựng tạm từ bản đã cất chỉ để đọc và sửa cài đặt. */
    const peek = (key) => itemOf(key) || new Instance(host, specOf(key));

    /* Hệ số tương quan của mã đang xem với `symbol`: { now, before: hệ số một chu kỳ trước, status: đang tải / không tải được }. */
    function relate(symbol, period) {
      const probe = {}; // chỗ context ghi câu "đang tải"
      const size = 2 * period + 6; // dư vài nến: nến vừa mở thì mã kia có thể chưa có, khi đó lấy nến gần nhất có đủ hai mã
      const closes = host.context(probe).closes(symbol);
      if (!closes || !host.data.candles.length) return { now: null, before: null, status: probe.status || "" };
      const { r } = Indicators.get("correlation").compute(host.data.candles.slice(-size), { symbol, period }, { closes: () => closes.slice(-size) });
      const end = r.findLastIndex((v) => v !== null);
      return { now: r[end] ?? null, before: r[end - period] ?? null, status: "" };
    }

    const groups = {
      isOn: isGroupOn,
      toggle: toggleGroup,
      /* Cài đặt của một mục, dù đang có trên biểu đồ hay không. */
      look(key) {
        const { def, params, styles, tone, project } = peek(key);
        return { def, params, styles, tone, project };
      },
      edit: editItem,
      reset(key) {
        const inst = peek(key);
        if (inst.tone) inst.tone = readTone(inst.look.tone);
        editItem(itemOf(key) || key, { params: { ...inst.defaultParams(), ...Groups.item(key).params }, styles: inst.defaultStyles() });
      },
      sync: () => syncMembers(),
      get pairs() { return pairs; },
      setPairs(next) {
        pairs = next;
        save();
        refresh();
      },
      relate,
    };

    /* ---------- Hộp tìm chỉ báo ----------
     * Mỗi chỉ báo một dòng (MA thêm mấy lần vẫn một dòng "Moving Average"), không ghi nhóm; nút Thêm, Tắt bên phải tên, theo yêu cầu
     * người dùng 24/12/2026. Thêm: một bản mới, cài đặt mặc định. Tắt: gỡ mọi bản của chỉ báo đó trên biểu đồ này, kể cả bản do nhóm
     * bật (removeInstance tự tắt nhóm khi nhóm không còn gì). Chỉ báo mặc định (Khối lượng) chỉ ẩn, hiện. Chỉnh chỉ báo trong nhóm: ⚙ của nhóm.
     * Câu giải thích không hiện trong hộp (người dùng yêu cầu 01/01/2027), chỉ để ở title của dòng; các dòng nền xen kẽ (style.css). */

    const placeName = `ip-place-${++placeSeq}`;
    const settingsPlace = `is-place-${placeSeq}`;
    const picker = document.createElement("dialog");
    picker.className = "ind-picker";
    picker.setAttribute("aria-label", "Chỉ báo");
    picker.innerHTML =
      `<div class="ip-head"><h3>Chỉ báo</h3>` +
      `<button type="button" class="icon-btn" data-act="close" aria-label="Đóng">${ICONS.close}</button></div>` +
      `<div class="ip-search-wrap"><input type="search" class="ip-search" autocomplete="off" spellcheck="false" ` +
      `placeholder="Tìm: ichimoku, trung bình, rsi, fibo…" aria-label="Tìm chỉ báo"></div>` +
      `<div class="ip-place"><span class="muted">Khi thêm:</span>${placeChoice(placeName, [["", "Theo mặc định"], ...Object.entries(PLACE_NAMES)], "")}</div>` +
      `<ul class="ip-list" aria-label="Danh sách chỉ báo"></ul>` +
      `<p class="ip-empty muted" hidden>Không có chỉ báo nào khớp.</p>`;
    document.body.appendChild(picker);
    const search = picker.querySelector(".ip-search");
    const list = picker.querySelector(".ip-list");
    let matches = [];
    let active = 0;

    function renderPicker() {
      const words = fold(search.value).split(/\s+/).filter(Boolean);
      matches = Indicators.list().filter((d) => !Groups.offDef(d.id)).filter((d) => {
        const hay = fold([d.name, d.short, d.id, d.desc, d.keywords].join(" "));
        return words.every((w) => hay.includes(w));
      });
      active = Math.min(active, Math.max(0, matches.length - 1));
      list.innerHTML = matches
        .map((d, k) => {
          const { shown, hidden, canAdd, canOff } = pickerState(d, instances.filter((i) => i.def === d && !i.quiet && !idle(i))); // dự phóng chạy nền: tắt ở nút Dự phóng
          const status = [shown && `Đang bật ${shown}`, hidden && `${shown ? "ẩn" : "Đang ẩn"} ${hidden}`].filter(Boolean).join(" · ");
          const name = esc(d.name);
          return (
            `<li class="ip-item${k === active ? " active" : ""}" data-id="${esc(d.id)}" title="${esc(d.desc ? d.desc[0].toUpperCase() + d.desc.slice(1) : "")}">` +
            `<span class="ip-main"><span class="ip-name">${name}</span>` +
            `<span class="ip-tag" title="Chỗ đặt mặc định ở trang thường">${homesOf(d, null).page === "own" ? "Pane riêng" : "Pane nến"}</span>` +
            (d.builtin ? `<span class="ip-tag">Mặc định</span>` : "") +
            (status ? `<span class="ip-count">${status}</span>` : "") +
            `<span class="ip-acts">` +
            `<button type="button" data-do="add" aria-label="Thêm ${name}"${canAdd ? "" : " disabled"} ` +
            `title="${d.builtin ? "Hiện lại trên biểu đồ này" : "Thêm một bản, cài đặt mặc định"}">Thêm</button>` +
            `<button type="button" data-do="off" aria-label="Tắt ${name}"${canOff ? "" : " disabled"} ` +
            `title="${d.builtin ? "Ẩn đi (chỉ báo mặc định, không gỡ được)" : "Gỡ mọi bản trên biểu đồ này, kể cả bản do nhóm bật"}">Tắt</button>` +
            `</span></span></li>`
          );
        })
        .join("");
      picker.querySelector(".ip-empty").hidden = matches.length > 0;
    }

    /* Nút Thêm / Tắt của một dòng: what = "add" | "off". focus: bấm chuột vào nút thì sau khi dựng lại trả con trỏ về nút đó. */
    function pick(def, what, focus) {
      const mine = instances.filter((i) => i.def === def && !i.quiet && !idle(i));
      const sleeper = instances.find((i) => i.def === def && !mine.includes(i));
      const { canAdd, canOff } = pickerState(def, mine);
      if (what === "add" ? !canAdd : !canOff) return;
      if (def.builtin) {
        toggleHidden(mine[0]); // chỉ báo mặc định chỉ có một: chỉ ẩn, hiện
      } else if (what === "add") {
        // Chọn hẳn một chỗ thì dùng cho cả trang thường lẫn toàn màn hình; sau đó mỗi nơi đổi riêng được.
        const place = picker.querySelector(`[name="${placeName}"]:checked`)?.value || "";
        if (sleeper) {
          // Đang chạy nền cho dự phóng: hiện luôn các đường của bản đó, khỏi vẽ hai bản chồng nhau.
          wake(sleeper);
          setHidden(sleeper, false);
          if (place) setPlace(sleeper, place);
          save();
          refresh();
        } else {
          addInstance({ type: def.id, places: place ? { page: place, full: place } : undefined });
        }
      } else {
        for (const inst of mine) removeInstance(inst);
      }
      renderPicker();
      const item = list.querySelector(`[data-id="${CSS.escape(def.id)}"]`);
      if (!item) return;
      if (what === "add") item.classList.add("added");
      if (focus) (item.querySelector(`[data-do="${what}"]:not(:disabled)`) || item.querySelector("button:not(:disabled)") || search).focus();
    }

    function openPicker() {
      search.value = "";
      active = 0;
      renderPicker();
      picker.showModal();
      search.focus();
    }
    search.addEventListener("input", () => {
      active = 0;
      renderPicker();
    });
    search.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        if (!matches.length) return;
        active = (active + (e.key === "ArrowDown" ? 1 : matches.length - 1)) % matches.length;
        renderPicker();
        const el = list.children[active];
        if (el) el.scrollIntoView({ block: "nearest" });
      } else if (e.key === "Enter" && matches[active]) {
        e.preventDefault();
        pick(matches[active], "add");
      }
    });
    list.addEventListener("click", (e) => {
      const button = e.target.closest("button[data-do]");
      if (button) pick(Indicators.get(button.closest(".ip-item").dataset.id), button.dataset.do, true);
    });
    picker.addEventListener("click", (e) => {
      if (e.target === picker || e.target.closest("[data-act=close]")) picker.close();
    });

    /* ---------- Popup cài đặt từng chỉ báo ---------- */

    const dlg = document.createElement("dialog");
    dlg.className = "ind-settings";
    document.body.appendChild(dlg);
    let editing = null; // { inst, snapshot, tab }

    function paramControl(p, value) {
      const data = `data-param="${esc(p.key)}"`;
      const id = `id="${settingsPlace}-${esc(p.key)}"`;
      let control;
      if (p.type === "select") {
        const opts = p.options
          .map((o) => (typeof o === "object" ? o : { value: o, label: o }))
          .map((o) => `<option value="${esc(o.value)}"${String(o.value) === String(value) ? " selected" : ""}>${esc(o.label)}</option>`)
          .join("");
        control = `<select ${data} ${id}>${opts}</select>`;
      } else if (p.type === "symbol") {
        control = `<input type="text" ${data} ${id} value="${esc(value)}" autocomplete="off" spellcheck="false">`;
      } else {
        const attrs = [
          p.min !== undefined ? `min="${p.min}"` : "",
          p.max !== undefined ? `max="${p.max}"` : "",
          `step="${p.type === "int" ? 1 : p.step || "any"}"`,
        ].join(" ");
        control = `<input type="number" inputmode="decimal" ${data} ${id} value="${esc(value)}" ${attrs}>`;
      }
      return control;
    }

    /* Bảng ⚙ (người dùng yêu cầu làm gọn 01/01/2027): tiêu đề, các tab, mỗi dòng bên trái là tên mục, bên phải là ô màu và ô nhập số.
     *   Thông số: tham số, màu, độ đậm. Đường trùng khóa với tham số (Tenkan, Signal...) thì chung một dòng.
     *   Chức năng: hiện, ẩn từng phần và chỗ đặt.
     * Chỉ báo có def.sections (Ichimoku Trịnh Phát) thì mỗi mục một tab thay cho tab Thông số. Mục có table: bảng số chỉ để đọc.
     * Câu giải thích, khoảng cho phép, mặc định để ở title. Tham số, phần vẽ không thuộc mục nào thì hiện ở mục đầu, để không bị giấu. */
    function sectionsOf(inst) {
      const { def, project } = inst;
      if (!def.sections) return [{ title: "Thông số", params: def.params.map((q) => q.key), plots: def.plots.map((q) => q.key) }];
      const used = new Set(def.sections.flatMap((x) => [...(x.params || []), ...(x.plots || [])]));
      const all = def.sections.map((x, k) => ({
        ...x,
        params: [...(x.params || []), ...(k ? [] : def.params.map((q) => q.key).filter((key) => !used.has(key)))],
        plots: [...(x.plots || []), ...(k ? [] : def.plots.map((q) => q.key).filter((key) => !used.has(key)))],
      }));
      if (project || !def.forecastPlots) return all;
      // Dự phóng đang tắt: bỏ các mục và phần của nó, chỉ còn cài đặt của các đường đang vẽ.
      return all.filter((x) => !x.forecast).map((x) => ({
        ...x,
        note: x.main ? (Groups.offForecast() ? "" : "Dự phóng đang tắt: chọn số phiên ở nút Dự phóng trên thanh công cụ thì có thêm phần cài đặt của nó.") : x.note,
        params: x.params.filter((key) => !def.forecastParams.includes(key)),
        plots: x.plots.filter((key) => !def.forecastPlots.includes(key)),
      }));
    }

    function sectionHtml(inst, section, params, styles) {
      const def = inst.def;
      if (section.table) {
        const { head, rows, notes = [] } = section.table();
        return (
          `<table class="is-table"><thead><tr>${head.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead>` +
          `<tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>` +
          (notes.length ? `<ul class="is-notes">${notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : "")
        );
      }
      const list = section.params.map((key) => def.params.find((q) => q.key === key)).filter(Boolean);
      const plots = section.plots.map((key) => def.plots.find((q) => q.key === key)).filter((q) => q && (q.color || styles[q.key].weight));
      const hint = (q) =>
        [q.hint, q.min !== undefined && q.max !== undefined ? `Từ ${fmt.num(q.min, 4)} tới ${fmt.num(q.max, 4)}` : "", `Mặc định ${q.default}`].filter(Boolean).join(". ");
      const inputs = list.map((q) => {
        const plot = plots.find((x) => x.key === q.key);
        return (
          `<div class="is-row" title="${esc(hint(q))}"><label for="${settingsPlace}-${esc(q.key)}">${esc(q.label)}</label>` +
          `<span class="is-ctl">${plot ? lookControls(inst, plot, styles[plot.key], params) : ""}${paramControl(q, params[q.key])}</span></div>`
        );
      });
      const looks = plots
        .filter((plot) => !list.some((q) => q.key === plot.key))
        .map((plot) => `<div class="is-row"><span>${esc(inst.plotLabel(plot, params))}</span><span class="is-ctl">${lookControls(inst, plot, styles[plot.key], params)}</span></div>`);
      return inputs.join("") + (looks.length ? `<h4 class="is-sub">Màu và độ đậm</h4>${looks.join("")}` : "");
    }

    /* Độ đậm và ô màu của một phần vẽ. */
    function lookControls(inst, plot, st, params) {
      const name = inst.plotLabel(plot, params);
      const color = (attr, value, title) =>
        `<input type="color" ${attr}="${esc(plot.key)}" value="${esc(value)}" title="${esc(title)}" aria-label="${esc(title)}">`;
      const levels = Object.entries(WEIGHTS)
        .map(([level, w]) => `<option value="${level}"${Number(level) === st.weight ? " selected" : ""}>${level} · ${w.name}</option>`)
        .join("");
      return (
        (st.weight ? `<select data-weight="${esc(plot.key)}" title="Độ đậm nhạt" aria-label="Độ đậm nhạt ${esc(name)}">${levels}</select>` : "") +
        (plot.color ? color("data-color", st.color, plot.color2 ? `${name}: ${(plot.names && plot.names[0]) || "màu chính"}` : `Màu ${name}`) : "") +
        (plot.color2 ? color("data-color2", st.color2, `${name}: ${(plot.names && plot.names[1]) || "màu thứ hai"}`) : "")
      );
    }

    /* Tab Chức năng: hiện, ẩn từng phần; chỗ đặt. Chỉ liệt kê phần có trong các tab kia (dự phóng đang tắt thì không có phần của nó). */
    function functionsHtml(inst, sections, params, styles, place) {
      const here = host.full ? "toàn màn hình" : "trang thường";
      const keys = sections.flatMap((x) => x.plots || []);
      const plots = inst.def.plots.filter((plot) => keys.includes(plot.key));
      return (
        `<h4 class="is-sub">Hiện trên biểu đồ</h4><div class="is-checks">` +
        plots
          .map((plot) => `<label class="is-check"><input type="checkbox" data-visible="${esc(plot.key)}"${styles[plot.key].visible ? " checked" : ""}> ${esc(inst.plotLabel(plot, params))}</label>`)
          .join("") +
        `</div><h4 class="is-sub">Vị trí</h4>` +
        `<div class="is-row" title="Áp dụng khi xem ở ${here}; ${host.full ? "trang thường" : "toàn màn hình"} nhớ riêng"><span>Khi xem ở ${here}</span>` +
        `${placeChoice(settingsPlace, Object.entries(PLACE_NAMES), place)}</div>`
      );
    }

    function renderSettings(params, styles, place) {
      const { inst, tab } = editing;
      const sections = sectionsOf(inst);
      const tabs = [
        ...sections.map((x) => ({ title: x.title, note: x.note, html: sectionHtml(inst, x, params, styles) })),
        { title: "Chức năng", html: functionsHtml(inst, sections, params, styles, place) },
      ];
      dlg.classList.toggle("is-wide", Boolean(inst.def.sections));
      dlg.setAttribute("aria-label", `Cài đặt ${inst.def.name}`);
      dlg.innerHTML =
        `<form method="dialog" novalidate>` +
        `<div class="is-head"><h3>${esc(inst.def.name)}</h3>` +
        `<button type="button" class="icon-btn" data-act="cancel" aria-label="Đóng">${ICONS.close}</button></div>` +
        `<div class="is-tabs" role="tablist">` +
        tabs.map((x, k) => `<button type="button" role="tab" data-tab="s${k}" aria-selected="${tab === `s${k}`}"${x.note ? ` title="${esc(x.note)}"` : ""}>${esc(x.title)}</button>`).join("") +
        `</div>` +
        tabs.map((x, k) => `<div class="is-panel" role="tabpanel" data-panel="s${k}"${tab === `s${k}` ? "" : " hidden"}>${x.html}</div>`).join("") +
        `<div class="is-foot"><button type="button" data-act="defaults">Mặc định</button>` +
        `<span class="is-status" aria-live="polite"></span>` +
        `<button type="button" data-act="cancel">Hủy</button>` +
        `<button type="button" data-act="apply">Áp dụng</button>` +
        `<button type="submit" class="primary">OK</button></div></form>`;
      validateSettings();
    }

    /* Đọc form: tham số (đánh dấu ô sai) và kiểu vẽ. */
    function readSettings() {
      const { inst } = editing;
      const params = { ...inst.params };
      let invalid = false;
      for (const el of dlg.querySelectorAll("[data-param]")) {
        const p = inst.def.params.find((x) => x.key === el.dataset.param);
        const result = Indicators.check(p, el.value);
        el.classList.toggle("invalid", !result.ok);
        el.setAttribute("aria-invalid", String(!result.ok));
        if (result.ok) params[p.key] = result.value;
        else invalid = true;
      }
      const styles = JSON.parse(JSON.stringify(inst.styles));
      dlg.querySelectorAll("[data-visible]").forEach((el) => { styles[el.dataset.visible].visible = el.checked; });
      dlg.querySelectorAll("[data-color]").forEach((el) => { styles[el.dataset.color].color = el.value; });
      dlg.querySelectorAll("[data-color2]").forEach((el) => { styles[el.dataset.color2].color2 = el.value; });
      dlg.querySelectorAll("[data-weight]").forEach((el) => { styles[el.dataset.weight].weight = Number(el.value); });
      return { params, styles, place: dlg.querySelector(`[name="${settingsPlace}"]:checked`).value, invalid };
    }

    function validateSettings() {
      const { inst } = editing;
      const { params, styles, place, invalid } = readSettings();
      const changed =
        place !== inst.place ||
        JSON.stringify(Indicators.normalize(inst.def, params)) !== JSON.stringify(inst.params) ||
        JSON.stringify(styles) !== JSON.stringify(inst.styles);
      dlg.querySelector("[data-act=apply]").disabled = invalid || !changed;
      dlg.querySelector("[type=submit]").disabled = invalid;
      dlg.querySelector(".is-status").textContent = invalid ? "Có ô chưa hợp lệ" : changed ? "Chưa áp dụng" : "";
      dlg.classList.toggle("has-invalid", invalid);
    }

    function applySettings() {
      const { inst } = editing;
      const { params, styles, place, invalid } = readSettings();
      if (invalid) return false;
      inst.update(params, styles);
      inst.renderRow();
      setPlace(inst, place);
      save();
      refresh();
      validateSettings();
      return true;
    }

    function revertSettings() {
      if (!editing) return;
      const { inst, snapshot } = editing;
      if (JSON.stringify(settingsOf(inst)) !== JSON.stringify(snapshot)) {
        inst.update(snapshot.params, snapshot.styles);
        inst.renderRow();
        setPlace(inst, snapshot.place);
        save();
        refresh();
      }
    }

    const settingsOf = (inst) => ({ params: inst.params, styles: inst.styles, place: inst.place });

    function openSettings(inst) {
      editing = { inst, snapshot: JSON.parse(JSON.stringify(settingsOf(inst))), tab: "s0" };
      renderSettings(inst.params, inst.styles, inst.place);
      dlg.showModal();
      const first = dlg.querySelector("[data-param]");
      if (first) first.focus();
    }

    dlg.addEventListener("input", () => editing && validateSettings());
    dlg.addEventListener("change", () => editing && validateSettings());
    dlg.addEventListener("click", (e) => {
      if (!editing) return;
      const tabBtn = e.target.closest("[data-tab]");
      if (tabBtn) {
        editing.tab = tabBtn.dataset.tab;
        dlg.querySelectorAll("[data-tab]").forEach((b) => b.setAttribute("aria-selected", String(b === tabBtn)));
        dlg.querySelectorAll("[data-panel]").forEach((p) => {
          p.hidden = p.dataset.panel !== editing.tab;
        });
        return;
      }
      const act = e.target.closest("[data-act]");
      if (!act) return;
      if (act.dataset.act === "cancel") {
        revertSettings();
        dlg.close();
      } else if (act.dataset.act === "apply") {
        applySettings();
      } else if (act.dataset.act === "defaults") {
        // Chỉ điền giá trị mặc định vào form; bấm Áp dụng / OK mới vẽ lại.
        renderSettings(editing.inst.defaultParams(), editing.inst.defaultStyles(), editing.inst.homes[editing.inst.mode]);
      }
    });
    dlg.addEventListener("submit", (e) => {
      e.preventDefault();
      if (editing && applySettings()) dlg.close();
    });
    dlg.addEventListener("cancel", revertSettings); // phím Esc
    dlg.addEventListener("close", () => {
      editing = null;
    });

    /* ---------- Khởi tạo ---------- */

    // Lần đầu: dùng defaults; sau đó: danh sách đã lưu. Chỉ báo builtin (Khối lượng) luôn có mặt:
    // thiếu trong bản lưu (bản cũ, hoặc đã bị xóa trước khi có quy định này) thì thêm lại.
    function addSaved() {
      const { list: saved, ...state } = loadSaved(tab);
      groupsOn.clear();
      for (const id of state.groups) if (!Groups.blocked(id)) groupsOn.add(id); // nhóm tài khoản chưa được cấp (groups.js) thì bỏ
      ({ rest, pairs, members } = state);
      // Chỉ báo admin đã tắt hiển thị (groups.js, offDef): không vẽ nhưng vẫn giữ trong bản lưu, mở lại quyền là có như cũ.
      const banned = (s) => !!s && Groups.offDef(s.type) && !(s.project && !Groups.offForecast());
      const all = saved ? [...saved] : [...defaults];
      const owned = (s) => !!s && s.item && !s.lent;
      for (const s of all) if (owned(s) && Groups.lockedItem(s.item)) rest[s.item] = s;
      parked = all.filter((s) => !owned(s) && banned(s));
      const specs = all.filter((s) => (owned(s) ? !Groups.lockedItem(s.item) : !banned(s)));
      const missing = Indicators.list().filter((d) => d.builtin && !Groups.offDef(d.id) && !specs.some((s) => s.type === d.id));
      for (const d of missing.reverse()) specs.unshift(defaults.find((s) => s.type === d.id) || { type: d.id });
      for (const spec of specs) addInstance(spec, true);
      const before = JSON.stringify(members);
      syncMembers(true); // lúc biểu đồ này đóng, nhóm có thể đã được thêm bỏ ở biểu đồ khác
      if (saved && (missing.length || JSON.stringify(members) !== before)) save();
      refresh();
    }

    // VPVR chỉ tính trên đoạn đang xem: làm lại khi kéo / thu phóng (gộp theo khung hình).
    let rangeQueued = false;
    chart.timeScale().subscribeVisibleLogicalRangeChange(() => {
      if (rangeQueued || !instances.some((i) => i.def.scope === "visible")) return;
      rangeQueued = true;
      requestAnimationFrame(() => {
        rangeQueued = false;
        for (const i of instances) {
          if (i.def.scope !== "visible") continue;
          i.recompute();
          i.renderRow();
          i.updateValues(lastTime);
        }
      });
    });

    return {
      /* Nạp nến mới (mở trang, đổi khung, đổi loại giá) rồi tính lại mọi chỉ báo.
       * times: thời điểm hiển thị của từng nến (đã cộng múi giờ nếu có). */
      setData(candles, times, res) {
        host.data = {
          candles: candles.map((c, i) => ({ ...c, time: times[i] })),
          axis: makeTimeAxis(times, res),
          res,
        };
        extra.clear();
        const reformat = digits !== priceDigits();
        digits = priceDigits();
        for (const i of instances) {
          if (reformat) i.reformat();
          i.past.clear();
          i.recompute();
          i.renderRow();
        }
        refresh();
      },
      /* Nến cuối đổi hoặc thêm nến mới (giá realtime): tính lại mọi chỉ báo, cùng khung thời gian,
       * GIỮ dữ liệu mã so sánh đã tải (Correlation) thay vì tải lại mỗi lệnh khớp. */
      updateData(candles, times) {
        const { res } = host.data;
        host.data = {
          candles: candles.map((c, i) => ({ ...c, time: times[i] })),
          axis: makeTimeAxis(times, res),
          res,
        };
        for (const i of instances) {
          i.recompute();
          i.renderRow();
        }
        refresh();
      },
      /* Điền giá trị chỉ báo tại thời điểm `time` (con trỏ hoặc nến cuối). */
      updateLegend(time) {
        lastTime = time;
        for (const i of instances) i.updateValues(time);
        positionPaneLegends();
      },
      /* Vừa đổi giao diện sáng / tối: tô lại đường, nhãn và chú thích (màu trắng đổi theo nền, xem ink). */
      retheme() {
        for (const i of instances) {
          i.applyStyles();
          i.recompute();
          i.renderRow();
          i.updateValues(lastTime);
        }
        refresh();
      },
      /* Vào / ra toàn màn hình hoặc màn hình chia ô. Mỗi chế độ nhớ chỗ đặt riêng của từng chỉ báo. Gọi sau khi khung biểu đồ đã đổi cỡ. */
      setFull(on) {
        if (on === host.full) return;
        // Dựng lại cả chỉ báo ở khung riêng trong hai chế độ, để thứ tự các khung luôn theo danh sách.
        rebuild(instances.filter((i) => Object.values(i.places).includes("own")), () => { host.full = on; });
        refresh();
      },
      /* Sang tab khác: gỡ hết chỉ báo của tab cũ rồi dựng chỉ báo của tab mới trên nến đang có. Không cần lưu
       * tab cũ: mỗi thay đổi đã được lưu ngay lúc làm. null: chỉ gỡ, ô biểu đồ đang được cất. */
      open(next) {
        for (const d of [picker, dlg]) if (d.open) d.close(); // nút Lùi đổi tab được cả khi hộp thoại đang mở
        for (const inst of instances.splice(0)) {
          inst.detach();
          inst.row.remove();
          inst.paneBox.remove();
          if (inst.card) inst.card.remove();
        }
        tab = next;
        collapsed = true;
        if (tab) addSaved();
      },
      openPicker,
      turn,
      /* Mở bảng cài đặt dự phóng (nút ⚙ cuối thanh Dự phóng). Dự phóng đang tắt thì bật trước với params. */
      settings(type, params) {
        const inst = firstOf(type);
        if (!inst || inst.hidden || !inst.project) turn(type, params);
        const on = firstOf(type);
        if (on) openSettings(on);
      },
      show,
      redraw,
      groups,
      /* { params, styles, quiet, project, rows: [{ label, text }], card } của chỉ báo loại này, project: dự phóng đang bật, rows là các dòng cố định của chú thích, quiet: đang chạy nền
       * (chỉ vẽ mũi tên giá), card: nội dung ô nhỏ (def.card) hoặc null; null = không có hoặc đang ẩn. */
      find(type) {
        const inst = firstOf(type);
        return inst && !inst.hidden
          ? { params: inst.params, styles: inst.styles, quiet: inst.quiet, project: inst.project, rows: inst.statics.map((s) => ({ label: s.label, text: inst.staticText(s) })), card: inst.cardInfo }
          : null;
      },
      futureBars,
    };
  }

  root.ChartIndicators = { snapTo, create, store, makeTimeAxis, placeLine, placeCloud, placeHistogram, splitColors, fold, readPlaces, homesOf, readList, weightOf, mergeStyles, overlayBands, layoutLabels, priceAt, distanceToLine, straighten, stepLine, unitOf, inUnit, barLabel, withAlpha, toneColor, wavePeaks, readTone, readGroups, pickerState, ink, cardHtml, WEIGHTS };
  if (typeof module !== "undefined" && module.exports) module.exports = root.ChartIndicators;
})(globalThis);
