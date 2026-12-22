#!/usr/bin/env python3
"""Draft-morning preflight: is the data on the draft tool's screen the data
you think it is? Deterministic (the only LLM call is A1, which tests that
Ask AI answers; --no-ai skips it): prints a pass/fail table and exits 1 on
any FAIL (or UNKNOWN, unless --allow-unknown).

    .venv-league-sim/bin/python engine/draft_preflight.py            # reads ESPN
    .venv-league-sim/bin/python engine/draft_preflight.py --no-espn  # offline

    .venv-league-sim/bin/python engine/draft_preflight.py --recheck  # near draft time

ESPN is read only (League.draft_settings: mSettings). When the read works the
league shape is written to data/draft_league.json; webapp/build_data.py
bundles it as FF_DATA.league so the app's teams/rounds/slot/scoring come
from the league, not from defaults. After that file changes, rebuild:
`python3 webapp/build_data.py`, then run this again.

The season is never a year written in this file: --season, else the calendar
year of --today/now (a draft happens in Aug/Sep of its season). --today
stands in for the clock (tests, replays).

--recheck (run within an hour of the draft) re-reads the draft settings
from ESPN through the same read and FAILS if pick_order, my_slot, teams,
rounds or draft_date differ from the morning's data/draft_league.json. It
never rewrites that file; rerun engine/draft_data.sh to take the change.

Keepers and traded picks: the league record keeps ESPN's `keepers`
(keeperCount) and a `pick_owners` list (one team id per overall pick,
teams x rounds long). ESPN's league settings do not show traded picks, so
pick_owners is never read from ESPN: the owner adds it to
data/draft_league.json by hand, and a later ESPN read of the same season
keeps it.

Checks and thresholds (the reason for each is in its function):
  S1  league season = bundle season = current season, and the
      board's own price dates (fetched_at, each FFC sample end_date)
      are in the season the board claims                       FAIL otherwise
  D1  the league's draft date is still ahead                  FAIL if past
  L*  league vs the board and the bundle (teams, rounds, slot, scoring,
      bundle league block)                                     FAIL on mismatch
  L5  starting slots only QB, RB, WR, TE, K, D/ST and one RB/WR flex
      (1 QB)                                                   FAIL names the others
  L6  snake draft, no keepers                                  FAIL otherwise;
      no pick_owners: WARN (straight snake assumed); a bad
      pick_owners (length, unknown team id) FAIL
  F1  board ADP fetched within 36 h before the draft            FAIL beyond
  F6  board ADP fetched within 48 h of now                      FAIL beyond
  F2  FFC sample ends within 3 days of the draft, >= 500 drafts WARN
  F3  FFC sample rounds >= league rounds                       WARN (tail priced
      by the fallback chain)
  F4  notes are retired: a bundle with no notes PASSes and says so
      (with the count of note files and of last season's); a bundle
      that still carries notes WARNs, and FAILs if any is > 14 d old
  F5  roster parquet <= 7 days old                              WARN; > 30 d FAIL
  P1  league's picks without a true board price (fresh board)  WARN > 5 %, FAIL > 20 %;
      a board > 7 d from the draft, or a past draft, is WARN "stale, offseason"
      (F1/F6 carry the FAIL)
  P2  rows priced by any source >= teams x rounds x 1.25       FAIL otherwise; the
      league's picks counted by price source
  T1  board teams: none in range from an undated carried value  FAIL; conflicts WARN
  T2  notes written about a player's previous team              WARN
  B1  bundle hash and inputs match the files on disk            FAIL
  B2  the bundle has this season's player briefs, dated within
      48 h before the draft                                    FAIL otherwise
  B3  no club's transaction page failed or is partial, and each of the 150 cheapest
      players has a brief                                      WARN names them
  N1  duplicate / substring-ambiguous names for the matcher     FAIL dup, WARN substr
  K1  K and D/ST on the board or declared absent                FAIL otherwise
  A1  Ask AI answers one tiny prompt through local_server       FAIL with the CLI's
      error; SKIP with --no-ai. The decision card needs no AI.
  R1  (--recheck) draft settings unchanged since the morning    FAIL on any change
"""
import argparse
import json
import math
import os
import sys
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "webapp"))
import draft_board as db                                   # noqa: E402

LEAGUE_REL = os.path.join("data", "draft_league.json")
BUNDLE_REL = os.path.join("webapp", "data", "players-data.js")
FORMAT_OF = {"std": "STD", "half": "0.5PPR", "ppr": "PPR"}
FFC_OF = {"STD": "standard", "0.5PPR": "half-ppr", "PPR": "ppr"}
# The decision card's lineup model: 1 QB, RB, WR, TE, K, D/ST and exactly
# one RB/WR flex. Any other starting slot is a league it cannot plan for.
APP_STARTERS = {"QB", "RB", "WR", "TE", "K", "DST"}
APP_FLEX_SLOT = "RB/WR"
NON_STARTING = {"BE", "IR"}
# Plain words for the slots espn_league.draft_settings_from_payload names
# (an ESPN slot id it does not name arrives as the bare number).
SLOT_WORDS = {"OP": "OP (superflex: QB/RB/WR/TE)", "FLEX": "FLEX (RB/WR/TE flex)",
              "WR/TE": "WR/TE flex", "1": "ESPN slot 1 (TQB)",
              **{str(k): f"ESPN slot {k} ({n}, IDP)" for k, n in
                 ((8, "DT"), (9, "DE"), (10, "LB"), (11, "DL"), (12, "CB"),
                  (13, "S"), (14, "DB"), (15, "DP"))},
              "18": "ESPN slot 18 (P)", "19": "ESPN slot 19 (HC)"}

