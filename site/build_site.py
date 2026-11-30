"""Build the static site's data files from repo outputs.

Season: the draft-day pages describe the draft season S, which is the
board's season (data/ranks/SOURCES.json `season`, else the year of its
fetched_at), the same season webapp/build_data.py stamps on the draft
tool. Every season-named input below is looked up from S, never from a
year written in this file; a missing file falls back to the newest
earlier season's file with a WARNING line (engine/draft_board.py
season_file). The weekly page takes its season from
data/weekly/latest.json.

Inputs (all tracked in the repo; MKT = engine/league-sim/data/market):
- MKT/implied_<S>.csv + MKT/games.csv (season S)  -> preseason.json (K, D/ST)
- data/weekly/latest.json (fallback: games.csv,
  season S week 1)                                -> weekly.json
- site/posts/NN-*.md + findings/NN-*.md           -> blog.json
- site/plan.md, site/cheatsheet.md                -> plan.json, cheatsheet.json
- site/copy.md                                    -> copy.json ({{season}},
  {{last_season}} and {{posts}} filled in here)
- MKT/ingame_params.json                          -> ingame.json
Retired builders kept for a future model (not written): model_board_<S>*,
adp_<S>, player_teams_<S>, opportunity_<S-1>, rookie_board_<S>,
implied_<S> -> board/rookies/market.

No Buy/Fade marks. The owner removed them from the product on 2026-11-30
(finding 42: the stat-rule marks do not beat draft price), so nothing
here reads findings_marks_*.csv and no output carries a `marks` field.

site/posts/ holds the reader-facing rewrites of the research findings in
engine/league-sim/findings/ (same filenames; the research docs are the
record, the posts are the articles). A finding without a post is skipped
with a warning, unless it is listed in UNPUBLISHED.

Sync check. site/post_sync.json records, for every post and for plan.md,
cheatsheet.md and copy.md, one sha256 over the unit's own text plus every
finding it cites (a post's own finding, every #/blog/ link, every plan
@why). Any edit to the unit or to a cited finding since the last
`--mark-synced` is reported in a loud WARNING block. `--mark-synced` is a
human assertion that the unit was read beside those findings and agrees
with them; the tool cannot verify that, only notice change after it. The
one mechanical content check is the numbers list: figures in a sentence
that cites a finding (a plan rule against its @why, a cheat-sheet bullet
against its links) that do not occur in the cited finding's text. It has
false alarms (reworded or derived numbers) and only ever warns;
`--numbers` prints it.

Strict mode (`--strict`) exits 1 on any unsynced unit, or when the
site's season disagrees with the draft tool's bundle or any season file
fell back to an earlier season. build_deploy.py runs strict when run by
hand and not in a Cloudflare Pages build (CF_PAGES=1) or with
--no-strict, so automatic deploys are never blocked. The scheduled weekly build
(.github/workflows/weekly.yml) stays on warn on purpose: it commits the
in-season weekly data, and a finding edited mid-week must not stop the
weekly board from updating; the warning shows in its log.

Run: python3 site/build_site.py [--strict]   (stdlib only; re-run after
     any model refresh or new finding)
     python3 site/build_site.py --numbers
     python3 site/build_site.py --mark-synced <post stem | page:plan.md>... | all
     (only after reading the unit beside every finding it cites)
"""
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
MKT_REL = "engine/league-sim/data/market"
MKT = ROOT / MKT_REL
FINDINGS = ROOT / "engine" / "league-sim" / "findings"
POSTS = SITE / "posts"
RANKS = ROOT / "data" / "ranks"
GITHUB_BLOB = "https://github.com/Zinkelburger/Fantasy-Football-Tool/blob/main"

sys.path.insert(0, str(ROOT / "engine"))
import draft_board as dbd                                   # noqa: E402

# Findings that deliberately have no site post (the build would otherwise
# warn that they are missing). The owner can ask for a post later.
UNPUBLISHED = {
    "40-receiver-route-mix",                # external research, not replicated
    "41-receiver-opportunity-and-scheme",   # descriptive reproduction, no advice
    "43-room-reach-by-round",    # "deliberately not published to the site"
}

# Post <-> finding sync record: for each post, the sha256 of its finding's
# file as it stood when the post was last brought in line with it. A
# finding edited since then (a relabel, a withdrawn claim) leaves the
# hand-written post behind; the build says so loudly, `--strict` and the
# site tests fail on it. After resyncing a post, record it with
#   python3 site/build_site.py --mark-synced 22-waiver-wire-reality
SYNC = SITE / "post_sync.json"


def draft_season():
    """The draft season S the draft-day pages describe: the board's
    season from data/ranks/SOURCES.json, else the newest season that has
    an implied_<season>.csv. None if neither exists."""
    s = dbd.board_season(dbd.load_rank_sources(str(RANKS)))
    if s:
        return s
    _, used, _ = dbd.season_file(str(ROOT), f"{MKT_REL}/implied_{{season}}.csv", None)
    return used


def season_path(template, season):
    """(path, season used) for a season-named market file such as
    "implied_{season}.csv": `season`'s file, else the newest earlier
    season's with a WARNING, else the (missing) wanted path."""
    rel, used, warn = dbd.season_file(str(ROOT), f"{MKT_REL}/{template}", season)
    if warn:
        print(f"  WARNING: {warn}")
        SEASON_FALLBACKS.append(warn)
    return ROOT / rel, used

TEAMS = {
    "ARI": "Cardinals", "ATL": "Falcons", "BAL": "Ravens", "BUF": "Bills",
    "CAR": "Panthers", "CHI": "Bears", "CIN": "Bengals", "CLE": "Browns",
    "DAL": "Cowboys", "DEN": "Broncos", "DET": "Lions", "GB": "Packers",
    "HOU": "Texans", "IND": "Colts", "JAX": "Jaguars", "KC": "Chiefs",
    "LA": "Rams", "LAC": "Chargers", "LV": "Raiders", "MIA": "Dolphins",
    "MIN": "Vikings", "NE": "Patriots", "NO": "Saints", "NYG": "Giants",
    "NYJ": "Jets", "PHI": "Eagles", "PIT": "Steelers", "SEA": "Seahawks",
    "SF": "49ers", "TB": "Buccaneers", "TEN": "Titans", "WAS": "Commanders",
}


