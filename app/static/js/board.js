/* Trang Bảng giá, thị trường Việt Nam: bảng điện kiểu công ty chứng khoán (người dùng yêu cầu 01/01/2027).
 * Dữ liệu: /api/board (services/board.py) hỏi lại mỗi vài giây, chỉ nhận dòng vừa đổi; mã đang hiện trên màn hình còn nhận lệnh khớp
 * DNSE qua Realtime. Chỉ vẽ các dòng đang thấy (BoardCore.windowOf). Phần tính thuần ở board-core.js.
 * URL: ?view=VN30&sort=pct&order=desc&q=... ; mã ghim, cột ẩn, đơn vị giá, bảng xem gần nhất ở localStorage stockboard.board.*. */
(function () {
  const C = BoardCore;
  const ROW_HEIGHT = 26; // px, khớp --bd-row trong board.css
  const IDLE_POLL = 30; // giây: ngoài giờ giao dịch
  const TOP_POLL = 15;
  const MORE_MIN = 80; // px: bảng ngắn để thừa từ chừng này thì hiện khối Top bên dưới
  const MAX_PINS = 50;
  const MAX_LIVE = 45; // mã nhận lệnh khớp DNSE cùng lúc (Realtime.MAX_SYMBOLS là 50)
  const KEYS = { pins: "stockboard.board.pins", settings: "stockboard.board.settings", view: "stockboard.board.view" };
  const $ = (id) => document.getElementById(id);
  const frameBox = $("bd"), more = $("bd-more");
  const scroll = $("bd-scroll"), body = $("bd-rows"), head = $("bd-head"), tabs = $("bd-tabs");

  const load = (key, fallback) => { try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch (_) { return fallback; } };
  const save = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch (_) { /* không nhớ được thì thôi */ } };

  const num = (v) => (isNum(v) ? v.toLocaleString("vi-VN") : "");
  const price = (k) => ({ text: (r) => C.priceText(r[k], r, settings.unit), tone: (r) => C.tone(r[k], r), flash: true });
  const size = (k, p) => ({ text: (r) => num(r[k]), tone: (r) => C.tone(r[p], r), flash: true });
  const count = (k) => ({ text: (r) => num(r[k]) });
  const big = (k) => ({ text: (r) => (isNum(r[k]) ? (r[k] / 1e9).toLocaleString("vi-VN", { maximumFractionDigits: Math.abs(r[k]) < 1e10 ? 2 : 0 }).replace(/^-0$/, "0") : "") });
  const moved = (r) => C.tone(r.price, r);

  /* Cột: key (trường để sắp xếp), head, top (tiêu đề nhóm phía trên), part (phần bật tắt được trong ⚙), only / not (bảng nào có cột này). */
  const COLUMNS = [
    { key: "ceiling", head: "Trần", text: (r) => C.priceText(r.ceiling, r, settings.unit), tone: () => "ceil", cls: "shade" },
    { key: "floor", head: "Sàn", text: (r) => C.priceText(r.floor, r, settings.unit), tone: () => "floor", cls: "shade" },
    { key: "ref", head: "TC", title: "Giá tham chiếu", text: (r) => C.priceText(r.ref, r, settings.unit), tone: () => "flat", cls: "shade" },
    { key: "b3", top: "Bên mua", head: "Giá 3", part: "depth", not: "DEAL", ...price("b3") },
    { key: "bv3", top: "Bên mua", head: "KL 3", part: "depth", not: "DEAL", ...size("bv3", "b3") },
    { key: "b2", top: "Bên mua", head: "Giá 2", part: "depth", not: "DEAL", ...price("b2") },
    { key: "bv2", top: "Bên mua", head: "KL 2", part: "depth", not: "DEAL", ...size("bv2", "b2") },
    { key: "b1", top: "Bên mua", head: "Giá 1", not: "DEAL", ...price("b1") },
    { key: "bv1", top: "Bên mua", head: "KL 1", not: "DEAL", ...size("bv1", "b1") },
    { key: "price", top: "Khớp lệnh", head: "Giá", ...price("price"), cls: "shade strong", title: "Giá khớp; trong phiên ATO, ATC là giá dự kiến khớp" },
    { key: "last", top: "Khớp lệnh", head: "KL", not: "DEAL", title: "Khối lượng lệnh khớp gần nhất", ...size("last", "price"), cls: "shade" },
    { key: "change", top: "Khớp lệnh", head: "+/−", text: (r) => C.priceText(r.change, r, settings.unit, true), tone: moved, cls: "shade" },
    { key: "pct", top: "Khớp lệnh", head: "%", text: (r) => (isNum(r.pct) ? fmt.pct(r.pct) : ""), tone: moved, cls: "shade" },
    { key: "a1", top: "Bên bán", head: "Giá 1", not: "DEAL", ...price("a1") },
    { key: "av1", top: "Bên bán", head: "KL 1", not: "DEAL", ...size("av1", "a1") },
    { key: "a2", top: "Bên bán", head: "Giá 2", part: "depth", not: "DEAL", ...price("a2") },
    { key: "av2", top: "Bên bán", head: "KL 2", part: "depth", not: "DEAL", ...size("av2", "a2") },
    { key: "a3", top: "Bên bán", head: "Giá 3", part: "depth", not: "DEAL", ...price("a3") },
    { key: "av3", top: "Bên bán", head: "KL 3", part: "depth", not: "DEAL", ...size("av3", "a3") },
    { key: "deal_volume", top: "Thỏa thuận", head: "KL", only: "DEAL", ...count("deal_volume") },
    { key: "deal_value", top: "Thỏa thuận", head: "GT (tỷ)", only: "DEAL", ...big("deal_value"), cls: "strong" },
    { key: "volume", head: "Tổng KL", title: "Tổng khối lượng khớp lệnh trong phiên", ...count("volume"), flash: true, cls: "shade" },
    { key: "high", head: "Cao", part: "range", ...price("high"), flash: false, cls: "shade" },
    { key: "low", head: "Thấp", part: "range", ...price("low"), flash: false, cls: "shade" },
    { key: "fb", top: "ĐTNN", head: "Mua", title: "Khối lượng khối ngoại mua", part: "foreign", not: "DEAL", ...count("fb") },
    { key: "fs", top: "ĐTNN", head: "Bán", title: "Khối lượng khối ngoại bán", part: "foreign", not: "DEAL", ...count("fs") },
    { key: "fn", top: "ĐTNN", head: "Ròng (tỷ)", part: "net", not: "DEAL FUTURE BOND", title: "Giá trị khối ngoại mua ròng (mua trừ bán)", ...big("fn"), tone: (r) => changeClass(r.fn) },
    { key: "room", top: "ĐTNN", head: "Room", part: "room", not: "DEAL", title: "Số cổ phiếu khối ngoại còn được mua", ...count("room") },
    { key: "value", head: "GT (tỷ)", part: "value", title: "Giá trị khớp lệnh, không gồm thỏa thuận", ...big("value") },
    { key: "cap", head: "VH (tỷ)", title: "Vốn hóa = giá đang chạy × số cổ phiếu lưu hành", part: "cap", not: "CW FUTURE BOND ETF", ...big("cap") },
    { key: "group", head: "Ngành", part: "group", not: "BOND CW FUTURE", text: (r) => r.group || "", cls: "text muted" },
    { key: "group", head: "Thông tin", only: "CW FUTURE", text: (r) => r.group || "", cls: "text muted" },
  ];
  const PARTS = [["depth", "Bước giá 2 và 3"], ["range", "Cao, thấp"], ["foreign", "Khối ngoại mua, bán"], ["net", "Khối ngoại mua ròng"], ["room", "Room"], ["value", "Giá trị khớp"], ["cap", "Vốn hóa"], ["group", "Ngành"]];
  const DROP = ["group", "cap", "net", "room", "value", "range"]; // khung hẹp: bỏ cột theo thứ tự này

  const stored = load(KEYS.settings, {});
  const settings = {
    unit: stored.unit === "d" ? "d" : "k",
    fit: stored.fit !== false, // tự chỉnh cỡ chữ, bớt cột cho vừa bề ngang
    hidden: new Set((Array.isArray(stored.hidden) ? stored.hidden : []).filter((p) => PARTS.some(([id]) => id === p))),
  };
  let pins = load(KEYS.pins, []);
  pins = Array.isArray(pins) ? pins.filter((t) => typeof t === "string").slice(0, MAX_PINS) : [];

  const params = new URLSearchParams(location.search);
  const state = {
    view: params.get("view") || load(KEYS.view, null) || "VN30",
    sort: COLUMNS.some((c) => c.key === params.get("sort")) || params.get("sort") === "symbol" ? params.get("sort") : null,
    order: params.get("order") === "asc" ? "asc" : "desc",
    q: params.get("q") || "",
  };
  const rows = new Map(); // ticker -> dòng, theo thứ tự nguồn
  let shown = []; // dòng sau khi lọc, sắp xếp, ghim
  let since = 0, seq = 0, timer = 0, poll = 3, columns = [];
  const drawn = new Map(); // ticker -> <tr> đang có trong bảng
  const gap = () => { const tr = document.createElement("tr"); tr.className = "bd-gap"; tr.setAttribute("aria-hidden", "true"); tr.innerHTML = "<td></td>"; return tr; };
  const above = gap(), below = gap();

  // ---------- Đầu bảng ----------
  const narrow = matchMedia("(max-width: 720px)");
  narrow.addEventListener("change", () => { fit(true); layout(); draw(); });
  let dropped = [], widest = new Map(); // phần đang bị bỏ cho vừa khung; cột -> chữ dài nhất của nó trong cả bảng
  const pen = document.createElement("canvas").getContext("2d");
  const family = getComputedStyle(document.body).fontFamily;
  const wide = (text, weight = 500) => { pen.font = `${weight} 100px ${family}`; return pen.measureText(text.replace(/\d/g, "0")).width / 100; }; // bảng dùng chữ số rộng bằng nhau

  /* Chữ dài nhất mỗi cột, tính trên cả bảng chứ không chỉ các dòng đang thấy: cuộn thì cột không được co giãn. Trả true nếu có cột dài thêm. */
  function measure(list) {
    let grew = false;
    for (const c of COLUMNS) {
      if (c.part === "group" || (c.only && !c.only.split(" ").includes(state.view))) continue;
      let text = widest.get(c) || "";
      for (const r of list) { const t = c.text(r); if (t.length > text.length) { text = t; grew = true; } }
      widest.set(c, text);
    }
    return grew;
  }

  /* Chọn cột, cỡ chữ cho vừa bề ngang khung rồi vẽ lại đầu bảng nếu có gì đổi. */
  let fitted = "";
  function fit(force) {
    const all = COLUMNS.filter(visible);
    const cols = all.map((c) => ({
      part: c.part, head: wide(c.head, 600) + 0.2 + (state.sort === c.key ? 0.8 : 0), extra: c.key === "pct" ? 40 : 0, // 40: hai nút + và −
      text: c.part === "group" ? 7.5 : Math.min(wide(widest.get(c) || "", /strong/.test(c.cls) ? 600 : 500), 24),
    }));
    const symbol = Math.max(2.4, ...[...rows.values()].map((r) => wide(r.symbol, 600)));
    const lead = (font) => Math.ceil(50 + symbol * font); // 50: nút ghim, sao, lề
    const got = C.fitColumns(cols, scroll.clientWidth, lead, DROP, settings.fit && !narrow.matches);
    const sign = JSON.stringify([got, scroll.clientWidth, lead(got.font)]);
    if (!force && sign === fitted) return;
    dropped = got.dropped;
    const table = $("bd-table"), total = got.widths.reduce((a, b) => a + b, lead(got.font));
    table.style.setProperty("--bd-font", `${got.font}px`);
    table.style.setProperty("--bd-pad", `${got.pad}px`);
    table.style.width = `${Math.max(total, scroll.clientWidth)}px`;
    renderHead();
    fitted = sign; // sau renderHead: hàm đó xóa dấu này
    const px = new Map(all.filter((c) => !dropped.includes(c.part)).map((c, i) => [c, got.widths[i]]));
    $("bd-cols").innerHTML = `<col style="width:${lead(got.font)}px">` + columns.map((c) => `<col style="width:${px.get(c)}px">`).join("");
    for (const box of panel.querySelectorAll("[data-part]")) box.parentNode.classList.toggle("bd-dropped", dropped.includes(box.dataset.part) && box.checked);
  }
  const visible = (c) => !(c.part && settings.hidden.has(c.part)) && !(c.only && !c.only.split(" ").includes(state.view)) && !(c.not && c.not.split(" ").includes(state.view));
  const sortMark = (key) => (state.sort === key ? ` aria-sort="${state.order === "asc" ? "ascending" : "descending"}"` : "");

  function th(c, span) {
    const arrow = state.sort === c.key ? `<i>${state.order === "asc" ? "↑" : "↓"}</i>` : "";
    const label = `<button type="button" class="bd-sort" data-sort="${c.key}" title="${esc((c.title ? c.title + ". " : "") + "Bấm để sắp xếp")}">${esc(c.head)}${arrow}</button>`;
    const on = (order) => String(state.sort === "pct" && state.order === order);
    const gain = c.key !== "pct" ? label : `<span class="bd-gain"><button type="button" data-gain="desc" aria-pressed="${on("desc")}" title="Tăng nhiều nhất lên đầu" aria-label="Sắp xếp tăng nhiều nhất lên đầu">+</button>${label}<button type="button" data-gain="asc" aria-pressed="${on("asc")}" title="Giảm nhiều nhất lên đầu" aria-label="Sắp xếp giảm nhiều nhất lên đầu">−</button></span>`;
    return `<th scope="col" class="${c.cls || ""}"${span ? ' rowspan="2"' : ""}${sortMark(c.key)}>${gain}</th>`;
  }

  function renderHead() {
    columns = COLUMNS.filter((c) => visible(c) && !dropped.includes(c.part));
    if (narrow.matches) { // điện thoại: giá khớp, % phải thấy ngay cạnh tên mã, không để trần, sàn, bên mua đẩy ra ngoài
      const first = (c) => c.key === "price" || c.key === "pct" || c.key === "change";
      const lead = ["price", "pct", "change"].map((k) => columns.find((c) => c.key === k));
      columns = [...lead, ...columns.filter((c) => !first(c) && c.key !== "last"), ...columns.filter((c) => c.key === "last")];
    }
    let first = `<th scope="col" rowspan="2" class="bd-code"${sortMark("symbol")}><button type="button" class="bd-sort" data-sort="symbol" title="Bấm để sắp xếp">Mã${state.sort === "symbol" ? `<i>${state.order === "asc" ? "↑" : "↓"}</i>` : ""}</button></th>`;
    let second = "";
    columns.forEach((c, i) => {
      if (!c.top) return void (first += th(c, true));
      second += th(c, false);
      if (i && columns[i - 1].top === c.top) return;
      let n = 1;
      while (columns[i + n]?.top === c.top) n++;
      first += `<th scope="colgroup" class="bd-top-head" colspan="${n}">${c.top}</th>`;
    });
    head.innerHTML = `<tr>${first}</tr><tr>${second}</tr>`;
    for (const g of [above, below]) g.firstChild.colSpan = columns.length + 1;
    fitted = ""; // ai gọi thẳng hàm này thì lần fit() sau phải tính lại
    drawn.clear(); // đổi cột: dựng lại mọi dòng
    body.replaceChildren();
  }

  // ---------- Dòng ----------
  const PIN = `<svg viewBox="0 0 24 24" width="13" height="13" aria-hidden="true"><path d="M9 3h6l-1 6 4 4v2h-5l-1 6-1-6H6v-2l4-4z"/></svg>`;
  const CHARTED = new Set(["stock", "etf", "fund"]); // trang biểu đồ chỉ có các loại này; danh mục theo dõi dùng chung với trang đó

  function buildRow(r) {
    const tr = document.createElement("tr");
    tr.dataset.ticker = r.ticker;
    const charted = CHARTED.has(r.kind);
    const code = charted
      ? `<a class="sym" href="/symbol/${encodeURIComponent(r.ticker)}" target="_blank" rel="noopener">${esc(r.symbol)}</a>`
      : `<span class="sym">${esc(r.symbol)}</span>`;
    tr.innerHTML = `<th scope="row" class="bd-code" title="${esc(r.name)}"><span class="bd-code-in"><button type="button" class="bd-pin" data-pin="${esc(r.ticker)}">${PIN}</button>${charted ? Watchlist.star(r.ticker) : '<span class="bd-nostar"></span>'}${code}</span></th>`
      + columns.map((c) => `<td data-f="${c.key}"></td>`).join("");
    return tr;
  }

  function paintRow(tr, r, flash) {
    if (tr._row === r) return;
    const before = tr._row;
    tr._row = r;
    tr.querySelector(".sym").className = `sym ${moved(r)}`;
    tr.classList.toggle("expected", !!r.expected);
    columns.forEach((c, i) => {
      const td = tr.cells[i + 1];
      const text = c.text(r), cls = `${c.cls || ""} ${c.tone ? c.tone(r) : ""}`.trim();
      const changed = td.textContent !== text;
      if (changed) td.textContent = text;
      if (changed || td._cls !== cls) { td.className = cls; td._cls = cls; }
      if (changed && flash && before && c.flash && isNum(before[c.key]) && isNum(r[c.key])) flashCell(td, Math.sign(r[c.key] - before[c.key]));
    });
  }

  function paintPins(tr) {
    const b = tr.querySelector(".bd-pin"), on = pins.includes(tr.dataset.ticker);
    if (b.getAttribute("aria-pressed") === String(on)) return;
    b.setAttribute("aria-pressed", String(on));
    b.title = on ? "Bỏ ghim" : "Ghim lên đầu bảng";
    b.setAttribute("aria-label", `${b.title} ${tr.dataset.ticker.split(":")[1]}`);
  }

  /* Vẽ các dòng đang thấy. Dòng giữ nguyên thẻ <tr> theo mã nên chỉ ô đổi số mới bị sửa và nháy. */
  function draw(flash = false) {
    if (!shown.length) {
      drawn.clear();
      body.innerHTML = `<tr class="bd-none"><td colspan="${columns.length + 1}">${esc(emptyText())}</td></tr>`;
      watchLive([]);
      return;
    }
    const [from, to] = C.windowOf(scroll.scrollTop, scroll.clientHeight, ROW_HEIGHT, shown.length);
    const part = shown.slice(from, to);
    const keep = new Set(part.map((r) => r.ticker));
    for (const [t, tr] of drawn) if (!keep.has(t)) { tr.remove(); drawn.delete(t); }
    above.firstChild.style.height = `${from * ROW_HEIGHT}px`;
    below.firstChild.style.height = `${(shown.length - to) * ROW_HEIGHT}px`;
    if (above.parentNode !== body) body.replaceChildren(above, below);
    let at = above;
    for (const r of part) {
      let tr = drawn.get(r.ticker);
      if (!tr) drawn.set(r.ticker, (tr = buildRow(r)));
      if (at.nextSibling !== tr) at.after(tr);
      paintRow(tr, r, flash);
      paintPins(tr);
      tr.classList.toggle("pinned", pins.includes(r.ticker));
      at = tr;
    }
    const top = Math.floor(scroll.scrollTop / ROW_HEIGHT);
    watchLive(shown.slice(top, top + MAX_LIVE));
  }

  function emptyText() {
    if (!since) return "Đang tải…";
    if (state.q) return "Không có mã khớp";
    if (state.view === "LIST") return "Danh mục chưa có mã nào của sàn Việt Nam. Bấm ngôi sao cạnh mã ở bảng khác để thêm vào.";
    return state.view === "DEAL" ? "Chưa có giao dịch thỏa thuận trong phiên" : "Không có dữ liệu";
  }

  function rearrange(flash) {
    shown = C.arrange([...rows.values()], { q: state.q, sort: state.sort, order: state.order, pins });
    $("bd-count").textContent = since ? `${shown.length.toLocaleString("vi-VN")} mã` : "";
    layout();
    draw(flash);
  }

  // ---------- Vừa khung theo chiều dọc ----------
  /* Bảng dài thì chiếm hết chỗ và tự cuộn; bảng ngắn thì chỉ cao bằng các dòng của nó, phần thừa dành cho khối Top. */
  function layout() {
    if (narrow.matches) { scroll.style.flex = ""; return showMore(0); }
    const space = frameBox.getBoundingClientRect().bottom - scroll.getBoundingClientRect().top;
    const need = head.offsetHeight + Math.max(shown.length, 1) * ROW_HEIGHT + 4; // 4: viền và làm tròn
    const left = since && shown.length ? space - need - 8 : 0;
    scroll.style.flex = left >= MORE_MIN ? `0 0 ${need}px` : "";
    showMore(left >= MORE_MIN ? left : 0);
  }

  let tops = null, topTimer = 0, topRows = 0;
  function showMore(height) {
    const was = more.hidden;
    more.hidden = !height;
    topRows = Math.max(0, Math.floor((height - 34) / 22));
    if (!height) return clearTimeout(topTimer);
    if (was) loadTops();
    else drawTops();
  }
  function drawTops() {
    if (!tops || more.hidden) return;
    const html = tops.lists.map((l) => `<section class="bd-top-list"><h3>${esc(l.name)} <small class="muted">${l.key[0] === "f" ? "ròng, tỷ" : "GT, tỷ"}</small></h3>${l.rows.slice(0, topRows).map((r) => {
      const c = C.tone(r.price, r);
      return `<a href="/symbol/${encodeURIComponent(r.ticker)}" target="_blank" rel="noopener"><b class="${c}">${esc(r.symbol)}</b><span class="${c}">${C.priceText(r.price, r, settings.unit)}</span><span class="${c}">${isNum(r.pct) ? fmt.pct(r.pct) : ""}</span><span>${(r.value / 1e9).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}</span></a>`;
    }).join("") || '<p class="muted">Chưa có</p>'}</section>`).join("");
    if (more.innerHTML !== html) more.innerHTML = html;
  }
  async function loadTops() {
    clearTimeout(topTimer);
    let wait = TOP_POLL;
    try { tops = await api("board/top"); drawTops(); if (!tops.trading) wait = 60; } catch (_) { /* giữ số lần trước; bảng chính báo lỗi nguồn rồi */ }
    clearTimeout(topTimer);
    if (!more.hidden) topTimer = setTimeout(() => { if (!document.hidden) loadTops(); }, wait * 1000);
  }

  // ---------- Lệnh khớp DNSE ----------
  let live = "";
  function watchLive(list) {
    // Lô lẻ khớp giá riêng, không lấy giá lô chẵn đè lên
    const tickers = state.view === "ODD" ? [] : list.filter((r) => CHARTED.has(r.kind)).map((r) => r.ticker);
    if (tickers.join() === live) return;
    live = tickers.join();
    Realtime.watch(tickers, "page", 1500); // cuộn liên tục thì chờ dừng hẳn mới mở lại luồng
  }
  let dirty = false;
  Realtime.onQuote((q) => {
    const row = rows.get(q.ticker);
    if (!row || state.view === "ODD") return;
    const next = C.withQuote(row, q);
    if (next === row) return;
    rows.set(q.ticker, next);
    if (dirty) return;
    dirty = true; // nhiều lệnh về cùng lúc: vẽ một lần mỗi khung hình
    requestAnimationFrame(() => { dirty = false; rearrange(true); });
  });

  // ---------- Lấy số liệu ----------
  const request = () => ({ view: state.view, symbols: state.view === "LIST" ? Watchlist.active.tickers.filter((t) => /^(HOSE|UPCOM|HNX):/.test(t)).join(",") : "" });

  /* Dòng ngắn trên thanh công cụ; đủ chữ (ngày, nguồn, lý do dùng dự phòng) ở title, riêng cảnh báo thì hiện ra luôn. */
  const clock = (ms) => new Date(ms).toLocaleTimeString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" });
  function shortStatus(d) {
    const warn = d.stale ? "Lỗi nguồn, số cũ" : d.fallback ? "Dự phòng" : "";
    return `<span class="${warn ? "" : "bd-phase"}">${warn || esc(d.phase)} · </span>${esc(d.source)} ${d.time ? clock(d.time) : ""}`;
  }
  function statusText(d) {
    const parts = [];
    if (d.session) parts.push(`Phiên ${d.session.split("-").reverse().join("/")}`);
    parts.push(d.phase);
    if (d.source) parts.push(`Nguồn ${d.source}`);
    if (d.time) parts.push(`cập nhật ${clock(d.time)}`);
    if (d.fallback) parts.push(d.fallback);
    if (d.stale) parts.push(`đang lỗi nguồn, giữ số lần trước (${d.stale})`);
    parts.push("Chỉ để tham khảo, không phải khuyến nghị đầu tư");
    return parts.join(" · ");
  }

  async function refresh() {
    clearTimeout(timer);
    const mine = ++seq;
    let wait = poll;
    try {
      const d = await api("board", { ...request(), since });
      if (mine !== seq) return; // đã đổi bảng
      const first = !since;
      since = d.seq;
      if (d.full) rows.clear();
      const came = d.rows.map((values) => C.toRow(d.fields, values));
      if (first) widest = new Map();
      for (const r of came) {
        rows.set(r.ticker, state.view === "ODD" ? r : C.withQuote(r, Realtime.get(r.ticker)));
      }
      showError("");
      if (measure(came) || d.full) fit();
      $("status").innerHTML = shortStatus(d);
      $("status").title = statusText(d);
      $("status").classList.toggle("bd-live", d.trading);
      $("status").classList.toggle("bd-warn", !!(d.fallback || d.stale));
      if (first || d.full || d.rows.length) rearrange(!first);
      if (!d.trading) wait = IDLE_POLL;
    } catch (e) {
      if (mine !== seq) return;
      showError(e.message);
      $("status").textContent = "Lỗi tải dữ liệu";
      if (!since) { body.replaceChildren(); drawn.clear(); }
      wait = Math.max(poll, 10);
    }
    timer = setTimeout(tick, wait * 1000);
  }
  // Tab đang ẩn thì thôi hỏi; hiện lại thì hỏi ngay
  function tick() { if (!document.hidden) refresh(); }
  document.addEventListener("visibilitychange", () => { if (!document.hidden) { refresh(); loadIndexes(); if (!more.hidden) loadTops(); } });

  // ---------- Chọn bảng ----------
  const selects = { "bd-list": "Danh mục của tôi", "bd-basket": "Rổ khác", "bd-sector": "CP ngành" };
  function fillLists() {
    const lists = Watchlist.lists;
    $("bd-list").innerHTML = `<option value="" hidden>${selects["bd-list"]}</option>` + lists.map((l) => `<option value="${esc(l.id)}">${esc(l.name)} (${l.tickers.length})</option>`).join("");
    markTabs();
  }

  function markTabs() {
    for (const b of tabs.querySelectorAll("[data-view]")) b.setAttribute("aria-pressed", String(b.dataset.view === state.view));
    $("bd-list").value = state.view === "LIST" ? Watchlist.active.id : "";
    for (const id of ["bd-basket", "bd-sector"]) {
      const el = $(id);
      el.value = [...el.options].some((o) => o.value === state.view) ? state.view : "";
    }
    for (const id of Object.keys(selects)) $(id).classList.toggle("on", !!$(id).value);
  }

  function syncUrl() {
    const p = new URLSearchParams({ view: state.view });
    if (state.sort) { p.set("sort", state.sort); p.set("order", state.order); }
    if (state.q) p.set("q", state.q);
    history.replaceState(null, "", "?" + p);
    const ask = request();
    $("bd-export").href = "/api/board/export?" + new URLSearchParams(ask.symbols ? ask : { view: ask.view });
  }

  function open(view) {
    state.view = view;
    save(KEYS.view, view);
    if (!COLUMNS.some((c) => c.key === state.sort && visible(c)) && state.sort !== "symbol") state.sort = null;
    since = 0;
    rows.clear();
    shown = [];
    scroll.scrollTop = 0;
    $("status").textContent = "Đang tải…";
    $("bd-count").textContent = "";
    markTabs();
    syncUrl();
    widest = new Map();
    fit(true);
    draw();
    refresh();
  }

  tabs.addEventListener("click", (e) => { const b = e.target.closest("[data-view]"); if (b) open(b.dataset.view); });
  $("bd-list").addEventListener("change", (e) => { Watchlist.select(e.target.value); open("LIST"); });
  $("bd-basket").addEventListener("change", (e) => open(e.target.value));
  $("bd-sector").addEventListener("change", (e) => open(e.target.value));
  addEventListener(Watchlist.CHANGE, () => { fillLists(); if (state.view === "LIST") { since = 0; syncUrl(); refresh(); } });

  async function loadViews() {
    const option = (v, n) => `<option value="${esc(v)}">${esc(n)}</option>`;
    try {
      const d = await api("board/views");
      poll = d.poll;
      $("bd-basket").innerHTML = `<option value="" hidden>${selects["bd-basket"]}</option>` + d.baskets.filter((b) => b.id !== "VN30").map((b) => option(b.id, b.name)).join("");
      $("bd-sector").innerHTML = `<option value="" hidden>${selects["bd-sector"]}</option>` + d.sectors.map((s) => option("NGANH:" + s.name, `${s.name} (${s.count})`)).join("");
    } catch (_) { /* hai ô chọn để trống, các bảng khác vẫn mở được */ }
    markTabs();
  }

  // ---------- Sắp xếp, lọc, ghim ----------
  head.addEventListener("click", (e) => {
    const gain = e.target.closest("[data-gain]"), key = e.target.closest("[data-sort]");
    if (!gain && !key) return;
    const text = key && (key.dataset.sort === "symbol" || key.dataset.sort === "group");
    Object.assign(state, gain ? C.gainSort(state, gain.dataset.gain) : C.nextSort(state, key.dataset.sort, text));
    const focus = gain ? `[data-gain="${gain.dataset.gain}"]` : `[data-sort="${key.dataset.sort}"]`;
    scroll.scrollTop = 0;
    fit(true);
    rearrange(false);
    syncUrl();
    head.querySelector(focus)?.focus({ preventScroll: true });
  });
  $("bd-filter").value = state.q;
  $("bd-filter").addEventListener("input", debounce(() => {
    state.q = $("bd-filter").value.trim();
    scroll.scrollTop = 0;
    rearrange(false);
    syncUrl();
  }, 150));

  Watchlist.bind(body);
  body.addEventListener("click", (e) => {
    const pin = e.target.closest("[data-pin]");
    if (pin) {
      const t = pin.dataset.pin;
      if (pins.includes(t)) pins = pins.filter((x) => x !== t);
      else if (pins.length >= MAX_PINS) return void alert(`Ghim tối đa ${MAX_PINS} mã.`);
      else pins = [...pins, t];
      save(KEYS.pins, pins);
      return rearrange(false);
    }
    if (e.target.closest("a, button")) return;
    const link = e.target.closest("tr[data-ticker]")?.querySelector("a.sym");
    if (link) window.open(link.href, "_blank", "noopener"); // bảng giá giữ nguyên ở tab này
  });

  let frame = 0;
  scroll.addEventListener("scroll", () => { if (!frame) frame = requestAnimationFrame(() => { frame = 0; if (shown.length) draw(); }); }, { passive: true });
  // Đổi cỡ cửa sổ, ẩn hiện danh mục trái: chọn lại cột, cỡ chữ, chỗ cho khối Top. Theo dõi khung ngoài, không theo bảng (layout đổi cỡ bảng)
  new ResizeObserver(() => { fit(); layout(); draw(); }).observe(frameBox);
  $("bd-top").addEventListener("click", () => scroll.scrollTo({ top: 0, left: 0 }));

  // ---------- ⚙ ----------
  const panel = $("bd-settings"), gear = $("bd-gear");
  panel.innerHTML = `<fieldset><legend>Giá hiện theo</legend>
      <label><input type="radio" name="bd-unit" value="k"> Nghìn đồng (18,95)</label>
      <label><input type="radio" name="bd-unit" value="d"> Đồng (18.950)</label></fieldset>
    <fieldset><legend>Cột</legend>
      <label title="Tự thu nhỏ chữ, bớt cột ít dùng để không phải kéo ngang"><input type="checkbox" id="bd-fit"> Tự vừa khung màn hình</label>${PARTS.map(([id, name]) => `<label><input type="checkbox" data-part="${id}"> ${name}</label>`).join("")}</fieldset>`;
  panel.querySelector(`[value="${settings.unit}"]`).checked = true;
  $("bd-fit").checked = settings.fit;
  for (const box of panel.querySelectorAll("[data-part]")) box.checked = !settings.hidden.has(box.dataset.part);
  function toggle(show) { panel.hidden = !show; gear.setAttribute("aria-expanded", String(show)); }
  gear.addEventListener("click", () => toggle(panel.hidden));
  document.addEventListener("pointerdown", (e) => { if (!panel.hidden && !panel.contains(e.target) && !gear.contains(e.target)) toggle(false); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !panel.hidden) { toggle(false); gear.focus(); } });
  panel.addEventListener("change", (e) => {
    if (e.target.dataset.part) settings.hidden[e.target.checked ? "delete" : "add"](e.target.dataset.part);
    else if (e.target.id === "bd-fit") settings.fit = e.target.checked;
    else settings.unit = e.target.value;
    save(KEYS.settings, { unit: settings.unit, fit: settings.fit, hidden: [...settings.hidden] });
    widest = new Map();
    measure([...rows.values()]);
    fit(true);
    draw();
  });

  // ---------- Dải chỉ số ----------
  function spark(it) {
    const pts = it.points || [];
    if (pts.length < 2 || !isNum(it.ref)) return `<svg viewBox="0 0 200 56" aria-hidden="true"></svg>`;
    // Trục ngang theo giờ giao dịch 9:00–15:00, bỏ giờ nghỉ trưa, nên đang giữa phiên thì đường dừng giữa chừng
    const close = pts.map((p) => p[1]);
    const lo = Math.min(it.ref, ...close), hi = Math.max(it.ref, ...close), vmax = Math.max(1, ...pts.map((p) => p[2] || 0));
    const x = (p) => (C.tradingMinute(p[0]) / C.DAY_MINUTES * 196 + 2).toFixed(1), y = (v) => (3 + (hi - v) / (hi - lo || 1) * 40).toFixed(1);
    const bars = pts.map((p) => `<path d="M${x(p)} 56V${(56 - (p[2] || 0) / vmax * 11).toFixed(1)}"/>`).join("");
    return `<svg viewBox="0 0 200 56" preserveAspectRatio="none" aria-hidden="true"><g class="vol">${bars}</g><path class="ref" d="M0 ${y(it.ref)}H200"/><polyline class="line ${changeClass(it.change)}" points="${pts.map((p) => `${x(p)},${y(p[1])}`).join(" ")}"/></svg>`;
  }

  const n2 = (v) => (isNum(v) ? v.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "—");
  const ty = (v, digits = 1) => (isNum(v) ? `${(v / 1e9).toLocaleString("vi-VN", { maximumFractionDigits: digits })} tỷ` : "—");
  const breadth = (it) => {
    const side = (v) => (v ? ` (${v})` : "");
    return `<span class="bd-index-line"><span class="up" title="Số mã tăng (trần)">↑ ${it.up}${side(it.ceil)}</span><span class="flat" title="Đứng giá">■ ${it.flat}</span><span class="down" title="Số mã giảm (sàn)">↓ ${it.down}${side(it.floor)}</span></span>`;
  };

  function indexCard(it) {
    const c = changeClass(it.change);
    return `<a class="bd-index" href="/symbol/${encodeURIComponent(it.ticker)}" target="_blank" rel="noopener" title="Mở biểu đồ ${esc(it.name)}"><span class="bd-index-text">
      <span class="bd-index-line"><b>${esc(it.name)}</b><span class="${c}"><b>${n2(it.close)}</b> ${it.change > 0 ? "+" : ""}${n2(it.change)} (${fmt.pct(it.pct)})</span></span>
      <span class="bd-index-line" title="Gồm cả thỏa thuận"><span>${num(it.volume)} CP</span><span>${ty(it.value)}</span></span>
      ${breadth(it)}</span>${spark(it)}</a>`;
  }

  /* Hai ô cuối dải: cả thị trường (HOSE + UPCOM), và ba số hay xem cạnh bảng điện. */
  function marketCards(d) {
    const t = d.total, b = d.basis, all = t.up + t.flat + t.down || 1;
    const part = (k) => `<i class="${k}" style="flex-grow:${t[k] / all}"></i>`;
    const line = (name, value, cls = "", title = "") => `<span class="bd-index-line" title="${title}"><span class="muted">${name}</span><span class="${cls}">${value}</span></span>`;
    return `<div class="bd-index" title="HOSE + UPCOM, giá trị gồm cả thỏa thuận"><span class="bd-index-text">
        <span class="bd-index-line"><b>Toàn thị trường</b><b>${ty(t.value)}</b></span><span class="bd-breadth">${part("up")}${part("flat")}${part("down")}</span>${breadth(t)}</span></div>
      <div class="bd-index"><span class="bd-index-text">${line("NN ròng", (t.foreign > 0 ? "+" : "") + ty(t.foreign), changeClass(t.foreign), "Khối ngoại mua trừ bán, toàn thị trường")}${line("Thỏa thuận", ty(t.deal))}${
      line("VN30F1M", b?.future ? `${n2(b.future)} <small class="${changeClass(b.basis)}">(${b.basis > 0 ? "+" : ""}${n2(b.basis)})</small>` : "—", "", "Trong ngoặc: chênh với VN30 (basis)")}</span></div>`;
  }

  async function loadIndexes() {
    clearTimeout(loadIndexes.timer);
    let wait = 15;
    const box = $("bd-indexes");
    try {
      const d = await api("board/indexes");
      wait = d.poll;
      const html = d.items.map(indexCard).join("") + marketCards(d);
      if (box._html !== html) box.innerHTML = box._html = html;
      box.title = d.fallback || "";
      box.classList.toggle("bd-warned", !!d.fallback);
    } catch (_) { /* giữ số lần trước */ }
    const none = !box.children.length;
    if (box.hidden !== none) { box.hidden = none; layout(); }
    loadIndexes.timer = setTimeout(() => { if (!document.hidden) loadIndexes(); }, wait * 1000);
  }

  fillLists();
  if (!/^(VN\w+|HOSE|UPCOM|ETF|CW|ODD|FUTURE|BOND|DEAL|LIST|NGANH:.+)$/.test(state.view)) state.view = "VN30";
  open(state.view);
  loadViews();
  loadIndexes();
})();
