// The "what is left at each position" numbers, the menu that holds still
// through a pair of picks, and the words used for both.
//   fixtures/left_vectors.json      copied from research/draft_scarcity/test_vectors.json
//   fixtures/left_replay_2026.json  copied from research/draft_scarcity/out/replay_2026.json
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const app = require('./app.js');

const json = (...p) => JSON.parse(fs.readFileSync(path.join(__dirname, ...p), 'utf8'));
const V = json('fixtures', 'left_vectors.json');
const WANT = json('fixtures', 'left_replay_2026.json');
const DRAFT = json('fixtures', 'draft_2026_picks.json');
const BOARD = json('fixtures', 'board_2026_std.json');
const RULES = json('..', 'data', 'draft_rules.json');
const S = { teams: 12, rounds: 16, slot: 11, scoring: 'STD' };
const POS = ['QB', 'RB', 'WR', 'TE'];
const near = (a, b, eps, m) => assert.ok(Math.abs(a - b) < eps, `${m}: ${a} vs ${b}`);
const text = html => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
const titles = html => [...html.matchAll(/title="([^"]*)"/g)].map(m => m[1]).join(' ');

function stateAt(N, slot = 11, players = BOARD.players) {
  const picks = DRAFT.picks.filter(p => p.overall < N).map(p => {
    const m = app.fuzzyMatchPlayer(p.player, players);
    const bp = m && players.find(x => x.name === m);
    return { name: m || p.player, pos: bp ? bp.pos : p.pos };
  });
  return { picks, mine: picks.filter((p, i) => app.snakeTeamForPick(i + 1, 12) === slot) };
}
const dataOf = players => ({ players, gems: {}, prevSeason: BOARD.prevSeason, rankSources: BOARD.rankSources, format: 'STD' });
const card = (N, { slot = 11, players = BOARD.players, settings = {} } = {}) =>
  app.decisionCard(stateAt(N, slot, players), dataOf(players), Object.assign({}, S, { slot }, settings), RULES);
const MY_TURNS = WANT.map(w => w.pick);

// likelyLeft is the app's own rule (see `about` in the vectors); all else is the reference's.
test('the vectors from research/draft_scarcity hold', () => {
  for (const h of V.horizons) {
    const g = app.horizons(h.N, h.slot, h.teams, h.rounds);
    assert.deepEqual([g.F, g.kF, g.H, g.kH], h.want, JSON.stringify(h));
  }
  for (const g of V.gone) {
    near(app.pGoneRaw(g.price, g.N, g.end), g.raw, 1e-6, 'raw');
    near(app.pGone(g.pos, g.price, g.N, g.end), g.shown, 1e-6, 'shown');
  }
  for (const c of V.cases) for (const pos of Object.keys(c.by_pos)) {
    const rows = c.by_pos[pos].map(([name, board, room]) => ({ name, board, room }));
    assert.equal(app.likelyLeft(rows, c.N, c.end, pos), c.likely_own[pos]);
    near(rows.reduce((s, r) => s + 1 - app.pGone(pos, r.room, c.N, c.end), 0), c.expected_left[pos], 1e-6, 'left');
  }
});

test('the 16 turns of the 2026 draft match the research replay', () => {
  assert.equal(WANT.length, 16);
  for (const w of WANT) {
    const L = card(w.pick).left;
    assert.equal(L.later, w.H, `pick ${w.pick}`);
    for (const pos of POS) {
      const g = L.positions[pos], m = `pick ${w.pick} ${pos}`;
      assert.equal(g.grade.now, w.grade[pos][0], m);
      assert.equal(g.tier2.now, w.tier2[pos][0], m);
      if (w.H === null) continue;
      near(g.grade.later, w.grade[pos][1], 0.051, m);
      near(g.tier2.later, w.tier2[pos][1], 0.051, m);
      assert.equal(g.best, w[pos].now, m);
      near(g.goneByLater, w[pos].gone_H, 0.0061, m);
    }
    assert.equal(L.positions.RB.lead.now, w.lead[0]);
  }
});

