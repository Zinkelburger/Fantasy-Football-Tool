# Do preseason player props beat ADP? Not testable yet

Written 2026-12-21. No props data has been collected or looked at.

**Why not now.** Looked for: three or more seasons with 40 or more players each, from
an openly licensed dataset or articles whose terms allow it. Found none. The Odds API has no
season-long player markets. Articles list a few picks each, and the largest count
found (155 yardage props for 2021, one book) gives totals without players or lines.
One season would not be a test.

**What it takes** (`props_power.py`, noise measured on 2,058 drafted player-seasons,
2014-2025, standard scoring; 80% power). These are minimums: they use normal,
not small-sample, cutoffs.

| True partial rank correlation beyond ADP | A same-price pair is called right | Seasons at 120 players | at 80 | at 40 |
|---|---|---|---|---|
| .05 | 51.6% | 34 | 49 | 99 |
| .10 | 53.2% | 9 | 13 | 25 |
| .15 | 54.8% | 4 | 6 | 11 |
| .20 | 56.4% | 3 | 3 | 6 |

For scale, last season's points add .06 beyond ADP.

**Collection, August 2027.** Between August 25 and the first kickoff, on one day:

- One named US book, read by a person and typed in. No scraping: check that book's
  terms first. Every quarterback, back, receiver and tight end with a line, about
  120 players, not only interesting ones.
- One CSV row per line: `season,captured_at,book,player,team,pos,stat,line,over_price,under_price`.
  Stats: passing yards and touchdowns, rushing yards, receiving yards, receptions,
  rushing-plus-receiving touchdowns. A stat with no line gets no row.
- Save Fantasy Football Calculator ADP the same day.
- Keep the file private unless the book's terms allow more; publish aggregates.

**Test, fixed now.** Lines become fantasy points with standard weights, and a player
missing a yardage line for his main role is left out and counted. Season points are
weeks 1-17; a player who never plays scores zero.

1. Primary: partial rank correlation of prop points with season points given ADP,
   within position, pooled, with an interval over seasons.
2. Same-position pairs within six ADP slots: how often the higher prop total wins.
3. Plain rank correlation of each with season points, by season.

Props "beat ADP" only if the interval for (1) excludes zero after at least four
seasons and at least three quarters of them are positive. Until then report
"collecting, season N of 4". Buying SportsDataIO's archive (futures from 2020) could
shorten the wait if it holds these lines; ask before paying.
