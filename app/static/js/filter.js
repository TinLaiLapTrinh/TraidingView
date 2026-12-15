// Trang Bộ lọc: gọi /api/filter (tính server-side trên kho nến) và hiển thị danh sách mã khớp.
(function () {
  "use strict";

  const chips = Array.from(document.querySelectorAll("#sma-chips .chip"));
  const dirSel = document.getElementById("direction");
  const runBtn = document.getElementById("run-filter");
  const statusEl = document.getElementById("f-status");
  const errEl = document.getElementById("f-error");
  const rowsEl = document.getElementById("f-rows");

  let period = 5;

  const nf = new Intl.NumberFormat("vi-VN");

  function fmt(x) {
    return x == null ? "—" : nf.format(Math.round(x));
  }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])
    );
  }

  function setActive(btn) {
    chips.forEach((c) => c.classList.toggle("active", c === btn));
    period = parseInt(btn.dataset.period, 10);
  }

  async function run() {
    errEl.hidden = true;
    rowsEl.innerHTML = "";
    statusEl.textContent = "Đang lọc…";
    runBtn.disabled = true;
    try {
      const dir = dirSel.value;
      const url = `/api/filter?type=price_cross_sma&period=${period}&direction=${dir}`;
      const res = await fetch(url);
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Lỗi khi lọc");

      const dirText = dir === "up" ? "lên" : "xuống";
      statusEl.textContent = `${data.count} mã · Giá cắt ${dirText} đường SMA(${data.period})`;

      const frag = document.createDocumentFragment();
      for (const it of data.items) {
        const tr = document.createElement("tr");
        tr.innerHTML =
          `<td><a class="sym-link" href="/symbol/${encodeURIComponent(it.ticker)}">${esc(it.symbol)}</a></td>` +
          `<td class="muted ellipsis">${esc(it.name)}</td>` +
          `<td>${esc(it.sector || "—")}</td>` +
          `<td>${esc(it.exchange || "—")}</td>` +
          `<td class="num">${fmt(it.close)}</td>` +
          `<td class="num">${fmt(it.sma)}</td>` +
          `<td class="num">${fmt(it.volume)}</td>`;
        frag.appendChild(tr);
      }
      rowsEl.appendChild(frag);
      if (data.count === 0) statusEl.textContent = "Không có mã nào khớp điều kiện.";
    } catch (e) {
      errEl.textContent = e.message || "Lỗi khi lọc";
      errEl.hidden = false;
      statusEl.textContent = "";
    } finally {
      runBtn.disabled = false;
    }
  }

  chips.forEach((btn) =>
    btn.addEventListener("click", () => {
      setActive(btn);
      run();
    })
  );
  dirSel.addEventListener("change", run);
  runBtn.addEventListener("click", run);

  run(); // chạy mặc định: giá cắt lên SMA(5)
})();
