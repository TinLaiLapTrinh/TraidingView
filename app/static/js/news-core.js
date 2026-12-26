/* Phần dùng chung của tin tức (người dùng yêu cầu 26/12/2026): giờ đăng kiểu "2 giờ trước", HTML một bài, dãy số trang, bỏ dấu
 * để tìm, cho trang Tin tức (news.js) và mục Tin tức ở thanh bên phải trang biểu đồ (news-panel.js). Số liệu: /api/news, /api/news/symbol/<ticker>
 * (services/news.py). Bài chỉ có tiêu đề, tóm tắt, ảnh như RSS của báo; bấm tiêu đề mở bài gốc ở tab mới.
 * Trên trang dùng `esc` của common.js; chạy bằng node (tests/js/news.test.js) không có common.js thì dùng bản thay thế. */
(function (root) {
  "use strict";

  const VN_OFFSET = 7 * 3600 * 1000; // giờ Việt Nam = UTC+7, không đổi giờ mùa hè
  const MINUTE = 60 * 1000;
  const HOUR = 60 * MINUTE;
  const RECENT_HOURS = 6; // trong chừng này giờ thì ghi "N giờ trước", xa hơn thì ghi giờ cụ thể

  /* global esc */
  const escape = typeof esc === "function" ? esc : (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const pad = (n) => String(n).padStart(2, "0");

  /* Ngày, giờ Việt Nam của mốc unix mili giây (không phụ thuộc múi giờ máy). */
  function vnParts(ms) {
    const d = new Date(ms + VN_OFFSET);
    return { y: d.getUTCFullYear(), m: d.getUTCMonth() + 1, d: d.getUTCDate(), hh: d.getUTCHours(), mm: d.getUTCMinutes() };
  }
  const dayNumber = (p) => Date.UTC(p.y, p.m - 1, p.d) / 86400000;

  /* Giờ đăng ngắn: "Vừa xong", "15 phút trước", "3 giờ trước", "Hôm nay 08:30", "Hôm qua 21:10", "12/12 09:04", "12/12/2025".
     Tin ghi 00:00 là nguồn chỉ có ngày (VNDirect ghi tin tạp chí lúc 00:00): chỉ hiện ngày. sec: unix giây; now: mili giây. */
  function when(sec, now = Date.now()) {
    if (typeof sec !== "number" || !Number.isFinite(sec)) return "";
    const ms = sec * 1000;
    const p = vnParts(ms);
    const dateOnly = p.hh === 0 && p.mm === 0;
    const age = now - ms;
    if (!dateOnly && age >= -5 * MINUTE && age < HOUR) return age < MINUTE ? "Vừa xong" : `${Math.max(1, Math.floor(age / MINUTE))} phút trước`;
    if (!dateOnly && age >= HOUR && age < RECENT_HOURS * HOUR) return `${Math.floor(age / HOUR)} giờ trước`;
    const n = vnParts(now);
    const days = dayNumber(n) - dayNumber(p);
    const clock = dateOnly ? "" : ` ${pad(p.hh)}:${pad(p.mm)}`;
    if (days === 0) return dateOnly ? "Hôm nay" : `Hôm nay${clock}`;
    if (days === 1) return `Hôm qua${clock}`;
    if (p.y === n.y) return `${pad(p.d)}/${pad(p.m)}${clock}`;
    return `${pad(p.d)}/${pad(p.m)}/${p.y}`;
  }

  /* Giờ đầy đủ cho chú thích khi rê chuột: "26/12/2026 16:41". */
  function fullTime(sec) {
    if (typeof sec !== "number" || !Number.isFinite(sec)) return "";
    const p = vnParts(sec * 1000);
    return `${pad(p.d)}/${pad(p.m)}/${p.y} ${pad(p.hh)}:${pad(p.mm)}`;
  }

  const safeUrl = (u) => (/^https?:\/\//i.test(String(u || "")) ? String(u) : "");
  const out = (href, text, cls = "") =>
    `<a${cls ? ` class="${cls}"` : ""} href="${escape(href)}" target="_blank" rel="noopener noreferrer">${text}</a>`;

  /* HTML một bài. opts.compact: thanh bên phải (không ảnh, không chip mã); opts.tickers: {mã: ticker} để chip mã mở trang
     biểu đồ; opts.self: mã đang xem (không lặp lại thành chip). */
  function itemHtml(it, opts = {}) {
    const link = safeUrl(it.link);
    if (!link || !it.title) return "";
    const tickers = opts.tickers || {};
    const meta = [`<span class="nw-src">${escape(it.source)}</span>`];
    if (it.kind) meta.push(`<span class="nw-kind">${escape(it.kind)}</span>`);
    else if (it.topic && !opts.compact) meta.push(escape(it.topic));
    const t = when(it.published, opts.now);
    if (t) meta.push(`<time datetime="${new Date(it.published * 1000).toISOString()}" title="${escape(fullTime(it.published))}">${escape(t)}</time>`);
    const also = (it.also || []).filter((a) => safeUrl(a.link));
    if (also.length) meta.push(`cũng đăng: ${also.map((a) => out(safeUrl(a.link), escape(a.source), "nw-also")).join(", ")}`);
    const files = (it.files || []).filter((f) => safeUrl(f.url)).slice(0, 3)
      .map((f) => out(safeUrl(f.url), `Tệp: ${escape(f.name)}`, "nw-file")).join("");
    const syms = opts.compact ? "" : (it.symbols || []).filter((s) => tickers[s] && s !== opts.self).slice(0, 6)
      .map((s) => `<a class="nw-sym" href="/symbol/${encodeURIComponent(tickers[s])}" title="Mở biểu đồ ${escape(s)}">${escape(s)}</a>`).join("");
    const image = !opts.compact && safeUrl(it.image)
      ? `<a class="nw-thumb" href="${escape(link)}" target="_blank" rel="noopener noreferrer" tabindex="-1" aria-hidden="true">` +
        `<img src="${escape(safeUrl(it.image))}" alt="" loading="lazy" referrerpolicy="no-referrer"></a>`
      : "";
    return `<li class="nw-item${image ? " has-thumb" : ""}">${image}<div class="nw-main">` +
      `${out(link, escape(it.title), "nw-title")}` +
      `${it.summary ? `<p class="nw-sum">${escape(it.summary)}</p>` : ""}` +
      `${files ? `<div class="nw-files">${files}</div>` : ""}` +
      `<div class="nw-meta muted">${meta.join(" · ")}${syms ? `<span class="nw-syms">${syms}</span>` : ""}</div>` +
      `</div></li>`;
  }

  /* Bỏ dấu, chữ thường: gõ "ngan hang" vẫn tìm được "Ngân hàng" (cùng cách với fold của services/news.py). */
  function fold(text) {
    return String(text ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/gi, "d").toLowerCase();
  }

  const PAGE_SIDE = 2; // số trang hiện hai bên trang đang xem
  const PAGE_SLOTS = 2 * PAGE_SIDE + 5; // ô của thanh số trang: trang 1, "…", 5 trang giữa, "…", trang cuối

  /* Thanh số trang: ít trang thì hiện hết, nhiều thì 1 … 4 5 [6] 7 8 … 59 (null là "…"). Luôn PAGE_SLOTS ô để thanh không
     đổi độ dài khi bấm qua lại; "…" chỉ thay từ hai trang trở lên (một trang thì hiện luôn số đó). */
  function pageList(page, pages) {
    const range = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i);
    if (pages <= PAGE_SLOTS) return range(1, Math.max(1, pages));
    const edge = PAGE_SLOTS - 2; // số trang liền nhau khi đang ở gần đầu hoặc cuối
    if (page <= edge - PAGE_SIDE) return [...range(1, edge), null, pages];
    if (page > pages - (edge - PAGE_SIDE)) return [1, null, ...range(pages - edge + 1, pages)];
    return [1, null, ...range(page - PAGE_SIDE, page + PAGE_SIDE), null, pages];
  }

  const api = { when, fullTime, itemHtml, fold, pageList };
  root.NewsCore = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
