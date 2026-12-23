/* Khối lượng và 5 nhóm chỉ báo: hàng nút dưới thanh công cụ của biểu đồ, bấm một cái là bật cả nhóm.
 *
 * Chỉ có khai báo và vài hàm thuần, không đụng DOM. Bật, tắt, lưu: js/chart-indicators.js. Nút và bảng ⚙: js/chart-groups.js.
 * Trang backtest (ichimoku_forecast/mo_phong_backtest.py) có cùng các nhóm này: sửa GROUPS, ITEMS ở đây thì sửa cả ở đó.
 * Đừng nhầm với js/groups.js: file đó là trang Nhóm ngành.
 *
 *   ITEMS   { tên mục: { def, params, colors, weight, slot, tone, same } }
 *           def: id chỉ báo; params: tham số khác mặc định của chỉ báo; colors: màu khác mặc định (tên đường, thêm "2" là màu thứ hai);
 *           weight: độ đậm các đường (1–4); slot: các mục cùng tên thì chung một khung riêng;
 *           tone: cột tô theo độ cao, cột thấp thì nhạt (xem toneColor trong chart-indicators.js);
 *           same: tham số phải trùng thì mới coi chỉ báo người dùng tự thêm là chính mục này (MA 50 không phải MA 200)
 *   GROUPS  items: các mục của nhóm; một mục có ở nhiều nhóm thì chỉ vẽ một lần, chung một cài đặt
 *   PARTS   các phần của Ichimoku dự phóng, ẩn hiện từng phần ở ⚙ của nhóm; keys: tên plot
 */

(function (root) {
  "use strict";

  const [PURPLE, GREEN, RED] = ["#ab47bc", "#4caf50", "#ef5350"];
  const average = (period, ma) => ({ def: "ma", params: { period }, colors: { ma }, weight: 3, same: ["type", "period"] });

  const TONES = ["Trong suốt dần", "Đổi gam màu"]; // hai cách làm nhạt các cột MACD thấp

  const ITEMS = {
    volume: { def: "volume" },
    ichimoku: { def: "ichimoku-forecast" },
    rsi: { def: "rsi", slot: "rsi-mfi", colors: { rsi: PURPLE }, weight: 3 },
    mfi: { def: "mfi", slot: "rsi-mfi", colors: { mfi: GREEN }, weight: 3 },
    macd: {
      def: "macd", weight: 3, colors: { hist: "#00c853", hist2: "#ff1744" }, // cột càng thấp càng nhạt, nên hai màu gốc phải rực
      tone: { kind: TONES[0], faint: 96, pale: "#fff59d", pale2: "#ffcc80" }, // faint: độ trong suốt (%) của cột thấp nhất; pale: gam nhạt của kiểu đổi gam màu
    },
    bb: { def: "bollinger", same: ["period"] },
    vpvr: { def: "vpvr", params: { rows: 50, side: "Trái" } }, // bám mép trái, để không che đường dự phóng ở mép phải; đổi được ở ⚙
    dmi: { def: "dmi", colors: { diPlus: GREEN, diMinus: RED, dx: "#ff9800" }, weight: 3 },
    aroon: { def: "aroon", weight: 3 },
    correlation: { def: "correlation", colors: { r: "#1e88e5" }, weight: 3 },
    ma200: average(200, "#ffffff"),
    ma100: average(100, "#ffeb3b"),
    ma50: average(50, "#f44336"),
    bb22: { def: "bollinger", params: { period: 22 }, same: ["period"] },
    supertrend: { def: "supertrend", params: { period: 12, factor: 2 }, colors: { up: "#1fd66b", down: "#b0563a" }, weight: 4 }, // khác hẳn màu nến tăng, giảm
    rvgi: { def: "rvgi", params: { period: 10 }, weight: 3 },
    vortex: { def: "vortex", params: { period: 12 }, weight: 3 },
  };

  const GROUPS = [
    { id: "volume", name: "Khối lượng", items: ["volume"] },
    { id: "trade", name: "Nhóm 1: Trade", items: ["ichimoku", "rsi", "mfi", "macd", "bb", "vpvr"] },
    { id: "strength", name: "Nhóm 2: Cường độ", items: ["ichimoku", "dmi", "aroon", "bb", "vpvr"] },
    { id: "relation", name: "Nhóm 3: Tương quan", items: ["ichimoku", "correlation", "bb", "vpvr"] }, // BB thêm vào nhóm 2, 3 ngày 23/12/2026
    { id: "west", name: "Nhóm 4: Phương tây", items: ["ma200", "ma100", "ma50", "bb", "rsi", "mfi", "macd", "vpvr"] },
    { id: "market", name: "Nhóm 5: Thị trường", items: ["vpvr", "bb22", "supertrend", "rvgi", "vortex"] },
  ];

  const PARTS = [
    { label: (p) => `Tenkan ${p.tenkan}`, keys: ["tenkan"] },
    { label: (p) => `Kijun ${p.kijun}`, keys: ["kijun"] },
    { label: () => "Chikou", keys: ["chikou"] },
    { label: () => "Mây (Senkou A, B)", keys: ["senkouB", "senkouA", "cloud", "cloudAhead"] },
    { label: (p) => `Dao găm ${p.dg1}`, keys: ["dg1"] },
    { label: (p) => `Dao găm ${p.dg2}`, keys: ["dg2"] },
    { label: () => "Mây mỏng đa khung", keys: ["thinClouds"] },
    { label: () => "Khe mây", keys: ["gap"] },
  ];

  const PAIRS = ["HOSE:VNINDEX", "HOSE:VN30"]; // các mã so tương quan có sẵn trong bảng của nhóm 3

  const groupOf = (id) => GROUPS.find((g) => g.id === id);

  /* Các mục của những nhóm này, không trùng, theo thứ tự nhóm. */
  const itemsOf = (ids) => [...new Set(GROUPS.filter((g) => ids.includes(g.id)).flatMap((g) => g.items))];

  /* Chỉ báo người dùng tự thêm (loại, tham số) có phải là mục này không: có rồi thì nhóm dùng luôn, không vẽ thêm bản thứ hai. */
  function fits(key, type, params) {
    const { def, params: own = {}, same = [] } = ITEMS[key];
    if (type !== def) return false;
    const base = root.Indicators.defaults(root.Indicators.get(def), own);
    return same.every((name) => params[name] === base[name]);
  }

  root.IndicatorGroups = { TONES, ITEMS, GROUPS, PARTS, PAIRS, groupOf, itemsOf, fits };
  if (typeof module !== "undefined" && module.exports) module.exports = root.IndicatorGroups;
})(globalThis);
