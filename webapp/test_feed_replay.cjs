// Hostile-input replays: the owner's real 2026 draft (ESPN, 12 teams, 16
// rounds, slot 11) fed through the page's own feed path — the same pure
// functions initApp calls, in the same order: feedProblemFor (the "new
// draft?" guard), feedApply, feedSync, feedCard + feedCardShown — once
// clean and once per kind of bad input. After each, the pick log, your
// roster, the attribution of your picks, the card at each of your turns,
// the divergence verdicts and the draft-log audit must equal the clean run.
//
// The extension posts what ESPN's room shows: a ticker of recent picks
// (`.pick__message-information`, assumed here to hold the last 12 — the real
// length was never measured, see README) and your roster (cells marked
// myTeam). Board: fixtures/board_2026_std.json, the draft-day board.
// Run: node --test webapp/test_feed_replay.cjs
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
const ctx = { players, teams: 12, rounds: 16, draftSlot: 11,
  cardData: { players, gems: {}, prevSeason: BOARD.prevSeason, contentHash: BOARD.contentHash, rankSources: BOARD.rankSources, format: 'STD' },
  cardSettings: { teams: 12, rounds: 16, scoring: 'STD' }, rules: RULES };
const WINDOW = 12;
const names = DRAFT.picks.map(p => p.player);
const myTurns = app.myTurns(11, 12, 16);

function newSession() {
  return { core: { extState: {}, extPickedRaw: [], tickerDir: null, sleeperLog: [], manualPicked: [], manualTeam: [], unpicked: [],
    posOverrides: {}, divergences: {}, logged: [], logEnded: false, cardAt: {} },
  events: [], shown: null, saved: null, persist: true, guards: [] };
}
// localStorage: everything but the in-memory card memory (cardAt).
function persist(s) {
  if (!s.persist) return;
  const { cardAt, ...rest } = s.core;
  s.saved = JSON.parse(JSON.stringify(rest));
}
function reload(s) {
  s.core = Object.assign(JSON.parse(JSON.stringify(s.saved)), { cardAt: {} });
  s.shown = null;
}
// One bridge message, handled the way applyExtMessage + renderAll handle it.
function deliver(s, data) {
  const g = app.feedProblemFor(s.core, data, players, 12, NOW);
  if (g) { s.guards.push(g); return; }
  app.feedApply(s.core, data, ctx);
  s.events.push(...app.feedSync(s.core, ctx).events);
  const d = app.feedDerive(s.core, ctx);
  const card = app.feedCard(s.core, ctx, d).card;
  if (card.onClock && !card.problem) {
    app.feedCardShown(s.core, card, d);
    const h = app.cardHash(card);
    if (h !== s.shown) {
      s.shown = h;
      s.events.push({ type: 'card_shown', pick: card.pick, card: { pick: card.pick, top: card.top, onClock: true, rulesVersion: card.rulesVersion } });
    }
  }
  persist(s);
}
// What the room shows once n picks are in.
function espn(n, { window = WINDOW, omit = [], reverse = false, extra = [] } = {}) {
  let ticker = [];
  for (let i = Math.max(1, n - window + 1); i <= n; i++) if (!omit.includes(i)) ticker.push(names[i - 1]);
  ticker = ticker.concat(extra);
  if (reverse) ticker.reverse();
  const roster = myTurns.filter(t => t <= n).map(t => names[t - 1]);
  return { picked_players: { site: 'espn', players: ticker, updatedAt: NOW }, roster_players: { site: 'espn', players: roster, updatedAt: NOW } };
}

function summary(s) {
  const d = app.feedDerive(s.core, ctx);
  const div = {};
  for (const [k, v] of Object.entries(s.core.divergences)) {
    div[k] = { took: v.took, top: v.top || null, rank: v.rank || null, same: Boolean(v.same), cardHash: v.cardHash, warnings: v.warnings || [] };
  }
  const lastPick = new Map();
  for (const e of s.events) if (e.type === 'pick') lastPick.set(e.overall, [e.player, e.pos, e.mine]);
  return {
    log: d.entries.map(e => `${e.name}:${e.pos}`),
    roster: d.roster.slice().sort(),
    attributed: d.attributed.map(a => [a.turn, a.name]),
    gaps: d.gaps,
    cards: d.attributed.map((a, k) => app.cardHash(app.feedEngineAt(d, k, ctx).eng.card)),
    divergences: div,
    picks: [...lastPick.entries()].sort((a, b) => a[0] - b[0]),
    audit: app.auditRows(s.events),
  };
}

let CLEAN = null;
function clean() {
  if (CLEAN) return CLEAN;
  const s = newSession();
  for (let n = 1; n <= 192; n++) deliver(s, espn(n));
  CLEAN = { s, sum: summary(s) };
  return CLEAN;
}
function assertSame(s, label) {
  const want = clean().sum;
  const got = summary(s);
  assert.deepEqual(s.guards, [], `${label}: the "new draft?" prompt fired mid-draft`);
  for (const k of Object.keys(want)) assert.deepEqual(got[k], want[k], `${label}: ${k} differs from the clean replay`);
}

