/* Trang Lãi suất (kiểu investing): đồ thị đường lịch sử của một loại lãi suất (đường chính), nút tròn dấu cộng thêm tối
 * đa 3 đường so sánh, ô thông tin cơ bản, danh sách các loại lãi suất theo mục (bấm để đổi đường chính), thanh khoản OMO,
 * bảng lãi suất tiết kiệm các ngân hàng, lãi suất bình quân từng ngân hàng theo báo cáo tài chính quý.
 * Dữ liệu: /api/rates (danh sách, số mới nhất), /api/rates/history/<key> (lịch sử, thông tin cơ bản),
 * /api/rates/stream (SSE, số realtime của TradingView: dòng danh sách, điểm cuối của các đường đang vẽ),
 * /api/rates/curve/<kind>, /api/rates/omo, /api/rates/deposits, /api/rates/banks: services/rates.py. Số realtime có
 * chấm xanh lá (RT_DOT). Đầu trang: mục lục, Tổng quan (mức then chốt, chênh lệch), rồi đồ thị, đường cong lãi suất.
 * Realtime chạy thì số TradingView không cần làm mới; realtime lỗi thì danh sách tự làm mới mỗi APP.refreshInterval giây.
 * Số NHNN, HNX, ngân hàng (không realtime) tự làm mới mỗi APP.slowRefresh giây.
 * Trạng thái nằm trên URL: ?ma=<đường chính>&ss=<so sánh, cách nhau dấu phẩy>&kh=<khoảng thời gian>. */

