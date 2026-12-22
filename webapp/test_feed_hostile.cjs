// The independent verifier's hostile cases (2026-11-30), through the page's
// own feed path (feedProblemFor -> feedApply -> feedSync -> feedCard), on
// the owner's real 2026 draft. Each test names the failure it pins.
// Run: node --test webapp/test_feed_hostile.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const app = require('./app.js');

const FIX = path.join(__dirname, 'fixtures');
const DRAFT = JSON.parse(fs.readFileSync(path.join(FIX, 'draft_2026_picks.json'), 'utf8'));
const BOARD = JSON.parse(fs.readFileSync(path.join(FIX, 'board_2026_std.json'), 'utf8'));
const RULES = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'data', 'draft_rules.json'), 'utf8'));
const NOW = Date.parse('2026-09-06T15:00:00Z');
const players = BOARD.players;
const names = DRAFT.picks.map(p => p.player);
function mkctx(o = {}) {
  return { players, teams: 12, rounds: 16, draftSlot: o.slot ?? 11, league: o.league || null,
    cardData: { players, gems: {}, prevSeason: 2025, contentHash: BOARD.contentHash, rankSources: BOARD.rankSources, format: 'STD' },
    cardSettings: { teams: 12, rounds: 16, scoring: 'STD' }, rules: RULES };
}
const ctx = mkctx();
const turns = app.myTurns(11, 12, 16);
function newSession() {
  return { core: { extState: {}, extPickedRaw: [], tickerDir: null, sleeperLog: [], manualPicked: [], manualTeam: [], unpicked: [],
    posOverrides: {}, nameAliases: {}, detached: [], missing: {}, divergences: {}, logged: [], logEnded: false, cardAt: {} }, guards: [] };
}
function deliver(s, data, c = ctx) {
  const g = app.feedProblemFor(s.core, data, c.players, c.teams, NOW);
  if (g) { s.guards.push(g); return; }
  app.feedApply(s.core, data, c);
  app.feedSync(s.core, c);
  const d = app.feedDerive(s.core, c);
  const card = app.feedCard(s.core, c, d).card;
  if (card.onClock && !card.problem) app.feedCardShown(s.core, card, d);
}
const ticker = (nm, n, w = 12) => nm.slice(Math.max(0, n - w), n);
const roster = (n, nm = names, t = turns) => t.filter(x => x <= n).map(x => nm[x - 1]);
const msg = (tick, ros, extra = {}) => Object.assign({ picked_players: { site: 'espn', players: tick, updatedAt: NOW },
  roster_players: { site: 'espn', players: ros, updatedAt: NOW } }, extra);
const clock = (pick, mine = null) => ({ draft_clock: { site: 'espn', pick, mine, updatedAt: NOW } });
const card = (s, c = ctx) => app.feedCard(s.core, c).card;

test('item 1: one missed pick — the room\'s pick number puts the card on the clock and says how many picks are unknown', () => {
  // Opening the tool late at pick 30: the ticker shows picks 19-30 only;
  // the owner (slot 11) is on the clock at 35 after picks 31-34.
  const s = newSession();
  deliver(s, msg(ticker(names, 34, 12), roster(34)));
  const counted = card(s);
  assert.equal(counted.pickSource, 'counted');
  assert.equal(counted.onClock, false, 'counted from the names it has seen, the card cannot know he is on the clock');
  deliver(s, Object.assign(msg(ticker(names, 34, 12), roster(34)), clock(35, true)));
  const c = card(s);
  assert.equal(c.pick, 35);
  assert.equal(c.onClock, true);
  assert.equal(c.pickSource, 'room');
  const d = app.feedDerive(s.core, ctx);
  assert.equal(d.unknownPicks, c.made - d.entries.length);
  assert.ok(d.unknownPicks > 0);
  assert.deepEqual(d.countGap, { room: 34, feed: d.entries.length }, 'the gap is known before his own pick');
  assert.equal(c.unknownPicks, d.unknownPicks);
  assert.match(app.renderCardHtml(c), new RegExp(`Up to ${c.unknownPicks} more may be gone: ${c.unknownPicks} picks? the feed did not show`));
  assert.match(app.renderCardHtml(c), /Pick number: from the draft room/);
});

