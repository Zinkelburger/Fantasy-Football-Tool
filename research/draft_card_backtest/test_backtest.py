"""Tests for the gate backtest: the card port, its fast twin, the
cross-check against webapp/app.js, the rules mapping, the simulator
changes and the statistics.

  .venv-league-sim/bin/python -m unittest discover -s research/draft_card_backtest -p 'test_backtest.py'

The node cross-check test needs `node` on PATH (skipped otherwise).
"""
import json
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "engine" / "league-sim"))
sys.path.insert(0, str(HERE))

import card_port as cp                          # noqa: E402
from arms import ARMS, APP_GATE_IDS             # noqa: E402

S12 = {"teams": 12, "rounds": 16, "slot": 6,
       "starters": {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "K": 1, "DST": 1}, "flex": 1}
POS = ["RB", "WR", "RB", "WR", "QB", "TE", "WR", "RB"]


def board(n=240):
    return [{"name": f"P{i + 1:03d} {POS[i % 8]}", "pos": POS[i % 8], "team": f"T{(i * 7) % 32}",
             "price": float(i + 1), "priceSrc": "board" if i < 180 else "sleeper"} for i in range(n)]


def state_at(players, made, slot=6, take=None):
    """Picks in price order up to `made`; `take` overrides the position
    order of the slot's own picks: a list of names."""
    order = sorted(players, key=lambda p: p["price"])
    picks = [{"name": p["name"], "pos": p["pos"]} for p in order[:made]]
    mine = [x for k, x in enumerate(picks) if cp.snake_team(k + 1, 12) == slot]
    return picks, mine


def top(players, picks, mine, slot=6, **cfg):
    c = cp.cfg_of(**cfg)
    a = cp.card_top(players, picks, mine, dict(S12, slot=slot), c)
    taken = {x["name"] for x in picks} | {x["name"] for x in mine}
    b = cp.card_top_fast(cp.SeasonBoard(players), taken, mine, dict(S12, slot=slot), c, len(picks) + 1)
    assert a == b, (a, b, cfg)
    return a


def on_clock(slot, rnd):
    return (rnd - 1) * 12 + (slot if rnd % 2 == 1 else 13 - slot) - 1


