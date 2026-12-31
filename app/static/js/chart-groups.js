/* Danh sách nhóm chỉ báo trên thanh công cụ của biểu đồ, nút ⚙ cạnh nó và bảng cài đặt của nhóm.
 *
 * Nhóm có gì: js/indicators/groups.js. Bật, tắt, lưu: phần "Khối lượng và các nhóm chỉ báo" của js/chart-indicators.js.
 * Từ 28/12/2026 (người dùng yêu cầu) các nhóm gộp vào một nút thả xuống: mỗi dòng một nhóm, dấu ✓ là đang bật, bật được nhiều nhóm;
 * một nút ⚙ chung mở cài đặt của nhóm bấm gần nhất (target). Khối lượng thôi nằm trong danh sách: nó là chỉ báo mặc định, ẩn hiện và
 * cài đặt ở dòng của nó trên biểu đồ như mọi chỉ báo; IndicatorGroups vẫn giữ nhóm đó vì trang backtest dùng chung danh sách.
 * Như thanh công cụ, mọi nút ở đây chỉ tác động đồ thị của ô đang chọn, và mỗi đồ thị nhớ riêng. Riêng thêm, bỏ chỉ báo của nhóm
 * (✕ và dòng "Thêm vào nhóm" ở bảng ⚙) đổi danh sách nhóm cho mọi biểu đồ (IndicatorGroups.add / remove).
 * Dòng "+ Tạo nhóm mới" cuối danh sách tạo một nhóm mới cho mọi biểu đồ (người dùng yêu cầu 24/12/2026) rồi mở ⚙ của nó để thêm chỉ báo.
 * ⚙ của mọi nhóm có ô Tên nhóm, đổi tên ở mọi biểu đồ (nhóm gốc đổi được từ 25/12/2026); nhóm tự tạo có thêm nút xóa nhóm.
 * Danh sách dựng lại mỗi khi danh sách nhóm đổi (IndicatorGroups.CHANGE).
 * Bảng ⚙ nổi trên biểu đồ, không đẩy biểu đồ xuống; vẫn kéo và phóng biểu đồ được khi bảng đang mở.
 * Khi chia màn hình, nút ƒx trên dòng tên mỗi ô mở một menu nhỏ làm cùng các việc đó cho riêng ô ấy (menu). */