# ------------------------------------------------------- markdown -> html
def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def inline(s):
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    # images before links — ![alt](src) would otherwise match the link
    # rule and render as a stray "!" in front of an anchor
    s = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)",
               r'<img src="\2" alt="\1" loading="lazy">', s)
    # Non-greedy rather than [^*]+: a bold span may contain an italic
    # one ("**The opening *is* the plan.**"), and forbidding every inner
    # asterisk left those printed raw.
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*([^*\s][^*]*)\*(?!\*)", r"<em>\1</em>", s)
    # a link into our own SPA (#/blog/…) must not open a new tab; only
    # links that leave the site get target="_blank"
    s = re.sub(r"\[([^\]]+)\]\((#[^)]+)\)", r'<a href="\2">\1</a>', s)
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)",
               r'<a href="\2" target="_blank" rel="noopener">\1</a>', s)
    return s


def md2html(md):
    out, para, table, item, ul, ol, code = [], [], [], [], False, False, False

    def flush_para():
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para.clear()

    # A bullet is buffered whole and marked up once, the same way a
    # paragraph is. Marking up each line as it arrived meant any span
    # that wrapped — "**Never reach for a tight end, and never shop for
    # one in rounds 5 to / 9.**" — had its opener and its closer on
    # different lines, so neither matched and both asterisks were
    # printed at the reader.
    def flush_item():
        if item:
            out.append("<li>" + inline(" ".join(item)) + "</li>")
            item.clear()

    def flush_table():
        if not table:
            return
        # Drop the |---|---| separator, and only that. A deliberately
        # blank header (| | |, used by the two-column stat tables) is made
        # of the same characters minus the dash, and dropping it too would
        # promote the first row of data into the header.
        head, *rows = [r for r in table
                       if not re.match(r"^\|[\s:|-]*-[\s:|-]*\|$", r)]
        def cells(r):
            return [c.strip() for c in r.strip("|").split("|")]
        h = "".join(f"<th>{inline(c)}</th>" for c in cells(head))
        b = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>"
                                     for c in cells(r)) + "</tr>"
                    for r in rows)
        out.append(f'<div class="tbl"><table><thead><tr>{h}</tr></thead>'
                   f"<tbody>{b}</tbody></table></div>")
        table.clear()

    def close_lists():
        nonlocal ul, ol
        flush_item()
        if ul:
            out.append("</ul>"); ul = False
        if ol:
            out.append("</ol>"); ol = False

    for raw in md.splitlines():
        line = esc(raw.rstrip())
        if line.startswith("```"):
            flush_para(); flush_table(); close_lists()
            out.append("<pre>" if not code else "</pre>")
            code = not code
            continue
        if code:
            out.append(raw if raw == esc(raw) else esc(raw))
            continue
        if line.startswith("|"):
            flush_para(); close_lists()
            table.append(line)
            continue
        flush_table()
        m = re.match(r"^(#{1,4})\s+(.*)", line)
        if m:
            flush_para(); close_lists()
            n = len(m.group(1))
            out.append(f"<h{n}>{inline(m.group(2))}</h{n}>")
            continue
        if re.match(r"^-{3,}$", line):
            flush_para(); close_lists()
            out.append("<hr>")
            continue
        m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", line)
        if m:
            # an image alone on a line is a figure; its alt doubles as
            # the visible caption so the chart's point survives for a
            # reader who can't see it
            flush_para(); close_lists()
            out.append(f'<figure><img src="{m.group(2)}" '
                       f'alt="{m.group(1)}" loading="lazy">'
                       f"<figcaption>{inline(m.group(1))}</figcaption>"
                       "</figure>")
            continue
        m = re.match(r"^[-*]\s+(.*)", line)
        if m:
            flush_para(); flush_item()
            if not ul:
                if ol:
                    out.append("</ol>"); ol = False
                out.append("<ul>"); ul = True
            item.append(m.group(1))
            continue
        m = re.match(r"^\d+\.\s+(.*)", line)
        if m:
            flush_para(); flush_item()
            if not ol:
                if ul:
                    out.append("</ul>"); ul = False
                out.append("<ol>"); ol = True
            item.append(m.group(1))
            continue
        if not line.strip():
            flush_para(); close_lists()
            continue
        if item:
            # a wrapped bullet continues on the next line
            item.append(line.strip())
            continue
        para.append(line.strip())
    flush_para(); flush_table(); close_lists()
    return "\n".join(out)


# ------------------------------------------------ plain-English tooltips
# First occurrence of each stat term in a post gets a hover definition
# (dotted underline). Definitions must not contain double quotes — they
# land in a title="..." attribute.
GLOSSARY = [
    (r"Spearman", "How well two rankings agree, from -1 to 1 "
     "(1 = identical order). Only the order matters, not the gaps."),
    (r"Pearson", "How closely two sets of numbers move together, from "
     "-1 to 1 (1 = perfectly in step). Unlike Spearman, gap sizes matter."),
    (r"rank correlations?", "How well two rankings agree, from -1 to 1. "
     "0 = no relationship, 1 = identical order."),
    (r"all-play", "Your record if you played every team every week - "
     "team strength with schedule luck stripped out."),
    (r"LOYO", "Leave-one-year-out: train the model on every season "
     "except one, test on the held-out season, repeat. The model never "
     "grades its own homework."),
    (r"leave-one-(?:year|season)-out", "Train the model on every season "
     "except one, test on the held-out season, repeat. The model never "
     "grades its own homework."),
    (r"MAE", "Mean absolute error: how many points the prediction "
     "missed by, on average."),
    (r"implied totals?", "The score Vegas expects a team to put up, "
     "worked out from the spread and the over/under."),
    (r"ADP", "Average draft position: where real drafters take a "
     "player - the market's opinion of him."),
    (r"OLS", "Ordinary least squares: plain line-fitting - find the "
     "weights that make predictions miss by the least."),
    (r"ridge regression", "Line-fitting with a penalty that keeps any "
     "one stat from being over-trusted."),
    (r"Elo", "A running strength rating: beat good teams and it rises, "
     "lose to bad ones and it falls."),
    (r"quintiles?", "One fifth of the group - the top quintile is the "
     "top 20%."),
    (r"expected points", "The fantasy points a player 'should' have "
     "scored given his usage (targets, carries, red-zone work), before "
     "luck."),
    (r"split-half reliability", "Whether a stat agrees with itself "
     "across two halves of the same data - if it does not, it is noise."),
]
GLOSS_PATTERNS = [(re.compile(rf"\b{p}\b"), d) for p, d in GLOSSARY]

