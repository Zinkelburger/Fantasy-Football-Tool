// The decision card, the pre-pick check, Ask AI's cache/carry-forward and
// the draft log. Pure functions only — no DOM, no network, no model.
// Run: node --test webapp/test_decision_card.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const crypto = require('node:crypto');
const app = require('./app.js');

const RULES = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'data', 'draft_rules.json'), 'utf8'));
const clone = o => JSON.parse(JSON.stringify(o));
// A copy of the shipped rules with some flags/params changed.
function rules(mod = {}) {
  const r = clone(RULES);
  for (const [id, v] of Object.entries(mod.rules || {})) {
    const rule = r.rules.find(x => x.id === id);
    assert.ok(rule, `no rule ${id}`);
    if (v.enabled !== undefined) rule.enabled = v.enabled;
    rule.params = Object.assign({}, rule.params, v.params || {});
  }
  Object.assign(r.card, mod.card || {});
  return r;
}

// The four strategy gates the 2026-11-30 verdict switched off, switched
// back on: their behaviour is still tested, because the owner can turn
// each on (Settings → Draft / the setup card).
const STRATEGY = ['no_backup_qb_first', 'no_backup_te_first', 'no_qb_before_round', 'qb_by_round'];
const GATES_ON = rules({ rules: Object.fromEntries(STRATEGY.map(id => [id, { enabled: true }])) });

// A synthetic 12-team board: 192 players priced 1..192, positions cycling,
// 32 NFL teams, bots rank by price.
const POS = ['RB', 'WR', 'RB', 'WR', 'QB', 'TE', 'WR', 'RB'];
const TEAMS = ['ARI', 'ATL', 'BAL', 'BUF', 'CAR', 'CHI', 'CIN', 'CLE', 'DAL', 'DEN', 'DET', 'GB', 'HOU', 'IND', 'JAX', 'KC',
  'LAC', 'LAR', 'LV', 'MIA', 'MIN', 'NE', 'NO', 'NYG', 'NYJ', 'PHI', 'PIT', 'SEA', 'SF', 'TB', 'TEN', 'WAS'];
function board() {
  return Array.from({ length: 192 }, (_, i) => ({
    name: `P${String(i + 1).padStart(3, '0')} ${POS[i % 8]}`, pos: POS[i % 8], team: TEAMS[(i * 7) % 32], bye: String(5 + (i % 9)),
    rank: String(i + 1), rankNum: i + 1, adp: String(i + 1), espn: String(i + 1), sleeper: String(i + 1),
    price: i + 1, priceSrc: 'board', priceFallback: false,
  }));
}
const S12 = { teams: 12, rounds: 16, slot: 6, scoring: 'STD' };
// Picks in price order up to `made`; yours are the snake picks of `slot`.
function stateAt(players, made, s = S12) {
  const order = players.slice().sort((a, b) => a.price - b.price);
  const picks = order.slice(0, made).map(p => ({ name: p.name, pos: p.pos }));
  const mine = picks.filter((p, i) => app.snakeTeamForPick(i + 1, s.teams) === s.slot);
  return { picks, mine };
}
const D = (players, gems = {}) => ({ players, gems, contentHash: 'sha256:abc', format: 'STD',
  rankSources: { board_source: 'Fixture', fetched_at: '2026-09-01T00:00:00Z' } });

test('sha256 matches node crypto, including non-ASCII', () => {
  for (const s of ['', 'abc', 'Ja\'Marr Chase — ✔ ✘', 'x'.repeat(1000)]) {
    assert.equal(app.sha256Hex(s), crypto.createHash('sha256').update(s).digest('hex'));
  }
});

test('the card is deterministic: same call twice, shuffled board, no clock or randomness', () => {
  const players = board();
  const st = stateAt(players, 29);
  const a = app.decisionCard(st, D(players), S12, RULES);
  const b = app.decisionCard(st, D(players), S12, RULES);
  assert.deepEqual(a, b);
  assert.equal(app.renderCardHtml(a), app.renderCardHtml(b));
  // Board order does not matter (ties: price, then name).
  const shuffled = players.slice().reverse();
  for (let i = 0; i < shuffled.length; i += 7) shuffled.push(shuffled.splice(i, 1)[0]);
  const c = app.decisionCard({ picks: st.picks, mine: st.mine.slice().reverse() }, D(shuffled), S12, RULES);
  assert.equal(app.canonicalJson(c), app.canonicalJson(a));
  assert.equal(app.renderCardHtml(c), app.renderCardHtml(a));
  // Run the same code where Date, Math.random and performance throw: nothing changes.
  const src = fs.readFileSync(path.join(__dirname, 'app.js'), 'utf8');
  const boom = () => { throw new Error('wall clock or randomness used'); };
  const FakeDate = function () { boom(); };
  FakeDate.now = boom;
  const sandbox = { module: { exports: {} }, TextEncoder, Date: FakeDate,
    Math: Object.assign(Object.create(Math), { random: boom }), performance: { now: boom } };
  vm.createContext(sandbox);
  vm.runInContext(src, sandbox);
  const inVm = sandbox.module.exports.decisionCard(clone(st), clone(D(players)), clone(S12), clone(RULES));
  assert.equal(sandbox.module.exports.canonicalJson(inVm), app.canonicalJson(a));
});

test('the card is the top plus a position spread, with every row field filled from data', () => {
  const players = board();
  const c = app.decisionCard(stateAt(players, 29), D(players), S12, RULES);
  assert.equal(c.pick, 30);
  assert.equal(c.onClock, true);
  const count = pos => c.rows.filter(r => r.pos === pos && !r.backup).length;
  assert.deepEqual([count('RB'), count('WR'), count('QB'), count('TE')], [3, 3, 2, 2], 'roster is context, never a filter');
  assert.ok(c.rows.filter(r => r.backup).every(r => /^backs up your /.test(r.backup)), 'plus your RBs\' direct backups');
  assert.equal(c.rows[0].name, c.top);
  for (const r of c.rows) {
    for (const k of ['vs', 'depth', 'priceText', 'injury', 'warnings', 'gates', 'gateIds']) assert.ok(k in r, k);
    for (const k of ['marks', 'conflicts', 'score', 'parts', 'waitPts', 'lasts']) assert.ok(!(k in r), `no ${k}: marks, score terms and the wait cost are gone`);
  }
  for (const k of ['waits', 'runs', 'next']) assert.ok(!(k in c), k);
  assert.equal(c.footer.rules, RULES.version);
  assert.equal(c.footer.contentHash, 'abc');
  // Not on the clock: a preview at your next pick, opponents simulated.
  const p = app.decisionCard(stateAt(players, 25), D(players), S12, RULES);
  assert.equal(p.onClock, false);
  assert.equal(p.pick, 30);
  assert.equal(p.sim.before.length, 4);
});

