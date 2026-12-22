# Did three years of Reddit scraping beat price? (2024-2026 backtest)

Short answer: no, with one exception. Notes that said a player had a current
availability problem (injury, suspension, holdout) were right to worry, and price
had not fully absorbed it. Opinions, role claims and "gems" did not measurably
beat price. The best estimate for the notes' overall stance is small and
positive, and this sample cannot rule out either zero or a modest edge.

Rules were written first: [PREREGISTRATION.md](PREREGISTRATION.md). Rubric and
label hashes were saved before outcomes were joined:
`results/frozen_before_outcomes.txt`.

## 1. What was in the notes

899 random sentences from 120 non-empty notes, 95% intervals by note.

| | 2024 | 2025 | 2026 |
|---|---|---|---|
| Files / empty files | 244 / 0 | 355 / **155** | 337 / 0 |
| Role, injury or depth-chart fact | 7% | 7% | 23% (18-29) |
| ...that a free feed would not already show | 1% | 2% | 7% (4-9) |
| Past statistic | 15% | 6% | 12% |
| Draft price | 5% | 10% | 24% |
| Prediction from a stated mechanism | 10% | 31% | 7% |
| Opinion or filler | 63% | 46% | 32% |

The author's own labels agreed with the reader on 72% of 90 sentences (kappa
0.66). The reader was generous with "mechanism" (15 against the author's 3), so
the 2025 figure of 31% is too high; much of it is generated projection text.

## 2. Forward test

Outcome: standard points per team game, weeks 1-12, minus what the 12 players
nearest in price at the same position imply, in standard deviations (SD). Slope is
per step of stance (-1, 0, +1). "Detectable" is the smallest true effect the sample
would catch 80% of the time.

| Year | Notes | Slope (95% interval) | Detectable | Rule-based score, no model |
|---|---|---|---|---|
| 2024 | 200 | -0.02 (-0.18, +0.16) | 0.24 | -0.01 (-0.14, +0.12) |
| 2025 | 186 | +0.21 (-0.01, +0.42) | 0.31 | +0.06 (-0.12, +0.23) |
| 2026 (clean) | 179 | +0.15 (-0.03, +0.34) | 0.27 | +0.16 (+0.01, +0.31) |
| **Pooled (primary)** | 565 | **+0.10 (-0.01, +0.22), p = 0.08** | 0.17 | +0.07 (-0.02, +0.15) |

In points, the pooled slope is +0.36 per game (-0.12, +0.84). Using FFC ADP as the
price gives the same answer (+0.12, -0.01 to +0.25).

## 3. By type of information

Survived the multiplicity step (Benjamini-Hochberg, 10%):

| Type | Effect | Note |
|---|---|---|
| Availability doubt -> points | -0.32 SD (-0.54, -0.10), about -1.0 point a game | n = 114 flagged; same sign every year |
| Availability doubt -> games missed, weeks 1-4 | +0.76 (+0.46, +1.07) | positive every year |
| Role direction -> usage, weeks 1-4 | +0.17 SD (+0.06, +0.27), about 0.5 touches/targets a game | falls to +0.04 (-0.08, +0.17) once players with an availability doubt are removed, so this is mostly the same signal |
| 2026 "market" claims (cheap or expensive where people draft him) | +0.24 SD (+0.05, +0.43) | one year; similar on four price sources; +0.19 (-0.03, +0.42) without availability doubts |

Did not:

| Type | Slope (95% interval) |
|---|---|
| Role direction -> points | +0.08 (-0.02, +0.18) |
| Specific role claims only | +0.09 (-0.02, +0.20) |
| Stance when best source is a reporter or the team (n = 119) | +0.27 (+0.02, +0.55); fails multiplicity |
| Stance when best source is a fan or nobody | 0.00 (-0.15, +0.15) |
| Rank above 100 / rank 1-100 | +0.15 (-0.02, +0.32) / +0.09 (-0.09, +0.26) |
| Text says it disagrees with cost | +0.15 (-0.01, +0.30) |
| 2026 sentiment claims | +0.05 (-0.13, +0.22) |
| 2026 role claims, last 7 days / older | +0.13 (-0.05, +0.32) / -0.02 (-0.24, +0.21) |
| 2026 role claims net of the ESPN depth chart | +0.17 (-0.03, +0.37) |

Too small to read: 2026 injury claims by direction (17 up), role claims from
reporters (8 down) and from analysts (28 players).

The availability effect is games not played: among players with 4+ games it is
-0.12 (-0.33, +0.09). In 2026, 10 flagged players missed two or more of the first
four games, and 9 of the 10 had a reporter, team or analyst claim behind them.
Whether a club feed carried each item first was not recorded and is not tested.

The earlier study's "red flags are the sharpest edge" does not hold as a general
rule: negative stance against the rest is -0.13 (-0.32, +0.06), and in 2024 panned
players did slightly better than their price.

## 4. First honest gem hit rate (2026)

122,297 pre-draft units; 7,953 passed the prefilter; 1,500 drawn at random and read
blind; 254 gradable gems logged; 218 settled right or wrong (23 void, 13
ungradable).

| Group | Gems (players) | Hit rate | Same check on 10 price-matched players | Lift |
|---|---|---|---|---|
| **All** | 218 (103) | **49%** (41-57) | **50%** | **-1 point (-9, +7)** |
| Against the price | 87 (49) | 53% (40-66) | 44% | +9 (-3, +22) |
| Against the room only | 130 (85) | 46% (37-55) | 54% | -7 (-17, +2) |
| Rank above 100 | 95 (52) | 47% | 50% | -3 (-15, +10) |
| Availability checks | 23 (16) | 30% | 38% | -7 (-22, +9), too small |

The smallest lift this could detect overall is 11 points. A second reader of one
batch logged 18 gems to the first's 19, and only 10 were the same comments, so what
counts as a gem is itself half the reader's choice.

## 5. What to do in 2027

Off: player notes, sentiment, role summaries, gems that only disagree with the
room, and any weekly prose built from them.

Keep, as short machine-checked lines, not prose:

1. **Availability leads.** Injury, suspension, holdout, missed practice. Reddit is
   only the pointer; the linked club or reporter item is the evidence. Check:
   `missed_games>=1 wk1-4`.
2. **On trial: price votes.** One number per player: people saying he is cheap minus
   people saying he is expensive where they draft. No text.
3. **On trial: against-price role gems.** At most 1,500 randomly drawn prefilter
   survivors, read once in the last week before the draft.

### A log that grades itself

One row per claim, append-only, committed before week 1 so git dates it:
`id, logged_at, source_date, permalink, player, type (availability | price | role),
direction, check, price_at_log, matched (the 10 nearest-priced players, frozen at
logging), feed_had_it (club report, ESPN status or transactions already showed it at
logged_at: yes/no, with the feed's timestamp)`.

- Refuse rows logged after the check window opens.
- The weekly job grades the row and its 10 frozen matches with `grade_gems.grade_one`
  and prints hit rate, matched rate and lift with an interval clustered by player.
- Void and ungradable counts are printed beside the rate.

### Kill criteria, written 2026-12-21

- **Availability, after week 4 of 2027:** drop Reddit and use club and reporter feeds
  alone unless at least 10 leads were both new (`feed_had_it = no`) and right.
- **Price votes, after week 12:** drop unless the 2027 slope is positive and the
  pooled 2026-27 interval excludes 0.
- **Against-price gems, after week 12:** drop unless the pooled 2026-27 lift
  interval excludes 0. Two years of this size detect about 12 points.
- If all three fail, delete the scraper. No extension and no new subgroup.

## Limits

- Three seasons, and 2026 only through week 12. An edge smaller than about 0.17 SD
  pooled would be missed.
- Text judgments are one pass by Claude Haiku 5.5, whose training ends in June 2026,
  so 2026 is clean. For 2024-25 it could remember results; with names masked it named
  6 of 50 (2024), 7 of 50 (2025) and 3 of 50 (2026), under the 20% line set in advance.
- Second-reader agreement: stance kappa 0.67-0.75, availability 0.94-1.00, role
  0.43-0.81, "specific" 0.35-0.46 on notes. The specific-claims row is weak evidence.
- The prefilter's vocabulary was tuned in November 2026 on known gems, which would
  flatter it if anything.
- The grader leaves out healthy scratches for gems and their matches alike.
- Threads were chosen by the 2026 collection tools; other threads are untested.
- 2024 notes were pasted by hand, 2025 notes were written by gpt-5-nano and 2026 by
  Claude, so year differences mix season and method.

## Changes after the first run

Two fixes, neither changing a conclusion: Travis Hunter is filed as a cornerback in
the stats and had been scored as absent; and per-game figures now use each team's
actual game count instead of 11. `checks.csv` and `market_claims_check.csv` hold
tests added after the results were seen.

## Reproduce

From `scripts/`, with `.venv-league-sim/bin/python`: `01_mask.py`, `02_batches.py`,
`03_gem_sample.py`, blind reading by the `READER_*.md` rubrics into
`local/labels/`, then `04_forward.py`, `05_gems.py`, `06_substance.py`,
`07_checks.py`, `08_market_claims.py`. `local/` is gitignored: it holds the Reddit
text, labels and a snapshot of the scraper code used.
