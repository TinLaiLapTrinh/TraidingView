/* Trang Quản lý danh mục (trang quản trị, templates/portfolio.html). Thiết kế người dùng chốt 26/12/2026:
   - Tab Từng khách: chọn khách, sửa trực tiếp từng mã (khối lượng, giá vốn, cắt lỗ, chặn lãi, ghi chú), cột Tín hiệu.
     Chọn khách bằng ô gõ có danh sách thả xuống (gõ tới đâu gợi ý tới đó), dưới là 5 khách xem gần nhất.
     Ghim sao: khách hiện đầy đủ bên dưới khách đang chọn. Màu ưu tiên 5 mức. Ghim, màu, danh sách gần đây lưu trong
     trình duyệt (localStorage), chưa lưu database: muốn dùng chung nhiều máy thì phải thêm cột và migration.
   - Tab Tổng hợp: mỗi mã một dòng dù nhiều khách cùng giữ, sắp xếp theo cột, ghi chú riêng từng mã.
   - Cột phải Việc cần xử lý: người dùng tự xếp thứ tự (kéo thả hoặc ▲▼), sửa, xóa tùy ý.
   - Ô tra cứu (kính lúp) ở đầu trang: gõ tay mã khách, mã cổ phiếu, tên công ty, ghi chú, việc; chọn kết quả thì nhảy tới chỗ đó.
     Người dùng bỏ ô chọn bộ lọc tín hiệu 26/12/2026.
   - Ô Bộ lọc ở đầu trang (người dùng yêu cầu 26/12/2026, khác ô lọc tín hiệu đã bỏ): chọn một bộ lọc đã lưu ở trang Bộ lọc
     (/api/filters/saved, lưu trên server ở cột Danh mục) thì mỗi mã có dấu ✓ đạt / ✗ không đạt cạnh tên, rê chuột xem từng
     điều kiện. Lọc theo nến đóng cửa trong kho (live: false), cùng phiên với giá của trang.
   Mọi con số và tín hiệu tính ở máy chủ (services/portfolio.py); trang này chỉ hiển thị và gửi form. */