// A tiny league for the forcing arithmetic: 2 teams, 7 rounds, one of each
// starter and no flex — 6 starting slots for 7 picks (slot 1 picks 1, 4,
// 5, 8, 9, 12, 13).
const TINY = { teams: 2, rounds: 7, slot: 1, scoring: 'STD',
  starters: { QB: 1, RB: 1, WR: 1, TE: 1, K: 1, DST: 1 }, flex: 0 };
const tinyState = (made, mine) => ({ picks: board().slice(0, made).map(p => ({ name: p.name, pos: p.pos })), mine });

test('forcing: picks left == open starting slots + 1 is not forced, but the slots are counted and tagged', () => {
  const players = board().slice(60);
  const c = app.decisionCard(tinyState(0, []), D(players), TINY, RULES);
  assert.equal(c.myLeft, 7);
  assert.deepEqual(c.forced, []);
  assert.equal(c.openSlots.total, 6);
  assert.equal(c.openSlots.text, 'Open starting spots: QB, RB, WR, TE, D/ST, K · 7 picks left');
  assert.ok(!c.rows.some(r => r.pos === 'K' || r.pos === 'DST'), 'K/D-ST stay off the card before the forced point');
  for (const pos of ['QB', 'RB', 'WR', 'TE']) {
    assert.ok(c.menu.some(r => r.pos === pos), pos);
    assert.ok(c.menu.filter(r => r.pos === pos).every(r => r.fit === 'starts'), `every ${pos} on the menu would start`);
  }
  assert.match(app.renderCardHtml(c), /Open starting spots: QB, RB, WR, TE, D\/ST, K · 7 picks left/);
  assert.doesNotMatch(app.renderCardHtml(c), /Every pick left has to fill/);
  // Same arithmetic one pick later with a bench RB: 6 left, 5 open — still +1.
  const c2 = app.decisionCard(tinyState(3, [{ name: 'R1', pos: 'RB' }]), D(players), TINY, RULES);
  assert.equal(c2.myLeft, 6);
  assert.equal(c2.openSlots.total, 5);
  assert.deepEqual(c2.forced, []);
});

test('forcing: picks left == open starting slots puts an open field position first, K/D-ST last', () => {
  const players = board().slice(60);
  // Two RBs (one is bench, no flex here): QB, WR, TE, K, D/ST open; 5 picks left.
  const mine = [{ name: 'R1', pos: 'RB' }, { name: 'R2', pos: 'RB' }];
  const c = app.decisionCard(tinyState(4, mine), D(players), TINY, RULES);
  assert.equal(c.pick, 5);
  assert.equal(c.myLeft, 5);
  assert.deepEqual(c.forced, ['QB', 'WR', 'TE', 'DST', 'K']);
  assert.ok(['QB', 'WR', 'TE'].includes(c.rows[0].pos), `top fills an open field slot, got ${c.rows[0].pos}`);
  assert.match(c.topWhy, /^forced: 5 picks left for 5 open starting slots \(QB, WR, TE, D\/ST, K\)/);
  assert.deepEqual(c.rows.filter(r => r.placeholder).map(r => r.pos), ['DST', 'K'], 'K and D/ST listed, not first');
  // On screen it is said plainly, once, with what to do about K and D/ST.
  assert.match(app.renderCardHtml(c), /Open starting spots: QB, WR, TE, D\/ST, K · 5 picks left\. Every pick left has to fill one of these\. D\/ST: the defense whose week 1 opponent has the lowest implied total\. K: any kicker\./);
  // The forced top is the first on the board among open-position players.
  const best = c.rows.filter(r => !r.placeholder && ['QB', 'WR', 'TE'].includes(r.pos) && !r.gates.length)
    .sort((a, b) => a.price - b.price)[0];
  assert.equal(c.top, best.name);
  // Only the tail left: K/D-ST in the tail order.
  const full = [...mine, { name: 'Q', pos: 'QB' }, { name: 'W', pos: 'WR' }, { name: 'T', pos: 'TE' }];
  const tailOnly = app.decisionCard(tinyState(11, full), D(players), TINY, RULES);
  assert.equal(tailOnly.myLeft, 2);
  assert.deepEqual(tailOnly.forced, ['DST', 'K']);
  assert.equal(tailOnly.top, 'D/ST');
  const last = app.decisionCard(tinyState(12, [...full, { name: 'Bears D/ST', pos: 'DST' }]), D(players), TINY, RULES);
  assert.equal(last.pick, 13);
  assert.deepEqual(last.forced, ['K']);
  assert.equal(last.rows[0].pos, 'K');
  // A forced D/ST that he takes is not a divergence.
  assert.equal(app.divergenceFor(tailOnly, 'Raiders D/ST', 'DST', null), null);
  // Rule off: nothing is forced.
  const off = app.decisionCard(tinyState(4, mine), D(players), TINY, rules({ rules: { fill_starting_slots: { enabled: false } } }));
  assert.deepEqual(off.forced, []);
});

