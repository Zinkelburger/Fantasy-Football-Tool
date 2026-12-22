const { test, before, after, beforeEach, afterEach } = require('node:test');
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { chromium } = require('playwright');
const fs = require('node:fs');

let browser, server, context, page, errors;
const base = process.env.E2E_BASE_URL || 'http://127.0.0.1:8087';
before(async () => {
  if (!process.env.E2E_BASE_URL) {
    server = spawn('python3', ['-m', 'http.server', '8087', '--bind', '127.0.0.1', '--directory', 'public'], { stdio: 'ignore' });
    for (let i = 0; i < 50; i++) {
      try { if ((await fetch(base)).ok) break; } catch {}
      await new Promise(r => setTimeout(r, 100));
    }
  }
  browser = await chromium.launch({
    executablePath: process.env.CHROME_PATH || (!process.env.CI && fs.existsSync('/usr/bin/google-chrome') ? '/usr/bin/google-chrome' : undefined),
  });
});
after(async () => { await browser?.close(); server?.kill(); });
beforeEach(async () => {
  context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  page = await context.newPage();
  page.setDefaultTimeout(5000);
  errors = [];
  page.on('pageerror', e => errors.push(e.message));
  // Static hosting deliberately has no Claude bridge. Keep tests deterministic.
  await page.route('**/api/claude/status', r => r.fulfill({ status: 404, body: '{}' }));
  // Tests run on a bundle from another season or a past draft date: the
  // blocking screen is acknowledged up front (its own test removes this).
  if (!skipBlockAck) await page.addInitScript(k => { if (!localStorage.getItem('ffda.blockAck')) localStorage.setItem('ffda.blockAck', JSON.stringify(k)); }, blockAckKey());
});
let skipBlockAck = false;
function blockAckKey() {
  const t = fs.readFileSync('public/webapp/data/players-data.js', 'utf8');
  const data = JSON.parse(t.slice(t.indexOf('window.FF_DATA = ') + 17, t.lastIndexOf(';')));
  const app = require('../webapp/app.js');
  const problems = app.blockingProblems({ season: data.season || (data.rankSources || {}).season, league: data.league || null, now: Date.now() });
  return `${(data.build && data.build.contentHash) || ''}|${problems.map(p => p.id).join(',')}`;
}
async function fresh() {
  await context.close();
  context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  page = await context.newPage();
  page.setDefaultTimeout(5000);
  page.on('pageerror', e => errors.push(e.message));
  await page.route('**/api/claude/status', r => r.fulfill({ status: 404, body: '{}' }));
}
afterEach(async () => { await context.close(); assert.deepEqual(errors, [], 'Uncaught browser errors'); });

async function draft(settings = {}) {
  await page.addInitScript(s => {
    if (!localStorage.getItem('ffda.settings')) localStorage.setItem('ffda.settings', JSON.stringify({ useClaudeCode: false, ...s }));
  }, settings);
  await page.goto(`${base}/webapp/`);
  // Attached, not visible: a phone opens on your options, not the board.
  await page.locator('#player-tbody tr[data-name]').first().waitFor({ state: 'attached' });
}
// Search is debounced (120ms) in the app; wait past it before reading rows.
async function search(name) { await page.locator('#search-box').fill(name); await page.waitForTimeout(200); }
async function settings(tab) {
  await page.locator('#btn-settings').click();
  await page.locator(`#settings-tabs [data-stab="${tab}"]`).click();
}
async function bridge(data) {
  await page.evaluate(data => window.postMessage({ source: 'ffda-ext', type: 'state', data }, '*'), data);
  await page.waitForFunction(() => document.querySelector('#ext-status').textContent.includes('connected'));
}
async function stored(key) { return page.evaluate(k => JSON.parse(localStorage.getItem('ffda.' + k)), key); }
async function pickCount(n) { await page.waitForFunction(n => document.querySelector('#player-count').textContent === String(n), n); }
async function setScoring(format) {
  await settings('draft');
  await page.locator('#set-scoring').selectOption(format);
  if (await page.locator('#btn-save-settings').isEnabled()) await page.locator('#btn-save-settings').click();
  else await page.locator('[data-close="settings-dialog"]').click();
}

test('all public views, research article and embedded draft load', async () => {
  const failures = [];
  page.on('response', r => { if (r.status() >= 400 && !r.url().includes('/api/claude/')) failures.push(r.url()); });
  for (const view of ['home', 'plan', 'weekly', 'board', 'blog', 'live']) {
    await page.goto(`${base}/#/${view}`);
    await page.locator(`#view-${view}`).waitFor();
    await page.waitForFunction(id => document.getElementById(id).innerText.trim().length > 30, `view-${view}`);
    assert.equal(await page.locator(`#view-${view} > .load-error`).count(), 0);
  }
  // The models page is gone; an old link to it lands on the findings list.
  await page.goto(`${base}/#/models`);
  await page.locator('#blog-list a.post-row').first().waitFor();
  assert.equal(await page.locator('#section-tabs a.active').getAttribute('data-sect'), 'blog');
  await page.goto(`${base}/#/blog`);
  await page.locator('#view-blog a[href^="#/blog/"]').first().click();
  await page.locator('#post-body p').first().waitFor();
  await page.goto(`${base}/#/draft`);
  await page.frameLocator('#draft-frame').locator('#player-tbody tr[data-name]').first().waitFor();
  assert.deepEqual(failures, []);
});

test('weekly opportunity table renders and toggles', async () => {
  await page.goto(`${base}/#/weekly`);
  await page.locator('#weekly-tabs button[data-tab="skill"]').click();
  await page.locator('#skill-table tbody tr').first().waitFor();
  const rb = await page.locator('#skill-table tbody tr').count();
  assert.ok(rb > 10, `expected RB rows, got ${rb}`);
  await page.locator('#skill-pos button[data-pos="TE"]').click();
  await page.waitForFunction(() => document.querySelector('#skill-table tbody tr td:nth-child(2)').innerText.length > 0);
  const firstName = await page.locator('#skill-table tbody tr td:nth-child(2)').first().innerText();
  await page.locator('#skill-fmt button[data-fmt="ppr"]').click();
  assert.equal(await page.locator('#skill-fmt button.active').getAttribute('data-fmt'), 'ppr');
  await page.reload();
  await page.locator('#weekly-tabs button[data-tab="skill"]').click();
  assert.equal(await page.locator('#skill-pos button.active').getAttribute('data-pos'), 'TE');
  assert.ok(firstName.length > 3);
});

test('search, position filters, scoring and notes work', async () => {
  await draft();
  for (const scoring of ['STD', '0.5PPR', 'PPR']) {
    await setScoring(scoring);
    assert.ok(await page.locator('#player-tbody tr[data-name]').count() > 250);
    await search('Josh Allen');
    assert.equal(await page.locator('#player-tbody tr[data-name]').count(), 1);
    await page.locator('#player-tbody tr[data-name]').click();
    // The 2026 prose notes are retired: only notes you write show.
    assert.match(await page.locator('#note-body').innerText(), /No note for this player yet/);
    assert.doesNotMatch(await page.locator('#note-body').innerText(), /Draft take|Buy|Fade/);
    await search('');
  }
  await page.locator('#pos-filters button', { hasText: /^TE$/ }).click();
  assert.ok(await page.locator('#player-tbody tr[data-name]').count() > 20);
  await search('no-such-player');
  assert.equal(await page.locator('#player-tbody tr[data-name]').count(), 0);
  assert.match(await page.locator('#player-tbody').innerText(), /No player matches "no-such-player" in TE/);
  await page.reload();
  assert.equal((await stored('settings')).scoringFormat, 'PPR');
});

