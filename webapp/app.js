/* Fantasy Football Draft Tool — static web app.
 * Port of the Go/Fyne desktop app. All state lives in this browser's
 * localStorage; draft picks arrive from the chrome extension via
 * window.postMessage (see chrome-extension/bridge.js).
 */
'use strict';

/* ========================= pure helpers ========================= */

// Mirrors go/loader.go nameCleaner: strip Jr./Sr./II/III/IV/V suffixes.
const SUFFIX_RE = /\s+(?:Jr\.|Sr\.|II|III|IV|V)$/;

function cleanName(name) {
  return name.trim().replace(SUFFIX_RE, '').trim();
}

// One spelling for comparing names from any source (ESPN, Sleeper, FFC,
// the board): accents stripped, case folded, periods and apostrophes
// (straight and curly) dropped, hyphens as spaces, spaced initials joined
// ("D. J." = "DJ"), a trailing Jr./Sr./II-V dropped. "D.J. Moore",
// "DJ Moore" and "D J Moore" are one name; so are "JaMarr" and "Ja'Marr".
function normName(name) {
  let s = String(name == null ? '' : name).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  s = s.replace(/[.'’‘`´]/g, ' ').replace(/[-‐‑–—]/g, ' ');
  const words = s.split(/\s+/).filter(Boolean);
  // Spaced initials glue together: "d j moore" -> "dj moore".
  const out = [];
  for (const w of words) {
    const prev = out[out.length - 1];
    if (w.length === 1 && prev && /^[a-z]+$/.test(prev) && prev.length <= 2 && out.length === 1 && words.length > 2) out[0] += w;
    else out.push(w);
  }
  while (out.length > 1 && /^(jr|sr|ii|iii|iv|v)$/.test(out[out.length - 1])) out.pop();
  return out.join(' ');
}
// The same name with every space removed: "ja marr chase" = "jamarr chase"
// = "ja'marr chase", "smith njigba" = "smith-njigba".
const nameKey = name => normName(name).replace(/\s+/g, '');
const NAME_INDEX = new WeakMap();
function nameIndex(players) {
  let idx = NAME_INDEX.get(players);
  if (!idx) {
    idx = new Map();
    for (const p of players) {
      const k = nameKey(p.name);
      if (!idx.has(k)) idx.set(k, []);
      idx.get(k).push(p.name);
    }
    NAME_INDEX.set(players, idx);
  }
  return idx;
}

// Feed name -> board name: exact, then the same name under any spelling
// (nameKey) when exactly one board player has it, then the old
// substring / two-word overlap on normalised words. null = no board player.
function fuzzyMatchPlayer(inputName, allPlayers) {
  const raw = String(inputName == null ? '' : inputName).trim();
  if (!raw) return null;
  for (const p of allPlayers) if (p.name === raw) return p.name;
  const hits = nameIndex(allPlayers).get(nameKey(raw));
  if (hits && hits.length === 1) return hits[0];
  if (hits && hits.length > 1) return null;     // two board players share it: ask, never guess
  const inputN = normName(raw);
  if (!inputN) return null;
  for (const p of allPlayers) {
    const playerN = normName(p.name);
    if (playerN.length > 5 && inputN.length > 5 && (inputN.includes(playerN) || playerN.includes(inputN))) return p.name;
  }
  const inputWords = inputN.split(' ');
  for (const p of allPlayers) {
    const playerWords = normName(p.name).split(' ');
    let matchCount = 0;
    for (const iw of inputWords) if (playerWords.includes(iw)) matchCount++;
    if (matchCount >= 2 && matchCount >= Math.floor(inputWords.length / 2)) return p.name;
  }
  return null;
}
// The board players a name that matched none is most likely to be, best
// first: same surname, then shared first letters, then edit distance.
function nameCandidates(inputName, allPlayers, n = 3) {
  const iw = normName(inputName).split(' ');
  const last = iw[iw.length - 1] || '';
  const first = iw[0] || '';
  const dist = (a, b) => {
    const m = a.length, k = b.length;
    const d = Array.from({ length: m + 1 }, (_, i) => [i, ...new Array(k).fill(0)]);
    for (let j = 1; j <= k; j++) d[0][j] = j;
    for (let i = 1; i <= m; i++) for (let j = 1; j <= k; j++) d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    return d[m][k];
  };
  return allPlayers.map(p => {
    const pw = normName(p.name).split(' ');
    const pl = pw[pw.length - 1] || '';
    let score = dist(nameKey(inputName), nameKey(p.name));
    if (pl === last) score -= 6;
    if (pw[0] && first && pw[0][0] === first[0]) score -= 1;
    return { name: p.name, score, sameLast: pl === last };
  }).filter(x => x.sameLast || x.score <= 3).sort((a, b) => a.score - b.score || (a.name < b.name ? -1 : 1)).slice(0, n).map(x => x.name);
}


// The final "Ranking" list of an answer, as plain names-with-clauses, so the
// next question can carry it forward. Takes the last numbered block in the
// text (the walkthrough may be numbered too; the ranking comes last).
function parseRanking(answer) {
  let block = [];
  let last = [];
  for (const line of String(answer || '').split('\n')) {
    const m = line.match(/^\s*(\d+)[.)]\s+(.+?)\s*$/);
    if (m) { block.push(m[2].replace(/\*\*/g, '').replace(/`/g, '')); continue; }
    if (line.trim() === '') continue;
    if (block.length) last = block;
    block = [];
  }
  if (block.length) last = block;
  return last.slice(0, 15);
}

// Prompts saved by an earlier version of this page: the defaults used to be
// written into settings on every save, so a user who never touched the
// prompt box still carries the old text. Those exact strings upgrade to the
// current defaults; anything the user actually wrote is left alone.
const LEGACY_DEFAULT_PROMPTS = {
  systemPrompt: [
    'You are a fantasy football expert. Give a summary of who to draft and why.',
  ],
  userPrompt: [
    'Output the top several players you think could help me the most along with an ' +
    'explanation, considering their value, upside, and drawbacks. Look for high upside players ' +
    'with good matchups. Give me a short list at the end like 1. 2. 3. 4. I NEED THE LIST AT THE END!!!!',
  ],
};
function upgradeLegacyPrompts(settings, defaults) {
  for (const key of Object.keys(LEGACY_DEFAULT_PROMPTS)) {
    if (LEGACY_DEFAULT_PROMPTS[key].includes(settings[key])) settings[key] = defaults[key];
  }
  return settings;
}

// Sleeper sends AVAILABLE players; picked = all - available (go/http_server.go
// handleAvailablePlayers), but match scraped names fuzzily instead of exactly.
function computePickedFromAvailable(availableNames, allPlayers) {
  const availableSet = new Set();
  for (const raw of availableNames) {
    const match = fuzzyMatchPlayer(raw, allPlayers);
    if (match) availableSet.add(match);
  }
  return allPlayers.filter(p => !availableSet.has(p.name)).map(p => p.name);
}

// Split one CSV line, honoring double-quoted cells ("Smith, John").
function splitCsvLine(line) {
  const cells = [];
  let cur = '';
  let inQuotes = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (inQuotes) {
      if (ch === '"' && line[i + 1] === '"') { cur += '"'; i++; }
      else if (ch === '"') inQuotes = false;
      else cur += ch;
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ',') {
      cells.push(cur);
      cur = '';
    } else {
      cur += ch;
    }
  }
  cells.push(cur);
  return cells;
}

function csvCell(v) {
  const s = String(v == null ? '' : v);
  return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
}

// Forgiving rankings parser for user-supplied files. Accepts:
//  - a CSV with a header naming a Player (or Name) column, Rank column optional;
//  - headerless "rank,name" rows;
//  - a plain list of names, optionally numbered like "12. Justin Jefferson"
//    (the number is the rank; otherwise the line's position is).
function parseRankingsText(text) {
  const lines = text.split(/\r?\n/).map(l => l.trim()).filter(Boolean);
  const entries = [];
  if (!lines.length) return entries;

  let start = 0;
  const header = splitCsvLine(lines[0]).map(c => c.trim().toLowerCase());
  let nameCol = header.indexOf('player');
  if (nameCol < 0) nameCol = header.indexOf('name');
  const rankCol = nameCol >= 0 ? header.indexOf('rank') : -1;
  if (nameCol >= 0) start = 1;

  for (let i = start; i < lines.length; i++) {
    const cells = splitCsvLine(lines[i]).map(c => c.trim());
    let name = '';
    let rank = NaN;
    if (nameCol >= 0) {
      name = cells[nameCol] || '';
      if (rankCol >= 0) rank = parseFloat(cells[rankCol]);
    } else if (cells.length >= 2 && /^\d+(\.\d+)?$/.test(cells[0])) {
      rank = parseFloat(cells[0]);
      name = cells[1];
    } else {
      const m = /^(\d+)[.)]\s+(.+)$/.exec(lines[i]);
      if (m) { rank = parseFloat(m[1]); name = m[2].trim(); }
      else name = cells[0];
    }
    if (!name) continue;
    entries.push({ rank: isFinite(rank) ? rank : entries.length + 1, name });
  }
  return entries;
}

// The exported sheet re-numbers Rank 1..N in board order, so "reorder the rows
// in Excel and re-import" works without fixing numbers by hand.
function buildRankingsCsv(playersInOrder) {
  const out = ['Rank,Player,Team,Bye,POS,ESPN_Rank,Sleeper_Rank'];
  playersInOrder.forEach((p, i) => {
    out.push([i + 1, p.name, p.team, p.bye, p.pos, p.espn, p.sleeper].map(csvCell).join(','));
  });
  return out.join('\n') + '\n';
}

const POSITION_ORDER = { QB: 1, RB: 2, WR: 3, TE: 4, K: 5, DST: 6, DEF: 6 };

function groupByPosition(players) {
  const sorted = players.slice().sort((a, b) => {
    const pa = POSITION_ORDER[a.pos] || 9;
    const pb = POSITION_ORDER[b.pos] || 9;
    if (pa !== pb) return pa - pb;
    return (a.rankNum || 9999) - (b.rankNum || 9999);
  });
  const groups = [];
  let current = null;
  for (const p of sorted) {
    if (!current || current.pos !== p.pos) {
      current = { pos: p.pos, players: [] };
      groups.push(current);
    }
    current.players.push(p);
  }
  return groups;
}

function normPos(pos) { return pos === 'DEF' ? 'DST' : pos; }

// Typical single-QB lineup: these are the starting slots a roster must fill
// (FLEX on top of them). Used for the team-panel "still need" line, the draft
// board needs chips, and the pick predictor.
const STARTER_SLOTS = { QB: 1, RB: 2, WR: 2, TE: 1, K: 1, DST: 1 };
// How many of a position a team will draft at most (predictor only).
const ROSTER_CAPS = { QB: 2, RB: 6, WR: 6, TE: 2, K: 1, DST: 1 };
// A team that reaches this round with ZERO players at a position is in real
// none yet — the needs lines show it in bold (a fact: no RB by round 4).
const BADLY_NEEDED_BY_ROUND = { QB: 10, RB: 4, WR: 4, TE: 12 };
// Draft-board header order: roughly how much of a draft the position decides,
// so the lines you actually read sit nearest the team name. K/DST aren't on
// the bundled board but can arrive from the extension's pick feed.
const BOARD_POS_ORDER = ['RB', 'WR', 'QB', 'TE', 'DST', 'K'];

// The price a player with no price from any source is treated as having.
const UNPRICED_AT = 250;
// One flex on top of the fixed starters, RB/WR in this league (simfl config).
const FLEX_POSITIONS = ['RB', 'WR'];

/* ---------- snake draft math (1-based picks, teams 1..T) ---------- */
function snakeTeamForPick(pick, teams) {
  const round = Math.ceil(pick / teams);
  const idx = (pick - 1) % teams;
  return round % 2 === 1 ? idx + 1 : teams - idx;
}

// Who owns overall pick n: the per-pick owner list when one is known
// (data/draft_league.json `pick_owners` mapped to slots, the room's own
// "you're on the clock"), else the straight snake. owners[n-1] = slot 1..T,
// or 0 for a pick known to be someone else's.
const KEPT_PICK = -1;    // in an owners list: a later pick already spent on a keeper, so nobody's turn
function teamForPick(n, teams, owners) {
  if (owners && n >= 1 && n <= owners.length && owners[n - 1] != null) return owners[n - 1];
  return snakeTeamForPick(n, teams);
}

function nextPickForTeam(team, teams, picksMade, owners = null) {
  if (!(team >= 1 && team <= teams)) return null;
  const limit = owners ? Math.max(owners.length, picksMade + teams * 2) + teams * 2 : Infinity;
  for (let n = picksMade + 1; n <= limit; n++) {
    if (teamForPick(n, teams, owners) === team) return n;
  }
  return null;
}

// The per-pick owner list for a draft: from the league file's pick_owners
// (team ids, one per overall pick) mapped to round-1 slots via pick_order,
// else null (straight snake). Returns {owners, source}.
function pickOwners(league, teams, rounds) {
  const L = league || {};
  if (Array.isArray(L.pick_owners) && Array.isArray(L.pick_order) && L.pick_owners.length === teams * rounds) {
    const slotOf = new Map(L.pick_order.map((id, i) => [id, i + 1]));
    if (L.pick_owners.every(id => slotOf.has(id))) {
      return { owners: L.pick_owners.map(id => slotOf.get(id)), source: 'league pick list' };
    }
  }
  return { owners: null, source: 'straight snake from the round-1 order (no traded picks known)' };
}

// The shared draft-sense rule: would a team with `have` players at `pos`
// reasonably draft that position in `round`? No hoarding QBs/TEs early, no
// early K/DST, positional caps, and when a mustFill set is given only those
// positions (missing starters) qualify.
function wouldDraft(pos, have, round, rounds, mustFillSet) {
  if (have >= (ROSTER_CAPS[pos] || 6)) return false;
  const roundsLeft = rounds - round;
  if ((pos === 'K' || pos === 'DST') && roundsLeft > 2) return false;
  if (pos === 'QB' && have >= 1 && round < 10) return false;
  if (pos === 'TE' && have >= 1 && round < 12) return false;
  if (mustFillSet && !mustFillSet.has(pos)) return false;
  return true;
}

// Deterministic autopick — simulates picks with plain rules, no AI: each
// team takes the best available in the order given (the caller decides the
// preference order, e.g. the draft site's own rankings). algo 'need'
// (default) filters through wouldDraft(); 'ba' is pure best available —
// strictly the next name in the order, needs ignored. Positions the pool
// doesn't carry (the bundled board has no K/DST) are simply never required.
//
// available: [{name, pos, team}] in preference order (team = NFL team, kept
// only so the board can label the cell). teamCounts: per-team {POS: n}, index
// team-1. Returns [{pick, round, team, name, pos, nfl}] — here `team` is the
// drafting slot 1..T and `nfl` is the player's NFL team.
function predictDraft(available, teamCounts, startPick, endPick, teams, rounds, algo, owners = null) {
  const avail = available.map(p => ({ name: p.name, pos: normPos(p.pos), nfl: p.team }));
  const counts = teamCounts.map(c => Object.assign({}, c));
  const poolPos = new Set(avail.map(p => p.pos));
  const out = [];
  for (let n = startPick; n <= endPick && avail.length; n++) {
    const team = teamForPick(n, teams, owners);
    if (team === KEPT_PICK) continue;
    // A pick known to be someone else's but not whose (0): a team with no
    // known roster.
    const c = team >= 1 && team <= teams ? (counts[team - 1] || (counts[team - 1] = {})) : {};
    const round = Math.ceil(n / teams);

    let i = 0;
    if (algo !== 'ba') {
      const gaps = new Set();
      let gapCount = 0;
      for (const pos of Object.keys(STARTER_SLOTS)) {
        if (!poolPos.has(pos)) continue;
        const gap = STARTER_SLOTS[pos] - (c[pos] || 0);
        if (gap > 0) { gaps.add(pos); gapCount += gap; }
      }
      const mustFill = gapCount > rounds - round ? gaps : null;

      i = avail.findIndex(p => wouldDraft(p.pos, c[p.pos] || 0, round, rounds, mustFill));
      if (i < 0) i = 0; // every rule blocked -> pure best available
    }
    const p = avail.splice(i, 1)[0];
    c[p.pos] = (c[p.pos] || 0) + 1;
    out.push({ pick: n, round, team, name: p.name, pos: p.pos, nfl: p.nfl });
  }
  return out;
}

/* ---------- what is left at each position ----------
   Ported from research/draft_scarcity/reference.cjs; SPEC.md there gives the
   wording and the evidence, fixtures/left_vectors.json pins the numbers.
   Facts beside the list, never an order. */
const LEFT_POSITIONS = ['RB', 'WR', 'QB', 'TE'];         // the order they are shown in
const GONE_SPREAD = { c: 2.0, d: 0.25 };                 // how far picks stray from ADP
const GONE_RECAL = { a: -0.561, b: 0.922, rbwr: 0.941 }; // fitted on the league's 2020 and 2022-25 drafts

// F = my next pick after pick N, H = my first later pick with at least half a
// round of opponents before it (F when there is none). owner(n) -> slot.
function horizons(N, slot, T, rounds, owner = n => snakeTeamForPick(n, T)) {
  let F = null, kF = 0, H = null, kH = 0, k = 0;
  for (let n = N + 1; n <= T * rounds; n++) {
    if (owner(n) !== slot) { k++; continue; }
    if (F === null) { F = n; kF = k; }
    if (k >= T / 2) { H = n; kH = k; break; }
  }
  if (H === null) { H = F; kH = kF; }
  return { F, kF, H, kH };
}

// Normal upper tail: a series for the body, a continued fraction for the tail.
function upperTail(z) {
  if (z < 0) return 1 - upperTail(-z);
  if (z < 3) {
    let term = z, sum = z;
    for (let i = 1; i < 200; i++) { term *= z * z / (2 * i + 1); sum += term; if (term < 1e-17 * sum) break; }
    return 0.5 - sum * Math.exp(-z * z / 2) / Math.sqrt(2 * Math.PI);
  }
  let f = 0;
  for (let i = 120; i > 0; i--) f = i / (z + f);
  return Math.exp(-z * z / 2) / Math.sqrt(2 * Math.PI) / (z + f);
}

function pGoneRaw(price, N, end) {
  const sd = Math.max(0.5, GONE_SPREAD.c + GONE_SPREAD.d * Math.min(price, UNPRICED_AT));
  const there = n => upperTail((n - 0.5 - price) / sd);
  const now = there(N);
  return now < 1e-300 ? 1 : Math.min(1, Math.max(0, 1 - there(end) / now));
}

// The chance a player still there at pick N is gone by pick `end`.
function pGone(pos, price, N, end) {
  if (end <= N + 1) return 0;
  const p = Math.min(0.995, Math.max(0.005, pGoneRaw(price, N, end)));
  const z = GONE_RECAL.a + GONE_RECAL.b * Math.log(p / (1 - p)) + (pos === 'RB' || pos === 'WR' ? GONE_RECAL.rbwr : 0);
  return 1 / (1 + Math.exp(-z));
}

// "15% by #86, 65% by #107", or "about 65% by #107" when one pick is all
// there is to say. left = {pick, next, later} (scarcityFacts).
function goneText(row, left) {
  if (row.goneLater === null || row.goneLater === undefined) return '';
  return left.pair && left.next > left.pick + 1
    ? `${pctShort(row.goneNext)} by #${left.next}, ${pctShort(row.goneLater)} by #${left.later}`
    : `${pctText(row.goneLater)} by #${left.later}`;
}

// The first player whose own chance of still being there is at least even, or
// null. Not research/draft_scarcity's rule: that one names the first player
// for whom "he, or someone ahead of him, is there" is an even bet, and in 25
// of 60 cells of the 2026 draft he was himself more likely gone than not.
function likelyLeft(rows, N, end, pos) {
  const r = rows.find(x => pGone(pos, x.room, N, end) <= 0.5);
  return r ? r.name : null;
}

// How many players at each position count as the top tier: teams x starters,
// plus each flex slot's share (split between its RB and WR; all to QB if a QB
// may fill it).
function starterGrade(T, starters, flexSlots) {
  const g = { QB: 0, RB: 0, WR: 0, TE: 0 };
  for (const p of Object.keys(g)) g[p] = T * (starters[p] || 0);
  for (const f of flexSlots) {
    const rbwr = f.filter(p => p === 'RB' || p === 'WR');
    const to = f.includes('QB') ? ['QB'] : rbwr.length ? rbwr : f;
    for (const p of to) g[p] += T / to.length;
  }
  for (const p of Object.keys(g)) g[p] = Math.round(g[p]);
  return g;
}

// players: everyone with a board ADP, {name, pos, team, board, room, order?}.
// `board` (ADP) sets tiers and lead backs; `order` (your ranks) who is next up.
function scarcityFacts(players, taken, N, slot, { T, rounds, starters, flexSlots, owner }) {
  const h = horizons(N, slot, T, rounds, owner);
  const by = key => (a, b) => key(a) - key(b) || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0);
  const grade = starterGrade(T, starters, flexSlots);
  const out = { pick: N, next: h.F, later: h.H, pair: h.F !== null && h.F !== h.H, positions: {} };
  for (const pos of ['QB', 'RB', 'WR', 'TE']) {
    const all = players.filter(p => p.pos === pos).sort(by(p => p.board));
    const tier2Size = grade[pos] + T * (starters[pos] || 0);
    const top = new Set(all.slice(0, grade[pos]).map(p => p.name));
    const second = new Set(all.slice(grade[pos], tier2Size).map(p => p.name));
    const teams = new Set(), lead = new Set();
    if (pos === 'RB') for (const p of all) if (p.team && !teams.has(p.team)) { teams.add(p.team); lead.add(p.name); }
    const left = all.filter(p => !taken.has(p.name)).sort(by(p => (p.order === undefined ? p.board : p.order)));
    const count = set => {
      const those = left.filter(p => set.has(p.name));
      return { now: those.length, later: h.H === null ? null : those.reduce((n, p) => n + 1 - pGone(pos, p.room, N, h.H), 0) };
    };
    const best = left[0] || null;
    out.positions[pos] = {
      best: best && best.name, bestAdp: best && best.board,
      goneByNext: best && h.F !== null ? pGone(pos, best.room, N, h.F) : null,
      goneByLater: best && h.H !== null ? pGone(pos, best.room, N, h.H) : null,
      likelyLater: h.H === null ? null : likelyLeft(left, N, h.H, pos),
      gradeSize: grade[pos], grade: count(top), tier2Size, tier2: count(second), lead: pos === 'RB' ? count(lead) : null,
    };
  }
  return out;
}

// Words for a chance: nearest 5, never a decimal.
function pctText(p) {
  const n = 5 * Math.round(p * 20);
  return n >= 95 ? '95% or more' : n <= 5 ? '5% or less' : `about ${n}%`;
}
// The same in a table cell: 55%, 95%+, ≤5%.
function pctShort(p) {
  const n = 5 * Math.round(p * 20);
  return n >= 95 ? '95%+' : n <= 5 ? '≤5%' : `${n}%`;
}

const TIER_WORD = { QB: 'quarterbacks', RB: 'backs', WR: 'receivers', TE: 'tight ends' };
// One position's counts in words, a line each: the top tier (and the next one
// once it is empty), then lead backs. share = how much of that line's own
// group is expected to go by the later pick.
function tierLeft(pos, f, later) {
  const about = c => (!c.now ? 'none left' : later === null ? String(c.now) : `${c.now} → about ${Math.round(c.later)}`);
  const skipped = (f.notCounted || []).length ? ` Not counted: ${f.notCounted.map(n => `${n}, out`).join('; ')}.` : '';
  const line = (label, c, what) => {
    const share = !c.now ? 1 : later === null ? 0 : 1 - c.later / c.now;   // none left: all of it has gone
    return { label, count: about(c), share, title: what + (!c.now ? ' All of them have gone, the darkest shade.' : later === null ? '' :
      ` About ${5 * Math.round(share * 20)}% of them are expected to be gone by #${later}; the darker the line, the larger that share.`) + skipped };
  };
  const tier = (label, c) => line(label, c, `${c.now || 'None'} of the ${label} ${TIER_WORD[pos]} by ADP ${c.now === 1 ? 'is' : 'are'} left.`);
  const lines = [tier(`top ${f.gradeSize}`, f.grade)];
  if (!f.grade.now && f.tier2.now) lines.push(tier(`${f.gradeSize + 1}-${f.tier2Size}`, f.tier2));
  if (f.lead && f.lead.now) {
    lines.push(line('lead backs', f.lead, `${f.lead.now} lead back${f.lead.now === 1 ? ' is' : 's are'} left: the first back by ADP on each NFL team.`));
  }
  return lines;
}

/* ---------- lineup ---------- */
// Your players in the league's starting slots, cheapest first, and the bench.
function lineupRows(players, starters, flexSlots, price) {
  const left = players.slice().sort((a, b) => price(a) - price(b) || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
  const take = ok => { const i = left.findIndex(ok); return i < 0 ? null : left.splice(i, 1)[0]; };
  const rows = [];
  const fill = (slot, n, ok) => { for (let i = 0; i < (n || 0); i++) rows.push({ slot, player: take(ok) }); };
  for (const pos of ['QB', 'RB', 'WR', 'TE']) fill(pos, starters[pos], p => p.pos === pos);
  fill('FLEX', flexSlots, p => FLEX_POSITIONS.includes(p.pos));
  for (const pos of ['DST', 'K']) fill(pos, starters[pos], p => p.pos === pos);
  return { rows, bench: left };
}

// A followed draft of another size than your settings: what differs, or null.
function setupMismatch(info, settings) {
  if (!info || info.via !== 'api' || info.format === 'auction') return null;
  if (info.teams === settings.numTeams && info.rounds === settings.numRounds) return null;
  return { teams: info.teams, rounds: info.rounds,
    text: `The draft you follow has ${info.teams} teams and ${info.rounds} rounds; this tool is set to ${settings.numTeams} and ${settings.numRounds}, ` +
      'so its turns, chances and counts are wrong.' };
}

// Everything a source has to say about its picks: what this tool does not
// support, what looks wrong, and the pasted lines it could not read.
function sourceNotes({ unsupported = [], problems = [], unread = [] }) {
  return [...unsupported, ...problems, ...unread.map(u => `Line ${u.line}: ${u.why} (${u.text})`)];
}

function escapeHtml(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

/* Why a board row is tinted, in words: the tint alone was colour-only
   information that also vanished when the row was selected. */
function rowTags({ handcuffFor = null, goneAt = null } = {}) {
  const tags = [];
  if (handcuffFor) {
    const parts = String(handcuffFor).trim().split(/\s+/);
    const surname = parts.length > 1 ? parts.slice(1).join(' ') : parts[0];
    tags.push({ cls: 'tag-cuff', text: `backs up your ${surname}`,
      title: `Backs up your ${handcuffFor} — the back who inherits the work if he misses time` });
  }
  if (goneAt) {
    tags.push({ cls: 'tag-gone', text: `predicted gone ~#${goneAt}`,
      title: `The pick simulation has him taken around pick ${goneAt}, before your next turn` });
  }
  return tags;
}

/* A board rank, or the honest absence of one. 104 of 286 standard rows had
   a bare "—" that read as "no data", when it means "outside the ADP sample":
   nobody in the mock drafts took him in the first N rounds. When the bundle
   carries a fallback price (p.price / p.priceSrc, ff-data/2) the label adds
   it as words — "priced Sleeper 190 (round 16)" — but the Rank column itself
   stays "no ADP": a fallback price is never shown or sorted as a board rank. */
function rankLabel(p, sampleRounds, teams = 12) {
  if (p && p.rankNum && p.rankNum < 9999) {
    return { text: String(p.rank), none: false,
      title: p.adp ? `FFC average pick: ${p.adp}` : 'No current FFC ADP' };
  }
  const out = { text: 'no ADP', none: true,
    title: `Outside the ${sampleRounds || 15}-round ADP sample — no mock-draft price` };
  if (p && p.priceSrc && p.priceSrc !== 'board') {
    out.priced = priceWords(p, teams).replace(/^no ADP · /, '');
    out.title += ` · ${out.priced}`;
  }
  return out;
}

/* ---------- draft-state guards (pure) ----------
   The saved draft lives in localStorage and the extension's storage; both
   outlive the draft they belong to. In 2026 a fresh dashboard opened on
   last year's 118 picks at "Pick 121" and merged this year's first pick into
   them. These decide, from metadata saved with the picks, whether what is
   on disk is the draft happening now. */
const DRAFT_STALE_MS = 24 * 3600 * 1000;
const DRAFT_META_VERSION = 1;

function staleDraftReason(meta, pickCount, now, season, maxAgeMs = DRAFT_STALE_MS) {
  if (!(pickCount > 0)) return null;
  if (!meta || typeof meta !== 'object' || meta.v !== DRAFT_META_VERSION) return { reason: 'unknown' };
  if (meta.season && season && meta.season !== season) return { reason: 'season', season: meta.season };
  const last = Math.max(meta.lastPickAt || 0, meta.ackAt || 0, meta.startedAt || 0);
  if (!last) return { reason: 'unknown' };
  if (now - last > maxAgeMs) return { reason: 'old', last, ageMs: now - last };
  return null;
}

/* A live feed that cannot belong to the saved draft. Conservative on
   purpose: ESPN's ticker shows only recent picks, so a short feed with new
   names is normal — it is only suspicious once the saved draft is at least a
   round deep and NOT ONE incoming name is in it. The roster check catches the
   cleaner signal: your own team in the room shares nobody with the saved one
   (or is confirmed empty) while the saved team has two or more players. Undo
   of a single pick shrinks the roster to a subset, which is not a conflict.
   saved:    { raw: [names], roster: [names], sleeperPicks: n }
   incoming: { picked: [names]|null, roster: [names]|null, sleeperPicks: n|null } */
function feedConflict(saved, incoming, numTeams) {
  const order = (saved.raw || []).map(n => String(n).trim());
  const raw = new Set(order);
  const picked = (incoming.picked || []).map(n => String(n).trim()).filter(Boolean);
  const had = new Set((saved.roster || []).map(n => String(n).trim()).filter(Boolean));
  // Your own roster in the room still holding someone from the saved roster
  // is the same draft, whatever the ticker shows: a tab that slept through
  // more picks than ESPN's ticker window holds sends only names it has
  // never seen, and that used to raise "start a new draft?" mid-draft.
  const sameRoster = Array.isArray(incoming.roster) && had.size > 0 &&
    incoming.roster.some(n => had.has(String(n).trim()));
  if (picked.length && raw.size >= numTeams && !sameRoster) {
    if (!picked.some(n => raw.has(n))) return { reason: 'picks', incoming: picked.length };
    // Top picks repeat from draft to draft (a mock yesterday, the real one
    // today), so shared names alone prove nothing. Order does: a live feed
    // always reaches the newest picks, so a feed whose newest known name is
    // more than two rounds behind the saved draft is replaying the START of
    // a draft — a new one.
    const newestKnown = Math.max(...picked.map(n => order.indexOf(n)));
    if (newestKnown < order.length - 2 * numTeams) {
      return { reason: 'restart', incoming: picked.length, at: newestKnown + 1 };
    }
  }
  if (Array.isArray(incoming.roster) && had.size >= 2 &&
      !incoming.roster.some(n => had.has(String(n).trim()))) {
    return { reason: 'roster' };
  }
  if (incoming.sleeperPicks != null && (saved.sleeperPicks || 0) >= numTeams &&
      incoming.sleeperPicks < saved.sleeperPicks - 2) {
    return { reason: 'sleeper' };
  }
  return null;
}

// The extension replays whatever it stored last — possibly last season. A
// payload stamped more than a day ago that would add picks is a saved draft,
// not a live one. Unstamped payloads (older extensions) are not judged.
function feedIsOld(payloads, now, maxAgeMs = DRAFT_STALE_MS) {
  const stamps = payloads.filter(p => p && p.updatedAt).map(p => p.updatedAt);
  if (!stamps.length) return null;
  const newest = Math.max(...stamps);
  return now - newest > maxAgeMs ? newest : null;
}

function formatAgo(ms) {
  const s = Math.max(0, Math.round(ms / 1000));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ${String(s % 60).padStart(2, '0')}s`;
  const h = Math.floor(m / 60);
  if (h < 48) return `${h}h`;
  return `${Math.floor(h / 24)} days`;
}

// The in-page prompt's words. `when` is a formatted date or 'an unknown date'.
function guardText(r, picks, when, now) {
  const n = `${picks} pick${picks === 1 ? '' : 's'}`;
  if (r.reason === 'manual') {
    return { title: picks ? `Start a new draft? The current one (${when}, ${n}) is archived first.`
      : 'Start a new draft?',
    why: 'Picks, your roster and the last AI ranking move to a dated archive — nothing is deleted. ' +
      'Your ratings, edited notes, imported ranks and settings stay.' };
  }
  if (r.reason === 'otherSource') {
    const list = r.via === 'paste' ? 'The pasted list' : `The ${r.site === 'sleeper' ? 'Sleeper' : r.site} draft you follow`;
    return { title: `${list} is not the saved draft (${when}, ${n}). Which one do you want?`,
      why: `It has ${r.incoming} pick${r.incoming === 1 ? '' : 's'} and would replace or move ${r.lost} of the saved ones. ` +
        'Keeping the saved draft leaves that list out. Starting a new draft archives the saved one and uses the list.' };
  }
  const title = `Saved draft from ${when}, ${n} — continue it or start a new draft?`;
  const why = {
    unknown: 'It was saved before this tool recorded draft dates, so it could be an old draft.',
    season: `It belongs to the ${r.season} season.`,
    old: `Its last pick was ${formatAgo(r.ageMs || 0)} ago.`,
    picks: `The draft room is sending picks that are not in it (${r.incoming} incoming, none match).`,
    restart: `The draft room is sending the opening picks of a draft (its newest matches saved pick ` +
      `${r.at}), not this draft's latest — it looks like a new draft.`,
    roster: 'Your roster in the draft room shares no one with the saved roster.',
    sleeper: 'The draft room shows fewer players taken than the saved draft has.',
    feedOld: `The extension is replaying draft data last updated ${formatAgo(now - (r.at || now))} ago.`,
  }[r.reason] || '';
  return { title, why };
}

/* Rounds sanity: the league had 16 rounds, the default was 15, and the tool
   said "Draft complete · 181 picks" while he was still drafting. A pick
   count past teams x rounds is proof the setting is wrong; exactly at the
   total it is either the end of the draft or the same mistake, so both say
   what to check and offer the one-click fix. */
function roundsProblem(made, teams, rounds) {
  const total = teams * rounds;
  if (made > total) {
    return { kind: 'over', total, fixRounds: Math.ceil((made + 1) / teams),
      message: `Pick ${made + 1} is beyond ${teams} x ${rounds} = ${total} — rounds is probably wrong` };
  }
  if (made === total && made > 0) {
    return { kind: 'complete', total, fixRounds: rounds + 1,
      message: `Draft complete at ${teams} x ${rounds} = ${total} picks — still drafting? Rounds is set too low` };
  }
  return null;
}

// The setup card's rows: what the board assumes about the league, so a wrong
// one is visible before the first pick rather than at pick 181. With the
// league file (data/draft_league.json, from engine/draft_preflight.py) each
// row also carries where the league's value came from and whether the
// current setting disagrees: [label, value, {league, src, mismatch, key, fix}].
// The league's lineup as the card sees it: {starters, flex, text,
// unsupported: [slot names the card cannot draft for]}. The card handles
// QB, RB, WR, TE, K, D/ST and one RB/WR flex (as engine/draft_preflight.py
// L5); anything else (superflex/OP, an RB/WR/TE flex, IDP, two flexes)
// would be drafted wrongly, so it is reported, never ignored.
const LINEUP_SUPPORTED = ['QB', 'RB', 'WR', 'TE', 'K', 'DST', 'D/ST', 'RB/WR'];
function leagueLineup(league) {
  const st = league && league.starters && typeof league.starters === 'object' ? league.starters : null;
  if (!st) return { starters: null, flex: undefined, text: `1 QB, 2 RB, 2 WR, 1 TE, 1 flex (RB/WR), K, D/ST (assumed: no league file)`, unsupported: [], assumed: true };
  const unsupported = Object.keys(st).filter(k => (st[k] || 0) > 0 && !LINEUP_SUPPORTED.includes(k));
  if ((st['RB/WR'] || 0) > 1) unsupported.push(`${st['RB/WR']} RB/WR flexes`);
  const n = k => st[k] || 0;
  const starters = { QB: n('QB'), RB: n('RB'), WR: n('WR'), TE: n('TE'), K: n('K'), DST: n('DST') || n('D/ST') };
  const parts = [['QB', 'QB'], ['RB', 'RB'], ['WR', 'WR'], ['TE', 'TE']].filter(([k]) => n(k)).map(([k, w]) => `${n(k)} ${w}`);
  if (n('RB/WR')) parts.push(`${n('RB/WR')} flex (RB/WR)`);
  for (const k of Object.keys(st)) if (!LINEUP_SUPPORTED.includes(k) && n(k)) parts.push(`${n(k)} ${k}`);
  if (starters.K) parts.push('K');
  if (starters.DST) parts.push('D/ST');
  return { starters, flex: n('RB/WR'), text: parts.join(', ') + ` (from ${league.source || 'the league file'})`, unsupported, assumed: false };
}

// What must stop the draft room until you answer it: a board or league
// file from another season, a league draft that already happened, a
// lineup the card cannot draft for. now = Date.now().
function blockingProblems({ season, league, now }) {
  const out = [];
  const year = new Date(now).getUTCFullYear();
  if (season && season !== year) out.push({ id: 'season', text: `The board is for the ${season} season; it is ${year}. Its prices and teams are out of date.` });
  if (league && league.season && season && league.season !== season) {
    out.push({ id: 'league-season', text: `The league file is for ${league.season}, the board for ${season}.` });
  }
  const dd = league && league.draft_date ? Date.parse(league.draft_date) : NaN;
  if (Number.isFinite(dd) && now - dd > 24 * 3600 * 1000) {
    out.push({ id: 'past-draft', text: `The league file is for a draft that already happened (${String(league.draft_date).slice(0, 10)}): its slot, order and settings may not be this year's.` });
  }
  const lu = leagueLineup(league);
  if (lu.unsupported.length) out.push({ id: 'lineup', text: `The league's lineup has ${lu.unsupported.join(', ')}, which this tool does not support: its counts and open spots would be wrong for this league.` });
  return out;
}

function setupRows(s, dataDate, loadedFormat, league, blocked = false) {
  // A league file from another season or a past draft is shown, never
  // offered as values to apply.
  const L = league && !blocked ? league : null;
  const src = L ? `${L.source || 'ESPN league settings'}${L.draft_date ? ` for the ${String(L.draft_date).slice(0, 10)} draft` : ''}` : null;
  const scoring = L && L.scoring_format ? ({ std: 'STD', half: '0.5PPR', ppr: 'PPR' }[L.scoring_format] || L.scoring_format) : null;
  const meta = (key, have, want, fix) => (L && want !== null && want !== undefined
    ? { league: String(want), src, mismatch: String(have) !== String(want), key, fix } : undefined);
  const row = (label, value, m) => (m ? [label, value, m] : [label, value]);
  return [
    row('League', `${s.numTeams} teams`, meta('numTeams', s.numTeams, L && L.teams, L && L.teams)),
    row('Rounds', String(s.numRounds), meta('numRounds', s.numRounds, L && L.rounds, L && L.rounds)),
    row('Your slot', s.draftSlot >= 1 ? String(s.draftSlot) : 'auto (from your first pick)',
      meta('draftSlot', s.draftSlot, L && L.my_slot, L && L.my_slot)),
    row('Scoring', loadedFormat && loadedFormat !== s.scoringFormat
      ? `${s.scoringFormat} (data missing — using ${loadedFormat})` : s.scoringFormat,
    meta('scoringFormat', s.scoringFormat, scoring, scoring)),
    ['Lineup', leagueLineup(league).text],
    ['Board data', dataDate ? `ADP through ${dataDate}` : 'date unknown'],
  ];
}

// Seconds the extension has been silent during a live draft, or 0. Only an
// active draft counts: before the first pick or after the last, quiet is normal.
function extSilenceMs(lastDataAt, now, active, limitMs = 60000) {
  if (!active || !lastDataAt) return 0;
  const quiet = now - lastDataAt;
  return quiet > limitMs ? quiet : 0;
}

// Validate the complete backup before replacing any live state. A valid JSON
// file can still contain the wrong shapes and otherwise break every reload.
function validDraftBackup(b) {
  const object = v => v !== null && typeof v === 'object' && !Array.isArray(v);
  const strings = v => Array.isArray(v) && v.every(x => typeof x === 'string');
  const optional = (key, check) => b[key] === undefined || check(b[key]);
  const record = (v, check) => object(v) && Object.values(v).every(check);
  if (!object(b) || b.app !== 'ff-draft-tool' || (b.version !== undefined && b.version !== 1)) return false;
  if (!['manualPicked', 'manualTeam', 'unpicked', 'extPickedRaw', 'sleeperLog'].every(k => optional(k, strings))) return false;
  if (!optional('tickerDir', v => v === null || v === 'asc' || v === 'desc')) return false;
  if (!optional('posOverrides', v => record(v, x => ['QB', 'RB', 'WR', 'TE', 'K', 'DST'].includes(x)))) return false;
  if (!optional('ruleOverrides', v => record(v, x => typeof x === 'boolean'))) return false;
  if (!optional('nameAliases', v => record(v, x => x === null || typeof x === 'string'))) return false;
  if (!optional('detached', strings)) return false;
  if (!optional('season', v => Number.isInteger(v) && v > 2000)) return false;
  if (!optional('meta', v => v === null || object(v))) return false;
  if (!optional('toDraft', v => record(v, x => ['love', 'yes', 'no', 'hate'].includes(x)))) return false;
  if (!optional('noteOverrides', v => record(v, x => typeof x === 'string'))) return false;
  if (!optional('rankOverrides', v => record(v, ranks => record(ranks, x => Number.isFinite(x) && x > 0)))) return false;
  const lists = ['picked_players', 'roster_players', 'available_players'];    // the other payloads carry no names
  if (!optional('extState', v => record(v, object) && lists.every(k => v[k] === undefined || strings(v[k].players)))) return false;
  if (!optional('settings', object)) return false;
  const s = b.settings || {};
  for (const key of ['apiKey', 'model', 'ollamaEndpoint', 'ollamaModel', 'systemPrompt', 'userPrompt']) {
    if (s[key] !== undefined && typeof s[key] !== 'string') return false;
  }
  for (const key of ['useOllama', 'manualMode', 'useClaudeCode']) {
    if (s[key] !== undefined && !(key === 'useClaudeCode' && s[key] === null) && typeof s[key] !== 'boolean') return false;
  }
  for (const [key, values] of Object.entries({ scoringFormat: ['STD', '0.5PPR', 'PPR'],
    rankSource: ['auto', 'espn', 'sleeper', 'both'], botRanks: ['auto', 'espn', 'sleeper', 'mine'], botAlgo: ['need', 'ba'] })) {
    if (s[key] !== undefined && !values.includes(s[key])) return false;
  }
  for (const [key, min, max] of [['numTeams', 2, 32], ['numRounds', 8, 30], ['draftSlot', 0, 32]]) {
    if (s[key] !== undefined && (!Number.isInteger(s[key]) || s[key] < min || s[key] > max)) return false;
  }
  return true;
}

// Minimal markdown renderer for notes and LLM output (headings, lists,
// bold/italic/code/links). Input is escaped first, so output is safe HTML.
function renderMarkdown(md) {
  const inline = (s) => s
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/\*([^*]+)\*/g, '<em>$1</em>')
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,
      '<a href="$2" target="_blank" rel="noopener">$1</a>');

  const lines = escapeHtml(md).split('\n');
  const out = [];
  let list = null; // 'ul' | 'ol' | null
  let para = [];

  const flushPara = () => {
    if (para.length) { out.push('<p>' + inline(para.join(' ')) + '</p>'); para = []; }
  };
  const flushList = () => {
    if (list) { out.push(`</${list}>`); list = null; }
  };

  for (const raw of lines) {
    const line = raw.trimEnd();
    const trimmed = line.trim();
    const heading = /^(#{1,6})\s+(.*)$/.exec(trimmed);
    const bullet = /^[-*•]\s+(.*)$/.exec(trimmed);
    const numbered = /^\d+[.)]\s+(.*)$/.exec(trimmed);

    if (trimmed === '') {
      flushPara(); flushList();
    } else if (heading) {
      flushPara(); flushList();
      const level = Math.min(heading[1].length, 3);
      out.push(`<h${level}>` + inline(heading[2]) + `</h${level}>`);
    } else if (bullet) {
      flushPara();
      if (list !== 'ul') { flushList(); out.push('<ul>'); list = 'ul'; }
      out.push('<li>' + inline(bullet[1]) + '</li>');
    } else if (numbered) {
      flushPara();
      if (list !== 'ol') { flushList(); out.push('<ol>'); list = 'ol'; }
      out.push('<li>' + inline(numbered[1]) + '</li>');
    } else if (list && /^\s{2,}/.test(raw)) {
      // continuation of a list item
      out[out.length - 1] = out[out.length - 1].replace(/<\/li>$/, ' ' + inline(trimmed) + '</li>');
    } else {
      flushList();
      para.push(trimmed);
    }
  }
  flushPara(); flushList();
  return out.join('\n');
}

/* ========================= decision card (pure) =========================
   The on-the-clock answer, from rules only — no LLM, no wall clock, no
   randomness, no storage, no DOM. decisionCard(state, data, settings, rules)
   returns a plain object; renderCardHtml() draws it and nothing else. The
   rules come from data/draft_rules.json (bundled as FF_DATA.rules).

   state:    { picks: [{name, pos}] in draft order (index = overall - 1),
               mine:  [{name, pos}] your roster (order ignored) }
   data:     { players: board rows of the loaded format,
               contentHash, rankSources, generatedAt, format }
   settings: { teams, rounds, slot, scoring }
   Ties are broken score, then price, then name, so the input order of
   `players` never changes the answer. */

const CARD_SCHEMA = 'ffda-card/2';
const SHA256_K = [
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
];
// Synchronous SHA-256 (crypto.subtle is async, and the cache key is needed
// inside a render). Hex digest of the UTF-8 bytes.
function sha256Hex(message) {
  const bytes = new TextEncoder().encode(String(message));
  const len = bytes.length;
  const padded = ((len + 9 + 63) >> 6) << 6;
  const buf = new Uint8Array(padded);
  buf.set(bytes);
  buf[len] = 0x80;
  const view = new DataView(buf.buffer);
  const bits = len * 8;
  view.setUint32(padded - 8, Math.floor(bits / 0x100000000));
  view.setUint32(padded - 4, bits >>> 0);
  const ror = (x, n) => (x >>> n) | (x << (32 - n));
  const H = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
  const W = new Uint32Array(64);
  for (let off = 0; off < padded; off += 64) {
    for (let i = 0; i < 16; i++) W[i] = view.getUint32(off + i * 4);
    for (let i = 16; i < 64; i++) {
      const s0 = ror(W[i - 15], 7) ^ ror(W[i - 15], 18) ^ (W[i - 15] >>> 3);
      const s1 = ror(W[i - 2], 17) ^ ror(W[i - 2], 19) ^ (W[i - 2] >>> 10);
      W[i] = (W[i - 16] + s0 + W[i - 7] + s1) >>> 0;
    }
    let [a, b, c, d, e, f, g, h] = H;
    for (let i = 0; i < 64; i++) {
      const t1 = (h + (ror(e, 6) ^ ror(e, 11) ^ ror(e, 25)) + ((e & f) ^ (~e & g)) + SHA256_K[i] + W[i]) >>> 0;
      const t2 = ((ror(a, 2) ^ ror(a, 13) ^ ror(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) >>> 0;
      h = g; g = f; f = e; e = (d + t1) >>> 0; d = c; c = b; b = a; a = (t1 + t2) >>> 0;
    }
    [a, b, c, d, e, f, g, h].forEach((v, i) => { H[i] = (H[i] + v) >>> 0; });
  }
  return H.map(x => x.toString(16).padStart(8, '0')).join('');
}

// JSON with sorted keys at every level: the same object always hashes the same.
function canonicalJson(v) {
  if (Array.isArray(v)) return '[' + v.map(canonicalJson).join(',') + ']';
  if (v && typeof v === 'object') {
    return '{' + Object.keys(v).sort().filter(k => v[k] !== undefined)
      .map(k => JSON.stringify(k) + ':' + canonicalJson(v[k])).join(',') + '}';
  }
  return JSON.stringify(v === undefined ? null : v);
}
function cardHash(card) { return sha256Hex(canonicalJson(card)); }

const PRICE_SRC_LABEL = { board: 'FFC', sleeper: 'Sleeper', espn: 'ESPN', ffc_std: 'FFC standard',
  ffc_half: 'FFC half-PPR', ffc_ppr: 'FFC PPR', none: 'no price' };
const r1 = x => { const v = Math.round(x * 10) / 10; return v === 0 ? 0 : v; };
const surname = n => { const p = String(n).trim().split(/\s+/); return p.length > 1 ? p.slice(1).join(' ') : p[0]; };

// Schema-1 rule ids still in circulation (old bundles, the backtest's own
// copy of the file) map onto the schema-2 switches, so either file drives
// the same card. A schema-2 id that is present always wins.
function normalizeRules(rules) {
  if (!rules || !Array.isArray(rules.rules)) return rules || {};
  const have = new Set(rules.rules.map(r => r.id));
  const out = Object.assign({}, rules, { rules: [] });
  const add = r => { if (!out.rules.some(x => x.id === r.id)) out.rules.push(r); };
  for (const r of rules.rules) {
    const p = r.params || {};
    if (r.id === 'second_qb_te_not_top') {
      for (const [pos, id] of [['QB', 'no_backup_qb_first'], ['TE', 'no_backup_te_first']]) {
        if (have.has(id)) continue;
        add(Object.assign({}, r, { id, legacy: r.id, enabled: Boolean(r.enabled && (p.positions || ['QB', 'TE']).includes(pos)),
          params: { whileSlotOpen: p.whileSlotOpen === true } }));
      }
    } else if (r.id === 'open_slot_deadline') {
      for (const [pos, id, dflt] of [['QB', 'qb_by_round', 6], ['TE', 'te_by_round', 10]]) {
        if (have.has(id)) continue;
        add(Object.assign({}, r, { id, legacy: r.id, enabled: Boolean(r.enabled && (p.on || []).includes(pos)),
          params: { round: p[pos] ?? dflt } }));
      }
    } else if (r.id === 'starting_slots_forced') {
      if (!have.has('fill_starting_slots')) add(Object.assign({}, r, { id: 'fill_starting_slots', legacy: r.id }));
    } else if (r.id === 'unranked_not_top') {
      if (!have.has('unranked_not_first')) add(Object.assign({}, r, { id: 'unranked_not_first', legacy: r.id }));
    } else if (r.id === 'te_dead_zone_gate') {
      if (!have.has('te_rounds_held_before_price')) add(Object.assign({}, r, { id: 'te_rounds_held_before_price', legacy: r.id }));
    } else {
      add(r);
    }
  }
  return out;
}
// The rules file with your own switch choices (Settings → Draft / the setup
// card) laid over it: {ruleId: true|false}. Unknown ids are ignored; the
// file itself is never changed. The card footer shows which were changed.
function applyRuleOverrides(rules, overrides) {
  if (!rules || !Array.isArray(rules.rules) || !overrides || !Object.keys(overrides).length) return rules;
  const changed = [];
  const out = Object.assign({}, rules, { rules: rules.rules.map(r => {
    if (!(r.id in overrides) || typeof overrides[r.id] !== 'boolean' || overrides[r.id] === Boolean(r.enabled)) return r;
    changed.push({ id: r.id, enabled: overrides[r.id], file: Boolean(r.enabled) });
    return Object.assign({}, r, { enabled: overrides[r.id], overridden: true });
  }) });
  if (changed.length) out.overrides = changed;
  return out;
}
function rulesIndex(rules) {
  const norm = normalizeRules(rules);
  const byId = {};
  for (const r of (norm && norm.rules) || []) byId[r.id] = r;
  return { raw: norm || {}, byId, card: (norm && norm.card) || {}, labels: (norm && norm.labels) || null };
}
function ruleOn(R, id) { return Boolean(R.byId[id] && R.byId[id].enabled); }
function ruleParam(R, id, key, fallback) {
  const r = R.byId[id];
  return r && r.params && r.params[key] !== undefined ? r.params[key] : fallback;
}

// The round an overall pick lands in (engine/draft_board.py draft_round).
function priceRound(price, teams) {
  return typeof price === 'number' && price > 0 ? Math.max(1, Math.ceil(Math.round(price) / teams)) : null;
}
// Where a row's price came from: 'board' is the FFC ADP the board shows.
function priceSourceOf(p) {
  if (!p) return 'none';
  if (p.priceSrc) return p.priceSrc;
  return p.rankNum < 9999 ? 'board' : 'none';
}
const r3 = x => (x === null || x === undefined ? null : Math.round(x * 1000) / 1000);
const priceNum = x => String(r1(x)).replace(/\.0$/, '');
// "no ADP · priced Sleeper 190 (round 16)" — the only way a fallback price
// is ever shown; it never goes in the Rank column.
function priceWords(p, teams) {
  if (!p) return '';
  const src = priceSourceOf(p);
  if (src === 'board') return '';
  if (typeof p.price !== 'number' || src === 'none') return 'no ADP · no price from FFC, Sleeper, ESPN or another format';
  return `no ADP · priced ${PRICE_SRC_LABEL[src] || src} ${priceNum(p.price)} (round ${priceRound(p.price, teams)})`;
}
// "FFC ADP 79.8" / "Sleeper price 190": the price a reach is measured against.
function priceSourceWords(p) {
  const src = priceSourceOf(p);
  if (src === 'none' || typeof p.price !== 'number') return null;
  return src === 'board' ? `FFC ADP ${priceNum(p.price)}` : `${PRICE_SRC_LABEL[src] || src} price ${priceNum(p.price)}`;
}

// Stable / upside, read off fields the bundle actually has: the position
// room (rank, gaps, rookie pick) and last season's games (gPrev, season
// `prevSeason` from the bundle). Labels the role's shape
// only; it is not a forecast and never reorders the card.
function roleLabel(p, labels, prevSeason = null) {
  if (!labels || !labels.enabled) return null;
  const rm = p.room;
  if (!rm || rm.ahead === p.name || rm.behind === p.name) return null;   // a room that lists him twice says nothing
  const up = labels.upside || {};
  const st = labels.stable || {};
  const why = [];
  if (up.rookie && rm.rook && rm.rook === p.name) why.push(`rookie, his team's pick ${rm.rookPick}`);
  if (rm.rank >= 2 && rm.aheadGap !== null && rm.aheadGap !== undefined &&
      rm.aheadGap <= (up.contestedAheadGapMax ?? -1)) {
    why.push(`contested job: ${rm.aheadGap} picks behind ${rm.ahead}`);
  } else if (up.backupRB && p.pos === 'RB' && rm.rank === 2 && rm.ahead) {
    why.push(`next in line behind ${rm.ahead}`);
  }
  if (why.length) return { kind: 'upside', why: why.join('; ') };
  if (rm.rank === (st.roomRank ?? 1) && (rm.behind === null || rm.behindGap >= (st.behindGapMin ?? 36)) &&
      p.gPrev >= (st.gamesMin ?? 12)) {
    return { kind: 'stable', why: `clear ${p.pos}1 (${rm.behind ? `${rm.behindGap}+ picks ahead of ${rm.behind}` :
      'nobody behind him priced'}), ${p.gPrev} games in ${prevSeason || 'the previous season'}` };
  }
  return { kind: 'balanced', why: 'neither a clear job nor a path past the man ahead in the room data' };
}

/* ---------- gates (pure; one function per switch in data/draft_rules.json) ----------
   A gate decides only who may be FIRST; a held-back player stays on the card
   with the reason in grey. Player gates take the engine context and a board
   row and return the reason, or null:
     ctx = { R, round, pick, myCounts, starters, openSlots: [pos], price(p) }
   Slot gates return the positions that must go first now. They are exported
   so another implementation (the backtest's port) can be checked against
   decisionCard() on the same draft states. */
function backupGate(ctx, p, pos, id) {
  if (p.pos !== pos || !ruleOn(ctx.R, id)) return null;
  if ((ctx.myCounts[pos] || 0) < (ctx.starters[pos] || 1)) return null;
  const whileOpen = ruleParam(ctx.R, id, 'whileSlotOpen', false) === true;
  if (whileOpen && !ctx.openSlots.length) return null;
  return whileOpen ? `backup ${pos} — not first while ${ctx.openSlots.join('/')} ${ctx.openSlots.length > 1 ? 'are' : 'is'} open`
    : `backup ${pos} — never first`;
}
function gateNoBackupQb(ctx, p) { return backupGate(ctx, p, 'QB', 'no_backup_qb_first'); }
function gateNoBackupTe(ctx, p) { return backupGate(ctx, p, 'TE', 'no_backup_te_first'); }
function gateNoQbBeforeRound(ctx, p) {
  if (!ruleOn(ctx.R, 'no_qb_before_round') || p.pos !== 'QB') return null;
  const r = ruleParam(ctx.R, 'no_qb_before_round', 'round', 4);
  return ctx.round < r ? `QB before round ${r} — not first` : null;
}
function gateUnrankedNotFirst(ctx, p) {
  return ruleOn(ctx.R, 'unranked_not_first') && priceSourceOf(p) !== 'board' ? 'no FFC ADP — not first' : null;
}
function gateRosterCaps(ctx, p) {
  if (!ruleOn(ctx.R, 'roster_caps')) return null;
  const caps = ruleParam(ctx.R, 'roster_caps', 'caps', ROSTER_CAPS);
  return caps[p.pos] && (ctx.myCounts[p.pos] || 0) >= caps[p.pos] ? `${p.pos} cap of ${caps[p.pos]} reached — not first` : null;
}
function gateTeHeldBeforePrice(ctx, p) {
  if (!ruleOn(ctx.R, 'te_rounds_held_before_price') || p.pos !== 'TE') return null;
  const [a, b] = ruleParam(ctx.R, 'te_rounds_held_before_price', 'rounds', [5, 9]);
  return ctx.round >= a && ctx.round <= b && ctx.pick < ctx.price(p)
    ? `TE in rounds ${a}-${b} before his price — not first` : null;
}
const PLAYER_GATES = [
  ['no_backup_qb_first', gateNoBackupQb],
  ['no_backup_te_first', gateNoBackupTe],
  ['no_qb_before_round', gateNoQbBeforeRound],
  ['unranked_not_first', gateUnrankedNotFirst],
  ['roster_caps', gateRosterCaps],
  ['te_rounds_held_before_price', gateTeHeldBeforePrice],
];
// Every player gate that holds him back: [{id, text}].
function playerGates(ctx, p) {
  const out = [];
  for (const [id, fn] of PLAYER_GATES) { const t = fn(ctx, p); if (t) out.push({ id, text: t }); }
  return out;
}
// fill_starting_slots: true once your picks left are no more than your open
// starting slots (open counts every QB/RB/WR/TE/flex/K/D-ST slot still empty).
function gateFillStartingSlots(R, openTotal, myLeft) {
  return ruleOn(R, 'fill_starting_slots') && openTotal > 0 && myLeft <= openTotal;
}
// qb_by_round / te_by_round: the positions whose deadline has come with the
// starting slot still empty, QB first.
function gateQbByRound(R, open, round) {
  return ruleOn(R, 'qb_by_round') && open.QB > 0 && round >= ruleParam(R, 'qb_by_round', 'round', 6);
}
function gateTeByRound(R, open, round) {
  return ruleOn(R, 'te_by_round') && open.TE > 0 && round >= ruleParam(R, 'te_by_round', 'round', 10);
}
function deadlinePositions(R, open, round) {
  return [gateQbByRound(R, open, round) ? 'QB' : null, gateTeByRound(R, open, round) ? 'TE' : null].filter(Boolean);
}
// The opponents' preference order for the preview's simulation of the
// picks before yours, and (as 'blend') for the chance a player is gone. 'blend': the average of the FFC ADP and the ESPN ADP rank
// where both exist, ESPN alone where FFC has no price, else the board's
// fallback price (research/adp-source: the FFC/ESPN average predicts this
// league's picks better than either alone). 'espn': ESPN rank. 'sleeper':
// Sleeper rank. 'price': the board price. Never the board's own order.
function botRankFn(source, eff) {
  const num = v => { const n = parseFloat(v); return Number.isFinite(n) && n > 0 ? n : Infinity; };
  if (source === 'sleeper') return p => num(p.sleeper);
  if (source === 'price') return eff;
  if (source === 'blend') {
    return p => {
      const espn = num(p.espn);
      const ffc = priceSourceOf(p) === 'board' && typeof p.price === 'number' && p.price > 0 ? p.price : null;
      if (ffc !== null && espn !== Infinity) return (ffc + espn) / 2;
      if (espn !== Infinity) return espn;
      return eff(p);
    };
  }
  return p => num(p.espn);
}
// The starters a roster would field today (for the bye-clash fact).
function projectedStarters(mine, byName, starters, flexSlots, eff) {
  const board = mine.map(m => byName.get(m.name)).filter(Boolean);
  return lineupRows(board, starters, flexSlots, eff).rows.map(r => r.player).filter(Boolean);
}

// Your picks from pick N on that come close together (fewer than half a round
// of opponents between them), and the pick after them:
// {start, picks: [59, 62], then: 83}. start is the first pick of the group N
// belongs to, so the list of players can hold still through both picks.
function pickGroup(N, slot, T, rounds, owner = n => snakeTeamForPick(n, T)) {
  const own = [];
  for (let n = 1; n <= T * rounds; n++) if (owner(n) === slot) own.push(n);
  const near = i => i > 0 && own[i] - own[i - 1] - 1 < T / 2;
  const at = own.indexOf(N);
  let from = at;
  while (near(from)) from--;
  let to = at;
  while (near(to + 1) && to + 1 < own.length) to++;
  return { start: own[from], picks: own.slice(at, to + 1), then: own[to + 1] || null };
}

// "You pick at #59 and #62, then not until #83."
function turnText(turn, made) {
  const at = turn.picks.map(n => '#' + n).join(' and ');
  const away = turn.picks[0] - made - 1;
  return `You pick ${away ? `in ${away} pick${away === 1 ? '' : 's'}, ` : ''}at ${at}` +
    (turn.then ? `, then not until #${turn.then}.` : `, your last pick${turn.picks.length === 1 ? '' : 's'}.`);
}

/* Who is on the menu: a fixed number at each position, in board order, never
   filtered by your roster. From the first pick of a group (pickGroup) to its
   last the list holds still: a player taken while he was on it stays, struck
   out, and the next man on the board is added below. Before your turn it
   lists the first players with at least an even chance of reaching you. A
   player who is out does not use up a place, so there are always `quota`
   players you could start; he is listed after them.
     ordered   board players in board order
     takenAt   Map(name -> overall pick), Infinity for a player kept or
               rostered with no pick of his own
     goneBy    p -> his chance of being gone by your next pick, or null */
function menuPlayers(ordered, { quotas, takenAt, made, start, goneBy }) {
  const live = made + 1 >= start;
  const out = [];
  for (const pos of LEFT_POSITIONS) {
    const quota = quotas[pos] || 0;
    const seen = [];   // when each player ahead of him was taken (Infinity: still there)
    const sitting = [];
    let open = 0;
    for (const p of ordered) {
      if (open >= quota) break;
      if (p.pos !== pos) continue;
      const at = takenAt.get(p.name);
      if (at === undefined) {
        if (!live && goneBy(p) > 0.5) continue;
        if (!p.injury) { open++; seen.push(Infinity); }
      } else {
        if (!live || at < start || at === Infinity) continue;
        const onList = seen.filter(t => t > at).length < quota;
        if (!p.injury) seen.push(at);
        if (!onList) continue;
      }
      (p.injury ? sitting : out).push(p);
    }
    out.push(...sitting);
  }
  return out;
}

/* The engine: one pass over the state shared by the card and the pre-pick
   check, so the check describes a player exactly the way the card does. */
function cardEngine(state, data, settings, rules) {
  const R = rulesIndex(rules);
  const C = R.card;
  const teams = settings.teams;
  const rounds = settings.rounds;
  const slot = settings.slot;
  const total = teams * rounds;
  const starters = Object.assign({}, STARTER_SLOTS, settings.starters || {});
  const flexSlots = settings.flex === undefined ? 1 : settings.flex;
  const unpriced = C.unpricedAt || UNPRICED_AT;
  const eff = p => (typeof p.price === 'number' && p.price > 0 ? p.price : unpriced);
  // The owner's board order: his imported ranks where he has them, else the
  // board's FFC ADP, then the fallback price — the same order the board
  // table shows (boardOrderCompare). `boardOrder` is that position, set by
  // the page; without it the card falls back to price.
  const orderKey = p => (typeof p.boardOrder === 'number' ? p.boardOrder : eff(p));
  const byPrice = (a, b) => orderKey(a) - orderKey(b) || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0);
  const players = (data.players || []).slice().sort(byPrice);
  const byName = new Map(players.map(p => [p.name, p]));

  // A pick's position comes from the board or the feed; anything else is
  // 'UNK', which never fills a slot or counts toward a position.
  const picks = (state.picks || []).map(x => ({ name: x.name, pos: normPos(x.pos || 'UNK') }));
  const mine = (state.mine || []).map(x => ({ name: x.name, pos: normPos(x.pos || 'UNK') }))
    .sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
  const taken = new Set([...picks.map(x => x.name), ...mine.map(x => x.name), ...(state.kept || [])]);
  // Picks the draft room says were made but the feed never named: they
  // count toward the pick number, and any listed player may be one of them.
  const unknownPicks = Math.max(0, state.unknownPicks | 0);
  for (let i = 0; i < unknownPicks; i++) picks.push({ name: `(pick not seen ${i + 1})`, pos: 'UNK', unseen: true });
  const made = picks.length;
  const owners = Array.isArray(settings.pickOwners) ? settings.pickOwners : null;
  const base = { schema: CARD_SCHEMA, rulesVersion: R.raw.version || null,
    settings: { teams, rounds, slot: slot || null, scoring: settings.scoring || 'STD' } };
  if (!(slot >= 1 && slot <= teams)) return { card: Object.assign(base, { problem: 'slot' }), check: () => null };
  const myNext = nextPickForTeam(slot, teams, made, owners);
  if (made >= total || !myNext || myNext > total) {
    return { card: Object.assign(base, { problem: 'done', made }), check: () => null };
  }
  const N = myNext;
  const onClock = N === made + 1;
  const round = Math.ceil(N / teams);
  const follow = nextPickForTeam(slot, teams, N, owners);
  const followIn = Boolean(follow) && follow <= total;
  let myLeft = 0;
  for (let n = N; n <= total; n++) if (teamForPick(n, teams, owners) === slot) myLeft++;

  const counts = Array.from({ length: teams }, () => ({}));
  picks.forEach((x, i) => {
    if (x.pos === 'UNK') return;
    const t = teamForPick(i + 1, teams, owners);
    if (t >= 1 && t <= teams) counts[t - 1][x.pos] = (counts[t - 1][x.pos] || 0) + 1;
  });
  const myCounts = {};
  for (const m of mine) if (m.pos !== 'UNK') myCounts[m.pos] = (myCounts[m.pos] || 0) + 1;
  const unknownMine = mine.filter(m => m.pos === 'UNK').map(m => m.name);

  // Opponents: fixed by the rules file, never by the Draft Board toolbar.
  const bots = C.bots || { rankSource: 'espn', algo: 'need' };
  const botRank = botRankFn(bots.rankSource, eff);
  const botOrder = list => list.slice().sort((a, b) => botRank(a) - botRank(b) || byPrice(a, b));
  const avail = players.filter(p => !taken.has(p.name));
  const pre = onClock ? [] : predictDraft(botOrder(avail), counts, made + 1, N - 1, teams, rounds, bots.algo, owners);
  const preNames = new Set(pre.map(x => x.name));
  const atPick = avail.filter(p => !preNames.has(p.name));

  // What is left at each position, from the pick now on the clock: on your
  // turn that is your pick, while you wait it runs to your next one.
  const now = made + 1;
  const owner = n => teamForPick(n, teams, owners);
  const roomPrice = botRankFn('blend', eff);
  const hasAdp = p => priceSourceOf(p) === 'board' && LEFT_POSITIONS.includes(p.pos);
  // Like a player with no ADP, one who is out is on nobody's counts.
  const left = scarcityFacts(players.filter(p => hasAdp(p) && !p.injury).map(p => ({ name: p.name, pos: p.pos, team: p.team, board: eff(p), room: roomPrice(p), order: orderKey(p) })),
    taken, now, slot, { T: teams, rounds, starters, flexSlots: Array.from({ length: flexSlots }, () => FLEX_POSITIONS), owner });
  for (const [pos, f] of Object.entries(left.positions)) {
    f.notCounted = avail.filter(p => p.pos === pos && p.injury && hasAdp(p)).map(p => p.name);
  }
  const chance = (p, end) => (hasAdp(p) && end !== null ? pGone(p.pos, roomPrice(p), now, end) : null);
  const turn = pickGroup(N, slot, teams, rounds, owner);

  // Open starting slots, as the league configures them (flex = RB/WR bodies
  // beyond their own starters). A player of unknown position fills nothing.
  const tail = ruleParam(R, 'fill_starting_slots', 'tail', C.kdstOrder || ['DST', 'K']);
  const open = {};
  for (const pos of ['QB', 'RB', 'WR', 'TE', ...tail]) {
    const n = (starters[pos] || 0) - (myCounts[pos] || 0);
    if (n > 0) open[pos] = n;
  }
  const flexExtra = FLEX_POSITIONS.reduce((n, pos) => n + Math.max(0, (myCounts[pos] || 0) - (starters[pos] || 0)), 0);
  if (flexSlots - flexExtra > 0) open.FLEX = flexSlots - flexExtra;
  const openTotal = Object.values(open).reduce((a, b) => a + b, 0);
  const openSlots = (C.openSlotPositions || ['QB', 'RB', 'WR', 'TE', 'FLEX']).filter(pos => open[pos]);
  // What he would be on your roster today.
  const fitOf = pos => (open[pos] ? 'starts' : FLEX_POSITIONS.includes(pos) ? (open.FLEX ? 'flex' : 'depth') : 'backup');

  // Depth charts by price on the resolved team (an unranked back takes his
  // place behind the priced ones instead of tying at 9999).
  const rooms = new Map();
  for (const p of players) {
    const k = p.team + '|' + p.pos;
    if (!rooms.has(k)) rooms.set(k, []);
    rooms.get(k).push(p);
  }
  for (const r of rooms.values()) r.sort((a, b) => eff(a) - eff(b) || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
  const roomOf = p => rooms.get(p.team + '|' + p.pos) || [p];
  const cuffOf = new Map();   // backup name -> your starter's name
  for (const m of mine) {
    const p = byName.get(m.name);
    if (!p || p.pos !== 'RB') continue;
    const r = roomOf(p);
    const nxt = r[r.indexOf(p) + 1];
    if (nxt) cuffOf.set(nxt.name, p.name);
  }
  const reachPicks = ruleOn(R, 'reach_warn') ? ruleParam(R, 'reach_warn', 'picks', 12) : Infinity;
  const myStarters = ruleOn(R, 'bye_clash_warn') ? projectedStarters(mine, byName, starters, flexSlots, eff) : [];
  const boardWord = { STD: 'FFC std ADP', '0.5PPR': 'FFC half-PPR ADP', PPR: 'FFC PPR ADP' }[data.format || settings.scoring || 'STD'] || 'board ADP';
  const gctx = { R, round, pick: N, myCounts, starters, openSlots, price: eff };

  function role(p) {
    const r = roomOf(p);
    const i = r.indexOf(p);
    const tag = `${p.team} ${p.pos}${i + 1}`;
    if (i === 0) return r[1] ? `${tag}, ${Math.round(eff(r[1]) - eff(p))} picks ahead of ${surname(r[1].name)}` : `${tag}, only one priced`;
    return `${tag}, ${Math.round(eff(p) - eff(r[i - 1]))} picks behind ${surname(r[i - 1].name)}`;
  }

  const memo = new Map();
  function rowFor(p) {
    if (memo.has(p.name)) return memo.get(p.name);
    const price = eff(p);
    const src = priceSourceOf(p);
    const fallback = src !== 'board';
    const v = Math.round(N - price);
    const cuff = cuffOf.get(p.name) || null;
    const gates = playerGates(gctx, p);
    // Warnings: plain facts about this pick, each naming its source.
    const warnings = [];
    if (fallback) warnings.push(priceWords(p, teams).replace(/^no ADP · /, 'no FFC ADP · '));
    const against = priceSourceWords(p);
    const reach = -v > reachPicks;
    if (reach) warnings.push(`reach of ${-v} picks (${r1(-v / teams)} rounds) against his ${against || `unpriced placeholder ${unpriced}`}`);
    const teamChange = p.teamBoard
      ? `team changed: the FFC board says ${p.teamBoard}; ${p.teamSrc && p.teamSrc !== 'ffc' ? `${p.teamSrc}${p.teamAsof ? ' ' + p.teamAsof : ''}` : 'a newer source'} says ${p.team}`
      : (p.teamConflict && p.teamConflict.length
        ? `team sources disagree: ${p.team} (${p.teamSrc || 'board'}) vs ${p.teamConflict.map(c => `${c.team} (${c.src}${c.asof ? ' ' + c.asof : ''})`).join(', ')}`
        : null);
    if (teamChange) warnings.push(teamChange);
    const clash = p.bye ? myStarters.filter(q => q.name !== p.name && String(q.bye) === String(p.bye)) : [];
    if (clash.length) {
      warnings.push(`bye week ${p.bye}, same as your starter${clash.length > 1 ? 's' : ''} ` +
        `${clash.map(q => `${q.name} (${q.pos})`).join(', ')} (byes from the board)`);
    }
    if (p.injury && p.injury.status) {
      warnings.push(`injury designation: ${p.injury.status}${p.injury.src ? ` (${p.injury.src}${p.injury.asof ? ', ' + p.injury.asof : ''})` : ''}`);
    }
    const vs = v >= 0 ? `value ${v} pick${v === 1 ? '' : 's'}`
      : `reach ${-v} pick${v === -1 ? '' : 's'}` + (-v >= teams ? ` (${r1(-v / teams)} rounds)` : '');
    const myBackup = p.pos === 'RB' ? (() => { const r = roomOf(p); return r[r.indexOf(p) + 1] || null; })() : null;
    const row = {
      name: p.name, pos: p.pos, team: p.team, bye: p.bye || null,
      boardRank: !fallback && p.rankNum < 9999 ? String(p.rank) : null,
      price: typeof p.price === 'number' ? r1(p.price) : null, priceSrc: src, orderKey: orderKey(p),
      fallback, priceText: fallback ? priceWords(p, teams) : `#${p.rank} · FFC ADP ${r1(price)}`,
      valuePicks: v, vs, reach,
      label: roleLabel(p, R.labels, data.prevSeason || null), backup: cuff ? `backs up your ${cuff}` : null, depth: role(p),
      hisBackup: myBackup ? { name: myBackup.name, state: taken.has(myBackup.name)
        ? (mine.some(m => m.name === myBackup.name) ? 'yours' : 'gone') : 'available' } : null,
      teamChange, gates: gates.map(g => g.text), gateIds: gates.map(g => g.id), warnings, injury: p.injury || null, sameBye: clash.map(q => q.name),
    };
    memo.set(p.name, row);
    return row;
  }
  // Board order: price (FFC ADP, else the fallback price the row names),
  // then name. Nothing else orders the card.
  const order = (a, b) => ((a.orderKey ?? unpriced) - (b.orderKey ?? unpriced)) || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0);

  // The slate: the first few at each position, and your running backs'
  // direct backups. Roster is context, never a filter.
  const quotas = C.slate || { RB: 3, WR: 3, QB: 2, TE: 2 };
  const allRows = atPick.filter(p => p.pos in quotas || p.pos in starters).map(rowFor).sort(order);
  const chosen = new Map();
  const per = {};
  for (const row of allRows) {
    if (!(row.pos in quotas) || (per[row.pos] || 0) >= quotas[row.pos]) continue;
    per[row.pos] = (per[row.pos] || 0) + 1;
    chosen.set(row.name, row);
  }
  for (const name of cuffOf.keys()) {
    const p = byName.get(name);
    if (p && !taken.has(name) && !preNames.has(name)) chosen.set(name, rowFor(p));
  }
  let rows = [...chosen.values()].sort(order);

  const fieldOpen = ['QB', 'RB', 'WR', 'TE', 'FLEX'].filter(pos => open[pos]);
  const tailOpen = tail.filter(pos => open[pos]);
  const posWord = pos => (pos === 'DST' ? 'D/ST' : pos === 'FLEX' ? 'flex' : pos);
  const openList = [...fieldOpen, ...tailOpen];
  const openInfo = openTotal ? {
    positions: Object.fromEntries(openList.map(pos => [pos, open[pos]])), total: openTotal, picksLeft: myLeft,
    text: `Open starting spots: ${openList.map(pos => posWord(pos) + (open[pos] > 1 ? ` ×${open[pos]}` : '')).join(', ')}` +
      (unknownMine.length ? ` (position unknown, not counted: ${unknownMine.join(', ')})` : '') +
      ` · ${myLeft} pick${myLeft === 1 ? '' : 's'} left`,
  } : null;
  const fillable = r => !r.placeholder && (open[r.pos] > 0 || (open.FLEX > 0 && FLEX_POSITIONS.includes(r.pos)));
  // The best option at every open spot is always among the rows.
  const fills = new Set();
  for (const pos of ['QB', 'RB', 'WR', 'TE']) {
    if (!open[pos]) continue;
    const best = allRows.find(r => r.pos === pos);
    if (best) fills.add(best.name);
  }
  if (open.FLEX && !open.RB && !open.WR) {
    const best = allRows.find(r => FLEX_POSITIONS.includes(r.pos));
    if (best && !fills.has(best.name)) fills.add(best.name);
  }
  for (const name of fills) if (!chosen.has(name)) rows.push(allRows.find(r => r.name === name));
  rows.sort(order);

  const forcedOn = gateFillStartingSlots(R, openTotal, myLeft);
  const forced = forcedOn ? openList : [];
  const kdRows = forcedOn ? tailOpen.map(pos => ({
    name: pos === 'DST' ? 'D/ST' : 'Kicker', pos, placeholder: true, team: null, bye: null, boardRank: null,
    price: null, priceSrc: 'none', fallback: false, priceText: 'not on this board', valuePicks: null, vs: '',
    reach: false, label: null,
    backup: null, hisBackup: null, teamChange: null, gates: [], gateIds: [], warnings: [],
    reason: `forced: ${myLeft} pick${myLeft === 1 ? '' : 's'} left for ${openList.map(posWord).join(' + ')} — ` +
      (pos === 'DST' ? 'take the defense facing the lowest week-1 opponent implied total; the board carries no D/ST list, check the weekly tool\'s saved lines'
        : 'any kicker; the board carries no kicker list') +
      (unknownMine.length ? ` — you may already have one: set the position of ${unknownMine.join(', ')}` : ''),
  })) : [];

  // The top recommendation: the first row (board order) that every enabled
  // gate allows. A forced or deadline pick chooses only among the open
  // position(s); if every option there is gated, the first one goes and
  // the row says "overridden".
  const can = r => !r.gates.length;
  let topWhy = '';
  let top = null;
  let overridden = false;
  const pickAmong = (cands) => {
    const clean = cands.find(can);
    overridden = !clean;
    return clean || cands[0] || null;
  };
  const deadlines = forcedOn ? [] : deadlinePositions(R, open, round);
  if (forcedOn && fieldOpen.length) {
    top = pickAmong(allRows.filter(fillable));
    if (!top) {
      // The board has nobody left at an open starting position: say so with
      // a generic row, like K and D/ST, instead of recommending nothing.
      const pos = fieldOpen[0];
      top = { name: `Any ${posWord(pos)}`, pos, placeholder: true, team: null, bye: null, boardRank: null,
        price: null, priceSrc: 'none', fallback: false, priceText: 'none left on this board', valuePicks: null, vs: '',
        reach: false, label: null,
        backup: null, hisBackup: null, teamChange: null, gates: [], gateIds: [], warnings: [],
        reason: `forced: ${myLeft} pick${myLeft === 1 ? '' : 's'} left for ${openList.map(posWord).join(' + ')} — nobody at ${posWord(pos)} is left on this board; take any ${posWord(pos)} from the draft room` };
      kdRows.unshift(top);
      topWhy = top.reason.split(' — ')[0] + ` — no ${posWord(pos)} left on this board`;
    } else {
      topWhy = `forced: ${myLeft} pick${myLeft === 1 ? '' : 's'} left for ${openTotal} open starting slot${openTotal === 1 ? '' : 's'} ` +
        `(${openList.map(posWord).join(', ')}) — the first on your board at an open ${posWord(open[top.pos] ? top.pos : 'FLEX')}` +
        (overridden && top.gates.length ? ' (every option there is held back by a gate)' : '');
    }
  } else if (forcedOn) {
    top = kdRows[0];
    topWhy = kdRows[0].reason.split(' — ')[0] +
      (unknownMine.length ? ` — you may already have one: set the position of ${unknownMine.join(', ')}` : '');
  } else if (deadlines.length) {
    const pos = deadlines[0];
    top = pickAmong(allRows.filter(r => r.pos === pos));
    if (top) {
      const id = pos === 'QB' ? 'qb_by_round' : 'te_by_round';
      topWhy = `no ${posWord(pos)} yet in round ${round} — gate ${id}: have your ${posWord(pos)} by round ${ruleParam(R, id, 'round', '?')}`;
    }
  } else {
    // The first player on the whole board that every gate allows (not just
    // the first on the slate: the slate can hide a cheaper clean player
    // behind gated ones at his position).
    top = allRows.find(can) || null;
    if (top && !rows.includes(top)) { rows.push(top); rows.sort(order); }
    const noneClean = !top;
    // Late in a draft the board's ADP sample can run dry: then the first
    // player held back ONLY by "no FFC ADP" goes first, and the card says so.
    const onlyUnpriced = r => r.gateIds.length && r.gateIds.every(id => id === 'unranked_not_first');
    let relaxed = false;
    if (!top) {
      top = allRows.find(onlyUnpriced) || null;
      relaxed = Boolean(top);
      if (top && !rows.includes(top)) { rows.push(top); rows.sort(order); }
    }
    if (!top) top = rows[0] || null;
    if (!top) {
      topWhy = forcedOn ? '' : `nobody is left on the board to rank: the card has no player until your forced K/D-ST picks (${myLeft} pick${myLeft === 1 ? '' : 's'} left, ${openTotal} open slot${openTotal === 1 ? '' : 's'}) — take any player from the draft room`;
    }
    if (top) {
      const skipped = rows.slice(0, rows.indexOf(top));
      topWhy = relaxed ? 'first on your board with a price: nobody left with an FFC ADP passes the gates, so the first fallback-priced player goes first'
        : noneClean ? 'first on your board; no available player passes every gate'
        : skipped.length ? `first on your board that may go first; above him: ${skipped.slice(0, 3).map(r => `${surname(r.name)} (${r.gates[0].split(' — ')[0]})`).join(', ')}${skipped.length > 3 ? ` and ${skipped.length - 3} more` : ''}`
        : 'first on your board';
    }
  }
  // A top whose position's starting slots are all filled: say so (with the
  // backup gates off, board order takes him when he is next).
  if (top && !top.placeholder && !FLEX_POSITIONS.includes(top.pos) && (myCounts[top.pos] || 0) >= (starters[top.pos] || 0) &&
      (starters[top.pos] || 0) > 0) {
    top = Object.assign({}, top, { warnings: [...top.warnings,
      `your ${top.pos} slot${starters[top.pos] > 1 ? 's are' : ' is'} filled (${myCounts[top.pos]} on your roster); he is next on your board`] });
  } else if (top && !top.placeholder && FLEX_POSITIONS.includes(top.pos) && !openSlots.includes(top.pos) && !openSlots.includes('FLEX')) {
    top = Object.assign({}, top, { warnings: [...top.warnings,
      `your ${top.pos} and flex slots are filled (${myCounts[top.pos]} ${top.pos}s on your roster); he is next on your board`] });
  }
  if (top && !top.placeholder) rows = [top, ...kdRows, ...rows.filter(r => r.name !== top.name)];
  else rows = [...kdRows, ...rows];
  rows = rows.map((r, i) => Object.assign({}, r, { n: i + 1 }));
  if (top && !top.placeholder && rows[0].gates.length) {
    const why = forcedOn || deadlines.length ? `the open ${posWord(open[top.pos] ? top.pos : 'FLEX')} slot must be filled`
      : rows[0].gateIds.every(id => id === 'unranked_not_first') ? 'nobody left passes the gates with an FFC ADP'
        : 'no available player passes every gate';
    rows[0] = Object.assign({}, rows[0], { gates: rows[0].gates.map(g => `overridden — ${why}: ${g}`) });
  }

  // The menu you see: player rows in board order, with no first choice.
  const takenAt = new Map([...taken].map(name => [name, Infinity]));
  picks.forEach((x, i) => takenAt.set(x.name, i + 1));
  const mineNames = new Set(mine.map(m => m.name));
  const menu = menuPlayers(players, { quotas, takenAt, made, start: turn.start, goneBy: p => chance(p, N) }).map(p => {
    const r = rowFor(p);
    const at = takenAt.get(p.name);
    return { name: r.name, pos: r.pos, team: r.team, bye: r.bye, boardRank: r.boardRank, priceText: r.priceText,
      label: r.label, injury: r.injury, fit: fitOf(r.pos), backup: cuffOf.get(p.name) || null, depth: r.depth,
      goneNext: at === undefined ? r3(chance(p, left.next)) : null, goneLater: at === undefined ? r3(chance(p, left.later)) : null,
      sameBye: r.sameBye, facts: r.warnings.filter(w => !/^(injury designation|bye week)/.test(w)),
      taken: at === undefined ? null : { pick: at, mine: mineNames.has(p.name) } };
  });
  for (const f of Object.values(left.positions)) {
    for (const k of ['goneByNext', 'goneByLater']) f[k] = r3(f[k]);
    for (const c of [f.grade, f.tier2, f.lead]) if (c) c.later = r3(c.later);
  }

  const fallbackOnCard = rows.filter(r => r.fallback && !r.placeholder);
  const srcCount = {};
  for (const r of fallbackOnCard) srcCount[r.priceSrc] = (srcCount[r.priceSrc] || 0) + 1;
  const orderText = `Order: your board (${boardWord}), then name.` + (fallbackOnCard.length
    ? ` ${fallbackOnCard.length} row${fallbackOnCard.length === 1 ? ' has' : 's have'} no FFC ADP and ${fallbackOnCard.length === 1 ? 'is' : 'are'} placed by ` +
      `${Object.entries(srcCount).map(([s, n]) => `${PRICE_SRC_LABEL[s] || s} (${n})`).join(', ')}, as ${fallbackOnCard.length === 1 ? 'its row says' : 'each row says'}.` : '');
  const src = data.rankSources || {};
  const fmtKey = { STD: 'standard', '0.5PPR': 'half-ppr', PPR: 'ppr' }[data.format || settings.scoring || 'STD'];
  const sample = (src.formats && src.formats[fmtKey]) || null;
  const ruleList = ((R.raw.rules) || []).filter(r => r.kind === 'gate' || r.kind === 'display');
  const card = Object.assign(base, {
    pick: N, round, roundPick: N - (round - 1) * teams, onClock, preview: !onClock, made,
    unknownPicks, pickMath: settings.pickMath || (owners ? 'pick list' : 'straight snake'), pickSource: settings.pickSource || 'counted',
    follow: followIn ? follow : null, myLeft, forced, openSlots: openInfo, order: orderText,
    top: top ? top.name : null, topWhy,
    turn, menu, left, have: Object.fromEntries(LEFT_POSITIONS.map(pos => [pos, myCounts[pos] || 0])),
    // Chances were fitted on one 12-team standard league.
    fittedHere: teams === 12 && (data.format || settings.scoring || 'STD') === 'STD',
    rows, sim: { before: pre.map(x => x.name) },
    roster: Object.keys(myCounts).sort((a, b) => (POSITION_ORDER[a] || 9) - (POSITION_ORDER[b] || 9))
      .map(pos => `${pos} ${myCounts[pos]}`).join(', ') + (unknownMine.length ? `${Object.keys(myCounts).length ? ', ' : ''}position unknown ${unknownMine.length}` : ''),
    footer: {
      board: sample ? `${src.board_source || 'FFC'} ${sample.teams}-team ${sample.type} mocks, ${sample.start_date} to ${sample.end_date} (${sample.total_drafts} drafts)`
        : (src.board_source || 'board source unknown'),
      boardAsof: src.fetched_at || null,
      contentHash: data.contentHash ? String(data.contentHash).replace(/^sha256:/, '').slice(0, 12) : null,
      botsShort: { espn: 'ESPN ADP rank', sleeper: 'Sleeper rank', price: 'the board price', blend: 'the FFC/ESPN average' }[bots.rankSource] || String(bots.rankSource),
      bots: `${{ espn: 'ESPN overall ADP', sleeper: 'Sleeper rank', price: 'board price',
        blend: 'the average of FFC ADP and ESPN ADP rank (ESPN alone where FFC has no price)' }[bots.rankSource] || bots.rankSource} order, ${bots.algo === 'ba' ? 'best available' : 'need-aware'} (fixed by the rules file)`,
      rules: (R.raw.version || 'none') + (R.raw.overrides && R.raw.overrides.length
        ? ` + your switches (${R.raw.overrides.map(o => `${o.id} ${o.enabled ? 'on' : 'off'}`).join(', ')})` : ''),
      enabled: ruleList.filter(r => r.enabled).map(r => r.id),
      disabled: ruleList.filter(r => !r.enabled).map(r => r.id),
      gates: ruleList.map(r => ({ id: r.id, kind: r.kind, on: Boolean(r.enabled), evidence: r.evidence || '' })),
    },
  });

  // The pre-pick check: the same rows, for any player you select.
  function check(name) {
    const p = byName.get(name);
    if (!p) {
      return { name, pick: N, unknown: true, clean: false,
        items: [{ k: 'info', t: 'Not on this board (a K, a D/ST or a player outside it) — no price to check.' }] };
    }
    const gone = taken.has(name);
    const row = rowFor(p);
    const items = [];
    if (gone) items.push({ k: 'warn', t: 'Already drafted.' });
    for (const w of row.warnings) items.push({ k: 'warn', t: w });
    const against = priceSourceWords(p);
    if (against && !row.reach) {
      const off = Math.abs(row.valuePicks);
      items.push({ k: 'info', t: `Pick ${N} is ${off ? `${off} pick${off === 1 ? '' : 's'} ${row.valuePicks > 0 ? 'after' : 'before'}` : 'level with'} his ${against}.` });
    }
    const away = gone ? '' : goneText({ goneNext: chance(p, left.next), goneLater: chance(p, left.later) }, left);
    if (away) items.push({ k: 'info', t: `Chance he is gone: ${away}.` });
    items.push({ k: 'info', t: `Depth chart by price: ${row.depth}.` });
    const after = (myCounts[p.pos] || 0) + 1;
    const capN = (ruleParam(R, 'roster_caps', 'caps', ROSTER_CAPS) || {})[p.pos] || ROSTER_CAPS[p.pos] || 6;
    const startsN = starters[p.pos] || 0;
    items.push({ k: 'info', t: `${after} ${p.pos}${after === 1 ? '' : 's'} on your roster after this pick; your lineup starts ${startsN} ${p.pos}` +
      `${FLEX_POSITIONS.includes(p.pos) ? ` plus ${flexSlots} ${FLEX_POSITIONS.join('/')} flex` : ''} (usual cap ${capN}${after > capN ? ' — over it' : ''}).` });
    const sameBye = p.bye ? mine.map(m => byName.get(m.name)).filter(q => q && q.name !== p.name && String(q.bye) === String(p.bye)
      && !myStarters.some(s => s.name === q.name)).map(q => surname(q.name)) : [];
    if (sameBye.length) items.push({ k: 'info', t: `Bye ${p.bye}, the same week as your bench ${sameBye.join(', ')}.` });
    if (row.backup) items.push({ k: 'info', t: `He ${row.backup} (depth chart by price on the board).` });
    if (row.hisBackup) items.push({ k: 'info', t: `His backup on the board: ${row.hisBackup.name} (${row.hisBackup.state}).` });
    if (fillable(row)) items.push({ k: 'ok', t: `Fills an open starting spot (${open[p.pos] ? posWord(p.pos) : 'flex'}).` });
    const at = rows.findIndex(r => r.name === name);
    const ahead = atPick.filter(q => q !== p && byPrice(q, p) < 0).length;
    items.push({ k: 'info', t: `${ahead} available player${ahead === 1 ? ' is' : 's are'} ahead of him on your board.` });
    return { name: p.name, pos: p.pos, team: p.team, pick: N, onClock, cardRank: at >= 0 ? at + 1 : null,
      clean: !items.some(i => i.k === 'warn'), items };
  }
  return { card, check };
}

function decisionCard(state, data, settings, rules) {
  return cardEngine(state, data, settings, rules).card;
}
function prePickCheck(state, data, settings, rules, name) {
  return cardEngine(state, data, settings, rules).check(name);
}

// After his pick lands: did he take the card's top recommendation?
function divergenceFor(card, took, tookPos, check) {
  if (!card || !card.top || !took) return null;
  const topRow = card.rows[0];
  if (took === card.top) return null;
  // A forced K or D/ST taken is never a divergence; nor is an off-board
  // name of unknown position on a forced K/D-ST turn (the feed did not say
  // which, and the card cannot tell a kicker from anything else).
  const okPos = topRow && topRow.placeholder ? (topRow.pos === 'FLEX' ? ['RB', 'WR', 'UNK'] : [topRow.pos, 'UNK']) : [];
  if (topRow && topRow.placeholder && okPos.includes(normPos(tookPos || 'UNK'))) return null;
  const k = card.rows.findIndex(r => r.name === took);
  const warnings = check ? check.items.filter(i => i.k === 'warn' && i.t !== 'Already drafted.').map(i => i.t) : [];
  return { pick: card.pick, took, top: card.top, rank: k >= 0 ? k + 1 : null, warnings,
    text: `You took ${took}; the card had ${card.top} first (${took} was ${k >= 0 ? `#${k + 1} on the card` : 'not on the card'})` +
      (warnings.length ? ` — ${warnings.join(' · ')}` : '') };
}

/* ---------- card HTML (pure: same card + ui -> same bytes) ---------- */
const htmlOf = s => escapeHtml(String(s == null ? '' : s));

// The one dated line from his brief that goes on the menu: his availability
// first (the only news that held up in a backtest), then a report, then last
// season's role. Reddit gems did no better than chance, so they are only in
// his tab.
function briefFact(brief) {
  if (!brief) return null;
  const facts = brief.facts || [];
  const reports = facts.filter(f => f.k === 'report').sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0));
  return facts.find(f => f.k === 'status') || reports[0] || facts.find(f => f.k === 'role') || facts.find(f => f.k === 'changed') || null;
}
// What the status check covers, for the prompt and the player tab.
function statusScope(asof) {
  return (asof ? `Checked as of ${asof} against club transaction pages, a few reviewed news reports and, when read that day, the league's rosters.` :
    'Not checked for anyone.') + ' It covers injured reserve, PUP, non-football injury, exempt, suspended, waived injured and released. ' +
    'It does not cover practice reports, questionable tags or minor injuries. No status line does not mean healthy.';
}
// No source for his availability: say so, so silence never reads as healthy.
function statusUnchecked(injury, brief) {
  return !injury && (!brief || (brief.missing || []).includes('status'));
}
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
// "2026-09-01" -> "Sep 1"; a month alone ("2026-01") says nothing useful here.
function shortDate(d) {
  const m = /^\d{4}-(\d\d)-(\d\d)/.exec(d || '');
  return m ? `${MONTHS[m[1] - 1]} ${Number(m[2])}` : '';
}
// "Out: on the commissioner's exempt list, Sep 1", or '' for everyone else.
function injuryText(injury) {
  if (!injury || !injury.status) return '';
  const day = shortDate(injury.asof);
  return `Out: ${injury.status}${day ? `, ${day}` : ''}`;
}
function injuryTitle(injury) {
  return `${injury.status}${injury.src ? ` (${injury.src}${injury.asof ? `, ${injury.asof}` : ''})` : ''}`;
}

const FIT_WORDS = {
  starts: ['starts', 'Fills an open starting spot'],
  flex: ['flex', 'Your starters at his position are set; he would fill the flex'],
  depth: ['depth', 'Your starters and flex are set; he would be on the bench'],
  backup: ['backup', 'You have your starter here; he would be on the bench'],
};

// Where the chances come from, for tooltips.
function chanceSource(card) {
  return 'Chance from where he goes on average (FFC and ESPN) and how far this league\'s drafts of 2020 and 2022-25 strayed from it. ' +
    'Of players it called about 35% to go, 33% went in those drafts and 49% in 2026.' +
    (card.fittedHere ? '' : ' These chances were fitted on one 12-team standard league, not yours.');
}

/* What a brief means at this pick: how he compares with the others at his
   position on the menu, and how he sits with your roster. At most two facts,
   no verdicts. From research/player-briefs/brief_context.cjs. */
const BRIEF_MAX = 2, BRIEF_GAP = 0.03;   // a lead under three points is not a difference
const wholePct = x => `${Math.round(100 * x)}%`;
const briefLast = n => n.replace(/\s+(?:Jr\.?|Sr\.?|II|III|IV|V)$/, '').split(' ').slice(1).join(' ') || n;
const BRIEF_METRICS = {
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
  if (b.out && up.length) out.push(`${briefLast(up[0])} is available at ${me.pos} on this card and he is not`);
  // 2. The first 2025 number on which he leads or trails every healthy peer.
  if (!b.out && b.cmp.games >= 4) {
    for (const [k, label] of BRIEF_METRICS[me.pos] || []) {
      const rated = up.filter(n => briefs[n].cmp[k] !== undefined && briefs[n].cmp.games >= 4);
      if (rated.length < 2 || b.cmp[k] === undefined) continue;
      const vals = rated.map(n => briefs[n].cmp[k]);
      const hi = Math.max(...vals), lo = Math.min(...vals);
      if (b.cmp[k] - hi >= BRIEF_GAP) { out.push(`Highest 2025 ${label} of the ${rated.length + 1} ${me.pos}s here with one (${wholePct(b.cmp[k])}, next ${wholePct(hi)})`); break; }
      if (lo - b.cmp[k] >= BRIEF_GAP) { out.push(`Lowest 2025 ${label} of the ${rated.length + 1} ${me.pos}s here with one (${wholePct(b.cmp[k])}, next ${wholePct(lo)})`); break; }
    }
  }
  // 3. Same offence as someone already on the roster (a shared job or a stack).
  const mates = rosterNames.filter(n => board[n] && me.team && me.team !== 'FA' && board[n].team === me.team);
  if (mates.length) out.push(`Same offence as your ${mates.map(n => `${briefLast(n)} (${board[n].pos})`).join(' and ')}`);
  // 4. A teammate at his position is also on this card.
  const twin = peers.find(n => board[n].team === me.team);
  if (twin) out.push(`${briefLast(twin)} from the same ${me.pos} room is on this card too`);
  return out.slice(0, BRIEF_MAX);
}

/* The position table: four fixed rows of facts beside the menu. It never
   orders or picks anything. */
function renderLeftHtml(card) {
  const e = htmlOf;
  const L = card.left;
  const later = L.later;
  const row = pos => {
    const f = L.positions[pos];
    const have = `<td class="dc-num">${card.have[pos]}</td>`;
    const head = `<th scope="row"><span class="pos-chip pos-${pos}">${pos}</span></th>`;
    if (!f.best) return `<tr>${head}${have}<td colspan="3" class="muted">no one with an ADP left</td></tr>`;
    const gone = later === null ? '' : goneText({ goneNext: f.goneByNext, goneLater: f.goneByLater }, L);
    const lines = tierLeft(pos, f, later).map(t =>
      `<div${t.share > 0 ? ` style="--share:${t.share.toFixed(2)}"` : ''} title="${e(t.title)}">${e(t.label)}: ${e(t.count)}</div>`).join('');
    return `<tr>${head}${have}` +
      `<td><b>${e(f.best)}</b> <span class="muted">${priceNum(f.bestAdp)}</span>` +
      (gone ? `<div class="dc-gone" title="${e(chanceSource(card))}">gone: ${e(gone)}</div>` : '') + '</td>' +
      (later === null ? '' : `<td>${f.likelyLater ? e(f.likelyLater) : '<span class="muted">no one likely</span>'}</td>`) +
      `<td class="dc-left">${lines}</td></tr>`;
  };
  return '<table class="dc-left-table"><thead><tr><th></th><th title="On your roster now">Have</th>' +
    '<th title="The next one on your board who can play, his ADP, and the chance he is gone">Next up</th>' +
    (later === null ? '' : `<th title="The first player on your board whose own chance of still being there is at least even">Likely still there at #${later}</th>`) +
    `<th title="Players left in the top group by ADP: as many as the league can start at the position. Players who are out are not counted.">Left now${later === null ? '' : ` → by #${later}`}</th>` +
    `</tr></thead><tbody>${LEFT_POSITIONS.map(row).join('')}</tbody></table>`;
}

/* The menu: ten players, one line of facts each, no first choice. */
function renderMenuHtml(card, ui = {}) {
  const e = htmlOf;
  const L = card.left;
  const briefs = ui.briefs || {};
  const haveBriefs = Object.keys(briefs).length > 0;
  // The picks a chance is given for: both when others pick in between.
  const ends = L.later === null ? [] : L.pair && L.next > L.pick + 1
    ? [['goneNext', L.next], ['goneLater', L.later]] : [['goneLater', L.later]];
  const lines = r => {
    const fact = briefFact(briefs[r.name]);
    // What changed is dated by its source, not by the day it happened.
    const day = fact && fact.k !== 'changed' ? shortDate(fact.date) : '';
    return (r.facts.length ? `<div class="dc-fact">${e(r.facts.join(' · '))}</div>` : '') +
      (fact ? `<div class="dc-brief" title="${e(fact.t)} (${e(fact.src)}${fact.date ? ', ' + e(fact.date) : ''})">${day ? `${e(day)}: ` : ''}${e(fact.t)}</div>` : '');
  };
  const row = (r, first) => {
    const cls = [first ? 'dc-first' : '', r.taken ? 'dc-taken' : '', ui.selected === r.name ? 'dc-sel' : ''].filter(Boolean).join(' ');
    const head = `<tr data-name="${e(r.name)}"${cls ? ` class="${cls}"` : ''} tabindex="-1">` +
      `<td>${first ? `<span class="pos-chip pos-${e(r.pos)}">${e(r.pos)}</span>` : `<span class="sr-only">${e(r.pos)}</span>`}</td>` +
      `<td class="dc-player"><b class="dc-name">${e(r.name)}</b> <span class="muted">${e(r.team || '')}${!r.taken && r.sameBye.length ? `, bye ${e(r.bye)} same as ${e(r.sameBye.map(surname).join(', '))}` : ''}</span>`;
    const unknown = !r.injury && haveBriefs && statusUnchecked(r.injury, briefs[r.name]) ? ' <span class="muted dc-unchecked">status not checked</span>' : '';
    if (r.taken) return `${head}</td><td colspan="${3 + ends.length}" class="muted">${r.taken.mine ? 'yours' : 'taken'}, #${r.taken.pick}</td></tr>`;
    const label = r.label && r.label.kind !== 'balanced' ? r.label : null;
    const [fit, why] = r.backup ? [`backs up ${surname(r.backup)}`, `Next behind your ${r.backup} on the depth chart, by price`] : FIT_WORDS[r.fit];
    return `${head}${unknown}${lines(r)}</td><td class="dc-num dc-rank">${r.boardRank ? e(r.boardRank) : '—'}</td>` +
      `<td${label ? ` title="${e(label.why)}"` : ''}>${label ? e(label.kind) : ''}</td><td title="${e(why)}">${e(fit)}</td>` +
      ends.map(([k], i) => `<td class="dc-num${i < ends.length - 1 ? ' dc-soon' : ''}">${r[k] === null ? '—' : pctShort(r[k])}</td>`).join('') + '</tr>';
  };
  // Those who are out share one line at the end of their block.
  const outRow = (outs, first) => {
    const pos = outs[0].pos;
    const name = r => `<button type="button" class="dc-outname${ui.selected === r.name ? ' dc-sel' : ''}" data-name="${e(r.name)}" ` +
      `title="${e(`${r.name}: ${injuryTitle(r.injury)}${r.taken ? `; taken, #${r.taken.pick}` : ''}`)}">${r.taken ? `<s>${e(surname(r.name))}</s>` : e(surname(r.name))}</button>`;
    return `<tr class="dc-outs${first ? ' dc-first' : ''}"><td>${first ? `<span class="pos-chip pos-${e(pos)}">${e(pos)}</span>` : ''}</td>` +
      `<td colspan="${4 + ends.length}"><span class="dc-out">Out:</span> ${outs.map(name).join(', ')}` +
      `${outs.length === 1 ? `<span class="dc-out">, ${e(injuryText(outs[0].injury).replace(/^Out: /, ''))}</span>` : ''}</td></tr>`;
  };
  const body = LEFT_POSITIONS.map(pos => {
    const at = card.menu.filter(r => r.pos === pos);
    const playing = at.filter(r => !r.injury), outs = at.filter(r => r.injury);
    return playing.map((r, i) => row(r, i === 0)).join('') + (outs.length ? outRow(outs, !playing.length) : '');
  }).join('');
  return '<table class="dc-table"><thead><tr><th></th><th>Player</th><th class="dc-num dc-rank" title="Rank on your board">Rank</th>' +
    '<th title="Read off the depth chart by price and last season\'s games. Blank when it is neither.">Role</th>' +
    '<th title="What he would be on your roster today">For you</th>' +
    ends.map(([, n], i) => `<th class="dc-num${i < ends.length - 1 ? ' dc-soon' : ''}" title="${e(chanceSource(card))}">Gone by&nbsp;#${n}</th>`).join('') +
    `</tr></thead><tbody>${body}</tbody></table>` +
    (haveBriefs ? '' : '<p class="dc-nobriefs muted">Injury status not checked for anyone: there are no player briefs in this copy.</p>');
}

// Kickers and defenses are not on this board, so the card only says what to do.
const TAIL_ADVICE = {
  K: 'K: any kicker.',
  DST: 'D/ST: the defense whose week 1 opponent has the lowest implied total.',
};
function openSpotsHtml(card) {
  const o = card.openSlots;
  if (!o) return '';
  const e = htmlOf;
  if (!card.forced.length) return `<div class="dc-open">${e(o.text)}</div>`;
  const tail = card.forced.map(pos => TAIL_ADVICE[pos]).filter(Boolean).join(' ');
  return `<div class="dc-open dc-open-forced">${e(o.text)}. Every pick left has to fill one of these.${tail ? ' ' + e(tail) : ''}</div>`;
}

function renderCardHtml(card, ui = {}) {
  const e = htmlOf;
  if (!card || card.problem) {
    return `<p class="dc-empty muted">${card && card.problem === 'done' ? 'Your last pick has been made.' :
      'Set your draft slot (Settings → Draft) to see your options at each pick.'}</p>`;
  }
  const source = `Pick number: ${card.pickSource === 'room' ? 'from the draft room' : 'counted from the feed (not confirmed by the room)'}` +
    ` · whose pick: ${card.pickMath || 'straight snake'}`;
  const n = card.unknownPicks;
  return `<div class="dc-head"><b id="dc-title" title="${e(source)}">${e(turnText(card.turn, card.made))}</b>` +
    (n ? ` <span class="dc-unknown" role="alert">Up to ${n} more may be gone: ${n} pick${n === 1 ? '' : 's'} the feed did not show.</span>` : '') +
    (ui.unsupported ? `<div class="dc-unknown">These counts and spots leave out ${e(ui.unsupported)}, which this tool does not support.</div>` : '') +
    openSpotsHtml(card) + '</div>' +
    `<div class="dc-scroll">${renderLeftHtml(card)}${renderMenuHtml(card, ui)}</div>`;
}

/* One player's facts at this pick, for the player tab: the check, then what
   his brief says and how he compares with the others on the menu. */
function renderCheckHtml(check, { brief = null, context = [], unchecked = false } = {}) {
  const e = htmlOf;
  const link = url => (url && /^https:\/\//.test(url) ? ` <a href="${e(url)}" target="_blank" rel="noopener">source ↗</a>` : '');
  const briefItems = (unchecked ? '<li class="ck-unchecked">Injury status not checked.</li>' : '') + (brief ? [
    ...brief.facts.map(f => `<li>${e(f.t)} <span class="muted">${e(f.src)}${f.date ? ', ' + e(f.date) : ''}</span>${link(f.url)}</li>`),
    brief.question ? `<li><i>${e(brief.question)}</i></li>` : ''].join('') : '');
  return (check ? `<div class="pc-check"><h4>At pick ${check.pick}</h4><ul>` +
    check.items.map(i => `<li class="ck-${e(i.k)}">${e(i.t)}</li>`).join('') +
    context.map(t => `<li>${e(t)}.</li>`).join('') + '</ul></div>' : '') +
    (briefItems ? `<div class="pc-brief"><h4>What is known</h4>${brief && brief.why ? `<p class="pc-why">${e(brief.why)}</p>` : ''}<ul>${briefItems}</ul></div>` : '');
}

/* ---------- Ask AI as commentary on the card (pure parts) ---------- */
// The menu and the position table in plain lines, each fact with its source.
function cardPromptRows(card, briefs = {}) {
  return card.menu.filter(r => !r.taken).map(r => {
    const gone = goneText(r, card.left);
    const brief = briefs[r.name];
    const parts = [r.boardRank ? `board #${r.boardRank}, ${r.priceText.split(' · ')[1]}` : r.priceText,
      r.injury ? `OUT: ${injuryTitle(r.injury)}` : statusUnchecked(r.injury, brief) ? 'injury status not checked' : null,
      r.label && !r.injury ? `role shape: ${r.label.kind} (${r.label.why})` : null,
      `depth chart by price: ${r.depth}`,
      `on this roster: ${r.backup ? `backs up ${r.backup}` : FIT_WORDS[r.fit][0]}`,
      gone ? `chance he is gone: ${gone}` : null, ...r.facts,
      r.sameBye.length ? `bye ${r.bye}, same week as ${r.sameBye.join(', ')} on this roster` : null].filter(Boolean);
    return `- ${r.name} (${r.pos}, ${r.team}): ${parts.join('; ')}.` +
      (brief ? '\n' + brief.facts.filter(f => f.k !== 'gem').map(f => `    ${f.t} [${f.src}${f.date ? ', ' + f.date : ''}]`).join('\n') : '');
  }).join('\n');
}
function leftPromptRows(card) {
  const L = card.left;
  return LEFT_POSITIONS.map(pos => {
    const f = L.positions[pos];
    if (!f.best) return `- ${pos}: no one with an ADP left; the user has ${card.have[pos]}.`;
    const gone = L.later === null ? '' : `, chance gone ${goneText({ goneNext: f.goneByNext, goneLater: f.goneByLater }, L)}`;
    return `- ${pos}: the user has ${card.have[pos]}; next up ${f.best} (ADP ${priceNum(f.bestAdp)}${gone})` +
      (L.later === null ? '' : `; likely still there at #${L.later}: ${f.likelyLater || 'no one likely'}`) +
      `; left by ADP: ${tierLeft(pos, f, L.later).map(t => `${t.label}: ${t.count}`).join('; ')}` +
      (f.notCounted.length ? `; not counted, out: ${f.notCounted.join(', ')}` : '') + '.';
  }).join('\n');
}
// Carry-forward across states (the owner asked for it), never within one:
// the previous ranking quoted for a state is the answer from the state
// BEFORE it, so pressing again on the same state sends the same prompt.
function advicePrevious(adv, hash) {
  if (!adv) return null;
  if (adv.last && adv.last.hash !== hash) return adv.last;
  return adv.prior || null;
}
function adviceAfter(adv, hash, pick, ranking) {
  const cur = adv || { last: null, prior: null };
  if (!ranking || !ranking.length) return cur;
  if (cur.last && cur.last.hash === hash) return { last: { hash, pick, ranking }, prior: cur.prior };
  return { last: { hash, pick, ranking }, prior: cur.last };
}
function buildCardPrompt(card, ctx = {}) {
  const prev = ctx.previous && ctx.previous.ranking && ctx.previous.ranking.length
    ? `\n\nYour previous answer, at pick ${ctx.previous.pick}, ranked: ` +
      ctx.previous.ranking.map((r, i) => `${i + 1}. ${r}`).join(' ') +
      '. Keep that order where those players are still on the menu unless a pick or the evidence changed it, and ' +
      'if you move a player, say so in one clause.'
    : '';
  const onMenu = card.menu.filter(r => !r.taken);
  const notes = onMenu.map(r => {
    const note = (ctx.notes || {})[r.name];
    return note ? `---start ${r.name}---\n${note}\n---end ${r.name}---` : '';
  }).filter(Boolean).join('\n\n');
  const tail = card.forced.map(pos => TAIL_ADVICE[pos]).filter(Boolean).join(' ');
  return `It is pick ${card.made + 1} of the ${ctx.season || ''} fantasy draft. ` +
    `${card.settings.teams} teams, ${card.settings.rounds} rounds, slot ${card.settings.slot}, ${card.settings.scoring} scoring. ` +
    `${card.onClock ? 'The user is on the clock. ' : ''}${turnText(card.turn, card.made).replace(/^You pick/, 'The user picks')}` +
    `\n\nBelow is the MENU for this pick: the first few players at each position, in the order of the user's board (${card.order.replace(/^Order: |\.$/g, '')}). ` +
    'It is not a ranking across positions and nothing on it is a recommendation. Every line is a fact with its source.' +
    '\n\nHow to answer:\n' +
    '1. Keep the spread. Comment on every position on the menu, one or two sentences a player, and give each an ' +
    '**Upside play**, **Stable play** or **Balanced** read with the fact behind it.\n' +
    '2. Never name, suggest or rank any player who is not on the menu.\n' +
    '3. The position counts and chances say what may be left later. They are context: do not name the position with the ' +
    'fewest left as the pick, and do not tell the user which position to take.\n' +
    '4. The roster is context too. It does not remove a position from the menu.\n' +
    '5. Say plainly when a player is out, and what is not known about him.\n' +
    '6. Use only the facts and notes given. Do not invent news or projections, and do not use ESPN projections.\n' +
    '7. Finish with a numbered list under the heading "Ranking": your order of the menu\'s players, with at least one from each ' +
    'position among the first five, each "Name (POS) — Upside/Stable/Balanced, one short clause".' +
    `\n\nThe user's roster so far: ${ctx.roster || 'empty'}.` + prev +
    (ctx.custom ? `\n\nThe user adds: ${ctx.custom}` : '') +
    `\n\nINJURY STATUS: ${statusScope(ctx.briefsAsof)}` +
    `\n\nMENU (pick ${card.pick}):\n${cardPromptRows(card, ctx.briefs || {})}` +
    `\n\nWHAT IS LEFT AT EACH POSITION (${chanceSource(card)}):\n${leftPromptRows(card)}` +
    (card.openSlots ? `\n\n${card.openSlots.text}.${card.forced.length ? ` Every pick left has to fill one of these. ${tail}` : ''}` : '') +
    (notes ? `\n\nThe user's own notes on players on the menu (opinion, not verified facts):\n${notes}` : '');
}
// The cache key: every byte that goes to the model (system prompt and the
// full user prompt, which carries the card, roster, notes, briefs, previous
// ranking and the user's own text), the model, and the draft it belongs to.
function askCacheKey({ system = '', prompt = '', model = '', draft = '' } = {}) {
  return sha256Hex(canonicalJson({ draft: String(draft), model: String(model), prompt: String(prompt), system: String(system) }));
}

// Board players an answer names that are not on the menu (flagged, not hidden).
// Players the answer brings in from outside the list. One it only quotes from
// the prompt (a brief names teammates) is fine; one it ranks is not.
function namesOffCard(answer, card, allPlayers, prompt = '') {
  const on = new Set(card.menu.map(r => r.name));
  const text = String(answer || '');
  const ranked = parseRanking(text).join('\n');
  return allPlayers.filter(p => !on.has(p.name) && p.name.length > 5 && text.includes(p.name) &&
    (!prompt.includes(p.name) || ranked.includes(p.name))).map(p => p.name).sort();
}
// Shorten a note for the prompt: its "Draft take" line plus the opening.
function trimNote(note, max = 600) {
  if (!note) return '';
  const take = (note.match(/^.*Draft take:.*$/mi) || [''])[0].replace(/\*\*/g, '').trim();
  const body = note.replace(/^#.*$/gm, '').replace(/\s+/g, ' ').trim().slice(0, max);
  return take && !body.includes(take) ? `${take}\n${body}` : body;
}

/* ---------- draft log (pure parts; storage is injected) ---------- */
const LOG_SCHEMA = 'ffda-draft-log/1';
function makeDraftLog(backend, clock) {
  return {
    async append(draft, type, payload) {
      const rec = Object.assign({ schema: LOG_SCHEMA, draft, type, t: clock() }, payload || {});
      rec.seq = await backend.add(rec);
      return rec;
    },
    async all(draft) {
      const all = await backend.all();
      return all.filter(r => draft === undefined || r.draft === draft).sort((a, b) => a.seq - b.seq);
    },
    async exportJsonl(draft) { return toJsonl(await this.all(draft)); },
  };
}
function memoryLogBackend() {
  const rows = [];
  return { add: async rec => { const seq = rows.length + 1; rows.push(Object.assign({}, rec, { seq })); return seq; },
    all: async () => rows.map(r => Object.assign({}, r)) };
}
function toJsonl(events) { return events.map(e => canonicalJson(e)).join('\n') + (events.length ? '\n' : ''); }
function parseJsonl(text) {
  return String(text || '').split('\n').filter(l => l.trim()).map(l => JSON.parse(l));
}
// One row per turn of yours: what the card said, what you took, what it warned.
function auditRows(events) {
  const start = events.find(e => e.type === 'draft_start');
  const cards = new Map();
  for (const e of events) if (e.type === 'card_shown' && e.card && e.card.onClock) cards.set(e.card.pick, e.card);
  const picks = new Map();
  for (const e of events) if (e.type === 'pick') picks.set(e.overall, e);
  const div = new Map();
  for (const e of events) if (e.type === 'divergence') div.set(e.pick, e);
  const judged = new Map();
  for (const e of events) if (e.type === 'turn') judged.set(e.pick, e);
  const asks = new Map();
  for (const e of events) if (e.type === 'ask_ai') asks.set(e.pick, (asks.get(e.pick) || 0) + 1);
  // Your turns: the cards shown on your clock and the picks the feed put on
  // your roster (never snake arithmetic on the log's order).
  const turns = new Set([...cards.keys(), ...judged.keys()]);
  for (const p of picks.values()) if (p.mine) turns.add(p.overall);
  return [...turns].sort((a, b) => a - b).map(n => {
    const c = cards.get(n);
    const j = judged.get(n);
    const p = picks.get(n);
    const d = div.get(n);
    const top = j ? j.top : c ? c.top : null;
    // A divergence after the last verdict for this turn is current; a
    // later 'turn' record that agreed (a corrected feed) clears it.
    const dCur = d && (!j || d.took === j.took) ? d : null;
    return { pick: n, cardTop: top, took: p ? p.player : null,
      cardRank: dCur ? dCur.rank : (top && p && top === p.player ? 1 : null),
      warnings: dCur ? dCur.warnings : [], askAi: asks.get(n) || 0, rules: c ? c.rulesVersion : j ? j.rules : null };
  });
}

/* ========================= draft feed core (pure) =========================
   Everything the page does with extension data, as functions of plain
   state. The browser (initApp) and the hostile-input replays
   (webapp/test_feed_replay.cjs) call exactly these, in the same order:
     feedApply(core, data, ctx)   one bridge payload into the saved state
     feedDerive(core, ctx)        pick log, your roster, slot, your picks
     feedCardShown(core, card, d) remember the card shown on the clock
     feedSync(core, ctx)          pick-log events and divergence verdicts
   core: { extState, extPickedRaw, tickerDir, sleeperLog, manualPicked[],
           manualTeam[], unpicked[], posOverrides{}, divergences{},
           logged[], logEnded, cardAt{} }
   ctx:  { players (board rows, the loaded format), teams, rounds,
           draftSlot (0 = infer), cardData, cardSettings, rules } */

// A pick's position from the feed: what you set by hand, else what the
// name itself says ("Bears D/ST"), else unknown. Never guessed: an unknown
// position fills no starting slot.
function feedPos(name, overrides, feedPositions) {
  const n = String(name || '').trim();
  if (overrides && overrides[n]) return normPos(overrides[n]);
  const fp = feedPositions && feedPositions[n];
  if (fp && /^(QB|RB|WR|TE|K|DST|DEF)$/.test(String(fp).toUpperCase())) return normPos(String(fp).toUpperCase());
  if (/\bD\/ST\b|\bDST\b|\bDefense\b/i.test(n)) return 'DST';
  return 'UNK';
}

// Merge one scraped pick list (ESPN's ticker: a window of recent picks)
// into the ordered log. A name the log already has is an anchor; a new name
// goes immediately before the next anchor after it in the scrape (a pick
// that shows up late lands in its own place instead of at the end), and a
// new name with no anchor after it is the newest pick and goes at the end.
// The scrape's direction is read off the anchors — newest-first windows are
// reversed first — and remembered in `dir`.
function mergePickOrder(log, incoming, dir = null) {
  const seen = new Set();
  let names = [];
  for (const raw of incoming || []) {
    const n = String(raw == null ? '' : raw).trim();
    if (n && !seen.has(n)) { seen.add(n); names.push(n); }
  }
  const out = (log || []).slice();
  let at = new Map(out.map((n, i) => [n, i]));
  const known = names.filter(n => at.has(n)).map(n => at.get(n));
  let up = 0;
  let down = 0;
  for (let i = 1; i < known.length; i++) { if (known[i] > known[i - 1]) up++; else down++; }
  let d = dir;
  if (!d) {
    if (up !== down) d = down > up ? 'desc' : 'asc';
    else if (known.length && known.length < names.length) {
      // One anchor: new names only after it read oldest-first, only before
      // it newest-first.
      const first = names.findIndex(n => at.has(n));
      let last = -1;
      names.forEach((n, i) => { if (at.has(n)) last = i; });
      const before = first > 0;
      const after = last < names.length - 1;
      if (after && !before) d = 'asc';
      else if (before && !after) d = 'desc';
    }
  } else if (d === 'asc' && known.length >= 3 && down > 2 * up) d = 'desc';
  else if (d === 'desc' && known.length >= 3 && up > 2 * down) d = 'asc';
  if (d === 'desc') names = names.reverse();
  let added = 0;
  for (let i = 0; i < names.length; i++) {
    const n = names[i];
    if (at.has(n)) continue;
    const nextKnown = names.slice(i + 1).find(x => at.has(x));
    const pos = nextKnown !== undefined ? at.get(nextKnown) : out.length;
    out.splice(pos, 0, n);
    added++;
    at = new Map(out.map((x, j) => [x, j]));
  }
  return { log: out, added, dir: d };
}

// Sleeper sends the AVAILABLE list: picked = board minus available, a
// complete set with no order. Arrival order is kept across scrapes (a
// player who reappears — an undo — leaves); within one scrape new names go
// in board order, except your own picks, which go to your turn's place.
function mergeSleeperPicks(log, availableNames, players, mineSet, turns) {
  const derived = computePickedFromAvailable(availableNames, players);
  const set = new Set(derived);
  const kept = (log || []).filter(n => set.has(n));
  const have = new Set(kept);
  const fresh = derived.filter(n => !have.has(n));
  const mineSoFar = kept.filter(n => mineSet.has(n)).length;
  const slots = new Array(fresh.length).fill(null);
  const rest = [];
  let j = 0;
  for (const n of fresh) {
    if (mineSet.has(n) && turns) {
      const t = turns[mineSoFar + j];
      const idx = t ? t - 1 - kept.length : -1;
      j++;
      if (idx >= 0 && idx < slots.length && slots[idx] === null) { slots[idx] = n; continue; }
    }
    rest.push(n);
  }
  for (let i = 0; i < slots.length; i++) if (slots[i] === null) slots[i] = rest.shift();
  return kept.concat(slots.filter(Boolean));
}

function myTurns(slot, teams, rounds, owners = null) {
  const out = [];
  if (!(slot >= 1 && slot <= teams)) return out;
  for (let n = 1; n <= teams * rounds; n++) if (teamForPick(n, teams, owners) === slot) out.push(n);
  return out;
}
// A feed name -> board name: your confirmed alias first (null = you said
// "not on the board"), else the matcher.
function matchName(raw, players, aliases) {
  const t = String(raw == null ? '' : raw).trim();
  if (aliases && Object.prototype.hasOwnProperty.call(aliases, t)) return aliases[t] || null;
  return fuzzyMatchPlayer(t, players);
}
// A feed pick you un-picked by hand keeps its slot in the log under this
// name, so the board player counts as available and the pick count stays
// right; if the room later lists him again (another spelling, a real pick)
// he is taken again.
const UNMATCHED = ' (un-picked by you)';

// Your roster as the feed attributes it (ESPN's cells marked myTeam,
// Sleeper's roster panel) plus players you added by hand: board names where
// they match, the feed's own text otherwise.
function myRosterNames({ manualTeam = [], rosterRaw = null, players = [], aliases = {} }) {
  const names = [];
  const seen = new Set();
  const add = n => { if (n && !seen.has(n)) { seen.add(n); names.push(n); } };
  for (const n of manualTeam) add(n);
  for (const raw of rosterRaw || []) {
    const t = String(raw || '').trim();
    if (!t) continue;
    add(matchName(t, players, aliases) || t);
  }
  return names;
}

// The pick log in draft order: ticker picks (matched to the board, off-board
// names kept with their own text), Sleeper picks, manual picks; then any of
// your roster the feed never listed, at your turn's place.
function derivePickLog({ raw = [], sleeperLog = [], manualPicked = [], unpicked = [], roster = [],
  players = [], posOverrides = {}, turns = [], aliases = {}, detached = [], feedPositions = {} }) {
  const byName = new Map(players.map(p => [p.name, p]));
  const un = new Set(unpicked);
  const det = new Set(detached);
  const seen = new Set();
  const entries = [];
  const make = (name, player, src) => ({ name, player: player || null,
    pos: player ? normPos(player.pos) : feedPos(name, posOverrides, feedPositions), src });
  const push = (name, player, src) => {
    if (!name || seen.has(name) || un.has(name)) return;
    seen.add(name);
    entries.push(make(name, player, src));
  };
  for (const r of raw) {
    const t = String(r).trim();
    if (det.has(t)) { push(t + UNMATCHED, null, 'feed'); continue; }
    const m = matchName(t, players, aliases);
    if (m) push(m, byName.get(m), 'feed');
    else push(t, null, 'feed');
  }
  for (const n of sleeperLog) push(n, byName.get(n), 'sleeper');
  for (const n of manualPicked) push(n, byName.get(n), 'manual');
  const missing = roster.filter(n => !seen.has(n) && !un.has(n));
  if (missing.length) {
    orderMine(entries, roster).forEach((x, k) => {
      if (seen.has(x.name) || un.has(x.name)) return;
      seen.add(x.name);
      const at = turns[k] ? Math.min(turns[k] - 1, entries.length) : entries.length;
      entries.splice(at, 0, make(x.name, byName.get(x.name), 'roster'));
    });
  }
  return entries;
}

// Your slot: the setting, else the snake slot of the first pick in the log
// that the feed puts on your roster.
function inferSlot(entries, roster, draftSlot, teams, owners = null) {
  if (draftSlot >= 1) return Math.min(draftSlot, teams);
  const mine = new Set(roster);
  for (let i = 0; i < entries.length; i++) if (mine.has(entries[i].name)) return teamForPick(i + 1, teams, owners) || null;
  return null;
}

// Your k-th pick is your k-th roster player in draft order: the roster
// says WHO is yours, the log says in what order. Never snake arithmetic on
// arrival order.
function attributeMine(entries, roster, slot, teams, rounds, owners = null) {
  const turns = myTurns(slot, teams, rounds, owners);
  const src = new Map(entries.map(e => [e.name, e.src]));
  return orderMine(entries, roster).slice(0, turns.length).map((x, k) => ({ k, turn: turns[k], name: x.name,
    index: x.present ? x.key : null, src: src.get(x.name) || null }));
}
// Your roster in draft order: by place in the log; a name the log lacks
// goes after the last roster name before it that the log has (ESPN lists
// your picks round by round).
function orderMine(entries, roster) {
  const index = new Map(entries.map((e, i) => [e.name, i]));
  let lp = -1;
  return roster.map((n, j) => {
    if (index.has(n)) { lp = Math.max(lp, index.get(n)); return { name: n, key: index.get(n), j, present: true }; }
    return { name: n, key: lp + 0.5, j, present: false };
  }).sort((a, b) => a.key - b.key || a.j - b.j);
}

// The state when your k-th turn was on the clock: the picks before it (your
// later picks excluded) and your first k picks.
function turnState(entries, attributed, k) {
  const a = attributed[k];
  const later = new Set(attributed.slice(k).map(x => x.name));
  const prefix = entries.filter(e => !later.has(e.name)).slice(0, a.turn - 1);
  const pos = new Map(entries.map(e => [e.name, e.pos]));
  return { picks: prefix.map(e => ({ name: e.name, pos: e.pos })),
    mine: attributed.slice(0, k).map(x => ({ name: x.name, pos: pos.get(x.name) || 'UNK' })) };
}
const prefixKey = picks => sha256Hex(picks.map(p => p.name).join('\n'));

// Your picks the pick feed has not confirmed at your turn: it shows them
// somewhere else in the log (picks missing or out of order before them), or
// only your roster has them. Their turns are not judged until it does.
function feedGaps(attributed) {
  return attributed.filter(a => a.index === null || a.index !== a.turn - 1 || a.src === 'roster')
    .map(a => ({ turn: a.turn, at: a.src === 'roster' || a.index === null ? null : a.index + 1, name: a.name,
      missing: a.src === 'roster' || a.index === null ? null : a.turn - 1 - a.index }));
}
// The log is complete up to your k-th pick: the pick feed (not just your
// roster) shows him exactly at your turn.
const confirmedAtTurn = a => a.index === a.turn - 1 && a.src !== 'roster';

// Would this bridge payload put another draft's picks into the saved one?
// (the "continue or start a new draft?" prompt's trigger)
function feedProblemFor(core, data, players, numTeams, now) {
  const ext = core.extState || {};
  const incoming = {
    picked: data.picked_players && Array.isArray(data.picked_players.players) ? data.picked_players.players : null,
    roster: data.roster_players && Array.isArray(data.roster_players.players) ? data.roster_players.players : null,
    sleeperPicks: null,
  };
  const prevAvail = ext.available_players;
  const saved = {
    raw: core.extPickedRaw || [],
    roster: ext.roster_players && Array.isArray(ext.roster_players.players) ? ext.roster_players.players : [],
    sleeperPicks: null,
  };
  if (data.available_players && Array.isArray(data.available_players.players) &&
      prevAvail && Array.isArray(prevAvail.players) && prevAvail.players.length) {
    saved.sleeperPicks = computePickedFromAvailable(prevAvail.players, players).length;
    incoming.sleeperPicks = computePickedFromAvailable(data.available_players.players, players).length;
  }
  const conflict = feedConflict(saved, incoming, numTeams);
  if (conflict) return conflict;
  // A replay of last season's stored draft: old stamp, and it would add
  // names this browser doesn't have.
  const payloads = ['picked_players', 'roster_players', 'available_players'].map(k => data[k]).filter(Boolean);
  const oldAt = feedIsOld(payloads, now);
  if (oldAt) {
    const have = new Set((core.extPickedRaw || []).map(n => n.trim()));
    const adds = (incoming.picked || []).some(n => !have.has(String(n).trim())) || Boolean(data.available_players && !prevAvail);
    if (adds) return { reason: 'feedOld', at: oldAt };
  }
  return null;
}

// Would a list from a site's API or a paste, which replaces the log outright,
// put another draft's picks over the saved ones? The same draft id is the
// same draft, and a list that has every saved pick in its place loses
// nothing. Pasting again may correct up to half of an earlier paste.
function sourceConflict(core, data, ctx) {
  const info = data.draft_info;
  const list = data.picked_players;
  if (!info || !list || !list.authoritative) return null;
  const saved = feedDerive(core, ctx).entries;
  if (!saved.length) return null;
  const ext = core.extState || {};
  const was = ext.draft_info || {};
  if (info.draftId && [was.draftId, (ext.draft_source || {}).draftId].includes(info.draftId)) return null;
  const nameOf = n => matchName(n, ctx.players, core.nameAliases || {}) || String(n || '').trim();
  const lost = saved.filter((e, i) => e.name !== nameOf(list.players[i])).length;
  if (!lost || (info.via === 'paste' && was.via === 'paste' && lost <= saved.length / 2)) return null;
  return { reason: 'otherSource', via: info.via, site: info.site, draftId: info.draftId || null, incoming: list.players.length, lost };
}

// The draft room's own pick number, when the extension read it (ESPN's
// on-the-clock header): {pick, mine} or null. The pick is the one being
// made now; mine is true/false/null.
function roomClock(ext, teams) {
  const c = ext && ext.draft_clock;
  if (!c || typeof c !== 'object') {
    // No clock read: the ticker's own pick numbers, when every entry has
    // one, say how many picks the room has made.
    const pp = ext && ext.picked_players;
    const nums = pp && Array.isArray(pp.picks) ? pp.picks.map(x => x && x.pick).filter(n => Number.isInteger(n) && n > 0) : [];
    if (pp && Array.isArray(pp.picks) && nums.length && nums.length === pp.picks.length) {
      return { pick: Math.max(...nums) + 1, mine: null, team: null, at: pp.updatedAt || 0, via: pp.authoritative ? 'list' : 'ticker' };
    }
    return null;
  }
  let pick = Number.isInteger(c.pick) && c.pick > 0 ? c.pick : null;
  if (!pick && Number.isInteger(c.round) && Number.isInteger(c.roundPick) && c.round > 0 && c.roundPick > 0) {
    pick = (c.round - 1) * (c.teams || teams) + c.roundPick;
  }
  if (!pick) return null;
  return { pick, mine: c.mine === true ? true : c.mine === false ? false : null, team: c.team || null, at: c.updatedAt || 0 };
}

// Undo in the room. A pick the room takes back disappears from its ticker:
// a log name that two scrapes in a row leave out, while showing the picks
// on both sides of it (or newer ones), is removed; and when the room's pick
// number goes DOWN by k, the newest k names the ticker no longer shows are
// removed at once. A name that comes back later is merged in again.
const UNDO_STRIKES = 2;
function applyUndo(core, scrape, clockDrop) {
  const log = core.extPickedRaw || [];
  if (!log.length || !scrape.length) return [];
  let names = scrape.map(n => String(n == null ? '' : n).trim()).filter(Boolean);
  if (core.tickerDir === 'desc') names = names.slice().reverse();
  const inScrape = new Set(names);
  const idx = new Map(log.map((n, i) => [n, i]));
  const anchors = names.filter(n => idx.has(n)).map(n => idx.get(n));
  if (!anchors.length) return [];
  const lo = Math.min(...anchors);
  const strikes = Object.assign({}, core.missing || {});
  const removed = [];
  for (let i = lo; i < log.length; i++) {
    const n = log[i];
    if (inScrape.has(n)) { delete strikes[n]; continue; }
    strikes[n] = (strikes[n] || 0) + 1;
  }
  // The room's pick number went down: the newest names it no longer shows.
  if (clockDrop > 0) {
    for (let i = log.length - 1, k = clockDrop; i >= lo && k > 0; i--) {
      if (!inScrape.has(log[i])) { strikes[log[i]] = UNDO_STRIKES; k--; }
    }
  }
  core.extPickedRaw = log.filter(n => {
    if ((strikes[n] || 0) >= UNDO_STRIKES) { removed.push(n); delete strikes[n]; return false; }
    return true;
  });
  core.missing = strikes;
  return removed;
}

function feedApply(core, data, ctx) {
  let gotData = false;
  const prevClock = roomClock(core.extState, ctx.teams);
  for (const key of ['picked_players', 'roster_players', 'available_players', 'draft_clock', 'draft_info']) {
    if (data && data[key]) { core.extState = Object.assign({}, core.extState, { [key]: data[key] }); gotData = true; }
  }
  if (!gotData) return { gotData, added: 0, removed: [] };
  const from = data.picked_players;
  const info = core.extState.draft_info;
  if (from && !from.authoritative && info && info.via === 'api' && info.site !== from.site) {
    // Another site's room is adding picks: the log is no longer that draft's.
    core.extState = Object.assign({}, core.extState);
    delete core.extState.draft_info;
  }
  if (data.draft_source && data.available_players && !(core.extPickedRaw || []).length) {
    core.extState = Object.assign({}, core.extState, { draft_source: data.draft_source });   // whose available list this is
  }
  let added = 0;
  let removed = [];
  const clock = roomClock(core.extState, ctx.teams);
  const clockDrop = prevClock && clock && clock.pick < prevClock.pick ? prevClock.pick - clock.pick : 0;
  const picked = core.extState.picked_players;
  if (picked && picked.authoritative && data.picked_players) {
    // A site's own numbered pick list (draft-sources.js): it IS the log.
    const old = core.extPickedRaw || [];
    core.extPickedRaw = picked.players.slice();
    added += core.extPickedRaw.filter(n => !old.includes(n)).length;
    removed = old.filter(n => !core.extPickedRaw.includes(n));
    core.tickerDir = null;
    core.missing = {};
    if (core.detached && core.detached.length) core.detached = core.detached.filter(n => core.extPickedRaw.includes(n));
  } else if (picked && Array.isArray(picked.players) && data.picked_players) {
    // The ticker's own pick numbers, when every entry carries one, settle
    // its order outright.
    let scrape = picked.players;
    const pk = Array.isArray(picked.picks) && picked.picks.length === scrape.length &&
      picked.picks.every(x => x && Number.isInteger(x.pick)) ? picked.picks : null;
    if (pk) scrape = scrape.map((n, i) => [n, pk[i].pick]).sort((a, b) => a[1] - b[1]).map(x => x[0]);
    const m = mergePickOrder(core.extPickedRaw || [], scrape, pk ? 'asc' : (core.tickerDir || null));
    core.extPickedRaw = m.log;
    core.tickerDir = m.dir;
    added += m.added;
    removed = applyUndo(core, picked.players, clockDrop);
    // A name you un-picked that the room now shows again under another
    // spelling, or a real later pick, needs no special handling (it is a
    // new raw name); a detached raw name the room has dropped is forgotten.
    if (core.detached && core.detached.length) core.detached = core.detached.filter(n => core.extPickedRaw.includes(n));
  }
  const avail = core.extState.available_players;
  if (avail && Array.isArray(avail.players) && avail.players.length && data.available_players) {
    const roster = myRosterNames({ manualTeam: core.manualTeam, rosterRaw: core.extState.roster_players && core.extState.roster_players.players,
      players: ctx.players, aliases: core.nameAliases || {} });
    const d0 = feedDerive(core, ctx);
    const slot = inferSlot(d0.entries, roster, ctx.draftSlot, ctx.teams, d0.owners);
    const before = (core.sleeperLog || []).length;
    core.sleeperLog = mergeSleeperPicks(core.sleeperLog || [], avail.players, ctx.players, new Set(roster),
      myTurns(slot, ctx.teams, ctx.rounds, d0.owners));
    added += Math.max(0, core.sleeperLog.length - before);
    // Sleeper undo: a player you un-picked by hand who is in the available
    // list again is a normal player again, so his real pick later counts.
    if (core.unpicked && core.unpicked.length) {
      const availNow = new Set(avail.players.map(n => matchName(n, ctx.players, core.nameAliases || {})).filter(Boolean));
      const keep = core.unpicked.filter(n => !availNow.has(n));
      if (keep.length !== core.unpicked.length) core.unpicked = keep;
    }
  }
  return { gotData, added, removed };
}

function feedDerive(core, ctx) {
  const ext = core.extState || {};
  const aliases = core.nameAliases || {};
  const rosterPayload = ext.roster_players || {};
  const roster = myRosterNames({ manualTeam: core.manualTeam || [],
    rosterRaw: Array.isArray(rosterPayload.players) ? rosterPayload.players : null, players: ctx.players, aliases });
  // Positions the room gives for your own cells (ESPN), keyed by the name
  // as the roster list carries it, then as the log carries it.
  const feedPositions = {};
  const listed = ext.picked_players || {};
  for (const p of listed.authoritative ? listed.picks : []) if (p.pos) feedPositions[p.name] = p.pos;
  // Keepers parked on picks the draft has not reached: off the board, not in the count.
  const kept = (listed.kept || []).map(k => ({ name: matchName(k.name, ctx.players, aliases) || k.name, pos: k.pos || 'UNK', mine: k.mine, pick: k.pick }));
  for (const k of kept) if (k.pos !== 'UNK') feedPositions[k.name] = k.pos;
  for (const [n, pos] of Object.entries(rosterPayload.positions || {})) {
    feedPositions[n] = pos;
    const m = matchName(n, ctx.players, aliases);
    if (m) feedPositions[m] = pos;
  }
  const { owners: leagueOwners, source: ownersSource } = pickOwners(ctx.league, ctx.teams, ctx.rounds);
  const clock = roomClock(ext, ctx.teams);
  const base = { raw: core.extPickedRaw || [], sleeperLog: core.sleeperLog || [], manualPicked: core.manualPicked || [],
    unpicked: core.unpicked || [], players: ctx.players, posOverrides: core.posOverrides || {}, aliases,
    detached: core.detached || [], feedPositions };
  let entries = derivePickLog(Object.assign({}, base, { roster: [] }));
  const slot = inferSlot(entries, roster, ctx.draftSlot, ctx.teams, leagueOwners);
  // Whose pick: the league's pick list (or the snake), with the room's
  // "you're on the clock" for the current pick laid over it.
  let owners = leagueOwners;
  let pickMath = ownersSource;
  const spent = kept.filter(k => k.pick >= 1 && k.pick <= ctx.teams * ctx.rounds);
  if (spent.length) {
    owners = (leagueOwners || Array.from({ length: ctx.teams * ctx.rounds }, (_, i) => snakeTeamForPick(i + 1, ctx.teams))).slice();
    for (const k of spent) owners[k.pick - 1] = KEPT_PICK;
    pickMath += `; ${spent.length} pick${spent.length === 1 ? '' : 's'} spent on keepers`;
  }
  if (clock && slot && clock.mine !== null) {
    const n = clock.pick;
    const snakeOwner = teamForPick(n, ctx.teams, leagueOwners);
    if ((clock.mine && snakeOwner !== slot) || (!clock.mine && snakeOwner === slot)) {
      owners = (owners || Array.from({ length: ctx.teams * ctx.rounds }, (_, i) => snakeTeamForPick(i + 1, ctx.teams))).slice();
      owners[n - 1] = clock.mine ? slot : 0;
      pickMath += `; the room says pick ${n} is ${clock.mine ? 'yours' : 'not yours'}`;
    }
  }
  entries = derivePickLog(Object.assign({}, base, { roster, turns: myTurns(slot, ctx.teams, ctx.rounds, owners) }));
  const attributed = slot ? attributeMine(entries, roster, slot, ctx.teams, ctx.rounds, owners) : [];
  // The true pick count comes from the room when it says; the feed's names
  // are counted, and untrusted, when it does not.
  // A site's list can run behind the room reader, so it never overrules a longer log.
  const roomMade = !clock ? null : clock.via === 'list' ? Math.max(clock.pick - 1, entries.length) : clock.pick - 1;
  const unknownPicks = roomMade !== null ? Math.max(0, roomMade - entries.length) : 0;
  const countGap = roomMade !== null && roomMade !== entries.length ? { room: roomMade, feed: entries.length } : null;
  // Feed names that match no board player (aliases you confirmed aside).
  const unmatched = (core.extPickedRaw || []).map(r => String(r).trim())
    .filter(t => t && !(core.detached || []).includes(t) && !Object.prototype.hasOwnProperty.call(aliases, t) &&
      !matchName(t, ctx.players, aliases) && !['DST', 'K'].includes(feedPos(t, core.posOverrides || {}, feedPositions)));
  return { entries, roster, slot, attributed, gaps: feedGaps(attributed), owners, pickMath,
    pickSource: clock ? 'room' : 'counted', roomPick: clock ? roomMade + 1 : null, kept, unknownPicks, countGap, unmatched, feedPositions };
}

// Your roster for the card: a board player's own position; an off-board
// name's position from the feed's words or your setting, else UNK.
function feedMine(d, players, posOverrides) {
  const pos = new Map(d.entries.map(e => [e.name, e.pos]));
  const byName = new Map(players.map(p => [p.name, p]));
  return d.roster.map(n => ({ name: n, pos: byName.has(n) ? normPos(byName.get(n).pos)
    : (pos.get(n) && pos.get(n) !== 'UNK' ? pos.get(n) : feedPos(n, posOverrides, d.feedPositions || {})) }))
    .concat((d.kept || []).filter(k => k.mine).map(k => ({ name: k.name, pos: normPos(k.pos) })));
}
// The card for the current state of the feed (what renderCard shows).
function feedCard(core, ctx, d = feedDerive(core, ctx)) {
  return cardEngine({ picks: d.entries.map(e => ({ name: e.name, pos: e.pos })), mine: feedMine(d, ctx.players, core.posOverrides || {}),
    unknownPicks: d.unknownPicks, kept: (d.kept || []).map(k => k.name) }, ctx.cardData,
  Object.assign({}, ctx.cardSettings, { slot: d.slot, pickOwners: d.owners, pickSource: d.pickSource, pickMath: d.pickMath }), ctx.rules);
}

function feedEngineAt(d, k, ctx) {
  const st = turnState(d.entries, d.attributed, k);
  return { st, eng: cardEngine(st, ctx.cardData, Object.assign({}, ctx.cardSettings, { slot: d.slot, pickOwners: d.owners, pickMath: d.pickMath }), ctx.rules) };
}

function feedCardShown(core, card, d) {
  if (!card || card.problem || !card.onClock) return;
  core.cardAt = Object.assign({}, core.cardAt, { [card.pick]: { card, prefix: prefixKey(d.entries.slice(0, card.pick - 1)) } });
}

// Pick-log events for what changed since the last sync, and a divergence
// verdict for every one of your picks not yet judged — whatever the batch
// size — once the log has your pick at your turn.
function feedSync(core, ctx, d = feedDerive(core, ctx)) {
  const events = [];
  const mineSet = new Set(d.attributed.map(a => a.name));
  const logged = core.logged || [];
  if (d.entries.length < logged.length) events.push({ type: 'unpick', from: logged.length, to: d.entries.length });
  const nextLogged = d.entries.map(en => ({ name: en.name, mine: mineSet.has(en.name), pos: en.pos }));
  nextLogged.forEach((x, i) => {
    const was = logged[i];
    if (was && was.name === x.name && was.mine === x.mine && was.pos === x.pos) return;
    const en = d.entries[i];
    events.push({ type: 'pick', overall: i + 1, round: Math.ceil((i + 1) / ctx.teams), team: teamForPick(i + 1, ctx.teams, d.owners),
      player: en.name, pos: en.pos, matched: Boolean(en.player), source: en.src, mine: x.mine,
      ...(was ? { corrects: was.name !== x.name ? was.name : undefined, update: true } : {}) });
  });
  core.logged = nextLogged;
  const total = ctx.teams * ctx.rounds;
  if (d.entries.length === total && !core.logEnded) { core.logEnded = true; events.push({ type: 'draft_end', made: total }); }
  if (d.entries.length < total && core.logEnded) core.logEnded = false;

  const div = Object.assign({}, core.divergences || {});
  const turnsNow = new Set(d.attributed.map(a => String(a.turn)));
  for (const k of Object.keys(div)) if (!turnsNow.has(k)) delete div[k];
  if (d.slot) {
    d.attributed.forEach((a, k) => {
      const prior = div[a.turn];
      if (prior && prior.took === a.name) return;
      if (!confirmedAtTurn(a)) return;              // the feed has not shown the log complete up to your pick yet
      const { st, eng } = feedEngineAt(d, k, ctx);
      const shown = (core.cardAt || {})[a.turn];
      const useShown = shown && shown.prefix === prefixKey(st.picks);
      const card = useShown ? shown.card : eng.card;
      if (!card || card.problem) { div[a.turn] = { took: a.name, same: true, noCard: true }; return; }
      const pos = (d.entries[a.index] || {}).pos || 'UNK';
      const v = divergenceFor(card, a.name, pos, eng.check(a.name));
      const h = cardHash(card);
      div[a.turn] = v ? Object.assign(v, { dismissed: false, cardHash: h }) : { took: a.name, same: true, cardHash: h };
      // One 'turn' record per judged turn (what the card had, what you took),
      // whether or not the card was on screen then; a 'divergence' record too
      // when they differ.
      events.push({ type: 'turn', pick: a.turn, took: a.name, top: card.top, cardHash: h, rules: card.rulesVersion || null,
        cardSource: useShown ? 'shown' : 'rebuilt' });
      if (v) events.push(Object.assign({ type: 'divergence' }, v, { cardHash: h, cardSource: useShown ? 'shown' : 'rebuilt' }));
    });
  }
  core.divergences = div;
  return { events, derived: d };
}

const DEFAULT_SETTINGS = {
  apiKey: '',
  model: '',
  useOllama: false,
  useClaudeCode: null,   // auto-select on our local server until explicitly set
  ollamaEndpoint: 'http://localhost:11434',
  ollamaModel: '',
  scoringFormat: 'STD',
  manualMode: false,      // show Picked/+Team buttons (off = extension drives)
  rankSource: 'auto',     // which site-rank column: auto|espn|sleeper|both
  numTeams: 12,           // draft board: league size
  draftSlot: 0,           // draft board: your position, 0 = auto-detect
  numRounds: 16,          // draft board: rounds (the family league drafts 16)
  botRanks: 'auto',       // predictor: ranking the bots draft by (auto|espn|sleeper|mine)
  botAlgo: 'need',        // predictor: need-aware filter or pure best available (need|ba)
  // The answer's shape lives in buildUserPrompt; these are the voice and the
  // user's own emphasis, both editable in Settings → Prompts.
  systemPrompt: 'You are a sharp fantasy football draft analyst sitting next to the user during ' +
    'a live draft. Be direct and specific, lead with the player, and label upside plainly. ' +
    'Draw on the draft-board numbers and notes you are given rather than general memory; ' +
    'if the note is thin, say so instead of inventing detail.',
  userPrompt: 'Favor players with a real ceiling, but say clearly when a pick is a stable ' +
    'floor play instead. A player far ahead of the next man on his own team\'s depth chart ' +
    'is worth more than the rank alone says.',
};

// Same fallback chain as go/chatgpt.go AskStream.
const OPENAI_FALLBACK_MODELS = ['gpt-5-nano-2025-08-07', 'gpt-5-mini-2025-08-07', 'gpt-4o-mini'];

/* Node test hook: `require('./app.js')` gets the pure helpers and skips the DOM app. */
if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    cleanName, fuzzyMatchPlayer, normName, nameKey, nameCandidates,
    computePickedFromAvailable, groupByPosition, renderMarkdown, escapeHtml,
    splitCsvLine, csvCell, parseRankingsText, buildRankingsCsv,
    normPos, snakeTeamForPick, teamForPick, pickOwners, nextPickForTeam, predictDraft, wouldDraft,
    LEFT_POSITIONS, horizons, upperTail, pGoneRaw, pGone, likelyLeft, starterGrade, scarcityFacts, pctText, tierLeft, goneText,
    lineupRows, pickGroup, turnText, menuPlayers, briefContext, briefFact, sourceNotes, statusUnchecked, statusScope, injuryText,
    STARTER_SLOTS, ROSTER_CAPS, BADLY_NEEDED_BY_ROUND,
    UNPRICED_AT, FLEX_POSITIONS,
    DEFAULT_SETTINGS, OPENAI_FALLBACK_MODELS, validDraftBackup,
    parseRanking, upgradeLegacyPrompts,
    rowTags, rankLabel,
    staleDraftReason, feedConflict, feedIsOld, guardText, formatAgo, roundsProblem,
    setupRows, leagueLineup, blockingProblems, extSilenceMs, DRAFT_STALE_MS, DRAFT_META_VERSION,
    CARD_SCHEMA, sha256Hex, canonicalJson, cardHash, normalizeRules, rulesIndex, ruleOn, ruleParam,
    applyRuleOverrides, priceRound, priceWords, priceSourceOf, priceSourceWords, roleLabel, cardEngine, decisionCard, prePickCheck,
    PLAYER_GATES, playerGates, gateNoBackupQb, gateNoBackupTe, gateNoQbBeforeRound, gateUnrankedNotFirst,
    gateRosterCaps, gateTeHeldBeforePrice, gateFillStartingSlots, gateQbByRound, gateTeByRound, deadlinePositions,
    projectedStarters, botRankFn,
    divergenceFor, renderCardHtml, renderLeftHtml, renderMenuHtml, renderCheckHtml, cardPromptRows, buildCardPrompt,
    advicePrevious, adviceAfter, askCacheKey, namesOffCard, trimNote,
    feedPos, mergePickOrder, mergeSleeperPicks, myTurns, myRosterNames, derivePickLog, inferSlot, attributeMine,
    orderMine, turnState, prefixKey, feedGaps, roomClock, applyUndo, matchName, UNMATCHED, feedProblemFor, sourceConflict, setupMismatch, feedApply, feedDerive, feedMine, feedCard, feedEngineAt, feedCardShown, feedSync,
    LOG_SCHEMA, makeDraftLog, memoryLogBackend, toJsonl, parseJsonl, auditRows,
  };
} else {
  initApp();
}

/* ========================= browser app ========================= */

function initApp() {
  const $ = (id) => document.getElementById(id);

  if (!window.FF_DATA) {
    document.body.innerHTML = '<p style="padding:2rem">players-data.js is missing. ' +
      'Run <code>python3 build_data.py</code> in the webapp directory.</p>';
    return;
  }
  const DATA = window.FF_DATA;

  /* ---------- persistent state ---------- */
  // A failed write used to throw out of the message handler, so a pick that
  // arrived while storage was full was dropped without a word. Now every
  // write reports success, and a failure puts a banner on the page.
  let storageError = null;
  /* One tab owns the draft. The first tab (or one whose owner has gone
     quiet for 15 s) claims it in ffda.tabOwner and renews the claim every
     5 s; any other tab is read-only — it saves and logs nothing and says
     so in a banner with "Take over". */
  // The tab's id survives a reload of the same tab (sessionStorage is per tab).
  const TAB_ID = (() => {
    try {
      const k = 'ffda.tabId';
      const v = sessionStorage.getItem(k) || (Math.random().toString(36).slice(2) + Date.now().toString(36));
      sessionStorage.setItem(k, v);
      return v;
    } catch (e) { return Math.random().toString(36).slice(2); }
  })();
  const OWNER_STALE_MS = 15000;
  let readOnly = false;
  function readOwner() { try { return JSON.parse(localStorage.getItem('ffda.tabOwner') || 'null'); } catch (e) { return null; } }
  function claimTab() {
    try { localStorage.setItem('ffda.tabOwner', JSON.stringify({ id: TAB_ID, at: Date.now() })); } catch (e) { /* storage blocked */ }
    readOnly = false;
  }
  {
    const o = readOwner();
    if (!o || o.id === TAB_ID || Date.now() - (o.at || 0) > OWNER_STALE_MS) claimTab();
    else readOnly = true;
  }
  const store = {
    load(key, fallback) {
      try {
        const raw = localStorage.getItem('ffda.' + key);
        return raw === null ? fallback : JSON.parse(raw);
      } catch (e) { return fallback; }
    },
    save(key, value) {
      // A read-only tab (another tab owns the draft) writes nothing but its
      // own claim, so two tabs can never overwrite each other.
      if (readOnly && key !== 'tabOwner') return true;
      try {
        localStorage.setItem('ffda.' + key, JSON.stringify(value));
        return true;
      } catch (e) {
        storageError = `Could not save "${key}" to this browser's storage (${e && e.name === 'QuotaExceededError'
          ? 'storage is full' : (e && e.message) || 'write failed'}). Recent changes are on screen but will be ` +
          'lost on reload — export your data (Settings → My data) and delete old archived drafts there (Archived drafts → Delete).';
        // The banner element may not exist yet during early init.
        if (typeof renderAlerts === 'function') { try { renderAlerts(); } catch (_) { /* init */ } }
        return false;
      }
    },
    remove(key) { try { localStorage.removeItem('ffda.' + key); } catch (e) { /* ignore */ } },
  };

  let settings = upgradeLegacyPrompts(Object.assign({}, DEFAULT_SETTINGS, store.load('settings', {})), DEFAULT_SETTINGS);
  // Ask AI carry-forward across draft states: {last: {hash, pick, ranking}, prior}
  // (advicePrevious/adviceAfter). Replaces the older {pick, ranking} lastAdvice.
  let advice = store.load('advice', null);
  let manualPicked = new Set(store.load('manualPicked', []));   // canonical names
  let manualTeam = store.load('manualTeam', []);                // canonical names
  let toDraft = store.load('toDraft', {});                      // name -> MARK_SCALE value
  let extState = store.load('extState', {});                    // raw bridge payloads
  let extPickedRaw = store.load('extPickedRaw', []);            // union of raw scraped picks
  let unpicked = new Set(store.load('unpicked', []));           // canonical names un-picked by hand
  let rankOverrides = store.load('rankOverrides', {});          // format -> { cleanName: rank }
  let noteOverrides = store.load('noteOverrides', {});          // cleanName -> markdown
  // Which draft the saved picks belong to: {v, season, startedAt, lastPickAt,
  // pickCount, firstPicks, ackAt, setupConfirmedAt}. Missing on state saved
  // by older versions — which is exactly the state that must be asked about.
  let draftMeta = store.load('draftMeta', null);
  let tickerDir = store.load('tickerDir', null);                // 'asc' | 'desc' | null: ESPN ticker order
  let sleeperLog = store.load('sleeperLog', []);                // Sleeper picks in arrival order
  let posOverrides = store.load('posOverrides', {});            // off-board name -> position you set
  let nameAliases = store.load('nameAliases', {});              // feed name -> board name you confirmed (null: not on the board)
  let detached = store.load('detached', []);                    // feed names you un-picked (slot kept, unmatched)
  let missing = store.load('missing', {});                      // feed name -> scrapes that left it out (undo detection)
  let ruleOverrides = store.load('ruleOverrides', {});          // gate id -> on/off you chose over the rules file
  function rules() { return applyRuleOverrides(DATA.rules, ruleOverrides); }
  let logged = (() => { const lp = store.load('loggedPicks', null); return lp && Array.isArray(lp.list) ? lp.list : []; })();
  let logEnded = Boolean(store.load('logEnded', null));
  let cardAt = {};                                              // pick -> {card, prefix}: the card shown on the clock
  const SEASON = DATA.season || (DATA.rankSources && DATA.rankSources.season) ||
    Number(String(DATA.generatedAt || '').slice(0, 4)) || new Date().getFullYear();

  /* Your own read on a player, five steps from love him to never. The
     two middle values stay 'yes'/'no', so prep and backup files written
     before the scale existed still load and still mean the same thing.
     In scale order, best first — the order the picker shows and the
     order the number keys follow. Five states is too many to cycle
     through, so nothing cycles: you pick the one you mean. */
  const MARK_SCALE = [
    { v: 'love', key: '1', glyph: '✅', cls: 'mark-love', word: 'really good' },
    { v: 'yes',  key: '2', glyph: '✔', cls: 'mark-yes',  word: 'good' },
    { v: null,   key: '3', glyph: '○', cls: '',          word: 'no opinion' },
    { v: 'no',   key: '4', glyph: '✘', cls: 'mark-no',   word: 'bad' },
    { v: 'hate', key: '5', glyph: '❌', cls: 'mark-hate', word: 'really bad' },
  ];
  const NO_MARK = MARK_SCALE.find(s => s.v === null);
  const markStep = (v) => MARK_SCALE.find(s => s.v === (v || null)) || NO_MARK;
  // The legend, built from the scale so it can never drift from it.
  const MARK_LEGEND = MARK_SCALE.map(s => `${s.glyph} ${s.word}`).join(' · ');

  /* ---------- volatile state ---------- */
  let posFilter = 'All';
  let searchText = '';
  let showPicked = false;
  let sortBy = 'board';         // 'board' | 'espn' | 'sleeper' (view only)
  let extDetected = false;
  let querying = false;
  let lastQueryAt = 0;
  let selectedName = null;      // row the keyboard acts on
  let visibleNames = [];        // board order of currently rendered rows
  let openNotes = [];           // note tabs, in tab order (player names)
  let activeTab = 'ai';         // 'ai' or a player name
  let lastNoteTab = null;       // the note tab a plain click replaces (Obsidian-style)
  let tabsIdle = true;          // nothing opened yet: the pick view gets the room
  let tabHistory = ['ai'];      // visit order (MRU last); closing a tab falls back here
  let noteEditingName = null;   // player whose note is being edited, or null
  let predictMode = store.load('predictMode', false); // predictions stay on, re-simulated after every live pick
  let tourIndex = -1;           // -1 = tour not running
  let predicted = null;         // [{pick, round, team, name, pos}] from the pick simulation
  let lastExtDataAt = 0;        // when this tab last received real draft data (not a handshake)
  let guard = null;             // open stale-draft prompt: {kind, reason, picks, when}
  let heldFeed = [];            // extension payloads held while the prompt is open
  let feedChecksOff = false;    // you chose Continue on a feed prompt: don't ask again this session
  let otherTabChanged = false;  // another tab wrote the draft since this one loaded it
  let alertsHtml = null;        // last markup written to #draft-alerts

  /* ---------- derived data ---------- */
  // The format whose data is actually on screen. A bundle missing the
  // selected format used to fall back to STD silently while the selector and
  // stamp still said PPR.
  function loadedFormat() {
    return DATA.formats[settings.scoringFormat] ? settings.scoringFormat : 'STD';
  }
  function allPlayers() {
    return DATA.formats[loadedFormat()];
  }

  /* Pick matching (fuzzy names -> board players) ran ~8 times per render and
     again per keystroke. It depends only on the pick lists, the format and
     the rank overrides, so it is computed once per change of those. Every
     place that mutates them calls invalidatePicks(); the key also carries
     the list sizes as a second line of defence. */
  let pickEpoch = 0;
  let pickMemo = { key: null };
  function invalidatePicks() { pickEpoch++; }
  function pickMemoFor(name, build) {
    const avail = extState.available_players;
    const roster = extState.roster_players;
    const key = [pickEpoch, settings.scoringFormat, settings.draftSlot, settings.numTeams, settings.numRounds,
      extPickedRaw.length, manualPicked.size, manualTeam.length, unpicked.size, sleeperLog.length,
      avail && avail.players ? avail.players.length : -1, avail ? avail.updatedAt || 0 : 0,
      roster && roster.players ? roster.players.length : -1, roster ? roster.updatedAt || 0 : 0,
      canonicalJson(posOverrides), canonicalJson(nameAliases), detached.join('\u0001'),
      extState.draft_clock ? `${extState.draft_clock.pick}|${extState.draft_clock.round}|${extState.draft_clock.roundPick}|${extState.draft_clock.mine}` : '-'].join('|');
    if (pickMemo.key !== key) pickMemo = { key };
    if (!(name in pickMemo)) pickMemo[name] = build();
    return pickMemo[name];
  }

  function bundledNoteFor(player) {
    // The 2026 prose notes are retired (FF_DATA.notesRetired): the bundle
    // carries none, so only notes you write yourself show and reach Ask AI.
    return (DATA.notes || {})[cleanName(player.name)] || '';
  }

  function noteEditedFor(player) {
    return Object.prototype.hasOwnProperty.call(noteOverrides, cleanName(player.name));
  }

  // Edited notes shadow the bundled ones everywhere (table preview, dialog,
  // and the Ask AI prompt) without touching the bundled data.
  function noteFor(player) {
    return noteEditedFor(player) ? noteOverrides[cleanName(player.name)] : bundledNoteFor(player);
  }

  function currentRankOverrides() {
    return rankOverrides[settings.scoringFormat] || {};
  }

  function rankOverrideFor(player) {
    const r = currentRankOverrides()[cleanName(player.name)];
    return typeof r === 'number' && isFinite(r) ? r : null;
  }

  // Board order = your imported ranks where present, bundled rank otherwise;
  // Explicit ranks win ties with bundled ranks in a partial import.
  // Your board: your imported ranks where you have them, else the board
  // price — FFC ADP, or for a player without one the fallback price his
  // row names — then name. The decision card follows this same order
  // (cardData passes each player's place as boardOrder).
  function boardPlayers() {
    return pickMemoFor('boardOrder', () => {
      const unpriced = ((DATA.rules && DATA.rules.card) || {}).unpricedAt || UNPRICED_AT;
      const key = (p) => {
        const o = rankOverrideFor(p);
        if (o !== null) return o;
        return typeof p.price === 'number' && p.price > 0 ? p.price : (p.rankNum < 9999 ? p.rankNum : unpriced);
      };
      return allPlayers().slice().sort((a, b) =>
        key(a) - key(b) || Number(rankOverrideFor(a) === null) - Number(rankOverrideFor(b) === null)
        || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
    });
  }

  /* The draft feed lives in the pure core (feedApply / feedDerive / feedSync
     above initApp); `core` is a live view of this page's saved state, so the
     page and the hostile-input replays run exactly the same code. */
  const core = {
    get extState() { return extState; }, set extState(v) { extState = v; },
    get extPickedRaw() { return extPickedRaw; }, set extPickedRaw(v) { extPickedRaw = v; },
    get tickerDir() { return tickerDir; }, set tickerDir(v) { tickerDir = v; },
    get sleeperLog() { return sleeperLog; }, set sleeperLog(v) { sleeperLog = v; },
    get manualPicked() { return [...manualPicked]; },
    get manualTeam() { return manualTeam; },
    get posOverrides() { return posOverrides; },
    get nameAliases() { return nameAliases; },
    get detached() { return detached; }, set detached(v) { detached = v; },
    get unpicked() { return [...unpicked]; }, set unpicked(v) { unpicked = new Set(v); },
    get missing() { return missing; }, set missing(v) { missing = v; },
    get divergences() { return divergences; }, set divergences(v) { divergences = v; },
    get logged() { return logged; }, set logged(v) { logged = v; },
    get logEnded() { return logEnded; }, set logEnded(v) { logEnded = v; },
    get cardAt() { return cardAt; }, set cardAt(v) { cardAt = v; },
  };
  // Read-only view for the browser tests (tests/e2e.cjs): what the feed core
  // derived — the pick log, your attributed picks and the verdicts.
  window.__ffdaDebug = () => {
    const d = derived();
    return { log: d.entries.map(e => `${e.name}:${e.pos}`), attributed: d.attributed.map(a => [a.turn, a.name]),
      gaps: d.gaps, divergences: Object.fromEntries(Object.entries(divergences).map(([k, v]) =>
        [k, v ? { took: v.took, top: v.top || null, rank: v.rank || null, same: Boolean(v.same) } : null])) };
  };
  // League settings: from the site the draft is on when it told us, else the file.
  function activeLeague() {
    const info = extState.draft_info;
    return (info && info.via === 'api' && info.format !== 'auction' && DraftSources.toLeague(info)) || DATA.league || null;
  }
  function feedCtx() {
    return { players: allPlayers(), teams: settings.numTeams, rounds: settings.numRounds, draftSlot: settings.draftSlot, league: activeLeague(),
      cardData: cardData(), cardSettings: cardSettings(), rules: rules() };
  }
  // Pick log, your roster, slot and your attributed picks, once per change.
  function derived() {
    return pickMemoFor('derived', () => feedDerive(core, feedCtx()));
  }
  // Board players the feed (not your clicks) reports as taken.
  function extPickedCanonical() {
    return pickMemoFor('canonical', () => new Set(derived().entries.filter(e => e.src !== 'manual' && e.player).map(e => e.name)));
  }
  // Board players taken: the pick log (feed, Sleeper, manual, your roster)
  // minus anything you un-picked by hand. Off-board names (K, D/ST) keep
  // their slot in the log but are not board players.
  function pickedSet() {
    return pickMemoFor('picked', () => new Set(derived().entries.filter(e => e.player || e.src === 'manual').map(e => e.name)
      .concat(derived().kept.map(k => k.name))));
  }

  // Your roster, keepers on picks still to come included.
  function teamNames() {
    const d = derived();
    return d.roster.concat(d.kept.filter(k => k.mine && !d.roster.includes(k.name)).map(k => k.name));
  }

  function teamPlayers() {
    const byName = new Map(allPlayers().map(p => [p.name, p]));
    return teamNames().map(n => byName.get(n) || (() => {
      const pos = feedPos(n, posOverrides, derived().feedPositions);
      return { name: n, team: '?', pos: pos === 'UNK' ? '?' : pos, rank: '?', rankNum: 9999, offBoard: true };
    })());
  }

  // Picks made: the draft room's own pick number when the extension read
  // it, else the names in the feed's log (counted, untrusted).
  function pickNumber() {
    const d = derived();
    return d.roomPick ? d.roomPick - 1 : d.entries.length;
  }

  // Which site the extension is scraping ('espn' | 'sleeper' | null): every
  // payload is tagged with its origin, newest one wins.
  function draftSite() {
    let site = null;
    let at = 0;
    for (const key of ['picked_players', 'available_players', 'roster_players']) {
      const v = extState[key];
      if (v && v.site && (v.updatedAt || 0) >= at) { at = v.updatedAt || 0; site = v.site; }
    }
    return site;
  }

  // Where you actually make the pick. This tool only mirrors the draft — it
  // has no way to draft for you — so anything telling you to act says so by
  // name when the extension knows which room you're in.
  // Returns the whole phrase, not just the name: the unknown-site fallback
  // ("your league site") doesn't take a "tab" suffix the way "your ESPN tab"
  // does, and gluing them at each call site produced "your your league site".
  function siteTab() {
    const s = draftSite();
    return s === 'sleeper' ? 'your Sleeper tab' : s === 'espn' ? 'your ESPN tab' : 'your league site';
  }

  // Which site-rank column(s) to show. Auto = the site the draft is on;
  // ESPN until anything else is detected (the family league is ESPN).
  function siteColumns() {
    const s = settings.rankSource;
    if (s === 'espn' || s === 'sleeper') return [s];
    if (s === 'both') return ['espn', 'sleeper'];
    return draftSite() === 'sleeper' ? ['sleeper'] : ['espn'];
  }

  // Picks in draft order, for the snake board and the card (feedDerive).
  function pickLogEntries() {
    return derived().entries;
  }

  // Your draft position: the explicit setting wins; otherwise inferred from
  // the first pick in the log that landed on your roster.
  function effectiveSlot() {
    return derived().slot;
  }

  function rosterCountsByTeam(entries, teams) {
    const counts = Array.from({ length: teams }, () => ({}));
    entries.forEach((en, i) => {
      const t = teamForPick(i + 1, teams, derived().owners);
      if (t >= 1 && t <= teams && en.pos && en.pos !== 'UNK') {
        counts[t - 1][en.pos] = (counts[t - 1][en.pos] || 0) + 1;
      }
    });
    return counts;
  }

  // {slot, next, until} for the pink "your next pick" markers, or null when
  // the slot is unknown or the draft is over.
  function yourNextPick(entries) {
    const list = entries || pickLogEntries();
    const slot = effectiveSlot(list);
    if (!slot) return null;
    const made = Math.max(list.length, pickNumber());
    const next = nextPickForTeam(slot, settings.numTeams, made, derived().owners);
    if (!next || next > settings.numTeams * settings.numRounds) return null;
    return { slot, next, until: next - made - 1 };
  }

  // Why there is no "your next pick", in words that name the real cause. The
  // old fallbacks all said "set your draft slot" — including at pick 182 of a
  // league whose rounds were set one short.
  function nextPickProblem(entries) {
    const list = entries || pickLogEntries();
    const made = Math.max(list.length, pickNumber());
    const rp = roundsProblem(made, settings.numTeams, settings.numRounds);
    if (rp) return { ...rp, text: rp.message };
    const slot = effectiveSlot(list);
    if (!slot) {
      return { kind: 'slot', text: 'Your draft slot is not known yet — set it in Settings → Draft ' +
        '(it also fills in from your first pick).' };
    }
    return { kind: 'done', text: `Your last pick in a ${settings.numTeams} x ${settings.numRounds} ` +
      'draft has been made.' };
  }

  /* ---------- rendering ---------- */
  function renderPosFilters() {
    const positions = ['All', ...new Set(allPlayers().map(p => p.pos)
      .sort((a, b) => (POSITION_ORDER[a] || 9) - (POSITION_ORDER[b] || 9)))];
    // Your running backs' handcuffs live 100+ ranks down the board, where
    // the green row highlight is off screen. This chip brings them up.
    const cuffs = myHandcuffs();
    if (cuffs.size) positions.push('Backups');
    else if (posFilter === 'Backups') posFilter = 'All';
    const box = $('pos-filters');
    box.innerHTML = '';
    for (const pos of positions) {
      const btn = document.createElement('button');
      btn.textContent = pos;
      if (pos === 'Backups') {
        btn.title = 'Only the direct backups to the running backs on your team — the ' +
          'handcuffs, wherever they sit on the board';
      }
      if (pos === posFilter) btn.classList.add('active');
      btn.addEventListener('click', () => { posFilter = pos; renderAll(); });
      box.appendChild(btn);
    }
  }

  // This season's Reddit gems for a player (data/gems/gems_<season>.jsonl,
  // bundled by build_data.py only for the bundle's own season).
  function gemsFor(p) {
    const g = DATA.gems;
    if (!g || !g.byName || (g.season && SEASON && Number(g.season) !== Number(SEASON))) return [];
    return g.byName[cleanName(p.name)] || [];
  }

  // NFL-team depth charts off the bundled board: name -> slot (WR2 = the
  // team's 2nd-ranked WR) and name -> the whole team+position chart. Shared by
  // the board, the team panel and the Ask AI slate; rebuilt when the format
  // changes, since each format ranks the room its own way.
  let depthCache = null;
  function depthMaps() {
    const players = allPlayers();
    if (depthCache && depthCache.key === settings.scoringFormat && depthCache.n === players.length) {
      return depthCache;
    }
    const depthByName = new Map();
    const depthListByName = new Map();
    const byTeamPos = new Map();
    for (const q of players) {
      const k = q.team + '|' + q.pos;
      if (!byTeamPos.has(k)) byTeamPos.set(k, []);
      byTeamPos.get(k).push(q);
    }
    for (const arr of byTeamPos.values()) {
      arr.sort((a, b) => (a.rankNum || 9999) - (b.rankNum || 9999));
      arr.forEach((q, i) => { depthByName.set(q.name, i + 1); depthListByName.set(q.name, arr); });
    }
    depthCache = { key: settings.scoringFormat, n: players.length, depthByName, depthListByName };
    return depthCache;
  }

  // The man directly behind a running back on his own team's chart — the
  // handcuff finding 13 priced. Running backs only, for the reason spelled
  // out at depthInfo(): a receiver's targets don't transfer to one named man.
  // "#151" on the board, or "unranked" — never a bare dash in prose.
  function boardRankLabel(p) {
    return p.rankNum && p.rankNum < 9999 ? `#${p.rank}` : 'unranked';
  }

  // The FFC sample behind the loaded format's ranks (teams, rounds, dates).
  function rankSample() {
    const source = DATA.rankSources;
    const key = { STD: 'standard', '0.5PPR': 'half-ppr', PPR: 'ppr' }[loadedFormat()];
    return (source && source.formats && source.formats[key]) || null;
  }
  function tagChipsHtml(tags) {
    return tags.map(t => `<span class="rtag ${t.cls}" title="${escapeHtml(t.title)}">${escapeHtml(t.text)}</span>`).join('');
  }
  // Your running backs' handcuffs, by name — what the Backups filter shows.
  function myHandcuffs() {
    const out = new Set();
    for (const p of teamPlayers()) { const c = handcuffOf(p); if (c) out.add(c.name); }
    return out;
  }

  function handcuffOf(p) {
    if (normPos(p.pos) !== 'RB') return null;
    const chart = depthMaps().depthListByName.get(p.name);
    if (!chart) return null;
    const i = chart.indexOf(p);
    return i >= 0 && chart[i + 1] ? chart[i + 1] : null;
  }

  function renderTable() {
    const picked = pickedSet();
    const extPicked = extPickedCanonical();
    const team = new Set(teamNames());
    const search = searchText.trim().toLowerCase();
    const manual = settings.manualMode;

    const source = DATA.rankSources;
    const sample = rankSample();
    const stamp = $('rank-data-stamp');
    if (stamp) {
      const stale = sample && Date.now() - Date.parse(sample.end_date + 'T23:59:59Z') > 7 * 86400000;
      const missing = loadedFormat() !== settings.scoringFormat
        ? `${settings.scoringFormat} data is missing from this bundle — showing ${loadedFormat()} · ` : '';
      // Said only when it is wrong; Settings → Draft has the source and dates.
      const text = missing + (!sample ? 'Board date unknown. Refresh before drafting.'
        : stale ? `Board prices are from ${sample.end_date}. Refresh before drafting.` : '');
      stamp.hidden = !text;
      // A live region re-announces on every write; only write on change.
      if (stamp.textContent !== text) stamp.textContent = text;
      stamp.classList.toggle('stamp-warn', Boolean(text));
      stamp.title = source ? `Fetched ${source.fetched_at}. ${source.espn}. Blue ranks are your personal overrides.` : '';
    }
    $('th-espn').title = 'ESPN overall ADP order, not standard-only or draft-room order. Click to sort.';
    $('th-rank').title = 'Board order from current FFC mock ADP. Hover a rank for average pick. Blue numbers are your imported ranks.';

    const sites = siteColumns();
    $('th-espn').hidden = !sites.includes('espn');
    $('th-sleeper').hidden = !sites.includes('sleeper');
    const nCols = 5 + sites.length;

    // Sorting is a view of the board, not a reordering of it: the AI top-15,
    // predictions, and the pick marker all still use board (rank) order.
    if (sortBy !== 'board' && !sites.includes(sortBy)) sortBy = 'board';
    $('th-rank').classList.toggle('sorted', sortBy === 'board');
    $('th-espn').classList.toggle('sorted', sortBy === 'espn');
    $('th-sleeper').classList.toggle('sorted', sortBy === 'sleeper');
    for (const [id, s] of [['th-rank', 'board'], ['th-espn', 'espn'], ['th-sleeper', 'sleeper']]) {
      if (sortBy === s) $(id).setAttribute('aria-sort', 'ascending');
      else $(id).removeAttribute('aria-sort');
    }
    let list = boardPlayers();
    if (sortBy !== 'board') {
      const num = (v) => { const n = parseInt(v, 10); return isFinite(n) ? n : Infinity; };
      list = list.slice().sort((a, b) =>
        (sortBy === 'espn' ? num(a.espn) - num(b.espn) : num(a.sleeper) - num(b.sleeper)));
    }

    // NFL-team depth: WR2 = that team's 2nd-ranked WR. Bundled rank, so your
    // imported ranks don't reshuffle other teams' depth charts.
    const { depthByName, depthListByName } = depthMaps();

    // "Who's behind this guy, and by how much?" — the gap to the next player
    // at the same position on the same NFL team. A small gap means a
    // contested job; a large one means a clean workload whose backup is a
    // cheap handcuff. Also flags the backup directly behind a player you
    // already roster, which is the handcuff you actually want to find.
    function depthInfo(p) {
      const chart = depthListByName.get(p.name) || [p];
      const i = chart.indexOf(p);
      const rank = (q) => (q.rankNum && q.rankNum < 9999) ? q.rankNum : null;
      // Say "behind", never a signed number: a bigger rank is a worse player,
      // so "+112" reads backwards to anyone scanning quickly.
      const top = rank(chart[0]);
      const lines = chart.slice(0, 4).map((q, j) => {
        const r = rank(q);
        const gap = (j > 0 && r !== null && top !== null) ? ` — ${r - top} behind` : '';
        return `${j + 1}. ${q.name} (rank ${r === null ? 'unranked' : r})${gap}` +
          (team.has(q.name) ? ' ← yours' : '');
      });
      const ahead = i > 0 ? chart[i - 1] : null;
      // Running backs only. Handcuffing is an RB idea — finding 13 tested
      // "should you draft your starting RB's backup", and the insurance
      // it prices is the workload transferring whole when the starter
      // sits. Nothing equivalent happens at WR: your WR1 missing time
      // does not hand his targets to one named man. Flagging the WR
      // behind yours was calling a thing a handcuff that never pays like
      // one.
      const handcuffFor =
        (p.pos === 'RB' && ahead && team.has(ahead.name)) ? ahead : null;
      return {
        handcuffFor,
        title: (handcuffFor ? `Handcuff to your ${handcuffFor.name}. ` : '') +
          `${p.team} ${p.pos} depth by rank:\n` + lines.join('\n') +
          (chart.length > 4 ? `\n…${chart.length - 4} more` : ''),
      };
    }

    // Context for the pink "your next pick" marker and the orange
    // predicted-gone rows (both fed by the Draft Board tab).
    const entries = pickLogEntries();
    const nextInfo = yourNextPick(entries);
    const predGone = new Map(); // name -> simulated pick number
    if (predicted && nextInfo) {
      for (const pr of predicted) if (pr.pick < nextInfo.next) predGone.set(pr.name, pr.pick);
    }
    // The marker counts *all* available players above it, so it only makes
    // sense on the unfiltered, rank-ordered board.
    const wantMarker = Boolean(nextInfo) && nextInfo.until > 0 && posFilter === 'All' && !search && sortBy === 'board';

    const tbody = $('player-tbody');
    const focused = tbody.contains(document.activeElement) && document.activeElement.closest('tr') ? selectedName : null;
    tbody.innerHTML = '';

    let shown = 0;
    let availShown = 0;
    let markerPlaced = false;
    visibleNames = [];
    const cuffNames = posFilter === 'Backups' ? myHandcuffs() : null;
    // Every row advertises its click behavior — Ctrl+click is invisible otherwise.
    const openHint = 'Click or Enter: his facts and note · Ctrl+click or Ctrl+Enter: in an extra tab';
    for (const p of list) {
      const isPicked = picked.has(p.name);
      if (posFilter === 'Backups') { if (!cuffNames.has(p.name)) continue; }
      else if (posFilter !== 'All' && p.pos !== posFilter) continue;
      if (isPicked && !showPicked) continue;
      if (search && !(p.name.toLowerCase().includes(search) || p.team.toLowerCase().includes(search))) continue;

      if (wantMarker && !markerPlaced && !isPicked && availShown === nextInfo.until) {
        const mtr = document.createElement('tr');
        mtr.className = 'next-pick-marker';
        mtr.title = 'Where your next pick lands if players go roughly in board order — ' +
          'league size, rounds and your slot are in Settings → Draft';
        mtr.innerHTML = `<td colspan="${nCols}">▼ ` +
          `Your pick ${nextInfo.next}, ${nextInfo.until} away</td>`;
        tbody.appendChild(mtr);
        markerPlaced = true;
      }

      shown++;
      if (!isPicked) availShown++;
      visibleNames.push(p.name);

      const tr = document.createElement('tr');
      tr.dataset.name = p.name;
      tr.title = openHint;
      if (isPicked) tr.classList.add('picked');
      if (team.has(p.name)) tr.classList.add('onteam');
      if (p.name === selectedName) tr.classList.add('selected');

      // Two things can make a row worth looking at twice, and they stack:
      // he backs up a running back you already own, and he may not last
      // until your next pick. That combination is exactly when you act,
      // so both go in the tooltip rather than one overwriting the other.
      const dep = depthInfo(p);
      const isHandcuff = Boolean(dep.handcuffFor) && !isPicked;
      const why = [];
      if (isHandcuff) {
        tr.classList.add('handcuff');
        why.push(`Backs up your ${dep.handcuffFor.name} — this is his ` +
          `handcuff, the back who inherits the work if he misses time`);
      }
      const goneAt = !isPicked && predGone.has(p.name) ? predGone.get(p.name) : null;
      if (goneAt) {
        tr.classList.add('pred-gone');
        why.push('Predicted gone before your next pick — simulation has ' +
          `them taken at #${goneAt}`);
      }
      if (why.length) tr.title = `${why.join('\n')}\n${openHint}`;
      // The same reasons, on the row in words: the tint alone was colour-only.
      const tags = rowTags({ handcuffFor: isHandcuff ? dep.handcuffFor.name : null, goneAt });

      // Empty state is a hollow ring, not a dash: it reads as "slot waiting to
      // be filled" and lines up with the filled states above it.
      const step = markStep(toDraft[p.name]);
      const fromExt = extPicked.has(p.name);
      const ovRank = rankOverrideFor(p);

      // Picked/+Team live behind Manual mode (Settings) — in a live draft the
      // extension does this. Undo stays: it's how a bad fuzzy match gets fixed.
      const pickBtn = (manual || isPicked)
        ? `<button class="act-pick" tabindex="-1" title="${isPicked
            ? (fromExt ? 'Un-pick — use this if the extension matched the wrong player' : 'Undo pick')
            : (unpicked.has(p.name) ? 'Re-pick (you un-picked this one)' : 'Mark as picked/drafted by someone')} (P)"` +
          `>${isPicked ? 'Undo' : 'Picked'}</button>`
        : '';
      const teamBtn = manual
        ? `<button class="act-team" tabindex="-1" title="${team.has(p.name) ? 'Remove from your team' : 'Add to your team'} (T)">` +
          `${team.has(p.name) ? '−Team' : '+Team'}</button>`
        : '';

      const rl = rankLabel(p, (rankSample() || {}).rounds, settings.numTeams);
      // No board ADP: the fallback price in words, never in the Rank column.
      // A team that changed since the board CSV says so.
      if (rl.priced) tags.push({ cls: 'tag-noadp', text: `no ADP · ${rl.priced}`,
        title: 'No FFC mock-draft price; this is the next source in the price chain (FFC > Sleeper > ESPN > other formats)' });
      else if (rl.none) tags.push({ cls: 'tag-noadp', text: 'no price from any source',
        title: 'No FFC, Sleeper, ESPN or other-format price: the list puts him last' });
      if (p.injury) tags.unshift({ cls: 'tag-out', text: injuryText(p.injury), title: injuryTitle(p.injury) });
      if (p.teamBoard) tags.push({ cls: 'tag-team', text: `team changed: was ${p.teamBoard}`,
        title: `The board CSV says ${p.teamBoard}; ${p.teamSrc || 'a newer source'}${p.teamAsof ? ' (' + p.teamAsof + ')' : ''} says ${p.team}` });
      const chips = tagChipsHtml(tags);
      tr.innerHTML =
        (ovRank !== null
          ? `<td class="rank-override" title="Your rank (bundled: ${escapeHtml(rl.text)})">${escapeHtml(String(ovRank))}</td>`
          : `<td class="rank-cell${rl.none ? ' no-adp' : ''}" title="${escapeHtml(rl.title)}">${escapeHtml(rl.text)}</td>`) +
        `<td class="player-name">` +
        `${escapeHtml(p.name)}<span class="name-flags">` +
        `${step.v ? `<span class="${step.cls}" title="You marked him ${step.word}">${step.glyph}</span>` : ''}` +
        `${team.has(p.name) ? '<span class="flag-star" title="On your team">★</span>' : ''}` +
        `${noteEditedFor(p) ? '<span title="You edited this note">✎</span>' : ''}</span>` +
        (chips ? `<span class="row-chips">${chips}</span>` : '') + '</td>' +
        `<td class="team-cell">${escapeHtml(p.team)}</td>` +
        // The ⛓ that used to sit here is gone: the row itself now carries
        // the handcuff, and a symbol you have to learn said less than the
        // highlight does. The depth chart stays on hover.
        `<td class="pos-cell${isHandcuff ? ' is-handcuff' : ''}" ` +
          `title="${escapeHtml(dep.title)}">` +
          `${escapeHtml(p.pos)}${depthByName.get(p.name) || ''}</td>` +
        sites.map(s => {
          const label = s === 'espn' ? 'ESPN' : 'Sleeper';
          const raw = s === 'espn' ? p.espn : p.sleeper;
          const site = parseInt(raw, 10);
          const base = ovRank !== null ? ovRank : p.rankNum;
          if (!isFinite(site) || !isFinite(base) || base >= 9999) return `<td class="site-cell">${escapeHtml(String(raw))}</td>`;
          // Signed like the user thinks about it: how the site feels vs the
          // board. (+n) = the site is n spots HIGHER on them (goes earlier
          // there), (−n) = n spots lower (may fall to you there).
          const d = base - site;
          const diff = d === 0 ? '' :
            ` <span class="rk-diff">(${d > 0 ? '+' : ''}${d})</span>`;
          const tip = d === 0 ? `${label} agrees with the board rank`
            : d > 0 ? `${label} is ${d} spots higher on them than the board — they'll go earlier there`
            : `${label} is ${-d} spots lower on them than the board — they may fall to you there`;
          return `<td class="site-cell" title="${escapeHtml(tip)}">${site}${diff}</td>`;
        }).join('') +
        `<td class="row-actions">` +
        pickBtn +
        `<button class="act-mark ${step.cls}" tabindex="-1" aria-haspopup="menu" title="${escapeHtml(
          `${step.v ? `You rate him ${step.word}` : 'Not rated'} — click to change` +
          ` (or press 1-5 with the row selected)\n${MARK_LEGEND}`)}">${step.glyph}</button>` +
        teamBtn +
        `</td>`;

      // One click = select + open the note (Ctrl+click opens an extra tab).
      // Clicks on the row's buttons don't count.
      tr.addEventListener('click', (e) => {
        if (e.target.closest('button')) return;
        selectedName = p.name;
        updateSelection();
        openNote(p, e.ctrlKey || e.metaKey);
      });
      const pickEl = tr.querySelector('.act-pick');
      if (pickEl) pickEl.addEventListener('click', () => togglePicked(p.name));
      tr.querySelector('.act-mark').addEventListener('click', (e) => {
        const open = ratingMenuFor === p.name;
        closeRatingMenu();
        if (!open) {                      // a second click on it closes it
          selectedName = p.name;
          updateSelection();
          openRatingMenu(p.name, e.currentTarget);
        }
      });
      const teamEl = tr.querySelector('.act-team');
      if (teamEl) teamEl.addEventListener('click', () => toggleTeam(p.name));
      tbody.appendChild(tr);
    }

    if (!shown) {
      tbody.innerHTML = `<tr class="no-match"><td colspan="${nCols}">${search ? `No player matches "${escapeHtml(searchText.trim())}"` : 'No player here'}` +
        `${posFilter !== 'All' ? ` in ${escapeHtml(posFilter)}` : ''}${showPicked ? '' : '. Drafted players are hidden.'}</td></tr>`;
    }
    updateSelection();
    if (focused) { const tr = tbody.querySelector('tr.selected'); if (tr) tr.focus(); }

    $('player-count').textContent = String(picked.size);

    // Name the column after what the button in it does. In normal (extension-
    // driven) mode the only control there is your own rating, so the header
    // says Rating; the "we never draft for you" explanation moves into the
    // tooltip, where it answers the question it was really there to answer.
    const thActions = $('th-actions');
    if (thActions) {
      thActions.textContent = manual ? 'Actions' : 'Rating';
      thActions.title = manual
        ? 'Manual mode: mark picks and build your roster by hand with these buttons. ' +
          `Your rating is still here too — ${MARK_LEGEND}.`
        : `What you think of him — ${MARK_LEGEND}. Click the button to pick one ` +
          '(or press 1-5 on the selected row). Drafting itself happens in your ' +
          'ESPN/Sleeper draft room; picks show up here automatically. ' +
          'Settings → Manual mode adds by-hand Picked / +Team buttons.';
    }
    // Whose turn it is, not just how many picks have gone. In a manual
    // (debug) draft you pick for all 12 teams in turn — the snake decides who
    // each click belongs to — so this line is the only thing telling you
    // which team you're currently drafting for.
    const made = pickNumber();
    const onClock = made + 1;
    const counterEl = $('pick-counter');
    const rp = roundsProblem(made, settings.numTeams, settings.numRounds);
    let text;
    if (rp) {
      // Past the configured total is never "Draft complete" — it is a wrong
      // setting, and the alert under the filters carries the one-click fix.
      text = rp.kind === 'over' ? `Pick ${onClock} · beyond ${rp.total} — check rounds`
        : `Draft complete? ${made} of ${rp.total} picks`;
      counterEl.title = rp.message;
      counterEl.classList.remove('your-turn');
      counterEl.classList.add('count-warn');
    } else {
      const onTeam = teamForPick(onClock, settings.numTeams, derived().owners);
      const round = Math.ceil(onClock / settings.numTeams);
      const inRound = onClock - (round - 1) * settings.numTeams;
      const mine = effectiveSlot(entries) === onTeam;
      text = `Pick ${onClock} (${round}.${String(inRound).padStart(2, '0')}) · ` +
        `${mine ? '★ You' : 'Team ' + onTeam} on the clock`;
      counterEl.title = mine
        ? `Your pick — make it in ${siteTab()}; it will appear here automatically`
        : `Team ${onTeam} picks next. In debug mode your next "Picked" click drafts for them.`;
      counterEl.classList.toggle('your-turn', mine);
      counterEl.classList.remove('count-warn');
    }
    // Polite live region: written only when it changes, so a re-render with
    // the same pick doesn't re-announce it.
    if (counterEl.textContent !== text) counterEl.textContent = text;
    // The selected player was just taken (a feed pick hides his row): the
    // keys must act on the row now in his place, never on a hidden player.
    if (selectedName && !visibleNames.includes(selectedName)) {
      selectedName = visibleNames[Math.min(Math.max(lastSelIndex, 0), visibleNames.length - 1)] || null;
      updateSelection();
    }
  }

  /* Your lineup by starting slot, with byes and your backs' direct backups,
     so an open slot and a backup still on the board both show without a
     search. The slots are filled by price, cheapest pick number first. */
  function renderTeam() {
    const players = teamPlayers();
    const mine = new Set(teamNames());
    const picked = pickedSet();
    const lu = cardSettings();
    const { rows, bench } = lineupRows(players.map(p => Object.assign({}, p, { pos: normPos(p.pos) })),
      Object.assign({}, STARTER_SLOTS, lu.starters || {}), lu.flex === undefined ? 1 : lu.flex,
      p => (typeof p.price === 'number' && p.price > 0 ? p.price : UNPRICED_AT));
    const backupCell = p => {
      const b = p && playerByName(p.name) && handcuffOf(playerByName(p.name));
      if (!b) return '<td></td>';
      const state = mine.has(b.name) ? 'yours' : picked.has(b.name) ? 'gone' : 'left';
      return `<td class="lu-backup lu-${state}" data-name="${escapeHtml(b.name)}" title="${escapeHtml(b.name)} is next behind ${escapeHtml(p.name)} on the depth chart, by price">` +
        `${escapeHtml(surname(b.name))} <span class="muted">${state === 'left' ? boardRankLabel(b) : state}</span></td>`;
    };
    const row = (slot, p) => {
      if (!p) return `<tr class="lu-open"><th scope="row">${slot}</th><td colspan="3">open</td></tr>`;
      const out = p.injury ? ` <span class="tag-out" title="${escapeHtml(injuryTitle(p.injury))}">out</span>` : '';
      const unknown = p.pos === '?' ? ' <span class="muted">position unknown</span>' : '';
      const rm = settings.manualMode && manualTeam.includes(p.name)
        ? ` <button type="button" class="t-rm" data-rm="${escapeHtml(p.name)}" title="Remove from your team" aria-label="Remove ${escapeHtml(p.name)}">×</button>` : '';
      return `<tr data-name="${escapeHtml(p.name)}"><th scope="row">${slot}</th><td>${escapeHtml(p.name)}${out}${unknown}${rm}</td>` +
        `<td class="lu-bye">${escapeHtml(String(p.bye || ''))}</td>${backupCell(p)}</tr>`;
    };
    $('team-list').innerHTML = '<table class="lineup"><thead><tr><th>Slot</th><th>Your team</th><th class="lu-bye">Bye</th>' +
      '<th title="The back next behind yours on his team, by price, and his board rank">Backup</th></tr></thead><tbody>' +
      rows.map(r => row(r.slot === 'DST' ? 'D/ST' : r.slot, r.player)).join('') +
      bench.map(p => row('bench', p)).join('') + '</tbody></table>';
  }
  $('team-list').addEventListener('click', (e) => {
    const rm = e.target.closest('[data-rm]');
    if (rm) { toggleTeam(rm.dataset.rm); return; }
    const at = e.target.closest('[data-name]');
    const p = at && playerByName(at.dataset.name);
    if (p) openNote(p, e.ctrlKey || e.metaKey);
  });

  // This tool never makes a pick for you — you draft on ESPN/Sleeper and the
  // extension mirrors it here. That's easy to misread as a missing feature
  // ("where's the pick button?"), so the badge says which way the data flows,
  // not just whether a connection exists.
  function renderExtStatus() {
    const el = $('ext-status');
    const from = extState.draft_info;
    if (!extDetected && from) {
      el.textContent = from.via === 'paste' ? 'Picks: pasted by you' : `Picks: from ${from.site === 'sleeper' ? 'Sleeper' : from.site}`;
      el.className = 'ext-on';
      el.title = 'Settings, Draft shows when the list was last read. Draft on your site as usual.';
      return;
    }
    if (!extDetected) {
      el.textContent = 'Extension: not detected';
      el.className = 'ext-off';
      el.title = 'Picks are not syncing. Draft on your league site as usual — ' +
        'to see those picks here, install the extension, or turn on Manual mode ' +
        'in Settings to mark them by hand.';
      return;
    }
    const stamps = ['picked_players', 'available_players', 'roster_players']
      .map(k => extState[k] && extState[k].updatedAt).filter(Boolean);
    const lastAt = Math.max(lastExtDataAt, ...stamps, 0);
    // "Connected" only proves the bridge is installed. During a live draft
    // a minute without data usually means the draft tab closed or the
    // scraper stopped matching — say so instead of staying green.
    const made = pickNumber();
    const active = made > 0 && !roundsProblem(made, settings.numTeams, settings.numRounds);
    const quiet = extSilenceMs(lastAt, Date.now(), active);
    if (quiet) {
      el.textContent = `Extension: no data for ${formatAgo(quiet)}`;
      el.className = 'ext-warn';
      el.title = `No draft data has arrived for ${formatAgo(quiet)} during an active draft. ` +
        'Check that the draft room tab is still open; a slow pick also causes this.';
      return;
    }
    el.textContent = lastAt
      ? `Extension: connected · draft data ${new Date(lastAt).toLocaleTimeString()}`
      : 'Extension: connected · no draft data yet';
    el.className = 'ext-on';
    const reader = extState.picked_players || {};
    if (reader.untested) {
      el.textContent = `Extension: ${reader.site === 'cbs' ? 'CBS' : 'Yahoo'} reader is untested, check every pick`;
      el.className = 'ext-warn';
    }
    el.title = 'Picks sync in automatically from your draft site. Make every ' +
      'pick there — this board is a live mirror and never drafts for you.';
  }

  function renderAll() {
    // Predictions follow the live draft: in predict mode every new real pick
    // or roster/prep update re-simulates the window. ESPN can report the
    // personal roster after the picks without changing the pick count.
    if (predictMode) {
      computePrediction();
    } else if (predicted) {
      predicted = null;
    }
    $('btn-reset-top').hidden = !settings.manualMode;
    // Manual mode puts two more buttons on every row. The phone stylesheet
    // has to trade a column away to fit them, so it needs to know.
    document.body.classList.toggle('manual-mode', settings.manualMode);
    syncFeed();
    logSettingsChange();
    renderAlerts();
    renderPosFilters();
    renderTable();
    renderCard();
    renderTeam();
    renderExtStatus();
    renderTabs();
    renderAiStamp();
  }

  // Status line, optionally with one action button (Undo after `p`). Plain
  // messages leave the bar's text exactly equal to the message.
  function setStatus(msg, action) {
    const bar = $('status-bar');
    bar.textContent = msg;
    if (action) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'status-action';
      b.textContent = action.label;
      b.addEventListener('click', () => { action.run(); });
      bar.append(' ', b);
    }
  }

  /* ---------- alerts above the board ----------
     Everything here is a condition that makes the board wrong until it is
     dealt with — so it sits above the rows, in words, with the fix one click
     away, rather than in a hover or a status line that the next message
     overwrites. The setup card is the same idea before the first pick. */
  // Where the lists and the simulation come from (the card's own record of it).
  function sourceHtml() {
    const card = currentCard();
    const f = card && card.footer;
    if (!f) return '';
    return `<p class="hint">Board: ${escapeHtml(f.board)}, fetched ${escapeHtml(f.boardAsof || 'at an unknown date')}, data ${escapeHtml(f.contentHash || 'unknown')}. ` +
      `${escapeHtml(card.order)} Simulated opponents: ${escapeHtml(f.bots)}. Rules ${escapeHtml(f.rules)}.</p>`;
  }
  /* The card's gates as switches: each with its state in the rules file,
     your choice if you changed it, and the evidence (the backtest verdict
     in research/draft_card_backtest/VERDICT.md). One click toggles a gate
     for this browser; the rules file is never edited. Shown in Settings →
     Draft. They set the order written to the draft log, not the menu. */
  function gatePanelHtml() {
    const gates = ((DATA.rules && DATA.rules.rules) || []).filter(r => r.kind === 'gate');
    if (!gates.length) return '';
    const eff = rules();
    const on = id => Boolean((eff.rules.find(r => r.id === id) || {}).enabled);
    return '<div class="gate-panel">' +
      (DATA.rules.verdictSummary ? `<p class="gate-verdict">${escapeHtml(DATA.rules.verdictSummary)}</p>` : '') +
      '<p class="gate-head"><b>Rules</b> <span class="muted">The list on screen has no first choice. The draft log also keeps the player these rules ' +
      'would put first, so the draft can be reviewed afterwards. A click switches a rule for this browser.</span></p><ul>' +
      gates.map(r => `<li class="gate-row${on(r.id) ? ' gate-on' : ' gate-off'}">` +
        `<button type="button" data-gate="${escapeHtml(r.id)}" aria-pressed="${on(r.id)}">${on(r.id) ? 'On' : 'Off'}</button> ` +
        `<b>${escapeHtml(r.id)}</b>${r.id in ruleOverrides && ruleOverrides[r.id] !== Boolean(r.enabled)
          ? ` <span class="gate-changed">your switch (file: ${r.enabled ? 'on' : 'off'})</span>` : ''}` +
        `<span class="gate-statement">${escapeHtml(r.statement)}</span>` +
        `<span class="gate-evidence muted">${escapeHtml(r.evidence || '')}</span></li>`).join('') + '</ul></div>';
  }
  function toggleGate(id) {
    const file = Boolean(((DATA.rules && DATA.rules.rules) || []).find(r => r.id === id)?.enabled);
    const now = id in ruleOverrides ? ruleOverrides[id] : file;
    const next = !now;
    ruleOverrides = Object.assign({}, ruleOverrides);
    if (next === file) delete ruleOverrides[id]; else ruleOverrides[id] = next;
    store.save('ruleOverrides', ruleOverrides);
    logEvent('rule_switch', { id, enabled: next, file, rulesVersion: DATA.rules && DATA.rules.version });
    engineMemo = { key: null, engine: null };
    setStatus(`Rule ${id} ${next ? 'on' : 'off'}${next === file ? ' (as the rules file has it)' : ' (your switch; the rules file says ' + (file ? 'on' : 'off') + ')'}`);
    renderGatePanels();
    renderAll();
  }
  function renderGatePanels() {
    $('settings-gates').innerHTML = sourceHtml() + gatePanelHtml();
  }
  document.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-gate]');
    if (b) { e.preventDefault(); toggleGate(b.dataset.gate); }
  });

  function renderAlerts() {
    const box = $('draft-alerts');
    if (!box) return;
    const parts = [];
    if (storageError) {
      parts.push(`<div class="alert alert-bad" role="alert">${escapeHtml(storageError)}</div>`);
    }
    if (readOnly) {
      parts.push('<div class="alert alert-bad" role="alert" id="readonly-banner">Another tab owns this draft — this one is ' +
        'read-only: it saves and logs nothing. <button type="button" data-alert="reload">Reload to see its latest</button> ' +
        '<button type="button" data-alert="take-over">Take over this draft here</button></div>');
    } else if (otherTabChanged) {
      parts.push('<div class="alert alert-warn" role="alert">This draft was changed in another tab or ' +
        'window. This tab is out of date — anything it saves now overwrites that change. ' +
        '<button type="button" data-alert="reload">Reload this tab</button></div>');
    }
    const made = pickNumber();
    const rp = roundsProblem(made, settings.numTeams, settings.numRounds);
    if (rp) {
      parts.push(`<div class="alert alert-warn" role="status">${escapeHtml(rp.message)}. ` +
        `<button type="button" data-alert="fix-rounds" data-rounds="${rp.fixRounds}">` +
        `Set ${rp.fixRounds} rounds</button></div>`);
    }
    const shape = draftMeta && draftMeta.setupConfirmedAt ? setupMismatch(extState.draft_info, settings) : null;   // before that the setup card says it
    if (shape) {
      parts.push(`<div class="alert alert-bad" role="alert">${escapeHtml(shape.text)} ` +
        `<button type="button" data-alert="use-shape" data-teams="${Number(shape.teams)}" data-rounds="${Number(shape.rounds)}">Use ${Number(shape.teams)} teams, ${Number(shape.rounds)} rounds</button></div>`);
    }
    // Your pick sits somewhere other than your turn in the feed's log: picks
    // are missing or out of order, so that turn's card cannot be rebuilt yet.
    // (Only once the draft has moved past that turn: a roster cell can land
    // a moment before the ticker shows the same pick.)
    // The room's pick number and the feed's log disagree: say so at once,
    // with how many picks are unknown (the card already uses the room's).
    const dd = derived();
    if (dd.countGap) {
      const k = dd.countGap.room - dd.countGap.feed;
      parts.push(`<div class="alert alert-bad" role="alert">Pick feed: the draft room is on pick ${dd.countGap.room + 1}, ` +
        `but the extension has named ${dd.countGap.feed} pick${dd.countGap.feed === 1 ? '' : 's'} — ` +
        (k > 0 ? `${k} pick${k === 1 ? ' is' : 's are'} unknown. Players on your list may already be gone; open the room's pick list so the extension can read it.`
          : `${-k} more than the room counts (a duplicate or an undo); check the pick list.`) + '</div>');
    }
    // Feed names that match no board player: maybe a board player under
    // another spelling. One click confirms a candidate, or says "not on the board".
    // A name close to nobody is a kicker, a defense or a player off the
    // board: nothing to ask.
    const offBoard = dd.unmatched.filter(n => !(nameAliases[n] === null))
      .map(n => [n, nameCandidates(n, allPlayers(), 3)]).filter(([, cands]) => cands.length);
    if (offBoard.length) {
      parts.push('<div class="alert alert-warn" role="status">Names not on the board. Another spelling? ' +
        offBoard.slice(0, 8).map(([n, cands]) => {
          return `<span class="alias-row"><b>${escapeHtml(n)}</b> ` + cands.map(c =>
            `<button type="button" data-alert="alias" data-raw="${escapeHtml(n)}" data-name="${escapeHtml(c)}">is ${escapeHtml(c)}</button>`).join('') +
            `<button type="button" data-alert="alias" data-raw="${escapeHtml(n)}" data-name="">not on the board</button></span>`;
        }).join(' ') + (offBoard.length > 8 ? ` and ${offBoard.length - 8} more` : '') + '</div>');
    }
    for (const g of derived().gaps.filter(x => made > x.turn)) {
      parts.push(`<div class="alert alert-warn" role="status">Pick feed: ` + (g.at === null
        ? `your pick of ${escapeHtml(g.name)} (turn #${g.turn}) is on your roster but never appeared in the pick feed`
        : `your pick of ${escapeHtml(g.name)} is #${g.at} in the feed's log, but your turn was #${g.turn} — ` +
          (g.missing > 0 ? `${g.missing} pick${g.missing === 1 ? ' is' : 's are'} missing before it` :
            `${-g.missing} extra pick${g.missing === -1 ? '' : 's'} before it (check your slot)`)) +
        '. The card for that turn is not judged until the feed shows it; open the draft room\'s pick list so the extension can read it.</div>');
    }
    // Your roster has players the board does not know: their position is
    // unknown until you say, and an unknown position fills no starting slot.
    const unknown = teamPlayers().filter(p => p.offBoard && p.pos === '?');
    if (unknown.length) {
      parts.push('<div class="alert alert-warn" role="status">Position unknown — the feed did not say and the board does not list ' +
        `${unknown.map(p => escapeHtml(p.name)).join(', ')}; until you say, no starting spot is counted for ${unknown.length === 1 ? 'him' : 'them'}. ` +
        unknown.map(p => ['K', 'DST', 'QB', 'RB', 'WR', 'TE'].map(pos =>
          `<button type="button" data-alert="set-pos" data-name="${escapeHtml(p.name)}" data-pos="${pos}">${escapeHtml(surname(p.name))}: ${pos === 'DST' ? 'D/ST' : pos}</button>`).join('')).join(' ') +
        '</div>');
    }
    // The draft is over: offer the log while it is fresh.
    if (logDraftId && made > 0 && made === settings.numTeams * settings.numRounds &&
        store.load('logExported', null) !== logDraftId) {
      parts.push('<div class="alert alert-note" role="status">Draft complete — download the draft log ' +
        '(every pick, card, check and AI answer) for next year\'s post-mortem. ' +
        '<button type="button" data-alert="export-log">Export draft log</button></div>');
    }
    if (!draftMeta || !draftMeta.setupConfirmedAt) {
      const sample = rankSample();
      const rows = setupRows(settings, sample && sample.end_date, loadedFormat(), activeLeague(), seasonBlocked());
      const off = rows.filter(r => r[2] && r[2].mismatch);
      const buttons = '<div class="btn-row">' +
        (off.length ? `<button type="button" data-alert="use-league">Use league values (${off.map(r => r[0].toLowerCase()).join(', ')})</button>` : '') +
        '<button type="button" data-alert="setup-ok">Looks right</button>' +
        '<button type="button" data-alert="setup-edit">Edit in Settings</button></div>';
      parts.push('<section class="setup-card" aria-labelledby="setup-title">' +
        '<div class="setup-head"><b id="setup-title">Draft setup</b> ' +
        '<span class="muted">— check before the first pick</span></div>' + buttons +
        '<dl class="setup-rows">' + rows.map(([k, v, m]) =>
          `<div${m && m.mismatch ? ' class="setup-off"' : ''}><dt>${escapeHtml(k)}</dt><dd>${escapeHtml(v)}` +
          (m ? (m.mismatch ? ` <span class="setup-league">league: ${escapeHtml(m.league)}</span>`
            : ' <span class="muted">= league</span>') : '') + '</dd></div>').join('') + '</dl>' +
        (DATA.league && seasonBlocked() ? '<p class="setup-src setup-off">The league file is from another season or a past draft: its values are not offered. ' +
          'Refresh it on draft morning (engine/draft_data.sh).</p>'
          : DATA.league && rows.find(r => r[2]) ? `<p class="muted setup-src">League values from ${escapeHtml(rows.find(r => r[2])[2].src)}.</p>`
          : '<p class="muted setup-src">No league file: these are this browser\'s settings.</p>') +
        '</section>');
    }
    const html = parts.join('');
    // Rewritten only on change, so a re-render doesn't steal button focus.
    if (alertsHtml !== html) { box.innerHTML = html; alertsHtml = html; }
    box.hidden = !parts.length;
  }
  $('draft-alerts').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-alert]');
    if (!b) return;
    const what = b.dataset.alert;
    if (what === 'reload') location.reload();
    else if (what === 'take-over') { claimTab(); location.reload(); }
    else if (what === 'fix-rounds') {
      const n = parseInt(b.dataset.rounds, 10);
      if (n >= 8 && n <= 30) {
        settings.numRounds = n;
        store.save('settings', settings);
        setStatus(`Rounds set to ${n}`);
        renderAll();
      }
    } else if (what === 'use-shape') {
      settings.numTeams = Number(b.dataset.teams);
      settings.numRounds = Number(b.dataset.rounds);
      if (settings.draftSlot > settings.numTeams) settings.draftSlot = 0;
      store.save('settings', settings);
      setStatus(`Set to ${settings.numTeams} teams, ${settings.numRounds} rounds, as in the draft you follow`);
      renderAll();
    } else if (what === 'setup-ok') {
      saveDraftMeta({ setupConfirmedAt: Date.now() });
      setStatus(`Draft setup confirmed: ${settings.numTeams} teams, ${settings.numRounds} rounds, ` +
        `${settings.draftSlot >= 1 ? 'slot ' + settings.draftSlot : 'slot auto'}, ${settings.scoringFormat}`);
      renderAlerts();
    } else if (what === 'setup-edit') {
      openSettings('draft');
    } else if (what === 'use-league') {
      const fixes = setupRows(settings, null, loadedFormat(), activeLeague(), seasonBlocked()).filter(r => r[2] && r[2].mismatch);
      for (const [, , m] of fixes) {
        if (m.key === 'scoringFormat') { if (DATA.formats[m.fix]) { settings.scoringFormat = m.fix; invalidatePicks(); } }
        else settings[m.key] = Number(m.fix);
      }
      store.save('settings', settings);
      setStatus(`League values applied: ${settings.numTeams} teams, ${settings.numRounds} rounds, slot ${settings.draftSlot}, ${settings.scoringFormat}`);
      renderAll();
    } else if (what === 'export-log') {
      exportDraftLog();
    } else if (what === 'alias') {
      nameAliases = Object.assign({}, nameAliases, { [b.dataset.raw]: b.dataset.name || null });
      store.save('nameAliases', nameAliases);
      invalidatePicks();
      logEvent('name_alias', { raw: b.dataset.raw, board: b.dataset.name || null });
      setStatus(b.dataset.name ? `"${b.dataset.raw}" is ${b.dataset.name} (your confirmation)` : `"${b.dataset.raw}" is not on the board`);
      renderAll();
    } else if (what === 'set-pos') {
      posOverrides = Object.assign({}, posOverrides, { [b.dataset.name]: b.dataset.pos });
      store.save('posOverrides', posOverrides);
      invalidatePicks();
      setStatus(`${b.dataset.name} set to ${b.dataset.pos === 'DST' ? 'D/ST' : b.dataset.pos} (by you; the feed gave no position)`);
      renderAll();
    }
  });

  /* ---------- the pick view (browser) ----------
     Everything decided here comes from cardEngine(), a pure function of the
     pick log, your roster, the settings and the bundled rules. The browser
     only gathers those inputs, draws the result and writes the draft log.
     The same view stays up between your turns. */
  let divergences = store.load('divergences', {}); // pick -> divergence (or null) for your turns
  let cardFoldedAt = null;       // your pick for which you folded the lists; the next one opens again
  let lastCardKey = null;
  let lastCardShownHash = null;
  let lastCheckLogged = '';
  // Your roster for the card: board players with their position; an
  // off-board name with the position the feed or you gave it, else UNK
  // (which fills no slot).
  function cardMine() {
    return feedMine(derived(), allPlayers(), posOverrides);
  }
  function cardSettings() {
    const lu = leagueLineup(activeLeague());
    return { teams: settings.numTeams, rounds: settings.numRounds,
      scoring: loadedFormat(), starters: lu.starters || undefined, flex: lu.starters ? lu.flex : undefined };
  }
  function cardData() {
    return { players: pickMemoFor('cardPlayers', () => boardPlayers().map((p, i) => Object.assign({}, p, { boardOrder: i + 1 }))),
      prevSeason: DATA.prevSeason || null, contentHash: DATA.build && DATA.build.contentHash,
      rankSources: DATA.rankSources, format: loadedFormat() };
  }
  let engineMemo = { key: null, engine: null };
  function engine() {
    const d = derived();
    const mine = cardMine();
    const key = [pickEpoch, pickMemo.key, loadedFormat(), canonicalJson(ruleOverrides), mine.map(m => m.name + ':' + m.pos).sort().join(',')].join('|');
    if (engineMemo.key !== key) engineMemo = { key, engine: feedCard(core, feedCtx(), d) };
    return engineMemo.engine;
  }
  function currentCard() { return engine().card; }

  // One player's facts at this pick, at the top of his tab. On the clock
  // the check goes in the draft log.
  function renderCheck(p) {
    const card = currentCard();
    const box = $('note-check');
    const chk = card && !card.problem ? engine().check(p.name) : null;
    const brief = briefs()[p.name] || null;
    const shown = brief && gemsFor(p).length ? Object.assign({}, brief, { facts: brief.facts.filter(f => f.k !== 'gem') }) : brief;
    box.innerHTML = renderCheckHtml(chk, { brief: shown, unchecked: statusUnchecked(p.injury, brief), context: brief && card && !card.problem
      ? briefContext(p.name, card.menu.filter(r => !r.taken).map(r => r.name), teamNames(), Object.fromEntries(allPlayers().map(q => [q.name, q])), briefs()) : [] });
    if (!chk || !card.onClock) return;
    const sig = `${card.pick}|${p.name}`;
    if (sig !== lastCheckLogged) {
      lastCheckLogged = sig;
      logEvent('prepick_check', { pick: card.pick, check: chk });
    }
  }
  // Player briefs (build_data.py): {name: {line, out, facts, ...}}, or none.
  function briefs() { return (DATA.briefs && DATA.briefs.byName) || {}; }

  function renderCard() {
    const sec = $('decision-card');
    const card = currentCard();
    sec.hidden = !card;
    if (!card) return;
    const onClock = Boolean(card.onClock);
    // One pane at a time has no Hide button, so nothing stays folded there.
    const open = Boolean(card.problem) || onePane() || cardFoldedAt !== card.pick;
    sec.classList.toggle('dc-on-clock', onClock);
    sec.classList.toggle('dc-collapsed', !open);
    $('dc-toggle').textContent = open ? 'Hide' : 'Show';
    $('dc-toggle').setAttribute('aria-expanded', String(open));
    $('dc-toggle').hidden = Boolean(card.problem);
    const ui = { selected: isNoteTab(activeTab) ? activeTab : null, unsupported: leagueLineup(activeLeague()).unsupported.join(', ') };
    const key = cardHash(card) + '|' + canonicalJson(ui);
    if (key !== lastCardKey) {
      lastCardKey = key;
      const at = document.activeElement && document.activeElement.closest('#dc-body tr[data-name]');
      $('dc-body').innerHTML = renderCardHtml(card, Object.assign({ briefs: briefs() }, ui));
      const rows = menuRows();
      const stop = rows.find(r => r.dataset.name === ui.selected) || rows[0];
      if (stop) stop.tabIndex = 0;
      if (at) { const r = rows.find(x => x.dataset.name === at.dataset.name); if (r) r.focus(); }
      const sel = $('dc-body').querySelector('.dc-sel');
      if (sel) sel.scrollIntoView({ block: 'nearest' });
    }
    if (onClock && !card.problem) {
      feedCardShown(core, card, derived());
      const h = cardHash(card);
      if (h !== lastCardShownHash) {
        lastCardShownHash = h;
        logEvent('card_shown', { pick: card.pick, cardHash: h, card });
        announce(`You are on the clock. ${turnText(card.turn, card.made)}`);
      }
    }
  }
  const menuRows = () => [...$('dc-body').querySelectorAll('.dc-table tr[data-name]')];
  $('dc-toggle').addEventListener('click', () => {
    const card = currentCard();
    if (!card) return;
    cardFoldedAt = cardFoldedAt === card.pick ? null : card.pick;
    renderCard();
  });
  // A menu row works like a board row: click or Enter for his facts and note.
  function openMenuRow(tr, inNewTab, stay) {
    const p = playerByName(tr.dataset.name);
    if (!p) return;
    selectedName = p.name;
    updateSelection();
    openNote(p, inNewTab, stay);
  }
  $('dc-body').addEventListener('click', (e) => {
    const at = e.target.closest('button[data-name]') || e.target.closest('tr[data-name]');
    if (at) openMenuRow(at, e.ctrlKey || e.metaKey);
  });
  $('dc-body').addEventListener('keydown', (e) => {
    const tr = e.target.closest('tr[data-name]');
    if (!tr || (e.key !== 'ArrowDown' && e.key !== 'ArrowUp' && e.key !== 'Enter')) return;
    e.preventDefault();
    e.stopPropagation();
    if (e.key === 'Enter') { openMenuRow(tr, e.ctrlKey || e.metaKey); return; }
    const rows = menuRows();
    const next = rows[Math.min(Math.max(rows.indexOf(tr) + (e.key === 'ArrowDown' ? 1 : -1), 0), rows.length - 1)];
    next.focus();
    openMenuRow(next, false, true);
  });
  function focusCard() {
    const card = currentCard();
    if (!card) return;
    cardFoldedAt = null;
    renderCard();
    if (onePane()) showMobileView('pick');
    const row = menuRows().find(r => r.tabIndex === 0);
    (row || $('decision-card')).focus();
  }

  /* ---------- draft log (IndexedDB, append-only, JSON Lines on export) ----------
     localStorage holds only the current draft's id; the events (cards are
     ~10 KB each, answers longer) live in IndexedDB "ffda-log". Wall-clock
     times are recorded as data (`t`) and never read back by the card. */
  function idbBackend() {
    let dbp = null;
    const open = () => dbp || (dbp = new Promise((res, rej) => {
      const r = indexedDB.open('ffda-log', 1);
      r.onupgradeneeded = () => {
        const db = r.result;
        if (!db.objectStoreNames.contains('events')) db.createObjectStore('events', { keyPath: 'seq', autoIncrement: true });
        if (!db.objectStoreNames.contains('ask')) db.createObjectStore('ask', { keyPath: 'key' });
      };
      r.onsuccess = () => res(r.result);
      r.onerror = () => rej(r.error);
    }));
    const tx = (storeName, mode, fn) => open().then(db => new Promise((res, rej) => {
      const q = fn(db.transaction(storeName, mode).objectStore(storeName));
      q.onsuccess = () => res(q.result);
      q.onerror = () => rej(q.error);
    }));
    return {
      add: rec => tx('events', 'readwrite', s => s.add(rec)),
      all: () => tx('events', 'readonly', s => s.getAll()),
      askGet: key => tx('ask', 'readonly', s => s.get(key)),
      askPut: rec => tx('ask', 'readwrite', s => s.put(rec)),
    };
  }
  const logBackend = (() => {
    try { if (window.indexedDB) return idbBackend(); } catch (e) { /* blocked storage */ }
    const mem = memoryLogBackend();
    const asks = new Map();
    return Object.assign(mem, { askGet: async k => asks.get(k), askPut: async r => { asks.set(r.key, r); } });
  })();
  const draftLog = makeDraftLog(logBackend, () => Date.now());
  let logDraftId = store.load('logDraft', null);
  let logQueue = Promise.resolve();
  function logId() {
    if (!logDraftId) { logDraftId = `${SEASON}-${Date.now().toString(36)}`; store.save('logDraft', logDraftId); }
    return logDraftId;
  }
  function settingsForLog() {
    const s = Object.assign({}, settings, { apiKey: settings.apiKey ? '(set, not logged)' : '' });
    s.systemPrompt = sha256Hex(settings.systemPrompt || '').slice(0, 16);
    s.userPrompt = sha256Hex(settings.userPrompt || '').slice(0, 16);
    return s;
  }
  function logEvent(type, payload) {
    if (readOnly) return Promise.resolve();
    const id = logId();
    logQueue = logQueue.then(async () => {
      if (store.load('logStarted', null) !== id) {
        store.save('logStarted', id);
        await draftLog.append(id, 'draft_start', { season: SEASON, settings: settingsForLog(), league: DATA.league || null,
          contentHash: DATA.build && DATA.build.contentHash, generatedAt: DATA.generatedAt,
          rulesVersion: DATA.rules && DATA.rules.version, rules: DATA.rules || null, ruleOverrides,
          app: { name: 'ff-draft-tool', version: null, commit: null, note: 'the static bundle carries no app commit' } });
      }
      await draftLog.append(id, type, payload);
    }).catch(() => { /* the log must never break the draft */ });
    return logQueue;
  }
  function resetLogDraft() {
    logDraftId = null;
    store.remove('logDraft');
    store.remove('logStarted');
    store.remove('loggedPicks');
    store.remove('logEnded');
    lastCardShownHash = null;
  }
  // Pick-log events and divergence verdicts for everything that changed,
  // from the pure core; this only persists and logs what it returns.
  function syncFeed() {
    const d = derived();
    if (!d.entries.length && !logged.length && !logDraftId) return;
    const before = canonicalJson(divergences);
    const { events } = feedSync(core, feedCtx(), d);
    if (canonicalJson(divergences) !== before) store.save('divergences', divergences);
    if (events.length) {
      store.save('loggedPicks', { draft: logId(), list: logged });
      store.save('logEnded', logEnded ? logId() : null);
    }
    for (const ev of events) {
      const { type, ...payload } = ev;
      logEvent(type, payload);
    }
  }
  let loggedSettings = null;
  function logSettingsChange() {
    const keys = ['numTeams', 'numRounds', 'draftSlot', 'scoringFormat', 'botRanks', 'botAlgo', 'manualMode',
      'useClaudeCode', 'useOllama', 'model', 'ollamaModel', 'systemPrompt', 'userPrompt'];
    const now = settingsForLog();
    const snap = {};
    for (const k of keys) snap[k] = now[k];
    if (loggedSettings) {
      const changed = keys.filter(k => loggedSettings[k] !== snap[k]);
      if (changed.length && logDraftId) {
        logEvent('settings_change', { changed: Object.fromEntries(changed.map(k => [k, { from: loggedSettings[k], to: snap[k] }])) });
      }
    }
    loggedSettings = snap;
  }
  async function exportDraftLog() {
    if (!logDraftId) { setStatus('Nothing logged yet — the log starts with the first pick'); return; }
    await logQueue;
    const text = await draftLog.exportJsonl(logDraftId);
    const d = new Date();
    const day = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
    download(`ffda-draft-log-${SEASON}-${day}.jsonl`, text, 'application/x-ndjson');
    store.save('logExported', logDraftId);
    setStatus(`Draft log downloaded (${text.split('\n').filter(Boolean).length} events) — read it with node webapp/read_draft_log.cjs`);
    renderAlerts();
  }
  let logSaveEnabled = false;
  async function saveLogToRepo() {
    if (!logDraftId) return;
    await logQueue;
    try {
      const info = await localClaudeStatus();
      const text = await draftLog.exportJsonl(logDraftId);
      const r = await fetch('/api/draft-log', { method: 'POST',
        headers: { 'Content-Type': 'application/x-ndjson', 'X-FFDA-Token': info.token }, body: text });
      const j = await r.json().catch(() => ({}));
      setStatus(r.ok ? `Draft log saved as ${j.path}` : `Could not save the log: ${j.error || r.status}`);
    } catch (e) { setStatus(`Could not save the log: ${e.message}`); }
  }
  $('btn-export-log-settings').addEventListener('click', exportDraftLog);
  $('btn-save-log').addEventListener('click', saveLogToRepo);

  /* ---------- keyboard row selection ---------- */
  let lastSelIndex = 0;
  function updateSelection() {
    const i = visibleNames.indexOf(selectedName);
    if (i >= 0) lastSelIndex = i;
    // One row takes Tab; the arrows move from there.
    const stop = i >= 0 ? selectedName : visibleNames[0];
    document.querySelectorAll('#player-tbody tr[data-name]').forEach(tr => {
      tr.classList.toggle('selected', tr.dataset.name === selectedName);
      tr.tabIndex = tr.dataset.name === stop ? 0 : -1;
    });
  }

  function moveSelection(delta) {
    if (!visibleNames.length) return;
    const i = visibleNames.indexOf(selectedName);
    const next = i < 0
      ? (delta > 0 ? 0 : visibleNames.length - 1)
      : Math.min(Math.max(i + delta, 0), visibleNames.length - 1);
    selectedName = visibleNames[next];
    updateSelection();
    const tr = document.querySelector('#player-tbody tr.selected');
    if (tr) tr.scrollIntoView({ block: 'nearest' });
    if (tr && $('player-tbody').contains(document.activeElement)) tr.focus();
    showSelected();
  }
  $('player-tbody').addEventListener('focusin', (e) => {
    const tr = e.target.closest('tr[data-name]');
    if (tr && tr.dataset.name !== selectedName) { selectedName = tr.dataset.name; updateSelection(); }
  });
  // Moving through the board shows each player's facts: always on the clock,
  // otherwise only if a player tab is already up. Never over an open edit.
  function showSelected() {
    const card = currentCard();
    const p = selectedPlayer();
    if (!p || querying || (noteEditingName && noteEditingName !== p.name)) return;
    if ((card && card.onClock && !card.problem) || isNoteTab(activeTab)) openNote(p, false, true);
  }

  function selectedPlayer() {
    return selectedName ? (allPlayers().find(p => p.name === selectedName) || null) : null;
  }

  // Picking the selected row usually removes it from view; move the selection
  // to the row that takes its place so a rapid keyboard run keeps flowing.
  function keepSelectionNear(action) {
    const i = visibleNames.indexOf(selectedName);
    action();
    if (!visibleNames.includes(selectedName)) {
      selectedName = visibleNames[Math.min(Math.max(i, 0), visibleNames.length - 1)] || null;
      updateSelection();
    }
  }

  /* ---------- actions ---------- */
  // Un-picking an extension-sourced pick records an override instead of trying
  // to edit the scraped data, which the next scrape would just overwrite.
  function togglePicked(name) {
    const wasPicked = pickedSet().has(name);
    const entry = derived().entries.find(e => e.name === name);
    const rawFor = n => extPickedRaw.filter(r => matchName(r, allPlayers(), nameAliases) === n);
    if (wasPicked) {
      manualPicked.delete(name);
      if (entry && entry.src === 'feed') {
        // A feed pick (a bad match, usually): the room's name keeps its slot
        // in the log, unmatched, so the pick count stays right; he is a
        // board player again until the room lists him again.
        detached = [...new Set([...detached, ...rawFor(name)])];
      } else if (entry && entry.src !== 'manual') {
        unpicked.add(name);   // Sleeper / roster: cleared when he is available again
      }
    } else {
      const det = detached.filter(r => matchName(r, allPlayers(), nameAliases) === name);
      if (det.length) detached = detached.filter(r => !det.includes(r));
      else if (unpicked.has(name)) unpicked.delete(name);
      else manualPicked.add(name);
    }
    store.save('manualPicked', [...manualPicked]);
    store.save('unpicked', [...unpicked]);
    store.save('detached', detached);
    notePicksChanged();
    renderAll();
    // `p` used to change the board without a word; one stray keypress took
    // a player off it. Every toggle now says what happened, with its undo.
    setStatus(wasPicked ? `${name} is back on the board` : `Marked ${name} as picked`,
      { label: 'Undo', run: () => togglePicked(name) });
  }

  /* ---------- draft metadata ---------- */
  function saveDraftMeta(patch) {
    draftMeta = Object.assign({ season: SEASON }, draftMeta && draftMeta.v === DRAFT_META_VERSION
      ? draftMeta : {}, patch, { v: DRAFT_META_VERSION });
    store.save('draftMeta', draftMeta);
  }
  // After any change to the picks: count them and stamp the time, so the
  // next load can tell this draft from one left over from last season.
  function notePicksChanged() {
    invalidatePicks();
    const n = pickNumber();
    const fresh = draftMeta && draftMeta.v === DRAFT_META_VERSION;
    const prev = fresh ? draftMeta.pickCount || 0 : 0;
    const now = Date.now();
    const patch = { pickCount: n,
      firstPicks: extPickedRaw.slice(0, 3).concat([...manualPicked]).slice(0, 3) };
    if (n !== prev) patch.lastPickAt = now;
    if (n > 0 && !(fresh && draftMeta.startedAt)) patch.startedAt = now;
    saveDraftMeta(patch);
  }

  function setMark(name, v) {
    if (v === null) delete toDraft[name];
    else toDraft[name] = v;
    closeRatingMenu();
    savePrep('toDraft', toDraft);
    renderAll();
  }

  /* ---------- rating picker ---------- */
  /* Clicking the rating opens the five steps and you take the one you
     mean. The alternative — click to advance one step — needs four
     clicks to say "really bad" and only tells you the scale exists if
     you keep clicking. A menu shows the whole scale, in words, the
     first time you open it, and teaches its own number keys while it's
     up (1-5 also work straight from the board). */
  let ratingMenuFor = null;      // player the open menu belongs to, or null
  let ratingMenuAnchor = null;   // the rating button it hangs off

  function closeRatingMenu() {
    if (!ratingMenuFor) return;
    ratingMenuFor = null;
    ratingMenuAnchor = null;
    const el = $('rating-menu');
    el.hidden = true;
    el.innerHTML = '';
  }

  function openRatingMenu(name, anchor) {
    const cur = toDraft[name] || null;
    const el = $('rating-menu');
    ratingMenuFor = name;
    ratingMenuAnchor = anchor;
    el.innerHTML =
      `<p class="rating-menu-head">${escapeHtml(name)}</p>` +
      MARK_SCALE.map(s =>
        `<button type="button" class="rating-opt${s.v === cur ? ' is-current' : ''}" ` +
        `data-v="${s.v === null ? '' : s.v}">` +
        `<span class="rating-opt-glyph ${s.cls}">${s.glyph}</span>` +
        `<span class="rating-opt-word">${s.word}</span>` +
        `<kbd>${s.key}</kbd></button>`).join('');
    el.hidden = false;
    positionRatingMenu();

    el.querySelectorAll('.rating-opt').forEach(b => {
      b.addEventListener('click', () => setMark(name, b.dataset.v || null));
    });
    const cursor = el.querySelector('.is-current') || el.querySelector('.rating-opt');
    if (cursor) cursor.focus();
  }

  // Anchored under the button, then pulled back inside the window — rows
  // near the bottom or the right edge must not open off-screen.
  function positionRatingMenu() {
    const el = $('rating-menu');
    if (!ratingMenuAnchor) return;
    const r = ratingMenuAnchor.getBoundingClientRect();
    const box = el.getBoundingClientRect();
    const pad = 6;
    let top = r.bottom + 4;
    if (top + box.height > window.innerHeight - pad)
      top = Math.max(pad, r.top - box.height - 4);
    let left = r.right - box.width;
    left = Math.min(Math.max(pad, left), window.innerWidth - box.width - pad);
    el.style.top = `${top + window.scrollY}px`;
    el.style.left = `${left + window.scrollX}px`;
  }

  /* Scrolling the board moves the row the menu belongs to, so the menu goes
     with it — it does NOT close. Closing on any scroll event looks the same
     in normal use and then quietly eats the menu whenever a re-render
     happens to fire one. It closes only when its row is genuinely gone. */
  document.addEventListener('scroll', () => {
    if (!ratingMenuFor) return;
    const r = ratingMenuAnchor && ratingMenuAnchor.getBoundingClientRect();
    if (!r || !r.height || r.bottom < 0 || r.top > window.innerHeight) closeRatingMenu();
    else positionRatingMenu();
  }, true);
  window.addEventListener('resize', closeRatingMenu);
  document.addEventListener('mousedown', (e) => {
    if (ratingMenuFor && !e.target.closest('#rating-menu, .act-mark')) closeRatingMenu();
  });

  function toggleTeam(name) {
    const i = manualTeam.indexOf(name);
    if (i >= 0) manualTeam.splice(i, 1);
    else {
      manualTeam.push(name);
      // A player on my team is no longer available to draft or recommend.
      unpicked.delete(name);
      if (!extPickedCanonical().has(name)) manualPicked.add(name);
      store.save('manualPicked', [...manualPicked]);
      store.save('unpicked', [...unpicked]);
    }
    store.save('manualTeam', manualTeam);
    notePicksChanged();
    renderAll();
  }

  /* ---------- note tabs (Obsidian-style: click replaces, Ctrl+click adds) ---------- */
  function playerByName(name) {
    return allPlayers().find(p => p.name === name) || null;
  }

  function unsavedEditFor(name) {
    if (noteEditingName !== name) return false;
    const p = playerByName(name);
    return p ? $('note-textarea').value !== noteFor(p) : false;
  }

  // True = safe to drop any in-progress edit of `name` (none, unchanged, or
  // the user agreed to discard). Clears the editing state on the way out.
  function confirmDiscardEdit(name) {
    if (noteEditingName !== name) return true;
    if (unsavedEditFor(name) && !confirm(`Discard unsaved edits to ${name}'s note?`)) return false;
    noteEditingName = null;
    return true;
  }

  // 'ai' and 'board' are permanent tabs; everything else is a player note.
  function isNoteTab(tab) { return tab !== 'ai' && tab !== 'board'; }

  function touchTabHistory(tab) {
    dropFromTabHistory(tab);
    tabHistory.push(tab);
  }

  function dropFromTabHistory(tab) {
    const i = tabHistory.indexOf(tab);
    if (i >= 0) tabHistory.splice(i, 1);
  }

  // stay: keep the pane that is up (one-pane layout), as when moving with the keys.
  function openNote(player, inNewTab, stay) {
    const name = player.name;
    if (!openNotes.includes(name)) {
      const replaceTarget = inNewTab ? null : (isNoteTab(activeTab) ? activeTab : lastNoteTab);
      const i = replaceTarget ? openNotes.indexOf(replaceTarget) : -1;
      if (i >= 0) {
        if (!confirmDiscardEdit(replaceTarget)) return;
        openNotes[i] = name;
        dropFromTabHistory(replaceTarget);
      } else {
        openNotes.push(name);
      }
    }
    activeTab = name;
    tabsIdle = false;
    lastNoteTab = name;
    touchTabHistory(name);
    // Tapping a row on a phone is a request to read the note, so go there.
    if (onePane() && !stay) showMobileView('note');
    renderTabs();
  }

  function closeNote(name) {
    if (!confirmDiscardEdit(name)) return;
    const i = openNotes.indexOf(name);
    if (i < 0) return;
    openNotes.splice(i, 1);
    dropFromTabHistory(name);
    // Most recently visited tab that still exists ('ai'/'board' always do).
    const isOpen = (t) => !isNoteTab(t) || openNotes.includes(t);
    const fallback = [...tabHistory].reverse().find(isOpen) || 'ai';
    if (lastNoteTab === name) {
      lastNoteTab = [...tabHistory].reverse().find(t => isNoteTab(t) && openNotes.includes(t)) || null;
    }
    if (activeTab === name) activateTab(fallback);
    if (fallback === 'ai' && !aiMeta) tabsIdle = true;
    renderTabs();
  }

  function activateTab(tab) {
    activeTab = tab;
    tabsIdle = false;
    if (isNoteTab(tab)) lastNoteTab = tab;
    touchTabHistory(tab);
    // On a phone the panel is only on screen in two of the four views, so
    // jumping to a tab (B, A, the tab strip) has to bring its view along —
    // otherwise the tab switches behind whatever pane you're looking at.
    if (onePane()) showMobileView(tab === 'board' ? 'board' : 'note');
    renderTabs();
  }

  function renderTabs() {
    const strip = $('tab-strip');
    const hadFocus = strip.contains(document.activeElement);
    strip.innerHTML = '';
    // A real tablist: each tab is a role=tab button, and a note tab's close
    // control is its own focusable button beside it (a clickable span inside
    // a button was unreachable by keyboard and invalid markup).
    const panelFor = (tab) => tab === 'ai' ? 'ai-output' : tab === 'board' ? 'board-view' : 'note-view';
    const mkTab = (label, tab, closable, title) => {
      const wrap = document.createElement('div');
      wrap.className = 'tab-wrap' + (activeTab === tab ? ' active' : '');
      wrap.setAttribute('role', 'presentation');
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'tab' + (activeTab === tab ? ' active' : '');
      btn.title = title || label;
      btn.setAttribute('role', 'tab');
      btn.setAttribute('aria-selected', String(activeTab === tab));
      btn.setAttribute('aria-controls', panelFor(tab));
      btn.tabIndex = activeTab === tab ? 0 : -1;
      btn.id = 'tab-' + (tab === 'ai' || tab === 'board' ? tab : 'note-' + openNotes.indexOf(tab));
      const lbl = document.createElement('span');
      lbl.className = 'tab-label';
      lbl.textContent = label;
      btn.appendChild(lbl);
      btn.addEventListener('click', () => activateTab(tab));
      wrap.appendChild(btn);
      if (closable) {
        const x = document.createElement('button');
        x.type = 'button';
        x.className = 'tab-x';
        x.textContent = '×';
        x.title = 'Close (X / Esc)';
        x.setAttribute('aria-label', `Close ${label}'s note`);
        x.addEventListener('click', (e) => { e.stopPropagation(); closeNote(tab); });
        wrap.appendChild(x);
      }
      strip.appendChild(wrap);
    };
    mkTab('AI', 'ai', false, 'AI answer (A)');
    mkTab('Draft Board', 'board', false, 'Every team\'s picks so far (B)');
    for (const name of openNotes) mkTab(name, name, true);
    if (hadFocus) { const cur = strip.querySelector('.tab.active'); if (cur) cur.focus(); }

    $('ai-output').hidden = activeTab !== 'ai';
    $('board-view').hidden = activeTab !== 'board';
    $('note-view').hidden = activeTab === 'ai' || activeTab === 'board';
    $('right-panel').classList.toggle('board-up', activeTab === 'board');
    $('right-panel').classList.toggle('tabs-idle', tabsIdle);
    const activeBtn = strip.querySelector('.tab.active');
    if (activeBtn) $(panelFor(activeTab)).setAttribute('aria-labelledby', activeBtn.id);
    if (activeTab === 'board') renderBoard();
    else if (activeTab !== 'ai') renderNotePane();
    renderCard();   // the open player is marked on the menu
  }

  function renderNotePane() {
    const p = playerByName(activeTab);
    if (!p) return;
    const edited = noteEditedFor(p);
    const editing = noteEditingName === p.name;
    $('note-meta').textContent = `${p.team} ${p.pos}, ${rankLabel(p, (rankSample() || {}).rounds, settings.numTeams).none
      ? (priceWords(p, settings.numTeams) || 'no ADP') : `rank ${p.rank}`}` +
      `${edited ? ' · edited' : ''}`;
    renderCheck(p);
    // This season's Reddit gems: claim, date, link — nothing from a past season.
    const gems = gemsFor(p);
    $('note-findings').hidden = !gems.length;
    $('note-findings').innerHTML = !gems.length ? '' : `<p class="gem-head">Reddit gems, ${escapeHtml(String(DATA.gems.season))} ` +
      '<span class="muted">(single sourced claims, not verified)</span></p>' + gems.map(g =>
      `<p class="gem-row"><span class="gem-date">${escapeHtml(g.source_date || 'undated')}</span> ${escapeHtml(g.claim || '')}` +
      (g.status ? ` <span class="muted">[${escapeHtml(g.status)}]</span>` : '') +
      (g.permalink && /^https:\/\//.test(g.permalink) ? ` <a href="${escapeHtml(g.permalink)}" target="_blank" rel="noopener">source ↗</a>` : '') +
      '</p>').join('');
    $('note-editor').hidden = !editing;
    $('note-body').hidden = editing;
    $('btn-edit-note').hidden = editing;
    $('btn-revert-note').disabled = !edited;
    if (!editing) {
      // While editing, never touch the textarea — it holds the user's draft
      // (even across tab switches; the draft survives until Save or Cancel).
      const note = noteFor(p);
      $('note-body').innerHTML = note
        ? renderMarkdown(note)
        : '<p class="muted">No note for this player yet — click Edit to write one.</p>';
    }
  }

  /* ---------- Draft Board tab ---------- */
  function shortPlayerName(name) {
    const parts = name.split(/\s+/);
    return parts.length < 2 ? name : parts[0][0] + '. ' + parts.slice(1).join(' ');
  }

  function syncBoardToolbar(slot) {
    // League shape is auto/default (12 teams, 15 rounds, slot auto-detected);
    // the controls to change it only appear in debug/manual mode.
    const dbg = settings.manualMode;
    $('board-config').hidden = !dbg;
    $('board-config-summary').hidden = dbg;
    if (!dbg) {
      $('board-config-summary').textContent =
        `${settings.numTeams} teams · ${settings.numRounds} rounds · ` +
        (slot ? `your slot: ${slot}${settings.draftSlot >= 1 ? '' : ' (auto)'}` : 'your slot: not set') +
        ' · change in Settings → Draft';
    }
    const teamsSel = $('board-teams');
    if (!teamsSel.options.length) {
      for (const n of [8, 10, 12, 14, 16]) teamsSel.add(new Option(String(n), String(n)));
    }
    teamsSel.value = String(settings.numTeams);
    const slotSel = $('board-slot');
    slotSel.innerHTML = '';
    slotSel.add(new Option('auto', '0'));
    for (let i = 1; i <= settings.numTeams; i++) slotSel.add(new Option(String(i), String(i)));
    slotSel.value = String(
      settings.draftSlot >= 1 && settings.draftSlot <= settings.numTeams ? settings.draftSlot : 0);
    $('board-rounds').value = settings.numRounds;
    $('board-bot-ranks').value = settings.botRanks || 'auto';
    $('board-bot-algo').value = settings.botAlgo || 'need';
    // The button states the assumption instead of hiding it behind a gear —
    // "which ranking do the bots use" is the question every surprising
    // prediction comes back to, so the answer is always on screen.
    $('bot-config-label').textContent = 'Bots: ' + botRanksLabel();
    // Predict mode is a toggle: while it's on (and auto-updating), the only
    // button that makes sense is the way out.
    $('btn-predict').hidden = predictMode;
    $('btn-clear-predict').hidden = !predictMode;
  }

  // Human name for the ranking the bots sort on. 'auto' resolves the same way
  // computePrediction() does, so the label never claims a source the
  // simulation didn't actually use.
  function botRanksLabel() {
    const src = !settings.botRanks || settings.botRanks === 'auto'
      ? (draftSite() === 'sleeper' ? 'sleeper' : 'espn')
      : settings.botRanks;
    return { espn: 'ESPN ADP', sleeper: 'Sleeper rank', mine: 'my board' }[src] || src;
  }

  // Above the grid: why there is no "next pick", or what the simulation shows.
  function renderOutlook(info) {
    const el = $('board-outlook');
    el.hidden = Boolean(info) && !predicted;
    if (!info) {
      // Name the actual cause: rounds set too low, slot unknown, or done.
      const why = nextPickProblem();
      const fix = why.fixRounds
        ? ` <button type="button" class="ol-fix" data-rounds="${why.fixRounds}">Set ${why.fixRounds} rounds</button>` : '';
      el.innerHTML = `<span class="${why.kind === 'over' || why.kind === 'complete' ? 'ol-warn' : 'muted'}">` +
        `${escapeHtml(why.text)}</span>${fix}`;
      const b = el.querySelector('.ol-fix');
      if (b) b.addEventListener('click', () => {
        settings.numRounds = parseInt(b.dataset.rounds, 10);
        store.save('settings', settings);
        setStatus(`Rounds set to ${settings.numRounds}`);
        if (predictMode) computePrediction();
        renderAll();
      });
      return;
    }
    if (!predicted) return;
    el.innerHTML = `<span class="muted">${info.until <= 0 ? `You're on the clock: make the pick in ${siteTab()}.`
      : `Dashed picks are simulated up to your pick ${info.next}, from ${escapeHtml(botRanksLabel())}. They change as real picks come in.`}</span>`;
  }
  // One persistent polite live region for "your turn" news: the outlook and
  // header are rebuilt on every render, which screen readers can't follow.
  let lastAnnounced = '';
  function announce(text) {
    if (!text || text === lastAnnounced) return;
    lastAnnounced = text;
    const el = $('sr-live');
    if (el) el.textContent = text;
  }

  // Below this a cell can't hold even a shortened name, so the board stops
  // shrinking columns and starts scrolling sideways instead. That is the
  // whole phone story for this grid: 12 columns will never fit 375px.
  const BD_MIN_COL = 64;

  // Width one team column gets at a given wrapper width, before the floor.
  // Mirrors the grid template: round gutter + padding + inter-column gaps.
  function boardColWidth(wrapW, teams) {
    return (wrapW - 21 - 0.8 * 15 - 2 * teams) / teams;
  }

  // Cell text scales to the column width: as large as fits where there's
  // room, smaller (never unreadable) when 12+ columns share a narrow panel.
  // Everything else in a cell is sized in em off this, so one number drives
  // the whole grid. Re-run on resize, not just on render — the panel divider
  // changes the width without changing the board's contents.
  function sizeBoardFont() {
    const wrap = $('board-grid-wrap');
    const grid = $('board-grid');
    if (!wrap || !grid || !wrap.clientWidth) return;
    const teams = settings.numTeams;
    // Once the floor kicks in the columns are BD_MIN_COL wide regardless of
    // the wrapper, so size the text off that and not off the squeezed share.
    const colW = Math.max(BD_MIN_COL, boardColWidth(wrap.clientWidth, teams));
    // Sized to fit ~10 bold characters, which covers the median shortened
    // name ("J. Chase", 9 chars). Longer ones wrap to a second line rather
    // than holding the whole grid down to their width.
    // Rounded, and only written when it actually changes: resizing the text
    // resizes the grid, which can add or remove the scrollbar this
    // measurement depends on. Quantising keeps that from oscillating.
    const px = Math.round(Math.max(12, Math.min(16, (colW - 10) / 5.6)) * 2) / 2;
    const next = px + 'px';
    if (grid.style.getPropertyValue('--bd-font') !== next) {
      grid.style.setProperty('--bd-font', next);
    }
  }

  function renderBoard() {
    const teams = settings.numTeams;
    const rounds = settings.numRounds;
    const entries = pickLogEntries();
    const made = entries.length;
    const info = yourNextPick(entries);
    const slot = info ? info.slot : effectiveSlot(entries);
    syncBoardToolbar(slot);
    const counts = rosterCountsByTeam(entries, teams);
    const predByPick = new Map();
    if (predicted) for (const pr of predicted) predByPick.set(pr.pick, pr);

    renderOutlook(info);

    const grid = $('board-grid');
    // Equal columns that grow with the panel: on a normal window the board
    // fills the width and never scrolls sideways. On a phone the columns hit
    // their floor and the board pans instead — a 12-wide grid squeezed into
    // 375px would be twelve columns of ellipsis.
    const wrapW = $('board-grid-wrap').clientWidth;
    const min = wrapW && boardColWidth(wrapW, teams) < BD_MIN_COL ? `${BD_MIN_COL}px` : '0';
    grid.style.gridTemplateColumns = `1.4em repeat(${teams}, minmax(${min}, 1fr))`;
    sizeBoardFont();
    grid.innerHTML = '';

    // The round the draft is in right now — the "badly needs" threshold.
    const curRound = Math.min(Math.ceil((made + 1) / teams), rounds);

    // Corner above the round numbers. Classed so it can stay pinned with them
    // when the board is being panned sideways on a narrow screen.
    const corner = document.createElement('div');
    corner.className = 'bd-corner';
    grid.appendChild(corner);
    for (let t = 1; t <= teams; t++) {
      const h = document.createElement('button');
      h.type = 'button';
      h.className = 'bd-head' + (slot === t ? ' your-col' : '');
      const c = counts[t - 1];
      const needs = Object.keys(STARTER_SLOTS)
        .filter(pos => pos !== 'K' && pos !== 'DST' && (c[pos] || 0) < STARTER_SLOTS[pos]);
      const badly = new Set(needs.filter(pos => !c[pos] && curRound >= BADLY_NEEDED_BY_ROUND[pos]));
      const roster = BOARD_POS_ORDER
        .filter(pos => c[pos]).map(pos => `${pos} ${c[pos]}`).join(', ');
      h.title = (slot === t ? 'Your team' : `Team ${t} — click to make this your draft slot (asks first)`) +
        (roster ? ` · has ${roster}` : ' · empty roster') +
        (needs.length
          ? ' · ' + needs.map(pos => badly.has(pos)
              ? `REALLY needs ${pos} (round ${curRound}, none yet)` : `needs ${pos}`).join(' · ')
          : ' · starters filled');
      // What they've actually drafted, one line per position they own —
      // positions at zero are simply absent. Draft-priority order, so the
      // lines that matter most sit closest to the team name. The headers all
      // share a row of the grid, so they already size to the busiest team;
      // a team with 3 RBs stays one line, and everyone grows only when
      // someone spreads across more positions.
      const hasLine = '<div class="bd-has">' + BOARD_POS_ORDER
        .filter(pos => c[pos])
        .map(pos => `<span>${pos} ${c[pos]}</span>`).join('') + '</div>';
      // A team that's badly short says so in the header, in words — it was
      // only in the hover, and it's the "a QB run is coming" warning.
      const needLine = badly.size
        ? '<div class="bd-need">' + [...badly].map(pos => `<span class="need-bad">needs ${pos}</span>`).join('') + '</div>'
        : '';
      h.innerHTML = `<div class="bd-team-name">${slot === t ? '★ You' : 'Team ' + t}</div>` +
        hasLine + needLine;
      h.setAttribute('aria-label', h.title);
      // Clicking a header used to change your draft slot silently — one
      // stray click re-pointed every "your pick" marker. It now asks.
      h.addEventListener('click', () => {
        const next = settings.draftSlot === t ? 0 : t;
        const q = next
          ? `Set your draft slot to ${t}? Every "your pick" marker and the suggestion move with it.`
          : `Clear your draft slot (${t}) and go back to detecting it from your first pick?`;
        if (!confirm(q)) return;
        settings.draftSlot = next;
        store.save('settings', settings);
        if (predictMode) computePrediction(); // the window is defined by your slot
        setStatus(next ? `Draft slot set to ${t}` : 'Draft slot cleared — auto-detect from your first pick');
        renderAll(); // the pink marker on the main board and the setup card move too
      });
      grid.appendChild(h);
    }

    for (let round = 1; round <= rounds; round++) {
      const rl = document.createElement('div');
      rl.className = 'bd-round';
      rl.textContent = String(round);
      rl.title = `Round ${round}`;
      grid.appendChild(rl);
      for (let col = 1; col <= teams; col++) {
        // Snake: odd rounds run 1..T, even rounds T..1.
        const n = round % 2 === 1 ? (round - 1) * teams + col : round * teams - col + 1;
        const pickLabel = `${round}.${String(n - (round - 1) * teams).padStart(2, '0')}`;
        const cell = document.createElement('div');
        let cls = 'bd-cell';
        if (col === slot) cls += ' your-col';
        // A filled cell reads top-to-bottom like any draft board: pick
        // number, name, then position and NFL team. The full name is in the
        // tooltip for the few that don't fit on one line.
        const fill = (name, pos, nfl, sim) =>
          `<div class="bd-pick">${pickLabel}${sim ? ' · sim' : ''}</div>` +
          `<div class="bd-name">${escapeHtml(shortPlayerName(name))}</div>` +
          `<div class="bd-meta">${escapeHtml(pos === 'UNK' ? (nfl || '') : pos + (nfl ? ' · ' + nfl : ''))}</div>`;
        if (n <= made) {
          const en = entries[n - 1];
          const pos = en.player ? normPos(en.player.pos) : 'UNK';
          cls += ` done pos-${pos}`;
          cell.title = `#${n} (${pickLabel}) — ${en.name}` +
            (en.player ? ` (${en.player.team} ${en.player.pos})` : '');
          cell.innerHTML = fill(en.name, pos, en.player ? en.player.team : '');
        } else if (predByPick.has(n)) {
          const pr = predByPick.get(n);
          cls += ` pred pos-${pr.pos}`;
          cell.title = `#${n} (${pickLabel}) — predicted: ${pr.name} (${pr.pos})`;
          cell.innerHTML = fill(pr.name, pr.pos, pr.nfl, true);
        } else {
          cls += ' empty';
          cell.title = `Pick #${n}` + (col === slot ? ' — yours' : '');
          cell.innerHTML = `<div class="bd-pick">${pickLabel}</div>`;
        }
        if (info && n === info.next) {
          cls += ' next-your';
          if (info.until <= 0) {
            // Your turn, right now. This cell goes solid pink and says so —
            // it's the one thing on the board you must not scroll past.
            // (info.next is always an unmade, unpredicted pick, so there's no
            // player content here to overwrite.)
            cls += ' on-clock';
            cell.innerHTML = `<div class="bd-pick">${pickLabel}</div>` +
              '<div class="bd-clock">YOUR PICK</div>';
            cell.title = `Pick ${n} — you're on the clock. Make it in ${siteTab()}.`;
          } else {
            cell.title += ' — your next pick';
          }
        }
        cell.className = cls;
        grid.appendChild(cell);
      }
    }
  }

  // Simulate only the picks between now and YOUR next turn — that's the
  // decision-relevant window ("who makes it back to me?"), not the whole
  // draft. By default opponents don't share your board: they draft by their
  // own site's rankings (ESPN or Sleeper, whichever the draft is on),
  // need-adjusted — but the toolbar's "Bots follow" / "Bot style" selects
  // can pin the ranking source or drop the need filter.
  //
  // Recomputes from the current live state and returns the pick info (or
  // null when your slot is unknown). In predict mode renderAll() calls this
  // again after every real pick, so the simulation tracks the live draft.
  // On the clock (until 0) there is nothing to simulate before your pick.
  function computePrediction() {
    predicted = null;
    const teams = settings.numTeams;
    const rounds = settings.numRounds;
    const entries = pickLogEntries();
    const info = yourNextPick(entries);
    if (!info) return null;
    const picked = pickedSet();
    const num = (v) => { const n = parseInt(v, 10); return isFinite(n) ? n : Infinity; };
    const effRank = (p) => {
      const o = rankOverrideFor(p);
      return o === null ? (p.rankNum || 9999) : o;
    };
    const src = !settings.botRanks || settings.botRanks === 'auto'
      ? (draftSite() === 'sleeper' ? 'sleeper' : 'espn')
      : settings.botRanks;
    // 'mine' = your board order, edits included; a site column falls back to
    // board rank for players the site didn't rank (num() -> Infinity).
    const botRank = src === 'mine' ? effRank : (p) => num(p[src]);
    const algo = settings.botAlgo;
    const avail = boardPlayers()
      .filter(p => !picked.has(p.name))
      .sort((a, b) => (botRank(a) - botRank(b)) || ((a.rankNum || 9999) - (b.rankNum || 9999)));
    const made = Math.max(entries.length, pickNumber());
    predicted = predictDraft(avail, rosterCountsByTeam(entries, teams),
      made + 1, info.next - 1, teams, rounds, algo);

    return info;
  }

  // The "Simulate to my pick" button: turn predict mode on. From here on the
  // simulation refreshes itself after every real pick, until Return to live.
  function runPrediction() {
    const info = computePrediction();
    if (!info) {
      setStatus(nextPickProblem().text);
      renderBoard();
      return;
    }
    predictMode = true;
    store.save('predictMode', true);
    setStatus(info.until <= 0
      ? `You're on the clock. The simulation continues after you pick in ${siteTab()}`
      : `Simulated the ${info.until} picks before your turn (#${info.next}) — ` +
        'stays on and re-simulates as real picks come in');
    renderTable();
    renderBoard();
  }

  /* ---------- extension bridge (see chrome-extension/bridge.js) ---------- */

  /* Your prep — the marks you set, the notes you rewrote, the ranks you
     imported — is work you can't get back, and localStorage is the wrong
     place to keep the only copy of it: "clear browsing data" wipes it, and
     it doesn't follow you from one origin to another (a local copy of the
     tool and foss.football are separate stores). So when the extension is
     installed we mirror prep into chrome.storage.local, which survives both.
     localStorage stays the working copy — synchronous, always there,
     unchanged when there's no extension — and the mirror is a backup that
     wins only when it is newer than what this browser has. */
  const PREP_FIELDS = ['toDraft', 'noteOverrides', 'rankOverrides'];

  function savePrep(key, value) {
    store.save(key, value);
    mirrorPrep();
  }

  function mirrorPrep() {
    const at = Date.now();
    store.save('prepSavedAt', at);
    // Harmless when no extension is listening — nobody answers.
    window.postMessage({ source: 'ffda-page', type: 'save-prep',
      prep: { savedAt: at, toDraft, noteOverrides, rankOverrides } }, '*');
  }

  // The extension's copy is newer than this browser's: adopt it wholesale.
  // Whole-blob, not per-player: merging two edit histories without a real
  // sync protocol invents a third state that neither browser ever had.
  function adoptPrep(prep) {
    if (!prep || typeof prep !== 'object') return false;
    const mine = store.load('prepSavedAt', 0);
    if (!(prep.savedAt > mine)) return false;
    if (noteEditingName) return false;   // never yank a note out from under an edit
    toDraft = prep.toDraft || {};
    noteOverrides = prep.noteOverrides || {};
    rankOverrides = prep.rankOverrides || {};
    invalidatePicks(); // rank overrides reorder the board-order fallback in the pick log
    for (const f of PREP_FIELDS) store.save(f, { toDraft, noteOverrides, rankOverrides }[f]);
    store.save('prepSavedAt', prep.savedAt);
    return true;
  }

  window.addEventListener('message', (event) => {
    if (event.source !== window) return;
    const msg = event.data;
    if (!msg || msg.source !== 'ffda-ext') return;

    extDetected = true;
    const src = msg.type === 'state' && msg.data && msg.data.draft_source;
    if (src && src.site === 'sleeper' && Date.now() - (src.updatedAt || 0) < 60000 && src.draftId !== store.load('sourceDeclined', null)) followSleeper(src.draftId, 'extension');
    receiveFeed(msg);
  });

  // One door for every source: the extension, a site's API, a pasted list.
  // False when the payload is held for your answer.
  function receiveFeed(msg) {
    if (msg.type === 'state' && msg.data) {
      // Draft payloads wait while the "which draft is this?" prompt is up,
      // and a payload that cannot belong to the saved draft raises it.
      const draftKeys = ['picked_players', 'roster_players', 'available_players', 'draft_clock', 'draft_info'].filter(k => msg.data[k]);
      if (draftKeys.length) {
        if (guard) { heldFeed.push(msg.data); renderExtStatus(); return false; }
        const r = sourceConflict(core, msg.data, feedCtx()) || (feedChecksOff ? null : feedProblem(msg.data));
        if (r) {
          heldFeed.push(msg.data);
          openGuard('feed', r);
          renderExtStatus();
          return false;
        }
      }
    }
    applyExtMessage(msg);
    return true;
  }

  /* ---------- other sites: Sleeper's public API, a pasted pick list ---------- */
  let source = null;      // {id, poller, by}: by 'you', 'extension' (an open Sleeper room) or 'reload'
  function sourceStatus(text, bad) {
    $('source-status').textContent = text;
    $('source-status').classList.toggle('setup-off', Boolean(bad));
  }
  function showSourceNotes(message) {
    $('source-notes').innerHTML = sourceNotes(message).map(t => `<li>${escapeHtml(t)}</li>`).join('');
  }
  function receiveSource(message) {
    const data = DraftSources.toFeed(message, Date.now());
    // The open Sleeper tab shows your own picks at once; the API is up to
    // half a minute behind, so it must not take the newest one away.
    const mine = extState.roster_players;
    if (mine && !mine.via && Date.now() - (mine.updatedAt || 0) < 60000) delete data.roster_players;
    const applied = receiveFeed({ type: 'state', data });
    if (message.via === 'api' && message.status === 'complete') store.remove('sleeperDraft');   // nothing left to follow after a reload
    const notes = message.unsupported.concat(message.problems);
    if (notes.length) logEvent('source_notes', { site: message.site, notes });
    showSourceNotes(message);
    openBlockIfNeeded();
    return applied;
  }
  // Stop reading a draft. Declined: the extension's open Sleeper room must
  // not bring it back by itself; following its link again does.
  function stopFollowing(declinedId) {
    if (source) source.poller.stop();
    source = null;
    store.remove('sleeperDraft');
    if (declinedId) store.save('sourceDeclined', declinedId);
    sourceStatus('Not following a draft.');
  }
  // The site's id of the draft in the log, when it came with one.
  const savedSourceId = () => (extState.draft_info || {}).draftId || (extState.draft_source || {}).draftId || null;
  function followSleeper(id, by) {
    if (source && source.id === id) return;
    if (source) source.poller.stop();
    store.save('sleeperDraft', id);
    source = { id, by, poller: DraftSources.createPoller({
      load: DraftSources.sleeper.loader(id, (u, o) => fetch(u, o), { mySlot: () => derived().slot }),
      onMessage: receiveSource,
      onState: s => {
        sourceStatus(`Sleeper draft: ${s.text}`, s.state !== 'ok' && s.state !== 'done');
        if (s.state === 'done' || s.state === 'failed') store.remove('sleeperDraft');
      } }) };
    source.poller.start();
  }
  $('btn-source-follow').addEventListener('click', () => {
    const id = DraftSources.sleeper.parseRef($('source-link').value);
    if (!id) { sourceStatus('That is not a Sleeper draft link. Open the draft on sleeper.com and copy the address, like https://sleeper.com/draft/nfl/123…', true); return; }
    stopFollowing();
    store.remove('sourceDeclined');
    followSleeper(id, 'you');
  });
  $('btn-source-stop').addEventListener('click', () => stopFollowing(source && source.id));
  $('btn-paste-picks').addEventListener('click', () => {
    const info = extState.draft_info;
    const prev = info && info.via === 'paste' ? { picks: (extState.picked_players || {}).picks || [] } : null;
    const message = DraftSources.paste.parse($('source-paste').value, { teams: settings.numTeams, rounds: settings.numRounds,
      mySlot: settings.draftSlot, prev, startPick: prev ? prev.picks.length + 1 : 1,
      isPlayer: n => Boolean(fuzzyMatchPlayer(n, allPlayers())) });
    const held = message.picks.length > 0 && !receiveSource(message);
    sourceStatus(`${message.picks.length} picks in the list` + (message.unread.length ? `, ${message.unread.length} lines not read` : ''), message.unread.length > 0);
    showSourceNotes(message);
    if (!message.unread.length && !held) $('source-paste').value = '';
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden && source) source.poller.now(); });
  if (store.load('sleeperDraft', null)) followSleeper(store.load('sleeperDraft', null), 'reload');

  // Would this payload put another draft's picks into the saved one?
  function feedProblem(data) {
    return feedProblemFor(core, data, allPlayers(), settings.numTeams, Date.now());
  }

  function applyExtMessage(msg) {
    // The bridge says hello with an empty payload before any draft page has
    // been scraped; that is not "data received", it is just a handshake.
    let gotData = false;
    let gotPrep = false;
    if (msg.type === 'state' && msg.data) {
      const applied = feedApply(core, msg.data, feedCtx());
      gotData = applied.gotData;
      if (applied.removed && applied.removed.length) {
        logEvent('pick_removed', { names: applied.removed, why: 'the room no longer lists them (undo)' });
        setTimeout(() => setStatus(`The draft room took back: ${applied.removed.join(', ')} — removed from the pick log`), 0);
      }
      // Prep rides along with every state push. Either the extension has a
      // newer copy and we take it, or ours is newer and it should have it.
      if (adoptPrep(msg.data.prep)) gotPrep = true;
      else if (!msg.data.prep || msg.data.prep.savedAt < store.load('prepSavedAt', 0)) mirrorPrep();
    }
    if (!gotData && !gotPrep) { renderExtStatus(); return; }

    if (gotData) {
      lastExtDataAt = Date.now();
      invalidatePicks();
      store.save('extState', extState);
      store.save('extPickedRaw', extPickedRaw);
      store.save('tickerDir', tickerDir);
      store.save('sleeperLog', sleeperLog);
      store.save('missing', missing);
      store.save('detached', detached);
      store.save('unpicked', [...unpicked]);
      notePicksChanged();
    }
    setStatus(gotPrep && !gotData
      ? 'Your marks and note edits came back from the extension'
      : gotPrep ? 'Draft data and your saved prep received from the extension'
      : 'Draft data received from extension');
    renderAll();
  }

  /* ---------- blocking screen: wrong season, past draft, unsupported lineup ---------- */
  function blockKey(problems) {
    return `${(DATA.build && DATA.build.contentHash) || ''}|${problems.map(p => p.id).join(',')}`;
  }
  function currentBlocks() { return blockingProblems({ season: SEASON, league: activeLeague(), now: Date.now() }); }
  function seasonBlocked() {
    return currentBlocks().some(p => ['season', 'league-season', 'past-draft'].includes(p.id));
  }
  function openBlockIfNeeded(then) {
    const problems = currentBlocks();
    if (!problems.length || store.load('blockAck', null) === blockKey(problems)) return false;
    $('block-list').innerHTML = problems.map(p => `<li>${escapeHtml(p.text)}</li>`).join('');
    const dlg = $('block-dialog');
    dlg.onclose = null;
    $('btn-block-ack').onclick = () => {
      store.save('blockAck', blockKey(problems));
      logEvent('block_ack', { problems: problems.map(p => p.id), season: SEASON });
      dlg.close();
      setStatus('Using an out-of-date board or league file — your list is made from it as it is');
      renderAll();
      if (then) then();
    };
    if (!dlg.open) dlg.showModal();
    $('btn-block-ack').focus();
    return true;
  }
  $('block-dialog').addEventListener('cancel', (e) => e.preventDefault());

  /* ---------- "which draft is this?" prompt ----------
     Blocks the board (a modal dialog: nothing on the board is safe to act on
     until this is answered) when the saved picks may belong to another
     draft. Continue keeps everything; New draft archives the old state under
     a dated key — nothing is deleted — and starts clean. */
  function savedPickCount() {
    return pickNumber();
  }
  function savedDraftWhen(at) {
    const stamps = ['picked_players', 'available_players', 'roster_players']
      .map(k => extState[k] && extState[k].updatedAt).filter(Boolean);
    const t = at || (draftMeta && draftMeta.v === DRAFT_META_VERSION &&
      (draftMeta.lastPickAt || draftMeta.startedAt)) || (stamps.length ? Math.max(...stamps) : 0);
    return t ? new Date(t).toLocaleString([], { year: 'numeric', month: 'short', day: 'numeric',
      hour: 'numeric', minute: '2-digit' }) : 'an unknown date';
  }
  function openGuard(kind, reason) {
    const picks = savedPickCount();
    guard = { kind, reason, picks };
    const { title, why } = guardText(reason, picks, savedDraftWhen(), Date.now());
    if (picks > 0) logEvent('guard', { kind, reason: reason.reason, picks, title });
    $('guard-title').textContent = title;
    $('guard-why').textContent = why;
    $('guard-feed').hidden = kind !== 'feed';
    $('btn-guard-cancel').hidden = kind !== 'manual';
    $('btn-guard-continue').hidden = kind === 'manual';
    $('btn-guard-continue').textContent = reason.reason === 'otherSource' ? 'Keep the saved draft' : 'Continue this draft';
    const dlg = $('guard-dialog');
    if (!dlg.open) dlg.showModal();
    $(kind === 'manual' ? 'btn-guard-cancel' : 'btn-guard-continue').focus();
  }
  function closeGuard() {
    const dlg = $('guard-dialog');
    if (dlg.open) dlg.close();
    guard = null;
  }
  // Escape must not dismiss it unanswered — except the manual "New draft",
  // where Escape means cancel.
  $('guard-dialog').addEventListener('cancel', (e) => {
    if (guard && guard.kind === 'manual') { closeGuard(); return; }
    e.preventDefault();
  });
  function releaseHeld(filter) {
    const held = heldFeed;
    heldFeed = [];
    for (const data of held) if (!filter || filter(data)) applyExtMessage({ type: 'state', data });
  }
  function continueSavedDraft() {
    const g = guard;
    closeGuard();
    const refused = g && g.reason.reason === 'otherSource' ? g.reason : null;
    if (refused) {
      if (refused.via === 'api') stopFollowing(refused.draftId);
    } else if (g && g.kind === 'feed') feedChecksOff = true;
    // You said this is the draft: record that, so it isn't asked again
    // until it really does go quiet for a day.
    saveDraftMeta({ season: SEASON, ackAt: Date.now(),
      startedAt: (draftMeta && draftMeta.v === DRAFT_META_VERSION && draftMeta.startedAt) || Date.now(),
      pickCount: savedPickCount() });
    if (g) logEvent('guard_answer', { kind: g.kind, answer: 'continue' });
    releaseHeld(refused ? d => !d.draft_info : null);
    setStatus(refused ? 'Kept the saved draft; the other list was left out' : g && g.kind === 'feed' ? 'Continuing the saved draft — incoming picks merged into it'
      : 'Continuing the saved draft');
    renderAll();
  }
  function startNewDraft() {
    const g = guard || { kind: 'manual' };
    closeGuard();
    archiveWhy = g.kind === 'feed' ? `new draft (feed: ${g.reason && g.reason.reason})` : g.kind === 'manual' ? 'new draft' : `new draft (${g.reason && g.reason.reason})`;
    const key = archiveDraft();
    archiveWhy = null;
    if (key === null) { renderAll(); return; } // archive failed: keep the old draft, banner says why
    if (logDraftId) logEvent('guard_answer', { kind: g.kind, answer: 'new draft', archivedAs: key });
    resetLogDraft();
    // The list you were asked about is the new draft, and so is a Sleeper
    // room the extension opened while last season's picks were still up.
    const wanted = g.reason && g.reason.reason === 'otherSource' ? g.reason : null;
    const next = wanted ? (wanted.via === 'api' ? wanted.draftId : null)
      : g.kind === 'load' && source && source.by === 'extension' && source.id !== savedSourceId() ? source.id : null;
    clearDraftState();
    if (next) { store.remove('sourceDeclined'); followSleeper(next, 'you'); }
    draftMeta = null;
    saveDraftMeta({ season: SEASON, startedAt: null, lastPickAt: null, pickCount: 0,
      firstPicks: [], setupConfirmedAt: null });
    if (g.kind === 'feed') {
      // The held payload IS the new draft: apply it, and nothing else that came in meanwhile.
      releaseHeld(d => Boolean(d.draft_info) === Boolean(wanted));
    } else {
      // The extension's stored copy is the old draft: clear it, keep only
      // payloads stamped within the last day (a draft that just started).
      window.postMessage({ source: 'ffda-page', type: 'clear-state' }, '*');
      const now = Date.now();
      releaseHeld(d => !d.draft_info && !feedIsOld(['picked_players', 'roster_players', 'available_players']
        .map(k => d[k]).filter(Boolean), now));
    }
    setStatus(`New draft started — the old one is archived as ${key}`);
    renderAll();
  }
  // Copy the current draft state under a dated key. Returns the key, or null
  // if the browser refused the write (the old state is then left in place).
  function archiveDraft() {
    const d = new Date();
    const stamp = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-` +
      `${String(d.getDate()).padStart(2, '0')}T${String(d.getHours()).padStart(2, '0')}` +
      `${String(d.getMinutes()).padStart(2, '0')}${String(d.getSeconds()).padStart(2, '0')}`;
    let key = `archive.${stamp}`;
    for (let i = 2; store.load(key, null) !== null; i++) key = `archive.${stamp}-${i}`;   // two archives in one second
    // Everything a discard could lose: the draft, your prep (ratings, note
    // edits, imported ranks), your gate switches and settings (no API key).
    const ok = store.save(key, {
      archivedAt: d.toISOString(), why: archiveWhy || 'new draft', meta: draftMeta, season: (draftMeta && draftMeta.season) || SEASON,
      extPickedRaw, extState, tickerDir, sleeperLog, posOverrides, nameAliases, detached, missing, divergences, logDraftId, logged, logEnded,
      picks: pickNumber(),
      manualPicked: [...manualPicked], manualTeam, unpicked: [...unpicked], advice,
      toDraft, noteOverrides, rankOverrides, ruleOverrides, settings: Object.assign({}, settings, { apiKey: '' }),
    });
    if (!ok) return null;
    const index = store.load('archives', []);
    if (!index.includes(key)) index.push(key);
    store.save('archives', index);
    return 'ffda.' + key;
  }
  let archiveWhy = null;
  // Put an archived draft back. The draft on screen is archived first, so a
  // restore is itself recoverable.
  function restoreArchive(key) {
    const a = store.load(key, null);
    if (!a) { setStatus(`Archive ${key} is missing or unreadable`); return; }
    archiveWhy = 'before a restore';
    const saved = archiveDraft();
    archiveWhy = null;
    if (saved === null) { setStatus('Could not archive the current draft first (storage full?) — nothing restored'); return; }
    clearDraftState();
    // Prep, gate switches and settings come back too (your API key stays).
    if (a.toDraft) toDraft = a.toDraft;
    if (a.noteOverrides) noteOverrides = a.noteOverrides;
    if (a.rankOverrides) rankOverrides = a.rankOverrides;
    if (a.ruleOverrides) ruleOverrides = a.ruleOverrides;
    if (a.settings) settings = Object.assign({}, DEFAULT_SETTINGS, a.settings, { apiKey: settings.apiKey });
    if (a.extState && a.extState.draft_info && a.extState.draft_info.draftId === store.load('sourceDeclined', null)) store.remove('sourceDeclined');
    nameAliases = a.nameAliases || {};
    detached = a.detached || [];
    missing = a.missing || {};
    for (const [k, v] of Object.entries({ toDraft, noteOverrides, rankOverrides, ruleOverrides, settings, nameAliases, detached, missing })) store.save(k, v);
    mirrorPrep();
    engineMemo = { key: null, engine: null };
    extPickedRaw = a.extPickedRaw || [];
    extState = a.extState || {};
    tickerDir = a.tickerDir || null;
    sleeperLog = a.sleeperLog || [];
    posOverrides = a.posOverrides || {};
    divergences = a.divergences || {};
    logged = a.logged || [];
    logEnded = Boolean(a.logEnded);
    manualPicked = new Set(a.manualPicked || []);
    manualTeam = a.manualTeam || [];
    unpicked = new Set(a.unpicked || []);
    advice = a.advice || null;
    for (const [k, v] of Object.entries({ extPickedRaw, extState, tickerDir, sleeperLog, posOverrides, divergences,
      manualTeam, advice })) store.save(k, v);
    store.save('manualPicked', [...manualPicked]);
    store.save('unpicked', [...unpicked]);
    resetLogDraft();
    if (a.logDraftId) {
      logDraftId = a.logDraftId;
      store.save('logDraft', logDraftId);
      store.save('logStarted', logDraftId);
      store.save('loggedPicks', { draft: logDraftId, list: logged });
      if (logEnded) store.save('logEnded', logDraftId);
    }
    // The archive keeps its own season: a 2026 draft restored in 2027 is
    // still a 2026 draft (the which-draft prompt says so on the next load).
    draftMeta = null;
    saveDraftMeta(Object.assign({}, a.meta || {}, { season: (a.meta && a.meta.season) || a.season || SEASON, ackAt: Date.now() }));
    invalidatePicks();
    logEvent('restore', { from: key, archivedCurrentAs: saved, picks: a.picks || null });
    setStatus(`Restored the draft archived ${a.archivedAt || key}`);
    renderArchives();
    renderAll();
  }
  function renderArchives() {
    const box = $('archive-list');
    if (!box) return;
    const keys = store.load('archives', []).slice().reverse();
    box.innerHTML = keys.length ? keys.map(k => {
      const a = store.load(k.replace(/^ffda\./, ''), null) || store.load(k, null);
      const n = a ? (a.picks ?? (a.extPickedRaw || []).length) : '?';
      return `<div class="archive-row"><span>${escapeHtml(a ? (a.archivedAt || k) : k)} · ${escapeHtml(String(n))} picks` +
        `${a && a.why ? ` · ${escapeHtml(a.why)}` : ''}</span> <button type="button" data-restore="${escapeHtml(k)}">Restore</button>` +
        ` <button type="button" class="danger" data-delete-archive="${escapeHtml(k)}">Delete</button></div>`;
    }).join('') : '<p class="muted">No archived drafts in this browser.</p>';
  }
  $('archive-list').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-restore]');
    if (b) restoreArchive(b.dataset.restore.replace(/^ffda\./, ''));
    // Storage full: the banner says to remove old archives; this is how.
    const del = e.target.closest('button[data-delete-archive]');
    if (del && confirm('Delete this archived draft for good? Its draft log stays in this browser.')) {
      const k = del.dataset.deleteArchive.replace(/^ffda\./, '');
      store.remove(k);
      store.save('archives', store.load('archives', []).filter(x => x.replace(/^ffda\./, '') !== k));
      storageError = null;
      renderArchives();
      renderAlerts();
    }
  });
  // Draft state only. Prep — ratings, edited notes, imported ranks — and
  // settings belong to you, not to one draft, so they stay.
  function clearDraftState() {
    // The draft being put away must not come back from its site. One with no
    // pick yet is the draft about to start: it may.
    stopFollowing(savedPickCount() > 0 ? (source && source.id) || savedSourceId() : null);
    manualPicked = new Set();
    manualTeam = [];
    extState = {};
    extPickedRaw = [];
    unpicked = new Set();
    predicted = null;
    predictMode = false;
    advice = null;
    aiMeta = null;
    askMem.clear();
    if ($('ai-output')) $('ai-output').innerHTML = '';
    divergences = {};
    cardAt = {};
    tickerDir = null;
    sleeperLog = [];
    posOverrides = {};
    nameAliases = {};
    detached = [];
    missing = {};
    store.save('nameAliases', {});
    store.save('detached', []);
    store.save('missing', {});
    logged = [];
    logEnded = false;
    store.save('tickerDir', null);
    store.save('sleeperLog', []);
    store.save('posOverrides', {});
    lastExtDataAt = 0;
    invalidatePicks();
    store.remove('lastAdvice');
    store.remove('advice');
    store.save('divergences', {});
    store.save('predictMode', false);
    store.save('manualPicked', []);
    store.save('manualTeam', []);
    store.save('extState', {});
    store.save('extPickedRaw', []);
    store.save('unpicked', []);
  }
  $('btn-guard-continue').addEventListener('click', continueSavedDraft);
  $('btn-guard-new').addEventListener('click', startNewDraft);
  $('btn-guard-cancel').addEventListener('click', closeGuard);
  function promptNewDraft() {
    if ($('settings-dialog').open) $('settings-dialog').close();
    openGuard('manual', { reason: 'manual' });
  }
  $('btn-new-draft').addEventListener('click', promptNewDraft);
  $('btn-new-draft-board').addEventListener('click', promptNewDraft);

  function requestExtState() {
    window.postMessage({ source: 'ffda-page', type: 'request-state' }, '*');
  }
  // The bridge may inject after us; retry the handshake for a while.
  [0, 500, 1500, 3500, 8000].forEach(ms => setTimeout(() => { if (!extDetected) requestExtState(); }, ms));
  setInterval(() => { if (!extDetected) requestExtState(); }, 30000);

  /* ---------- LLM ---------- */
  async function localClaudeStatus() {
    if (!['localhost', '127.0.0.1'].includes(location.hostname)) {
      throw new Error('Claude Code needs the local dashboard. Run python3 webapp/local_server.py and open http://localhost:8765.');
    }
    let info;
    try {
      const response = await fetch('/api/claude/status', { signal: AbortSignal.timeout(12000) });
      if (!response.ok) throw new Error('Server not ready');
      info = await response.json();
    } catch (e) {
      throw new Error('Start the Claude bridge with python3 webapp/local_server.py, then open http://localhost:8765. A plain file or static server cannot launch Claude Code.');
    }
    if (info.service !== 'ffda-claude') throw new Error('This server does not provide Claude Code. Run python3 webapp/local_server.py.');
    return info;
  }

  async function detectLocalClaude() {
    if (!['localhost', '127.0.0.1'].includes(location.hostname)) return;
    try {
      const info = await localClaudeStatus();
      if (info.model) claudeModel = info.model;
      logSaveEnabled = Boolean(info.draftLogSave);
      $('btn-save-log').hidden = !logSaveEnabled;
      $('claude-status').textContent = info.ready
        ? `${claudeModel} is ready through your Claude Code login. Uses your Claude plan limits.`
        : info.error;
      if (settings.useClaudeCode == null && !settings.apiKey && !settings.useOllama) {
        settings.useClaudeCode = true;
        store.save('settings', settings);
      }
      if (settings.useClaudeCode) {
        $('ai-status').textContent = info.ready ? `${claudeModel} ready` : 'Claude Code needs login';
      }
    } catch (e) { $('claude-status').textContent = e.message; }
  }
  // The model the local bridge pins (local_server.py CLAUDE_MODEL); the
  // status call reports it, and every answer says which model really ran.
  let claudeModel = 'claude-sonnet-5-5';
  // Run after the synchronous UI initialization has completed.
  setTimeout(detectLocalClaude, 0);

  function llmConfigured() {
    if (settings.useClaudeCode) return true;
    return settings.useOllama
      ? Boolean(settings.ollamaEndpoint && settings.ollamaModel)
      : Boolean(settings.apiKey);
  }

  async function streamClaudeCode(messages, onChunk, onModel) {
    const info = await localClaudeStatus();
    if (!info.ready) throw new Error(info.error);
    if (info.model) claudeModel = info.model;
    const response = await fetch('/api/claude/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-FFDA-Token': info.token },
      body: JSON.stringify({ messages }),
      signal: AbortSignal.timeout(165000),
    });
    if (!response.ok) {
      const problem = await response.json().catch(() => ({}));
      throw new Error(problem.error || `Claude bridge HTTP ${response.status}`);
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) throw new Error('Claude connection ended before the answer completed. Try again.');
        buffer += decoder.decode(value, { stream: true });
        let newline;
        while ((newline = buffer.indexOf('\n')) >= 0) {
          const line = buffer.slice(0, newline).trim();
          buffer = buffer.slice(newline + 1);
          if (!line) continue;
          const event = JSON.parse(line);
          if (event.error) throw new Error(event.error);
          if (event.model) { $('ai-status').textContent = `Asking ${event.model}…`; if (onModel) onModel(event.model); }
          if (event.text) onChunk(event.text);
          if (event.done) return;
        }
      }
    } finally { await reader.cancel().catch(() => {}); }
  }

  // Tries the configured model, then the fallback chain — and reports which
  // model answered through onModel, so a fallback is never silent.
  async function streamOpenAI(messages, onChunk, onModel) {
    const models = [];
    if (settings.model.trim()) models.push(settings.model.trim());
    for (const m of OPENAI_FALLBACK_MODELS) if (!models.includes(m)) models.push(m);

    let lastErr = null;
    let gotResponse = false;
    for (const model of models) {
      try {
        const resp = await fetch('https://api.openai.com/v1/chat/completions', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer ' + settings.apiKey,
          },
          body: JSON.stringify({ model, messages, stream: true }),
        });
        gotResponse = true;
        if (!resp.ok) {
          const text = await resp.text().catch(() => '');
          lastErr = new Error(`${model}: HTTP ${resp.status} ${text.slice(0, 300)}`);
          continue;
        }
        if (onModel) onModel(model);
        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let buf = '';
        while (true) {
          const { done, value } = await reader.read();
          if (done) return;
          buf += decoder.decode(value, { stream: true });
          let nl;
          while ((nl = buf.indexOf('\n')) >= 0) {
            const line = buf.slice(0, nl).trim();
            buf = buf.slice(nl + 1);
            if (!line.startsWith('data:')) continue;
            const payload = line.slice(5).trim();
            if (payload === '[DONE]') return;
            try {
              const delta = JSON.parse(payload).choices?.[0]?.delta?.content;
              if (delta) onChunk(delta);
            } catch (e) { /* partial line; ignore */ }
          }
        }
      } catch (e) {
        lastErr = e;
      }
    }
    // An invalid API key is rejected at OpenAI's edge with a response that
    // carries no CORS headers, so the browser surfaces it as a generic
    // "Failed to fetch" rather than a 401. Never reaching *any* response while
    // a key is set almost always means the key is wrong.
    if (!gotResponse && settings.apiKey) {
      throw new Error(
        'Could not reach the OpenAI API. This is usually a bad API key — an ' +
        'invalid key fails as a network error in the browser, not a 401. ' +
        'Check the key in Settings (⚙). Original error: ' +
        String(lastErr && lastErr.message || lastErr));
    }
    throw lastErr || new Error('all models failed');
  }

  async function streamOllama(messages, onChunk) {
    const endpoint = settings.ollamaEndpoint.replace(/\/+$/, '');
    const resp = await fetch(endpoint + '/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      // Fixed sampling: the same prompt should not wander between presses.
      body: JSON.stringify({ model: settings.ollamaModel, messages, stream: true, options: { temperature: 0, seed: 1 } }),
    });
    if (!resp.ok) throw new Error(`Ollama HTTP ${resp.status}: ${await resp.text().catch(() => '')}`);
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buf = '';
    while (true) {
      const { done, value } = await reader.read();
      if (done) return;
      buf += decoder.decode(value, { stream: true });
      let nl;
      while ((nl = buf.indexOf('\n')) >= 0) {
        const line = buf.slice(0, nl).trim();
        buf = buf.slice(nl + 1);
        if (!line) continue;
        try {
          const j = JSON.parse(line);
          if (j.message && j.message.content) onChunk(j.message.content);
          if (j.done) return;
        } catch (e) { /* ignore partial */ }
      }
    }
  }

  /* Ask AI reads the list on screen; it never builds its own. The prompt is
     the list, the position table, the briefs, your roster and your notes
     (buildCardPrompt), and the model gives a stable or upside read on those
     players only. The answer is cached by every byte of the prompt
     (askCacheKey): a second press on the same draft state returns the same
     text at once, labelled cached; Regenerate asks again. */
  let aiMeta = null;   // the answer on screen: {pick, made, model, used, cached, names, takenBefore, offCard}
  const askMem = new Map();
  function requestedModel() {
    if (settings.useClaudeCode) return claudeModel;
    if (settings.useOllama) return `ollama:${settings.ollamaModel}`;
    return (settings.model || '').trim() || OPENAI_FALLBACK_MODELS[0];
  }
  function rosterLine() {
    const groups = groupByPosition(teamPlayers());
    return groups.length ? groups.map(g => `${normPos(g.pos)}: ` + g.players.map(p => p.name).join(', ')).join('; ') : 'empty';
  }
  function showAnswer(meta) {
    aiMeta = meta;
    $('ai-output').innerHTML = '<div class="ai-stamp" id="ai-stamp"></div><div class="ai-answer md-body" id="ai-answer"></div>';
    renderAiStamp();
  }
  // The stamp under which an answer stays honest as the draft moves on:
  // the pick it answered, the model that actually ran, how many picks have
  // gone since, with the card players taken since struck through.
  function renderAiStamp() {
    const stamp = $('ai-stamp');
    if (!aiMeta || !stamp) return;
    const picked = pickedSet();
    const since = pickNumber() - aiMeta.made;
    const gone = aiMeta.names.filter(n => picked.has(n) && !aiMeta.takenBefore.includes(n));
    const model = aiMeta.used && aiMeta.used !== aiMeta.model
      ? `${aiMeta.used} (fallback — asked for ${aiMeta.model})` : (aiMeta.used || aiMeta.model);
    const built = aiMeta.builtAt ? new Date(aiMeta.builtAt).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) : null;
    stamp.innerHTML = `<span>Pick ${aiMeta.pick} · ${escapeHtml(model)}` +
      (aiMeta.cached ? ` · <b>cached</b> — built at pick ${aiMeta.pick}${built ? ` (${escapeHtml(built)})` : ''} from this exact prompt: ` +
        'the same players, roster, notes and previous ranking' : '') + '</span>' +
      (since > 0 ? ` <span class="ai-since">${since} pick${since === 1 ? '' : 's'} since${gone.length
        ? ': ' + gone.map(n => `<s>${escapeHtml(n)}</s>`).join(', ') : ''}</span>` : '') +
      (aiMeta.offCard.length ? ` <span class="ai-off">names players not on the list: ${escapeHtml(aiMeta.offCard.join(', '))}</span>` : '') +
      ' <button type="button" id="btn-ai-regen" title="Ask the model again for this same draft state (a new, logged answer)">Regenerate</button>';
    let html = renderMarkdown(aiMeta.answer);
    for (const n of gone) html = html.split(escapeHtml(n)).join(`<s>${escapeHtml(n)}</s>`);
    if ($('ai-answer').innerHTML !== html) $('ai-answer').innerHTML = html;
    $('btn-ai-regen').onclick = () => askLLM({ regenerate: true });
  }

  async function askLLM(opts = {}) {
    activateTab('ai'); // the answer (or the how-to-configure card) lands here
    if (!llmConfigured()) {
      $('ai-output').innerHTML = renderMarkdown(
        '## LLM not configured\n\n' +
        'Open Settings (⚙) and either:\n\n' +
        '- paste an **OpenAI API key**, or\n' +
        '- enable **Claude Code** on the local dashboard, or\n' +
        '- enable **Ollama** with a local model.\n\n' +
        'The list of players works without any of them.');
      return;
    }
    if (querying) return;
    const card = currentCard();
    if (!card || card.problem) {
      $('ai-output').innerHTML = renderMarkdown('## Nothing to ask about yet\n\n' +
        (card && card.problem === 'done' ? 'Your last pick has been made.' : 'Set your draft slot in Settings → Draft first.'));
      return;
    }
    const model = requestedModel();
    const hash = cardHash(card);
    // The prompt is built first: the cache key is every byte that goes to
    // the model (card, roster, notes and edits, briefs, previous ranking,
    // your own text), the model and this draft's id.
    const notes = {};
    for (const r of card.menu) {
      const p = playerByName(r.name);
      if (!p) continue;
      notes[r.name] = trimNote(noteFor(p));
    }
    const previous = advicePrevious(advice, hash);
    const roster = rosterLine();
    const prompt = buildCardPrompt(card, { season: SEASON, custom: settings.userPrompt, previous, notes, roster, briefs: briefs(), briefsAsof: DATA.briefs && DATA.briefs.asof });
    const draftId = logId();
    const key = askCacheKey({ system: settings.systemPrompt, prompt, model, draft: draftId });
    const promptHash = sha256Hex(prompt);
    const takenNow = card.menu.filter(r => r.taken).map(r => r.name);
    if (!opts.regenerate) {
      const hit = askMem.get(key) || await logBackend.askGet(key).catch(() => null);
      if (hit && hit.draft === draftId && hit.promptHash === promptHash) {
        askMem.set(key, hit);
        showAnswer({ pick: hit.pick, made: hit.made, model: hit.model, used: hit.used, cached: true, builtAt: hit.at || null,
          cardHash: hit.cardHash, names: hit.names, takenBefore: hit.takenBefore || [], offCard: hit.offCard || [], answer: hit.answer });
        $('ai-status').textContent = 'Cached answer';
        logEvent('ask_ai', { pick: card.pick, cardHash: hash, key, promptHash, model, used: hit.used, cached: true });
        setStatus(`Same prompt as the answer built at pick ${hit.pick} — the cached answer (Regenerate asks again)`);
        return;
      }
    }
    if (Date.now() - lastQueryAt < 5000) {
      setStatus('Wait 5 seconds between queries');
      return;
    }
    querying = true;
    lastQueryAt = Date.now();
    $('btn-ask').disabled = true;
    $('ai-status').textContent = `Asking ${model}…`;
    $('ai-output').innerHTML = '';
    // Screen readers wait for the whole answer instead of reading each chunk.
    $('ai-output').setAttribute('aria-busy', 'true');

    let renderFrame = null;
    try {
      const messages = [
        { role: 'system', content: settings.systemPrompt },
        { role: 'user', content: prompt },
      ];
      let answer = '';
      let used = null;
      let renderQueued = false;
      const onChunk = (chunk) => {
        answer += chunk;
        if (!renderQueued) {
          renderQueued = true;
          renderFrame = requestAnimationFrame(() => {
            renderFrame = null;
            renderQueued = false;
            const out = $('ai-output');
            out.innerHTML = renderMarkdown(answer);
            out.scrollTop = out.scrollHeight;
          });
        }
      };
      const onModel = (m) => { used = m; };
      if (settings.useClaudeCode) await streamClaudeCode(messages, onChunk, onModel);
      else if (settings.useOllama) { used = model; await streamOllama(messages, onChunk); }
      else await streamOpenAI(messages, onChunk, onModel);
      if (renderFrame !== null) { cancelAnimationFrame(renderFrame); renderFrame = null; }

      const names = card.menu.map(r => r.name);
      const rec = { key, draft: draftId, pick: card.pick, made: card.made, cardHash: hash, model: settings.useClaudeCode ? claudeModel : model,
        used: used || null, names, takenBefore: takenNow, offCard: namesOffCard(answer, card, allPlayers(), prompt), answer,
        promptHash, roster, at: Date.now() };
      // A New draft while this was streaming: the answer belongs to the old draft.
      if (logId() !== draftId) throw new Error('A new draft started while the model was answering; ask again.');
      askMem.set(key, rec);
      logBackend.askPut(rec).catch(() => {});
      advice = adviceAfter(advice, hash, card.pick, parseRanking(answer));
      store.save('advice', advice);
      showAnswer(Object.assign({ cached: false }, rec));
      logEvent('ask_ai', { pick: card.pick, cardHash: hash, key, promptHash: rec.promptHash, model: rec.model,
        used: rec.used, cached: false, regenerate: Boolean(opts.regenerate), previousPick: previous ? previous.pick : null,
        offCard: rec.offCard, answer });
      $('ai-status').textContent = `Answered by ${rec.used || rec.model}`;
      setStatus('AI answer complete');
    } catch (e) {
      $('ai-output').innerHTML = renderMarkdown('## Error\n\n' + String(e && e.message || e));
      $('ai-status').textContent = 'Error';
    } finally {
      // A queued partial answer must never overwrite a stream error.
      if (renderFrame !== null) cancelAnimationFrame(renderFrame);
      $('ai-output').setAttribute('aria-busy', 'false');
      querying = false;
      $('btn-ask').disabled = false;
    }
  }

  /* ---------- file import / export ---------- */
  function download(filename, text, mime) {
    const url = URL.createObjectURL(new Blob([text], { type: mime }));
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  function importRankingsFile(file) {
    file.text().then((text) => {
      const entries = parseRankingsText(text);
      if (!entries.length) { alert('No player rows found in that file.'); return; }
      const players = allPlayers();
      const overrides = {};
      const unmatched = [];
      for (const e of entries) {
        const match = fuzzyMatchPlayer(e.name, players);
        if (match) overrides[cleanName(match)] = e.rank;
        else unmatched.push(e.name);
      }
      if (!Object.keys(overrides).length) {
        alert('None of those names matched players on the board — nothing was imported.');
        return;
      }
      const fmt = settings.scoringFormat;
      rankOverrides[fmt] = overrides;
      invalidatePicks();
      savePrep('rankOverrides', rankOverrides);
      renderAll();
      setStatus(`Imported ${Object.keys(overrides).length} custom ranks for the ${fmt} board`);
      if (unmatched.length) {
        alert(`Applied ${Object.keys(overrides).length} ranks to the ${fmt} board.\n\n` +
          `${unmatched.length} name(s) didn't match anyone on the board and were skipped:\n- ` +
          unmatched.join('\n- '));
      }
    });
  }

  function importBackupFile(file) {
    file.text().then((text) => {
      let b;
      try { b = JSON.parse(text); } catch (e) { alert('Not a valid backup file (bad JSON).'); return; }
      if (!validDraftBackup(b)) { alert('Not a valid draft-prep backup file. Your current data has not been changed.'); return; }
      if (!confirm('Replace your prep (markers, picks, team, rank overrides, note edits, prompts) ' +
        "with this file's data? Your API key is kept as-is. The current draft and prep are archived first.")) return;
      archiveWhy = 'before an import';
      const archivedAs = archiveDraft();
      archiveWhy = null;
      if (archivedAs === null) { alert('Could not archive the current data first (storage full?) — nothing imported.'); return; }
      stopFollowing(savedPickCount() > 0 ? (source && source.id) || savedSourceId() : null);
      settings = Object.assign({}, DEFAULT_SETTINGS, b.settings || {}, { apiKey: settings.apiKey });
      ruleOverrides = b.ruleOverrides || {};
      nameAliases = b.nameAliases || {};
      detached = b.detached || [];
      store.save('ruleOverrides', ruleOverrides);
      store.save('nameAliases', nameAliases);
      store.save('detached', detached);
      engineMemo = { key: null, engine: null };
      manualPicked = new Set(b.manualPicked || []);
      manualTeam = Array.isArray(b.manualTeam) ? b.manualTeam : [];
      toDraft = b.toDraft || {};
      unpicked = new Set(b.unpicked || []);
      rankOverrides = b.rankOverrides || {};
      noteOverrides = b.noteOverrides || {};
      // Old backups contain only manual state. Clear the destination's cached
      // draft in that case instead of mixing two unrelated drafts together.
      extState = b.extState || {};
      extPickedRaw = b.extPickedRaw || [];
      sleeperLog = b.sleeperLog || [];
      tickerDir = b.tickerDir || null;
      posOverrides = b.posOverrides || {};
      store.save('sleeperLog', sleeperLog);
      store.save('tickerDir', tickerDir);
      store.save('posOverrides', posOverrides);
      predicted = null;
      predictMode = false;
      store.save('settings', settings);
      store.save('manualPicked', [...manualPicked]);
      store.save('manualTeam', manualTeam);
      store.save('toDraft', toDraft);
      store.save('unpicked', [...unpicked]);
      store.save('rankOverrides', rankOverrides);
      store.save('noteOverrides', noteOverrides);
      store.save('extState', extState);
      store.save('extPickedRaw', extPickedRaw);
      store.save('predictMode', false);
      mirrorPrep();
      // You chose this file just now: it is the draft in hand, stamped today.
      invalidatePicks();
      draftMeta = null;
      // The backup keeps its own season and dates: a 2026 backup imported in
      // 2027 is a 2026 draft, and the which-draft prompt says so.
      const bSeason = (b.meta && b.meta.season) || b.season || Number(String(b.exportedAt || '').slice(0, 4)) || null;
      saveDraftMeta(Object.assign({}, b.meta || {}, { season: bSeason, importedAt: Date.now() }));
      logEvent('import', { archivedAs, season: bSeason });
      notePicksChanged();
      $('settings-dialog').close();
      renderAll();
      setStatus('Prep imported from backup');
    });
  }

  function exportBackup() {
    const backup = {
      app: 'ff-draft-tool',
      version: 1,
      exportedAt: new Date().toISOString(),
      settings: Object.assign({}, settings, { apiKey: '' }), // never export the secret
      manualPicked: [...manualPicked],
      manualTeam,
      toDraft,
      unpicked: [...unpicked],
      rankOverrides,
      noteOverrides,
      extState,
      extPickedRaw,
      sleeperLog,
      tickerDir,
      posOverrides,
      ruleOverrides,
      nameAliases,
      detached,
      meta: draftMeta,
      season: (draftMeta && draftMeta.season) || SEASON,
    };
    download('draft-prep-backup.json', JSON.stringify(backup, null, 2), 'application/json');
    setStatus('Prep exported (API key not included)');
  }

  /* ---------- settings dialog ---------- */
  let settingsTab = 'ai';
  function applySettingsTab() {
    document.querySelectorAll('#settings-tabs .stab').forEach(b =>
      b.classList.toggle('active', b.dataset.stab === settingsTab));
    document.querySelectorAll('#settings-form fieldset').forEach(fs =>
      fs.hidden = settingsTab !== 'all' && fs.dataset.stab !== settingsTab);
  }
  document.querySelectorAll('#settings-tabs .stab').forEach(b =>
    b.addEventListener('click', () => { settingsTab = b.dataset.stab; applySettingsTab(); }));

  // Save is greyed out until a field actually differs from what's stored —
  // compared against a snapshot taken when the dialog opens, so changing a
  // value and changing it back re-disables it.
  function settingsFormValues() {
    return JSON.stringify({
      apiKey: $('set-apikey').value,
      model: $('set-model').value,
      useOllama: $('set-use-ollama').checked,
      useClaudeCode: $('set-use-claude').checked,
      ollamaEndpoint: $('set-ollama-endpoint').value,
      ollamaModel: $('set-ollama-model').value,
      systemPrompt: $('set-system-prompt').value,
      userPrompt: $('set-user-prompt').value,
      manualMode: $('set-manual-mode').checked,
      rankSource: $('set-rank-source').value,
      numTeams: $('set-teams').value,
      numRounds: $('set-rounds').value,
      draftSlot: $('set-slot').value,
      scoringFormat: $('set-scoring').value,
    });
  }
  // Slot options follow the league size picked in the same form.
  function fillSlotOptions(teams, current) {
    const sel = $('set-slot');
    sel.innerHTML = '';
    sel.add(new Option('auto — from my first pick', '0'));
    for (let i = 1; i <= teams; i++) sel.add(new Option(String(i), String(i)));
    sel.value = String(current >= 1 && current <= teams ? current : 0);
  }
  $('set-teams').addEventListener('change', () => {
    fillSlotOptions(parseInt($('set-teams').value, 10) || 12, parseInt($('set-slot').value, 10) || 0);
  });
  let settingsSnapshot = '';
  function updateSaveEnabled() {
    const dirty = settingsFormValues() !== settingsSnapshot;
    const btn = $('btn-save-settings');
    btn.disabled = !dirty;
    btn.title = dirty ? 'Save your changes' : 'Nothing changed yet';
  }
  $('settings-form').addEventListener('input', updateSaveEnabled);
  $('settings-form').addEventListener('change', updateSaveEnabled);

  function openSettings(tab) {
    if (typeof tab === 'string') settingsTab = tab;
    renderArchives();
    renderGatePanels();
    const teamsSel = $('set-teams');
    if (!teamsSel.options.length) {
      for (const n of [8, 10, 12, 14, 16]) teamsSel.add(new Option(`${n} teams`, String(n)));
    }
    teamsSel.value = String(settings.numTeams);
    $('set-rounds').value = settings.numRounds;
    fillSlotOptions(settings.numTeams, settings.draftSlot);
    $('set-scoring').value = settings.scoringFormat;
    for (const opt of $('set-scoring').options) {
      opt.disabled = !DATA.formats[opt.value];
      opt.textContent = opt.textContent.replace(/ \(no data\)$/, '') + (DATA.formats[opt.value] ? '' : ' (no data)');
    }
    $('set-apikey').value = settings.apiKey;
    $('set-model').value = settings.model;
    $('set-use-ollama').checked = settings.useOllama;
    $('set-use-claude').checked = Boolean(settings.useClaudeCode);
    $('set-ollama-endpoint').value = settings.ollamaEndpoint;
    $('set-ollama-model').value = settings.ollamaModel;
    $('set-system-prompt').value = settings.systemPrompt;
    $('set-user-prompt').value = settings.userPrompt;
    $('set-manual-mode').checked = settings.manualMode;
    $('set-rank-source').value = settings.rankSource;
    applySettingsTab();
    settingsSnapshot = settingsFormValues();
    updateSaveEnabled();
    $('settings-dialog').showModal();
  }

  function saveSettings() {
    settings.apiKey = $('set-apikey').value.trim();
    settings.model = $('set-model').value.trim();
    settings.useOllama = $('set-use-ollama').checked;
    settings.useClaudeCode = $('set-use-claude').checked;
    settings.ollamaEndpoint = $('set-ollama-endpoint').value.trim() || DEFAULT_SETTINGS.ollamaEndpoint;
    settings.ollamaModel = $('set-ollama-model').value.trim();
    settings.systemPrompt = $('set-system-prompt').value;
    settings.userPrompt = $('set-user-prompt').value;
    settings.manualMode = $('set-manual-mode').checked;
    settings.rankSource = $('set-rank-source').value;
    const teams = parseInt($('set-teams').value, 10);
    if ([8, 10, 12, 14, 16].includes(teams)) settings.numTeams = teams;
    const rounds = parseInt($('set-rounds').value, 10);
    if (rounds >= 8 && rounds <= 30) settings.numRounds = rounds;
    const slot = parseInt($('set-slot').value, 10) || 0;
    settings.draftSlot = slot >= 1 && slot <= settings.numTeams ? slot : 0;
    const fmt = $('set-scoring').value;
    if (DATA.formats[fmt] && fmt !== settings.scoringFormat) {
      settings.scoringFormat = fmt;
      invalidatePicks();
    }
    store.save('settings', settings);
    if (predictMode) computePrediction();
    setStatus('Settings saved (this browser only)');
    renderAll();
  }

  function resetDraftState() {
    if (!confirm('Clear all draft state (picked players, your team, your ratings, extension data)? The draft is archived first (Settings → My data → Archived drafts).')) return;
    // Always archived first — picks or not: a reset also clears your
    // ratings, and those are worth keeping.
    archiveWhy = 'reset';
    const archivedAs = archiveDraft();
    archiveWhy = null;
    if (archivedAs === null) { setStatus('Could not archive the draft first (storage full?) — nothing cleared'); renderAll(); return; }
    if (logDraftId) logEvent('reset', { archivedAs });
    resetLogDraft();
    clearDraftState();
    toDraft = {};
    store.save('toDraft', {});
    mirrorPrep();
    draftMeta = null;
    saveDraftMeta({ season: SEASON, pickCount: 0, setupConfirmedAt: null });
    window.postMessage({ source: 'ffda-page', type: 'clear-state' }, '*');
    setStatus('Draft state cleared');
    renderAll();
  }

  /* ---------- guided tour ---------- */
  const TOUR_STEPS = [
    { target: '#player-table', title: 'The board',
      text: 'Every draftable player in board order. Drafted players drop off. A pink line shows where your next pick lands. Click a player, or press / and type a few letters, to see his facts and note.' },
    { target: '#player-tbody tr .row-actions', title: 'Rate the players',
      text: 'Click the Rating button and pick what you think of him — ✅ really good, ✔ good, ○ no opinion, ✘ bad, ❌ really bad. The picker shows the number key for each one, so once you know them you can just press 1 to 5 on the selected row and fly down the list. Your rating shows next to the player\'s name, so on draft day you can scan the board instead of reading it. It is a note to yourself, nothing more. Manual Picked/+Team buttons are hidden by default — the extension tracks the draft for you. Turn on Manual mode in Settings to run a draft by hand.' },
    { target: '#decision-card', title: 'Your options',
      text: 'The same view on the clock and between turns. The small table shows, for each position, how many you have, who is next on your board, the chance he is gone by your later pick, and how many of the top group are left now and then. A darker cell means a larger share is expected to go. Below it is a fixed list: 3 RB, 3 WR, 2 QB and 2 TE in board order, with no first choice. When you have two picks close together the list stays put for both and drafted players are crossed out. Press C to move into it with the arrow keys.' },
    { target: '#tab-bar', title: 'Tabs',
      text: 'The AI answer and the draft board are always here; players open as tabs next to them, with their facts at this pick, what is known about them and their note. A click replaces the current player tab, Ctrl+click adds another, × (or the X key) closes one. Press E to edit a note.' },
    { target: '#tab-strip .tab-wrap:nth-child(2)', title: 'The draft board',
      text: 'A snake-draft grid: every pick colored by position, your next pick pink. Team headers count what each team has drafted by position — read across a row to spot a run forming; a red 0 means they are badly short there. Hover a header for what they still need. "Simulate to my pick" fills in the picks the room is expected to make before your turn (no AI) and keeps re-simulating as real picks land; "Return to live" clears it.' },
    { target: '#btn-ask', title: 'Ask AI',
      text: 'Sends the listed players, their facts and the position table to the AI for a stable or upside read on each. It may only name players on the list. Asking again with nothing changed returns the same answer at once; Regenerate asks again. Press Q anytime.' },
    { target: '#team-panel', title: 'Your team',
      text: 'Your lineup by starting slot with byes, and for each of your running backs the next back on his team and whether he is still there.' },
    { target: '#ext-status', title: 'Live draft sync',
      text: 'With the Chrome extension installed, picks flow in automatically from the ESPN or Sleeper draft room — this badge turns green when connected. The board even shows the rank column for whichever site you\'re drafting on.' },
    { target: '#btn-help', title: 'Help',
      text: 'Press ? anytime for the keyboard shortcuts, what every column means, and this tour again.' },
    { target: '#btn-settings', title: 'Settings',
      text: 'League size, slot and scoring, the AI, the rules and their evidence, your own rankings as a spreadsheet, the draft log and backups.' },
  ];

  function tourActive() { return tourIndex >= 0; }

  function startTour() {
    tourIndex = 0;
    $('tour-overlay').hidden = false;
    showTourStep();
  }

  function endTour() {
    tourIndex = -1;
    $('tour-overlay').hidden = true;
  }

  function showTourStep() {
    // Skip steps whose target isn't on the page right now.
    while (tourIndex < TOUR_STEPS.length && !document.querySelector(TOUR_STEPS[tourIndex].target)) {
      tourIndex++;
    }
    if (tourIndex >= TOUR_STEPS.length) { endTour(); return; }
    const step = TOUR_STEPS[tourIndex];
    const el = document.querySelector(step.target);
    el.scrollIntoView({ block: 'nearest' });

    const r = el.getBoundingClientRect();
    const pad = 5;
    const hl = $('tour-highlight');
    hl.style.top = (r.top - pad) + 'px';
    hl.style.left = (r.left - pad) + 'px';
    hl.style.width = (r.width + pad * 2) + 'px';
    hl.style.height = (r.height + pad * 2) + 'px';

    $('tour-title').textContent = step.title;
    $('tour-text').textContent = step.text;
    $('tour-step-count').textContent = `${tourIndex + 1} / ${TOUR_STEPS.length}`;
    $('tour-next').textContent = tourIndex === TOUR_STEPS.length - 1 ? 'Done' : 'Next';

    // Position the tip after its content has resized it: below the target if
    // there's room, above otherwise, clamped to the viewport.
    const tip = $('tour-tip');
    tip.style.visibility = 'hidden';
    requestAnimationFrame(() => {
      const th = tip.offsetHeight;
      const tw = tip.offsetWidth;
      let top = r.bottom + pad + 8;
      if (top + th > window.innerHeight - 8) top = r.top - th - pad - 8;
      if (top < 8) top = 8;
      const left = Math.min(Math.max(r.left, 8), Math.max(window.innerWidth - tw - 8, 8));
      tip.style.top = top + 'px';
      tip.style.left = left + 'px';
      tip.style.visibility = 'visible';
    });
  }

  $('tour-next').addEventListener('click', () => { tourIndex++; showTourStep(); });
  $('tour-skip').addEventListener('click', endTour);
  $('tour-close').addEventListener('click', endTour);
  window.addEventListener('resize', () => { if (tourActive()) showTourStep(); });

  // Board text tracks the panel width — window resize and divider drags both
  // land here, so no re-render is needed to keep the cells legible.
  if (window.ResizeObserver) new ResizeObserver(sizeBoardFont).observe($('board-grid-wrap'));

  /* ---------- help dialog (? opens it; the tour starts from inside) ---------- */
  function openHelp() { $('help-dialog').showModal(); }
  $('btn-help').addEventListener('click', openHelp);
  $('btn-start-tour').addEventListener('click', () => {
    $('help-dialog').close();
    startTour();
  });

  /* ---------- wire up ---------- */
  // Debounced: a full board rebuild per keystroke made typing lag mid-draft.
  let searchTimer = null;
  $('search-box').addEventListener('input', (e) => {
    searchText = e.target.value;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => { renderTable(); autoCheckFromSearch(); }, 120);
  });
  /* The tool cannot see who you have open in the draft room. On the clock,
     "/" and a few letters show the first available match at once, no click. */
  function autoCheckFromSearch() {
    if (!searchText.trim()) return;
    const card = currentCard();
    if (!card || card.problem || !card.onClock) return;
    const picked = pickedSet();
    const first = visibleNames.find(n => !picked.has(n));
    if (first && first !== activeTab) { selectedName = first; updateSelection(); showSelected(); }
  }
  $('show-picked').addEventListener('change', (e) => { showPicked = e.target.checked; renderTable(); });
  const setSort = (s) => { sortBy = s; renderTable(); };
  // Sort headers are keyboard controls too: focusable, Enter/Space sorts,
  // and aria-sort says which one is active.
  for (const [id, s] of [['th-rank', 'board'], ['th-espn', 'espn'], ['th-sleeper', 'sleeper']]) {
    const th = $(id);
    th.tabIndex = 0;
    th.addEventListener('click', () => setSort(s));
    th.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); setSort(s); }
    });
  }
  // Arrow keys move between tabs, as in any tablist.
  $('tab-strip').addEventListener('keydown', (e) => {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    const tabs = [...$('tab-strip').querySelectorAll('.tab')];
    const i = tabs.indexOf(document.activeElement);
    if (i < 0) return;
    e.preventDefault();
    e.stopPropagation();
    const next = tabs[(i + (e.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length];
    next.click();
    const cur = $('tab-strip').querySelector('.tab.active');
    if (cur) cur.focus();
  });
  $('btn-ask').addEventListener('click', askLLM);
  $('btn-settings').addEventListener('click', openSettings);
  $('settings-form').addEventListener('submit', saveSettings);
  $('btn-reset-prompts').addEventListener('click', () => {
    $('set-system-prompt').value = DEFAULT_SETTINGS.systemPrompt;
    $('set-user-prompt').value = DEFAULT_SETTINGS.userPrompt;
    updateSaveEnabled(); // programmatic .value changes fire no input event
  });
  $('btn-reset-draft').addEventListener('click', resetDraftState);
  $('btn-reset-top').addEventListener('click', resetDraftState);
  document.querySelectorAll('.dialog-close').forEach(btn => {
    btn.addEventListener('click', () => $(btn.dataset.close).close());
  });

  /* ---------- note editing ---------- */
  function startNoteEdit() {
    // Editing a different note than the one mid-edit? Settle that draft first.
    if (noteEditingName && noteEditingName !== activeTab && !confirmDiscardEdit(noteEditingName)) return;
    const p = playerByName(activeTab);
    if (!p) return;
    noteEditingName = p.name;
    $('note-textarea').value = noteFor(p);
    renderNotePane();
    $('note-textarea').focus();
  }
  $('btn-edit-note').addEventListener('click', startNoteEdit);
  function cancelNoteEdit() {
    // Asks before discarding a changed draft; no-op prompt when unchanged.
    if (!confirmDiscardEdit(noteEditingName)) return;
    renderNotePane();
  }
  $('btn-cancel-note').addEventListener('click', cancelNoteEdit);
  $('btn-save-note').addEventListener('click', () => {
    const p = playerByName(noteEditingName);
    if (!p) return;
    const key = cleanName(p.name);
    const text = $('note-textarea').value;
    // Saving the bundled text unchanged just clears the override.
    if (text === bundledNoteFor(p)) delete noteOverrides[key];
    else noteOverrides[key] = text;
    savePrep('noteOverrides', noteOverrides);
    noteEditingName = null;
    renderAll();
    setStatus(`Note for ${p.name} saved (this browser only)`);
  });
  $('btn-revert-note').addEventListener('click', () => {
    const p = playerByName(activeTab);
    if (!p) return;
    if (!confirm(`Discard your edits to ${p.name}'s note and restore the bundled one?`)) return;
    delete noteOverrides[cleanName(p.name)];
    savePrep('noteOverrides', noteOverrides);
    noteEditingName = null;
    renderAll();
  });

  /* ---------- resizable panel split ---------- */
  let leftPct = store.load('leftPct', null); // null = default flex ratio

  function applySplit() {
    $('left-panel').style.flex = leftPct === null ? '' : `0 0 ${leftPct}%`;
  }
  $('panel-divider').addEventListener('mousedown', (e) => {
    e.preventDefault();
    document.body.classList.add('dragging');
    const main = document.querySelector('main');
    const onMove = (ev) => {
      const r = main.getBoundingClientRect();
      leftPct = Math.min(80, Math.max(25, ((ev.clientX - r.left) / r.width) * 100));
      applySplit();
    };
    const onUp = () => {
      document.body.classList.remove('dragging');
      document.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseup', onUp);
      store.save('leftPct', leftPct);
    };
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup', onUp);
  });
  $('panel-divider').addEventListener('dblclick', () => {
    leftPct = null;
    store.remove('leftPct');
    applySplit();
  });

  /* ---------- narrow windows: one pane at a time ---------- */
  // Two panes do not fit a phone, or a window that shares a laptop screen
  // with the draft room. Below the breakpoint the panes become five views
  // and the bar at the bottom switches between them. The breakpoint must
  // match the one in style.css: the CSS hides the panes, this picks which.
  const onePaneQuery = window.matchMedia('(max-width: 860px)');
  function onePane() { return onePaneQuery.matches; }

  // Purely presentational: the CSS keys off the body attribute. It never
  // calls activateTab, so activateTab can call it without looping.
  function showMobileView(v) {
    document.body.dataset.mview = v;
    for (const b of document.querySelectorAll('#mobile-nav button')) {
      b.classList.toggle('active', b.dataset.mview === v);
    }
    // The board sizes its text off a width it can only measure once its pane
    // is actually on screen, so re-measure after the layout settles.
    if (v === 'board') requestAnimationFrame(sizeBoardFont);
  }

  for (const btn of document.querySelectorAll('#mobile-nav button')) {
    btn.addEventListener('click', () => {
      const v = btn.dataset.mview;
      // Board and Note are the same pane showing different tabs, so those two
      // go through activateTab (which calls showMobileView back).
      if (v === 'board' && activeTab !== 'board') activateTab('board');
      else if (v === 'note' && activeTab === 'board') activateTab(lastNoteTab || 'ai');
      else showMobileView(v);
    });
  }
  // Your options first, once there is a slot to show them for.
  showMobileView(currentCard() && !currentCard().problem ? 'pick' : 'players');
  // A window made narrow again has to land on a view that matches its tab.
  onePaneQuery.addEventListener('change', (e) => {
    renderCard();
    if (e.matches && ['board', 'note'].includes(document.body.dataset.mview)) showMobileView(activeTab === 'board' ? 'board' : 'note');
  });

  /* ---------- draft board toolbar ---------- */
  // League-shape or slot changes redefine the simulated window — in predict
  // mode, re-simulate under the new shape instead of going stale.
  $('board-teams').addEventListener('change', (e) => {
    settings.numTeams = parseInt(e.target.value, 10) || 12;
    if (settings.draftSlot > settings.numTeams) settings.draftSlot = 0;
    store.save('settings', settings);
    renderAll();
  });
  $('board-slot').addEventListener('change', (e) => {
    settings.draftSlot = parseInt(e.target.value, 10) || 0;
    store.save('settings', settings);
    renderAll();
  });
  $('board-rounds').addEventListener('change', (e) => {
    const v = parseInt(e.target.value, 10);
    settings.numRounds = v >= 8 && v <= 30 ? v : DEFAULT_SETTINGS.numRounds;
    store.save('settings', settings);
    renderAll();
  });
  $('board-bot-ranks').addEventListener('change', (e) => {
    settings.botRanks = e.target.value;
    store.save('settings', settings);
    if (predictMode) computePrediction();
    renderBoard();
    renderTable();
  });
  $('board-bot-algo').addEventListener('change', (e) => {
    settings.botAlgo = e.target.value;
    store.save('settings', settings);
    if (predictMode) computePrediction();
    renderBoard();
    renderTable();
  });
  // Gear popover: click to open, click anywhere else (or Escape) to dismiss.
  // Kept out of the Debug tab because it explains the predictions, not the
  // internals — you reach for it the moment a prediction looks wrong.
  $('btn-bot-config').addEventListener('click', (e) => {
    e.stopPropagation();
    const box = $('bot-config');
    box.hidden = !box.hidden;
    $('btn-bot-config').setAttribute('aria-expanded', String(!box.hidden));
  });
  $('bot-config').addEventListener('click', (e) => e.stopPropagation());
  document.addEventListener('click', () => {
    if ($('bot-config') && !$('bot-config').hidden) {
      $('bot-config').hidden = true;
      $('btn-bot-config').setAttribute('aria-expanded', 'false');
    }
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && $('bot-config') && !$('bot-config').hidden) {
      $('bot-config').hidden = true;
      $('btn-bot-config').setAttribute('aria-expanded', 'false');
    }
  });
  $('btn-predict').addEventListener('click', runPrediction);
  $('btn-clear-predict').addEventListener('click', () => {
    predictMode = false;
    store.save('predictMode', false);
    predicted = null;
    setStatus('Back to live only — simulated picks removed (real picks always show as they happen)');
    renderTable();
    renderBoard();
  });

  /* ---------- rankings & data import/export ---------- */
  $('btn-import-rankings').addEventListener('click', () => $('file-rankings').click());
  $('file-rankings').addEventListener('change', (e) => {
    const f = e.target.files[0];
    e.target.value = '';
    if (f) importRankingsFile(f);
  });
  $('btn-export-rankings').addEventListener('click', () => {
    download(`rankings-${settings.scoringFormat.replace('.', '_')}.csv`,
      buildRankingsCsv(boardPlayers()), 'text/csv');
    setStatus('Rankings downloaded — reorder in a spreadsheet, then Import to apply');
  });
  $('btn-revert-rankings').addEventListener('click', () => {
    const fmt = settings.scoringFormat;
    if (!Object.keys(currentRankOverrides()).length) {
      setStatus(`No custom ranks on the ${fmt} board`);
      return;
    }
    if (!confirm(`Remove your custom ranks from the ${fmt} board and restore the bundled order?`)) return;
    delete rankOverrides[fmt];
    invalidatePicks();
    savePrep('rankOverrides', rankOverrides);
    renderAll();
    setStatus(`${fmt} board restored to bundled rankings`);
  });
  $('btn-export-backup').addEventListener('click', exportBackup);
  $('btn-import-backup').addEventListener('click', () => $('file-backup').click());
  $('file-backup').addEventListener('change', (e) => {
    const f = e.target.files[0];
    e.target.value = '';
    if (f) importBackupFile(f);
  });
  $('btn-export-notes').addEventListener('click', () => {
    const names = Object.keys(noteOverrides).sort();
    if (!names.length) { setStatus('No edited notes to download'); return; }
    const parts = names.map(n => `----- ${n}.md -----\n\n${noteOverrides[n]}\n`);
    download('edited-notes.md', parts.join('\n'), 'text/markdown');
    setStatus(`${names.length} edited note(s) downloaded`);
  });

  document.addEventListener('keydown', (e) => {
    if (tourActive()) {
      if (e.key === 'Escape') endTour();
      return;
    }
    const tag = (e.target.tagName || '').toLowerCase();
    // Esc inside the note editor cancels the edit (E started it).
    if (e.key === 'Escape' && noteEditingName && e.target.id === 'note-textarea') {
      e.preventDefault();
      cancelNoteEdit();
      return;
    }
    if (tag === 'input' || tag === 'textarea' || tag === 'select') return;
    // A just-clicked button keeps focus; Space/Enter must activate IT (the
    // browser default), not also fire a shortcut on the selected row.
    if (tag === 'button' && (e.key === ' ' || e.key === 'Enter')) return;
    if (document.querySelector('dialog[open]')) return;
    // An open rating picker owns the arrows and Esc — otherwise ↑/↓ would
    // move the board selection out from under the menu. Enter/Space fall
    // through to the focused option, and 1-5 to the switch below.
    if (ratingMenuFor && (e.key === 'Escape' || e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
      e.preventDefault();
      if (e.key === 'Escape') { closeRatingMenu(); return; }
      const opts = [...$('rating-menu').querySelectorAll('.rating-opt')];
      const i = opts.indexOf(document.activeElement);
      opts[((i < 0 ? 0 : i) + (e.key === 'ArrowDown' ? 1 : -1) + opts.length)
        % opts.length].focus();
      return;
    }
    const sel = selectedPlayer();
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
      if (sel) { e.preventDefault(); openNote(sel, true); }
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    switch (e.key) {
      case 'q': case 'Q':
        e.preventDefault(); askLLM(); break;
      case 'r': case 'R':
        e.preventDefault(); renderAll(); setStatus('Refreshed ' + new Date().toLocaleTimeString()); break;
      case 'ArrowDown':
        e.preventDefault(); moveSelection(1); break;
      case 'ArrowUp':
        e.preventDefault(); moveSelection(-1); break;
      case '1': case '2': case '3': case '4': case '5': {
        // Straight to the step you mean — the fast path once you know the
        // numbers, which is what the picker spends its right-hand column
        // teaching. Works whether or not the picker is open.
        const step = MARK_SCALE.find(s => s.key === e.key);
        const on = ratingMenuFor || (sel && sel.name);
        if (step && on) { e.preventDefault(); setMark(on, step.v); }
        break;
      }
      case 'd': case 'D': case ' ':
        // Same key as before, now opening the picker instead of nudging
        // the rating one step — the scale is too long to walk.
        if (sel) {
          e.preventDefault();
          // Selected row, found by data — player names carry apostrophes,
          // which an attribute selector would need escaping for.
          const row = document.querySelector('#player-tbody tr.selected');
          const btn = row && row.querySelector('.act-mark');
          if (ratingMenuFor === sel.name) closeRatingMenu();
          else if (btn) openRatingMenu(sel.name, btn);
        }
        break;
      case 'p': case 'P':
        if (sel) { e.preventDefault(); keepSelectionNear(() => togglePicked(sel.name)); }
        break;
      case 't': case 'T':
        if (sel) { e.preventDefault(); toggleTeam(sel.name); }
        break;
      case 'Enter':
        if (sel) { e.preventDefault(); openNote(sel, false); }
        break;
      case 'e': case 'E':
        // Open the selected player's note and jump straight into editing.
        if (sel) {
          e.preventDefault();
          openNote(sel, false);
          if (activeTab === sel.name) startNoteEdit();
        }
        break;
      case 'a': case 'A':
        e.preventDefault(); activateTab('ai'); break;
      case 'c': case 'C':
        e.preventDefault(); focusCard(); break;
      case 'b': case 'B':
        e.preventDefault(); activateTab('board'); break;
      case 'x': case 'X':
        // Same as clicking the tab's × — Esc still works too.
        if (isNoteTab(activeTab)) { e.preventDefault(); closeNote(activeTab); }
        break;
      case '/':
        e.preventDefault(); $('search-box').focus(); $('search-box').select(); break;
      case '?':
        e.preventDefault(); openHelp(); break;
      case 'Escape':
        if (isNoteTab(activeTab)) { e.preventDefault(); closeNote(activeTab); }
        break;
    }
  });

  $('help-data-stamp').textContent =
    `Bundle built ${DATA.generatedAt}. Rankings fetched ${DATA.rankSources?.fetched_at || 'at an unknown date'}. Refresh rankings with engine/update_ranks.py, then rebuild with webapp/build_data.py.`;
  /* Two tabs on one draft: each kept its own copy in memory and the last
     to save won, silently. The storage event fires only in the OTHER tabs,
     so the tab that didn't make the change learns it is now out of date. */
  const SHARED_KEYS = new Set(['extPickedRaw', 'extState', 'manualPicked', 'manualTeam', 'unpicked',
    'draftMeta', 'settings', 'toDraft', 'noteOverrides', 'rankOverrides'].map(k => 'ffda.' + k));
  // Leaving: give the draft up at once so a tab opened next can own it.
  window.addEventListener('pagehide', () => {
    const o = readOwner();
    if (!readOnly && o && o.id === TAB_ID) { try { localStorage.removeItem('ffda.tabOwner'); } catch (e) { /* ignore */ } }
  });
  setInterval(() => {
    const o = readOwner();
    if (!readOnly) {
      if (o && o.id !== TAB_ID && Date.now() - (o.at || 0) < OWNER_STALE_MS) { readOnly = true; renderAlerts(); return; }   // taken over elsewhere
      claimTab();
    }
  }, 5000);
  window.addEventListener('storage', (e) => {
    if (e.storageArea !== localStorage || (e.key !== null && !SHARED_KEYS.has(e.key))) return;
    if (readOnly) return;   // the read-only tab's banner already says the other tab owns it
    if (!otherTabChanged) {
      otherTabChanged = true;
      renderAlerts();
      setStatus('This draft changed in another tab — reload this one before acting on it');
    }
  });

  // The badge's "no data for Ns" has to tick on its own; nothing else
  // re-renders while the room is quiet.
  setInterval(() => { if (extDetected) renderExtStatus(); }, 5000);

  applySplit();
  renderAll();
  setStatus('Ready — listening for draft updates');
  // Saved picks from another season, or quiet for more than a day, or
  // saved before drafts carried dates: ask before showing them as live.
  const staleOnLoad = staleDraftReason(draftMeta, savedPickCount(), Date.now(), SEASON);
  // A board or league file from another season (or a past draft, or a
  // lineup the card cannot draft for) blocks the room first, explicitly.
  if (!openBlockIfNeeded(() => { if (staleOnLoad) openGuard('load', staleOnLoad); })) {
    if (staleOnLoad) openGuard('load', staleOnLoad);
  }
}
