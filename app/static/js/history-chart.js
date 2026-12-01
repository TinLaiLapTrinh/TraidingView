/* Biểu đồ lịch sử giá (nến + khối lượng + SMA/RSI) bằng TradingView Lightweight Charts v5.
 * Dữ liệu được lấy theo yêu cầu từ /api/history mỗi khi mở trang hoặc đổi khung thời gian. */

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
  let rsiSeries = null;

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

  const lineOpts = (color) => ({
    color, lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false,
  });
  const sma20 = chart.addSeries(LW.LineSeries, lineOpts("#f5a623"));
  const sma50 = chart.addSeries(LW.LineSeries, lineOpts("#2962ff"));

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

  function showLegend(i) {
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
      `<span class="lg-name">${esc(ticker)} · ${tf}${mode}</span>` +
      ` O ${v(c.open)} H ${v(c.high)} L ${v(c.low)} C ${v(c.close)}` +
      ` <span class="${cls}">${diff > 0 ? "+" : ""}${fmt.num(diff, 2)} (${fmt.pct((diff / base) * 100)})</span>` +
      ` <span class="muted">KL</span> <b>${fmt.compact(c.volume)}</b>`;
  }

  chart.subscribeCrosshairMove((param) => {
    const i = param.time !== undefined ? state.index.get(param.time) : undefined;
    showLegend(i !== undefined ? i : state.candles.length - 1);
  });

  /* ---------- Dữ liệu ---------- */
  const toLine = (times, values) =>
    values.flatMap((v, i) => (v === null ? [] : [{ time: times[i], value: v }]));

  function clearAll() {
    state.candles = [];
    state.index = new Map();
    candleSeries.setData([]);
    volumeSeries.setData([]);
    sma20.setData([]);
    sma50.setData([]);
    if (rsiSeries) rsiSeries.setData([]);
    showLegend(-1);
  }

  function render(candles) {
    state.candles = candles;
    state.index = new Map();
    const offset = state.res === "D" ? 0 : VN_OFFSET;
    const times = candles.map((c) => c.time + offset);
    times.forEach((t, i) => state.index.set(t, i));

    candleSeries.setData(candles.map((c, i) => ({ time: times[i], open: c.open, high: c.high, low: c.low, close: c.close })));
    volumeSeries.setData(
      candles.map((c, i) => ({ time: times[i], value: c.volume, color: (c.close >= c.open ? UP : DOWN) + "66" }))
    );

    const closes = candles.map((c) => c.close);
    sma20.setData(toLine(times, Indicators.sma(closes, 20)));
    sma50.setData(toLine(times, Indicators.sma(closes, 50)));
    if (rsiSeries) rsiSeries.setData(toLine(times, Indicators.rsi(closes, 14)));

    chart.applyOptions({ timeScale: { timeVisible: state.res !== "D" } });
    const n = candles.length;
    chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, n - VISIBLE_BARS), to: n + 5 });
    showLegend(n - 1);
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

  $("ind-sma20").addEventListener("change", (e) => sma20.applyOptions({ visible: e.target.checked }));
  $("ind-sma50").addEventListener("change", (e) => sma50.applyOptions({ visible: e.target.checked }));

  $("ind-rsi").addEventListener("change", (e) => {
    if (e.target.checked && !rsiSeries) {
      rsiSeries = chart.addSeries(
        LW.LineSeries,
        { color: "#ab47bc", lineWidth: 1, priceLineVisible: false, priceFormat: { type: "price", precision: 1, minMove: 0.1 } },
        1 // pane thứ hai, bên dưới biểu đồ giá
      );
      [70, 30].forEach((price) =>
        rsiSeries.createPriceLine({ price, color: "#787b86", lineWidth: 1, lineStyle: LW.LineStyle.Dashed, axisLabelVisible: false })
      );
      const offset = state.res === "D" ? 0 : VN_OFFSET;
      const times = state.candles.map((c) => c.time + offset);
      rsiSeries.setData(toLine(times, Indicators.rsi(state.candles.map((c) => c.close), 14)));
      const pane = chart.panes()[1];
      if (pane) pane.setHeight(140);
    } else if (!e.target.checked && rsiSeries) {
      chart.removeSeries(rsiSeries);
      rsiSeries = null;
      if (chart.panes().length > 1) chart.removePane(1);
    }
  });

  load("D");
})();
