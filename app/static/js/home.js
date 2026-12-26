/* Trang chủ Tổng quan thị trường. Mỗi khối gọi một API riêng (/api/home/..., services/home.py) và tự làm mới: khối nào lỗi thì chỉ khối
 * đó báo lỗi, số cũ vẫn giữ. Server giữ kết quả dùng chung nên mở nhiều tab không gọi nguồn nhiều hơn. Tab ẩn thì dừng. */

/* Chia ô bản đồ (squarified treemap): items [{size}] giảm dần -> [{x, y, w, h}] phủ kín khung, ô càng gần vuông càng tốt. */
function squarify(items, x, y, w, h) {
  const total = items.reduce((a, it) => a + it.size, 0);
  const out = [];
  if (!total || w <= 0 || h <= 0) return out;
  const k = (w * h) / total;
  const area = items.map((it) => it.size * k);
  const worst = (row, sum, side) => Math.max((side * side * row[0]) / (sum * sum), (sum * sum) / (side * side * row[row.length - 1]));
  let i = 0;
  while (i < area.length) {
    const side = Math.min(w, h);
    const row = [area[i]];
    let sum = area[i++];
    while (i < area.length && worst([...row, area[i]], sum + area[i], side) <= worst(row, sum, side)) { row.push(area[i]); sum += area[i++]; }
    const thick = sum / side;
    let at = 0;
    for (const a of row) {
      const len = a / thick;
      out.push(w >= h ? { x, y: y + at, w: thick, h: len } : { x: x + at, y, w: len, h: thick });
      at += len;
    }
    if (w >= h) { x += thick; w -= thick; } else { y += thick; h -= thick; }
  }
  return out;
}
if (typeof module !== "undefined") module.exports = { squarify };

