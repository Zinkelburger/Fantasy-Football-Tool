"""Write testdata/replay_synthetic.json: an INVENTED league season for the guard
replay tests that run in CI.

    .venv-league-sim/bin/python engine/weekly/testdata/make_synthetic.py

Every name, id, team code, point total and date here is made up. It has the
same shape as the private real-season fixture (testdata/private/, gitignored)
and covers the same rule paths: a clean week, a Thursday-only week, an
official-Out starter with a bench fix, a Questionable starter with a clean
alternative, a bye lookahead, bye starters with fixes, a week with no official
reports (UNVERIFIED), an Out starter with no cover (a HOLE); and moves for a
preseason draft-ranked producer drop, a re-drop, a kicker-for-kicker swap, a
producer drop by points and a hole fill. Plus four drop-guard contexts.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
UTC = timezone.utc
SEASON = 2031                      # not a real season: nothing can be mistaken for real data
SUN1 = datetime(2031, 9, 7, 17, 0, tzinfo=UTC)    # week 1 Sunday 13:00 ET (invented calendar)
SLOTS = {0: 1, 2: 2, 3: 1, 4: 2, 6: 1, 16: 1, 17: 1, 20: 7}


def P(pid, name, pos, team, slot):
    return {"id": pid, "name": name, "pos": pos, "team": team, "slot": slot, "pts": None}


BASE = [P(1001, "Quinn Arbor", "QB", "AAA", "QB"), P(1002, "Rory Birch", "RB", "BBB", "RB"),
        P(1003, "Reed Cedar", "RB", "CCC", "RB"), P(1007, "Will Grove", "WR", "EEE", "RB/WR"),
        P(1005, "Wes Elm", "WR", "AAA", "WR"), P(1006, "Walt Fir", "WR", "BBB", "WR"),
        P(1009, "Tad Ivy", "TE", "CCC", "TE"), P(1010, "Alpha D/ST", "DST", "AAA", "DST"),
        P(1011, "Kip Juniper", "K", "GGG", "K"), P(1004, "Rex Dunmore", "RB", "DDD", "BE"),
        P(1008, "Wade Hazel", "WR", "FFF", "BE"), P(1017, "Quentin Vale", "QB", "III", "BE")]
NEW = {1012: P(1012, "Drew Kemp", "WR", "HHH", "BE"), 1013: P(1013, "Lou Maple", "RB", "HHH", "BE"),
       1014: P(1014, "Kai North", "K", "DDD", "K"), 1015: P(1015, "Ted Oak", "TE", "HHH", "BE"),
       1016: P(1016, "Pat Quill", "WR", "EEE", "WR")}
# (scoring week, add id, drop id); processed on the Wednesday of that week.
MOVES = [(1, 1012, 1008), (2, 1013, 1012), (3, 1014, 1011), (4, 1016, 1006), (6, 1015, 1013)]
TEAMS = ["AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH", "III"]
WEEKS = 8
BYES = {6: ["CCC"]}


def who(pid):
    p = next((x for x in BASE if x["id"] == pid), None) or NEW[pid]
    return {"id": pid, "name": p["name"], "pos": p["pos"]}


def rosters() -> dict:
    cur = {p["id"]: dict(p) for p in BASE}
    out = {}
    for w in range(1, WEEKS + 1):
        for mw, a, d in MOVES:
            if mw == w:
                cur.pop(d)
                cur[a] = dict(NEW[a])      # Kai North takes the K slot, Pat Quill a WR slot
        out[w] = [dict(p) for p in cur.values()]
    return out


def kick(w, day=0, hour=17, minute=0):
    return (SUN1 + timedelta(weeks=w - 1, days=day)).replace(hour=hour, minute=minute)


def build() -> dict:
    ro = rosters()
    weeks = {}
    points = {}
    # League points: fillers so ranks are meaningful (RB/WR 40 deep, QB/TE 15).
    fid = 5000
    for pos, n, top in (("QB", 15, 22.0), ("RB", 40, 16.0), ("WR", 40, 15.0), ("TE", 15, 10.0)):
        for i in range(n):
            points[str(fid)] = {"name": f"Filler {pos}{i + 1}", "pos": pos,
                                "weeks": {str(w): round(top - i * (top / (n + 2)), 1) for w in range(1, WEEKS + 1)}}
            fid += 1
    per_week = {1001: 20.0, 1002: 18.0, 1003: 12.0, 1007: 9.0, 1005: 11.0, 1006: 16.0, 1009: 8.0, 1010: 7.0,
                1011: 8.0, 1004: 6.0, 1008: 4.0, 1017: 5.0, 1012: 0.5, 1013: 0.5, 1014: 7.0, 1015: 3.0, 1016: 6.0}
    for pid, v in per_week.items():
        p = who(pid)
        team = next((x["team"] for x in BASE if x["id"] == pid), None) or NEW[pid]["team"]
        points[str(pid)] = {"name": p["name"], "pos": p["pos"], "nfl": team,
                            "weeks": {str(w): v for w in range(1, WEEKS + 1)}}
    for w in range(1, WEEKS + 1):
        roster = ro[w]
        moved = {x for mw, a, d in MOVES if mw == w for x in (a, d)}
        ids = {p["id"] for p in roster} | moved
        status = {pid: {"status": "not_listed", "practice": {}} for pid in ids if pid != 1010}
        kickoffs = {t: kick(w).strftime("%Y-%m-%dT%H:%M:%SZ") for t in TEAMS if t not in BYES.get(w, [])}
        wk = {"roster": roster, "kickoffs": kickoffs, "official": status}
        if w == 2:
            # Thursday-only week: AAA plays Thursday night; the run is 3 h before it.
            thu = kick(w, day=-3, hour=0, minute=15) + timedelta(days=1)      # Thu 20:15 ET
            kickoffs["AAA"] = thu.strftime("%Y-%m-%dT%H:%M:%SZ")
            wk["phase"] = "thu"
            wk["now"] = (thu - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
            for pid in status:
                team = next((p["team"] for p in roster if p["id"] == pid), None)
                if team and team != "AAA":
                    status[pid] = {"status": "practice_only", "practice": {"mon": "LP", "tue": "FP"}}
        if w == 3:
            status[1002] = {"status": "out", "practice": {"wed": "DNP", "thu": "DNP", "fri": "DNP"}}
        if w == 4:
            status[1003] = {"status": "questionable", "practice": {"wed": "LP", "thu": "LP", "fri": "LP"}}
        if w == 7:
            status = {}                    # no official report saved for this week
            wk["official"] = status
        if w == 8:
            status[1009] = {"status": "out", "practice": {"wed": "DNP"}}
            status[1015] = {"status": "doubtful", "practice": {"wed": "DNP"}}
        weeks[str(w)] = wk
    moves = [{"week": w, "type": "WAIVER", "processed": (kick(w, day=-4, hour=11)).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "add": who(a), "drop": who(d)} for w, a, d in MOVES]
    draft = [[1008, "WR", 20], [1006, "WR", 15], [1005, "WR", 30], [1002, "RB", 5], [1001, "QB", 40]]
    draft += [[5000 + 15 + 40 + i, "WR", 60 + i] for i in range(10)]
    out = {"_note": __doc__.split("\n\n")[0], "season": SEASON, "slots": SLOTS, "weeks": weeks,
           "byes": {str(w): BYES.get(w, []) for w in range(1, WEEKS + 4)}, "points": points,
           "opportunity": {}, "draft": draft, "moves": moves}
    out["drop"] = drop_contexts(ro, points)
    return out


def drop_contexts(ro: dict, points: dict) -> dict:
    """Drop-guard contexts in the shape test_guards.drop_ctx reads."""
    elig = {"QB": [0, 7, 20, 21], "RB": [2, 3, 23, 7, 20, 21], "WR": [4, 3, 5, 23, 7, 20, 21],
            "TE": [6, 5, 23, 7, 20, 21], "DST": [16, 20, 21], "K": [17, 20, 21]}
    ids = {"QB": 0, "RB": 2, "RB/WR": 3, "WR": 4, "TE": 6, "DST": 16, "K": 17, "BE": 20}

    def rows(w):
        return [{"id": p["id"], "name": p["name"], "pos": p["pos"], "team": p["team"], "slot": ids[p["slot"]],
                 "eligible_slots": elig[p["pos"]], "locked": False, "espn_tag": None} for p in ro[w]]

    def pool(before):
        return {k: {"name": v["name"], "pos": v["pos"],
                    "value": sum(x for w, x in v["weeks"].items() if int(w) < before)} for k, v in points.items()}

    def drop(w, pid, tag=None):
        p = next(r for r in rows(w) if r["id"] == pid)
        return {**p, "espn_tag": tag}
    return {
        "producer_wk4": {"season": SEASON, "week": 4, "roster": rows(3), "byes": [],
                         "add": {"id": 1016, "name": "Pat Quill", "pos": "WR", "team": "EEE"},
                         "drop": drop(3, 1006), "points": pool(4), "opportunity": None},
        "ir_rb_for_dst_wk4": {"season": SEASON, "week": 4, "roster": rows(3), "byes": [],
                              "add": {"id": 1020, "name": "Beta D/ST", "pos": "DST", "team": "BBB"},
                              "drop": drop(3, 1002, "INJURY_RESERVE"), "points": pool(4), "opportunity": None},
        "k_swap_wk3": {"season": SEASON, "week": 3, "roster": rows(2), "byes": [],
                       "add": {"id": 1014, "name": "Kai North", "pos": "K", "team": "DDD"},
                       "drop": drop(2, 1011), "points": pool(3), "opportunity": None},
        "ir_k_swap_wk5": {"season": SEASON, "week": 5, "roster": rows(4), "byes": [],
                          "add": {"id": 1021, "name": "Kim Larch", "pos": "K", "team": "FFF"},
                          "drop": drop(4, 1014, "INJURY_RESERVE"), "points": pool(5), "opportunity": None},
    }


def main() -> None:
    path = HERE / "replay_synthetic.json"
    path.write_text(json.dumps(build(), separators=(",", ":"), sort_keys=True) + "\n")
    print(f"wrote {path}")
    write_board()


def make_board(seed: int = 2031) -> tuple[list[dict], dict]:
    """An INVENTED weekly ranking file in the ecr_*.csv shape (testdata/ecr_board_synthetic.csv)
    with the real shapes that matter: positional boards at their size limits (QB 26,
    RB 40, WR 60, TE 24), a FLX board that starts at 20 and ends at 95, players on the
    FLX board past their positional limit (with no positional row), tiers that are not
    monotone in rank in a few places, and same-position FLX/positional inversions.
    Returns (rows, {FLX-only name: position})."""
    import random
    rnd = random.Random(seed)
    rows, flx_pool = [], []

    def tier_of(rank, width):
        return rank // width + 1
    for pos, n, width, factor, first_flx in (("QB", 26, 5, None, None), ("RB", 40, 6, 1.45, 14),
                                              ("WR", 60, 7, 1.0, 6), ("TE", 24, 4, 3.4, 2)):
        tiers = [tier_of(r, width) for r in range(1, n + 1)]
        for k in (3, 11, 17):                     # out-of-order tiers: a worse rank in a better tier
            if k < n:
                tiers[k], tiers[k - 1] = tiers[k - 1], tiers[k]
        for r in range(1, n + 1):
            name = f"Synth {pos} {r:02d}"
            rows.append({"pos": pos, "rank_ecr": r, "name": name, "tier": tiers[r - 1]})
            if factor and r >= first_flx:
                flx_pool.append((r * factor + rnd.uniform(-1.5, 1.5), name))
    extra = {f"Deep RB {i}": "RB" for i in (41, 42, 43)} | {"Deep WR 61": "WR"}
    flx_pool.sort()
    order = [name for _, name in flx_pool[:72]]   # 72 + 4 = 76 board slots: ranks 20..95
    for at, name in zip((62, 64, 67, 70), extra):   # on FLX (ranks ~82-90), past the positional limit
        order.insert(at, name)
    for a, b in (("Synth RB 20", "Synth RB 22"), ("Synth WR 30", "Synth WR 33"), ("Synth TE 05", "Synth TE 07")):
        if a in order and b in order:             # same-position inversions on the FLX board
            i, j = order.index(a), order.index(b)
            order[i], order[j] = order[j], order[i]
    for i, name in enumerate(order):
        fr = 20 + i
        rows.append({"pos": "FLX", "rank_ecr": fr, "name": name, "tier": (fr - 20) // 8 + 1})
    return rows, {k: v for k, v in extra.items() if k in order}


def write_board() -> None:
    import csv
    rows, positions = make_board()
    with (HERE / "ecr_board_synthetic.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["pos", "rank_ecr", "name", "tier"])
        w.writeheader()
        w.writerows(rows)
    (HERE / "ecr_board_synthetic.positions.json").write_text(json.dumps(positions, indent=1, sort_keys=True) + "\n")
    print(f"wrote {HERE / 'ecr_board_synthetic.csv'} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
