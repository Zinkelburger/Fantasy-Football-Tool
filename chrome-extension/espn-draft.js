// ESPN Draft Assistant functionality
//
// Defined locally rather than shared from content.js: on ESPN the two files are
// separate manifest entries, so injection order is not guaranteed.
function debounce(fn, wait) {
  let timer = null;
  return function () {
    clearTimeout(timer);
    timer = setTimeout(fn, wait);
  };
}

// ---------------------------------------------------------------------------
// What this file reads (v1.6.0)
//
//   picked_players  the pick ticker's names (verified in live drafts), plus an
//                   optional parallel `picks` list: overall pick, round, pick in
//                   round, ESPN player id, NFL team, position.
//   roster_players  your own board cells (verified), plus optional `positions`
//                   and `ids` maps keyed by name.
//   draft_clock     the pick being made NOW and whether it is yours.
//
// UNVERIFIED: no saved ESPN draft-room markup exists in this repo. Everything
// beyond the ticker names and the `.myTeam` cell names is read from candidate
// selectors and text patterns that have never been checked against ESPN's real
// room — confirm in an August mock draft with ffdaSnapshot(). Each reader logs
// once ('[ffda:espn] …') which selector or pattern matched, and sends nothing
// for an item it could not read: a missing field is null, never a guess.
// ---------------------------------------------------------------------------

const ESPN_TICKER_NAME = '.pick__message-information .playerinfo__playername';

const espnLogged = new Set();
function espnLogOnce(key, msg) {
  if (espnLogged.has(key)) return;
  espnLogged.add(key);
  console.log('[ffda:espn] ' + msg);
}

// DOM helpers that tolerate partial (or fake) elements.
function espnQuery(root, sel) {
  if (!root || typeof root.querySelector !== 'function') return null;
  try { return root.querySelector(sel); } catch (e) { return null; }
}
function espnAttr(el, name) {
  if (!el || typeof el.getAttribute !== 'function') return null;
  try { return el.getAttribute(name); } catch (e) { return null; }
}
// innerText keeps the room's line breaks (block layout); textContent glues
// separate elements together, so prefer the former when the browser has it.
function espnText(el) {
  if (!el) return '';
  const t = typeof el.innerText === 'string' ? el.innerText : el.textContent;
  return typeof t === 'string' ? t : '';
}

// ---- Pure text parsers (tested in webapp/test_extension_room.cjs) ----------

const ESPN_POS_RE = /^(QB|RB|WR|TE|K|D\/ST|DST|DEF)$/;

// One position token -> 'QB'|'RB'|'WR'|'TE'|'K'|'DST', else null.
function normEspnPos(text) {
  const t = String(text == null ? '' : text).trim().toUpperCase();
  const m = ESPN_POS_RE.exec(t);
  if (!m) return null;
  return (m[1] === 'D/ST' || m[1] === 'DST' || m[1] === 'DEF') ? 'DST' : m[1];
}

// The single position token in a run of text ("RB - ATL", "Atl RB", "K"),
// after removing the strings in `exclude` (the player's name, so "Bears D/ST"
// or a surname cannot be mistaken for a position). Tokens must be written in
// capitals. Two different position tokens -> null: ambiguous is unknown.
function espnPosFromText(text, exclude) {
  let t = String(text || '');
  if (normEspnPos(t) && !(exclude || []).some(ex => ex && t.trim() === ex)) return normEspnPos(t);
  for (const ex of exclude || []) if (ex) t = t.split(ex).join(' ');
  const found = new Set();
  for (const tok of t.split(/[\s,|·•()[\]–—-]+/)) {
    if (!tok || tok !== tok.toUpperCase()) continue;
    const p = normEspnPos(tok);
    if (p) found.add(p);
  }
  return found.size === 1 ? Array.from(found)[0] : null;
}