test('clean replay: 192 picks, his 16 turns attributed from the roster, one verdict per turn', () => {
  const { sum } = clean();
  assert.equal(sum.log.length, 192);
  assert.deepEqual(sum.attributed.map(a => a[0]), myTurns);
  assert.deepEqual(sum.attributed.map(a => a[1]), myTurns.map(t => app.fuzzyMatchPlayer(names[t - 1], players) || names[t - 1]));
  assert.deepEqual(Object.keys(sum.divergences).map(Number).sort((a, b) => a - b), myTurns);
  assert.deepEqual(sum.gaps, []);
  assert.equal(sum.audit.length, 16);
  assert.ok(sum.audit.every(r => r.cardTop && r.took), JSON.stringify(sum.audit));
  // Off-board picks keep their slot; their position is the feed's (D/ST by
  // name) or unknown, never a guessed kicker.
  assert.equal(sum.log[178], 'Raiders D/ST:DST');
  assert.equal(sum.log[181], 'Trey Smack:UNK');
});

test('picks that arrive late or out of order land in their own place', () => {
  const s = newSession();
  for (let n = 1; n <= 192; n++) {
    // Every 5th pick: the scrape that would have shown pick n-1 never comes,
    // and the next one misses it (still rendering); the scrape after shows it
    // between its neighbours.
    if (n % 5 === 4 && n < 192) continue;
    deliver(s, espn(n, n % 5 === 0 ? { omit: [n - 1] } : {}));
  }
  assertSame(s, 'late picks');
});

test('a newest-first ticker is read in the right order', () => {
  const s = newSession();
  for (let n = 1; n <= 192; n++) deliver(s, espn(n, { reverse: true }));
  assertSame(s, 'reversed ticker');
});

test('bursts of 13 picks between messages, with a ticker long enough to show them (16), miss none of your turns', () => {
  // A burst LONGER than the ticker is tested for real in test_feed_hostile.cjs
  // (item 1 + 12): the room's pick number gives the true count and the gap.
  // Review 2026-11-29 §2 bug 4: divergence looked only at the last 12 picks.
  const s = newSession();
  for (let n = 13; n <= 192; n += 13) deliver(s, espn(n, { window: 16 }));
  deliver(s, espn(192, { window: 16 }));
  assertSame(s, 'bursts of 13');
});

test('every message twice, and names repeated inside a message', () => {
  const s = newSession();
  for (let n = 1; n <= 192; n++) {
    const m = espn(n);
    m.picked_players.players = m.picked_players.players.concat(m.picked_players.players.slice(-3));
    deliver(s, m);
    deliver(s, JSON.parse(JSON.stringify(m)));
  }
  assertSame(s, 'duplicates');
});

test('a tab asleep for ten picks catches up without a prompt', () => {
  const s = newSession();
  for (let n = 1; n <= 192; n++) {
    if ((n >= 28 && n <= 37) || (n >= 100 && n <= 109) || (n >= 150 && n <= 159)) continue;   // spans turns 35, 107, 155, 158
    deliver(s, espn(n));
  }
  assertSame(s, 'asleep');
});

test('off-board and alias names count once and keep their slot', () => {
  const s = newSession();
  const alias = { 'James Cook III': 'James Cook', 'Kenneth Walker III': 'Kenneth Walker', "Ja'Marr Chase": "Ja'Marr Chase " };
  for (let n = 1; n <= 192; n++) {
    const m = espn(n);
    // A later scrape spells an earlier pick another way.
    m.picked_players.players = m.picked_players.players.map((x, i) => (i === 0 && alias[x] ? alias[x] : x));
    deliver(s, m);
  }
  assertSame(s, 'aliases');
});

test('a reload mid-draft resumes from saved state and the bridge replay', () => {
  const s = newSession();
  for (let n = 1; n <= 192; n++) {
    deliver(s, espn(n));
    if (n === 34 || n === 90 || n === 181) { reload(s); deliver(s, espn(n)); }   // reload on the clock (35) and late
  }
  assertSame(s, 'reload');
});

test('storage full: the session keeps going on screen and ends equal', () => {
  const s = newSession();
  for (let n = 1; n <= 192; n++) {
    if (n === 60) s.persist = false;      // every save from here on fails (banner shown in the page)
    deliver(s, espn(n));
  }
  assertSame(s, 'storage full');
});

