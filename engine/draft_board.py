"""Shared draft-board rules: one price chain, one team resolver.

Stdlib only: webapp/build_data.py and engine/update_ranks.py run in CI
with a bare python3, and analysis/position_room.py and
engine/draft_preflight.py import the same rules, so the board, the depth
rooms and the preflight can never price or place a player differently.

SEASON: every season-named input (depth_<season>.csv, position_room_
<season>.csv, roster_<season>.parquet, ...) is found by `season_file`
from the board's own season (SOURCES.json `season`, else the year of its
fetched_at), never from a year written into the code. A missing file for
that season falls back to the newest older one with a warning.

PRICE (an overall-pick-equivalent number) for a board row in format F
is the first of:
  1. "board"      F's own FFC 12-team ADP (the number the board shows)
  2. "sleeper"    F's Sleeper ADP (Sleeper_ADP column when update_ranks
                  wrote one, else the Sleeper_Rank order: QB/RB/WR/TE
                  only, so it runs a little early against real picks)
  3. "espn"       ESPN overall ADP order (all positions, all ESPN leagues)
  4. "ffc_<fmt>"  another format's FFC ADP, nearest format first
  5. "none"       nothing priced him: price is None
Only "board" is the board rank. Every other source is a fallback that
exists so a row can say "no ADP; priced by Sleeper 190 = round 16"; it
must never be shown as, or sorted into, the board's Rank column.

TEAM for a row is the freshest dated source among: this format's FFC row
(dated by SOURCES.json fetched_at; only ranked rows), another format's
FFC row, a Team_Src/Team_Asof pair update_ranks wrote, the player's note
header ("as of" date) and any extra dated feed (e.g. the weekly depth
chart). An unranked row's Team with no Team_Src was carried forward from
an older board, so it is undated and loses to any dated source. Sources
dated after `asof_max` are ignored so a rebuild late in the season does
not quietly mix in-season teams into a preseason board.
"""
from __future__ import annotations

import csv
import hashlib
import math
import os
import re

SKILL = ("QB", "RB", "WR", "TE")
FORMATS = {"STD": "std_with_depth.csv",
           "0.5PPR": "0.5_ppr_with_depth.csv",
           "PPR": "ppr_with_depth.csv"}
# Suffix of the per-format sidecar files (position_room_<season>{sfx}.csv);
# STD keeps the historical bare name.
FORMAT_SUFFIX = {"STD": "", "0.5PPR": "_half", "PPR": "_ppr"}
FFC_LABEL = {"STD": "ffc_std", "0.5PPR": "ffc_half", "PPR": "ffc_ppr"}
# Nearest scoring format first when F's own board has no price.
OTHER_FORMATS = {"STD": ("0.5PPR", "PPR"),
                 "0.5PPR": ("PPR", "STD"),
                 "PPR": ("0.5PPR", "STD")}
PRICE_SOURCES = ("board", "sleeper", "espn", "ffc_std", "ffc_half",
                 "ffc_ppr", "none")
DEFAULT_TEAMS = 12          # FFC samples 12-team rooms

# Team codes are compared in one spelling (the board's): nflverse "LA",
# old "JAC", ESPN "WSH" etc. all map onto it.
TEAM_ALIASES = {"LA": "LAR", "STL": "LAR", "JAC": "JAX", "WSH": "WAS",
                "OAK": "LV", "LVR": "LV", "SD": "LAC", "ARZ": "ARI",
                "GNB": "GB", "KAN": "KC", "NOR": "NO", "NWE": "NE",
                "SFO": "SF", "TAM": "TB", "BLT": "BAL", "CLV": "CLE",
                "HST": "HOU"}
# Same-date tie-break: a market feed fetched that day beats a note
# written that day, which beats a depth chart scrape.
SOURCE_PRIORITY = {"ffc": 6, "sleeper": 5, "espn": 5, "ffc_std": 4,
                   "ffc_half": 4, "ffc_ppr": 4, "note": 3, "depth": 2,
                   "carried": 0}

