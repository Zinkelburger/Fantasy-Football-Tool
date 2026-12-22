# Live win probability: preregistration

Written 2026-12-21, before any model in this folder was fitted or scored. What
had been looked at: file schemas, which seasons are readable, the league's
scoring rules, and finding 35. Changes after this point go in the log at the end.

## Question

Is the printed "I win this matchup" percentage honest, and is it better than the
alternatives a manager could use? firstdown.studio's terms forbid collecting its
numbers, so it is not a benchmark here and nothing below is a claim about it.

## Data

- nflverse play-by-play, 2021 to 2026, weeks 1 to 17 (2026 through the last
  complete week available). Fantasy points per play with the game clock.
- Expert consensus rank: FantasyPros weekly positional pages as archived by
  dynastyprocess, last scrape before each week's first kickoff (or the last one
  before the player's game if that is all there is). No ESPN projections anywhere.
- Closing spread and total from nflverse schedules.
- Scoring for the primary result: standard, whole points per 25/10/10 yards,
  kicker 3/4/5 with -1 a miss, D/ST with points-allowed tiers from 10 to -10.
  Decimal standard, half and full PPR are secondary.

**Fit 2021-2024. Test 2025-2026.** All choices are made by leaving one season
out inside 2021-2024. The test seasons are scored once, with the final model.

### Matchups

1. Synthetic: per week, 10 random 12-team leagues with legal lineups (QB, 2 RB,
   2 WR, RB/WR, TE, K, D/ST) dealt from the consensus ranks with noise, so 60
   matchups a week. Ranked players who took no snap are left out of the deal: a
   manager would have replaced them. This is a small hindsight step.
2. Real: every matchup in the owner's league that ESPN still serves (2024 to
   2026), actual starters, actual official result. Never used for fitting or
   choosing. 2024 is scored with parameters fitted without 2024.

### Stages

- Windows: before the first game; after the last game before Sunday; Sunday early
  games at half; after early; late games at half; after late; after Sunday night;
  Monday night at half.
- Clock: every game in the week at 25%, 50% and 75% elapsed.

Matchups with nobody left to play are dropped from that stage. A tie counts 0.5.

## Scores

Log loss (predictions clipped to 0.1%-99.9%), Brier, a 10-bin reliability table,
and calibration slope from regressing the result on the log-odds (below 1 =
overconfident). Intervals: bootstrap over season-weeks, 2,000 draws. Model
comparisons are paired on the same matchup and stage.

**Primary:** log loss pooled over all stages, synthetic test matchups.

## Baselines

1. 50%.
2. Score only: current margin and players left (two parameters, fitted 2021-2024).
3. Normal approximation: projection x share of game left, one position sd shrunk
   by the square root of time left, independent players.
4. The current `site/live.js`, run as shipped, with its 0.87 shrink; and without it.

3 and 4 get the same pregame means as the new model, so the comparison is about
the model and not the input.

Game-level pieces are checked against nflverse win probability and closing lines.

## Candidate parts

Base: calibrated mean (intercept and slope, not a slope alone) and residual
spread by position and expected points left. Then, one at a time, in this order:

1. update the rate with the player's points so far
2. empirical shape (zeros, skew, tails) instead of a normal
3. same-game correlations, all position pairs, teammates and opponents
4. D/ST points that can fall as points are allowed
5. score margin (garbage time)
6. extra spread for error in the mean

**A part stays only if** it lowers leave-one-season-out log loss pooled over the
stages and does so in at least 3 of the 4 seasons. A final shrink is allowed only
under the same rule.

Pregame mean options: consensus rank mapped to points; own recent points; both;
both plus implied team total. Chosen by leave-one-season-out squared error of
player points, 2021-2024.

## What counts as success

- Better pooled log loss than baselines 3 and 4 with a 95% interval clear of zero.
- Calibration slope interval includes 1 on the synthetic test set.
- Real league: reported whatever it shows. About 290 matchups cannot separate
  close models, so it is a check for something badly wrong, not the proof.

If the test fails, the result is published as a failure and the page keeps a
visible caveat. The display is capped at the win rate the test set supports for
its most confident predictions.

## Log of changes

All dated 2026-12-21.

- Benchmarks: no exchange or prediction-market prices. nflverse win probability
  and closing lines are the game-level yardstick.
- The archive is scraped on Fridays, so Thursday players carry the rank they had
  when the page froze at kickoff. Weeks 1 of 2022, 2023 and 2025 and weeks 1 to 3
  of 2024 have no page and are not in the synthetic set. Test set: 30 weeks.
- ESPN refuses the league's seasons before 2024, so the real sample is 286
  matchups in 48 weeks (2026 through week 14).
- A first run of the choosing step crashed on a bug (thin table rows). It had
  printed one meaningless log loss. Nothing was changed because of a result.
- Part 6 was registered as extra spread. A narrower spread (0.95) was also run.
  It was ruled out before its result came in, and failed the rule anyway.
- The first test run was stopped after 20 minutes, before it printed anything,
  because the JavaScript harness was slow. The model was not touched.
- After the test: live.js now draws mirrored pairs, which cut its sampling error.
  The model is the same. The checks in checks.py (causes, other formats, rank-free
  input, NFL yardstick) were run after the test on the test seasons. They describe;
  they chose nothing.