test('forcing counts the flex: extra RB/WR fill it, an empty flex is an open slot', () => {
  const s = { teams: 2, rounds: 5, slot: 1, scoring: 'STD', starters: { QB: 0, RB: 1, WR: 1, TE: 0, K: 0, DST: 0 }, flex: 1 };
  const players = board().slice(60);
  const withExtra = app.decisionCard(tinyState(0, []), D(players), s, RULES);
  assert.equal(withExtra.openSlots.text, 'Open starting spots: RB, WR, flex · 5 picks left');
  const flexOnly = app.decisionCard({ picks: board().slice(0, 4).map(p => ({ name: p.name, pos: p.pos })),
    mine: [{ name: 'R1', pos: 'RB' }, { name: 'W1', pos: 'WR' }] }, D(players), { ...s, rounds: 3 }, RULES);
  // Slot 1 of 2 in 3 rounds picks 1, 4, 5: at pick 5, 1 left for the flex.
  assert.equal(flexOnly.pick, 5);
  assert.deepEqual(flexOnly.forced, ['FLEX']);
  assert.ok(['RB', 'WR'].includes(flexOnly.rows[0].pos));
  const filled = app.decisionCard({ picks: board().slice(0, 4).map(p => ({ name: p.name, pos: p.pos })),
    mine: [{ name: 'R1', pos: 'RB' }, { name: 'R2', pos: 'RB' }, { name: 'W1', pos: 'WR' }] }, D(players), { ...s, rounds: 3 }, RULES);
  assert.equal(filled.openSlots, null, 'a third RB fills the flex');
});

test('qb_by_round (off in the shipped file): switched on, from round 6 with no QB the first QB goes first', () => {
  const players = board();
  const st = stateAt(players, 66);              // slot 6 picks 67 in round 6
  st.mine = st.mine.filter(m => m.pos !== 'QB');
  assert.doesNotMatch(app.decisionCard(st, D(players), S12, RULES).topWhy, /qb_by_round/, 'off as shipped');
  const c = app.decisionCard(st, D(players), S12, GATES_ON);
  assert.equal(c.round, 6);
  assert.equal(c.rows[0].pos, 'QB');
  assert.equal(c.topWhy, 'no QB yet in round 6 — gate qb_by_round: have your QB by round 6');
  const r5 = stateAt(players, 53);              // pick 54, round 5
  r5.mine = r5.mine.filter(m => m.pos !== 'QB');
  assert.doesNotMatch(app.decisionCard(r5, D(players), S12, GATES_ON).topWhy, /qb_by_round/);
  const off = app.decisionCard(st, D(players), S12, RULES);
  assert.doesNotMatch(off.topWhy, /qb_by_round/);
  const teOn = rules({ rules: { te_by_round: { enabled: true } } });
  const st10 = stateAt(players, 114);           // slot 6, round 10 (pick 115)
  st10.mine = st10.mine.filter(m => m.pos !== 'TE');
  if (!st10.mine.some(m => m.pos === 'QB')) st10.mine.push({ name: 'Own QB', pos: 'QB' });
  const te = app.decisionCard(st10, D(players), S12, teOn);
  if (!te.forced.length) assert.equal(te.rows[0].pos, 'TE');
});

test('an unranked (fallback-priced) player is never the top recommendation', () => {
  const players = board();
  const u = players[5];               // a cheap price: he would score highest
  Object.assign(u, { rank: '—', rankNum: 9999, adp: '', priceSrc: 'sleeper', priceFallback: true, price: 4 });
  const st = stateAt(players.filter(p => p !== u), 29);
  const c = app.decisionCard(st, D(players), S12, RULES);
  const row = c.rows.find(r => r.name === u.name);
  assert.ok(row, 'still listed');
  assert.equal(row.fallback, true);
  assert.match(row.priceText, /^no ADP · priced Sleeper 4 \(round 1\)$/);
  assert.ok(row.warnings.includes('no FFC ADP · priced Sleeper 4 (round 1)'), row.warnings.join());
  assert.deepEqual(row.gateIds, ['unranked_not_first']);
  assert.notEqual(c.top, u.name);
  assert.match(c.topWhy, /no FFC ADP/);
  assert.match(c.order, /1 row has no FFC ADP and is placed by Sleeper \(1\), as its row says\./, 'the card says when it mixes sources');
  const off = app.decisionCard(st, D(players), S12, rules({ rules: { unranked_not_first: { enabled: false } } }));
  assert.equal(off.top, u.name, 'with the gate off he leads');
});

test('backup QB/TE gates (off as shipped): switched on, a backup is listed but never first', () => {
  const players = board();
  const st = stateAt(players, 29);
  const qbs = players.filter(p => p.pos === 'QB' && !st.picks.some(x => x.name === p.name));
  st.mine = st.mine.concat([{ name: 'Starter QB', pos: 'QB' }]);
  // Make the next QB a huge value so he would lead on score.
  qbs[0].price = 2;
  const c = app.decisionCard(st, D(players), S12, GATES_ON);
  const q = c.rows.find(r => r.name === qbs[0].name);
  assert.ok(q, 'listed');
  assert.equal(q.gates[0], 'backup QB — never first');
  assert.notEqual(c.top, q.name);
  const loose = app.decisionCard(st, D(players), S12, rules({ rules: Object.assign(Object.fromEntries(STRATEGY.map(id => [id, { enabled: true }])), { no_backup_qb_first: { enabled: true, params: { whileSlotOpen: true } } }) }));
  assert.match(loose.rows.find(r => r.name === q.name).gates.join(), /backup QB — not first while .* open/);
  const off = app.decisionCard(st, D(players), S12, rules({ rules: Object.assign(Object.fromEntries(STRATEGY.map(id => [id, { enabled: true }])), { no_backup_qb_first: { enabled: false } }) }));
  assert.deepEqual(off.rows.find(r => r.name === q.name).gateIds, ['no_qb_before_round'], 'only the round-3 gate is left');
  const both = app.decisionCard(st, D(players), S12, RULES);
  assert.equal(both.top, q.name, 'switched off, the board decides');
  // The TE switch is its own: a backup TE.
  const teSt = stateAt(players, 29);
  teSt.mine = teSt.mine.concat([{ name: 'Starter TE', pos: 'TE' }]);
  const te = players.find(p => p.pos === 'TE' && !teSt.picks.some(x => x.name === p.name));
  te.price = 1.5;
  assert.notEqual(app.decisionCard(teSt, D(players), S12, GATES_ON).top, te.name);
  assert.equal(app.decisionCard(teSt, D(players), S12, RULES).top, te.name, 'as shipped the board decides');
});