class GateSemantics(unittest.TestCase):
    """Each gate as app.js implements it, on a synthetic board."""

    def test_plain_takes_cheapest(self):
        pl = board()
        picks, mine = state_at(pl, on_clock(6, 3))
        self.assertEqual(top(pl, picks, mine), sorted(
            (p for p in pl if p["name"] not in {x["name"] for x in picks}), key=lambda p: p["price"])[0]["name"])

    def test_te_gate_holds_a_reach_not_a_value(self):
        # regression for the reversed 2026-11-28 port (rules.py:396): the
        # gate holds back a TE whose price is LATER than this pick
        pl = board()
        n = on_clock(6, 6)                      # round 6, pick n+1
        picks, mine = state_at(pl, n)
        avail = sorted((p for p in pl if p["name"] not in {x["name"] for x in picks}), key=lambda p: p["price"])
        reach_te = dict(avail[0], pos="TE", price=n + 1 + 0.5, name="Reach TE")   # after pick n+1
        value_te = dict(avail[0], pos="TE", price=n + 1 - 0.5, name="Value TE")   # before it
        for te, held in ((reach_te, True), (value_te, False)):
            pl2 = [p for p in pl if p["name"] != avail[0]["name"]] + [te]
            got = top(pl2, picks, mine, te_gate=(5, 9))
            self.assertEqual(got != te["name"], held, te["name"])
            self.assertEqual(top(pl2, picks, mine), te["name"])     # off: board order

    def test_backup_gate(self):
        pl = board()
        picks, mine = state_at(pl, on_clock(6, 5))
        mine = mine + [{"name": "My QB", "pos": "QB"}]
        qb = {"name": "Cheap QB", "pos": "QB", "team": "T1", "price": 0.5, "priceSrc": "board"}
        pl2 = pl + [qb]
        self.assertEqual(top(pl2, picks, mine), "Cheap QB")
        self.assertNotEqual(top(pl2, picks, mine, backup_qb="never"), "Cheap QB")
        self.assertNotEqual(top(pl2, picks, mine, backup_qb="open"), "Cheap QB")   # slots still open
        self.assertEqual(top(pl2, picks, mine, backup_te="never"), "Cheap QB")    # the TE switch only

    def test_qb_floor_and_deadline(self):
        pl = board()
        picks, mine = state_at(pl, on_clock(6, 2))
        qb = {"name": "Cheap QB", "pos": "QB", "team": "T1", "price": 0.5, "priceSrc": "board"}
        self.assertNotEqual(top(pl + [qb], picks, mine, qb_floor=4), "Cheap QB")
        self.assertEqual(top(pl + [qb], picks, mine, qb_floor=2), "Cheap QB")
        # deadline: round 7 with no QB -> the first QB on the board goes first
        pl = [p for p in board() if p["pos"] != "QB"] + [
            {"name": "Late QB", "pos": "QB", "team": "T2", "price": 300.0, "priceSrc": "board"}]
        picks, mine = state_at(pl, on_clock(6, 7))
        self.assertEqual(top(pl, picks, mine, deadline=6), "Late QB")
        self.assertNotEqual(top(pl, picks, mine, deadline=8), "Late QB")

    def test_fill_forces_kdst_last(self):
        pl = board()
        made = on_clock(6, 15)
        picks, _ = state_at(pl, made)
        # every field slot filled: QB, TE and 12 RB/WR of the slot's picks
        mine = [{"name": f"m{k}", "pos": pos} for k, pos in enumerate(["QB", "TE"] + ["RB", "WR"] * 6)]
        picks = picks[:made - 14] + mine
        self.assertEqual(top(pl, picks, mine, fill=True), "D/ST")
        self.assertNotIn(top(pl, picks, mine), ("D/ST", "Kicker"))
        self.assertNotIn(top(pl, picks, mine, fill=True, tail=()), ("D/ST", "Kicker"))
        # last pick with the D/ST in: the kicker
        made2 = on_clock(6, 16)
        mine2 = mine + [{"name": "X D/ST", "pos": "DST"}]
        picks2 = [{"name": f"o{k}", "pos": "WR"} for k in range(made2 - 15)] + mine2
        self.assertEqual(top(pl, picks2, mine2, fill=True), "Kicker")
        # a field slot still open at the end goes before K/D-ST
        mine3 = [m for m in mine if m["pos"] != "TE"] + [{"name": "extra", "pos": "RB"}]
        self.assertEqual(top(pl, picks[:-14] + mine3, mine3, fill=True, tail=("DST", "K"))[-2:], "TE")

    def test_forced_slot_with_nobody_left_says_any(self):
        # app.js: a forced open slot with nobody on the board -> "Any <pos>"
        pl = [p for p in board() if p["pos"] != "TE"]
        made = on_clock(6, 16)
        mine = [{"name": f"m{k}", "pos": pos} for k, pos in
                enumerate(["QB", "K", "DST"] + ["RB", "WR"] * 6 + ["RB"])]
        picks = [{"name": f"o{k}", "pos": "WR"} for k in range(made - len(mine))] + mine
        self.assertEqual(top(pl, picks, mine, fill=True), "Any TE")
        self.assertNotEqual(top(pl, picks, mine), "Any TE")       # not forced: board order

    def test_unranked_relaxes_when_board_runs_dry(self):
        pl = [dict(p, priceSrc="sleeper") for p in board()]
        picks, mine = state_at(pl, on_clock(6, 3))
        first = sorted((p for p in pl if p["name"] not in {x["name"] for x in picks}), key=lambda p: p["price"])[0]
        self.assertEqual(top(pl, picks, mine, unranked=True), first["name"])

    def test_caps(self):
        pl = board()
        picks, mine = state_at(pl, on_clock(6, 9))
        mine = [m for m in mine if m["pos"] != "TE"] + [{"name": "TE a", "pos": "TE"}, {"name": "TE b", "pos": "TE"}]
        te = {"name": "Cheap TE", "pos": "TE", "team": "T1", "price": 0.5, "priceSrc": "board"}
        self.assertEqual(top(pl + [te], picks, mine), "Cheap TE")
        self.assertNotEqual(top(pl + [te], picks, mine, caps=True), "Cheap TE")


