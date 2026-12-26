/* Phần thuần của thông báo trang Tín hiệu (không DOM, chạy được trong Node để test: tests/js/signals.test.js).
 *
 *   SignalCore.diff(seen, entries)  so danh sách mới (/api/signals: entries) với bản đã thấy -> { events, seen }
 *       seen: { id mục: "active@<signaled_at>" | "half@<half_at>" | "target@<removed_at>" | "removed@<removed_at>" } lưu ở
 *       localStorage (signal-watch.js). Lần đầu (seen null) chỉ ghi nhận, không báo, để mở trang không dội một loạt thông báo cũ.
 *       events: [{ kind: "added" | "half" | "closed", entry }] theo thứ tự danh sách. added: điểm mua hoặc gia tăng (entry.kind);
 *       half: mục đang theo dõi vừa bán 1/2 ở mục tiêu (entry.half_at); closed: mục đang theo dõi vừa đóng hẳn (entry.status).
 *   SignalCore.message(event)     -> { title, body, tone } chữ cho ô thông báo (cùng cách viết với os_messages của services/signals.py)
 *   SignalCore.changeOf(entry, price) % so với giá vào (dương lời, âm lỗ), null nếu thiếu số; đã bán 1/2 (entry.half_price) thì
 *       tính trên giá bình quân hai nửa, như _change của services/signals.py
 */
(function (root) {
  "use strict";

  // Mục cũ chưa bán 1/2 giữ khóa "active@..." như trước: không phải đổi tên khóa localStorage
  const keyOf = (e) => (e.status !== "active" ? `${e.status}@${e.removed_at}` : e.half_at ? `half@${e.half_at}` : `active@${e.signaled_at}`);
  const isOpenKey = (k) => typeof k === "string" && (k.startsWith("active@") || k.startsWith("half@"));

  function diff(seen, entries) {
    const next = {};
    const events = [];
    for (const e of entries || []) {
      if (!e || e.id === undefined || e.id === null || typeof e.ticker !== "string") continue;
      const key = keyOf(e);
      next[e.id] = key;
      if (!seen || seen[e.id] === key) continue;
      const prev = seen[e.id];
      if (e.status === "active") {
        if (!prev) events.push({ kind: "added", entry: e });
        else if (e.half_at && prev.startsWith("active@")) events.push({ kind: "half", entry: e });
      } else if (isOpenKey(prev)) events.push({ kind: "closed", entry: e });
    }
    return { events, seen: next };
  }

  const vn = (v, digits = 0) =>
    typeof v === "number" && Number.isFinite(v) ? v.toLocaleString("vi-VN", { maximumFractionDigits: digits }) : "—";

  function changeOf(entry, price) {
    const p = typeof price === "number" ? price : entry.last_price;
    if (typeof p !== "number" || !entry.price) return null;
    const avg = typeof entry.half_price === "number" && entry.half_price ? (entry.half_price + p) / 2 : p;
    return (avg / entry.price - 1) * 100;
  }

  function message(event) {
    const e = event.entry;
    const sym = e.symbol || String(e.ticker).split(":").pop();
    if (event.kind === "added") {
      const lv = [e.stop ? `Cắt lỗ ${vn(e.stop)}` : null, e.target ? `Mục tiêu ${vn(e.target)}` : null].filter(Boolean).join(" · ");
      const head = e.kind === "add" ? "Gia tăng" : "Điểm mua";
      return { title: `${head}: ${sym} giá ${vn(e.price)}`, body: [lv, e.note].filter(Boolean).join(" — "), tone: "up" };
    }
    const pctText = (ch) => (ch === null ? "" : ` (${ch > 0 ? "+" : ""}${vn(ch, 2)}%)`);
    if (event.kind === "half") {
      const ch = e.price && e.half_price ? (e.half_price / e.price - 1) * 100 : null;
      return { title: `Bán 1/2 ${sym}${pctText(ch)}`, body: e.note || "", tone: "up" };
    }
    const ch = changeOf(e);
    const result = pctText(ch);
    const head = e.status === "target" ? "Chốt lời hoàn toàn" : "Chấm dứt"; // như CLOSE_LABEL của services/signals.py
    return { title: `${head} ${sym}${result}`, body: e.note || "", tone: ch !== null && ch > 0 ? "up" : "down" };
  }

  const api = { diff, message, changeOf, keyOf };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.SignalCore = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