// "R2, P5" / "Round 2 Pick 5" / "Rd 2 Pk 5" / "Rnd 2 · Pick 5"
const ESPN_RE_ROUND_PICK = /\bR(?:ound|nd|d)?\.?\s*#?(\d{1,2})\s*(?:[,·•|/:–—-]\s*)?P(?:ick|k)?\.?\s*#?\s*(\d{1,3})(?!\d|[:.]\d)/i;
// "2.05"
const ESPN_RE_DOTTED = /(?:^|[^\d.:$])(\d{1,2})\.(\d{2})(?![\d.])/;
// "Round 3 of 16"
const ESPN_RE_ROUND_OF = /\bround\s*(\d{1,2})\s+of\s+(\d{1,2})\b/i;
// "Pick 35 of 192"
const ESPN_RE_PICK_OF = /\bpick\s*#?\s*(\d{1,3})\s+of\s+(\d{2,3})\b/i;
// Overall pick, most explicit first: "17th overall", "Overall: 17", "#17", "Pick 17", "No. 17"
// A number followed by ":45" or ".05" is a timer or a round.pick, not a pick.
const ESPN_RE_OVERALL = [
  /\b(\d{1,3})(?:st|nd|rd|th)?\s+overall\b/i,
  /\boverall\s*(?:pick\s*)?[:#]?\s*(\d{1,3})(?!\d|[:.]\d)/i,
  /\bpick\s*(?:no\.?\s*)?#?\s*(\d{1,3})(?!\d|[:.]\d)/i,
  /#\s?(\d{1,3})(?!\d|[:.]\d)/,
  /\bno\.\s*(\d{1,3})(?!\d|[:.]\d)/i,
];

function espnCut(s, m) {
  return s.slice(0, m.index) + ' ' + s.slice(m.index + m[0].length);
}

// Raw pick facts in a string, before any arithmetic.
function espnPickParts(text) {
  let s = String(text || '').replace(/\s+/g, ' ');
  const out = { round: null, roundPick: null, overall: null, total: null, rounds: null, via: null };
  let m = ESPN_RE_ROUND_PICK.exec(s);
  if (m) {
    out.round = +m[1]; out.roundPick = +m[2]; out.via = 'round-pick'; s = espnCut(s, m);
  } else if ((m = ESPN_RE_DOTTED.exec(s))) {
    out.round = +m[1]; out.roundPick = +m[2]; out.via = 'round.pick'; s = espnCut(s, m);
  }
  if ((m = ESPN_RE_ROUND_OF.exec(s))) {
    if (out.round == null) out.round = +m[1];
    out.rounds = +m[2]; s = espnCut(s, m);
  }
  if ((m = ESPN_RE_PICK_OF.exec(s))) {
    out.overall = +m[1]; out.total = +m[2]; out.via = out.via || 'pick-of';
  } else {
    for (const re of ESPN_RE_OVERALL) {
      if ((m = re.exec(s))) { out.overall = +m[1]; out.via = out.via || 'overall'; break; }
    }
  }
  if (out.round != null && (out.round < 1 || out.round > 30)) { out.round = null; out.roundPick = null; }
  if (out.roundPick != null && out.roundPick < 1) out.roundPick = null;
  if (out.overall != null && (out.overall < 1 || out.overall > 640)) out.overall = null;
  return out;
}

function espnTeamsOk(n) {
  return Number.isInteger(n) && n >= 2 && n <= 32 ? n : null;
}

// Parts + league size -> {pick, round, roundPick, teams} or null. `teams` may
// come from the caller, from "Pick 35 of 192" + "Round 3 of 16", or from an
// explicit overall next to a round/pick ("Round 3, Pick 11 (35th overall)").
function espnResolvePick(p, teams) {
  teams = espnTeamsOk(teams);
  let round = p.round, roundPick = p.roundPick, overall = p.overall;
  if (!teams && p.total && p.rounds && p.total % p.rounds === 0) teams = espnTeamsOk(p.total / p.rounds);
  // "Round 3, Pick 35": a pick number larger than the league is the overall.
  if (round && roundPick && roundPick > (teams || 32)) {
    if (overall == null) overall = roundPick;
    roundPick = null;
  }
  if (!teams && round > 1 && roundPick && overall && overall > roundPick
      && (overall - roundPick) % (round - 1) === 0) {
    teams = espnTeamsOk((overall - roundPick) / (round - 1));
  }
  if (overall == null && teams && round && roundPick) overall = (round - 1) * teams + roundPick;
  if (teams && overall) {
    const r = Math.ceil(overall / teams);
    if (round == null) round = r;
    if (roundPick == null && round === r) roundPick = overall - (r - 1) * teams;
  }
  if (overall == null && !(round && roundPick)) return null;
  return { pick: overall == null ? null : overall, round: round || null,
    roundPick: roundPick || null, teams: teams || null };
}

// Pick text in or near a ticker entry -> {pick, round, roundPick} or null.
// Without `teams`, "R2, P5" gives round/roundPick and pick stays null.
function parseEspnPickText(text, teams) {
  const r = espnResolvePick(espnPickParts(text), teams);
  return r ? { pick: r.pick, round: r.round, roundPick: r.roundPick } : null;
}

const ESPN_RE_MINE = /\byou(?:'|’)?re on the clock\b|\byou are on the clock\b|\bit(?:'|’)?s your (?:pick|turn)\b|\byour (?:pick|turn)\b|\bon the clock\s*[:\-–—]?\s*you\b/i;
const ESPN_RE_CLOCK_PHRASE = /\bon the clock\b|\byour (?:pick|turn)\b/i;

function espnSameTeam(a, b) {
  const n = s => String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, '');
  const x = n(a), y = n(b);
  if (!x || !y) return false;
  if (x === y) return true;
  // The header cell may carry the owner's name beside the team name.
  return (x.length >= 4 && y.includes(x)) || (y.length >= 4 && x.includes(y));
}

