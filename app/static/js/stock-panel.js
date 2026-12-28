/* Thanh thông tin bên phải trang biểu đồ (người dùng duyệt 24/12/2026): thanh dọc ở mép phải, bấm một nút thì mở bảng,
 * bấm lại thì đóng.
 *   Thông tin  Tổng quan (giao dịch hôm nay, kỹ thuật, khối ngoại, tự doanh, định giá, sở hữu) · Sổ lệnh · Mức giá ·
 *              Liên quan (chưa làm). Bảng Thông số cũ ở thanh công cụ đã gộp vào đây (người dùng yêu cầu 24/12/2026): giá và
 *              chỉ số kỹ thuật vào Tổng quan, dòng nguồn nến xuống cuối Tổng quan. Tab Dự phóng bỏ ngày 25/12/2026 (người dùng yêu cầu).
 *              Chỉ số (VN30, VNMidcap, NGANH:BDS_TM...) chỉ có Tổng quan: không có sổ lệnh, khối ngoại, định giá.
 *              Số liệu đi theo giá realtime (người dùng yêu cầu 25/12/2026): vốn hóa, P/E, P/B, tỷ suất cổ tức tính lại theo giá đang
 *              khớp; khối ngoại, GTGD của phiên đang chạy lấy từ VPS, DNSE (VNDirect chỉ có sau phiên); mọi số cùng một phiên.
 *   Theo dõi   danh mục mã đánh dấu sao (js/watchlist.js), nhiều danh mục; mỗi dòng có giá, % thay đổi realtime và đồ thị nhỏ trong
 *              ngày, kéo 6 chấm để đổi thứ tự, chuột phải để xóa hoặc mở biểu đồ (người dùng yêu cầu 25/12/2026; trước đó chỉ ghi tên mã)
 *   Tín hiệu   chưa làm
 *   Hàng hóa   giá hàng hóa liên quan tới doanh nghiệp (cao su: hai hợp đồng tương lai...): mới có nút, nội dung chưa làm (25/12/2026)
 *   Trợ lý AI  (khi .env có khóa mô hình) khung chat của js/assistant.js, chuyển từ nút tròn góc trái dưới vào đây ngày 24/12/2026.
 *              Khung đó do assistant.js dựng và giữ (chat đang chạy không mất khi đổi mục), file này chỉ ẩn .sp-body và báo
 *              sự kiện "sidepanel"; assistant.js mở, đóng mục này qua window.SidePanel.
 *   Tin tức    nút dưới Trợ lý AI (26/12/2026): file này chỉ dựng khung #sp-news trong .sp-body; js/news-panel.js vẽ và hỏi
 *              server (/api/news/symbol/<ticker>) khi nhận sự kiện "sidepanel".
 * Số liệu: /api/panel/overview (VNDirect), /api/panel/book (VPS), /api/panel/trades (DNSE).
 * Giá, trần sàn, khối lượng, kỹ thuật của mã đang xem lấy từ symbol.js (sự kiện "symboldata"), mã đổi theo sự kiện "symbolchange";
 * nguồn nến của ô đang chọn từ history-chart.js (sự kiện "chartinfo").
 * Chỉ hỏi server cho phần đang mở, khi trang đang hiện.
 *
 * Chạy mượt: giá realtime tới nhiều lần mỗi giây nên mọi lần vẽ gom vào một khung hình (requestAnimationFrame), và nội dung chia
 * thành từng khối (patch): khối nào chữ không đổi thì để nguyên, nên đồ thị nhỏ, bảng lệnh khớp, chỗ đang cuộn, đoạn đang bôi đen
 * và chú thích đang rê chuột không bị dựng lại theo từng nhịp giá.
 */
