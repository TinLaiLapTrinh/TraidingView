/* Trang Hàng hóa: bảng giá hợp đồng tương lai theo nhóm (/api/commodities), lọc nhóm, tự làm mới khi tab đang hiện.
 * Nguồn TradingView trễ 10–20 phút tùy sàn (cột Trễ), không phải realtime. Danh sách mặt hàng, đơn vị, cổ phiếu liên
 * quan: services/commodities.py. */

(function () {
  "use strict";

  const COLS = 11;
  const $ = (id) => document.getElementById(id);
  const rowsEl = $("cm-rows");
  const statusEl = $("cm-status");
  const groupsEl = $("cm-groups");
  const symbolUrl = (t) => "/symbol/" + encodeURIComponent(t);

  let group = new URLSearchParams(location.search).get("nhom") || "";
  let data = null;
  let seq = 0;

  // Giá theo số chữ số thập phân của từng hợp đồng (server tính từ bước giá): bạc 42,753; dầu sưởi 3,1708.
  function price(v, digits) {
    if (!isNum(v)) return "—";
    return v.toLocaleString("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }

  const pctCell = (v) => `<td class="num ${changeClass(v)}">${fmt.pct(v)}</td>`;

  function rangeCell(it) {
    if (!isNum(it.pos_52w)) return `<td class="muted">—</td>`;
    const tip = `Thấp ${price(it.low_52w, it.digits)} – cao ${price(it.high_52w, it.digits)} trong 52 tuần`;
    return `<td title="${esc(tip)}"><span class="cm-range">
      <span class="cm-range-bar" aria-hidden="true"><i style="--p:${it.pos_52w / 100}"></i></span>
      <span class="num">${fmt.num(it.pos_52w, 0)}%</span></span></td>`;
  }

  function delayCell(m) {
    if (!isNum(m)) return `<td class="num muted">—</td>`;
    return `<td class="num muted">${m === 0 ? "Không trễ" : m + " phút"}</td>`;
  }

  function relatedCell(list) {
    if (!list.length) return `<td class="muted">—</td>`;
    const links = list.map((r) =>
      `<a class="sym-link" href="${symbolUrl(r.ticker)}" target="_blank" rel="noopener" title="Mở biểu đồ ${esc(r.ticker)} ở tab mới">${esc(r.symbol)}</a>`);
    return `<td class="cm-rel">${links.join("")}</td>`;
  }

  function row(it) {
    return `<tr>
      <td><span class="sym">${esc(it.name)}</span><div class="desc">${esc(it.exchange)} · ${esc(it.ticker)}</div></td>
      <td class="num ${changeClass(it.change_pct)}">${price(it.price, it.digits)}</td>
      <td class="muted">${esc(it.unit)}</td>
      ${pctCell(it.change_pct)}
      ${pctCell(it.perf_w)}
      ${pctCell(it.perf_1m)}
      ${rangeCell(it)}
      <td class="num">${fmt.num(it.volume, 0)}</td>
      <td class="num">${fmt.num(it.open_interest, 0)}</td>
      ${delayCell(it.delay_min)}
      ${relatedCell(it.related)}
    </tr>`;
  }

  function renderChips() {
    const chips = [{ key: "", name: "Tất cả", count: data.groups.reduce((n, g) => n + g.items.length, 0) }]
      .concat(data.groups.map((g) => ({ key: g.key, name: g.name, count: g.items.length })));
    groupsEl.innerHTML = chips.map((c) =>
      // Không dùng aria-pressed: style.css làm mờ .chip[aria-pressed="false"] (nút bật tắt đường trên biểu đồ).
      `<button type="button" class="chip${c.key === group ? " active" : ""}" data-group="${esc(c.key)}">${esc(c.name)} ${c.count}</button>`).join("");
  }

  function render() {
    const shown = data.groups.filter((g) => !group || g.key === group);
    rowsEl.innerHTML = shown.map((g) =>
      `<tr class="cm-group"><th colspan="${COLS}" scope="colgroup">${esc(g.name)} <span class="muted">· ${g.items.length} mặt hàng</span></th></tr>`
      + g.items.map(row).join("")).join("");
  }

  groupsEl.addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-group]");
    if (!btn || !data) return;
    group = btn.dataset.group;
    const p = new URLSearchParams(location.search);
    if (group) p.set("nhom", group); else p.delete("nhom");
    history.replaceState(null, "", p.toString() ? "?" + p : location.pathname);
    renderChips();
    render();
  });

  async function load() {
    const mine = ++seq;
    try {
      const d = await api("commodities");
      if (mine !== seq) return;
      data = d;
      if (!data.groups.some((g) => g.key === group)) group = "";  // ?nhom= gõ sai thì về Tất cả
      showError("");
      renderChips();
      render();
      const missing = d.missing.length ? ` · ${d.missing.length} mã TradingView không trả giá` : "";
      statusEl.textContent = `Cập nhật ${new Date().toLocaleTimeString("vi-VN")} · TradingView, trễ 10–20 phút${missing}`;
    } catch (err) {
      if (mine !== seq) return;
      showError(`Không tải được giá hàng hóa: ${err.message}`);
      if (data) {
        statusEl.textContent = "Làm mới lỗi, đang hiện số liệu lần trước";
      } else {
        statusEl.textContent = "";
        rowsEl.innerHTML = `<tr><td class="empty" colspan="${COLS}">Không có dữ liệu</td></tr>`;
      }
    }
  }

  load();
  setInterval(() => { if (!document.hidden) load(); }, window.APP.refreshInterval * 1000);
})();
