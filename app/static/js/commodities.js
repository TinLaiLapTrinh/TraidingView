/* Trang Hàng hóa: bảng giá hợp đồng tương lai theo nhóm (/api/commodities), lọc nhóm, tự làm mới khi tab đang hiện.
 * Nguồn TradingView trễ 10–20 phút tùy sàn (cột Giá lúc ghi giờ của giá và độ trễ), không phải realtime.
 * Danh sách mặt hàng, đơn vị, cổ phiếu liên quan: services/commodities.py. */

(function () {
  "use strict";

  const COLS = 12;
  const VN_TZ = "Asia/Ho_Chi_Minh";
  // Trạng thái phiên của sàn gốc (current_session của TradingView) -> chữ hiện, lớp màu chấm.
  const SESSIONS = {
    market: ["Đang giao dịch", "open"],
    pre_market: ["Trước phiên", "pre"],
    post_market: ["Sau phiên", "pre"],
    out_of_session: ["Ngoài giờ", "closed"],
    holiday: ["Nghỉ lễ", "holiday"],
  };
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

  const dayVN = (ms) => new Date(ms).toLocaleDateString("vi-VN", { timeZone: VN_TZ });
  const VN_PARTS = new Intl.DateTimeFormat("en-GB", {
    timeZone: VN_TZ, hourCycle: "h23",
    year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit",
  });

  // Giờ VN của giá đang hiện (price_time, unix ms, đã trễ) và độ trễ của nguồn. Khác ngày hôm nay thì kèm ngày.
  function timeCell(it) {
    const m = it.delay_min;
    const delay = isNum(m) ? (m === 0 ? "không trễ" : `trễ ${m} phút`) : "chưa rõ độ trễ";
    if (!isNum(it.price_time)) return `<td class="num muted">—<div class="desc">${delay}</div></td>`;
    const d = new Date(it.price_time);
    const p = Object.fromEntries(VN_PARTS.formatToParts(d).map((x) => [x.type, x.value]));
    const today = dayVN(it.price_time) === dayVN(Date.now());
    const text = today ? `${p.hour}:${p.minute}:${p.second}` : `${p.day}/${p.month} ${p.hour}:${p.minute}`;
    const full = `${p.hour}:${p.minute}:${p.second} ngày ${p.day}/${p.month}/${p.year}`;
    return `<td class="num" title="Giá của thị trường lúc ${esc(full)} giờ Việt Nam">${esc(text)}<div class="desc">${delay}</div></td>`;
  }

  function sessionCell(s) {
    const v = SESSIONS[s];
    if (!v) return `<td class="muted">—</td>`;
    return `<td><span class="cm-sess cm-sess-${v[1]}">${v[0]}</span></td>`;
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
      ${timeCell(it)}
      ${sessionCell(it.session)}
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
      const now = new Date().toLocaleTimeString("vi-VN", { timeZone: VN_TZ, hour12: false });
      statusEl.textContent = `Làm mới lúc ${now} · tự làm mới mỗi ${window.APP.refreshInterval} giây${missing}`;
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
