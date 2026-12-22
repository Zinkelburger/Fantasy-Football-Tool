#!/usr/bin/env python3
"""The dated feeds behind the player briefs (engine/player_briefs.py is the
command; its docstring says how to run it).

    fetch(season, asof)     network: every feed into data/briefs/cache/<season>/
    fetch_news(season)      network: club news and followed Bluesky accounts, appended
    collect(...)            no network: the feeds -> one facts dict

SEASON. Everything is looked up from the season passed in. The cache folder,
last season's stats (season - 1) and the reviewed-facts file all carry the
season in their name, and a missing, unfinished or other-season input stops the
build with the command that fixes it. Only a source that can be absent without
making a brief wrong (one club's page, one coach, the news cache) is a WARNING,
and then the field is listed in the player's `missing`.

AS-OF. Every feed with row dates is cut by `clip()` to rows dated on or before
the as-of day before anything looks at it; a row without a date is dropped.
test_player_briefs.py rebuilds from feeds physically cut at the draft and gets
the same bytes.
"""
import collections
import csv
import datetime
import json
import os
import pathlib
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import draft_board as db  # noqa: E402

CACHE = REPO / "data" / "briefs" / "cache"
REPORTS = REPO / "data" / "briefs"
PICKS = REPO / "engine/league-sim/data/market/draft_picks.parquet"
GEMS = REPO / "data" / "gems"
SKILL = ("QB", "RB", "WR", "TE")
WIKI = {"oc": "List of current NFL offensive coordinators", "hc": "List of current NFL head coaches"}
WIKI_URL = "https://en.wikipedia.org/w/index.php?oldid={}"
LAST_WEEK = 18                  # regular-season weeks; a feed that stops earlier is unfinished
DEPTH_MAX_DAYS = 7
NEWS_START = "06-01"            # the first summer day worth reading: OTAs and minicamp
NEWS_DAYS = 21                  # older news is not the state of the room
CALLERS = ("samhoppen/NFL_public", "data/all_playcallers.csv")      # who called each game since 1999, kept by Sam Hoppen
CALLER_YEARS = 5                # how far back a play-caller's record goes
CALLER_GAMES = 16               # fewer games than this elsewhere are no record of his backs
POINTS = {"STD": ("standard", 0.0), "0.5PPR": ("half PPR", 0.5), "PPR": ("PPR", 1.0)}


class MissingInput(SystemExit):
    """A season input is missing, unfinished or another season's: no briefs."""


def warn(text):
    print(f"WARNING briefs: {text}", file=sys.stderr)


def read_parquet(path, columns=None):
    import polars as pl
    if not os.path.exists(path):
        raise MissingInput(f"ERROR: {path} is missing; run engine/player_briefs.py without --no-fetch")
    return pl.read_parquet(path, columns=columns)


def read_text(path):
    if not os.path.exists(path):
        raise MissingInput(f"ERROR: {path} is missing; run engine/player_briefs.py without --no-fetch")
    return pathlib.Path(path).read_text(encoding="utf-8")


def day(value):
    return str(value or "")[:10]


def clip(rows, asof, key):
    """Rows dated on or before asof. A row without a date is dropped, never kept."""
    return [r for r in rows if day(key(r)) and day(key(r)) <= asof]


def name_key(name):
    return re.sub(r"[^a-z ]", "", db.norm_name(name).replace("-", " "))


# ------------------------------------------------------------------- fetch
def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def _weekly():
    sys.path.insert(0, str(HERE / "weekly"))


def fetch(season, asof, out=None):
    """Every feed for one build, about 2 minutes (32 club pages, one at a time)."""
    import nflreadpy as nfl
    _weekly()
    import club_reports
    out = pathlib.Path(out or CACHE / str(season))
    out.mkdir(parents=True, exist_ok=True)
    prev = season - 1
    rows = {}
    for t in sorted(club_reports.CLUB_HOSTS):
        try:
            rows[t] = club_reports.transactions(t)
        except Exception as e:  # noqa: BLE001 - recorded as a failed club, never as "no moves"
            rows[t] = {"error": type(e).__name__}
    today = datetime.date.today().isoformat()
    (out / "club_transactions.json").write_text(json.dumps({"season": season, "retrieved": today, "rows": rows}))
    nfl.load_depth_charts([season]).write_parquet(out / f"depth_{season}.parquet")
    nfl.load_rosters([season]).select("full_name", "position", "team", "status", "status_description_abbr").write_parquet(out / f"roster_{season}.parquet")
    nfl.load_players().select("gsis_id", "pfr_id", "display_name", "position").write_parquet(out / "players.parquet")
    for name, load in (("stats", lambda: nfl.load_player_stats([prev], summary_level="week")),
                       ("snaps", lambda: nfl.load_snap_counts([prev])), ("pbp", lambda: nfl.load_pbp([prev]))):
        path = out / f"{name}_{prev}.parquet"
        if not path.exists():
            load().write_parquet(path)
    fetch_callers(season, asof, out)
    for key, title in WIKI.items():
        for name, start in (("cur", f"{asof}T23:59:59Z"), ("prev", f"{season}-01-03T00:00:00Z")):
            q = urllib.parse.urlencode({"action": "query", "prop": "revisions", "titles": title, "rvstart": start, "rvlimit": 1,
                                        "rvdir": "older", "rvprop": "timestamp|ids|content", "rvslots": "main", "format": "json", "redirects": 1})
            (out / f"{key}_{name}.json").write_bytes(_get("https://en.wikipedia.org/w/api.php?" + q))
    (out / "fetched.json").write_text(json.dumps({"season": season, "asof": asof, "retrieved": today}))


def fetch_callers(season, asof, out):
    """The play-caller list as it stood on asof (the file's own git history),
    and what running backs got in the CALLER_YEARS seasons before this one.
    Context only: a failure is a WARNING and the briefs say less."""
    import nflreadpy as nfl
    import polars as pl
    repo, name = CALLERS
    for old in ("callers.csv", "callers.json"):
        (out / old).unlink(missing_ok=True)         # never another day's list under today's stamp
    try:
        q = urllib.parse.urlencode({"path": name, "per_page": 1, "until": f"{asof}T23:59:59Z"})
        commit = json.loads(_get(f"https://api.github.com/repos/{repo}/commits?{q}"))[0]
        text = _get(f"https://raw.githubusercontent.com/{repo}/{commit['sha']}/{name}")
        (out / "callers.csv").write_bytes(text)
        (out / "callers.json").write_text(json.dumps({"timestamp": commit["commit"]["committer"]["date"], "revision": commit["sha"],
                                                      "url": f"https://github.com/{repo}/blob/{commit['sha']}/{name}"}))
    except Exception as e:  # noqa: BLE001 - reported, and collect() warns again
        warn(f"the play-caller list could not be read ({type(e).__name__})")
    path = out / f"backs_{season - 1}.parquet"
    if not path.exists():
        rb = pl.col("position").is_in(["RB", "HB", "FB"])
        s = nfl.load_player_stats(list(range(season - CALLER_YEARS, season)), summary_level="week").filter(pl.col("season_type") == "REG")
        s.group_by("season", "week", "team").agg(
            targets=pl.col("targets").sum(), rbTargets=pl.col("targets").filter(rb).sum(),
            rbCarries=pl.col("carries").filter(rb).sum()).sort("season", "week", "team").write_parquet(path)


