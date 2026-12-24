/* Thanh công cụ vẽ bên trái biểu đồ nến: đường xu hướng, đường ngang, Fibonacci, đánh sóng, lãi/lỗ, cọ, ghi chú, thước đo...
 *
 * Một thanh dùng chung cho mọi ô biểu đồ: mỗi ô gọi create() một lần, nút và phím chỉ tác động tới ô đang chọn (isActive).
 * Nút nằm trong symbol.html (#draw-bar): data-tool là công cụ, data-act là việc khác (nam châm, thêm, xóa). Công cụ ít dùng
 * (kênh, Fibonacci mở rộng, elip, mũi tên, mẫu hình ABCD, vai – đầu – vai, sóng Elliott...) nằm trong bảng "Thêm" (MORE).
 * Sao chép, cắt, dán hình đang chọn: Ctrl+C, Ctrl+X, Ctrl+V, menu chuột phải hoặc nút trên thanh sửa hình. Dán vào ô đang chọn,
 * đúng ngày và giá của hình gốc (người dùng chọn ngày 24/12/2026), sang ô khác, khung khác, mã khác đều được.
 * Trang backtest (ichimoku_forecast/mo_phong_backtest.py) mượn nguyên thanh nút, CSS và file này. onChange, shapes có là để
 * Ichimoku dự phóng tính lại theo đường xu hướng vẽ tay, ở cả hai trang.
 * Mọi hình vẽ bằng MỘT primitive gắn vào series nến, nên tự chạy theo khi kéo, thu phóng và chỉ có trên pane nến.
 *
 * Một hình: { tool, points: [{ t, p, f }], color, width, text, res }
 *   t: thời điểm của nến đúng như trục đang hiện (đã cộng múi giờ), không lưu số thứ tự nến: đổi khung hay thêm nến
 *      mới thì hình vẫn ở đúng ngày. p: giá. f: phần lẻ của nến (nét cọ), chỉ dùng ở đúng khung `res` đã vẽ.
 * Lưu trong trình duyệt, mỗi tab biểu đồ và mỗi mã một khóa (keyOf): cùng mã ở hai tab là hai bộ hình riêng.
 *
 * Chuột: nghe ở pha capture trên khung biểu đồ. Bấm trúng hình hoặc đang cầm công cụ thì chặn mousedown/touchstart
 * lại, thư viện không kéo biểu đồ; còn lại để thư viện làm như thường.
 */