class PortTwins(unittest.TestCase):
    def test_fast_equals_port_on_simulated_states(self):
        from simfl.config import OWNER_LEAGUE as LG
        from simfl.draft import run_draft
        from simfl.models import Team
        from simfl.montecarlo import get_pool
        from rooms import make_bot
        rng0 = random.Random(5)
        card_arms = [a for a, (k, _) in ARMS.items() if k == "card"]
        n = 0
        for year in (2016, 2023):
            pool, _ = get_pool(year, with_dst=True)
            for arm in rng0.sample(card_arms, 8):
                hero = cp.CardHero(ARMS[arm][1])
                hero.trace = []
                bots = [make_bot("family") for _ in range(12)]
                seat = rng0.randrange(12)
                bots[seat] = hero
                for b in bots:
                    b.bind_year(year)
                teams = [Team(idx=k, name=str(k), strategy=s) for k, s in enumerate(bots)]
                run_draft(pool, teams, LG, random.Random(rng0.randrange(1 << 30)))
                for tr in hero.trace:
                    self.assertEqual(tr["top"], tr["fast"], (arm, year, len(tr["picks"])))
                    n += 1
        self.assertGreater(n, 200)


class RulesMapping(unittest.TestCase):
    def setUp(self):
        self.base = json.loads((REPO / "data" / "draft_rules.json").read_text())

    def test_every_app_arm_maps_to_current_switches(self):
        ids = {r["id"] for r in self.base["rules"]}
        missing = APP_GATE_IDS - ids
        self.assertFalse(missing, f"data/draft_rules.json lost switches the backtest tests: {missing}")
        import xcheck
        for arm, (kind, cfg) in ARMS.items():
            if kind != "card" or not cp.app_expressible(cfg):
                continue
            rules = cp.to_rules(self.base, cfg)
            back, why = xcheck.cfg_from_rules(rules)
            self.assertIsNone(why, arm)
            self.assertEqual(back, cfg, arm)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class AgainstTheApp(unittest.TestCase):
    def test_port_matches_app_js(self):
        import xcheck
        states = (xcheck.random_states(40, seed=3) + [s for s in xcheck.replay_states() if s["year"] == 2022][::4]
                  + xcheck.exhausted_states(years=(2022,)))
        bds = xcheck.boards(sorted({s["year"] for s in states}))
        base = json.loads((REPO / "data" / "draft_rules.json").read_text())
        rules, py = {}, {}
        for arm, (kind, cfg) in ARMS.items():
            if kind == "card" and cp.app_expressible(cfg):
                rules[arm] = cp.to_rules(base, cfg)
                py[arm] = [cp.card_top(bds[s["year"]], s["picks"], s["mine"], dict(xcheck.SETTINGS, slot=s["slot"]), cfg)
                           for s in states]
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "cases.json"
            f.write_text(json.dumps({"settings": xcheck.SETTINGS, "boards": {str(y): b for y, b in bds.items()},
                                     "states": states, "rules": rules}))
            js = json.loads(subprocess.check_output(["node", str(HERE / "xcheck_js.cjs"), str(f)], text=True))
        self.assertEqual(js["errors"], {})
        for arm in rules:
            bad = [k for k, (a, b) in enumerate(zip(py[arm], js["tops"][arm])) if a != b]
            self.assertEqual(bad, [], f"{arm}: port and app.js disagree on {len(bad)} states")


