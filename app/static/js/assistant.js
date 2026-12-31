/* Trợ lý AI trên trang biểu đồ: khung chat, thông báo khi phân tích xong.
 *
 * Chỗ đặt: trang có thanh bên phải (stock-panel.js) thì trợ lý là mục cuối "Trợ lý AI" của thanh dọc, khung chat nằm trong bảng
 * bên phải (người dùng yêu cầu 24/12/2026, trước đó là nút tròn góc trái dưới). Mở, đóng đi qua window.SidePanel và sự kiện
 * "sidepanel" của stock-panel.js; khung do file này dựng một lần và giữ nguyên khi đổi sang mục khác, nên chữ đang chạy không mất.
 * Trang không có thanh đó (mã nước ngoài vẽ bằng widget TradingView) vẫn dùng nút tròn góc trái dưới.
 *
 * Bấm nút: mở khung. Không tự gửi gì (người dùng yêu cầu 25/12/2026, trước đó chưa có chat của mã đang xem là tự gửi ngay): khung
 * trống có nút "Phân tích <mã>", bấm mới gửi kèm ngữ cảnh: số liệu ô biểu đồ đang chọn (AssistantCore.snapshot), server ghép thêm
 * thông tin mã và số liệu cơ bản (services/assistant.py).
 * Câu trả lời chạy nền trên server: đóng khung, sang tab trình duyệt khác, kể cả rời trang, nó vẫn chạy tiếp và được lưu.
 * Xong mà khung đang đóng (hoặc tab đang ẩn, hoặc khung đang mở chat khác) thì nổi thông báo
 * "Bản phân tích FPT của trợ lý đã hoàn tất"; bấm vào mở đúng chat đó. Tin chưa xong lúc rời trang nằm trong localStorage
 * (PENDING_KEY): lần mở trang sau hỏi lại server và báo.
 * Nút đồng hồ: lịch sử chat (lưu ở database), tìm theo chữ, lọc theo mã đang xem. Model chọn ở đầu khung, nhớ trong trình duyệt.
 */

