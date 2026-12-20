/* Trang biểu đồ: nối thanh công cụ, dải tab, màn hình chia ô, ô tìm mã, toàn màn hình với các ô biểu đồ.
 *
 *   chart-tabs.js    các đồ thị đang mở, mỗi tab một bộ ghi nhớ (mã, khung, chỉ báo, hình vẽ)
 *   chart-layout.js  tab nào nằm ở ô nào, kéo thả, vạch ngăn
 *   chart-cell.js    một ô: biểu đồ thật của một tab
 * arrange() là chỗ duy nhất đưa tab vào ô. Thanh công cụ, thanh vẽ, đầu trang và địa chỉ trang theo ô đang chọn (active).
 * Tìm mã khác ngay trên trang là đổi tại chỗ trong ô đang chọn, không tải lại trang. */

(function () {
  const $ = (id) => document.getElementById(id);
  const REALTIME = typeof Realtime !== "undefined" && Realtime.enabled;
  const card = document.querySelector(".hist-card");
  const grid = $("hist-grid");

  const resButtons = [...document.querySelectorAll("#tf-group button")];
  const resButton = (res) => resButtons.find((b) => b.dataset.res === res);
  const usable = (res) => (resButton(res) ? res : "D"); // khung tab đã nhớ nhưng nay không còn nút

  // Chỉ báo có sẵn khi người dùng chưa có lựa chọn đã lưu trong trình duyệt.
  const DEFAULTS = [
    { type: "volume" }, // chỉ báo mặc định (builtin): luôn có, ẩn được nhưng không xóa
    { type: "ma", base: { type: "SMA", period: 20 }, colors: { ma: "#f5a623" } },
    { type: "ma", base: { type: "SMA", period: 50 }, colors: { ma: "#2962ff" } },
  ];

  /* ---------- Các ô, các tab ---------- */

  const cells = []; // mọi ô đã dựng; ô không dùng thì cất đi (tab = null), lần sau lấy ra dùng lại
  let active = null; // ô đang chọn
  let names = []; // chữ trên từng tab: [{ id, name, note }]
  let layout = null;
  const cellOf = (id) => cells.find((c) => c.tab === id);
  const isFull = () => card.classList.contains("full");

  const tabs = ChartTabs.create({
    box: $("chart-tabs"),
    wrap: grid,
    ticker: window.APP.ticker,
    resLabel: (res) => resButton(usable(res)).textContent.trim(), // cùng chữ với nút: 4h, D, W
    stores: [ChartIndicators.store, ChartDrawings.store],
    onOpen: show,
    onGone(ids) {
      layout.drop(ids);
      if (!ids.includes(active.tab)) arrange(); // đóng đúng ô đang chọn: onOpen gọi ngay sau đó sẽ sắp lại
    },
    onRender(list) {
      names = list;
      drawNames();
    },
  });

  layout = ChartLayout.create({
    card,
    grid,
    strip: tabs.strip,
    toggle: $("layout-btn"),
    ids: () => ({ all: tabs.ids, active: tabs.current.id }),
    onChange: arrange,
    onOpen: (id) => (id === tabs.current.id ? arrange() : tabs.select(id)),
    onNew: (act) => tabs.add(act === "copy"),
    onMove: tabs.move,
  });
  layout.draggable(tabs.strip, (target) => {
    const node = target.closest(".ct-open") && target.closest(".ct-tab");
    return node && { id: node.dataset.id, text: nameOf(node.dataset.id) };
  });

  const nameOf = (id) => { const n = names.find((t) => t.id === id); return n ? `${n.name} ${n.note}` : ""; };

  function drawNames() {
    for (const cell of cells) if (cell.tab) cell.el.querySelector(".cell-name").textContent = nameOf(cell.tab);
    if (layout) layout.drawSpare(names);
  }

  /* Tab này thành tab đang mở. from: tab gốc khi vừa thêm hoặc sao chép, để tab mới mở đúng đoạn đang xem. */
  function show(tab, from) {
    if (from) {
      if (cellOf(from)) cellOf(from).keepView();
      ChartCell.copyView(from, tab.id);
    }
    layout.show(tab.id);
    arrange();
  }

  function addCell() {
    const el = $("cell-template").content.firstElementChild.cloneNode(true);
    grid.appendChild(el);
    const cell = ChartCell.create({
      el,
      draw: { body: $("hist-body"), bar: $("draw-bar"), toggle: $("draw-toggle") },
      defaults: DEFAULTS,
      usable,
      isActive: () => active === cell,
      onChange: changed,
    });
    cells.push(cell);
    // Nhấn vào ô nào là chọn ô đó, trước khi cú nhấn tới biểu đồ: đang cầm công cụ vẽ thì vẽ được luôn ở ô mới.
    el.addEventListener("pointerdown", () => { if (cell.tab && cell !== active) tabs.select(cell.tab); }, true);
    const zoom = () => { layout.setZoom(!layout.zoom); syncZoom(); };
    const head = el.querySelector(".cell-head");
    head.querySelector(".cell-zoom").addEventListener("click", zoom);
    head.addEventListener("dblclick", (e) => { if (!e.target.closest("button")) zoom(); });
    layout.draggable(head, (target) => !target.closest("button") && { id: cell.tab, text: nameOf(cell.tab) });
    return cell;
  }

  /* Đưa các tab vào đúng ô của chúng. Tab đã có biểu đồ thì chỉ dời chỗ; tab mới hiện thì lấy một ô đang rảnh. */
  function arrange() {
    const ids = layout.slots;
    const idle = cells.filter((c) => !c.tab || !ids.includes(c.tab));
    const opening = [];
    const inSlot = ids.map((id) => {
      if (!id) return null;
      if (cellOf(id)) return cellOf(id);
      const tab = tabs.get(id);
      // Ưu tiên ô đang có sẵn nến của đúng mã, khung đó (thêm hay sao chép tab): hiện ngay, khỏi hỏi lại server.
      const cell = idle.find((c) => c.holds(tab)) || idle.find((c) => c.tab) || idle[0] || addCell();
      if (idle.includes(cell)) idle.splice(idle.indexOf(cell), 1);
      opening.push([cell, tab]);
      return cell;
    });
    for (const cell of idle) {
      cell.close();
      cell.el.hidden = true;
    }
    // Đặt chỗ trước rồi mới mở: chỉ báo chia chiều cao theo cỡ ô.
    layout.draw(inSlot.map((c) => c && c.el), names);
    card.classList.toggle("split", layout.split);
    for (const cell of inSlot) if (cell) cell.indicators.setFull(isFull() || layout.split);
    for (const [cell, tab] of opening) cell.open(tab);
    activate(cellOf(tabs.current.id));
    tabs.mark(ids.filter(Boolean));
    drawNames();
    syncZoom();
    syncBars();
  }

  /* Chọn một ô: thanh công cụ, thanh vẽ, đầu trang, địa chỉ trang chuyển sang ô đó. */
  function activate(cell) {
    if (cell !== active) {
      const held = active && active.drawings.release();
      if (active) active.el.classList.remove("active");
      active = cell;
      cell.el.classList.add("active");
      cell.drawings.take(held);
    }
    syncHead();
    const url = "/symbol/" + encodeURIComponent(cell.ticker);
    const here = tickerOf(location.pathname) === cell.ticker;
    if (!here || !history.state || history.state.tab !== cell.tab) history.replaceState({ tab: cell.tab }, "", here ? undefined : url);
    syncToolbar();
  }

  /* Một ô vừa đổi mã, khung thời gian, loại giá, hoặc vừa tải xong. */
  function changed(cell) {
    if (!cell.tab) return;
    tabs.update(cell.tab, { ticker: cell.ticker, res: cell.res, raw: cell.raw });
    if (cell === active) {
      syncHead();
      syncToolbar();
    }
    syncBars();
  }

  // Nến realtime: mỗi ô một cặp mã và khung, chung một luồng.
  function syncBars() {
    if (REALTIME) Realtime.setBars(cells.map((c) => c.bars).filter(Boolean));
  }

  let headTicker = window.APP.ticker; // mã mà đầu trang đang nói tới
  function syncHead() {
    if (active.ticker === headTicker) return;
    headTicker = window.APP.ticker = active.ticker;
    $("tv-link").href = "https://www.tradingview.com/chart/?symbol=" + encodeURIComponent(headTicker);
    document.dispatchEvent(new CustomEvent("symbolchange", { detail: headTicker })); // symbol.js: đầu trang, giá realtime
  }

  /* ---------- Thanh công cụ: theo ô đang chọn ---------- */

  const adjButtons = [...document.querySelectorAll("#adj-group button")];
  const scaleButtons = [...document.querySelectorAll("#scale-group [data-scale]")];

  function syncToolbar() {
    for (const b of resButtons) {
      b.classList.toggle("active", b.dataset.res === active.res);
      if (/^\d+S$/.test(b.dataset.res)) b.hidden = !active.seconds; // nến giây gom từ lệnh khớp DNSE
    }
    for (const b of adjButtons) {
      b.classList.toggle("active", (b.dataset.adj === "1") === active.adjusted);
      b.disabled = !active.adjustable;
      b.title = active.adjustable ? "" : "Chỉ chọn được ở khung Ngày, Tuần, Tháng của cổ phiếu/ETF";
    }
    for (const b of scaleButtons) {
      const on = b.dataset.scale === active.scale;
      b.classList.toggle("active", on);
      b.setAttribute("aria-pressed", String(on));
    }
    $("hist-note").textContent = active.note;
  }

  for (const b of resButtons) b.addEventListener("click", () => { if (b.dataset.res !== active.res) active.load(b.dataset.res); });
  for (const b of adjButtons) b.addEventListener("click", () => active.setRaw(b.dataset.adj === "0"));
  for (const b of scaleButtons) b.addEventListener("click", () => active.setScaleMode(b.dataset.scale)); // Cố định giữ đúng thang giá đang thấy
  $("view-reset").addEventListener("click", () => active.resetView());
  $("ind-picker-btn").addEventListener("click", () => active.indicators.openPicker());

  function syncZoom() {
    for (const cell of cells) {
      const button = cell.el.querySelector(".cell-zoom");
      button.setAttribute("aria-pressed", String(layout.zoom));
      button.title = layout.zoom ? "Thu ô về chỗ cũ (Esc)" : "Phóng to ô này";
      button.setAttribute("aria-label", button.title);
    }
  }

  /* ---------- Địa chỉ trang ---------- */

  function tickerOf(path) {
    return decodeURIComponent(path.split("/symbol/")[1] || "").toUpperCase();
  }

  // Nút Lùi / Tiến của trình duyệt: về đúng mã, và đúng tab của lúc đó nếu tab còn mở.
  addEventListener("popstate", (e) => {
    const next = tickerOf(location.pathname);
    const id = e.state && e.state.tab;
    if (id !== tabs.current.id && tabs.has(id)) {
      if (cellOf(id)) cellOf(id).setSymbol(next); // đang hiện ở ô khác
      tabs.select(id, { ticker: next });
    } else {
      active.setSymbol(next);
    }
  });

  /* ---------- Toàn màn hình, tìm mã ---------- */
  // Lớp "full" phủ thẻ biểu đồ kín phần trang web. Cố ý không gọi requestFullscreen(): người dùng muốn vẫn thấy
  // các tab và thanh địa chỉ của trình duyệt. Cần tràn cả màn hình thì bấm F11 của trình duyệt.
  const fullBtn = $("full-btn");
  let backTo = 0; // vị trí cuộn trang trước khi mở: thẻ rời khỏi trang làm trang ngắn lại

  // Thanh trên cùng nằm ngoài thẻ biểu đồ nên không hiện khi toàn màn hình: mang ô tìm mã vào thanh công cụ.
  const topbar = document.querySelector(".topbar");
  const searchBox = topbar.querySelector(".search");
  const searchHome = searchBox.nextSibling;

  // Chọn mã trong ô tìm là đổi mã của ô đang chọn, không tải trang mới: toàn màn hình thì vẫn toàn màn hình.
  searchBox.addEventListener("click", (e) => {
    const link = e.target.closest("a");
    if (!link || e.ctrlKey || e.metaKey || e.shiftKey) return;
    const next = tickerOf(link.pathname);
    if (!window.APP.historyExchanges.includes(next.split(":")[0])) return; // sàn nước ngoài dùng biểu đồ khác: mở trang như thường
    e.preventDefault();
    const input = searchBox.querySelector("input");
    input.value = "";
    input.blur();
    searchBox.querySelector("ul").hidden = true;
    if (next === active.ticker) return;
    history.pushState({ tab: active.tab }, "", link.href);
    active.setSymbol(next);
  });

  function setFull(on) {
    if (on === isFull()) return;
    if (on) backTo = scrollY;
    card.classList.toggle("full", on);
    document.body.classList.toggle("chart-full", on);
    if (on) card.querySelector(".chart-toolbar").prepend(searchBox);
    else topbar.insertBefore(searchBox, searchHome);
    fullBtn.setAttribute("aria-pressed", String(on));
    fullBtn.querySelector(".label").textContent = on ? "Thu nhỏ" : "Toàn màn hình";
    for (const cell of cells) if (cell.tab) cell.indicators.setFull(on || layout.split);
    if (!on) scrollTo(0, backTo);
  }

  fullBtn.addEventListener("click", () => setFull(!isFull()));
  // Esc đóng hộp thoại, danh sách tìm mã hay nét đang vẽ trước, rồi thu ô đang phóng to; không còn gì thì mới thu nhỏ.
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || document.querySelector("dialog[open]")) return;
    if (layout.zoom) {
      layout.setZoom(false);
      syncZoom();
    } else if (isFull()) {
      setFull(false);
    }
  });

  layout.start();
  arrange();
})();
