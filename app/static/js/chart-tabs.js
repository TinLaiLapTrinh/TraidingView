/* Các tab biểu đồ: dải trên cùng thẻ biểu đồ.
 *
 * Đồ thị là một bộ ghi nhớ: mã, khung thời gian, loại giá, chỉ báo, hình vẽ. Một tab trên dải gồm một hay nhiều đồ thị chia nhau
 * màn hình (chart-layout.js); dải chỉ ghi một dòng cho cả tab. Kéo một đồ thị ra dải thì nó thành tab riêng, thả một tab vào ô
 * thì đồ thị của nó nhúng vào tab đang mở. Chỉ đồ thị đang hiện trong ô mới có biểu đồ thật, nên mở nhiều tab không nặng thêm.
 *
 * Chỗ lưu (trong trình duyệt):
 *   - STORE: { version, active, list, closed }. list: mọi đồ thị { id, ticker, res, raw, in, name, split, blank }.
 *       in:    id đồ thị đứng đầu tab mà nó nhúng trong đó; không có = chính nó đứng đầu một tab. id của tab là id đồ thị đứng đầu.
 *       name, split: chỉ dùng ở đồ thị đứng đầu: tên người dùng đặt, cách chia màn hình (chart-layout.js, readLayout).
 *       blank: tab trống vừa thêm, chưa chọn mã: mở mã khác thì đổi luôn ở đây thay vì thêm tab.
 *     active: đồ thị đang chọn. closed: các tab, đồ thị vừa đóng, còn mở lại được (charts: các đồ thị nhúng, at: chỗ cũ trên dải).
 *   - Chỉ báo, hình vẽ: chart-indicators.js và chart-drawings.js tự lưu, mỗi đồ thị một bộ khóa riêng (tabKey). Đồ thị đầu tiên
 *     (MAIN) dùng đúng khóa của bản chưa có tab, nhờ vậy chỉ báo và hình vẽ có từ trước vẫn còn.
 * Cùng trang có thể mở ở hai cửa sổ: trước mỗi thay đổi phải đọc lại bản lưu, nếu không cửa sổ này xóa mất tab của cửa sổ kia.
 */

