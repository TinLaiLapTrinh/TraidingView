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
   - 28/12/2026 thêm theo ảnh mẫu bảng PMS/RMS (người dùng chốt): mỗi khách có tiền hai tiểu khoản (TK thường, TK margin kèm dư
     nợ), thẻ NAV / Tiền / Sức mua / Tạm tính / Heat, cột tiểu khoản, ngành, khả dụng T+2.5, tỷ trọng NAV, rủi ro chạm cắt lỗ;
     nút Mua/Bán ghi sổ lệnh (KL, giá vốn, tiền tự cập nhật; ô gợi ý KL theo khung hạn mức và chế độ thị trường). Tab Tổng hợp có
     thẻ tổng mọi khách. Tab Rủi ro & hiệu suất: đồng hồ Heat, khung hạn mức (sửa, lưu), 8 chỉ số, đường NAV so VNINDEX gốc 100,
     bảng lợi nhuận tháng, tỷ trọng ngành so trần, bảng rủi ro từng mã.
   Mọi con số và tín hiệu tính ở máy chủ (services/portfolio.py, portfolio_risk.py); trang này chỉ hiển thị và gửi form. */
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
    adding: null,         // id khách đang mở ô nhập tay mã đang giữ
    trade: null,          // ô ghi lệnh đang mở: { cid, side, account, symbol }
    tradeLogs: new Set(), // id khách đang mở Sổ lệnh
    sizeSeq: 0,           // gợi ý KL: bỏ kết quả của yêu cầu cũ
    risk: { scope: "all", perf: null, seq: 0, chart: null, series: null, chartKey: "" }, // tab Rủi ro & hiệu suất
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
  const num1 = (v) => (isNum(v) ? v.toLocaleString("vi-VN", { maximumFractionDigits: 1 }) : "—");
  const num2 = (v) => (isNum(v) ? v.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "—");
  const qtyText = (v) => (isNum(v) ? v.toLocaleString("vi-VN") : "—");
  const pct1 = (v) => (isNum(v) ? (v > 0 ? "+" : "") + v.toLocaleString("vi-VN", { maximumFractionDigits: 1 }) + "%" : "—");
  const dateVn = (iso) => (iso ? iso.split("-").reverse().join("/") : "—");
  const pctPlain = (v, d = 1) => (isNum(v) ? v.toLocaleString("vi-VN", { maximumFractionDigits: d }) + "%" : "—");
  /* Tiền gọn như ảnh mẫu: 2,2 tỷ / 500 tr / 12.300 đ. */
  function moneyShort(v) {
    if (!isNum(v)) return "—";
    const a = Math.abs(v);
    if (a >= 1e9) return (v / 1e9).toLocaleString("vi-VN", { maximumFractionDigits: 2 }) + " tỷ";
    if (a >= 1e6) return (v / 1e6).toLocaleString("vi-VN", { maximumFractionDigits: 1 }) + " tr";
    return money(v) + " đ";
  }
  /* % so với trần: làm tròn ra bằng trần mà thực ra vượt thì thêm chữ số lẻ (20,04% không hiện thành "20% vượt trần 20%"). */
  function pctVsCap(v, cap) {
    let d = 1;
    while (d < 3 && isNum(v) && pctPlain(v, d) === pctPlain(cap, d)) d++;
    return pctPlain(v, d);
  }
  const signedShort = (v) => (isNum(v) ? (v > 0 ? "+" : "") + moneyShort(v) : "—");
  const accountName = (code) => ((st.session.rules.accounts || []).find(([k]) => k === code) || [])[1] || code;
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
      aiDataChanged(); // ô AI: câu hỏi kế tiếp dùng số mới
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
      renderSpread();
      renderRisk();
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
    note: (r) => r.note || "", account: (r) => r.account || "", weight_pct: (r) => r.weight_pct, risk: (r) => r.risk,
    strength: (r) => ((st.board.metrics || {})[r.symbol] || {}).strength,
  };

  function sortRows(rows, which) {
    const { key, dir } = st.sort[which] || { key: "symbol", dir: 1 };
    const get = which === "people" || which === "spread" ? (r) => r[key] : SORTERS[key] || SORTERS.symbol;
    return [...rows].sort((a, b) => {
      const x = get(a), y = get(b);
      const xn = x == null || x === "" || x !== x, yn = y == null || y === "" || y !== y;
      if (xn !== yn) return xn ? 1 : -1; // ô trống luôn xuống cuối
      if (!xn && x !== y) return (x < y ? -1 : 1) * dir;
      const p = a.symbol || a.code, q = b.symbol || b.code;
      return p < q ? -1 : p > q ? 1 : 0;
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
    ({ clients: renderClientBody, summary: renderSummary, people: renderSpread, spread: renderSpread })[which]();
  }

  /* ---------- Thẻ tiền, NAV, Heat (người dùng chốt 28/12/2026 theo ảnh mẫu bảng PMS/RMS) ---------- */
  /* Một thẻ: NAV lớn, dưới là Tiền / Sức mua / Tạm tính / Heat. edit = id khách: ô tiền, dư nợ sửa được (rời ô là lưu). */
  /* Ba tiểu khoản thành một bảng ba dòng (31/12/2026, người dùng muốn gọn hơn): trước là ba thẻ cao gấp đôi mà cùng các con số. */
  function accountRow(v, edit = null, main = false) {
    const cashKey = v.kind === "thuong" ? "cash_normal" : v.kind === "margin" ? "cash_margin" : null;
    const cashInput = (key, value, label) =>
      `<input class="pf-cash" data-cash="${key}" data-cid="${edit}" value="${esc(vnNum.input(value, 0))}" inputmode="numeric" data-num="int"
        placeholder="Chưa nhập" aria-label="${label}" title="${label}, đồng. Sửa tay coi như nạp/rút tiền: không tính vào lãi lỗ">`;
    const cash = edit && cashKey ? cashInput(cashKey, v.cash, `Tiền ${v.name}`) : `<b>${v.cash_missing ? '<span class="muted">chưa nhập</span>' : moneyShort(v.cash)}</b>`;
    const debt = v.kind === "margin" && edit ? cashInput("margin_debt", v.debt, "Dư nợ margin")
      : v.kind !== "thuong" && isNum(v.debt) ? `<b>${moneyShort(v.debt)}</b>` : '<span class="muted">—</span>';
    const cap = st.board.limits.heat_pct;
    const over = isNum(v.heat_pct) && v.heat_pct > cap;
    const power = v.kind === "margin" ? `NAV ÷ ${st.session.rules.margin_initial_pct}% ký quỹ ban đầu − giá trị cổ phiếu; công ty chứng khoán cho vay theo từng mã nên có thể thấp hơn`
      : "Tiền mặt tiểu khoản";
    return `<tr class="${main ? "main" : ""}">
      <th scope="row">${esc(v.name)} <span class="muted">${v.count} mã</span></th>
      <td class="num pf-acc-nav">${moneyShort(v.nav)}</td>
      <td class="num">${cash}</td><td class="num">${debt}</td>
      <td class="num" title="${main ? "" : power}">${moneyShort(v.buying_power)}</td>
      <td class="num"><b class="${changeClass(v.pnl)}">${signedShort(v.pnl)}</b></td>
      <td class="num pf-heat-cell${over ? " over" : ""}" title="Rủi ro chạm cắt lỗ ${moneyShort(v.risk)}${v.no_stop ? `; ${v.no_stop} mã chưa đặt cắt lỗ nên chưa tính` : ""}">
        <b>${pctPlain(v.heat_pct, 2)}</b>${main ? ` <span class="muted">/ ${pctPlain(cap)}</span><span class="pf-heat-track" role="meter" aria-valuemin="0" aria-valuemax="${cap}"
          aria-valuenow="${isNum(v.heat_pct) ? v.heat_pct : 0}" aria-label="Heat so với trần"><i style="width:${(isNum(v.heat_pct) ? Math.min(100, (v.heat_pct / cap) * 100) : 0).toFixed(1)}%"></i></span>` : ""}</td></tr>`;
  }

  function accountCards(total, views, edit = null) {
    return `<div class="table-wrap pf-scroll pf-accts"><table class="grid pf-table"><thead><tr><th>Tài khoản</th>
      <th class="num" title="NAV = tiền + giá trị cổ phiếu (giá đóng cửa trong kho) − dư nợ">NAV</th><th class="num">Tiền</th><th class="num">Dư nợ</th>
      <th class="num">Sức mua</th><th class="num" title="Lãi/lỗ chưa chốt của mã đang giữ (giá đóng cửa − giá vốn)">Tạm tính</th>
      <th class="num" title="Tổng tiền mất thêm nếu mọi mã về đúng giá cắt lỗ, % NAV, so với trần của khung hạn mức">Heat</th></tr></thead>
      <tbody>${accountRow(total, null, true)}${views.map((v) => accountRow(v, edit)).join("")}</tbody></table></div>`;
  }

  /* Một dòng số phân hóa của khách (services/portfolio_spread.py). */
  const SPREAD_TIPS = {
    effective: "Số mã hiệu dụng: vốn chia không đều thì nhỏ hơn số mã thật. 5 mã mà một mã chiếm 80% thì chỉ bằng khoảng 1,5 mã chia đều",
    beta: "Beta trên NAV: VN-Index đổi 1% thì NAV thường đổi chừng này %. Có tiền mặt thì thấp xuống, vay margin thì cao lên. Đo trên 120 phiên gần nhất",
    vol: "Mức dao động của NAV quy về một năm nếu giữ đúng tỷ trọng này. Đo trên 120 phiên gần nhất",
    gap: "Lãi/lỗ % của mã tốt nhất trừ mã xấu nhất: càng lớn danh mục càng phân hóa",
    strength: "Sức mạnh giá 0–100: thứ hạng tăng giá 20 và 60 phiên so với mọi mã, 100 là khỏe nhất",
    vs_index: "% thay đổi 60 phiên trừ % thay đổi của VN-Index, bình quân theo giá trị (điểm %)",
  };
  function spreadLine(s) {
    if (!s) return "";
    const it = (label, value, tip = "") => `<span title="${esc(tip)}">${label} <b>${value}</b></span>`;
    return `<p class="pf-spread">${it("Lãi/lỗ", `<i class="${changeClass(s.pnl_pct)}">${pct1(s.pnl_pct)}</i>`, "Lãi/lỗ chưa chốt trên tổng giá vốn")}
      ${s.gap == null ? "" : it("Phân hóa", `${pct1(s.best[1])} ${esc(s.best[0])} / ${pct1(s.worst[1])} ${esc(s.worst[0])}`, SPREAD_TIPS.gap)}
      ${it("Mã hiệu dụng", `${num1(s.effective)}/${s.symbols}`, SPREAD_TIPS.effective)}
      ${it("Beta", num2(s.beta), SPREAD_TIPS.beta)}${it("Biến động", pctPlain(s.vol), SPREAD_TIPS.vol)}
      ${it("Sức mạnh", isNum(s.strength) ? Math.round(s.strength) : "—", SPREAD_TIPS.strength)}</p>`;
  }

  function warningList(list) {
    return list && list.length ? `<ul class="pf-warns" aria-label="Cảnh báo">${list.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>` : "";
  }

  function regimeLine() {
    const r = st.board.regime;
    if (!r) return "";
    const cls = r.code === "phong_thu" ? "pf-bad" : r.code === "than_trong" ? "pf-warn" : r.code ? "pf-ok" : "muted";
    const name = (r.name || "").toUpperCase() + (r.lock_buy ? " · KHÓA MUA" : "");
    return `<p class="pf-regime">Chế độ thị trường: <b class="${cls}">${esc(name)}</b> — định cỡ tự động <b>${pctPlain(r.risk_pct)}</b> NAV/lệnh
      <small class="muted">${esc(r.reason || "")}</small></p>`;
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
      ${levelChip(level, levelName)}<span class="pf-sum" title="${esc(summary || "")}">${esc(summary || "")}</span>${extra}</button></td>`;
  }

  /* ---------- Tab Từng khách ---------- */
  function renderClients() {
    renderPicker();
    renderRecent();
    renderClientBody();
    renderAiScope(); // ô Trợ lý danh mục: "Khách đang xem" đổi theo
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

  function accountSelect(name, selected, label = "Tiểu khoản") {
    return `<select name="${name}" aria-label="${label}">${st.session.rules.accounts.map(([k, n]) =>
      `<option value="${k}"${k === selected ? " selected" : ""}>${esc(n)}</option>`).join("")}</select>`;
  }

  function positionRow(p) {
    const key = `p${p.id}`;
    if (st.editing === p.id) {
      const inp = (name, value, ph) => // ô số tự chèn dấu chấm ngăn nghìn khi gõ (common.js, vnNum)
        `<input name="${name}" value="${esc(vnNum.input(value))}" placeholder="${ph}" class="pf-num" inputmode="${name === "qty" ? "numeric" : "decimal"}"
          data-num="${name === "qty" ? "int" : ""}" aria-label="${ph}">`;
      return `<tr class="pf-editing" data-pid="${p.id}">
        <td>${symLink(p.symbol, p.ticker)}${accountSelect("account", p.account)}</td>
        <td class="num">${inp("qty", p.qty, "Khối lượng")}</td>
        <td class="num">${inp("avg_cost", p.avg_cost, "Giá vốn")}</td>
        <td class="num">${money(p.close)}</td><td></td><td></td><td></td>
        <td class="num">${inp("stop_loss", p.stop_loss, "Cắt lỗ")}${inp("take_profit", p.take_profit, "Chặn lãi")}</td><td></td>
        <td><input name="note" value="${esc(p.note ?? "")}" maxlength="500" placeholder="Ghi chú" aria-label="Ghi chú" class="pf-wide"></td>
        <td class="pf-actions-cell"><button type="button" data-act="save" class="btn-primary" title="Sửa tay khối lượng coi như chuyển chứng khoán vào/ra (không tính lãi lỗ); mua bán thật thì dùng nút Mua, Bán">Lưu</button>
          <button type="button" data-act="cancel">Hủy</button></td></tr>`;
    }
    const pnl = isNum(p.pnl_pct) ? `<span class="${changeClass(p.pnl_pct)}">${pct1(p.pnl_pct)}</span>
      <small class="muted">${isNum(p.pnl) ? fmt.signed(p.pnl, "VND") : ""}</small>` : "—";
    const stop = isNum(p.stop_loss) ? `${money(p.stop_loss)}<small class="muted">${pct1(p.stop_distance_pct)}</small>` : '<span class="muted">—</span>';
    const take = isNum(p.take_profit) ? `<small class="${p.take_profit_hit ? "pf-info" : "muted"}" title="Giá chặn lãi">↑ ${money(p.take_profit)}${p.take_profit_hit ? " ✓" : ""}</small>` : "";
    const waiting = (p.pending || []).map((x) => `${qtyText(x.qty)} cp mua ${dateVn(x.date)} về ${x.ready}`).join("; ");
    const avail = isNum(p.available_qty) && p.available_qty !== p.qty
      ? `<small class="pf-warn" title="${esc(waiting)}">KD ${qtyText(p.available_qty)}</small>` : "";
    const weight = isNum(p.weight_pct) ? `<span class="${p.over_cap ? "pf-bad" : ""}" title="${p.over_cap ? `Mã này (cộng mọi tiểu khoản) chiếm ${pctPlain(p.symbol_pct)} NAV, vượt trần một mã ${pctPlain(st.board.limits.symbol_pct)}` : "% NAV của khách"}">${pctPlain(p.weight_pct)}</span>` : "—";
    const riskCell = p.stop_hit ? '<span class="pf-bad" title="Giá đã dưới giá cắt lỗ: phần lỗ đã nằm trong Lãi/lỗ, Heat không cộng thêm">đã thủng</span>'
      : isNum(p.risk) ? `${moneyShort(p.risk)}<small class="muted">${pctPlain(p.risk_pct, 2)} NAV</small>`
      : p.qty ? '<span class="muted" title="Chưa đặt giá cắt lỗ: chưa đo được rủi ro">chưa đo</span>' : "—";
    const sig = st.board.signals[p.symbol];
    const rows = [`<tr data-pid="${p.id}">
      <td>${symLink(p.symbol, p.ticker)} <span class="pf-acct ${esc(p.account)}">${esc((p.account_name || accountName(p.account)).replace("TK ", ""))}</span>
        ${p.sector ? `<small class="muted pf-name">${esc(p.sector)}</small>` : ""}</td>
      <td class="num">${qtyText(p.qty)}${avail}</td>
      <td class="num">${money(p.avg_cost)}</td>
      <td class="num">${money(p.close)}<small class="${changeClass(p.change_pct)}">${pct1(p.change_pct)}</small></td>
      <td class="num">${pnl}</td>
      <td class="num">${weight}</td>
      <td class="num">${strengthCell(p.symbol)}</td>
      <td class="num">${stop}${take}</td>
      <td class="num">${riskCell}</td>
      ${signalCell(p.level, p.level_name, p.summary, key, p.note ? `<small class="muted">Ghi chú: ${esc(p.note)}</small>` : "")}
      <td class="pf-actions-cell"><div class="pf-act-grid"><button type="button" data-act="trade-buy" class="pf-buy" title="Ghi lệnh mua thêm ${esc(p.symbol)}">Mua</button>
        <button type="button" data-act="trade-sell" class="pf-sell" title="Ghi lệnh bán ${esc(p.symbol)}">Bán</button>
        <button type="button" data-act="edit" title="Sửa tay" aria-label="Sửa ${esc(p.symbol)}">✎</button>
        <button type="button" data-act="delete" title="Xóa tay (không ghi lãi lỗ; bán thật thì dùng Bán)" aria-label="Xóa ${esc(p.symbol)}" class="pf-danger">✕</button></div></td></tr>`];
    if (st.open.has(key)) {
      const extra = p.take_profit_hit ? [`Chạm giá chặn lãi ${money(p.take_profit)}`] : [];
      if (waiting) extra.push(`Hàng chưa về: ${waiting}`);
      rows.push(`<tr class="pf-detail-row"><td colspan="${POS_COLS}">${detailHtml(sig, p.stop_hit ? [p.summary, ...extra] : extra)}</td></tr>`);
    }
    return rows.join("");
  }

  const POS_COLS = 11;

  /* Sức mạnh giá 0–100 kèm beta (rê chuột): nhìn dọc cột là thấy mã nào khỏe, mã nào yếu. */
  function strengthCell(sym) {
    const m = (st.board.metrics || {})[sym] || {};
    if (!isNum(m.strength)) return '<span class="muted" title="Chưa có sức mạnh giá: đang tính, bấm Làm mới sau vài giây">—</span>';
    return `<span class="${m.strength >= 70 ? "pf-ok" : m.strength <= 30 ? "pf-bad" : ""}" title="${esc(SPREAD_TIPS.strength)}">${m.strength}</span>
      <small class="muted" title="Beta: VN-Index đổi 1% thì mã thường đổi chừng này %">β ${num2(m.beta)}</small>`;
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
          <span>NAV <b>${moneyShort(c.total.nav)}</b></span>
          ${levelDots(c) ? `<span class="pf-cbox-dots" title="Số mã theo mức tín hiệu">${levelDots(c)}</span>` : ""}
        </span>
        <span class="pf-head-btns"><button type="button" data-act="rename">Đổi mã khách</button>
          <button type="button" data-act="delete-client" class="pf-danger">Xóa khách</button></span>
      </header>
      <div class="pf-cbox-body">
      <textarea class="pf-client-note" data-cid="${c.id}" rows="1" maxlength="2000" aria-label="Ghi chú về khách ${esc(c.code)}"
        placeholder="Ghi chú về khách (tự lưu khi rời ô)">${esc(c.note || "")}</textarea>
      ${accountCards(c.total, c.accounts, c.id)}
      ${spreadLine(c.spread)}
      ${warningList(c.warnings)}
      <div class="table-wrap pf-scroll"><table class="grid pf-table"><thead><tr>
        ${th("clients", "symbol", "Mã")}${th("clients", "qty", "KL", true)}${th("clients", "avg_cost", "Giá vốn", true)}
        ${th("clients", "close", "Giá", true)}${th("clients", "pnl_pct", "Lãi/lỗ", true)}${th("clients", "weight_pct", "Tỷ trọng", true)}
        ${th("clients", "strength", "SM", true)}${th("clients", "stop_distance_pct", "Cắt lỗ / Chặn lãi", true)}${th("clients", "risk", "Rủi ro", true)}
        ${th("clients", "level", "Tín hiệu")}<th></th>
      </tr></thead><tbody>${rows.map(positionRow).join("") || `<tr><td colspan="${POS_COLS}" class="empty">Khách chưa có mã nào.</td></tr>`}</tbody></table></div>
      <div class="pf-row pf-trade-open">
        ${st.trade && st.trade.cid === c.id ? "" : `<button type="button" data-act="trade-new" class="pf-buy" title="Ghi lệnh mua bán thật: KL, giá vốn, tiền tự cập nhật; gợi ý khối lượng theo khung hạn mức">+ Ghi lệnh Mua / Bán</button>`}
        <button type="button" data-act="add-pos" aria-expanded="${st.adding === c.id}" title="Nhập tay mã khách đã có từ trước, không tính là lệnh mua">+ Nhập mã đang giữ</button></div>
      ${st.trade && st.trade.cid === c.id ? tradeForm(c) : ""}
      <form class="pf-row pf-add-pos pf-pos-form" data-cid="${c.id}" autocomplete="off"${st.adding === c.id ? "" : " hidden"}
        title="Nhập tay mã khách đã có từ trước (coi như chuyển chứng khoán vào, không tính lãi lỗ). Mua mới thì dùng Ghi lệnh">
        <input name="symbol" required maxlength="20" placeholder="Mã (FPT)" aria-label="Mã" class="pf-sym">
        ${accountSelect("account", "thuong")}
        <input name="qty" inputmode="numeric" data-num="int" placeholder="Khối lượng" aria-label="Khối lượng" class="pf-num">
        <input name="avg_cost" inputmode="decimal" data-num placeholder="Giá vốn" title="Giá vốn, đồng: gõ 24300 tự thành 24.300; số lẻ dùng dấu phẩy" aria-label="Giá vốn" class="pf-num">
        <input name="stop_loss" inputmode="decimal" data-num placeholder="Cắt lỗ" aria-label="Giá cắt lỗ" class="pf-num">
        <input name="take_profit" inputmode="decimal" data-num placeholder="Chặn lãi" aria-label="Giá chặn lãi" class="pf-num">
        <input name="note" maxlength="500" placeholder="Ghi chú" aria-label="Ghi chú" class="pf-grow">
        <button type="submit" class="btn-primary">+ Thêm mã</button>
      </form>
      ${tradeLog(c)}
      </div></article>`;
  }

  /* ----- Ghi lệnh Mua / Bán (sổ lệnh, người dùng chốt 28/12/2026) ----- */
  function tradeForm(c) {
    const t = st.trade;
    const buy = t.side === "mua";
    const sides = st.session.rules.trade_sides.map(([k, n]) =>
      `<label class="pf-side-pick ${k}"><input type="radio" name="side" value="${k}"${k === t.side ? " checked" : ""}> ${esc(n)}</label>`).join("");
    const pos = c.positions.find((p) => p.symbol === t.symbol && p.account === t.account);
    // Ô của lệnh mua (cắt lỗ, chặn lãi, gợi ý KL) luôn có trong form, chỉ ẩn khi chọn Bán: đổi Mua/Bán không mất số đã gõ.
    return `<form class="pf-trade-form ${t.side}" data-cid="${c.id}" autocomplete="off" aria-label="Ghi lệnh cho khách ${esc(c.code)}">
      <div class="pf-row"><span class="pf-side-group" role="radiogroup" aria-label="Lệnh">${sides}</span>
        ${accountSelect("account", t.account)}
        <input name="symbol" required maxlength="20" placeholder="Mã" aria-label="Mã" class="pf-sym" value="${esc(t.symbol || "")}">
        <input name="trade_date" type="date" aria-label="Ngày khớp" value="${todayIso()}" max="${todayIso()}" title="Ngày khớp lệnh (tính hàng về T+2.5)">
        <input name="qty" inputmode="numeric" data-num="int" placeholder="Khối lượng" aria-label="Khối lượng" class="pf-num" required>
        <input name="price" inputmode="decimal" data-num placeholder="Giá khớp" aria-label="Giá khớp, đồng" class="pf-num" required>
        <input name="fee" inputmode="decimal" data-num placeholder="Phí + thuế" aria-label="Phí và thuế, đồng" class="pf-num" title="Phí, thuế của lệnh (đồng, tùy chọn): lệnh mua cộng vào giá vốn, lệnh bán trừ vào lãi">
      </div>
      <div class="pf-row">
        <input name="stop_loss" inputmode="decimal" data-num placeholder="Cắt lỗ" aria-label="Giá cắt lỗ" class="pf-num pf-buy-only"${buy ? "" : " hidden"}
          value="${esc(vnNum.input(pos ? pos.stop_loss : null))}" title="Giá cắt lỗ: dùng để gợi ý khối lượng theo rủi ro, lưu vào mã">
        <input name="take_profit" inputmode="decimal" data-num placeholder="Chặn lãi" aria-label="Giá chặn lãi" class="pf-num pf-buy-only"${buy ? "" : " hidden"}
          value="${esc(vnNum.input(pos ? pos.take_profit : null))}">
        <input name="note" maxlength="200" placeholder="Ghi chú lệnh" aria-label="Ghi chú lệnh" class="pf-grow">
        <button type="submit" class="btn-primary pf-trade-submit">${buy ? "Ghi lệnh mua" : "Ghi lệnh bán"}</button>
        <button type="button" data-act="trade-cancel">Hủy</button>
      </div>
      <div class="pf-trade-hint" aria-live="polite">${buy ? sizingHint() : sellHint(c, t.symbol, t.account)}</div>
    </form>`;
  }

  /* Lệnh bán: KL đang có, bán được ngay (T+2.5), giá vốn của mã ở tiểu khoản đang chọn. */
  function sellHint(c, symbol, account) {
    const sym = String(symbol || "").trim().toUpperCase().replace(/^.*:/, "");
    const pos = c.positions.find((p) => p.symbol === sym && p.account === account);
    if (!sym) return '<p class="pf-hint">Gõ mã cần bán.</p>';
    if (!pos) return `<p class="pf-hint pf-bad">Khách không có ${esc(sym)} ở ${esc(accountName(account))}.</p>`;
    const waiting = (pos.pending || []).map((x) => `${qtyText(x.qty)} cp về ${x.ready}`).join("; ");
    return `<p class="pf-hint">Đang có ${qtyText(pos.qty)} cp, bán được ngay <b>${qtyText(pos.available_qty)} cp</b>${waiting ? ` (chờ về: ${esc(waiting)})` : ""}.
      Giá vốn ${money(pos.avg_cost)}; lãi/lỗ đã chốt = (giá bán − giá vốn) × KL − phí.</p>`;
  }

  /* Đổi Mua/Bán, mã, tiểu khoản, giá trong ô ghi lệnh: cập nhật phần gợi ý mà không vẽ lại form. */
  function onTradeInput(form) {
    const c = clientById(Number(form.dataset.cid));
    if (!c || !st.trade) return;
    const side = (form.querySelector('[name="side"]:checked') || {}).value || "mua";
    const buy = side === "mua";
    st.trade = { ...st.trade, side, account: form.querySelector('[name="account"]').value, symbol: form.querySelector('[name="symbol"]').value.trim() };
    form.classList.toggle("mua", buy);
    form.classList.toggle("ban", !buy);
    form.querySelectorAll(".pf-buy-only").forEach((el) => { el.hidden = !buy; });
    form.querySelector(".pf-trade-submit").textContent = buy ? "Ghi lệnh mua" : "Ghi lệnh bán";
    const hint = form.querySelector(".pf-trade-hint");
    if (buy) {
      if (!hint.querySelector(".pf-size-top")) hint.innerHTML = sizingHint();
      askSizing(form);
    } else {
      st.sizeSeq++; // bỏ gợi ý KL đang chờ
      hint.innerHTML = sellHint(c, st.trade.symbol, st.trade.account);
    }
  }

  function readTrade(form) {
    const side = (form.querySelector('[name="side"]:checked') || {}).value;
    const out = { side, account: form.querySelector('[name="account"]').value, symbol: form.querySelector('[name="symbol"]').value.trim(),
      trade_date: form.querySelector('[name="trade_date"]').value, note: form.querySelector('[name="note"]').value.trim() };
    const nums = { qty: "Khối lượng", price: "Giá khớp", fee: "Phí, thuế" };
    if (side === "mua") Object.assign(nums, { stop_loss: "Giá cắt lỗ", take_profit: "Giá chặn lãi" });
    for (const [name, label] of Object.entries(nums)) {
      const v = vnNum.parse(form.querySelector(`[name="${name}"]`).value);
      if (Number.isNaN(v)) throw new Error(`${label} phải là số`);
      out[name] = v;
    }
    return out;
  }

  function sizingHint(res = null) {
    const r = st.board.regime;
    if (!res) return `<p class="pf-hint">Nhập giá khớp và giá cắt lỗ để gợi ý khối lượng. ${r ? `Chế độ ${esc(r.name)}: ${pctPlain(r.risk_pct)} NAV/lệnh.` : ""}</p>`;
    if (res.error) return `<p class="pf-hint pf-bad">${esc(res.error)}</p>`;
    const checks = res.checks.map((c) => `<li class="${c.code === res.binding ? "pf-binding" : ""}">${esc(c.name)}: <b>${qtyText(c.qty)} cp</b> <span class="muted">(${esc(c.text)})</span></li>`).join("");
    return `<div class="pf-size-top">Gợi ý <b class="pf-size-qty">${qtyText(res.qty)} cp</b>
        ${res.qty ? `<button type="button" data-act="use-size" data-qty="${res.qty}">Dùng số này</button>` : ""}
        <span class="muted">chế độ ${esc(res.regime.name)}, ${pctPlain(res.risk_pct)} NAV/lệnh; lấy số nhỏ nhất, làm tròn lô 100</span></div>
      <ul class="pf-list pf-plain pf-size-list">${checks}</ul>
      ${res.notes.length ? `<ul class="pf-warns">${res.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}`;
  }

  /* Gợi ý KL: hỏi máy chủ khi giá, cắt lỗ, tiểu khoản, mã đổi (đợi gõ xong 300 ms). */
  const askSizing = debounce(async (form) => {
    const box = form.querySelector(".pf-trade-hint");
    if (!box || !form.isConnected || !form.classList.contains("mua")) return;
    const price = vnNum.parse(form.querySelector('[name="price"]').value);
    const stop = vnNum.parse(form.querySelector('[name="stop_loss"]').value);
    if (!isNum(price) || price <= 0) { box.innerHTML = sizingHint(); return; }
    const q = new URLSearchParams({ account: form.querySelector('[name="account"]').value, price: String(price),
      symbol: form.querySelector('[name="symbol"]').value.trim() });
    if (isNum(stop) && stop > 0) q.set("stop", String(stop));
    const seq = ++st.sizeSeq;
    let res;
    try {
      res = await api(`clients/${form.dataset.cid}/sizing?${q}`);
    } catch (err) {
      res = { error: err.message };
    }
    if (seq === st.sizeSeq && form.isConnected && form.classList.contains("mua")) box.innerHTML = sizingHint(res);
  }, 300);

  function tradeLog(c) {
    const s = c.trade_stats || {};
    const open = st.tradeLogs.has(c.id);
    const rows = (c.trades || []).map((t) => `<tr data-tid="${t.id}">
      <td>${dateVn(t.trade_date)}</td><td>${esc(t.account_name || "")}</td>
      <td><span class="pf-side ${t.side}">${esc(t.side_name || t.side)}</span></td><td><b>${esc(t.symbol)}</b></td>
      <td class="num">${qtyText(t.qty)}</td><td class="num">${money(t.price)}</td><td class="num">${isNum(t.fee) ? money(t.fee) : "—"}</td>
      <td class="num">${t.side === "ban" ? money(t.cost_basis) : ""}</td>
      <td class="num">${t.side === "ban" ? `<span class="${changeClass(t.realized_pnl)}">${isNum(t.realized_pnl) ? fmt.signed(t.realized_pnl, "VND") : "chưa có giá vốn"}</span>` : ""}</td>
      <td class="pf-note-cell">${esc(t.note || "")}${t.cash_change == null ? '<small class="muted">chưa nhập tiền nên không trừ/cộng tiền</small>' : ""}</td>
      <td class="pf-actions-cell"><button type="button" data-act="trade-delete" class="pf-danger" title="Hủy lệnh ghi nhầm: trả KL, giá vốn, tiền về như trước">Hủy</button></td></tr>`).join("");
    return `<details class="pf-trades" data-cid="${c.id}"${open ? " open" : ""}>
      <summary>Sổ lệnh <span class="muted">(${(c.trades || []).length} lệnh${s.trades ? ` · lãi đã chốt <b class="${changeClass(s.realized)}">${signedShort(s.realized)}</b> · Winrate ${pctPlain(s.winrate)}` : ""})</span></summary>
      <div class="table-wrap pf-scroll"><table class="grid pf-table"><thead><tr><th>Ngày</th><th>TK</th><th>Lệnh</th><th>Mã</th>
        <th class="num">KL</th><th class="num">Giá</th><th class="num">Phí, thuế</th><th class="num">Giá vốn lúc bán</th><th class="num">Lãi/lỗ đã chốt</th>
        <th>Ghi chú</th><th></th></tr></thead>
        <tbody>${rows || '<tr><td colspan="11" class="empty">Chưa ghi lệnh nào. Bấm “+ Ghi lệnh Mua / Bán”.</td></tr>'}</tbody></table></div>
    </details>`;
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
    const acc = container.querySelector('[name="account"]');
    if (acc) out.account = acc.value;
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
    const focusTrade = (name) => {
      const el = $("pf-client-body").querySelector(`.pf-trade-form[data-cid="${c.id}"] [name="${name}"]`);
      if (el) el.focus();
    };
    const refocus = (sel) => { // vẽ lại xong đặt con trỏ về nút vừa bấm, cho người dùng bàn phím
      const el = $("pf-client-body").querySelector(`.pf-cbox[data-cid="${c.id}"] ${sel}`);
      if (el) el.focus();
    };
    try {
      if (act === "trade-new") {
        st.trade = { cid: c.id, side: "mua", account: "thuong", symbol: "" };
        renderClientBody();
        focusTrade("symbol");
      } else if (act === "add-pos") {
        st.adding = st.adding === c.id ? null : c.id;
        renderClientBody();
        const el = $("pf-client-body").querySelector(`.pf-add-pos[data-cid="${c.id}"]:not([hidden]) [name="symbol"]`);
        if (el) el.focus();
      } else if (act === "trade-buy" || act === "trade-sell") {
        const p = c.positions.find((x) => x.id === pid);
        st.trade = { cid: c.id, side: act === "trade-buy" ? "mua" : "ban", account: p.account, symbol: p.symbol };
        renderClientBody();
        focusTrade("qty");
      } else if (act === "trade-cancel") {
        st.trade = null;
        st.sizeSeq++;
        renderClientBody();
      } else if (act === "use-size") {
        const form = btn.closest("form");
        form.querySelector('[name="qty"]').value = vnNum.input(Number(btn.dataset.qty), 0);
        form.querySelector('[name="price"]').focus();
      } else if (act === "trade-delete") {
        const tid = Number(btn.closest("tr[data-tid]").dataset.tid);
        const t = c.trades.find((x) => x.id === tid);
        if (!confirm(`Hủy lệnh ${t.side_name} ${qtyText(t.qty)} ${t.symbol} ngày ${dateVn(t.trade_date)} của ${c.code}?
` +
          "Khối lượng, giá vốn, tiền trả về như trước lệnh.")) return;
        await send("DELETE", `client-trades/${tid}`);
        await loadBoard();
      } else if (act === "pin") {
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
    if (form.matches(".pf-trade-form")) return onTradeSubmit(e);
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

  async function onTradeSubmit(e) {
    e.preventDefault();
    const form = e.target;
    const cid = Number(form.dataset.cid);
    const btn = form.querySelector(".pf-trade-submit");
    try {
      const body = readTrade(form);
      btn.disabled = true;
      const t = await send("POST", `clients/${cid}/trades`, body);
      st.trade = null;
      st.tradeLogs.add(cid); // mở Sổ lệnh để thấy lệnh vừa ghi
      await loadBoard();
      flashNote(`Đã ghi lệnh ${t.side_name.toLowerCase()} ${qtyText(t.qty)} ${t.symbol} giá ${money(t.price)}` +
        (t.side === "ban" && isNum(t.realized_pnl) ? `, lãi/lỗ đã chốt ${fmt.signed(t.realized_pnl, "VND")} đ` : "") +
        (t.removed ? `. Đã bán hết ${t.symbol}: mã rời danh mục` : "") +
        (t.cash_change == null ? ". Tiểu khoản chưa nhập tiền nên chưa trừ/cộng tiền" : ""));
    } catch (err) {
      fail(err);
    } finally {
      btn.disabled = false;
    }
  }

  /* Ô tiền, dư nợ trong thẻ tiểu khoản: đổi số thì lưu (sửa tay = nạp/rút, không tính lãi lỗ). */
  async function onCashChange(e) {
    const el = e.target;
    if (!el.matches("input.pf-cash")) return;
    const c = clientById(Number(el.dataset.cid));
    const v = vnNum.parse(el.value);
    if (!c) return;
    if (Number.isNaN(v)) return fail(new Error("Số tiền phải là số"));
    if (v === c[el.dataset.cash]) return;
    try {
      await send("PATCH", `clients/${c.id}`, { [el.dataset.cash]: v });
      await loadBoard();
      const again = $("pf-client-body").querySelector(`.pf-cbox[data-cid="${c.id}"] input[data-cash="${el.dataset.cash}"]`);
      if (again) flash(again);
    } catch (err) {
      fail(err);
    }
  }

  function flashNote(text) {
    const el = $("pf-flash");
    el.textContent = text;
    el.hidden = false;
    clearTimeout(flashNote.timer);
    flashNote.timer = setTimeout(() => { el.hidden = true; }, 6000);
  }

  async function onClientBodyKey(e) {
    if (e.key === "Enter" && e.target.matches("input.pf-cash")) {
      e.preventDefault();
      e.target.blur(); // rời ô thì sự kiện change lưu số
      return;
    }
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
    const tot = st.board.totals;
    $("pf-summary-cards").innerHTML = st.board.clients.length
      ? accountCards(tot.total, tot.accounts) + spreadLine(tot.spread) + warningList(tot.warnings) : "";
    const rows = sortRows(st.board.symbols, "summary");
    if (!rows.length) {
      body.innerHTML = '<p class="muted pf-empty">Chưa khách nào có mã.</p>';
      return;
    }
    body.innerHTML = `<div class="table-wrap pf-scroll"><table class="grid pf-table" id="pf-sum-table"><thead><tr>
      ${th("summary", "symbol", "Mã")}${th("summary", "client_count", "Khách giữ")}${th("summary", "qty", "Tổng KL", true)}
      ${th("summary", "avg_cost", "Giá vốn BQ", true)}${th("summary", "close", "Giá", true)}${th("summary", "pnl_pct", "Lãi/lỗ", true)}
      ${th("summary", "value", "Giá trị", true)}${th("summary", "weight_pct", "Tỷ trọng", true)}${th("summary", "risk", "Rủi ro", true)}
      ${th("summary", "level", "Tín hiệu")}${th("summary", "note", "Ghi chú riêng")}
    </tr></thead><tbody>${rows.map(summaryRow).join("")}</tbody></table></div>`;
  }

  const SUM_COLS = 11;

  function summaryRow(s) {
    const key = `s${s.symbol}`;
    const clientsHtml = s.clients.map((c) =>
      `<button type="button" class="pf-mini-client ${c.level ? esc(c.level) : ""}" data-goto="${c.id}" title="${esc(c.code)}: ${qtyText(c.qty)} cp">${esc(c.code)}</button>`).join("");
    const extra = s.stop_hits.length ? `<small class="pf-bad">Thủng cắt lỗ: ${esc(s.stop_hits.join(", "))}</small>` : "";
    const weight = isNum(s.weight_pct) ? `<span class="${s.over_cap ? "pf-bad" : ""}" title="${s.over_cap
      ? "Có khách giữ mã này vượt trần một mã (tính trên NAV của khách đó)" : "% NAV mọi khách"}">${pctPlain(s.weight_pct)}</span>` : "—";
    const riskCell = s.risk === 0 && s.stop_hits.length ? '<span class="pf-bad" title="Giá đã dưới giá cắt lỗ của khách">đã thủng</span>'
      : isNum(s.risk) ? moneyShort(s.risk) : "";
    const noStop = s.no_stop && s.no_stop.length ? `<small class="pf-warn" title="Khách chưa đặt giá cắt lỗ: rủi ro chưa tính phần này">chưa cắt lỗ: ${esc(s.no_stop.join(", "))}</small>` : "";
    const rows = [`<tr data-sym="${esc(s.symbol)}">
      <td>${symLink(s.symbol, s.ticker)}${s.name ? `<small class="muted pf-name">${esc(s.name)}</small>` : ""}${s.sector ? `<small class="muted pf-name">${esc(s.sector)}</small>` : ""}</td>
      <td class="pf-clients-cell"><span class="muted">${s.client_count}</span> ${clientsHtml}</td>
      <td class="num">${qtyText(s.qty)}</td>
      <td class="num">${money(s.avg_cost)}</td>
      <td class="num">${money(s.close)}<small class="${changeClass(s.change_pct)}">${pct1(s.change_pct)}</small></td>
      <td class="num"><span class="${changeClass(s.pnl_pct)}">${pct1(s.pnl_pct)}</span></td>
      <td class="num">${isNum(s.value) ? fmt.compact(s.value) : "—"}</td>
      <td class="num">${weight}</td>
      <td class="num">${riskCell || (noStop ? "" : "—")}${noStop}</td>
      ${signalCell(s.level, s.level_name, s.summary, key, extra)}
      <td class="pf-note-edit"><textarea rows="1" maxlength="2000" data-note="${esc(s.symbol)}" aria-label="Ghi chú riêng ${esc(s.symbol)}"
        placeholder="Thêm ghi chú…">${esc(s.note || "")}</textarea></td></tr>`];
    if (st.open.has(key)) {
      const extraNotes = [];
      if (s.stop_hits.length) extraNotes.push(`Khách thủng giá cắt lỗ: ${s.stop_hits.join(", ")}`);
      if (s.take_profit_hits.length) extraNotes.push(`Khách chạm giá chặn lãi: ${s.take_profit_hits.join(", ")}`);
      rows.push(`<tr class="pf-detail-row"><td colspan="${SUM_COLS}">${detailHtml(st.board.signals[s.symbol], extraNotes)}</td></tr>`);
    }
    return rows.join("");
  }

  /* ---------- Tab Phân hóa (người dùng yêu cầu 31/12/2026) ----------
     Bảng trên: mỗi khách một dòng, so các khách với nhau. Bảng dưới: mỗi mã một dòng, so các mã với nhau và với VN-Index. */
  const bar = (v, max) => { // vạch lệch trái (lỗ), phải (lãi) quanh giữa ô: nhìn dọc cột là thấy phân hóa
    if (!isNum(v)) return "—";
    const w = max ? Math.min(50, (Math.abs(v) / max) * 50) : 0;
    return `<span class="pf-div" aria-hidden="true"><i class="${changeClass(v)}" style="${v < 0 ? "right" : "left"}:50%;width:${w.toFixed(1)}%"></i></span><span class="${changeClass(v)}">${pct1(v)}</span>`;
  };
  const maxAbs = (rows, key) => Math.max(0, ...rows.map((r) => (isNum(r[key]) ? Math.abs(r[key]) : 0)));
  const smClass = (v) => (isNum(v) ? (v >= 70 ? "pf-ok" : v <= 30 ? "pf-bad" : "") : "muted");
  const thTip = (which, key, label, tip) => th(which, key, label, true).replace("<th ", `<th title="${esc(tip)}" `);

  function renderSpread() {
    if (!st.board) return;
    const b = st.board;
    const people = b.clients.filter((c) => c.spread).map((c) => ({ ...c.spread, id: c.id, code: c.code, nav: c.total.nav, heat: c.total.heat_pct,
      over: isNum(c.total.heat_pct) && c.total.heat_pct > b.limits.heat_pct }));
    $("pf-spread-cards").innerHTML = spreadLine(b.totals.spread);
    const pMax = maxAbs(people, "pnl_pct");
    const row = (r) => `<tr><td><button type="button" class="pf-link" data-goto="${r.id}">${esc(r.code)}</button></td>
      <td class="num">${moneyShort(r.nav)}</td><td class="num pf-bar-cell">${bar(r.pnl_pct, pMax)}</td>
      <td class="num">${r.gap == null ? "—" : num1(r.gap)}${r.best ? `<small class="muted">${esc(r.best[0])} ${pct1(r.best[1])}${r.gap == null ? "" : ` / ${esc(r.worst[0])} ${pct1(r.worst[1])}`}</small>` : ""}</td>
      <td class="num">${num1(r.effective)}<small class="muted">/ ${r.symbols} mã</small></td>
      <td class="num">${pctPlain(r.cash_pct)}</td><td class="num">${r.debt_pct ? pctPlain(r.debt_pct) : "—"}</td>
      <td class="num ${r.over ? "pf-bad" : ""}">${pctPlain(r.heat)}</td><td class="num">${num2(r.beta)}</td><td class="num">${pctPlain(r.vol)}</td>
      <td class="num ${smClass(r.strength)}">${isNum(r.strength) ? Math.round(r.strength) : "—"}</td><td class="num ${changeClass(r.vs_index)}">${isNum(r.vs_index) ? pct1(r.vs_index).replace("%", "") : "—"}</td></tr>`;
    $("pf-spread-clients").innerHTML = people.length ? `<div class="table-wrap pf-scroll"><table class="grid pf-table"><thead><tr>
      ${th("people", "code", "Khách")}${th("people", "nav", "NAV", true)}${thTip("people", "pnl_pct", "Lãi/lỗ", "Lãi/lỗ chưa chốt trên tổng giá vốn")}
      ${thTip("people", "gap", "Chênh tốt – xấu", SPREAD_TIPS.gap)}${thTip("people", "effective", "Mã hiệu dụng", SPREAD_TIPS.effective)}
      ${thTip("people", "cash_pct", "Tiền", "Tiền trên tổng tiền và cổ phiếu")}${thTip("people", "debt_pct", "Nợ/NAV", "Dư nợ margin trên NAV")}
      ${thTip("people", "heat", "Heat", "Tổng tiền mất thêm nếu mọi mã về giá cắt lỗ, % NAV")}${thTip("people", "beta", "Beta", SPREAD_TIPS.beta)}
      ${thTip("people", "vol", "Biến động", SPREAD_TIPS.vol)}${thTip("people", "strength", "SM", SPREAD_TIPS.strength)}${thTip("people", "vs_index", "3T so VNI", SPREAD_TIPS.vs_index)}
    </tr></thead><tbody>${sortRows(people, "people").map(row).join("")}</tbody></table></div>` : '<p class="muted pf-empty">Chưa khách nào giữ mã có giá.</p>';

    const sel = $("pf-spread-scope");
    const scope = b.clients.some((c) => String(c.id) === sel.value) ? sel.value : "all";
    sel.innerHTML = '<option value="all">Mọi khách</option>' + b.clients.map((c) => `<option value="${c.id}">${esc(c.code)}</option>`).join("");
    sel.value = scope;
    const c = scope === "all" ? null : clientById(Number(scope));
    const nav = (c ? c.total : b.totals.total).nav;
    const rows = b.symbols.map((s) => {
      const mine = b.clients.filter((x) => !c || x === c).flatMap((x) => x.positions.filter((p) => p.symbol === s.symbol && p.qty));
      if (!mine.length) return null;
      const sum = (key) => (mine.some((p) => isNum(p[key])) ? mine.reduce((t, p) => t + (p[key] || 0), 0) : null);
      const pnl = sum("pnl"), value = sum("value");
      const cost = mine.reduce((t, p) => t + (isNum(p.pnl) && isNum(p.value) ? p.value - p.pnl : 0), 0);
      return { ...(b.metrics[s.symbol] || {}), symbol: s.symbol, ticker: s.ticker, sector: s.sector, pnl_pct: cost > 0 ? (pnl / cost) * 100 : null,
        weight: nav > 0 && isNum(value) ? (value / nav) * 100 : null, contrib: nav > 0 && isNum(pnl) ? (pnl / nav) * 100 : null };
    }).filter(Boolean);
    const max = { pnl_pct: maxAbs(rows, "pnl_pct"), contrib: maxAbs(rows, "contrib"), vs_index: maxAbs(rows, "vs_index") };
    $("pf-spread-symbols").innerHTML = rows.length ? `<div class="table-wrap pf-scroll"><table class="grid pf-table"><thead><tr>
      ${th("spread", "symbol", "Mã")}${thTip("spread", "weight", "Tỷ trọng", "% NAV của phạm vi đang chọn")}${th("spread", "pnl_pct", "Lãi/lỗ", true)}
      ${thTip("spread", "contrib", "Góp vào NAV", "Lãi/lỗ của mã bằng bao nhiêu % NAV: mã nào thật sự kéo, mã nào thật sự làm mất tiền")}
      ${thTip("spread", "ret_short", "1 tháng", "% thay đổi 20 phiên")}${thTip("spread", "ret_long", "3 tháng", "% thay đổi 60 phiên")}
      ${thTip("spread", "vs_index", "3T so VNI", "% thay đổi 60 phiên trừ % thay đổi của VN-Index (điểm %)")}
      ${thTip("spread", "beta", "Beta", "VN-Index đổi 1% thì mã thường đổi chừng này %, đo 120 phiên gần nhất")}
      ${thTip("spread", "vol", "Biến động", "Mức dao động quy về một năm, đo 120 phiên gần nhất")}${thTip("spread", "strength", "SM", SPREAD_TIPS.strength)}
    </tr></thead><tbody>${sortRows(rows, "spread").map((r) => `<tr><td>${symLink(r.symbol, r.ticker)}${r.sector ? `<small class="muted pf-name">${esc(r.sector)}</small>` : ""}</td>
      <td class="num">${pctPlain(r.weight)}</td><td class="num pf-bar-cell">${bar(r.pnl_pct, max.pnl_pct)}</td><td class="num pf-bar-cell">${bar(r.contrib, max.contrib)}</td>
      <td class="num ${changeClass(r.ret_short)}">${pct1(r.ret_short)}</td><td class="num ${changeClass(r.ret_long)}">${pct1(r.ret_long)}</td>
      <td class="num pf-bar-cell">${bar(r.vs_index, max.vs_index)}</td><td class="num">${num2(r.beta)}</td><td class="num">${pctPlain(r.vol)}</td>
      <td class="num ${smClass(r.strength)}">${isNum(r.strength) ? r.strength : "—"}</td></tr>`).join("")}</tbody></table></div>` : '<p class="muted pf-empty">Chưa có mã nào đang giữ.</p>';
  }

  /* ---------- Nhập, xuất file (người dùng yêu cầu 31/12/2026) ----------
     Máy chủ đọc file và so với danh mục (services/portfolio_io.py): lần gọi đầu chỉ xem trước, bấm Ghi mới lưu. */
  const io = { name: "", file: "", seq: 0 };

  async function onExport() {
    const btn = $("pf-export");
    btn.disabled = true;
    try { // tải qua fetch để lỗi (hết phiên đăng nhập...) hiện trên trang thay vì mở trang JSON
      const res = await fetch("/api/portfolio/export");
      if (!res.ok) throw Object.assign(new Error(((await res.json().catch(() => null)) || {}).error || `Lỗi ${res.status}`), { status: res.status });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await res.blob());
      a.download = (/filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") || "") || [])[1] || "danh-muc.xlsx";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    } catch (err) {
      fail(err);
    } finally {
      btn.disabled = false;
    }
  }

  function openImport() {
    Object.assign(io, { name: "", file: "" });
    io.seq++;
    $("pf-io-file").value = "";
    $("pf-io-result").innerHTML = "";
    $("pf-io-apply").disabled = true;
    const cur = currentClient();
    $("pf-io-client").innerHTML = '<option value="">(không gán)</option>' + st.board.clients.map((c) =>
      `<option value="${esc(c.code)}"${c === cur ? " selected" : ""}>${esc(c.code)}</option>`).join("");
    $("pf-io").showModal();
  }

  const importBody = (apply) => ({ name: io.name, file: io.file, mode: $("pf-io-mode").value, unit: Number($("pf-io-unit").value),
    client: $("pf-io-client").value, apply });

  async function previewImport() {
    if (!io.file) return;
    const seq = ++io.seq;
    const box = $("pf-io-result");
    $("pf-io-apply").disabled = true;
    box.innerHTML = '<p class="muted">Đang đọc file…</p>';
    try {
      const r = await send("POST", "portfolio/import", importBody(false));
      if (seq !== io.seq) return;
      box.innerHTML = importHtml(r);
      $("pf-io-apply").disabled = !r.can_apply;
    } catch (err) {
      if (seq === io.seq) box.innerHTML = `<p class="pf-bad">${esc(err.message)}</p>`;
    }
  }

  function importHtml(r) {
    const n = r.counts;
    const say = [[n.clients_new, "khách mới"], [n.cash, "khách đổi tiền, ghi chú"], [n.add, "mã thêm"], [n.update, "mã sửa"], [n.delete, "mã xóa"], [n.same, "mã không đổi"]]
      .filter(([k]) => k).map(([k, t]) => `<b class="${t === "mã xóa" ? "pf-bad" : ""}">${k}</b> ${t}`).join(" · ");
    const val = (v) => (v == null ? "trống" : isNum(v) ? v.toLocaleString("vi-VN") : v);
    const diff = (list) => list.map(([name, a, b]) => `${esc(name)}: ${a == null ? "" : `${esc(val(a))} → `}<b>${esc(val(b))}</b>`).join("; ");
    const names = { add: ["Thêm", "pf-ok"], update: ["Sửa", "pf-warn"], delete: ["Xóa", "pf-bad"] };
    const lines = r.clients.filter((c) => c.new || c.changes.length).map((c) =>
      `<tr><td class="${c.new ? "pf-ok" : "pf-warn"}">${c.new ? "Khách mới" : "Sửa khách"}</td><td>${esc(c.code)}</td><td colspan="2">${diff(c.changes)}</td></tr>`)
      .concat(r.rows.filter((x) => x.action !== "same").map((x) => `<tr><td class="${names[x.action][1]}">${names[x.action][0]}</td><td>${esc(x.code)}</td>
        <td><b>${esc(x.symbol)}</b> <small class="muted">${esc(x.account_name)}</small></td><td>${diff(x.changes)}</td></tr>`));
    const shown = lines.slice(0, 300);
    return `${r.errors.length ? `<div class="pf-io-err"><b>${r.errors.length} lỗi, sửa file rồi chọn lại (chưa ghi gì):</b><ul class="pf-list">${r.errors.slice(0, 50).map((e) => `<li>${esc(e)}</li>`).join("")}</ul></div>` : ""}
      ${say ? `<p>${say}</p>` : ""}${r.notes.map((t) => `<p class="muted">${esc(t)}</p>`).join("")}
      ${shown.length ? `<div class="table-wrap pf-scroll"><table class="grid pf-table"><tbody>${shown.join("")}</tbody></table></div>` : ""}
      ${lines.length > shown.length ? `<p class="muted">Còn ${lines.length - shown.length} dòng không hiện.</p>` : ""}`;
  }

  async function applyImport() {
    const btn = $("pf-io-apply");
    btn.disabled = true;
    try {
      const { counts: n } = await send("POST", "portfolio/import", importBody(true));
      $("pf-io").close();
      flashNote(`Đã ghi: ${n.clients_new} khách mới, ${n.add} mã thêm, ${n.update} mã sửa, ${n.delete} mã xóa.`);
      await loadBoard();
    } catch (err) {
      $("pf-io-result").insertAdjacentHTML("afterbegin", `<p class="pf-bad">${esc(err.message)}</p>`);
    }
  }

  function bindImport() {
    $("pf-export").addEventListener("click", onExport);
    $("pf-import").addEventListener("click", () => { if (st.board) openImport(); });
    $("pf-io-close").addEventListener("click", () => $("pf-io").close());
    $("pf-io-form").addEventListener("submit", (e) => e.preventDefault()); // Enter trong ô không đóng hộp
    $("pf-io-apply").addEventListener("click", applyImport);
    for (const id of ["pf-io-mode", "pf-io-unit", "pf-io-client"]) $(id).addEventListener("change", previewImport);
    $("pf-io-file").addEventListener("change", (e) => {
      const f = e.target.files[0];
      if (!f) return;
      const reader = new FileReader();
      reader.onload = () => {
        Object.assign(io, { name: f.name, file: String(reader.result).split(",")[1] || "" }); // bỏ phần "data:...;base64,"
        previewImport();
      };
      reader.onerror = () => { $("pf-io-result").innerHTML = '<p class="pf-bad">Không đọc được file, chọn lại.</p>'; };
      reader.readAsDataURL(f);
    });
    $("pf-spread-scope").addEventListener("change", renderSpread);
    const tab = $("pf-tab-spread");
    tab.addEventListener("click", (e) => {
      const go = e.target.closest("[data-goto]");
      if (!go) return onSortClick(e);
      selectTab("clients");
      showClient(Number(go.dataset.goto));
    });
    tab.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.matches("th[data-sort]")) onSortClick(e); });
  }

  /* ---------- Tab Rủi ro & hiệu suất (người dùng chốt 28/12/2026 theo ảnh mẫu bảng PMS/RMS) ---------- */
  const MONTHS = ["T1", "T2", "T3", "T4", "T5", "T6", "T7", "T8", "T9", "T10", "T11", "T12"];

  /* Phạm vi đang xem: null = mọi khách. Khách đã bị xóa thì về mọi khách. */
  function riskClient() {
    const id = st.risk.scope === "all" ? null : Number(st.risk.scope);
    return id ? clientById(id) || null : null;
  }

  function renderRisk() {
    if (!st.board) return;
    const sel = $("pf-risk-scope");
    if (st.risk.scope !== "all" && !riskClient()) st.risk.scope = "all";
    sel.innerHTML = `<option value="all">Toàn bộ (${st.board.clients.length} khách)</option>` +
      [...st.board.clients].sort((a, b) => a.code.localeCompare(b.code)).map((c) =>
        `<option value="${c.id}"${String(c.id) === String(st.risk.scope) ? " selected" : ""}>${esc(c.code)}</option>`).join("");
    const c = riskClient();
    const tot = st.board.totals;
    const total = c ? c.total : tot.total;
    $("pf-risk-day").textContent = st.board.data_date ? `Giá đóng cửa phiên ${dateVn(st.board.data_date)}` : "";
    $("pf-risk-cards").innerHTML = accountCards(total, c ? c.accounts : tot.accounts) + regimeLine() + warningList(c ? c.warnings : tot.warnings);
    $("pf-heat").innerHTML = heatGauge(total);
    renderLimits();
    $("pf-sectors").innerHTML = sectorBars(c ? c.sectors : tot.sectors);
    $("pf-risk-table").innerHTML = riskTable(c);
  }

  /* Đồng hồ Heat: số lớn x% / trần, thanh có vạch trần; nói rõ phần chưa đo (mã chưa đặt cắt lỗ). */
  function heatGauge(total) {
    const cap = st.board.limits.heat_pct;
    const heat = total.heat_pct;
    const over = isNum(heat) && heat > cap;
    const scaleMax = Math.max(cap * 1.5, isNum(heat) ? heat : 0); // thang dài hơn trần để thấy phần vượt
    const w = isNum(heat) ? (heat / scaleMax) * 100 : 0;
    const capAt = (cap / scaleMax) * 100;
    return `<div class="pf-gauge${over ? " over" : ""}">
      <div class="pf-gauge-num"><b>${pctPlain(heat, 2)}</b><span class="muted"> / trần ${pctPlain(cap)} NAV</span>
        <span class="pf-gauge-state ${over ? "pf-bad" : "pf-ok"}">${!isNum(heat) ? "" : over ? "⚠ Vượt trần" : "✓ Trong hạn mức"}</span></div>
      <div class="pf-gauge-track" role="meter" aria-label="Heat so với trần" aria-valuemin="0" aria-valuemax="${scaleMax.toFixed(2)}"
        aria-valuenow="${isNum(heat) ? heat : 0}" aria-valuetext="${pctPlain(heat, 2)} NAV, trần ${pctPlain(cap)}">
        <i style="width:${Math.min(100, w).toFixed(1)}%"></i><s style="left:${capAt.toFixed(1)}%" title="Trần ${pctPlain(cap)}"></s></div>
      <p class="pf-hint muted">Heat = tổng tiền mất thêm nếu mọi mã về đúng giá cắt lỗ (${moneyShort(total.risk)}) ÷ NAV.
        ${total.no_stop ? `<span class="pf-warn">${total.no_stop} mã chưa đặt cắt lỗ chưa tính vào.</span>` : ""}</p></div>`;
  }

  function renderLimits() {
    const form = $("pf-limits-form");
    if (form.contains(document.activeElement)) return; // đang gõ: không vẽ lại mất số
    const lim = st.board.limits;
    form.innerHTML = st.session.rules.limit_fields.map(([key, name, def, lo, hi]) =>
      `<label class="pf-limit"><span>${esc(name)}</span><span class="pf-limit-in">
        <input name="${key}" inputmode="decimal" data-num value="${esc(vnNum.input(lim[key]))}" aria-label="${esc(name)}, % NAV"
          title="Từ ${pctPlain(lo)} đến ${pctPlain(hi)} NAV; mặc định ${pctPlain(def)}"> %</span></label>`).join("") +
      `<button type="submit" class="btn-primary">Lưu hạn mức</button>
      <p class="pf-hint muted">% rủi ro mỗi lệnh dùng để gợi ý khối lượng khi ghi lệnh mua (chế độ Thận trọng còn một nửa, Phòng thủ khóa mua).
        Trần một mã, một ngành tính trên NAV của từng khách.</p>`;
  }

  async function onLimitsSubmit(e) {
    e.preventDefault();
    const form = e.target;
    const body = {};
    try {
      for (const [key, name] of st.session.rules.limit_fields) {
        const v = vnNum.parse(form.querySelector(`[name="${key}"]`).value);
        if (!isNum(v)) throw new Error(`${name} phải là số`);
        body[key] = v;
      }
      await send("PUT", "portfolio/limits", body);
      document.activeElement.blur();
      await loadBoard();
      flashNote("Đã lưu khung hạn mức: tỷ trọng, Heat, cảnh báo và gợi ý khối lượng đã tính lại");
    } catch (err) {
      fail(err);
    }
  }

  /* Tỷ trọng ngành: thanh ngang theo % NAV, vạch dọc là trần một ngành; vượt trần tô đỏ kèm chữ. */
  function sectorBars(list) {
    if (!list || !list.length) return '<p class="muted pf-empty">Chưa có mã nào có giá.</p>';
    const cap = st.board.limits.sector_pct;
    const top = Math.max(cap * 1.25, ...list.map((x) => x.pct || 0));
    return `<ul class="pf-sbars">${list.map((x) => {
      const w = isNum(x.pct) ? (x.pct / top) * 100 : 0;
      return `<li class="${x.over ? "over" : ""}" title="${esc(x.symbols.join(", "))}">
        <span class="pf-sbar-name">${esc(x.name)}<small class="muted">${x.symbols.length} mã</small></span>
        <span class="pf-sbar-track"><i style="width:${Math.min(100, w).toFixed(1)}%"></i><s style="left:${((cap / top) * 100).toFixed(1)}%"></s></span>
        <span class="pf-sbar-val">${x.over ? pctVsCap(x.pct, cap) : pctPlain(x.pct)}${x.over ? ' <b class="pf-bad">vượt trần</b>' : ""}</span></li>`;
    }).join("")}</ul><p class="pf-hint muted">Vạch dọc: trần một ngành ${pctPlain(cap)} NAV. Rê chuột vào ngành để xem mã.</p>`;
  }

  /* Bảng kiểm soát rủi ro từng mã: mọi khách (thêm cột Khách) hoặc một khách; rủi ro lớn trước. Tỷ trọng, rủi ro tính trên NAV
     của khách giữ mã (trần áp cho từng khách). */
  function riskTable(c) {
    const list = (c ? [c] : st.board.clients).flatMap((x) => x.positions.filter((p) => p.qty).map((p) => ({ ...p, code: x.code, cid: x.id })));
    if (!list.length) return '<p class="muted pf-empty">Chưa có mã nào đang giữ.</p>';
    list.sort((a, b) => (b.risk ?? -1) - (a.risk ?? -1) || (b.weight_pct ?? 0) - (a.weight_pct ?? 0));
    const rows = list.map((p) => {
      const waiting = (p.pending || []).map((x) => `${qtyText(x.qty)} về ${x.ready}`).join("; ");
      return `<tr>
        ${c ? "" : `<td><button type="button" class="pf-mini-client ${p.level ? esc(p.level) : ""}" data-goto="${p.cid}">${esc(p.code)}</button></td>`}
        <td><span class="pf-acct ${esc(p.account)}">${esc(p.account_name || accountName(p.account))}</span></td>
        <td>${symLink(p.symbol, p.ticker)}</td><td class="muted">${esc(p.sector || "—")}</td>
        <td class="num">${qtyText(p.qty)}</td>
        <td class="num">${qtyText(p.available_qty)}${waiting ? `<small class="pf-warn">chờ ${esc(waiting)}</small>` : ""}</td>
        <td class="num">${money(p.avg_cost)}<small class="muted">${money(p.close)}</small></td>
        <td class="num">${isNum(p.stop_loss) ? money(p.stop_loss) : '<span class="pf-warn">chưa đặt</span>'}<small class="muted">${isNum(p.take_profit) ? money(p.take_profit) : "—"}</small></td>
        <td class="num"><span class="${p.over_cap ? "pf-bad" : ""}">${pctPlain(p.weight_pct)}</span></td>
        <td class="num">${p.stop_hit ? '<span class="pf-bad">đã thủng cắt lỗ</span>' : isNum(p.risk) ? `${moneyShort(p.risk)}<small class="muted">${pctPlain(p.risk_pct, 2)} NAV</small>` : "—"}</td>
        <td class="num">${isNum(p.pnl) ? `<span class="${changeClass(p.pnl)}">${signedShort(p.pnl)}</span><small class="${changeClass(p.pnl_pct)}">${pct1(p.pnl_pct)}</small>` : "—"}</td>
        <td>${p.ticker ? `<a class="pf-chart-link" href="/symbol/${encodeURIComponent(p.ticker)}" title="Mở biểu đồ ${esc(p.symbol)}">Mở chart</a>` : ""}</td></tr>`;
    }).join("");
    return `<div class="table-wrap pf-scroll"><table class="grid pf-table pf-risk-tbl"><thead><tr>
      ${c ? "" : "<th>Khách</th>"}<th>Tiểu khoản</th><th>Mã</th><th>Ngành</th><th class="num">Tổng KL</th>
      <th class="num" title="Bán được ngay: hàng mua về từ 13:00 ngày giao dịch thứ 2 (T+2.5, chưa trừ ngày lễ)">Khả dụng T+2.5</th>
      <th class="num">Giá vốn / Giá</th><th class="num">Cắt lỗ / Chặn lãi</th><th class="num" title="% NAV của khách giữ mã">Tỷ trọng NAV</th>
      <th class="num" title="Tiền mất thêm nếu về đúng giá cắt lỗ">Rủi ro chạm cắt lỗ</th><th class="num">Lãi/lỗ tạm</th><th></th>
    </tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  /* Hiệu suất: hỏi máy chủ theo phạm vi; seq bỏ kết quả của phạm vi cũ. */
  async function loadPerf() {
    const seq = ++st.risk.seq;
    const c = riskClient();
    try {
      const res = await api(`portfolio/performance${c ? `?client=${c.id}` : ""}`);
      if (seq !== st.risk.seq) return;
      st.risk.perf = res;
      renderPerf();
    } catch (err) {
      if (seq === st.risk.seq) fail(err);
    }
  }

  function kpi(label, value, sub = "", cls = "", title = "") {
    return `<div class="pf-kpi"${title ? ` title="${esc(title)}"` : ""}><span class="pf-kpi-label">${label}</span>
      <b class="pf-kpi-val ${cls}">${value}</b>${sub ? `<small class="muted">${sub}</small>` : ""}</div>`;
  }

  function renderPerf() {
    const d = st.risk.perf;
    if (!d) return;
    const m = d.metrics;
    const a = m.allocation;
    $("pf-kpis").innerHTML = [
      kpi("Đỉnh NAV (HWM)", moneyShort(m.hwm), `${m.sessions} phiên đã chụp`, "", "NAV cao nhất trong các ảnh chụp (gồm cả tiền nạp)"),
      kpi("Max Drawdown", isNum(m.max_drawdown) ? pctPlain(m.max_drawdown, 2) : "—", "từ đỉnh, bỏ nạp/rút", m.max_drawdown < 0 ? "down" : "",
        "Mức sụt lớn nhất của đường lợi nhuận (đã loại tiền nạp/rút) so với đỉnh trước đó"),
      kpi("Sharpe", num2(m.sharpe), isNum(m.sharpe) ? "năm hóa √252, rf = 0" : `cần ${st.session.rules.min_returns} phiên`, "",
        "Lợi nhuận trung bình ngày ÷ độ lệch chuẩn × √252, lãi suất phi rủi ro coi là 0"),
      kpi("Sortino", num2(m.sortino), isNum(m.sortino) ? "chỉ tính phiên giảm" : `cần ${st.session.rules.min_returns} phiên`),
      kpi("Profit Factor", num2(m.profit_factor), m.trades ? `${m.trades} lệnh bán` : "chưa có lệnh bán", "", "Tổng lãi các lệnh bán ÷ tổng lỗ"),
      kpi("Winrate", pctPlain(m.winrate), m.trades ? `${m.wins} thắng / ${m.losses} thua` : "chưa có lệnh bán"),
      kpi("Alpha vs VNINDEX", isNum(m.alpha) ? (m.alpha > 0 ? "+" : "") + pctPlain(m.alpha, 2) : "—",
        isNum(m.return_pct) ? `quỹ ${pct1(m.return_pct)}` : "", changeClass(m.alpha),
        "Lợi nhuận quỹ trừ lợi nhuận VNINDEX cùng thời gian (chênh lệch đơn giản, chưa điều chỉnh beta)"),
      kpi("Tiền / CP", a ? `${pctPlain(a.cash_pct)} / ${pctPlain(a.stock_pct)}` : "—", "phiên chụp mới nhất", "", "Tỷ lệ tiền mặt và cổ phiếu (chưa trừ dư nợ)"),
    ].join("");
    $("pf-chart-legend").innerHTML = '<span class="pf-key fund"><i></i>Quỹ (NAV, bỏ nạp/rút)</span><span class="pf-key vni"><i></i>VNINDEX</span>';
    const ser = d.series;
    $("pf-chart-range").textContent = ser.length ? `${dateVn(ser[0].day)} – ${dateVn(ser[ser.length - 1].day)}, gốc 100` : "";
    drawNavChart(ser);
    $("pf-monthly").innerHTML = monthlyTable(d.monthly);
    $("pf-perf-notes").innerHTML = d.notes.map((n) => `<li>${esc(n)}</li>`).join("");
  }

  const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const dayTime = (iso) => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) / 1000;

  /* Đường Quỹ (màu chính, nét liền) và VNINDEX (xám, nét đứt), cùng một trục gốc 100. */
  function drawNavChart(series) {
    const box = $("pf-nav-chart");
    if (series.length < 2) {
      if (st.risk.chart) { st.risk.chart.remove(); st.risk.chart = null; st.risk.chartKey = ""; }
      box.innerHTML = `<p class="muted pf-empty">${series.length ? "Mới có 1 phiên chụp NAV." : "Chưa có ảnh chụp NAV."}
        Server tự chụp sau mỗi phiên (bước tự cập nhật) hoặc bấm “Cập nhật NAV &amp; Risk”; đường cần từ 2 phiên.</p>`;
      return;
    }
    const L = window.LightweightCharts;
    if (!L) { box.innerHTML = '<p class="muted pf-empty">Không tải được thư viện biểu đồ.</p>'; return; }
    const key = String(Theme.light);
    if (!st.risk.chart || st.risk.chartKey !== key) {
      if (st.risk.chart) st.risk.chart.remove();
      box.innerHTML = "";
      const c = Theme.chart;
      const chart = L.createChart(box, {
        autoSize: true, layout: { background: { color: c.background }, textColor: c.text, fontSize: 12, attributionLogo: true },
        grid: { vertLines: { visible: false }, horzLines: { color: c.grid } },
        rightPriceScale: { borderColor: c.border }, timeScale: { borderColor: c.border, fixLeftEdge: true, fixRightEdge: true },
        crosshair: { mode: 0 }, handleScroll: false, handleScale: false,
      });
      const fmt2 = { type: "custom", formatter: (v) => v.toLocaleString("vi-VN", { maximumFractionDigits: 2 }), minMove: 0.01 };
      const vni = chart.addSeries(L.LineSeries, { color: cssVar("--muted"), lineWidth: 2, lineStyle: 2, priceFormat: fmt2,
        priceLineVisible: false, lastValueVisible: true, title: "VNINDEX" });
      const fund = chart.addSeries(L.LineSeries, { color: cssVar("--accent"), lineWidth: 2, priceFormat: fmt2,
        priceLineVisible: false, lastValueVisible: true, title: "Quỹ" });
      fund.createPriceLine({ price: 100, color: cssVar("--border"), lineWidth: 1, lineStyle: 1, axisLabelVisible: false, title: "" });
      st.risk.chart = chart;
      st.risk.series = { fund, vni };
      st.risk.chartKey = key;
    }
    st.risk.series.fund.setData(series.map((x) => ({ time: dayTime(x.day), value: x.index })));
    st.risk.series.vni.setData(series.filter((x) => isNum(x.vni)).map((x) => ({ time: dayTime(x.day), value: x.vni })));
    st.risk.chart.timeScale().fitContent();
  }

  function monthlyTable(rows) {
    if (!rows.length) return '<p class="muted pf-empty">Chưa đủ ảnh chụp NAV để tính lợi nhuận tháng (cần từ 2 phiên).</p>';
    const cell = (v) => `<td class="num ${isNum(v) ? changeClass(v) : "muted"}">${isNum(v) ? pct1(v) : ""}</td>`;
    return `<div class="table-wrap pf-scroll"><table class="grid pf-table pf-month-tbl"><thead><tr><th>Năm</th>
      ${MONTHS.map((x) => `<th class="num">${x}</th>`).join("")}<th class="num">Cả năm</th></tr></thead>
      <tbody>${[...rows].reverse().map((r) => `<tr><th scope="row">${r.year}</th>${r.months.map(cell).join("")}${cell(r.ytd).replace("<td", '<td data-ytd="1"')}</tr>`).join("")}</tbody></table></div>
      <p class="pf-hint muted">Lợi nhuận theo thời gian (bỏ tiền nạp/rút), cộng dồn từng phiên. Cả năm = các tháng nhân dồn.</p>`;
  }

  async function onSnapClick() {
    const btn = $("pf-nav-snap");
    btn.disabled = true;
    try {
      const r = await send("POST", "portfolio/nav/snapshot");
      await loadBoard();
      await loadPerf();
      flashNote(r.day ? `Đã chụp NAV ${r.clients} khách, phiên ${dateVn(r.day)}` : "Chưa có nến nào trong kho: chưa chụp được NAV");
    } catch (err) {
      fail(err);
    } finally {
      btn.disabled = false;
    }
  }

  function onRiskClick(e) {
    const b = e.target.closest("[data-goto]");
    if (b) showClient(Number(b.dataset.goto));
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
    $("pf-tab-spread").hidden = tab !== "spread";
    $("pf-tab-risk").hidden = tab !== "risk";
    if (tab === "risk" && st.session && st.board) {
      renderRisk();
      loadPerf(); // hiệu suất chỉ tải khi mở tab
    }
    saveHash();
  }

  function saveHash() {
    const h = `#tab=${st.tab}${st.clientId ? `&khach=${st.clientId}` : ""}${st.tab === "risk" && st.risk.scope !== "all" ? `&pham-vi=${st.risk.scope}` : ""}`;
    if (location.hash !== h) history.replaceState(null, "", h);
  }

  function readHash() {
    const q = new URLSearchParams(location.hash.slice(1));
    if (["summary", "spread", "risk"].includes(q.get("tab"))) st.tab = q.get("tab");
    if (Number(q.get("pham-vi"))) st.risk.scope = q.get("pham-vi");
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

  /* ---------- Ô Trợ lý danh mục (AI) ----------
     Một ô duy nhất ở cột phải, trên Việc cần xử lý (người dùng chốt 27/12/2026). Dùng chung model với trợ lý biểu đồ: cùng
     danh sách, cùng khóa localStorage AI_MODEL_KEY nên đổi một bên thì bên kia đổi theo. Máy chủ lọc dữ liệu trước khi gửi
     (services/portfolio_ai.py); sau khi AI trả lời, số không có trong dữ liệu đã gửi được tô màu và khóa nút Sao chép.
     Bố cục gọn (người dùng yêu cầu 27/12/2026) nên không có nút Cuộc mới, Lịch sử hay hỏi nhanh. Thay vào đó mỗi phạm vi (từng
     khách, toàn bộ danh mục) giữ một cuộc hỏi đáp trong lần mở trang này, đổi khách là thấy cuộc của khách đó; tải lại trang là
     bắt đầu lại. Mỗi cuộc dùng số liệu lúc bắt đầu, nên khi bảng nạp lại (sửa mã, thêm khách, bấm Tải lại) câu hỏi kế tiếp tự mở
     cuộc mới với số mới. */
  const AI_MODEL_KEY = "stockboard.assistant.model"; // cùng khóa với js/assistant.js
  const AI_SCOPE_KEY = "stockboard.portfolio.aiScope"; // "client" | "all"
  // chats: { "DANHMUC:<id khách | ALL>": { id, stale } } của lần mở trang này; ticker: phạm vi đang hiện trong khung chat.
  const ai = { cfg: null, chat: null, chats: {}, ticker: null, es: null, seq: 0, scope: loadJson(AI_SCOPE_KEY, "client") };

  const aiScopeValue = () => (ai.scope === "client" && currentClient() ? currentClient().id : "all");
  const aiTickerOf = (scope) => `DANHMUC:${scope === "all" ? "ALL" : scope}`;
  const aiRunning = () => !!(ai.chat && ai.chat.messages.some((m) => m.status === "running"));

  async function loadAi() {
    try {
      ai.cfg = await api("portfolio/ai");
    } catch (err) {
      if (err.status === 401) return fail(err);
      ai.cfg = { enabled: false, models: [], error: err.message };
    }
    const sel = $("pf-ai-model");
    const groups = {};
    for (const m of ai.cfg.models || []) (groups[m.provider_name] = groups[m.provider_name] || []).push(m);
    sel.innerHTML = Object.entries(groups).map(([g, list]) => `<optgroup label="${esc(g)}">${list.map((m) =>
      `<option value="${esc(m.id)}" title="${esc(m.problem || m.note || "")}">${m.problem ? "⚠ " : ""}${esc(m.name)}</option>`).join("")}</optgroup>`).join("");
    const saved = loadJson(AI_MODEL_KEY, null);
    sel.value = (ai.cfg.models || []).some((m) => m.id === saved && !m.problem) ? saved : ai.cfg.default || "";
    const off = !ai.cfg.enabled;
    $("pf-ai-off").hidden = !off;
    $("pf-ai-off").textContent = ai.cfg.error ? `Không tải được trợ lý: ${ai.cfg.error}` :
      "Chưa bật trợ lý: thêm NVIDIA_API_KEY hoặc GEMINI_API_KEY vào file .env rồi khởi động lại server (giống trợ lý biểu đồ).";
    for (const id of ["pf-ai-model", "pf-ai-input", "pf-ai-send", "pf-ai-scope"]) $(id).disabled = off;
    renderAiScope();
    renderAiLog();
  }

  /* Bảng vừa nạp lại: các cuộc hỏi đáp đang có dùng số liệu cũ, câu hỏi kế tiếp của phạm vi nào cũng mở cuộc mới. */
  function aiDataChanged() {
    for (const k in ai.chats) ai.chats[k].stale = true;
  }

  /* Ô "Hỏi về" cạnh nút Gửi: khách đang xem (đổi theo ô chọn khách) hoặc toàn bộ danh mục. */
  function renderAiScope() {
    if (!ai.cfg) return;
    const c = currentClient();
    const sel = $("pf-ai-scope");
    sel.innerHTML = `<option value="client"${c ? "" : " disabled"}>${c ? `Hỏi về khách ${esc(c.code)}` : "Hỏi về khách: chưa chọn"}</option>` +
      '<option value="all">Hỏi về toàn bộ danh mục</option>';
    sel.value = ai.scope === "client" && c ? "client" : "all";
    const t = aiTickerOf(aiScopeValue());
    if (ai.ticker === t) return;
    ai.ticker = t; // đổi phạm vi: hiện cuộc hỏi đáp của phạm vi đó (nếu đã hỏi trong lần mở trang này)
    openAiChat(ai.chats[t] ? ai.chats[t].id : null);
  }

  function aiMessageHtml(m) {
    if (m.role === "user") return `<div class="pf-ai-msg user">${esc(m.content)}</div>`;
    if (m.status === "error") return `<div class="pf-ai-msg bot error"><b>Lỗi:</b> ${esc(m.error || "Có lỗi khi gọi mô hình")}
      <button type="button" data-ai-retry="${m.id}" title="Gửi lại đúng câu hỏi này">Thử lại</button></div>`;
    const running = m.status === "running";
    const body = m.content ? AssistantCore.markdown(m.content) : '<p class="muted">Đang soạn…</p>';
    const unv = m.unverified || [];
    const meta = running ? '<div class="pf-ai-meta"><span class="pf-ai-typing">AI đang viết</span></div>' :
      `<div class="pf-ai-meta"><span class="pf-ai-tag">AI soạn</span><span>Bản nháp${m.model_name ? " · " + esc(m.model_name) : ""}</span>
        <button type="button" data-ai-copy="${m.id}"${unv.length ? ' disabled title="Có số chưa kiểm chứng: kiểm tra trước khi dùng"' : ' title="Chép câu trả lời"'}>Sao chép</button></div>
        ${m.note ? `<p class="pf-ai-warn">${esc(m.note)}</p>` : ""}
        ${unv.length ? `<p class="pf-ai-warn">Số không có trong dữ liệu đã gửi (tô vàng): ${unv.map(esc).join(", ")}. Kiểm tra lại trước khi dùng.</p>` : ""}`;
    return `<div class="pf-ai-msg bot" data-mid="${m.id}"><div class="pf-ai-body">${body}</div>${meta}</div>`;
  }

  function renderAiLog() {
    const log = $("pf-ai-log");
    const c = ai.chat;
    log.innerHTML = !c ? `<p class="muted pf-ai-empty">AI nhận tỷ trọng, lãi/lỗ %, tín hiệu, beta, sức mạnh giá và cảnh báo của phạm vi đang chọn.
        Không nhận số tiền, khối lượng, giá vốn, ghi chú.</p>` :
      (c.context ? `<details class="pf-ai-ctx"><summary>Dữ liệu đã gửi cho AI</summary><pre>${esc(c.context)}</pre></details>` : "") +
      c.messages.map(aiMessageHtml).join("");
    if (c) for (const m of c.messages) if (m.unverified && m.unverified.length) markNumbers(log.querySelector(`[data-mid="${m.id}"] .pf-ai-body`), m.unverified);
    log.scrollTop = log.scrollHeight;
    $("pf-ai-send").disabled = !ai.cfg || !ai.cfg.enabled || aiRunning();
  }

  /* Tô vàng các số chưa kiểm chứng trong câu trả lời (chỉ sửa nút chữ, không đụng thẻ HTML). */
  function markNumbers(root, list) {
    if (!root || !list.length) return;
    const re = new RegExp(`(?<![\\p{L}\\p{N}])(${list.map((x) => x.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})(?![\\p{L}\\p{N}])`, "gu");
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      re.lastIndex = 0;
      if (!re.test(node.nodeValue)) continue;
      re.lastIndex = 0;
      const span = document.createElement("span");
      span.innerHTML = esc(node.nodeValue).replace(re, '<mark class="pf-ai-unv" title="Số này không có trong dữ liệu đã gửi cho AI">$1</mark>');
      node.replaceWith(...span.childNodes);
    }
  }

  function aiNotice(text) {
    const log = $("pf-ai-log");
    log.insertAdjacentHTML("beforeend", `<p class="pf-ai-msg bot error">${esc(text)}</p>`);
    log.scrollTop = log.scrollHeight;
  }

  async function askAi(question) {
    question = (question || "").trim();
    if (!question || !ai.cfg || !ai.cfg.enabled || aiRunning()) return;
    const scope = aiScopeValue();
    const ticker = aiTickerOf(scope);
    const known = ai.chats[ticker];
    const model = $("pf-ai-model").value;
    const mine = ++ai.seq;
    stopAiStream();
    try {
      let reply;
      if (!ai.chat || !ai.chat.id || ai.chat.ticker !== ticker || !known || known.stale) { // chưa có cuộc, hoặc số liệu đã đổi
        ai.chat = { id: null, ticker, messages: [{ id: "tmp", role: "user", content: question, status: "done" }] };
        renderAiLog();
        const chat = await send("POST", "portfolio/ai/chats", { scope, question, model });
        ai.chats[chat.ticker] = { id: chat.id, stale: false }; // ghi lại cả khi đã chuyển khách, quay lại là thấy
        if (mine !== ai.seq) {
          if (ai.ticker === chat.ticker && !ai.chat) openAiChat(chat.id);
          return;
        }
        ai.chat = chat;
        reply = chat.messages[chat.messages.length - 1];
      } else {
        const data = await send("POST", `portfolio/ai/chats/${ai.chat.id}/messages`, { content: question, model });
        if (mine !== ai.seq) return;
        ai.chat.messages.push(...data.messages);
        reply = data.messages[data.messages.length - 1];
      }
      $("pf-ai-input").value = "";
      renderAiLog();
      streamAi(reply.id, mine);
    } catch (err) {
      if (mine !== ai.seq) return;
      if (ai.chat && ai.chat.id === null) ai.chat = null;
      if (err.status === 401) return fail(err);
      renderAiLog();
      aiNotice(err.message);
    }
  }

  function stopAiStream() {
    if (ai.es) ai.es.close();
    ai.es = null;
  }

  function streamAi(mid, mine) {
    const es = new EventSource(`/api/portfolio/ai/messages/${mid}/stream`);
    ai.es = es;
    const msg = () => ai.chat && ai.chat.messages.find((m) => m.id === mid);
    const paint = () => {
      const m = msg();
      const el = m && $("pf-ai-log").querySelector(`[data-mid="${mid}"] .pf-ai-body`);
      if (el && m.content) el.innerHTML = AssistantCore.markdown(m.content);
      const log = $("pf-ai-log");
      if (log.scrollHeight - log.scrollTop - log.clientHeight < 80) log.scrollTop = log.scrollHeight; // đang ở cuối thì cuộn theo chữ
    };
    es.addEventListener("snapshot", (e) => { if (msg()) { msg().content = JSON.parse(e.data).text; paint(); } });
    es.addEventListener("delta", (e) => { if (msg()) { msg().content += JSON.parse(e.data).text; paint(); } });
    es.addEventListener("end", () => { stopAiStream(); finishAi(mid, mine); });
    es.onerror = () => {
      if (es.readyState !== EventSource.CLOSED) return; // trình duyệt tự nối lại
      stopAiStream();
      finishAi(mid, mine);
    };
  }

  /* Câu trả lời xong: đọc bản cuối kèm danh sách số chưa kiểm chứng. */
  async function finishAi(mid, mine) {
    try {
      const data = await api(`portfolio/ai/messages/${mid}`);
      if (mine !== ai.seq || !ai.chat) return;
      const i = ai.chat.messages.findIndex((m) => m.id === mid);
      if (i >= 0) ai.chat.messages[i] = data;
      if (data.status === "running") { // luồng đứt giữa chừng: hỏi lại sau ít giây
        setTimeout(() => finishAi(mid, mine), 2000);
        return;
      }
      renderAiLog();
    } catch (err) {
      if (mine === ai.seq) aiNotice(err.message);
    }
  }

  /* Hiện một cuộc hỏi đáp (id null: khung trống). Câu trả lời còn đang viết thì theo dõi tiếp. */
  async function openAiChat(id) {
    const mine = ++ai.seq;
    stopAiStream();
    ai.chat = null;
    renderAiLog(); // xóa ngay để không thấy cuộc của khách cũ trong lúc tải
    if (!id) return;
    try {
      const chat = await api(`portfolio/ai/chats/${id}`);
      if (mine !== ai.seq) return;
      ai.chat = chat;
      renderAiLog();
      const running = chat.messages.find((m) => m.status === "running");
      if (running) streamAi(running.id, mine);
    } catch (err) {
      if (mine !== ai.seq) return;
      if (err.status === 401) return fail(err);
      aiNotice(err.message);
    }
  }

  function bindAi() {
    $("pf-ai-model").addEventListener("change", (e) => saveJson(AI_MODEL_KEY, e.target.value));
    $("pf-ai-scope").addEventListener("change", (e) => {
      ai.scope = e.target.value;
      saveJson(AI_SCOPE_KEY, ai.scope);
      renderAiScope();
    });
    $("pf-ai-form").addEventListener("submit", (e) => {
      e.preventDefault();
      askAi($("pf-ai-input").value);
    });
    $("pf-ai-input").addEventListener("keydown", (e) => { // Enter gửi, Shift+Enter xuống dòng
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        askAi(e.target.value);
      }
    });
    $("pf-ai-log").addEventListener("click", async (e) => {
      const again = e.target.closest("[data-ai-retry]");
      if (again && ai.chat) { // câu hỏi là tin của người dùng đứng ngay trước tin lỗi
        const i = ai.chat.messages.findIndex((x) => String(x.id) === again.dataset.aiRetry);
        const q = ai.chat.messages.slice(0, i).reverse().find((x) => x.role === "user");
        if (q) askAi(q.content);
        return;
      }
      const b = e.target.closest("[data-ai-copy]");
      if (!b || b.disabled) return;
      const m = ai.chat && ai.chat.messages.find((x) => String(x.id) === b.dataset.aiCopy);
      if (!m) return;
      try {
        await navigator.clipboard.writeText(m.content);
        b.textContent = "Đã chép";
        setTimeout(() => { b.textContent = "Sao chép"; }, 1200);
      } catch (_) {
        aiNotice("Trình duyệt chặn chép tự động: bôi đen câu trả lời rồi bấm Ctrl+C.");
      }
    });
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
    cb.addEventListener("change", (e) => {
      if (e.target.matches("input.pf-cash")) return onCashChange(e);
      const form = e.target.closest(".pf-trade-form");
      if (form) onTradeInput(form);
    });
    cb.addEventListener("input", (e) => {
      const form = e.target.closest(".pf-trade-form");
      if (form && e.target.type !== "radio") onTradeInput(form);
    });
    cb.addEventListener("toggle", (e) => { // nhớ Sổ lệnh đang mở của từng khách khi vẽ lại
      const d = e.target;
      if (!d.matches || !d.matches("details.pf-trades")) return;
      d.open ? st.tradeLogs.add(Number(d.dataset.cid)) : st.tradeLogs.delete(Number(d.dataset.cid));
    }, true);
    $("pf-risk-scope").addEventListener("change", (e) => {
      st.risk.scope = e.target.value;
      saveHash();
      renderRisk();
      loadPerf();
    });
    $("pf-limits-form").addEventListener("submit", onLimitsSubmit);
    $("pf-nav-snap").addEventListener("click", onSnapClick);
    $("pf-risk-table").addEventListener("click", onRiskClick);
    addEventListener("themechange", () => { if (st.risk.perf && st.tab === "risk") drawNavChart(st.risk.perf.series); });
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
    await Promise.all([loadBoard(), loadTasks(), loadAi()]);
    if (st.tab === "risk") loadPerf();
  }

  readHash();
  bind();
  bindAi();
  bindImport();
  start().catch(fail);
})();
