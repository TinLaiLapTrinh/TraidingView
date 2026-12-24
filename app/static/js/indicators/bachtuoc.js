/* Bạch tuộc – mục "Earth-2" (ghi "Copyright 9Trading.com") trong code AFL AmiBroker người dùng Việt Nam chia sẻ:
 *   - Earth-2.afl: kakata.vn/help-code.t4716.html (19/12/2021), trả lời câu hỏi "xin code chỉ báo bạch tuộc";
 *   - CON BACH TUOT.afl: kakata.vn/...t9387.html (04/11/2023), mục _SECTION_BEGIN("Earth-2"): cùng công thức.
 * Chuyển đúng từng dòng AFL (tra ngày 24/12/2026). Không dùng "Octopus Indicator" của TradingView, đó là chỉ báo khác.
 * Đọc: các đường co về 0 là "thắt", tách xa 0 là "mở"; cặp ngoài đổi màu theo hướng (đi lên: hồng tím, đi xuống: xanh),
 * như mô tả của hungcanslim.com ("đổi từ xanh nước biển sang hồng") và bản CON BACH TUOT (IIf(bridget > Ref(bridget,-1), ...)).
 * Đối chiếu ảnh AmiBroker VN30 tuần 24/12/2026 (nến đóng 1681,39): với nến DNSE ra đúng ±1,33189, 0,33948, 0,04052 (test "Đối chiếu
 * AmiBroker", tests/js/fixtures/vn30-tuan-dnse.json). Nến VNDirect ghi giá thấp của chỉ số khác DNSE (thấp hơn ở phần lớn phiên)
 * nên số lẻ lệch; PSY, UI chỉ dùng giá đóng nên nguồn nào cũng khớp.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#17-bạch-tuộc
 */