def fetch_news(season, out=None):
    """Append the news of the 32 clubs and the followed Bluesky accounts to
    cache/<season>/news.jsonl; an item already there is skipped. An account is
    read back to its newest saved post, or to NEWS_START, so a missed month
    fills itself in. A club's feed holds 100 items and forgets the rest.
    Returns (new items, failed sources)."""
    _weekly()
    import bluesky
    import club_reports
    path = pathlib.Path(out or CACHE / str(season) / "news.jsonl")
    path.parent.mkdir(parents=True, exist_ok=True)
    saved = [json.loads(x) for x in path.read_text(encoding="utf-8").split("\n") if x.strip()] if path.exists() else []
    have, newest = {i["url"] for i in saved}, {}
    for i in saved:
        newest[i["src"]] = max(newest.get(i["src"], ""), day(i["date"]))
    items, failed = [], []
    for team, host in sorted(club_reports.CLUB_HOSTS.items()):
        try:
            items += club_news(club_reports._get(f"https://{host}/rss/news"), team, host)
        except Exception as e:  # noqa: BLE001 - reported below
            failed.append(f"{team} ({type(e).__name__})")
    for handle in bluesky.ACCOUNTS:
        try:
            items += [{"src": f"Bluesky @{p['handle']}", "team": None, "date": p["created_at"], "text": p["text"], "url": p["url"]}
                      for p in bluesky.author_feed_since(handle, newest.get(f"Bluesky @{handle}") or f"{season}-{NEWS_START}")]
        except Exception as e:  # noqa: BLE001
            failed.append(f"{handle} ({type(e).__name__})")
    new = [i for i in {i["url"]: i for i in items if i["date"] and i["text"]}.values() if i["url"] not in have]
    with path.open("a", encoding="utf-8") as fh:
        for i in new:
            fh.write(json.dumps(i, ensure_ascii=False) + "\n")
    return len(new), failed


def club_news(xml, team, host):
    """Headlines of one club's RSS feed: its own /news/ articles with a date."""
    out = []
    for item in ET.fromstring(xml).findall(".//item"):
        url, title = (item.findtext("link") or "").strip(), " ".join((item.findtext("title") or "").split())
        try:
            when = parsedate_to_datetime(item.findtext("pubDate") or "").astimezone(datetime.timezone.utc)
        except (TypeError, ValueError):
            continue
        if title and url.startswith(f"https://{host}/news/"):
            out.append({"src": host, "team": db.norm_team(team), "date": when.isoformat(timespec="seconds"), "text": title, "url": url})
    return out


# ------------------------------------------------------------- last season
def finished(df, path, col="season_type"):
    """The regular-season rows, or stop: a file saved in December holds half a
    season under the same name as the whole one."""
    import polars as pl
    reg = df.filter(pl.col(col) == "REG")
    last = reg["week"].max() or 0
    if last < LAST_WEEK:
        raise MissingInput(f"ERROR: {path} stops at week {last} of {LAST_WEEK}; delete it and fetch again")
    return reg


def usage(folder, prev, fmt="STD"):
    """{gsis_id: his role in season `prev`}, {team: season totals}. Shares are
    of his team's totals in the games he played, so a missed month does not
    read as a small role. `pts` and `finish` are what he scored that season in
    the league's format and his rank at his position: history, not a forecast."""
    import polars as pl

    def load(name, cols, col="season_type"):
        path = folder / f"{name}_{prev}.parquet"
        return finished(read_parquet(path, cols), path, col)
    s = load("stats", ["player_id", "player_display_name", "position", "season_type", "week", "team",
                       "targets", "carries", "attempts", "fantasy_points", "fantasy_points_ppr"])
    ppr = POINTS[fmt][1]
    ids = dict(read_parquet(folder / "players.parquet", ["pfr_id", "gsis_id"]).drop_nulls().iter_rows())
    snaps = {}
    for r in load("snaps", ["game_type", "week", "pfr_player_id", "offense_snaps", "offense_pct"], "game_type").filter(
            pl.col("offense_snaps") > 0).iter_rows(named=True):
        gid = ids.get(r["pfr_player_id"])
        if gid:
            snaps[(gid, r["week"])] = r["offense_pct"]
    gl, gl_team = collections.Counter(), collections.Counter()
    pbp = load("pbp", ["season_type", "week", "posteam", "yardline_100", "rush_attempt", "qb_kneel", "rusher_player_id"])
    for r in pbp.filter((pl.col("rush_attempt") == 1) & (pl.col("qb_kneel") == 0) &
                        (pl.col("yardline_100") <= 5)).iter_rows(named=True):
        gl[(r["rusher_player_id"], r["week"])] += 1
        gl_team[(r["posteam"], r["week"])] += 1
    team_tot = collections.defaultdict(collections.Counter)
    by = collections.defaultdict(list)
    for r in s.iter_rows(named=True):
        for k in ("targets", "carries", "attempts"):
            team_tot[(r["team"], r["week"])][k] += r[k] or 0
        by[r["player_id"]].append(r)
    weeks_of = collections.defaultdict(set)
    for t, w in team_tot:
        weeks_of[t].add(w)
    out = {}
    for pid, rows in by.items():
        rows.sort(key=lambda r: r["week"])
        played = [r for r in rows if (pid, r["week"]) in snaps or r["targets"] or r["carries"] or r["attempts"]]
        if not pid or not played:
            continue

        def share(col, rs):
            den = sum(team_tot[(r["team"], r["week"])][col] for r in rs)
            return round(sum(r[col] or 0 for r in rs) / den, 3) if den else None
        last_team = played[-1]["team"]
        late = [r for r in played if r["week"] > max(weeks_of[last_team]) - 6]
        sn = [snaps[(pid, r["week"])] for r in played if (pid, r["week"]) in snaps]
        out[pid] = {
            "name": played[-1]["player_display_name"], "pos": played[-1]["position"],
            "teams": list(dict.fromkeys(db.norm_team(r["team"]) for r in played)),
            "games": len(played), "teamGames": len(weeks_of[last_team]),
            "snap": round(sum(sn) / len(sn), 3) if sn else None,
            "tgt": share("targets", played), "car": share("carries", played), "att": share("attempts", played),
            "tgtLate": share("targets", late) if len(late) >= 3 else None,
            "carLate": share("carries", late) if len(late) >= 3 else None,
            "gl": sum(gl[(pid, r["week"])] for r in played),
            "glTeam": sum(gl_team[(r["team"], r["week"])] for r in played),
            "targets": sum(r["targets"] or 0 for r in played), "carries": sum(r["carries"] or 0 for r in played),
            "attempts": sum(r["attempts"] or 0 for r in played),
            "pts": round(sum((1 - ppr) * (r["fantasy_points"] or 0) + ppr * (r["fantasy_points_ppr"] or 0) for r in rows), 1),
        }
    for pos in SKILL:
        ranked = sorted((r["pts"] for r in out.values() if r["pos"] == pos), reverse=True)
        for r in out.values():
            if r["pos"] == pos:
                r["finish"] = ranked.index(r["pts"]) + 1
    totals = collections.defaultdict(collections.Counter)
    for (t, _), c in team_tot.items():
        totals[db.norm_team(t)].update(c)
    return out, {t: dict(c) for t, c in totals.items()}


