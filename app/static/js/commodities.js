/* Trang Hàng hóa (/api/commodities): mỗi mặt hàng một ô đồ thị nhỏ 3 tháng (kiểu Biểu đồ nhỏ của trang Nhóm ngành), xếp theo
 * ngành bị ảnh hưởng, kèm cổ phiếu liên quan; bảng so giá thế giới quy ra đồng với giá Việt Nam. Tự làm mới khi tab đang hiện.
 * Chấm độ mới của giá: xanh lá realtime, vàng trễ 10 phút, xám trễ 15 phút, đỏ trễ lâu hơn hoặc mất kết nối; ô đỏ ghi rõ là
 * trường hợp nào. Chú thích dài nằm ở title (người dùng yêu cầu 01/01/2027 bỏ chú thích rườm rà).
 * Danh mục, nguồn, đơn vị, cổ phiếu liên quan: services/commodities.py. */

(function () {
  "use strict";

  const VN_TZ = "Asia/Ho_Chi_Minh";
  const SESSIONS = {
    market: "Đang giao dịch", pre_market: "Trước phiên", post_market: "Sau phiên", out_of_session: "Ngoài giờ", holiday: "Nghỉ lễ",
  };
  const COMPARE = "so-sanh"; // nút chỉ hiện bảng Thế giới ↔ Việt Nam
  const RED = new Set(["late", "lost"]); // chấm đỏ: luôn kèm chữ ghi rõ trễ bao lâu hay mất kết nối
  const W = 200, H = 46; // khung vẽ đồ thị nhỏ, co giãn theo ô (preserveAspectRatio="none")
  const $ = (id) => document.getElementById(id);
  const boardEl = $("cm-board"), compareEl = $("cm-compare"), statusEl = $("cm-status"), groupsEl = $("cm-groups");
  const symbolUrl = (t) => "/symbol/" + encodeURIComponent(t);

  let group = new URLSearchParams(location.search).get("nhom") || "";
  let data = null;
  let items = new Map(); // khóa mặt hàng -> dòng mới nhất (rê chuột trên đồ thị đọc ở đây)
  let seq = 0;
  let drawn = null; // nhóm đang vẽ: đổi nhóm thì vẽ lại cả bảng, làm mới thì chỉ thay ô có số đổi
  const tileCache = new Map(); // "nhóm|mặt hàng" -> HTML đã vẽ
  let lastCompare = "", lastChips = "";

  // Giá theo số chữ số thập phân của từng mặt hàng (server tính từ bước giá): bạc 42,246; giá đồng: 0 số lẻ.
  function price(v, digits) {
    if (!isNum(v)) return "—";
    return v.toLocaleString("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }
  const short = (v) => (v > 0 ? "+" : "") + v.toLocaleString("vi-VN", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const signedVnd = (v) => (isNum(v) ? (v > 0 ? "+" : "") + v.toLocaleString("vi-VN", { maximumFractionDigits: 0 }) : "—");

  // "24/12 23:23" giờ Việt Nam: vi-VN đặt giờ trước ngày và có trình duyệt dùng dấu gạch, nên ghép tay từ en-GB.
  const CLOCK = new Intl.DateTimeFormat("en-GB", {
    timeZone: VN_TZ, day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  });
  function clock(ms) {
    const p = Object.fromEntries(CLOCK.formatToParts(new Date(ms)).map((x) => [x.type, x.value]));
    return `${p.day}/${p.month} ${p.hour}:${p.minute}`;
  }
  // Ngày của điểm trên đồ thị nhỏ: unix giây 00:00 UTC của ngày (nến ngày của app)
  const day = (t) => new Date(t * 1000).toLocaleDateString("vi-VN", { timeZone: "UTC", day: "2-digit", month: "2-digit", year: "numeric" });

  // Mọi thứ nói về độ tin cậy của giá gom vào title của tên mặt hàng: nguồn, mã, phiên, giờ của giá, KL, OI, 52 tuần, lưu ý.
  function about(it) {
    const lines = [it.status_text];
    if (it.source === "TradingView") {
      lines.push(`${it.spot ? "Giá giao ngay" : it.exchange + ", hợp đồng gần nhất nối tiếp"} · ${it.ticker} · TradingView`);
      const when = [SESSIONS[it.session], isNum(it.price_time) ? `giá lúc ${clock(it.price_time)} giờ VN` : ""].filter(Boolean);
      if (when.length) lines.push(when.join(" · "));
      if (isNum(it.volume) || isNum(it.open_interest)) lines.push(`KL ${fmt.num(it.volume, 0)} · OI ${fmt.num(it.open_interest, 0)} hợp đồng`);
    } else if (it.source === "SJC") {
      lines.push("Giá SJC niêm yết; đồ thị, % theo giá các ngày trước của Simplize");
    } else {
      lines.push(`Simplize · ${it.exchange}` + (isNum(it.as_of) ? ` · giá ngày ${day(it.as_of)}` : ""));
    }
    if (isNum(it.pos_52w)) {
      lines.push(`52 tuần: ${price(it.low_52w, it.digits)} – ${price(it.high_52w, it.digits)} (đang ở ${fmt.num(it.pos_52w, 0)}%)`);
    }
    if (it.note) lines.push(it.note);
    return lines.join("\n");
  }

  // Đường xếp đều theo số điểm (không theo ngày): cuối tuần, ngày nghỉ không để lại khoảng trống. Mốc nét đứt là điểm đầu.
  function sparkHtml(it) {
    const pts = it.spark;
    if (!pts || pts.length < 2) {
      const text = it.no_spark ? "Không có đồ thị" : data.pending ? "Đang nạp đồ thị…" : "Chưa có đồ thị";
      return `<div class="cm-nospark" title="${esc(it.no_spark || "")}">${text}</div>`;
    }
    const ys = pts.map((p) => p[1]);
    const lo = Math.min(...ys), hi = Math.max(...ys);
    const y = (v) => (hi === lo ? H / 2 : 2 + (hi - v) / (hi - lo) * (H - 4));
    const x = (i) => i / (ys.length - 1) * W;
    const line = ys.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
    const base = y(ys[0]).toFixed(1);
    return `<svg class="cm-svg ${changeClass(ys[ys.length - 1] - ys[0])}" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">` +
      `<polygon class="cm-area" points="0,${base} ${line} ${W},${base}"/>` +
      `<line class="cm-ref" x1="0" x2="${W}" y1="${base}" y2="${base}"/><polyline class="cm-line" points="${line}"/></svg>`;
  }

  function footHtml(it) {
    const part = (label, v) => `<span>${label} <b class="${changeClass(v)}">${fmt.pct(v)}</b></span>`;
    return part("Tuần", it.perf_w) + part("Tháng", it.perf_1m) + part("3 tháng", it.perf_3m);
  }

  // ▲ bên bán ra, ▼ bên mua làm nguyên liệu (role của services/commodities.py); số nhỏ là % phiên này của cổ phiếu
  function relatedHtml(list) {
    if (!list.length) return "";
    const side = (role, mark, meaning) => {
      const links = list.filter((r) => r.role === role).map((r) =>
        `<a class="${changeClass(r.change_pct)}" href="${symbolUrl(r.ticker)}" target="_blank" rel="noopener"` +
        ` title="${esc(`${r.ticker} phiên này ${fmt.pct(r.change_pct)}. Mở biểu đồ ở tab mới`)}">${esc(r.symbol)}` +
        `${isNum(r.change_pct) ? `<small>${short(r.change_pct)}</small>` : ""}</a>`);
      return links.length ? `<span class="cm-side" title="${meaning}">${mark}</span>${links.join("")}` : "";
    };
    return `<div class="cm-rel">${side("sells", "▲", "Bán ra mặt hàng này: giá tăng thường có lợi")}` +
      `${side("buys", "▼", "Mua làm nguyên liệu: giá tăng là chi phí tăng")}</div>`;
  }

  function tileHtml(it) {
    const flag = RED.has(it.status) ? `<span class="cm-flag">${esc(it.status_text)}</span>` : "";
    return `<article class="cm-tile" data-key="${esc(it.key)}">
      <header title="${esc(about(it))}"><i class="cm-dot ${esc(it.status)}"></i><span class="sr-only">${esc(it.status_text)}. </span><h3>${esc(it.name)}</h3>${flag}</header>
      <div class="cm-val"><b>${price(it.price, it.digits)}</b><small>${esc(it.unit)}</small><span class="${changeClass(it.change_pct)}" title="So với phiên (hoặc lần báo giá) trước">${fmt.pct(it.change_pct)}</span></div>
      ${sparkHtml(it)}
      <div class="cm-foot">${footHtml(it)}</div>
      ${relatedHtml(it.related)}
    </article>`;
  }

  function sectionHtml(g) {
    return `<section class="cm-sec" data-group="${esc(g.key)}"><h2>${esc(g.name)} <small>${esc(g.sectors)}</small></h2>` +
      `<div class="cm-tiles">${g.items.map((it) => {
        const html = tileHtml(it);
        tileCache.set(`${g.key}|${it.key}`, html);
        return html;
      }).join("")}</div></section>`;
  }

  function compareHtml(rows) {
    if (!rows.length) return "";
    const body = rows.map((c) => {
      const w = c.world;
      const how = `${w.status_text}\n${w.name}: ${price(w.price, w.digits)} ${w.unit} × tỷ giá ${c.fx_pair} ${fmt.num(c.fx, 1)}\n${c.note}`;
      return `<tr>
        <th scope="row" title="${esc(c.note)}">${esc(c.name)} <small>${esc(c.unit)}</small></th>
        <td title="${esc(`${c.vn.status_text}\n${c.vn.name}`)}"><i class="cm-dot ${esc(c.vn.status)}"></i>${price(c.vn.price, 0)}</td>
        <td title="${esc(how)}"><i class="cm-dot ${esc(w.status)}"></i>${price(w.price_vnd, 0)}</td>
        <td title="Việt Nam trừ thế giới quy đổi">${signedVnd(c.diff)} <small>${fmt.pct(c.diff_pct)}</small></td>
        <td class="${changeClass(c.vn.perf_1m)}">${fmt.pct(c.vn.perf_1m)}</td>
        <td class="${changeClass(w.perf_1m)}" title="Theo giá gốc (${esc(w.unit)}), chưa tính tỷ giá">${fmt.pct(w.perf_1m)}</td>
      </tr>`;
    }).join("");
    return `<h2>Thế giới ↔ Việt Nam <small>giá thế giới quy ra đồng theo tỷ giá hiện tại</small></h2>
      <div class="cm-table"><table>
        <thead><tr><th scope="col">Mặt hàng</th><th scope="col">Việt Nam</th><th scope="col">Thế giới quy đổi</th>
          <th scope="col">Chênh lệch</th><th scope="col">1 tháng VN</th><th scope="col">1 tháng TG</th></tr></thead>
        <tbody>${body}</tbody></table></div>`;
  }

  function renderChips() {
    const chips = [{ key: "", name: "Tất cả", count: data.count }, { key: COMPARE, name: "Thế giới ↔ VN", count: data.compare.length }]
      .concat(data.groups.map((g) => ({ key: g.key, name: g.name, count: g.items.length })));
    const html = chips.map((c) =>
      // Không dùng aria-pressed: style.css làm mờ .chip[aria-pressed="false"] (nút bật tắt đường trên biểu đồ).
      `<button type="button" class="chip${c.key === group ? " active" : ""}" data-group="${esc(c.key)}">${esc(c.name)} ${c.count}</button>`).join("");
    if (html !== lastChips) groupsEl.innerHTML = lastChips = html;
  }

  function render() {
    const compare = !group || group === COMPARE ? compareHtml(data.compare) : "";
    if (compare !== lastCompare) {
      compareEl.innerHTML = lastCompare = compare;
      compareEl.hidden = !compare;
    }
    const shown = data.groups.filter((g) => group !== COMPARE && (!group || g.key === group));
    if (drawn !== group) {
      tileCache.clear();
      boardEl.innerHTML = shown.map(sectionHtml).join("");
      drawn = group;
      return;
    }
    // Làm mới: chỉ thay ô có số đổi, ô đang rê chuột không bị vẽ lại vô cớ
    for (const g of shown) {
      for (const it of g.items) {
        const key = `${g.key}|${it.key}`;
        const html = tileHtml(it);
        if (tileCache.get(key) === html) continue;
        const el = boardEl.querySelector(`.cm-sec[data-group="${CSS.escape(g.key)}"] .cm-tile[data-key="${CSS.escape(it.key)}"]`);
        if (el) el.outerHTML = html;
        tileCache.set(key, html);
      }
    }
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

  // Rê chuột trên đồ thị nhỏ: chân ô hiện ngày và giá tại chỗ đó
  boardEl.addEventListener("pointermove", (e) => {
    const svg = e.target.closest(".cm-svg");
    const tile = svg && svg.closest(".cm-tile");
    const it = tile && items.get(tile.dataset.key);
    if (!it || !it.spark) return;
    const box = svg.getBoundingClientRect();
    const k = Math.round(Math.min(1, Math.max(0, (e.clientX - box.left) / box.width)) * (it.spark.length - 1));
    const [t, v] = it.spark[k];
    tile.querySelector(".cm-foot").textContent = `${day(t)} · ${price(v, it.digits)} ${it.unit}`;
  });
  boardEl.addEventListener("pointerout", (e) => {
    const svg = e.target.closest(".cm-svg");
    if (!svg || svg.contains(e.relatedTarget)) return;
    const tile = svg.closest(".cm-tile");
    const it = tile && items.get(tile.dataset.key);
    if (it) tile.querySelector(".cm-foot").innerHTML = footHtml(it);
  });

  function status(d) {
    const now = new Date().toLocaleTimeString("vi-VN", { timeZone: VN_TZ, hour12: false });
    const parts = [`Làm mới ${now}`];
    if (d.pending) parts.push("đang nạp đồ thị");
    const lost = d.errors.map((e) => e.split(":")[0]);
    if (lost.length) parts.push(`mất kết nối ${lost.join(", ")}`);
    statusEl.textContent = parts.join(" · ");
    statusEl.title = [`Tự làm mới mỗi ${window.APP.refreshInterval} giây`, ...d.errors].join("\n");
  }

  async function load() {
    const mine = ++seq;
    try {
      const d = await api("commodities");
      if (mine !== seq) return;
      data = d;
      items = new Map(d.groups.flatMap((g) => g.items.map((it) => [it.key, it])));
      if (group !== COMPARE && !d.groups.some((g) => g.key === group)) group = ""; // ?nhom= gõ sai thì về Tất cả
      showError("");
      renderChips();
      render();
      status(d);
    } catch (err) {
      if (mine !== seq) return;
      showError(`Không tải được giá hàng hóa: ${err.message}`);
      if (data) {
        // Số lần trước vẫn hiện, nhưng mọi chấm chuyển đỏ "Mất kết nối": không để chấm xanh trên số cũ
        for (const dot of document.querySelectorAll(".cm-tile .cm-dot, .cm-compare .cm-dot")) dot.className = "cm-dot lost";
        statusEl.textContent = "Mất kết nối máy chủ, đang hiện số liệu lần trước";
        tileCache.clear();
        drawn = null;
      } else {
        statusEl.textContent = "";
        boardEl.innerHTML = `<p class="muted">Không có dữ liệu</p>`;
      }
    }
  }

  load();
  setInterval(() => { if (!document.hidden) load(); }, window.APP.refreshInterval * 1000);
})();
