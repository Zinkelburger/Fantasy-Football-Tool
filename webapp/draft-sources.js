/* Draft sources: every way picks reach the draft tool other than the
 * extension's room readers, behind one message (docs/SITE-SUPPORT.md).
 *
 *   source (API answer, pasted text) -> parse() -> message
 *   message -> toFeed()   -> the payload feedApply() already takes
 *   message -> toLeague() -> the league-file shape setupRows() already takes
 *
 * Message (schema ffda-draft/1). A field the source does not give is null.
 *   site, draftId, via 'api'|'paste', status 'pre'|'live'|'paused'|'complete',
 *   season, format 'snake'|'linear'|'auction', reversalRound (0 = none),
 *   teams, rounds, scoring 'std'|'half'|'ppr', starters {QB: 1, ...},
 *   picks [{pick, round, roundPick, slot, name, pos, team, playerId, keeper}]
 *     pick = overall number; slot = the drafter who GOT the player (his
 *     round-1 seat, so a traded pick counts for its new owner),
 *   owners [slot of pick 1, slot of pick 2, ...] with trades applied,
 *   mySlot, unsupported [sentences], problems [sentences]
 *
 * Pure except createPoller and sleeper.loader, whose timer, clock and fetch
 * are passed in. Tests: webapp/test_draft_sources.cjs.
 */
'use strict';

