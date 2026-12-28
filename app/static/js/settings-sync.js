/* Cài đặt riêng từng tài khoản (người dùng chốt 28/12/2026: tab biểu đồ nến, hình vẽ, chỉ báo... mỗi người một bản).
 *
 * Chỉ nạp khi bật đăng nhập (base.html), ngay đầu <head>, trước mọi script đọc localStorage. Các trang vẫn đọc, ghi localStorage như
 * cũ; file này:
 * - đọc #sb-boot (routes/guard.py: boot_data): tài khoản, quyền, version cài đặt trên server, và bản cài đặt đầy đủ khi trình duyệt
 *   chưa có bản mới nhất (cookie sb_sync khác "<id>.<version>");
 * - có bản đầy đủ thì chép vào localStorage trước khi trang chạy:
 *     cùng tài khoản (máy khác vừa sửa): thay các khóa stockboard.* bằng bản của server;
 *     trình duyệt chưa gắn tài khoản nào (dữ liệu từ trước khi có đăng nhập): giữ khóa server chưa có và gửi lên, khóa trùng lấy
 *       bản server; server còn trống thì gửi hết lên, để hình vẽ, tab đã có không mất;
 *     tài khoản khác: xóa khóa stockboard.* của người trước rồi chép bản của người này;
 * - bắt localStorage.setItem/removeItem với khóa stockboard.* rồi gửi lên PUT /api/me/settings (gom 0,8 giây; trang sắp đóng thì gửi
 *   ngay bằng keepalive);
 * - fetch nhận 401 của server đăng nhập (header WWW-Authenticate: Bearer) thì chuyển tới trang Đăng nhập, quay lại trang này sau đó;
 * - nút Đăng xuất (#nav-logout): gửi nốt thay đổi, đăng xuất, xóa cài đặt khỏi trình duyệt (máy dùng chung không lộ dữ liệu).
 * Không chép: stockboard.assistant.pending (câu trả lời đang chờ của riêng tab đó), sessionStorage.
 */
