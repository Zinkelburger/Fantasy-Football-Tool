// Draft sources (draft-sources.js) and the extension's redacted capture.
//
// REAL data: fixtures/sources/sleeper_*.json are Sleeper public-API answers
// for real 2026 drafts, recorded 2026-12-21 by record_sleeper.cjs with every
// user, league and draft id and name removed. All were read AFTER the drafts
// finished: how the API behaves while picks are being made is not covered by
// a recording. Tests that say "synthetic" build or change the data by hand.
// Run: node --test webapp/test_draft_sources.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const D = require('./draft-sources.js');
const app = require('./app.js');
const { strip } = require('./fixtures/sources/record_sleeper.cjs');

const FIX = path.join(__dirname, 'fixtures', 'sources');
const load = n => JSON.parse(fs.readFileSync(path.join(FIX, `sleeper_${n}.json`), 'utf8'));
const BOARD = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'board_2026_std.json'), 'utf8')).players;
const APP_SRC = fs.readFileSync(path.join(__dirname, 'app.js'), 'utf8');
const INTEGRATED = APP_SRC.includes('draft_info') ? false : 'app.js does not have the docs/SITE-SUPPORT.md integration yet';
const clone = x => JSON.parse(JSON.stringify(x));
const newCore = () => ({ extState: {}, extPickedRaw: [], sleeperLog: [], manualPicked: [], manualTeam: [], unpicked: [] });
const ctxFor = m => ({ players: BOARD, teams: m.teams, rounds: m.rounds, draftSlot: m.mySlot || 0, league: D.toLeague(m) });
const isPlayer = n => Boolean(app.fuzzyMatchPlayer(n, BOARD));

/* ---------------------------------------------------------- Sleeper, real */
const REAL = ['snake10_ppr', 'rr3_12_superflex_trades', 'rr3_14_trades', 'linear12_trades'];

test('real drafts: every pick has its number, seat, position and a name', () => {
  for (const n of REAL) {
    const raw = load(n);
    const m = D.sleeper.parse(raw);
    assert.equal(m.picks.length, raw.draft.settings.teams * raw.draft.settings.rounds, n);
    m.picks.forEach((p, i) => {
      assert.equal(p.pick, i + 1);
      assert.ok(p.name.length > 3 && p.slot >= 1 && p.slot <= m.teams, `${n} pick ${p.pick}`);
      assert.ok(p.pos && p.team !== undefined);
    });
    assert.equal(m.status, 'complete');
    assert.equal(m.season, 2026);
  }
});

test('real drafts: snake, third-round reversal and linear order match Sleeper\'s own seats', () => {
  for (const n of REAL) {
    const raw = load(n);
    const s = raw.draft.settings;
    const rev = raw.draft.type === 'snake' ? s.reversal_round : 0;
    for (const p of raw.picks) assert.equal(D.seatForPick(p.pick_no, s.teams, raw.draft.type, rev), p.draft_slot, `${n} pick ${p.pick_no}`);
  }
  assert.equal(load('linear12_trades').draft.settings.reversal_round, 3, 'Sleeper sets it on a linear draft and ignores it');
});

test('real drafts: owners worked out from the trade list alone are who really picked', () => {
  let moved = 0;
  for (const n of REAL) {
    const raw = load(n);
    const before = D.sleeper.parse(Object.assign({}, raw, { picks: [] }));   // before the first pick
    const after = D.sleeper.parse(raw);
    assert.deepEqual(before.owners, after.picks.map(p => p.slot), n);
    moved += raw.picks.filter((p, i) => p.draft_slot !== after.owners[i]).length;
  }
  assert.equal(moved, 4 + 22 + 14, 'traded picks in the recordings');
});

test('real drafts: names go through the app\'s matcher; none matches a different position', () => {
  const pos = new Map(BOARD.map(p => [p.name, p.pos]));
  const off = [];
  for (const n of REAL) for (const p of D.sleeper.parse(load(n)).picks) {
    if (!['QB', 'RB', 'WR', 'TE'].includes(p.pos)) continue;
    const hit = app.fuzzyMatchPlayer(p.name, BOARD);
    if (!hit) off.push(p.name); else assert.equal(pos.get(hit), p.pos, `${p.name} -> ${hit}`);
  }
  assert.ok(off.length < 15, `off the board: ${off.join(', ')}`);
});

test('real draft through the app\'s feed: log order, count, defenses, unmatched names', () => {
  const m = D.sleeper.parse(load('snake10_ppr'), { mySlot: 4 });
  const core = newCore();
  app.feedApply(core, D.toFeed(m, 1), ctxFor(m));
  const d = app.feedDerive(core, ctxFor(m));
  assert.equal(d.entries.length, 150);
  assert.equal(d.entries.filter(e => e.pos === 'DST').length, 9);
  assert.deepEqual(d.attributed.map(a => a.turn), app.myTurns(4, 10, 15));
  assert.deepEqual(d.gaps, []);
  const offBoard = m.picks.filter(p => !['DST'].includes(p.pos) && !isPlayer(p.name)).map(p => p.name);
  for (const name of offBoard) assert.ok(d.entries.some(e => e.name === name), `${name} kept in the log`);
  for (const name of d.unmatched) assert.ok(offBoard.includes(name));
});

