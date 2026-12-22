// Draft-day guardrails: stale-draft detection, rounds sanity, mark chips,
// unranked labels and setup rows. Pure functions only — no DOM.
// Run: node --test webapp/test_ui_guards.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const app = require('./app.js');

const HOUR = 3600 * 1000;
const NOW = Date.parse('2026-09-05T20:00:00Z');
const meta = (o = {}) => ({ v: app.DRAFT_META_VERSION, season: 2026, ...o });

test('a saved draft with no picks never prompts', () => {
  assert.equal(app.staleDraftReason(null, 0, NOW, 2026), null);
  assert.equal(app.staleDraftReason(meta({ lastPickAt: NOW - 400 * 24 * HOUR }), 0, NOW, 2026), null);
});

test('legacy state without metadata counts as unknown and prompts', () => {
  assert.deepEqual(app.staleDraftReason(null, 118, NOW, 2026), { reason: 'unknown' });
  assert.deepEqual(app.staleDraftReason({ pickCount: 5 }, 5, NOW, 2026), { reason: 'unknown' });
  assert.deepEqual(app.staleDraftReason(meta(), 5, NOW, 2026), { reason: 'unknown' }, 'no timestamps');
});

test('last season, or a day of silence, prompts; a live draft does not', () => {
  assert.deepEqual(app.staleDraftReason(meta({ season: 2025, lastPickAt: NOW - HOUR }), 118, NOW, 2026),
    { reason: 'season', season: 2025 });
  const old = app.staleDraftReason(meta({ lastPickAt: NOW - 25 * HOUR }), 40, NOW, 2026);
  assert.equal(old.reason, 'old');
  assert.equal(app.staleDraftReason(meta({ lastPickAt: NOW - 2 * HOUR }), 40, NOW, 2026), null);
  // Continuing an old draft on purpose stamps ackAt, which resets the clock.
  assert.equal(app.staleDraftReason(meta({ lastPickAt: NOW - 50 * HOUR, ackAt: NOW - HOUR }), 40, NOW, 2026), null);
});

test('a feed that shares nothing with a round-deep saved draft conflicts', () => {
  const raw = Array.from({ length: 30 }, (_, i) => `Player ${i}`);
  assert.equal(app.feedConflict({ raw }, { picked: ['New A', 'New B'] }, 12).reason, 'picks');
  // A normal ticker update overlaps the saved picks.
  assert.equal(app.feedConflict({ raw }, { picked: ['Player 29', 'New A'] }, 12), null);
  // Under a round saved, a short ticker of new names is normal (ESPN shows recent picks only).
  assert.equal(app.feedConflict({ raw: raw.slice(0, 2) }, { picked: ['New A'] }, 12), null);
  // Whitespace variants of the same name are the same name.
  assert.equal(app.feedConflict({ raw: raw.slice(0, 12) }, { picked: [' Player 3 '] }, 12), null);
});

test('a tab that slept past the ticker window is the same draft when your roster still matches', () => {
  // Review 2026-11-29 §2: the "start a new draft?" prompt could fire mid-draft
  // when the extension missed more picks than ESPN's ticker shows.
  const raw = Array.from({ length: 40 }, (_, i) => `Player ${i}`);
  const saved = { raw, roster: ['Player 10', 'Player 13', 'Player 34'] };
  const burst = Array.from({ length: 8 }, (_, i) => `New ${i}`);
  assert.equal(app.feedConflict(saved, { picked: burst, roster: ['Player 10', 'Player 13', 'Player 34', 'New 3'] }, 12), null);
  // Without the roster (or with a disjoint one) it is still raised.
  assert.equal(app.feedConflict(saved, { picked: burst }, 12).reason, 'picks');
  assert.equal(app.feedConflict(saved, { picked: burst, roster: ['Q', 'R'] }, 12).reason, 'picks');
});

test('a feed replaying the opening picks of a draft we are far past is a new draft', () => {
  // Yesterday's mock went 60 picks; today's real draft opens with the same
  // two names. Shared names prove nothing; their position does.
  const raw = Array.from({ length: 60 }, (_, i) => `Player ${i}`);
  const r = app.feedConflict({ raw }, { picked: ['Player 0', 'Player 1'] }, 12);
  assert.equal(r.reason, 'restart');
  assert.equal(r.at, 2);
  // A ticker of the latest picks (with one new name) is a continuing draft.
  assert.equal(app.feedConflict({ raw }, { picked: ['Player 55', 'Player 59', 'New'] }, 12), null);
  // Within two rounds of the end is still the live edge.
  assert.equal(app.feedConflict({ raw }, { picked: ['Player 40'] }, 12), null);
  assert.match(app.guardText(r, 60, 'x', NOW).why, /opening picks/);
});