# Don't inject tooltips inside these elements (links, code, headings).
_GLOSS_SKIP = {"a", "code", "pre", "h1", "h2", "h3", "h4"}


def glossarize(html):
    """Wrap the first occurrence of each glossary term in a tooltip span."""
    parts = re.split(r"(<[^>]+>)", html)
    skip = 0
    used = set()
    for i, part in enumerate(parts):
        if part.startswith("<"):
            m = re.match(r"<(/?)([a-zA-Z0-9]+)", part)
            if m and m.group(2).lower() in _GLOSS_SKIP:
                skip += -1 if m.group(1) else 1
            continue
        if skip > 0 or not part.strip():
            continue
        for j, (pat, definition) in enumerate(GLOSS_PATTERNS):
            if j in used:
                continue
            new, n = pat.subn(
                lambda m: f'<span class="gloss" title="{definition}">'
                          f"{m.group(0)}</span>", part, count=1)
            if n:
                part = new
                used.add(j)
        parts[i] = part
    return "".join(parts)


# --------------------------------------------------------------- builders
def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


_SUFFIX = re.compile(r"\s+(?:jr\.?|sr\.?|ii|iii|iv|v)$")


def _norm(name):
    n = name.lower().strip().replace(".", "").replace("'", "").replace("’", "")
    return re.sub(r"\s+", " ", _SUFFIX.sub("", n))


def _market_pos_ranks(fmt, season):
    """(pos, normalized name) -> market position rank for one scoring
    format, from the ADP snapshot written by update_ranks.py (Sleeper
    ADP for that format, FFC for the same format as fallback)."""
    path, _ = season_path("adp_{season}.csv", season)
    if not path.exists():
        return {}
    bypos = {}
    for r in read_csv(path):
        val = r.get(f"sleeper_{fmt}") or r.get(f"ffc_{fmt}") or ""
        try:
            v = float(val)
        except ValueError:
            continue
        bypos.setdefault(r["pos"], []).append((v, _norm(r["player"])))
    out = {}
    for pos, pairs in bypos.items():
        pairs.sort()
        for i, (_, n) in enumerate(pairs, 1):
            out[(pos, n)] = i
    return out


# site key -> (model board CSV template, ADP column suffix). Named apart
# from the plan's FORMATS tuple below, which used to shadow this dict.
BOARD_FORMATS = {"std": ("model_board_{season}.csv", "std"),
                 "half": ("model_board_{season}_half.csv", "half"),
                 "ppr": ("model_board_{season}_ppr.csv", "ppr")}


def _player_teams(season):
    """(pos, normalized name) -> team nickname, for the board's
    per-player offense readout. Roster export first (covers deep-bench
    names; analysis/export_player_teams.py), ADP snapshot on top as the
    fresher word on who moved."""
    out = {}
    ros, _ = season_path("player_teams_{season}.csv", season)
    if ros.exists():
        for r in read_csv(ros):
            out.setdefault((r["pos"], _norm(r["name"])), r["team"])
    path, _ = season_path("adp_{season}.csv", season)
    if path.exists():
        for r in read_csv(path):
            if r.get("team"):
                out[(r["pos"], _norm(r["player"]))] = r["team"]
    # feed codes that differ from the TEAMS map (nflverse codes)
    alias = {"LAR": "LA", "JAC": "JAX"}
    return {k: TEAMS.get(alias.get(ab, ab)) for k, ab in out.items()}


def _opportunity(season):
    """(pos, normalized name) -> last season's usage row (expected PPG
    per format, centered gap, TD luck, per-game volume) for a board of
    `season`: opportunity_<season-1>.csv. See export_opportunity.py for
    why hot/cold calls must threshold gapc_*, never raw gap."""
    path, _ = season_path("opportunity_{season}.csv",
                          season - 1 if season else None)
    if not path.exists():
        print(f"  (no {path.name} — run analysis/export_opportunity.py)")
        return {}
    return {(r["pos"], _norm(r["name"])): r for r in read_csv(path)}


def _room(r):
    """Where he sits in his own team's position room, off the model
    board (analysis/player_model.py `room_standing`): is he his team's
    WR1, who is next, and did they spend a real pick at his position.

    Context for the click-note only, never a mark on the board. The
    ordering is read off ADP, so it is not a disagreement with the
    market — finding 25 measured it adding nothing on top of ADP."""
    def num(key):
        v = (r.get(key) or "").strip()
        return int(float(v)) if v else None

    rank = num("room_rank")
    if rank is None:
        return None
    pick = num("rook_pick")
    return dict(
        rank=rank,
        ahead=r.get("room_ahead") or None, aheadGap=num("room_ahead_gap"),
        behind=r.get("room_behind") or None, behindGap=num("room_behind_gap"),
        # only a pick worth mentioning: a 7th-rounder is not competition
        rook=(r.get("rook_name") or None) if pick and pick <= 100 else None,
        rookPick=pick if pick and pick <= 100 else None)


