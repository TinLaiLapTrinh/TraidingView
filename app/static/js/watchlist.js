/* Danh mục theo dõi: các mã được đánh dấu sao, lưu trong trình duyệt (localStorage), có nhiều danh mục.
 * Người dùng chọn lưu trên trình duyệt ngày 24/12/2026: không cần đăng nhập, mỗi máy một bộ riêng.
 *
 *   Watchlist.lists              [{id, name, tickers}] (bản sao), theo thứ tự tạo
 *   Watchlist.active             danh mục đang chọn; nút sao thêm, bỏ mã ở danh mục này
 *   Watchlist.has(ticker)        mã có trong danh mục đang chọn không
 *   Watchlist.toggle(ticker)     thêm hoặc bỏ mã ở danh mục đang chọn; trả true nếu vừa thêm
 *   Watchlist.add(ticker) / remove(ticker)
 *   Watchlist.move(ticker, index) đổi chỗ mã trong danh mục đang chọn (kéo 6 chấm ở bảng Theo dõi); trả true nếu có đổi
 *   Watchlist.select(id) / create(name) / rename(id, name) / drop(id)
 *   Watchlist.star(ticker)       HTML một nút sao; Watchlist.bind(root) nối mọi nút sao trong root (bấm, tô lại khi đổi)
 *   Sự kiện "watchlistchange" trên window mỗi khi đổi, kể cả khi đổi ở cửa sổ khác của trang web.
 * Ticker dạng SÀN:MÃ (HOSE:FPT), viết hoa.
 */
