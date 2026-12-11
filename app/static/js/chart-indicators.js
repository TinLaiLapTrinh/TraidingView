/* Vẽ chỉ báo (indicators/*.js) lên TradingView Lightweight Charts v5.
 *
 * Mỗi chỉ báo trên biểu đồ là một "instance": định nghĩa chỉ báo + tham số + đường nào được chọn vẽ.
 * Cùng một định nghĩa có thể dùng nhiều lần (ví dụ hai đường MA 20 và MA 50). Lớp này:
 *   - dựng hộp chọn "Chỉ báo ▾": các đường gom theo nhóm chỉ báo, tích vào đường nào thì vẽ đường đó;
 *   - dựng thanh tham số: sửa rồi bấm Áp dụng (hoặc Enter) mới tính và vẽ lại;
 *   - tạo / xóa series theo khai báo plots (đường, mây), mở pane riêng cho chỉ báo như RSI;
 *   - dịch đường theo offset, sinh thêm phiên tương lai khi cần (Senkou vẽ tới trước);
 *   - tính lại khi dữ liệu đổi (setData: mở trang, đổi khung, đổi loại giá);
 *   - lưu đường đã chọn và tham số vào localStorage.
 */

(function (root) {
  "use strict";

  const DAY = 86400;
  const STORAGE_KEY = "stockboard.indicators.v2"; // v1 (hộp thoại cũ) bỏ qua: mọi người bắt đầu từ mặc định
  const CLOUD_ALPHA = 0.2;
  const HEX = /^#[0-9a-f]{6}$/i;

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
   * (không biết ngày lễ); khung phút/giờ lặp lại các mốc giờ giao dịch đã thấy. */
  function makeTimeAxis(times, res) {
    const n = times.length;
    const future = [];
    const intraday = res !== "D";
    const template = intraday ? sessionTemplate(times) : null;

    function next(t) {
      if (!intraday) {
        do t += DAY; while (isWeekend(t));
        return t;
      }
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

  /* Đặt giá trị tính tại phiên i vào phiên i + offset. */
  function placeLine(values, offset, axis) {
    const out = [];
    if (!values) return out;
    for (let i = 0; i < values.length; i++) {
      if (!finite(values[i])) continue;
      const time = axis.at(i + offset);
      if (time !== undefined) out.push({ time, value: values[i] });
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

  /* ---------- Mây (vùng tô giữa hai đường), custom series của Lightweight Charts ---------- */

  function withAlpha(hex, alpha) {
    const n = parseInt(hex.slice(1), 16);
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
  }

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

  /* ---------- Kiểu vẽ: đường nào đang được chọn vẽ, màu ---------- */

  function defaultStyles(def, preset) {
    const out = {};
    for (const plot of def.plots) {
      const color = (preset.colors && preset.colors[plot.key]) || plot.color;
      out[plot.key] = { visible: !!preset.enabled, color };
      if (plot.type === "cloud") out[plot.key].color2 = plot.color2;
    }
    return out;
  }

  function mergeStyles(def, preset, saved) {
    const out = defaultStyles(def, preset);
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

  /* ---------- Một chỉ báo trên biểu đồ ---------- */

  class Instance {
    constructor(host, preset, saved) {
      this.host = host;
      this.id = preset.id;
      this.preset = preset;
      this.def = Indicators.get(preset.type);
      this.params = Indicators.defaults(this.def, { ...preset.params, ...(saved && saved.params) });
      this.styles = mergeStyles(this.def, preset, saved && saved.styles);
      this.series = new Map(); // plot.key → series
      this.values = new Map(); // plot.key → Map(time → giá trị), dùng cho chú thích
    }

    /* Chỉ báo đang vẽ khi có ít nhất một đường được chọn. */
    get enabled() {
      return this.def.plots.some((p) => this.styles[p.key].visible);
    }

    defaultParams() {
      return Indicators.defaults(this.def, this.preset.params);
    }

    label() {
      return this.def.label(this.params);
    }

    plotLabel(plot) {
      return typeof plot.label === "function" ? plot.label(this.params) : plot.label;
    }

    /* Tên đường trong hộp chọn: chỉ báo một đường (MA, RSI) dùng luôn nhãn chỉ báo. */
    lineLabel(plot) {
      return this.def.plots.length === 1 ? this.label() : this.plotLabel(plot);
    }

    mainColor() {
      const plot = this.def.plots.find((p) => p.type !== "cloud");
      return this.styles[plot.key].color;
    }

    /* Số phiên tương lai lớn nhất mà chỉ báo đang chiếm (ví dụ Senkou: 26). */
    futureBars() {
      let max = 0;
      for (const plot of this.def.plots) {
        if (plot.offset && this.styles[plot.key].visible) max = Math.max(max, plot.offset(this.params));
      }
      return max;
    }

    /* Chọn / bỏ chọn các đường: tạo series khi đường đầu tiên được chọn, xóa khi bỏ đường cuối. */
    setVisible(keys, on) {
      for (const key of keys) this.styles[key].visible = on;
      const attached = this.series.size > 0;
      if (this.enabled && !attached) this.attach();
      if (!this.enabled) {
        if (attached) this.detach();
        return;
      }
      this.applyStyles();
      this.recompute();
    }

    /* Áp dụng tham số mới rồi tính và vẽ lại. */
    setParams(params) {
      this.params = Indicators.normalize(this.def, params);
      this.recompute();
    }

    attach() {
      const { chart, LW } = this.host;
      const own = this.def.pane === "own";
      const pane = own ? chart.addPane() : null;
      const paneIndex = pane ? pane.paneIndex() : 0;
      const precision = this.def.precision ?? 2;

      for (const plot of this.def.plots) {
        let series;
        if (plot.type === "cloud") {
          series = chart.addCustomSeries(new CloudSeries(), { lastValueVisible: false, priceLineVisible: false }, paneIndex);
          series.setSeriesOrder(0); // dưới nến
        } else {
          series = chart.addSeries(
            LW.LineSeries,
            {
              lineWidth: plot.width || 1,
              priceLineVisible: false,
              lastValueVisible: own,
              crosshairMarkerVisible: false,
              priceFormat: { type: "price", precision, minMove: 1 / 10 ** precision },
            },
            paneIndex
          );
        }
        this.series.set(plot.key, series);
      }

      if (this.def.levels) {
        const first = this.series.get(this.def.plots[0].key);
        for (const price of this.def.levels) {
          first.createPriceLine({
            price, color: "#787b86", lineWidth: 1, lineStyle: LW.LineStyle.Dashed, axisLabelVisible: false,
          });
        }
      }
      if (pane && this.def.paneHeight) pane.setHeight(this.def.paneHeight);
      this.applyStyles();
    }

    detach() {
      const { chart } = this.host;
      const first = this.series.values().next().value;
      const paneIndex = first && this.def.pane === "own" ? first.getPane().paneIndex() : 0;
      for (const series of this.series.values()) chart.removeSeries(series);
      this.series.clear();
      this.values.clear();
      const pane = paneIndex > 0 ? chart.panes()[paneIndex] : null;
      if (pane && pane.getSeries().length === 0) chart.removePane(paneIndex);
    }

    applyStyles() {
      for (const plot of this.def.plots) {
        const series = this.series.get(plot.key);
        const st = this.styles[plot.key];
        if (!series) continue;
        if (plot.type === "cloud") {
          series.applyOptions({
            visible: st.visible,
            upColor: withAlpha(st.color, CLOUD_ALPHA),
            downColor: withAlpha(st.color2, CLOUD_ALPHA),
          });
        } else {
          series.applyOptions({ visible: st.visible, color: st.color });
        }
      }
    }

    /* Tính lại toàn bộ từ nến hiện có. Đường không được chọn nhận dữ liệu rỗng
     * để không kéo dài trục thời gian. */
    recompute() {
      if (!this.series.size) return;
      const { candles, axis } = this.host.data;
      this.values.clear();
      const out = candles.length ? this.def.compute(candles, this.params) : {};

      for (const plot of this.def.plots) {
        const series = this.series.get(plot.key);
        const offset = plot.offset ? plot.offset(this.params) : 0;
        if (!candles.length || !this.styles[plot.key].visible) {
          series.setData([]);
        } else if (plot.type === "cloud") {
          series.setData(placeCloud(out[plot.upper], out[plot.lower], offset, axis));
        } else {
          const data = placeLine(out[plot.key], offset, axis);
          series.setData(data);
          this.values.set(plot.key, new Map(data.map((d) => [d.time, d.value])));
        }
      }
    }

    legendHtml(time) {
      const lines = this.def.plots.filter((p) => p.type !== "cloud" && this.styles[p.key].visible);
      const digits = this.def.precision ?? 2;
      const parts = lines.map((plot) => {
        const map = this.values.get(plot.key);
        const value = map ? map.get(time) : undefined;
        const name = this.def.plots.length > 1 ? `<span class="muted">${esc(this.plotLabel(plot))}</span> ` : "";
        return `<span class="lg-val">${name}<b style="color:${this.styles[plot.key].color}">${fmt.num(value, digits)}</b></span>`;
      });
      return `<div class="lg-ind"><span class="lg-ind-name">${esc(this.label())}</span>${parts.join("")}</div>`;
    }
  }

  /* ---------- Lưu cấu hình ---------- */

  function loadSaved() {
    try {
      const value = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
      return value && typeof value === "object" ? value : {};
    } catch (_) {
      return {};
    }
  }

  /**
   * create({ chart, LW, select, paramsBar, presets, onChange })
   *   select:    phần tử chứa hộp chọn "Chỉ báo ▾" (các đường gom theo nhóm chỉ báo)
   *   paramsBar: <form> thanh tham số; sửa xong bấm Áp dụng (hoặc Enter) mới vẽ lại
   *   presets:   [{ id, type, enabled, params, colors }] – enabled: chọn sẵn mọi đường của chỉ báo
   *   onChange(): gọi sau khi chọn đường hoặc áp dụng tham số (để vẽ lại chú thích)
   * Trả về { setData(candles, times, res), legend(time), futureBars() }.
   */
  function create({ chart, LW, select, paramsBar, presets, onChange }) {
    const saved = loadSaved();
    const host = { chart, LW, data: { candles: [], axis: makeTimeAxis([], "D") } };
    const instances = presets
      .filter((p) => {
        if (Indicators.get(p.type)) return true;
        console.warn(`Bỏ qua chỉ báo chưa đăng ký: ${p.type}`);
        return false;
      })
      .map((p) => new Instance(host, p, saved[p.id]));
    const byId = (id) => instances.find((i) => i.id === id);
    const paramOf = (inst, key) => inst.def.params.find((p) => p.key === key);

    // Nhóm trong hộp chọn = một định nghĩa chỉ báo (MA gồm SMA 20 và SMA 50), theo thứ tự presets.
    const groups = [];
    for (const inst of instances) {
      let group = groups.find((g) => g.def === inst.def);
      if (!group) groups.push((group = { def: inst.def, instances: [] }));
      group.instances.push(inst);
    }

    function save() {
      try {
        const state = {};
        for (const i of instances) state[i.id] = { params: i.params, styles: i.styles };
        localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
      } catch (_) {
        /* trình duyệt chặn localStorage: chỉ mất phần ghi nhớ */
      }
    }

    /* ---------- Hộp chọn: nhóm chỉ báo → các đường, tích vào đường nào thì vẽ đường đó ---------- */

    select.innerHTML =
      `<button type="button" class="ind-select-btn" aria-haspopup="true" aria-expanded="false">` +
      `Chỉ báo <span class="ind-count"></span><span class="caret" aria-hidden="true">▾</span></button>` +
      `<div class="ind-menu" hidden>` +
      groups
        .map(
          (g, gi) =>
            `<div class="ind-group">` +
            `<label class="ind-group-head"><input type="checkbox" data-group="${gi}"> ${esc(g.def.name)}</label>` +
            g.instances
              .flatMap((inst) =>
                inst.def.plots.map(
                  (plot) =>
                    `<label class="ind-line"><input type="checkbox" data-inst="${esc(inst.id)}" data-plot="${esc(plot.key)}">` +
                    `<span class="swatch"></span><span class="ind-line-label"></span></label>`
                )
              )
              .join("") +
            `</div>`
        )
        .join("") +
      `</div>`;

    const menuBtn = select.querySelector(".ind-select-btn");
    const menu = select.querySelector(".ind-menu");
    const lineBoxes = [...menu.querySelectorAll("[data-plot]")].map((box) => {
      const inst = byId(box.dataset.inst);
      return { box, inst, plot: inst.def.plots.find((p) => p.key === box.dataset.plot) };
    });
    const groupBoxes = [...menu.querySelectorAll("[data-group]")];

    function refreshMenu() {
      for (const { box, inst, plot } of lineBoxes) {
        const st = inst.styles[plot.key];
        const line = box.parentElement;
        box.checked = st.visible;
        line.querySelector(".ind-line-label").textContent = inst.lineLabel(plot);
        line.querySelector(".swatch").style.background =
          plot.type === "cloud"
            ? `linear-gradient(135deg, ${withAlpha(st.color, 0.7)} 50%, ${withAlpha(st.color2, 0.7)} 50%)`
            : st.color;
        line.classList.toggle("cloud", plot.type === "cloud");
      }
      groups.forEach((g, gi) => {
        const items = lineBoxes.filter((x) => g.instances.includes(x.inst));
        const on = items.filter((x) => x.box.checked).length;
        groupBoxes[gi].checked = on === items.length;
        groupBoxes[gi].indeterminate = on > 0 && on < items.length;
      });
      const active = instances.filter((i) => i.enabled).length;
      select.querySelector(".ind-count").textContent = active ? String(active) : "";
    }

    menu.addEventListener("change", (e) => {
      const el = e.target;
      if (el.dataset.group !== undefined) {
        for (const inst of groups[Number(el.dataset.group)].instances) {
          inst.setVisible(inst.def.plots.map((p) => p.key), el.checked);
        }
      } else if (el.dataset.plot) {
        byId(el.dataset.inst).setVisible([el.dataset.plot], el.checked);
      } else {
        return;
      }
      save();
      refresh();
    });

    const setOpen = (open) => {
      menu.hidden = !open;
      menuBtn.setAttribute("aria-expanded", String(open));
      select.classList.toggle("open", open);
    };
    menuBtn.addEventListener("click", () => setOpen(menu.hidden));
    document.addEventListener("pointerdown", (e) => {
      if (!menu.hidden && !select.contains(e.target)) setOpen(false);
    });
    select.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !menu.hidden) {
        setOpen(false);
        menuBtn.focus();
      }
    });

    /* ---------- Thanh tham số: sửa → Áp dụng mới tính lại ---------- */

    let shownIds = null; // các chỉ báo đang có mặt trên thanh tham số
    const drafts = new Map(); // inst.id → { key: chuỗi đang nhập, chưa áp dụng }

    function fieldHtml(inst, p, value) {
      const data = `data-inst="${esc(inst.id)}" data-param="${esc(p.key)}"`;
      let control;
      if (p.type === "select") {
        const opts = p.options
          .map((o) => (typeof o === "object" ? o : { value: o, label: o }))
          .map((o) => `<option value="${esc(o.value)}"${String(o.value) === String(value) ? " selected" : ""}>${esc(o.label)}</option>`)
          .join("");
        control = `<select ${data}>${opts}</select>`;
      } else {
        const attrs = [
          p.min !== undefined ? `min="${p.min}"` : "",
          p.max !== undefined ? `max="${p.max}"` : "",
          `step="${p.type === "int" ? 1 : p.step || "any"}"`,
        ].join(" ");
        control = `<input type="number" inputmode="numeric" ${data} value="${esc(value)}" ${attrs}>`;
      }
      return `<label class="ind-field" title="${esc(p.label)}"><span>${esc(p.short || p.label)}</span>${control}</label>`;
    }

    function renderParams() {
      const active = instances.filter((i) => i.enabled && i.def.params.length);
      shownIds = active.map((i) => i.id).join(",");
      for (const id of [...drafts.keys()]) if (!active.some((i) => i.id === id)) drafts.delete(id);
      paramsBar.hidden = !active.length;
      if (!active.length) {
        paramsBar.innerHTML = "";
        return;
      }
      paramsBar.innerHTML =
        active
          .map((inst) => {
            const many = instances.filter((x) => x.def === inst.def).length > 1;
            const title = many ? inst.label() : inst.def.short || inst.def.name;
            const draft = drafts.get(inst.id) || {};
            const fields = inst.def.params
              .map((p) => fieldHtml(inst, p, p.key in draft ? draft[p.key] : inst.params[p.key]))
              .join("");
            return (
              `<span class="ind-pgroup">` +
              `<span class="ind-pname"><span class="dot" style="background:${inst.mainColor()}"></span>${esc(title)}</span>` +
              fields +
              `<button type="button" class="ind-reset" data-reset="${esc(inst.id)}" title="Điền tham số mặc định"` +
              ` aria-label="Điền tham số mặc định cho ${esc(title)}">↺</button></span>`
            );
          })
          .join("") +
        `<span class="ind-pactions"><span class="ind-pstatus" aria-live="polite"></span>` +
        `<button type="button" data-act="discard">Hủy</button>` +
        `<button type="submit" class="primary">Áp dụng</button></span>`;
      validate();
    }

    /* Đánh dấu ô sai / ô đã sửa; nút Áp dụng chỉ bật khi có thay đổi và mọi ô đều hợp lệ. */
    function validate() {
      let dirty = false;
      let invalid = false;
      drafts.clear();
      for (const el of paramsBar.querySelectorAll("[data-param]")) {
        const inst = byId(el.dataset.inst);
        const p = paramOf(inst, el.dataset.param);
        const result = Indicators.check(p, el.value);
        const changed = !result.ok || result.value !== inst.params[p.key];
        el.classList.toggle("invalid", !result.ok);
        el.classList.toggle("changed", result.ok && changed);
        el.setAttribute("aria-invalid", String(!result.ok));
        if (changed) {
          if (!drafts.has(inst.id)) drafts.set(inst.id, {});
          drafts.get(inst.id)[p.key] = el.value;
          dirty = true;
        }
        if (!result.ok) invalid = true;
      }
      paramsBar.querySelector("[type=submit]").disabled = !dirty || invalid;
      paramsBar.querySelector("[data-act=discard]").disabled = !dirty;
      paramsBar.querySelector(".ind-pstatus").textContent = invalid
        ? "Có ô chưa hợp lệ"
        : dirty
          ? "Chưa áp dụng"
          : "";
      paramsBar.classList.toggle("dirty", dirty);
      paramsBar.classList.toggle("has-invalid", invalid);
    }

    paramsBar.addEventListener("input", validate);
    paramsBar.addEventListener("change", validate);

    paramsBar.addEventListener("submit", (e) => {
      e.preventDefault();
      validate();
      if (paramsBar.querySelector("[type=submit]").disabled) return;
      for (const [id, draft] of drafts) {
        const inst = byId(id);
        const next = { ...inst.params };
        for (const [key, raw] of Object.entries(draft)) next[key] = Indicators.check(paramOf(inst, key), raw).value;
        inst.setParams(next);
      }
      drafts.clear();
      save();
      renderParams();
      refresh();
    });

    paramsBar.addEventListener("click", (e) => {
      const reset = e.target.closest("[data-reset]");
      if (reset) {
        // Chỉ điền giá trị mặc định vào ô; bấm Áp dụng để vẽ lại.
        const defaults = byId(reset.dataset.reset).defaultParams();
        for (const el of paramsBar.querySelectorAll("[data-param]")) {
          if (el.dataset.inst === reset.dataset.reset) el.value = defaults[el.dataset.param];
        }
        validate();
      } else if (e.target.closest("[data-act=discard]")) {
        drafts.clear();
        renderParams();
      }
    });

    function refresh() {
      refreshMenu();
      const ids = instances.filter((i) => i.enabled && i.def.params.length).map((i) => i.id).join(",");
      if (ids !== shownIds) renderParams();
      if (onChange) onChange();
    }

    for (const i of instances) if (i.enabled) i.attach();
    refresh();

    return {
      /* Nạp nến mới (mở trang, đổi khung, đổi loại giá) rồi tính lại mọi chỉ báo đang vẽ.
       * times: thời điểm hiển thị của từng nến (đã cộng múi giờ nếu có). */
      setData(candles, times, res) {
        host.data = { candles, axis: makeTimeAxis(times, res) };
        for (const i of instances) i.recompute();
      },
      legend(time) {
        return instances.filter((i) => i.enabled).map((i) => i.legendHtml(time)).join("");
      },
      futureBars() {
        return Math.max(0, ...instances.map((i) => i.futureBars()));
      },
    };
  }

  root.ChartIndicators = { create, makeTimeAxis, placeLine, placeCloud };
  if (typeof module !== "undefined" && module.exports) module.exports = root.ChartIndicators;
})(globalThis);
