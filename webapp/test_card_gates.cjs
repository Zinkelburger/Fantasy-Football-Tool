// The card's gates, one switch at a time and in every combination.
// Each gate in data/draft_rules.json is its own pure function in app.js
// (gateNoBackupQb, gateNoBackupTe, gateNoQbBeforeRound, gateUnrankedNotFirst,
// gateRosterCaps, gateTeHeldBeforePrice, gateFillStartingSlots,
// gateQbByRound, gateTeByRound). This file checks decisionCard() against an
// independent, deliberately plain reference written from the rule
// statements, on real 2026 draft states and edge states, for all 2^7
// combinations of the seven lineup switches. Another implementation (the
// backtest's port) can be checked the same way: feed it these states and
// compare its top to referenceTop().
// Run: node --test webapp/test_card_gates.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const app = require('./app.js');

const RULES = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'data', 'draft_rules.json'), 'utf8'));
const BOARD = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'board_2026_std.json'), 'utf8'));
const DRAFT = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'draft_2026_picks.json'), 'utf8'));
const SWITCHES = ['fill_starting_slots', 'no_backup_qb_first', 'no_backup_te_first', 'no_qb_before_round',
  'qb_by_round', 'unranked_not_first', 'roster_caps'];
const clone = o => JSON.parse(JSON.stringify(o));
function withSwitches(on, mod = {}) {
  const r = clone(RULES);
  for (const rule of r.rules) {
    if (SWITCHES.includes(rule.id)) rule.enabled = on.has(rule.id);
    if (mod[rule.id]) Object.assign(rule, mod[rule.id]);
  }
  return r;
}
const data = players => ({ players, gems: {}, contentHash: 'sha256:x', format: 'STD', rankSources: {} });

/* ---------- the reference: plain code from the rule statements ---------- */
function referenceTop(state, players, s, rules) {
  const on = id => rules.rules.some(r => r.id === id && r.enabled);
  const param = (id, k, d) => { const r = rules.rules.find(x => x.id === id); return r && r.params && r.params[k] !== undefined ? r.params[k] : d; };
  const starters = Object.assign({ QB: 1, RB: 2, WR: 2, TE: 1, K: 1, DST: 1 }, s.starters || {});
  const flex = s.flex === undefined ? 1 : s.flex;
  const have = {};
  for (const m of state.mine) if (m.pos !== 'UNK') have[m.pos] = (have[m.pos] || 0) + 1;
  const taken = new Set([...state.picks, ...state.mine].map(x => x.name));
  const made = state.picks.length;
  const total = s.teams * s.rounds;
  let pick = null;
  let left = 0;
  for (let n = 1; n <= total; n++) {
    if (app.snakeTeamForPick(n, s.teams) !== s.slot) continue;
    if (n > made) { left++; if (pick === null) pick = n; }
  }
  if (pick !== made + 1) return { notOnClock: true };
  const round = Math.ceil(pick / s.teams);
  const price = p => (typeof p.price === 'number' && p.price > 0 ? p.price : 250);
  const avail = players.filter(p => !taken.has(p.name) && ['QB', 'RB', 'WR', 'TE'].includes(p.pos))
    .sort((a, b) => price(a) - price(b) || (a.name < b.name ? -1 : 1));
  const open = {};
  for (const pos of ['QB', 'RB', 'WR', 'TE', 'DST', 'K']) if ((starters[pos] || 0) > (have[pos] || 0)) open[pos] = starters[pos] - (have[pos] || 0);
  const extra = ['RB', 'WR'].reduce((n, pos) => n + Math.max(0, (have[pos] || 0) - (starters[pos] || 0)), 0);
  if (flex - extra > 0) open.FLEX = flex - extra;
  const openTotal = Object.values(open).reduce((a, b) => a + b, 0);
  const flexOpen = ['RB', 'WR'].reduce((n, p) => n + (have[p] || 0), 0) < (starters.RB || 0) + (starters.WR || 0) + flex;
  const anyOpen = ['QB', 'RB', 'WR', 'TE'].some(p => (have[p] || 0) < (starters[p] || 0)) || flexOpen;
  const caps = param('roster_caps', 'caps', { QB: 2, RB: 6, WR: 6, TE: 2 });
  const gated = p => {
    const g = [];
    for (const [pos, id] of [['QB', 'no_backup_qb_first'], ['TE', 'no_backup_te_first']]) {
      if (on(id) && p.pos === pos && (have[pos] || 0) >= (starters[pos] || 1) && !(param(id, 'whileSlotOpen', false) && !anyOpen)) g.push(id);
    }
    if (on('no_qb_before_round') && p.pos === 'QB' && round < param('no_qb_before_round', 'round', 4)) g.push('no_qb_before_round');
    if (on('unranked_not_first') && (p.priceSrc || 'board') !== 'board') g.push('unranked_not_first');
    if (on('roster_caps') && caps[p.pos] && (have[p.pos] || 0) >= caps[p.pos]) g.push('roster_caps');
    return g;
  };
  const firstClean = list => list.find(p => !gated(p).length) || list[0] || null;
  if (on('fill_starting_slots') && openTotal > 0 && left <= openTotal) {
    const fill = avail.filter(p => open[p.pos] || (open.FLEX && ['RB', 'WR'].includes(p.pos)));
    if (['QB', 'RB', 'WR', 'TE', 'FLEX'].some(p => open[p])) return { top: (firstClean(fill) || {}).name || null, why: 'forced' };
    return { top: open.DST ? 'D/ST' : 'Kicker', why: 'forced tail' };
  }
  if (on('qb_by_round') && open.QB && round >= param('qb_by_round', 'round', 6)) return { top: firstClean(avail.filter(p => p.pos === 'QB')).name, why: 'qb deadline' };
  if (on('te_by_round') && open.TE && round >= param('te_by_round', 'round', 10)) return { top: firstClean(avail.filter(p => p.pos === 'TE')).name, why: 'te deadline' };
  const clean = avail.find(p => !gated(p).length);
  if (clean) return { top: clean.name, why: 'board' };
  const onlyUnranked = avail.find(p => { const g = gated(p); return g.length && g.every(x => x === 'unranked_not_first'); });
  return { top: (onlyUnranked || avail[0] || {}).name || null, why: 'relaxed' };
}