def _board_for(path, adp_fmt, opp, teams, season):
    rows = read_csv(path)
    csv_name = path.name
    mkt = _market_pos_ranks(adp_fmt, season)
    board = {}
    unmatched = 0
    for r in rows:
        o = opp.get((r["pos"], _norm(r["name"])))
        if opp and o is None:
            unmatched += 1
        board.setdefault(r["pos"], []).append(dict(
            name=r["name"], team=teams.get((r["pos"], _norm(r["name"]))),
            room=_room(r),
            pred=round(float(r["pred_ppg"]), 1),
            ppgPrev=round(float(r["ppg"]), 1),
            age=round(float(r["age"]), 1) if r.get("age") else None,
            cap=round(float(r["cap_pct"]), 1) if r.get("cap_pct") else 0,
            mkt=mkt.get((r["pos"], _norm(r["name"]))),
            xfp=round(float(o[f"ep_{adp_fmt}"]), 1) if o else None,
            gapc=round(float(o[f"gapc_{adp_fmt}"]), 1) if o else 0,
            tdl=round(float(o["td_luck_pg"]), 2) if o else 0,
            tpg=round(float(o["tgt_pg"]), 1) if o else 0,
            cpg=round(float(o["carry_pg"]), 1) if o else 0,
            g=int(o["games"]) if o else 0))
    if unmatched:
        print(f"  ({csv_name}: {unmatched} players without last-season "
              "opportunity data)")
    for pos in board:
        board[pos].sort(key=lambda d: -d["pred"])
        board[pos] = board[pos][:40]
    return board


def build_board(season):
    """{format: {pos: [rows]}} — one board per scoring format. Each is a
    separate model fit, not the standard board re-sorted. No Buy/Fade
    marks (finding 42)."""
    out = {}
    opp = _opportunity(season)
    teams = _player_teams(season)
    for key, (template, adp_fmt) in BOARD_FORMATS.items():
        path, _ = season_path(template, season)
        if not path.exists():
            print(f"  (skipping {key}: {path.name} missing — "
                  f"run analysis/player_model.py)")
            continue
        out[key] = _board_for(path, adp_fmt, opp, teams, season)
    return out


def build_rookies(season):
    """The season's rookie board (analysis/rookie_model.py): drafted
    skill rookies ordered by projected rookie-year PPG, all three formats
    in one table."""
    path, _ = season_path("rookie_board_{season}.csv", season)
    if not path.exists():
        print(f"  (no {path.name} — run analysis/rookie_model.py)")
        return []
    rows = []
    for r in read_csv(path):
        rows.append(dict(
            name=r["name"], pos=r["pos"],
            team=TEAMS.get(r["team"], r["team"]),
            rnd=int(r["rnd"]), pick=int(r["pick"]),
            std=float(r["pred_std"]), half=float(r["pred_half"]),
            ppr=float(r["pred_ppr"])))
    rows.sort(key=lambda d: -d["std"])
    return rows


def build_market(season):
    path, _ = season_path("implied_{season}.csv", season)
    rows = read_csv(path)
    # implied_<season>.csv carries full names ("Los Angeles Rams"); every
    # other table shows nicknames, so show the last word here too.
    out = [dict(team=r["team"].split()[-1],
                full=r["team"], ppg=round(float(r["imp_ppg"]), 1),
                wins=round(float(r["imp_wins"]), 1)) for r in rows]
    return sorted(out, key=lambda d: -d["ppg"])


NICK = {nick: ab for ab, nick in TEAMS.items()}   # "Rams" -> "LA"


def build_preseason(season):
    """Draft-day K and D/ST boards: the weekly models (findings 27, 28)
    aggregated over the whole `season` schedule instead of one week.
    If implied_<season>.csv is missing, the newest earlier season's file
    is used (with a WARNING) and its own schedule goes with it; the
    output's `season` says which.

    D/ST ranks on the points its opponents are expected to score all
    season — the season-long form of the one number finding 27 says is
    ~97% of the position. K ranks on its own offense's expected points,
    with dome games shown separately: the model's dome effect is +0.7
    kicker points per indoor game, which is not in the same units as a
    team's implied points, so it stays its own column rather than being
    baked into a composite."""
    implied, used = season_path("implied_{season}.csv", season)
    domes, games = {}, {}
    for r in read_csv(MKT / "games.csv"):
        if r["season"] != str(used) or r["game_type"] != "REG":
            continue
        for ab in (r["home_team"], r["away_team"]):
            games[ab] = games.get(ab, 0) + 1
            if r["roof"] in ("dome", "closed"):
                domes[ab] = domes.get(ab, 0) + 1

    k, dst = [], []
    for r in read_csv(implied):
        nick = r["team"].split()[-1]
        ab = NICK.get(nick)
        if ab is None:
            continue
        g, d = games.get(ab, 17), domes.get(ab, 0)
        k.append(dict(team=nick, own=round(float(r["imp_ppg"]), 1),
                      dome=d, games=g,
                      # season-average kicker-point edge from the dome
                      # share, in kicker points: 0.7 per indoor game
                      domeEdge=round(0.7 * d / g, 2)))
        dst.append(dict(team=nick, opp=round(float(r["imp_opp_ppg"]), 1)))
    k.sort(key=lambda d: -d["own"])
    dst.sort(key=lambda d: d["opp"])
    return dict(season=used, k=k, dst=dst)


WEEKLY_LATEST = ROOT / "data" / "weekly" / "latest.json"


def build_weekly(season):
    """The weekly page's data. engine/weekly/build_week.py writes
    data/weekly/latest.json (lines, D/ST + K ranks, opportunity scores,
    injuries) every Tuesday and Saturday via GitHub Actions; this just
    reshapes it, season and all. Falls back to `season`'s week-1 lines in
    games.csv if that file has never been built, so the site still
    deploys."""
    if not WEEKLY_LATEST.exists():
        return _weekly_from_games(season)
    d = json.loads(WEEKLY_LATEST.read_text())
    skill = []
    for r in d["skill"]:
        skill.append(dict(
            id=r["id"], name=r["name"], pos=r["pos"], team=r["team"],
            games=r["games"], ewma=r["ewma"], ep=r["ep"], pts=r["pts"],
            last=r["last"], usage=r["usage"], opp=r["opp"], home=r["home"],
            imp=r["imp_own"], injury=r["injury"]))
    label = d["label"]
    if d.get("games_played_this_week"):
        label += f" · {d['games_played_this_week']} played"
    return dict(label=label, generated=d["generated"], season=d["season"],
                week=d["week"], dst=d["dst"], k=d["k"], skill=skill,
                model=d.get("model", {}), injuries=d.get("injuries", []))