(function () {
  "use strict";

  const LW = window.LightweightCharts;
  const DAY = 86400;
  // Màu theo ô (0 = đường chính, 1–3 = so sánh): 4 màu đầu bảng màu dataviz, đã chạy kiểm tra mù màu ngày 26/12/2026
  // trên nền #ffffff và #1e222d (cặp kề nhau ΔE ≥ 11). Nền sáng có 3 màu dưới 3:1 nên đường nào cũng có tên ở chú thích.
  // Màu đi theo đường: bỏ một đường so sánh thì các đường còn lại giữ màu.
  const PALETTE = {
    dark: ["#338ced", "#e76624", "#00a888", "#d28e05"],
    light: ["#257de0", "#f47230", "#00b894", "#f2a600"],
  };
  const RANGES = { "1T": 30, "3T": 91, "6T": 182, "1N": 365, "3N": 1096, "5N": 1826, "10N": 3652, ALL: 0 };  // ngày
  const DEFAULT_RANGE = "5N";
  const AXIS_FONT = 11;
  // Tab ẩn lâu hơn chừng này (ms) thì khi hiện lại tải lại lịch sử: luồng realtime chỉ gửi nến của ngày đang chạy, các
  // ngày ở giữa (ẩn qua đêm, qua cuối tuần) phải lấy lại. Server giữ lịch sử 300 giây (HISTORY_CACHE_TTL).
  const STALE_MS = 5 * 60 * 1000;
  const LIVE_LABELS = {
    connected: "Realtime", connecting: "Đang nối realtime…", idle: "Đang nối realtime…",
    error: "Realtime lỗi", offline: "Mất kết nối realtime",
  };
  // Cột thay đổi của danh sách so với gì, theo kiểu số liệu (KINDS của rates.py).
  // Chấm xanh lá sau tên số realtime (TradingView). Màu theo body[data-live] (setLive): chỉ xanh khi luồng đang nối.
  const RT_DOT = `<i class="ls-rt" title="Realtime: TradingView đẩy số ngay khi đổi" aria-label="realtime"></i>`;
  const VS = {
    bond: "phiên trước", daily: "phiên trước", auction: "phiên đấu thầu trước", monthly: "tháng trước",
    macro: "lần công bố trước", policy: "lần công bố trước",
  };

  const $ = (id) => document.getElementById(id);
  const el = {
    name: $("ls-name"), sub: $("ls-sub"), value: $("ls-value"), change: $("ls-change"), live: $("ls-live"),
    series: $("ls-series"), add: $("ls-add"), menu: $("ls-menu"), ranges: $("ls-ranges"),
    chart: $("ls-chart"), loading: $("ls-loading"), stats: $("ls-stats"), diff: $("ls-diff"),
    list: $("ls-list"), status: $("ls-status"),
    omoKpis: $("omo-kpis"), omoChart: $("omo-chart"), omoLegend: $("omo-legend"), omoRates: $("omo-rates"),
    omoStatus: $("omo-status"),
    depChannel: $("dep-channel"), depTable: $("dep-table"), depStatus: $("dep-status"), depCurve: $("dep-curve"),
    depMore: $("dep-more"), depWarn: $("dep-warn"), depSorted: $("dep-sorted"),
    bankTable: $("bank-table"), bankMore: $("bank-more"), bankStatus: $("bank-status"), bankVs: $("bank-vs"),
    ovRates: $("ov-rates"), ovSpreads: $("ov-spreads"), ovStatus: $("ov-status"),
    curveKind: $("curve-kind"), curveStatus: $("curve-status"), curveLegend: $("curve-legend"),
    curveChart: $("curve-chart"), curveTip: $("curve-tip"), curveTable: $("curve-table"),
  };

  const state = { main: null, compare: [], range: DEFAULT_RANGE };  // compare: [{key, slot}]
  let board = null;            // /api/rates
  const histories = new Map(); // key -> Promise<payload>
  const loaded = new Map();    // key -> payload đã tải xong
  const lines = new Map();     // key -> series của Lightweight Charts
  let seq = 0;
  let hoverT = null;           // ngày đang rê chuột trên đồ thị (null: không rê)
  // Hai nguồn lỗi riêng: danh sách tự làm mới thành công không được xóa lỗi tải lịch sử (đường vẫn đang thiếu).
  const errors = { list: "", history: "" };
  const report = () => showError(errors.history || errors.list);
  // Luồng realtime: trạng thái của server (status) hoặc của trình duyệt (offline: rớt kết nối tới server).
  let es = null;
  let esKeys = null;
  const live = { state: "idle", error: "" };
  let stamp = null;            // lần cuối nhận số (Date.now())
  let hiddenAt = null;

  /* ---------- Định dạng ---------- */
  const pct = (v, digits) => (isNum(v)
    ? v.toLocaleString("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits }) + "%" : "—");
  function bp(v) {  // dấu + khi tăng; làm tròn về 0 thì hiện "0", không hiện "-0"
    if (!isNum(v)) return "—";
    const r = Number(v.toFixed(1));
    return r === 0 ? "0" : (r > 0 ? "+" : "") + r.toLocaleString("vi-VN", { maximumFractionDigits: 1 });
  }
  const bpSpan = (v) => (isNum(v) ? `<span class="${changeClass(Number(v.toFixed(1)))}">${bp(v)} bp</span>` : "—");
  // Thời gian là 00:00 UTC của ngày: đọc theo UTC để không lệch ngày.
  const dateVN = (t) => (isNum(t) ? new Date(t * 1000).toLocaleDateString("vi-VN", { timeZone: "UTC" }) : "—");
  const clockVN = (ms) => new Date(ms).toLocaleTimeString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour12: false });
  // Số realtime có giờ của số cuối (giờ VN, có thể sang ngày sau ngày giao dịch: TPCP Mỹ đóng phiên lúc 5 giờ sáng VN);
  // không có thì ngày của điểm cuối.
  const asOf = (s) => (isNum(s.updated_at)
    ? `${clockVN(s.updated_at * 1000).slice(0, 5)} ${new Date(s.updated_at * 1000).toLocaleDateString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" })}`
    : dateVN(s.as_of));
  function flash(node, up) {  // nháy xanh/đỏ khi số đổi (lớp dùng chung của bảng giá)
    node.classList.remove("flash-up", "flash-down");
    void node.offsetWidth;  // chạy lại hiệu ứng khi số đổi liên tiếp
    node.classList.add(up ? "flash-up" : "flash-down");
  }
  const light = () => typeof Theme !== "undefined" && Theme.light;
  const colorOf = (slot) => PALETTE[light() ? "light" : "dark"][slot];
  const tvUrl = (ticker) => "https://www.tradingview.com/chart/?symbol=" + encodeURIComponent(ticker);
  const link = (src) => (src && src.url
    ? `<a class="ext" href="${esc(src.url)}" target="_blank" rel="noopener">${esc(src.name)}</a>` : esc((src && src.name) || ""));
  // Tỷ đồng: số lớn bỏ phần lẻ (12.102), số nhỏ giữ 2 số lẻ.
  const bn = (v) => (isNum(v)
    ? v.toLocaleString("vi-VN", { maximumFractionDigits: Math.abs(v) >= 100 ? 0 : 2 }) : "—");
  const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  function itemOf(key) {
    for (const g of board ? board.groups : []) {
      const it = g.items.find((x) => x.key === key);
      if (it) return it;
    }
    return null;
  }

  // Mức đang có hiệu lực tại t: điểm cuối có time <= t (như rates.value_at bên Python; đúng cả dạng bậc thang).
  function valueAt(points, t) {
    let lo = 0;
    let hi = points.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (points[mid].time <= t) lo = mid + 1; else hi = mid;
    }
    return lo ? points[lo - 1].value : null;
  }

  const keys = () => [state.main, ...state.compare.map((c) => c.key)];
  const slotOf = (key) => (key === state.main ? 0 : (state.compare.find((c) => c.key === key) || {}).slot);

  /* ---------- URL ---------- */
  function readUrl() {
    const p = new URLSearchParams(location.search);
    const valid = (k) => k && itemOf(k);
    const explicit = valid(p.get("ma"));
    state.main = explicit ? p.get("ma") : board.default.main;
    const wanted = explicit ? (p.get("ss") || "").split(",") : board.default.compare;
    state.compare = [];
    for (const k of wanted) {
      if (valid(k) && k !== state.main && !state.compare.some((c) => c.key === k) && state.compare.length < board.max_compare) {
        state.compare.push({ key: k, slot: state.compare.length + 1 });
      }
    }
    state.range = p.get("kh") in RANGES ? p.get("kh") : DEFAULT_RANGE;
  }

  function writeUrl() {
    const p = new URLSearchParams(location.search);
    p.set("ma", state.main);
    if (state.compare.length) p.set("ss", state.compare.map((c) => c.key).join(",")); else p.delete("ss");
    p.set("kh", state.range);
    history.replaceState(null, "", "?" + p);
  }

  /* ---------- Biểu đồ ---------- */
  function chartLook() {
    const c = Theme.chart;
    return {
      layout: { background: { type: LW.ColorType.Solid, color: c.background }, textColor: c.text, fontSize: AXIS_FONT },
      grid: { vertLines: { color: c.grid }, horzLines: { color: c.grid } },
      rightPriceScale: { borderColor: c.border, scaleMargins: { top: 0.1, bottom: 0.1 } },
      // minBarSpacing mặc định 0,5 px chỉ chứa ~1.700 mốc trên 850 px: 10 năm và "Tất cả" bị cắt. Trục có một mốc mỗi
      // ngày dương lịch (calendar bên dưới), FED từ 1971 là ~20.000 mốc: 0,02 px chứa được trên 850 px.
      timeScale: { borderColor: c.border, timeVisible: false, rightOffset: 3, minBarSpacing: 0.02 },
    };
  }

  const chart = LW.createChart(el.chart, {
    autoSize: true,
    ...chartLook(),
    crosshair: { mode: LW.CrosshairMode.Normal },
    localization: { locale: "vi-VN", dateFormat: "dd/MM/yyyy" },
  });

  // Lightweight Charts chia trục ngang đều theo MỐC, không theo thời gian: FED trước 1990 chỉ có số theo tháng nên 20 năm
  // bị ép hẹp hơn 2 năm số liệu ngày. Một series rỗng (whitespace) có đủ mỗi ngày dương lịch từ điểm đầu tới điểm cuối
  // của các đường đang vẽ làm trục đều theo ngày; mỗi đường vẫn nối các điểm của chính nó.
  // Thang giá riêng, ẩn ("calendar"): series này không được làm thang giá bên phải mất định dạng "4,50%".
  const calendar = chart.addSeries(LW.LineSeries, {
    priceScaleId: "calendar", lastValueVisible: false, priceLineVisible: false, crosshairMarkerVisible: false,
  });

  // Ngày đầu, ngày cuối của các đường đang vẽ (theo số liệu thật, chưa kéo dài).
  function span() {
    const all = [...lines.keys()].map((k) => loaded.get(k).points).filter((pts) => pts.length);
    if (!all.length) return null;
    return { first: Math.min(...all.map((pts) => pts[0].time)), last: Math.max(...all.map((pts) => pts[pts.length - 1].time)) };
  }

  // Đường bậc thang (số công bố theo kỳ) kéo mức đang có hiệu lực tới ngày cuối của đồ thị, như số hiện khi rê chuột
  // (valueAt): FED đổi lần cuối 09/12 vẫn là 4,25% ở ngày 25/12. Ngày số liệu thật ghi ở ô Thông tin ("Số liệu đến").
  function plotData(key, end) {
    const p = loaded.get(key);
    const pts = p.points;
    if (!p.step || !pts.length || !isNum(end) || end <= pts[pts.length - 1].time) return pts;
    return pts.concat({ time: end, value: pts[pts.length - 1].value });
  }

  function fillCalendar(range) {
    const days = [];
    if (range) for (let t = range.first; t <= range.last; t += DAY) days.push({ time: t });
    calendar.setData(days);
  }

  function addLine(key, payload) {
    const series = chart.addSeries(LW.LineSeries, {
      color: colorOf(slotOf(key)),
      lineWidth: 2,
      // Số công bố theo kỳ chỉ có điểm ở ngày công bố: bậc thang, mức giữ nguyên tới lần đổi sau.
      lineType: payload.step ? LW.LineType.WithSteps : LW.LineType.Simple,
      priceLineVisible: false,
      lastValueVisible: true,
      crosshairMarkerRadius: 4,
      priceFormat: { type: "custom", formatter: (v) => pct(v, 2), minMove: 0.001 },
    });
    return series;
  }

  function applyRange() {
    el.ranges.querySelectorAll("[data-range]").forEach((b) => b.classList.toggle("active", b.dataset.range === state.range));
    const ts = chart.timeScale();
    const days = RANGES[state.range];
    const range = span();
    // Dữ liệu ngắn hơn khoảng chọn (số NHNN mới lưu được vài tuần): vừa khung, không để khoảng trống bên trái.
    if (!days || !range || range.last - range.first <= days * DAY) { ts.fitContent(); return; }
    const to = range.last;
    try {
      ts.setVisibleRange({ from: to - days * DAY, to });
    } catch (_) {
      ts.fitContent();  // khoảng nằm ngoài dữ liệu
    }
  }

  function load(key) {
    if (!histories.has(key)) {
      const p = api(`rates/history/${encodeURIComponent(key)}`).then((d) => { loaded.set(key, d); return d; });
      p.catch(() => histories.delete(key));  // lỗi thì lần sau tải lại
      histories.set(key, p);
    }
    return histories.get(key);
  }

  // Vẽ lại theo state: tải lịch sử còn thiếu, bỏ đường thừa, thêm đường mới, tô màu theo ô.
  async function show() {
    const mine = ++seq;
    const want = keys();
    el.loading.hidden = false;
    renderHead();
    renderMenu();
    renderList();
    const results = await Promise.allSettled(want.map(load));
    if (mine !== seq) return;
    el.loading.hidden = true;

    for (const [k, s] of lines) {
      if (!want.includes(k)) { chart.removeSeries(s); lines.delete(k); }
    }
    const failed = [];
    want.forEach((k, i) => {
      if (results[i].status !== "fulfilled") { failed.push((itemOf(k) || { name: k }).name); return; }
      if (lines.has(k)) lines.get(k).applyOptions({ color: colorOf(slotOf(k)) });
      else lines.set(k, addLine(k, results[i].value));
    });
    const reason = results.find((r) => r.status === "rejected");
    errors.history = failed.length ? `Không tải được lịch sử ${failed.join(", ")}: ${reason.reason.message}` : "";
    report();

    redraw();
    applyRange();
    renderHead();
    renderLegend();
    updateValues(null);
    renderStats();
    renderDiff();
    openStream();
  }

  // Đặt lại dữ liệu mọi đường và trục ngày (không đổi khoảng đang xem).
  function redraw() {
    const range = span();
    for (const [k, s] of lines) s.setData(plotData(k, range && range.last));
    fillCalendar(range);
  }

  /* ---------- Đầu trang, chú thích, thông tin ---------- */
  function renderHead() {
    const p = loaded.get(state.main);
    const it = itemOf(state.main) || {};
    el.name.textContent = (p && p.name) || it.name || "Lãi suất";
    const ticker = (p && p.ticker) || it.ticker || "";
    const note = p && p.note ? `${esc(p.note)} · ` : "";
    // Mã TradingView: liên kết mở biểu đồ ở TradingView; số NHNN, HNX: liên kết trang nguồn (ghi nguồn theo CC BY 4.0).
    if (ticker) {
      el.sub.innerHTML = `${note}${esc(ticker)} · <a class="ext" href="${tvUrl(ticker)}" target="_blank" rel="noopener">Mở trên TradingView</a>`;
    } else {
      el.sub.innerHTML = p ? `${note}Nguồn: ${link(p.source)}` : "";
    }
    const s = p && p.stats;
    if (!s) {
      el.value.textContent = "—";
      el.change.innerHTML = "";
      return;
    }
    el.value.textContent = pct(s.value, p.digits);
    el.change.innerHTML = `${bpSpan(s.change_bp)} <span class="muted">${changeWhen(p, s)} · số liệu đến ${asOf(s)}</span>`;
  }

  // "so với gì" của thay đổi ở đầu trang: số theo phiên/tháng so với điểm trước; mức điều hành so với lần đổi gần nhất.
  function changeWhen(p, s) {
    if (p.prev_label) return "so với " + p.prev_label.toLowerCase();
    return s.changed_at ? `lần đổi gần nhất ${dateVN(s.changed_at)}` : `không đổi từ ${dateVN(s.first)}`;
  }

  // Chú thích dựng lại khi đổi đường; khi rê chuột chỉ đổi số (updateValues) để nút × không bị dựng lại dưới chuột.
  function renderLegend() {
    el.series.innerHTML = `<span class="ls-when muted" id="ls-when"></span>` + keys().filter((k) => lines.has(k)).map((k) => {
      const p = loaded.get(k);
      const remove = k === state.main ? ""
        : `<button type="button" class="ls-chip-x" data-remove="${esc(k)}" aria-label="Bỏ đường ${esc(p.name)}" title="Bỏ đường so sánh">×</button>`;
      return `<span class="ls-chip${k === state.main ? " main" : ""}" style="--c:${colorOf(slotOf(k))}">
        <i class="ls-sw${p.step ? " step" : ""}" aria-hidden="true"></i><span class="ls-chip-name">${esc(p.name)}${p.live ? RT_DOT : ""}</span>
        <span class="num ls-chip-val" data-val="${esc(k)}"></span>${remove}</span>`;
    }).join("");
  }

  function updateValues(t) {
    const when = $("ls-when");
    if (when) when.textContent = isNum(t) ? dateVN(t) : "Mới nhất";
    el.series.querySelectorAll("[data-val]").forEach((span) => {
      const p = loaded.get(span.dataset.val);
      if (!p) return;
      const v = isNum(t) ? valueAt(p.points, t) : p.stats && p.stats.value;
      span.textContent = pct(v, p.digits);
    });
  }

  chart.subscribeCrosshairMove((param) => {
    hoverT = param && isNum(param.time) ? param.time : null;
    updateValues(hoverT);
  });

  function renderStats() {
    const p = loaded.get(state.main);
    const s = p && p.stats;
    if (!s) {
      el.stats.innerHTML = `<div class="muted">Không có dữ liệu</div>`;
      return;
    }
    const d = p.digits;
    const span = (lo, hi) => (isNum(lo) && isNum(hi) ? `${pct(lo, d)} – ${pct(hi, d)}` : "—");
    const band = isNum(s.band_low) ? `<div class="desc">Biên độ ${pct(s.band_low, d)} – ${pct(s.value, d)}</div>` : "";
    const rows = [["Mức hiện tại", `<strong>${pct(s.value, d)}</strong>${band}`]];
    if (p.prev_label) {
      rows.push([p.prev_label, pct(s.prev, d)]);
      if (isNum(s.day_low)) rows.push(["Biên độ phiên", span(s.day_low, s.day_high)]);
    } else {
      rows.push(["Mức trước", pct(s.prev, d)],
        ["Lần đổi gần nhất", s.changed_at ? `${dateVN(s.changed_at)} · ${bpSpan(s.change_bp)}` : `Không đổi từ ${dateVN(s.first)}`]);
    }
    // Chưa đủ một năm dữ liệu (số NHNN lưu dần từ 12/2026): ghi rõ khoảng thật thay vì "52 tuần".
    const short = isNum(s.first) && s.first > s.as_of - 365 * DAY;
    rows.push(
      [short ? `Thấp – cao từ ${dateVN(s.first)}` : "Thấp – cao 52 tuần", span(s.low_52w, s.high_52w)],
      ["Thay đổi 1 tháng", bpSpan(s.m1_bp)],
      ["Thay đổi 1 năm", bpSpan(s.y1_bp)],
      ["Số liệu đến", asOf(s)],
      ["Nguồn", link(p.source)],
    );
    el.stats.innerHTML = rows.map(([k, v]) => `<div class="ls-stat"><dt>${k}</dt><dd>${v}</dd></div>`).join("");
  }

  // Chênh lệch đường chính − từng đường so sánh, theo số mới nhất của mỗi bên (ghi ngày vì hai bên có thể khác ngày).
  function renderDiff() {
    const m = loaded.get(state.main);
    const others = state.compare.filter((c) => lines.has(c.key)).map((c) => ({ key: c.key, p: loaded.get(c.key) }))
      .filter((o) => o.p.stats);
    if (!m || !m.stats || !lines.has(state.main) || !others.length) { el.diff.innerHTML = ""; return; }
    el.diff.innerHTML = `<h3 class="ls-info-h">Chênh lệch so với đường chính</h3>` + others.map(({ key, p }) => {
      const diff = (m.stats.value - p.stats.value) * 100;
      return `<div class="ls-diff-row">
        <span class="ls-diff-name"><i class="ls-sw" style="--c:${colorOf(slotOf(key))}" aria-hidden="true"></i>${esc(p.name)}</span>
        <strong class="num">${bpSpan(diff)}</strong>
        <div class="desc">${pct(m.stats.value, m.digits)} (${dateVN(m.stats.as_of)}) − ${pct(p.stats.value, p.digits)} (${dateVN(p.stats.as_of)})</div>
      </div>`;
    }).join("");
  }

  /* ---------- Nút thêm đường so sánh ---------- */
  function renderMenu() {
    const used = new Set(keys());
    const full = state.compare.length >= board.max_compare;
    el.add.disabled = full;
    el.add.title = full ? `Tối đa ${board.max_compare} đường so sánh` : "Thêm đường so sánh";
    el.menu.innerHTML = `<div class="ls-menu-h">Thêm đường so sánh</div>` + board.groups.map((g) =>
      `<div class="ls-menu-g">${esc(g.name)}</div>` + g.items.map((it) =>
        `<button type="button" class="ls-menu-i" data-add="${esc(it.key)}"${used.has(it.key) ? " disabled" : ""}>
          <span>${esc(it.name)}${it.live ? RT_DOT : ""}</span><span class="num muted">${pct(it.value, it.digits)}</span></button>`).join("")).join("");
  }

  function setMenu(open) {
    el.menu.hidden = !open;
    el.add.setAttribute("aria-expanded", String(open));
    if (open) {
      const first = el.menu.querySelector(".ls-menu-i:not([disabled])");
      if (first) first.focus();
    }
  }

  el.add.addEventListener("click", () => setMenu(el.menu.hidden));
  el.menu.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-add]");
    if (!btn || btn.disabled) return;
    const free = [1, 2, 3].find((s) => !state.compare.some((c) => c.slot === s));
    if (!free || state.compare.length >= board.max_compare) return;
    state.compare.push({ key: btn.dataset.add, slot: free });
    setMenu(false);
    writeUrl();
    show();
  });
  document.addEventListener("click", (e) => {
    if (!el.menu.hidden && !e.target.closest(".ls-add-wrap")) setMenu(false);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !el.menu.hidden) { setMenu(false); el.add.focus(); }
  });

  el.series.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-remove]");
    if (!btn) return;
    state.compare = state.compare.filter((c) => c.key !== btn.dataset.remove);
    writeUrl();
    show();
  });

  el.ranges.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-range]");
    if (!btn) return;
    state.range = btn.dataset.range;
    writeUrl();
    applyRange();
  });

  /* ---------- Danh sách ---------- */
  // Mỗi mục một khối: tên, mô tả, các dòng. Số không realtime ghi ngày của số dưới tên (số NHNN là của phiên trước).
  function renderList() {
    el.list.innerHTML = board.groups.map((g) => `<section class="ls-group">
      <h4 class="ls-group-h">${esc(g.name)}</h4><p class="ls-group-desc muted">${esc(g.desc || "")}</p>`
      + g.items.map((it) => {
        const slot = slotOf(it.key);
        const sw = isNum(slot) ? `<i class="ls-sw" style="--c:${colorOf(slot)}" aria-hidden="true"></i>` : `<i class="ls-sw none" aria-hidden="true"></i>`;
        const tip = `bp so với ${VS[it.kind] || "kỳ trước"}`;
        const date = !it.live && isNum(it.as_of) ? `<span class="ls-row-date muted">${dateVN(it.as_of)}</span>` : "";
        return `<button type="button" class="ls-row${it.key === state.main ? " active" : ""}" data-main="${esc(it.key)}" title="${esc(it.name)}: xem đồ thị">
          ${sw}<span class="ls-row-name"><span class="ls-row-label">${esc(it.name)}${it.live ? RT_DOT : ""}</span>${date}</span>
          <span class="num ls-row-val">${pct(it.value, it.digits)}</span>
          <span class="num ls-row-chg ${changeClass(it.change_bp)}" title="${tip}">${bp(it.change_bp)}</span></button>`;
      }).join("") + `</section>`).join("");
  }

  el.list.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-main]");
    if (!btn || btn.dataset.main === state.main) return;
    state.main = btn.dataset.main;
    state.compare = state.compare.filter((c) => c.key !== state.main);
    writeUrl();
    show();
    document.querySelector(".ls-main").scrollIntoView({ behavior: "smooth", block: "start" });
  });

  addEventListener("themechange", () => {
    chart.applyOptions(chartLook());
    for (const [k, s] of lines) s.applyOptions({ color: colorOf(slotOf(k)) });
    renderLegend();
    updateValues(null);
    renderDiff();
    if (board) renderList();
    omoChart.applyOptions(chartLook());
    if (omoData) omoBars.setData(omoPoints(omoData));
  });

  /* ---------- Realtime: /api/rates/stream ---------- */
  // Mở luồng cho các đường đang vẽ (sự kiện line chỉ gửi những đường này); đổi đường thì mở lại với danh sách mới.
  function openStream(force) {
    const want = keys().filter((k) => lines.has(k)).join(",");
    if (!force && es && want === esKeys) return;
    closeStream();
    esKeys = want;
    es = new EventSource("/api/rates/stream" + (want ? "?keys=" + encodeURIComponent(want) : ""));
    es.addEventListener("status", (e) => setLive(JSON.parse(e.data)));
    es.addEventListener("rate", (e) => onRate(JSON.parse(e.data)));
    es.addEventListener("line", (e) => onLine(JSON.parse(e.data)));
    // EventSource tự nối lại (retry 3 giây); server trả lỗi HTTP thì trạng thái CLOSED, không nối lại nữa.
    es.onerror = () => setLive({
      state: es && es.readyState === EventSource.CLOSED ? "error" : "offline",
      error: "Mất kết nối tới server",
    });
  }

  function closeStream() {
    if (es) es.close();
    es = null;
    esKeys = null;
  }

  function setLive(s) {
    live.state = s.state;
    live.error = s.error || "";
    const fallback = live.state !== "connected" ? ` · tạm tự làm mới mỗi ${window.APP.refreshInterval} giây` : "";
    el.live.hidden = false;
    el.live.dataset.state = live.state;
    document.body.dataset.live = live.state;
    el.live.textContent = LIVE_LABELS[live.state] || live.state;
    el.live.title = live.state === "connected" ? "TradingView đẩy số ngay khi đổi" : live.error + fallback;
    renderStatus();
  }

  function renderStatus() {
    const missing = board && board.missing.length ? ` · ${board.missing.length} loại chưa có số` : "";
    const at = stamp ? clockVN(stamp) : "—";
    const slow = ` · số NHNN, HNX, ngân hàng tự làm mới mỗi ${Math.round(window.APP.slowRefresh / 60)} phút`;
    el.status.textContent = live.state === "connected"
      ? `Realtime: số TradingView đổi là hiện ngay · nhận số lần cuối lúc ${at}${slow}${missing}`
      : `Làm mới lúc ${at} · realtime chưa chạy, tự làm mới mỗi ${window.APP.refreshInterval} giây${missing}`;
  }

  // Một dòng danh sách đổi số: sửa tại chỗ (không dựng lại danh sách và menu, để menu đang mở không mất tiêu điểm).
  function onRate(d) {
    const it = itemOf(d.key);
    if (!it) return;
    const old = it.value;
    it.value = d.value;
    it.change_bp = d.change_bp;
    stamp = Date.now();
    const row = el.list.querySelector(`[data-main="${CSS.escape(d.key)}"]`);
    if (row) {
      const val = row.querySelector(".ls-row-val");
      val.textContent = pct(it.value, it.digits);
      const chg = row.querySelector(".ls-row-chg");
      chg.className = `num ls-row-chg ${changeClass(it.change_bp)}`;
      chg.textContent = bp(it.change_bp);
      if (isNum(old) && isNum(it.value) && old !== it.value) flash(val, it.value > old);
    }
    const menuVal = el.menu.querySelector(`[data-add="${CSS.escape(d.key)}"] .num`);
    if (menuVal) menuVal.textContent = pct(it.value, it.digits);
    renderStatus();
    scheduleLive();
  }

  // Điểm cuối của một đường đang vẽ: cùng ngày thì thay, ngày mới thì nối thêm; thông tin cơ bản thay bằng bản server tính.
  function onLine(d) {
    const p = loaded.get(d.key);
    const s = lines.get(d.key);
    if (!p || !s || !d.point) return;
    const pts = p.points;
    const last = pts[pts.length - 1];
    const old = p.stats && p.stats.value;
    let changed = true;
    if (last && d.point.time === last.time) {
      changed = d.point.value !== last.value;
      pts[pts.length - 1] = d.point;
    } else if (!last || d.point.time > last.time) {
      pts.push(d.point);
    } else {
      return;  // cũ hơn lịch sử đang có
    }
    p.stats = d.stats;
    stamp = Date.now();
    if (changed) {
      // Đường thường: series.update thay điểm cuối. Đường bậc thang có điểm kéo dài tới cuối đồ thị (plotData), điểm
      // mới nằm trước điểm đó nên Lightweight Charts không cho update: đặt lại dữ liệu; ngày mới cũng vậy (trục ngày dài ra).
      if (!p.step && last && d.point.time === last.time) s.update(d.point);
      else redraw();
    }
    if (d.key === state.main) {
      renderHead();
      if (isNum(old) && isNum(p.stats && p.stats.value) && old !== p.stats.value) flash(el.value, p.stats.value > old);
      renderStats();
    }
    updateValues(hoverT);
    renderDiff();
    renderStatus();
  }

  async function loadList() {
    const first = !board;
    try {
      const fresh = await api("rates");
      // Realtime đang chạy: số TradingView trong danh sách đã mới hơn bản scanner (giữ trong bộ nhớ server), giữ lại.
      if (board && live.state === "connected") {
        for (const g of fresh.groups) {
          for (const it of g.items) {
            const old = it.live && itemOf(it.key);
            if (old && isNum(old.value)) { it.value = old.value; it.change_bp = old.change_bp; }
          }
        }
      }
      board = fresh;
      // Một nguồn lỗi (TradingView hoặc Dữ Liệu Kinh Tế): các mục còn lại vẫn hiện, báo rõ phần thiếu.
      errors.list = board.errors && board.errors.length ? `Một phần số liệu chưa tải được: ${board.errors.join("; ")}` : "";
      report();
      stamp = Date.now();
      if (first) {
        readUrl();
        writeUrl();
        show();
      } else {
        renderMenu();
        renderList();
      }
      renderStatus();
      renderOverview();
      renderCurve();
    } catch (err) {
      errors.list = `Không tải được danh sách lãi suất: ${err.message}`;
      report();
      el.status.textContent = board ? "Làm mới lỗi, đang hiện số liệu lần trước" : "";
    }
  }

  // Tab ẩn: đóng luồng (server đóng kết nối TradingView khi không còn ai xem). Hiện lại: mở lại, server gửi ngay số mới
  // nhất; ẩn lâu thì tải lại cả lịch sử.
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      hiddenAt = Date.now();
      closeStream();
      return;
    }
    if (!board) return;
    if (hiddenAt && Date.now() - hiddenAt > STALE_MS) {
      histories.clear();
      loaded.clear();
      for (const s of lines.values()) chart.removeSeries(s);
      lines.clear();
      loadList();
      show();
      loadOmo();
      loadDeposits();
    } else {
      openStream(true);
    }
    hiddenAt = null;
  });

  /* ---------- Thanh khoản OMO: /api/rates/omo ---------- */
  // Cột bơm/hút ròng mỗi phiên, một trục (tỷ đồng), gốc 0: dương (bơm) màu tăng, âm (hút) màu giảm; nhãn chữ ở chú
  // thích khi rê chuột nên không chỉ dựa vào màu.
  const omoChart = LW.createChart(el.omoChart, {
    autoSize: true,
    ...chartLook(),
    crosshair: { mode: LW.CrosshairMode.Normal },
    localization: { locale: "vi-VN", dateFormat: "dd/MM/yyyy" },
  });
  const omoBars = omoChart.addSeries(LW.HistogramSeries, {
    priceLineVisible: false,
    lastValueVisible: false,
    priceFormat: { type: "custom", formatter: bn, minMove: 0.01 },
  });
  let omoData = null;
  const flowWord = (v) => (!isNum(v) ? "" : v > 0 ? "Bơm ròng" : v < 0 ? "Hút ròng" : "Không bơm hút");

  function omoPoints(d) {
    const up = cssVar("--up");
    const down = cssVar("--down");
    return d.sessions.filter((s) => isNum(s.net)).map((s) => ({ time: s.time, value: s.net, color: s.net >= 0 ? up : down }));
  }

  function omoLegend(t) {
    const s = omoData && (omoData.sessions.find((x) => x.time === t) || omoData.sessions[omoData.sessions.length - 1]);
    if (!s) { el.omoLegend.textContent = ""; return; }
    el.omoLegend.innerHTML = `<strong>${dateVN(s.time)}</strong> · ${flowWord(s.net)} <span class="num">${bn(Math.abs(s.net))}</span>`
      + ` · trúng thầu mua <span class="num">${bn(s.injected)}</span> · đáo hạn <span class="num">${bn(s.matured)}</span>`;
  }
  omoChart.subscribeCrosshairMove((param) => omoLegend(param && isNum(param.time) ? param.time : null));

  function renderOmo(d) {
    omoData = d;
    const last = d.sessions[d.sessions.length - 1] || {};
    const kpi = (label, value, desc) => `<div class="ls-kpi"><div class="ls-kpi-l">${label}</div>
      <div class="ls-kpi-v num">${value}</div><div class="ls-kpi-d muted">${desc}</div></div>`;
    const flow = (v) => (isNum(v) ? `${bn(Math.abs(v))}` : "—");
    el.omoKpis.innerHTML = [
      kpi(`Phiên ${dateVN(last.time)}`, flow(last.net), flowWord(last.net) || "—"),
      ...Object.entries(d.sums).map(([n, v]) => kpi(`Cộng dồn ${n} phiên`, flow(v), flowWord(v) || "Chưa đủ phiên")),
      kpi("OMO đang lưu hành", bn(d.outstanding.omo), `NHNN đang cho vay · ${dateVN(d.outstanding.time)}`),
      kpi("Tín phiếu đang lưu hành", bn(d.outstanding.bills), "NHNN đang hút về"),
    ].join("");
    omoBars.setData(omoPoints(d));
    omoChart.timeScale().fitContent();
    omoLegend(null);
    el.omoRates.innerHTML = d.rates.length
      ? `<dl class="ls-stats">${d.rates.map((r) => `<div class="ls-stat"><dt>${r.tenor} ngày</dt>
          <dd><strong>${pct(r.value, 2)}</strong><div class="desc">phiên ${dateVN(r.time)}</div></dd></div>`).join("")}</dl>`
      : `<div class="muted">Không có số</div>`;
    el.omoStatus.innerHTML = `Số liệu đến ${dateVN(d.as_of)} · ${d.sessions.length} phiên · Nguồn: ${link(d.source)}`;
  }

  async function loadOmo() {
    try {
      renderOmo(await api("rates/omo"));
    } catch (err) {
      el.omoStatus.textContent = `Không tải được số OMO: ${err.message}`;
    }
  }

  /* ---------- Lãi suất tiết kiệm: /api/rates/deposits ----------
   * Trái: mỗi kỳ hạn một dòng, dải thấp–cao của các ngân hàng trên một trục % chung, chấm trung vị, hình thoi Big4;
   * bấm một kỳ hạn để xếp bảng phải theo kỳ hạn đó. Phải: từng ngân hàng, ô cao hơn trung vị của kỳ hạn có nền đậm dần
   * tới mức cao nhất (một màu, nhạt -> đậm), thu gọn còn DEP_TOP dòng đầu theo cách xếp đang chọn. */
  const DEP_TOP = 10;
  // sort: kỳ hạn (tháng, chuỗi), "name" hoặc "applied" (ngày áp dụng); all: đang mở đủ danh sách
  const dep = { data: null, channel: "online", sort: "12", asc: false, all: false };
  const rate2 = (v) => (isNum(v) ? v.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "—");
  const banksText = (names) => (names.length > 1 ? `${names[0]} +${names.length - 1}` : names[0] || "");

  function renderCurve(ch, tenors) {
    if (!tenors.length) {
      el.depCurve.innerHTML = `<tbody><tr><td class="empty">Không có số</td></tr></tbody>`;
      return;
    }
    // Trục chung: từ số nguyên dưới mức thấp nhất tới số nguyên trên mức cao nhất của mọi kỳ hạn, vạch mỗi 1%.
    const lo = Math.floor(Math.min(...tenors.map((t) => ch.summary[t].min)));
    const hi = Math.max(lo + 1, Math.ceil(Math.max(...tenors.map((t) => ch.summary[t].max))));
    const x = (v) => (((v - lo) / (hi - lo)) * 100).toFixed(2);
    const ticks = Array.from({ length: hi - lo + 1 }, (_, i) => lo + i);
    const grid = ticks.map((v) => `<i class="ls-rg-grid" style="left:${x(v)}%"></i>`).join("");
    const rows = tenors.map((t) => {
      const s = ch.summary[t];
      const tip = `${t} tháng, ${s.count} ngân hàng niêm yết: thấp nhất ${rate2(s.min)}% (${s.min_banks.join(", ")})`
        + ` · trung vị ${rate2(s.median)}%${isNum(s.big4) ? ` · Big4 ${rate2(s.big4)}%` : ""}`
        + ` · cao nhất ${rate2(s.max)}% (${s.max_banks.join(", ")}). Bấm để xếp bảng theo kỳ hạn này.`;
      const b4 = isNum(s.big4) ? `<i class="ls-rg-b4" style="left:${x(s.big4)}%"></i>` : "";
      return `<tr data-t="${t}" tabindex="0" title="${esc(tip)}"${dep.sort === t ? ' class="active"' : ""}>`
        + `<th scope="row">${t} tháng</th>`
        + `<td class="ls-rg-cell" aria-hidden="true"><div class="ls-rg-track">${grid}`
        + `<i class="ls-rg-bar" style="left:${x(s.min)}%;width:${(x(s.max) - x(s.min)).toFixed(2)}%"></i>`
        + `${b4}<i class="ls-rg-med" style="left:${x(s.median)}%"></i></div></td>`  // trung vị vẽ sau: sát Big4 thì nằm trên
        + `<td class="num">${rate2(s.big4)}</td><td class="num">${rate2(s.median)}</td>`
        + `<td class="num ls-rg-max"><strong>${rate2(s.max)}</strong><span class="muted">${esc(banksText(s.max_banks))}</span></td></tr>`;
    }).join("");
    const axis = ticks.map((v) => `<span style="left:${x(v)}%">${v}%</span>`).join("");
    el.depCurve.innerHTML = `<thead><tr><th scope="col">Kỳ hạn</th>`
      + `<th scope="col" class="ls-rg-cell"><span class="sr-only">Dải lãi suất các ngân hàng</span>`
      + `<div class="ls-rg-axis" aria-hidden="true">${axis}</div></th>`
      + `<th scope="col" class="num">Big4</th><th scope="col" class="num">Trung vị</th><th scope="col" class="num">Cao nhất</th>`
      + `</tr></thead><tbody>${rows}</tbody>`;
  }

  function renderBanks(ch, tenors) {
    const hasDate = ch.rows.some((r) => isNum(r.applied));
    if (dep.sort === "applied" && !hasDate) dep.sort = tenors.includes("12") ? "12" : tenors[0];
    const val = (r) => (dep.sort === "applied" ? r.applied : r.rates[dep.sort]);
    // Thiếu số luôn xếp cuối, dù xếp tăng hay giảm.
    const rows = ch.rows.slice().sort((a, b) => {
      if (dep.sort === "name") return (dep.asc ? 1 : -1) * a.name.localeCompare(b.name, "vi");
      const x = val(a);
      const y = val(b);
      if (!isNum(x) || !isNum(y)) return isNum(x) ? -1 : isNum(y) ? 1 : 0;
      return dep.asc ? x - y : y - x;
    });
    const shown = dep.all ? rows : rows.slice(0, DEP_TOP);
    const th = (key, label, num, span = "") => {
      const on = dep.sort === key;
      return `<th class="${num ? "num" : ""}${on ? ` sorted${dep.asc ? " asc" : ""}` : ""}" data-sort="${key}" scope="col"${span}`
        + ` aria-sort="${on ? (dep.asc ? "ascending" : "descending") : "none"}">${label}</th>`;
    };
    // Nền ô: 0 từ trung vị của kỳ hạn trở xuống, 1 ở mức cao nhất (CSS đổi thành độ đậm của một màu). Tính từ mức thấp
    // nhất thì 10 dòng đầu (ngân hàng lãi cao) gần như ô nào cũng đậm, không còn thấy ô nổi bật.
    const heat = (v, s) => (isNum(v) && s.max > s.median ? Math.min(1, Math.max(0, (v - s.median) / (s.max - s.median))) : 0);
    const head = `<thead><tr>${th("name", "Ngân hàng", false, ' rowspan="2"')}`
      + `<th class="ls-dep-span" colspan="${tenors.length}" scope="colgroup">Kỳ hạn (tháng)</th>`
      + `${hasDate ? th("applied", "Áp dụng từ", true, ' rowspan="2"') : ""}</tr>`
      + `<tr>${tenors.map((t) => th(t, t, true)).join("")}</tr></thead>`;
    const body = shown.map((r) => {
      const big4 = dep.data.big4.includes(r.code) ? `<span class="ls-tag">Big4</span>` : "";
      const cells = tenors.map((t) => {
        const v = r.rates[t];
        const s = ch.summary[t];
        return `<td class="num${isNum(v) && v === s.max ? " ls-top" : ""}" style="--h:${heat(v, s).toFixed(2)}">${rate2(v)}</td>`;
      }).join("");
      const date = hasDate ? `<td class="num muted ls-dep-date">${dateVN(r.applied)}</td>` : "";
      return `<tr><th scope="row"><span class="sym">${esc(r.name)}</span>${big4}</th>${cells}${date}</tr>`;
    }).join("");
    const cols = tenors.length + (hasDate ? 2 : 1);
    el.depTable.innerHTML = `${head}<tbody>${body || `<tr><td class="empty" colspan="${cols}">Không có số</td></tr>`}</tbody>`;
    el.depMore.hidden = rows.length <= DEP_TOP;
    el.depMore.textContent = dep.all ? "Thu gọn" : `Xem đủ ${rows.length} ngân hàng`;
    el.depMore.setAttribute("aria-expanded", String(dep.all));
    el.depSorted.textContent = dep.sort === "name" ? "· xếp theo tên"
      : dep.sort === "applied" ? `· ${dep.asc ? "lâu chưa đổi" : "mới đổi biểu lãi suất"} trước`
        : `· xếp theo kỳ hạn ${dep.sort} tháng, ${dep.asc ? "thấp" : "cao"} trước`;
  }

  function renderDeposits() {
    const d = dep.data;
    if (!d) return;
    // Kênh không có số (CafeF chỉ có tại quầy): tắt nút kênh đó, chuyển sang kênh còn lại.
    const empty = (c) => !(d.channels[c] && d.channels[c].rows.length);
    if (empty(dep.channel)) dep.channel = ["online", "counter"].find((c) => !empty(c)) || dep.channel;
    el.depChannel.querySelectorAll("[data-channel]").forEach((b) => {
      b.classList.toggle("active", b.dataset.channel === dep.channel);
      b.disabled = empty(b.dataset.channel);
      b.title = b.disabled ? `${d.source.name} không có số của kênh này` : "";
    });
    const ch = d.channels[dep.channel] || { rows: [], summary: {} };
    const tenors = d.tenors.map(String).filter((t) => ch.summary[t]);
    if (dep.sort !== "name" && dep.sort !== "applied" && !tenors.includes(dep.sort)) {
      dep.sort = tenors.includes("12") ? "12" : tenors[0];
    }
    renderCurve(ch, tenors);
    renderBanks(ch, tenors);
    el.depWarn.hidden = !d.fallback;
    el.depWarn.textContent = d.fallback ? `⚠ Nguồn dự phòng: ${d.fallback}` : "";
    el.depStatus.innerHTML = `${ch.rows.length} ngân hàng · ${link(d.source)} cập nhật ${dateVN(d.updated)}`;
    renderOverview();
  }

  async function loadDeposits() {
    try {
      dep.data = await api("rates/deposits");
      renderDeposits();
    } catch (err) {
      el.depStatus.textContent = `Không tải được lãi suất tiết kiệm: ${err.message}`;
    }
  }

  el.depChannel.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-channel]");
    if (!btn || btn.disabled) return;
    dep.channel = btn.dataset.channel;
    renderDeposits();
  });
  el.depTable.addEventListener("click", (e) => {
    const th = e.target.closest("th[data-sort]");
    if (!th) return;
    if (dep.sort === th.dataset.sort) dep.asc = !dep.asc;
    else { dep.sort = th.dataset.sort; dep.asc = dep.sort === "name"; }
    renderDeposits();
  });
  const pickTenor = (row) => {
    dep.sort = row.dataset.t;
    dep.asc = false;
    renderDeposits();
  };
  el.depCurve.addEventListener("click", (e) => {
    const row = e.target.closest("tr[data-t]");
    if (row) pickTenor(row);
  });
  el.depCurve.addEventListener("keydown", (e) => {
    const row = e.target.closest("tr[data-t]");
    if (!row || (e.key !== "Enter" && e.key !== " ")) return;
    e.preventDefault();
    pickTenor(row);
    el.depCurve.querySelector(`tr[data-t="${row.dataset.t}"]`)?.focus();
  });
  el.depMore.addEventListener("click", () => {
    dep.all = !dep.all;
    renderDeposits();
  });

  /* ---------- Lãi suất bình quân từng ngân hàng (báo cáo tài chính quý): /api/rates/banks ----------
   * Mỗi ngân hàng một dòng: dải từ chi phí vốn (vòng rỗng) tới lợi suất tài sản sinh lời (chấm đặc) trên một trục % chung,
   * độ dài dải là chênh lệch; rồi ba số kèm thay đổi so với quý trước (bp). Dòng đầu là toàn ngành. Thu gọn còn DEP_TOP
   * dòng theo cách xếp đang chọn. */
  const bank = { data: null, sort: "ci", asc: false, all: false };  // sort: "code", "ce", "ci", "nim"
  const BANK_COLS = [["ce", "Chi phí vốn"], ["ci", "Lợi suất TSSL"], ["nim", "NIM"]];

  function renderBankYields() {
    const d = bank.data;
    if (!d) return;
    const rows = d.rows.slice().sort((a, b) => {
      if (bank.sort === "code") return (bank.asc ? 1 : -1) * a.code.localeCompare(b.code);
      const x = a[bank.sort];
      const y = b[bank.sort];
      if (!isNum(x) || !isNum(y)) return isNum(x) ? -1 : isNum(y) ? 1 : 0;  // thiếu số luôn xếp cuối
      return bank.asc ? x - y : y - x;
    });
    const shown = bank.all ? rows : rows.slice(0, DEP_TOP);
    const vals = rows.concat(d.industry ? [d.industry] : []).flatMap((r) => [r.ce, r.ci]).filter(isNum);
    if (!vals.length) {
      el.bankTable.innerHTML = `<tbody><tr><td class="empty">Không có số</td></tr></tbody>`;
      el.bankMore.hidden = true;
      el.bankStatus.innerHTML = `Chưa có quý đủ số · ${link(d.source)}`;
      return;
    }
    // Trục chung: từ số nguyên dưới mức thấp nhất tới số nguyên trên mức cao nhất, vạch mỗi 1%.
    const lo = Math.floor(Math.min(...vals));
    const hi = Math.max(lo + 1, Math.ceil(Math.max(...vals)));
    const x = (v) => (((v - lo) / (hi - lo)) * 100).toFixed(2);
    const ticks = Array.from({ length: hi - lo + 1 }, (_, i) => lo + i);
    const grid = ticks.map((v) => `<i class="ls-rg-grid" style="left:${x(v)}%"></i>`).join("");
    const marks = (r) => (isNum(r.ce) && isNum(r.ci)
      ? `<i class="ls-rg-spread" style="left:${x(Math.min(r.ce, r.ci))}%;width:${Math.abs(x(r.ci) - x(r.ce)).toFixed(2)}%"></i>` : "")
      + (isNum(r.ce) ? `<i class="ls-rg-ce" style="left:${x(r.ce)}%"></i>` : "")
      + (isNum(r.ci) ? `<i class="ls-rg-ci" style="left:${x(r.ci)}%"></i>` : "");
    const tip = (name, r) => `${name}, ${d.period}: chi phí vốn ${rate2(r.ce)}% · lợi suất tài sản sinh lời ${rate2(r.ci)}%`
      + ` · NIM ${rate2(r.nim)}%${d.prev_period ? ` · so với ${d.prev_period}: ${bp(r.ce_bp)} / ${bp(r.ci_bp)} / ${bp(r.nim_bp)} bp` : ""}`;
    const line = (name, r, cls, tag) => `<tr${cls ? ` class="${cls}"` : ""} title="${esc(tip(name, r))}">`
      + `<th scope="row"><span class="sym">${esc(name)}</span>${tag}</th>`
      + `<td class="ls-rg-cell" aria-hidden="true"><div class="ls-rg-track">${grid}${marks(r)}</div></td>`
      + BANK_COLS.map(([k]) => `<td class="num">${rate2(r[k])}<span class="ls-d muted">${isNum(r[k + "_bp"]) ? bp(r[k + "_bp"]) : ""}</span></td>`).join("")
      + `</tr>`;
    const th = (key, label, num) => {
      const on = bank.sort === key;
      return `<th class="${num ? "num" : ""}${on ? ` sorted${bank.asc ? " asc" : ""}` : ""}" data-sort="${key}" scope="col"`
        + ` aria-sort="${on ? (bank.asc ? "ascending" : "descending") : "none"}">${label}</th>`;
    };
    const axis = ticks.map((v) => `<span style="left:${x(v)}%">${v}%</span>`).join("");
    const head = `<thead><tr>${th("code", "Ngân hàng", false)}`
      + `<th scope="col" class="ls-rg-cell"><span class="sr-only">Dải từ chi phí vốn tới lợi suất tài sản sinh lời</span>`
      + `<div class="ls-rg-axis" aria-hidden="true">${axis}</div></th>`
      + `${BANK_COLS.map(([k, label]) => th(k, label, true)).join("")}</tr></thead>`;
    const top = d.industry ? line(`Toàn ngành`, d.industry, "ls-bank-all", "") : "";
    const body = shown.map((r) => line(r.code, r, "", r.state ? `<span class="ls-tag">Nhà nước</span>` : "")).join("");
    el.bankTable.innerHTML = `${head}<tbody>${top}${body}</tbody>`;
    el.bankMore.hidden = rows.length <= DEP_TOP;
    el.bankMore.textContent = bank.all ? "Thu gọn" : `Xem đủ ${rows.length} ngân hàng`;
    el.bankMore.setAttribute("aria-expanded", String(bank.all));
    el.bankVs.textContent = d.prev_period ? `số nhỏ: thay đổi so với ${d.prev_period}, bp` : "";
    el.bankStatus.innerHTML = `${rows.length} ngân hàng · ${esc(d.period)} · ${link(d.source)}`;
  }

  async function loadBanks() {
    try {
      bank.data = await api("rates/banks");
      renderBankYields();
    } catch (err) {
      el.bankStatus.textContent = `Không tải được số báo cáo tài chính: ${err.message}`;
    }
  }

  el.bankTable.addEventListener("click", (e) => {
    const th = e.target.closest("th[data-sort]");
    if (!th) return;
    if (bank.sort === th.dataset.sort) bank.asc = !bank.asc;
    else { bank.sort = th.dataset.sort; bank.asc = bank.sort === "code"; }
    renderBankYields();
  });
  el.bankMore.addEventListener("click", () => {
    bank.all = !bank.all;
    renderBankYields();
  });

  /* ---------- Tổng quan: các mức then chốt và chênh lệch (đầu trang) ----------
   * Số lấy từ danh sách (board: số realtime đổi qua onRate) và bảng tiết kiệm. Bấm ô: đổi đồ thị chính; ô chênh lệch vẽ
   * cả hai đường (ô hành lang vẽ thêm sàn, trần) để thấy khoảng cách. Câu đọc nghĩa chỉ mô tả, không phải khuyến nghị. */
  const OV_RATES = ["vn-tai-cap-von", "omo-7", "lnh-qua-dem", "vn-10y", "deposit-12", "fed"];
  const OV_SPREADS = [
    { a: "lnh-qua-dem", b: "omo-7", label: "Liên NH qua đêm − OMO 7 ngày",
      read: (v) => (Math.abs(v) < 10 ? "Sát lãi suất OMO"
        : v > 0 ? "Vay qua đêm đắt hơn vay NHNN qua OMO: thanh khoản đang căng"
          : "Vay qua đêm rẻ hơn lãi suất OMO: thanh khoản đang dư") },
    { a: "vn-10y", b: "vn-2y", label: "Độ dốc TPCP 10 năm − 2 năm",
      read: (v) => (v >= 0 ? "Đường cong dốc lên: kỳ hạn dài lãi cao hơn" : "Đường cong đảo ngược: kỳ hạn ngắn lãi cao hơn") },
    { a: "vn-10y", b: "us-10y", label: "TPCP 10 năm Việt Nam − Mỹ",
      read: (v) => (v < 0 ? "Lợi suất VN thấp hơn Mỹ: thường đi cùng áp lực lên tỷ giá USD/VND" : "Lợi suất VN cao hơn Mỹ") },
  ];
  // Hành lang lãi suất liên ngân hàng: tái chiết khấu là sàn, cho vay qua đêm là trần (mô tả mục Điều hành NHNN).
  const OV_CORRIDOR = { key: "lnh-qua-dem", floor: "vn-tai-chiet-khau", ceil: "vn-cho-vay-qua-dem" };
  const bpText = (v) => `${bp(Math.round(v))} bp`;  // chênh lệch: số nguyên bp, cùng kiểu dấu với cột thay đổi
  // Ngày của số: số realtime (TradingView) không có as_of, giờ đi theo luồng; số khác ghi ngày của số.
  const ovWhen = (it) => (isNum(it.as_of) ? `Số liệu ${dateVN(it.as_of)}` : "Realtime");

  function ovRate(key) {
    if (key === "deposit-12") return ovDeposit();
    const it = itemOf(key);
    if (!it) return "";
    return `<button type="button" class="ls-ov" data-main="${esc(key)}">`
      + `<span class="ls-ov-l">${esc(it.name)}${it.live ? RT_DOT : ""}</span>`
      + `<span class="ls-ov-v">${pct(it.value, it.digits)}</span>`
      + `<span class="ls-ov-d">${bpSpan(it.change_bp)} <span class="muted">so với ${VS[it.kind] || "kỳ trước"}</span></span>`
      + `<span class="ls-ov-t muted">${ovWhen(it)}</span></button>`;
  }

  function ovDeposit() {
    const s = dep.data && dep.data.channels.counter && dep.data.channels.counter.summary["12"];
    const head = `<span class="ls-ov-l">Tiết kiệm 12 tháng</span>`;
    if (!s) return `<div class="ls-ov">${head}<span class="ls-ov-v">—</span><span class="ls-ov-t muted">Đang tải…</span></div>`;
    return `<button type="button" class="ls-ov" data-scroll="tiet-kiem">${head}`
      + `<span class="ls-ov-v">${pct(s.median, 2)}</span>`
      + `<span class="ls-ov-d muted">trung vị · Big4 ${pct(s.big4, 2)} · cao nhất ${pct(s.max, 2)}</span>`
      + `<span class="ls-ov-t muted">Tại quầy, ${s.count} ngân hàng · ${dateVN(dep.data.updated)}</span></button>`;
  }

  function ovSpread(sp) {
    const a = itemOf(sp.a);
    const b = itemOf(sp.b);
    if (!a || !b || !isNum(a.value) || !isNum(b.value)) return "";
    const v = (a.value - b.value) * 100;
    const asOf = [a, b].map((x) => x.as_of).filter(isNum);
    const live = a.live && b.live && !asOf.length;
    return `<button type="button" class="ls-ov" data-main="${esc(sp.a)}" data-compare="${esc(sp.b)}">`
      + `<span class="ls-ov-l">${esc(sp.label)}${live ? RT_DOT : ""}</span>`
      + `<span class="ls-ov-v">${bpText(v)}</span>`
      + `<span class="ls-ov-d">${esc(sp.read(v))}</span>`
      + `<span class="ls-ov-t muted">${pct(a.value, a.digits)} − ${pct(b.value, b.digits)}`
      + `${asOf.length ? ` · số liệu ${dateVN(Math.min(...asOf))}` : " · realtime"}</span></button>`;
  }

  function ovCorridor() {
    const on = itemOf(OV_CORRIDOR.key);
    const lo = itemOf(OV_CORRIDOR.floor);
    const hi = itemOf(OV_CORRIDOR.ceil);
    if (![on, lo, hi].every((x) => x && isNum(x.value)) || hi.value <= lo.value) return "";
    const pos = Math.min(100, Math.max(0, ((on.value - lo.value) / (hi.value - lo.value)) * 100));
    const read = on.value > hi.value ? `Vượt trần hành lang ${bpText((on.value - hi.value) * 100)}`
      : on.value < lo.value ? `Dưới sàn hành lang ${bpText((lo.value - on.value) * 100)}`
        : `Trong hành lang, cách trần ${bpText((hi.value - on.value) * 100).replace("+", "")}`;
    return `<button type="button" class="ls-ov" data-main="${esc(OV_CORRIDOR.key)}" data-compare="${esc(OV_CORRIDOR.floor)},${esc(OV_CORRIDOR.ceil)}">`
      + `<span class="ls-ov-l">Liên NH qua đêm trong hành lang</span>`
      + `<span class="ls-ov-v">${pct(on.value, on.digits)}</span>`
      + `<span class="ls-ov-band" aria-hidden="true"><i style="left:${pos.toFixed(1)}%"></i></span>`
      + `<span class="ls-ov-band-l muted"><span>sàn ${pct(lo.value, 2)}</span><span>trần ${pct(hi.value, 2)}</span></span>`
      + `<span class="ls-ov-d">${read}</span></button>`;
  }

  function renderOverview() {
    if (!board) return;
    el.ovRates.innerHTML = OV_RATES.map(ovRate).join("");
    el.ovSpreads.innerHTML = OV_SPREADS.map(ovSpread).join("") + ovCorridor();
    el.ovStatus.textContent = live.state === "connected" ? "Số có chấm xanh đổi ngay khi nguồn đổi" : "Realtime đang ngắt";
  }

  // Mở đồ thị chính từ ô tổng quan hoặc bảng đường cong. compare = null: giữ các đường so sánh đang có (như danh sách).
  function openChart(main, compare) {
    state.main = main;
    const keep = compare ? compare.map((key, i) => ({ key, slot: i + 1 })) : state.compare;
    state.compare = keep.filter((c) => c.key !== main && itemOf(c.key)).slice(0, board.max_compare);
    writeUrl();
    show();
    $("do-thi").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  for (const box of [el.ovRates, el.ovSpreads]) {
    box.addEventListener("click", (e) => {
      const btn = e.target.closest("button.ls-ov");
      if (!btn || !board) return;
      if (btn.dataset.scroll) { $(btn.dataset.scroll).scrollIntoView({ behavior: "smooth", block: "start" }); return; }
      openChart(btn.dataset.main, btn.dataset.compare ? btn.dataset.compare.split(",") : null);
    });
  }

  // Số realtime đến dồn dập (mỗi giây vài số): vẽ lại ô tổng quan và đường cong tối đa mỗi LIVE_REDRAW_MS.
  const LIVE_REDRAW_MS = 1000;
  let liveTimer = null;
  function scheduleLive() {
    if (liveTimer) return;
    liveTimer = setTimeout(() => {
      liveTimer = null;
      renderOverview();
      if (curve.kind === "tpcp") renderCurve();
    }, LIVE_REDRAW_MS);
  }

  /* ---------- Đường cong lãi suất: /api/rates/curve/<kind> ----------
   * SVG vẽ tay: trục ngang là kỳ hạn (không phải thời gian nên không dùng Lightweight Charts), các kỳ hạn cách đều. Mốc
   * "Mới nhất" đậm, có chấm; các mốc trước cùng một màu nhạt dần và nét đứt khác nhau (thứ tự thời gian, không dựa riêng
   * vào màu). Mức mới nhất lấy từ danh sách nên lợi suất TPCP đổi theo realtime. */
  const CV = { h: 280, top: 14, right: 16, bottom: 30, left: 52 };  // px
  const curve = { kind: "tpcp", data: {}, hover: null };

  const curveNow = (row) => { const it = itemOf(row.key); return it && isNum(it.value) ? it.value : row.now && row.now.value; };
  const curveVal = (row, sid) => (sid === "now" ? curveNow(row) : row[sid] && row[sid].value);
  // Bước vạch ngang: bước nhỏ nhất cho tối đa 6 vạch.
  const niceStep = (span) => [0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 5].find((st) => span / st <= 6) || 5;
  const stepDigits = (st) => (st >= 1 ? 0 : Number.isInteger(Math.round(st * 1000) / 100) ? 1 : 2);

  function curveLine(points) {  // ngắt đường ở kỳ hạn thiếu số
    let d = "";
    let pen = false;
    for (const p of points) {
      if (!p) { pen = false; continue; }
      d += `${pen ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`;
      pen = true;
    }
    return d;
  }

  function drawCurve() {
    const d = curve.data[curve.kind];
    if (!d) return;
    const snaps = d.snapshots;
    const vals = d.tenors.flatMap((r) => snaps.map((sn) => curveVal(r, sn.id))).filter(isNum);
    if (!vals.length) { el.curveChart.innerHTML = `<div class="empty muted">Không có số</div>`; return; }
    const w = Math.max(320, el.curveChart.clientWidth);
    let lo = Math.min(...vals);
    let hi = Math.max(...vals);
    const pad = Math.max((hi - lo) * 0.08, 0.05);
    const step = niceStep(hi - lo + 2 * pad);
    lo = Math.floor((lo - pad) / step) * step;
    hi = Math.ceil((hi + pad) / step) * step;
    const pw = w - CV.left - CV.right;
    const ph = CV.h - CV.top - CV.bottom;
    const n = d.tenors.length;
    const X = (i) => CV.left + (pw * (i + 0.5)) / n;
    const Y = (v) => CV.top + ph * (1 - (v - lo) / (hi - lo));
    const dg = stepDigits(step);
    let grid = "";
    for (let v = lo; v <= hi + step / 2; v += step) {
      grid += `<line class="cv-grid" x1="${CV.left}" x2="${w - CV.right}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}"/>`
        + `<text class="cv-ylab" x="${CV.left - 8}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end">`
        + `${v.toLocaleString("vi-VN", { minimumFractionDigits: dg, maximumFractionDigits: dg })}%</text>`;
    }
    const xlab = d.tenors.map((r, i) => `<text class="cv-xlab${curve.hover === i ? " on" : ""}" x="${X(i).toFixed(1)}" y="${CV.h - 9}" text-anchor="middle">${esc(r.label)}</text>`).join("");
    const lines = snaps.slice().reverse().map((sn) => {  // mốc cũ vẽ trước, "Mới nhất" nằm trên cùng
      const path = curveLine(d.tenors.map((r, i) => { const v = curveVal(r, sn.id); return isNum(v) ? [X(i), Y(v)] : null; }));
      return path ? `<path class="cv-line cv-${sn.id}" d="${path}"/>` : "";
    }).join("");
    const dots = d.tenors.map((r, i) => { const v = curveNow(r); return isNum(v) ? `<circle class="cv-dot" cx="${X(i).toFixed(1)}" cy="${Y(v).toFixed(1)}" r="4"/>` : ""; }).join("");
    const guide = curve.hover != null ? `<line class="cv-guide" x1="${X(curve.hover).toFixed(1)}" x2="${X(curve.hover).toFixed(1)}" y1="${CV.top}" y2="${CV.top + ph}"/>` : "";
    const hits = d.tenors.map((r, i) => `<rect class="cv-hit" data-i="${i}" x="${(X(i) - pw / n / 2).toFixed(1)}" y="0" width="${(pw / n).toFixed(1)}" height="${CV.h}"/>`).join("");
    el.curveChart.innerHTML = `<svg class="cv-svg" width="${w}" height="${CV.h}" role="img" aria-label="${esc(d.name)} theo kỳ hạn; số ở bảng bên cạnh">${grid}${xlab}${guide}${lines}${dots}${hits}</svg>`;
  }

  function curveTip(i) {
    const d = curve.data[curve.kind];
    const row = d && d.tenors[i];
    if (!row) { el.curveTip.hidden = true; return; }
    const now = curveNow(row);
    const lines = d.snapshots.map((sn) => {
      const v = curveVal(row, sn.id);
      const diff = sn.id !== "now" && isNum(v) && isNum(now) ? `<span class="muted">${bp((now - v) * 100)} bp</span>` : "<span></span>";
      return `<div class="cv-tip-row"><svg width="18" height="8" aria-hidden="true"><line class="cv-line cv-${sn.id}" x1="1" x2="17" y1="4" y2="4"/></svg>`
        + `<span>${esc(sn.label)}</span><strong>${pct(v, row.digits)}</strong>${diff}</div>`;
    }).join("");
    el.curveTip.innerHTML = `<div class="cv-tip-h">${esc(row.name)}${row.live ? RT_DOT : ""}</div>${lines}`;
    el.curveTip.hidden = false;
    const w = el.curveChart.clientWidth;
    const x = CV.left + ((w - CV.left - CV.right) * (i + 0.5)) / d.tenors.length;
    const tw = el.curveTip.offsetWidth;
    el.curveTip.style.left = `${Math.min(Math.max(0, x + 14 + tw > w ? x - tw - 14 : x + 14), Math.max(0, w - tw))}px`;
  }

  function renderCurveLegend() {
    const d = curve.data[curve.kind];
    el.curveLegend.innerHTML = d.snapshots.map((sn) => `<span class="cv-key"><svg width="22" height="8" aria-hidden="true">`
      + `<line class="cv-line cv-${sn.id}" x1="1" x2="21" y1="4" y2="4"/></svg>${esc(sn.label)}`
      + ` <span class="muted">${sn.id === "now" && curve.kind === "tpcp" ? "realtime" : dateVN(sn.time)}</span></span>`).join("");
  }

  function renderCurveTable() {
    const d = curve.data[curve.kind];
    const older = d.snapshots.filter((sn) => sn.id !== "now");
    const head = `<thead><tr><th scope="col">Kỳ hạn</th><th scope="col" class="num">Mới nhất</th>`
      + older.map((sn) => `<th scope="col" class="num" title="Thay đổi so với ${esc(sn.label)} (bp)">± ${esc(sn.label.replace(" trước", ""))}</th>`).join("")
      + `</tr></thead>`;
    const body = d.tenors.map((r) => {
      const now = curveNow(r);
      const cells = older.map((sn) => { const v = curveVal(r, sn.id); return `<td class="num">${isNum(v) && isNum(now) ? bpSpan((now - v) * 100) : "—"}</td>`; }).join("");
      return `<tr data-main="${esc(r.key)}" tabindex="0" title="Xem đồ thị ${esc(r.name)}"><th scope="row">${esc(r.label)}${r.live ? RT_DOT : ""}</th>`
        + `<td class="num"><strong>${pct(now, r.digits)}</strong></td>${cells}</tr>`;
    }).join("");
    el.curveTable.innerHTML = head + `<tbody>${body}</tbody>`;
  }

  function renderCurve() {
    const d = curve.data[curve.kind];
    el.curveKind.querySelectorAll("[data-kind]").forEach((b) => b.classList.toggle("active", b.dataset.kind === curve.kind));
    if (!d || !board) return;
    drawCurve();
    renderCurveLegend();
    renderCurveTable();
    if (curve.hover != null) curveTip(curve.hover);
    const miss = d.errors && d.errors.length ? ` · thiếu: ${d.errors.join("; ")}` : "";
    el.curveStatus.textContent = `${d.name} · số liệu đến ${dateVN(d.snapshots[0].time)}${miss}`;
  }

  async function loadCurve(kind) {
    try {
      curve.data[kind] = await api(`rates/curve/${kind}`);
      if (kind === curve.kind) renderCurve();
    } catch (err) {
      if (kind === curve.kind) el.curveStatus.textContent = `Không tải được đường cong: ${err.message}`;
    }
  }

  el.curveKind.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-kind]");
    if (!btn || btn.dataset.kind === curve.kind) return;
    curve.kind = btn.dataset.kind;
    curve.hover = null;
    el.curveTip.hidden = true;
    if (curve.data[curve.kind]) renderCurve();
    else { el.curveStatus.textContent = "Đang tải…"; loadCurve(curve.kind); }
  });
  el.curveChart.addEventListener("mousemove", (e) => {
    const hit = e.target.closest(".cv-hit");
    const i = hit ? Number(hit.dataset.i) : null;
    if (i === curve.hover) return;
    curve.hover = i;
    drawCurve();
    if (i == null) el.curveTip.hidden = true; else curveTip(i);
  });
  el.curveChart.addEventListener("mouseleave", () => {
    curve.hover = null;
    el.curveTip.hidden = true;
    drawCurve();
  });
  el.curveTable.addEventListener("click", (e) => {
    const row = e.target.closest("tr[data-main]");
    if (row && board) openChart(row.dataset.main, null);
  });
  el.curveTable.addEventListener("keydown", (e) => {
    const row = e.target.closest("tr[data-main]");
    if (row && board && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); openChart(row.dataset.main, null); }
  });
  new ResizeObserver(() => { if (curve.data[curve.kind]) drawCurve(); }).observe(el.curveChart);

  /* ---------- Mục lục: tô mục đang xem ----------
   * Mục đang xem = mục cuối cùng có đầu đã cuộn qua dưới mục lục. Dò theo vị trí (không dùng IntersectionObserver) vì các
   * ô phía trên cao lên sau khi tải số, làm mục đổi chỗ mà không có sự kiện cuộn. */
  const NAV_OFFSET = 140;  // px: thanh trên cùng 56 + mục lục ~45 + khoảng đệm
  const navLinks = [...document.querySelectorAll("#ls-nav a[href^='#']")];
  const navSecs = navLinks.map((a) => $(a.getAttribute("href").slice(1)));
  let navFrame = 0;
  function markNav() {
    navFrame = 0;
    let cur = 0;
    navSecs.forEach((sec, i) => { if (sec && sec.getBoundingClientRect().top <= NAV_OFFSET) cur = i; });
    navLinks.forEach((a, i) => { if (i === cur) a.setAttribute("aria-current", "location"); else a.removeAttribute("aria-current"); });
  }
  const queueNav = () => { if (!navFrame) navFrame = requestAnimationFrame(markNav); };
  window.addEventListener("scroll", queueNav, { passive: true });
  new ResizeObserver(queueNav).observe(document.body);

  loadList();
  loadCurve(curve.kind);
  loadOmo();
  loadDeposits();
  loadBanks();
  // Dự phòng: realtime không chạy (lỗi, đang nối lại) thì danh sách tự làm mới.
  setInterval(() => {
    if (!document.hidden && live.state !== "connected") loadList();
  }, window.APP.refreshInterval * 1000);
  // Số NHNN, HNX, ngân hàng: hỏi lại định kỳ kể cả khi realtime chạy (server giữ 5–15 phút, báo cáo quý 6 giờ); đường
  // không realtime đang vẽ tải lại để có điểm mới.
  setInterval(() => {
    if (document.hidden || !board) return;
    if (live.state === "connected") loadList();
    for (const k of keys()) {
      const p = loaded.get(k);
      if (p && !p.live) histories.delete(k);
    }
    if (keys().some((k) => !histories.has(k))) show();
    for (const kind of Object.keys(curve.data)) loadCurve(kind);
    loadOmo();
    loadDeposits();
    loadBanks();
  }, window.APP.slowRefresh * 1000);
})();