(function (I) {
  "use strict";

  // Hằng số giữ nguyên như AFL.
  const INNER_SCALE = 38; // B = EMA(...) × 38
  const INNER_SHIFT = 0.01; // bot1 = (−EMA(...) + 0.01) × 38, nên B + bot1 = 0,38
  const COLUMN = 30; // Buy2 = 30 khi đủ điều kiện, vẽ cột ±30
  const TREND_LEVEL = 5; // Buy1 = Cross(trend, 5)
  const LOW_ZONE = 24; // VARA5 < 24
  const MA_PERIOD = 20; // Open < MA(Close, 20)
  const ZONE_PERIOD = 5; // VARA2 = LLV(Low, 5), VARA3 = HHV(High, 5)
  const ok = (v) => typeof v === "number" && Number.isFinite(v);

  /* EMA của từng đoạn liền mạch. Chỗ trống giữa chuỗi (chia cho 0 khi giá đi ngang cả cửa sổ) thì tính lại từ đầu sau chỗ trống,
   * thay vì để TA.ema coi ô trống là 0. EMA đầu tiên = SMA như mọi chỉ báo của web; chỉ ảnh hưởng vài chục nến đầu. */
  function ema(values, n) {
    const out = new Array(values.length).fill(null);
    for (let i = 0; i < values.length; ) {
      if (!ok(values[i])) { i++; continue; }
      let j = i;
      while (j < values.length && ok(values[j])) j++;
      I.TA.ema(values.slice(i, j), n).forEach((v, k) => (out[i + k] = v));
      i = j;
    }
    return out;
  }

  /* (x − đáy) / (đỉnh − đáy) × scale; đỉnh = đáy (chia cho 0) thì để trống. */
  function ratio(x, low, high, scale = 1) {
    return x.map((v, i) => (ok(v) && ok(low[i]) && ok(high[i]) && high[i] !== low[i] ? ((v - low[i]) / (high[i] - low[i])) * scale : null));
  }

  /* (Close − LLV(Low, n)) / (HHV(High, n) − LLV(Low, n)) × 100, cùng dạng Stochastic %K. */
  const stoch = (close, low, high, n) => ratio(close, I.TA.lowest(low, n), I.TA.highest(high, n), 100);

  /* VARA1 của AFL: mẫu giá đóng 4–6 phiên (giảm rồi nhích lên). AND đứng trước OR như trong AFL. */
  function pattern(close, i) {
    if (i < 5) return null;
    const [c0, c1, c2, c3, c4, c5] = [0, 1, 2, 3, 4, 5].map((k) => close[i - k]);
    if (![c0, c1, c2, c3, c4, c5].every(ok)) return null;
    const first = c0 >= c1 && c1 >= c2 && c1 <= c3 && c2 <= c3 && (c4 > c2 || (c4 <= c2 && c5 >= c3));
    const second = c0 >= c1 && c1 <= c2 && c0 >= c2 && (c3 > c1 || (c3 <= c1 && c4 >= c2));
    return first || second;
  }

  I.register({
    id: "bachtuoc",
    name: "Bạch tuộc (Earth-2)",
    short: "Bạch tuộc",
    desc: "các đường co về 0 là \"thắt\", tách xa 0 là \"mở\"; cặp ngoài hồng tím khi đi lên, xanh khi đi xuống; cột xanh lá ±30 và chấm xanh tại 0 là hai mẫu giá của công thức gốc (AFL Earth-2).",
    keywords: "bach tuoc octopus earth-2 earth2 9trading that mo tam ly thi truong",
    pane: "own",
    // Số nguyên ở mọi chỗ: trục, chú thích, ô giải thích (người dùng yêu cầu 25/12/2026, trước đó 5 số lẻ như AmiBroker để so từng
    // chữ số). Chỉ làm tròn lúc hiện, đường vẫn vẽ đúng giá trị tính ra.
    precision: 0,
    // Bảy con số (cặp ngoài, cặp trong, cột, chấm) chiếm cả hai dòng trên khung, che mất đường: chú thích chỉ ghi tên (người dùng yêu cầu
    // 25/12/2026). Rê chuột vào đường vẫn xem được số ở ô giải thích.
    hideValues: true,
    params: [
      { key: "inner", short: "trong", label: "Số phiên cặp trong (đỏ)", type: "int", default: 15, min: 2, max: 200 },
      { key: "outer", short: "ngoài", label: "Số phiên cặp ngoài", type: "int", default: 10, min: 2, max: 200 },
      { key: "trend", short: "chấm", label: "Số phiên của chấm xanh", type: "int", default: 27, min: 2, max: 200 },
    ],
    // colorBy trên đường: đoạn nối tô color2 khi chuỗi "rising" của phiên cuối đoạn < 0 (đi xuống), như cách AmiBroker tô.
    plots: [
      { key: "outer", label: "Cặp ngoài", color: "#d500f9", color2: "#2962ff", names: ["đi lên", "đi xuống"], colorBy: "rising", width: 2 },
      { key: "outerLow", label: "Cặp ngoài (âm)", color: "#d500f9", color2: "#2962ff", names: ["đi lên", "đi xuống"], colorBy: "rising", width: 2 },
      { key: "inner", label: "Cặp trong", color: "#ef5350", width: 2 },
      { key: "innerLow", label: "Cặp trong (dưới)", color: "#ef5350", width: 2 },
      { key: "column", label: "Cột xanh", type: "histogram", color: "#00c853", axisLabel: false },
      { key: "columnLow", label: "Cột xanh (âm)", type: "histogram", color: "#00c853", colorBy: "column", axisLabel: false }, // cột âm vẫn màu xanh lá
      { key: "dot", label: "Chấm xanh", color: "#00c853", dots: true, axisLabel: false },
    ],
    label: () => "Bạch tuộc",

    compute(candles, p) {
      const { TA } = I;
      const open = candles.map((c) => c.open), high = candles.map((c) => c.high);
      const low = candles.map((c) => c.low), close = candles.map((c) => c.close);

      // Cặp trong: VAR2 = (H + L + 2C) / 4; B = EMA((VAR2 − LLV(VAR2,15)) / (HHV(Low,15) − LLV(VAR2,15)), 2) × 38.
      // Mẫu số dùng HHV của giá THẤP chứ không phải của VAR2: đúng như AFL.
      const var2 = candles.map((c) => (ok(c.high) && ok(c.low) && ok(c.close) ? (c.high + c.low + 2 * c.close) / 4 : null));
      const smooth = ema(ratio(var2, TA.lowest(var2, p.inner), TA.highest(low, p.inner)), 2);
      const inner = smooth.map((e) => (ok(e) ? e * INNER_SCALE : null));
      const innerLow = smooth.map((e) => (ok(e) ? (-e + INNER_SHIFT) * INNER_SCALE : null));

      // Cặp ngoài: VAR22 = %K(10); VAR33 = EMA(VAR22,10); VAR44 = EMA(VAR33,10); VAR55 = 3·VAR33 − 2·VAR44;
      // BridgeT = EMA(EMA(VAR55,5), 1) = EMA(VAR55,5) (EMA 1 phiên là chính nó). Vẽ BridgeT và −BridgeT.
      const v33 = ema(stoch(close, low, high, p.outer), 10);
      const v44 = ema(v33, 10);
      const bridge = ema(v33.map((a, i) => (ok(a) && ok(v44[i]) ? 3 * a - 2 * v44[i] : null)), 5);
      // Màu: IIf(bridget > Ref(bridget,-1), màu đi lên, màu đi xuống). Phiên đầu chưa có phiên trước: AFL coi là không lớn hơn.
      const rising = bridge.map((b, i) => (ok(b) ? (i > 0 && ok(bridge[i - 1]) && b > bridge[i - 1] ? 1 : -1) : null));

      // Chấm xanh (Buy1): trend = 5·EMA(%K27,5) − 3·EMA(EMA(%K27,5),3) − EMA(EMA(EMA(%K27,5),3),2); Cross(trend, 5) = hôm nay > 5, hôm qua ≤ 5.
      const e1 = ema(stoch(close, low, high, p.trend), 5);
      const e2 = ema(e1, 3);
      const e3 = ema(e2, 2);
      const trend = e1.map((a, i) => (ok(a) && ok(e2[i]) && ok(e3[i]) ? 5 * a - 3 * e2[i] - e3[i] : null));
      const dot = trend.map((t, i) => (i > 0 && ok(t) && ok(trend[i - 1]) && t > TREND_LEVEL && trend[i - 1] <= TREND_LEVEL ? 0 : null));

      // Cột xanh (Buy2): VARA4 = EMA(%K5 của giá đóng, 4); VARA5 = EMA(0,66699999 × VARA4 hôm qua + 0,333 × VARA4, 2);
      // VARA6 = VARA5 < 24 và Open < MA(Close,20); Buy2 = 30 khi VARA1 (mẫu giá) và VARA6, ngược lại 0. AFL vẽ cột 0 (không thấy gì);
      // ở đây để trống thay cho 0, vì thư viện vẽ cột 0 thành vạch mỏng nối thành một đường đứt ở mức 0.
      const vara4 = ema(stoch(close, low, high, ZONE_PERIOD), 4);
      const vara5 = ema(vara4.map((v, i) => (i > 0 && ok(v) && ok(vara4[i - 1]) ? 0.66699999 * vara4[i - 1] + 0.333 * v : null)), 2);
      const ma = TA.sma(close, MA_PERIOD);
      const column = close.map((_, i) => {
        const shape = pattern(close, i);
        if (shape === null || !ok(vara5[i]) || !ok(ma[i]) || !ok(open[i])) return null;
        return shape && vara5[i] < LOW_ZONE && open[i] < ma[i] ? COLUMN : null;
      });

      return {
        outer: bridge,
        outerLow: bridge.map((b) => (ok(b) ? -b : null)),
        rising,
        inner,
        innerLow,
        column,
        columnLow: column.map((v) => (v === null ? null : -v)),
        dot,
      };
    },
  });
})(globalThis.Indicators);
