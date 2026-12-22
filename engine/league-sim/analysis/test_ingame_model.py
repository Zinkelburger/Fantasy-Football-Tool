"""site/live.js against the Python model it was fitted with, and its edge cases.

    python -m unittest engine/league-sim/analysis/test_ingame_model.py
"""
import json
import math
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import ingame_model as M                                    # noqa: E402

PARAMS = json.loads(M.OUT.read_text())
JS = ROOT / "site" / "live.js"
HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const box = { console, setInterval, clearInterval, location: { hostname: "" }, Copy: {},
  Provider: { FLEX: { FLEX: ["RB","WR","TE"], WRRB_FLEX: ["RB","WR"] } } };
vm.createContext(box);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8") + "\nthis.Live = Live;", box);
const Live = box.Live, m = Live._model;
const params = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
m.setParams(params);
const inp = JSON.parse(fs.readFileSync(0, "utf8"));
const out = (new Function("Live", "m", "params", "inp", inp.code))(Live, m, params, inp);
console.log(JSON.stringify(out));
"""


def js(code, **inp):
    r = subprocess.run(["node", "-e", HARNESS.replace("process.argv[2]", "process.argv[1]").replace("process.argv[3]", "process.argv[2]"),
                        str(JS), str(M.OUT)], input=json.dumps(dict(inp, code=code)), capture_output=True, text=True)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def player(pos, team, game, sec, proj, scored=0.0, opp=0, lead=0, fmt="stdw", **kw):
    return dict(dict(name=f"{pos} {team}", pos=pos, team=team, gameId=game, secLeft=sec, ot=0, started=sec < 3600,
                     scored=scored, oppPts=opp, lead=lead, proj=proj, playable=True, fmt=fmt, game=None), **kw)


MINE = [player("QB", "A", "g1", 1800, 17, 9), player("WR", "A", "g1", 1800, 9, 4), player("RB", "B", "g1", 1800, 11, 6),
        player("DST", "B", "g1", 1800, 7, 5, 13), player("TE", "C", "g2", 3600, 6), player("K", "C", "g2", 3600, 8),
        player("RB", "D", "g2", 3600, 13)]
THEIRS = [player("QB", "D", "g2", 3600, 18), player("WR", "D", "g2", 3600, 10), player("DST", "E", "g3", 750, 8, 3, 24),
          player("WR", "E", "g3", 750, 8, 11), player("K", "B", "g1", 1800, 7, 3), player("RB", "F", "g3", 750, 9, 2),
          player("TE", "F", "g3", 0, 5, 7)]


# --------------------------------------------- the same algorithm, in Python
def mulberry(seed):
    a = seed & 0xFFFFFFFF
    mask = 0xFFFFFFFF
    while True:
        a = (a + 0x6D2B79F5) & mask
        t = ((a ^ (a >> 15)) * (1 | a)) & mask
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & mask)) & mask) ^ t
        yield ((t ^ (t >> 14)) & mask) / 4294967296


def gauss(r):
    u = v = 0
    while u == 0:
        u = next(r)
    while v == 0:
        v = next(r)
    return math.sqrt(-2 * math.log(u)) * math.cos(2 * math.pi * v)


def python_curves(ps, fmt):
    """ingame_model.curves() on browser-shaped players, at checkpoints only."""
    t = np.array([(3600 - p["secLeft"]) // 300 for p in ps])
    n = len(ps)
    s = np.zeros((n, 14))
    opp = np.zeros((n, 14))
    lead = np.zeros((n, 14))
    for i, p in enumerate(ps):
        s[i, t[i]], opp[i, t[i]], lead[i, t[i]] = p["scored"], p["oppPts"], p["lead"]
    a = dict(s=s, opp=opp, m0=np.array([p["proj"] for p in ps], float), pos=np.array([p["pos"] for p in ps]), lead=lead)
    par = PARAMS["formats"][fmt]
    return M.curves(a, t, par, {**M.ALL, **PARAMS["_meta"]["parts"]})[1]


def python_win(mine, theirs, sims, fmt, curves):
    live = [(p, 1) for p in mine] + [(p, -1) for p in theirs]
    keep = [i for i, (p, _) in enumerate(live) if p["secLeft"] > 0]
    live = [live[i] for i in keep]
    par = PARAMS["formats"][fmt]
    R = M.corr_matrix([p["pos"] for p, _ in live], [p["team"] for p, _ in live], [p["gameId"] for p, _ in live], par["corr"])
    L = np.linalg.cholesky(R)
    r = mulberry(1234567)
    lead = sum(p["scored"] for p in mine) - sum(p["scored"] for p in theirs)
    wins = 0
    for s in range(sims):
        z = -z if s % 2 else np.array([gauss(r) for _ in live])          # mirrored pairs, as live.js does
        e = L @ z
        d = lead
        for i, (_, side) in enumerate(live):
            x = float(np.interp(e[i], PARAMS["z"], curves[i]))
            d += side * (math.floor(x + .5) if fmt == "stdw" else x)
        wins += 1 if d > 1e-6 else 0 if d < -1e-6 else .5
    return wins / sims


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Parity(unittest.TestCase):
    def test_curves_match_python(self):
        for fmt in M.FMTS:
            ps = [player(q, "A", "g", sec, mean, 3, opp, 0 if sec == 3600 else opp - 17, fmt) for q, mean in
                  (("QB", 19), ("RB", 13), ("WR", 4), ("TE", 7), ("K", 8), ("DST", 6)) for sec in (3600, 2700, 1800, 900, 300)
                  for opp in (0, 17, 38)]
            got = np.array(js("return inp.ps.map(p => Array.from(m.curveOf(p, params.formats[p.fmt])))", ps=ps))
            want = python_curves(ps, fmt)
            self.assertLess(np.abs(got - want).max(), 1e-9, fmt)

    def test_same_draws_same_percentage(self):
        for fmt in ("stdw", "half"):
            a, b = [[{**p, "fmt": fmt} for p in x] for x in (MINE, THEIRS)]
            c = js("return inp.ps.map(p => Array.from(m.curveOf(p, params.formats[p.fmt])))", ps=[p for p in a + b if p["secLeft"] > 0])
            got = js("return m.winProbability(inp.a, inp.b, 400).p", a=a, b=b)
            self.assertAlmostEqual(got, python_win(a, b, 400, fmt, c), places=9)

    def test_name_keys_match(self):
        sys.path.insert(0, str(M.LWP))
        try:
            from means_file import key
        except ImportError as e:
            self.skipTest(str(e))
        ps = [("Amon-Ra St. Brown", "WR", "DET"), ("Kenneth Walker III", "RB", "SEA"), ("Ja'Marr Chase", "WR", "CIN"),
              ("Rams D/ST", "DST", "LAR"), ("Rams", "DST", "LA"), ("Washington", "DST", "WAS"), ("Marvin Harrison Jr.", "WR", "ARI")]
        got = js("return inp.ps.map(([name, pos, team]) => m.keyOf({name, pos, team}))", ps=ps)
        self.assertEqual(got, [key(*p) for p in ps])
        self.assertEqual(got[3], got[4])


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Behaviour(unittest.TestCase):
    def test_clock(self):
        g = [None, dict(state="pre"), dict(state="post", period=4, clock="0:00"), dict(state="in", period=2, clock="0:00"),
             dict(state="in", period=3, clock="7:30"), dict(state="in", period=4, clock="0:00", tied=True),
             dict(state="in", period=4, clock="0:00", tied=False), dict(state="in", period=5, clock="5:00", tied=True)]
        self.assertEqual(js("return inp.g.map(g => [m.secondsLeft(g), m.overtime(g)])", g=g),
                         [[0, 0], [3600, 0], [0, 0], [1800, 0], [1350, 0], [0, 1], [0, 0], [0, .5]])

    def test_overtime_adds_points_and_doubt(self):
        a, b = [player("RB", "A", "g", 0, 12, 10, ot=1)], [player("TE", "B", "h", 0, 6, 11)]
        w = js("return m.winProbability(inp.a, inp.b)", a=a, b=b)
        self.assertTrue(0 < w["p"] < 1)
        self.assertGreater(w["projMine"], 10)

    def test_finished(self):
        a, b = player("RB", "A", "g", 0, 12, 10), player("RB", "B", "g", 0, 12, 10)
        f = "const w = m.winProbability([inp.a], [inp.b]); return [w.p, m.percentText(w)]"
        self.assertEqual(js(f, a=a, b=b), [.5, "Tied"])
        self.assertEqual(js(f, a={**a, "scored": 11}, b=b), [1, "Won"])
        self.assertEqual(js(f, a={**a, "scored": 9}, b=b), [0, "Lost"])

    def test_repeatable_and_fair(self):
        r = js("return [m.winProbability(inp.a, inp.b).p, m.winProbability(inp.a, inp.b).p, m.winProbability(inp.b, inp.a).p]", a=MINE, b=THEIRS)
        self.assertEqual(r[0], r[1])
        self.assertAlmostEqual(r[0] + r[2], 1, delta=.015)

    def test_points_help(self):
        up = [{**p, "scored": p["scored"] + (5 if i == 0 else 0)} for i, p in enumerate(MINE)]
        self.assertGreater(*js("return [m.winProbability(inp.u, inp.b).p, m.winProbability(inp.a, inp.b).p]", u=up, a=MINE, b=THEIRS))

    def test_defence_can_lose_points(self):
        d = player("DST", "A", "g", 1800, 6, 10, 0)
        self.assertLess(js("return m.remaining(inp.d)", d=d), 0)
        w = js("return m.winProbability([inp.d], [inp.o])", d=d, o=player("K", "B", "h", 0, 7, 9))
        self.assertTrue(0 < w["p"] < 1, "a one-point lead on a shutout defence is not safe")

    def test_display_never_surer_than_the_evidence(self):
        lo, hi = [round(100 * v) for v in PARAMS["display"]]
        self.assertGreaterEqual(lo, 1)
        got = js("return [1, .9999, 0, .5].map(p => m.percentText({ p, left: 1 }))")
        self.assertEqual(got, [f">{hi}%", f">{hi}%", f"<{lo}%", "50%"])

    def test_every_format_runs_a_whole_lineup(self):
        for fmt in M.FMTS:
            a, b = [[{**p, "fmt": fmt} for p in x] for x in (MINE, THEIRS)]
            self.assertTrue(0 < js("return m.winProbability(inp.a, inp.b, 500).p", a=a, b=b) < 1)

    def test_last_player_and_swap(self):
        a = [player("RB", "A", "g", 0, 9, 80)]
        b = [player("WR", "B", "h", 3600, 9)]
        self.assertEqual(js("return m.lastOne(inp.a, inp.b)", a=a, b=b), {"name": "WR B", "behind": 80})
        weak, strong = player("WR", "C", "i", 3600, 2), player("RB", "D", "j", 3600, 17)
        f = "return m.bestSwap([inp.w], [inp.s], inp.b, m.winProbability([inp.w], inp.b).p, inp.slots)"
        self.assertEqual(js(f, w=weak, s=strong, b=b, slots=["FLEX"])["in"], "RB D")
        self.assertIsNone(js(f, w=weak, s=strong, b=b, slots=["WR"]), "a back cannot fill a receiver slot")
        self.assertIsNone(js(f, w={**weak, "started": True}, s=strong, b=b, slots=["FLEX"]), "locked at kickoff")

    def test_who_cannot_score(self):
        code = """
          const g = (id, state, off) => ({ id, state, off, period: 1, clock: "15:00", points: {} });
          const games = { byTeam: { KC: g("a", "pre"), NE: g("b", "post", true) }, bye: new Set(["DAL"]), trustworthy: true };
          const P = (name, pos, team, inj) => ({ name, pos, team, inj: inj || null });
          const ctx = { scoring: "std", live: {}, players: { 1: P("In File", "RB", "KC"), 2: P("Not In File", "RB", "KC"),
            3: P("On Bye", "WR", "DAL"), 4: P("Hurt", "WR", "KC", "O"), 5: P("Called Off", "QB", "NE") } };
          const means = { players: { "infile|RB": { std: 11 } } };
          return Live.lineupOf({ starters: ["1", "2", "3", "4", "5"] }, ctx, games, means).map(p => [p.why, p.playable, p.unranked, p.proj]);"""
        r = js(code)
        self.assertEqual(r[0], [None, True, False, 11])
        self.assertEqual(r[1], [None, True, True, PARAMS["means"]["std"]["RB"]["unranked"]])
        self.assertEqual([x[0] for x in r[2:]], ["on bye", "ruled out", "game postponed"])
        self.assertFalse(any(x[1] for x in r[2:]))

    def test_a_league_sites_team_codes_find_the_game(self):
        # Sleeper writes WAS and JAC, ESPN's scoreboard WSH and JAX.
        code = """
          const g = { id: "a", state: "in", off: false, period: 2, clock: "15:00", points: { WSH: 3, JAX: 10 } };
          const games = { byTeam: { WSH: g, JAX: g }, bye: new Set(["LAR"]), trustworthy: true };
          const P = (name, team, pos) => ({ name, pos: pos || "RB", team, inj: null });
          const ctx = { scoring: "std", live: {}, players: { 1: P("A", "WAS"), 2: P("B", "WSH"), 3: P("C", "JAC", "DST"), 4: P("D", "LA") } };
          return Live.lineupOf({ starters: ["1", "2", "3", "4"] }, ctx, games, { players: {} }).map(p => [p.why, p.oppPts, p.lead]);"""
        r = js(code)
        self.assertEqual(r[0], [None, 10, -7])
        self.assertEqual(r[0], r[1])
        self.assertEqual(r[2], [None, 3, 7])
        self.assertEqual(r[3][0], "on bye")


class Params(unittest.TestCase):
    def test_shapes(self):
        n = len(PARAMS["z"])
        for fmt, par in PARAMS["formats"].items():
            self.assertEqual(len(par["left"]), 13)
            self.assertTrue(all(a >= b for a, b in zip(par["left"], par["left"][1:])), fmt)
            for pos in M.OFF:
                self.assertEqual(len(par["mu"][pos]), len(par["q"][pos]))
                for mu, q in zip(par["mu"][pos], par["q"][pos]):
                    self.assertEqual(len(q), n)
                    self.assertEqual(q, sorted(q))
                    self.assertAlmostEqual(float(np.dot(q, PARAMS["zw"])), mu, delta=.01 + .005 * mu)
            self.assertEqual((len(par["dst"]["cell"]), len(par["dst"]["cell"][0])), (12, 8))

    def test_site_ships_these_parameters(self):
        self.assertEqual(json.loads((ROOT / "site" / "data" / "ingame.json").read_text()), PARAMS)


if __name__ == "__main__":
    unittest.main()