(function (root) {
  "use strict";

  const STORE = "stockboard.tabs.v1";
  const VERSION = 2; // bản 2: đồ thị nhúng trong tab; trước đó mỗi đồ thị một tab, mọi tab dùng chung một cách chia màn hình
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
    if (isText(t.in, /^[a-z0-9]+$/)) tab.in = t.in;
    if (isText(t.name, /\S/)) tab.name = t.name.trim().slice(0, NAME_MAX);
    if (t.split && t.split.slots && Array.isArray(t.split.slots[t.split.kind])) tab.split = t.split;
    if (t.blank === true) tab.blank = true;
    if (Number.isInteger(t.at) && t.at >= 0) tab.at = t.at;
    return tab;
  }

  /* Đọc bản lưu; đồ thị nào hỏng hoặc trùng id thì bỏ riêng đồ thị đó. */
  function readTabs(value) {
    const seen = new Set();
    const clean = (list) =>
      (Array.isArray(list) ? list : []).map(readTab).filter((t) => t && !seen.has(t.id) && seen.add(t.id));
    const { active, list, closed } = value && typeof value === "object" ? value : {};
    const out = { list: tidy(clean(list)), closed: [] };
    for (const raw of Array.isArray(closed) ? closed : []) {
      const [tab] = clean([raw]);
      if (!tab) continue;
      const charts = clean(raw.charts);
      out.closed.push(charts.length ? { ...tab, charts } : tab);
    }
    out.active = out.list.some((t) => t.id === active) ? active : out.list.length ? out.list[0].id : null;
    return out;
  }

  /* id của tab chứa đồ thị này, và các đồ thị trong một tab (đồ thị đứng đầu trước). */
  const headOf = (list, id) => { const t = list.find((x) => x.id === id); return (t && t.in) || id; };
  const chartsOf = (list, head) => list.filter((t) => t.id === head || t.in === head);

  /* Đồ thị nhúng đứng ngay sau đồ thị đầu tab; tab của nó không còn thì nó đứng riêng. Sửa thẳng vào các phần tử. */
  function tidy(list) {
    const isHead = (id) => list.some((t) => t.id === id && !t.in);
    const lost = list.filter((t) => t.in && !isHead(t.in));
    for (const t of lost) delete t.in;
    for (const t of list) if (t.in) delete t.split;
    return list.filter((t) => !t.in).flatMap((head) => [head, ...list.filter((t) => t.in === head.id)]);
  }

  /* Các đồ thị đang hiện của một tab, theo thứ tự ô: đầu tiên là khung chính, dùng làm mặt của tab trên dải. */
  function shownOf(list, head) {
    const charts = chartsOf(list, head);
    const { split } = charts.find((t) => t.id === head) || {};
    const shown = (split ? split.slots[split.kind] : []).map((id) => charts.find((t) => t.id === id)).filter(Boolean);
    return shown.length ? shown : charts.slice(0, 1);
  }
  const faceOf = (list, head) => shownOf(list, head)[0];

  /* Bấm vào một tab thì chọn đồ thị nào: ô chọn lần trước. */
  function entryOf(list, head) {
    const { split } = list.find((t) => t.id === head);
    const last = split && split.slots[split.kind][split.last];
    return chartsOf(list, head).find((t) => t.id === last) || faceOf(list, head);
  }

  /* Mở mã `ticker` thì vào đồ thị nào: đồ thị trang này đang xem trước khi tải lại (wanted), đồ thị đang chọn, rồi tab nào đang có
   * mã đó ở khung chính. null: chưa có. Khung phụ đang xem mã đó (VNINDEX đặt cạnh để so) không tính. */
  function chooseTab({ active, list }, ticker, wanted) {
    for (const id of [wanted, active]) if (list.some((t) => t.id === id && t.ticker === ticker)) return id;
    const heads = list.filter((t) => !t.in).map((t) => t.id);
    const here = headOf(list, active);
    const head = [here, ...heads].find((id) => id && faceOf(list, id).ticker === ticker);
    if (!head) return null;
    const entry = entryOf(list, head);
    return (entry.ticker === ticker ? entry : faceOf(list, head)).id;
  }

  /* Tab của mã mới sắp xếp theo tab nào: tab đang mở. Tab chỉ có một đồ thị (ô vừa tách ra, tab trống) không phải cách người dùng
   * chia màn hình, nên nhường cho tab nhiều đồ thị mở gần nhất, nếu có. */
  function patternOf(list, head) {
    const heads = list.filter((t) => !t.in).map((t) => t.id);
    return [head, ...heads.reverse()].find((id) => chartsOf(list, id).length > 1) || head;
  }

  /* Bản lưu trước VERSION 2: các tab đang hiện chung màn hình (split: cách chia lúc đó) gộp thành một tab, tab khác đứng riêng. */
  function gather({ active, list, closed }, split) {
    const slots = (split && split.slots && split.slots[split.kind]) || [];
    const ids = Array.isArray(slots) ? slots.filter((id) => list.some((t) => t.id === id)) : [];
    if (!ids.includes(active)) return { active, list, closed };
    const joined = list.map((t) => (t.id === ids[0] ? { ...t, split } : ids.includes(t.id) ? { ...t, in: ids[0] } : t));
    return { active, closed, list: tidy(joined) };
  }

  /* Đồ thị `id` rời tab của nó: đứng đầu thì nhường chỗ, kèm tên tab, cho đồ thị kế tiếp đang hiện. → id tab còn lại. */
  function leave(s, id) {
    const tab = s.list.find((t) => t.id === id);
    if (tab.in) {
      const head = tab.in;
      delete tab.in;
      return head;
    }
    const rest = chartsOf(s.list, id).filter((t) => t !== tab);
    const next = shownOf(s.list, id).find((t) => t !== tab) || rest[0];
    for (const t of rest) t.in = next.id;
    for (const t of s.closed) if (t.in === id) t.in = next.id;
    delete next.in;
    for (const key of ["split", "name"]) {
      if (tab[key]) next[key] = tab[key];
      else delete next[key];
      delete tab[key];
    }
    return next.id;
  }

  /* Đặt một tab (các đồ thị của nó) vào chỗ thứ `index` trên dải; không có index thì cuối dải. */
  function place(list, charts, index = Infinity) {
    const before = list.filter((t) => !t.in)[index];
    list.splice(before ? list.indexOf(before) : list.length, 0, ...charts);
  }

  const symbolOf = (t) => t.ticker.split(":").pop();

  /* Chữ trên dải, mỗi tab một dòng: mã và khung thời gian ở khung chính, rồi các khung phụ: "HPG D·W·M", "HPG D + VNINDEX".
   * Hai tab giống hệt nhau (thêm tab trống, sao chép) thì đánh số để phân biệt. */
  function titles(list, resLabel) {
    const seen = new Map();
    return list.filter((t) => !t.in).map((t) => {
      const shown = shownOf(list, t.id);
      const symbol = symbolOf(shown[0]);
      const same = shown.filter((x) => x.ticker === shown[0].ticker).map((x) => resLabel(x.res));
      const others = shown.filter((x) => x.ticker !== shown[0].ticker).map(symbolOf);
      const note = [same.join("·"), ...new Set(others)].join(" + ");
      if (t.name) return { name: t.name, note: `${symbol} ${note}` };
      const key = `${symbol} ${note}`;
      const n = (seen.get(key) || 0) + 1;
      seen.set(key, n);
      return { name: symbol, note: n > 1 ? `${note} (${n})` : note };
    });
  }

  /* ---------- Gắn vào trang ---------- */

  const icon = (paths) =>
    `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" ` +
    `stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
  const CLOSE = icon(`<path d="M6 6l12 12M18 6L6 18"/>`);

  const NO_ROOM = "Trình duyệt hết chỗ lưu: không thêm được. Hãy đóng bớt tab hoặc xóa bớt hình vẽ.";

  /**
   * create({ box, wrap, ticker, resLabel, stores, old, splits, onOpen, onRender })
   *   box:      dải tab;  wrap: khung các biểu đồ (đặt dòng báo "Đã đóng tab")
   *   ticker:   mã của trang đang mở
   *   resLabel: khung thời gian → chữ ngắn trên tab
   *   stores:   nơi lưu nội dung của đồ thị (chỉ báo, hình vẽ), mỗi nơi có:
   *             blank(id), copy(từ, sang), drop(id);
   *             beside(từ, sang): phần khung phụ lấy theo khung chính;
   *             carry(từ, sang, mã, giống): phần tab của mã mới lấy theo tab đang mở; giống: các đồ thị khác cùng khung thời gian
   *   old:      cách chia màn hình của bản lưu trước VERSION 2 (gather); null: chưa có
   *   splits:   { without(split, id), within(split, id) } – cách chia sau khi một đồ thị rời đi, quay lại (chart-layout.js)
   *   onOpen(chart, pairs): đồ thị đang chọn vừa đổi, hoặc tab của nó vừa thêm bớt đồ thị; pairs: [[id gốc, id bản mới]] khi vừa chép
   *   onRender(list):       chữ trên dải vừa đổi; list: [{ id, name, note }] theo thứ tự trên dải
   * Trả về { current, first, head, charts, strip, has, get, nameOf, select, go, copyInto, beside, embed, detach, closeChart, move,
   *          update, mark, say }.
   *   first: chưa có gì được lưu, trang tự chọn cách chia mặc định.
   */
  function create({ box, wrap, ticker, resLabel, stores, old, splits, onOpen, onRender }) {
    const card = box.closest(".hist-card");

    function load() {
      try { return JSON.parse(localStorage.getItem(STORE) || "null"); } catch (_) { return null; }
    }
    const read = () => readTabs(load());

    // Trình duyệt chặn lưu thì tab không nhớ được gì: giấu dải tab, biểu đồ vẫn chạy như khi chưa có tab.
    try { box.hidden = !root.localStorage; } catch (_) { box.hidden = true; }

    const saved = load();
    const isOld = !(saved && saved.version >= VERSION);
    let state = isOld ? gather(readTabs(saved), old) : readTabs(saved);
    const first = !box.hidden && (!state.list.length || (isOld && !old));
    if (!state.list.length) state = { ...state, active: MAIN, list: [{ id: MAIN, ticker, res: "D", raw: false }] };
    const firstId = chooseTab(state, ticker, history.state && history.state.tab) || state.active;
    let current = state.list.find((t) => t.id === firstId); // đồ thị đang chọn ở cửa sổ này, luôn là một phần tử của state.list
    let shown = []; // id các đồ thị đang hiện trong các ô, kể cả đồ thị đang chọn

    let stored = !isOld; // bản cũ vừa gộp xong còn nằm trong bộ nhớ, lần ghi đầu tiên mới xuống chỗ lưu

    const head = () => headOf(state.list, current.id);

    /* Bản lưu mới nhất, với tab đang mở theo đúng những gì cửa sổ này đang vẽ. */
    function fresh() {
      const next = stored ? read() : { ...state, list: state.list.map((t) => ({ ...t })) };
      for (const tab of next.list) {
        const here = state.list.find((t) => t.id === tab.id);
        if (!here) continue;
        if (tab.id === current.id || shown.includes(tab.id)) Object.assign(tab, { ticker: here.ticker, res: here.res, raw: here.raw });
        if (tab.id !== head()) continue;
        if (here.split) tab.split = here.split;
        if (!here.blank) delete tab.blank;
      }
      return { next, mine: next.list.find((t) => t.id === current.id) };
    }

    /* Mọi thay đổi đi qua đây. change(next) trả về false là thôi → null; lưu được → true, không lưu được → false. */
    function commit(change) {
      const { next, mine } = fresh();
      if (!mine) next.list.push({ ...current });
      next.active = current.id;
      if (change && change(next) === false) return null;
      next.list = tidy(next.list);
      state = next;
      current = next.list.find((t) => t.id === next.active);
      let ok = true;
      try {
        localStorage.setItem(STORE, JSON.stringify({ version: VERSION, ...next }));
        stored = true;
      } catch (_) {
        ok = false;
      }
      render();
      return ok;
    }

    /* Cửa sổ khác vừa thêm, đổi hay đóng tab. Tab đang mở ở đây bị đụng tới thì sắp lại. */
    function sync() {
      const { next, mine } = fresh();
      if (!next.list.length) return;
      const was = head();
      const kept = mine && shown.every((id) => next.list.some((t) => t.id === id) && headOf(next.list, id) === was);
      state = next;
      current = mine || next.list.find((t) => t.id === next.active);
      render();
      if (!kept) onOpen(current);
    }

    /* ---------- Dải tab ---------- */

    box.innerHTML =
      `<div class="ct-list"></div>` +
      `<button type="button" class="ct-btn" data-act="blank" title="Thêm tab trống: cùng mã, không chỉ báo, không hình vẽ" aria-label="Thêm tab trống">${icon(`<path d="M12 5v14M5 12h14"/>`)}</button>` +
      `<button type="button" class="ct-btn" data-act="copy" title="Sao chép tab đang mở, kèm mọi khung, chỉ báo và hình vẽ" aria-label="Sao chép tab đang mở">${icon(`<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/>`)}</button>`;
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

    const nameOf = (id) => { const t = state.list.find((x) => x.id === id); return t ? `${symbolOf(t)} ${resLabel(t.res)}` : ""; };

    function render() {
      const heads = state.list.filter((t) => !t.in);
      const texts = titles(state.list, resLabel);
      const here = head();
      for (const [id, node] of nodes) {
        if (heads.some((t) => t.id === id)) continue;
        node.remove();
        nodes.delete(id);
      }
      heads.forEach((tab, i) => {
        const node = nodes.get(tab.id) || makeNode(tab.id);
        if (strip.children[i] !== node) strip.insertBefore(node, strip.children[i] || null);
        const on = tab.id === here;
        const [open, close] = [node.querySelector(".ct-open"), node.querySelector(".ct-close")];
        node.classList.toggle("active", on);
        if (on) open.setAttribute("aria-current", "true");
        else open.removeAttribute("aria-current");
        open.querySelector("b").textContent = texts[i].name;
        open.querySelector("span").textContent = texts[i].note;
        open.title = `${chartsOf(state.list, tab.id).map((t) => nameOf(t.id)).join(", ")}. Kéo để đổi chỗ, hoặc thả vào ô để nhúng vào tab đang mở; bấm đúp để đổi tên; chuột phải để xem thêm`;
        close.hidden = heads.length < 2; // luôn còn ít nhất một tab
        close.setAttribute("aria-label", `Đóng tab ${texts[i].name} ${texts[i].note}`);
      });
      onRender(heads.map((tab, i) => ({ id: tab.id, ...texts[i] })));
      if (scrolledTo === here) return;
      scrolledTo = here;
      // Tự cuộn dải tab thay vì scrollIntoView(): hàm đó kéo theo cả trang xuống chỗ biểu đồ.
      const node = nodes.get(here);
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

    const newId = () => "t" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
    const drop = (ids) => { for (const id of ids) for (const store of stores) store.drop(id); };

    /* Ghi nội dung cho các đồ thị mới (work), rồi đưa chúng vào danh sách (change). Hết chỗ lưu thì trả lại như cũ → false. */
    function grow(ids, work, change) {
      const undo = { state, current };
      let ok = true;
      try {
        for (const store of stores) work(store);
      } catch (_) {
        ok = false;
      }
      if (ok && commit(change)) return true;
      try { drop(ids); } catch (_) { /* trình duyệt chặn hẳn chỗ lưu */ }
      ({ state, current } = undo);
      render();
      toast(NO_ROOM);
      return false;
    }

    /* Các đồ thị mới giống `charts`, đồ thị đầu đứng đầu tab mới, chia màn hình như `split`. → { copies, pairs: [[id gốc, id mới]] } */
    function clone(charts, split) {
      const ids = new Map(charts.map((t) => [t.id, newId()]));
      const copies = charts.map(({ id, ticker: t, res, raw }) => ({ id: ids.get(id), ticker: t, res, raw, in: ids.get(charts[0].id) }));
      delete copies[0].in;
      if (split) {
        const slots = Object.entries(split.slots).map(([kind, list]) => [kind, Array.isArray(list) ? list.map((id) => ids.get(id) || null) : []]);
        copies[0].split = { ...split, slots: Object.fromEntries(slots) };
      }
      return { copies, pairs: [...ids] };
    }

    /* Đưa một tab mới lên dải rồi mở nó; đồ thị được chọn là bản sao của `entry`. */
    function addTab({ copies, pairs }, index, entry, work) {
      const active = pairs.find(([from]) => from === entry)[1];
      const ok = grow(copies.map((t) => t.id), work, (s) => {
        place(s.list, copies, index);
        s.active = active;
      });
      if (ok) onOpen(current, pairs);
    }

    /* Mở một mã: về tab đang có mã đó, không thì mở lại tab đã đóng của mã đó (còn nguyên hình vẽ), không nữa thì thêm tab mới sắp xếp
     * như tab mẫu (patternOf). Tab đang xem dở không bị thay. Riêng tab trống vừa thêm thì nhận luôn mã này. */
    function go(next) {
      const found = chooseTab(state, next);
      if (found) return found === current.id ? onOpen(current) : select(found);
      const own = state.list.find((t) => t.id === head());
      if (own.blank) {
        const { ticker: from } = faceOf(state.list, own.id);
        commit((s) => {
          for (const t of chartsOf(s.list, own.id)) if (t.ticker === from) t.ticker = next;
          delete s.list.find((t) => t.id === own.id).blank;
        });
        return onOpen(current);
      }
      const at = state.closed.findIndex((t) => !t.in && faceOf([t, ...(t.charts || [])], t.id).ticker === next);
      if (at >= 0) return reopen(at, Infinity);
      const pattern = patternOf(state.list, own.id);
      const charts = shownOf(state.list, pattern);
      const made = clone(charts, state.list.find((t) => t.id === pattern).split);
      for (const t of made.copies) if (t.ticker === charts[0].ticker) t.ticker = next;
      addTab(made, Infinity, charts[0].id, (store) => charts.forEach((t, i) => {
        const alike = state.list.filter((x) => x.res === t.res && x.id !== t.id).map((x) => x.id);
        store.carry(t.id, made.copies[i].id, made.copies[i].ticker, alike);
      }));
    }

    /* Tab trống: cùng mã, cùng khung với đồ thị đang chọn, chỉ có nến. */
    function addBlank() {
      const { id: from, ticker: t, res, raw } = current;
      const tab = { id: newId(), ticker: t, res, raw, blank: true };
      addTab({ copies: [tab], pairs: [[from, tab.id]] }, Infinity, from, (store) => store.blank(tab.id));
    }

    /* Sao chép cả tab, đứng ngay sau tab gốc. */
    function copyTab(id) {
      const source = state.list.find((t) => t.id === id);
      const made = clone(chartsOf(state.list, id), source.split);
      if (source.name) made.copies[0].name = `${source.name} (bản sao)`.slice(0, NAME_MAX);
      const index = state.list.filter((t) => !t.in).indexOf(source) + 1;
      const entry = id === head() ? current.id : entryOf(state.list, id).id;
      addTab(made, index, entry, (store) => { for (const [from, to] of made.pairs) store.copy(from, to); });
    }

    /* Thêm một đồ thị vào tab đang mở: bản sao của đồ thị đang chọn (copy), hoặc chỉ có nến. */
    function copyInto(copy) {
      const { id: from, ticker: t, res, raw } = current;
      const tab = { id: newId(), ticker: t, res, raw, in: head() };
      const ok = grow([tab.id], (store) => (copy ? store.copy(from, tab.id) : store.blank(tab.id)), (s) => {
        s.list.push(tab);
        s.active = tab.id;
      });
      if (ok) onOpen(current, [[from, tab.id]]);
    }

    /* Thêm khung phụ vào tab đang mở: cùng mã, cùng chỉ báo với đồ thị đang chọn, mỗi khung thời gian trong `list` một đồ thị.
     * → id theo thứ tự của `list`; hết chỗ lưu thì null ở chỗ thiếu. */
    function beside(list) {
      return list.map((res) => {
        const tab = { id: newId(), ticker: current.ticker, res, raw: current.raw, in: head() };
        return grow([tab.id], (store) => store.beside(current.id, tab.id), (s) => { s.list.push(tab); }) ? tab.id : null;
      });
    }

    /* Nhúng cả tab `id` vào tab đang mở; đặt vào ô nào là việc của chart-layout.js. → id khung chính của nó. */
    function embed(id) {
      const into = head();
      const face = faceOf(state.list, id).id;
      commit((s) => {
        for (const t of chartsOf(s.list, id)) {
          t.in = into;
          delete t.split;
          delete t.blank;
        }
      });
      return face;
    }

    const cutOut = (s, id) => { // đồ thị `id` rời tab; các đồ thị còn lại dồn ô
      const { split } = s.list.find((t) => t.id === headOf(s.list, id));
      const left = leave(s, id);
      s.list.find((t) => t.id === left).split = splits.without(split, id);
      return left;
    };

    /* Tách một đồ thị nhúng thành tab riêng ở chỗ thứ `index` trên dải (bỏ trống: ngay sau tab cũ), rồi mở nó. */
    function detach(id, index) {
      const done = commit((s) => {
        const from = headOf(s.list, id);
        if (chartsOf(s.list, from).length < 2) return false;
        const at = index ?? s.list.filter((t) => !t.in).findIndex((t) => t.id === from) + 1;
        const tab = s.list.find((t) => t.id === id);
        cutOut(s, id);
        const before = s.list.filter((t) => !t.in && t !== tab)[at];
        s.list = s.list.filter((t) => t !== tab);
        s.list.splice(before ? s.list.indexOf(before) : s.list.length, 0, tab);
        s.active = id;
      });
      if (done !== null) onOpen(current);
    }

    function stash(s, tab) {
      s.closed.unshift(tab);
      return s.closed.splice(CLOSED_MAX).flatMap((t) => [t.id, ...(t.charts || []).map((x) => x.id)]);
    }

    /* Đóng cả tab. */
    function close(id) {
      const heads = state.list.filter((t) => !t.in);
      const at = heads.findIndex((t) => t.id === id);
      if (at < 0 || heads.length < 2) return;
      const opened = current.id;
      const beside = (heads[at + 1] || heads[at - 1]).id;
      const { name, note } = titles(state.list, resLabel)[at];
      let dropped = [];
      const done = commit((s) => {
        const [tab, ...charts] = chartsOf(s.list, id);
        const rest = s.list.filter((t) => t !== tab && !charts.includes(t));
        if (!tab || !rest.length) return false;
        s.list = rest;
        dropped = stash(s, { ...tab, at, ...(charts.length && { charts }) });
        if (!rest.some((t) => t.id === opened)) s.active = entryOf(rest, rest.some((t) => t.id === beside && !t.in) ? beside : rest[0].id).id;
      });
      if (done === null) return;
      drop(dropped);
      if (current.id !== opened) onOpen(current);
      toast(`Đã đóng tab ${name} ${note}.`, true);
    }

    /* Đóng một đồ thị trong tab, các đồ thị còn lại dồn ô. */
    function closeChart(id) {
      const name = nameOf(id);
      let dropped = [];
      const done = commit((s) => {
        if (chartsOf(s.list, headOf(s.list, id)).length < 2) return false;
        const tab = s.list.find((t) => t.id === id);
        const left = cutOut(s, id);
        s.list = s.list.filter((t) => t !== tab);
        dropped = stash(s, { ...tab, in: left });
        if (s.active === id) s.active = entryOf(s.list, left).id;
      });
      if (done === null) return;
      drop(dropped);
      onOpen(current);
      toast(`Đã đóng ô ${name}.`, true);
    }

    /* Mở lại thứ đóng gần thứ `k`. Đồ thị đóng từ trong một tab thì về tab đó nếu tab còn mở. index: chỗ trên dải, bỏ trống là chỗ cũ. */
    function reopen(k = 0, index) {
      const done = commit((s) => {
        const [found] = s.closed.splice(k, 1);
        if (!found) return false;
        const { at = Infinity, charts = [], ...tab } = found;
        const home = s.list.find((t) => t.id === tab.in && !t.in);
        if (home) {
          home.split = splits.within(home.split, tab.id);
          s.list.push(tab);
          s.active = tab.id;
        } else {
          delete tab.in;
          place(s.list, [tab, ...charts], index ?? at);
          s.active = entryOf([tab, ...charts], tab.id).id;
        }
      });
      toastBox.hidden = true;
      if (done !== null) onOpen(current);
    }

    /* index: chỗ mới của tab trên dải, đếm khi tab còn nằm ở chỗ cũ. */
    function move(id, index) {
      commit((s) => {
        const charts = chartsOf(s.list, id);
        const before = s.list.filter((t) => !t.in)[index];
        if (!charts.length || (before && before.id === id)) return false;
        s.list = s.list.filter((t) => !charts.includes(t));
        s.list.splice(before ? s.list.indexOf(before) : s.list.length, 0, ...charts);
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
      blank: () => addBlank(),
      copy: (id) => copyTab(id || head()),
      close: (id) => close(id),
      rename: (id) => rename(id),
      reopen: () => reopen(),
    };

    /* ---------- Chuột, bàn phím ---------- */

    function openMenu(id) {
      const item = (act, text, off) => `<button type="button" role="menuitem" data-act="${act}"${off ? " disabled" : ""}>${text}</button>`;
      menu.innerHTML =
        item("copy", "Sao chép tab") + item("rename", "Đổi tên") + item("close", "Đóng tab", state.list.every((t) => headOf(state.list, t.id) === id)) +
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
      else if (idOf(button) !== head()) select(entryOf(state.list, idOf(button)).id);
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
      get head() { return head(); },
      get charts() { return chartsOf(state.list, head()).map((t) => t.id); },
      first,
      strip,
      has: (id) => state.list.some((t) => t.id === id),
      get: (id) => state.list.find((t) => t.id === id),
      nameOf,
      select,
      go,
      copyInto,
      beside,
      embed,
      detach,
      closeChart,
      move,
      /* Một đồ thị đang hiện vừa đổi mã, khung thời gian, loại giá; hoặc tab đang mở vừa đổi cách chia màn hình (split). */
      update(id, patch) {
        const tab = state.list.find((t) => t.id === id);
        if (!tab || Object.keys(patch).every((k) => tab[k] === patch[k])) return;
        Object.assign(tab, patch);
        commit();
      },
      /* Nút gạt "Liên kết mã" đang bật: mọi đồ thị của mọi tab sang mã `next`, mỗi đồ thị giữ khung, chỉ báo, hình vẽ của nó.
       * Tab trống nhận mã luôn nên thôi là tab trống. Ô đang hiện đổi theo khi chart-layout xếp lại (arrange). */
      retick(next) {
        if (state.list.every((t) => t.ticker === next)) return;
        commit((s) => {
          for (const t of s.list) {
            t.ticker = next;
            delete t.blank;
          }
        });
      },
      /* Những đồ thị đang hiện trong các ô. */
      mark(ids) { shown = [...ids]; },
      say: (message) => toast(message),
    };
  }

  root.ChartTabs = { create, MAIN, tabKey, readTabs, chooseTab, patternOf, gather, leave, titles };
  if (typeof module !== "undefined" && module.exports) module.exports = root.ChartTabs;
})(globalThis);