(function (root) {
  "use strict";

  const { makeTimeAxis, withAlpha, ink } = root.ChartIndicators || require("./chart-indicators.js");
  const { tabKey } = root.ChartTabs || require("./chart-tabs.js");

  const DAY = 86400;
  const STORE = "stockboard.drawings.v1";
  const PREFS = "stockboard.drawTools";
  const HEX = /^#[0-9a-f]{6}$/i;
  const HIT = 6; // px: bấm cách hình chừng này trở xuống là trúng
  const HIT_TOUCH = 14; // ngón tay to hơn con trỏ
  const DRAG = 4; // px: nhích quá chừng này mới tính là kéo
  const MAGNET = 20; // px: nam châm hút khi con trỏ cách giá mở/cao/thấp/đóng chừng này
  const FUTURE = 500; // số nến tương lai tối đa có thể vẽ tới
  const UNDO_MAX = 50;
  const TEXT_MAX = 500;
  const UP = "#26a69a";
  const DOWN = "#ef5350";
  const FONT = "-apple-system, 'Segoe UI', Roboto, sans-serif";
  const FIB = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1]; // giống chỉ báo Fibonacci
  const FIB_EXT = [0, 0.382, 0.618, 1, 1.272, 1.618, 2, 2.618]; // Fibonacci mở rộng: mục tiêu giá tính từ điểm hồi
  const FIB_TIME = [0, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89]; // Fibonacci vùng thời gian: số đơn vị tính từ nến đầu
  const RING = 64; // số đoạn thẳng xấp xỉ một hình elip
  const REWARD = 2; // chốt lời mặc định xa gấp mấy lần cắt lỗ
  const BOX_BARS = 12; // bề ngang tối thiểu của khung lãi/lỗ (số nến)

  /* count: số điểm phải bấm (bỏ trống: tự kết thúc); stored: số điểm được lưu [ít nhất, nhiều nhất]. */
  const TOOLS = {
    trend: { name: "Đường xu hướng", count: 2, stored: [2, 2], hint: "Bấm điểm đầu, rồi bấm điểm cuối" },
    hline: { name: "Đường ngang", count: 1, stored: [1, 1], hint: "Bấm vào mức giá cần đánh dấu" },
    fib: { name: "Fibonacci thoái lui", count: 2, stored: [2, 2], hint: "Bấm điểm đầu sóng, rồi bấm điểm cuối sóng" },
    wave: { name: "Đánh sóng", stored: [2, 100], hint: "Bấm lần lượt từng đỉnh, đáy; bấm đúp để kết thúc" },
    position: { name: "Lãi / lỗ", count: 2, stored: [3, 3], hint: "Bấm giá vào, rồi bấm giá cắt lỗ" },
    brush: { name: "Cọ vẽ", stored: [2, 1000], hint: "Giữ chuột và kéo để vẽ" },
    text: { name: "Ghi chú", count: 1, stored: [1, 1], hint: "Bấm vào chỗ cần ghi chú" },
    ruler: { name: "Thước đo", count: 2, temp: true, hint: "Bấm điểm đầu, rồi bấm điểm cuối để đo" },
    ray: { name: "Tia", count: 2, stored: [2, 2], hint: "Bấm điểm gốc, rồi bấm hướng của tia" },
    vline: { name: "Đường dọc", count: 1, stored: [1, 1], hint: "Bấm vào nến cần đánh dấu" },
    rect: { name: "Hình chữ nhật", count: 2, stored: [2, 2], hint: "Bấm hai góc đối nhau của vùng giá" },
    extended: { name: "Đường kéo dài", count: 2, stored: [2, 2], hint: "Bấm hai điểm, đường kéo dài về cả hai phía" },
    hray: { name: "Tia ngang", count: 1, stored: [1, 1], hint: "Bấm vào mức giá, tia kéo sang phải" },
    channel: { name: "Kênh song song", count: 3, stored: [3, 3], hint: "Bấm hai điểm của cạnh thứ nhất, rồi bấm chỗ đặt cạnh song song" },
    fibext: { name: "Fibonacci mở rộng", count: 3, stored: [3, 3], hint: "Bấm đầu sóng, cuối sóng, rồi bấm điểm hồi" },
    fibtime: { name: "Fibonacci vùng thời gian", count: 2, stored: [2, 2], hint: "Bấm nến bắt đầu, rồi bấm nến cách đó một đơn vị" },
    arrow: { name: "Mũi tên", count: 2, stored: [2, 2], hint: "Bấm gốc mũi tên, rồi bấm đầu mũi tên" },
    ellipse: { name: "Hình tròn / elip", count: 2, stored: [2, 2], hint: "Bấm hai góc đối nhau của khung bao" },
    triangle: { name: "Tam giác", count: 3, stored: [3, 3], hint: "Bấm lần lượt ba đỉnh" },
    abcd: { name: "Mẫu hình ABCD", count: 4, stored: [4, 4], hint: "Bấm lần lượt các điểm A, B, C, D" },
    xabcd: { name: "Mẫu hình XABCD (Harmonic)", count: 5, stored: [5, 5], hint: "Bấm lần lượt các điểm X, A, B, C, D" },
    hs: { name: "Vai – đầu – vai", count: 7, stored: [7, 7], hint: "Bấm điểm đầu, vai trái, chân cổ, đầu, chân cổ, vai phải, điểm cuối" },
    elliott: { name: "Sóng Elliott 1 – 5", count: 6, stored: [6, 6], hint: "Bấm chỗ bắt đầu, rồi lần lượt điểm cuối sóng 1 tới sóng 5" },
    elliottabc: { name: "Sóng điều chỉnh A – B – C", count: 4, stored: [4, 4], hint: "Bấm chỗ bắt đầu, rồi lần lượt điểm cuối sóng A, B, C" },
  };
  // Bảng "Thêm", chia theo loại
  const MORE = [
    { name: "Đường kẻ", tools: ["ray", "extended", "hray", "vline", "channel"] },
    { name: "Fibonacci", tools: ["fibext", "fibtime"] },
    { name: "Hình", tools: ["rect", "ellipse", "triangle", "arrow"] },
    { name: "Mẫu hình", tools: ["abcd", "xabcd", "hs", "elliott", "elliottabc"] },
  ];
  const MORE_TOOLS = MORE.flatMap((g) => g.tools);
  const QUIET = ["fib", "fibext", "position"]; // số đi kèm chỉ hiện khi rê chuột vào hoặc đang chọn; ghi chú, số thứ tự sóng thì luôn hiện

  const finite = (v) => typeof v === "number" && Number.isFinite(v);
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const say = (price) => fmt.num(price, price >= 10000 ? 0 : 2); // giá cổ phiếu tính bằng đồng: bỏ số lẻ
  const lower = (name) => name[0].toLowerCase() + name.slice(1); // tên công cụ giữa câu: chỉ chữ đầu, giữ nguyên XABCD, Elliott

  /* Nền nhãn chữ, ruột chấm kéo: theo nền biểu đồ của giao diện sáng / tối (Theme trong common.js; Node, trang backtest: nền tối). */
  const panel = () => (typeof Theme !== "undefined" && Theme.light ? "#ffffff" : "#1e222d");

  /* Màu chữ đọc được trên nền `hex` (nhãn ở trục giá, trục thời gian). */
  function textOn(hex) {
    const n = parseInt(hex.slice(1), 16);
    return 0.3 * (n >> 16) + 0.59 * ((n >> 8) & 255) + 0.11 * (n & 255) > 140 ? "#131722" : "#ffffff";
  }

  /* ---------- Thời điểm ↔ số thứ tự nến ---------- */

  /* Nến của thời điểm t ở khung đang xem; t có thể được vẽ từ khung khác.
   *   Đúng mốc của một nến → nến đó.
   *   Vẽ ở khung Ngày trở lên (t là 0 giờ) mà đang xem khung nhỏ hơn → nến đầu tiên của ngày đó.
   *   Còn lại (vẽ 15 phút, đang xem 4 giờ hay Ngày) → nến đang chứa t.
   * Trước nến đầu tiên thì ước theo khoảng cách trung bình giữa hai nến: khung nhỏ chỉ có vài tháng, đường kẻ từ
   * xa hơn vẫn phải đi ngang qua đúng hướng. */
  function toIndex(t, axis, res) {
    const n = axis.length;
    if (!n) return null;
    const first = axis.at(0);
    const ceil = t % DAY === 0 && res !== "W" && res !== "M";
    if (t < first) return ceil && first - t < DAY ? 0 : (t - first) / spacing(axis);
    let lo = 0;
    let hi = n - 1;
    if (t >= axis.at(n - 1)) {
      lo = n - 1;
      while (lo < n - 1 + FUTURE && axis.at(lo + 1) <= t) lo++;
    } else {
      while (hi - lo > 1) {
        const mid = (lo + hi) >> 1;
        if (axis.at(mid) <= t) lo = mid;
        else hi = mid;
      }
    }
    return axis.at(lo) === t || !ceil ? lo : lo + 1;
  }

  function spacing(axis) {
    const n = axis.length;
    return n > 1 ? (axis.at(n - 1) - axis.at(0)) / (n - 1) : DAY;
  }

  function toTime(i, axis) {
    if (i < 0) return Math.round(axis.at(0) + i * spacing(axis));
    return axis.at(Math.min(Math.round(i), axis.length - 1 + FUTURE));
  }

  /* ---------- Giá ---------- */

  /* Làm tròn giá theo độ mịn đang nhìn thấy: mỗi điểm ảnh 30 đồng thì tròn tới 10 đồng. */
  function roundPrice(price, perPixel) {
    if (!(perPixel > 0)) return price;
    const step = 10 ** Math.floor(Math.log10(perPixel));
    return Number((Math.round(price / step) * step).toPrecision(12));
  }

  /* Nam châm: giá mở/cao/thấp/đóng của nến gần con trỏ nhất; null nếu không giá nào đủ gần. */
  function magnetPrice(candle, y, yOf) {
    let best = null;
    let distance = MAGNET;
    for (const key of ["high", "low", "close", "open"]) {
      const at = candle ? yOf(candle[key]) : null;
      if (!finite(at) || Math.abs(at - y) >= distance) continue;
      best = candle[key];
      distance = Math.abs(at - y);
    }
    return best;
  }

  /* Khoảng cách từ nến a tới nến b (số thứ tự nến, giá): đổi bao nhiêu, mấy nến, mấy ngày lịch, tổng khối lượng. */
  function measure(a, b, candles, axis) {
    const [from, to] = [Math.min(a.i, b.i), Math.max(a.i, b.i)];
    let volume = 0;
    for (let i = Math.max(0, Math.ceil(from)); i <= Math.min(to, candles.length - 1); i++) volume += candles[i].volume || 0;
    return {
      change: b.p - a.p,
      pct: a.p ? ((b.p - a.p) / a.p) * 100 : null,
      bars: Math.round(b.i - a.i),
      days: Math.round((toTime(to, axis) - toTime(from, axis)) / DAY),
      volume,
    };
  }

  /* Lãi/lỗ so với giá vào (%), và lãi gấp mấy lần lỗ (null khi cắt lỗ trùng giá vào). */
  function positionStats(entry, stop, target) {
    const pct = (p) => (entry ? ((p - entry) / entry) * 100 : null);
    const risk = Math.abs(entry - stop);
    return { stop: pct(stop), target: pct(target), ratio: risk > 0 ? Math.abs(target - entry) / risk : null };
  }

  /* Giữ chốt lời và cắt lỗ ở hai phía của giá vào khi kéo chấm thứ k tới giá p. prices = [vào, cắt lỗ, chốt lời]. */
  function keepSides(prices, k, p) {
    const [entry, stop, target] = prices;
    if (k === 0) return clamp(p, Math.min(stop, target), Math.max(stop, target));
    const other = k === 1 ? target : stop;
    return other >= entry ? Math.min(p, entry) : Math.max(p, entry);
  }

  /* ---------- Hình học trên màn hình ---------- */

  function distanceToSegment(x, y, a, b) {
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const len = dx * dx + dy * dy;
    const k = len ? clamp(((x - a.x) * dx + (y - a.y) * dy) / len, 0, 1) : 0;
    return Math.hypot(x - a.x - k * dx, y - a.y - k * dy);
  }

  /* Bỏ bớt điểm của nét cọ mà hình dáng lệch không quá `tolerance` px (Douglas–Peucker). */
  function simplify(points, tolerance) {
    if (points.length < 3) return points;
    const last = points.length - 1;
    let far = 0;
    let at = 0;
    for (let k = 1; k < last; k++) {
      const distance = distanceToSegment(points[k].x, points[k].y, points[0], points[last]);
      if (distance > far) [far, at] = [distance, k];
    }
    if (far <= tolerance) return [points[0], points[last]];
    return [...simplify(points.slice(0, at + 1), tolerance).slice(0, -1), ...simplify(points.slice(at), tolerance)];
  }

  /* Điểm cuối của tia từ a qua b, kéo tới mép khung. */
  function rayEnd(a, b, v) {
    const dx = b.x - a.x;
    if (Math.abs(dx) < 0.5) return { x: b.x, y: b.y >= a.y ? Math.max(b.y, v.height) : Math.min(b.y, 0) };
    const x = dx > 0 ? Math.max(b.x, v.width) : Math.min(b.x, 0);
    return { x, y: a.y + ((b.y - a.y) / dx) * (x - a.x) };
  }

  /* Điểm (x, y) có nằm trong đa giác không (đếm số cạnh cắt tia ngang). */
  function insidePolygon(poly, x, y) {
    let inside = false;
    for (let k = 0, j = poly.length - 1; k < poly.length; j = k++) {
      const [p, q] = [poly[k], poly[j]];
      if (p.y > y !== q.y > y && x < ((q.x - p.x) * (y - p.y)) / (q.y - p.y) + p.x) inside = !inside;
    }
    return inside;
  }

  /* Độ lệch dọc (px) từ đường thẳng qua a, b tới điểm c, đo tại hoành độ của c: bề rộng của kênh song song. */
  function offsetFromLine(a, b, c) {
    const k = Math.abs(b.x - a.x) < 0.5 ? 0.5 : (c.x - a.x) / (b.x - a.x);
    return c.y - (a.y + k * (b.y - a.y));
  }

  /* Hình → nét, ô tô màu, chữ, chấm kéo được; dùng chung cho vẽ và dò chuột để thấy gì bấm được nấy.
   * pts: các điểm đã đổi ra { x, y, i, p }; v: { width, height, y(giá), textWidth(chữ) }; note: dòng số đo kèm theo.
   * Hình ba điểm đang vẽ dở mới có hai điểm (c chưa có): chỉ vẽ cạnh đầu. */
  function shapeOf(d, pts, v, note) {
    const [a, b, c] = pts;
    const out = { lines: [], fills: [], texts: [], handles: pts, area: null };
    const line = (points, more) => out.lines.push({ pts: points, ...more });
    const label = (text, x, y, more) => out.texts.push({ text, x, y, ...more });
    const box = (p, q, color, alpha) =>
      out.fills.push({ x: Math.min(p.x, q.x), y: Math.min(p.y, q.y), w: Math.abs(p.x - q.x), h: Math.abs(p.y - q.y), color, alpha });
    const area = (poly, alpha) => out.fills.push({ poly, alpha });
    // Tên ở từng điểm của mẫu hình (A, B, "Đầu", "(3)"...): điểm cao hơn điểm liền trước thì tên ở trên, thấp hơn thì ở dưới; điểm
    // đầu so với điểm sau nó. Tên rỗng thì bỏ. Điểm chưa bấm tới (đang vẽ dở) thì chưa có tên.
    const marks = (names) => names.forEach((name, k) => {
      const p = pts[k];
      const near = k ? pts[k - 1] : pts[1];
      if (!name || !p) return;
      label(name, p.x, p.y, { align: "center", side: !near || p.y <= near.y ? "above" : "below", size: 13, bold: true, plain: true, gap: 6 });
    });
    // Tỉ lệ hai chân sóng theo giá (top ÷ bottom), ghi giữa nét đứt nối p – q, như TradingView. Chân dưới bằng 0 thì không ghi.
    const leg = (p, q) => Math.abs(q.p - p.p);
    const span = (p, q, top, bottom) => {
      if (!p || !q || !bottom) return;
      line([p, q], { dash: true, alpha: 0.6 });
      label(fmt.num(top / bottom, 3), (p.x + q.x) / 2, (p.y + q.y) / 2, { align: "center", size: 11 });
    };
    const levels = (ratios, priceOf, left) => { // các mức Fibonacci: đường ngang từ `left` tới mép phải, nhãn tỉ lệ (giá)
      let last = null;
      for (const ratio of ratios) {
        const price = priceOf(ratio);
        const y = v.y(price);
        if (!finite(y)) continue;
        if (left < v.width) line([{ x: left, y }, { x: v.width, y }], { alpha: ratio % 1 ? 0.7 : 1 });
        if (last !== null && Math.abs(y - last) < 14) continue; // sóng ngắn: bỏ bớt nhãn cho khỏi đè nhau
        last = y;
        label(`${fmt.num(ratio, 3)} (${say(price)})`, left + 4, y, { side: "above", size: 11, plain: true });
      }
    };

    if (d.tool === "trend" || d.tool === "ray" || d.tool === "extended") {
      line([d.tool === "extended" ? rayEnd(b, a, v) : a, d.tool === "trend" ? b : rayEnd(a, b, v)]);
      if (note) label(note, b.x + (b.x >= a.x ? 10 : -10), b.y, { align: b.x >= a.x ? "left" : "right", keep: true });
    } else if (d.tool === "hline") {
      line([{ x: 0, y: a.y }, { x: v.width, y: a.y }]);
    } else if (d.tool === "hray") {
      line([a, { x: Math.max(a.x, v.width), y: a.y }]);
    } else if (d.tool === "channel") {
      line([a, b]);
      if (c) {
        const dy = offsetFromLine(a, b, c);
        const [a2, b2] = [{ x: a.x, y: a.y + dy }, { x: b.x, y: b.y + dy }];
        area([a, b, b2, a2], 0.12);
        line([a2, b2]);
        line([{ x: a.x, y: a.y + dy / 2 }, { x: b.x, y: b.y + dy / 2 }], { dash: true, alpha: 0.6 }); // đường giữa kênh
      }
    } else if (d.tool === "fibext") {
      line(c ? [a, b, c] : [a, b], { dash: true, alpha: 0.6 });
      if (c) levels(FIB_EXT, (ratio) => c.p + ratio * (b.p - a.p), Math.max(0, c.x));
    } else if (d.tool === "fibtime") {
      line([a, b], { dash: true, alpha: 0.5 });
      const step = b.x - a.x;
      if (Math.abs(step) >= 1) {
        for (const k of FIB_TIME) {
          const x = a.x + k * step;
          if (x < 0 || x > v.width) continue;
          line([{ x, y: 0 }, { x, y: v.height }], { alpha: k > 1 ? 0.7 : 1 });
          label(String(k), x + 3, 0, { side: "below", size: 11, plain: true, gap: 4 });
        }
      }
    } else if (d.tool === "arrow") {
      line([a, b], { arrow: true });
    } else if (d.tool === "ellipse") {
      const [cx, cy, rx, ry] = [(a.x + b.x) / 2, (a.y + b.y) / 2, Math.abs(b.x - a.x) / 2, Math.abs(b.y - a.y) / 2];
      const ring = Array.from({ length: RING + 1 }, (_, k) => ({
        x: cx + rx * Math.cos((k / RING) * 2 * Math.PI),
        y: cy + ry * Math.sin((k / RING) * 2 * Math.PI),
      }));
      area(ring, 0.14);
      line(ring);
    } else if (d.tool === "triangle") {
      if (c) {
        area([a, b, c], 0.14);
        line([a, b, c, a]);
      } else {
        line([a, b]);
      }
    } else if (d.tool === "abcd") {
      line(pts);
      span(a, c, c && leg(b, c), leg(a, b)); // C hồi bao nhiêu phần sóng AB
      span(b, pts[3], pts[3] && leg(c, pts[3]), c && leg(b, c)); // CD dài bằng mấy lần BC
      marks(["A", "B", "C", "D"]);
    } else if (d.tool === "xabcd") {
      const [x, A, B, C, D] = pts;
      if (B) area([x, A, B], 0.12);
      if (D) area([B, C, D], 0.12);
      line(pts);
      span(x, B, B && leg(A, B), leg(x, A));
      span(A, C, C && leg(B, C), B && leg(A, B));
      span(B, D, D && leg(C, D), C && leg(B, C));
      span(x, D, D && leg(A, D), leg(x, A)); // D hồi bao nhiêu phần sóng XA
      marks(["X", "A", "B", "C", "D"]);
    } else if (d.tool === "hs") {
      const [start, left, neck1, head, neck2, right, end] = pts;
      if (neck1) area([start, left, neck1], 0.12); // tô vai trái, đầu, vai phải: phần nằm giữa đường giá và chân cổ
      if (neck2) area([neck1, head, neck2], 0.12);
      if (end) area([neck2, right, end], 0.12);
      line(pts);
      if (neck2 && Math.abs(neck2.x - neck1.x) >= 1) {
        // Đường viền cổ: qua hai chân cổ, kéo dài từ điểm đầu tới điểm cuối của mẫu hình.
        const at = (x) => neck1.y + ((neck2.y - neck1.y) * (x - neck1.x)) / (neck2.x - neck1.x);
        const [from, to] = [Math.min(start.x, neck1.x), Math.max((end || neck2).x, neck2.x)];
        line([{ x: from, y: at(from) }, { x: to, y: at(to) }]);
      }
      marks(["", "Vai trái", "", "Đầu", "", "Vai phải", ""]);
    } else if (d.tool === "elliott" || d.tool === "elliottabc") {
      line(pts);
      marks(d.tool === "elliott" ? ["", "(1)", "(2)", "(3)", "(4)", "(5)"] : ["", "(A)", "(B)", "(C)"]);
    } else if (d.tool === "vline") {
      line([{ x: a.x, y: 0 }, { x: a.x, y: v.height }]);
    } else if (d.tool === "rect") {
      box(a, b, undefined, 0.14);
      line([a, { x: b.x, y: a.y }, b, { x: a.x, y: b.y }, a]);
    } else if (d.tool === "fib") {
      line([a, b], { dash: true, alpha: 0.6 });
      levels(FIB, (ratio) => b.p - ratio * (b.p - a.p), Math.max(0, Math.min(a.x, b.x)));
    } else if (d.tool === "wave") {
      line(pts);
      pts.slice(1).forEach((p, k) => {
        label(String(k + 1), p.x, p.y, { align: "center", side: p.y <= pts[k].y ? "above" : "below", size: 13, bold: true, plain: true, gap: 6 });
      });
    } else if (d.tool === "brush") {
      line(pts, { smooth: true });
      out.handles = [];
    } else if (d.tool === "position") {
      const right = Math.max(b.x, c.x);
      const stats = positionStats(a.p, b.p, c.p);
      const row = (p, color) => line([{ x: a.x, y: p.y }, { x: right, y: p.y }], { color });
      box(a, { x: right, y: c.y }, UP, 0.16);
      box(a, { x: right, y: b.y }, DOWN, 0.16);
      row(c, UP);
      row(b, DOWN);
      row(a, "#d1d4dc");
      const [win, lose] = c.p >= a.p ? ["above", "below"] : ["below", "above"];
      label(`Chốt lời ${say(c.p)} (${fmt.pct(stats.target)})`, a.x, c.y, { side: win, color: UP });
      label(`Cắt lỗ ${say(b.p)} (${fmt.pct(stats.stop)})`, a.x, b.y, { side: lose, color: DOWN });
      label(`Vào ${say(a.p)} · Lãi/lỗ ${stats.ratio === null ? "—" : fmt.num(stats.ratio, 2)}`, a.x + 4, a.y, { side: win, color: "#d1d4dc", plain: true });
      out.handles = [a, { ...b, x: right }, { ...c, x: right }];
    } else if (d.tool === "text") {
      const rows = String(d.text || "").split("\n");
      const w = Math.max(...rows.map((r) => v.textWidth(r))) + 12;
      out.area = { x: a.x, y: a.y, w, h: rows.length * 18 + 6 };
      out.handles = [];
      label(rows, a.x, a.y, { side: "box", size: 13 });
    } else if (d.tool === "ruler") {
      const color = b.p >= a.p ? UP : DOWN;
      const mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
      box(a, b, color, 0.16);
      line([{ x: mid.x, y: a.y }, { x: mid.x, y: b.y }], { color, arrow: true });
      line([{ x: a.x, y: mid.y }, { x: b.x, y: mid.y }], { color, arrow: true });
      if (note) label(note, mid.x, b.y, { align: "center", side: b.y <= a.y ? "above" : "below", color, keep: true, gap: 6 });
      out.handles = [];
    }
    return out;
  }

  /* Con trỏ có trúng hình không. Chỉ tính đường viền, không tính phần ruột của khung tô màu: khung lớn mà ruột cũng
   * bắt chuột thì không kéo biểu đồ được nữa. */
  function hitShape(shape, x, y, tolerance) {
    const { area } = shape;
    if (area && x >= area.x && x <= area.x + area.w && y >= area.y && y <= area.y + area.h) return true;
    return shape.lines.some((l) => l.pts.some((p, k) => k && distanceToSegment(x, y, l.pts[k - 1], p) <= tolerance));
  }

  /* Con trỏ có nằm trên hình không, kể cả trong ruột ô tô màu: chỉ để hiện số, không phải để kéo. */
  const overShape = (shape, x, y, tolerance) =>
    hitShape(shape, x, y, tolerance) ||
    shape.fills.some((f) => (f.poly ? insidePolygon(f.poly, x, y) : x >= f.x && x <= f.x + f.w && y >= f.y && y <= f.y + f.h));

  /* ---------- Vẽ lên canvas ---------- */

  function drawText(ctx, t, color, v) {
    const rows = Array.isArray(t.text) ? t.text : [t.text];
    const size = t.size || 12;
    const lineH = size + 5;
    const [padX, padY] = t.plain ? [0, 0] : [6, 3];
    ctx.font = `${t.bold ? "bold " : ""}${size}px ${FONT}`;
    const w = Math.max(...rows.map((r) => ctx.measureText(r).width)) + padX * 2;
    const h = rows.length * lineH + padY * 2;
    const gap = t.gap ?? (t.plain ? 1 : 4);
    let x = t.align === "center" ? t.x - w / 2 : t.align === "right" ? t.x - w : t.x;
    let y = t.side === "above" ? t.y - h - gap : t.side === "below" ? t.y + gap : t.side === "box" ? t.y : t.y - h / 2;
    if (t.keep) {
      x = clamp(x, 2, Math.max(2, v.width - w - 2));
      y = clamp(y, 2, Math.max(2, v.height - h - 2));
    }
    if (!t.plain) {
      ctx.fillStyle = withAlpha(panel(), 0.88);
      ctx.fillRect(x, y, w, h);
    }
    ctx.fillStyle = ink(t.color || color);
    ctx.textBaseline = "middle";
    ctx.textAlign = "left";
    rows.forEach((r, k) => ctx.fillText(r, x + padX, y + padY + lineH * (k + 0.5)));
  }

  function trace(ctx, { pts, smooth }) {
    ctx.beginPath();
    ctx.moveTo(pts[0].x, pts[0].y);
    for (let k = 1; k < pts.length; k++) {
      if (smooth && k < pts.length - 1) {
        ctx.quadraticCurveTo(pts[k].x, pts[k].y, (pts[k].x + pts[k + 1].x) / 2, (pts[k].y + pts[k + 1].y) / 2);
      } else {
        ctx.lineTo(pts[k].x, pts[k].y);
      }
    }
  }

  function drawShape(ctx, shape, d, active, v) {
    ctx.lineJoin = ctx.lineCap = "round";
    for (const f of shape.fills) {
      ctx.fillStyle = withAlpha(f.color || d.color, f.alpha);
      if (!f.poly) {
        ctx.fillRect(f.x, f.y, f.w, f.h);
        continue;
      }
      ctx.beginPath();
      f.poly.forEach((p, k) => (k ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
      ctx.closePath();
      ctx.fill();
    }
    for (const l of shape.lines) {
      if (active) { // quầng sáng: biết hình nào đang được chọn, kể cả nét cọ không có chấm
        ctx.setLineDash([]);
        ctx.lineWidth = d.width + 6;
        ctx.strokeStyle = withAlpha(l.color || d.color, 0.18);
        trace(ctx, l);
        ctx.stroke();
      }
      ctx.setLineDash(l.dash ? [5, 4] : []);
      ctx.lineWidth = l.color ? 1 : d.width;
      ctx.strokeStyle = withAlpha(l.color || d.color, l.alpha ?? 1);
      trace(ctx, l);
      ctx.stroke();
      if (l.arrow) {
        const [from, to] = [l.pts[0], l.pts[1]];
        if (Math.hypot(to.x - from.x, to.y - from.y) < 10) continue;
        const angle = Math.atan2(to.y - from.y, to.x - from.x);
        const size = l.color ? 8 : 6 + 3 * d.width; // mũi tên vẽ tay to theo độ dày nét
        ctx.beginPath();
        for (const turn of [2.6, -2.6]) {
          ctx.moveTo(to.x, to.y);
          ctx.lineTo(to.x + size * Math.cos(angle + turn), to.y + size * Math.sin(angle + turn));
        }
        ctx.stroke();
      }
    }
    ctx.setLineDash([]);
    for (const t of shape.texts) drawText(ctx, t, d.color, v);
    if (!active) return;
    if (shape.area) {
      ctx.lineWidth = 1;
      ctx.strokeStyle = withAlpha(d.color, 0.7);
      ctx.strokeRect(shape.area.x - 0.5, shape.area.y - 0.5, shape.area.w + 1, shape.area.h + 1);
    }
    for (const h of shape.handles) {
      ctx.beginPath();
      ctx.arc(h.x, h.y, 4.5, 0, Math.PI * 2);
      ctx.fillStyle = panel();
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = d.color;
      ctx.stroke();
    }
  }

  /* ---------- Bản lưu ---------- */

  /* Đọc danh sách hình đã lưu; hình nào hỏng thì bỏ riêng hình đó. */
  function readDrawings(value) {
    if (!Array.isArray(value)) return [];
    const out = [];
    for (const d of value) {
      const tool = d && typeof d === "object" && Object.hasOwn(TOOLS, d.tool) ? TOOLS[d.tool] : null;
      if (!tool || tool.temp || !Array.isArray(d.points)) continue;
      if (d.points.length < tool.stored[0] || d.points.length > tool.stored[1]) continue;
      if (!d.points.every((p) => p && finite(p.t) && finite(p.p))) continue;
      if (d.tool === "text" && !(typeof d.text === "string" && d.text.trim())) continue;
      const clean = {
        tool: d.tool,
        points: d.points.map((p) => (finite(p.f) ? { t: p.t, p: p.p, f: p.f } : { t: p.t, p: p.p })),
        color: HEX.test(d.color) ? d.color : "#64b5f6",
        width: [1, 2, 3, 4].includes(d.width) ? d.width : 2,
        res: typeof d.res === "string" ? d.res : "D",
      };
      if (d.tool === "text") clean.text = d.text.slice(0, TEXT_MAX);
      out.push(clean);
    }
    return out;
  }

  function readPrefs(value, wide) {
    const v = value && typeof value === "object" ? value : {};
    const flag = (key, fallback) => (typeof v[key] === "boolean" ? v[key] : fallback);
    return {
      open: flag("open", wide), // màn hình hẹp: mở sẵn thì mất một phần mười bề ngang biểu đồ
      magnet: flag("magnet", true),
      locked: flag("locked", false),
      color: HEX.test(v.color) ? v.color : "#64b5f6",
      width: [1, 2, 3, 4].includes(v.width) ? v.width : 2,
    };
  }

  const load = (key) => {
    try { return JSON.parse(localStorage.getItem(key) || "null"); } catch (_) { return null; }
  };

  const keyOf = (tab, ticker) => `${tabKey(STORE, tab)}.${ticker}`;

  /* Hình vẽ của từng tab, mọi mã, cho chart-tabs.js. Trình duyệt hết chỗ lưu thì ném lỗi. */
  const store = {
    keys(tab) {
      const all = Array.from({ length: localStorage.length }, (_, i) => localStorage.key(i));
      return all.filter((key) => key.startsWith(keyOf(tab, "")));
    },
    blank() { /* tab mới chưa có khóa nào nên đã trống */ },
    /* Tab của mã `ticker` tách từ tab khác: hình đã vẽ cho mã đó ở đồ thị `from`, không có thì ở đồ thị cùng khung thời gian (alike). */
    carry(from, to, ticker, alike) {
      const saved = [from, ...alike].map((id) => localStorage.getItem(keyOf(id, ticker))).find(Boolean);
      if (saved) localStorage.setItem(keyOf(to, ticker), saved);
    },
    beside() { /* khung phụ có hình vẽ riêng: đường vẽ ở khung Ngày đem sang khung Tháng thì chỉ còn dài vài nến */ },
    copy(from, to) {
      for (const key of store.keys(from)) {
        localStorage.setItem(keyOf(to, key.slice(keyOf(from, "").length)), localStorage.getItem(key));
      }
    },
    drop(tab) {
      for (const key of store.keys(tab)) localStorage.removeItem(key);
    },
  };

  /**
   * create({ chart, series, wrap, surface, body, bar, toggle, isActive }) – chưa có hình nào, open(tab, ticker) mới nạp.
   *   series:  series nến (gắn hình vẽ, đổi giá ↔ tọa độ)
   *   wrap:    khung chứa biểu đồ và chú thích;  surface: phần tử thư viện vẽ vào
   *   body:    khung chứa cả thanh công cụ lẫn biểu đồ (đặt bảng "Thêm")
   *   bar:     thanh công cụ;  toggle: nút "Vẽ" bật / tắt thanh
   *   isActive: ô biểu đồ này có đang được chọn không
   *   settle(hình, { indexOf, timeOf }) (không bắt buộc, chỉ trang backtest dùng): được sửa hình vừa vẽ hoặc vừa kéo xong
   *   trước khi lưu; onChange() (không bắt buộc): chạy sau mỗi lần trạng thái hình vẽ đổi.
   * Trả về { setData(candles, times, res), open(tab, ticker), shapes(tool), release(), take(tool) }.
   */
  let prefs = null; // màu, nam châm, khóa...: chung cho mọi ô biểu đồ trên trang
  let clipboard = null; // bản lưu của hình vừa sao chép hoặc cắt: chung mọi ô, dán sang ô, khung, mã khác được; tải lại trang thì mất

  function create({ chart, series, wrap, surface, body, bar, toggle, isActive, settle = () => {}, onChange = () => {} }) {
    prefs = prefs || readPrefs(load(PREFS), innerWidth > 720);
    let tab = null; // tab và mã đang hiện, chọn bộ hình nào được dùng
    let ticker = "";
    const ruleCtx = document.createElement("canvas").getContext("2d"); // chỉ để đo bề rộng chữ
    let data = { candles: [], axis: makeTimeAxis([], "D"), res: "D" };
    let list = []; // các hình của mã đang xem, ở tab đang mở
    let undo = []; // bản chụp `list` trước mỗi thay đổi
    let selected = null;
    let hovered = null; // hình đang có con trỏ: hiện số đi kèm
    let tool = null; // công cụ đang cầm; null = con trỏ
    let draft = null; // hình đang vẽ dở, điểm cuối chạy theo con trỏ
    let ruler = null; // kết quả đo, chỉ hiện tới lần bấm kế tiếp
    let press = null; // chỗ vừa nhấn xuống khi đang vẽ: nhấn - kéo - thả cũng là hai điểm
    let drag = null; // đang kéo hình hoặc kéo chấm
    let hidden = false; // không nhớ qua lần mở sau: quên mất là tưởng hình đã bị xóa

    const savePrefs = () => {
      try { localStorage.setItem(PREFS, JSON.stringify(prefs)); } catch (_) { /* không nhớ được thì thôi */ }
    };

    function save() {
      try {
        if (list.length) localStorage.setItem(keyOf(tab, ticker), JSON.stringify(list));
        else localStorage.removeItem(keyOf(tab, ticker));
      } catch (_) {
        toast("Trình duyệt không cho lưu: hình vẽ sẽ mất khi đóng trang.");
      }
    }

    /* Mọi thay đổi đi qua đây: chụp lại để hoàn tác, sửa, rồi lưu. */
    function change(fn) {
      undo.push(JSON.stringify(list));
      if (undo.length > UNDO_MAX) undo.shift();
      fn();
      save();
      sync();
    }

    function undoLast() {
      if (!undo.length) return;
      list = readDrawings(JSON.parse(undo.pop()));
      selected = null;
      save();
      sync();
    }

    /* ---------- Đổi qua lại giữa nến, giá và tọa độ ---------- */

    function view() {
      const ts = chart.timeScale();
      const x0 = data.axis.length ? ts.logicalToCoordinate(0) : null;
      const x1 = data.axis.length ? ts.logicalToCoordinate(1) : null;
      const pane = chart.panes()[0];
      if (x0 === null || x1 === null || !pane) return null;
      const step = x1 - x0;
      return {
        step,
        width: ts.width(),
        height: pane.getHeight(),
        x: (i) => x0 + i * step,
        y: (p) => series.priceToCoordinate(p),
        index: (x) => (x - x0) / step,
        price: (y) => series.coordinateToPrice(y),
        textWidth(text) {
          ruleCtx.font = `13px ${FONT}`;
          return ruleCtx.measureText(text).width;
        },
      };
    }

    const indexOf = (point) => toIndex(point.t, data.axis, data.res);
    const places = { indexOf, timeOf: (i) => toTime(i, data.axis) };

    /* Vị trí con trỏ trong pane nến; null khi chưa có nến. */
    function locate(e) {
      const v = view();
      if (!v) return null;
      const r = surface.getBoundingClientRect();
      const x = e.clientX - r.left;
      const y = e.clientY - r.top;
      return { v, x, y, inside: x >= 0 && x <= v.width && y >= 0 && y <= v.height };
    }

    /* Điểm của hình tại con trỏ: bám vào nến, giá làm tròn hoặc hút vào giá của nến. */
    function pointAt({ v, x, y }, kind) {
      const exact = clamp(v.index(x), 0, data.axis.length - 1 + FUTURE);
      const i = Math.round(exact);
      const top = clamp(y, 0, v.height);
      const price = v.price(top);
      const t = toTime(i, data.axis);
      if (kind === "brush") return { t, p: price, f: Math.round((exact - i) * 100) / 100 };
      const snapped = prefs.magnet && kind !== "text" ? magnetPrice(data.candles[i], top, v.y) : null;
      return { t, p: snapped ?? roundPrice(price, Math.abs(v.price(top + 1) - price)) };
    }

    function place(d, v, noted) {
      const pts = d.points.map((p) => {
        const i = indexOf(p);
        return { i, p: p.p, x: v.x(i + (d.res === data.res ? p.f || 0 : 0)), y: v.y(p.p) };
      });
      if (!pts.every((p) => finite(p.x) && finite(p.y))) return null;
      return shapeOf(d, pts, v, noted ? noteOf(d, pts) : null);
    }

    /* Số đo kèm theo: thước luôn có, đường xu hướng thì chỉ khi đang vẽ hoặc đang chọn. */
    function noteOf(d, pts) {
      if (!["trend", "ray", "extended", "ruler"].includes(d.tool)) return null;
      const m = measure(pts[0], pts[1], data.candles, data.axis);
      const bars = `${fmt.num(m.bars, 0)} nến`;
      if (d.tool !== "ruler") return `${fmt.pct(m.pct)} · ${bars}`;
      return [
        `${m.change > 0 ? "+" : ""}${say2(m.change)} (${fmt.pct(m.pct)})`,
        `${bars} · ${fmt.num(m.days, 0)} ngày`,
        ...(m.volume ? [`Khối lượng ${fmt.compact(m.volume)}`] : []),
      ];
    }
    const say2 = (v) => fmt.num(v, Math.abs(v) >= 100 ? 0 : 2);

    /* Khung lãi/lỗ lưu ba điểm: giá vào, cắt lỗ, chốt lời; hai điểm sau chung mép phải. Vẽ chỉ cần bấm hai điểm,
     * chốt lời tự đặt xa gấp REWARD lần cắt lỗ. */
    function fullPosition([entry, stop]) {
      const t = toTime(Math.max(indexOf(stop), indexOf(entry) + BOX_BARS), data.axis);
      const target = Number((entry.p + REWARD * (entry.p - stop.p)).toPrecision(12));
      return [entry, { t, p: stop.p }, { t, p: target }];
    }

    const shownDraft = () => (draft.tool === "position" ? { ...draft, points: fullPosition(draft.points) } : draft);

    /* ---------- Vẽ ---------- */

    const layer = {
      redraw() {},
      attached({ requestUpdate }) { layer.redraw = requestUpdate; },
      detached() { layer.redraw = () => {}; },
      updateAllViews() {},
      paneViews: () => views,
      // Đường ngang, tia ngang ghi giá lên trục giá; đường dọc ghi ngày lên trục thời gian.
      priceAxisViews: () =>
        tagged("hline", "hray").map((d) => ({
          coordinate: () => series.priceToCoordinate(d.points[0].p) ?? -100,
          text: () => say(d.points[0].p),
          textColor: () => textOn(d.color),
          backColor: () => d.color,
        })),
      timeAxisViews: () => {
        const v = view();
        return tagged("vline").map((d) => ({
          coordinate: () => (v ? v.x(indexOf(d.points[0])) : -100),
          text: () => root.ChartIndicators.barLabel(toTime(Math.max(0, indexOf(d.points[0])), data.axis), data.res),
          textColor: () => textOn(d.color),
          backColor: () => d.color,
        }));
      },
    };
    const shown = () => (hidden ? [] : list);
    const tagged = (...kinds) => (data.axis.length ? [...shown(), ...(draft ? [draft] : [])].filter((d) => kinds.includes(d.tool)) : []);
    const views = [
      {
        zOrder: () => "top",
        renderer: () => ({
          draw: (target) =>
            target.useMediaCoordinateSpace(({ context }) => {
              const v = view();
              if (!v) return;
              const draw = (d, active) => {
                const shape = place(d, v, active);
                if (shape && !active && d !== hovered && QUIET.includes(d.tool)) shape.texts = [];
                if (shape) drawShape(context, shape, d, active && d.tool !== "ruler", v);
              };
              for (const d of shown()) if (d !== selected) draw(d, false);
              if (selected && !hidden) draw(selected, true);
              if (draft) draw(shownDraft(), draft.tool !== "brush");
              if (ruler) draw(ruler, true);
            }),
        }),
      },
    ];
    series.attachPrimitive(layer);

    /* ---------- Phần nổi trên biểu đồ: gợi ý, thanh sửa hình, thông báo ---------- */

    const add = (parent, tag, className) => {
      const node = document.createElement(tag);
      node.className = className;
      node.hidden = true;
      parent.appendChild(node);
      return node;
    };
    const hintBox = add(wrap, "div", "draw-hint");
    const editBox = add(wrap, "div", "draw-edit");
    const toastBox = add(wrap, "div", "draw-toast");
    const menu = document.getElementById("draw-menu") || add(body, "div", "draw-menu"); // ô nào tạo trước thì các ô sau dùng chung
    toastBox.setAttribute("role", "status");
    menu.id = "draw-menu";

    editBox.innerHTML =
      `<span class="de-name"></span>` +
      `<input type="color" title="Màu" aria-label="Màu hình vẽ">` +
      `<select title="Độ dày nét" aria-label="Độ dày nét">${[1, 2, 3, 4].map((w) => `<option value="${w}">${w} px</option>`).join("")}</select>` +
      `<button type="button" data-act="retext">Sửa chữ</button>` +
      `<button type="button" data-act="copy" title="Sao chép hình này (Ctrl+C), dán bằng Ctrl+V">Sao chép</button>` +
      `<button type="button" data-act="cut" title="Cắt hình này (Ctrl+X), dán bằng Ctrl+V">Cắt</button>` +
      `<button type="button" data-act="delete" title="Xóa hình này (phím Delete)">Xóa</button>`;
    const colorInput = editBox.querySelector("input");
    const widthInput = editBox.querySelector("select");

    let toastTimer = 0;
    function toast(message, undoable) {
      toastBox.innerHTML = `<span>${esc(message)}</span>` + (undoable ? `<button type="button">Hoàn tác</button>` : "");
      toastBox.hidden = false;
      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => { toastBox.hidden = true; }, 6000);
    }
    toastBox.addEventListener("click", (e) => {
      if (!e.target.closest("button")) return;
      toastBox.hidden = true;
      undoLast();
    });

    /* Đồng bộ nút, gợi ý và thanh sửa hình với trạng thái hiện tại, rồi vẽ lại. */
    function sync() {
      if (isActive()) syncBar();
      syncBoxes();
      layer.redraw();
      onChange();
    }

    function syncBar() {
      bar.hidden = !prefs.open;
      toggle.setAttribute("aria-pressed", String(prefs.open));
      toggle.classList.toggle("active", prefs.open);
      body.classList.toggle("drawing", !!tool); // cả trang: sang ô nào cũng thấy đang cầm công cụ
      const mark = (node, on) => node.setAttribute("aria-pressed", String(on));
      bar.querySelectorAll("[data-tool]").forEach((b) => mark(b, (b.dataset.tool || null) === tool));
      mark(bar.querySelector("[data-act=magnet]"), prefs.magnet);
      const more = bar.querySelector("[data-act=more]");
      mark(more, MORE_TOOLS.includes(tool));
      more.classList.toggle("flag", hidden || prefs.locked); // chấm nhắc: đang ẩn hoặc đang khóa hình
      more.setAttribute("aria-expanded", String(!menu.hidden));
      const trash = bar.querySelector("[data-act=trash]");
      trash.disabled = !list.length;
      trash.title = selected ? "Xóa hình đang chọn (phím Delete)" : `Xóa tất cả hình vẽ của mã này${list.length ? ` (${list.length})` : ""}`;
    }

    function syncBoxes() {
      hintBox.hidden = !tool;
      if (tool) hintBox.textContent = `${TOOLS[tool].hint} · chuột phải để ${tool === "wave" ? "kết thúc" : "thôi"}`;

      editBox.hidden = !selected || !!tool || hidden;
      if (selected) {
        const fixedColor = selected.tool === "position"; // xanh lãi, đỏ lỗ: không cho đổi
        editBox.querySelector(".de-name").textContent = TOOLS[selected.tool].name;
        colorInput.hidden = fixedColor;
        widthInput.hidden = fixedColor || selected.tool === "text";
        colorInput.value = selected.color;
        widthInput.value = String(selected.width);
        editBox.querySelector("[data-act=retext]").hidden = selected.tool !== "text";
      }
    }

    function select(d) {
      if (selected === d) return;
      selected = d;
      sync();
    }

    function setTool(next) {
      tool = next;
      draft = press = null;
      if (next) {
        selected = ruler = null;
        hidden = false; // cầm công cụ mà hình đang ẩn thì vẽ xong không thấy gì
      }
      sync();
    }

    function remove(d) {
      change(() => {
        list.splice(list.indexOf(d), 1);
        selected = null;
      });
    }

    function removeAll() {
      const count = list.length;
      change(() => { list = []; });
      toast(`Đã xóa ${count} hình vẽ của ${ticker.split(":").pop()}.`, true);
    }

    /* ---------- Sao chép, cắt, dán ---------- */

    const nameOf = (d) => lower(TOOLS[d.tool].name);

    /* Chép hình đang chọn vào clipboard; cut: rồi xóa nó khỏi biểu đồ (hoàn tác được). false nếu không có hình nào đang chọn. */
    function copy(cut) {
      if (!selected || hidden) return false;
      const d = selected;
      clipboard = JSON.parse(JSON.stringify(d));
      if (!cut) toast(`Đã sao chép ${nameOf(d)}. Ctrl+V để dán vào biểu đồ đang chọn.`);
      else {
        remove(d);
        toast(`Đã cắt ${nameOf(d)}. Ctrl+V để dán vào biểu đồ đang chọn.`, true);
      }
      return true;
    }

    /* Dán hình trong clipboard đúng ngày và giá của hình gốc, rồi chọn nó để kéo đi được ngay. */
    function paste() {
      const [d] = clipboard && tab ? readDrawings([clipboard]) : [];
      if (!d) return false;
      hidden = false; // đang ẩn hình mà dán thì không thấy gì
      change(() => list.push(d));
      if (!prefs.locked) select(d);
      const v = view();
      const seen = v && d.points.some((q) => {
        const [x, y] = [v.x(indexOf(q)), v.y(q.p)];
        return finite(x) && finite(y) && x >= 0 && x <= v.width && y >= 0 && y <= v.height;
      });
      toast(`Đã dán ${nameOf(d)} đúng ngày, giá của hình gốc${seen ? "" : ", hiện nằm ngoài vùng đang xem"}.`, true);
      return true;
    }

    /* ---------- Ghi chú ---------- */

    let editor = null; // { box, d, fresh }

    function openEditor(d, fresh) {
      const v = view();
      const shape = v && place({ ...d, text: d.text || " " }, v);
      if (!shape) return;
      const box = document.createElement("textarea");
      box.className = "draw-text";
      box.rows = 2;
      box.maxLength = TEXT_MAX;
      box.value = d.text || "";
      box.placeholder = "Gõ ghi chú, Enter để xong";
      box.setAttribute("aria-label", "Ghi chú trên biểu đồ");
      box.style.left = `${clamp(shape.area.x, 4, Math.max(4, wrap.clientWidth - 230))}px`;
      box.style.top = `${clamp(shape.area.y, 4, Math.max(4, v.height - 60))}px`;
      wrap.appendChild(box);
      editor = { box, d, fresh };
      box.addEventListener("keydown", (e) => {
        if (e.key === "Escape" || (e.key === "Enter" && !e.shiftKey)) {
          e.preventDefault();
          e.stopPropagation(); // Esc ở đây chỉ đóng ô chữ, không thu nhỏ biểu đồ
          closeEditor(e.key === "Enter");
        }
      });
      box.addEventListener("blur", () => closeEditor(true));
      box.focus();
    }

    function closeEditor(keep) {
      if (!editor) return;
      const { box, d, fresh } = editor;
      editor = null; // trước khi gỡ: gỡ ô đang có con trỏ lại sinh ra blur
      const text = box.value.trim();
      box.remove();
      if (!keep || !text || text === d.text) return sync();
      change(() => {
        d.text = text;
        if (fresh) list.push(d);
      });
      if (fresh && !prefs.locked) select(d);
    }

    /* ---------- Vẽ hình mới ---------- */

    const newShape = (kind, points) => ({ tool: kind, points, color: prefs.color, width: prefs.width, res: data.res });

    function finish() {
      const d = draft;
      const kind = tool;
      draft = press = null;
      if (kind === "brush") {
        const v = view();
        const pts = d.points.map((p) => ({ point: p, x: v.x(indexOf(p) + p.f), y: v.y(p.p) }));
        d.points = simplify(pts, 1.2).slice(0, TOOLS.brush.stored[1]).map((p) => p.point);
        if (d.points.length > 1) change(() => list.push(d));
        return sync(); // giữ cọ trong tay: thường phải vẽ vài nét
      }
      setTool(null);
      if (kind === "text") return openEditor(d, true);
      if (kind === "ruler") {
        ruler = d;
        return sync();
      }
      if (kind === "position") d.points = fullPosition(d.points);
      settle(d, places);
      change(() => list.push(d));
      if (!prefs.locked) select(d);
    }

    /* Thôi vẽ. Đang đánh sóng thì chốt các điểm đã bấm (điểm cuối còn chạy theo con trỏ nên bỏ). */
    function stop() {
      if (tool === "wave" && draft && draft.points.length > 2) {
        draft.points.pop();
        return finish();
      }
      if (draft) {
        draft = press = null;
        return sync();
      }
      setTool(null);
    }

    const screenOf = (point, v) => ({ x: v.x(indexOf(point)), y: v.y(point.p) });

    function putPoint(pos) {
      const point = pointAt(pos, tool);
      const { count } = TOOLS[tool];
      if (!draft) {
        ruler = null;
        draft = newShape(tool, [point]);
        if (count === 1) return finish();
        if (tool !== "brush") draft.points.push(point); // điểm này chạy theo con trỏ tới lần bấm sau
      } else {
        const last = draft.points.length - 1;
        // Bấm lại đúng chỗ cũ: với sóng là bấm đúp để kết thúc, với hình hai điểm thì coi như chưa bấm.
        const before = screenOf(draft.points[last - 1], pos.v);
        const now = screenOf(point, pos.v);
        if (Math.hypot(before.x - now.x, before.y - now.y) < DRAG) return tool === "wave" ? stop() : undefined;
        draft.points[last] = point;
        if (count === last + 1) return finish();
        draft.points.push(point);
      }
      press = pos;
      layer.redraw();
    }

    /* ---------- Chọn, kéo hình đã có ---------- */

    function hitTest({ v, x, y }, touch) {
      if (hidden || prefs.locked) return null;
      const tolerance = touch ? HIT_TOUCH : HIT;
      const order = [...(selected ? [selected] : []), ...[...list].reverse().filter((d) => d !== selected)];
      for (const d of order) {
        const shape = place(d, v);
        if (!shape) continue;
        const handle = d === selected ? shape.handles.findIndex((h) => Math.hypot(h.x - x, h.y - y) <= tolerance + 3) : -1;
        if (handle >= 0 || hitShape(shape, x, y, tolerance)) return { d, handle };
      }
      return null;
    }

    function moveDrag(pos) {
      const { d, handle, from, points } = drag;
      if (!drag.moved) {
        if (Math.hypot(pos.x - from.x, pos.y - from.y) < DRAG) return;
        drag.moved = true;
        undo.push(drag.before);
        if (undo.length > UNDO_MAX) undo.shift();
      }
      if (handle >= 0) {
        const point = pointAt(pos, d.tool);
        if (d.tool !== "position") {
          d.points = points.map((q, k) => (k === handle ? point : q));
        } else {
          const entry = indexOf(points[0]);
          const right = indexOf(points[1]);
          const i = indexOf(point);
          const p = keepSides(points.map((q) => q.p), handle, point.p);
          const t = toTime(handle ? Math.max(i, entry + 1) : Math.min(i, right - 1), data.axis);
          d.points = points.map((q, k) => ({ t: handle ? (k ? t : q.t) : k ? q.t : t, p: k === handle ? p : q.p }));
        }
      } else {
        const bars = d.tool === "hline" ? 0 : Math.round(pos.v.index(pos.x) - pos.v.index(from.x));
        const perPixel = Math.abs(pos.v.price(from.y + 1) - pos.v.price(from.y));
        const rise = d.tool === "vline" ? 0 : roundPrice(pos.v.price(pos.y) - pos.v.price(from.y), perPixel);
        d.points = points.map((q) => ({
          t: bars ? toTime(indexOf(q) + bars, data.axis) : q.t,
          p: Number((q.p + rise).toPrecision(12)),
          ...(finite(q.f) ? { f: q.f } : {}),
        }));
      }
      layer.redraw();
    }

    /* ---------- Chuột, ngón tay ---------- */

    let eaten = false; // lần nhấn này là của hình vẽ, không đưa cho thư viện
    let noMenu = false;

    function onDown(e) {
      eaten = false;
      noMenu = false;
      if (!menu.hidden) closeMenu();
      closeEditor(true);
      const pos = locate(e);
      if (!pos || !pos.inside) return;
      if (e.button === 2) {
        noMenu = !!tool;
        if (tool) return stop();
        const hit = hitTest(pos, false); // chuột phải lên một hình: chọn nó, để menu chuột phải sao chép, cắt được đúng hình đó
        if (hit) select(hit.d);
        return;
      }
      if (e.button !== 0 || !e.isPrimary) return;
      if (tool) {
        eaten = true;
        putPoint(pos);
      } else {
        if (ruler) {
          ruler = null;
          layer.redraw();
        }
        const hit = hitTest(pos, e.pointerType === "touch");
        if (!hit) return select(null); // không trúng gì: bỏ chọn, thư viện kéo biểu đồ như thường
        eaten = true;
        select(hit.d);
        drag = { ...hit, from: pos, points: hit.d.points, before: JSON.stringify(list), moved: false };
      }
      // mousedown bị chặn nên ô nhập đang có con trỏ không tự mất; phím Delete phải dành cho hình vừa chọn.
      if (document.activeElement && document.activeElement !== document.body && !editor) document.activeElement.blur();
    }

    function onMove(e) {
      const overChart = e.target instanceof Node && surface.contains(e.target);
      if (!drag && !draft) {
        const pos = overChart && !tool ? locate(e) : null;
        const hit = pos && pos.inside ? hitTest(pos, false) : null;
        wrap.classList.toggle("on-shape", !!hit);
        const over = pos && pos.inside ? shown().findLast((d) => {
          const shape = QUIET.includes(d.tool) && place(d, pos.v);
          return shape && overShape(shape, pos.x, pos.y, HIT);
        }) || null : null;
        if (over !== hovered) {
          hovered = over;
          layer.redraw();
        }
        return;
      }
      const pos = locate(e);
      if (!pos) return;
      if (drag) return moveDrag(pos);
      if (!overChart && !press) return; // chưa nhấn mà con trỏ đã sang chỗ khác: giữ nguyên hình đang vẽ
      if (tool === "brush") {
        const last = draft.points[draft.points.length - 1];
        const at = { x: pos.v.x(indexOf(last) + last.f), y: pos.v.y(last.p) };
        if (Math.hypot(at.x - pos.x, at.y - pos.y) < 2) return;
        draft.points.push(pointAt(pos, "brush"));
      } else {
        draft.points[draft.points.length - 1] = pointAt(pos, tool);
      }
      layer.redraw();
    }

    function onUp(e) {
      if (drag) {
        const { d, moved, points } = drag;
        drag = null;
        if (!moved) return;
        if (d.res !== data.res) { // phần lẻ của nến chỉ đúng ở khung đã vẽ
          d.points = d.points.map(({ t, p }) => ({ t, p }));
          d.res = data.res;
        }
        if (e.type === "pointercancel") {
          d.points = points;
          undo.pop();
        } else {
          settle(d, places);
        }
        save();
        return sync();
      }
      if (!draft) return;
      if (tool === "brush") return finish();
      const pos = press && locate(e);
      const dragged = pos && Math.hypot(pos.x - press.x, pos.y - press.y) > DRAG * 2;
      press = null;
      if (dragged && e.type === "pointerup") putPoint(pos);
    }

    surface.addEventListener("pointerdown", onDown, true);
    for (const type of ["mousedown", "touchstart"]) {
      surface.addEventListener(type, (e) => {
        if (!eaten) return;
        e.stopPropagation();
        e.preventDefault(); // ngón tay: không cuộn trang
      }, { capture: true, passive: false });
    }
    surface.addEventListener("contextmenu", (e) => { if (noMenu) e.preventDefault(); }, true);
    surface.addEventListener("dblclick", (e) => {
      if (selected && selected.tool === "text" && !tool && eaten) {
        e.stopPropagation();
        openEditor(selected, false);
      }
    }, true);
    addEventListener("pointermove", onMove);
    addEventListener("pointerup", onUp);
    addEventListener("pointercancel", onUp);

    /* ---------- Bàn phím ---------- */

    /* Esc lùi từng bước: đóng bảng, bỏ nét đang vẽ, cất công cụ, xóa số đo, bỏ chọn. Trả về false nếu không còn gì. */
    function dismiss() {
      if (!menu.hidden) closeMenu();
      else if (draft || tool) stop();
      else if (ruler) { ruler = null; sync(); }
      else if (selected) select(null);
      else return false;
      return true;
    }

    // Ctrl (Cmd trên Mac) + phím, không Shift. So cả e.code: bộ gõ tiếng Việt hay bàn phím khác vẫn nhận đúng phím.
    const shortcut = (e, key) => (e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && (e.key.toLowerCase() === key || e.code === `Key${key.toUpperCase()}`);

    document.addEventListener("keydown", (e) => {
      if (!isActive() || document.querySelector("dialog[open]")) return;
      if (e.target instanceof Element && e.target.closest("input:not([type=color]), textarea, select")) return;
      if (e.key === "Escape") {
        if (!dismiss()) return;
      } else if (e.key === "Enter" && tool === "wave" && draft) {
        stop();
      } else if ((e.key === "Delete" || e.key === "Backspace") && selected && !hidden) {
        remove(selected);
      } else if (shortcut(e, "z") && undo.length && !draft) {
        undoLast();
      } else if (shortcut(e, "c") && selected && !hidden && !draft && !String(getSelection())) {
        copy(false); // đang bôi đen chữ trên trang thì để trình duyệt chép chữ
      } else if (shortcut(e, "x") && selected && !hidden && !draft) {
        copy(true);
      } else if (shortcut(e, "v") && clipboard && !draft) {
        paste();
      } else {
        return;
      }
      e.preventDefault();
      e.stopImmediatePropagation(); // Esc đã dùng cho hình vẽ thì không thu nhỏ biểu đồ nữa
    }, true);

    /* ---------- Nút bấm ---------- */

    function openMenu(anchor) {
      const item = (attrs, text, checked) =>
        `<button type="button" ${attrs}${checked === undefined ? "" : ` role="menuitemcheckbox" aria-checked="${checked}"`}>${text}</button>`;
      menu.innerHTML =
        MORE.map((g) => `<div class="dm-head">${esc(g.name)}</div>` + g.tools.map((key) => item(`data-tool="${key}"`, esc(TOOLS[key].name))).join("")).join("") +
        `<hr>` +
        item(`data-act="hide"`, "Ẩn hình vẽ", hidden) +
        item(`data-act="lock"`, "Khóa, không cho kéo nhầm", prefs.locked) +
        `<hr>` +
        item(`data-act="paste"${clipboard ? "" : " disabled"}`, "Dán hình đã sao chép (Ctrl+V)") +
        item(`data-act="undo"${undo.length ? "" : " disabled"}`, "Hoàn tác (Ctrl+Z)");
      menu.hidden = false;
      menu.style.left = `${bar.offsetWidth + 4}px`;
      menu.style.top = `${clamp(anchor.offsetTop - bar.scrollTop, 4, Math.max(4, body.clientHeight - menu.offsetHeight - 8))}px`;
      sync();
    }

    function closeMenu() {
      menu.hidden = true;
      sync();
    }

    bar.addEventListener("click", (e) => {
      const button = e.target.closest("button");
      if (!button || !isActive()) return;
      const { act } = button.dataset;
      if (act === "more") return menu.hidden ? openMenu(button) : closeMenu();
      menu.hidden = true;
      if (button.dataset.tool !== undefined) {
        const next = button.dataset.tool || null;
        setTool(next === tool ? null : next);
      } else if (act === "magnet") {
        prefs.magnet = !prefs.magnet;
        savePrefs();
        sync();
      } else if (act === "trash") {
        if (selected) remove(selected);
        else if (list.length) removeAll();
      }
    });

    menu.addEventListener("click", (e) => {
      const button = e.target.closest("button");
      if (!button || !isActive()) return;
      menu.hidden = true;
      const { act } = button.dataset;
      if (button.dataset.tool) return setTool(button.dataset.tool);
      if (act === "hide") hidden = !hidden;
      if (act === "lock") {
        prefs.locked = !prefs.locked;
        savePrefs();
      }
      if (act === "undo") return undoLast();
      if (act === "paste") return void paste();
      if (hidden || prefs.locked) selected = null;
      sync();
    });
    document.addEventListener("pointerdown", (e) => {
      if (isActive() && !menu.hidden && !menu.contains(e.target) && !bar.contains(e.target)) closeMenu();
    });

    toggle.addEventListener("click", () => {
      if (!isActive()) return;
      prefs.open = !prefs.open;
      savePrefs();
      menu.hidden = true;
      if (!prefs.open) setTool(null); // thanh đóng rồi thì không còn chỗ để cất công cụ
      else sync();
    });

    // Kéo bảng màu bắn ra rất nhiều lần "input": chỉ chụp để hoàn tác ở lần đầu, lưu ở lần cuối.
    let recoloring = false;
    editBox.addEventListener("input", () => {
      if (!selected) return;
      if (!recoloring) {
        undo.push(JSON.stringify(list));
        recoloring = true;
      }
      selected.color = prefs.color = colorInput.value;
      selected.width = prefs.width = Number(widthInput.value);
      layer.redraw();
    });
    editBox.addEventListener("change", (e) => {
      recoloring = false;
      savePrefs();
      save();
      onChange();
      if (e.target === widthInput) widthInput.blur(); // để phím Delete lại dành cho hình vẽ
    });
    editBox.addEventListener("click", (e) => {
      const button = e.target.closest("button");
      if (!button || !selected) return;
      const { act } = button.dataset;
      if (act === "delete") remove(selected);
      else if (act === "copy" || act === "cut") copy(act === "cut");
      else openEditor(selected, false);
    });

    // Cùng tab, cùng mã đang mở ở cửa sổ khác và vừa vẽ bên đó: lấy theo, nếu không lần lưu sau ở đây sẽ đè mất.
    addEventListener("storage", (e) => {
      if (!tab || e.key !== keyOf(tab, ticker) || drag) return;
      list = readDrawings(load(e.key));
      selected = null;
      sync();
    });

    return {
      /* times: thời điểm hiển thị của từng nến (đã cộng múi giờ nếu có). Gọi lại mỗi khi nến đổi. */
      setData(candles, times, res) {
        data = { candles, axis: makeTimeAxis(times, res), res };
        layer.redraw();
      },
      /* Sang tab khác hoặc mã khác. null: ô biểu đồ đang được cất. */
      open(nextTab, nextTicker) {
        closeEditor(true); // lưu cho tab cũ, mã cũ trước
        tab = nextTab;
        ticker = nextTicker;
        list = tab ? readDrawings(load(keyOf(tab, ticker))) : [];
        undo = [];
        drag = ruler = selected = hovered = null;
        toastBox.hidden = true;
        setTool(null);
      },
      /* Các hình đang hiện của một công cụ: [{ color, points: [{ i: số thứ tự nến ở khung đang xem, p: giá }] }]. */
      shapes(kind) {
        return shown().filter((d) => d.tool === kind).map((d) => ({ color: d.color, points: d.points.map((p) => ({ i: indexOf(p), p: p.p })) }));
      },
      /* Số hình của mã đang xem; xóa hình vẽ sau cùng hoặc xóa hết (menu chuột phải). Hoàn tác được bằng Ctrl+Z hoặc nút trên thông báo. */
      get count() { return list.length; },
      removeLast() {
        const d = list.at(-1);
        if (!d) return;
        remove(d);
        toast(`Đã xóa ${nameOf(d)} vẽ sau cùng.`, true);
      },
      removeAll: () => { if (list.length) removeAll(); },
      /* Vừa đổi giao diện sáng / tối: vẽ lại (nền nhãn, chấm kéo, nét trắng đổi theo nền). */
      retheme: () => layer.redraw(),
      /* Sao chép, cắt hình đang chọn, dán hình đã chép (menu chuột phải). selectedName: tên hình đang chọn, null nếu không có. */
      get selectedName() { return selected && !hidden ? TOOLS[selected.tool].name : null; },
      get canPaste() { return !!clipboard; },
      copy: () => copy(false),
      cut: () => copy(true),
      paste,
      /* Ô khác vừa được chọn: bỏ chọn hình, cất công cụ và đưa nó cho ô kia. */
      release() {
        const held = tool;
        closeEditor(true);
        selected = ruler = null;
        setTool(null);
        return held;
      },
      /* Ô này vừa được chọn: nhận công cụ đang cầm, thanh công cụ theo hình vẽ của ô này. */
      take(held) {
        if (held) setTool(held);
        else sync();
      },
    };
  }

  root.ChartDrawings = { create, store, TOOLS, MORE, lower, toIndex, toTime, roundPrice, magnetPrice, measure, positionStats, keepSides, distanceToSegment, simplify, rayEnd, offsetFromLine, insidePolygon, shapeOf, hitShape, overShape, readDrawings, readPrefs };
  if (typeof module !== "undefined" && module.exports) module.exports = root.ChartDrawings;
})(globalThis);
