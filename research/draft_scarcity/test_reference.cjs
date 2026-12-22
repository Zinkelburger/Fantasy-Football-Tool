const { test } = require('node:test');
const assert = require('node:assert/strict');
const R = require('./reference.cjs');
const V = require('./test_vectors.json');
const near = (a, b, m) => assert.ok(Math.abs(a - b) < 1e-6, `${m}: ${a} vs ${b}`);

test('turns', () => { for (const h of V.horizons) {
  const g = R.horizons(h.N, h.slot, h.teams, h.rounds);
  assert.deepEqual([g.F, g.kF, g.H, g.kH], h.want);
} });
test('chance he is gone', () => { for (const g of V.gone) {
  near(R.pGoneRaw(g.price, g.N, g.end), g.raw, 'raw'); near(R.pGone(g.pos, g.price, g.N, g.end), g.shown, 'shown');
} });
test('likely left and expected number left', () => { for (const c of V.cases) for (const pos of Object.keys(c.by_pos)) {
  const rows = c.by_pos[pos].map(([name, board, room]) => ({ name, board, room }));
  assert.equal(R.likelyLeft(rows, c.N, c.end, pos), c.likely_left[pos]);
  near(rows.reduce((s, r) => s + 1 - R.pGone(pos, r.room, c.N, c.end), 0), c.expected_left[pos], 'left');
} });
test('starter-grade sizes', () => {
  const s = { QB: 1, RB: 2, WR: 2, TE: 1 };
  assert.deepEqual(R.starterGrade(12, s, [['RB', 'WR']]), { QB: 12, RB: 30, WR: 30, TE: 12 });
  assert.deepEqual(R.starterGrade(10, s, [['RB', 'WR', 'TE'], ['QB', 'RB', 'WR', 'TE']]), { QB: 20, RB: 25, WR: 25, TE: 10 });
});
test('edges: last pick, emptied position, nobody taken', () => {
  const pl = [{ name: 'a', pos: 'RB', team: 'X', board: 10, room: 11 }, { name: 'b', pos: 'RB', team: 'X', board: 12, room: 12 }];
  const o = { T: 12, rounds: 16, starters: { QB: 1, RB: 2, WR: 2, TE: 1 }, flexSlots: [['RB', 'WR']] };
  const last = R.scarcityFacts(pl, new Set(), 182, 11, o);
  assert.equal(last.later, null); assert.equal(last.positions.RB.goneByLater, null);
  const f = R.scarcityFacts(pl, new Set(['a']), 11, 11, o);
  assert.equal(f.pair, true); assert.equal(f.later, 35);
  assert.equal(f.positions.QB.best, null); assert.equal(f.positions.RB.best, 'b');
  assert.equal(f.positions.RB.lead.now, 0);                 // his team's first back is gone, he is not a lead back
});
test('the 16 turns of 2026 through the app\'s own name matching match out/replay_2026.json', () => {
  const app = require('../../webapp/app.js');
  const D = require('../../webapp/fixtures/draft_2026_picks.json');
  const B = require('../../webapp/fixtures/board_2026_std.json').players;
  const want = require('./out/replay_2026.json');
  const num = v => { const n = parseFloat(v); return Number.isFinite(n) && n > 0 ? n : null; };
  const players = B.filter(p => p.priceSrc === 'board' && ['QB', 'RB', 'WR', 'TE'].includes(p.pos)).map(p => ({
    name: p.name, pos: p.pos, team: p.team, board: p.price, room: num(p.espn) ? (p.price + num(p.espn)) / 2 : p.price }));
  const o = { T: 12, rounds: 16, starters: { QB: 1, RB: 2, WR: 2, TE: 1 }, flexSlots: [['RB', 'WR']] };
  for (const w of want) {
    const taken = new Set(D.picks.filter(p => p.overall < w.pick).map(p => app.fuzzyMatchPlayer(p.player, B) || p.player));
    const f = R.scarcityFacts(players, taken, w.pick, 11, o);
    for (const pos of ['QB', 'RB', 'WR', 'TE']) {
      const g = f.positions[pos], m = `pick ${w.pick} ${pos}`;
      assert.equal(g.grade.now, w.grade[pos][0], m); assert.equal(g.tier2.now, w.tier2[pos][0], m);
      if (w.H === null) continue;
      assert.ok(Math.abs(g.grade.later - w.grade[pos][1]) < 0.051, m); assert.ok(Math.abs(g.tier2.later - w.tier2[pos][1]) < 0.051, m);
      assert.equal(g.best, w[pos].now, m); assert.equal(g.likelyLater || 'nobody priced', w[pos].then, m);
      assert.ok(Math.abs(g.goneByLater - w[pos].gone_H) < 0.0051, m);
    }
    assert.equal(f.positions.RB.lead.now, w.lead[0]);
  }
});