test('your roster in the room sharing no one with the saved roster conflicts; undo does not', () => {
  const saved = { raw: [], roster: ['A', 'B', 'C'] };
  assert.equal(app.feedConflict(saved, { roster: [] }, 12).reason, 'roster');
  assert.equal(app.feedConflict(saved, { roster: ['X'] }, 12).reason, 'roster');
  assert.equal(app.feedConflict(saved, { roster: ['A', 'B'] }, 12), null, 'undo of one pick');
  assert.equal(app.feedConflict({ raw: [], roster: ['A'] }, { roster: [] }, 12), null, 'one-player roster');
});

test('a Sleeper snapshot showing far fewer picks than saved conflicts', () => {
  assert.equal(app.feedConflict({ raw: [], sleeperPicks: 40 }, { sleeperPicks: 3 }, 12).reason, 'sleeper');
  assert.equal(app.feedConflict({ raw: [], sleeperPicks: 40 }, { sleeperPicks: 39 }, 12), null);
  assert.equal(app.feedConflict({ raw: [], sleeperPicks: 1 }, { sleeperPicks: 0 }, 12), null);
});

test('extension replays stamped over a day ago are old; unstamped ones are not judged', () => {
  assert.equal(app.feedIsOld([{ updatedAt: NOW - 30 * 24 * HOUR }], NOW), NOW - 30 * 24 * HOUR);
  assert.equal(app.feedIsOld([{ updatedAt: NOW - 30 * 24 * HOUR }, { updatedAt: NOW - 60000 }], NOW), null);
  assert.equal(app.feedIsOld([{ players: [] }], NOW), null);
});

test('the prompt names date, count and the reason', () => {
  const t = app.guardText({ reason: 'season', season: 2025 }, 118, 'Sep 1, 2025', NOW);
  assert.equal(t.title, 'Saved draft from Sep 1, 2025, 118 picks — continue it or start a new draft?');
  assert.match(t.why, /2025 season/);
  assert.match(app.guardText({ reason: 'old', ageMs: 3 * 24 * HOUR }, 1, 'x', NOW).title, /1 pick —/);
  assert.match(app.guardText({ reason: 'old', ageMs: 3 * 24 * HOUR }, 1, 'x', NOW).why, /3 days ago/);
  assert.match(app.guardText({ reason: 'picks', incoming: 4 }, 30, 'x', NOW).why, /4 incoming, none match/);
  assert.match(app.guardText({ reason: 'manual' }, 30, 'today', NOW).title, /^Start a new draft\? The current one \(today, 30 picks\)/);
});

test('rounds mismatch: past the total says so with the fix; exactly at it asks', () => {
  assert.equal(app.roundsProblem(100, 12, 16), null);
  const over = app.roundsProblem(181, 12, 15);
  assert.equal(over.kind, 'over');
  assert.equal(over.message, 'Pick 182 is beyond 12 x 15 = 180 — rounds is probably wrong');
  assert.equal(over.fixRounds, 16);
  const at = app.roundsProblem(180, 12, 15);
  assert.equal(at.kind, 'complete');
  assert.equal(at.fixRounds, 16);
  // Pick 182 is a valid pick in the 16-round league.
  assert.equal(app.roundsProblem(181, 12, 16), null);
  assert.equal(app.roundsProblem(0, 12, 16), null);
});

test('default league shape is 16 rounds', () => {
  assert.equal(app.DEFAULT_SETTINGS.numRounds, 16);
  // Pick 182 belongs to slot 11 in a 12-team snake.
  assert.equal(app.snakeTeamForPick(182, 12), 11);
});