def _weekly_from_games(season):
    rows = [r for r in read_csv(MKT / "games.csv")
            if r["season"] == str(season) and r["week"] == "1"
            and r["total_line"]]
    dst, kick = [], []
    for r in rows:
        tot, sp = float(r["total_line"]), float(r["spread_line"])
        # nflverse spread_line = home margin (positive = home favored)
        imp_h, imp_a = tot / 2 + sp / 2, tot / 2 - sp / 2
        dome = r["roof"] in ("dome", "closed")
        for d, off, imp_opp, imp_own, home in (
                (r["home_team"], r["away_team"], imp_a, imp_h, True),
                (r["away_team"], r["home_team"], imp_h, imp_a, False)):
            dst.append(dict(team=TEAMS[d], abbr=d, opp=TEAMS[off],
                            imp=round(imp_opp, 1), home=home))
            kick.append(dict(team=TEAMS[d], abbr=d, opp=TEAMS[off],
                             imp=round(imp_own, 1), dome=dome, home=home))
    dst.sort(key=lambda d: d["imp"])
    kick.sort(key=lambda d: (-d["imp"] - (0.7 if d["dome"] else 0)))
    return dict(label=f"{season} Week 1 (preseason lines)", season=season,
                week=1, dst=dst, k=kick, skill=[], model={}, injuries=[])


def _full_writeup(stem):
    """The engine write-up (findings/NN-*.md), prepped to sit under the
    reader-facing post: H1 dropped, TL;DR section dropped (the post
    above IS the synopsis), H2s demoted (H2->H3, H3->H4) so the page
    keeps one outline, cross-links pointed at the site's own posts,
    figure paths pointed at the site's own dark-theme copies."""
    src = FINDINGS / f"{stem}.md"
    if not src.exists():
        return ""
    out, section = [], None
    for ln in src.read_text().splitlines()[1:]:
        m = re.match(r"^(#{2,3})\s", ln)
        if m:
            if len(m.group(1)) == 2:
                section = ln[3:].strip()
            if section != "TL;DR":
                out.append("#" + ln)
            continue
        if section != "TL;DR":
            out.append(ln)
    md = "\n".join(out).strip()

    # A link to another finding becomes a link to its post. A link to a
    # finding with no post (UNPUBLISHED) or to any other repo file
    # (METHODS.md, research/...) goes to that file on GitHub; left
    # relative it would resolve against the site and 404.
    posts = {p.stem for p in POSTS.glob("[0-9][0-9]-*.md")}

    def relink(m):
        target = m.group(1)
        stem = target[:-3]
        if stem in posts:
            return f"](#/blog/{stem})"
        path = (FINDINGS / target).resolve()
        try:
            rel = path.relative_to(ROOT).as_posix()
        except ValueError:
            return m.group(0)
        return f"]({GITHUB_BLOB}/{rel})"

    md = re.sub(r"\]\(([^):#\s]+\.md)\)", relink, md)
    # Drop figures here: the post above already shows the charts (against
    # the site's dark surface), and the write-up sits on the same page —
    # keeping them would render every chart twice. The research doc keeps
    # its own light-theme copies for GitHub.
    return re.sub(r"^!\[[^\]]*\]\([^)]+\)$\n?", "", md, flags=re.M)


def build_blog():
    published = {p.stem for p in POSTS.glob("[0-9][0-9]-*.md")}
    findings = {p.stem for p in FINDINGS.glob("[0-9][0-9]-*.md")}
    for stem in sorted(findings - published - UNPUBLISHED):
        print(f"WARNING: no site/posts/ rewrite for finding {stem} — "
              "it will not appear on the site")
    # A post with no finding of the same name lost its full write-up:
    # usually a renamed finding whose post was not renamed with it.
    for stem in sorted(published - findings):
        print(f"WARNING: site/posts/{stem}.md has no finding of that "
              "name — renamed? its full write-up is missing")
    posts = []
    for p in sorted(POSTS.glob("[0-9][0-9]-*.md")):
        md = p.read_text()
        lines = md.splitlines()
        title = re.sub(r"^#\s*\d+\s*—?\s*", "", lines[0]).strip()
        num = int(p.name[:2])
        conf = next((re.sub(r"\*\*|Confidence:\s*", "", ln).strip()
                     for ln in lines if "Confidence:" in ln), "")
        conf = conf.split("(")[0].strip().rstrip("*").strip()
        body = "\n".join(lines[1:])
        # The posts used to end with a "full write-up on GitHub" pointer;
        # now the full write-up ships on the page itself, synopsis first.
        body = re.sub(r"\n---\s*\n+\*The full write-up.*$", "", body,
                      flags=re.S)
        full = _full_writeup(p.stem)
        if full:
            body += "\n\n---\n\n## The full write-up\n\n" + full
        hook = ""
        tl = re.search(r"## TL;DR\s+(.+?)(\n\n|\n#)", md, re.S)
        if tl:
            hook = re.sub(r"[*`#\[\]]", "", tl.group(1))
            hook = " ".join(hook.split())
            if len(hook) > 220:
                # cut at a sentence boundary when a reasonable one exists
                cut = hook[:220]
                m = re.search(r"^.*[.!?](?=\s|$)", cut, re.S)
                hook = m.group(0) if m and len(m.group(0)) > 80 \
                    else cut + "…"
        posts.append(dict(id=p.stem, num=num, title=title,
                          confidence=conf, hook=hook,
                          html=glossarize(md2html(body))))
    posts.sort(key=lambda d: -d["num"])
    return posts