# ------------------------------------------------------------ depth charts
def depth_asof(path, asof):
    """(date, rows) of the newest depth-chart snapshot dated on or before asof."""
    import polars as pl
    d = read_parquet(path, ["dt", "team", "player_name", "gsis_id", "pos_abb", "pos_rank"])
    d = d.filter(pl.col("dt").str.slice(0, 10) <= asof)
    dt = d["dt"].max()
    if not dt or (datetime.date.fromisoformat(asof) - datetime.date.fromisoformat(day(dt))).days > DEPTH_MAX_DAYS:
        raise MissingInput(f"ERROR: {path} has no depth chart within {DEPTH_MAX_DAYS} days of {asof} (newest: {day(dt) or 'none'})")
    rows = d.filter((pl.col("dt") == dt) & pl.col("pos_abb").is_in(list(SKILL))).sort("team", "pos_abb", "pos_rank")
    seen, out = set(), []
    for r in rows.iter_rows(named=True):
        key = (r["gsis_id"] or r["player_name"], r["pos_abb"])
        if key not in seen:
            seen.add(key)
            out.append({"id": r["gsis_id"], "name": r["player_name"], "team": db.norm_team(r["team"]),
                        "pos": r["pos_abb"], "slot": r["pos_rank"]})
    return day(dt), out


# ------------------------------------------------------------------- staff
NICK = {"Commanders": "WAS", "Cardinals": "ARI", "Falcons": "ATL", "Ravens": "BAL", "Bills": "BUF", "Panthers": "CAR",
        "Bears": "CHI", "Bengals": "CIN", "Browns": "CLE", "Cowboys": "DAL", "Broncos": "DEN", "Lions": "DET",
        "Packers": "GB", "Texans": "HOU", "Colts": "IND", "Jaguars": "JAX", "Chiefs": "KC", "Rams": "LAR",
        "Chargers": "LAC", "Raiders": "LV", "Dolphins": "MIA", "Vikings": "MIN", "Patriots": "NE", "Saints": "NO",
        "Giants": "NYG", "Jets": "NYJ", "Eagles": "PHI", "Steelers": "PIT", "Seahawks": "SEA", "49ers": "SF",
        "Buccaneers": "TB", "Titans": "TEN"}


def _revision(path, asof):
    page = next(iter(json.loads(read_text(path))["query"]["pages"].values()))
    rev = page["revisions"][0]
    if not clip([rev], asof, lambda r: r["timestamp"]):
        raise MissingInput(f"ERROR: {path}: revision {rev['timestamp']} is after {asof}; fetch again for that day")
    return rev["slots"]["main"]["*"], {"revision": rev["revid"], "timestamp": rev["timestamp"]}


def _person(cell):
    """The person in a wiki cell: {{sortname|A|B}} or a plain [[A B]]; pictures are skipped."""
    cell = re.sub(r"\[\[(?:File|Image):[^\]]*\]\]", "", cell)
    m = re.search(r"\{\{sortname\|([^|}]+)\|([^|}]+)|\[\[(?:[^\]|]*\|)?([^\]|]+)\]\]", cell, re.I)
    return (f"{m.group(1)} {m.group(2)}" if m.group(1) else m.group(3)).strip() if m else None


def coordinators(path, asof):
    """({team: {name, since}}, revision) from one dated Wikipedia revision."""
    text, rev = _revision(path, asof)
    out = {}
    for team, rest in re.findall(r"^\|\s*\[\[([^\]|]+)[^\]]*\]\]\s*\|\|(.*)$", text, re.M):
        who, y = _person(rest.split("||")[0]), re.search(r"\|(\d{4})\]\]", rest)
        if who and team.split()[-1] in NICK:
            out[NICK[team.split()[-1]]] = {"name": who, "since": int(y.group(1)) if y else None}
    return out, rev


def head_coaches(path, asof):
    """({team: coach}, revision) from one dated Wikipedia revision."""
    text, rev = _revision(path, asof)
    out = {}
    for team, cell in re.findall(r"head coaches\|([^\]]+)\]\]\s*\n((?:(?!\|-).*\n){1,3})", text):
        who = _person(cell)
        if who and team.split()[-1] in NICK:
            out[NICK[team.split()[-1]]] = who
    return out, rev