class Simulator(unittest.TestCase):
    def test_owner_league_has_dst_and_16_rounds(self):
        from simfl.config import DEFAULT_LEAGUE, OWNER_LEAGUE
        from simfl.montecarlo import get_pool
        self.assertEqual(OWNER_LEAGUE.rounds, 16)
        self.assertEqual(DEFAULT_LEAGUE.rounds, 15)
        league = json.loads((REPO / "data" / "draft_league.json").read_text()) \
            if (REPO / "data" / "draft_league.json").exists() else None
        if league:
            self.assertEqual(league["rounds"], OWNER_LEAGUE.rounds)
            self.assertEqual(league["teams"], OWNER_LEAGUE.n_teams)
            st = dict(league["starters"])
            st["FLEX"] = st.pop("RB/WR")
            self.assertEqual(st, OWNER_LEAGUE.starters)
        pool, _ = get_pool(2018, with_dst=True)
        self.assertEqual(sum(p.pos == "DST" for p in pool), 32)
        plain, _ = get_pool(2018)
        self.assertEqual(sum(p.pos == "DST" for p in plain), 0)

    def test_play_season_is_run_season_split(self):
        from simfl.config import OWNER_LEAGUE as LG
        from simfl.draft import run_draft
        from simfl.models import Team
        from simfl.montecarlo import get_pool
        from simfl.season import play_season, run_season
        from simfl.strategies import make
        pool, table = get_pool(2019, with_dst=True)
        mk = lambda: [make("family") for _ in range(12)]
        a = run_season(pool, mk(), LG, table, random.Random(9))
        s = mk()
        teams = [Team(idx=k, name=f"{x.label} (seat {k + 1})", strategy=x) for k, x in enumerate(s)]
        rng = random.Random(9)
        run_draft(pool, teams, LG, rng)
        b = play_season(pool, teams, LG, table, rng)
        self.assertEqual([t.all_play_wins for t in a.teams], [t.all_play_wins for t in b.teams])
        self.assertEqual(a.champion.idx, b.champion.idx)
        self.assertTrue(all(sum(p.pos == "DST" for p in t.roster) <= 1 for t in a.teams))

    def test_empty_slots_filled_before_week_one(self):
        # a plain board-order team drafts no K or D/ST; with the corrected
        # simulator it adds both from free agency before week 1, and the
        # old behaviour (no fill) stays reproducible behind the option
        from simfl.config import OWNER_LEAGUE, OWNER_LEAGUE_NO_PREFILL
        from simfl.draft import run_draft
        from simfl.models import Team
        from simfl.montecarlo import get_pool
        from simfl.season import play_season
        from rooms import make_bot
        pool, table = get_pool(2019, with_dst=True)
        res = {}
        for lg in (OWNER_LEAGUE, OWNER_LEAGUE_NO_PREFILL):
            bots = [make_bot("sharp") for _ in range(11)] + [cp.CardHero(ARMS["plain"][1])]
            for b in bots:
                b.bind_year(2019)
            teams = [Team(idx=k, name=str(k), strategy=s) for k, s in enumerate(bots)]
            rng = random.Random(4)
            run_draft(pool, teams, lg, rng)
            self.assertEqual(sum(p.pos in ("K", "DST") for p in teams[11].roster), 0)
            r = play_season(pool, teams, lg, table, rng)
            res[lg.fill_holes_before_week1] = [(t.idx, a.pos) for w, t, a, d in r.transactions if w == 0]
        self.assertIn((11, "K"), res[True])
        self.assertIn((11, "DST"), res[True])
        self.assertEqual(res[False], [])

    def test_deterministic_rooms_do_not_touch_the_rng_in_the_draft(self):
        from simfl.config import OWNER_LEAGUE as LG
        from simfl.draft import run_draft
        from simfl.models import Team
        from simfl.montecarlo import get_pool
        from rooms import make_bot, DETERMINISTIC
        for room in sorted(DETERMINISTIC):
            year = 2025 if room != "sharp" else 2017
            pool, _ = get_pool(year, with_dst=True)
            bots = [make_bot(room) for _ in range(11)] + [cp.CardHero(ARMS["all"][1])]
            for b in bots:
                b.bind_year(year)
            teams = [Team(idx=k, name=str(k), strategy=s) for k, s in enumerate(bots)]
            rng = random.Random(1)
            before = rng.getstate()
            run_draft(pool, teams, LG, rng)
            self.assertEqual(rng.getstate(), before, room)

    def test_pool_is_deterministic(self):
        from simfl.pool import build_pool
        from simfl.config import DEFAULT_SCORING
        a = build_pool(2021, DEFAULT_SCORING)
        b = build_pool(2021, DEFAULT_SCORING)
        self.assertEqual([(p.pid, p.prior_ppg) for p in a], [(p.pid, p.prior_ppg) for p in b])

    def test_room_orders_cover_the_league_draft(self):
        from rooms import source_rank
        r = source_rank("league", 2023)
        self.assertGreaterEqual(sum(1 for v in r.values() if v <= 192), 185)   # nearly all 192 picks mapped