FORMATS = ("std", "half", "ppr")
_SECT = re.compile(r"^##\s+([a-z0-9-]+)\s*\|\s*(.+)$")
_RULE = re.compile(r"^###\s+([a-z0-9-]+)\s*\|\s*(.+)$")
_BODY = re.compile(r"^@(all|std|half|ppr)\s*$")
_WHY = re.compile(r"^@why\s+(.+)$")


def build_plan():
    """site/plan.md — the draft plan, as rules rather than as one page
    of prose, so the same rule can say different things in different
    scoring formats.

    A rule's headline is a field, not markdown. The old cheat sheet
    hand-bolded each rule's lead sentence, which drifted (some rules
    bolded a claim, some bolded a whole paragraph) and silently failed
    wherever the bold ran across a line break. Structure fixes both.
    """
    sections, sect, rule, slot = [], None, None, None
    buf: dict[str, list[str]] = {}

    def close_rule():
        nonlocal rule
        if rule is None:
            return
        own = {f: "\n".join(buf.get(f, [])).strip() for f in FORMATS}
        shared = "\n".join(buf.get("all", [])).strip()
        # A rule that says something different in some format is flagged,
        # so a reader can filter the page down to just those.
        rule["changes"] = any(own.values())
        # Each format's body is rendered whole at build time; the page
        # swaps finished blocks rather than reassembling markdown.
        rule["html"] = {
            f: glossarize(md2html(shared + ("\n\n" + own[f] if own[f] else "")))
            for f in FORMATS
        }
        sect["rules"].append(rule)
        rule = None

    for raw in (SITE / "plan.md").read_text().splitlines():
        line = raw.rstrip()
        if m := _SECT.match(line):
            close_rule()
            sect = {"id": m.group(1), "title": m.group(2), "rules": []}
            sections.append(sect)
            slot = None
        elif m := _RULE.match(line):
            close_rule()
            rule = {"id": m.group(1), "title": m.group(2), "why": []}
            buf, slot = {}, None
        elif m := _BODY.match(line):
            slot = m.group(1)
            buf.setdefault(slot, [])
        elif m := _WHY.match(line):
            if rule is not None:
                rule["why"] = [s.strip() for s in m.group(1).split(",")
                               if s.strip()]
            slot = None
        elif slot and rule is not None:
            buf[slot].append(line)
    close_rule()

    missing = [w for s in sections for r in s["rules"] for w in r["why"]
               if not (POSTS / f"{w}.md").exists()]
    if missing:
        raise SystemExit(f"plan.md links to findings that don't exist: "
                         f"{', '.join(sorted(set(missing)))}")
    return {"sections": sections}


def build_cheatsheet():
    """site/cheatsheet.md — the findings distilled to one page of
    draft-night rules, every rule linking to its finding."""
    lines = (SITE / "cheatsheet.md").read_text().splitlines()
    return dict(title=re.sub(r"^#\s*", "", lines[0]).strip(),
                html=glossarize(md2html("\n".join(lines[1:]))))


_TAG = re.compile(r"<[^>]+>")
_KEY = re.compile(r"^#\s+([a-z0-9][a-z0-9.\-]*)\s*$")


def _plain(html):
    """The tag-free form of a copy block. Blocks used as tooltips, button
    labels or textContent take this instead of the HTML."""
    t = _TAG.sub(" ", html)
    for ent, ch in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"),
                    ("&quot;", '"')):
        t = t.replace(ent, ch)
    return " ".join(t.split())


def build_copy(season):
    """site/copy.md -> {key: {html, text}}.

    Every user-facing sentence on the site lives in that one file, so the
    prose can be edited without going near index.html or the scripts. A
    `# key` line opens a block; everything up to the next one is its
    markdown. Pages carry data-copy slots and the scripts ask for keys by
    name (site/copy.js).

    Text before the first key is the file's own editing instructions, so
    it is skipped rather than published.
    """
    blocks, key, buf = [], None, []
    for ln in (SITE / "copy.md").read_text().splitlines():
        m = _KEY.match(ln)
        if m:
            if key:
                blocks.append((key, buf))
            key, buf = m.group(1), []
            continue
        if key is not None:
            buf.append(ln)
    if key:
        blocks.append((key, buf))

    # the numbers in the copy that go stale on their own: the post count
    # and the draft season (the board's season; see draft_season)
    fill = {"{{posts}}": str(len(list(POSTS.glob("[0-9][0-9]-*.md")))),
            "{{season}}": str(season or ""),
            "{{last_season}}": str(season - 1) if season else ""}
    out = {}
    for k, lines in blocks:
        md = "\n".join(lines).strip()
        for token, value in fill.items():
            md = md.replace(token, value)
        html = md2html(md)
        out[k] = dict(html=html, text=_plain(html))
    dupes = len(blocks) - len(out)
    if dupes:
        print(f"  ({dupes} duplicate key(s) in copy.md — last one wins)")
    return out


def build_ingame():
    """Live win-probability parameters (finding 35). Fit by
    engine/league-sim/analysis/ingame_model.py; the browser runs the
    Monte Carlo off these numbers, so they ship as-is."""
    src = MKT / "ingame_params.json"
    if not src.exists():
        print("warning: ingame_params.json missing — run "
              "engine/league-sim/analysis/ingame_model.py --fetch")
        return {}
    return json.loads(src.read_text())


_BLOG_LINK = re.compile(r"\(#/blog/([0-9][0-9]-[a-z0-9-]+)\)")


def check_blog_links():
    """Every #/blog/<slug> link in the posts, the plan, the cheat sheet
    and the copy must name a post that exists. A renamed finding whose
    links were not all updated fails the build here instead of shipping
    a "post not found" page."""
    posts = {p.stem for p in POSTS.glob("[0-9][0-9]-*.md")}
    sources = [*sorted(POSTS.glob("[0-9][0-9]-*.md")), SITE / "plan.md",
               SITE / "cheatsheet.md", SITE / "copy.md"]
    bad = sorted({f"{src.relative_to(ROOT)} -> {slug}"
                  for src in sources
                  for slug in _BLOG_LINK.findall(src.read_text())
                  if slug not in posts})
    if bad:
        raise SystemExit("links to posts that don't exist:\n  " + "\n  ".join(bad))


