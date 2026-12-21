/* Chia màn hình của một tab thành nhiều ô, mỗi ô hiện một đồ thị (như Snap Layouts của Windows).
 *
 * File này lo: các kiểu chia (KINDS), ô nào nằm đâu, đồ thị nào ở ô nào, vạch ngăn kéo được, bảng chọn kiểu, kéo thả.
 * Biểu đồ trong ô là việc của chart-cell.js; history-chart.js nối hai bên lại.
 *
 * Ô được đặt bằng tọa độ phần trăm, không lồng vào cột: đổi kiểu chia hay đổi chỗ hai ô thì phần tử chứa biểu đồ đứng yên
 * trong cây DOM, không phải dựng lại.
 * Mỗi tab một cách chia (split), chart-tabs.js lưu cùng tab: { kind, last, linked, slots: { kiểu: [id đồ thị | null] },
 * sizes: { kiểu: { cols, rows } } }. last: ô chọn gần nhất. Mỗi kiểu nhớ riêng đồ thị và cỡ ô, nên đổi về một ô rồi quay lại vẫn
 * như cũ. linked: tìm mã thì mở cả bộ ô của mã đó; tách ra thì chỉ ô đang chọn đổi mã.
 * Đồ thị của tab mà không ô nào hiện thì vẫn còn trong tab: bảng kiểu chia liệt kê để chọn lại.
 * Trang backtest (ichimoku_forecast/mo_phong_backtest.py) mượn KINDS, phần tính và CSS của bảng chọn, vạch ngăn; không dùng create().
 */

