// ESPN draft-room reading in the extension (v1.6.0): pick numbers, positions,
// player ids and the on-the-clock header.
//
// SYNTHETIC fixtures only. No saved ESPN draft-room markup exists in the repo,
// so these prove the readers' logic (candidate selectors, text patterns, send
// nothing when unread), NOT that ESPN's real room matches the selectors.
// Confirm those in an August mock draft with ffdaSnapshot().
//
// Run: node --test webapp/test_extension_room.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const extension = path.join(__dirname, '../chrome-extension');
const read = file => fs.readFileSync(path.join(extension, file), 'utf8');
const plain = v => JSON.parse(JSON.stringify(v));

// ---- fake DOM -------------------------------------------------------------

// A fake element answers only the selectors it is given (`q`, `qa`), so a
// reader that asks for something else simply gets nothing.
function el(o = {}) {
  const cls = o.cls || '';
  const e = {
    className: cls,
    textContent: o.text === undefined ? '' : o.text,
    parentElement: null,
    classList: { contains: c => cls.split(/\s+/).includes(c) },
    querySelector: sel => (o.q && o.q[sel]) || null,
    querySelectorAll: sel => (o.qa && o.qa[sel]) || [],
    getAttribute: n => (o.attrs && n in o.attrs ? o.attrs[n] : null),
  };
  if (o.innerText !== undefined) e.innerText = o.innerText;
  return e;
}

function fakeDocument({ q = {}, qa = {}, body = {} } = {}) {
  return {
    body,
    querySelector: sel => q[sel] || null,
    querySelectorAll: sel => qa[sel] || [],
  };
}

function loadEspn(document) {
  const sent = [];
  const logs = [];
  const context = vm.createContext({
    document,
    console: { log: m => logs.push(String(m)), warn() {} },
    setTimeout, clearTimeout,
    MutationObserver: class { observe() {} },
    sendDataToServer: data => sent.push(plain(data)),
  });
  vm.runInContext(read('espn-draft.js'), context);
  return { sent, logs, context };
}

// Parsers only: an empty room sends nothing.
const parsers = loadEspn(fakeDocument()).context;
const sentOf = (sent, type) => sent.filter(d => d.type === type);

// One ticker entry: item (pick label + team/pos text) > info > name.
function tickerEntry({ name, itemText, info = {}, item = {} }) {
  const nameEl = el({ cls: 'playerinfo__playername', text: name });
  const infoEl = el({ cls: 'pick__message-information', text: name, ...info });
  const itemEl = el({ cls: 'pick-history-item', ...item,
    innerText: itemText, qa: { '.playerinfo__playername': [nameEl] } });
  nameEl.parentElement = infoEl;
  infoEl.parentElement = itemEl;
  return { nameEl, itemEl };
}

function tickerDocument(entries, { q = {}, body = {} } = {}) {
  const list = el({ cls: 'pick-history', qa: { '.playerinfo__playername': entries.map(e => e.nameEl) } });
  for (const e of entries) e.itemEl.parentElement = list;
  return fakeDocument({ q, body, qa: { '.pick__message-information .playerinfo__playername': entries.map(e => e.nameEl) } });
}

// ---- parsers --------------------------------------------------------------

test('parseEspnPickText reads ESPN-style pick labels', () => {
  const p = (text, teams) => plain(parsers.parseEspnPickText(text, teams));
  const pick = (pick, round, roundPick) => ({ pick, round, roundPick });
  assert.deepEqual(p('R1, P5'), pick(null, 1, 5), 'no league size: no overall');
  assert.deepEqual(p('R1, P5', 12), pick(5, 1, 5));
  assert.deepEqual(p('Round 2 Pick 7', 12), pick(19, 2, 7));
  assert.deepEqual(p('Rd 3 Pk 12', 12), pick(36, 3, 12));
  assert.deepEqual(p('Rnd 4, Pick 1', 10), pick(31, 4, 1));
  assert.deepEqual(p('1.05'), pick(null, 1, 5));
  assert.deepEqual(p('2.05', 10), pick(15, 2, 5));
  assert.deepEqual(p('Pick 17'), pick(17, null, null));
  assert.deepEqual(p('Pick 17', 12), pick(17, 2, 5));
  assert.deepEqual(p('#17 overall'), pick(17, null, null));
  assert.deepEqual(p('#17'), pick(17, null, null));
  assert.deepEqual(p('17th overall', 12), pick(17, 2, 5));
  assert.deepEqual(p('Pick 35 of 192'), pick(35, null, null));
  assert.deepEqual(p('Round 3 · Pick 11', 12), pick(35, 3, 11));
  assert.deepEqual(p('Round 3 · Pick 11'), pick(null, 3, 11));
  assert.deepEqual(p('Round 3, Pick 11 (35th overall)'), pick(35, 3, 11), 'explicit overall wins');
  assert.deepEqual(p('Round 3, Pick 35', 12), pick(35, 3, 11), 'pick above league size is the overall');
  assert.deepEqual(p('R2, P5 Bijan Robinson RB - Atl', 12), pick(17, 2, 5));
});

