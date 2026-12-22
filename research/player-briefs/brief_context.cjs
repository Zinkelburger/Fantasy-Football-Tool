// What a brief means AT THIS PICK, computed when the card is drawn and never
// stored: how the player compares with the other options at his position on
// the card, and how he fits the roster. Pure: (name, cardNames, rosterNames,
// board, briefs) -> [short facts]. No verdicts. Bye clashes and handcuffs are
// already on the card row (warnings, r.backup), so they are not repeated.
//   board:  {name: {pos, team}}      briefs: briefs_<season>.json byName
'use strict';
const MAX = 2, GAP = 0.03;   // a lead under three points is not a difference
const pct = x => `${Math.round(100 * x)}%`;
const last = n => n.replace(/\s+(?:Jr\.?|Sr\.?|II|III|IV|V)$/, '').split(' ').slice(1).join(' ') || n;
const METRICS = {
  RB: [['car', 'share of carries'], ['gl', 'share of carries inside the 5'], ['tgt', 'share of targets']],
  WR: [['tgt', 'target share'], ['snap', 'snap share']],
  TE: [['tgt', 'target share'], ['snap', 'snap share']],
  QB: [],
};

function briefContext(name, cardNames, rosterNames, board, briefs) {
  const me = board[name], b = briefs[name];
  if (!me || !b) return [];
  const out = [];
  const peers = cardNames.filter(n => n !== name && board[n] && board[n].pos === me.pos && briefs[n]);
  const up = peers.filter(n => !briefs[n].out);
  // 1. Availability against the others here: the one difference that decides.
  if (b.out && up.length) out.push(`${last(up[0])} is available at ${me.pos} on this card and he is not`);
  // 2. The first 2025 number on which he leads or trails every healthy peer.
  if (!b.out && b.cmp.games >= 4) {
    for (const [k, label] of METRICS[me.pos] || []) {
      const rated = up.filter(n => briefs[n].cmp[k] !== undefined && briefs[n].cmp.games >= 4);
      if (rated.length < 2 || b.cmp[k] === undefined) continue;
      const vals = rated.map(n => briefs[n].cmp[k]);
      const hi = Math.max(...vals), lo = Math.min(...vals);
      if (b.cmp[k] - hi >= GAP) { out.push(`Highest 2025 ${label} of the ${rated.length + 1} ${me.pos}s here with one (${pct(b.cmp[k])}, next ${pct(hi)})`); break; }
      if (lo - b.cmp[k] >= GAP) { out.push(`Lowest 2025 ${label} of the ${rated.length + 1} ${me.pos}s here with one (${pct(b.cmp[k])}, next ${pct(lo)})`); break; }
    }
  }
  // 3. Same offence as someone already on the roster (a shared job or a stack).
  const mates = rosterNames.filter(n => board[n] && me.team && me.team !== 'FA' && board[n].team === me.team);
  if (mates.length) out.push(`Same offence as your ${mates.map(n => `${last(n)} (${board[n].pos})`).join(' and ')}`);
  // 4. A teammate at his position is also on this card.
  const twin = peers.find(n => board[n].team === me.team);
  if (twin) out.push(`${last(twin)} from the same ${me.pos} room is on this card too`);
  return out.slice(0, MAX);
}
module.exports = { briefContext };
