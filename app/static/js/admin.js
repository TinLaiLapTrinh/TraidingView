/* Trang Quản trị /quan-tri (chỉ admin; templates/admin.html, routes/admin.py). Người dùng yêu cầu 28/12/2026: duyệt tài khoản và
 * cấp quyền ngay trên trang, thay cho việc bấm từng API trên Swagger.
 *
 * - Tài khoản: tải cả danh sách một lần (vài chục, vài trăm người) rồi lọc trạng thái, tìm chữ ngay trên trình duyệt. Dòng chờ
 *   duyệt có nút Duyệt nhanh (cấp các mục "cấp sẵn khi duyệt"). Bấm dòng mở bảng chi tiết bên phải (màn hẹp: bên dưới).
 * - Quyền bày như thư mục (người dùng yêu cầu 31/12/2026): mỗi tab của web một thư mục có công tắc Bật/Tắt, bên trong là các chức
 *   năng của tab (tabs của danh mục), là ô tích xếp 3 cột (người dùng chọn 01/01/2027, thay công tắc Hiện/Ẩn: đỡ dài, và khác
 *   hẳn công tắc của tab). Lúc đầu mở thư mục HOME_DIR. Mục nhiều tab cùng cần thì nằm ở mọi tab đó, tích một chỗ là đổi hết.
 * - Ba nơi dùng chung một cây (makeTree), mỗi nơi một bản nháp và nút Lưu riêng (người dùng chốt 01/01/2027, tách bảng "Chức năng &
 *   quyền" cũ vì hai cột đặt cạnh nhau gây hiểu nhầm là quyền của người cũ và người mới):
 *     user    bảng chi tiết: quyền của một tài khoản;
 *     fresh   tab Gói cho tài khoản mới: mục chép cho tài khoản một lần lúc duyệt (default_grant);
 *     system  tab Đóng / mở toàn hệ thống: bỏ tích là đóng với mọi người dùng, kể cả người đã được cấp (enabled).
 * - Áp dụng cho mọi người dùng: chép gói hoặc quyền đã lưu của một tài khoản; hộp #qt-apply đếm trước (dry_run) rồi mới ghi, hoàn
 *   tác được lần gần nhất ở tab Gói cho tài khoản mới.
 * - Quyền từng người: bản nháp là các mục đang bật; Lưu gửi cả danh sách ({set}, with_needs false) để lưu đúng như đang
 *   thấy. Bật một tab thì tự bật kèm nhóm API tab đó cần (needs của danh mục). Tắt tab thì tắt kèm các nhóm API không tab nào
 *   khác đang bật dùng tới, vì để lại thì người đó vẫn gọi được API; bật lại thì trả về như trước (kept). Chỉ báo giữ nguyên.
 *   Tài khoản chưa được cấp gì (chờ duyệt, bị từ chối): bản nháp bắt đầu từ gói cho tài khoản mới, nút Duyệt cấp đúng bản nháp.
 *   Nhóm "Hiển thị trên biểu đồ" (người dùng yêu cầu 31/12/2026) khác các nhóm kia: ai cũng có sẵn, bỏ tích là tắt chỉ báo hay
 *   chức năng dự phóng đó của riêng người này; có nút bật hết, tắt hết riêng.
 * - Token AI: /api/admin/usage theo 7, 30, 90 ngày.
 * Chữ từ server (tên, email, ghi chú) luôn qua esc() trước khi vào innerHTML. 401 (hết phiên) do js/settings-sync.js chuyển về
 * trang Đăng nhập. */
