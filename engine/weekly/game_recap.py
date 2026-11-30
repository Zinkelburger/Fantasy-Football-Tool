"""What happened in one finished game, from nflverse play-by-play.

The facts a fantasy question about a past game usually turns on, read
from the saved play-by-play (cache/pbp_<season>.parquet) with no
network and no judgment:

  - score by quarter and the pregame line it was played against;
  - each side's run/pass split, sacks taken and giveaways;
  - every quarterback who dropped back, when he first did and what the
    score was then (a backup appearing down 30 in the fourth is mop-up,
    one appearing in the second quarter of a close game is not);
  - rushing and receiving leaders;
  - the plays that move fantasy and D/ST scoring, in game order:
    touchdowns, interceptions, lost fumbles, muffed punts, blocked kicks,
    return and defensive scores, safeties, missed kicks, and every play
    whose description says a player was injured.

It does not say why anything happened (a coach's decision, an injury's
severity). That narrative is what the postgame threads and news are for,
and the tool hands back the exact searches for them.

    python game_recap.py CAR 7          # the current season (nfl_state) by default
"""
from __future__ import annotations

import argparse
import sys
import re

import polars as pl

INJURY = re.compile(r"(\b[A-Z]{2,3}-\d+-[A-Z][\w.'-]+) (?:was|has been) injured", re.I)


def _int(v) -> int:
    return int(v) if v is not None else 0


def game_plays(pbp: pl.DataFrame, team: str, week: int) -> pl.DataFrame:
    """Every play of `team`'s regular-season game in `week`, in order."""
    g = pbp.filter((pl.col("week") == week) & (pl.col("season_type") == "REG")
                   & ((pl.col("home_team") == team) | (pl.col("away_team") == team)))
    return g.sort("play_id") if "play_id" in g.columns else g


def clock(r: dict) -> str:
    return f"Q{_int(r.get('qtr'))} {r.get('time') or '?'}"


def score_by_quarter(g: pl.DataFrame) -> dict:
    """{home: [q1..], away: [q1..], home_final, away_final} from running totals."""
    home, away = [], []
    prev_h = prev_a = 0
    for q in sorted({_int(x) for x in g["qtr"].drop_nulls().to_list()}):
        rows = g.filter(pl.col("qtr") == q)
        h = _int(rows["total_home_score"].max())
        a = _int(rows["total_away_score"].max())
        home.append(h - prev_h)
        away.append(a - prev_a)
        prev_h, prev_a = h, a
    return {"home": home, "away": away, "home_final": prev_h, "away_final": prev_a}


def side(g: pl.DataFrame, team: str) -> dict:
    """One offence: plays, run/pass split, sacks, giveaways, QBs and leaders."""
    o = g.filter(pl.col("posteam") == team)
    snaps = o.filter((pl.col("rush_attempt") == 1) | (pl.col("qb_dropback") == 1))
    rushes = o.filter((pl.col("rush_attempt") == 1) & (pl.col("qb_scramble") != 1))
    qbs = []
    drop = o.filter((pl.col("qb_dropback") == 1) & pl.col("passer_player_name").is_not_null())
    for name in drop["passer_player_name"].unique(maintain_order=True).to_list():
        mine = drop.filter(pl.col("passer_player_name") == name)
        first = mine.row(0, named=True)
        att = mine.filter(pl.col("pass_attempt") == 1)
        qbs.append({"name": name, "dropbacks": mine.height,
                    "completions": _int(att["complete_pass"].sum()),
                    "attempts": att.filter(pl.col("sack") != 1).height,
                    "yards": _int(att["passing_yards"].sum()),
                    "tds": _int(att["pass_touchdown"].sum()),
                    "ints": _int(att["interception"].sum()),
                    "sacks": _int(mine["sack"].sum()),
                    "first_seen": clock(first),
                    "score_then": _int(first.get("score_differential"))})
    rush_lead = (o.filter(pl.col("rush_attempt") == 1).drop_nulls("rusher_player_name")
                 .group_by("rusher_player_name")
                 .agg(pl.len().alias("carries"), pl.col("rushing_yards").sum().alias("yards"),
                      pl.col("rush_touchdown").sum().alias("tds"))
                 .sort(["carries", "yards"], descending=True).head(3))
    rec_lead = (o.filter(pl.col("pass_attempt") == 1).drop_nulls("receiver_player_name")
                .group_by("receiver_player_name")
                .agg(pl.len().alias("targets"), pl.col("complete_pass").sum().alias("rec"),
                     pl.col("receiving_yards").sum().alias("yards") if "receiving_yards" in o.columns
                     else pl.col("passing_yards").sum().alias("yards"),
                     pl.col("pass_touchdown").sum().alias("tds"))
                .sort(["targets", "yards"], descending=True).head(4))
    return {"team": team, "plays": snaps.height, "designed_runs": rushes.height,
            "dropbacks": o.filter(pl.col("qb_dropback") == 1).height,
            "sacks_taken": _int(o["sack"].sum()),
            "interceptions": _int(o["interception"].sum()),
            "fumbles_lost": _int(snaps["fumble_lost"].sum()),
            # Muffs are charged to the receiving side, which nflverse lists as defteam.
            "muffs_lost": g.filter((pl.col("defteam") == team) & (pl.col("fumble_lost") == 1)
                                   & pl.col("desc").str.contains("MUFF")).height,
            "qbs": qbs,
            "rushing": [{"name": r["rusher_player_name"], "carries": _int(r["carries"]),
                         "yards": _int(r["yards"]), "tds": _int(r["tds"])} for r in rush_lead.iter_rows(named=True)],
            "receiving": [{"name": r["receiver_player_name"], "targets": _int(r["targets"]), "rec": _int(r["rec"]),
                           "yards": _int(r["yards"]), "tds": _int(r["tds"])} for r in rec_lead.iter_rows(named=True)]}


