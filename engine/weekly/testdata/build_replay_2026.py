"""Build testdata/replay_2026.json: every 2026 week with saved inputs, for the
re-runnable guard replay in test_replay.py.

    .venv-league-sim/bin/python engine/weekly/testdata/build_replay_2026.py \
        --rosters rosters_2026.json --points points_2026.json --transactions transactions_raw.json \
        --draft draft_2026.json

Inputs: the saved ESPN league reads (rosters/points per week, read-only, made
2026-11-26; not in the repo because they hold every team's roster and member
ids) plus files that are: data/weekly/injuries_2026.csv, lines_2026.csv,
opportunity_2026_weekly.csv and the cached nflverse schedule.

Output keeps only what the guards read: your team's lineup rows (ESPN player
ids and names), league points per player per week (for points-to-date ranks
and points per game), byes and kickoffs per week, the saved official report
status per rostered player, the usage opportunity values the drop guard ranks
by, and your 2026 moves (ids, names, weeks, timestamps). No league, team,
manager or member names or ids.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import lineup_lint  # noqa: E402
import season_log  # noqa: E402

SEASON = 2026
OPP_TOP = 60          # opportunity rows kept per position per week (ranks matter up to the cap, 30)


def build(rosters: dict, points: dict, transactions: dict, team: str = "1", draft: list | None = None) -> dict:
    weeks = sorted(int(w) for w in rosters)
    out = {"_note": __doc__.split("\n\n")[0] + " Built " + datetime.now(timezone.utc).strftime("%Y-%m-%d")
           + ". Regenerate with testdata/build_replay_2026.py.",
           "season": SEASON, "slots": lineup_lint.SAVED_SLOTS, "weeks": {}, "byes": {}, "moves": []}
    last = max(weeks)
    for w in range(1, min(18, last + lineup_lint.guards.LOOKAHEAD_WEEKS) + 1):
        b = lineup_lint.byes_for(SEASON, w)
        out["byes"][str(w)] = sorted(b) if b is not None else None
    moved = {}          # week -> players added or dropped that week (their status at the time)
    for txs in transactions.values():
        for t in txs:
            if str(t.get("teamId")) == team and t.get("status") == "EXECUTED":
                for i in t.get("items", []):
                    if i.get("type") in ("ADD", "DROP"):
                        moved.setdefault(int(t["scoringPeriodId"]), set()).add(int(i["playerId"]))
    lookup = {int(k): {"id": int(k), "name": v["name"], "pos": v["pos"], "team": v.get("nfl")}
              for k, v in points.items()}
    for w in weeks:
        rows = [{"id": int(p["id"]), "name": p["name"], "pos": p["pos"], "team": p.get("nfl"), "slot": p["slot"],
                 "pts": p.get("pts")} for p in rosters[str(w)][team]]
        ctx = lineup_lint.saved_context(SEASON, w, rosters, points, team, now=datetime(2026, 11, 26, tzinfo=timezone.utc))
        extra = [lookup[i] for i in moved.get(w, set()) if i in lookup and i not in {r["id"] for r in rows}]
        official = {**lineup_lint.official_saved(SEASON, w, extra), **ctx["official"]}
        out["weeks"][str(w)] = {
            "roster": rows,
            "kickoffs": {t: k.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                         for t, k in sorted(ctx["kickoffs"].items())},
            "official": {str(k): {"status": v["status"], "practice": v.get("practice") or {}}
                         for k, v in official.items()},
        }
    keep = {}
    for pid, v in points.items():
        wk = {w: x for w, x in (v.get("weeks") or {}).items() if x is not None}
        if wk:
            keep[pid] = {"name": v["name"], "pos": v["pos"], "weeks": wk}
    out["points"] = keep
    opp = {}
    for w in range(2, last + 1):
        pool, newest = season_log._opportunity_before(SEASON, w)
        if not pool:
            continue
        top = []
        for pos in ("QB", "RB", "WR", "TE"):
            at = sorted((r for r in pool.values() if r["pos"] == pos), key=lambda r: -r["value"])[:OPP_TOP]
            top += [[r["name"], r["pos"], round(r["value"], 3)] for r in at]
        opp[str(w)] = {"through_week": newest, "rows": top}
    out["opportunity"] = opp
    names = {int(k): v for k, v in points.items()}
    for w in weeks:
        for p in rosters[str(w)][team]:
            names.setdefault(int(p["id"]), {"name": p["name"], "pos": p["pos"]})
    seen = set()
    for txs in transactions.values():
        for t in txs:
            if str(t.get("teamId")) != team or t.get("status") != "EXECUTED" \
                    or t.get("type") not in ("FREEAGENT", "WAIVER") or t["id"] in seen:
                continue
            seen.add(t["id"])
            a = next((i["playerId"] for i in t.get("items", []) if i.get("type") == "ADD"), None)
            d = next((i["playerId"] for i in t.get("items", []) if i.get("type") == "DROP"), None)

            def who(pid):
                if pid is None:
                    return None
                v = names.get(int(pid), {})
                return {"id": int(pid), "name": v.get("name", str(pid)), "pos": v.get("pos")}
            ts = datetime.fromtimestamp((t.get("processDate") or t.get("proposedDate")) / 1000, timezone.utc)
            out["moves"].append({"week": int(t["scoringPeriodId"]), "type": t["type"],
                                 "processed": ts.strftime("%Y-%m-%dT%H:%M:%SZ"), "add": who(a), "drop": who(d)})
    out["moves"].sort(key=lambda m: m["processed"])
    # The league draft in pick order (ESPN player id, position, overall pick only):
    # the drop guard's preseason mode ranks producers by it before week 1 points.
    out["draft"] = [[int(p["espn_id"]), p["pos"], int(p["overall"])] for p in (draft or []) if p.get("pos")]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--rosters", required=True)
    ap.add_argument("--points", required=True)
    ap.add_argument("--transactions", required=True)
    ap.add_argument("--draft", default=None, help="saved league draft picks (espn_id, pos, overall)")
    ap.add_argument("--team", default="1")
    ap.add_argument("--out", default=str(HERE / "private" / "replay_2026.json"),
                    help="default testdata/private/ (gitignored: real league data never goes in the public repo)")
    a = ap.parse_args()
    data = build(json.loads(Path(a.rosters).read_text()), json.loads(Path(a.points).read_text()),
                 json.loads(Path(a.transactions).read_text()), a.team,
                 json.loads(Path(a.draft).read_text()) if a.draft else None)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(data, separators=(",", ":"), sort_keys=True))
    print(f"wrote {a.out}: weeks {sorted(int(w) for w in data['weeks'])}, {len(data['moves'])} moves, "
          f"{len(data['points'])} players with points")
    return 0


if __name__ == "__main__":
    sys.exit(main())
