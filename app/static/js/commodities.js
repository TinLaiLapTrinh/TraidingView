/* Trang Hàng hóa: bảng giá hợp đồng tương lai theo nhóm (/api/commodities), lọc nhóm, tự làm mới khi tab đang hiện.
 * Nguồn TradingView trễ 10–20 phút tùy sàn (giờ của giá và độ trễ ở title của tên mặt hàng), không phải realtime.
 * Mỗi nhóm một thẻ, mỗi mặt hàng một dòng (người dùng yêu cầu gọn lại 31/12/2026): sàn, phiên, KL, OI nằm ở title.
 * Danh sách mặt hàng, đơn vị, cổ phiếu liên quan: services/commodities.py. */

(function () {
  "use strict";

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
  const boardEl = $("cm-board");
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

  const pctCell = (v, cls = "") => `<td class="${cls} ${changeClass(v)}">${fmt.pct(v)}</td>`;

  function rangeCell(it) {
    if (!isNum(it.pos_52w)) return `<td class="muted cm-opt">—</td>`;
    const tip = `${fmt.num(it.pos_52w, 0)}%: thấp ${price(it.low_52w, it.digits)} – cao ${price(it.high_52w, it.digits)} trong 52 tuần`;
    return `<td class="cm-opt" title="${esc(tip)}"><span class="cm-range">
      <span class="cm-range-bar" aria-hidden="true"><i style="--p:${it.pos_52w / 100}"></i></span>
      <span class="sr-only">${fmt.num(it.pos_52w, 0)}%</span></span></td>`;
  }

  const clock = (ms) => new Date(ms).toLocaleString("vi-VN", { timeZone: VN_TZ, day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

  // Mọi thứ nói về độ tin cậy của giá gom vào một câu: sàn, phiên, giờ của giá (giờ VN), độ trễ, khối lượng, OI.
  function about(it) {
    const m = it.delay_min;
    return [
      `${it.exchange} · ${it.ticker}`,
      (SESSIONS[it.session] || ["Chưa rõ phiên"])[0],
      isNum(it.price_time) ? `giá lúc ${clock(it.price_time)} giờ Việt Nam` : "chưa rõ giờ của giá",
      isNum(m) ? (m === 0 ? "không trễ" : `trễ ${m} phút`) : "chưa rõ độ trễ",
      `KL ${fmt.num(it.volume, 0)} hợp đồng`,
      `OI ${fmt.num(it.open_interest, 0)}`,
    ].join(" · ");
  }

  // ▲ bên bán ra, ▼ bên mua làm nguyên liệu (role của services/commodities.py)
  function relatedCell(list) {
    if (!list.length) return `<td></td>`;
    const side = (role, mark, meaning) => {
      const links = list.filter((r) => r.role === role).map((r) =>
        `<a class="${isNum(r.change_pct) ? changeClass(r.change_pct) : ""}" href="${symbolUrl(r.ticker)}" target="_blank" rel="noopener" title="${esc(`${r.ticker} phiên này ${fmt.pct(r.change_pct)}. Mở biểu đồ ở tab mới`)}">${esc(r.symbol)}</a>`);
      return links.length ? `<span class="cm-rel" title="${meaning}"><span class="cm-role">${mark}</span>${links.join("")}</span>` : "";
    };
    return `<td>${side("sells", "▲", "Bán ra mặt hàng này: giá tăng thường có lợi")}${side("buys", "▼", "Mua làm nguyên liệu: giá tăng là chi phí tăng")}</td>`;
  }

  function row(it) {
    const [text, dot] = SESSIONS[it.session] || ["Chưa rõ phiên", ""];
    return `<tr>
      <td title="${esc(about(it))}"><span class="cm-name"><i class="cm-dot ${dot}"></i><span class="sr-only">${text}. </span>${esc(it.name)}</span></td>
      <td><b class="${changeClass(it.change_pct)}">${price(it.price, it.digits)}</b> <small>${esc(it.unit)}</small></td>
      ${pctCell(it.change_pct)}${pctCell(it.perf_w, "cm-opt")}${pctCell(it.perf_1m)}
      ${rangeCell(it)}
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
    boardEl.innerHTML = shown.map((g) => `<section class="cm-card"><table>
      <thead><tr><th scope="col">${esc(g.name)}</th><th scope="col">Giá</th><th scope="col" title="So với phiên trước">Ngày</th>
        <th scope="col" class="cm-opt">1 tuần</th><th scope="col">1 tháng</th>
        <th scope="col" class="cm-opt" title="Vị trí của giá trong khoảng thấp nhất – cao nhất 52 tuần (0% = đáy, 100% = đỉnh)">Vị trí 1 năm</th>
        <th scope="col">Cổ phiếu liên quan</th></tr></thead>
      <tbody>${g.items.map(row).join("")}</tbody></table></section>`).join("");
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
      statusEl.textContent = `Làm mới ${now}${missing}`;
      statusEl.title = `Tự làm mới mỗi ${window.APP.refreshInterval} giây`;
    } catch (err) {
      if (mine !== seq) return;
      showError(`Không tải được giá hàng hóa: ${err.message}`);
      if (data) {
        statusEl.textContent = "Làm mới lỗi, đang hiện số liệu lần trước";
      } else {
        statusEl.textContent = "";
        boardEl.innerHTML = `<p class="muted">Không có dữ liệu</p>`;
      }
    }
  }

  load();
  setInterval(() => { if (!document.hidden) load(); }, window.APP.refreshInterval * 1000);
})();
