/* Trang chủ: nút "Xuất ảnh bản tin" -> ảnh PNG 1 trang "BẢN TIN VNINDEX TRONG NGÀY dd/mm/yyyy" (bản tin loại C của skill baifanpage).
 *
 * Người dùng chốt 28/12/2026: chỉ thị trường cơ sở (bỏ vị thế phái sinh, giữ Basis VN30F1M − VN30 làm mục phụ), không bản đồ nhiệt, chia bảng
 * có kẻ phân cách, gọn, sang (xanh than, vàng đồng, nền ngà), tâm lý vẽ bằng đồng hồ của trang chủ; số khớp nhau tuyệt đối giữa các mục.
 * Chốt 29/12/2026: thứ tự mục 1 diễn biến, 2 thanh khoản và dòng tiền (chỉ đồ thị đường, bỏ biểu đồ tròn), 3 độ rộng và các chỉ số, 4 tác động,
 * 5 nhóm ngành, 6 khối ngoại và tự doanh, 7 tâm lý (4 đồng hồ một hàng), 8 tin, 9 mốc kỹ thuật, phụ Basis (chỉ con số), kết luận ba phần (nhận
 * định, điểm nhấn, quan điểm và hành động); số lấy theo TOÀN THỊ TRƯỜNG (HOSE + UPCoM); không có dòng chú thích thừa.
 *
 * Ba bước tách rời, để người hoặc skill sửa lời văn mà không đụng tới số và khung hình:
 *   1. collect()  lấy số: các khối trang chủ (story, market, liquidity, board, depth; hỏi lại khi board và market lệch nhịp) + nến 5 phút
 *                 VN-Index hôm nay, tâm lý (/api/home/mood), lịch sự kiện, tin các báo (/api/news). Chỉ gọi API của web này.
 *   2. analyze()  số -> brief (hàm thuần): mọi chữ, số của ảnh; nhận định theo quy tắc cố định. Tin chỉ được chọn và liệt kê
 *                 (tiêu đề, giờ đăng), không dùng để suy ra nguyên nhân.
 *   3. buildHtml() brief -> trang HTML -> PNG ngay trong trình duyệt (SVG foreignObject -> canvas).
 * Nút là ô "Xuất ảnh bản tin ▾" (01/01/2027): Ngắn = một ảnh 4:5 chỉ số quan trọng nhất (buildShort); Dài = bản đủ chia hai ảnh
 * (buildPages, số mục liên tục 01–09). Dùng từ ngoài: window.StockBrief = {collect, analyze, buildHtml, renderPng, renderPages,
 * exportPng}. exportPng(brief, "short" | "long" | "full") xuất brief đã sửa; buildHtml, renderPng là bản đủ một ảnh.
 *
 * Số khớp nhau giữa các mục: một giá VN-Index (ô số, điểm cuối đồ thị, mốc "Hiện tại"); điểm theo mã làm tròn 2 số lẻ và số thứ hai
 * suy từ số đã làm tròn (nhóm Vin + không kể Vin = mức đổi của chỉ số; kéo tăng + kéo giảm = mức đổi); giá trị khớp, số mã, khối ngoại là
 * `total` của /api/home/market (cộng các sàn trong bảng chỉ số ra đúng số đó); mọi so sánh thanh khoản dùng khối lượng và lấy từ
 * /api/home/liquidity, cũng là đồ thị ở mục 2.
 *
 * Chữ trong brief có ba dấu: **đậm**, [-xấu-] đỏ, [+tốt+] xanh. Mọi chữ đều được escape trước khi thành HTML. */