test('manual picks, roster, ratings and note edits survive reload and reset', async () => {
  await draft({ manualMode: true });
  await search('Josh Allen');
  await page.locator('#player-tbody tr[data-name]').click();
  await page.locator('#btn-edit-note').click();
  await page.locator('#note-textarea').fill('My draft-day note: **target Allen**.');
  await page.locator('#btn-save-note').click();
  await page.locator('.act-mark').click();
  await page.locator('#rating-menu [data-v="love"]').click();
  await page.locator('.act-team').click();
  await pickCount(1);
  assert.match(await page.locator('#team-list').innerText(), /Josh Allen/);
  await page.reload();
  await pickCount(1);
  assert.equal((await stored('toDraft'))['Josh Allen'], 'love');
  page.once('dialog', d => d.accept());
  await page.locator('#btn-reset-top').click();
  await pickCount(0);
  assert.doesNotMatch(await page.locator('#team-list').innerText(), /Josh Allen/);
  await search('Josh Allen');
  await page.locator('#player-tbody tr[data-name]').click();
  assert.match(await page.locator('#note-body').innerText(), /target Allen/);
  assert.deepEqual(await stored('toDraft'), {});
});

test('ESPN ticker accumulates picks, keeps only personal roster, and honors undo', async () => {
  await draft({ manualMode: true, draftSlot: 4 });
  await bridge({ picked_players: { site: 'espn', players: ['Jahmyr Gibbs', 'Bijan Robinson'] }, roster_players: { site: 'espn', players: ['Bijan Robinson'] } });
  await pickCount(2);
  await bridge({ picked_players: { site: 'espn', players: ['Ja\'Marr Chase'] } });
  await pickCount(3);
  assert.match(await page.locator('#team-list').innerText(), /Bijan Robinson/);
  assert.doesNotMatch(await page.locator('#team-list').innerText(), /Gibbs|Chase/);
  await page.locator('#show-picked').check();
  await search('Jahmyr Gibbs');
  await page.locator('.act-pick').click();
  await pickCount(2);
  // Un-picking a feed pick (a bad match) puts the board player back but
  // keeps the room's pick in the log: still three picks made.
  assert.match(await page.locator('#pick-counter').innerText(), /Pick 4\b/);
  await bridge({ picked_players: { site: 'espn', players: ['Jahmyr Gibbs'] } });
  await pickCount(2);
  await page.reload();
  await pickCount(2);
});

test('draft prediction follows real picks and clears on reset', async () => {
  await draft({ manualMode: true, draftSlot: 4 });
  await page.locator('#tab-strip .tab', { hasText: 'Draft Board' }).click();
  await page.locator('#btn-predict').click();
  assert.match(await page.locator('#board-outlook').innerText(), /simulated up to your pick 4/);
  const sims = () => page.locator('#board-grid .bd-cell.pred').evaluateAll(c => c.map(x => x.title));
  assert.equal((await sims()).length, 3);
  await bridge({ picked_players: { site: 'espn', players: ['Jahmyr Gibbs', 'Bijan Robinson', 'Jonathan Taylor'] } });
  await pickCount(3);
  assert.deepEqual(await sims(), [], 'on the clock there is nothing left to simulate');
  const midDraft = await page.evaluate(() => window.FF_DATA.formats.STD.slice(0, 60).map(p => p.name));
  await bridge({ picked_players: { site: 'espn', players: midDraft } });
  await pickCount(60);
  assert.ok((await sims()).length > 0, 'the simulation follows the draft to the next turn');
  await bridge({ roster_players: { site: 'espn', players: ['Jahmyr Gibbs', 'Bijan Robinson', 'Jonathan Taylor', 'Derrick Henry', 'Saquon Barkley'] } });
  await page.waitForFunction(() => /Saquon Barkley/.test(document.querySelector('#team-list').innerText));
  await pickCount(60);
  page.once('dialog', d => d.accept());
  await page.locator('#btn-reset-top').click();
  assert.equal(await page.locator('#btn-clear-predict').isVisible(), false);
});

test('rank import changes only selected scoring format and can revert', async () => {
  await draft();
  await settings('data');
  await page.locator('#file-rankings').setInputFiles({ name: 'ranks.csv', mimeType: 'text/csv', buffer: Buffer.from('Rank,Player\n1,Josh Allen\n2,Bijan Robinson\n') });
  await page.waitForFunction(() => document.querySelector('#status-bar').textContent.includes('Imported'));
  await page.locator('[data-close="settings-dialog"]').click();
  assert.equal(await page.locator('#player-tbody tr[data-name]').first().getAttribute('data-name'), 'Josh Allen');
  await setScoring('PPR');
  assert.notEqual(await page.locator('#player-tbody tr[data-name]').first().getAttribute('data-name'), 'Josh Allen');
  await setScoring('STD');
  await settings('data');
  page.once('dialog', d => d.accept());
  await page.locator('#btn-revert-rankings').click();
  assert.deepEqual(await stored('rankOverrides'), {});
});

