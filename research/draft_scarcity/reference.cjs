// Reference port of the display part of signals.py, for webapp/app.js.
// Pure functions, no DOM, no clock, no randomness. Checked against
// test_vectors.json by `node --test research/draft_scarcity/test_reference.cjs`.
const SPREAD = { c: 2.0, d: 0.25 };                    // out/calibration.json, S2_mean
const RECAL = { a: -0.561, b: 0.922, rbwr: 0.941 };    // out/recal.json, "H offset only"
const CURVE_MAX = 250;

const snakeTeam = (n, T) => { const i = (n - 1) % T; return Math.floor((n - 1) / T) % 2 ? T - i : i + 1; };

// owner(n) -> slot of overall pick n; pass app.js teamForPick with the pick list
function horizons(N, slot, T, rounds, owner = n => snakeTeam(n, T)) {
  let F = null, kF = 0, H = null, kH = 0, k = 0;
  for (let n = N + 1; n <= T * rounds; n++) {
    if (owner(n) !== slot) { k++; continue; }
    if (F === null) { F = n; kF = k; }
    if (k >= T / 2) { H = n; kH = k; break; }
  }
  if (H === null) { H = F; kH = kF; }
  return { F, kF, H, kH };
}

// Normal upper tail Q(z), W. J. Cody style via erfc series/continued fraction
function upperTail(z) {
  if (z < 0) return 1 - upperTail(-z);
  if (z < 3) {                                         // series for the body
    let term = z, sum = z;
    for (let i = 1; i < 200; i++) { term *= z * z / (2 * i + 1); sum += term; if (term < 1e-17 * sum) break; }
    return 0.5 - sum * Math.exp(-z * z / 2) / Math.sqrt(2 * Math.PI);
  }
  let f = 0;                                           // continued fraction for the tail
  for (let i = 120; i > 0; i--) f = i / (z + f);
  return Math.exp(-z * z / 2) / Math.sqrt(2 * Math.PI) / (z + f);
}

function pGoneRaw(price, N, end) {
  const sd = Math.max(0.5, SPREAD.c + SPREAD.d * Math.min(price, CURVE_MAX));
  const sf = n => upperTail((n - 0.5 - price) / sd);
  const here = sf(N);
  return here < 1e-300 ? 1 : Math.min(1, Math.max(0, 1 - sf(end) / here));
}

function pGone(pos, price, N, end) {
  if (end <= N + 1) return 0;
  const p = Math.min(0.995, Math.max(0.005, pGoneRaw(price, N, end)));
  const z = RECAL.a + RECAL.b * Math.log(p / (1 - p)) + (pos === 'RB' || pos === 'WR' ? RECAL.rbwr : 0);
  return 1 / (1 + Math.exp(-z));
}

// first name with at least an even chance that he or someone ahead is there
function likelyLeft(rows, N, end, pos) {
  let none = 1;
  for (const r of rows) { none *= pGone(pos, r.room, N, end); if (none <= 0.5) return r.name; }
  return null;
}

// How many at each position count as starter-grade: T x starters, plus each
// flex slot's T split between its RB and WR (all to QB if a QB may fill it).
function starterGrade(T, starters, flexSlots) {
  const g = { QB: 0, RB: 0, WR: 0, TE: 0 };
  for (const p of Object.keys(g)) g[p] = T * (starters[p] || 0);
  for (const f of flexSlots) {
    const to = f.includes('QB') ? ['QB'] : f.filter(p => p === 'RB' || p === 'WR');
    for (const p of (to.length ? to : f)) g[p] += T / (to.length ? to.length : f.length);
  }
  for (const p of Object.keys(g)) g[p] = Math.round(g[p]);
  return g;
}

// players: every player with a board ADP {name, pos, team, board, room};
// taken: Set of names. Returns one plain object per position.
function scarcityFacts(players, taken, N, slot, { T, rounds, starters, flexSlots, owner }) {
  const h = horizons(N, slot, T, rounds, owner);
  const order = (a, b) => a.board - b.board || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0);
  const grade = starterGrade(T, starters, flexSlots);
  const out = { pick: N, next: h.F, later: h.H, pair: h.F !== null && h.F !== h.H, positions: {} };
  for (const pos of ['QB', 'RB', 'WR', 'TE']) {
    const all = players.filter(p => p.pos === pos).sort(order);
    const top = new Set(all.slice(0, grade[pos]).map(p => p.name));
    const g2 = grade[pos] + T * (starters[pos] || 0);
    const second = new Set(all.slice(grade[pos], g2).map(p => p.name));
    const teams = new Set(), lead = new Set();
    if (pos === 'RB') for (const p of all) if (p.team && !teams.has(p.team)) { teams.add(p.team); lead.add(p.name); }
    const av = all.filter(p => !taken.has(p.name));
    const count = S => { const z = av.filter(p => S.has(p.name));
      return { now: z.length, later: h.H === null ? null : z.reduce((s, p) => s + 1 - pGone(pos, p.room, N, h.H), 0) }; };
    const A = av[0] || null;
    out.positions[pos] = {
      best: A && A.name, bestAdp: A && A.board,
      goneByNext: A && h.F !== null ? pGone(pos, A.room, N, h.F) : null,
      goneByLater: A && h.H !== null ? pGone(pos, A.room, N, h.H) : null,
      likelyLater: h.H === null ? null : likelyLeft(av, N, h.H, pos),
      gradeSize: grade[pos], grade: count(top), tier2Size: g2, tier2: count(second), lead: pos === 'RB' ? count(lead) : null,
    };
  }
  return out;
}

module.exports = { horizons, upperTail, pGoneRaw, pGone, likelyLeft, starterGrade, scarcityFacts };
