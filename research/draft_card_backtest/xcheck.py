"""Cross-check the Python card port against the real webapp/app.js.

States: random on-the-clock states from simulated drafts (heroes under
random gate configurations, random rooms and seasons) plus every pick of
the league's six real drafts (2020-2025, replayed onto that season's
board). For each state and each app-expressible gate configuration in
arms.py, the top recommendation from
  - card_port.card_top        (the line-for-line port),
  - card_port.card_top_fast   (the twin the simulation drafts with),
  - app.decisionCard() under node (xcheck_js.cjs),
must be identical. The app's rules object for each configuration is
data/draft_rules.json with every term and gate off except the ones the
configuration names (card_port.to_rules); a missing rule id is drift.

Also checks the rules file as it stands today: if every enabled gate in
it is one the port knows, the port under that configuration must agree
with the app under the file itself.

  .venv-league-sim/bin/python research/draft_card_backtest/xcheck.py [--random 2000]

Writes out/xcheck_report.json; exit status 1 on any mismatch.
"""
import argparse
import hashlib
import json
import random
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "engine" / "league-sim"))
sys.path.insert(0, str(HERE))

import card_port as cp                                   # noqa: E402
from arms import ARMS, APP_GATE_IDS                      # noqa: E402

RULES_FILE = REPO / "data" / "draft_rules.json"
APP = REPO / "webapp" / "app.js"
SETTINGS = {"teams": 12, "rounds": 16, "scoring": "STD",
            "starters": {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "K": 1, "DST": 1}, "flex": 1}
KNOWN_GATES = set(APP_GATE_IDS)


def boards(years):
    from simfl.montecarlo import get_pool
    out = {}
    for y in years:
        pool, _ = get_pool(y, with_dst=True)
        _, rows = cp.board_rows(pool, y)
        out[y] = [{k: r[k] for k in ("name", "pos", "team", "price", "priceSrc")} for r in rows]
    return out


def random_states(n, seed=11):
    """On-the-clock states visited by traced heroes in simulated drafts."""
    from simfl.config import OWNER_LEAGUE as LG
    from simfl.draft import run_draft
    from simfl.models import Team
    from rooms import make_bot, ROOM_YEARS
    rng0 = random.Random(seed)
    card_arms = [a for a, (k, _) in ARMS.items() if k == "card"]
    states = []
    while len(states) < n:
        room = rng0.choice(["family", "family", "sharp", "league", "espn", "sleeper"])
        year = rng0.choice(ROOM_YEARS[room])
        arm = rng0.choice(card_arms)
        hero = cp.CardHero(ARMS[arm][1])
        hero.trace = []
        seat = rng0.randrange(12)
        strats = [make_bot(room) for _ in range(12)]
        strats[seat] = hero
        for s in strats:
            s.bind_year(year)
        teams = [Team(idx=k, name=str(k), strategy=s) for k, s in enumerate(strats)]
        from simfl.montecarlo import get_pool
        pool, _ = get_pool(year, with_dst=True)
        run_draft(pool, teams, LG, random.Random(rng0.randrange(1 << 30)))
        for tr in rng0.sample(hero.trace, 5):
            states.append({"year": year, "slot": tr["slot"], "picks": tr["picks"], "mine": tr["mine"],
                           "src": f"sim:{room}:{arm}"})
    return states[:n]


def replay_states():
    """Every pick of the six real league drafts, on that season's board."""
    import polars as pl
    from simfl.data import norm_name
    from simfl.montecarlo import get_pool
    from rooms import NICK
    picks = pl.read_parquet(REPO / "engine" / "league-sim" / "data" / "espn" / "picks.parquet")
    states = []
    for year in range(2020, 2026):
        pool, _ = get_pool(year, with_dst=True)
        idx = {}
        for p in pool:
            idx.setdefault((norm_name(p.name), p.pos), p)
        dst = {p.team: p for p in pool if p.pos == "DST"}
        seq = []
        for r in picks.filter(pl.col("year") == year).sort("overall").iter_rows(named=True):
            if r["pos"] == "DST":
                p = dst.get(NICK.get(r["player"].replace(" D/ST", "").strip(), ""))
            else:
                p = idx.get((norm_name(r["player"]), r["pos"]))
            seq.append({"name": cp.label(p) if p else r["player"], "pos": r["pos"]})
        for n in range(len(seq)):
            slot = cp.snake_team(n + 1, 12)
            mine = [x for k, x in enumerate(seq[:n]) if cp.snake_team(k + 1, 12) == slot]
            states.append({"year": year, "slot": slot, "picks": seq[:n], "mine": mine,
                           "src": f"replay:{year}"})
    return states


