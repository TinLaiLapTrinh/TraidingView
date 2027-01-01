/* Tiện ích dùng chung + ô tìm kiếm toàn cục */

const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const isNum = (v) => typeof v === "number" && Number.isFinite(v);

const fmt = {
  price(v, currency) {
    if (!isNum(v)) return "—";
    const vnd = currency === "VND";
    return v.toLocaleString("vi-VN", {
      minimumFractionDigits: vnd ? 0 : 2,
      maximumFractionDigits: vnd ? 0 : Math.abs(v) < 1 ? 4 : 2,
    });
  },
  signed(v, currency) {
    if (!isNum(v)) return "—";
    return (v > 0 ? "+" : "") + fmt.price(v, currency);
  },
  pct(v) {
    if (!isNum(v)) return "—";
    return (v > 0 ? "+" : "") + v.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + "%";
  },
  num(v, digits = 2) {
    if (!isNum(v)) return "—";
    return v.toLocaleString("vi-VN", { maximumFractionDigits: digits });
  },
  compact(v) {
    if (!isNum(v)) return "—";
    const units = [[1e12, "T"], [1e9, "B"], [1e6, "M"], [1e3, "K"]];
    for (const [size, suffix] of units) {
      if (Math.abs(v) >= size) return (v / size).toLocaleString("vi-VN", { maximumFractionDigits: 2 }) + " " + suffix;
    }
    return v.toLocaleString("vi-VN");
  },
};

const changeClass = (v) => (!isNum(v) || v === 0 ? "flat" : v > 0 ? "up" : "down");

/* Số kiểu Việt Nam trong ô nhập (người dùng yêu cầu 26/12/2026 cho toàn web): dấu chấm ngăn nghìn, 3 số một dấu; dấu phẩy thập phân.
   Ô <input data-num> tự chèn dấu chấm khi gõ (gõ 120000 thấy 120.000); data-num="int" không nhận số lẻ. Dấu chấm do trang tự đặt nên
   gõ dấu chấm không có tác dụng; số lẻ gõ dấu phẩy: 24,5. Đọc giá trị bằng vnNum.parse, KHÔNG dùng Number(input.value): "1.000" thành 1. */
const vnNum = {
  /* Chữ đang gõ -> chữ đã chèn dấu chấm. Chỉ giữ chữ số, một dấu phẩy, dấu trừ ở đầu. */
  tidy(text, integer = false) {
    let t = String(text ?? "").replace(/[^\d,-]/g, "");
    const neg = t.startsWith("-");
    t = t.replace(/-/g, "");
    if (integer) t = t.replace(/,/g, "");
    const [head, ...rest] = t.split(",");
    const int = head.replace(/^0+(?=\d)/, "").replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    return (neg ? "-" : "") + int + (rest.length ? "," + rest.join("") : "");
  },
  /* "120.000" -> 120000, "24,5" -> 24.5, "1234" -> 1234. Trống -> null, sai dạng -> NaN. */
  parse(text) {
    const t = String(text ?? "").replace(/\s/g, "");
    if (!t) return null;
    if (!/\d/.test(t) || !/^-?(\d{1,3}(\.\d{3})+|\d*)(,\d*)?$/.test(t)) return NaN;
    return Number(t.replace(/\./g, "").replace(",", "."));
  },
  /* Số -> chữ đặt sẵn vào ô: 120000 -> "120.000", 24.5 -> "24,5". Không có số -> "". */
  input(v, digits = 4) {
    return isNum(v) ? v.toLocaleString("vi-VN", { maximumFractionDigits: digits }) : "";
  },
  /* Định dạng lại ô đang gõ, giữ con trỏ sau đúng chữ số người dùng vừa gõ. */
  live(el) {
    const old = el.value;
    const neat = vnNum.tidy(old, el.dataset.num === "int");
    if (neat === old) return;
    const kept = /[\d,-]/;
    const caret = el.selectionStart ?? old.length;
    let want = [...old.slice(0, caret)].filter((c) => kept.test(c)).length;
    let pos = 0;
    while (pos < neat.length && want > 0) if (kept.test(neat[pos++])) want--;
    el.value = neat;
    try { el.setSelectionRange(pos, pos); } catch (_) { /* ô không hỗ trợ đặt con trỏ */ }
  },
};
if (typeof document !== "undefined" && document.addEventListener) {
  document.addEventListener("input", (e) => {
    const el = e.target;
    if (el && el.matches && el.matches("input[data-num]")) vnNum.live(el);
  });
}