/* ---------- the states: every 2026 turn, plus edge states ---------- */
const S = { teams: 12, rounds: 16, slot: 11, scoring: 'STD' };
const matched = DRAFT.picks.map(p => {
  const m = app.fuzzyMatchPlayer(p.player, BOARD.players);
  const bp = m && BOARD.players.find(x => x.name === m);
  return { overall: p.overall, name: m || p.player, pos: bp ? bp.pos : p.pos };
});
function stateAt(N) {
  const picks = matched.filter(p => p.overall < N).map(p => ({ name: p.name, pos: p.pos }));
  return { picks, mine: picks.filter((p, i) => app.snakeTeamForPick(i + 1, S.teams) === S.slot) };
}
const turns = app.myTurns(S.slot, S.teams, S.rounds);
function states() {
  const out = turns.map(t => ({ label: `2026 turn ${t}`, st: stateAt(t), players: BOARD.players }));
  // No QB at round 6 and later (drop his QB): the deadline bites.
  for (const t of [59, 62, 83]) {
    const st = stateAt(t);
    st.mine = st.mine.filter(m => m.pos !== 'QB');
    out.push({ label: `no QB at ${t}`, st, players: BOARD.players });
  }
  // Starter QB and TE already rostered: the backup gates bite.
  for (const t of [35, 59, 107]) {
    const st = stateAt(t);
    st.mine = st.mine.concat([{ name: 'Own QB', pos: 'QB' }, { name: 'Own TE', pos: 'TE' }]);
    out.push({ label: `QB+TE rostered at ${t}`, st, players: BOARD.players });
  }
  // A cheap QB in round 2: no_qb_before_round bites.
  {
    const players = clone(BOARD.players);
    const st = stateAt(14);
    const qb = players.find(p => p.pos === 'QB' && !st.picks.some(x => x.name === p.name));
    qb.price = 1;
    out.push({ label: 'cheap QB round 2', st, players });
  }
  // ...and in round 4, the first round it may go first.
  {
    const players = clone(BOARD.players);
    const st = stateAt(38);
    st.mine = st.mine.filter(m => m.pos !== 'QB');
    const qb = players.find(p => p.pos === 'QB' && !st.picks.some(x => x.name === p.name));
    qb.price = 1;
    out.push({ label: 'cheap QB round 4', st, players });
  }
  // The cheapest player left has no FFC ADP: unranked_not_first bites.
  {
    const players = clone(BOARD.players);
    const st = stateAt(38);
    const u = players.find(p => p.priceSrc !== 'board' && !st.picks.some(x => x.name === p.name));
    u.price = 2;
    out.push({ label: 'cheap unranked', st, players });
  }
  // Six RBs rostered: roster_caps bites.
  {
    const st = stateAt(83);
    st.mine = st.mine.filter(m => m.pos !== 'RB').concat(Array.from({ length: 6 }, (_, i) => ({ name: `Own RB${i}`, pos: 'RB' })));
    out.push({ label: 'RB cap', st, players: BOARD.players });
  }
  // A player of unknown position on the roster fills nothing.
  {
    const st = stateAt(182);
    st.mine = st.mine.map(m => (m.pos === 'DST' ? { name: m.name, pos: 'UNK' } : m));
    out.push({ label: 'unknown-position pick at 182', st, players: BOARD.players });
  }
  return out;
}

