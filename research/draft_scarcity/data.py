"""Inputs shared by the information and policy tests (read-only, local)."""
import importlib.util
import json
import math
import re
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
LS = REPO / "engine" / "league-sim"
BT = REPO / "research" / "draft_card_backtest"
for p in (str(LS), str(BT), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)
from signals import POSITIONS, snake_team  # noqa: E402

SEASONS = list(range(2014, 2026))
DRAFTS = [2020, 2022, 2023, 2024, 2025]          # 2021 was entered offline
WEEKS = 17


@lru_cache(None)
def adp_study():
    spec = importlib.util.spec_from_file_location(
        "adp_source_eval", REPO / "research" / "adp-source" / "adp_source_eval.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@lru_cache(None)
def season_points(year):
    """{normalized name: points weeks 1-17}, simulator names."""
    import polars as pl
    from simfl.config import DEFAULT_SCORING
    from simfl.data import load_weekly, norm_name
    d = (load_weekly(year, DEFAULT_SCORING).filter(pl.col("week") <= WEEKS)
         .group_by("player_id", "player_display_name", "position").agg(pl.col("fpts").sum()))
    out = {}
    for r in d.sort("fpts").iter_rows(named=True):      # the bigger season wins a name clash
        out[norm_name(r["player_display_name"])] = float(r["fpts"])
    return out


@lru_cache(None)
def adp_board(year):
    """[(name, pos, adp, points)] of the season's ADP board, QB/RB/WR/TE."""
    from simfl.data import load_adp, norm_name
    pts = season_points(year)
    return sorted(((e["name"], e["pos"], float(e["adp"]), pts.get(norm_name(e["name"]), 0.0))
                   for e in load_adp(year) if e["pos"] in POSITIONS), key=lambda t: (t[2], t[0]))


@lru_cache(None)
def fits(leave_out=None):
    out = {}
    for pos in POSITIONS:
        xy = [(math.log(max(a, 1.0)), v) for y in SEASONS if y != leave_out
              for _, p, a, v in adp_board(y) if p == pos]
        x, y = np.array(xy).T
        b, a = np.polyfit(x, y, 1)
        out[pos] = (float(a), float(b))
    return out


def floors(f, slots=192):
    return {p: f[p][0] + f[p][1] * math.log(slots) for p in POSITIONS}


@lru_cache(None)
def drafts():
    """{year: dict(players={key: {pos, ffc, espn}}, picks=[(key, pos)])}."""
    m = adp_study()
    src, _, _ = m.build_sources()
    pk = m.espn_picks()
    out = {}
    for y in DRAFTS:
        F, E = src[y]["FFC"], src[y]["ESPN"]
        d = pk[pk.year == y].sort_values("overall")
        assert len(d) == 192
        pickpos = {k: p for k, p in zip(d.key, d.pos)}
        pl = {}
        for k in set(F) | set(E):
            pos = m.POS.get((y, k)) or pickpos.get(k)
            if pos in POSITIONS:
                pl[k] = dict(pos=pos, ffc=F.get(k), espn=E.get(k))
        out[y] = dict(players=pl, picks=list(zip(d.key, d.pos)))
    return out


@lru_cache(None)
def draft_2026():
    fx = REPO / "webapp" / "fixtures"
    board = json.loads((fx / "board_2026_std.json").read_text())["players"]
    picks = json.loads((fx / "draft_2026_picks.json").read_text())["picks"]
    m = adp_study()
    num = lambda v: float(v) if v not in (None, "", "—") and re.match(r"^[\d.]+$", str(v)) else None
    pl, name = {}, {}
    for p in board:
        if p["pos"] in POSITIONS:
            k = m.norm_name(p["name"])
            pl[k] = dict(pos=p["pos"], ffc=num(p["adp"]) if p["priceSrc"] == "board" else None,
                         espn=num(p["espn"]), price=p["price"])
            name[k] = p["name"]
    pk = [(m.key_for(x["player"], x["pos"]), {"D/ST": "DST"}.get(x["pos"], x["pos"])) for x in picks]
    miss = [k for k, p in pk if p in POSITIONS and k not in pl]
    return dict(players=pl, picks=pk, names=name, off_board=miss)


def board_price(p):
    """The card's own order: FFC, else the fallback the board carries."""
    for v in (p["ffc"], p.get("price"), p["espn"]):
        if v is not None:
            return v
    return 250.0


def room_price(p, src="mean"):
    v = [p[s] for s in (("ffc", "espn") if src == "mean" else (src,)) if p[s] is not None]
    return sum(v) / len(v) if v else 1000.0 + board_price(p)