(function () {
  "use strict";

  const app = document.getElementById("qt-app");
  if (!app) return;
  const ME = Number(app.dataset.me);
  const AI_DEFAULT = Number(app.dataset.aiLimit);
  const $ = (sel, el = document) => el.querySelector(sel);
  const TABS = { users: "tai-khoan", fresh: "goi-moi", system: "dong-mo", usage: "token-ai" }; // tab <-> #hash: tải lại trang vẫn ở tab đó
  const STATUS_ORDER = ["pending", "active", "disabled", "denied"];
  // Các nhóm trong một thư mục, theo thứ tự hiện. bulk: có nút bật hết, tắt hết riêng nhóm.
  const GROUPS = [
    { kind: "api", name: "Dữ liệu và chức năng" },
    { kind: "indicator", name: "Nhóm chỉ báo", bulk: true },
    { kind: "show", name: "Từng chỉ báo và dự phóng", bulk: true },
  ];
  const HOME_DIR = "page.home"; // thư mục mở sẵn
  const FRESH = new Set(["pending", "denied"]); // chưa được cấp gì: bản nháp quyền bắt đầu từ gói cho tài khoản mới
  const FLASH_MS = 3500;
  const NAMES_MAX = 6; // kể tên tối đa chừng này mục trong câu xác nhận, còn lại ghi số
  const wide = window.matchMedia("(min-width: 1100px)"); // khớp admin.css: từ đây bảng chi tiết đứng cạnh danh sách
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");

  const st = {
    tab: "users",
    filter: null, // trạng thái đang lọc; null = chưa tải lần nào (lần đầu: có người chờ duyệt thì lọc Chờ duyệt)
    q: "",
    users: [],
    counts: {},
    statuses: {},
    selected: null, // id tài khoản đang mở chi tiết
    detail: null, // {user, catalog, sessions, usage}
    catalog: [], // danh mục quyền, kèm enabled, default_grant (tab Gói cho tài khoản mới, Đóng / mở toàn hệ thống)
    undo: null, // lần áp dụng cho mọi người dùng gần nhất còn hoàn tác được: {at, mode, source, users}
    days: 7,
  };
  let listSeq = 0, detailSeq = 0, catSeq = 0, usageSeq = 0, flashTimer = 0;

  /* ---------- Định dạng ---------- */
  const num = (v) => (isNum(v) ? v.toLocaleString("vi-VN") : "—");
  function when(iso) {
    const d = iso ? new Date(iso) : null;
    if (!d || Number.isNaN(d.getTime())) return "—";
    return d.toLocaleString("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
  }
  function day(iso) { // "2026-12-28" (ngày giờ Việt Nam của server) -> "28/12/2026"
    const [y, m, d] = String(iso || "").split("-");
    return d ? `${d}/${m}/${y}` : "—";
  }
  // Tìm không dấu: gõ "nguyen" vẫn ra "Nguyễn"
  const fold = (s) => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[đĐ]/g, "d").toLowerCase();
  const initial = (u) => (u.name || u.email || "?").trim().charAt(0).toUpperCase();
  const sameSet = (a, b) => a.size === b.size && [...a].every((k) => b.has(k));

  /* ---------- Gọi máy chủ ---------- */
  async function send(method, path, body) {
    const init = { method, headers: {}, credentials: "same-origin" };
    if (body !== undefined) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(body);
    }
    const res = await fetch(`/api/${path}`, init);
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
    showError(err && err.message ? err.message : String(err));
  }

  function flash(text) {
    const el = $("#qt-flash");
    el.textContent = text;
    el.hidden = false;
    clearTimeout(flashTimer);
    flashTimer = setTimeout(() => { el.hidden = true; }, FLASH_MS);
  }

  /* Chạy một việc từ nút bấm: khóa nút khi đang gửi (khỏi bấm hai lần), báo lỗi bằng chữ của server. */
  async function run(btn, task) {
    if (btn) btn.disabled = true;
    showError("");
    try {
      await task();
    } catch (err) {
      fail(err);
    } finally {
      if (btn && btn.isConnected) btn.disabled = false; // nút đã bị vẽ lại thì thôi
    }
  }

  /* Hộp xác nhận (thẻ <dialog> trong admin.html). Trả {note} khi đồng ý, null khi hủy. Việc nguy hiểm: con trỏ đặt sẵn ở Hủy. */
  function confirmBox({ title, text, ok = "Đồng ý", danger = false, note = false }) {
    const dlg = $("#qt-confirm");
    const okBtn = $("#qt-confirm-ok");
    const input = $("#qt-confirm-note");
    $("#qt-confirm-title").textContent = title;
    $("#qt-confirm-text").textContent = text;
    okBtn.textContent = ok;
    okBtn.classList.toggle("btn-danger", danger);
    $("#qt-confirm-note-wrap").hidden = !note;
    input.value = "";
    dlg.returnValue = "";
    dlg.showModal();
    (note ? input : danger ? $('button[value="cancel"]', dlg) : okBtn).focus();
    return new Promise((resolve) => {
      dlg.addEventListener("close", () => resolve(dlg.returnValue === "ok" ? { note: input.value.trim() } : null), { once: true });
    });
  }
  // Enter trong ô lý do: form gửi bằng nút đầu tiên (Hủy), nên tự đóng với "ok"
  $("#qt-confirm-note").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      $("#qt-confirm").close("ok");
    }
  });

  /* ---------- Tab ---------- */
  function setTab(name, remember = true) {
    st.tab = name;
    for (const btn of document.querySelectorAll(".qt-tabs [role=tab]")) {
      const on = btn.dataset.tab === name;
      btn.classList.toggle("active", on);
      btn.setAttribute("aria-selected", String(on));
      btn.tabIndex = on ? 0 : -1;
      document.getElementById(btn.getAttribute("aria-controls")).hidden = !on;
    }
    if (remember) history.replaceState(null, "", `#${TABS[name]}`);
    showError("");
    if (name === "fresh" || name === "system") loadCatalog();
    else if (name === "usage") loadUsage();
    else if (st.selected) loadDetail(st.selected); // gói, mục đang đóng có thể vừa đổi ở tab kia
  }

  const tabList = $(".qt-tabs");
  tabList.addEventListener("click", (e) => {
    const btn = e.target.closest("[role=tab]");
    if (btn && btn.dataset.tab !== st.tab) setTab(btn.dataset.tab);
  });
  tabList.addEventListener("keydown", (e) => { // mũi tên trái, phải chuyển tab (mẫu tablist của WAI-ARIA)
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    const tabs = [...tabList.querySelectorAll("[role=tab]")];
    const i = tabs.findIndex((t) => t.dataset.tab === st.tab);
    const next = tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
    e.preventDefault();
    setTab(next.dataset.tab);
    next.focus();
  });

  /* ---------- Danh sách tài khoản ---------- */
  async function loadUsers() {
    const mine = ++listSeq;
    const data = await api("admin/users");
    if (mine !== listSeq) return;
    st.users = data.users || [];
    st.counts = data.counts || {};
    st.statuses = data.statuses || {};
    if (st.filter === null) st.filter = st.counts.pending ? "pending" : "all";
    renderStatus();
    renderUsers();
    renderPending();
  }

  function renderStatus() {
    const total = Object.values(st.counts).reduce((a, b) => a + b, 0);
    const chips = [...STATUS_ORDER.map((s) => [s, st.statuses[s] || s, st.counts[s] || 0]), ["all", "Tất cả", total]];
    $("#qt-status").innerHTML = chips.map(([key, label, n]) => {
      const on = st.filter === key;
      return `<button type="button" class="chip${on ? " active" : ""}" data-filter="${key}" aria-pressed="${on}">${esc(label)}<span class="qt-chip-n">${n}</span></button>`;
    }).join("");
  }

  function visibleUsers() {
    const q = fold(st.q.trim());
    return st.users.filter((u) => (st.filter === "all" || u.status === st.filter)
      && (!q || fold(`${u.email} ${u.name || ""}`).includes(q)));
  }

  const statusBadge = (u) => `<span class="qt-badge st-${esc(u.status)}">${esc(u.status_name || u.status)}</span>`;

  function whoCell(u) {
    const role = u.role === "admin" ? '<span class="qt-tag accent">Quản trị viên</span>' : "";
    return `<span class="qt-who"><span class="qt-avatar" aria-hidden="true">${esc(initial(u))}</span><span class="qt-who-text">`
      + `<span class="qt-who-name"><b>${esc(u.name || u.email)}</b>${role}</span>${u.name ? `<small class="muted">${esc(u.email)}</small>` : ""}</span></span>`;
  }

  function tokenCell(u) {
    const ai = u.ai || {};
    if (ai.limit == null) return `${num(ai.used)} <small class="muted">/ không giới hạn</small>`;
    if (ai.limit === 0) return '<span class="muted">Không cho dùng</span>';
    return `${num(ai.used)} <small class="muted">/ ${num(ai.limit)}</small>`;
  }

  function userRow(u) {
    const on = u.id === st.selected;
    const quick = u.status === "pending"
      ? `<span class="qt-quick"><button type="button" class="btn-primary" data-act="quick-approve" data-id="${u.id}" title="Duyệt và cấp theo gói cho tài khoản mới">Duyệt</button>`
        + `<button type="button" data-act="quick-deny" data-id="${u.id}">Từ chối</button></span>`
      : "";
    return `<tr data-id="${u.id}" tabindex="0"${on ? ' class="selected" aria-current="true"' : ""}>`
      + `<td>${whoCell(u)}</td><td>${statusBadge(u)}</td><td>${when(u.created_at)}</td>`
      + `<td>${u.last_login_at ? when(u.last_login_at) : '<span class="muted">Chưa</span>'}</td>`
      + `<td class="num">${tokenCell(u)}</td><td class="qt-quick-cell">${quick}</td></tr>`;
  }

  function renderUsers() {
    const list = visibleUsers();
    const body = $("#qt-user-rows");
    if (!list.length) {
      const why = !st.users.length ? "Chưa có tài khoản nào."
        : st.filter === "pending" && !st.q ? "Không có tài khoản nào chờ duyệt." : "Không có tài khoản nào khớp bộ lọc.";
      body.innerHTML = `<tr class="qt-empty"><td colspan="6" class="empty">${why}</td></tr>`;
      return;
    }
    body.innerHTML = list.map(userRow).join("");
  }

  /* Số tài khoản chờ duyệt: trên tab Tài khoản và trên mục Quản trị của thanh bên trái (base.html chỉ vẽ khi lúc mở trang có số) */
  function renderPending() {
    const n = st.counts.pending || 0;
    const label = `${n} tài khoản chờ duyệt`;
    const count = $("#qt-pending-count");
    count.textContent = n;
    count.title = label;
    count.hidden = !n;
    let badge = document.getElementById("admin-badge");
    const link = document.querySelector('#side-nav a[href="/quan-tri"]');
    if (!badge && n && link) {
      badge = document.createElement("span");
      badge.className = "nav-badge";
      badge.id = "admin-badge";
      link.append(badge);
    }
    if (badge) {
      badge.textContent = n;
      badge.title = label;
      badge.hidden = !n;
    }
  }

  function markSelected() {
    for (const tr of document.querySelectorAll("#qt-user-rows tr[data-id]")) {
      const on = Number(tr.dataset.id) === st.selected;
      tr.classList.toggle("selected", on);
      if (on) tr.setAttribute("aria-current", "true");
      else tr.removeAttribute("aria-current");
    }
  }

  async function refreshAfter(id) { // sau khi đổi một tài khoản: danh sách, số chờ duyệt, bảng chi tiết nếu đang mở người đó
    await loadUsers();
    if (st.selected === id) await loadDetail(id);
  }

  $("#qt-status").addEventListener("click", (e) => {
    const chip = e.target.closest("[data-filter]");
    if (!chip) return;
    st.filter = chip.dataset.filter;
    renderStatus();
    renderUsers();
  });
  $("#qt-search").addEventListener("input", (e) => {
    st.q = e.target.value;
    renderUsers();
  });

  const rows = $("#qt-user-rows");
  rows.addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-act]");
    if (btn) return rowAction(btn);
    const tr = e.target.closest("tr[data-id]");
    if (tr) select(Number(tr.dataset.id));
  });
  rows.addEventListener("keydown", (e) => {
    if ((e.key === "Enter" || e.key === " ") && e.target.matches("tr[data-id]")) {
      e.preventDefault();
      select(Number(e.target.dataset.id));
    }
  });

  function rowAction(btn) {
    const u = st.users.find((x) => x.id === Number(btn.dataset.id));
    if (!u) return;
    if (btn.dataset.act === "quick-deny") return deny(u, btn);
    return run(btn, async () => {
      const r = await send("POST", `admin/users/${u.id}/approve`, { grant_defaults: true });
      flash(`Đã duyệt ${u.email}, cấp ${(r.granted_defaults || []).length} mục theo gói cho tài khoản mới.`);
      await refreshAfter(u.id);
    });
  }

  /* ---------- Chi tiết một tài khoản ---------- */
  async function select(id) {
    st.selected = id;
    markSelected();
    await loadDetail(id);
  }

  async function loadDetail(id) {
    const mine = ++detailSeq;
    const box = $("#qt-detail");
    if (!st.detail || st.detail.user.id !== id) box.innerHTML = '<p class="muted qt-loading">Đang tải…</p>';
    box.hidden = false;
    $("#qt-users").classList.add("open");
    box.setAttribute("aria-busy", "true");
    try {
      const data = await api(`admin/users/${id}`);
      if (mine !== detailSeq) return;
      const fresh = !st.detail || st.detail.user.id !== id;
      if (fresh) userTree.open = new Set([HOME_DIR]);
      const unsaved = !fresh && dirty(userTree); // qua tab khác rồi quay lại thì giữ phần chưa lưu
      st.detail = data;
      if (!unsaved) startDraft(userTree);
      renderDetail();
      // Màn hẹp: bảng chi tiết nằm dưới danh sách, cuộn tới cho người dùng thấy
      if (fresh && !wide.matches) box.scrollIntoView({ block: "start", behavior: calm.matches ? "auto" : "smooth" });
    } catch (err) {
      if (mine === detailSeq) fail(err);
    } finally {
      if (mine === detailSeq) box.removeAttribute("aria-busy");
    }
  }

  function closeDetail() {
    detailSeq++;
    st.selected = null;
    st.detail = null;
    userTree.draft = null;
    const box = $("#qt-detail");
    box.hidden = true;
    box.innerHTML = "";
    $("#qt-users").classList.remove("open");
    markSelected();
  }

  const freshAccount = () => FRESH.has(st.detail.user.status);
  const pick = (items, field) => new Set(items.filter((it) => it.grantable && it[field]).map((it) => it.key));

  /* ---------- Ba cây quyền ---------- */
  // id: đầu id các phần tử trong khối cây. saved: các mục đang bật trên máy chủ (null = chưa lưu lần nào, luôn lưu được).
  const makeTree = (own) => ({
    draft: null, // Set khóa đang bật
    kept: new Map(), // tab vừa tắt -> các nhóm API tắt kèm, để bật lại tab thì trả về
    open: new Set([HOME_DIR]), // thư mục đang mở
    ...own,
  });
  const userTree = makeTree({
    id: "qt-perm", root: () => $("#qt-detail"), items: () => st.detail.catalog, locked: true,
    saved: () => (freshAccount() ? null : pick(st.detail.catalog, "granted")),
    start: () => pick(st.detail.catalog, freshAccount() ? "default_grant" : "granted"),
    off: "Tab đang tắt: người này không thấy tab trong menu và không mở được trang.",
    showNote: "Ai cũng có sẵn; bỏ tích thì mục đó mất khỏi biểu đồ của riêng người này.",
    state: (n) => (freshAccount() ? `Sẽ cấp ${n} mục` : `Đang có ${n} mục`),
  });
  const freshTree = makeTree({
    id: "qt-fresh", root: () => $("#qt-tab-fresh"), items: () => st.catalog, field: "default_grant",
    saved: () => pick(st.catalog, "default_grant"), start: () => pick(st.catalog, "default_grant"),
    off: "Tab không có trong gói: tài khoản mới không thấy tab này, trừ khi cấp riêng.",
    showNote: "Bỏ tích thì mục đó không hiện trên biểu đồ của tài khoản mới.",
    state: (n) => `Gói có ${n} mục`,
  });
  const systemTree = makeTree({
    id: "qt-system", root: () => $("#qt-tab-system"), items: () => st.catalog, field: "enabled", people: true,
    saved: () => pick(st.catalog, "enabled"), start: () => pick(st.catalog, "enabled"),
    off: "Tab đang đóng: không người dùng nào mở được, kể cả người đã được cấp.",
    showNote: "Bỏ tích thì mục đó mất khỏi biểu đồ của mọi người dùng.",
    state: (n, all) => (n === all ? "Đang mở hết" : `Đang đóng ${all - n} mục`),
  });

  function startDraft(tree) {
    tree.draft = tree.start();
    tree.kept.clear();
  }

  function dirty(tree) {
    const saved = tree.draft && tree.saved();
    return Boolean(saved) && !sameSet(tree.draft, saved);
  }

  function renderDetail() {
    const d = st.detail;
    const u = d.user;
    const self = u.id === ME;
    const ways = [u.password ? "mật khẩu" : "", u.google ? "Google" : ""].filter(Boolean).join(", ");
    $("#qt-detail").innerHTML = `
      <header class="qt-dhead">
        <span class="qt-avatar lg" aria-hidden="true">${esc(initial(u))}</span>
        <div class="qt-dname">
          <h2>${esc(u.name || u.email)}</h2>
          ${u.name ? `<div class="muted qt-email">${esc(u.email)}</div>` : ""}
          <div class="qt-tags">${statusBadge(u)}<span class="qt-tag${u.role === "admin" ? " accent" : ""}">${esc(u.role_name)}</span>
            <span class="muted">${ways ? `Đăng nhập bằng ${esc(ways)}` : "Chưa có cách đăng nhập"}</span></div>
        </div>
        <button type="button" class="qt-x" data-act="close" aria-label="Đóng chi tiết" title="Đóng">×</button>
      </header>
      ${self ? '<p class="qt-hint">Tài khoản của bạn: không tự khóa, tự xóa hay tự bỏ quyền quản trị được.</p>' : ""}
      ${statusPart(u, self)}
      ${u.role === "admin" ? adminPerms() : permPart()}
      ${infoPart(u, self)}
      ${sessionPart(d.sessions || [], self)}
      ${usagePart(d.usage || [])}
      ${self ? "" : otherPart()}`;
    updateTree(userTree);
  }

  function statusPart(u, self) {
    const decided = u.approved_at ? ` · ${u.status === "denied" ? "Từ chối" : "Duyệt"} ${when(u.approved_at)}` : "";
    const dates = `<p class="muted qt-small">Đăng ký ${when(u.created_at)}${decided} · Đăng nhập gần nhất ${u.last_login_at ? when(u.last_login_at) : "chưa có"}</p>`;
    const note = u.note ? `<p class="qt-small"><span class="muted">Ghi chú:</span> ${esc(u.note)}</p>` : "";
    let act = "";
    if (!self) {
      if (u.status === "pending") act = '<p class="qt-hint">Tài khoản đang chờ duyệt: bật các tab, chức năng người này được dùng ở dưới rồi bấm <b>Duyệt tài khoản</b>.</p>';
      else if (u.status === "denied") act = '<p class="qt-hint">Tài khoản đã bị từ chối. Muốn cho dùng thì bật quyền ở dưới rồi bấm <b>Duyệt tài khoản</b>.</p>';
      else if (u.status === "active") act = '<div class="qt-row"><button type="button" class="qt-btn-danger" data-act="disable">Khóa tài khoản</button></div>';
      else if (u.status === "disabled") act = '<div class="qt-row"><button type="button" class="btn-primary" data-act="enable">Mở khóa</button><span class="muted qt-small">Đăng nhập lại được, giữ các quyền cũ.</span></div>';
    }
    return dates + note + act;
  }

  const adminPerms = () => '<section class="qt-sec"><h3>Quyền truy cập</h3><p class="muted qt-small">Quản trị viên dùng được mọi chức năng, mọi API và trang Quản trị.</p></section>';

  /* ---------- Cây thư mục quyền: tab -> nhóm -> chức năng ---------- */
  const shortName = (it) => it.label.replace(/ \(.*\)$/, ""); // "Biểu đồ mã (tab, vẽ, chỉ báo)" -> "Biểu đồ mã"
  const insideOf = (items, page) => items.filter((it) => (it.tabs || []).includes(page));
  const dirsOf = (items) => items.filter((it) => it.kind === "page").map((page) => ({
    page,
    groups: GROUPS.map((g) => ({ ...g, items: insideOf(items, page.key).filter((it) => it.kind === g.kind) })).filter((g) => g.items.length),
  }));
  const DIR_ICON = '<svg class="qt-chev" viewBox="0 0 24 24" aria-hidden="true"><path d="m9 5 7 7-7 7"/></svg>'
    + '<svg class="qt-folder" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>';
  const stateText = (on) => (on ? "Bật" : "Tắt"); // chữ cạnh công tắc

  // Nhãn sau tên một chức năng. page: thư mục đang chứa nó (null = dòng của chính tab).
  function permTags(it, items, page) {
    const tags = [];
    if (!it.grantable) tags.push('<span class="qt-tag">Chỉ quản trị viên</span>');
    if (page && (page.needs || []).includes(it.key)) tags.push('<span class="qt-tag" title="Tắt mục này thì tab mở ra không có dữ liệu">Tab cần có</span>');
    const others = page ? (it.tabs || []).filter((k) => k !== page.key).map((k) => shortName(items.find((x) => x.key === k) || { label: k })) : [];
    if (others.length) tags.push(`<small class="muted qt-shared" title="Đổi ở đây thì đổi luôn ở các tab đó">Dùng chung với ${esc(others.join(", "))}</small>`);
    return tags.join("");
  }

  // Tab là công tắc, chức năng bên trong là ô tích. attrs: thuộc tính thêm của ô.
  const checkInput = (it, attrs, on, label) => `<input type="checkbox" data-key="${esc(it.key)}"${attrs}${on ? " checked" : ""}${it.grantable ? "" : " disabled"} aria-label="${esc(label)}">`;
  const switchInput = (it, attrs, on, label) => checkInput(it, ` role="switch"${attrs}`, on, label)
    + `<span class="qt-switch-ui" aria-hidden="true"></span><span class="qt-switch-text" aria-hidden="true">${stateText(on)}</span>`;
  const isOn = (tree, it) => it.grantable && tree.draft.has(it.key);
  // Đặt lại ô theo dữ liệu; ô tích không có chữ Bật/Tắt bên cạnh
  function setInput(input, on) {
    input.checked = on;
    const text = $(".qt-switch-text", input.parentElement);
    if (text) text.textContent = stateText(on);
  }
  // Ở hai cây kia: báo mục đang đóng ở tab Đóng / mở toàn hệ thống, kẻo cấp rồi mà người dùng vẫn không vào được
  const closedTag = (tree, it) => (!it.enabled && it.grantable && tree !== systemTree
    ? '<span class="qt-tag warn" title="Đang đóng ở tab Đóng / mở toàn hệ thống: có cấp thì người dùng vẫn chưa dùng được">Đang đóng toàn hệ thống</span>' : "");
  const peopleTag = (tree, it) => (tree.people ? `<small class="muted" title="Số người dùng đang được cấp mục này">cấp cho ${num(it.clients)} người</small>` : "");

  function leafHtml(tree, it, page) {
    const title = [it.key, it.note].filter(Boolean).join(" · ");
    return `<label class="qt-leaf" title="${esc(title)}">${checkInput(it, "", isOn(tree, it), it.label)}<span class="qt-leaf-text"><span class="qt-leaf-name">${esc(it.label)}</span>`
      + `${peopleTag(tree, it)}${closedTag(tree, it)}${permTags(it, tree.items(), page)}</span></label>`;
  }

  function dirHtml(tree, { page, groups }) {
    const open = tree.open.has(page.key);
    const id = `${tree.id}-${page.key.replace(".", "-")}`;
    const body = groups.map((g) => {
      const tools = g.bulk ? `<span class="qt-sec-tools"><button type="button" class="qt-link" data-act="group-on" data-kind="${g.kind}">Bật hết</button><button type="button" class="qt-link" data-act="group-off" data-kind="${g.kind}">Tắt hết</button></span>` : "";
      return `<div class="qt-leaves kind-${g.kind}" role="group" aria-label="${esc(`${shortName(page)}: ${g.name}`)}"><div class="qt-sec-head"><h4>${g.name}</h4>${tools}</div>
        ${g.kind === "show" ? `<p class="muted qt-small">${tree.showNote}</p>` : ""}<div class="qt-leaf-grid">${g.items.map((it) => leafHtml(tree, it, page)).join("")}</div></div>`;
    }).join("");
    return `<div class="qt-dir${open ? " open" : ""}" data-dir="${esc(page.key)}">
      <div class="qt-dir-head"><button type="button" class="qt-dir-btn" data-act="dir" aria-expanded="${open}" aria-controls="${id}">${DIR_ICON}<span class="qt-dir-text"><span class="qt-dir-name">${esc(page.label)}</span><span class="qt-dir-count muted"></span>${peopleTag(tree, page)}${closedTag(tree, page)}</span></button>
        <label class="qt-switch" title="${esc([page.key, page.note].filter(Boolean).join(" · "))}">${switchInput(page, "", isOn(tree, page), page.label)}</label></div>
      <div class="qt-dir-body" id="${id}"${open ? "" : " hidden"}><p class="qt-small qt-dir-off">${tree.off}</p>${body}</div></div>`;
  }

  /* Cả khối: nút mở, thu gọn; cây; cảnh báo; hàng nút Lưu (foot). Mục chỉ quản trị viên dùng thì cấp cho ai cũng không được: chỉ để ở
     bảng chi tiết (locked) cho biết là có, hai tab kia bỏ đi cho đỡ rối. */
  function treeHtml(tree, foot) {
    const items = tree.items().filter((it) => tree.locked || it.grantable);
    return `<div class="qt-tree-tools"><button type="button" class="qt-link" data-act="dirs-open">Mở hết thư mục</button><button type="button" class="qt-link" data-act="dirs-close">Thu gọn</button></div>
      <div class="qt-tree">${dirsOf(items).map((d) => dirHtml(tree, d)).join("")}</div>
      <div class="qt-warn" id="${tree.id}-warn" hidden></div>
      <div class="qt-save"><div class="qt-row">${foot}<span class="muted qt-small" id="${tree.id}-state" aria-live="polite"></span></div>
        <p class="qt-small qt-auto" id="${tree.id}-auto" aria-live="polite" hidden></p></div>`;
  }

  // Mở, đóng thư mục: chỉ ẩn hiện, không vẽ lại, nên bản nháp và chỗ đang đứng giữ nguyên.
  function showDirs(tree) {
    for (const dir of tree.root().querySelectorAll(".qt-dir")) {
      const open = tree.open.has(dir.dataset.dir);
      dir.classList.toggle("open", open);
      $(".qt-dir-btn", dir).setAttribute("aria-expanded", String(open));
      $(".qt-dir-body", dir).hidden = !open;
    }
  }

  const flip = (set, key) => { if (!set.delete(key)) set.add(key); };
  const pageKeys = (items) => items.filter((it) => it.kind === "page").map((it) => it.key);
  const saveButtons = (act, label) => `<button type="button" class="btn-primary" data-act="${act}" data-need="change" disabled>${label}</button><button type="button" data-act="reset" data-need="change" disabled>Bỏ thay đổi</button>`;
  // Chỉ áp dụng bản đã lưu: máy chủ đọc quyền của nguồn trong database, không đọc bản nháp trên trang
  const applyButton = (text) => `<button type="button" class="qt-apply-btn" data-act="apply" data-need="saved" title="Chép cho các tài khoản đang dùng; có bước xem trước. Lưu thay đổi trước đã thì nút mới bấm được">${text}</button>`;

  function permPart() {
    const status = st.detail.user.status;
    const fresh = freshAccount();
    const foot = fresh
      ? `<button type="button" class="btn-primary" data-act="approve">Duyệt tài khoản</button>${status === "pending" ? '<button type="button" class="qt-btn-danger" data-act="deny">Từ chối</button>' : ""}`
      : saveButtons("perm-save", "Lưu quyền") + (status === "active" ? applyButton("Áp dụng cho mọi người dùng…") : "");
    return `<section class="qt-sec" aria-labelledby="qt-perm-h">
      <div class="qt-sec-head"><h3 id="qt-perm-h">${fresh ? "Quyền sẽ cấp khi duyệt" : "Quyền truy cập"}</h3>
        <span class="qt-sec-tools"><button type="button" class="qt-link" data-act="perm-default">Theo gói tài khoản mới</button><button type="button" class="qt-link" data-act="perm-all">Chọn hết</button><button type="button" class="qt-link" data-act="perm-none">Bỏ hết</button></span></div>
      <p class="muted qt-small">Mỗi tab của web là một thư mục: gạt công tắc để bật, tắt cả tab; bấm vào tên để mở, rồi tích các chức năng người này được dùng. Lưu xong người dùng tải lại trang là thấy.</p>
      ${treeHtml(userTree, foot)}
    </section>`;
  }

  /* Trạng thái của cây: số chức năng đang bật của từng thư mục, cảnh báo tab thiếu nhóm API, nút nào bấm được. */
  function updateTree(tree) {
    const box = tree.root();
    const state = $(`#${tree.id}-state`, box);
    if (!state || !tree.draft) return; // chưa tải xong, hoặc tài khoản quản trị viên (không có cây)
    const items = tree.items();
    const draft = tree.draft;
    for (const dir of box.querySelectorAll(".qt-dir")) {
      const inside = insideOf(items, dir.dataset.dir).filter((it) => it.grantable);
      dir.classList.toggle("on", draft.has(dir.dataset.dir));
      $(".qt-dir-count", dir).textContent = inside.length ? `${inside.filter((it) => draft.has(it.key)).length}/${inside.length} chức năng` : "Chỉ quản trị viên";
    }
    const byKey = new Map(items.map((it) => [it.key, it]));
    const warn = [];
    for (const it of items) {
      if (it.kind !== "page" || !draft.has(it.key)) continue;
      const miss = (it.needs || []).filter((k) => !draft.has(k)).map((k) => esc((byKey.get(k) || { label: k }).label));
      if (miss.length) warn.push(`Tab <b>${esc(shortName(it))}</b> cần mục ${miss.join(", ")}: chưa tích nên tab mở ra không có dữ liệu.`);
    }
    const w = $(`#${tree.id}-warn`, box);
    w.innerHTML = warn.join("<br>");
    w.hidden = !warn.length;
    const changed = dirty(tree);
    for (const b of box.querySelectorAll("button[data-need]")) b.disabled = (b.dataset.need === "change") !== changed;
    state.textContent = changed ? "Có thay đổi chưa lưu" : tree.state(draft.size, items.filter((it) => it.grantable).length);
  }

  function syncChecks(tree) {
    for (const box of tree.root().querySelectorAll("input[data-key]")) setInput(box, tree.draft.has(box.dataset.key));
  }

  function setDraft(tree, keys) {
    tree.draft = keys;
    tree.kept.clear();
    syncChecks(tree);
    $(`#${tree.id}-auto`).hidden = true;
    updateTree(tree);
  }

  function togglePerm(tree, input) {
    const key = input.dataset.key;
    const items = tree.items();
    const draft = tree.draft;
    const it = items.find((x) => x.key === key);
    const names = (keys) => keys.map((k) => items.find((x) => x.key === k).label).join(", ");
    let note = "";
    if (input.checked) {
      draft.add(key);
      // Toàn hệ thống: bình thường mọi thứ đều mở, nên mở lại một tab thì mở cả các nhóm API của tab. Không thì hôm trước đóng Biểu đồ,
      // hôm sau mở lại mà trợ lý AI vẫn đóng, admin khó nhận ra.
      const own = tree === systemTree && it.kind === "page" ? insideOf(items, key).filter((x) => x.kind === "api").map((x) => x.key) : [];
      const added = [...new Set([...(it.needs || []), ...(tree.kept.get(key) || own)])]
        .filter((k) => !draft.has(k) && items.some((x) => x.key === k && x.grantable));
      for (const k of added) draft.add(k);
      tree.kept.delete(key);
      if (added.length) note = `Đã bật kèm: ${names(added)}.`;
      if (it.kind === "page") { // vừa bật tab: mở thư mục để thấy bên trong có gì
        tree.open.add(key);
        showDirs(tree);
      }
    } else {
      draft.delete(key);
      if (it.kind === "page") {
        const gone = insideOf(items, key).filter((x) => x.kind === "api" && draft.has(x.key) && !x.tabs.some((t) => draft.has(t))).map((x) => x.key);
        for (const k of gone) draft.delete(k);
        tree.kept.set(key, gone);
        if (gone.length) note = `Đã tắt kèm: ${names(gone)}.`;
      }
    }
    syncChecks(tree);
    const auto = $(`#${tree.id}-auto`);
    auto.textContent = note;
    auto.hidden = !note;
    updateTree(tree);
  }

  // Các nút có ở cả ba cây. Trả true nếu đã xử lý.
  function treeAction(tree, btn) {
    switch (btn.dataset.act) {
      case "dir": flip(tree.open, btn.closest(".qt-dir").dataset.dir); showDirs(tree); return true;
      case "dirs-open": tree.open = new Set(pageKeys(tree.items())); showDirs(tree); return true;
      case "dirs-close": tree.open = new Set(); showDirs(tree); return true;
      case "reset": setDraft(tree, tree.saved()); return true;
      case "group-on": case "group-off": {
        const keys = tree.items().filter((it) => it.grantable && it.kind === btn.dataset.kind).map((it) => it.key);
        const rest = [...tree.draft].filter((k) => !keys.includes(k));
        setDraft(tree, new Set(btn.dataset.act === "group-on" ? [...rest, ...keys] : rest));
        return true;
      }
      default: return false;
    }
  }

  function infoPart(u, self) {
    const lim = u.ai_token_limit;
    const mode = lim == null ? "default" : lim === 0 ? "off" : "custom";
    const opt = (value, text) => `<option value="${value}"${mode === value ? " selected" : ""}>${text}</option>`;
    const ai = u.role === "admin"
      ? '<div class="qt-field"><span>Hạn mức trợ lý AI mỗi ngày</span><p class="qt-static">Không giới hạn (quản trị viên)</p></div>'
      : `<div class="qt-field"><label for="qt-ai-mode">Hạn mức trợ lý AI mỗi ngày</label>
          <div class="qt-inline"><select id="qt-ai-mode" name="ai_mode">${opt("default", `Mặc định (${num(AI_DEFAULT)} token)`)}${opt("custom", "Tự đặt")}${opt("off", "Không cho dùng")}</select>
          <input name="ai_limit" aria-label="Số token mỗi ngày" inputmode="numeric" data-num="int" placeholder="Số token" autocomplete="off" value="${mode === "custom" ? vnNum.input(lim) : ""}"${mode === "custom" ? "" : " hidden"}></div>
          <small class="muted">Hôm nay đã dùng ${num((u.ai || {}).used)} token.</small></div>`;
    const role = (value, text) => `<option value="${value}"${u.role === value ? " selected" : ""}>${text}</option>`;
    return `<section class="qt-sec" aria-labelledby="qt-info-h"><h3 id="qt-info-h">Thông tin tài khoản</h3>
      <form id="qt-info" class="qt-form" novalidate>
        <label class="qt-field"><span>Họ tên</span><input name="name" maxlength="100" value="${esc(u.name || "")}" autocomplete="off"></label>
        <label class="qt-field"><span>Vai trò</span><select name="role"${self ? " disabled" : ""}>${role("client", "Người dùng")}${role("admin", "Quản trị viên")}</select></label>
        ${ai}
        <label class="qt-field wide"><span>Ghi chú (chỉ quản trị viên thấy)</span><input name="note" maxlength="255" value="${esc(u.note || "")}" autocomplete="off"></label>
        <div class="qt-row wide"><button type="submit" class="btn-primary">Lưu thông tin</button></div>
      </form></section>`;
  }

  function device(ua) {
    const s = String(ua || "");
    const browser = /Edg\//.test(s) ? "Edge" : /OPR\//.test(s) ? "Opera" : /Chrome\//.test(s) ? "Chrome" : /Firefox\//.test(s) ? "Firefox"
      : /Safari\//.test(s) ? "Safari" : /python|curl|httpx|requests|postman/i.test(s) ? "Script" : "Trình duyệt";
    const os = /Windows/.test(s) ? "Windows" : /Android/.test(s) ? "Android" : /iPhone|iPad/.test(s) ? "iOS"
      : /Macintosh|Mac OS X/.test(s) ? "macOS" : /Linux/.test(s) ? "Linux" : "";
    return os ? `${browser} trên ${os}` : browser;
  }

  function sessionPart(list, self) {
    const items = list.map((s) => `<li><b>${esc(device(s.user_agent))}</b><span class="muted">${s.ip ? `${esc(s.ip)} · ` : ""}dùng gần nhất ${when(s.last_used_at || s.created_at)}</span></li>`).join("");
    const button = !self && list.length ? '<button type="button" data-act="logout">Đăng xuất mọi nơi</button>' : "";
    return `<section class="qt-sec" aria-labelledby="qt-ses-h"><div class="qt-sec-head"><h3 id="qt-ses-h">Phiên đăng nhập (${list.length})</h3>${button}</div>
      ${items ? `<ul class="qt-sessions">${items}</ul>` : '<p class="muted qt-small">Không có phiên nào đang mở.</p>'}</section>`;
  }

  function usagePart(list) {
    const body = list.map((r) => `<tr><td>${day(r.day)}</td><td class="num">${r.estimated ? '<span title="Ước tính: mô hình không báo số token">≈</span> ' : ""}${num(r.tokens)}</td><td class="num">${num(r.requests)}</td></tr>`).join("");
    return `<section class="qt-sec" aria-labelledby="qt-use-h"><h3 id="qt-use-h">Trợ lý AI 7 ngày gần nhất</h3>
      ${body ? `<table class="qt-mini"><thead><tr><th>Ngày</th><th class="num">Token</th><th class="num">Lượt hỏi</th></tr></thead><tbody>${body}</tbody></table>` : '<p class="muted qt-small">Chưa dùng trợ lý AI.</p>'}</section>`;
  }

  const otherPart = () => `<section class="qt-sec" aria-labelledby="qt-other-h"><h3 id="qt-other-h">Khác</h3>
    <div class="qt-row"><button type="button" data-act="clear-settings">Xóa cài đặt giao diện</button><button type="button" class="qt-btn-danger" data-act="delete">Xóa tài khoản</button></div></section>`;

  /* ---------- Việc trên một tài khoản ---------- */
  async function savePerms(u) {
    const r = await send("PUT", `admin/users/${u.id}/permissions`, { set: [...userTree.draft], with_needs: false });
    st.detail.catalog = r.catalog;
    st.detail.user = { ...st.detail.user, ...r.user };
    startDraft(userTree);
    renderDetail();
    flash(`Đã lưu quyền của ${u.email}.`);
    loadUsers().catch(fail);
  }

  async function approveWithDraft(u) {
    const keys = [...userTree.draft];
    await send("POST", `admin/users/${u.id}/approve`, { grant_defaults: false });
    if (u.role !== "admin") await send("PUT", `admin/users/${u.id}/permissions`, { set: keys, with_needs: false });
    flash(`Đã duyệt ${u.email}, cấp ${keys.length} mục.`);
    await refreshAfter(u.id);
  }

  async function deny(u, btn) {
    const ok = await confirmBox({
      title: "Từ chối tài khoản?", ok: "Từ chối", danger: true, note: true,
      text: `${u.email} sẽ không đăng nhập được. Muốn cho dùng sau này thì mở tài khoản này ra và bấm Duyệt.`,
    });
    if (!ok) return;
    await run(btn, async () => {
      await send("POST", `admin/users/${u.id}/deny`, ok.note ? { note: ok.note } : {});
      flash(`Đã từ chối ${u.email}.`);
      await refreshAfter(u.id);
    });
  }

  async function disable(u, btn) {
    const ok = await confirmBox({
      title: "Khóa tài khoản?", ok: "Khóa", danger: true, note: true,
      text: `${u.email} bị đăng xuất ở mọi nơi ngay và không đăng nhập lại được tới khi mở khóa. Quyền đã cấp vẫn giữ.`,
    });
    if (!ok) return;
    await run(btn, async () => {
      await send("POST", `admin/users/${u.id}/disable`, ok.note ? { note: ok.note } : {});
      flash(`Đã khóa ${u.email}.`);
      await refreshAfter(u.id);
    });
  }

  async function logoutAll(u, btn) {
    const ok = await confirmBox({
      title: "Đăng xuất mọi nơi?", ok: "Đăng xuất",
      text: `Mọi phiên đăng nhập của ${u.email} bị thu hồi ngay. Người này đăng nhập lại là dùng tiếp.`,
    });
    if (!ok) return;
    await run(btn, async () => {
      const r = await send("POST", `admin/users/${u.id}/logout`);
      st.detail.sessions = r.sessions || [];
      renderDetail();
      flash(`Đã đăng xuất ${u.email} ở mọi nơi.`);
    });
  }

  async function clearSettings(u, btn) {
    const ok = await confirmBox({
      title: "Xóa cài đặt giao diện?", ok: "Xóa cài đặt", danger: true,
      text: `Tab biểu đồ, hình vẽ, chỉ báo, giao diện sáng tối... đã lưu của ${u.email} bị xóa; lần mở trang sau trình duyệt của người đó cũng xóa theo.`,
    });
    if (!ok) return;
    await run(btn, async () => {
      await send("DELETE", `admin/users/${u.id}/settings`);
      flash(`Đã xóa cài đặt giao diện của ${u.email}.`);
    });
  }

  async function removeUser(u, btn) {
    const ok = await confirmBox({
      title: "Xóa hẳn tài khoản?", ok: "Xóa tài khoản", danger: true,
      text: `Xóa ${u.email} cùng quyền, phiên đăng nhập, cài đặt, chat trợ lý AI và bộ lọc đã lưu của người này. Không hoàn tác được.`,
    });
    if (!ok) return;
    await run(btn, async () => {
      await send("DELETE", `admin/users/${u.id}`);
      closeDetail();
      flash(`Đã xóa ${u.email}.`);
      await loadUsers();
    });
  }

  async function saveInfo(form) {
    const u = st.detail.user;
    const f = form.elements;
    const body = { name: f.name.value.trim(), note: f.note.value.trim() };
    if (!f.role.disabled && f.role.value !== u.role) {
      const toAdmin = f.role.value === "admin";
      const ok = await confirmBox(toAdmin
        ? { title: "Cấp quyền quản trị viên?", ok: "Cấp quyền quản trị", danger: true,
            text: `${u.email} sẽ dùng được mọi chức năng, mọi API và trang Quản trị (duyệt, khóa, xóa tài khoản khác).` }
        : { title: "Bỏ quyền quản trị viên?", ok: "Bỏ quyền quản trị",
            text: `${u.email} thành người dùng thường, chỉ dùng các mục được bật ở phần Quyền truy cập.` });
      if (!ok) return;
      body.role = f.role.value;
    }
    if (u.role === "client" && f.ai_mode) { // hạn mức chỉ có nghĩa với người dùng; quản trị viên không giới hạn
      const mode = f.ai_mode.value;
      if (mode === "custom") {
        const n = vnNum.parse(f.ai_limit.value);
        if (!Number.isInteger(n) || n <= 0) {
          showError("Hạn mức tự đặt: nhập số token mỗi ngày, số nguyên lớn hơn 0 (ví dụ 50.000).");
          f.ai_limit.focus();
          return;
        }
        body.ai_token_limit = n;
      } else {
        body.ai_token_limit = mode === "off" ? 0 : null;
      }
    }
    await run(form.querySelector("button[type=submit]"), async () => {
      await send("PATCH", `admin/users/${u.id}`, body);
      flash(`Đã lưu thông tin ${u.email}.`);
      await refreshAfter(u.id); // đổi vai trò thì danh mục quyền, hạn mức cũng đổi
    });
  }

  const detail = $("#qt-detail");
  detail.addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-act]");
    if (!btn || !st.detail) return;
    if (treeAction(userTree, btn)) return undefined;
    const u = st.detail.user;
    switch (btn.dataset.act) {
      case "close": return closeDetail();
      case "perm-default": return setDraft(userTree, pick(st.detail.catalog, "default_grant"));
      case "perm-all": return setDraft(userTree, pick(st.detail.catalog, "grantable"));
      case "perm-none": return setDraft(userTree, new Set());
      case "apply": return openApply(u.id, `quyền của ${u.email}`);
      case "perm-save": return run(btn, () => savePerms(u));
      case "approve": return run(btn, () => approveWithDraft(u));
      case "deny": return deny(u, btn);
      case "enable": return run(btn, async () => {
        await send("POST", `admin/users/${u.id}/approve`, { grant_defaults: false });
        flash(`Đã mở khóa ${u.email}.`);
        await refreshAfter(u.id);
      });
      case "disable": return disable(u, btn);
      case "logout": return logoutAll(u, btn);
      case "clear-settings": return clearSettings(u, btn);
      case "delete": return removeUser(u, btn);
      default: return undefined;
    }
  });
  detail.addEventListener("change", (e) => {
    if (e.target.matches("input[type=checkbox][data-key]")) return togglePerm(userTree, e.target);
    if (e.target.name === "ai_mode") {
      const input = e.target.form.elements.ai_limit;
      input.hidden = e.target.value !== "custom";
      if (!input.hidden) input.focus();
    }
    return undefined;
  });
  detail.addEventListener("submit", (e) => {
    if (e.target.id !== "qt-info") return;
    e.preventDefault();
    saveInfo(e.target).catch(fail);
  });

  /* ---------- Gói cho tài khoản mới, Đóng / mở toàn hệ thống ---------- */
  function setCatalog(data, saved) { // saved: cây vừa lưu, bản nháp của nó về theo máy chủ; cây kia đang sửa dở thì giữ
    const keep = [freshTree, systemTree].filter((t) => t !== saved && dirty(t));
    st.catalog = data.items || [];
    st.undo = data.undo || null;
    for (const tree of [freshTree, systemTree]) {
      if (!keep.includes(tree)) startDraft(tree);
    }
    renderCatalog();
  }

  async function loadCatalog() {
    const mine = ++catSeq;
    try {
      const data = await api("admin/catalog");
      if (mine === catSeq) setCatalog(data);
    } catch (err) {
      fail(err);
    }
  }

  function renderCatalog() {
    $("#qt-fresh-box").innerHTML = treeHtml(freshTree, saveButtons("save", "Lưu gói") + applyButton("Áp dụng cho người dùng đang có…"));
    $("#qt-system-box").innerHTML = treeHtml(systemTree, saveButtons("save", "Lưu"));
    updateTree(freshTree);
    updateTree(systemTree);
    const u = st.undo;
    $("#qt-undo").hidden = !u;
    if (u) {
      $("#qt-undo-text").textContent = `Lần áp dụng gần nhất: ${when(u.at)}, từ ${u.source}, đổi quyền của ${num(u.users)} người `
        + `(${u.mode === "replace" ? "thay toàn bộ" : "chỉ thêm quyền còn thiếu"}).`;
    }
  }

  /* Kể tên các mục trong câu xác nhận. Nhóm API mà một tab cũng được kể tên đã cần thì bỏ: kể cả hai thành "Tin tức, Tin tức". */
  function namesOf(items, text = shortName) {
    const covered = new Set(items.flatMap((it) => (it.kind === "page" ? it.needs || [] : [])));
    const list = items.filter((it) => !covered.has(it.key));
    return list.slice(0, NAMES_MAX).map(text).join(", ") + (list.length > NAMES_MAX ? ` và ${list.length - NAMES_MAX} mục khác` : "");
  }

  async function saveSystem(btn) {
    const closing = st.catalog.filter((it) => it.grantable && it.enabled && !systemTree.draft.has(it.key));
    if (closing.length) {
      const core = closing.some((it) => it.core) ? " Trong đó có nhóm lõi (giá, nến): hầu hết các trang sẽ không có dữ liệu." : "";
      const ok = await confirmBox({
        title: `Đóng ${closing.length} mục với mọi người dùng?`, ok: "Đóng", danger: true,
        text: `${namesOf(closing)}. Không người dùng nào dùng được, kể cả người đã được cấp; mở lại thì họ dùng tiếp như cũ.${core} Quản trị viên không bị ảnh hưởng.`,
      });
      if (!ok) return;
    }
    await saveTree(systemTree, btn, "Đã lưu: người dùng tải lại trang là thấy.");
  }

  const saveTree = (tree, btn, done) => run(btn, async () => {
    setCatalog(await send("PUT", "admin/catalog", { [tree.field]: [...tree.draft] }), tree);
    flash(done);
  });

  for (const tree of [freshTree, systemTree]) {
    tree.root().addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-act]");
      if (!btn || treeAction(tree, btn)) return;
      if (btn.dataset.act === "apply") openApply("default", "gói cho tài khoản mới");
      else if (btn.dataset.act === "undo") undoApply(btn);
      else if (btn.dataset.act === "save") {
        if (tree === systemTree) saveSystem(btn);
        else saveTree(tree, btn, "Đã lưu gói: tài khoản duyệt từ giờ sẽ nhận gói này, tài khoản cũ giữ nguyên.");
      }
    });
    tree.root().addEventListener("change", (e) => {
      if (e.target.matches("input[data-key]")) togglePerm(tree, e.target);
    });
  }

  /* ---------- Áp dụng cho mọi người dùng ---------- */
  const applyBox = $("#qt-apply");
  const applyOk = $("#qt-apply-ok");
  const applyMode = () => $("input[name=mode]:checked", applyBox).value;
  let applySource = null; // "default" hoặc id tài khoản nguồn
  let applySeq = 0;

  function openApply(source, name) {
    applySource = source;
    $("#qt-apply-source").textContent = `Chép ${name} sang mọi tài khoản ${source === "default" ? "" : "khác "}đang dùng. `
      + "Không đụng tới quản trị viên, tài khoản chờ duyệt, bị từ chối hay bị khóa; không chép vai trò, hạn mức token, ghi chú.";
    $("input[name=mode][value=add]", applyBox).checked = true;
    applyBox.showModal();
    previewApply();
  }

  async function previewApply() { // đếm trước, chưa ghi gì
    const mine = ++applySeq;
    const out = $("#qt-apply-preview");
    applyOk.disabled = true;
    out.textContent = "Đang đếm…";
    try {
      const r = await send("POST", "admin/permissions/apply", { source: applySource, mode: applyMode(), dry_run: true });
      if (mine !== applySeq) return;
      out.innerHTML = previewHtml(r);
      applyOk.disabled = !r.changed;
      applyOk.textContent = r.changed ? `Áp dụng cho ${num(r.changed)} người` : "Áp dụng";
      applyOk.classList.toggle("btn-danger", r.removed_users > 0);
    } catch (err) {
      if (mine === applySeq) out.textContent = err.message;
    }
  }

  function previewHtml(r) {
    if (!r.total) return "Không có người dùng nào để áp dụng.";
    if (!r.changed) return `Cả ${num(r.total)} người đều đã có đủ, không có gì để đổi.`;
    const list = (field) => namesOf(r.items.filter((x) => x[field]), (x) => `${esc(shortName(x))} (${num(x[field])} người)`);
    const same = r.total - r.changed;
    return [
      r.added_users ? `<p><b>${num(r.added_users)} người được thêm quyền:</b> ${list("add")}.</p>` : "",
      r.removed_users ? `<p class="qt-loss"><b>${num(r.removed_users)} người bị bớt quyền:</b> ${list("remove")}.</p>` : "",
      same ? `<p>${num(same)} người giữ nguyên.</p>` : "",
    ].join("");
  }

  // Quyền vừa đổi hàng loạt: bỏ bản nháp của tài khoản đang mở, kẻo bấm Lưu lại ghi đè về quyền cũ
  async function afterBulk() {
    if (st.detail) startDraft(userTree);
    await Promise.all([loadUsers(), loadCatalog(), st.selected ? loadDetail(st.selected) : null]);
  }

  applyBox.addEventListener("change", previewApply);
  applyBox.addEventListener("close", () => {
    applySeq++;
    if (applyBox.returnValue !== "ok") return;
    applyBox.returnValue = "";
    run(null, async () => {
      const r = await send("POST", "admin/permissions/apply", { source: applySource, mode: applyMode() });
      flash(`Đã đổi quyền của ${num(r.changed)} người. Hoàn tác được ở tab Gói cho tài khoản mới.`);
      await afterBulk();
    });
  });

  async function undoApply(btn) {
    const ok = await confirmBox({
      title: "Hoàn tác lần áp dụng gần nhất?", ok: "Hoàn tác",
      text: `Trả lại quyền trước đó của ${num(st.undo.users)} người. Mục khác mà bạn sửa tay sau lần áp dụng thì giữ nguyên.`,
    });
    if (!ok) return;
    await run(btn, async () => {
      const r = await send("POST", "admin/permissions/undo");
      flash(`Đã trả lại quyền cũ cho ${num(r.restored)} người.`);
      await afterBulk();
    });
  }

  /* ---------- Token AI ---------- */
  async function loadUsage() {
    const mine = ++usageSeq;
    try {
      const data = await api("admin/usage", { days: st.days });
      if (mine !== usageSeq) return;
      renderUsage(data.rows || []);
    } catch (err) {
      fail(err);
    }
  }

  function renderUsage(list) {
    const tokens = list.reduce((a, r) => a + r.tokens, 0);
    const asks = list.reduce((a, r) => a + r.requests, 0);
    $("#qt-usage-sum").textContent = list.length ? `Tổng ${num(tokens)} token, ${num(asks)} lượt hỏi trong ${st.days} ngày` : "";
    const body = $("#qt-usage-rows");
    if (!list.length) {
      body.innerHTML = `<tr class="qt-empty"><td colspan="4" class="empty">Chưa ai dùng trợ lý AI trong ${st.days} ngày qua.</td></tr>`;
      return;
    }
    body.innerHTML = list.map((r) => `<tr data-id="${r.user_id}" tabindex="0" title="Mở tài khoản này"><td>${day(r.day)}</td><td>${esc(r.email || `#${r.user_id}`)}</td>`
      + `<td class="num">${r.estimated ? '<span title="Ước tính: mô hình không báo số token">≈</span> ' : ""}${num(r.tokens)}</td><td class="num">${num(r.requests)}</td></tr>`).join("");
  }

  $("#qt-days").addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-days]");
    if (!btn) return;
    st.days = Number(btn.dataset.days);
    for (const b of $("#qt-days").querySelectorAll("button")) {
      const on = b === btn;
      b.classList.toggle("active", on);
      b.setAttribute("aria-pressed", String(on));
    }
    loadUsage();
  });

  function openFromUsage(tr) { // bấm dòng token: sang tab Tài khoản, mở người đó
    const id = Number(tr.dataset.id);
    if (!st.users.some((u) => u.id === id)) return;
    st.filter = "all";
    renderStatus();
    renderUsers();
    setTab("users");
    select(id);
  }
  $("#qt-usage-rows").addEventListener("click", (e) => {
    const tr = e.target.closest("tr[data-id]");
    if (tr) openFromUsage(tr);
  });
  $("#qt-usage-rows").addEventListener("keydown", (e) => {
    if ((e.key === "Enter" || e.key === " ") && e.target.matches("tr[data-id]")) {
      e.preventDefault();
      openFromUsage(e.target);
    }
  });

  /* ---------- Khởi động ---------- */
  // Quay lại trang (đổi tab trình duyệt): tải lại danh sách để thấy người vừa đăng ký; bảng chi tiết giữ nguyên chỗ đang sửa
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) loadUsers().catch(fail);
  });

  const start = Object.keys(TABS).find((k) => `#${TABS[k]}` === location.hash) || "users";
  loadUsers().catch(fail);
  if (start !== "users") setTab(start, false);
})();
