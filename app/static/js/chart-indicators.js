/* Vẽ chỉ báo (indicators/*.js) lên TradingView Lightweight Charts v5.
 *
 * Mỗi chỉ báo trên biểu đồ là một "instance": định nghĩa + tham số + kiểu vẽ + ẩn/hiện.
 * Thêm được nhiều lần cùng một chỉ báo (ví dụ SMA 20 và SMA 50). Lớp này dựng:
 *   - hộp tìm chỉ báo (nút "ƒx Chỉ báo"): gõ để lọc, bấm để thêm vào biểu đồ;
 *   - chú thích ở góc trái mỗi pane: tên + giá trị; rê chuột vào hiện nút ẩn/hiện, cài đặt, xóa;
 *   - popup cài đặt riêng cho từng chỉ báo: tab Đầu vào (tham số) và Hiển thị (đường, màu),
 *     Áp dụng / OK mới vẽ lại, Hủy trả về như lúc mở;
 * và lo phần vẽ: series cho đường / histogram / mây, primitive cho hồ sơ khối lượng và các mức giá,
 * pane riêng cho chỉ báo như RSI, dịch đường theo offset (sinh phiên tương lai khi cần),
 * tính lại khi dữ liệu đổi, lưu danh sách chỉ báo vào localStorage.
 */

