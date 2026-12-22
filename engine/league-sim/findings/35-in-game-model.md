# 35 — Live win probability: calibrated on two held-out seasons, no shrink needed

**Confidence: High** that the number is calibrated on realistic synthetic
matchups (1,800 matchups, 30 held-out weeks, 2025 and 2026). **Medium** for real
leagues: one league, 286 matchups. Rebuilt 2026-12-21; the first version's
conclusion ("every simulation is overconfident, shrink it 13%") was wrong about
the cause and is corrected below.

- Held out, matchups called 85 to 90% were won **88.0%** of the time. The old page
  said 87.6% and they won 90.0%; without its shrink, 87.5% and 85.6%.
- Calibration slope **1.02** (95% interval 0.94 to 1.12). 1 is honest, below 1 is
  overconfident. The old model was 0.84 unshrunk and 1.25 with the shrink.
- It beats the old page clearly and a plain normal curve narrowly, mostly while
  games are being played. Before kickoff all of them are equal.
- On the real league it cannot be told apart from the plain normal curve.

## The test

Rules were written first: `research/live-win-prob/PREREGISTRATION.md`. Fit on
2021-2024, parts chosen by leaving one of those seasons out, 2025 and 2026 scored
once. Scores at each clock reading are rebuilt from play-by-play under whole-point
standard scoring with K and steep D/ST tiers, and match ESPN's official score for
more than 99% of 5,143 real starters. Intervals resample whole weeks.

Log loss, lower is better. "Normal" is what most sites describe: projection times
share of game left, a bell curve, independent players. It and the old page get the
same pregame numbers as the new model.

| stage | n | score only | old page | normal | **new** | new minus normal (95%) |
|---|---|---|---|---|---|---|
| all stages | 18,849 | 0.4605 | 0.4492 | 0.4370 | **0.4333** | −0.0037 (−0.0055, −0.0019) |
| before kickoff | 1,800 | 0.6931 | 0.6689 | 0.6675 | 0.6680 | +0.0005 (−0.0006, 0.0016) |
| after Thursday | 1,800 | 0.6547 | 0.6287 | 0.6259 | 0.6261 | +0.0002 (−0.0009, 0.0015) |
| Sunday early, half | 1,800 | 0.5728 | 0.5551 | 0.5532 | **0.5478** | −0.0054 (−0.0099, −0.0012) |
| after Sunday early | 1,799 | 0.4551 | 0.4208 | 0.4087 | 0.4080 | −0.0007 (−0.0029, 0.0015) |
| Sunday late, half | 1,799 | 0.3763 | 0.3607 | 0.3471 | **0.3382** | −0.0089 (−0.0153, −0.0023) |
| after Sunday late | 1,721 | 0.2935 | 0.2817 | 0.2546 | 0.2537 | −0.0009 (−0.0052, 0.0030) |
| after Sunday night | 1,365 | 0.2247 | 0.2312 | 0.1974 | 0.1962 | −0.0011 (−0.0057, 0.0037) |
| Monday, half | 1,365 | 0.1584 | 0.1878 | 0.1466 | **0.1343** | −0.0123 (−0.0199, −0.0048) |
| all games 25% played | 1,800 | 0.6238 | 0.6062 | 0.6049 | 0.6035 | −0.0015 (−0.0063, 0.0035) |
| all games 50% played | 1,800 | 0.5042 | 0.4973 | 0.4950 | **0.4890** | −0.0060 (−0.0117, −0.0004) |
| all games 75% played | 1,800 | 0.3718 | 0.3791 | 0.3697 | **0.3640** | −0.0057 (−0.0105, −0.0006) |

A coin flip is 0.6931. Brier over all stages: new 0.1434, normal 0.1445, old page
0.1456, score only 0.1538. Against the old page the pooled gain is −0.0159
(−0.0185, −0.0130).

**Reliability**, favourite's side, all stages:

| called | new: won | old page: won | old, no shrink: won |
|---|---|---|---|
| 60-65% | 62.4% | 62.0% | 60.8% |
| 70-75% | 74.2% | 74.9% | 71.6% |
| 80-85% | 84.2% | 85.6% | 78.1% |
| 85-90% | 88.0% | 90.0% | 85.6% |
| 90-95% | 92.3% | 97.9% (never says more than 93.5%) | 89.2% |
| 95-100% | 98.9% (called 99.0%) | | 97.6% (called 99.1%) |

**Real league**, 286 matchups over 48 weeks of 2024 to 2026, actual lineups and
official results; 2024 scored with parameters that never saw 2024. New 0.4284,
normal 0.4264, old page 0.4418, score only 0.4601. New minus normal is +0.0020
(−0.0036, 0.0094): no difference this sample can show. New minus old page is
−0.0134 (−0.0199, −0.0057). Slope 0.98 (0.83, 1.13). Called 80-85%: won 81.8%.
Called 85-90%: won 87.0%.

For scale, nflverse's own NFL game win probability over the same weeks has slope
1.00 before kickoff, 0.90 at half and 0.86 with a quarter left (479 games, each
interval includes 1).

## Why the old number was overconfident

