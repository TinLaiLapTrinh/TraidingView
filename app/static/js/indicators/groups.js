/* Khối lượng, 6 nhóm chỉ báo gốc và các nhóm người dùng tự tạo: hàng nút dưới thanh công cụ của biểu đồ, bấm một cái là bật cả nhóm.
 *
 * Khai báo nhóm gốc, danh sách nhóm người dùng đã sửa (lưu ở trình duyệt, xem phần cuối), không đụng DOM.
 * Bật, tắt, lưu chỉ báo của từng biểu đồ: js/chart-indicators.js. Nút và bảng ⚙: js/chart-groups.js.
 * Trang backtest (ichimoku_forecast/mo_phong_backtest.py) có cùng các nhóm gốc này: sửa GROUPS, ITEMS ở đây thì sửa cả ở đó.
 * Đừng nhầm với js/groups.js: file đó là trang Nhóm ngành.
 * Đọc mục và nhóm qua item(), groupOf(), itemsOf(), list(): chúng tính cả phần người dùng đã sửa và nhóm người dùng tự tạo;
 * ITEMS, GROUPS chỉ là bản gốc.
 *
 *   ITEMS   { tên mục: { def, params, colors, weight, slot, tone, same } }
 *           def: id chỉ báo; params: tham số khác mặc định của chỉ báo; colors: màu khác mặc định (tên đường, thêm "2" là màu thứ hai);
 *           weight: độ đậm các đường (1–4); slot: các mục cùng tên thì chung một khung riêng;
 *           tone: cột tô theo độ cao, cột cao nhất của mỗi sóng đậm nhất, càng thấp càng nhạt (xem toneColor, wavePeaks trong chart-indicators.js);
 *           same: tham số phải trùng thì mới coi chỉ báo người dùng tự thêm là chính mục này (MA 50 không phải MA 200)
 *   GROUPS  items: các mục của nhóm; một mục có ở nhiều nhóm thì chỉ vẽ một lần, chung một cài đặt
 *   PARTS   các phần của Ichimoku, ẩn hiện từng phần ở ⚙ của nhóm; keys: tên plot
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
      // Mặc định đổi gam sang xanh, hồng nhạt: cột đặc, cùng sắc (người dùng chọn 28/12/2026, trong suốt khó nhìn). faint: độ trong suốt (%)
      // của cột thấp nhất, chỉ dùng khi chọn kiểu trong suốt dần ở ⚙; pale, pale2: gam nhạt của cột dương, âm.
      tone: { kind: TONES[1], faint: 96, pale: "#b9f6ca", pale2: "#ffcdd2" },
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
    psy: { def: "psy", weight: 3 },
    ulcer: { def: "ulcer", weight: 3 },
    bachtuoc: { def: "bachtuoc" }, // AFL Earth-2 (9Trading), tra ngày 24/12/2026
  };

  const GROUPS = [
    { id: "volume", name: "Khối lượng", items: ["volume"] },
    { id: "trade", name: "Nhóm 1: Trade", items: ["ichimoku", "rsi", "mfi", "macd", "bb", "vpvr"] },
    { id: "strength", name: "Nhóm 2: Cường độ", items: ["ichimoku", "dmi", "aroon", "bb", "vpvr"] },
    // Nhóm 3 chèn vào ngày 24/12/2026, các nhóm sau lùi một số. id giữ nguyên nên phần người dùng đã sửa và các biểu đồ đã lưu không mất.
    { id: "mood", name: "Nhóm 3: Tâm lý thị trường", items: ["psy", "ulcer", "bachtuoc"] },
    { id: "relation", name: "Nhóm 4: Tương quan", items: ["ichimoku", "correlation", "bb", "vpvr"] }, // BB thêm vào nhóm Cường độ, Tương quan ngày 23/12/2026
    { id: "west", name: "Nhóm 5: Phương tây", items: ["ma200", "ma100", "ma50", "bb", "rsi", "mfi", "macd", "vpvr"] },
    { id: "market", name: "Nhóm 6: Thị trường", items: ["vpvr", "bb22", "supertrend", "rvgi", "vortex"] },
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

  const PAIRS = ["HOSE:VNINDEX", "HOSE:VN30"]; // các mã so tương quan có sẵn trong bảng của nhóm 4 (Tương quan)

  /* ---------- Nhóm người dùng đã sửa ----------
   * Người dùng yêu cầu 24/12/2026: thêm, bỏ chỉ báo trong từng nhóm; sửa một lần là mọi biểu đồ (mọi tab, mọi mã) theo. Tham số, màu,
   * độ đậm vẫn riêng từng biểu đồ như trước (bản lưu chỉ báo của tab). Một chỉ báo thêm được nhiều lần với tham số khác (MA 20, MA 50).
   * Lưu ở khóa CUSTOM_KEY: { version, groups: { id nhóm: [tên mục] } (chỉ nhóm đã sửa), items: { "ma#1": { def, params, colors } },
   * names: { id nhóm gốc: tên } (chỉ nhóm gốc đã đổi tên, ở ô Tên nhóm của ⚙, người dùng yêu cầu 25/12/2026),
   * made: [{ id: "own1", name, items }] (nhóm người dùng tự tạo, nút + cuối hàng nhóm, người dùng yêu cầu 24/12/2026), seq }.
   * seq: số của nhóm tự tạo gần nhất; không dùng lại id của nhóm đã xóa, vì tab đang đóng có thể còn ghi nhóm đó đang bật.
   * Mục tự thêm không xóa đi khi bỏ khỏi nhóm: biểu đồ của tab khác có thể còn giữ nó, tới lúc mở mới gỡ (syncMembers trong
   * chart-indicators.js); thêm lại đúng chỉ báo, đúng tham số thì dùng lại mục cũ. Khối lượng là chỉ báo mặc định, không sửa nhóm đó. */

  const CUSTOM_KEY = "stockboard.indicatorGroups";
  const CUSTOM_VERSION = 1;
  const CHANGE = "indicatorgroups"; // sự kiện trên window mỗi khi danh sách nhóm đổi, kể cả từ cửa sổ trình duyệt khác
  const FIXED = ["volume"]; // nhóm không thêm bỏ chỉ báo, không đổi tên được
  const CUSTOM_RE = /^[a-z0-9-]+#\d+$/; // tên mục tự thêm: id chỉ báo # số thứ tự
  const MADE_RE = /^own\d+$/; // id nhóm tự tạo
  const NAME_MAX = 40; // số ký tự tối đa của tên nhóm, cho hàng nút khỏi dài
  const HEX = /^#[0-9a-f]{6}$/i;
  // Màu đường chính của bản thứ hai trở đi cùng loại trong một nhóm (MA 20 cạnh MA 50), để khỏi trùng màu; đổi được ở ⚙.
  const SPARE_COLORS = ["#ff9800", "#26c6da", "#ec407a", "#9ccc65", "#7e57c2", "#8d6e63"];

  let custom = null; // đọc lần đầu khi cần: lúc nạp file này, có trang chưa đăng ký xong các chỉ báo

  /* Mục tự thêm: tham số đầy đủ, same = mọi tham số (chỉ báo người dùng tự thêm phải trùng hết mới coi là mục này). */
  function makeItem(def, params, colors) {
    const spec = root.Indicators.get(def);
    return { def, params: root.Indicators.defaults(spec, params), colors, same: spec.params.map((p) => p.key) };
  }

  const cleanName = (name) => (typeof name === "string" ? name.replace(/\s+/g, " ").trim().slice(0, NAME_MAX) : "");

  /* Bản lưu → { groups, items, names, made, seq }; mục, nhóm, màu, tên hỏng hoặc chỉ báo không còn thì bỏ qua. */
  function readCustom(value) {
    const out = { groups: {}, items: {}, names: {}, made: [], seq: 0 };
    if (!value || typeof value !== "object") return out;
    const obj = (v) => (v && typeof v === "object" && !Array.isArray(v) ? v : {});
    for (const [key, saved] of Object.entries(obj(value.items))) {
      const { def: old, params, colors } = obj(saved);
      const def = typeof old === "string" ? root.Indicators.current(old) : old; // chỉ báo đã nhập vào chỉ báo khác (Ichimoku, 31/12/2026)
      if (!CUSTOM_RE.test(key) || typeof def !== "string" || !root.Indicators.get(def) || root.Indicators.get(def).builtin) continue;
      out.items[key] = makeItem(def, obj(params), Object.fromEntries(Object.entries(obj(colors)).filter(([, c]) => HEX.test(c))));
    }
    const known = (key) => typeof key === "string" && (Object.hasOwn(ITEMS, key) || Object.hasOwn(out.items, key));
    for (const g of GROUPS) {
      const saved = obj(value.groups)[g.id];
      if (!FIXED.includes(g.id) && Array.isArray(saved)) out.groups[g.id] = [...new Set(saved.filter(known))];
      const name = cleanName(obj(value.names)[g.id]);
      if (!FIXED.includes(g.id) && name && name !== g.name) out.names[g.id] = name;
    }
    for (const saved of Array.isArray(value.made) ? value.made : []) {
      const { id, name, items } = obj(saved);
      if (typeof id !== "string" || !MADE_RE.test(id) || out.made.some((g) => g.id === id)) continue;
      out.made.push({ id, name: cleanName(name) || "Nhóm mới", items: Array.isArray(items) ? [...new Set(items.filter(known))] : [] });
    }
    out.seq = Math.max(Number.isInteger(value.seq) ? value.seq : 0, ...out.made.map((g) => Number(g.id.slice(3))));
    return out;
  }

  function state() {
    if (custom) return custom;
    let saved = null;
    try {
      saved = JSON.parse(root.localStorage.getItem(CUSTOM_KEY) || "null");
    } catch (_) { /* hỏng, hoặc không có localStorage (test): như chưa sửa */ }
    return (custom = readCustom(saved));
  }

  const changed = () => typeof root.dispatchEvent === "function" && root.dispatchEvent(new Event(CHANGE));

  function store() {
    const items = Object.fromEntries(Object.entries(custom.items).map(([key, { def, params, colors }]) => [key, { def, params, colors }]));
    try {
      root.localStorage.setItem(CUSTOM_KEY, JSON.stringify({ version: CUSTOM_VERSION, groups: custom.groups, items, names: custom.names, made: custom.made, seq: custom.seq }));
    } catch (_) { /* trình duyệt chặn localStorage: chỉ mất phần ghi nhớ */ }
    changed();
  }

  /* Mục theo tên, gốc hoặc tự thêm; null nếu không có. */
  const item = (key) => (Object.hasOwn(ITEMS, key) ? ITEMS[key] : Object.hasOwn(state().items, key) ? state().items[key] : null);

  const madeOf = (id) => state().made.find((g) => g.id === id) || null;
  const isMade = (id) => !!madeOf(id);

  /* Nhóm theo id, với danh sách mục và tên hiện tại; null nếu không có (nhóm tự tạo đã xóa). */
  function groupOf(id) {
    const own = madeOf(id);
    if (own) return { ...own };
    const group = GROUPS.find((g) => g.id === id);
    if (!group) return null;
    const { groups, names } = state();
    return { ...group, ...(Object.hasOwn(groups, id) ? { items: groups[id] } : {}), ...(Object.hasOwn(names, id) ? { name: names[id] } : {}) };
  }

  /* ---------- Quyền theo nhóm (đăng nhập, người dùng chốt 28/12/2026) ----------
   * Admin cấp cho từng client các nhóm gốc (khóa ind.<id> ở services/permissions.py; window.STOCKBOARD_USER do js/settings-sync.js
   * đặt). Nhóm chưa cấp không có nút; mục gốc chỉ nằm trong nhóm chưa cấp (theo GROUPS gốc, không theo bản người dùng sửa) không vẽ,
   * kể cả khi người dùng thêm nó vào nhóm khác hay nhóm tự tạo. Chỉ chặn trên giao diện: chỉ báo tính ở trình duyệt; chỉ báo lẻ thêm
   * từ ô tìm chỉ báo không bị chặn. Không đăng nhập (không có STOCKBOARD_USER) hoặc admin thì không chặn gì. */
  function blocked(id) {
    const user = root.STOCKBOARD_USER;
    if (!user || user.role === "admin" || !GROUPS.some((g) => g.id === id)) return false;
    return !(user.perms || []).includes(`ind.${id}`);
  }

  /* ---------- Tắt hiển thị từng chỉ báo, tắt dự phóng (người dùng yêu cầu 31/12/2026) ----------
   * Khác quyền theo nhóm ở trên: mặc định ai cũng thấy, admin tắt riêng từng tài khoản (khóa show.<id chỉ báo>, show.forecast). Tắt thì
   * chỉ báo mất ở mọi nơi trên biểu đồ: hộp ƒx, nhóm, "Thêm vào nhóm", biểu đồ đã lưu. */
  const off = (key) => {
    const user = root.STOCKBOARD_USER;
    return !!user && user.role !== "admin" && !(user.perms || []).includes(key);
  };
  const offDef = (id) => off(`show.${id}`);
  const offForecast = () => off("show.forecast");

  function lockedItem(key) {
    const own = item(key);
    if (own && offDef(own.def)) return true;
    if (!Object.hasOwn(ITEMS, key)) return false; // mục tự thêm (ma#1): không thuộc nhóm gốc nào
    const homes = GROUPS.filter((g) => g.items.includes(key));
    return homes.length > 0 && homes.every((g) => blocked(g.id));
  }

  const strip = (g) => (g.items.some(lockedItem) ? { ...g, items: g.items.filter((k) => !lockedItem(k)) } : g);

  /* Mọi nhóm theo thứ tự trên hàng nút: các nhóm gốc, rồi nhóm người dùng tự tạo (bỏ nhóm, mục tài khoản chưa được cấp). */
  const list = () =>
    [...GROUPS.filter((g) => !blocked(g.id)).map((g) => groupOf(g.id)), ...state().made.map((g) => ({ ...g }))]
      .map((g) => [g, strip(g)])
      .filter(([g, left]) => left.items.length || !g.items.length) // mọi chỉ báo của nhóm đều bị tắt: bỏ cả nhóm
      .map(([, left]) => left);

  /* Các mục của những nhóm này, không trùng, theo thứ tự nhóm. */
  const itemsOf = (ids) => [...new Set(list().filter((g) => ids.includes(g.id)).flatMap((g) => g.items))];

  /* { id nhóm: [tên mục] } của mọi nhóm lúc này: biểu đồ ghi lại để lần mở sau biết nhóm đã đổi gì. */
  const members = () => Object.fromEntries(list().map((g) => [g.id, g.items]));

  const editable = (id) => !FIXED.includes(id) && (GROUPS.some((g) => g.id === id) || isMade(id));
  const edited = (id) => Object.hasOwn(state().groups, id);

  /* Đặt danh sách mục của nhóm; nhóm gốc trùng bản gốc thì coi như chưa sửa. */
  function setItems(id, items) {
    const own = madeOf(id);
    const base = !own && GROUPS.find((g) => g.id === id).items;
    if (own) own.items = items;
    else if (items.length === base.length && items.every((key, k) => key === base[k])) delete state().groups[id];
    else state().groups[id] = items;
    store();
  }

  /* Thêm chỉ báo `def` với tham số `params` vào nhóm `id`, mọi biểu đồ theo. Đã có mục cùng chỉ báo, cùng tham số (ở nhóm nào cũng được)
   * thì dùng lại mục đó, bật hai nhóm vẫn chỉ vẽ một lần. Trả về tên mục; null nếu nhóm đã có nó hoặc không thêm được. */
  function add(id, def, params = {}) {
    const spec = root.Indicators.get(def);
    if (!editable(id) || !spec || spec.builtin) return null;
    const full = root.Indicators.defaults(spec, params);
    const items = groupOf(id).items;
    const same = (key) => item(key).def === def && spec.params.every((p) => root.Indicators.defaults(spec, item(key).params || {})[p.key] === full[p.key]);
    let key = [...Object.keys(ITEMS), ...Object.keys(state().items)].find(same);
    if (key && items.includes(key)) return null;
    if (!key) {
      const seq = Math.max(0, ...Object.keys(state().items).map((k) => Number(k.split("#")[1]))) + 1;
      const kin = items.filter((k) => item(k).def === def).length; // nhóm đã có mấy bản cùng loại
      const first = spec.plots.find((plot) => plot.color);
      key = `${def}#${seq}`;
      state().items[key] = makeItem(def, full, kin && first ? { [first.key]: SPARE_COLORS[(kin - 1) % SPARE_COLORS.length] } : {});
    }
    setItems(id, [...items, key]);
    return key;
  }

  /* Bỏ một mục khỏi nhóm, mọi biểu đồ theo. */
  function remove(id, key) {
    if (!editable(id)) return;
    const items = groupOf(id).items;
    if (items.includes(key)) setItems(id, items.filter((k) => k !== key));
  }

  /* Nhóm về danh sách gốc trong GROUPS. */
  function restore(id) {
    if (!edited(id)) return;
    delete state().groups[id];
    store();
  }

  /* Tạo nhóm mới, chưa có chỉ báo, đứng sau các nhóm; mọi biểu đồ theo. Tên là số nhóm nhỏ nhất chưa dùng, sau các nhóm gốc
   * ("Nhóm 7"); đổi được ở ⚙. Trả về id nhóm. */
  function createGroup() {
    const own = state();
    const used = list().map((g) => /^Nhóm (\d+)\b/.exec(g.name)).filter(Boolean).map((m) => Number(m[1]));
    let n = GROUPS.filter((g) => !FIXED.includes(g.id)).length + 1;
    while (used.includes(n)) n++;
    const id = `own${++own.seq}`;
    own.made.push({ id, name: `Nhóm ${n}`, items: [] });
    store();
    return id;
  }

  /* Đổi tên nhóm, mọi biểu đồ theo: nhóm tự tạo và nhóm gốc, trừ Khối lượng. Tên trống thì giữ tên cũ; nhóm gốc đặt lại đúng tên
   * gốc thì coi như chưa đổi. Trả về true nếu đã đổi. */
  function renameGroup(id, name) {
    const clean = cleanName(name);
    const group = editable(id) && groupOf(id);
    if (!group || !clean || clean === group.name) return false;
    const own = madeOf(id);
    if (own) own.name = clean;
    else if (clean === GROUPS.find((g) => g.id === id).name) delete state().names[id];
    else state().names[id] = clean;
    store();
    return true;
  }

  /* Xóa nhóm tự tạo, mọi biểu đồ theo: biểu đồ đang bật nhóm đó gỡ các chỉ báo của nó (syncMembers trong chart-indicators.js). */
  function deleteGroup(id) {
    if (!isMade(id)) return;
    state().made = state().made.filter((g) => g.id !== id);
    store();
  }

  /* Đọc lại bản lưu (cửa sổ khác vừa sửa, hoặc test). */
  function reload() {
    custom = null;
    changed();
  }

  if (typeof root.addEventListener === "function") {
    root.addEventListener("storage", (e) => {
      if (e.key === CUSTOM_KEY || e.key === null) reload(); // null: cả localStorage vừa bị xóa
    });
  }

  /* Chỉ báo người dùng tự thêm (loại, tham số) có phải là mục này không: có rồi thì nhóm dùng luôn, không vẽ thêm bản thứ hai. */
  function fits(key, type, params) {
    const own = item(key);
    if (!own || type !== own.def) return false;
    const base = root.Indicators.defaults(root.Indicators.get(own.def), own.params || {});
    return (own.same || []).every((name) => params[name] === base[name]);
  }

  root.IndicatorGroups = {
    TONES, ITEMS, GROUPS, PARTS, PAIRS, CUSTOM_KEY, CHANGE, MADE_RE,
    item, groupOf, list, itemsOf, members, editable, edited, isMade, fits, add, remove, restore, createGroup, renameGroup, deleteGroup, reload, readCustom,
    blocked, lockedItem, offDef, offForecast,
  };
  if (typeof module !== "undefined" && module.exports) module.exports = root.IndicatorGroups;
})(globalThis);
