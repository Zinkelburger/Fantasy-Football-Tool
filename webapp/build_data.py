#!/usr/bin/env python3
"""Bundle the draft board and its sidecar data from ../data into webapp/data/players-data.js.

The output is a plain JS file (not JSON) so the web app works from file:// with no
server and no fetch/CORS concerns. Re-run this whenever an input changes.

Reproducible: the same input files give a byte-identical bundle. There is
no wall clock in it: `generatedAt` is SOURCE_DATE_EPOCH when set, else the
newest input's date, and `build.contentHash` is the sha256 of the bundle
JSON without the `build` block. `manifest.files` lists every input with
its sha256 and as-of date, so the app, the draft log and
engine/draft_preflight.py can cite exactly which data was on screen.

Season: FF_DATA.season is the board's season (data/ranks/SOURCES.json
`season`, else the year of its fetched_at). Every season-named input
(position_room_<season>*.csv, roster_<season>.parquet, depth_<season>.csv,
last season's opportunity_<season-1>.csv, data/gems/gems_<season>.jsonl,
data/briefs/briefs_<season>.json) is looked up from it, never from a year in
this file; a missing file falls back to the newest earlier one with a WARNING
line (gems and briefs never fall back).

Top level, besides the boards: league (data/draft_league.json verbatim,
including keepers, pick_owners, lineup, starters and flex when present),
rules, notes, gems (this season's data/gems/gems_<season>.jsonl, or null;
see load_gems), briefs (this season's data/briefs/briefs_<season>.json
verbatim, or null; see load_briefs), checks, manifest, build. There are no Buy/Fade marks:
they were removed from the product.

NOTES ARE RETIRED (owner decision, 2026-11-30: no verdict language; every
2026 note ends in a "Draft take" line). `notes` is always {} so no note
text reaches the page or the Ask AI prompt; `notesRetired` is true and
the files are only counted: notesFiles (data/notes/*.md), notesPrevSeason
(header "as of" from a season before notesSeason), notesUndated. The
files in data/notes/ stay untouched: their headers are still a dated team
source for engine/draft_board.py (this season's only), and data/notes/ is
still a manifest input.

Per player, on top of the CSV fields (see docs/DATA-SOURCES.md for the
full contract):
  price / priceSrc / priceFallback   engine/draft_board.py price chain;
      only priceSrc "board" is the board's ADP. Never sort a fallback
      price into the Rank column.
  team / bye                          freshest dated source
  teamSrc / teamAsof                  where that team came from, and when
  teamBoard                           the CSV's own Team, only when it lost
  teamConflict                        other in-window claims, only if any
  injury {status, src, asof}          only when his brief says he is on a list
      (injured reserve, PUP, exempt...): the brief's status fact, dated

    python3 webapp/build_data.py [--team-asof YYYY-MM-DD|none] [--check]
"""
import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "engine"))
import draft_board as db                                   # noqa: E402

SCHEMA = "ff-data/2"
OUT_REL = os.path.join("webapp", "data", "players-data.js")
OUT_PATH = os.path.join(REPO, OUT_REL)

# Scoring format -> CSV file (matches archive/go-tool/loader.go getPlayerDataFilename)
FORMATS = dict(db.FORMATS)

MKT_REL = os.path.join("engine", "league-sim", "data", "market")
# Last season's usage-based expected points (engine/league-sim/analysis/
# export_opportunity.py), for a board of season S: opportunity_<S-1>.csv.
# Format -> column suffix in that CSV.
OPP_TEMPLATE = os.path.join(MKT_REL, "opportunity_{season}.csv")
OPP_FMT = {"STD": "std", "0.5PPR": "half", "PPR": "ppr"}
ROSTER_TEMPLATE = os.path.join(MKT_REL, "roster_{season}.parquet")

# Position-room standing (engine/league-sim/analysis/position_room.py):
# who else is in his team's room on the draft board, and the pick they
# spent there. Context for the note only, never a board mark — the order
# is read off ADP, so it is not a disagreement with the market
# (finding 25). Per format, because the room order follows that
# format's ADP.
ROOM_TEMPLATE = {fmt: os.path.join(MKT_REL, f"position_room_{{season}}{sfx}.csv")
                 for fmt, sfx in db.FORMAT_SUFFIX.items()}
ROOK_PICK_MAX = 100      # a 7th-rounder is not competition; don't mention him