Three causes. None is "simulation is always too sure".

1. **A recent average was taken at face value.** The old test multiplied a trailing
   average by a constant. A point of recent average is worth 0.6 points next game
   for a running back, 0.4 to 0.5 for QB, WR and TE, 0.13 for a D/ST and 0.03 for
   a kicker. Taking the full gap makes one lineup look far better than it is.
   Before kickoff, matchups it called 84% were won 67% (192 matchups), slope 0.31.
   With rank-based expected points the same old code has a pregame slope of 1.06.
2. **D/ST points that never came.** A D/ST starts at 10 (or 5) for a shutout and
   falls. The old model added points on top: it expected 5.8 too many at 25% played
   and 3.5 too many at half. Removing D/ST from both lineups moves its in-game
   slope from 0.73 to 0.83.
3. **In-game spread too narrow.** At half it allowed a starting back 4.6 points of
   error when the real figure is 5.3; QB 5.7 against 6.1; K 3.0 against 3.3.

The 0.87 shrink hid all three at once. With the causes fixed, a shrink makes the
leave-one-season-out log loss worse in all four fitting seasons (+0.016 at 0.87).

## The model

    points left = expected points x share of a game's scoring still to come
                  + a score-margin term
    draw        = the measured spread of players with that many points left
    D/ST        = change from the score showing, by clock and points allowed
    links       = 21 measured pair correlations inside one NFL game
    win prob    = share of 10,000 draws won, ties half

What each part was worth, leave one season out, 2021-2024, in the registered order:

| part | log loss change | seasons better | kept |
|---|---|---|---|
| player's own points so far | +0.0001 | 1 of 4 | no |
| measured shape instead of a normal | −0.0015 | 4 | yes |
| same-game correlations | −0.0002 | 4 | yes |
| D/ST that can fall | −0.0009 | 3 | yes |
| real game's score margin | −0.0014 | 4 | yes |
| 5% extra spread | +0.0004 | 0 | no |

- **Score margin**: a QB trailing by 10 at half scores about 1.2 more the rest of
  the way than one in a tie, a WR 0.5, a TE 0.4. Backs do not move.
- **Correlations** (kickoff): QB with own WR 0.32, own TE 0.22; QB with the other
  QB 0.17; D/ST with the opposing QB **−0.49**, opposing RB −0.25; the two D/STs
  −0.22. WR with own WR is not distinguishable from zero.
- **Points come steadily.** Each five minutes holds 5 to 9% of a game's points; the
  last five before half hold 12.9% and the last five of the game about 11%.
- In-game injury and benching are in the measured spread (it includes players who
  left). A player ruled out is set to zero as soon as the league feed says so.
- Overtime adds about 11% of a normal game's points.

## Expected points before kickoff

ESPN projections are not used. Held-out error (RMSE, whole-point standard) on
startable players, 2021-2024: consensus rank alone 6.368, own recent points alone
6.511, rank plus own points 6.360, **rank plus own points plus implied total
6.337**. The best is used on this machine. The ranks are not ours to republish, so
the public file uses own points plus implied total (6.453). Run through the same
test, that version scores 0.4345 with slope 0.97 (0.89, 1.06): nearly as good.

`research/live-win-prob/means_file.py` writes the week's file and names its source,
which the page prints. It has a slot for market props; no source is wired in and
nothing about props has been tested. No file for the week means no percentage.

Other scoring formats on the same test: standard decimal slope 1.03, half PPR 1.02,
full PPR 1.01, every interval including 1.

## Limits

- Most of the certainty comes from points already scored. Before kickoff nobody's
  number is much better than a coin flip: 0.668 against 0.693.
- 30 test weeks. A slope anywhere from 0.94 to 1.12 fits the data.
- Synthetic lineups are dealt from consensus ranks and leave out players who never
  took a snap. A real pregame number does not know who will be scratched.
- The fit is per checkpoint (every five minutes) and joined with straight lines.
- Running backs still have slightly more spread early in games (6.8) than the model
  allows (6.3).
- D/ST tiers come in two versions: the steep one (10 to −10) with whole-point
  standard, ESPN's default with everything else. Other tables are approximated.
- The D/ST part assumes the live feed credits the shutout bonus from kickoff, as
  ESPN's scoring describes. Not yet watched in a live game.
- The page never prints more than 99%. In the test, calls of 99% or more were won
  99.8% (99.7 to 100.0).
- firstdown.studio's terms forbid collecting its numbers, so there is no comparison
  with it here.

## Reproduce

    nice .venv-league-sim/bin/python research/live-win-prob/prep.py --fetch
    nice .venv-league-sim/bin/python research/live-win-prob/evaluate.py choose
    nice .venv-league-sim/bin/python research/live-win-prob/evaluate.py test
    nice .venv-league-sim/bin/python research/live-win-prob/checks.py why
    nice .venv-league-sim/bin/python engine/league-sim/analysis/ingame_model.py

Numbers: `research/live-win-prob/results.json`. The league part needs ESPN cookies
and stays in a gitignored cache. `analysis/kdst_sigma.py` belongs to the old model
and is no longer used.