BOARD_MAX_HOURS = 36
BOARD_NOW_MAX_HOURS = 48
OFFSEASON_DAYS = 7               # board this far from the draft: coverage not meaningful
PRICED_MARGIN = 1.25             # rows priced by any source per league pick
RECHECK_FIELDS = ("pick_order", "my_slot", "teams", "rounds", "draft_date")
RECHECK_REMIND_HOURS = 2
AI_TIMEOUT = 90
FFC_END_MAX_DAYS = 3
FFC_MIN_DRAFTS = 500
NOTES_FAIL_DAYS = 14             # only a bundle that still carries notes is aged
ROSTER_WARN_DAYS, ROSTER_FAIL_DAYS = 7, 30
BRIEFS_MAX_HOURS = 48
BRIEFS_CHEAPEST = 150
COVER_WARN, COVER_FAIL = 0.05, 0.20

PASS, WARN, FAIL, UNKNOWN, SKIP = "PASS", "WARN", "FAIL", "UNKNOWN", "SKIP"


class Report:
    def __init__(self):
        self.rows = []
        self.notes = []          # lines printed after the table

    def add(self, cid, name, status, detail):
        self.rows.append({"id": cid, "check": name, "status": status, "detail": detail})

    def failed(self, allow_unknown=False):
        bad = {FAIL} | (set() if allow_unknown else {UNKNOWN})
        return [r for r in self.rows if r["status"] in bad]

    def table(self):
        w = max(len(r["check"]) for r in self.rows)
        lines = [f"{'id':<4} {'check':<{w}}  {'status':<7} detail", "-" * (w + 40)]
        for r in self.rows:
            lines.append(f"{r['id']:<4} {r['check']:<{w}}  {r['status']:<7} {r['detail']}")
        return "\n".join(lines)


def parse_dt(s):
    if not s:
        return None
    s = s.replace("Z", "+00:00")
    if len(s) == 10:
        return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
    d = datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


# ------------------------------------------------------------------ league
def read_league(args):
    """(settings dict or None, source words)."""
    if args.league_json:
        with open(args.league_json, encoding="utf-8") as f:
            d = json.load(f)
        if "settings" in d:            # a raw mSettings payload
            sys.path.insert(0, os.path.join(HERE, "weekly"))
            from espn_league import draft_settings_from_payload
            d = draft_settings_from_payload(d, args.team_id)
        return d, f"file {args.league_json}"
    if args.no_espn:
        return None, "--no-espn"
    try:
        sys.path.insert(0, os.path.join(HERE, "weekly"))
        from espn_league import League
        return League(args.season).draft_settings(), f"ESPN mSettings {args.season} (read-only)"
    except Exception as e:                       # noqa: BLE001 - reported, not raised
        msg = type(e).__name__ + (": " + str(e).split("\n")[0][:120] if str(e) else "")
        return None, f"ESPN read failed ({msg})"


def morning_league(root):
    """data/draft_league.json as the morning run wrote it, or None."""
    p = os.path.join(root, LEAGUE_REL)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def league_record(s):
    """The small JSON the webapp imports (data/draft_league.json)."""
    keep = ("season", "teams", "rounds", "lineup", "starters", "bench", "flex",
            "scoring_format", "draft_type", "pick_order", "my_team_id", "my_slot",
            "draft_date", "seconds_per_pick", "keepers", "pick_owners")
    return {k: s.get(k) for k in keep}


def carry_pick_owners(league, morning):
    """ESPN's settings never carry pick_owners (traded picks are not in
    them), so a list the owner added to data/draft_league.json survives a
    re-read of the SAME season; another season's list is dropped."""
    if league is None or league.get("pick_owners") is not None or not morning:
        return league
    if morning.get("pick_owners") is not None and morning.get("season") == league.get("season"):
        return dict(league, pick_owners=morning["pick_owners"])
    return league


def starting_slots(league):
    """{slot: count} of starting slots: `starters`, else lineup minus BE/IR."""
    st = league.get("starters")
    if st is None:
        st = {k: v for k, v in (league.get("lineup") or {}).items() if k not in NON_STARTING}
    return {k: v for k, v in st.items() if v}


def lineup_problems(league):
    """Plain words for every starting slot the decision card does not model."""
    st = starting_slots(league)
    bad = []
    if not st:
        return ["no starting lineup in the league settings"]
    for slot, n in sorted(st.items()):
        if slot in APP_STARTERS or slot == APP_FLEX_SLOT:
            continue
        bad.append(f"{SLOT_WORDS.get(slot, slot)} x{n}")
    for f in league.get("flex") or []:          # a flex slot missing from starters
        if f.get("slot") not in st and f.get("slot") != APP_FLEX_SLOT:
            bad.append(f"{SLOT_WORDS.get(f.get('slot'), f.get('slot'))} x{f.get('count')}")
    nflex = st.get(APP_FLEX_SLOT, 0)
    if nflex != 1:
        bad.append(f"RB/WR flex x{nflex} (the card models exactly one)")
    if st.get("QB") != 1:
        bad.append(f"QB x{st.get('QB') or 0} (the card models exactly one QB)")
    return bad


def snake_owner(pick_order, overall):
    """Team id that owns 0-based overall pick `overall` in a straight snake."""
    n = len(pick_order)
    rnd, pos = divmod(overall, n)
    return pick_order[pos if rnd % 2 == 0 else n - 1 - pos]


def pick_owner_problems(league):
    """([problems], traded count) for a pick_owners list."""
    po, order = league.get("pick_owners"), league.get("pick_order") or []
    teams, rounds = league.get("teams"), league.get("rounds")
    if not isinstance(po, list):
        return [f"pick_owners is {type(po).__name__}, not a list of team ids"], 0
    bad = []
    if not teams or not rounds or len(po) != teams * rounds:
        bad.append(f"pick_owners has {len(po)} entries, want teams x rounds = "
                   f"{teams} x {rounds} = {(teams or 0) * (rounds or 0)}")
    unknown = sorted({str(t) for t in po if t not in order})
    if unknown:
        bad.append(f"pick_owners names team ids not in pick_order {order}: {unknown[:6]}")
    traded = 0
    if not bad and len(order) == teams:
        traded = sum(po[i] != snake_owner(order, i) for i in range(len(po)))
    return bad, traded


