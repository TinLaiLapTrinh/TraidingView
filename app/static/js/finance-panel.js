/* Tab "Tài chính" của thanh Thông tin trang biểu đồ và nút "Xuất báo cáo doanh nghiệp" (người dùng yêu cầu 27/12/2026).

   Số từ /api/panel/financials/<mã>?period=quarter|year (services/financials.py): 5 quý (hoặc 5 năm) gần nhất của ba báo cáo,
   chỉ số tự tính, F-Score, điểm StockBoard 5 trục (mạng nhện như ảnh mẫu người dùng gửi) và lưới lọc 3 khung thời gian.
   stock-panel.js gọi FinancePanel.parts() để lấy HTML và FinancePanel.ensure() để tải; bấm Quý/Năm, mở bảng đầy đủ, xuất báo
   cáo do file này tự lo (bắt sự kiện trên document).

   Phần đầu (định dạng, tọa độ mạng nhện) là hàm thuần, chạy được bằng Node (tests/js/finance.test.js). */
(function (root) {
  "use strict";

  const AXES = [
    ["valuation", "Định giá"],
    ["efficiency", "Hiệu quả"],
    ["health", "Sức khỏe TC"],
    ["rs", "Sức mạnh RS"],
    ["flow", "Dòng tiền"],
  ];
  const MARKS = { good: ["Tốt", "up"], flat: ["Trung tính", "flat"], bad: ["Xấu", "down"], flag: ["Cờ đỏ", "down"] };
  const VIEW_TONE = {
    "Tích cực": "up", "Tích cực thận trọng": "up", "Trung lập – theo dõi": "flat",
    "Thận trọng – chưa nên giải ngân": "down", "Tiêu cực – tránh": "down",
  };

  /* ---------- Hàm thuần ---------- */
  const isN = (v) => typeof v === "number" && Number.isFinite(v);
  const vn = (v, digits = 0) => (isN(v) ? v.toLocaleString("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits }) : "—");
  /* Đồng -> tỷ đồng, không kèm chữ "tỷ" (đơn vị ghi ở đầu bảng). Dưới 10 tỷ giữ 1 số lẻ. */
  const bn = (v) => (isN(v) ? vn(v / 1e9, Math.abs(v / 1e9) < 10 ? 1 : 0) : "—");
  const pct = (v, digits = 1, signed = false) => (isN(v) ? `${signed && v > 0 ? "+" : ""}${vn(v, digits)}%` : "—");

  /* Đỉnh của mạng nhện: values 0–10 (null vẽ ở 0), trục đầu tiên hướng lên, đi theo chiều kim đồng hồ. */
  function radarPoints(values, cx, cy, r) {
    const n = values.length;
    return values.map((v, k) => {
      const a = (2 * Math.PI * k) / n;
      const s = (isN(v) ? Math.max(0, Math.min(10, v)) : 0) / 10;
      return [cx + r * s * Math.sin(a), cy - r * s * Math.cos(a)];
    });
  }

  /* Tên file từ header Content-Disposition (filename="PNJ_Phan_tich_co_ban_25122026.pdf"), không có thì `fallback`. */
  function fileNameOf(header, fallback) {
    const m = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(header || "");
    return m ? decodeURIComponent(m[1]) : fallback;
  }

  function radarSvg(scores, size = 210) {
    const w = size * 1.45;
    const cx = w / 2;
    const cy = size / 2 + 4;
    const r = size * 0.33;
    const vals = AXES.map(([k]) => (scores ? scores[k] : null));
    const poly = (pts) => pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
    let out = "";
    [2, 4, 6, 8, 10].forEach((ring) => {
      out += `<polygon class="fp-ring" points="${poly(radarPoints(AXES.map(() => ring), cx, cy, r))}"/>`;
    });
    radarPoints(AXES.map(() => 10), cx, cy, r).forEach(([x, y]) => {
      out += `<line class="fp-ring" x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}"/>`;
    });
    out += `<polygon class="fp-area" points="${poly(radarPoints(vals, cx, cy, r))}"/>`;
    radarPoints(AXES.map(() => 12.4), cx, cy, r).forEach(([x, y], k) => {
      const anchor = Math.abs(x - cx) < 6 ? "middle" : x > cx ? "start" : "end";
      out += `<text x="${x.toFixed(1)}" y="${y.toFixed(1)}" text-anchor="${anchor}" class="fp-axis">${AXES[k][1]}</text>`
        + `<text x="${x.toFixed(1)}" y="${(y + 12).toFixed(1)}" text-anchor="${anchor}" class="fp-axis-v">${isN(vals[k]) ? vn(vals[k], 1) : "—"}</text>`;
    });
    return `<svg class="fp-radar" viewBox="0 0 ${w.toFixed(0)} ${size + 8}" role="img" aria-label="Điểm 5 trục">${out}</svg>`;
  }

  /* Cột nhỏ 5 kỳ (âm vẽ đỏ, xuống dưới đường 0). */
  function barsSvg(values, labels, w = 300, h = 96) {
    const vals = values.map((v) => (isN(v) ? v : null));
    const known = vals.filter((v) => v !== null);
    if (!known.length) return "";
    const hi = Math.max(0, ...known);
    const lo = Math.min(0, ...known);
    const top = 14;
    const bottom = 16;
    const span = hi - lo || 1;
    const scale = (h - top - bottom) / span;
    const y0 = top + hi * scale;
    const slot = w / vals.length;
    let out = `<line class="fp-zero" x1="0" x2="${w}" y1="${y0.toFixed(1)}" y2="${y0.toFixed(1)}"/>`;
    vals.forEach((v, i) => {
      const cx = slot * (i + 0.5);
      out += `<text class="fp-lab" x="${cx.toFixed(1)}" y="${h - 3}" text-anchor="middle">${labels[i] || ""}</text>`;
      if (v === null) return;
      const y1 = Math.min(y0, y0 - v * scale);
      const hh = Math.max(Math.abs(v * scale), 1);
      out += `<rect class="${v < 0 ? "fp-neg" : "fp-pos"}" x="${(cx - slot * 0.3).toFixed(1)}" y="${y1.toFixed(1)}" width="${(slot * 0.6).toFixed(1)}" height="${hh.toFixed(1)}" rx="2"/>`
        + `<text class="fp-val" x="${cx.toFixed(1)}" y="${(v < 0 ? y1 + hh + 10 : y1 - 3).toFixed(1)}" text-anchor="middle">${bn(v)}</text>`;
    });
    return `<svg class="fp-bars" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">${out}</svg>`;
  }

  const api = { radarPoints, fileNameOf, vn, bn, pct, radarSvg, barsSvg };
  root.FinanceCore = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (typeof document === "undefined") return;

  /* ---------- Trình duyệt ---------- */
  const esc = root.esc || ((s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`));
  const KEY = "stockboard.financePeriod";
  let period = (() => { try { return localStorage.getItem(KEY) === "year" ? "year" : "quarter"; } catch (_) { return "quarter"; } })();
  const cache = new Map(); // "mã|kỳ" -> {at, value | error}
  const STALE_MS = 30 * 60 * 1000; // BCTC đổi theo quý, server giữ 6 giờ: hỏi lại sau 30 phút là đủ
  let onReady = null;
  let pending = new Set();

  function keyOf(ticker) { return `${ticker}|${period}`; }

  /* Tải nếu chưa có hoặc đã cũ; xong thì gọi ready() để stock-panel vẽ lại. */
  function ensure(ticker, ready) {
    onReady = ready;
    const k = keyOf(ticker);
    const hit = cache.get(k);
    if ((hit && Date.now() - hit.at < STALE_MS) || pending.has(k)) return;
    pending.add(k);
    root.api(`panel/financials/${encodeURIComponent(ticker)}`, { period })
      .then((value) => cache.set(k, { at: Date.now(), value }))
      .catch((e) => cache.set(k, { at: Date.now() - STALE_MS + 60000, error: e.message })) // lỗi: một phút sau thử lại
      .finally(() => { pending.delete(k); if (onReady) onReady(); });
  }

  const sec = (title, html, extra = "") => `<section class="sp-sec fp-sec"${extra}><h3>${title}</h3>${html}</section>`;
  const tone = (v) => (!isN(v) ? "" : v > 0 ? "up" : v < 0 ? "down" : "flat");

  function scoreBox(d) {
    const s = d.summary || {};
    const sc = d.scores || {};
    const fs = d.fscore;
    const rows = [
      ["Vốn hóa", isN(s.market_cap) ? `${bn(s.market_cap)} tỷ` : "—"], ["Beta", vn(s.beta, 2)],
      ["KLCP lưu hành", vn(s.shares)], ["EPS 4 quý", vn(s.eps)], ["BVPS", vn(s.bvps)],
      ["ROA", pct(s.roa, 2)], ["P/E", vn(s.pe, 2)], ["P/B", vn(s.pb, 2)], ["ROE", pct(s.roe, 2)],
    ];
    const total = isN(sc.total) ? vn(sc.total, 1) : "—";
    return sec(`Điểm StockBoard <span class="muted">· ${esc(d.form_name || "")}${d.group ? ` · ${esc(d.group)}` : ""}</span>`, `
      <div class="fp-score">
        <div class="fp-total" title="Trung bình 5 trục 0–10 do StockBoard tự tính (cách tính ở cuối tab)"><b>${total}</b><span>/10</span></div>
        <div class="fp-f" title="Piotroski F-Score trên số 4 quý: số tiêu chí đạt / số tiêu chí có dữ liệu">F-Score <b>${fs ? `${fs.score}/${fs.max}` : "—"}</b></div>
      </div>
      ${radarSvg(sc)}
      <dl class="fp-grid">${rows.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("")}</dl>
      <p class="fp-note muted">Giá ${vn(s.price)} đồng, phiên ${s.price_date ? esc(s.price_date.split("-").reverse().join("/")) : "—"} (kho StockBoard). EPS = LNST cổ đông mẹ 4 quý / số cổ phiếu; P/E, P/B tự tính.</p>`);
  }

  function keyTable(d) {
    const labels = (d.periods || []).map((p) => p.label);
    const k = d.key || {};
    const r = d.ratios || {};
    const bank = d.form === "BANK";
    const lines = [
      [bank ? "Tổng thu nhập HĐ" : "Doanh thu thuần", k.revenue, "bn"],
      bank ? ["Thu nhập lãi thuần", k.nii, "bn"] : ["Lợi nhuận gộp", k.gross, "bn"],
      ["LNTT", k.pretax, "bn"],
      ["LNST cổ đông mẹ", k.parent, "bn"],
      ["EPS kỳ (đồng)", k.eps, "n"],
      ["Tăng trưởng DT", r.revenue_yoy, "s"],
      ["Tăng trưởng LNST mẹ", r.parent_yoy, "s"],
      bank ? null : ["Biên gộp", r.gross_margin, "%"],
      ["Biên ròng", r.net_margin, "%"],
      ["ROE 4 quý", r.roe, "%"],
      ["ROA 4 quý", r.roa, "%"],
      bank ? ["Cho vay / tiền gửi", r.ldr, "%"] : ["Nợ vay / vốn chủ", r.debt_equity, "x"],
      ["Tổng tài sản", k.assets, "bn"],
      ["Vốn chủ sở hữu", k.equity, "bn"],
      ["Dòng tiền KD", k.cfo, "bn"],
    ].filter((x) => x && (x[1] || []).some(isN));
    const BIG = 1e14; // từ 100.000 tỷ (tổng tài sản ngân hàng) ghi theo nghìn tỷ: số 7 chữ số làm bảng tràn thanh bên
    const big = (vals) => (vals || []).some((v) => isN(v) && Math.abs(v) >= BIG);
    const cell = (v, kind) => {
      if (kind === "bn") return `<td class="${v < 0 ? "down" : ""}">${bn(v)}</td>`;
      if (kind === "tn") return `<td class="${v < 0 ? "down" : ""}">${isN(v) ? vn(v / 1e12, 1) : "—"}</td>`;
      if (kind === "s") return `<td class="${tone(v)}">${pct(v, 1, true)}</td>`;
      if (kind === "%") return `<td>${pct(v)}</td>`;
      if (kind === "x") return `<td>${vn(v, 2)}</td>`;
      return `<td class="${v < 0 ? "down" : ""}">${vn(v)}</td>`;
    };
    const head = labels.map((l) => `<th title="${esc(l)}">${esc(short(l))}</th>`).join(""); // Q3/25: thanh bên hẹp, nhường chỗ cho số
    const body = lines.map(([name, vals, kind]) => {
      const k2 = kind === "bn" && big(vals) ? "tn" : kind;
      return `<tr><th scope="row">${name}${k2 === "tn" ? ` <small class="muted">(nghìn tỷ)</small>` : ""}</th>${(vals || []).map((v) => cell(v, k2)).join("")}</tr>`;
    }).join("");
    const rev = barsSvg(k.revenue || [], labels.map(short));
    const par = barsSvg(k.parent || [], labels.map(short));
    return sec(`Tổng quan BCTC <span class="muted">· tỷ đồng</span>`, `
      <div class="fp-charts"><div><small class="muted">${bank ? "Tổng thu nhập HĐ" : "Doanh thu"}</small>${rev}</div>
        <div><small class="muted">LNST cổ đông mẹ</small>${par}</div></div>
      <div class="fp-wrap"><table class="fp-table"><thead><tr><th></th>${head}</tr></thead><tbody>${body}</tbody></table></div>
      <button type="button" class="fp-more" data-fin-full>Xem đủ 3 báo cáo</button>`);
  }

  const short = (label) => (label.length > 5 ? label.replace(/^Q(\d)\/\d\d(\d\d)$/, "Q$1/$2") : label);

  function screenHtml(d) {
    const s = d.screen;
    if (!s) return "";
    const views = Object.values(s.views || {}).map((v) => `
      <div class="fp-view"><small class="muted">${esc(v.name)} · ${esc(v.span)}</small>
        <b class="${VIEW_TONE[v.view] || ""}">${esc(v.view)}</b></div>`).join("");
    const rows = (s.rows || []).map((r) => {
      const [label, cls] = MARKS[r.mark] || ["", ""];
      return `<li title="${esc(r.why)}"><span class="fp-mark ${cls}">${r.mark === "flag" ? "⚑" : "●"}</span>
        <span class="fp-crit">${r.engine ? "<b>" : ""}${esc(r.name)}${r.engine ? "</b>" : ""}</span>
        <span class="fp-now">${esc(r.now || "")}</span><span class="fp-lbl ${cls}">${label}</span></li>`;
    }).join("");
    return sec("Lưới lọc 3 khung thời gian", `<div class="fp-views">${views}</div><ul class="fp-list">${rows}</ul>
      <p class="fp-note muted">Chỉ số in đậm là chỉ số động cơ (hệ số 2). Rê chuột vào từng dòng để xem lý do. Kết quả lọc từ số liệu công khai, không phải khuyến nghị mua bán.</p>`);
  }

  function checksHtml(d) {
    const parts = (d.checks || []).map((c) => `${esc(c.name)} tự tính ${vn(c.mine, 2)}, VNDirect ${vn(c.vnd, 2)} (lệch ${vn(c.diff, 1)}%)`);
    return `<p class="sp-src muted">${parts.length ? `Đối chiếu VNDirect: ${parts.join("; ")}. VNDirect lấy vốn bình quân 5 quý nên ROE, ROA có thể lệch.<br>` : ""}
      Nguồn: ${esc(d.source || "")}. Điểm 5 trục: định giá (P/E, P/B trong 5 năm và so với ngành), hiệu quả (ROE, ROA so với ngành, biên ròng),
      sức khỏe (F-Score, nợ vay, thanh toán, dòng tiền), RS (tăng giá 3–12 tháng xếp hạng toàn thị trường), dòng tiền (CMF 20 phiên).</p>`;
  }

  /* HTML các khối của tab (stock-panel.js đưa vào paint). */
  function parts(ticker) {
    ensure(ticker, onReady);
    const toggle = `<div class="fp-period" role="group" aria-label="Kỳ báo cáo">
      <button type="button" data-fin-period="quarter" aria-pressed="${period === "quarter"}">5 quý</button>
      <button type="button" data-fin-period="year" aria-pressed="${period === "year"}">5 năm</button></div>`;
    const hit = cache.get(keyOf(ticker));
    if (!hit) return [toggle, `<p class="sp-empty muted">Đang tải BCTC…</p>`];
    if (hit.error) return [toggle, `<p class="sp-empty">Chưa lấy được BCTC: ${esc(hit.error)}</p>`];
    const d = hit.value;
    return [toggle, scoreBox(d), keyTable(d), screenHtml(d), checksHtml(d)];
  }

  /* ---------- Bảng đầy đủ (hộp thoại) ---------- */
  let dialog = null;
  let fullKind = "INCOME";

  function fullHtml(d) {
    const kinds = Object.entries(d.tables || {});
    const t = (d.tables || {})[fullKind] || (kinds[0] && kinds[0][1]);
    const labels = (d.periods || []).map((p) => p.label);
    const tabs = kinds.map(([k, v]) => `<button type="button" data-fin-kind="${k}" aria-selected="${t === v}">${esc(v.name)}</button>`).join("");
    const rows = t ? t.lines.map((ln) => `<tr class="lv${Math.min(ln.level || 0, 3)}"><th scope="row">${esc(ln.name)}</th>
      ${ln.values.map((v) => `<td class="${v < 0 ? "down" : ""}">${bn(v)}</td>`).join("")}<td class="${tone(ln.yoy)}">${pct(ln.yoy, 1, true)}</td></tr>`).join("") : "";
    return `<header class="fp-dhead"><h2>${esc(d.ticker)} · Báo cáo tài chính ${period === "year" ? "5 năm" : "5 quý"} <span class="muted">(tỷ đồng)</span></h2>
      <button type="button" class="fp-close" data-fin-close aria-label="Đóng">×</button></header>
      <nav class="fp-dtabs" role="tablist">${tabs}</nav>
      <div class="fp-dwrap"><table class="fp-table fp-full"><thead><tr><th>Chỉ tiêu</th>${labels.map((l) => `<th>${esc(l)}</th>`).join("")}
      <th title="Kỳ mới nhất so với cùng kỳ năm trước">Cùng kỳ</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="sp-src muted">Nguồn: BCTC VNDirect (mẫu ${esc(d.form_name || "")}), số đồng đổi ra tỷ đồng. Cột "Cùng kỳ": kỳ mới nhất so với cùng kỳ năm trước, nền âm thì để trống.</p>`;
  }

  function openFull(ticker) {
    const hit = cache.get(keyOf(ticker));
    if (!hit || !hit.value) return;
    if (!dialog) {
      dialog = document.createElement("dialog");
      dialog.className = "fp-dialog";
      document.body.append(dialog);
      dialog.addEventListener("click", (e) => {
        if (e.target === dialog || e.target.closest("[data-fin-close]")) dialog.close();
        const kind = e.target.closest("[data-fin-kind]");
        if (kind) { fullKind = kind.dataset.finKind; dialog.innerHTML = fullHtml(dialog._data); }
      });
    }
    dialog._data = hit.value;
    dialog.innerHTML = fullHtml(hit.value);
    dialog.showModal();
  }

  /* ---------- Xuất báo cáo PDF ---------- */
  async function exportReport(btn, ticker) {
    if (btn.disabled) return;
    const old = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = "Đang tạo…";
    btn.title = "Đang lấy BCTC và dựng báo cáo, thường 5–15 giây";
    try {
      const res = await fetch(`/api/report/company/${encodeURIComponent(ticker)}`);
      if (!res.ok) {
        let body = {};
        try { body = await res.json(); } catch (_) { /* không phải JSON */ }
        if (res.status === 503 && body.html && confirm(`${body.error}\n\nTải bản HTML (mở bằng trình duyệt rồi in ra PDF) không?`)) {
          location.href = body.html;
          return;
        }
        throw new Error(body.error || `Lỗi ${res.status}`);
      }
      const blob = await res.blob();
      const name = fileNameOf(res.headers.get("Content-Disposition"), `${ticker.split(":").pop()}_Phan_tich_co_ban.pdf`);
      const url = URL.createObjectURL(blob);
      const a = Object.assign(document.createElement("a"), { href: url, download: name });
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch (e) {
      alert(`Chưa xuất được báo cáo: ${e.message}`);
    } finally {
      btn.disabled = false;
      btn.innerHTML = old;
      btn.title = "Xuất báo cáo phân tích cơ bản (PDF dạng slide) và tải về máy";
    }
  }

  /* Nút đặt sau mã, sàn, ngôi sao ở đầu thanh Thông tin. */
  function reportButton(ticker) {
    return `<button type="button" class="fp-report" data-fin-report="${esc(ticker)}"
      title="Xuất báo cáo phân tích cơ bản (PDF dạng slide) và tải về máy">⤓ Báo cáo DN</button>`;
  }

  document.addEventListener("click", (e) => {
    const rep = e.target.closest("[data-fin-report]");
    if (rep) { exportReport(rep, rep.dataset.finReport); return; }
    const per = e.target.closest("[data-fin-period]");
    if (per && per.dataset.finPeriod !== period) {
      period = per.dataset.finPeriod;
      try { localStorage.setItem(KEY, period); } catch (_) { /* không nhớ được thì thôi */ }
      if (onReady) onReady();
      return;
    }
    const full = e.target.closest("[data-fin-full]");
    if (full) openFull(root.APP && root.FinancePanel.ticker ? root.FinancePanel.ticker() : "");
  });

  root.FinancePanel = { parts, ensure, reportButton, ticker: null };
})(typeof globalThis !== "undefined" ? globalThis : this);