def play_callers(folder, season, asof):
    """({team: {name, prev, back}}, revision): who calls the plays in week 1,
    who called them last season ([(name, games)], most games first) and what
    running backs got in the new man's games elsewhere. ({}, None) with a
    WARNING when the list is missing, too new, or not made for this season.

    `back` is given for a new caller only: {teams, first, last, games, tgt,
    tgtLg, car, carLg}, or {} for a man with under CALLER_GAMES such games.
    Of a caller's habits only the backs' share of targets followed him to his
    next team (research/player-briefs/README.md)."""
    path, stats = folder / "callers.csv", folder / f"backs_{season - 1}.parquet"
    if not (path.exists() and (folder / "callers.json").exists() and stats.exists()):
        warn("no play-caller list: the briefs name coaches but not who calls the plays")
        return {}, None
    rev = json.loads(read_text(folder / "callers.json"))
    if day(rev["timestamp"]) > asof:
        raise MissingInput(f"ERROR: {path} is of {day(rev['timestamp'])}, after {asof}; fetch again for that day")
    rows = [dict(r, season=int(r["season"]), week=int(r["week"]), team=db.norm_team(r["team"]))
            for r in csv.DictReader(read_text(path).splitlines()) if r["off_play_caller"] not in ("", "NA")]
    now = {r["team"]: r["off_play_caller"] for r in rows if r["season"] == season and r["week"] == 1}
    if len(now) < 24:
        warn(f"the play-caller list names {len(now)} teams for {season}: not used")
        return {}, None
    game = {(r["season"], r["week"], db.norm_team(r["team"])): r for r in read_parquet(stats).iter_rows(named=True)}
    league = collections.defaultdict(collections.Counter)
    for (y, _, _), r in game.items():
        league[y].update(games=1, tgt=r["targets"], rb=r["rbTargets"], car=r["rbCarries"])
    before, called = collections.defaultdict(collections.Counter), collections.defaultdict(list)
    for r in rows:
        g = game.get((r["season"], r["week"], r["team"]))
        if g and r["season"] < season:              # the regular season only: `game` has no other weeks
            called[r["off_play_caller"]].append((r["season"], r["team"], g))
            if r["season"] == season - 1:
                before[r["team"]][r["off_play_caller"]] += 1
    out = {}
    for t, who in now.items():
        prev = sorted(before[t].items(), key=lambda x: (-x[1], x[0]))
        out[t] = {"name": who, "prev": prev, "back": None}
        if prev and who not in dict(prev):
            mine = [x for x in called[who] if x[1] != t]
            out[t]["back"] = {}
            if len(mine) >= CALLER_GAMES:
                lg = [league[y] for y, _, _ in mine]
                out[t]["back"] = {
                    "teams": list(dict.fromkeys(x[1] for x in mine)), "first": min(x[0] for x in mine), "last": max(x[0] for x in mine), "games": len(mine),
                    "tgt": round(sum(g["rbTargets"] for *_, g in mine) / sum(g["targets"] for *_, g in mine), 3),
                    "tgtLg": round(sum(x["rb"] / x["tgt"] for x in lg) / len(lg), 3),
                    "car": round(sum(g["rbCarries"] for *_, g in mine) / len(mine), 1),
                    "carLg": round(sum(x["car"] / x["games"] for x in lg) / len(lg), 1)}
    return out, rev


# ------------------------------------------------- official club transactions
_VERBS = (
    ("waived-injured", r"waive\w*[/, ]+(?:injured|injury)|waiv\w+ .{0,60}injury designation"),
    ("settlement", r"injury settlement"),
    ("activated", r"activat\w+|remov\w+ .{0,60}from the .{0,30}(?:pup|physically|reserve|injured|non-football)|passed (?:his|their) physical"),
    ("exempt", r"commissioner.{0,3}s? (?:permission|exempt)|exempt/|exempt list"),
    ("suspended", r"suspend\w*"),
    ("pup", r"physically unable|\bpup\b"),
    ("nfi", r"non-football|\bnfi\b"),
    ("ir", r"injured reserve|reserve/injured|\bir\b|injured list"),
    ("traded", r"\btrad\w+|\bacquir\w+"),
    ("claimed", r"\bclaim\w*|\baward\w*"),
    ("released", r"\breleas\w+|\bwaiv\w+|\bterminat\w+"),
    ("re-signed", r"re-sign\w*|extension|extend\w*"),
    ("signed", r"\bsign\w*|agreed to terms|agree to terms"),
)
_VERBS = [(k, re.compile(p, re.I)) for k, p in _VERBS]
_ACT = r"(?:placed?|plac|signed?|waived?|released?|activated?|re-signed|removed|traded|acquired|promoted?|elevated?|claimed|designated|terminated)"
_SPLIT = re.compile(r"(?<!\bJr)(?<!\bSr)(?<!\b[A-Z])[.;]\s+|,?\s+and\s+(?=" + _ACT + r"\b)|,\s+(?=" + _ACT + r"\s)", re.I)
_LISTS = [(k, rx) for k, rx in _VERBS if k in ("waived-injured", "exempt", "suspended", "pup", "nfi", "ir")]
_POS = re.compile(r"\b(QB|RB|HB|FB|WR|TE|OT|OG|OL|LS|DE|DT|DL|NT|EDGE|OLB|ILB|LB|CB|DB|FS|SS|S|C|G|T|K|P)s?\b(?!')")
_FITS = {"QB": {"QB"}, "RB": {"RB", "HB", "FB"}, "WR": {"WR"}, "TE": {"TE"}}


def clauses(text):
    return [c.strip() for c in _SPLIT.split(re.sub(r"\s+", " ", text)) if c.strip()]


def kind_for(clause, end):
    """What a clause says about the name ending at `end`. A club writes several
    lists in one breath ("placed A and B on Injured Reserve, C on
    Reserve/PUP"): the list named first after him is his."""
    whole = next((k for k, rx in _VERBS if rx.search(clause)), None)
    if whole in ("activated", "settlement"):
        return whole
    after = [(m.start(), k) for k, rx in _LISTS for m in [rx.search(clause, end)] if m]
    return min(after)[1] if after else whole


def fits_position(clause, start, end, pos):
    """False when the club names another position beside him: the Panthers'
    cornerback DeVonta Smith is not the Eagles' receiver."""
    m = re.match(r"[\s.,]*(?:(?:Jr|Sr|II|III|IV|V)\b[\s.,]*)?\((\w+)\)", clause[end:])
    if m and _POS.fullmatch(m.group(1)):
        return m.group(1) in _FITS[pos]
    before = _POS.findall(clause[:start])
    return not before or before[-1] in _FITS[pos]


def names_rx(keys):
    return re.compile(r"\b(" + "|".join(r"[^a-z]{1,3}".join(map(re.escape, k.split())) for k in sorted(keys, key=len, reverse=True)) + r")\b", re.I)


def tidy(text):
    """"A.J." -> "AJ", "Ja'Marr" -> "JaMarr", the way name_key writes names."""
    return re.sub(r"(?<=\w)[.'’](?=\w)|(?<=\b[A-Z])\.(?=\s)", "", text)


