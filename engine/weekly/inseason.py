"""Scheduled in-season runs (systemd user timers in engine/weekly/schedule/).

    .venv-league-sim/bin/python engine/weekly/inseason.py tue|thu|sun|mon [--week N] [--no-notify]

tue  reconcile ESPN adds/drops into the season log (moves made in the ESPN app
     show up as UNGUARDED), record last week's final lineup and points, audit
     last week's lint findings and missed runs, list next week's holes (the only
     waiver prompts, finding 22), "K: hold" unless bye, and the D/ST pointer.
thu  lineup lint, Thursday starters (plus slot timing).
sun  lineup lint before the early and the late inactives.
mon  lineup lint for the Monday night starters.

Read-only: nothing here writes to ESPN. A lint fix becomes a lineup proposal
token that still needs explicit approval in a Claude session (apply_lineup).
Exit code: the lint's (0-4) for thu/sun/mon; tue 0, or 4 if ESPN failed.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import ESPN_SLOTS, nfl_state  # noqa: E402

# Fallback only, when the schedule cache cannot be read: the real expectation is
# what the kickoff-keyed gate opens (schedule/kickoff_gate.windows).
EXPECTED_LINTS = {"thu": 1, "sun": 2, "mon": 1}


def expected_lints(season: int, week: int, starter_teams: set | None) -> tuple[dict[str, int], str]:
    """Lints per phase the kickoff gate should have run for `week`: one per
    distinct kickoff time with one of your starters (kickoff_gate.windows), from
    the cached schedule (no network). Falls back to EXPECTED_LINTS, and says so."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent / "schedule"))
        import kickoff_gate
        import polars as pl
        from common import CACHE, norm_team
        p = CACHE / f"schedules_{season}.parquet"
        games = kickoff_gate.games_from_rows(pl.read_parquet(p).to_dicts()) if p.exists() else []
        if not any(g.week == week for g in games):
            raise ValueError(f"no week {week} games in the schedule cache")
        teams = {norm_team(t) for t in starter_teams} if starter_teams else None
        return kickoff_gate.windows(games, week, teams), "kickoff gate windows for your starters"
    except Exception as e:  # noqa: BLE001 - the digest still reports, with the fixed fallback
        return dict(EXPECTED_LINTS), f"fixed fallback ({type(e).__name__}: schedule windows unavailable)"


def espn_transactions(lg, week: int) -> list[dict]:
    """ESPN's executed transactions for one scoring week (view mTransactions2).
    Kept here rather than in espn_league.py; same read path (League.get)."""
    d = lg.get(["mTransactions2"], f"&scoringPeriodId={week}")
    return d.get("transactions", []) or []


def _saved_shape(lg, season: int, team, weeks: list[int]) -> tuple[dict, dict]:
    """Live ESPN reads in the saved-backfill shape season_log.regrade_moves takes:
    rosters {week: {team: rows}} for `weeks`, points {pid: {name,pos,nfl,weeks}}
    for every week before the latest one (league_points caches finished weeks)."""
    import json
    import league_points
    import schedule_view
    from common import CACHE
    done = set(schedule_view.completed_weeks(season))
    rosters = {}
    rdir = CACHE / "espn_rosters"
    for w in weeks:
        # A finished scoring week's roster never changes: read it from ESPN once,
        # then from the cache on every later Tuesday (gitignored cache/, your team only).
        path = rdir / f"{season}_wk{w:02d}_team{team}.json"
        if w in done and path.exists():
            rows = json.loads(path.read_text())
        else:
            ro = lg.rosters(w).get(team, [])
            rows = [{"id": p["id"], "name": p["name"], "pos": p["pos"], "nfl": p.get("team"),
                     "slot": p.get("slot_name")} for p in ro]
            if w in done:
                rdir.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(rows))
        rosters[str(w)] = {str(team): rows}
    points: dict = {}
    for w in range(1, max(weeks)):
        cached = league_points._cache_path(season, w, "")
        # Finished weeks: any cached copy is good enough to rank points to date
        # (late stat corrections do not move ranks); only missing weeks hit ESPN.
        week_rows = (json.loads(cached.read_text()) if w in done and cached.exists()
                     else league_points.week_points(lg, season, w, "", final=w in done))
        for r in week_rows:
            e = points.setdefault(str(r["id"]), {"name": r["name"], "pos": r["pos"], "nfl": r.get("team"),
                                                 "weeks": {}})
            if r.get("espn_actual") is not None:
                e["weeks"][str(w)] = r["espn_actual"]
    return rosters, points


