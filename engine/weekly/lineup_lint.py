"""lineup_lint: deterministic pre-lock check of your ESPN lineup.

Collects the inputs (live ESPN roster, official club reports through the
injury_check path, saved byes/kickoffs, league points per game) and hands
them to guards.lint(). Rules and codes are documented in guards.py.

    .venv-league-sim/bin/python engine/weekly/lineup_lint.py --week 12 [--phase sun]
    .venv-league-sim/bin/python engine/weekly/lineup_lint.py --season 2026 --week 10 \
        --saved-rosters rosters_2026.json --saved-points points_2026.json

Stable entry points (the scheduled runs call these; keep them and the codes):
  CLI   lineup_lint.py [--season S] [--week N] [--phase adhoc|tue|thu|sun|mon]
                       [--json] [--no-log] [--notify]   -> process exit code below
  func  run(season, week, phase="adhoc", *, saved=None, team="1", log=True,
            save_token=None, now=None, server=None) -> dict
        result["verdict"] in PASS/WARN/FAIL/UNVERIFIED/ERROR, result["exit_code"]
        as below; run() never raises for a read failure (ERROR instead).
  func  main(argv=None) -> int (the CLI).

Exit codes: 0 PASS, 1 WARN, 2 FAIL (hard: fix it), 3 UNVERIFIED (something
load-bearing is unknown; never a pass), 4 ERROR (an ESPN/input read failed),
0 OFF (a week after the league's last scoring week, common.last_scoring_week:
"the fantasy season ended in week N"; nothing linted or logged).
An ERROR or UNVERIFIED run is logged but does not count as "linted" for the
overdue banner (season_log.overdue_banner).
Read-only: a fix becomes a lineup proposal token for apply_lineup, which
still needs the user's explicit approval. Nothing here writes to ESPN.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import guards  # noqa: E402
from common import CACHE, DATA, ESPN_SLOTS, TEAMS, now_iso  # noqa: E402

# Standard lineup for saved replays (12-team QB/2RB/RB-WR/2WR/TE/DST/K, 7 bench).
SAVED_SLOTS = {0: 1, 2: 2, 3: 1, 4: 2, 6: 1, 16: 1, 17: 1, 20: 7}
SAVED_ELIGIBLE = {"QB": [0, 7, 20, 21], "RB": [2, 3, 23, 7, 20, 21], "WR": [4, 3, 5, 23, 7, 20, 21],
                  "TE": [6, 5, 23, 7, 20, 21], "DST": [16, 20, 21], "K": [17, 20, 21]}
SLOT_IDS = {v: k for k, v in ESPN_SLOTS.items()}
STALE_REPORT = timedelta(hours=36)


def git_sha() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=Path(__file__).parent,
                              capture_output=True, text=True, timeout=5).stdout.strip() or None
    except Exception:  # noqa: BLE001
        return None


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def schedule_rows(season: int, week: int) -> list[dict] | None:
    p = CACHE / f"schedules_{season}.parquet"
    if not p.exists():
        return None
    import polars as pl
    try:
        df = pl.read_parquet(p).filter(pl.col("week") == week)
    except Exception:  # noqa: BLE001 - a corrupt cache is unknown, never "no games"
        return None
    if "game_type" in df.columns:
        df = df.filter(pl.col("game_type") == "REG")     # playoff games never set byes
    return df.to_dicts()


def byes_for(season: int, week: int) -> set | None:
    """Teams with no game; None when the schedule has no rows for that week.
    An empty schedule never means 'no byes'."""
    rows = schedule_rows(season, week)
    if not rows:
        return None
    playing = {r["home_team"] for r in rows} | {r["away_team"] for r in rows}
    return set(TEAMS) - playing


def kickoffs_for(season: int, week: int, sources: dict | None = None) -> dict:
    """team -> aware UTC kickoff. The nflverse schedule first (it follows flexed
    games; the gate refreshes it daily), the lines file only for a team the
    schedule lacks. `sources`, when given, gets team -> "schedule" | "lines"."""
    import advisor
    import schedule_view
    out = {}
    for g in schedule_rows(season, week) or []:
        k = schedule_view._kickoff_utc(g)
        for t in (g["home_team"], g["away_team"]):
            if k:
                out[t] = k
                if sources is not None:
                    sources[t] = "schedule"
    for r in _read_csv(DATA / f"lines_{season}.csv"):
        if int(r["week"]) == week and r.get("kickoff") and r["team"] not in out:
            k = advisor.kickoff_dt({"matchup": {"kickoff": r["kickoff"]}})
            if k:
                out[r["team"]] = k
                if sources is not None:
                    sources[r["team"]] = "lines"
    return out


def kickoff_source_text(sources: dict) -> str:
    sched = sum(1 for v in sources.values() if v == "schedule")
    lines = sorted(t for t, v in sources.items() if v == "lines")
    return (f"kickoffs: nflverse schedule for {sched} team(s)"
            + (f"; lines file (schedule had no game) for {', '.join(lines)}" if lines else ""))


def ppg_from_weeks(points: dict, before: int) -> dict:
    """{pid: {ppg, games}} from {pid: {week: pts|None}}, weeks < before."""
    out = {}
    for pid, weeks in points.items():
        vals = [v for w, v in weeks.items() if int(w) < before and v is not None]
        out[pid] = {"ppg": round(sum(vals) / len(vals), 2) if vals else None, "games": len(vals)}
    return out


def freshness(season: int, week: int, now: datetime, official: dict, kickoffs: dict,
              roster: list[dict]) -> tuple[list[str], dict]:
    """(stale notes, freshness block). Each note is a STALE_INPUT warning."""
    import schedule_view
    stale, fr = [], {}
    latest = DATA / "latest.json"
    if latest.exists():
        d = json.loads(latest.read_text())
        fr["bundle_week"], fr["bundle_generated"] = d.get("week"), d.get("generated")
        if (d.get("season"), d.get("week")) != (season, week):
            stale.append(f"saved bundle is {d.get('season')} week {d.get('week')} (built {d.get('generated')}), "
                         f"not week {week}")
    else:
        stale.append("data/weekly/latest.json missing")
    usage = _read_csv(DATA / f"opportunity_{season}_weekly.csv")
    fr["usage_weeks"] = sorted({int(r["week"]) for r in usage if r.get("week")})
    try:
        gap = schedule_view.usage_gap(season, now)
    except Exception as e:  # noqa: BLE001
        gap = f"usage freshness check failed ({type(e).__name__})"
    if gap:
        stale.append(gap)
    sp = CACHE / f"schedules_{season}.parquet"
    if sp.exists():
        mtime = datetime.fromtimestamp(sp.stat().st_mtime, timezone.utc)
        fr["schedule_cache_mtime"] = mtime.strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            past = [schedule_view._kickoff_utc(g) for g in schedule_view.games(season)]
            last_done = max((k for k in past if k and now - k > timedelta(hours=4)), default=None)
            if last_done and last_done > mtime:
                stale.append(f"schedule cache written {fr['schedule_cache_mtime']}, before the last finished "
                             f"kickoff {last_done:%Y-%m-%d %H:%MZ}")
        except Exception:  # noqa: BLE001
            pass
    else:
        fr["schedule_cache_mtime"] = None
        stale.append("schedule cache missing")
    sources = {}
    for p in roster:
        o = official.get(p["id"]) or {}
        if p.get("team") and p["team"] not in sources:
            sources[p["team"]] = {"team": p["team"], "state": o.get("report_state"),
                                  "retrieved_at": o.get("retrieved_at")}
        k = kickoffs.get(p.get("team"))
        ra = o.get("retrieved_at")
        if p.get("slot") not in (20, 21) and k and ra and k.astimezone(guards.advisor.EASTERN).date() == \
                now.astimezone(guards.advisor.EASTERN).date():
            try:
                age = now - datetime.fromisoformat(str(ra).replace("Z", "+00:00"))
            except ValueError:
                continue
            if age > STALE_REPORT:
                stale.append(f"{p['name']}: official report retrieved {ra}, over 36 h old on game day")
    fr["injury_sources"] = list(sources.values())
    return stale, fr


def _espn_rows(roster: list[dict]) -> list[dict]:
    return [{"id": p["id"], "name": p["name"], "pos": p["pos"], "team": p.get("team"), "slot": p.get("slot"),
             "eligible_slots": p.get("eligible_slots") or [], "locked": bool(p.get("locked")),
             "espn_tag": p.get("injury") or "ACTIVE"} for p in roster]


def _server(server=None):
    """The running ff-weekly module. The MCP process runs it as __main__, so it passes
    itself in; importing mcp_server there would load a second copy."""
    if server is not None:
        return server
    import mcp_server
    return mcp_server


def tag_history(season: int, roster: list[dict], now: datetime, path: Path | None = None) -> None:
    """Set roster[i]['espn_tag_since']: when this ESPN tag was first seen (UTC
    ISO), kept in cache/espn_tags_<season>.json. A tag seen on the first read
    ever gets None (when it was set is unknown), so only an observed change can
    make a tag 'newer than the club report' (guards.espn_tag_newer)."""
    path = path or CACHE / f"espn_tags_{season}.json"
    try:
        hist = json.loads(path.read_text())
    except Exception:  # noqa: BLE001 - first run or unreadable: start over (all unknown)
        hist = {}
    stamp = now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for p in roster:
        tag, key = p.get("espn_tag") or "ACTIVE", str(p["id"])
        prev = hist.get(key)
        if prev is None:
            hist[key] = {"tag": tag, "since": None}
        elif prev.get("tag") != tag:
            hist[key] = {"tag": tag, "since": stamp}
        p["espn_tag_since"] = hist[key]["since"]
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(hist))
    except OSError:
        pass


def official_live(season: int, week: int, roster: list[dict], server=None) -> tuple[dict, str | None]:
    """Official status per roster player through mcp_server.injury_check(roster='mine')."""
    import injury_check as ic
    try:
        res = _server(server).injury_check(roster="mine", week=week, season=season, detail=True)
    except Exception as e:  # noqa: BLE001
        return {}, f"official report read failed ({type(e).__name__}); every status is unknown"
    by_name = {}
    for item in res.get("players", []):
        by_name.setdefault((ic.norm(item["name"]), item.get("team")), item)
    out = {}
    for p in roster:
        item = by_name.get((ic.norm(p["name"]), p.get("team")))
        if not item:
            continue
        cur = item.get("official_report_next_game") or {}
        fresh = item.get("report_freshness") or {}
        status = item.get("status")
        if status in guards.CLEAN and item.get("designations_published") is not True:
            # Practice report out, no game status yet (or cannot tell): unknown, never clean.
            status = guards.PRACTICE_ONLY
        out[p["id"]] = {"published_at": cur.get("published_at") or None,
                        "status": status, "source": item.get("official_source")
                        or f"club report ({item.get('official_report_next_game_state')})",
                        "retrieved_at": fresh.get("fetched_at"), "report_state": item.get("official_report_next_game_state"),
                        "practice": cur.get("practice") or {}, "injury": cur.get("injury")}
    return out, None


def live_context(season: int, week: int, phase: str, now: datetime | None = None, server=None) -> dict:
    import espn_league
    import league_points
    import schedule_view
    now = now or datetime.now(timezone.utc)
    lg = espn_league.League(season)
    settings = lg.settings()
    raw = lg.my_roster(week)
    read_at = now_iso()
    roster = _espn_rows(raw)
    tag_history(season, roster, now)
    byes = byes_for(season, week)
    ksrc: dict = {}
    kickoffs = kickoffs_for(season, week, ksrc)
    byes_ahead = {w: byes_for(season, w) for w in range(week + 1, min(18, week + guards.LOOKAHEAD_WEEKS) + 1)}
    official, note = official_live(season, week, roster, server)
    points: dict = {p["id"]: {} for p in roster}
    done = set(schedule_view.completed_weeks(season))
    ppg_failed: list[str] = []
    for w in range(1, week):
        try:
            for r in league_points.week_points(lg, season, w, "", final=w in done):
                if r["id"] in points:
                    points[r["id"]][w] = actual_points(r.get("espn_actual"))
        except Exception as e:  # noqa: BLE001
            ppg_failed.append(f"{w} ({type(e).__name__})")
    stale, fr = freshness(season, week, now, official, kickoffs, roster)
    if note:
        stale.append(note)
    if ppg_failed:
        # Name every missing week, not just the last one that failed.
        stale.append(f"league points for week{'s' if len(ppg_failed) > 1 else ''} "
                     f"{', '.join(ppg_failed)} unavailable; fixes rank on fewer games")
    fr["roster_read_at"] = read_at
    fr["kickoff_source"] = kickoff_source_text(ksrc)
    return {"season": season, "week": week, "phase": phase, "now": now,
            "slots": {int(k): v for k, v in settings["slots"].items()}, "roster": roster, "byes": byes,
            "byes_ahead": byes_ahead, "kickoffs": kickoffs, "official": official, "ppg": ppg_from_weeks(points, week),
            "stale": stale, "freshness": fr, "git_sha": git_sha()}


def official_saved(season: int, week: int, roster: list[dict]) -> dict:
    """Official status from the saved nflverse report (data/weekly/injuries_<season>.csv).
    A week with no saved rows leaves every status unknown."""
    import injury_check as ic
    path = DATA / f"injuries_{season}.csv"
    rows = [r for r in _read_csv(path) if r.get("week") and int(r["week"]) == week]
    if not rows:
        return {}
    teams = {r["team"] for r in rows}
    mtime = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    idx = {(ic.norm(r["full_name"]), r["team"]): r for r in rows}
    out = {}
    for p in roster:
        if p["pos"] == "DST" or not p.get("team"):
            continue
        src = f"saved nflverse injuries_{season}.csv week {week}"
        r = idx.get((ic.norm(p["name"]), p["team"]))
        if r is None:
            status = "not_listed" if p["team"] in teams else "unknown"
        else:
            d = (r.get("report_status") or "").strip().lower()
            status = d if d in guards.DESIGNATED else "listed_without_designation"
        out[p["id"]] = {"status": status, "source": src, "retrieved_at": mtime,
                        "practice": {"last": r.get("practice_status") or ""} if r else {},
                        "injury": (r or {}).get("report_primary_injury")}
    return out


def saved_context(season: int, week: int, rosters: dict, points: dict, team: str = "1",
                  phase: str = "replay", now: datetime | None = None) -> dict:
    """Replay a past week from saved roster/points JSON. ESPN tags are not
    historical in that file (they are the tag at fetch time), so they are not used."""
    roster = []
    for p in rosters[str(week)][team]:
        roster.append({"id": p["id"], "name": p["name"], "pos": p["pos"], "team": p.get("nfl"),
                       "slot": SLOT_IDS.get(p["slot"], 20), "eligible_slots": SAVED_ELIGIBLE.get(p["pos"], [20]),
                       "locked": False, "espn_tag": None})
    pts = {}
    for p in roster:
        v = points.get(str(p["id"])) or points.get(p["id"])
        pts[p["id"]] = (v or {}).get("weeks", {})
    return {"season": season, "week": week, "phase": phase, "now": now or datetime.now(timezone.utc),
            "slots": dict(SAVED_SLOTS), "roster": roster, "byes": byes_for(season, week),
            "byes_ahead": {w: byes_for(season, w) for w in range(week + 1, min(18, week + guards.LOOKAHEAD_WEEKS) + 1)},
            "kickoffs": kickoffs_for(season, week), "official": official_saved(season, week, roster),
            "ppg": ppg_from_weeks(pts, week), "stale": [],
            "freshness": {"mode": "saved replay", "injury_source": f"injuries_{season}.csv"},
            "git_sha": git_sha()}


def actual_points(v) -> float | None:
    """A league-points value as a finite float; None for missing, NaN, inf or junk."""
    if isinstance(v, bool) or v is None:
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x and x not in (float("inf"), float("-inf")) else None


def reference_week(settings: dict, fallback: int | None = None) -> tuple[int | None, str]:
    """(current week, where it came from). ESPN's league week (scoring period)
    first; when it is missing, junk or not positive, the server's own NFL week
    state (`fallback`); None when neither is readable."""
    try:
        lw = int(settings.get("current_week"))
        if lw >= 1:
            return lw, "ESPN league week"
    except (TypeError, ValueError):
        pass
    try:
        fb = int(fallback) if fallback is not None else None
        if fb is not None and fb >= 1:
            return fb, "NFL week state (ESPN league week unreadable)"
    except (TypeError, ValueError):
        pass
    return None, "neither ESPN's league week nor the NFL week state is readable"


def past_week_problem(settings: dict, week: int, fallback: int | None = None) -> str | None:
    """Refusal text when `week` is before the current week (ESPN's league week, or
    the NFL week state when that is unreadable): a past week cannot be changed.
    The Monday pickup (current week or the next one) passes."""
    lw, src = reference_week(settings, fallback)
    if lw is not None and week < lw:
        return (f"decision week {week} is before the current week {lw} ({src}): a past week cannot be "
                f"changed and its inputs are not this decision's; use week {lw} or later")
    return None


def drop_context(lg, settings: dict, roster: list[dict], add: dict, drop: dict | None,
                 season: int, week: int, override: str = "", override_note: str = "",
                 official_status=None, server=None) -> dict:
    """Live inputs for guards.drop_guard. Each optional source that fails is
    passed as None (unknown), never as an empty 'nothing to worry about'.
    official_status(name) -> status string; injected so tests stay offline."""
    import league_points
    import schedule_view
    import injury_check as ic
    rows = _espn_rows(roster)
    byes = byes_for(season, week)
    points = None
    failed_weeks: list[int] = []
    schedule_note = None
    try:
        done = set(schedule_view.completed_weeks(season))
    except Exception as e:  # noqa: BLE001 - only the cache TTL of league points depends on it
        done = set()
        schedule_note = f"schedule cache unreadable ({type(e).__name__}): league points read as not final"
    pool: dict = {}
    read_weeks: list[int] = []
    try:
        state_week = _server(server)._state()[1]
    except Exception:  # noqa: BLE001
        state_week = None
    ref, ref_src = reference_week(settings, state_week)
    # Points to date = completed weeks only: up to the week before the current one
    # (planning further ahead never counts unplayed weeks as missing).
    expected = list(range(1, min(week, ref) if ref is not None else week))
    # One failed (or empty) week never discards the others: it is named instead.
    no_stat_line: list[int] = []        # weeks the dropped player had no stat line
    for w in expected:
        try:
            rows_w = league_points.week_points(lg, season, w, "", final=w in done)
        except Exception:  # noqa: BLE001
            failed_weeks.append(w)
            continue
        vals = [(r, actual_points(r.get("espn_actual"))) for r in (rows_w or [])]
        if not any(v is not None for _, v in vals):
            failed_weeks.append(w)          # no rows, or no numeric actual in any row: not data
            continue
        read_weeks.append(w)
        for r, v in vals:
            e = pool.setdefault(r["id"], {"name": r["name"], "pos": r["pos"], "value": 0.0})
            # A row with no numeric actual in a week others have numbers for is no
            # stat line that week (bye, inactive, did not play): it adds 0, and for
            # the dropped player it is said in the guard's output.
            if v is None:
                if drop and r["id"] == drop.get("id"):
                    no_stat_line.append(w)
                continue
            e["value"] += v
    points = pool or None
    # Preseason mode only on positive evidence that no week of the season has been
    # completed: the current week (ESPN's league week, else the NFL week state) is
    # week 1. Never inferred from a missing schedule or a missing/garbled week:
    # outside preseason, zero readable point rows (or zero completed weeks to read)
    # is "could not read inputs" (G1_UNVERIFIED, never overridable).
    if ref_src != "ESPN league week":
        schedule_note = ((schedule_note + "; ") if schedule_note else "") + \
            f"ESPN league week unreadable ({settings.get('current_week')!r}): current week from {ref_src}"
    # Preseason (draft-ranked) while the current week is week 1 on positive evidence:
    # no completed week exists yet, for decision week 1 or any later one.
    rank_mode = "preseason" if ref is not None and ref <= 1 else "season"
    points_read = {"expected": expected, "read": read_weeks, "failed": list(failed_weeks),
                   "no_stat_line": no_stat_line}
    if ref is None:
        rank_mode = "season"
        points_read = {"expected": [], "read": [], "failed": [], "no_stat_line": [],
                       "past_week": f"{ref_src}: the decision week cannot be checked"}
    elif week < ref:
        # A decision week before the current week is a past week: its points to
        # date are not the decision's inputs. Never ranked, never sent.
        rank_mode = "season"
        points_read = {"expected": [], "read": [], "failed": [], "no_stat_line": [],
                       "past_week": f"decision week {week} is before the current week {ref} ({ref_src})"}
    draft = None
    if rank_mode == "preseason":
        try:
            pos_of = {p["id"]: (p["name"], p["pos"]) for ro in lg.rosters(week).values() for p in ro}
            pos_of.update({p["id"]: (p["name"], p["pos"]) for p in roster})
            draft = {}
            for pk in lg.draft_picks():
                if pk["player_id"] in pos_of:
                    n, pos = pos_of[pk["player_id"]]
                    draft[pk["player_id"]] = {"name": n, "pos": pos, "value": -float(pk["overall"] or 999)}
            draft = draft or None
        except Exception:  # noqa: BLE001 - stays None: the guard says it could not read it
            draft = None
        failed_weeks = []
    opportunity = None
    try:
        mcp_server = _server(server)
        fmt = settings.get("scoring_format") or "std"
        # No crosswalk download from inside a preview: name keys when the cache is absent.
        espn_by_gsis = ({g: e for e, g in mcp_server._crosswalk().items()}
                        if (CACHE / "players.parquet").exists() else {})
        opportunity = {}
        for gsis, r in mcp_server._opportunity(season).items():
            key = int(espn_by_gsis[gsis]) if gsis in espn_by_gsis else f"name:{ic.norm(r.get('name') or '')}"
            if r.get(f"ewma_ep_{fmt}") is not None:
                opportunity[key] = {"name": r.get("name"), "pos": r.get("pos"), "value": r[f"ewma_ep_{fmt}"]}
        opportunity = opportunity or None
    except Exception:  # noqa: BLE001
        opportunity = None
    log = None
    try:
        import season_log
        log = season_log.churn_counts(season, week)
    except Exception:  # noqa: BLE001
        log = None
    # One official read, and only when a rule turns on it: an injured override,
    # a kicker swap's Out exemption, or a re-drop's Out exemption.
    official = {}
    recent = drop and log and drop["id"] in (log.get("added_week") or {}) \
        and week - log["added_week"][drop["id"]] <= guards.REDROP_WEEKS
    wants_injured = "injured_multiweek" in guards.parse_overrides(override).values()
    needed = drop and (wants_injured or (add.get("pos") == "K" and drop.get("pos") == "K")
                       or recent)
    if needed and drop.get("pos") != "DST" and official_status:
        try:
            official[drop["id"]] = {"status": official_status(drop["name"])}
        except Exception:  # noqa: BLE001 - stays unknown
            pass
    rivals = None
    try:
        teams = {t["id"]: t for t in settings["teams"]}
        mine = teams[settings["my_team_id"]].get("record", {}).get("wins", 0)
        pos = (drop or {}).get("pos")
        need = sum(n for s, n in (settings.get("slots") or {}).items()
                   if guards.advisor.DEDICATED.get(int(s)) == pos)
        if pos in guards.PRODUCER_CAP and need:
            rivals = []
            for tid, ro in lg.rosters(week).items():
                if tid == settings["my_team_id"] or tid not in teams:
                    continue
                if abs(teams[tid].get("record", {}).get("wins", 0) - mine) > 1:
                    continue
                healthy = sum(1 for p in ro if p["pos"] == pos and p.get("team")
                              and not (byes is not None and p["team"] in byes)
                              and (p.get("injury") or "ACTIVE") not in guards.ESPN_OUT)
                rivals.append({"team": teams[tid]["name"], "healthy": healthy, "slots": need})
    except Exception:  # noqa: BLE001
        rivals = None
    return {"season": season, "week": week, "roster": rows,
            "add": {k: add.get(k) for k in ("id", "name", "pos", "team")},
            "drop": ({**{k: drop.get(k) for k in ("id", "name", "pos", "team", "slot")},
                      "espn_tag": drop.get("injury") or "ACTIVE"} if drop else None),
            "points": points, "opportunity": opportunity, "official": official, "byes": byes,
            "points_failed_weeks": failed_weeks, "rank_mode": rank_mode, "draft": draft,
            "points_read": points_read if rank_mode == "season" else None,
            "schedule_note": schedule_note,
            "holes": guards.holes_from_roster(rows, {int(k): v for k, v in (settings.get("slots") or {}).items()},
                                              byes, official),
            "log": log, "rivals": rivals, "override": override, "override_note": override_note}


def check_moves(season: int, week: int, moves: list[dict], server=None, now: datetime | None = None
                ) -> tuple[dict, list[dict] | None]:
    """Lint the lineup that `moves` would produce, on live data, without logging it.
    Returns (result, the live roster before the moves) -- (ERROR result, None) when
    the inputs could not be read. apply_lineup refuses on FAIL or ERROR."""
    try:
        ctx = live_context(season, week, "adhoc", now, server)
    except Exception as e:  # noqa: BLE001
        return guards.error_result(season, week, "adhoc", f"{type(e).__name__}: {str(e)[:300]}"), None
    before = [dict(p) for p in ctx["roster"]]
    by_id = {p["id"]: p for p in ctx["roster"]}
    for m in moves:
        if m.get("player_id") in by_id and m.get("to_slot") is not None:
            by_id[m["player_id"]]["slot"] = m["to_slot"]
    return guards.lint(ctx), before


def run(season: int, week: int, phase: str = "adhoc", *, saved: tuple | None = None, team: str = "1",
        log: bool = True, save_token=None, now: datetime | None = None, server=None) -> dict:
    """Lint and (optionally) log. Never raises for a read failure: returns ERROR (exit 4).
    A week after the league's last scoring week returns verdict OFF (exit 0):
    the fantasy season is over, nothing is linted or logged."""
    from common import last_scoring_week
    last = last_scoring_week(season)
    if last is not None and week > last and not saved:
        res = guards.error_result(season, week, phase, "", now)
        res.update({"verdict": "OFF", "exit_code": guards.EXIT["OFF"], "error": None,
                    "basis": f"the fantasy season ended in week {last} (league settings); nothing to lint"})
        return res
    try:
        if saved:
            ctx = saved_context(season, week, saved[0], saved[1], team, phase="replay", now=now)
        else:
            ctx = live_context(season, week, phase, now, server)
    except Exception as e:  # noqa: BLE001 - surface, never pass silently
        res = guards.error_result(season, week, phase, f"{type(e).__name__}: {str(e)[:300]}")
    else:
        res = guards.lint(ctx)
        if res["fix_moves"] and save_token and not saved:
            res["fix_token"] = save_token("lineup", {"moves": res["fix_moves"],
                                                     "roster_hash": guards.roster_hash(ctx["roster"])}, week)
    if log:
        try:
            import season_log
            season_log.record_lint(res, source="replay" if saved else "live")
        except Exception as e:  # noqa: BLE001
            res.setdefault("notes", []).append(f"season log write failed ({type(e).__name__})")
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Deterministic lineup lint (read-only).")
    ap.add_argument("--season", type=int, default=0)
    ap.add_argument("--week", type=int, default=0)
    ap.add_argument("--phase", default="adhoc", choices=sorted(guards.PHASES))
    ap.add_argument("--saved-rosters")
    ap.add_argument("--saved-points")
    ap.add_argument("--team", default="1", help="team id in the saved rosters file")
    ap.add_argument("--json", action="store_true", help="print the JSON result instead of the table")
    ap.add_argument("--no-log", action="store_true", help="do not write the season log")
    ap.add_argument("--notify", action="store_true", help="send the verdict line through notify.py")
    a = ap.parse_args(argv)
    if not a.season or not a.week:
        from common import nfl_state
        st = nfl_state()
        a.season, a.week = a.season or st["season"], a.week or st["week"]
    saved = None
    if a.saved_rosters or a.saved_points:
        if not (a.saved_rosters and a.saved_points):
            ap.error("--saved-rosters and --saved-points go together")
        saved = (json.loads(Path(a.saved_rosters).read_text()), json.loads(Path(a.saved_points).read_text()))
    save_token = None
    if not saved:
        def save_token(kind, payload, week):
            import mcp_server
            return mcp_server._save_proposal(kind, payload, week)
    res = run(a.season, a.week, a.phase, saved=saved, team=a.team, log=not a.no_log, save_token=save_token)
    print(json.dumps(res, indent=1, default=str) if a.json else guards.table(res))
    if a.notify:
        import notify
        notify.lint_notice(res)
    return res["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