async function api(path, params = {}) {
  const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v != null));
  const query = qs.toString();
  const res = await fetch(`/api/${path}${query ? "?" + query : ""}`);
  let body = null;
  try { body = await res.json(); } catch (_) { /* không phải JSON */ }
  if (!res.ok) {
    const err = new Error((body && body.error) || `Lỗi ${res.status}`);
    err.status = res.status;
    throw err;
  }
  return body;
}

function showError(message) {
  const el = document.getElementById("error");
  if (!el) return;
  el.textContent = message || "";
  el.hidden = !message;
}

function debounce(fn, ms) {
  let t;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), ms);
  };
}

/* ---------- Giao diện sáng / tối ----------
 * Lựa chọn nằm ở localStorage THEME_KEY. Script nhỏ trong <head> của base.html đặt data-theme lên <html> trước khi trang hiện,
 * nên không chớp nền tối. Ở đây chỉ có nút gạt trên thanh trên cùng (#theme-switch) và màu cho phần vẽ bằng canvas (biểu đồ).
 * Trang không có thuộc tính data-theme (trang backtest chép common.js) luôn là nền tối.
 * Đổi giao diện thì bắn sự kiện "themechange" trên window: biểu đồ nghe để tô lại. */
const THEME_KEY = "stockboard.theme";
const chartColors = {}; // "light" | "dark" -> màu biểu đồ đã đọc từ CSS
const Theme = {
  get light() { return document.documentElement.dataset.theme === "light"; },
  /* Màu của biểu đồ Lightweight Charts và nền nhãn vẽ trên canvas: đọc biến CSS --panel, --chart-grid, --border, --text,
   * --legend-bg của giao diện đang dùng, nên bảng màu chỉ đặt một chỗ (đầu style.css; giao diện tím đen từ 28/12/2026). Trang
   * thiếu biến nào (trang backtest chép common.js, có bảng màu riêng, không có --chart-grid) thì dùng màu cũ. Mỗi giao diện đọc
   * một lần. Biến phải là mã hex #rrggbb: Lightweight Charts và textOn (chart-drawings.js) đọc thẳng chuỗi này. */
  get chart() {
    const key = Theme.light ? "light" : "dark";
    if (!chartColors[key]) {
      const css = getComputedStyle(document.documentElement);
      const v = (name, light, dark) => css.getPropertyValue(name).trim() || (key === "light" ? light : dark);
      const background = v("--panel", "#ffffff", "#1e222d");
      chartColors[key] = {
        background,
        label: background,
        grid: v("--chart-grid", "#eef0f4", "#2a2e39"),
        border: v("--border", "#e0e3eb", "#2a2e39"),
        text: v("--text", "#131722", "#d1d4dc"),
        legend: v("--legend-bg", "rgba(255, 255, 255, 0.88)", "rgba(30, 34, 45, 0.82)"),
      };
    }
    return chartColors[key];
  },
  set(name) {
    const light = name === "light";
    if (light === Theme.light) return;
    document.documentElement.dataset.theme = light ? "light" : "dark";
    try { localStorage.setItem(THEME_KEY, light ? "light" : "dark"); } catch (_) { /* không nhớ được thì thôi */ }
    const box = document.getElementById("theme-input");
    if (box) box.checked = light;
    dispatchEvent(new Event("themechange"));
  },
};

