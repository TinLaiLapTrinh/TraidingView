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
