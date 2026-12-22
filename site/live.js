/* Live matchup tracking: finding 35's model, running in your browser.
 *
 * Feeds, none of which needs a key or a backend:
 *   - your league        (provider.js: Sleeper or ESPN), scores and lineups
 *   - ESPN scoreboard    (site.api.espn.com, CORS *)  game clock and score
 *   - expected points    (data/live-means.json)       one number per player,
 *                        with its source named. Never ESPN's projections.
 *   - us                 (data/ingame.json)           the model
 *
 * The model, every number of it fitted by
 * engine/league-sim/analysis/ingame_model.py:
 *   points left  = expected points x the share of a game's scoring that is
 *                  still to come at this clock reading, nudged by the real
 *                  game's score (a team that trails throws, one that leads runs)
 *   draw         = how players with that many points left really finished:
 *                  zeros, skew and long tail included, not a bell curve
 *   D/ST         = change from the score showing now, by clock and points
 *                  allowed, because that score starts high and falls
 *   links        = measured correlation between every pair of positions in
 *                  one NFL game, teammates and opponents
 *   win prob     = share of 10k draws you win, ties counted half
 *
 * There is no shrink toward 50%. The old one patched a model that took the
 * gap between two pregame numbers at face value (finding 35).
 */
"use strict";

const Live = (() => {
  const SCOREBOARD =
    "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard";
  const SIMS = 10000;

  let params = null;    // data/ingame.json
  let timer = null;

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };

  async function getJSON(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
    return r.json();
  }

  /* --------------------------------------------------------- the model */

  /* Seconds of regulation left in a player's game. No game means a bye:
     zero, not a full game. Overtime is not regulation; see overtime(). */
  function secondsLeft(game) {
    if (!game || game.state === "post") return 0;
    if (game.state === "pre") return 3600;
    const period = game.period || 1;
    if (period > 4) return 0;
    return Math.min(3600, (4 - period) * 900 + clockSeconds(game));
  }

  function clockSeconds(game) {
    const [m, s] = String(game.clock || "0:00").split(":").map(Number);
    return (m || 0) * 60 + (s || 0);
  }

  /* Share of an overtime period still to come: 0 unless the game is in
     overtime or tied with regulation gone. */
  function overtime(game) {
    if (!game || game.state !== "in") return 0;
    if (game.period > 4) return Math.min(1, clockSeconds(game) / 600);
    return game.period === 4 && clockSeconds(game) === 0
      && game.tied ? 1 : 0;
  }

  /* Linear in a table whose x runs downward from 3600 to 0. */
  function shareLeft(par, secLeft) {
    const i = Math.min(11, Math.floor((3600 - secLeft) / 300));
    const w = (3600 - secLeft) / 300 - i;
    return (1 - w) * par.left[i] + w * par.left[i + 1];
  }

  /* One player's expected rest-of-game points. A D/ST is a change from the
     score showing now, so it can be negative. */
  function remaining(p, par) {
    par = par || params.formats[p.fmt];
    if (!par || !alive(p)) return 0;
    if (p.pos === "DST") return curveMean(curveOf(p, par));
    const share = p.ot ? par.ot * p.ot : shareLeft(par, p.secLeft);
    return Math.max(0.02, share * (par.scale[p.pos] * p.proj
      + (par.margin[p.pos] || 0) * (p.lead || 0) / 10));
  }

  const alive = (p) => !!p.playable && (p.secLeft > 0 || p.ot > 0);

  /* The spread of a player's remaining points, as heights at the params.z
     points of a standard normal. */
  function curveOf(p, par) {
    const n = params.z.length;
    const out = new Float64Array(n);
    if (p.pos === "DST") {
      const D = par.dst;
      const dm = D.slope * (p.proj - D.mbar);
      if (!p.started) {
        for (let i = 0; i < n; i++) out[i] = D.mean + dm + D.pre[i];
        return out;
      }
      const sec = p.ot ? 300 * p.ot : p.secLeft;
      let band = 0;
      while (band < params.bands.length && p.oppPts > params.bands[band]) band++;
      const x = Math.max(1, (3600 - sec) / 300);
      const t = Math.min(11, Math.floor(x)), w = x - t;
      const share = shareLeft(par, sec);
      for (let i = 0; i < n; i++) {
        out[i] = (1 - w) * D.cell[t - 1][band][i] + w * D.cell[t][band][i]
          + share * dm;
      }
      return out;
    }
    const mu = remaining(p, par);
    const nodes = par.mu[p.pos], q = par.q[p.pos];
    let j = 0;
    while (j < nodes.length && nodes[j] <= mu) j++;
    if (j === nodes.length) {               // past the last row: scale it
      const k = mu / nodes[j - 1];
      for (let i = 0; i < n; i++) out[i] = q[j - 1][i] * k;
      return out;
    }
    const lo = j ? nodes[j - 1] : 0;
    const w = (mu - lo) / (nodes[j] - lo);
    for (let i = 0; i < n; i++) {
      out[i] = (j ? (1 - w) * q[j - 1][i] : 0) + w * q[j][i];
    }
    return out;
  }

  /* Mean of a curve: params.zw is each height's weight under the normal. */
  function curveMean(c) {
    let m = 0;
    for (let i = 0; i < c.length; i++) m += c[i] * params.zw[i];
    return m;
  }

  function heightAt(c, z) {
    const Z = params.z, n = Z.length;
    if (z <= Z[0]) return c[0];
    if (z >= Z[n - 1]) return c[n - 1];
    let i = 1;
    while (Z[i] < z) i++;
    const w = (z - Z[i - 1]) / (Z[i] - Z[i - 1]);
    return (1 - w) * c[i - 1] + w * c[i];
  }

  function gauss(rng) {
    let u = 0, v = 0;
    while (u === 0) u = rng();
    while (v === 0) v = rng();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  }

  /* mulberry32: seeded, so the number doesn't jitter between refreshes
     when nothing about the games has actually changed. */
  function seeded(seed) {
    let a = seed >>> 0;
    return () => {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  const ORDER = { QB: 0, RB: 1, WR: 2, TE: 3, K: 4, DST: 5 };
  function linkOf(a, b, table) {
    if (a.gameId !== b.gameId) return 0;
    const [x, y] = ORDER[a.pos] <= ORDER[b.pos] ? [a, b] : [b, a];
    return table[`${x.pos}-${y.pos}-${a.team === b.team ? "own" : "opp"}`] || 0;
  }

  /* Lower-triangular factor of the correlation matrix. If a lineup stacks
     enough linked players that the measured pairs can't all hold at once,
     every link is eased by the same amount until they can. */
  function factor(list, table) {
    const n = list.length;
    for (let ease = 1; ease > 0; ease -= 0.1) {
      const L = Array.from({ length: n }, () => new Float64Array(n));
      let ok = true;
      for (let i = 0; ok && i < n; i++) {
        for (let j = 0; j <= i; j++) {
          let s = i === j ? 1 : ease * linkOf(list[i], list[j], table);
          for (let k = 0; k < j; k++) s -= L[i][k] * L[j][k];
          if (i === j) {
            if (s < 1e-6) { ok = false; break; }
            L[i][i] = Math.sqrt(s);
          } else L[i][j] = s / L[j][j];
        }
      }
      if (ok) return L;
    }
    return Array.from({ length: n }, (_, i) =>
      Float64Array.from({ length: n }, (_, j) => (i === j ? 1 : 0)));
  }

  /* Both lineups are drawn together: a player on one side can be linked to
     a player on the other. Points in a whole-point league are rounded, so
     ties happen as often as they really do. */
  function winProbability(mine, theirs, sims = SIMS) {
    const all = mine.map(p => [p, 1]).concat(theirs.map(p => [p, -1]));
    const live = all.filter(([p]) => alive(p));
    const list = live.map(([p]) => p);
    const fmt = (all[0] && all[0][0].fmt) || "std";
    const par = params.formats[fmt];
    const whole = fmt === "stdw";
    const n = list.length;

    const nowMine = mine.reduce((s, p) => s + p.scored, 0);
    const nowTheirs = theirs.reduce((s, p) => s + p.scored, 0);
    const out = { nowMine, nowTheirs, left: n,
                  projMine: nowMine, projTheirs: nowTheirs };
    const lead = nowMine - nowTheirs;
    const point = (d) => (d > 1e-6 ? 1 : d < -1e-6 ? 0 : 0.5);
    if (!n) return { ...out, p: point(lead), lo: lead, hi: lead };

    const curves = list.map(p => curveOf(p, par));
    const L = factor(list, par.corr);
    const rng = seeded(1234567);
    const z = new Float64Array(n);
    const margins = new Float64Array(sims);
    let wins = 0, sumMine = 0, sumTheirs = 0;
    for (let s = 0; s < sims; s++) {
      /* every draw is followed by its mirror image, which cancels most of
         the luck in one fixed set of 10,000 */
      for (let i = 0; i < n; i++) z[i] = s % 2 ? -z[i] : gauss(rng);
      let diff = lead;
      for (let i = 0; i < n; i++) {
        let e = 0;
        for (let k = 0; k <= i; k++) e += L[i][k] * z[k];
        let r = heightAt(curves[i], e);
        if (whole) r = Math.round(r);
        diff += live[i][1] * r;
        if (live[i][1] > 0) sumMine += r; else sumTheirs += r;
      }
      margins[s] = diff;
      wins += point(diff);
    }
    margins.sort();
    return {
      ...out, p: wins / sims,
      projMine: nowMine + sumMine / sims, projTheirs: nowTheirs + sumTheirs / sims,
      lo: margins[Math.floor(sims * 0.1)], hi: margins[Math.floor(sims * 0.9)],
    };
  }

  /* What gets printed. Never surer than the test seasons support: the most
     confident calls there were right `display[1]` of the time. */
  function percentText(wp) {
    if (!wp.left) return wp.p === 1 ? "Won" : wp.p === 0 ? "Lost" : "Tied";
    const [lo, hi] = params.display.map(v => Math.round(v * 100));
    const v = Math.round(wp.p * 100);
    return v > hi ? `>${hi}%` : v < lo ? `<${lo}%` : `${v}%`;
  }

  /* With one player left in the whole matchup, the points that decide it. */
  function lastOne(mine, theirs) {
    const m = mine.filter(alive), o = theirs.filter(alive);
    if (m.length + o.length !== 1) return null;
    const p = m[0] || o[0];
    const sum = (l) => l.reduce((s, q) => s + q.scored, 0);
    const behind = m.length ? sum(theirs) - sum(mine) : sum(mine) - sum(theirs);
    return { name: p.name, behind };
  }

  /* Can these players fill these slots? Strict slots first, then flexes. */
  function legal(list, slots) {
    const flex = Provider.FLEX || {};
    const pos = list.map(p => p.pos);
    const need = (slots || []).slice().sort((a, b) =>
      (flex[a] || [a]).length - (flex[b] || [b]).length);
    if (need.length < pos.length) return false;
    for (const s of need) {
      const i = pos.findIndex(x => (flex[s] || [s]).includes(x));
      if (i >= 0) pos.splice(i, 1);
    }
    return pos.length === 0;
  }

  /* The one bench swap, both players still to kick off, that helps most. */
  function bestSwap(mine, bench, theirs, base, slots) {
    let best = null;
    const idle = (p) => p.playable && !p.started && p.secLeft > 0;
    const open = (p) => !p.started && !(p.game && p.game.state !== "pre");
    for (const b of bench.filter(idle)) {
      mine.forEach((s, i) => {
        const next = mine.map((q, j) => (j === i ? b : q));
        if (!open(s) || (s.pos !== b.pos && !legal(next, slots))) return;
        const w = winProbability(next, theirs);
        if (!best || w.p > best.p) best = { in: b.name, out: s.name, p: w.p };
      });
    }
    /* under two points is inside the simulation's own noise */
    return best && best.p - base >= 0.02 ? best : null;
  }

  /* ------------------------------------------------------------- feeds */

  async function loadParams() {
    if (!params) params = await getJSON("data/ingame.json");
    if (!params.formats) throw new Error("ingame.json has no model in it");
  }

  /* The scoreboard for a specific week, so that looking at Sunday's
     matchup on a Tuesday doesn't read last week's clock. It also hands
     us the bye teams outright, which beats inferring them from who's
     missing. */
  async function loadGames(season, week) {
    const d = await getJSON(
      `${SCOREBOARD}?week=${week}&seasontype=2&dates=${season}`);
    const byTeam = {};
    for (const e of d.events || []) {
      const c = (e.competitions || [])[0];
      if (!c) continue;
      const st = c.status || {};
      const g = {
        id: e.id,
        state: (st.type || {}).state || "pre",
        clock: st.displayClock,
        period: st.period,
        off: /POSTPONED|CANCELED|FORFEIT/.test((st.type || {}).name || ""),
        points: {},
      };
      for (const t of c.competitors || []) {
        byTeam[t.team.abbreviation] = g;
        g.points[t.team.abbreviation] = Number(t.score) || 0;
      }
      const pts = Object.values(g.points);
      g.tied = pts.length === 2 && pts[0] === pts[1];
    }
    const bye = new Set(((d.week || {}).teamsOnBye || []).map(t => t.abbreviation));
    /* If the scoreboard came back thin, we can't tell a bye from a
       missing game, so don't let it zero anyone out. */
    const trustworthy = Object.keys(byTeam).length >= 20;
    return { byTeam, bye, trustworthy };
  }

  /* Expected points for one week, {source, built, players: {key: {fmt: n}}},
     written by research/live-win-prob/means_file.py. The slot does not care
     where the number came from: consensus rank, own scoring, or market props
     if a permitted source is added. On this machine the ranked version is
     read first; it is not published. */
  async function loadMeans(season, week) {
    const local = ["localhost", "127.0.0.1"].includes(location.hostname)
      ? ["../research/live-win-prob/cache/live-means.json"] : [];
    for (const url of local.concat(["data/live-means.json"])) {
      const d = await getJSON(url).catch(() => null);
      if (d && String(d.season) === String(season) && d.week === week) return d;
    }
    return null;
  }

  /* Whole points per 25/10/10 yards, or decimals? ESPN's settings say. */
  async function wholePoints(ctx) {
    if (ctx.wholePoints !== undefined) return ctx.wholePoints;
    if (ctx.kind !== "espn") return false;
    const d = await Espn.league(ctx.leagueId, ctx.season, ["mSettings"]);
    const items = ((d.settings || {}).scoringSettings || {}).scoringItems || [];
    return items.some(i => i.statId === 28 && i.points)
      && !items.some(i => i.statId === 24 && i.points);
  }

  /* The outside feeds, behind one seam. live-demo.html swaps them for a
     fixture so these pages can be worked on in August instead of only on a
     Sunday afternoon in November. */
  const feeds = { games: loadGames, league: (cfg) => Provider.load(cfg, true),
                  means: loadMeans, whole: wholePoints };

  /* ---------------------------------------------------------- assembly */

  // Leagues and the scoreboard spell three teams differently; use the scoreboard's.
  const TEAM_FIX = { LA: "LAR", WAS: "WSH", JAC: "JAX" };
  const keyOf = (info) => (info.pos === "DST"
    ? `${TEAM_FIX[info.team] || info.team}|DST`
    : `${String(info.name).toLowerCase().replace(/[^a-z ]/g, "")
        .replace(/ (jr|sr|ii|iii|iv|v)$/, "").replace(/ /g, "")}|${info.pos}`);

  /* Players in the shape the model wants. Anyone who cannot score is marked
     unplayable rather than handed a stand-in number. A player the expected-
     points file doesn't rank gets what unranked players average, and says so. */
  function playersOf(ids, ctx, games, means, fmt) {
    return ids.map((id) => {
      const info = ctx.players[id] || { name: `#${id}`, pos: "WR", team: null };
      const team = TEAM_FIX[info.team] || info.team;
      const game = team ? games.byTeam[team] : null;
      const onBye = team ? games.bye.has(team) : false;
      const ruledOut = ["O", "IR", "SUSP", "Out"].includes(info.inj)
        && !(game && game.state === "post");      // he played; it's just final
      const row = means && (means.players || {})[keyOf(info)];
      const base = ((params.means || {})[fmt] || {})[info.pos];

      let why = null;
      if (onBye) why = "on bye";
      else if (!team) why = "no NFL team";
      else if (game && game.off) why = "game postponed";
      else if (ruledOut) why = "ruled out";
      else if (!base) why = "position not modelled";
      else if (!game && games.trustworthy) why = "no game this week";

      const mean = row && typeof row[fmt] === "number" ? row[fmt] : null;
      return {
        id, name: info.name, pos: info.pos, team, inj: info.inj,
        fmt, game, gameId: game ? game.id : `none-${team || id}`,
        started: !!game && game.state !== "pre",
        secLeft: why ? 0 : game ? secondsLeft(game) : 3600,
        ot: why ? 0 : overtime(game),
        oppPts: game && game.points ? Number((Object.entries(game.points)
          .find(([t]) => t !== team) || [0, 0])[1]) : 0,
        lead: game && game.points && game.state === "in"
          ? 2 * (game.points[team] || 0)
            - Object.values(game.points).reduce((s, v) => s + v, 0) : 0,
        scored: ctx.live[id] || 0,
        proj: mean !== null ? mean : base ? base.unranked : 0,
        unranked: mean === null && !why,
        playable: !why,
        why,
      };
    });
  }

  function lineupOf(team, ctx, games, means, fmt) {
    return playersOf(team.starters || [], ctx, games, means,
                     fmt || formatOf(ctx, false));
  }

  /* The model is fitted per scoring format. Whole-point scoring only exists
     for standard; half and full PPR use the decimal fit. */
  const formatOf = (ctx, whole) =>
    (ctx.scoring === "std" ? (whole ? "stdw" : "std") : ctx.scoring);

  /* ------------------------------------------------------------ render */

  function probColor(p) {
    if (p >= 0.65) return "var(--green)";
    if (p <= 0.35) return "var(--red)";
    return "var(--yellow)";
  }

  function playerRow(p) {
    const row = el("div", "live-player" + (p.playable ? "" : " is-dark"));
    row.append(el("span", `live-pos pos-${(p.pos || "wr").toLowerCase()}`, p.pos));
    const name = el("div", "live-name");
    name.append(el("span", "", p.name));
    const st = el("span", "live-gamestate");
    if (p.why) st.textContent = p.why;
    else if (!p.game) st.textContent = "no game";
    else if (p.game.state === "pre") st.textContent = "yet to play";
    else if (p.game.state === "post") st.textContent = "final";
    else if (p.game.period > 4) st.textContent = `OT ${p.game.clock}`;
    else st.textContent = `Q${p.game.period} ${p.game.clock}, `
      + `${Math.ceil(p.secLeft / 60)} min left`;
    if (p.game && p.game.state === "in" && !p.why) st.classList.add("is-live");
    name.append(st);
    row.append(name);
    row.append(el("div", "live-score", p.scored.toFixed(1)));
    const rest = p.noMeans ? 0 : remaining(p);
    const rem = el("div", "live-rem", Math.abs(rest) > 0.05
      ? `${rest > 0 ? "+" : "−"}${Math.abs(rest).toFixed(1)}` : "—");
    rem.title = p.why
      ? Copy.fill("matchup.tip.no-remaining", { why: p.why })
      : Copy.text("matchup.tip.remaining");
    row.append(rem);
    return row;
  }

  function renderMatchup(root, d) {
    root.innerHTML = "";
    const { week, mine, opp, mineName, oppName, wp } = d;

    const head = el("div", "live-head");
    const pct = el("div", "live-prob");
    pct.style.color = wp.p === null ? "" : probColor(wp.p);
    pct.textContent = wp.p === null ? "—" : percentText(wp);
    const lab = el("div", "live-prob-label");
    if (wp.p === null) {
      lab.append(el("div", "dim", Copy.fill("matchup.no-means", { week })));
    } else if (wp.left) {
      lab.append(el("div", "", Copy.text("matchup.prob.label")));
      lab.append(el("div", "dim", Copy.fill("matchup.prob.caveat",
        { source: d.means.source, built: d.means.built })));
    }
    head.append(pct, lab);
    root.append(head);

    const bar = el("div", "live-bar");
    const fill = el("div", "live-bar-fill");
    if (wp.p !== null) {
      fill.style.width = `${Math.round(wp.p * 100)}%`;
      fill.style.background = probColor(wp.p);
      bar.append(fill);
      root.append(bar);
    }

    const score = el("div", "live-scoreline");
    for (const [name, now, proj] of [[mineName, wp.nowMine, wp.projMine],
                                     [oppName, wp.nowTheirs, wp.projTheirs]]) {
      const box = el("div", "live-team");
      box.append(el("div", "live-team-name", name));
      box.append(el("div", "live-team-now", now.toFixed(1)));
      if (wp.p !== null && wp.left) {
        box.append(el("div", "dim", `average finish ${proj.toFixed(1)}`));
      }
      score.append(box);
    }
    root.append(score);

    const yetToPlay = mine.filter(p => p.playable && !p.started).length;
    const signed = (v) => `${v > 0 ? "+" : ""}${v.toFixed(0)}`;
    if (wp.p !== null && wp.left) {
      root.append(el("p", "dim live-note", Copy.fill("matchup.note", {
        week, n: yetToPlay, have: yetToPlay === 1 ? "has" : "have",
        lo: signed(wp.lo), hi: signed(wp.hi),
      })));
    }
    if (d.last && d.last.behind >= 0) {
      root.append(el("p", "dim live-note", Copy.fill("matchup.need", {
        name: d.last.name, n: d.last.behind.toFixed(1).replace(/\.0$/, "") })));
    }
    if (d.swap) {
      root.append(el("p", "dim live-note", Copy.fill("matchup.swap", {
        in: d.swap.in, out: d.swap.out, p: percentText({ p: d.swap.p, left: 1 }) })));
    }

    /* Say out loud who the model is writing off, rather than letting a
       bye-week starter quietly count for nothing. */
    const dead = mine.concat(opp).filter(p => p.why);
    if (dead.length) {
      root.append(el("p", "dim live-note", Copy.fill("matchup.dead", {
        names: dead.map(p => `${p.name} (${p.why})`).join(", "),
      })));
    }
    const guessed = mine.concat(opp).filter(p => p.unranked && alive(p));
    if (wp.p !== null && guessed.length) {
      root.append(el("p", "dim live-note", Copy.fill("matchup.unranked", {
        names: guessed.map(p => p.name).join(", "),
      })));
    }

    const cols = el("div", "live-cols");
    for (const [name, side] of [[mineName, mine], [oppName, opp]]) {
      const col = el("div", "live-col");
      const h = el("div", "live-col-head");
      h.append(el("span", "", name), el("span", "dim", "now / left"));
      col.append(h);
      for (const p of side) col.append(playerRow(p));
      cols.append(col);
    }
    root.append(cols);
  }

  /* ------------------------------------------------------------- flow */

  async function refresh(root, cfg) {
    const ctx = await feeds.league(cfg);
    if (!ctx.myTeam) {
      root.innerHTML = "";
      root.append(el("p", "dim", Copy.text("matchup.no-team")));
      return;
    }
    if (!ctx.opponent) {
      root.innerHTML = "";
      root.append(el("p", "dim",
        Copy.fill("matchup.no-opponent", { week: ctx.week })));
      return;
    }
    const [games, means, whole] = await Promise.all([
      feeds.games(ctx.season, ctx.week), feeds.means(ctx.season, ctx.week),
      feeds.whole(ctx)]);
    const fmt = formatOf(ctx, whole);
    const mine = lineupOf(ctx.myTeam, ctx, games, means, fmt);
    const opp = lineupOf(ctx.opponent, ctx, games, means, fmt);
    /* Without expected points there is no percentage: scores only. */
    const total = (l) => l.reduce((s, p) => s + p.scored, 0);
    let wp = { p: null, nowMine: total(mine), nowTheirs: total(opp) };
    if (means || !mine.concat(opp).some(alive)) wp = winProbability(mine, opp);
    else mine.concat(opp).forEach(p => { p.noMeans = true; });
    const starting = new Set(ctx.myTeam.starters);
    const bench = means ? playersOf((ctx.myTeam.players || [])
      .filter(id => !starting.has(id)), ctx, games, means, fmt)
      .filter(p => !p.unranked) : [];
    renderMatchup(root, {
      week: ctx.week, mine, opp, means, wp,
      mineName: ctx.myTeam.name, oppName: ctx.opponent.name,
      last: lastOne(mine, opp),
      swap: wp.p === null ? null : bestSwap(mine, bench, opp, wp.p, ctx.slots),
    });
  }

  function startPolling(root, cfg) {
    if (timer) clearInterval(timer);
    const tick = () => refresh(root, cfg).catch(e => {
      console.error(e);
      root.innerHTML = "";
      root.append(el("p", "load-error",
        Copy.fill("matchup.error", { error: e.message })));
    });
    tick();
    timer = setInterval(tick, 60000);   // a minute is plenty; the clock is the model
  }

  function stopPolling() {
    if (timer) clearInterval(timer);
    timer = null;
  }

  const init = () => loadParams();

  return { init, startPolling, stopPolling, feeds, lineupOf,
           /* exported for the node tests and the console */
           _model: { remaining, secondsLeft, overtime, shareLeft, curveOf,
                     curveMean, factor, winProbability, percentText, lastOne,
                     bestSwap, legal, keyOf, setParams: (p) => { params = p; } } };
})();