def finding_hash(stem):
    """sha256 of findings/<stem>.md, or None if there is no such finding."""
    src = FINDINGS / f"{stem}.md"
    return hashlib.sha256(src.read_bytes()).hexdigest() if src.exists() else None


# Pages checked like posts: each against every finding it cites.
PAGES = ("plan.md", "cheatsheet.md", "copy.md")
_WHY_LINE = re.compile(r"^@why\s+(.+)$", re.M)


def unit_source(key):
    """The file behind a sync unit: a post stem, or 'page:<name>'."""
    return SITE / key[5:] if key.startswith("page:") else POSTS / f"{key}.md"


def cited_findings(key):
    """Finding stems a unit rests on: a post's own finding, plus every
    finding it links (#/blog/NN-slug) or names in a plan @why line."""
    text = unit_source(key).read_text()
    stems = set(_BLOG_LINK.findall(text))
    for line in _WHY_LINE.findall(text):
        stems |= {w.strip() for w in line.split(",") if w.strip()}
    if not key.startswith("page:"):
        stems.add(key)
    return sorted(st for st in stems if (FINDINGS / f"{st}.md").exists())


_REPO_LINK = re.compile(re.escape(GITHUB_BLOB) + r"/([^)\s#]+\.md)\)")


def repo_docs(text):
    """Repo documents a text links on GitHub (e.g. the draft-card backtest's
    VERDICT.md) that exist locally: cited sources like findings."""
    return sorted({ROOT / rel for rel in _REPO_LINK.findall(text)
                   if (ROOT / rel).is_file()})


def unit_hash(key):
    """sha256 over the unit's own text, every finding it cites and every
    repo document it links, so an edit to the post (or page) alone, or to
    anything it cites, changes it."""
    h = hashlib.sha256(unit_source(key).read_bytes())
    for st in cited_findings(key):
        h.update(st.encode() + b"\0" + (FINDINGS / f"{st}.md").read_bytes())
    for doc in repo_docs(unit_source(key).read_text()):
        h.update(str(doc.relative_to(ROOT)).encode() + b"\0" + doc.read_bytes())
    return h.hexdigest()


def sync_units():
    posts = [p.stem for p in sorted(POSTS.glob("[0-9][0-9]-*.md"))
             if (FINDINGS / f"{p.stem}.md").exists()]
    pages = [f"page:{n}" for n in PAGES if (SITE / n).exists()]
    return posts + pages


def read_sync():
    return json.loads(SYNC.read_text()) if SYNC.exists() else {}


CHANGED, UNMARKED = "changed", "unmarked"


def stale_posts():
    """[(unit, kind)] for every post or page that may be out of line with
    the findings it cites. CHANGED = the unit's text or one of its cited
    findings differs from what was recorded at the last --mark-synced;
    UNMARKED = nothing was ever recorded for it.

    What this can and cannot know: it detects *change* since a human said
    "these agree". It cannot check that they agreed — --mark-synced is a
    human assertion the tool takes on trust. number_warnings() is the one
    mechanical content check, and it is only a warning list."""
    rec = read_sync()
    out = []
    for key in sync_units():
        if key not in rec:
            out.append((key, UNMARKED))
        elif rec[key] != unit_hash(key):
            out.append((key, CHANGED))
    return out


def mark_synced(keys):
    """Record the current hash for each unit ('all' = every post and page).
    A human assertion: run it only after reading the unit beside every
    finding it cites and fixing what disagrees. The tool cannot verify it."""
    units = sync_units()
    keys = units if keys == ["all"] else keys
    rec = read_sync()
    for key in keys:
        if key not in units:
            raise SystemExit(f"--mark-synced: no post (with a finding) or page named {key}")
        rec[key] = unit_hash(key)
        print(f"marked {key} in sync with {len(cited_findings(key))} cited finding(s)")
    SYNC.write_text(json.dumps(dict(sorted(rec.items())), indent=1) + "\n")


def report_stale(strict=False):
    """Loud WARNING block for units out of line with their findings; the
    build goes on unless `strict`, which exits 1 instead."""
    stale = stale_posts()
    if not stale:
        return
    why = {CHANGED: "it or a finding it cites changed since it was last marked in sync",
           UNMARKED: "never checked against the findings it cites"}
    bar = "!" * 72
    print(f"{bar}\nWARNING: {len(stale)} post(s)/page(s) may disagree with their findings. "
          "Read them\nbeside the findings they cite, fix them, then run "
          "`python3 site/build_site.py --mark-synced <stem|page:name>`:")
    for key, kind in stale:
        print(f"  {key}: {why[kind]}")
    print(bar)
    if strict:
        raise SystemExit(1)


# ------------------------------------------------- mechanical number check
_NUM = re.compile(r"(?<![\w.#/])[+−-]?(\d+(?:,\d{3})*(?:\.\d+)?|\.\d+)(%?)")
_SKIP_BEFORE = re.compile(r"(?:(?:[Ff]indings?|#|[Rr]ounds?|weeks?|top|picks?|\bR|wk)\s*"
                          r"|(?:[Rr]ounds?|weeks?|[Ff]indings?)\s+\d+\s*(?:to|and|or|–|-)\s*)$")


def _figures(text):
    """Figures worth checking in a sentence: not years, not finding
    numbers, not round/week/pick ordinals, not single digits."""
    text = re.sub(r"\]\([^)]*\)", "]", text)             # drop link targets
    text = re.sub(r"^@why.*$", "", text, flags=re.M)        # citation lines
    out = []
    for m in _NUM.finditer(text):
        raw = m.group(1).replace(",", "")
        if re.fullmatch(r"(19|20)\d\d", raw) or _SKIP_BEFORE.search(text[:m.start()]):
            continue
        if re.fullmatch(r"\d", raw):
            continue
        out.append(raw)
    return out


