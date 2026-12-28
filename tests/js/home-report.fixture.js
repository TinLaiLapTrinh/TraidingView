/* Số thật phiên 25/12/2026 (rút gọn) cho test ảnh bản tin "BẢN TIN VNINDEX TRONG NGÀY": nến 5 phút, các sàn, mã tác động, ngành,
 * khối ngoại, Basis, tâm lý, tin. Bản đồ và danh sách khối ngoại rút gọn còn vài mã (giá, % thật của phiên). */
const t = (iso) => Date.parse(iso) / 1000;
const LAST = ["2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25"].map(t);
const at = (d, h, m = 0) => LAST[d] + (h - 7) * 3600 + m * 60;
const bar = (time, open, high, low, close, volume = 1e7) => ({ time, open, high, low, close, volume });
const today = [bar(at(4, 9), 1560.94, 1560.94, 1540, 1560.94, 0), bar(at(4, 9, 15), 1571, 1577.5, 1570, 1577), ...[1572, 1570, 1568, 1569, 1567, 1565, 1562, 1561].map((c, i) => bar(at(4, 9, 30 + i * 15), c, c + 1, c - 1, c)),
  bar(at(4, 13), 1557.2, 1561.4, 1556.44, 1560.4), bar(at(4, 13, 30), 1572, 1578, 1571, 1577.6), bar(at(4, 13, 55), 1582.5, 1583.95, 1581.8, 1582.6), bar(at(4, 14), 1582.2, 1582.9, 1579.9, 1580.2), bar(at(4, 14, 25), 1575.4, 1576.5, 1574.4, 1574.4), bar(at(4, 14, 45), 1573.7, 1573.7, 1573.1, 1573.14)];
const days5 = [[1647.97, 1606.57], [1623.32, 1593.94], [1619.31, 1597.58], [1597.47, 1566.08]].flatMap(([h, l], d) => [bar(at(d, 10), (h + l) / 2, h, l, h), bar(at(d, 14), h, h, l, l)])
  // Phiên 24/12 thêm 16 nến 9h15–10h30 giá giữa vùng (không đổi đỉnh, đáy): cả phiên 1,8e8 cp, phiên 25/12 1,5e8 cp -> KL −16,7%.
  .concat(Array.from({ length: 16 }, (_, i) => bar(at(3, 9, 15 + i * 5), 1580, 1580, 1580, 1580)))
  .concat(today);