# Reddit gems (one JSON object per line), current season only.
GEMS_TEMPLATE = os.path.join("data", "gems", "gems_{season}.jsonl")
# Player briefs (engine/player_briefs.py), this season's only.
BRIEFS_TEMPLATE = os.path.join("data", "briefs", "briefs_{season}.json")
BRIEFS_SCHEMA = "player-briefs/1"
# No "quote": the committed log carries quote null (the Reddit tools keep
# quotes in a gitignored local sidecar, corpus/gem_quotes_<season>.jsonl,
# which this builder never reads), and the page shows claim, date and link
# only. So a build on a fresh clone and a build next to the local quotes are
# byte-identical, and no verbatim Reddit text reaches the public bundle.
GEM_FIELDS = ("claim", "mechanism", "source_date", "permalink",
              "source_type", "status", "team", "position")
NOTE_ASOF = re.compile(r"as of\s+(\d{4}-\d{2}-\d{2})")

LEAGUE_REL = os.path.join("data", "draft_league.json")
# The decision card's rules (bundled as FF_DATA.rules, verbatim).
RULES_REL = os.path.join("data", "draft_rules.json")

ABSENT_POSITIONS = {
    "K": "not on the board: update_ranks.py keeps QB/RB/WR/TE only",
    "DST": "not on the board: update_ranks.py keeps QB/RB/WR/TE only",
}

# Matches archive/go-tool/loader.go nameCleaner: strips Jr./Sr./II/III/IV/V suffixes
SUFFIX_RE = re.compile(r"\s+(?:Jr\.|Sr\.|II|III|IV|V)$")


def clean_name(name: str) -> str:
    return SUFFIX_RE.sub("", name.strip()).strip()


def norm_name(name: str) -> str:
    """Join key across data sources: lowercase, no punctuation/suffixes
    (FantasyPros 'D.K. Metcalf' == nflverse 'DK Metcalf')."""
    n = clean_name(name).lower()
    return re.sub(r"\s+", " ", n.replace(".", "").replace("'", "").replace("’", ""))


def load_opportunity(root=REPO, rel=None):
    """(normalized name, pos) -> opportunity row, or {} if the CSV is
    missing (the app must render fine without it)."""
    rel = rel or OPP_TEMPLATE.format(season="")
    path = os.path.join(root, rel)
    if not os.path.exists(path):
        print(f"WARNING: no {os.path.basename(rel)} — players get no "
              "expected-points fields (run engine/league-sim/"
              "analysis/export_opportunity.py)")
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {(norm_name(r["name"]), r["pos"]): r
                for r in csv.DictReader(f)}