def _occurs(fig, corpus):
    pat = re.escape(fig)
    if fig.startswith("."):
        pat = r"0?" + pat
    return re.search(rf"(?<![\d.]){pat}(?![\d])", corpus) is not None


def _chunks(key):
    """(text, cited stems) pieces of a unit to check: a plan rule against
    its @why findings; any other paragraph/bullet's sentences that link a
    finding against the linked findings (plus a post's own)."""
    text = unit_source(key).read_text()
    own = [] if key.startswith("page:") else [key]
    if key == "page:plan.md":
        for block in re.split(r"^### ", text, flags=re.M)[1:]:
            block = re.sub(r"^##\s.*$", "", block, flags=re.M)   # next band's heading
            why = _WHY_LINE.findall(block)
            stems = [w.strip() for w in (why[0].split(",") if why else []) if w.strip()]
            yield block, stems
        return
    for para in re.split(r"\n\s*\n|\n(?=- )", text):
        para = " ".join(para.split())
        if key.startswith("page:"):
            # a cheat-sheet bullet or copy block cites at its end, for all of it
            linked = _BLOG_LINK.findall(para)
            if linked or repo_docs(para):
                yield para, linked
            continue
        for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z*(\[])", para):
            linked = _BLOG_LINK.findall(sent)
            if linked or repo_docs(sent):
                yield sent, own + linked


def number_warnings():
    """[(unit, figure, cited stems, sentence)] for every figure in a sentence
    that cites a finding where the figure does not occur in any cited
    finding's text. Reworded or derived numbers ("two and a half times")
    will raise false alarms; this is a reading list, never a failure."""
    cache = {}

    def corpus(stem):
        if stem not in cache:
            f = FINDINGS / f"{stem}.md"
            cache[stem] = (re.sub(r"(\d),(\d{3})", r"\1\2", f.read_text())
                           if f.exists() else "")
        return cache[stem]

    def doc_corpus(path):
        if path not in cache:
            cache[path] = re.sub(r"(\d),(\d{3})", r"\1\2", path.read_text())
        return cache[path]

    out = []
    for key in sync_units():
        for chunk, stems in _chunks(key):
            stems = [st for st in stems if (FINDINGS / f"{st}.md").exists()]
            docs = repo_docs(chunk)
            if not stems and not docs:
                continue
            text = "\n".join([corpus(st) for st in stems] + [doc_corpus(d) for d in docs])
            names = stems + [str(d.relative_to(ROOT)) for d in docs]
            for fig in _figures(chunk):
                if not _occurs(fig, text):
                    out.append((key, fig, names, " ".join(chunk.split())[:160]))
    return out


def report_numbers():
    warns = number_warnings()
    if warns:
        print(f"NUMBERS: {len(warns)} figure(s) in sentences that cite a finding do not "
              "occur in that finding's text\n(reworded numbers raise false alarms; "
              "`--numbers` lists them):")
    return warns


# ----------------------------------------------------------- season check
SEASON_FALLBACKS = []          # filled by season_path()
BUNDLE = ROOT / "webapp" / "data" / "players-data.js"


def bundle_season():
    """FF_DATA.season of the draft tool's bundle, or None."""
    if not BUNDLE.exists():
        return None
    text = BUNDLE.read_text(encoding="utf-8")
    try:
        start = text.index("window.FF_DATA = ") + len("window.FF_DATA = ")
        return json.loads(text[start:text.rindex(";")]).get("season")
    except ValueError:
        return None


def season_problems(season):
    """Why the site's season can't be trusted: it disagrees with the draft
    tool's bundle, or a season file fell back to an earlier season."""
    probs = list(SEASON_FALLBACKS)
    b = bundle_season()
    if b is not None and season is not None and int(b) != int(season):
        probs.append(f"site season {season} != draft-tool bundle season {b} "
                     f"({BUNDLE.relative_to(ROOT)}); rebuild with webapp/build_data.py")
    return probs


def report_season(season, strict=False):
    """Loud WARNING block for season problems; exits only when `strict`.
    In the offseason window (ranks already rolled to the new season,
    implied_<season>.csv not built yet) this is expected: a warning for the
    weekly build, CI and Cloudflare, a failure only for a hand-run strict
    deploy."""
    probs = season_problems(season)
    if not probs:
        return []
    bar = "!" * 72
    print(f"{bar}\nSEASON WARNING: the site's season ({season}) can't be fully trusted:")
    for msg in probs:
        print(f"  {msg}")
    print(bar)
    if strict:
        raise SystemExit("--strict: the site's season is not trustworthy (above)")
    return probs


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--mark-synced"]:
        mark_synced(argv[1:])
        return
    strict = "--strict" in argv
    if "--numbers" in argv:
        for key, fig, stems, sent in number_warnings():
            print(f"{key}: {fig!r} not in {', '.join(stems)} :: {sent}")
        return
    out = SITE / "data"
    out.mkdir(exist_ok=True)
    check_blog_links()
    report_stale(strict=strict)
    report_numbers()
    season = draft_season()
    print(f"draft season {season} (data/ranks/SOURCES.json)")
    # board/rookies/market dropped 2026-08-05 with the projection models
    # (findings 25, 32 — see archive/season-projection-model/). The
    # builders are kept above so a future model can wire straight back in.
    pre = build_preseason(season)
    report_season(season, strict)
    # The copy names the season of the K/D-ST tables it sits on: if the
    # implied file fell back to an earlier season, so does the text.
    for name, data in (("preseason", pre),
                       ("weekly", build_weekly(season)), ("blog", build_blog()),
                       ("ingame", build_ingame()),
                       ("cheatsheet", build_cheatsheet()),
                       ("plan", build_plan()),
                       ("copy", build_copy(pre["season"]))):
        (out / f"{name}.json").write_text(json.dumps(data))
        print(f"data/{name}.json written")


if __name__ == "__main__":
    main()
