/* Trang Tin tức (/tin-tuc, người dùng yêu cầu 26/12/2026): tin tổng hợp các báo từ /api/news (services/news.py). Bộ lọc gọn
 * một hàng: mã cổ phiếu (thêm 28/12/2026: tin theo mã của CafeF, VNDirect và bài báo nhắc mã), báo (ô chọn), nhóm ngành (ô gõ
 * có danh sách thả xuống, kèm số tin), chữ. Chia trang APP.pageSize tin, thanh số trang 1..n ở cuối danh sách. Bộ lọc và trang
 * nằm trên URL (?ma=, ?nguon=, ?nhom=, ?q=, ?trang=) để gửi link được.
 * Trang 1 tự làm mới theo chu kỳ giữ tin của server (APP.refreshInterval giây), chỉ khi tab đang hiện; trang sau không tự
 * làm mới vì tin mới đẩy bài xuống trang sau, đang đọc mà danh sách nhảy thì khó theo dõi. */

(function () {
  "use strict";

  const APP = window.APP || {};
  const PAGE = APP.pageSize || 10; // tin mỗi trang (server: news.PAGE_SIZE)
  const $ = (id) => document.getElementById(id);
  const panelEl = document.querySelector(".nw-panel");
  const listEl = $("nw-list");
  const statusEl = $("nw-status");
  const pagerEl = $("nw-pager");
  const sourceEl = $("nw-source");
  const qEl = $("nw-q");
  const symbolEl = $("nw-symbol");
  const filingEl = $("nw-filing"); // nhóm nguồn của VNDirect trong ô Nguồn: chỉ có tin khi lọc theo mã
  const filingSources = new Set([...filingEl.querySelectorAll("option")].map((o) => o.value));
  const combo = { box: $("nw-combo"), input: $("nw-group"), list: $("nw-group-list"), toggle: $("nw-group-toggle") };
  const refreshMs = Math.max(60, APP.refreshInterval || 180) * 1000;

  const url = new URLSearchParams(location.search);
  // Mã gõ tay: bỏ sàn ("HOSE:FPT"), in hoa. Server kiểm mã có thật không.
  const cleanSymbol = (v) => (v || "").trim().toUpperCase().split(":").pop().replace(/[^A-Z0-9]/g, "");
  const state = {
    symbol: cleanSymbol(url.get("ma")),
    source: url.get("nguon") || "",
    group: url.get("nhom") || "",
    q: url.get("q") || "",
    page: Math.max(1, parseInt(url.get("trang"), 10) || 1),
  };
  qEl.value = state.q;
  symbolEl.value = state.symbol;

  let groups = []; // [{name, count}] của lần tải gần nhất: nhóm có tin sau khi lọc báo và chữ
  let allCount = null; // số tin khi chưa lọc nhóm (dòng "Tất cả nhóm ngành")
  const pick = { items: [], at: -1, typed: false }; // danh sách nhóm đang mở: dòng đang hiện, dòng đang tô, đã gõ chưa
  let seq = 0;
  let timer = 0;
  let loadedAt = 0;

  function syncUrl() {
    const p = new URLSearchParams();
    if (state.symbol) p.set("ma", state.symbol);
    if (state.source) p.set("nguon", state.source);
    if (state.group) p.set("nhom", state.group);
    if (state.q) p.set("q", state.q);
    if (state.page > 1) p.set("trang", state.page);
    const qs = p.toString();
    history.replaceState(null, "", location.pathname + (qs ? "?" + qs : ""));
  }

  /* Ô lọc nào đang lọc thì viền màu nhấn, để thấy ngay danh sách đang bị lọc. */
  function paintFilters() {
    filingEl.disabled = !state.symbol;
    sourceEl.value = state.source;
    sourceEl.classList.toggle("on", !!state.source);
    symbolEl.classList.toggle("on", !!state.symbol);
    if (combo.list.hidden) combo.input.value = state.group;
    combo.box.classList.toggle("on", !!state.group);
  }

  // ----- ô Nhóm ngành: gõ tới đâu lọc tới đó, cùng kiểu ô chọn khách của trang Quản lý danh mục -----

  /* Chưa gõ: "Tất cả" rồi mọi nhóm có tin. Đã gõ: nhóm có tên chứa chữ gõ (không dấu cũng được), tên bắt đầu bằng chữ gõ lên đầu. */
  function groupOptions() {
    const list = groups.slice();
    if (state.group && !list.some((g) => g.name === state.group)) list.push({ name: state.group, count: 0 }); // hết tin vẫn bỏ chọn được
    const q = pick.typed ? NewsCore.fold(combo.input.value.trim()) : "";
    if (!q) return [{ name: "", count: allCount }, ...list];
    return list.map((g) => ({ g, at: NewsCore.fold(g.name).indexOf(q) })).filter((x) => x.at >= 0)
      .sort((a, b) => (a.at > 0) - (b.at > 0)).map((x) => x.g);
  }

  function renderGroupList() {
    pick.items = groupOptions();
    // Chưa gõ: tô nhóm đang chọn. Đã gõ: tô dòng đầu để Enter là chọn luôn.
    pick.at = pick.typed ? (pick.items.length ? 0 : -1) : pick.items.findIndex((g) => g.name === state.group);
    const rows = pick.items.map((g, i) =>
      `<button type="button" role="option" id="nw-g-${i}" class="nw-opt${g.name === state.group ? " current" : ""}" data-i="${i}" tabindex="-1">` +
      `<span>${esc(g.name || "Tất cả nhóm ngành")}</span>` +
      `${g.count == null ? "" : `<span class="nw-count">${g.count.toLocaleString("vi-VN")}</span>`}</button>`).join("");
    combo.list.innerHTML = rows || `<p class="nw-opt-empty">Không có nhóm “${esc(combo.input.value.trim())}” trong tin đang xem.</p>`;
    markGroup();
  }

  function markGroup() {
    combo.list.querySelectorAll(".nw-opt").forEach((b) => {
      const on = Number(b.dataset.i) === pick.at;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", String(on));
      if (on) b.scrollIntoView({ block: "nearest" });
    });
    if (pick.at >= 0) combo.input.setAttribute("aria-activedescendant", `nw-g-${pick.at}`);
    else combo.input.removeAttribute("aria-activedescendant");
  }

  function openGroups() {
    combo.list.hidden = false;
    combo.input.setAttribute("aria-expanded", "true");
    renderGroupList();
  }

  /* restore = trả ô về nhóm đang chọn (bấm ra ngoài, Esc, Tab). */
  function closeGroups(restore = true) {
    combo.list.hidden = true;
    combo.input.setAttribute("aria-expanded", "false");
    combo.input.removeAttribute("aria-activedescendant");
    pick.typed = false;
    if (restore) combo.input.value = state.group;
  }

  function chooseGroup(g) {
    if (!g) return;
    closeGroups(false);
    combo.input.value = g.name;
    if (g.name === state.group) return;
    state.group = g.name;
    paintFilters();
    reset();
  }

  function onGroupKey(e) {
    const n = pick.items.length;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (combo.list.hidden) return openGroups();
      if (!n) return;
      const down = e.key === "ArrowDown";
      pick.at = pick.at < 0 ? (down ? 0 : n - 1) : (pick.at + (down ? 1 : -1) + n) % n;
      markGroup();
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (combo.list.hidden) return openGroups();
      chooseGroup(pick.items[pick.at]);
    } else if (e.key === "Escape" && !combo.list.hidden) {
      e.preventDefault();
      closeGroups();
      combo.input.select();
    }
  }

  // ----- danh sách tin, thanh số trang -----

  function paintStatus(res, pages) {
    const at = new Date(res.fetched_at * 1000).toLocaleTimeString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit" });
    const bad = (res.sources || []).filter((s) => !s.ok);
    let text = `Cập nhật ${at} · ${res.total.toLocaleString("vi-VN")} tin`;
    if (state.symbol) text += ` về ${state.symbol}`;
    if (pages > 1) text += ` · trang ${state.page}/${pages}`;
    if (bad.length) text += ` · Chưa đọc được ${bad.map((s) => s.name + (s.stale ? " (đang hiện tin lần trước)" : "")).join(", ")}`;
    statusEl.textContent = text;
    statusEl.title = bad.flatMap((s) => s.errors.map((e) => `${s.name} ${e}`)).join("\n");
  }

  function paintList(items, tickers) {
    if (!items.length) {
      const why = state.q || state.group || state.source || state.symbol ? "Không có tin khớp bộ lọc." : "Chưa có tin.";
      listEl.innerHTML = `<li class="nw-empty muted">${why}</li>`;
      return;
    }
    const now = Date.now();
    listEl.innerHTML = items.map((it) => NewsCore.itemHtml(it, { tickers, now })).join("");
  }

  function paintPager(pages) {
    pagerEl.hidden = pages <= 1;
    if (pages <= 1) { pagerEl.innerHTML = ""; return; }
    const step = (p, label, aria, off) =>
      `<button type="button" class="nw-page" data-page="${p}" aria-label="${aria}"${off ? " disabled" : ""}>${label}</button>`;
    const nums = NewsCore.pageList(state.page, pages).map((p) => p == null
      ? '<span class="nw-gap" aria-hidden="true">…</span>'
      : `<button type="button" class="nw-page" data-page="${p}" aria-label="Trang ${p}"${p === state.page ? ' aria-current="page"' : ""}>${p}</button>`);
    pagerEl.innerHTML = step(state.page - 1, "‹", "Trang trước", state.page <= 1) + nums.join("") +
      step(state.page + 1, "›", "Trang sau", state.page >= pages);
  }

  async function load() {
    const mine = ++seq;
    clearTimeout(timer);
    if (listEl.children.length) listEl.setAttribute("aria-busy", "true"); // giữ trang cũ, làm mờ trong lúc chờ
    else listEl.innerHTML = `<li class="nw-empty muted">Đang tải…</li>`;
    try {
      const res = await api("news", {
        symbol: state.symbol, source: state.source, group: state.group, q: state.q, offset: (state.page - 1) * PAGE, limit: PAGE,
      });
      if (mine !== seq) return;
      const pages = Math.max(1, Math.ceil(res.total / PAGE));
      if (state.page > pages) {
        // Link cũ hoặc tin vừa ít đi (bài quá 7 ngày bị bỏ): về trang cuối còn tin thay vì để trang trống.
        state.page = pages;
        syncUrl();
        load();
        return;
      }
      showError("");
      groups = res.groups;
      allCount = res.all;
      loadedAt = Date.now();
      paintStatus(res, pages);
      paintList(res.items, res.tickers);
      paintPager(pages);
      if (!combo.list.hidden && !pick.typed) renderGroupList(); // đang mở danh sách nhóm thì cập nhật số tin
    } catch (e) {
      if (mine !== seq) return;
      if (e.status === 400 && state.symbol) {
        // Mã gõ sai hoặc không có trên sàn: báo ngay dưới hàng lọc, giữ chữ trong ô để sửa
        statusEl.textContent = e.message;
        listEl.innerHTML = `<li class="nw-empty muted">${esc(e.message)}</li>`;
        pagerEl.hidden = true;
        return;
      }
      if (e.status === 400 && (state.group || state.source)) {
        // Link cũ có nhóm hoặc báo không còn: bỏ lọc đó rồi tải lại thay vì để trang trống.
        state.group = "";
        state.source = "";
        state.page = 1;
        paintFilters();
        syncUrl();
        load();
        return;
      }
      showError(e.message);
      statusEl.textContent = "Không tải được tin";
      if (listEl.querySelector(".nw-empty")) listEl.innerHTML = "";
    } finally {
      if (mine === seq) {
        listEl.removeAttribute("aria-busy");
        if (state.page === 1 && !document.hidden) timer = setTimeout(load, refreshMs);
      }
    }
  }

  /* Đổi bộ lọc: về trang 1. */
  function reset() {
    state.page = 1;
    syncUrl();
    load();
  }

  symbolEl.addEventListener("input", debounce(() => {
    const symbol = cleanSymbol(symbolEl.value);
    if (symbol === state.symbol || (symbol && symbol.length < 3)) return; // gõ dở: chờ đủ 3 ký tự
    state.symbol = symbol;
    if (!symbol && filingSources.has(state.source)) state.source = ""; // nguồn VNDirect chỉ có tin khi lọc theo mã
    paintFilters();
    reset();
  }, 400));

  sourceEl.addEventListener("change", () => {
    state.source = sourceEl.value;
    paintFilters();
    reset();
  });

  combo.input.addEventListener("click", () => {
    if (!combo.list.hidden) return;
    openGroups();
    combo.input.select(); // gõ là thay luôn tên nhóm cũ
  });
  combo.input.addEventListener("input", () => {
    pick.typed = true;
    if (combo.list.hidden) openGroups();
    else renderGroupList();
  });
  combo.input.addEventListener("keydown", onGroupKey);
  // Giữ con trỏ trong ô khi bấm danh sách hoặc nút ▾, để focusout bên dưới không đóng danh sách trước khi kịp chọn.
  combo.list.addEventListener("mousedown", (e) => e.preventDefault());
  combo.toggle.addEventListener("mousedown", (e) => e.preventDefault());
  combo.toggle.addEventListener("click", () => {
    if (!combo.list.hidden) return closeGroups();
    combo.input.focus();
    openGroups();
  });
  combo.list.addEventListener("click", (e) => {
    const b = e.target.closest(".nw-opt");
    if (b) chooseGroup(pick.items[Number(b.dataset.i)]);
  });
  combo.box.addEventListener("focusout", (e) => {
    if (!combo.list.hidden && !combo.box.contains(e.relatedTarget)) closeGroups();
  });

  qEl.addEventListener("input", debounce(() => {
    const q = qEl.value.trim();
    if (q === state.q) return;
    state.q = q;
    reset();
  }, 300));

  pagerEl.addEventListener("click", (e) => {
    const b = e.target.closest("[data-page]");
    const p = b ? Number(b.dataset.page) : 0;
    if (!b || b.disabled || p === state.page) return;
    state.page = p;
    syncUrl();
    panelEl.scrollIntoView({ block: "start" }); // thanh số trang ở cuối danh sách: sang trang thì về đầu để đọc từ bài đầu
    load();
  });

  document.addEventListener("visibilitychange", () => {
    clearTimeout(timer);
    if (document.hidden || state.page !== 1) return;
    if (Date.now() - loadedAt >= refreshMs) load();
    else timer = setTimeout(load, refreshMs - (Date.now() - loadedAt));
  });

  paintFilters();
  load();
})();
