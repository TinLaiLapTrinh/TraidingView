/* Trang Bộ lọc: dựng bộ lọc nhiều điều kiện (ba nhóm Kỹ thuật, Cơ bản, Dòng tiền, và tab Nhóm chỉ báo) rồi lọc toàn thị trường trên server.
 *
 * Danh mục tiêu chí, bộ lọc mẫu: /api/filter/catalog (services/filter_criteria.py). Lọc: POST /api/filter/run (services/filters.py).
 * Bộ lọc đang dựng nằm trên URL (?q=<JSON>, ?preset=<id>, ?saved=<id>) để gửi link được.
 *
 * Bộ lọc đã lưu (người dùng yêu cầu 26/12/2026): trên server, /api/filters/saved (services/saved_filters.py), đánh số theo thứ tự,
 * tên mặc định "Bộ lọc N", đổi tên được như nhóm chỉ báo; xem và sửa trong popup bảng nhỏ (#fl-dlg). Cột Tín hiệu / Danh mục chọn
 * bộ lọc mà trang Tín hiệu (lọc thêm ứng viên điểm mua) và trang Quản lý danh mục (đánh dấu mã đạt) dùng. Bộ lọc cũ lưu trong
 * trình duyệt (localStorage OLD_KEY) được chuyển lên server một lần rồi xóa khỏi trình duyệt.
 *
 * Tab Nhóm chỉ báo: đọc các nhóm người dùng cài trên biểu đồ (indicators/groups.js, kể cả phần đã sửa và nhóm tự tạo trong
 * localStorage), mỗi chỉ báo hiện các tiêu chí của nó theo bảng `indicators` của danh mục; bấm thêm thì điền sẵn tham số của chỉ báo.
 */
