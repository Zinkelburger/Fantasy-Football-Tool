// Score the pick simulation (predictDraft) on the 2026 draft: at every pick N,
// from the on-the-clock team's view, simulate to that team's next pick and
// compare "gone" or "still there" for each card row with what happened.
// Prints the confusion counts for the ESPN-only order and the FFC/ESPN blend.
// The simulation fills the preview before your pick and the Draft Board; the
// chance a player is gone comes from pGone instead (research/draft_scarcity).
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
    const taken = new Set(picks.map(p => p.name));
    const counts = Array.from({ length: 12 }, () => ({}));
    picks.forEach((p, i) => { const t = counts[app.snakeTeamForPick(i + 1, 12) - 1]; t[p.pos] = (t[p.pos] || 0) + 1; });
    const price = p => (typeof p.price === 'number' && p.price > 0 ? p.price : app.UNPRICED_AT);
    const rank = app.botRankFn(src, price);
    const pool = players.filter(p => !taken.has(p.name))
      .sort((a, b) => rank(a) - rank(b) || price(a) - price(b) || (a.name < b.name ? -1 : 1));
    const simGone = new Set(app.predictDraft(pool, counts, N + 1, follow - 1, 12, 16, rules.card.bots.algo).map(x => x.name));
    const between = new Set(names.slice(N, follow - 1).map(p => p.name));
    for (const r of card.rows) {
      if (r.placeholder || r.name === names[N - 1].name) continue;
      const actuallyGone = between.has(r.name);
      if (simGone.has(r.name)) actuallyGone ? c.goneRight++ : c.goneWrong++;
      else actuallyGone ? c.lastWrong++ : c.lastRight++;
    }
  }
  const n = c.lastWrong + c.goneWrong + c.lastRight + c.goneRight;
  return Object.assign(c, { n, wrong: c.lastWrong + c.goneWrong, rate: ((c.lastWrong + c.goneWrong) / n * 100).toFixed(1) + '%' });
}
for (const scope of [null, 11]) for (const src of ['espn', 'blend']) console.log(scope ? 'owner slot 11' : 'all 12 teams', src, JSON.stringify(score(src, scope)));