const ReportCore = (() => {
  const Core = typeof MoodCore !== "undefined" ? MoodCore : require("./home-mood.js");
  const WIDTH = 1080;
  // Bảng màu: xanh than NAVY (dải số, kết luận), vàng đồng GOLD (số mục, nét nhấn), nền ngà PAPER, đường kẻ ấm LINE. Chữ vàng trên
  // nền trắng dùng GOLD_T (tương phản 5,0:1), trên nền xanh than dùng GOLD_L (8,5:1); MUTE trên nền trắng 5,1:1.
  const NAVY = "#0f1f45", INK = "#111a2e", TEXT = "#3a4252", MUTE = "#646b78", LINE = "#e6e0d5", HAIR = "#efeae1", SOFT = "#f7f4ee", PAPER = "#f3efe7";
  const GOLD = "#b8923f", GOLD_T = "#8a6a24", GOLD_L = "#d9b86c";
  const BAD = "#b42318", OK = "#027a48", FLAT = "#e0b13c", CEIL = "#8e44ad", FLOOR = "#1595a8";
  const WAS_LINE = "#b07a1e", AVG_LINE = "#8b93a1"; // đồ thị thanh khoản: phiên trước, bình quân 5 phiên (đường đứt); phiên này màu NAVY
  const DIAL = Core.COLORS, WAS = "#1657e0"; // đồng hồ tâm lý: cung cùng màu trang chủ (đỏ tiêu cực, xanh tích cực), vạch phiên trước như nền sáng của trang
  const IMPACT_ROWS = 6;  // mã mỗi bên trên biểu đồ tác động
  const SECTOR_SHARE = 1; // %: ngành chiếm dưới 1% giá trị khớp thì % giá không nói lên gì
  const FOREIGN_ROWS = 8; // mã khối ngoại mua / bán ròng nhiều nhất
  const NET_BARS = 10;    // phiên trên biểu đồ cột khối ngoại, tự doanh ròng (như trang chủ)
  const VIN_LEAD = 0.5;   // nhóm Vin góp từ nửa mức đổi của VN-Index trở lên (cùng chiều) thì ghi chỉ số đổi "nhờ / do nhóm Vin"
  const MIN_BARS = 6;     // nến 5 phút tối thiểu để vẽ đồ thị trong phiên (30 phút)
  // Khung hình (px): nội dung rộng 1080 − 2×36 lề = 1008; mục nửa khổ còn 466 sau viền và đệm; mục cả khổ chia hai ô 470.
  const DAY_H = 222, HALF = 466, PANEL = 470;
  // Bản Ngắn (người dùng chọn 01/01/2027): một ảnh khung 4:5 cho Facebook, Instagram (1080 × 1350), chỉ giữ số quan trọng nhất.
  // Đồ thị trong phiên là phần co giãn: trình duyệt đo một lượt rồi đổi chiều cao đồ thị (SHORT_DAY_MIN–SHORT_DAY_MAX) để ảnh vừa 1350.
  const SHORT_H = 1350, SHORT_DAY_H = 330, SHORT_DAY_MIN = 220, SHORT_DAY_MAX = 470;
  const SHORT_IMPACT = 5, SHORT_FOREIGN = 5, SHORT_LEVELS = 2, SHORT_ACTIONS = 2;
  const DAY = 86400;
  const OPEN = 9 * 3600, CLOSE = 15 * 3600; // giây trong ngày, giờ VN: nến của phiên
  const SESSION_MIN = 270; // phút giao dịch của phiên: 9h–15h trừ nghỉ trưa 11h30–13h
  const LEVEL_ROWS = 3;    // mốc mỗi bên trong bảng Mốc cần theo dõi
  const BUSY = 20;         // %: khối lượng cao / thấp hơn bình thường từ mức này mới gọi là nổi bật
  const EXCH = { HOSE: "HOSE", UPCOM: "UPCoM", HNX: "HNX" };
  // Tin: từ 15h phiên trước tới 9h phiên kế tiếp (gồm tin cuối tuần trước phiên thứ Hai); tối đa 4 tin, mỗi báo 2 tin.
  const NEWS_MAX = 4, NEWS_PER_SOURCE = 2, NEWS_MIN_SCORE = 4, NEWS_TITLE = 120;
  const NEWS_TOP = 5; // điểm từ mức này mới được nhắc lại ở phần Kết luận
  // Điểm của một tin theo tiêu đề (chữ thường). Chủ đề thị trường +3, chung chung +1 (mỗi loại tính tối đa 2 từ khác nhau); bài
  // nhận định, dự báo, chuyên mục ngày / tuần (tiêu đề kiểu "Chứng khoán phái sinh tuần 28-31/12:") −3: bản tin cần sự kiện, ảnh đã có nhận định riêng.
  // "VN-Index" chỉ +1 và bài mở đầu bằng "VN-Index tăng/mất..." −2: đó là bài tóm tắt phiên của báo, trùng với chính ảnh. Mỗi
  // chủ đề (+3) đã có tin được chọn thì tin sau cùng chủ đề bị trừ NEWS_REPEAT. Đối chiếu 592 tin 24–27/12/2026: trước khi có các
  // luật này 5 tin đều về khối ngoại và VN-Index; sau đó còn khối ngoại (FTSE, mã VN30 bị bán), NHNN bơm ròng, Prime Board.
  const NEWS_REPEAT = 3;
  const NEWS_RULES = [
    [3, /khối ngoại|phái sinh|margin|ký quỹ|giải chấp|nâng hạng|ftse|msci|\betf\b|bơm ròng|hút ròng|thanh khoản hệ thống|\bomo\b|tỷ giá|hoán đổi ngoại tệ|\bfed\b|lãi suất điều hành|chuyển sàn|prime board|phân bảng|đình chỉ giao dịch|khởi tố|thuế quan|thuế (?:vat|gtgt)|chứng khoán (?:mỹ|thế giới|toàn cầu)|phố wall/g],
    [1, /vn-?index|chứng khoán|cổ phiếu|lãi suất|ngân hàng nhà nước|\bnhnn\b|tín dụng|trái phiếu|\bfdi\b|xuất khẩu|\bgdp\b|\bcpi\b|lạm phát|thuế|cổ tức|giá vàng|giá dầu|giảm sàn/g],
    [-3, /góc nhìn|chuyên gia|nhận định|dự báo|weekly|blog|phân tích kỹ thuật|chiến lược đầu tư|nên mua|kỳ vọng gì|bắt đáy|xu thế dòng tiền|chờ tín hiệu|lời khuyên|bạn đã biết|nhìn lại|\d+ sự kiện|(tuần|ngày) \d{1,2}(\s*-\s*\d{1,2})?\/\d{1,2}(\/\d{2,4})?\s*:/g],
    [-2, /^vn-?index (tăng|giảm|mất|hồi|lấy lại|vượt|thủng|rơi|lùi|giữ)/g],
    // Bài thị trường hàng hóa, kể cả khi báo xếp vào mục Chứng khoán (8h29 28/12/2026: "Giá vàng tiếp tục bị chi phối bởi triển vọng
    // lãi suất Fed..." được 1 + 3 + 2 = 6 điểm nhờ mục Chứng khoán, chữ Fed, lãi suất, giá vàng).
    [-3, /^giá (vàng|dầu|bạc)\b/g],
  ];
  const NEWS_SKIP = /hôm nay|ngày \d{1,2}\/\d{1,2} tại|lãi suất (tiết kiệm|ngân hàng) \d|say hi|đặc quyền|trao tặng|xổ số|vietlott/; // tin lặp mỗi ngày, quảng bá
  const NEWS_TOPIC = { "Chứng khoán": 1, "Cổ phiếu": 1, "Vĩ mô": 0, "Tài chính - Ngân hàng": 0, "Tài chính": 0, "Kinh doanh": 0, "Kinh tế": 0 }; // chuyên mục khác −1

  // ---------- Định dạng ----------
  const isN = (v) => typeof v === "number" && Number.isFinite(v);
  const e = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  /* Số kiểu Việt Nam: 1234.5 -> "1.234,5"; âm dùng dấu trừ thật. */
  function vn(x, d = 0) {
    if (!isN(x)) return "–";
    const [a, b] = Math.abs(x).toFixed(d).split(".");
    return (x < 0 && Number(Math.abs(x).toFixed(d)) !== 0 ? "−" : "") + a.replace(/\B(?=(\d{3})+(?!\d))/g, ".") + (b ? "," + b : "");
  }
  const sv = (x, d = 0) => (isN(x) ? (x > 0 && Number(x.toFixed(d)) !== 0 ? "+" : "") + vn(x, d) : "–");
  const r2 = (x) => Math.round(x * 100) / 100; // điểm: số đã làm tròn để cộng trừ ra đúng số in trên ảnh
  const tyAbs = (x) => vn(Math.abs(x) / 1e9, Math.abs(x) < 1e10 ? 1 : 0) + " tỷ";
  const tyN = (x) => (isN(x) ? sv(x / 1e9, Math.abs(x) < 1e10 ? 1 : 0) : "–"); // tỷ đồng, không kèm chữ (cột bảng đã ghi đơn vị)
  const ty = (x) => (isN(x) ? tyN(x) + " tỷ" : "–");
  const mcp = (x) => vn(x / 1e6, 1); // khối lượng: triệu cổ phiếu
  const pts = (v) => (isN(v) && Math.abs(v % 1) < 1e-9 ? vn(v) : vn(v, 2)); // mốc tròn 1.550 không cần ",00"
  const dmy = (iso) => (iso ? iso.split("-").reverse().join("/") : "");
  const dm = (iso) => (iso ? iso.split("-").reverse().slice(0, 2).join("/") : "");
  const isoOf = (t) => new Date(t * 1000).toISOString().slice(0, 10); // nến ngày: 00:00 UTC
  const clock = (t) => { const d = new Date((t + 7 * 3600) * 1000), m = d.getUTCMinutes(); return `${d.getUTCHours()}h${m ? String(m).padStart(2, "0") : ""}`; };
  const tone = (t) => (t === "up" ? "up" : t === "down" ? "dn" : "");
  const toneOf = (x) => (x > 0 ? "up" : x < 0 ? "down" : "");
  const rich = (s) => e(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/\[-(.+?)-\]/g, '<b class="dn">$1</b>').replace(/\[\+(.+?)\+\]/g, '<b class="up">$1</b>');
  const WEEKDAY = ["Chủ nhật", "thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy"];
  const weekday = (iso) => WEEKDAY[new Date(iso + "T00:00:00Z").getUTCDay()];
  const upper = (s) => s.replace(/^./, (c) => c.toUpperCase());
  const exchOf = (ticker) => String(ticker || "").split(":")[0];
  const exTag = (x) => (x && x !== "HOSE" && EXCH[x] ? ` (${EXCH[x]})` : ""); // mã ngoài HOSE trong danh sách toàn thị trường
  /* Ngày làm việc kế tiếp. Không biết lịch nghỉ lễ nên chỉ bỏ thứ Bảy, Chủ nhật. */
  function nextDay(iso) {
    const d = new Date(iso + "T00:00:00Z");
    do d.setUTCDate(d.getUTCDate() + 1); while (d.getUTCDay() % 6 === 0);
    return d.toISOString().slice(0, 10);
  }

  /* Tên file: Ban_tin_VNINDEX_25122026.png (ngày của phiên, không phải ngày tải). */
  // Tên file: bản đủ một ảnh không có đuôi; bản Dài hai ảnh "_1", "_2"; bản Ngắn "_ngan".
  const fileName = (x, part = "") => `Ban_tin_VNINDEX_${(x.session || "").split("-").reverse().join("")}${part ? "_" + part : ""}.png`;

  // ---------- Số liệu tự tính ----------
  /* Nến 5 phút của phiên `session` (giờ VN) đã có khớp lệnh: đồ thị trong phiên và giờ đạt đỉnh, đáy dùng chung. */
  function sessionBars(candles, session) {
    const sec = (t) => (t + 7 * 3600) % DAY;
    return (candles || []).filter((c) => c.volume > 0 && isN(c.close) && isoOf(c.time + 7 * 3600) === session && sec(c.time) >= OPEN && sec(c.time) < CLOSE);
  }

  /* Nến 5 phút (VNDirect): đáy, đỉnh rơi vào giờ nào, sau 14h chỉ số đổi bao nhiêu. Bỏ nến trước 9h15 và nến ATC tạm tính. */
  function intraday(candles, close) {
    const sec = (t) => (t + 7 * 3600) % DAY;
    const xs = (candles || []).filter((c) => c.volume > 0 && sec(c.time) >= 33300 && sec(c.time) < 52200);
    if (xs.length < 12 || !isN(close)) return null;
    const lo = xs.reduce((a, c) => (c.low < a.low ? c : a)), hi = xs.reduce((a, c) => (c.high > a.high ? c : a));
    const two = xs.filter((c) => sec(c.time) < 50400).pop();
    const late = two && xs.some((c) => sec(c.time) >= 50400) ? close - two.close : null;
    return { low: lo.low, lowAt: clock(lo.time), lowTime: lo.time, high: hi.high, highAt: clock(hi.time), highTime: hi.time, late, close };
  }

  /* Mốc kỹ thuật cho phiên tới: {res, sup}, mỗi bên tối đa LEVEL_ROWS mốc xếp từ gần tới xa, đều có căn cứ (`tech`: technicals của server).
   * Mốc gần nhất là mốc bất kỳ (đỉnh, đáy 5 phiên gần đây); mốc sau chỉ lấy mốc mạnh: MA20, MA50, MA200, đỉnh đáy 20 phiên, 52 tuần. Các mốc
   * cách nhau dưới 0,25% gộp làm một, lấy giá của mốc mạnh hơn. Đáy cũ đã bị thủng trong phiên thì không còn là hỗ trợ (đỉnh cũ cũng vậy).
   * Hết mốc (chỉ số ở đáy hoặc đỉnh 52 tuần) mới thêm mốc tròn. */
  function levels(price, row, tech) {
    if (!isN(price) || !row || !isN(row.low) || !isN(row.high)) return null;
    const pool = [], add = (v, from, power) => { if (isN(v)) pool.push({ v, from, power }); };
    const t = tech || {}, extreme = (x, name, power) => { if (x) add(x.v, `${name} (${dm(x.date)})`, power); };
    extreme(t.high52w, "đỉnh 52 tuần", 6); extreme(t.low52w, "đáy 52 tuần", 6);
    add(t.ma200, "MA200", 5); add(t.ma50, "MA50", 4); add(t.ma20, "MA20", 3);
    extreme(t.high20, "đỉnh 20 phiên", 2); extreme(t.low20, "đáy 20 phiên", 2);
    add(row.high, `đỉnh phiên ${dm(row.date)}`, 1); add(row.low, `đáy phiên ${dm(row.date)}`, 1);
    for (const d of t.days || []) if (d.date < row.date) { add(d.high, `đỉnh phiên ${dm(d.date)}`, 1); add(d.low, `đáy phiên ${dm(d.date)}`, 1); }
    const side = (up) => {
      const edge = price * (up ? 1.003 : 0.997), out = [];
      // Đỉnh, đáy phiên: chưa bị vượt / thủng trong phiên đang xem. MA thì nằm đâu cũng tính.
      const xs = pool.filter((x) => (up ? x.v >= edge : x.v <= edge) && (/^MA/.test(x.from) || (up ? /^đỉnh/.test(x.from) && x.v >= row.high : /^đáy/.test(x.from) && x.v <= row.low)))
        .sort((a, b) => (up ? a.v - b.v : b.v - a.v));
      const groups = [];
      for (const x of xs) {
        const g = groups[groups.length - 1];
        if (g && Math.abs(x.v / g[0].v - 1) <= 0.0025) g.push(x); else groups.push([x]);
      }
      for (const g of groups) {
        const top = g.slice().sort((a, b) => b.power - a.power), best = top[0], second = top.find((x) => x.v !== best.v && x.power > 1);
        if (out.length && best.power < 2) continue;
        if (out.length < LEVEL_ROWS) out.push({ v: best.v, from: second ? `${best.from}, ${second.from}` : best.from, power: best.power });
      }
      const step = price > 1000 ? 25 : 10;
      while (out.length < 2) { // mốc tròn kế tiếp, chỉ khi không đủ mốc có căn cứ
        const last = out.length ? out[out.length - 1].v : up ? Math.max(row.high, price) : Math.min(row.low, price);
        const v = (up ? Math.ceil((last * 1.003) / step) : Math.floor((last * 0.997) / step)) * step;
        out.push({ v, from: "mốc tròn", power: 0, round: true });
      }
      return out;
    };
    return { res: side(true), sup: side(false) };
  }

  /* Khung giờ lấy tin của phiên (unix giây): 15h phiên trước (giờ VN) tới 9h phiên kế tiếp. */
  const newsWindow = (session) => ({ from: Date.parse(session) / 1000 - 16 * 3600, to: Date.parse(nextDay(session)) / 1000 + 2 * 3600 });

  /* Tin các báo (/api/news, đã bỏ trùng) -> tối đa NEWS_MAX tin đáng chú ý trong khung giờ, chấm theo NEWS_RULES, chuyên mục,
   * mã đang được nói tới (hot: mã kéo / đè chỉ số) và số báo cùng đăng. Giữ nguyên tiêu đề của báo. */
  function pickNews(items, { from, to, hot = [] }) {
    const want = new Set(hot), out = [], per = {}, used = new Set();
    const pool = (items || []).filter((x) => x && x.title && isN(x.published) && x.published >= from && x.published <= to).map((x) => {
      const title = String(x.title).normalize("NFC").replace(/\s+/g, " ").trim(), low = title.toLowerCase(), themes = new Set();
      if (NEWS_SKIP.test(low)) return null;
      let score = x.topic in NEWS_TOPIC ? NEWS_TOPIC[x.topic] : -1;
      for (const [w, re] of NEWS_RULES) {
        const hit = new Set(low.match(re) || []);
        score += w * Math.min(2, hit.size);
        if (w >= 3) hit.forEach((k) => themes.add(k));
      }
      if ((x.symbols || []).some((s) => want.has(s))) score += 2;
      if (/\?\s*$/.test(title)) score -= 1; // câu hỏi thường là bài bình luận
      score += Math.min(2, (x.also || []).length);
      return { title: title.length > NEWS_TITLE ? title.slice(0, NEWS_TITLE - 1).replace(/\s+\S*$/, "") + "…" : title, source: x.source, published: x.published, score, themes };
    }).filter(Boolean);
    // Chọn lần lượt: mỗi lần lấy tin điểm cao nhất sau khi trừ điểm chủ đề đã có, để các tin không cùng nói một chuyện.
    while (out.length < NEWS_MAX) {
      let best = null, top = -Infinity;
      for (const x of pool) {
        if (x.taken || (per[x.source] || 0) >= NEWS_PER_SOURCE) continue;
        const s = x.score - NEWS_REPEAT * [...x.themes].filter((k) => used.has(k)).length;
        if (s > top || (s === top && x.published > best.published)) { best = x; top = s; }
      }
      if (!best || top < NEWS_MIN_SCORE) break;
      best.taken = true;
      per[best.source] = (per[best.source] || 0) + 1;
      best.themes.forEach((k) => used.add(k));
      out.push({ title: best.title, source: best.source, published: best.published, score: top, time: `${clock(best.published)} ${dm(isoOf(best.published + 7 * 3600))}` });
    }
    return out.sort((a, b) => b.published - a.published);
  }

  /* Đáo hạn hợp đồng tương lai VN30: thứ Năm lần thứ ba của tháng, kỳ gần nhất sau ngày iso (nhắc trong lịch của mục Mốc cần theo dõi). */
  function expiry(iso) {
    let [y, m] = iso.split("-").map(Number);
    for (;;) {
      const first = new Date(Date.UTC(y, m - 1, 1)).getUTCDay(), d = 1 + ((4 - first + 7) % 7) + 14;
      const out = new Date(Date.UTC(y, m - 1, d)).toISOString().slice(0, 10);
      if (out > iso) return out;
      if (++m > 12) { m = 1; y++; }
    }
  }

  /* Basis = VN30F1M − VN30 của cùng một nến 5 phút. `close` là VN30 ở bảng chỉ số: đang giao dịch thì hai số VN30 có thể lệch vài phần
   * trăm điểm vì khác phút, khi đó ghi giờ của nến (`at`) để ảnh không có hai giá VN30 không rõ vì sao khác nhau. */
  function basisFacts(b, session, close) {
    if (!b || !isN(b.basis) || !isN(b.index) || !isN(b.future) || !b.index) return null;
    const date = isN(b.time) ? isoOf(b.time / 1000 + 7 * 3600) : session;
    return { index: b.index, future: b.future, basis: b.basis, pct: (b.basis / b.index) * 100, old: date === session ? "" : date,
      at: isN(b.time) && isN(close) && Math.abs(close - b.index) >= 0.005 ? clock(Math.min(b.time / 1000 + 300, Date.parse(`${date}T14:45:00+07:00`) / 1000)) : "" };
  }

  /* Tâm lý ngắn hạn: điểm của bốn chỉ số, vẽ bằng đúng đồng hồ của trang chủ (28/12/2026 thay hai thanh PSY, Ulcer của VN-Index, VN30).
   * Chỉ số thiếu số thì đồng hồ xám; không chỉ số nào có điểm thì bỏ mục. */
  function moodFacts(mood) {
    const f = mood && mood.frames && mood.frames.short;
    if (!f || !Array.isArray(f.gauges) || !f.gauges.some((g) => isN(g.score))) return null;
    const gauges = f.gauges.map((g) => ({ label: g.label === "VNINDEX" ? "VN-Index" : g.label, score: isN(g.score) ? g.score : null, prev: isN(g.prev) ? g.prev : null }));
    return { zones: f.zones, names: mood.zone_names || {}, session: mood.session || "", gauges };
  }

  /* Khối ngoại và tự doanh ròng toàn thị trường theo phiên, cùng NET_BARS phiên (ngày có ở một trong hai chuỗi, tới phiên đang xem) để hai biểu
   * đồ cột thẳng ngày nhau; phiên thiếu số là null (tự doanh của phiên đang chạy chưa công bố). Phiên đang xem của khối ngoại lấy
   * `today`, số của ô Khối ngoại: khối depth được giữ 60 giây, lâu hơn khối market. */
  function alignFlows(foreign, prop, date, today) {
    const pick = (xs) => new Map((xs || []).filter((x) => x && x.date <= date && isN(x.net)).map((x) => [x.date, x.net]));
    const fx = pick(foreign), px = pick(prop);
    if (isN(today)) fx.set(date, today);
    const dates = [...new Set([...fx.keys(), ...px.keys()])].sort().slice(-NET_BARS);
    const of = (m) => dates.map((d) => ({ date: d, net: m.has(d) ? m.get(d) : null }));
    return { foreign: of(fx), prop: of(px) };
  }

  // ---------- Số -> nhận định ----------
  function facts(data) {
    const { story, market, board, depth } = data;
    const rows = ((market && market.rows) || []).filter((r) => isN(r.close));
    const row = rows.find((r) => r.code === "VNINDEX"), all = market && market.total;
    if (!row || !all) return null;
    const live = !!story.live, liq = data.liquidity && data.liquidity.session === row.date ? data.liquidity : null;
    // Một thời điểm cho cả ảnh: giờ của ô VN-Index (bảng theo sàn). Nến 5 phút của nguồn có lúc mới hơn bảng này (28/12/2026: bảng
    // 13:39, thấp nhất 1.570,18, mà đã có nến 13h40 giá 1.569,54) nên chỉ lấy nến đã đóng tới giờ đó; giá mới nhất nối vào cuối đồ thị.
    const cut = /^\d{1,2}:\d{2}$/.test(row.time || "") ? Date.parse(`${row.date}T${row.time.padStart(5, "0")}:00+07:00`) / 1000 : null;
    const bars = sessionBars(data.today, row.date).filter((c) => !cut || c.time + 300 <= cut);
    const at = (xs) => { const x = (xs || [])[(xs || []).length - 1]; return x && x.date === row.date ? x.net : null; };
    const imp = board && board.impact && ((board.impact.up || []).length || (board.impact.down || []).length) ? board.impact : null;
    const foreign = isN(all.foreign) ? all.foreign : null, prev = all.prev;
    // So sánh thanh khoản luôn bằng khối lượng: đang giao dịch thì so tới cùng giờ (đồ thị mục 2), xong phiên thì so cả ngày.
    const pace = live ? (liq ? liq.pct : null) : prev && prev.volume ? (all.volume / prev.volume - 1) * 100 : null;
    return {
      story, row, rows, all, live, liq, price: row.close, pts: row.change, pct: row.pct, match: all.match / 1e9, pace,
      vsAvg: live ? (liq ? liq.pct_avg : null) : all.avg_volume ? (all.volume / all.avg_volume - 1) * 100 : null, avgName: live ? `TB ${liq ? liq.avg_sessions : 5} phiên` : "TB20",
      foreign, prop: at(depth && depth.prop), flows: alignFlows(depth && depth.foreign, depth && depth.prop, row.date, foreign),
      bars, day: intraday(bars, row.close), lv: levels(row.close, row, story.technical), tech: story.technical || {}, imp,
      impAt: imp && board.time && row.time && board.time !== row.time ? board.time : "",
      sectors: (board && board.sectors) || [], lists: (board && board.lists) || [], wide: (depth && depth.breadth) || {}, value: (depth && depth.valuation) || {},
      basis: depth && depth.basis, next: nextDay(row.date), events: data.events || [],
    };
  }

  /* Nhóm Vin quyết định hướng của chỉ số: cùng chiều và góp từ VIN_LEAD mức đổi trở lên. */
  const vinLead = (f) => { const m = f.imp; return !!m && isN(m.vin) && Math.abs(f.pct) >= 0.1 && Math.sign(m.vin) === Math.sign(f.pts) && Math.abs(m.vin) >= VIN_LEAD * Math.abs(f.pts); };
  /* Nhóm Vin đi ngược phần còn lại của chỉ số (chỉ số đi ngang hoặc ngược chiều nhóm Vin) và lớn gấp đôi mức đổi: ghi ra, vì đó là
   * lý do chỉ số đứng yên khi số mã giảm áp đảo (28/12/2026 13h37: Vin +10,12, không kể Vin −10,89, VN-Index −0,77). */
  const vinHold = (f) => { const m = f.imp; return !!m && isN(m.vin) && !vinLead(f) && Math.abs(m.vin) >= 1 && Math.abs(m.vin) >= 2 * Math.abs(f.pts) && (Math.abs(f.pct) < 0.05 || Math.sign(m.vin) !== Math.sign(f.pts)); };
  /* Điểm nhóm Vin và phần còn lại (2 số lẻ): phần còn lại = mức đổi đã làm tròn − điểm Vin đã làm tròn, cộng lại đúng số trên ảnh. */
  const vinSplit = (f) => { const vin = r2(f.imp.vin); return { vin, rest: r2(r2(f.pts) - vin) }; };
  /* Hai mã góp (hoặc lấy đi) nhiều nhất theo chiều của chỉ số: tổng điểm như in trên biểu đồ (mỗi mã 2 số lẻ) và phần các mã còn lại. */
  const leaders = (f) => { const two = (f.pts > 0 ? f.imp.up : f.imp.down).slice(0, 2), sum = r2(two.reduce((a, x) => a + r2(x.points), 0)); return { two, sum, rest: r2(r2(f.pts) - sum) }; };

  /* Câu dẫn dưới tiêu đề: chỉ số đổi bao nhiêu, nhờ / do ai, độ rộng. */
  function lead(f) {
    const { row, all, imp: m } = f, up = f.pts > 0;
    const hot = Math.abs(f.pct) < 0.05 ? `đi ngang ở ${vn(row.close, 2)} điểm` : `${up ? "tăng" : "giảm"} ${vn(Math.abs(f.pts), 2)} điểm (${sv(f.pct, 2)}%)`;
    let why = "";
    if (vinLead(f)) { const v = vinSplit(f); why = ` ${up ? "nhờ" : "do"} nhóm Vin (${sv(v.vin, 2)} điểm), không kể Vin ${sv(v.rest, 2)} điểm`; }
    else if (vinHold(f)) { const v = vinSplit(f); why = `; nhóm Vin ${sv(v.vin, 2)} điểm, không kể Vin ${sv(v.rest, 2)} điểm`; }
    else if (m && Math.abs(f.pct) >= 0.05) {
      const { two, sum, rest } = leaders(f);
      if (two.length && Math.abs(sum) >= 0.3 * Math.abs(f.pts)) why = `, ${two.map((x) => x.symbol).join(" và ")} ${up ? "góp" : "lấy đi"} ${vn(Math.abs(sum), 2)} điểm${rest ? `, các mã còn lại ${sv(rest, 2)} điểm` : ""}`;
    }
    const wide = all.up >= all.down ? `${all.up} mã tăng, ${all.down} giảm` : `${all.down} mã giảm, ${all.up} tăng`;
    return { hot, text: `VN-Index {hot}${why}. Toàn thị trường ${wide}.` };
  }

  const versus = (f) => (!isN(f.pace) ? "" : f.live ? `KL ${sv(f.pace)}% so với cùng giờ phiên trước` : `KL ${sv(f.pace)}% so phiên trước`);
  /* Bốn ô đầu ảnh, đều là số toàn thị trường trừ VN-Index. */
  function kpis(f) {
    const { row, all } = f, num = (v, s) => (isN(v) ? `${v} ${s}` : "");
    return [
      { label: "VN-Index", value: vn(row.close, 2), note: `${sv(row.change, 2)} điểm · ${sv(row.pct, 2)}%`, tone: toneOf(row.change) },
      { label: "Khớp toàn thị trường", value: `${vn(f.match)} tỷ`, note: [versus(f), !f.live && isN(f.vsAvg) ? `${sv(f.vsAvg)}% so TB20` : ""].filter(Boolean).join(" · "), tone: "" },
      { label: "Mã tăng / giảm", value: `${all.up} / ${all.down}`, note: [num(all.ceil, "trần"), num(all.floor, "sàn"), num(all.flat, "đứng giá")].filter(Boolean).join(" · "), tone: toneOf(all.up - all.down) },
      { label: "Khối ngoại", value: ty(f.foreign), note: isN(f.foreign) ? `${f.foreign >= 0 ? "mua" : "bán"} ròng toàn thị trường` : "chưa có số", tone: toneOf(f.foreign) },
    ];
  }

  /* Mục Diễn biến (đồ thị, biên độ; cao, thấp đã ghi trên đồ thị) và mục Độ rộng (toàn thị trường, từng chỉ số). */
  function dayFacts(f) {
    const { row, all, day } = f, ref = row.close - row.change;
    const at = (v, key) => (day && isN(v) && Math.abs(day[key] - v) < 0.01 ? day[key + "At"] : "");
    const when = (v, key) => (day && isN(v) && Math.abs(day[key] - v) < 0.01 ? day[key + "Time"] : null);
    let chart = null;
    if (f.bars.length >= MIN_BARS) {
      const bars = f.bars.map((c) => ({ time: c.time, close: c.close, volume: c.volume }));
      // Điểm cuối là giá của ô VN-Index (bảng theo sàn): nến 5 phút của nguồn có thể trễ một nhịp, ảnh không được có hai giá
      // "hiện tại" khác nhau (10h55 28/12/2026: nến cuối 1.574,75, ô số 1.575,51).
      const last = bars[bars.length - 1];
      if (Math.abs(last.close - row.close) >= 0.005) bars.push({ time: last.time + 300, close: row.close, volume: 0 });
      chart = { bars, ref, last: row.close, high: row.high, low: row.low, highAt: at(row.high, "high"), lowAt: at(row.low, "low"),
        highTime: when(row.high, "high"), lowTime: when(row.low, "low") };
    }
    const indices = f.rows.map((r) => ({ name: r.name || r.code, close: r.close, change: r.change, pct: r.pct, match: isN(r.match) ? r.match : null,
      up: r.up || 0, flat: r.flat || 0, down: r.down || 0, old: r.date && r.date !== row.date ? r.date : "" }));
    const stats = [{ label: "Biên độ", value: `${vn(row.high - row.low, 2)} điểm`, note: ref > 0 && isN(row.high - row.low) ? `${vn(((row.high - row.low) / ref) * 100, 2)}%` : "" }];
    if (!f.live && day && isN(day.late)) stats.push({ label: "Sau 14h", value: `${sv(day.late, 2)} điểm`, note: "", tone: toneOf(day.late) });
    if (isN(all.deal)) stats.push({ label: "Thỏa thuận", value: `${vn(all.deal / 1e9)} tỷ`, note: "" });
    return { chart, indices, stats, breadth: { up: all.up || 0, flat: all.flat || 0, down: all.down || 0, ceil: all.ceil, floor: all.floor } };
  }

  /* Tác động: mã kéo / đè, thác cộng dồn (kéo tăng + kéo giảm = mức đổi), nhóm Vin. Số in trên ảnh 2 số lẻ, số thứ hai suy từ số đã
   * làm tròn để cộng ra đúng. Server chưa chia được phần lệch (fitted = false) thì cột cuối là "Cộng các mã" kèm ghi chú. */
  function impactFacts(f) {
    const m = f.imp;
    if (!m) return null;
    const one = (x) => ({ symbol: x.symbol, points: x.points, pct: x.pct });
    const fitted = !!m.fitted && isN(m.actual), up = isN(m.total_up) ? r2(m.total_up) : null;
    let flow = null;
    if (isN(up) && isN(m.total_down)) {
      const net = fitted ? r2(m.actual) : r2(up + r2(m.total_down));
      flow = { up, down: fitted ? r2(net - up) : r2(m.total_down), net, fitted };
    }
    const vin = isN(m.vin) ? r2(m.vin) : null, base = isN(m.actual) ? r2(m.actual) : r2(f.pts);
    const chips = vin === null ? [] : [{ label: "Nhóm Vin", value: sv(vin, 2), tone: toneOf(vin) }, { label: "Không kể Vin", value: sv(r2(base - vin), 2), tone: toneOf(r2(base - vin)) }];
    return { up: (m.up || []).slice(0, IMPACT_ROWS).map(one), down: (m.down || []).slice(0, IMPACT_ROWS).map(one), flow, chips, fitted, at: f.impAt,
      note: m.gap_ok === false && isN(m.estimate) && isN(m.actual) ? `Cộng các mã ra ${sv(m.estimate, 2)} điểm, chỉ số đổi thật ${sv(m.actual, 2)}: chỉ nên xem tương đối.` : "" };
  }

  /* Mọi ngành đủ lớn (chiếm từ SECTOR_SHARE % giá trị khớp), tăng mạnh nhất trước. In đủ, không ẩn ngành ở giữa
   * bảng (người dùng muốn rõ hơn, 28/12/2026): phiên đi ngang thì ngành khớp lớn nhất hay nằm đúng ở giữa. */
  function sectorFacts(f) {
    const xs = f.sectors.filter((s) => isN(s.pct) && isN(s.share) && s.share >= SECTOR_SHARE).sort((a, b) => b.pct - a.pct);
    if (!xs.length) return null;
    const num = (v) => (isN(v) ? v : null);
    const rows = xs.map((s) => ({ group: s.group, pct: s.pct, share: s.share, foreign: num(s.foreign), up: num(s.up), down: num(s.down) }));
    return { rows, rise: xs.filter((s) => s.pct > 0).length, fall: xs.filter((s) => s.pct < 0).length, max: Math.max(...xs.map((s) => Math.abs(s.pct)), 0.5) };
  }

  function foreignFacts(f) {
    const list = (key) => (f.lists.find((l) => l.key === key) || {}).items || [];
    const one = (x) => ({ symbol: x.symbol, pct: x.pct, value: x.value, exch: exchOf(x.ticker) });
    const buys = list("fbuy").filter((x) => x.value > 0).slice(0, FOREIGN_ROWS).map(one), sells = list("fsell").filter((x) => x.value < 0).slice(0, FOREIGN_ROWS).map(one);
    if (!isN(f.foreign) && !buys.length && !sells.length) return null;
    // Tự doanh công bố sau phiên: trong phiên chưa có. Hai chuỗi theo phiên vẽ thành cột thẳng ngày nhau.
    return { net: isN(f.foreign) ? f.foreign : null, prop: !f.live && isN(f.prop) ? f.prop : null, buys, sells, flows: f.flows, live: f.live ? f.row.date : "" };
  }

  /* Mốc cần theo dõi: kháng cự, giá hiện tại, hỗ trợ, khoảng cách %, căn cứ; kèm lịch sự kiện và ngày đáo hạn trong 7 ngày. */
  function levelFacts(f) {
    const { lv, price, row } = f;
    if (!lv) return null;
    const line = (key, name) => (x, i) => ({ key, name: `${name} ${i + 1}`, v: x.v, from: x.from, dist: (x.v / price - 1) * 100 });
    const rows = [
      ...lv.res.map(line("res", "Kháng cự")).reverse(),
      { key: "now", name: f.live ? "Hiện tại" : "Đóng cửa", v: price, from: f.live ? `lúc ${row.time || f.story.time}` : `phiên ${dm(row.date)}`, dist: null },
      ...lv.sup.map(line("sup", "Hỗ trợ")),
    ];
    const soon = (iso) => iso > row.date && Date.parse(iso) - Date.parse(row.date) <= 7 * DAY * 1000;
    const events = f.events.filter((x) => soon(x.date)).slice(0, 2).map((x) => ({ date: x.date, text: x.text }));
    const third = expiry(row.date);
    if (soon(third)) events.push({ date: third, text: "đáo hạn hợp đồng tương lai VN30" });
    return { title: f.live ? "Mốc cần theo dõi" : `Mốc cần theo dõi phiên ${dm(f.next)}`, rows, events: events.map((x) => ({ ...x, day: upper(weekday(x.date)) })) };
  }

  /* Độ rộng bằng lời, đúng mức chênh: gấp đôi trở lên là áp đảo, từ 1,3 lần là chiếm ưu thế, ít hơn là nhỉnh hơn. */
  function side(up, down) {
    if (up === down) return "hai bên ngang nhau";
    const r = Math.max(up, down) / Math.max(1, Math.min(up, down));
    return `${up > down ? "bên mua" : "bên bán"} ${r >= 2 ? "áp đảo" : r >= 1.3 ? "chiếm ưu thế" : "nhỉnh hơn"}`;
  }

  /* 1. Nhận định: hai câu. Câu đầu nói phiên thế nào (chỉ số, độ rộng, thanh khoản), câu sau nói ai kéo. */
  function verdict(f) {
    const { all, imp: m } = f, up = f.pts > 0, size = Math.abs(f.pct), flat = size < 0.05;
    const word = flat ? "đi ngang" : `${up ? "tăng" : "giảm"}${size < 0.5 ? " nhẹ" : size >= 1.5 ? " mạnh" : ""}`;
    const against = !flat && ((up && all.down > all.up) || (!up && all.up > all.down));
    const money = !isN(f.pace) ? "" : flat ? (f.pace >= 15 ? ", khối lượng lớn mà chỉ số không đi xa" : f.pace <= -15 ? ", khối lượng thấp" : "") : up && f.pace >= 10 ? ", giá lên có khối lượng đi cùng" : up && f.pace <= -8 ? ", giá lên nhưng khối lượng thấp hơn phiên trước"
      : !up && f.pace >= 15 ? ", hàng bán ra nhiều hơn phiên trước" : !up && f.pace <= -15 ? ", giá giảm vì ít người mua hơn là bán mạnh" : "";
    const one = `**Thị trường ${word}, ${side(all.up, all.down)}** (${all.up} mã tăng, ${all.down} mã giảm)${money}.`;
    let two = "";
    if (vinLead(f)) { const v = vinSplit(f); two = `Nhóm Vin ${up ? "đỡ" : "kéo"} chỉ số ${sv(v.vin, 2)} điểm; không kể Vin, VN-Index ${sv(v.rest, 2)} điểm.`; }
    else if (vinHold(f)) { const v = vinSplit(f); two = `Nhóm Vin ${v.vin > 0 ? "giữ" : "đè"} chỉ số ${sv(v.vin, 2)} điểm; không kể Vin, VN-Index ${sv(v.rest, 2)} điểm.`; }
    else if (against) two = up ? "Chỉ số tăng nhờ vài mã lớn, đà tăng chưa lan rộng." : "Chỉ số giảm do vài mã lớn, không phải giảm diện rộng.";
    else if (m && !flat && (up ? m.up : m.down).length) {
      const { two: names, sum } = leaders(f);
      two = `${names.map((x) => x.symbol).join(", ")} ${up ? "kéo" : "đè"} chỉ số nhiều nhất, ${sv(sum, 2)} điểm.`;
    }
    return [one, two].filter(Boolean).join(" ");
  }

  /* Khối ngoại đã ngưng bán (hoặc ngưng mua) chưa: so chiều phiên này với chuỗi phiên liền trước. Chuỗi dài hết số phiên đang có thì ghi "từ". */
  function foreignTurn(f) {
    const x = f.foreign;
    if (!isN(x) || !x) return "";
    const past = f.flows.foreign.filter((r) => r.date < f.row.date && isN(r.net)).map((r) => r.net).reverse(), sign = Math.sign(x);
    const run = (s) => { let n = 0; while (n < past.length && Math.sign(past[n]) === s) n++; return n; };
    const same = run(sign), other = run(-sign), size = tyAbs(x), verb = x > 0 ? "mua" : "bán", was = x > 0 ? "bán" : "mua";
    const many = (n) => (n === past.length ? `từ ${n}` : `${n}`);
    const lead = other >= 2 ? `**Khối ngoại ngưng ${was}:** ${verb} ròng ${size} sau ${many(other)} phiên ${was} ròng liên tiếp`
      : same >= 1 ? `**Khối ngoại ${x < 0 ? "chưa ngưng bán" : "tiếp tục mua"}:** ${verb} ròng ${size}, phiên thứ ${same === past.length ? `${same + 1} trở lên` : same + 1} liên tiếp`
      : `**Khối ngoại ${verb} ròng** ${size}${other ? `, phiên trước ${was} ròng` : ""}`;
    const fx = foreignFacts(f), top = fx && (x > 0 ? fx.buys[0] : fx.sells[0]);
    return `${lead}${top ? `; nhiều nhất ${top.symbol}${exTag(top.exch)} ${ty(top.value)}` : ""}.`;
  }

  /* 2. Điểm nhấn: tiền lớn vào / ra lúc nào (khung 30 phút, surges của server), thanh khoản có nổi bật không, khối ngoại, tin quan trọng nhất. */
  function highlights(f, news) {
    const out = [], liq = f.liq, big = (liq && liq.surges) || {};
    const slot = (x, name) => `${name} ${x.from}–${x.to} (${mcp(x.volume)} triệu CP, gấp ${vn(x.ratio, 1)} lần thường lệ, VN-Index ${sv(x.points, 2)})`;
    const moves = [[big.in, "vào mạnh nhất"], [big.out, "ra mạnh nhất"]].filter(([x]) => x).sort((a, b) => a[0].minutes[0] - b[0].minutes[0]);
    if (moves.length) out.push(`**Tiền lớn** ${moves.map(([x, name]) => slot(x, name)).join("; ")}.`);
    else if (liq) out.push("**Tiền lớn:** không có khung giờ nào khối lượng tăng vọt kèm chỉ số đổi rõ.");
    if (isN(f.vsAvg)) {
      const x = f.vsAvg, level = x >= BUSY ? "cao nổi bật" : x <= -BUSY ? "thấp hơn hẳn thường lệ" : x >= BUSY / 2 ? "cao hơn thường lệ" : x <= -BUSY / 2 ? "thấp hơn thường lệ" : "ngang mức thường lệ";
      const hot = f.sectors.filter((x) => isN(x.share)).sort((a, b) => b.share - a.share)[0];
      out.push(`**Thanh khoản ${level}:** ${mcp(f.live ? liq.now : f.all.volume)} triệu CP${f.live ? ` tới ${liq.until}` : ""}, ${sv(f.vsAvg)}% so với ${f.avgName}${hot ? `; nhiều nhất ở ${hot.group} (${vn(hot.share, 1)}%)` : ""}.`);
    }
    const fx = foreignTurn(f);
    if (fx) out.push(fx);
    const top = news.slice().sort((a, b) => b.score - a.score)[0];
    if (top && top.score >= NEWS_TOP) out.push(`**Tin:** ${top.title}${/[.?!…]$/.test(top.title) ? "" : "."}`);
    return out;
  }

  /* 3. Quan điểm và hành động: luật cố định theo vị trí chỉ số so với mốc gần nhất và MA20 (ngắn), MA50 (trung), MA200 (dài hạn), viết dạng
   * "nếu … thì …". Không phải dự báo; số nào thiếu thì bỏ dòng đó. */
  function actions(f) {
    const { lv, tech: t, price, wide, value } = f, out = [], far = (ma) => `${vn(Math.abs(price / ma - 1) * 100, 1)}%`;
    if (lv) {
      const s = lv.sup[0], s2 = lv.sup[1], r = lv.res[0];
      out.push({ when: f.live ? "Phiên này" : "Phiên tới", text: `Thủng [-${pts(s.v)}-]: ngừng mua, hạ vay ký quỹ, mốc kế ${pts(s2.v)}. Vượt [+${pts(r.v)}+] kèm khối lượng tăng: mới mua thăm dò.` });
    }
    if (isN(t.ma20)) out.push({ when: "Ngắn hạn", text: price < t.ma20 ? `Dưới MA20 (${pts(t.ma20)}) ${far(t.ma20)}, xu hướng giảm: ưu tiên giữ tiền mặt, không mua đuổi, đóng cửa trên MA20 mới tăng tỷ trọng.`
      : `Trên MA20 (${pts(t.ma20)}) ${far(t.ma20)}, xu hướng tăng: giữ hàng, mua thêm khi chỉnh về MA20 mà không thủng; đóng cửa dưới MA20 thì giảm.` });
    if (isN(t.ma50)) {
      const many = isN(wide.ma50) ? `, ${vn(wide.ma50)}% mã HOSE trên MA50` : "";
      out.push({ when: "Trung hạn", text: price < t.ma50 ? `Dưới MA50 (${pts(t.ma50)})${many}: chưa vào thế tăng, chỉ giữ mã khỏe hơn thị trường, bán bớt mã yếu khi hồi.`
        : `Trên MA50 (${pts(t.ma50)})${many}: giữ vị thế, cắt mã thủng MA50.` });
    }
    if (isN(t.ma200)) {
      const pe = isN(value.pe) ? `, P/E ${vn(value.pe, 1)}${isN(value.pb) ? `, P/B ${vn(value.pb, 2)}` : ""}` : "";
      out.push({ when: "Dài hạn", text: price < t.ma200 ? `Dưới MA200 (${pts(t.ma200)})${pe}: chỉ gom từng phần doanh nghiệp tốt bằng tiền nhàn rỗi, không vay; lấy lại MA200 mới nâng tỷ trọng.`
        : `Trên MA200 (${pts(t.ma200)})${pe}: xu hướng dài hạn còn tăng, giữ tỷ trọng cổ phiếu, chỉ giảm khi thủng MA200.` });
    }
    return out;
  }

  /* data (từ collect) -> brief: mọi chữ, số của ảnh. Thiếu nguồn nào thì phần đó là null, không bịa. */
  function analyze(data) {
    const { story } = data;
    const base = { session: story.session, live: !!story.live, time: story.time, heading: `BẢN TIN VNINDEX TRONG NGÀY ${dmy(story.session)}` };
    const f = facts(data);
    const empty = { day: null, flow: null, impact: null, sectors: null, foreign: null, mood: moodFacts(data.mood), news: null, next: null, basis: null, end: null };
    if (!f) return { ...base, ...empty, title: { hot: "", text: story.headline }, kpis: (story.kpis || []).map((k) => ({ label: k.label, value: k.value, note: k.note, tone: k.tone })), source: sourceLine([]) };
    const hot = f.imp ? [...(f.imp.up || []), ...(f.imp.down || [])].slice(0, 10).map((x) => x.symbol) : [];
    const news = pickNews(data.news, { ...newsWindow(f.row.date), hot });
    return {
      ...base, time: f.row.time || story.time, title: lead(f), kpis: kpis(f), day: dayFacts(f), flow: f.liq, impact: impactFacts(f), sectors: sectorFacts(f),
      foreign: foreignFacts(f), mood: empty.mood, news: news.length ? { items: news } : null, next: levelFacts(f), basis: basisFacts(f.basis, f.row.date, (f.rows.find((r) => r.code === "VN30") || {}).close),
      end: { title: "Kết luận", verdict: verdict(f), highlights: highlights(f, news), actions: actions(f) }, source: sourceLine(news),
    };
  }

  /* Nguồn của số liệu: không in lên ảnh (người dùng bỏ 28/12/2026), giữ trong brief để đối chiếu và để skill baifanpage ghi thêm. */
  function sourceLine(news) {
    const papers = [...new Set(news.map((x) => x.source))];
    return `**Nguồn:** VNDirect, DNSE${papers.length ? `, ${papers.join(", ")}` : ""}; StockBoard tính. Tham khảo, không phải khuyến nghị mua bán.`;
  }

  // ---------- Hình ----------
  function niceStep(x) {
    const p = 10 ** Math.floor(Math.log10(Math.abs(x)));
    const m = Math.abs(x) / p;
    return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10) * p;
  }
  const f1 = (v) => v.toFixed(1);
  const svgOf = (width, height, body, defs = "") => `<svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" xmlns="http://www.w3.org/2000/svg">${defs}${body}</svg>`;
  const txt = (x, y, s, attrs = "") => `<text x="${f1(x)}" y="${f1(y)}"${attrs}>${s}</text>`;
  const halo = ` stroke="#fff" stroke-width="3" paint-order="stroke"`; // viền trắng quanh chữ nằm trên đồ thị

  /* Đồ thị trong phiên: đường giá đóng cửa từng nến 5 phút (xanh trên tham chiếu, đỏ dưới), điểm cuối là giá của ô VN-Index. Đỉnh,
   * đáy phiên là vạch mờ có nhãn: nhãn đỉnh nằm trên vạch, nhãn đáy dưới vạch, nên không bao giờ đè lên đường giá (đường giá đóng
   * cửa không vượt đỉnh, không thủng đáy). Trục ngang theo thứ tự nến nên giờ nghỉ trưa không thành khoảng trống. */
  function dayChart(c, { width = HALF, height = DAY_H + 22 } = {}) {
    const bars = (c && c.bars) || [];
    if (bars.length < 2) return "";
    const pad = { l: 2, r: 64, t: 22, b: 20 }, volH = 28, gap = 20; // t: chỗ cho nhãn đỉnh; gap: chỗ cho nhãn đáy, trên cột khối lượng
    const w = width - pad.l - pad.r, h = height - pad.t - pad.b - volH - gap;
    const vals = bars.map((x) => x.close).concat([c.ref, c.high, c.low].filter(isN));
    let lo = Math.min(...vals), hi = Math.max(...vals);
    const step = niceStep((hi - lo) / 4 || 1);
    lo = Math.floor(lo / step) * step; hi = Math.ceil(hi / step) * step;
    const x = (i) => pad.l + (i / (bars.length - 1)) * w;
    const y = (v) => pad.t + (1 - (v - lo) / (hi - lo || 1)) * h;
    const ry = isN(c.ref) ? y(c.ref) : pad.t + h, last = isN(c.last) ? c.last : bars[bars.length - 1].close, ly = y(last);
    const lastY = isN(c.ref) && Math.abs(ly - ry) < 18 ? (ly <= ry ? ry - 18 : ry + 18) : ly, pills = isN(c.ref) ? [ry, lastY] : [lastY];
    let out = "";
    for (let v = lo; v <= hi + step / 2; v += step) {
      out += `<line x1="${pad.l}" x2="${pad.l + w}" y1="${f1(y(v))}" y2="${f1(y(v))}" stroke="${HAIR}"/>`;
      if (pills.every((py) => Math.abs(py - y(v)) >= 13)) out += txt(pad.l + w + 8, y(v) + 4, vn(v, step < 1 ? 1 : 0), ` font-size="10.5" fill="${MUTE}"`); // số trục bị nhãn giá che thì bỏ
    }
    const off = Math.max(0, Math.min(1, (ry - pad.t) / h)).toFixed(4);
    const grad = (id, stops) => `<linearGradient id="${id}" gradientUnits="userSpaceOnUse" x1="0" y1="${pad.t}" x2="0" y2="${pad.t + h}">${stops}</linearGradient>`;
    const defs = `<defs>${grad("bt-ln", `<stop offset="${off}" stop-color="${OK}"/><stop offset="${off}" stop-color="${BAD}"/>`)}`
      + `${grad("bt-ar", `<stop offset="0" stop-color="${OK}" stop-opacity=".2"/><stop offset="${off}" stop-color="${OK}" stop-opacity=".03"/><stop offset="${off}" stop-color="${BAD}" stop-opacity=".03"/><stop offset="1" stop-color="${BAD}" stop-opacity=".2"/>`)}</defs>`;
    const line = bars.map((b, i) => `${i ? "L" : "M"}${f1(x(i))} ${f1(y(b.close))}`).join("");
    out += `<path d="${line}L${f1(x(bars.length - 1))} ${f1(ry)}L${f1(x(0))} ${f1(ry)}Z" fill="url(#bt-ar)"/>`;
    if (isN(c.ref)) out += `<line x1="${pad.l}" x2="${pad.l + w}" y1="${f1(ry)}" y2="${f1(ry)}" stroke="#9aa1ad" stroke-dasharray="4 4"/>`;
    const idx = (t, pickMax) => { const i = isN(t) ? bars.findIndex((b) => b.time === t) : -1; if (i >= 0) return i; let k = 0; bars.forEach((b, j) => { if (pickMax ? b.close > bars[k].close : b.close < bars[k].close) k = j; }); return k; };
    const guide = (v, label, i, below) => {
      if (!isN(v)) return "";
      const yy = y(v), cx = Math.min(Math.max(x(i), pad.l + 72), pad.l + w - 72);
      return `<line x1="${pad.l}" x2="${pad.l + w}" y1="${f1(yy)}" y2="${f1(yy)}" stroke="${GOLD}" stroke-width="1" opacity=".55"/>`
        + `<circle cx="${f1(x(i))}" cy="${f1(yy)}" r="2.6" fill="${GOLD}"/>`
        + txt(cx, below ? yy + 14 : yy - 6, label, ` font-size="11" font-weight="700" text-anchor="middle" fill="${INK}"${halo}`);
    };
    out += guide(c.high, `Cao ${vn(c.high, 2)}${c.highAt ? " · " + c.highAt : ""}`, idx(c.highTime, true), false)
      + guide(c.low, `Thấp ${vn(c.low, 2)}${c.lowAt ? " · " + c.lowAt : ""}`, idx(c.lowTime, false), true);
    out += `<path d="${line}" fill="none" stroke="url(#bt-ln)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>`;
    const pill = (yy, text, fill) => `<rect x="${pad.l + w + 3}" y="${f1(yy - 8.5)}" width="${pad.r - 4}" height="17" rx="8.5" fill="${fill}"/>` + txt(pad.l + w + 3 + (pad.r - 4) / 2, yy + 3.8, text, ` font-size="10.5" font-weight="700" text-anchor="middle" fill="#fff"`);
    if (isN(c.ref)) out += pill(ry, vn(c.ref, 2), "#8b93a1");
    out += `<circle cx="${f1(x(bars.length - 1))}" cy="${f1(ly)}" r="3.4" fill="${isN(c.ref) && last < c.ref ? BAD : OK}" stroke="#fff" stroke-width="2"/>`;
    out += pill(lastY, vn(last, 2), isN(c.ref) && last < c.ref ? BAD : OK);
    const vmax = Math.max(...bars.map((b) => b.volume || 0), 1), vy = pad.t + h + gap, bw = Math.max(1, (w / bars.length) * 0.62);
    bars.forEach((b, i) => { const vh = ((b.volume || 0) / vmax) * volH; if (vh > 0) out += `<rect x="${f1(x(i) - bw / 2)}" y="${f1(vy + volH - vh)}" width="${f1(bw)}" height="${f1(vh)}" rx="1" fill="#d3d7de"/>`; });
    let hour = -1;
    bars.forEach((b, i) => {
      const hr = new Date((b.time + 7 * 3600) * 1000).getUTCHours();
      if (hr !== hour) out += txt(Math.min(Math.max(x(i), pad.l + 9), pad.l + w - 9), height - 5, `${hr}h`, ` font-size="10.5" text-anchor="middle" fill="${MUTE}"`);
      hour = hr;
    });
    return svgOf(width, height, out, defs);
  }

  /* Khối lượng khớp lũy kế toàn thị trường (/api/home/liquidity): phiên này (xanh than, có nền), phiên trước (nâu vàng), bình quân 5 phiên (xám,
   * đứt), trục ngang là phút giao dịch 9h–15h bỏ nghỉ trưa. Hai dải nền xanh, đỏ là khung 30 phút tiền lớn vào, ra (surges). Phiên đang chạy:
   * chấm rỗng là phiên trước ở cùng giờ, mốc so sánh của con số "so với cùng giờ". */
  function paceChart(p, { width = HALF, height = DAY_H } = {}) {
    if (!p || !(p.today || []).length) return "";
    const pad = { l: 2, r: 40, t: 10, b: 20 }, w = width - pad.l - pad.r, h = height - pad.t - pad.b;
    const top = Math.max(p.total, p.now, ...p.average), step = niceStep(top / 4), hi = Math.ceil(top / step) * step || 1;
    const x = (m) => pad.l + (m / SESSION_MIN) * w, y = (v) => pad.t + (1 - v / hi) * h;
    let out = "";
    for (const [k, color] of [["in", OK], ["out", BAD]]) {
      const g = p.surges && p.surges[k];
      if (g) out += `<rect x="${f1(x(g.minutes[0]))}" y="${pad.t}" width="${f1(x(g.minutes[1]) - x(g.minutes[0]))}" height="${f1(h)}" fill="${color}" opacity=".13"/>`;
    }
    for (let v = 0; v <= hi + step / 2; v += step) out += `<line x1="${pad.l}" x2="${pad.l + w}" y1="${f1(y(v))}" y2="${f1(y(v))}" stroke="${v ? HAIR : "#c9ccd3"}"/>` + txt(pad.l + w + 6, y(v) + 4, vn(v / 1e6), ` font-size="10.5" fill="${MUTE}"`);
    for (const [m, s] of [[0, "9h"], [60, "10h"], [120, "11h"], [150, "13h"], [210, "14h"], [SESSION_MIN, "15h"]]) out += txt(Math.min(Math.max(x(m), pad.l + 8), pad.l + w - 8), height - 5, s, ` font-size="10.5" text-anchor="middle" fill="${MUTE}"`);
    const path = (xs) => `M${f1(x(0))} ${f1(y(0))}` + xs.map((v, i) => `L${f1(x(p.minutes[i]))} ${f1(y(v))}`).join("");
    const line = (xs, color, size, dash = "") => `<path d="${path(xs)}" fill="none" stroke="${color}" stroke-width="${size}" stroke-linejoin="round"${dash}/>`;
    out += line(p.average, AVG_LINE, 1.5, ` stroke-dasharray="5 4"`) + line(p.before, WAS_LINE, 1.8);
    out += `<path d="${path(p.today)}L${f1(x(p.minute))} ${f1(y(0))}Z" fill="${NAVY}" opacity=".07"/>` + line(p.today, NAVY, 2.6);
    if (p.live) out += `<circle cx="${f1(x(p.minute))}" cy="${f1(y(p.same))}" r="3.6" fill="#fff" stroke="${WAS_LINE}" stroke-width="1.8"/>`;
    out += `<circle cx="${f1(x(p.minute))}" cy="${f1(y(p.now))}" r="4" fill="${NAVY}" stroke="#fff" stroke-width="2"/>`;
    return svgOf(width, height, out);
  }

  /* Cột giá trị ròng theo phiên: mua ròng xanh lên trên vạch 0, bán ròng đỏ quay xuống; cột của phiên đang chạy nhạt hơn (tạm tính).
   * Phiên không có số: "chưa có" nếu là phiên đang xem (tự doanh công bố sau phiên), "–" nếu là phiên cũ. */
  function netBars(rows, { width = PANEL, height = 92, live = "" } = {}) {
    const xs = (rows || []).filter((r) => r && r.date), vals = xs.filter((r) => isN(r.net));
    if (!vals.length) return "";
    const top = 14, foot = 16, hi = Math.max(0, ...vals.map((r) => r.net)), lo = Math.max(0, ...vals.map((r) => -r.net)), span = hi + lo || 1;
    const plot = height - top - foot - 12, zero = top + (plot * hi) / span, step = width / xs.length, w = Math.min(20, step * 0.56);
    const last = xs[xs.length - 1].date;
    let out = `<line x1="0" x2="${width}" y1="${f1(zero)}" y2="${f1(zero)}" stroke="#b7bcc6"/>`;
    xs.forEach((r, i) => {
      const cx = i * step + step / 2;
      out += txt(cx, height - 3, dm(r.date), ` font-size="9.5" text-anchor="middle" fill="${MUTE}"`);
      if (!isN(r.net)) { out += txt(cx, zero - 4, r.date === last ? "chưa có" : "–", ` font-size="9" text-anchor="middle" fill="${MUTE}"`); return; }
      const h = Math.max(1, (Math.abs(r.net) / span) * plot), x = cx - w / 2, up = r.net >= 0, y = up ? zero - h : zero;
      out += `<rect x="${f1(x)}" y="${f1(y)}" width="${f1(w)}" height="${f1(h)}" rx="2" fill="${up ? OK : BAD}"${r.date === live ? ' opacity=".5"' : ""}/>`
        + txt(cx, up ? y - 3 : y + h + 10, vn(r.net / 1e9, Math.abs(r.net) < 1e10 ? 1 : 0), ` font-size="9.5" font-weight="700" text-anchor="middle" fill="${INK}"`);
    });
    return svgOf(width, height, out);
  }

  /* Cung tròn (độ, 0 = 12 giờ, theo chiều kim đồng hồ) cho biểu đồ tròn rỗng. */
  function arc(cx, cy, r, a0, a1) {
    const p = (a) => [cx + r * Math.sin((a * Math.PI) / 180), cy - r * Math.cos((a * Math.PI) / 180)];
    const [x0, y0] = p(a0), [x1, y1] = p(a1);
    return `M${f1(x0)} ${f1(y0)}A${f1(r)} ${f1(r)} 0 ${a1 - a0 > 180 ? 1 : 0} 1 ${f1(x1)} ${f1(y1)}`;
  }
  /* Biểu đồ tròn rỗng: các phần theo thứ tự, khe trắng 2 px giữa hai phần, chữ ở giữa (số lớn + dòng nhỏ). */
  function donut(parts, { size = 120, thick = 16, top = "", sub = "" } = {}) {
    const xs = (parts || []).filter((p) => isN(p.value) && p.value > 0), total = xs.reduce((a, p) => a + p.value, 0);
    if (!total) return "";
    const c = size / 2, r = c - thick / 2, gap = xs.length > 1 ? (2 / r) * (180 / Math.PI) : 0;
    let a = 0, out = "";
    for (const p of xs) {
      const span = (p.value / total) * 360;
      if (span >= 359.99) out += `<circle cx="${c}" cy="${c}" r="${f1(r)}" fill="none" stroke="${p.color}" stroke-width="${thick}"/>`;
      else if (span > gap) out += `<path d="${arc(c, c, r, a + gap / 2, a + span - gap / 2)}" fill="none" stroke="${p.color}" stroke-width="${thick}"/>`;
      a += span;
    }
    if (top) out += txt(c, c + (sub ? 3 : 7), e(top), ` font-size="${size >= 130 ? 21 : 19}" font-weight="800" text-anchor="middle" fill="${INK}"`);
    if (sub) out += txt(c, c + 19, e(sub), ` font-size="10.5" font-weight="700" text-anchor="middle" fill="${MUTE}"`);
    return svgOf(size, size, out);
  }

  /* Tác động theo mã, dạng bướm: mã đè chỉ số bên trái (đỏ), mã kéo bên phải (xanh), cùng một thang; số điểm ở đầu cột. */
  function impactSvg(m, { width = HALF } = {}) {
    const n = Math.max(m.up.length, m.down.length);
    if (!n) return "";
    const head = 20, row = 25, height = head + n * row, mid = width / 2, sym = 40, val = 50, room = mid - sym - val - 6;
    const max = Math.max(...m.up.concat(m.down).map((x) => Math.abs(x.points)), 0.01);
    const cap = ` font-size="10" font-weight="800" letter-spacing=".8"`;
    let out = txt(mid - 10, 11, "KÉO GIẢM", `${cap} text-anchor="end" fill="${BAD}"`) + txt(mid + 10, 11, "KÉO TĂNG", `${cap} fill="${OK}"`);
    for (let i = 0; i < n; i++) {
      const y0 = head + i * row, cy = y0 + row / 2, d = m.down[i], u = m.up[i];
      if (i) out += `<line x1="0" x2="${width}" y1="${f1(y0)}" y2="${f1(y0)}" stroke="${HAIR}"/>`;
      if (d) {
        const w = Math.max(1.5, (Math.abs(d.points) / max) * room);
        out += `<rect x="${f1(mid - w)}" y="${f1(cy - 6)}" width="${f1(w)}" height="12" rx="2" fill="${BAD}"/>`
          + txt(mid - w - 5, cy + 4, sv(d.points, 2), ` font-size="12" font-weight="700" text-anchor="end" fill="${BAD}"`) + txt(0, cy + 4.5, e(d.symbol), ` font-size="12.5" font-weight="800" fill="${INK}"`);
      }
      if (u) {
        const w = Math.max(1.5, (Math.abs(u.points) / max) * room);
        out += `<rect x="${f1(mid)}" y="${f1(cy - 6)}" width="${f1(w)}" height="12" rx="2" fill="${OK}"/>`
          + txt(mid + w + 5, cy + 4, sv(u.points, 2), ` font-size="12" font-weight="700" fill="${OK}"`) + txt(width, cy + 4.5, e(u.symbol), ` font-size="12.5" font-weight="800" text-anchor="end" fill="${INK}"`);
      }
    }
    out += `<line x1="${f1(mid)}" x2="${f1(mid)}" y1="${head - 4}" y2="${height}" stroke="#9aa1ad"/>`;
    return svgOf(width, height, out);
  }

  /* Thác cộng dồn: tổng điểm các mã kéo tăng, rồi các mã kéo giảm, ra mức đổi của chỉ số (đã chia phần lệch) hoặc tổng các mã. */
  function waterfall(w, { width = HALF } = {}) {
    if (!w) return "";
    const rows = [
      { name: "Các mã kéo tăng", a: 0, b: w.up, v: w.up, fill: OK },
      { name: "Các mã kéo giảm", a: w.up, b: r2(w.up + w.down), v: w.down, fill: BAD },
      { name: w.fitted ? "VN-Index" : "Cộng các mã", a: 0, b: w.net, v: w.net, fill: NAVY },
    ];
    const lab = 116, val = 58, plot = width - lab - val, row = 22, height = rows.length * row + 2;
    const all = rows.flatMap((r) => [r.a, r.b]), lo = Math.min(0, ...all), hi = Math.max(0, ...all);
    const x = (v) => lab + ((v - lo) / (hi - lo || 1)) * plot;
    let out = "";
    rows.forEach((r, i) => {
      const cy = i * row + row / 2, x0 = x(Math.min(r.a, r.b)), x1 = x(Math.max(r.a, r.b));
      out += txt(0, cy + 4, r.name, ` font-size="12" font-weight="${i === 2 ? 800 : 600}" fill="${i === 2 ? INK : TEXT}"`)
        + `<rect x="${f1(x0)}" y="${f1(cy - 6)}" width="${f1(Math.max(1.5, x1 - x0))}" height="12" rx="2" fill="${r.fill}"/>`
        + txt(width, cy + 4, sv(r.v, 2), ` font-size="12.5" font-weight="800" text-anchor="end" fill="${r.v > 0 ? OK : r.v < 0 ? BAD : INK}"`);
      if (i < 2) out += `<line x1="${f1(x(r.b))}" x2="${f1(x(r.b))}" y1="${f1(cy + 6)}" y2="${f1(cy + row - 6)}" stroke="#9aa1ad" stroke-dasharray="2 2"/>`;
    });
    out += `<line x1="${f1(x(0))}" x2="${f1(x(0))}" y1="0" y2="${height}" stroke="#c9ccd3"/>`;
    return svgOf(width, height, out);
  }

  const CSS = `
#bt{width:${WIDTH}px;font:14.5px/1.45 "Inter Brief",Arial,"Liberation Sans",sans-serif;color:${TEXT};background:${PAPER};font-feature-settings:"tnum" 1}
#bt *{box-sizing:border-box}#bt h1,#bt h2,#bt h3,#bt p,#bt ol{margin:0}#bt strong{color:${INK};font-weight:700}
#bt .dn,#bt b.dn{color:${BAD}}#bt .up,#bt b.up{color:${OK}}#bt .mu{color:${MUTE}}
#bt .band{height:5px;background:linear-gradient(90deg,${NAVY} 0 72%,${GOLD} 72% 100%)}
#bt header{background:#fff;padding:20px 36px 18px}
#bt .top{display:flex;justify-content:space-between;align-items:center;gap:20px;min-height:32px}
#bt .eb{display:flex;align-items:center;gap:12px;font-size:13px;color:${MUTE};white-space:nowrap}
#bt .eb b{color:${GOLD_T};font-size:11.5px;font-weight:800;letter-spacing:2.2px;text-transform:uppercase}
#bt .eb u{display:block;width:1px;height:14px;background:${LINE}}
#bt .tag{font-style:normal;border:1px solid ${NAVY};color:${NAVY};border-radius:999px;padding:1px 10px;font-size:12px;font-weight:700}
#bt .pg{font-style:normal;font-size:12px;font-weight:800;color:${GOLD_T}}
#bt .logo{display:block;height:30px;width:auto}
#bt h1{font-size:31px;line-height:1.15;font-weight:800;letter-spacing:-.3px;color:${NAVY};margin-top:14px}#bt h1 span{color:${GOLD_T}}
#bt .rule{width:56px;height:3px;border-radius:2px;background:${GOLD};margin:12px 0 10px}
#bt .lead{font-size:16px}#bt .lead em{font-style:normal;font-weight:800;color:${INK};background:linear-gradient(transparent 60%,#f1e2bf 60%)}
#bt .kp{display:grid;grid-template-columns:repeat(4,1fr);background:${NAVY};padding:0 20px}
#bt .kp>div{padding:13px 16px 14px;border-left:1px solid rgba(255,255,255,.12)}#bt .kp>div:first-child{border-left:0}
#bt .kp small{display:block;font-size:10.5px;font-weight:700;letter-spacing:1.4px;text-transform:uppercase;color:${GOLD_L}}
#bt .kp b{display:block;font-size:25px;line-height:1.3;font-weight:800;letter-spacing:-.4px;color:#fff;white-space:nowrap}#bt .kp b.dn{color:#ff9d92}#bt .kp b.up{color:#6fdcaa}
#bt .kp span{display:block;font-size:12px;line-height:1.35;color:#b9c3d9}
#bt main{padding:14px 36px 0;display:grid;gap:12px}
#bt .row{display:grid;gap:12px}#bt .r2{grid-template-columns:1fr 1fr}
#bt .sec{background:#fff;border:1px solid ${LINE};border-radius:12px;overflow:hidden}
#bt .hd{display:flex;align-items:baseline;gap:10px;padding:10px 14px 8px;border-bottom:1px solid ${LINE}}
#bt .hd i{flex:none;font-style:normal;font-size:12px;font-weight:800;letter-spacing:.6px;color:${GOLD_T};padding-right:10px;border-right:1px solid ${LINE}}
#bt .hd h2{font-size:15px;font-weight:800;color:${NAVY};letter-spacing:-.1px;white-space:nowrap}
#bt .hd small{margin-left:auto;font-size:11.5px;color:${MUTE};text-align:right;line-height:1.3}
#bt .bs{display:flex;align-items:center;gap:10px;padding:9px 14px;font-size:14px}#bt .bs i{font-style:normal;font-size:12px;font-weight:800;color:${MUTE};padding-right:10px;border-right:1px solid ${LINE}}
#bt .bs h2{font-size:14px;font-weight:800;color:${NAVY}}#bt .bs span{margin-left:auto;color:${TEXT}}#bt .bs b{font-size:18px;font-weight:800;color:${INK}}#bt .bs b.up{color:${OK}}#bt .bs b.dn{color:${BAD}}
#bt .bd{padding:10px 14px 12px}#bt .bd svg{display:block}
#bt h3{font-size:10.5px;font-weight:800;letter-spacing:.8px;text-transform:uppercase;color:${MUTE};margin-bottom:7px}
#bt table.tb{width:100%;border-collapse:collapse;font-size:13px}
#bt .tb th{font-size:10.5px;font-weight:700;letter-spacing:.6px;text-transform:uppercase;color:${MUTE};text-align:left;padding:0 6px 6px;border-bottom:1px solid #d9d2c4;white-space:nowrap}
#bt .tb td{padding:6px;border-bottom:1px solid ${HAIR};color:${INK};white-space:nowrap}
#bt .tb tr:last-child td{border-bottom:0}#bt .tb .n{text-align:right}#bt .tb td.nm{font-weight:700}#bt .tb td.wr{white-space:normal;color:${TEXT};font-size:12px;line-height:1.3}
#bt .tb th:first-child,#bt .tb td:first-child{padding-left:0}#bt .tb th:last-child,#bt .tb td:last-child{padding-right:0}
#bt .tb tr.now td{background:#f6efdf;font-weight:800}#bt .tb tr.now td:first-child{padding-left:6px}
#bt .tb .dn{color:${BAD}}#bt .tb .up{color:${OK}}
#bt .st{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;margin-top:10px;border-top:1px solid ${LINE}}
#bt .st>div{padding:8px 10px 0;border-left:1px solid ${HAIR};white-space:nowrap}#bt .st>div:first-child{border-left:0;padding-left:0}
#bt .st small{display:block;font-size:10.5px;font-weight:700;letter-spacing:.5px;text-transform:uppercase;color:${MUTE}}
#bt .st b{display:inline-block;font-size:14px;font-weight:800;color:${INK};margin-top:1px}#bt .st span{font-size:11px;color:${MUTE};margin-left:4px}
#bt .bz{display:flex;align-items:center;gap:16px}#bt .bz svg{flex:none}
#bt .lg{flex:1;display:grid;gap:7px;font-size:13px}#bt .lg>div{display:grid;grid-template-columns:12px 1fr auto;column-gap:8px;align-items:center}
#bt .lg i,#bt i.sw{display:inline-block;width:10px;height:10px;border-radius:3px}#bt .lg b{font-size:16px;font-weight:800;color:${INK};text-align:right}
#bt .lg small{grid-column:2/4;font-size:11.5px;color:${MUTE}}#bt .lg small i{width:8px;height:8px;margin-right:5px;vertical-align:0}
#bt .bz+table{margin-top:16px}#bt .bz+table td{padding:9px 6px}#bt .tb td.wd{width:104px}#bt .wd div{display:flex;justify-content:space-between;font-size:12px;font-weight:700;line-height:1.25}
#bt .wd span{display:flex;gap:1px;height:4px;margin-top:2px}#bt .wd span i{display:block;border-radius:1px}
#bt .two{display:grid;grid-template-columns:1fr 1fr;gap:16px}
#bt .chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}#bt .chips span{background:${SOFT};border:1px solid ${HAIR};border-radius:6px;padding:2px 8px;font-size:12px;color:${MUTE}}#bt .chips b{margin-left:5px;color:${INK}}
#bt .wf{margin-top:12px;padding-top:11px;border-top:1px solid ${LINE}}
#bt .note{font-size:11.5px;line-height:1.4;color:${MUTE};margin-top:8px}
#bt .tb.sc td{padding:4px 10px;font-size:14px}#bt .tb.sc th{padding:0 10px 7px}#bt .tb.sc th.ce{text-align:center}#bt .tb.sc tr:nth-child(even) td{background:${SOFT}}
#bt .tb.sc td.br{width:36%;padding:0}#bt .tb.sc td.pc{font-size:15px;font-weight:800}
#bt .db{position:relative;display:block;height:16px}#bt .db i{position:absolute;top:0;bottom:0;border-radius:2px}
#bt .db::after{content:"";position:absolute;left:50%;top:-8px;bottom:-8px;border-left:1.5px solid ${INK}}
#bt .pn2{display:flex}#bt .pn{flex:1;min-width:0}#bt .pn+.pn{margin-left:16px;padding-left:16px;border-left:1px solid ${LINE}}
#bt .pl{display:flex;flex-wrap:wrap;gap:3px 12px;margin-top:6px;font-size:11.5px;line-height:16px;color:${MUTE}}#bt .pl b{color:${INK}}
#bt .pl i{display:inline-block;width:14px;height:0;border-top:3px solid;margin-right:5px;vertical-align:4px}#bt .pl i.ds{border-top:2px dashed}
#bt .fb{display:grid;grid-template-columns:62px 1fr 44px;gap:8px;align-items:center;height:25px;font-size:12.5px;border-bottom:1px solid ${HAIR}}
#bt .fb:last-child{border-bottom:0}#bt .fb b{color:${INK};white-space:nowrap}#bt .fb b small{font-size:9.5px;font-weight:700;color:${MUTE};margin-left:3px}#bt .fb>span:last-child{text-align:right;font-weight:700}
#bt .fb .t{position:relative;height:10px;background:${SOFT};border-radius:2px}#bt .fb .t i{position:absolute;left:0;top:0;bottom:0;border-radius:2px}
#bt i.gu{background:${OK}}#bt i.gd{background:${BAD}}
#bt .nbs{display:grid;gap:6px}
#bt .ms{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
#bt .mg{text-align:center}#bt .mg svg{width:176px;height:auto;margin:0 auto 2px}#bt .mg strong{font-size:14px}
#bt .mg p{display:flex;justify-content:center;align-items:baseline;gap:6px;font-size:13px;font-weight:700}#bt .mg p b{font-size:23px;line-height:1.2;font-weight:800}#bt .mg p small{font-size:12px}
#bt .z-fear{color:${BAD}}#bt .z-neutral{color:#a56600}#bt .z-greed{color:${OK}}
#bt .hm-dial .z-fear{stroke:${DIAL.fear}}#bt .hm-dial .z-neutral{stroke:${DIAL.neutral}}#bt .hm-dial .z-greed{stroke:${DIAL.greed}}#bt .hm-dial.none path{stroke:#d5d9e0}
#bt .hm-dial .needle,#bt .hm-dial .hub{fill:${INK};stroke:#fff}#bt .hm-dial .needle{transform-origin:100px 100px}#bt .hm-dial .was{fill:${WAS};stroke:#fff}#bt .hm-dial .pin{fill:#fff}#bt .hm-dial.none .hub{fill:${MUTE}}
#bt .nw td:first-child{width:84px;color:${GOLD_T};font-size:12px;font-weight:700;vertical-align:top}#bt .nw td:last-child{white-space:normal;line-height:1.35;font-weight:600}
#bt .ev{margin-top:8px;font-size:12px;line-height:1.4}
#bt .end{background:${NAVY};color:#dfe5f2;border-radius:12px;padding:15px 20px 16px;font-size:14px}
#bt .end h3{display:flex;align-items:center;gap:12px;font-size:11.5px;letter-spacing:2.2px;color:${GOLD_L};margin-bottom:10px}
#bt .end h3::after{content:"";flex:1;height:1px;background:rgba(217,184,108,.35)}
#bt .end h4{margin:0 0 6px;font-size:13px;font-weight:800;color:#fff}#bt .end h4 i{display:inline-block;width:20px;margin-right:8px;font-style:normal;font-size:11.5px;line-height:18px;text-align:center;border-radius:50%;border:1px solid ${GOLD_L};color:${GOLD_L}}
#bt .end .vd{font-size:15px;line-height:1.45;padding-bottom:12px;margin-bottom:12px;border-bottom:1px solid rgba(255,255,255,.14)}
#bt .end .e2{display:grid;grid-template-columns:1fr 1fr;gap:28px}#bt .end ul{list-style:none;margin:0;padding:0;display:grid;gap:7px;font-size:13.5px;line-height:1.42}
#bt .end li{padding-left:12px;position:relative}#bt .end li::before{content:"";position:absolute;left:0;top:8px;width:4px;height:4px;border-radius:50%;background:${GOLD_L}}
#bt .end strong{color:#fff}#bt .end .dn{color:#ff9d92}#bt .end .up{color:#6fdcaa}#bt .end li b.when{color:${GOLD_L}}
#bt footer{display:flex;justify-content:space-between;gap:20px;margin-top:14px;padding:11px 36px 13px;border-top:1px solid ${LINE};font-size:11.5px;color:${MUTE}}
#bt.sh{min-height:${SHORT_H}px;display:flex;flex-direction:column}#bt.sh.free{min-height:0}#bt.sh main{flex:1;align-content:start}
#bt.sh h1{font-size:34px}#bt.sh .lead{font-size:17px}#bt.sh .kp b{font-size:28px}#bt.sh .kp span{font-size:12.5px}
#bt.sh .hd h2{font-size:16px}#bt.sh .tb{font-size:14px}#bt.sh .tb td{padding:8px 6px}#bt.sh .tb td.wr{font-size:13px}
#bt.sh .fb{height:29px;font-size:13.5px}#bt.sh .end{font-size:15px}#bt.sh .end p.vd{margin:0;font-size:16.5px}#bt.sh .end ul{margin-top:2px;font-size:14.5px}`;

  const statsHtml = (xs) => `<div class="st">${xs.map((s) => `<div><small>${e(s.label)}</small><b class="${tone(s.tone)}">${e(s.value)}</b>${s.note ? `<span>${e(s.note)}</span>` : ""}</div>`).join("")}</div>`;

  /* Độ rộng toàn thị trường: biểu đồ tròn trần / tăng / đứng / giảm / sàn (các phần rời nhau, số tăng, giảm của nguồn đã gồm trần, sàn), chú
   * thích ghi đúng số tăng, giảm như ô số và câu dẫn, trần / sàn ghi "trong đó". */
  function breadthHtml(d) {
    const br = d.breadth, ceil = br.ceil || 0, floor = br.floor || 0, all = br.up + br.flat + br.down;
    if (!all) return "";
    const ring = donut([{ value: ceil, color: CEIL }, { value: br.up - ceil, color: OK }, { value: br.flat, color: FLAT }, { value: br.down - floor, color: BAD }, { value: floor, color: FLOOR }],
      { size: 128, thick: 17, top: vn(all), sub: "mã" });
    const item = (color, name, n, cls, extra) => `<div><i style="background:${color}"></i><span>${name}</span><b class="${cls}">${vn(n)}</b>${extra ? `<small>${extra}</small>` : ""}</div>`;
    return `<div class="bz">${ring}<div class="lg">${item(OK, "Tăng", br.up, "up", isN(br.ceil) ? `<i style="background:${CEIL}"></i>trong đó ${br.ceil} trần` : "")}`
      + `${item(FLAT, "Đứng giá", br.flat, "", "")}${item(BAD, "Giảm", br.down, "dn", isN(br.floor) ? `<i style="background:${FLOOR}"></i>trong đó ${br.floor} sàn` : "")}</div></div>`;
  }

  /* Từng chỉ số: điểm, mức đổi, giá trị khớp và độ rộng riêng (số mã tăng, giảm trên một thanh tăng · đứng · giảm). */
  function indicesHtml(d) {
    const wide = (x) => { const all = x.up + x.flat + x.down || 1, part = (n, color) => (n ? `<i style="flex:${f1((n / all) * 100)};background:${color}"></i>` : "");
      return `<div><b class="up">${x.up}</b><b class="dn">${x.down}</b></div><span>${part(x.up, OK)}${part(x.flat, FLAT)}${part(x.down, BAD)}</span>`; };
    const rows = d.indices.map((x) => `<tr><td class="nm">${e(x.name)}${x.old ? ` <span class="mu">${dm(x.old)}</span>` : ""}</td><td class="n">${vn(x.close, 2)}</td>`
      + `<td class="n ${tone(toneOf(x.change))}">${sv(x.change, 2)}</td><td class="n ${tone(toneOf(x.change))}">${sv(x.pct, 2)}%</td><td class="n">${isN(x.match) ? vn(x.match / 1e9) : "–"}</td><td class="wd">${wide(x)}</td></tr>`).join("");
    return `<table class="tb"><thead><tr><th>Chỉ số</th><th class="n">Điểm</th><th class="n">+/−</th><th class="n">%</th><th class="n">Khớp, tỷ</th><th>Mã tăng, giảm</th></tr></thead><tbody>${rows}</tbody></table>`;
  }

  function impactHtml(m) {
    return impactSvg(m)
      + (m.flow ? `<div class="wf"><h3>Cộng dồn điểm${m.at ? ` · số lúc ${e(m.at)}` : ""}</h3>${waterfall(m.flow)}</div>` : "")
      + (m.chips.length ? `<div class="chips">${m.chips.map((c) => `<span>${e(c.label)}<b class="${tone(c.tone)}">${e(c.value)}</b></span>`).join("")}</div>` : "")
      + (m.note ? `<p class="note">${e(m.note)}</p>` : "");
  }

  /* Nhóm ngành, cả khổ ảnh: cột % giá lệch hai bên vạch 0 (cùng thang), số mã tăng / giảm trong ngành, tỷ trọng khớp, khối ngoại. */
  function sectorHtml(s) {
    const bar = (p) => { const w = Math.min(50, (Math.abs(p) / s.max) * 50); return `<span class="db"><i class="${p >= 0 ? "gu" : "gd"}" style="left:${f1(p >= 0 ? 50 : 50 - w)}%;width:${f1(w)}%"></i></span>`; };
    const wide = (x) => (isN(x.up) && isN(x.down) ? `<span class="up">${x.up}</span> / <span class="dn">${x.down}</span>` : "–");
    const tr = (x) => `<tr><td class="nm">${e(x.group)}</td><td class="br">${bar(x.pct)}</td><td class="n pc ${tone(toneOf(x.pct))}">${sv(x.pct, 2)}%</td><td class="n">${wide(x)}</td>`
      + `<td class="n">${vn(x.share, 1)}%</td><td class="n ${tone(toneOf(x.foreign))}">${tyN(x.foreign)}</td></tr>`;
    return `<table class="tb sc"><thead><tr><th>Ngành</th><th class="ce">Giảm · Tăng</th><th class="n">% giá</th><th class="n">Mã tăng / giảm</th><th class="n">Tỷ trọng khớp</th><th class="n">Khối ngoại ròng, tỷ</th></tr></thead>`
      + `<tbody>${s.rows.map(tr).join("")}</tbody></table>`;
  }

  /* Thanh khoản và dòng tiền: đồ thị đường, chú thích ba đường kèm số tới cùng giờ, khung giờ tiền lớn vào / ra. */
  function flowHtml(p) {
    const key = (color, name, v, cls = "") => `<span><i class="${cls}" style="border-color:${color}"></i>${name} <b>${mcp(v)}</b></span>`, g = p.surges || {};
    const slot = (label, x, tone2) => ({ label, value: x ? `${x.from}–${x.to}` : "không có", note: x ? `${sv(x.points, 2)} điểm` : "", tone: x ? tone2 : "" });
    return `${paceChart(p)}<div class="pl">${key(NAVY, dm(p.session), p.now)}${key(WAS_LINE, dm(p.prev), p.same)}${key(AVG_LINE, `TB ${p.avg_sessions} phiên`, p.average_same, "ds")}<span>${p.live ? `triệu CP tới ${e(p.until)}` : "triệu CP"}</span></div>`
      + statsHtml([slot("Tiền lớn vào", g.in, "up"), slot("Tiền lớn ra", g.out, "down")]);
  }

  /* Khối ngoại và tự doanh: mã mua / bán ròng nhiều nhất (cột ngang, cùng thang; mã ngoài HOSE có ghi sàn) và hai biểu đồ cột 10 phiên
   * thẳng ngày nhau. */
  /* Hai cột mã khối ngoại mua / bán ròng nhiều nhất (cùng thang), n mã mỗi bên. */
  function foreignLists(x, n = FOREIGN_ROWS) {
    const buys = x.buys.slice(0, n), sells = x.sells.slice(0, n), max = Math.max(...buys.concat(sells).map((r) => Math.abs(r.value)), 1);
    const list = (title, xs, cls) => `<div><h3>${title}</h3>${xs.map((r) => `<div class="fb"><b>${e(r.symbol)}${r.exch && r.exch !== "HOSE" && EXCH[r.exch] ? `<small>${EXCH[r.exch]}</small>` : ""}</b>`
      + `<span class="t"><i class="${cls === "up" ? "gu" : "gd"}" style="width:${f1((Math.abs(r.value) / max) * 100)}%"></i></span><span class="${cls}">${tyN(r.value)}</span></div>`).join("") || `<p class="note">Không có mã nào.</p>`}</div>`;
    return `<div class="two">${list("Khối ngoại mua ròng, tỷ", buys, "up")}${list("Khối ngoại bán ròng, tỷ", sells, "dn")}</div>`;
  }

  function foreignHtml(x) {
    const left = `<div class="pn">${foreignLists(x)}</div>`;
    const bars = (title, rows) => { const svg = netBars(rows, { live: x.live }); return svg ? `<div><h3>${title}</h3>${svg}</div>` : ""; };
    const charts = [bars("Khối ngoại ròng, tỷ", x.flows && x.flows.foreign), bars("Tự doanh ròng, tỷ", x.flows && x.flows.prop)].filter(Boolean);
    return `<div class="pn2">${left}${charts.length ? `<div class="pn nbs">${charts.join("")}</div>` : ""}</div>`;
  }

  /* Basis: một dòng, chỉ con số (người dùng yêu cầu 29/12/2026): dương xanh, âm đỏ. Số của phiên cũ thì ghi ngày. */
  const basisHtml = (x) => `<div class="sec bs"><i>Phụ</i><h2>Basis (VN30F1M − VN30)</h2><span>${[x.at, x.old && dm(x.old)].filter(Boolean).map((t) => t + " · ").join("")}${vn(x.future, 1)} − ${vn(x.index, 2)} =</span>`
    + `<b class="${tone(toneOf(x.basis))}">${sv(x.basis, 2)}</b></div>`;

  /* Bốn đồng hồ một hàng như trang chủ: kim là điểm nay, vạch xanh dương là phiên trước; số nguyên và mũi tên đổi cũng in như trang. */
  function moodHtml(m) {
    const name = { fear: "Sợ hãi", neutral: "Trung tính", greed: "Hưng phấn", ...m.names };
    const cell = (g) => {
      const zone = Core.zoneOf(g.score, m.zones), d = Core.moved(g.score, g.prev);
      const move = d === null ? "" : `<small class="${d > 0 ? "up" : "dn"}">${Core.TREND[d > 0 ? "up" : "down"]}${vn(Math.abs(d))}</small>`;
      return `<div class="mg">${Core.dial(g.score, g.prev, m.zones)}<strong>${e(g.label)}</strong><p class="${zone ? `z-${zone}` : "mu"}"><b>${vn(g.score)}</b>${move}<span>${zone ? e(name[zone]) : "Chưa đủ số"}</span></p></div>`;
    };
    return `<div class="ms">${m.gauges.map(cell).join("")}</div>`;
  }

  const newsHtml = (n) => `<table class="tb nw"><tbody>${n.items.map((x) => `<tr><td>${e(x.time)}</td><td>${e(x.title)}</td></tr>`).join("")}</tbody></table>`;

  function levelsHtml(l) {
    const tr = (x) => `<tr class="${x.key === "now" ? "now" : ""}"><td class="nm">${e(x.name)}</td><td class="n">${x.key === "now" ? vn(x.v, 2) : pts(x.v)}</td><td class="n ${x.key === "now" ? "" : tone(toneOf(x.dist))}">${isN(x.dist) ? sv(x.dist, 1) + "%" : ""}</td><td class="wr">${e(x.from)}</td></tr>`;
    return `<table class="tb"><thead><tr><th>Mốc</th><th class="n">Điểm</th><th class="n">Cách</th><th>Căn cứ</th></tr></thead><tbody>${l.rows.map(tr).join("")}</tbody></table>`
      + (l.events.length ? `<p class="ev"><strong>Lịch:</strong> ${l.events.map((x) => `${e(x.day)} ${dm(x.date)}: ${e(x.text)}`).join("; ")}.</p>` : "");
  }

  /* Nhãn trạng thái ở đầu ảnh: sau phiên, hết phiên sáng (11h30–13h) hoặc tạm tính lúc mấy giờ. */
  function stateTag(b) {
    if (!b.live) return "Sau phiên";
    return /^1(1:[3-5]\d|2:\d\d)$/.test(b.time || "") ? `Hết phiên sáng · ${b.time}` : `Tạm tính lúc ${b.time}`;
  }

  /* Kết luận: 1 nhận định cả khổ; 2 điểm nhấn và 3 quan điểm, hành động nằm cạnh nhau. */
  function endHtml(x) {
    const li = (xs) => `<ul>${xs.map((t) => `<li>${t}</li>`).join("")}</ul>`, part = (n, name, body) => `<div><h4><i>${n}</i>${name}</h4>${body}</div>`;
    const two = [x.highlights.length ? part(2, "Điểm nhấn", li(x.highlights.map(rich))) : "",
      x.actions.length ? part(3, "Quan điểm và hành động", li(x.actions.map((a) => `<b class="when">${e(a.when)}:</b> ${rich(a.text)}`))) : ""].filter(Boolean);
    return `<div class="end"><h3>${e(x.title)}</h3><div class="vd">${part(1, "Nhận định", `<p>${rich(x.verdict)}</p>`)}</div>${two.length ? `<div class="e2">${two.join("")}</div>` : ""}</div>`;
  }

  /* Một trang ảnh: dải xanh than, phần đầu (nhãn, ngày, trạng thái, logo, tiêu đề), câu dẫn và 4 ô số (chỉ ảnh đầu), thân, chân trang.
   * CSS nằm trong #bt để chuyển thành ảnh. fontCss: @font-face nhúng sẵn, thiếu thì dùng Arial. logo: data URL của logo KIS, trống thì
   * bỏ. part: "1/2", "2/2" khi bản tin chia hai ảnh. cls: "sh" cho bản Ngắn (khung 4:5). Ảnh không ghi nguồn (người dùng bỏ 28/12/2026). */
  function page(b, body, { made = new Date(), fontCss = "", logo = "", part = "", top = true, cls = "", name = "" } = {}) {
    const stamp = made.toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric", hour12: false });
    const heading = e(b.heading || `BẢN TIN VNINDEX TRONG NGÀY ${dmy(b.session)}`).replace(/(\d{2}\/\d{2}\/\d{4})$/, "<span>$1</span>");
    const lead = top && b.title && b.title.text ? `<p class="lead">${rich(b.title.text).replace("{hot}", `<em>${e(b.title.hot)}</em>`)}</p>` : "";
    const kp = top ? `<div class="kp">${(b.kpis || []).slice(0, 4).map((k) => `<div><small>${e(k.label || "")}</small><b class="${tone(k.tone)}">${e(k.value)}</b><span>${e(k.note)}</span></div>`).join("")}</div>` : "";
    return `<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>${e(name || fileName(b))}</title></head>`
      + `<body style="margin:0;background:${PAPER}"><div id="bt"${cls ? ` class="${cls}"` : ""}><style>${fontCss}${CSS}</style><div class="band"></div>`
      + `<header><div class="top"><div class="eb"><b>Thị trường cơ sở</b><u></u><span>${upper(weekday(b.session))}, ${dmy(b.session)}</span><i class="tag">${e(stateTag(b))}</i>`
      + `${part ? `<i class="pg">Phần ${e(part)}</i>` : ""}</div>${logo ? `<img class="logo" src="${e(logo)}" alt="KIS">` : ""}</div><h1>${heading}</h1><div class="rule"></div>${lead}</header>`
      + `${kp}<main>${body}</main><footer><span>Thông tin tham khảo, không phải khuyến nghị mua bán.</span><span>Tạo lúc ${e(stamp)}</span></footer><div class="band"></div></div></body></html>`;
  }

  /* Khung một mục có số thứ tự; mỗi lần dựng một bộ đếm riêng, nên bản Dài chia hai ảnh vẫn đánh số liên tục 01–09. */
  function counter() {
    let no = 0;
    const sec = (title, sub, body) => (body ? `<section class="sec"><div class="hd"><i>${String(++no).padStart(2, "0")}</i><h2>${e(title)}</h2>`
      + `${sub ? `<small>${rich(sub)}</small>` : ""}</div><div class="bd">${body}</div></section>` : "");
    const row = (...parts) => { const xs = parts.filter(Boolean); return xs.length ? `<div class="row ${xs.length > 1 ? "r2" : ""}">${xs.join("")}</div>` : ""; };
    return { sec, row };
  }
  const signed = (x, text) => (x > 0 ? `[+${text}+]` : x < 0 ? `[-${text}-]` : text);
  const netOf = (name, x) => (isN(x) ? `${name} ${signed(x, ty(x))}` : "");

  /* Các hàng của bản tin đủ theo thứ tự người dùng chốt 29/12/2026, mỗi hàng có khóa để chia ảnh. Thiếu số thì bỏ mục. */
  function rows(b) {
    const { sec, row } = counter();
    const d = b.day, fx = b.foreign, p = b.flow, m = b.impact, s = b.sectors, md = b.mood;
    return [
      ["day", row(sec("Diễn biến trong phiên", "VN-Index", d ? (d.chart ? dayChart(d.chart) : "") + statsHtml(d.stats) : ""),
        sec("Thanh khoản và dòng tiền", p && isN(p.pct) ? `${signed(p.pct, `${sv(p.pct)}%`)} so với ${p.live ? "cùng giờ" : "phiên"} ${dm(p.prev)}` : "", p ? flowHtml(p) : ""))],
      ["breadth", row(sec("Độ rộng và các chỉ số", "", d ? breadthHtml(d) + indicesHtml(d) : ""), sec("Tác động tới VN-Index", "điểm", m ? impactHtml(m) : ""))],
      ["sector", row(sec("Nhóm ngành trong phiên", s ? `[+${s.rise} ngành tăng+], [-${s.fall} ngành giảm-]` : "", s ? sectorHtml(s) : ""))],
      ["foreign", row(sec("Khối ngoại và tự doanh", fx ? [netOf("khối ngoại", fx.net), netOf("tự doanh", fx.prop)].filter(Boolean).join(" · ") : "", fx ? foreignHtml(fx) : ""))],
      ["mood", row(sec("Tâm lý thị trường", `ngắn hạn, thang 0–100${md && md.session && md.session !== b.session ? ` · số phiên ${dm(md.session)}` : ""}`, md ? moodHtml(md) : ""))],
      ["news", row(sec("Tin đáng chú ý", "", b.news && b.news.items.length ? newsHtml(b.news) : ""), sec(b.next ? b.next.title : "", "", b.next ? levelsHtml(b.next) : ""))],
      ["basis", b.basis ? basisHtml(b.basis) : ""],
      ["end", b.end ? endHtml(b.end) : ""],
    ];
  }
  // Bản Dài chia hai ảnh ở mục Khối ngoại: ảnh 1 là diễn biến, thanh khoản, độ rộng, tác động, ngành; ảnh 2 là phần còn lại và kết luận.
  const LONG_SPLIT = "foreign";

  /* Bản tin đủ trong một ảnh (dùng cho thử nghiệm và StockBrief.renderPng). */
  function buildHtml(brief, opts = {}) {
    return page(brief, rows(brief).map(([, html]) => html).join(""), opts);
  }

  /* Bản Dài: cùng nội dung bản đủ, chia hai ảnh (người dùng yêu cầu 01/01/2027); số mục liên tục, ảnh 2 không lặp câu dẫn và 4 ô số. */
  function buildPages(brief, opts = {}) {
    const all = rows(brief), cut = all.findIndex(([key]) => key === LONG_SPLIT);
    const one = all.slice(0, cut).map(([, html]) => html).join(""), two = all.slice(cut).map(([, html]) => html).join("");
    if (!two.trim()) return [page(brief, one, opts)];
    return [page(brief, one, { ...opts, part: "1/2", name: fileName(brief, 1) }), page(brief, two, { ...opts, part: "2/2", top: false, name: fileName(brief, 2) })];
  }

  /* Bản Ngắn: một ảnh 4:5, chỉ số quan trọng nhất (cùng brief nên số khớp bản Dài): câu dẫn, 4 ô số, đồ thị trong phiên, mã tác động,
   * khối ngoại mua / bán nhiều nhất, mốc gần nhất hai bên, kết luận (nhận định và hai dòng hành động gần nhất). */
  function buildShort(brief, opts = {}) {
    const b = brief, { sec, row } = counter(), d = b.day, m = b.impact, fx = b.foreign, n = b.next;
    const { dayH = SHORT_DAY_H, free = false } = opts; // free: bỏ khung 1350 để trình duyệt đo chiều cao thật của nội dung
    const impact = m && (m.up.length || m.down.length) ? impactSvg({ up: m.up.slice(0, SHORT_IMPACT), down: m.down.slice(0, SHORT_IMPACT) })
      + (m.flow ? `<div class="wf"><h3>Cộng dồn điểm${m.at ? ` · số lúc ${e(m.at)}` : ""}</h3>${waterfall(m.flow)}</div>` : "")
      + (m.chips.length ? `<div class="chips">${m.chips.map((c) => `<span>${e(c.label)}<b class="${tone(c.tone)}">${e(c.value)}</b></span>`).join("")}</div>` : "") : "";
    const near = n ? { ...n, events: [], rows: n.rows.filter((x) => x.key === "now" || Number(x.name.split(" ").pop()) <= SHORT_LEVELS) } : null;
    const end = b.end ? `<div class="end"><h3>${e(b.end.title)}</h3><p class="vd">${rich(b.end.verdict)}</p>${b.end.actions.length ? `<ul>${b.end.actions.slice(0, SHORT_ACTIONS)
      .map((a) => `<li><b class="when">${e(a.when)}:</b> ${rich(a.text)}</li>`).join("")}</ul>` : ""}</div>` : "";
    const h = Math.floor(Math.max(SHORT_DAY_MIN, Math.min(SHORT_DAY_MAX, dayH)));
    const body = row(sec("Diễn biến trong phiên", "VN-Index", d && d.chart ? dayChart(d.chart, { height: h }) : ""), sec("Tác động tới VN-Index", "điểm", impact))
      + row(sec("Khối ngoại", fx ? netOf("ròng", fx.net) : "", fx ? foreignLists(fx, SHORT_FOREIGN) : ""), sec(near ? near.title : "", "", near ? levelsHtml(near) : ""))
      + end;
    return page(b, body, { ...opts, cls: free ? "sh free" : "sh", name: fileName(b, "ngan") });
  }

  return { WIDTH, SHORT_H, SHORT_DAY_H, vn, sv, ty, rich, fileName, niceStep, nextDay, expiry, intraday, sessionBars, alignFlows, levels, newsWindow, pickNews,
    basisFacts, moodFacts, dayChart, paceChart, netBars, donut, impactSvg, waterfall, analyze, buildHtml, buildPages, buildShort };
})();
if (typeof module !== "undefined") module.exports = ReportCore;


