#!/usr/bin/env node
// Print the per-pick audit table from an exported draft log, so next year's
// post-mortem is one command:
//
//   node webapp/read_draft_log.cjs ffda-draft-log-2026-09-06.jsonl
//   node webapp/read_draft_log.cjs log.jsonl --card 86     # the full card shown at pick 86
//
// Reads the JSON Lines the dashboard's "Export draft log" writes (schema
// ffda-draft-log/1). Nothing is fetched; nothing is written.
'use strict';
const fs = require('node:fs');
const app = require('./app.js');

function main(argv) {
  const file = argv[2];
  if (!file || file === '-h' || file === '--help') {
    console.log('usage: node webapp/read_draft_log.cjs <log.jsonl> [--card <pick>]');
    return file ? 0 : 2;
  }
  const events = app.parseJsonl(fs.readFileSync(file, 'utf8'));
  const start = events.find(e => e.type === 'draft_start');
  const cardAt = argv.indexOf('--card');
  if (cardAt > 0) {
    const pick = Number(argv[cardAt + 1]);
    const shown = events.filter(e => e.type === 'card_shown' && e.card && e.card.pick === pick);
    if (!shown.length) { console.log(`No card logged at pick ${pick}.`); return 1; }
    const c = shown[shown.length - 1].card;
    console.log(`Card at pick ${c.pick} (round ${c.round}), rules ${c.rulesVersion}: top ${c.top} — ${c.topWhy}`);
    for (const r of c.rows) {
      console.log(`${String(r.n).padStart(3)}. ${r.name} ${r.pos}${r.team ? ' ' + r.team : ''} · ${r.priceText} · ${r.vs}` +
        (r.score !== undefined ? ` · score ${r.score ?? '—'}` : ''));
      // Logs from before 2026-11-30 carry `conflicts` (marks); newer ones `warnings` (facts).
      const facts = r.warnings || r.conflicts || [];
      if (facts.length) console.log(`      ${r.warnings ? 'Facts' : 'Conflicts'}: ${facts.join(' · ')}`);
      if (r.reason) console.log(`      ${r.reason}`);
    }
    return 0;
  }
  if (start) {
    const s = start.settings || {};
    console.log(`Draft ${start.draft} · season ${start.season} · ${s.numTeams} teams, ${s.numRounds} rounds, slot ${s.draftSlot || 'auto'}, ${s.scoringFormat}`);
    console.log(`Data ${start.contentHash || 'unknown'} (inputs as of ${start.generatedAt || '?'}) · rules ${start.rulesVersion || 'none'}`);
  }
  const picks = events.filter(e => e.type === 'pick').length;
  console.log(`${events.length} events · ${picks} picks · ${events.filter(e => e.type === 'ask_ai').length} AI answers · ` +
    `${events.filter(e => e.type === 'prepick_check').length} pre-pick checks\n`);
  const rows = app.auditRows(events);
  const w = (s, n) => String(s == null ? '—' : s).slice(0, n).padEnd(n);
  console.log(`${w('pick', 5)} ${w('card top', 24)} ${w('took', 24)} ${w('#', 3)} ${w('AI', 3)} warnings on what he took`);
  for (const r of rows) {
    const same = r.cardTop && r.took && r.cardTop === r.took;
    console.log(`${w(r.pick, 5)} ${w(r.cardTop, 24)} ${w(r.took, 24)} ${w(same ? 1 : r.cardRank, 3)} ${w(r.askAi || '', 3)} ${r.warnings.join(' · ')}`);
  }
  const changes = events.filter(e => e.type === 'settings_change');
  if (changes.length) {
    console.log('\nSetting changes:');
    for (const e of changes) console.log(`  after ${e.seq}: ${Object.entries(e.changed).map(([k, v]) => `${k} ${v.from} -> ${v.to}`).join(', ')}`);
  }
  return 0;
}

if (require.main === module) process.exitCode = main(process.argv);
module.exports = { main };