(function initTheme() {
  const box = document.getElementById("theme-input");
  if (!box) return;
  box.checked = Theme.light;
  box.addEventListener("change", () => Theme.set(box.checked ? "light" : "dark"));
  // Đổi ở cửa sổ khác cùng trang web: cửa sổ này đổi theo
  addEventListener("storage", (e) => { if (e.key === THEME_KEY) Theme.set(e.newValue === "light" ? "light" : "dark"); });
})();

/* ---------- Mã đổi sàn (HNX -> HOSE, 28/12/2026) ----------
 * Danh mục theo dõi, tab, hình vẽ lưu trong trình duyệt theo ticker có tên sàn. Server báo mã nào đã sang sàn mới (/api/moved) thì đổi
 * tên trong các khóa stockboard.*, rồi tải lại trang một lần để mọi phần đọc bản mới. Không còn mã HNX nào thì không hỏi server. */
function moveTickers(storage, map) {
  const keys = [];
  for (let i = 0; i < storage.length; i++) if ((storage.key(i) || "").startsWith("stockboard.")) keys.push(storage.key(i));
  const swap = (s) => s.replace(/HNX:[A-Z0-9]+/g, (t) => (Object.hasOwn(map, t) ? map[t] : t));
  let changed = 0;
  for (const key of keys) {
    const value = storage.getItem(key);
    const newKey = swap(key), newValue = swap(value);
    if (newKey === key && newValue === value) continue;
    if (newKey !== key && storage.getItem(newKey) !== null) continue; // mã mới đã có dữ liệu riêng: giữ cả hai
    storage.setItem(newKey, newValue);
    if (newKey !== key) storage.removeItem(key);
    changed++;
  }
  return changed;
}
if (typeof module !== "undefined") module.exports = { moveTickers, vnNum };

(async function followMovedTickers() {
  if (typeof document === "undefined" || !document.getElementById("side-nav")) return; // chỉ các trang của app
  try {
    let old = false;
    for (let i = 0; i < localStorage.length && !old; i++) {
      const k = localStorage.key(i) || "";
      old = k.startsWith("stockboard.") && /HNX:/.test(k + localStorage.getItem(k));
    }
    if (!old) return;
    const { tickers } = await api("moved");
    if (moveTickers(localStorage, tickers)) location.reload();
  } catch (_) { /* không sửa được thì lần mở sau thử lại */ }
})();

/* ---------- Danh mục chức năng bên trái ----------
 * Danh mục (#side-nav) luôn hiện thành cột biểu tượng ở mép trái. Nút tròn trên mép phải cột (#nav-toggle, thẻ ngay sau
 * <nav>) bật lớp .open: cột trượt rộng ra đè lên trang, hiện cả tên mục (style.css: "Danh mục chức năng bên trái"). Bấm lại,
 * bấm ra ngoài, Esc hoặc Tab ra khỏi cột thì thu. Không mở khi rê chuột: người dùng bỏ 28/12/2026 (rê ngang qua mép trái
 * là cột bật ra, không mượt). Trang không có hai phần tử này (trang backtest chép common.js) thì bỏ qua. */