if (typeof document !== "undefined" && document.getElementById("hm-export")) (function () {
  "use strict";
  // Ô "Xuất ảnh bản tin ▾" trên thanh StockBoard (người dùng yêu cầu 01/01/2027): bấm mở danh sách Ngắn / Dài.
  const box = document.getElementById("hm-export"), btn = document.getElementById("hm-export-btn"), menu = document.getElementById("hm-export-menu");
  const LABEL = btn.innerHTML; // biểu tượng + chữ + mũi tên (chữ ẩn khi màn hình hẹp)
  const KINDS = { short: "ảnh ngắn", long: "2 ảnh dài" };
  const GAP = 600; // ms giữa hai lần tải của bản Dài: tải dồn cùng lúc thì trình duyệt có thể bỏ file sau
  const SCALE = 2; // ảnh rộng 2160 px: nét trên điện thoại
  const FONT = "/static/vendor/fonts/inter-";
  const LOGO = "/static/img/kis-logo.png"; // logo KIS góc trên bên phải: bản chính thức trên kisvn.vn (tải 28/12/2026), nền trong suốt
  const PAPER = "#f3efe7"; // nền ảnh, như #bt của ReportCore
  // Khối board giữ bản 5 giây, market 10 giây: hỏi cùng lúc vẫn có thể lệch một nhịp làm mới. Lệch thì hỏi lại tối đa SYNC_TRIES lần.
  const SYNC_TRIES = 3, SYNC_WAIT = 2000;
  const FONT_FILES = [["vietnamese", "U+0102-0103,U+0110-0111,U+0128-0129,U+0168-0169,U+01A0-01A1,U+01AF-01B0,U+0300-0301,U+0303-0304,U+0308-0309,U+0323,U+0329,U+1EA0-1EF9,U+20AB"],
    ["latin", "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD"]];
  let fontCss = null, logoUrl = null;
  const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));

  async function base64(res) {
    let bin = "";
    for (const c of new Uint8Array(await res.arrayBuffer())) bin += String.fromCharCode(c);
    return btoa(bin);
  }

  /* Ảnh vẽ từ SVG không tải được phông bên ngoài nên phải nhúng thẳng vào CSS. Lỗi thì dùng Arial, ảnh vẫn ra. */
  async function fonts() {
    if (fontCss !== null) return fontCss;
    try {
      const parts = await Promise.all([400, 700, 800].flatMap((w) => FONT_FILES.map(async ([set, range]) => {
        const res = await fetch(`${FONT}${set}-${w}-normal.woff2`);
        if (!res.ok) throw new Error(`phông ${set} ${w}: ${res.status}`);
        return `@font-face{font-family:"Inter Brief";font-weight:${w};src:url(data:font/woff2;base64,${await base64(res)}) format("woff2");unicode-range:${range}}`;
      })));
      fontCss = parts.join("");
    } catch (err) {
      console.warn("Ảnh bản tin: dùng phông Arial,", err);
      return "";
    }
    return fontCss;
  }

  /* Logo cũng phải nhúng thẳng (data URL) như phông. Lỗi thì ảnh không có logo, vẫn ra. */
  async function logo() {
    if (logoUrl !== null) return logoUrl;
    try {
      const res = await fetch(LOGO);
      if (!res.ok) throw new Error(`logo: ${res.status}`);
      logoUrl = `data:image/png;base64,${await base64(res)}`;
    } catch (err) {
      console.warn("Ảnh bản tin: không có logo,", err);
      return "";
    }
    return logoUrl;
  }

  const NEWS_PAGES = 8; // tối đa 800 tin (cả kho tin sau khi bỏ trùng thường 500–700)
  /* Tin các báo, mới nhất trước, đọc từng trang 100 tin tới khi cũ hơn `from` (unix giây). Server giữ sẵn tin trong bộ nhớ nên
   * các trang sau không gọi báo lần nữa. Lỗi thì ảnh không có phần tin, không chặn cả ảnh. */
  async function newsSince(from) {
    const out = [];
    for (let offset = 0; offset < NEWS_PAGES * 100; offset += 100) {
      const d = await api("news", { limit: 100, offset });
      out.push(...d.items);
      if (d.next === null || !d.items.length || d.items[d.items.length - 1].published < from) break;
    }
    return out;
  }

  /* Mã tác động (board) và ô VN-Index (market) cùng một nhịp: cùng giờ của nguồn và cùng mức đổi của chỉ số. */
  function synced(market, board) {
    const row = market && (market.rows || []).find((r) => r.code === "VNINDEX"), m = board && board.impact;
    return !row || !m || typeof m.actual !== "number" || (board.time === market.time && Math.abs(m.actual - row.change) < 0.005);
  }

  /* Số của ảnh. Hỏi lại server mọi khối (server giữ sẵn trong bộ nhớ nên nhanh): số trên trang có thể đã cũ một nhịp làm mới,
   * mà các khối phải cùng một thời điểm để chỉ số, độ rộng, mã tác động, khối ngoại khớp nhau. Lỗi thì dùng số trang đang hiện. */
  async function collect() {
    const B = window.HomeBlocks || {}, M = window.HomeMood || {};
    const block = (name) => api("home/" + name).catch(() => (B[name] && B[name].data) || null);
    let [story, market, board, depth, liquidity] = await Promise.all(["story", "market", "board", "depth", "liquidity"].map(block));
    if (!story) throw new Error("chưa có số liệu phiên, thử lại sau vài giây");
    for (let i = 0; i < SYNC_TRIES && !synced(market, board); i++) {
      await sleep(SYNC_WAIT);
      [market, board] = await Promise.all([block("market"), block("board")]);
    }
    const [mood, today, events, news] = await Promise.all([
      api("home/mood").catch(() => M.mood || null), api("home/chart/VNINDEX", { days: 1 }).catch(() => null), api("home/events").catch(() => null),
      newsSince(ReportCore.newsWindow(story.session).from).catch((err) => { console.warn("Ảnh bản tin: không lấy được tin,", err); return []; }),
    ]);
    return { story, market, board, depth, liquidity, mood, today: today && today.candles, events: (events && events.items) || [], news };
  }

  /* HTML -> PNG: dựng trong iframe ẩn để đo chiều cao (không dính CSS của trang), rồi đưa vào SVG foreignObject, vẽ lên canvas. */
  /* Chiều cao (px CSS) của #bt khi dựng trong iframe ẩn: dùng để bản Ngắn chỉnh đồ thị cho ảnh vừa khung 4:5. */
  async function measure(html, width) {
    const frame = document.createElement("iframe");
    frame.setAttribute("aria-hidden", "true");
    frame.style.cssText = `position:fixed;left:-20000px;top:0;width:${width}px;height:200px;border:0;visibility:hidden`;
    document.body.append(frame);
    try {
      await new Promise((ok) => { frame.onload = ok; frame.srcdoc = html; });
      const doc = frame.contentDocument;
      if (doc.fonts) await Promise.all([400, 700, 800].map((w) => doc.fonts.load(`${w} 16px "Inter Brief"`, "aạđ")).concat(doc.fonts.ready)).catch(() => {});
      return doc.getElementById("bt").getBoundingClientRect().height;
    } finally {
      frame.remove();
    }
  }

  async function renderPng(html, width) {
    const frame = document.createElement("iframe");
    frame.setAttribute("aria-hidden", "true");
    frame.style.cssText = `position:fixed;left:-20000px;top:0;width:${width}px;height:200px;border:0;visibility:hidden`;
    document.body.append(frame);
    try {
      await new Promise((ok) => { frame.onload = ok; frame.srcdoc = html; });
      const doc = frame.contentDocument;
      if (doc.fonts) await Promise.all([400, 700, 800].map((w) => doc.fonts.load(`${w} 16px "Inter Brief"`, "aạđ")).concat(doc.fonts.ready)).catch(() => {});
      const root = doc.getElementById("bt");
      const height = Math.ceil(root.getBoundingClientRect().height);
      const xml = new XMLSerializer().serializeToString(root);
      const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}"><foreignObject x="0" y="0" width="100%" height="100%">${xml}</foreignObject></svg>`;
      const img = new Image();
      img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
      await img.decode();
      await new Promise((ok) => setTimeout(ok, 120)); // phông nhúng trong SVG nạp xong sau decode một nhịp
      const canvas = document.createElement("canvas");
      canvas.width = width * SCALE; canvas.height = height * SCALE;
      const ctx = canvas.getContext("2d");
      ctx.scale(SCALE, SCALE);
      ctx.fillStyle = PAPER; ctx.fillRect(0, 0, width, height);
      ctx.drawImage(img, 0, 0, width, height);
      const blob = await new Promise((ok) => canvas.toBlob(ok, "image/png"));
      if (!blob) throw new Error("trình duyệt không xuất được ảnh");
      return blob;
    } finally {
      frame.remove();
    }
  }

  function save(blob, name) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  }

  const opts = async () => ({ made: new Date(), fontCss: await fonts(), logo: await logo() });
  const html = async (brief) => ReportCore.buildHtml(brief, await opts());
  /* Các trang của một loại ảnh: "short" một ảnh 4:5, "long" hai ảnh (bản đủ chia đôi), "full" bản đủ một ảnh. */
  async function pagesOf(b, kind) {
    const o = await opts();
    if (kind === "short") {
      // Lượt đo: nội dung thật cao bao nhiêu với đồ thị chuẩn; phần thiếu / thừa so với 1350 dồn vào chiều cao đồ thị.
      const natural = await measure(ReportCore.buildShort(b, { ...o, free: true }), ReportCore.WIDTH);
      // Làm tròn xuống và chừa 1 px: chiều cao lẻ (1350,4) sẽ thành ảnh 1351; phần còn thiếu khung min-height 1350 tự bù.
      const dayH = ReportCore.SHORT_DAY_H + Math.floor(ReportCore.SHORT_H - natural) - 1;
      return [{ html: ReportCore.buildShort(b, { ...o, dayH }), name: ReportCore.fileName(b, "ngan") }];
    }
    if (kind === "full") return [{ html: ReportCore.buildHtml(b, o), name: ReportCore.fileName(b) }];
    const xs = ReportCore.buildPages(b, o);
    return xs.map((h, i) => ({ html: h, name: xs.length > 1 ? ReportCore.fileName(b, i + 1) : ReportCore.fileName(b) }));
  }
  /* Xuất ảnh loại `kind` từ brief (thiếu thì lấy số mới): trả tên các file đã tải. */
  async function exportPng(brief, kind = "long") {
    const b = brief || ReportCore.analyze(await collect());
    const files = await pagesOf(b, kind), names = [];
    for (const [i, x] of files.entries()) {
      if (i) await sleep(GAP);
      save(await renderPng(x.html, ReportCore.WIDTH), x.name);
      names.push(x.name);
    }
    return names;
  }
  window.StockBrief = { collect, analyze: ReportCore.analyze, buildHtml: html, renderPng: async (b) => renderPng(await html(b), ReportCore.WIDTH),
    renderPages: async (b, kind = "long") => Promise.all((await pagesOf(b, kind)).map((x) => renderPng(x.html, ReportCore.WIDTH))), exportPng };

  // ----- Ô chọn Ngắn / Dài -----
  const items = () => [...menu.querySelectorAll('[role="menuitem"]')];
  function setOpen(open, focus = false) {
    menu.hidden = !open;
    btn.setAttribute("aria-expanded", String(open));
    if (open && focus) items()[0].focus();
  }
  btn.addEventListener("click", () => setOpen(menu.hidden, false));
  btn.addEventListener("keydown", (ev) => { if (ev.key === "ArrowDown") { ev.preventDefault(); setOpen(true, true); } });
  menu.addEventListener("keydown", (ev) => {
    const xs = items(), i = xs.indexOf(document.activeElement);
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") { ev.preventDefault(); xs[(i + (ev.key === "ArrowDown" ? 1 : xs.length - 1)) % xs.length].focus(); }
  });
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && !menu.hidden) { setOpen(false); btn.focus(); } });
  document.addEventListener("click", (ev) => { if (!menu.hidden && !box.contains(ev.target)) setOpen(false); });

  menu.addEventListener("click", async (ev) => {
    const item = ev.target.closest('[role="menuitem"]');
    if (!item) return;
    const kind = item.dataset.kind;
    setOpen(false);
    btn.disabled = true;
    btn.setAttribute("aria-busy", "true");
    btn.innerHTML = `<i class="hm-spin" aria-hidden="true"></i><span class="tx"> Đang tạo ${KINDS[kind]}…</span>`;
    try {
      await exportPng(null, kind);
    } catch (err) {
      alert("Không tạo được ảnh bản tin: " + (err && err.message ? err.message : err));
    } finally {
      btn.disabled = false;
      btn.removeAttribute("aria-busy");
      btn.innerHTML = LABEL;
    }
  });
})();