test('scoring and lineup come from the league, else from the draft', () => {
  const raw = load('rr3_12_superflex_trades');
  const m = D.sleeper.parse(raw);
  assert.equal(m.scoring, 'half', 'the draft only says "2qb"');
  assert.deepEqual(m.starters, { QB: 1, RB: 2, WR: 3, TE: 1, 'RB/WR/TE': 2, OP: 1 });
  const mock = D.sleeper.parse(Object.assign({}, raw, { league: null }));
  assert.equal(mock.scoring, null);
  assert.match(mock.problems.join(), /check the scoring/);
  assert.deepEqual(mock.starters, m.starters);
});

test('unsupported formats are said, in words', () => {
  const sf = D.sleeper.parse(load('rr3_12_superflex_trades')).unsupported.join(' ');
  assert.match(sf, /Superflex/);
  assert.match(sf, /RB\/WR\/TE flex/);
  assert.match(D.sleeper.parse(load('rr3_14_trades')).unsupported.join(' '), /14 teams/);
  assert.match(D.sleeper.parse(load('linear12_trades')).unsupported.join(' '), /0\.75 extra per catch.*touchdowns score 6/);
  const a = D.sleeper.parse(load('auction12'));
  assert.equal(a.format, 'auction');
  assert.equal(a.unsupported.length, 1);
  assert.match(a.unsupported[0], /auction/);
  assert.deepEqual(Object.keys(D.toFeed(a, 1)), ['draft_info'], 'no picks go to a board that needs a pick order');
  const known = D.formatProblems({ format: 'snake', teams: 12, passTd: 4, starters: { QB: 1, RB: 2, WR: 2, TE: 1, 'RB/WR': 1, K: 1, DST: 1 } });
  assert.deepEqual(known, [], 'the format the card was tested on');
  assert.equal(D.formatProblems({ format: 'snake', teams: 12, starters: { QB: 2, TE: 2, LB: 1, 'RB/WR': 2 } }).length, 4);
});

test('toLeague has the league file\'s shape: pick owners and lineup check work unchanged', () => {
  const m = D.sleeper.parse(load('rr3_14_trades'), { mySlot: 3 });
  const L = D.toLeague(m);
  assert.deepEqual(app.pickOwners(L, 14, 16).owners, m.owners);
  assert.deepEqual(app.leagueLineup(L).unsupported.sort(), ['OP', 'RB/WR/TE']);
  assert.equal(L.my_slot, 3);
});

test('draft links and ids', () => {
  assert.equal(D.sleeper.parseRef(' https://sleeper.com/draft/nfl/1234567890123456789?ftue=x '), '1234567890123456789');
  assert.equal(D.sleeper.parseRef('sleeper.app/draft/nfl/1234567890123456789'), '1234567890123456789');
  assert.equal(D.sleeper.parseRef('1234567890123456789'), '1234567890123456789');
  for (const bad of ['', 'https://sleeper.com/leagues/1234567890123456789', '12', 'https://evil.example/1234']) assert.equal(D.sleeper.parseRef(bad), null);
});

/* ----------------------------------------------- Sleeper, changed by hand */
test('synthetic: keepers parked on later picks are off the board but not counted', () => {
  const raw = load('snake10_ppr');
  raw.picks = raw.picks.filter(p => p.pick_no <= 12 || p.pick_no === 45 || p.pick_no === 13);
  raw.picks.filter(p => [13, 45].includes(p.pick_no)).forEach(p => { p.is_keeper = true; });
  const m = D.sleeper.parse(raw, { mySlot: raw.picks.find(p => p.pick_no === 45).draft_slot });
  const f = D.toFeed(m, 1).picked_players;
  assert.equal(f.players.length, 13, 'pick 13 is a keeper and the draft has passed it');
  assert.deepEqual(f.kept.map(k => [k.pick, k.mine]), [[45, true]]);
  raw.picks = raw.picks.filter(p => p.is_keeper);
  assert.equal(D.toFeed(D.sleeper.parse(raw), 1).picked_players.players.length, 0, 'before pick 1');
});

test('synthetic: a missing pick stays a hole, a repeated one is reported', () => {
  const raw = load('snake10_ppr');
  raw.picks = raw.picks.slice(0, 20).filter(p => p.pick_no !== 7);
  raw.picks.push(clone(raw.picks[2]));
  const m = D.sleeper.parse(raw);
  assert.match(m.problems.join(), /pick 3 twice/);
  const f = D.toFeed(m, 1).picked_players;
  assert.equal(f.players.length, 20);
  assert.equal(f.players[6], '(pick 7 not in the list)');
});

