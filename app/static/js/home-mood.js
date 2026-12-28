/* Trang chủ: tâm lý thị trường (PSY và Ulcer Index của 4 chỉ số, Ngắn hạn / Trung hạn) dạng thanh nhiệt, và biểu đồ dòng tiền cộng dồn
 * theo nhóm vốn hóa. Số liệu từ /api/home/mood và /api/home/flow (services/market_mood.py, công thức ở docs/tam-ly-va-dong-tien.md).
 * Phần đầu là hàm thuần, Node chạy test được; js/home-report.js dùng lại COLORS, TREND cho ảnh bản tin.
 * 28/12/2026 người dùng bỏ đồng hồ và các thành phần tham khảo (độ rộng, dòng tiền nhóm...): số không kiểm được, chỉ giữ PSY và Ulcer. */

const MoodCore = (() => {
  // Đỏ là tiêu cực, xanh là tích cực (người dùng chốt 28/12/2026, đảo màu của ảnh mẫu): trái Sợ hãi đỏ, giữa cam, phải Hưng phấn xanh.
  const COLORS = { fear: "#ef5350", neutral: "#f0a030", greed: "#26a69a" };
  const SHOW_WAS = 0.5; // điểm: phiên trước lệch ít hơn thế thì không vẽ vạch cũ (trùng chấm)
  const f1 = (x) => Math.round(x * 10) / 10;
  const ok = (v) => typeof v === "number" && Number.isFinite(v);

  function zoneOf(score, zones) {
    if (score === null || score === undefined) return null;
    return score <= zones[0] ? "fear" : score >= zones[1] ? "greed" : "neutral";
  }

  const TREND = { up: "▲", down: "▼", flat: "=" };

  /* Số phiên của một thành phần, đọc từ ghi chú server ("... trong 12 phiên gần nhất") -> 12; không có thì null. */
  function spanOf(note) {
    const m = /(\d+) phiên/.exec(note || "");
    return m ? +m[1] : null;
  }

  /* Thanh nhiệt 0–100: nền chuyển màu Sợ hãi -> Trung tính -> Hưng phấn (CSS .hm-heat), hai vạch mờ ở ngưỡng vùng (--a, --b),
   * gạch dọc nhạt ở điểm phiên trước, chấm tròn ở điểm nay. Không có điểm thì chỉ vẽ nền. */
  function heatBar(value, prev, zones) {
    const at = (v) => f1(Math.max(0, Math.min(100, v)));
    const ticks = `--a:${at(zones[0])}%;--b:${at(zones[1])}%`;
    if (!ok(value)) return `<span class="hm-heat none" style="${ticks}" role="img" aria-label="chưa có điểm"></span>`;
    const was = ok(prev) && Math.abs(prev - value) >= SHOW_WAS ? `<i class="was" style="left:${at(prev)}%"></i>` : "";
    return `<span class="hm-heat" style="${ticks}" role="img" aria-label="điểm ${f1(value)}${ok(prev) ? ", phiên trước " + f1(prev) : ""}">`
      + `${was}<i class="dot z-${zoneOf(value, zones)}" style="left:${at(value)}%"></i></span>`;
  }

  /* "2026-06-22" -> "22-06-2026" (cách ghi ngày trong ảnh mẫu). */
  const dmy = (iso) => (iso ? iso.split("-").reverse().join("-") : "");

  return { COLORS, TREND, zoneOf, spanOf, heatBar, dmy };
})();
if (typeof module !== "undefined") module.exports = MoodCore;

