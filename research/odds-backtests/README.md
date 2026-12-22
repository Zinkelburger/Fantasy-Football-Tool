# Odds backtests

Design fixed first in [PREREGISTRATION.md](PREREGISTRATION.md). Brackets are 95%
intervals. Regular-season weeks 1-17, 2013 through week 15 of 2026.

## Defenses: Tuesday is good enough, and streaming beats holding

| 2013-2026 | Closing | Tuesday | 1 week early | 2 weeks | 3 weeks |
|---|---|---|---|---|---|
| Rank correlation with points | .296 | .285 | .274 | .271 | .264 |
| Points a week, best available | 8.1 | 7.9 | 7.4 | 7.0 | 7.0 |

The average drafted defense held all season scores 5.9.

- **Streaming on Tuesday's line beats holding by 2.0 points a week** [1.3, 2.7], in 12
  of 14 seasons. That is against holding an average drafted defense. Against what this
  league really started, the gain was only +9 [-8, +27] points **a season**
  ([win-plan-2027](../win-plan-2027/README.md)): not shown.
  With true Tuesday totals (2024-2026), against the same average: 2.2 [0.7, 3.9].
- **Waiting for Sunday's line gains nothing shown**: 0.2 [-0.4, 0.8] from the same pool.
  If three rivals take the best Tuesday options first, waiting costs 1.5 [0.5, 2.5].
  With one rival: 0.3 [-0.8, 1.3], not shown.
- **Stashing early beats holding but not Tuesday's first choice.** One week early:
  1.5 above holding [0.8, 2.3], 0.8 below Tuesday first choice [-0.0, 1.5]. Two or
  three weeks early: 1.2 below [about 0.3 to 2.1]. If three rivals go first on Tuesday,
  the one-week stash is 0.8 better [-0.1, 1.8]: not shown.

## Kickers: do not spend a claim

Closing .154, Tuesday .147. Streaming minus holding is 0.1 points a week [-0.5, 0.7],
8 of 14 seasons. No timing or stash comparison in the full sample is distinguishable
from zero.

## This season

`this_season.py` uses the lines this repo saved on Tuesdays (weeks 2-8 and 13).
Defenses: saved .244, closing .281. On the 20 teams experts ranked, over six weeks:
experts .094, our line .163. Kickers: .049 and .053. Eight weeks describe; they do not test.

## Limits

- "Tuesday" is nfelo's opening line. In 2026 it matched our saved Tuesday lines to
  within 0.0-0.6 on the spread. In 2013-2023 only the spread is an opening number; the
  total is the closing one, so the loss from choosing early is understated there.
- The 12 most-drafted defenses are treated as unavailable all season. In a real
  league some are dropped and some rivals stream, so the gain is an estimate.
- The early forecast uses the ratings of whoever actually started that week.
- The nfelo line columns belong to third parties: they stay in the cache.
- Many comparisons are printed. Only Tuesday streaming minus holding was named primary.

## Files

| File | What |
|---|---|
| `line_timing.py`, `.json` | everything above, by season |
| `this_season.py`, `.txt` | 2026 saved lines |
| `props_power.py`, `.json`, [PREREGISTRATION-PROPS.md](PREREGISTRATION-PROPS.md) | preseason props against ADP: not testable yet |
| `prop_shapes.py`, `.json` | yardage spreads used by `engine/weekly/prop_points.py` |

Inputs, saved in the gitignored `engine/weekly/cache/odds-backtests/`:
nflverse-data releases `stats_team/stats_team_week_YEAR` (2012-2026, as `team_YEAR.parquet`),
`schedules/games` and `stats_player/stats_player_week_2026` (as `k_2026.parquet`); nfelo
`output_data/nfelo_games.csv`; Fantasy Football Calculator's ADP API, standard,
12 teams (as `ffc_YEAR.json`).