test('storage full and then a reload: lost picks are reported as gaps, never judged on a wrong card', () => {
  // Honest limit: ESPN's ticker holds only recent picks, so picks made while
  // nothing could be saved and before the ticker window cannot be rebuilt.
  const s = newSession();
  for (let n = 1; n <= 100; n++) { if (n === 60) s.persist = false; deliver(s, espn(n)); }
  reload(s);
  for (let n = 100; n <= 120; n++) deliver(s, espn(n));
  assert.deepEqual(s.guards, [], 'your roster still matches: no "new draft?" prompt');
  const sum = summary(s);
  const want = clean().sum;
  assert.deepEqual(sum.roster, want.roster.filter(n => want.attributed.some(a => a[1] === n && a[0] <= 120)), 'the roster is whole');
  assert.ok(sum.gaps.length > 0, 'the gap is reported');
  for (const [turn, v] of Object.entries(sum.divergences)) {
    if (Number(turn) < 60) assert.deepEqual(v, want.divergences[turn], `turn ${turn} was judged before the loss`);
  }
  for (const g of sum.gaps) assert.equal(sum.divergences[g.turn], undefined, `turn ${g.turn} is not judged on an incomplete log`);
});

test('a burst larger than the ticker window is reported as a gap, not judged', () => {
  const s = newSession();
  for (let n = 1; n <= 40; n++) deliver(s, espn(n));
  deliver(s, espn(70, { window: 12 }));     // 30 picks in one go, ticker shows 12: picks 41-58 are never seen
  const sum = summary(s);
  assert.deepEqual(s.guards, []);
  assert.deepEqual(sum.attributed, clean().sum.attributed.filter(a => a[0] <= 70), 'who you took comes from your roster, not from the gappy log');
  assert.ok(sum.gaps.some(g => g.turn === 59 || g.turn === 62), JSON.stringify(sum.gaps));
  assert.equal(sum.divergences[59], undefined);
  assert.equal(sum.divergences[62], undefined);
});

test('an off-board pick of yours with no position leaves the K slot open (kicker bug)', () => {
  // The old page guessed every off-board name was a kicker.
  const s = newSession();
  const swap = new Map([[134, 'Not On Board Guy']]);       // his pick at 134 replaced by a name the board lacks
  const nm = i => swap.get(i) || names[i - 1];
  for (let n = 1; n <= 181; n++) {
    let ticker = [];
    for (let i = Math.max(1, n - WINDOW + 1); i <= n; i++) ticker.push(nm(i));
    deliver(s, { picked_players: { site: 'espn', players: ticker, updatedAt: NOW },
      roster_players: { site: 'espn', players: myTurns.filter(t => t <= n).map(nm), updatedAt: NOW } });
  }
  const card = app.feedCard(s.core, ctx).card;
  assert.equal(card.pick, 182);
  assert.deepEqual(card.forced, ['K'], 'K is still open at his last pick');
  assert.equal(card.rows[0].pos, 'K');
  assert.match(card.openSlots.text, /position unknown, not counted: Not On Board Guy/);
});

test('Sleeper: picks from the available list, your picks from the roster panel', () => {
  // Sleeper sends the full AVAILABLE list (board players only), so K/D-ST
  // picks are invisible to it: compare through pick 105, before the first one.
  const boardName = n => app.fuzzyMatchPlayer(names[n - 1], players);
  const s = newSession();
  for (let n = 1; n <= 105; n++) {
    const taken = new Set(Array.from({ length: n }, (_, i) => boardName(i + 1)));
    deliver(s, { available_players: { site: 'sleeper', players: players.filter(p => !taken.has(p.name)).map(p => p.name), updatedAt: NOW },
      roster_players: { site: 'sleeper', players: myTurns.filter(t => t <= n).map(boardName), updatedAt: NOW } });
  }
  const sum = summary(s);
  const want = clean().sum;
  assert.deepEqual(s.guards, []);
  assert.deepEqual(sum.log, want.log.slice(0, 105));
  const upto = want.attributed.filter(a => a[0] <= 105);
  assert.deepEqual(sum.attributed, upto);
  for (const [turn] of upto) assert.deepEqual(sum.divergences[turn], want.divergences[turn], `turn ${turn}`);
});

test('Sleeper in bursts: your picks are still yours (roster), even where board order scrambles the burst', () => {
  // Sleeper gives a set, not an order: within one burst, opponents' picks
  // fall in board order. Your picks come from the roster panel and go to
  // your turn, so who you took at each turn never depends on that order.
  const boardName = n => app.fuzzyMatchPlayer(names[n - 1], players);
  const s = newSession();
  for (let n = 5; n <= 105; n += 5) {
    const taken = new Set(Array.from({ length: n }, (_, i) => boardName(i + 1)));
    deliver(s, { available_players: { site: 'sleeper', players: players.filter(p => !taken.has(p.name)).map(p => p.name), updatedAt: NOW },
      roster_players: { site: 'sleeper', players: myTurns.filter(t => t <= n).map(boardName), updatedAt: NOW } });
  }
  const sum = summary(s);
  assert.deepEqual(s.guards, []);
  assert.deepEqual(sum.attributed, clean().sum.attributed.filter(a => a[0] <= 105));
  assert.deepEqual(sum.gaps, []);
});