(function () {
  "use strict";

  const OLD_KEY = "stockboard.filters.saved"; // bộ lọc lưu trong trình duyệt trước 26/12/2026
  const DEFAULT_PRESET = "bt_leader"; // mở trang lần đầu (URL trống) thì lọc sẵn mẫu này
  const TAGS = { technical: "Kỹ thuật", fundamental: "Cơ bản", flow: "Dòng tiền" };
  const GROUP_TAB = "indgroups";
  // Tên hiển thị của chỉ báo biểu đồ (id đăng ký trong static/js/indicators/) ở tab Nhóm chỉ báo; thiếu thì hiện id.
  const DEF_NAMES = {
    volume: "Khối lượng", "ichimoku-forecast": "Ichimoku", rsi: "RSI", mfi: "MFI", macd: "MACD",
    bollinger: "Bollinger Bands", vpvr: "VPVR", dmi: "DMI (ADX)", aroon: "Aroon", correlation: "Tương quan", ma: "MA",
    supertrend: "SuperTrend", rvgi: "RVGI", vortex: "Vortex", psy: "PSY", ulcer: "Ulcer Index", bachtuoc: "Bạch tuộc",
    smc: "SMC (CHoCH, BOS, OB)", fibonacci: "Fibonacci",
  };

  const $ = (id) => document.getElementById(id);
  const el = {
    preset: $("fl-preset"), presetDesc: $("fl-preset-desc"), openSaved: $("fl-open-saved"), savedCount: $("fl-saved-count"),
    save: $("fl-save"), clear: $("fl-clear"), current: $("fl-current"), tabs: $("fl-tabs"), search: $("fl-search"), list: $("fl-list"),
    conds: $("fl-conds"), logic: $("fl-logic"), minWrap: $("fl-min-wrap"), min: $("fl-min"), exchanges: $("fl-exchanges"),
    sector: $("fl-sector"), live: $("fl-live"), run: $("fl-run"), status: $("f-status"), error: $("f-error"), warn: $("f-warn"),
    head: $("f-head"), rows: $("f-rows"),
    dlg: $("fl-dlg"), dlgClose: $("fl-dlg-close"), dlgCount: $("fl-dlg-count"), savedRows: $("fl-saved-rows"), saveNew: $("fl-save-new"),
  };

  let catalog = null;
  const byId = {};
  let state = { name: "", conditions: [], logic: "all", min_match: 1, exchanges: [], groups: [] };
  let presetId = null; // mẫu đang mở, chưa sửa gì
  let savedId = null; // bộ lọc đã lưu đang mở (nút Lưu ghi vào đây)
  let dirty = false; // đã sửa so với bộ lọc đã lưu đang mở
  let saved = { items: [], uses: {}, max: 30, functions: {} };
  let renaming = null; // id bộ lọc đang sửa tên trong popup
  let tab = "technical";
  let seq = 0;
  let result = null;
  let sort = { key: null, asc: false };

  const fold = (s) => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/gi, "d").toLowerCase();
  const toast = (msg) => window.SignalWatch && SignalWatch.toast(msg);

  async function send(method, path, body) {
    const res = await fetch(`/api/${path}`, {
      method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body),
    });
    let data = null;
    try { data = await res.json(); } catch (_) { /* không phải JSON */ }
    if (!res.ok) {
      const err = new Error((data && data.error) || `Lỗi ${res.status}`);
      err.status = res.status;
      throw err;
    }
    return data;
  }

  function showErr(msg) {
    el.error.textContent = msg || "";
    el.error.hidden = !msg;
  }

  /* ---------- Nhóm chỉ báo của biểu đồ ----------
   * Đọc thẳng bản lưu của groups.js (IndicatorGroups.list() cần cả bộ đăng ký chỉ báo của biểu đồ, trang này không nạp).
   * Cùng cách đọc với readCustom: nhóm gốc lấy danh sách đã sửa nếu có, tên đã đổi nếu có; sau đó các nhóm tự tạo. */
  function chartGroups() {
    const G = window.IndicatorGroups;
    if (!G) return [];
    let mine = null;
    try { mine = JSON.parse(localStorage.getItem(G.CUSTOM_KEY) || "null"); } catch (_) { /* hỏng: như chưa sửa */ }
    const obj = (v) => (v && typeof v === "object" && !Array.isArray(v) ? v : {});
    const own = obj(mine && mine.items);
    const item = (key) => {
      if (Object.hasOwn(G.ITEMS, key)) return G.ITEMS[key];
      const x = obj(own[key]);
      return typeof x.def === "string" ? { def: x.def, params: obj(x.params) } : null;
    };
    const list = G.GROUPS.map((g) => {
      const edited = obj(mine && mine.groups)[g.id];
      return { id: g.id, name: obj(mine && mine.names)[g.id] || g.name, items: Array.isArray(edited) ? edited : g.items };
    });
    for (const m of Array.isArray(mine && mine.made) ? mine.made : []) {
      if (m && typeof m.id === "string") list.push({ id: m.id, name: m.name || "Nhóm mới", items: Array.isArray(m.items) ? m.items : [] });
    }
    return list.map((g) => ({ ...g, items: [...new Set(g.items)].map((key) => ({ key, ...item(key) })).filter((x) => x.def) }));
  }

  function itemLabel(it) {
    const p = it.params || {};
    if (it.def === "ma") return `${p.type || "SMA"} ${p.period || ""}`.trim();
    const name = DEF_NAMES[it.def] || it.def;
    return isNum(p.period) ? `${name} ${p.period}` : name;
  }

  /* Tham số điền sẵn khi thêm tiêu chí từ một chỉ báo của nhóm (MA 200 -> n = 200), theo bảng indicators của danh mục. */
  function itemParams(it, cid) {
    const map = ((catalog.indicators[it.def] || []).find(([id]) => id === cid) || [])[1] || {};
    const out = {};
    for (const [from, to] of Object.entries(map)) if (it.params && it.params[from] !== undefined) out[to] = it.params[from];
    return out;
  }

  /* ---------- Danh mục tiêu chí (cột trái) ---------- */
  function renderTabs() {
    const tabs = [...catalog.groups.map((g) => [g.id, g.name, catalog.criteria.filter((c) => c.group === g.id).length]),
      [GROUP_TAB, "Nhóm chỉ báo", chartGroups().length]];
    el.tabs.innerHTML = tabs.map(([id, name, n]) =>
      `<button type="button" role="tab" class="fl-tab${id === tab ? " active" : ""}" aria-selected="${id === tab}" data-tab="${id}">` +
      `${esc(name)} <span class="muted">${n}</span></button>`).join("");
  }

  const itemButton = (c, extra = "") =>
    `<button type="button" class="fl-item" data-add="${esc(c.id)}" ${extra} title="${esc(c.desc)}">` +
    `<span class="fl-plus" aria-hidden="true">+</span><span>${esc(c.label)}</span>` +
    `${c.needs === "live" ? '<span class="fl-pill">trong phiên</span>' : ""}</button>`;

  function renderGroupTab() {
    const html = [];
    for (const g of chartGroups()) {
      const rows = g.items.map((it, k) => {
        const ids = (catalog.indicators[it.def] || []).map(([cid]) => cid).filter((cid) => byId[cid]);
        if (!ids.length) return "";
        return `<div class="fl-ind"><div class="fl-ind-name">${esc(itemLabel(it))}</div>` +
          ids.map((cid) => itemButton(byId[cid], `data-group="${esc(g.id)}" data-item="${k}"`)).join("") + "</div>";
      }).join("");
      html.push(`<div class="fl-sec"><h4>${esc(g.name)}</h4>${rows || '<p class="muted fl-empty">Nhóm chưa có chỉ báo lọc được.</p>'}</div>`);
    }
    el.list.innerHTML = html.join("") ||
      '<p class="muted fl-empty">Chưa đọc được nhóm chỉ báo của biểu đồ (mở trang biểu đồ một lần để tạo nhóm).</p>';
  }

  function renderList() {
    const q = fold(el.search.value.trim());
    if (!q && tab === GROUP_TAB) return renderGroupTab();
    const html = [];
    for (const g of catalog.groups) {
      if (!q && g.id !== tab) continue;
      for (const sec of g.sections) {
        const items = catalog.criteria.filter((c) => c.group === g.id && c.section === sec.id &&
          (!q || fold(`${c.label} ${c.desc} ${c.id}`).includes(q)));
        if (!items.length) continue;
        html.push(`<div class="fl-sec"><h4>${q ? `${esc(g.name)} · ` : ""}${esc(sec.name)}</h4>` + items.map((c) => itemButton(c)).join("") + "</div>");
      }
    }
    el.list.innerHTML = html.join("") || '<p class="muted fl-empty">Không có tiêu chí khớp từ khóa.</p>';
  }

  /* ---------- Điều kiện đang dựng ---------- */
  function addCond(id, params, required) {
    const c = byId[id];
    if (!c) return false;
    if (state.conditions.length >= catalog.limits.conditions) {
      showErr(`Tối đa ${catalog.limits.conditions} điều kiện`);
      return false;
    }
    const clean = {};
    for (const p of c.params) {
      let v = params && Object.hasOwn(params, p.key) ? params[p.key] : p.default;
      if (p.type === "choice" && !p.options.some((o) => o.value === v)) v = p.default;
      else if (p.type !== "choice" && isNum(v)) v = Math.min(p.max ?? v, Math.max(p.min ?? v, v));
      clean[p.key] = v;
    }
    state.conditions.push({ id, params: clean, required: !!required });
    return true;
  }

  function paramInput(p, value, i) {
    const attrs = `data-i="${i}" data-key="${esc(p.key)}"`;
    if (p.type === "choice") {
      return `<select ${attrs}>${p.options.map((o) =>
        `<option value="${esc(o.value)}"${o.value === value ? " selected" : ""}>${esc(o.label)}</option>`).join("")}</select>`;
    }
    // Ô chữ tự chèn dấu chấm ngăn nghìn khi gõ (common.js, vnNum): ô type="number" không hiện được 500.000.
    const range = isNum(p.min) && isNum(p.max) ? ` title="Từ ${fmt.num(p.min, 4)} tới ${fmt.num(p.max, 4)}"` : "";
    return `<input type="text" class="fl-num" ${attrs} inputmode="decimal" data-num="${p.type === "int" ? "int" : ""}"${range}` +
      ` value="${esc(vnNum.input(value))}"${p.optional ? ' placeholder="bỏ trống"' : ""}>`;
  }

  const advChanged = (c, cond) => c.params.filter((p) => p.advanced && cond.params[p.key] !== p.default).length;
  const paramLabel = (p, cond, i) =>
    `<label class="fl-param"><span>${esc(p.label)}</span>${paramInput(p, cond.params[p.key], i)}</label>`;

  /* Tham số thường hiện ngay; ngưỡng tùy chỉnh (advanced, như các ngưỡng ATR của Ichimoku Trịnh Phát) gói trong ô thu gọn để thẻ
   * điều kiện không dài cả chục ô. Ô tự mở khi có ngưỡng đã đổi khỏi mặc định, để người dùng thấy bộ lọc đang khác bản gốc. */
  function paramsHtml(c, cond, i) {
    const basic = c.params.filter((p) => !p.advanced);
    const adv = c.params.filter((p) => p.advanced);
    let html = basic.length ? `<div class="fl-params">${basic.map((p) => paramLabel(p, cond, i)).join("")}</div>` : "";
    if (adv.length) {
      const changed = advChanged(c, cond);
      html += `<details class="fl-adv"${changed ? " open" : ""}><summary>Tùy chỉnh ngưỡng (${adv.length})` +
        ` <span class="fl-dirty" data-adv="${i}"${changed ? "" : " hidden"}>đã đổi ${changed}</span></summary>` +
        `<div class="fl-params">${adv.map((p) => paramLabel(p, cond, i)).join("")}</div>` +
        `<button type="button" class="fl-adv-reset" data-reset="${i}">Về mặc định</button></details>`;
    }
    return html;
  }

  function renderConds() {
    if (!state.conditions.length) {
      el.conds.innerHTML = '<p class="muted fl-empty">Chưa có điều kiện. Bấm một tiêu chí ở cột trái, chọn một bộ lọc mẫu, hoặc mở bộ lọc đã lưu.</p>';
      return;
    }
    const showReq = state.logic !== "all";
    el.conds.innerHTML = state.conditions.map((cond, i) => {
      const c = byId[cond.id];
      return `<div class="fl-cond" data-group="${c.group}">` +
        `<div class="fl-cond-head"><span class="fl-num-badge">${i + 1}</span><span class="fl-tag ${c.group}">${TAGS[c.group]}</span>` +
        `<strong title="${esc(c.desc)}">${esc(c.label)}</strong>` +
        (showReq ? `<label class="fl-req" title="Mã phải đạt điều kiện này dù chọn 'ít nhất K'"><input type="checkbox" data-req="${i}"${cond.required ? " checked" : ""}> Bắt buộc</label>` : "") +
        `<button type="button" class="fl-x" data-del="${i}" aria-label="Bỏ điều kiện ${esc(c.label)}">✕</button></div>` +
        paramsHtml(c, cond, i) +
        `<p class="fl-desc muted">${esc(c.desc)}</p></div>`;
    }).join("");
  }

  function renderOptions() {
    el.logic.value = state.logic;
    el.minWrap.hidden = state.logic !== "min";
    el.min.max = String(Math.max(1, state.conditions.length));
    el.min.value = String(state.min_match || 1);
    el.exchanges.innerHTML = catalog.exchanges.map((x) =>
      `<button type="button" class="chip${state.exchanges.includes(x) ? " active" : ""}" data-ex="${x}" aria-pressed="${state.exchanges.includes(x)}">${x}</button>`).join("");
    el.sector.value = state.groups[0] || "";
  }

  function renderCurrent() {
    const it = saved.items.find((x) => x.id === savedId);
    el.current.hidden = !it;
    if (it) el.current.innerHTML = `Đang mở: <strong>${it.no}. ${esc(it.name)}</strong>${dirty ? ' <span class="fl-dirty">đã sửa, chưa lưu</span>' : ""}`;
    el.save.textContent = it ? `Lưu vào ${it.no}.` : "Lưu";
  }

  function renderAll() {
    renderConds();
    renderOptions();
    renderCurrent();
  }

  function edited() {
    presetId = null;
    el.preset.value = "";
    el.presetDesc.textContent = "";
    if (savedId !== null) dirty = true;
    renderCurrent();
  }

  /* ---------- Spec, URL ---------- */
  function spec() {
    return {
      name: state.name, logic: state.logic, min_match: state.min_match, exchanges: state.exchanges, groups: state.groups,
      conditions: state.conditions.map((c) => ({ id: c.id, params: c.params, ...(c.required ? { required: true } : {}) })),
    };
  }

  function load(s, name) {
    state = {
      name: name || s.name || "", conditions: [], logic: ["all", "any", "min"].includes(s.logic) ? s.logic : "all",
      min_match: Number(s.min_match) || 1, exchanges: Array.isArray(s.exchanges) && s.exchanges.length ? s.exchanges.filter((x) => catalog.exchanges.includes(x)) : [...catalog.exchanges],
      groups: Array.isArray(s.groups) ? s.groups.filter((g) => catalog.sectors.includes(g)).slice(0, 1) : [],
    };
    for (const c of Array.isArray(s.conditions) ? s.conditions : []) addCond(c.id, c.params, c.required);
    renderAll();
  }

  function setUrl() {
    const url = new URL(location.href);
    url.search = "";
    if (presetId) url.searchParams.set("preset", presetId);
    else {
      if (savedId !== null) url.searchParams.set("saved", String(savedId));
      if (state.conditions.length && (savedId === null || dirty)) url.searchParams.set("q", JSON.stringify(spec()));
    }
    history.replaceState(null, "", url);
  }

  function fromUrl() {
    const qs = new URLSearchParams(location.search);
    const p = qs.get("preset");
    if (p && catalog.presets.some((x) => x.id === p)) return { preset: p };
    const out = {};
    const sid = Number(qs.get("saved"));
    if (Number.isInteger(sid) && sid > 0) out.saved = sid;
    try {
      const s = JSON.parse(qs.get("q") || "null");
      if (s && typeof s === "object") out.spec = s;
    } catch (_) { /* URL hỏng: như chưa có */ }
    return out.saved || out.spec ? out : null;
  }

  /* Kết quả đo trên quá khứ của mẫu (BACKTEST trong filter_criteria.py). Giai đoạn sau không dùng để chọn bộ lọc nên đáng tin hơn. */
  function measured(rows) {
    const note = (text) => `<span class="fl-bt-none">${text}</span>`;
    if (!rows) return note("Chưa đo được trên quá khứ (cần số cơ bản, khối ngoại hoặc giá trong phiên của ngày cũ).");
    const n = (v, d = 2) => Number(v).toLocaleString("vi-VN", { minimumFractionDigits: d, maximumFractionDigits: d });
    const last = rows[rows.length - 1];
    return `<span class="fl-bt" title="Mua giá mở cửa phiên sau, bán khi đóng cửa lỗ 4% hoặc dưới MA20, đã trừ phí 0,35%. Mỗi số là bình quân một lệnh.">` +
      rows.map((r) => `<span>${esc(r.period)}: <b class="${r.avg > 0 ? "up" : "down"}">${r.avg > 0 ? "+" : ""}${n(r.avg)}%</b>/lệnh, ` +
        `${n(r.win, 0)}% lệnh lời, lời/lỗ ${n(r.pf)}, ${n(r.trades, 0)} lệnh</span>`).join("") + `</span>` +
      (last.avg <= 0 ? note(`Mẫu này lỗ ở ${esc(last.period)} sau phí: chỉ nên dùng để tìm mã xem thêm.`) : "");
  }

  function usePreset(id) {
    const p = catalog.presets.find((x) => x.id === id);
    if (!p) return false;
    load(JSON.parse(JSON.stringify(p.spec)), p.name);
    presetId = id;
    savedId = null;
    dirty = false;
    el.preset.value = id;
    el.presetDesc.innerHTML = esc(p.desc) + measured(p.backtest);
    renderCurrent();
    return true;
  }

  function openSaved(id, runNow = true) {
    const it = saved.items.find((x) => x.id === id);
    if (!it) return false;
    load(JSON.parse(JSON.stringify(it.spec)), it.name);
    presetId = null;
    el.preset.value = "";
    el.presetDesc.textContent = it.text;
    savedId = id;
    dirty = false;
    renderCurrent();
    if (runNow) run();
    return true;
  }

  /* ---------- Bộ lọc đã lưu (server) ---------- */
  function setSaved(data) {
    saved = data;
    if (savedId !== null && !saved.items.some((x) => x.id === savedId)) {
      savedId = null;
      dirty = false;
    }
    el.savedCount.textContent = String(saved.items.length);
    renderCurrent();
    if (el.dlg.open) renderSaved();
  }

  async function loadSaved() {
    setSaved(await send("GET", "filters/saved"));
  }

  /* Bộ lọc lưu trong trình duyệt trước 26/12/2026: chuyển lên server một lần (theo thứ tự cũ), xong thì xóa khỏi trình duyệt. */
  async function migrateOld() {
    let list = [];
    try {
      const v = JSON.parse(localStorage.getItem(OLD_KEY) || "[]");
      list = Array.isArray(v) ? v.filter((x) => x && typeof x.name === "string" && x.spec && typeof x.spec === "object") : [];
    } catch (_) { /* hỏng: bỏ */ }
    if (!list.length) return;
    let moved = 0;
    const broken = []; // bộ lọc hỏng (tiêu chí không còn...): server không nhận, bỏ
    const keep = []; // lỗi mạng, server lỗi, đã đủ số bộ tối đa: giữ trong trình duyệt, lần mở trang sau thử lại
    for (const x of list.reverse()) { // bản cũ thêm mới lên đầu: đảo lại để bộ cũ nhất thành số 1
      try {
        await send("POST", "filters/saved", { name: x.name, spec: x.spec });
        moved++;
      } catch (err) {
        if (err.status === 400 && !/Tối đa/.test(err.message)) broken.push(`${x.name} (${err.message})`);
        else keep.push(x);
      }
    }
    if (keep.length) localStorage.setItem(OLD_KEY, JSON.stringify(keep.reverse()));
    else localStorage.removeItem(OLD_KEY);
    await loadSaved();
    const notes = [broken.length ? `Bỏ bộ lọc hỏng: ${broken.join(", ")}` : "", keep.length ? `${keep.length} bộ chưa chuyển được (đủ ${saved.max} bộ hoặc lỗi kết nối), lần sau thử lại` : ""];
    toast({ title: `Đã chuyển ${moved} bộ lọc lưu trong trình duyệt lên server`, body: notes.filter(Boolean).join(". ") || "Xem ở nút Bộ lọc đã lưu", tone: broken.length || keep.length ? "down" : "up" });
  }

  function useCell(it, key) {
    // Tài khoản client (đăng nhập): server không trả chức năng này vì Tín hiệu, Quản lý danh mục dùng chung, chỉ admin chọn bộ lọc
    if (!Object.hasOwn(saved.functions, key)) return '<td class="fl-s-use muted" title="Chỉ quản trị viên chọn bộ lọc cho trang này">—</td>';
    const on = saved.uses[key] === it.id;
    const name = saved.functions[key] || key;
    return `<td class="fl-s-use"><button type="button" class="fl-use${on ? " on" : ""}" data-use="${key}" data-id="${it.id}" aria-pressed="${on}" ` +
      `title="${on ? `Trang ${name} đang dùng bộ lọc này. Bấm để thôi dùng` : `Dùng bộ lọc này cho trang ${name}`}">${on ? "●" : "○"}</button></td>`;
  }

  function renderSaved() {
    el.dlgCount.textContent = `${saved.items.length}/${saved.max}`;
    if (!saved.items.length) {
      el.savedRows.innerHTML = '<tr><td colspan="6" class="muted fl-s-empty">Chưa có bộ lọc nào. Dựng điều kiện rồi bấm "Lưu bộ lọc đang dựng thành bộ mới".</td></tr>';
      return;
    }
    const last = saved.items.length - 1;
    el.savedRows.innerHTML = saved.items.map((it, k) => {
      const name = renaming === it.id
        ? `<input type="text" class="fl-rename" data-id="${it.id}" value="${esc(it.name)}" maxlength="60" aria-label="Tên bộ lọc">`
        : `<button type="button" class="fl-s-name" data-rename="${it.id}" title="Bấm để đổi tên">${esc(it.name)}</button>`;
      return `<tr data-id="${it.id}"${it.id === savedId ? ' class="current"' : ""}>` +
        `<td class="fl-s-no"><span class="fl-s-move"><button type="button" data-move="-1" data-id="${it.id}" ${k === 0 ? "disabled" : ""} aria-label="Lên">▲</button>` +
        `<button type="button" data-move="1" data-id="${it.id}" ${k === last ? "disabled" : ""} aria-label="Xuống">▼</button></span><b>${it.no}</b></td>` +
        `<td class="fl-s-title">${name}</td>` +
        `<td class="fl-s-n" title="${esc(it.text)}">${it.count} điều kiện</td>` +
        useCell(it, "signals") + useCell(it, "portfolio") +
        `<td class="fl-s-act"><button type="button" data-open="${it.id}" class="btn-primary">Mở</button>` +
        `<button type="button" data-overwrite="${it.id}" title="Ghi đè bằng các điều kiện đang dựng">Ghi đè</button>` +
        `<button type="button" class="fl-x" data-remove="${it.id}" aria-label="Xóa ${esc(it.name)}">✕</button></td></tr>`;
    }).join("");
    const input = el.savedRows.querySelector(".fl-rename");
    if (input) { input.focus(); input.select(); }
  }

  async function savedCall(method, path, body, okMsg) {
    try {
      const data = await send(method, path, body);
      setSaved(data);
      if (okMsg) toast({ title: okMsg, tone: "up" });
      return data;
    } catch (err) {
      showErr(err.message);
      toast({ title: "Không lưu được", body: err.message, tone: "down" });
      return null;
    }
  }

  async function saveNew() {
    if (!state.conditions.length) return showErr("Chưa có điều kiện để lưu");
    const data = await savedCall("POST", "filters/saved", { spec: spec() });
    if (!data) return;
    savedId = data.item.id;
    dirty = false;
    state.name = data.item.name;
    renaming = data.item.id; // vừa lưu thì cho đặt tên ngay (tên mặc định "Bộ lọc N")
    setUrl();
    renderCurrent();
    if (!el.dlg.open) el.dlg.showModal();
    renderSaved();
  }

  async function saveCurrent() {
    if (savedId === null) return saveNew();
    if (!state.conditions.length) return showErr("Chưa có điều kiện để lưu");
    const it = saved.items.find((x) => x.id === savedId);
    const data = await savedCall("PUT", `filters/saved/${savedId}`, { spec: spec() }, `Đã lưu vào ${it.no}. ${it.name}`);
    if (data) {
      dirty = false;
      setUrl();
      renderCurrent();
    }
  }

  async function finishRename(input, keep) {
    const id = Number(input.dataset.id);
    const name = input.value.trim();
    renaming = null;
    const it = saved.items.find((x) => x.id === id);
    if (keep && it && name && name !== it.name) await savedCall("PUT", `filters/saved/${id}`, { name });
    else renderSaved();
  }

  function bindDialog() {
    el.openSaved.addEventListener("click", () => {
      renaming = null;
      renderSaved();
      el.dlg.showModal();
    });
    el.dlgClose.addEventListener("click", () => el.dlg.close());
    el.dlg.addEventListener("click", (e) => { if (e.target === el.dlg) el.dlg.close(); }); // bấm ra ngoài khung
    el.saveNew.addEventListener("click", saveNew);
    el.savedRows.addEventListener("click", async (e) => {
      const b = e.target.closest("button");
      if (!b || b.disabled) return;
      const id = Number(b.dataset.id || b.dataset.open || b.dataset.overwrite || b.dataset.remove || b.dataset.rename);
      const it = saved.items.find((x) => x.id === id);
      if (!it) return;
      if (b.dataset.rename) {
        renaming = id;
        renderSaved();
      } else if (b.dataset.open) {
        el.dlg.close();
        openSaved(id);
      } else if (b.dataset.overwrite) {
        if (!state.conditions.length) return showErr("Chưa có điều kiện để ghi đè");
        if (!confirm(`Ghi đè "${it.no}. ${it.name}" bằng ${state.conditions.length} điều kiện đang dựng?`)) return;
        if (await savedCall("PUT", `filters/saved/${id}`, { spec: spec() }, `Đã ghi đè ${it.no}. ${it.name}`)) {
          savedId = id;
          dirty = false;
          setUrl();
          renderCurrent();
        }
      } else if (b.dataset.remove) {
        const used = it.uses.map((k) => saved.functions[k]).join(", ");
        if (!confirm(`Xóa bộ lọc "${it.no}. ${it.name}"?${used ? ` Trang ${used} sẽ thôi dùng bộ lọc này.` : ""}`)) return;
        await savedCall("DELETE", `filters/saved/${id}`);
      } else if (b.dataset.move) {
        const ids = saved.items.map((x) => x.id);
        const k = ids.indexOf(id);
        const to = k + Number(b.dataset.move);
        if (to < 0 || to >= ids.length) return;
        [ids[k], ids[to]] = [ids[to], ids[k]];
        await savedCall("PUT", "filters/saved/order", { ids });
      } else if (b.dataset.use) {
        const key = b.dataset.use;
        const on = saved.uses[key] === id;
        await savedCall("PUT", "filters/saved/uses", { [key]: on ? null : id },
          on ? `Trang ${saved.functions[key]} thôi dùng bộ lọc` : `Trang ${saved.functions[key]} dùng ${it.no}. ${it.name}`);
      }
    });
    el.savedRows.addEventListener("keydown", (e) => {
      const input = e.target.closest(".fl-rename");
      if (!input) return;
      if (e.key === "Enter") { e.preventDefault(); finishRename(input, true); }
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); finishRename(input, false); }
    });
    el.savedRows.addEventListener("focusout", (e) => {
      const input = e.target.closest(".fl-rename");
      if (input && renaming !== null) finishRename(input, true);
    });
  }

  /* ---------- Lọc ---------- */
  const dayText = (t) => (isNum(t) ? new Date(t * 1000).toLocaleDateString("vi-VN", { timeZone: "UTC" }) : "—");

  async function run() {
    showErr("");
    if (!state.conditions.length) {
      el.status.textContent = "Chưa có điều kiện nào.";
      el.head.innerHTML = el.rows.innerHTML = "";
      return;
    }
    setUrl();
    const mine = ++seq;
    el.run.disabled = true;
    el.status.textContent = el.live.checked ? "Đang lọc… (lần đầu trong phiên có thể mất ~10 giây để lấy giá VPS)" : "Đang lọc…";
    try {
      const data = await send("POST", "filter/run", { ...spec(), live: el.live.checked ? "auto" : false });
      if (mine !== seq) return;
      result = data;
      sort = { key: null, asc: false };
      renderResult();
    } catch (err) {
      if (mine !== seq) return;
      showErr(err.message || "Lỗi khi lọc");
      el.status.textContent = "";
    } finally {
      if (mine === seq) el.run.disabled = false;
    }
  }

  function sourceText(d) {
    const lv = d.live || {};
    if (lv.used) return `Giá trong phiên VPS lúc ${lv.time} (${fmt.num(lv.merged, 0)} mã${lv.partial ? ", KL ước tính cả phiên" : ""})`;
    return `Nến cuối ngày ${dayText(d.store_time)}${lv.note ? ` · ${lv.note}` : ""}`;
  }

  const sortValue = (it, key) => {
    if (key.startsWith("c")) {
      const ch = it.checks[Number(key.slice(1))];
      return ch ? (isNum(ch.value) ? ch.value : ch.ok ? 1 : 0) : null;
    }
    return key === "symbol" ? it.symbol : it[key];
  };

  function renderResult() {
    const d = result;
    el.status.innerHTML = `<strong>${fmt.num(d.count, 0)}</strong> mã đạt / ${fmt.num(d.scanned, 0)} mã xét · ${esc(sourceText(d))} · ${fmt.num(d.elapsed_ms, 0)} ms` +
      `<div class="fl-desc-line">${esc(d.description)}</div>`;
    el.warn.hidden = !d.warnings.length;
    el.warn.innerHTML = d.warnings.map((w) => `<div>⚠ ${esc(w)}</div>`).join("");

    const cols = [["symbol", "Mã"], [null, "Tên"], [null, "Ngành"], ["close", "Giá", "num"], ["change", "%", "num"],
      ["liquidity", "GTGD TB20 (tỷ)", "num"], ["score", "Điểm", "num"], ["support", "Hỗ trợ", "num"], ["resistance", "Kháng cự", "num"]];
    const condCols = d.conditions.map((c, i) => [`c${i}`, `${i + 1}. ${c.label}`, "fl-ccol", c.text]);
    el.head.innerHTML = "<tr>" + [...cols, ...condCols].map(([key, label, cls, title]) =>
      `<th${key ? ` data-sort="${key}"` : ""} class="${cls || ""}${sort.key === key ? ` sorted${sort.asc ? " asc" : ""}` : ""}"` +
      `${title ? ` title="${esc(title)}"` : ""}>${esc(label)}</th>`).join("") + "</tr>";

    let items = d.items;
    if (sort.key) {
      const dir = sort.asc ? 1 : -1;
      items = [...items].sort((a, b) => {
        const x = sortValue(a, sort.key);
        const y = sortValue(b, sort.key);
        if (x === y) return 0;
        if (x === null || x === undefined) return 1;
        if (y === null || y === undefined) return -1;
        return (x > y ? 1 : -1) * dir;
      });
    }
    if (!items.length) {
      el.rows.innerHTML = `<tr><td class="empty" colspan="${cols.length + condCols.length}">Không có mã nào thỏa điều kiện.</td></tr>`;
      return;
    }
    el.rows.innerHTML = items.map((it) => {
      const checks = it.checks.map((ch) => {
        if (!ch) return '<td class="fl-cell muted">—</td>';
        const cls = ch.ok ? "up" : ch.ok === false ? "down" : "muted";
        return `<td class="fl-cell ${cls}" title="${esc(ch.text)}">${ch.ok ? "✓" : ch.ok === false ? "✗" : "?"} ${esc(ch.text)}</td>`;
      }).join("");
      return `<tr data-ticker="${esc(it.ticker)}">` +
        `<td><a class="sym-link" href="/symbol/${encodeURIComponent(it.ticker)}">${esc(it.symbol)}</a>${it.live ? ' <span class="fl-pill" title="Nến cuối lấy từ giá trong phiên">P</span>' : ""}</td>` +
        `<td class="muted ellipsis" title="${esc(it.name)}">${esc(it.name || "")}</td>` +
        `<td class="ellipsis">${esc(it.group || "—")} <span class="muted">· ${esc(it.exchange)}</span></td>` +
        `<td class="num">${fmt.price(it.close, "VND")}</td>` +
        `<td class="num ${changeClass(it.change)}">${fmt.pct(it.change)}</td>` +
        `<td class="num">${fmt.num(it.liquidity, 1)}</td>` +
        `<td class="num"><strong>${it.score}</strong>/${it.total}</td>` +
        `<td class="num">${fmt.price(it.support, "VND")}</td>` +
        `<td class="num">${fmt.price(it.resistance, "VND")}</td>` + checks + "</tr>";
    }).join("");
  }

  /* ---------- Sự kiện ---------- */
  function bind() {
    el.tabs.addEventListener("click", (e) => {
      const b = e.target.closest("[data-tab]");
      if (!b) return;
      tab = b.dataset.tab;
      el.search.value = "";
      renderTabs();
      renderList();
    });
    el.search.addEventListener("input", debounce(renderList, 150));
    el.list.addEventListener("click", (e) => {
      const b = e.target.closest("[data-add]");
      if (!b) return;
      let params;
      if (b.dataset.group) { // tab Nhóm chỉ báo: điền sẵn tham số của chỉ báo trong nhóm
        const g = chartGroups().find((x) => x.id === b.dataset.group);
        const it = g && g.items[Number(b.dataset.item)];
        if (it) params = itemParams(it, b.dataset.add);
      }
      if (addCond(b.dataset.add, params)) {
        edited();
        renderAll();
        el.conds.lastElementChild?.scrollIntoView({ block: "nearest" });
      }
    });
    // Sửa nhóm chỉ báo ở trang biểu đồ (cửa sổ khác) thì tab Nhóm chỉ báo theo
    window.addEventListener("storage", (e) => {
      if (window.IndicatorGroups && (e.key === IndicatorGroups.CUSTOM_KEY || e.key === null)) {
        renderTabs();
        renderList();
      }
    });
    el.conds.addEventListener("click", (e) => {
      const r = e.target.closest("[data-reset]");
      if (r) { // trả các ngưỡng tùy chỉnh của điều kiện về mặc định, giữ tham số thường
        const cond = state.conditions[Number(r.dataset.reset)];
        for (const p of byId[cond.id].params) if (p.advanced) cond.params[p.key] = p.default;
        edited();
        renderConds();
        return;
      }
      const b = e.target.closest("[data-del]");
      if (!b) return;
      state.conditions.splice(Number(b.dataset.del), 1);
      state.min_match = Math.min(state.min_match, Math.max(1, state.conditions.length));
      edited();
      renderAll();
    });
    el.conds.addEventListener("change", (e) => {
      const t = e.target;
      if (t.dataset.req !== undefined) {
        state.conditions[Number(t.dataset.req)].required = t.checked;
      } else if (t.dataset.key) {
        const cond = state.conditions[Number(t.dataset.i)];
        const p = byId[cond.id].params.find((x) => x.key === t.dataset.key);
        if (p.type === "choice") cond.params[p.key] = t.value;
        else {
          const v = vnNum.parse(t.value);
          if (Number.isNaN(v)) { // gõ sai dạng: trả lại số cũ
            t.value = vnNum.input(cond.params[p.key]);
            return;
          }
          if (v === null) cond.params[p.key] = p.optional ? null : p.default;
          else cond.params[p.key] = p.type === "int" ? Math.round(v) : v;
        }
        // Cập nhật nhãn "đã đổi N" tại chỗ: vẽ lại cả thẻ sẽ làm mất ô đang được chọn khi người dùng bấm Tab sang ô kế
        const badge = p.advanced && el.conds.querySelector(`[data-adv="${t.dataset.i}"]`);
        if (badge) {
          const n = advChanged(byId[cond.id], cond);
          badge.textContent = `đã đổi ${n}`;
          badge.hidden = !n;
        }
      } else return;
      edited();
    });
    el.logic.addEventListener("change", () => {
      state.logic = el.logic.value;
      edited();
      renderAll();
    });
    el.min.addEventListener("change", () => {
      state.min_match = Math.max(1, Math.min(state.conditions.length || 1, Math.round(Number(el.min.value) || 1)));
      el.min.value = String(state.min_match);
      edited();
    });
    el.exchanges.addEventListener("click", (e) => {
      const b = e.target.closest("[data-ex]");
      if (!b) return;
      const x = b.dataset.ex;
      const on = state.exchanges.includes(x);
      if (on && state.exchanges.length === 1) return; // ít nhất một sàn
      state.exchanges = on ? state.exchanges.filter((v) => v !== x) : catalog.exchanges.filter((v) => v === x || state.exchanges.includes(v));
      edited();
      renderOptions();
    });
    el.sector.addEventListener("change", () => {
      state.groups = el.sector.value ? [el.sector.value] : [];
      edited();
    });
    el.preset.addEventListener("change", () => {
      if (el.preset.value && usePreset(el.preset.value)) run();
    });
    el.save.addEventListener("click", saveCurrent);
    el.clear.addEventListener("click", () => {
      state.conditions = [];
      state.name = "";
      savedId = null;
      dirty = false;
      edited();
      renderAll();
      setUrl();
    });
    el.run.addEventListener("click", run);
    el.head.addEventListener("click", (e) => {
      const th = e.target.closest("th[data-sort]");
      if (!th || !result) return;
      const key = th.dataset.sort;
      sort = { key, asc: sort.key === key ? !sort.asc : key === "symbol" };
      renderResult();
    });
    el.rows.addEventListener("click", (e) => {
      if (e.target.closest("a")) return;
      const tr = e.target.closest("tr[data-ticker]");
      if (tr) location.href = `/symbol/${encodeURIComponent(tr.dataset.ticker)}`;
    });
    bindDialog();
  }

  async function init() {
    try {
      catalog = await api("filter/catalog");
    } catch (err) {
      showErr(`Không tải được danh mục tiêu chí: ${err.message}`);
      return;
    }
    for (const c of catalog.criteria) byId[c.id] = c;
    const cats = [...new Set(catalog.presets.map((p) => p.category))];
    el.preset.innerHTML = '<option value="">— Chọn mẫu —</option>' + cats.map((cat) =>
      `<optgroup label="${esc(cat)}">${catalog.presets.filter((p) => p.category === cat).map((p) =>
        `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join("")}</optgroup>`).join("");
    el.sector.innerHTML = '<option value="">Tất cả</option>' + catalog.sectors.map((g) => `<option value="${esc(g)}">${esc(g)}</option>`).join("");
    state.exchanges = [...catalog.exchanges];
    renderTabs();
    renderList();
    bind();
    try {
      await loadSaved();
      await migrateOld();
    } catch (err) {
      showErr(`Không tải được bộ lọc đã lưu: ${err.message}`);
    }

    const fromLink = fromUrl();
    if (fromLink && fromLink.preset) usePreset(fromLink.preset);
    else if (fromLink && fromLink.spec) {
      load(fromLink.spec);
      if (fromLink.saved && saved.items.some((x) => x.id === fromLink.saved)) {
        savedId = fromLink.saved;
        dirty = true;
      }
    } else if (!(fromLink && fromLink.saved && openSaved(fromLink.saved, false))) usePreset(DEFAULT_PRESET);
    renderAll();
    run();
  }

  init();
})();
