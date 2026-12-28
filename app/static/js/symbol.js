/* Trang chi tiết mã: thông số từ API + biểu đồ nhúng của TradingView */

(function () {
  const { refreshInterval } = window.APP;
  let { ticker } = window.APP; // đổi được khi chọn mã khác hoặc sang tab khác ngay trên biểu đồ
  const $ = (id) => document.getElementById(id);
  let seq = 0;

  function recommendation(v) {
    if (!isNum(v)) return "—";
    if (v >= 0.5) return "Mua mạnh";
    if (v >= 0.1) return "Mua";
    if (v > -0.1) return "Trung lập";
    if (v > -0.5) return "Bán";
    return "Bán mạnh";
  }

  // Nút sao cạnh tên mã: thêm, bỏ mã ở danh mục theo dõi đang chọn (js/watchlist.js)
  const starBox = $("sym-star");
  const drawStar = () => { starBox.innerHTML = Watchlist.star(ticker); };
  Watchlist.bind(starBox);
  drawStar();

  let tvData = null; // dữ liệu TradingView gần nhất; giá realtime (nếu có) được đè lên khi vẽ
  let shownPrice = null;
  let statsHtml = ""; // giá realtime vẽ lại liên tục: bảng chỉ số chỉ thay khi chữ đổi

  function render(tv) {
    const d = Realtime.overlay({ ...tv, ticker }); // khớp đúng ticker đã gửi cho /api/stream
    const cur = d.currency;
    const live = !!Realtime.get(ticker);
    const cls = live ? Realtime.colorClass(d) : changeClass(d.change_pct);

    document.title = `${d.symbol} ${fmt.price(d.price, cur)} · StockBoard`;
    $("sym-title").textContent = `${d.symbol} · ${d.exchange}`;
    // Mã TradingView chưa có (mới niêm yết): server lấy số từ kho và VNDirect, `fallback` nói rõ (rê chuột để xem).
    const descEl = $("sym-desc");
    descEl.textContent = [d.description, d.group, d.sector, d.industry, d.fallback ? `nguồn ${d.source}` : null].filter(Boolean).join(" · ");
    descEl.title = d.fallback || "";
    const priceEl = $("sym-price");
    priceEl.textContent = `${fmt.price(d.price, cur)} ${cur || ""}`;
    priceEl.className = `big ${live ? cls : ""}`;
    if (live && isNum(shownPrice) && isNum(d.price) && d.price !== shownPrice) {
      flashCell(priceEl, Math.sign(d.price - shownPrice));
    }
    shownPrice = d.price;
    const chg = $("sym-change");
    chg.className = `chg ${cls}`;
    chg.textContent = `${fmt.signed(d.change, cur)} (${fmt.pct(d.change_pct)})`;
    $("sym-live").hidden = !live;
    if (live) {
      const q = Realtime.get(ticker);
      $("sym-live").textContent = q.time ? `Khớp lúc ${new Date(q.time).toLocaleTimeString("vi-VN")}` : "Realtime";
    }

    const refStats = isNum(d.ref)
      ? [
          ["Tham chiếu", fmt.price(d.ref, cur)],
          ["Trần", fmt.price(d.ceiling, cur)],
          ["Sàn", fmt.price(d.floor, cur)],
        ]
      : [];
    const stats = [
      ...refStats,
      ["Mở cửa", fmt.price(d.open, cur)],
      ["Cao nhất", fmt.price(d.high, cur)],
      ["Thấp nhất", fmt.price(d.low, cur)],
      ["Khối lượng", fmt.compact(d.volume)],
      ["Vốn hóa", fmt.compact(d.market_cap)],
      ["P/E (TTM)", fmt.num(d.pe)],
      ["EPS (TTM)", fmt.num(d.eps)],
      ["Cao nhất 52 tuần", fmt.price(d.high_52w, cur)],
      ["Thấp nhất 52 tuần", fmt.price(d.low_52w, cur)],
      ["SMA 20", fmt.price(d.sma20, cur)],
      ["SMA 50", fmt.price(d.sma50, cur)],
      ["RSI (14)", fmt.num(d.rsi)],
      ["Tín hiệu kỹ thuật", recommendation(d.recommend)],
    ];
    const html = stats
      .map(([k, v]) => `<div class="stat"><div class="k">${esc(k)}</div><div class="v">${esc(v)}</div></div>`)
      .join("");
    if (html !== statsHtml) $("stats").innerHTML = statsHtml = html;
    // Thanh thông tin bên phải (js/stock-panel.js) dùng chung số liệu này: giá, trần sàn, khối lượng, kỹ thuật...
    document.dispatchEvent(new CustomEvent("symboldata", { detail: { ...d, signal: isNum(d.recommend) ? recommendation(d.recommend) : null } }));
  }

  async function load() {
    const mine = ++seq;
    try {
      const data = await api("symbol/" + encodeURIComponent(ticker));
      if (mine !== seq) return;
      tvData = data;
      render(data);
      showError("");
    } catch (e) {
      if (mine !== seq) return;
      showError(e.status === 404 ? `Không tìm thấy mã ${ticker}` : e.message);
      if (e.status === 404) $("sym-desc").textContent = "";
    }
  }

  function mountChart() {
    const box = $("tv-chart");
    const inner = document.createElement("div");
    inner.className = "tradingview-widget-container__widget";
    box.appendChild(inner);

    const script = document.createElement("script");
    script.src = "https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js";
    script.async = true;
    script.text = JSON.stringify({
      autosize: true,
      symbol: ticker,
      interval: "D",
      timezone: "Asia/Ho_Chi_Minh",
      theme: Theme.light ? "light" : "dark", // biểu đồ nhúng của TradingView: đổi giao diện thì mở lại trang mới đổi theo
      style: "1",
      locale: "vi_VN",
      backgroundColor: Theme.chart.background,
      allow_symbol_change: false,
      hide_side_toolbar: false,
      support_host: "https://www.tradingview.com",
    });
    box.appendChild(script);
  }

  /* Biểu đồ đổi sang mã khác mà không tải lại trang (history-chart.js): đầu trang và bảng thông số đổi theo. */
  document.addEventListener("symbolchange", (e) => {
    ticker = e.detail;
    tvData = shownPrice = null;
    drawStar();
    document.title = `${ticker} · StockBoard`;
    $("sym-title").textContent = ticker;
    $("sym-desc").textContent = "Đang tải…";
    // Thay số bằng "—" chứ không xóa trắng: đầu trang co lại thì cả biểu đồ bên dưới nhảy mỗi lần đổi tab.
    for (const el of [$("sym-price"), $("sym-change"), ...$("stats").querySelectorAll(".v")]) el.textContent = "—";
    statsHtml = "";
    $("sym-live").hidden = true;
    showError("");
    Realtime.watch([ticker]);
    load();
  });

  if (window.APP.chartMode === "widget") mountChart();
  Realtime.onQuote((q) => {
    if (q.ticker === ticker && tvData) render(tvData);
  });
  Realtime.watch([ticker]);
  load();
  if (refreshInterval > 0) {
    setInterval(() => { if (!document.hidden) load(); }, refreshInterval * 1000);
  }
})();
