/* Trang biểu đồ: nối thanh công cụ, dải tab, màn hình chia ô, ô tìm mã, toàn màn hình với các ô biểu đồ.
 *
 *   chart-tabs.js    các tab, mỗi tab một hay nhiều đồ thị; đồ thị là một bộ ghi nhớ (mã, khung, chỉ báo, hình vẽ)
 *   chart-layout.js  đồ thị nào của tab nằm ở ô nào, kéo thả, vạch ngăn
 *   chart-cell.js    một ô: biểu đồ thật của một đồ thị
 *   chart-groups.js  danh sách nhóm chỉ báo, nút ⚙ và bảng cài đặt của nhóm, cho ô đang chọn
 * arrange() là chỗ duy nhất đưa đồ thị vào ô. Thanh công cụ, thanh vẽ, đầu trang và địa chỉ trang theo ô đang chọn (active).
 * Nguồn nến của ô đang chọn đi sang thanh Thông tin bên phải (stock-panel.js) qua sự kiện "chartinfo" (sự kiện còn kèm số liệu
 * dự phóng, thanh đó thôi hiện từ 25/12/2026).
 * Mở mã khác (bảng giá, ô tìm mã) là sang tab của mã đó, chưa có thì thêm tab (tabs.go): tab đang xem dở không bị thay.
 * Riêng khi bật nút gạt "Liên kết mã" (nhớ trong trình duyệt): mọi đồ thị ở mọi tab cùng sang mã đó (tabs.retick).
 * Lần đầu mở: toàn màn hình, một khung chính (Ngày) và hai khung phụ (Tuần, Tháng), chỉ có nến và khối lượng.
 * Chuột phải trên biểu đồ: menu như FireAnt (khóa đường dọc, sao chép / cắt / dán hình vẽ, xóa hình vẽ, quay lại mã trước, tải lại trang).
 * Gõ chữ khi không ở trong ô nhập nào: chữ vào ô tìm mã, Enter là sang mã đó. */

