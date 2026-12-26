/* Theo dõi trang Tín hiệu từ mọi trang: hỏi /api/signals mỗi POLL_MS, so với bản đã thấy (SignalCore.diff) và hiện ô thông
 * báo nhỏ ở góc phải dưới khi có điểm mua, gia tăng, bán 1/2, mục chốt lời hoàn toàn hoặc chấm dứt. Server luôn tự quét 15 phút
 * một lần trong phiên và xem giá realtime mỗi phút (services/signals.py); trang chỉ hỏi kết quả, không tự lọc. Thông báo Windows
 * do server tự hiện (services/os_notify.py), không qua trình duyệt, nên không cần mở tab và không báo trùng.
 *
 *   SignalWatch.refresh()        hỏi ngay (trang Tín hiệu gọi lúc mở)
 *   SignalWatch.toast(msg)       hiện một ô thông báo { title, body, tone: up | down, href }
 *   sự kiện "signalsupdate" trên window, detail = dữ liệu /api/signals, mỗi lần hỏi xong
 *
 * localStorage: SEEN_KEY danh sách đã thấy (chung mọi tab, để hai tab không báo trùng).
 */
const SignalWatch = (() => {
  const POLL_MS = 60_000; // server xem giá realtime mỗi phút, quét 15 phút một lần; hỏi mỗi phút để báo trễ tối đa một phút
  const RETRY_MS = 10 * 60_000; // chưa có bảng (503) hoặc lỗi: hỏi lại sau 10 phút
  const TOAST_MS = 12_000;
  const MAX_TOASTS = 4;
  const SEEN_KEY = "stockboard.signals.seen.v2"; // v2 (26/12/2026): khóa theo id mục, không theo mã; đổi tên để lần đầu không báo lại mục cũ

  const badge = document.getElementById("signal-badge");
  let timer = 0;
  let stack = null;

  const read = (key) => {
    try { return JSON.parse(localStorage.getItem(key) || "null"); } catch (_) { return null; }
  };
  const write = (key, value) => {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (_) { /* hết chỗ hoặc bị chặn: bỏ qua */ }
  };

  function toast({ title, body, tone, href }) {
    if (!stack) {
      stack = document.createElement("div");
      stack.className = "toast-stack";
      stack.setAttribute("role", "status");
      stack.setAttribute("aria-live", "polite");
      document.body.appendChild(stack);
    }
    while (stack.children.length >= MAX_TOASTS) stack.firstElementChild.remove();
    const el = document.createElement("div");
    el.className = `toast ${tone === "down" ? "down" : "up"}`;
    el.innerHTML =
      `<span class="toast-mark" aria-hidden="true">${tone === "down" ? "▼" : "▲"}</span>` +
      `<div class="toast-text"><div class="toast-title">${esc(title)}</div>${body ? `<div class="toast-body">${esc(body)}</div>` : ""}</div>` +
      `<button type="button" class="toast-close" aria-label="Đóng">✕</button>`;
    el.querySelector(".toast-close").addEventListener("click", (e) => { e.stopPropagation(); el.remove(); });
    if (href) el.addEventListener("click", () => { location.href = href; });
    stack.appendChild(el);
    setTimeout(() => el.remove(), TOAST_MS);
  }

  function setBadge(entries) {
    if (!badge) return;
    const n = entries.filter((e) => e.status === "active").length;
    badge.textContent = String(n);
    badge.hidden = n === 0;
    badge.title = `${n} mã đang theo dõi`;
  }

  async function refresh() {
    clearTimeout(timer);
    let wait = POLL_MS;
    try {
      const data = await api("signals");
      const entries = data.entries || [];
      setBadge(entries);
      const { events, seen } = SignalCore.diff(read(SEEN_KEY), entries); // đọc lại ngay trước khi so: tab khác có thể vừa báo
      write(SEEN_KEY, seen);
      for (const ev of events) toast({ ...SignalCore.message(ev), href: `/symbol/${encodeURIComponent(ev.entry.ticker)}` });
      window.dispatchEvent(new CustomEvent("signalsupdate", { detail: data }));
    } catch (err) {
      wait = RETRY_MS;
      window.dispatchEvent(new CustomEvent("signalsupdate", { detail: { error: err.message, status: err.status } }));
    }
    timer = setTimeout(refresh, wait);
  }

  setTimeout(refresh, 1500); // để trang vẽ trước
  return { refresh, toast };
})();