const story = {
  session: "2026-12-25", live: false, time: "15:12", price: 1573.14, headline: "VN-Index tăng 2,0 điểm (+0,13%), 180 mã tăng so với 146 mã giảm",
  kpis: [{ label: "VN-Index", value: "1.573,14", note: "+2,03 điểm (+0,13%)", tone: "up" }, { label: "Khớp lệnh HOSE", value: "9.126 tỷ", note: "−12% so với 10.426 tỷ phiên trước", tone: "" }],
  cards: [{ title: "Khối ngoại bán ròng lớn", value: "−490 tỷ", text: "Bằng khoảng 5% giá trị khớp lệnh HOSE.", tone: "down" }], not_because: [], counter: "",
  outlook: { a: 1556.44, a_from: "đáy 20 phiên, ngày 25/12", c: 1643.57, c_from: "trung bình 20 phiên (MA20)", ma20: 1643.57, price: 1573.14, scenarios: [], signals: [{ if: "đóng cửa dưới 1.556,44", then: "x" }, { if: "chỉ số hồi mà khớp lệnh HOSE dưới 8.730 tỷ (bình quân 20 phiên)", then: "y" }] },
};
const market = { rows: [
  { code: "VNINDEX", name: "VN-Index", date: "2026-12-25", close: 1573.14, change: 2.03, pct: 0.129, high: 1583.95, low: 1556.44, match: 9126.2e9, deal: 1520.4e9, up: 180, down: 146, flat: 49, ceil: 9, floor: 4, foreign: -490.1e9 },
  { code: "VN30", name: "VN30", date: "2026-12-25", close: 1667.97, change: 2.31, pct: 0.139, high: 1676.2, low: 1650.1, match: 4810.5e9, deal: 900e9, up: 14, down: 13, flat: 3, ceil: null, floor: null, foreign: null },
  { code: "UPCOM", name: "UPCoM-Index", date: "2026-12-25", close: 119.49, change: -0.72, pct: -0.599, high: 120.3, low: 119.2, match: 301.2e9, deal: 50e9, up: 120, down: 160, flat: 70, ceil: 12, floor: 9, foreign: 22e9 },
] };
const im = (symbol, pct, points) => ({ symbol, pct, points });
const it = (symbol, cap, pct, tone = pct > 0 ? "up" : pct < 0 ? "down" : "flat") => ({ symbol, cap, pct, tone, match: 1e10, price: 10000 });
const sec = (group, pct, share, foreign) => ({ group, pct, share, foreign, share_change: null });
const net = (symbol, pct, value) => ({ symbol, pct, value, kind: "net", price: 10000, tone: pct > 0 ? "up" : "down" });
const board = {
  // Tổng ước tính +2,31 điểm, chỉ số +2,03: server đã chia phần lệch cho các mã (fitted) nên Tăng + Giảm = +2,03.
  impact: { up: [im("VIC", 0.34, 1.269), im("CTG", 2.16, 0.982), im("VHM", 1, 0.856)], down: [im("VPL", -3.8, -1.341), im("TCB", -2.4, -0.963), im("MCH", -2.48, -0.789)],
    total_up: 8.94, total_down: -6.91, vin: 0.78, ex_vin: 1.25, estimate: 2.31, actual: 2.03, gap: 0.28, gap_ok: true, fitted: true },
  map: [{ group: "Họ Vin", items: [it("VIC", 9.1e14, 0.34), it("VHM", 2.1e14, 1), it("VPL", 1.5e14, -3.8)] },
    { group: "Ngân hàng", items: [it("VCB", 3.7e14, -0.23), it("CTG", 2.2e14, 2.16), it("BID", 1.6e14, -0.22), it("TCB", 1.3e14, -2.4)] },
    { group: "Thực phẩm & Đồ uống", items: [it("VNM", 1.3e14, 0.5), it("MCH", 1.2e14, -2.48), it("SAB", 0.6e14, 6.97, "ceil")] }],
  lists: [{ key: "fbuy", items: [net("VIC", 0.34, 37e9), net("CTG", 2.16, 25.4e9), net("HPG", 0.27, 12e9)] }, { key: "fsell", items: [net("FPT", 3.46, -120.2e9), net("VPB", -1.64, -95e9)] }],
  // 11 ngành: Vận tải biển chiếm 0,6% giá trị khớp nên không vào bảng.
  sectors: [sec("Công nghệ & Viễn thông", 3.5, 5.1, -118e9), sec("Thép", 1.2, 4.1, 10e9), sec("Dầu khí", 0.8, 3, 2e9), sec("Bán lẻ", 0.4, 2.5, -4e9), sec("Họ Vin", 0.17, 6.44, 45e9),
    sec("Ngân hàng", 0.15, 31.34, -50e9), sec("Chứng khoán", -0.35, 15.22, -30e9), sec("Xây dựng", -0.7, 1.3, -0.6e9), sec("Thực phẩm & Đồ uống", -0.9, 3.5, 15e9), sec("BĐS_TM", -1.3, 9, -11e9),
    sec("Vận tải biển", 2.5, 0.6, 0.7e9)],
};
const depth = {
  drawdown: { pool: 50, call_drop: 16.7, force_drop: 28.6, call: [42, 41], force: [31, 31], items: [] }, breadth: { count: 412, ma20: 20.9, ma50: 17.6, ma200: 17.4, high: 3, low: 75 }, valuation: { pe: 9.906, pb: 1.685 },
  basis: { basis: 4.03, future: 1672, index: 1667.97, time: Date.parse("2026-12-25T14:45:00+07:00") },
  foreign: [-758.1, 367.6, -221.8, 166.7, -490.1].map((x, i) => ({ date: new Date(LAST[i] * 1000).toISOString().slice(0, 10), net: x * 1e9 })),
  prop: [40.9, 38, 601.2, 340.6, -67.9].map((x, i) => ({ date: new Date(LAST[i] * 1000).toISOString().slice(0, 10), net: x * 1e9 })),
};
// Tâm lý theo công thức người dùng chốt 27/12/2026 (PSY + Ulcer), số thật /api/home/mood phiên 25/12/2026.
const part = (key, value, note) => ({ key, label: key, value, note, weight: 1 });
const gauge = (label, score, prev, psy, ulcer, [p, u] = [12, 14]) => ({
  label, score, prev, delta: Math.round((score - prev) * 10) / 10, zone: score <= 25 ? "fear" : score >= 75 ? "greed" : "neutral",
  trend: Math.abs(score - prev) < 2 ? "flat" : score > prev ? "up" : "down",
  parts: [part("psy", psy, `% số phiên chỉ số tăng trong ${p} phiên gần nhất (Psychological Line)`),
    part("ulcer", ulcer, `100 − xếp hạng Ulcer Index ${u} phiên của chỉ số trong 250 phiên`), { key: "trend", label: "Xu hướng giá", value: 5, note: "", weight: 0 }],
});
const mood = {
  session: "2026-12-25", zone_names: { fear: "Sợ hãi", neutral: "Trung tính", greed: "Hưng phấn" },
  frames: { short: { zones: [25, 75], gauges: [gauge("VN30", 36.4, 40.6, 33.3, 39.4), gauge("VNINDEX", 40.4, 42.4, 33.3, 47.4), gauge("MidCap", 41.4, 42.2, 33.3, 49.4), gauge("SmallCap", 34.7, 37.9, 41.7, 27.8)] },
    mid: { zones: [25, 75], gauges: [gauge("VN30", 30.4, 28.7, 45.8, 15, [24, 50]), gauge("VNINDEX", 27.5, 25.6, 37.5, 17.4, [24, 50]), gauge("MidCap", 46.9, 45.5, 41.7, 52.2, [24, 50]), gauge("SmallCap", 29.3, 30.1, 41.7, 17, [24, 50])] } },
};
// Tin thật /api/news (tiêu đề, báo, chuyên mục, giờ đăng) quanh phiên 25/12/2026; riêng tin TCB 25/12 tự đặt để thử điểm cộng cho mã kéo chỉ số.
const vnTime = (iso, hm) => Date.parse(`${iso}T${hm}:00+07:00`) / 1000;
const item = (iso, hm, source, topic, title, extra = {}) => ({ title, source, topic, published: vnTime(iso, hm), symbols: [], also: [], ...extra });
const news = [
  item("2026-12-27", "20:32", "Vietstock", "Chứng khoán", "Góc nhìn tuần cuối 2026: Chưa vội bắt đáy trước năm mới"),
  item("2026-12-27", "12:56", "CafeF", "Tài chính - Ngân hàng", "Lãi suất tiết kiệm ngày 27/12 tại VIB, ACB, BIDV, Vietinbank: Gửi 100 triệu trong 3 tháng lãi bao nhiêu?", { symbols: ["ACB", "VIB"] }),
  item("2026-12-27", "11:04", "VnEconomy", "Chứng khoán", "Thị trường thiếu động lực dẫn dắt, thanh khoản vẫn èo uột, khối ngoại tiếp tục bán ròng tuần qua"),
  item("2026-12-27", "00:02", "CafeF", "Chứng khoán", "Lịch chốt quyền cổ tức tuần 28-31/12: Cổ tức tiền mặt cao nhất 60%, ngân hàng sắp chi gần 3.200 tỷ đồng"),
  item("2026-12-26", "21:41", "CafeF", "Tài chính - Ngân hàng", "Tuần qua, Ngân hàng Nhà nước bơm ròng hơn 36.555 tỷ đồng hỗ trợ thanh khoản"),
  item("2026-12-26", "19:26", "VietnamNet", "Kinh doanh", "Vietlott vừa tìm thấy tấm vé trúng độc đắc lên tới gần 23,5 tỷ đồng"),
  item("2026-12-26", "10:30", "Vietstock", "Cổ phiếu", "HOSE công bố 153 mã chính thức vào Prime Board"),
  item("2026-12-26", "09:13", "VnEconomy", "Chứng khoán", "Khối ngoại bán ròng 4,6 tỷ USD: Khó đảo chiều nếu chỉ kỳ vọng vào vốn thụ động giải ngân theo FTSE?"),
  item("2026-12-25", "16:10", "CafeF", "Chứng khoán", "Techcombank giảm 2,4%, kéo VN-Index nhiều nhất phiên chiều", { symbols: ["TCB"] }),
  item("2026-12-23", "10:00", "CafeF", "Chứng khoán", "VN-Index lấy lại mốc 1.600 điểm nhờ nhóm ngân hàng"), // trước khung giờ của phiên 25/12
];
const events = [{ date: "2026-12-28", text: "299 cổ phiếu HNX bắt đầu giao dịch ở HOSE; HNX-Index ngừng tính" }];
module.exports = { story, market, board, depth, mood, today, days5, events, news };