(function () {
  "use strict";

  const PREFIX = "stockboard.";
  const SKIP = new Set(["stockboard.assistant.pending"]); // cùng danh sách SKIP trong services/user_settings.py
  const MARK = "sb.sync"; // { uid, version } của bản đang có trong trình duyệt; không bắt đầu bằng PREFIX nên không bị chép lên
  const COOKIE = "sb_sync";
  const DELAY = 800; // ms gom các lần ghi liền nhau (kéo hình vẽ ghi localStorage liên tục)
  const RETRY = 5000;
  const KEEPALIVE_MAX = 60000; // byte: fetch keepalive chỉ gửi được ~64 KB, lớn hơn thì gửi thường

  let boot = null;
  try { boot = JSON.parse(document.getElementById("sb-boot").textContent); } catch (_) { return; }
  if (!boot || !boot.user) return;
  window.STOCKBOARD_USER = { ...boot.user, perms: boot.perms || [] };

  const uid = boot.user.id;
  const ls = window.localStorage;
  const proto = Storage.prototype;
  const rawSet = proto.setItem;
  const rawRemove = proto.removeItem;
  const synced = (k) => typeof k === "string" && k.startsWith(PREFIX) && !SKIP.has(k);
  let version = boot.sync ? boot.sync.version : 0;
  let pending = new Map(); // khóa -> chuỗi | null (đã xóa)
  let timer = null;
  let leaving = false;

  function localKeys() {
    const out = [];
    for (let i = 0; i < ls.length; i++) {
      const k = ls.key(i);
      if (synced(k)) out.push(k);
    }
    return out;
  }

  function readMark() {
    try { return JSON.parse(ls.getItem(MARK)); } catch (_) { return null; }
  }

  function writeMark(v) {
    try { rawSet.call(ls, MARK, JSON.stringify({ uid, version: v })); } catch (_) { /* đầy bộ nhớ: lần sau nạp lại bản đầy đủ */ }
    document.cookie = `${COOKIE}=${uid}.${v}; path=/; max-age=31536000; samesite=lax`;
  }

  function put(k, v) {
    try { rawSet.call(ls, k, v); } catch (_) { /* localStorage đầy: khóa này dùng bản cũ, server vẫn giữ bản đúng */ }
  }

  /* ---------- Bản đầy đủ từ server ---------- */
  const snap = boot.sync && boot.sync.snapshot;
  if (snap) {
    const items = snap.items || {};
    const mark = readMark();
    const locals = localKeys();
    if (mark && mark.uid === uid) {
      for (const k of locals) if (!Object.hasOwn(items, k)) rawRemove.call(ls, k);
    } else if (mark) {
      for (const k of locals) rawRemove.call(ls, k); // dữ liệu của tài khoản trước trên trình duyệt này
    } else {
      for (const k of locals) if (!Object.hasOwn(items, k)) pending.set(k, ls.getItem(k)); // dữ liệu từ trước khi có đăng nhập
    }
    for (const [k, v] of Object.entries(items)) if (synced(k) && typeof v === "string") put(k, v);
    version = snap.version;
    // Còn khóa phải gửi lên thì chỉ đánh dấu khi gửi xong (flush): gửi hỏng, lần mở trang sau làm lại từ đầu, không mất khóa nào
    if (!pending.size) writeMark(version);
  }

  /* ---------- Gửi thay đổi lên server ---------- */
  function schedule(delay = DELAY) {
    clearTimeout(timer);
    timer = setTimeout(() => flush(false), delay);
  }

  function requeue(batch) {
    for (const [k, v] of batch) if (!pending.has(k)) pending.set(k, v);
  }

  async function flush(keepalive) {
    clearTimeout(timer);
    timer = null;
    if (!pending.size) return true;
    const batch = pending;
    pending = new Map();
    const set = {};
    const remove = [];
    for (const [k, v] of batch) {
      if (v === null) remove.push(k);
      else set[k] = v;
    }
    const body = JSON.stringify({ set, remove, base: version });
    try {
      const res = await fetch("/api/me/settings", {
        method: "PUT", headers: { "Content-Type": "application/json" }, body, credentials: "same-origin",
        keepalive: keepalive && body.length < KEEPALIVE_MAX,
      });
      const data = await res.json().catch(() => ({}));
      if (res.status === 400 || res.status === 413) {
        console.warn("Không lưu được cài đặt lên server:", data.error || res.status); // khóa quá lớn: chỉ còn ở trình duyệt này
        return false;
      }
      if (!res.ok) {
        requeue(batch);
        if (!leaving && res.status !== 401) schedule(RETRY);
        return false;
      }
      version = data.version;
      // Máy khác vừa ghi xen giữa: đánh dấu bản này cũ để lần mở trang sau nạp bản đầy đủ (đã gồm cả thay đổi vừa gửi)
      writeMark(data.stale ? -1 : version);
      return true;
    } catch (_) {
      requeue(batch);
      if (!leaving) schedule(RETRY);
      return false;
    }
  }

  proto.setItem = function (k, v) {
    rawSet.call(this, k, v);
    if (this === ls && synced(k)) {
      pending.set(k, String(v));
      schedule();
    }
  };
  proto.removeItem = function (k) {
    rawRemove.call(this, k);
    if (this === ls && synced(k)) {
      pending.set(k, null);
      schedule();
    }
  };

  // Tab khác của cùng trình duyệt vừa gửi: dùng version mới, khỏi tưởng máy khác ghi xen
  window.addEventListener("storage", (e) => {
    if (e.key !== MARK) return;
    const mark = readMark();
    if (mark && mark.uid === uid && mark.version >= 0) version = mark.version;
  });
  window.addEventListener("pagehide", () => { leaving = true; flush(true); });
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") flush(true); });
  if (pending.size) schedule(0);

  /* ---------- Hết phiên đăng nhập ---------- */
  let redirecting = false;
  function toLogin() {
    if (redirecting) return;
    redirecting = true;
    location.href = `/dang-nhap?next=${encodeURIComponent(location.pathname + location.search)}`;
  }
  const rawFetch = window.fetch;
  window.fetch = async function (...args) {
    const res = await rawFetch.apply(this, args);
    if (res.status === 401 && /^Bearer/i.test(res.headers.get("WWW-Authenticate") || "")) toLogin();
    return res;
  };

  /* ---------- Đăng xuất ---------- */
  async function logout(button) {
    button.disabled = true;
    await flush(false);
    try {
      await rawFetch("/api/auth/logout", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}", credentials: "same-origin" });
    } catch (_) { /* mất mạng: vẫn xóa phía trình duyệt, cookie hết hạn sau */ }
    for (const k of localKeys()) rawRemove.call(ls, k);
    rawRemove.call(ls, MARK);
    document.cookie = `${COOKIE}=; path=/; max-age=0; samesite=lax`;
    location.replace("/dang-nhap");
  }
  document.addEventListener("click", (e) => {
    const button = e.target.closest && e.target.closest("#nav-logout");
    if (button) logout(button);
  });

  window.SettingsSync = { flush: () => flush(false), version: () => version };
})();
