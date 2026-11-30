"""Build everything public for the current NFL week.

    python build_week.py            # current week (Sleeper state)
    python build_week.py --week 3   # a specific week of the current season
    python build_week.py --offline  # recompute from the cache, no fetches

Steps, all deterministic given the fetched inputs:
  1. lines      -> data/weekly/lines_<season>.csv        (Vegas, live + lookahead)
  2. opportunity-> data/weekly/opportunity_<season>*.csv (expected points)
  3. injuries   -> data/weekly/injuries_<season>.csv, depth_<season>.csv
     team ctx   -> data/weekly/team_context_<season>.csv   (EPA/PROE/CPOE percentiles)
  4. sources    -> weekly_sources.py: ECR data/weekly/ecr_<season>_wkNN.csv
                   (FantasyPros API with a key, else the keyless fftiers
                   bucket; REQUIRED), club injury reports (optional); with
                   --local-sources also Subvertadown and a First Down import
  5. latest.json + week_<season>_wkNN.json               (what the site reads)

Exit codes: 0 every source saved; 3 the bundle was written but a REQUIRED
source (ECR) was not saved, so the run must still go red; anything else is
a crash. `--status-file F` writes one status row per source (and nfelo) for
`weekly_sources.py check F`.

The GitHub workflow runs this Tuesday and Saturday and commits data/weekly/;
Cloudflare Pages rebuilds foss.football from the commit.
"""
from __future__ import annotations

import argparse
import json
import sys

import polars as pl

from common import DATA, FORMATS, MODEL, SKILL, TEAMS, nfl_state, now_iso, week_key
import fantasypros
import injuries as inj_mod
import lines as lines_mod
import opportunity
import advanced_usage
import team_context
import team_strength
import weekly_sources

TOP_PER_POS = {"QB": 40, "RB": 70, "WR": 90, "TE": 40}


def skill_rows(tbl: pl.DataFrame, weekly: pl.DataFrame, lines_wk: pl.DataFrame,
               inj_wk: pl.DataFrame) -> list[dict]:
    line_by_team = {r["team"]: r for r in lines_wk.iter_rows(named=True)}
    inj_by_id = {r["gsis_id"]: r for r in inj_wk.iter_rows(named=True)} if inj_wk.height else {}
    out = []
    per_pos = {p: 0 for p in SKILL}
    for r in tbl.iter_rows(named=True):
        pos = r["pos"]
        if pos not in per_pos or per_pos[pos] >= TOP_PER_POS[pos]:
            continue
        per_pos[pos] += 1
        line = line_by_team.get(r["team"])
        ij = inj_by_id.get(r["player_id"])
        out.append({
            "id": r["player_id"], "name": r["name"], "pos": pos, "team": r["team"],
            "games": r["games"] or 0,
            "ewma": {f: round(r[f"ewma_ep_{f}"], 1) for f in FORMATS},
            "ep": {f: (round(r[f"ep_{f}"], 1) if r.get(f"ep_{f}") is not None else None) for f in FORMATS},
            "pts": {f: (round(r[f"pts_{f}"], 1) if r.get(f"pts_{f}") is not None else None) for f in FORMATS},
            "last": {"week": r.get("last_week"),
                     "ep": {f: (round(r[f"last_ep_{f}"], 1) if r.get(f"last_ep_{f}") is not None else None) for f in FORMATS},
                     "pts": {f: (round(r[f"last_pts_{f}"], 1) if r.get(f"last_pts_{f}") is not None else None) for f in FORMATS}},
            "usage": {k: (round(r[f"{k}_pg"], 1) if r.get(f"{k}_pg") is not None else None)
                      for k in ("rush_att", "tgt", "rush_rz", "tgt_rz", "tgt_ez", "air_yds", "pass_att")},
            "opp": line["opp"] if line else None,
            "home": line["home"] if line else None,
            "imp_own": line["imp_own"] if line else None,
            "imp_opp": line["imp_opp"] if line else None,
            "injury": ({"status": ij.get("report_status"), "injury": ij.get("report_primary_injury"),
                        "practice": ij.get("practice_status")} if ij else None),
        })
    return out