def load_format(path: str, opp, opp_fmt: str, rooms=None, extra=None, log=print):
    """Board rows for one format. `extra(row) -> dict` adds the price and
    team fields (build_bundle passes it)."""
    players = []
    rooms = rooms or {}
    matched = 0
    room_hit = 0
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        required = {"Rank", "Player", "Team", "Bye", "POS", "ESPN_Rank", "Sleeper_Rank"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            sys.exit(f"ERROR: {path} missing columns: {sorted(missing)}")
        for row in reader:
            name = (row["Player"] or "").strip()
            if not name:
                continue
            try:
                rank_num = float(row["Rank"])
            except (TypeError, ValueError):
                rank_num = 9999.0
            p = {
                "name": name,
                "team": (row["Team"] or "").strip(),
                "pos": (row["POS"] or "").strip(),
                "bye": (row["Bye"] or "").strip(),
                "rank": (row["Rank"] or "—").strip(),
                "rankNum": rank_num,
                "adp": (row.get("ADP") or "").strip(),
                "espn": (row["ESPN_Rank"] or "").strip(),
                "sleeper": (row["Sleeper_Rank"] or "").strip(),
            }
            if extra:
                p.update(extra(row))
            o = opp.get((norm_name(name), p["pos"]))
            if o:
                matched += 1
                # Last season's opportunity read (the bundle's prevSeason):
                # expected PPG from usage, actual
                # PPG, position-centered gap (threshold on this, never on
                # ppg-xfp — see export_opportunity.py), TD luck, games.
                p.update({
                    "xfp": float(o[f"ep_{opp_fmt}"]),
                    "ppgPrev": float(o[f"ppg_{opp_fmt}"]),
                    "gapc": float(o[f"gapc_{opp_fmt}"]),
                    "tdl": float(o["td_luck_pg"]),
                    "gPrev": int(o["games"]),
                })
            rm = rooms.get((norm_name(name), p["pos"]))
            if rm:
                room_hit += 1
                p["room"] = rm
            players.append(p)
    if opp:
        log(f"  opportunity data: {matched}/{len(players)} players matched")
    if rooms:
        log(f"  position room: {room_hit}/{len(players)} players matched")
    players.sort(key=lambda p: p["rankNum"])
    return players


def load_rooms(rel, root=REPO):
    """(normalized name, pos) -> his standing in his own team's position
    room, or {} if the board CSV is missing (the app must render fine
    without it). `rel` is relative to `root`."""
    path = os.path.join(root, rel)
    if not os.path.exists(path):
        print(f"WARNING: no {os.path.basename(rel)} — players get no position-room line "
              "(run engine/league-sim/analysis/position_room.py)")
        return {}

    def num(v):
        v = (v or "").strip()
        return int(float(v)) if v else None

    out = {}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rank = num(r.get("room_rank"))
            if rank is None:
                continue
            pick = num(r.get("rook_pick"))
            deep = pick is None or pick > ROOK_PICK_MAX
            out[(norm_name(r["name"]), r["pos"])] = {
                "rank": rank,
                "ahead": r.get("room_ahead") or None,
                "aheadGap": num(r.get("room_ahead_gap")),
                "behind": r.get("room_behind") or None,
                "behindGap": num(r.get("room_behind_gap")),
                "rook": None if deep else (r.get("rook_name") or None),
                "rookPick": None if deep else pick,
            }
    return out


def note_asof(content):
    """The "as of" date (YYYY-MM-DD) in a note's first non-empty line, or None."""
    first = next((l for l in (content or "").split("\n") if l.strip()), "")
    m = NOTE_ASOF.search(first)
    return m.group(1) if m else None


def note_year(content):
    """Year of the "as of" date in a note's first non-empty line, or None."""
    d = note_asof(content)
    return int(d[:4]) if d else None


def note_counts(root=REPO, season=None):
    """{'files', 'prevSeason', 'undated'} over data/notes/*.md. Notes are
    retired (module doc): nothing is read for display, only counted.
    prevSeason = header "as of" from a season before `season`."""
    out = {"files": 0, "prevSeason": 0, "undated": 0}
    d = os.path.join(root, "data", "notes")
    if not os.path.isdir(d):
        return out
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".md"):
            continue
        with open(os.path.join(d, fn), encoding="utf-8") as f:
            year = note_year(f.read(400))
        out["files"] += 1
        if year is None:
            out["undated"] += 1
        elif season and year < season:
            out["prevSeason"] += 1
    return out


def load_gems(root, season, log=print):
    """FF_DATA.gems from data/gems/gems_<season>.jsonl, or None when that
    file does not exist. Never reads another season's file. An entry
    without player/claim, or whose source_date is not from `season`, is
    dropped (counted, logged); a line that is not a JSON object is
    skipped with a warning (counted in `malformed`)."""
    if not season:
        return None
    rel = GEMS_TEMPLATE.format(season=season)
    path = os.path.join(root, rel)
    if not os.path.exists(path):
        return None
    by_name, count, dropped, malformed = {}, 0, 0, 0
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                g = json.loads(line)
                if not isinstance(g, dict):
                    raise ValueError("not an object")
            except ValueError as e:
                malformed += 1
                print(f"WARNING: {rel} line {n} skipped: not a JSON object ({e})")
                continue
            player = str(g.get("player") or "").strip()
            claim = str(g.get("claim") or "").strip()
            year = str(g.get("source_date") or "")[:4]
            if not player or not claim or year != str(season):
                dropped += 1
                log(f"  gems: dropped line {n} ({player or 'no player'}): "
                    + ("no player/claim" if not player or not claim else
                       f"source_date {g.get('source_date') or 'missing'} is not season {season}"))
                continue
            by_name.setdefault(clean_name(player), []).append(
                {k: g.get(k) for k in GEM_FIELDS})
            count += 1
    return {"season": season, "file": rel.replace(os.sep, "/"), "count": count,
            "dropped": dropped, "malformed": malformed, "byName": by_name}


def load_briefs(root, season):
    """FF_DATA.briefs: this season's player briefs, or None with a WARNING
    when there is no file. Never another season's: a file that says so, or
    has another schema, stops the build."""
    path = os.path.join(root, BRIEFS_TEMPLATE.format(season=season))
    if not season or not os.path.exists(path):
        print(f"WARNING: no player briefs for {season} (run engine/player_briefs.py)")
        return None
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    if d.get("schema") != BRIEFS_SCHEMA or d.get("season") != season:
        sys.exit(f"ERROR: {path} is {d.get('schema')} for {d.get('season')}, "
                 f"need {BRIEFS_SCHEMA} for {season}")
    return d


