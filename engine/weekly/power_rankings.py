"""League power rankings: every team, results first, no projections.

    .venv-league-sim/bin/python engine/weekly/power_rankings.py [--week N] [--json]

For each team:
  record / PF   what ESPN says happened so far. The ranking key: wins, then
                points for.
  expert        how many of the team's available players sit inside this
                week's FantasyPros expert lines at their position (QB12, RB24,
                WR24, TE12): a count of expert-ranked starters, not a forecast.
  sidelined     players in the IR slot or ESPN-tagged IR/suspended.

No ESPN projection, no ESPN "value", no model projection (owner's rule) and
no chance of winning. rank_teams() is pure and unit-tested; league_rankings()
does the fetch.
"""
from __future__ import annotations

import argparse
import json
import sys

SEASON_ENDING = ("INJURY_RESERVE", "SUSPENSION")
EXPERT_LINE = {"QB": 12, "RB": 24, "WR": 24, "TE": 12}


def team_facts(players: list[dict]) -> dict:
    """Expert-ranked players by position and the sidelined list for one roster."""
    healthy = [p for p in players if p.get("slot") != 21
               and (p.get("injury") or "ACTIVE") not in SEASON_ENDING]
    expert = {}
    for pos, line in EXPERT_LINE.items():
        expert[pos] = sum(1 for p in healthy if p.get("pos") == pos
                          and ((p.get("ecr") or {}).get("rank") or 999) <= line)
    return {"expert": expert, "expert_total": sum(expert.values()),
            "sidelined": [p["name"] for p in players if p not in healthy]}


def rank_teams(rosters: dict[int, list[dict]], teams: list[dict], results: dict[int, dict] | None = None,
               my_team_id: int | None = None) -> list[dict]:
    """Rows ordered by wins, then points for. `results[team_id]` = {wins, losses, pf}."""
    results = results or {}
    names = {t["id"]: t["name"] for t in teams}
    rows = []
    for tid, players in rosters.items():
        r = results.get(tid, {})
        rows.append({"team_id": tid, "name": names.get(tid, str(tid)), "mine": tid == my_team_id,
                     "wins": r.get("wins", 0), "losses": r.get("losses", 0),
                     "pf": round(r.get("pf", 0.0), 1), **team_facts(players)})
    rows.sort(key=lambda r: (-r["wins"], -r["pf"], r["name"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return rows


def league_rankings(season: int, week: int) -> dict:
    """Fetch every roster and the scoreboard, attach allowed facts, return the rows."""
    import mcp_server
    lg, s, attach = mcp_server.evidence_attacher(season, week)
    rosters = {tid: [attach(p) for p in ps] for tid, ps in lg.rosters(week).items()}
    results = {t["id"]: {"wins": t["record"].get("wins", 0), "losses": t["record"].get("losses", 0), "pf": 0.0}
               for t in s["teams"]}
    played = (s.get("matchup_period") or week) - 1
    for period in range(1, played + 1):
        for m in lg.scoreboard(period):
            results[m["home_id"]]["pf"] += m["home_pts"] or 0.0
            if m["away_id"] in results:
                results[m["away_id"]]["pf"] += m["away_pts"] or 0.0
    ranking = mcp_server._ecr_state(season, week)
    rows = rank_teams(rosters, s["teams"], results, s["my_team_id"])
    return {"league": s["league"], "season": season, "week": week, "scoring": s["scoring_format"],
            "weeks_played": played, "rows": rows,
            "ranking": ranking["path"] + (f" ({ranking['problem']})" if not ranking["ok"] else "")}


def report(res: dict) -> str:
    out = [f"{res['league']} {res['season']} power rankings before week {res['week']} "
           f"({res['scoring']}; {res['weeks_played']} week(s) played)",
           f"  {'#':>2} {'team':30} {'rec':>5} {'PF':>6}  expert-ranked QB/RB/WR/TE"]
    for r in res["rows"]:
        e = r["expert"]
        out.append(f"  {r['rank']:>2} {r['name']:30} {r['wins']}-{r['losses']:<3} {r['pf']:>6.1f}  "
                   f"{e['QB']}/{e['RB']}/{e['WR']}/{e['TE']}{'  <- you' if r['mine'] else ''}")
    out += ["order    = wins, then points for (results so far)",
            "expert   = players inside this week's FantasyPros lines QB12/RB24/WR24/TE12 "
            f"(ranking file: {res.get('ranking', 'unknown')}); a count, not a forecast"]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--week", type=int, default=0, help="decision week (default: current)")
    ap.add_argument("--json", action="store_true", help="print the rows as JSON")
    ap.add_argument("--starters", action="store_true", help="also list each team's sidelined players")
    a = ap.parse_args(argv)
    import mcp_server
    season, week = mcp_server._week(a.week)
    res = league_rankings(season, week)
    if a.json:
        print(json.dumps(res, indent=1))
        return 0
    print(report(res))
    if a.starters:
        for r in res["rows"]:
            if r["sidelined"]:
                print(f"{r['rank']}. {r['name']} sidelined: {', '.join(r['sidelined'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