test('synthetic: no names or a wrong shape is loud', () => {
  const raw = load('snake10_ppr');
  raw.picks = [Object.assign(raw.picks[0], { metadata: null })];
  const m = D.sleeper.parse(raw);
  assert.equal(m.picks[0].name, 'Sleeper player 9221');
  assert.match(m.problems.join(), /no name/);
  assert.throws(() => D.sleeper.parse({ draft: { settings: {} } }), /league size/);
});

test('recording removes everything that identifies people, league or draft', () => {
  const dirty = { draft: { draft_id: '999888777666555444', league_id: '111222333444555666', type: 'snake', status: 'complete', season: '2026',
    creators: ['123123123123123123'], draft_order: { '123123123123123123': 1 }, metadata: { name: 'Secret League', description: 'x', scoring_type: 'ppr' },
    settings: { teams: 10, rounds: 15, slots_qb: 1, alpha_sort: 1 }, slot_to_roster_id: { 1: 1 } },
  picks: [{ pick_no: 1, round: 1, draft_slot: 1, roster_id: 1, picked_by: '123123123123123123', player_id: '9', metadata: { first_name: 'A', last_name: 'B', position: 'RB', team: 'DET', number: '1' } }],
  traded: [], league: { name: 'Secret League', avatar: 'zz', roster_positions: ['QB'], scoring_settings: { rec: 1, fum: -2 } } };
  const out = JSON.stringify(strip(dirty));
  assert.doesNotMatch(out, /Secret|\d{12,}|avatar|picked_by|creators/);
  for (const f of fs.readdirSync(FIX).filter(x => x.endsWith('.json'))) {
    assert.doesNotMatch(fs.readFileSync(path.join(FIX, f), 'utf8'), /\d{12,}|avatar|picked_by|creators|draft_order|display_name|"name"/, f);
  }
});

/* ------------------------------------------------------- pasted, synthetic */
const paste = (text, o = {}) => D.paste.parse(text, Object.assign({ teams: 12, rounds: 16, isPlayer }, o));
const brief = m => m.picks.map(p => [p.pick, p.name, p.pos, p.team]);

test('synthetic paste: the number styles sites use', () => {
  const want = [[1, 'Jahmyr Gibbs', 'RB', 'DET'], [2, 'Bijan Robinson', 'RB', 'ATL'], [14, 'Ja\'Marr Chase', 'WR', 'CIN']];
  for (const text of [
    '1.01 Jahmyr Gibbs RB DET\n1.02 Bijan Robinson RB ATL\n2.02 Ja\'Marr Chase WR CIN',
    '1. Jahmyr Gibbs, RB, DET\n2. Bijan Robinson, RB, ATL\n14. Ja\'Marr Chase, WR, CIN',
    'R1 P1 Jahmyr Gibbs (DET - RB)\nR1, P2 Bijan Robinson (ATL - RB)\nRound 2 Pick 2 Ja\'Marr Chase (CIN - WR)',
    'Round 1\n1 Gibbs, Jahmyr RB DET\n2 Robinson, Bijan RB ATL\nRound 2\n2 Chase, Ja\'Marr WR CIN',
    'Round\tPick\tTeam\tPlayer\tPos\tNFL\n1\t1\tSome Squad\tJahmyr Gibbs\tRB\tDET\n1\t2\tOther Guys\tBijan Robinson\tRB\tATL\n2\t2\tThird Ones\tJa\'Marr Chase\tWR\tCIN',
    '"Overall","Player","Pos","NFL"\n"1","Jahmyr Gibbs","RB","DET"\n"2","Bijan Robinson","RB","ATL"\n"14","Ja\'Marr Chase","WR","CIN"',
  ]) {
    const m = paste(text);
    assert.deepEqual(brief(m), want, text);
    assert.deepEqual(m.unread, []);
  }
});

test('synthetic paste: suffixes, defenses, fantasy team names beside the player', () => {
  const m = paste('1 Kenneth Walker III RB KC\n2 Chicago Bears DEF\n3 PHI D/ST\n4 Brian Thomas Jr. WR JAX\n5 Team Smith\tJahmyr Gibbs\tRB');
  assert.deepEqual(m.unread, []);
  assert.deepEqual(m.picks.map(p => p.name), ['Kenneth Walker III', 'Bears D/ST', 'Eagles D/ST', 'Brian Thomas Jr.', 'Jahmyr Gibbs']);
});