def key_plays(g: pl.DataFrame) -> list[dict]:
    """Plays that change fantasy or D/ST scoring, in game order, with why."""
    out = []
    for r in g.iter_rows(named=True):
        desc = r.get("desc") or ""
        tags = []
        if r.get("return_touchdown") == 1 or (r.get("touchdown") == 1 and r.get("td_team")
                                               and r.get("td_team") != r.get("posteam")):
            tags.append(f"{r.get('td_team')} defensive/return TD")
        elif r.get("touchdown") == 1:
            tags.append(f"{r.get('td_team')} TD")
        if r.get("interception") == 1:
            tags.append(f"{r.get('posteam')} INT thrown")
        if r.get("fumble_lost") == 1:
            tags.append("lost fumble")
        if "MUFF" in desc:
            tags.append("muffed punt/kick")
        if r.get("punt_blocked") == 1 or "BLOCKED" in desc:
            tags.append("blocked kick")
        if r.get("defensive_two_point_conv") == 1:
            tags.append("defensive two-point return")
        if r.get("safety") == 1:
            tags.append("safety")
        if r.get("field_goal_result") in ("missed", "blocked"):
            tags.append(f"FG {r['field_goal_result']}")
        if r.get("extra_point_result") in ("failed", "blocked"):
            tags.append(f"XP {r['extra_point_result']}")
        hurt = INJURY.findall(desc)
        if hurt:
            tags.append("injury: " + ", ".join(hurt))
        if tags:
            out.append({"when": clock(r), "offence": r.get("posteam"), "tags": tags,
                        "score_after": f"{r.get('away_team')} {_int(r.get('total_away_score'))}-"
                                       f"{_int(r.get('total_home_score'))} {r.get('home_team')}",
                        "desc": desc})
    return out


def recap(pbp: pl.DataFrame, team: str, week: int) -> dict | None:
    g = game_plays(pbp, team, week)
    if g.is_empty():
        return None
    first = g.row(0, named=True)
    home, away = first["home_team"], first["away_team"]
    return {"game_id": first.get("game_id"), "week": week, "home": home, "away": away,
            "score": score_by_quarter(g),
            "sides": {t: side(g, t) for t in (away, home)},
            "key_plays": key_plays(g)}


def text(r: dict, line: dict | None = None) -> str:
    s, home, away = r["score"], r["home"], r["away"]
    out = [f"{away} @ {home}, week {r['week']}: final {away} {s['away_final']} - {s['home_final']} {home}",
           f"  by quarter: {away} {'/'.join(map(str, s['away']))}; {home} {'/'.join(map(str, s['home']))}"]
    if line:
        out.append(f"  pregame line: {line}")
    for t in (away, home):
        x = r["sides"][t]
        out.append(f"{t} offence: {x['plays']} plays, {x['designed_runs']} designed runs, {x['dropbacks']} dropbacks, "
                   f"{x['sacks_taken']} sacks taken, {x['interceptions']} INT, {x['fumbles_lost']} fumbles lost"
                   + (f"; special teams lost {x['muffs_lost']} muffed kick(s)" if x["muffs_lost"] else ""))
        for q in x["qbs"]:
            lead = q["score_then"]
            out.append(f"  QB {q['name']}: {q['completions']}/{q['attempts']}, {q['yards']} yds, {q['tds']} TD, "
                       f"{q['ints']} INT, {q['sacks']} sacks, {q['dropbacks']} dropbacks; first dropback {q['first_seen']} "
                       f"with {t} {'up' if lead > 0 else 'down' if lead < 0 else 'tied'}"
                       + (f" {abs(lead)}" if lead else ""))
        out.append("  rushing: " + "; ".join(f"{p['name']} {p['carries']}-{p['yards']}" + (f", {p['tds']} TD" if p["tds"] else "")
                                            for p in x["rushing"]))
        out.append("  receiving (targets-rec-yds): " + "; ".join(
            f"{p['name']} {p['targets']}-{p['rec']}-{p['yards']}" + (f", {p['tds']} TD" if p["tds"] else "")
            for p in x["receiving"]))
    out.append("Key plays (TDs, turnovers, muffs, blocks, return scores, missed kicks, injuries):")
    for k in r["key_plays"]:
        out.append(f"  {k['when']} [{', '.join(k['tags'])}] {k['score_after']}: {k['desc'][:220]}")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("team")
    ap.add_argument("week", type=int)
    ap.add_argument("--season", type=int, default=0, help="default: the current season (nfl_state)")
    a = ap.parse_args(argv)
    from common import CACHE, current_season
    season = a.season or current_season()
    path = CACHE / f"pbp_{season}.parquet"
    if not path.exists():
        sys.exit(f"no {season} play-by-play cached ({path.name}); fetch it (nfl_data.pbp({season}, refresh=True)) "
                 "-- another season's file is never used")
    r = recap(pl.read_parquet(path), a.team.upper(), a.week)
    print(text(r) if r else "no play-by-play for that game")
    return 0


if __name__ == "__main__":
    sys.exit(main())