def check_league(rep, league, src, bundle, sources, fmt):
    """Why: on 2026-09-06 the app ran with 15 rounds (default) in a 16-round
    league and called the draft complete at pick 181. The board is FFC
    12-team ADP, so a league of another size is mispriced outright."""
    if league is None:
        for cid, name in (("L1", "league teams"), ("L2", "league rounds"),
                          ("L3", "draft slot"), ("L4", "scoring format"),
                          ("L5", "flex / lineup"), ("L6", "draft type")):
            rep.add(cid, name, UNKNOWN, f"no league settings: {src}")
        rep.add("L7", "bundle league block", UNKNOWN, f"no league settings: {src}")
        return
    ffc_teams = (sources.get("formats", {}).get(FFC_OF[fmt], {}) or {}).get("teams")
    t = league.get("teams")
    rep.add("L1", "league teams", PASS if t and t == (ffc_teams or db.DEFAULT_TEAMS) else FAIL,
            f"{t} teams (ESPN) vs board ADP sampled from {ffc_teams}-team rooms")
    rep.add("L2", "league rounds", PASS if league.get("rounds") else FAIL,
            f"{league.get('rounds')} rounds = roster spots excluding IR")
    rep.add("L3", "draft slot", PASS if league.get("my_slot") else FAIL,
            f"slot {league.get('my_slot')} of {t} (team id {league.get('my_team_id')}, "
            f"pick order {league.get('pick_order')})")
    sf = league.get("scoring_format")
    rep.add("L4", "scoring format", PASS if sf in FORMAT_OF else FAIL,
            f"{sf} -> board {FORMAT_OF.get(sf, '?')}")
    # Why: the card plans one QB, RB/WR/TE/K/DST and one RB/WR flex; a
    # superflex, an RB/WR/TE flex, two flexes or IDP slots change what
    # every pick is worth, and nothing on the card would say so.
    bad = lineup_problems(league)
    rep.add("L5", "flex / lineup", FAIL if bad else PASS,
            f"starters {starting_slots(league)}; flex {[f.get('slot') for f in league.get('flex') or []]}"
            + ("" if not bad else " — the decision card does not support: " + "; ".join(bad)
               + " (it models 1 QB, RB, WR, TE, K, D/ST and one RB/WR flex)"))
    check_draft_type(rep, league)
    bl = (bundle or {}).get("league")
    want = league_record(league)
    if not bl:
        rep.add("L7", "bundle league block", FAIL,
                "bundle has no league block: the app falls back to its defaults "
                "(rebuild with webapp/build_data.py after this writes data/draft_league.json)")
    else:
        diff = sorted(k for k in want if bl.get(k) != want[k])
        rep.add("L7", "bundle league block", PASS if not diff else FAIL,
                "bundle matches the league" if not diff else
                f"bundle differs on {diff}: rebuild with webapp/build_data.py")


def check_draft_type(rep, league):
    """L6. Why: the card's pick math (when each of my picks comes, who
    picks between them) is a straight snake from the round-1 pick_order.
    Keepers take picks off the board and it does not model them; traded
    picks move whole picks between teams and ESPN's settings do not show
    them, so without pick_owners the snake is an assumption, said so."""
    fail, warn, words = [], [], []
    dt = league.get("draft_type")
    words.append(f"{dt} draft")
    if dt != "SNAKE":
        fail.append(f"{dt} is not a snake draft (the bots and wait costs assume a snake)")
    k = league.get("keepers")
    words.append("keepers not reported" if k is None else f"{k} keepers")
    if k:
        fail.append(f"{k} keepers per team: the card's pick math assumes every pick is "
                    "open and does not handle keepers, so its picks and wait costs are wrong")
    if league.get("pick_owners") is None:
        warn.append("traded picks cannot be read from the league settings, so pick ownership "
                    "is the straight snake from the round-1 pick_order; if any pick was traded, "
                    "add pick_owners (one team id per overall pick, teams x rounds long) to "
                    f"{LEAGUE_REL}")
    else:
        bad, traded = pick_owner_problems(league)
        fail += bad
        if not bad:
            words.append(f"pick_owners given for all {len(league['pick_owners'])} picks "
                         f"({traded} differ from the straight snake)")
    rep.add("L6", "draft type", FAIL if fail else WARN if warn else PASS,
            "; ".join(words + fail + warn))


# ------------------------------------------------------------ season/date
def board_date_problems(sources):
    """(claimed season, [dates not in it]): the board's own price dates
    (fetched_at, each FFC format's sample end_date) against the season
    SOURCES.json claims."""
    claim = db.board_season(sources)
    if claim is None:
        return None, []
    bad = []
    fa = str(sources.get("fetched_at") or "")
    if fa[:4].isdigit() and int(fa[:4]) != claim:
        bad.append(f"fetched_at {fa}")
    for name, meta in sorted((sources.get("formats") or {}).items()):
        end = str((meta or {}).get("end_date") or "")
        if end[:4].isdigit() and int(end[:4]) != claim:
            bad.append(f"{name} sample end_date {end}")
    return claim, bad


