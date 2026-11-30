// Score the decision card's opponent model ("gone by #N" / "lasts to #N")
// on the owner's real 2026 draft: at every pick N, from the on-the-clock
// team's view, compare each card row's prediction with whether he was
// actually taken before that team's next pick. Prints the confusion counts
// for the ESPN-only model and the FFC/ESPN blend.
//   node webapp/score_opponent_model.cjs
const path = require('path'); const fs = require('fs');
const R = path.join(__dirname, '..');
const app = require(path.join(R, 'webapp/app.js'));
const DRAFT = require(path.join(R, 'webapp/fixtures/draft_2026_picks.json'));
const BOARD = require(path.join(R, 'webapp/fixtures/board_2026_std.json'));
const RULES = JSON.parse(fs.readFileSync(path.join(R, 'data/draft_rules.json')));
const players = BOARD.players;
const names = DRAFT.picks.map(p => { const m = app.fuzzyMatchPlayer(p.player, players); const bp = m && players.find(x => x.name === m); return { name: m || p.player, pos: bp ? bp.pos : p.pos }; });
function score(src, onlySlot) {
  const rules = JSON.parse(JSON.stringify(RULES)); rules.card.bots.rankSource = src;
  const c = { lastWrong: 0, goneWrong: 0, lastRight: 0, goneRight: 0, turns: 0 };
  for (let N = 1; N <= 191; N++) {
    const slot = app.snakeTeamForPick(N, 12);
    if (onlySlot && slot !== onlySlot) continue;
    const follow = app.nextPickForTeam(slot, 12, N);
    if (follow > 192) continue;
    const picks = names.slice(0, N - 1);
    const mine = picks.filter((p, i) => app.snakeTeamForPick(i + 1, 12) === slot);
    const card = app.decisionCard({ picks, mine }, { players, gems: {}, format: 'STD', rankSources: {} }, { teams: 12, rounds: 16, slot, scoring: 'STD' }, rules);
    if (card.problem || !card.onClock) continue;
    c.turns++;
    const between = new Set(names.slice(N, follow - 1).map(p => p.name));
    for (const r of card.rows) {
      if (r.placeholder || r.name === names[N - 1].name || r.lasts.last) continue;
      const actuallyGone = between.has(r.name);
      if (r.lasts.gone) actuallyGone ? c.goneRight++ : c.goneWrong++;
      else actuallyGone ? c.lastWrong++ : c.lastRight++;
    }
  }
  const n = c.lastWrong + c.goneWrong + c.lastRight + c.goneRight;
  return Object.assign(c, { n, wrong: c.lastWrong + c.goneWrong, rate: ((c.lastWrong + c.goneWrong) / n * 100).toFixed(1) + '%' });
}
for (const scope of [null, 11]) for (const src of ['espn', 'blend']) console.log(scope ? 'owner slot 11' : 'all 12 teams', src, JSON.stringify(score(src, scope)));