test('backup round trip includes extension draft and replaces old cached picks without exporting API key', async () => {
  await draft({ manualMode: true, apiKey: 'test-secret-not-a-real-key' });
  await bridge({ picked_players: { site: 'espn', players: ['Josh Allen', 'Bijan Robinson'] }, roster_players: { site: 'espn', players: ['Josh Allen'] } });
  await pickCount(2);
  await settings('data');
  const downloadPromise = page.waitForEvent('download');
  await page.locator('#btn-export-backup').click();
  const backup = JSON.parse(fs.readFileSync(await (await downloadPromise).path(), 'utf8'));
  assert.equal(backup.settings.apiKey, '');
  await bridge({ picked_players: { site: 'espn', players: ['Jahmyr Gibbs'] } });
  await pickCount(3);
  page.once('dialog', d => d.accept());
  await page.locator('#file-backup').setInputFiles({ name: 'backup.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(backup)) });
  await pickCount(2);
  assert.match(await page.locator('#team-list').innerText(), /Josh Allen/);
  assert.equal((await stored('settings')).apiKey, 'test-secret-not-a-real-key');
  await page.reload();
  await pickCount(2);
});

test('invalid backup is rejected before modifying existing draft', async () => {
  await draft({ manualMode: true });
  await bridge({ picked_players: { site: 'espn', players: ['Josh Allen'] } });
  await pickCount(1);
  await settings('data');
  const dialogs = [];
  page.on('dialog', async d => { dialogs.push(d.type()); await d.accept(); });
  await page.locator('#file-backup').setInputFiles({ name: 'broken.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify({ app: 'ff-draft-tool', manualPicked: 123, noteOverrides: { joshallen: 42 } })) });
  await page.waitForFunction(() => document.querySelector('#status-bar').textContent.includes('backup') || document.querySelector('#settings-dialog').open);
  await page.waitForTimeout(100);
  assert.deepEqual(dialogs, ['alert']);
  await pickCount(1);
});

test('Claude advice renders streamed output and sends current draft context', async () => {
  await page.route('**/api/claude/status', r => r.fulfill({ json: { service: 'ffda-claude', ready: true, token: 'fixture' } }));
  let request;
  await page.route('**/api/claude/chat', r => {
    request = r.request().postDataJSON();
    return r.fulfill({ contentType: 'application/x-ndjson', body: '{"text":"## Recommendation\\n"}\n{"text":"Draft the best available RB."}\n{"done":true}\n' });
  });
  await draft({ useClaudeCode: true, scoringFormat: 'PPR', draftSlot: 4 });
  await bridge({ picked_players: { site: 'espn', players: ['Josh Allen', 'Jahmyr Gibbs'] }, roster_players: { site: 'espn', players: ['Josh Allen', 'Jahmyr Gibbs'] } });
  await pickCount(2);
  // Your running back's direct backup sits beside him in your lineup, with
  // his board rank while he can still be had.
  const teamText = await page.locator('#team-list').innerText();
  // The checked-in rankings change independently of roster/backup behavior.
  // A listed backup can correctly be unranked in the selected scoring format.
  assert.match(teamText, /QB\s+Josh Allen/);
  assert.match(teamText, /RB\s+Jahmyr Gibbs\s+\d+\s+Pacheco (?:#\d+|unranked)/);
  assert.equal(await page.locator('#team-list .lu-left').count(), 1);
  // ...and the Backups chip brings him up on the board, wherever he sits.
  await page.locator('#pos-filters button', { hasText: 'Backups' }).click();
  assert.deepEqual(await page.locator('#player-tbody tr[data-name]').evaluateAll(rows => rows.map(r => r.dataset.name)), ['Isiah Pacheco']);
  await page.locator('#pos-filters button', { hasText: 'All' }).click();
  await page.locator('#btn-ask').click();
  await page.waitForFunction(() => document.querySelector('#ai-status').textContent.startsWith('Answered by'));
  assert.match(await page.locator('#ai-output').innerText(), /Draft the best available RB/);
  // The prompt is the menu and the position table, the model is told to stay
  // on its players, and the answer is stamped.
  const prompt = request.messages[1].content;
  assert.match(prompt, /PPR/);
  assert.match(prompt, /Josh Allen/, 'roster as context');
  const cardNames = await page.locator('#decision-card .dc-table tr[data-name]').evaluateAll(rows => rows.map(r => r.dataset.name));
  assert.ok(cardNames.length >= 10);
  for (const n of cardNames) assert.ok(prompt.includes(n), `card player ${n} in the prompt`);
  for (const text of ['MENU (pick 4)', 'Never name, suggest or rank any player who is not on the menu',
    'WHAT IS LEFT AT EACH POSITION', 'heading "Ranking"', 'Upside play']) {
    assert.ok(prompt.includes(text), text);
  }
  assert.doesNotMatch(prompt, /previous answer/);
  const asof = await page.evaluate(() => window.FF_DATA.briefs.asof);
  assert.ok(prompt.includes(`INJURY STATUS: Checked as of ${asof}`) && prompt.includes('No status line does not mean healthy.'), 'what the status check covers');
  assert.match(await page.locator('#ai-stamp').innerText(), /^Pick 4 · claude-sonnet-5-5/);
  assert.equal(await page.locator('#btn-ask').isEnabled(), true);
  // Same draft state: the cached answer, instantly, and no second request.
  let calls = 0;
  await page.unroute('**/api/claude/chat');
  await page.route('**/api/claude/chat', r => {
    calls++;
    request = r.request().postDataJSON();
    return r.fulfill({ contentType: 'application/x-ndjson', body: '{"text":"## Ranking\\n1. **Bijan Robinson** (RB) — Stable\\n2. Puka Nacua (WR) — Upside"}\n{"done":true}\n' });
  });
  await page.locator('#btn-ask').click();
  await page.waitForFunction(() => /cached — built at pick 4/.test(document.querySelector('#ai-stamp').textContent));
  assert.equal(calls, 0);
  // Regenerate is the explicit way to ask again; its Ranking carries forward
  // to the NEXT draft state (never into this one's prompt).
  await page.waitForTimeout(5100);
  await page.locator('#btn-ai-regen').click();
  await page.waitForFunction(() => document.querySelector('#ai-status').textContent.startsWith('Answered by'));
  assert.equal(calls, 1);
  assert.doesNotMatch(request.messages[1].content, /previous answer/);
  assert.deepEqual((await stored('advice')).last.ranking, ['Bijan Robinson (RB) — Stable', 'Puka Nacua (WR) — Upside']);
  await bridge({ picked_players: { site: 'espn', players: ['Josh Allen', 'Jahmyr Gibbs', 'Bijan Robinson'] } });
  await pickCount(3);
  assert.match(await page.locator('#ai-stamp').innerText(), /1 pick since/);
  await page.waitForTimeout(5100);
  await page.locator('#btn-ask').click();
  // The status still reads "Answered by" from the previous answer, so it is no
  // signal that this request went out: wait for the request itself first.
  for (let i = 0; i < 150 && calls < 2; i++) await page.waitForTimeout(100);
  await page.waitForFunction(() => document.querySelector('#ai-status').textContent.startsWith('Answered by'));
  assert.equal(calls, 2);
  assert.match(request.messages[1].content, /previous answer, at pick 4, ranked: 1\. Bijan Robinson \(RB\) — Stable 2\. Puka Nacua \(WR\) — Upside/);
});

test('on the clock: the position table, a fixed menu with no first choice, the player tab, and a quiet draft log', async () => {
  await draft({ draftSlot: 3 });
  // Picks 1-2 by others: slot 3 is on the clock.
  const two = await page.evaluate(() => window.FF_DATA.formats.STD.slice(0, 2).map(p => p.name));
  await bridge({ picked_players: { site: 'espn', players: two } });
  await pickCount(2);
  assert.match(await page.locator('#dc-title').innerText(), /^You pick at #3, then not until #22\.$/);
  assert.deepEqual(await page.locator('.dc-left-table tbody th').allInnerTexts(), ['RB', 'WR', 'QB', 'TE']);
  assert.match(await page.locator('.dc-left-table').innerText(), /top 30: \d+ → about \d+/);
  const menu = page.locator('#decision-card .dc-table tr[data-name]');
  const out = await page.evaluate(() => new Set(window.FF_DATA.formats.STD.filter(p => p.injury).map(p => p.name)).size);
  const rows = await menu.evaluateAll(r => r.map(x => x.dataset.name));
  assert.ok(rows.length >= 10 && rows.length <= 10 + out, `${rows.length} rows`);
  assert.equal(await page.locator('#decision-card .dc-top').count(), 0, 'no row is marked as the first choice');
  // A board row click opens his tab with his facts at this pick, and marks him on the menu.
  const other = rows[rows.length - 1];
  await search(other);
  await page.locator(`#player-tbody tr[data-name="${other}"] td.player-name`).click();
  assert.equal(await page.locator('#tab-strip .tab.active').innerText(), other);
  assert.match(await page.locator('#note-check').innerText(), /At pick 3[\s\S]*available players? (is|are) ahead of him on your board/);
  assert.equal(await page.locator('#decision-card .dc-sel').getAttribute('data-name'), other);
  await search('');
  // C goes to the menu; the arrows move and the tab follows.
  await page.locator('body').click({ position: { x: 5, y: 5 } });
  await page.keyboard.press('c');
  assert.equal(await page.evaluate(() => document.activeElement.dataset.name), other);
  await page.keyboard.press('ArrowUp');
  const prev = rows[rows.length - 2];
  assert.equal(await page.evaluate(() => document.activeElement.dataset.name), prev);
  assert.equal(await page.locator('#tab-strip .tab.active').innerText(), prev);
  // His pick lands and it is not the one the rules put first: logged, not shown.
  await bridge({ picked_players: { site: 'espn', players: [...two, other] }, roster_players: { site: 'espn', players: [other] } });
  await pickCount(3);
  assert.doesNotMatch(await page.locator('#draft-alerts').innerText(), /You took/);
  assert.match(await page.locator('#dc-title').innerText(), /^You pick in 18 picks, at #22 and #27, then not until #46\.$/, 'the same view between turns');
  assert.ok(await menu.count() >= 10);
  // The draft log downloads as JSON Lines with the card and the divergence in it.
  await settings('data');
  const [download] = await Promise.all([page.waitForEvent('download'), page.locator('#btn-export-log-settings').click()]);
  assert.match(download.suggestedFilename(), /^ffda-draft-log-\d{4}-\d{4}-\d{2}-\d{2}\.jsonl$/);
  const events = fs.readFileSync(await download.path(), 'utf8').trim().split('\n').map(l => JSON.parse(l));
  const types = new Set(events.map(e => e.type));
  for (const t of ['draft_start', 'pick', 'card_shown', 'prepick_check', 'divergence']) assert.ok(types.has(t), t);
  assert.ok(events.find(e => e.type === 'card_shown').card.top);
});

test('a player who is out is flagged on the board, the menu, your lineup and his tab, and left out of the counts', async () => {
  // The bundle under test may have nobody out: mark one player here.
  await page.route(/\/data\/players-data\.js(\?|$)/, async r => {
    const body = await (await r.fetch()).text();
    await r.fulfill({ contentType: 'text/javascript', body: `${body}
      window.FF_DATA.briefs = null;
      for (const list of Object.values(window.FF_DATA.formats)) for (const p of list) delete p.injury;
      window.FF_DATA.formats.STD.find(p => p.pos === 'TE').injury = { status: 'on injured reserve', src: 'club report', asof: '2026-09-01' };` });
  });
  await draft({ draftSlot: 3 });
  const te = await page.evaluate(() => window.FF_DATA.formats.STD.find(p => p.injury).name);
  const outName = page.locator(`#decision-card .dc-outs .dc-outname[data-name="${te}"]`);
  assert.match(await page.locator('#decision-card .dc-outs').innerText(), /^\s*Out: \S+, on injured reserve, Sep 1$/, 'one line at the end of his position');
  assert.match(await page.locator('.dc-nobriefs').innerText(), /not checked for anyone/, 'said once, not on every row');
  const tes = page.locator('.dc-left-table tbody tr').last();
  assert.doesNotMatch(await tes.innerText(), new RegExp(te));
  assert.match(await tes.locator('.dc-left > div').first().getAttribute('title'), new RegExp(`Not counted: ${te}, out`));
  await search(te);
  assert.match(await page.locator(`#player-tbody tr[data-name="${te}"]`).innerText(), /Out: on injured reserve, Sep 1/);
  await outName.click();
  assert.equal(await page.locator('#tab-strip .tab.active').innerText(), te);
  assert.match(await page.locator('#note-check').innerText(), /injury designation: on injured reserve \(club report, 2026-09-01\)/);
  assert.doesNotMatch(await page.locator('#note-check').innerText(), /What is known|undefined|null/, 'and no briefs section without briefs');
  await bridge({ picked_players: { site: 'espn', players: [te] }, roster_players: { site: 'espn', players: [te] } });
  await pickCount(1);
  assert.match(await page.locator('#team-list').innerText(), new RegExp(`TE\\s+${te} out`));
});

test('Claude failure is visible and leaves board usable', async () => {
  await page.route('**/api/claude/status', r => r.fulfill({ json: { service: 'ffda-claude', ready: true, token: 'fixture' } }));
  await page.route('**/api/claude/chat', r => r.fulfill({ status: 503, json: { error: 'Service unavailable. Try again.' } }));
  // Ask AI sends the menu, which needs a draft slot.
  await draft({ useClaudeCode: true, draftSlot: 1 });
  await page.locator('#btn-ask').click();
  await page.waitForFunction(() => document.querySelector('#ai-status').textContent === 'Error');
  assert.match(await page.locator('#ai-output').innerText(), /Service unavailable/);
  assert.equal(await page.locator('#btn-ask').isEnabled(), true);
  await search('Josh Allen');
  assert.equal(await page.locator('#player-tbody tr[data-name]').count(), 1);
});

test('a partial streamed answer cannot overwrite its subsequent error', async () => {
  await page.route('**/api/claude/status', r => r.fulfill({ json: { service: 'ffda-claude', ready: true, token: 'fixture' } }));
  await page.route('**/api/claude/chat', r => r.fulfill({ contentType: 'application/x-ndjson', body: '{"text":"Incomplete advice"}\n{"error":"Connection lost"}\n' }));
  await draft({ useClaudeCode: true, draftSlot: 1 });
  await page.locator('#btn-ask').click();
  await page.waitForFunction(() => document.querySelector('#ai-status').textContent === 'Error');
  // Give the previously queued paint a chance to run.
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  assert.match(await page.locator('#ai-output').innerText(), /Connection lost/);
  assert.doesNotMatch(await page.locator('#ai-output').innerText(), /Incomplete advice/);
});

test('old backup replaces cached extension state instead of combining drafts', async () => {
  await draft();
  await bridge({ picked_players: { site: 'espn', players: ['Josh Allen'] }, roster_players: { site: 'espn', players: ['Josh Allen'] } });
  await pickCount(1);
  await settings('data');
  page.once('dialog', d => d.accept());
  await page.locator('#file-backup').setInputFiles({ name: 'old.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify({ app: 'ff-draft-tool', version: 1, manualPicked: ['Bijan Robinson'], manualTeam: ['Bijan Robinson'] })) });
  await page.waitForFunction(() => document.querySelector('#status-bar').textContent === 'Prep imported from backup');
  await pickCount(1);
  assert.match(await page.locator('#team-list').innerText(), /Bijan Robinson/);
  assert.doesNotMatch(await page.locator('#team-list').innerText(), /Josh Allen/);
  assert.deepEqual(await stored('extPickedRaw'), []);
});

test('ESPN name aliases count once while off-board picks occupy a draft slot', async () => {
  await draft();
  await bridge({ picked_players: { site: 'espn', players: ['Josh Allen', 'Josh Allen ', 'Unlisted Defense'] } });
  await page.waitForFunction(() => document.querySelector('#pick-counter').textContent.startsWith('Pick 3 '));
  await pickCount(1);
  await page.locator('#tab-strip .tab', { hasText: 'Draft Board' }).click();
  assert.match(await page.locator('#board-grid').innerText(), /U\. Defense/);
});

test('Sleeper available snapshots update picks and switch site ranking column', async () => {
  await draft();
  const names = await page.evaluate(() => window.FF_DATA.formats.STD.map(p => p.name));
  await bridge({ available_players: { site: 'sleeper', players: names.filter(n => n !== 'Josh Allen') } });
  await pickCount(1);
  assert.equal(await page.locator('#th-sleeper').isVisible(), true);
  assert.equal(await page.locator('#th-espn').isVisible(), false);
  await bridge({ available_players: { site: 'sleeper', players: names } });
  await pickCount(0);
});

test('a pasted pick list fills the board, and says what it could not read and who it does not know', async () => {
  await draft({ draftSlot: 3 });
  await settings('draft');
  await page.locator('#source-paste').fill('1 Zed Unknown\n2 Jahmyr Gibbs\n3 Bijan Robinson\n999 Trey McBride');
  await page.locator('#btn-paste-picks').click();
  await pickCount(2);                               // players on the board
  assert.match(await page.locator('#pick-counter').innerText(), /^Pick 4 /, 'the unknown name still uses its pick');
  const notes = page.locator('#source-notes li');
  assert.deepEqual(await notes.allInnerTexts(), ['Pick 1: "Zed Unknown" is not a player on this board. Kept as written.',
    'Line 4: pick 999 is past the end of a 12-team, 16-round draft (999 Trey McBride)']);
  assert.equal(await page.locator('#source-status').innerText(), '3 picks in the list, 1 lines not read');
  await page.locator('#source-paste').fill('Christian McCaffrey');
  await page.locator('#btn-paste-picks').click();
  await pickCount(3);
  await page.locator('[data-close="settings-dialog"]').click();
  assert.equal(await page.locator('#decision-card .dc-table tr[data-name="Jahmyr Gibbs"]').count(), 0);
  assert.match(await page.locator('#team-list').innerText(), /Bijan Robinson/, 'pick 3 is yours at slot 3');
});

test('a Sleeper draft link is followed from the public API, with no extension', async () => {
  // A recorded real draft, cut to its first three picks.
  const raw = JSON.parse(fs.readFileSync('webapp/fixtures/sources/sleeper_snake10_ppr.json', 'utf8'));
  const id = '1234567890123456789';
  let reads = 0;
  await page.route('https://api.sleeper.app/**', r => {
    const at = new URL(r.request().url()).pathname;
    if (at.endsWith('/picks')) reads++;
    return r.fulfill({ json: at.endsWith('/picks') ? raw.picks.slice(0, 3) : at.endsWith('/traded_picks') ? raw.traded
      : at.includes('/league/') ? raw.league : { ...raw.draft, draft_id: id, status: 'drafting' } });
  });
  await draft({ draftSlot: 3 });
  await settings('draft');
  await page.locator('#source-link').fill('https://example.com/nothing');
  await page.locator('#btn-source-follow').click();
  assert.match(await page.locator('#source-status').innerText(), /not a Sleeper draft link/);
  await page.locator('#source-link').fill(`https://sleeper.com/draft/nfl/${id}`);
  await page.locator('#btn-source-follow').click();
  await pickCount(3);
  assert.ok(reads >= 1);
  assert.match(await page.locator('#source-status').innerText(), /^Sleeper draft: /);
  const drafted = raw.picks.slice(0, 3).map(p => `${p.metadata.first_name} ${p.metadata.last_name}`);
  for (const n of drafted) assert.equal(await page.locator(`#player-tbody tr[data-name="${n}"]`).count(), 0, `${n} is off the board`);
});

// A recorded real 10-team draft behind Sleeper's public addresses. `api` is
// read at each request, so a test can add picks or finish the draft.
const SLEEPER_ID = '1234567890123456789';
async function sleeperApi(api) {
  // The recorded league has a lineup the tool blocks on; that screen has its own test.
  await page.addLocatorHandler(page.locator('#block-dialog[open]'), () => page.locator('#btn-block-ack').click());
  const raw = JSON.parse(fs.readFileSync('webapp/fixtures/sources/sleeper_snake10_ppr.json', 'utf8'));
  await page.route('https://api.sleeper.app/**', r => {
    const at = new URL(r.request().url()).pathname;
    api.reads = (api.reads || 0) + 1;
    const picks = raw.picks.slice(0, api.picks).map(p => (api.edit ? api.edit(p, raw) : p));
    return r.fulfill({ json: at.endsWith('/picks') ? picks.concat(api.extra ? api.extra(raw) : []) : at.endsWith('/traded_picks') ? raw.traded
      : at.includes('/league/') ? raw.league : { ...raw.draft, draft_id: SLEEPER_ID, status: api.status || 'drafting' } });
  });
}
async function follow() {
  await settings('draft');
  await page.locator('#source-link').fill(`https://sleeper.com/draft/nfl/${SLEEPER_ID}`);
  await page.locator('#btn-source-follow').click();
}
const closeSettings = () => page.locator('[data-close="settings-dialog"]').click();
const onPick = n => page.waitForFunction(n => new RegExp(`^Pick ${n}\\b`).test(document.querySelector('#pick-counter').textContent), n);
const espnNames = JSON.parse(fs.readFileSync('webapp/fixtures/draft_2026_picks.json', 'utf8')).picks.map(p => p.player);

test('a finished Sleeper mock never comes back over the next draft: New draft, ESPN to pick 59, reload', async () => {
  const api = { picks: 150, status: 'complete' };
  await sleeperApi(api);
  await draft({ draftSlot: 11 });
  await follow();
  await page.waitForFunction(() => /^Pick 151|complete/i.test(document.querySelector('#pick-counter').textContent));
  await page.locator('#btn-new-draft').click();
  await page.locator('#btn-guard-new').click();
  await onPick(1);
  for (const n of [12, 24, 36, 48, 58]) await bridge({ picked_players: { site: 'espn', players: espnNames.slice(Math.max(0, n - 14), n) }, roster_players: { site: 'espn', players: [] } });
  await onPick(59);
  const before = (await page.evaluate(() => window.__ffdaDebug())).log;
  const readsBefore = api.reads;
  await page.reload();
  await onPick(59);
  // Its room is still open in another tab: the extension names it by itself.
  await bridge({ draft_source: { site: 'sleeper', draftId: SLEEPER_ID, updatedAt: Date.now() } });
  await page.waitForTimeout(300);
  assert.deepEqual((await page.evaluate(() => window.__ffdaDebug())).log, before);
  assert.equal(api.reads, readsBefore, 'the old draft is not read again');
  assert.equal(await page.locator('#guard-dialog').evaluate(d => d.open), false);
});

test('a draft from another site asks before it replaces the saved picks; both answers do what they say', async () => {
  const api = { picks: 20 };
  await sleeperApi(api);
  await draft({ draftSlot: 11, numTeams: 10, numRounds: 15 });
  await bridge({ picked_players: { site: 'espn', players: espnNames.slice(0, 5) }, roster_players: { site: 'espn', players: [] } });
  await onPick(6);
  await follow();
  await page.locator('#guard-dialog[open]').waitFor();
  assert.match(await page.locator('#guard-dialog').innerText(), /The Sleeper draft you follow is not the saved draft/);
  await page.getByRole('button', { name: 'Keep the saved draft' }).click();
  await onPick(6);
  assert.equal(await stored('sleeperDraft'), null);
  assert.match(await page.locator('#source-status').innerText(), /Not following/);
  // The room goes on, and the refused draft is still known by its id.
  await bridge({ picked_players: { site: 'espn', players: espnNames.slice(0, 6) }, draft_source: { site: 'sleeper', draftId: SLEEPER_ID, updatedAt: Date.now() } });
  await onPick(7);
  assert.equal(await page.locator('#guard-dialog').evaluate(d => d.open), false);
  // A pasted list asks too, and is still in its box while it does.
  await page.locator('#source-paste').fill('Josh Allen\nTrey McBride');
  await page.locator('#btn-paste-picks').click();
  await page.locator('#guard-dialog[open]').waitFor();
  assert.match(await page.locator('#source-paste').inputValue(), /Josh Allen/);
  await page.locator('#btn-guard-continue').click();
  await onPick(7);
  // Asked for by hand, and wanted this time.
  await page.locator('#btn-source-follow').click();
  await page.locator('#guard-dialog[open]').waitFor();
  await page.locator('#btn-guard-new').click();
  await onPick(21);
  assert.equal((await stored('archives')).length, 1);
  api.picks = 22;
  await page.reload();
  await onPick(23);
});

test('restore, import and reset stop following; a followed draft exports and imports', async () => {
  const api = { picks: 20 };
  await sleeperApi(api);
  await draft({ draftSlot: 3, numTeams: 10, numRounds: 15 });
  await follow();
  await onPick(21);
  await page.locator('#settings-tabs [data-stab="data"]').click();
  const [download] = await Promise.all([page.waitForEvent('download'), page.locator('#btn-export-backup').click()]);
  const buffer = fs.readFileSync(await download.path());
  assert.ok(JSON.parse(buffer).extState.draft_info, 'the export carries the followed draft');
  api.picks = 24;
  const alerts = [];
  page.on('dialog', d => { alerts.push(d.message()); d.accept(); });
  await page.locator('#file-backup').setInputFiles({ name: 'backup.json', mimeType: 'application/json', buffer });
  // The counter says 21 before the import too, so wait for the import itself.
  await page.waitForFunction(() => JSON.parse(localStorage.getItem('ffda.sleeperDraft')) === null);
  await onPick(21);
  assert.ok(!alerts.some(t => /Not a valid/.test(t)), alerts.join());
  assert.equal(await stored('sleeperDraft'), null);
  const reads = api.reads;
  await page.reload();
  await onPick(21);
  assert.equal(api.reads, reads, 'an imported draft is not followed until you ask');
  await follow();
  await onPick(25);
  await page.locator('#settings-tabs [data-stab="debug"]').click();
  await page.locator('#btn-reset-draft').click();
  await onPick(1);
  assert.equal(await stored('sleeperDraft'), null);
  if (await page.locator('#settings-dialog').evaluate(d => d.open)) await closeSettings();
  await follow();
  await onPick(25);
  await page.locator('#settings-tabs [data-stab="data"]').click();
  await page.locator('#archive-list button[data-restore]').first().click();
  await onPick(25);
  assert.equal(await stored('sleeperDraft'), null, 'nor is a restored one');
});

test('a followed draft of another size is said on the board, with one click to match it', async () => {
  await sleeperApi({ picks: 3 });
  await draft({ draftSlot: 3 });
  await page.locator('[data-alert="setup-ok"]').click();
  await follow();
  await onPick(4);
  await closeSettings();
  const alert = page.locator('#draft-alerts .alert', { hasText: 'The draft you follow has' });
  assert.match(await alert.innerText(), /has 10 teams and 15 rounds; this tool is set to 12 and 16/);
  await alert.getByRole('button', { name: 'Use 10 teams, 15 rounds' }).click();
  assert.equal(await alert.count(), 0);
  assert.equal((await stored('settings')).numTeams, 10);
});

test('your keepers fill the lineup, and their picks are not among your turns', async () => {
  // Pick 18 is slot 3's second-round pick in a 10-team draft.
  const keeper = raw => ({ ...raw.picks[17], is_keeper: true });
  await sleeperApi({ picks: 2, extra: raw => [keeper(raw)] });
  await draft({ draftSlot: 3, numTeams: 10, numRounds: 15 });
  await follow();
  await onPick(3);
  await closeSettings();
  const raw = JSON.parse(fs.readFileSync('webapp/fixtures/sources/sleeper_snake10_ppr.json', 'utf8')).picks[17].metadata;
  assert.match(await page.locator('#team-list').innerText(), new RegExp(`${raw.position}\\s+${raw.first_name} ${raw.last_name}`));
  assert.match(await page.locator('#dc-title').innerText(), /^You pick at #3, then not until #23\.$/);
  const have = page.locator('.dc-left-table tbody tr', { has: page.locator(`.pos-${raw.position}`) }).locator('td').first();
  assert.equal(await have.innerText(), '1');
});

test('the options: open when the panes narrow, redone when the toolbar changes, as wide as they can be until a tab is used', async () => {
  await draft({ draftSlot: 3, manualMode: true });
  await page.locator('[data-alert="setup-ok"]').click();
  // 1440 px and nothing in the tabs yet: all four positions show without scrolling.
  const fits = () => page.evaluate(() => {
    const box = document.querySelector('.dc-scroll').getBoundingClientRect();
    const last = [...document.querySelectorAll('.dc-table tbody tr')].pop().getBoundingClientRect();
    return { panel: document.querySelector('#right-panel').clientWidth, card: document.querySelector('#decision-card').clientWidth, over: Math.round(last.bottom - box.bottom) };
  });
  const idle = await fits();
  assert.ok(idle.card >= idle.panel - 2, `${JSON.stringify(idle)}: the list has the whole width`);
  assert.ok(idle.over <= 1, `${JSON.stringify(idle)}: the last tight end is on screen`);
  await page.locator('#decision-card .dc-table tr[data-name]').first().click();
  const used = await fits();
  assert.ok(used.card < used.panel * 0.7, 'an open tab gets its room back');
  // Another slot and another team count in the board's toolbar: the list follows at once.
  const title = page.locator('#dc-title');
  await page.locator('#tab-strip .tab', { hasText: 'Draft board' }).click();
  assert.equal(await title.innerText(), 'You pick in 2 picks, at #3, then not until #22.');
  await page.locator('#board-slot').selectOption('5');
  assert.equal(await title.innerText(), 'You pick in 4 picks, at #5, then not until #20.');
  await page.locator('#board-teams').selectOption('10');
  assert.equal(await title.innerText(), 'You pick in 4 picks, at #5, then not until #16.');
  // Hidden, then narrowed below 860 px, where there is no button to show it again.
  await page.locator('#dc-toggle').click();
  assert.equal(await page.locator('.dc-scroll').isVisible(), false);
  await page.setViewportSize({ width: 800, height: 900 });
  await page.locator('.dc-table tr[data-name]').first().waitFor();
});

test('what is known about a player shows with no draft slot set, too', async () => {
  await draft();
  const known = await page.evaluate(() => { const b = window.FF_DATA.briefs.byName; return window.FF_DATA.formats.STD.map(p => p.name).find(n => b[n] && b[n].facts.length); });
  await search(known);
  await page.locator(`#player-tbody tr[data-name="${known}"] td.player-name`).click();
  assert.match(await page.locator('#note-check').innerText(), /^What is known/);
});

test('failed weekly data load is explained and retries on return', async () => {
  let failing = true;
  await page.route('**/data/weekly.json', r => failing ? r.fulfill({ status: 503, body: '{}' }) : r.continue());
  await page.goto(`${base}/#/weekly`);
  await page.locator('#view-weekly > .load-error').waitFor();
  failing = false;
  await page.goto(`${base}/#/home`);
  await page.goto(`${base}/#/weekly`);
  await page.locator('#dst-table tbody tr').first().waitFor();
  assert.equal(await page.locator('#view-weekly > .load-error').count(), 0);
});

test('phone layout can reach notes, draft board, team and settings without page overflow', async () => {
  await page.setViewportSize({ width: 390, height: 844 });
  await draft({ draftSlot: 4 });
  // Your options come first; the board is one tap away.
  assert.equal(await page.locator('#decision-card .dc-table').isVisible(), true);
  assert.equal(await page.locator('#player-table').isVisible(), false);
  await page.locator('#mobile-nav [data-mview="players"]').click();
  await page.locator('#player-tbody tr[data-name]').first().click();
  await page.locator('#note-body').waitFor();
  for (const view of ['pick', 'board', 'team', 'players']) {
    await page.locator(`#mobile-nav [data-mview="${view}"]`).click();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
  }
  await settings('draft');
  assert.equal(await page.locator('#set-rank-source').isVisible(), true);
  await page.locator('[data-close="settings-dialog"]').click();
});

test('last season\'s saved draft blocks the board until continued or archived', async () => {
  await page.addInitScript(() => {
    if (localStorage.getItem('ffda.settings')) return;
    localStorage.setItem('ffda.settings', JSON.stringify({ useClaudeCode: false }));
    localStorage.setItem('ffda.extPickedRaw', JSON.stringify(['Josh Allen', 'Bijan Robinson', 'Jahmyr Gibbs']));
    const old = Date.parse('2025-09-01T01:00:00Z');
    localStorage.setItem('ffda.draftMeta', JSON.stringify({ v: 1, season: 2025, startedAt: old, lastPickAt: old, pickCount: 3 }));
  });
  await page.goto(`${base}/webapp/`);
  await page.locator('#guard-dialog[open]').waitFor();
  assert.match(await page.locator('#guard-title').innerText(), /3 picks — continue it or start a new draft\?/);
  await page.keyboard.press('Escape');
  assert.equal(await page.locator('#guard-dialog').evaluate(d => d.open), true, 'Escape must not dismiss it');
  await page.locator('#btn-guard-new').click();
  await pickCount(0);
  const archives = await stored('archives');
  assert.equal(archives.length, 1);
  assert.deepEqual((await stored(archives[0])).extPickedRaw, ['Josh Allen', 'Bijan Robinson', 'Jahmyr Gibbs']);
  assert.equal(await page.locator('.setup-card').isVisible(), true, 'a new draft asks to confirm the setup');
  await page.locator('[data-alert="setup-ok"]').click();
  assert.equal(await page.locator('.setup-card').count(), 0);
});

test('no Buy/Fade marks on the board; a fallback price names its source; a rounds mismatch names its fix', async () => {
  await draft({ numRounds: 8 });
  assert.equal(await page.evaluate(() => window.FF_DATA.fmarks), undefined);
  assert.equal(await page.locator('.mk').count(), 0);
  assert.doesNotMatch(await page.locator('#player-tbody').innerText(), /\b(Buy|Fade) · /);
  const unpriced = await page.evaluate(() => (window.FF_DATA.formats.STD.find(p => p.priceSrc && p.priceSrc !== 'board' && p.priceSrc !== 'none') || {}).name);
  if (unpriced) {
    await search(unpriced);
    assert.match(await page.locator(`#player-tbody tr[data-name="${unpriced}"]`).innerText(), /no ADP · priced (Sleeper|ESPN|FFC \S+) \d/);
  }
  await search('');
  const names = await page.evaluate(() => window.FF_DATA.formats.STD.slice(0, 97).map(p => p.name));
  await bridge({ picked_players: { site: 'espn', players: names } });
  assert.match(await page.locator('#draft-alerts').innerText(), /Pick 98 is beyond 12 x 8 = 96 — rounds is probably wrong/);
  await page.locator('[data-alert="fix-rounds"]').click();
  assert.equal((await stored('settings')).numRounds, 9);
  assert.match(await page.locator('#pick-counter').innerText(), /^Pick 98 \(9\.02\)/);
});

test('Settings shows every rule with its evidence, and one click switches one; the setup card stays short', async () => {
  await draft({ draftSlot: 3 });
  assert.equal(await page.locator('.setup-card [data-gate]').count(), 0);
  await settings('draft');
  const panel = page.locator('#settings-gates');
  assert.match(await panel.innerText(), /^Board: Fantasy Football Calculator [\s\S]*Inside the simulator, no draft rule could be told apart from taking the next player on your board/);
  assert.match(await panel.innerText(), /qb_by_round[\s\S]*every interval crosses zero/);
  assert.match(await panel.innerText(), /VERDICT\.md/);
  const gate = id => page.locator(`#settings-gates [data-gate="${id}"]`);
  assert.equal(await gate('qb_by_round').innerText(), 'Off');
  assert.equal(await gate('fill_starting_slots').innerText(), 'On');
  await gate('qb_by_round').click();
  assert.deepEqual(await stored('ruleOverrides'), { qb_by_round: true });
  assert.equal(await gate('qb_by_round').innerText(), 'On');
  assert.match(await panel.innerText(), /your switch \(file: off\)/);
  await gate('qb_by_round').click();
  assert.deepEqual(await stored('ruleOverrides'), {}, 'back to the file');
});

test('a player\'s note shows this season\'s Reddit gems: date, claim, link — no quote, no "null"', async () => {
  await draft();
  const name = await page.evaluate(() => {
    const g = window.FF_DATA.gems;
    return g && Object.keys(g.byName).find(n => window.FF_DATA.formats.STD.some(p => p.name === n));
  });
  if (!name) return;                     // a bundle without gems shows none
  await search(name);
  await page.locator(`#player-tbody tr[data-name="${name}"] td.player-name`).click();
  const box = page.locator('#note-findings');
  await box.waitFor();
  const text = await box.innerText();
  assert.match(text, /Reddit gems, \d{4}/);
  assert.match(text, /\d{4}-\d{2}-\d{2} /);
  assert.doesNotMatch(text, /\bnull\b|undefined/);
  assert.equal(await box.locator('a[href^="https://www.reddit.com/"]').count() >= 1, true);
});

test('on the clock, / and a few letters check a player with no click', async () => {
  await draft({ draftSlot: 3 });
  const two = await page.evaluate(() => window.FF_DATA.formats.STD.slice(0, 2).map(p => p.name));
  await bridge({ picked_players: { site: 'espn', players: two } });
  await pickCount(2);
  const target = await page.evaluate(() => window.FF_DATA.formats.STD[40].name);
  await page.locator('body').click({ position: { x: 5, y: 5 } });
  await page.keyboard.press('/');
  await page.keyboard.type(target.slice(0, 8));
  await page.waitForFunction(t => document.querySelector('#tab-strip .tab.active').textContent === t, target);
  assert.match(await page.locator('#note-check').innerText(), /At pick 3[\s\S]*(his FFC ADP)/);
  assert.equal(await page.evaluate(() => document.activeElement.id), 'search-box', 'typing goes on');
});

test('an off-board pick of yours with no position asks for one and fills nothing until set', async () => {
  await draft({ draftSlot: 1 });
  await bridge({ picked_players: { site: 'espn', players: ['Some Kicker Guy'] }, roster_players: { site: 'espn', players: ['Some Kicker Guy'] } });
  await page.waitForFunction(() => document.querySelector('#draft-alerts').textContent.includes('Position unknown'));
  assert.match(await page.locator('#draft-alerts').innerText(), /Some Kicker Guy; until you say, no starting spot is counted for him/);
  await page.locator('[data-alert="set-pos"][data-pos="K"]').click();
  assert.deepEqual(await stored('posOverrides'), { 'Some Kicker Guy': 'K' });
  assert.doesNotMatch(await page.locator('#draft-alerts').innerText(), /Position unknown/);
});

test('a new draft archives the old one, and Restore brings it back', async () => {
  await draft({ draftSlot: 4 });
  await bridge({ picked_players: { site: 'espn', players: ['Josh Allen', 'Jahmyr Gibbs', 'Bijan Robinson'] }, roster_players: { site: 'espn', players: [] } });
  await pickCount(3);
  await settings('draft');
  await page.locator('#btn-new-draft').click();
  await page.locator('#btn-guard-new').click();
  await pickCount(0);
  await settings('data');
  assert.match(await page.locator('#archive-list').innerText(), /3 picks · new draft/);
  await page.locator('#archive-list button[data-restore]').first().click();
  await pickCount(3);
  assert.deepEqual(await stored('extPickedRaw'), ['Josh Allen', 'Jahmyr Gibbs', 'Bijan Robinson']);
});

// The owner's 2026 draft through window.postMessage, clean and hostile
// (bursts of 13 with a ticker wide enough to show them — burst + 2 —,
// duplicates, a reload, storage full), on today's bundle. A burst longer than
// the ticker is the separate "room's pick number ahead of the feed" test.
async function replay2026({ burst = 1, dupes = false, reloadAt = null, fullAt = null } = {}) {
  const draft2026 = JSON.parse(fs.readFileSync('webapp/fixtures/draft_2026_picks.json', 'utf8'));
  const names = draft2026.picks.map(p => p.player);
  const turns = []; for (let n = 1; n <= 192; n++) { const r = Math.ceil(n / 12); const i = (n - 1) % 12; if ((r % 2 ? i + 1 : 12 - i) === 11) turns.push(n); }
  await draft({ draftSlot: 11, numTeams: 12, numRounds: 16 });
  const times = [];
  const send = async n => {
    const ticker = names.slice(Math.max(0, n - Math.max(12, burst + 2)), n);
    const data = { picked_players: { site: 'espn', players: ticker, updatedAt: Date.now() },
      roster_players: { site: 'espn', players: turns.filter(t => t <= n).map(t => names[t - 1]), updatedAt: Date.now() } };
    const t0 = Date.now();
    await page.evaluate(d => window.postMessage({ source: 'ffda-ext', type: 'state', data: d }, '*'), data);
    await page.waitForFunction(n => /^Pick (\d+)/.test(document.querySelector('#pick-counter').textContent) &&
      Number(/^Pick (\d+)/.exec(document.querySelector('#pick-counter').textContent)[1]) >= Math.min(n + 1, 193) ||
      /complete|last pick/i.test(document.querySelector('#pick-counter').textContent), n, { timeout: 15000 });
    times.push(Date.now() - t0);
    if (dupes) await page.evaluate(d => window.postMessage({ source: 'ffda-ext', type: 'state', data: d }, '*'), data);
  };
  for (let n = burst; n <= 192; n += burst) {
    if (fullAt === n) await page.evaluate(() => { Storage.prototype.setItem = function () { const e = new Error('full'); e.name = 'QuotaExceededError'; throw e; }; });
    await send(n);
    if (reloadAt === n) { await page.reload(); await page.locator('#player-tbody tr[data-name]').first().waitFor(); await send(n); }
  }
  if (192 % burst) await send(192);
  const result = await page.evaluate(() => {
    const divs = window.__ffdaDebug ? window.__ffdaDebug() : null;
    return divs;
  });
  return { result, times };
}

test('2026 replay through the page: hostile feeds end where the clean feed does; per-pick render time', async () => {
  const clean = await replay2026();
  await context.close();
  context = await browser.newContext({ viewport: { width: 1440, height: 1000 } }); page = await context.newPage(); page.setDefaultTimeout(5000);
  page.on('pageerror', e => errors.push(e.message));
  await page.route('**/api/claude/status', r => r.fulfill({ status: 404, body: '{}' }));
  const hostile = await replay2026({ burst: 13, dupes: true, reloadAt: 91 });
  assert.deepEqual(hostile.result.log, clean.result.log, 'pick log');
  assert.deepEqual(hostile.result.attributed, clean.result.attributed, 'your picks');
  assert.deepEqual(hostile.result.divergences, clean.result.divergences, 'verdicts per turn');
  assert.equal(clean.result.attributed.length, 16);
  const sorted = clean.times.slice().sort((a, b) => a - b);
  console.log(`# per-pick message->render (clean, 192 picks): median ${sorted[96]} ms, p95 ${sorted[182]} ms, max ${sorted[191]} ms`);
});

test('2026 replay with storage full from pick 60: the banner shows and the draft goes on to the end', async () => {
  const full = await replay2026({ fullAt: 60 });
  assert.match(await page.locator('#draft-alerts').innerText(), /storage is full/);
  assert.equal(full.result.attributed.length, 16);
  assert.equal(full.result.log.length, 192);
});

test('a board or league file from another season blocks the room behind an explicit screen', async () => {
  await fresh();                                    // no pre-acknowledgement
  await page.addInitScript(() => localStorage.setItem('ffda.settings', JSON.stringify({ useClaudeCode: false })));
  await page.goto(`${base}/webapp/`);
  const t = fs.readFileSync('public/webapp/data/players-data.js', 'utf8');
  const data = JSON.parse(t.slice(t.indexOf('window.FF_DATA = ') + 17, t.lastIndexOf(';')));
  const app = require('../webapp/app.js');
  const problems = app.blockingProblems({ season: data.season, league: data.league, now: Date.now() });
  if (!problems.length) return;                    // a current bundle on draft morning: nothing to block
  await page.locator('#block-dialog[open]').waitFor();
  assert.match(await page.locator('#block-list').innerText(), /draft that already happened|season/);
  await page.keyboard.press('Escape');
  assert.equal(await page.locator('#block-dialog').evaluate(d => d.open), true, 'Escape does not dismiss it');
  await page.locator('#btn-block-ack').click();
  assert.equal(await page.locator('#block-dialog').evaluate(d => d.open), false);
  assert.ok(await page.evaluate(() => localStorage.getItem('ffda.blockAck')));
});

test('reset with no picks still archives (ratings kept); restore archives the current draft first', async () => {
  await draft({ manualMode: true });
  const name = await page.evaluate(() => window.FF_DATA.formats.STD[3].name);
  await page.evaluate(n => { localStorage.setItem('ffda.toDraft', JSON.stringify({ [n]: 'love' })); }, name);
  await page.reload();
  await page.locator('#player-tbody tr[data-name]').first().waitFor();
  page.once('dialog', d => d.accept());
  await settings('debug');
  await page.locator('#btn-reset-draft').click();
  const archives = await stored('archives');
  assert.equal(archives.length, 1, 'archived even with zero picks');
  assert.deepEqual((await stored(archives[0].replace(/^ffda\./, ''))).toDraft, { [name]: 'love' });
  await page.keyboard.press('Escape');
  await settings('data');
  await page.locator('#archive-list button[data-restore]').first().click();
  assert.equal((await stored('archives')).length, 2, 'the restore archived the current state first');
  assert.deepEqual(await stored('toDraft'), { [name]: 'love' }, 'ratings come back with the restore');
});

test('a second tab is read-only with a banner; Take over moves the draft', async () => {
  await draft();
  const second = await context.newPage();
  second.on('pageerror', e => errors.push(e.message));
  await second.route('**/api/claude/status', r => r.fulfill({ status: 404, body: '{}' }));
  await second.goto(`${base}/webapp/`);
  await second.locator('#readonly-banner').waitFor();
  assert.match(await second.locator('#readonly-banner').innerText(), /Another tab owns this draft/);
  assert.equal(await page.locator('#readonly-banner').count(), 0, 'the first tab owns it');
  await second.evaluate(n => window.postMessage({ source: 'ffda-ext', type: 'state', data: { picked_players: { site: 'espn', players: n } } }, '*'),
    await page.evaluate(() => window.FF_DATA.formats.STD.slice(0, 2).map(p => p.name)));
  await second.waitForTimeout(200);
  assert.equal(await page.evaluate(() => localStorage.getItem('ffda.extPickedRaw')), null, 'the read-only tab wrote nothing');
  await second.close();
});

test('the room\'s pick number ahead of the feed: gap alert at once and the card says players may be gone', async () => {
  await draft({ draftSlot: 11, numTeams: 12, numRounds: 16 });
  const names = await page.evaluate(() => window.FF_DATA.formats.STD.slice(0, 40).map(p => p.name));
  await page.evaluate(d => window.postMessage({ source: 'ffda-ext', type: 'state', data: d }, '*'), {
    picked_players: { site: 'espn', players: names.slice(22, 34), updatedAt: Date.now() },
    roster_players: { site: 'espn', players: [names[10], names[13]], updatedAt: Date.now() },
    draft_clock: { site: 'espn', pick: 35, mine: true, updatedAt: Date.now() } });
  await page.waitForFunction(() => /the draft room is on pick 35/.test(document.querySelector('#draft-alerts').textContent));
  assert.match(await page.locator('#dc-title').innerText(), /^You pick at #35 and #38, then not until #59\./);
  assert.match(await page.locator('#decision-card').innerText(), /Up to \d+ more may be gone: \d+ picks the feed did not show/);
  assert.match(await page.locator('#dc-title').getAttribute('title'), /Pick number: from the draft room/);
});

test('screens: on a laptop "Looks right" is above the fold; your options fit half a laptop screen and 390 px', async () => {
  await context.close();
  context = await browser.newContext({ viewport: { width: 1366, height: 768 } });
  page = await context.newPage();
  page.on('pageerror', e => errors.push(e.message));
  await page.route('**/api/claude/status', r => r.fulfill({ status: 404, body: '{}' }));
  await page.addInitScript(k => localStorage.setItem('ffda.blockAck', JSON.stringify(k)), blockAckKey());
  await draft({ draftSlot: 3 });
  const ok = await page.locator('[data-alert="setup-ok"]').boundingBox();
  assert.ok(ok && ok.y + ok.height <= 768, `Looks right at y=${ok && ok.y}`);
  await page.screenshot({ path: 'public/e2e-setup-laptop.png' });
  // The draft room on the other half: every column of the board and the menu
  // is on screen, and all four positions show without scrolling the table.
  await page.locator('[data-alert="setup-ok"]').click();
  for (const [width, height] of [[960, 1000], [720, 800]]) {
    await page.setViewportSize({ width, height });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `${width}`);
    const clipped = await page.evaluate(() => ['.dc-scroll', '#table-wrap'].map(s => document.querySelector(s))
      .filter(el => el.checkVisibility() && el.scrollWidth > el.clientWidth + 1).map(el => el.className || el.id));
    assert.deepEqual(clipped, [], `clipped sideways at ${width}`);
    const te = await page.locator('.dc-left-table tbody tr').last().boundingBox();
    assert.ok(te.y + te.height < height / 2, `the position table ends at ${te.y + te.height}`);
  }
  await context.close();
  context = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  page = await context.newPage();
  page.on('pageerror', e => errors.push(e.message));
  await page.route('**/api/claude/status', r => r.fulfill({ status: 404, body: '{}' }));
  await page.addInitScript(k => localStorage.setItem('ffda.blockAck', JSON.stringify(k)), blockAckKey());
  await draft({ draftSlot: 3 });
  const two = await page.evaluate(() => window.FF_DATA.formats.STD.slice(0, 2).map(p => p.name));
  await bridge({ picked_players: { site: 'espn', players: two } });
  const box = await page.locator('#decision-card .dc-table').boundingBox();
  assert.ok(box && box.x >= 0 && box.x + box.width <= 390 + 1, `menu ${JSON.stringify(box)}`);
  await page.screenshot({ path: 'public/e2e-card-phone.png' });
});

test('weekly marks persist and hide-taken filters the selected row', async () => {
  await page.goto(`${base}/#/weekly`);
  const first = page.locator('#dst-table tbody tr').first();
  await first.click();
  assert.match(await first.innerText(), /taken/);
  await page.locator('#weekly-hide-taken').click();
  assert.equal(await first.isVisible(), false);
  await page.reload();
  await page.locator('#dst-table tbody tr').first().waitFor();
  assert.match(await page.locator('#dst-table tbody tr').first().innerText(), /taken/);
  await page.locator('#weekly-clear').click();
  assert.doesNotMatch(await page.locator('#dst-table tbody tr').first().innerText(), /taken/);
});
