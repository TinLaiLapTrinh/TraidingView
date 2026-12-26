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
const Theme = {
  get light() { return document.documentElement.dataset.theme === "light"; },
  /* Màu của biểu đồ Lightweight Charts, khớp biến CSS --panel, --border, --text của từng giao diện. */
  get chart() {
    return Theme.light
      ? { background: "#ffffff", grid: "#eef0f4", border: "#e0e3eb", text: "#131722", label: "#ffffff" }
      : { background: "#1e222d", grid: "#2a2e39", border: "#2a2e39", text: "#d1d4dc", label: "#1e222d" };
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
 * Nút ba gạch (#nav-toggle) đầu thanh trên cùng. Rê chuột vào nút thì danh mục (#side-nav) trượt ra, chuột rời cả nút lẫn
 * danh mục thì thu vào. Bấm nút thì giữ mở (màn cảm ứng, bàn phím không rê chuột được); đang giữ mở thì bấm lại, bấm ra
 * ngoài hoặc Esc mới thu. Trang không có hai phần tử này (trang backtest chép common.js) thì bỏ qua. */
const NAV_CLOSE_MS = 300; // chờ trước khi thu: chuột đi từ nút xuống danh mục phải băng qua mép dưới thanh trên cùng

(function initSideNav() {
  const btn = document.getElementById("nav-toggle");
  const nav = document.getElementById("side-nav");
  if (!btn || !nav) return;

  let timer = 0;
  let pinned = false; // mở bằng cú bấm: chuột rời đi cũng không thu
  const isOpen = () => nav.classList.contains("open");

  function set(open, pin = false) {
    clearTimeout(timer);
    pinned = open && pin;
    nav.classList.toggle("open", open);
    btn.setAttribute("aria-expanded", String(open));
  }

  for (const el of [btn, nav]) {
    el.addEventListener("pointerenter", (e) => {
      if (e.pointerType !== "mouse") return;
      clearTimeout(timer);
      if (!isOpen()) set(true);
    });
    el.addEventListener("pointerleave", (e) => {
      if (e.pointerType !== "mouse" || pinned) return;
      clearTimeout(timer);
      timer = setTimeout(() => set(false), NAV_CLOSE_MS);
    });
  }
  // Đang mở do rê chuột thì cú bấm giữ nó lại; đang giữ mở thì bấm lại là thu.
  btn.addEventListener("click", () => set(!(isOpen() && pinned), true));
  document.addEventListener("pointerdown", (e) => {
    if (isOpen() && !nav.contains(e.target) && !btn.contains(e.target)) set(false);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && isOpen()) set(false);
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
