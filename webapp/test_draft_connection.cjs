// Synthetic ESPN/extension fixtures; these cannot verify ESPN's current live DOM.
// Run: node --test webapp/test_draft_connection.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const { buildCardPrompt, decisionCard } = require('./app.js');
const extension = path.join(__dirname, '../chrome-extension');

test('draft request carries season, league and evidence limitations', () => {
  // The prompt is built from the card's menu and position table; the card
  // carries the league shape, the prompt the season and the evidence caveats.
  const card = decisionCard({ picks: [], mine: [] }, { format: 'PPR', players: [
    { name: 'A', pos: 'RB', team: 'DET', rank: '1', rankNum: 1, price: 1.5, priceSrc: 'board', espn: '1' },
    { name: 'B', pos: 'WR', team: 'CIN', rank: '2', rankNum: 2, price: 2.5, priceSrc: 'board', espn: '2' }] },
  { teams: 12, rounds: 16, slot: 1, scoring: 'PPR' }, { rules: [] });
  const prompt = buildCardPrompt(card, { season: 2026, custom: 'Be brief', notes: { A: 'notes' } });
  for (const text of ['pick 1 ', '2026 fantasy', 'PPR', '12 teams', 'at #1, then not until #24', 'fitted on one 12-team standard league, not yours', 'notes',
    'not verified facts', 'The user adds: Be brief']) {
    assert.ok(prompt.includes(text), text);
  }
  assert.ok(!prompt.includes('2025 fantasy'));
});

test('ESPN scraper sends picks and only the scoped personal roster', () => {
  const sent = [];
  let personalPanelPresent = true;
  const context = vm.createContext({
    document: {
      body: {},
      querySelectorAll: selector => {
        if (selector === '.draft-board-grid-pick-cell.myTeam') return [];
        assert.equal(selector, '.pick__message-information .playerinfo__playername');
        return [{ textContent: ' Jahmyr Gibbs ' }, { textContent: 'Bijan Robinson'}];
      },
      querySelector: selector => personalPanelPresent && selector === '.draft-columns__col--myteam'
        ? { querySelectorAll: () => [{ title: 'Bijan Robinson' }] } : null,
    },
    console: { log() {}, warn() {} }, setTimeout, clearTimeout,
    MutationObserver: class { observe() {} },
    sendDataToServer: data => sent.push(JSON.parse(JSON.stringify(data))),
  });
  vm.runInContext(fs.readFileSync(path.join(extension, 'espn-draft.js'), 'utf8'), context);
  assert.deepEqual(sent, [
    { site: 'espn', type: 'picked_players', players: ['Jahmyr Gibbs', 'Bijan Robinson'] },
    { site: 'espn', type: 'roster_players', players: ['Bijan Robinson'] },
  ]);
  personalPanelPresent = false;
  sent.length = 0;
  vm.runInContext('extractEspnRosterPlayers()', context);
  assert.equal(sent.length, 0, 'Do not mistake other teams for the personal roster');
});

function runEspnBoard({ cells = [], legacyNames = null } = {}) {
  const sent = [];
  const context = vm.createContext({
    document: {
      body: {},
      querySelectorAll: selector => {
        if (selector === '.draft-board-grid-pick-cell.myTeam') return cells;
        if (selector === '.pick__message-information .playerinfo__playername') return [];
        throw new Error(`Unexpected selector ${selector}`);
      },
      querySelector: selector => {
        // Reproduce the old bug: the broad selector hits a team header first.
        if (selector === '[class*="myTeam"]') return { querySelectorAll: () => [] };
        if (selector === '.draft-columns__col--myteam' && legacyNames) {
          return { querySelectorAll: () => legacyNames.map(title => ({ title })) };
        }
        return null;
      },
    },
    console: { log() {}, warn() {} }, setTimeout, clearTimeout,
    MutationObserver: class { observe() {} },
    sendDataToServer: data => sent.push(JSON.parse(JSON.stringify(data))),
  });
  vm.runInContext(fs.readFileSync(path.join(extension, 'espn-draft.js'), 'utf8'), context);
  return sent;
}

function pickCell(first, last, completed = true) {
  return {
    classList: { contains: cls => completed && cls === 'completedPick' },
    querySelector: selector => {
      const value = selector === '.playerFirstName' ? first : last;
      return value ? { textContent: value } : null;
    },
  };
}

