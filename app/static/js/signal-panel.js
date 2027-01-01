/* Mục Tín hiệu và mục Hàng hóa của thanh bên phải trang biểu đồ (31/12/2026, trước đó chỉ có nút).
 *   Tín hiệu  mục của mã đang xem trên trang Tín hiệu (/api/signals) và các bộ lọc mã đang đạt (/api/filter/symbol/<ticker>)
 *   Hàng hóa  giá hàng hóa thế giới và trong nước liên quan tới doanh nghiệp (/api/commodities): mặt hàng bán ra, nguyên liệu phải mua
 * stock-panel.js dựng khung #sp-extra rồi báo "sidepanel"; file này vẽ, chỉ hỏi server khi mục đang mở và trang đang hiện. */
(function () {
  "use strict";

  const panel = document.getElementById("side-panel");
  if (!panel || !window.SidePanel) return;
  const REFRESH_MS = { signal: 5 * 60 * 1000, goods: 60 * 1000 };
  const CLOSE_LABEL = { target: "Chốt lời hoàn toàn", removed: "Chấm dứt" }; // như signals.js
  const MINE = ["signal", "goods"];

  let ticker = window.APP.ticker;
  let seq = 0;
  let timer = 0;
  let shown = ""; // mục + mã đang hiện số liệu: tải lại định kỳ thì không chớp chữ "Đang tải"

  const open = () => (MINE.includes(window.SidePanel.current) ? window.SidePanel.current : null);
  const symbolOf = (t) => String(t || "").split(":").pop();
  const isStock = (t) => ["HOSE", "HNX", "UPCOM"].includes(String(t).split(":")[0]) && /^[A-Z][A-Z0-9]{2}$/.test(symbolOf(t));
  const note = (text, cls = "") => `<p class="se-note muted ${cls}">${esc(text)}</p>`;
  const day = (iso) => (iso ? new Date(iso).toLocaleDateString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", day: "2-digit", month: "2-digit" }) : "—");
  const n = (v, d = 2) => (isNum(v) ? v.toLocaleString("vi-VN", { minimumFractionDigits: d, maximumFractionDigits: d }) : "—");
  const vnd = (v) => fmt.price(v, "VND");

  function draw(kind, html) {
    const box = document.getElementById("sp-extra");
    if (box && open() === kind) box.innerHTML = html;
  }

  /* ---------- Tín hiệu ---------- */

  function entryHtml(e) {
    const active = e.status === "active";
    return `<article class="se-entry">
      <header><b>${esc(e.kind === "add" ? "Gia tăng" : e.strategy_name || "Mua")}</b>
        <span class="muted">${active ? `báo ${day(e.signaled_at)}` : `${esc(CLOSE_LABEL[e.status] || "")} ${day(e.removed_at)}`}</span>
        <span class="se-end ${changeClass(e.change)}">${fmt.pct(e.change)}</span></header>
      <dl class="se-nums"><div><dt>Giá vào</dt><dd>${vnd(e.price)}</dd></div><div><dt>Cắt lỗ</dt><dd>${vnd(e.stop)}</dd></div>
        <div><dt>Mục tiêu</dt><dd>${vnd(e.target)}</dd></div></dl>
      ${e.note ? `<p class="muted">${esc(e.note)}</p>` : ""}${active ? `<p class="muted">${esc(e.exit_rule)}.</p>` : ""}</article>`;
  }

  // Điều kiện nào đạt, điều kiện nào chưa của một bộ lọc đã backtest
  function testedHtml(p) {
    const last = p.backtest && p.backtest[p.backtest.length - 1];
    return `<details class="se-filter"${p.passed ? " open" : ""}><summary><span class="se-mark ${p.passed ? "up" : "muted"}">${p.passed ? "✓" : `${p.met}/${p.checks.length}`}</span>
      <span>${esc(p.name)}</span>${last ? `<span class="se-end ${last.avg > 0 ? "up" : "down"}" title="Lãi bình quân mỗi lệnh ${esc(last.period)}, đã trừ phí 0,35%">${last.avg > 0 ? "+" : ""}${n(last.avg)}%</span>` : ""}</summary>
      <ul>${p.checks.map((c) => `<li class="${c.ok ? "" : "muted"}">${c.ok ? "✓" : "✗"} ${esc(c.text || "")}</li>`).join("")}</ul></details>`;
  }

  function signalHtml(over, scan) {
    const sym = symbolOf(ticker);
    let html = `<h3>Trên trang Tín hiệu</h3>`;
    if (over.error) html += note(over.error, "sp-err");
    else {
      const mine = over.entries.filter((e) => e.symbol === sym);
      html += mine.length ? mine.map(entryHtml).join("") : note(`${sym} không có tín hiệu đang theo dõi hay mới đóng.`);
    }
    html += `<h3>Bộ lọc đã backtest</h3>`;
    if (scan.error) return html + note(scan.error, "sp-err");
    html += scan.tested.map(testedHtml).join("");
    html += `<h3>Mẫu khác đang đạt</h3>` + (scan.others.length
      ? `<ul class="se-others">${scan.others.map((p) => {
        const last = p.backtest && p.backtest[p.backtest.length - 1];
        return `<li><a href="/filter?preset=${encodeURIComponent(p.id)}">${esc(p.name)}</a>${last
          ? `<span class="se-end ${last.avg > 0 ? "up" : "down"}">${last.avg > 0 ? "+" : ""}${n(last.avg)}%</span>` : `<span class="se-end muted" title="Cần số cơ bản hoặc khối ngoại của ngày cũ nên không đo được">chưa đo</span>`}</li>`;
      }).join("")}</ul>` : note("Không đạt mẫu nào."));
    return html + note(`Số bên phải: lãi bình quân mỗi lệnh 2023–2026 của bộ lọc sau phí, không phải của riêng ${sym}. ${scan.basis} Không phải khuyến nghị mua bán.`);
  }

  /* ---------- Hàng hóa ---------- */

  function goodsHtml(board) {
    const sym = symbolOf(ticker);
    // Một mặt hàng có thể nằm trong hai nhóm (nhôm: Thép và Bia): chỉ lấy bản ở nhóm chính để không hiện trùng dòng.
    const items = board.groups.flatMap((g) => g.items.filter((it) => it.main));
    const list = (role) => items.filter((it) => it.related.some((r) => r.symbol === sym && r.role === role));
    const table = (rows) => `<table class="se-goods"><thead><tr><th>Mặt hàng</th><th>Giá</th><th>1 ngày</th><th>1 tuần</th><th>1 tháng</th></tr></thead><tbody>${rows.map((it) =>
      `<tr title="${esc(`${it.status_text} · ${it.exchange} · ${it.ticker}`)}"><td><i class="cm-dot ${esc(it.status)}"></i><span class="sr-only">${esc(it.status_text)}. </span>${esc(it.name)}<small class="muted">${esc(it.unit)}</small></td>
       <td>${n(it.price, it.digits)}</td>${[it.change_pct, it.perf_w, it.perf_1m].map((v) => `<td class="${changeClass(v)}">${fmt.pct(v)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
    const [sells, buys] = [list("sells"), list("buys")];
    if (!sells.length && !buys.length) {
      return note(`Chưa có mặt hàng nào gắn với ${sym}. Danh sách chỉ gồm doanh nghiệp mà giá hàng hóa ảnh hưởng thẳng tới doanh thu hoặc chi phí.`) +
        `<p class="se-note"><a href="/hang-hoa">Xem bảng giá hàng hóa</a></p>`;
    }
    return (sells.length ? `<h3>Bán ra: giá tăng thường có lợi</h3>${table(sells)}` : "") +
      (buys.length ? `<h3>Mua làm nguyên liệu: giá tăng là chi phí tăng</h3>${table(buys)}` : "") +
      note("Chấm: xanh realtime, vàng trễ 10 phút, xám trễ 15 phút, đỏ trễ lâu hơn hoặc giá theo ngày (rê chuột xem chi tiết). Ghép theo ngành nghề, không theo tương quan giá.") +
      `<p class="se-note"><a href="/hang-hoa">Xem bảng giá hàng hóa</a></p>`;
  }

  /* ---------- Tải ---------- */

  const safe = (p) => p.catch((err) => ({ error: err.message }));

  async function load() {
    clearTimeout(timer);
    const kind = open();
    const mine = ++seq;
    if (!kind) return;
    const name = kind === "signal" ? "Tín hiệu" : "Hàng hóa";
    const head = `<h2 class="sp-h">${name} · ${esc(symbolOf(ticker))}</h2>`;
    if (!isStock(ticker)) {
      shown = "";
      draw(kind, head + note(`${name} chỉ có cho cổ phiếu sàn HOSE, HNX, UPCOM.`));
      return;
    }
    const key = `${kind}|${ticker}`;
    if (shown !== key || !document.querySelector("#sp-extra > *")) draw(kind, head + note("Đang tải…"));
    if (!document.hidden) {
      let html;
      if (kind === "signal") html = signalHtml(...await Promise.all([safe(api("signals")), safe(api(`filter/symbol/${encodeURIComponent(ticker)}`))]));
      else {
        const board = await safe(api("commodities"));
        html = board.error ? note(board.error, "sp-err") : goodsHtml(board);
      }
      if (mine !== seq) return; // đã đổi mã hoặc đổi mục trong lúc chờ
      draw(kind, head + html);
      shown = key;
    }
    timer = setTimeout(load, REFRESH_MS[kind]);
  }

  document.addEventListener("sidepanel", (e) => {
    if (MINE.includes(e.detail.open)) { load(); return; }
    clearTimeout(timer);
    seq++;
    shown = "";
  });
  document.addEventListener("symbolchange", (e) => { ticker = e.detail; if (open()) load(); });
  document.addEventListener("visibilitychange", () => { if (!document.hidden && open()) load(); });
  if (open()) load(); // stock-panel.js mở lại mục đã chọn trước khi file này chạy
})();