test('each gate function returns its reason only when its switch is on', () => {
  const all = new Set(SWITCHES);
  const R = r => app.rulesIndex(r);
  const ctx = (rules, over = {}) => Object.assign({ R: R(rules), round: 2, pick: 14, myCounts: { QB: 1, TE: 1, RB: 6 },
    starters: { QB: 1, RB: 2, WR: 2, TE: 1, K: 1, DST: 1 }, openSlots: ['WR'], price: p => p.price }, over);
  const qb = { name: 'Q', pos: 'QB', price: 20, priceSrc: 'board' };
  const te = { name: 'T', pos: 'TE', price: 20, priceSrc: 'board' };
  const rb = { name: 'R', pos: 'RB', price: 20, priceSrc: 'sleeper' };
  const cases = [
    ['no_backup_qb_first', app.gateNoBackupQb, qb, 'backup QB — never first'],
    ['no_backup_te_first', app.gateNoBackupTe, te, 'backup TE — never first'],
    ['no_qb_before_round', app.gateNoQbBeforeRound, qb, 'QB before round 4 — not first'],
    ['unranked_not_first', app.gateUnrankedNotFirst, rb, 'no FFC ADP — not first'],
    ['roster_caps', app.gateRosterCaps, rb, 'RB cap of 6 reached — not first'],
  ];
  for (const [id, fn, p, text] of cases) {
    assert.equal(fn(ctx(withSwitches(all)), p), text, `${id} on`);
    const off = new Set(all); off.delete(id);
    assert.equal(fn(ctx(withSwitches(off)), p), null, `${id} off`);
  }
  // Off by default, its own switch: the TE price gate.
  const teLate = { name: 'T2', pos: 'TE', price: 80, priceSrc: 'board' };
  const c6 = { round: 6, pick: 70, myCounts: {} };
  assert.equal(app.gateTeHeldBeforePrice(ctx(RULES, c6), teLate), null);
  assert.equal(app.gateTeHeldBeforePrice(ctx(withSwitches(all, { te_rounds_held_before_price: { enabled: true } }), c6), teLate),
    'TE in rounds 5-9 before his price — not first');
  // Slot gates.
  assert.equal(app.gateFillStartingSlots(R(withSwitches(all)), 3, 3), true);
  assert.equal(app.gateFillStartingSlots(R(withSwitches(all)), 3, 4), false, 'one pick to spare is not forced');
  assert.equal(app.gateFillStartingSlots(R(withSwitches(new Set())), 3, 3), false);
  assert.equal(app.gateQbByRound(R(withSwitches(all)), { QB: 1 }, 6), true);
  assert.equal(app.gateQbByRound(R(withSwitches(all)), { QB: 1 }, 5), false);
  assert.equal(app.gateQbByRound(R(withSwitches(all)), {}, 9), false, 'only with the QB slot empty');
  assert.equal(app.gateQbByRound(R(withSwitches(new Set())), { QB: 1 }, 9), false);
  assert.equal(app.gateTeByRound(R(RULES), { TE: 1 }, 12), false, 'te_by_round ships off');
  assert.equal(app.gateTeByRound(R(withSwitches(all, { te_by_round: { enabled: true } })), { TE: 1 }, 10), true);
});

test('the card matches the reference for every combination of the seven lineup switches', () => {
  const S2 = states();
  let compared = 0;
  for (let mask = 0; mask < (1 << SWITCHES.length); mask++) {
    const on = new Set(SWITCHES.filter((_, i) => mask & (1 << i)));
    const rules = withSwitches(on);
    for (const { label, st, players } of S2) {
      const ref = referenceTop(st, players, S, rules);
      if (ref.notOnClock) continue;
      const c = app.decisionCard(st, data(players), S, rules);
      if (c.problem) continue;
      assert.equal(c.top, ref.top, `${label} with [${[...on].join(', ') || 'no gates'}]: card ${c.top} (${c.topWhy}), reference ${ref.top} (${ref.why})`);
      // Whatever goes first passes every enabled gate, or the row says why not.
      const top = c.rows[0];
      if (!top.placeholder && top.gates.length) assert.ok(top.gates.every(g => g.startsWith('overridden — ')), `${label}: ${top.gates}`);
      compared++;
    }
  }
  assert.ok(compared > 128 * 20, `compared ${compared} states`);
});

test('an off-board pick of unknown position never fills a slot (the 2026 kicker bug)', () => {
  // Review 2026-11-29 §2 bug 1: an off-board drafted player counted as the
  // kicker, so the card stopped forcing one and the draft ended without.
  const st = stateAt(179);
  st.mine = st.mine.concat([{ name: 'Some Off-Board Rookie', pos: 'UNK' }]);
  st.picks = st.picks.concat([]);
  const c = app.decisionCard(st, data(BOARD.players), S, RULES);
  assert.deepEqual(c.forced, ['DST', 'K'], 'both K and D/ST still open');
  assert.match(c.openSlots.text, /position unknown, not counted: Some Off-Board Rookie/);
  // The position comes from the feed's own words ("Raiders D/ST") or from you.
  assert.equal(app.feedPos('Raiders D/ST', {}), 'DST');
  assert.equal(app.feedPos('Trey Smack', {}), 'UNK');
  assert.equal(app.feedPos('Trey Smack', { 'Trey Smack': 'K' }), 'K');
});