test('synthetic paste: nothing is dropped quietly', () => {
  const m = paste('1 Jahmyr Gibbs\n2 Zed Unknown\n3 Some Person\tOther Person\n4\n5 Bijan Robinson\n5 Puka Nacua\n999 Trey McBride');
  assert.deepEqual(brief(m).map(x => x.slice(0, 2)), [[1, 'Jahmyr Gibbs'], [2, 'Zed Unknown'], [5, 'Bijan Robinson']]);
  assert.deepEqual(m.unread.map(u => u.line), [3, 4, 6, 7]);
  assert.equal(D.toFeed(m, 1).picked_players.players.length, 5, 'unread picks 3 and 4 keep their places');
});

test('synthetic paste: a bare surname is reported, not guessed', () => {
  const m = paste('1 Robinson\n2 Jahmyr Gibbs');
  assert.deepEqual(brief(m).map(x => x[1]), ['Jahmyr Gibbs']);
  assert.match(m.unread[0].text, /Robinson/);
});

test('synthetic paste: a second paste adds, corrects and never doubles a player', () => {
  const a = paste('Jahmyr Gibbs\nBijan Robinson\nPuka Nacua');
  assert.deepEqual(a.picks.map(p => p.pick), [1, 2, 3]);
  const b = paste('3 Ja\'Marr Chase\n4 Puka Nacua', { prev: a });
  assert.deepEqual(b.picks.map(p => p.name), ['Jahmyr Gibbs', 'Bijan Robinson', 'Ja\'Marr Chase', 'Puka Nacua']);
  assert.deepEqual(paste('Trey McBride', { prev: b, startPick: 5 }).picks.map(p => p.pick), [1, 2, 3, 4, 5]);
});

// The five below were found by an independent review on 2026-12-21.
test('review 1: R.PP inside a table cell keeps its round', () => {
  const m = paste('Pick\tPlayer\tPos\n1.05\tJahmyr Gibbs\tRB\n2.03\tBijan Robinson\tRB\n2.10\tPuka Nacua\tWR');
  assert.deepEqual(m.picks.map(p => p.pick), [5, 15, 22]);
  assert.deepEqual(paste('Overall,Player\n1.05,Jahmyr Gibbs').picks.map(p => p.pick), [5]);
  assert.deepEqual(paste('Round,Pick,Player\n2,2.03,Jahmyr Gibbs\n3,1,Puka Nacua').picks.map(p => p.pick), [15, 25]);
});

test('review 2: one cell per line, whichever side the fantasy team is on', () => {
  for (const text of [
    '1.01\nJahmyr Gibbs\nTeam Alpha\n1.02\nBijan Robinson\nTeam Beta\n2.01\nPuka Nacua\nTeam Gamma',
    '1.01\nTeam Alpha\nJahmyr Gibbs\nRB\nDET\n1.02\nTeam Beta\nBijan Robinson\nRB\nATL\n2.01\nTeam Gamma\nPuka Nacua\nWR\nLAR',
  ]) {
    const m = paste(text);
    assert.deepEqual(brief(m).map(x => x.slice(0, 2)), [[1, 'Jahmyr Gibbs'], [2, 'Bijan Robinson'], [13, 'Puka Nacua']], text);
    assert.deepEqual(m.unread.map(u => u.text), ['Team Alpha', 'Team Beta', 'Team Gamma']);
  }
  assert.deepEqual(brief(paste('1.01\nJahmyr Gibbs\nRB\nDET')), [[1, 'Jahmyr Gibbs', 'RB', 'DET']]);
  // The only name under a number is that pick, on the board or not.
  const off = paste('1.01\nZed Unknown\n1.02\nJahmyr Gibbs');
  assert.deepEqual(brief(off).map(x => x.slice(0, 2)), [[1, 'Zed Unknown'], [2, 'Jahmyr Gibbs']]);
  assert.match(off.problems.join(), /Zed Unknown/);
  // Two unknown names: no guess, both shown, and the number is shown too.
  const two = paste('1.01\nTeam Alpha\nZed Unknown\n1.02\nJahmyr Gibbs\n1.03');
  assert.deepEqual(brief(two).map(x => x.slice(0, 2)), [[2, 'Jahmyr Gibbs']]);
  assert.deepEqual(two.unread.map(u => u.text), ['1.01', 'Team Alpha', 'Zed Unknown', '1.03']);
});

