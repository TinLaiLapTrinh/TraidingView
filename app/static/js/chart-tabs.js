/* Các tab biểu đồ: dải trên cùng thẻ biểu đồ, mỗi đồ thị đang mở là một tab.
 *
 * Tab là một bộ ghi nhớ: mã, khung thời gian, loại giá, chỉ báo, hình vẽ. Chỉ những tab đang hiện trong một ô (chart-layout.js)
 * mới có biểu đồ thật; bấm sang tab khác là thay cả bộ đó vào ô, nên mở nhiều tab không nặng thêm.
 *
 * Chỗ lưu (trong trình duyệt):
 *   - STORE: { active, list, closed }, mỗi tab { id, ticker, res, raw, name }. closed: các tab vừa đóng, còn mở lại được.
 *   - Chỉ báo, hình vẽ: chart-indicators.js và chart-drawings.js tự lưu, mỗi tab một bộ khóa riêng (tabKey). Tab đầu tiên
 *     (MAIN) dùng đúng khóa của bản chưa có tab, nhờ vậy chỉ báo và hình vẽ có từ trước vẫn còn.
 * Cùng trang có thể mở ở hai cửa sổ: trước mỗi thay đổi phải đọc lại bản lưu, nếu không cửa sổ này xóa mất tab của cửa sổ kia.
 */