def brief_injury(briefs, name):
    """{"status", "src", "asof"} for a player his brief puts on a list, else None."""
    b = ((briefs or {}).get("byName") or {}).get(name)
    if not b or not b.get("out"):
        return None
    st = next(f for f in b["facts"] if f["k"] == "status")
    return {"status": st["t"], "src": st["src"], "asof": st["date"]}


# ------------------------------------------------------------- provenance
def git_asof(root, rel):
    """Commit time of a tracked, unmodified file, else its mtime, with the
    source named. NOT used inside the bundle (it would make the bundle
    depend on checkout/commit state); engine/draft_preflight.py uses it to
    age files that carry no date of their own."""
    try:
        dirty = subprocess.run(["git", "-C", root, "status", "--porcelain", "--", rel],
                               capture_output=True, text=True, timeout=20)
        if not dirty.returncode and not dirty.stdout.strip():
            out = subprocess.run(["git", "-C", root, "log", "-1", "--format=%ct", "--", rel],
                                 capture_output=True, text=True, timeout=20).stdout.strip()
            if out:
                return _utc(int(out)), "git commit"
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return _utc(int(os.path.getmtime(os.path.join(root, rel)))), "mtime (uncommitted)"


def _utc(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def manifest_entry(root, rel, asof=None, asof_src=None):
    """sha256, size and as-of date of one input. The date comes only from
    the file's content (a fetch stamp, a board hash, a note header) so the
    bundle stays a pure function of file contents; a file with no date in
    it gets asof None and says so."""
    path = os.path.join(root, rel)
    if not os.path.exists(path):
        return {"path": rel.replace(os.sep, "/"), "missing": True}
    return {"path": rel.replace(os.sep, "/"), "sha256": db.sha256_file(path),
            "bytes": os.path.getsize(path), "asof": asof,
            "asofSrc": asof_src or "no date in the file's content"}


def board_derived_asof(path, board_sha, rank_asof):
    """A room file is as fresh as the board it was built from: its
    board_sha256 column names that board."""
    try:
        with open(path, newline="", encoding="utf-8") as f:
            shas = {r.get("board_sha256") or "" for r in csv.DictReader(f)}
    except OSError:
        return None, None
    if shas == {board_sha}:
        return rank_asof, "built from the current board (board_sha256 matches)"
    if shas == {""}:
        return None, "no board_sha256 column: cannot tell which board it was built from"
    return None, "board_sha256 names a different board: stale, rebuild it"


def notes_entry(root, headers):
    """One manifest entry for data/notes: sha256 over sorted (name, sha)."""
    d = os.path.join(root, "data", "notes")
    h = hashlib.sha256()
    n = 0
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".md"):
            h.update(fn.encode() + b"\0" + db.sha256_file(os.path.join(d, fn)).encode() + b"\n")
            n += 1
    dates = sorted(x["asof"] for x in headers.values())
    return {"path": "data/notes/", "sha256": h.hexdigest(), "files": n,
            "asof": dates[-1] if dates else None, "asofOldest": dates[0] if dates else None,
            "asofSrc": "note headers ('as of' date, newest)"}


def content_hash(data):
    body = {k: v for k, v in data.items() if k != "build"}
    blob = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(blob.encode("utf-8")).hexdigest()


def generated_at(files):
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch:
        return _utc(int(epoch)), "SOURCE_DATE_EPOCH"
    dates = [f["asof"] for f in files if f.get("asof")]
    if not dates:
        return None, "none"
    return max(dates), "newest input as-of date (no wall clock)"