test('board order is the default: the top is the cheapest player no gate holds back', () => {
  const players = board();
  for (const made of [0, 29, 77, 101]) {
    const st = stateAt(players, made);
    const c = app.decisionCard(st, D(players), S12, RULES);
    if (/qb_by_round|^forced/.test(c.topWhy)) continue;   // the QB deadline / forcing gates are tested elsewhere
    const avail = players.filter(p => !st.picks.some(x => x.name === p.name));
    const cleanest = c.rows.concat([]).filter(r => !r.placeholder && !r.gates.length).sort((a, b) => a.price - b.price || (a.name < b.name ? -1 : 1))[0];
    assert.equal(c.top, cleanest.name, `pick ${c.pick}`);
    // Nobody cheaper and gate-clean was left off the card.
    const cheaper = avail.filter(p => p.price < cleanest.price).map(p => p.name);
    for (const n of cheaper) assert.ok(c.rows.some(r => r.name === n && r.gates.length) || !c.rows.some(r => r.name === n) && st.mine.length >= 0);
    assert.match(c.order, /^Order: your board \(FFC std ADP\), then name\.$/);
    const html = app.renderCardHtml(c);
    assert.ok(!html.includes('>Score</th>'), 'no Score column: there are no score terms');
    assert.ok(html.includes('For you') && html.includes('Gone by&nbsp;#') && !/wait/i.test(html), 'the chance he is gone replaces the wait cost');
  }
});

test('no_qb_before_round (off as shipped): switched on, a QB is listed but not first before round 4', () => {
  const players = board();
  const st = stateAt(players, 18);                 // slot 6 is on the clock at pick 19, round 2
  const qb = players.find(p => p.pos === 'QB' && !st.picks.some(x => x.name === p.name));
  qb.price = 1;                                    // the cheapest player left
  const c = app.decisionCard(st, D(players), S12, GATES_ON);
  const row = c.rows.find(r => r.name === qb.name);
  assert.ok(row, 'still listed');
  assert.ok(row.gates.includes('QB before round 4 — not first'));
  assert.notEqual(c.top, qb.name);
  const r4 = stateAt(players, 41);                  // slot 6, round 4 (pick 43)
  const qb4 = players.find(p => p.pos === 'QB' && !r4.picks.some(x => x.name === p.name) && !r4.mine.some(x => x.name === p.name));
  r4.mine = r4.mine.filter(m => m.pos !== 'QB');
  qb4.price = 1;
  const c4 = app.decisionCard(r4, D(players), S12, GATES_ON);
  assert.equal(c4.round, 4);
  assert.equal(c4.top, qb4.name, 'from round 4 the board decides');
  const off = app.decisionCard(st, D(players), S12, RULES);
  assert.equal(off.top, qb.name);
});

