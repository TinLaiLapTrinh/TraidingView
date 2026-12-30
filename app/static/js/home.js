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

/* Cột ngang của biểu đồ ngành: vạch 0 (`zero`) và từng cột (left, width) theo % bề rộng vẽ; mọi giá trị cùng một thang. */
function barScale(values) {
  const lo = Math.min(0, ...values), hi = Math.max(0, ...values), span = hi - lo || 1;
  const zero = ((0 - lo) / span) * 100;
  return { zero, bars: values.map((v) => { const width = (Math.abs(v) / span) * 100; return { left: v < 0 ? zero - width : zero, width }; }) };
}
if (typeof module !== "undefined") module.exports = { squarify, barScale };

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
  window.HomeBlocks = blocks; // ảnh bản tin (home-report.js) đọc số đã tải của các khối, không gọi API lần nữa
  let trading = true;
  const NEAR = "400px"; // khối cuối trang (lazy) bắt đầu tải khi còn cách màn hình chừng này: cuộn tới là đã có số

  /* Lần đầu có số: hiện dần một lần (CSS .hm-in, tắt khi người dùng chọn giảm chuyển động). Làm mới sau đó thay số tại chỗ, không nháy. */
  const reveal = (ids) => { for (const id of ids) $(id).classList.add("hm-in"); };
  window.HomeReveal = reveal; // home-mood.js dùng chung

  /* Chấm trạng thái của khối (người dùng yêu cầu 28/12/2026): ok xanh lá (số mới; nhấp nháy khi đang giao dịch), warn vàng (máy chủ
   * trả lỗi hoặc nguồn lỗi, đang hiện số lần trước), off đỏ (mất kết nối tới máy chủ). Khối không có chấm trong HTML thì bỏ qua. */
  const stamp = () => new Date().toLocaleTimeString("vi-VN", { timeZone: VN_TZ, hour12: false });
  function setDot(name, state, note) {
    for (const el of document.querySelectorAll(`.hm-dot[data-src="${name}"]`)) {
      el.className = `hm-dot ${state}${state === "ok" && trading ? " live" : ""}`;
      el.title = note;
      el.setAttribute("aria-label", note);
    }
  }
  window.HomeStatus = setDot; // home-mood.js dùng chung
  const okNote = (fast, data) => (data && data.stale ? "Nguồn đang lỗi, đang hiện số lần trước" : trading ? `Đang cập nhật · lần cuối ${stamp()} · mỗi ${fast} giây` : `Ngoài giờ giao dịch · kiểm tra lúc ${stamp()}`);
  // Đỏ chỉ khi không tới được máy chủ (fetch ném TypeError "Failed to fetch"); lỗi khác (nguồn lỗi, lỗi vẽ) là vàng.
  const errState = (e) => (e && !e.status && e instanceof TypeError && /fetch|network|load/i.test(e.message) ? "off" : "warn");
  const errNote = (e) => (errState(e) === "off" ? "Mất kết nối tới máy chủ StockBoard" : `Lỗi: ${e && e.message}`);
  window.HomeDot = { okNote, errState, errNote };
  addEventListener("offline", () => { for (const b of Object.keys(blocks)) setDot(b, "off", "Máy tính đang mất mạng"); for (const k of ["mood", "flow"]) setDot(k, "off", "Máy tính đang mất mạng"); });
  addEventListener("online", () => { for (const b of Object.values(blocks)) b.load(); });

  function block(name, { fast, path, targets, render, lazy }) {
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
          if (now !== b.seen) { render(data); b.seen = now; reveal(targets); } // số không đổi thì không vẽ lại
          setDot(name, data && data.stale ? "warn" : "ok", okNote(fast, data));
        } else retry = true; // vừa đổi chỉ số: bỏ kết quả cũ
      } catch (e) {
        if (from !== path()) retry = true;
        else setDot(name, errState(e), errNote(e));
        if (from === path() && !b.data) for (const id of targets) { $(id).hidden = false; $(id).innerHTML = `<p class="hm-err">Chưa lấy được số liệu: ${esc(e.message)}</p>`; }
      }
      b.busy = false;
      if (retry) return b.load();
      b.timer = setTimeout(tick, (trading ? fast : 300) * 1000);
    };
    const tick = () => { if (document.hidden) b.due = true; else b.load(); };
    if (lazy && "IntersectionObserver" in window) {
      const seen = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { seen.disconnect(); b.load(); } }, { rootMargin: NEAR });
      seen.observe($(targets[0]));
    } else b.load();
    return b;
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) return;
    for (const b of Object.values(blocks)) if (b.due) { b.due = false; b.load(); }
  });

  /* ---------- Thế giới (cuối trang) ---------- */
  const SESSION = { market: "đang giao dịch", pre_market: "trước phiên", post_market: "sau phiên", out_of_session: "đã đóng cửa", holiday: "nghỉ lễ" };
  const TABLES = 3; // ba nhóm đầu của /api/home/world (Mỹ, Châu Á, Châu Âu) là ba bảng; nhóm sau (tiền tệ, hàng hóa) là một dải số bên dưới
  function worldCell(it) {
    const state = SESSION[it.session] || (it.time ? "" : "giá gần nhất");
    const old = it.time && dayOf(it.time) !== dayOf(Date.now()) ? ` <small>${dayOf(it.time)}</small>` : "";
    const tip = [it.name, state, it.time ? `giá lúc ${clock(it.time)} ngày ${dayOf(it.time)} (giờ VN)` : "", isNum(it.delay) && it.delay ? `trễ ${it.delay} phút` : ""].filter(Boolean).join(" · ");
    return {
      tip, name: `${it.session === "market" ? `<i class="hm-open" aria-label="đang giao dịch"></i>` : ""}${esc(it.name)}${old}`,
      price: `${n(it.price, it.digits)}${it.yield ? "%" : ""}`,
      move: `<span class="${cls(it.change)}"${it.yield ? ` title="điểm cơ bản"` : ""}>${it.yield ? s(it.change * 100, 0) + " bp" : pct(it.pct)}</span>`,
    };
  }
  block("world", {
    fast: 60, lazy: true, path: () => "home/world", targets: ["hm-world"],
    render(d) {
      // Mỗi vùng một ô bảng riêng (người dùng yêu cầu 28/12/2026), chấm trạng thái ở từng ô
      const dot = `<i class="hm-dot" data-src="world" role="img"></i>`;
      const table = (r) => `<section class="hm-card hm-wt"><header class="hm-head"><h2>${dot}${esc(r.name)}</h2></header><table class="hm-table">
        <thead><tr><th>Chỉ số</th><th class="num">Giá</th><th class="num">Thay đổi</th></tr></thead><tbody>${r.items.map((it) => {
        const c = worldCell(it);
        return `<tr title="${esc(c.tip)}"><td>${c.name}</td><td class="num">${c.price}</td><td class="num">${c.move}</td></tr>`;
      }).join("")}</tbody></table></section>`;
      const strip = (r) => `<section class="hm-card hm-wstrip"><h3>${dot}${esc(r.name)}</h3>${r.items.map((it) => {
        const c = worldCell(it);
        return `<span title="${esc(c.tip)}"><b>${c.name}</b> ${c.price} ${c.move}</span>`;
      }).join("")}</section>`;
      $("hm-world").innerHTML = `${d.regions.slice(0, TABLES).map(table).join("")}${d.regions.slice(TABLES).map(strip).join("")}`;
    },
  });

  /* ---------- Tiêu đề, ô số (phần phân tích và kịch bản phiên tới chỉ có trong ảnh bản tin) ---------- */
  block("story", {
    fast: 10, path: () => "home/story", targets: ["hm-title"],
    render(d) {
      trading = d.live || isTradingClock();
      $("hm-title").textContent = d.headline;
      $("hm-stamp").innerHTML = d.live
        ? `<span class="hm-live">Đang giao dịch</span> · ${esc(d.time)} ${dm(d.session)}` : `Phiên ${esc(d.session.split("-").reverse().join("/"))} · đã đóng cửa`;
    },
  });
  /* Ô vuông Basis cạnh VN30: VN30F1M − VN30 tại nến 5 phút chung mới nhất; dương xanh, âm đỏ (người dùng yêu cầu 28/12/2026). */
  function basisBox(x) {
    if (!isNum(x.basis)) return "";
    const tip = `Basis = VN30F1M ${n(x.future, 1)} − VN30 ${n(x.index, 2)}, nến 5 phút ${clock(x.time)} ${dayOf(x.time)}`;
    return `<span class="hm-basis ${cls(x.basis)}" title="${esc(tip)}" aria-label="${esc(tip)}"><small>Basis</small><b>${s(x.basis, 1)}</b></span>`;
  }
  function isTradingClock() {
    const p = new Date(new Date().toLocaleString("en-US", { timeZone: VN_TZ }));
    const m = p.getHours() * 60 + p.getMinutes();
    return p.getDay() % 6 !== 0 && m >= 525 && m < 930;
  }

  /* ---------- Dải chỉ số đầu trang ---------- */
  /* Mỗi chỉ số một ô ba dòng: điểm và mức đổi; số mã tăng, đứng, giảm trên một thanh; giá trị khớp, thỏa thuận, khối ngoại. Ô cuối cộng các
   * sàn (thay bảng Thống kê theo sàn và hai ô Khớp lệnh, Mã tăng / giảm, người dùng yêu cầu 29/12/2026). */
  const wide = (r) => {
    const all = r.up + r.flat + r.down || 1, limits = isNum(r.ceil) ? `, trong đó ${r.ceil} trần, ${r.floor} sàn` : "";
    return `<div class="w" title="${n(r.up)} mã tăng, ${n(r.flat)} đứng giá, ${n(r.down)} giảm${limits}"><span><b class="up">${n(r.up)}</b>${isNum(r.ceil) ? ` <small class="ceil">${r.ceil}</small>` : ""}</span>
      <span class="hm-split" aria-hidden="true"><i class="u" style="flex:${r.up / all}"></i><i class="f" style="flex:${r.flat / all}"></i><i class="d" style="flex:${r.down / all}"></i></span>
      <span>${isNum(r.floor) ? `<small class="floor">${r.floor}</small> ` : ""}<b class="down">${n(r.down)}</b></span></div>`;
  };
  const money = (r, first = `<span title="Giá trị khớp lệnh">Khớp <b>${bn(r.match)}</b></span>`) => `<div class="m">${first}<span title="Giá trị giao dịch thỏa thuận">TT <b>${bn(r.deal)}</b></span>
    ${isNum(r.foreign) ? `<span title="Khối ngoại mua trừ bán">Ngoại <b class="${cls(r.foreign)}">${sbn(r.foreign)}</b></span>` : ""}</div>`;
  function drawTop() {
    const d = blocks.market && blocks.market.data, liq = blocks.liquidity && blocks.liquidity.data;
    if (!d) return;
    const index = (r) => `<div class="hm-kpi"><div class="h"><a class="l" href="${url(r.ticker)}" target="_blank" rel="noopener">${esc(r.name)}</a>${r.date !== d.session ? `<small class="muted">${dm(r.date)}</small>` : ""}
      <b class="v ${cls(r.change)}" title="Cao ${n(r.high, 2)} · Thấp ${n(r.low, 2)}">${n(r.close, 2)}</b><span class="n ${cls(r.change)}">${s(r.change, 2)} (${pct(r.pct)})</span>${r.code === "VN30" && d.basis ? basisBox(d.basis) : ""}</div>
      ${wide(r)}${money(r)}</div>`;
    const t = d.total, pace = liq && liq.session === t.date && isNum(liq.pct) ? `<span class="n" title="Khối lượng khớp tới ${esc(liq.until)} so với phiên ${dm(liq.prev)} tới cùng giờ">KL ${s(liq.pct, 0)}%</span>` : "";
    $("hm-kpis").innerHTML = d.rows.map(index).join("") + `<div class="hm-kpi"><div class="h"><span class="l" title="${esc(t.exchanges.map((x) => (x === "UPCOM" ? "UPCoM" : x)).join(" + "))}">Toàn thị trường</span>
      <b class="v">${bn(t.match)}</b>${pace}</div>${wide(t)}${money(t, `<span title="Khối lượng khớp lệnh">KL <b>${n(t.volume / 1e6)} triệu CP</b></span>`)}</div>`;
    $("hm-kpis").removeAttribute("aria-busy");
  }
  block("market", {
    fast: 10, path: () => "home/market", targets: ["hm-kpis"],
    render(d) {
      drawTop();
      $("hm-floor-note").hidden = !d.stale;
      $("hm-floor-note").textContent = d.stale ? "Nguồn đang lỗi, đây là số lần lấy trước." : "";
    },
  });

  /* ---------- Thanh khoản trong ngày ---------- */
  /* Khối lượng khớp cộng dồn toàn thị trường: phiên này, phiên trước, bình quân 5 phiên trước, trên cùng một trục giờ. Đường phiên này nằm trên
   * đường phiên trước là tiền vào nhiều hơn. Rê chuột thì chú thích hiện số tại giờ đó. */
  let liqChart = null, liqLines = null, liqData = null, liqDrawn = "";
  const LIQ = [["today", "--liq-now"], ["before", "--liq-was"], ["average", "--liq-avg"]];
  const liqTime = (d, m) => Date.parse(d.session + "T09:00:00Z") / 1000 + (m + (m > 150 ? 90 : 0)) * 60; // giờ Việt Nam viết như UTC cho thư viện; bỏ nghỉ trưa
  function liqLegend(i) {
    const d = liqData, last = d.today.length - 1, at = i === null ? last : i, m = d.minutes[at];
    const hm = new Date(liqTime(d, m) * 1000).toISOString().slice(11, 16).replace(":", "h");
    const names = { today: dm(d.session), before: dm(d.prev), average: `TB ${d.avg_sessions} phiên` };
    $("hm-liq-legend").innerHTML = `<em class="at">${hm}</em>` + LIQ.map(([k, color]) => `<span><i style="background:var(${color})"></i>${names[k]}<b>${isNum(d[k][at]) ? n(d[k][at] / 1e6, 1) : "—"}</b></span>`).join("");
  }
  function drawLiquidity(d) {
    liqData = d;
    drawTop();
    const same = d.live ? `cùng giờ ${dm(d.prev)}` : `phiên ${dm(d.prev)}`;
    $("hm-liq-pct").innerHTML = `<b class="${cls(d.pct)}">${s(d.pct, 0)}%</b> so với ${same}`;
    $("hm-liq-pct").title = `${s(d.pct_avg, 0)}% so với bình quân ${d.avg_sessions} phiên trước${d.live ? " tới cùng giờ" : ""}`;
    const kind = [d.session, Theme.light].join();
    if (!liqChart || kind !== liqDrawn) {
      if (liqChart) liqChart.remove();
      $("hm-liq").innerHTML = "";
      const L = LightweightCharts, c = Theme.chart;
      liqChart = L.createChart($("hm-liq"), {
        autoSize: true, layout: { background: { color: c.background }, textColor: c.text, fontSize: 12 },
        grid: { vertLines: { visible: false }, horzLines: { color: c.grid } }, crosshair: { mode: 0 },
        rightPriceScale: { borderColor: c.border, scaleMargins: { top: 0.06, bottom: 0 } },
        timeScale: { borderColor: c.border, timeVisible: true, secondsVisible: false, fixLeftEdge: true, fixRightEdge: true },
        localization: { locale: "vi-VN" }, handleScroll: false, handleScale: false,
      });
      const base = { priceLineVisible: false, priceFormat: { type: "custom", formatter: (v) => n(v / 1e6), minMove: 1 } }, now = cssVar("--liq-now");
      liqLines = {
        average: liqChart.addSeries(L.LineSeries, { ...base, color: cssVar("--liq-avg"), lineWidth: 2, lineStyle: 2, lastValueVisible: false }),
        before: liqChart.addSeries(L.LineSeries, { ...base, color: cssVar("--liq-was"), lineWidth: 2 }),
        today: liqChart.addSeries(L.AreaSeries, { ...base, lineColor: now, lineWidth: 3, topColor: now + "38", bottomColor: now + "05" }),
      };
      liqChart.subscribeCrosshairMove((p) => {
        if (!liqData) return;
        const i = p && p.time ? liqData.minutes.findIndex((m) => liqTime(liqData, m) === p.time) : -1;
        liqLegend(i < 0 ? null : i);
      });
      liqDrawn = kind;
    }
    for (const [k] of LIQ) liqLines[k].setData([{ time: liqTime(d, 0), value: 0 }, ...d[k].map((v, i) => ({ time: liqTime(d, d.minutes[i]), value: v }))]);
    liqChart.timeScale().fitContent();
    liqLegend(null);
  }
  block("liquidity", { fast: 15, path: () => "home/liquidity", targets: ["hm-liq"], render: drawLiquidity });

  /* ---------- Đồ thị trong ngày ---------- */
  let code = "VNINDEX", days = 1, chart = null, chartData = null, series = null, drawn = "";
  const chartBlock = block("chart", { fast: 15, path: () => `home/chart/${code}?days=${days}`, targets: ["hm-chart"], render: drawChart });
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
  addEventListener("themechange", () => { if (chartData) drawChart(chartData); if (liqData) drawLiquidity(liqData); if (board) drawMap(); });

  const cssVar = (name) => getComputedStyle($("home")).getPropertyValue(name).trim(); // #home: có cả màu riêng của trang (home.css)
  function drawChart(d) {
    chartData = d;
    const at = (t) => t + 7 * 3600; // thư viện vẽ theo UTC: cộng 7 giờ để ra giờ Việt Nam
    const fill = () => {
      series.line.setData(d.candles.map((x) => ({ time: at(x.time), value: x.close })));
      series.vol.setData(d.candles.map((x) => ({ time: at(x.time), value: x.volume })));
      chart.timeScale().fitContent();
    };
    $("hm-chart-open").href = url(d.ticker);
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
    fast: 15, path: () => "home/board", targets: ["hm-map", "hm-impact", "hm-sectors", "hm-list"],
    render(d) { board = d; drawMap(); drawNet(d.flows); drawImpact(d.impact); drawSectors(d); drawList(); },
  });
  pick("hm-map-size", "size", (v) => { mapBy = v; if (board) drawMap(); });

  const FLOWS = { foreign: "Khối ngoại", prop: "Tự doanh" }; // chế độ bản đồ theo giá trị ròng (board.flows)
  const GAP = 1.5; // px mỗi bên: các nhóm ngành cách nhau 3 px để thấy rõ ranh giới (người dùng yêu cầu 28/12/2026)
  function tileColor(it) {
    if (it.tone === "ceil") return "color-mix(in srgb, var(--ceil) 85%, #000)";
    if (it.tone === "floor") return "color-mix(in srgb, var(--floor) 70%, #000)";
    if (it.tone === "flat") return "color-mix(in srgb, var(--flat) 60%, #000)";
    const strong = Math.round(38 + Math.min(Math.abs(it.pct) / 4, 1) * 44); // 4% trở lên là đậm nhất
    return `color-mix(in srgb, var(--${it.tone}) ${strong}%, #14171f)`;
  }
  /* Ô theo giá trị ròng: mua xanh, bán đỏ; đậm dần theo căn bậc hai của giá trị so với mã ròng lớn nhất (mã lớn không làm mã khác nhạt hết). */
  const netColor = (v, max) => `color-mix(in srgb, var(--${v > 0 ? "up" : "down"}) ${Math.round(38 + Math.sqrt(Math.abs(v) / (max || 1)) * 44)}%, #14171f)`;
  const netText = (v) => (Math.abs(v) >= 1e9 ? s(v / 1e9, Math.abs(v) < 1e10 ? 1 : 0) + " tỷ" : s(v / 1e6, 0) + " tr");
  function drawMap() {
    const box = $("hm-map"), W = box.clientWidth, H = box.clientHeight, flow = FLOWS[mapBy];
    const source = flow ? (board.flows && board.flows[mapBy]) || [] : board.map;
    const sizeOf = (it) => (flow ? Math.abs(it.net) : it[mapBy] || 0);
    const groups = source.map((g) => ({ ...g, items: g.items.map((it) => ({ ...it, size: sizeOf(it) })).filter((it) => it.size > 0).sort((a, b) => b.size - a.size) }))
      .map((g) => ({ ...g, size: g.items.reduce((a, it) => a + it.size, 0) })).filter((g) => g.size > 0).sort((a, b) => b.size - a.size);
    const max = flow ? Math.max(...groups.flatMap((g) => g.items.map((it) => it.size)), 1) : 0;
    let html = "";
    squarify(groups, 0, 0, W, H).forEach((box0, i) => {
      const r = { x: box0.x + GAP, y: box0.y + GAP, w: box0.w - 2 * GAP, h: box0.h - 2 * GAP };
      const g = groups[i], head = r.h > 46 && r.w > 48 ? 16 : 0;
      if (head) html += `<${g.ticker ? `a href="${url(g.ticker)}" target="_blank" rel="noopener" title="Mở biểu đồ ngành ${esc(g.group)}"` : "div"} class="g" style="left:${r.x}px;top:${r.y}px;width:${r.w}px">${esc(g.group)}</${g.ticker ? "a" : "div"}>`;
      squarify(g.items, r.x, r.y + head, r.w, r.h - head).forEach((q, j) => {
        const it = g.items[j], small = Math.min(q.w / 3.2, q.h / 2);
        const size = Math.max(9, Math.min(small, 24)), sub = flow ? netText(it.net) : pct(it.pct);
        const text = q.w >= 27 && q.h >= 13 ? `<b style="font-size:${size}px">${esc(it.symbol)}</b>${q.h >= size * 2.3 && q.w >= 40 ? `<span style="font-size:${Math.max(9, size * .66)}px">${sub}</span>` : ""}` : "";
        html += `<a href="${url(it.ticker)}" target="_blank" rel="noopener" data-i="${i},${j}" aria-label="${esc(it.symbol)} ${sub}"
          style="left:${q.x}px;top:${q.y}px;width:${q.w}px;height:${q.h}px;background:${flow ? netColor(it.net, max) : tileColor(it)}">${text}</a>`;
      });
    });
    const empty = flow === "Tự doanh" ? "Chưa có số tự doanh từng mã." : flow ? "Chưa có số khối ngoại từng mã." : "Chưa có mã nào khớp lệnh.";
    box.innerHTML = html || `<p class="muted">${empty}</p>`;
    box._groups = groups;
  }
  /* Số ròng toàn thị trường trên đầu bản đồ: khối ngoại trong phiên, tự doanh phiên đã công bố. */
  function drawNet(f) {
    if (!f) { $("hm-map-net").innerHTML = ""; return; }
    const run = Math.abs(f.foreign_run) > 1 ? `${f.foreign_run > 0 ? "mua" : "bán"} ròng ${Math.abs(f.foreign_run)} phiên liền` : "";
    $("hm-map-net").innerHTML = `${isNum(f.foreign_net) ? `<span title="${esc(run || "Khối ngoại mua trừ bán, toàn thị trường")}">Ngoại ròng <b class="${cls(f.foreign_net)}">${sbn(f.foreign_net)}</b></span>` : ""}`
      + `${isNum(f.prop_net) ? `<span title="Tự doanh công ty chứng khoán, công bố sau phiên, gồm cả thỏa thuận">Tự doanh ${dm(f.prop_date)} <b class="${cls(f.prop_net)}">${sbn(f.prop_net)}</b></span>` : ""}`;
  }
  const tip = document.createElement("div");
  tip.className = "hm-tip"; tip.hidden = true; document.body.append(tip);
  function showTip(e, html) {
    tip.innerHTML = html;
    tip.hidden = false;
    tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px";
    tip.style.top = Math.min(e.clientY + 14, innerHeight - tip.offsetHeight - 8) + "px";
  }
  $("hm-map").addEventListener("pointermove", (e) => {
    const a = e.target.closest("a[data-i]");
    if (!a) { tip.hidden = true; return; }
    const [i, j] = a.dataset.i.split(","), g = $("hm-map")._groups[i], it = g.items[j];
    const more = isNum(it.net) ? `${mapBy === "prop" ? `Tự doanh phiên ${dm(board.flows.prop_date)}` : "Khối ngoại"} ${it.net > 0 ? "mua" : "bán"} ròng <b class="${cls(it.net)}">${bn(Math.abs(it.net))}</b>`
      : `Vốn hóa ${bn(it.cap)}<br>Khớp lệnh ${bn(it.match)}`;
    showTip(e, `<strong>${esc(it.symbol)}</strong> · ${esc(g.group)}<br>${esc(it.name || "")}<br>${n(it.price)} đ <span class="${it.tone}">${pct(it.pct)}</span><br>${more}`);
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
    // Gọn: hai cột mã + một dòng số; tổng các mã bằng đúng mức đổi của VN-Index (server chia phần lệch ước tính, services/home.py
    // impact), cùng một lần lấy số với dải số trên đầu trang. Không chia được (lệch quá lớn) thì báo.
    const how = m.fitted ? `Ước tính theo vốn hóa ra ${s(m.estimate, 2)} điểm; phần lệch ${s(m.actual - m.estimate, 2)} đã chia cho các mã theo độ lớn để tổng bằng mức đổi thật ${s(m.actual, 2)}`
      : `Ước tính theo vốn hóa: cộng mọi mã ra ${s(m.estimate, 2)}, chỉ số đổi thật ${s(m.actual, 2)} điểm`;
    $("hm-impact-sub").textContent = `điểm · VN-Index ${s(m.actual, 2)}`;
    $("hm-impact-sub").title = how;
    $("hm-impact").innerHTML = `<div class="hm-bars2">${side("Kéo tăng", m.up, "up")}${side("Kéo giảm", m.down, "down")}</div>
      <p class="hm-chips" title="${esc(how)}">
        <span>Nhóm Vin <b class="${cls(m.vin)}">${s(m.vin, 1)}</b></span><span>Không kể Vin <b class="${cls(m.ex_vin)}">${s(m.ex_vin, 1)}</b></span>
        <span>Tăng <b class="up">${s(m.total_up, 1)}</b></span><span>Giảm <b class="down">${s(m.total_down, 1)}</b></span></p>
      ${m.gap_ok ? "" : `<p class="hm-warn">Lệch ${n(m.gap, 2)} điểm so với chỉ số thật, chỉ nên xem tương đối.</p>`}`;
  }

  /* Biểu đồ ngành (thay bảng, người dùng yêu cầu 29/12/2026): mỗi ngành một cột ngang lệch hai bên vạch 0, xếp từ cao xuống thấp theo số đang chọn;
   * các số còn lại của ngành ở chú thích khi rê chuột hoặc chọn bằng bàn phím. */
  const SECTOR_MAIN = 0.5, SECTOR_MIN = 0.1; // % giá trị khớp: ngành nhỏ hơn thì ẩn sau nút "Xem đủ"; quá nhỏ thì % giá không nói lên gì
  const SECTOR_TEXT = { pct: (v) => pct(v), share: (v) => n(v, 1) + "%", share_change: (v) => s(v, 1) + " đ%", foreign: (v) => sbn(v) };
  let sectorRows = [];
  const sectorNote = (x) => [`Giá ${pct(x.pct)}`, `Tỷ trọng tiền ${n(x.share, 1)}%${isNum(x.share_change) ? ` (${s(x.share_change, 1)} điểm % so với TB20)` : ""}`,
    isNum(x.foreign) ? `Khối ngoại ${sbn(x.foreign)}` : "", `${x.up} mã tăng, ${x.down} mã giảm`, `Khớp nhiều nhất ${x.lead} (${x.lead_share}%)`].filter(Boolean);
  function drawSectors(d) {
    const enough = d.sectors.filter((x) => x.share >= SECTOR_MIN && isNum(x[sectorBy]));
    const main = enough.filter((x) => x.share >= SECTOR_MAIN);
    sectorRows = (sectorAll ? enough : main).sort((a, b) => b[sectorBy] - a[sectorBy]);
    if (!sectorRows.length) { $("hm-sectors").innerHTML = `<p class="muted">Chưa đủ số để so.</p>`; return; }
    const { zero, bars } = barScale(sectorRows.map((x) => x[sectorBy])), plain = sectorBy === "share", text = SECTOR_TEXT[sectorBy];
    $("hm-sectors").innerHTML = `<div class="hm-sbars${plain ? " plain" : ""}" style="--zero:${zero.toFixed(2)}%">${sectorRows.map((x, i) => {
      const v = x[sectorBy], b = bars[i], side = v < 0 ? `right:${(100 - b.left).toFixed(2)}%` : `left:${(b.left + b.width).toFixed(2)}%`;
      return `<${x.ticker ? `a href="${url(x.ticker)}" target="_blank" rel="noopener"` : "div"} class="hm-sbar" data-i="${i}" aria-label="${esc([x.group, ...sectorNote(x)].join(", "))}">
        <span class="g">${esc(x.group)}</span><span class="t"><i class="${plain ? "bg-share" : v < 0 ? "bg-down" : "bg-up"}" style="left:${b.left.toFixed(2)}%;width:${b.width.toFixed(2)}%"></i><b class="${plain ? "" : cls(v)}" style="${side}">${text(v)}</b></span></${x.ticker ? "a" : "div"}>`;
    }).join("")}</div>${enough.length > main.length ? `<button type="button" class="hm-more">${sectorAll ? "Thu gọn" : `Xem đủ ${enough.length} ngành`}</button>` : ""}`;
  }
  $("hm-sectors").addEventListener("pointermove", (e) => {
    const a = e.target.closest("[data-i]");
    if (!a) { tip.hidden = true; return; }
    const x = sectorRows[+a.dataset.i];
    showTip(e, `<strong>${esc(x.group)}</strong><br>${sectorNote(x).map(esc).join("<br>")}`);
  });
  $("hm-sectors").addEventListener("pointerleave", () => { tip.hidden = true; });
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

  /* ---------- Nặng đến đâu ---------- */
  block("depth", {
    fast: 60, path: () => "home/depth", targets: ["hm-depth"],
    render(d) {
      // Lần đầu 20 phiên cũ vừa tải xong ở khối này: hỏi lại bảng ngành để có cột so sánh.
      if (board && !board.compared && askedAgain++ < 2) boardBlock.load(); else if (!board) setTimeout(() => { if (board && !board.compared) boardBlock.load(); }, 5000);
      const w = d.drawdown, max = Math.max(...w.items.map((x) => -x.drop), w.force_drop + 6);
      const pos = (v) => (v / max) * 100;
      const move = ([a, b]) => `${a} mã${a === b ? ", bằng phiên trước" : ` (phiên trước ${b})`}`;
      const marks = `<u style="left:${pos(w.call_drop)}%"></u><u style="left:${pos(w.force_drop)}%"></u>`;
      const b = d.breadth, v = d.valuation;
      // Giải thích hai vạch, nguồn tự doanh: để ở chú thích khi rê chuột, không in thành dòng (người dùng yêu cầu gọn 28/12/2026)
      const why = "Ví dụ người vay 50%, mua đúng đỉnh, chỉ giữ một mã: gọi ký quỹ ở 40%, giải chấp ở 30%. Tỷ lệ thật tùy công ty chứng khoán và giá vốn.";
      $("hm-depth").innerHTML = `<div class="hm-drop"><h3>Giảm từ đỉnh 52 tuần · ${w.items.length}/${w.pool} mã thanh khoản lớn nhất HOSE</h3>
          <div class="hm-axis" title="${esc(why)}"><div><span style="left:${pos(w.call_drop)}%">−${n(w.call_drop)}%</span><span style="left:${pos(w.force_drop)}%">−${n(w.force_drop)}%</span></div></div>
          ${w.items.map((i) => `<a class="hm-bar" href="${url("HOSE:" + i.symbol)}" target="_blank" rel="noopener"><b>${esc(i.symbol)}</b><span class="t"><i class="bg-down" style="width:${pos(-i.drop)}%"></i>${marks}</span><span class="r">${n(i.drop, 1)}%</span></a>`).join("")}
          <p class="hm-chips" title="${esc(why)}"><span>Quá ${n(w.call_drop)}% <b>${move(w.call)}</b></span><span>Quá ${n(w.force_drop)}% <b>${move(w.force)}</b></span></p></div>
        <div class="hm-facts">
          <div class="hm-nets"><div><h3>Khối ngoại ròng, tỷ</h3>${netBars(d.foreign, d.live && d.session)}</div>
            <div><h3 title="Công bố sau phiên, tính cả thỏa thuận">Tự doanh ròng, tỷ</h3>${netBars(d.prop, "")}</div></div>
          <div><h3>Độ rộng HOSE, ${b.count} mã</h3><div class="hm-pairs"><div><b>${n(b.ma20)}%</b><span>trên MA20</span></div><div><b>${n(b.ma50)}%</b><span>trên MA50</span></div><div><b>${n(b.ma200)}%</b><span>trên MA200</span></div>
            <div><b class="up">${b.high}</b><span>lập đỉnh 52 tuần</span></div><div><b class="down">${b.low}</b><span>thủng đáy 52 tuần</span></div></div></div>
          <div><h3>Định giá</h3><div class="hm-pairs"><div><b>${n(v.pe, 1)}</b><span>P/E VN-Index</span></div><div><b>${n(v.pb, 2)}</b><span>P/B VN-Index</span></div></div></div>
        </div>`;
    },
  });

  /* Biểu đồ cột giá trị ròng theo phiên (người dùng yêu cầu 28/12/2026): mua ròng cột xanh lên trên, bán ròng cột đỏ quay xuống dưới
   * vạch 0. rows: [{date, net (đồng)}] cũ -> mới. liveDate: phiên đang chạy (cột đó là số tạm tính, vẽ nhạt hơn). */
  const BAR_W = 360, BAR_H = 150, BAR_TOP = 16, BAR_FOOT = 18;
  function netBars(rows, liveDate) {
    const xs = (rows || []).filter((r) => isNum(r.net));
    if (!xs.length) return `<p class="muted">Chưa có số.</p>`;
    const hi = Math.max(0, ...xs.map((r) => r.net)), lo = Math.max(0, ...xs.map((r) => -r.net)), span = hi + lo || 1;
    const plot = BAR_H - BAR_TOP - BAR_FOOT - 14, zero = BAR_TOP + (plot * hi) / span, step = BAR_W / xs.length, w = Math.min(26, step * 0.62);
    const label = (v) => n(v / 1e9, Math.abs(v) < 1e10 ? 1 : 0);
    const bars = xs.map((r, i) => {
      const h = Math.max(1, (Math.abs(r.net) / span) * plot), x = i * step + (step - w) / 2, up = r.net >= 0, y = up ? zero - h : zero;
      const temp = r.date === liveDate, tipText = `${dm(r.date)}: ${r.net >= 0 ? "mua" : "bán"} ròng ${bn(Math.abs(r.net))}${temp ? " (tạm tính)" : ""}`;
      return `<g><title>${esc(tipText)}</title><rect class="${up ? "up" : "down"}${temp ? " temp" : ""}" x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}" rx="2"/>`
        + `<text class="v" x="${(x + w / 2).toFixed(1)}" y="${(up ? y - 4 : y + h + 11).toFixed(1)}">${label(r.net)}</text>`
        + `<text class="d" x="${(x + w / 2).toFixed(1)}" y="${BAR_H - 4}">${dm(r.date)}</text></g>`;
    }).join("");
    return `<svg class="hm-netbars" viewBox="0 0 ${BAR_W} ${BAR_H}" role="img" aria-label="Giá trị ròng ${xs.length} phiên"><line x1="0" x2="${BAR_W}" y1="${zero.toFixed(1)}" y2="${zero.toFixed(1)}"/>${bars}</svg>`;
  }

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