_SUFFIX = re.compile(r"\s+(?:jr|sr|ii|iii|iv|v)\.?$", re.I)
NOTE_HEADER = re.compile(
    r"^\*\*(?P<name>.+?)\*\*\s*\((?P<team>[A-Z]{2,3}),\s*(?P<pos>[A-Z/]+)"
    r"(?:,\s*bye\s*(?P<bye>\d+))?[^)]*\).*?as of\s+(?P<asof>\d{4}-\d{2}-\d{2})")


# ----------------------------------------------------------------- basics
def norm_name(name: str) -> str:
    n = (name or "").strip().lower()
    n = n.replace(".", "").replace("'", "").replace("’", "")
    n = _SUFFIX.sub("", n)
    return re.sub(r"\s+", " ", n).strip()


def norm_team(code) -> str:
    c = (code or "").strip().upper()
    return TEAM_ALIASES.get(c, c)


def to_float(v):
    try:
        f = float(str(v).strip())
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) and 0 < f < 999 else None


def draft_round(price, teams: int = DEFAULT_TEAMS):
    """Round an overall pick lands in (pick 12.4 -> round 2 at 12 teams)."""
    if price is None:
        return None
    return max(1, -(-int(round(float(price))) // teams))


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_boards(ranks_dir):
    """{fmt: [row dicts]} for every format file that exists."""
    out = {}
    for fmt, fname in FORMATS.items():
        p = os.path.join(ranks_dir, fname)
        if os.path.exists(p):
            out[fmt] = read_rows(p)
    return out


def board_index(boards):
    """{fmt: {(norm name, pos): row}}; the first row wins on duplicates."""
    out = {}
    for fmt, rows in boards.items():
        idx = out.setdefault(fmt, {})
        for r in rows:
            idx.setdefault((norm_name(r.get("Player", "")),
                            (r.get("POS") or "").strip()), r)
    return out


# ------------------------------------------------------------------ price
def price_for(fmt: str, row: dict, index: dict):
    """(price, src) for one board row of format `fmt`; see module doc."""
    adp = to_float(row.get("ADP"))
    if adp is not None:
        return adp, "board"
    slp = to_float(row.get("Sleeper_ADP")) or to_float(row.get("Sleeper_Rank"))
    if slp is not None:
        return slp, "sleeper"
    espn = to_float(row.get("ESPN_Rank"))
    if espn is not None:
        return espn, "espn"
    key = (norm_name(row.get("Player", "")), (row.get("POS") or "").strip())
    for other in OTHER_FORMATS.get(fmt, ()):
        o = index.get(other, {}).get(key)
        if o is not None and to_float(o.get("ADP")) is not None:
            return to_float(o["ADP"]), FFC_LABEL[other]
    return None, "none"


def price_label(price, src, teams: int = DEFAULT_TEAMS) -> str:
    """Plain words for a price: 'board ADP 79.8 (round 7)' or
    'no board ADP; priced by Sleeper 190 = round 16'."""
    if src == "none" or price is None:
        return "no board ADP and no fallback price"
    r = draft_round(price, teams)
    if src == "board":
        return f"board ADP {price:g} (round {r})"
    name = {"sleeper": "Sleeper", "espn": "ESPN",
            "ffc_std": "FFC standard", "ffc_half": "FFC half-PPR",
            "ffc_ppr": "FFC PPR"}.get(src, src)
    return f"no board ADP; priced by {name} {price:g} = round {r}"


# ------------------------------------------------------------------- team
def parse_note_header(text: str):
    """{'team','pos','bye','asof'} from a note's first line, or None."""
    first = (text or "").lstrip().split("\n", 1)[0]
    m = NOTE_HEADER.match(first)
    if not m:
        return None
    return {"team": norm_team(m["team"]), "pos": m["pos"],
            "bye": m["bye"] or "", "asof": m["asof"]}


def load_note_headers(notes_dir):
    """{(norm name, pos): header} for every note file with a header."""
    out = {}
    if not os.path.isdir(notes_dir):
        return out
    for fn in sorted(os.listdir(notes_dir)):
        if not fn.endswith(".md"):
            continue
        with open(os.path.join(notes_dir, fn), encoding="utf-8") as f:
            h = parse_note_header(f.read(400))
        if h:
            out.setdefault((norm_name(fn[:-3]), h["pos"]), h)
    return out


def load_depth_teams(path):
    """{(norm name, pos): {'team','asof'}} from a dated depth-chart CSV
    (data/weekly/depth_<season>.csv: dt, team, player_name, pos_abb); the
    newest row per player wins. {} if the file is missing."""
    out = {}
    if not path or not os.path.exists(path):
        return out
    for r in read_rows(path):
        asof = (r.get("dt") or "")[:10]
        key = (norm_name(r.get("player_name", "")), (r.get("pos_abb") or "").strip())
        if asof and (key not in out or asof > out[key]["asof"]):
            out[key] = {"team": norm_team(r.get("team")), "asof": asof}
    return out


def team_candidates(fmt, row, index, fetched_date, notes=None, depth=None):
    """Every team claim for one board row: [{src, team, bye, asof}]."""
    key = (norm_name(row.get("Player", "")), (row.get("POS") or "").strip())
    out = []
    ranked = to_float(row.get("ADP")) is not None or (row.get("Rank") or "").strip()
    src = (row.get("Team_Src") or "").strip()
    if src:   # update_ranks recorded where this row's team came from
        out.append({"src": src if src != "previous" else "carried",
                    "team": norm_team(row.get("Team")), "bye": row.get("Bye") or "",
                    "asof": (row.get("Team_Asof") or "")[:10] or None})
    elif ranked:
        out.append({"src": "ffc", "team": norm_team(row.get("Team")),
                    "bye": row.get("Bye") or "", "asof": fetched_date})
    else:
        out.append({"src": "carried", "team": norm_team(row.get("Team")),
                    "bye": row.get("Bye") or "", "asof": None})
    for other in OTHER_FORMATS.get(fmt, ()):
        o = index.get(other, {}).get(key)
        if o is not None and ((o.get("Rank") or "").strip()
                              or to_float(o.get("ADP")) is not None):
            out.append({"src": FFC_LABEL[other], "team": norm_team(o.get("Team")),
                        "bye": o.get("Bye") or "", "asof": fetched_date})
    h = (notes or {}).get(key)
    if h:
        out.append({"src": "note", "team": h["team"], "bye": h["bye"],
                    "asof": h["asof"]})
    d = (depth or {}).get(key)
    if d:
        out.append({"src": "depth", "team": d["team"], "bye": "",
                    "asof": d["asof"]})
    return [c for c in out if c["team"]]


def resolve_team(cands, asof_max=None):
    """Pick the freshest claim. Returns {team, bye, src, asof, conflict}
    where conflict lists the in-window claims naming another team."""
    usable = [c for c in cands
              if not (asof_max and c["asof"] and c["asof"] > asof_max)]
    if not usable:
        return {"team": "", "bye": "", "src": "none", "asof": None, "conflict": []}
    best = max(usable, key=lambda c: (c["asof"] or "", SOURCE_PRIORITY.get(c["src"], 1)))
    bye = best["bye"] or next((c["bye"] for c in sorted(
        usable, key=lambda c: (c["asof"] or ""), reverse=True)
        if c["team"] == best["team"] and c["bye"]), "")
    conflict = [{"src": c["src"], "team": c["team"], "asof": c["asof"]}
                for c in usable if c["team"] != best["team"]]
    return {"team": best["team"], "bye": str(bye), "src": best["src"],
            "asof": best["asof"], "conflict": conflict}


# ------------------------------------------------------ whole-board resolve
TEAM_WINDOW_DAYS = 7
DEPTH_TEMPLATE = os.path.join("data", "weekly", "depth_{season}.csv")


def load_rank_sources(ranks_dir):
    p = os.path.join(ranks_dir, "SOURCES.json")
    if not os.path.exists(p):
        return {}
    import json
    with open(p, encoding="utf-8") as f:
        return json.load(f)


# ----------------------------------------------------------------- season
def current_season(today=None) -> int:
    """The draft season for a date: its calendar year (drafts happen in
    Aug/Sep of the season year). `today` is a date/datetime, else now."""
    from datetime import date
    return (today or date.today()).year


def board_season(sources):
    """The season the board was fetched for: SOURCES.json `season`, else
    the year of its fetched_at, else None."""
    s = (sources or {}).get("season")
    if isinstance(s, int) or (isinstance(s, str) and s.isdigit()):
        return int(s)
    f = ((sources or {}).get("fetched_at") or "")[:4]
    return int(f) if f.isdigit() else None


def season_file(root, template, season):
    """(rel path, season used, warning or None) for a season-named input
    such as data/weekly/depth_{season}.csv. Uses `season`'s file when it
    exists; otherwise the newest file for an earlier season, with a
    warning that says so; otherwise the wanted (missing) path."""
    want = template.format(season=season) if season else None
    if want and os.path.exists(os.path.join(root, want)):
        return want, season, None
    d, base = os.path.split(template)
    rx = re.compile("^" + re.escape(base).replace(re.escape("{season}"), r"(\d{4})") + "$")
    found = []
    if os.path.isdir(os.path.join(root, d)):
        for fn in os.listdir(os.path.join(root, d)):
            m = rx.match(fn)
            if m and (season is None or int(m.group(1)) < season):
                found.append(int(m.group(1)))
    if found:
        used = max(found)
        rel = template.format(season=used)
        return rel, used, (f"{want or template} missing: falling back to {rel} "
                           f"(season {used}, not the board's season {season})")
    return want or template, season, None


def team_cutoff(fetched_at, team_asof=None):
    """Newest team-source date to trust: `team_asof` if given ('none' =
    no limit), else the board's fetch date + TEAM_WINDOW_DAYS. Keeps a
    late-season rebuild from mixing in-season teams into a preseason
    board while still using any note written after a stale fetch."""
    from datetime import date, timedelta
    if team_asof == "none":
        return None
    if team_asof:
        return team_asof
    d = (fetched_at or "")[:10]
    if not d:
        return None
    return (date.fromisoformat(d) + timedelta(days=TEAM_WINDOW_DAYS)).isoformat()


def resolve_boards(root, team_asof=None):
    """{fmt: {(norm name, pos): resolved row}} for every board row, with
    price, price_src, team, bye, team_src, team_asof, conflict and the
    raw CSV row. The one place board price and team are decided."""
    ranks_dir = os.path.join(root, "data", "ranks")
    sources = load_rank_sources(ranks_dir)
    season = board_season(sources)
    fetched_date = (sources.get("fetched_at") or "")[:10] or None
    cutoff = team_cutoff(sources.get("fetched_at"), team_asof)
    boards = load_boards(ranks_dir)
    index = board_index(boards)
    # A note written for an earlier season is not a team source for this
    # board (its player may have moved since). Note TEXT is retired (no
    # note reaches the bundle; see webapp/build_data.py), but this season's
    # note headers stay a dated team source here.
    notes = {k: h for k, h in load_note_headers(os.path.join(root, "data", "notes")).items()
             if not season or int(h["asof"][:4]) >= season}
    depth_rel, depth_season, depth_warn = season_file(root, DEPTH_TEMPLATE, season)
    if depth_warn:
        # Another season's depth chart is never a team source (AGENTS.md: no
        # season reads another season's file). Its rows are dated, so last
        # December's teams would beat this board's carried teams.
        depth_warn = (f"{DEPTH_TEMPLATE.format(season=season)} missing: no depth-chart "
                      f"teams used (season {depth_season}'s file is not this board's season)")
        depth = {}
    else:
        depth = load_depth_teams(os.path.join(root, depth_rel))
    out = {}
    for fmt, rows in boards.items():
        res = out.setdefault(fmt, {})
        for r in rows:
            key = (norm_name(r.get("Player", "")), (r.get("POS") or "").strip())
            if key in res:
                continue
            price, src = price_for(fmt, r, index)
            t = resolve_team(team_candidates(fmt, r, index, fetched_date, notes, depth),
                             cutoff)
            res[key] = {"name": r["Player"], "pos": key[1], "price": price,
                        "price_src": src, "team": t["team"], "bye": t["bye"],
                        "team_src": t["src"], "team_asof": t["asof"],
                        "conflict": t["conflict"], "row": r}
    return {"formats": out, "cutoff": cutoff, "fetched_at": sources.get("fetched_at"),
            "season": season, "depth_rel": depth_rel,
            "warnings": [depth_warn] if depth_warn else [],
            "depth_used": any(not cutoff or d["asof"] <= cutoff for d in depth.values()),
            "notes": notes}
