"""In-season implied-total forecasts for weeks that have no posted line.

Two current inputs, no August numbers:

- Game total: every line posted so far this season is the market's own
  view of each offence and defence. A recency-weighted ridge fit of
  implied team totals on (league mean, home, own offence, opponent
  defence) gives each future game's expected total.
- Margin: nfelo's current QB-adjusted team rating
  (github.com/greerreNFL/nfelo, elo_snapshot.csv), 25 Elo = 1 point,
  plus nfelo's average home-field value.

Own total = (fitted game total + nfelo margin) / 2. Without the nfelo
snapshot the fitted margin is used instead and the label says so.

Backtest against closing implied team totals
(research/defense_prediction/future_week_totals.py): 2018-2025 MAE 1.37
points one week ahead, 1.95 four weeks ahead; 2026 weeks 2-6 1.43 and
2.13 versus 2.20 and 2.36 for the August season-average prior. A forecast
is not a line: it never replaces a posted line or a published ranking.

Freshness: every forecast label names the nfelo ratings week and the date
they were retrieved, e.g. "forecast (nfelo wk12, retrieved 2026-11-24)". When
the ratings are older than the decision week the label adds "STALE" and
nfelo_status() says by how much; refresh_week / build_week refreshes them.
Once the season has any posted line, forecast() never returns None for a
game, so callers cannot fall through to the August preseason totals.

refresh_nfelo() is the only network call; build_week runs it. Everything
else reads saved files.
"""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from common import CACHE, DATA, http_text, norm_team, now_iso

HALF_LIFE = 3.0      # weeks; chosen on 2018-2025, see the backtest
RIDGE = 0.5          # shrinks team effects toward the league mean
ELO_PER_POINT = 25.0
DEFAULT_HFA_ELO = 42.0
SNAPSHOT_URL = "https://raw.githubusercontent.com/greerreNFL/nfelo/main/output_data/elo_snapshot.csv"
GAMES_URL = "https://raw.githubusercontent.com/greerreNFL/nfelo/main/output_data/nfelo_games.csv"
LABEL = "forecast"
LABEL_NO_NFELO = "forecast (no nfelo)"


def nfelo_path(season: int) -> Path:
    return DATA / f"nfelo_{season}.json"


def refresh_nfelo(season: int) -> dict:
    """Download nfelo's current team ratings and save them for offline use."""
    text, modified = http_text(SNAPSHOT_URL)
    rows = [r for r in csv.DictReader(io.StringIO(text)) if r.get("season") == str(season)]
    if not rows:
        raise ValueError(f"nfelo snapshot has no {season} rows")
    week = max(int(r["week"]) for r in rows)
    # A team on bye is absent from the newest week: keep its latest row
    # (its rating entering its previous game, so it can lag one result).
    latest: dict[str, dict] = {}
    for r in sorted(rows, key=lambda r: int(r["week"])):
        latest[norm_team(r["team"])] = r
    ratings = {t: round(float(r["nfelo"]), 2) for t, r in latest.items()}
    hfa, games_modified = DEFAULT_HFA_ELO, None
    try:
        games, games_modified = http_text(GAMES_URL)
        vals = [float(r["hfa_mod"]) for r in csv.DictReader(io.StringIO(games))
                if r["game_id"].startswith(f"{season}_") and r.get("hfa_mod")]
        if vals:
            hfa = round(sum(vals) / len(vals), 2)
    except Exception:  # noqa: BLE001 - home-field average is optional
        pass
    out = {"season": season, "week": week, "retrieved_at": now_iso(),
           "sources": {"elo_snapshot": SNAPSHOT_URL, "nfelo_games": GAMES_URL},
           "last_modified": {"elo_snapshot": modified, "nfelo_games": games_modified},
           "hfa_elo": hfa, "ratings": ratings}
    nfelo_path(season).write_text(json.dumps(out, indent=1) + "\n")
    return out


def load_nfelo(season: int) -> dict | None:
    p = nfelo_path(season)
    if not p.exists():
        return None
    d = json.loads(p.read_text())
    return d if d.get("season") == season and d.get("ratings") else None


def decision_week(season: int) -> int | None:
    """The current decision week, from the saved Sleeper state (no network).
    Falls back to the newest week with a posted line."""
    try:
        st = json.loads((CACHE / "nfl_state.json").read_text())
        if int(st.get("season", 0)) == season and st.get("week"):
            return int(st["week"])
    except Exception:  # noqa: BLE001 - no saved state: use the lines file
        pass
    weeks = [int(r["week"]) for r in _posted(str(DATA / f"lines_{season}.csv"))]
    return max(weeks) if weeks else None


