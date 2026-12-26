/* Mục Tin tức của thanh bên phải trang biểu đồ, nút ngay dưới Trợ lý AI (người dùng yêu cầu 26/12/2026).
 * Cổ phiếu: tin về doanh nghiệp từ /api/news/symbol/<ticker> (services/news.py): tin doanh nghiệp CafeF, công bố thông tin,
 * quyền cổ đông, báo cáo phân tích của VNDirect, bài báo nhắc mã. Chỉ số ngành (NGANH:...): tin của nhóm; chỉ số thị trường:
 * tin mới của các báo. stock-panel.js dựng khung (#sp-news) khi mở mục này rồi báo sự kiện "sidepanel"; file này vẽ và hỏi
 * server: chỉ khi mục đang mở và trang đang hiện, tải lại sau REFRESH_MS. Đổi mã (sự kiện "symbolchange") thì tải tin mã mới. */
(function () {
  "use strict";

  const panel = document.getElementById("side-panel");
  if (!panel || !window.SidePanel) return;
  const body = panel.querySelector(".sp-body");

  const REFRESH_MS = 5 * 60 * 1000; // server giữ tin theo mã 5 phút
  // Lọc trong mục: tin báo chí, hay tin của chính doanh nghiệp và sàn (VNDirect ghi nhóm tin ở `kind`)
  const FILINGS = new Set(["Công bố thông tin", "Quyền cổ đông", "Báo cáo phân tích"]);
  const FILTERS = [
    ["all", "Tất cả", ""],
    ["press", "Báo chí", "Bài của các báo về doanh nghiệp"],
    ["filing", "Công bố", "Công bố thông tin, quyền cổ đông (cổ tức, phát hành), báo cáo phân tích: VNDirect"],
  ];
  const KEY = "stockboard.newsPanel"; // bộ lọc đang chọn: "all" | "press" | "filing"

  let ticker = window.APP.ticker;
  let filter = (() => { try { const v = localStorage.getItem(KEY); return FILTERS.some(([k]) => k === v) ? v : "all"; } catch (_) { return "all"; } })();
  let data = null; // {ticker, at, value | error}
  let seq = 0;
  let timer = 0;

  const isOpen = () => window.SidePanel.current === "news";
  const box = () => body.querySelector("#sp-news");
  const symbolOf = (t) => String(t || "").split(":").pop();
  const vnExchanges = new Set([...(window.APP.historyExchanges || [])]);
  const supported = (t) => vnExchanges.has(String(t || "").split(":")[0]);
  const note = (text, cls = "sp-empty") => `<p class="${cls} muted">${esc(text)}</p>`;
  const keep = (it) => filter === "all" || (filter === "filing") === FILINGS.has(it.kind);

  function heading(v) {
    if (!v) return `Tin tức · ${symbolOf(ticker)}`;
    if (v.scope === "group") return `Tin nhóm ${v.group}`;
    if (v.scope === "market") return "Tin thị trường";
    return `Tin tức · ${v.symbol || symbolOf(ticker)}`;
  }

  function render() {
    const el = box();
    if (!el || !isOpen()) return;
    if (!supported(ticker)) {
      el.innerHTML = `<div class="sp-pad"><h2 class="sp-h">Tin tức</h2>${note("Tin tức chỉ có cho mã sàn HOSE, HNX, UPCOM.")}</div>`;
      return;
    }
    const d = data && data.ticker === ticker ? data : null;
    const v = d && d.value;
    let html = `<div class="sp-pad sp-news-head"><h2 class="sp-h">${esc(heading(v))}</h2>`;
    if (!v || v.scope === "company") {
      html += `<div class="sp-news-filter" role="group" aria-label="Lọc tin">` + FILTERS.map(([k, label, tip]) =>
        `<button type="button" class="chip${k === filter ? " active" : ""}" data-news-filter="${k}" aria-pressed="${k === filter}"` +
        `${tip ? ` title="${esc(tip)}"` : ""}>${label}</button>`).join("") + `</div>`;
    } else {
      html += note(v.scope === "group"
        ? "Chỉ số ngành không có tin riêng: đây là tin các báo có nhắc mã hoặc từ khóa của nhóm."
        : "Chỉ số không có tin riêng: đây là tin mới nhất của các báo.", "sp-news-note");
    }
    html += `</div>`;
    if (!d) html += note("Đang tải…");
    else if (d.error) html += note(d.error, "sp-err");
    else {
      const rows = v.items.filter(keep);
      html += rows.length
        ? `<ol class="nw-list compact">${rows.map((it) => NewsCore.itemHtml(it, { compact: true, tickers: v.tickers, self: v.symbol })).join("")}</ol>`
        : note(filter === "all" ? "Chưa có tin nào." : "Không có tin loại này trong các tin gần đây.");
      html += sourceLine(v);
    }
    el.innerHTML = html;
  }

  /* Dòng nguồn cuối mục: nguồn đọc được và nguồn lỗi (tin vẫn hiện từ các nguồn còn lại). */
  function sourceLine(v) {
    const names = v.scope === "company"
      ? (v.sources || []).map((s) => (s.ok ? s.name : `${s.name} (lỗi: ${s.error})`)).join(", ")
      : (v.sources || []).map((s) => s.name).join(", ");
    return `<p class="sp-src muted">Nguồn: ${esc(names)}. Bấm tiêu đề để đọc bài gốc.</p>`;
  }

  async function load() {
    clearTimeout(timer);
    const mine = ++seq;
    const t = ticker;
    if (!isOpen() || !supported(t)) return;
    if (!document.hidden) {
      let got;
      try {
        got = { ticker: t, at: Date.now(), value: await api(`news/symbol/${encodeURIComponent(t)}`) };
      } catch (e) {
        got = { ticker: t, at: Date.now(), error: e.message };
      }
      if (mine !== seq || t !== ticker) return; // đã đổi mã hoặc đóng mục trong lúc chờ
      data = got;
      render();
    }
    if (mine === seq && isOpen()) timer = setTimeout(load, REFRESH_MS);
  }

  /* Mở mục: vẽ ngay bản đang có, tải lại khi chưa có, của mã khác, hoặc đã cũ. */
  function show() {
    render();
    const fresh = data && data.ticker === ticker && !data.error && Date.now() - data.at < REFRESH_MS;
    if (!fresh) load();
    else if (!timer) timer = setTimeout(load, REFRESH_MS - (Date.now() - data.at));
  }

  body.addEventListener("click", (e) => {
    const b = e.target.closest("[data-news-filter]");
    if (!b || !isOpen()) return;
    filter = b.dataset.newsFilter;
    try { localStorage.setItem(KEY, filter); } catch (_) { /* không nhớ được thì thôi */ }
    render();
  });

  document.addEventListener("sidepanel", (e) => {
    if (e.detail.open === "news") show();
    else { clearTimeout(timer); timer = 0; seq++; }
  });

  document.addEventListener("symbolchange", (e) => {
    ticker = e.detail;
    if (isOpen()) { render(); load(); }
  });

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && isOpen()) show();
  });

  if (isOpen()) show(); // stock-panel.js mở lại mục đã chọn trước khi file này chạy
})();
