/* Giá khớp lệnh realtime (DNSE) qua Server-Sent Events: /api/stream?symbols=HOSE:FPT,...
 *
 *   Realtime.watch(tickers)   theo dõi đúng danh sách này (mã sàn khác tự bỏ qua)
 *   Realtime.setBars(res)     nhận thêm nến đang chạy khung res (1|5|15|30|60|D, giây 1S|5S|15S|30S; null = tắt)
 *   Realtime.onQuote(fn)      fn(quote) mỗi khi có giá mới; quote.ticker = ticker đã gửi
 *   Realtime.onBar(fn)        fn(bar) mỗi khi nến đang chạy đổi (bar.time: unix giây UTC đầu nến)
 *   Realtime.onStatus(fn)     fn(state) khi trạng thái luồng đổi: connected | connecting | idle | error | offline
 *   Realtime.get(ticker)      giá realtime gần nhất (hoặc undefined)
 *   Realtime.overlay(row)     trả bản sao `row` (dữ liệu TradingView) đã đè giá realtime
 *   Realtime.colorClass(q)    "ceil" | "floor" | "up" | "down" | "flat" theo trần/sàn/tham chiếu
 */
const Realtime = (() => {
  const cfg = window.REALTIME || { enabled: false, exchanges: [] };
  const exchanges = new Set(cfg.exchanges || []);
  const latest = new Map(); // ticker -> quote
  const listeners = new Set();
  const barListeners = new Set();
  const statusListeners = new Set();
  const badge = document.getElementById("rt-status");
  let es = null;
  let key = "";
  let watched = [];
  let bars = null; // khung nến đang nhận (null = không nhận nến)

  const supports = (ticker) => cfg.enabled && exchanges.has(String(ticker || "").split(":")[0]);

  function setBadge(state, detail) {
    if (state) statusListeners.forEach((fn) => fn(state));
    if (!badge) return;
    badge.hidden = !state;
    if (!state) return;
    const labels = {
      connected: "Realtime",
      connecting: "Đang kết nối…",
      idle: "Đang kết nối…",
      error: "Realtime lỗi",
      offline: "Mất kết nối",
    };
    badge.dataset.state = state;
    badge.textContent = labels[state] || state;
    badge.title = detail || (state === "connected" ? "Giá khớp lệnh realtime từ DNSE" : "");
  }

  function close() {
    if (es) es.close();
    es = null;
  }

  function watch(tickers) {
    watched = [...new Set((tickers || []).filter(supports))].sort();
    connect();
  }

  function setBars(res) {
    bars = res || null;
    connect();
  }

  function connect() {
    const params = new URLSearchParams({ symbols: watched.join(",") });
    if (bars) params.set("bars", bars);
    const next = watched.length ? params.toString() : "";
    if (next === key) return;
    key = next;
    close();
    if (!next) return setBadge(null);

    setBadge("connecting");
    es = new EventSource("/api/stream?" + next);
    es.addEventListener("quote", (e) => {
      const q = JSON.parse(e.data);
      latest.set(q.ticker, q);
      listeners.forEach((fn) => fn(q));
    });
    es.addEventListener("bar", (e) => {
      const b = JSON.parse(e.data);
      barListeners.forEach((fn) => fn(b));
    });
    es.addEventListener("status", (e) => {
      const s = JSON.parse(e.data);
      const note = s.limited ? " (vượt giới hạn số mã của DNSE, một số mã không có realtime)" : "";
      setBadge(s.state, (s.error || "") + note);
    });
    // EventSource tự kết nối lại; nếu server trả lỗi HTTP (503, 400) thì trạng thái CLOSED.
    es.onerror = () => setBadge(es && es.readyState === EventSource.CLOSED ? "error" : "offline");
  }

  function overlay(row) {
    const q = row && latest.get(row.ticker);
    if (!q) return row;
    const out = { ...row };
    for (const k of ["price", "change", "change_pct", "open", "high", "low", "volume", "ref", "ceiling", "floor"]) {
      if (isNum(q[k])) out[k] = q[k];
    }
    return out;
  }

  function colorClass(q) {
    if (isNum(q.price) && isNum(q.ceiling) && q.price >= q.ceiling) return "ceil";
    if (isNum(q.price) && isNum(q.floor) && q.price <= q.floor) return "floor";
    return changeClass(q.change);
  }

  return {
    enabled: !!cfg.enabled,
    supports,
    watch,
    setBars,
    get: (ticker) => latest.get(ticker),
    onQuote: (fn) => listeners.add(fn),
    onBar: (fn) => barListeners.add(fn),
    onStatus: (fn) => statusListeners.add(fn),
    overlay,
    colorClass,
  };
})();

/* Nháy nền ô khi giá đổi (xanh: tăng, đỏ: giảm). */
function flashCell(el, dir) {
  if (!el || !dir) return;
  el.classList.remove("flash-up", "flash-down");
  void el.offsetWidth; // khởi động lại animation
  el.classList.add(dir > 0 ? "flash-up" : "flash-down");
}
