"""The league the drafts are played in: research/draft_card_backtest's (12 teams, 16 rounds, K and D/ST), one season's players and results.

2025 comes from the simulator's own cache. 2026 is unfinished: its inputs are the files fetch_2026.py put in local/ (weeks 1-15), read here and
nowhere else. The regular season is weeks 1-14, so wins, points and the playoff cut are real for both; titles exist only for 2025.
"""
import functools
import json
import pathlib
import random
import sys

import polars as pl

HERE = pathlib.Path(__file__).resolve().parent
REPO, L = HERE.parents[1], HERE / "local"
sys.path[:0] = [str(REPO / "engine/league-sim"), str(HERE.parent / "reddit-summer")]
from simfl import data as D, dst as DST, pool as POOL  # noqa: E402
from simfl.config import DEFAULT_SCORING, OWNER_LEAGUE as LEAGUE  # noqa: E402
from simfl.draft import run_draft  # noqa: E402
from simfl.lineup import ProjectionTable  # noqa: E402
from simfl.models import Team  # noqa: E402
from simfl.season import play_season  # noqa: E402
from simfl.strategies import BPA, Family  # noqa: E402

SEED, REPLAYS = 2028, 20


def _adp_2026():
    from summers import prices
    ffc = json.loads((L / "ffc_2026.json").read_text())
    sd = {(D.norm_name(p["name"]), p["pos"]): p["stdev"] for p in ffc}
    out = [dict(name=n, pos=p, team=t, adp=a, stdev=sd.get((D.norm_name(n), p))) for n, p, t, a in prices(2026)]
    out += [dict(name=p["name"], pos="K", team=p["team"], adp=p["adp"], stdev=p["stdev"]) for p in ffc if p["pos"] == "K"]
    D._impute_stdev(out, [D.load_adp(y) for y in range(2020, 2025)])
    return sorted(out, key=lambda p: p["adp"])


def _patch_2026():
    """Every loader build_pool uses, answering 2026 from local/ and any other year as before."""
    from simfl.scoring import add_fantasy_points
    old = {n: getattr(POOL, n) for n in ("load_weekly", "load_adp", "load_schedule_byes", "load_injury_reports", "load_expected_points", "load_rookie_years")}
    POOL.load_weekly = lambda y, sc: add_fantasy_points(pl.read_parquet(L / "weekly_2026.parquet"), sc) if y == 2026 else old["load_weekly"](y, sc)
    POOL.load_adp = lambda y, f=None: _adp_2026() if y == 2026 else old["load_adp"](y, f)
    POOL.load_schedule_byes = lambda y: json.loads((L / "byes_2026.json").read_text()) if y == 2026 else old["load_schedule_byes"](y)

    def read(name, fn, y, *a):
        """Run the simulator's own loader on the 2026 file."""
        keep = D.pl.read_parquet
        D.pl.read_parquet = lambda path, *b, **k: keep(L / f"{name}_2026.parquet", *b, **k)
        try:
            return fn(y, *a)
        finally:
            D.pl.read_parquet = keep
    POOL.load_injury_reports = lambda y: read("injuries", old["load_injury_reports"], y) if y == 2026 else old["load_injury_reports"](y)
    POOL.load_expected_points = lambda y, ppr=0.0: read("opportunity", old["load_expected_points"], y, ppr) if y == 2026 else old["load_expected_points"](y, ppr)
    import nflreadpy as nfl
    f = L / "rookies_2026.json"
    if not f.exists():
        p = nfl.load_players()
        c = next(c for c in ("entry_year", "rookie_year", "draft_year", "rookie_season") if c in p.columns)
        f.write_text(json.dumps({a: int(b) for a, b in p.select("gsis_id", c).drop_nulls().iter_rows()}))
    POOL.load_rookie_years = lambda: {**old["load_rookie_years"](), **json.loads(f.read_text())}
    keep, g = DST._games, pl.read_parquet(L / "games_2026.parquet").filter((pl.col("game_type") == "REG") & pl.col("result").is_not_null() & (pl.col("week") <= 15))
    rows = [{k: str(v) for k, v in r.items()} for r in g.iter_rows(named=True)]
    DST._games = functools.lru_cache(None)(lambda: {**keep(), 2026: rows})


@functools.lru_cache(None)
def season(y):
    if y == 2026:
        _patch_2026()
    p = POOL.build_pool(y, DEFAULT_SCORING, with_dst=True)
    return p, ProjectionTable(p)


@functools.lru_cache(None)
def ids(y):
    """(pid -> file id, file id -> refs row) for everybody who has a summer file."""
    import summer_outcomes as SO
    refs = json.loads((L / str(y) / "refs.json").read_text())
    at = {(SO.key(p.name), p.pos): p.pid for p in season(y)[0] if p.pos in SO.SKILL}
    lost = [r["name"] for k, r in refs.items() if (k, r["pos"]) not in at and (SO.key(D.ALIASES.get(D.norm_name(r["name"]), r["name"])), r["pos"]) not in at]
    if lost:
        print(f"{y}: not in the simulator: {lost}", file=sys.stderr)
    out = {at.get((k, r["pos"])) or at.get((SO.key(D.ALIASES.get(D.norm_name(r["name"]), r["name"])), r["pos"])): r["id"] for k, r in refs.items()}
    out.pop(None, None)
    return out, {r["id"]: dict(r, key=k) for k, r in refs.items()}


def play(y, hero, seat, i):
    """One draft with `hero` in `seat` (0-11) against eleven family drafters, then the season REPLAYS times over (new schedules)."""
    pool, table = season(y)
    rng = random.Random((SEED, y, i).__hash__() & 0x7FFFFFFF)
    who = [Family() for _ in range(LEAGUE.n_teams)]
    who[seat] = hero
    teams = [Team(idx=k, name=str(k), strategy=s) for k, s in enumerate(who)]
    log = run_draft(pool, teams, LEAGUE, rng)
    rosters = [(list(t.roster), dict(t.drafted_round)) for t in teams]
    got = []
    for r in range(REPLAYS):
        ts = [Team(idx=k, name=str(k), strategy=s, roster=list(a), drafted_round=dict(b)) for k, (s, (a, b)) in enumerate(zip(who, rosters))]
        res = play_season(pool, ts, LEAGUE, table, random.Random((SEED, y, i, r).__hash__() & 0x7FFFFFFF))
        me = ts[seat]
        got.append(dict(ap=me.all_play_pct, wins=me.wins + .5 * me.ties, pf=me.points_for, playoffs=me in res.playoff_seeds, first=res.standings[0] is me,
                        finish=res.standings.index(me) + 1, title=(res.champion is me) if y < 2026 else None))
    mean = {k: (sum(g[k] for g in got) / REPLAYS if got[0][k] is not None else None) for k in got[0]}
    return dict(year=y, seat=seat + 1, i=i, **mean, picks=[(p.pid, p.name, p.pos, p.adp) for _, t, p in log if t.idx == seat])


if __name__ == "__main__":
    for y in (2025, 2026):
        for name, make in (("board order", BPA), ("a family drafter", Family)):
            g = [play(y, make(), i % 12, i) for i in range(48)]
            print(y, name, "all-play {:.3f} wins {:.2f} playoffs {:.0%} title {}".format(*(sum(x[k] for x in g) / 48 for k in ("ap", "wins", "playoffs")), f"{sum(x['title'] for x in g) / 48:.0%}" if y < 2026 else "-"))
