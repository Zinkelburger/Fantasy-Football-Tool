# What would win more games in 2027 (2026-12-21)

**Short answer: nothing in this repo is worth a large, proven number of points.** Results here are mostly which
drafted players stay healthy and break out, plus the schedule. The useful decisions fit on one screen.

Rules were written in the header of `levers.py` before results, with dated amendments. All 43 findings are sorted
in `triage.csv`: 5 keep, 25 reference, 13 retire. All numbers are in `out/levers.json`.

## Where the points are

Regular seasons. 10 points a season is about 0.14 wins. "Real" compares a rule with what this league's teams
actually started: 2024-26, 36 team-seasons, every lineup matching ESPN's official score.

| # | lever | size a season | who controls it | verdict |
|---|---|---|---|---|
| 1 | How your drafted players turn out | 86% [69, 110] of the gap between teams; 1 SD = 125 pts, 1.7 wins | mostly luck | No draft habit tracked winning in nine seasons |
| 2 | Schedule luck | 1 SD = 1.5 wins; the owner was +2.1, +2.4, then -1.6 | nobody | Cannot be fixed |
| 3 | Taking the next player on the board | about 1.4 wins against a drafter who ignores the list (simulator) | you | Already done. Extra draft rules: none distinguishable from zero |
| 4 | Defense by opponent implied total | +44 [25, 64] pts against holding a top-12 defense (proxy, 2018-26); **+9 [-8, +27] against what the league really starts** | you | Keep doing it. Little left to gain |
| 5 | Filling bye and injury holes | +30 [25, 35] pts against never using waivers (simulator); left undone by the owner: 0, 0, 27 pts | you | Keep. The lineup check covers it |
| 6 | Kicker by own implied total | **-9 [-27, +9] pts**; the owner's three seasons -37, -28, +44 | you | No gain shown. 2026's -40 at K is not evidence of a habit to fix |
| 7 | Streaming tight ends off waivers | **-25 [-34, -16] pts** (seasons: -19, -38, -18) | you | Do not. Start the best one you own |
| 8 | Start/sit by expert consensus | **-7 [-15, +1] pts** league; owner -12 [-38, +14] | you | No gain over people's own choices. Use it to settle a coin flip |
| 9 | Number of pickups | Spearman with all-play +.06 [-.17, +.29] | you | Churn buys nothing |
| 10 | Injuries to the first six picks | Spearman -.33 [-.47, -.20] | nobody | Real, and not forecastable (findings 18, 38) |
| 11 | Trades | 10 in nine seasons | - | Too few to measure |
| 12 | Playoff-week schedule | not tested | - | Weekly matchups are worth about 1 pt at QB/RB (finding 26) |

Rows 4-8 use weeks as the unit (about 42), so they can miss season-to-season swings; only three seasons exist.

## The three questions

**(a) Kicker and defense.** In 2026 streaming would have added 44 points at K and 1 at DST. Over 2024-26 it would
have *lost* the owner 7 [-36, +22] at K and 9 [-36, +18] at DST. Neither differs from zero after Holm, for the
owner or the league. For 2018-23 ESPN no longer returns weekly rosters, so availability is a proxy there: the best
free defense beat the average owned one by 44 [25, 64]; the best free kicker by 6 [-5, +17].

**(b) Tight end.** The free tight end with the most recent targets scored 25 fewer points a season than the one
teams started (Holm p < .001; owner -20 [-43, +2]). By recent points: -32. By team total: -20. The 41 points
missing in 2026 were not on waivers under any of these rules (+9, +15, +22 that year).

**(c) Chance.** The owner's three seasons were 1st, 2nd and 8th by all-play; a random team averages that well 19%
of the time. Across 17 managers and nine seasons there is no manager effect (p = .76; year-to-year r = .17). Top-two
teams averaged .667 one year and .536 the next, and 5 of 15 fell below .500. The owner's 2026 was .472. So neither
the two great years nor the bad one shows a change in skill.

## What top teams did differently, 2018-26

- Seven choices were checked against all-play (RBs in rounds 1-4, first QB, TE, K and DST rounds, draft slot,
  pickups). None holds: the largest is a later defense, +.15 [-.01, +.32], Holm p = .48.
- What separates them is outcome. The top three got 115 [70, 159] more points from rounds 1-3, 43 [-2, 88] from
  rounds 4-8 and 29 [-62, 120] from the rest.
- In 2024-26, moves and lineup calls explained about none of the gap between teams (-3% and +1%).

## Summer data

| data | years | where | committed | for 2027 |
|---|---|---|---|---|
| Draft prices (FFC; 2025 from FantasyPros) | 2014-26 | `engine/league-sim/data/adp_*`, `data/ranks` | yes | refresh in August; free API |
| Weekly player stats | 2013-25 | `engine/league-sim/data/weekly_*` | yes | **2026 not added**; run the simfl fetch |
| Usage, injuries, contracts, rosters | 2017-26 | `engine/league-sim/data`, `market/` | yes | refresh from nflverse |
| Betting lines | 1999-2026 | `market/games.csv`, `data/weekly/lines_2026.csv` | yes | refresh from nflverse |
| Preseason totals, projection and marks boards | 2026 | `market/*_2026*` | yes | totals: rebuild; boards: retire |
| League drafts and settings | 2020-25 | `engine/league-sim/data/espn` | yes | see limits |
| League weekly rosters | 2024-26 | `engine/weekly/cache/league_history` | local only | **save each season before ESPN archives it** |
| Player notes (337) | 2026 | `data/notes` | yes | stale; do not carry over |
| Reddit corpus | 2026 | `engine/reddit-scraper/corpus` | local only | collect again |
| Expert ranks, weekly | 2026: 7 weeks; archive 2020-26 (PPR) | `data/weekly/ecr_*`; cache | local only | save every week |
| Forecasts, club reports, gems, usage | 2026 | `data/weather`, `data/weekly`, `data/gems` | yes | in-season jobs |

## What to show

**Draft day:** the board in order; what is left at each position by the pick after the pair; your roster and open
slots; the owner's own upside label and note. Nothing that says "no effect".

**Each week:** (1) lineup check: byes, Out/Doubtful, empty slots, kickoff order; (2) defenses you can actually get,
by opponent implied total; (3) holes in the next two weeks and who fills them; (4) at most three close calls, with
consensus rank, line and injury status; (5) weather flag, if any.

## Limits

- Three seasons of true lineups. The first run was void: ESPN returns final rosters for older seasons, and the
  official-score check caught it. The script now stops if any lineup fails to add up.
- Closing lines are used; real decisions use slightly older ones. "Available" means nobody else held the player
  that week or it was the team's own.
- The consensus archive is PPR and this league is standard. On the seven 2026 weeks with standard ranks the league
  figure is -0 (standard error 9) and the owner's +31, one team and seven weeks (`ecr_std_check.py`).
- The draft/moves/lineup split uses hindsight-best lineups. The simulator numbers in rows 3 and 5 are findings 32
  and 22, not reruns.

## Reproduce

```
P=.venv-league-sim/bin/python; D=research/win-plan-2027
nice $P $D/fetch_public.py; nice $P $D/fetch_private.py   # caches outside the repo
nice $P $D/levers.py; nice $P $D/ecr_std_check.py
```
