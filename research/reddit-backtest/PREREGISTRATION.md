# Preregistration: does the Reddit scraper's output beat price?

Written 2026-12-21, before any script in this folder read an outcome column.

## What the author had already seen

- The prior tone study (`research/reddit-notes-study/`): tone vs beating cost is
  about 0 in 2024 and 2025. So the 2024-25 parts of this test are partly a
  replication, with new scoring, a new outcome metric and masking.
- The 14 hindsight gems of the 2026 season review, with their outcomes. The
  author therefore makes no 2026 judgment by hand: no stance, no gem.

## Text and dates

| Year | Text used | Evidence it is pre-season |
|---|---|---|
| 2024 | `analysis/` at commit 666ae8e | commit dated 2024-08-24; 4 files were edited in 2025-08, so the working copies are NOT used |
| 2025 | `go/analysis/` at commit 8fd13c2 | commits dated 2025-08-22/23; identical to the archive copy |
| 2026 | `data/notes/` at commit 672b4ee | commit dated 2026-09-04, before week 1 |
| 2026 claims | `corpus/claims.jsonl` | typed and written 2026-08-26 to 09-04 |
| 2026 comments | `corpus/comments.jsonl` | only units created before 2026-09-06 13:30 UTC (draft) |

Files with no body text are counted as empty and are not scored.

## Price, outcome, matching

- Positions QB, RB, WR, TE. Price = overall rank on the board committed or
  frozen before that season (2024 `archive/2024/ADR.csv` ADP; 2025
  `archive/2025/go/std_with_depth.csv` Rank; 2026
  `research/season-review-2026/board_draftday_2026-09-06.csv` rank). Universe:
  rank <= 225.
- Outcome (primary): standard-scoring points in weeks 1-12, per team game; a
  week not played is 0. Weeks 1-12 because 2026 is only final through then.
  Players with no stat line are zeros, not dropped.
- Expected = leave-one-out local-linear fit on log(rank) over the 12 nearest
  priced players, same position, same year (noted or not). Residual = actual -
  expected. z = residual / position-specific scale, where the scale is a linear
  fit of |residual| on log(rank) over all priced players.
- Second outcomes: weeks 1-4 points; usage (carries + targets per team game,
  RB/WR/TE) weeks 1-4 and 1-12; games missed weeks 1-4.
- Sensitivity: FFC standard ADP as the price; weeks 1-17 for 2024-25.

## Scoring, blind

1. **Rule score** (no model, cannot leak): fixed up/down phrase lists in
   `scripts/rule_stance.py`, (up - down)/(up + down + 2), standardized within
   year. The lists are frozen before outcomes are joined.
2. **Masked reader**: Claude Haiku 5.5, chosen because its training data end in
   June 2026, so it cannot know any 2026 result. (Opus 5.6 and Sonnet 5.6 run to
   October 2026 and are not used for 2026 judgments.) Player, team, coach names
   and all numbers are masked. Fields: stance versus cost (-1, 0, +1), role
   claim direction (-1, 0, +1), role specific or vague, availability concern
   (0/1), best source named (official, beat, analyst, fan, none), agrees or
   disagrees with cost.
3. **Leakage check**: 50 masked notes per year are given to a separate reader
   that must name the player. If more than 20% are named in a year, that year's
   masked scores are called contaminated, and the test is also run without the
   named notes. 2026 stays clean by the training cutoff in any case.

## Tests

Primary (one test, alpha 0.05 two-sided): slope of z (weeks 1-12) on masked
stance (-1/0/+1) with year-by-position fixed effects, pooled over three years.
Interval: 4,000 bootstrap draws clustered by player. The same slope is reported
per year; 2026 alone is the clean year.

Smallest detectable effect = 2.8 x standard error (80% power).

Secondary family (Benjamini-Hochberg at 10% over all of them, reported whole):

- S1 rule score, pooled
- S2 role-claim direction, pooled; S3 the same, specific claims only
- S4 availability concern -> z; S5 availability concern -> games missed wk 1-4
- S6 stance when the best source is official/beat; S7 when it is fan/none
- S8 stance, rank > 100; S9 stance, rank <= 100
- S10 stance when the text says it disagrees with cost
- S11 role-claim direction -> usage residual weeks 1-4
- 2026 claims (net direction per player, each claim read masked):
  S12 role, S13 injury, S14 sentiment, S15 market;
  S16 role from beat/official, S17 role from analyst, S18 role from single
  commenter/consensus; S19 role claims dated in the last 7 days (08-29 on),
  S20 older; S21 role -> usage weeks 1-4
- S22 role direction (S12) after controlling for the free ESPN depth chart of
  the same date (depth-chart order minus price order within team and position)

Cells with fewer than 20 players on either side are reported as "too small".

## Gem forward test (2026)

- Run the existing prefilter (`gems.keep`) on every pre-draft unit; draw 1,500
  survivors at random (seed 20260906). Haiku 5.5 reads each with its thread
  title and parent under the existing reading brief, and logs a gem with a
  machine-gradable check or nothing. No outcome is available to it.
- Every valid logged check is graded by the existing `grade_gems.grade_one`.
  Nothing is dropped after grading. Window as written by the reader, default
  weeks 1-7.
- Baseline: the same check graded on the 10 players nearest in price at the same
  position. Lift = hit rate - baseline pass rate, bootstrap clustered by player.
- Second metric: z of gem players in the direction claimed.
- Reported whole and for the strict subset (reader marked it against the
  market). A lift whose interval includes 0 is "not shown".

## Substance audit

40 random notes a year (non-empty), up to 8 random sentences each. Classes: R
checkable role/injury/depth-chart fact; S past statistic; P price; M reasoned
prediction from a mechanism; O generic opinion; F filler. For R/S/P: would a free
feed (depth chart, injury report, transactions, box scores, ADP) already carry
it? The author relabels 90 sentences blind to the reader's label for agreement.

## Decision rule, fixed now

Keep collecting a type of information for 2027 only if its interval excludes 0
in the useful direction and it survives the multiplicity step, or if it is cheap
and feeds a self-grading log. Otherwise switch it off.