def club_rows(raw, asof, season):
    """The clubs' log rows of the season's calendar year up to asof. The pages
    list one calendar year and print month and day only."""
    rows = []
    for team, items in raw.items():
        for r in items if isinstance(items, list) else []:
            m = re.match(r"(\d{2})/(\d{2})$", r["date"])
            if m:
                rows.append(dict(r, team=db.norm_team(team), iso=f"{season}-{m.group(1)}-{m.group(2)}"))
    return clip(rows, asof, lambda r: r["iso"])


def club_moves(raw, names, asof, season):
    """{name: [{date, team, kind, url}]} from the clubs' own logs; `names` is
    {name: position}. Clauses with no known verb are skipped, not guessed."""
    keys = {name_key(n): n for n in names}
    rx = names_rx(keys)
    out = collections.defaultdict(list)
    for r in club_rows(raw, asof, season):
        for c in clauses(tidy(r["text"])):
            for m in rx.finditer(c):
                name = keys[name_key(re.sub(r"[^A-Za-z]+", " ", m.group(0)))]
                kind = kind_for(c, m.end())
                if not kind or not fits_position(c, m.start(), m.end(), names[name]):
                    continue
                ev = {"date": r["iso"], "team": r["team"], "kind": kind, "url": r["source"]}
                if ev not in out[name]:
                    out[name].append(ev)
    return {n: sorted(v, key=lambda e: e["date"]) for n, v in out.items()}


# The league's own roster codes, each checked against the clubs' logs of 2026.
ROSTER_CODES = {"R01": "ir", "R48": "ir", "R04": "pup", "E02": "exempt"}
ROSTER_URL = "https://github.com/nflverse/nflverse-data/releases/tag/rosters"


def roster_lists(path, names, asof, teams=None):
    """{name: {date, kind, url}} from the league's roster codes (nflverse):
    kind is a list, None for a list whose code we cannot name (a WARNING,
    never a guess) or "off" for a man on a roster and on no list. It is the
    roster of the day it was fetched and has no dates, so collect() uses it
    only when that is the as-of day. It fills what a club's page leaves out
    and confirms or overrules what it says. Of two men with one name and
    position only the one on the board's team (`teams`) counts."""
    keys = {(name_key(n), pos): n for n, pos in names.items()}
    rows = collections.defaultdict(list)
    for r in read_parquet(path).iter_rows(named=True):
        name = keys.get((name_key(r["full_name"] or ""), r["position"]))
        if name:
            rows[name].append(r)
    out, unknown = {}, []
    for name, found in rows.items():
        if len(found) > 1:
            found = [r for r in found if db.norm_team(r["team"]) == (teams or {}).get(name)]
        if len(found) != 1:
            continue
        r = found[0]
        listed = r["status"] in ("RES", "EXE", "SUS", "PUP", "NFI", "NON")
        kind = ROSTER_CODES.get(r["status_description_abbr"]) if listed else "off"
        out[name] = {"date": asof, "kind": kind, "url": ROSTER_URL}
        if not kind:
            unknown.append(f"{name} ({r['status']} {r['status_description_abbr']})")
    if unknown:
        warn(f"on a roster list with a code this tool does not know, check by hand: {', '.join(sorted(unknown))}")
    return out


def cutdown_day(raw, asof, season):
    """The day rosters went to 53, read from the logs: the day on which most
    clubs waived or released most players (2026-08-30: 29 clubs), or None when
    it has not come yet. A camp PUP entry ends that day."""
    n, clubs = collections.Counter(), collections.defaultdict(set)
    for r in club_rows(raw, asof, season):
        if f"{season}-08-15" <= r["iso"] <= f"{season}-09-10" and re.search(r"waiv|releas|terminat", r["text"], re.I):
            n[r["iso"]] += 1 + r["text"].count(",")
            clubs[r["iso"]].add(r["team"])
    best = max(n, key=lambda d: (n[d], d), default=None)
    known = sum(isinstance(v, list) for v in raw.values())
    return best if best and len(clubs[best]) >= known / 2 else None


def without_cutdown(raw, asof, season, cutdown):
    """Clubs whose page works but does not show the cut to 53 (the 49ers' in
    2026): under ten names waived or released within a day of it. Their list
    placements of that day are missing too."""
    if not cutdown:
        return []
    d = datetime.date.fromisoformat(cutdown)
    near = {(d + datetime.timedelta(days=k)).isoformat() for k in (-1, 0, 1)}
    n = collections.Counter()
    for r in club_rows(raw, asof, season):
        if r["iso"] in near and re.search(r"waiv|releas|terminat", r["text"], re.I):
            n[r["team"]] += 1 + r["text"].count(",")
    return sorted(db.norm_team(t) for t, v in raw.items() if isinstance(v, list) and v and n[db.norm_team(t)] < 10)


# --------------------------------------------------- reports: news and reviewed
HEALTH = re.compile(r"\b(?:injur\w+|practic\w+|participat\w+|surgery|sidelined|week-to-week|day-to-day|return(?:s|ed|ing)?|activated|pup|ir|"
                    r"hamstring|ankle|knee|groin|calf|quad|shoulder|foot|concussion|suspen\w+|exempt|hold(?:s|ing)?[- ]?(?:out|in)|(?:ruled|out) for)\b", re.I)
WORK = re.compile(r"\b(?:injur\w+|practic\w+|participat\w+|surgery|sidelined|week-to-week|day-to-day|return\w*|activated|pup|ir|injured reserve|"
                  r"hamstring|ankle|knee|groin|calf|quad|shoulder|foot|concussion|start(?:er|ers|ing)|first[- ]team|depth chart|roles?|carries|"
                  r"snaps|reps|workload|touches|targets|backfield|exempt|hold(?:s|ing)?[- ]?(?:out|in)|(?:ruled|out) for|sign(?:s|ed)|trade[ds]?|acquires?|releases?d?|extension|suspen\w+)\b", re.I)
TALK = re.compile(r"\b(?:fantasy|project\w*|sleepers?|adp|ecr|drafters?|must[- ]start|bust|upside|prop|odds|bets?|podcast|photos?|gallery|"
                  r"trailer|video|watch|jersey|giveaway|predictions?|mailbag)\b", re.I)


def recent(items, asof):
    """The items of the NEWS_DAYS up to asof."""
    since = (datetime.date.fromisoformat(asof) - datetime.timedelta(days=NEWS_DAYS)).isoformat()
    return [i for i in clip(items, asof, lambda i: i["date"]) if day(i["date"]) >= since]