test('review 3: an unknown name needs a pick number to count', () => {
  const m = paste('Draft Results\nJahmyr Gibbs\nSort By\nBijan Robinson');
  assert.deepEqual(brief(m).map(x => x.slice(0, 2)), [[1, 'Jahmyr Gibbs'], [2, 'Bijan Robinson']]);
  assert.deepEqual(m.unread.map(u => u.text), ['Draft Results', 'Sort By']);
  const n = paste('1 Zed Unknown RB\n2 Jahmyr Gibbs');
  assert.deepEqual(brief(n).map(x => x.slice(0, 3)), [[1, 'Zed Unknown', 'RB'], [2, 'Jahmyr Gibbs', null]]);
  assert.match(n.problems.join(), /Pick 1: "Zed Unknown"/);
  // An unnumbered line with a position is some player's: his pick stays open.
  const k = paste('Jahmyr Gibbs\nZed Kicker K DAL\nBijan Robinson');
  assert.deepEqual(brief(k).map(x => x.slice(0, 2)), [[1, 'Jahmyr Gibbs'], [3, 'Bijan Robinson']]);
  assert.match(k.unread[0].why, /pick 2/);
});

test('synthetic paste: "CHI DEF" is a defense, not a note on the player above', () => {
  assert.deepEqual(brief(paste('Jahmyr Gibbs\nCHI DEF\nBijan Robinson')), [[1, 'Jahmyr Gibbs', null, null], [2, 'Bears D/ST', 'DST', 'CHI'], [3, 'Bijan Robinson', null, null]]);
  assert.deepEqual(brief(paste('1.01\nBears D/ST\nCHI DEF')), [[1, 'Bears D/ST', 'DST', 'CHI']]);
});

test('a real Sleeper draft written out as text reads back pick for pick', () => {
  const m = D.sleeper.parse(load('snake10_ppr'));
  const text = m.picks.map(p => `${p.round}.${String(p.roundPick).padStart(2, '0')} ${p.name} ${p.pos === 'DST' ? '' : p.pos} ${p.team}`).join('\n');
  const back = D.paste.parse(text, { teams: 10, rounds: 15, isPlayer });
  assert.deepEqual(back.unread, []);
  assert.deepEqual(brief(back).map(x => x.slice(0, 3)), brief(m).map(x => x.slice(0, 3)));
});

/* ------------------------------------------------------ polling, synthetic */
function rig(answers) {
  let t = 0;
  const timers = [];
  const got = [];
  const states = [];
  const p = D.createPoller({ load: async () => { const a = answers.length > 1 ? answers.shift() : answers[0]; if (a instanceof Error) throw a; return a; },
    onMessage: m => got.push(m.picks.length), onState: s => states.push(s),
    now: () => t, setTimer: (f, ms) => { timers.push({ f, ms }); return timers.length; }, clearTimer() {} });
  const settle = () => new Promise(r => setImmediate(r));
  return { p, got, states, timers, start: async () => { p.start(); await settle(); },
    step: async () => { const x = timers.pop(); if (!x) return; timers.length = 0; t += x.ms; x.f(); await settle(); } };
}
const msgOf = (n, status = 'live') => ({ picks: Array.from({ length: n }, (_, i) => ({ pick: i + 1 })), status, format: 'snake', unsupported: [] });
const http = status => Object.assign(new Error(`HTTP ${status}`), { status });

test('polling: only changes are passed on; errors back off, then recover', async () => {
  const r = rig([msgOf(1), msgOf(1), http(500), http(500), http(500), http(500), http(500), msgOf(2)]);
  await r.start();
  for (let i = 0; i < 7; i++) await r.step();
  assert.deepEqual(r.got, [1, 2]);
  assert.deepEqual(r.states.slice(2, 7).map(s => s.retryIn), [10000, 20000, 40000, 60000, 60000]);
  assert.equal(r.states[6].state, 'stale');
  assert.equal(r.states[7].state, 'ok');
  assert.equal(r.states[7].retryIn, 10000);
});

test('polling: 429 waits a minute, 404 stops', async () => {
  const r = rig([http(429), http(404)]);
  await r.start();
  assert.equal(r.states[0].retryIn, 60000);
  await r.step();
  assert.equal(r.states[1].state, 'failed');
  assert.equal(r.timers.length, 0);
});

test('polling: an old cached copy does not remove picks, a real undo does', async () => {
  const old = rig([msgOf(9), msgOf(7), msgOf(9), msgOf(10)]);
  await old.start();
  for (let i = 0; i < 3; i++) await old.step();
  assert.deepEqual(old.got, [9, 10]);
  const undo = rig([msgOf(9), msgOf(8), msgOf(8)]);
  await undo.start();
  for (let i = 0; i < 2; i++) await undo.step();
  assert.deepEqual(undo.got, [9, 8]);
});

test('polling: reads on after "complete" until late picks are in, then stops', async () => {
  const r = rig([msgOf(9), msgOf(9, 'complete'), msgOf(10, 'complete')]);
  await r.start();
  for (let i = 0; i < 9; i++) await r.step();
  assert.deepEqual(r.got, [9, 9, 10]);
  assert.equal(r.states[r.states.length - 1].state, 'done');
  assert.equal(r.timers.length, 0);
});