test('item 1 + 12: a burst longer than the 12-pick ticker (30 picks) — gap at once, card for the true pick', () => {
  const s = newSession();
  for (let n = 1; n <= 40; n++) deliver(s, msg(ticker(names, n), roster(n)));
  deliver(s, Object.assign(msg(ticker(names, 58), roster(58)), clock(59, true)));
  const c = card(s);
  const d = app.feedDerive(s.core, ctx);
  assert.equal(c.pick, 59);
  assert.equal(c.onClock, true);
  assert.equal(d.unknownPicks, 58 - d.entries.length);
  assert.ok(d.unknownPicks >= 6, `${d.unknownPicks} unknown`);
  assert.equal(s.core.divergences[59], undefined, 'never judged on an incomplete log');
  // Without the room's number the card is counted, and says so.
  const t = newSession();
  for (let n = 1; n <= 40; n++) deliver(t, msg(ticker(names, n), roster(n)));
  deliver(t, msg(ticker(names, 58), roster(58)));
  assert.equal(card(t).pickSource, 'counted');
  assert.match(app.renderCardHtml(card(t)), /counted from the feed \(not confirmed by the room\)/);
});

test('item 1: the ticker\'s own pick numbers also give the true count when no clock is read', () => {
  const s = newSession();
  const tick = ticker(names, 34, 12);
  deliver(s, msg(tick, roster(34), {}));
  s.core.extState.picked_players = Object.assign({}, s.core.extState.picked_players, { picks: tick.map((n, i) => ({ name: n, pick: 34 - tick.length + 1 + i })) });
  const c = card(s);
  assert.equal(c.pick, 35);
  assert.equal(c.onClock, true);
});

test('item 2: a commissioner undo is removed from the log (two scrapes without him, or the room\'s pick number going down)', () => {
  const X = 'Tetairoa McMillan';   // really drafted at 41
  const run = (useClock) => {
    const s = newSession();
    for (let n = 1; n <= 45; n++) {
      if (n === 30) {
        const alt = names.slice(0, 29).concat([X]);
        deliver(s, Object.assign(msg(ticker(alt, 30), roster(29)), useClock ? clock(31) : {}));
        deliver(s, Object.assign(msg(ticker(names, 29), roster(29)), useClock ? clock(30) : {}));
      }
      deliver(s, Object.assign(msg(ticker(names, n), roster(n)), useClock ? clock(n + 1) : {}));
    }
    return s;
  };
  const clean = newSession();
  for (let n = 1; n <= 45; n++) deliver(clean, msg(ticker(names, n), roster(n)));
  const want = app.feedDerive(clean.core, ctx).entries.map(e => e.name);
  for (const useClock of [false, true]) {
    const s = run(useClock);
    const d = app.feedDerive(s.core, ctx);
    assert.deepEqual(d.entries.map(e => e.name), want, `log after the undo (clock ${useClock})`);
    assert.deepEqual(d.gaps, []);
    assert.equal(card(s).pick, card(clean).pick);
  }
  // The room's number going down removes the undone pick at once.
  const s = newSession();
  for (let n = 1; n <= 29; n++) deliver(s, Object.assign(msg(ticker(names, n), roster(n)), clock(n + 1)));
  deliver(s, Object.assign(msg(ticker(names.slice(0, 29).concat([X]), 30), roster(29)), clock(31)));
  deliver(s, Object.assign(msg(ticker(names, 29), roster(29)), clock(30)));
  assert.ok(!s.core.extPickedRaw.includes(X), 'gone after the first scrape that shows the room went back');
});