def exhausted_states(years=(2016, 2022, 2025)):
    """Forced open slot with nobody left on the board (app.js 'Any <pos>'):
    the slot's last pick, every board player at the open position already
    taken by others, and for QB/TE a roster that lacks only that starter."""
    from simfl.montecarlo import get_pool
    states = []
    for year in years:
        pool, _ = get_pool(year, with_dst=True)
        _, rows = cp.board_rows(pool, year)
        for slot in (1, 7, 12):
            made = max(n for n in range(1, 193) if cp.snake_team(n, 12) == slot) - 1
            for pos in ("TE", "QB"):          # RB/WR pools are larger than a draft
                gone = [r for r in rows if r["pos"] == pos]
                rest = [r for r in rows if r["pos"] not in (pos, "QB", "TE")]
                mine_pos = [p for p in ("QB", "TE") if p != pos] + ["K", "DST"] + ["RB", "WR"] * 6 + ["RB"]
                pick_rows = [r for r in rest if r["pos"] in ("RB", "WR")]
                mine = []
                for k, mp in enumerate(mine_pos):
                    if mp in ("RB", "WR"):
                        r = next(x for x in pick_rows if x["pos"] == mp and x["name"] not in {m["name"] for m in mine})
                        mine.append({"name": r["name"], "pos": mp})
                    else:
                        mine.append({"name": f"my {mp} {k}", "pos": mp})
                others = [{"name": r["name"], "pos": r["pos"]} for r in gone]
                filler = made - len(mine) - len(others)
                if filler < 0:
                    continue          # more players at the position than picks
                others += [{"name": f"filler {k}", "pos": "RB"} for k in range(filler)]
                states.append({"year": year, "slot": slot, "picks": others + mine, "mine": mine,
                               "src": f"exhausted:{year}:{pos}"})
    return states


