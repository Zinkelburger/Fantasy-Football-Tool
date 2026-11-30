"""Opponent models (rooms) for the gate backtest. See PREREGISTRATION.md.

  family         simfl Family: calibrated noisy bots on FFC ADP
  sharp          simfl BPA: deterministic board-order bots on FFC ADP
  league         deterministic bots in the order THIS league drafted that
                 year (data/espn/picks.parquet), 2020-2025
  espn, sleeper  family-noise bots on 2025 ESPN / Sleeper standard rank
  espn_sharp, sleeper_sharp   deterministic bots on the same ranks

Every room keeps the simulator's shared sanity layer (DraftState.
eligible_positions: caps, K/D-ST in the last two picks, endgame fills)
and the old BPA backup bans; only the preference order and the noise
change. Ranked bots read their order from a pre-sorted pool, so a player
the source likes but FFC does not is still in reach (the base class only
looks at the first 40 names in FFC order).
"""
import csv
from functools import lru_cache
from pathlib import Path

from simfl.data import norm_name
from simfl.strategies import BPA, Family

REPO = Path(__file__).resolve().parents[2]
LS = REPO / "engine" / "league-sim"
JUICE = REPO / "archive" / "2025" / "python" / "data"
JUICE_FILES = {"espn": ("JuiceBoxOne’s 2025 Abusing Draft Rankings - ESPN Standard.csv", "ESPN"),
               "sleeper": ("JuiceBoxOne’s 2025 Abusing Draft Rankings - Sleeper Standard.csv", "Sleeper ADP")}

NICK = {"Cardinals": "ARI", "Falcons": "ATL", "Ravens": "BAL", "Bills": "BUF", "Panthers": "CAR",
        "Bears": "CHI", "Bengals": "CIN", "Browns": "CLE", "Cowboys": "DAL", "Broncos": "DEN",
        "Lions": "DET", "Packers": "GB", "Texans": "HOU", "Colts": "IND", "Jaguars": "JAX",
        "Chiefs": "KC", "Chargers": "LAC", "Rams": "LA", "Raiders": "LV", "Dolphins": "MIA",
        "Vikings": "MIN", "Patriots": "NE", "Saints": "NO", "Giants": "NYG", "Jets": "NYJ",
        "Eagles": "PHI", "Steelers": "PIT", "Seahawks": "SEA", "49ers": "SF", "Buccaneers": "TB",
        "Titans": "TEN", "Commanders": "WAS", "Washington": "WAS", "Football Team": "WAS",
        "Redskins": "WAS"}

ROOM_YEARS = {
    "family": list(range(2014, 2026)), "sharp": list(range(2014, 2026)),
    "league": list(range(2020, 2026)),
    "espn": [2025], "sleeper": [2025], "espn_sharp": [2025], "sleeper_sharp": [2025],
}
DECISION_ROOMS = ("family", "sharp", "league")
DETERMINISTIC = {"sharp", "league", "espn_sharp", "sleeper_sharp"}


def _match(pool, name, pos):
    key = (norm_name(name), pos)
    for p in pool:
        if (norm_name(p.name), p.pos) == key:
            return p.pid
    return None


@lru_cache(maxsize=None)
def source_rank(room_src: str, year: int) -> dict:
    """pid -> preference rank for a ranked room (lower = earlier)."""
    from simfl.montecarlo import get_pool
    pool, _ = get_pool(year, with_dst=True)
    index = {}
    for p in pool:
        index.setdefault((norm_name(p.name), p.pos), p.pid)
    by_team_dst = {p.team: p.pid for p in pool if p.pos == "DST"}
    rank = {}
    if room_src == "league":
        import polars as pl
        picks = pl.read_parquet(LS / "data" / "espn" / "picks.parquet").filter(pl.col("year") == year)
        for r in picks.sort("overall").iter_rows(named=True):
            if r["pos"] == "DST":
                nick = r["player"].replace(" D/ST", "").strip()
                pid = by_team_dst.get(NICK.get(nick, ""))
                if pid is None and NICK.get(nick) == "LA":
                    pid = by_team_dst.get("LAR")
            else:
                pid = index.get((norm_name(r["player"]), r["pos"]))
            if pid and pid not in rank:
                rank[pid] = float(r["overall"])
        floor = 192.0
    else:
        fname, col = JUICE_FILES[room_src]
        with open(JUICE / fname, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                pid = index.get((norm_name(r["Name"]), r["Pos"]))
                if pid and r[col] and pid not in rank:
                    rank[pid] = float(r[col])
        floor = max(rank.values())
    for p in pool:                       # everyone else after, in FFC/prior order
        if p.pid not in rank:
            rank[p.pid] = floor + p.draft_rank
    return rank


class _Ranked:
    """Mixin: preference order from source_rank, candidates scanned in
    that order."""
    room_src = None
    window = 40

    def bind_year(self, year):
        from simfl.montecarlo import get_pool
        pool, _ = get_pool(year, with_dst=True)
        self.rank = source_rank(self.room_src, year)
        self.sorted_pool = sorted(pool, key=lambda p: (self.rank[p.pid], p.draft_rank))

    def pick(self, state, team, rng):
        elig = state.eligible_positions(team)
        rnd = len(team.roster) + 1
        taken = state._taken
        cands = []
        for p in self.sorted_pool:
            if p.pid in taken:
                continue
            if p.pos in elig and not self.banned(p, rnd, team, state):
                cands.append(p)
                if len(cands) >= self.window:
                    break
        if not cands:
            cands = [p for p in self.sorted_pool if p.pid not in taken and p.pos in elig][:self.window]
        scored = [(self.score(p, rnd, team, state, rng), p) for p in cands]
        return min(scored, key=lambda t: t[0])[1]


class RankedBPA(_Ranked, BPA):
    name = "ranked_bpa"

    def __init__(self, room_src):
        BPA.__init__(self)
        self.room_src = room_src

    def score(self, p, rnd, team, state, rng):
        need = state.need_set(team)
        fills = p.pos in need or ("FLEX" in need and p.pos in state.league.flex_positions)
        return self.rank[p.pid] * (0.93 if fills else 1.08)


class RankedFamily(_Ranked, Family):
    name = "ranked_family"

    def __init__(self, room_src):
        Family.__init__(self)
        self.room_src = room_src

    def score(self, p, rnd, team, state, rng):
        base = self.rank[p.pid]
        sd = max(p.adp_sd * self.noise_mult, self.noise_floor)
        perceived = base + rng.gauss(0.0, sd)
        perceived *= self.pos_bias.get(p.pos, 1.0)
        if p.rookie:
            perceived *= self.rookie_bias
        need = state.need_set(team)
        fills = p.pos in need or ("FLEX" in need and p.pos in state.league.flex_positions)
        perceived *= 0.93 if fills else 1.08
        return perceived


def make_bot(room: str):
    if room == "family":
        return Family()
    if room == "sharp":
        return BPA()
    if room == "league":
        return RankedBPA("league")
    if room in ("espn", "sleeper"):
        return RankedFamily(room)
    if room in ("espn_sharp", "sleeper_sharp"):
        return RankedBPA(room.split("_")[0])
    raise KeyError(room)