(() => {
  const SORT_KEY = "stockboard.portfolio.sort";
  const HIDE_DONE_KEY = "stockboard.portfolio.hideDone";
  const MARKS_KEY = "stockboard.portfolio.marks";   // { [id khách]: { pin: true, prio: 1..5 } }
  const RECENT_KEY = "stockboard.portfolio.recent"; // id khách xem gần nhất, mới nhất đứng đầu
  const RECENT_MAX = 5;   // số khách gần đây hiện dưới ô chọn (không tính khách đang chọn)
  const PICK_MAX = 200;   // danh sách thả xuống dài hơn thì báo gõ thêm để lọc, cho trang khỏi chậm
  /* Màu ưu tiên tăng dần, người dùng chốt 26/12/2026: 1 xanh lam thấp nhất … 5 tím cao nhất. Mã màu ở portfolio.css (.prio-N). */
  const PRIORITIES = [[1, "Xanh lam"], [2, "Đỏ"], [3, "Vàng"], [4, "Xanh lá"], [5, "Tím"]];
  const $ = (id) => document.getElementById(id);

  const st = {
    session: null, board: null, tasks: [], found: [], foundAt: -1,
    tab: "clients", clientId: null, editing: null, open: new Set(), addingTask: false, editingTask: null,
    sort: loadJson(SORT_KEY, { clients: { key: "level", dir: 1 }, summary: { key: "level", dir: 1 } }),
    hideDone: loadJson(HIDE_DONE_KEY, false),
    marks: loadJson(MARKS_KEY, {}), recent: loadJson(RECENT_KEY, []),
    pick: { items: [], at: -1, typed: false }, // ô chọn khách: typed = người dùng đã gõ, lọc theo chữ gõ
    levelRank: {}, levelInfo: {}, statusNames: {},
    filter: { list: [], id: null, res: null, asked: new Set(), conds: [], error: "", seq: 0 }, // bộ lọc đã lưu dùng cho trang này và kết quả từng mã
  };

  function loadJson(key, fallback) {
    try {
      const v = JSON.parse(localStorage.getItem(key));
      return v == null ? fallback : v;
    } catch (_) {
      return fallback;
    }
  }
  function saveJson(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (_) { /* trình duyệt chặn: bỏ qua */ }
  }

  /* ---------- Gọi máy chủ ---------- */
  async function send(method, path, body) {
    const res = await fetch(`/api/${path}`, {
      method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}),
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

  function fail(err) {
    if (err && err.status === 401 && st.session && st.session.mode === "password") return showLogin();
    showError(err && err.message ? err.message : String(err));
  }

  /* ---------- Định dạng ---------- */
  const money = (v) => fmt.price(v, "VND");
  const qtyText = (v) => (isNum(v) ? v.toLocaleString("vi-VN") : "—");
  const pct1 = (v) => (isNum(v) ? (v > 0 ? "+" : "") + v.toLocaleString("vi-VN", { maximumFractionDigits: 1 }) + "%" : "—");
  const dateVn = (iso) => (iso ? iso.split("-").reverse().join("/") : "—");
  const todayIso = () => {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  };

  function levelChip(level, name) {
    if (!level) return `<span class="pf-lv none">${esc(name || "Chưa chấm")}</span>`;
    const info = st.levelInfo[level] || {};
    return `<span class="pf-lv ${esc(level)}" title="${esc(info.desc || "")}">${esc(name || info.name || level)}</span>`;
  }

  function symLink(sym, ticker) {
    return (ticker ? `<a class="sym-link" href="/symbol/${encodeURIComponent(ticker)}">${esc(sym)}</a>` : `<b>${esc(sym)}</b>`) + filterMark(sym);
  }

  /* ---------- Bộ lọc đã lưu ---------- */
  function filterMark(sym) {
    const f = st.filter;
    if (f.id === null) return "";
    const key = `data-flt="${esc(sym)}"`; // refreshMarks thay đúng ô này khi có kết quả lọc
    if (f.error) return `<span class="pf-flt none" ${key} title="${esc(f.error)}">?</span>`;
    if (!f.res) return `<span class="pf-flt none" ${key} title="Đang lọc…">…</span>`;
    const t = f.res[sym];
    if (!t) {
      const why = f.asked.has(sym) ? "Mã chưa có đủ nến trong kho để lọc" : "Mã thêm sau lần lọc: bấm Làm mới để lọc lại";
      return `<span class="pf-flt none" ${key} title="${why}">?</span>`;
    }
    const lines = f.conds.map((c, i) => {
      const ch = t.checks[i];
      return ch ? `${ch.ok ? "✓" : ch.ok === false ? "✗" : "?"} ${c.label}: ${ch.text}` : `— ${c.label}: chưa tính (đã chắc không đạt)`;
    });
    if (!t.in_scope) lines.unshift("Ngoài sàn / nhóm ngành của bộ lọc");
    const head = `${t.passed ? "Đạt" : "Không đạt"} bộ lọc ${filterName()} (${t.score}/${f.conds.length} điều kiện)`;
    return `<span class="pf-flt ${t.passed ? "ok" : "no"}" ${key} title="${esc([head, ...lines].join("\n"))}">${t.passed ? "✓" : "✗"}</span>`;
  }

  function filterName() {
    const it = st.filter.list.find((x) => x.id === st.filter.id);
    return it ? `${it.no}. ${it.name}` : "";
  }

  function renderFilterSelect() {
    const f = st.filter;
    $("pf-saved-filter").innerHTML = '<option value="">Không dùng</option>' + f.list.map((x) =>
      `<option value="${x.id}"${x.id === f.id ? " selected" : ""} title="${esc(x.text)}">${x.no}. ${esc(x.name)}</option>`).join("");
  }

  async function loadFilters() {
    try {
      const data = await api("filters/saved");
      st.filter.list = data.items;
      st.filter.id = data.uses.portfolio ?? null;
    } catch (err) {
      st.filter.list = [];
      st.filter.id = null;
      showError(`Không tải được bộ lọc đã lưu: ${err.message}`);
    }
    renderFilterSelect();
  }

  /* Lọc mọi mã đang có trong danh mục khách bằng bộ lọc đã chọn (một lần gọi, tối đa 500 mã).
     redraw: vẽ lại hai tab trước khi lọc (người dùng vừa đổi bộ lọc: thêm / bỏ ô dấu). Có kết quả thì chỉ thay các ô dấu tại chỗ
     (refreshMarks), không vẽ lại bảng, để khỏi mất chữ người dùng đang gõ ở dòng thêm mã hay dòng đang sửa. */
  async function runFilter(redraw = false) {
    const f = st.filter;
    const mine = ++f.seq;
    f.error = "";
    if (redraw) {
      f.res = null;
      rerenderBoard();
    }
    if (f.id === null || !st.board) return;
    const symbols = [...new Set(st.board.symbols.map((s) => s.symbol))];
    if (!symbols.length) return;
    try {
      const data = await send("POST", "filter/run", { saved: f.id, symbols, live: false });
      if (mine !== f.seq) return;
      f.res = data.tracked;
      f.asked = new Set(symbols);
      f.conds = data.conditions;
    } catch (err) {
      if (mine !== f.seq) return;
      f.error = `Không lọc được: ${err.message}`;
    }
    refreshMarks();
  }

  function rerenderBoard() {
    if (!st.board) return;
    renderClientBody();
    renderSummary();
  }

  function refreshMarks() {
    document.querySelectorAll("#pf-main .pf-flt[data-flt]").forEach((el) => { el.outerHTML = filterMark(el.dataset.flt); });
  }

  async function onFilterChange() {
    const id = $("pf-saved-filter").value ? Number($("pf-saved-filter").value) : null;
    try {
      await send("PUT", "filters/saved/uses", { portfolio: id });
      st.filter.id = id;
    } catch (err) {
      fail(err);
      renderFilterSelect();
      return;
    }
    runFilter(true);
  }

  /* ---------- Đăng nhập ---------- */
  function showLogin() {
    $("pf-login").hidden = false;
    $("pf-main").hidden = true;
    $("pf-logout").hidden = true;
  }

  async function loadSession() {
    st.session = await api("portfolio/session");
    const r = st.session.rules;
    r.levels.forEach(([code, name, desc], i) => {
      st.levelRank[code] = i;
      st.levelInfo[code] = { name, desc };
    });
    st.statusNames = Object.fromEntries(r.task_statuses);
    $("pf-legend").innerHTML = r.levels.map(([code]) => levelChip(code)).join("");
    $("pf-prio-legend").innerHTML = '<span class="muted">Ưu tiên tăng dần:</span>' +
      PRIORITIES.map(([n, name]) => `<span class="pf-prio-key" title="Mức ${n}"><i class="pf-sw prio-${n}"></i>${name}</span>`).join("") +
      '<span class="pf-prio-key" title="Khách ghim luôn hiện đầy đủ ở tab này"><span class="pf-star">★</span>Ghim</span>';
    if (st.session.mode === "password" && !st.session.logged_in) {
      showLogin();
      return false;
    }
    $("pf-login").hidden = true;
    $("pf-main").hidden = false;
    $("pf-logout").hidden = st.session.mode !== "password";
    return true;
  }

  /* ---------- Bảng tổng ---------- */
  async function loadBoard() {
    $("pf-reload").disabled = true;
    try {
      st.board = await api("portfolio/board");
      showError("");
      const b = st.board;
      $("pf-date").textContent = b.data_date ? `Giá đóng cửa phiên ${dateVn(b.data_date)}` : "Chưa có nến của mã nào";
      if (st.clientId && !b.clients.some((c) => c.id === st.clientId)) st.clientId = null;
      pruneMarks();
      if (!st.clientId && b.clients.length) st.clientId = st.recent[0] || b.clients[0].id; // mở lại khách xem gần nhất
      if (st.clientId) addRecent(st.clientId);
      saveHash();
      renderClients();
      renderSummary();
      renderTasks();
      runFilter();
    } catch (err) {
      fail(err);
    } finally {
      $("pf-reload").disabled = false;
    }
  }

  /* ---------- Sắp xếp ---------- */
  const rankOf = (level) => (level && level in st.levelRank ? st.levelRank[level] : 99);
  const SORTERS = {
    symbol: (r) => r.symbol,
    level: (r) => rankOf(r.level),
    qty: (r) => r.qty, avg_cost: (r) => r.avg_cost, close: (r) => r.close, pnl_pct: (r) => r.pnl_pct, value: (r) => r.value,
    change_pct: (r) => r.change_pct, stop_distance_pct: (r) => r.stop_distance_pct, client_count: (r) => r.client_count,
    note: (r) => r.note || "",
  };

  function sortRows(rows, which) {
    const { key, dir } = st.sort[which] || { key: "symbol", dir: 1 };
    const get = SORTERS[key] || SORTERS.symbol;
    return [...rows].sort((a, b) => {
      const x = get(a), y = get(b);
      const xn = x == null || x === "", yn = y == null || y === "";
      if (xn !== yn) return xn ? 1 : -1; // ô trống luôn xuống cuối
      if (!xn && x !== y) return (x < y ? -1 : 1) * dir;
      return a.symbol < b.symbol ? -1 : a.symbol > b.symbol ? 1 : 0;
    });
  }

  function th(which, key, label, num = false) {
    const s = st.sort[which] || {};
    const cls = [num ? "num" : "", s.key === key ? "sorted" : "", s.key === key && s.dir === 1 ? "asc" : ""].filter(Boolean).join(" ");
    return `<th data-sort="${key}" data-which="${which}" class="${cls}" tabindex="0">${label}</th>`;
  }

  function onSortClick(e) {
    const cell = e.target.closest("th[data-sort]");
    if (!cell) return;
    const which = cell.dataset.which, key = cell.dataset.sort;
    const cur = st.sort[which] || {};
    st.sort[which] = { key, dir: cur.key === key ? -cur.dir : 1 };
    saveJson(SORT_KEY, st.sort);
    which === "clients" ? renderClientBody() : renderSummary();
  }

  /* ---------- Chi tiết tín hiệu ---------- */
  function detailHtml(sig, extraNotes = []) {
    if (!sig) return '<p class="muted">Không có dữ liệu tín hiệu.</p>';
    const supports = (sig.supports || []).map((x) => {
      const status = x.held == null ? '<span class="muted">Chưa đủ nến</span>'
        : x.held ? '<span class="pf-ok">Còn giữ</span>'
          : `<span class="pf-bad">Thủng${x.since ? " từ " + esc(x.since) : ""}${x.sessions ? ` (${x.sessions} phiên)` : ""}</span>`;
      return `<tr><td>${esc(x.name)}</td><td class="num">${money(x.value)}</td><td class="num">${pct1(x.distance_pct)}</td><td>${status}</td></tr>`;
    }).join("");
    const lean = { tang: ['pf-ok', "▲"], giam: ['pf-bad', "▼"], trung_tinh: ["muted", "•"] };
    const side = (sig.side || []).map((x) => {
      const [cls, mark] = lean[x.lean] || ["muted", "—"];
      return `<li><span class="${cls}">${mark}</span> <b>${esc(x.name)}</b>: ${esc(x.text || "chưa đủ nến")}</li>`;
    }).join("");
    const notes = [...extraNotes, ...(sig.notes || [])];
    const brk = sig.breakout;
    return `<div class="pf-detail">
      <div><h4>Mốc hỗ trợ</h4><table class="pf-mini"><tbody>${supports || '<tr><td class="muted">Chưa đủ nến</td></tr>'}</tbody></table>
        ${brk ? `<p class="pf-info">Vượt đỉnh ${money(brk.level)} ngày ${esc(brk.date)}: hỗ trợ mới ${money(brk.level)}</p>` : ""}</div>
      <div><h4>Tín hiệu phụ</h4><ul class="pf-list pf-plain">${side || '<li class="muted">Chưa đủ nến</li>'}</ul></div>
      ${notes.length ? `<div><h4>Ghi chú, xung đột</h4><ul class="pf-list">${notes.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>` : ""}
      ${sig.watch && sig.watch.length ? `<div><h4>Lý do Chú ý</h4><ul class="pf-list">${sig.watch.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>` : ""}
      ${sig.missing && sig.missing.length ? `<div><h4>Thiếu dữ liệu</h4><ul class="pf-list muted">${sig.missing.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>` : ""}
    </div>`;
  }

  function signalCell(level, levelName, summary, key, extra = "") {
    return `<td class="pf-sig"><button type="button" class="pf-sig-btn" data-open="${esc(key)}" aria-expanded="${st.open.has(key)}">
      ${levelChip(level, levelName)}<span class="pf-sum">${esc(summary || "")}</span>${extra}</button></td>`;
  }

  /* ---------- Tab Từng khách ---------- */
  function renderClients() {
    renderPicker();
    renderRecent();
    renderClientBody();
  }

  function currentClient() {
    return clientById(st.clientId);
  }

  function clientById(id) {
    return st.board && st.board.clients.find((c) => c.id === id);
  }

  /* Ghim và màu ưu tiên (lưu trong trình duyệt). */
  const markOf = (id) => st.marks[id] || {};
  const prioClass = (id) => (markOf(id).prio ? ` prio-${markOf(id).prio}` : "");
  const prioName = (n) => (PRIORITIES.find(([k]) => k === n) || [])[1] || "";

  function setMark(id, patch) {
    const m = { ...markOf(id), ...patch };
    if (!m.pin) delete m.pin;
    if (!m.prio) delete m.prio;
    if (Object.keys(m).length) st.marks[id] = m;
    else delete st.marks[id];
    saveJson(MARKS_KEY, st.marks);
  }

  /* Thứ tự khách trong danh sách: ghim trước, ưu tiên cao trước, rồi theo mã. */
  function byMark(a, b) {
    const x = markOf(a.id), y = markOf(b.id);
    return (y.pin ? 1 : 0) - (x.pin ? 1 : 0) || (y.prio || 0) - (x.prio || 0) || (a.code < b.code ? -1 : a.code > b.code ? 1 : 0);
  }

  function addRecent(id) {
    // giữ thêm 1 chỗ vì khách đang chọn không hiện trong dòng Gần đây
    st.recent = [id, ...st.recent.filter((x) => x !== id)].slice(0, RECENT_MAX + 1);
    saveJson(RECENT_KEY, st.recent);
  }

  /* Bỏ ghim, màu, lịch sử của khách đã xóa (hoặc dữ liệu hỏng trong trình duyệt). */
  function pruneMarks() {
    const ids = new Set(st.board.clients.map((c) => c.id));
    const marks = st.marks && typeof st.marks === "object" && !Array.isArray(st.marks) ? st.marks : {};
    const keep = Object.fromEntries(Object.entries(marks).filter(([k, v]) => ids.has(Number(k)) && v && typeof v === "object"));
    const recent = (Array.isArray(st.recent) ? st.recent : []).filter((id) => ids.has(id));
    if (JSON.stringify(keep) !== JSON.stringify(st.marks)) saveJson(MARKS_KEY, keep);
    if (recent.length !== (st.recent || []).length) saveJson(RECENT_KEY, recent);
    st.marks = keep;
    st.recent = recent;
  }

  function levelDots(c) {
    return Object.entries(c.level_counts).sort((x, y) => rankOf(x[0]) - rankOf(y[0]))
      .map(([lv, n]) => `<span class="pf-dot ${esc(lv)}" title="${esc((st.levelInfo[lv] || {}).name || lv)}">${n}</span>`).join("");
  }

  const swatch = (id) => {
    const p = markOf(id).prio;
    return `<i class="pf-sw${p ? " prio-" + p : ""}" title="${p ? `Ưu tiên ${p} · ${prioName(p)}` : "Chưa đánh màu"}"></i>`;
  };
  const star = (id) => (markOf(id).pin ? '<span class="pf-star" title="Đã ghim">★</span>' : "");

  /* Chuyển sang một khách: ô chọn, dòng Gần đây, kết quả tra cứu, mã khách ở tab Tổng hợp hay thẻ việc đều gọi hàm này. */
  function showClient(id, pop = true) {
    st.clientId = id;
    st.editing = null;
    addRecent(id);
    selectTab("clients");
    renderClients();
    if (pop) bounce($("pf-client-body").querySelector(".pf-cbox"));
  }

  /* Khung khách vừa chọn nảy nhẹ để mắt thấy danh mục đã đổi. */
  function bounce(el) {
    if (!el) return;
    el.classList.remove("pf-pop");
    void el.offsetWidth;
    el.classList.add("pf-pop");
  }

  /* ----- Ô chọn khách: gõ tay hoặc bấm để mở danh sách ----- */
  function renderPicker() {
    const input = $("pf-pick-input");
    if (document.activeElement !== input) input.value = (currentClient() || {}).code || "";
    if (!$("pf-pick-list").hidden) renderPickList();
  }

  function pickItems() {
    const list = st.board ? st.board.clients : [];
    const q = st.pick.typed ? fold($("pf-pick-input").value.trim()) : "";
    if (!q) return [...list].sort(byMark);
    // Gõ tới đâu gợi ý tới đó: mã bắt đầu bằng chữ gõ lên đầu, rồi mã chứa chữ gõ, rồi ghi chú chứa chữ gõ.
    return list.map((c) => ({ c, score: matchScore(q, c.code, [c.note]) })).filter((x) => x.score != null)
      .sort((a, b) => a.score - b.score || byMark(a.c, b.c)).map((x) => x.c);
  }

  function renderPickList() {
    const box = $("pf-pick-list"), input = $("pf-pick-input");
    const all = pickItems();
    st.pick.items = all.slice(0, PICK_MAX);
    // Chưa gõ: tô khách đang chọn. Đã gõ: tô gợi ý đầu để Enter là chọn luôn.
    st.pick.at = st.pick.typed ? (all.length ? 0 : -1) : st.pick.items.findIndex((c) => c.id === st.clientId);
    const rows = st.pick.items.map((c, i) =>
      `<button type="button" role="option" id="pf-pk-${i}" class="pf-sr pf-pk${c.id === st.clientId ? " current" : ""}" data-i="${i}" tabindex="-1">
        ${swatch(c.id)}<b>${esc(c.code)}</b>${star(c.id)}<span class="muted pf-pk-n">${c.positions.length} mã</span>${levelDots(c)}
        <span class="muted pf-pk-note">${esc(c.note || "")}</span></button>`).join("");
    const more = all.length > PICK_MAX ? `<p class="pf-sr-empty">Còn ${fmt.num(all.length - PICK_MAX, 0)} khách nữa, gõ thêm để lọc.</p>` : "";
    const none = st.board && st.board.clients.length ? `Không có khách “${esc(input.value.trim())}”.` : "Chưa có khách. Bấm “+ Thêm khách”.";
    box.innerHTML = rows + more || `<p class="pf-sr-empty">${none}</p>`;
    markPick();
  }

  function markPick() {
    const input = $("pf-pick-input");
    $("pf-pick-list").querySelectorAll(".pf-pk").forEach((b) => {
      const on = Number(b.dataset.i) === st.pick.at;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", String(on));
      if (on) b.scrollIntoView({ block: "nearest" });
    });
    st.pick.at >= 0 ? input.setAttribute("aria-activedescendant", `pf-pk-${st.pick.at}`) : input.removeAttribute("aria-activedescendant");
  }

  function openPick() {
    if (!st.board) return;
    $("pf-pick-list").hidden = false;
    $("pf-pick-input").setAttribute("aria-expanded", "true");
    renderPickList();
  }

  /* Đóng danh sách; restore = trả ô về mã khách đang chọn (bấm ra ngoài, Esc). */
  function closePick(restore = true) {
    const input = $("pf-pick-input");
    $("pf-pick-list").hidden = true;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
    st.pick.typed = false;
    if (restore) input.value = (currentClient() || {}).code || "";
  }

  function choosePick(c) {
    if (!c) return;
    const input = $("pf-pick-input");
    closePick(false);
    input.value = c.code;
    showClient(c.id);
    input.select(); // gõ tiếp là thay luôn mã cũ
  }

  function onPickKey(e) {
    const list = $("pf-pick-list"), n = st.pick.items.length;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (list.hidden) return openPick();
      if (!n) return;
      const down = e.key === "ArrowDown";
      st.pick.at = st.pick.at < 0 ? (down ? 0 : n - 1) : (st.pick.at + (down ? 1 : -1) + n) % n;
      markPick();
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (list.hidden) return openPick();
      choosePick(st.pick.items[st.pick.at]);
    } else if (e.key === "Escape" && !list.hidden) {
      e.preventDefault();
      closePick();
      e.target.select();
    }
  }

  function renderRecent() {
    const box = $("pf-recent");
    const list = st.recent.filter((id) => id !== st.clientId).map(clientById).filter(Boolean).slice(0, RECENT_MAX);
    box.hidden = !list.length;
    box.innerHTML = list.length ? '<span class="muted">Gần đây:</span>' + list.map((c) =>
      `<button type="button" class="pf-recent-chip" data-client="${c.id}" title="${esc(c.note || "Mở danh mục " + c.code)}">
        ${markOf(c.id).prio ? swatch(c.id) : ""}${star(c.id)}<b>${esc(c.code)}</b><span class="muted">${c.positions.length} mã</span></button>`).join("") : "";
  }

  function positionRow(p) {
    const key = `p${p.id}`;
    if (st.editing === p.id) {
      const inp = (name, value, ph) => // ô số tự chèn dấu chấm ngăn nghìn khi gõ (common.js, vnNum)
        `<input name="${name}" value="${esc(vnNum.input(value))}" placeholder="${ph}" class="pf-num" inputmode="${name === "qty" ? "numeric" : "decimal"}"
          data-num="${name === "qty" ? "int" : ""}" aria-label="${ph}">`;
      return `<tr class="pf-editing" data-pid="${p.id}">
        <td>${symLink(p.symbol, p.ticker)}</td>
        <td class="num">${inp("qty", p.qty, "Khối lượng")}</td>
        <td class="num">${inp("avg_cost", p.avg_cost, "Giá vốn")}</td>
        <td class="num">${money(p.close)}</td><td></td>
        <td class="num">${inp("stop_loss", p.stop_loss, "Cắt lỗ")}</td>
        <td class="num">${inp("take_profit", p.take_profit, "Chặn lãi")}</td>
        <td colspan="2"><input name="note" value="${esc(p.note ?? "")}" maxlength="500" placeholder="Ghi chú" aria-label="Ghi chú" class="pf-wide"></td>
        <td class="pf-actions-cell"><button type="button" data-act="save" class="btn-primary">Lưu</button>
          <button type="button" data-act="cancel">Hủy</button></td></tr>`;
    }
    const pnl = isNum(p.pnl_pct) ? `<span class="${changeClass(p.pnl_pct)}">${pct1(p.pnl_pct)}</span>
      <small class="muted">${isNum(p.pnl) ? fmt.signed(p.pnl, "VND") : ""}</small>` : "—";
    const stop = isNum(p.stop_loss) ? `${money(p.stop_loss)}<small class="muted">${pct1(p.stop_distance_pct)}</small>` : '<span class="muted">—</span>';
    const take = isNum(p.take_profit) ? `<span class="${p.take_profit_hit ? "pf-info" : ""}">${money(p.take_profit)}${p.take_profit_hit ? " ✓" : ""}</span>` : '<span class="muted">—</span>';
    const sig = st.board.signals[p.symbol];
    const rows = [`<tr data-pid="${p.id}">
      <td>${symLink(p.symbol, p.ticker)}</td>
      <td class="num">${qtyText(p.qty)}</td>
      <td class="num">${money(p.avg_cost)}</td>
      <td class="num">${money(p.close)}<small class="${changeClass(p.change_pct)}">${pct1(p.change_pct)}</small></td>
      <td class="num">${pnl}</td>
      <td class="num">${stop}</td>
      <td class="num">${take}</td>
      ${signalCell(p.level, p.level_name, p.summary, key)}
      <td class="pf-note-cell">${esc(p.note || "")}</td>
      <td class="pf-actions-cell"><button type="button" data-act="edit" title="Sửa" aria-label="Sửa ${esc(p.symbol)}">✎</button>
        <button type="button" data-act="delete" title="Xóa" aria-label="Xóa ${esc(p.symbol)}" class="pf-danger">✕</button></td></tr>`];
    if (st.open.has(key)) {
      const extra = p.take_profit_hit ? [`Chạm giá chặn lãi ${money(p.take_profit)}`] : [];
      rows.push(`<tr class="pf-detail-row"><td colspan="10">${detailHtml(sig, p.stop_hit ? [p.summary, ...extra] : extra)}</td></tr>`);
    }
    return rows.join("");
  }

  /* Khách đang chọn đứng đầu, sau đó mọi khách đã ghim (ưu tiên cao trước), mỗi khách một khung đầy đủ danh mục. */
  function renderClientBody() {
    const body = $("pf-client-body");
    if (!st.board.clients.length) {
      body.innerHTML = '<p class="muted pf-empty">Chưa có khách. Bấm “+ Thêm khách” để bắt đầu.</p>';
      return;
    }
    const c = currentClient();
    const pinned = st.board.clients.filter((x) => markOf(x.id).pin && x !== c).sort(byMark);
    body.innerHTML = (c ? clientBox(c) : '<p class="muted pf-empty">Gõ hoặc chọn một khách ở ô trên.</p>') +
      (pinned.length ? `<h3 class="pf-pinned-h"><span class="pf-star">★</span> Khách đã ghim · ${pinned.length}</h3>` +
        pinned.map((x) => clientBox(x)).join("") : "");
  }

  function clientBox(c) {
    const m = markOf(c.id);
    const rows = sortRows(c.positions, "clients");
    const prio = PRIORITIES.map(([n, name]) =>
      `<button type="button" class="pf-sw-btn" data-act="prio" data-prio="${n}" aria-pressed="${m.prio === n}"
        title="${m.prio === n ? "Bấm lần nữa để bỏ màu" : `Ưu tiên ${n} · ${name}`}" aria-label="Ưu tiên ${n}, ${name}"><i class="pf-sw prio-${n}"></i></button>`).join("");
    // Khách ghim sao: khung riêng (viền, thanh đầu khung), người dùng yêu cầu 26/12/2026. Khách chưa ghim hiện liền trong tab.
    return `<article class="pf-cbox${m.pin ? " pinned" : ""}${prioClass(c.id)}" data-cid="${c.id}" aria-label="Danh mục khách ${esc(c.code)}">
      <header class="pf-client-head">
        <button type="button" class="pf-star-btn${m.pin ? " on" : ""}" data-act="pin" aria-pressed="${!!m.pin}"
          title="${m.pin ? "Bỏ ghim" : "Ghim: hiện thành khung riêng, luôn có ở tab này"}" aria-label="Ghim khách ${esc(c.code)}">${m.pin ? "★" : "☆"}</button>
        <h2>${esc(c.code)}</h2>
        <span class="pf-prio-pick" role="group" aria-label="Màu ưu tiên">${prio}</span>
        <span class="pf-cbox-stats">
          <span><b>${c.positions.length}</b> mã</span>
          <span>Giá trị <b>${isNum(c.value) ? money(c.value) + " đ" : "—"}</b></span>
          ${levelDots(c) ? `<span class="pf-cbox-dots" title="Số mã theo mức tín hiệu">${levelDots(c)}</span>` : ""}
        </span>
        <span class="pf-head-btns"><button type="button" data-act="rename">Đổi mã khách</button>
          <button type="button" data-act="delete-client" class="pf-danger">Xóa khách</button></span>
      </header>
      <div class="pf-cbox-body">
      <textarea class="pf-client-note" data-cid="${c.id}" rows="1" maxlength="2000" aria-label="Ghi chú về khách ${esc(c.code)}"
        placeholder="Ghi chú về khách (tự lưu khi rời ô)">${esc(c.note || "")}</textarea>
      <div class="table-wrap pf-scroll"><table class="grid pf-table"><thead><tr>
        ${th("clients", "symbol", "Mã")}${th("clients", "qty", "KL", true)}${th("clients", "avg_cost", "Giá vốn", true)}
        ${th("clients", "close", "Giá", true)}${th("clients", "pnl_pct", "Lãi/lỗ", true)}${th("clients", "stop_distance_pct", "Cắt lỗ", true)}
        <th class="num">Chặn lãi</th>${th("clients", "level", "Tín hiệu")}<th>Ghi chú</th><th></th>
      </tr></thead><tbody>${rows.map(positionRow).join("") || '<tr><td colspan="10" class="empty">Khách chưa có mã nào.</td></tr>'}</tbody></table></div>
      <form class="pf-row pf-add-pos pf-pos-form" data-cid="${c.id}" autocomplete="off">
        <input name="symbol" required maxlength="20" placeholder="Mã (FPT)" aria-label="Mã" class="pf-sym">
        <input name="qty" inputmode="numeric" data-num="int" placeholder="Khối lượng" aria-label="Khối lượng" class="pf-num">
        <input name="avg_cost" inputmode="decimal" data-num placeholder="Giá vốn" title="Giá vốn, đồng: gõ 24300 tự thành 24.300; số lẻ dùng dấu phẩy" aria-label="Giá vốn" class="pf-num">
        <input name="stop_loss" inputmode="decimal" data-num placeholder="Cắt lỗ" aria-label="Giá cắt lỗ" class="pf-num">
        <input name="take_profit" inputmode="decimal" data-num placeholder="Chặn lãi" aria-label="Giá chặn lãi" class="pf-num">
        <input name="note" maxlength="500" placeholder="Ghi chú" aria-label="Ghi chú" class="pf-grow">
        <button type="submit" class="btn-primary">+ Thêm mã</button>
      </form>
      </div></article>`;
  }

  const NUM_FIELDS = { qty: "Khối lượng", avg_cost: "Giá vốn", stop_loss: "Giá cắt lỗ", take_profit: "Giá chặn lãi" };

  function readPosition(container) {
    const out = {};
    for (const [name, label] of Object.entries(NUM_FIELDS)) {
      const el = container.querySelector(`[name="${name}"]`);
      if (!el) continue;
      const v = vnNum.parse(el.value);
      if (Number.isNaN(v)) throw new Error(`${label} phải là số`);
      out[name] = v;
    }
    const note = container.querySelector('[name="note"]');
    if (note) out.note = note.value.trim();
    const sym = container.querySelector('[name="symbol"]');
    if (sym) out.symbol = sym.value.trim();
    return out;
  }

  async function onClientBodyClick(e) {
    const btn = e.target.closest("button");
    if (!btn) return;
    if (btn.dataset.open) return toggleOpen(btn.dataset.open, renderClientBody);
    const act = btn.dataset.act;
    const box = btn.closest(".pf-cbox"); // nhiều khung khách cùng hiện (khách đang chọn + khách ghim)
    const c = box && clientById(Number(box.dataset.cid));
    if (!c) return;
    const tr = btn.closest("tr[data-pid]");
    const pid = tr ? Number(tr.dataset.pid) : null;
    const refocus = (sel) => { // vẽ lại xong đặt con trỏ về nút vừa bấm, cho người dùng bàn phím
      const el = $("pf-client-body").querySelector(`.pf-cbox[data-cid="${c.id}"] ${sel}`);
      if (el) el.focus();
    };
    try {
      if (act === "pin") {
        setMark(c.id, { pin: !markOf(c.id).pin });
        renderClients();
        refocus('[data-act="pin"]');
      } else if (act === "prio") {
        const n = Number(btn.dataset.prio);
        setMark(c.id, { prio: markOf(c.id).prio === n ? 0 : n }); // bấm lại màu đang chọn thì bỏ màu
        renderClients();
        refocus(`[data-prio="${n}"]`);
      } else if (act === "edit") {
        st.editing = pid;
        renderClientBody();
        const first = $("pf-client-body").querySelector("tr.pf-editing input");
        if (first) first.focus();
      } else if (act === "cancel") {
        st.editing = null;
        renderClientBody();
      } else if (act === "save") {
        await send("PATCH", `client-positions/${pid}`, readPosition(tr));
        st.editing = null;
        await loadBoard();
      } else if (act === "delete") {
        const p = c.positions.find((x) => x.id === pid);
        if (!confirm(`Xóa mã ${p.symbol} khỏi danh mục khách ${c.code}?`)) return;
        await send("DELETE", `client-positions/${pid}`);
        await loadBoard();
      } else if (act === "rename") {
        const code = (prompt("Mã khách mới", c.code) || "").trim();
        if (!code || code.toUpperCase() === c.code) return;
        await send("PATCH", `clients/${c.id}`, { code });
        await loadBoard();
      } else if (act === "delete-client") {
        const typed = prompt(`Xóa khách ${c.code} cùng mọi mã và việc gắn với khách? Không lấy lại được.\nGõ ${c.code} để xác nhận:`);
        if (typed == null) return;
        await send("DELETE", `clients/${c.id}`, { confirm: typed });
        if (st.clientId === c.id) st.clientId = null;
        await loadBoard(); // loadBoard bỏ luôn ghim, màu, lịch sử của khách đã xóa
        await loadTasks();
      }
    } catch (err) {
      fail(err);
    }
  }

  async function onClientBodySubmit(e) {
    const form = e.target;
    if (!form.matches(".pf-pos-form")) return;
    e.preventDefault();
    const cid = Number(form.dataset.cid);
    try {
      await send("POST", `clients/${cid}/positions`, readPosition(form));
      await loadBoard();
      const sym = $("pf-client-body").querySelector(`.pf-pos-form[data-cid="${cid}"] [name="symbol"]`);
      if (sym) sym.focus();
    } catch (err) {
      fail(err);
    }
  }

  async function onClientBodyKey(e) {
    const tr = e.target.closest("tr.pf-editing");
    if (!tr) return;
    if (e.key === "Enter") {
      e.preventDefault();
      tr.querySelector('[data-act="save"]').click();
    } else if (e.key === "Escape") {
      st.editing = null;
      renderClientBody();
    }
  }

  async function onClientNoteBlur(e) {
    if (!e.target.matches("textarea.pf-client-note")) return;
    const c = clientById(Number(e.target.dataset.cid));
    const note = e.target.value.trim();
    if (!c || note === (c.note || "")) return;
    try {
      await send("PATCH", `clients/${c.id}`, { note });
      c.note = note || null;
      flash(e.target);
    } catch (err) {
      fail(err);
    }
  }

  function flash(el) {
    el.classList.add("pf-saved");
    setTimeout(() => el.classList.remove("pf-saved"), 900);
  }

  function toggleOpen(key, rerender) {
    st.open.has(key) ? st.open.delete(key) : st.open.add(key);
    rerender();
  }

  function openClientForm(show) {
    $("pf-client-form").hidden = !show;
    if (show) {
      $("pf-client-code").value = "";
      $("pf-client-note").value = "";
      $("pf-client-code").focus();
    }
  }

  async function onClientFormSubmit(e) {
    e.preventDefault();
    try {
      const c = await send("POST", "clients", { code: $("pf-client-code").value, note: $("pf-client-note").value });
      openClientForm(false);
      st.clientId = c.id;
      addRecent(c.id);
      await loadBoard();
      bounce($("pf-client-body").querySelector(".pf-cbox"));
    } catch (err) {
      fail(err);
    }
  }

  /* ---------- Tab Tổng hợp ---------- */
  function renderSummary() {
    const body = $("pf-summary-body");
    const rows = sortRows(st.board.symbols, "summary");
    if (!rows.length) {
      body.innerHTML = '<p class="muted pf-empty">Chưa khách nào có mã.</p>';
      return;
    }
    body.innerHTML = `<div class="table-wrap pf-scroll"><table class="grid pf-table" id="pf-sum-table"><thead><tr>
      ${th("summary", "symbol", "Mã")}${th("summary", "client_count", "Khách giữ")}${th("summary", "qty", "Tổng KL", true)}
      ${th("summary", "avg_cost", "Giá vốn BQ", true)}${th("summary", "close", "Giá", true)}${th("summary", "pnl_pct", "Lãi/lỗ", true)}
      ${th("summary", "value", "Giá trị", true)}${th("summary", "level", "Tín hiệu")}${th("summary", "note", "Ghi chú riêng")}
    </tr></thead><tbody>${rows.map(summaryRow).join("")}</tbody></table></div>`;
  }

  function summaryRow(s) {
    const key = `s${s.symbol}`;
    const clientsHtml = s.clients.map((c) =>
      `<button type="button" class="pf-mini-client ${c.level ? esc(c.level) : ""}" data-goto="${c.id}" title="${esc(c.code)}: ${qtyText(c.qty)} cp">${esc(c.code)}</button>`).join("");
    const extra = s.stop_hits.length ? `<small class="pf-bad">Thủng cắt lỗ: ${esc(s.stop_hits.join(", "))}</small>` : "";
    const rows = [`<tr data-sym="${esc(s.symbol)}">
      <td>${symLink(s.symbol, s.ticker)}${s.name ? `<small class="muted pf-name">${esc(s.name)}</small>` : ""}</td>
      <td class="pf-clients-cell"><span class="muted">${s.client_count}</span> ${clientsHtml}</td>
      <td class="num">${qtyText(s.qty)}</td>
      <td class="num">${money(s.avg_cost)}</td>
      <td class="num">${money(s.close)}<small class="${changeClass(s.change_pct)}">${pct1(s.change_pct)}</small></td>
      <td class="num"><span class="${changeClass(s.pnl_pct)}">${pct1(s.pnl_pct)}</span></td>
      <td class="num">${isNum(s.value) ? fmt.compact(s.value) : "—"}</td>
      ${signalCell(s.level, s.level_name, s.summary, key, extra)}
      <td class="pf-note-edit"><textarea rows="1" maxlength="2000" data-note="${esc(s.symbol)}" aria-label="Ghi chú riêng ${esc(s.symbol)}"
        placeholder="Thêm ghi chú…">${esc(s.note || "")}</textarea></td></tr>`];
    if (st.open.has(key)) {
      const extraNotes = [];
      if (s.stop_hits.length) extraNotes.push(`Khách thủng giá cắt lỗ: ${s.stop_hits.join(", ")}`);
      if (s.take_profit_hits.length) extraNotes.push(`Khách chạm giá chặn lãi: ${s.take_profit_hits.join(", ")}`);
      rows.push(`<tr class="pf-detail-row"><td colspan="9">${detailHtml(st.board.signals[s.symbol], extraNotes)}</td></tr>`);
    }
    return rows.join("");
  }

  function onSummaryClick(e) {
    const btn = e.target.closest("button");
    if (!btn) return;
    if (btn.dataset.open) return toggleOpen(btn.dataset.open, renderSummary);
    if (btn.dataset.goto) showClient(Number(btn.dataset.goto));
  }

  async function onNoteBlur(e) {
    const el = e.target;
    if (!el.dataset || !el.dataset.note) return;
    const sym = el.dataset.note;
    const row = st.board.symbols.find((s) => s.symbol === sym);
    const note = el.value.trim();
    if (!row || note === (row.note || "")) return;
    try {
      await send("PUT", `portfolio/notes/${encodeURIComponent(sym)}`, { note });
      row.note = note || null;
      flash(el);
    } catch (err) {
      fail(err);
    }
  }

  /* ---------- Tab ---------- */
  function selectTab(tab) {
    st.tab = tab;
    document.querySelectorAll(".pf-tabs [data-tab]").forEach((b) => {
      const on = b.dataset.tab === tab;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", String(on));
    });
    $("pf-tab-clients").hidden = tab !== "clients";
    $("pf-tab-summary").hidden = tab !== "summary";
    saveHash();
  }

  function saveHash() {
    const h = `#tab=${st.tab}${st.clientId ? `&khach=${st.clientId}` : ""}`;
    if (location.hash !== h) history.replaceState(null, "", h);
  }

  function readHash() {
    const q = new URLSearchParams(location.hash.slice(1));
    if (q.get("tab") === "summary") st.tab = "summary";
    const id = Number(q.get("khach"));
    if (id) st.clientId = id;
  }

  /* ---------- Việc cần xử lý ---------- */
  async function loadTasks() {
    try {
      st.tasks = (await api("portfolio/tasks")).tasks;
      renderTasks();
    } catch (err) {
      fail(err);
    }
  }

  function clientOptions(selected) {
    const list = (st.board && st.board.clients) || [];
    return '<option value="">— Việc chung —</option>' +
      list.map((c) => `<option value="${c.id}"${c.id === selected ? " selected" : ""}>${esc(c.code)}</option>`).join("");
  }

  function statusOptions(selected) {
    return st.session.rules.task_statuses.map(([code, name]) =>
      `<option value="${code}"${code === selected ? " selected" : ""}>${esc(name)}</option>`).join("");
  }

  function taskFormHtml(t = {}) {
    return `<input name="title" required maxlength="200" placeholder="Việc cần làm" aria-label="Tiêu đề" value="${esc(t.title || "")}">
      <div class="pf-row">
        <select name="client_id" aria-label="Khách">${clientOptions(t.client_id)}</select>
        <input name="symbol" maxlength="20" placeholder="Mã (tùy chọn)" aria-label="Mã" value="${esc(t.symbol || "")}" class="pf-sym">
        <input name="due_date" type="date" aria-label="Hạn" value="${esc(t.due_date || "")}">
        ${t.id ? `<select name="status" aria-label="Trạng thái">${statusOptions(t.status)}</select>` : ""}
      </div>
      <textarea name="content" rows="3" maxlength="2000" placeholder="Nội dung, ghi chú" aria-label="Nội dung">${esc(t.content || "")}</textarea>
      <div class="pf-row"><button type="submit" class="btn-primary">Lưu</button><button type="button" data-act="task-cancel">Hủy</button></div>`;
  }

  function readTask(form) {
    const get = (n) => form.querySelector(`[name="${n}"]`);
    const out = {
      title: get("title").value, content: get("content").value,
      client_id: get("client_id").value ? Number(get("client_id").value) : null,
      symbol: get("symbol").value.trim(), due_date: get("due_date").value || null,
    };
    if (get("status")) out.status = get("status").value;
    return out;
  }

  function taskCard(t, i, n) {
    if (st.editingTask === t.id) return `<form class="pf-task pf-task-form" data-tid="${t.id}">${taskFormHtml(t)}</form>`;
    const overdue = t.due_date && t.status !== "xong" && t.due_date < todayIso();
    const meta = [
      t.client_code ? `<button type="button" class="pf-link" data-goto="${t.client_id}">${esc(t.client_code)}</button>` : "",
      t.symbol ? `<b>${esc(t.symbol)}</b>` : "",
      t.due_date ? `<span class="${overdue ? "pf-bad" : "muted"}">${overdue ? "Quá hạn " : "Hạn "}${dateVn(t.due_date)}</span>` : "",
    ].filter(Boolean).join(" · ");
    return `<article class="pf-task ${esc(t.status)}" data-tid="${t.id}">
      <div class="pf-task-top">
        <span class="pf-grip" title="Kéo để xếp thứ tự" aria-hidden="true">⋮⋮</span>
        <h3>${esc(t.title)}</h3>
        <span class="pf-task-btns">
          <button type="button" data-act="up" aria-label="Lên" title="Lên"${i === 0 ? " disabled" : ""}>▲</button>
          <button type="button" data-act="down" aria-label="Xuống" title="Xuống"${i === n - 1 ? " disabled" : ""}>▼</button>
          <button type="button" data-act="task-edit" aria-label="Sửa" title="Sửa">✎</button>
          <button type="button" data-act="task-delete" aria-label="Xóa" title="Xóa" class="pf-danger">✕</button>
        </span>
      </div>
      ${meta ? `<div class="pf-task-meta">${meta}</div>` : ""}
      ${t.content ? `<p class="pf-task-content">${esc(t.content)}</p>` : ""}
      <select data-status="${t.id}" aria-label="Trạng thái" class="pf-task-status">${statusOptions(t.status)}</select>
    </article>`;
  }

  function visibleTasks() {
    return st.hideDone ? st.tasks.filter((t) => t.status !== "xong") : st.tasks;
  }

  function renderTasks() {
    if (!st.session) return;
    const form = $("pf-task-form");
    form.hidden = !st.addingTask;
    if (st.addingTask && !form.dataset.ready) {
      form.innerHTML = taskFormHtml();
      form.dataset.ready = "1";
    }
    const list = visibleTasks();
    const done = st.tasks.length - list.length;
    $("pf-task-list").innerHTML = list.map((t, i) => taskCard(t, i, list.length)).join("") ||
      `<p class="muted pf-empty">${st.tasks.length ? "Mọi việc đã xong." : "Chưa có việc nào."}</p>`;
    if (done) $("pf-task-list").insertAdjacentHTML("beforeend", `<p class="muted pf-hint">Đang ẩn ${done} việc xong.</p>`);
  }

  async function saveOrder(ids) {
    // ids: thứ tự mới của các việc đang hiện; việc đang ẩn (xong) giữ vị trí tương đối phía sau
    const hidden = st.tasks.filter((t) => !ids.includes(t.id)).map((t) => t.id);
    const all = [...ids, ...hidden];
    st.tasks.sort((a, b) => all.indexOf(a.id) - all.indexOf(b.id));
    renderTasks();
    try {
      st.tasks = (await send("PUT", "portfolio/tasks/order", { ids: all })).tasks;
      renderTasks();
    } catch (err) {
      fail(err);
      loadTasks();
    }
  }

  async function onTaskClick(e) {
    const btn = e.target.closest("button");
    if (!btn) return;
    if (btn.dataset.goto) return showClient(Number(btn.dataset.goto));
    const card = btn.closest("[data-tid]");
    const tid = card ? Number(card.dataset.tid) : null;
    const act = btn.dataset.act;
    try {
      if (act === "task-cancel") {
        if (card) st.editingTask = null;
        else {
          st.addingTask = false;
          $("pf-task-form").dataset.ready = ""; // lần mở sau dựng lại để danh sách khách mới nhất
        }
        renderTasks();
      } else if (act === "task-edit") {
        st.editingTask = tid;
        renderTasks();
        const f = $("pf-task-list").querySelector(`form[data-tid="${tid}"] [name="title"]`);
        if (f) f.focus();
      } else if (act === "task-delete") {
        const t = st.tasks.find((x) => x.id === tid);
        if (!confirm(`Xóa việc “${t.title}”?`)) return;
        await send("DELETE", `portfolio/tasks/${tid}`);
        st.tasks = st.tasks.filter((x) => x.id !== tid);
        renderTasks();
      } else if (act === "up" || act === "down") {
        const ids = visibleTasks().map((t) => t.id);
        const i = ids.indexOf(tid), j = act === "up" ? i - 1 : i + 1;
        if (j < 0 || j >= ids.length) return;
        [ids[i], ids[j]] = [ids[j], ids[i]];
        await saveOrder(ids);
      }
    } catch (err) {
      fail(err);
    }
  }

  async function onTaskSubmit(e) {
    const form = e.target.closest("form");
    if (!form) return;
    e.preventDefault();
    try {
      if (form.id === "pf-task-form") {
        await send("POST", "portfolio/tasks", readTask(form));
        st.addingTask = false;
        form.dataset.ready = "";
        form.innerHTML = "";
      } else {
        await send("PATCH", `portfolio/tasks/${form.dataset.tid}`, readTask(form));
        st.editingTask = null;
      }
      await loadTasks();
    } catch (err) {
      fail(err);
    }
  }

  async function onTaskStatus(e) {
    const tid = Number(e.target.dataset.status);
    if (!tid) return;
    try {
      const t = await send("PATCH", `portfolio/tasks/${tid}`, { status: e.target.value });
      const i = st.tasks.findIndex((x) => x.id === tid);
      if (i >= 0) st.tasks[i] = t;
      renderTasks();
    } catch (err) {
      fail(err);
    }
  }

  /* Kéo thả: chỉ kéo được khi bắt đầu từ tay nắm ⋮⋮, để chọn chữ, bấm ô trạng thái vẫn bình thường. */
  let dragId = null;
  function initDrag() {
    const list = $("pf-task-list");
    list.addEventListener("pointerdown", (e) => {
      const card = e.target.closest("article.pf-task");
      if (card) card.draggable = !!e.target.closest(".pf-grip");
    });
    list.addEventListener("dragstart", (e) => {
      const card = e.target.closest("article.pf-task");
      if (!card) return;
      dragId = Number(card.dataset.tid);
      card.classList.add("pf-dragging");
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", String(dragId));
    });
    list.addEventListener("dragover", (e) => {
      if (dragId == null) return;
      e.preventDefault();
      const over = e.target.closest("article.pf-task");
      const dragging = list.querySelector(".pf-dragging");
      if (!over || !dragging || over === dragging) return;
      const r = over.getBoundingClientRect();
      over.parentNode.insertBefore(dragging, e.clientY < r.top + r.height / 2 ? over : over.nextSibling);
    });
    list.addEventListener("dragend", () => {
      const dragging = list.querySelector(".pf-dragging");
      if (dragging) {
        dragging.classList.remove("pf-dragging");
        dragging.draggable = false;
      }
      if (dragId == null) return;
      dragId = null;
      const ids = [...list.querySelectorAll("[data-tid]")].map((x) => Number(x.dataset.tid));
      const before = visibleTasks().map((t) => t.id);
      if (ids.join(",") !== before.join(",")) saveOrder(ids);
    });
  }

  /* ---------- Ô tra cứu ---------- */
  const SEARCH_MAX = 8; // tối đa mỗi nhóm kết quả
  /* So khớp không phân biệt hoa thường, có dấu hay không: "ghi chu" khớp "Ghi chú", "dien" khớp "Điện". */
  const fold = (t) => String(t ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/gi, "d").toLowerCase();

  /* Điểm khớp: 0 = bắt đầu bằng chữ gõ, 1 = chứa ở phần chính (mã, tiêu đề), 2 = chứa ở phần phụ (tên, ghi chú). null = không khớp. */
  function matchScore(q, main, others) {
    const m = fold(main);
    if (m.startsWith(q)) return 0;
    if (m.includes(q)) return 1;
    return others.some((x) => fold(x).includes(q)) ? 2 : null;
  }

  function pickTop(items) {
    return items.filter((x) => x.score != null).sort((a, b) => a.score - b.score || (a.key < b.key ? -1 : 1)).slice(0, SEARCH_MAX);
  }

  function searchResults(text) {
    const q = fold(text.trim());
    if (!q || !st.board) return [];
    const clients = pickTop(st.board.clients.map((c) => {
      // Khách đang giữ mã gõ vào (hoặc ghi chú của mã khớp) cũng hiện, bấm vào thì tới đúng dòng mã đó.
      const held = c.positions.filter((p) => fold(p.symbol).startsWith(q) || fold(p.note).includes(q));
      let score = matchScore(q, c.code, [c.note]);
      if (score == null && held.length) score = 2;
      return {
        kind: "client", id: c.id, pid: held.length ? held[0].id : null, key: c.code, score,
        html: `<b>${esc(c.code)}</b><span class="muted">${c.positions.length} mã` +
          `${held.length ? " · giữ " + esc(held.map((p) => p.symbol).join(", ")) : c.note ? " · " + esc(c.note) : ""}</span>`,
      };
    }));
    const symbols = pickTop(st.board.symbols.map((s) => ({
      kind: "symbol", id: s.symbol, key: s.symbol, score: matchScore(q, s.symbol, [s.name, s.note]),
      html: `<b>${esc(s.symbol)}</b>${levelChip(s.level, s.level_name)}<span class="muted">${esc(s.clients.map((c) => c.code).join(", "))}` +
        `${s.name ? " · " + esc(s.name) : ""}</span>`,
    })));
    const tasks = pickTop(st.tasks.map((t) => ({
      kind: "task", id: t.id, key: t.title, score: matchScore(q, t.title, [t.symbol, t.client_code, t.content]),
      html: `<b>${esc(t.title)}</b><span class="muted">${esc([t.client_code, t.symbol, st.statusNames[t.status]].filter(Boolean).join(" · "))}</span>`,
    })));
    return [["Khách hàng", clients], ["Mã cổ phiếu trong danh mục", symbols], ["Việc cần xử lý", tasks]].filter(([, list]) => list.length);
  }

  function renderSearch() {
    const input = $("pf-search"), box = $("pf-search-list");
    const text = input.value.trim();
    if (!text) return closeSearch();
    const groups = searchResults(text);
    st.found = groups.flatMap(([, list]) => list);
    st.foundAt = st.found.length ? 0 : -1;
    let n = 0;
    box.innerHTML = groups.map(([title, list]) => `<div class="pf-sr-group">${title}</div>` + list.map((x) =>
      `<button type="button" role="option" id="pf-sr-${n}" class="pf-sr" data-i="${n++}" tabindex="-1">${x.html}</button>`).join("")).join("") ||
      `<p class="pf-sr-empty">Không thấy “${esc(text)}” trong khách, mã đang giữ, ghi chú hay việc.</p>`;
    box.hidden = false;
    input.setAttribute("aria-expanded", "true");
    markActive();
  }

  function markActive() {
    $("pf-search-list").querySelectorAll(".pf-sr").forEach((b) => {
      const on = Number(b.dataset.i) === st.foundAt;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", String(on));
      if (on) b.scrollIntoView({ block: "nearest" });
    });
    const input = $("pf-search");
    st.foundAt >= 0 ? input.setAttribute("aria-activedescendant", `pf-sr-${st.foundAt}`) : input.removeAttribute("aria-activedescendant");
  }

  function closeSearch() {
    $("pf-search-list").hidden = true;
    $("pf-search").setAttribute("aria-expanded", "false");
    $("pf-search").removeAttribute("aria-activedescendant");
    st.found = [];
    st.foundAt = -1;
  }

  /* Tô sáng chỗ vừa nhảy tới trong chốc lát để mắt dễ thấy. */
  function spotlight(el) {
    if (!el) return;
    el.scrollIntoView({ block: "center", behavior: "smooth" });
    el.classList.remove("pf-hit");
    void el.offsetWidth; // chạy lại hiệu ứng khi chọn cùng một chỗ lần nữa
    el.classList.add("pf-hit");
  }

  function openFound(x) {
    closeSearch();
    if (!x) return;
    if (x.kind === "client") {
      showClient(x.id, false);
      const body = $("pf-client-body");
      spotlight((x.pid && body.querySelector(`tr[data-pid="${x.pid}"]`)) || body.querySelector(`.pf-cbox[data-cid="${x.id}"] .pf-client-head`));
    } else if (x.kind === "symbol") {
      st.open.add(`s${x.id}`);
      selectTab("summary");
      renderSummary();
      spotlight([...$("pf-summary-body").querySelectorAll("tr[data-sym]")].find((tr) => tr.dataset.sym === x.id));
    } else if (x.kind === "task") {
      const t = st.tasks.find((y) => y.id === x.id);
      if (t && t.status === "xong" && st.hideDone) { // việc xong đang bị ẩn: bỏ ẩn để thấy được
        st.hideDone = false;
        $("pf-hide-done").checked = false;
        saveJson(HIDE_DONE_KEY, false);
      }
      renderTasks();
      spotlight($("pf-task-list").querySelector(`article[data-tid="${x.id}"]`));
    }
  }

  function onSearchKey(e) {
    const n = st.found.length;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if ($("pf-search-list").hidden) return renderSearch();
      if (!n) return;
      e.preventDefault();
      st.foundAt = (st.foundAt + (e.key === "ArrowDown" ? 1 : -1) + n) % n;
      markActive();
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (!$("pf-search-list").hidden) openFound(st.found[st.foundAt]);
      else renderSearch();
    } else if (e.key === "Escape") {
      if (!$("pf-search-list").hidden) closeSearch();
      else $("pf-search").value = "";
    }
  }

  /* ---------- Khởi động ---------- */
  function bind() {
    $("pf-login-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await send("POST", "portfolio/login", { password: $("pf-password").value });
        $("pf-password").value = "";
        showError("");
        await start();
      } catch (err) {
        showError(err.message);
      }
    });
    $("pf-logout").addEventListener("click", async () => {
      await send("POST", "portfolio/logout").catch(() => null);
      showLogin();
    });
    const search = $("pf-search");
    search.addEventListener("input", renderSearch);
    search.addEventListener("keydown", onSearchKey);
    search.addEventListener("focus", () => { if (search.value.trim()) renderSearch(); });
    $("pf-search-list").addEventListener("mousedown", (e) => e.preventDefault()); // giữ con trỏ trong ô khi bấm kết quả
    $("pf-search-list").addEventListener("click", (e) => {
      const b = e.target.closest(".pf-sr");
      if (b) openFound(st.found[Number(b.dataset.i)]);
    });
    document.addEventListener("click", (e) => { if (!e.target.closest(".pf-search")) closeSearch(); });
    $("pf-reload").addEventListener("click", loadBoard);
    $("pf-saved-filter").addEventListener("change", onFilterChange);
    document.querySelector(".pf-tabs").addEventListener("click", (e) => {
      const b = e.target.closest("[data-tab]");
      if (b) selectTab(b.dataset.tab);
    });
    $("pf-client-add").addEventListener("click", () => openClientForm(true));
    $("pf-recent").addEventListener("click", (e) => {
      const b = e.target.closest("[data-client]");
      if (b) showClient(Number(b.dataset.client));
    });
    const pick = $("pf-pick-input");
    let selectOnUp = false; // bấm chuột vào ô lần đầu: chọn hết chữ để gõ là thay mã cũ (Chrome bỏ chọn khi nhả chuột)
    pick.addEventListener("mousedown", () => { selectOnUp = document.activeElement !== pick; });
    pick.addEventListener("mouseup", (e) => { if (selectOnUp) e.preventDefault(); selectOnUp = false; });
    pick.addEventListener("focus", () => { pick.select(); openPick(); });
    pick.addEventListener("click", () => { if ($("pf-pick-list").hidden) openPick(); });
    pick.addEventListener("input", () => { st.pick.typed = true; openPick(); });
    pick.addEventListener("keydown", onPickKey);
    pick.addEventListener("blur", () => closePick());
    $("pf-pick-toggle").addEventListener("mousedown", (e) => e.preventDefault()); // không làm ô mất con trỏ
    $("pf-pick-toggle").addEventListener("click", () => {
      if (!$("pf-pick-list").hidden) return closePick();
      if (document.activeElement === pick) openPick();
      else pick.focus(); // focus tự mở danh sách
    });
    $("pf-pick-list").addEventListener("mousedown", (e) => e.preventDefault());
    $("pf-pick-list").addEventListener("click", (e) => {
      const b = e.target.closest(".pf-pk");
      if (b) choosePick(st.pick.items[Number(b.dataset.i)]);
    });
    $("pf-client-form").addEventListener("submit", onClientFormSubmit);
    $("pf-client-cancel").addEventListener("click", () => openClientForm(false));
    const cb = $("pf-client-body");
    cb.addEventListener("click", onClientBodyClick);
    cb.addEventListener("submit", onClientBodySubmit);
    cb.addEventListener("keydown", onClientBodyKey);
    cb.addEventListener("focusout", onClientNoteBlur);
    const sb = $("pf-summary-body");
    sb.addEventListener("click", onSummaryClick);
    sb.addEventListener("focusout", onNoteBlur);
    for (const el of [cb, sb]) {
      el.addEventListener("click", onSortClick);
      el.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.matches("th[data-sort]")) onSortClick(e); });
    }
    $("pf-hide-done").checked = !!st.hideDone;
    $("pf-hide-done").addEventListener("change", (e) => {
      st.hideDone = e.target.checked;
      saveJson(HIDE_DONE_KEY, st.hideDone);
      renderTasks();
    });
    $("pf-task-add").addEventListener("click", () => {
      st.addingTask = true;
      renderTasks();
      const t = $("pf-task-form").querySelector('[name="title"]');
      if (t) t.focus();
    });
    const tl = $("pf-task-list"), tf = $("pf-task-form");
    for (const el of [tl, tf]) {
      el.addEventListener("click", onTaskClick);
      el.addEventListener("submit", onTaskSubmit);
    }
    tl.addEventListener("change", (e) => { if (e.target.dataset.status) onTaskStatus(e); });
    initDrag();
  }

  async function start() {
    if (!(await loadSession())) return;
    selectTab(st.tab);
    await loadFilters();
    await Promise.all([loadBoard(), loadTasks()]);
  }

  readHash();
  bind();
  start().catch(fail);
})();
