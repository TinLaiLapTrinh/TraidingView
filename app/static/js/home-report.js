/* Trang chủ: nút "Xuất ảnh bản tin" -> ảnh PNG 1 trang "BẢN TIN VNINDEX TRONG NGÀY dd/mm/yyyy" (bản tin loại C của skill baifanpage).
 *
 * Người dùng chốt 28/12/2026: chỉ thị trường cơ sở (bỏ vị thế phái sinh, giữ Basis VN30F1M − VN30 làm mục phụ), số liệu tập trung
 * trong phiên, chia bảng có kẻ phân cách, tiêu đề rõ; bản sau đó: gọn, sang hơn (xanh than, vàng đồng, nền ngà), thêm biểu đồ cột,
 * đường, tròn; số phải khớp nhau tuyệt đối giữa các mục.
 *
 * Ba bước tách rời, để người hoặc skill sửa lời văn mà không đụng tới số và khung hình:
 *   1. collect()  lấy số: các khối trang chủ (story, market, board, depth; hỏi lại khi board và market lệch nhịp) + nến 5 phút VN-Index
 *                 (hôm nay, 5 phiên), tâm lý (/api/home/mood), lịch sự kiện, tin các báo (/api/news). Chỉ gọi API của web này.
 *   2. analyze()  số -> brief (hàm thuần): mọi chữ, số của ảnh; nhận định theo quy tắc cố định. Tin chỉ được chọn và liệt kê
 *                 (tiêu đề, giờ đăng), không dùng để suy ra nguyên nhân.
 *   3. buildHtml() brief -> trang HTML -> PNG ngay trong trình duyệt (SVG foreignObject -> canvas).
 * Dùng từ ngoài: window.StockBrief = {collect, analyze, buildHtml, renderPng, exportPng}. exportPng(brief) xuất brief đã sửa.
 *
 * Số khớp nhau giữa các mục: một giá VN-Index (ô số, điểm cuối đồ thị, mốc "Hiện tại"); điểm theo mã làm tròn 2 số lẻ và số thứ hai
 * suy từ số đã làm tròn (nhóm Vin + không kể Vin = mức đổi của chỉ số; kéo tăng + kéo giảm = mức đổi); cột khối ngoại của phiên đang
 * xem là số của ô Khối ngoại HOSE; nhịp khối lượng ở ô số và ở đồ thị lũy kế tính từ cùng một bộ nến.
 *
 * Chữ trong brief có ba dấu: **đậm**, [-xấu-] đỏ, [+tốt+] xanh. Mọi chữ đều được escape trước khi thành HTML. */