test('the Sleeper loader asks for what it needs and no more', async () => {
  const raw = load('snake10_ppr');
  raw.draft.league_id = '5';
  const calls = [];
  const body = u => (/picks$/.test(u) && !/traded/.test(u) ? raw.picks : /traded/.test(u) ? raw.traded : /league/.test(u) ? raw.league : raw.draft);
  const loader = D.sleeper.loader('7', async u => { calls.push(u.replace('https://api.sleeper.app/v1', '')); return { ok: true, json: async () => body(u) }; }, { mySlot: () => 2 });
  const m = await loader();
  await loader();
  assert.equal(m.mySlot, 2);
  assert.deepEqual(calls, ['/draft/7', '/draft/7/picks', '/draft/7/traded_picks', '/league/5', '/draft/7', '/draft/7/picks']);
  await assert.rejects(D.sleeper.loader('7', async () => ({ ok: true, json: async () => null }))(), e => e.status === 404);
  await assert.rejects(D.sleeper.loader('7', async () => ({ ok: false, status: 503 }))(), e => e.status === 503);
});

test('review 4: a request that never answers becomes an error, then stale', async () => {
  const hang = () => new Promise(() => {});
  let signal;
  const load1 = D.sleeper.loader('7', (u, o) => { signal = o.signal; return hang(); }, { timeout: 20 });
  await assert.rejects(Promise.race([load1(), new Promise(r => setTimeout(r, 2000, 'no timeout'))]), /did not answer/);
  assert.equal(signal.aborted, true);
  const body = D.sleeper.loader('7', async () => ({ ok: true, json: hang }), { timeout: 20 });
  await assert.rejects(Promise.race([body(), new Promise(r => setTimeout(r, 2000, 'no timeout'))]), /did not answer/);
  const r = rig([msgOf(1), ...Array(4).fill(new Error('Sleeper did not answer in 8 s'))]);
  await r.start();
  for (let i = 0; i < 4; i++) await r.step();
  assert.equal(r.states[r.states.length - 1].state, 'stale');
});

test('review 5: an app error is shown and polling goes on, then delivers again', async () => {
  let t = 0;
  let boom = true;
  const got = [];
  const states = [];
  const timers = [];
  const settle = () => new Promise(r => setImmediate(r));
  const p = D.createPoller({ load: async () => msgOf(3), onMessage: m => { if (boom) throw new Error('bad board'); got.push(m.picks.length); },
    onState: s => { states.push(s); if (states.length === 2) throw new Error('bad label'); },
    now: () => t, setTimer: (f, ms) => { timers.push({ f, ms }); return 1; }, clearTimer() {} });
  const step = async () => { const x = timers.pop(); assert.ok(x, 'rescheduled'); t += x.ms; x.f(); await settle(); };
  const quiet = console.error;
  console.error = () => {};
  try {
    p.start();
    await settle();
    assert.equal(states[0].state, 'error');
    assert.match(states[0].text, /bad board/);
    boom = false;
    await step();
    assert.deepEqual(got, [3], 'the same answer is delivered again');
    await step();
    assert.equal(states[2].state, 'ok', 'a failing status line does not stop it either');
  } finally { console.error = quiet; }
});

/* ------------------------------------------ with the app edits (integration) */
test('integrated: list replaces the log, undo and re-pick between two reads', { skip: INTEGRATED }, () => {
  const raw = load('snake10_ppr');
  const at = n => { const r = clone(raw); r.picks = r.picks.slice(0, n); return r; };
  const core = newCore();
  const a = D.sleeper.parse(at(20), { mySlot: 4 });
  app.feedApply(core, D.toFeed(a, 1), ctxFor(a));
  const swapped = at(20);
  swapped.picks[19] = Object.assign(clone(raw.picks[40]), { pick_no: 20, draft_slot: swapped.picks[19].draft_slot, roster_id: swapped.picks[19].roster_id });
  const b = D.sleeper.parse(swapped, { mySlot: 4 });
  const r = app.feedApply(core, D.toFeed(b, 2), ctxFor(b));
  const d = app.feedDerive(core, ctxFor(b));
  assert.equal(d.entries.length, 20);
  assert.equal(r.removed.length, 1);
  assert.equal(d.countGap, null);
});

test('integrated: the Sleeper tab ahead of the API is not an alert', { skip: INTEGRATED }, () => {
  const raw = load('snake10_ppr');
  const m = D.sleeper.parse(Object.assign({}, raw, { picks: raw.picks.slice(0, 20) }));
  const core = newCore();
  const ctx = ctxFor(m);
  app.feedApply(core, D.toFeed(m, 1), ctx);
  const gone = new Set(raw.picks.slice(0, 22).map(p => app.fuzzyMatchPlayer(`${p.metadata.first_name} ${p.metadata.last_name}`, BOARD)));
  app.feedApply(core, { available_players: { players: BOARD.map(p => p.name).filter(n => !gone.has(n)) } }, ctx);
  const d = app.feedDerive(core, ctx);
  assert.equal(d.entries.length, 22);
  assert.equal(d.countGap, null);
  assert.equal(d.unknownPicks, 0);
});

