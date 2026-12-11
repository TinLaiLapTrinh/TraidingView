/* Biểu đồ lịch sử giá (nến + khối lượng + chỉ báo) bằng TradingView Lightweight Charts v5.
 * Dữ liệu được lấy theo yêu cầu từ /api/history mỗi khi mở trang hoặc đổi khung thời gian.
 * Chỉ báo: định nghĩa ở js/indicators/*.js, vẽ và cài đặt ở js/chart-indicators.js. */

(function () {
  const LW = window.LightweightCharts;
  const { ticker } = window.APP;
  const $ = (id) => document.getElementById(id);

  const UP = "#26a69a";
  const DOWN = "#ef5350";
  const GRID = "#2a2e39";
  const VN_OFFSET = 7 * 3600; // nến phút/giờ là UTC; cộng 7h để trục thời gian hiện giờ Việt Nam
  const VISIBLE_BARS = 250; // số nến hiển thị ban đầu, kéo/zoom để xem xa hơn

  // wantRaw: lựa chọn của người dùng (nhớ lại khi quay về khung Ngày);
  // adjusted/adjustable: loại giá server THỰC SỰ trả về và có chuyển đổi được không.
  const state = { res: "D", candles: [], index: new Map(), wantRaw: false, adjusted: true, adjustable: false };
  let seq = 0;

  /* ---------- Khởi tạo biểu đồ ---------- */
  const chart = LW.createChart($("hist-chart"), {
    autoSize: true,
    layout: {
      background: { type: LW.ColorType.Solid, color: "#1e222d" },
      textColor: "#d1d4dc",
      panes: { separatorColor: GRID },
    },
    grid: { vertLines: { color: GRID }, horzLines: { color: GRID } },
    rightPriceScale: { borderColor: GRID, scaleMargins: { top: 0.08, bottom: 0.25 } },
    timeScale: { borderColor: GRID, timeVisible: false, secondsVisible: false, rightOffset: 5 },
    crosshair: { mode: LW.CrosshairMode.Normal },
    localization: { locale: "vi-VN", priceFormatter: (p) => fmt.num(p, 2) },
  });

  const candleSeries = chart.addSeries(LW.CandlestickSeries, {
    upColor: UP, downColor: DOWN, borderVisible: false, wickUpColor: UP, wickDownColor: DOWN,
  });

  const volumeSeries = chart.addSeries(LW.HistogramSeries, {
    priceFormat: { type: "volume" },
    priceScaleId: "volume", // thang riêng, dồn xuống đáy biểu đồ
    lastValueVisible: false,
    priceLineVisible: false,
  });
  chart.priceScale("volume").applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });

  /* ---------- Hiển thị ---------- */
  const legendEl = $("hist-legend");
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
      "Khung phút/giờ: giá điều chỉnh (nguồn không có bản gốc), hiển thị giờ Việt Nam. Nguồn: VNDirect.",
    index: "Chỉ số không có cổ tức/chia tách nên không cần điều chỉnh. Nguồn: VNDirect.",
  };

  /* Cập nhật nút Điều chỉnh/Gốc và ghi chú theo loại giá server vừa trả về. */
  function syncPriceMode() {
    document.querySelectorAll("#adj-group button").forEach((b) => {
      b.classList.toggle("active", (b.dataset.adj === "1") === state.adjusted);
      b.disabled = !state.adjustable;
      b.title = state.adjustable ? "" : "Chỉ chọn được ở khung Ngày của cổ phiếu/ETF";
    });
    const isIntraday = state.res !== "D";
    noteEl.textContent = NOTES[
      isIntraday ? "intraday" : !state.adjustable && !state.adjusted ? "index" : state.adjusted ? "adjusted" : "raw"
    ];
  }

  function overlay(message, isError) {
    overlayEl.hidden = !message;
    overlayEl.textContent = message || "";
    overlayEl.classList.toggle("error", !!isError);
  }

  const timeOf = (c) => c.time + (state.res === "D" ? 0 : VN_OFFSET);

  /* i: nến dưới con trỏ (hoặc nến cuối); time: thời điểm dưới con trỏ, có thể là phiên tương lai
   * (Senkou của Ichimoku vẽ tới trước) nên chú thích chỉ báo tra theo time chứ không theo i. */
  function showLegend(i, time) {
    const c = state.candles[i];
    if (!c) { legendEl.innerHTML = ""; return; }
    const prev = state.candles[i - 1];
    const base = prev ? prev.close : c.open;
    const diff = c.close - base;
    const cls = changeClass(diff);
    const v = (n) => `<b class="${cls}">${fmt.num(n, 2)}</b>`;
    const tf = state.res === "D" ? "Ngày" : state.res === "60" ? "1g" : state.res + "p";
    const mode = state.adjustable ? (state.adjusted ? " · điều chỉnh" : " · gốc") : "";
    legendEl.innerHTML =
      `<div><span class="lg-name">${esc(ticker)} · ${tf}${mode}</span>` +
      ` O ${v(c.open)} H ${v(c.high)} L ${v(c.low)} C ${v(c.close)}` +
      ` <span class="${cls}">${diff > 0 ? "+" : ""}${fmt.num(diff, 2)} (${fmt.pct((diff / base) * 100)})</span>` +
      ` <span class="muted">KL</span> <b>${fmt.compact(c.volume)}</b></div>` +
      indicators.legend(time !== undefined ? time : timeOf(c));
  }

  const showLastLegend = () => showLegend(state.candles.length - 1);

  chart.subscribeCrosshairMove((param) => {
    const i = param.time !== undefined ? state.index.get(param.time) : undefined;
    if (i !== undefined) showLegend(i, param.time);
    else if (param.time !== undefined) showLegend(state.candles.length - 1, param.time); // vùng tương lai
    else showLastLegend();
  });

  /* ---------- Chỉ báo ---------- */
  // Thứ tự nhóm trong hộp chọn "Chỉ báo ▾". enabled: chọn sẵn mọi đường khi chưa có lựa chọn đã lưu.
  // Tham số ở đây (và mặc định trong indicators/*.js) là giá trị mặc định; người dùng đổi trên
  // thanh tham số, bấm Áp dụng, và lựa chọn được nhớ trong trình duyệt.
  const indicators = ChartIndicators.create({
    chart,
    LW,
    select: $("ind-select"),
    paramsBar: $("ind-params"),
    presets: [
      { id: "ma1", type: "ma", enabled: true, params: { type: "SMA", period: 20 }, colors: { ma: "#f5a623" } },
      { id: "ma2", type: "ma", enabled: true, params: { type: "SMA", period: 50 }, colors: { ma: "#2962ff" } },
      { id: "rsi", type: "rsi", enabled: false },
      { id: "ichimoku", type: "ichimoku", enabled: false },
    ],
    onChange: showLastLegend,
  });

  /* ---------- Dữ liệu ---------- */
  function clearAll() {
    state.candles = [];
    state.index = new Map();
    candleSeries.setData([]);
    volumeSeries.setData([]);
    indicators.setData([], [], state.res);
    showLegend(-1);
  }

  function render(candles) {
    state.candles = candles;
    state.index = new Map();
    const times = candles.map(timeOf);
    times.forEach((t, i) => state.index.set(t, i));

    candleSeries.setData(candles.map((c, i) => ({ time: times[i], open: c.open, high: c.high, low: c.low, close: c.close })));
    volumeSeries.setData(
      candles.map((c, i) => ({ time: times[i], value: c.volume, color: (c.close >= c.open ? UP : DOWN) + "66" }))
    );

    indicators.setData(candles, times, state.res);

    chart.applyOptions({ timeScale: { timeVisible: state.res !== "D" } });
    const n = candles.length;
    // chừa chỗ cho phần chỉ báo vẽ tới trước (mây Ichimoku) để thấy ngay khi mở
    const ahead = indicators.futureBars();
    chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, n - VISIBLE_BARS), to: n + ahead + 5 });
    showLastLegend();
  }

  async function load(res) {
    const mine = ++seq;
    state.res = res;
    document.querySelectorAll("#tf-group button").forEach((b) => b.classList.toggle("active", b.dataset.res === res));
    overlay("Đang tải lịch sử giá…");
    try {
      const params = { resolution: res };
      if (res === "D" && state.wantRaw) params.adjust = 0; // khung khác không có giá gốc nên không gửi
      const data = await api("history/" + encodeURIComponent(ticker), params);
      if (mine !== seq) return; // bỏ kết quả cũ nếu người dùng đã đổi khung thời gian
      state.adjusted = data.adjusted;
      state.adjustable = data.adjustable;
      syncPriceMode();
      if (!data.candles.length) {
        clearAll();
        return overlay("Không có dữ liệu cho khung thời gian này");
      }
      render(data.candles);
      overlay(null);
    } catch (e) {
      if (mine !== seq) return;
      clearAll();
      overlay(e.message, true);
    }
  }

  /* ---------- Điều khiển ---------- */
  document.querySelectorAll("#tf-group button").forEach((b) =>
    b.addEventListener("click", () => { if (b.dataset.res !== state.res) load(b.dataset.res); })
  );

  document.querySelectorAll("#adj-group button").forEach((b) =>
    b.addEventListener("click", () => {
      const wantRaw = b.dataset.adj === "0";
      if (wantRaw === state.wantRaw || state.res !== "D") return;
      state.wantRaw = wantRaw;
      load("D");
    })
  );

  load("D");
})();