test('"likely still there" names a player who is himself at least even to be there, the first such on your board', () => {
  const room = app.botRankFn('blend', p => p.price);
  let later = 0;
  for (const w of WANT.filter(x => x.H !== null)) {
    const c = card(w.pick);
    const taken = new Set(stateAt(w.pick).picks.map(p => p.name));
    for (const pos of POS) {
      const left = BOARD.players.filter(p => p.pos === pos && !taken.has(p.name) && p.price && !p.priceFallback)
        .sort((a, b) => a.price - b.price || (a.name < b.name ? -1 : 1));
      const chance = p => app.pGone(pos, room(p), w.pick, w.H);
      const named = c.left.positions[pos].likelyLater;
      const m = `pick ${w.pick} ${pos} ${named}`;
      const at = named ? left.findIndex(p => p.name === named) : left.length;
      assert.ok(at >= 0, m);
      if (named) assert.ok(chance(left[at]) <= 0.5, m);
      for (const p of left.slice(0, at)) assert.ok(chance(p) > 0.5, `${m}: ${p.name} is ahead of him and as likely`);
      // The reference's player is never further down the board than ours.
      if (named && w[pos].then !== named) {
        later++;
        assert.ok(left.findIndex(p => p.name === w[pos].then) < at, m);
      }
    }
  }
  assert.equal(later, 25, 'the reference named someone more likely gone than not in 25 of 60 cells');
  const at59 = card(59);
  assert.notEqual(at59.left.positions.RB.likelyLater, 'Tony Pollard');
  assert.match(text(app.renderLeftHtml(at59)), /Likely still there at #83/);
  assert.match(app.buildCardPrompt(at59), /; likely still there at #83: /);
  const empty = card(59);
  empty.left.positions.TE.likelyLater = null;
  assert.match(text(app.renderLeftHtml(empty)), /no one likely/);
  assert.match(app.buildCardPrompt(empty), /likely still there at #83: no one likely/);
});

test('close picks are planned together: slots 1, 6, 11 and 12', () => {
  const at = (N, slot) => { const h = app.horizons(N, slot, 12, 16); const g = app.pickGroup(N, slot, 12, 16); return [h.F, h.H, g.start, g.picks, g.then]; };
  assert.deepEqual(at(24, 1), [25, 48, 24, [24, 25], 48]);
  assert.deepEqual(at(25, 1), [48, 48, 24, [25], 48]);
  assert.deepEqual(at(6, 6), [19, 19, 6, [6], 19]);
  assert.deepEqual(at(19, 6), [30, 30, 19, [19], 30]);
  assert.deepEqual(at(59, 11), [62, 83, 59, [59, 62], 83]);
  assert.deepEqual(at(62, 11), [83, 83, 59, [62], 83]);
  assert.deepEqual(at(12, 12), [13, 36, 12, [12, 13], 36]);
  assert.deepEqual(at(179, 11), [182, 182, 179, [179, 182], null]);
  assert.deepEqual(at(182, 11), [null, null, 179, [182], null]);
  assert.equal(app.turnText({ picks: [59, 62], then: 83 }, 58), 'You pick at #59 and #62, then not until #83.');
  assert.equal(app.turnText({ picks: [59, 62], then: 83 }, 52), 'You pick in 6 picks, at #59 and #62, then not until #83.');
  assert.equal(app.turnText({ picks: [179, 182], then: null }, 178), 'You pick at #179 and #182, your last picks.');
  assert.equal(app.turnText({ picks: [182], then: null }, 181), 'You pick at #182, your last pick.');
  // Back to back: no chance is printed for a pick nobody can make in between.
  const c = card(12, { slot: 12 });
  assert.equal(c.left.next, 13);
  assert.doesNotMatch(text(app.renderCardHtml(c)), /by #13/);
});

test('the menu is 3 RB, 3 WR, 2 QB, 2 TE in board order at every turn, whatever is on the roster', () => {
  for (const N of MY_TURNS) {
    const c = card(N);
    const live = c.menu.filter(r => !r.taken);
    assert.deepEqual(live.map(r => r.pos).join(' '), 'RB RB RB WR WR WR QB QB TE TE', `pick ${N}`);
    const taken = new Set(stateAt(N).picks.map(p => p.name));
    for (const pos of POS) {
      const board = BOARD.players.filter(p => p.pos === pos && !taken.has(p.name))
        .sort((a, b) => (a.price || 250) - (b.price || 250) || (a.name < b.name ? -1 : 1)).map(p => p.name);
      const mine = live.filter(r => r.pos === pos).map(r => r.name);
      assert.deepEqual(mine, board.slice(0, mine.length), `pick ${N} ${pos}`);
    }
    assert.doesNotMatch(app.renderCardHtml(c), /dc-top/, 'no row is marked as the first choice');
  }
});

test('the menu holds still through both picks of a pair and strikes out who went', () => {
  for (const [first, second] of [[35, 38], [59, 62], [83, 86], [107, 110]]) {
    const before = card(first).menu.map(r => r.name);
    for (let N = first + 1; N <= second; N++) {
      const now = card(N).menu;
      const names = now.map(r => r.name);
      assert.deepEqual(names.filter(n => before.includes(n)), before, `pick ${N}: everyone listed at ${first} is still listed, in the same order`);
      for (const r of now) {
        const at = DRAFT.picks.find(p => p.overall < N && (app.fuzzyMatchPlayer(p.player, BOARD.players) || p.player) === r.name);
        assert.deepEqual(r.taken, at ? { pick: at.overall, mine: at.overall === first } : null, `pick ${N} ${r.name}`);
      }
      assert.equal(now.filter(r => !r.taken).length, 10);
    }
  }
});

test('between turns the same view lists players likely to reach your pick', () => {
  const c = card(50);
  assert.equal(c.onClock, false);
  assert.deepEqual([c.left.pick, c.left.next, c.left.later], [50, 59, 59]);
  assert.equal(c.menu.length, 10);
  assert.ok(c.menu.every(r => !r.taken && (r.goneNext === null || r.goneNext <= 0.5)), JSON.stringify(c.menu.map(r => [r.name, r.goneNext])));
  assert.match(text(app.renderCardHtml(c)), /You pick in 9 picks, at #59 and #62, then not until #83\./);
});

test('what is left never changes an order', () => {
  // Same draft, same board, but every chance and count is different because
  // ESPN ranks (the room's half of the price) are reversed.
  const flipped = BOARD.players.map(p => Object.assign({}, p, { espn: p.espn ? 400 - p.espn : p.espn }));
  const rules = JSON.parse(JSON.stringify(RULES));
  for (const N of MY_TURNS) {
    const a = card(N), b = app.decisionCard(stateAt(N), dataOf(flipped), S, rules);
    if (a.left.later !== null) assert.notDeepEqual(a.left, b.left);
    assert.deepEqual(b.rows.map(r => r.name), a.rows.map(r => r.name), `pick ${N}: rows`);
    assert.equal(b.top, a.top);
    assert.deepEqual(b.menu.map(r => r.name), a.menu.map(r => r.name), `pick ${N}: menu`);
  }
});

test('a player who is out is listed after those who can play, flagged with the status and its date, and not counted', () => {
  const players = BOARD.players.map(p => (p.name === 'Josh Jacobs'
    ? Object.assign({}, p, { injury: { status: 'on the commissioner\'s exempt list', src: 'news report', asof: '2026-09-01' } }) : p));
  const plain = card(59), c = card(59, { players });
  const names = c.menu.map(r => r.name);
  const backs = c.menu.filter(r => r.pos === 'RB').map(r => r.name);
  assert.equal(backs[backs.length - 1], 'Josh Jacobs', 'last in his block, though he is first on the board');
  const rest = ns => ns.filter(n => n !== 'Josh Jacobs');
  assert.deepEqual(rest(names).filter(n => plain.menu.some(r => r.name === n)), rest(plain.menu.map(r => r.name)), 'board order holds among the others');
  assert.equal(c.menu.filter(r => r.pos === 'RB' && !r.injury).length, 3, 'he does not use up a place: three backs who can play are still listed');
  assert.equal(names.length, plain.menu.length + 1);
  const row = c.menu.find(r => r.name === 'Josh Jacobs');
  assert.equal(row.injury.asof, '2026-09-01');
  const html = app.renderCardHtml(c);
  assert.match(text(html), /Out: Jacobs , on the commissioner&#39;s exempt list, Sep 1/);
  assert.equal(plain.left.positions.RB.best, 'Josh Jacobs');
  assert.equal(c.left.positions.RB.best, 'Jaylen Warren', 'next up is the next one who can play');
  assert.deepEqual(c.left.positions.RB.notCounted, ['Josh Jacobs']);
  assert.match(titles(app.renderLeftHtml(c)), /Not counted: Josh Jacobs, out\./);
  assert.doesNotMatch(text(app.renderLeftHtml(c)), /Jacobs/);
  assert.match(app.buildCardPrompt(c), /not counted, out: Josh Jacobs/);
  // Exactly the counts of a board without him: the pure functions only see a shorter list.
  const without = card(59, { players: BOARD.players.filter(p => p.name !== 'Josh Jacobs') }).left;
  for (const pos of POS) without.positions[pos].notCounted = c.left.positions[pos].notCounted;
  assert.deepEqual(c.left, without);
  const jacobs = html.slice(html.indexOf('data-name="Josh Jacobs"'));
  assert.doesNotMatch(jacobs.slice(0, jacobs.indexOf('</tr>')), />(stable|upside)<|dc-fact|dc-brief|dc-unchecked/, 'no role label and no second line on a player who is out');
  assert.match(app.buildCardPrompt(c), /Josh Jacobs \(RB, GB\): .*OUT: on the commissioner's exempt list \(news report, 2026-09-01\)/);
});

test('players who are out share one line per position, each name a button', () => {
  const outs = { 'Josh Jacobs': 'on the commissioner\'s exempt list', 'Jaylen Warren': 'on injured reserve' };
  const players = BOARD.players.map(p => (outs[p.name] ? Object.assign({}, p, { injury: { status: outs[p.name], src: 'club report', asof: '2026-09-01' } }) : p));
  const c = card(59, { players });
  const html = app.renderMenuHtml(c, { selected: 'Jaylen Warren' });
  const rows = html.split('<tr').filter(r => r.includes('Out:'));
  assert.equal(rows.length, 1, 'one line, not one row each');
  assert.match(text(rows[0]), /Out: Jacobs , Warren/);
  assert.match(rows[0], /<button type="button" class="dc-outname" data-name="Josh Jacobs" title="Josh Jacobs: [^"]*exempt list[^"]*2026-09-01/);
  assert.match(rows[0], /class="dc-outname dc-sel" data-name="Jaylen Warren"/);
  assert.equal(html.split('<tr data-name').length - 1, 10, 'and ten rows for those who can play');
});

test('"status not checked" is on the menu for everyone nobody checked, and one line says so without briefs', () => {
  const c = card(59);
  const [a, b] = c.menu.map(r => r.name);
  const briefs = { [a]: { facts: [], missing: [] }, [b]: { facts: [], missing: ['status'] } };
  const html = app.renderMenuHtml(c, { briefs });
  const rowOf = n => { const s = html.slice(html.indexOf(`data-name="${n}"`)); return text(s.slice(0, s.indexOf('</tr>'))); };
  assert.doesNotMatch(rowOf(a), /status not checked/);
  for (const r of c.menu.filter(x => x.name !== a)) assert.match(rowOf(r.name), /status not checked/, r.name);
  const bare = text(app.renderMenuHtml(c, {}));
  assert.equal(bare.match(/status not checked/gi).length, 1);
  assert.match(bare, /Injury status not checked for anyone/);
});

test('the wording: no banned words, and nothing that sounds like an instruction', () => {
  const banned = /\b(must|need|needs|scarce|scarcity|urgent|run on|value|buy|fade|last chance|wait|waiting|safe to wait|recommend\w*)\b/i;
  for (let N = 1; N <= 182; N++) {
    const html = app.renderCardHtml(card(N));
    const all = `${text(html)} ${titles(html)}`;
    assert.doesNotMatch(all, banned, `pick ${N}: ${(all.match(banned) || [])[0]}`);
    assert.doesNotMatch(all, /NaN|undefined|null|Infinity/, `pick ${N}`);
  }
});

test('counts: the next tier when the top one is empty, and plain words when nobody is left', () => {
  const f = (grade, tier2, lead = null, notCounted = []) => ({ gradeSize: 30, tier2Size: 54, grade, tier2, lead, notCounted });
  const c = (now, later) => ({ now, later });
  const said = (...a) => app.tierLeft(...a).map(t => `${t.label}: ${t.count}`);
  assert.deepEqual(said('RB', f(c(4, 1.2), c(9, 8), c(7, 4.1)), 83), ['top 30: 4 → about 1', 'lead backs: 7 → about 4']);
  const second = app.tierLeft('RB', f(c(0, 0), c(20, 15.2), c(1, 0.2)), 107);
  assert.deepEqual(second.map(t => t.label), ['top 30', '31-54', 'lead backs']);
  assert.match(second[1].title, /^20 of the 31-54 backs by ADP are left\. About 25% of them are expected to be gone by #107/);
  assert.deepEqual(said('RB', f(c(0, 0), c(0, 0)), 107), ['top 30: none left']);
  assert.deepEqual(said('TE', f(c(3, null), c(2, null)), null), ['top 30: 3'], 'after your last pick there is no later number');
  assert.deepEqual([0.001, 0.12, 0.52, 0.94, 0.999].map(app.pctText), ['5% or less', 'about 10%', 'about 50%', '95% or more', '95% or more']);
});

test('each line of the last cell is shaded by its own share, which its tooltip and numbers also give', () => {
  // The next tier barely thins while the last lead back goes: two shades, not one.
  const c = (now, later) => ({ now, later });
  const lines = app.tierLeft('RB', { gradeSize: 30, tier2Size: 54, grade: c(0, 0), tier2: c(20, 15), lead: c(1, 0.2) }, 107);
  assert.deepEqual(lines.map(t => t.share.toFixed(2)), ['1.00', '0.25', '0.80']);
  const none = c(0, 0);
  const gone = app.renderLeftHtml(Object.assign({}, card(59), { left: Object.assign({}, card(59).left, { positions: Object.assign({}, card(59).left.positions, { TE: Object.assign({}, card(59).left.positions.TE, { grade: none, tier2: none }) }) }) }));
  assert.match(gone, /--share:1\.00"[^>]*>top \d+: none left/, 'none left is all of it gone: the darkest shade');
  for (const N of MY_TURNS) {
    const card_ = card(N);
    if (card_.left.later === null) continue;
    const html = app.renderLeftHtml(card_);
    for (const pos of POS) {
      for (const t of app.tierLeft(pos, card_.left.positions[pos], card_.left.later)) {
        const style = t.share > 0 ? ` style="--share:${t.share.toFixed(2)}"` : '';
        assert.ok(html.includes(`<div${style} title="${app.escapeHtml ? app.escapeHtml(t.title) : t.title}">${t.label}: ${t.count}</div>`), `pick ${N} ${pos} ${t.label}`);
        if (t.share) assert.match(t.title, /expected to be gone by #\d+; the darker the line, the larger that share|^None .* All of them have gone, the darkest shade/);
      }
    }
  }
});

test('other leagues go through the same inputs and say where the chances were fitted', () => {
  const ten = card(41, { slot: 1, settings: { teams: 10 } });
  assert.deepEqual(POS.map(p => ten.left.positions[p].gradeSize), [10, 25, 25, 10]);
  const twoTe = card(41, { slot: 7, settings: { starters: { QB: 1, RB: 2, WR: 2, TE: 2, K: 1, DST: 1 } } });
  assert.equal(twoTe.left.positions.TE.gradeSize, 24);
  assert.match(titles(app.renderCardHtml(ten)), /fitted on one 12-team standard league, not yours/);
  assert.doesNotMatch(titles(app.renderCardHtml(card(59))), /not yours/);
  assert.match(app.renderCardHtml(card(59), { unsupported: 'OP' }), /leave out OP, which this tool does not support/);
});

test('briefs: a dated line on the menu, the facts in the player tab, and nothing at all without them', () => {
  const c = card(59);
  const hash = app.cardHash(c);
  const name = c.menu.find(r => r.pos === 'RB' && r.name !== 'Josh Jacobs').name;
  const briefs = { [name]: { line: 'x', out: false, question: 'Who takes the carries that left?', cmp: {}, missing: [], facts: [
    { k: 'role', t: '2025: 58% of carries.', src: 'nflverse', date: '2026-01' },
    { k: 'report', t: 'Named the starter.', src: 'team site', date: '2026-08-30', url: 'https://example.com/a' }] } };
  const html = app.renderCardHtml(c, { briefs });
  assert.match(html, /Aug 30: Named the starter\./);
  assert.equal(app.cardHash(c), hash, 'brief wording is not part of the card');
  assert.match(app.buildCardPrompt(c, { briefs }), /Named the starter\. \[team site, 2026-08-30\]/);
  const chk = app.prePickCheck(stateAt(59), dataOf(BOARD.players), S, RULES, name);
  const pane = app.renderCheckHtml(chk, { brief: briefs[name], context: ['Same offence as your X (WR)'] });
  assert.match(pane, /Named the starter\..*team site, 2026-08-30.*href="https:\/\/example\.com\/a"/s);
  assert.doesNotMatch(pane, /pc-why/, 'an older brief has no paragraph');
  assert.match(app.renderCheckHtml(chk, { brief: { ...briefs[name], why: 'RB1 <now>.' } }), /What is known<\/h4><p class="pc-why">RB1 &lt;now&gt;\.<\/p><ul>/);
  // Availability comes first, whatever its date; a club page nobody could read is said, not left blank.
  const hurt = { ...briefs[name], facts: [...briefs[name].facts, { k: 'status', t: 'Limited in practice.', src: 'club report', date: '2026-08-01' }] };
  assert.match(app.renderCardHtml(c, { briefs: { [name]: hurt } }), /dc-brief[^>]*>Aug 1: Limited in practice\./);
  // A "changed" fact carries its source's date, which is not the day it happened.
  const moved = { facts: [{ k: 'changed', t: 'Al Bee left for PIT.', src: 'depth chart', date: '2026-09-05' }] };
  const row = app.renderCardHtml(c, { briefs: { [name]: moved } });
  assert.match(row, /title="Al Bee left for PIT\. \(depth chart, 2026-09-05\)">Al Bee left for PIT\.</);
  assert.equal(app.statusUnchecked(undefined, { missing: ['gem', 'status'] }), true);
  assert.equal(app.statusUnchecked(undefined, null), true);
  assert.equal(app.statusUnchecked(undefined, { missing: ['report'] }), false);
  assert.equal(app.statusUnchecked({ status: 'on injured reserve' }, null), false);
  assert.match(app.renderCheckHtml(chk, { unchecked: true }), /Injury status not checked\./);
  assert.match(app.buildCardPrompt(c, { briefs: { [name]: { ...briefs[name], missing: ['status'] } } }), /injury status not checked/);
  // With no pick to check (no slot set, or the draft is over) what is known still shows.
  const alone = app.renderCheckHtml(null, { brief: briefs[name] });
  assert.match(alone, /What is known.*Named the starter\./s);
  assert.doesNotMatch(alone, /At pick/);
  assert.equal(app.renderCheckHtml(null, {}), '');
  for (const b of [undefined, null, {}]) {
    assert.doesNotMatch(app.renderCardHtml(c, { briefs: b }), /dc-brief|undefined|null/);
    assert.doesNotMatch(app.renderCheckHtml(chk, {}), /What is known|undefined|null/);
  }
});
