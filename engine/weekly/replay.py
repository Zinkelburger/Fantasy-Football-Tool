"""Re-run the guards on every saved 2026 week from files in the repo.

    .venv-league-sim/bin/python engine/weekly/replay.py [fixture.json]

Reads the real 2026 season from engine/weekly/testdata/private/replay_2026.json
(built by testdata/build_replay_2026.py; gitignored: it holds the owner's
lineups, moves and the league draft, and this repo is public). Without it,
say so and replay the invented season in testdata/replay_synthetic.json
(testdata/make_synthetic.py), which CI runs. Prints, for each week, the lineup lint
verdict as it would have run that week (phase "replay": saved official
reports, saved byes/kickoffs, points per game before the week, the coming
weeks' byes for BYE_LOOKAHEAD), then every 2026 add/drop with its hole flag
and what drop_guard would have said at the time. test_replay.py asserts the
same output, so a rule change that moves a verdict fails a test.

Limits of the saved inputs (said in the output, never hidden): ESPN injury
tags are not historical (not used); each player's NFL team is the one ESPN
listed on 2026-11-26; official reports are the saved nflverse ones (a week
without them is UNVERIFIED, never a pass); week-1 moves rank producers by the
league draft (preseason mode).
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import guards  # noqa: E402
import lineup_lint  # noqa: E402
import season_log  # noqa: E402

TESTDATA = Path(__file__).with_name("testdata")
FIXTURE = TESTDATA / "private" / "replay_2026.json"      # real season, gitignored
SYNTHETIC = TESTDATA / "replay_synthetic.json"           # invented season, committed


def load(path: Path | str = FIXTURE) -> dict:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"{p} is not here (real league data is never committed; build it with "
                                "testdata/build_replay_2026.py, or use the synthetic fixture)")
    return json.loads(p.read_text())


def _byes(fx: dict, w: int):
    b = fx["byes"].get(str(w))
    return set(b) if b is not None else None


def lint_context(fx: dict, week: int) -> dict:
    wk = fx["weeks"][str(week)]
    roster = [{"id": p["id"], "name": p["name"], "pos": p["pos"], "team": p["team"],
               "slot": lineup_lint.SLOT_IDS.get(p["slot"], 20),
               "eligible_slots": lineup_lint.SAVED_ELIGIBLE.get(p["pos"], [20]), "locked": False, "espn_tag": None}
              for p in wk["roster"]]
    pts = {p["id"]: (fx["points"].get(str(p["id"])) or {}).get("weeks", {}) for p in roster}
    now = (datetime.fromisoformat(wk["now"].replace("Z", "+00:00")) if wk.get("now")
           else datetime(fx["season"], 11, 26, tzinfo=timezone.utc))
    return {"season": fx["season"], "week": week, "phase": wk.get("phase") or "replay", "now": now,
            "slots": {int(k): v for k, v in fx["slots"].items()}, "roster": roster, "byes": _byes(fx, week),
            "byes_ahead": {w: _byes(fx, w) for w in range(week + 1, week + guards.LOOKAHEAD_WEEKS + 1)
                           if str(w) in fx["byes"]},
            "kickoffs": wk["kickoffs"], "official": {int(k): v for k, v in wk["official"].items()},
            "ppg": lineup_lint.ppg_from_weeks(pts, week), "stale": [],
            "freshness": {"mode": "saved replay"}, "git_sha": None}


def lint_week(fx: dict, week: int) -> dict:
    return guards.lint(lint_context(fx, week))


def grade_moves(fx: dict, db: Path | str | None = None) -> tuple[list[str], dict]:
    """Log the fixture's moves in a fresh season log, regrade them, return
    (lines, churn counts after the last move)."""
    tmp = None
    if db is None:
        tmp = tempfile.TemporaryDirectory()
        db = Path(tmp.name) / "replay.sqlite3"
    try:
        for m in fx["moves"]:
            season_log.record_txn(fx["season"], m["week"], m["add"], m["drop"], via_tool=False,
                                  espn_tx_id=f"replay-{m['processed']}-{(m['add'] or {}).get('id')}",
                                  kind=m["type"], source="replay fixture", processed_ts=m["processed"],
                                  hole=None, path=db)
        rosters = {w: {"1": [{**p, "nfl": p["team"]} for p in v["roster"]]} for w, v in fx["weeks"].items()}

        def official_for(w, roster):
            wk = fx["weeks"].get(str(w))
            if not wk:
                return {}
            off = {int(k): v for k, v in wk["official"].items()}
            # Players re-added for the pre-move roster were not in that week's saved
            # roster: their status is unknown unless the saved report lists them.
            return {p["id"]: off[p["id"]] for p in roster if p["id"] in off}

        def opportunity_for(w):
            o = fx["opportunity"].get(str(w))
            if not o:
                return None, None
            return ({f"name:{n}": {"name": n, "pos": pos, "value": v} for n, pos, v in o["rows"]},
                    o["through_week"])
        draft = {pid: {"name": str(pid), "pos": pos, "value": -float(pick)}
                 for pid, pos, pick in fx.get("draft") or []} or None
        lines = season_log.regrade_moves(fx["season"], rosters, fx["points"], "1", db, draft=draft,
                                         slots={int(k): v for k, v in fx["slots"].items()},
                                         byes_for=lambda w: _byes(fx, w), official_for=official_for,
                                         opportunity_for=opportunity_for)
        last = max(m["week"] for m in fx["moves"])
        return lines, season_log.churn_counts(fx["season"], last + 1, path=db)
    finally:
        if tmp:
            tmp.cleanup()


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    path = Path(argv[0]) if argv else FIXTURE
    if not argv and not FIXTURE.exists():
        print(f"NOTE: {FIXTURE} is absent (real league data stays out of the repo); replaying the invented "
              f"season in {SYNTHETIC.name} instead")
        path = SYNTHETIC
    fx = load(path)
    print(f"guard replay {fx['season']} from {path.name}")
    for w in sorted(int(x) for x in fx["weeks"]):
        res = lint_week(fx, w)
        hard = ", ".join(f"{h['code']} {h['name'] or h['slot']}" for h in res["hard"]) or "-"
        soft = ", ".join(sorted({s["code"] for s in res["soft"]})) or "-"
        unk = len(res["unknown"])
        print(f"  wk{w:>2} {res['verdict']:10} hard: {hard}; warn: {soft}; unknown: {unk}")
        for s in res["soft"]:
            if s["code"] == "BYE_LOOKAHEAD":
                print(f"        lookahead: {s['evidence']['value']}")
    lines, churn = grade_moves(fx)
    print("moves (hole flag; for app moves, what drop_guard would have said):")
    for line in lines:
        print("  " + line)
    print(f"churn after the last move: {churn['adds_season']} non-hole adds counted (budget "
          f"{guards.CHURN_SEASON_MAX}), {churn['unknown_hole_adds']} with an unknown hole flag (not counted)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
