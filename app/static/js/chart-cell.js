/* Một ô biểu đồ: nến + khối lượng + chỉ báo + hình vẽ của MỘT tab, bằng TradingView Lightweight Charts v5.
 * Trang có một hoặc nhiều ô (chart-layout.js); thanh công cụ dùng chung và chỉ điều khiển ô đang chọn (history-chart.js).
 *
 * Dữ liệu lấy từ /api/history mỗi khi mở tab, đổi mã hoặc đổi khung thời gian.
 * Khung giây (1S, 5S, 15S, 30S) gom từ lệnh khớp DNSE, chỉ có với mã có giá realtime.
 * Khung 4 giờ, Tuần, Tháng (240, W, M): nguồn không có, gộp từ nến nhỏ hơn ngay tại đây (TA.group); nến cuối là kỳ đang chạy.
 * Chỉ báo: định nghĩa ở js/indicators/*.js, vẽ và cài đặt ở js/chart-indicators.js. Hình vẽ tay: js/chart-drawings.js. */

(function (root) {
  "use strict";

  const LW = root.LightweightCharts;

  const VN_OFFSET = 7 * 3600; // nến phút/giờ là UTC; cộng 7h để trục thời gian hiện giờ Việt Nam
  const VISIBLE_BARS = 250; // số nến hiển thị ban đầu, kéo/zoom để xem xa hơn
  const LEAST_BARS = 60;
  const BAR_ROOM = 5; // px mỗi nến: ô hẹp thì hiện ít nến hơn, nếu không phần dự phóng ở mép phải dồn thành một cục
  const SCALE_KEY = "stockboard.priceScale";
  const AXIS_WHEEL_STEP = 1.1; // mỗi nấc lăn trên trục giá co giãn 10% khoảng giá, bằng nhịp thư viện co giãn trục thời gian
  // Cột giá gọn (người dùng yêu cầu 22/12/2026): chữ trục nhỏ hơn mặc định 12px của thư viện, và giá cổ phiếu (đồng, bước giá ≥ 10)
  // không ghi phần lẻ. Thư viện đo độ rộng trục bằng một nhãn có thêm phần lẻ, nên ",11" cũng làm cột giá rộng ra. Chỉ số giữ 2 số lẻ.
  // Cỡ chữ trục ở chart-display.js (⚙ Hiển thị, mặc định 11).
  const STOCK_DIGITS = 0;
  const INDEX_DIGITS = 2;
  const priceFormatOf = (digits) => ({ type: "custom", formatter: (p) => fmt.num(p, digits), minMove: 1 / 10 ** digits });

  // Nến đang chạy từ DNSE (realtime.js). Chỉ mã sàn VN có key DNSE mới có.
  const REALTIME = typeof Realtime !== "undefined" && Realtime.enabled;
  const LIVE_THROTTLE = 250; // ms: gom các lệnh khớp dồn dập, vẽ tối đa ~4 lần/giây
  const BACKFILL_EVERY = 30000; // ms: lấp nến thiếu (tải lại lịch sử) tối đa một lần mỗi 30 giây
  const LIVE_QUEUE_MAX = 5000; // nến realtime chờ vẽ tối đa (tab ẩn lâu: trình duyệt giãn nhịp hẹn giờ)
  const REDUCED_MOTION = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const PIN_COLOR = "#9598a1"; // đường dọc đang khóa: cùng màu đường chữ thập của thư viện

  const isSeconds = (res) => /^\d+S$/.test(res);
  // Khung nguồn không có → khung nến nhỏ hơn để gộp. 4 giờ gộp từ 1 giờ, không từ 30 phút: nến 30 phút của DNSE
  // (cả nến realtime cũng từ DNSE) mất gần hết buổi sáng ở phần lớn các phiên.
  const GROUPED = { "240": "60", W: "D", M: "D" };
  const isGrouped = (res) => res in GROUPED;
  const sourceRes = (res) => GROUPED[res] || res; // khung hỏi server và luồng realtime
  const isDaily = (res) => sourceRes(res) === "D"; // Ngày, Tuần, Tháng: không cộng giờ, chọn được giá gốc
  const NAMES = { "60": "1h", "240": "4h", D: "Ngày", W: "Tuần", M: "Tháng" };
  const resLabel = (res) => (NAMES[res] ? NAMES[res] : isSeconds(res) ? parseInt(res, 10) + "s" : res + "m");
  // Chỉ số nhóm ngành (NGANH:BDS_TM): server ghép từ nến ngày trong kho nên chỉ có Ngày, Tuần, Tháng, không realtime.
  const SECTOR = (root.APP && root.APP.sectorExchange) || "NGANH";
  const isSector = (t) => String(t || "").startsWith(SECTOR + ":");

  const NOTES = {
    adjusted:
      "Giá điều chỉnh theo cổ tức/thưởng/chia tách nên giá quá khứ thấp hơn giá giao dịch thực tế khi đó, " +
      "và có thể khác TradingView. Khối lượng khung Ngày được nhân theo cùng hệ số. Nguồn: VNDirect.",
    raw:
      "Giá gốc theo từng phiên (khớp bảng giá, sao kê). Có khoảng nhảy giá vào ngày giao dịch không hưởng quyền " +
      "nên SMA/RSI có thể bị méo. Khối lượng gồm khớp lệnh + thỏa thuận. Nguồn: VNDirect.",
    intraday:
      "Khung phút/giờ: giá điều chỉnh (nguồn không có bản gốc), hiển thị giờ Việt Nam.",
    index: "Chỉ số không có cổ tức/chia tách nên không cần điều chỉnh.",
    seconds:
      "Khung giây: gom từ từng lệnh khớp lô chẵn của phiên gần nhất, giá gốc, giờ Việt Nam; chỉ có nến ở những " +
      "giây có khớp lệnh. Nguồn: DNSE.",
    sector:
      "Chỉ số nhóm ngành tự tính từ giá điều chỉnh, dựng như hai ảnh mẫu AmiBroker. Mặc định (như ảnh 8300 Ngân hàng): " +
      "mọi mã niêm yết HOSE, HNX của nhóm, tỉ trọng theo vốn hóa, mỗi mã tối đa 15% (nhóm 4–6 mã vì vậy thành chia đều), " +
      "mốc 100 điểm ngày 2/1/2020. BĐS_TM (như ảnh ^BDS_TM): các mã thanh khoản cao (giá trị khớp bình quân 60 phiên từ " +
      "20 tỷ) cùng nhịp ngành, chia đều, mốc 100 điểm ngày 2/1/2024. Tỉ trọng chia lại ở phiên đầu mỗi tháng; giá làm " +
      "tròn 2 số lẻ; khối lượng là tổng các mã thành viên. Chỉ có khung Ngày, Tuần, Tháng, không realtime: " +
      "phiên đang giao dịch hiện sau khi kho nạp nến cuối ngày.",
  };

  // Đoạn đang xem lúc rời đồ thị, tính từ nến cuối: id đồ thị → { ticker, res, from, to }. Chung cho mọi ô, vì đồ thị có thể
  // mở lại ở ô khác. Sang trang khác thì gửi ở VIEWS (saveViews).
  const views = new Map();
  const VIEWS = "stockboard.views";

  /**
   * create({ el, draw, defaults, usable, isActive, onChange, onIndicators })
   *   el:       phần tử .cell (dựng từ #cell-template trong symbol.html)
   *   draw:     { body, bar, toggle } – thanh công cụ vẽ dùng chung của trang
   *   defaults: chỉ báo có sẵn khi người dùng chưa có lựa chọn đã lưu
   *   usable:   khung thời gian tab đã nhớ → khung còn nút trên thanh công cụ
   *   isActive: ô này có đang được chọn không
   *   onChange(cell): mã, khung, loại giá, thang giá hoặc trạng thái tải vừa đổi
   *   onIndicators(cell): chỉ báo vừa thêm, ẩn, đổi tham số hoặc tính lại (mỗi nhịp giá realtime cũng gọi)
   * Ô mới tạo còn trống; open(tab) mới có nến.
   */
  function create({ el, draw, defaults, usable, isActive, onChange, onIndicators }) {
    const $ = (cls) => el.querySelector("." + cls);
    const wrap = $("hist-wrap");
    const surface = $("hist-chart");
    const legendEl = $("lg-main"); // dòng OHLC; chú thích chỉ báo do chart-indicators.js dựng
    const overlayEl = $("hist-overlay");

    let tabId = null; // null: ô đang cất, không hiện
    let ticker = "";
    let live = false; // mã này có giá realtime không

    // wantRaw: lựa chọn của người dùng (nhớ lại khi quay về khung Ngày);
    // adjusted/adjustable: loại giá server THỰC SỰ trả về và có chuyển đổi được không.
    // provider: nguồn server thực sự dùng (khung giờ lấy từ DNSE, lỗi thì lùi về VNDirect).
    // loaded: khung của nến đang vẽ (null khi chưa có), để nến realtime không lọt vào khung khác
    // trong lúc đang tải lịch sử khung mới.
    // source: nến lấy từ server. Khung phải gộp (xem GROUPED) là nến nhỏ hơn, còn lại chính là candles.
    // seconds: có nến giây (cổ phiếu/ETF có giá realtime; chỉ số không có lệnh khớp).
    const state = { res: "D", loaded: null, source: [], candles: [], index: new Map(), wantRaw: false, adjusted: true, adjustable: false, provider: "VNDirect", seconds: false };
    let seq = 0;
    let hover = null; // thời điểm dưới con trỏ (null = con trỏ ngoài biểu đồ)
    let pinned = null; // đường dọc đang khóa ở thời điểm này (như trục đang hiện); null = không khóa, xem pin()
    let priceDigits = INDEX_DIGITS; // số lẻ trên trục giá, theo loại mã của lần tải gần nhất

    const changed = () => { placeMark(); onChange(cell); };

    /* ---------- Khởi tạo biểu đồ ---------- */
    // Nền, lưới, chữ trục theo giao diện sáng / tối (Theme trong common.js) và ⚙ Hiển thị (chart-display.js); đổi giao diện thì tô lại (themechange ở dưới).
    const colors = () => {
      return ChartDisplay.chart(ChartDisplay.now(), Theme.chart, Theme.light, { gridOn: ChartBackground.gridOn(), free: pinned === null });
    };
    const marginsOf = (d) => ({ top: d.top / 100, bottom: d.bottom / 100 });
    const look = colors();
    const chart = LW.createChart(surface, {
      autoSize: true,
      ...look,
      rightPriceScale: { ...look.rightPriceScale, scaleMargins: marginsOf(ChartDisplay.now()), mode: ChartDisplay.now().mode },
      timeScale: { ...look.timeScale, timeVisible: false, secondsVisible: false, rightOffset: ChartDisplay.now().right },
      // Không đặt localization.priceFormatter: nó đè lên định dạng riêng của mọi series (trục Khối lượng
      // sẽ hiện 40.000.000 thay vì 40 M). Mỗi series tự định dạng số kiểu Việt Nam qua priceFormat.
      localization: { locale: "vi-VN" },
    });

    const candleSeries = chart.addSeries(LW.CandlestickSeries, {
      ...ChartDisplay.price(ChartDisplay.now()).candle,
      priceFormat: priceFormatOf(priceDigits),
    });

    /* Kiểu vẽ khác nến (thanh, đường, vùng: ⚙ Hiển thị) là một series thêm nằm ngay trên series nến đang trong suốt. Không thay hẳn
     * series nến: chỉ báo, hình vẽ bám vào nó. Chỉ series nến tham gia co giãn thang giá, nên đổi kiểu thì thang đứng yên. */
    let other = null; // { kind, series }
    const SERIES = { bar: LW.BarSeries, line: LW.LineSeries, area: LW.AreaSeries };
    const barOf = (c) => ({ time: timeOf(c), open: c.open, high: c.high, low: c.low, close: c.close });
    const otherOf = (c) => (other.kind === "bar" ? barOf(c) : { time: timeOf(c), value: c.close });
    let rising = true; // nến cuối tăng hay giảm: màu nhãn giá khi nến rỗng

    function dressPrice() {
      const look = ChartDisplay.price(ChartDisplay.now(), { name: ticker.split(":").pop(), rising });
      candleSeries.applyOptions(look.candle);
      const kind = look.other && look.other.kind;
      if (other && other.kind !== kind) {
        chart.removeSeries(other.series);
        other = null;
      }
      if (!kind) return;
      if (other) return other.series.applyOptions(look.other.options);
      other = { kind, series: chart.addSeries(SERIES[kind], { ...look.other.options, priceFormat: priceFormatOf(priceDigits), autoscaleInfoProvider: () => null }) };
      other.series.setSeriesOrder(candleSeries.seriesOrder() + 1);
      other.series.setData(state.candles.map(otherOf));
    }

    function toneLast() {
      const c = state.candles[state.candles.length - 1];
      if (!c || rising === c.close >= c.open) return;
      rising = !rising;
      if (ChartDisplay.now().kind === "hollow") dressPrice();
    }

    /* Giá cao nhất, thấp nhất của đoạn đang thấy: gom mỗi khung hình một lần vì kéo biểu đồ gọi liên tục. */
    let ends = null;
    let endsWaiting = false;
    function placeEnds() {
      if (endsWaiting || (!ends && !ChartDisplay.now().extremes)) return;
      endsWaiting = true;
      requestAnimationFrame(() => {
        endsWaiting = false;
        const range = ChartDisplay.now().extremes && chart.timeScale().getVisibleLogicalRange();
        const seen = range ? state.candles.slice(Math.max(0, Math.ceil(range.from)), Math.max(0, Math.floor(range.to) + 1)) : [];
        if (!seen.length) {
          if (ends) ends.forEach((line) => candleSeries.removePriceLine(line));
          ends = null;
          return;
        }
        const at = [seen.reduce((m, c) => Math.max(m, c.high), -Infinity), seen.reduce((m, c) => Math.min(m, c.low), Infinity)];
        const color = ChartDisplay.inkOf(ChartDisplay.now(), "text", Theme.chart, Theme.light);
        if (!ends) ends = ["Cao", "Thấp"].map((title, k) => candleSeries.createPriceLine({ price: at[k], title, color, lineWidth: 1, lineStyle: LW.LineStyle.Dotted, axisLabelVisible: true }));
        ends.forEach((line, k) => line.applyOptions({ price: at[k], color }));
      });
    }
    chart.timeScale().subscribeVisibleLogicalRangeChange(placeEnds);

    /* Tên mã in chìm giữa khung giá. */
    let mark = null;
    let markKey = "";
    function placeMark() {
      const d = ChartDisplay.now();
      const text = d.mark && ticker ? `${ticker.split(":").pop()} · ${resLabel(state.res)}` : "";
      const ink = Theme.light ? "0, 0, 0" : "255, 255, 255";
      const key = text && [text, ink, d.markSize, d.markInk].join("|");
      if (key === markKey) return;
      markKey = key;
      const options = { horzAlign: "center", vertAlign: "center", lines: text ? [{ text, color: `rgba(${ink}, ${d.markInk / 100})`, fontSize: d.markSize }] : [] };
      if (mark) mark.applyOptions(options);
      else mark = LW.createTextWatermark(chart.panes()[0], options);
    }

    // Chấm nhấp nháy ở giá cuối mỗi lần có lệnh khớp (như TradingView): một series đường chỉ có đúng
    // một điểm (nến cuối), chỉ để lấy hiệu ứng; không tham gia co giãn thang giá. lineVisible: false vì thư viện vẽ
    // một điểm thành vạch ngang ngắn: vạch xanh nằm dưới nến đỏ cuối (25/12/2026). Hiệu ứng không phụ thuộc nét đường.
    const pulse = REALTIME
      ? chart.addSeries(LW.LineSeries, {
          color: ChartDisplay.now().up,
          lineWidth: 2,
          lineVisible: false,
          lastPriceAnimation: REDUCED_MOTION || !ChartDisplay.now().pulse ? LW.LastPriceAnimationMode.Disabled : LW.LastPriceAnimationMode.OnDataUpdate,
          priceLineVisible: false,
          lastValueVisible: false,
          crosshairMarkerVisible: false,
          autoscaleInfoProvider: () => null,
        })
      : null;

    // Khối lượng là một chỉ báo (indicators/volume.js) ở pane riêng dưới cùng: ẩn, cài đặt, xóa được.

    /* ---------- Hiển thị ---------- */

    /* Ghi chú nguồn dữ liệu dưới biểu đồ, theo loại giá server vừa trả về. Khung giờ và nến ngày của chỉ số lấy từ DNSE,
     * lỗi thì server lùi về VNDirect: ghi theo nguồn server báo. */
    function note() {
      const isIntraday = !isDaily(state.res);
      const period = resLabel(state.res).toLowerCase();
      if (isSector(ticker)) return NOTES.sector + (isGrouped(state.res) ? ` Nến ${period} gộp từ nến ngày.` : "");
      const kind = isSeconds(state.res) ? "seconds"
        : isIntraday ? "intraday" : !state.adjustable && !state.adjusted ? "index" : state.adjusted ? "adjusted" : "raw";
      return NOTES[kind] + (kind === "intraday" || kind === "index" ? ` Nguồn: ${state.provider}.` : "")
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
        `<span class="lg-ohlc"> O ${v(c.open)} H ${v(c.high)} L ${v(c.low)} C ${v(c.close, "c")}</span>` +
        ` <span class="lg-diff ${cls}">${diff > 0 ? "+" : ""}${fmt.num(diff, 2)} (${fmt.pct((diff / base) * 100)})</span>` +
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
      if (pinned !== null) return showPinned();
      if (hover === null) return showLastLegend();
      const i = state.index.get(hover);
      showLegend(i !== undefined ? i : state.candles.length - 1, hover);
    }

    chart.subscribeCrosshairMove((param) => {
      hover = param.time !== undefined ? param.time : null;
      if (pinned !== null) return; // đang khóa đường dọc: chú thích đứng yên ở phiên đã khóa
      const i = param.time !== undefined ? state.index.get(param.time) : undefined;
      if (i !== undefined) showLegend(i, param.time);
      else if (param.time !== undefined) showLegend(state.candles.length - 1, param.time); // vùng tương lai
      else showLastLegend();
    });

    /* ---------- Chỉ báo, hình vẽ ---------- */
    function fetchHistory(symbol, res) {
      const params = { resolution: sourceRes(res) };
      if (isDaily(res) && state.wantRaw) params.adjust = 0; // khung phút/giờ không có giá gốc nên không gửi
      return api("history/" + encodeURIComponent(symbol), params);
    }

    // Mã so sánh cho Correlation, hoặc khung khác của chính mã đang xem: cùng loại giá với nến chính.
    async function loadSymbol(symbol, res) {
      const data = await fetchHistory(symbol, res);
      const candles = isGrouped(res) ? Indicators.TA.group(data.candles, res) : data.candles;
      const offset = isDaily(res) ? 0 : VN_OFFSET;
      return candles.map((c) => ({ ...c, time: c.time + offset }));
    }

    // Thêm chỉ báo bằng nút "ƒx Chỉ báo"; chỉnh / ẩn / xóa ở chú thích góc biểu đồ.
    const indicators = ChartIndicators.create({
      chart,
      LW,
      priceSeries: candleSeries,
      wrap,
      legendBox: $("lg-inds"),
      defaults,
      loadSymbol,
      // Giá gốc và giá điều chỉnh là hai bộ nến khác nhau, nên loại giá nằm trong key.
      ownSource: (res) => ticker && { key: `${ticker}|${res}|${isDaily(res) && state.wantRaw}`, load: () => loadSymbol(ticker, res) },
      // Đường Dự đoán AI (khung Ngày) do server tính bằng code trang backtest: cùng loại giá với nến chính.
      aiSource: () => ticker && {
        key: `${ticker}|${state.wantRaw}`,
        load: () => api("forecast/ai/" + encodeURIComponent(ticker), state.wantRaw ? { adjust: 0 } : {}),
      },
      trendlines,
      priceDigits: () => priceDigits,
      snapPrice: (v) => ChartIndicators.snapTo(v, ticker, priceDigits > 0),
      onChange() {
        refreshLegend();
        if (tabId) onIndicators(cell);
      },
    });

    // Các trendline vẽ tay ở lần tính dự phóng gần nhất. Thanh vẽ báo cả khi chỉ chọn hình hay đổi công cụ: đường không đổi thì
    // không tính lại.
    let trends = "[]";

    // Hình vẽ tay (đường xu hướng, Fibonacci, thước đo...), nhớ riêng từng mã ở từng tab.
    const drawings = ChartDrawings.create({ chart, series: candleSeries, wrap, surface, ...draw, isActive, onChange: trendsChanged });

    /* "Đường xu hướng" vẽ tay là một mốc của Ichimoku dự phóng: đường thẳng qua hai điểm, kéo dài về tương lai. */
    function trendlines() {
      const last = state.candles.length - 1;
      const lines = drawings.shapes("trend")
        .map(({ points }) => [...points].sort((a, b) => a.i - b.i))
        .filter(([a, b]) => a.i < b.i && a.i < last);
      return lines.map(([a, b], k) => ({
        name: lines.length > 1 ? `trendline ${k + 1}` : "trendline",
        at: (i) => a.p + ((b.p - a.p) * (i - a.i)) / (b.i - a.i),
      }));
    }

    function trendsChanged() {
      const now = tabId ? JSON.stringify(drawings.shapes("trend").map((d) => d.points)) : "[]";
      if (now === trends) return;
      trends = now;
      if (state.loaded === state.res) indicators.redraw();
    }

    /* ---------- Khóa đường dọc của con trỏ (menu chuột phải) ----------
     * Như FireAnt: đường dọc đứng yên ở một phiên, kéo qua mọi khung chỉ báo, đường ngang vẫn chạy theo chuột, chú thích ghi số của
     * phiên đó. Nhớ theo thời điểm (như hình vẽ) nên đổi khung hay đổi mã vẫn ở đúng ngày; sang tab khác thì bỏ khóa. */
    let axisMemo = { candles: null, length: -1, res: "", axis: null };
    const pinLine = document.createElement("div");
    const pinTag = document.createElement("div");
    pinLine.className = "pin-line";
    pinTag.className = "pin-tag";
    pinLine.style.borderColor = PIN_COLOR;
    pinLine.hidden = pinTag.hidden = true;
    wrap.append(pinLine, pinTag);

    function axisNow() {
      const m = axisMemo;
      if (m.candles !== state.candles || m.length !== state.candles.length || m.res !== state.res) {
        axisMemo = { candles: state.candles, length: state.candles.length, res: state.res, axis: ChartIndicators.makeTimeAxis(state.candles.map(timeOf), state.res) };
      }
      return axisMemo.axis;
    }

    /* Số thứ tự nến của thời điểm t ở khung đang xem (có thể là phiên tương lai); null khi chưa có nến. */
    const indexAt = (t) => (state.candles.length ? ChartDrawings.toIndex(t, axisNow(), state.res) : null);

    /* Thời điểm của nến dưới hoành độ clientX (kể cả vùng tương lai); null khi chưa có nến hoặc ngoài biểu đồ. */
    function timeAt(clientX) {
      if (!state.candles.length) return null;
      const x = clientX - surface.getBoundingClientRect().left;
      const logical = chart.timeScale().coordinateToLogical(x);
      if (logical === null || x < 0 || x > chart.timeScale().width()) return null;
      return ChartDrawings.toTime(Math.max(0, Math.round(logical)), axisNow());
    }

    function showPinned() {
      const i = indexAt(pinned);
      const last = state.candles.length - 1;
      if (i === null) return showLegend(-1);
      if (i >= 0 && i <= last) return showLegend(Math.round(i), timeOf(state.candles[Math.round(i)]));
      showLegend(last, pinned); // phiên tương lai: nến cuối, chỉ báo vẽ tới trước tra theo thời điểm
    }

    function placePin() {
      const i = pinned === null ? null : indexAt(pinned);
      const x = i === null ? null : chart.timeScale().logicalToCoordinate(Math.round(i));
      const off = x === null || x < 0 || x > chart.timeScale().width();
      pinLine.hidden = pinTag.hidden = off;
      if (off) return;
      const axisH = chart.timeScale().height();
      const paneH = surface.clientHeight - axisH;
      pinLine.style.left = `${Math.round(x)}px`;
      pinLine.style.height = `${paneH}px`;
      pinTag.style.left = `${Math.round(x)}px`;
      pinTag.style.top = `${paneH}px`;
      pinTag.style.lineHeight = `${axisH}px`;
      pinTag.textContent = ChartIndicators.barLabel(ChartDrawings.toTime(Math.max(0, Math.round(i)), axisNow()), state.res);
    }

    function pin(t) {
      pinned = t === null || t === undefined ? null : t;
      const free = pinned === null;
      const { crossV, crossTime } = ChartDisplay.now();
      chart.applyOptions({ crosshair: { vertLine: { visible: free && crossV, labelVisible: free && crossTime } } });
      placePin();
      refreshLegend();
    }
    chart.timeScale().subscribeVisibleLogicalRangeChange(() => { if (pinned !== null) placePin(); });
    let viewWaiting = false; // đoạn đang xem chờ biểu đồ có bề ngang (showView)
    chart.timeScale().subscribeSizeChange((width) => {
      if (pinned !== null) placePin();
      if (viewWaiting && width > 0) {
        viewWaiting = false;
        showView();
      }
    });

    /* ---------- Thang giá: chế độ "auto" / "fixed" ---------- */
    // "auto" (nút Cố định): thang giá co giãn theo vùng đang xem, biểu đồ đứng yên theo chiều dọc. "fixed" (nút Tự động): thang giá
    // giữ nguyên, kéo biểu đồ tự do theo cả chiều ngang lẫn chiều dọc. Tên nút ngược tên chế độ vì người dùng đọc theo biểu đồ có
    // di chuyển hay không (chọn ngày 24/12/2026). Kéo trục giá để co giãn tay cũng sang "fixed" (thư viện tự tắt autoScale);
    // nhấp đúp trục giá để về "auto".
    // Ô thêm khi chia màn hình (mọi ô trừ ô đầu, ví dụ ô W, M) luôn mở ở "auto" và không ghi nhớ (người dùng yêu cầu 24/12/2026):
    // chỉ ô đầu theo lựa chọn đã lưu. Bấm nút ở ô thêm vẫn đổi được, tới lúc ô đó mở biểu đồ khác thì về "auto".
    const priceScale = () => chart.priceScale("right");
    const remembered = () => {
      try {
        return localStorage.getItem(SCALE_KEY) === "fixed" ? "fixed" : "auto";
      } catch (_) {
        return "auto"; // không có localStorage
      }
    };
    let extra = false; // đang là ô thêm khi chia màn hình
    let scaleMode = remembered();

    function rememberScaleMode(mode) {
      scaleMode = mode;
      if (!extra) try { localStorage.setItem(SCALE_KEY, mode); } catch (_) { /* bỏ qua */ }
      changed();
    }

    /* Ô này thành ô thêm (on) hay ô đầu: ô thêm về "auto", ô đầu lấy lại chế độ đã lưu. */
    function setExtra(on) {
      if (on === extra) return;
      extra = on;
      setScaleMode(on ? "auto" : remembered());
    }

    function setScaleMode(mode) {
      priceScale().applyOptions({ autoScale: mode === "auto" });
      rememberScaleMode(mode);
    }

    /* Vừa thang giá với vùng đang xem một lần; ở chế độ "fixed" (nút Tự động) thì giữ nguyên sau đó. */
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
      const { bars, right } = ChartDisplay.now();
      const ahead = indicators.futureBars() + right;
      const past = bars || Math.min(VISIBLE_BARS, Math.max(LEAST_BARS, Math.round(surface.clientWidth / BAR_ROOM) - ahead));
      chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, n - past), to: n + ahead });
      fitPrice();
    }

    const syncFromChart = () => {
      const mode = priceScale().options().autoScale ? "auto" : "fixed";
      if (mode !== scaleMode) rememberScaleMode(mode);
    };
    ["pointerup", "dblclick"].forEach((ev) => surface.addEventListener(ev, () => setTimeout(syncFromChart, 0)));
    priceScale().applyOptions({ autoScale: scaleMode === "auto" });

    /* ---------- Lăn chuột trên trục giá ---------- */
    // Thư viện lăn ở đâu cũng co giãn trục thời gian. Trên trục giá thì co giãn trục giá của pane dưới con trỏ (người dùng yêu cầu
    // 28/12/2026): lăn lên phóng to (khoảng giá hẹp lại, nến cao lên), lăn xuống thu nhỏ, giá ở chỗ con trỏ đứng yên. Trong vùng
    // nến và trên trục thời gian vẫn để thư viện co giãn chiều ngang. Co giãn tay thì thang giá sang "fixed", như kéo trục giá.
    function axisPaneAt(e) {
      const box = chart.chartElement().getBoundingClientRect();
      const axis = priceScale().options().visible ? priceScale().width() : 0; // trục đang tắt (⚙ Hiển thị): hỏi bề rộng thì thư viện báo lỗi
      if (!axis || e.clientX < box.right - axis) return null;
      return chart.panes().find((p) => {
        const r = p.getHTMLElement()?.getBoundingClientRect();
        return r && e.clientY >= r.top && e.clientY < r.bottom;
      }) || null; // trục thời gian không thuộc pane nào
    }

    surface.addEventListener("wheel", (e) => {
      if (!e.deltaY || e.ctrlKey) return; // Ctrl + lăn: trình duyệt phóng cả trang
      const pane = axisPaneAt(e);
      if (!pane) return;
      const index = pane.paneIndex();
      const scale = chart.priceScale("right", index);
      const range = scale.getVisibleRange();
      const rect = pane.getHTMLElement().getBoundingClientRect();
      if (!range || !rect.height) return;
      // Chặn trước khi tới thư viện (nó nghe ở phần tử con của surface), nếu không trục thời gian cũng co giãn theo.
      e.preventDefault();
      e.stopPropagation();
      const lo = Math.min(range.from, range.to);
      const hi = Math.max(range.from, range.to);
      // Khoảng giá của thư viện ứng với phần pane trừ lề trên/dưới (scaleMargins): tính giá dưới con trỏ trong phần đó.
      const { top, bottom } = scale.options().scaleMargins;
      const inner = rect.height * (1 - top - bottom);
      // Thang logarit: thư viện trả giá thật, nhưng chiều cao chia đều theo log.
      const log = scale.options().mode === LW.PriceScaleMode.Logarithmic && lo > 0;
      const [to, back] = log ? [Math.log, Math.exp] : [(x) => x, (x) => x];
      const at = to(hi) - ((e.clientY - rect.top - rect.height * top) / inner) * (to(hi) - to(lo));
      const px = e.deltaY * (e.deltaMode === 1 ? 32 : e.deltaMode === 2 ? 120 : 1);
      const k = Math.pow(AXIS_WHEEL_STEP, Math.max(-1, Math.min(1, px / 100))); // lăn lên: deltaY < 0, k < 1
      scale.setVisibleRange({ from: back(at - (at - to(lo)) * k), to: back(at + (to(hi) - at) * k) });
      if (index === 0) syncFromChart();
    }, { passive: false, capture: true });

    /* ---------- Đoạn đang xem của từng tab ---------- */

    function keepView() {
      const range = chart.timeScale().getVisibleLogicalRange();
      if (!tabId || !range || state.loaded !== state.res || viewWaiting) return; // chưa đặt đoạn đang xem thì khỏi nhớ
      const last = state.candles.length - 1;
      views.set(tabId, { ticker, res: state.res, from: range.from - last, to: range.to - last });
    }

    /* Đặt đoạn đang xem sau khi nạp nến: đoạn của lần trước nếu còn nhớ, không thì các phiên gần nhất.
     * Trang mở ở tab nền (bấm mã ở bảng giá, danh mục theo dõi): trình duyệt chưa cho biểu đồ kích thước, đặt lúc đó thì thư viện
     * tính độ rộng nến theo bề ngang 0, tới khi xem tab thì cả lịch sử bị dồn vào một khung. Chờ có bề ngang rồi mới đặt. */
    function showView() {
      if (!chart.timeScale().width()) {
        viewWaiting = true;
        return;
      }
      viewWaiting = false;
      if (!restoreView()) resetView();
    }

    /* Trả tab về đúng đoạn đang xem lúc rời đi; false nếu không có gì để trả về. */
    function restoreView() {
      const v = views.get(tabId);
      views.delete(tabId);
      if (!v || v.ticker !== ticker || v.res !== state.res) return false;
      const last = state.candles.length - 1;
      chart.timeScale().setVisibleLogicalRange({ from: last + v.from, to: last + v.to });
      fitPrice();
      return true;
    }

    /* ---------- Dữ liệu ---------- */
    function clearAll() {
      state.loaded = null;
      state.source = state.candles = [];
      state.index = new Map();
      candleSeries.setData([]);
      if (other) other.series.setData([]);
      placeEnds();
      if (pulse) pulse.setData([]);
      indicators.setData([], [], state.res);
      drawings.setData([], [], state.res);
      showLegend(-1);
      if (pinned !== null) placePin();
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
      candleSeries.setData(candles.map(barOf));
      if (other) other.series.setData(candles.map(otherOf));
      toneLast();
      placeEnds();
      const last = candles[candles.length - 1];
      if (pulse) pulse.setData(last ? [{ time: timeOf(last), value: last.close }] : []);
      drawings.setData(candles, times, state.res); // trước chỉ báo: dự phóng hỏi vị trí các trendline vẽ tay
      indicators.setData(candles, times, state.res);
      if (pinned !== null) placePin();
    }

    function render(candles) {
      setCandles(candles);
      chart.applyOptions({ timeScale: { timeVisible: !isDaily(state.res), secondsVisible: isSeconds(state.res) } });
      showView();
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
      let touched = false;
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
        candleSeries.update(barOf(c));
        if (other) other.series.update(otherOf(c));
        touched = true;
      }
      if (!touched) return;
      toneLast();
      placeEnds();
      const c = candles[candles.length - 1];
      const t = timeOf(c);
      const times = candles.map(timeOf);
      drawings.setData(candles, times, state.res);
      indicators.updateData(candles, times); // tính lại chỉ báo (SMA, RSI, khối lượng…), vẽ lại chú thích

      // Dấu hiệu có lệnh khớp: chấm nhấp nháy ở giá cuối (màu theo hướng giá), giá C trên chú thích nháy.
      const dir = c.close > prevClose ? 1 : c.close < prevClose ? -1 : 0;
      if (pulse) {
        if (dir) pulse.applyOptions({ color: dir > 0 ? ChartDisplay.now().up : ChartDisplay.now().down });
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
      changed();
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
      if (isSector(ticker) && !isDaily(res)) res = "D"; // tab nhớ khung giờ, hoặc liên kết mã đổi cả ô khung giờ sang ngành
      state.res = res;
      state.loaded = null; // nến realtime khung mới xếp hàng chờ, render() ghép sau khi có lịch sử
      liveQueue = [];
      changed(); // mọi lần đổi mã, khung, loại giá đều qua đây: trang ghi vào tab, đổi khung nến realtime
      overlay("Đang tải lịch sử giá…");
      try {
        const data = await fetchHistory(ticker, res);
        if (mine !== seq) return; // bỏ kết quả cũ nếu người dùng đã đổi khung thời gian
        state.adjusted = data.adjusted;
        state.adjustable = data.adjustable;
        state.provider = data.source;
        // Chỉ số: không điều chỉnh và không chuyển được (nến giây chỉ có cổ phiếu, cờ luôn false).
        // Chỉ số ngành ghép từ giá điều chỉnh nhưng là điểm, nên vẫn 2 số lẻ.
        const digits = data.kind !== "sector" && (data.adjusted || data.adjustable || isSeconds(res)) ? STOCK_DIGITS : INDEX_DIGITS;
        if (digits !== priceDigits) {
          priceDigits = digits;
          candleSeries.applyOptions({ priceFormat: priceFormatOf(digits) });
          if (other) other.series.applyOptions({ priceFormat: priceFormatOf(digits) });
        }
        // Nến ngày trả về loại giá: chỉ số = không điều chỉnh và không chuyển được (xem NOTES.index).
        if (isDaily(res)) state.seconds = live && (data.adjusted || data.adjustable);
        if (!data.candles.length) {
          clearAll();
          overlay("Không có dữ liệu cho khung thời gian này");
        } else {
          render(data.candles);
          overlay(null);
        }
      } catch (e) {
        if (mine !== seq) return;
        if (isDaily(res)) state.seconds = live; // không biết loại mã: cứ hiện, server báo lỗi nếu là chỉ số
        clearAll();
        overlay(e.message, true);
      }
      changed();
    }

    function setTicker(next) {
      ticker = next;
      live = REALTIME && Realtime.supports(ticker);
      dressPrice(); // tên mã cạnh nhãn giá
      liveBars.clear();
      replay = null;
    }

    addEventListener("themechange", () => {
      chart.applyOptions(colors());
      indicators.retheme();
      drawings.retheme();
      placeMark();
      placeEnds();
    });

    /* ⚙ Hiển thị vừa đổi. Thang giá, lề, đoạn đang xem chỉ đặt khi chính mục đó đổi: đặt lại là nhảy chỗ đang xem. */
    const INDICATOR_LOOK = ["indLabels", "overLabels", "levels", "thick", "cloud"];
    addEventListener("chartdisplay", (e) => {
      const d = ChartDisplay.now();
      const { before } = e.detail;
      const moved = (...keys) => keys.some((key) => d[key] !== before[key]);
      chart.applyOptions(colors());
      dressPrice();
      placeMark();
      placeEnds();
      if (pulse) pulse.applyOptions({ lastPriceAnimation: REDUCED_MOTION || !d.pulse ? LW.LastPriceAnimationMode.Disabled : LW.LastPriceAnimationMode.OnDataUpdate });
      if (moved("top", "bottom")) priceScale().applyOptions({ scaleMargins: marginsOf(d) });
      if (moved("mode")) {
        priceScale().applyOptions({ mode: d.mode });
        fitPrice();
      }
      if (moved("right")) chart.applyOptions({ timeScale: { rightOffset: d.right } });
      if (moved("bars", "right") && state.candles.length) resetView();
      if (moved(...INDICATOR_LOOK)) indicators.retheme();
      // Chờ thư viện vẽ xong: chú thích khung riêng, nút A, đường khóa đặt theo bề rộng trục và chiều cao khung mới.
      requestAnimationFrame(() => requestAnimationFrame(() => {
        refreshLegend();
        if (pinned !== null) placePin();
      }));
    });
    // Nhóm chỉ báo vừa được thêm bỏ (ở ô nào cũng được, mọi biểu đồ theo): nhóm đang bật ở ô này thì vẽ thêm, gỡ bớt ngay.
    addEventListener(IndicatorGroups.CHANGE, () => indicators.groups.sync());

    const cell = {
      el,
      indicators,
      drawings,
      get tab() { return tabId; },
      get ticker() { return ticker; },
      get res() { return state.res; },
      get raw() { return state.wantRaw; },
      get adjusted() { return state.adjusted; },
      get adjustable() { return state.adjustable; },
      get seconds() { return state.seconds; },
      get scale() { return scaleMode; },
      /* Đường dọc đang khóa: thời điểm, chữ ghi phiên (null khi không khóa). */
      get pinned() { return pinned; },
      get pinLabel() { return pinned === null ? null : pinTag.textContent; },
      pin,
      timeAt,
      /* Chữ ghi phiên của thời điểm t ở khung đang xem, như nhãn trục thời gian. */
      labelOf: (t) => ChartIndicators.barLabel(t, state.res),
      get note() { return note(); },
      /* Nến đang vẽ (time = unix giây UTC, chưa cộng giờ VN; khung Tuần, Tháng đã gộp). Trợ lý AI đọc để dựng ngữ cảnh: chỉ đọc, đừng sửa. */
      get candles() { return state.candles; },
      /* Cặp [mã, khung] cần nến realtime; null nếu không có. */
      get bars() { return tabId && live ? [ticker, sourceRes(state.res)] : null; },

      /* Nến đang có đúng là nến của tab này (cùng mã, khung, loại giá): mở tab mà không phải hỏi server. */
      holds: (tab) => tab.ticker === ticker && state.res === usable(tab.res) && state.loaded === state.res && state.wantRaw === tab.raw,

      /* Đưa một tab vào ô này, thay tab đang có. */
      open(tab) {
        keepView();
        const same = cell.holds(tab);
        const res = usable(tab.res);
        if (!same) {
          clearAll(); // trước khi thay chỉ báo, hình vẽ: đồ của tab mới không được nằm trên nến của tab cũ
          state.res = res;
          state.wantRaw = tab.raw;
        }
        if (tab.ticker !== ticker) setTicker(tab.ticker);
        if (tab.id !== tabId && pinned !== null) pin(null); // đường khóa là của tab đang xem
        if (extra && tab.id !== tabId) setScaleMode("auto"); // ô thêm mở biểu đồ khác: về chế độ Cố định
        tabId = tab.id;
        drawings.open(tabId, ticker);
        indicators.open(tabId);
        if (!same) return load(res);
        showView();
        changed();
      },

      /* Cất ô đi, giữ lại biểu đồ rỗng để dùng lần sau: dựng biểu đồ mới tốn hơn, và các sự kiện đã gắn không gỡ được. */
      close() {
        if (!tabId) return;
        keepView();
        seq++; // lịch sử đang trên đường về thì bỏ
        if (pinned !== null) pin(null);
        tabId = null;
        setTicker("");
        drawings.open(null, "");
        indicators.open(null);
        clearAll();
        overlay(null);
      },

      /* Sang mã khác trong cùng tab, giữ khung thời gian, loại giá và chỉ báo đang xem. */
      setSymbol(next) {
        if (!next || next === ticker) return;
        clearAll();
        setTicker(next);
        drawings.open(tabId, ticker);
        load(state.res);
      },
      load,
      setRaw(raw) {
        if (raw === state.wantRaw || !isDaily(state.res)) return;
        state.wantRaw = raw;
        load(state.res);
      },
      setScaleMode,
      setExtra,
      resetView,
      keepView,
    };
    return cell;
  }

  /* Đồ thị mới (thêm, sao chép) mở ra đúng đoạn đang xem của đồ thị gốc. */
  function copyView(from, to) {
    if (views.has(from)) views.set(to, views.get(from));
  }

  /* Rời trang (về bảng giá rồi quay lại, tải lại trang): nhớ đoạn đang xem của mọi đồ thị, tới khi đóng tab trình duyệt. */
  function saveViews() {
    try { sessionStorage.setItem(VIEWS, JSON.stringify([...views])); } catch (_) { /* không nhớ được thì mở ở đoạn mặc định */ }
  }
  try {
    for (const [id, v] of JSON.parse(sessionStorage.getItem(VIEWS) || "[]")) if (v && isNum(v.from) && isNum(v.to) && v.from < v.to) views.set(id, v);
  } catch (_) { /* hỏng thì như chưa nhớ */ }

  root.ChartCell = { create, copyView, saveViews };
})(globalThis);
