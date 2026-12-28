/* Đường giá Dự đoán AI bản JavaScript: chép đúng cung_cau.project (và verdict, side_bars, travel) của cung_cau.py để trang backtest
 * tính lại đường tím khi người dùng vẽ hình (người dùng 28/12/2026: "khi tôi sử dụng fibonanci và các công cụ vẽ thì thực hiện tính
 * toán lại dự phóng"). Chưa vẽ gì thì trang dùng đường Python đã tính sẵn; file này chỉ chạy khi có hình vẽ dùng được.
 *
 * Phải ra cùng số với bản Python: tests/test_cung_cau_js.py chạy hai bản trên nhiều bộ đầu vào và so từng nhịp, từng điểm của đường.
 * Sửa cung_cau.project thì sửa ở đây theo, nếu không test báo lệch. Hằng số (TOUCH, MIN_LEG, TRAVEL...) không chép vào file này mà
 * truyền vào qua tham số K (trang lấy từ meta "cc" của mo_phong_backtest.py), để chỉ có một nơi ghi số.
 *
 * Mọi giá tính bằng ATR quanh giá hiện tại (giá hiện tại là 0), như bản Python.
 */
(function (root) {
  "use strict";

  /* round() của Python: số đúng nửa thì làm tròn về số chẵn (Math.round làm tròn lên), để chọn cùng nến của vùng vận động. */
  function pyRound(x) {
    const r = Math.round(x);
    return Math.abs(x % 1) === 0.5 && r % 2 !== 0 ? r - 1 : r;
  }

  /* Như min(items, key=...) của Python: phần tử đầu tiên có khóa nhỏ nhất. */
  function firstMin(items, key) {
    let best = null, low = Infinity;
    for (const item of items) {
      const v = key(item);
      if (v < low) { low = v; best = item; }
    }
    return best;
  }

  /* Số nến giá cần để đi d ATR (TRAVEL, nội suy tuyến tính, quá mốc cuối thì 3 nến mỗi ATR), nhân scale; ít nhất 1 nến. */
  function travel(d, scale, K) {
    d = Math.abs(d);
    const T = K.TRAVEL;
    for (let k = 0; k + 1 < T.length; k++) {
      const [d0, t0] = T[k], [d1, t1] = T[k + 1];
      if (d <= d1) return Math.max(1.0, (t0 + ((t1 - t0) * (d - d0)) / (d1 - d0)) * scale);
    }
    const [dl, tl] = T[T.length - 1];
    return Math.max(1.0, (tl + 3.0 * (d - dl)) * scale);
  }

  /* cung_cau.verdict: [vượt?, điểm, [xu hướng, cung cầu, lần thử, thanh khoản, nến]]. */
  function verdict(zone, way, trend, force, h, tests, tired, K) {
    force = force || {};
    const t = K.TREND_W * way * trend;
    const points = zone.points === undefined ? K.STRONG : zone.points;
    const z = points >= 3 || zone.week ? -2 : -1;
    const fresh = h <= K.FRESH;
    const f = fresh ? way * (force.flow || 0) : 0, c = fresh ? way * (force.candle || 0) : 0;
    const parts = [t, z, tests, f, c];
    const score = parts.reduce((a, b) => a + b, 0);
    return [score > 0 && ((tired || {})[way] || 0) < K.TIRED_HOLD, score, parts];
  }

  const sideBars = (score, K) => Math.max(K.SIDE_BARS[0], K.SIDE_BARS[1] - Math.abs(score));

  /* cung_cau.project. zones: [{ way, prox, dist, week, kind, points?, stay? }]; pace: { push, pull, size, back, push_ref, pull_ref };
   * o: { tired, bound: [[thấp, cao]] ở nến 1…horizon hoặc null, lead: 1 | −1 | null, force: { flow, candle }, aims: [{ price, kind }] }.
   * -> { path, legs: [{ h0, h1, v0, v1, way, act, zone, through, capped, why, aim }], lead }: cùng dạng, cùng số với bản Python. */
  function project(trend, zones, pace, horizon, o, K) {
    const tired = (o && o.tired) || {}, bound = (o && o.bound) || null, lead = (o && o.lead) || null;
    const force = (o && o.force) || null, aims = (o && o.aims) || [];
    const supply = [], demand = [];
    zones.forEach((z, k) => { if (z.way < 0) supply.push(k); if (z.way > 0) demand.push(k); });
    const broken = new Set(), tests = zones.map(() => 0);

    const atZone = (p, ks) => {
      for (const k of ks) {
        const z = zones[k], lo = Math.min(z.prox, z.dist), hi = Math.max(z.prox, z.dist);
        if (lo - K.TOUCH <= p && p <= hi + K.TOUCH && !broken.has(k)) return k;
      }
      return null;
    };
    const ahead = (p, way, least = K.MIN_LEG) => {
      const ks = (way > 0 ? supply : demand).filter((k) => !broken.has(k) && (zones[k].prox - p) * way >= least);
      return ks.length ? firstMin(ks, (k) => Math.abs(zones[k].prox - p)) : null;
    };

    const cut = {};
    for (const w of [1, -1]) cut[w] = 1 - (K.TIRED_CUT * Math.min(3, tired[w] || 0)) / 3;
    const marks = [[0.0, 0.0]], legs = [];
    let h = 0.0, legLen = null, through = [], p = 0.0;
    const scale = ["push", "pull"].map((k) => {
      if (!pace[k]) return 1.0;
      const ref = pace[`${k}_ref`] === undefined ? pace[k] : pace[`${k}_ref`];
      return Math.min(K.PACE_CLIP[1], Math.max(K.PACE_CLIP[0], ref / pace[k]));
    });

    function go(to, act, zone, way, aim = null) {
      const h1 = h + travel(to - p, way === trend ? scale[0] : scale[1], K);
      let capped = false;
      if (bound) {
        const [lo, hi] = bound[Math.min(bound.length, Math.max(1, pyRound(h1))) - 1];
        const inside = Math.min(Math.max(to, lo), hi);
        if (inside !== to && (inside - p) * way > 0) { to = inside; capped = true; }
      }
      const passed = (way > 0 ? supply : demand)
        .filter((k) => !broken.has(k) && k !== zone && 0 < (zones[k].prox - p) * way && (zones[k].prox - p) * way < (to - p) * way)
        .sort((a, b) => Math.abs(zones[a].prox - p) - Math.abs(zones[b].prox - p));
      for (const k of passed) broken.add(k);
      through = through.concat(passed.filter((k) => !through.includes(k)));
      legs.push({ h0: h, h1, v0: p, v1: to, way, act, zone, through, capped, why: null, aim });
      marks.push([h1, to]);
      p = to; h = h1; through = [];
    }

    function side(k, way, brk, score, why, done = 0) {
      const n = Math.max(0, sideBars(score, K) - done);
      if (n) marks.push([h + n / 2, p - way * K.SIDE_DEPTH], [h + n, p]);
      legs.push({ h0: h, h1: h + n, v0: p, v1: p, way: 0, act: brk ? "ngang vượt" : "ngang giữ", zone: k, through: [], capped: false, why, aim: null });
      h += n;
      tests[k] += 1;
    }

    function turn(way) {
      const back = -way, k = ahead(p, back);
      const near = aims.filter((a) => (a.price - p) * back >= K.MIN_LEG);
      const aim = near.length ? firstMin(near, (a) => Math.abs(a.price - p)) : null;
      if (k !== null && (aim === null || Math.abs(zones[k].prox - p) <= Math.abs(aim.price - p))) return back;
      if (aim !== null) go(aim.price, "quay đầu", null, back, aim.kind);
      else go(p + back * Math.max(K.MIN_LEG, 2 * K.SIDE_DEPTH), "quay đầu", null, back, "mẫu hình");
      return trend || back;
    }

    const sAt = atZone(p, supply), dAt = atZone(p, demand);
    const [here, wayIn] = sAt !== null ? [sAt, 1] : dAt !== null ? [dAt, -1] : [null, 0];
    let led = null, way;
    if (here !== null) {
      let [brk, score, why] = verdict(zones[here], wayIn, trend, force, 0.0, 0, tired, K);
      if (lead) {
        led = (brk ? wayIn : -wayIn) === lead ? "cùng" : "đổi";
        brk = lead === wayIn;
      }
      side(here, wayIn, brk, score, why, Math.min(zones[here].stay || 0, K.SIDE_BARS[1]));
      if (brk) {
        broken.add(here);
        through = [here];
        way = wayIn;
      } else {
        way = turn(wayIn);
      }
    } else {
      const sNext = ahead(p, 1, K.TOUCH), dNext = ahead(p, -1, K.TOUCH);
      if (sNext !== null && dNext !== null) way = trend || (zones[sNext].prox < -zones[dNext].prox ? 1 : -1);
      else if (sNext !== null || dNext !== null) way = trend || (sNext !== null ? 1 : -1);
      else way = trend;
      if (lead) {
        led = way === lead ? "cùng" : "đổi";
        way = lead;
      }
    }
    if (!way) return { path: Array(horizon).fill(0.0), legs: [], lead: led };

    while (h < horizon && legs.length < K.MAX_LEGS) {
      const k = ahead(p, way, legs.length ? K.MIN_LEG : K.TOUCH);
      const reach = pace.size * cut[way];
      const weak = cut[way] < 1 && k !== null && Math.abs(zones[k].prox - p) > reach;
      if (k === null || weak) {
        if (k === null && way !== trend) {
          go(p + way * Math.min(pace.back, (legLen || 2 * pace.back) / 2), "hồi", null, way);
          if (!trend) break;
          way = trend;
          continue;
        }
        go(p + way * reach, cut[way] === 1 ? "tự do" : "yếu", null, way);
        const lastLeg = legs[legs.length - 1];
        legLen = Math.abs(lastLeg.v1 - lastLeg.v0);
        go(p - way * Math.min(pace.back, legLen / 2), "hồi", null, -way);
        continue;
      }
      const start = p;
      go(zones[k].prox, "tới", k, way);
      legLen = Math.abs(p - start);
      const [brk, score, why] = verdict(zones[k], way, trend, force, h, tests[k], tired, K);
      side(k, way, brk, score, why);
      if (brk) {
        broken.add(k);
        through = [k];
        continue;
      }
      way = turn(way);
    }
    let path = [];
    for (let step = 1; step <= horizon; step++) {
      let done = false;
      for (let m = 0; m + 1 < marks.length; m++) {
        const [h1, v1] = marks[m], [h2, v2] = marks[m + 1];
        if (step <= h2) {
          const t = (step - h1) / (h2 - h1);
          path.push(v1 + (v2 - v1) * t * t * (3 - 2 * t));
          done = true;
          break;
        }
      }
      if (!done) path.push(marks[marks.length - 1][1]);
    }
    if (bound) path = path.map((v, k) => Math.min(Math.max(v, bound[k][0]), bound[k][1]));
    return { path, legs: legs.filter((x) => x.h0 < horizon), lead: led };
  }

  const api = { project, travel, verdict, sideBars, pyRound };
  root.CungCau = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
