// Trang Nhóm ngành: mã xếp theo nhóm kiểu CTCK (/api/groups), lọc theo mã/tên, bấm chip để nhảy tới nhóm.
// Tải theo trang: lần đầu PAGE nhóm, cuộn gần cuối trang thì tự gọi API lấy thêm. Ô tìm kiếm lọc ở server
// (cả những nhóm chưa tải). Bấm chip của nhóm chưa tải thì tải dồn tới nhóm đó trong một lần gọi rồi mới cuộn.
// Nút ô vuông mũi tên chéo ngay bên phải tên nhóm: mở biểu đồ chỉ số của nhóm (NGANH:BDS_TM) ở cửa sổ mới,
// giao diện như trang một mã cổ phiếu.
(function () {
  "use strict";

  const PAGE = 6; // nhóm mỗi lần tải, = PAGE_SIZE trong services/groups.py
  const MAX_PAGE = 50; // = MAX_PAGE trong services/groups.py
  const AHEAD = "0px 0px 600px 0px"; // tải trước khi người dùng cuộn chạm đáy, tránh phải chờ

  const $ = (id) => document.getElementById(id);
  const gridEl = $("g-grid");
  const chipsEl = $("g-chips");
  const statusEl = $("g-status");
  const errEl = $("g-error");
  const filterEl = $("g-filter");
  const moreEl = $("g-more");

  const nf = new Intl.NumberFormat("vi-VN");
  const nf2 = new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  let query = ""; // từ khóa đang lọc
  let next = 0; // offset của trang kế tiếp; null = đã tải hết
  let index = []; // mọi nhóm khớp từ khóa [{name, matched}], để vẽ chip
  let busy = null; // Promise của lượt tải đang chạy
  let seq = 0; // tăng mỗi khi đổi từ khóa: bỏ kết quả về muộn của lượt cũ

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

  function cardHtml(g) {
    const rows = g.members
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
    return `<section class="group-card" id="${slug(g.name)}">
      <header class="group-head">
        <h3>${esc(g.name)}</h3>
        ${g.ticker ? `<a class="group-chart" href="/symbol/${encodeURIComponent(g.ticker)}" target="_blank" rel="noopener"
          title="Mở biểu đồ nhóm ${esc(g.name)} ở cửa sổ mới: nến và khối lượng của cả nhóm, thêm chỉ báo được"
          aria-label="Mở biểu đồ nhóm ${esc(g.name)} ở cửa sổ mới">${OPEN_ICON}</a>` : ""}
        <span class="muted">${g.count} mã</span>
        <span class="group-chg ${cls(g.change_pct)}" title="Bình quân theo vốn hóa, cả nhóm">${pct(g.change_pct)}</span>
      </header>
      <div class="group-body"><table class="grid compact">
        <thead><tr><th>Mã</th><th class="num">Giá</th><th class="num">%</th><th class="num">Vốn hóa</th><th>Sàn</th></tr></thead>
        <tbody>${rows}</tbody>
      </table></div>
    </section>`;
  }

  function showHead(body) {
    chipsEl.innerHTML = index
      .map((g) => `<button type="button" class="chip" data-name="${esc(g.name)}">${esc(g.name)} <span class="muted">${g.matched}</span></button>`)
      .join("");
    const session = body.session ? new Date(body.session * 1000).toLocaleDateString("vi-VN", { timeZone: "UTC" }) : "—";
    statusEl.textContent = `${nf.format(body.matched)} / ${nf.format(body.total)} mã · ${body.groups_total} nhóm · giá phiên ${session}`;
  }

  // Ô cuối lưới: đang tải thì hiện chữ; còn trang thì để trống làm mốc cho IntersectionObserver; hết thì ẩn.
  function setMore(state) {
    moreEl.hidden = state === "done";
    moreEl.innerHTML =
      state === "loading" ? "Đang tải thêm nhóm…"
      : state === "error" ? `Không tải được. <button type="button" class="btn" data-retry>Thử lại</button>`
      : "";
    if (state === "idle") {
      // Gắn lại để observer xét ngay: trang vừa thêm chưa đủ dài thì mốc vẫn trong tầm nhìn và tải tiếp.
      observer.unobserve(moreEl);
      observer.observe(moreEl);
    }
  }

  function load(limit = PAGE) {
    if (busy) return busy;
    if (next == null) return Promise.resolve();
    const my = seq;
    const offset = next;
    const params = new URLSearchParams({ offset, limit });
    if (query) params.set("q", query);
    setMore("loading");
    busy = fetch("/api/groups?" + params)
      .then(async (res) => {
        const body = await res.json();
        if (!res.ok) throw new Error(body.error || "Lỗi tải nhóm ngành");
        if (my !== seq) return;
        errEl.hidden = true;
        const html = body.groups.map(cardHtml).join("");
        if (offset === 0) {
          index = body.index;
          showHead(body);
          gridEl.innerHTML = html || `<p class="muted">Không có mã nào khớp.</p>`;
        } else {
          gridEl.insertAdjacentHTML("beforeend", html);
        }
        next = body.next;
      })
      .then(
        () => my === seq && setMore(next == null ? "done" : "idle"),
        (e) => {
          if (my !== seq) return;
          errEl.textContent = e.message;
          errEl.hidden = false;
          if (offset === 0) statusEl.textContent = "";
          setMore("error");
        }
      )
      .finally(() => {
        if (my === seq) busy = null;
      });
    return busy;
  }

  // Đổi từ khóa: tải lại từ trang đầu; lưới cũ giữ nguyên tới khi trang mới về để khỏi nháy.
  function restart() {
    query = filterEl.value.trim();
    seq += 1;
    busy = null;
    next = 0;
    load();
  }

  async function jump(name) {
    let el = document.getElementById(slug(name));
    if (!el) {
      if (busy) await busy;
      const pos = index.findIndex((g) => g.name === name);
      if (pos >= 0 && next != null && pos >= next) {
        await load(Math.min(MAX_PAGE, Math.ceil((pos + 1 - next) / PAGE) * PAGE));
      }
      el = document.getElementById(slug(name));
    }
    el?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  const observer = new IntersectionObserver((entries) => {
    if (entries.some((e) => e.isIntersecting) && !busy && next != null && moreEl.innerHTML === "") load();
  }, { rootMargin: AHEAD });

  chipsEl.addEventListener("click", (e) => {
    const btn = e.target.closest(".chip");
    if (btn) jump(btn.dataset.name);
  });
  gridEl.addEventListener("click", (e) => {
    if (e.target.closest("a")) return;
    const tr = e.target.closest("tr[data-ticker]");
    if (tr) location.href = "/symbol/" + encodeURIComponent(tr.dataset.ticker);
  });
  moreEl.addEventListener("click", (e) => {
    if (e.target.closest("[data-retry]")) load();
  });
  let t;
  filterEl.addEventListener("input", () => { clearTimeout(t); t = setTimeout(restart, 300); });

  load();
})();