(function () {
  "use strict";

  const CONFIG = window.ASSISTANT || {};
  if (!CONFIG.enabled || !window.AssistantCore) return;
  const Core = window.AssistantCore;

  const MODEL_KEY = "stockboard.assistant.model";
  const PENDING_KEY = "stockboard.assistant.pending";
  const TOAST_MS = 9000; // thông báo tự ẩn sau chừng này (đếm khi tab đang hiện, dừng khi rê chuột)
  const SLOW_MS = 20000; // chưa có chữ sau chừng này: nhắc là model suy nghĩ lâu, đóng khung cũng được
  const MAX_PENDING = 20;
  const NEAR_BOTTOM = 80; // px: người đọc đang ở gần cuối thì tự cuộn theo chữ mới
  const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const SECTOR = (window.APP && window.APP.sectorExchange) || "NGANH";

  const remember = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch (_) { /* hết chỗ: thôi */ } };
  const recall = (key) => { try { return JSON.parse(localStorage.getItem(key) || "null"); } catch (_) { return null; } };

  async function post(path, body) {
    const res = await fetch(`/api/${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    let data = null;
    try { data = await res.json(); } catch (_) { /* không phải JSON */ }
    if (!res.ok) {
      const err = new Error((data && data.error) || `Lỗi ${res.status}`);
      err.status = res.status;
      throw err;
    }
    return data;
  }

  const ticker = () => window.APP.ticker;
  const isSector = (t) => String(t || "").startsWith(SECTOR + ":");
  const labelOf = (c) => (c && c.title ? c.title.split(" · ")[0] : String(ticker()).split(":").pop());
  const seconds = (ms) => (ms / 1000).toLocaleString("vi-VN", { maximumFractionDigits: 1 });
  function ago(ms) {
    const s = Math.max(0, (Date.now() - ms) / 1000);
    if (s < 60) return "vừa xong";
    if (s < 3600) return `${Math.floor(s / 60)} phút trước`;
    if (s < 86400) return `${Math.floor(s / 3600)} giờ trước`;
    return new Date(ms).toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric" });
  }

  /* ---------- Dựng giao diện ---------- */

  // Ba cây nến nhỏ: hình của trợ lý, ở nút tròn và ảnh đại diện trong khung chat.
  const CANDLES = `<svg class="ai-candles" viewBox="0 0 32 32" aria-hidden="true">
      <g class="c c1"><path d="M8 7v18"/><rect x="5.5" y="11" width="5" height="9" rx="1.2"/></g>
      <g class="c c2"><path d="M16 4v20"/><rect x="13.5" y="8" width="5" height="11" rx="1.2"/></g>
      <g class="c c3"><path d="M24 9v18"/><rect x="21.5" y="13" width="5" height="9" rx="1.2"/></g>
    </svg>`;
  const ICON = {
    close: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>`,
    min: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14"/></svg>`,
    history: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/></svg>`,
    spark: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/></svg>`,
    send: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12l16-8-6 16-2.5-6.5z"/><path d="M11.5 13.5L20 4"/></svg>`,
    check: `<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path class="tick" d="M7 12.5l3.2 3.2L17 9"/></svg>`,
    warn: `<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M12 7v6M12 16.5v.5"/></svg>`,
    back: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg>`,
  };

  // Nút "Trợ lý AI" của thanh bên phải (symbol.html dựng sẵn). Không có thanh đó thì dựng nút tròn góc trái dưới.
  const railBtn = document.querySelector('#side-rail [data-side="ai"]');
  const sideBox = railBtn && document.getElementById("side-panel");
  const docked = !!(sideBox && window.SidePanel);

  let btn = railBtn;
  if (!docked) {
    btn = document.createElement("button");
    btn.type = "button";
    btn.className = "ai-fab";
    btn.setAttribute("aria-expanded", "false");
    btn.setAttribute("aria-controls", "ai-panel");
    btn.setAttribute("aria-label", "Mở trợ lý AI phân tích biểu đồ");
    btn.innerHTML = `
      <span class="ai-fab-glow" aria-hidden="true"></span>
      <span class="ai-fab-ring" aria-hidden="true"></span>
      <span class="ai-fab-core">${CANDLES}<span class="ai-fab-x">${ICON.close}</span></span>
      <span class="ai-spark s1" aria-hidden="true">✦</span><span class="ai-spark s2" aria-hidden="true">✦</span>
      <span class="ai-badge" hidden></span>
      <span class="ai-fab-label" aria-hidden="true">Trợ lý AI</span>`;
  }
  const BTN_TITLE = btn.title;

  const panel = document.createElement("section");
  panel.className = docked ? "ai-panel docked" : "ai-panel";
  panel.id = "ai-panel";
  panel.setAttribute("role", docked ? "region" : "dialog");
  panel.setAttribute("aria-label", "Trợ lý AI");
  panel.hidden = true;
  const groups = {};
  for (const m of CONFIG.models || []) (groups[m.provider_name] = groups[m.provider_name] || []).push(m);
  panel.innerHTML = `
    <header class="ai-head">
      <span class="ai-avatar">${CANDLES}</span>
      <div class="ai-title"><strong>Trợ lý StockBoard</strong><span class="ai-sub"></span></div>
      <button type="button" class="ai-icon" data-act="new" title="Phân tích mới với số liệu đang xem" aria-label="Phân tích mới">${ICON.spark}</button>
      <button type="button" class="ai-icon" data-act="history" title="Lịch sử chat" aria-label="Lịch sử chat" aria-pressed="false">${ICON.history}</button>
      ${docked ? "" : `<button type="button" class="ai-icon" data-act="close" title="Thu nhỏ (Esc). Trợ lý vẫn chạy tiếp, xong sẽ báo" aria-label="Thu nhỏ">${ICON.min}</button>`}
    </header>
    <div class="ai-model">
      <label for="ai-model">Model</label>
      <select id="ai-model">${Object.entries(groups)
        .map(([name, list]) => `<optgroup label="${esc(name)}">${list.map((m) => `<option value="${esc(m.id)}">${esc(m.name)}</option>`).join("")}</optgroup>`)
        .join("")}</select>
      <span class="ai-model-note muted"></span>
    </div>
    <div class="ai-body">
      <div class="ai-chat" aria-live="polite"></div>
      <div class="ai-history" hidden>
        <div class="ai-history-bar">
          <input type="search" placeholder="Tìm trong lịch sử chat…" aria-label="Tìm trong lịch sử chat" maxlength="100">
          <label class="ai-only"><input type="checkbox" checked> Chỉ mã đang xem</label>
        </div>
        <ul class="ai-history-list"></ul>
      </div>
    </div>
    <div class="ai-chips" hidden></div>
    <form class="ai-form">
      <textarea rows="1" maxlength="2000" placeholder="Hỏi thêm trợ lý…" aria-label="Câu hỏi cho trợ lý"></textarea>
      <button type="submit" class="ai-send" aria-label="Gửi câu hỏi" title="Gửi (Enter)">${ICON.send}</button>
    </form>`;

  const toasts = document.createElement("div");
  toasts.className = docked ? "ai-toasts docked" : "ai-toasts";
  toasts.setAttribute("aria-live", "polite");
  if (docked) {
    sideBox.append(panel);
    document.body.append(toasts);
  } else {
    document.body.append(panel, btn, toasts);
  }

  const $ = (sel) => panel.querySelector(sel);
  const chatBox = $(".ai-chat");
  const historyBox = $(".ai-history");
  const historyList = $(".ai-history-list");
  const searchInput = $(".ai-history-bar input[type=search]");
  const onlyBox = $(".ai-only input");
  const chips = $(".ai-chips");
  const form = $(".ai-form");
  const input = form.querySelector("textarea");
  const sendBtn = form.querySelector(".ai-send");
  const modelSelect = $("#ai-model");
  const badge = btn.querySelector(".ai-badge");

  /* ---------- Model ---------- */

  const known = (id) => (CONFIG.models || []).some((m) => m.id === id);
  modelSelect.value = known(recall(MODEL_KEY)) ? recall(MODEL_KEY) : CONFIG.default;
  const modelOf = (id) => (CONFIG.models || []).find((m) => m.id === id);
  function syncModel() {
    const m = modelOf(modelSelect.value);
    $(".ai-model-note").textContent = m ? m.note : "";
  }
  modelSelect.addEventListener("change", () => { remember(MODEL_KEY, modelSelect.value); syncModel(); });
  syncModel();

  /* ---------- Trạng thái ---------- */

  let chat = null; // chat đang hiện: { id, ticker, title, context, messages }
  let starting = false; // đang tạo chat mới (chờ server)
  const streams = new Map(); // id tin trả lời -> EventSource
  const texts = new Map(); // id tin trả lời -> chữ đã nhận (để vẽ lại khi mở chat đó)
  let pending = (recall(PENDING_KEY) || []).filter((p) => p && Number.isInteger(p.id));
  const savePending = () => remember(PENDING_KEY, pending.slice(-MAX_PENDING));
  const isOpen = () => !panel.hidden && panel.classList.contains("open");
  const watching = () => streams.size > 0;

  function syncFab() {
    btn.classList.toggle("busy", watching());
    if (docked) {
      btn.title = watching() ? "Trợ lý AI đang phân tích, xong sẽ báo" : BTN_TITLE;
      placeToasts();
      return;
    }
    btn.classList.toggle("open", isOpen());
    btn.setAttribute("aria-expanded", String(isOpen()));
    toasts.classList.toggle("beside", isOpen()); // khung đang mở: thông báo nổi bên phải khung, không che chữ
    btn.setAttribute("aria-label", isOpen() ? "Thu nhỏ trợ lý AI" : watching() ? "Trợ lý AI đang phân tích, bấm để xem" : "Mở trợ lý AI phân tích biểu đồ");
  }

  /* Thanh bên phải: thông báo nổi ở góc phải dưới, sát bên trái thanh dọc; bảng bên phải đang mở (trợ lý hay mục khác) thì sát
     bên trái bảng để không che chữ. Vị trí đổi theo cỡ cửa sổ, toàn màn hình, nên tính lại mỗi lần đổi mục và mỗi lần báo. */
  function placeToasts() {
    if (!docked) return;
    const edge = (sideBox.hidden ? railBtn.parentElement : sideBox).getBoundingClientRect().left;
    const width = toasts.offsetWidth || 360;
    toasts.style.right = `${Math.max(12, Math.min(innerWidth - width - 12, innerWidth - edge + 12))}px`;
  }

  /* ---------- Mở, đóng khung ---------- */

  let quiet = false; // đang mở bằng code (bấm thông báo): không đặt con trỏ vào ô nhập
  function open() {
    if (isOpen()) return;
    if (docked) {
      quiet = true;
      try { window.SidePanel.open("ai"); } finally { quiet = false; }
      return;
    }
    panel.hidden = false;
    requestAnimationFrame(() => {
      panel.classList.add("open");
      syncFab();
    });
    badge.hidden = true;
    badge.textContent = "";
  }

  function close() {
    if (docked) {
      if (window.SidePanel.current === "ai") window.SidePanel.open(null);
      return;
    }
    if (panel.hidden) return;
    panel.classList.remove("open");
    syncFab();
    const done = () => { if (!panel.classList.contains("open")) panel.hidden = true; };
    if (REDUCED) done();
    else setTimeout(done, 260);
  }

  /* Người dùng vừa mở khung: không tự gửi phân tích. Chưa có chat thì syncHead hiện nút "Phân tích <mã>" (syncIntro); chat của mã
     khác thì hiện dải gợi ý phân tích mã đang xem (syncOther). */
  function afterOpen() {
    syncHead();
    focusInput();
  }

  if (docked) {
    // stock-panel.js đổi mục (bấm nút thanh dọc, hoặc open/close ở trên): hiện hay ẩn khung theo đó.
    document.addEventListener("sidepanel", (e) => {
      const on = e.detail.open === "ai";
      placeToasts();
      if (on === isOpen()) return;
      panel.hidden = !on;
      panel.classList.toggle("open", on);
      syncFab();
      if (!on) return;
      badge.hidden = true;
      badge.textContent = "";
      if (!quiet) afterOpen();
    });
  } else {
    btn.addEventListener("click", () => {
      if (isOpen()) return close();
      open();
      afterOpen();
    });
  }

  function focusInput() {
    if (!historyBox.hidden) return;
    setTimeout(() => input.focus({ preventScroll: true }), REDUCED ? 0 : 200);
  }

  /* ---------- Ngữ cảnh từ biểu đồ ---------- */

  function buildView() {
    const page = window.ChartPage;
    const cell = page && page.active;
    const quote = typeof Realtime !== "undefined" && Realtime.get ? Realtime.get(ticker()) : null;
    if (!cell || cell.ticker !== ticker()) return Core.snapshot({ quote });
    return Core.snapshot({
      res: cell.res,
      adjusted: cell.adjusted,
      candles: cell.candles || [],
      forecast: page.forecastRows ? page.forecastRows() : [],
      outlook: page.outlookRows ? page.outlookRows() : [],
      quote,
    });
  }

  /* ---------- Gửi ---------- */

  // Nút "Phân tích <mã>": bản phân tích đủ cấu trúc. Gắn thẳng làm onclick được (không nhận tham số).
  function startAnalysis() {
    return startChat(null);
  }

  /* Chat mới với số liệu biểu đồ đang xem. question null: câu của nút Phân tích; có chữ: câu người dùng tự gõ (chat tự do). */
  async function startChat(question) {
    if (starting) return;
    starting = true;
    showChat();
    if (question && input.value.trim() === question) { // bấm Thử lại sau lỗi: câu đã trả về ô nhập thì dọn đi
      input.value = "";
      autosize();
    }
    const t = ticker();
    const view = buildView();
    const label = isSector(t) ? "chỉ số ngành" : t.split(":").pop();
    // Hiện ngay câu hỏi và dấu "đang gõ" trong lúc chờ server dựng ngữ cảnh (TradingView, kho dữ liệu).
    chat = { id: null, ticker: t, title: `${label} · …`, messages: [] };
    chatBox.innerHTML = "";
    appendMessage({ id: "tmp-q", role: "user", content: question || `Phân tích ${label}`, status: "done" }, { view });
    appendMessage({ id: "tmp-a", role: "assistant", content: "", status: "running", model_name: modelOf(modelSelect.value)?.name });
    syncHead();
    const body = { ticker: t, model: modelSelect.value, view };
    if (question) body.content = question;
    try {
      const data = await post("assistant/chats", body);
      chat = data;
      renderChat({ view });
      const reply = data.messages.find((m) => m.role === "assistant");
      if (reply) track(reply, data);
    } catch (e) {
      chat = null;
      chatBox.innerHTML = "";
      appendMessage({ id: "tmp-e", role: "assistant", status: "error", error: e.message, content: "" },
        { retry: () => startChat(question) });
      if (question && !input.value) { // trả câu đã gõ về ô nhập, sửa lại hoặc gửi lại được
        input.value = question;
        autosize();
      }
    } finally {
      starting = false;
      syncHead();
    }
  }

  async function send(text) {
    const question = text.trim();
    if (!question || starting) return;
    if (!chat || !chat.id) { // chưa có chat: câu đầu tiên mở chat mới kèm số liệu biểu đồ
      input.value = "";
      autosize();
      chips.hidden = true;
      return startChat(question);
    }
    if (chat.messages.some((m) => m.status === "running")) return say("Trợ lý đang trả lời câu trước, đợi xong rồi hỏi tiếp.");
    input.value = "";
    autosize();
    chips.hidden = true;
    const tmp = { id: "tmp-q", role: "user", content: question, status: "done" };
    appendMessage(tmp);
    try {
      const data = await post(`assistant/chats/${chat.id}/messages`, { content: question, model: modelSelect.value });
      chatBox.querySelector('[data-id="tmp-q"]')?.remove();
      for (const m of data.messages) {
        chat.messages.push(m);
        appendMessage(m);
        if (m.role === "assistant" && m.status === "running") track(m, chat);
      }
      chat.updated_at = data.chat.updated_at;
    } catch (e) {
      chatBox.querySelector('[data-id="tmp-q"]')?.remove();
      input.value = question;
      autosize();
      say(e.message, true);
    }
  }

  /* ---------- Theo dõi câu trả lời (SSE) ---------- */

  function track(msg, ofChat) {
    if (streams.has(msg.id)) return;
    if (!pending.some((p) => p.id === msg.id)) {
      pending.push({ id: msg.id, chat: ofChat.id, label: labelOf(ofChat) });
      savePending();
    }
    const es = new EventSource(`/api/assistant/messages/${msg.id}/stream`);
    streams.set(msg.id, es);
    syncFab();
    es.addEventListener("snapshot", (e) => { texts.set(msg.id, JSON.parse(e.data).text); paint(msg.id); });
    es.addEventListener("delta", (e) => { texts.set(msg.id, (texts.get(msg.id) || "") + JSON.parse(e.data).text); paint(msg.id); });
    es.addEventListener("end", (e) => finish(JSON.parse(e.data)));
    es.onerror = async () => {
      if (es.readyState !== EventSource.CLOSED) return; // trình duyệt tự nối lại
      stop(msg.id);
      try { finish(await api(`assistant/messages/${msg.id}`)); } catch (err) { if (err.status === 404) dropPending(msg.id); }
    };
  }

  function stop(id) {
    const es = streams.get(id);
    if (es) es.close();
    streams.delete(id);
    syncFab();
  }

  function dropPending(id) {
    pending = pending.filter((p) => p.id !== id);
    savePending();
  }

  /* Câu trả lời xong (hoặc lỗi): cập nhật khung nếu đang hiện chat đó, báo nếu người dùng không nhìn thấy. */
  function finish(msg) {
    if (msg.status === "running") return; // hỏi lại sau khi luồng đứt mà tin vẫn chạy: chờ luồng mới
    const p = pending.find((x) => x.id === msg.id);
    stop(msg.id);
    texts.delete(msg.id);
    dropPending(msg.id);
    const shown = chat && chat.id === msg.chat_id;
    if (shown) {
      const k = chat.messages.findIndex((m) => m.id === msg.id);
      if (k >= 0) chat.messages[k] = { ...chat.messages[k], ...msg };
      replaceMessage(msg);
      syncChips();
    }
    if (!shown || !isOpen() || document.hidden) {
      notify(msg, (p && p.label) || labelOf(msg));
    }
  }

  /* ---------- Thông báo ---------- */

  function notify(msg, label) {
    const ok = msg.status === "done";
    placeToasts();
    if (!isOpen()) {
      badge.hidden = false;
      badge.textContent = String((Number(badge.textContent) || 0) + 1);
    }
    const el = document.createElement("button");
    el.type = "button";
    el.className = `ai-toast ${ok ? "ok" : "fail"}`;
    el.innerHTML = `
      <span class="ai-toast-icon">${ok ? ICON.check : ICON.warn}</span>
      <span class="ai-toast-text">
        <strong>${ok ? `Bản phân tích ${esc(label)} của trợ lý đã hoàn tất` : `Trợ lý chưa phân tích xong ${esc(label)}`}</strong>
        <span>${ok ? `Bấm để xem${msg.model_name ? ` · ${esc(msg.model_name)}` : ""}` : esc(msg.error || "Có lỗi khi gọi mô hình")}</span>
      </span>
      <span class="ai-toast-x" aria-hidden="true">${ICON.close}</span>
      <span class="ai-toast-bar" aria-hidden="true"></span>`;
    toasts.appendChild(el);
    let left = TOAST_MS;
    let last = performance.now();
    let held = false;
    el.addEventListener("pointerenter", () => { held = true; el.classList.add("held"); });
    el.addEventListener("pointerleave", () => { held = false; el.classList.remove("held"); last = performance.now(); });
    const bar = el.querySelector(".ai-toast-bar");
    const remove = () => {
      el.classList.add("out");
      setTimeout(() => el.remove(), REDUCED ? 0 : 320);
    };
    const tick = (now) => {
      if (!el.isConnected || el.classList.contains("out")) return;
      if (!held && !document.hidden) left -= now - last; // tab ẩn: chưa đếm, quay lại vẫn còn thấy thông báo
      last = now;
      bar.style.transform = `scaleX(${Math.max(0, left / TOAST_MS)})`;
      if (left <= 0) return remove();
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
    el.addEventListener("click", (e) => {
      remove();
      if (e.target.closest(".ai-toast-x")) return;
      openChat(msg.chat_id);
    });
  }

  /* ---------- Vẽ chat ---------- */

  function syncHead() {
    const sub = $(".ai-sub");
    if (!historyBox.hidden) sub.textContent = "Lịch sử chat";
    else if (chat && chat.title) sub.textContent = chat.title;
    else sub.textContent = String(ticker()).split(":").pop();
    const viewing = isSector(ticker()) ? "chỉ số ngành này" : String(ticker()).split(":").pop();
    input.placeholder = chat && chat.id ? `Hỏi thêm về ${labelOf(chat)}…` : `Hỏi trợ lý về ${viewing}…`;
    const running = !!(chat && chat.messages && chat.messages.some((m) => m.status === "running"));
    sendBtn.disabled = running || starting;
    input.disabled = starting;
    syncOther();
    syncIntro();
  }

  /* Khung trống (chưa có chat, chưa gửi gì): lời giới thiệu và nút phân tích mã đang xem. */
  function syncIntro() {
    let box = chatBox.querySelector(".ai-intro");
    const show = !chat && !starting && historyBox.hidden && !chatBox.querySelector(".ai-msg");
    if (!show) return box && box.remove();
    const label = isSector(ticker()) ? "chỉ số ngành này" : ticker().split(":").pop();
    if (box && box.dataset.label === label) return;
    if (!box) {
      box = document.createElement("div");
      box.className = "ai-intro";
      chatBox.append(box);
    }
    box.dataset.label = label;
    box.innerHTML = `<span class="ai-avatar">${CANDLES}</span>
      <p>Trợ lý đọc số liệu của biểu đồ đang xem (nến, chỉ báo, giá realtime). Bấm nút dưới đây để phân tích, hoặc gõ câu hỏi bất kỳ vào ô bên dưới.</p>
      <button type="button">${ICON.spark} Phân tích ${esc(label)}</button>`;
    box.querySelector("button").onclick = startAnalysis;
  }

  /* Đang xem mã khác với mã của chat: gợi ý phân tích mã đó. */
  function syncOther() {
    let bar = chatBox.querySelector(".ai-other");
    const other = chat && chat.id && chat.ticker !== ticker() && historyBox.hidden;
    if (!other) return bar && bar.remove();
    const label = isSector(ticker()) ? "chỉ số ngành này" : ticker().split(":").pop();
    if (!bar) {
      bar = document.createElement("div");
      bar.className = "ai-other";
      chatBox.prepend(bar);
    }
    bar.innerHTML = `<span>Biểu đồ đang xem <strong>${esc(label)}</strong></span><button type="button">${ICON.spark} Phân tích ${esc(label)}</button>`;
    bar.querySelector("button").onclick = startAnalysis;
  }

  function contextNote(view) {
    if (!view) return "Ngữ cảnh đã gửi kèm";
    const parts = [`${view.candles.length} nến`, `${view.indicators.length} chỉ báo`];
    if (view.quote) parts.push("giá realtime");
    if (view.forecast.length) parts.push("dự phóng");
    if (view.outlook && view.outlook.length) parts.push("tổng hợp");
    return `Ngữ cảnh: ${parts.join(" · ")}`;
  }

  function messageHtml(m, extra = {}) {
    if (m.role === "user") {
      const first = chat && chat.messages && chat.messages[0] && chat.messages[0].id === m.id;
      const ctx = (first && chat.context) || extra.view
        ? `<details class="ai-ctx"><summary>${esc(contextNote(extra.view))}</summary>${chat && chat.context ? `<pre>${esc(chat.context)}</pre>` : `<pre class="muted">Đang dựng ngữ cảnh…</pre>`}</details>`
        : "";
      return `<div class="ai-bubble">${esc(m.content)}</div>${ctx}`;
    }
    const avatar = `<span class="ai-avatar sm">${CANDLES}</span>`;
    if (m.status === "error") {
      return `${avatar}<div class="ai-bubble err"><strong>Chưa trả lời được.</strong> ${esc(m.error || "")}
        ${extra.retry || canRetry(m) ? `<button type="button" class="ai-retry">${ICON.spark} Thử lại</button>` : ""}</div>`;
    }
    const text = m.status === "running" ? texts.get(m.id) ?? m.content : m.content;
    if (m.status === "running" && !text) {
      return `${avatar}<div class="ai-bubble typing"><span class="dots"><i></i><i></i><i></i></span><span class="ai-phase">${esc(phaseText(m))}</span></div>`;
    }
    const meta = m.status === "done"
      ? `<div class="ai-meta">${esc(m.model_name || "")}${m.finished_at && m.created_at ? ` · ${seconds(m.finished_at - m.created_at)} giây` : ""}${m.note ? `<br>${esc(m.note)}` : ""}</div>`
      : "";
    return `${avatar}<div class="ai-bubble md${m.status === "running" ? " live" : ""}">${Core.markdown(text)}</div>${meta}`;
  }

  const startedAt = new Map(); // id tin -> lúc bắt đầu chờ trên trang này
  function phaseText(m) {
    const t0 = startedAt.get(m.id) || (startedAt.set(m.id, Date.now()), Date.now());
    if (typeof m.id !== "number") return "Đang gửi ngữ cảnh cho trợ lý…";
    return Date.now() - t0 > SLOW_MS
      ? "Model này suy nghĩ lâu. Cứ thu nhỏ khung, xong trợ lý sẽ báo."
      : "Trợ lý đang đọc biểu đồ và suy nghĩ…";
  }
  // Đổi câu chờ khi quá SLOW_MS mà chưa có chữ.
  setInterval(() => {
    for (const el of chatBox.querySelectorAll(".ai-bubble.typing .ai-phase")) {
      const id = Number(el.closest(".ai-msg").dataset.id);
      const m = chat && chat.messages.find((x) => x.id === id);
      if (m) el.textContent = phaseText(m);
    }
  }, 2000);

  function canRetry(m) {
    if (!chat || !chat.messages) return false;
    const k = chat.messages.findIndex((x) => x.id === m.id);
    return k > 0 && k === chat.messages.length - 1;
  }

  function nearBottom() {
    return chatBox.scrollHeight - chatBox.scrollTop - chatBox.clientHeight < NEAR_BOTTOM;
  }

  function appendMessage(m, extra = {}) {
    const stick = nearBottom();
    const el = document.createElement("div");
    el.className = `ai-msg ${m.role === "user" ? "user" : "bot"}`;
    el.dataset.id = m.id;
    el.innerHTML = messageHtml(m, extra);
    bindMessage(el, m, extra);
    chatBox.appendChild(el);
    if (stick || m.role === "user") chatBox.scrollTop = chatBox.scrollHeight;
    return el;
  }

  function bindMessage(el, m, extra) {
    const retry = el.querySelector(".ai-retry");
    if (!retry) return;
    retry.addEventListener("click", () => {
      if (extra.retry) return extra.retry();
      const k = chat.messages.findIndex((x) => x.id === m.id);
      const question = k > 0 ? chat.messages[k - 1] : null;
      if (!question) return;
      if (k === 1) return startAnalysis(); // câu đầu: dựng lại ngữ cảnh với số liệu mới nhất
      send(question.content);
    });
  }

  function replaceMessage(m) {
    const el = chatBox.querySelector(`.ai-msg[data-id="${m.id}"]`);
    if (!el) return;
    const stick = nearBottom();
    el.innerHTML = messageHtml(m);
    el.classList.toggle("settled", m.status !== "running"); // xong: viền sáng lên một lần
    bindMessage(el, m, {});
    if (stick) chatBox.scrollTop = chatBox.scrollHeight;
    syncHead();
  }

  // Chữ mới tới dồn dập: vẽ lại tối đa mỗi khung hình một lần.
  const dirty = new Set();
  let frame = 0;
  function paint(id) {
    dirty.add(id);
    if (frame) return;
    frame = requestAnimationFrame(() => {
      frame = 0;
      for (const mid of dirty) {
        const m = chat && chat.messages && chat.messages.find((x) => x.id === mid);
        if (m && m.status === "running") replaceMessage(m);
      }
      dirty.clear();
    });
  }

  function renderChat(extra = {}) {
    chatBox.innerHTML = "";
    if (!chat) return;
    for (const m of chat.messages) appendMessage(m, m.role === "user" && m === chat.messages[0] ? extra : {});
    chatBox.scrollTop = chatBox.scrollHeight;
    syncHead();
    syncChips();
  }

  /* Gợi ý câu hỏi tiếp, sau khi bản phân tích đầu xong. */
  function syncChips() {
    const ready = chat && chat.id && chat.messages.length && chat.messages.every((m) => m.status !== "running") &&
      chat.messages[chat.messages.length - 1].status === "done";
    chips.hidden = !ready || !historyBox.hidden;
    if (!ready) return;
    const list = isSector(chat.ticker)
      ? ["Mã nào đang dẫn dắt nhóm?", "Hỗ trợ, kháng cự của chỉ số ngành?", "Rủi ro lớn nhất của nhóm?"]
      : ["Hỗ trợ, kháng cự gần nhất?", "Kịch bản cho tuần tới?", "Rủi ro lớn nhất là gì?"];
    chips.innerHTML = list.map((q) => `<button type="button">${esc(q)}</button>`).join("");
  }
  chips.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (b) send(b.textContent);
  });

  function say(text, bad) {
    const el = document.createElement("div");
    el.className = `ai-note${bad ? " bad" : ""}`;
    el.textContent = text;
    chatBox.appendChild(el);
    chatBox.scrollTop = chatBox.scrollHeight;
    setTimeout(() => el.remove(), 5000);
  }

  /* ---------- Mở một chat đã lưu ---------- */

  let chatSeq = 0;
  async function openChat(id) {
    const mine = ++chatSeq;
    open();
    showChat();
    if (!(chat && chat.id === id)) {
      chatBox.innerHTML = `<div class="ai-note">Đang mở chat…</div>`;
      try {
        const data = await api(`assistant/chats/${id}`);
        if (mine !== chatSeq) return;
        chat = data;
      } catch (e) {
        if (mine !== chatSeq) return;
        chatBox.innerHTML = "";
        return say(e.message, true);
      }
    }
    renderChat();
    for (const m of chat.messages) if (m.role === "assistant" && m.status === "running") track(m, chat);
    focusInput();
  }

  /* ---------- Lịch sử ---------- */

  function showChat() {
    historyBox.hidden = true;
    chatBox.hidden = false;
    form.hidden = false;
    $('[data-act="history"]').setAttribute("aria-pressed", "false");
    syncHead();
  }

  function showHistory() {
    historyBox.hidden = false;
    chatBox.hidden = true;
    form.hidden = true;
    chips.hidden = true;
    $('[data-act="history"]').setAttribute("aria-pressed", "true");
    syncHead();
    loadHistory();
    setTimeout(() => searchInput.focus({ preventScroll: true }), 50);
  }

  let historySeq = 0;
  async function loadHistory() {
    const mine = ++historySeq;
    historyList.innerHTML = `<li class="ai-note">Đang tải…</li>`;
    try {
      const { items } = await api("assistant/chats", {
        ticker: onlyBox.checked ? ticker() : "",
        q: searchInput.value.trim(),
        limit: 50,
      });
      if (mine !== historySeq) return;
      historyList.innerHTML = items.length
        ? items.map((c) => `<li><button type="button" data-id="${c.id}">
            <span class="ai-h-top"><strong>${esc(c.title)}</strong><span class="muted">${esc(ago(c.updated_at))}</span></span>
            <span class="ai-h-preview">${esc((c.preview || "Chưa có câu trả lời").replace(/[#*_`>|]/g, "").slice(0, 140))}</span>
            <span class="ai-h-meta muted">${esc(c.model_name || "")} · ${c.count} tin</span>
          </button></li>`).join("")
        : `<li class="ai-note">${searchInput.value.trim() ? "Không tìm thấy chat nào." : "Chưa có chat nào. Bấm ✦ để phân tích, hoặc gõ câu hỏi."}</li>`;
    } catch (e) {
      if (mine !== historySeq) return;
      historyList.innerHTML = `<li class="ai-note bad">${esc(e.message)}</li>`;
    }
  }
  searchInput.addEventListener("input", debounce(loadHistory, 300));
  onlyBox.addEventListener("change", loadHistory);
  historyList.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-id]");
    if (b) openChat(Number(b.dataset.id));
  });

  /* ---------- Nút đầu khung, ô nhập ---------- */

  panel.querySelector(".ai-head").addEventListener("click", (e) => {
    const act = e.target.closest("[data-act]")?.dataset.act;
    if (act === "close") close();
    else if (act === "new") startAnalysis();
    else if (act === "history") {
      if (historyBox.hidden) showHistory();
      else { showChat(); syncChips(); focusInput(); }
    }
  });

  function autosize() {
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 120)}px`;
  }
  input.addEventListener("input", autosize);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      form.requestSubmit();
    }
  });
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    send(input.value);
  });

  // Phím gõ trong khung là của khung: không để trang biểu đồ bắt chữ vào ô tìm mã hay Esc thu nhỏ biểu đồ.
  panel.addEventListener("keydown", (e) => {
    e.stopPropagation();
    if (e.key === "Escape") {
      e.preventDefault();
      close();
      btn.focus();
    }
  });

  // Đổi mã trên biểu đồ: đầu khung và gợi ý "Phân tích <mã mới>" theo.
  document.addEventListener("symbolchange", syncHead);

  // Nút "Hỏi AI" trên ô Tổng hợp của Dự phóng giá (chart-indicators.js): người dùng tự bấm thì mới gọi mô hình.
  document.addEventListener("assistant-ask", () => {
    open();
    startAnalysis();
  });

  /* ---------- Mở trang: hỏi lại các tin chưa xong lúc rời trang trước ---------- */

  async function resume() {
    for (const p of [...pending]) {
      try {
        const msg = await api(`assistant/messages/${p.id}`);
        if (msg.status === "running") track(msg, { id: msg.chat_id, title: msg.title });
        else finish(msg);
      } catch (e) {
        if (e.status === 404) dropPending(p.id);
      }
    }
  }
  syncHead();
  resume();
})();