(function initSideNav() {
  const btn = document.getElementById("nav-toggle");
  const nav = document.getElementById("side-nav");
  if (!btn || !nav) return;

  const isOpen = () => nav.classList.contains("open");
  function set(open) {
    nav.classList.toggle("open", open);
    btn.setAttribute("aria-expanded", String(open));
    btn.title = open ? "Thu gọn danh mục" : "Mở rộng danh mục";
  }
  const hide = document.getElementById("nav-hide");
  const inMenu = (el) => nav.contains(el) || btn.contains(el) || hide?.contains(el); // hai nút nằm ngoài <nav>

  // Ẩn hẳn cột (lớp nav-off trên <html>, base.html đặt sẵn lúc mở trang); nút thành tai nhỏ ở mép trái để hiện lại
  const root = document.documentElement;
  function setHidden(off) {
    set(false);
    root.classList.toggle("nav-off", off);
    hide.title = off ? "Hiện danh mục" : "Ẩn danh mục";
    hide.setAttribute("aria-label", hide.title);
  }
  if (hide) {
    setHidden(root.classList.contains("nav-off"));
    hide.addEventListener("click", () => {
      const off = !root.classList.contains("nav-off");
      setHidden(off);
      try { off ? localStorage.setItem("stockboard.nav", "off") : localStorage.removeItem("stockboard.nav"); } catch (_) { /* chỉ không nhớ được */ }
      dispatchEvent(new Event("resize")); // biểu đồ, bảng tính lại bề ngang
    });
  }

  btn.addEventListener("click", () => set(!isOpen()));
  document.addEventListener("pointerdown", (e) => {
    if (isOpen() && !inMenu(e.target)) set(false);
  });
  // Cột mở đè lên trang: phím Tab đi ra khỏi cột thì thu, khỏi che chỗ vừa chọn
  for (const el of [nav, btn]) {
    el.addEventListener("focusout", (e) => {
      if (isOpen() && e.relatedTarget && !inMenu(e.relatedTarget)) set(false);
    });
  }
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !isOpen()) return;
    const inside = nav.contains(document.activeElement);
    set(false);
    if (inside) btn.focus(); // mục đang chọn bị thu mất tên: đưa về nút, phím Tab đi tiếp từ đó
  });
})();

/* ---------- Tìm kiếm mã toàn cục (autocomplete) ---------- */
(function initSearch() {
  const input = document.getElementById("global-search");
  const list = document.getElementById("search-results");
  if (!input || !list) return;

  let seq = 0;
  let listed = null; // từ khóa của danh sách đang có
  let asking = null; // { q, done }: từ khóa đang chờ server trả lời
  const hide = () => { list.hidden = true; };

  function search() {
    const q = input.value.trim();
    // Phím Enter và lần tìm tự động hỏi cùng một từ khóa: chờ chung một câu trả lời. Hỏi hai lần thì lần sau
    // làm lần trước thành "cũ", và cú Enter bị bỏ rơi khi mạng chậm.
    if (asking && asking.q === q) return asking.done;
    const mine = ++seq; // bỏ kết quả của từ khóa trước còn đang trên đường về
    asking = null;
    if (!q) return hide();
    if (q === listed) { list.hidden = false; return; }
    const done = ask(q, mine);
    asking = { q, done };
    return done;
  }

  async function ask(q, mine) {
    try {
      const { items } = await api("search", { q });
      if (mine !== seq) return; // đã có truy vấn mới hơn
      list.innerHTML = items.length
        ? items
            .map(
              (it) => `<li><a href="/symbol/${encodeURIComponent(it.ticker)}">
                <span><span class="sr-sym">${esc(it.symbol)}</span> <span class="muted">${esc(it.exchange)}</span></span>
                <span class="sr-desc">${esc(it.description)}</span></a></li>`
            )
            .join("")
        : `<li class="sr-empty">Không có kết quả</li>`;
      listed = q;
    } catch (e) {
      if (mine !== seq) return;
      list.innerHTML = `<li class="sr-empty">${esc(e.message)}</li>`;
      listed = null; // lỗi: lần sau hỏi lại
    }
    asking = null;
    list.hidden = false;
  }
  const run = debounce(search, 250);

  input.addEventListener("input", run);
  input.addEventListener("focus", () => { if (list.children.length) list.hidden = false; });
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".search")) hide();
  });
  input.addEventListener("keydown", async (e) => {
    if (e.key === "Escape" && !list.hidden) {
      hide();
      e.stopPropagation(); // Esc này chỉ đóng danh sách, chưa thu nhỏ biểu đồ toàn màn hình
    }
    if (e.key === "Enter") {
      // Gõ xong bấm Enter ngay thì danh sách còn là của từ khóa trước: chờ kết quả đúng rồi mới mở.
      const q = input.value.trim();
      if (q !== listed) await search();
      const first = q && q === listed && list.querySelector("a");
      if (first) first.click(); // bấm thay vì đổi địa chỉ: trang biểu đồ bắt cú bấm này để đổi mã tại chỗ
    }
  });
})();