function espnCleanTeam(t) {
  t = String(t || '').replace(/\s+/g, ' ').trim();
  if (t.length < 2 || t.length > 40) return null;
  if (/^you$/i.test(t) || /\d{1,2}:\d{2}/.test(t) || /^\d+$/.test(t)) return null;
  const parts = espnPickParts(t);
  if (parts.round != null || parts.overall != null) return null;
  return t;
}

// On-the-clock header text -> {pick, round, roundPick, teams, mine, team} or
// null when it says nothing. `mine` is true for "You're on the clock" / "Your
// pick" / "It's your turn", or when the named team equals `myTeam`; false only
// when a team is named, `myTeam` is known and they differ; otherwise null.
function parseEspnClockText(text, teams, myTeam) {
  const raw = String(text || '');
  if (!raw.trim()) return null;
  // Line breaks become separators so a team name stops at the end of its line.
  const lined = raw.replace(/\s*\n\s*/g, ' | ').replace(/[ \t]+/g, ' ').trim();

  let team = null;
  let m = /on the clock\s*(?:[:\-–—]|\|)\s*([^|·•]+)/i.exec(lined);
  if (m) {
    // Stop at the first pick/time token after the team name.
    const cut = m[1].split(/\s(?:R(?:ound|nd|d)?\.?\s*\d|pick\b|#\d|\d{1,2}:\d{2}|\d{1,2}\.\d{2}\b)/i)[0];
    team = espnCleanTeam(cut);
  }
  if (!team && (m = /(?:^|[|·•:])\s*([^|·•:]{2,40}?)\s+(?:is|are)\s+on the clock/i.exec(lined))) {
    team = espnCleanTeam(m[1]);
  }

  // The header may state the league size itself ("12 Teams").
  teams = espnTeamsOk(teams) || parseEspnTeamsText(lined);
  // Parse the pick with the team name taken out ("#1 Dad" is not pick 1).
  const r = espnResolvePick(espnPickParts(team ? lined.split(team).join(' | ') : lined), teams);

  let mine = null;
  if (ESPN_RE_MINE.test(lined)) mine = true;
  else if (team && myTeam) mine = espnSameTeam(team, myTeam);

  if (!r && mine == null && !team) return null;
  return {
    pick: r ? r.pick : null, round: r ? r.round : null, roundPick: r ? r.roundPick : null,
    teams: r ? r.teams : espnTeamsOk(teams), mine: mine, team: team,
  };
}

// "12 Teams", "12-team league" -> 12, only when the text names one size.
function parseEspnTeamsText(text) {
  const seen = new Set();
  const re = /\b(\d{1,2})[-\s]?teams?\b/gi;
  let m;
  while ((m = re.exec(String(text || '')))) {
    const n = espnTeamsOk(+m[1]);
    if (n && n >= 4) seen.add(n);
  }
  return seen.size === 1 ? Array.from(seen)[0] : null;
}

// ESPN player id on an element: data attributes, a headshot src
// (".../players/full/4429795.png") or a link with playerId=.
function espnPlayerIdOf(el) {
  if (!el) return null;
  for (const name of ['data-player-id', 'data-playerid']) {
    const v = espnAttr(el, name);
    if (v && /^\d+$/.test(v.trim())) return v.trim();
  }
  const src = espnAttr(el, 'src');
  let m = src && /\/players\/(?:full\/)?(\d{3,})\.(?:png|jpe?g|webp)/i.exec(src);
  if (m) return m[1];
  const href = espnAttr(el, 'href');
  m = href && /[?&]playerId=(\d+)/i.exec(href);
  if (m) return m[1];
  return null;
}

function espnPlayerId(nodes) {
  for (const node of nodes) {
    let id = espnPlayerIdOf(node);
    if (id) return id;
    for (const sel of ['[data-player-id]', '[data-playerid]', 'img[src*="/players/"]', 'a[href*="playerId="]']) {
      id = espnPlayerIdOf(espnQuery(node, sel));
      if (id) return id;
    }
  }
  return null;
}

// ---- Teams in the league ---------------------------------------------------

// Learned once from text the room states (never from counting cells, whose
// layout is unknown) and kept for the rest of the page's life.
let espnTeamsKnown = null;
const ESPN_TEAMS_CANDIDATES = [ // UNVERIFIED
  '[class*="league-info" i]', '[class*="leagueInfo" i]', '[class*="draft-settings" i]',
  '[class*="draftSettings" i]', '.draft-header',
];

function readEspnTeams() {
  if (espnTeamsKnown) return espnTeamsKnown;
  for (const sel of ESPN_TEAMS_CANDIDATES) {
    const n = parseEspnTeamsText(espnText(espnQuery(document, sel)));
    if (n) {
      espnTeamsKnown = n;
      espnLogOnce('teams', `league size ${n} from "${sel}"`);
      return n;
    }
  }
  return null;
}

function learnEspnTeams(n, via) {
  if (espnTeamsKnown || !espnTeamsOk(n)) return;
  espnTeamsKnown = n;
  espnLogOnce('teams', `league size ${n} from ${via}`);
}

// ---- Pick ticker -----------------------------------------------------------

// Ancestors of a ticker name that still belong to that one pick (stop before
// the first one holding a second name: that is the list, not the entry).
// Ancestors of a ticker name that still belong to that one pick: at most four
// levels, stopping before the first one holding a second name (the list) or a
// long text (a panel that may also hold the clock or the board).
function espnTickerLevels(el) {
  const levels = [];
  let node = el && el.parentElement;
  for (let depth = 0; node && depth < 4; depth++) {
    if (node === document.body) break;
    let names = 0;
    try { names = typeof node.querySelectorAll === 'function'
      ? node.querySelectorAll('.playerinfo__playername').length : 0; } catch (e) { names = 0; }
    if (names > 1 || espnText(node).length > 200) break;
    levels.push(node);
    node = node.parentElement;
  }
  return levels;
}

function espnClassOf(node) {
  const c = node && typeof node.className === 'string' ? node.className.trim().split(/\s+/)[0] : '';
  return c ? '.' + c : (node && node.tagName ? node.tagName.toLowerCase() : 'element');
}

const ESPN_TICKER_POS = ['.playerinfo__playerpos', '[class*="playerpos" i]', '[class*="position" i]']; // UNVERIFIED
const ESPN_TICKER_TEAM = ['.playerinfo__playerteam', '[class*="playerteam" i]', '[class*="proteam" i]']; // UNVERIFIED
const ESPN_POS_TEAM_RE = /\b(QB|RB|WR|TE|K|D\/ST|DST|DEF)\s*[-–,|·•]?\s*([A-Z][A-Za-z]{1,2})\b/;
const ESPN_TEAM_POS_RE = /\b([A-Z][A-Za-z]{1,2})\s*[-–,|·•]?\s*(QB|RB|WR|TE|K|D\/ST|DST|DEF)\b/;

function espnTickerFacts(el, name) {
  const levels = espnTickerLevels(el);
  const facts = { parts: null, playerId: null, team: null, pos: null };
  for (let i = 0; i < levels.length; i++) {
    const text = espnText(levels[i]).split(name).join(' ');
    const parts = espnPickParts(text);
    if (parts.round != null || parts.overall != null) {
      facts.parts = parts;
      espnLogOnce('ticker-pick', `ticker pick number from text of ${espnClassOf(levels[i])} ` +
        `(${i + 1} level(s) above the name, pattern ${parts.via})`);
      break;
    }
  }
  facts.playerId = espnPlayerId([el].concat(levels));
  if (facts.playerId) espnLogOnce('ticker-id', 'ticker player ids found');

  // Selectors first, innermost level outwards; then the entry's text.
  for (const level of levels) {
    for (const sel of facts.pos ? [] : ESPN_TICKER_POS) {
      const p = espnPosFromText(espnText(espnQuery(level, sel)), [name]);
      if (p) { facts.pos = p; espnLogOnce('ticker-pos', `ticker positions via "${sel}"`); break; }
    }
    for (const sel of facts.team ? [] : ESPN_TICKER_TEAM) {
      const t = espnText(espnQuery(level, sel)).trim();
      if (/^[A-Za-z]{2,3}$/.test(t)) { facts.team = t.toUpperCase(); espnLogOnce('ticker-team', `ticker NFL teams via "${sel}"`); break; }
    }
  }
  for (const level of levels) {
    if (facts.pos && facts.team) break;
    const text = espnText(level).split(name).join(' | ');
    if (!facts.pos) {
      const p = espnPosFromText(text, []);
      if (p) { facts.pos = p; espnLogOnce('ticker-pos', 'ticker positions via entry text'); }
    }
    if (!facts.team && facts.pos) {
      let m = ESPN_POS_TEAM_RE.exec(text);
      const t = m ? m[2] : ((m = ESPN_TEAM_POS_RE.exec(text)) ? m[1] : null);
      if (t && !normEspnPos(t)) { facts.team = t.toUpperCase(); espnLogOnce('ticker-team', 'ticker NFL teams via "POS - TEAM" text'); }
    }
  }
  if (!facts.pos && /\sD\/ST$/i.test(name)) facts.pos = 'DST';
  return facts;
}

function extractEspnPickedPlayers() {
  const els = Array.from(document.querySelectorAll(ESPN_TICKER_NAME));
  const playerNames = els.map(el => el.textContent.trim());
  if (!playerNames.length) return;
  const payload = { site: 'espn', type: 'picked_players', players: playerNames };

  const facts = els.map((el, i) => espnTickerFacts(el, playerNames[i]));
  let teams = readEspnTeams();
  if (!teams) {
    // An entry stating both forms ("R3, P11 · #35") gives the league size.
    for (const f of facts) {
      const r = f.parts && espnResolvePick(f.parts, null);
      if (r && r.teams) { learnEspnTeams(r.teams, 'a ticker entry with both overall and round/pick'); teams = r.teams; break; }
    }
  }
  const picks = facts.map((f, i) => {
    const r = f.parts ? espnResolvePick(f.parts, teams) : null;
    return { name: playerNames[i], pick: r ? r.pick : null, round: r ? r.round : null,
      roundPick: r ? r.roundPick : null, playerId: f.playerId, team: f.team, pos: f.pos };
  });
  if (picks.some(p => p.pick != null || p.round != null || p.playerId || p.team || p.pos)) {
    payload.picks = picks;
  }
  sendDataToServer(payload);
}

// ---- Your roster -----------------------------------------------------------

// Current ESPN rooms mark each of your draft-board cells with `.myTeam`.
// The roster dropdown can display another team, and the board HEADER also has
// `.myTeam`, so neither a generic roster panel nor a substring match is safe.
const MY_ROSTER_CONTAINERS = [
  '.draft-columns__col--myteam',
  '.myTeamRoster',
  '.my-team-roster',
];

let rosterScopeLogged = false;

function findRosterRoot() {
  for (const sel of MY_ROSTER_CONTAINERS) {
    const el = document.querySelector(sel);
    if (el) return { root: el, sel: sel };
  }
  return { root: null, sel: null };
}

const ESPN_CELL_POS = ['.playerPos', '.position', '.playerPosition', '[class*="pos" i]']; // UNVERIFIED

// Position shown in one of your board cells, or null.
function espnCellPos(cell, first, last, name) {
  for (const sel of ESPN_CELL_POS) {
    const p = espnPosFromText(espnText(espnQuery(cell, sel)), [name, first, last]);
    if (p) { espnLogOnce('cell-pos', `roster positions via "${sel}"`); return p; }
  }
  const p = espnPosFromText(espnText(cell), [name, first, last]);
  if (p) { espnLogOnce('cell-pos', 'roster positions via cell text'); return p; }
  if (/\sD\/ST$/i.test(name)) { espnLogOnce('cell-pos-dst', 'roster D/ST position from the "… D/ST" name'); return 'DST'; }
  return null;
}

function extractEspnRosterPlayers() {
  let names;
  let source;
  const positions = {};
  const ids = {};
  const ownCells = document.querySelectorAll('.draft-board-grid-pick-cell.myTeam');
  if (ownCells.length > 0) {
    names = [];
    source = 'draft-board cells marked myTeam';
    for (const cell of ownCells) {
      if (!cell.classList.contains('completedPick')) continue;
      const first = cell.querySelector('.playerFirstName')?.textContent.trim() || '';
      const last = cell.querySelector('.playerLastName')?.textContent.trim() || '';
      const name = [first, last].filter(Boolean).join(' ');
      // A completed cell may be mid-render. Keep the last complete snapshot
      // until the next mutation rather than replacing it with a partial team.
      if (!name) return;
      names.push(name);
      const pos = espnCellPos(cell, first, last, name);
      if (pos) positions[name] = pos;
      const id = espnPlayerId([cell]);
      if (id) { ids[name] = id; espnLogOnce('cell-id', 'roster player ids found'); }
    }
  } else {
    const scope = findRosterRoot();
    if (!scope.root) {
      if (!rosterScopeLogged) {
        rosterScopeLogged = true;
        console.warn('ESPN roster: no personal draft cells or explicit personal roster found; ' +
          'not reporting an unverified team. Try opening ESPN’s Draft Board tab.');
      }
      return;
    }
    source = scope.sel;
    names = Array.from(scope.root.querySelectorAll('div.player-column[title]'))
      .map(el => el.title.trim()).filter(Boolean);
    // An empty legacy container may not yet have rendered its roster table.
    if (!names.length && !scope.root.querySelector('.roster-module')) return;
  }

  if (!rosterScopeLogged) {
    rosterScopeLogged = true;
    console.log(`ESPN roster scoped to ${source} (${names.length} players)`);
  }
  // Include confirmed empty rosters, so a new draft or undo clears old picks.
  const payload = { site: 'espn', type: 'roster_players', players: [...new Set(names)] };
  if (Object.keys(positions).length) payload.positions = positions;
  if (Object.keys(ids).length) payload.ids = ids;
  sendDataToServer(payload);
}

// ---- On the clock ----------------------------------------------------------

// UNVERIFIED candidates, most specific first. The first whose text yields a
// pick number wins; a candidate that contains the pick ticker is skipped,
// because the ticker's past picks would read as the current one.
const ESPN_CLOCK_CANDIDATES = [
  '[class*="onTheClock" i]', '[class*="on-the-clock" i]', '[class*="on_the_clock" i]',
  '.pick-clock', '.draft-clock', '[class*="pickClock" i]', '[class*="pick-clock" i]',
  '.draft-status', '[class*="draftStatus" i]', '[class*="draft-status" i]',
  '.draft-header', '[class*="clock" i]',
];
const ESPN_MY_TEAM_NAME = [ // UNVERIFIED: the board header cell is known to carry .myTeam
  '.draft-board-grid-header-cell.myTeam [class*="teamName" i]',
  '.draft-board-grid-header-cell.myTeam [class*="team-name" i]',
  '.draft-board-grid-header-cell.myTeam',
];
const ESPN_TICKER_INSIDE = '.playerinfo__playername, [class*="pick__message" i]';

function readEspnMyTeamName() {
  for (const sel of ESPN_MY_TEAM_NAME) {
    const line = espnText(espnQuery(document, sel)).split('\n').map(s => s.trim()).find(Boolean);
    if (line && line.length <= 40) { espnLogOnce('my-team', `your team name via "${sel}"`); return line; }
  }
  return null;
}

function espnClockPayload(r, via) {
  if (r.teams) learnEspnTeams(r.teams, `the clock (${via})`);
  return { site: 'espn', type: 'draft_clock', pick: r.pick, round: r.round, roundPick: r.roundPick,
    teams: r.teams || espnTeamsKnown || null, mine: r.mine, team: r.team, via: via };
}

function readEspnClock() {
  const teams = readEspnTeams();
  const myTeam = readEspnMyTeamName();
  const usable = r => r && (r.pick != null || (r.round != null && r.roundPick != null));
  for (const sel of ESPN_CLOCK_CANDIDATES) {
    const el = espnQuery(document, sel);
    if (!el) continue;
    if (espnQuery(el, ESPN_TICKER_INSIDE)) { espnLogOnce('clock-skip:' + sel, `clock candidate "${sel}" holds the ticker; skipped`); continue; }
    const r = parseEspnClockText(espnText(el), teams, myTeam);
    if (usable(r)) { espnLogOnce('clock:' + sel, `draft clock via "${sel}"`); return espnClockPayload(r, sel); }
  }
  // Body-text fallback, narrow on purpose: the page also shows past picks.
  const text = espnText(document.body);
  if (!text) return null;
  const lines = text.split(/\n+/).map(s => s.trim()).filter(Boolean);
  // (a) one distinct "Pick N of T" anywhere.
  const ofs = new Set((text.match(/\bpick\s*#?\s*\d{1,3}\s+of\s+\d{2,3}\b/gi) || [])
    .map(s => s.toLowerCase().replace(/\s+/g, ' ')));
  if (ofs.size === 1) {
    const line = lines.find(l => ESPN_RE_PICK_OF.test(l) && l.length <= 160) || Array.from(ofs)[0];
    const r = parseEspnClockText(line, teams, myTeam);
    if (usable(r)) { espnLogOnce('clock:pick-of', 'draft clock via body text "Pick N of T"'); return espnClockPayload(r, 'text:pick-of'); }
  }
  // (b) exactly one short line saying "on the clock" / "your pick" that also
  // carries the pick number.
  const hits = lines.filter(l => ESPN_RE_CLOCK_PHRASE.test(l));
  if (hits.length === 1 && hits[0].length <= 120) {
    const r = parseEspnClockText(hits[0], teams, myTeam);
    if (usable(r)) { espnLogOnce('clock:line', 'draft clock via body text "on the clock" line'); return espnClockPayload(r, 'text:on-the-clock-line'); }
  }
  return null;
}

function extractEspnDraftClock(clock) {
  // Every read is sent, including a LOWER pick than last time (a commissioner
  // undo): content.js skips only a payload identical to the previous one.
  if (clock) sendDataToServer(clock);
}

function runEspnExtractions() {
    // Read the clock first: it may teach the league size the ticker needs.
    let clock = null;
    try { clock = readEspnClock(); } catch (e) { clock = null; }
    extractEspnPickedPlayers();
    extractEspnRosterPlayers();
    extractEspnDraftClock(clock);
}

function initializeEspnDraft() {
    runEspnExtractions(); // Run once on load
    // The draft room mutates on every clock tick; without a debounce this
    // re-scrapes (and re-renders the web app) dozens of times a second.
    const observer = new MutationObserver(debounce(runEspnExtractions, 250));
    observer.observe(document.body, { childList: true, subtree: true,
      characterData: true, attributes: true, attributeFilter: ['class', 'title'] });
    console.log('ESPN draft assistant initialized');
}

// Draft-room snapshot for building test fixtures (2026-11-30). The page
// cannot warn before a pick it never saw checked: nothing saved shows where
// ESPN's room keeps the player you have open or queued, so this scraper
// reads only the pick ticker, your roster cells and (unverified) the clock.
// The snapshot is also how the v1.6.0 selectors above get confirmed. In a MOCK draft, run
// ffdaSnapshot() from the console (switch the console context to this
// extension) with a player open and one queued: it downloads the room's
// markup without scripts so the selectors can be written and tested.
// The file can contain league and team names — keep it out of the repo
// unless you strip them.
function ffdaSnapshotHtml(root) {
  const clone = root.cloneNode(true);
  for (const el of clone.querySelectorAll('script, noscript, iframe, link[rel="preload"]')) el.remove();
  return '<!doctype html>\n' + clone.outerHTML;
}
if (typeof window !== 'undefined') {
  window.ffdaSnapshot = function () {
    const html = ffdaSnapshotHtml(document.documentElement);
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([html], { type: 'text/html' }));
    a.download = `espn-draft-room-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '')}.html`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    console.log(`[ffda:espn] snapshot saved (${Math.round(html.length / 1024)} KB): ` +
      `${document.querySelectorAll('.pick__message-information').length} ticker items, ` +
      `${document.querySelectorAll('.draft-board-grid-pick-cell').length} board cells`);
  };
}

// Auto-initialize when script loads
initializeEspnDraft();