def reddit_pool_maintenance() -> list[str]:
    """Keep the ff-reddit resolver's player pool current with the snapshot just saved.

    expand_pool.py appends every ESPN depth-chart player the pool lacks;
    refresh_pool.py corrects teams and byes against Sleeper. Both are
    stdlib-only scripts run with this interpreter. When the pool changes the
    corpus ranking cache is dropped so mentions re-resolve with the new teams.
    """
    import pathlib
    import subprocess
    scraper = pathlib.Path(__file__).resolve().parents[1] / "reddit-scraper"
    pool = scraper / "combined_with_depth.csv"
    before = pool.read_bytes() if pool.exists() else b""
    out = []
    for script in ("expand_pool.py", "refresh_pool.py"):
        proc = subprocess.run([sys.executable, str(scraper / script)], cwd=scraper,
                              capture_output=True, text=True, timeout=300)
        summary = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        out.append(f"{script}: " + (summary[-1] if summary else f"exit {proc.returncode}"))
        if proc.returncode:
            out.append(f"  stderr: {proc.stderr.strip()[-300:]}")
    if pool.exists() and pool.read_bytes() != before:
        cache = scraper / "corpus" / "index_cache.json"
        if cache.exists():
            cache.unlink()
            out.append("pool changed: dropped corpus/index_cache.json")
    return out