def check_season(rep, league, league_src, bundle, current, current_src, sources=None):
    """Why: on 2027 draft morning the preflight read the 2026 league and only
    warned (review 2026-11-29, bug 2). The league, the bundle and the
    calendar must name one season. And a SOURCES.json that says `season:
    2027` over 2026 prices passed (verifier, 2026-11-30): the board's own
    price dates must be in the season it claims. `sources` is
    data/ranks/SOURCES.json (default: the bundle's rankSources)."""
    b = bundle or {}
    vals = {"league": (league or {}).get("season"), "bundle": b.get("season"),
            "rankSources": (b.get("rankSources") or {}).get("season"), "current": current}
    # rankSources.season is absent from boards written before update_ranks
    # recorded it; FF_DATA.season (its fetch year) stands in for it then.
    need = [v for k, v in vals.items() if k != "rankSources" or v is not None]
    agree = None not in need and len({int(v) for v in need}) == 1
    src = b.get("rankSources") if sources is None else sources
    claim, stale = board_date_problems(src or {})
    ok = agree and not stale
    how = "SOURCES.json season" if (src or {}).get("season") is not None else "year of fetched_at"
    rep.add("S1", "seasons agree", PASS if ok else FAIL,
            f"league {vals['league']} ({league_src}), bundle {vals['bundle']} (FF_DATA.season; "
            f"rankSources.season {vals['rankSources'] or 'not recorded'}), current {current} ({current_src})"
            + ("" if agree else ": they must be one season — read this season's league "
               "(engine/draft_data.sh), refresh the board, rebuild the bundle")
            + ("" if not stale else
               f"; the board claims season {claim} ({how}) but its prices are dated "
               + ", ".join(stale) + f": those are not season {claim} prices — refetch the "
               "board (engine/draft_data.sh runs update_ranks.py) and rebuild the bundle"))


def check_draft_date(rep, draft_at, draft_src, now):
    """A league file whose draft already happened is last draft's league."""
    if draft_src == "now":
        rep.add("D1", "draft date ahead", UNKNOWN,
                "no draft date (no league and no --draft-date): checks use now")
    elif draft_at < now:
        rep.add("D1", "draft date ahead", FAIL,
                f"draft {draft_at:%Y-%m-%d %H:%M} UTC ({draft_src}) is in the past "
                f"(now {now:%Y-%m-%d %H:%M} UTC): this is an old draft's league; "
                "read this season's league from ESPN")
    else:
        hours = (draft_at - now).total_seconds() / 3600
        rep.add("D1", "draft date ahead", PASS,
                f"draft {draft_at:%Y-%m-%d %H:%M} UTC ({draft_src}), {hours:.1f} h from now")


# --------------------------------------------------------------- freshness
def check_notes(rep, root, bundle, draft_at, season):
    """F4. The per-player prose notes are retired (owner decision: no
    verdict language), so the bundle carries none for display or for the
    AI prompt. Why this check: when every note was dropped for being last
    season's, F4 still printed the age of the files on disk as if they
    were on screen (verifier, 2026-11-30). It now says what the bundle
    shows; only a bundle that still carries notes is aged (WARN: notes
    are retired, FAIL if any is older than NOTES_FAIL_DAYS)."""
    import build_data as bd
    if bundle is None:
        rep.add("F4", "notes age", UNKNOWN, "no bundle to read (B1 carries the FAIL)")
        return
    c = bd.note_counts(root, season)
    files = (f"{c['files']} note files in data/notes/, {c['prevSeason']} from a season before "
             f"{season} (last season's), {c['undated']} undated; their headers stay a dated "
             "team source only")
    carried = bundle.get("notes") or {}
    if not carried:
        flagged = bundle.get("notesRetired") is True
        rep.add("F4", "notes age", PASS if flagged else WARN,
                f"notes are retired: the bundle carries none for display ({files}); "
                "no note age applies"
                + ("" if flagged else "; the bundle has no notesRetired flag (built before "
                   "the retirement): rebuild with webapp/build_data.py"))
        return
    dated = sorted((d, n) for n, d in ((n, bd.note_asof(t)) for n, t in carried.items()) if d)
    if not dated:
        rep.add("F4", "notes age", FAIL,
                f"the bundle carries {len(carried)} notes for display although notes are retired, "
                "and none has an 'as of' date: rebuild with webapp/build_data.py")
        return
    ages = [((draft_at.date() - date.fromisoformat(d)).days, n) for d, n in dated]
    old = [n for a, n in ages if a > NOTES_FAIL_DAYS]
    rep.add("F4", "notes age", FAIL if old else WARN,
            f"the bundle carries {len(carried)} notes for display although notes are retired "
            f"(rebuild with webapp/build_data.py): oldest as of {dated[0][0]} ({ages[0][0]} d "
            f"before the draft), newest {dated[-1][0]} ({ages[-1][0]} d); {len(old)} older than "
            f"{NOTES_FAIL_DAYS} d" + (f" (e.g. {', '.join(old[:3])})" if old else "")
            + f"; {len(carried) - len(dated)} undated")


