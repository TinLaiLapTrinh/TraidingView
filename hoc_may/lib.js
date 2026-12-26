/* Hai mô hình và các thước đo của hoc_may/, viết tay, không thư viện ngoài.
 *   fitGbm: cây tăng cường kiểu histogram (32 ô mỗi cột, hàm mất mát logistic), trả cây ở dạng gọn mà hoc-may.js đọc được.
 *   fitLogit: hồi quy logistic chuẩn hóa cột, phạt L2, giải bằng IRLS.
 * M = { X: Float64Array (N × F, thiếu số là NaN; Float64 để số lúc học trùng từng bit với số trình duyệt tính), N, F }; Y: mảng 1/0 (null = bỏ); idx: các dòng dùng để học.
 */
"use strict";

const BINS = 32;

/* Ô của một giá trị: 0 là thiếu số, còn lại 1 + số ngưỡng nhỏ hơn giá trị. Giống binOf trong hoc-may.js. */
function binOf(v, cuts) {
  if (Number.isNaN(v)) return 0;
  let lo = 0;
  let hi = cuts.length;
  while (lo < hi) {
    const m = (lo + hi) >> 1;
    if (v > cuts[m]) lo = m + 1;
    else hi = m;
  }
  return lo + 1;
}

/* Ngưỡng chia ô của từng cột: các điểm phần trăm, lấy mẫu 1/5 dòng học cho nhanh. */
function makeCuts(M, idx) {
  const { X, F } = M;
  const cuts = [];
  for (let f = 0; f < F; f++) {
    const vals = [];
    for (let k = 0; k < idx.length; k += 5) {
      const v = X[idx[k] * F + f];
      if (!Number.isNaN(v)) vals.push(v);
    }
    vals.sort((a, b) => a - b);
    const c = [];
    for (let q = 1; q < BINS - 1; q++) {
      const at = vals[Math.floor((q / (BINS - 1)) * (vals.length - 1))];
      if (at === undefined) continue;
      const v = +at.toPrecision(6); // làm tròn trước khi chia ô: lúc học và lúc đoán dùng cùng một ngưỡng
      if (!c.length || v > c[c.length - 1]) c.push(v);
    }
    cuts.push(c);
  }
  return cuts;
}

/* Cây gọn: lá là số; nút là [cột, ô, thiếu số đi trái (1/0), trái, phải]. */
function leafOf(t, binAt) {
  while (Array.isArray(t)) {
    const b = binAt(t[0]);
    t = (b === 0 ? t[2] === 1 : b <= t[1]) ? t[3] : t[4];
  }
  return t;
}

function fitGbm(M, Y, idx, o = {}) {
  const { rounds = 300, lr = 0.05, depth = 3, lambda = 10, minH = 100, sub = 0.5, seed = 1 } = o;
  const { X, F } = M;
  const cuts = makeCuts(M, idx);
  const n = idx.length;
  const bins = new Uint8Array(F * n);
  for (let k = 0; k < n; k++) for (let f = 0; f < F; f++) bins[f * n + k] = binOf(X[idx[k] * F + f], cuts[f]);
  const y = new Float64Array(n);
  let mean = 0;
  for (let k = 0; k < n; k++) {
    y[k] = Y[idx[k]];
    mean += y[k];
  }
  mean /= n;
  const base = Math.log(mean / (1 - mean));
  const Fx = new Float64Array(n).fill(base);
  const g = new Float64Array(n);
  const h = new Float64Array(n);
  let s = seed;
  const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647;
  const trees = [];
  const hg = new Float64Array(BINS);
  const hh = new Float64Array(BINS);
  const round6 = (v) => Math.round(v * 1e6) / 1e6;

  function grow(ids, d) {
    let G = 0;
    let Hs = 0;
    for (const k of ids) {
      G += g[k];
      Hs += h[k];
    }
    const leaf = round6(-G / (Hs + lambda));
    if (d >= depth || Hs < 2 * minH) return leaf;
    let best = null;
    const parent = (G * G) / (Hs + lambda);
    for (let f = 0; f < F; f++) {
      hg.fill(0);
      hh.fill(0);
      const off = f * n;
      for (const k of ids) {
        const b = bins[off + k];
        hg[b] += g[k];
        hh[b] += h[k];
      }
      for (const missLeft of [true, false]) {
        let GL = missLeft ? hg[0] : 0;
        let HL = missLeft ? hh[0] : 0;
        for (let b = 1; b < BINS - 1; b++) {
          GL += hg[b];
          HL += hh[b];
          const GR = G - GL;
          const HR = Hs - HL;
          if (HL < minH || HR < minH) continue;
          const gain = (GL * GL) / (HL + lambda) + (GR * GR) / (HR + lambda) - parent;
          if (!best || gain > best.gain) best = { gain, f, b, missLeft };
        }
      }
    }
    if (!best || best.gain <= 0) return leaf;
    const L = [];
    const R = [];
    const off = best.f * n;
    for (const k of ids) {
      const b = bins[off + k];
      ((b === 0 ? best.missLeft : b <= best.b) ? L : R).push(k);
    }
    return [best.f, best.b, best.missLeft ? 1 : 0, grow(L, d + 1), grow(R, d + 1)];
  }

  for (let r = 0; r < rounds; r++) {
    for (let k = 0; k < n; k++) {
      const p = 1 / (1 + Math.exp(-Fx[k]));
      g[k] = p - y[k];
      h[k] = p * (1 - p);
    }
    const pick = [];
    for (let k = 0; k < n; k++) if (rnd() < sub) pick.push(k);
    const tree = grow(pick, 0);
    trees.push(tree);
    for (let k = 0; k < n; k++) Fx[k] += lr * leafOf(tree, (f) => bins[f * n + k]);
  }
  const model = { base: round6(base), lr, cuts, trees };
  const predict = (i) => {
    let v = model.base;
    for (const t of trees) v += lr * leafOf(t, (f) => binOf(X[i * F + f], model.cuts[f]));
    return 1 / (1 + Math.exp(-v));
  };
  return { model, predict };
}