test('item 2: un-picking a feed pick keeps its slot; the player counts again when the room lists him again', () => {
  const s = newSession();
  for (let n = 1; n <= 30; n++) deliver(s, msg(ticker(names, n), roster(n)));
  const victim = app.fuzzyMatchPlayer(names[20], players);
  const before = app.feedDerive(s.core, ctx).entries.length;
  s.core.detached = [names[20]];                       // what togglePicked does for a feed pick
  const d = app.feedDerive(s.core, ctx);
  assert.equal(d.entries.length, before, 'the pick count does not drop');
  assert.ok(!d.entries.some(e => e.name === victim), 'he is a board player again');
  assert.ok(d.entries.some(e => e.name === names[20] + app.UNMATCHED));
  // The room drops that entry (two scrapes without it), then lists him for real later.
  const without = names.slice(0, 31).filter((_, i) => i !== 20);
  deliver(s, msg(ticker(without, 30), roster(30)));
  deliver(s, msg(ticker(without, 30), roster(30)));
  assert.ok(!s.core.extPickedRaw.includes(names[20]));
  assert.deepEqual(s.core.detached, [], 'the un-pick is forgotten once the room no longer carries that entry');
  deliver(s, msg(ticker(without.concat([names[20]]), 31), roster(31)));
  assert.ok(app.feedDerive(s.core, ctx).entries.some(e => e.name === victim), 'taken again');
});

test('item 2: a Sleeper un-pick is cleared when he is available again, so his real pick later counts', () => {
  const boardName = n => app.fuzzyMatchPlayer(names[n - 1], players);
  const s = newSession();
  const avail = n => players.filter(p => !new Set(Array.from({ length: n }, (_, i) => boardName(i + 1))).has(p.name)).map(p => p.name);
  const sl = n => ({ available_players: { site: 'sleeper', players: avail(n), updatedAt: NOW } });
  for (let n = 1; n <= 10; n++) deliver(s, sl(n));
  s.core.unpicked = [boardName(5)];
  // Sleeper undo of pick 5: he is available again.
  const back = avail(10).concat([boardName(5)]);
  deliver(s, { available_players: { site: 'sleeper', players: back, updatedAt: NOW } });
  assert.deepEqual(s.core.unpicked, []);
  s.core.unpicked = [];
  assert.ok(!app.feedDerive(s.core, ctx).entries.some(e => e.name === boardName(5)), 'a Sleeper undo takes him off the log');
  deliver(s, sl(11));
  assert.ok(app.feedDerive(s.core, ctx).entries.some(e => e.name === boardName(5)), 'his real pick counts');
});