(function () {
  const $ = (id) => document.getElementById(id);
  const REALTIME = typeof Realtime !== "undefined" && Realtime.enabled;
  const card = document.querySelector(".hist-card");
  const grid = $("hist-grid");

  const resButtons = [...document.querySelectorAll("#tf-group button")];
  const resButton = (res) => resButtons.find((b) => b.dataset.res === res);
  const usable = (res) => (resButton(res) ? res : "D"); // khung tab đã nhớ nhưng nay không còn nút
  // Chỉ số nhóm ngành (NGANH:BDS_TM) chỉ có khung Ngày, Tuần, Tháng: các nút khác tắt khi ô đang xem mã ngành.
  const isSector = (t) => String(t || "").startsWith(window.APP.sectorExchange + ":");
  const noTradingView = new Set(window.APP.noTradingView || []); // chỉ số TradingView không có (HNX30, VNX50...)
  const SECTOR_FRAMES = new Set(["D", "W", "M"]);
  const SECTOR_HINT = "Chỉ số ngành chỉ có khung Ngày, Tuần, Tháng";

  // Chỉ báo có sẵn khi người dùng chưa có lựa chọn đã lưu trong trình duyệt. Ichimoku thôi bật sẵn (người dùng yêu cầu 23/12/2026): bật
  // bằng nhóm 1, 2, 4 (Trade, Cường độ, Tương quan) hoặc ƒx; dự phóng của nó chỉ bật bằng nút Dự phóng 5/10/15/20/26 (31/12/2026).
  // FORECAST_OFF: đã tắt nó ở các tab lưu từ trước chưa.
  const FORECAST = "ichimoku-forecast";
  const DEFAULTS = [
    { type: "volume" }, // chỉ báo mặc định (builtin): luôn có, ẩn được nhưng không xóa
  ];
  const FORECAST_OFF = "stockboard.forecastOff";
  const SIDES = ["W", "M"]; // khung thời gian của hai khung phụ khi mở lần đầu

  /* ---------- Menu chuột phải trên biểu đồ ----------
   * Như menu chuột phải của FireAnt. Một menu cho cả trang, nổi trên mọi thứ (kể cả khi toàn màn hình), mở cho ô vừa bấm. */
  const chartMenu = (() => {
    const box = document.createElement("div");
    box.className = "draw-menu chart-menu";
    box.setAttribute("role", "menu");
    box.setAttribute("aria-label", "Thao tác trên biểu đồ");
    box.hidden = true;
    document.body.appendChild(box);
    let target = null; // { cell, t }: ô vừa bấm, thời điểm dưới con trỏ

    const item = (act, text, off) => `<button type="button" role="menuitem" data-act="${act}"${off ? " disabled" : ""}>${esc(text)}</button>`;

    function open(cell, x, y) {
      const t = cell.timeAt(x);
      const count = cell.drawings.count;
      const shape = cell.drawings.selectedName; // chuột phải lên một hình thì hình đó vừa được chọn
      target = { cell, t };
      box.innerHTML =
        (cell.pinned !== null
          ? item("unpin", `Bỏ khóa đường dọc (${cell.pinLabel})`)
          : item("pin", t === null ? "Khóa đường dọc của con trỏ" : `Khóa đường dọc tại ${cell.labelOf(t)}`, t === null)) +
        `<hr>` +
        item("copy", `Sao chép ${shape ? ChartDrawings.lower(shape) : "hình đang chọn"} (Ctrl+C)`, !shape) +
        item("cut", `Cắt ${shape ? ChartDrawings.lower(shape) : "hình đang chọn"} (Ctrl+X)`, !shape) +
        item("paste", "Dán hình đã sao chép (Ctrl+V)", !cell.drawings.canPaste) +
        item("undo", "Hoàn tác hình vẽ (Ctrl+Z)", !cell.drawings.canUndo) +
        `<hr>` +
        item("last", "Xóa hình vẽ sau cùng", !count) +
        item("all", `Xóa tất cả hình vẽ${count ? ` (${count})` : ""}`, !count) +
        `<hr>` +
        item("reset", "Đặt lại biểu đồ") +
        item("back", "Quay lại mã trước", history.length < 2) +
        item("reload", "Tải lại trang");
      box.hidden = false;
      // Sát con trỏ, lật vào trong khi gần mép cửa sổ.
      const { offsetWidth: w, offsetHeight: h } = box;
      box.style.left = `${x + w + 4 > innerWidth ? Math.max(4, x - w) : x}px`;
      box.style.top = `${y + h + 4 > innerHeight ? Math.max(4, y - h) : y}px`;
    }

    function close() {
      if (box.hidden) return false;
      box.hidden = true;
      target = null;
      return true;
    }

    box.addEventListener("click", (e) => {
      const button = e.target.closest("button");
      if (!button || button.disabled || !target) return;
      const { cell, t } = target;
      close();
      const act = button.dataset.act;
      if (act === "pin") cell.pin(t);
      else if (act === "unpin") cell.pin(null);
      else if (act === "copy") cell.drawings.copy();
      else if (act === "cut") cell.drawings.cut();
      else if (act === "paste") cell.drawings.paste();
      else if (act === "undo") cell.drawings.undo();
      else if (act === "last") cell.drawings.removeLast();
      else if (act === "all") cell.drawings.removeAll();
      else if (act === "reset") cell.resetView();
      else if (act === "back") history.back(); // popstate đưa ô về mã trước; không còn gì trong trang thì về trang trước
      else if (act === "reload") location.reload();
    });
    // Phím mũi tên đi giữa các mục, như menu của trình duyệt.
    box.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      e.preventDefault();
      const items = [...box.querySelectorAll("button:not(:disabled)")];
      const k = items.indexOf(document.activeElement);
      items[(k + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length]?.focus();
    });
    document.addEventListener("pointerdown", (e) => { if (!box.contains(e.target)) close(); }, true);
    // Esc đóng menu trước mọi thứ khác (bỏ chọn hình vẽ, thu nhỏ biểu đồ): gắn ở pha capture, trước khi có ô nào.
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape" || !close()) return;
      e.preventDefault();
      e.stopImmediatePropagation();
    }, true);
    for (const type of ["resize", "blur"]) addEventListener(type, close);
    document.addEventListener("wheel", (e) => { if (!box.contains(e.target)) close(); }, { passive: true });
    return { open, close };
  })();

  /* ---------- Các ô, các tab ---------- */

  const cells = []; // mọi ô đã dựng, cell.tab: id đồ thị trong ô; ô không dùng thì cất đi (tab = null), lần sau lấy ra dùng lại
  let active = null; // ô đang chọn
  let names = []; // chữ trên từng tab của dải: [{ id, name, note }]
  let layout = null;
  let opened = null; // id tab đang mở mà layout đang giữ cách chia
  const cellOf = (id) => cells.find((c) => c.tab === id);
  const isFull = () => card.classList.contains("full");

  let old = null; // cách chia chung cho mọi tab của bản cũ
  try { old = ChartLayout.readOld(JSON.parse(localStorage.getItem(ChartLayout.OLD_STORE) || "null")); } catch (_) { /* hỏng thì như chưa có */ }

  const tabs = ChartTabs.create({
    box: $("chart-tabs"),
    wrap: grid,
    ticker: window.APP.ticker,
    resLabel: (res) => resButton(usable(res)).textContent.trim(), // cùng chữ với nút: 4h, D, W
    stores: [ChartIndicators.store, ChartDrawings.store],
    old,
    splits: ChartLayout,
    onOpen: show,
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
    ids: () => ({ all: tabs.charts, active: tabs.current.id }),
    nameOf: tabs.nameOf,
    onSave: (split) => tabs.update(tabs.head, { split }),
    onChange: arrange,
    onOpen(id) {
      if (id === tabs.current.id) arrange();
      else tabs.select(id);
    },
    onFill,
    onNew: (act) => tabs.copyInto(act === "copy"),
    onBring(id) {
      const chart = tabs.embed(id);
      // Đợi thả xong mới biết đồ thị nào không còn ô: tab vừa nhúng có nhiều ô, hoặc nó thay một ô đang có.
      setTimeout(() => {
        const hidden = layout.hidden().map(tabs.nameOf);
        if (hidden.length) tabs.say(`${hidden.join(", ")} vẫn ở trong tab này nhưng đang ẩn. Bấm nút chia màn hình ở góc phải để chọn lại.`);
      }, 0);
      return chart;
    },
    onMove: tabs.move,
    onDetach: tabs.detach,
  });
  layout.draggable(tabs.strip, (target) => {
    const node = target.closest(".ct-open") && target.closest(".ct-tab");
    if (!node) return null;
    const tab = node.dataset.id;
    const title = names.find((t) => t.id === tab);
    return { tab, id: tab === tabs.head ? tabs.current.id : tab, text: `${title.name} ${title.note}` };
  });

  /* Kiểu chia nhiều ô hơn số đồ thị của tab: thêm các khung thời gian chưa có của mã đang xem, Tuần và Tháng trước. */
  function onFill(n, slots) {
    const { ticker } = tabs.current;
    const seen = slots.map((id) => id && tabs.get(id)).filter((t) => t && t.ticker === ticker).map((t) => t.res);
    return tabs.beside([...SIDES, "60", "D"].filter((res) => !seen.includes(res)).slice(0, n));
  }

  function drawNames() {
    for (const cell of cells) if (cell.tab) cell.el.querySelector(".cell-name").textContent = tabs.nameOf(cell.tab);
    if (opened) layout.drawSpare(names);
  }

  /* Đồ thị này thành đồ thị đang chọn, tab của nó thành tab đang mở. pairs: [[gốc, bản mới]] khi vừa thêm hoặc sao chép, để đồ thị
   * mới mở đúng đoạn đang xem. */
  function show(chart, pairs = []) {
    for (const [from, to] of pairs) {
      if (cellOf(from)) cellOf(from).keepView();
      ChartCell.copyView(from, to);
    }
    layout.enter(tabs.get(tabs.head).split, tabs.head === opened);
    opened = tabs.head;
    layout.show(chart.id);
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
      onIndicators: (c) => { if (c === active) syncForecast(); },
    });
    cells.push(cell);
    // Mỗi ô một dãy nút khung thời gian riêng, đúng những nút của thanh công cụ. Cú nhấn chuột đã chọn ô này trước rồi.
    const frames = el.querySelector(".cell-tf");
    frames.append(...resButtons.map((b) => b.cloneNode(true)));
    frames.addEventListener("click", (e) => {
      const button = e.target.closest("button");
      if (!button) return;
      if (cell !== active) tabs.select(cell.tab); // chọn bằng bàn phím thì không có cú nhấn chuột
      if (button.dataset.res !== cell.res) cell.load(button.dataset.res);
    });
    // Nhấn vào ô nào là chọn ô đó, trước khi cú nhấn tới biểu đồ: đang cầm công cụ vẽ thì vẽ được luôn ở ô mới.
    el.addEventListener("pointerdown", () => { if (cell.tab && cell !== active) tabs.select(cell.tab); }, true);
    const zoom = () => { layout.setZoom(!layout.zoom); syncZoom(); };
    const head = el.querySelector(".cell-head");
    head.querySelector(".cell-zoom").addEventListener("click", zoom);
    // Menu chỉ báo của riêng ô này; như nút khung thời gian, chọn ô trước (bàn phím thì chưa có cú nhấn chuột chọn hộ).
    head.querySelector(".cell-ind").addEventListener("click", (e) => {
      if (cell !== active) tabs.select(cell.tab);
      groups.menu(e.currentTarget);
    });
    head.addEventListener("dblclick", (e) => { if (!e.target.closest("button, .cell-tf")) zoom(); });
    head.querySelector(".cell-out").addEventListener("click", () => tabs.detach(cell.tab));
    head.querySelector(".cell-close").addEventListener("click", () => tabs.closeChart(cell.tab));
    // Chuột phải: menu của ô này (cú nhấn đã chọn ô trước). Đang cầm công cụ vẽ thì chuột phải là thôi vẽ, không mở menu.
    el.querySelector(".hist-chart").addEventListener("contextmenu", (e) => {
      if (e.defaultPrevented || !cell.tab) return;
      e.preventDefault();
      chartMenu.open(cell, e.clientX, e.clientY);
    });
    layout.draggable(head, (target) => !target.closest("button") && { id: cell.tab, text: tabs.nameOf(cell.tab) });
    return cell;
  }

  /* Đưa các đồ thị của tab đang mở vào đúng ô. Đồ thị đang hiện sẵn thì chỉ dời chỗ; mới hiện thì lấy một ô đang rảnh. */
  function arrange() {
    const ids = layout.slots;
    const idle = cells.filter((c) => !c.tab || !ids.includes(c.tab));
    const opening = [];
    const inSlot = ids.map((id) => {
      if (!id) return null;
      const tab = tabs.get(id);
      if (cellOf(id)) {
        cellOf(id).setSymbol(tab.ticker); // tab trống vừa nhận mã, nút Lùi về mã cũ; cùng mã thì không làm gì
        return cellOf(id);
      }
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
    inSlot.forEach((cell, i) => cell && cell.setExtra(layout.split && i > 0)); // ô thêm luôn ở chế độ Cố định, xem chart-cell.js
    for (const [cell, tab] of opening) cell.open(tab);
    activate(cellOf(tabs.current.id));
    tabs.mark(ids.filter(Boolean));
    for (const cell of inSlot) if (cell) cell.el.querySelectorAll(".cell-out, .cell-close").forEach((b) => { b.hidden = tabs.charts.length < 2; });
    drawNames();
    syncZoom();
    syncLink();
    for (const cell of inSlot) if (cell) syncFrames(cell);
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
    syncFrames(cell);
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
    $("tv-link").hidden = isSector(headTicker) || noTradingView.has(headTicker); // chỉ số ngành do app tự tính, TradingView không có
    document.dispatchEvent(new CustomEvent("symbolchange", { detail: headTicker })); // symbol.js: đầu trang, giá realtime
  }

  /* ---------- Thanh công cụ: theo ô đang chọn ---------- */

  const adjButtons = [...document.querySelectorAll("#adj-group button")];
  const scaleBtn = $("scale-btn");
  const forecastBtn = $("forecast-btn");

  /* ---------- Nút thả xuống của thanh công cụ ----------
   * Khung thời gian, loại giá, nhóm chỉ báo, dự phóng (người dùng yêu cầu 28/12/2026): rê chuột vào thì mở, rời ra thì đóng sau
   * LEAVE_MS (kịp đưa chuột từ nút xuống danh sách); cảm ứng, bàn phím thì bấm nút để mở / đóng. Danh sách chọn một (data-pick: khung
   * thời gian, loại giá) đóng ngay khi chọn; danh sách nhóm và dự phóng để mở, bấm tiếp được. */
  const LEAVE_MS = 250;
  const drops = [...card.querySelectorAll(".chart-toolbar .tb-drop")];

  function setDrop(drop, on) {
    clearTimeout(drop.leaving);
    if (on) for (const other of drops) if (other !== drop) setDrop(other, false);
    drop.classList.toggle("open", on);
    drop.querySelector(".tb-drop-btn").setAttribute("aria-expanded", String(on));
  }

  for (const drop of drops) {
    const button = drop.querySelector(".tb-drop-btn");
    drop.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") setDrop(drop, true); });
    drop.addEventListener("pointerleave", (e) => {
      if (e.pointerType === "mouse") drop.leaving = setTimeout(() => setDrop(drop, false), LEAVE_MS);
    });
    // Chuột: đã mở khi rê vào, bấm thì giữ mở. Cảm ứng, bàn phím (pointerType rỗng): bấm để mở / đóng.
    button.addEventListener("click", (e) => setDrop(drop, e.pointerType === "mouse" || !drop.classList.contains("open")));
    drop.querySelector(".tb-menu").addEventListener("click", (e) => {
      if (drop.hasAttribute("data-pick") && e.target.closest("button:not(:disabled)")) setDrop(drop, false);
    });
    drop.addEventListener("focusout", (e) => { if (!drop.contains(e.relatedTarget)) setDrop(drop, false); });
    drop.addEventListener("keydown", (e) => {
      if (e.key !== "Escape" || !drop.classList.contains("open")) return;
      e.stopPropagation(); // Esc này chỉ đóng danh sách, chưa thu nhỏ biểu đồ toàn màn hình
      setDrop(drop, false);
      button.focus();
    });
  }
  document.addEventListener("pointerdown", (e) => {
    for (const drop of drops) if (!drop.contains(e.target)) setDrop(drop, false);
  });

  /* Nút khung thời gian của một ô: trên dòng tên của nó, hoặc trên thanh công cụ. */
  function syncFrames(cell, buttons = cell.el.querySelectorAll(".cell-tf button")) {
    const sector = isSector(cell.ticker);
    for (const b of buttons) {
      const on = b.dataset.res === cell.res;
      b.classList.toggle("active", on);
      b.setAttribute("aria-pressed", String(on));
      if (/^\d+S$/.test(b.dataset.res)) b.hidden = !cell.seconds; // nến giây gom từ lệnh khớp DNSE
      const off = sector && !SECTOR_FRAMES.has(b.dataset.res);
      b.disabled = off;
      if (off) b.title = SECTOR_HINT;
      else if (b.title === SECTOR_HINT) b.removeAttribute("title");
    }
  }

  function syncToolbar() {
    syncFrames(active, resButtons);
    $("tf-label").textContent = resButton(active.res)?.textContent.trim() || active.res;
    for (const b of adjButtons) {
      b.classList.toggle("active", (b.dataset.adj === "1") === active.adjusted);
      b.disabled = !active.adjustable;
      b.title = active.adjustable ? "" : "Chỉ chọn được ở khung Ngày, Tuần, Tháng của cổ phiếu/ETF";
    }
    $("adj-label").textContent = active.adjusted ? "Điều chỉnh" : "Gốc";
    // Nút A sáng = "Cố định" (autoScale của thư viện, chế độ "auto"); tắt = "Tự động" (chế độ "fixed"), xem symbol.html.
    const fixed = active.scale === "auto";
    scaleBtn.setAttribute("aria-pressed", String(fixed));
    scaleBtn.title = fixed
      ? "Thang giá cố định: biểu đồ đứng yên theo chiều dọc, thang giá luôn vừa vùng đang xem. Bấm để chuyển sang tự động"
      : "Thang giá tự động: kéo biểu đồ lên xuống, sang ngang tự do, thang giá giữ nguyên. Bấm để cố định";
    scaleBtn.setAttribute("aria-label", scaleBtn.title);
    $("hist-note").textContent = active.note;
    syncForecast();
  }

  for (const b of resButtons) b.addEventListener("click", () => { if (b.dataset.res !== active.res) active.load(b.dataset.res); });
  for (const b of adjButtons) b.addEventListener("click", () => active.setRaw(b.dataset.adj === "0"));
  scaleBtn.addEventListener("click", () => active.setScaleMode(active.scale === "auto" ? "fixed" : "auto")); // "fixed" giữ đúng thang giá đang thấy
  $("view-reset").addEventListener("click", () => active.resetView());
  $("ind-picker-btn").addEventListener("click", () => active.indicators.openPicker());

  /* ---------- Dự phóng: chọn 5 / 10 / 15 / 20 / 26 phiên, số liệu ở thanh Thông tin bên phải ---------- */

  const aheadButtons = [...document.querySelectorAll("#ahead-group [data-ahead]")];
  for (const b of aheadButtons) {
    b.addEventListener("click", () => active.indicators.turn(FORECAST, Number(b.dataset.ahead) ? { ahead: Number(b.dataset.ahead) } : null));
  }
  // ⚙ cuối thanh: bảng cài đặt chia mục của dự phóng (ô đang chọn); đang tắt thì bật dự phóng 10 phiên trước.
  // ?.: server chạy không debug giữ bản symbol.html cũ (chưa có nút) tới khi khởi động lại, còn JS luôn là bản mới; thiếu nút
  // mà gọi thẳng thì lỗi dừng cả phần khởi tạo phía sau (thanh nhóm chỉ báo, nút Giá, Ichimoku).
  $("forecast-gear")?.addEventListener("click", () => active.indicators.settings(FORECAST, { ahead: 10 }));
  if (IndicatorGroups.offForecast()) $("forecast-drop").closest(".tb-pair").hidden = true; // admin tắt dự phóng của tài khoản (31/12/2026)

  /* Dự phóng đang bật ở ô `cell`, null khi tắt. Các đường Ichimoku của nhóm hay của người dùng không tính là dự phóng (31/12/2026). */
  const forecastOf = (cell) => {
    const found = cell && cell.indicators.find(FORECAST);
    return found && found.project ? found : null;
  };

  /* ---------- Các nhóm chỉ báo ---------- */

  const groups = ChartGroups.create({
    bar: $("study-groups"),
    label: $("group-label"),
    gear: $("group-gear"),
    chips: $("forecast-chips"),
    panel: $("study-set"),
    cell: () => active,
    cells: () => cells.filter((c) => c.tab && layout.slots.includes(c.tab)),
    /* Đồ thị của tab đang mở mà đang ẩn (không có ô): sửa thẳng bản lưu, mở ra là đúng như các ô khác. */
    stash(type, plots, visible) {
      for (const id of tabs.charts) if (!layout.slots.includes(id)) ChartIndicators.store.show(id, type, plots, visible);
    },
    /* Chữ người dùng gõ ("vcb", "HOSE:VCB") → mã đầy đủ. Chỉ nhận sàn mà biểu đồ này lấy được nến. */
    async resolve(text) {
      const typed = text.trim().toUpperCase();
      const symbol = typed.split(":").pop();
      if (!symbol) throw new Error("Gõ mã muốn so, ví dụ VCB.");
      const { items } = await api("search", { q: symbol });
      const found = items.find((it) => (it.ticker === typed || it.symbol === typed) && window.APP.historyExchanges.includes(it.exchange));
      if (!found) throw new Error(`Không có mã ${typed} trên HOSE, HNX, UPCOM.`);
      return found.ticker;
    },
  });

  let chartInfo = null; // số liệu vừa gửi thanh Thông tin
  let chartKey = "";

  function syncForecast() {
    groups.sync();
    const shown = forecastOf(active);
    const ahead = shown ? shown.params.ahead : 0;
    for (const b of aheadButtons) {
      const on = Number(b.dataset.ahead) === ahead; // số không có nút (đặt trong Cài đặt): không nút nào sáng
      b.classList.toggle("active", on);
      b.setAttribute("aria-pressed", String(on));
    }
    forecastBtn.classList.toggle("on", ahead > 0);
    forecastBtn.title = ahead ? `Dự phóng ${ahead} phiên tới` : "Dự phóng: đang tắt";
    forecastBtn.setAttribute("aria-label", forecastBtn.title);
    // Thanh Thông tin (stock-panel.js): mục Dự phóng và dòng nguồn nến. Giá realtime làm hàm này chạy liên tục (tới 4 lần
    // mỗi giây): chỉ báo tin khi chữ thật sự đổi, để thanh không vẽ lại vô ích và người đọc vẫn bôi đen, cuộn được.
    const detail = {
      ticker: active.ticker,
      frame: resButton(active.res)?.textContent.trim() || active.res,
      ahead,
      rows: shown ? shown.rows.map(({ label, text }) => ({ label, text })) : null,
      note: active.note,
    };
    const key = JSON.stringify(detail);
    if (key === chartKey) return;
    chartKey = key;
    chartInfo = detail;
    document.dispatchEvent(new CustomEvent("chartinfo", { detail }));
  }

  const remember = (key, on) => { try { localStorage.setItem(key, on ? "1" : "0"); } catch (_) { /* không nhớ được thì thôi */ } };
  const recall = (key) => { try { return localStorage.getItem(key); } catch (_) { return null; } };
  const FULL_KEY = "stockboard.chartFull";

  function syncZoom() {
    for (const cell of cells) {
      const button = cell.el.querySelector(".cell-zoom");
      button.setAttribute("aria-pressed", String(layout.zoom));
      button.title = layout.zoom ? "Thu ô về chỗ cũ (Esc)" : "Phóng to ô này";
      button.setAttribute("aria-label", button.title);
    }
  }

  /* ---------- Đổi mã ---------- */

  /* Tìm mã: sang tab của mã đó. Nút mắt xích đang tách thì chỉ ô đang chọn đổi mã, ví dụ để VNINDEX đứng cạnh.
   * Nút gạt "Liên kết mã" đang bật thì mọi đồ thị ở mọi tab cùng sang mã đó, tab đang mở vẫn là tab đang mở. */
  function openSymbol(next) {
    if (synced) syncAll(next);
    else if (layout.split && !layout.linked) active.setSymbol(next);
    else tabs.go(next);
  }

  /* ---------- Nút gạt "Liên kết mã": đồng bộ mã ở mọi tab ---------- */

  const SYNC_KEY = "stockboard.syncSymbols";
  const syncBox = $("sync-symbols");
  let synced = recall(SYNC_KEY) === "1";
  syncBox.checked = synced;

  function syncAll(next) {
    tabs.retick(next);
    arrange(); // ô đang hiện đổi mã ngay; đồ thị ở tab khác đổi khi mở tab đó
  }

  // Bật lên thì mọi tab theo ngay mã của ô đang chọn, như nút đồng bộ mã của TradingView.
  syncBox.addEventListener("change", () => {
    synced = syncBox.checked;
    remember(SYNC_KEY, synced);
    if (synced) syncAll(active.ticker);
    syncLink();
  });

  const linkBtn = $("link-btn");
  function syncLink() {
    linkBtn.hidden = !layout.split || synced; // đang liên kết mã thì mọi ô cùng mã, nút mắt xích không còn tác dụng
    linkBtn.setAttribute("aria-pressed", String(layout.linked));
    linkBtn.title = layout.linked
      ? "Đang nối: tìm mã thì mở cả bộ ô của mã đó ở tab riêng. Bấm để tách: tìm mã chỉ đổi ô đang chọn"
      : "Đang tách: tìm mã chỉ đổi ô đang chọn. Bấm để nối lại: tìm mã thì mở cả bộ ô ở tab riêng";
  }
  linkBtn.addEventListener("click", () => {
    layout.linked = !layout.linked;
    syncLink();
  });

  /* ---------- Địa chỉ trang ---------- */

  function tickerOf(path) {
    return decodeURIComponent(path.split("/symbol/")[1] || "").toUpperCase();
  }

  // Nút Lùi / Tiến của trình duyệt: về đúng mã, và đúng đồ thị của lúc đó nếu còn mở.
  addEventListener("popstate", (e) => {
    const next = tickerOf(location.pathname);
    const id = e.state && e.state.tab;
    if (synced) {
      if (tabs.has(id) && id !== tabs.current.id) tabs.select(id);
      syncAll(next);
    } else if (!tabs.has(id)) tabs.go(next);
    else if (id === tabs.current.id) active.setSymbol(next);
    else tabs.select(id, { ticker: next });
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

  // Chọn mã trong ô tìm thì không tải trang mới: toàn màn hình thì vẫn toàn màn hình.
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
    history.pushState({}, "", link.href);
    openSymbol(next);
  });

  // Gõ mã ngay trên biểu đồ (như TradingView): bấm vào biểu đồ rồi gõ chữ thì chữ vào ô tìm mã, danh sách hiện ra, Enter là sang mã đó
  // (ô tìm mã tự bắt Enter). Chỉ bắt đầu bằng chữ cái; đang ở ô nhập, hộp thoại, hay giữ Ctrl/Alt (phím tắt) thì để yên.
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing || !/^[a-z]$/i.test(e.key)) return;
    if (document.querySelector("dialog[open]")) return;
    if (e.target instanceof Element && e.target.closest("input, textarea, select, [contenteditable]:not([contenteditable=false])")) return;
    const input = searchBox.querySelector("input");
    chartMenu.close();
    e.preventDefault(); // chữ này do mình điền, trình duyệt không gõ thêm lần nữa
    input.focus();
    input.value = e.key;
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });

  // Đầu trang, bảng chỉ số và ghi chú nguồn giá bị che khi toàn màn hình: thanh Thông tin bên phải có đủ các số này.
  // Nút gạt sáng / tối cũng nằm trên thanh trên cùng: toàn màn hình thì mang lên cuối dải tab, vẫn là "phía trên cùng".
  const themeSwitch = $("theme-switch");

  function setFull(on) {
    if (on === isFull()) return;
    if (on) backTo = scrollY;
    card.classList.toggle("full", on);
    document.body.classList.toggle("chart-full", on);
    if (on) {
      card.querySelector(".chart-toolbar").prepend(searchBox);
      if (themeSwitch) card.querySelector(".chart-top").append(themeSwitch);
    } else {
      topbar.insertBefore(searchBox, searchHome);
      if (themeSwitch) topbar.append(themeSwitch);
    }
    fullBtn.setAttribute("aria-pressed", String(on));
    fullBtn.querySelector(".label").textContent = on ? "Thu nhỏ" : "Toàn màn hình";
    for (const cell of cells) if (cell.tab) cell.indicators.setFull(on || layout.split);
    if (!on) scrollTo(0, backTo);
  }

  /* Người dùng tự bấm: nhớ cho lần mở sau. */
  function chooseFull(on) {
    setFull(on);
    remember(FULL_KEY, on);
  }
  fullBtn.addEventListener("click", () => chooseFull(!isFull()));
  // Esc đóng hộp thoại, danh sách tìm mã hay nét đang vẽ trước, rồi bảng cài đặt nhóm, rồi thu ô đang phóng to; không còn gì thì mới thu nhỏ.
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || document.querySelector("dialog[open]")) return;
    if (chartMenu.close()) return;
    if (groups.close()) return;
    if (layout.zoom) {
      layout.setZoom(false);
      syncZoom();
    } else if (isFull()) {
      chooseFull(false);
    }
  });

  // Một lần, trước khi ô nào mở tab: tắt Ichimoku dự phóng ở các tab đã lưu khi nó còn bật sẵn. Bật lại sau đó thì giữ.
  if (recall(FORECAST_OFF) !== "1") {
    try { ChartIndicators.store.forget(FORECAST); } catch (_) { /* hết chỗ lưu: để nguyên */ }
    remember(FORECAST_OFF, true);
  }
  setFull(recall(FULL_KEY) !== "0"); // trước khi dựng ô: chỉ báo ở khung riêng khỏi phải dựng hai lần
  if (tabs.first) layout.choose(ChartLayout.START);
  if (tabs.current.ticker === window.APP.ticker) show(tabs.current);
  else if (synced) { tabs.retick(window.APP.ticker); show(tabs.current); } // mở trang của mã khác từ bảng giá: mọi tab theo mã đó
  else tabs.go(window.APP.ticker);
  addEventListener("pagehide", () => {
    for (const cell of cells) cell.keepView();
    ChartCell.saveViews();
  });

  /* Trợ lý AI (assistant.js) đọc ô đang chọn để dựng ngữ cảnh: mã, khung, loại giá, nến, số liệu dự phóng (kèm phần Tổng hợp) nếu đang bật. */
  window.ChartPage = {
    get active() { return active; },
    forecastRows: () => forecastOf(active)?.rows || [],
    outlookRows: () => forecastOf(active)?.card?.rows || [], // phần Tổng hợp của dự phóng
    get info() { return chartInfo; }, // thanh Thông tin nạp sau file này: đọc bản cuối, sau đó nghe sự kiện "chartinfo"
  };
})();
