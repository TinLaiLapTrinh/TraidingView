// Trang Nhóm ngành: mọi mã xếp theo nhóm kiểu CTCK (/api/groups), lọc theo mã/tên, bấm chip để nhảy tới nhóm.
// Nút ô vuông mũi tên chéo ngay bên phải tên nhóm: mở biểu đồ chỉ số của nhóm (NGANH:BDS_TM) ở cửa sổ mới,
// giao diện như trang một mã cổ phiếu.
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const gridEl = $("g-grid");
  const chipsEl = $("g-chips");
  const statusEl = $("g-status");
  const errEl = $("g-error");
  const filterEl = $("g-filter");

  const nf = new Intl.NumberFormat("vi-VN");
  const nf2 = new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  let data = null;

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  }
  const price = (x) => (x == null ? "—" : nf.format(Math.round(x)));
  const pct = (x) => (x == null ? "—" : (x > 0 ? "+" : "") + nf2.format(x) + "%");
  const cls = (x) => (x == null || x === 0 ? "flat" : x > 0 ? "up" : "down");
  const cap = (x) => (x == null ? "—" : x >= 1e12 ? nf2.format(x / 1e12) + " nghìn tỷ" : nf.format(Math.round(x / 1e9)) + " tỷ");
  // Biểu tượng "mở cửa sổ mới": ô vuông có mũi tên chéo lên góc phải (người dùng chọn 23/12/2026).
  const OPEN_ICON = `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2"
    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><path d="M15 3h6v6"/><path d="M10 14 21 3"/></svg>`;
  const slug = (name) => "g-" + Array.from(name).map((c) => c.codePointAt(0).toString(36)).join("");

  // % bình quân theo vốn hóa của nhóm (mã thiếu vốn hóa tính trọng số 1 tỷ).
  function groupChange(members) {
    let num = 0, den = 0;
    for (const m of members) {
      if (m.change_pct == null) continue;
      const w = m.market_cap || 1e9;
      num += w * m.change_pct;
      den += w;
    }
    return den ? num / den : null;
  }

  function render() {
    const q = filterEl.value.trim().toLowerCase();
    const match = (m) => !q || m.symbol.toLowerCase().includes(q) || (m.name || "").toLowerCase().includes(q);
    let shown = 0;
    const cards = [];
    const chips = [];
    for (const g of data.groups) {
      const groupHit = q && g.name.toLowerCase().includes(q);
      const members = groupHit ? g.members : g.members.filter(match);
      if (!members.length) continue;
      shown += members.length;
      const chg = groupChange(g.members);
      chips.push(`<button type="button" class="chip" data-target="${slug(g.name)}">${esc(g.name)} <span class="muted">${members.length}</span></button>`);
      const rows = members
        .map(
          (m) => `<tr data-ticker="${esc(m.ticker)}">
            <td><a class="sym-link" href="/symbol/${encodeURIComponent(m.ticker)}">${esc(m.symbol)}</a><div class="desc">${esc(m.name)}</div></td>
            <td class="num ${cls(m.change_pct)}">${price(m.close)}</td>
            <td class="num ${cls(m.change_pct)}">${pct(m.change_pct)}</td>
            <td class="num muted">${cap(m.market_cap)}</td>
            <td class="muted">${esc(m.exchange)}</td>
          </tr>`
        )
        .join("");
      cards.push(`<section class="group-card" id="${slug(g.name)}">
        <header class="group-head">
          <h3>${esc(g.name)}</h3>
          ${g.ticker ? `<a class="group-chart" href="/symbol/${encodeURIComponent(g.ticker)}" target="_blank" rel="noopener"
            title="Mở biểu đồ nhóm ${esc(g.name)} ở cửa sổ mới: nến và khối lượng của cả nhóm, thêm chỉ báo được"
            aria-label="Mở biểu đồ nhóm ${esc(g.name)} ở cửa sổ mới">${OPEN_ICON}</a>` : ""}
          <span class="muted">${g.count} mã</span>
          <span class="group-chg ${cls(chg)}" title="Bình quân theo vốn hóa">${pct(chg == null ? null : Math.round(chg * 100) / 100)}</span>
        </header>
        <div class="group-body"><table class="grid compact">
          <thead><tr><th>Mã</th><th class="num">Giá</th><th class="num">%</th><th class="num">Vốn hóa</th><th>Sàn</th></tr></thead>
          <tbody>${rows}</tbody>
        </table></div>
      </section>`);
    }
    chipsEl.innerHTML = chips.join("");
    gridEl.innerHTML = cards.join("") || `<p class="muted">Không có mã nào khớp.</p>`;
    const session = data.session ? new Date(data.session * 1000).toLocaleDateString("vi-VN", { timeZone: "UTC" }) : "—";
    statusEl.textContent = `${nf.format(shown)} / ${nf.format(data.total)} mã · ${data.groups.length} nhóm · giá phiên ${session}`;
  }

  chipsEl.addEventListener("click", (e) => {
    const btn = e.target.closest(".chip");
    if (btn) document.getElementById(btn.dataset.target)?.scrollIntoView({ behavior: "smooth", block: "start" });
  });
  gridEl.addEventListener("click", (e) => {
    if (e.target.closest("a")) return;
    const tr = e.target.closest("tr[data-ticker]");
    if (tr) location.href = "/symbol/" + encodeURIComponent(tr.dataset.ticker);
  });
  let t;
  filterEl.addEventListener("input", () => { clearTimeout(t); t = setTimeout(render, 200); });

  fetch("/api/groups")
    .then(async (res) => {
      const body = await res.json();
      if (!res.ok) throw new Error(body.error || "Lỗi tải nhóm ngành");
      data = body;
      render();
    })
    .catch((e) => {
      errEl.textContent = e.message;
      errEl.hidden = false;
      statusEl.textContent = "";
    });
})();