if (typeof document !== "undefined" && document.getElementById("hm-mood")) (function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const n = (v, d = 0) => (isNum(v) ? v.toLocaleString("vi-VN", { minimumFractionDigits: d, maximumFractionDigits: d }).replace("-", "−") : "—");
  const s = (v, d = 0) => (isNum(v) ? (v > 0 ? "+" : "") + n(v, d) : "—");
  const reveal = (id) => { if (window.HomeReveal) window.HomeReveal([id]); }; // hiện dần lần đầu, như các khối của home.js
  const SERIES = { VN30: "#f5a623", BLUECHIP: "#2962ff", MIDCAP: "#26a69a", SMALLCAP: "#ab47bc" };
  const FRAME_KEY = "stockboard.moodFrame";
  const BUSY_RETRY = 15; // giây: lần đầu server đang tính lịch sử (503) thì hỏi lại sớm
  const shared = (window.HomeMood = { mood: null, flow: null }); // ảnh bản tin (home-report.js) đọc số đã tải

  function trading() {
    const p = new Date(new Date().toLocaleString("en-US", { timeZone: "Asia/Ho_Chi_Minh" }));
    const m = p.getHours() * 60 + p.getMinutes();
    return p.getDay() % 6 !== 0 && m >= 525 && m < 930;
  }

  /* Tải định kỳ: trong giờ giao dịch `fast` giây, ngoài giờ 10 phút; 503 (đang tính lần đầu) thì 15 giây; tab ẩn thì chờ. */
  /* name: tên chấm trạng thái trên đầu ô (window.HomeStatus của home.js: xanh lá / vàng / đỏ). */
  const dot = (name, state, note) => { if (window.HomeStatus) window.HomeStatus(name, state, note); };
  function loader(name, path, fast, render, box) {
    const b = { timer: 0, seq: 0, due: false, data: null };
    b.load = async () => {
      clearTimeout(b.timer);
      const seq = ++b.seq, from = path();
      let wait = trading() ? fast : 600;
      try {
        const data = await api(from);
        if (seq !== b.seq) return;
        b.data = data;
        render(data);
        if (window.HomeDot) dot(name, data && data.stale ? "warn" : "ok", window.HomeDot.okNote(wait, data));
      } catch (e) {
        if (seq !== b.seq) return;
        if (window.HomeDot) dot(name, e.status === 503 ? "warn" : window.HomeDot.errState(e), e.status === 503 ? "Đang tính lần đầu" : window.HomeDot.errNote(e));
        if (e.status === 503) wait = BUSY_RETRY;
        if (!b.data || e.status === 503 || e.status === 400) box().innerHTML = `<p class="${e.status === 503 ? "hm-wait" : "hm-err"}">${esc(e.message)}</p>`;
      }
      b.timer = setTimeout(() => { if (document.hidden) b.due = true; else b.load(); }, wait * 1000);
    };
    document.addEventListener("visibilitychange", () => { if (!document.hidden && b.due) { b.due = false; b.load(); } });
    b.load();
    return b;
  }

  /* ---------- Tâm lý: thanh nhiệt PSY, Ulcer ---------- */
  const SHOWN = ["psy", "ulcer"]; // hai thành phần có trọng số; phần "tham khảo" không hiện (người dùng bỏ 28/12/2026)
  const STEP = 0.5; // điểm: đổi ít hơn thì không ghi mũi tên
  let frame = "short";
  try { if (localStorage.getItem(FRAME_KEY) === "mid") frame = "mid"; } catch (_) { /* không đọc được thì dùng mặc định */ }
  for (const x of $("hm-mood-frame").children) x.classList.toggle("active", x.dataset.frame === frame);

  function heatCell(p, zones) {
    if (!p) return `<div class="hm-hv"><span class="hm-heat none"></span><b class="muted">—</b><small></small></div>`;
    const delta = isNum(p.value) && isNum(p.prev) ? p.value - p.prev : null;
    const move = delta === null || Math.abs(delta) < STEP ? "" : `<span class="${delta > 0 ? "up" : "down"}">${MoodCore.TREND[delta > 0 ? "up" : "down"]}${n(Math.abs(delta), 0)}</span>`;
    return `<div class="hm-hv" title="${esc(p.label)}: ${n(p.value, 1)}${isNum(p.prev) ? `, phiên trước ${n(p.prev, 1)}` : ""}">${MoodCore.heatBar(p.value, p.prev, zones)}
      <b class="z-${MoodCore.zoneOf(p.value, zones) || "none"}">${n(p.value, 0)}</b><small>${move}</small></div>`;
  }

  function drawMood(d) {
    shared.mood = d;
    const f = d.frames[frame], zones = f.zones;
    const partOf = (g, key) => (g.parts || []).find((p) => p.key === key);
    // Không in dòng tên cột "PSY 12 phiên / Ulcer 10 phiên" (người dùng ẩn 28/12/2026): tên chỉ báo ở chú thích khi rê chuột.
    const rows = f.gauges.map((g) => `<b class="g" title="${esc(g.note || "")}">${esc(g.label)}</b>${SHOWN.map((key) => heatCell(partOf(g, key), zones)).join("")}`).join("");
    const names = d.zone_names;
    $("hm-mood").innerHTML = `<div class="hm-heat-grid">${rows}</div>
      <div class="hm-heat-legend"><span><i class="z-fear"></i>${esc(names.fear)} ≤${n(zones[0])}</span><span><i class="z-neutral"></i>${esc(names.neutral)}</span>
        <span><i class="z-greed"></i>${esc(names.greed)} ≥${n(zones[1])}</span><span class="was"><i></i>phiên trước</span></div>`;
    const live = d.live && d.live.live ? " · tạm tính" : d.live && d.live.skipped ? ` · chưa có phiên ${MoodCore.dmy(d.live.session)}` : "";
    $("hm-mood-src").textContent = `Phiên ${MoodCore.dmy(d.session).slice(0, 5).replace("-", "/")}${live}`;
    $("hm-mood-src").title = "Điểm 0–100, công thức của StockBoard, không so được với trang khác; không phải tín hiệu mua bán.";
    reveal("hm-mood");
  }
  const moodBlock = loader("mood", () => "home/mood", 60, drawMood, () => $("hm-mood"));

  $("hm-mood-frame").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b || b.classList.contains("active")) return;
    frame = b.dataset.frame;
    for (const x of $("hm-mood-frame").children) x.classList.toggle("active", x === b);
    try { localStorage.setItem(FRAME_KEY, frame); } catch (_) { /* không nhớ được thì thôi */ }
    if (moodBlock.data) drawMood(moodBlock.data);
  });

  /* ---------- Dòng tiền ---------- */
  let span = "1Y", from = "", to = "", chart = null, lines = {}, flowData = null, drawnTheme = null;
  const flowPath = () => (from || to ? `home/flow?from=${from}&to=${to}` : `home/flow?range=${span}`);
  const tyFmt = (v) => n(v, 0);

  function legend(values) {
    $("hm-flow-legend").innerHTML = flowData.series.map((x) => `<span title="${esc(x.note)}"><i style="background:${SERIES[x.group]}"></i>${esc(x.label)}
      <b class="${values[x.group] > 0 ? "up" : values[x.group] < 0 ? "down" : ""}">${isNum(values[x.group]) ? s(values[x.group], 0) : "—"}</b></span>`).join("") + `<em>tỷ đồng</em>`;
  }
  const lastValues = () => Object.fromEntries(flowData.series.map((x) => [x.group, x.total]));

  function drawFlow(d) {
    flowData = shared.flow = d;
    if (!d.series.some((x) => x.points.length)) { $("hm-flow").innerHTML = `<p class="muted">Không có phiên nào trong khoảng này.</p>`; return; }
    $("hm-flow-from").value = d.from || "";
    $("hm-flow-to").value = d.to || "";
    $("hm-flow-from").min = $("hm-flow-to").min = d.first_day;
    const L = LightweightCharts, c = Theme.chart;
    if (!chart || drawnTheme !== Theme.light) {
      if (chart) chart.remove();
      $("hm-flow").innerHTML = "";
      chart = L.createChart($("hm-flow"), {
        autoSize: true, layout: { background: { color: c.background }, textColor: c.text, fontSize: 12 },
        grid: { vertLines: { visible: false }, horzLines: { color: c.grid } },
        rightPriceScale: { borderColor: c.border }, timeScale: { borderColor: c.border, fixLeftEdge: true, fixRightEdge: true },
        localization: { locale: "vi-VN" }, crosshair: { mode: 0 },
      });
      lines = {};
      for (const g of Object.keys(SERIES)) {
        lines[g] = chart.addSeries(L.LineSeries, { color: SERIES[g], lineWidth: 2, priceLineVisible: false, lastValueVisible: true,
          priceFormat: { type: "custom", formatter: tyFmt, minMove: 1 } });
      }
      chart.subscribeCrosshairMove((p) => {
        if (!flowData) return;
        if (!p || !p.time) { legend(lastValues()); return; }
        const v = {};
        for (const x of flowData.series) { const one = p.seriesData.get(lines[x.group]); v[x.group] = one ? one.value : null; }
        legend(v);
      });
      drawnTheme = Theme.light;
    }
    for (const x of d.series) if (lines[x.group]) lines[x.group].setData(x.points.map(([t, v]) => ({ time: t, value: v })));
    chart.timeScale().fitContent();
    legend(lastValues());
    // Dòng giải thích công thức người dùng bỏ 28/12/2026; chỉ còn cảnh báo khi số VN30 không đúng rổ
    const fall = d.info && d.info.vn30_fallback;
    $("hm-flow-warn").hidden = !fall;
    $("hm-flow-warn").textContent = fall ? "Chưa lấy được rổ VN30, đang dùng 30 mã HOSE vốn hóa lớn nhất." : "";
    reveal("hm-flow");
  }
  const flowBlock = loader("flow", flowPath, 120, drawFlow, () => $("hm-flow"));

  $("hm-flow-range").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    span = b.dataset.range; from = to = "";
    for (const x of $("hm-flow-range").children) x.classList.toggle("active", x === b);
    flowBlock.load();
  });
  for (const id of ["hm-flow-from", "hm-flow-to"]) $(id).addEventListener("change", () => {
    const a = $("hm-flow-from").value, z = $("hm-flow-to").value;
    if (!a || !z || a >= z) return;
    from = a; to = z;
    for (const x of $("hm-flow-range").children) x.classList.remove("active");
    flowBlock.load();
  });
  $("hm-flow-full").addEventListener("click", () => {
    const card = $("hm-flow").closest(".hm-card"), row = card.parentElement;
    const on = !row.classList.contains("hm-flow-wide");
    row.classList.toggle("hm-flow-wide", on);
    $("hm-flow-full").setAttribute("aria-pressed", on);
    $("hm-flow-full").title = on ? "Thu nhỏ" : "Phóng to";
  });
  addEventListener("themechange", () => { if (flowData) drawFlow(flowData); });
})();
