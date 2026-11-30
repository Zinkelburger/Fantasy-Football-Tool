"""Market-implied projections from The Odds API (free tier, key in .env).

Commands:

  market_implied.py snapshot
      Save a dated, credential-free NFL spreads/totals response in the
      weekly cache (2 credits, US region). Coverage depends on posted
      markets; this does not guarantee a full-season set of lines.

  market_implied.py season [snapshot.json]
      Each August the full schedule has spreads/totals/h2h from ~9
      books. Consensus (median) lines -> implied team totals per game
      -> the market's team scoring environment for season S, TODAY —
      the live version of the preseason win-total prior that finding
      26 found beats every stat-based signal (0.458 vs 0.421 for lag
      PF), and that the historical dataset only covered through 2022.
      Writes data/market/implied_<S>.csv, where S is the NFL season of
      the games themselves (year of the earliest kickoff; a Jan/Feb
      kickoff belongs to the previous season). It warns when S differs
      from the draft board's season (data/ranks/SOURCES.json), the
      season site/build_site.py looks the file up by. Without a
      snapshot file, fetches fresh (costs 3 credits of the 500/month).
      Preseason only: AGENTS.md forbids using implied_<S> once the
      season has posted weekly lines. Refuses (exit 1, nothing written)
      when the lines cover fewer than 200 games or fewer games than the
      existing implied_<S>.csv; --force overrides.

  market_implied.py props
      In-season weekly tool (props post during game week; empty in
      August). Fetches player props for this week's games and converts
      to implied fantasy points under LEAGUE scoring (STD: receptions
      are worthless, so markets = pass yds/TDs, rush yds, rec yds,
      anytime TD). Yard lines ~ medians -> pts directly; anytime-TD
      odds -> devigged prob -> expected TDs ~ 1.15 * p. Budget: 5
      markets x ~16 games = ~80 credits/week, fits free tier.
      Output: data/market/props_implied_wkN.csv for comparison against
      the weekly model (finding 26's M4) — the paper-trade plan.

Historical odds (the backtest we'd want) are locked to paid plans
(~$30/mo for 20k credits; a 3-week props backtest ~ 2-3k credits).
"""
import json
import os
import sys
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
MKT = ROOT / "data" / "market"
BASE = "https://api.the-odds-api.com/v4"
SPORT = "americanfootball_nfl"
PROP_MARKETS = ("player_pass_yds,player_pass_tds,player_rush_yds,"
                "player_reception_yds,player_anytime_td")


def api_key():
    key = os.environ.get("ODDS_API_KEY")
    if key:
        return key
    # Same precedence as the weekly engine, without printing secrets.
    for path in (ROOT.parent / "weekly" / ".env", ROOT / ".env"):
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            k, sep, value = line.strip().partition("=")
            if sep and k.strip() == "ODDS_API_KEY":
                value = value.strip().strip('"').strip("'")
                if value:
                    return value
    raise SystemExit("Set ODDS_API_KEY in environment or an ignored engine .env")


def get(path, *, save_snapshot=False, **params):
    q = urllib.parse.urlencode(dict(params, apiKey=api_key()))
    try:
        with urllib.request.urlopen(f"{BASE}/{path}?{q}", timeout=30) as r:
            data = json.load(r)
            usage = {k: r.headers.get(k) for k in
                     ("x-requests-remaining", "x-requests-used", "x-requests-last")}
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Odds API HTTP {e.code}; request URL withheld") from None
    except Exception as e:
        raise SystemExit(f"Odds API failed ({type(e).__name__}); request URL withheld") from None
    print(f"  [credits remaining: {usage['x-requests-remaining']}; "
          f"request cost: {usage['x-requests-last']}]", file=sys.stderr)
    if save_snapshot:
        now = datetime.now(timezone.utc)
        cache = ROOT.parent / "weekly" / "cache" / "odds-api-audit"
        cache.mkdir(parents=True, exist_ok=True)
        dest = cache / f"{now:%Y-%m-%dT%H%M%S%fZ}-nfl-odds.json"
        with dest.open("x") as f:
            json.dump(dict(fetched_at=now.isoformat(), endpoint=f"{BASE}/{path}",
                           params=params, usage=usage, data=data), f, indent=2)
        print(f"Snapshot: {dest}")
    return data


