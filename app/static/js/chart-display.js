/* Hiển thị biểu đồ nến: nút ⚙ cạnh nút bảng màu trên thanh công cụ (người dùng yêu cầu 01/01/2027, cùng bố cục với các bảng ⚙ khác).
 * Chỉ đổi cách vẽ (trục, nến, lưới, con trỏ, chú thích, nét chỉ báo), không đổi số liệu hay công thức; áp cho mọi ô của trang.
 * Đổi tới đâu biểu đồ theo ngay tới đó, OK mới nhớ, Hủy thì về như lúc mở. Mỗi mục là một dòng của FIELDS: bảng ⚙, mặc định, kiểm giá trị
 * đều đọc từ đây; chart-cell.js và chart-indicators.js đọc ChartDisplay.now() và nghe sự kiện "chartdisplay".
 * Mặc định phải giữ biểu đồ đúng như khi chưa có file này. Nạp sau chart-background.js, trước chart-cell.js. */
(function (root) {
  "use strict";

  const KEY = "stockboard.chartDisplay";
  const HEX = /^#[0-9a-f]{6}$/i;
  const UP = "#26a69a";
  const DOWN = "#ef5350";
  const CROSS = "#9598a1"; // màu chữ thập mặc định của thư viện
  const SIDES = ["dark", "light"];
  const LINES = [[0, "Nét liền"], [1, "Chấm"], [2, "Nét đứt"], [3, "Nét đứt dài"], [4, "Chấm thưa"]]; // số = LW.LineStyle
  const WIDTHS = [[1, "1 px"], [2, "2 px"], [3, "3 px"], [4, "4 px"]];
  const FILLED = ["candle", "hollow"]; // kiểu vẽ bằng chính series nến

  const on = (key, label, hint, def = true) => ({ key, label, hint, type: "bool", def });
  const num = (key, label, def, min, max, hint) => ({ key, label, hint, type: "int", def, min, max });
  const pick = (key, label, def, options, hint) => ({ key, label, hint, type: "select", def, options });
  const color = (key, label, def, hint) => ({ key, label, hint, type: "color", def });
  // Màu phụ thuộc nền: nhớ riêng cho giao diện tối và sáng, chưa chọn (null) thì theo giao diện.
  const themed = (key, label, hint) => ({ key, label, hint, type: "themed", def: null });
  const when = (field, test) => ({ ...field, when: test }); // chỉ hiện dòng này khi mục liên quan đang bật

  const TABS = [
    { title: "Trục", groups: [
      { title: "Hiện trên biểu đồ", fields: [
        on("priceAxis", "Trục giá"), on("timeAxis", "Trục thời gian"),
        on("axisLine", "Viền trục"), on("ticks", "Vạch nhỏ cạnh số", "Vạch ngắn nối số trên trục với biểu đồ", false),
      ] },
      { title: "Chữ", fields: [num("font", "Cỡ chữ trục (px)", 11, 8, 20), themed("text", "Màu chữ trục")] },
      { title: "Trục giá", fields: [
        pick("mode", "Thang giá", 0, [[0, "Thường"], [1, "Logarit"], [2, "Phần trăm"]],
          "Logarit: cùng % tăng giảm thì cao bằng nhau, hợp khi xem nhiều năm. Phần trăm: tính từ nến đầu tiên đang thấy"),
        num("axisWidth", "Bề rộng tối thiểu (px)", 0, 0, 160, "0: vừa đủ cho số dài nhất. Chia nhiều ô thì đặt cùng một số cho các trục bằng nhau"),
        num("top", "Khoảng trống phía trên (%)", 8, 0, 40), num("bottom", "Khoảng trống phía dưới (%)", 8, 0, 40),
      ] },
      { title: "Khung nhìn", fields: [
        pick("bars", "Số nến khi mở", 0, [[0, "Vừa màn hình"], [60, "60"], [120, "120"], [250, "250"], [500, "500"], [1000, "1.000"]],
          "Số nến đã có lúc mở biểu đồ hoặc bấm ⟲"),
        num("right", "Trống bên phải (nến)", 5, 0, 60, "Khoảng trống sau nến cuối, tính thêm ngoài phần mây và dự phóng"),
      ] },
    ] },
    { title: "Giá", groups: [
      { title: "Kiểu vẽ", fields: [
        pick("kind", "Kiểu biểu đồ", "candle", [["candle", "Nến đặc"], ["hollow", "Nến tăng rỗng"], ["bar", "Thanh OHLC"], ["line", "Đường đóng cửa"], ["area", "Vùng đóng cửa"]]),
        when(color("line", "Màu đường", "#2962ff"), (c) => c.kind === "line" || c.kind === "area"),
        when(pick("lineWidth", "Độ dày đường", 2, WIDTHS), (c) => c.kind === "line" || c.kind === "area"),
      ] },
      { title: "Màu nến", fields: [
        when(color("up", "Tăng", UP), (c) => c.kind !== "line" && c.kind !== "area"),
        when(color("down", "Giảm", DOWN), (c) => c.kind !== "line" && c.kind !== "area"),
        when(on("same", "Viền và râu cùng màu thân"), (c) => FILLED.includes(c.kind)),
        when(on("border", "Viền nến", "Nến tăng rỗng luôn có viền", false), (c) => c.kind === "candle"),
        when(on("wick", "Râu nến"), (c) => FILLED.includes(c.kind)),
        when(color("borderUp", "Viền nến tăng", UP), (c) => !c.same && (c.kind === "hollow" || (c.kind === "candle" && c.border))),
        when(color("borderDown", "Viền nến giảm", DOWN), (c) => !c.same && (c.kind === "hollow" || (c.kind === "candle" && c.border))),
        when(color("wickUp", "Râu nến tăng", UP), (c) => !c.same && c.wick && FILLED.includes(c.kind)),
        when(color("wickDown", "Râu nến giảm", DOWN), (c) => !c.same && c.wick && FILLED.includes(c.kind)),
      ] },
      { title: "Giá hiện tại", fields: [
        on("lastLabel", "Nhãn giá trên trục"), on("lastLine", "Đường ngang ở giá cuối"),
        on("lastName", "Tên mã cạnh nhãn giá", "", false), on("pulse", "Chấm nháy khi khớp lệnh", "Chỉ mã có giá realtime"),
        on("extremes", "Giá cao nhất, thấp nhất", "Hai đường ngang ở giá cao nhất, thấp nhất của đoạn đang thấy", false),
        when(pick("lastStyle", "Kiểu đường giá cuối", 2, LINES), (c) => c.lastLine),
        when(pick("lastWidth", "Độ dày đường giá cuối", 1, WIDTHS), (c) => c.lastLine),
      ] },
    ] },
    { title: "Lưới, con trỏ", groups: [
      { title: "Lưới", fields: [
        on("gridV", "Đường dọc"), on("gridH", "Đường ngang"),
        when(pick("gridStyle", "Kiểu đường lưới", 0, LINES), (c) => c.gridV || c.gridH),
        when(themed("grid", "Màu lưới"), (c) => c.gridV || c.gridH),
      ] },
      { title: "Con trỏ chữ thập", fields: [
        on("crossV", "Đường dọc"), on("crossH", "Đường ngang"), on("crossTime", "Nhãn ngày giờ"), on("crossPrice", "Nhãn giá"),
        pick("crossMode", "Cách bám", 0, [[0, "Tự do"], [1, "Hút vào giá đóng cửa"], [3, "Hút vào O, H, L, C"]]),
        pick("crossStyle", "Kiểu đường", 3, LINES), pick("crossWidth", "Độ dày", 1, WIDTHS), themed("cross", "Màu đường"),
      ] },
    ] },
    { title: "Chú thích", groups: [
      { title: "Góc trên bên trái", fields: [
        on("lgName", "Tên mã, khung"), on("lgOhlc", "Giá O, H, L, C"), on("lgDiff", "Mức thay đổi, %"), on("lgLive", "Nhãn Realtime"),
        on("lgInds", "Tên chỉ báo", "Tắt thì mất các nút ẩn, cài đặt, xóa cạnh tên; bật lại ở đây"),
        on("lgValues", "Luôn hiện số của chỉ báo", "Tắt: rê chuột vào tên mới hiện số", false),
        on("lgBack", "Nền sau chữ", "Giúp đọc được khi chữ đè lên nến"),
        num("lgSize", "Cỡ chữ (px)", 12, 9, 20),
      ] },
      { title: "Chữ chìm", fields: [
        on("mark", "Tên mã in chìm giữa biểu đồ", "", false),
        when(num("markSize", "Cỡ chữ chìm (px)", 64, 20, 160), (c) => c.mark),
        when(num("markInk", "Độ đậm chữ chìm (%)", 8, 2, 40), (c) => c.mark),
      ] },
    ] },
    { title: "Chỉ báo", groups: [
      { title: "Hiện trên biểu đồ", fields: [
        on("indLabels", "Nhãn số ở khung riêng", "Số cuối của RSI, MACD, Khối lượng... trên trục"),
        on("overLabels", "Nhãn giá của đường trên nến", "Số cuối của MA, Ichimoku, Bollinger... trên trục giá; bật nhiều đường thì trục dày chữ", false),
        on("levels", "Mức tham chiếu", "Đường nét đứt 70/30 của RSI, 0 của MACD..."),
      ] },
      { title: "Nét vẽ", fields: [
        pick("thick", "Độ dày mọi đường", 0, [[-1, "Mảnh hơn"], [0, "Như ⚙ từng chỉ báo"], [1, "Đậm hơn"], [2, "Đậm hơn nhiều"]], "Không đổi nét dự phóng"),
        num("cloud", "Độ đậm mây, dải (%)", 100, 0, 300, "100: như ⚙ từng chỉ báo. Không đổi mây dự phóng"),
      ] },
      { title: "Khung chỉ báo", fields: [
        on("resize", "Kéo được vạch ngăn khung"), themed("split", "Màu vạch ngăn"),
      ] },
    ] },
  ];
  const FIELDS = TABS.flatMap((t) => t.groups.flatMap((g) => g.fields));

  const defaults = () => clean(null);

  /* Giá trị hợp lệ của một mục; undefined khi sai (bản lưu hỏng, ô nhập dở). */
  function valid(field, value) {
    if (field.type === "bool") return typeof value === "boolean" ? value : undefined;
    if (field.type === "select") return (field.options.find(([v]) => String(v) === String(value)) || [])[0];
    if (field.type === "int") {
      const n = value === "" || value === null || typeof value === "boolean" ? NaN : Number(value);
      return Number.isInteger(n) && n >= field.min && n <= field.max ? n : undefined;
    }
    return HEX.test(value) ? value.toLowerCase() : undefined;
  }

  /* Bản lưu → đủ mọi mục, mục thiếu hoặc sai về mặc định. Màu theo nền: { dark: {text, ...}, light: {...} }. */
  function clean(raw) {
    const v = raw && typeof raw === "object" ? raw : {};
    const out = { dark: {}, light: {} };
    for (const f of FIELDS) {
      if (f.type === "themed") for (const side of SIDES) out[side][f.key] = valid(f, v[side] && v[side][f.key]) ?? null;
      else out[f.key] = valid(f, v[f.key]) ?? f.def;
    }
    return out;
  }

  const sideOf = (light) => (light ? "light" : "dark");

  /* Màu đang dùng của một mục themed, khi chưa chọn thì là màu của giao diện. base: Theme.chart. */
  function inkOf(cfg, key, base, light) {
    return cfg[sideOf(light)][key] || { text: base.text, grid: base.grid, split: base.border, cross: CROSS }[key];
  }

  /* Cài đặt chung của biểu đồ. gridOn: "Hiện lưới" của nút bảng màu. free: đường dọc không bị khóa (menu chuột phải).
   * Không có lề trục, thang giá, khoảng trống bên phải: đặt lại chúng là nhảy chỗ đang xem nên chart-cell.js chỉ đặt khi đổi. */
  function chart(cfg, base, light, { gridOn = true, free = true } = {}) {
    const ink = (key) => inkOf(cfg, key, base, light);
    const line = { color: gridOn ? ink("grid") : base.grid, style: cfg.gridStyle };
    const cross = { color: ink("cross"), style: cfg.crossStyle, width: cfg.crossWidth };
    return {
      layout: {
        background: { type: "solid", color: base.background }, textColor: ink("text"), fontSize: cfg.font,
        panes: { separatorColor: ink("split"), enableResize: cfg.resize },
      },
      grid: { vertLines: { ...line, visible: gridOn && cfg.gridV }, horzLines: { ...line, visible: gridOn && cfg.gridH } },
      rightPriceScale: { visible: cfg.priceAxis, borderColor: base.border, borderVisible: cfg.axisLine, ticksVisible: cfg.ticks, minimumWidth: cfg.axisWidth },
      timeScale: { visible: cfg.timeAxis, borderColor: base.border, borderVisible: cfg.axisLine, ticksVisible: cfg.ticks },
      crosshair: {
        mode: cfg.crossMode,
        vertLine: { ...cross, visible: free && cfg.crossV, labelVisible: free && cfg.crossTime },
        horzLine: { ...cross, visible: cfg.crossH, labelVisible: cfg.crossPrice },
      },
    };
  }

  const CLEAR = "rgba(0, 0, 0, 0)";

  /* Cài đặt của series nến và của series thay thế (thanh, đường, vùng; null khi vẽ bằng nến).
   * Kiểu khác nến vẫn giữ series nến ở dạng trong suốt: chỉ báo, hình vẽ, con trỏ bám vào nó. rising: nến cuối tăng hay giảm, để
   * nhãn giá có màu (thư viện lấy màu thân nến, mà thân rỗng thì trong suốt). */
  function price(cfg, { name = "", rising = true } = {}) {
    const last = {
      priceLineVisible: cfg.lastLine, priceLineStyle: cfg.lastStyle, priceLineWidth: cfg.lastWidth,
      lastValueVisible: cfg.lastLabel, title: cfg.lastName ? name : "",
    };
    const tone = rising ? cfg.up : cfg.down;
    if (FILLED.includes(cfg.kind)) {
      const hollow = cfg.kind === "hollow";
      const part = (key, body) => (cfg.same ? body : cfg[key]);
      return {
        candle: {
          ...last, upColor: hollow ? CLEAR : cfg.up, downColor: cfg.down, borderVisible: hollow || cfg.border, wickVisible: cfg.wick,
          borderUpColor: part("borderUp", cfg.up), borderDownColor: part("borderDown", cfg.down),
          wickUpColor: part("wickUp", cfg.up), wickDownColor: part("wickDown", cfg.down), priceLineColor: hollow ? tone : "",
        },
        other: null,
      };
    }
    const own = {
      bar: { upColor: cfg.up, downColor: cfg.down, thinBars: false },
      line: { color: cfg.line, lineWidth: cfg.lineWidth, crosshairMarkerVisible: false },
      area: { lineColor: cfg.line, lineWidth: cfg.lineWidth, topColor: cfg.line + "55", bottomColor: cfg.line + "05", crosshairMarkerVisible: false },
    }[cfg.kind];
    return {
      candle: { ...last, title: "", priceLineVisible: false, lastValueVisible: false, upColor: CLEAR, downColor: CLEAR, borderVisible: false, wickVisible: false, priceLineColor: "" },
      other: { kind: cfg.kind, options: { ...last, ...own } },
    };
  }

  /* Phần chú thích đang ẩn hoặc đổi kiểu, cho CSS đọc (data-show của lưới ô). */
  const flags = (cfg) => [
    ...["lgName", "lgOhlc", "lgDiff", "lgLive", "lgInds", "lgBack"].filter((key) => !cfg[key]).map((key) => `no-${key.slice(2).toLowerCase()}`),
    ...(cfg.lgValues ? ["values"] : []),
  ].join(" ");

  const api = { TABS, FIELDS, defaults, valid, clean, chart, price, flags, inkOf, UP, DOWN };
  root.ChartDisplay = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  const grid = document.getElementById("hist-grid");
  const load = (text) => { try { return clean(JSON.parse(text)); } catch (_) { return defaults(); } };
  let cfg = load(localStorage.getItem(KEY));
  api.now = () => cfg;
  const Back = root.ChartBackground;
  const gridOn = () => !Back.gridOn || Back.gridOn();

  function style() {
    if (!grid) return;
    grid.dataset.show = flags(cfg);
    grid.style.setProperty("--lg-size", `${cfg.lgSize}px`);
  }

  function put(next) {
    const before = cfg;
    cfg = next;
    style();
    dispatchEvent(new CustomEvent("chartdisplay", { detail: { before } }));
  }
  style();
  addEventListener("storage", (e) => { if (e.key === KEY && !dlg.open) put(load(e.newValue)); }); // đổi ở cửa sổ khác

  /* ---------- Bảng ⚙ ---------- */

  const dlg = document.createElement("dialog");
  dlg.className = "ind-settings is-wide display-settings";
  dlg.setAttribute("aria-label", "Hiển thị biểu đồ");
  document.body.appendChild(dlg);
  let before = null; // { cfg, grid } lúc mở, để Hủy
  let tab = 0;

  // "Hiện lưới" của nút bảng màu tắt thì cả hai ô lưới ở đây cũng là tắt: một cài đặt, hai chỗ bấm.
  const shown = () => (gridOn() ? cfg : { ...cfg, gridV: false, gridH: false });
  const valueOf = (f, c) => (f.type === "themed" ? inkOf(c, f.key, Theme.chart, Theme.light) : c[f.key]);

  function control(f, c) {
    const data = `data-key="${f.key}" id="cd-${f.key}"`;
    const value = valueOf(f, c);
    if (f.type === "select") return `<select ${data}>${f.options.map(([v, label]) => `<option value="${v}"${v === value ? " selected" : ""}>${esc(label)}</option>`).join("")}</select>`;
    if (f.type === "int") return `<input type="number" inputmode="numeric" ${data} value="${value}" min="${f.min}" max="${f.max}" step="1">`;
    return (f.type === "themed" ? `<button type="button" data-auto="${f.key}">Theo giao diện</button>` : "") + `<input type="color" ${data} value="${value}">`;
  }

  const hintOf = (f) => [f.hint, f.type === "int" ? `Từ ${f.min} tới ${f.max}. Mặc định ${f.def}` : ""].filter(Boolean).join(". ");

  function groupHtml(g, c) {
    const checks = g.fields.filter((f) => f.type === "bool");
    return (
      `<h4 class="is-sub" data-group="${esc(g.title)}">${esc(g.title)}</h4>` +
      (checks.length ? `<div class="is-checks">${checks.map((f) =>
        `<label class="is-check" data-row="${f.key}" title="${esc(hintOf(f))}"><input type="checkbox" data-key="${f.key}"${c[f.key] ? " checked" : ""}> ${esc(f.label)}</label>`).join("")}</div>` : "") +
      g.fields.filter((f) => f.type !== "bool").map((f) =>
        `<div class="is-row" data-row="${f.key}" title="${esc(hintOf(f))}"><label for="cd-${f.key}">${esc(f.label)}</label><span class="is-ctl">${control(f, c)}</span></div>`).join("")
    );
  }

  function render() {
    const c = shown();
    dlg.innerHTML =
      `<form method="dialog" novalidate><div class="is-head"><h3>Hiển thị biểu đồ</h3>` +
      `<button type="button" class="icon-btn" data-act="cancel" aria-label="Đóng"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>` +
      `<div class="is-tabs" role="tablist">${TABS.map((t, k) => `<button type="button" role="tab" data-tab="${k}" aria-selected="${k === tab}">${esc(t.title)}</button>`).join("")}</div>` +
      TABS.map((t, k) => `<div class="is-panel" role="tabpanel" data-panel="${k}"${k === tab ? "" : " hidden"}>${t.groups.map((g) => groupHtml(g, c)).join("")}</div>`).join("") +
      `<div class="is-foot"><button type="button" data-act="defaults">Mặc định</button><span class="is-status" aria-live="polite"></span>` +
      `<button type="button" data-act="cancel">Hủy</button><button type="submit" class="primary">OK</button></div></form>`;
    sync();
  }

  /* Dòng phụ thuộc mục khác: ẩn khi không có tác dụng; nút "Theo giao diện" chỉ có khi đã chọn màu riêng. */
  function sync() {
    const c = shown();
    for (const f of FIELDS) {
      if (f.when) dlg.querySelector(`[data-row="${f.key}"]`).hidden = !f.when(c);
      if (f.type === "themed") dlg.querySelector(`[data-auto="${f.key}"]`).hidden = !c[sideOf(Theme.light)][f.key];
    }
    for (const g of TABS.flatMap((t) => t.groups)) { // cả mục không còn dòng nào thì ẩn luôn tên mục
      dlg.querySelectorAll("[data-group]").forEach((h) => { if (h.dataset.group === g.title && g.fields.every((f) => f.when)) h.hidden = !g.fields.some((f) => f.when(c)); });
    }
    const bad = Boolean(dlg.querySelector("input.invalid"));
    dlg.classList.toggle("has-invalid", bad);
    dlg.querySelector("[type=submit]").disabled = bad;
    dlg.querySelector(".is-status").textContent = bad ? "Có ô chưa hợp lệ" : "";
  }

  function change(key, value) {
    const f = FIELDS.find((x) => x.key === key);
    if (f.type === "themed") {
      const side = sideOf(Theme.light);
      put({ ...cfg, [side]: { ...cfg[side], [key]: value } });
    } else if (key === "gridV" || key === "gridH") {
      const c = { ...shown(), [key]: value };
      const any = c.gridV || c.gridH;
      // Tắt cả hai = tắt "Hiện lưới" ở nút bảng màu, và để sẵn cả hai: bật lại ở nút đó thì lưới hiện đủ.
      cfg = { ...cfg, gridV: any ? c.gridV : true, gridH: any ? c.gridH : true };
      if (Back.setGrid) Back.setGrid(any);
      put(cfg);
    } else put({ ...cfg, [key]: value });
    sync();
  }

  function revert() {
    if (!before) return;
    if (Back.setGrid && gridOn() !== before.grid) Back.setGrid(before.grid);
    if (JSON.stringify(cfg) !== JSON.stringify(before.cfg)) put(before.cfg);
    before = null;
  }

  dlg.addEventListener("input", (e) => {
    const el = e.target.closest("[data-key]");
    if (!el) return;
    const f = FIELDS.find((x) => x.key === el.dataset.key);
    const value = valid(f, f.type === "bool" ? el.checked : el.value);
    el.classList.toggle("invalid", value === undefined);
    if (value === undefined) return sync();
    change(f.key, value);
  });
  dlg.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.tab) {
      tab = Number(b.dataset.tab);
      dlg.querySelectorAll("[data-tab]").forEach((x) => x.setAttribute("aria-selected", String(x === b)));
      dlg.querySelectorAll("[data-panel]").forEach((x) => { x.hidden = x.dataset.panel !== b.dataset.tab; });
    } else if (b.dataset.auto) {
      change(b.dataset.auto, null);
      const f = FIELDS.find((x) => x.key === b.dataset.auto);
      dlg.querySelector(`[data-key="${f.key}"]`).value = valueOf(f, cfg);
    } else if (b.dataset.act === "defaults") {
      if (Back.setGrid && !gridOn()) Back.setGrid(true);
      put(defaults());
      render();
    } else if (b.dataset.act === "cancel") dlg.close();
  });
  dlg.addEventListener("submit", () => {
    before = null;
    try { localStorage.setItem(KEY, JSON.stringify(cfg)); } catch (_) { /* không nhớ được thì vẫn đổi cho lần này */ }
  });
  dlg.addEventListener("close", revert); // Hủy, dấu ×, phím Esc; OK thì before đã bỏ nên giữ nguyên

  document.getElementById("display-gear")?.addEventListener("click", () => {
    before = { cfg, grid: gridOn() };
    render();
    dlg.showModal();
  });
})(globalThis);