def cfg_from_rules(rules):
    """The port's cfg for a rules file, or (None, reason)."""
    by = {r["id"]: r for r in rules.get("rules", [])}
    on = {rid for rid, r in by.items() if r.get("enabled") and r.get("kind") in ("gate", "term")}
    unknown = on - KNOWN_GATES
    if unknown:
        return None, f"enabled rules the port does not model: {sorted(unknown)}"
    p = lambda rid: by[rid].get("params", {}) if rid in by else {}
    kw = {}
    if "fill_starting_slots" in on:
        kw.update(fill=True, tail=tuple(p("fill_starting_slots").get("tail", ["DST", "K"])))
    for rid, key in (("no_backup_qb_first", "backup_qb"), ("no_backup_te_first", "backup_te")):
        if rid in on:
            kw[key] = "open" if p(rid).get("whileSlotOpen", False) is True else "never"
    if "no_qb_before_round" in on:
        kw["qb_floor"] = p("no_qb_before_round").get("round", 4)
    if "qb_by_round" in on:
        kw["deadline"] = p("qb_by_round").get("round", 6)
    if "te_by_round" in on:
        kw["te_deadline"] = p("te_by_round").get("round", 10)
    if "te_rounds_held_before_price" in on:
        kw["te_gate"] = tuple(p("te_rounds_held_before_price").get("rounds", [5, 9]))
    if "roster_caps" in on:
        if p("roster_caps").get("caps", cp.APP_CAPS) != cp.APP_CAPS:
            return None, "roster_caps differ from QB2 RB6 WR6 TE2"
        kw["caps"] = True
    if "unranked_not_first" in on:
        kw["unranked"] = True
    card = rules.get("card", {})
    if card.get("slate", cp.SLATE) != cp.SLATE:
        return None, f"card.slate {card.get('slate')} differs from the port's {cp.SLATE}"
    if card.get("openSlotPositions", list(cp.OPEN_SLOT_POSITIONS)) != list(cp.OPEN_SLOT_POSITIONS):
        return None, "card.openSlotPositions differs from the port's"
    if card.get("unpricedAt", cp.UNPRICED) != cp.UNPRICED:
        return None, "card.unpricedAt differs from the port's"
    return cp.cfg_of(**kw), None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--random", type=int, default=2000)
    ap.add_argument("--no-replay", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    base = json.loads(RULES_FILE.read_text())
    states = (random_states(a.random) + ([] if a.no_replay else replay_states())
              + exhausted_states())
    years = sorted({s["year"] for s in states})
    bds = boards(years)
    cfgs, drift = {}, {}
    for arm, (kind, cfg) in ARMS.items():
        if kind != "card" or not cp.app_expressible(cfg):
            continue
        try:
            cfgs[arm] = (cfg, cp.to_rules(base, cfg))
        except KeyError as e:
            drift[arm] = f"rule id {e} not in data/draft_rules.json"
    file_cfg, file_why = cfg_from_rules(base)
    if file_cfg is not None:
        cfgs["<rules file as is>"] = (file_cfg, base)
    py = {}
    fast_bad = 0
    for name, (cfg, _) in cfgs.items():
        tops = []
        for st in states:
            board = bds[st["year"]]
            top = cp.card_top(board, st["picks"], st["mine"], dict(SETTINGS, slot=st["slot"]), cfg)
            sb = _season_board(st["year"], board)
            taken = {x["name"] for x in st["picks"]} | {x["name"] for x in st["mine"]}
            fast = cp.card_top_fast(sb, taken, st["mine"], dict(SETTINGS, slot=st["slot"]), cfg,
                                    len(st["picks"]) + 1)
            fast_bad += fast != top
            tops.append(top)
        py[name] = tops
    case_file = HERE / "out" / "xcheck_cases.json"
    case_file.parent.mkdir(exist_ok=True)
    case_file.write_text(json.dumps({"settings": SETTINGS, "boards": {str(y): b for y, b in bds.items()},
                                     "states": states, "rules": {k: v[1] for k, v in cfgs.items()}}))
    js = json.loads(subprocess.check_output(["node", str(HERE / "xcheck_js.cjs"), str(case_file)],
                                            text=True))
    case_file.unlink()                   # large and regenerable
    per_cfg, examples = {}, []
    for name in cfgs:
        mism = [k for k, (x, y) in enumerate(zip(py[name], js["tops"][name])) if x != y]
        per_cfg[name] = len(mism)
        for k in mism[:3]:
            examples.append({"cfg": name, "src": states[k]["src"], "pick": len(states[k]["picks"]) + 1,
                             "slot": states[k]["slot"], "port": py[name][k], "app": js["tops"][name][k]})
    app_sha = hashlib.sha256(APP.read_bytes()).hexdigest()[:16]
    rules_sha = hashlib.sha256(RULES_FILE.read_bytes()).hexdigest()[:16]
    rep = {"app_js_sha256_16": app_sha, "rules_sha256_16": rules_sha, "rules_version": base.get("version"),
           "states": len(states), "random_states": sum(s["src"].startswith("sim") for s in states),
           "replayed_states": sum(s["src"].startswith("replay") for s in states),
           "exhausted_states": sum(s["src"].startswith("exhausted") for s in states),
           "any_pos_tops": {k: sum(1 for t in v if t and t.startswith("Any ")) for k, v in py.items()
                            if any(t and t.startswith("Any ") for t in v)},
           "configurations": len(cfgs), "comparisons": len(states) * len(cfgs),
           "mismatches_by_cfg": per_cfg, "total_mismatches": sum(per_cfg.values()),
           "fast_vs_port_mismatches": fast_bad, "examples": examples, "js_errors": js["errors"],
           "drift_missing_rule_ids": drift, "rules_file_as_is": "checked" if file_cfg else file_why,
           "seconds": round(time.time() - t0)}
    (HERE / "out" / "xcheck_report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps({k: v for k, v in rep.items() if k != "mismatches_by_cfg"}, indent=1))
    ok = rep["total_mismatches"] == 0 and fast_bad == 0 and not js["errors"]
    sys.exit(0 if ok else 1)


_SB = {}


def _season_board(year, board):
    if year not in _SB:
        _SB[year] = cp.SeasonBoard(board)
    return _SB[year]


if __name__ == "__main__":
    main()