(function (root) {
  "use strict";

  const OLD_STORE = "stockboard.layout.v1"; // bản cũ: một cách chia chung cho mọi tab. Chỉ còn đọc để chuyển sang từng tab (readOld)
  const START = "side"; // lần đầu mở: một khung chính và hai khung phụ
  const FITS = ["one", "one", "wide", "side", "four"]; // số đồ thị → kiểu chia vừa đủ ô
  const MIN_W = 180; // px: ô hẹp hơn thì trục giá chiếm gần hết
  const MIN_H = 120;
  const MOVED = 6; // px: nhích quá chừng này mới là kéo, dưới nữa là bấm

  /* cols: tỉ lệ bề rộng các cột; rows: số ô xếp chồng trong từng cột. */
  const KINDS = {
    one: { name: "Một ô", cols: [1], rows: [1] },
    wide: { name: "2 cột, trái rộng", cols: [2, 1], rows: [1, 1] },
    three: { name: "3 cột đều nhau", cols: [1, 1, 1], rows: [1, 1, 1] },
    side: { name: "1 ô lớn, 2 ô xếp chồng", cols: [2, 1], rows: [1, 2] },
    four: { name: "4 ô", cols: [1, 1], rows: [2, 2] },
    center: { name: "3 cột, giữa rộng", cols: [1, 2, 1], rows: [1, 1, 1] },
  };

  /* ---------- Phần tính, không đụng trang ---------- */

  const share = (list) => { const sum = list.reduce((a, b) => a + b, 0); return list.map((v) => v / sum); };

  /* Các ô của một kiểu theo thứ tự đọc: hết hàng trên mới xuống hàng dưới. */
  function slotsOf(kind) {
    const { rows } = KINDS[kind];
    return rows.flatMap((n, col) => Array.from({ length: n }, (_, row) => ({ col, row }))).sort((a, b) => a.row - b.row || a.col - b.col);
  }

  const defaultSizes = (kind) => ({
    cols: share(KINDS[kind].cols),
    rows: KINDS[kind].rows.map((n) => share(Array(n).fill(1))),
  });

  function readSizes(kind, value) {
    const base = defaultSizes(kind);
    const fits = (list, like) => Array.isArray(list) && list.length === like.length && list.every((v) => Number.isFinite(v) && v > 0.01);
    if (!value || !fits(value.cols, base.cols) || !Array.isArray(value.rows)) return base;
    return { cols: share(value.cols), rows: base.rows.map((like, c) => (fits(value.rows[c], like) ? share(value.rows[c]) : like)) };
  }

  /* Cách chia chung của bản cũ; null nếu chưa có, hoặc còn để một ô từ trước khi có bố cục START: trang chia theo START. */
  function readOld(value) {
    if (!value || typeof value !== "object" || !Object.hasOwn(KINDS, value.kind)) return null;
    return !(value.version >= 2) && value.kind === "one" ? null : readLayout(value);
  }

  function readLayout(value) {
    const v = value && typeof value === "object" ? value : {};
    const out = { kind: typeof v.kind === "string" && Object.hasOwn(KINDS, v.kind) ? v.kind : "one", last: Number.isInteger(v.last) ? v.last : 0, linked: v.linked !== false, slots: {}, sizes: {} };
    for (const kind of Object.keys(KINDS)) {
      const saved = v.slots && v.slots[kind];
      out.slots[kind] = slotsOf(kind).map((_, i) => (Array.isArray(saved) && typeof saved[i] === "string" ? saved[i] : null));
      out.sizes[kind] = readSizes(kind, v.sizes && v.sizes[kind]);
    }
    return out;
  }

  /* Các đồ thị `ids` chiếm vừa đủ ô, không ô nào trống. */
  function settle(split, ids) {
    const kind = FITS[ids.length];
    return { ...split, kind, last: Math.max(0, Math.min(split.last, ids.length - 1)), slots: { ...split.slots, [kind]: slotsOf(kind).map((_, i) => ids[i] || null) } };
  }

  /* Cách chia sau khi đồ thị `id` rời tab (kéo ra, đóng), và sau khi nó quay lại. */
  function without(value, id) {
    const split = readLayout(value);
    const now = split.slots[split.kind];
    return now.includes(id) ? settle(split, now.filter((t) => t && t !== id)) : split;
  }
  function within(value, id) {
    const split = readLayout(value);
    const now = split.slots[split.kind].filter(Boolean);
    return now.length < FITS.length - 1 ? settle(split, [...now, id]) : split;
  }

  const sumTo = (list, n) => list.slice(0, n).reduce((a, b) => a + b, 0);

  /* Vị trí các ô và các vạch ngăn, tính theo phần của cả khung (0–1). Vạch ngăn: giữa hai cột (axis "x", k là cột bên trái)
   * hoặc giữa hai ô xếp chồng trong cột `col` (axis "y", k là hàng bên trên). */
  function geometry(kind, { cols, rows }) {
    const cells = slotsOf(kind).map(({ col, row }) => ({ x: sumTo(cols, col), y: sumTo(rows[col], row), w: cols[col], h: rows[col][row] }));
    const splits = cols.slice(1).map((_, k) => ({ axis: "x", k, x: sumTo(cols, k + 1), y: 0, length: 1 }));
    rows.forEach((list, col) => list.slice(1).forEach((_, k) => splits.push({ axis: "y", col, k, x: sumTo(cols, col), y: sumTo(list, k + 1), length: cols[col] })));
    return { cells, splits };
  }

  /* Dời một vạch ngăn tới vị trí `at` (0–1). Chỉ hai bên vạch đổi cỡ, không bên nào nhỏ hơn `min`. */
  function moveSplit(sizes, { axis, col, k }, at, min) {
    const list = axis === "x" ? sizes.cols : sizes.rows[col];
    const start = sumTo(list, k);
    const both = list[k] + list[k + 1];
    const low = Math.min(min, both / 2); // khung quá nhỏ, không đủ chỗ cho cả hai: chia đôi
    const first = Math.min(both - low, Math.max(low, at - start));
    const next = list.map((v, i) => (i === k ? first : i === k + 1 ? both - first : v));
    return axis === "x" ? { ...sizes, cols: next } : { ...sizes, rows: sizes.rows.map((r, c) => (c === col ? next : r)) };
  }

  /* Đặt đồ thị vào ô; đồ thị đang ở ô khác thì hai ô đổi chỗ cho nhau. */
  function putTab(slots, id, slot) {
    const from = slots.indexOf(id);
    return slots.map((t, i) => (i === slot ? id : i === from ? slots[slot] : t));
  }

  /* Đồ thị nào vào ô nào: giữ các đồ thị đã nhớ (saved), bỏ đồ thị không còn (không có trong ids); đồ thị đang chọn (active) luôn
   * phải hiện: vào ô trống, hết ô trống thì thay ô `last`. fill: ô còn trống lấy các đồ thị chưa hiện, kể từ sau active. */
  function arrange(saved, ids, active, { last = 0, fill = false } = {}) {
    let slots = saved.map((id, i) => (ids.includes(id) && saved.indexOf(id) === i ? id : null));
    if (!slots.includes(active)) {
      const free = slots.indexOf(null);
      slots = putTab(slots, active, free >= 0 ? free : Math.min(Math.max(last, 0), slots.length - 1));
    }
    if (!fill) return slots;
    const at = ids.indexOf(active);
    const rest = [...ids.slice(at + 1), ...ids.slice(0, at)].filter((id) => !slots.includes(id));
    return slots.map((id) => id ?? rest.shift() ?? null);
  }

  /* ---------- Gắn vào trang ---------- */

  const pct = (v) => `${(v * 100).toFixed(3)}%`;
  const FULL = { x: 0, y: 0, w: 1, h: 1 };
  function setRect(el, { x, y, w, h }) {
    Object.assign(el.style, { left: pct(x), top: pct(y), width: pct(w), height: pct(h) });
  }

  /**
   * create({ card, grid, strip, toggle, ids, nameOf, onSave, onChange, onOpen, onFill, onNew, onBring, onMove, onDetach })
   *   card:   thẻ biểu đồ;  grid: khung chứa các ô;  strip: danh sách tab trên dải tab;  toggle: nút mở bảng kiểu chia
   *   ids():  { all, active } – id các đồ thị của tab đang mở, và id đồ thị đang chọn;  nameOf(id): tên đồ thị
   *   onSave(split):       cách chia vừa đổi, ghi vào tab đang mở
   *   onChange():          đổi kiểu chia xong, trang phải sắp lại biểu đồ
   *   onOpen(id):          thả hoặc bấm chọn một đồ thị: đưa nó thành đồ thị đang chọn
   *   onFill(n, slots):    kiểu chia mới còn n ô trống mà tab hết đồ thị: tạo thêm → [id]
   *   onNew(act):          bấm "Đồ thị trống" / "Sao chép" trong ô trống (act: blank | copy)
   *   onBring(id):         một tab khác được đưa vào ô: nhúng nó vào tab đang mở → id đồ thị sẽ hiện
   *   onMove(id, index):   thả tab vào chỗ khác trên dải tab;  onDetach(id, index): thả đồ thị trong ô ra dải tab
   * Phải gọi enter(split) trước mọi việc khác.
   */
  function create({ card, grid, strip, toggle, ids, nameOf, onSave, onChange, onOpen, onFill, onNew, onBring, onMove, onDetach }) {
    let state = readLayout(null); // cách chia của tab đang mở
    let zoom = false; // phóng to ô đang chọn che hết các ô khác; không nhớ qua lần mở sau
    let aimed = null; // ô trống vừa bấm: đồ thị sắp mở phải vào đúng ô này

    const count = () => slotsOf(state.kind).length;
    const save = () => onSave({ ...state, slots: { ...state.slots }, sizes: { ...state.sizes } });

    function setSlots(slots, active) {
      state.slots[state.kind] = slots;
      state.last = Math.max(0, slots.indexOf(active));
      aimed = null;
      save();
    }

    const bring = (id) => (ids().all.includes(id) ? id : onBring(id));
    const hidden = () => ids().all.filter((id) => !state.slots[state.kind].includes(id));

    /* Đổi kiểu chia. slot: ô dành cho đồ thị `id` (bấm hoặc thả đúng ô đó trong bảng kiểu chia); không có id thì là đồ thị đang chọn. */
    function choose(kind, slot, id = ids().active) {
      const { all } = ids();
      const now = state.slots[state.kind].filter((t) => all.includes(t));
      const kept = state.slots[kind].map((t) => (all.includes(t) ? t : null));
      const saved = kept.some(Boolean) ? kept : kept.map((_, i) => now[i] || null); // kiểu chưa dùng lần nào: giữ thứ tự đang thấy
      state.kind = kind;
      zoom = false;
      // Ô còn trống: đồ thị đang thấy trước, rồi tới đồ thị đang ẩn của tab, hết nữa thì tạo thêm.
      let slots = arrange(saved, [...new Set([id, ...now, ...all])], id, { last: slot ?? state.last, fill: true });
      if (slot !== undefined) slots = putTab(slots, id, slot);
      const free = slots.filter((t) => !t).length;
      const more = free ? onFill(free, slots) : [];
      setSlots(slots.map((t) => t || more.shift() || null), id);
    }

    /* ---------- Vị trí ô, ô trống, vạch ngăn ---------- */

    let boxes = []; // phần tử chứa biểu đồ của từng ô; null = ô trống
    const empties = [];
    const bars = [];

    function emptyBox(i) {
      if (!empties[i]) {
        const box = document.createElement("div");
        box.className = "cell-empty";
        box.dataset.slot = i;
        grid.appendChild(box);
        empties[i] = box;
      }
      return empties[i];
    }

    function place() {
      const split = count() > 1;
      const { cells, splits } = geometry(state.kind, state.sizes[state.kind]);
      grid.classList.toggle("split", split);
      grid.classList.toggle("zoomed", split && zoom);
      empties.forEach((box) => { box.hidden = true; });
      cells.forEach((rect, i) => {
        const box = boxes[i] || emptyBox(i);
        box.hidden = false;
        box.dataset.slot = i;
        const big = split && zoom && i === state.last;
        box.classList.toggle("zoom", big);
        setRect(box, big ? FULL : rect);
      });
      splits.forEach((s, i) => {
        const bar = bars[i] || addBar(i);
        bar.hidden = zoom;
        bar.classList.toggle("x", s.axis === "x");
        bar.classList.toggle("y", s.axis === "y");
        bar.setAttribute("aria-orientation", s.axis === "x" ? "vertical" : "horizontal");
        Object.assign(bar.style, s.axis === "x"
          ? { left: pct(s.x), top: "0", width: "", height: "100%" }
          : { left: pct(s.x), top: pct(s.y), width: pct(s.length), height: "" });
      });
      bars.slice(splits.length).forEach((bar) => { bar.hidden = true; });
    }

    const splitAt = (i) => geometry(state.kind, state.sizes[state.kind]).splits[i];
    function resize(i, at) {
      const s = splitAt(i);
      const min = s.axis === "x" ? MIN_W / grid.clientWidth : MIN_H / grid.clientHeight;
      state.sizes[state.kind] = moveSplit(state.sizes[state.kind], s, at, min);
      place();
    }

    function addBar(i) {
      const bar = document.createElement("div");
      bar.className = "split-bar";
      bar.setAttribute("role", "separator");
      bar.tabIndex = 0;
      bar.title = "Kéo để mở rộng hoặc thu nhỏ ô; bấm đúp để về cỡ ban đầu";
      bar.setAttribute("aria-label", "Vạch ngăn giữa hai ô");
      grid.appendChild(bar);
      bars[i] = bar;
      bar.addEventListener("pointerdown", (e) => {
        if (e.button !== 0) return;
        e.preventDefault();
        bar.setPointerCapture(e.pointerId);
        bar.classList.add("moving");
        const move = (m) => {
          const r = grid.getBoundingClientRect();
          resize(i, splitAt(i).axis === "x" ? (m.clientX - r.left) / r.width : (m.clientY - r.top) / r.height);
        };
        const done = () => {
          bar.classList.remove("moving");
          bar.removeEventListener("pointermove", move);
          save();
        };
        bar.addEventListener("pointermove", move);
        bar.addEventListener("lostpointercapture", done, { once: true });
      });
      bar.addEventListener("dblclick", () => {
        state.sizes[state.kind] = defaultSizes(state.kind);
        place();
        save();
      });
      bar.addEventListener("keydown", (e) => {
        const s = splitAt(i);
        const step = { ArrowLeft: -0.02, ArrowUp: -0.02, ArrowRight: 0.02, ArrowDown: 0.02 }[e.key];
        if (!step || (s.axis === "x") !== /Left|Right/.test(e.key)) return;
        e.preventDefault();
        resize(i, (s.axis === "x" ? s.x : s.y) + step);
        save();
      });
      return bar;
    }

    /* Ô trống (chỉ gặp khi hết chỗ lưu, hoặc cửa sổ khác vừa lấy đồ thị đi): nhắc kéo tab vào, kèm nút cho các đồ thị đang ẩn của
     * tab này và các tab khác (tabs: [{ id, name, note }]). */
    function drawSpare(tabs) {
      const spare = [...hidden().map((id) => ({ id, name: nameOf(id), note: "" })), ...tabs.filter((t) => !ids().all.includes(t.id))];
      empties.forEach((box) => {
        box.innerHTML =
          `<p class="muted">Kéo một tab vào đây${spare.length ? ", hoặc chọn:" : ", hoặc thêm:"}</p><div class="ce-list">` +
          spare.map((t) => `<button type="button" data-id="${esc(t.id)}"><b>${esc(t.name)}</b> <span class="muted">${esc(t.note)}</span></button>`).join("") +
          `</div><div class="ce-list"><button type="button" data-act="blank">Đồ thị trống</button><button type="button" data-act="copy">Sao chép ô đang chọn</button></div>`;
      });
    }

    grid.addEventListener("click", (e) => {
      const button = e.target.closest(".cell-empty button");
      if (!button) return;
      aimed = Number(button.closest(".cell-empty").dataset.slot);
      if (button.dataset.id) onOpen(bring(button.dataset.id));
      else onNew(button.dataset.act);
    });

    /* ---------- Bảng kiểu chia ---------- */

    const panel = document.createElement("div");
    panel.className = "snap";
    panel.hidden = true;
    panel.innerHTML = Object.entries(KINDS)
      .map(([kind, { name }]) => {
        const zones = geometry(kind, defaultSizes(kind)).cells
          .map(({ x, y, w, h }, i) => `<span data-kind="${kind}" data-slot="${i}" style="left:${pct(x)};top:${pct(y)};width:${pct(w)};height:${pct(h)}"></span>`)
          .join("");
        return `<button type="button" data-kind="${kind}" title="${name}" aria-label="${name}">${zones}</button>`;
      })
      .join("") + `<div class="snap-more"></div>`;
    const more = panel.querySelector(".snap-more"); // các đồ thị của tab mà không ô nào hiện
    card.appendChild(panel);

    function showPanel(on, dragging = false) {
      panel.hidden = !on;
      panel.classList.toggle("dragging", dragging);
      toggle.setAttribute("aria-expanded", String(on && !dragging));
      if (!on) return;
      panel.querySelectorAll("[data-kind]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.kind === state.kind)));
      const list = dragging ? [] : hidden();
      more.hidden = !list.length;
      more.innerHTML = `<p class="muted">Đang ẩn, bấm để hiện ở ô đang chọn:</p>` + list.map((id) => `<button type="button" data-id="${esc(id)}">${esc(nameOf(id))}</button>`).join("");
      if (dragging) {
        const [g, c] = [grid.getBoundingClientRect(), card.getBoundingClientRect()];
        panel.style.top = `${g.top - c.top + 6}px`;
      } else {
        panel.style.top = "";
      }
    }

    toggle.addEventListener("click", () => {
      showPanel(panel.hidden);
      if (!panel.hidden) panel.querySelector("[aria-pressed=true]").focus();
    });
    panel.addEventListener("click", (e) => {
      const button = e.target.closest("button");
      if (!button) return;
      showPanel(false);
      if (button.dataset.id) {
        setSlots(putTab(state.slots[state.kind], button.dataset.id, state.last), button.dataset.id);
        return onOpen(button.dataset.id);
      }
      // Bấm vào một ô trong hình thì đồ thị đang chọn vào đúng ô đó; chọn bằng bàn phím thì để máy tự xếp.
      choose(button.dataset.kind, e.target.dataset.slot === undefined ? undefined : Number(e.target.dataset.slot));
      onChange();
    });
    panel.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      e.stopPropagation(); // Esc này chỉ đóng bảng, chưa thu nhỏ biểu đồ toàn màn hình
      showPanel(false);
      toggle.focus();
    });
    document.addEventListener("pointerdown", (e) => {
      if (!panel.hidden && !panel.contains(e.target) && !toggle.contains(e.target)) showPanel(false);
    });

    /* ---------- Kéo thả tab ---------- */

    // Dùng sự kiện con trỏ thay cho kéo thả có sẵn của trình duyệt: bảng kiểu chia phải hiện ra giữa lúc kéo, và Chrome hủy
    // cú kéo có sẵn nếu trang đổi ngay lúc bắt đầu. Ngón tay thì không kéo: vuốt ngang là cuộn dải tab.
    const ghost = document.createElement("div");
    ghost.className = "drag-ghost";
    ghost.hidden = true;
    card.appendChild(ghost);
    let held = null; // { id, tab, text, x, y, moving, target }

    function targetAt(x, y) {
      const el = document.elementFromPoint(x, y);
      if (!el || !card.contains(el)) return null;
      const zone = el.closest(".snap [data-slot]");
      if (zone) return { mark: [zone, "drop"], kind: zone.dataset.kind, slot: Number(zone.dataset.slot) };
      if (strip.parentElement.contains(el)) {
        const nodes = [...strip.children];
        const index = nodes.filter((n) => { const r = n.getBoundingClientRect(); return r.left + r.width / 2 < x; }).length;
        return { mark: index < nodes.length ? [nodes[index], "drop-before"] : [nodes[nodes.length - 1], "drop-after"], index };
      }
      const box = grid.contains(el) && el.closest("[data-slot]");
      return box ? { mark: [box, "drop"], slot: Number(box.dataset.slot) } : null;
    }

    function aim(target) {
      if (held.target) held.target.mark[0].classList.remove(held.target.mark[1]);
      held.target = target;
      if (target) target.mark[0].classList.add(target.mark[1]);
    }

    function letGo() {
      if (!held) return;
      aim(null);
      held = null;
      ghost.hidden = true;
      card.classList.remove("dragging-tab");
      showPanel(false);
    }

    /* Cho phép kéo từ `node`; pick(target) trả về thứ nằm dưới con trỏ: { id, text }, id là đồ thị hoặc tab sẽ vào ô khi thả vào ô.
     * tab: id của tab, khi kéo từ dải tab. */
    function draggable(node, pick) {
      node.addEventListener("pointerdown", (e) => {
        if (e.button !== 0 || e.pointerType === "touch") return;
        const tab = pick(e.target);
        if (tab) held = { ...tab, x: e.clientX, y: e.clientY, moving: false, target: null };
      });
    }

    addEventListener("pointermove", (e) => {
      if (!held) return;
      if (!held.moving) {
        if (Math.hypot(e.clientX - held.x, e.clientY - held.y) < MOVED) return;
        held.moving = true;
        ghost.textContent = held.text;
        ghost.hidden = false;
        card.classList.add("dragging-tab");
        showPanel(true, true);
      }
      ghost.style.left = `${e.clientX + 12}px`;
      ghost.style.top = `${e.clientY + 12}px`;
      aim(targetAt(e.clientX, e.clientY));
    });
    addEventListener("pointerup", () => {
      if (!held) return;
      const { id, tab, moving, target } = held;
      letGo();
      if (!moving) return;
      // Thả trên chính tab vừa kéo thì trình duyệt còn bắn thêm một cú bấm: bỏ nó đi.
      const skip = (e) => { e.stopPropagation(); e.preventDefault(); };
      addEventListener("click", skip, { capture: true, once: true });
      setTimeout(() => removeEventListener("click", skip, true), 0);
      if (!target) return;
      if (target.index !== undefined) return tab ? onMove(tab, target.index) : onDetach(id, target.index);
      const chart = bring(id);
      if (target.kind) choose(target.kind, target.slot, chart);
      else if (count() === 1 && chart !== ids().active) choose("wide", 1, chart); // đang một ô: xếp cạnh nhau, không che mất đồ thị cũ
      else setSlots(putTab(state.slots[state.kind], chart, target.slot), chart);
      onOpen(chart);
    });
    addEventListener("pointercancel", letGo);
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape" || !held || !held.moving) return;
      e.stopImmediatePropagation();
      letGo();
    }, true);

    return {
      get split() { return count() > 1; },
      get zoom() { return count() > 1 && zoom; },
      get slots() { return state.slots[state.kind]; },
      get linked() { return state.linked; },
      set linked(on) {
        state.linked = on;
        save();
      },
      /* Chuyển sang cách chia của tab đang mở; same: vẫn là tab đó. */
      enter(split, same) {
        state = readLayout(split);
        if (!same) zoom = false;
      },
      choose,
      hidden,
      /* Đồ thị `id` thành đồ thị đang chọn: đã hiện thì giữ chỗ, chưa hiện thì vào ô trống, hết ô trống thì thay ô đang chọn. */
      show(id) {
        let slots = state.slots[state.kind];
        if (aimed !== null && !slots[aimed] && !slots.includes(id)) slots = putTab(slots, id, aimed);
        setSlots(arrange(slots, ids().all, id, { last: state.last }), id);
      },
      setZoom(on) {
        zoom = on;
        place();
      },
      /* Đặt các phần tử chứa biểu đồ vào ô; tabs: [{ id, name, note }], các tab trên dải, để ghi vào ô trống. */
      draw(elements, tabs) {
        boxes = elements;
        place();
        drawSpare(tabs);
      },
      drawSpare,
      draggable,
    };
  }

  root.ChartLayout = { create, KINDS, START, OLD_STORE, slotsOf, defaultSizes, readOld, readLayout, without, within, geometry, moveSplit, putTab, arrange };
  if (typeof module !== "undefined" && module.exports) module.exports = root.ChartLayout;
})(globalThis);