(function (root) {
  "use strict";

  const DAY = 86400;
  const STORAGE_KEY = "stockboard.indicators.v3"; // bản cũ (v1, v2) bỏ qua: bắt đầu lại từ mặc định
  const HEX = /^#[0-9a-f]{6}$/i;
  const PALETTE = ["#f5a623", "#2962ff", "#e040fb", "#00bcd4", "#ff7043", "#8bc34a", "#ffeb3b", "#ab47bc"];
  const PANE_SEPARATOR = 1; // px giữa hai pane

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
   * (không biết ngày lễ); khung phút/giờ lặp lại các mốc giờ giao dịch đã thấy; khung giây cách đều. */
  function makeTimeAxis(times, res) {
    const n = times.length;
    const future = [];
    const intraday = res !== "D";
    // Nến giây (1S, 5S…) chỉ có ở giây có khớp lệnh và chỉ một phiên: nến tương lai cứ cách đều một khung.
    const seconds = /^\d+S$/.test(String(res)) ? parseInt(res, 10) : 0;
    const template = intraday && !seconds ? sessionTemplate(times) : null;

    function next(t) {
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
   * gaps: ô trống giữa chừng thành khoảng hở (whitespace) thay vì nối liền hai đầu. */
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
        out.push({ time });
      }
    }
    return out;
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

  function withAlpha(hex, alpha) {
    const n = parseInt(hex.slice(1), 16);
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

  /* ---------- Primitive gắn vào series giá: hồ sơ khối lượng (VPVR), các mức giá (Fibonacci) ---------- */

  class OverlayPrimitive {
    constructor(drawFn) {
      this.drawFn = drawFn;
      this.data = null;
      this.options = {};
      this.view = { zOrder: () => "normal", renderer: () => ({ draw: (target) => this.draw(target) }) };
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
    paneViews() {
      return [this.view];
    }
    set(data, options) {
      this.data = data;
      this.options = options;
      if (this.requestUpdate) this.requestUpdate();
    }
    draw(target) {
      if (!this.data || !this.series) return;
      target.useMediaCoordinateSpace((scope) => this.drawFn(scope, this));
    }
  }

  /* Các hàng khối lượng nằm ngang, bám mép phải, rộng tối đa 30% pane. */
  function drawProfile({ context: ctx, mediaSize }, prim) {
    const { rows, maxVolume } = prim.data;
    if (!rows || !maxVolume) return;
    const maxWidth = mediaSize.width * 0.3;
    for (const row of rows) {
      const yTop = prim.series.priceToCoordinate(row.to);
      const yBottom = prim.series.priceToCoordinate(row.from);
      if (yTop === null || yBottom === null || !row.volume) continue;
      const width = (row.volume / maxVolume) * maxWidth;
      const top = Math.min(yTop, yBottom);
      ctx.fillStyle = withAlpha(row.inValueArea ? prim.options.color2 : prim.options.color, row.inValueArea ? 0.4 : 0.3);
      ctx.fillRect(mediaSize.width - width, top + 0.5, width, Math.max(1, Math.abs(yBottom - yTop) - 1));
    }
  }

  /* Đường giá nằm ngang từ thời điểm `from` (không có → mép trái) tới mép phải, kèm nhãn,
   * và các điểm mốc (A, B, C của Fibonacci). */
  function drawLevels({ context: ctx, mediaSize }, prim) {
    const { levels = [], points = [] } = prim.data;
    const color = prim.options.color;
    const ts = prim.chart.timeScale();
    const font = "11px -apple-system, 'Segoe UI', Roboto, sans-serif";
    ctx.lineWidth = 1;
    for (const level of levels) {
      const y = prim.series.priceToCoordinate(level.price);
      if (y === null) continue;
      const fromX = level.from === undefined ? 0 : ts.timeToCoordinate(level.from);
      const x = Math.max(0, fromX === null ? 0 : fromX);
      if (x >= mediaSize.width) continue;
      const yy = Math.round(y) + 0.5;
      ctx.strokeStyle = withAlpha(color, 0.85);
      ctx.setLineDash(level.dash ? [4, 3] : []);
      ctx.beginPath();
      ctx.moveTo(x, yy);
      ctx.lineTo(mediaSize.width, yy);
      ctx.stroke();
      ctx.font = font;
      ctx.fillStyle = color;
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
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(x, y, 3, 0, Math.PI * 2);
      ctx.fill();
      ctx.font = "bold 12px -apple-system, 'Segoe UI', Roboto, sans-serif";
      ctx.textBaseline = "middle";
      ctx.fillText(p.label, x + 6, y);
    }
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

  /* ---------- Kiểu vẽ: hiện / ẩn từng đường, màu ---------- */

  function styleDefaults(def, colors) {
    const out = {};
    for (const plot of def.plots) {
      out[plot.key] = { visible: plot.visible !== false, color: (colors && colors[plot.key]) || plot.color };
      if (plot.color2) out[plot.key].color2 = plot.color2;
    }
    return out;
  }

  function mergeStyles(def, colors, saved) {
    const out = styleDefaults(def, colors);
    if (!saved || typeof saved !== "object") return out;
    for (const key of Object.keys(out)) {
      const s = saved[key];
      if (!s || typeof s !== "object") continue;
      if (typeof s.visible === "boolean") out[key].visible = s.visible;
      if (HEX.test(s.color)) out[key].color = s.color.toLowerCase();
      if ("color2" in out[key] && HEX.test(s.color2)) out[key].color2 = s.color2.toLowerCase();
    }
    return out;
  }

  const typeOf = (plot) => plot.type || "line";
  const hasValues = (plot) => typeOf(plot) === "line" || typeOf(plot) === "histogram";

  /* ---------- Một chỉ báo trên biểu đồ ---------- */

  let uidSeq = 0;

  class Instance {
    constructor(host, spec) {
      this.host = host;
      this.uid = `ind${++uidSeq}`;
      this.type = spec.type;
      this.def = Indicators.get(spec.type);
      this.base = spec.base || {}; // tham số mặc định riêng (ví dụ SMA 50), dùng cho nút Mặc định
      this.colors = spec.colors || {}; // màu mặc định riêng
      this.params = Indicators.defaults(this.def, { ...this.base, ...spec.params });
      this.styles = mergeStyles(this.def, this.colors, spec.styles);
      this.hidden = !!spec.hidden;
      this.handles = new Map(); // plot.key → series hoặc primitive
      this.priceLines = [];
      this.values = new Map(); // plot.key → Map(time → giá trị)
      this.statics = []; // giá trị cố định cho chú thích (POC, A/B/C...)
      this.status = ""; // ví dụ "đang tải HOSE:VNINDEX…"
      this.row = document.createElement("div");
      this.row.className = "lg-ind";
      this.row.dataset.uid = this.uid;
    }

    toJSON() {
      return { type: this.type, params: this.params, styles: this.styles, hidden: this.hidden, base: this.base, colors: this.colors };
    }

    defaultParams() {
      return Indicators.defaults(this.def, this.base);
    }

    defaultStyles() {
      return styleDefaults(this.def, this.colors);
    }

    label() {
      return this.def.label(this.params);
    }

    plotLabel(plot, params = this.params) {
      return typeof plot.label === "function" ? plot.label(params) : plot.label;
    }

    isShown(plot) {
      return !this.hidden && this.styles[plot.key].visible;
    }

    mainColor() {
      const plot = this.def.plots.find((p) => typeOf(p) === "line") || this.def.plots[0];
      return this.styles[plot.key].color;
    }

    /* Pane đang chứa chỉ báo; −1 nếu series không còn nằm trong pane nào. */
    paneIndex() {
      const first = [...this.handles.values()].find((h) => h.getPane);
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
        if (plot.offset && this.isShown(plot)) max = Math.max(max, plot.offset(this.params));
      }
      return max;
    }

    /* Áp dụng tham số / kiểu vẽ mới rồi tính và vẽ lại. */
    update(params, styles) {
      this.params = Indicators.normalize(this.def, params);
      this.styles = mergeStyles(this.def, this.colors, styles);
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

    attach() {
      const { chart, LW, priceSeries } = this.host;
      const own = this.def.pane === "own";
      const pane = own ? chart.addPane() : null;
      const paneIndex = pane ? pane.paneIndex() : 0;
      const precision = this.def.precision ?? 2;
      // Số kiểu Việt Nam trên trục / nhãn: khối lượng dạng gọn (40 M), còn lại theo độ chính xác.
      const priceFormat =
        this.def.format === "volume"
          ? { type: "custom", formatter: (v) => fmt.compact(v), minMove: 1 }
          : { type: "custom", formatter: (v) => fmt.num(v, precision), minMove: 1 / 10 ** precision };

      for (const plot of this.def.plots) {
        const type = typeOf(plot);
        let handle;
        if (type === "cloud") {
          handle = chart.addCustomSeries(new CloudSeries(), { lastValueVisible: false, priceLineVisible: false }, paneIndex);
          handle.setSeriesOrder(0); // dưới nến
        } else if (type === "histogram") {
          handle = chart.addSeries(
            LW.HistogramSeries,
            { priceLineVisible: false, lastValueVisible: own, priceFormat },
            paneIndex
          );
        } else if (type === "profile" || type === "levels") {
          handle = new OverlayPrimitive(type === "profile" ? drawProfile : drawLevels);
          priceSeries.attachPrimitive(handle);
        } else {
          handle = chart.addSeries(
            LW.LineSeries,
            {
              lineWidth: plot.width || 1,
              priceLineVisible: false,
              lastValueVisible: own,
              crosshairMarkerVisible: false,
              priceFormat,
            },
            paneIndex
          );
        }
        this.handles.set(plot.key, handle);
      }

      if (this.def.levels) {
        const first = [...this.handles.values()].find((h) => h.createPriceLine);
        this.priceLines = this.def.levels.map((price) =>
          first.createPriceLine({ price, color: "#787b86", lineWidth: 1, lineStyle: LW.LineStyle.Dashed, axisLabelVisible: false })
        );
      }
      this.applyStyles();
    }

    detach() {
      const { chart, priceSeries } = this.host;
      const paneIndex = this.def.pane === "own" ? this.paneIndex() : 0;
      for (const handle of this.handles.values()) {
        if (handle instanceof OverlayPrimitive) priceSeries.detachPrimitive(handle);
        else chart.removeSeries(handle);
      }
      this.handles.clear();
      this.priceLines = [];
      const pane = paneIndex > 0 ? chart.panes()[paneIndex] : null;
      if (pane && pane.getSeries().length === 0) chart.removePane(paneIndex);
    }

    applyStyles() {
      for (const plot of this.def.plots) {
        const handle = this.handles.get(plot.key);
        if (!handle) continue; // đang tắt hẳn (collapseHidden)
        const st = this.styles[plot.key];
        const shown = this.isShown(plot);
        const type = typeOf(plot);
        if (type === "line") handle.applyOptions({ visible: shown, color: st.color });
        else if (type === "histogram") handle.applyOptions({ visible: shown });
        else if (type === "cloud") {
          const alpha = plot.alpha ?? 0.2;
          handle.applyOptions({
            visible: shown,
            upColor: withAlpha(st.color, alpha),
            downColor: withAlpha(st.color2 || st.color, alpha),
          });
        }
      }
      for (const line of this.priceLines) line.applyOptions({ lineVisible: !this.hidden });
    }

    /* Tính lại từ nến hiện có. Đường đang ẩn nhận dữ liệu rỗng để không kéo dài trục thời gian. */
    recompute() {
      if (!this.handles.size) return;
      const { candles, axis } = this.host.data;
      this.values.clear();
      this.statics = [];
      this.status = "";
      const active = candles.length > 0 && this.def.plots.some((p) => this.isShown(p));
      let out = {};
      if (active) {
        const input = this.def.scope === "visible" ? this.host.visibleCandles() : candles;
        if (input.length) out = this.def.compute(input, this.params, this.host.context(this)) || {};
        if (this.def.legend) this.statics = this.def.legend(out, this.params);
      }

      for (const plot of this.def.plots) {
        const handle = this.handles.get(plot.key);
        const st = this.styles[plot.key];
        const type = typeOf(plot);
        const show = active && this.isShown(plot);
        const offset = plot.offset ? plot.offset(this.params) : 0;

        if (type === "profile" || type === "levels") {
          handle.set(show ? out[plot.key] || null : null, { color: st.color, color2: st.color2 });
        } else if (!show) {
          handle.setData([]);
        } else if (type === "cloud") {
          handle.setData(placeCloud(out[plot.upper], out[plot.lower], offset, axis));
        } else {
          const data =
            type === "histogram"
              ? placeHistogram(
                  out[plot.key],
                  offset,
                  axis,
                  withAlpha(st.color, plot.alpha ?? 1),
                  withAlpha(st.color2, plot.alpha ?? 1),
                  plot.colorBy ? out[plot.colorBy] : null
                )
              : placeLine(out[plot.key], offset, axis, plot.gaps);
          handle.setData(data);
          this.values.set(plot.key, new Map(data.filter((d) => d.value !== undefined).map((d) => [d.time, d.value])));
        }
      }
    }

    /* Dựng lại dòng chú thích (tên, nút, chỗ chứa giá trị). Giá trị theo thời gian điền ở updateValues. */
    /* Số trên chú thích: khối lượng dạng gọn (8,77 M), còn lại theo độ chính xác của chỉ báo. */
    formatValue(value) {
      return this.def.format === "volume" ? fmt.compact(value) : fmt.num(value, this.def.precision ?? 2);
    }

    renderRow() {
      const lines = this.def.plots.filter((p) => hasValues(p) && this.isShown(p));
      const named = this.def.plots.filter(hasValues).length > 1;
      const values = lines.map(
        (plot) =>
          `<span class="lg-val">${named && !plot.bare ? `<span class="muted">${esc(this.plotLabel(plot))}</span> ` : ""}` +
          `<b data-plot="${esc(plot.key)}" style="color:${this.styles[plot.key].color}">—</b></span>`
      );
      const statics = this.statics.map(
        (s) => `<span class="lg-val"><span class="muted">${esc(s.label)}</span> <b>${this.formatValue(s.value)}</b></span>`
      );
      const button = (act, title, icon) =>
        `<button type="button" class="lg-btn" data-act="${act}" title="${title}" aria-label="${title} ${esc(this.label())}">${icon}</button>`;

      this.row.classList.toggle("off", this.hidden);
      this.row.innerHTML =
        `<span class="lg-ind-name" data-act="settings">${esc(this.label())}</span>` +
        `<span class="lg-ctl">` +
        button(
          "toggle",
          this.def.collapseHidden ? (this.hidden ? "Bật" : "Tắt") : this.hidden ? "Hiện" : "Ẩn",
          this.hidden ? ICONS.eyeOff : ICONS.eye
        ) +
        button("settings", "Cài đặt", ICONS.gear) +
        (this.def.builtin ? "" : button("remove", "Xóa", ICONS.close)) +
        `</span>` +
        `<span class="lg-vals">${values.join("")}${statics.join("")}` +
        (this.status ? `<span class="lg-status muted">${esc(this.status)}</span>` : "") +
        `</span>`;
      this.valueEls = [...this.row.querySelectorAll("[data-plot]")];
    }

    updateValues(time) {
      for (const el of this.valueEls || []) {
        const map = this.values.get(el.dataset.plot);
        el.textContent = this.formatValue(map ? map.get(time) : undefined);
      }
    }
  }

  /* ---------- Lưu danh sách chỉ báo ---------- */

  /* Danh sách đã lưu (bản cũ là mảng, bản mới là { version, list }); null nếu chưa lưu / hỏng. */
  function loadSaved() {
    try {
      const value = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
      if (Array.isArray(value)) return value;
      if (value && Array.isArray(value.list)) return value.list;
    } catch (_) {
      /* hỏng → như chưa lưu */
    }
    return null;
  }

  /**
   * create({ chart, LW, priceSeries, wrap, legendBox, pickerButton, defaults, loadSymbol, onChange })
   *   priceSeries:  series nến (gắn primitive VPVR, Fibonacci)
   *   wrap:         khung chứa biểu đồ (đặt chú thích của các pane riêng)
   *   legendBox:    chỗ đặt chú thích chỉ báo vẽ trên giá (dưới dòng OHLC)
   *   pickerButton: nút mở hộp tìm chỉ báo
   *   defaults:     [{ type, base, colors }] – chỉ báo có sẵn khi người dùng chưa có lựa chọn đã lưu.
 *                 Chỉ báo builtin (Khối lượng) luôn có mặt: thiếu trong bản lưu thì tự thêm lại.
   *   loadSymbol(symbol, res) → Promise<candles> (time đã cộng múi giờ như nến chính) – cho Correlation
   *   onChange():   gọi sau mỗi thay đổi (để vẽ lại chú thích)
   * Trả về { setData(candles, times, res), updateData(candles, times), updateLegend(time), futureBars() }.
   */
  function create({ chart, LW, priceSeries, wrap, legendBox, pickerButton, defaults, loadSymbol, onChange }) {
    const host = { chart, LW, priceSeries, data: { candles: [], axis: makeTimeAxis([], "D"), res: "D" } };
    const instances = [];
    const byUid = (uid) => instances.find((i) => i.uid === uid);
    let lastTime;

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

    host.context = (inst) => ({
      res: host.data.res,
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
        localStorage.setItem(STORAGE_KEY, JSON.stringify({ version: 2, list: instances.map((i) => i.toJSON()) }));
      } catch (_) {
        /* trình duyệt chặn localStorage: chỉ mất phần ghi nhớ */
      }
    }

    /* ---------- Chú thích ở góc mỗi pane ---------- */

    const collapseBtn = document.createElement("button");
    collapseBtn.type = "button";
    collapseBtn.className = "lg-collapse";
    legendBox.appendChild(collapseBtn);
    let collapsed = false;
    collapseBtn.addEventListener("click", () => {
      collapsed = !collapsed;
      syncCollapse();
    });

    function syncCollapse() {
      const count = legendBox.querySelectorAll(".lg-ind").length;
      collapseBtn.hidden = count === 0;
      legendBox.classList.toggle("collapsed", collapsed);
      collapseBtn.innerHTML = collapsed ? `${ICONS.down}<span>${count} chỉ báo</span>` : ICONS.up;
      collapseBtn.title = collapsed ? "Hiện chú thích chỉ báo" : "Thu gọn chú thích chỉ báo";
      collapseBtn.setAttribute("aria-expanded", String(!collapsed));
    }

    function mountRow(inst) {
      if (inst.def.pane === "own") {
        inst.paneBox = document.createElement("div");
        inst.paneBox.className = "lg-pane";
        wrap.appendChild(inst.paneBox);
      }
      placeRow(inst);
      inst.renderRow();
    }

    /* Chỉ báo pane riêng: dòng chú thích ở góc pane đó. Đang tắt hẳn (không còn pane) thì đưa lên
     * chú thích của pane giá, để vẫn bấm bật lại được ngay trên biểu đồ. */
    function placeRow(inst) {
      if (inst.paneBox && inst.attached) {
        inst.paneBox.hidden = false;
        inst.paneBox.appendChild(inst.row);
      } else {
        if (inst.paneBox) inst.paneBox.hidden = true;
        legendBox.insertBefore(inst.row, collapseBtn);
      }
    }

    /* Đặt chú thích của chỉ báo pane riêng vào góc trên bên trái pane đó. */
    function positionPaneLegends() {
      // pane.getHeight() đọc từ mô hình; chart.paneSize() lỗi ngay sau addPane (pane chưa dựng xong).
      const heights = chart.panes().map((p) => p.getHeight());
      for (const inst of instances) {
        if (!inst.paneBox || !inst.attached) continue;
        const idx = inst.paneIndex();
        if (idx < 0) continue;
        let top = 0;
        for (let k = 0; k < idx; k++) top += heights[k] + PANE_SEPARATOR;
        inst.paneBox.style.top = `${top + 4}px`;
      }
    }

    /* Mỗi pane riêng làm khung biểu đồ cao thêm đúng chiều cao của nó, để pane giá không bị ép.
     * Chỉ chạy khi danh sách pane đổi, nên kích thước người dùng kéo tay giữa các pane được giữ. */
    const baseHeight = wrap.clientHeight || 560;
    let paneLayout = null;
    function layoutPanes() {
      const own = instances.filter((i) => i.def.pane === "own" && i.attached);
      const key = own.map((i) => i.uid).join(",");
      if (key === paneLayout) return;
      paneLayout = key;
      const heights = own.map((i) => i.def.paneHeight || 120);
      wrap.style.height = `${baseHeight + heights.reduce((a, b) => a + b, 0)}px`;
      // Chiều cao pane theo tỉ lệ (stretch factor): pane giá ≈ khung gốc trừ trục thời gian.
      const panes = chart.panes();
      if (panes[0]) panes[0].setStretchFactor(baseHeight - 30);
      own.forEach((inst, k) => {
        const idx = inst.paneIndex();
        if (idx > 0 && panes[idx]) panes[idx].setStretchFactor(heights[k]);
      });
      requestAnimationFrame(positionPaneLegends);
    }

    function refresh() {
      layoutPanes();
      positionPaneLegends();
      syncCollapse();
      if (onChange) onChange();
    }

    if (typeof ResizeObserver !== "undefined") new ResizeObserver(() => positionPaneLegends()).observe(wrap);

    wrap.addEventListener("click", (e) => {
      const target = e.target.closest(".lg-ind [data-act]");
      if (!target) return;
      const inst = byUid(target.closest(".lg-ind").dataset.uid);
      if (!inst) return;
      const act = target.dataset.act;
      if (act === "toggle") {
        toggleHidden(inst);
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
      const inst = new Instance(host, { ...spec, colors: spec.colors || pickColors(def) });
      instances.push(inst);
      if (!(inst.hidden && def.collapseHidden)) {
        inst.attach();
        inst.recompute();
      }
      mountRow(inst);
      if (def.pane === "own" && !def.pinBottom) repinBottom();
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
        if (!inst.def.pinBottom || !inst.attached || inst.paneIndex() === chart.panes().length - 1) continue;
        inst.detach();
        inst.attach();
        inst.recompute();
      }
    }

    function toggleHidden(inst) {
      inst.setHidden(!inst.hidden);
      placeRow(inst);
      inst.renderRow();
      save();
      refresh();
    }

    function removeInstance(inst) {
      inst.detach();
      inst.row.remove();
      if (inst.paneBox) inst.paneBox.remove();
      instances.splice(instances.indexOf(inst), 1);
      save();
      refresh();
    }

    /* ---------- Hộp tìm chỉ báo ---------- */

    const picker = document.createElement("dialog");
    picker.className = "ind-picker";
    picker.setAttribute("aria-label", "Chỉ báo");
    picker.innerHTML =
      `<div class="ip-head"><h3>Chỉ báo</h3>` +
      `<button type="button" class="icon-btn" data-act="close" aria-label="Đóng">${ICONS.close}</button></div>` +
      `<div class="ip-search-wrap"><input type="search" class="ip-search" autocomplete="off" spellcheck="false" ` +
      `placeholder="Tìm: ichimoku, trung bình, rsi, fibo…" aria-label="Tìm chỉ báo"></div>` +
      `<ul class="ip-list" role="listbox" aria-label="Danh sách chỉ báo"></ul>` +
      `<p class="ip-empty muted" hidden>Không có chỉ báo nào khớp.</p>` +
      `<p class="ip-foot muted">Bấm để thêm vào biểu đồ. Rê chuột vào tên chỉ báo ở góc biểu đồ để ẩn, cài đặt hoặc xóa.</p>`;
    document.body.appendChild(picker);
    const search = picker.querySelector(".ip-search");
    const list = picker.querySelector(".ip-list");
    let matches = [];
    let active = 0;

    function renderPicker() {
      const words = fold(search.value).split(/\s+/).filter(Boolean);
      matches = Indicators.list().filter((d) => {
        const hay = fold([d.name, d.short, d.id, d.desc, d.keywords].join(" "));
        return words.every((w) => hay.includes(w));
      });
      active = Math.min(active, Math.max(0, matches.length - 1));
      list.innerHTML = matches
        .map((d, k) => {
          const mine = instances.filter((i) => i.def === d);
          const count = mine.length;
          const status = d.builtin ? (mine.some((i) => i.hidden) ? "Đang tắt · bấm để bật" : "Đang bật · bấm để tắt") : `Đang dùng ${count}`;
          return (
            `<li role="option" class="ip-item${k === active ? " active" : ""}" data-id="${esc(d.id)}" aria-selected="${k === active}">` +
            `<span class="ip-main"><span class="ip-name">${esc(d.name)}</span>` +
            `<span class="ip-tag">${d.pane === "own" ? "Pane riêng" : "Trên giá"}</span>` +
            (d.builtin ? `<span class="ip-tag">Mặc định</span>` : "") +
            (count ? `<span class="ip-count">${status}</span>` : "") +
            `</span><span class="ip-desc">${esc(d.desc ? d.desc[0].toUpperCase() + d.desc.slice(1) : "")}</span></li>`
          );
        })
        .join("");
      picker.querySelector(".ip-empty").hidden = matches.length > 0;
    }

    function pick(def) {
      const existing = def.builtin && instances.find((i) => i.def === def);
      if (existing) {
        toggleHidden(existing); // chỉ báo mặc định chỉ có một: bấm để bật / tắt
      } else {
        addInstance({ type: def.id });
      }
      renderPicker();
      const item = list.querySelector(`[data-id="${def.id}"]`);
      if (item) item.classList.add("added");
    }

    pickerButton.addEventListener("click", () => {
      search.value = "";
      active = 0;
      renderPicker();
      picker.showModal();
      search.focus();
    });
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
        pick(matches[active]);
      }
    });
    list.addEventListener("click", (e) => {
      const item = e.target.closest(".ip-item");
      if (item) pick(Indicators.get(item.dataset.id));
    });
    picker.addEventListener("click", (e) => {
      if (e.target === picker || e.target.closest("[data-act=close]")) picker.close();
    });

    /* ---------- Popup cài đặt từng chỉ báo ---------- */

    const dlg = document.createElement("dialog");
    dlg.className = "ind-settings";
    document.body.appendChild(dlg);
    let editing = null; // { inst, snapshot, tab }

    function paramRow(p, value) {
      const data = `data-param="${esc(p.key)}"`;
      let control;
      if (p.type === "select") {
        const opts = p.options
          .map((o) => (typeof o === "object" ? o : { value: o, label: o }))
          .map((o) => `<option value="${esc(o.value)}"${String(o.value) === String(value) ? " selected" : ""}>${esc(o.label)}</option>`)
          .join("");
        control = `<select ${data}>${opts}</select>`;
      } else if (p.type === "symbol") {
        control = `<input type="text" ${data} value="${esc(value)}" autocomplete="off" spellcheck="false">`;
      } else {
        const attrs = [
          p.min !== undefined ? `min="${p.min}"` : "",
          p.max !== undefined ? `max="${p.max}"` : "",
          `step="${p.type === "int" ? 1 : p.step || "any"}"`,
        ].join(" ");
        control = `<input type="number" inputmode="decimal" ${data} value="${esc(value)}" ${attrs}>`;
      }
      return `<label class="is-row"><span>${esc(p.label)}</span>${control}</label>`;
    }

    function styleRow(inst, plot, st, params) {
      const name = inst.plotLabel(plot, params);
      const color = (attr, value, title) =>
        `<input type="color" ${attr}="${esc(plot.key)}" value="${esc(value)}" title="${esc(title)}" aria-label="${esc(title)}">`;
      const colors =
        color("data-color", st.color, plot.color2 ? `${name}: màu chính` : `Màu ${name}`) +
        (plot.color2 ? color("data-color2", st.color2, `${name}: màu thứ hai`) : "");
      return (
        `<div class="is-row"><label class="is-check">` +
        `<input type="checkbox" data-visible="${esc(plot.key)}"${st.visible ? " checked" : ""}> ` +
        `${esc(name)}</label><span class="is-colors">${colors}</span></div>`
      );
    }

    function renderSettings(params, styles) {
      const { inst, tab } = editing;
      const def = inst.def;
      dlg.innerHTML =
        `<form method="dialog" novalidate>` +
        `<div class="is-head"><h3>${esc(def.name)}</h3>` +
        `<button type="button" class="icon-btn" data-act="cancel" aria-label="Đóng">${ICONS.close}</button></div>` +
        `<div class="is-tabs" role="tablist">` +
        `<button type="button" role="tab" data-tab="inputs" aria-selected="${tab === "inputs"}">Đầu vào</button>` +
        `<button type="button" role="tab" data-tab="style" aria-selected="${tab === "style"}">Hiển thị</button></div>` +
        `<div class="is-panel" data-panel="inputs"${tab === "inputs" ? "" : " hidden"}>` +
        (def.params.length
          ? def.params.map((p) => paramRow(p, params[p.key])).join("")
          : `<p class="muted">Chỉ báo này không có tham số.</p>`) +
        `</div>` +
        `<div class="is-panel" data-panel="style"${tab === "style" ? "" : " hidden"}>` +
        def.plots.map((plot) => styleRow(inst, plot, styles[plot.key], params)).join("") +
        `</div>` +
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
      return { params, styles, invalid };
    }

    function validateSettings() {
      const { inst } = editing;
      const { params, styles, invalid } = readSettings();
      const changed =
        JSON.stringify(Indicators.normalize(inst.def, params)) !== JSON.stringify(inst.params) ||
        JSON.stringify(styles) !== JSON.stringify(inst.styles);
      dlg.querySelector("[data-act=apply]").disabled = invalid || !changed;
      dlg.querySelector("[type=submit]").disabled = invalid;
      dlg.querySelector(".is-status").textContent = invalid ? "Có ô chưa hợp lệ" : changed ? "Chưa áp dụng" : "";
      dlg.classList.toggle("has-invalid", invalid);
    }

    function applySettings() {
      const { inst } = editing;
      const { params, styles, invalid } = readSettings();
      if (invalid) return false;
      inst.update(params, styles);
      inst.renderRow();
      save();
      refresh();
      validateSettings();
      return true;
    }

    function revertSettings() {
      if (!editing) return;
      const { inst, snapshot } = editing;
      if (JSON.stringify({ params: inst.params, styles: inst.styles }) !== JSON.stringify(snapshot)) {
        inst.update(snapshot.params, snapshot.styles);
        inst.renderRow();
        save();
        refresh();
      }
    }

    function openSettings(inst) {
      editing = { inst, snapshot: JSON.parse(JSON.stringify({ params: inst.params, styles: inst.styles })), tab: "inputs" };
      renderSettings(inst.params, inst.styles);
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
        renderSettings(editing.inst.defaultParams(), editing.inst.defaultStyles());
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
    const saved = loadSaved();
    const specs = saved ? [...saved] : [...defaults];
    const missing = Indicators.list().filter((d) => d.builtin && !specs.some((s) => s.type === d.id));
    for (const d of missing.reverse()) specs.unshift(defaults.find((s) => s.type === d.id) || { type: d.id });
    for (const spec of specs) addInstance(spec, true);
    if (saved && missing.length) save();
    refresh();

    // VPVR chỉ tính trên đoạn đang xem: tính lại khi kéo / thu phóng (gộp theo khung hình).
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
        for (const i of instances) {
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
      futureBars() {
        return Math.max(0, ...instances.map((i) => (i.hidden ? 0 : i.futureBars())));
      },
    };
  }

  root.ChartIndicators = { create, makeTimeAxis, placeLine, placeCloud, placeHistogram, fold };
  if (typeof module !== "undefined" && module.exports) module.exports = root.ChartIndicators;
})(globalThis);