def reconcile(lg, settings: dict, season: int, weeks: list[int]) -> list[str]:
    """Log this team's add/drops from ESPN's feed, settle pending waiver claims,
    and grade every move made outside the tools (ESPN app) with the guards after
    the fact, so the season log is complete either way. Returns report lines."""
    import season_log
    team = settings["my_team_id"]
    names = {}
    for p in lg.my_roster(max(weeks)):
        names[p["id"]] = (p["name"], p["pos"])
    lines = []
    con = season_log.connect(season)
    known = {r["espn_tx_id"] for r in con.execute("SELECT espn_tx_id FROM txn WHERE espn_tx_id IS NOT NULL")}
    con.close()
    feed = []
    for w in weeks:
        feed += espn_transactions(lg, w)
    lines += season_log.settle_claims(season, feed, team)
    con = season_log.connect(season)
    known_after = {r["espn_tx_id"] for r in con.execute("SELECT espn_tx_id FROM txn WHERE espn_tx_id IS NOT NULL")}
    con.close()
    new_app = []
    for t in {t.get("id"): t for t in feed}.values():
        if t.get("teamId") != team or t.get("status") != "EXECUTED" or t.get("type") not in ("FREEAGENT", "WAIVER"):
            continue
        if t.get("id") in known_after:
            continue
        add = next((i["playerId"] for i in t.get("items", []) if i.get("type") == "ADD"), None)
        drop = next((i["playerId"] for i in t.get("items", []) if i.get("type") == "DROP"), None)

        def who(pid):
            if pid is None:
                return None
            n, pos = names.get(pid, (str(pid), None))
            return {"id": pid, "name": n, "pos": pos}
        ts = datetime.fromtimestamp((t.get("processDate") or t.get("proposedDate") or 0) / 1000,
                                    timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        w = int(t.get("scoringPeriodId") or 0)
        # record_txn matches a tool-logged move within one scoring week and adopts ESPN's week.
        season_log.record_txn(season, w, who(add), who(drop), via_tool=False, espn_tx_id=t.get("id"),
                              kind=t["type"], source="reconcile mTransactions2", processed_ts=ts, hole=None)
        con = season_log.connect(season)
        row = con.execute("SELECT id, via_tool FROM txn WHERE espn_tx_id=?", (t.get("id"),)).fetchone()
        con.close()
        if row and not row["via_tool"] and t.get("id") not in known:
            new_app.append(row["id"])
    if new_app:
        try:
            con = season_log.connect(season)
            wk = sorted({r["scoring_week"] for r in con.execute(
                f"SELECT scoring_week FROM txn WHERE id IN ({','.join('?' * len(new_app))})", new_app)})
            con.close()
            rosters, points = _saved_shape(lg, season, team, wk)
            graded = season_log.regrade_moves(season, rosters, points, str(team), only_ids=set(new_app),
                                              slots={int(k): v for k, v in settings["slots"].items()})
            lines += [f"UNGUARDED (ESPN app) {g.strip()}" for g in graded if "app move" in g]
        except Exception as e:  # noqa: BLE001 - grading never blocks the reconcile
            lines.append(f"UNGUARDED (ESPN app): {len(new_app)} move(s) logged; after-the-fact guard failed "
                         f"({type(e).__name__}) -- run season_log.py regrade")
    return lines


def tuesday(season: int, week: int) -> tuple[int, str]:
    """week = the week just finished; next = week + 1."""
    import espn_league
    import lineup_lint
    import season_log
    from common import last_scoring_week
    final_week = None
    out = [f"Tuesday digest {season}: week {week} finished, planning week {week + 1}"]
    try:
        lg = espn_league.League(season)
        s = lg.settings()            # also caches the season's shape (common.last_scoring_week)
        final_week = last_scoring_week(season)
        if final_week is not None and week >= final_week:
            out[0] = f"Tuesday digest {season}: week {week} was the league's last scoring week -- closing the season"
        out += reconcile(lg, s, season, [w for w in (week - 1, week, week + 1) if w >= 1]) or \
            ["adds/drops: every move this week went through the guarded tool (or there were none)"]
        final = [{"slot": ESPN_SLOTS.get(p.get("slot"), str(p.get("slot"))), "player_id": p["id"], "name": p["name"],
                  "pos": p["pos"], "team": p.get("team"), "pts": p.get("espn_actual")} for p in lg.my_roster(week)]
        season_log.record_final(season, week, final)
    except Exception as e:  # noqa: BLE001
        return 4, "\n".join(out + [f"ERROR: ESPN read failed ({type(e).__name__}); nothing reconciled"])
    con = season_log.connect(season)
    runs = [dict(r) for r in con.execute("SELECT * FROM runs WHERE season=? AND week=? AND source='live'",
                                         (season, week))]
    last = max(runs, key=lambda r: (r["ts"], r["run_id"])) if runs else None
    if last:
        hard = [dict(r) for r in con.execute("SELECT code, name, player_id FROM lint_finding WHERE run_id=? "
                                             "AND severity='hard'", (last["run_id"],))]
        started = {r["player_id"]: r for r in con.execute(
            "SELECT * FROM lineup_final WHERE season=? AND week=? AND slot NOT IN ('BE','IR')", (season, week))}
        misses = [f"{h['code']} {h['name']}" for h in hard if h["player_id"] in started]
        out.append(f"week {week} last lint: {last['verdict']} at {last['ts']}"
                   + (f"; hard findings left in the final lineup: {', '.join(misses)}" if misses else ""))
    else:
        out.append(f"week {week}: NO lint ran")
    have = {}
    for r in runs:
        have[r["phase"]] = have.get(r["phase"], 0) + 1
    starters = {r["team"] for r in final if r["slot"] not in ("BE", "IR") and r.get("team")}
    expected, basis = expected_lints(season, week, starters or None)
    missed = [f"{ph} ({have.get(ph, 0)}/{n})" for ph, n in sorted(expected.items()) if have.get(ph, 0) < n]
    if missed:
        out.append(f"missed scheduled lints ({basis}): " + ", ".join(missed))
    con.close()
    if final_week is not None and week >= final_week:
        # The fantasy season is over: final reconcile done above, then the season
        # summary from the log; no next-week plan, no lint of a week nobody plays.
        out.append("season closed: no next-week plan. Season summary (season_log.py report):")
        out += ["  " + line for line in season_log.report(season).splitlines()]
        return 0, "\n".join(out)
    res = lineup_lint.run(season, week + 1, "tue", log=True)
    holes = [f"{f['fix']['hole']} ({f['code']} {f.get('name') or ''})".strip()
             for f in res.get("hard", []) if (f.get("fix") or {}).get("hole")]
    out.append("next-week holes (the only waiver prompts): " + (", ".join(holes) if holes else "none"))
    ahead = [f["evidence"]["value"] for f in res.get("soft", []) if f["code"] == "BYE_LOOKAHEAD"]
    if ahead:
        out.append("bye lookahead (plan these adds early): " + "; ".join(ahead))
    k = [r for r in res.get("lineup", []) if r["pos"] == "K"]
    out.append("K: fill (on bye)" if k and k[0].get("on_bye") else
               "K: hold (findings 04/28; drop_guard blocks a K-for-K swap)")
    out.append(f"D/ST: dst_rankings(week={week + 1}) -- lowest opponent implied total (finding 27)")
    out.append(f"next-week lint now: {res['verdict']} (Tuesday reports are not out yet; UNVERIFIED is expected)")
    return (4 if res["verdict"] == "ERROR" else 0), "\n".join(out)


def finished_week(season: int, now: datetime | None = None) -> int | None:
    """The NFL week that ended before the latest Tuesday 09:00 ET (the week the
    scheduled digest covers), from the schedule; None when it cannot be told."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent / "schedule"))
        import kickoff_gate
        now = now or datetime.now(timezone.utc)
        return kickoff_gate.digest_week(kickoff_gate.intended_tuesday(now),
                                        kickoff_gate.load_games(season, now))
    except Exception as e:  # noqa: BLE001 - caller asks for --week instead
        print(f"schedule unavailable ({type(e).__name__})", file=sys.stderr)
        return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Scheduled in-season run (read-only).")
    ap.add_argument("phase", choices=["tue", "thu", "sun", "mon"])
    ap.add_argument("--season", type=int, default=0)
    ap.add_argument("--week", type=int, default=0, help="tue: the week just finished (default: from the schedule); others: the week to lint")
    ap.add_argument("--no-notify", action="store_true")
    a = ap.parse_args(argv)
    st = nfl_state()
    season, week = a.season or st["season"], a.week or st["week"]
    import notify
    if a.phase == "tue" and not a.week:
        # The digest is about the week that just finished, never Sleeper's
        # current week: after the Tuesday-night rollover that is the next,
        # unplayed week. Same rule as kickoff_gate.cmd_tue.
        week = finished_week(season)
        if week is None:
            print("tue: cannot tell which week just finished from the schedule; "
                  "pass --week N (the week just finished)", file=sys.stderr)
            return 2
    if a.phase == "tue":
        code, text = tuesday(season, week)
        print(text)
        if not a.no_notify:
            notify.send(f"FF Tuesday digest week {week}" + (" (ERROR)" if code else ""),
                        "\n".join(text.splitlines()[1:]) or text, urgent=bool(code))
        return code
    import guards
    import lineup_lint
    import mcp_server
    res = lineup_lint.run(season, week, a.phase, save_token=mcp_server._save_proposal)
    print(guards.table(res))
    if not a.no_notify:
        notify.lint_notice(res)
    return res["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