test('parseEspnPickText returns null rather than guessing', () => {
  for (const text of ['', 'Bijan Robinson RB - Atl', '0:45', 'Round 3 of 16', 'Team Rocket', 'Pick 0', null]) {
    assert.equal(parsers.parseEspnPickText(text, 12), null, String(text));
  }
  assert.equal(parsers.parseEspnPickText('Your pick 1:30'), null, 'a timer is not a pick number');
});

test('parseEspnClockText reads who is on the clock and the pick', () => {
  const c = (text, teams, myTeam) => plain(parsers.parseEspnClockText(text, teams, myTeam));
  assert.deepEqual(c("You're on the clock"),
    { pick: null, round: null, roundPick: null, teams: null, mine: true, team: null });
  assert.equal(c('You’re on the clock!').mine, true, 'curly apostrophe');
  assert.equal(c('It\'s your turn').mine, true);
  assert.equal(c('Your pick').mine, true);
  assert.equal(c('You are on the clock').team, null, '"You" is not a team');
  assert.deepEqual(c('On the Clock: Team Name'),
    { pick: null, round: null, roundPick: null, teams: null, mine: null, team: 'Team Name' });
  assert.equal(c('On the Clock: Team Name', null, 'Team Name').mine, true);
  assert.equal(c('On the Clock: Team Name', null, 'Gridiron Gang').mine, false);
  assert.deepEqual(c('On the Clock\nGridiron Gang\nRound 3 · Pick 11\n0:42', 12),
    { pick: 35, round: 3, roundPick: 11, teams: 12, mine: null, team: 'Gridiron Gang' });
  assert.deepEqual(c('Pick 35 of 192 · Round 3 of 16'),
    { pick: 35, round: 3, roundPick: 11, teams: 12, mine: null, team: null }, 'league size from totals');
  assert.deepEqual(c("It's your turn · R2, P5"),
    { pick: null, round: 2, roundPick: 5, teams: null, mine: true, team: null });
  assert.deepEqual(c('Pick 35 of 192'),
    { pick: 35, round: null, roundPick: null, teams: null, mine: null, team: null });
  assert.equal(c('Your pick 1:30').pick, null, 'timer');
  assert.equal(c('Gridiron Gang is on the clock').team, 'Gridiron Gang');
  assert.equal(parsers.parseEspnClockText('Draft Lobby', 12), null);
  assert.equal(parsers.parseEspnClockText('', 12), null);
});

test('normEspnPos and espnPosFromText normalise positions', () => {
  const n = parsers.normEspnPos;
  assert.equal(n('K'), 'K');
  assert.equal(n(' rb '), 'RB');
  assert.equal(n('D/ST'), 'DST');
  assert.equal(n('DST'), 'DST');
  assert.equal(n('DEF'), 'DST');
  assert.equal(n('Henry'), null);
  assert.equal(n('RB - ATL'), null, 'one token only');
  const t = parsers.espnPosFromText;
  assert.equal(t('RB - ATL'), 'RB');
  assert.equal(t('Atl RB'), 'RB');
  assert.equal(t('Justin Tucker K BAL', ['Justin Tucker']), 'K');
  assert.equal(t('QB WR'), null, 'ambiguous');
  assert.equal(t('Bears D/ST', ['Bears D/ST']), null, 'the name is not its own position');
  assert.equal(t('Travis Kelce', ['Travis', 'Kelce']), null);
  assert.equal(parsers.parseEspnTeamsText('Standard · 12 Teams · Snake'), 12);
  assert.equal(parsers.parseEspnTeamsText('10-team league'), 10);
  assert.equal(parsers.parseEspnTeamsText('10 teams or 12 teams'), null);
});