const DraftSources = (() => {
  const SCHEMA = 'ffda-draft/1';

  /* ---------------------------------------------------------- names */
  const TEAMS = {
    ARI: 'Arizona Cardinals', ATL: 'Atlanta Falcons', BAL: 'Baltimore Ravens', BUF: 'Buffalo Bills',
    CAR: 'Carolina Panthers', CHI: 'Chicago Bears', CIN: 'Cincinnati Bengals', CLE: 'Cleveland Browns',
    DAL: 'Dallas Cowboys', DEN: 'Denver Broncos', DET: 'Detroit Lions', GB: 'Green Bay Packers',
    HOU: 'Houston Texans', IND: 'Indianapolis Colts', JAX: 'Jacksonville Jaguars', KC: 'Kansas City Chiefs',
    LAC: 'Los Angeles Chargers', LAR: 'Los Angeles Rams', LV: 'Las Vegas Raiders', MIA: 'Miami Dolphins',
    MIN: 'Minnesota Vikings', NE: 'New England Patriots', NO: 'New Orleans Saints', NYG: 'New York Giants',
    NYJ: 'New York Jets', PHI: 'Philadelphia Eagles', PIT: 'Pittsburgh Steelers', SEA: 'Seattle Seahawks',
    SF: 'San Francisco 49ers', TB: 'Tampa Bay Buccaneers', TEN: 'Tennessee Titans', WAS: 'Washington Commanders',
  };
  const TEAM_ALIAS = { JAC: 'JAX', WSH: 'WAS', LA: 'LAR', GNB: 'GB', KAN: 'KC', LVR: 'LV', NWE: 'NE', NOR: 'NO', SFO: 'SF', TAM: 'TB' };
  const teamCode = s => {
    const t = String(s || '').trim().toUpperCase();
    return TEAMS[t] ? t : TEAM_ALIAS[t] || null;
  };
  const fold = s => String(s == null ? '' : s).normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .toLowerCase().replace(/[.'’‘`´]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
  const nickname = code => TEAMS[code].split(' ').pop();
  const DEFENSE = new Map();       // 'bears', 'chicago bears', 'chi', 'chicago' -> CHI
  for (const code of Object.keys(TEAMS)) {
    const full = fold(TEAMS[code]);
    const city = full.split(' ').slice(0, -1).join(' ');
    for (const k of [full, fold(nickname(code)), fold(code)]) DEFENSE.set(k, code);
    if (!/^(new york|los angeles)$/.test(city)) DEFENSE.set(city, code);
  }
  for (const [a, code] of Object.entries(TEAM_ALIAS)) DEFENSE.set(fold(a), code);

  function pos1(s) {
    const m = /^(QB|RB|WR|TE|K|PK|DEF|DST|D\/ST)\d{0,3}$/i.exec(String(s || '').trim());
    if (!m) return null;
    const p = m[1].toUpperCase();
    return p === 'PK' ? 'K' : /^D/.test(p) ? 'DST' : p;
  }
  // One name for a defense whatever the site calls it, in ESPN's form
  // ("Bears D/ST"), which the app already reads as a D/ST. null = no team.
  function defenseName(text) {
    const words = fold(String(text || '').replace(/\bD\s*\/\s*ST\b/gi, ' ')).replace(/\b(dst|def|defense|special teams)\b/g, ' ')
      .replace(/\s+/g, ' ').trim();
    const code = DEFENSE.get(words);
    return code ? { name: `${nickname(code)} D/ST`, team: code } : null;
  }

  /* ----------------------------------------------------- turn order */
  // The round-1 seat whose turn overall pick n is, before trades. Third-round
  // reversal flips the snake from that round on. A linear draft repeats
  // round 1's order: Sleeper leaves reversal_round set on linear drafts and
  // does not apply it (fixture sleeper_linear12_trades).
  function seatForPick(n, teams, format = 'snake', reversalRound = 0) {
    const round = Math.ceil(n / teams);
    const i = (n - 1) % teams;
    if (format === 'linear') return i + 1;
    let forward = round % 2 === 1;
    if (reversalRound > 1 && round >= reversalRound) forward = !forward;
    return forward ? i + 1 : teams - i;
  }
  const place = (n, teams) => ({ pick: n, round: Math.ceil(n / teams), roundPick: ((n - 1) % teams) + 1 });

  /* ------------------------------------------- formats the card can't do */
  function formatProblems({ format, starters, teams, tePremium, passTd }) {
    const out = [];
    if (format === 'auction') {
      out.push('This is an auction draft. The tool only handles drafts with a pick order: use the rankings, and ignore the card, the turn counter and the pick predictions.');
      return out;
    }
    const s = starters || {};
    const known = { QB: 1, RB: 1, WR: 1, TE: 1, K: 1, DST: 1, 'RB/WR': 1 };
    if (s.OP) out.push('Superflex: a second quarterback can start. The card values quarterbacks for one-QB leagues and will tell you to take them far too late.');
    if (s.QB > 1) out.push(`${s.QB} starting quarterbacks: the card values quarterbacks for one-QB leagues and will tell you to take them far too late.`);
    if (s.TE > 1) out.push(`${s.TE} starting tight ends: the card treats a second tight end as a backup.`);
    const flex = Object.keys(s).filter(k => k.includes('/') && k !== 'RB/WR' && s[k]);
    if (flex.length) out.push(`${flex.map(k => `${s[k]} ${k} flex`).join(', ')}: the card fills a flex with RB or WR only.`);
    if (s['RB/WR'] > 1) out.push(`${s['RB/WR']} RB/WR flex spots: the card was tested with one.`);
    const other = Object.keys(s).filter(k => s[k] && !known[k] && k !== 'OP' && !k.includes('/'));
    if (other.length) out.push(`Starting spots with no players on this board: ${other.join(', ')}.`);
    if (tePremium) out.push(`Tight ends get ${tePremium} extra per catch: the board has no tight-end-premium prices.`);
    if (passTd && passTd !== 4) out.push(`Passing touchdowns score ${passTd}: the quarterback values assume 4.`);
    if (teams && teams !== 12) out.push(`${teams} teams: the board's draft prices come from 12-team drafts.`);
    return out;
  }

  /* -------------------------------------------------------- Sleeper */
  const SLEEPER = 'https://api.sleeper.app/v1';
  const SLEEPER_SLOT = { QB: 'QB', RB: 'RB', WR: 'WR', TE: 'TE', K: 'K', DEF: 'DST', FLEX: 'RB/WR/TE',
    WRRB_FLEX: 'RB/WR', REC_FLEX: 'WR/TE', SUPER_FLEX: 'OP' };
  const SLEEPER_BENCH = /^(BN|IR|TAXI)$/;
  const STATUS = { pre_draft: 'pre', drafting: 'live', paused: 'paused', complete: 'complete' };

  // A draft link (sleeper.com/draft/nfl/<id>) or the bare id.
  function sleeperRef(text) {
    const t = String(text || '').trim();
    const m = /sleeper\.(?:com|app)\/draft\/nfl\/(\d{6,20})/i.exec(t) || /^(\d{15,20})$/.exec(t);
    return m ? m[1] : null;
  }

  function sleeperStarters(league, settings) {
    const out = {};
    const add = (key, n) => {
      if (!n || SLEEPER_BENCH.test(key)) return;
      const k = SLEEPER_SLOT[key] || key;       // an unknown spot keeps its own name and is reported
      out[k] = (out[k] || 0) + n;
    };
    if (league && Array.isArray(league.roster_positions)) league.roster_positions.forEach(p => add(p, 1));
    else for (const k of Object.keys(settings || {})) if (k.startsWith('slots_')) add(k.slice(6).toUpperCase(), settings[k]);
    return Object.keys(out).length ? out : null;
  }
  function sleeperScoring(league, type) {
    const s = league && league.scoring_settings;
    if (s) return !s.rec ? 'std' : s.rec === 0.5 ? 'half' : s.rec === 1 ? 'ppr' : null;
    const m = /(half_ppr|ppr|std)$/.exec(String(type || ''));
    return m ? { half_ppr: 'half', ppr: 'ppr', std: 'std' }[m[1]] : null;
  }

  // raw: {draft, picks, traded, league}, the four API answers (league may be
  // null: a mock draft has none). opts.mySlot: your round-1 seat, if known.
  function sleeperParse(raw, opts = {}) {
    const d = raw.draft || {};
    const set = d.settings || {};
    const teams = set.teams;
    const rounds = set.rounds;
    const problems = [];
    if (!(teams > 0 && rounds > 0)) throw new Error('Sleeper sent no league size for this draft.');
    const format = d.type || 'snake';
    const reversalRound = format === 'snake' ? set.reversal_round || 0 : 0;
    const scoreSet = (raw.league && raw.league.scoring_settings) || {};

    const seatOf = new Map();        // roster id -> round-1 seat
    for (const [seat, roster] of Object.entries(d.slot_to_roster_id || {})) seatOf.set(Number(roster), Number(seat));
    const rosterAt = new Map([...seatOf].map(([r, s]) => [s, r]));
    const nowOwns = new Map((raw.traded || []).map(t => [`${t.round}:${t.roster_id}`, Number(t.owner_id)]));
    if (nowOwns.size && !seatOf.size) problems.push('Picks were traded, but Sleeper has not published the draft order yet.');

    let owners = null;
    if (format !== 'auction') {
      owners = [];
      for (let n = 1; n <= teams * rounds; n++) {
        const seat = seatForPick(n, teams, format, reversalRound);
        const newOwner = nowOwns.get(`${Math.ceil(n / teams)}:${rosterAt.get(seat)}`);
        owners.push(seatOf.get(newOwner) || seat);
      }
    }
    const picks = [];
    const seen = new Set();
    for (const p of (Array.isArray(raw.picks) ? raw.picks : []).slice().sort((a, b) => a.pick_no - b.pick_no)) {
      const n = p.pick_no;
      if (!Number.isInteger(n) || n < 1 || seen.has(n)) { problems.push(`Sleeper sent pick ${n} twice or without a number; the copy was left out.`); continue; }
      seen.add(n);
      const m = p.metadata || {};
      const plain = `${m.first_name || ''} ${m.last_name || ''}`.trim();
      const pos = pos1(m.position) || m.position || null;
      const def = pos === 'DST' ? defenseName(plain) || defenseName(m.team || p.player_id) : null;
      const name = def ? def.name : plain || `Sleeper player ${p.player_id}`;
      if (!def && !plain) problems.push(`Pick ${n}: Sleeper sent no name.`);
      const slot = seatOf.get(Number(p.roster_id)) || p.draft_slot || null;
      if (owners && slot) owners[n - 1] = slot;    // who really drafted beats the trade list
      picks.push(Object.assign(place(n, teams), { slot, name, pos, team: teamCode(m.team) || m.team || null,
        playerId: p.player_id == null ? null : String(p.player_id), keeper: Boolean(p.is_keeper) }));
    }
    const starters = sleeperStarters(raw.league, set);
    const scoring = sleeperScoring(raw.league, (d.metadata || {}).scoring_type);
    if (!scoring) problems.push('Sleeper did not say how catches score in a way this board has: check the scoring setting.');
    return { schema: SCHEMA, site: 'sleeper', draftId: d.draft_id ? String(d.draft_id) : null, via: 'api',
      status: STATUS[d.status] || 'live', season: Number(d.season) || null, format, reversalRound, teams, rounds,
      scoring, starters, picks, owners, mySlot: opts.mySlot >= 1 && opts.mySlot <= teams ? opts.mySlot : null,
      unsupported: formatProblems({ format, starters, teams, tePremium: scoreSet.bonus_rec_te, passTd: scoreSet.pass_td }), problems };
  }

  // Reads one draft. /draft and /picks every time; trades every 6th read and
  // the league once, since they hardly move. Sleeper's docs ask for under
  // 1000 calls a minute; at the default 10 s this makes about 13.
  function sleeperLoader(draftId, fetchFn, opts = {}) {
    let reads = 0;
    let traded = [];
    let league = null;
    const timeout = opts.timeout || 8000;
    // Covers the whole answer, body included: without it a request that hangs
    // would leave the last status on screen for ever.
    const get = path => new Promise((resolve, reject) => {
      const stop = new AbortController();
      const timer = setTimeout(() => {
        reject(new Error(`Sleeper did not answer in ${Math.round(timeout / 1000)} s`));
        stop.abort();
      }, timeout);
      (async () => {
        const r = await fetchFn(SLEEPER + path, { cache: 'no-store', signal: stop.signal });
        if (!r.ok) throw Object.assign(new Error(`Sleeper answered HTTP ${r.status}`), { status: r.status });
        return r.json();
      })().then(resolve, reject).finally(() => clearTimeout(timer));
    });
    return async () => {
      const draft = await get(`/draft/${draftId}`);
      if (!draft || !draft.settings) throw Object.assign(new Error('Sleeper has no draft with that id.'), { status: 404 });
      const picks = await get(`/draft/${draftId}/picks`);
      if (reads % 6 === 0) traded = await get(`/draft/${draftId}/traded_picks`);
      if (!league && draft.league_id && reads % 6 === 0) {
        try { league = await get(`/league/${draft.league_id}`); } catch (e) { league = null; }  // settings then come from the draft
      }
      reads++;
      return sleeperParse({ draft, picks, traded, league }, { mySlot: typeof opts.mySlot === 'function' ? opts.mySlot() : opts.mySlot });
    };
  }

  /* ---------------------------------------------------- pasted list */
  // Any site: copy the draft results, paste. One pick per line, with or
  // without numbers ("1.05", "R2 P5", "17.", "Round 3" headings) or as a
  // table with a header row, or one cell per line. A line it cannot read is
  // returned in `unread`, never skipped quietly.
  //  - a name the board does not have counts only when it has a pick number;
  //    it is then kept as written and named in `problems`
  //  - a number alone on its line belongs to the next player the board has;
  //    failing that, to the only name before the next number
  // opts: teams, rounds, format, reversalRound, mySlot, startPick (for lists
  // without numbers), isPlayer(name) -> true for a board player (without it
  // no unnumbered line can be read), prev (the
  // message so far: a later paste adds to it, pick by pick).
  function pasteParse(text, opts = {}) {
    const teams = opts.teams || 12;
    const rounds = opts.rounds || 16;
    const format = opts.format || 'snake';
    // A bare surname is never taken as a player: the app's matcher would pick
    // the first one on the board who has it.
    const isPlayer = n => /\S\s+\S/.test(String(n).trim()) && Boolean(opts.isPlayer && opts.isPlayer(n));
    const unread = [];
    const byPick = new Map(((opts.prev && opts.prev.picks) || []).map(p => [p.pick, p]));
    const fresh = new Set();
    let round = 0;
    let next = opts.startPick || 1;
    let cols = null;
    let pending = null;        // a pick number alone on its line: {n, line, text, tries}
    let latest = null;         // the pick just read; "RB" or "ATL" on the next lines describe it
    const problems = [];
    const used = new Set();
    const report = (line, t, why) => unread.push({ line, text: t.slice(0, 120), why });
    const toOverall = (rd, p) => (p > teams ? p : (rd - 1) * teams + p);
    const dotted = c => { const m = /^#?(\d{1,2})\.(\d{1,2})$/.exec(String(c || '').trim()); return m ? toOverall(+m[1], +m[2]) : null; };

    function take(n, found, line, t) {
      if (n > teams * rounds) return report(line, t, `pick ${n} is past the end of a ${teams}-team, ${rounds}-round draft`);
      if (fresh.has(n)) return report(line, t, `pick ${n} is already used by an earlier line`);
      next = n + 1;
      if (used.has(fold(found.name))) return report(line, t, `${found.name} is already on an earlier line`);
      fresh.add(n);
      used.add(fold(found.name));
      const slot = (opts.owners && opts.owners[n - 1]) || seatForPick(n, teams, format, opts.reversalRound || 0);
      latest = Object.assign(place(n, teams), { slot, name: found.name, pos: found.pos || null, team: found.team || null, playerId: null, keeper: false });
      byPick.set(n, latest);
      if (!found.known && latest.pos !== 'K') problems.push(`Pick ${n}: "${found.name}" is not a player on this board. Kept as written.`);
    }
    // The lines under a lone number are over and none was a board player.
    function settle() {
      if (!pending) return;
      const p = pending;
      pending = null;
      if (p.tries.length === 1) { take(p.n, p.tries[0].found, p.tries[0].line, p.tries[0].text); return; }
      next = p.n + 1;
      report(p.line, p.text, 'a pick number with no player the board has');
      for (const x of p.tries) report(x.line, x.text, 'not a player on this board');
    }

    String(text || '').split(/\r?\n/).forEach((line, i) => {
      const t = line.replace(/\u00a0/g, ' ').trim();
      if (!t) return;
      const head = /^round\s*(\d{1,2})\b[\s:–—-]*(?:picks?)?$/i.exec(t);
      if (head) { settle(); round = Number(head[1]); return; }
      const alone = /^(?:pick\s*)?#?(\d{1,3})[.):]?$/i.exec(t);
      if (alone || dotted(t)) {
        settle();
        pending = { n: dotted(t) || (round ? toOverall(round, +alone[1]) : +alone[1]), line: i + 1, text: t, tries: [] };
        latest = null;
        return;
      }
      let cells = t.split(t.includes('\t') ? '\t' : t.includes('|') ? '|' : ',').map(c => c.replace(/^"|"$/g, '').trim());
      const heading = cells.map(c => c.toLowerCase());
      if (cells.length > 1 && heading.some(c => /^(player|name|player name)$/.test(c))) {
        const at = re => heading.findIndex(c => re.test(c));
        cols = { name: at(/^(player|name|player name)$/), round: at(/^(round|rd|rnd)$/), pick: at(/^(pick|pick #|pick no\.?|pk)$/),
          overall: at(/^(overall|ovr|overall pick|#|no\.?)$/), pos: at(/^(pos|position)$/), team: at(/^(nfl|nfl team|pro team)$/) };
        return;
      }
      const fail = why => report(i + 1, t, why);

      let n = null;
      let found = null;
      if (cols && cells.length > cols.name) {
        const num = k => (cols[k] >= 0 ? parseInt(cells[cols[k]], 10) || null : null);
        n = dotted(cells[cols.overall]) || dotted(cells[cols.pick]) || num('overall') || (num('pick') ? (num('round') ? toOverall(num('round'), num('pick')) : num('pick')) : null);
        found = readName(cells[cols.name], isPlayer);
        if (found) {
          if (cols.pos >= 0) found.pos = pos1(cells[cols.pos]) || found.pos;
          if (cols.team >= 0) found.team = teamCode(cells[cols.team]) || found.team;
          if (found.pos === 'DST') found = Object.assign(found, defenseName(found.name) || defenseName(found.team) || {});
        }
      } else {
        // The pick number at the start of the line, most explicit form first.
        let rest = t;
        let m;
        if ((m = /^(?:round|rd|r)\.?\s*(\d{1,2})[\s,.:·-]*(?:pick|pk|p)\.?\s*(\d{1,3})\b[\s.):,–—-]*/i.exec(rest))) n = toOverall(+m[1], +m[2]);
        else if ((m = /^(\d{1,2})\.(\d{1,2})\b[\s.):,|–—-]*/.exec(rest))) n = toOverall(+m[1], +m[2]);
        else if ((m = /^(?:pick\s*)?#?(\d{1,3})(?=[\s.):,|–—-])[\s.):,|–—-]*/i.exec(rest))) n = round ? toOverall(round, +m[1]) : +m[1];
        if (m) rest = rest.slice(m[0].length);
        // "Robinson, Bijan" before commas are taken as separators.
        const flip = /^([A-Za-z][\w.'’ -]*?),\s*([A-Z][\w.'’-]*)(.*)$/.exec(rest);
        if (flip && !pos1(flip[2]) && !teamCode(flip[2]) && !isPlayer(flip[1]) && isPlayer(`${flip[2]} ${flip[1]}`)) rest = `${flip[2]} ${flip[1]}${flip[3]}`;
        const all = rest.split(/\t|\||,|;|\s{2,}|\s[-–—]\s|[()[\]]/).map(c => c.trim()).filter(Boolean);
        const names = [];
        let pos = null;
        let team = null;
        for (const c of all) {
          const bits = c.split(/\s+/);
          if (/^[\d.:#$]+$/.test(c)) continue;
          if (bits.every(b => pos1(b) || teamCode(b))) {      // "RB", "ATL", "RB ATL"
            for (const b of bits) { if (pos1(b)) pos = pos || pos1(b); else team = team || teamCode(b); }
            continue;
          }
          const r = readName(c, isPlayer);
          if (r) names.push(r);
        }
        const known = names.filter(x => x.known);
        const pickFrom = known.length ? known : names;
        if (pickFrom.length === 1) {
          found = pickFrom[0];
          found.pos = found.pos || pos;
          found.team = found.team || team;
        } else if (!names.length && !n && (pos || team)) {      // "RB", "ATL" on a line of their own
          const about = pending ? (pending.tries[pending.tries.length - 1] || {}).found : latest;
          const isDefense = pos === 'DST' && team && !(about && about.pos === 'DST');
          if (about && !isDefense && (!pos || !about.pos || about.pos === pos) && (!team || !about.team || about.team === team)) {
            about.pos = about.pos || pos;
            about.team = about.team || team;
            return;
          }
          if (pos === 'DST' && team) found = Object.assign({ pos, known: true }, defenseName(team));
        } else if (!names.length && pos === 'DST' && team) found = Object.assign({ pos, known: true }, defenseName(team));
        else if (pickFrom.length > 1) {
          fail(`${pickFrom.length} possible names on this line: ${pickFrom.map(x => x.name).join(' / ')}`);
          if (n) next = n + 1;
          return;
        }
      }
      if (n) settle();
      if (!found) { fail('no player name found'); if (n) next = n + 1; return; }
      if (!n && !found.known) {
        if (pending) pending.tries.push({ found, line: i + 1, text: t });
        else if (found.pos) fail(`not a player on this board: pick ${next++} is left open. Put the pick number in front to keep the name`);
        else fail('not a player on this board, and no pick number');
        return;
      }
      if (!n && pending) {        // the board player the lone number was for
        n = pending.n;
        for (const x of pending.tries) report(x.line, x.text, 'not a player on this board');
        pending = null;
      }
      take(n || next, found, i + 1, t);
    });
    settle();
    unread.sort((x, y) => x.line - y.line);
    // A player pasted again under a new number has moved: the old entry goes.
    const newNames = new Set([...fresh].map(n => fold(byPick.get(n).name)));
    for (const [n, p] of byPick) if (!fresh.has(n) && newNames.has(fold(p.name))) byPick.delete(n);
    const picks = [...byPick.values()].sort((a, b) => a.pick - b.pick);
    return { schema: SCHEMA, site: opts.site || null, draftId: null, via: 'paste', status: picks.length >= teams * rounds ? 'complete' : 'live',
      season: null, format, reversalRound: opts.reversalRound || 0, teams, rounds, scoring: null, starters: null, picks, owners: null,
      mySlot: opts.mySlot >= 1 && opts.mySlot <= teams ? opts.mySlot : null, unsupported: [], problems, unread };
  }

  // One cell -> {name, pos, team, known} or null. Takes "RB", "ATL" and
  // "ATL - RB" off the end ("Bijan Robinson ATL RB") but never into the name.
  function readName(cell, isPlayer) {
    const c = String(cell || '').replace(/\s+/g, ' ').trim();
    if (!c || !/[A-Za-z]{2}/.test(c)) return null;
    const saysDefense = /\bD\s*\/\s*ST\b|\bDST\b|\bDEF\b|\bdefense\b/i.test(c);
    const def = defenseName(c);
    if (def && (saysDefense || fold(c) === fold(TEAMS[def.team]))) return { name: def.name, pos: 'DST', team: def.team, known: true };
    const bits = c.split(' ').filter(b => !/^[-–—·•]$/.test(b));
    let pos = null;
    let team = null;
    while (bits.length > 2) {
      const last = bits[bits.length - 1].replace(/[(),]/g, '');
      if (!pos && last === last.toUpperCase() && pos1(last)) pos = pos1(last);
      else if (!team && teamCode(last)) team = teamCode(last);
      else break;
      bits.pop();
    }
    const name = bits.join(' ');
    if (bits.length < 2 || /\d/.test(name)) return isPlayer(name) ? { name, pos, team, known: true } : null;
    return { name, pos, team, known: Boolean(isPlayer(name)) };
  }

  /* --------------------------------------------------- into the app */
  // The payload applyExtMessage() takes. The app's log is a plain ordered
  // list, so the order and the holes are settled here: a pick the source
  // skipped becomes a named hole (the count stays right and the app lists it
  // as unmatched), and a keeper parked on a later pick goes in `kept` until
  // the draft reaches it.
  function toFeed(msg, now) {
    const { picks: _picks, unread: _unread, ...info } = msg;
    if (msg.format === 'auction') return { draft_info: Object.assign({}, info, { updatedAt: now }) };
    const byPick = new Map(msg.picks.map(p => [p.pick, p]));
    let made = msg.picks.reduce((m, p) => (p.keeper ? m : Math.max(m, p.pick)), 0);
    while (byPick.has(made + 1)) made++;
    const list = [];
    for (let n = 1; n <= made; n++) {
      list.push(byPick.get(n) || Object.assign(place(n, msg.teams), { slot: null, name: `(pick ${n} not in the list)`, pos: null, team: null, playerId: null, keeper: false }));
    }
    const kept = msg.picks.filter(p => p.pick > made);
    const mine = p => msg.mySlot && p.slot === msg.mySlot;
    const data = {
      draft_info: Object.assign({}, info, { updatedAt: now }),
      picked_players: { site: msg.site, via: msg.via, authoritative: true, players: list.map(p => p.name), picks: list,
        kept: kept.map(p => ({ name: p.name, pos: p.pos, pick: p.pick, mine: Boolean(mine(p)) })), updatedAt: now },
    };
    if (msg.mySlot) {
      const my = list.filter(mine);
      data.roster_players = { site: msg.site, players: my.map(p => p.name),
        positions: Object.fromEntries(my.filter(p => p.pos).map(p => [p.name, p.pos])), updatedAt: now };
    }
    return data;
  }

  // The same settings in the shape of data/draft_league.json, so the setup
  // card, the lineup check and the pick owners work as they do for ESPN.
  function toLeague(msg) {
    if (!msg || msg.via !== 'api') return null;
    return { source: `${msg.site === 'sleeper' ? 'Sleeper' : msg.site} draft settings`, season: msg.season, draft_type: String(msg.format).toUpperCase(),
      teams: msg.teams, rounds: msg.rounds, scoring_format: msg.scoring, my_slot: msg.mySlot, starters: msg.starters,
      pick_order: Array.from({ length: msg.teams }, (_, i) => i + 1), pick_owners: msg.owners };
  }

  /* --------------------------------------------------------- polling */
  // load() -> Promise<message>. onMessage(message) only for a changed one;
  // onState({state, text, lastOkAt, retryIn}) after every read, state being
  // 'ok' | 'error' | 'stale' | 'done' | 'failed'.
  //  - errors back off 10 s, 20 s, 40 s, 60 s; "too many requests" waits 60 s
  //  - "no such draft" (404) and a bad request stop at once
  //  - a SHORTER list is an undo or an old cached copy (Sleeper's CDN may
  //    hand one out for up to 30 s): it is taken when two reads agree
  //  - after "complete" it reads on for 40 s, since the last picks may lag
  //  - if onMessage throws, that is shown as an error and the same answer is
  //    delivered again on the next read; nothing a callback does stops it
  function createPoller({ load, onMessage, onState = () => {}, interval = 10000, maxWait = 60000, staleAfter = 45000,
    now = () => Date.now(), setTimer = (f, ms) => setTimeout(f, ms), clearTimer = t => clearTimeout(t) }) {
    let timer = null;
    let running = false;
    let busy = false;
    let fails = 0;
    let lastOkAt = null;
    let last = null;
    let shorter = null;
    let doneAt = 0;
    const tell = s => { try { onState(s); } catch (e) { console.error('draft source status:', e); } };
    const wait = ms => { clearTimer(timer); if (running) timer = setTimer(read, ms); };
    async function read() {
      if (!running || busy) return;
      busy = true;
      let msg;
      try { msg = await load(); } catch (e) { busy = false; if (running) failed(e); return; }
      busy = false;
      if (!running) return;
      fails = 0;
      lastOkAt = now();
      const k = JSON.stringify(msg);
      if (last && msg.picks.length < last.count && shorter !== k) {
        shorter = k;
        tell({ state: 'ok', text: 'Fewer picks than before: checking again before removing any', lastOkAt, retryIn: interval });
        wait(interval);
        return;
      }
      shorter = null;
      if (!last || last.k !== k) {
        try { onMessage(msg); } catch (e) {
          console.error('draft source:', e);
          failed(new Error(`The app could not use the picks it got (${e && e.message})`));
          return;
        }
        last = { k, count: msg.picks.length };
      }
      if (msg.format === 'auction') { running = false; tell({ state: 'failed', text: msg.unsupported[0], lastOkAt }); return; }
      if (msg.status !== 'complete') doneAt = 0;
      else if (!doneAt) doneAt = now();
      else if (now() - doneAt >= 40000) { running = false; tell({ state: 'done', text: `Draft complete: ${msg.picks.length} picks`, lastOkAt }); return; }
      tell({ state: 'ok', text: `${msg.picks.length} picks`, lastOkAt, retryIn: interval });
      wait(interval);
    }
    function failed(e) {
      const status = e && e.status;
      if (status === 400 || status === 404) { running = false; tell({ state: 'failed', text: e.message, lastOkAt }); return; }
      fails++;
      const ms = status === 429 ? maxWait : Math.min(maxWait, interval * 2 ** (fails - 1));
      const old = lastOkAt !== null && now() - lastOkAt > staleAfter;
      tell({ state: old ? 'stale' : 'error', text: `${(e && e.message) || 'No answer'}. Trying again in ${Math.round(ms / 1000)} s`, lastOkAt, retryIn: ms });
      wait(ms);
    }
    return {
      start() { if (!running) { running = true; read(); } },
      stop() { running = false; clearTimer(timer); },
      now() { if (running) { clearTimer(timer); read(); } },     // the tab came back into view
    };
  }

  return { SCHEMA, seatForPick, defenseName, formatProblems, toFeed, toLeague, createPoller,
    sleeper: { label: 'Sleeper', parseRef: sleeperRef, parse: sleeperParse, loader: sleeperLoader },
    paste: { label: 'Pasted list', parse: pasteParse } };
})();

if (typeof module !== 'undefined' && module.exports) module.exports = DraftSources;
