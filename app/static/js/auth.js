/* Trang Đăng nhập, Đăng ký (templates/login.html): gửi form bằng JSON tới /api/auth/login hoặc /api/auth/register (routes/auth.py).
 * Đăng nhập xong server ghi cookie HttpOnly rồi trang chuyển tới `next` (trang người dùng định mở trước khi bị đưa về đây).
 * Đăng ký xong tài khoản chờ quản trị viên duyệt: chỉ báo, không đăng nhập. */
(function () {
  "use strict";

  const card = document.querySelector(".auth-card");
  const form = document.getElementById("auth-form");
  const msg = document.getElementById("auth-msg");
  if (!card || !form) return;
  const register = card.dataset.mode === "register";

  function show(text, tone) {
    msg.textContent = text || "";
    msg.className = `auth-msg ${tone || ""}`;
    msg.hidden = !text;
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    if (!data.email || !data.password) return show("Điền email và mật khẩu", "error");
    if (register) {
      if (data.password.length < 8) return show("Mật khẩu cần ít nhất 8 ký tự", "error");
      if (data.password !== data.password2) return show("Hai lần gõ mật khẩu không khớp", "error");
      delete data.password2;
    }
    const button = form.querySelector("button[type=submit]");
    button.disabled = true;
    card.classList.add("busy");
    try {
      const res = await fetch(`/api/auth/${register ? "register" : "login"}`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data), credentials: "same-origin",
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        show(body.error || `Lỗi ${res.status}`, body.code === "pending" ? "ok" : "error");
        return;
      }
      if (register) {
        form.reset();
        form.hidden = true;
        show(body.message || "Đã đăng ký, chờ quản trị viên duyệt", "ok");
        return;
      }
      location.replace(body.next || "/");
    } catch (_) {
      show("Không kết nối được server", "error");
    } finally {
      button.disabled = false;
      card.classList.remove("busy");
    }
  });
})();