// ---- ticker ---------------------------------------------------------------

test('ticker entries carry pick numbers, ids, team and position when shown', () => {
  const entries = [
    tickerEntry({ name: 'Bijan Robinson', itemText: 'R1, P1\nBijan Robinson\nRB - Atl\nGridiron Gang',
      item: { q: { 'img[src*="/players/"]': el({ attrs: { src: 'https://a.espncdn.com/i/headshots/nfl/players/full/4430807.png' } }) } } }),
    tickerEntry({ name: 'Bears D/ST', itemText: 'R1, P2\nBears D/ST\nTeam Two',
      info: { attrs: { 'data-player-id': '-16003' } } }),
  ];
  const doc = tickerDocument(entries, { q: { '[class*="league-info" i]': el({ text: 'Standard · 12 Teams · Snake' }) } });
  const { sent, logs } = loadEspn(doc);
  const [picked] = sentOf(sent, 'picked_players');
  assert.deepEqual(picked.players, ['Bijan Robinson', 'Bears D/ST']);
  assert.deepEqual(picked.picks, [
    { name: 'Bijan Robinson', pick: 1, round: 1, roundPick: 1, playerId: '4430807', team: 'ATL', pos: 'RB' },
    { name: 'Bears D/ST', pick: 2, round: 1, roundPick: 2, playerId: null, team: null, pos: 'DST' },
  ], 'a negative id is not a player id; D/ST position from the name');
  assert.ok(logs.some(l => l.startsWith('[ffda:espn] ticker pick number from text')), logs.join('\n'));
  assert.ok(logs.some(l => l.includes('league size 12')));
});

test('ticker selectors variant: position/team elements, dotted pick, link id, no league size', () => {
  const entries = [tickerEntry({ name: 'Justin Tucker', itemText: '2.05 Justin Tucker',
    item: {
      q: {
        '.playerinfo__playerpos': el({ text: 'K' }),
        '.playerinfo__playerteam': el({ text: 'Bal' }),
        'a[href*="playerId="]': el({ attrs: { href: 'https://fantasy.espn.com/football/players/card?playerId=15683' } }),
      },
    } })];
  const { sent } = loadEspn(tickerDocument(entries));
  assert.deepEqual(sentOf(sent, 'picked_players')[0].picks, [
    { name: 'Justin Tucker', pick: null, round: 2, roundPick: 5, playerId: '15683', team: 'BAL', pos: 'K' },
  ], 'round/roundPick without a league size; overall stays null');
});

test('league size learned from the clock turns ticker round/pick into overall picks', () => {
  const entries = [tickerEntry({ name: 'Puka Nacua', itemText: 'R3, P10 Puka Nacua' })];
  const doc = tickerDocument(entries, { q: { '.pick-clock': el({ text: 'Pick 35 of 192 · Round 3 of 16' }) } });
  const { sent } = loadEspn(doc);
  assert.equal(sentOf(sent, 'picked_players')[0].picks[0].pick, 34);
  assert.equal(sentOf(sent, 'draft_clock')[0].teams, 12);
});

test('a ticker with nothing beyond names sends no picks list', () => {
  const entries = [tickerEntry({ name: 'Bijan Robinson', itemText: 'Bijan Robinson' })];
  const { sent } = loadEspn(tickerDocument(entries));
  assert.deepEqual(sentOf(sent, 'picked_players'), [{ site: 'espn', type: 'picked_players', players: ['Bijan Robinson'] }]);
});

// ---- roster cells ---------------------------------------------------------

function cell({ first, last, completed = true, q = {}, text, attrs }) {
  return el({ cls: 'draft-board-grid-pick-cell myTeam' + (completed ? ' completedPick' : ''), text, attrs,
    q: Object.assign({}, first ? { '.playerFirstName': el({ text: first }) } : {},
      last ? { '.playerLastName': el({ text: last }) } : {}, q) });
}