test('the pre-pick check states facts with their source: price, reach, team change, the chance he is gone, roster, board order', () => {
  const players = board();
  const p = players[150];
  Object.assign(p, { rank: '—', rankNum: 9999, priceSrc: 'sleeper', priceFallback: true, teamBoard: 'LAC', team: 'NYG', teamSrc: 'note', teamAsof: '2026-09-04' });
  const st = stateAt(players, 29);
  const chk = app.prePickCheck(st, D(players), S12, RULES, p.name);
  const t = chk.items.map(i => `${i.k}:${i.t}`).join('\n');
  assert.match(t, /warn:no FFC ADP · priced Sleeper 151 \(round 13\)/);
  assert.match(t, /warn:reach of 121 picks \(10\.1 rounds\) against his Sleeper price 151/);
  assert.match(t, /warn:team changed: the FFC board says LAC; note 2026-09-04 says NYG/);
  assert.doesNotMatch(t, /Chance he is gone/, 'no chance without an FFC ADP');
  assert.match(t, /on your roster after this pick; your lineup starts \d \w+/);
  assert.match(t, /info:\d+ available players are ahead of him on your board\./);
  assert.equal(chk.clean, false);
  const top = app.decisionCard(st, D(players), S12, RULES).top;
  const clean = app.prePickCheck(st, D(players), S12, RULES, top);
  assert.match(clean.items.map(i => i.t).join('\n'), /^Pick 30 is .* his FFC ADP [\d.]+\.\nChance he is gone: .* by #43\./);
  assert.equal(app.prePickCheck(st, D(players), S12, RULES, 'Some Kicker').unknown, true);
});

test('warnings are facts with a source, never a verdict word', () => {
  const players = board();
  const st = stateAt(players, 29);
  // A bye clash with a starter, an injury designation, a team change, a fallback price, a reach.
  const mineRows = st.mine.map(m => players.find(p => p.name === m.name));
  const starterBye = mineRows[0].bye;
  const q = players.find(p => !st.picks.some(x => x.name === p.name) && p.pos === 'WR');
  Object.assign(q, { bye: starterBye, injury: { status: 'Questionable', src: 'club injury report', asof: '2027-09-03' } });
  const chk = app.prePickCheck(st, D(players), S12, RULES, q.name);
  const warns = chk.items.filter(i => i.k === 'warn').map(i => i.t);
  assert.ok(warns.some(w => w === `bye week ${starterBye}, same as your starter ${mineRows[0].name} (${mineRows[0].pos}) (byes from the board)`), warns.join('\n'));
  assert.ok(warns.includes('injury designation: Questionable (club injury report, 2027-09-03)'));
  const off = app.prePickCheck(st, D(players), S12, rules({ rules: { bye_clash_warn: { enabled: false } } }), q.name);
  assert.ok(!off.items.some(i => /same as your starter/.test(i.t)), 'bye_clash_warn switches off');
  // Every warning the card can print across a whole draft: no Buy/Fade/verdict words.
  const verdict = /\b(buy|fade|avoid|trap|dead zone|should|never reach|round guide says)\b/i;
  for (const made of [5, 29, 53, 77, 101, 125, 149]) {
    const c = app.decisionCard(stateAt(players, made), D(players), S12, RULES);
    for (const r of c.rows) for (const w of r.warnings) assert.doesNotMatch(w, verdict, w);
  }
});

test('divergence: neutral words, rank on the card, the warnings on what he took', () => {
  const players = board();
  const st = stateAt(players, 29);
  const c = app.decisionCard(st, D(players), S12, RULES);
  assert.equal(app.divergenceFor(c, c.top, c.rows[0].pos, null), null);
  const second = c.rows[1];
  const d = app.divergenceFor(c, second.name, second.pos, { items: [{ k: 'warn', t: 'reach of 20 picks (1.7 rounds) against his FFC ADP 50' }] });
  assert.equal(d.text, `You took ${second.name}; the card had ${c.top} first (${second.name} was #2 on the card) — reach of 20 picks (1.7 rounds) against his FFC ADP 50`);
  const off = app.divergenceFor(c, 'Nobody', 'WR', null);
  assert.match(off.text, /\(Nobody was not on the card\)$/);
});

test('every rule entry has an id, a statement, evidence for the UI, params and a flag; the bundle carries this file', () => {
  const kinds = new Set(['gate', 'display']);
  for (const r of RULES.rules) {
    assert.ok(r.id && r.statement && kinds.has(r.kind), JSON.stringify(r));
    assert.equal(typeof r.enabled, 'boolean');
    assert.equal(typeof r.params, 'object');
    assert.ok(typeof r.evidence === 'string' && r.evidence.length > 10, `${r.id}: evidence`);
  }
  const ids = RULES.rules.map(r => r.id).sort();
  assert.deepEqual(ids, ['bye_clash_warn', 'fill_starting_slots', 'no_backup_qb_first', 'no_backup_te_first', 'no_qb_before_round',
    'qb_by_round', 'reach_warn', 'roster_caps', 'te_by_round', 'te_rounds_held_before_price', 'unranked_not_first']);
  assert.ok(!RULES.rules.some(r => /mark|fade|dead_zone|cuff|term|value_vs_pick|wait_cost|bench_weight|qb_timing/.test(r.id)), 'no marks, warnings-from-findings or score terms');
  const t = fs.readFileSync(path.join(__dirname, 'data', 'players-data.js'), 'utf8');
  const bundle = JSON.parse(t.slice(t.indexOf('window.FF_DATA = ') + 17, t.lastIndexOf(';')));
  assert.deepEqual(bundle.rules, RULES, 'rebuild the bundle: .venv-league-sim/bin/python webapp/build_data.py');
  assert.equal(bundle.fmarks, undefined);
  assert.equal(bundle.fmarksByFormat, undefined);
});

test('schema-1 rule ids still drive the same switches (normalizeRules)', () => {
  const legacy = { rules: [
    { id: 'second_qb_te_not_top', kind: 'gate', enabled: true, params: { positions: ['QB'], whileSlotOpen: false } },
    { id: 'open_slot_deadline', kind: 'gate', enabled: true, params: { QB: 7, TE: 10, on: ['QB'] } },
    { id: 'starting_slots_forced', kind: 'gate', enabled: false, params: { tail: ['DST', 'K'] } },
    { id: 'unranked_not_top', kind: 'gate', enabled: true, params: {} },
  ] };
  const R = app.rulesIndex(legacy);
  assert.equal(app.ruleOn(R, 'no_backup_qb_first'), true);
  assert.equal(app.ruleOn(R, 'no_backup_te_first'), false, 'TE was not in positions');
  assert.equal(app.ruleOn(R, 'qb_by_round'), true);
  assert.equal(app.ruleParam(R, 'qb_by_round', 'round'), 7);
  assert.equal(app.ruleOn(R, 'te_by_round'), false);
  assert.equal(app.ruleOn(R, 'fill_starting_slots'), false);
  assert.equal(app.ruleOn(R, 'unranked_not_first'), true);
});

test('Ask AI: the cache key covers every byte of the prompt, the model and the draft', () => {
  // Review 2026-11-29 §2: the old key (card + prompts + model) missed edited
  // notes, roster names and the previous ranking, and survived "New draft".
  const players = board();
  const c = app.decisionCard(stateAt(players, 29), D(players), S12, RULES);
  const ctx = { season: 2026, custom: 'mine', roster: 'RB: A', notes: { [c.menu[0].name]: 'note v1' }, previous: null };
  const key = (over = {}, k = {}) => app.askCacheKey(Object.assign({ system: 'sys', prompt: app.buildCardPrompt(c, Object.assign({}, ctx, over)),
    model: 'claude-sonnet-5-5', draft: 'd1' }, k));
  const k0 = key();
  assert.equal(key(), k0, 'stable for one prompt');
  assert.notEqual(key({ notes: { [c.menu[0].name]: 'note v2 (edited)' } }), k0, 'an edited note');
  assert.notEqual(key({ roster: 'RB: A, B' }), k0, 'roster names');
  assert.notEqual(key({ previous: { pick: 19, ranking: ['X (RB) — Stable'] } }), k0, 'the previous ranking');
  assert.notEqual(key({ custom: 'other' }), k0);
  assert.notEqual(key({ briefs: { [c.menu[0].name]: { facts: [{ k: 'report', t: 'New fact', src: 'club', date: '2026-09-02' }] } } }), k0, 'a brief');
  assert.notEqual(key({}, { system: 'sys2' }), k0);
  assert.notEqual(key({}, { model: 'gpt-5-mini' }), k0);
  assert.notEqual(key({}, { draft: 'd2' }), k0, 'a new draft never reuses an old answer');
});

test('Ask AI: the prompt is the menu, keeps the spread of positions, and carries the ranking forward only across states', () => {
  const players = board();
  const c1 = app.decisionCard(stateAt(players, 17), D(players), S12, RULES);
  const c2 = app.decisionCard(stateAt(players, 29), D(players), S12, RULES);
  const h1 = app.cardHash(c1);
  const h2 = app.cardHash(c2);
  let adv = null;
  adv = app.adviceAfter(adv, h1, c1.pick, ['A (RB) — Stable']);
  // First press at state 2 quotes the state-1 answer.
  const p1 = app.buildCardPrompt(c2, { season: 2026, previous: app.advicePrevious(adv, h2) });
  assert.match(p1, /previous answer, at pick 19, ranked: 1\. A \(RB\) — Stable/);
  adv = app.adviceAfter(adv, h2, c2.pick, ['B (WR) — Upside']);
  // A second press (or a regenerate) on state 2 sends the same prompt.
  const p2 = app.buildCardPrompt(c2, { season: 2026, previous: app.advicePrevious(adv, h2) });
  assert.equal(p2, p1);
  adv = app.adviceAfter(adv, h2, c2.pick, ['C (QB) — Balanced']);
  assert.equal(app.buildCardPrompt(c2, { season: 2026, previous: app.advicePrevious(adv, h2) }), p1);
  // The next state quotes state 2's latest answer.
  const c3 = app.decisionCard(stateAt(players, 41), D(players), S12, RULES);
  assert.match(app.buildCardPrompt(c3, { previous: app.advicePrevious(adv, app.cardHash(c3)) }), /at pick 30, ranked: 1\. C \(QB\)/);
  for (const text of ['Never name, suggest or rank any player who is not on the menu', '**Upside play**, **Stable play**',
    'Comment on every position on the menu', 'do not name the position with the fewest left as the pick',
    'Do not invent news or projections', 'MENU (pick 30)', 'WHAT IS LEFT AT EACH POSITION']) {
    assert.ok(p1.includes(text), text);
  }
  for (const r of c2.menu) assert.ok(p1.includes(`- ${r.name} (${r.pos}, ${r.team}): `), r.name);
  for (const pos of ['QB', 'RB', 'WR', 'TE']) assert.match(p1, new RegExp(`- ${pos}: the user has \\d; next up `));
  assert.doesNotMatch(p1, /top recommendation is|the card's #1/, 'no first choice is handed to the model');
  assert.doesNotMatch(p1, /Today is/, 'no wall-clock date in the prompt');
  assert.deepEqual(app.namesOffCard(`I like ${c2.menu[0].name} and P192 WR`, c2, players.concat([{ name: 'Outside Guy', pos: 'WR' }])), []);
  const more = players.concat([{ name: 'Outside Guy', pos: 'WR' }]);
  assert.deepEqual(app.namesOffCard('Take Outside Guy', c2, more), ['Outside Guy']);
  // Quoting a brief that names a teammate is not bringing in a player; ranking him is.
  const quoted = `${p1}\n    Behind Outside Guy in camp. [team site, 2026-08-30]`;
  assert.deepEqual(app.namesOffCard('He was behind Outside Guy in camp.', c2, more, quoted), []);
  assert.deepEqual(app.namesOffCard('He was behind Outside Guy.\n\n## Ranking\n1. Outside Guy (WR) — Upside, new role', c2, more, quoted), ['Outside Guy']);
});

test('Ask AI: the prompt says what the status check covers, and gives an out player no role shape', () => {
  const players = board().map(p => Object.assign(p, { gPrev: 17, room: { rank: 1, ahead: null, aheadGap: null, behind: null, behindGap: null } }));
  const st = stateAt(players, 17);
  const first = app.decisionCard(st, D(players), S12, RULES).menu[0].name;
  assert.match(app.buildCardPrompt(app.decisionCard(st, D(players), S12, RULES)), new RegExp(`- ${first} .*role shape: stable`));
  players.find(p => p.name === first).injury = { status: 'on injured reserve', src: 'club report', asof: '2026-09-01' };
  const c = app.decisionCard(st, D(players), S12, RULES);
  const p = app.buildCardPrompt(c, { briefsAsof: '2026-09-05' });
  const line = p.split('\n').find(l => l.startsWith(`- ${first} `));
  assert.match(line, /OUT: on injured reserve/);
  assert.doesNotMatch(line, /role shape|stable/);
  assert.match(p, /INJURY STATUS: Checked as of 2026-09-05 .*does not cover practice reports.*No status line does not mean healthy\./);
  assert.match(app.buildCardPrompt(c), /INJURY STATUS: Not checked for anyone\..*No status line does not mean healthy\./);
});

test('a room that lists a player as his own neighbour gives no role label', () => {
  const L = { enabled: true, upside: { contestedAheadGapMax: 12 }, stable: {} };
  const p = { name: 'A St. Brown', pos: 'WR', gPrev: 17, room: { rank: 2, ahead: 'A St. Brown', aheadGap: 0, behind: 'B Mate', behindGap: 50 } };
  assert.equal(app.roleLabel(p, L, 2025), null);
  assert.equal(app.roleLabel(Object.assign({}, p, { room: { rank: 1, ahead: null, aheadGap: null, behind: 'A St. Brown', behindGap: 0 } }), L, 2025), null);
  assert.equal(app.roleLabel(Object.assign({}, p, { room: { rank: 2, ahead: 'C Mate', aheadGap: 0, behind: null } }), L, 2025).kind, 'upside');
  // And no board in the bundle has one.
  const data = fs.readFileSync(path.join(__dirname, 'data', 'players-data.js'), 'utf8');
  const formats = JSON.parse(data.slice(data.indexOf('window.FF_DATA = ') + 17, data.lastIndexOf(';'))).formats;
  for (const [f, list] of Object.entries(formats)) {
    assert.deepEqual(list.filter(x => x.room && [x.room.ahead, x.room.behind].includes(x.name)).map(x => x.name), [], f);
  }
});

test('draft log: append-only, export as JSON Lines, read back, and audit his turns', async () => {
  let t = 1000;
  const log = app.makeDraftLog(app.memoryLogBackend(), () => t++);
  await log.append('d1', 'draft_start', { season: 2026, settings: { draftSlot: 6, numTeams: 12 } });
  await log.append('d1', 'pick', { overall: 6, team: 6, player: 'P006 TE', mine: true });
  const players = board();
  const card = app.decisionCard(stateAt(players, 5), D(players), S12, RULES);
  await log.append('d1', 'card_shown', { pick: 6, card });
  await log.append('d2', 'pick', { overall: 1, team: 1, player: 'Other draft' });
  await log.append('d1', 'divergence', { pick: 6, took: 'P006 TE', top: card.top, rank: 4, warnings: ['x'] });
  const events = await log.all('d1');
  assert.deepEqual(events.map(e => e.seq), [1, 2, 3, 5]);
  assert.ok(events.every(e => e.schema === app.LOG_SCHEMA && e.draft === 'd1' && typeof e.t === 'number'));
  const text = await log.exportJsonl('d1');
  assert.equal(text.trim().split('\n').length, 4);
  const back = app.parseJsonl(text);
  assert.deepEqual(back, JSON.parse(JSON.stringify(events)));
  assert.equal(app.canonicalJson(back[2].card), app.canonicalJson(card), 'the full card survives the round trip');
  const audit = app.auditRows(back);
  assert.deepEqual(audit, [{ pick: 6, cardTop: card.top, took: 'P006 TE', cardRank: 4, warnings: ['x'], askAi: 0, rules: RULES.version }]);
});

test('rank labels keep "no ADP" in the Rank column and add the fallback price in words', () => {
  const najee = { name: 'Najee Harris', rank: '—', rankNum: 9999, price: 190, priceSrc: 'sleeper' };
  const r = app.rankLabel(najee, 15, 12);
  assert.equal(r.text, 'no ADP');
  assert.equal(r.priced, 'priced Sleeper 190 (round 16)');
  assert.equal(app.priceWords({ price: null, priceSrc: 'none', rankNum: 9999 }, 12), 'no ADP · no price from FFC, Sleeper, ESPN or another format');
  assert.equal(app.priceWords({ price: 81.3, priceSrc: 'board', rankNum: 84 }, 12), '');
});

test('setup rows carry the league value, its source and any mismatch', () => {
  const league = { teams: 12, rounds: 16, my_slot: 11, scoring_format: 'std', draft_date: '2026-09-06T13:30:00Z' };
  const rows = app.setupRows({ numTeams: 12, numRounds: 15, draftSlot: 0, scoringFormat: 'STD' }, '2026-09-05', 'STD', league);
  const by = Object.fromEntries(rows.map(r => [r[0], r[2]]));
  assert.equal(by.League.mismatch, false);
  assert.deepEqual([by.Rounds.mismatch, by.Rounds.league, by.Rounds.fix], [true, '16', 16]);
  assert.deepEqual([by['Your slot'].mismatch, by['Your slot'].league], [true, '11']);
  assert.equal(by.Scoring.mismatch, false);
  assert.match(by.League.src, /ESPN league settings for the 2026-09-06 draft/);
  assert.equal(rows.find(r => r[0] === 'Lineup').length, 2);
});

test('read_draft_log.cjs prints the per-pick audit from an exported log', async () => {
  const os = require('node:os');
  const reader = require('./read_draft_log.cjs');
  const players = board();
  const card = app.decisionCard(stateAt(players, 5), D(players), S12, RULES);
  const log = app.makeDraftLog(app.memoryLogBackend(), () => 0);
  await log.append('d', 'draft_start', { season: 2026, settings: { numTeams: 12, numRounds: 16, draftSlot: 6, scoringFormat: 'STD' } });
  await log.append('d', 'card_shown', { pick: 6, card });
  await log.append('d', 'pick', { overall: 6, team: 6, player: card.rows[1].name, mine: true });
  await log.append('d', 'divergence', { pick: 6, took: card.rows[1].name, top: card.top, rank: 2, warnings: ['reach of 20 picks'] });
  const file = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'ffda-log-')), 'log.jsonl');
  fs.writeFileSync(file, await log.exportJsonl('d'));
  const out = [];
  const orig = console.log;
  console.log = (...a) => out.push(a.join(' '));
  try {
    assert.equal(reader.main(['node', 'r', file]), 0);
    assert.equal(reader.main(['node', 'r', file, '--card', '6']), 0);
  } finally { console.log = orig; }
  const text = out.join('\n');
  assert.match(text, new RegExp(`^6\\s+${card.top.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\s+${card.rows[1].name}\\s+2 .*reach of 20 picks`, 'm'));
  assert.match(text, /Card at pick 6 \(round 1\)/);
});

