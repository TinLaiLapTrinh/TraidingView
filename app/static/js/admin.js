/* Trang Quản trị /quan-tri (chỉ admin; templates/admin.html, routes/admin.py). Người dùng yêu cầu 28/12/2026: duyệt tài khoản và
 * cấp quyền ngay trên trang, thay cho việc bấm từng API trên Swagger.
 *
 * - Tài khoản: tải cả danh sách một lần (vài chục, vài trăm người) rồi lọc trạng thái, tìm chữ ngay trên trình duyệt. Dòng chờ
 *   duyệt có nút Duyệt nhanh (cấp các mục "cấp sẵn khi duyệt"). Bấm dòng mở bảng chi tiết bên phải (màn hẹp: bên dưới).
 * - Quyền từng người: bản nháp st.draft là các ô đang tích; Lưu gửi cả danh sách ({set}, with_needs false) để lưu đúng như đang
 *   thấy. Tích một trang thì tự tích kèm nhóm API trang đó cần (needs của danh mục); bỏ tích thì không tự bỏ, vì trang khác có
 *   thể cần. Tài khoản chưa được cấp gì (chờ duyệt, bị từ chối): bản nháp bắt đầu từ các mục cấp sẵn, nút Duyệt cấp đúng bản nháp.
 *   Khung "Hiển thị trên biểu đồ" (người dùng yêu cầu 31/12/2026) khác các khung kia: ai cũng có sẵn, bỏ tích là tắt chỉ báo hay
 *   chức năng dự phóng đó của riêng người này; có nút bật hết, tắt hết riêng.
 * - Chức năng & quyền: công tắc chung từng mục, gửi ngay khi gạt; lỗi thì gạt lại như cũ.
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
  const TABS = { users: "tai-khoan", catalog: "chuc-nang", usage: "token-ai" }; // tab <-> #hash: tải lại trang vẫn ở tab đó
  const STATUS_ORDER = ["pending", "active", "disabled", "denied"];
  const KINDS = ["page", "api", "indicator", "show"];
  const FRESH = new Set(["pending", "denied"]); // chưa được cấp gì: bản nháp quyền bắt đầu từ các mục cấp sẵn
  const FLASH_MS = 3500;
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
    draft: null, // Set khóa quyền đang tích
    catalog: [], // danh mục quyền + công tắc chung (tab Chức năng & quyền)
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
    if (name === "catalog") loadCatalog();
    else if (name === "usage") loadUsage();
    else if (st.selected) loadDetail(st.selected); // công tắc chung có thể vừa đổi ở tab kia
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
      ? `<span class="qt-quick"><button type="button" class="btn-primary" data-act="quick-approve" data-id="${u.id}" title="Duyệt và cấp các mục cấp sẵn khi duyệt">Duyệt</button>`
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
      flash(`Đã duyệt ${u.email}, cấp ${(r.granted_defaults || []).length} mục cấp sẵn.`);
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
      st.detail = data;
      startDraft();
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
    st.draft = null;
    const box = $("#qt-detail");
    box.hidden = true;
    box.innerHTML = "";
    $("#qt-users").classList.remove("open");
    markSelected();
  }

  const freshAccount = () => FRESH.has(st.detail.user.status);
  const grantable = () => st.detail.catalog.filter((it) => it.grantable);
  const grantedSet = () => new Set(grantable().filter((it) => it.granted).map((it) => it.key));
  const defaultSet = () => new Set(grantable().filter((it) => it.default_grant).map((it) => it.key));

  function startDraft() {
    st.draft = freshAccount() ? defaultSet() : grantedSet();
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
    updatePermState();
  }

  function statusPart(u, self) {
    const decided = u.approved_at ? ` · ${u.status === "denied" ? "Từ chối" : "Duyệt"} ${when(u.approved_at)}` : "";
    const dates = `<p class="muted qt-small">Đăng ký ${when(u.created_at)}${decided} · Đăng nhập gần nhất ${u.last_login_at ? when(u.last_login_at) : "chưa có"}</p>`;
    const note = u.note ? `<p class="qt-small"><span class="muted">Ghi chú:</span> ${esc(u.note)}</p>` : "";
    let act = "";
    if (!self) {
      if (u.status === "pending") act = '<p class="qt-hint">Tài khoản đang chờ duyệt: tích các mục người này được dùng ở dưới rồi bấm <b>Duyệt tài khoản</b>.</p>';
      else if (u.status === "denied") act = '<p class="qt-hint">Tài khoản đã bị từ chối. Muốn cho dùng thì tích quyền ở dưới rồi bấm <b>Duyệt tài khoản</b>.</p>';
      else if (u.status === "active") act = '<div class="qt-row"><button type="button" class="qt-btn-danger" data-act="disable">Khóa tài khoản</button></div>';
      else if (u.status === "disabled") act = '<div class="qt-row"><button type="button" class="btn-primary" data-act="enable">Mở khóa</button><span class="muted qt-small">Đăng nhập lại được, giữ các quyền cũ.</span></div>';
    }
    return dates + note + act;
  }

  const adminPerms = () => '<section class="qt-sec"><h3>Quyền truy cập</h3><p class="muted qt-small">Quản trị viên dùng được mọi chức năng, mọi API và trang Quản trị.</p></section>';

  function permItem(it) {
    const tags = [];
    if (!it.grantable) tags.push('<span class="qt-tag">Chỉ quản trị viên</span>');
    if (!it.enabled && it.grantable) tags.push('<span class="qt-tag warn" title="Công tắc chung đang tắt (tab Chức năng &amp; quyền): có cấp thì người dùng vẫn chưa dùng được">Đang tắt chung</span>');
    if (it.core) tags.push('<span class="qt-tag">Lõi</span>');
    const title = [it.key, it.note].filter(Boolean).join(" · ");
    const on = it.grantable && st.draft.has(it.key);
    return `<label class="qt-perm${it.grantable ? "" : " locked"}" title="${esc(title)}"><input type="checkbox" data-key="${esc(it.key)}"${on ? " checked" : ""}${it.grantable ? "" : " disabled"}>`
      + `<span class="qt-perm-text">${esc(it.label)}${tags.join("")}</span></label>`;
  }

  function permPart() {
    const items = st.detail.catalog;
    const status = st.detail.user.status;
    const fresh = freshAccount();
    const groups = KINDS.map((kind) => {
      const list = items.filter((it) => it.kind === kind);
      if (!list.length) return "";
      const tools = kind !== "show" ? "" : `<p class="muted qt-small qt-show-note">Ai cũng có sẵn; bỏ tích thì mục đó mất khỏi biểu đồ của riêng người này.
        <button type="button" class="qt-link" data-act="show-all">Bật hết</button><button type="button" class="qt-link" data-act="show-none">Tắt hết</button></p>`;
      return `<fieldset class="qt-perm-group kind-${kind}"><legend>${esc(list[0].section)}</legend>${tools}<div class="qt-perm-grid">${list.map(permItem).join("")}</div></fieldset>`;
    }).join("");
    const foot = fresh
      ? `<button type="button" class="btn-primary" data-act="approve">Duyệt tài khoản</button>${status === "pending" ? '<button type="button" class="qt-btn-danger" data-act="deny">Từ chối</button>' : ""}`
      : '<button type="button" class="btn-primary" data-act="perm-save" disabled>Lưu quyền</button><button type="button" data-act="perm-reset" disabled>Hoàn tác</button>';
    return `<section class="qt-sec" aria-labelledby="qt-perm-h">
      <div class="qt-sec-head"><h3 id="qt-perm-h">${fresh ? "Quyền sẽ cấp khi duyệt" : "Quyền truy cập"}</h3>
        <span class="qt-sec-tools"><button type="button" class="qt-link" data-act="perm-default">Theo mặc định</button><button type="button" class="qt-link" data-act="perm-all">Chọn hết</button><button type="button" class="qt-link" data-act="perm-none">Bỏ hết</button></span></div>
      <p class="muted qt-small">Tích mục người này được dùng. Tích một trang thì nhóm API trang đó cần được tích kèm. Quyền có hiệu lực ngay; người dùng tải lại trang là thấy.</p>
      ${groups}
      <p class="qt-small qt-auto" id="qt-perm-auto" aria-live="polite" hidden></p>
      <div class="qt-warn" id="qt-perm-warn" hidden></div>
      <div class="qt-row">${foot}<span class="muted qt-small" id="qt-perm-state" aria-live="polite"></span></div>
    </section>`;
  }

  /* Trạng thái phần quyền: cảnh báo trang thiếu nhóm API, nút Lưu / Hoàn tác chỉ bật khi có thay đổi. */
  function updatePermState() {
    const box = $("#qt-detail");
    if (!st.detail || st.detail.user.role === "admin" || !$("#qt-perm-state", box)) return;
    const byKey = new Map(st.detail.catalog.map((it) => [it.key, it]));
    const warn = [];
    for (const it of st.detail.catalog) {
      if (it.kind !== "page" || !st.draft.has(it.key)) continue;
      const miss = (it.needs || []).filter((k) => !st.draft.has(k)).map((k) => esc((byKey.get(k) || { label: k }).label));
      if (miss.length) warn.push(`Trang <b>${esc(it.label)}</b> cần nhóm API ${miss.join(", ")}: chưa tích thì trang mở ra không có dữ liệu.`);
    }
    const w = $("#qt-perm-warn", box);
    w.innerHTML = warn.join("<br>");
    w.hidden = !warn.length;
    const fresh = freshAccount();
    const base = fresh ? null : grantedSet();
    const changed = !fresh && !sameSet(st.draft, base);
    for (const act of ["perm-save", "perm-reset"]) {
      const b = $(`[data-act="${act}"]`, box);
      if (b) b.disabled = !changed;
    }
    $("#qt-perm-state", box).textContent = fresh ? `Sẽ cấp ${st.draft.size} mục`
      : changed ? "Có thay đổi chưa lưu" : `Đang có ${base.size} mục`;
  }

  function syncChecks() {
    for (const box of document.querySelectorAll("#qt-detail input[data-key]")) box.checked = st.draft.has(box.dataset.key);
  }

  function setDraft(keys) {
    st.draft = keys;
    syncChecks();
    $("#qt-perm-auto").hidden = true;
    updatePermState();
  }

  function togglePerm(input) {
    const key = input.dataset.key;
    const items = st.detail.catalog;
    const auto = $("#qt-perm-auto");
    auto.hidden = true;
    if (!input.checked) {
      st.draft.delete(key);
    } else {
      st.draft.add(key);
      const it = items.find((x) => x.key === key);
      const added = ((it && it.needs) || []).filter((k) => !st.draft.has(k) && items.some((x) => x.key === k && x.grantable));
      if (added.length) {
        for (const k of added) st.draft.add(k);
        syncChecks();
        auto.textContent = `Đã tích kèm: ${added.map((k) => items.find((x) => x.key === k).label).join(", ")} (trang ${it.label} cần).`;
        auto.hidden = false;
      }
    }
    updatePermState();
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
    const r = await send("PUT", `admin/users/${u.id}/permissions`, { set: [...st.draft], with_needs: false });
    st.detail.catalog = r.catalog;
    st.detail.user = { ...st.detail.user, ...r.user };
    startDraft();
    renderDetail();
    flash(`Đã lưu quyền của ${u.email}.`);
    loadUsers().catch(fail);
  }

  async function approveWithDraft(u) {
    const keys = [...st.draft];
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
            text: `${u.email} thành người dùng thường, chỉ dùng các mục được tích ở phần Quyền truy cập.` });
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
    const u = st.detail.user;
    switch (btn.dataset.act) {
      case "close": return closeDetail();
      case "perm-default": return setDraft(defaultSet());
      case "perm-all": return setDraft(new Set(grantable().map((it) => it.key)));
      case "perm-none": return setDraft(new Set());
      case "show-all": case "show-none": {
        const keys = st.detail.catalog.filter((it) => it.kind === "show").map((it) => it.key);
        const rest = [...st.draft].filter((k) => !keys.includes(k));
        return setDraft(new Set(btn.dataset.act === "show-all" ? [...rest, ...keys] : rest));
      }
      case "perm-reset": return setDraft(grantedSet());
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
    if (e.target.matches("input[type=checkbox][data-key]")) return togglePerm(e.target);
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

  /* ---------- Chức năng & quyền: công tắc chung ---------- */
  async function loadCatalog() {
    const mine = ++catSeq;
    try {
      const data = await api("admin/catalog");
      if (mine !== catSeq) return;
      st.catalog = data.items || [];
      renderCatalog();
    } catch (err) {
      fail(err);
    }
  }

  function switchHtml(it, field, label) {
    const on = Boolean(it[field]);
    return `<label class="qt-switch"><input type="checkbox" role="switch" data-key="${esc(it.key)}" data-field="${field}"${on ? " checked" : ""}${it.grantable ? "" : " disabled"} aria-label="${esc(label)}: ${esc(it.label)}">`
      + `<span class="qt-switch-ui" aria-hidden="true"></span><span class="qt-switch-text">${on ? "Bật" : "Tắt"}</span></label>`;
  }

  function catRow(it) {
    const tags = [];
    if (!it.grantable) tags.push('<span class="qt-tag">Chỉ quản trị viên</span>');
    if (it.core) tags.push('<span class="qt-tag">Lõi</span>');
    return `<tr data-key="${esc(it.key)}"><td><span class="qt-cat-name"><b>${esc(it.label)}</b>${tags.join("")}</span>`
      + `<small class="muted">${esc(it.key)}${it.note ? ` · ${esc(it.note)}` : ""}</small></td>`
      + `<td>${switchHtml(it, "enabled", "Bật cho người dùng")}</td><td>${switchHtml(it, "default_grant", "Cấp sẵn khi duyệt")}</td>`
      + `<td class="num">${it.grantable ? num(it.clients) : "—"}</td></tr>`;
  }

  function renderCatalog() {
    const out = [];
    for (const kind of KINDS) {
      const list = st.catalog.filter((it) => it.kind === kind);
      if (!list.length) continue;
      out.push(`<tr class="qt-cat-sec"><th colspan="4" scope="colgroup">${esc(list[0].section)}</th></tr>`, ...list.map(catRow));
    }
    $("#qt-cat-rows").innerHTML = out.join("");
  }

  $("#qt-cat-rows").addEventListener("change", async (e) => {
    const input = e.target.closest("input[data-field]");
    if (!input) return;
    const { key, field } = input.dataset;
    const want = input.checked;
    const it = st.catalog.find((x) => x.key === key);
    if (field === "enabled" && !want && it && it.core) {
      const ok = await confirmBox({
        title: `Tắt "${it.label}" với mọi người dùng?`, ok: "Tắt", danger: true,
        text: "Đây là nhóm lõi: hầu hết các trang cần nhóm này, tắt đi thì người dùng mở trang sẽ không có dữ liệu. Quản trị viên không bị ảnh hưởng.",
      });
      if (!ok) {
        input.checked = true;
        return;
      }
    }
    input.disabled = true;
    showError("");
    try {
      const r = await send("PUT", `admin/catalog/${encodeURIComponent(key)}`, { [field]: want });
      const i = st.catalog.findIndex((x) => x.key === key);
      if (i >= 0) st.catalog[i] = r.item;
      const label = r.item.label;
      flash(field === "enabled"
        ? `${label}: ${want ? "đã mở lại cho người dùng được cấp" : "đã đóng với mọi người dùng"}.`
        : `${label}: ${want ? "sẽ cấp sẵn khi duyệt tài khoản mới" : "không cấp sẵn khi duyệt nữa"}.`);
    } catch (err) {
      input.checked = !want;
      fail(err);
    } finally {
      input.disabled = false;
      const text = input.parentElement.querySelector(".qt-switch-text");
      if (text) text.textContent = input.checked ? "Bật" : "Tắt";
    }
  });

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