function rosterDocument(cells) {
  return fakeDocument({ qa: { '.draft-board-grid-pick-cell.myTeam': cells } });
}

test('your board cells report positions (K, D/ST, DEF) and ids', () => {
  const { sent, logs } = loadEspn(rosterDocument([
    cell({ first: 'Justin', last: 'Tucker', q: { '.playerPos': el({ text: 'K' }) }, attrs: { 'data-player-id': '15683' } }),
    cell({ first: 'Bears', last: 'D/ST', text: 'Bears D/ST' }),
    cell({ first: 'Steelers', last: 'Defense', q: { '[class*="pos" i]': el({ text: 'DEF' }) } }),
    cell({ first: 'Derrick', last: 'Henry', text: 'DerrickHenryRB BAL' }),
    cell({ first: 'Travis', last: 'Kelce', q: { '.position': el({ text: 'D/ST' }) } }),
    cell({ first: 'Mark', last: 'Andrews' }),
    cell({ completed: false }),
  ]));
  assert.deepEqual(sentOf(sent, 'roster_players'), [{ site: 'espn', type: 'roster_players',
    players: ['Justin Tucker', 'Bears D/ST', 'Steelers Defense', 'Derrick Henry', 'Travis Kelce', 'Mark Andrews'],
    positions: { 'Justin Tucker': 'K', 'Bears D/ST': 'DST', 'Steelers Defense': 'DST',
      'Derrick Henry': 'RB', 'Travis Kelce': 'DST' },
    ids: { 'Justin Tucker': '15683' } }], 'Mark Andrews shows no position, so he gets none');
  assert.ok(logs.some(l => l.startsWith('[ffda:espn] roster positions via')));
});

test('a completed cell still rendering publishes nothing, positions or not', () => {
  const { sent } = loadEspn(rosterDocument([
    cell({ first: 'Justin', last: 'Tucker', q: { '.playerPos': el({ text: 'K' }) } }),
    cell({ q: { '.playerPos': el({ text: 'RB' }) } }),
  ]));
  assert.deepEqual(sentOf(sent, 'roster_players'), []);
});

// ---- draft clock ----------------------------------------------------------

test('the clock is read from each candidate selector variant', () => {
  for (const sel of ['[class*="onTheClock" i]', '.pick-clock', '.draft-status', '.draft-header', '[class*="clock" i]']) {
    const { sent, logs } = loadEspn(fakeDocument({ q: {
      [sel]: el({ innerText: 'On the Clock: Gridiron Gang\nRound 2 · Pick 3\n0:58' }),
    } }));
    assert.deepEqual(sentOf(sent, 'draft_clock'), [{ site: 'espn', type: 'draft_clock', pick: null,
      round: 2, roundPick: 3, teams: null, mine: null, team: 'Gridiron Gang', via: sel }], sel);
    assert.ok(logs.includes(`[ffda:espn] draft clock via "${sel}"`), sel);
  }
});

test('a timer-only clock element falls through to the next candidate', () => {
  const { sent } = loadEspn(fakeDocument({ q: {
    '.pick-clock': el({ text: '0:42' }),
    '.draft-header': el({ text: "You're on the clock · Round 1 · Pick 7 · 12 Teams" }),
  } }));
  assert.deepEqual(sentOf(sent, 'draft_clock'), [{ site: 'espn', type: 'draft_clock', pick: 7,
    round: 1, roundPick: 7, teams: 12, mine: true, team: null, via: '.draft-header' }]);
});

test('no clock element and no clock text sends no clock', () => {
  assert.deepEqual(sentOf(loadEspn(fakeDocument()).sent, 'draft_clock'), []);
  const body = { innerText: 'Draft Lobby\nR1, P5\nBijan Robinson\nRB - Atl' };
  assert.deepEqual(sentOf(loadEspn(fakeDocument({ body })).sent, 'draft_clock'), [],
    'a ticker label in the page is a past pick, not the clock');
  assert.deepEqual(sentOf(loadEspn(fakeDocument({ q: { '.pick-clock': el({ text: "You're on the clock" }) } })).sent,
    'draft_clock'), [], 'mine without a pick number is not sent');
});