def nfelo_status(season: int, decision: int | None = None, elo: dict | None = None,
                 now: datetime | None = None) -> dict:
    """Age of the saved nfelo ratings against the decision week.

    nfelo's snapshot rows for week N are each team's rating entering week N,
    so ratings are current for decision week N when their week is >= N.
    Older ratings miss the results since; `stale` is True and `text` says so."""
    elo = load_nfelo(season) if elo is None else elo
    decision = decision_week(season) if decision is None else decision
    if not elo:
        return {"available": False, "stale": None, "ratings_week": None, "retrieved_at": None,
                "decision_week": decision, "age_days": None,
                "text": "no nfelo snapshot (margin from the lines fit; refresh_week saves one)"}
    retrieved = elo.get("retrieved_at")
    age = None
    if retrieved:
        try:
            dt = datetime.fromisoformat(retrieved.replace("Z", "+00:00"))
            age = round(((now or datetime.now(timezone.utc)) - dt).total_seconds() / 86400, 1)
        except ValueError:
            age = None
    wk = elo.get("week")
    stale = bool(decision and wk is not None and int(wk) < int(decision))
    text = f"nfelo ratings week {wk} retrieved {(retrieved or 'unknown')[:10]}"
    if stale:
        text += (f"; STALE for decision week {decision} ({int(decision) - int(wk)} week(s) of "
                 "results missing; run refresh_week)")
    return {"available": True, "stale": stale, "ratings_week": wk, "retrieved_at": retrieved,
            "decision_week": decision, "age_days": age, "text": text}


def forecast_label(status: dict) -> str:
    """The label every forecast carries: never 'line', always the ratings date."""
    if not status.get("available"):
        return LABEL_NO_NFELO
    return (f"{LABEL} (nfelo wk{status['ratings_week']}, retrieved "
            f"{(status.get('retrieved_at') or 'unknown')[:10]}{', STALE' if status.get('stale') else ''})")


def _posted(path: str) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    with p.open(newline="") as f:
        return [r for r in csv.DictReader(f) if r.get("imp_own") not in ("", None)]


@lru_cache(maxsize=64)
def _fit(path: str, before_week: int, stamp: float) -> dict | None:
    import numpy as np
    rows = [r for r in _posted(path) if int(r["week"]) < before_week]
    if not rows:
        return None
    teams = sorted({r["team"] for r in rows} | {r["opp"] for r in rows})
    ix, n = {t: i for i, t in enumerate(teams)}, len(teams)
    cutoff = max(int(r["week"]) for r in rows)
    X = np.zeros((len(rows), 2 * n + 2))
    y = np.array([float(r["imp_own"]) for r in rows])
    w = np.array([0.5 ** ((cutoff - int(r["week"])) / HALF_LIFE) for r in rows])
    for k, r in enumerate(rows):
        X[k, 0] = 1
        X[k, 1] = 1 if str(r["home"]).lower() == "true" else 0
        X[k, 2 + ix[r["team"]]] = 1
        X[k, 2 + n + ix[r["opp"]]] = 1
    penalty = np.eye(2 * n + 2) * RIDGE
    penalty[0, 0] = penalty[1, 1] = 1e-6  # ~unpenalised; keeps one-week fits solvable
    beta = np.linalg.solve(X.T @ (X * w[:, None]) + penalty, X.T @ (w * y))
    return {"mu": float(beta[0]), "home": float(beta[1]), "through_week": cutoff,
            "off": {t: float(beta[2 + i]) for t, i in ix.items()},
            "def": {t: float(beta[2 + n + i]) for t, i in ix.items()}}


def fit(season: int, before_week: int) -> dict | None:
    """Offence/defence effects from every line posted before `before_week`."""
    p = DATA / f"lines_{season}.csv"
    return _fit(str(p), before_week, p.stat().st_mtime_ns if p.exists() else 0)


def forecast(season: int, week: int, team: str, opp: str, home: bool,
             elo: dict | None = None, decision: int | None = None) -> tuple[float, float, str] | None:
    """(own, opponent, label) for a game with no posted line, or None
    before any line of the season has been posted.

    The fit uses lines posted before `week`. A week earlier than every posted
    line (a gap in the lines file) uses all of this season's lines instead of
    returning None: once the season has a line, the August prior is never
    the answer. The label starts with "forecast" and names the nfelo date."""
    f = fit(season, week) or fit(season, 99)
    if f is None:
        return None

    def side(t, o, at_home):
        return f["mu"] + f["home"] * at_home + f["off"].get(t, 0.0) + f["def"].get(o, 0.0)

    own, against = side(team, opp, home), side(opp, team, not home)
    elo = load_nfelo(season) if elo is None else elo
    r = (elo or {}).get("ratings", {})
    if team in r and opp in r:
        hfa = elo.get("hfa_elo", DEFAULT_HFA_ELO)
        margin = (r[team] - r[opp] + (hfa if home else -hfa)) / ELO_PER_POINT
        total = own + against
        own, against = (total + margin) / 2, (total - margin) / 2
        label = forecast_label(nfelo_status(season, decision, elo))
    else:
        label = LABEL_NO_NFELO
    return round(own, 1), round(against, 1), label