(function () {
  "use strict";

  const { TONES, PARTS, groupOf } = IndicatorGroups;
  const FORECAST = IndicatorGroups.item("ichimoku").def;
  // Ẩn hiện một phần của Ichimoku dự phóng mà không phải mở cài đặt; plots: tên plot của chỉ báo đó, đường đầu tiên quyết định nút sáng hay
  // không. tab: đổi cùng lúc mọi đồ thị trong tab đang mở (người dùng yêu cầu 24/12/2026 cho nút Ichimoku), không thì chỉ ô đang chọn.
  // bare: vẫn dùng được khi dự phóng chạy nền (đường đó có trong priceOnly của ichimoku-forecast.js).
  const CHIPS = [
    // Giá: cả phần dự phóng giá, gồm đường Dự đoán AI, dải tím (±0,67σ) và ô Tổng hợp (thay mũi tên giá và vùng vận động trắng 28/12/2026).
    {
      id: "price", plots: ["aiPath", "aiBand", "trustArrow", "outlook"], name: "Giá", line: true, bare: true,
      title: "Ẩn hoặc hiện phần dự phóng giá: đường Dự đoán AI, dải tím, mũi tên trắng uy tín, ô Tổng hợp. Các đường Ichimoku vẫn còn",
    },
    {
      id: "ichimoku", plots: ["forecast", "cloudAhead"], name: "Ichimoku", line: true, dash: true, tab: true,
      title: "Ẩn hoặc hiện phần dự phóng của Tenkan, Kijun, mây, dao găm ở mọi biểu đồ trong tab này. Đường Dự đoán AI vẫn còn",
    },
    { id: "past", plots: ["past"], name: "Dự phóng cũ", bare: true, title: "Vẽ lại các dự phóng đã tính trong quá khứ, để so với giá thật sau đó. Mỗi dự phóng chỉ dùng nến có tới lúc đó" },
  ];
  const chipOf = (id) => CHIPS.find((c) => c.id === id);
  const SECOND = { histogram: [" dương", " âm"] }; // tên hai màu của một phần vẽ, khi chỉ báo không tự đặt (plot.names)

  const START = "ma"; // chỉ báo chọn sẵn ở dòng "Thêm vào nhóm"
  const VOLUME = "volume"; // nhóm Khối lượng: không hiện trong danh sách nhóm, xem đầu file

  /* Các nhóm hiện trong danh sách (mọi nhóm trừ Khối lượng). */
  const shownGroups = () => IndicatorGroups.list().filter((g) => g.id !== VOLUME);

  const meaning = (r) => (r >= 0.7 ? "cùng chiều rõ" : r >= 0.3 ? "cùng chiều vừa" : r > -0.3 ? "gần như không liên quan" : r > -0.7 ? "ngược chiều vừa" : "ngược chiều rõ");
  const shortOf = (ticker) => ticker.split(":").pop();

  /**
   * create({ bar, label, gear, chips, panel, cell, cells, stash, resolve })
   *   bar, panel: chỗ đặt danh sách nhóm và bảng ⚙; label: chữ trên nút thả xuống (tên nhóm đang bật); gear: nút ⚙ chung
   *   chips: chỗ đặt các nút ẩn hiện phần dự phóng (cạnh nút tầm dự phóng)
   *   cell():     ô biểu đồ đang chọn
   *   cells():    các ô đang hiện đồ thị của tab đang mở (nút đồng bộ cả tab)
   *   stash(type, plots, visible): ẩn / hiện các đường đó ở những đồ thị của tab đang mở mà chưa có ô (đang ẩn)
   *   resolve(chữ người dùng gõ) → Promise<"SÀN:MÃ">, không có mã đó thì báo lỗi
   * Trả về { sync(), close(), menu(nút) }. sync: gọi mỗi khi chỉ báo của ô đang chọn đổi, kể cả mỗi lệnh khớp. close: đóng menu của ô
   * hoặc bảng ⚙, false = đang đóng sẵn. menu: mở / đóng menu chỉ báo dưới nút ƒx trên dòng tên của ô đang chọn.
   */
  function create({ bar, label, gear, chips, panel, cell, cells = () => [cell()], stash = () => {}, resolve }) {
    let editing = null; // nhóm đang mở cài đặt
    let recent = []; // id các nhóm theo lần bấm, gần nhất đứng đầu: nút ⚙ chung mở cài đặt của nhóm nào
    let drawn = ""; // bảng ⚙ đang vẽ cho những gì: chưa đổi thì không dựng lại, để ô đang gõ dở còn nguyên
    let table = "";
    let adding = { def: START, params: {} }; // dòng "Thêm vào nhóm": chỉ báo và tham số đang chọn, giữ nguyên khi bảng dựng lại
    const engine = () => cell().indicators;

    let shape = ""; // các nhóm (id, tên) mà danh sách đang vẽ: đổi thì dựng lại
    let buttons = [];

    function drawBar() {
      const all = shownGroups();
      const now = JSON.stringify(all.map(({ id, name }) => [id, name]));
      if (now === shape) return;
      shape = now;
      bar.innerHTML =
        all.map(
          ({ id, name }) =>
            `<button type="button" class="tb-check" data-group="${esc(id)}" aria-pressed="false" title="Bật hoặc tắt cả nhóm trên biểu đồ đang chọn">${esc(name)}</button>`
        ).join("") +
        `<hr><button type="button" class="study-new" data-act="new-group" title="Tạo nhóm chỉ báo mới, ở mọi biểu đồ">+ Tạo nhóm mới</button>`;
      buttons = [...bar.querySelectorAll("[data-group]"), ...chips.querySelectorAll("button")];
    }

    /* Nhóm mà nút ⚙ chung mở: nhóm đang bật bấm gần nhất, rồi nhóm bấm gần nhất, rồi nhóm đang bật đầu tiên, rồi nhóm đầu danh sách. */
    function target() {
      const all = shownGroups().map((g) => g.id);
      const { groups } = engine();
      const known = recent.filter((id) => all.includes(id));
      return known.find((id) => groups.isOn(id)) || known[0] || all.find((id) => groups.isOn(id)) || all[0] || null;
    }

    chips.innerHTML = CHIPS.map(({ id, name, line, dash }) =>
      `<button type="button" class="chip" data-chip="${id}">${line ? `<span class="key${dash ? " dash" : ""}" aria-hidden="true"></span>` : ""}${esc(name)}</button>`).join("");
    drawBar();

    /* ---------- Bảng ⚙ ---------- */

    const attrs = (item, kind, key) => `data-item="${item}" data-${kind}="${esc(key)}"`;
    const field = (name, control) => `<label>${esc(name)}${control}</label>`;
    const choice = (at, options, value) => `<select ${at}>${options.map((o) => `<option${o === value ? " selected" : ""}>${esc(o)}</option>`).join("")}</select>`;
    const number = (at, value, { min, max, type, step }) =>
      `<input type="number" inputmode="decimal" ${at} value="${esc(value)}" min="${min}" max="${max}" step="${type === "int" ? 1 : step || "any"}">`;
    const tint = (at, value) => `<input type="color" ${at} value="${esc(value)}">`;
    const labelOf = (plot, params) => (typeof plot.label === "function" ? plot.label(params) : plot.label);

    const weightOf = (at, value, name) =>
      `<select ${at} aria-label="Độ đậm ${esc(name)}" title="Độ đậm nét">` +
      Object.entries(ChartIndicators.WEIGHTS).map(([level, w]) => `<option value="${level}"${Number(level) === value ? " selected" : ""}>${level} · ${esc(w.name)}</option>`).join("") +
      `</select>`;
    // Nút bỏ mục khỏi nhóm, cho mọi biểu đồ; nhóm Khối lượng không có.
    const dropOf = (key, name) =>
      IndicatorGroups.editable(editing)
        ? `<button type="button" class="set-drop" data-remove="${esc(key)}" aria-label="Bỏ ${esc(name)} khỏi nhóm" title="Bỏ khỏi nhóm này, ở mọi biểu đồ">✕</button>`
        : "";
    // Tên mục: MA kèm số phiên; nhóm có hai mục cùng loại (RSI 14, RSI 21) thì kèm tham số cho khỏi nhầm.
    const nameOf = (def, params, twin) => (def.id === "ma" ? `MA ${params.period}` : twin && def.label ? def.label(params) : def.short || def.name);

    // Tham số của dự phóng không chỉnh ở nhóm: nhóm không vẽ dự phóng, nó có ⚙ riêng cạnh nút Dự phóng.
    const paramsOf = (def) => def.params.filter((p) => !def.forecastParams?.includes(p.key));

    function rowOf(key, group) {
      const { def, params, styles, tone } = engine().groups.look(key);
      const twin = group.items.filter((k) => IndicatorGroups.item(k).def === def.id).length > 1;
      const title = nameOf(def, params, twin);
      const numbers = paramsOf(def).map((p) => {
        const at = attrs(key, "param", p.key);
        if (p.type === "symbol") return field("So với mã", `<input type="text" ${at} value="${esc(shortOf(params[p.key]))}" autocomplete="off" spellcheck="false" placeholder="VCB">`);
        const options = p.type === "select" && p.options.map((o) => (typeof o === "object" ? o.value : o));
        return field(p.label, options ? choice(at, options, params[p.key]) : number(at, params[p.key], p));
      });
      const colors = def.plots.filter((plot) => styles[plot.key].visible && !def.forecastPlots?.includes(plot.key)).flatMap((plot) => {
        const name = labelOf(plot, params);
        const [first, second] = !plot.color2 ? ["", ""] : plot.names ? plot.names.map((n) => ` ${n}`) : SECOND[plot.type] || ["", " (màu 2)"];
        const weight = styles[plot.key].weight ? weightOf(attrs(key, "weight", plot.key), styles[plot.key].weight, name) : "";
        return [
          plot.color ? field(name + first, tint(attrs(key, "color", plot.key), styles[plot.key].color) + weight) : "",
          plot.color2 ? field(name + second, tint(attrs(key, "color2", plot.key), styles[plot.key].color2) + (plot.color ? "" : weight)) : "",
        ];
      });
      const fading = !tone ? [] : [
        field("Cột thấp", choice(attrs(key, "tone", "kind"), TONES, tone.kind)),
        ...(tone.kind === TONES[0]
          ? [field("Trong suốt tối đa (%)", number(attrs(key, "tone", "faint"), tone.faint, { min: 0, max: 100, type: "int" }))]
          : [field("Dương, cột thấp", tint(attrs(key, "tone", "pale"), tone.pale)), field("Âm, cột thấp", tint(attrs(key, "tone", "pale2"), tone.pale2))]),
      ];
      return `<div class="set"><b>${esc(title)}</b>${dropOf(key, title)}${[...numbers, ...fading, ...colors].join("")}</div>`;
    }

    const partOn = (part, styles) => part.keys.some((key) => styles[key].visible);

    function partsRow() {
      const { def, params, styles, project } = engine().groups.look("ichimoku");
      const chips = PARTS.map((part, k) => {
        if (!project && part.keys.every((key) => def.forecastPlots.includes(key))) return ""; // thuộc dự phóng (Khe mây), đang tắt
        const color = ChartIndicators.ink(styles[part.keys[0]].color); // giao diện sáng: màu trắng đổi sang màu chữ
        return `<button type="button" class="chip" data-part="${k}" aria-pressed="${partOn(part, styles)}"><span class="key" style="--c:${esc(color)}" aria-hidden="true"></span>${esc(part.label(params))}</button>`;
      });
      return `<div class="set"><b>Ichimoku</b>${dropOf("ichimoku", "Ichimoku")}${chips.join("")}</div>`;
    }

    /* Dòng cuối bảng ⚙: chọn chỉ báo và tham số rồi thêm vào nhóm, cho mọi biểu đồ. Tham số mã (Tương quan) chọn sau ở dòng của nó. */
    function addRow() {
      const defs = Indicators.list().filter((d) => !d.builtin && !IndicatorGroups.offDef(d.id));
      const def = defs.find((d) => d.id === adding.def) || defs[0];
      if (!def) return ""; // tài khoản bị tắt hiển thị mọi chỉ báo
      const params = Indicators.defaults(def, adding.params);
      const fields = paramsOf(def).filter((p) => p.type !== "symbol").map((p) => {
        const at = `data-add="param" data-key="${esc(p.key)}"`;
        const options = p.type === "select" && p.options.map((o) => (typeof o === "object" ? o.value : o));
        return field(p.label, options ? choice(at, options, params[p.key]) : number(at, params[p.key], p));
      });
      const list = defs.map((d) => `<option value="${esc(d.id)}"${d === def ? " selected" : ""}>${esc(d.name)}</option>`).join("");
      return (
        `<div class="set set-add"><b>Thêm vào nhóm</b><label>Chỉ báo<select data-add="def">${list}</select></label>${fields.join("")}` +
        `<button type="button" data-act="add-item" title="Thêm vào nhóm này, ở mọi biểu đồ">Thêm</button><span class="set-note" role="status"></span></div>`
      );
    }

    /* Bảng tương quan của nhóm 4 (Tương quan): mỗi dòng một mã đem so với mã đang xem. */
    function tableRows() {
      const { groups } = engine();
      const { symbol, period } = groups.look("correlation").params;
      const { ticker } = cell();
      const num = (v) => (v === null ? "—" : v.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
      const rows = groups.pairs.map((pair) => {
        const { now, before, status } = pair === ticker ? { now: null, before: null, status: "chính mã đang xem" } : groups.relate(pair, period);
        return (
          `<tr><td>${esc(shortOf(pair))}</td><td class="num">${num(now)}</td><td class="num">${num(before)}</td>` +
          `<td class="muted">${esc(now === null ? status || "chưa đủ nến" : meaning(now))}</td>` +
          `<td><button type="button" data-show="${esc(pair)}" aria-pressed="${pair === symbol}">Vẽ</button> ` +
          `<button type="button" data-drop="${esc(pair)}" aria-label="Bỏ ${esc(shortOf(pair))} khỏi bảng">Xóa</button></td></tr>`
        );
      });
      return (
        `<thead><tr><th>${esc(shortOf(ticker))} so với</th><th>${period} nến gần nhất</th><th>${period} nến trước đó</th><th>Nghĩa là</th><th></th></tr></thead>` +
        `<tbody>${rows.join("") || `<tr><td colspan="5" class="muted">Chưa có mã nào. Gõ một mã vào ô bên dưới.</td></tr>`}</tbody>`
      );
    }

    const pairsBox = () =>
      `<div class="set-pairs"><table></table><div class="set"><label>Thêm mã để so <input type="text" class="pair-add" autocomplete="off" spellcheck="false" placeholder="VCB"></label>` +
      `<button type="button" data-act="add">Thêm vào bảng</button><span class="set-say" role="status"></span></div>` +
      `<p class="muted">Từ −1 tới 1: gần 1 là đi cùng chiều, gần −1 là ngược chiều, gần 0 là không liên quan. “Vẽ”: đường Tương quan trên biểu đồ theo mã đó.</p></div>`;

    function drawPanel() {
      const group = editing && groupOf(editing);
      panel.hidden = !group;
      if (!group) return void (drawn = table = "");
      const { groups } = engine();
      const { ticker, res, tab } = cell();
      const now = JSON.stringify([editing, group.name, tab, ticker, res, IndicatorGroups.edited(editing), group.items.map((key) => { const { params, styles, tone, project } = groups.look(key); return [key, params, styles, tone, project]; })]);
      if (now !== drawn) {
        drawn = now;
        table = "";
        const held = panel.contains(document.activeElement) && document.activeElement;
        const pick = held && [...held.attributes].filter((a) => a.name.startsWith("data-")).map((a) => `[${a.name}="${CSS.escape(a.value)}"]`).join("");
        const editable = IndicatorGroups.editable(editing);
        const made = IndicatorGroups.isMade(editing);
        panel.innerHTML =
          `<div class="set-head"><b>Cài đặt ${esc(group.name)}</b>` +
          (editable
            ? `<label class="set-name" title="Đổi tên ở mọi biểu đồ">Tên nhóm <input type="text" data-act="rename" value="${esc(group.name)}" maxlength="40" autocomplete="off" spellcheck="false"></label>`
            : "") +
          (made
            ? `<button type="button" data-act="delete-group" title="Xóa nhóm này ở mọi biểu đồ; chỉ báo của nhóm được gỡ khỏi biểu đồ đang bật nhóm">Xóa nhóm</button>`
            : "") +
          `<button type="button" data-act="reset" title="Tham số, màu, độ đậm về mặc định, trên biểu đồ này">Về mặc định</button>` +
          (IndicatorGroups.edited(editing) ? `<button type="button" data-act="restore" title="Bỏ các chỉ báo đã thêm, lấy lại các chỉ báo đã bỏ, ở mọi biểu đồ">Lấy lại danh sách gốc</button>` : "") +
          `<span class="muted">${editable
            ? `Tham số, màu, độ đậm: riêng biểu đồ ${esc(shortOf(ticker))} đang chọn. Thêm, bỏ (✕) chỉ báo: mọi biểu đồ.`
            : `Áp dụng cho biểu đồ ${esc(shortOf(ticker))} đang chọn.`} Chỉ báo có ở nhiều nhóm thì dùng chung một cài đặt.</span>` +
          `<button type="button" class="push" data-act="close">Đóng</button></div>` +
          group.items.map((key) => (key === "ichimoku" ? partsRow() : rowOf(key, group))).join("") +
          (group.items.length ? "" : `<p class="muted">Nhóm chưa có chỉ báo nào.</p>`) +
          (editable ? addRow() : "") +
          (group.items.includes("correlation") ? pairsBox() : "");
        if (pick) panel.querySelector(pick)?.focus(); // bảng vừa dựng lại: trả con trỏ bàn phím về ô cũ
      }
      if (group.items.includes("correlation")) {
        const rows = tableRows();
        if (rows !== table) panel.querySelector("table").innerHTML = table = rows;
      }
    }

    /* ---------- Menu chỉ báo trên dòng tên của từng ô (màn hình chia ô) ----------
     * Cùng việc với hàng nút trên: bật tắt nhóm, mở ⚙ của nhóm, thêm chỉ báo; nhưng bấm ngay trên ô nhỏ, khỏi phải lên thanh trên.
     * Nút của ô đã chọn ô đó trước khi gọi menu(), nên mọi việc ở đây vẫn làm trên ô đang chọn. */

    const card = bar.closest(".hist-card");
    const menuBox = document.createElement("div");
    menuBox.className = "draw-menu cell-menu";
    menuBox.setAttribute("role", "menu");
    menuBox.setAttribute("aria-label", "Chỉ báo của ô này");
    menuBox.hidden = true;
    card.appendChild(menuBox);
    let menuFor = null; // nút đã mở menu

    function menu(anchor) {
      if (menuFor === anchor) return void closeMenu();
      closeMenu();
      menuFor = anchor;
      menuBox.innerHTML =
        shownGroups().map(
          ({ id, name }) =>
            `<div class="cm-row"><button type="button" role="menuitemcheckbox" data-group="${esc(id)}" aria-checked="false">${esc(name)}</button>` +
            `<button type="button" role="menuitem" data-set="${esc(id)}" aria-label="Cài đặt ${esc(name)}" title="Cài đặt tham số và màu">⚙</button></div>`
        ).join("") +
        `<hr><button type="button" role="menuitem" data-act="picker"><span class="fx" aria-hidden="true">ƒx</span> Thêm chỉ báo…</button>`;
      menuBox.hidden = false;
      anchor.setAttribute("aria-expanded", "true");
      syncMenu();
      // Thả xuống dưới nút, mép phải thẳng mép phải nút; ô nằm sát đáy thì lật lên trên.
      const [a, b] = [anchor.getBoundingClientRect(), card.getBoundingClientRect()];
      const { offsetWidth: w, offsetHeight: h } = menuBox;
      menuBox.style.left = `${Math.max(4, Math.min(a.right - b.left - w, b.width - w - 4))}px`;
      const below = a.bottom - b.top + 2;
      menuBox.style.top = `${below + h > b.height && a.top - b.top - h - 2 >= 0 ? a.top - b.top - h - 2 : below}px`;
      menuBox.querySelector("button").focus();
    }

    function closeMenu(focus) {
      if (!menuFor) return false;
      menuBox.hidden = true;
      menuFor.setAttribute("aria-expanded", "false");
      if (focus) menuFor.focus();
      menuFor = null;
      return true;
    }

    function syncMenu() {
      if (!menuFor) return;
      if (!cell().el.contains(menuFor)) return void closeMenu(); // đã chọn ô khác
      const { groups } = engine();
      for (const b of menuBox.querySelectorAll("[data-group]")) b.setAttribute("aria-checked", String(groups.isOn(b.dataset.group)));
    }

    menuBox.addEventListener("click", (e) => {
      const button = e.target.closest("button");
      if (!button) return;
      const { group, set, act } = button.dataset;
      if (group) {
        touch(group);
        engine().groups.toggle(group); // menu để mở, bật tắt tiếp nhóm khác được; dấu ✓ đổi theo sync
      } else if (set) {
        closeMenu();
        touch(set);
        open(set);
      } else if (act === "picker") {
        closeMenu();
        engine().openPicker();
      }
    });
    menuBox.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      e.stopPropagation(); // Esc này chỉ đóng menu, chưa thu nhỏ biểu đồ toàn màn hình
      closeMenu(true);
    });
    document.addEventListener("pointerdown", (e) => {
      if (menuFor && !menuBox.contains(e.target) && !menuFor.contains(e.target)) closeMenu();
    });

    /* Dự phóng mà nút `chip` đọc trạng thái: của ô đang chọn; nút đồng bộ cả tab mà ô này chưa bật dự phóng thì của ô khác. */
    function sourceOf(chip) {
      const running = (indicators) => {
        const found = indicators.find(FORECAST);
        return found && found.project ? found : null;
      };
      const own = running(engine());
      if (own || !chip.tab) return own;
      for (const c of cells()) {
        const found = running(c.indicators);
        if (found) return found;
      }
      return null;
    }

    function sync() {
      syncMenu();
      const { groups } = engine();
      for (const b of buttons) {
        const { group } = b.dataset;
        const chip = !group && chipOf(b.dataset.chip);
        const shown = chip && sourceOf(chip);
        const background = shown && shown.quiet && !chip.bare; // dự phóng chạy nền: phần Ichimoku không vẽ, nút đó không có tác dụng
        const on = group ? groups.isOn(group) : !!shown && !background && shown.styles[chip.plots[0]].visible;
        b.classList.toggle("active", on);
        b.setAttribute("aria-pressed", String(on));
        if (chip) {
          b.disabled = !shown || background;
          b.title = !shown
            ? "Dự phóng đang tắt: bấm số phiên ở mục Dự phóng để bật"
            : background ? "Ichimoku đang chạy nền, chỉ hiện mũi tên giá: bật một nhóm có Ichimoku (Nhóm 1, 2, 4) để hiện các đường" : chip.title;
        }
      }
      syncHead();
      drawPanel();
    }

    /* Chữ trên nút thả xuống: tên nhóm đang bật (nhiều nhóm thì nhóm đầu kèm "+ số nhóm còn lại"); nút ⚙ ghi nhóm nó sẽ mở. */
    function syncHead() {
      const { groups } = engine();
      const on = shownGroups().filter((g) => groups.isOn(g.id));
      const text = !on.length ? "Nhóm chỉ báo" : on.length === 1 ? on[0].name : `${on[0].name} +${on.length - 1}`;
      if (label.textContent !== text) label.textContent = text;
      const drop = label.closest("button");
      drop.title = on.length ? `Đang bật: ${on.map((g) => g.name).join(", ")}` : "Nhóm chỉ báo: chưa bật nhóm nào";
      const id = target();
      const name = id ? groupOf(id).name : "";
      gear.disabled = !id;
      gear.title = name ? `Cài đặt ${name}: tham số, màu, thêm bỏ chỉ báo` : "Cài đặt nhóm chỉ báo";
      gear.setAttribute("aria-label", gear.title);
      gear.setAttribute("aria-expanded", String(!!editing));
    }

    /* Bật / tắt một nút phần dự phóng: ở ô đang chọn, hoặc ở mọi đồ thị trong tab nếu là nút đồng bộ cả tab. */
    function flip(chip) {
      const shown = sourceOf(chip);
      if (!shown) return;
      const visible = !shown.styles[chip.plots[0]].visible;
      if (!chip.tab) return engine().show(FORECAST, chip.plots, visible);
      for (const c of cells()) c.indicators.show(FORECAST, chip.plots, visible); // ô chưa bật dự phóng thì show() bỏ qua
      stash(FORECAST, chip.plots, visible);
      sync(); // ô khác đổi thì không gọi sync hộ
    }

    function open(id) {
      editing = id;
      sync();
    }

    function close() {
      if (closeMenu(true)) return true;
      if (!editing) return false;
      open(null);
      gear.focus();
      return true;
    }

    /* Nhóm vừa được bấm (bật tắt, mở cài đặt, vừa tạo) đứng đầu hàng chờ của nút ⚙ chung. */
    const touch = (id) => { recent = [id, ...recent.filter((x) => x !== id)]; };

    /* ---------- Bấm, gõ ---------- */

    const press = (e) => {
      const { group, chip, act } = (e.target.closest("button") || e.target).dataset;
      if (group) {
        touch(group);
        engine().groups.toggle(group); // đổi xong ô tự gọi sync
      } else if (chip) flip(chipOf(chip));
      else if (act === "new-group") {
        const id = IndicatorGroups.createGroup(); // danh sách đã dựng lại khi nghe CHANGE; nhóm mới chưa có gì, mở ⚙ để thêm chỉ báo
        touch(id);
        open(id);
        panel.querySelector('[data-act="rename"]')?.select();
      }
    };
    bar.addEventListener("click", press);
    chips.addEventListener("click", press);
    // ⚙ chung: mở cài đặt nhóm bấm gần nhất; đang mở thì đóng.
    gear.addEventListener("click", () => open(editing ? null : target()));

    const invalid = (input, why) => {
      input.setAttribute("aria-invalid", String(!!why));
      input.title = why;
    };

    /* Mã người dùng gõ → thêm vào bảng tương quan nếu chưa có. Trả mã đầy đủ, hoặc null và nói lý do. */
    async function addPair(input, say) {
      const at = cell();
      const { tab } = at;
      say("đang tìm…");
      try {
        const symbol = await resolve(input.value);
        if (cell() !== at || at.tab !== tab) return null; // đã sang biểu đồ khác trong lúc tìm
        if (symbol === at.ticker) throw new Error("Đó là chính mã đang xem.");
        const { groups } = engine();
        if (!groups.pairs.includes(symbol)) groups.setPairs([...groups.pairs, symbol]);
        invalid(input, "");
        say("");
        return symbol;
      } catch (err) {
        invalid(input, err.message);
        say(err.message);
        return null;
      }
    }

    const say = (text) => { const el = panel.querySelector(".set-say"); if (el) el.textContent = text; };
    async function addTyped() {
      const input = panel.querySelector(".pair-add");
      if (await addPair(input, say)) input.value = "";
    }

    /* Thêm chỉ báo đang chọn ở dòng cuối vào nhóm đang mở. Mọi ô nghe sự kiện IndicatorGroups.CHANGE rồi tự vẽ thêm, bảng tự dựng lại. */
    function addItem() {
      const note = panel.querySelector(".set-add .set-note");
      if (panel.querySelector('.set-add [aria-invalid="true"]')) return void (note.textContent = "Sửa ô tham số đang báo đỏ trước đã.");
      if (!IndicatorGroups.add(editing, adding.def, adding.params)) note.textContent = "Nhóm đã có chỉ báo này với đúng tham số đó.";
    }

    const showParts = (parts, visible) =>
      engine().groups.edit("ichimoku", { styles: Object.fromEntries(parts.flatMap((part) => part.keys).map((key) => [key, { visible }])) });

    panel.addEventListener("click", (e) => {
      const button = e.target.closest("button");
      if (!button) return;
      const { act, part, show, drop, remove } = button.dataset;
      const { groups } = engine();
      if (act === "close") close();
      else if (act === "add") addTyped();
      else if (act === "add-item") addItem();
      else if (act === "restore") IndicatorGroups.restore(editing);
      else if (act === "delete-group") {
        if (confirm(`Xóa ${groupOf(editing).name} ở mọi biểu đồ? Chỉ báo của nhóm này sẽ được gỡ khỏi các biểu đồ đang bật nó.`)) {
          IndicatorGroups.deleteGroup(editing); // bảng ⚙ đóng khi nghe CHANGE
          gear.focus();
        }
      }
      else if (remove) IndicatorGroups.remove(editing, remove);
      else if (act === "reset") {
        for (const key of groupOf(editing).items) {
          if (key === "ichimoku") showParts(PARTS, true); // chỉ các phần có trong bảng này; tầm dự phóng, màu là lựa chọn ở chỗ khác
          else groups.reset(key);
        }
      } else if (part) showParts([PARTS[part]], !partOn(PARTS[part], groups.look("ichimoku").styles));
      else if (show) groups.edit("correlation", { params: { symbol: show } });
      else if (drop) groups.setPairs(groups.pairs.filter((pair) => pair !== drop));
    });

    panel.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && e.target.matches(".pair-add")) addTyped();
    });

    /* Ô của dòng "Thêm vào nhóm": đổi chỉ báo thì dựng lại riêng dòng đó; tham số sai thì báo đỏ, chưa thêm được. */
    function changeAdding(input) {
      if (input.dataset.add === "def") {
        adding = { def: input.value, params: {} };
        panel.querySelector(".set-add").outerHTML = addRow();
        return panel.querySelector('.set-add [data-add="def"]').focus();
      }
      const spec = Indicators.get(adding.def).params.find((p) => p.key === input.dataset.key);
      const { ok, value } = Indicators.check(spec, input.value);
      invalid(input, ok ? "" : `Cần số từ ${fmt.num(spec.min, 4)} tới ${fmt.num(spec.max, 4)}`);
      if (ok) adding.params = { ...adding.params, [spec.key]: value };
      panel.querySelector(".set-add .set-note").textContent = "";
    }

    panel.addEventListener("change", async (e) => {
      const input = e.target;
      const { item, param, color, color2, tone, weight } = input.dataset;
      if (input.dataset.add) return changeAdding(input);
      if (input.dataset.act === "rename") {
        if (!IndicatorGroups.renameGroup(editing, input.value)) input.value = groupOf(editing).name; // tên trống: giữ tên cũ
        return;
      }
      if (!item) return;
      const { groups } = engine();
      if (color || color2) return groups.edit(item, { styles: { [color || color2]: { [color ? "color" : "color2"]: input.value } } });
      if (weight) return groups.edit(item, { styles: { [weight]: { weight: Number(input.value) } } });
      const spec = tone === "faint" ? { type: "int", min: 0, max: 100 } : param && groups.look(item).def.params.find((p) => p.key === param);
      if (!spec) return groups.edit(item, { tone: { [tone]: input.value } }); // kiểu làm nhạt, gam nhạt: chỉ chọn được giá trị đúng
      if (spec.type === "symbol") {
        const symbol = await addPair(input, say);
        if (symbol) engine().groups.edit(item, { params: { [param]: symbol } });
        return;
      }
      const { ok, value } = Indicators.check(spec, input.value);
      invalid(input, ok ? "" : `Cần số từ ${fmt.num(spec.min, 4)} tới ${fmt.num(spec.max, 4)}`);
      if (ok) groups.edit(item, tone ? { tone: { [tone]: value } } : { params: { [param]: value } }); // chưa đúng thì giữ số cũ
    });

    // Nhóm vừa thêm bỏ chỉ báo, vừa tạo, đổi tên, xóa (ở đây hay cửa sổ khác): dựng lại danh sách, bảng ⚙ đang mở; nhóm đang mở đã xóa thì đóng.
    addEventListener(IndicatorGroups.CHANGE, () => {
      drawBar();
      if (editing && !groupOf(editing)) editing = null;
      sync();
    });

    return { sync, close, menu };
  }

  window.ChartGroups = { create };
})();