test('a clock candidate holding the pick ticker is skipped', () => {
  const header = el({ innerText: 'R1, P5 Bijan Robinson', q: { '.playerinfo__playername, [class*="pick__message" i]': el() } });
  const { sent, logs } = loadEspn(fakeDocument({ q: { '.draft-header': header } }));
  assert.deepEqual(sentOf(sent, 'draft_clock'), []);
  assert.ok(logs.some(l => l.includes('holds the ticker; skipped')));
});

test('mine compares the clock team with your board header team', () => {
  const run = team => sentOf(loadEspn(fakeDocument({ q: {
    '.draft-board-grid-header-cell.myTeam': el({ innerText: 'Gridiron Gang\nAndrew B' }),
    '.pick-clock': el({ text: `On the Clock: ${team} · Round 2 · Pick 3` }),
  } })).sent, 'draft_clock')[0];
  assert.equal(run('Gridiron Gang').mine, true);
  assert.equal(run('Team Two').mine, false);
});

test('body-text clock fallback is narrow', () => {
  const read = body => sentOf(loadEspn(fakeDocument({ body })).sent, 'draft_clock');
  assert.deepEqual(read({ innerText: 'R1, P5\nBijan Robinson\nPick 35 of 192\n0:44' }), [{ site: 'espn',
    type: 'draft_clock', pick: 35, round: null, roundPick: null, teams: null, mine: null, team: null, via: 'text:pick-of' }]);
  assert.equal(read({ innerText: 'R1, P5\nBijan Robinson\nYou\'re on the clock · Round 3, Pick 2' })[0].via,
    'text:on-the-clock-line');
  assert.deepEqual(read({ innerText: 'On the clock: A · R3, P2\nOn the clock: B · R3, P3' }), [], 'two clock lines: unknown');
  assert.deepEqual(read({ textContent: 'R1, P5Bijan RobinsonOn the ClockGridiron Gang'.repeat(10) }), [],
    'glued text with no line breaks is not trusted');
});

test('a lower pick (commissioner undo) still sends a new clock', () => {
  const header = el({ text: 'On the Clock: Team Two · Round 3 · Pick 11 · 12 Teams' });
  const { sent, context } = loadEspn(fakeDocument({ q: { '.pick-clock': header } }));
  header.textContent = 'On the Clock: Team One · Round 3 · Pick 10 · 12 Teams';
  vm.runInContext('runEspnExtractions()', context);
  assert.deepEqual(sentOf(sent, 'draft_clock').map(c => c.pick), [35, 34]);
});

// ---- content.js relay -----------------------------------------------------

function loadContent() {
  const stored = [];
  const posts = [];
  const context = vm.createContext({
    console: { log() {}, warn() {}, error() {} },
    window: { location: { hostname: 'sleeper.com', href: 'https://sleeper.com/draft/nfl/1' } },
    document: {},
    chrome: {
      storage: { local: { set: obj => stored.push(plain(obj)) } },
      runtime: { onMessage: { addListener() {} } },
    },
    fetch: (url, opts) => { posts.push(JSON.parse(opts.body)); return Promise.reject(new Error('offline')); },
    setInterval() {}, Date,
  });
  vm.runInContext(read('content.js'), context);
  return { stored, posts, send: data => context.sendDataToServer(data) };
}

