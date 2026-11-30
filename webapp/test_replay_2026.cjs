// Golden replay: the owner's real 2026 draft (slot 11 of 12, standard, 16
// rounds) through the decision card, at every one of his 16 turns.
//   fixtures/draft_2026_picks.json  pick number, player, position (no names of people)
//   fixtures/board_2026_std.json    the STD board AS OF DRAFT DAY (commit 84bc6ab's
//                                   inputs through today's build_data.py;
//                                   rebuild: fixtures/build_board_2026.py)
//   data/draft_rules.json           the live rules (so a rule change is a diff)
//   fixtures/replay_2026_tops.json  the snapshot: card top + what he took per turn
// A rule change that moves a top recommendation fails the snapshot check;
// review the diff, then refresh it with:
//   UPDATE_SNAPSHOT=1 node --test webapp/test_replay_2026.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const app = require('./app.js');

const FIX = path.join(__dirname, 'fixtures');
const DRAFT = JSON.parse(fs.readFileSync(path.join(FIX, 'draft_2026_picks.json'), 'utf8'));
const BOARD = JSON.parse(fs.readFileSync(path.join(FIX, 'board_2026_std.json'), 'utf8'));
const RULES = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'data', 'draft_rules.json'), 'utf8'));
const SNAP_PATH = path.join(FIX, 'replay_2026_tops.json');
const settings = { teams: DRAFT.teams, rounds: DRAFT.rounds, slot: DRAFT.slot, scoring: 'STD' };
const data = { players: BOARD.players, gems: {}, prevSeason: BOARD.prevSeason, contentHash: BOARD.contentHash,
  rankSources: BOARD.rankSources, format: 'STD' };

// What the app's pick log would hold before pick N: ESPN names matched to
// the board the way the app matches them; off-board picks keep their slot.
function stateAt(N) {
  const picks = DRAFT.picks.filter(p => p.overall < N).map(p => {
    const m = app.fuzzyMatchPlayer(p.player, BOARD.players);
    const bp = m && BOARD.players.find(x => x.name === m);
    return { name: m || p.player, pos: bp ? bp.pos : p.pos };
  });
  const mine = picks.filter((p, i) => app.snakeTeamForPick(i + 1, settings.teams) === settings.slot);
  return { picks, mine };
}
const turns = DRAFT.picks.filter(p => app.snakeTeamForPick(p.overall, settings.teams) === settings.slot);
const took = n => {
  const p = DRAFT.picks.find(x => x.overall === n);
  return { name: app.fuzzyMatchPlayer(p.player, BOARD.players) || p.player, pos: p.pos };
};
const card = n => app.decisionCard(stateAt(n), data, settings, RULES);
const check = (n, name) => app.prePickCheck(stateAt(n), data, settings, RULES, name);

test('he has 16 turns, and pick 182 exists', () => {
  assert.equal(turns.length, 16);
  assert.deepEqual(turns.map(t => t.overall),
    [11, 14, 35, 38, 59, 62, 83, 86, 107, 110, 131, 134, 155, 158, 179, 182]);
  const c = card(182);
  assert.equal(c.problem, undefined, 'a 16-round league has a pick 182 — never "draft complete"');
  assert.equal(c.pick, 182);
  assert.equal(c.onClock, true);
});

test('the fixture is the draft-day board, not a later one', () => {
  assert.equal(BOARD.sourceCommit, '84bc6ab');
  assert.ok(BOARD.rankSources.fetched_at < '2026-09-06T13:30:00', `board fetched ${BOARD.rankSources.fetched_at}, after the draft`);
  assert.ok(BOARD.rankSources.formats.standard.end_date <= '2026-09-06');
  assert.equal(BOARD.marks, undefined, 'no marks');
});

test('pick 86: Godwin\'s row carries facts only — no Buy/Fade mark', () => {
  const c = card(86);
  const row = c.rows.find(r => r.name === 'Chris Godwin');
  assert.ok(row, 'Godwin is on the card');
  assert.equal(row.marks, undefined);
  assert.ok(row.warnings.every(w => !/fade|age/i.test(w)), row.warnings.join());
  assert.doesNotMatch(app.renderCardHtml(c), /Fade|Conflicts:/);
});

test('pick 131: Najee says no ADP, the fallback price and the reach in rounds', () => {
  const chk = check(131, 'Najee Harris');
  const text = chk.items.map(i => i.t).join('\n');
  assert.match(text, /no FFC ADP · priced Sleeper 190 \(round 16\)/);
  assert.match(text, /bye week 8, same as your starters Christian McCaffrey \(RB\), Cam Skattebo \(RB\)/);
  assert.match(text, /reach of 59 picks \(4\.9 rounds\) against his Sleeper price 190/);
  assert.match(text, /team changed: the FFC board says LAC; ffc_ppr 2026-09-06 says NYG/);
  assert.equal(chk.cardRank, null, 'not on the card');
  assert.notEqual(card(131).top, 'Najee Harris', 'an unranked player is never first');
});

test('picks 179 and 182: the card forces D/ST, then K', () => {
  const c179 = card(179);
  assert.deepEqual(c179.forced, ['DST', 'K'], 'his starting QB/RB/WR/flex/TE are full, so only the tail is forced');
  assert.equal(c179.rows[0].pos, 'DST');
  assert.equal(c179.rows[0].placeholder, true);
  assert.equal(c179.myLeft, 2);
  const c182 = card(182);
  assert.deepEqual(c182.forced, ['K']);
  assert.equal(c182.rows[0].pos, 'K');
  // Before the forcing pick, K and D/ST never appear.
  assert.ok(!card(158).rows.some(r => r.pos === 'K' || r.pos === 'DST'));
});