test('integrated: keepers are off the board without moving the pick count', { skip: INTEGRATED }, () => {
  const raw = load('snake10_ppr');
  raw.picks = raw.picks.filter(p => p.pick_no <= 5 || p.pick_no === 45);
  const keeper = raw.picks[5];
  keeper.is_keeper = true;
  const m = D.sleeper.parse(raw, { mySlot: keeper.draft_slot });
  const core = newCore();
  const ctx = ctxFor(m);
  app.feedApply(core, D.toFeed(m, 1), ctx);
  const d = app.feedDerive(core, ctx);
  assert.equal(d.entries.length, 5);
  assert.equal(d.kept.length, 1);
  assert.ok(app.feedMine(d, BOARD, {}).some(p => p.name === d.kept[0].name));
});

test('integrated: a pick spent on a keeper is not one of your turns, and nobody else picks there', { skip: INTEGRATED }, () => {
  const raw = load('snake10_ppr');
  const seat = raw.picks.find(p => p.pick_no === 45).draft_slot;
  raw.picks = raw.picks.filter(p => p.pick_no <= 24 || p.pick_no === 45);
  raw.picks[24].is_keeper = true;
  const m = D.sleeper.parse(raw, { mySlot: seat });
  const core = newCore();
  const rules = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'data', 'draft_rules.json'), 'utf8'));
  const ctx = Object.assign(ctxFor(m), { cardData: { players: BOARD, gems: {}, format: 'PPR', rankSources: {} },
    cardSettings: { teams: 10, rounds: 15, scoring: 'PPR' }, rules });
  app.feedApply(core, D.toFeed(m, 1), ctx);
  const d = app.feedDerive(core, ctx);
  const c = app.feedCard(core, ctx, d).card;
  assert.ok(c.turn.picks.concat(c.turn.then || []).length >= 2);
  assert.ok(!c.turn.picks.concat(c.turn.then || []).includes(45), app.turnText(c.turn, c.made));
  assert.match(d.pickMath || '', /1 pick spent on keepers/);
  assert.equal(d.kept[0].pick, 45);
});

test('integrated: another draft\'s list never replaces the saved picks without a question', { skip: INTEGRATED }, () => {
  const raw = load('snake10_ppr');
  const parse = (n, draftId) => D.sleeper.parse(Object.assign({}, raw, { draft: Object.assign({}, raw.draft, { draft_id: draftId }), picks: raw.picks.slice(0, n) }));
  const feed = (n, id) => D.toFeed(parse(n, id), 1);
  const ctx = ctxFor(parse(1, 'A'));
  const espn = ['Bijan Robinson', 'Jahmyr Gibbs', 'Christian McCaffrey'];
  const room = { picked_players: { site: 'espn', players: espn }, roster_players: { site: 'espn', players: [] } };
  const core = newCore();
  assert.equal(app.sourceConflict(core, feed(150, 'A'), ctx), null, 'nothing saved, nothing to lose');
  app.feedApply(core, room, ctx);
  const r = app.sourceConflict(core, feed(150, 'A'), ctx);
  assert.equal(r.reason, 'otherSource');
  assert.deepEqual([r.via, r.draftId, r.incoming], ['api', 'A', 150]);
  assert.match(app.guardText(r, { startedAt: null }, 3).title, /The Sleeper draft you follow is not the saved draft/);
  assert.equal(app.sourceConflict(core, room, ctx), null, 'the extension\'s own feed has its own checks');
  // The same draft again: more picks, or a commissioner's undo.
  const same = newCore();
  app.feedApply(same, feed(20, 'A'), ctx);
  assert.equal(app.sourceConflict(same, feed(21, 'A'), ctx), null);
  assert.equal(app.sourceConflict(same, feed(12, 'A'), ctx), null);
  assert.equal(app.sourceConflict(same, feed(5, 'B'), ctx).lost, 15, 'another Sleeper draft with the same opening');
  // A room of another site adding picks ends that draft's claim to the log.
  app.feedApply(same, room, ctx);
  assert.equal(same.extState.draft_info, undefined);
  // Pasting: a longer list and small corrections pass, another draft asks.
  const paste = t => D.toFeed(D.paste.parse(t, { teams: 10, rounds: 15, isPlayer }), 1);
  const p = newCore();
  app.feedApply(p, paste('Bijan Robinson\nJahmyr Gibbs\nPuka Nacua\nJosh Allen'), ctx);
  assert.equal(app.sourceConflict(p, paste('Bijan Robinson\nJahmyr Gibbs\nPuka Nacua\nJosh Allen\nTrey McBride'), ctx), null);
  assert.equal(app.sourceConflict(p, paste('Bijan Robinson\nJahmyr Gibbs\nPuka Nacua\nLamar Jackson'), ctx), null);
  assert.equal(app.sourceConflict(p, paste('Josh Allen\nPuka Nacua\nTrey McBride\nLamar Jackson'), ctx).via, 'paste');
  assert.equal(app.sourceConflict(core, paste('Josh Allen'), ctx).via, 'paste', 'a paste over an ESPN log asks');
});