test('current ESPN myTeam pick cells yield the four picks from the reported room', () => {
  const sent = runEspnBoard({ cells: [
    pickCell('Derrick', 'Henry'), pickCell('Saquon', 'Barkley'),
    pickCell('Kyren', 'Williams'), pickCell('Josh', 'Allen'),
    pickCell('', '', false),
  ], legacyNames: ['Some Other Player'] });
  assert.deepEqual(sent, [{ site: 'espn', type: 'roster_players',
    players: ['Derrick Henry', 'Saquon Barkley', 'Kyren Williams', 'Josh Allen'] }]);
});

test('confirmed empty draft board clears the previous roster', () => {
  assert.deepEqual(runEspnBoard({ cells: [pickCell('', '', false)] }),
    [{ site: 'espn', type: 'roster_players', players: [] }]);
});

test('a completed pick still rendering cannot publish a partial roster', () => {
  assert.deepEqual(runEspnBoard({ cells: [pickCell('Josh', 'Allen'), pickCell('', '')] }), []);
});

test('an unscoped team header or selectable roster is not treated as the personal roster', () => {
  assert.deepEqual(runEspnBoard(), []);
});

test('extension manifest connects ESPN and localhost without public hosting', () => {
  const manifest = JSON.parse(fs.readFileSync(path.join(extension, 'manifest.json')));
  const bridge = manifest.content_scripts.find(s => s.js.includes('bridge.js'));
  assert.ok(bridge.matches.includes('http://localhost/*'));
  assert.ok(bridge.matches.includes('http://127.0.0.1/*'));
  assert.ok(bridge.matches.includes('https://fantasy-football-tool.pages.dev/*'));
  assert.ok(manifest.content_scripts.some(s => s.js.includes('espn-draft.js')
    && s.matches.includes('https://fantasy.espn.com/football/draft*')));
});

const app = require('./app.js');

// The parsed Ranking feeds the cross-state carry-forward (advicePrevious /
// adviceAfter, tested in test_decision_card.cjs).
test('the final Ranking list is parsed from an answer', () => {
  const answer = '## Walkthrough\n1. **A** (RB) — Upside play\n2. **B** (WR)\n\n' +
    'Some prose.\n\n## Ranking\n1. **Bijan Robinson** (RB) — Stable, clean workload\n' +
    '2. Puka Nacua (WR) — Balanced\n\n3) `Josh Allen` (QB) — Stable\n';
  assert.deepEqual(app.parseRanking(answer), [
    'Bijan Robinson (RB) — Stable, clean workload', 'Puka Nacua (WR) — Balanced', 'Josh Allen (QB) — Stable']);
  assert.deepEqual(app.parseRanking('no list here'), []);
  assert.deepEqual(app.parseRanking(''), []);
});

test('prompts saved by the old page upgrade to the new defaults; edited ones stay', () => {
  const d = app.DEFAULT_SETTINGS;
  const stale = app.upgradeLegacyPrompts({
    systemPrompt: 'You are a fantasy football expert. Give a summary of who to draft and why.',
    userPrompt: 'my own words',
  }, d);
  assert.equal(stale.systemPrompt, d.systemPrompt);
  assert.equal(stale.userPrompt, 'my own words');
  assert.ok(!d.userPrompt.includes('I NEED THE LIST'), 'the list demand now lives in the fixed contract');
});

test('ESPN room snapshot helper strips scripts and does not run without a window', () => {
  const context = vm.createContext({
    document: { body: {}, querySelectorAll: () => [], querySelector: () => null },
    console: { log() {}, warn() {} }, setTimeout, clearTimeout,
    MutationObserver: class { observe() {} }, sendDataToServer: () => {},
  });
  vm.runInContext(fs.readFileSync(path.join(extension, 'espn-draft.js'), 'utf8'), context);
  assert.equal(typeof context.ffdaSnapshotHtml, 'function');
  assert.equal(context.window, undefined, 'no window in the test context: the console helper is not installed');
  const removed = [];
  const root = { cloneNode: () => ({ outerHTML: '<html><body>room</body></html>',
    querySelectorAll: sel => (assert.match(sel, /script/), [{ remove: () => removed.push(1) }, { remove: () => removed.push(1) }]) }) };
  assert.equal(context.ffdaSnapshotHtml(root), '<!doctype html>\n<html><body>room</body></html>');
  assert.equal(removed.length, 2);
});
