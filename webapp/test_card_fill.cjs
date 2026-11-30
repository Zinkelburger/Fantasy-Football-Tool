// With the shipped switches (2026-11-30 backtest verdict: plain board order
// plus fill_starting_slots, roster_caps, unranked_not_first), following the
// card from ANY feasible state fills every starting slot by the last pick,
// never takes a second K or D/ST, and always recommends something, even
// when the board runs out. States: every one of the owner's 2026 turns for
// all 12 draft slots (the real draft, other teams as recorded), plus seeded
// random drafts with random early picks by the owner.
// Run: node --test webapp/test_card_fill.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const app = require('./app.js');

const RULES = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'data', 'draft_rules.json'), 'utf8'));
const BOARD = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'board_2026_std.json'), 'utf8'));
const DRAFT = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'draft_2026_picks.json'), 'utf8'));
const STARTERS = { QB: 1, RB: 2, WR: 2, TE: 1, K: 1, DST: 1 };
const data = players => ({ players, gems: {}, prevSeason: 2025, format: 'STD', rankSources: {} });
const eff = p => (typeof p.price === 'number' && p.price > 0 ? p.price : 250);

function openSlots(mine) {
  const n = {};
  for (const m of mine) n[m.pos] = (n[m.pos] || 0) + 1;
  const open = {};
  for (const [pos, k] of Object.entries(STARTERS)) if ((n[pos] || 0) < k) open[pos] = k - (n[pos] || 0);
  const flexExtra = Math.max(0, (n.RB || 0) - 2) + Math.max(0, (n.WR || 0) - 2);
  if (flexExtra < 1) open.FLEX = 1;
  return { open, total: Object.values(open).reduce((a, b) => a + b, 0), n };
}

// Run a draft: other teams pick from `others(n, taken)`; the owner (slot)
// takes `ownerFirst` picks as given, then follows the card's top.
function run({ slot, players, others, ownerFirst = [], rounds = 16 }) {
  const S = { teams: 12, rounds, slot, scoring: 'STD' };
  const picks = [];
  const mine = [];
  const taken = new Set();
  const log = [];
  let feasibleFrom = null;
  for (let n = 1; n <= 12 * rounds; n++) {
    let pick;
    if (app.snakeTeamForPick(n, 12) === slot) {
      if (mine.length < ownerFirst.length) {
        pick = ownerFirst[mine.length](taken);
      } else {
        if (feasibleFrom === null) {
          const left = app.myTurns(slot, 12, rounds).filter(t => t >= n).length;
          feasibleFrom = { n, ok: openSlots(mine).total <= left };
        }
        const c = app.decisionCard({ picks, mine }, data(players), S, RULES);
        assert.ok(c.top, `pick ${n}: the card recommends someone (${c.topWhy})`);
        const top = c.rows[0];
        pick = top.placeholder ? { name: `${top.name} #${n}`, pos: top.pos === 'FLEX' ? 'RB' : top.pos } : { name: top.name, pos: top.pos };
        log.push(`${n} ${pick.name} ${pick.pos}`);
        // What the card itself adds: never a second K or D/ST, never past a
        // roster cap (QB 2, RB 6, WR 6, TE 2) the owner was still under.
        const have = mine.filter(m => m.pos === pick.pos).length;
        const cap = { QB: 2, RB: 6, WR: 6, TE: 2, K: 1, DST: 1 }[pick.pos];
        assert.ok(have < cap, `pick ${n}: the card took ${pick.pos} #${have + 1} (cap ${cap}) — ${c.topWhy}`);
      }
      mine.push(pick);
    } else {
      pick = others(n, taken);
    }
    picks.push(pick);
    taken.add(pick.name);
  }
  return { mine, log, feasibleFrom };
}

function assertFull(mine, label) {
  const { total, open, n } = openSlots(mine);
  assert.equal(total, 0, `${label}: open slots at the end ${JSON.stringify(open)}`);
  return n;
}

// Other teams as recorded in 2026; a player already taken in this run is
// replaced by the cheapest left at his position.
function recorded(players) {
  const byName = new Map(players.map(p => [p.name, p]));
  return (n, taken) => {
    const rec = DRAFT.picks[n - 1];
    const m = app.fuzzyMatchPlayer(rec.player, players);
    let pick = { name: m || rec.player, pos: m ? byName.get(m).pos : rec.pos };
    if (m && taken.has(pick.name)) {
      const sub = players.filter(p => p.pos === pick.pos && !taken.has(p.name)).sort((a, b) => eff(a) - eff(b))[0];
      if (sub) pick = { name: sub.name, pos: sub.pos };
    }
    if (!m && taken.has(pick.name)) pick = { name: `${pick.name} (${n})`, pos: pick.pos };
    return pick;
  };
}

