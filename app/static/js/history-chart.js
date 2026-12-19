/* Biểu đồ lịch sử giá (nến + khối lượng + chỉ báo) bằng TradingView Lightweight Charts v5.
 * Dữ liệu được lấy theo yêu cầu từ /api/history mỗi khi mở trang hoặc đổi khung thời gian.
 * Khung giây (1S, 5S, 15S, 30S) gom từ lệnh khớp DNSE, chỉ có với mã có giá realtime.
 * Khung 4 giờ, Tuần, Tháng (240, W, M): nguồn không có, gộp từ nến nhỏ hơn ngay tại đây (TA.group); nến cuối là kỳ đang chạy.
 * Chỉ báo: định nghĩa ở js/indicators/*.js, vẽ và cài đặt ở js/chart-indicators.js. Thanh công cụ vẽ: js/chart-drawings.js.
 * Đang toàn màn hình thì chọn mã khác là đổi tại chỗ (switchSymbol): tải trang mới sẽ làm trình duyệt thoát toàn màn hình. */

(function () {
  const LW = window.LightweightCharts;
  let { ticker } = window.APP;
  const $ = (id) => document.getElementById(id);

  const UP = "#26a69a";
  const DOWN = "#ef5350";
  const GRID = "#2a2e39";
  const VN_OFFSET = 7 * 3600; // nến phút/giờ là UTC; cộng 7h để trục thời gian hiện giờ Việt Nam
  const VISIBLE_BARS = 250; // số nến hiển thị ban đầu, kéo/zoom để xem xa hơn

  // wantRaw: lựa chọn của người dùng (nhớ lại khi quay về khung Ngày);
  // adjusted/adjustable: loại giá server THỰC SỰ trả về và có chuyển đổi được không.
  // provider: nguồn server thực sự dùng (khung giờ lấy từ DNSE, lỗi thì lùi về VNDirect).
  // loaded: khung của nến đang vẽ (null khi chưa có), để nến realtime không lọt vào khung khác
  // trong lúc đang tải lịch sử khung mới.
  // source: nến lấy từ server. Khung phải gộp (xem GROUPED) là nến nhỏ hơn, còn lại chính là candles.
  const state = { res: "D", loaded: null, source: [], candles: [], index: new Map(), wantRaw: false, adjusted: true, adjustable: false, provider: "VNDirect" };
  let seq = 0;
  let hover = null; // thời điểm dưới con trỏ (null = con trỏ ngoài biểu đồ)

  // Nến đang chạy từ DNSE (realtime.js). Chỉ mã sàn VN có key DNSE mới có.
  const REALTIME = typeof Realtime !== "undefined" && Realtime.enabled;
  let live = REALTIME && Realtime.supports(ticker); // đổi theo mã
  const LIVE_THROTTLE = 250; // ms: gom các lệnh khớp dồn dập, vẽ tối đa ~4 lần/giây
  const BACKFILL_EVERY = 30000; // ms: lấp nến thiếu (tải lại lịch sử) tối đa một lần mỗi 30 giây
  const LIVE_QUEUE_MAX = 5000; // nến realtime chờ vẽ tối đa (tab ẩn lâu: trình duyệt giãn nhịp hẹn giờ)
  const REDUCED_MOTION = matchMedia("(prefers-reduced-motion: reduce)").matches;

  const isSeconds = (res) => /^\d+S$/.test(res);
  // Khung nguồn không có → khung nến nhỏ hơn để gộp. 4 giờ gộp từ 1 giờ, không từ 30 phút: nến 30 phút của DNSE
  // (cả nến realtime cũng từ DNSE) mất gần hết buổi sáng ở phần lớn các phiên.
  const GROUPED = { "240": "60", W: "D", M: "D" };
  const isGrouped = (res) => res in GROUPED;
  const sourceRes = (res) => GROUPED[res] || res; // khung hỏi server và luồng realtime
  const isDaily = (res) => sourceRes(res) === "D"; // Ngày, Tuần, Tháng: không cộng giờ, chọn được giá gốc
  const NAMES = { "60": "1h", "240": "4h", D: "Ngày", W: "Tuần", M: "Tháng" };
  const resLabel = (res) => (NAMES[res] ? NAMES[res] : isSeconds(res) ? parseInt(res, 10) + "s" : res + "m");

  /* ---------- Khởi tạo biểu đồ ---------- */
  const chart = LW.createChart($("hist-chart"), {
    autoSize: true,
    layout: {
      background: { type: LW.ColorType.Solid, color: "#1e222d" },
      textColor: "#d1d4dc",
      panes: { separatorColor: GRID },
    },
    grid: { vertLines: { color: GRID }, horzLines: { color: GRID } },
    rightPriceScale: { borderColor: GRID, scaleMargins: { top: 0.08, bottom: 0.08 } },
    timeScale: { borderColor: GRID, timeVisible: false, secondsVisible: false, rightOffset: 5 },
    crosshair: { mode: LW.CrosshairMode.Normal },
    // Không đặt localization.priceFormatter: nó đè lên định dạng riêng của mọi series (trục Khối lượng
    // sẽ hiện 40.000.000 thay vì 40 M). Mỗi series tự định dạng số kiểu Việt Nam qua priceFormat.
    localization: { locale: "vi-VN" },
  });

  const candleSeries = chart.addSeries(LW.CandlestickSeries, {
    upColor: UP, downColor: DOWN, borderVisible: false, wickUpColor: UP, wickDownColor: DOWN,
    priceFormat: { type: "custom", formatter: (p) => fmt.num(p, 2), minMove: 0.01 },
  });

  // Chấm nhấp nháy ở giá cuối mỗi lần có lệnh khớp (như TradingView): một series đường chỉ có đúng
  // một điểm (nến cuối) nên không vẽ đường, chỉ có hiệu ứng; không tham gia co giãn thang giá.
  const pulse = REALTIME
    ? chart.addSeries(LW.LineSeries, {
        color: UP,
        lineWidth: 2,
        lastPriceAnimation: REDUCED_MOTION ? LW.LastPriceAnimationMode.Disabled : LW.LastPriceAnimationMode.OnDataUpdate,
        priceLineVisible: false,
        lastValueVisible: false,
        crosshairMarkerVisible: false,
        autoscaleInfoProvider: () => null,
      })
    : null;

  // Khối lượng là một chỉ báo (indicators/volume.js) ở pane riêng dưới cùng: ẩn, cài đặt, xóa được.

  /* ---------- Hiển thị ---------- */
  const legendEl = $("lg-main"); // dòng OHLC; chú thích chỉ báo do chart-indicators.js dựng
  const overlayEl = $("hist-overlay");
  const noteEl = $("hist-note");

  const NOTES = {
    adjusted:
      "Giá điều chỉnh theo cổ tức/thưởng/chia tách nên giá quá khứ thấp hơn giá giao dịch thực tế khi đó, " +
      "và có thể khác TradingView. Khối lượng khung Ngày được nhân theo cùng hệ số. Nguồn: VNDirect.",
    raw:
      "Giá gốc theo từng phiên (khớp bảng giá, sao kê). Có khoảng nhảy giá vào ngày giao dịch không hưởng quyền " +
      "nên SMA/RSI có thể bị méo. Khối lượng gồm khớp lệnh + thỏa thuận. Nguồn: VNDirect.",
    intraday:
      "Khung phút/giờ: giá điều chỉnh (nguồn không có bản gốc), hiển thị giờ Việt Nam.",
    index: "Chỉ số không có cổ tức/chia tách nên không cần điều chỉnh. Nguồn: VNDirect.",
    seconds:
      "Khung giây: gom từ từng lệnh khớp lô chẵn của phiên gần nhất, giá gốc, giờ Việt Nam; chỉ có nến ở những " +
      "giây có khớp lệnh. Nguồn: DNSE.",
  };

  /* Cập nhật nút Điều chỉnh/Gốc và ghi chú theo loại giá server vừa trả về. */
  function syncPriceMode() {
    document.querySelectorAll("#adj-group button").forEach((b) => {
      b.classList.toggle("active", (b.dataset.adj === "1") === state.adjusted);
      b.disabled = !state.adjustable;
      b.title = state.adjustable ? "" : "Chỉ chọn được ở khung Ngày, Tuần, Tháng của cổ phiếu/ETF";
    });
    const isIntraday = !isDaily(state.res);
    const period = resLabel(state.res).toLowerCase();
    noteEl.textContent = NOTES[
      isSeconds(state.res) ? "seconds"
        : isIntraday ? "intraday" : !state.adjustable && !state.adjusted ? "index" : state.adjusted ? "adjusted" : "raw"
    ] + (isIntraday && !isSeconds(state.res) ? ` Nguồn: ${state.provider}.` : "")
      + (state.res === "240" ? " Mỗi phiên hai nến 4h, sáng và chiều, gộp từ nến 1 giờ; nến cuối là buổi đang chạy."
      : isGrouped(state.res) ? ` Nến ${period} gộp từ nến ngày; nến cuối là ${period} đang chạy.` : "")
      + (live ? " Nến cuối chạy realtime theo lệnh khớp (DNSE)." : "");
  }

  function overlay(message, isError) {
    overlayEl.hidden = !message;
    overlayEl.textContent = message || "";
    overlayEl.classList.toggle("error", !!isError);
  }

  const timeOf = (c) => c.time + (isDaily(state.res) ? 0 : VN_OFFSET);

  /* i: nến dưới con trỏ (hoặc nến cuối); time: thời điểm dưới con trỏ, có thể là phiên tương lai
   * (Senkou của Ichimoku vẽ tới trước) nên chú thích chỉ báo tra theo time chứ không theo i. */
  function showLegend(i, time) {
    const c = state.candles[i];
    if (!c) { legendEl.innerHTML = ""; return; }
    const prev = state.candles[i - 1];
    const base = prev ? prev.close : c.open;
    const diff = c.close - base;
    const cls = changeClass(diff);
    const v = (n, k = "") => `<b class="${cls}"${k ? ` data-k="${k}"` : ""}>${fmt.num(n, 2)}</b>`;
    const tf = resLabel(state.res);
    const mode = state.adjustable ? (state.adjusted ? " · điều chỉnh" : " · gốc") : "";
    legendEl.innerHTML =
      `<span class="lg-name">${esc(ticker)} · ${tf}${mode}</span>` +
      ` O ${v(c.open)} H ${v(c.high)} L ${v(c.low)} C ${v(c.close, "c")}` +
      ` <span class="${cls}">${diff > 0 ? "+" : ""}${fmt.num(diff, 2)} (${fmt.pct((diff / base) * 100)})</span>` +
      (live && i === state.candles.length - 1 ? liveTag() : "");
    indicators.updateLegend(time !== undefined ? time : timeOf(c));
  }

  const showLastLegend = () => showLegend(state.candles.length - 1);

  // Nhãn "Realtime · khớp hh:mm:ss" cạnh nến cuối: giờ của lệnh khớp gần nhất (DNSE).
  function liveTag() {
    const q = Realtime.get(ticker);
    const at = q && isNum(q.time)
      ? " · khớp " + new Date(q.time).toLocaleTimeString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" })
      : "";
    return ` <span class="lg-live" title="Nến cuối chạy theo lệnh khớp realtime (DNSE)">Realtime${at}</span>`;
  }

  /* Vẽ lại chú thích ở chỗ con trỏ đang đứng (hoặc nến cuối) — dùng sau khi dữ liệu đổi. */
  function refreshLegend() {
    if (hover === null) return showLastLegend();
    const i = state.index.get(hover);
    showLegend(i !== undefined ? i : state.candles.length - 1, hover);
  }

  chart.subscribeCrosshairMove((param) => {
    hover = param.time !== undefined ? param.time : null;
    const i = param.time !== undefined ? state.index.get(param.time) : undefined;
    if (i !== undefined) showLegend(i, param.time);
    else if (param.time !== undefined) showLegend(state.candles.length - 1, param.time); // vùng tương lai
    else showLastLegend();
  });

  /* ---------- Chỉ báo ---------- */
  function fetchHistory(symbol, res) {
    const params = { resolution: sourceRes(res) };
    if (isDaily(res) && state.wantRaw) params.adjust = 0; // khung phút/giờ không có giá gốc nên không gửi
    return api("history/" + encodeURIComponent(symbol), params);
  }

  // Mã so sánh cho Correlation: cùng khung thời gian và loại giá với nến chính.
  async function loadSymbol(symbol, res) {
    const data = await fetchHistory(symbol, res);
    const candles = isGrouped(res) ? Indicators.TA.group(data.candles, res) : data.candles;
    const offset = isDaily(res) ? 0 : VN_OFFSET;
    return candles.map((c) => ({ ...c, time: c.time + offset }));
  }

  // Thêm chỉ báo bằng nút "ƒx Chỉ báo"; chỉnh / ẩn / xóa ở chú thích góc biểu đồ.
  // defaults: chỉ báo có sẵn khi người dùng chưa có lựa chọn đã lưu trong trình duyệt.
  const indicators = ChartIndicators.create({
    chart,
    LW,
    priceSeries: candleSeries,
    wrap: document.querySelector(".hist-wrap"),
    legendBox: $("lg-inds"),
    pickerButton: $("ind-picker-btn"),
    defaults: [
      { type: "volume" }, // chỉ báo mặc định (builtin): luôn có, ẩn được nhưng không xóa
      { type: "ma", base: { type: "SMA", period: 20 }, colors: { ma: "#f5a623" } },
      { type: "ma", base: { type: "SMA", period: 50 }, colors: { ma: "#2962ff" } },
    ],
    loadSymbol,
    onChange: refreshLegend,
  });

  // Hình vẽ tay (đường xu hướng, Fibonacci, thước đo...), nhớ riêng từng mã.
  const drawings = ChartDrawings.create({
    chart,
    series: candleSeries,
    wrap: document.querySelector(".hist-wrap"),
    surface: $("hist-chart"),
    body: $("hist-body"),
    bar: $("draw-bar"),
    toggle: $("draw-toggle"),
    ticker,
  });

  /* ---------- Thang giá: Tự động / Cố định ---------- */
  // Tự động: thang giá co giãn theo vùng đang xem. Cố định: thang giá đứng yên, kéo biểu đồ để xem
  // vùng khác theo cả chiều ngang lẫn chiều dọc. Kéo trục giá để co giãn tay cũng chuyển sang
  // Cố định (thư viện tự tắt autoScale); nhấp đúp trục giá để về Tự động.
  const SCALE_KEY = "stockboard.priceScale";
  const priceScale = () => chart.priceScale("right");
  let scaleMode = "auto";
  try {
    if (localStorage.getItem(SCALE_KEY) === "fixed") scaleMode = "fixed";
  } catch (_) { /* không có localStorage */ }

  function syncScaleButtons() {
    document.querySelectorAll("#scale-group [data-scale]").forEach((b) => {
      const on = b.dataset.scale === scaleMode;
      b.classList.toggle("active", on);
      b.setAttribute("aria-pressed", String(on));
    });
  }

  function rememberScaleMode(mode) {
    scaleMode = mode;
    try { localStorage.setItem(SCALE_KEY, mode); } catch (_) { /* bỏ qua */ }
    syncScaleButtons();
  }

  function setScaleMode(mode) {
    priceScale().applyOptions({ autoScale: mode === "auto" });
    rememberScaleMode(mode);
  }

  /* Vừa thang giá với vùng đang xem một lần; ở chế độ Cố định thì giữ nguyên sau đó. */
  function fitPrice() {
    priceScale().applyOptions({ autoScale: true });
    if (scaleMode !== "fixed") return;
    // Chờ thư viện vẽ xong một khung với autoScale rồi mới khóa lại.
    requestAnimationFrame(() =>
      requestAnimationFrame(() => { if (scaleMode === "fixed") priceScale().applyOptions({ autoScale: false }); })
    );
  }

  /* Về các phiên gần nhất (chừa chỗ cho phần chỉ báo vẽ tới trước như mây Ichimoku) và vừa thang giá. */
  function resetView() {
    const n = state.candles.length;
    chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, n - VISIBLE_BARS), to: n + indicators.futureBars() + 5 });
    fitPrice();
  }

  const syncFromChart = () => {
    const mode = priceScale().options().autoScale ? "auto" : "fixed";
    if (mode !== scaleMode) rememberScaleMode(mode);
  };
  ["pointerup", "dblclick"].forEach((ev) => $("hist-chart").addEventListener(ev, () => setTimeout(syncFromChart, 0)));
  priceScale().applyOptions({ autoScale: scaleMode === "auto" });
  syncScaleButtons();

  /* ---------- Dữ liệu ---------- */
  function clearAll() {
    state.loaded = null;
    state.source = state.candles = [];
    state.index = new Map();
    candleSeries.setData([]);
    if (pulse) pulse.setData([]);
    indicators.setData([], [], state.res);
    drawings.setData([], [], state.res);
    showLegend(-1);
  }

  /* Thay toàn bộ nến (lần tải đầu hoặc lấp nến thiếu) và tính lại chỉ báo. */
  function setCandles(source) {
    const candles = isGrouped(state.res) ? Indicators.TA.group(source, state.res) : source;
    state.loaded = state.res;
    state.source = source;
    state.candles = candles;
    state.index = new Map();
    const times = candles.map(timeOf);
    times.forEach((t, i) => state.index.set(t, i));
    candleSeries.setData(candles.map((c, i) => ({ time: times[i], open: c.open, high: c.high, low: c.low, close: c.close })));
    const last = candles[candles.length - 1];
    if (pulse) pulse.setData(last ? [{ time: timeOf(last), value: last.close }] : []);
    indicators.setData(candles, times, state.res);
    drawings.setData(candles, times, state.res);
  }

  function render(candles) {
    setCandles(candles);
    chart.applyOptions({ timeScale: { timeVisible: !isDaily(state.res), secondsVisible: isSeconds(state.res) } });
    resetView();
    showLastLegend();
    // Nến realtime có thể về trước khi lịch sử tải xong: áp ngay các nến đã nhận (cũ hơn lịch sử thì bỏ).
    const queued = liveQueue;
    liveQueue = [];
    mergeBars([...withPrev(liveBars.get(sourceRes(state.res))), ...queued]);
  }

  /* ---------- Realtime: nến cuối chạy theo lệnh khớp (DNSE) ---------- */
  const liveBars = new Map(); // khung -> nến đang chạy mới nhất đã nhận
  let liveQueue = []; // nến realtime của khung đang xem chờ vẽ, theo thứ tự nhận
  let liveTimer = 0;
  let replay = null; // nến realtime đã vẽ trong lúc đang lấp nến thiếu: ghép lại sau khi thay dữ liệu

  // Nến giây kèm `prev` (nến liền trước, đã đóng): ghép nó trước để không lỡ lệnh khớp cuối của nến đó.
  const withPrev = (b) => (!b ? [] : b.prev ? [b.prev, b] : [b]);

  function onLiveBar(b) {
    if (b.ticker !== ticker) return;
    liveBars.set(b.resolution, b);
    if (b.resolution !== sourceRes(state.res)) return;
    // Giữ mọi lần cập nhật (không chỉ cái mới nhất): khung giây có thể sang vài nến trong một nhịp vẽ.
    liveQueue.push(...withPrev(b));
    if (liveQueue.length > LIVE_QUEUE_MAX) liveQueue.splice(0, liveQueue.length - LIVE_QUEUE_MAX);
    if (state.loaded !== state.res || liveTimer) return;
    liveTimer = setTimeout(() => {
      liveTimer = 0;
      if (state.loaded !== state.res) return; // đang tải khung mới: render() sẽ ghép hàng đợi
      const queued = liveQueue;
      liveQueue = [];
      mergeBars(queued);
    }, LIVE_THROTTLE);
  }

  /* Ghép các nến đang chạy (theo thứ tự nhận) vào cuối dữ liệu: cùng mốc thì thay nến cuối, mốc mới thì
   * thêm nến, cũ hơn nến cuối thì bỏ. Chỉ báo tính lại một lần cho cả lượt.
   * Khung phải gộp (4 giờ, Tuần, Tháng): ghép vào nến nhỏ trước rồi gộp lại kỳ cuối, để đỉnh, đáy, khối lượng cả kỳ vẫn đúng. */
  function mergeBars(list) {
    const { candles, source } = state;
    const grouped = isGrouped(state.res);
    if (!candles.length || !list.length) return;
    if (replay) replay.push(...list);
    const prevClose = candles[candles.length - 1].close;
    let appended = false;
    let changed = false;
    let gap = false;
    for (const b of list) {
      const last = source[source.length - 1];
      if (b.time < last.time || ![b.open, b.high, b.low, b.close].every(isNum)) continue;
      const bar = { time: b.time, open: b.open, high: b.high, low: b.low, close: b.close };
      if (isNum(b.volume)) bar.volume = b.volume;
      if (b.time === last.time) {
        // Nến ngày của lịch sử gồm cả khớp thỏa thuận, DNSE chỉ tính khớp lệnh: giữ số lớn hơn
        // để cột khối lượng không bị tụt khi nến realtime đầu tiên về.
        if (isDaily(state.res) && isNum(last.volume) && isNum(bar.volume)) bar.volume = Math.max(last.volume, bar.volume);
        if (["open", "high", "low", "close", "volume"].every((k) => last[k] === (bar[k] ?? last[k]))) continue;
        source[source.length - 1] = { ...last, ...bar };
      } else {
        // Nến phút/giờ mới cách nến trước hơn một khung (mất kết nối, nguồn lịch sử trễ...): cần lấp.
        // Nến giây vốn chỉ có ở giây có khớp lệnh nên khoảng trống là bình thường.
        if (!isDaily(state.res) && !isSeconds(state.res) && b.time - last.time > Number(sourceRes(state.res)) * 60) gap = true;
        source.push(bar);
        if (!grouped) {
          state.index.set(timeOf(bar), candles.length - 1);
          appended = true;
        }
      }
      if (grouped) {
        const startOf = (c) => Indicators.TA.periodStart(c.time, state.res);
        const start = startOf(b);
        let from = source.length - 1;
        while (from > 0 && startOf(source[from - 1]) === start) from--;
        const period = Indicators.TA.group(source.slice(from), state.res)[0];
        if (candles[candles.length - 1].time === start) {
          candles[candles.length - 1] = period;
        } else {
          candles.push(period);
          state.index.set(timeOf(period), candles.length - 1);
          appended = true;
        }
      }
      const c = candles[candles.length - 1];
      candleSeries.update({ time: timeOf(c), open: c.open, high: c.high, low: c.low, close: c.close });
      changed = true;
    }
    if (!changed) return;
    const c = candles[candles.length - 1];
    const t = timeOf(c);
    const times = candles.map(timeOf);
    indicators.updateData(candles, times); // tính lại chỉ báo (SMA, RSI, khối lượng…), vẽ lại chú thích
    drawings.setData(candles, times, state.res);

    // Dấu hiệu có lệnh khớp: chấm nhấp nháy ở giá cuối (màu theo hướng giá), giá C trên chú thích nháy.
    const dir = c.close > prevClose ? 1 : c.close < prevClose ? -1 : 0;
    if (pulse) {
      if (dir) pulse.applyOptions({ color: dir > 0 ? UP : DOWN });
      if (appended) pulse.setData([{ time: t, value: c.close }]);
      pulse.update({ time: t, value: c.close });
    }
    if (dir && (hover === null || hover === t)) flashCell(legendEl.querySelector('[data-k="c"]'), dir);

    if (gap) backfill(); // tải lại lịch sử để lấp chỗ thiếu
  }

  /* Lấp nến thiếu: tải lại lịch sử khung đang xem rồi ghép nến realtime mới nhất, giữ nguyên vùng đang xem
   * (đang xem các nến mới nhất thì vẫn bám mép phải). Gọi khi có khoảng trống, khi luồng realtime nối lại
   * sau lúc mất kết nối, hoặc khi quay lại tab sau một lúc ẩn. */
  let backfillAt = 0;
  async function backfill() {
    const res = state.loaded;
    if (!res || res !== state.res || Date.now() - backfillAt < BACKFILL_EVERY) return;
    backfillAt = Date.now();
    const mine = seq;
    let data;
    replay = [];
    try {
      data = await fetchHistory(ticker, res);
    } catch (_) {
      replay = null;
      return; // lần sau thử lại
    }
    const drawn = replay || [];
    replay = null;
    if (mine !== seq || state.loaded !== res || !data.candles.length) return;
    const ts = chart.timeScale();
    const range = ts.getVisibleLogicalRange();
    const timeRange = ts.getVisibleRange();
    const oldLast = state.candles.length - 1;
    const followEdge = range && range.to >= oldLast;
    setCandles(data.candles);
    state.provider = data.source;
    syncPriceMode();
    // Nến realtime về trong lúc chờ lịch sử đã vẽ vào dữ liệu cũ: ghép lại vào dữ liệu mới.
    mergeBars([...drawn, ...withPrev(liveBars.get(sourceRes(res)))]);
    const newLast = state.candles.length - 1;
    if (followEdge) ts.setVisibleLogicalRange({ from: newLast - (oldLast - range.from), to: newLast + (range.to - oldLast) });
    else if (timeRange) ts.setVisibleRange(timeRange);
    refreshLegend();
  }

  if (REALTIME) {
    Realtime.onBar(onLiveBar);
    // Luồng realtime nối lại sau khi mất (rớt mạng, máy ngủ, server khởi động lại): lấp nến lỡ mất.
    let seenConnected = false;
    let lost = false;
    Realtime.onStatus((st) => {
      if (st === "connected") {
        if (lost) backfill();
        seenConnected = true;
        lost = false;
      } else if (seenConnected) {
        lost = true;
      }
    });
    // Quay lại tab sau hơn 1 phút ẩn (trình duyệt có thể đã ngắt/giảm nhịp luồng): lấp nến thiếu.
    let hiddenAt = 0;
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) hiddenAt = Date.now();
      else if (hiddenAt && Date.now() - hiddenAt > 60000) backfill();
    });
  }

  async function load(res) {
    const mine = ++seq;
    state.res = res;
    state.loaded = null; // nến realtime khung mới xếp hàng chờ, render() ghép sau khi có lịch sử
    liveQueue = [];
    if (live) Realtime.setBars(sourceRes(res)); // đổi khung: nhận nến realtime của khung mới
    document.querySelectorAll("#tf-group button").forEach((b) => b.classList.toggle("active", b.dataset.res === res));
    overlay("Đang tải lịch sử giá…");
    try {
      const data = await fetchHistory(ticker, res);
      if (mine !== seq) return; // bỏ kết quả cũ nếu người dùng đã đổi khung thời gian
      state.adjusted = data.adjusted;
      state.adjustable = data.adjustable;
      state.provider = data.source;
      // Nến ngày trả về loại giá: chỉ số = không điều chỉnh và không chuyển được (xem NOTES.index).
      if (isDaily(res)) showSecondButtons(data.adjusted || data.adjustable);
      syncPriceMode();
      if (!data.candles.length) {
        clearAll();
        return overlay("Không có dữ liệu cho khung thời gian này");
      }
      render(data.candles);
      overlay(null);
    } catch (e) {
      if (mine !== seq) return;
      if (isDaily(res)) showSecondButtons(true); // không biết loại mã: cứ hiện, server báo lỗi nếu là chỉ số
      clearAll();
      overlay(e.message, true);
    }
  }

  /* ---------- Điều khiển ---------- */
  // Nến giây gom từ lệnh khớp DNSE: chỉ cổ phiếu/ETF có giá realtime (chỉ số không có lệnh khớp).
  function showSecondButtons(isStock) {
    document.querySelectorAll("#tf-group button").forEach((b) => {
      if (isSeconds(b.dataset.res)) b.hidden = !(live && isStock);
    });
  }

  document.querySelectorAll("#tf-group button").forEach((b) =>
    b.addEventListener("click", () => { if (b.dataset.res !== state.res) load(b.dataset.res); })
  );

  document.querySelectorAll("#adj-group button").forEach((b) =>
    b.addEventListener("click", () => {
      const wantRaw = b.dataset.adj === "0";
      if (wantRaw === state.wantRaw || !isDaily(state.res)) return;
      state.wantRaw = wantRaw;
      load(state.res);
    })
  );

  // Chuyển sang Cố định giữ đúng thang giá đang thấy.
  document.querySelectorAll("#scale-group [data-scale]").forEach((b) =>
    b.addEventListener("click", () => setScaleMode(b.dataset.scale))
  );
  $("view-reset").addEventListener("click", resetView);

  /* ---------- Đổi mã tại chỗ ---------- */
  const tickerOf = (path) => decodeURIComponent(path.split("/symbol/")[1] || "").toUpperCase();

  /* Sang mã khác mà không tải lại trang, giữ khung thời gian, loại giá và chỉ báo đang xem. */
  function switchSymbol(next) {
    if (!next || next === ticker) return;
    ticker = window.APP.ticker = next;
    live = REALTIME && Realtime.supports(ticker);
    liveBars.clear();
    replay = null;
    clearAll(); // trước khi đổi hình vẽ: hình của mã mới không được nằm trên nến của mã cũ
    drawings.setSymbol(ticker);
    $("tv-link").href = "https://www.tradingview.com/chart/?symbol=" + encodeURIComponent(ticker);
    document.dispatchEvent(new CustomEvent("symbolchange", { detail: ticker })); // symbol.js: đầu trang, giá realtime
    load(state.res);
  }

  // Nút Lùi / Tiến của trình duyệt sau khi đã đổi mã tại chỗ.
  addEventListener("popstate", () => switchSymbol(tickerOf(location.pathname)));

  /* ---------- Toàn màn hình ---------- */
  // Lớp "full" phủ thẻ biểu đồ kín cửa sổ, rồi xin trình duyệt mở toàn màn hình. Trình duyệt không cho
  // (iPhone, trang nhúng) thì vẫn còn bản phủ kín cửa sổ.
  const card = document.querySelector(".hist-card");
  const fullBtn = $("full-btn");
  let backTo = 0; // vị trí cuộn trang trước khi mở: thẻ rời khỏi trang làm trang ngắn lại
  const isFull = () => card.classList.contains("full");

  // Thanh trên cùng nằm ngoài thẻ biểu đồ nên không hiện khi toàn màn hình: mang ô tìm mã vào thanh công cụ.
  const topbar = document.querySelector(".topbar");
  const searchBox = topbar.querySelector(".search");
  const searchHome = searchBox.nextSibling;

  searchBox.addEventListener("click", (e) => {
    const link = e.target.closest("a");
    if (!isFull() || !link || e.ctrlKey || e.metaKey || e.shiftKey) return;
    const next = tickerOf(link.pathname);
    if (!window.APP.historyExchanges.includes(next.split(":")[0])) return; // sàn nước ngoài dùng biểu đồ khác: mở trang như thường
    e.preventDefault();
    const input = searchBox.querySelector("input");
    input.value = "";
    input.blur();
    searchBox.querySelector("ul").hidden = true;
    if (next === ticker) return;
    history.pushState(null, "", link.href);
    switchSymbol(next);
  });

  function setFull(on) {
    if (on === isFull()) return;
    if (on) backTo = scrollY;
    card.classList.toggle("full", on);
    document.body.classList.toggle("chart-full", on);
    if (on) card.querySelector(".chart-toolbar").prepend(searchBox);
    else topbar.insertBefore(searchBox, searchHome);
    fullBtn.setAttribute("aria-pressed", String(on));
    fullBtn.querySelector(".label").textContent = on ? "Thu nhỏ" : "Toàn màn hình";
    indicators.setFull(on);
    if (!on) scrollTo(0, backTo);
  }

  fullBtn.addEventListener("click", () => {
    if (!isFull()) {
      setFull(true);
      if (card.requestFullscreen) card.requestFullscreen().catch(() => {}); // bị từ chối: giữ bản phủ kín cửa sổ
    } else if (document.fullscreenElement) {
      document.exitFullscreen(); // thoát hẳn rồi fullscreenchange mới thu nhỏ: sớm hơn thì trang chưa đủ dài để cuộn về chỗ cũ
    } else {
      setFull(false);
    }
  });
  // Thoát bằng Esc hay F11 cũng phải trả trang về như cũ.
  document.addEventListener("fullscreenchange", () => {
    if (document.fullscreenElement === card) {
      if (!isFull()) document.exitFullscreen(); // bấm Thu nhỏ trước khi trình duyệt kịp mở xong
      return;
    }
    setFull(false);
    scrollTo(0, backTo);
  });
  document.addEventListener("keydown", (e) => {
    const closing = document.fullscreenElement || document.querySelector("dialog[open]"); // trình duyệt tự lo Esc
    if (e.key === "Escape" && isFull() && !closing) setFull(false);
  });

  load("D");
})();