class Statistics(unittest.TestCase):
    def test_t_interval_and_sign_flip(self):
        import analyze
        m, lo, hi = analyze.t_interval([1, 2, 3, 4])
        self.assertAlmostEqual(m, 2.5)
        self.assertAlmostEqual(hi - m, 3.182446 * (1.2909944487358056 / 2), places=5)
        self.assertEqual(analyze.sign_flip_p([1.0] * 6), 2 / 64)
        self.assertEqual(analyze.sign_flip_p([1, -1, 1, -1]), 1.0)

    def test_verdict_rule(self):
        import analyze
        c = lambda m, lo, hi: {"mean": m, "lo": lo, "hi": hi}
        rooms = {"family": c(5, 1, 9), "sharp": c(2, -3, 7), "league": c(1, -8, 10)}
        zero = {r: c(0, -5, 5) for r in rooms}
        self.assertEqual(analyze.verdict(rooms, rooms, zero, "strategy"), "ship (evidence)")
        self.assertEqual(analyze.verdict(zero, zero, zero, "strategy"), "cannot tell (off)")
        self.assertEqual(analyze.verdict(zero, zero, zero, "safety"), "ship (safety)")
        bad = dict(rooms, sharp=c(-6, -10, -1))
        self.assertEqual(analyze.verdict(bad, zero, zero, "strategy"), "do not ship")
        self.assertTrue(analyze.verdict(bad, zero, zero, "legality").startswith("costs points"))
        # rule 5: interaction wholly negative against a positive primary
        self.assertEqual(analyze.verdict(rooms, dict(zero, family=c(-4, -7, -1)), zero, "strategy"),
                         "cannot tell (off)")
        # rule 6: titles wholly negative
        self.assertEqual(analyze.verdict(rooms, rooms, dict(zero, league=c(-2, -3, -1)), "strategy"),
                         "cannot tell (off)")


