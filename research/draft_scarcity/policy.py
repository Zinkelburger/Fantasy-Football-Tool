"""The policy arms of PREREGISTRATION.md as simulator drafters."""
import json

import data as D
from signals import drop_offs, horizons, lineup_value2, pair_choice
import card_port as cp
from arms import combo

FCU = combo("FCU")
ARMS = {"rec_FCU": ("card", FCU), "plain": ("card", cp.cfg_of()),
        "mv_full": ("mine", None), "mv_tie12": ("mine", 12), "mv_tie6": ("mine", 6),
        "drop_tie12": ("drop", 12), "lean": ("lean", None)}
EXTRA = {"rec_FCU": ("card", FCU), "mv_tie12": ("mine", 12), "mv2_tie12": ("mine2", 12)}   # exploratory run


class ScarcityHero(cp.CardHero):
    """The shipped card (fill, caps, priced-first), reordered inside its gates."""

    def __init__(self, kind, window):
        super().__init__(FCU, tag=kind)
        self.kind, self.win = kind, window

    def bind_year(self, year):
        super().bind_year(year)
        self.fits = D.fits(year)
        self.floors = D.floors(self.fits)
        P = json.loads((D.HERE / "out" / "calibration.json").read_text())["policy_params"]
        self.params = P.get(str(year), P["all"])
        self.srt = sorted(self.rows, key=lambda r: (r["price"], r["name"]))
        self.row_pid = {r["pid"]: r for r in self.rows}

    def pick(self, state, team, rng):
        base = super().pick(state, team, rng)       # uses no randomness
        lg, N = state.league, state.overall_pick
        left = lg.rounds - len(team.roster)
        need = state.unfilled_starters(team)
        if base.pos not in D.POSITIONS or left <= len(need):
            return base                              # forced: the card's pick stands
        cnt = {p: team.count_pos(p) for p in D.POSITIONS}
        ok = lambda r: r["priceSrc"] == "board" and cnt[r["pos"]] < cp.APP_CAPS[r["pos"]] \
            and self._legal(team, r["pos"])
        avail = [r for r in self.srt if r["pid"] not in state._taken and r["pos"] in D.POSITIONS]
        if self.kind == "lean":
            ns = set(need)
            f = lambda r: .93 if r["pos"] in ns or ("FLEX" in ns and r["pos"] in lg.flex_positions) else 1.08
            c = [r for r in avail if ok(r)]
            pid = min(c, key=lambda r: (r["price"] * f(r), r["name"]))["pid"] if c else base.pid
        else:
            pid = self._scarce(avail, ok, base, team, N, lg)
        return base if pid == base.pid else next(p for p in state.available if p.pid == pid)

    def _scarce(self, avail, ok, base, team, N, lg):
        F, _, H, kH = horizons(N, team.idx + 1, lg.n_teams, lg.rounds)
        if not H or not kH:
            return base.pid
        first, by = {}, {}
        for r in avail:
            by.setdefault(r["pos"], []).append((r["pid"], r["price"], r["price"]))
            if r["pos"] not in first and ok(r):
                first[r["pos"]] = r
        b = self.row_pid[base.pid]
        if not ok(b):
            return base.pid
        c = [r for r in first.values() if self.win is None or r["price"] - b["price"] <= self.win]
        roster = [(p.pos, self.row_pid[p.pid]["price"]) for p in team.roster if p.pid in self.row_pid]
        if self.kind == "mine2":
            by = {p: [x for x in v if self.row_pid[x[0]]["priceSrc"] == "board"] for p, v in by.items()}
            by = {p: v for p, v in by.items() if v}
            if F != H:
                args = (roster, self.fits, self.params, self.floors)
                take = pair_choice(by, [r["pos"] for r in c], N, F, H, *args, lineup=lineup_value2)[2]
                return first[take]["pid"] if take else base.pid
        d = drop_offs(by, N, H, roster, self.fits, self.params, self.floors,
                      **({"lineup": lineup_value2} if self.kind == "mine2" else {}))
        key = "drop" if self.kind == "drop" else "mine_drop"
        best = max(d[r["pos"]][key] for r in c)
        tied = [r for r in c if d[r["pos"]][key] >= best - 0.5]
        return min(tied, key=lambda r: (r["price"], r["name"]))["pid"]


def make_hero(spec):
    kind, arg = spec
    return cp.CardHero(arg) if kind == "card" else ScarcityHero(kind, arg)
