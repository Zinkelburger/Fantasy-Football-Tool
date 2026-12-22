// node --test research/player-briefs/test_brief_context.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path');
const { briefContext } = require('./brief_context.cjs');
const rd = p => JSON.parse(fs.readFileSync(path.join(__dirname, p), 'utf8'));
const briefs = rd('../../data/briefs/briefs_2026.json').byName, cards = rd('inputs/cards_2026.json');
const board = Object.fromEntries(rd('../../webapp/fixtures/board_2026_std.json').players.map(p => [p.name, p]));
const at = n => cards.find(t => t.pick === n);
const ctx = (n, who) => briefContext(who, at(n).card, at(n).roster, board, briefs);

test('pick 62: Josh Jacobs is marked unavailable next to a healthy RB', () => {
  assert.match(ctx(62, 'Josh Jacobs').join(' | '), /is available at RB on this card and he is not/);
});
test('the same player reads differently at another pick and with another roster', () => {
  assert.notDeepEqual(ctx(14, 'Kaelon Black'), briefContext('Kaelon Black', at(14).card, [], board, briefs));
});
test('same offence names the rostered teammate and his position', () => {
  assert.match(ctx(131, 'Tyrone Tracy').join(' | '), /Same offence as your Skattebo \(RB\)/);
});
test('at most two facts, no verdict words, and nothing for an unknown player', () => {
  for (const t of cards) for (const n of t.card) {
    const c = briefContext(n, t.card, t.roster, board, briefs);
    assert.ok(c.length <= 2);
    assert.doesNotMatch(c.join(' '), /\b(buy|fade|avoid|target him|should|project)/i);
  }
  assert.deepEqual(briefContext('Nobody Real', at(14).card, [], board, briefs), []);
});
test('a lead of under three points is not reported', () => {
  const b = { A: { cmp: { tgt: 0.2, games: 16 } }, B: { cmp: { tgt: 0.19, games: 16 } }, C: { cmp: { tgt: 0.18, games: 16 } } };
  const bd = Object.fromEntries(['A', 'B', 'C'].map((n, i) => [n, { pos: 'WR', team: 'T' + i }]));
  assert.deepEqual(briefContext('A', ['A', 'B', 'C'], [], bd, b), []);
});
test('injuries_2026.json is what build_data.py takes from the briefs', () => {
  const want = {};
  for (const [n, b] of Object.entries(briefs)) if (b.out) {
    const s = b.facts.find(f => f.k === 'status');
    want[n] = { status: s.t, src: s.src, asof: s.date };
  }
  assert.deepEqual(rd('injuries_2026.json'), want);
});