def devig(p_a, p_b):
    return p_a / (p_a + p_b)


def american_prob(o):
    return 100 / (o + 100) if o > 0 else -o / (-o + 100)


def nfl_season(kickoffs):
    """NFL season of a set of ISO kickoff times: the year of the
    earliest one, minus one if it falls in January-February (playoffs
    belong to the season that started the previous September)."""
    first = min(kickoffs)
    year, month = int(first[:4]), int(first[5:7])
    return year - 1 if month <= 2 else year


def board_season():
    sys.path.insert(0, str(ROOT.parent))                # engine/
    import draft_board as dbd
    return dbd.board_season(dbd.load_rank_sources(
        str(ROOT.parent.parent / "data" / "ranks")))


MIN_SEASON_GAMES = 200   # a full regular season is 272; partial books post ~250+


def coverage_guard(dst, n_games, force=False, minimum=MIN_SEASON_GAMES):
    """Refuse to write a season file from too few games: fewer than
    `minimum`, or fewer than the file already on disk covers (its games
    column summed over teams, halved). Returns None to proceed, else the
    reason. A single-week odds snapshot is about 16 games."""
    if force:
        return None
    if n_games < minimum:
        return (f"only {n_games} games with consensus lines (< {minimum}); "
                f"{dst.name} is a full-season preseason prior")
    if dst.exists():
        try:
            have = pd.read_csv(dst)["games"].sum() / 2
        except Exception:                 # noqa: BLE001 - unreadable = no guard
            have = 0
        if n_games < have:
            return (f"{n_games} games would replace {dst.name}, which covers "
                    f"{have:g}")
    return None


def season(snapshot=None, force=False):
    if snapshot:
        with open(snapshot) as f:
            events = json.load(f)
        if isinstance(events, dict):
            events = events["data"]
    else:
        events = get(f"sports/{SPORT}/odds", regions="us",
                     markets="h2h,spreads,totals", oddsFormat="american")
    rows = []
    for e in events:
        home, away = e["home_team"], e["away_team"]
        spreads, totals, ph, pa = [], [], [], []
        for b in e["bookmakers"]:
            for m in b["markets"]:
                if m["key"] == "spreads":
                    for o in m["outcomes"]:
                        if o["name"] == home:
                            spreads.append(o["point"])
                elif m["key"] == "totals":
                    totals.append(m["outcomes"][0]["point"])
                elif m["key"] == "h2h":
                    probs = {o["name"]: american_prob(o["price"])
                             for o in m["outcomes"]}
                    if home in probs and away in probs:
                        ph.append(devig(probs[home], probs[away]))
        if not spreads or not totals:
            continue
        sp, tot = median(spreads), median(totals)
        wp = median(ph) if ph else 0.5
        rows.append((e["commence_time"][:10], home, away,
                     tot / 2 - sp / 2, tot / 2 + sp / 2, wp))
    g = pd.DataFrame(rows, columns=["date", "home", "away",
                                    "imp_home", "imp_away", "wp_home"])
    print(f"{len(g)} games with consensus lines")
    if g.empty:
        raise SystemExit("no games with both spreads and totals: nothing written")
    team = {}
    for r in g.itertuples():
        for t, pts, opp, w in ((r.home, r.imp_home, r.imp_away, r.wp_home),
                               (r.away, r.imp_away, r.imp_home, 1 - r.wp_home)):
            d = team.setdefault(t, {"pts": [], "opp": [], "w": []})
            d["pts"].append(pts); d["opp"].append(opp); d["w"].append(w)
    out = pd.DataFrame([
        dict(team=t, games=len(d["pts"]),
             imp_ppg=np.mean(d["pts"]), imp_opp_ppg=np.mean(d["opp"]),
             imp_wins=np.sum(d["w"]))
        for t, d in team.items()]).sort_values("imp_ppg", ascending=False)
    yr = nfl_season(list(g.date))
    board = board_season()
    if board and board != yr:
        print(f"WARNING: these lines are for the {yr} season but the draft "
              f"board is {board}; site/build_site.py reads implied_{board}.csv")
    dst = MKT / f"implied_{yr}.csv"
    why = coverage_guard(dst, len(g), force)
    if why:
        raise SystemExit(f"refusing to write: {why}. Nothing written "
                         "(pass --force to override).")
    out.to_csv(dst, index=False)
    print(f"\nmarket-implied {yr} environment (top 8 / bottom 5):")
    for r in out.head(8).itertuples():
        print(f"  {r.team:24s} {r.imp_ppg:5.1f} implied ppg   "
              f"{r.imp_wins:4.1f} wins")
    print("  ...")
    for r in out.tail(5).itertuples():
        print(f"  {r.team:24s} {r.imp_ppg:5.1f} implied ppg   "
              f"{r.imp_wins:4.1f} wins")
    print(f"\n-> {dst}")