def news_reports(items, names, teams, asof):
    """{name: {date, text, url, src, health}}: the newest recent item that names
    him in full and says whether he can play (`health`: injury, practice,
    suspension, holdout), else the newest about his work. Words are the source's own,
    never shortened; only links inside a post are dropped. A club's item counts only for its own
    players; a tie on the day goes to the club."""
    keys = {name_key(n): n for n in names}
    rx = names_rx(keys)
    out = {}
    for i in sorted(recent(items, asof), key=lambda i: (day(i["date"]), bool(i["team"]), i["date"]), reverse=True):
        text = said(i["text"])
        if len(text.split()) > 40 or TALK.search(text) or not WORK.search(text):
            continue
        plain = tidy(text)
        for m in rx.finditer(plain):
            name = keys[name_key(re.sub(r"[^A-Za-z]+", " ", m.group(0)))]
            health = bool(HEALTH.search(text))
            if (name not in out or health > out[name]["health"]) and (not i["team"] or i["team"] == teams[name]) and fits_position(plain, m.start(), m.end(), names[name]):
                out[name] = {"date": day(i["date"]), "text": text, "url": i["url"], "src": i["src"], "health": health}
    return out


# What was said of his job and his health since June 1. Preregistered on six summers
# in research/reddit-summer/: a player hurt for three weeks and still open in the last
# two fell short of his price, and so did the dearer back when a named report gave the
# cheaper one the job. Shown as dated facts, never as a verdict.
ANALYSTS = ("4for4", "pff.")                    # an analyst's opinion of his job told us nothing
ONE_GAME = re.compile(r"\bpreseason (?:game|opener|finale|week|debut|win|loss)\b|\b(?:first|second|third|final) preseason\b|\bhall of fame\b|\bHOF\b|"
                      r"\ball[- ]pro\b|\bbetter than (?:him|me)\b|\bfirst[- ]team all\b|\b(?:tonight|vs\.?)(?!\w)", re.I)
POSITION_WORD = {"QB": r"\b(?:QB|quarterback)", "RB": r"\b(?:RB|running back|bell|three-down back|work ?horse|carries)", "WR": r"\b(?:WR|wideout|receiver|slot)", "TE": r"\b(?:TE|tight end)"}


def said(text):
    """A post without its links and the mirror accounts' tail."""
    text = re.sub(r"(?:https?://|\b(?:www\.|(?:twitter|x|tinyurl|espn)\.com/))\S+", "", text)
    return re.sub(r"(?:\s*(?:Original post|Story (?:by|via) @\S+))+\s*$", "", " ".join(text.split())).strip()


def summer(items, names, teams, asof, season):
    """{name: {"jobs": [{date, text, url, src}], "mate": the same or None, "hurt": {...} or None}}
    from the posts of June 1 to asof, read by the fixed rules of
    engine/reddit-scraper/reports.py. `jobs`: the two newest different things a
    reporter or club said of his job, in its own words. `mate`: the newest said of
    another quarterback or back of his team, because "X leads the backfield" is also a
    line about the other back. `hurt`: reports.open_injury, the first and newest report
    of an injury three weeks old that nobody has said is over."""
    if str(REPO / "engine/reddit-scraper") not in sys.path:
        sys.path.append(str(REPO / "engine/reddit-scraper"))
    import reports as rules
    keys = {name_key(n): n for n in names}
    rx = names_rx(keys)

    def named(text):
        plain = tidy(text)
        hits = ((keys[name_key(re.sub(r"[^A-Za-z]+", " ", m.group(0)))], m) for m in rx.finditer(plain))
        return {n for n, m in hits if fits_position(plain, m.start(), m.end(), names[n])}
    jobs, health = collections.defaultdict(list), collections.defaultdict(list)
    for i in sorted(clip(items, asof, lambda i: i["date"]), key=lambda i: i["date"]):
        if day(i["date"]) < f"{season}-{NEWS_START}" or any(a in i["src"] for a in ANALYSTS):
            continue
        text = said(i["text"])
        ts = datetime.datetime.fromisoformat(i["date"].replace("Z", "+00:00")).timestamp()
        for r in rules.parse({"id": "", "title": text, "url": i["url"], "created_utc": ts}, named):
            n, row = r["player"], {"date": day(i["date"]), "text": text, "url": i["url"], "src": i["src"]}
            if i["team"] and i["team"] != teams[n]:
                continue
            if r["kind"] in ("out", "hurt", "back"):
                health[n].append(dict(row, kind=r["kind"], what=r["what"], body=r["body"], detail=r["detail"], ts=ts))
            elif r["kind"] == "role" and len(text.split()) <= 40 and not ONE_GAME.search(text) and not TALK.search(text):
                other = [k for k, w in POSITION_WORD.items() if re.search(w, r["what"], re.I)]
                if not other or names[n] in other:
                    jobs[n].append(dict(row, what=r["what"].lower()))
    end = datetime.datetime.fromisoformat(f"{asof}T23:59:59+00:00").timestamp()
    out = {}
    for n in names:
        mine = _stories(jobs[n])
        mates = [j for m in names if m != n and teams[m] == teams[n] and names[m] == names[n] and names[n] in ("QB", "RB")
                 for j in jobs[m] if j["date"] not in {k["date"] for k in mine[:2]}]
        mate = _stories(sorted(mates, key=lambda j: j["date"]))[:1]
        still = rules.open_injury(health[n], end)
        hurt = still and dict(still[1], since=still[0]["date"], body=still[1]["body"] or still[0]["body"],
                              between=any(h["kind"] == "back" and h["ts"] > still[0]["ts"] for h in health[n]))
        keep = [{k: j[k] for k in ("date", "text", "url", "src")} for j in mine[:2]]
        if keep or mate or hurt:
            out[n] = {"jobs": keep[::-1], "mate": {k: mate[0][k] for k in ("date", "text", "url", "src")} if mate else None, "hurt": hurt}
    return out


def _stories(rows):
    """Newest first, one per thing said: of the same words within a week, the longest post."""
    out = []
    for r in reversed(rows):
        same = next((k for k, o in enumerate(out) if o["what"] == r["what"] or o["date"] == r["date"]), None)
        if same is None:
            out.append(r)
        elif len(r["text"]) > len(out[same]["text"]) and \
                (datetime.date.fromisoformat(out[same]["date"]) - datetime.date.fromisoformat(r["date"])).days <= 7:
            out[same] = r
    return out