(function () {
  const $ = (id) => document.getElementById(id);
  const panel = $("side-panel");
  const rail = $("side-rail");
  if (!panel || !rail) return;
  const body = panel.querySelector(".sp-body");

  const KEY = "stockboard.sidePanel";
  const OLD_INFO_KEY = "stockboard.infoPanel"; // bảng Thông số cũ: "1" = đang mở
  // Sổ lệnh, Mức giá, khối ngoại trong phiên ở Tổng quan: hỏi lại mỗi 5 giây (server giữ sổ lệnh 3 giây, hỏi DNSE tối đa 3 giây một lần)
  const LIVE_MS = 5000;
  const OVERVIEW_MS = 60000; // số liệu VNDirect của Tổng quan (định giá, sở hữu, 20 phiên): chỉ đổi sau phiên, hỏi lại mỗi phút
  const TAPE_SHOWN = 80; // số dòng lệnh khớp hiện trong Sổ lệnh
  const VN_TIME = { timeZone: "Asia/Ho_Chi_Minh", hour12: false };
  const SUBS = [
    ["overview", "Tổng quan"],
    ["finance", "Tài chính"], // BCTC 5 quý, điểm 5 trục, lưới lọc (js/finance-panel.js, người dùng yêu cầu 27/12/2026)
    ["book", "Sổ lệnh"],
    ["levels", "Mức giá"],
    ["related", "Liên quan"],
  ];
  const INDEX_SUBS = new Set(["overview"]); // chỉ số: không có sổ lệnh, lệnh khớp, tin của doanh nghiệp
  // Độ rộng bảng, kéo ở mép trái (người dùng yêu cầu 25/12/2026). Hẹp hơn mức đủ chỗ thì nội dung co lại: tên dòng, tên tab cắt
  // bằng "…", số giữ đủ; tới min thì không hẹp thêm. Trợ lý AI nhớ độ rộng riêng vì bảng markdown trong chat cần rộng hơn.
  // min 280: hẹp hơn thì bảng Mức giá (4 cột số) phải cuộn ngang (đo 25/12/2026).
  const WIDTH = { panel: { def: 340, min: 280 }, ai: { def: 400, min: 320 } }; // px
  const WIDTH_MAX = 720; // px
  const WIDTH_SHARE = 0.6; // không rộng quá 60% cửa sổ, để biểu đồ còn chỗ
  const WIDTH_STEP = 16; // px mỗi lần bấm phím mũi tên khi đang chọn mép kéo

  const saved = (() => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (_) { return {}; } })();
  const state = {
    // Trợ lý AI không mở lại khi tải trang: mở mục đó là tự gửi bản phân tích, tốn một lượt gọi mô hình
    open: ["info", "watch", "signal", "goods", "news"].includes(saved.open) ? saved.open : null,
    sub: SUBS.some(([id]) => id === saved.sub) ? saved.sub : "overview",
    flow: ["prop", "value"].includes(saved.flow) ? saved.flow : "foreign", // đồ thị 20 phiên ở Tổng quan: khối ngoại, tự doanh, GTGD
    large: !!saved.large, // Sổ lệnh: chỉ hiện lệnh lớn
    width: Object.fromEntries(Object.keys(WIDTH).map((k) => {
      const w = saved.width && saved.width[k];
      return [k, isNum(w) && w > 0 ? Math.round(w) : null]; // null: chưa kéo, dùng def
    })),
  };
  // Ai đang để bảng Thông số cũ mở mà chưa từng dùng thanh này: lần đầu mở sẵn mục Thông tin, nơi bảng đó đã gộp vào.
  try {
    if (!("open" in saved) && localStorage.getItem(OLD_INFO_KEY) === "1") state.open = "info";
    localStorage.removeItem(OLD_INFO_KEY);
  } catch (_) { /* không đọc được thì thôi */ }
  const persist = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (_) { /* không nhớ được thì thôi */ } };

  let ticker = window.APP.ticker;
  let quote = null; // số liệu symbol.js vừa vẽ cho `ticker` (đã đè giá realtime)
  let chart = (window.ChartPage && window.ChartPage.info) || null; // nguồn nến của ô đang chọn (history-chart.js)
  const data = { overview: null, book: null, trades: null }; // mỗi mục {ticker, at, value | error}; book: Sổ lệnh và Tổng quan dùng chung
  const isVN = (t) => window.APP.historyExchanges.includes(String(t || "").split(":")[0]);
  const isSector = (t) => String(t || "").startsWith(window.APP.sectorExchange + ":");
  const indexTickers = new Set(window.APP.indexTickers || []);

  /* "stock": cổ phiếu, ETF sàn Việt Nam; "index": chỉ số thị trường hoặc nhóm ngành; "other": mã khác. */
  function kindOf() {
    if (isSector(ticker) || indexTickers.has(ticker) || (quote && quote.type === "index")) return "index";
    return isVN(ticker) ? "stock" : "other";
  }
  const subsOf = (kind) => (kind === "stock" ? SUBS : SUBS.filter(([id]) => INDEX_SUBS.has(id)));
  /* Tab đang xem: tab đã chọn nếu mã này có, không thì Tổng quan (không ghi đè lựa chọn đã lưu). */
  const currentSub = () => (subsOf(kindOf()).some(([id]) => id === state.sub) ? state.sub : "overview");

  /* ---------- Định dạng ---------- */
  const VND = "VND";
  const num = (v, digits = 0) => (isNum(v) ? v.toLocaleString("vi-VN", { maximumFractionDigits: digits }) : "—");
  const pct = (v, digits = 2) => (isNum(v) ? `${num(v, digits)}%` : "—");
  const ty = (v, signed = false) => {
    if (!isNum(v)) return "—";
    const b = v / 1e9;
    return `${signed && b > 0 ? "+" : ""}${b.toLocaleString("vi-VN", { maximumFractionDigits: Math.abs(b) < 10 ? 2 : 1 })} tỷ`;
  };
  const vol = (v) => (isNum(v) ? fmt.compact(v) : "—");
  /* Số tỷ đồng không kèm chữ "tỷ", để ghép hai số chung đơn vị: "92,3 / 48,6 tỷ". */
  const bn = (v) => (isNum(v) ? (v / 1e9).toLocaleString("vi-VN", { maximumFractionDigits: Math.abs(v / 1e9) < 10 ? 2 : 1 }) : "—");
  /* Số cổ phiếu lưu hành như FireAnt: 1,89 tỷ; dưới một tỷ thì 428,1 triệu. */
  const shares = (v) => (!isNum(v) ? "—" : v >= 1e9 ? `${num(v / 1e9, 2)} tỷ` : v >= 1e6 ? `${num(v / 1e6, 1)} triệu` : num(v));
  const ddmm = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}` : "");
  const clock = (ms) => new Date(ms).toLocaleTimeString("vi-VN", VN_TIME);
  const dayVN = (ms) => new Date(ms).toLocaleDateString("sv-SE", { timeZone: "Asia/Ho_Chi_Minh" }); // YYYY-MM-DD
  const todayVN = () => dayVN(Date.now());
  const enc = encodeURIComponent;
  /* Đơn vị giá: cổ phiếu là đồng, chỉ số là điểm (2 số lẻ) dù nguồn ghi gì. */
  const unit = () => (kindOf() === "index" ? null : VND);

  /* Số liệu của mã đang xem. Thiếu tham chiếu (chỉ số; hoặc DNSE đã sang ngày mới mà chưa khớp lệnh nào, xem Realtime.overlay) thì
     lấy giá trừ thay đổi, tức tham chiếu của chính phiên đang hiện. Trần, sàn khi đó lấy của sổ lệnh VPS nếu cùng phiên (cùng tham chiếu). */
  function current() {
    let d = quote || {};
    if (!isNum(d.ref) && isNum(d.price) && isNum(d.change)) d = { ...d, ref: d.price - d.change };
    const b = liveBook();
    if (b && isNum(d.ref) && b.ref === d.ref && !isNum(d.ceiling)) d = { ...d, ceiling: b.ceiling, floor: b.floor };
    return d;
  }

  /* Sổ lệnh VPS của mã đang xem (có cả khối ngoại trong phiên), null nếu chưa tải hoặc lỗi. */
  const liveBook = () => (data.book && data.book.ticker === ticker && data.book.value) || null;

  /* Ngày của phiên đang hiện trên giá realtime: ngày của lệnh khớp gần nhất (DNSE). null nếu không có realtime. */
  function sessionDay() {
    const rt = Realtime.get(ticker);
    return rt && isNum(rt.time) ? dayVN(rt.time) : null;
  }

  /* Màu giá theo trần, sàn, tham chiếu như bảng giá. */
  function tone(price, q = current()) {
    if (!isNum(price) || !q || !isNum(q.ref)) return "";
    if (isNum(q.ceiling) && price >= q.ceiling) return "ceil";
    if (isNum(q.floor) && price <= q.floor) return "floor";
    return price > q.ref ? "up" : price < q.ref ? "down" : "flat";
  }

  const note = (text) => `<p class="sp-empty muted">${esc(text)}</p>`;
  const section = (title, inner, extra = "") => `<section class="sp-sec"><h3>${title}${extra}</h3>${inner}</section>`;
  /* Danh sách kiểu FireAnt (người dùng chọn 24/12/2026): mỗi dòng tên bên trái, số bên phải; hai số cùng loại chung một dòng
     ("Trần / Sàn"). list: [tên, html của số (dựng bằng val, pair), chú thích khi rê chuột]. */
  const rows = (list) =>
    `<dl class="sp-rows">${list.map(([k, html, tip = ""]) => `<div${tip ? ` title="${esc(tip)}"` : ""}><dt>${esc(k)}</dt><dd>${html}</dd></div>`).join("")}</dl>`;
  const val = (text, cls = "") => (cls ? `<span class="${cls}">${esc(text)}</span>` : esc(text));
  const pair = (a, b) => `${a} / ${b}`;

  /* ---------- Vẽ từng khối: chỉ thay khối có chữ đổi ---------- */

  const painted = new WeakMap(); // phần tử -> HTML đang hiện
  let tipAt = null; // phần tử có chú thích đang hiện

  function patch(el, html) {
    if (!el || painted.get(el) === html) return;
    if (tipAt && el.contains(tipAt)) hideTip(); // phần tử dưới chuột sắp bị thay
    const scrolls = [...el.querySelectorAll(".sp-tape-wrap")].map((n) => n.scrollTop); // bảng lệnh khớp cuộn riêng
    el.innerHTML = html;
    painted.set(el, html);
    el.querySelectorAll(".sp-tape-wrap").forEach((n, i) => { if (scrolls[i]) n.scrollTop = scrolls[i]; });
  }

  /* Nội dung tab: mỗi phần tử của parts là một khối. Đổi mã, đổi tab thì dựng lại khung, đưa phần đầu nội dung lên trên cùng. */
  function paint(view, parts) {
    const box = $("sp-content");
    if (!box) return;
    if (box.dataset.view !== view || box.children.length !== parts.length) {
      const head = $("sp-head");
      const changed = box.dataset.view !== view;
      box.dataset.view = view;
      box.replaceChildren(...parts.map(() => document.createElement("div")));
      hideTip();
      if (changed && head && body.scrollTop > head.offsetHeight) body.scrollTop = head.offsetHeight; // dải tab dính trên cùng
    }
    parts.forEach((html, i) => patch(box.children[i], html));
  }

  // Giá realtime tới dồn dập: gom các lần vẽ vào một khung hình. Trang ẩn thì trình duyệt hoãn tới khi hiện lại.
  let frame = 0;
  const dirty = { head: false, content: false };
  function schedule(head, content) {
    dirty.head = dirty.head || head;
    dirty.content = dirty.content || content;
    if (!frame) frame = requestAnimationFrame(flush);
  }
  function flush() {
    frame = 0;
    if (state.open !== "info") return;
    if (dirty.head) renderHead();
    if (dirty.content) renderContent();
    dirty.head = dirty.content = false;
  }

  /* ---------- Khung: thanh dọc, đầu bảng, tab con ---------- */

  function setOpen(which) {
    if (which && !rail.querySelector(`[data-side="${which}"]`)) which = null; // không có nút đó (trợ lý chưa bật)
    state.open = which;
    persist();
    panel.hidden = !which;
    panel.dataset.open = which || "";
    applyWidth();
    body.hidden = which === "ai"; // khung trợ lý nằm cạnh .sp-body, assistant.js tự hiện
    for (const b of rail.querySelectorAll("[data-side]")) {
      const on = b.dataset.side === which;
      b.setAttribute("aria-pressed", String(on));
    }
    closeMenu(false);
    render();
    refresh();
    syncWatchFeed();
    document.dispatchEvent(new CustomEvent("sidepanel", { detail: { open: which } }));
  }
  window.SidePanel = {
    open: (which) => { if (state.open !== which) setOpen(which); },
    get current() { return state.open; },
  };

  rail.addEventListener("click", (e) => {
    const b = e.target.closest("[data-side]");
    if (b) setOpen(state.open === b.dataset.side ? null : b.dataset.side);
  });

  /* ---------- Độ rộng bảng: kéo mép trái hoặc phím mũi tên ---------- */

  const grip = document.createElement("div");
  grip.className = "sp-grip";
  grip.tabIndex = 0;
  grip.title = "Kéo để đổi độ rộng bảng";
  grip.setAttribute("role", "separator");
  grip.setAttribute("aria-orientation", "vertical");
  grip.setAttribute("aria-label", "Độ rộng bảng: kéo, hoặc phím mũi tên trái, phải");
  panel.append(grip);

  const sizeKind = () => (state.open === "ai" ? "ai" : "panel");
  function limits(kind) {
    const { min } = WIDTH[kind];
    return { min, max: Math.max(min, Math.min(WIDTH_MAX, Math.round(innerWidth * WIDTH_SHARE))) };
  }

  /* Áp độ rộng đã lưu của mục đang mở. Cửa sổ hẹp lại thì co theo mà không đổi số đã lưu. */
  function applyWidth() {
    const kind = sizeKind();
    const { min, max } = limits(kind);
    const width = Math.min(max, Math.max(min, state.width[kind] || WIDTH[kind].def));
    panel.style.width = `${width}px`;
    grip.setAttribute("aria-valuemin", min);
    grip.setAttribute("aria-valuemax", max);
    grip.setAttribute("aria-valuenow", width);
  }

  function resizeTo(width) {
    const kind = sizeKind();
    const { min, max } = limits(kind);
    state.width[kind] = Math.round(Math.min(max, Math.max(min, width)));
    applyWidth();
  }

  function resized() {
    persist();
    document.dispatchEvent(new CustomEvent("sidepanel", { detail: { open: state.open } })); // assistant.js đặt lại thông báo nổi
  }

  grip.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    const right = panel.getBoundingClientRect().right; // mép phải đứng yên (thanh dọc), chỉ mép trái chạy theo chuột
    grip.setPointerCapture(e.pointerId);
    document.body.classList.add("sp-resizing");
    // Mỗi lần đổi độ rộng là các biểu đồ bên cạnh vẽ lại: gom theo khung hình.
    let want = null;
    let raf = 0;
    const move = (ev) => {
      want = right - ev.clientX;
      if (!raf) raf = requestAnimationFrame(() => { raf = 0; resizeTo(want); });
    };
    const end = () => {
      grip.removeEventListener("pointermove", move);
      grip.removeEventListener("pointerup", end);
      grip.removeEventListener("pointercancel", end);
      if (raf) {
        cancelAnimationFrame(raf);
        raf = 0;
        resizeTo(want);
      }
      document.body.classList.remove("sp-resizing");
      resized();
    };
    grip.addEventListener("pointermove", move);
    grip.addEventListener("pointerup", end);
    grip.addEventListener("pointercancel", end);
  });

  grip.addEventListener("keydown", (e) => {
    const dir = e.key === "ArrowLeft" ? 1 : e.key === "ArrowRight" ? -1 : 0; // mép trái: sang trái là rộng ra
    if (!dir) return;
    e.preventDefault();
    resizeTo(panel.getBoundingClientRect().width + dir * WIDTH_STEP);
    resized();
  });

  addEventListener("resize", () => { if (state.open) applyWidth(); });

  function render() {
    hideTip();
    if (state.open === "info") renderInfo();
    else if (state.open === "watch") renderWatch();
    else if (state.open === "signal") {
      body.innerHTML = `<div class="sp-pad"><h2 class="sp-h">Tín hiệu</h2>${note("Phần tín hiệu đang được phát triển.")}</div>`;
    } else if (state.open === "goods") {
      body.innerHTML = `<div class="sp-pad"><h2 class="sp-h">Hàng hóa</h2>${note("Giá hàng hóa liên quan tới doanh nghiệp (ví dụ cao su: giá hai hợp đồng tương lai) đang được phát triển.")}</div>`;
    } else if (state.open === "news") {
      body.innerHTML = `<div class="sp-news" id="sp-news"></div>`; // js/news-panel.js vẽ khi nhận sự kiện "sidepanel"
    }
  }

  function renderInfo() {
    body.innerHTML = `
      <header class="sp-head" id="sp-head"></header>
      <div class="sp-tabs" id="sp-tabs" role="tablist" aria-label="Thông tin"></div>
      <div class="sp-content" id="sp-content"></div>`;
    renderHead();
    renderContent();
  }

  function renderTabs() {
    const sub = currentSub();
    patch($("sp-tabs"), subsOf(kindOf())
      .map(([id, label]) => `<button type="button" role="tab" data-sub="${id}" aria-selected="${id === sub}">${label}</button>`)
      .join(""));
  }

  body.addEventListener("click", (e) => {
    const sub = e.target.closest("[data-sub]");
    if (sub) {
      state.sub = sub.dataset.sub;
      persist();
      renderContent();
      refresh();
      return;
    }
    const flow = e.target.closest("[data-flow]");
    if (flow) {
      state.flow = flow.dataset.flow;
      persist();
      renderContent();
      return;
    }
    if (e.target.closest("#sp-large")) {
      state.large = !state.large;
      persist();
      renderContent();
    }
  });

  function renderHead() {
    const d = quote;
    const [exchange, symbol] = ticker.split(":");
    const rt = Realtime.get(ticker);
    const cls = d ? (rt ? Realtime.colorClass(d) : changeClass(d.change_pct)) : "";
    const cur = unit();
    const about = d ? [d.description, d.group, d.sector, d.industry].filter(Boolean).join(" · ") : "Đang tải…";
    patch($("sp-head"), `
      <div class="sp-title"><strong>${esc(symbol)}</strong> <span class="muted">${esc(exchange)}</span>${Watchlist.star(ticker)}${
        kindOf() === "stock" && window.FinancePanel ? FinancePanel.reportButton(ticker) : ""}</div>
      <div class="sp-name muted" title="${esc(about)}">${esc(about)}</div>
      <div class="sp-price"><span class="sp-last ${cls}">${d ? fmt.price(d.price, cur) : "—"}</span>
        <span class="chg ${cls}">${d ? `${fmt.signed(d.change, cur)} (${fmt.pct(d.change_pct)})` : ""}</span>
        ${rt && isNum(rt.time) ? `<span class="sp-live muted" title="Giờ của lệnh khớp gần nhất (DNSE)">Khớp ${clock(rt.time)}</span>` : ""}</div>`);
  }

  /* Vẽ nội dung tab đang xem (tab và khối nào không đổi thì để nguyên). */
  function renderContent() {
    renderTabs();
    const sub = currentSub();
    const kind = kindOf();
    const view = `${ticker}|${sub}|${kind}`;
    if (kind === "other") paint(view, [note("Thanh thông tin chỉ có cho mã sàn HOSE, HNX, UPCOM.")]);
    else if (sub === "overview") paint(view, kind === "index" ? indexOverview() : stockOverview());
    else if (sub === "book") paint(view, bookParts());
    else if (sub === "levels") paint(view, [levelsHtml()]);
    else if (sub === "finance") paint(view, financeParts());
    else paint(view, [`<div class="sp-pad">${note("Tin tức, công bố thông tin của doanh nghiệp: mục Tin tức ở thanh bên phải. Sự kiện liên quan đang được phát triển.")}</div>`]);
  }

  /* ---------- Tài chính (js/finance-panel.js tải và dựng; vẽ lại khi có số hoặc đổi Quý/Năm) ---------- */
  function financeParts() {
    if (!window.FinancePanel) return [note("Thiếu js/finance-panel.js.")];
    FinancePanel.ticker = () => ticker;
    FinancePanel.ensure(ticker, () => { if (state.open === "info" && currentSub() === "finance") schedule(false, true); });
    return FinancePanel.parts(ticker);
  }

  /* ---------- Tổng quan ---------- */

  /* Dòng nguồn cuối Tổng quan: nguồn số liệu, rồi nguồn nến của biểu đồ (trước đây nằm dưới biểu đồ, bị che khi toàn màn hình). */
  function sourceLine(text) {
    const c = chart && chart.ticker === ticker && chart.note ? `Biểu đồ: ${esc(chart.note)}` : "";
    return text || c ? `<p class="sp-src muted">${text}${text && c ? "<br>" : ""}${c}</p>` : "";
  }

  /* Chỉ báo kỹ thuật khung Ngày của mã (bảng Thông số cũ). Tín hiệu chỉ có khi số liệu từ TradingView. */
  function techHtml(d, cur) {
    // TradingView chỉ cập nhật 52 tuần theo nhịp tải lại: gộp thêm cao, thấp của phiên đang chạy cho khớp với giá realtime.
    const hi = isNum(d.high_52w) && isNum(d.high) ? Math.max(d.high_52w, d.high) : d.high_52w;
    const lo = isNum(d.low_52w) && isNum(d.low) ? Math.min(d.low_52w, d.low) : d.low_52w;
    const list = [
      ["Cao / Thấp 52 tuần", pair(val(fmt.price(hi, cur), tone(hi, d)), val(fmt.price(lo, cur), tone(lo, d))), "Giá điều chỉnh, tính cả phiên đang chạy"],
      ["SMA 20 / 50", pair(val(fmt.price(d.sma20, cur)), val(fmt.price(d.sma50, cur))), "Trung bình giá đóng cửa 20 phiên và 50 phiên"],
      ["RSI (14)", val(fmt.num(d.rsi)), "Trên 70: mua nhiều (quá mua), dưới 30: bán nhiều (quá bán)"],
    ];
    if (d.signal) list.push(["Tín hiệu kỹ thuật", val(d.signal), "Tổng hợp chỉ báo của TradingView. Chỉ để tham khảo"]);
    return section("Kỹ thuật <span class=\"muted\">· khung Ngày</span>", rows(list));
  }

  const techSource = (d) => (d.source ? `tính từ nến ngày ${esc(d.source)}` : isSector(ticker) ? "tính từ kho nến StockBoard" : "TradingView");

  function stockOverview() {
    const d = current();
    const ov = data.overview && data.overview.ticker === ticker ? data.overview : null;
    const p = (ov && ov.value && ov.value.profile) || {};
    const trade = section("Giao dịch", rows([
      ["Tham chiếu", val(fmt.price(d.ref, VND), "flat")],
      ["Trần / Sàn", pair(val(fmt.price(d.ceiling, VND), "ceil"), val(fmt.price(d.floor, VND), "floor"))],
      ["Mở cửa", val(fmt.price(d.open, VND), tone(d.open, d))],
      ["Cao / Thấp", pair(val(fmt.price(d.high, VND), tone(d.high, d)), val(fmt.price(d.low, VND), tone(d.low, d)))],
      ["KL / GT khớp", pair(val(vol(d.volume)), val(ty(d.value)))],
      ["KLTB 10 / 20 phiên", pair(val(vol(p.avg_volume_10)), val(vol(p.avg_volume_20))),
        "Khối lượng khớp lệnh trung bình 10 phiên và 20 phiên gần nhất, chưa tính hôm nay (VNDirect)"],
    ]));
    const tech = quote ? techHtml(d, VND) : "";
    const src = sourceLine(`Nguồn: VNDirect (định giá, sở hữu, khối ngoại và tự doanh các phiên trước), VPS (khối ngoại phiên đang chạy), DNSE (giá, giá trị khớp realtime), ${techSource(d)} (kỹ thuật). Vốn hóa, P/E, P/B, tỷ suất cổ tức tính theo giá đang khớp. Tự doanh công bố sau phiên. Chỉ để tham khảo.`);
    if (!ov) return [trade, tech, note("Đang tải số liệu VNDirect…"), "", src];
    if (ov.error) return [trade, tech, `<p class="sp-empty sp-err">${esc(ov.error)}</p>`, "", src];
    const v = ov.value;
    // Hệ số (P/E, P/B, Nợ / Vốn chủ) ghi đơn vị "lần" như báo cáo tiếng Việt: chữ "x" kiểu tiếng Anh dính sau dấu phẩy thập phân
    // ("42,42x") đọc như phép nhân (người dùng báo 26/12/2026).
    const times = (x, digits = 2) => (isNum(x) ? `${num(x, digits)} lần` : "—");
    // Định giá theo giá đang khớp (VNDirect tính theo giá phiên trước, mỗi chỉ số một ngày khác nhau): cùng một giá cho mọi chỉ số.
    // Thiếu giá thì dùng số VNDirect. EPS âm thì P/E không có nghĩa.
    const price = isNum(d.price) && d.price > 0 ? d.price : null;
    const cap = price && isNum(p.shares_outstanding) ? price * p.shares_outstanding : p.market_cap;
    const pe = isNum(p.eps) && p.eps <= 0 ? null : price && isNum(p.eps) ? price / p.eps : p.pe;
    const pb = price && isNum(p.bvps) && p.bvps > 0 ? price / p.bvps : p.pb;
    const yieldPct = price && isNum(p.dividend_cash) ? (p.dividend_cash / price) * 100 : p.dividend_yield;
    const value = section("Định giá", rows([
      ["Vốn hóa", val(isNum(cap) ? `${num(cap / 1e9)} tỷ` : "—"), "Số cổ phiếu lưu hành × giá đang khớp"],
      ["P/E", val(times(pe)), "Giá đang khớp chia EPS 4 quý gần nhất"],
      ["P/B", val(times(pb)), "Giá đang khớp chia giá trị sổ sách mỗi cổ phiếu"],
      ["EPS (TTM)", val(num(p.eps)), "Lợi nhuận 4 quý gần nhất trên mỗi cổ phiếu, đồng"],
      ["Cổ tức tiền / Tỷ suất", pair(val(num(p.dividend_cash)), val(pct(yieldPct, 1))),
        "Cổ tức tiền (đồng/cổ phiếu): cộng các lần có ngày giao dịch không hưởng quyền trong 12 tháng qua. Tỷ suất = cổ tức tiền chia giá đang khớp"],
      ["ROE / ROA", pair(val(pct(p.roe, 1)), val(pct(p.roa, 1))), "Bình quân 5 quý gần nhất (VNDirect)"],
      ["Biên LN ròng", val(pct(p.net_margin, 1))],
      ["Nợ / Vốn chủ", val(times(p.debt_to_equity))],
    ])) + section("Sở hữu", rows([
      ["CP lưu hành", val(shares(p.shares_outstanding))],
      ["Free float", val(pct(p.free_float, 1))],
      ["Nước ngoài / Nhà nước", pair(val(pct(p.foreign_ownership, 1)), val(pct(p.state_ownership, 1)))],
    ]));
    const live = withLive(v.foreign, v.trading || []);
    return [trade, tech, flowsHtml(live.foreign, v.proprietary, live.trading), value, src];
  }

  /* Thêm phiên đang chạy vào khối ngoại, GTGD (VNDirect chỉ có sau phiên): khối ngoại từ sổ lệnh VPS, giá trị khớp từ DNSE. Chỉ thêm
     khi phiên của giá realtime mới hơn phiên cuối của VNDirect, để không ghép số của hai phiên khác nhau. */
  function withLive(foreign, trading) {
    const day = sessionDay();
    if (!day) return { foreign, trading };
    const add = (list, row) => (row && day > (list.length ? list[list.length - 1].date : "") ? [...list, row].slice(-FLOW_DAYS) : list);
    const b = liveBook();
    const f = b && b.foreign;
    const fRow = f && isNum(f.buy_value) && isNum(f.sell_value)
      ? { date: day, live: true, buy_value: f.buy_value, sell_value: f.sell_value, buy_volume: f.buy_volume, sell_volume: f.sell_volume,
          net_value: f.buy_value - f.sell_value, room: f.room }
      : null;
    const rt = Realtime.get(ticker);
    const tRow = rt && isNum(rt.value) ? { date: day, live: true, match_value: rt.value, match_volume: rt.volume, deal_value: null } : null;
    return { foreign: add(foreign, fRow), trading: add(trading, tRow) };
  }

  /* Chỉ số: không có trần sàn, khối ngoại, định giá. Tham chiếu là đóng cửa phiên trước. */
  function indexOverview() {
    const d = current();
    const list = [
      ["Tham chiếu", val(fmt.price(d.ref, null), "flat"), "Đóng cửa phiên trước"],
      ["Mở cửa", val(fmt.price(d.open, null), tone(d.open, d))],
      ["Cao / Thấp", pair(val(fmt.price(d.high, null), tone(d.high, d)), val(fmt.price(d.low, null), tone(d.low, d)))],
      [isNum(d.value) ? "KL / GT" : "Khối lượng", isNum(d.value) ? pair(val(vol(d.volume)), val(ty(d.value))) : val(vol(d.volume))],
    ];
    if (isNum(d.market_cap)) list.push(["Vốn hóa", val(`${num(d.market_cap / 1e9)} tỷ`), "Tổng vốn hóa các mã của chỉ số"]);
    if (!quote) return [section("Giao dịch", rows(list)), note("Đang tải…"), sourceLine("")];
    return [section("Giao dịch", rows(list)), techHtml(d, null), sourceLine(`Nguồn kỹ thuật: ${techSource(d)}. Chỉ để tham khảo.`)];
  }

  /* Khối ngoại, tự doanh của phiên gần nhất, rồi đồ thị 20 phiên: mua bán ròng của khối ngoại hoặc tự doanh, hoặc giá trị khớp lệnh. */
  function flowsHtml(foreign, prop, trading) {
    const today = todayVN();
    const f = foreign[foreign.length - 1];
    const t = prop[prop.length - 1];
    const fTitle = f ? `${f.date === today ? "hôm nay" : ddmm(f.date)}${f.live ? " · trong phiên" : ""}` : "";
    const buySell = (r) => [
      ["Mua / Bán", `${pair(val(bn(r.buy_value)), val(bn(r.sell_value)))} tỷ`, `KL mua ${vol(r.buy_volume)} · KL bán ${vol(r.sell_volume)}`],
      ["Ròng", val(ty(r.net_value, true), changeClass(r.net_value))],
    ];
    const fRows = f ? rows([...buySell(f), ["Room còn lại", val(vol(f.room)), "Số cổ phiếu nhà đầu tư nước ngoài còn được mua"]]) : note("Không có số liệu.");
    const tRows = t ? rows(buySell(t)) : note("Không có số liệu.");
    const kind = FLOW_KINDS[state.flow] ? state.flow : "foreign";
    const days = kind === "prop" ? prop : kind === "value" ? trading : foreign;
    const seg = `<div class="seg sp-seg" role="group" aria-label="Đồ thị 20 phiên">${Object.entries(FLOW_KINDS)
      .map(([id, k]) => `<button type="button" data-flow="${id}" aria-pressed="${kind === id}">${k.label}</button>`).join("")}</div>`;
    return (
      section("Nước ngoài", fRows, fTitle ? ` <span class="muted">· ${esc(fTitle)}</span>` : "") +
      section("Tự doanh", tRows, t ? ` <span class="muted">· ${esc(ddmm(t.date))}</span>` : "") +
      section(`${FLOW_KINDS[kind].title} ${days.length} phiên <span class="muted">· tỷ đồng</span>`, seg + flowChart(days, kind))
    );
  }

  // Ba đồ thị 20 phiên: khối ngoại, tự doanh vẽ cột mua bán ròng (người dùng chọn 24/12/2026), GTGD vẽ giá trị khớp lệnh.
  const FLOW_KINDS = {
    foreign: { label: "Nước ngoài", title: "Mua bán ròng" },
    prop: { label: "Tự doanh", title: "Mua bán ròng" },
    value: { label: "GTGD", title: "Giá trị khớp lệnh" },
  };
  const CHART = { W: 308, H: 150, top: 12, bottom: 20, left: 40, right: 4, ticks: 4, dateEvery: 5 };
  const FLOW_DAYS = 20; // số phiên của đồ thị, khớp FLOW_DAYS của stock_panel.py

  /* Đồ thị cột 20 phiên với trục rõ: 4 khoảng giá trị (vạch ngang, số tỷ đồng), mốc ngày mỗi 5 phiên tính từ phiên cuối.
     Ròng: cột xanh mua ròng, đỏ bán ròng, đường 0 làm gốc. GTGD: cột một màu. Rê chuột vào cột xem số của phiên đó. */
  function flowChart(days, kind) {
    if (!days.length) return note("Không có số liệu.");
    const { W, H, top, bottom, left, right } = CHART;
    const net = kind !== "value";
    const vals = days.map((d) => {
      const v = net ? d.net_value : d.match_value;
      return isNum(v) ? v / 1e9 : null;
    });
    const known = vals.filter(isNum);
    if (!known.length) return note("Không có số liệu.");
    const step = niceCeil(Math.max(...known.map(Math.abs), 1e-9) / (net && Math.min(...known) < 0 && Math.max(...known) > 0 ? CHART.ticks / 2 : CHART.ticks));
    const yMax = Math.max(0, Math.ceil(Math.max(...known) / step) * step);
    const yMin = Math.min(0, Math.floor(Math.min(...known) / step) * step);
    const range = yMax - yMin || step;
    const y = (v) => top + ((yMax - v) / range) * (H - top - bottom);
    const band = (W - left - right) / days.length;
    const barW = Math.min(24, Math.max(2, band - 3)); // khe 3px giữa hai cột
    const base = y(0);
    let axis = "";
    for (let v = yMin; v <= yMax + step / 2; v += step) {
      const at = y(v);
      axis += `<line class="${Math.abs(v) < step / 2 ? "zero" : "grid"}" x1="${left}" x2="${W - right}" y1="${at}" y2="${at}"/>` +
        `<text class="tick" x="${left - 4}" y="${at + 3}" text-anchor="end">${num(v, step < 1 ? 1 : 0)}</text>`;
    }
    let bars = "";
    let hits = "";
    let dates = "";
    days.forEach((d, i) => {
      const v = vals[i];
      const x = left + i * band + (band - barW) / 2;
      if (isNum(v) && v !== 0) bars += `<path class="${net ? (v > 0 ? "pos" : "neg") : "val"}" d="${barPath(x, base, y(v), barW)}"/>`;
      const day = `${ddmm(d.date)}${d.live ? " (trong phiên)" : ""}`;
      const tipText = net
        ? `${day}: mua ${ty(d.buy_value)} · bán ${ty(d.sell_value)} · ròng ${ty(d.net_value, true)}`
        : `${day}: khớp lệnh ${ty(d.match_value)}${d.live ? "" : ` · thỏa thuận ${ty(d.deal_value)}`}`;
      hits += `<rect class="hit" x="${left + i * band}" y="${top}" width="${band}" height="${H - top - bottom}" data-tip="${esc(tipText)}"/>`;
      if ((days.length - 1 - i) % CHART.dateEvery) return;
      const cx = left + i * band + band / 2;
      const anchor = i === days.length - 1 ? "end" : i === 0 ? "start" : "middle"; // hai đầu không tràn khung
      const tx = anchor === "end" ? Math.min(cx + band / 2, W - right) : anchor === "start" ? left : cx;
      dates += `<line class="grid" x1="${cx}" x2="${cx}" y1="${H - bottom}" y2="${H - bottom + 3}"/><text class="tick" x="${tx}" y="${H - 5}" text-anchor="${anchor}">${ddmm(d.date)}</text>`;
    });
    const label = net ? "Mua bán ròng theo ngày, tỷ đồng" : "Giá trị khớp lệnh theo ngày, tỷ đồng";
    return `<svg class="sp-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${label}">${axis}${bars}${dates}${hits}</svg>`;
  }

  /* Cột từ đường gốc base tới yEnd: đầu số liệu bo 4px, chân vuông. */
  function barPath(x, base, yEnd, w) {
    const up = yEnd < base;
    const h = Math.abs(base - yEnd);
    const r = Math.min(4, w / 2, h);
    const e = up ? yEnd + r : yEnd - r; // chỗ bắt đầu bo góc
    return `M${x},${base}V${e}Q${x},${yEnd} ${x + r},${yEnd}H${x + w - r}Q${x + w},${yEnd} ${x + w},${e}V${base}Z`;
  }

  /* Số "đẹp" nhỏ nhất ≥ v: 1, 2, 2,5, 5 nhân lũy thừa của 10. */
  function niceCeil(v) {
    const p = 10 ** Math.floor(Math.log10(v));
    for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= v) return m * p;
    return 10 * p;
  }

  /* ---------- Sổ lệnh ---------- */

  function bookParts() {
    const b = data.book && data.book.ticker === ticker ? data.book : null;
    const tr = data.trades && data.trades.ticker === ticker ? data.trades : null;
    let depth;
    if (!b) depth = note("Đang tải sổ lệnh…");
    else if (b.error) depth = `<p class="sp-empty sp-err">${esc(b.error)}</p>`;
    else if (!b.value) depth = note("VPS không có sổ lệnh của mã này.");
    else depth = depthHtml(b.value);
    let tape;
    if (!tr) tape = note("Đang tải lệnh khớp…");
    else if (tr.error) tape = `<p class="sp-empty sp-err">${esc(tr.error)}</p>`;
    else tape = tapeHtml(tr.value);
    return [depth, tape, `<p class="sp-src muted">Nguồn: sổ lệnh VPS, lệnh khớp DNSE (lô chẵn). Tự làm mới mỗi 5 giây.</p>`];
  }

  function depthHtml(book) {
    const q = { ...current(), ref: book.ref, ceiling: book.ceiling, floor: book.floor };
    const rows = [0, 1, 2].map((i) => [book.bids[i], book.asks[i]]);
    const max = Math.max(1, ...book.bids.map((l) => l.volume), ...book.asks.map((l) => l.volume));
    const price = (l) => (l ? (l.price ? fmt.price(l.price, VND) : esc(l.label || "")) : "");
    const cell = (l, side) =>
      l ? `<span class="dp-bar ${side}" style="width:${((l.volume / max) * 100).toFixed(1)}%"></span><span>${num(l.volume)}</span>` : "";
    const table = `<table class="sp-depth">
      <thead><tr><th>KL mua</th><th>Giá mua</th><th>Giá bán</th><th>KL bán</th></tr></thead>
      <tbody>${rows
        .map(([bid, ask]) => `<tr>
          <td class="dp-vol">${cell(bid, "buy")}</td><td class="${bid ? tone(bid.price, q) : ""}">${price(bid)}</td>
          <td class="${ask ? tone(ask.price, q) : ""}">${price(ask)}</td><td class="dp-vol">${cell(ask, "sell")}</td></tr>`)
        .join("")}</tbody></table>`;
    const bidSum = book.bids.reduce((s, l) => s + l.volume, 0);
    const askSum = book.asks.reduce((s, l) => s + l.volume, 0);
    const both = bidSum + askSum;
    const split = both
      ? `<div class="sp-split" title="Tổng khối lượng đặt ở 3 bước giá mỗi bên">
          <span>Đặt mua <b>${vol(bidSum)}</b></span>
          <span class="sp-split-bar"><i class="buy" style="flex:${bidSum}"></i><i class="sell" style="flex:${askSum}"></i></span>
          <span><b>${vol(askSum)}</b> Đặt bán</span></div>`
      : "";
    const b1 = book.bids[0] && book.bids[0].price;
    const a1 = book.asks[0] && book.asks[0].price;
    const facts = [];
    if (b1 && a1) facts.push(`Chênh lệch giá <b>${fmt.price(a1 - b1, VND)}</b> · ${pct(((a1 - b1) / ((a1 + b1) / 2)) * 100)}`);
    if (bidSum && askSum) {
      const ratio = bidSum >= askSum ? bidSum / askSum : askSum / bidSum;
      facts.push(`${bidSum >= askSum ? "Bên mua" : "Bên bán"} áp đảo <b>×${num(ratio, 1)}</b>`);
    }
    return section("Sổ lệnh <span class=\"muted\">· 3 bước giá</span>", table + split + (facts.length ? `<div class="sp-facts">${facts.map((f) => `<span>${f}</span>`).join("")}</div>` : ""));
  }

  function tapeHtml(t) {
    if (!t.count) return section("Khớp lệnh", note("Chưa có lệnh khớp trong phiên."));
    const q = current();
    const rows = (state.large ? t.large : t.tape).slice(0, TAPE_SHOWN);
    const sideCell = (r) =>
      r.auction ? `<td class="aside auc">${esc(r.auction)}</td>` : r.side === "B" ? `<td class="aside up">M</td>` : r.side === "S" ? `<td class="aside down">B</td>` : `<td class="aside muted">—</td>`;
    const largeTip = t.large_from ? `Chỉ hiện lệnh từ ${num(t.large_from)} cổ phiếu (gấp 5 lần KL trung bình mỗi lệnh của phiên)` : "";
    const head = ` <span class="muted">· ${num(t.count)} lệnh · TB ${num(t.avg_volume)}/lệnh</span>
      <button type="button" class="sp-chip" id="sp-large" aria-pressed="${state.large}" title="${esc(largeTip)}">Lệnh lớn${t.large_count ? ` ${num(t.large_count)}` : ""}</button>`;
    const list = rows.length
      ? `<div class="sp-tape-wrap"><table class="sp-tape">
          <thead><tr><th>Giờ</th><th>Giá</th><th>+/−</th><th>KL</th><th title="M: bên mua chủ động, B: bên bán chủ động">M/B</th></tr></thead>
          <tbody>${rows
            .map((r) => {
              const cls = tone(r.price, q);
              const chg = isNum(q.ref) ? fmt.signed(r.price - q.ref, VND) : "—";
              return `<tr><td class="muted">${clock(r.t)}</td><td class="${cls}">${fmt.price(r.price, VND)}</td><td class="${cls}">${chg}</td><td>${num(r.volume)}</td>${sideCell(r)}</tr>`;
            })
            .join("")}</tbody></table></div>`
      : note("Chưa có lệnh lớn.");
    const active = t.buy_volume + t.sell_volume;
    const buyPct = active ? Math.round((t.buy_volume / active) * 100) : null;
    const foot = active
      ? `<div class="sp-split" title="Khối lượng khớp lệnh liên tục theo bên chủ động (không tính ATO, ATC)">
          <span>Mua CĐ <b>${buyPct}%</b></span>
          <span class="sp-split-bar"><i class="buy" style="flex:${t.buy_volume}"></i><i class="sell" style="flex:${t.sell_volume}"></i></span>
          <span><b>${100 - buyPct}%</b> Bán CĐ</span></div>
         <div class="sp-facts"><span>${num(t.buy_volume)} / ${num(t.sell_volume)}</span><span>Tổng KL khớp <b>${num(t.volume)}</b></span></div>`
      : "";
    const delta = `<div class="sp-delta"><span title="Mua chủ động trừ bán chủ động, cộng dồn từ đầu phiên">Delta <b class="${changeClass(t.delta)}">${t.delta > 0 ? "+" : ""}${vol(t.delta)}</b></span>${spark(t.delta_series)}</div>`;
    return section("Khớp lệnh", list + foot + delta, head);
  }

  /* Đường delta lũy kế trong phiên: một chuỗi, đường 0 nét đứt làm mốc. */
  function spark(series) {
    if (!series || series.length < 2) return "";
    const W = 150;
    const H = 30;
    const pad = 5;
    const vals = series.map((p) => p[1]);
    const hi = Math.max(0, ...vals);
    const lo = Math.min(0, ...vals);
    const range = hi - lo || 1;
    const x = (i) => pad + (i / (series.length - 1)) * (W - 2 * pad);
    const y = (v) => pad + ((hi - v) / range) * (H - 2 * pad);
    const pts = series.map((p, i) => `${x(i).toFixed(1)},${y(p[1]).toFixed(1)}`).join(" ");
    const last = vals[vals.length - 1];
    const step = (W - 2 * pad) / (series.length - 1);
    const hits = series
      .map((p, i) => `<rect class="hit" x="${x(i) - step / 2}" y="0" width="${step}" height="${H}" data-tip="${esc(`${clock(p[0] * 1000)}: delta ${p[1] > 0 ? "+" : ""}${num(p[1])}`)}"/>`)
      .join("");
    return `<svg class="sp-spark" viewBox="0 0 ${W} ${H}" role="img" aria-label="Delta lũy kế trong phiên">
      <line class="ref" x1="${pad}" x2="${W - pad}" y1="${y(0)}" y2="${y(0)}"/>
      <polyline class="${last >= 0 ? "pos" : "neg"}" points="${pts}"/>
      <circle class="${last >= 0 ? "pos" : "neg"}" cx="${x(series.length - 1)}" cy="${y(last)}" r="4"/>${hits}</svg>`;
  }

  /* ---------- Mức giá ---------- */

  function levelsHtml() {
    const tr = data.trades && data.trades.ticker === ticker ? data.trades : null;
    if (!tr) return note("Đang tải lệnh khớp…");
    if (tr.error) return `<p class="sp-empty sp-err">${esc(tr.error)}</p>`;
    const t = tr.value;
    if (!t.levels.length) return note("Chưa có lệnh khớp trong phiên.");
    const q = current();
    const va = t.value_area || [];
    const cards = `<div class="sp-cards">
      <div title="Giá bình quân theo khối lượng của mọi lệnh khớp trong phiên"><span>VWAP</span><b>${fmt.price(Math.round(t.vwap), VND)}</b></div>
      <div title="Mức giá khớp nhiều khối lượng nhất"><span>POC</span><b>${fmt.price(t.poc, VND)}</b></div>
      <div title="Khoảng giá gom 70% khối lượng, mở dần từ POC"><span>Vùng 70% KL</span><b>${fmt.price(va[0], VND)} – ${fmt.price(va[1], VND)}</b></div></div>`;
    const how = `<p class="sp-how"><b>Cách đọc:</b> mỗi dòng là một bước giá đã khớp trong phiên ${esc(ddmm(t.day))}. Thanh càng dài khớp càng nhiều;
      phần xanh do bên mua chủ động (mua vào giá chào bán), phần đỏ do bên bán chủ động, phần tím là khớp định kỳ ATO/ATC.
      Dòng tô nền nằm trong vùng 70% khối lượng.</p>`;
    const hasOther = t.other_volume > 0;
    const legend = `<div class="sp-legend"><span><i class="buy"></i>Mua CĐ</span><span><i class="auc"></i>ATO/ATC</span>${hasOther ? `<span><i class="oth"></i>Không rõ</span>` : ""}<span><i class="sell"></i>Bán CĐ</span><span class="muted sp-count">${t.levels.length} mức</span></div>`;
    const max = Math.max(...t.levels.map((l) => l.volume));
    let vwapDone = !isNum(t.vwap);
    const vwapRow = `<tr class="lv-mark"><td colspan="4"><span>VWAP ${fmt.price(Math.round(t.vwap), VND)}</span></td></tr>`;
    let rows = "";
    for (const l of t.levels) {
      if (!vwapDone && t.vwap > l.price) { rows += vwapRow; vwapDone = true; } // giá giảm dần: VWAP nằm giữa hai bước giá
      const seg = (cls, v) => (v > 0 ? `<i class="${cls}" style="flex:${v}"></i>` : "");
      const tags = [l.price === t.poc ? `<em>POC</em>` : "", isNum(q.ref) && l.price === q.ref ? `<em class="tc">TC</em>` : ""].join("");
      const tipText = `${fmt.price(l.price, VND)}: mua CĐ ${num(l.buy)} · bán CĐ ${num(l.sell)} · ATO/ATC ${num(l.auction)}${l.other ? ` · không rõ ${num(l.other)}` : ""} · ${pct(l.pct)}`;
      const inVa = isNum(va[0]) && l.price >= va[0] && l.price <= va[1];
      rows += `<tr class="${inVa ? "in-va" : ""}${l.price === t.poc ? " poc" : ""}" data-tip="${esc(tipText)}">
        <td class="${tone(l.price, q)}">${fmt.price(l.price, VND)}${tags}</td>
        <td class="lv-cell"><span class="lv-bar" style="width:${((l.volume / max) * 100).toFixed(1)}%">${seg("buy", l.buy)}${seg("auc", l.auction)}${seg("oth", l.other)}${seg("sell", l.sell)}</span></td>
        <td>${num(l.volume)}</td><td class="muted">${pct(l.pct, 1)}</td></tr>`;
    }
    if (!vwapDone) rows += vwapRow;
    const table = `<table class="sp-levels"><thead><tr><th>Giá</th><th>Mua CĐ · Bán CĐ</th><th>KL</th><th>%</th></tr></thead><tbody>${rows}</tbody></table>`;
    const glossary = `<div class="sp-gloss">
      <div><b>VWAP</b> Giá bình quân theo khối lượng: tổng (giá × KL) chia tổng KL. Giá trên VWAP là đang cao hơn mức trung bình người mua đã trả trong phiên.</div>
      <div><b>POC</b> Mức giá khớp nhiều khối lượng nhất trong phiên, nơi hai bên đồng thuận nhiều nhất.</div>
      <div><b>Vùng 70% KL</b> Khoảng giá quanh POC gom 70% khối lượng của phiên.</div></div>`;
    return cards + how + legend + table + glossary + `<p class="sp-src muted">Nguồn: lệnh khớp DNSE (lô chẵn), bên chủ động do DNSE ghi. Chỉ để tham khảo, không phải khuyến nghị mua bán.</p>`;
  }

  /* ---------- Theo dõi ----------
   * Mỗi dòng (người dùng yêu cầu 25/12/2026, trước đó chỉ ghi tên mã): 6 chấm kéo đổi thứ tự · mã · đồ thị nhỏ trong ngày · giá · %
   * thay đổi trong phiên. Chuột phải vào dòng: bảng "Xóa khỏi watchlist", "Mở biểu đồ mã".
   * Giá: TradingView làm nền cho mọi mã (cả mã không có realtime), giá khớp DNSE đè lên (Realtime.overlay, owner "watchlist"; mỗi luồng
   * tối đa 50 mã, mã của đầu trang được ưu tiên). Đồ thị nhỏ: nến 5 phút của phiên gần nhất, chỉ tải cho dòng đang thấy; giữa hai lần
   * tải, giá realtime nối vào điểm cuối. Mọi thứ chỉ chạy khi mục Theo dõi đang mở.
   */
  const WATCH_QUOTES_MS = 30000; // hỏi lại giá TradingView (nền) mỗi 30 giây
  const QUOTE_BATCH = 50; // mã mỗi lần hỏi /api/quotes, khớp MAX_QUOTES của api.py
  const SPARK = {
    res: "5", // nến 5 phút
    step: 300, // giây, khớp res
    lookback: 5 * 86400, // giây: lùi 5 ngày để chắc có phiên gần nhất qua cuối tuần, nghỉ lễ
    ttl: 5 * 60000, // tải lại nến sau chừng này
    parallel: 3, // số mã tải nến cùng lúc
    W: 72, H: 22, pad: 2, // khung vẽ (px)
  };
  // Trục ngang của đồ thị nhỏ theo giờ giao dịch (giờ VN, phút trong ngày): 9:00–11:30, 13:00–15:00. Nghỉ trưa không chiếm chỗ; giữa
  // phiên đường mới đi được một phần khung, nhìn là biết phiên tới đâu.
  const SESSION = [[9 * 60, 11 * 60 + 30], [13 * 60, 15 * 60]];
  const SESSION_LEN = SESSION.reduce((s, [a, b]) => s + b - a, 0);
  const GRIP = `<svg viewBox="0 0 10 16" width="10" height="16" aria-hidden="true">${[3, 8, 13]
    .map((cy) => `<circle cx="2.5" cy="${cy}" r="1.6"/><circle cx="7.5" cy="${cy}" r="1.6"/>`).join("")}</svg>`;

  let naming = null; // "create" | "rename": đang hiện ô nhập tên danh mục
  let rowEls = new Map(); // ticker -> phần tử dòng đang hiện
  const quotes = new Map(); // ticker -> dòng TradingView gần nhất
  const sparks = new Map(); // ticker -> { day, pts: [[unix giây, giá]], at, loading }
  const visible = new Set(); // mã có dòng đang thấy (hoặc sắp thấy khi cuộn)
  let refocus = null; // mã cần trả lại con trỏ bàn phím vào 6 chấm sau khi vẽ lại

  function renderWatch() {
    closeMenu(false);
    const top = body.scrollTop;
    const lists = Watchlist.lists;
    const cur = Watchlist.active;
    body.innerHTML = `<div class="sp-pad">
      <h2 class="sp-h">Danh mục theo dõi</h2>
      <div class="wl-bar">
        <select id="wl-select" aria-label="Chọn danh mục">${lists.map((l) => `<option value="${esc(l.id)}"${l.id === cur.id ? " selected" : ""}>${esc(l.name)} (${l.tickers.length})</option>`).join("")}</select>
        <button type="button" data-wl="create" title="Tạo danh mục mới" aria-label="Tạo danh mục mới">＋</button>
        <button type="button" data-wl="rename" title="Đổi tên danh mục" aria-label="Đổi tên danh mục">✎</button>
        <button type="button" data-wl="drop" title="${lists.length > 1 ? "Xóa danh mục này" : "Làm trống danh mục"}" aria-label="Xóa danh mục">🗑</button>
      </div>
      ${naming ? `<form class="wl-form" id="wl-name"><input name="name" maxlength="40" placeholder="Tên danh mục" value="${naming === "rename" ? esc(cur.name) : ""}" aria-label="Tên danh mục"><button type="submit">${naming === "rename" ? "Đổi tên" : "Tạo"}</button><button type="button" data-wl="cancel">Hủy</button></form>` : ""}
      <form class="wl-form" id="wl-add"><input name="q" placeholder="Thêm mã, ví dụ FPT" autocomplete="off" aria-label="Thêm mã vào danh mục"><button type="submit">Thêm</button></form>
      <p class="sp-err" id="wl-err" hidden></p>
      <div id="wl-rows"></div>
      <p class="sp-src muted">Kéo 6 chấm ở đầu dòng để đổi thứ tự (hoặc chọn 6 chấm rồi bấm phím mũi tên lên, xuống). Chuột phải vào một dòng để xóa mã khỏi danh mục hoặc mở biểu đồ. Bấm tên mã để mở biểu đồ ở tab mới. Giá và % thay đổi chạy realtime (DNSE), mã không có realtime lấy giá TradingView; đồ thị nhỏ là giá 5 phút của phiên gần nhất, nét đứt là giá tham chiếu. Danh mục lưu trên trình duyệt này.</p>
    </div>`;
    renderWatchRows();
    body.scrollTop = top;
    const nameBox = body.querySelector("#wl-name input");
    if (nameBox) nameBox.focus();
  }

  function renderWatchRows() {
    const box = $("wl-rows");
    if (!box) return;
    const { tickers } = Watchlist.active;
    rowEls = new Map();
    seen.disconnect();
    visible.clear();
    if (!tickers.length) {
      box.innerHTML = note("Danh mục trống.");
      return;
    }
    box.innerHTML = `<div class="wl-list" role="list" aria-label="Mã trong danh mục">${tickers.map(rowHtml).join("")}</div>`;
    for (const el of box.querySelectorAll(".wl-row")) {
      rowEls.set(el.dataset.ticker, el);
      seen.observe(el);
    }
    for (const t of tickers) paintRow(t);
    if (refocus) {
      box.querySelector(`[data-grip="${CSS.escape(refocus)}"]`)?.focus({ preventScroll: false });
      refocus = null;
    }
  }

  function rowHtml(t) {
    const [ex, sym] = t.split(":");
    return `<div class="wl-row${t === ticker ? " current" : ""}" role="listitem" data-ticker="${esc(t)}">
      <button type="button" class="wl-grip" data-grip="${esc(t)}" title="Kéo để đổi thứ tự · chuột phải: xóa, mở biểu đồ" aria-label="Đổi thứ tự ${esc(sym)}: phím mũi tên lên, xuống">${GRIP}</button>
      <a class="wl-link" href="/symbol/${enc(t)}" target="_blank" rel="noopener" title="Mở biểu đồ ${esc(t)} ở tab mới"><b>${esc(sym)}</b> <span class="muted">${esc(ex)}</span></a>
      <span class="wl-spark"></span><span class="wl-price">—</span><span class="wl-chg">—</span></div>`;
  }

  /* Giá của một mã: TradingView làm nền, giá khớp DNSE đè lên; thiếu tham chiếu thì lấy giá trừ thay đổi (như current()). */
  function watchQuote(t) {
    const d = Realtime.overlay({ ...(quotes.get(t) || {}), ticker: t });
    if (!isNum(d.ref) && isNum(d.price) && isNum(d.change)) return { ...d, ref: d.price - d.change };
    return d;
  }

  const isIndexTicker = (t) => isSector(t) || indexTickers.has(t);

  function paintRow(t) {
    const el = rowEls.get(t);
    if (!el) return;
    const d = watchQuote(t);
    const cls = Realtime.get(t) ? Realtime.colorClass(d) : changeClass(d.change_pct);
    setCell(el.querySelector(".wl-price"), fmt.price(d.price, isIndexTicker(t) ? null : VND), cls);
    setCell(el.querySelector(".wl-chg"), fmt.pct(d.change_pct), cls);
    patch(el.querySelector(".wl-spark"), sparkSvg(t, d));
  }

  function setCell(node, text, cls) {
    if (node.textContent !== text) node.textContent = text;
    const want = `${node.classList[0]} ${cls}`;
    if (node.className !== want) node.className = want;
  }

  // Giá realtime tới dồn dập: gom các dòng cần vẽ lại vào một khung hình.
  const watchDirty = new Set();
  let watchFrame = 0;
  function markWatch(t) {
    watchDirty.add(t);
    if (watchFrame) return;
    watchFrame = requestAnimationFrame(() => {
      watchFrame = 0;
      for (const x of watchDirty) paintRow(x);
      watchDirty.clear();
    });
  }

  Realtime.onQuote((q) => {
    if (state.open !== "watch" || !rowEls.has(q.ticker)) return;
    bumpSpark(q);
    markWatch(q.ticker);
  });

  /* ---- Đồ thị nhỏ trong ngày ---- */

  /* Vị trí (0–1) của thời điểm `sec` (unix giây) trên trục giờ giao dịch. */
  function sessionPos(sec) {
    const m = ((((sec + 7 * 3600) % 86400) + 86400) % 86400) / 60; // phút trong ngày, giờ VN
    let done = 0;
    for (const [a, b] of SESSION) {
      if (m < a) return done / SESSION_LEN;
      if (m <= b) return (done + m - a) / SESSION_LEN;
      done += b - a;
    }
    return 1;
  }

  function sparkSvg(t, d) {
    const s = sparks.get(t);
    if (!s || !s.pts || !s.pts.length) return "";
    const ref = isNum(d.ref) ? d.ref : null;
    const vals = s.pts.map((p) => p[1]).concat(ref === null ? [] : [ref]);
    const hi = Math.max(...vals);
    const lo = Math.min(...vals);
    const range = hi - lo || 1;
    const { W, H, pad } = SPARK;
    const x = (sec) => (pad + sessionPos(sec) * (W - 2 * pad)).toFixed(1);
    const y = (v) => (pad + ((hi - v) / range) * (H - 2 * pad)).toFixed(1);
    const last = s.pts[s.pts.length - 1];
    const pts = s.pts.length > 1 ? s.pts : [[last[0] - SPARK.step, last[1]], last]; // một điểm: vẽ đoạn ngắn cho thấy được
    const cls = ref === null ? "flat" : changeClass(last[1] - ref);
    const refLine = ref === null ? "" : `<line class="ref" x1="0" x2="${W}" y1="${y(ref)}" y2="${y(ref)}"/>`;
    return `<svg class="wl-sparkline ${cls}" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Giá 5 phút phiên ${ddmm(s.day)}">${refLine}<polyline points="${pts.map(([sec, v]) => `${x(sec)},${y(v)}`).join(" ")}"/></svg>`;
  }

  /* Giá khớp mới: sửa điểm cuối (cùng nến 5 phút) hoặc thêm điểm; sang phiên mới thì bắt đầu đường mới. */
  function bumpSpark(q) {
    const s = sparks.get(q.ticker);
    if (!s || !s.pts || !isNum(q.price) || !isNum(q.time)) return;
    const day = dayVN(q.time);
    if (s.day && day < s.day) return;
    if (day !== s.day) {
      s.day = day;
      s.pts = [];
    }
    const at = Math.floor(q.time / 1000 / SPARK.step) * SPARK.step;
    const last = s.pts[s.pts.length - 1];
    if (!last || at > last[0]) s.pts.push([at, q.price]);
    else if (at === last[0]) last[1] = q.price;
  }

  async function loadSpark(t) {
    const s = sparks.get(t) || {};
    s.loading = true;
    sparks.set(t, s);
    try {
      const now = Math.floor(Date.now() / 1000);
      const r = await api(`history/${enc(t)}`, { resolution: SPARK.res, from: now - SPARK.lookback, to: now });
      const candles = (r.candles || []).filter((c) => isNum(c.close));
      const day = candles.length ? dayVN(candles[candles.length - 1].time * 1000) : null; // nến phút: unix giây UTC thật
      s.day = day;
      s.pts = day ? candles.filter((c) => dayVN(c.time * 1000) === day).map((c) => [c.time, c.close]) : [];
      const q = Realtime.get(t);
      if (q) bumpSpark(q); // giá khớp mới hơn nến cuối của nguồn nến
    } catch (_) {
      s.pts = s.pts || []; // mã không có nến phút (chỉ số ngành...): để trống, lần sau thử lại
    }
    s.at = Date.now();
    s.loading = false;
    markWatch(t);
  }

  const sparkQueue = [];
  let sparkRunning = 0;
  function wantSpark(t) {
    const s = sparks.get(t);
    if ((s && (s.loading || Date.now() - s.at < SPARK.ttl)) || sparkQueue.includes(t)) return;
    sparkQueue.push(t);
    pumpSparks();
  }
  function pumpSparks() {
    while (sparkRunning < SPARK.parallel && sparkQueue.length) {
      const t = sparkQueue.shift();
      if (state.open !== "watch" || !visible.has(t)) continue; // đã cuộn qua hoặc đã đóng mục
      sparkRunning++;
      loadSpark(t).finally(() => {
        sparkRunning--;
        pumpSparks();
      });
    }
  }

  // Chỉ tải nến cho dòng đang thấy: danh mục có thể tới 300 mã.
  const seen = new IntersectionObserver((entries) => {
    for (const e of entries) {
      const t = e.target.dataset.ticker;
      if (e.isIntersecting) {
        visible.add(t);
        wantSpark(t);
      } else {
        visible.delete(t);
      }
    }
  }, { root: body, rootMargin: "120px 0px" });

  /* ---- Giá nền TradingView, bật tắt luồng realtime ---- */

  let watchTimer = 0;
  let watchSeq = 0;

  /* Mục Theo dõi mở: nhận giá realtime cho các mã của danh mục, hỏi giá nền ngay rồi định kỳ. Đóng: thôi hết. */
  function syncWatchFeed() {
    clearTimeout(watchTimer);
    const on = state.open === "watch";
    Realtime.watch(on ? Watchlist.active.tickers : [], "watchlist");
    if (!on) {
      watchSeq++;
      seen.disconnect();
      visible.clear();
      sparkQueue.length = 0;
      return;
    }
    loadWatchQuotes();
  }

  async function loadWatchQuotes() {
    clearTimeout(watchTimer);
    const mine = ++watchSeq;
    if (!document.hidden) {
      const list = Watchlist.active.tickers;
      for (let i = 0; i < list.length; i += QUOTE_BATCH) {
        try {
          const { items } = await api("quotes", { symbols: list.slice(i, i + QUOTE_BATCH).join(",") });
          for (const it of items) quotes.set(it.ticker, it);
        } catch (_) { /* lần sau thử lại */ }
        if (mine !== watchSeq) return;
      }
      for (const t of list) markWatch(t);
      for (const t of visible) wantSpark(t); // nến đã cũ hơn SPARK.ttl thì tải lại
    }
    if (mine === watchSeq && state.open === "watch") watchTimer = setTimeout(loadWatchQuotes, WATCH_QUOTES_MS);
  }

  /* ---- Kéo 6 chấm để đổi thứ tự ---- */

  let drag = null; // { ticker, row, moved }
  const EDGE = 28; // px: kéo sát mép trên, dưới của bảng thì bảng tự cuộn
  body.addEventListener("pointerdown", (e) => {
    const grip = e.target.closest("[data-grip]");
    if (!grip || e.button !== 0) return;
    e.preventDefault();
    closeMenu(false);
    grip.setPointerCapture(e.pointerId);
    grip.focus({ preventScroll: true });
    drag = { ticker: grip.dataset.grip, row: grip.closest(".wl-row"), moved: false };
    drag.row.classList.add("dragging");
    document.body.classList.add("wl-dragging");
  });
  body.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const box = body.getBoundingClientRect();
    if (e.clientY < box.top + EDGE) body.scrollTop -= 8;
    else if (e.clientY > box.bottom - EDGE) body.scrollTop += 8;
    // Dòng đang kéo chen vào trước dòng đầu tiên có nửa trên còn ở dưới con trỏ; thả ra mới lưu.
    const list = drag.row.parentElement;
    const next = [...list.children].find((r) => {
      if (r === drag.row) return false;
      const b = r.getBoundingClientRect();
      return e.clientY < b.top + b.height / 2;
    }) || null;
    if (drag.row.nextElementSibling !== next) {
      list.insertBefore(drag.row, next);
      drag.moved = true;
    }
  });
  function endDrag() {
    if (!drag) return;
    const { ticker: t, row, moved } = drag;
    drag = null;
    row.classList.remove("dragging");
    document.body.classList.remove("wl-dragging");
    if (!moved) return;
    refocus = t;
    Watchlist.move(t, [...row.parentElement.children].indexOf(row));
  }
  body.addEventListener("pointerup", endDrag);
  body.addEventListener("pointercancel", endDrag);
  body.addEventListener("lostpointercapture", endDrag);
  body.addEventListener("keydown", (e) => {
    const grip = e.target.closest && e.target.closest("[data-grip]");
    if (!grip || (e.key !== "ArrowUp" && e.key !== "ArrowDown")) return;
    e.preventDefault();
    const t = grip.dataset.grip;
    refocus = t;
    if (!Watchlist.move(t, Watchlist.active.tickers.indexOf(t) + (e.key === "ArrowUp" ? -1 : 1))) refocus = null;
  });

  /* ---- Chuột phải: xóa khỏi danh mục, mở biểu đồ ---- */

  const menu = document.createElement("div");
  menu.className = "wl-menu";
  menu.setAttribute("role", "menu");
  menu.hidden = true;
  document.body.append(menu);
  let menuFor = null; // { ticker, back: phần tử nhận lại con trỏ bàn phím khi đóng }

  body.addEventListener("contextmenu", (e) => {
    const row = e.target.closest(".wl-row");
    if (!row) return;
    e.preventDefault();
    const t = row.dataset.ticker;
    menu.setAttribute("aria-label", `Mã ${t}`);
    menu.innerHTML = `<button type="button" role="menuitem" data-menu="remove" class="danger">Xóa khỏi watchlist</button>
      <button type="button" role="menuitem" data-menu="open">Mở biểu đồ ${esc(t.split(":").pop())}</button>`;
    menu.hidden = false;
    // Mở bằng bàn phím (phím menu, Shift+F10) không có tọa độ chuột: đặt ngay dưới dòng.
    const r = row.getBoundingClientRect();
    const keyboard = !e.clientX && !e.clientY;
    const x = Math.min(keyboard ? r.left + 24 : e.clientX, innerWidth - menu.offsetWidth - 6);
    const y = Math.min(keyboard ? r.bottom : e.clientY, innerHeight - menu.offsetHeight - 6);
    menu.style.left = `${Math.max(6, x)}px`;
    menu.style.top = `${Math.max(6, y)}px`;
    for (const other of body.querySelectorAll(".wl-row.menu-on")) other.classList.remove("menu-on");
    row.classList.add("menu-on");
    menuFor = { ticker: t, back: document.activeElement };
    menu.querySelector("button").focus({ preventScroll: true });
  });

  function closeMenu(restore) {
    if (menu.hidden) return;
    menu.hidden = true;
    for (const row of body.querySelectorAll(".wl-row.menu-on")) row.classList.remove("menu-on");
    const back = menuFor && menuFor.back;
    menuFor = null;
    if (restore && back && back.isConnected) back.focus({ preventScroll: true });
  }

  menu.addEventListener("click", (e) => {
    const b = e.target.closest("[data-menu]");
    if (!b || !menuFor) return;
    const t = menuFor.ticker;
    closeMenu(false);
    if (b.dataset.menu === "remove") Watchlist.remove(t);
    else window.open(`/symbol/${enc(t)}`, "_blank", "noopener"); // như bấm tên mã: tab mới, trang đang xem giữ nguyên
  });
  menu.addEventListener("keydown", (e) => {
    const items = [...menu.querySelectorAll("[data-menu]")];
    const i = items.indexOf(document.activeElement);
    if (e.key === "Escape") {
      e.preventDefault();
      closeMenu(true);
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      items[(i + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length].focus();
    } else if (e.key === "Tab") {
      closeMenu(false);
    }
  });
  document.addEventListener("pointerdown", (e) => { if (!menu.contains(e.target)) closeMenu(false); }, true);
  addEventListener("blur", () => closeMenu(false));
  addEventListener("resize", () => closeMenu(false));
  body.addEventListener("scroll", () => closeMenu(false), true);

  body.addEventListener("change", (e) => {
    if (e.target.id === "wl-select") Watchlist.select(e.target.value);
  });

  body.addEventListener("click", (e) => {
    const act = e.target.closest("[data-wl]");
    if (act) {
      const what = act.dataset.wl;
      if (what === "drop") {
        const cur = Watchlist.active;
        const many = Watchlist.lists.length > 1;
        if (!confirm(many ? `Xóa danh mục "${cur.name}"?` : `Làm trống danh mục "${cur.name}"?`)) return;
        Watchlist.drop(cur.id);
      } else {
        naming = what === "cancel" ? null : what;
        renderWatch();
      }
    }
  });

  body.addEventListener("submit", async (e) => {
    e.preventDefault();
    const err = $("wl-err");
    const fail = (m) => { if (err) { err.textContent = m; err.hidden = !m; } };
    fail("");
    try {
      if (e.target.id === "wl-name") {
        const name = e.target.elements.name.value;
        if (naming === "rename") Watchlist.rename(Watchlist.active.id, name);
        else Watchlist.create(name);
        naming = null;
        renderWatch();
      } else if (e.target.id === "wl-add") {
        const typed = e.target.elements.q.value.trim().toUpperCase();
        if (!typed) return;
        const found = await resolve(typed);
        if (Watchlist.has(found)) throw new Error(`${found} đã có trong danh mục.`);
        Watchlist.add(found);
      }
    } catch (ex) {
      fail(ex.message);
    }
  });

  /* "FPT" hoặc "HOSE:FPT" -> ticker có thật (ưu tiên sàn Việt Nam). */
  async function resolve(typed) {
    const symbol = typed.split(":").pop();
    const { items } = await api("search", { q: symbol });
    const exact = items.filter((it) => it.ticker === typed || it.symbol === typed);
    const found = exact.find((it) => it.ticker === typed) || exact.find((it) => isVN(it.ticker)) || exact[0];
    if (!found) throw new Error(`Không tìm thấy mã ${typed}.`);
    return found.ticker;
  }

  addEventListener(Watchlist.CHANGE, () => {
    if (state.open !== "watch") return;
    renderWatch();
    syncWatchFeed(); // mã thêm, bớt: luồng realtime và giá nền đổi theo
  });
  Watchlist.bind(body); // mọi nút sao trong thanh (đầu bảng Thông tin, bảng Theo dõi): bấm thì thêm, bỏ; tô lại khi danh mục đổi

  /* ---------- Hỏi server ---------- */

  let timer = 0;
  let seq = 0;

  function interval() {
    if (state.open !== "info" || kindOf() !== "stock") return 0;
    const sub = currentSub();
    return sub === "overview" || sub === "book" || sub === "levels" ? LIVE_MS : 0;
  }

  async function settle(promise) {
    try { return { value: await promise }; } catch (e) { return { error: e.message }; }
  }

  async function load(mine) {
    const t = ticker;
    const at = Date.now();
    const sub = currentSub();
    if (sub === "overview") {
      // Sổ lệnh VPS (khối ngoại trong phiên, trần sàn) mỗi lượt; số liệu VNDirect chỉ khi đã cũ hơn OVERVIEW_MS hoặc của mã khác.
      const ov = data.overview;
      const due = !ov || ov.ticker !== t || at - ov.at >= OVERVIEW_MS;
      const [res, book] = await Promise.all([due ? settle(api(`panel/overview/${enc(t)}`)) : null, settle(api(`panel/book/${enc(t)}`))]);
      if (res) data.overview = { ticker: t, at, ...res };
      data.book = { ticker: t, at, error: book.error, value: book.value && book.value.book };
    } else if (sub === "book") {
      const [book, trades] = await Promise.all([settle(api(`panel/book/${enc(t)}`)), settle(api(`panel/trades/${enc(t)}`))]);
      data.book = { ticker: t, at, error: book.error, value: book.value && book.value.book };
      data.trades = { ticker: t, at, ...trades };
    } else {
      data.trades = { ticker: t, at, ...(await settle(api(`panel/trades/${enc(t)}`))) };
    }
    if (mine === seq && t === ticker && state.open === "info") schedule(false, true);
  }

  /* Tải phần đang mở ngay rồi hẹn lần sau; gọi lại (đổi mã, đổi tab) thì bỏ hẹn cũ. */
  async function refresh() {
    clearTimeout(timer);
    const mine = ++seq;
    if (!interval()) return;
    if (!document.hidden) await load(mine);
    if (mine === seq && interval()) timer = setTimeout(refresh, interval());
  }

  document.addEventListener("visibilitychange", () => {
    if (document.hidden || !state.open) return;
    refresh();
    if (state.open === "watch") loadWatchQuotes();
  });

  document.addEventListener("symbolchange", (e) => {
    ticker = e.detail;
    quote = null;
    data.overview = data.book = data.trades = null;
    if (state.open === "info") { renderHead(); renderContent(); }
    if (state.open === "watch") renderWatchRows();
    refresh();
  });

  document.addEventListener("symboldata", (e) => {
    if (e.detail.ticker !== ticker) return;
    const before = kindOf();
    quote = e.detail;
    if (kindOf() !== before) refresh(); // mã lạ hóa ra là chỉ số: thôi hỏi sổ lệnh, khối ngoại
    if (state.open !== "info") return;
    schedule(true, currentSub() === "overview"); // giá realtime: phần Giao dịch đổi theo
  });

  document.addEventListener("chartinfo", (e) => {
    chart = e.detail;
    if (state.open === "info" && currentSub() === "overview") schedule(false, true); // Tổng quan có dòng nguồn nến
  });

  /* ---------- Chú thích khi rê chuột (cột, dòng mức giá, đường delta) ---------- */
  const tip = document.createElement("div");
  tip.className = "sp-tip";
  tip.hidden = true;
  panel.append(tip);
  function hideTip() {
    tip.hidden = true;
    tipAt = null;
  }
  body.addEventListener("pointermove", (e) => {
    const el = e.target.closest("[data-tip]");
    if (!el) { hideTip(); return; }
    tipAt = el;
    tip.textContent = el.dataset.tip;
    tip.hidden = false;
    const box = panel.getBoundingClientRect();
    const x = Math.min(e.clientX - box.left + 12, box.width - tip.offsetWidth - 6);
    tip.style.left = `${Math.max(6, x)}px`;
    tip.style.top = `${e.clientY - box.top + 16}px`;
  });
  body.addEventListener("pointerleave", hideTip);
  body.addEventListener("scroll", hideTip, true);

  setOpen(state.open);
})();