def check_freshness(rep, root, sources, draft_at, league, fmt, now=None, season=None):
    """Why: on draft day the marks were from Aug 10, the rooms from Aug 5 and
    the roster from Aug 4 while the board was from Sep 6, and nothing said so.
    The board must be same-day (ADP moves fastest that week; 36 h allows an
    overnight fetch for a morning draft)."""
    fetched = parse_dt(sources.get("fetched_at"))
    if fetched is None:
        rep.add("F1", "board ADP age", FAIL, "data/ranks/SOURCES.json has no fetched_at")
    else:
        hours = (draft_at - fetched).total_seconds() / 3600
        if hours < 0:
            rep.add("F1", "board ADP age", WARN,
                    f"fetched {sources['fetched_at']}, {-hours:.0f} h AFTER the draft time "
                    f"{draft_at:%Y-%m-%d %H:%M} UTC (replaying a past draft?)")
        else:
            rep.add("F1", "board ADP age", PASS if hours <= BOARD_MAX_HOURS else FAIL,
                    f"fetched {sources['fetched_at']}, {hours:.0f} h before the draft "
                    f"(limit {BOARD_MAX_HOURS} h)")
    # F1 is relative to the draft time, which can itself be old; F6 asks
    # how old the board is right now.
    if fetched is None:
        rep.add("F6", "board ADP age now", FAIL, "data/ranks/SOURCES.json has no fetched_at")
    elif now is not None:
        age = (now - fetched).total_seconds() / 3600
        rep.add("F6", "board ADP age now",
                WARN if age < 0 else PASS if age <= BOARD_NOW_MAX_HOURS else FAIL,
                f"fetched {sources['fetched_at']}, {age:.0f} h ({age / 24:.1f} d) before now "
                f"{now:%Y-%m-%d %H:%M} UTC (limit {BOARD_NOW_MAX_HOURS} h)"
                + ("" if age <= BOARD_NOW_MAX_HOURS else
                   ": refresh with engine/draft_data.sh (runs update_ranks.py)"))
    meta = (sources.get("formats") or {}).get(FFC_OF[fmt]) or {}
    end = meta.get("end_date")
    lag = (draft_at.date() - date.fromisoformat(end)).days if end else None
    ok = lag is not None and lag <= FFC_END_MAX_DAYS and (meta.get("total_drafts") or 0) >= FFC_MIN_DRAFTS
    rep.add("F2", f"FFC {FFC_OF[fmt]} sample", PASS if ok else WARN,
            f"{meta.get('start_date')}..{end}, {meta.get('total_drafts')} drafts "
            f"(want end within {FFC_END_MAX_DAYS} d of the draft, >= {FFC_MIN_DRAFTS} drafts)")
    rounds = (league or {}).get("rounds")
    sr = meta.get("rounds")
    if rounds and sr:
        rep.add("F3", "FFC sample depth", PASS if sr >= rounds else WARN,
                f"FFC samples {sr} rounds, league drafts {rounds}"
                + ("" if sr >= rounds else ": the tail is priced by the fallback chain (price_src)"))
    else:
        rep.add("F3", "FFC sample depth", UNKNOWN if not rounds else WARN,
                f"FFC rounds {sr}, league rounds {rounds}")
    # The roster now only supplies birthdates and deep room members: every
    # board player's team comes from the board's resolver, so 7/30 days.
    rel, _, warn = db.season_file(root, os.path.join(
        "engine", "league-sim", "data", "market", "roster_{season}.parquet"), season)
    p = os.path.join(root, rel)
    if not os.path.exists(p):
        rep.add("F5", "roster snapshot age", WARN, f"{rel} missing")
    else:
        from build_data import git_asof
        asof, how = git_asof(root, rel)
        age = max(0, (draft_at.date() - parse_dt(asof).date()).days)
        st = PASS if age <= ROSTER_WARN_DAYS else WARN if age <= ROSTER_FAIL_DAYS else FAIL
        rep.add("F5", "roster snapshot age", st, f"{rel}: {asof} ({how}), {age} d before "
                f"the draft; warn > {ROSTER_WARN_DAYS}, fail > {ROSTER_FAIL_DAYS}"
                + (f"; {warn}" if warn else ""))


# ---------------------------------------------------------------- coverage
def price_kind(src):
    return "other format" if src.startswith("ffc_") else src


def check_coverage(rep, resolved, fmt, teams, rounds, fetched=None, draft_at=None, now=None):
    """Why: 104 of 286 standard rows had no rank on draft day and Najee
    Harris went at 131 against a Sleeper price of 190 with no warning.

    P1 is measured over the league's picks (teams x rounds). Some share is
    structural: FFC samples 15 rounds (round 16 is all fallback), and
    Sleeper's fallback order counts QB/RB/WR/TE only, so it runs early
    and pulls fallback-priced players into the range. Over 20 % the board
    is missing a real share of the market. Out of season (board more
    than OFFSEASON_DAYS from the draft, or the draft already past) every
    sample is old, so the share says nothing new: WARN, and F1/F6 carry
    the FAIL.

    P2: every player likely to be drafted needs SOME price, or the card
    cannot place him: at least teams x rounds x 1.25 board rows priced by
    any source."""
    picks = teams * rounds
    rows = [r for r in resolved[fmt].values() if r["price"] is not None and r["price"] <= picks]
    fb = sorted((r for r in rows if r["price_src"] != "board"), key=lambda r: r["price"])
    share = len(fb) / len(rows) if rows else 1.0
    ex = ", ".join(f"{r['name']} ({r['price_src']} {r['price']:g})" for r in fb[:6])
    measured = (f"{len(fb)}/{len(rows)} players priced <= pick {picks} have no {fmt} board ADP "
                f"({share:.1%})")
    gap_days = abs((draft_at - fetched).total_seconds()) / 86400 if fetched and draft_at else None
    past = draft_at is not None and now is not None and draft_at < now
    if fetched is None or past or gap_days > OFFSEASON_DAYS:
        why = ("the board has no fetch date" if fetched is None else
               f"the draft ({draft_at:%Y-%m-%d}) is already past" if past else
               f"the board was fetched {gap_days:.0f} d from the draft ({draft_at:%Y-%m-%d})")
        rep.add("P1", "board price coverage", WARN,
                f"stale because offseason, not a missing-price problem: {why}, so the "
                f"ADP sample is old and this share means nothing; F1/F6 carry the FAIL. "
                f"Measured anyway: {measured}")
    else:
        st = PASS if share <= COVER_WARN else WARN if share <= COVER_FAIL else FAIL
        rep.add("P1", "board price coverage", st,
                f"{measured}; warn > {COVER_WARN:.0%}, fail > {COVER_FAIL:.0%}; "
                f"fallback-priced: {ex or 'none'}{' ...' if len(fb) > 6 else ''}")
    priced = sorted((r for r in resolved[fmt].values() if r["price"] is not None),
                    key=lambda r: r["price"])
    need = math.ceil(picks * PRICED_MARGIN)
    mix = {k: 0 for k in ("board", "sleeper", "espn", "other format")}
    for r in priced[:picks]:
        mix[price_kind(r["price_src"])] = mix.get(price_kind(r["price_src"]), 0) + 1
    mix["none"] = max(0, picks - len(priced))
    unpriced = sum(r["price"] is None for r in resolved[fmt].values())
    rep.add("P2", "every pick has a price", PASS if len(priced) >= need else FAIL,
            f"{len(priced)} {fmt} board rows priced by any source (need >= {teams} x {rounds} "
            f"x {PRICED_MARGIN} = {need}); the {picks} picks by price source: "
            + ", ".join(f"{k} {v}" for k, v in mix.items())
            + f"; {unpriced} board rows have no price at all")