test('item 3: every board name under every spelling resolves to the same board player, never another', () => {
  const variants = name => {
    const out = new Set();
    out.add(name.replace(/\./g, ''));                                   // no periods
    out.add(name.replace(/\b([A-Z])\.([A-Z])\./g, '$1. $2.'));          // spaced initials
    out.add(name.replace(/'/g, '’'));                              // curly apostrophe
    out.add(name.replace(/'/g, ''));                                    // apostrophe dropped
    out.add(name.replace(/-/g, ' '));                                   // hyphen as space
    out.add(name.replace(/\s+(Jr\.|Sr\.|II|III|IV|V)$/, ''));          // suffix dropped
    if (!/\s(Jr\.|Sr\.|II|III|IV|V)$/.test(name)) out.add(name + ' Jr.');   // suffix added
    out.add(name.normalize('NFD').replace(/[̀-ͯ]/g, ''));     // accents stripped
    out.add(name.toUpperCase());
    out.delete(name);
    return [...out];
  };
  let checked = 0;
  for (const p of players) {
    const twins = players.filter(q => app.nameKey(q.name) === app.nameKey(p.name));
    for (const v of variants(p.name)) {
      const m = app.fuzzyMatchPlayer(v, players);
      if (twins.length > 1) assert.ok(m === null || twins.some(t => t.name === m), `${v} -> ${m}`);
      else assert.equal(m, p.name, `"${v}" should be ${p.name}`);
      checked++;
    }
  }
  assert.ok(checked > 500, `${checked} spellings`);
});

test('item 3: a drafted player spelled another way is never recommendable; an unknown name raises candidates', () => {
  const variants = { 'DJ Moore': 'D.J. Moore', 'A.J. Brown': 'AJ Brown', "De'Von Achane": 'DeVon Achane', "Ja'Marr Chase": 'JaMarr Chase',
    'Jaxon Smith-Njigba': 'Jaxon Smith Njigba', 'Amon-Ra St. Brown': 'Amon-Ra St Brown' };
  for (const [orig, alt] of Object.entries(variants)) {
    const i = names.indexOf(orig);
    const nm = names.slice(); nm[i] = alt;
    const nextTurn = turns.find(t => t > i + 1);
    const s = newSession();
    for (let n = 1; n < nextTurn; n++) deliver(s, msg(ticker(nm, n), roster(n, nm)));
    const boardName = app.fuzzyMatchPlayer(orig, players);
    assert.ok(!card(s).rows.some(r => r.name === boardName), `${alt}: ${boardName} still on the card`);
  }
  // A nickname the matcher cannot know: listed as unmatched with candidates.
  const nm = names.slice(); nm[12] = 'Ken Walker III';
  const s = newSession();
  for (let n = 1; n <= 13; n++) deliver(s, msg(ticker(nm, n), roster(n, nm)));
  const d = app.feedDerive(s.core, ctx);
  assert.ok(d.unmatched.includes('Ken Walker III'));
  assert.deepEqual(app.nameCandidates('Ken Walker III', players).slice(0, 1), ['Kenneth Walker']);
  s.core.nameAliases = { 'Ken Walker III': 'Kenneth Walker' };      // the one-click confirmation
  const d2 = app.feedDerive(s.core, ctx);
  assert.ok(!d2.unmatched.includes('Ken Walker III'));
  assert.ok(d2.entries.some(e => e.name === 'Kenneth Walker'));
});

test('item 4: the room\'s position for an off-board kicker of his fills K; an unknown one is named on the forced pick', () => {
  const nm = names.slice();
  [nm[turns[13] - 1], nm[turns[15] - 1]] = [nm[turns[15] - 1], nm[turns[13] - 1]];   // he takes Trey Smack at his 14th turn
  const s = newSession();
  for (let n = 1; n < turns[15]; n++) deliver(s, msg(ticker(nm, n), roster(n, nm)));
  const c = card(s);
  assert.match(c.topWhy, /you may already have one: set the position of Trey Smack/);
  const t = newSession();
  for (let n = 1; n < turns[15]; n++) {
    const m = msg(ticker(nm, n), roster(n, nm));
    m.roster_players.positions = { 'Trey Smack': 'K', 'Raiders D/ST': 'D/ST' };
    deliver(t, m);
  }
  const c2 = card(t);
  assert.notEqual(c2.top, 'Kicker', 'he has his kicker: no second one');
  assert.ok(!c2.forced.includes('K'));
});

test('item 5: a traded-for pick (league pick list) is on the clock; the traded-away one is not', () => {
  const order = [7, 3, 8, 10, 11, 4, 2, 12, 5, 9, 1, 6];          // team ids by slot; he is id 1 = slot 11
  const owners = Array.from({ length: 192 }, (_, i) => order[app.snakeTeamForPick(i + 1, 12) - 1]);
  owners[19] = 1;                                                  // pick 20: his (traded for)
  owners[34] = order[app.snakeTeamForPick(20, 12) - 1];            // pick 35: theirs (traded away)
  const league = { pick_order: order, pick_owners: owners, my_team_id: 1, my_slot: 11 };
  const c = mkctx({ league });
  const myT = app.myTurns(11, 12, 16, app.pickOwners(league, 12, 16).owners);
  assert.deepEqual(myT.slice(0, 4), [11, 14, 20, 38]);
  const s = newSession();
  for (let n = 1; n <= 19; n++) deliver(s, msg(ticker(names, n), roster(n, names, myT)), c);
  assert.equal(card(s, c).pick, 20);
  assert.equal(card(s, c).onClock, true);
  assert.match(card(s, c).pickMath, /league pick list/);
  const t = newSession();
  for (let n = 1; n <= 34; n++) deliver(t, msg(ticker(names, n), roster(n, names, myT)), c);
  assert.equal(card(t, c).pick, 38, 'pick 35 is not his');
  assert.equal(card(t, c).onClock, false);
  assert.deepEqual(app.feedDerive(t.core, c).gaps, [], 'no false "15 picks missing"');
  // Without a pick list, the room's "you're on the clock" settles it, and the card says how it knows.
  const u = newSession();
  for (let n = 1; n <= 19; n++) deliver(u, Object.assign(msg(ticker(names, n), roster(n)), clock(20, true)));
  assert.equal(card(u).pick, 20);
  assert.equal(card(u).onClock, true);
  assert.match(card(u).pickMath, /the room says pick 20 is yours/);
});

test('item 13: attribution follows the log order, not the roster list order', () => {
  const s = newSession();
  for (let n = 1; n <= 40; n++) deliver(s, msg(ticker(names, n), roster(n).slice().reverse()));
  const d = app.feedDerive(s.core, ctx);
  assert.deepEqual(d.attributed.map(a => a.turn), [11, 14, 35, 38]);
  assert.deepEqual(d.attributed.map(a => a.name), [11, 14, 35, 38].map(t => app.fuzzyMatchPlayer(names[t - 1], players)));
});

test('item 13: slot auto-detect is the slot of his first pick, exactly', () => {
  for (const slot of [1, 6, 11, 12]) {
    const first = app.myTurns(slot, 12, 16)[0];
    const entries = names.slice(0, first + 3).map(n => ({ name: n }));
    assert.equal(app.inferSlot(entries, [names[first - 1]], 0, 12), slot);
  }
});

test('item 13: feedGaps reports a pick that sits away from his turn, and a pick only the roster has', () => {
  assert.deepEqual(app.feedGaps([{ turn: 35, index: 30, name: 'X', src: 'feed' }]), [{ turn: 35, at: 31, name: 'X', missing: 4 }]);
  assert.deepEqual(app.feedGaps([{ turn: 35, index: 34, name: 'X', src: 'roster' }]), [{ turn: 35, at: null, name: 'X', missing: null }]);
  assert.deepEqual(app.feedGaps([{ turn: 35, index: 34, name: 'X', src: 'feed' }]), []);
});

test('item 13: divergence is judged on the card shown on the clock when its picks match', () => {
  const s = newSession();
  for (let n = 1; n <= 34; n++) deliver(s, msg(ticker(names, n), roster(n)));
  const shown = s.core.cardAt[35];
  assert.ok(shown, 'the card at 35 was shown');
  shown.card = Object.assign({}, shown.card, { top: 'Someone Else Entirely', rows: [{ name: 'Someone Else Entirely', pos: 'WR', placeholder: false }] });
  for (let n = 35; n <= 36; n++) deliver(s, msg(ticker(names, n), roster(n)));
  assert.equal(s.core.divergences[35].top, 'Someone Else Entirely', 'judged against the card he saw');
});

test('item 13: opponents\' unknown-position picks count toward no position', () => {
  const picks = Array.from({ length: 12 }, (_, i) => ({ name: `Off ${i}`, pos: 'UNK' })).concat(names.slice(0, 22).map(n => {
    const m = app.fuzzyMatchPlayer(n, players); return { name: m, pos: players.find(p => p.name === m).pos };
  }));
  const card = list => app.decisionCard({ picks: list, mine: [] }, { players, format: 'STD', rankSources: {} }, { teams: 12, rounds: 16, slot: 11, scoring: 'STD' }, RULES);
  const c = card(picks);
  assert.deepEqual(c.have, { RB: 0, WR: 0, QB: 0, TE: 0 });
  // An opponent's pick of unknown position changes nothing a kicker would not.
  const asK = card(picks.map(p => (p.pos === 'UNK' ? { name: p.name, pos: 'K' } : p)));
  assert.deepEqual(c.left, asK.left);
  assert.deepEqual(c.menu, asK.menu);
});

test('item 13: the late "no FFC ADP" relaxation, and a forced slot whose options are all gated, still give a top', () => {
  const ps = players.filter(p => p.priceSrc !== 'board').slice(0, 40);
  const c = app.decisionCard({ picks: [], mine: [] }, { players: ps, gems: {}, format: 'STD', rankSources: {} }, { teams: 12, rounds: 16, slot: 1, scoring: 'STD' }, RULES);
  assert.ok(c.top, 'a fallback-priced player goes first when nobody has an FFC ADP');
  assert.match(c.topWhy, /nobody left with an FFC ADP passes the gates/);
  // A forced RB slot where every RB is held back (no FFC ADP): the first one
  // still goes, marked overridden.
  const tiny = { teams: 2, rounds: 3, slot: 1, scoring: 'STD', starters: { QB: 0, RB: 1, WR: 0, TE: 0, K: 0, DST: 0 }, flex: 0 };
  const f = app.decisionCard({ picks: [{ name: 'a', pos: 'WR' }, { name: 'b', pos: 'WR' }, { name: 'c', pos: 'WR' }, { name: 'd', pos: 'WR' }], mine: [] },
    { players: ps, gems: {}, format: 'STD', rankSources: {} }, tiny, RULES);
  assert.deepEqual(f.forced, ['RB']);
  assert.ok(f.top && f.rows[0].pos === 'RB', `forced top ${f.top}`);
  assert.match(f.rows[0].gates.join(), /^overridden/);
});

test('item 10: a lineup the card cannot draft for is a blocking problem; the Lineup row is read from the league', () => {
  const L = { starters: { QB: 1, RB: 2, WR: 2, TE: 1, 'RB/WR': 1, OP: 1, K: 1, DST: 1 } };
  assert.match(app.leagueLineup(L).text, /1 OP/);
  assert.deepEqual(app.blockingProblems({ season: 2027, league: L, now: Date.parse('2027-08-01T00:00:00Z') }).map(p => p.id), ['lineup']);
  const rows = app.setupRows({ numTeams: 12, numRounds: 16, draftSlot: 3, scoringFormat: 'STD' }, null, 'STD', L);
  assert.match(rows.find(r => r[0] === 'Lineup')[1], /1 OP \(from|1 OP, K, D\/ST \(from the league file\)/);
});

test('item 6: a board or league from another season, or a past draft, is a blocking problem; setup offers no league values', () => {
  const league = { season: 2026, teams: 12, rounds: 16, my_slot: 11, draft_date: '2026-09-06T13:30:00Z' };
  const p = app.blockingProblems({ season: 2026, league, now: Date.parse('2027-02-15T12:00:00Z') });
  assert.deepEqual(p.map(x => x.id), ['season', 'past-draft']);
  assert.deepEqual(app.blockingProblems({ season: 2027, league: Object.assign({}, league, { season: 2027, draft_date: '2027-09-05T13:30:00Z' }),
    now: Date.parse('2027-09-05T10:00:00Z') }), []);
  const rows = app.setupRows({ numTeams: 10, numRounds: 15, draftSlot: 0, scoringFormat: 'STD' }, null, 'STD', league, true);
  assert.ok(rows.every(r => !r[2]), 'no league values offered from a blocked file');
});

test('item 13: a name you un-picked (Sleeper or roster) is left out of the log; your own picks are never on the card', () => {
  const e = app.derivePickLog({ raw: [], sleeperLog: [players[0].name, players[1].name], unpicked: [players[1].name], players });
  assert.deepEqual(e.map(x => x.name), [players[0].name]);
  // A roster player the pick list does not carry still counts as taken.
  const mineP = players.find(p => p.pos === 'WR' && p.priceSrc === 'board');
  const c = app.decisionCard({ picks: [], mine: [{ name: mineP.name, pos: mineP.pos }] }, { players, gems: {}, format: 'STD', rankSources: {} },
    { teams: 12, rounds: 16, slot: 1, scoring: 'STD' }, RULES);
  assert.ok(!c.rows.some(r => r.name === mineP.name) && !c.menu.some(r => r.name === mineP.name));
});