test('no Buy/Fade marks: the helpers are gone and the shipped app never says Buy or Fade', () => {
  for (const k of ['FM_LABEL', 'fmTopic', 'fmChipText']) assert.equal(app[k], undefined, k);
  const src = require('node:fs').readFileSync(require('node:path').join(__dirname, 'app.js'), 'utf8');
  assert.doesNotMatch(src, /fmarks|Fade ·|Buy ·|conflict_fade_mark|guide_te_dead_zone|marks_term/);
  const html = require('node:fs').readFileSync(require('node:path').join(__dirname, 'index.html'), 'utf8');
  assert.doesNotMatch(html, /buy\/fade|Model marks/i);
});

test('row tags say why a row is tinted', () => {
  assert.deepEqual(app.rowTags({}).map(t => t.text), []);
  assert.deepEqual(app.rowTags({ handcuffFor: 'Christian McCaffrey', goneAt: 90 }).map(t => t.text),
    ['backs up your McCaffrey', 'predicted gone ~#90']);
  assert.equal(app.rowTags({ goneAt: 90 })[0].cls, 'tag-gone');
});

test('unranked players say "no ADP" with the sample size, never a dash', () => {
  const najee = { name: 'Najee Harris', rank: '—', rankNum: 9999, adp: '' };
  assert.deepEqual(app.rankLabel(najee, 15), { text: 'no ADP', none: true,
    title: 'Outside the 15-round ADP sample — no mock-draft price' });
  const godwin = { name: 'Chris Godwin', rank: '84', rankNum: 84, adp: '81.3' };
  assert.deepEqual(app.rankLabel(godwin, 15), { text: '84', none: false, title: 'FFC average pick: 81.3' });
});

test('the setup card lists every league assumption', () => {
  const rows = app.setupRows({ numTeams: 12, numRounds: 16, draftSlot: 11, scoringFormat: 'STD' }, '2026-09-05', 'STD');
  assert.deepEqual(rows.map(r => r[0]), ['League', 'Rounds', 'Your slot', 'Scoring', 'Lineup', 'Board data']);
  assert.deepEqual(rows.map(r => r[1]).slice(0, 4), ['12 teams', '16', '11', 'STD']);
  assert.match(rows[4][1], /flex \(RB\/WR\)/);
  assert.equal(rows[5][1], 'ADP through 2026-09-05');
  const missing = app.setupRows({ numTeams: 12, numRounds: 16, draftSlot: 0, scoringFormat: 'PPR' }, null, 'STD');
  assert.equal(missing[2][1], 'auto (from your first pick)');
  assert.equal(missing[3][1], 'PPR (data missing — using STD)');
});

test('extension silence counts only during an active draft, after a minute', () => {
  assert.equal(app.extSilenceMs(NOW - 90000, NOW, true), 90000);
  assert.equal(app.extSilenceMs(NOW - 30000, NOW, true), 0);
  assert.equal(app.extSilenceMs(NOW - 90000, NOW, false), 0);
  assert.equal(app.extSilenceMs(0, NOW, true), 0);
  assert.equal(app.formatAgo(75000), '1m 15s');
  assert.equal(app.formatAgo(42000), '42s');
});

test('a followed draft of another size than your settings is said, with both sizes', () => {
  const info = { via: 'api', site: 'sleeper', teams: 14, rounds: 16, format: 'snake' };
  const r = app.setupMismatch(info, { numTeams: 12, numRounds: 16 });
  assert.match(r.text, /has 14 teams and 16 rounds; this tool is set to 12 and 16/);
  assert.equal(app.setupMismatch(info, { numTeams: 14, numRounds: 16 }), null);
  assert.equal(app.setupMismatch(undefined, { numTeams: 12, numRounds: 16 }), null);
  assert.equal(app.setupMismatch(Object.assign({}, info, { via: 'paste' }), { numTeams: 12, numRounds: 16 }), null, 'a paste is read with your own settings');
});

test('a backup with the payloads that carry no names can be read back', () => {
  const extState = { picked_players: { site: 'sleeper', players: ['A B'], authoritative: true }, draft_info: { via: 'api', teams: 12 },
    draft_clock: { site: 'espn', pick: 3 }, draft_source: { site: 'sleeper', draftId: '1' } };
  const backup = { app: 'ff-draft-tool', version: 1, extState };
  assert.equal(app.validDraftBackup(backup), true);
  assert.equal(app.validDraftBackup(Object.assign({}, backup, { extState: { picked_players: { site: 'espn' } } })), false, 'picks without a list of names');
  assert.equal(app.validDraftBackup(Object.assign({}, backup, { extState: { draft_info: 'x' } })), false);
});