/* ------------------------------------------------ extension: redacted capture */
const EXT = path.join(__dirname, '..', 'chrome-extension');
function capture() {
  const c = vm.createContext({});
  vm.runInContext(fs.readFileSync(path.join(EXT, 'ffda-capture.js'), 'utf8'), c);
  return c;
}
const txt = v => ({ nodeType: 3, nodeValue: v });
const node = (tagName, attrs, ...childNodes) => ({ nodeType: 1, tagName, childNodes, attributes: Object.entries(attrs).map(([name, value]) => ({ name, value })),
  matches: sel => sel.split(', ').includes(tagName.toLowerCase()) });

test('capture keeps structure and draws a veil over every name and id', () => {
  const c = capture();
  const html = c.ffdaRedactedHtml(node('DIV', { class: 'pick-list team-1234567', style: 'x', onclick: 'steal()' },
    { nodeType: 8, nodeValue: 'comment Smith' },
    node('SCRIPT', {}, txt('var user="Smith"')),
    node('A', { href: 'https://site.example/f1/7654321/smiths-squad?user=Smith', title: 'Smith' }, txt('Bijan Robinson')),
    node('SPAN', { 'data-player-id': '4430807', class: 'pos' }, txt('RB - ATL')),
    node('SPAN', {}, txt('Round 2 Pick 5')),
    node('IMG', { src: 'https://cdn.example/avatars/smith.png', alt: 'José Smith' }),
    node('INPUT', { value: 'Smith', type: 'text' }),
    node('B', {}, txt('Bijan Robinson'))), c.ffdaRedactor());
  assert.doesNotMatch(html, /Smith|smith|Jos|Bijan|Robinson|1234567|7654321|4430807|example|steal|squad/);
  assert.match(html, /RB - ATL/);
  assert.match(html, /Round 2 Pick 5/);
  assert.match(html, /class="pick-list team-9\d{4}"/);
  const names = [...html.matchAll(/>(V\w+ V\w+)</g)].map(m => m[1]);
  assert.equal(names.length, 2);
  assert.equal(names[0], names[1], 'the same player reads the same everywhere');
});

test('every draft room in the manifest can be captured, and NFL.com is gone', () => {
  const man = JSON.parse(fs.readFileSync(path.join(EXT, 'manifest.json'), 'utf8'));
  const rooms = man.content_scripts.filter(s => s.js.some(f => /-draft\.js$/.test(f)));
  assert.deepEqual(rooms.map(s => s.js.find(f => /-draft\.js$/.test(f))), ['espn-draft.js', 'sleeper-draft.js', 'yahoo-draft.js', 'cbs-draft.js']);
  for (const s of rooms) {
    assert.ok(s.js.includes('ffda-capture.js'), s.matches[0]);
    for (const f of s.js) assert.ok(fs.existsSync(path.join(EXT, f)), f);
  }
  assert.doesNotMatch(JSON.stringify(man), /nfl\.com/i);
});

test('the Sleeper tab reports which draft it is', () => {
  const sent = [];
  const c = vm.createContext({ location: { pathname: '/draft/nfl/1234567890123456789' }, console: { log() {} }, setTimeout() {}, clearTimeout() {},
    document: { querySelector: () => null, querySelectorAll: () => [] }, MutationObserver: class { observe() {} }, sendDataToServer: d => sent.push(clone(d)) });
  vm.runInContext(fs.readFileSync(path.join(EXT, 'sleeper-draft.js'), 'utf8'), c);
  assert.deepEqual(sent, [{ site: 'sleeper', type: 'draft_source', draftId: '1234567890123456789' }]);
});

test('the notes shown under a source keep its problems beside the lines it could not read', () => {
  const m = paste('1 Zed Unknown\n2 Jahmyr Gibbs\n999 Trey McBride');
  assert.deepEqual(app.sourceNotes(m), ['Pick 1: "Zed Unknown" is not a player on this board. Kept as written.',
    'Line 3: pick 999 is past the end of a 12-team, 16-round draft (999 Trey McBride)']);
  assert.deepEqual(app.sourceNotes(paste('1 Jahmyr Gibbs')), []);
  assert.deepEqual(app.sourceNotes({ unsupported: ['two flexes'], problems: [] }), ['two flexes'], 'a site has no unread lines');
});