test('content.js stores picks, positions, ids and the clock, comparing whole payloads', () => {
  const { stored, posts, send } = loadContent();
  const picked = { site: 'espn', type: 'picked_players', players: ['A'] };
  send(picked);
  send(plain(picked));
  assert.equal(stored.length, 1, 'an identical payload is skipped');
  send({ ...picked, picks: [{ name: 'A', pick: 1, round: 1, roundPick: 1, playerId: null, team: null, pos: 'RB' }] });
  assert.equal(stored.length, 2, 'same players, new picks: sent');
  const value = stored[1].ffda_picked_players;
  assert.equal(typeof value.updatedAt, 'number');
  assert.equal(value.type, undefined);
  assert.deepEqual(value.picks[0].pos, 'RB');

  send({ site: 'espn', type: 'roster_players', players: ['K1'], positions: { K1: 'K' }, ids: { K1: '9' } });
  assert.deepEqual(stored[2].ffda_roster_players.positions, { K1: 'K' });
  assert.deepEqual(stored[2].ffda_roster_players.ids, { K1: '9' });

  const clock = { site: 'espn', type: 'draft_clock', pick: 35, round: 3, roundPick: 11, teams: 12,
    mine: false, team: 'Team Two', via: '.pick-clock' };
  send(clock);
  const { updatedAt, ...rest } = stored[3].ffda_draft_clock;
  assert.equal(typeof updatedAt, 'number');
  assert.deepEqual(rest, { site: 'espn', pick: 35, round: 3, roundPick: 11, teams: 12,
    mine: false, team: 'Team Two', via: '.pick-clock' });
  send({ ...clock, pick: 34, roundPick: 10 });
  assert.equal(stored[4].ffda_draft_clock.pick, 34, 'undo goes through');
  assert.ok(posts.every(p => p.type !== 'draft_clock'), 'the Go app is not sent a clock it would reject');
  assert.equal(posts.length, 3);
});

// ---- bridge.js ------------------------------------------------------------

test('bridge relays draft_clock in state and clears it with the draft scrape', () => {
  const posted = [];
  const removed = [];
  let onMessage = null;
  const items = { ffda_draft_clock: { site: 'espn', pick: 35 }, ffda_league: { id: 1 } };
  const window = {
    postMessage: msg => posted.push(plain(msg)),
    addEventListener: (type, fn) => { if (type === 'message') onMessage = fn; },
  };
  const context = vm.createContext({
    window, console: { log() {} },
    document: { querySelector: sel => (sel === 'meta[name="ff-draft-assistant"]' ? {} : null) },
    chrome: {
      runtime: { getManifest: () => ({ version: '1.6.0' }), lastError: undefined },
      storage: {
        local: {
          get: (keys, cb) => { assert.ok(keys.includes('ffda_draft_clock')); cb(items); },
          remove: keys => removed.push(...keys),
        },
        onChanged: { addListener() {} },
      },
    },
  });
  vm.runInContext(read('bridge.js'), context);
  const state = posted.find(m => m.type === 'state');
  assert.deepEqual(state.data.draft_clock, { site: 'espn', pick: 35 });
  onMessage({ source: window, data: { source: 'ffda-page', type: 'clear-state' } });
  assert.ok(removed.includes('ffda_draft_clock'));
  assert.ok(!removed.includes('ffda_league'));
});

// ---- Sleeper --------------------------------------------------------------

function loadSleeper(rows) {
  const sent = [];
  const names = rows.map(r => {
    const name = el({ cls: 'name', text: r.name });
    const row = el({ cls: 'player-data', q: r.q || {} });
    name.parentElement = row;
    name.closest = sel => (sel === '.player-data' ? row : null);
    return name;
  });
  const context = vm.createContext({
    document: {
      querySelector: sel => (sel === '.draft-roster2-teams' ? {} : null),
      querySelectorAll: sel => (sel === '.player-data .name' ? names : []),
    },
    console: { log() {} }, setTimeout() {}, clearTimeout() {},
    MutationObserver: class { observe() {} },
    sendDataToServer: data => sent.push(plain(data)),
  });
  vm.runInContext(read('sleeper-draft.js'), context);
  return sent.filter(d => d.type === 'roster_players');
}

test('Sleeper roster adds positions when the panel shows them', () => {
  assert.deepEqual(loadSleeper([
    { name: 'Bijan Robinson', q: { '.position': el({ text: 'RB' }) } },
    { name: 'Bears', q: { '[class*="position" i]': el({ text: 'DEF - CHI' }) } },
    { name: 'Justin Tucker' },
  ]), [{ site: 'sleeper', type: 'roster_players', players: ['Bijan Robinson', 'Bears', 'Justin Tucker'],
    positions: { 'Bijan Robinson': 'RB', Bears: 'DST' } }]);
  assert.deepEqual(loadSleeper([{ name: 'Justin Tucker' }]),
    [{ site: 'sleeper', type: 'roster_players', players: ['Justin Tucker'] }], 'none shown: no positions key');
});

test('extension manifest is version 1.6.0', () => {
  assert.equal(JSON.parse(read('manifest.json')).version, '1.6.0');
});
