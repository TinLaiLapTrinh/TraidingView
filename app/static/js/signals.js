/* Trang Tín hiệu: server luôn tự lọc và theo dõi (services/signals.py), trang chỉ hiện kết quả, không có cấu hình, không quét tay
 * (người dùng chốt 26/12/2026).
 *
 *   Thẻ "Đang theo dõi": mục đang mở, mỗi thông tin một cột. Thẻ "Đã loại gần đây": 20 mục gần nhất đã chốt lời hoàn toàn hoặc
 *   chấm dứt, vẫn theo dõi giá sau khi đóng. Bấm vào mã: dữ liệu đã báo và lịch sử thay đổi của mã (địa chỉ #HOSE:FPT, nút Back
 *   của trình duyệt quay lại danh sách). Ô ↗ cạnh mã mở biểu đồ ở tab mới. Sửa tay được ghi chú (mọi mục) và mục tiêu (mục đang
 *   theo dõi chưa bán 1/2, nút ✎ ở góc số).
 *
 * Dữ liệu: sự kiện "signalsupdate" của js/signal-watch.js (hỏi /api/signals mỗi phút, đồng thời báo khi có thay đổi), nên trang
 * không tự hỏi thêm. Giá hiện tại: realtime DNSE (Realtime.watch) nếu có; không thì mục đang theo dõi lấy giá lúc quét, mục đã
 * đóng lấy giá đóng cửa mới nhất của kho (now_price).
 */
