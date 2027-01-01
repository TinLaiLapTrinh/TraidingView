/* Bảng điện: phần tính thuần (không đụng trang), test bằng Node ở tests/js/board.test.js.
 * Dòng là object theo `fields` của /api/board (services/board.py): giá đồng (phái sinh: điểm), khối lượng cổ phiếu. */
const BoardCore = (() => {
  const isNumber = (v) => typeof v === "number" && Number.isFinite(v);

  const toRow = (fields, values) => Object.fromEntries(fields.map((f, i) => [f, values[i]]));

  /* Màu một mức giá theo trần, sàn, tham chiếu: trần tím, sàn xanh lơ, tăng xanh, giảm đỏ, đứng giá vàng. Lệnh ATO/ATC là chữ nên không màu. */
  function tone(price, r) {
    if (!isNumber(price) || !isNumber(r.ref)) return "";
    if (isNumber(r.ceiling) && price >= r.ceiling) return "ceil";
    if (isNumber(r.floor) && price <= r.floor) return "floor";
    return price > r.ref ? "up" : price < r.ref ? "down" : "flat";
  }

  /* Chữ của ô giá. unit "k": nghìn đồng, 2 số lẻ như bảng công ty chứng khoán (18,95); "d": đồng (18.950). Phái sinh luôn theo điểm. */
  function priceText(v, r, unit, signed = false) {
    if (typeof v === "string") return v;
    if (!isNumber(v)) return "";
    const sign = signed && v > 0 ? "+" : "";
    if (r.kind === "future") return sign + v.toLocaleString("vi-VN", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
    if (unit === "d") return sign + Math.round(v).toLocaleString("vi-VN");
    return sign + (v / 1000).toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 3 });
  }

  const plain = (s) => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/gi, "d").toLowerCase();

  /* Lọc theo mã (chứa chữ gõ) hoặc tên (không cần dấu), sắp xếp, rồi đưa mã ghim lên đầu theo thứ tự ghim.
     Ô trống luôn xếp cuối dù tăng hay giảm; bằng nhau thì giữ thứ tự của nguồn. Không chọn cột thì giữ thứ tự nguồn. */
  function arrange(rows, { q = "", sort = null, order = "desc", pins = [] } = {}) {
    const typed = plain(q.trim());
    let out = typed ? rows.filter((r) => plain(r.symbol).includes(typed) || plain(r.name).includes(typed)) : [...rows];
    if (sort) {
      const dir = order === "asc" ? 1 : -1;
      const empty = (v) => v == null || v === "";
      out.sort((a, b) => {
        const x = a[sort], y = b[sort];
        if (empty(x) || empty(y)) return empty(x) - empty(y);
        if (typeof x === "string" || typeof y === "string") return dir * String(x).localeCompare(String(y), "vi");
        return dir * (x - y);
      });
    }
    if (pins.length) {
      const at = new Map(pins.map((t, i) => [t, i]));
      const top = out.filter((r) => at.has(r.ticker)).sort((a, b) => at.get(a.ticker) - at.get(b.ticker));
      out = [...top, ...out.filter((r) => !at.has(r.ticker))];
    }
    return out;
  }

  /* Bấm tên cột: giảm dần, tăng dần, rồi về thứ tự ban đầu (cột chữ: tăng dần trước). Nút + và −: bấm lại nút đang bật thì bỏ sắp xếp. */
  function nextSort(state, key, text = false) {
    const first = text ? "asc" : "desc", second = text ? "desc" : "asc";
    if (state.sort !== key) return { sort: key, order: first };
    return state.order === first ? { sort: key, order: second } : { sort: null, order: "desc" };
  }
  const gainSort = (state, order) => (state.sort === "pct" && state.order === order ? { sort: null, order: "desc" } : { sort: "pct", order });

  /* Lệnh khớp DNSE đè lên dòng của bảng. Chỉ nhận khi tổng khối lượng của nó không nhỏ hơn: bảng SSI hỏi 3 giây một lần, hai nguồn
     về lệch nhau thì lấy bên mới hơn. change = null là tham chiếu đã của phiên sau (xem dnse.build_quote): bỏ qua. */
  function withQuote(row, q) {
    if (row.expected) return row; // ATO, ATC: bảng đang hiện giá dự kiến khớp, giá khớp gần nhất cũ hơn
    if (!q || q.change == null || !isNumber(q.price) || !isNumber(q.volume) || q.volume < (row.volume || 0) || q.ref !== row.ref) return row;
    const out = { ...row, price: q.price, change: q.change, pct: q.change_pct, volume: q.volume };
    for (const k of ["high", "low", "value"]) if (isNumber(q[k])) out[k] = q[k];
    return out;
  }

  /* Bề ngang cột cho vừa khung: thử từ cỡ chữ to, lề rộng tới nhỏ nhất; vẫn không vừa thì bỏ dần các cột ít cần (drop: tên phần, bỏ trước
     đứng trước). cols: [{part, head, text}], head và text là bề ngang chữ ở cỡ 1px; lead: bề ngang cột mã (px) theo cỡ chữ.
     -> {font, pad, widths: [px của từng cột còn lại], dropped: [phần đã bỏ]}; fit = false thì giữ cỡ lớn nhất, bảng cuộn ngang. */
  const SIZES = [[13, 7], [13, 5], [12.5, 5], [12, 5], [12, 4], [11.5, 4], [11, 3]];
  function fitColumns(cols, width, lead, drop, fit = true) {
    const dropped = [];
    for (;;) {
      const left = cols.filter((c) => !dropped.includes(c.part));
      for (const [font, pad] of fit ? SIZES : SIZES.slice(0, 1)) {
        const widths = left.map((c) => Math.ceil(Math.max(c.text * font, c.head * (font - 1)) + (c.extra || 0) + 2 * pad + 1));
        if (!fit || widths.reduce((a, b) => a + b, lead(font)) <= width) return { font, pad, widths, dropped };
      }
      const next = drop.find((p) => left.some((c) => c.part === p));
      if (!next) { // khung quá hẹp: thôi, cho cuộn ngang
        const [font, pad] = SIZES[SIZES.length - 1];
        return { font, pad, widths: left.map((c) => Math.ceil(Math.max(c.text * font, c.head * (font - 1)) + (c.extra || 0) + 2 * pad + 1)), dropped };
      }
      dropped.push(next);
    }
  }

  /* Các dòng cần vẽ của bảng cuộn: [đầu, cuối) kèm vài dòng đệm. Cả sàn có hơn 700 dòng, vẽ hết thì mỗi lần cập nhật đều khựng. */
  function windowOf(scrollTop, height, rowHeight, total, buffer = 8) {
    const visible = Math.ceil(height / rowHeight);
    const from = Math.max(0, Math.min(Math.floor(scrollTop / rowHeight) - buffer, total - visible - 2 * buffer));
    return [from, Math.min(total, from + visible + 2 * buffer)];
  }

  /* Phút giao dịch kể từ 9:00 (giờ Việt Nam), bỏ giờ nghỉ trưa 11:30–13:00: trục ngang của đồ thị chỉ số. t: unix giây. */
  const DAY_MINUTES = 270;
  function tradingMinute(t) {
    const m = ((t + 7 * 3600) % 86400) / 60 - 540;
    return Math.max(0, Math.min(DAY_MINUTES, m <= 150 ? m : Math.max(150, m - 90)));
  }

  return { DAY_MINUTES, tradingMinute, toRow, tone, priceText, arrange, nextSort, gainSort, withQuote, windowOf, fitColumns };
})();

if (typeof module !== "undefined") module.exports = BoardCore;