REVIEWED_STATUS = {"ir", "pup", "nfi", "waived-injured", "exempt", "suspended", "settlement", "released", "active"}


def reviewed(path, season, names, asof):
    """{name: [entry]} from data/briefs/reports_<season>.json, facts a person
    or an agent checked at the source:

        {"season": 2026, "reports": [{"player", "date", "url", "src",
          "text": at most 40 words, "status": one of REVIEWED_STATUS}]}

    An entry has a text, a status or both; only `status` can put a player on a
    list, or ("active") take him off it. {} without the file. Any error in it
    stops the build: a typo here would be a wrong statement about a person."""
    if not path.exists():
        return {}
    data = json.loads(read_text(path))
    if data.get("season") != season:
        raise MissingInput(f"ERROR: {path} is for {data.get('season')}, not {season}")
    bad, out = [], collections.defaultdict(list)
    for n, r in enumerate(data.get("reports") or [], 1):
        problems = [k for k in ("player", "date", "url", "src") if not r.get(k)]
        if r.get("player") not in names:
            problems.append(f"{r.get('player')!r} is not a name on the board")
        if not re.fullmatch(rf"{season}-\d\d-\d\d", str(r.get("date"))):
            problems.append(f"date must be YYYY-MM-DD in {season}")
        if not str(r.get("url")).startswith("https://") or "reddit" in str(r.get("url")):
            problems.append("url must be the https original, not Reddit")
        if not r.get("text") and not r.get("status"):
            problems.append("needs a text or a status")
        if r.get("status") and r["status"] not in REVIEWED_STATUS:
            problems.append(f"unknown status {r['status']!r}")
        if len(str(r.get("text") or "").split()) > 40:
            problems.append("text over 40 words")
        bad += [f"  entry {n}: {p}" for p in problems]
        out[r.get("player")].append(r)
    if bad:
        raise MissingInput(f"ERROR: {path}:\n" + "\n".join(bad))
    return {k: w for k, v in out.items() for w in [sorted(clip(v, asof, lambda r: r["date"]), key=lambda r: r["date"])] if w}


def gems(asof, season):
    """({player: [gem]}, rows in the file), gems LOGGED by asof. source_date is
    not enough: a gem written down in November about an August comment was not
    on anybody's screen in September."""
    path = GEMS / f"gems_{season}.jsonl"
    rows = [json.loads(x) for x in read_text(path).splitlines() if x.strip()] if path.exists() else []
    out = collections.defaultdict(list)
    for g in clip(rows, asof, lambda g: g["logged_at"]):
        out[g["player"]].append({k: g[k] for k in ("claim", "source_date", "permalink")})
    return dict(out), len(rows)


# ------------------------------------------------------------------- board
def live_board(root, fmt):
    """The current draft board (data/ranks) as collect() wants it."""
    res = db.resolve_boards(str(root))
    return {"season": res["season"], "asof": res["fetched_at"], "what": f"data/ranks, {fmt}", "fmt": fmt,
            "players": [{"name": r["name"].strip(), "pos": r["pos"], "team": r["team"], "price": r["price"]}
                        for r in res["formats"][fmt].values()]}


def file_board(path):
    """A saved board (webapp/fixtures/board_2026_std.json), for a replay."""
    d = json.loads(read_text(path))
    return {"season": db.board_season(d["rankSources"]), "asof": d["generatedAt"], "what": pathlib.Path(path).name,
            "players": [{k: p.get(k) for k in ("name", "pos", "team", "price")} for p in d["players"]]}