(function (root) {
  "use strict";

  const STORE = "stockboard.tabs.v1";
  const MAIN = "main";
  const CLOSED_MAX = 20; // đóng nhiều hơn thế thì tab đóng lâu nhất mới bị xóa hẳn, kèm hình vẽ của nó
  const NAME_MAX = 40;
  const TICKER = /^[A-Z0-9_.!-]+:[A-Z0-9_.!-]+$/;

  const tabKey = (base, tab) => (tab === MAIN ? base : `${base}@${tab}`);

  /* ---------- Phần tính, không đụng trang ---------- */

  const isText = (v, pattern) => typeof v === "string" && pattern.test(v);

  function readTab(t) {
    if (!t || !isText(t.id, /^[a-z0-9]+$/) || !isText(t.ticker, TICKER)) return null;
    const tab = { id: t.id, ticker: t.ticker, res: isText(t.res, /^\w+$/) ? t.res : "D", raw: t.raw === true };
    if (isText(t.name, /\S/)) tab.name = t.name.trim().slice(0, NAME_MAX);
    if (Number.isInteger(t.at) && t.at >= 0) tab.at = t.at; // chỗ cũ của tab đã đóng
    return tab;
  }

  /* Đọc bản lưu; tab nào hỏng hoặc trùng id thì bỏ riêng tab đó. */
  function readTabs(value) {
    const seen = new Set();
    const clean = (list) =>
      (Array.isArray(list) ? list : []).map(readTab).filter((t) => t && !seen.has(t.id) && seen.add(t.id));
    const { active, list, closed } = value && typeof value === "object" ? value : {};
    const out = { list: clean(list), closed: clean(closed) };
    out.active = out.list.some((t) => t.id === active) ? active : out.list.length ? out.list[0].id : null;
    return out;
  }

  /* Mở trang của `ticker` thì vào tab nào: tab trang này đang xem trước khi tải lại (wanted); rồi tab đang có mã đó,
   * ưu tiên tab dùng gần nhất; không tab nào có thì tab dùng gần nhất đổi sang mã đó. */
  function chooseTab({ active, list }, ticker, wanted) {
    if (list.some((t) => t.id === wanted)) return wanted;
    const same = list.filter((t) => t.ticker === ticker);
    return !same.length || same.some((t) => t.id === active) ? active : same[0].id;
  }

  /* Chữ trên từng tab. Hai tab cùng mã cùng khung (thêm tab trống, sao chép) thì đánh số để phân biệt. */
  function titles(list, resLabel) {
    const seen = new Map();
    return list.map((t) => {
      const symbol = t.ticker.split(":").pop();
      const res = resLabel(t.res);
      if (t.name) return { name: t.name, note: `${symbol} ${res}` };
      const key = `${symbol} ${res}`;
      const n = (seen.get(key) || 0) + 1;
      seen.set(key, n);
      return { name: symbol, note: n > 1 ? `${res} (${n})` : res };
    });
  }

  /* ---------- Gắn vào trang ---------- */

  const icon = (paths) =>
    `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" ` +
    `stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
  const CLOSE = icon(`<path d="M6 6l12 12M18 6L6 18"/>`);

  /**
   * create({ box, wrap, ticker, resLabel, stores, onOpen, onGone, onRender })
   *   box:      dải tab;  wrap: khung các biểu đồ (đặt dòng báo "Đã đóng tab")
   *   ticker:   mã của trang đang mở
   *   resLabel: khung thời gian → chữ ngắn trên tab
   *   stores:   [{ blank(tab), copy(từ, sang), drop(tab) }] – nơi lưu nội dung của tab (chỉ báo, hình vẽ)
   *   onOpen(tab, from): tab thành tab đang mở, đưa nó vào một ô; from: id tab gốc khi vừa thêm hoặc sao chép
   *   onGone(ids):       các tab vừa đóng, bỏ khỏi các ô; gọi trước onOpen
   *   onRender(list):    chữ trên tab vừa đổi; list: [{ id, name, note }] theo thứ tự trên dải
   * Trả về { current, ids, strip, has(id), get(id), select(id, patch), add(copy), move(id, index), update(id, patch), mark(ids) }.
   */
  function create({ box, wrap, ticker, resLabel, stores, onOpen, onGone, onRender }) {
    const card = box.closest(".hist-card");

    function read() {
      try { return readTabs(JSON.parse(localStorage.getItem(STORE) || "null")); } catch (_) { return readTabs(null); }
    }

    let state = read();
    if (!state.list.length) state.list.push({ id: MAIN, ticker, res: "D", raw: false });
    const firstId = chooseTab({ ...state, active: state.active || MAIN }, ticker, history.state && history.state.tab);
    let current = state.list.find((t) => t.id === firstId); // tab đang mở ở cửa sổ này, luôn là một phần tử của state.list
    current.ticker = ticker;
    let shown = []; // id các tab đang hiện trong các ô, kể cả tab đang mở

    /* Bản lưu mới nhất, với các tab đang hiện theo đúng những gì cửa sổ này đang vẽ. */
    function fresh() {
      const next = read();
      for (const tab of next.list) {
        const here = (tab.id === current.id || shown.includes(tab.id)) && state.list.find((t) => t.id === tab.id);
        if (here) Object.assign(tab, { ticker: here.ticker, res: here.res, raw: here.raw });
      }
      return { next, mine: next.list.find((t) => t.id === current.id) };
    }

    /* Mọi thay đổi đi qua đây. change(next) trả về false là thôi → null; lưu được → true, không lưu được → false. */
    function commit(change) {
      const { next, mine } = fresh();
      if (!mine) next.list.push({ ...current });
      next.active = current.id;
      if (change && change(next) === false) return null;
      state = next;
      current = next.list.find((t) => t.id === next.active);
      let ok = true;
      try { localStorage.setItem(STORE, JSON.stringify(next)); } catch (_) { ok = false; }
      render();
      return ok;
    }

    /* Cửa sổ khác vừa thêm, đổi hay đóng tab. Đóng đúng tab đang xem ở đây thì sang tab khác. */
    function sync() {
      const { next, mine } = fresh();
      if (!next.list.length) return;
      const gone = shown.filter((id) => !next.list.some((t) => t.id === id));
      state = next;
      current = mine || next.list.find((t) => t.id === next.active);
      render();
      if (gone.length) onGone(gone);
      if (!mine) onOpen(current);
    }

    /* ---------- Dải tab ---------- */

    box.innerHTML =
      `<div class="ct-list"></div>` +
      `<button type="button" class="ct-btn" data-act="blank" title="Thêm tab trống: cùng mã, không chỉ báo, không hình vẽ" aria-label="Thêm tab trống">${icon(`<path d="M12 5v14M5 12h14"/>`)}</button>` +
      `<button type="button" class="ct-btn" data-act="copy" title="Sao chép tab đang mở, kèm chỉ báo và hình vẽ" aria-label="Sao chép tab đang mở">${icon(`<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/>`)}</button>`;
    const strip = box.querySelector(".ct-list");
    const menu = document.createElement("div");
    menu.className = "draw-menu ct-menu";
    menu.setAttribute("role", "menu");
    menu.hidden = true;
    card.appendChild(menu);
    const toastBox = document.createElement("div");
    toastBox.className = "draw-toast ct-toast";
    toastBox.setAttribute("role", "status");
    toastBox.hidden = true;
    wrap.appendChild(toastBox);
    // Trình duyệt chặn lưu thì tab không nhớ được gì: giấu dải tab, biểu đồ vẫn chạy như khi chưa có tab.
    try { box.hidden = !root.localStorage; } catch (_) { box.hidden = true; }

    const nodes = new Map(); // id → phần tử; giữ phần tử cũ khi vẽ lại để bấm đúp và tiêu điểm bàn phím không bị đứt
    let scrolledTo = null;

    function makeNode(id) {
      const node = document.createElement("div");
      node.className = "ct-tab";
      node.dataset.id = id;
      node.innerHTML =
        `<button type="button" class="ct-open"><b></b> <span class="muted"></span></button>` +
        `<button type="button" class="ct-close" data-act="close" title="Đóng tab">${CLOSE}</button>`;
      nodes.set(id, node);
      return node;
    }

    function render() {
      const texts = titles(state.list, resLabel);
      for (const [id, node] of nodes) {
        if (state.list.some((t) => t.id === id)) continue;
        node.remove();
        nodes.delete(id);
      }
      state.list.forEach((tab, i) => {
        const node = nodes.get(tab.id) || makeNode(tab.id);
        if (strip.children[i] !== node) strip.insertBefore(node, strip.children[i] || null);
        const on = tab.id === current.id;
        const [open, close] = [node.querySelector(".ct-open"), node.querySelector(".ct-close")];
        node.classList.toggle("active", on);
        node.classList.toggle("shown", shown.length > 1 && shown.includes(tab.id));
        if (on) open.setAttribute("aria-current", "true");
        else open.removeAttribute("aria-current");
        open.querySelector("b").textContent = texts[i].name;
        open.querySelector("span").textContent = texts[i].note;
        open.title = `${tab.ticker} · khung ${resLabel(tab.res)}. Kéo để đổi chỗ hoặc thả vào ô; bấm đúp để đổi tên; chuột phải để xem thêm`;
        close.hidden = state.list.length < 2; // luôn còn ít nhất một tab
        close.setAttribute("aria-label", `Đóng tab ${texts[i].name} ${texts[i].note}`);
      });
      onRender(state.list.map((tab, i) => ({ id: tab.id, ...texts[i] })));
      if (scrolledTo === current.id) return;
      scrolledTo = current.id;
      // Tự cuộn dải tab thay vì scrollIntoView(): hàm đó kéo theo cả trang xuống chỗ biểu đồ.
      const node = nodes.get(scrolledTo);
      const right = node.offsetLeft + node.offsetWidth;
      if (node.offsetLeft < strip.scrollLeft) strip.scrollLeft = node.offsetLeft;
      else if (right > strip.scrollLeft + strip.clientWidth) strip.scrollLeft = right - strip.clientWidth;
    }

    let toastTimer = 0;
    function toast(message, undoable) {
      toastBox.innerHTML = `<span>${esc(message)}</span>` + (undoable ? `<button type="button">Mở lại</button>` : "");
      toastBox.hidden = false;
      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => { toastBox.hidden = true; }, 6000);
    }

    /* ---------- Việc làm được với tab ---------- */

    function select(id, patch) {
      if (id === current.id) return;
      const done = commit((s) => {
        const tab = s.list.find((t) => t.id === id);
        if (!tab) return false;
        Object.assign(tab, patch);
        s.active = id;
      });
      if (done !== null) onOpen(current);
    }

    /* Tab mới mở ra đúng đồ thị của tab `from` (mã, khung, loại giá). copy: kèm chỉ báo và hình vẽ; không thì để trống. */
    function add(from, copy) {
      const source = state.list.find((t) => t.id === from);
      if (!source) return;
      const { ticker: t, res, raw, name } = source;
      const tab = { id: "t" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), ticker: t, res, raw };
      if (copy && name) tab.name = `${name} (bản sao)`.slice(0, NAME_MAX);
      const before = { state, current };
      let ok = true;
      try {
        for (const store of stores) copy ? store.copy(from, tab.id) : store.blank(tab.id);
      } catch (_) {
        ok = false; // hết chỗ lưu
      }
      ok = ok && commit((s) => {
        const at = s.list.findIndex((x) => x.id === from);
        s.list.splice(copy && at >= 0 ? at + 1 : s.list.length, 0, tab);
        s.active = tab.id;
      });
      if (ok) return onOpen(current, from);
      for (const store of stores) store.drop(tab.id);
      ({ state, current } = before);
      render();
      toast("Trình duyệt hết chỗ lưu: không thêm được tab. Hãy đóng bớt tab hoặc xóa bớt hình vẽ.");
    }

    function close(id) {
      const at = state.list.findIndex((t) => t.id === id);
      if (at < 0 || state.list.length < 2) return;
      const opened = current.id;
      const beside = (state.list[at + 1] || state.list[at - 1]).id;
      const { name, note } = titles(state.list, resLabel)[at];
      let dropped = [];
      const done = commit((s) => {
        const k = s.list.findIndex((t) => t.id === id);
        if (k < 0 || s.list.length < 2) return false;
        const [tab] = s.list.splice(k, 1);
        s.closed.unshift({ ...tab, at: k });
        dropped = s.closed.splice(CLOSED_MAX);
        if (id === opened) s.active = s.list.some((t) => t.id === beside) ? beside : s.list[0].id;
      });
      if (done === null) return;
      for (const tab of dropped) for (const store of stores) store.drop(tab.id);
      if (shown.includes(id)) onGone([id]);
      if (current.id !== opened) onOpen(current);
      toast(`Đã đóng tab ${name} ${note}.`, true);
    }

    function reopen() {
      const done = commit((s) => {
        const tab = s.closed.shift();
        if (!tab) return false;
        const { at = s.list.length, ...rest } = tab;
        s.list.splice(Math.min(at, s.list.length), 0, rest);
        s.active = rest.id;
      });
      toastBox.hidden = true;
      if (done !== null) onOpen(current);
    }

    /* index: chỗ mới trên dải tab, đếm khi tab còn nằm ở chỗ cũ. */
    function move(id, index) {
      commit((s) => {
        const at = s.list.findIndex((t) => t.id === id);
        if (at < 0) return false;
        const [tab] = s.list.splice(at, 1);
        s.list.splice(index > at ? index - 1 : index, 0, tab);
      });
    }

    function rename(id) {
      const node = nodes.get(id);
      if (!node || node.querySelector("input")) return;
      const open = node.querySelector(".ct-open");
      const input = document.createElement("input");
      input.className = "ct-name";
      input.maxLength = NAME_MAX;
      input.placeholder = "Tên tab";
      input.setAttribute("aria-label", "Tên tab, để trống thì dùng mã");
      input.value = state.list.find((t) => t.id === id).name || "";
      open.hidden = true;
      open.after(input);
      input.focus();
      input.select();
      let done = false;
      const finish = (keep) => {
        if (done) return; // gỡ ô nhập cũng làm nó mất tiêu điểm
        done = true;
        const name = input.value.trim();
        open.hidden = false;
        input.remove();
        if (!keep) return;
        commit((s) => {
          const tab = s.list.find((t) => t.id === id);
          if (!tab) return false;
          if (name) tab.name = name;
          else delete tab.name;
        });
      };
      input.addEventListener("blur", () => finish(true));
      input.addEventListener("keydown", (e) => {
        if (e.isComposing || (e.key !== "Enter" && e.key !== "Escape")) return;
        e.preventDefault();
        e.stopPropagation(); // Esc này chỉ thôi đổi tên, chưa thu nhỏ biểu đồ toàn màn hình
        finish(e.key === "Enter");
        open.focus();
      });
    }

    const acts = {
      blank: () => add(current.id, false),
      copy: (id) => add(id || current.id, true),
      close: (id) => close(id),
      rename: (id) => rename(id),
      reopen: () => reopen(),
    };

    /* ---------- Chuột, bàn phím ---------- */

    function openMenu(id) {
      const item = (act, text, off) => `<button type="button" role="menuitem" data-act="${act}"${off ? " disabled" : ""}>${text}</button>`;
      menu.innerHTML =
        item("copy", "Sao chép tab") + item("rename", "Đổi tên") + item("close", "Đóng tab", state.list.length < 2) +
        `<hr>` + item("reopen", "Mở lại tab vừa đóng", !state.closed.length);
      menu.dataset.id = id;
      menu.hidden = false;
      const [a, b] = [nodes.get(id).getBoundingClientRect(), card.getBoundingClientRect()];
      menu.style.left = `${Math.max(4, Math.min(a.left - b.left, b.width - menu.offsetWidth - 8))}px`;
      menu.style.top = `${a.bottom - b.top + 2}px`;
      menu.querySelector("button").focus();
    }

    const idOf = (target) => { const node = target.closest(".ct-tab"); return node && node.dataset.id; };

    box.addEventListener("click", (e) => {
      const button = e.target.closest("button");
      if (!button) return;
      menu.hidden = true;
      if (button.dataset.act) acts[button.dataset.act](idOf(button));
      else select(idOf(button));
    });
    box.addEventListener("dblclick", (e) => { if (e.target.closest(".ct-open")) rename(idOf(e.target)); });
    box.addEventListener("contextmenu", (e) => {
      const id = idOf(e.target);
      if (!id || e.target.closest("input")) return;
      e.preventDefault();
      openMenu(id);
    });
    strip.addEventListener("wheel", (e) => { // nhiều tab quá bề ngang: lăn chuột để xem tiếp
      if (strip.scrollWidth <= strip.clientWidth || !e.deltaY) return;
      e.preventDefault();
      strip.scrollLeft += e.deltaY;
    }, { passive: false });

    menu.addEventListener("click", (e) => {
      const button = e.target.closest("button");
      if (!button) return;
      menu.hidden = true;
      acts[button.dataset.act](menu.dataset.id);
    });
    menu.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      e.stopPropagation();
      menu.hidden = true;
      const node = nodes.get(menu.dataset.id);
      if (node) node.querySelector(".ct-open").focus();
    });
    document.addEventListener("pointerdown", (e) => { if (!menu.contains(e.target)) menu.hidden = true; });
    toastBox.addEventListener("click", (e) => { if (e.target.closest("button")) reopen(); });

    addEventListener("storage", (e) => { if (e.key === STORE || e.key === null) sync(); });
    addEventListener("pageshow", (e) => { if (e.persisted) sync(); }); // nút Lùi trả lại trang cũ nguyên trạng

    commit();

    return {
      get current() { return current; },
      get ids() { return state.list.map((t) => t.id); },
      strip,
      has: (id) => state.list.some((t) => t.id === id),
      get: (id) => state.list.find((t) => t.id === id),
      select,
      add: (copy) => add(current.id, copy),
      move,
      /* Một tab đang hiện vừa đổi mã, khung thời gian hay loại giá. */
      update(id, patch) {
        const tab = state.list.find((t) => t.id === id);
        if (!tab || Object.keys(patch).every((k) => tab[k] === patch[k])) return;
        Object.assign(tab, patch);
        commit();
      },
      /* Những tab đang hiện trong các ô: đánh dấu trên dải tab. */
      mark(ids) {
        shown = [...ids];
        render();
      },
    };
  }

  root.ChartTabs = { create, MAIN, tabKey, readTabs, chooseTab, titles };
  if (typeof module !== "undefined" && module.exports) module.exports = root.ChartTabs;
})(globalThis);
