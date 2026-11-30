"""Check the drop guard's thresholds against every team's 2026 moves.

    .venv-league-sim/bin/python engine/weekly/guard_thresholds.py \
        --rosters rosters_2026.json --points points_2026.json --transactions transactions_raw.json

Inputs are the saved, read-only ESPN league reads (all 12 teams' rosters and
league points per week, and the mTransactions2 feed); they are not in the repo
(member ids, every manager's roster). Nothing here is a projection and no
point gap is turned into a win probability.

What it measures, for executed FREEAGENT/WAIVER moves of all teams:
  G1  dropped players by their rank at the position on league points to date
      (weeks before the move): what they scored over the next WINDOW weeks,
      against the player added in the same move, and how often they still
      scored like a starter (top-N at the position in that window).
  G3  adds that did not fill a hole (dedicated starting slot short of a healthy,
      non-bye player; injuries from data/weekly/injuries_<season>.csv, so only
      weeks with a saved report are classified): how often the add outscored
      the drop over the window, and how often he was started.
  Re-drop: players dropped within REDROP weeks of being added.
Every result carries its sample size.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import guards  # noqa: E402
import lineup_lint  # noqa: E402

WINDOW = 4
STARTER_LINE = {"QB": 12, "RB": 24, "WR": 30, "TE": 12}
BENCH_SLOTS = {"BE", "IR"}


def _pts(points: dict, pid, weeks) -> tuple[float, int]:
    v = (points.get(str(pid)) or {}).get("weeks") or {}
    vals = [v[str(w)] for w in weeks if str(w) in v and v[str(w)] is not None]
    return float(sum(vals)), len(vals)


def _rank_to_date(points: dict, pid, pos: str, week: int) -> int | None:
    tot = []
    for k, v in points.items():
        if v.get("pos") != pos:
            continue
        s = sum(x for w, x in (v.get("weeks") or {}).items() if int(w) < week and x is not None)
        tot.append((s, k))
    tot.sort(reverse=True)
    for i, (_, k) in enumerate(tot, 1):
        if k == str(pid):
            return i
    return None


def _window_rank(points: dict, pid, pos: str, weeks) -> int | None:
    tot = sorted(((_pts(points, k, weeks)[0], k) for k, v in points.items() if v.get("pos") == pos), reverse=True)
    for i, (_, k) in enumerate(tot, 1):
        if k == str(pid):
            return i
    return None


def moves(transactions: dict) -> list[dict]:
    seen, out = set(), []
    for txs in transactions.values():
        for t in txs:
            if t.get("status") != "EXECUTED" or t.get("type") not in ("FREEAGENT", "WAIVER") or t["id"] in seen:
                continue
            seen.add(t["id"])
            a = next((i["playerId"] for i in t.get("items", []) if i.get("type") == "ADD"), None)
            d = next((i["playerId"] for i in t.get("items", []) if i.get("type") == "DROP"), None)
            out.append({"team": str(t["teamId"]), "week": int(t["scoringPeriodId"]), "add": a, "drop": d,
                        "ts": t.get("processDate") or t.get("proposedDate") or 0})
    return sorted(out, key=lambda m: m["ts"])


def hole_flag(m: dict, all_moves: list[dict], rosters: dict, points: dict, season: int) -> int | None:
    import season_log
    w = m["week"]
    saved = rosters.get(str(w), {}).get(m["team"])
    if saved is None:
        return None
    lookup = {int(k): {"id": int(k), "name": v["name"], "pos": v["pos"], "nfl": v.get("nfl")}
              for k, v in points.items()}
    cur = {int(p["id"]): season_log._row(p, lineup_lint.SLOT_IDS) for p in saved}
    later = [x for x in all_moves if x["team"] == m["team"] and x["week"] == w and x["ts"] >= m["ts"]]
    for x in reversed(later):
        if x["add"] is not None:
            cur.pop(int(x["add"]), None)
        if x["drop"] is not None and int(x["drop"]) in lookup:
            cur[int(x["drop"])] = {**season_log._row(lookup[int(x["drop"])], {}), "slot": 20}
    pre = list(cur.values())
    pos = (lookup.get(int(m["add"])) or {}).get("pos")
    if not pos:
        return None
    official = lineup_lint.official_saved(season, w, pre)
    h, _ = season_log.hole_for(pos, w, pre, dict(lineup_lint.SAVED_SLOTS), lineup_lint.byes_for(season, w), official)
    return h


def started_weeks(rosters: dict, team: str, pid, weeks) -> int:
    n = 0
    for w in weeks:
        for p in rosters.get(str(w), {}).get(team, []):
            if int(p["id"]) == int(pid) and p.get("slot") not in BENCH_SLOTS:
                n += 1
    return n


def run(rosters: dict, points: dict, transactions: dict, season: int) -> dict:
    from common import CACHE
    if not (CACHE / f"schedules_{season}.parquet").exists():
        raise RuntimeError(f"no {season} schedule cached (schedules_{season}.parquet): byes for the hole check are "
                           "unknown; pass --season for the season the rosters file is from")
    last = max(int(w) for w in rosters)
    ms = moves(transactions)
    pos_of = {int(k): v["pos"] for k, v in points.items()}
    res = {"moves": len(ms), "teams": len({m["team"] for m in ms}), "last_week": last, "window": WINDOW}
    # ---------------- G1: drops by rank to date
    bands = {}
    for m in ms:
        if m["drop"] is None or pos_of.get(int(m["drop"])) not in guards.PRODUCER_CAP or m["week"] < 3:
            continue
        pos = pos_of[int(m["drop"])]
        weeks = [w for w in range(m["week"], min(last, m["week"] + WINDOW - 1) + 1)]
        if len(weeks) < 2:
            continue
        r = _rank_to_date(points, m["drop"], pos, m["week"])
        dp, dg = _pts(points, m["drop"], weeks)
        ap, _ = _pts(points, m["add"], weeks) if m["add"] else (0.0, 0)
        wr = _window_rank(points, m["drop"], pos, weeks)
        cap = guards.PRODUCER_CAP[pos]
        band = "inside cap" if r is not None and r <= cap else (
            "cap to 2x cap" if r is not None and r <= 2 * cap else "beyond 2x cap")
        b = bands.setdefault((pos, band), {"n": 0, "drop_ppw": [], "add_beat_drop": 0, "starter_after": 0})
        b["n"] += 1
        b["drop_ppw"].append(dp / len(weeks))
        b["add_beat_drop"] += int(ap > dp)
        b["starter_after"] += int(wr is not None and wr <= STARTER_LINE[pos])
    res["g1"] = {f"{p} {b}": {"n": v["n"], "drop_median_pts_per_week": round(statistics.median(v["drop_ppw"]), 1),
                             "add_outscored_drop": v["add_beat_drop"],
                             "drop_scored_like_a_starter": v["starter_after"]}
                 for (p, b), v in sorted(bands.items())}
    # ---------------- G3: hole vs non-hole adds
    groups = {}
    for m in ms:
        if m["add"] is None or pos_of.get(int(m["add"])) in ("DST", None):
            continue
        weeks = [w for w in range(m["week"], min(last, m["week"] + WINDOW - 1) + 1)]
        if len(weeks) < 2:
            continue
        h = hole_flag(m, ms, rosters, points, season)
        key = {1: "hole", 0: "non-hole", None: "unknown"}[h]
        ap, _ = _pts(points, m["add"], weeks)
        dp, _ = _pts(points, m["drop"], weeks) if m["drop"] else (0.0, 0)
        g = groups.setdefault(key, {"n": 0, "add_outscored_drop": 0, "started_any": 0, "gap": []})
        g["n"] += 1
        g["add_outscored_drop"] += int(ap > dp)
        g["started_any"] += int(started_weeks(rosters, m["team"], m["add"], weeks) > 0)
        g["gap"].append(ap - dp)
    res["g3"] = {k: {"n": v["n"], "add_outscored_drop": v["add_outscored_drop"], "add_started": v["started_any"],
                     "median_window_gap_pts": round(statistics.median(v["gap"]), 1) if v["gap"] else None}
                 for k, v in groups.items()}
    # per-team non-hole add counts (counts only; 12 teams cannot tie a count to results)
    per = {}
    for m in ms:
        if m["add"] is not None and pos_of.get(int(m["add"])) not in ("DST", None):
            per.setdefault(m["team"], 0)
            per[m["team"]] += 1
    res["skill_k_adds_per_team"] = sorted(per.values())
    # ---------------- re-drops
    added = {}
    redrops = []
    for m in ms:
        if m["drop"] is not None and (m["team"], m["drop"]) in added \
                and m["week"] - added[(m["team"], m["drop"])] <= guards.REDROP_WEEKS \
                and pos_of.get(int(m["drop"])) != "DST":
            weeks = [w for w in range(m["week"], min(last, m["week"] + WINDOW - 1) + 1)]
            if len(weeks) >= 2:
                dp, _ = _pts(points, m["drop"], weeks)
                ap, _ = _pts(points, m["add"], weeks) if m["add"] else (0.0, 0)
                redrops.append(ap > dp)
        if m["add"] is not None:
            added[(m["team"], m["add"])] = m["week"]
    res["redrop"] = {"n": len(redrops), "add_outscored_redropped": sum(redrops)}
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--rosters", required=True)
    ap.add_argument("--points", required=True)
    ap.add_argument("--transactions", required=True)
    ap.add_argument("--season", type=int, default=0,
                    help="season the saved files are from (default: the current season, nfl_state)")
    a = ap.parse_args(argv)
    if not a.season:
        from common import current_season
        a.season = current_season()
    res = run(json.loads(Path(a.rosters).read_text()), json.loads(Path(a.points).read_text()),
              json.loads(Path(a.transactions).read_text()), a.season)
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