test('no literal season in labels: the stable label names the bundle\'s prevSeason; fields are ppgPrev/gPrev', () => {
  const labels = RULES.labels;
  const p = { name: 'A', pos: 'RB', gPrev: 16, room: { rank: 1, behind: null, behindGap: null, ahead: null, aheadGap: null } };
  assert.match(app.roleLabel(p, labels, 2026).why, /16 games in 2026$/);
  assert.match(app.roleLabel(p, labels).why, /16 games in the previous season$/);
  assert.equal(app.roleLabel(Object.assign({}, p, { gPrev: 5 }), labels, 2026).kind, 'balanced');
  const src = fs.readFileSync(path.join(__dirname, 'app.js'), 'utf8');
  assert.doesNotMatch(src, /ppg25|\bg25\b|games in 2025|`2025:/, 'season-neutral field names and no literal year in the UI');
  const t = fs.readFileSync(path.join(__dirname, 'data', 'players-data.js'), 'utf8');
  const bundle = JSON.parse(t.slice(t.indexOf('window.FF_DATA = ') + 17, t.lastIndexOf(';')));
  assert.equal(bundle.prevSeason, bundle.season - 1);
  assert.ok(bundle.formats.STD.some(x => typeof x.ppgPrev === 'number' && typeof x.gPrev === 'number'));
  assert.ok(!bundle.formats.STD.some(x => 'ppg25' in x || 'g25' in x));
});

test('the shipped switches follow the corrected backtest verdict; evidence quotes its figures and claims no gain', () => {
  const on = RULES.rules.filter(r => r.kind === 'gate' && r.enabled).map(r => r.id).sort();
  assert.deepEqual(on, ['fill_starting_slots', 'roster_caps', 'unranked_not_first']);
  assert.deepEqual(app.ruleParam(app.rulesIndex(RULES), 'fill_starting_slots', 'tail'), ['DST', 'K']);
  for (const r of RULES.rules) {
    assert.match(r.evidence, /research\/draft_card_backtest\/VERDICT\.md/, r.id);
    assert.doesNotMatch(r.evidence, /wins a season|round 6 is the value|report\.txt|\+14\.0|\+14\.3/, `${r.id}: no figure from the uncorrected run`);
  }
  const ev = id => RULES.rules.find(r => r.id === id).evidence;
  assert.match(ev('fill_starting_slots'), /^Ships because a complete lineup needs it, not for a measured gain: .*−5\.6 \[−14\.4, \+3\.1\], −4\.7 \[−17\.2, \+7\.9\], \+7\.0 \[−5\.6, \+19\.5\]; cannot be told from zero/);
  assert.match(ev('roster_caps'), /stricter than ESPN's own limits \(QB 4 \/ RB 8 \/ WR 8 \/ TE 3\): −0\.6, −0\.1, \+5\.5 .*safety clause/);
  assert.match(ev('unranked_not_first'), /≈0, −0\.2, 0 .*safety clause/);
  assert.match(ev('no_backup_qb_first'), /−3\.3 \[−13\.2, \+6\.7\], \+5\.5 \[−5\.2, \+16\.1\], −16\.0 \[−41\.8, \+9\.9\]; this switch alone −3\.0, \+5\.9, −10\.2/);
  assert.match(ev('no_backup_te_first'), /this switch alone −0\.2, \+2\.0 \[−0\.1, \+4\.1\], −1\.2/);
  assert.match(ev('no_qb_before_round'), /\+0\.4, −0\.1, \+6\.0/);
  assert.match(ev('qb_by_round'), /\+1\.0 \[−4\.5, \+6\.5\], \+11\.3 \[−5\.8, \+28\.5\], \+7\.7 \[−7\.0, \+22\.4\].*every interval crosses zero/);
  assert.match(RULES.verdictSummary, /^Inside the simulator, no draft rule could be told apart from taking the next player on your board \(resolution about 0\.15–0\.3 wins a season; nothing survives adjustment for testing 23 comparisons\)\.$/);
});

test('your switches lay over the rules file without changing it, and the footer says so', () => {
  const eff = app.applyRuleOverrides(RULES, { qb_by_round: true, roster_caps: true, nonsense: true });
  assert.equal(app.ruleOn(app.rulesIndex(eff), 'qb_by_round'), true);
  assert.deepEqual(eff.overrides, [{ id: 'qb_by_round', enabled: true, file: false }], 'only real changes are listed');
  assert.equal(RULES.rules.find(r => r.id === 'qb_by_round').enabled, false, 'the file object is untouched');
  assert.equal(app.applyRuleOverrides(RULES, {}), RULES);
  const players = board();
  const st = stateAt(players, 66);
  st.mine = st.mine.filter(m => m.pos !== 'QB');
  const c = app.decisionCard(st, D(players), S12, eff);
  assert.match(c.topWhy, /qb_by_round/);
  assert.match(c.footer.rules, /\+ your switches \(qb_by_round on\)/);
});

test('opponent order: ESPN rank as shipped; blend = FFC/ESPN average, ESPN alone without an FFC price', () => {
  assert.equal(RULES.card.bots.rankSource, 'espn', 'the blend scored worse on the 2026 draft (card.bots.note)');
  assert.match(RULES.card.bots.note, /21\.9%.*28\.3%/);
  const eff = p => p.price || 250;
  const blend = app.botRankFn('blend', eff);
  assert.equal(blend({ price: 40, priceSrc: 'board', espn: '60' }), 50);
  assert.equal(blend({ price: 190, priceSrc: 'sleeper', espn: '150' }), 150, 'no FFC price: ESPN alone');
  assert.equal(blend({ price: 190, priceSrc: 'sleeper', espn: '' }), 190, 'neither: the board fallback price');
  assert.equal(app.botRankFn('espn', eff)({ price: 40, priceSrc: 'board', espn: '60' }), 60);
  const players = board();
  const r = rules({ card: { bots: { rankSource: 'blend', algo: 'need' } } });
  const c = app.decisionCard(stateAt(players, 29), D(players), S12, r);
  assert.match(c.footer.bots, /average of FFC ADP and ESPN ADP rank/);
});

test('Reddit gems stay out of the menu row and the prompt: they did no better than chance', () => {
  const players = board();
  const card = app.decisionCard(stateAt(players, 29), D(players), S12, RULES);
  const name = card.menu[0].name;
  const gem = { k: 'gem', t: 'Leads the room in snaps, weeks 1-7.', src: 'Reddit', date: '2026-08-31' };
  const role = { k: 'role', t: '2025: 60% of snaps.', src: 'nflverse', date: '2026-01' };
  const briefs = { [name]: { facts: [gem, role], cmp: {}, missing: [] } };
  assert.equal(app.briefFact({ facts: [gem] }), null);
  for (const out of [app.renderCardHtml(card, { briefs }), app.buildCardPrompt(card, { briefs })]) {
    assert.doesNotMatch(out, /Leads the room|gem/i);
    assert.match(out, /60% of snaps/);
  }
});

test('the card follows your board order (imported ranks), not the price, when the page gives boardOrder', () => {
  const players = board();
  const st = stateAt(players, 29);
  const avail = players.filter(p => !st.picks.some(x => x.name === p.name) && !st.mine.some(x => x.name === p.name));
  const pick = avail.find(p => p.pos === 'WR' && p.price > 60);          // a later WR you ranked first
  const ordered = players.map(p => Object.assign({}, p, { boardOrder: p.name === pick.name ? 0.5 : p.price }));
  const c = app.decisionCard(st, D(ordered), S12, RULES);
  assert.equal(c.top, pick.name, 'your #1 is the card\'s top');
  assert.equal(app.decisionCard(st, D(players), S12, RULES).top === pick.name, false, 'without boardOrder the price decides');
});