def build(season: int, week: int, refresh: bool = True, local_sources: bool = False,
          status: list | None = None, reddit_pool: bool = True, season_type: str = "regular") -> dict:
    """`status`, when given, collects one row per snapshot source (see weekly_sources)."""
    status = [] if status is None else status
    print(f"» lines {season} wk{week}")
    ln = lines_mod.build(season, week, refresh)
    if refresh:
        print(f"» nfelo ratings {season}")
        try:
            elo = team_strength.refresh_nfelo(season)
            print(f"  week {elo['week']}, {len(elo['ratings'])} teams")
        except Exception as e:  # noqa: BLE001 - future-week forecasts fall back to the lines fit
            print(f"  nfelo skipped: {e}", file=sys.stderr)
        ns = team_strength.nfelo_status(season, week)
        fresh = bool(ns["available"] and not ns["stale"])
        status.append({"source": "nfelo", "ok": fresh, "required": False, "at": now_iso(),
                       "rows": ns["ratings_week"], "retrieved_at": ns["retrieved_at"],
                       "error": None if fresh else ns["text"]})
        print(f"  {ns['text']}")
    print(f"» opportunity {season}")
    weekly, tbl = opportunity.write(season, refresh)
    print(f"» advanced usage {season}")
    # Reuse the exact PBP/stats cache that just produced expected points.
    # FTN/PFR are optional and track missing/late data in their own manifest.
    advanced_usage.write(season, refresh=refresh, refresh_base=False)
    print(f"» team context {season}")
    try:
        tc, _ = team_context.write(season)
        print(f"  {tc.height} team-weeks")
    except Exception as e:  # noqa: BLE001 - descriptive context, never fatal
        print(f"  team context skipped: {e}", file=sys.stderr)
    print(f"» injuries/depth {season}")
    inj_all, depth = inj_mod.build(season, refresh)
    if refresh and reddit_pool:
        print("» reddit resolver pool (depth-chart players, live teams)")
        try:
            for line in reddit_pool_maintenance():
                print(f"  {line}")
        except Exception as e:  # noqa: BLE001 - resolver upkeep never blocks the build
            print(f"  reddit pool maintenance skipped: {e}", file=sys.stderr)
    inj_wk = inj_all.filter(pl.col("week") == week)
    lines_wk = ln.filter(pl.col("week") == week)
    print("» weekly sources (ECR required; club reports" + (", Subvertadown, First Down" if local_sources else "")
          + " optional)")
    ecr = None
    if not refresh:
        ecr = fantasypros.load(season, week)
    else:
        # The paid API when a key is configured, otherwise Boris Chen's
        # public bucket: the same FantasyPros consensus plus tiers, no key,
        # checked against this week's schedule because its files carry no
        # week number. Every source reports; none raises here.
        schedule = {r["team"]: r["opp"] for r in lines_wk.iter_rows(named=True)}
        status += weekly_sources.snapshot(season, week, local=local_sources, schedule=schedule or None,
                                          season_type=season_type)
        if any(s["source"] == "ecr" and s["ok"] for s in status):
            ecr = fantasypros.load(season, week)
        for line in weekly_sources.summary_lines(status):
            print(f"  {line}")
    ranks = lines_mod.rankings(ln, week)
    coef = json.loads((MODEL / "ep_coefficients.json").read_text())
    played_games = int(lines_wk.filter(pl.col("played")).height // 2)
    out = {
        "season": season, "week": week, "generated": now_iso(),
        "label": f"{season} Week {week}",
        "lines": lines_wk.to_dicts(),
        "dst": ranks["dst"], "k": ranks["k"],
        "skill": skill_rows(tbl, weekly, lines_wk, inj_wk),
        "injuries": [{"team": r["team"], "name": r["full_name"], "pos": r["position"],
                      "status": r["report_status"], "injury": r["report_primary_injury"],
                      "practice": r["practice_status"]}
                     for r in inj_wk.iter_rows(named=True)
                     if r["position"] in ("QB", "RB", "WR", "TE", "K")],
        "ecr_available": bool(ecr),
        "ecr_source": (ecr[0].get("source") or "fantasypros") if ecr else None,
        "games_played_this_week": played_games,
        "model": {"fitted": coef["fitted"], "fit_seasons": coef["fit_seasons"],
                  "holdout": coef["holdout"], "eval": coef["eval"],
                  "coef": coef["coef"], "features": coef["features"]},
        "teams": TEAMS,
    }
    (DATA / "latest.json").write_text(json.dumps(out, separators=(",", ":")))
    (DATA / f"week_{week_key(season, week)}.json").write_text(json.dumps(out, separators=(",", ":")))
    print(f"wrote data/weekly/latest.json: {len(out['skill'])} skill rows, "
          f"{len(out['dst'])} teams with lines, {len(out['injuries'])} injury rows")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", type=int)
    ap.add_argument("--season", type=int)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--local-sources", action="store_true",
                    help="this machine only: also Subvertadown, First Down import and the ECR archive")
    ap.add_argument("--status-file", help="write per-source snapshot status JSON here")
    ap.add_argument("--no-reddit-pool", action="store_true",
                    help="skip the ff-reddit resolver pool upkeep (it rewrites engine/reddit-scraper files)")
    ap.add_argument("--opportunity-only", action="store_true", help="Rebuild usage from cache, preserving saved market and injury inputs")
    a = ap.parse_args(argv)
    if a.opportunity_only:
        out = json.loads((DATA / 'latest.json').read_text())
        if (a.season and a.season != out['season']) or (a.week and a.week != out['week']):
            ap.error('Opportunity-only rebuild must match the saved bundle season and decision week')
        weekly, tbl = opportunity.write(out['season'], refresh=False)
        # Keep the private advisor's metadata and list separate from the full
        # public player-week export. No odds, news or roster requests here.
        previous = {r['id']: r for r in out['skill']}
        rows = skill_rows(tbl, weekly, pl.DataFrame(), pl.DataFrame())
        for r in rows:
            old = previous.get(r['id'], {})
            for key in ('opp', 'home', 'imp_own', 'imp_opp', 'injury'):
                r[key] = old.get(key)
        out['skill'] = rows
        coef = json.loads((MODEL / 'ep_coefficients.json').read_text())
        out['model'] = {k: coef[k] for k in ('fitted', 'fit_seasons', 'holdout', 'eval', 'coef', 'features')}
        out['opportunityGeneratedAt'] = now_iso()
        (DATA / 'latest.json').write_text(json.dumps(out, separators=(',', ':')))
        print(f"Rebuilt usage only: {weekly.height} player-games; saved market and injury inputs retained")
        return
    st = nfl_state()
    season = a.season or st["season"]
    week = a.week or st["week"]
    season_type = st.get("season_type") or "regular"
    status: list = []
    if season_type != "regular" and not a.week:
        # Preseason, playoffs, offseason: no current fantasy week, and every
        # weekly source serves the regular season only. Nothing to build, nothing
        # required; say so and stay green. An explicit --week still builds.
        status = weekly_sources.snapshot(season, week, season_type=season_type)
        print(f"{'offseason' if season_type != 'pre' else 'preseason'} (Sleeper season_type={season_type}, "
              f"week {week}): no weekly build; ECR not expected. Run build_week.py --week N to build anyway.")
        for line in weekly_sources.summary_lines(status):
            print(f"  {line}")
        if a.status_file:
            weekly_sources.write_status(a.status_file, season, week, status)
        return 0
    build(season, week, refresh=not a.offline, local_sources=a.local_sources, status=status,
          reddit_pool=not a.no_reddit_pool, season_type=season_type)
    if a.status_file:
        weekly_sources.write_status(a.status_file, season, week, status)
    missing = weekly_sources.required_failures(status)
    if missing:
        print("REQUIRED source not saved: " + "; ".join(f"{s['source']}: {s.get('error')}" for s in missing)
              + ". The bundle was written; exit 3 so the run is not green.", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
