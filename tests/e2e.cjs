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
  await page.locator('#player-tbody tr[data-name]').first().waitFor();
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
async function pickCount(n) { await page.waitForFunction(n => document.querySelector('#player-count').textContent.includes(`${n} picked`), n); }

test('all public views, research article and embedded draft load', async () => {
  const failures = [];
  page.on('response', r => { if (r.status() >= 400 && !r.url().includes('/api/claude/')) failures.push(r.url()); });
  for (const view of ['home', 'plan', 'weekly', 'board', 'blog', 'models', 'live']) {
    await page.goto(`${base}/#/${view}`);
    await page.locator(`#view-${view}`).waitFor();
    await page.waitForFunction(id => document.getElementById(id).innerText.trim().length > 30, `view-${view}`);
    assert.equal(await page.locator(`#view-${view} > .load-error`).count(), 0);
  }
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
    await page.locator('#scoring-format').selectOption(scoring);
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
  await page.reload();
  assert.equal(await page.locator('#scoring-format').inputValue(), 'PPR');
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
  assert.match(await page.locator('#board-outlook').innerText(), /At your pick 4/);
  const before = await page.locator('#board-outlook').innerText();
  await bridge({ picked_players: { site: 'espn', players: ['Jahmyr Gibbs', 'Bijan Robinson', 'Jonathan Taylor'] } });
  await pickCount(3);
  assert.notEqual(await page.locator('#board-outlook').innerText(), before);
  const midDraft = await page.evaluate(() => window.FF_DATA.formats.STD.slice(0, 60).map(p => p.name));
  await bridge({ picked_players: { site: 'espn', players: midDraft } });
  await pickCount(60);
  const beforeRoster = await page.locator('#board-outlook').innerText();
  await bridge({ roster_players: { site: 'espn', players: ['Jahmyr Gibbs', 'Bijan Robinson', 'Jonathan Taylor', 'Derrick Henry', 'Saquon Barkley'] } });
  await page.waitForFunction(text => document.querySelector('#board-outlook').innerText !== text, beforeRoster);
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
  await page.locator('#scoring-format').selectOption('PPR');
  assert.notEqual(await page.locator('#player-tbody tr[data-name]').first().getAttribute('data-name'), 'Josh Allen');
  await page.locator('#scoring-format').selectOption('STD');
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
  // Your running back's handcuff sits under him in the team panel, green
  // while he can still be had.
  const teamText = await page.locator('#team-list').innerText();
  // The checked-in rankings change independently of roster/backup behavior.
  // A listed backup can correctly be unranked in the selected scoring format.
  assert.match(teamText, /RB1\s+Jahmyr Gibbs[\s\S]*Backup\s+Isiah Pacheco\s+(?:#\d+|no ADP)\s+still available/i);
  assert.equal(await page.locator('#team-list .team-sub-avail').count(), 1);
  // ...and the Backups chip brings him up on the board, wherever he sits.
  await page.locator('#pos-filters button', { hasText: 'Backups' }).click();
  assert.deepEqual(await page.locator('#player-tbody tr[data-name]').evaluateAll(rows => rows.map(r => r.dataset.name)), ['Isiah Pacheco']);
  await page.locator('#pos-filters button', { hasText: 'All' }).click();
  await page.locator('#btn-ask').click();
  await page.waitForFunction(() => document.querySelector('#ai-status').textContent.startsWith('Answered by'));
  assert.match(await page.locator('#ai-output').innerText(), /Draft the best available RB/);
  // Ask AI comments on the decision card: the prompt is the card, the model
  // is told to stay on its players, and the answer is stamped.
  const prompt = request.messages[1].content;
  assert.match(prompt, /PPR/);
  assert.match(prompt, /Josh Allen/, 'roster as context');
  const cardNames = await page.locator('#decision-card tr[data-name]').evaluateAll(rows => rows.map(r => r.dataset.name));
  assert.ok(cardNames.length >= 10);
  for (const n of cardNames) assert.ok(prompt.includes(n), `card player ${n} in the prompt`);
  for (const text of ['DECISION CARD (pick 4)', 'Never name, suggest or rank any player who is not on the card',
    'I disagree with the card:', 'heading "Ranking"', 'Upside play']) {
    assert.ok(prompt.includes(text), text);
  }
  assert.doesNotMatch(prompt, /previous answer/);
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

test('on the clock the decision card is on screen, a check shows on selection, and a different pick is noted', async () => {
  await draft({ draftSlot: 3 });
  // Picks 1-2 by others: slot 3 is on the clock.
  const two = await page.evaluate(() => window.FF_DATA.formats.STD.slice(0, 2).map(p => p.name));
  await bridge({ picked_players: { site: 'espn', players: two } });
  await pickCount(2);
  const card = page.locator('#decision-card');
  assert.equal(await card.isVisible(), true);
  assert.match(await page.locator('#dc-title').innerText(), /^Pick 3 \(round 1\) — you're on the clock/);
  const top = await page.locator('#decision-card tr.dc-top').getAttribute('data-name');
  const rows = await page.locator('#decision-card tr[data-name]').evaluateAll(r => r.map(x => x.dataset.name));
  // A board row click shows the check strip for that player.
  const other = rows.find(n => n !== top);
  await search(other);
  await page.locator(`#player-tbody tr[data-name="${other}"] td.player-name`).click();
  assert.match(await page.locator('#dc-check-box').innerText(), new RegExp(`Check: ${other.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}`));
  assert.match(await page.locator('#dc-check-box').innerText(), /Card #\d+ of \d+/);
  await search('');
  // C focuses the card; 1 checks its first row.
  await page.locator('body').click({ position: { x: 5, y: 5 } });
  await page.keyboard.press('c');
  assert.equal(await page.evaluate(() => document.activeElement.id), 'decision-card');
  await page.keyboard.press('1');
  assert.match(await page.locator('#dc-check-box').innerText(), /The card's top recommendation/);
  // His pick lands and it is not the card's top: a neutral, dismissible note.
  await bridge({ picked_players: { site: 'espn', players: [...two, other] }, roster_players: { site: 'espn', players: [other] } });
  await pickCount(3);
  const alerts = page.locator('#draft-alerts');
  assert.match(await alerts.innerText(), new RegExp(`You took .*; the card had .* first`));
  await page.locator('[data-alert="div-dismiss"]').click();
  assert.doesNotMatch(await alerts.innerText(), /You took/);
  // The draft log downloads as JSON Lines with the card and the divergence in it.
  const [download] = await Promise.all([page.waitForEvent('download'), page.locator('#btn-export-log').click()]);
  assert.match(download.suggestedFilename(), /^ffda-draft-log-\d{4}-\d{4}-\d{2}-\d{2}\.jsonl$/);
  const events = fs.readFileSync(await download.path(), 'utf8').trim().split('\n').map(l => JSON.parse(l));
  const types = new Set(events.map(e => e.type));
  for (const t of ['draft_start', 'pick', 'card_shown', 'prepick_check', 'divergence']) assert.ok(types.has(t), t);
  assert.equal(events.find(e => e.type === 'card_shown').card.top, top);
});

test('Claude failure is visible and leaves board usable', async () => {
  await page.route('**/api/claude/status', r => r.fulfill({ json: { service: 'ffda-claude', ready: true, token: 'fixture' } }));
  await page.route('**/api/claude/chat', r => r.fulfill({ status: 503, json: { error: 'Service unavailable. Try again.' } }));
  // Ask AI comments on the decision card, which needs a draft slot.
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
  await page.locator('#player-tbody tr[data-name]').first().click();
  await page.locator('#note-body').waitFor();
  for (const view of ['board', 'team', 'players']) {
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

test('the setup card shows every gate with its evidence, and one click switches a gate', async () => {
  await draft({ draftSlot: 3 });
  const panel = page.locator('.setup-card .gate-panel');
  assert.match(await panel.innerText(), /^Inside the simulator, no draft rule could be told apart from taking the next player on your board/);
  assert.match(await panel.innerText(), /qb_by_round[\s\S]*every interval crosses zero/);
  assert.match(await panel.innerText(), /VERDICT\.md/);
  assert.equal(await page.locator('.setup-card [data-gate="qb_by_round"]').innerText(), 'Off');
  assert.equal(await page.locator('.setup-card [data-gate="fill_starting_slots"]').innerText(), 'On');
  await page.locator('.setup-card [data-gate="qb_by_round"]').click();
  assert.deepEqual(await stored('ruleOverrides'), { qb_by_round: true });
  assert.equal(await page.locator('.setup-card [data-gate="qb_by_round"]').innerText(), 'On');
  assert.match(await panel.innerText(), /your switch \(file: off\)/);
  await settings('draft');
  await page.locator('#settings-gates [data-gate="qb_by_round"]').click();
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
  await page.waitForFunction(t => document.querySelector('#dc-check-box').textContent.includes(`Check: ${t}`), target);
  assert.match(await page.locator('#dc-check-box').innerText(), /(vs this pick|against his FFC ADP)/);
});

test('an off-board pick of yours with no position asks for one and fills nothing until set', async () => {
  await draft({ draftSlot: 1 });
  await bridge({ picked_players: { site: 'espn', players: ['Some Kicker Guy'] }, roster_players: { site: 'espn', players: ['Some Kicker Guy'] } });
  await page.waitForFunction(() => document.querySelector('#draft-alerts').textContent.includes('Position unknown'));
  assert.match(await page.locator('#draft-alerts').innerText(), /Some Kicker Guy; the card counts no slot for him/);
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
  assert.match(await page.locator('#dc-title').innerText(), /^Pick 35 \(round 3\) — you're on the clock/);
  assert.match(await page.locator('#decision-card').innerText(), /players listed may already be gone/);
  assert.match(await page.locator('#decision-card').innerText(), /Pick number: from the draft room/);
});

test('screens: on a laptop "Looks right" is above the fold; at 390 px the card is not clipped', async () => {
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
  await context.close();
  context = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  page = await context.newPage();
  page.on('pageerror', e => errors.push(e.message));
  await page.route('**/api/claude/status', r => r.fulfill({ status: 404, body: '{}' }));
  await page.addInitScript(k => localStorage.setItem('ffda.blockAck', JSON.stringify(k)), blockAckKey());
  await draft({ draftSlot: 3 });
  const two = await page.evaluate(() => window.FF_DATA.formats.STD.slice(0, 2).map(p => p.name));
  await bridge({ picked_players: { site: 'espn', players: two } });
  await page.locator('#dc-mini-open').click();
  const box = await page.locator('#decision-card .dc-table').boundingBox();
  assert.ok(box && box.x >= 0 && box.x + box.width <= 390 + 1, `card table ${JSON.stringify(box)}`);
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
