/* Trang bảng giá: chọn thị trường, lọc, sắp xếp, phân trang, tự làm mới */

(function () {
  const PAGE_SIZE = 25;
  const REALTIME_DELAY = 1500; // mili giây: ngừng bấm chừng này mới mở lại luồng realtime (xem Realtime.watch)
  const params = new URLSearchParams(location.search);

  const state = {
    market: params.get("market") || window.APP.defaultMarket,
    sort: params.get("sort") || "market_cap",
    order: params.get("order") || "desc",
    page: Math.max(1, parseInt(params.get("page"), 10) || 1),
    q: params.get("q") || "",
    total: 0,
  };

  const $ = (id) => document.getElementById(id);
  const symbolUrl = (t) => "/symbol/" + encodeURIComponent(t);
  const marketEl = $("market");
  const filterEl = $("filter");
  const rowsEl = $("rows");
  const statusEl = $("status");
  let seq = 0;

  function syncUrl() {
    const p = new URLSearchParams({ market: state.market, sort: state.sort, order: state.order, page: state.page });
    if (state.q) p.set("q", state.q);
    history.replaceState(null, "", "?" + p);
  }

  function renderHead() {
    document.querySelectorAll("th[data-sort]").forEach((th) => {
      const active = th.dataset.sort === state.sort;
      th.classList.toggle("sorted", active);
      th.classList.toggle("asc", active && state.order === "asc");
    });
  }

  // Mã đang có trên bảng: ticker -> dòng của bảng (để biết đơn vị tiền khi giá realtime về).
  const shown = new Map();

  // Màu một mức giá bất kỳ (cao, thấp) theo trần, sàn, tham chiếu của mã, như bảng điện.
  const toneOf = (v, r) => (isNum(v) && isNum(r.ref) ? Realtime.colorClass({ price: v, ceiling: r.ceiling, floor: r.floor, change: v - r.ref }) : "");

  function renderRows(items) {
    $("grid").classList.toggle("vn-board", state.market === "vietnam" && items.some((r) => isNum(r.ref)));
    shown.clear();
    items.forEach((r) => shown.set(r.ticker, r));
    Realtime.watch(items.map((r) => r.ticker), "page", REALTIME_DELAY);
    if (!items.length) {
      rowsEl.innerHTML = `<tr><td class="empty" colspan="15">Không có dữ liệu</td></tr>`;
      return;
    }
    rowsEl.innerHTML = items
      .map((row) => {
        // Bảng tự làm mới bằng số VNDirect / TradingView (chậm hơn lệnh khớp): giữ giá realtime đã nhận.
        const r = Realtime.overlay(row);
        const live = !!Realtime.get(r.ticker);
        const cls = Realtime.colorClass(r); // thị trường khác không có trần, sàn thì thành tăng / giảm
        const vn = (v, c = "", f = "") => `<td class="num vn ${c}"${f && ` data-f="${f}"`}>${fmt.price(v, r.currency)}</td>`;
        return `<tr data-ticker="${esc(r.ticker)}">
          <td class="star-col">${Watchlist.star(r.ticker)}</td>
          <td><a class="sym sym-link" href="${symbolUrl(r.ticker)}" target="_blank" rel="noopener" title="Mở biểu đồ ${esc(r.symbol)} ở tab mới">${esc(r.symbol)}</a><div class="desc">${esc(r.description)}</div></td>
          ${vn(r.ref, "flat")}${vn(r.ceiling, "ceil")}${vn(r.floor, "floor")}
          <td class="num ${live || isNum(r.ref) ? cls : ""}" data-f="price" data-price="${isNum(r.price) ? r.price : ""}">${fmt.price(r.price, r.currency)}</td>
          <td class="num ${cls}" data-f="pct">${fmt.pct(r.change_pct)}</td>
          <td class="num ${cls}" data-f="chg">${fmt.signed(r.change, r.currency)}</td>
          <td class="num" data-f="vol">${fmt.compact(r.volume)}</td>
          <td class="num vn">${fmt.compact(r.value)}</td>${vn(r.high, toneOf(r.high, r))}${vn(r.low, toneOf(r.low, r))}
          <td class="num">${fmt.compact(r.market_cap)}</td>
          <td>${esc(r.exchange)}</td>
          <td class="muted board-group">${esc(r.group || r.sector || "—")}</td>
        </tr>`;
      })
      .join("");
  }

  function applyQuote(q) {
    const row = shown.get(q.ticker);
    const tr = row && rowsEl.querySelector(`tr[data-ticker="${CSS.escape(q.ticker)}"]`);
    if (!tr) return;
    const r = Realtime.overlay(row);
    const cell = (f) => tr.querySelector(`[data-f="${f}"]`);
    const priceEl = cell("price");
    const oldText = priceEl.textContent;
    const cls = Realtime.colorClass(r);
    priceEl.textContent = fmt.price(r.price, r.currency);
    cell("pct").textContent = fmt.pct(r.change_pct);
    cell("chg").textContent = fmt.signed(r.change, r.currency);
    cell("vol").textContent = fmt.compact(r.volume);
    for (const f of ["price", "pct", "chg"]) {
      cell(f).classList.remove("up", "down", "flat", "ceil", "floor");
      cell(f).classList.add(cls);
    }
    const prev = priceEl.dataset.price === "" ? NaN : Number(priceEl.dataset.price);
    if (priceEl.textContent !== oldText && isNum(prev)) flashCell(priceEl, Math.sign(r.price - prev));
    priceEl.dataset.price = isNum(r.price) ? r.price : "";
  }

  Realtime.onQuote(applyQuote);

  function renderPager() {
    const pages = Math.max(1, Math.ceil(state.total / PAGE_SIZE));
    $("page-info").textContent = `Trang ${state.page} / ${pages} · ${state.total.toLocaleString("vi-VN")} mã`;
    $("prev").disabled = state.page <= 1;
    $("next").disabled = state.page >= pages;
  }

  /* Dòng trạng thái ghi nguồn: thị trường Việt Nam lấy VNDirect (đủ mã cả ba sàn, kèm phiên), VNDirect lỗi thì server lùi về
     TradingView và ghi lý do ở `fallback`; `stale` là VNDirect lỗi giữa chừng, bảng đang giữ giá lần lấy trước. */
  function statusText(data) {
    const parts = ["Cập nhật lúc " + new Date().toLocaleTimeString("vi-VN")];
    if (data.source) parts.push(data.session ? `${data.source}, phiên ${data.session.split("-").reverse().join("/")}` : data.source);
    if (data.stale) parts.push(`${data.source} đang lỗi, giá lần lấy trước`);
    if (data.fallback) parts.push(data.fallback);
    return parts.join(" · ");
  }

  async function load() {
    const mine = ++seq;
    try {
      const data = await api("screener", {
        market: state.market,
        sort: state.sort,
        order: state.order,
        page: state.page,
        limit: PAGE_SIZE,
        q: state.q,
      });
      if (mine !== seq) return; // bỏ kết quả cũ nếu đã có yêu cầu mới hơn
      state.total = data.total;
      renderHead();
      renderRows(data.items);
      renderPager();
      showError("");
      statusEl.textContent = statusText(data);
    } catch (e) {
      if (mine !== seq) return;
      showError(e.message);
      statusEl.textContent = "Lỗi tải dữ liệu";
    }
  }

  function reload(resetPage) {
    if (resetPage) state.page = 1;
    syncUrl();
    statusEl.textContent = "Đang tải…";
    load();
  }

  async function init() {
    filterEl.value = state.q;
    try {
      const { markets } = await api("markets");
      marketEl.innerHTML = markets
        .map((m) => `<option value="${esc(m.id)}">${esc(m.name)}</option>`)
        .join("");
      if (!markets.some((m) => m.id === state.market)) state.market = window.APP.defaultMarket;
      marketEl.value = state.market;
    } catch (e) {
      showError(e.message);
    }
    reload(false);
  }

  marketEl.addEventListener("change", () => { state.market = marketEl.value; reload(true); });

  filterEl.addEventListener("input", debounce(() => { state.q = filterEl.value.trim(); reload(true); }, 300));

  document.querySelectorAll("th[data-sort]").forEach((th) =>
    th.addEventListener("click", () => {
      const key = th.dataset.sort;
      if (state.sort === key) state.order = state.order === "desc" ? "asc" : "desc";
      else { state.sort = key; state.order = key === "symbol" ? "asc" : "desc"; }
      reload(true);
    })
  );

  $("prev").addEventListener("click", () => { state.page--; reload(false); });
  $("next").addEventListener("click", () => { state.page++; reload(false); });

  Watchlist.bind(rowsEl); // nút sao đầu dòng: thêm, bỏ mã ở danh mục theo dõi đang chọn
  rowsEl.addEventListener("click", (e) => {
    if (e.target.closest("[data-star], a")) return; // bấm sao không mở biểu đồ; bấm tên mã thì link tự mở tab mới
    const tr = e.target.closest("tr[data-ticker]");
    if (tr) window.open(symbolUrl(tr.dataset.ticker), "_blank", "noopener"); // bảng giá giữ nguyên ở tab này
  });

  // Tự làm mới khi tab đang hiển thị
  if (window.APP.refreshInterval > 0) {
    setInterval(() => { if (!document.hidden) load(); }, window.APP.refreshInterval * 1000);
  }

  init();
})();
