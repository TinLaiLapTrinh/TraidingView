/* Trang RRG: vẽ vòng quay sức mạnh tương đối (SVG), chạy realtime theo giá VPS.
 *
 * Dữ liệu đến qua Server-Sent Events (/api/rrg/stream): server đẩy RRG mới mỗi khi có giá mới (tối đa
 * 1 lần/giây). Mỗi lần cập nhật, các điểm trượt mượt từ vị trí cũ sang vị trí mới; ô số liệu đổi giá
 * trị thì nháy xanh/đỏ.
 *
 * Mỗi nhóm ngành / cổ phiếu là một "đuôi" gồm các điểm (RS-Ratio, RS-Momentum) gần nhất: mỗi điểm gãy
 * một chấm nhỏ, chấm lớn là điểm mới nhất. Mỗi nhóm ngành một màu cố định (màu đi theo ngành, không theo
 * thứ hạng); cổ phiếu mang màu ngành của nó. Màu luôn đi kèm tên (nhãn trên biểu đồ, danh sách lọc bên
 * phải, tooltip, bảng) vì nhiều ngành cùng lúc thì có cặp màu gần nhau.
 *
 * Server luôn trả đuôi dài nhất (TAIL_MAX điểm): thanh kéo độ dài đuôi và độ dày nét chỉ vẽ lại, không
 * mở lại luồng. Lọc nhóm ngành ở chế độ "Nhóm ngành" cũng chỉ vẽ lại; ở chế độ "Cổ phiếu" thì hỏi server
 * cổ phiếu của các ngành đã chọn.
 */