class DataCache(unittest.TestCase):
    """simfl/data.py never downloads implicitly, never reads a partial
    season as a season, and stamps what it fetches. Offline: a temp cache,
    a fake nflreadpy, and a network call that fails the test."""

    def setUp(self):
        import types
        import polars as pl
        import simfl.data as D
        from simfl.scoring import STAT_COLS
        self.D, self.pl = D, pl
        self.tmp = tempfile.TemporaryDirectory()
        self.old = (D.DATA_DIR, D._get, sys.modules.get("nflreadpy"))
        D.DATA_DIR = Path(self.tmp.name)
        (D.DATA_DIR / "market").mkdir()

        def no_net(*a, **k):
            raise AssertionError("network call")
        D._get = no_net
        self.final_weeks = 18
        test = self

        def schedules(years):
            rows = []
            for w in range(1, 19):
                for g, (h, a) in enumerate((("AAA", "BBB"), ("CCC", "DDD"))):
                    done = w <= test.final_weeks
                    rows.append({"season": years[0], "game_type": "REG", "week": w, "home_team": h,
                                 "away_team": a, "result": 3.0 if done else None,
                                 "home_score": 20.0 if done else None})
            return pl.DataFrame(rows)

        def player_stats(years):
            rows = []
            for w in range(1, test.final_weeks + 1):
                for t in ("AAA", "BBB", "CCC", "DDD"):
                    r = {"player_id": f"p{t}", "player_display_name": f"Player {t}", "position": "WR",
                         "team": t, "season": years[0], "week": w, "season_type": "REG",
                         "carries": 0, "targets": 5, "attempts": 0}
                    r.update({c: 0 for c in STAT_COLS})
                    r["receiving_yards"] = 50
                    rows.append(r)
            return pl.DataFrame(rows)
        self.fake = types.SimpleNamespace(load_schedules=schedules, load_player_stats=player_stats,
                                          calls=0)
        sys.modules["nflreadpy"] = self.fake

    def tearDown(self):
        self.D.DATA_DIR, self.D._get = self.old[0], self.old[1]
        if self.old[2] is None:
            sys.modules.pop("nflreadpy", None)
        else:
            sys.modules["nflreadpy"] = self.old[2]
        self.tmp.cleanup()

    def test_missing_season_names_file_and_command(self):
        from simfl.config import DEFAULT_SCORING
        sys.modules["nflreadpy"] = None                   # importing it would fail loudly
        with self.assertRaises(self.D.MissingData) as cm:
            self.D.load_weekly(2031, DEFAULT_SCORING)
        msg = str(cm.exception)
        self.assertIn("weekly_2031.parquet", msg)
        self.assertIn("simfl fetch --season 2031", msg)
        for call in (lambda: self.D.load_adp(2031), lambda: self.D.load_adp(2031, "ppr"),
                     lambda: self.D.load_schedule_byes(2031), lambda: self.D.load_rookie_years()):
            with self.assertRaises(self.D.MissingData):
                call()
        self.assertEqual(list(self.D.DATA_DIR.glob("*.parquet")) + list(self.D.DATA_DIR.glob("*.json")), [])

    def test_partial_season_is_never_read_as_a_season(self):
        from simfl.config import DEFAULT_SCORING
        self.final_weeks = 11                             # a November fetch
        with self.assertRaises(self.D.IncompleteSeason):
            self.D.load_weekly(2031, DEFAULT_SCORING, fetch=True)
        part = self.D.DATA_DIR / "weekly_2031.partial.parquet"
        self.assertTrue(part.exists())
        self.assertFalse((self.D.DATA_DIR / "weekly_2031.parquet").exists())
        meta = self.D.read_meta(part)
        self.assertFalse(meta["complete"])
        self.assertEqual(meta["last_week_played"], 11)
        self.assertIn("retrieved_utc", meta)
        with self.assertRaises(self.D.IncompleteSeason):
            self.D.load_weekly(2031, DEFAULT_SCORING)     # later runs refuse it
        df = self.D.load_weekly(2031, DEFAULT_SCORING, allow_partial=True)
        self.assertEqual(df["week"].max(), 11)
        self.assertEqual([r["named_partial"] for r in self.D.audit_cache()], [True])

    def test_complete_season_is_stamped_and_read(self):
        from simfl.config import DEFAULT_SCORING
        self.D.load_weekly(2031, DEFAULT_SCORING, fetch=True)
        full = self.D.DATA_DIR / "weekly_2031.parquet"
        meta = self.D.read_meta(full)
        self.assertTrue(meta["complete"])
        self.assertEqual(meta["expected_weeks"], 18)
        self.assertIn("retrieved_utc", meta)
        sys.modules["nflreadpy"] = None                   # reading needs no network
        self.assertEqual(self.D.load_weekly(2031, DEFAULT_SCORING)["week"].max(), 18)
        # a full-named file whose sidecar says incomplete is refused
        meta["complete"] = False
        (self.D.DATA_DIR / "weekly_2031.parquet.meta.json").write_text(json.dumps(meta))
        with self.assertRaises(self.D.IncompleteSeason):
            self.D.load_weekly(2031, DEFAULT_SCORING)

    def test_fetch_all_skips_what_is_cached(self):
        from simfl.config import DEFAULT_SCORING
        for name in ("adp_2031.json", "byes_2031.json", "rookie_years.json"):
            (self.D.DATA_DIR / name).write_text("{}")
        for y in (2030, 2031):
            self.D.load_weekly(y, DEFAULT_SCORING, fetch=True)
        sys.modules["nflreadpy"] = None
        self.D.fetch_all([2031], DEFAULT_SCORING)          # nothing missing: no download


if __name__ == "__main__":
    unittest.main()