/* Giải hệ đối xứng xác định dương bằng Cholesky. */
function solve(A, b, n) {
  const L = new Float64Array(n * n);
  for (let i = 0; i < n; i++) {
    for (let j = 0; j <= i; j++) {
      let s = A[i * n + j];
      for (let k = 0; k < j; k++) s -= L[i * n + k] * L[j * n + k];
      L[i * n + j] = i === j ? Math.sqrt(Math.max(s, 1e-12)) : s / L[j * n + j];
    }
  }
  const y = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    let s = b[i];
    for (let k = 0; k < i; k++) s -= L[i * n + k] * y[k];
    y[i] = s / L[i * n + i];
  }
  const x = new Float64Array(n);
  for (let i = n - 1; i >= 0; i--) {
    let s = y[i];
    for (let k = i + 1; k < n; k++) s -= L[k * n + i] * x[k];
    x[i] = s / L[i * n + i];
  }
  return x;
}

function fitLogit(M, Y, idx, lambda = 1) {
  const { X, F } = M;
  const mu = new Array(F).fill(0);
  const sd = new Array(F).fill(1);
  for (let f = 0; f < F; f++) {
    let s = 0;
    let q = 0;
    let m = 0;
    for (const i of idx) {
      const v = X[i * F + f];
      if (!Number.isNaN(v)) {
        s += v;
        q += v * v;
        m++;
      }
    }
    if (m) {
      mu[f] = s / m;
      sd[f] = Math.sqrt(Math.max(1e-12, q / m - mu[f] ** 2));
    }
  }
  const z = (i, f) => {
    const v = X[i * F + f];
    return Number.isNaN(v) ? 0 : Math.max(-5, Math.min(5, (v - mu[f]) / sd[f]));
  };
  const D = F + 1;
  const w = new Float64Array(D);
  const xi = new Float64Array(D);
  for (let it = 0; it < 7; it++) {
    const Hm = new Float64Array(D * D);
    const gr = new Float64Array(D);
    for (const i of idx) {
      xi[0] = 1;
      for (let f = 0; f < F; f++) xi[f + 1] = z(i, f);
      let s = 0;
      for (let d = 0; d < D; d++) s += w[d] * xi[d];
      const p = 1 / (1 + Math.exp(-s));
      const wt = Math.max(1e-6, p * (1 - p));
      const e = p - Y[i];
      for (let a = 0; a < D; a++) {
        gr[a] += e * xi[a];
        const ha = wt * xi[a];
        for (let b = a; b < D; b++) Hm[a * D + b] += ha * xi[b];
      }
    }
    for (let a = 0; a < D; a++) {
      for (let b = 0; b < a; b++) Hm[a * D + b] = Hm[b * D + a];
      if (a) {
        Hm[a * D + a] += lambda;
        gr[a] += lambda * w[a];
      }
    }
    const step = solve(Hm, gr, D);
    for (let d = 0; d < D; d++) w[d] -= step[d];
  }
  const r6 = (v) => +v.toPrecision(6);
  const model = { mu: mu.map(r6), sd: sd.map(r6), w: Array.from(w, r6) };
  const predict = (i) => {
    let s = model.w[0];
    for (let f = 0; f < F; f++) {
      const v = X[i * F + f];
      const zz = Number.isNaN(v) ? 0 : Math.max(-5, Math.min(5, (v - model.mu[f]) / model.sd[f]));
      s += model.w[f + 1] * zz;
    }
    return 1 / (1 + Math.exp(-s));
  };
  return { model, predict };
}

/* Diện tích dưới đường ROC: 0,5 là đoán bừa. */
function auc(ps, ys) {
  const o = ps.map((p, k) => [p, ys[k]]).sort((a, b) => a[0] - b[0]);
  let rank = 0;
  let sumPos = 0;
  let nPos = 0;
  for (const [, y] of o) {
    rank++;
    if (y) {
      sumPos += rank;
      nPos++;
    }
  }
  const nNeg = o.length - nPos;
  return nPos && nNeg ? (sumPos - (nPos * (nPos + 1)) / 2) / (nPos * nNeg) : 0.5;
}

module.exports = { fitGbm, fitLogit, auc, binOf, leafOf };
