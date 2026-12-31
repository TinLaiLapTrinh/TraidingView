/* Giá khớp lệnh realtime (DNSE) qua Server-Sent Events: /api/stream?symbols=HOSE:FPT,...
 *
 *   Realtime.watch(tickers, owner, delay)  theo dõi danh sách này (mã sàn khác tự bỏ qua). Mỗi nơi gọi (owner: "page" mặc định là đầu
 *                             trang, "watchlist" là danh mục Theo dõi) giữ danh sách riêng, luồng gộp tất cả; gọi lại thì thay
 *                             danh sách của nơi đó. Quá MAX_SYMBOLS mã thì ưu tiên "page", mã có nến, rồi tới nơi khác.
 *                             delay (mili giây, mặc định 0): đang có luồng thì chờ ngừng đổi chừng đó mới mở lại
 *   Realtime.setBars(list)    nhận thêm nến đang chạy của các cặp [ticker, khung] (1|5|15|30|60|D, giây 1S|5S|15S|30S)
 *   Realtime.onQuote(fn)      fn(quote) mỗi khi có giá mới; quote.ticker = ticker đã gửi
 *   Realtime.onBar(fn)        fn(bar) mỗi khi nến đang chạy đổi (bar.time: unix giây UTC đầu nến)
 *   Realtime.onStatus(fn)     fn(state) khi trạng thái luồng đổi: connected | connecting | idle | error | offline
 *   Realtime.get(ticker)      giá realtime gần nhất (hoặc undefined)
 *   Realtime.overlay(row)     trả bản sao `row` (dữ liệu TradingView) đã đè giá realtime
 *   Realtime.colorClass(q)    "ceil" | "floor" | "up" | "down" | "flat" theo trần/sàn/tham chiếu
 */
const Realtime = (() => {
  const cfg = window.REALTIME || { enabled: false, exchanges: [] };
  const MAX_SYMBOLS = 50; // mã mỗi luồng, khớp MAX_QUOTES của api.py (quá thì server trả 400)
  const exchanges = new Set(cfg.exchanges || []);
  const latest = new Map(); // ticker -> quote
  const listeners = new Set();
  const barListeners = new Set();
  const statusListeners = new Set();
  const badge = document.getElementById("rt-status");
  let es = null;
  let key = "";
  const owners = new Map(); // nơi gọi -> danh sách mã
  let bars = []; // các cặp "ticker@khung" đang nhận nến
  let queued = false;
  let timer = 0; // lần mở lại đang chờ (delay của watch)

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

  /* delay: bảng giá bấm sang trang, sắp xếp, gõ lọc liên tục thì mỗi lần là một danh sách mới. Server chỉ biết luồng cũ đã đóng ở
     lần gửi kế tiếp (tới 15 giây), nên mở lại theo từng cú bấm là luồng và đăng ký DNSE (tối đa 100 mã) chồng lên nhau. Trong lúc
     chờ, luồng cũ vẫn mở: bấm quay về danh sách cũ thì khỏi mở lại. Chưa có luồng nào thì mở ngay. */
  function watch(tickers, owner = "page", delay = 0) {
    owners.set(owner, (tickers || []).filter(supports));
    clearTimer();
    if (delay && es) timer = setTimeout(connect, delay);
    else schedule();
  }

  function clearTimer() {
    if (timer) clearTimeout(timer);
    timer = 0;
  }

  function setBars(list) {
    bars = [...new Set(list.filter(([ticker]) => supports(ticker)).map((pair) => pair.join("@")))].sort();
    schedule();
  }

  /* Đổi mã hay mở màn hình chia ô gọi watch và setBars nhiều lần liền nhau: gom lại, chỉ mở luồng một lần. */
  function schedule() {
    if (queued) return;
    queued = true;
    queueMicrotask(() => {
      queued = false;
      connect();
    });
  }

  function connect() {
    clearTimer(); // nơi khác vừa mở lại với danh sách mới nhất: lần đang chờ không còn cần
    // Mã có nến cũng là mã có giá: bấm qua lại giữa các ô thì danh sách không đổi, luồng không phải mở lại.
    const others = [...owners].filter(([o]) => o !== "page").flatMap(([, list]) => list);
    const wanted = [...(owners.get("page") || []), ...bars.map((pair) => pair.split("@")[0]), ...others];
    const symbols = [...new Set(wanted)].slice(0, MAX_SYMBOLS).sort();
    const params = new URLSearchParams({ symbols: symbols.join(",") });
    if (bars.length) params.set("bars", bars.join(","));
    const next = symbols.length ? params.toString() : "";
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

  /* Trước lệnh khớp đầu tiên của phiên mới, DNSE đã có tham chiếu, trần, sàn của ngày mới mà giá, khối lượng còn của phiên trước
     (dnse.build_quote khi đó trả change = null). Ghép hai thứ đó là lệch phiên (đo FPT 2 giờ sáng 25/12/2026: tham chiếu 45.500 của
     ngày 25 đứng cạnh giá −1.850 của ngày 24): khi đó giữ nguyên phiên trước, không lấy tham chiếu, trần, sàn của ngày mới. */
  const SESSION_KEYS = ["price", "change", "change_pct", "open", "high", "low", "volume", "value"];
  const REF_KEYS = ["ref", "ceiling", "floor"];
  const newDayRef = (q) => q.change == null && isNum(q.price) && isNum(q.ref);

  function overlay(row) {
    const q = row && latest.get(row.ticker);
    if (!q) return row;
    const out = { ...row };
    for (const k of newDayRef(q) ? SESSION_KEYS : [...SESSION_KEYS, ...REF_KEYS]) {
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
