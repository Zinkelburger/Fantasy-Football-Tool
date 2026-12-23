"""Which team was a drafted player on that summer? Every season, from rosters, no hand list.

    ../../.venv-league-sim/bin/python -m simfl.summer_teams                 # from engine/league-sim; all saved boards
    ../../.venv-league-sim/bin/python -m simfl.summer_teams --season 2027   # one season, before the draft too

The saved price files (data/adp_*.json) name the team a man had when the file was downloaded, often
months after the draft: 2022's said SF for Christian McCaffrey, a Panther until October. This writes

- `team` in every price file: his team in week 1 (or the first week, up to 6, that lists him). The file's own value is kept as `team_later`.
- data/summer_teams.json: {season: {name: [week 1 team, earlier team]}}. The second is where he ended
  the season before, or was traded from that summer, when it is another team: posts of June may be in
  that team's subreddit (Dalvin Cook 2023, MIN until June, NYJ from August).

Not covered: a man signed in spring and cut in August by a team he was never on in a season. Names no
roster has are printed and keep the file's team. A season without a week 1 yet uses the live board.
"""
import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

from .data import DATA_DIR, norm_name

OUT = DATA_DIR / "summer_teams.json"
RANKS = DATA_DIR.parents[2] / "data" / "ranks"
SKILL = ("QB", "RB", "WR", "TE")
# One code a franchise, in the spelling of the pool and of reddit-scraper/sources.py.
CANON = {"JAX": "JAC", "LA": "LAR", "STL": "LAR", "SL": "LAR", "WSH": "WAS", "OAK": "LV", "LVR": "LV", "SD": "LAC", "SDG": "LAC", "ARZ": "ARI",
         "BLT": "BAL", "CLV": "CLE", "HST": "HOU", "GBP": "GB", "GNB": "GB", "KCC": "KC", "NEP": "NE", "NWE": "NE", "NOS": "NO", "NOR": "NO", "SFO": "SF", "TBB": "TB", "TAM": "TB", "KAN": "KC"}

RENAMED = {"robbie chosen": "robby anderson"}      # the price files use today's name for every year


def canon(t):
    return CANON.get(t or "", t or "")


class Rosters:
    """rows: (season, week, regular season?, team, full name, position)."""

    def __init__(self, rows, trades=()):
        self.first, self.last, week = defaultdict(list), {}, {}
        for s, w, reg, t, n, p in sorted(r for r in rows if r[3] and r[4]):
            k = (s, norm_name(n))
            if reg and w <= 6 and (k not in week or week[k] == w):   # a storm moved TB-MIA out of week 1 in 2017; a suspended man appears late
                week[k] = w
                self.first[k].append((canon(t), p))
            self.last.setdefault(k, {})[p] = canon(t)
        self.left = defaultdict(list)
        for s, day, gave, n in trades:
            if f"{s}-06-01" <= str(day)[:10] <= f"{s}-09-15" and n:
                self.left[(s, norm_name(n))].append(canon(gave))

    def _pick(self, found, pos):
        """The man at his drafted position; else the only one of that name."""
        same = {t for t, p in found if p == pos}
        every = {t for t, _ in found}
        return next(iter(same)) if len(same) == 1 else next(iter(every)) if len(every) == 1 and not same else None

    def names(self, season, name, pos):
        """His roster name: as given, or the one man at that position with his surname and first letter
        (Kenny / Kenneth Gainwell)."""
        n = norm_name(name)
        n = RENAMED.get(n, n) if (season, n) not in self.first else n
        if (season, n) in self.first or " " not in n:
            return n
        first, sur = n.split(" ", 1)
        near = {k for s, k in self.first if s == season and k.endswith(" " + sur) and k[0] == first[0] and any(p == pos for _, p in self.first[(s, k)])}
        return near.pop() if len(near) == 1 else n

    def teams(self, season, name, pos, live=None):
        """[team at the draft, earlier team if another], or [] when no roster has him."""
        n = self.names(season, name, pos)
        now = canon(live) if live else self._pick(self.first.get((season, n), ()), pos)
        if not now:
            return []
        old = self.last.get((season - 1, n), {})
        old = old.get(pos) or (next(iter(old.values())) if len(old) == 1 else None)
        return list(dict.fromkeys([now, *(t for t in [old, *self.left.get((season, n), ())] if t)]))


def download(seasons):
    import nflreadpy as nfl
    import polars as pl
    have = [s for s in range(min(seasons) - 1, max(seasons) + 1) if s <= nfl.get_current_season(roster=True)]
    d = nfl.load_rosters_weekly(have).select("season", "week", pl.col("game_type") == "REG", "team", "full_name", "position")
    t = nfl.load_trades().filter(pl.col("pfr_name").is_not_null()).select("season", "trade_date", "gave", "pfr_name")
    return Rosters(d.iter_rows(), t.iter_rows())


def live_board(season):
    src = json.loads((RANKS / "SOURCES.json").read_text())
    if src.get("season") != season:
        return []
    return [(r["Player"], re.sub(r"\d", "", r["POS"]), r["Team"]) for r in csv.DictReader((RANKS / "std_with_depth.csv").open(encoding="utf-8-sig"))]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--season", type=int)
    a = ap.parse_args()
    files = defaultdict(list)
    for f in sorted(DATA_DIR.glob("adp_*.json")):
        m = re.fullmatch(r"adp_(?:[a-z-]+_)?(20\d\d)\.json", f.name)
        if m and a.season in (None, int(m[1])):
            files[int(m[1])].append(f)
    now = json.loads((RANKS / "SOURCES.json").read_text()).get("season")
    seasons = sorted({*files, *([now] if a.season in (None, now) else [])})
    R, out = download(seasons), json.loads(OUT.read_text()) if OUT.exists() else {}
    for s in seasons:
        men, lost, fixed = {}, [], 0
        for f in files[s]:
            rows = json.loads(f.read_text())
            spelled = {canon(r.get("team_later", r.get("team"))): r.get("team_later", r.get("team")) for r in rows}   # this file's own code for each team
            for r in rows:
                got = R.teams(s, r["name"], r["pos"])
                if not got:
                    lost.append(r["name"])
                    continue
                if r["pos"] in SKILL:
                    men[r["name"]] = got
                if r.get("team") != spelled.get(got[0], got[0]):
                    r["team_later"], r["team"] = r.get("team_later", r.get("team")), spelled.get(got[0], got[0])
                    fixed += 1
            f.write_text(json.dumps(rows, indent=1))
        if not files[s]:
            for n, pos, t in live_board(s):
                if pos in SKILL:
                    men[n] = R.teams(s, n, pos) or R.teams(s, n, pos, live=t)
        out[str(s)] = dict(sorted((n, t) for n, t in men.items() if t))
        print(f"{s}: {len(men)} players, {sum(len(t) > 1 for t in men.values())} came from another team, {fixed} teams corrected in {len(files[s])} files"
              + (f"; on no roster, left as they were: {', '.join(sorted(set(lost)))}" if lost else ""))
    OUT.write_text(json.dumps(dict(sorted(out.items())), indent=0))


if __name__ == "__main__":
    main()