(function () {
  "use strict";

  const NOTE_MAX = 255; // như NOTE_MAX của services/signals.py
  const $ = (id) => document.getElementById(id);
  const el = {
    error: $("sg-error"), list: $("sg-list"), detail: $("sg-detail"), summary: $("sg-summary"), head: $("sg-head"),
    rows: $("sg-rows"), status: $("sg-status"), nActive: $("sg-n-active"), nClosed: $("sg-n-closed"),
    tabs: document.querySelectorAll(".sg-tab"),
  };
  const CLOSE_LABEL = { target: "Chốt lời hoàn toàn", removed: "Chấm dứt" }; // như CLOSE_LABEL của services/signals.py
  const EVENT_LABEL = {
    buy: "Báo mua", add: "Báo gia tăng", stop: "Cắt lỗ", target: "Mục tiêu", half: "Bán 1/2", close: "Đóng", note: "Ghi chú",
  };
  // Ô vuông có mũi tên chỉ lên góc: mở biểu đồ ở tab mới
  const EXT_ICON = '<svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true"><path d="M9.5 2.5h4v4M13.5 2.5 7.5 8.5' +
    'M11.5 9.5v3a1 1 0 0 1-1 1h-7a1 1 0 0 1-1-1v-7a1 1 0 0 1 1-1h3" fill="none" stroke="currentColor" stroke-width="1.5" ' +
    'stroke-linecap="round" stroke-linejoin="round"/></svg>';

  let data = null;
  let tab = "active";
  let editing = null; // đang sửa ghi chú / mục tiêu: bảng không vẽ lại (giá realtime, làm mới mỗi phút) để khỏi mất chữ đang gõ
  let fromList = false; // đã bấm mã từ danh sách: "← Danh sách" lùi lại một bước như nút Back

  const timeText = (iso) => (iso ? new Date(iso).toLocaleString("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—");
  const vnd = (v) => fmt.price(v, "VND");
  const pctOf = (a, b) => (isNum(a) && isNum(b) && b ? (a / b - 1) * 100 : null);
  const sub = (text, cls = "") => `<span class="sg-sub ${cls}">${text}</span>`;

  async function send(method, path, body) {
    const res = await fetch(`/api/${path}`, {
      method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body),
    });
    let out = null;
    try { out = await res.json(); } catch (_) { /* không phải JSON */ }
    if (!res.ok) {
      const err = new Error((out && out.error) || `Lỗi ${res.status}`);
      err.status = res.status;
      throw err;
    }
    return out;
  }

  function showErr(msg) {
    el.error.textContent = msg || "";
    el.error.hidden = !msg;
  }

  /* ---------- Giá ---------- */
  function livePrice(e) {
    const q = typeof Realtime !== "undefined" ? Realtime.get(e.ticker) : null;
    return q && isNum(q.price) ? q.price : null;
  }

  // Giá hiện tại và có phải giá realtime không
  function nowOf(e) {
    const rt = livePrice(e);
    if (rt !== null) return { price: rt, live: true };
    return { price: e.status === "active" ? e.last_price : (isNum(e.now_price) ? e.now_price : null), live: false };
  }

  // Một ô hai dòng (người dùng chọn 26/12/2026): giá ở trên, % lời / lỗ ở dưới
  const priceCell = (price, pct, { live = false, now = false } = {}) =>
    `<td class="num${now ? " sg-now" : ""}">${vnd(price)}` +
    `${live ? ' <span class="fl-pill" title="Giá realtime DNSE">RT</span>' : ""}` +
    `<span class="sg-pl ${changeClass(pct)}">${fmt.pct(pct)}</span></td>`;

  /* ---------- Ô dùng chung ---------- */
  function symCell(e) {
    return `<td class="sg-symcell"><div class="sg-sym">` +
      `<button type="button" class="sg-open" data-open="${esc(e.ticker)}" title="Xem dữ liệu đã báo và lịch sử thay đổi">${esc(e.symbol)}</button>` +
      `<a class="sg-ext" href="/symbol/${encodeURIComponent(e.ticker)}" target="_blank" rel="noopener" title="Mở biểu đồ ${esc(e.symbol)} ở tab mới" ` +
      `aria-label="Mở biểu đồ ${esc(e.symbol)} ở tab mới">${EXT_ICON}</a></div>` +
      `<div class="muted sg-name" title="${esc(e.name || "")}">${esc(e.name || e.exchange)}</div>` +
      `<span class="sg-sub" title="Thời điểm báo">Báo ${timeText(e.signaled_at)}</span></td>`;
  }

  const kindText = (e) => (e.kind === "add" ? "Gia tăng" : esc(e.strategy_name || "Mua"));

  function stopCell(e) {
    const p = pctOf(e.stop, e.price);
    return `<td class="num sg-stop">${vnd(e.stop)}${p !== null ? sub(fmt.pct(p)) : ""}</td>`;
  }

  function targetCell(e) {
    const tip = e.target_manual
      ? `Tự chỉnh (tự tính: ${vnd(e.target_auto)}${e.target_src ? `, ${e.target_src}` : ""})`
      : (e.target_src ? `Mục tiêu tự tính: ${e.target_src}` : "");
    const pen = e.status === "active" && !e.half_price
      ? `<button type="button" class="sg-pen${e.target_manual ? " on" : ""}" data-target="${e.id}" title="Sửa mục tiêu" ` +
        `aria-label="Sửa mục tiêu ${esc(e.symbol)}">✎</button>`
      : "";
    const p = pctOf(e.target, e.price);
    return `<td class="num sg-target"><span title="${esc(tip)}">${vnd(e.target)}</span>${pen}` +
      `${p !== null ? sub(fmt.pct(p) + (e.target_manual ? " · tự chỉnh" : "")) : ""}</td>`;
  }

  const noteCell = (e) => `<td class="sg-note"><button type="button" class="sg-note-btn" data-note="${e.id}" title="Bấm để sửa ghi chú">` +
    `${e.note ? esc(e.note) : '<span class="muted">+ Thêm ghi chú</span>'}</button></td>`;

  const delCell = (e) => `<td class="sg-delcell"><button type="button" class="sg-del" data-del="${e.id}" ` +
    `aria-label="Xóa ${esc(e.symbol)} khỏi danh sách">✕</button></td>`;

  /* ---------- Hai thẻ: cột và dòng ----------
   * Người dùng chọn 26/12/2026: bỏ cột Chiến lược, Đã bán 1/2 (xem khi bấm vào mã); ngày báo nằm dưới mã; giá hiện tại và lời / lỗ
   * chung một ô; cắt lỗ sau kháng cự; số căn giữa, chữ căn trái. Tiêu đề: [chữ, là cột số]. */
  const two = (a, b) => `${a}<span class="sg-sub">${b}</span>`;
  const HEADS = {
    active: [["Mã"], ["Giá vào", 1], ["Mục tiêu", 1], ["Hỗ trợ", 1], ["Kháng cự", 1], ["Cắt lỗ", 1],
      [two("Giá hiện tại", "Lời / lỗ"), 1], ["Ghi chú"], [""]],
    closed: [["Mã"], ["Kết quả"], ["Giá vào", 1], [two("Giá đóng", "Lời / lỗ"), 1], [two("Giá hiện tại", "Sau khi đóng"), 1],
      ["Lý do, ghi chú"], [""]],
  };

  function activeRow(e) {
    const n = nowOf(e);
    return `<tr class="${e.kind === "add" ? "sg-add" : ""}">` + symCell(e) +
      `<td class="num">${vnd(e.price)}</td>` +
      targetCell(e) +
      `<td class="num sg-sup">${vnd(e.support)}</td>` +
      `<td class="num sg-res">${vnd(e.resistance)}</td>` +
      stopCell(e) +
      priceCell(n.price, SignalCore.changeOf(e, n.price), { live: n.live, now: true }) +
      noteCell(e) + delCell(e) + "</tr>";
  }

  function closedRow(e) {
    const n = nowOf(e);
    const win = e.status === "target";
    return `<tr class="sg-removed">` + symCell(e) +
      `<td><span class="sg-state ${win ? "win" : "off"}">${win ? "✓" : "✕"} ${CLOSE_LABEL[e.status] || esc(e.status)}</span>` +
      `<span class="sg-sub">Đóng ${timeText(e.removed_at)}</span></td>` +
      `<td class="num">${vnd(e.price)}</td>` +
      priceCell(e.last_price, SignalCore.changeOf(e, e.last_price)) +
      priceCell(n.price, pctOf(n.price, e.last_price), { live: n.live, now: true }) +
      noteCell(e) + delCell(e) + "</tr>";
  }

  const avgOf = (xs) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);

  function renderRows() {
    const entries = data.entries || [];
    const active = entries.filter((e) => e.status === "active");
    const done = entries.filter((e) => e.status !== "active");
    el.nActive.textContent = String(active.length);
    el.nClosed.textContent = String(done.length);
    for (const b of el.tabs) {
      const on = b.dataset.tab === tab;
      b.classList.toggle("on", on);
      b.setAttribute("aria-selected", on ? "true" : "false");
    }

    if (tab === "active") {
      const avg = avgOf(active.map((e) => SignalCore.changeOf(e, nowOf(e).price)).filter(isNum));
      el.summary.innerHTML = `<span><strong>${active.length}</strong> mục (${new Set(active.map((e) => e.ticker)).size} mã)</span>` +
        `<span>Đã bán 1/2 <strong class="up">${active.filter((e) => e.half_price).length}</strong></span>` +
        `<span>Lời / lỗ bình quân <strong class="${changeClass(avg)}">${fmt.pct(avg)}</strong></span>`;
    } else {
      const avg = avgOf(done.map((e) => SignalCore.changeOf(e, e.last_price)).filter(isNum));
      el.summary.innerHTML = `<span>Chốt lời hoàn toàn <strong class="up">${done.filter((e) => e.status === "target").length}</strong></span>` +
        `<span>Chấm dứt <strong class="down">${done.filter((e) => e.status === "removed").length}</strong></span>` +
        `<span>Lời / lỗ bình quân <strong class="${changeClass(avg)}">${fmt.pct(avg)}</strong></span>`;
    }

    if (editing) return; // đang sửa: giữ nguyên bảng, lưu hoặc bỏ xong mới vẽ lại
    const heads = HEADS[tab];
    el.head.innerHTML = `<tr>${heads.map(([t, num]) => `<th${num ? ' class="num"' : ""}>${t || '<span class="sr-only">Xóa</span>'}</th>`).join("")}</tr>`;
    const list = tab === "active" ? active : done;
    el.rows.innerHTML = list.length
      ? list.map(tab === "active" ? activeRow : closedRow).join("")
      : `<tr><td class="empty" colspan="${heads.length}">${tab === "active"
        ? "Chưa có mục nào đang theo dõi. Server tự quét trong phiên và báo khi có điểm mua."
        : `Chưa có mục nào đã loại (giữ tối đa ${data.limits.max_closed} mục gần nhất).`}</td></tr>`;
  }

  /* ---------- Trạng thái quét (chân trang) ---------- */
  function renderStatus() {
    const st = data.state || {};
    const lim = data.limits || {};
    const last = st.last;
    const parts = [`Luôn tự động: quét ${lim.scan_every} phút một lần trong phiên (${esc(lim.session)}, thứ Hai – thứ Sáu), ngoài giờ ` +
      "quét lại khi kho có phiên mới." + (lim.live
      ? " Giữa hai lần quét, giá realtime chạm cắt lỗ hoặc mục tiêu thì xử lý và báo ngay."
      : " Chưa có DNSE nên cắt lỗ, mục tiêu chỉ xét ở các lần quét.")];
    if (st.running) parts.push("<strong>Đang quét…</strong>");
    if (last) {
      const lv = last.live || {};
      const src = lv.used ? `giá trong phiên VPS lúc ${esc(lv.time)}` : "nến cuối ngày";
      parts.push(`Lần quét gần nhất ${timeText(last.at)}: ${fmt.num(last.matched, 0)} mã đạt điểm mua / ${fmt.num(last.scanned, 0)} mã · ${src}` +
        (st.next_scan ? ` · lần kế tiếp khoảng ${esc(st.next_scan)}` : ""));
    } else {
      parts.push("Chưa quét lần nào.");
    }
    const lc = st.live_check || {};
    if (lc.at) parts.push(`Xem giá realtime lúc ${timeText(lc.at)} (${fmt.num(lc.checked, 0)} mã có giá khớp hôm nay)`);
    let html = parts.map((p) => `<div>${p}</div>`).join("");
    if (st.error) html += `<div class="down">Lỗi lần quét trước: ${esc(st.error)}</div>`;
    for (const w of (last && last.warnings) || []) html += `<div class="fl-warn-line">⚠ ${esc(w)}</div>`;
    el.status.innerHTML = html;
  }

  /* ---------- Xem một mã: dữ liệu đã báo, lịch sử thay đổi ---------- */
  const openTicker = () => decodeURIComponent(location.hash.slice(1));

  function fact(label, value, extra = "") {
    return `<div class="sg-fact"><dt>${label}</dt><dd>${value}${extra ? ` ${sub(extra)}` : ""}</dd></div>`;
  }

  function cardHtml(e) {
    const active = e.status === "active";
    const n = nowOf(e);
    const state = active
      ? `<span class="sg-state on">● Đang theo dõi</span>`
      : `<span class="sg-state ${e.status === "target" ? "win" : "off"}">${e.status === "target" ? "✓" : "✕"} ${CLOSE_LABEL[e.status] || esc(e.status)}</span>`;
    const facts = [];
    const add = (cond, ...args) => { if (cond) facts.push(fact(...args)); };
    add(e.signaled_at, "Ngày báo", timeText(e.signaled_at));
    add(isNum(e.price), "Giá vào", vnd(e.price));
    add(isNum(e.stop), "Cắt lỗ", vnd(e.stop), fmt.pct(pctOf(e.stop, e.price)));
    add(isNum(e.target), "Mục tiêu", vnd(e.target),
      [fmt.pct(pctOf(e.target, e.price)), e.target_manual ? "tự chỉnh" : e.target_src].filter(Boolean).map(esc).join(" · "));
    add(isNum(e.support), "Hỗ trợ", vnd(e.support));
    add(isNum(e.resistance), "Kháng cự", vnd(e.resistance));
    add(isNum(e.atr), "ATR lúc báo", vnd(e.atr));
    add(e.half_price, "Đã bán 1/2", vnd(e.half_price), timeText(e.half_at));
    if (active) {
      add(isNum(n.price), "Giá hiện tại", vnd(n.price) + (n.live ? " RT" : ""));
      const ch = SignalCore.changeOf(e, n.price);
      add(isNum(ch), "Lời / lỗ", `<span class="${changeClass(ch)}">${fmt.pct(ch)}</span>`);
    } else {
      add(isNum(e.last_price), "Giá đóng", vnd(e.last_price), timeText(e.removed_at));
      const ch = SignalCore.changeOf(e, e.last_price);
      add(isNum(ch), "Lời / lỗ", `<span class="${changeClass(ch)}">${fmt.pct(ch)}</span>`);
      const after = pctOf(n.price, e.last_price);
      add(isNum(n.price), "Giá hiện tại", vnd(n.price) + (n.live ? " RT" : ""), isNum(after) ? `${fmt.pct(after)} sau khi đóng` : "");
    }
    const hist = e.history || [];
    return `<article class="sg-card">` +
      `<header class="sg-card-head"><strong>${kindText(e)}</strong>${state}</header>` +
      `<dl class="sg-facts">${facts.join("")}</dl>` +
      (e.exit_rule ? `<p class="sg-line"><span class="muted">Cách thoát:</span> ${esc(e.exit_rule)}</p>` : "") +
      (e.note ? `<p class="sg-line"><span class="muted">Ghi chú:</span> ${esc(e.note)}</p>` : "") +
      (hist.length ? `<h3 class="sg-h3">Lịch sử thay đổi</h3><ol class="sg-hist">${hist.map((h) =>
        `<li><time>${timeText(h.at)}</time><span class="sg-hk">${esc(EVENT_LABEL[h.kind] || h.kind)}</span>` +
        `<span class="sg-ht">${esc(h.text)}</span></li>`).join("")}</ol>` : "") +
      `</article>`;
  }

  function renderDetail() {
    const ticker = openTicker();
    const list = ticker && data ? data.entries.filter((e) => e.ticker === ticker) : [];
    if (!list.length) { // không có dữ liệu về mã này: không hiện, về danh sách
      el.detail.hidden = true;
      el.list.hidden = false;
      if (ticker && data) history.replaceState(null, "", location.pathname + location.search);
      return false;
    }
    if (editing) return true;
    const e0 = list[0];
    el.detail.innerHTML = `<div class="sg-dhead"><button type="button" class="sg-back" data-back>← Danh sách</button>` +
      `<h2 class="sg-dtitle">${esc(e0.symbol)} <span class="muted">${esc(e0.name || "")} · ${esc(e0.exchange)}</span></h2>` +
      `<a class="sg-ext sg-ext-lg" href="/symbol/${encodeURIComponent(ticker)}" target="_blank" rel="noopener">${EXT_ICON} Biểu đồ</a></div>` +
      list.map(cardHtml).join("");
    el.detail.hidden = false;
    el.list.hidden = true;
    return true;
  }

  function render() {
    if (!data) return;
    showErr("");
    renderStatus();
    renderRows();
    renderDetail();
    // Theo dõi giá cả mục đã đóng (giá sau khi đóng)
    if (typeof Realtime !== "undefined") Realtime.watch([...new Set(data.entries.map((e) => e.ticker))]);
  }

  /* ---------- Sửa tại chỗ: ghi chú và mục tiêu. Enter hoặc bấm ra ngoài để lưu, Esc để bỏ ---------- */
  function editInPlace(target, box, save) {
    editing = true;
    target.replaceWith(box);
    box.focus();
    box.select();
    let done = false;
    const finish = async (keep) => {
      if (done) return;
      done = true;
      if (keep) {
        try {
          const out = await save(box.value.trim());
          if (out) data = out;
        } catch (err) {
          showErr(err.message);
        }
      }
      editing = null;
      renderRows();
    };
    box.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); finish(true); }
      if (ev.key === "Escape") { ev.preventDefault(); finish(false); }
    });
    box.addEventListener("blur", () => finish(true));
  }

  const entryOf = (id) => data && data.entries.find((x) => String(x.id) === String(id));

  function editNote(btn) {
    const entry = entryOf(btn.dataset.note);
    if (!entry) return;
    const box = document.createElement("textarea");
    box.className = "sg-note-edit";
    box.maxLength = NOTE_MAX;
    box.rows = 3;
    box.value = entry.note || "";
    box.setAttribute("aria-label", `Ghi chú của ${entry.symbol}`);
    editInPlace(btn, box, (note) => (note === (entry.note || "") ? null : send("PUT", `signals/${entry.id}/note`, { note })));
  }

  function editTarget(btn) {
    const entry = entryOf(btn.dataset.target);
    if (!entry) return;
    const cell = btn.closest("td");
    const box = document.createElement("input");
    box.type = "text"; // ô chữ tự chèn dấu chấm ngăn nghìn khi gõ (common.js, vnNum)
    box.inputMode = "numeric";
    box.dataset.num = "int";
    box.className = "sg-target-edit";
    box.value = entry.target ? vnNum.input(Math.round(entry.target)) : "";
    box.placeholder = "đồng";
    box.title = "Mục tiêu (đồng, ví dụ 31.500). Xóa trống rồi Enter: trả về mục tiêu tự tính";
    box.setAttribute("aria-label", `Mục tiêu của ${entry.symbol} (đồng)`);
    const wrap = document.createElement("span");
    cell.replaceChildren(wrap);
    editInPlace(wrap, box, (raw) => {
      const target = vnNum.parse(raw);
      if (Number.isNaN(target)) throw new Error("Mục tiêu phải là số đồng, ví dụ 31.500");
      if (target === null && !entry.target_manual) return null; // đang là số tự tính, xóa trống: không đổi gì
      if (target !== null && Math.abs(target - Math.round(entry.target || 0)) < 0.5) return null; // không sửa số
      return send("PUT", `signals/${entry.id}/target`, { target });
    });
  }

  /* ---------- Sự kiện ---------- */
  window.addEventListener("signalsupdate", (e) => {
    if (e.detail && e.detail.error) {
      showErr(e.detail.status === 503 ? e.detail.error : `Không tải được danh sách tín hiệu: ${e.detail.error}`);
      if (!data) el.rows.innerHTML = '<tr><td class="empty">Chưa tải được danh sách (xem lỗi phía trên).</td></tr>';
      return;
    }
    data = e.detail;
    render();
  });
  if (typeof Realtime !== "undefined") {
    Realtime.onQuote(debounce(() => { if (data) { renderRows(); renderDetail(); } }, 300));
  }
  window.addEventListener("hashchange", () => { if (data) renderDetail(); window.scrollTo(0, 0); });

  for (const b of el.tabs) {
    b.addEventListener("click", () => {
      if (editing || b.dataset.tab === tab) return;
      tab = b.dataset.tab;
      if (data) renderRows();
    });
  }

  el.detail.addEventListener("click", (e) => {
    if (!e.target.closest("[data-back]")) return;
    if (fromList) {
      fromList = false;
      history.back();
    } else { // mở thẳng bằng địa chỉ có #: không lùi ra khỏi trang
      history.replaceState(null, "", location.pathname + location.search);
      renderDetail();
    }
  });

  el.rows.addEventListener("click", async (e) => {
    if (e.target.closest(".sg-note-edit, .sg-target-edit")) return;
    const open = e.target.closest("[data-open]");
    if (open) {
      fromList = true;
      location.hash = open.dataset.open;
      return;
    }
    const pen = e.target.closest("[data-target]");
    if (pen) return editTarget(pen);
    const note = e.target.closest("[data-note]");
    if (note) return editNote(note);
    const del = e.target.closest("[data-del]");
    if (del) {
      const entry = entryOf(del.dataset.del);
      if (!entry || !confirm(`Xóa mục ${entry.symbol} (${entry.kind === "add" ? "gia tăng" : "mua"} giá ${vnd(entry.price)}) khỏi danh sách?`)) return;
      try {
        data = await send("DELETE", `signals/${entry.id}`);
        render();
      } catch (err) {
        showErr(err.message);
      }
    }
  });

  SignalWatch.refresh();
})();