test('2026 draft, every slot, every turn as the start: following the card fills every slot, one K, one D/ST', () => {
  const summary = [];
  for (let slot = 1; slot <= 12; slot++) {
    const turns = app.myTurns(slot, 12, 16);
    for (let k = 0; k < turns.length; k++) {
      // The owner's first k picks are what slot `slot` really took in 2026.
      const real = turns.slice(0, k).map(t => (taken) => recorded(BOARD.players)(t, taken));
      const r = run({ slot, players: BOARD.players, others: recorded(BOARD.players), ownerFirst: real });
      if (!r.feasibleFrom.ok) continue;
      assertFull(r.mine, `slot ${slot} from turn ${k + 1}`);
      if (k === 0) {
        const first = pos => (r.log.find(l => l.endsWith(` ${pos}`)) || '—').split(' ')[0];
        summary.push(`slot ${slot}: first QB #${first('QB')}, first TE #${first('TE')}`);
      }
    }
  }
  // The owner's slot 11, following the card from pick 1: QB at 83 (round 7),
  // TE at 134 (round 12) — plain board order.
  assert.ok(summary.includes('slot 11: first QB #83, first TE #134'), summary.join('\n'));
  console.log('# following the card from pick 1 on the 2026 draft:\n# ' + summary.join('\n# '));
});

// Small seeded PRNG (mulberry32): the random states are the same every run.
function rng(seed) {
  return () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
}

test('random drafts and random early picks: from every feasible start the card fills every slot', () => {
  let feasible = 0;
  let infeasible = 0;
  for (let seed = 1; seed <= 60; seed++) {
    const rand = rng(seed);
    const players = BOARD.players;
    const slot = 1 + Math.floor(rand() * 12);
    // Opponents: board order with noise, off-board K/D-ST names late.
    const noisy = players.map(p => ({ p, key: eff(p) + (rand() - 0.5) * 40 })).sort((a, b) => a.key - b.key).map(x => x.p);
    let offBoard = 0;
    const others = (n, taken) => {
      if (n > 150 && rand() < 0.25) { offBoard++; return { name: `Opp ${rand() < 0.5 ? 'K' : 'D/ST'} ${offBoard}`, pos: rand() < 0.5 ? 'K' : 'DST' }; }
      const p = noisy.find(q => !taken.has(q.name));
      return p ? { name: p.name, pos: p.pos } : { name: `Filler ${n}`, pos: 'UNK' };
    };
    // The owner's first 0-15 picks: random positions, including an early K
    // or D/ST and off-board names of unknown position.
    const k = Math.floor(rand() * 16);
    const ownerFirst = Array.from({ length: k }, (_, i) => (taken) => {
      const r = rand();
      if (r < 0.06) return { name: `My K ${seed}-${i}`, pos: 'K' };
      if (r < 0.12) return { name: `My D/ST ${seed}-${i}`, pos: 'DST' };
      if (r < 0.16) return { name: `My unknown ${seed}-${i}`, pos: 'UNK' };
      const pool = players.filter(p => !taken.has(p.name));
      const p = pool[Math.floor(rand() * Math.min(pool.length, 40))];
      return { name: p.name, pos: p.pos };
    });
    const r = run({ slot, players, others, ownerFirst });
    if (!r.feasibleFrom.ok) { infeasible++; continue; }
    feasible++;
    assertFull(r.mine.filter(m => m.pos !== 'UNK'), `seed ${seed} slot ${slot} from pick ${r.feasibleFrom.n}`);
  }
  assert.ok(feasible >= 40, `${feasible} feasible, ${infeasible} infeasible`);
});

test('the board running out: a forced slot with nobody left says "Any TE"; the card is never empty when forced', () => {
  // 30 priced players for a 12-team, 16-round draft: nobody is left long
  // before the owner's last picks.
  const players = BOARD.players.slice(0, 30);
  const others = (n, taken) => {
    const p = players.find(q => !taken.has(q.name) && q.pos !== 'TE');
    return p ? { name: p.name, pos: p.pos } : { name: `Off ${n}`, pos: 'UNK' };
  };
  const S = { teams: 12, rounds: 16, slot: 1, scoring: 'STD' };
  // Owner holds every starter but TE, K and D/ST, three picks from the end;
  // the board has no TE left.
  const mine = [{ name: 'Q', pos: 'QB' }, { name: 'R1', pos: 'RB' }, { name: 'R2', pos: 'RB' }, { name: 'W1', pos: 'WR' },
    { name: 'W2', pos: 'WR' }, { name: 'R3', pos: 'RB' }];
  const turns = app.myTurns(1, 12, 16);
  const n = turns[turns.length - 3];
  const taken = new Set(mine.map(m => m.name));
  const picks = [];
  for (let i = 1; i < n; i++) { const p = others(i, taken); picks.push(p); taken.add(p.name); }
  for (const p of players.filter(q => q.pos === 'TE')) { picks.push({ name: p.name, pos: 'TE' }); }
  const c = app.decisionCard({ picks: picks.slice(0, n - 1), mine }, data(players.filter(p => !picks.slice(0, n - 1).some(x => x.name === p.name) && p.pos !== 'TE')), S, RULES);
  assert.deepEqual(c.forced, ['TE', 'DST', 'K']);
  assert.equal(c.top, 'Any TE');
  assert.equal(c.rows[0].placeholder, true);
  assert.match(c.topWhy, /no TE left on this board/);
  assert.equal(app.divergenceFor(c, 'Some Off-Board TE', 'TE', null), null, 'taking any TE is following the card');
  // Not forced and nobody left at all: no recommendation, and the card says why.
  const empty = app.decisionCard({ picks: [], mine: [] }, data([]), { teams: 12, rounds: 16, slot: 1, scoring: 'STD' }, RULES);
  assert.equal(empty.top, null);
  assert.equal(empty.rows.length, 0);
});