test('pick 62: he took a WR, the card had someone else first, and the divergence says so', () => {
  const c = card(62);
  const t = took(62);
  const d = app.divergenceFor(c, t.name, t.pos, check(62, t.name));
  assert.ok(d, 'a divergence');
  assert.match(d.text, new RegExp(`^You took ${t.name}; the card had ${c.top} first`));
});

// Follow the card: the owner takes the card's top at each of his 16 turns;
// everyone else picks as recorded. Collision rule (deterministic): when a
// recorded pick is a player already taken in this simulated draft (the
// owner took him earlier, or an earlier substitute did), that team takes
// the cheapest available board player at the same position instead —
// price, then name; an off-board pick (K, D/ST) never collides. A forced
// K or D/ST pick is recorded as "Card K" / "Card D/ST".
function followTheCard() {
  const eff = p => (typeof p.price === 'number' && p.price > 0 ? p.price : 250);
  const picks = [];
  const mine = [];
  const taken = new Set();
  const turns = [];
  for (const rec of DRAFT.picks) {
    let pick;
    if (app.snakeTeamForPick(rec.overall, settings.teams) === settings.slot) {
      const c = app.decisionCard({ picks, mine }, data, settings, RULES);
      const top = c.rows[0];
      pick = { name: top.placeholder ? `Card ${top.name}` : top.name, pos: top.pos };
      mine.push(pick);
      turns.push({ pick: rec.overall, took: pick.name, pos: pick.pos, why: c.topWhy,
        open: c.openSlots ? c.openSlots.text : null });
    } else {
      const m = app.fuzzyMatchPlayer(rec.player, BOARD.players);
      const bp = m && BOARD.players.find(x => x.name === m);
      pick = { name: m || rec.player, pos: bp ? bp.pos : rec.pos };
      if (bp && taken.has(pick.name)) {
        const sub = BOARD.players.filter(p => p.pos === pick.pos && !taken.has(p.name))
          .sort((a, b) => eff(a) - eff(b) || (a.name < b.name ? -1 : 1))[0];
        if (sub) pick = { name: sub.name, pos: sub.pos };
      }
    }
    picks.push(pick);
    taken.add(pick.name);
  }
  return { turns, mine };
}

test('following the card (shipped switches: board order + slot filling) fills every starting slot', () => {
  const a = followTheCard();
  const b = followTheCard();
  assert.deepEqual(a, b, 'the simulation is deterministic');
  const n = pos => a.mine.filter(m => m.pos === pos).length;
  assert.equal(a.mine.length, 16);
  assert.ok(n('QB') >= 1 && n('RB') >= 2 && n('WR') >= 2 && n('TE') >= 1 && n('K') === 1 && n('DST') === 1,
    JSON.stringify(a.turns.map(t => `${t.pick} ${t.took} ${t.pos}`)));
  assert.ok(n('RB') + n('WR') >= 5, 'the RB/WR flex is filled');
  // With the backup gates off (2026-11-30 verdict) board order takes a
  // second QB and a second TE here; roster_caps stops each at 2.
  assert.equal(n('QB'), 2);
  assert.equal(n('TE'), 2);
  const first = pos => a.turns.find(t => t.pos === pos).pick;
  assert.deepEqual([first('QB'), first('TE')], [83, 134], 'first QB in round 7, first TE in round 12');
  assert.deepEqual(new Set(a.mine.map(m => m.name)).size, 16, 'no player taken twice');
});

test('every card is deterministic and the top at each turn matches the snapshot', () => {
  const rows = turns.map(t => {
    const a = card(t.overall);
    const b = card(t.overall);
    assert.equal(app.canonicalJson(a), app.canonicalJson(b), `pick ${t.overall} differs between runs`);
    assert.equal(app.renderCardHtml(a), app.renderCardHtml(b));
    const tk = took(t.overall);
    const d = app.divergenceFor(a, tk.name, tk.pos, check(t.overall, tk.name));
    return { pick: t.overall, top: a.top, topWhy: a.topWhy, took: tk.name, tookCardRank: d ? d.rank : 1,
      warningsOnTook: d ? d.warnings : [], cardHash: app.cardHash(a).slice(0, 16) };
  });
  const snap = { about: 'Card top recommendation at each of the owner\'s 2026 turns under data/draft_rules.json. ' +
      'Regenerate with UPDATE_SNAPSHOT=1 after reviewing a rule change.',
  board: { contentHash: BOARD.contentHash, generatedAt: BOARD.generatedAt }, rulesVersion: RULES.version, turns: rows,
  followTheCard: followTheCard().turns };
  if (process.env.UPDATE_SNAPSHOT || !fs.existsSync(SNAP_PATH)) {
    fs.writeFileSync(SNAP_PATH, JSON.stringify(snap, null, 1) + '\n');
  }
  const want = JSON.parse(fs.readFileSync(SNAP_PATH, 'utf8'));
  assert.deepEqual(rows.map(r => [r.pick, r.top]), want.turns.map(r => [r.pick, r.top]),
    'a card top changed — review, then UPDATE_SNAPSHOT=1');
  assert.deepEqual(rows, want.turns, 'card contents changed — review, then UPDATE_SNAPSHOT=1');
  assert.deepEqual(snap.followTheCard, want.followTheCard, 'the follow-the-card draft changed — review, then UPDATE_SNAPSHOT=1');
});