if (typeof document !== "undefined") (function () {
  "use strict";

  const VN_TZ = "Asia/Ho_Chi_Minh";
  const $ = (id) => document.getElementById(id);
  const n = (v, d = 0) => (isNum(v) ? v.toLocaleString("vi-VN", { minimumFractionDigits: d, maximumFractionDigits: d }).replace("-", "−") : "—");
  const pct = (v) => fmt.pct(v).replace("-", "−");
  const s = (v, d = 0) => (isNum(v) ? (v > 0 ? "+" : "") + n(v, d) : "—");
  const bn = (v) => (isNum(v) ? n(v / 1e9, Math.abs(v) < 1e10 ? 1 : 0) + " tỷ" : "—");
  const sbn = (v) => (isNum(v) ? (v > 0 ? "+" : "") + bn(v) : "—");
  const cls = changeClass;
  const url = (t) => "/symbol/" + encodeURIComponent(t);
  const link = (it, c = "") => `<a class="${c}" href="${url(it.ticker)}" target="_blank" rel="noopener">${esc(it.symbol || it.name)}</a>`;
  const dm = (iso) => iso.split("-").reverse().slice(0, 2).join("/");
  const clock = (ms) => new Date(ms).toLocaleTimeString("vi-VN", { timeZone: VN_TZ, hour: "2-digit", minute: "2-digit", hour12: false });
  const dayOf = (ms) => new Date(ms).toLocaleDateString("vi-VN", { timeZone: VN_TZ, day: "2-digit", month: "2-digit" }).replace("-", "/");

  /* ---------- Tải và làm mới ---------- */
  const blocks = {};
  let trading = true;
  function block(name, { fast, path, targets, render }) {
    const b = { data: null, seen: "", timer: 0, busy: false };
    blocks[name] = b;
    b.load = async () => {
      clearTimeout(b.timer);
      if (b.busy) return;
      b.busy = true;
      const from = path();
      let retry = false;
      try {
        const data = await api(from);
        if (from === path()) {
          const now = from + JSON.stringify(data);
          b.data = data;
          if (now !== b.seen) { render(data); b.seen = now; } // số không đổi thì không vẽ lại
        } else retry = true; // vừa đổi chỉ số: bỏ kết quả cũ
      } catch (e) {
        if (from !== path()) retry = true;
        else if (!b.data) for (const id of targets) $(id).innerHTML = `<p class="hm-err">Chưa lấy được số liệu: ${esc(e.message)}</p>`;
      }
      b.busy = false;
      if (retry) return b.load();
      b.timer = setTimeout(tick, (trading ? fast : 300) * 1000);
    };
    const tick = () => { if (document.hidden) b.due = true; else b.load(); };
    b.load();
    return b;
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) return;
    for (const b of Object.values(blocks)) if (b.due) { b.due = false; b.load(); }
  });

  /* ---------- Thế giới ---------- */
  const SESSION = { market: "đang giao dịch", pre_market: "trước phiên", post_market: "sau phiên", out_of_session: "đã đóng cửa", holiday: "nghỉ lễ" };
  block("world", {
    fast: 60, path: () => "home/world", targets: ["hm-world"],
    render(d) {
      $("hm-world").innerHTML = d.regions.map((r) => `<div class="hm-region"><h3>${esc(r.name)}</h3><div>${r.items.map((it) => {
        const state = SESSION[it.session] || (it.time ? "" : "giá gần nhất");
        const old = it.time && dayOf(it.time) !== dayOf(Date.now()) ? ` <small>${dayOf(it.time)}</small>` : "";
        const move = it.yield ? `${s(it.change * 100, 0)} điểm cơ bản` : pct(it.pct);
        const tip = [it.name, state, it.time ? `giá lúc ${clock(it.time)} ngày ${dayOf(it.time)} (giờ VN)` : "", isNum(it.delay) && it.delay ? `trễ ${it.delay} phút` : ""].filter(Boolean).join(" · ");
        return `<div class="hm-w" title="${esc(tip)}"><b>${it.session === "market" ? `<i class="hm-open" aria-label="đang giao dịch"></i>` : ""}${esc(it.name)}${old}</b>
          <span>${n(it.price, it.digits)}${it.yield ? "%" : ""}</span> <span class="${cls(it.change)}">${move}</span></div>`;
      }).join("")}</div></div>`).join("") + `<p class="hm-legend"><i class="hm-open"></i> đang giao dịch, còn lại là giá đóng cửa gần nhất</p>`;
    },
  });

  /* ---------- Tiêu đề, ô số, nhận định ---------- */
  block("story", {
    fast: 20, path: () => "home/story", targets: ["hm-why", "hm-next"],
    render(d) {
      trading = d.live || isTradingClock();
      $("hm-title").textContent = d.headline;
      $("hm-stamp").innerHTML = d.live
        ? `<span class="hm-live">Đang giao dịch</span> · tạm tính lúc ${esc(d.time)} ngày ${dm(d.session)}` : `Phiên ${esc(d.session.split("-").reverse().join("/"))} · đã đóng cửa`;
      $("hm-kpis").innerHTML = d.kpis.map((k) => `<div class="hm-kpi"><div class="l">${esc(k.label)}</div>
        <div class="v ${esc(k.tone)}">${esc(k.value)}</div><div class="n">${esc(k.note)}</div></div>`).join("");
      const lines = [];
      if (d.not_because.length) lines.push(`<p><strong>Ít khả năng do</strong> ${d.not_because.map(esc).join("; ")}.</p>`);
      if (d.counter) lines.push(`<p><strong>Điểm ngược chiều:</strong> ${esc(d.counter)}</p>`);
      $("hm-why").innerHTML = (d.cards.length ? `<div class="hm-cards">${d.cards.map((c) => `<div class="hm-why"><h3>${esc(c.title)}</h3>
        <div class="v ${esc(c.tone)}">${esc(c.value)}</div><p>${esc(c.text)}</p></div>`).join("")}</div>` : `<p>Phiên này chưa có biến động nổi bật.</p>`)
        + (lines.length ? `<div class="hm-lines">${lines.join("")}</div>` : "");
      renderNext(d);
    },
  });
  function isTradingClock() {
    const p = new Date(new Date().toLocaleString("en-US", { timeZone: VN_TZ }));
    const m = p.getHours() * 60 + p.getMinutes();
    return p.getDay() % 6 !== 0 && m >= 525 && m < 930;
  }

  function renderNext(d) {
    const o = d.outlook;
    if (!o) { $("hm-next").innerHTML = `<p class="muted">Chưa đủ 20 phiên để tính mốc.</p>`; return; }
    const color = { bad: "var(--down)", main: "var(--flat)", good: "var(--up)" };
    const now = d.price < o.a ? "bad" : d.price > o.c ? "good" : "main";
    $("hm-next").innerHTML = `<div class="hm-next">
      <div class="hm-scen">${o.scenarios.map((x) => `<div style="--c:${color[x.key]}">${esc(x.name)}${x.key === now ? ` <span class="muted">· chỉ số đang ở đây</span>` : ""}
        <b>${esc(x.range)}</b>${esc(x.text)}</div>`).join("")}</div>
      <p class="hm-note" style="margin-top:0!important">Mốc dưới ${n(o.a, 2)}: ${esc(o.a_from)}. Mốc trên ${n(o.c, 2)}: ${esc(o.c_from)}. Tính tới hết phiên ${dm(d.outlook_from)}.</p>
      <div><h3>Tín hiệu cần để ý</h3><ul>${o.signals.map((x) => `<li>Nếu <strong>${esc(x.if)}</strong>: ${esc(x.then)}.</li>`).join("")}</ul></div></div>`;
  }

  /* ---------- Từng sàn ---------- */
  block("market", {
    fast: 20, path: () => "home/market", targets: ["hm-floor-note"],
    render(d) {
      $("hm-floors").innerHTML = d.rows.map((r) => {
        const total = r.up + r.flat + r.down || 1;
        const old = r.date !== d.session ? ` <span class="muted">(${dm(r.date)})</span>` : "";
        return `<tr><td><a href="${url(r.ticker)}" target="_blank" rel="noopener">${esc(r.name)}</a> <span class="muted">${r.code === "VN30" ? "" : esc(r.exchange)}</span>${old}</td>
          <td class="num ${cls(r.change)}">${n(r.close, 2)}</td><td class="num ${cls(r.change)}">${s(r.change, 2)}</td><td class="num ${cls(r.change)}">${pct(r.pct)}</td>
          <td class="num">${n(r.high, 2)} / ${n(r.low, 2)}</td><td class="num">${bn(r.match)}</td><td class="num">${bn(r.deal)}</td>
          <td><div class="cnt"><span><span class="up">${n(r.up)}</span> · <span class="flat">${n(r.flat)}</span> · <span class="down">${n(r.down)}</span></span>
            <span class="hm-split" aria-hidden="true"><i class="u" style="flex:${r.up / total}"></i><i class="f" style="flex:${r.flat / total}"></i><i class="d" style="flex:${r.down / total}"></i></span></div></td>
          <td class="num">${r.ceil === null ? "—" : `<span class="ceil">${r.ceil}</span> / <span class="floor">${r.floor}</span>`}</td>
          <td class="num ${cls(r.foreign)}">${sbn(r.foreign)}</td></tr>`;
      }).join("");
      const notes = [];
      if (d.hnx) notes.push(`<p class="hm-note">HNX: đã ngừng, cổ phiếu chuyển sang HOSE ${d.moved ? "từ" : "và giao dịch lại từ"} ${d.hnx.moved.split("-").reverse().join("/")}.
        Chốt phiên ${dm(d.hnx.date)}: ${n(d.hnx.close, 2)} điểm. <a href="${url(d.hnx.ticker)}" target="_blank" rel="noopener">Xem đồ thị cũ</a></p>`);
      if (d.moved) notes.push(`<p class="hm-note">Từ 28/12/2026 HOSE nhận thêm 299 mã từ HNX: số mã và giá trị khớp tăng một phần vì vậy, không hẳn do tiền mới vào.</p>`);
      if (d.stale) notes.push(`<p class="hm-note">Nguồn đang lỗi, đây là số lần lấy trước.</p>`);
      $("hm-floor-note").innerHTML = notes.join("");
    },
  });

  /* ---------- Đồ thị trong ngày ---------- */
  let code = "VNINDEX", days = 1, chart = null, chartData = null, series = null, drawn = "";
  const chartBlock = block("chart", { fast: 30, path: () => `home/chart/${code}?days=${days}`, targets: ["hm-chart"], render: drawChart });
  function pick(box, attr, set) {
    $(box).addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b || b.classList.contains("active")) return;
      for (const x of $(box).children) x.classList.toggle("active", x === b);
      set(b.dataset[attr]);
    });
  }
  pick("hm-chart-index", "code", (v) => { code = v; chartBlock.load(); });
  pick("hm-chart-days", "days", (v) => { days = +v; chartBlock.load(); });
  addEventListener("themechange", () => { if (chartData) drawChart(chartData); if (board) drawMap(); });

  const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  function drawChart(d) {
    chartData = d;
    const at = (t) => t + 7 * 3600; // thư viện vẽ theo UTC: cộng 7 giờ để ra giờ Việt Nam
    const fill = () => {
      series.line.setData(d.candles.map((x) => ({ time: at(x.time), value: x.close })));
      series.vol.setData(d.candles.map((x) => ({ time: at(x.time), value: x.volume })));
      chart.timeScale().fitContent();
    };
    const pace = isNum(d.pace) && days === 1 ? ` Khối lượng khớp ${s(d.pace, 0)}% so với cùng giờ phiên trước.` : "";
    $("hm-chart-src").innerHTML = `Nến 5 phút, vạch đứt là đóng cửa ${days === 1 ? "phiên trước" : "trước 5 phiên"}${isNum(d.ref) ? ` (${n(d.ref, 2)})` : ""}.${pace}
      <a href="${url(d.ticker)}" target="_blank" rel="noopener" style="color:var(--pressed)">Mở biểu đồ đầy đủ</a>`;
    const kind = [d.code, d.days, d.ref, Theme.light].join();
    if (chart && kind === drawn) return fill(); // cùng chỉ số: chỉ thay số, không dựng lại nên không nháy
    drawn = kind;
    const box = $("hm-chart");
    if (chart) { chart.remove(); chart = null; }
    box.innerHTML = "";
    const c = Theme.chart, up = cssVar("--up"), down = cssVar("--down");
    const L = LightweightCharts;
    chart = L.createChart(box, {
      autoSize: true, layout: { background: { color: c.background }, textColor: c.text, fontSize: 12 },
      grid: { vertLines: { visible: false }, horzLines: { color: c.grid } },
      rightPriceScale: { borderColor: c.border, scaleMargins: { top: 0.08, bottom: 0.24 } },
      timeScale: { borderColor: c.border, timeVisible: true, secondsVisible: false, fixLeftEdge: true, fixRightEdge: true },
      localization: { locale: "vi-VN", priceFormatter: (v) => n(v, 2) }, handleScroll: false, handleScale: false,
    });
    const line = chart.addSeries(L.BaselineSeries, {
      baseValue: { type: "price", price: d.ref ?? d.candles[0].open }, lineWidth: 2, priceLineVisible: false,
      topLineColor: up, topFillColor1: up + "44", topFillColor2: up + "08", bottomLineColor: down, bottomFillColor1: down + "08", bottomFillColor2: down + "44",
    });
    if (isNum(d.ref)) {
      line.createPriceLine({ price: d.ref, color: cssVar("--flat"), lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: "" });
      line.applyOptions({ autoscaleInfoProvider: (base) => { // luôn thấy vạch đóng cửa phiên trước
        const r = base();
        if (r && r.priceRange) r.priceRange = { minValue: Math.min(r.priceRange.minValue, d.ref), maxValue: Math.max(r.priceRange.maxValue, d.ref) };
        return r;
      } });
    }
    const vol = chart.addSeries(L.HistogramSeries, { priceScaleId: "vol", priceFormat: { type: "volume" }, color: cssVar("--muted") + "88", lastValueVisible: false, priceLineVisible: false });
    chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    series = { line, vol };
    fill();
  }

  /* ---------- Bản đồ, mã kéo đè, ngành, danh sách ---------- */
  let board = null, mapBy = "cap", list = "gain", sectorBy = "pct", sectorAll = false, askedAgain = 0;
  const boardBlock = block("board", {
    fast: 45, path: () => "home/board?watch=" + Watchlist.active.tickers.map((t) => t.split(":")[1]).join(","), targets: ["hm-map", "hm-impact", "hm-sectors", "hm-list", "hm-watch"],
    render(d) { board = d; drawMap(); drawImpact(d.impact); drawSectors(d); drawList(); drawWatch(); },
  });
  pick("hm-map-size", "size", (v) => { mapBy = v; if (board) drawMap(); });

  function tileColor(it) {
    if (it.tone === "ceil") return "color-mix(in srgb, var(--ceil) 85%, #000)";
    if (it.tone === "floor") return "color-mix(in srgb, var(--floor) 70%, #000)";
    if (it.tone === "flat") return "color-mix(in srgb, var(--flat) 60%, #000)";
    const strong = Math.round(38 + Math.min(Math.abs(it.pct) / 4, 1) * 44); // 4% trở lên là đậm nhất
    return `color-mix(in srgb, var(--${it.tone}) ${strong}%, #14171f)`;
  }
  function drawMap() {
    const box = $("hm-map"), W = box.clientWidth, H = box.clientHeight;
    const groups = board.map.map((g) => ({ ...g, items: g.items.map((it) => ({ ...it, size: it[mapBy] || 0 })).filter((it) => it.size > 0).sort((a, b) => b.size - a.size) }))
      .map((g) => ({ ...g, size: g.items.reduce((a, it) => a + it.size, 0) })).filter((g) => g.size > 0).sort((a, b) => b.size - a.size);
    let html = "";
    squarify(groups, 0, 0, W, H).forEach((r, i) => {
      const g = groups[i], head = r.h > 46 && r.w > 48 ? 15 : 0;
      if (head) html += `<${g.ticker ? `a href="${url(g.ticker)}" target="_blank" rel="noopener" title="Mở biểu đồ ngành ${esc(g.group)}"` : "div"} class="g" style="left:${r.x}px;top:${r.y}px;width:${r.w}px">${esc(g.group)}</${g.ticker ? "a" : "div"}>`;
      squarify(g.items, r.x, r.y + head, r.w, r.h - head).forEach((q, j) => {
        const it = g.items[j], small = Math.min(q.w / 3.2, q.h / 2);
        const size = Math.max(9, Math.min(small, 24));
        const text = q.w >= 27 && q.h >= 13 ? `<b style="font-size:${size}px">${esc(it.symbol)}</b>${q.h >= size * 2.3 && q.w >= 40 ? `<span style="font-size:${Math.max(9, size * .66)}px">${pct(it.pct)}</span>` : ""}` : "";
        html += `<a href="${url(it.ticker)}" target="_blank" rel="noopener" data-i="${i},${j}" aria-label="${esc(it.symbol)} ${pct(it.pct)}"
          style="left:${q.x}px;top:${q.y}px;width:${q.w}px;height:${q.h}px;background:${tileColor(it)}">${text}</a>`;
      });
    });
    box.innerHTML = html || `<p class="hm-wait">Chưa có mã nào khớp lệnh.</p>`;
    box._groups = groups;
    const count = groups.reduce((a, g) => a + g.items.length, 0);
    $("hm-map-src").textContent = `${count} mã vốn hóa lớn nhất, giá phiên ${dm(board.session)}${board.live ? ` lúc ${board.time}` : ""}. Tím là trần, xanh lơ là sàn, vàng là đứng giá.`;
  }
  const tip = document.createElement("div");
  tip.className = "hm-tip"; tip.hidden = true; document.body.append(tip);
  $("hm-map").addEventListener("pointermove", (e) => {
    const a = e.target.closest("a[data-i]");
    if (!a) { tip.hidden = true; return; }
    const [i, j] = a.dataset.i.split(","), g = $("hm-map")._groups[i], it = g.items[j];
    tip.innerHTML = `<strong>${esc(it.symbol)}</strong> · ${esc(g.group)}<br>${esc(it.name || "")}<br>${n(it.price)} đ <span class="${it.tone}">${pct(it.pct)}</span><br>
      Vốn hóa ${bn(it.cap)}<br>Khớp lệnh ${bn(it.match)}`;
    tip.hidden = false;
    tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px";
    tip.style.top = Math.min(e.clientY + 14, innerHeight - tip.offsetHeight - 8) + "px";
  });
  $("hm-map").addEventListener("pointerleave", () => { tip.hidden = true; });
  let mapWidth = 0;
  new ResizeObserver(() => { const w = $("hm-map").clientWidth; if (board && w !== mapWidth) { mapWidth = w; drawMap(); } }).observe($("hm-map"));

  function drawImpact(m) {
    if (!m) { $("hm-impact").innerHTML = `<p class="muted">Chưa có vốn hóa để tính.</p>`; return; }
    const max = Math.max(...m.up.concat(m.down).map((x) => Math.abs(x.points)), 0.01);
    const side = (title, items, tone) => `<div><h3 class="${tone}">${title}</h3>${items.map((x) => `<a class="hm-bar" href="${url(x.ticker)}" target="_blank" rel="noopener" title="${esc(x.name || "")}">
      <b>${esc(x.symbol)}</b><span class="t"><i class="bg-${tone}" style="width:${(Math.abs(x.points) / max) * 100}%"></i></span>
      <span class="r">${s(x.points, 2)}</span><span class="r ${x.tone}">${pct(x.pct)}</span></a>`).join("") || `<p class="muted">Không có mã nào.</p>`}</div>`;
    const down = m.actual < 0, five = (down ? m.down : m.up).reduce((a, x) => a + x.points, 0), whole = down ? m.total_down : m.total_up;
    $("hm-impact").innerHTML = `<div class="hm-bars2">${side("Kéo tăng", m.up, "up")}${side("Kéo giảm", m.down, "down")}</div>
      <p class="hm-sum">${(down ? m.down : m.up).length} mã ${down ? "đè" : "kéo"} mạnh nhất ${down ? "lấy đi" : "đóng góp"} ${n(Math.abs(five), 1)} trên tổng ${n(Math.abs(whole), 1)} điểm ${down ? "giảm" : "tăng"} của các mã ${down ? "giảm" : "tăng"}.
      Nhóm Vin: <strong class="${cls(m.vin)}">${s(m.vin, 1)} điểm</strong>; không kể nhóm này VN-Index đổi khoảng <strong class="${cls(m.ex_vin)}">${s(m.ex_vin, 1)} điểm</strong>.</p>
      <p class="hm-src">Ước tính theo vốn hóa: cộng mọi mã ra ${s(m.estimate, 2)}, chỉ số đổi thật ${s(m.actual, 2)}${m.gap_ok ? "" : ` (lệch ${n(m.gap, 2)} điểm, chỉ nên xem tương đối)`}.</p>`;
  }

  function drawSectors(d) {
    const all = d.sectors.filter((x) => x.share >= 0.1).sort((a, b) => (b[sectorBy] ?? 0) - (a[sectorBy] ?? 0)); // ngành khớp quá ít: % giá không nói lên gì
    const top = sectorAll ? all : all.slice(0, 6), low = sectorAll ? [] : all.slice(-6).filter((x) => !top.includes(x));
    const hidden = all.length - top.length - low.length;
    const row = (x) => `<tr><td>${x.ticker ? `<a class="plain" href="${url(x.ticker)}" target="_blank" rel="noopener" title="Mở biểu đồ ngành">${esc(x.group)}</a>` : esc(x.group)}</td><td class="num ${cls(x.pct)}">${pct(x.pct)}</td>
      <td class="num">${n(x.share, 1)}%</td><td class="num ${cls(x.share_change)}">${x.share_change === null ? "—" : s(x.share_change, 1)}</td>
      <td class="num ${cls(x.foreign)}">${sbn(x.foreign)}</td><td class="num"><a href="${url(x.lead_ticker)}" target="_blank" rel="noopener">${esc(x.lead)}</a> ${x.lead_share}%</td></tr>`;
    $("hm-sectors").innerHTML = `<div class="hm-scroll"><table class="hm-table"><thead><tr><th>Ngành</th><th class="num">% giá</th>
      <th class="num" title="Phần của ngành trong giá trị khớp cả thị trường">Tỷ trọng tiền</th><th class="num" title="So với bình quân 20 phiên trước, điểm phần trăm">Đổi</th>
      <th class="num">Ngoại ròng</th><th class="num" title="Mã khớp nhiều nhất và phần của nó trong ngành">Hút tiền nhất</th></tr></thead>
      <tbody>${top.map(row).join("")}${hidden > 0 ? `<tr class="gap"><td colspan="6"><button type="button" class="hm-more">Xem ${hidden} ngành ở giữa</button></td></tr>` : ""}${low.map(row).join("")}${sectorAll ? `<tr class="gap"><td colspan="6"><button type="button" class="hm-more">Thu gọn</button></td></tr>` : ""}</tbody></table></div>
      <p class="hm-src">Tỷ trọng tiền: phần của ngành trong giá trị khớp lệnh ba sàn. Cột Đổi so với bình quân 20 phiên trước, điểm phần trăm.</p>`;
  }

  $("hm-sectors").addEventListener("click", (e) => { if (e.target.closest(".hm-more")) { sectorAll = !sectorAll; drawSectors(board); } });
  pick("hm-sector-by", "by", (v) => { sectorBy = v; if (board) drawSectors(board); });

  function drawList() {
    const cur = board.lists.find((x) => x.key === list) || board.lists[0];
    $("hm-list-tabs").innerHTML = board.lists.map((x) => `<button type="button" class="chip${x === cur ? " active" : ""}" data-key="${x.key}">${esc(x.name)}</button>`).join("");
    const head = { gain: "Khớp", lose: "Khớp", match: "Khớp", surge: "So TB20", deal: "Thỏa thuận", fbuy: "Mua ròng", fsell: "Bán ròng" }[cur.key];
    const value = (x) => (x.kind === "times" ? n(x.value, 1) + " lần" : x.kind === "net" ? sbn(x.value) : bn(x.value));
    $("hm-list").innerHTML = cur.items.length ? `<table class="hm-table"><thead><tr><th>Mã</th><th class="num">Giá</th><th class="num">%</th><th class="num">${head}</th></tr></thead>
      <tbody>${cur.items.map((x) => `<tr><td>${link(x)}</td><td class="num ${x.tone}">${n(x.price)}</td><td class="num ${x.tone}">${pct(x.pct)}</td><td class="num">${value(x)}</td></tr>`).join("")}</tbody></table>`
      : `<p class="muted">Không có mã nào${cur.key === "surge" && !board.compared ? ", đang tải 20 phiên trước để so" : ""}.</p>`;
  }
  $("hm-list-tabs").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b && board) { list = b.dataset.key; drawList(); } });

  function drawWatch() {
    const w = Watchlist.active;
    const rows = w.tickers.map((t) => ({ ticker: t, symbol: t.split(":")[1], q: board.quotes[t.split(":")[1]] }));
    $("hm-watch").innerHTML = rows.length ? `<table class="hm-table"><thead><tr><th>${esc(w.name)}</th><th class="num">Giá</th><th class="num">%</th></tr></thead>
      <tbody>${rows.slice(0, 12).map((x) => `<tr><td>${link(x)}</td><td class="num ${x.q ? x.q[3] : ""}">${x.q ? n(x.q[1]) : "—"}</td><td class="num ${x.q ? x.q[3] : ""}">${x.q ? pct(x.q[2]) : "—"}</td></tr>`).join("")}</tbody></table>
      ${rows.length > 12 ? `<p class="hm-src">12 / ${rows.length} mã.</p>` : ""}` : `<p class="muted">Bấm nút sao ở Bảng giá hoặc trang biểu đồ để thêm mã vào đây.</p>`;
  }
  addEventListener(Watchlist.CHANGE, () => { if (board) { drawWatch(); boardBlock.load(); } });

  /* ---------- Nặng đến đâu ---------- */
  block("depth", {
    fast: 120, path: () => "home/depth", targets: ["hm-depth"],
    render(d) {
      // Lần đầu 20 phiên cũ vừa tải xong ở khối này: hỏi lại bảng ngành để có cột so sánh.
      if (board && !board.compared && askedAgain++ < 2) boardBlock.load(); else if (!board) setTimeout(() => { if (board && !board.compared) boardBlock.load(); }, 5000);
      const w = d.drawdown, max = Math.max(...w.items.map((x) => -x.drop), w.force_drop + 6);
      const pos = (v) => (v / max) * 100;
      const move = ([a, b]) => `${a} mã${a === b ? ", bằng phiên trước" : ` (phiên trước ${b})`}`;
      const marks = `<u style="left:${pos(w.call_drop)}%"></u><u style="left:${pos(w.force_drop)}%"></u>`;
      const b = d.breadth, v = d.valuation, x = d.basis;
      const dates = [...new Set(d.foreign.concat(d.prop).map((r) => r.date))].sort().slice(-5);
      const line = (rows) => { const by = Object.fromEntries(rows.map((r) => [r.date, r.net])); return dates.map((k) => (k in by ? `<td class="num ${cls(by[k])}">${s(by[k] / 1e9)}</td>` : `<td class="num muted">chưa có</td>`)).join(""); };
      $("hm-depth").innerHTML = `<div class="hm-drop"><h3 style="font-size:13px;margin-bottom:4px">Giảm từ đỉnh 52 tuần · ${w.items.length}/${w.pool} mã thanh khoản lớn nhất HOSE</h3>
          <div class="hm-axis"><div><span style="left:${pos(w.call_drop)}%">−${n(w.call_drop)}%</span><span style="left:${pos(w.force_drop)}%">−${n(w.force_drop)}%</span></div></div>
          ${w.items.map((i) => `<a class="hm-bar" href="${url("HOSE:" + i.symbol)}" target="_blank" rel="noopener"><b>${esc(i.symbol)}</b><span class="t"><i class="bg-down" style="width:${pos(-i.drop)}%"></i>${marks}</span><span class="r">${n(i.drop, 1)}%</span></a>`).join("")}
          <p class="hm-sum">Giảm quá ${n(w.call_drop)}%: <strong>${move(w.call)}</strong>. Quá ${n(w.force_drop)}%: <strong>${move(w.force)}</strong>.</p>
          <p class="hm-src">Hai vạch là ví dụ cho người vay 50%, mua đúng đỉnh, chỉ giữ một mã: gọi ký quỹ ở 40%, giải chấp ở 30%. Tỷ lệ thật tùy công ty chứng khoán và giá vốn.</p></div>
        <div class="hm-facts">
          <div><h3>Khối ngoại, tự doanh ròng ở HOSE (tỷ đồng)</h3><div class="hm-scroll"><table class="hm-table"><thead><tr><th></th>${dates.map((k) => `<th class="num">${dm(k)}</th>`).join("")}</tr></thead>
            <tbody><tr><td>Khối ngoại</td>${line(d.foreign)}</tr><tr><td>Tự doanh</td>${line(d.prop)}</tr></tbody></table></div>
            <p class="hm-src">Tự doanh công bố sau phiên và tính cả thỏa thuận.</p></div>
          <div><h3>Độ rộng HOSE, ${b.count} mã</h3><div class="hm-pairs"><div><b>${n(b.ma20)}%</b><span>trên MA20</span></div><div><b>${n(b.ma50)}%</b><span>trên MA50</span></div><div><b>${n(b.ma200)}%</b><span>trên MA200</span></div>
            <div><b class="up">${b.high}</b><span>lập đỉnh 52 tuần</span></div><div><b class="down">${b.low}</b><span>thủng đáy 52 tuần</span></div></div></div>
          <div><h3>Định giá và phái sinh</h3><div class="hm-pairs"><div><b>${n(v.pe, 1)}</b><span>P/E VN-Index</span></div><div><b>${n(v.pb, 2)}</b><span>P/B VN-Index</span></div>
            ${isNum(x.basis) ? `<div title="VN30F1M ${n(x.future, 1)} so với VN30 ${n(x.index, 2)}"><b class="${cls(x.basis)}">${s(x.basis, 1)}</b><span>VN30F1M so với VN30, ${dayOf(x.time)} ${clock(x.time)}</span></div>` : ""}</div></div>
        </div>`;
    },
  });

  /* ---------- Hàng hóa ---------- */
  block("goods", {
    fast: 120, path: () => "commodities", targets: ["hm-goods"],
    render(d) {
      const top = d.groups.flatMap((g) => g.items).filter((x) => isNum(x.change_pct)).sort((a, b) => Math.abs(b.change_pct) - Math.abs(a.change_pct)).slice(0, 6);
      $("hm-goods").innerHTML = `<table class="hm-table"><thead><tr><th>Mặt hàng</th><th class="num">Giá</th><th class="num">%</th><th class="num">Mã liên quan</th></tr></thead>
        <tbody>${top.map((x) => `<tr><td title="${esc(x.unit)}">${esc(x.name)}</td><td class="num">${n(x.price, x.digits)}</td><td class="num ${cls(x.change_pct)}">${pct(x.change_pct)}</td>
        <td class="num">${x.related.slice(0, 2).map((r) => link(r)).join(" ") || `<span class="muted">—</span>`}</td></tr>`).join("")}</tbody></table>`;
    },
  });

  /* ---------- Lịch sự kiện ---------- */
  let events = [];
  function drawEvents() {
    const today = new Date().toLocaleDateString("sv-SE", { timeZone: VN_TZ });
    $("hm-events").innerHTML = events.map((e, i) => `<li class="${e.date < today ? "past" : ""}"><strong>${esc(e.date.split("-").reverse().join("/"))}</strong> ${esc(e.text)}
      <button type="button" data-i="${i}" title="Xóa sự kiện này" aria-label="Xóa sự kiện ${esc(e.text)}">✕</button></li>`).join("") || `<li class="muted">Chưa có sự kiện.</li>`;
  }
  async function saveEvents(items) {
    const res = await fetch("/api/home/events", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ items }) });
    const body = await res.json();
    if (!res.ok) { alert(body.error || "Không lưu được"); return false; }
    events = body.items; drawEvents();
    return true;
  }
  api("home/events").then((d) => { events = d.items; drawEvents(); }).catch(() => {});
  $("hm-events").addEventListener("click", (e) => { const b = e.target.closest("button[data-i]"); if (b) saveEvents(events.filter((_, i) => i !== +b.dataset.i)); });
  $("hm-event-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (await saveEvents([...events, { date: $("hm-event-date").value, text: $("hm-event-text").value }])) $("hm-event-text").value = "";
  });
})();