(function () {
  const chartEl = document.getElementById("rrg-chart");
  if (!chartEl) return;
  const tipEl = document.getElementById("rrg-tip");
  const rowsEl = document.getElementById("rrg-rows");
  const viewChips = document.getElementById("rrg-view");
  const tailIn = document.getElementById("rrg-tail");
  const tailOut = document.getElementById("rrg-tail-out");
  const widthBox = document.getElementById("rrg-width");
  const periodSel = document.getElementById("rrg-period");
  const strongEl = document.getElementById("rrg-strong");
  const leadersOnlyEl = document.getElementById("rrg-leaders-only");
  const statusEl = document.getElementById("rrg-status");
  const benchEl = document.getElementById("rrg-bench");
  const warnEl = document.getElementById("rrg-warn");
  const listEl = document.getElementById("rrg-list");
  const sideHead = document.getElementById("rrg-side-h");
  const sideHint = document.getElementById("rrg-side-hint");

  const NS = "http://www.w3.org/2000/svg";
  const RETRY = 15000; // ms — luồng bị server từ chối (400/503): thử mở lại sau
  const TWEEN = 700; // ms — thời gian điểm trượt sang vị trí mới
  const HIT = 24; // px — bán kính vùng bắt chuột quanh mỗi điểm
  const TAIL_MAX = 20; // số điểm server trả cho mỗi đuôi; thanh kéo chọn 1..TAIL_MAX
  const PICK_DELAY = 350; // ms — chế độ Cổ phiếu: chờ người dùng tích xong rồi mới hỏi server
  // Chế độ Cổ phiếu: tối đa chừng này mã vốn hóa lớn nhất mỗi ngành (mức cao nhất server nhận). Người dùng muốn thấy đủ các mã
  // đầu ngành (23/12/2026); ngành lớn nhất có khoảng 40 mã đạt ngưỡng vốn hóa của RRG. Từ 4 ngành trở lên server tự bớt.
  const STOCK_LIMIT = 40;
  const QUAD = { leading: "Dẫn dắt", weakening: "Suy yếu", lagging: "Tụt hậu", improving: "Cải thiện" };
  const QUAD_ORDER = ["leading", "improving", "weakening", "lagging"];
  // Chu kỳ = độ dài cửa sổ chuẩn hóa RS-Ratio/RS-Momentum, kèm khung nến tương ứng.
  const PERIODS = {
    "1D": { tf: "H", window: 12 }, // 1 ngày: nến giờ, cửa sổ 12 giờ (~2,5 phiên) để bớt nhạy theo từng giờ
    "1W": { tf: "D", window: 5 }, // 1 tuần = 5 phiên
    "1M": { tf: "D", window: 22 }, // 1 tháng = 22 phiên
  };
  const STRONG_COLOR = "#c43cf5"; // tím (gần màu giá trần bảng giá) cho cổ phiếu leader của từng ngành

  // Màu cố định cho từng nhóm ngành (khóa ngành của server). 8 màu đầu là bảng màu phân loại chuẩn
  // cho nền tối; phần còn lại chọn tham lam cho xa nhau nhất (mọi cặp ΔE OKLab ≥ 9,6; mọi màu tương
  // phản ≥ 3,5:1 với nền biểu đồ). Ngành đông mã nhất nhận màu dễ phân biệt nhất.
  // Khóa là tên nhóm ngành kiểu CTCK (services/groups.py). Nhóm không có trong bảng nhận màu
  // sinh từ tên (ổn định giữa các lần tải).
  const SECTOR_COLORS = {
    "BĐS_TM": "#338ced",
    "Họ Vin": "#e24d8b",
    "Chứng khoán": "#00a888",
    "Ngân hàng": "#d28e05",
    "BĐS_KCN": "#9887ef",
    "Xây dựng": "#e76624",
    "Đầu tư công": "#eb6263",
    "Thép": "#9be4fc",
    "Dầu khí": "#d476cd",
    "Bán lẻ": "#98a66d",
    "Vật liệu xây dựng": "#dee053",
    "Phân bón": "#43dd9a",
    "Điện": "#e6b816",
    "Vận tải biển": "#0aac23",
    "Cảng biển": "#68a8c7",
    "Hàng không": "#f19fd6",
    "Thực phẩm & Đồ uống": "#e5b28a",
    "Thủy sản": "#428ba1",
    "Dệt may": "#c88a9c",
    "Công nghệ & Viễn thông": "#b3b9f1",
    "Bảo hiểm": "#bce5b3",
    "Hóa chất": "#9c6f97",
    "Cao su": "#85861f",
    "Tài chính khác": "#a77254",
    // Ngành TradingView (mã chưa gán nhóm CTCK).
    "Real Estate": "#338ced",
    Securities: "#00a888",
    Banks: "#d28e05",
  };
  const sectorOf = (it) => it.sector || it.key;
  const isStrong = (it) => state.view === "stock" && !!it.leader_rank; // leader của chính ngành nó
  const colorOfItem = (it) => (isStrong(it) ? STRONG_COLOR : colorOf(sectorOf(it)));
  const colorOf = (key) => {
    if (SECTOR_COLORS[key]) return SECTOR_COLORS[key];
    let h = 0;
    for (const ch of String(key || "")) h = (h * 31 + ch.codePointAt(0)) >>> 0;
    return `hsl(${h % 360}, 55%, 62%)`;
  };

  // ---------- Lựa chọn hiển thị nhớ trong trình duyệt ----------
  const PREFS_KEY = "stockboard.rrg";
  // hidden: ngành bỏ tích ở chế độ Nhóm ngành; leadersOnly: chế độ Cổ phiếu chỉ vẽ mã leader.
  const prefs = { width: 2, hidden: new Set(), leadersOnly: false };
  try {
    const saved = JSON.parse(localStorage.getItem(PREFS_KEY) || "{}");
    if (isNum(saved.width)) prefs.width = Math.min(4, Math.max(1, Math.round(saved.width)));
    if (Array.isArray(saved.hidden)) prefs.hidden = new Set(saved.hidden.map(String));
    prefs.leadersOnly = saved.leadersOnly === true;
  } catch (_) { /* không có localStorage hoặc dữ liệu hỏng */ }

  function savePrefs() {
    try {
      localStorage.setItem(
        PREFS_KEY,
        JSON.stringify({ width: prefs.width, hidden: [...prefs.hidden], leadersOnly: prefs.leadersOnly })
      );
    } catch (_) { /* bỏ qua */ }
  }

  const state = readUrl();
  // Công tắc "Chỉ hiện leader" (chế độ Cổ phiếu) nằm ngoài phần được vẽ lại mỗi giây.
  leadersOnlyEl.querySelector("input").checked = prefs.leadersOnly;
  leadersOnlyEl.querySelector("input").addEventListener("change", (e) => {
    prefs.leadersOnly = e.target.checked;
    savePrefs();
    labelPos.clear();
    render(null);
  });
  let data = null;
  let seq = 0;
  let es = null; // EventSource đang mở
  let retryTimer = null;
  let pickTimer = null;
  let anim = 0; // requestAnimationFrame của lần trượt đang chạy
  let geo = []; // [{it, pts: [[px, py]], g, segs, dots, head, label}] của lần vẽ gần nhất — để dò chuột
  const labelPos = new Map(); // key -> vị trí nhãn lần trước (giữ nhãn đứng yên giữa các lần cập nhật)
  let hover = null; // {key} (một đuôi) hoặc {sector} (mọi đuôi của một ngành) đang làm nổi
  let pointer = null; // toạ độ chuột trong SVG; dò lại sau mỗi lần vẽ lại
  let lastWidth = 0;

  // ---------- Trạng thái <-> URL ----------
  function readUrl() {
    const q = new URLSearchParams(location.search);
    const pick = (v, allowed, dflt) => (allowed.includes(v) ? v : dflt);
    const sectors = [...new Set((q.get("sector") || "").split(",").map((s) => s.trim()).filter(Boolean))];
    const tail = parseInt(q.get("tail"), 10);
    return {
      view: sectors.length ? "stock" : "sector",
      sectors, // các ngành xem cổ phiếu (chế độ Cổ phiếu)
      period: pick(q.get("period"), Object.keys(PERIODS), "1W"),
      tail: tail >= 1 && tail <= TAIL_MAX ? tail : 5,
    };
  }

  function writeUrl(push) {
    const q = new URLSearchParams();
    if (state.view === "stock" && state.sectors.length) q.set("sector", state.sectors.join(","));
    if (state.period !== "1W") q.set("period", state.period);
    if (state.tail !== 5) q.set("tail", state.tail);
    const url = location.pathname + (q.toString() ? "?" + q : "");
    history[push ? "pushState" : "replaceState"](null, "", url);
  }

  // Chu kỳ theo ngày và theo giờ đều có một điểm mỗi giờ giao dịch (5 điểm = 1 phiên).
  const tailText = () => `${state.tail} giờ` + (state.tail % 5 === 0 ? ` (${state.tail / 5} phiên)` : "");

  function syncControls() {
    tailIn.value = state.tail;
    tailOut.textContent = tailText();
    periodSel.value = state.period;
    widthBox.querySelectorAll("[data-w]").forEach((b) => {
      const on = Number(b.dataset.w) === prefs.width;
      b.classList.toggle("active", on);
      b.setAttribute("aria-checked", on);
    });
    viewChips.querySelectorAll(".chip").forEach((b) => {
      const on = b.dataset.view === state.view;
      b.classList.toggle("active", on);
      b.setAttribute("aria-pressed", on);
    });
  }

  // ---------- Danh sách lọc nhóm ngành (bên phải) ----------
  const isPicked = (key) => (state.view === "stock" ? state.sectors.includes(key) : !prefs.hidden.has(key));

  function sideSectors() {
    const list = (data && data.sectors) || [];
    // Ngành đang chọn mà server không còn liệt kê (ít mã đủ thanh khoản) vẫn hiện để bỏ tích được.
    const extra = state.view === "stock" ? state.sectors.filter((k) => !list.some((s) => s.key === k)) : [];
    return [...list, ...extra.map((k) => ({ key: k, name: k, members: null }))];
  }

  function renderSide() {
    const sectors = sideSectors();
    const stock = state.view === "stock";
    sideHead.textContent = stock ? "Cổ phiếu của ngành" : "Nhóm ngành";
    sideHint.textContent = stock
      ? "Tích các ngành muốn xem cổ phiếu (mỗi ngành các mã vốn hóa lớn nhất, mang màu của ngành)."
      : "Tích chọn nhóm ngành hiện trên biểu đồ và bảng.";
    const sig = state.view + "|" + sectors.map((s) => `${s.key}:${s.members}`).join("|");
    if (sig !== renderSide.sig) {
      // Chỉ dựng lại khi danh sách đổi, để không mất tiêu điểm bàn phím mỗi lần cập nhật giá.
      renderSide.sig = sig;
      listEl.replaceChildren(
        ...sectors.map((s) => {
          const li = document.createElement("li");
          li.dataset.key = s.key;
          const label = document.createElement("label");
          const box = document.createElement("input");
          box.type = "checkbox";
          box.value = s.key;
          const sw = document.createElement("span");
          sw.className = "rrg-color";
          sw.style.background = colorOf(s.key);
          sw.setAttribute("aria-hidden", "true");
          const name = span("rrg-lname", s.name);
          const count = span("muted rrg-lcount", s.members == null ? "" : `${s.members} mã`);
          label.append(box, sw, name, count);
          li.append(label);
          return li;
        })
      );
      if (!sectors.length) listEl.append(Object.assign(document.createElement("li"), { className: "muted", textContent: "Đang tải…" }));
    }
    listEl.querySelectorAll("input[type=checkbox]").forEach((box) => {
      box.checked = isPicked(box.value);
    });
    // Leader của từng ngành đang chọn (chỉ xét mã của chính ngành đó) + công tắc "Chỉ hiện leader".
    const leaders = stock && data && data.group === "stock" ? data.leaders || {} : {};
    const picked = state.sectors.filter((k) => k in leaders);
    strongEl.hidden = !picked.length;
    leadersOnlyEl.hidden = !stock;
    if (picked.length) {
      const sw = span("rrg-color", "");
      sw.style.background = STRONG_COLOR;
      const nameOf = (k) => {
        const it = (data.items || []).find((x) => x.sector === k);
        return (it && it.sector_name) || k;
      };
      // Kèm tỉ trọng trong chỉ số ngành: leader vốn hóa lớn kéo ngành (và VNINDEX) nhiều hơn leader vốn hóa nhỏ.
      const withWeight = (sym) => {
        const it = (data.items || []).find((x) => x.key === sym);
        return it && isNum(it.weight) ? `${sym} (${fmt.num(it.weight, 1)}%)` : sym;
      };
      const pillars = data.pillars || {};
      const rows = picked.map((k) =>
        line(
          span("muted", `${nameOf(k)}: `),
          leaders[k].length ? strongText(leaders[k].map(withWeight).join(", ")) : span("muted", "chưa có mã đạt"),
          (pillars[k] || []).length ? span("muted", ` · trụ ngành: `) : "",
          (pillars[k] || []).length ? strongText(pillars[k].map(withWeight).join(", ")) : ""
        )
      );
      strongEl.replaceChildren(
        line(sw, span("", `Leader ngành (tô tím, tối đa ${data.leader_max || 3} mã mỗi ngành, trong ngoặc là tỉ trọng trong ngành):`)),
        ...rows,
        line(span("muted", "Leader = mã của chính ngành, ở góc Dẫn dắt so với VNINDEX, vượt cả chỉ số ngành trong chu kỳ, đủ thanh khoản "
          + "và có dòng tiền xác nhận (tiền vào phiên tăng nhiều hơn phiên giảm, giá trị khớp cao hơn 20 phiên trước). "
          + "Trụ ngành = các mã vốn hóa lớn nhất, cộng lại chiếm một nửa chỉ số ngành: kéo ngành và VNINDEX nhiều nhất. "
          + "Leader là mã mạnh nhất ngành trong chu kỳ, không phải khuyến nghị mua."))
      );
    }
  }

  // ---------- Luồng dữ liệu realtime ----------
  function params() {
    const { tf, window } = PERIODS[state.period];
    const p = { group: state.view, tf, tail: TAIL_MAX, window };
    if (state.view === "stock") Object.assign(p, { sector: state.sectors.join(","), limit: STOCK_LIMIT });
    return p;
  }

  function disconnect() {
    clearTimeout(retryTimer);
    if (es) es.close();
    es = null;
  }

  function connect() {
    disconnect();
    if (document.hidden) return; // tab ẩn: không giữ luồng (server để nguồn VPS tự nghỉ)
    const mine = ++seq;
    if (state.view === "stock" && !state.sectors.length) {
      // Chưa chọn ngành nào: không hỏi server, chỉ nhắc chọn.
      chartEl.classList.remove("loading");
      if (data) render(null);
      return;
    }
    const src = new EventSource(`/api/rrg/stream?${new URLSearchParams(params())}`);
    es = src;
    src.addEventListener("rrg", (e) => {
      if (mine === seq) apply(JSON.parse(e.data));
    });
    src.addEventListener("rrg-error", (e) => {
      if (mine === seq) showError(JSON.parse(e.data).error);
    });
    src.onerror = () => {
      if (mine !== seq) return;
      if (src.readyState === EventSource.CLOSED) {
        // Server từ chối mở luồng (tham số sai, chưa đủ dữ liệu...): hỏi /api/rrg để có lời báo lỗi.
        es = null;
        fallback(mine);
      } else {
        statusEl.dataset.state = "idle";
        statusEl.textContent = "Mất luồng realtime, đang nối lại…";
      }
    };
  }

  async function fallback(mine) {
    try {
      const d = await api("rrg", params());
      if (mine === seq) apply(d);
    } catch (e) {
      if (mine === seq) showError(e.message);
    }
    if (mine === seq) {
      chartEl.classList.remove("loading");
      retryTimer = setTimeout(connect, RETRY);
    }
  }

  function apply(d) {
    const prev = data;
    data = d;
    showError("");
    chartEl.classList.remove("loading");
    // Cùng một khung nhìn -> cập nhật giá: trượt điểm và nháy ô đổi giá trị.
    const same = prev && ["group", "sector", "tf", "window"].every((k) => prev[k] === d[k]);
    render(same ? prev : null);
  }

  function reload(push) {
    clearTimeout(pickTimer);
    writeUrl(push);
    syncControls();
    chartEl.classList.add("loading");
    hideTip();
    hover = null;
    labelPos.clear();
    renderSide();
    connect();
  }

  // ---------- Dữ liệu đang hiển thị ----------
  // Khung nhìn hiện tại của dữ liệu đã nhận: lọc ngành (chế độ Nhóm ngành) và cắt đuôi theo thanh kéo.
  function viewOf(d) {
    if (!d) return [];
    const stockView = state.view === "stock";
    if (stockView !== (d.group === "stock")) return []; // dữ liệu của chế độ kia, đang chờ server
    return (d.items || [])
      // Chế độ Cổ phiếu: mã của các ngành đã tích, cộng 5 mã khỏe nhất thị trường (luôn hiện).
      .filter((it) =>
        stockView
          ? state.sectors.includes(sectorOf(it)) && (!prefs.leadersOnly || !!it.leader_rank)
          : !prefs.hidden.has(it.key)
      )
      .map((it) => ({ ...it, points: it.points.slice(-state.tail) }));
  }

  // ---------- Vẽ ----------
  function render(prev) {
    renderSide();
    if (data) renderHeader(prev);
    drawChart(prev);
    drawTable(prev);
    if (pointer) hitTest(pointer.x, pointer.y);
    else highlight(hover);
  }

  const flash = (el, now, before) => {
    if (typeof flashCell === "function" && isNum(now) && isNum(before) && now.toFixed(2) !== before.toFixed(2)) {
      flashCell(el, now > before ? 1 : -1);
    }
  };

  // Màu % phiên như bảng giá: server gửi tone (trần, sàn, tăng, giảm, tham chiếu) cho mã có giá tham chiếu của phiên;
  // không có thì theo dấu của %.
  const toneOf = (it) => it.tone || changeClass(it.change_pct);

  const num2 = (v) =>
    isNum(v) ? v.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "—";
  const fmtDate = (t) => (isNum(t) ? new Date(t * 1000).toLocaleDateString("vi-VN", { timeZone: "UTC" }) : "—");
  const fmtHour = (t) =>
    isNum(t)
      ? new Date(t * 1000).toLocaleString("vi-VN", {
          timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit",
        })
      : "—";

  function span(cls, text) {
    const s = document.createElement("span");
    if (cls) s.className = cls;
    s.textContent = text;
    return s;
  }

  function renderHeader(prev) {
    const d = data;
    const strong = document.createElement("strong");
    strong.textContent = num2(d.benchmark_value);
    if (prev) flash(strong, d.benchmark_value, prev.benchmark_value);
    benchEl.replaceChildren(
      span("muted", d.benchmark + " "),
      strong,
      " ",
      span(changeClass(d.benchmark_change_pct), fmt.pct(d.benchmark_change_pct)),
      span("muted", ` · phiên ${fmtDate(d.session)}${d.live ? " (giá realtime)" : ""}`)
    );

    const f = d.feed;
    let st = "idle";
    let msg;
    if (!f) msg = "Realtime VPS đang tắt";
    else if (f.state === "connected") {
      st = "connected";
      msg = `Realtime VPS · ${f.priced}/${f.symbols} mã có giá`;
    } else if (f.state === "connecting") msg = "Đang kết nối VPS…";
    else if (f.state === "blocked" || f.state === "error") {
      st = "error";
      msg = f.error || "Lỗi kết nối VPS";
    } else msg = "VPS chưa kết nối";
    statusEl.dataset.state = st;
    statusEl.textContent = `${msg} · cập nhật ${new Date(d.computed_at * 1000).toLocaleTimeString("vi-VN")}`;

    const warns = [];
    if (!d.live) warns.push(`Chưa có giá realtime — điểm cuối là phiên ${fmtDate(d.session)} trong kho nến.`);
    if (d.stale_sessions > 0) {
      warns.push(
        `Kho nến thiếu ${d.stale_sessions} phiên trước phiên hiện tại (dữ liệu cuối ${fmtDate(d.db_last)}): ` +
          (d.auto_fill ? "máy chủ tự nạp bù, thường xong trong 10–30 phút" : 'chạy "flask refresh-candles" để cập nhật') +
          ", trong lúc chờ các phiên thiếu dùng lại giá cũ."
      );
    }
    warnEl.textContent = warns.join(" ");
    warnEl.hidden = !warns.length;
  }

  function el(tag, attrs = {}) {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    return n;
  }

  function txt(s, x, y, anchor, cls) {
    const t = el("text", { x, y, "text-anchor": anchor, class: cls });
    t.textContent = s;
    return t;
  }

  // Nửa miền trục quanh 100, làm tròn lên mức "đẹp" để trục không nhảy theo mỗi lần cập nhật giá.
  function niceHalf(v) {
    const steps = [0.5, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50];
    return steps.find((s) => s >= v) || Math.ceil(v / 10) * 10;
  }

  function niceStep(span) {
    const raw = span / 6;
    const p = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / p;
    return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p;
  }

  function ticks(half, step) {
    const out = [];
    for (let i = Math.ceil((100 - half) / step); i * step <= 100 + half + 1e-9; i++) out.push(+(i * step).toFixed(6));
    return out;
  }

  // Kích thước theo độ dày nét: chấm điểm gãy và chấm mới nhất to theo nét để luôn nổi trên đường.
  const sizes = () => {
    const w = prefs.width;
    // head: chiều dài mũi tên (tam giác cân) ở điểm mới nhất.
    return { w, dot: +(w * 0.6 + 1.4).toFixed(2), head: +(2.4 * (w + 3)).toFixed(2) };
  };

  // prev: dữ liệu lần trước của cùng khung nhìn -> các điểm trượt từ vị trí cũ sang vị trí mới.
  function drawChart(prev) {
    cancelAnimationFrame(anim);
    const items = viewOf(data);
    const stock = state.view === "stock";
    lastWidth = Math.floor(chartEl.clientWidth);
    const W = Math.max(320, lastWidth);
    // Biểu đồ to: gần vuông theo bề ngang nhưng không cao quá màn hình.
    const H = Math.round(Math.max(480, Math.min(W * 0.72, 920, window.innerHeight - 70)));
    const m = { top: 12, right: 16, bottom: 40, left: 52 };
    const pw = W - m.left - m.right;
    const ph = H - m.top - m.bottom;

    // Trục co theo các đuôi ĐANG hiện (lọc ngành / đuôi ngắn thì phóng to vùng đó).
    let ex = 0;
    let ey = 0;
    for (const it of items) {
      for (const p of it.points) {
        ex = Math.max(ex, Math.abs(p.x - 100));
        ey = Math.max(ey, Math.abs(p.y - 100));
      }
    }
    const dx = niceHalf(ex * 1.08 || 1);
    const dy = niceHalf(ey * 1.08 || 1);
    const sx = (x) => m.left + ((x - 100 + dx) / (2 * dx)) * pw;
    const sy = (y) => m.top + ((100 + dy - y) / (2 * dy)) * ph;
    const cx = sx(100);
    const cy = sy(100);
    const right = m.left + pw;
    const bottom = m.top + ph;

    const svg = el("svg", {
      width: W,
      height: H,
      viewBox: `0 0 ${W} ${H}`,
      class: "rrg-svg",
      role: "img",
      "aria-label": `RRG ${items.length} ${stock ? "cổ phiếu" : "nhóm ngành"} so với ${data ? data.benchmark : "VNINDEX"}; số liệu ở bảng bên dưới`,
    });
    const { w, dot, head } = sizes();
    svg.style.setProperty("--rrg-w", `${w}px`);

    // Bốn góc phần tư (nền nhạt) + tên góc.
    const quads = el("g");
    quads.append(
      el("rect", { class: "rrg-q rrg-q-improving", x: m.left, y: m.top, width: cx - m.left, height: cy - m.top }),
      el("rect", { class: "rrg-q rrg-q-leading", x: cx, y: m.top, width: right - cx, height: cy - m.top }),
      el("rect", { class: "rrg-q rrg-q-lagging", x: m.left, y: cy, width: cx - m.left, height: bottom - cy }),
      el("rect", { class: "rrg-q rrg-q-weakening", x: cx, y: cy, width: right - cx, height: bottom - cy }),
      txt(QUAD.improving, m.left + 10, m.top + 22, "start", "rrg-qlabel"),
      txt(QUAD.leading, right - 10, m.top + 22, "end", "rrg-qlabel"),
      txt(QUAD.lagging, m.left + 10, bottom - 10, "start", "rrg-qlabel"),
      txt(QUAD.weakening, right - 10, bottom - 10, "end", "rrg-qlabel")
    );

    // Lưới, trục, đường tâm 100.
    const axis = el("g");
    for (const v of ticks(dx, niceStep(2 * dx))) {
      const x = sx(v);
      if (v !== 100) axis.append(el("line", { class: "rrg-grid", x1: x, x2: x, y1: m.top, y2: bottom }));
      axis.append(txt(fmt.num(v, 2), x, bottom + 16, "middle", "rrg-tick"));
    }
    for (const v of ticks(dy, niceStep(2 * dy))) {
      const y = sy(v);
      if (v !== 100) axis.append(el("line", { class: "rrg-grid", x1: m.left, x2: right, y1: y, y2: y }));
      axis.append(txt(fmt.num(v, 2), m.left - 8, y + 4, "end", "rrg-tick"));
    }
    axis.append(
      el("line", { class: "rrg-center", x1: cx, x2: cx, y1: m.top, y2: bottom }),
      el("line", { class: "rrg-center", x1: m.left, x2: right, y1: cy, y2: cy }),
      el("rect", { class: "rrg-frame", x: m.left, y: m.top, width: pw, height: ph }),
      el("ellipse", {
        class: "rrg-neutral-zone", cx, cy,
        rx: Math.max(0, sx(100 + neutralR()) - cx).toFixed(1), ry: Math.max(0, cy - sy(100 + neutralR())).toFixed(1),
      }),
      txt("RS-Ratio →", right, H - 6, "end", "rrg-axis-title")
    );
    const yTitle = txt("RS-Momentum →", 0, 0, "end", "rrg-axis-title");
    yTitle.setAttribute("transform", `translate(14 ${m.top}) rotate(-90)`);
    axis.append(yTitle);

    // Các đuôi (màu của ngành): đoạn cũ nhạt dần; mỗi điểm gãy một chấm có viền màu nền để tách khỏi
    // đường và khỏi đuôi khác; chấm lớn (viền màu nền) cho điểm mới nhất.
    const layer = el("g");
    const labels = el("g");
    geo = [];
    // Mã khỏe nhất vẽ sau cùng để nằm trên các đuôi khác.
    const ordered = [...items].sort((a, b) => isStrong(a) - isStrong(b));
    for (const it of ordered) {
      const color = colorOfItem(it);
      const pts = it.points.map((p) => [sx(p.x), sy(p.y)]);
      const n = pts.length;
      const g = el("g", {
        class: "rrg-item" + (isStrong(it) ? " rrg-strong" : "") + (it.narrow ? " rrg-narrow" : "") + (it.neutral ? " rrg-neutral" : ""),
      });
      g.style.setProperty("--c", color);
      const segs = [];
      const dots = [];
      for (let i = 1; i < n; i++) {
        segs.push(el("path", { class: "rrg-seg", fill: "none", "stroke-opacity": (0.3 + (0.6 * i) / (n - 1)).toFixed(2) }));
      }
      for (let i = 0; i < n - 1; i++) {
        dots.push(el("circle", { class: "rrg-dot", r: dot, "fill-opacity": (0.45 + (0.55 * (i + 1)) / n).toFixed(2) }));
      }
      const headEl = el("path", { class: "rrg-head" });
      g.append(...segs, ...dots, headEl);
      layer.append(g);
      const gi = { it, pts, g, segs, dots, head: headEl, label: null };
      setPts(gi, pts);
      geo.push(gi);
    }

    svg.append(quads, axis, layer, labels);
    if (!items.length) {
      let empty = "Chưa đủ dữ liệu để vẽ";
      if (state.view === "stock" && !state.sectors.length) empty = "Chọn ít nhất một ngành ở danh sách bên phải";
      else if (!data || data.group !== state.view) empty = "Đang tải…";
      else if (state.view === "sector" && (data.items || []).length) empty = "Chọn ít nhất một nhóm ngành ở danh sách bên phải";
      svg.append(txt(empty, (m.left + right) / 2, (m.top + bottom) / 2, "middle", "rrg-qlabel"));
    }
    chartEl.replaceChildren(svg); // phải nằm trong DOM thì getBBox mới đo được nhãn
    placeLabels(labels, { x0: m.left, y0: m.top, x1: right, y1: bottom }, cx, cy);
    if (prev) tween(prev, sx, sy);
  }

  const xy = (p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`;
  const neutralR = () => (data && isNum(data.neutral) ? data.neutral : 0);
  // Nhãn phụ sau góc phần tư: trung tính / dẫn dắt hẹp.
  const flagText = (it) => (it.neutral ? "trung tính" : it.narrow ? "hẹp" : "");
  const breadthText = (it) => (isNum(it.breadth) ? `${it.up}/${it.counted} mã (${it.breadth}%)` : "—");
  // Tỉ trọng: mã = % trong chỉ số ngành; ngành = % vốn hóa các mã trên RRG (ngành càng lớn càng kéo VNINDEX).
  const weightOf = (it) => (state.view === "stock" ? it.weight : it.market_weight);
  const weightText = (it) => (isNum(weightOf(it)) ? `${fmt.num(weightOf(it), 1)}%` : "—");
  // Dòng tiền trong chu kỳ: (GTGD phiên tăng - phiên giảm) / tổng GTGD, và GTGD so với 20 phiên trước chu kỳ.
  const flowText = (it) => (isNum(it.flow_pct) ? `${it.flow_pct > 0 ? "+" : ""}${it.flow_pct}%` : "—");
  const ratioText = (it) => (isNum(it.value_ratio) ? `×${fmt.num(it.value_ratio, 1)}` : "");

  // Điểm điều khiển Bézier của đoạn p1 -> p2 theo spline Catmull-Rom hướng tâm (alpha = 0,5): cong
  // mượt nhưng không vòng xoắn hay vượt quá khi các điểm cách nhau không đều.
  function controls(p0, p1, p2, p3) {
    const dist = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1]);
    const a1 = dist(p0, p1); // = d1^2 với d = khoảng cách^0,5
    const a2 = dist(p1, p2);
    const a3 = dist(p2, p3);
    const d1 = Math.sqrt(a1);
    const d2 = Math.sqrt(a2);
    const d3 = Math.sqrt(a3);
    if (d2 < 1e-6) return [p1, p2];
    const c1 =
      d1 < 1e-6
        ? p1
        : [0, 1].map((i) => (a1 * p2[i] - a2 * p0[i] + (2 * a1 + 3 * d1 * d2 + a2) * p1[i]) / (3 * d1 * (d1 + d2)));
    const c2 =
      d3 < 1e-6
        ? p2
        : [0, 1].map((i) => (a3 * p1[i] - a2 * p3[i] + (2 * a3 + 3 * d3 * d2 + a2) * p2[i]) / (3 * d3 * (d3 + d2)));
    return [c1, c2];
  }

  // Đuôi mượt: mỗi đoạn là một đường cong Bézier bậc ba (đi qua đúng mọi điểm, tiếp tuyến liền mạch
  // ở chỗ nối). Vẫn tách từng đoạn để giữ độ đậm nhạt dần về phía cũ.
  function setPts(gi, pts) {
    const n = pts.length;
    const P = (i) => pts[Math.max(0, Math.min(n - 1, i))];
    gi.segs.forEach((path, k) => {
      const [p0, p1, p2, p3] = [P(k - 1), P(k), P(k + 1), P(k + 2)];
      const [c1, c2] = controls(p0, p1, p2, p3);
      path.setAttribute("d", `M${xy(p1)}C${xy(c1)} ${xy(c2)} ${xy(p2)}`);
    });
    gi.dots.forEach((c, k) => {
      c.setAttribute("cx", pts[k][0]);
      c.setAttribute("cy", pts[k][1]);
    });
    gi.head.setAttribute("d", arrowPath(pts));
  }

  // Mũi tên tam giác cân nhọn tại điểm mới nhất, hướng theo đoạn cuối của đuôi. Đuôi một điểm
  // (không có hướng) thì vẽ chấm tròn.
  function arrowPath(pts) {
    const L = sizes().head;
    const [hx, hy] = pts[pts.length - 1];
    let dx = 0;
    let dy = 0;
    for (let i = pts.length - 2; i >= 0 && Math.hypot(dx, dy) < 0.5; i--) {
      dx = hx - pts[i][0];
      dy = hy - pts[i][1];
    }
    const len = Math.hypot(dx, dy);
    if (len < 0.5) {
      const r = L / 3;
      return `M${hx - r},${hy}a${r},${r} 0 1,0 ${2 * r},0a${r},${r} 0 1,0 ${-2 * r},0Z`;
    }
    const ux = dx / len;
    const uy = dy / len;
    const half = L * 0.36; // nửa đáy: tam giác cân nhọn (góc đỉnh ~40°)
    const tip = [hx + ux * L * 0.45, hy + uy * L * 0.45];
    const bx = hx - ux * L * 0.55;
    const by = hy - uy * L * 0.55;
    return `M${xy(tip)}L${xy([bx - uy * half, by + ux * half])}L${xy([bx + uy * half, by - ux * half])}Z`;
  }

  // Trượt mỗi đuôi từ toạ độ lần trước (đổi sang thang trục mới) tới toạ độ mới. Đuôi đã sang phiên
  // mới (dãy thời gian khác) hoặc mới xuất hiện thì vẽ thẳng, không trượt.
  function tween(prev, sx, sy) {
    const before = new Map(viewOf(prev).map((it) => [it.key, it.points]));
    const moves = [];
    for (const gi of geo) {
      const old = before.get(gi.it.key);
      const pts = gi.it.points;
      if (!old || old.length !== pts.length || old.some((p, i) => p.time !== pts[i].time)) continue;
      const from = old.map((p) => [sx(p.x), sy(p.y)]);
      if (from.every((p, i) => Math.abs(p[0] - gi.pts[i][0]) < 0.3 && Math.abs(p[1] - gi.pts[i][1]) < 0.3)) continue;
      moves.push({ gi, from, to: gi.pts });
      setPts(gi, from);
    }
    if (!moves.length || matchMedia("(prefers-reduced-motion: reduce)").matches) {
      for (const mv of moves) setPts(mv.gi, mv.to);
      return;
    }
    const t0 = performance.now();
    const step = (now) => {
      const k = Math.min(1, (now - t0) / TWEEN);
      const e = 1 - Math.pow(1 - k, 3); // chậm dần
      for (const mv of moves) {
        setPts(mv.gi, mv.to.map((p, i) => [mv.from[i][0] + (p[0] - mv.from[i][0]) * e, mv.from[i][1] + (p[1] - mv.from[i][1]) * e]));
      }
      if (k < 1) anim = requestAnimationFrame(step);
    };
    anim = requestAnimationFrame(step);
  }

  const overlap = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];

  // Nhãn tên đặt cạnh chấm mới nhất: thử phải → trái → trên → dưới; đụng nhãn/chấm khác thì ẩn
  // (rê chuột vẫn hiện, tooltip và bảng vẫn có tên). Đuôi xa tâm được đặt nhãn trước.
  function placeLabels(layer, box, cx, cy) {
    const r = sizes().head * 0.5 + 1;
    const gap = r + 4;
    const heads = geo.map(({ pts }) => pts[pts.length - 1]);
    const taken = heads.map(([x, y]) => [x - r, y - r, x + r, y + r]);
    const order = [...geo].sort((a, b) => {
      const [ax, ay] = a.pts[a.pts.length - 1];
      const [bx, by] = b.pts[b.pts.length - 1];
      return Math.hypot(bx - cx, by - cy) - Math.hypot(ax - cx, ay - cy);
    });
    for (const gi of order) {
      const [hx, hy] = gi.pts[gi.pts.length - 1];
      const cls = "rrg-label" + (isStrong(gi.it) ? " rrg-label-strong" : "") + (state.view === "stock" && gi.it.pillar ? " rrg-label-pillar" : "");
      const t = txt(gi.it.name, hx + gap, hy + 4, "start", cls);
      layer.append(t);
      gi.label = t;
      const { width: w, height: h } = t.getBBox();
      const cands = [
        [hx + gap, hy + 4, "start"],
        [hx - gap, hy + 4, "end"],
        [hx, hy - gap - 1, "middle"],
        [hx, hy + gap + 9, "middle"],
      ];
      // Thử vị trí lần trước đầu tiên, để nhãn không nhảy qua lại mỗi giây khi điểm chỉ nhích nhẹ.
      const pref = labelPos.get(gi.it.key);
      const tryOrder = pref == null ? [0, 1, 2, 3] : [pref, ...[0, 1, 2, 3].filter((i) => i !== pref)];
      let placed = false;
      for (const ci of tryOrder) {
        const [x, y, anchor] = cands[ci];
        const x0 = anchor === "start" ? x : anchor === "end" ? x - w : x - w / 2;
        const rect = [x0 - 2, y - h + 3, x0 + w + 2, y + 3];
        if (rect[0] < box.x0 || rect[2] > box.x1 || rect[1] < box.y0 || rect[3] > box.y1) continue;
        if (taken.some((o) => overlap(o, rect))) continue;
        t.setAttribute("x", x);
        t.setAttribute("y", y);
        t.setAttribute("text-anchor", anchor);
        taken.push(rect);
        labelPos.set(gi.it.key, ci);
        placed = true;
        break;
      }
      if (!placed) {
        t.classList.add("rrg-label-hidden");
        labelPos.delete(gi.it.key);
      }
    }
  }

  function drawTable(prev) {
    const stock = state.view === "stock";
    document.getElementById("rrg-col-name").textContent = stock ? "Mã" : "Nhóm ngành";
    const hint = document.getElementById("rrg-hint");
    if (hint) {
      hint.textContent = stock
        ? "Bấm vào một mã để mở trang chi tiết; chọn “Nhóm ngành” để quay lại."
        : "Bấm vào một ngành để xem cổ phiếu trong ngành.";
    }
    const wcol = document.getElementById("rrg-col-weight");
    wcol.title = stock
      ? "Tỉ trọng của mã trong chỉ số ngành (theo vốn hóa, một mã tối đa 35%): mã lớn kéo ngành và VNINDEX nhiều hơn"
      : "Tỉ trọng vốn hóa của ngành trong các mã trên RRG: ngành càng lớn càng ảnh hưởng VNINDEX";
    const extra = document.getElementById("rrg-col-extra");
    extra.textContent = stock ? "Ngành · Công ty" : "Độ rộng";
    extra.title = stock ? "" : "Số mã trong nhóm vượt VNINDEX trong chu kỳ / số mã tính";
    extra.classList.toggle("num", !stock);

    const lastOf = (it) => it.points[it.points.length - 1];
    const items = viewOf(data).sort(
      (a, b) => QUAD_ORDER.indexOf(a.quadrant) - QUAD_ORDER.indexOf(b.quadrant) || lastOf(b).x - lastOf(a).x
    );
    if (!items.length) {
      rowsEl.innerHTML = `<tr><td colspan="8" class="empty">Không có dữ liệu</td></tr>`;
      return;
    }
    const focused = rowsEl.contains(document.activeElement) ? document.activeElement.closest("tr[data-key]") : null;
    const focusKey = focused && focused.dataset.key;
    rowsEl.innerHTML = items
      .map((it) => {
        const p = lastOf(it);
        const sw = `<span class="rrg-color" style="background:${colorOfItem(it)}" aria-hidden="true"></span>`;
        const badge =
          (isStrong(it)
            ? ` <span class="rrg-topbadge" title="Leader thứ ${it.leader_rank} của ngành ${esc(it.sector_name || it.sector || "")}">Leader ${it.leader_rank}</span>`
            : "") +
          (stock && it.pillar
            ? ` <span class="rrg-pillar" title="Một trong các mã vốn hóa lớn nhất, cộng lại chiếm một nửa chỉ số ngành">Trụ ngành</span>`
            : "");
        const name = stock
          ? `${sw}<a class="sym-link" href="/symbol/${encodeURIComponent(it.ticker)}">${esc(it.name)}</a>${badge}`
          : `${sw}<span class="sym">${esc(it.name)}</span>`;
        const extraCell = stock
          ? `<td class="desc ellipsis"><span class="${changeClass(it.vs_sector_pct)}" title="Vượt/kém chỉ số ngành trong chu kỳ">${isNum(it.vs_sector_pct) ? fmt.pct(it.vs_sector_pct) + " vs ngành" : ""}</span> ${esc(it.sector_name || it.sector || "")} · ${esc(it.title)}</td>`
          : `<td class="num" title="Đóng góp nhiều nhất: ${esc(it.lead || "—")}${isNum(it.lead_share) ? ` (${it.lead_share}%)` : ""}">${esc(breadthText(it))}</td>`;
        const flag = flagText(it) ? `<span class="rrg-flag">(${flagText(it)})</span>` : "";
        return `<tr tabindex="0" data-key="${esc(it.key)}">
          <td>${name}</td>
          <td><span class="rrg-sw rrg-sw-${esc(it.quadrant)}"></span>${esc(QUAD[it.quadrant])}${flag}</td>
          <td class="num" data-f="x">${num2(p.x)}</td>
          <td class="num" data-f="y">${num2(p.y)}</td>
          <td class="num ${toneOf(it)}" data-f="pct">${fmt.pct(it.change_pct)}</td>
          <td class="num" title="${stock && isNum(it.market_weight) ? `${fmt.num(it.market_weight, 2)}% vốn hóa thị trường` : ""}">${weightText(it)}</td>
          <td class="num" title="Giá trị khớp ${esc(ratioText(it) || "—")} so với 20 phiên trước chu kỳ"><span class="${changeClass(it.flow_pct)}">${flowText(it)}</span> <span class="muted">${ratioText(it)}</span></td>
          ${extraCell}
        </tr>`;
      })
      .join("");
    // Bảng được dựng lại mỗi lần cập nhật: trả lại tiêu điểm bàn phím, nháy ô đổi giá trị.
    if (focusKey) {
      const tr = [...rowsEl.children].find((r) => r.dataset.key === focusKey);
      if (tr) tr.focus({ preventScroll: true });
    }
    if (!prev) return;
    const before = new Map((prev.items || []).map((it) => [it.key, it]));
    const now = new Map(items.map((it) => [it.key, it]));
    for (const tr of rowsEl.children) {
      const it = now.get(tr.dataset.key);
      const old = before.get(tr.dataset.key);
      if (!it || !old) continue;
      const p = lastOf(it);
      const q = old.points[old.points.length - 1];
      flash(tr.querySelector('[data-f="x"]'), p.x, q.x);
      flash(tr.querySelector('[data-f="y"]'), p.y, q.y);
      flash(tr.querySelector('[data-f="pct"]'), it.change_pct, old.change_pct);
    }
  }

  // ---------- Tương tác ----------
  // target: {key} làm nổi một đuôi, {sector} làm nổi mọi đuôi của một ngành, null = bỏ.
  function highlight(target) {
    hover = target || null;
    const match = (it) => !!hover && (hover.key ? it.key === hover.key : sectorOf(it) === hover.sector);
    let any = false;
    for (const gi of geo) {
      const on = match(gi.it);
      any = any || on;
      gi.g.classList.toggle("hl", on);
      if (gi.label) gi.label.classList.toggle("hl", on);
      if (on && gi.g.nextSibling) gi.g.parentNode.appendChild(gi.g); // đưa lên trên cùng
    }
    chartEl.classList.toggle("has-hl", any);
    const keys = new Set(geo.filter((gi) => match(gi.it)).map((gi) => gi.it.key));
    for (const tr of rowsEl.children) tr.classList.toggle("hl", keys.has(tr.dataset.key));
    for (const li of listEl.children) {
      li.classList.toggle("hl", !!hover && (hover.sector ? li.dataset.key === hover.sector : geo.some((gi) => match(gi.it) && sectorOf(gi.it) === li.dataset.key)));
    }
    chartEl.style.cursor = hover && hover.key ? "pointer" : "";
  }

  function hitTest(x, y) {
    let best = null;
    let bd = HIT * HIT;
    for (const gi of geo) {
      gi.pts.forEach(([px, py], i) => {
        let d = (px - x) ** 2 + (py - y) ** 2;
        if (i === gi.pts.length - 1) d *= 0.6; // ưu tiên điểm mới nhất khi chồng lên điểm cũ
        if (d < bd) {
          bd = d;
          best = { gi, i };
        }
      });
    }
    if (best) {
      highlight({ key: best.gi.it.key });
      showTip(best.gi, best.i);
    } else {
      highlight(null);
      hideTip();
    }
  }

  function quadOf(x, y) {
    if (x >= 100) return y >= 100 ? "leading" : "weakening";
    return y >= 100 ? "improving" : "lagging";
  }

  function line(...parts) {
    const div = document.createElement("div");
    div.append(...parts);
    return div;
  }

  function strongText(s) {
    const b = document.createElement("strong");
    b.textContent = s;
    return b;
  }

  function showTip(gi, i) {
    const it = gi.it;
    const p = it.points[i];
    const n = it.points.length;
    const head = i === n - 1;
    const q = head ? it.quadrant : quadOf(p.x, p.y);
    const title = document.createElement("div");
    title.className = "tip-title";
    const sw = span("rrg-color", "");
    sw.style.background = colorOfItem(it);
    title.append(sw, it.name);
    const sub = it.title
      ? `${it.sector_name ? it.sector_name + " · " : ""}${it.title}`
      : it.members ? `${it.members} mã đủ thanh khoản` : "";
    const when =
      data.point_tf === "H" ? `Lúc ${fmtHour(p.time)}` : data.tf === "W" ? `Tuần đến ${fmtDate(p.time)}` : `Phiên ${fmtDate(p.time)}`;
    const where = head ? (data.live ? " · giá realtime" : "") : ` · điểm ${i + 1}/${n} trên đuôi`;
    const parts = [
      title,
      sub ? line(span("muted", sub)) : null,
      isStrong(it) ? line(span("rrg-topbadge", `Leader ${it.leader_rank}`), span("muted", ` của ngành ${it.sector_name || it.sector}`)) : null,
      it.pillar
        ? line(span("rrg-pillar", "Trụ ngành"), span("muted", " — nhóm mã vốn hóa lớn nhất, chiếm một nửa chỉ số ngành"))
        : null,
      head && isNum(it.vs_sector_pct)
        ? line(span(changeClass(it.vs_sector_pct), fmt.pct(it.vs_sector_pct)), span("muted", " so với chỉ số ngành trong chu kỳ"))
        : null,
      line(span(`rrg-sw rrg-sw-${q}`, ""), QUAD[q], head && flagText(it) ? span("muted", ` (${flagText(it)})`) : ""),
      head && isNum(it.breadth)
        ? line(strongText(breadthText(it)), span("muted", " vượt VNINDEX trong chu kỳ"))
        : null,
      head && it.lead
        ? line(span("muted", "Đóng góp nhiều nhất: "), strongText(it.lead), span("muted", isNum(it.lead_share) ? ` (${it.lead_share}%)` : ""))
        : null,
      head && isNum(it.weight)
        ? line(strongText(`${fmt.num(it.weight, 1)}%`), span("muted", " chỉ số ngành · "),
            strongText(`${fmt.num(it.market_weight, 2)}%`), span("muted", " vốn hóa thị trường"))
        : head && isNum(it.market_weight)
          ? line(strongText(`${fmt.num(it.market_weight, 1)}%`), span("muted", " vốn hóa thị trường (các mã trên RRG)"))
          : null,
      head && isNum(it.flow_pct)
        ? line(span("muted", "Dòng tiền "), span(changeClass(it.flow_pct), flowText(it)),
            span("muted", " · giá trị khớp "), strongText(ratioText(it)), span("muted", " so với 20 phiên trước"))
        : null,
      line(strongText(num2(p.x)), span("muted", " RS-Ratio")),
      line(strongText(num2(p.y)), span("muted", " RS-Momentum")),
      head ? line(span(toneOf(it), fmt.pct(it.change_pct)), span("muted", " phiên này")) : null,
      line(span("muted", when + where)),
    ].filter(Boolean);
    tipEl.replaceChildren(...parts);
    tipEl.hidden = false;

    const [px, py] = gi.pts[i];
    const ox = chartEl.offsetLeft;
    const oy = chartEl.offsetTop;
    const tw = tipEl.offsetWidth;
    const th = tipEl.offsetHeight;
    let left = ox + px + 14;
    let top = oy + py + 14;
    if (left + tw > ox + chartEl.clientWidth) left = ox + px - tw - 14;
    if (top + th > oy + chartEl.clientHeight) top = oy + py - th - 14;
    tipEl.style.left = `${Math.max(0, left)}px`;
    tipEl.style.top = `${Math.max(0, top)}px`;
  }

  function hideTip() {
    tipEl.hidden = true;
  }

  function activate(key) {
    const it = viewOf(data).find((x) => x.key === key);
    if (!it) return;
    if (state.view === "sector") {
      state.view = "stock"; // xem các cổ phiếu trong ngành
      state.sectors = [it.key];
      pointer = null;
      reload(true);
    } else if (it.ticker) {
      location.href = `/symbol/${encodeURIComponent(it.ticker)}`;
    }
  }

  function localPoint(e) {
    const svg = chartEl.querySelector("svg");
    if (!svg) return null;
    const r = svg.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  }

  chartEl.addEventListener("pointermove", (e) => {
    pointer = localPoint(e);
    if (pointer) hitTest(pointer.x, pointer.y);
  });
  chartEl.addEventListener("pointerleave", () => {
    pointer = null;
    highlight(null);
    hideTip();
  });
  chartEl.addEventListener("click", (e) => {
    const p = localPoint(e);
    if (p) hitTest(p.x, p.y);
    if (hover && hover.key) activate(hover.key);
  });

  const rowOf = (e) => e.target.closest("tr[data-key]");
  rowsEl.addEventListener("mouseover", (e) => {
    const tr = rowOf(e);
    if (tr) highlight({ key: tr.dataset.key });
  });
  rowsEl.addEventListener("mouseleave", () => highlight(null));
  rowsEl.addEventListener("focusin", (e) => {
    const tr = rowOf(e);
    if (tr) highlight({ key: tr.dataset.key });
  });
  rowsEl.addEventListener("focusout", () => highlight(null));
  rowsEl.addEventListener("click", (e) => {
    const tr = rowOf(e);
    if (tr && !e.target.closest("a")) activate(tr.dataset.key);
  });
  rowsEl.addEventListener("keydown", (e) => {
    const tr = rowOf(e);
    if (tr && e.key === "Enter" && !e.target.closest("a")) activate(tr.dataset.key);
  });

  // ---------- Lọc nhóm ngành ----------
  // Chế độ Nhóm ngành: lọc ngay trên dữ liệu đã có. Chế độ Cổ phiếu: chờ tích xong rồi hỏi server.
  function setPicked(keys, push) {
    if (state.view === "sector") {
      const all = sideSectors().map((s) => s.key);
      prefs.hidden = new Set(all.filter((k) => !keys.includes(k)));
      savePrefs();
      renderSide();
      redraw();
      return;
    }
    state.sectors = keys;
    renderSide();
    redraw(); // ngành vừa bỏ tích biến mất ngay; ngành mới tích hiện khi server trả về
    clearTimeout(pickTimer);
    pickTimer = setTimeout(() => reload(push), PICK_DELAY);
  }

  listEl.addEventListener("change", (e) => {
    const box = e.target.closest("input[type=checkbox]");
    if (!box) return;
    const order = sideSectors().map((s) => s.key);
    const picked = order.filter((k) => (k === box.value ? box.checked : isPicked(k)));
    setPicked(picked, false);
  });
  listEl.addEventListener("mouseover", (e) => {
    const li = e.target.closest("li[data-key]");
    if (li) highlight({ sector: li.dataset.key });
  });
  listEl.addEventListener("mouseleave", () => highlight(null));
  listEl.addEventListener("focusin", (e) => {
    const li = e.target.closest("li[data-key]");
    if (li) highlight({ sector: li.dataset.key });
  });
  listEl.addEventListener("focusout", () => highlight(null));
  document.getElementById("rrg-all").addEventListener("click", () => setPicked(sideSectors().map((s) => s.key), false));
  document.getElementById("rrg-none").addEventListener("click", () => setPicked([], false));

  // ---------- Điều khiển ----------
  // Vẽ lại từ dữ liệu đã có (đổi đuôi, độ dày nét, lọc ngành): không hỏi lại server.
  function redraw() {
    if (!data) return;
    hideTip();
    labelPos.clear();
    drawChart(null);
    drawTable(null);
    highlight(hover);
  }

  viewChips.addEventListener("click", (e) => {
    const b = e.target.closest("[data-view]");
    if (!b || b.dataset.view === state.view) return;
    state.view = b.dataset.view;
    if (state.view === "stock" && !state.sectors.length) {
      // Lần đầu sang Cổ phiếu: lấy ngành đầu tiên đang hiện ở chế độ Nhóm ngành.
      const first = sideSectors().find((s) => !prefs.hidden.has(s.key));
      if (first) state.sectors = [first.key];
    }
    reload(true);
  });
  periodSel.addEventListener("change", () => {
    state.period = periodSel.value;
    reload(false);
  });
  tailIn.addEventListener("input", () => {
    state.tail = Number(tailIn.value);
    tailOut.textContent = tailText();
    redraw();
  });
  tailIn.addEventListener("change", () => writeUrl(false));
  widthBox.addEventListener("click", (e) => {
    const b = e.target.closest("[data-w]");
    if (!b) return;
    prefs.width = Number(b.dataset.w);
    savePrefs();
    syncControls();
    redraw();
  });
  window.addEventListener("popstate", () => {
    Object.assign(state, readUrl());
    syncControls();
    chartEl.classList.add("loading");
    labelPos.clear();
    renderSide();
    connect();
  });
  // Tab ẩn: đóng luồng; hiện lại: mở lại (nhận ngay bản mới nhất).
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) disconnect();
    else connect();
  });
  window.addEventListener("pagehide", disconnect);

  new ResizeObserver(() => {
    const w = Math.floor(chartEl.clientWidth);
    if (!data || w === lastWidth) return;
    lastWidth = w;
    requestAnimationFrame(() => {
      drawChart();
      highlight(hover);
    });
  }).observe(chartEl);

  syncControls();
  renderSide();
  connect();
})();