def check_teams(rep, resolved, fmt, teams, rounds):
    """Why: Najee Harris showed LAC (carried from an old board) while the PPR
    feed and his own note said NYG, so he was never linked as Cam Skattebo's
    backup. A draftable player whose team rests only on a carried value is
    unverified; any disagreement between dated sources is listed."""
    limit = teams * rounds
    inr = [r for r in resolved[fmt].values() if r["price"] is not None and r["price"] <= limit]
    carried = sorted(r["name"] for r in inr if r["team_src"] == "carried")
    conf = sorted((r for r in inr if r["conflict"]), key=lambda r: r["price"])
    words = "; ".join(f"{r['name']} {r['team']} ({r['team_src']} {r['team_asof']}) vs "
                      + ", ".join(f"{c['team']} ({c['src']} {c['asof'] or 'undated'})"
                                  for c in r["conflict"]) for r in conf[:4])
    if carried:
        rep.add("T1", "board team sources", FAIL,
                f"{len(carried)} draftable players' team only from an old board: "
                + ", ".join(carried[:8]))
    else:
        rep.add("T1", "board team sources", WARN if conf else PASS,
                f"{len(conf)} draftable players with disagreeing team sources (freshest used): "
                + (words or "none"))


def check_note_moves(rep, resolved, notes, fmt):
    """A note written before a trade/signing describes the old team."""
    moved = []
    for key, r in resolved[fmt].items():
        h = notes.get(key)
        if h and r["team"] and h["team"] != r["team"] and (r["team_asof"] or "") > h["asof"]:
            moved.append(f"{r['name']} (note {h['team']} {h['asof']}, now {r['team']} "
                         f"{r['team_src']} {r['team_asof']})")
    rep.add("T2", "notes on a previous team", WARN if moved else PASS,
            f"{len(moved)} notes predate a team change: " + "; ".join(sorted(moved)[:4])
            if moved else "no note predates its player's current team")


def check_bundle(rep, root, team_asof):
    """Why: nothing could prove which data was on screen in 2026. The bundle
    must be a byte-exact rebuild of today's files."""
    import build_data as bd
    path = os.path.join(root, BUNDLE_REL)
    if not os.path.exists(path):
        rep.add("B1", "bundle matches files", FAIL, f"{BUNDLE_REL} missing")
        return None
    data, text = bd.read_bundle(path)
    build = data.get("build") or {}
    if not build.get("contentHash"):
        rep.add("B1", "bundle matches files", FAIL,
                "bundle has no content hash (built before provenance): rerun build_data.py")
        return data
    if bd.content_hash(data) != build["contentHash"]:
        rep.add("B1", "bundle matches files", FAIL, "bundle content does not match its own hash "
                "(edited by hand?): rerun build_data.py")
        return data
    fresh, fdata = bd.build_bundle(root, team_asof, quiet=True)
    if fresh == text:
        rep.add("B1", "bundle matches files", PASS,
                f"{build['contentHash'][:19]}… rebuilds byte-identically from "
                f"{len(data['manifest']['files'])} inputs")
    else:
        old = {f["path"]: f.get("sha256") for f in data["manifest"]["files"]}
        new = {f["path"]: f.get("sha256") for f in fdata["manifest"]["files"]}
        diff = sorted(p for p in set(old) | set(new) if old.get(p) != new.get(p))
        rep.add("B1", "bundle matches files", FAIL,
                f"bundle is stale: changed since build {diff or ['(builder code)']}; "
                "rerun webapp/build_data.py")
    return data


def check_briefs(rep, bundle, fmt, draft_at, season):
    """Why: on 2026-09-06 the card listed players already on injured reserve
    or the exempt list and said nothing. The briefs carry that, so missing or
    old briefs mean silence, not health. An as-of day counts from its start."""
    briefs = (bundle or {}).get("briefs")
    if not briefs:
        rep.add("B2", "player briefs", FAIL, f"no player briefs for {season} in the bundle: run "
                "engine/player_briefs.py, then webapp/build_data.py. Until then no card warns about "
                "injured reserve, PUP or the exempt list")
        return
    asof = briefs.get("asof") or ""
    hours = (draft_at - parse_dt(asof)).total_seconds() / 3600 if asof else None
    bad = ([f"for season {briefs.get('season')}, not {season}"] if briefs.get("season") != season else [])
    if hours is None or hours > BRIEFS_MAX_HOURS:
        bad.append(f"as of {asof or 'no date'}, "
                   + (f"{hours:.0f} h before the draft" if asof else "age unknown") + f" (limit {BRIEFS_MAX_HOURS} h)")
    elif asof[:10] > f"{draft_at:%Y-%m-%d}":
        bad.append(f"as of {asof}, after the draft")
    by = briefs.get("byName") or {}
    rep.add("B2", "player briefs", FAIL if bad else PASS,
            ("; ".join(bad) + ": run engine/player_briefs.py and rebuild the bundle") if bad else
            f"{len(by)} players as of {asof}, {sum(bool(b.get('out')) for b in by.values())} on a list")
    club = (briefs.get("sources") or {}).get("club") or {}
    failed, partial = club.get("failed") or [], club.get("partial") or []
    players = [p for p in ((bundle.get("formats") or {}).get(fmt) or []) if p.get("price")]
    cheap = sorted(players, key=lambda p: (p["price"], p["name"]))[:BRIEFS_CHEAPEST]
    without = [p["name"] for p in cheap if p["name"] not in by]
    gaps = ([f"transaction page failed for {', '.join(failed)}: check those players' injury lists by hand"] if failed else []) \
        + ([f"transaction page without the cut to 53 for {', '.join(partial)}: check them too"] if partial else []) \
        + ([f"no brief for {len(without)} of the {len(cheap)} cheapest players: {', '.join(without[:8])}"
            + (" ..." if len(without) > 8 else "")] if without else [])
    rep.add("B3", "brief gaps", WARN if gaps else PASS,
            "; ".join(gaps) or f"every club page read; all {len(cheap)} cheapest players have one")