# ---------------------------------------------------------------- assemble
def collect(season, asof, board, folder=None, reports_dir=None):
    folder, prev = pathlib.Path(folder or CACHE / str(season)), season - 1
    if board["season"] != season:
        raise MissingInput(f"ERROR: the board is for {board['season']}, not {season}")
    if day(board["asof"]) > (datetime.date.fromisoformat(asof) + datetime.timedelta(days=1)).isoformat():
        raise MissingInput(f"ERROR: the board's prices are of {day(board['asof'])}, after the as-of day {asof}; pass --board")
    pool = [p for p in board["players"] if p["pos"] in SKILL]
    fmt = board.get("fmt", "STD")           # a saved board is a standard one
    use, totals = usage(folder, prev, fmt)
    ddate, depth = depth_asof(folder / f"depth_{season}.parquet", asof)

    club = json.loads(read_text(folder / "club_transactions.json"))
    raw = club["rows"]
    if club["season"] != season or not asof <= club["retrieved"] <= f"{season}-12-31":
        raise MissingInput(f"ERROR: the club pages were read on {club['retrieved']} for {club['season']}; need {season}, on or after {asof}")
    failed = sorted(db.norm_team(t) for t, v in raw.items() if not isinstance(v, list) or not v)
    if len(failed) > 8:
        raise MissingInput(f"ERROR: {len(failed)} club transaction pages failed ({', '.join(failed)}); fetch again")
    if failed:
        warn(f"no transaction page for {', '.join(failed)}: a player there may be on a list unseen")

    cutdown = cutdown_day(raw, asof, season)
    partial = without_cutdown(raw, asof, season, cutdown)
    if partial:
        warn(f"the transaction page of {', '.join(partial)} does not show the cut to 53: a player there may be on a list unseen")

    import polars as pl
    picks = {name_key(r["pfr_player_name"]): r["pick"] for r in
             read_parquet(PICKS, ["season", "pick", "pfr_player_name", "position"])
             .filter((pl.col("season") == season) & pl.col("position").is_in(list(SKILL))).iter_rows(named=True)}
    if not picks:
        raise MissingInput(f"ERROR: {PICKS} has no {season} draft; run engine/league-sim/scripts/fetch_market_data.py")
    ident = collections.defaultdict(set)
    for r in read_parquet(folder / "players.parquet", ["gsis_id", "display_name", "position"]).iter_rows(named=True):
        if r["position"] in SKILL + ("FB",) and r["gsis_id"] and r["display_name"]:
            ident[name_key(r["display_name"])].add((r["gsis_id"], r["position"]))

    staff = {}
    for key, read in (("oc", coordinators), ("hc", head_coaches)):
        for when in ("cur", "prev"):
            staff[key, when], staff[key, when, "rev"] = read(folder / f"{key}_{when}.json", asof)
            gone = sorted(set(NICK.values()) - set(staff[key, when]))
            if len(gone) > 8:
                raise MissingInput(f"ERROR: {key}_{when}.json names only {32 - len(gone)} teams; the Wikipedia table changed")
            if gone:
                warn(f"Wikipedia's {key} list ({when}) names nobody for {', '.join(gone)}")

    callers, callers_rev = play_callers(folder, season, asof)
    names, teams_of = {p["name"]: p["pos"] for p in pool}, {p["name"]: p["team"] for p in pool}
    moves = club_moves(raw, names, asof, season)
    stamp = json.loads(read_text(folder / "fetched.json"))
    lists = roster_lists(folder / f"roster_{season}.parquet", names, asof, teams_of) if stamp["retrieved"] == asof else {}
    if stamp["retrieved"] != asof:
        warn(f"the league roster was read on {stamp['retrieved']}, not on {asof}: not used, lists come from the club pages alone")
    path = folder / "news.jsonl"
    news_rows = [json.loads(x) for x in read_text(path).split("\n") if x.strip()] if path.exists() else []
    if not recent(news_rows, asof):
        warn(f"no saved club or Bluesky news from the {NEWS_DAYS} days up to {asof}: no reports from it (engine/player_briefs.py news, daily)")
    news = news_reports(news_rows, names, teams_of, asof)
    heard = summer(news_rows, names, teams_of, asof, season)
    checked = reviewed(pathlib.Path(reports_dir or REPORTS) / f"reports_{season}.json", season, names, asof)
    gem, gem_rows = gems(asof, season)

    dk = {(name_key(r["name"]), r["team"]): r for r in depth}
    dk_name = collections.defaultdict(list)
    for r in depth:
        dk_name[name_key(r["name"])].append(r)

    def where(rec):                     # last year's player's team as of asof, or None
        hits = {r["team"] for r in dk_name.get(name_key(rec["name"]), [])}
        return hits.pop() if len(hits) == 1 else None

    qb1 = {r["team"]: r["name"] for r in depth if r["pos"] == "QB" and r["slot"] == 1}
    prev_qb, threw = {}, collections.Counter()
    left = collections.defaultdict(list)
    for r in use.values():
        t = r["teams"][-1]
        if r["pos"] == "QB":
            threw[(t, name_key(r["name"]))] = r["attempts"] / totals[t]["attempts"]
            if r["attempts"] > prev_qb.get(t, (0, ""))[0]:
                prev_qb[t] = (r["attempts"], r["name"])
        now = where(r)
        if r["pos"] in ("RB", "WR", "TE") and now != t:
            for col in ("targets", "carries"):
                sh = r[col] / totals[t][col]
                if sh >= 0.05 and (col == "targets" or r["pos"] == "RB"):
                    left[(t, col)].append({"name": r["name"], "pos": r["pos"], "share": round(sh, 3), "now": now})
    teams = {t: {"qb": qb1.get(t), "qbPrev": prev_qb.get(t, (0, None))[1],
                 "qbNew": threw[(t, name_key(qb1.get(t) or ""))] < 0.2,
                 "oc": staff["oc", "cur"].get(t), "ocPrev": (staff["oc", "prev"].get(t) or {}).get("name"),
                 "hc": staff["hc", "cur"].get(t), "hcPrev": staff["hc", "prev"].get(t), "caller": callers.get(t),
                 "left": {c: sorted(left[(t, c)], key=lambda x: (-x["share"], x["name"])) for c in ("targets", "carries")}}
             for t in sorted(NICK.values())}

    players, unmatched = {}, []
    price = {(name_key(p["name"]), p["pos"]): p.get("price") for p in pool}
    for p in pool:
        k = name_key(p["name"])
        d = dk.get((k, p["team"])) or (dk_name[k][0] if len(dk_name.get(k, [])) == 1 else None)
        ids = {i for i, pos in ident.get(k, ()) if pos == p["pos"] or (pos == "FB" and p["pos"] == "RB")}
        pid = (d or {}).get("id") or None
        if not pid and len(ids & set(use)) == 1:
            pid = next(iter(ids & set(use)))
        if not pid and not d and p.get("price"):
            unmatched.append(p["name"])
        room = [dict(name=r["name"], slot=r["slot"], price=price.get((name_key(r["name"]), r["pos"])))
                for r in depth if r["team"] == p["team"] and r["pos"] == p["pos"]]
        players[p["name"]] = {
            "team": p["team"], "pos": p["pos"], "price": p.get("price"), "inBrief": bool(p.get("price")),
            "slot": d["slot"] if d and d["team"] == p["team"] else None, "listed": bool(d), "list": lists.get(p["name"]),
            "last": use.get(pid), "rookie": None if use.get(pid) else picks.get(k),
            "room": [r for r in room if name_key(r["name"]) != k and (r["price"] or r["slot"] <= 3)][:5],
            "moves": moves.get(p["name"], []), "reviewed": checked.get(p["name"], []),
            "news": news.get(p["name"]), "summer": heard.get(p["name"]), "gems": gem.get(p["name"], [])}
    if unmatched:
        warn(f"on the board but in no other feed: {', '.join(sorted(unmatched))}")
    return {
        "asof": asof, "season": season, "scoring": POINTS[fmt][0], "cutdown": cutdown, "teams": teams, "players": players,
        "sources": {
            "board": {"what": f"names, teams and prices: {board['what']}", "asof": board["asof"]},
            "usage": {"what": f"nflverse player stats, snap counts and play-by-play, {prev} regular season", "asof": f"{season}-01"},
            "depth": {"what": "ESPN depth chart via nflverse", "asof": ddate},
            "oc": {"what": "Wikipedia list of offensive coordinators, dated revisions", "now": staff["oc", "cur", "rev"], "before": staff["oc", "prev", "rev"]},
            "hc": {"what": "Wikipedia list of head coaches, dated revisions", "now": staff["hc", "cur", "rev"], "before": staff["hc", "prev", "rev"]},
            "callers": {"what": "play-callers by game, list by Sam Hoppen, as it stood that day; backs' targets and carries from nflverse", "now": callers_rev},
            "club": {"what": "the 32 clubs' own transaction pages", "retrieved": club["retrieved"], "failed": failed, "partial": partial},
            "roster": {"what": "league roster codes via nflverse", "used": stamp["retrieved"] == asof},
            "news": {"what": "club news feeds and followed Bluesky accounts, saved daily", "items": len(recent(news_rows, asof))},
            "reviewed": {"what": f"data/briefs/reports_{season}.json", "used": sum(map(len, checked.values()))},
            "gems": {"what": f"data/gems/gems_{season}.jsonl, logged by the as-of date", "inFile": gem_rows, "used": sum(map(len, gem.values()))}},
        "unmatched": sorted(unmatched)}