# ------------------------------------------------------------------ build
def build_bundle(root=REPO, team_asof=None, quiet=False):
    """Returns (bundle text, data dict). Pure function of the files under
    `root` (and SOURCE_DATE_EPOCH)."""
    log = (lambda *a: None) if quiet else print
    ranks_dir = os.path.join(root, "data", "ranks")
    for fname in FORMATS.values():
        if not os.path.exists(os.path.join(ranks_dir, fname)):
            sys.exit(f"ERROR: missing CSV {os.path.join(ranks_dir, fname)}")
    rank_sources = db.load_rank_sources(ranks_dir)
    fetched_at = rank_sources.get("fetched_at")
    season = db.board_season(rank_sources)
    league = None
    if os.path.exists(os.path.join(root, LEAGUE_REL)):
        with open(os.path.join(root, LEAGUE_REL), encoding="utf-8") as f:
            league = json.load(f)
    rules = None
    if os.path.exists(os.path.join(root, RULES_REL)):
        with open(os.path.join(root, RULES_REL), encoding="utf-8") as f:
            rules = json.load(f)

    resolved = db.resolve_boards(root, team_asof)
    headers = resolved["notes"]
    cutoff = resolved["cutoff"]
    season_warnings = list(resolved["warnings"])

    def seasoned(template, s):
        rel, used, warn = db.season_file(root, template, s)
        if warn:
            season_warnings.append(warn)
        return rel, used
    room_rel = {fmt: seasoned(t, season)[0] for fmt, t in ROOM_TEMPLATE.items()}
    opp_rel, opp_season = seasoned(OPP_TEMPLATE, season - 1 if season else None)
    roster_rel, _ = seasoned(ROSTER_TEMPLATE, season)
    for w in season_warnings:
        print(f"WARNING: {w}")
    board_sha = {fmt: db.sha256_file(os.path.join(ranks_dir, fname))
                 for fmt, fname in FORMATS.items()}
    briefs = load_briefs(root, season)

    team_log = {"cutoff": cutoff, "changed": [], "conflicts": 0, "carried": 0,
                "depthUsed": resolved["depth_used"]}

    def extra_for(fmt):
        def extra(row):
            key = (db.norm_name(row["Player"]), (row["POS"] or "").strip())
            res = resolved["formats"][fmt][key]
            src = res["price_src"]
            board_team = (row["Team"] or "").strip()
            out = {"price": res["price"], "priceSrc": src, "priceFallback": src != "board",
                   "teamSrc": res["team_src"], "teamAsof": res["team_asof"]}
            if res["team"]:
                out["team"] = res["team"]
                if res["bye"]:
                    out["bye"] = res["bye"]
            if res["team"] and res["team"] != db.norm_team(board_team):
                out["teamBoard"] = board_team
                team_log["changed"].append((fmt, row["Player"], board_team, res["team"],
                                            res["team_src"], res["team_asof"]))
            if res["conflict"]:
                out["teamConflict"] = res["conflict"]
                team_log["conflicts"] += 1
            if res["team_src"] == "carried":
                team_log["carried"] += 1
            injury = brief_injury(briefs, (row["Player"] or "").strip())
            if injury:
                out["injury"] = injury
            return out
        return extra

    formats = {}
    opp = load_opportunity(root, opp_rel)
    for fmt, fname in FORMATS.items():
        formats[fmt] = load_format(os.path.join(ranks_dir, fname), opp, OPP_FMT[fmt],
                                   load_rooms(room_rel[fmt], root), extra_for(fmt), log)
        n_fb = sum(p["priceFallback"] and p["priceSrc"] != "none" for p in formats[fmt])
        n_none = sum(p["priceSrc"] == "none" for p in formats[fmt])
        log(f"{fmt}: {len(formats[fmt])} players from {fname}; "
            f"{n_fb} priced by fallback, {n_none} unpriced")
    log(f"teams: {len(team_log['changed'])} rows changed from the board CSV, "
        f"{team_log['conflicts']} with disagreeing sources, {team_log['carried']} "
        f"only from an undated carried value (team sources up to {cutoff})")
    for fmt, name, old, new, src, asof in team_log["changed"]:
        if fmt == "STD":
            log(f"  team {name}: board {old or '—'} -> {new} ({src} {asof})")

    nc = note_counts(root, season)
    log(f"notes: retired, none bundled ({nc['files']} files in data/notes/, "
        f"{nc['prevSeason']} from a season before {season}, {nc['undated']} undated; "
        f"this season's headers are a team source only)")
    gems = load_gems(root, season, log)
    log(f"gems: {'none for season ' + str(season) if gems is None else gems['file']}"
        + ("" if gems is None else f" — {gems['count']} kept, {gems['dropped']} dropped, "
                                   f"{gems['malformed']} malformed lines skipped"))

    if briefs is not None:
        names = {p["name"] for p in formats["STD"]}
        log(f"briefs: {len(briefs['byName'])} players as of {briefs['asof']}, "
            f"{sum(bool(p.get('injury')) for p in formats['STD'])} on a list; "
            f"{len(set(briefs['byName']) - names)} not on this board")

    rank_asof = (fetched_at or "").replace("+00:00", "Z") or None
    files = [manifest_entry(root, os.path.join("data", "ranks", f), rank_asof,
                            "SOURCES.json fetched_at")
             for f in [*FORMATS.values(), "SOURCES.json"]]
    files.append(notes_entry(root, headers))
    for f in FORMATS:
        rel = room_rel[f]
        if os.path.exists(os.path.join(root, rel)):
            files.append(manifest_entry(root, rel, *board_derived_asof(
                os.path.join(root, rel), board_sha[f], rank_asof)))
    files.append(manifest_entry(root, opp_rel, None,
                                f"{opp_season} season usage (static after the season)"))
    files.append(manifest_entry(root, roster_rel, None,
                                "preseason roster snapshot; no date in content (preflight F5 ages it)"))
    if team_log["depthUsed"]:
        depth_rel = resolved["depth_rel"]
        depth_dates = [d["asof"] for d in db.load_depth_teams(os.path.join(root, depth_rel)).values()]
        files.append(manifest_entry(root, depth_rel, max(depth_dates), "newest dt row"))
    if gems is not None:
        files.append(manifest_entry(root, GEMS_TEMPLATE.format(season=season), None,
                                    f"Reddit gems for season {season}"))
    if briefs is not None:
        files.append(manifest_entry(root, BRIEFS_TEMPLATE.format(season=season), briefs["asof"],
                                    "the briefs' own as-of day"))
    if league is not None:
        files.append(manifest_entry(root, LEAGUE_REL, None,
                                    f"ESPN league settings for the {league.get('draft_date')} draft"))
    if rules is not None:
        files.append(manifest_entry(root, RULES_REL, None,
                                    f"draft rules version {rules.get('version')}"))
    gen, gen_src = generated_at(files)

    data = {
        "generatedAt": gen,
        "season": season,
        # The season the ppgPrev/gPrev/xfp fields describe: the
        # opportunity file actually used (normally season - 1).
        "prevSeason": opp_season if opp else None,
        "rankSources": rank_sources,
        "formats": formats,
        # Retired (module doc): no note text for display or the AI prompt.
        "notes": {},
        "notesRetired": True,
        "notesSeason": season,
        "notesFiles": nc["files"],
        "notesPrevSeason": nc["prevSeason"],
        "notesUndated": nc["undated"],
        "gems": gems,
        "briefs": briefs,
        "league": league,
        "rules": rules,
        "positions": {"board": list(db.SKILL), "absent": ABSENT_POSITIONS},
        "checks": {
            "seasonFiles": season_warnings,
            "teams": {"cutoff": cutoff, "changed": len(team_log["changed"]),
                      "conflicts": team_log["conflicts"], "carried": team_log["carried"]},
            "priceChain": list(db.PRICE_SOURCES),
        },
        "manifest": {"files": files, "boardSha256": board_sha},
    }
    data["build"] = {"schema": SCHEMA, "contentHash": content_hash(data),
                     "generatedAt": gen, "generatedAtSrc": gen_src}
    text = ("// Generated by build_data.py — do not edit by hand.\n"
            f"// {data['build']['contentHash']} · inputs as of {gen}\n"
            "window.FF_DATA = "
            + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n")
    return text, data


def read_bundle(path=OUT_PATH):
    """The FF_DATA dict of a bundle on disk."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    start = text.index("window.FF_DATA = ") + len("window.FF_DATA = ")
    return json.loads(text[start:text.rindex(";")]), text


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--team-asof", help="newest team-source date to use "
                    "(default: board fetch date + 7 days; 'none' = no limit)")
    ap.add_argument("--check", action="store_true",
                    help="rebuild in memory and exit 1 if the bundle on disk differs")
    args = ap.parse_args()
    text, data = build_bundle(REPO, args.team_asof, quiet=args.check)
    if args.check:
        with open(OUT_PATH, encoding="utf-8") as f:
            same = f.read() == text
        print(f"{OUT_REL}: {'up to date' if same else 'STALE — rerun build_data.py'} "
              f"({data['build']['contentHash']})")
        sys.exit(0 if same else 1)
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write(text)
    size_mb = os.path.getsize(OUT_PATH) / (1024 * 1024)
    print(f"wrote {OUT_PATH} ({size_mb:.2f} MB) {data['build']['contentHash']}")


if __name__ == "__main__":
    main()