def check_names(rep, bundle, fmt):
    """The app's fuzzy matcher takes the FIRST exact, then substring hit."""
    players = ((bundle or {}).get("formats") or {}).get(fmt) or []
    seen, dups = {}, []
    for p in players:
        k = p["name"].strip().lower()
        if k in seen:
            dups.append(p["name"])
        seen[k] = p
    names = sorted(seen)
    sub = [(a, b) for a in names for b in names if a != b and a in b]
    if dups:
        rep.add("N1", "ambiguous names", FAIL, f"duplicate names on the {fmt} board: {dups[:6]}")
    else:
        rep.add("N1", "ambiguous names", WARN if sub else PASS,
                f"{len(sub)} names contained in another (first substring hit wins): "
                + "; ".join(f"{a!r} in {b!r}" for a, b in sub[:4]) if sub
                else "no duplicate or substring-ambiguous names")


def check_kdst(rep, bundle, fmt):
    """Why: K/DST were never on the board, so nothing could price or suggest
    them; that must be a declared fact, not a silent gap."""
    players = ((bundle or {}).get("formats") or {}).get(fmt) or []
    present = {p["pos"] for p in players}
    absent = ((bundle or {}).get("positions") or {}).get("absent") or {}
    missing = [p for p in ("K", "DST") if p not in present and p not in absent]
    rep.add("K1", "K and D/ST", FAIL if missing else PASS,
            f"undeclared: {missing}" if missing else
            "; ".join(f"{p}: {'on the board' if p in present else 'declared absent — ' + absent[p]}"
                      for p in ("K", "DST")))


def check_ai(rep, args):
    """Why: the pinned model id had never been checked to run (review
    2026-11-29). One real call through local_server's own chat path."""
    tail = (" The decision card needs no AI, so this check does not affect the card; "
            "only the Ask AI button depends on it.")
    if args.no_ai:
        rep.add("A1", "Ask AI answers", SKIP, "skipped (--no-ai): Ask AI not tested." + tail)
        return
    import local_server as ls
    out = ls.ask_claude(timeout=AI_TIMEOUT)
    if not out["ok"]:
        rep.add("A1", "Ask AI answers", FAIL,
                f"Claude Code CLI did not answer ({ls.CLAUDE_MODEL}, timeout {AI_TIMEOUT} s): "
                f"{out['error']}." + tail)
        return
    ran = out["model"] or "not reported"
    same = out["model"] == ls.CLAUDE_MODEL
    rep.add("A1", "Ask AI answers", PASS if same else WARN,
            f"answered {out['text'][:20]!r}; the CLI says it ran {ran} (pinned {ls.CLAUDE_MODEL}"
            + ("" if same else "; the page labels such answers a fallback") + ")." + tail)


def now_of(args):
    return parse_dt(args.today) if args.today else datetime.now(timezone.utc)


def season_of(args, now):
    """(season, words): --season, else the calendar year of --today/now."""
    if args.season:
        return args.season, "--season"
    return db.current_season(now.date()), f"calendar year of {'--today' if args.today else 'now'}"


def recheck(args, root, now):
    """R1: the draft settings ESPN shows now vs the morning's file."""
    rep = Report()
    league, src = read_league(args)
    morning = morning_league(root)
    if league is None:
        rep.add("R1", "draft settings unchanged", FAIL,
                f"could not re-read the league: {src}. Check the draft room by hand "
                "(pick order and your slot).")
    elif morning is None:
        rep.add("R1", "draft settings unchanged", FAIL,
                f"no {LEAGUE_REL} from the morning run to compare with: run engine/draft_data.sh")
    else:
        changed = [(k, morning.get(k), league.get(k)) for k in RECHECK_FIELDS
                   if morning.get(k) != league.get(k)]
        if changed:
            rep.add("R1", "draft settings unchanged", FAIL,
                    "CHANGED since the morning: " + "; ".join(
                        f"{k} {old} -> {new}" for k, old, new in changed)
                    + ". Rerun engine/draft_data.sh --offline and reload the app.")
        else:
            rep.add("R1", "draft settings unchanged", PASS,
                    f"{src} matches {LEAGUE_REL} on " + ", ".join(RECHECK_FIELDS)
                    + f" (slot {league.get('my_slot')} of {league.get('teams')}, "
                    f"draft {league.get('draft_date')})")
    head = f"draft recheck · league: {src} · now {now:%Y-%m-%d %H:%M} UTC"
    return rep, head