const ReportCore = (() => {
  const Core = typeof MoodCore !== "undefined" ? MoodCore : require("./home-mood.js");
  const split = typeof squarify !== "undefined" ? squarify : require("./home.js").squarify; // chia ô bản đồ, dùng chung với trang chủ
  const WIDTH = 1080;
  // Bảng màu: xanh than NAVY (dải số, kết luận), vàng đồng GOLD (số mục, nét nhấn), nền ngà PAPER, đường kẻ ấm LINE. Chữ vàng trên
  // nền trắng dùng GOLD_T (tương phản 5,0:1), trên nền xanh than dùng GOLD_L (8,5:1); MUTE trên nền trắng 5,1:1.
  const NAVY = "#0f1f45", INK = "#111a2e", TEXT = "#3a4252", MUTE = "#646b78", LINE = "#e6e0d5", HAIR = "#efeae1", SOFT = "#f7f4ee", PAPER = "#f3efe7";
  const GOLD = "#b8923f", GOLD_T = "#8a6a24", GOLD_L = "#d9b86c";
  const BAD = "#b42318", OK = "#027a48", FLAT = "#e0b13c", CEIL = "#8e44ad", FLOOR = "#1595a8";
  // Màu ngành của biểu đồ tròn: thứ tự cố định, đã qua kiểm tra mù màu (skill dataviz, validate_palette nền trắng: hai phần kề nhau
  // lệch ΔE ≥ 9,9 kể cả người mù màu đỏ-lục); không dùng xanh lá, đỏ vì đó là màu tăng, giảm. Phần "các ngành khác" màu xám.
  const SERIES = ["#2c4a9e", "#d4952b", "#7a5bc7", "#3d9ad1", "#c76b98"], REST = "#cfd3da";
  const MOOD = { fear: "#ef5350", neutral: "#f0a030", greed: "#26a69a" }; // như MoodCore.COLORS của trang chủ: đỏ tiêu cực, xanh tích cực
  const IMPACT_ROWS = 6;  // mã mỗi bên trên biểu đồ tác động
  const SECTOR_ROWS = 4;  // ngành tăng mạnh nhất và giảm mạnh nhất, mỗi bên
  const SECTOR_SHARE = 1; // %: ngành chiếm dưới 1% giá trị khớp thì % giá không nói lên gì
  const SHARE_ROWS = 5;   // ngành trên biểu đồ tròn tỷ trọng khớp; còn lại gộp "các ngành khác"
  const FOREIGN_ROWS = 6; // mã khối ngoại mua / bán ròng nhiều nhất
  const NET_BARS = 10;    // phiên trên biểu đồ cột khối ngoại, tự doanh ròng (như trang chủ)
  const VIN_LEAD = 0.5;   // nhóm Vin góp từ nửa mức đổi của VN-Index trở lên (cùng chiều) thì ghi chỉ số đổi "nhờ / do nhóm Vin"
  const MIN_BARS = 6;     // nến 5 phút tối thiểu để vẽ đồ thị trong phiên (30 phút)
  // Khung hình (px): nội dung rộng 1080 − 2×36 lề = 1008. Hàng đầu chia 1,6 : 1 nên đồ thị trong phiên rộng 580; mục nửa khổ còn 466
  // sau viền và đệm; mục cả khổ chia hai ô 470. Bản đồ rộng hết khung.
  const DAY_W = 580, DAY_H = 226, HALF = 466, PANEL = 470, MAP_W = 976, MAP_H = 280;
  const DAY = 86400;
  const OPEN = 9 * 3600, CLOSE = 15 * 3600; // giây trong ngày, giờ VN: nến của phiên
  const LUNCH = 90, SESSION_MIN = 270;      // phút: nghỉ trưa 11h30–13h; phiên khớp lệnh 9h–15h trừ nghỉ trưa
  const EXCH = { HOSE: "HOSE", UPCOM: "UPCoM", HNX: "HNX" };
  // Tin: từ 15h phiên trước tới 9h phiên kế tiếp (gồm tin cuối tuần trước phiên thứ Hai); tối đa 4 tin, mỗi báo 2 tin.
  const NEWS_MAX = 4, NEWS_PER_SOURCE = 2, NEWS_MIN_SCORE = 4, NEWS_TITLE = 140;
  // Điểm của một tin theo tiêu đề (chữ thường). Chủ đề thị trường +3, chung chung +1 (mỗi loại tính tối đa 2 từ khác nhau); bài
  // nhận định, dự báo, chuyên mục ngày / tuần (tiêu đề kiểu "Chứng khoán phái sinh tuần 28-31/12:") −3: bản tin cần sự kiện, ảnh đã có nhận định riêng.
  // "VN-Index" chỉ +1 và bài mở đầu bằng "VN-Index tăng/mất..." −2: đó là bài tóm tắt phiên của báo, trùng với chính ảnh. Mỗi
  // chủ đề (+3) đã có tin được chọn thì tin sau cùng chủ đề bị trừ NEWS_REPEAT. Đối chiếu 592 tin 24–27/12/2026: trước khi có các
  // luật này 5 tin đều về khối ngoại và VN-Index; sau đó còn khối ngoại (FTSE, mã VN30 bị bán), NHNN bơm ròng, Prime Board.
  const NEWS_REPEAT = 3;
  const NEWS_RULES = [
    [3, /khối ngoại|phái sinh|margin|ký quỹ|giải chấp|nâng hạng|ftse|msci|\betf\b|bơm ròng|hút ròng|thanh khoản hệ thống|\bomo\b|tỷ giá|\bfed\b|lãi suất điều hành|chuyển sàn|prime board/g],
    [1, /vn-?index|chứng khoán|cổ phiếu|lãi suất|ngân hàng nhà nước|\bnhnn\b|tín dụng|trái phiếu|\bfdi\b|xuất khẩu|\bgdp\b|\bcpi\b|lạm phát|thuế|cổ tức|giá vàng|giá dầu/g],
    [-3, /góc nhìn|chuyên gia|nhận định|dự báo|weekly|phân tích kỹ thuật|chiến lược đầu tư|nên mua|kỳ vọng gì|bắt đáy|xu thế dòng tiền|chờ tín hiệu|(tuần|ngày) \d{1,2}(\s*-\s*\d{1,2})?\/\d{1,2}(\/\d{2,4})?\s*:/g],
    [-2, /^vn-?index (tăng|giảm|mất|hồi|lấy lại|vượt|thủng|rơi|lùi|giữ)/g],
    // Bài thị trường hàng hóa, kể cả khi báo xếp vào mục Chứng khoán (8h29 28/12/2026: "Giá vàng tiếp tục bị chi phối bởi triển vọng
    // lãi suất Fed..." được 1 + 3 + 2 = 6 điểm nhờ mục Chứng khoán, chữ Fed, lãi suất, giá vàng).
    [-3, /^giá (vàng|dầu|bạc)\b/g],
  ];
  const NEWS_SKIP = /hôm nay|ngày \d{1,2}\/\d{1,2} tại|lãi suất (tiết kiệm|ngân hàng) \d|say hi|đặc quyền|trao tặng|xổ số|vietlott/; // tin lặp mỗi ngày, quảng bá
  const NEWS_TOPIC = { "Chứng khoán": 1, "Cổ phiếu": 1, "Vĩ mô": 0, "Tài chính - Ngân hàng": 0, "Tài chính": 0 }; // chuyên mục khác −1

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
  const fileName = (x) => `Ban_tin_VNINDEX_${(x.session || "").split("-").reverse().join("")}.png`;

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

  /* Đáy, đỉnh các phiên gần đây từ nến 5 phút (nến ngày của DNSE có phiên thiếu đáy ATC). */
  function sessionsOf(candles) {
    const by = new Map();
    for (const c of candles || []) {
      if (!(c.volume > 0) || (c.time + 7 * 3600) % DAY < 33300) continue;
      const d = isoOf(c.time + 7 * 3600), first = !by.has(d), o = by.get(d) || { date: d, high: -Infinity, low: Infinity };
      // Nến đầu phiên của nguồn mở bằng giá đóng cửa hôm trước: phiên mở cửa có khoảng trống thì đỉnh / đáy đó không có thật.
      o.high = Math.max(o.high, first && c.high === c.open ? c.close : c.high); o.low = Math.min(o.low, first && c.low === c.open ? c.close : c.low); o.close = c.close;
      by.set(d, o);
    }
    return [...by.values()].sort((a, b) => (a.date < b.date ? -1 : 1));
  }

  /* Phút giao dịch tính từ 9h tới cuối nến 5 phút, bỏ 90 phút nghỉ trưa: nến 11h25 và nến 12h55 (nếu có) cùng kết thúc ở phút 150,
   * nến ATC 14h45 ở phút 260; nến sau 15h dồn về phút 270. */
  const minuteOf = (t) => {
    const s = ((t + 7 * 3600) % DAY) + 300, m = (s - OPEN) / 60 - (s > 13 * 3600 ? LUNCH : 0);
    return Math.max(0, Math.min(SESSION_MIN, m));
  };

  /* Khối lượng khớp cộng dồn trong phiên (nến 5 phút VN-Index) so với phiên liền trước, đúng cách tính `pace` của server
   * (home.py `volume_pace`): cộng các nến đã đóng của phiên này (đầu nến + 5 phút ≤ now, unix giây; không có now thì coi mọi nến đã
   * đóng), so với nến phiên trước có giờ không quá giờ nến cuối đó. Đã qua đợt ATC (nến 14h45) thì là so cả phiên. Nến 9h–9h10
   * (ATO tạm tính) và 14h35–14h40 (ATC tạm tính) của nguồn có khối lượng 0. pct chưa làm tròn: ảnh in số nguyên như trang chủ. */
  function paceFacts(candles, session, now) {
    const by = new Map();
    for (const c of candles || []) {
      if (!c || !isN(c.time)) continue;
      const d = isoOf(c.time + 7 * 3600);
      if (!by.has(d)) by.set(d, []);
      by.get(d).push(c);
    }
    const today = (by.get(session) || []).filter((c) => !isN(now) || c.time + 300 <= now), prev = [...by.keys()].filter((d) => d < session).sort().pop();
    if (!today.length || !prev) return null;
    const sec = (t) => (t + 7 * 3600) % DAY;
    const line = (xs) => { let s = 0; return xs.slice().sort((a, b) => a.time - b.time).map((c) => ({ m: minuteOf(c.time), v: (s += c.volume || 0) })); };
    const t = line(today), p = line(by.get(prev)), end = Math.max(...today.map((c) => c.time));
    const sum = t[t.length - 1].v, total = p[p.length - 1].v;
    const same = by.get(prev).filter((c) => sec(c.time) <= sec(end)).reduce((a, c) => a + (c.volume || 0), 0);
    if (!(sum > 0) || !(same > 0)) return null;
    return { date: session, prev, today: t, before: p, now: sum, same, total, pct: (sum / same - 1) * 100,
      upTo: clock(end + 300), full: sec(end) >= 14 * 3600 + 45 * 60 };
  }

  /* Mốc cho phiên tới, đều có xuất xứ: a hỗ trợ gần, a2 vùng kế tiếp nếu thủng, c kháng cự gần, c2 vùng kế tiếp nếu vượt.
   * Đáy cũ đã bị thủng trong phiên thì không còn là hỗ trợ (đỉnh cũ cũng vậy). */
  function levels(price, row, sessions, look) {
    if (!isN(price) || !row || !isN(row.low) || !isN(row.high)) return null;
    const past = sessions.filter((s) => s.date < row.date);
    const sup = [{ v: row.low, from: `đáy phiên ${dm(row.date)}` }, ...past.map((s) => ({ v: s.low, from: `đáy phiên ${dm(s.date)}` }))].filter((x) => x.v <= row.low);
    const res = [{ v: row.high, from: `đỉnh phiên ${dm(row.date)}` }, ...past.map((s) => ({ v: s.high, from: `đỉnh phiên ${dm(s.date)}` }))].filter((x) => x.v >= row.high);
    if (look) {
      if (look.a <= row.low) sup.push({ v: look.a, from: look.a_from });
      if (isN(look.ma20) && look.ma20 >= row.high) res.push({ v: look.ma20, from: "trung bình 20 phiên (MA20)" });
      if (isN(look.ma20) && look.ma20 <= row.low) sup.push({ v: look.ma20, from: "trung bình 20 phiên (MA20)" });
      if (look.c >= row.high) res.push({ v: look.c, from: look.c_from });
    }
    sup.sort((a, b) => b.v - a.v); res.sort((a, b) => a.v - b.v);
    const step = price > 1000 ? 25 : 10;
    const down = (v) => ({ v: Math.floor((v * 0.997) / step) * step, from: "mốc tròn", round: true });
    const up = (v) => ({ v: Math.ceil((v * 1.003) / step) * step, from: "mốc tròn", round: true });
    const a = sup.find((x) => x.v <= price * 0.997) || down(Math.min(row.low, price));
    const c = res.find((x) => x.v >= price * 1.003) || up(Math.max(row.high, price));
    return { a, c, a2: sup.find((x) => x.v < a.v * 0.995) || down(a.v), c2: res.find((x) => x.v > c.v * 1.005) || up(c.v) };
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

  /* Đáo hạn hợp đồng tương lai VN30: thứ Năm lần thứ ba của tháng, kỳ gần nhất sau ngày iso. */
  function expiry(iso) {
    let [y, m] = iso.split("-").map(Number);
    for (;;) {
      const first = new Date(Date.UTC(y, m - 1, 1)).getUTCDay(), d = 1 + ((4 - first + 7) % 7) + 14;
      const out = new Date(Date.UTC(y, m - 1, d)).toISOString().slice(0, 10);
      if (out > iso) return out;
      if (++m > 12) { m = 1; y++; }
    }
  }

  /* Basis = VN30F1M − VN30 (khối depth: nến 5 phút chung mới nhất của hai mã). Mục phụ duy nhất về phái sinh trong ảnh. VN30 ở đây là
   * giá của nến đó, có thể lệch vài phần trăm điểm với bảng chỉ số (giá mới nhất): ảnh ghi giờ của nến ngay ở đầu mục. */
  function basisFacts(b, session) {
    if (!b || !isN(b.basis) || !isN(b.index) || !isN(b.future) || !b.index) return null;
    const t = isN(b.time) ? b.time / 1000 : null, date = t ? isoOf(t + 7 * 3600) : session;
    const exp = expiry(isoOf(Date.parse(session) / 1000 - DAY)); // đúng ngày đáo hạn thì F1M vẫn là hợp đồng đáo hạn hôm đó
    return { index: b.index, future: b.future, basis: b.basis, pct: (b.basis / b.index) * 100, at: t ? clock(t) : "", date, same: date === session,
      expiry: exp, days: Math.round((Date.parse(exp) - Date.parse(session)) / (DAY * 1000)) };
  }

  /* Tâm lý ngắn hạn: PSY và Ulcer của VN-Index, VN30, mỗi phần một thanh (trang chủ dùng đồng hồ kim chỉ điểm trung bình hai phần). */
  function moodFacts(mood) {
    const f = mood && mood.frames && mood.frames.short;
    if (!f || !Array.isArray(f.gauges)) return null;
    const part = (g, key) => {
      const p = (g.parts || []).find((x) => x.key === key);
      return p && isN(p.value) ? { value: p.value, prev: isN(p.prev) ? p.prev : null, span: Core.spanOf(p.note) } : null;
    };
    const rows = ["VNINDEX", "VN30"].map((label) => f.gauges.find((g) => g.label === label)).filter(Boolean)
      .map((g) => ({ label: g.label === "VNINDEX" ? "VN-Index" : g.label, psy: part(g, "psy"), ulcer: part(g, "ulcer") })).filter((r) => r.psy || r.ulcer);
    return rows.length ? { zones: f.zones, names: mood.zone_names || {}, session: mood.session || "", rows } : null;
  }

  /* Khối ngoại và tự doanh ròng HOSE theo phiên, cùng NET_BARS phiên (ngày có ở một trong hai chuỗi, tới phiên đang xem) để hai biểu
   * đồ cột thẳng ngày nhau; phiên thiếu số là null (tự doanh của phiên đang chạy chưa công bố). Phiên đang xem của khối ngoại lấy
   * `today`, số của ô Khối ngoại HOSE: khối depth được giữ 60 giây, lâu hơn khối market. */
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
    const row = rows.find((r) => r.code === "VNINDEX");
    if (!row) return null;
    const kpi = (story.kpis || []).find((k) => /^Khớp lệnh/.test(k.label));
    const pick = (s, re) => { const m = re.exec(s || ""); return m ? Number(m[1].replace(/\./g, "").replace("−", "-").replace(",", ".")) : null; };
    // Số server chỉ trả trong câu chữ của story: khớp phiên trước ("so với 10.426 tỷ"), bình quân 20 phiên ("dưới 8.730 tỷ"),
    // khối lượng so với cùng giờ phiên trước khi đang giao dịch ("KL khớp −12% so với cùng giờ").
    const prevMatch = story.live ? null : pick(kpi && kpi.note, /so với ([\d.,]+) tỷ/);
    const sig = story.outlook && (story.outlook.signals || []).map((x) => pick(x.if, /dưới ([\d.,]+) tỷ/)).find(isN);
    // Một thời điểm cho cả ảnh: giờ của ô VN-Index (bảng theo sàn). Nến 5 phút của nguồn có lúc mới hơn bảng này (28/12/2026: bảng
    // 13:39, thấp nhất 1.570,18, mà đã có nến 13h40 giá 1.569,54) nên chỉ lấy nến đã đóng tới giờ đó; giá mới nhất nối vào cuối đồ thị.
    const cut = /^\d{1,2}:\d{2}$/.test(row.time || "") ? Date.parse(`${row.date}T${row.time.padStart(5, "0")}:00+07:00`) / 1000 : null;
    const upTo = (xs) => (cut ? (xs || []).filter((c) => c.time + 300 <= cut) : xs);
    // Nhịp khối lượng: tính từ chính bộ nến vẽ đồ thị lũy kế, để ô số và đồ thị cùng một con số.
    const liq = paceFacts(data.days5, row.date, isN(data.at) && cut ? Math.min(data.at, cut) : cut ?? data.at);
    const pace = story.live ? (liq ? liq.pct : pick(kpi && kpi.note, /KL khớp ([−+-]?[\d.,]+)%/) ?? (isN(data.pace) ? data.pace : null)) : null;
    const match = row.match / 1e9;
    const at = (xs) => { const x = (xs || [])[(xs || []).length - 1]; return x && x.date === row.date ? x.net : null; };
    let bars = upTo(sessionBars(data.today, row.date));
    if (bars.length < MIN_BARS) bars = upTo(sessionBars(data.days5, row.date));
    const imp = board && board.impact && ((board.impact.up || []).length || (board.impact.down || []).length) ? board.impact : null;
    // Khối ngoại HOSE: cùng một số với bảng theo sàn của trang (khối market); khối depth là cùng nguồn, dùng khi thiếu.
    const foreign = isN(row.foreign) ? row.foreign : at(depth && depth.foreign);
    const props = ((depth && depth.prop) || []).filter((x) => x && x.date <= row.date && isN(x.net));
    return {
      story, row, rows, live: !!story.live, price: row.close, pts: row.change, pct: row.pct, match, avgMatch: isN(sig) ? sig : null,
      ratio: prevMatch ? (match / prevMatch - 1) * 100 : null, vsAvg: !story.live && isN(sig) ? (match / sig - 1) * 100 : null, pace, liq,
      foreign, prop: at(depth && depth.prop), propLast: props.length ? props[props.length - 1] : null,
      flows: alignFlows(depth && depth.foreign, depth && depth.prop, row.date, foreign),
      bars, day: intraday(bars, row.close), lv: levels(row.close, row, sessionsOf(data.days5), story.outlook), imp,
      impAt: imp && board.time && row.time && board.time !== row.time ? board.time : "",
      sectors: (board && board.sectors) || [], lists: (board && board.lists) || [], map: (board && board.map) || [],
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
    const { row, imp: m } = f, up = f.pts > 0;
    const hot = Math.abs(f.pct) < 0.05 ? `đi ngang ở ${vn(row.close, 2)} điểm` : `${up ? "tăng" : "giảm"} ${vn(Math.abs(f.pts), 2)} điểm (${sv(f.pct, 2)}%)`;
    let why = "";
    if (vinLead(f)) { const v = vinSplit(f); why = ` ${up ? "nhờ" : "do"} nhóm Vin (${sv(v.vin, 2)} điểm), không kể Vin ${sv(v.rest, 2)} điểm`; }
    else if (vinHold(f)) { const v = vinSplit(f); why = `; nhóm Vin ${sv(v.vin, 2)} điểm, không kể Vin ${sv(v.rest, 2)} điểm`; }
    else if (m && Math.abs(f.pct) >= 0.05) {
      const { two, sum, rest } = leaders(f);
      if (two.length && Math.abs(sum) >= 0.3 * Math.abs(f.pts)) why = `, ${two.map((x) => x.symbol).join(" và ")} ${up ? "góp" : "lấy đi"} ${vn(Math.abs(sum), 2)} điểm${rest ? `, các mã còn lại ${sv(rest, 2)} điểm` : ""}`;
    }
    const wide = row.up >= row.down ? `${row.up} mã tăng, ${row.down} mã giảm` : `${row.down} mã giảm, ${row.up} mã tăng`;
    return { hot, text: `VN-Index {hot}${why}. HOSE có ${wide}.` };
  }

  function kpis(f) {
    const { row } = f, num = (v, s) => (isN(v) ? `${v} ${s}` : "");
    const cmp = f.live ? (isN(f.pace) ? `KL ${sv(f.pace)}% so với cùng giờ phiên trước` : "tạm tính")
      : [isN(f.ratio) ? `${sv(f.ratio)}% so với phiên trước` : "", isN(f.vsAvg) ? `${sv(f.vsAvg)}% so với TB20` : ""].filter(Boolean).join(" · ");
    return [
      { label: "VN-Index", value: vn(row.close, 2), note: `${sv(row.change, 2)} điểm · ${sv(row.pct, 2)}%`, tone: toneOf(row.change) },
      { label: "Giá trị khớp HOSE", value: `${vn(f.match)} tỷ`, note: cmp, tone: "" },
      { label: "Tăng / giảm", value: `${row.up} / ${row.down}`, note: [num(row.ceil, "trần"), num(row.floor, "sàn"), num(row.flat, "đứng giá")].filter(Boolean).join(" · "), tone: toneOf(row.up - row.down) },
      { label: "Khối ngoại HOSE", value: ty(f.foreign), note: isN(f.foreign) ? `${f.foreign >= 0 ? "mua" : "bán"} ròng trong phiên` : "chưa có số", tone: toneOf(f.foreign) },
    ];
  }

  /* Mục Diễn biến: nến 5 phút, bảng các chỉ số, độ rộng, cao / thấp / biên độ. */
  function dayFacts(f) {
    const { row, day } = f, ref = row.close - row.change;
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
    const indices = f.rows.map((r) => ({ name: r.name || r.code, close: r.close, change: r.change, pct: r.pct, match: isN(r.match) ? r.match : null, old: r.date && r.date !== row.date ? r.date : "" }));
    const stats = [
      { label: "Cao nhất", value: vn(row.high, 2), note: at(row.high, "high") },
      { label: "Thấp nhất", value: vn(row.low, 2), note: at(row.low, "low") },
      { label: "Biên độ", value: `${vn(row.high - row.low, 2)} điểm`, note: ref > 0 && isN(row.high - row.low) ? `${vn(((row.high - row.low) / ref) * 100, 2)}%` : "" },
    ];
    if (!f.live && day && isN(day.late)) stats.push({ label: "Từ 14h tới đóng cửa", value: `${sv(day.late, 2)} điểm`, note: "", tone: toneOf(day.late) });
    else if (isN(row.deal)) stats.push({ label: "Thỏa thuận HOSE", value: `${vn(row.deal / 1e9)} tỷ`, note: "" });
    return { chart, indices, stats, breadth: { up: row.up || 0, flat: row.flat || 0, down: row.down || 0, ceil: row.ceil, floor: row.floor } };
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

  /* Ngành đủ lớn (chiếm từ SECTOR_SHARE % giá trị khớp): SECTOR_ROWS ngành tăng mạnh nhất và giảm mạnh nhất trong phiên. Chỉ số đổi
   * nhờ nhóm Vin thì bảng luôn có dòng Họ Vin, để bảng ngành và câu dẫn nói cùng một chuyện. */
  function sectorFacts(f) {
    const xs = f.sectors.filter((s) => isN(s.pct) && isN(s.share) && s.share >= SECTOR_SHARE).sort((a, b) => b.pct - a.pct);
    if (!xs.length) return null;
    const top = xs.slice(0, SECTOR_ROWS), low = xs.slice(Math.max(SECTOR_ROWS, xs.length - SECTOR_ROWS));
    const vin = vinLead(f) && xs.find((s) => /^Họ Vin/.test(s.group));
    if (vin && !top.includes(vin) && !low.includes(vin)) (vin.pct >= 0 ? top : low).push(vin);
    const order = (a, b) => b.pct - a.pct;
    // Tỷ trọng: ngành có trên biểu đồ tròn dùng đúng số in ở đó (f.shown), để một ngành không mang hai con số.
    const one = (s) => ({ group: s.group, pct: s.pct, share: f.shown && f.shown.has(s.group) ? f.shown.get(s.group) : s.share, foreign: isN(s.foreign) ? s.foreign : null });
    const shown = top.concat(low);
    return { top: top.sort(order).map(one), low: low.sort(order).map(one), hidden: xs.length - shown.length, max: Math.max(...shown.map((s) => Math.abs(s.pct)), 0.5) };
  }

  /* Tỷ trọng giá trị khớp theo ngành (server: so với giá trị khớp cổ phiếu toàn thị trường): SHARE_ROWS ngành lớn nhất, còn lại gộp.
   * shown: số in trên ảnh (1 số lẻ), đúng như bảng ngành của trang chủ; tâm biểu đồ là tổng các số in, "các ngành khác" là 100 trừ
   * tổng đó, để các số in cộng đúng 100,0 (28/12/2026 13h37: làm tròn riêng phần còn lại thì 27,1 + 16,1 + 10,1 + 7,7 + 4,0 = 65,0 mà
   * tâm ghi 65,1). Phần còn lại vì vậy lệch số thật tối đa 0,25 điểm %; các ngành có tên không bị chỉnh. */
  function shareFacts(f) {
    const xs = f.sectors.filter((s) => isN(s.share) && s.share > 0).sort((a, b) => b.share - a.share);
    if (!xs.length) return null;
    const r1 = (x) => Math.round(x * 10) / 10;
    const top = xs.slice(0, SHARE_ROWS).map((s, i) => ({ group: s.group, share: s.share, shown: r1(s.share), pct: isN(s.pct) ? s.pct : null, color: SERIES[i] }));
    const used = r1(top.reduce((a, s) => a + s.shown, 0)), rest = xs.length > top.length ? Math.max(0, 100 - top.reduce((a, s) => a + s.share, 0)) : 0;
    return { top, used, rest, restShown: rest > 0 ? Math.max(0, r1(100 - used)) : 0, others: xs.length - top.length };
  }

  function foreignFacts(f) {
    const list = (key) => (f.lists.find((l) => l.key === key) || {}).items || [];
    const one = (x) => ({ symbol: x.symbol, pct: x.pct, value: x.value, exch: exchOf(x.ticker) });
    const buys = list("fbuy").filter((x) => x.value > 0).slice(0, FOREIGN_ROWS).map(one), sells = list("fsell").filter((x) => x.value < 0).slice(0, FOREIGN_ROWS).map(one);
    if (!isN(f.foreign) && !buys.length && !sells.length) return null;
    // Tự doanh công bố sau phiên: trong phiên chỉ có số các phiên trước (propLast). Hai chuỗi theo phiên vẽ thành cột thẳng ngày nhau.
    return { net: isN(f.foreign) ? f.foreign : null, prop: !f.live && isN(f.prop) ? f.prop : null, propLast: f.propLast, buys, sells, flows: f.flows,
      live: f.live ? f.row.date : "", session: f.row.date };
  }

  /* Bản đồ: giữ đủ để vẽ (tên nhóm, mã, sàn, vốn hóa, % giá), không mang cả bảng giá vào brief. */
  const mapFacts = (groups) => {
    const xs = (groups || []).map((g) => ({ group: g.group, items: (g.items || []).filter((it) => it.cap > 0)
      .map((it) => ({ symbol: it.symbol, exch: exchOf(it.ticker), cap: it.cap, pct: isN(it.pct) ? it.pct : 0, tone: it.tone || "" })) })).filter((g) => g.items.length);
    return xs.length ? xs : null;
  };

  /* Mốc cần theo dõi: kháng cự, giá hiện tại, hỗ trợ, khoảng cách %, căn cứ; kèm lịch sự kiện và ngày đáo hạn trong 7 ngày. */
  function levelFacts(f) {
    const { lv, price, row } = f;
    if (!lv) return null;
    const from = (x) => (x.round ? "mốc tròn để ước lượng" : x.from);
    const rows = [
      { key: "res", name: "Kháng cự 2", v: lv.c2.v, from: from(lv.c2) }, { key: "res", name: "Kháng cự 1", v: lv.c.v, from: from(lv.c) },
      { key: "now", name: f.live ? "Hiện tại" : "Đóng cửa", v: price, from: f.live ? `tạm tính lúc ${row.time || f.story.time}` : `phiên ${dm(row.date)}` },
      { key: "sup", name: "Hỗ trợ 1", v: lv.a.v, from: from(lv.a) }, { key: "sup", name: "Hỗ trợ 2", v: lv.a2.v, from: from(lv.a2) },
    ].map((x) => ({ ...x, dist: x.key === "now" ? null : (x.v / price - 1) * 100 }));
    const soon = (iso) => iso > row.date && Date.parse(iso) - Date.parse(row.date) <= 7 * DAY * 1000;
    const events = f.events.filter((x) => soon(x.date)).slice(0, 2).map((x) => ({ date: x.date, text: x.text }));
    const third = expiry(row.date);
    if (soon(third)) events.push({ date: third, text: "đáo hạn hợp đồng tương lai VN30" });
    return { title: f.live ? "Mốc cần theo dõi" : `Mốc cần theo dõi phiên ${dm(f.next)}`, rows, events: events.map((x) => ({ ...x, day: upper(weekday(x.date)) })) };
  }

  /* Kết luận: ba ý, mỗi ý một nhóm số của phiên (ai kéo chỉ số và độ rộng; thanh khoản; khối ngoại và nơi tiền tập trung).
   * Tỷ trọng ngành chỉ nói "chiếm bao nhiêu % giá trị khớp", không suy ra tiền vào / rút ra (28/12/2026: chỉ số tăng nhờ nhóm Vin
   * mà bản cũ ghi "rút khỏi Họ Vin" vì tỷ trọng thấp hơn bình quân 20 phiên). */
  /* Độ rộng bằng lời, đúng mức chênh: gấp đôi trở lên là áp đảo, từ 1,3 lần là chiếm ưu thế, ít hơn là nhỉnh hơn. */
  function side(up, down) {
    if (up === down) return "hai bên ngang nhau";
    const r = Math.max(up, down) / Math.max(1, Math.min(up, down));
    return `${up > down ? "bên mua" : "bên bán"} ${r >= 2 ? "áp đảo" : r >= 1.3 ? "chiếm ưu thế" : "nhỉnh hơn"} trên diện rộng`;
  }

  function conclusion(f) {
    const { row, imp: m } = f, up = f.pts > 0, flat = Math.abs(f.pct) < 0.05, out = [];
    let p1;
    if (vinLead(f)) { const v = vinSplit(f); p1 = `**Nhóm Vin ${up ? "đỡ" : "kéo"} chỉ số:** ${sv(v.vin, 2)} điểm; không kể Vin, VN-Index ${sv(v.rest, 2)} điểm.`; }
    else if (vinHold(f)) { const v = vinSplit(f); p1 = `**Nhóm Vin ${v.vin > 0 ? "giữ" : "đè"} chỉ số:** ${sv(v.vin, 2)} điểm; không kể Vin, VN-Index ${sv(v.rest, 2)} điểm.`; }
    else if (m && !flat && (up ? m.up : m.down).length) {
      const { two, sum, rest } = leaders(f);
      p1 = `**${two.map((x) => x.symbol).join(", ")} ${up ? "kéo" : "đè"} nhiều nhất:** ${sv(sum, 2)} điểm${rest ? `; các mã còn lại ${sv(rest, 2)}` : ""}, VN-Index ${sv(r2(f.pts), 2)}.`;
    } else p1 = `**VN-Index ${flat ? "đi ngang" : sv(f.pts, 2) + " điểm"}.**`;
    const against = !flat && ((up && row.down > row.up) || (!up && row.up > row.down));
    p1 += against ? (up ? ` Số mã giảm (${row.down}) nhiều hơn mã tăng (${row.up}): đà tăng chưa lan rộng.` : ` Số mã tăng (${row.up}) nhiều hơn mã giảm (${row.down}): chỉ số giảm do vài mã lớn.`)
      : ` ${row.up} mã tăng, ${row.down} mã giảm: ${side(row.up, row.down)}.`;
    out.push(p1);
    if (f.live && isN(f.pace)) out.push(`**Thanh khoản:** khớp HOSE ${vn(f.match)} tỷ; khối lượng ${sv(f.pace)}% so với cùng giờ phiên trước${f.pace <= -8 ? ": tiền chưa vào thêm" : f.pace >= 10 ? ": tiền vào nhiều hơn" : ""}.`);
    else if (isN(f.ratio)) {
      const verdict = up && f.ratio >= 10 ? "giá lên có thanh khoản đi cùng" : up && f.ratio <= -8 ? "giá lên nhưng tiền vào ít hơn"
        : !up && f.ratio >= 15 ? "hàng được bán ra mạnh" : !up && f.ratio <= -15 ? "giá giảm vì thiếu người mua" : "thanh khoản đi ngang";
      out.push(`**Thanh khoản:** khớp HOSE ${vn(f.match)} tỷ, ${sv(f.ratio)}% so với phiên trước${isN(f.vsAvg) ? `, ${sv(f.vsAvg)}% so với TB20` : ""}: ${verdict}.`);
    } else out.push(`**Thanh khoản:** khớp HOSE ${vn(f.match)} tỷ.`);
    const fx = foreignFacts(f), parts = [];
    if (isN(f.foreign) && f.foreign) {
      const b = fx && fx.buys[0], s = fx && fx.sells[0], against2 = !flat && (f.foreign > 0) !== up;
      parts.push(`**Khối ngoại ${f.foreign > 0 ? "mua" : "bán"} ròng ${tyAbs(f.foreign)}**${against2 ? ` trong khi chỉ số ${up ? "tăng" : "giảm"}` : ""}${b ? `; mua nhiều nhất ${b.symbol}${exTag(b.exch)} (${ty(b.value)})` : ""}${s ? `, bán nhiều nhất ${s.symbol}${exTag(s.exch)} (${ty(s.value)})` : ""}.`);
    }
    const hot = f.sectors.filter((x) => isN(x.share) && isN(x.pct)).sort((a, b) => b.share - a.share)[0];
    if (hot) parts.push(`Tiền khớp tập trung ở **${hot.group}** (${vn(f.shown && f.shown.has(hot.group) ? f.shown.get(hot.group) : hot.share, 1)}% giá trị khớp toàn thị trường, giá ${sv(hot.pct, 2)}%).`);
    if (parts.length) out.push(parts.join(" "));
    return { title: "Kết luận", points: out };
  }

  /* data (từ collect) -> brief: mọi chữ, số của ảnh. Thiếu nguồn nào thì phần đó là null, không bịa. */
  function analyze(data) {
    const { story } = data;
    const base = { session: story.session, live: !!story.live, time: story.time, heading: `BẢN TIN VNINDEX TRONG NGÀY ${dmy(story.session)}` };
    const f = facts(data);
    const empty = { day: null, map: null, impact: null, sectors: null, flow: null, foreign: null, basis: null, mood: moodFacts(data.mood), news: null, next: null, end: null };
    if (!f) return { ...base, ...empty, title: { hot: "", text: story.headline }, kpis: (story.kpis || []).map((k) => ({ label: k.label, value: k.value, note: k.note, tone: k.tone })), source: sourceLine([]) };
    const hot = f.imp ? [...(f.imp.up || []), ...(f.imp.down || [])].slice(0, 10).map((x) => x.symbol) : [];
    const news = pickNews(data.news, { ...newsWindow(f.row.date), hot });
    const share = shareFacts(f);
    f.shown = new Map(share ? share.top.map((x) => [x.group, x.shown]) : []); // tỷ trọng in trên biểu đồ tròn, dùng lại ở bảng ngành, kết luận
    return {
      ...base, time: f.row.time || story.time, title: lead(f), kpis: kpis(f), day: dayFacts(f), map: mapFacts(f.map), impact: impactFacts(f), sectors: sectorFacts(f),
      flow: f.liq || share ? { pace: f.liq, share, live: f.live } : null, foreign: foreignFacts(f),
      basis: basisFacts(f.basis, f.row.date), mood: empty.mood, news: news.length ? { items: news } : null, next: levelFacts(f), end: conclusion(f), source: sourceLine(news),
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
  function dayChart(c, { width = DAY_W, height = DAY_H } = {}) {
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

  /* Khối lượng khớp lũy kế: phiên này (xanh than, có nền) và phiên trước (xám), trục ngang là phút giao dịch 9h–15h bỏ nghỉ trưa.
   * Phiên đang chạy: chấm rỗng là phiên trước ở cùng giờ, chính là mốc so sánh của con số "so với cùng giờ". */
  function paceChart(p, { width = PANEL, height = 156 } = {}) {
    if (!p || !p.today.length) return "";
    const pad = { l: 2, r: 46, t: 10, b: 20 }, w = width - pad.l - pad.r, h = height - pad.t - pad.b;
    const top = Math.max(p.total, p.now), step = niceStep(top / 4), hi = Math.ceil(top / step) * step || 1;
    const x = (m) => pad.l + (m / SESSION_MIN) * w, y = (v) => pad.t + (1 - v / hi) * h;
    let out = "";
    for (let v = 0; v <= hi + step / 2; v += step) out += `<line x1="${pad.l}" x2="${pad.l + w}" y1="${f1(y(v))}" y2="${f1(y(v))}" stroke="${v ? HAIR : "#c9ccd3"}"/>` + txt(pad.l + w + 6, y(v) + 4, vn(v / 1e6), ` font-size="10.5" fill="${MUTE}"`);
    out += `<line x1="${f1(x(150))}" x2="${f1(x(150))}" y1="${pad.t}" y2="${pad.t + h}" stroke="${HAIR}" stroke-dasharray="3 3"/>`; // nghỉ trưa
    for (const [m, s] of [[0, "9h"], [60, "10h"], [120, "11h"], [150, "13h"], [210, "14h"], [SESSION_MIN, "15h"]]) out += txt(Math.min(Math.max(x(m), pad.l + 8), pad.l + w - 8), height - 5, s, ` font-size="10.5" text-anchor="middle" fill="${MUTE}"`);
    const path = (xs) => [{ m: 0, v: 0 }, ...xs].map((q, i) => `${i ? "L" : "M"}${f1(x(q.m))} ${f1(y(q.v))}`).join("");
    const end = p.today[p.today.length - 1];
    out += `<path d="${path(p.before)}" fill="none" stroke="#a7aebb" stroke-width="1.6" stroke-linejoin="round"/>`;
    out += `<path d="${path(p.today)}L${f1(x(end.m))} ${f1(y(0))}L${f1(x(0))} ${f1(y(0))}Z" fill="${NAVY}" opacity=".07"/>`;
    out += `<path d="${path(p.today)}" fill="none" stroke="${NAVY}" stroke-width="2.2" stroke-linejoin="round"/>`;
    if (!p.full) out += `<circle cx="${f1(x(end.m))}" cy="${f1(y(p.same))}" r="3.6" fill="#fff" stroke="#8b93a1" stroke-width="1.8"/>`;
    out += `<circle cx="${f1(x(end.m))}" cy="${f1(y(p.now))}" r="3.8" fill="${NAVY}" stroke="#fff" stroke-width="2"/>`;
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

  /* Màu ô bản đồ (nền sáng của ảnh): xanh / đỏ đậm dần tới ±4%, như bản đồ trên trang; trần tím, sàn xanh lơ, đứng giá vàng. */
  const mix = (a, b, t) => "#" + [1, 3, 5].map((i) => Math.round(parseInt(a.slice(i, i + 2), 16) * (1 - t) + parseInt(b.slice(i, i + 2), 16) * t).toString(16).padStart(2, "0")).join("");
  function tileColor(it) {
    if (it.tone === "ceil") return [CEIL, "#fff"];
    if (it.tone === "floor") return [FLOOR, "#fff"];
    if (it.tone === "flat" || !isN(it.pct) || it.pct === 0) return ["#ecd27e", INK];
    const t = 0.2 + Math.min(Math.abs(it.pct) / 4, 1) * 0.8;
    return [it.pct > 0 ? mix("#d9efe3", "#0b7a4b", t) : mix("#fadcd8", "#b42318", t), t >= 0.5 ? "#fff" : INK];
  }

  /* Bản đồ thị trường: nhóm ngành rồi từng mã, cỡ ô theo vốn hóa (squarify của home.js), màu theo % giá. */
  function mapSvg(groups, { width = MAP_W, height = MAP_H } = {}) {
    const gs = (groups || []).map((g) => ({ ...g, items: (g.items || []).filter((it) => it.cap > 0).map((it) => ({ ...it, size: it.cap })).sort((a, b) => b.size - a.size) }))
      .map((g) => ({ ...g, size: g.items.reduce((a, it) => a + it.size, 0) })).filter((g) => g.size > 0).sort((a, b) => b.size - a.size);
    if (!gs.length) return "";
    let tiles = "", heads = "";
    split(gs, 0, 0, width, height).forEach((r, i) => {
      const g = gs[i], head = r.h > 44 && r.w > 56 ? 15 : 0;
      if (head) {
        const room = Math.floor((r.w - 8) / 6.2), name = g.group.length > room ? g.group.slice(0, Math.max(room - 1, 1)) + "…" : g.group;
        heads += `<rect x="${f1(r.x)}" y="${f1(r.y)}" width="${f1(r.w)}" height="${head}" fill="${SOFT}"/>` + txt(r.x + 4, r.y + 11, e(name), ` font-size="10.5" font-weight="700" fill="${MUTE}"`);
      }
      split(g.items, r.x, r.y + head, r.w, r.h - head).forEach((q, j) => {
        const it = g.items[j], [bg, fg] = tileColor(it), size = Math.max(9, Math.min(q.w / 3.4, q.h / 2.3, 22));
        tiles += `<rect x="${f1(q.x)}" y="${f1(q.y)}" width="${f1(q.w)}" height="${f1(q.h)}" fill="${bg}" stroke="#fff" stroke-width="1"/>`;
        if (q.w < 26 || q.h < 14) return;
        const two = q.h >= size * 2.5 && q.w >= 38, cx = q.x + q.w / 2, cy = q.y + q.h / 2;
        tiles += txt(cx, two ? cy - size * 0.12 : cy + size * 0.36, e(it.symbol), ` font-size="${f1(size)}" font-weight="800" text-anchor="middle" fill="${fg}"`);
        if (two) tiles += txt(cx, cy + size * 0.82, `${sv(it.pct, 2)}%`, ` font-size="${f1(Math.max(9, size * 0.62))}" font-weight="600" text-anchor="middle" fill="${fg}"`);
      });
      heads += `<rect x="${f1(r.x)}" y="${f1(r.y)}" width="${f1(r.w)}" height="${f1(r.h)}" fill="none" stroke="#fff" stroke-width="2"/>`;
    });
    return svgOf(width, height, tiles + heads);
  }
  const mapLegend = () => `<div class="lgd">${[[{ pct: -4 }, "≤ −4%"], [{ pct: -2 }, "−2%"], [{ tone: "flat" }, "0%"], [{ pct: 2 }, "+2%"], [{ pct: 4 }, "≥ +4%"], [{ tone: "ceil" }, "trần"], [{ tone: "floor" }, "sàn"]]
    .map(([it, text]) => `<i style="background:${tileColor(it)[0]}"></i><span>${text}</span>`).join("")}</div>`;
  /* Chú thích dưới tiêu đề bản đồ: bao nhiêu mã, sàn nào (bản đồ lấy các mã vốn hóa lớn nhất có giao dịch ở mọi sàn). */
  function mapSub(groups) {
    const items = (groups || []).flatMap((g) => g.items), ex = [...new Set(items.map((it) => it.exch).filter((x) => EXCH[x]))].sort().map((x) => EXCH[x]);
    return `${items.length} mã vốn hóa lớn nhất${ex.length ? ` ${ex.join(", ")}` : ""} · cỡ ô theo vốn hóa, màu theo % giá`;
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
#bt .row{display:grid;gap:12px}#bt .r2{grid-template-columns:1fr 1fr}#bt .ra{grid-template-columns:1.6fr 1fr}
#bt .sec{background:#fff;border:1px solid ${LINE};border-radius:12px;overflow:hidden}
#bt .hd{display:flex;align-items:baseline;gap:10px;padding:10px 14px 8px;border-bottom:1px solid ${LINE}}
#bt .hd i{flex:none;font-style:normal;font-size:12px;font-weight:800;letter-spacing:.6px;color:${GOLD_T};padding-right:10px;border-right:1px solid ${LINE}}
#bt .hd h2{font-size:15px;font-weight:800;color:${NAVY};letter-spacing:-.1px;white-space:nowrap}
#bt .hd small{margin-left:auto;font-size:11.5px;color:${MUTE};text-align:right;line-height:1.3}
#bt .sec.sub .hd i{color:${MUTE}}#bt .sec.sub .hd h2{font-size:14px}
#bt .bd{padding:10px 14px 12px}#bt .bd svg{display:block}
#bt h3{font-size:10.5px;font-weight:800;letter-spacing:.8px;text-transform:uppercase;color:${MUTE};margin-bottom:7px}
#bt table.tb{width:100%;border-collapse:collapse;font-size:13px}
#bt .tb th{font-size:10.5px;font-weight:700;letter-spacing:.6px;text-transform:uppercase;color:${MUTE};text-align:left;padding:0 6px 6px;border-bottom:1px solid #d9d2c4;white-space:nowrap}
#bt .tb td{padding:6px;border-bottom:1px solid ${HAIR};color:${INK};white-space:nowrap}
#bt .tb tr:last-child td{border-bottom:0}#bt .tb .n{text-align:right}#bt .tb td.nm{font-weight:700}#bt .tb td.wr{white-space:normal;color:${TEXT};font-size:12px;line-height:1.3}
#bt .tb th:first-child,#bt .tb td:first-child{padding-left:0}#bt .tb th:last-child,#bt .tb td:last-child{padding-right:0}
#bt .tb tr.sep td{padding:3px 0;font-size:11px;color:${MUTE};text-align:center;background:${SOFT}}
#bt .tb tr.now td{background:#f6efdf;font-weight:800}#bt .tb tr.now td:first-child{padding-left:6px}
#bt .tb .dn{color:${BAD}}#bt .tb .up{color:${OK}}
#bt .st{display:grid;grid-template-columns:repeat(4,1fr);margin-top:10px;border-top:1px solid ${LINE}}
#bt .st>div{padding:8px 10px 0;border-left:1px solid ${HAIR};white-space:nowrap}#bt .st>div:first-child{border-left:0;padding-left:0}
#bt .st small{display:block;font-size:10.5px;font-weight:700;letter-spacing:.5px;text-transform:uppercase;color:${MUTE}}
#bt .st b{display:inline-block;font-size:14px;font-weight:800;color:${INK};margin-top:1px}#bt .st span{font-size:11px;color:${MUTE};margin-left:4px}
#bt .bz{display:flex;align-items:center;gap:16px}#bt .bz svg{flex:none}
#bt .lg{flex:1;display:grid;gap:7px;font-size:13px}#bt .lg>div{display:grid;grid-template-columns:12px 1fr auto;column-gap:8px;align-items:center}
#bt .lg i,#bt i.sw{display:inline-block;width:10px;height:10px;border-radius:3px}#bt .lg b{font-size:16px;font-weight:800;color:${INK};text-align:right}
#bt .lg small{grid-column:2/4;font-size:11.5px;color:${MUTE}}#bt .lg small i{width:8px;height:8px;margin-right:5px;vertical-align:0}
#bt .bz+table{margin-top:12px}
#bt .lgd{display:flex;align-items:center;gap:5px;margin-top:8px;font-size:11px;color:${MUTE}}#bt .lgd i{display:inline-block;width:22px;height:9px;border-radius:2px}#bt .lgd span{margin-right:8px}
#bt .two{display:grid;grid-template-columns:1fr 1fr;gap:16px}
#bt .chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}#bt .chips span{background:${SOFT};border:1px solid ${HAIR};border-radius:6px;padding:2px 8px;font-size:12px;color:${MUTE}}#bt .chips b{margin-left:5px;color:${INK}}
#bt .wf{margin-top:12px;padding-top:11px;border-top:1px solid ${LINE}}
#bt .note{font-size:11.5px;line-height:1.4;color:${MUTE};margin-top:8px}
#bt .sb{position:relative;display:inline-block;vertical-align:-1px;width:72px;height:9px;margin-right:7px;background:${SOFT};border-radius:2px}
#bt .sb::after{content:"";position:absolute;left:50%;top:-2px;bottom:-2px;border-left:1px solid #9aa1ad}#bt .sb i{position:absolute;top:0;bottom:0;border-radius:2px}
#bt .pn2{display:flex}#bt .pn{flex:1;min-width:0}#bt .pn+.pn{margin-left:16px;padding-left:16px;border-left:1px solid ${LINE}}
#bt .pl{display:flex;flex-wrap:wrap;gap:4px 14px;margin-top:6px;font-size:11.5px;color:${MUTE}}#bt .pl b{color:${INK}}
#bt .pl i{display:inline-block;width:14px;height:2px;margin-right:5px;vertical-align:3px}#bt .pl i.pt{width:8px;height:8px;border:1.8px solid #8b93a1;border-radius:50%;vertical-align:0}
#bt .tb.sh td{padding:5px 6px}#bt .tb.sh td:first-child{white-space:normal}#bt .tb.sh i.sw{margin-right:7px;vertical-align:0}
#bt .fb{display:grid;grid-template-columns:62px 1fr 44px;gap:8px;align-items:center;height:25px;font-size:12.5px;border-bottom:1px solid ${HAIR}}
#bt .fb:last-child{border-bottom:0}#bt .fb b{color:${INK};white-space:nowrap}#bt .fb b small{font-size:9.5px;font-weight:700;color:${MUTE};margin-left:3px}#bt .fb>span:last-child{text-align:right;font-weight:700}
#bt .fb .t{position:relative;height:10px;background:${SOFT};border-radius:2px}#bt .fb .t i{position:absolute;left:0;top:0;bottom:0;border-radius:2px}
#bt i.gu{background:${OK}}#bt i.gd{background:${BAD}}
#bt .nbs{display:grid;gap:6px}
#bt .mg{display:grid;grid-template-columns:64px 1fr 1fr;gap:9px 16px;align-items:center;font-size:12.5px}
#bt .mg .h{font-size:10.5px;font-weight:700;letter-spacing:.5px;text-transform:uppercase;color:${MUTE}}
#bt .mg .v{display:grid;grid-template-columns:1fr 24px;gap:8px;align-items:center}#bt .mg .v b{text-align:right;font-size:14px}
#bt .hb{position:relative;height:8px;border-radius:4px;opacity:.92}
#bt .hb u{position:absolute;top:-3px;bottom:-3px;border-left:1px solid ${INK};opacity:.35;text-decoration:none}
#bt .hb s{position:absolute;top:-4px;bottom:-4px;width:2px;margin-left:-1px;background:${INK};opacity:.4;text-decoration:none}
#bt .hb i{position:absolute;top:50%;width:13px;height:13px;margin:-6.5px 0 0 -6.5px;border-radius:50%;background:${INK};border:3px solid #fff;box-shadow:0 0 0 1px #c9d1dc}
#bt .z-fear{color:#12776d}#bt .z-neutral{color:#a56600}#bt .z-greed{color:#c5332f}
#bt .nw td:first-child{width:84px;color:${GOLD_T};font-size:12px;font-weight:700;vertical-align:top}#bt .nw td:last-child{white-space:normal;line-height:1.35;font-weight:600}
#bt .ev{margin-top:8px;font-size:12px;line-height:1.4}
#bt .end{background:${NAVY};color:#dfe5f2;border-radius:12px;padding:15px 20px 16px;font-size:14px}
#bt .end h3{display:flex;align-items:center;gap:12px;font-size:11.5px;letter-spacing:2.2px;color:${GOLD_L};margin-bottom:10px}
#bt .end h3::after{content:"";flex:1;height:1px;background:rgba(217,184,108,.35)}
#bt .end ol{list-style:none;padding:0;display:grid;gap:8px}#bt .end li{display:grid;grid-template-columns:24px 1fr;gap:10px;align-items:start}
#bt .end li>i{font-style:normal;font-size:12px;font-weight:800;line-height:20px;height:22px;text-align:center;border-radius:50%;border:1px solid ${GOLD_L};color:${GOLD_L}}
#bt .end strong{color:#fff}#bt .end .dn{color:#ff9d92}#bt .end .up{color:#6fdcaa}
#bt footer{display:flex;justify-content:space-between;gap:20px;margin-top:14px;padding:11px 36px 13px;border-top:1px solid ${LINE};font-size:11.5px;color:${MUTE}}`;

  const statsHtml = (xs) => `<div class="st">${xs.map((s) => `<div><small>${e(s.label)}</small><b class="${tone(s.tone)}">${e(s.value)}</b>${s.note ? `<span>${e(s.note)}</span>` : ""}</div>`).join("")}</div>`;

  /* Độ rộng HOSE: biểu đồ tròn trần / tăng / đứng / giảm / sàn (các phần rời nhau, số tăng, giảm của nguồn đã gồm trần, sàn), chú
   * thích ghi đúng số tăng, giảm như ô số và câu dẫn, trần / sàn ghi "trong đó". */
  function breadthHtml(d) {
    const br = d.breadth, ceil = br.ceil || 0, floor = br.floor || 0, all = br.up + br.flat + br.down;
    if (!all) return "";
    const ring = donut([{ value: ceil, color: CEIL }, { value: br.up - ceil, color: OK }, { value: br.flat, color: FLAT }, { value: br.down - floor, color: BAD }, { value: floor, color: FLOOR }],
      { size: 112, thick: 15, top: vn(all), sub: "mã HOSE" });
    const item = (color, name, n, cls, extra) => `<div><i style="background:${color}"></i><span>${name}</span><b class="${cls}">${vn(n)}</b>${extra ? `<small>${extra}</small>` : ""}</div>`;
    return `<div class="bz">${ring}<div class="lg">${item(OK, "Tăng", br.up, "up", isN(br.ceil) ? `<i style="background:${CEIL}"></i>trong đó ${br.ceil} trần` : "")}`
      + `${item(FLAT, "Đứng giá", br.flat, "", "")}${item(BAD, "Giảm", br.down, "dn", isN(br.floor) ? `<i style="background:${FLOOR}"></i>trong đó ${br.floor} sàn` : "")}</div></div>`;
  }

  function indicesHtml(d) {
    const rows = d.indices.map((x) => `<tr><td class="nm">${e(x.name)}${x.old ? ` <span class="mu">${dm(x.old)}</span>` : ""}</td><td class="n">${vn(x.close, 2)}</td>`
      + `<td class="n ${tone(toneOf(x.change))}">${sv(x.change, 2)}</td><td class="n ${tone(toneOf(x.change))}">${sv(x.pct, 2)}%</td><td class="n">${isN(x.match) ? vn(x.match / 1e9) : "–"}</td></tr>`).join("");
    return `<table class="tb"><thead><tr><th>Chỉ số</th><th class="n">Điểm</th><th class="n">+/−</th><th class="n">%</th><th class="n">Khớp, tỷ</th></tr></thead><tbody>${rows}</tbody></table>`;
  }

  function impactHtml(m) {
    return impactSvg(m)
      + (m.flow ? `<div class="wf"><h3>Cộng dồn điểm${m.at ? ` · số lúc ${e(m.at)}` : ""}</h3>${waterfall(m.flow)}</div>` : "")
      + (m.chips.length ? `<div class="chips">${m.chips.map((c) => `<span>${e(c.label)}<b class="${tone(c.tone)}">${e(c.value)}</b></span>`).join("")}</div>` : "")
      + (m.note ? `<p class="note">${e(m.note)}</p>` : "");
  }

  function sectorHtml(s) {
    const bar = (p) => { const w = Math.min(50, (Math.abs(p) / s.max) * 50); return `<span class="sb"><i style="left:${f1(p >= 0 ? 50 : 50 - w)}%;width:${f1(w)}%;background:${p >= 0 ? OK : BAD}"></i></span>`; };
    const tr = (x) => `<tr><td class="nm">${e(x.group)}</td><td class="n">${bar(x.pct)}<span class="${tone(toneOf(x.pct))}">${sv(x.pct, 2)}%</span></td><td class="n">${vn(x.share, 1)}%</td><td class="n ${tone(toneOf(x.foreign))}">${tyN(x.foreign)}</td></tr>`;
    return `<table class="tb"><thead><tr><th>Ngành</th><th class="n">% giá</th><th class="n">Tỷ trọng</th><th class="n">Ngoại, tỷ</th></tr></thead><tbody>${s.top.map(tr).join("")}`
      + `${s.low.length ? `<tr class="sep"><td colspan="4">${s.hidden > 0 ? `${s.hidden} ngành ở giữa` : "·"}</td></tr>` : ""}${s.low.map(tr).join("")}</tbody></table>`;
  }

  /* Thanh khoản và dòng tiền: đồ thị khối lượng lũy kế (đường) và tỷ trọng giá trị khớp theo ngành (tròn), hai ô cạnh nhau. */
  function flowHtml(fl) {
    const p = fl.pace, s = fl.share, out = [];
    if (p) {
      const items = [`<span><i style="background:${NAVY}"></i>${dm(p.date)}${p.full ? " cả phiên" : ` đến ${p.upTo}`}: <b>${mcp(p.now)} triệu</b></span>`];
      if (!p.full) items.push(`<span><i class="pt"></i>${dm(p.prev)} cùng giờ: <b>${mcp(p.same)} triệu</b></span>`);
      items.push(`<span><i style="background:#a7aebb"></i>${dm(p.prev)} cả phiên: <b>${mcp(p.total)} triệu</b></span>`);
      out.push(`<div class="pn"><h3>Khối lượng khớp lũy kế, triệu cổ phiếu</h3>${paceChart(p)}<div class="pl">${items.join("")}</div></div>`);
    }
    if (s) {
      const parts = s.top.map((x) => ({ value: x.share, color: x.color })).concat(s.rest > 0 ? [{ value: s.rest, color: REST }] : []);
      const tr = (color, name, shown, pct) => `<tr><td><i class="sw" style="background:${color}"></i>${e(name)}</td><td class="n">${vn(shown, 1)}%</td><td class="n ${tone(toneOf(pct))}">${isN(pct) ? `${sv(pct, 2)}%` : ""}</td></tr>`;
      out.push(`<div class="pn"><h3>Tỷ trọng giá trị khớp theo ngành</h3><div class="bz">${donut(parts, { size: 136, thick: 20, top: `${vn(s.used, 1)}%`, sub: `${s.top.length} ngành lớn nhất` })}`
        + `<table class="tb sh"><thead><tr><th>Ngành</th><th class="n">Tỷ trọng</th><th class="n">% giá</th></tr></thead><tbody>${s.top.map((x) => tr(x.color, x.group, x.shown, x.pct)).join("")}`
        + `${s.rest > 0 ? tr(REST, `${s.others} ngành khác`, s.restShown, null) : ""}</tbody></table></div></div>`);
    }
    return out.length ? `<div class="pn2">${out.join("")}</div>` : "";
  }

  /* Khối ngoại và tự doanh: mã mua / bán ròng nhiều nhất (cột ngang, cùng thang; mã ngoài HOSE có ghi sàn) và hai biểu đồ cột 10 phiên
   * thẳng ngày nhau. */
  function foreignHtml(x) {
    const max = Math.max(...x.buys.concat(x.sells).map((r) => Math.abs(r.value)), 1);
    const list = (title, xs, cls) => `<div><h3>${title}</h3>${xs.map((r) => `<div class="fb"><b>${e(r.symbol)}${r.exch && r.exch !== "HOSE" && EXCH[r.exch] ? `<small>${EXCH[r.exch]}</small>` : ""}</b>`
      + `<span class="t"><i class="${cls === "up" ? "gu" : "gd"}" style="width:${f1((Math.abs(r.value) / max) * 100)}%"></i></span><span class="${cls}">${tyN(r.value)}</span></div>`).join("") || `<p class="note">Không có mã nào.</p>`}</div>`;
    let note = "";
    if (isN(x.prop)) note = `Tự doanh HOSE ${x.prop >= 0 ? "mua" : "bán"} ròng ${tyAbs(x.prop)} (công bố sau phiên).`;
    else if (x.propLast) note = `Tự doanh công bố sau phiên; phiên ${dm(x.propLast.date)} ${x.propLast.net >= 0 ? "mua" : "bán"} ròng ${tyAbs(x.propLast.net)}.`;
    const left = `<div class="pn"><div class="two">${list("Mua ròng nhiều nhất, tỷ", x.buys, "up")}${list("Bán ròng nhiều nhất, tỷ", x.sells, "dn")}</div>${note ? `<p class="note">${e(note)}</p>` : ""}</div>`;
    const bars = (title, rows) => { const svg = netBars(rows, { live: x.live }); return svg ? `<div><h3>${title}</h3>${svg}</div>` : ""; };
    const charts = [bars("Khối ngoại ròng HOSE, tỷ", x.flows && x.flows.foreign), bars("Tự doanh ròng HOSE, tỷ", x.flows && x.flows.prop)].filter(Boolean);
    return `<div class="pn2">${left}${charts.length ? `<div class="pn nbs">${charts.join("")}</div>` : ""}</div>`;
  }

  function basisHtml(x) {
    const state = x.basis > 0 ? "F1M cao hơn VN30" : x.basis < 0 ? "F1M thấp hơn VN30" : "F1M bằng VN30";
    return `<table class="tb"><tbody><tr><td>VN30</td><td class="n">${vn(x.index, 2)}</td></tr><tr><td>VN30F1M</td><td class="n">${vn(x.future, 1)}</td></tr>`
      + `<tr class="now"><td>Basis</td><td class="n ${tone(toneOf(x.basis))}">${sv(x.basis, 2)} điểm · ${sv(x.pct, 2)}%</td></tr></tbody></table>`
      + `<p class="note">${state}${x.at ? ` lúc ${x.at}${x.same ? "" : ` ngày ${dm(x.date)}`}` : ""}. Đáo hạn ${dmy(x.expiry)}${x.days >= 0 ? `, còn ${x.days} ngày` : ""}.</p>`;
  }

  function moodHtml(m, session) {
    const [z0, z1] = m.zones, at = (v) => f1(Math.max(0, Math.min(100, v)));
    const bg = `background:linear-gradient(90deg,${MOOD.fear} 0,${MOOD.fear} ${z0 - 9}%,${MOOD.neutral} ${z0 + 9}%,${MOOD.neutral} ${z1 - 9}%,${MOOD.greed} ${z1 + 9}%,${MOOD.greed} 100%)`;
    const bar = (p) => (p ? `<div class="v"><span class="hb" style="${bg}"><u style="left:${z0}%"></u><u style="left:${z1}%"></u>${isN(p.prev) && Math.abs(p.prev - p.value) >= 0.5 ? `<s style="left:${at(p.prev)}%"></s>` : ""}<i style="left:${at(p.value)}%"></i></span>`
      + `<b class="z-${Core.zoneOf(p.value, m.zones)}">${vn(p.value)}</b></div>` : `<div class="v mu">–</div>`);
    const span = (key) => { const r = m.rows.find((x) => x[key] && x[key].span); return r ? ` ${r[key].span} phiên` : ""; };
    const names = m.names;
    return `<div class="mg"><span></span><span class="h">PSY${span("psy")}</span><span class="h">Ulcer${span("ulcer")}</span>${m.rows.map((r) => `<strong>${e(r.label)}</strong>${bar(r.psy)}${bar(r.ulcer)}`).join("")}</div>`
      + `<p class="note">0–100: ≤${vn(z0)} ${e(names.fear || "Sợ hãi")}, ≥${vn(z1)} ${e(names.greed || "Hưng phấn")}; gạch mờ là phiên trước${m.session && m.session !== session ? ` · số phiên ${dm(m.session)}` : ""}.</p>`;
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

  /* brief -> trang HTML đủ (CSS nằm trong #bt để chuyển thành ảnh). fontCss: @font-face nhúng sẵn, thiếu thì dùng Arial. logo: data URL
   * của logo KIS (góc trên bên phải), trống thì bỏ. Ảnh không ghi nguồn (người dùng bỏ 28/12/2026); brief.source vẫn giữ để đối chiếu.
   * Mục chính đánh số theo thứ tự đọc (trái sang phải, trên xuống dưới); mục phụ (Basis, tâm lý) ghi "Phụ". Thiếu số thì bỏ mục. */
  function buildHtml(brief, { made = new Date(), fontCss = "", logo = "" } = {}) {
    const b = brief, stamp = made.toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric", hour12: false });
    let no = 0;
    const sec = (title, sub, body, kind = "") => (body ? `<section class="sec ${kind}"><div class="hd"><i>${kind === "sub" ? "Phụ" : String(++no).padStart(2, "0")}</i><h2>${e(title)}</h2>`
      + `${sub ? `<small>${rich(sub)}</small>` : ""}</div><div class="bd">${body}</div></section>` : "");
    const row = (cls, ...parts) => { const xs = parts.filter(Boolean); return xs.length ? `<div class="row ${xs.length > 1 ? cls : ""}">${xs.join("")}</div>` : ""; };
    const d = b.day, fx = b.foreign, fl = b.flow, m = b.impact, p = fl && fl.pace;
    const signed = (x) => (x > 0 ? `[+${ty(x)}+]` : x < 0 ? `[-${ty(x)}-]` : ty(x));
    const body = row("ra", sec("Diễn biến trong phiên", "VN-Index, nến 5 phút", d ? (d.chart ? dayChart(d.chart) : "") + statsHtml(d.stats) : ""),
      sec("Độ rộng và các chỉ số", "", d ? breadthHtml(d) + indicesHtml(d) : ""))
      + row("", sec("Bản đồ thị trường", b.map ? mapSub(b.map) : "", b.map ? mapSvg(b.map) + mapLegend() : ""))
      + row("r2", sec("Tác động tới VN-Index", m && m.fitted ? "điểm, tổng bằng mức đổi của chỉ số" : "điểm, ước tính theo vốn hóa", m ? impactHtml(m) : ""),
        sec("Nhóm ngành trong phiên", `ngành chiếm từ ${SECTOR_SHARE}% giá trị khớp`, b.sectors ? sectorHtml(b.sectors) : ""))
      + row("", sec("Thanh khoản và dòng tiền", p ? `KL ${sv(p.pct)}% so với ${p.full ? "phiên" : "cùng giờ phiên"} ${dm(p.prev)}` : "", fl ? flowHtml(fl) : ""))
      + row("", sec("Khối ngoại và tự doanh", fx && isN(fx.net) ? `khối ngoại ròng HOSE ${signed(fx.net)}` : "", fx ? foreignHtml(fx) : ""))
      + row("r2", sec("Tin đáng chú ý", "tiêu đề gốc", b.news && b.news.items.length ? newsHtml(b.news) : ""), sec(b.next ? b.next.title : "", "", b.next ? levelsHtml(b.next) : ""))
      + row("r2", sec("Basis VN30F1M − VN30", b.basis && b.basis.at ? `nến 5 phút ${b.basis.at}` : "", b.basis ? basisHtml(b.basis) : "", "sub"),
        sec("Tâm lý thị trường", "ngắn hạn", b.mood ? moodHtml(b.mood, b.session) : "", "sub"))
      + (b.end && b.end.points.length ? `<div class="end"><h3>${e(b.end.title)}</h3><ol>${b.end.points.map((t, i) => `<li><i>${i + 1}</i><span>${rich(t)}</span></li>`).join("")}</ol></div>` : "");
    const heading = e(b.heading || `BẢN TIN VNINDEX TRONG NGÀY ${dmy(b.session)}`).replace(/(\d{2}\/\d{2}\/\d{4})$/, "<span>$1</span>");
    const lead = b.title && b.title.text ? `<p class="lead">${rich(b.title.text).replace("{hot}", `<em>${e(b.title.hot)}</em>`)}</p>` : "";
    return `<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>${e(fileName(b))}</title></head>`
      + `<body style="margin:0;background:${PAPER}"><div id="bt"><style>${fontCss}${CSS}</style><div class="band"></div>`
      + `<header><div class="top"><div class="eb"><b>Thị trường cơ sở</b><u></u><span>${upper(weekday(b.session))}, ${dmy(b.session)}</span><i class="tag">${e(stateTag(b))}</i></div>`
      + `${logo ? `<img class="logo" src="${e(logo)}" alt="KIS">` : ""}</div><h1>${heading}</h1><div class="rule"></div>${lead}</header>`
      + `<div class="kp">${(b.kpis || []).slice(0, 4).map((k) => `<div><small>${e(k.label || "")}</small><b class="${tone(k.tone)}">${e(k.value)}</b><span>${e(k.note)}</span></div>`).join("")}</div>`
      + `<main>${body}</main><footer><span>Thông tin tham khảo, không phải khuyến nghị mua bán.</span><span>Tạo lúc ${e(stamp)}</span></footer><div class="band"></div></div></body></html>`;
  }

  return { WIDTH, vn, sv, ty, rich, fileName, niceStep, nextDay, expiry, intraday, sessionsOf, sessionBars, paceFacts, alignFlows, levels, newsWindow, pickNews,
    basisFacts, moodFacts, dayChart, paceChart, netBars, donut, impactSvg, waterfall, mapSvg, analyze, buildHtml };
})();
if (typeof module !== "undefined") module.exports = ReportCore;


if (typeof document !== "undefined" && document.getElementById("hm-export")) (function () {
  "use strict";
  const btn = document.getElementById("hm-export");
  const LABEL = btn.innerHTML; // nút trên thanh StockBoard: biểu tượng + chữ (chữ ẩn khi màn hình hẹp)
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
    let [story, market, board, depth] = await Promise.all(["story", "market", "board", "depth"].map(block));
    if (!story) throw new Error("chưa có số liệu phiên, thử lại sau vài giây");
    for (let i = 0; i < SYNC_TRIES && !synced(market, board); i++) {
      await sleep(SYNC_WAIT);
      [market, board] = await Promise.all([block("market"), block("board")]);
    }
    const [mood, today, days5, events, news] = await Promise.all([
      api("home/mood").catch(() => M.mood || null),
      api("home/chart/VNINDEX", { days: 1 }).catch(() => null), api("home/chart/VNINDEX", { days: 5 }).catch(() => null),
      api("home/events").catch(() => null),
      newsSince(ReportCore.newsWindow(story.session).from).catch((err) => { console.warn("Ảnh bản tin: không lấy được tin,", err); return []; }),
    ]);
    return {
      // pace, at: nhịp khối lượng server tính và giờ server dựng bộ nến 5 phiên; ảnh tính lại nhịp từ đúng bộ nến đó, bỏ nến chưa đóng
      // tới giờ `at`, nên ra cùng số với server (giờ của trình duyệt có thể đi sau bản server giữ sẵn 15 giây).
      story, market, board, depth, mood, today: today && today.candles, days5: days5 && days5.candles,
      pace: days5 && typeof days5.pace === "number" ? days5.pace : today && today.pace, at: days5 && days5.asof,
      events: (events && events.items) || [], news,
    };
  }

  /* HTML -> PNG: dựng trong iframe ẩn để đo chiều cao (không dính CSS của trang), rồi đưa vào SVG foreignObject, vẽ lên canvas. */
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

  const html = async (brief) => ReportCore.buildHtml(brief, { made: new Date(), fontCss: await fonts(), logo: await logo() });
  async function exportPng(brief) {
    const b = brief || ReportCore.analyze(await collect());
    save(await renderPng(await html(b), ReportCore.WIDTH), ReportCore.fileName(b));
    return ReportCore.fileName(b);
  }
  window.StockBrief = { collect, analyze: ReportCore.analyze, buildHtml: html, renderPng: async (b) => renderPng(await html(b), ReportCore.WIDTH), exportPng };

  btn.addEventListener("click", async () => {
    btn.disabled = true;
    btn.setAttribute("aria-busy", "true");
    btn.innerHTML = `<i class="hm-spin" aria-hidden="true"></i><span> Đang tạo ảnh…</span>`;
    try {
      await exportPng();
    } catch (err) {
      alert("Không tạo được ảnh bản tin: " + (err && err.message ? err.message : err));
    } finally {
      btn.disabled = false;
      btn.removeAttribute("aria-busy");
      btn.innerHTML = LABEL;
    }
  });
})();