def props():
    events = get(f"sports/{SPORT}/events", )
    soon = [e for e in events][:16]
    rows = []
    for e in soon:
        od = get(f"sports/{SPORT}/events/{e['id']}/odds", regions="us",
                 markets=PROP_MARKETS, oddsFormat="american")
        lines = {}
        for b in od.get("bookmakers", []):
            for m in b["markets"]:
                for o in m["outcomes"]:
                    key = (o.get("description", o["name"]), m["key"])
                    lines.setdefault(key, []).append(
                        (o.get("point"), o["price"], o["name"]))
        players = {}
        for (player, mkt), vals in lines.items():
            d = players.setdefault(player, {})
            if mkt == "player_anytime_td":
                probs = [american_prob(p) for _, p, _ in vals]
                d["e_td"] = 1.15 * (np.mean(probs) * 0.93)  # devig approx
            else:
                pts = [pt for pt, _, side in vals
                       if pt is not None and side == "Over"]
                if pts:
                    d[mkt] = median(pts)
        for player, d in players.items():
            fp = (d.get("player_pass_yds", 0) / 25
                  + d.get("player_pass_tds", 0) * 4
                  + d.get("player_rush_yds", 0) / 10
                  + d.get("player_reception_yds", 0) / 10
                  + d.get("e_td", 0) * 6)
            if fp > 0:
                rows.append(dict(game=f"{e['away_team']}@{e['home_team']}",
                                 player=player, implied_fp=round(fp, 1),
                                 **{k: v for k, v in d.items()}))
    if not rows:
        print("no props posted yet (books post them during game week)")
        return
    out = pd.DataFrame(rows).sort_values("implied_fp", ascending=False)
    wk = out_path = MKT / "props_implied_latest.csv"
    out.to_csv(out_path, index=False)
    print(f"{len(out)} players with implied fantasy points -> {wk}")
    print(out.head(15).to_string(index=False))


if __name__ == "__main__":
    argv = [a for a in sys.argv[1:] if a != "--force"]
    mode = argv[0] if argv else "season"
    if mode == "season":
        season(argv[1] if len(argv) > 1 else None, force="--force" in sys.argv)
    elif mode == "props":
        props()
    elif mode == "snapshot":
        events = get(f"sports/{SPORT}/odds", save_snapshot=True,
                     regions="us", markets="spreads,totals", oddsFormat="american")
        dates = sorted(e["commence_time"] for e in events)
        print(f"{len(events)} events; " +
              (f"{dates[0]} through {dates[-1]}" if dates else "no posted lines"))
    else:
        raise SystemExit("Usage: market_implied.py season [snapshot.json] [--force] | props | snapshot")