def run(args):
    root = os.path.abspath(args.root)
    now = now_of(args)
    season, season_src = season_of(args, now)
    args.season = season
    if getattr(args, "recheck", False):
        rep, head = recheck(args, root, now)
        return rep, head, None
    rep = Report()
    league, src = read_league(args)
    league = carry_pick_owners(league, morning_league(root))
    wrote = None
    if league is not None and src.startswith("ESPN") and not args.no_write_league:
        rec = league_record(league)
        p = os.path.join(root, LEAGUE_REL)
        old = None
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                old = f.read()
        new = json.dumps(rec, indent=1, sort_keys=True) + "\n"
        if old != new:
            with open(p, "w", encoding="utf-8") as f:
                f.write(new)
            wrote = LEAGUE_REL
    if getattr(args, "league_only", False):
        return None, (league is not None, src), wrote
    # Without a fresh read, the morning file still says which season and
    # which draft this is (the league checks themselves stay UNKNOWN).
    known, known_src = (league, src) if league is not None else (morning_league(root), f"{LEAGUE_REL} on disk")
    fmt = FORMAT_OF.get((league or {}).get("scoring_format") or args.format, "STD")
    teams = (league or {}).get("teams") or db.DEFAULT_TEAMS
    rounds = (league or {}).get("rounds") or args.rounds
    if args.draft_date:
        draft_at, draft_src = parse_dt(args.draft_date), "--draft-date"
    elif known and known.get("draft_date"):
        draft_at, draft_src = parse_dt(known["draft_date"]), known_src
    else:
        draft_at, draft_src = now, "now"
    sources = db.load_rank_sources(os.path.join(root, "data", "ranks"))
    res = db.resolve_boards(root, args.team_asof)
    bundle = check_bundle(rep, root, args.team_asof)
    check_season(rep, known, known_src if known else "no league", bundle, season, season_src,
                 sources)
    check_draft_date(rep, draft_at, draft_src, now)
    check_league(rep, league, src, bundle, sources, fmt)
    check_freshness(rep, root, sources, draft_at, league, fmt, now, db.board_season(sources))
    check_notes(rep, root, bundle, draft_at, db.board_season(sources))
    check_coverage(rep, res["formats"], fmt, teams, rounds,
                   parse_dt(sources.get("fetched_at")), draft_at, now)
    check_teams(rep, res["formats"], fmt, teams, rounds)
    check_note_moves(rep, res["formats"], res["notes"], fmt)
    check_briefs(rep, bundle, fmt, draft_at, season)
    check_names(rep, bundle, fmt)
    check_kdst(rep, bundle, fmt)
    check_ai(rep, args)
    order = ["S1", "D1", "L1", "L2", "L3", "L4", "L5", "L6", "L7", "F1", "F6", "F2", "F3",
             "F4", "F5", "P1", "P2", "T1", "T2", "B1", "B2", "B3", "N1", "K1", "A1"]
    rep.rows.sort(key=lambda r: order.index(r["id"]) if r["id"] in order else 99)
    for w in res.get("warnings", []):
        rep.notes.append(f"WARNING: {w}")
    if draft_src != "now" and (draft_at - now).total_seconds() > RECHECK_REMIND_HOURS * 3600:
        rep.notes.append(
            f"The draft is {(draft_at - now).total_seconds() / 3600:.1f} h away: within an hour of "
            "the draft, run `.venv-league-sim/bin/python engine/draft_preflight.py --recheck` "
            "(re-reads pick order, slot, teams, rounds and draft date from ESPN).")
    head = (f"draft preflight · league: {src} · board {fmt} · {teams} teams x {rounds} rounds"
            f" · draft {draft_at:%Y-%m-%d %H:%M} UTC ({draft_src}) · season {season}")
    return rep, head, wrote


def main(argv=None):
    ap = argparse.ArgumentParser(description="Draft-morning data preflight (deterministic; "
                                 "only A1 calls the AI, to test Ask AI).")
    ap.add_argument("--no-espn", action="store_true", help="offline: league checks are UNKNOWN")
    ap.add_argument("--allow-unknown", action="store_true",
                    help="UNKNOWN (no league settings) does not fail the run")
    ap.add_argument("--league-json", help="league settings from a file (draft_settings "
                    "output or a raw mSettings payload) instead of ESPN")
    ap.add_argument("--team-id", type=int, help="your ESPN team id, for a raw payload")
    ap.add_argument("--season", type=int, default=None,
                    help="draft season (default: calendar year of --today/now)")
    ap.add_argument("--draft-date", help="draft date/time (ISO); default the league's, else now")
    ap.add_argument("--today", help="stand-in for now (ISO date or time; tests, replays)")
    ap.add_argument("--rounds", type=int, default=16,
                    help="rounds when the league is unknown (default 16)")
    ap.add_argument("--format", default="std", choices=sorted(FORMAT_OF),
                    help="scoring format when the league is unknown")
    ap.add_argument("--team-asof", help="passed to the team resolver (see build_data.py)")
    ap.add_argument("--root", default=REPO, help=argparse.SUPPRESS)
    ap.add_argument("--no-write-league", action="store_true",
                    help="do not write data/draft_league.json")
    ap.add_argument("--json-out", help="also write the result rows as JSON here")
    ap.add_argument("--league-only", action="store_true",
                    help="only read ESPN and write data/draft_league.json (engine/draft_data.sh)")
    ap.add_argument("--recheck", action="store_true",
                    help="near draft time: re-read the draft settings and FAIL if pick order, "
                    "slot, teams, rounds or draft date changed since the morning")
    ap.add_argument("--no-ai", action="store_true",
                    help="skip A1 (one real Ask AI call through webapp/local_server.py)")
    args = ap.parse_args(argv)
    rep, head, wrote = run(args)
    if rep is None:
        ok, src = head
        print(f"league: {src}; " + (f"wrote {wrote}" if wrote else f"{LEAGUE_REL} unchanged"))
        return 0 if ok else 1
    print(head)
    print(rep.table())
    if wrote:
        print(f"\nwrote {wrote}: rebuild the bundle (python3 webapp/build_data.py) and rerun")
    for line in rep.notes:
        print("\n" + line)
    bad = rep.failed(args.allow_unknown)
    print(f"\n{'FAILED' if bad else 'OK'}: {sum(r['status'] == FAIL for r in rep.rows)} fail, "
          f"{sum(r['status'] == UNKNOWN for r in rep.rows)} unknown, "
          f"{sum(r['status'] == WARN for r in rep.rows)} warn, "
          f"{sum(r['status'] == SKIP for r in rep.rows)} skip, "
          f"{sum(r['status'] == PASS for r in rep.rows)} pass")
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump({"head": head, "rows": rep.rows, "ok": not bad}, f, indent=1)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
