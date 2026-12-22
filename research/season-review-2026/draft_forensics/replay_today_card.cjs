// Today's decision card at the owner's 2026 turns, shipped rules and with the
// backup-QB gate switched on in memory. Reads repo files only, writes nothing.
//   node research/season-review-2026/draft_forensics/replay_today_card.cjs
const path = require('node:path'), fs = require('node:fs');
const W = path.join(__dirname, '../../../webapp');
// The app.js of commit f1d2bbe: later ones have no waitCost and no wait points.
const appPath = 'webapp/app.js', pinned = new module.constructor(appPath);
pinned._compile(require('node:child_process').execFileSync('git', ['show', `f1d2bbe:${appPath}`],
  { cwd: __dirname, encoding: 'utf8', maxBuffer: 1 << 26 }), appPath);
const app = pinned.exports;
const J = p => JSON.parse(fs.readFileSync(p, 'utf8'));
const DRAFT = J(path.join(W, 'fixtures/draft_2026_picks.json')), B = J(path.join(W, 'fixtures/board_2026_std.json'));
const RULES = J(path.join(W, '../data/draft_rules.json'));
const settings = { teams: 12, rounds: 16, slot: 11, scoring: 'STD' };
const data = { players: B.players, gems: {}, prevSeason: B.prevSeason, contentHash: B.contentHash, rankSources: B.rankSources, format: 'STD' };
const stateAt = N => {
  const picks = DRAFT.picks.filter(p => p.overall < N).map(p => {
    const m = app.fuzzyMatchPlayer(p.player, B.players), bp = m && B.players.find(x => x.name === m);
    return { name: m || p.player, pos: bp ? bp.pos : p.pos };
  });
  return { picks, mine: picks.filter((_, i) => app.snakeTeamForPick(i + 1, 12) === 11) };
};
const gated = structuredClone(RULES);
gated.rules.find(r => r.id === 'no_backup_qb_first').enabled = true;
for (const p of DRAFT.picks.filter(p => app.snakeTeamForPick(p.overall, 12) === 11)) {
  const c = app.decisionCard(stateAt(p.overall), data, settings, RULES), g = app.decisionCard(stateAt(p.overall), data, settings, gated);
  const w = {}; for (const r of c.rows) if (r.waitPts !== null && r.waitPts !== undefined) w[r.pos] = `${r.name} ${r.waitPts}${r.waitBench ? ' bench' : ''}`;
  console.log(`\n${p.overall} took ${p.player} | card: ${c.top} (${c.topWhy}) | with backup-QB gate: ${g.top}`);
  console.log('   rows:', c.rows.map(r => `${r.n}.${r.name}(${r.pos})`).join(' '));
  console.log('   wait column:', JSON.stringify(w), '| runs:', c.runs.map(r => r.text).join('; ') || 'none', '|', c.openSlots && c.openSlots.text);
}
