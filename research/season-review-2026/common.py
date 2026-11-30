"""Shared helpers for the 2026 season regrade.

Paths are relative to the repository root, found from this file's location,
so every module works from any working directory. Nothing here writes
outside `research/season-review-2026/output/`.
"""
from __future__ import annotations

import json
import math
import random
import re
import statistics as st
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
OUT_DIR = HERE / "output"

ESPN_DIR = REPO / "engine/weekly/cache/espn_points"
WEEKLY_CACHE = REPO / "engine/weekly/cache"
DATA_WEEKLY = REPO / "data/weekly"
LEAGUE_SIM = REPO / "engine/league-sim"

MARKS_CSV = HERE / "marks_draftday_2026-09-06.csv"
BOARD_CSV = HERE / "board_draftday_2026-09-06.csv"

SEASON = 2026
BOOTS = 4000
SEED = 2026

# Board team codes that differ from the nflverse/ESPN ones.
TEAM_ALIAS = {"JAC": "JAX", "LAR": "LA", "WSH": "WAS", "OAK": "LV",
              "SD": "LAC", "STL": "LA"}


class MissingData(Exception):
    """A required input is absent; the section reports 'cannot grade'."""


def rel(path: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(REPO))
    except ValueError:
        return str(path)


def need(path: Path) -> Path:
    if not Path(path).exists():
        raise MissingData(rel(path))
    return Path(path)


def norm(name: str) -> str:
    """Lower-case, drop dots/apostrophes and Jr/Sr/II-IV suffixes.

    Same rule the reviewer's scratch scripts used, so the marks grade
    reproduces their joins."""
    n = name.lower().replace(".", "").replace("'", "")
    n = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", "", n)
    return " ".join(n.split())


def team(code: str) -> str:
    return TEAM_ALIAS.get(code, code)


# ------------------------------------------------------------- ESPN points
def espn_file(week: int, kind: str = "ALL") -> Path:
    return ESPN_DIR / f"{SEASON}_wk{week:02d}_{kind}.json"


def latest_espn_week() -> int | None:
    """Latest week whose ALL file has at least one non-null espn_actual."""
    best = None
    for w in range(1, 19):
        f = espn_file(w)
        if not f.exists():
            continue
        try:
            rows = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if any(r.get("espn_actual") is not None for r in rows):
            best = w
    return best


def load_espn(weeks, kind: str = "ALL") -> tuple[dict, list[int]]:
    """{week: [rows]} for the weeks whose file exists, plus missing weeks."""
    out, missing = {}, []
    for w in weeks:
        f = espn_file(w, kind)
        if f.exists():
            out[w] = json.loads(f.read_text())
        else:
            missing.append(w)
    return out, missing


def espn_weekly_points(weeks) -> tuple[dict, dict, list[int]]:
    """(name_norm, pos) -> {week: pts or None}; plus key -> display name.

    None means the player was in ESPN's pool that week but had a bye; a
    player who sat out shows 0 (see play_evidence). A key absent from a
    week means not in the pool file at all."""
    by_week, missing = load_espn(weeks, "ALL")
    pts, names = {}, {}
    for w, rows in by_week.items():
        for x in rows:
            k = (norm(x["name"]), x["pos"])
            names.setdefault(k, x["name"])
            pts.setdefault(k, {})[w] = x["espn_actual"]
    return pts, names, missing


def play_evidence():
    """(name_norm, week) pairs with an nflverse stats row or offensive snaps.

    ESPN's espn_actual is null only on a bye: a player who sat out scores
    0, not null (in weeks 1-7, 438 of 752 zero rows for QB/RB/WR/TE had
    no stats row and no snaps). Returns (pairs, weeks covered) from the
    gitignored nflverse caches; empty if they are missing."""
    pairs, weeks = set(), set()
    try:
        import polars as pl
    except ImportError:
        return pairs, weeks
    f = WEEKLY_CACHE / "player_stats_2026.parquet"
    if f.exists():
        df = pl.read_parquet(f, columns=["player_display_name", "week"]).drop_nulls()
        for n, w in df.iter_rows():
            pairs.add((norm(n), int(w)))
            weeks.add(int(w))
    f = WEEKLY_CACHE / "snaps_2026.parquet"
    if f.exists():
        df = (pl.read_parquet(f, columns=["player", "week", "offense_snaps"])
              .filter(pl.col("offense_snaps") > 0).drop_nulls())
        for n, w, _ in df.iter_rows():
            pairs.add((norm(n), int(w)))
            weeks.add(int(w))
    return pairs, weeks


def game_points(name_norm, week, v, evidence, zero_is_game=False):
    """Points if the player had a game that week, else None.

    Null = bye. A nonzero score is a game. A zero is a game only if the
    nflverse caches show he played (weeks they cover) or, outside those
    weeks, only when zero_is_game is set."""
    if v is None:
        return None
    if v != 0:
        return v
    pairs, weeks = evidence
    if week in weeks:
        return v if (name_norm, week) in pairs else None
    return v if zero_is_game else None


# --------------------------------------------------------------- statistics
def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float] | None:
    if n == 0:
        return None
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


def boot_ci(values, stat=st.mean, boots: int = BOOTS, seed: int = SEED):
    """Percentile bootstrap 95% CI of `stat` over `values`."""
    v = list(values)
    if len(v) < 2:
        return None
    rng = random.Random(seed)
    draws = sorted(stat([rng.choice(v) for _ in v]) for _ in range(boots))
    return (draws[int(0.025 * boots)], draws[int(0.975 * boots) - 1])


def pearson(x, y) -> float | None:
    n = len(x)
    if n < 3:
        return None
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    if sxx == 0 or syy == 0:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / math.sqrt(sxx * syy)


def ranks(v):
    """Average ranks (ties share the mean rank)."""
    order = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(x, y) -> float | None:
    return pearson(ranks(x), ranks(y))


def residualize(y, x):
    """Residuals of y on x (simple OLS with intercept)."""
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    b = sum((a - mx) * (c - my) for a, c in zip(x, y)) / sxx if sxx else 0.0
    return [c - (my + b * (a - mx)) for a, c in zip(x, y)]


def partial_r(y, x, z) -> float | None:
    """Partial correlation of x with y controlling for z."""
    if len(y) < 4:
        return None
    return pearson(residualize(y, z), residualize(x, z))


# ----------------------------------------------------------------- markdown
def fmt(v, nd: int = 1, pct: bool = False) -> str:
    if v is None:
        return "n/a"
    if pct:
        return f"{100 * v:.0f}%"
    if isinstance(v, float):
        return f"{v:+.{nd}f}" if nd and v != 0 else f"{v:.{nd}f}"
    return str(v)


def fci(ci, nd: int = 1, pct: bool = False) -> str:
    if ci is None:
        return "n/a"
    if pct:
        return f"[{100 * ci[0]:.0f}%, {100 * ci[1]:.0f}%]"
    return f"[{ci[0]:+.{nd}f}, {ci[1]:+.{nd}f}]"


def table(header, rows) -> str:
    out = ["| " + " | ".join(header) + " |",
           "|" + "|".join("---" for _ in header) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c) for c in r) + " |")
    return "\n".join(out)


def cannot(msg: str) -> str:
    return f"**Cannot grade:** {msg}"


def warn(msg: str) -> None:
    print(msg, file=sys.stderr)
