/* Trợ lý AI: phần không đụng DOM, chạy được cả trong Node để test (tests/js/assistant.test.js).
 *
 *   snapshot({ res, adjusted, candles, forecast, outlook, quote })  số liệu ô biểu đồ đang xem, gửi server làm ngữ cảnh
 *                forecast, outlook: dòng chú thích của Ichimoku dự phóng và của Tổng hợp hướng giá, [{ label, text }], nếu đang bật
 *                (trường `view` của POST /api/assistant/chats, server kiểm tra lại ở clean_view trong services/assistant.py)
 *   indicatorRows(candles)  giá trị các chỉ báo chuẩn tại nến cuối, tính bằng chính Indicators của biểu đồ (cùng công thức)
 *   markdown(text)          chữ Markdown của mô hình → HTML an toàn: thoát mọi thẻ HTML trước, chỉ dựng lại vài định dạng
 */

(function (root) {
  "use strict";

  const valid = (v) => typeof v === "number" && Number.isFinite(v);
  const escapeHtml = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const SEND_CANDLES = 250; // nến gửi kèm: đủ tính biến động một năm phiên ngày (server nhận tối đa 250)
  const QUOTE_KEYS = ["price", "change", "change_pct", "volume", "ref", "ceiling", "floor", "time"];
  // Chỉ báo luôn gửi kèm, tham số mặc định của biểu đồ: xu hướng (MA, Ichimoku, SuperTrend), động lượng (RSI, MACD, DMI),
  // biến động (Bollinger), dòng tiền (MFI). Không phụ thuộc người dùng đang bật chỉ báo nào.
  const STANDARD = [
    ["ma", { type: "SMA", period: 20 }],
    ["ma", { type: "SMA", period: 50 }],
    ["ma", { type: "SMA", period: 200 }],
    ["rsi", {}],
    ["macd", {}],
    ["bollinger", {}],
    ["ichimoku", {}],
    ["dmi", {}],
    ["mfi", {}],
    ["supertrend", {}],
  ];
  const SKIP_PLOTS = new Set(["cloud", "draw", "profile", "levels"]); // không phải một con số mỗi nến
  const round = (v) => (valid(v) ? Math.round(v * 100) / 100 : null);

  /* [{ name, value, prev }] tại nến cuối. Đường vẽ dịch tới (mây Ichimoku dịch 26 phiên) cho hai dòng: giá trị đang nằm ở nến
   * cuối (tính từ 26 nến trước) và giá trị sẽ vẽ ở 26 nến tới. Đường vẽ lùi (Chikou) không có giá trị ở nến cuối nên bỏ. */
  function indicatorRows(candles, I = root.Indicators) {
    if (!I || !candles || !candles.length) return [];
    const last = candles.length - 1;
    const rows = [];
    for (const [id, params] of STANDARD) {
      const def = I.get(id);
      if (!def) continue;
      let p, out;
      try {
        p = I.normalize(def, params);
        out = def.compute(candles, p, {});
      } catch (_) {
        continue; // một chỉ báo lỗi không làm hỏng cả ngữ cảnh
      }
      const plots = def.plots.filter((pl) => !SKIP_PLOTS.has(pl.type) && Array.isArray(out[pl.key]));
      const head = def.label ? def.label(p) : def.short;
      for (const pl of plots) {
        const arr = out[pl.key];
        const at = (i) => (i >= 0 && i < arr.length && valid(arr[i]) ? arr[i] : null);
        const shift = pl.offset ? pl.offset(p) : 0;
        const label = typeof pl.label === "function" ? pl.label(p) : pl.label;
        const name = plots.length > 1 ? `${head} · ${label}` : label;
        if (shift < 0) continue;
        if (shift > 0) {
          if (at(last - shift) !== null) rows.push({ name: `${name} tại nến cuối`, value: round(at(last - shift)), prev: round(at(last - 1 - shift)) });
          if (at(last) !== null) rows.push({ name: `${name} vẽ ở ${shift} nến tới`, value: round(at(last)), prev: null });
        } else if (at(last) !== null) {
          rows.push({ name, value: round(at(last)), prev: round(at(last - 1)) });
        }
      }
    }
    return rows;
  }

  const rowsOf = (list) => (list || []).map(({ label, text }) => ({ label: String(label ?? ""), text: String(text ?? "") })).filter((f) => f.label);

  function snapshot({ res = "D", adjusted = true, candles = [], forecast = [], outlook = [], quote = null, I } = {}) {
    const list = (candles || []).filter((c) => c && valid(c.time) && valid(c.open) && valid(c.high) && valid(c.low) && valid(c.close));
    const q = {};
    if (quote) for (const k of QUOTE_KEYS) if (valid(quote[k])) q[k] = quote[k];
    return {
      res,
      adjusted: adjusted !== false,
      candles: list.slice(-SEND_CANDLES).map((c) => [c.time, c.open, c.high, c.low, c.close, valid(c.volume) ? c.volume : null]),
      indicators: indicatorRows(list, I),
      forecast: rowsOf(forecast),
      outlook: rowsOf(outlook),
      quote: Object.keys(q).length ? q : null,
    };
  }

  /* ---------- Markdown → HTML ---------- */

  /* Định dạng trong dòng; text ĐÃ thoát HTML. Đoạn `code` giữ nguyên chữ bên trong. */
  function inline(text) {
    return text
      .split(/(`[^`\n]+`)/)
      .map((part, i) => {
        if (i % 2) return `<code>${part.slice(1, -1)}</code>`;
        return part
          .replace(/\*\*(?=\S)([\s\S]*?\S)\*\*/g, "<strong>$1</strong>")
          .replace(/__(?=\S)([\s\S]*?\S)__/g, "<strong>$1</strong>")
          .replace(/(^|[^*\w])\*(?=\S)([^*\n]*?\S)\*(?![*\w])/g, "$1<em>$2</em>")
          .replace(/(^|[^_\w])_(?=\S)([^_\n]*?\S)_(?![_\w])/g, "$1<em>$2</em>")
          .replace(/~~(?=\S)([\s\S]*?\S)~~/g, "<del>$1</del>");
      })
      .join("");
  }

  const cellsOf = (line) => line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => inline(escapeHtml(c.trim())));

  function markdown(src) {
    const lines = String(src ?? "").replace(/\r\n?/g, "\n").split("\n");
    const html = [];
    let para = [];
    let list = null; // { tag, start, items: [{ html, sub }] }
    const flushPara = () => {
      if (para.length) html.push(`<p>${para.map(inline).join("<br>")}</p>`);
      para = [];
    };
    const flushList = () => {
      if (!list) return;
      const start = list.tag === "ol" && list.start !== 1 ? ` start="${list.start}"` : "";
      html.push(`<${list.tag}${start}>${list.items.map((it) => `<li${it.sub ? ' class="sub"' : ""}>${it.html}</li>`).join("")}</${list.tag}>`);
      list = null;
    };
    const flush = () => { flushPara(); flushList(); };

    for (let i = 0; i < lines.length; i++) {
      const raw = lines[i];
      let m;
      if (/^\s*```/.test(raw)) {
        flush();
        const code = [];
        for (i++; i < lines.length && !/^\s*```/.test(lines[i]); i++) code.push(escapeHtml(lines[i]));
        html.push(`<pre><code>${code.join("\n")}</code></pre>`);
        continue;
      }
      if (!raw.trim()) { flush(); continue; }
      if ((m = raw.match(/^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/))) {
        flush();
        const level = Math.min(6, m[1].length + 2); // # → h3: trong khung chat nhỏ, tiêu đề không cần to
        html.push(`<h${level}>${inline(escapeHtml(m[2]))}</h${level}>`);
        continue;
      }
      if (/^\s{0,3}([-*_])(\s*\1){2,}\s*$/.test(raw)) { flush(); html.push("<hr>"); continue; }
      if (raw.trim().startsWith("|") && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1])) {
        flush();
        const head = cellsOf(raw);
        const body = [];
        for (i += 2; i < lines.length && lines[i].trim().startsWith("|"); i++) body.push(cellsOf(lines[i]));
        i--;
        html.push(
          `<div class="md-table"><table><thead><tr>${head.map((c) => `<th>${c}</th>`).join("")}</tr></thead>` +
          `<tbody>${body.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`
        );
        continue;
      }
      const bullet = raw.match(/^(\s*)([-*+•])\s+(.*)$/);
      const numbered = !bullet && raw.match(/^(\s*)(\d{1,3})[.)]\s+(.*)$/);
      if (bullet || numbered) {
        const [, indent, mark, text] = bullet || numbered;
        const tag = bullet ? "ul" : "ol";
        const sub = indent.replace(/\t/g, "  ").length >= 2;
        flushPara();
        if (!list || (list.tag !== tag && !sub)) {
          flushList();
          list = { tag, start: bullet ? 1 : Number(mark), items: [] };
        }
        list.items.push({ html: inline(escapeHtml(text)), sub });
        continue;
      }
      if ((m = raw.match(/^\s*>\s?(.*)$/))) { flush(); html.push(`<blockquote>${inline(escapeHtml(m[1]))}</blockquote>`); continue; }
      if (list && /^\s{2,}\S/.test(raw)) { // dòng thụt lề ngay dưới một mục: phần tiếp của mục đó
        list.items[list.items.length - 1].html += "<br>" + inline(escapeHtml(raw.trim()));
        continue;
      }
      flushList();
      para.push(escapeHtml(raw.trim()));
    }
    flush();
    return html.join("");
  }

  const AssistantCore = { snapshot, indicatorRows, markdown, escapeHtml, STANDARD, SEND_CANDLES };
  root.AssistantCore = AssistantCore;
  if (typeof module !== "undefined" && module.exports) module.exports = AssistantCore;
})(globalThis);
