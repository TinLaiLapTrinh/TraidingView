/* Trang Nhóm ngành, hai tab (services/sector_board.py):
 *   Phân nhóm    /api/groups/board            thẻ từng ngành xếp cột như bảng điện sstock.vn, mỗi mã một dòng tô nền theo %.
 *   Biểu đồ nhỏ  /api/groups/charts?span=1d   điểm, thay đổi so với phiên gần nhất, đường nhỏ theo khung 2,5h / 1D / 1W / 1M.
 * Tải một lần cả bảng rồi tìm, xếp ngay ở trình duyệt; tự làm mới khi tab trình duyệt đang hiện. Tab và khung đang chọn nằm trên URL
 * (?tab=charts&span=1w), cách xếp nhớ ở localStorage.
 * Đừng nhầm với js/indicators/groups.js: file đó là nhóm chỉ báo của biểu đồ. */
(function () {
  "use strict";

  const REFRESH = 30000; // ms: server giữ giá phiên 30 giây, gọi dày hơn cũng ra số cũ
  const LIQUID = 1e9; // đồng: giá trị khớp bình quân 20 phiên; thấp hơn thì ẩn cho gọn (kho có ~1.500 mã)
  const SHOWN = 24; // số dòng mỗi thẻ trước nút "Xem thêm"
  const PREFS = "stockboard.groups";
  const SPANS = { "2h": "2,5 giờ", "1d": "phiên", "1w": "1 tuần", "1m": "1 tháng" };

  const $ = (id) => document.getElementById(id);
  const statusEl = $("gp-status"), errEl = $("gp-error"), qEl = $("gp-q");
  const boardEl = $("gp-board"), chartsEl = $("gp-charts"), sortEl = $("gp-sort"), orderEl = $("gp-order"), allEl = $("gp-all");

  const nf0 = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 0 });
  const nf2 = new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const nf1 = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1 });
  const signed = (v) => (isNum(v) ? (v > 0 ? "+" : "") + nf2.format(v) : "—");
  const pct = (v) => (isNum(v) ? signed(v) + "%" : "—");
  // Khối lượng gọn như bảng điện: 1,4M · 634K
  const vol = (v) => (!isNum(v) ? "—" : v >= 1e6 ? nf1.format(v / 1e6) + "M" : v >= 1e3 ? nf0.format(v / 1e3) + "K" : nf0.format(v));
  // Tìm không dấu: "ngan hang" ra Ngân hàng
  const plain = (s) => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/gi, "d").toLowerCase();
  const href = (ticker) => "/symbol/" + encodeURIComponent(ticker);
  const dayOf = (t) => new Date(t * 1000).toLocaleDateString("vi-VN", { timeZone: "UTC", day: "2-digit", month: "2-digit", year: "numeric" });

  function readPrefs() {
    try {
      return JSON.parse(localStorage.getItem(PREFS)) || {};
    } catch {
      return {};
    }
  }
  const prefs = readPrefs();
  const url = new URLSearchParams(location.search);
  const state = {
    tab: url.get("tab") === "charts" ? "charts" : "board",
    span: Object.hasOwn(SPANS, url.get("span") || "") ? url.get("span") : Object.hasOwn(SPANS, prefs.span || "") ? prefs.span : "1d",
    board: null,
    charts: null, // dữ liệu của khung charts.span
    opened: new Set(), // ngành đã bấm "Xem thêm"
  };
  if ([...sortEl.options].some((o) => o.value === prefs.sort)) sortEl.value = prefs.sort;
  if ([...orderEl.options].some((o) => o.value === prefs.order)) orderEl.value = prefs.order;
  allEl.checked = !!prefs.all;

  function save() {
    try {
      localStorage.setItem(PREFS, JSON.stringify({ sort: sortEl.value, order: orderEl.value, all: allEl.checked, span: state.span }));
    } catch { /* trình duyệt chặn lưu: chỉ mất phần nhớ */ }
    const q = new URLSearchParams();
    if (state.tab === "charts") {
      q.set("tab", "charts");
      q.set("span", state.span);
    }
    history.replaceState(null, "", location.pathname + (q.size ? "?" + q : ""));
  }

  /* ---------- Phân nhóm ---------- */
  const SM_COLORS = ["var(--down)", "#e8893a", "var(--flat)", "var(--up)", "var(--ceil)"]; // yếu -> mạnh, mỗi bậc 20 điểm
  const smColor = (v) => SM_COLORS[Math.min(4, Math.floor(v / 20))];
  // Nền đậm dần theo %: ±7% (biên độ HOSE) là đậm nhất
  const depth = (m) => (m.tone === "flat" ? 16 : Math.round(16 + Math.min(1, Math.abs(m.change_pct || 0) / 7) * 44));

  function rowHtml(m) {
    const title = `${m.name || m.symbol} · sức mạnh ${isNum(m.strength) ? m.strength + "/100" : "chưa đủ phiên"} · khớp BQ 20 phiên ${nf1.format(m.value / 1e9)} tỷ`;
    return `<a class="gp-row ${m.tone}" style="--a:${depth(m)}%" href="${href(m.ticker)}" title="${esc(title)}">` +
      `<span>${esc(m.symbol)}</span><span>${isNum(m.strength) ? m.strength : "—"}</span><span>${isNum(m.price) ? nf2.format(m.price / 1000) : "—"}</span>` +
      `<span>${pct(m.change_pct)}</span><span>${vol(m.volume)}</span></a>`;
  }

  function cardHtml(g, members, q) {
    const more = members.length - SHOWN;
    const open = state.opened.has(g.name) || !!q || more <= 3;
    const dots = g.strength.filter(isNum);
    const head = g.ticker
      ? `<a href="${href(g.ticker)}" target="_blank" rel="noopener" title="Mở biểu đồ ngành ${esc(g.name)} ở tab mới">${esc(g.name)}</a>`
      : esc(g.name);
    return `<section class="gp-card"><header><div><h3>${head}</h3><b class="${changeClass(g.change_pct)}">${pct(g.change_pct)}</b></div>` +
      (dots.length
        ? `<div><small>Sức mạnh</small><span class="gp-sm" title="Sức mạnh của ngành 5 phiên gần nhất, phiên mới nhất bên phải">${dots.map((v) => `<i style="--s:${smColor(v)}">${v}</i>`).join("")}</span></div>`
        : "") +
      `</header><div class="gp-row gp-th"><span>Mã</span><span title="Sức mạnh giá 0–100: thứ hạng lợi suất 20 và 60 phiên so với mọi mã, 90 là mạnh hơn 90% số mã. Tính tới phiên đã đóng cửa">SM</span>` +
      `<span title="Nghìn đồng">Giá</span><span>+/-</span><span title="Khối lượng khớp, cổ phiếu">KL</span></div>` +
      (open ? members : members.slice(0, SHOWN)).map(rowHtml).join("") +
      (open ? "" : `<button type="button" class="gp-rest" data-more="${esc(g.name)}">Xem thêm ${more} mã</button>`) + `</section>`;
  }

  function renderBoard() {
    const d = state.board;
    const q = plain(qEl.value.trim());
    const key = sortEl.value;
    let shown = 0;
    const html = d.groups.map((g) => {
      const whole = !q || plain(g.name).includes(q);
      const members = g.members
        .filter((m) => (whole ? allEl.checked || m.value >= LIQUID : plain(m.symbol).includes(q) || plain(m.name).includes(q)))
        .sort((a, b) => (isNum(b[key]) ? b[key] : -Infinity) - (isNum(a[key]) ? a[key] : -Infinity) || a.symbol.localeCompare(b.symbol));
      shown += members.length;
      return members.length ? cardHtml(g, members, q) : "";
    }).join("");
    boardEl.innerHTML = html || `<p class="muted">Không có ngành, mã nào khớp.</p>`;
    status(d, `${nf0.format(shown)} mã`);
  }

  /* ---------- Biểu đồ nhỏ ---------- */
  const W = 200, H = 52;

  // Đường xếp đều theo số điểm (không theo giờ): nghỉ trưa, cuối tuần không để lại khoảng trống.
  function lineOf(t) {
    const ys = t.points.map((p) => p[1]);
    if (ys.length < 2) return null;
    const ref = state.charts.span === "1d" ? t.ref : ys[0]; // 1D: mốc là đóng cửa phiên trước; khung khác: mốc là đầu khung
    const lo = Math.min(...ys, ref), hi = Math.max(...ys, ref);
    const y = (v) => (hi === lo ? H / 2 : 2 + (hi - v) / (hi - lo) * (H - 4));
    const x = (i) => i / (ys.length - 1) * W;
    return { ref, x, y, net: ys[ys.length - 1] - ref, pct: ref ? (ys[ys.length - 1] / ref - 1) * 100 : null };
  }

  function tileHtml(t, i) {
    const line = lineOf(t);
    let svg = `<svg viewBox="0 0 ${W} ${H}" aria-hidden="true"></svg>`;
    if (line) {
      const pts = t.points.map((p, k) => `${line.x(k).toFixed(1)},${line.y(p[1]).toFixed(1)}`).join(" ");
      const base = line.y(line.ref).toFixed(1);
      svg = `<svg class="gp-svg ${changeClass(line.net)}" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">` +
        `<polygon class="gp-area" points="0,${base} ${pts} ${W},${base}"/><line class="gp-ref" x1="0" x2="${W}" y1="${base}" y2="${base}"/><polyline class="gp-line" points="${pts}"/></svg>`;
    }
    const cls = changeClass(t.change);
    const foot = line && state.charts.span !== "1d" ? `${SPANS[state.charts.span]}: ${pct(line.pct)}` : "";
    return `<a class="gp-tile" data-i="${i}" href="${href(t.ticker)}" target="_blank" rel="noopener" title="Mở đồ thị lớn của ${esc(t.name)} ở tab mới">` +
      `<span class="gp-name">${esc(t.name)}</span>` +
      `<span class="gp-val"><b>${isNum(t.value) ? nf2.format(t.value) : "—"}</b><span class="${cls}">${signed(t.change)}</span><span class="${cls}">${pct(t.pct)}</span></span>` +
      `${svg}<span class="gp-foot" data-foot="${esc(foot)}"><span>${esc(foot || (line ? "" : state.charts.pending && t.kind === "sector" ? "Đang nạp nến…" : "Chưa có dữ liệu khung này"))}</span></span></a>`;
  }

  function renderCharts() {
    const d = state.charts;
    const q = plain(qEl.value.trim());
    let items = d.items.map((t, i) => ({ t, i })).filter(({ t }) => !q || plain(t.name).includes(q) || plain(t.ticker).includes(q));
    if (orderEl.value) {
      const k = orderEl.value === "asc" ? 1 : -1;
      items = items.sort((a, b) => k * ((a.t.pct ?? -k * 1e9) - (b.t.pct ?? -k * 1e9)));
    }
    const part = (kind, title) => {
      const list = items.filter(({ t }) => t.kind === kind);
      return list.length ? `<h2 class="gp-h">${title}</h2><div class="gp-tiles">${list.map(({ t, i }) => tileHtml(t, i)).join("")}</div>` : "";
    };
    chartsEl.innerHTML = part("index", "Chỉ số thị trường") + part("sector", "Chỉ số ngành") || `<p class="muted">Không có ngành nào khớp.</p>`;
    status(d, `${items.length} chỉ số · thay đổi so với phiên gần nhất`);
  }

  // Rê chuột trên đường: chân ô hiện giờ và điểm tại chỗ đó
  chartsEl.addEventListener("pointermove", (e) => {
    const tile = e.target.closest(".gp-tile");
    const svg = tile && tile.querySelector(".gp-svg");
    if (!svg) return;
    const box = svg.getBoundingClientRect();
    const pts = state.charts.items[Number(tile.dataset.i)].points;
    const k = Math.round(Math.min(1, Math.max(0, (e.clientX - box.left) / box.width)) * (pts.length - 1));
    const [t, v] = pts[k];
    const when = new Date(t * 1000).toLocaleString("vi-VN", state.charts.span === "1m"
      ? { timeZone: "UTC", day: "2-digit", month: "2-digit" }
      : { timeZone: "Asia/Ho_Chi_Minh", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
    tile.querySelector(".gp-foot").textContent = `${when} · ${nf2.format(v)}`;
  });
  chartsEl.addEventListener("pointerout", (e) => {
    const tile = e.target.closest(".gp-tile");
    if (!tile || tile.contains(e.relatedTarget)) return;
    const foot = tile.querySelector(".gp-foot");
    foot.textContent = foot.dataset.foot;
  });

  /* ---------- Tải, đổi tab ---------- */
  function status(d, text) {
    statusEl.textContent = `${text} · phiên ${d.session ? dayOf(d.session) : "—"}` + (d.live ? "" : " (VNDirect đang lỗi, số trong kho)");
  }

  let seq = 0;
  async function load() {
    const my = ++seq;
    const { tab, span } = state;
    try {
      const d = await (tab === "board" ? api("groups/board") : api("groups/charts", { span }));
      if (my !== seq) return;
      errEl.hidden = true;
      if (tab === "board") state.board = d;
      else state.charts = d;
      render();
      if (d.pending) setTimeout(() => { if (my === seq) load(); }, 2000); // máy chủ đang nạp nến trong phiên: có điểm số trước, đường vẽ sau
    } catch (e) {
      if (my !== seq) return;
      errEl.textContent = e.message;
      errEl.hidden = false;
      statusEl.textContent = "";
    }
  }

  const ready = () => (state.tab === "board" ? state.board : state.charts && state.charts.span === state.span);
  function render() {
    if (state.tab === "board") renderBoard();
    else renderCharts();
  }

  function show() {
    for (const b of document.querySelectorAll(".gp-tabs [data-tab]")) {
      const on = b.dataset.tab === state.tab;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", on);
      b.tabIndex = on ? 0 : -1;
      $("gp-panel-" + b.dataset.tab).hidden = !on;
    }
    for (const el of document.querySelectorAll(".gp-tools")) el.hidden = el.dataset.for !== state.tab;
    for (const b of document.querySelectorAll("#gp-spans [data-span]")) {
      b.classList.toggle("active", b.dataset.span === state.span);
      b.setAttribute("aria-pressed", b.dataset.span === state.span);
    }
    save();
    if (ready()) render();
    else statusEl.textContent = "Đang tải…";
    load();
  }

  const tabs = document.querySelector(".gp-tabs");
  tabs.addEventListener("click", (e) => {
    const b = e.target.closest("[data-tab]");
    if (!b || b.dataset.tab === state.tab) return;
    state.tab = b.dataset.tab;
    show();
  });
  tabs.addEventListener("keydown", (e) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    state.tab = state.tab === "board" ? "charts" : "board";
    show();
    tabs.querySelector(".active").focus();
  });
  $("gp-spans").addEventListener("click", (e) => {
    const b = e.target.closest("[data-span]");
    if (!b || b.dataset.span === state.span) return;
    state.span = b.dataset.span;
    show();
  });
  boardEl.addEventListener("click", (e) => {
    const b = e.target.closest("[data-more]");
    if (!b) return;
    state.opened.add(b.dataset.more);
    renderBoard();
  });
  for (const el of [sortEl, orderEl, allEl]) el.addEventListener("change", () => { save(); if (ready()) render(); });
  qEl.addEventListener("input", debounce(() => { if (ready()) render(); }, 150));

  setInterval(() => { if (!document.hidden) load(); }, REFRESH);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });

  show();
})();
