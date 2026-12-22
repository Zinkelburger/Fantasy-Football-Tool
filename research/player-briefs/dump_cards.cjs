// The decision card at each of the owner's 16 turns in 2026, with every row,
// from the same fixtures as webapp/test_replay_2026.cjs. Writes
// inputs/cards_2026.json.
const fs = require('node:fs'), path = require('node:path');
const W = path.join(__dirname, '..', '..', 'webapp');
const app = require(path.join(W, 'app.js'));
const rd = p => JSON.parse(fs.readFileSync(p, 'utf8'));
const DRAFT = rd(path.join(W, 'fixtures/draft_2026_picks.json')), BOARD = rd(path.join(W, 'fixtures/board_2026_std.json'));
const RULES = rd(path.join(W, '..', 'data/draft_rules.json'));
const settings = { teams: DRAFT.teams, rounds: DRAFT.rounds, slot: DRAFT.slot, scoring: 'STD' };
const data = { players: BOARD.players, gems: {}, prevSeason: BOARD.prevSeason, contentHash: BOARD.contentHash, rankSources: BOARD.rankSources, format: 'STD' };
const name = p => app.fuzzyMatchPlayer(p.player, BOARD.players) || p.player;
const mineAt = n => app.snakeTeamForPick(n, settings.teams) === settings.slot;
const out = DRAFT.picks.filter(p => mineAt(p.overall)).map(t => {
  const picks = DRAFT.picks.filter(p => p.overall < t.overall).map(p => {
    const b = BOARD.players.find(x => x.name === name(p)); return { name: name(p), pos: b ? b.pos : p.pos }; });
  const mine = picks.filter((_, i) => mineAt(i + 1));
  const c = app.decisionCard({ picks, mine }, data, settings, RULES);
  return { pick: t.overall, took: name(t), roster: mine.map(m => m.name), card: c.rows.filter(r => !r.placeholder).map(r => r.name) };
});
fs.writeFileSync(path.join(__dirname, 'inputs/cards_2026.json'), JSON.stringify(out, null, 1) + '\n');
for (const t of out) console.log(t.pick, t.took, '|', t.card.join(', '));