const Watchlist = (() => {
  const KEY = "stockboard.watchlists";
  const CHANGE = "watchlistchange";
  const DEFAULT_NAME = "Theo dõi";
  const MAX_LISTS = 20;
  const MAX_TICKERS = 300; // mỗi danh mục
  const MAX_NAME = 40; // ký tự
  const TICKER = /^[A-Z0-9_.!\-]+:[A-Z0-9_.!\-]+$/;

  const fresh = () => ({ active: "l1", lists: [{ id: "l1", name: DEFAULT_NAME, tickers: [] }] });

  function clean(raw) {
    if (!raw || !Array.isArray(raw.lists)) return fresh();
    const seen = new Set();
    const lists = raw.lists
      .filter((l) => l && typeof l.id === "string" && !seen.has(l.id) && seen.add(l.id))
      .slice(0, MAX_LISTS)
      .map((l) => ({
        id: l.id,
        name: String(l.name || DEFAULT_NAME).slice(0, MAX_NAME),
        tickers: [...new Set((Array.isArray(l.tickers) ? l.tickers : []).map((t) => String(t).toUpperCase()).filter((t) => TICKER.test(t)))].slice(0, MAX_TICKERS),
      }));
    if (!lists.length) return fresh();
    return { active: lists.some((l) => l.id === raw.active) ? raw.active : lists[0].id, lists };
  }

  function read() {
    try { return clean(JSON.parse(localStorage.getItem(KEY))); } catch (_) { return fresh(); }
  }

  let state = read();

  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (_) { /* hết chỗ hoặc bị chặn: vẫn dùng được tới khi đóng trang */ }
    dispatchEvent(new Event(CHANGE));
  }

  const current = () => state.lists.find((l) => l.id === state.active);
  const norm = (ticker) => String(ticker || "").trim().toUpperCase();
  const copy = (l) => ({ id: l.id, name: l.name, tickers: [...l.tickers] });

  function add(ticker) {
    const t = norm(ticker);
    const list = current();
    if (!TICKER.test(t) || list.tickers.includes(t)) return false;
    if (list.tickers.length >= MAX_TICKERS) throw new Error(`Mỗi danh mục tối đa ${MAX_TICKERS} mã.`);
    list.tickers.push(t);
    save();
    return true;
  }

  function remove(ticker) {
    const t = norm(ticker);
    const list = current();
    const i = list.tickers.indexOf(t);
    if (i < 0) return false;
    list.tickers.splice(i, 1);
    save();
    return true;
  }

  function move(ticker, index) {
    const t = norm(ticker);
    const list = current();
    const from = list.tickers.indexOf(t);
    const to = Math.max(0, Math.min(list.tickers.length - 1, Math.trunc(Number(index)) || 0));
    if (from < 0 || from === to) return false;
    list.tickers.splice(from, 1);
    list.tickers.splice(to, 0, t);
    save();
    return true;
  }

  function cleanName(name) {
    const n = String(name || "").trim().slice(0, MAX_NAME);
    if (!n) throw new Error("Tên danh mục không được để trống.");
    return n;
  }

  function create(name) {
    if (state.lists.length >= MAX_LISTS) throw new Error(`Tối đa ${MAX_LISTS} danh mục.`);
    const n = cleanName(name);
    let k = state.lists.length + 1;
    while (state.lists.some((l) => l.id === `l${k}`)) k++;
    state.lists.push({ id: `l${k}`, name: n, tickers: [] });
    state.active = `l${k}`;
    save();
    return `l${k}`;
  }

  function rename(id, name) {
    const list = state.lists.find((l) => l.id === id);
    if (!list) return;
    list.name = cleanName(name);
    save();
  }

  /* Xóa một danh mục; còn đúng một danh mục thì chỉ làm trống nó. */
  function drop(id) {
    if (state.lists.length === 1) {
      state.lists[0].tickers = [];
    } else {
      state.lists = state.lists.filter((l) => l.id !== id);
      if (state.active === id) state.active = state.lists[0].id;
    }
    save();
  }

  function select(id) {
    if (id === state.active || !state.lists.some((l) => l.id === id)) return;
    state.active = id;
    save();
  }

  const STAR = `<svg viewBox="0 0 24 24" width="15" height="15" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z"/></svg>`;

  function starTitle(on) {
    const name = current().name;
    return on ? `Bỏ khỏi danh mục "${name}"` : `Đánh dấu sao: thêm vào danh mục "${name}"`;
  }

  function star(ticker) {
    const t = norm(ticker);
    const on = current().tickers.includes(t);
    return `<button type="button" class="star" data-star="${esc(t)}" aria-pressed="${on}" title="${esc(starTitle(on))}" aria-label="${esc(starTitle(on))}">${STAR}</button>`;
  }

  /* Tô lại mọi nút sao trong root theo danh mục đang chọn. */
  function paint(root) {
    const list = current();
    for (const b of root.querySelectorAll("[data-star]")) {
      const on = list.tickers.includes(b.dataset.star);
      b.setAttribute("aria-pressed", String(on));
      b.title = starTitle(on);
      b.setAttribute("aria-label", b.title);
    }
  }

  function bind(root) {
    root.addEventListener("click", (e) => {
      const b = e.target.closest("[data-star]");
      if (!b || !root.contains(b)) return;
      e.preventDefault();
      e.stopPropagation(); // dòng bảng giá cũng bắt cú bấm để mở biểu đồ
      try { toggle(b.dataset.star); } catch (err) { alert(err.message); }
    });
    addEventListener(CHANGE, () => paint(root));
    paint(root);
  }

  function toggle(ticker) {
    return current().tickers.includes(norm(ticker)) ? (remove(ticker), false) : add(ticker);
  }

  // Đổi ở cửa sổ khác cùng trang web: đọc lại rồi báo cho cửa sổ này.
  addEventListener("storage", (e) => {
    if (e.key !== KEY) return;
    state = read();
    dispatchEvent(new Event(CHANGE));
  });

  return {
    CHANGE,
    get lists() { return state.lists.map(copy); },
    get active() { return copy(current()); },
    has: (ticker) => current().tickers.includes(norm(ticker)),
    toggle, add, remove, move, select, create, rename, drop, star, bind, paint,
  };
})();

if (typeof module !== "undefined") module.exports = Watchlist; // test chạy bằng Node
