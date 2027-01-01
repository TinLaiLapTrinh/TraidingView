/* Màu nền biểu đồ nến do người dùng chọn (nút bảng màu trên thanh công cụ, người dùng yêu cầu 31/12/2026).
 * Chỉ đổi biểu đồ của trang này: ghi đè Theme.chart (common.js) rồi bắn "themechange", nên nến, chỉ báo, hình vẽ tự tô lại; các
 * trang khác không nạp file này nên giữ màu giao diện. Nhớ riêng cho giao diện tối và sáng, vì nền hợp chữ trắng thì không hợp chữ đen.
 * Lưới và nền chú thích tính từ màu nền. Màu tự chọn mà quá sáng (giao diện tối) hoặc quá tối (giao diện sáng) thì kéo về mức chữ
 * vẫn đọc được. Phải nạp sau common.js, trước history-chart.js: biểu đồ dựng lên là đúng màu ngay. */
(function (root) {
  "use strict";

  const KEY = "stockboard.chartBg"; // {dark: "#0b1a2b", light: "#fbf6ea", grid: false}; thiếu màu = theo giao diện
  const HEX = /^#[0-9a-f]{6}$/i;
  const PRESETS = {
    dark: [["#000000", "Đen"], ["#131722", "Than"], ["#1e222d", "Xám than"], ["#0b1a2b", "Xanh đêm"], ["#0f1f1a", "Xanh rêu"], ["#231a14", "Nâu đất"]],
    light: [["#ffffff", "Trắng"], ["#f3f4f6", "Xám nhạt"], ["#fbf6ea", "Kem"], ["#eef5fb", "Xanh nhạt"], ["#eff7f0", "Lá non"], ["#fdf1ee", "Hồng đất"]],
  };
  const DARK_MAX = 0.06; // độ sáng (WCAG) lớn nhất của nền tối: chữ xám nhạt vẫn tương phản trên 7 lần
  const LIGHT_MIN = 0.75; // độ sáng nhỏ nhất của nền sáng

  const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const hexOf = (c) => "#" + c.map((x) => Math.round(x).toString(16).padStart(2, "0")).join("");
  const mix = (a, b, k) => hexOf(rgb(a).map((x, i) => x + (rgb(b)[i] - x) * k));
  const luminance = (hex) => {
    const [r, g, b] = rgb(hex).map((x) => { const v = x / 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };

  /* Màu dùng được làm nền: giữ sắc màu, chỉ pha thêm đen / trắng tới khi chữ đọc được. */
  function readable(hex, light) {
    let out = hex;
    for (let k = 0; k <= 1 && (light ? luminance(out) < LIGHT_MIN : luminance(out) > DARK_MAX); k += 0.05) out = mix(hex, light ? "#ffffff" : "#000000", k);
    return out;
  }

  /* Màu biểu đồ khi đã chọn nền. base: Theme.chart của giao diện. */
  function paint(base, hex, light, grid) {
    if (!hex && grid) return base;
    const background = hex ? readable(hex, light) : base.background;
    const ink = light ? "#000000" : "#ffffff";
    const [r, g, b] = rgb(background);
    return {
      ...base, background, label: background,
      grid: !grid ? background : hex ? mix(background, ink, 0.07) : base.grid, // tắt lưới: vẽ trùng màu nền
      border: hex ? mix(background, ink, 0.16) : base.border,
      legend: hex ? `rgba(${r}, ${g}, ${b}, 0.84)` : base.legend,
    };
  }

  function clean(value) {
    const v = value && typeof value === "object" ? value : {};
    return { dark: HEX.test(v.dark) ? v.dark.toLowerCase() : null, light: HEX.test(v.light) ? v.light.toLowerCase() : null, grid: v.grid !== false };
  }

  root.ChartBackground = { PRESETS, readable, paint, clean, luminance };
  if (typeof module !== "undefined" && module.exports) { module.exports = root.ChartBackground; return; }

  const drop = document.getElementById("bg-drop");
  const grid = document.getElementById("hist-grid");
  if (!drop || !grid) return;
  const load = (text) => { try { return clean(JSON.parse(text)); } catch (_) { return clean(null); } };
  let pick = load(localStorage.getItem(KEY));
  const side = () => (Theme.light ? "light" : "dark");
  const own = Object.getOwnPropertyDescriptor(Theme, "chart").get;
  Object.defineProperty(Theme, "chart", { configurable: true, get: () => paint(own.call(Theme), pick[side()], Theme.light, pick.grid) });

  const menu = drop.querySelector(".tb-menu");
  function render() {
    const now = pick[side()];
    const custom = now && !PRESETS[side()].some(([hex]) => hex === now);
    // Phần chữ đè lên biểu đồ (chú thích) dùng biến CSS này
    if (now) grid.style.setProperty("--legend-bg", Theme.chart.legend);
    else grid.style.removeProperty("--legend-bg");
    menu.innerHTML = `<span class="tb-menu-head">Màu nền biểu đồ (giao diện ${Theme.light ? "sáng" : "tối"})</span>
      <div class="bg-row">${PRESETS[side()].map(([hex, name]) =>
        `<button type="button" class="bg-dot" data-bg="${hex}" aria-pressed="${hex === now}" style="--c:${hex}" title="${name}" aria-label="${name}"></button>`).join("")}
        <label class="bg-dot bg-own" data-on="${!!custom}" title="Tự chọn màu"${custom ? ` style="--c:${readable(now, Theme.light)}"` : ""}><input type="color" value="${now || Theme.chart.background}" aria-label="Tự chọn màu nền">${custom ? "" : "+"}</label></div>
      <button type="button" class="tb-check" data-bg="" aria-pressed="${!now}">Theo giao diện</button>
      <button type="button" class="tb-check" data-grid aria-pressed="${pick.grid}">Hiện lưới</button>`;
  }

  // Bảng ⚙ Hiển thị (chart-display.js) cũng bật tắt lưới: dùng chung một cài đặt với nút này.
  root.ChartBackground.gridOn = () => pick.grid;
  root.ChartBackground.setGrid = (on) => { if (on !== pick.grid) apply({ grid: on }); };

  function apply(next, redraw = true) {
    pick = clean({ ...pick, ...next });
    try { localStorage.setItem(KEY, JSON.stringify(pick)); } catch (_) { /* không nhớ được thì vẫn đổi cho lần này */ }
    dispatchEvent(new Event("themechange"));
    if (redraw) render();
  }

  menu.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    apply(b.dataset.bg === undefined ? { grid: !pick.grid } : { [side()]: b.dataset.bg || null });
  });
  // Đang kéo bảng màu: đổi nền theo ngay nhưng không dựng lại danh sách (dựng lại thì bảng màu của trình duyệt đóng mất)
  menu.addEventListener("input", (e) => { if (e.target.type === "color") apply({ [side()]: e.target.value }, false); });
  menu.addEventListener("change", (e) => { if (e.target.type === "color") render(); });
  addEventListener("themechange", () => { if (!menu.contains(document.activeElement)) render(); });
  addEventListener("storage", (e) => { // đổi ở cửa sổ khác
    if (e.key !== KEY) return;
    pick = load(e.newValue);
    dispatchEvent(new Event("themechange"));
    render();
  });
  render();
})(globalThis);
