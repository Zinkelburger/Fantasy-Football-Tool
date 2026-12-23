# Rules frozen season by season

## From 2022, frozen 2026-12-22 before any 2023 line was labelled

2022: 7,400 comments and post bodies, 169 players, 41% of lines came from a player the reader knew; those are
left out ("clean"). 42 kinds tested; on results dealt at random 5.8% of cells fell below p = .05.

| rule | 2022, clean, SD against price per step | status |
|---|---|---|
| **R1. The writer watched it himself** (practice, or a preseason game): the way his lines lean | +0.62 (+0.30, +0.94), 33 players, 26 the right way | the only kind to survive the 10% false-alarm step. **Primary for 2023** |
| R2. Shares or loses the job (SHARE), lean | +0.27 (+0.06, +0.47) | secondary |
| R3. Arguments about price (PRICE), lean: go **against** them | -0.23 (-0.40, -0.06) | secondary |
| R4. Plays in camp or preseason (CAMPPLAY), lean | +0.22 (-0.02, +0.47) | secondary |

Written down too, because it was seen: R1's gain is on the good side (liked: +0.76 on 23 players; disliked: -0.15 on
10). H1, counted reps and named tasks, showed nothing (+0.04). "Worth reading", the reader's own judgment, showed
nothing (-0.02). Votes showed nothing.

**R1 holds in 2023 if** its clean interval excludes 0 on the good side with at least 20 players, on the same kind of
files (`units.py`, 48 lines a player). It is dropped if the estimate is below +0.15. Between: undecided, 2024 decides.
A second, wider set (every eyewitness line a word search finds, `eyes.py`) is reported beside it, not in its place.

## Verdict on 2023 (7,250 lines, 166 players, clean; 43% of lines recognised and left out)

| rule | 2023 | verdict |
|---|---|---|
| R1. Watched it himself | +0.07 (-0.22, +0.37), 41 players; wider set +0.01 (-0.26, +0.28), 49 players | **dropped** (line was +0.15) |
| R2. Shares or loses the job | -0.12 (-0.37, +0.12) | dropped, sign turned |
| R3. Against the price argument | the argument itself +0.17 (-0.06, +0.40) | dropped, sign turned |
| R4. Plays in camp or preseason | +0.10 (-0.18, +0.38) | not shown |
| H1. Counted reps, named tasks | -0.15 (-0.57, +0.27) | not shown, 2022 or 2023 |

## Frozen for 2024, 2026-12-22, before any 2024 line was labelled

**R5, primary. Somebody says he has the job** (type JOB: the lean of his clean lines, in practice "at least one such line"
against none; nobody is ever said to lack it, that is SHARE). 2022 +0.28 (-0.01, +0.57), 2023 +0.36 (+0.05, +0.66), together
+0.32 (+0.12, +0.53), 194 of 327 players; 56% beat their price against 38% without. How much he is talked about and his
price do not explain it (+0.33 with both held fixed). Picked after seeing both seasons, out of 42 kinds: 2022 and 2023 are
where it was found, not evidence for it.

R5a, secondary: the same, drafted after 100 (+0.51 (+0.15, +0.87); 55% against 32%).
R5b, secondary: R5 with his place on the week 1 depth chart held fixed. If that takes it away, a free feed already says it
and Reddit adds nothing.

**Holds if** the clean 2024 interval excludes 0 on the good side. **Dropped if** 2024 is below +0.10. Between: 2025 decides.
Only the first set of files (`lines.py 2024 10`) is read; the eyewitness set is not worth its cost.

## Verdict on 2024 (7,058 lines, 157 players, clean; 44% of lines recognised and left out)

| rule | 2024 | verdict |
|---|---|---|
| R5. Said to have the job | +0.23 (-0.10, +0.57), 105 of 157 players; beat price 52% against 46% | right way, interval includes 0: **not decided, 2025 decides** |
| R5a. The same, after pick 100 | +0.42 (-0.16, +1.01), 39 players | not decided |
| R5b. Chart held fixed | +0.22 (-0.11, +0.55) | the chart does not explain it away, but it is not shown either |

Nothing in the 2024 table passes the correction for looking at 42 kinds.

## Frozen for 2025, 2026-12-22, before any 2025 line was labelled

How "2025 decides" is read, written after seeing 2024: R5 is scored on **2024 and 2025 together**, the two seasons
that played no part in finding it. **Holds if** that clean interval excludes 0 on the good side. **Dropped if** the
estimate is below +0.10, or 2025 alone is below 0. Otherwise it is "possible, small, not shown", and 2026 is its last test.
R5a and R5b are read the same way. Nothing new is added for 2025.

## Verdict on 2025 (6,215 lines, 130 players, clean; 45% of lines recognised and left out)

The 2025 price list is shorter (139 names against 172-181), so fewer players.

| rule | 2025 | 2024 + 2025 | verdict |
|---|---|---|---|
| R5. Said to have the job | -0.12 (-0.51, +0.27); beat price 51% of 79 against 59% of 51 | +0.08 (-0.20, +0.35) | **dropped**, on both counts written down |
| R5a. The same, after pick 100 | +0.42 (-0.35, +1.18), 22 players | +0.42 (-0.05, +0.89), 61 players | not shown; 2026 is its last test |
| R5b. After pick 100, chart, talk and price held fixed | | +0.20 (-0.27, +0.68) | not shown |

The four-season table still gives R5 +0.22 (+0.06, +0.38). That includes the two seasons it was picked from and is not a result.

## Frozen for 2026, 2026-12-22, before any 2026 line or summer was read

Results run through week 15. Claude Haiku 5.5's training data ends in June 2026 (Anthropic's model page), so it cannot know the season;
Opus 5.6 (October 2026) can know its first weeks.

**S, primary. Can an AI that reads a player's whole summer beat his price?** Haiku 5.5 reads `d*.md` with `READER.md`, unchanged, twice
over (`haiku_a`, `haiku_b`, readers that never see each other). The call is the mean of the two. All players count,
recognised or not: knowing the name is not knowing the season. **Yes if** the interval of the slope excludes 0 on the good side.
**No if** the estimate is below +0.10. Else: not shown. One season, about 170 players: only an effect of about +0.35 SD or
more would be seen for sure, so "not shown" does not mean "nothing there".

**R6, secondary. The lean of the lines a reader marked worth reading.** 2022 -0.02, 2023 +0.25, 2024 +0.19, 2025 +0.14;
2024 and 2025 together +0.17 (+0.01, +0.33). It was not a frozen rule in any season, and it is a judgment by a reader that knew those
seasons (it could name the player on 60-67% of them), so remembering can look like judging even on the lines left in.
Fair test: Haiku labels the 2026 lines (`lines.py 2026 10`), all lines scored. Same reading as S.

**R5a, secondary, last test.** On the same Haiku labels. Holds if the interval excludes 0; otherwise dropped.

Opus labels the same 2026 lines too, scored clean as in every season before, to show whether the two readers differ.

## Verdict on S, 2026 (Haiku 5.5, 170 players, each read twice)

**Yes, by the line written down:** +0.36 SD a step (+0.13, +0.60), p = .003; each reader alone +0.37 and +0.25. Calls beat or missed the price
the right way 59% of 124. The readers made the same call on 66% and opposite calls on 1%.

Tried afterwards, to break it: no reader opened anything but its own texts (all 771 tool calls listed); calls shuffled within position do as well in 4
of 4,000; price, chart and talk held fixed +0.43; results capped at 1.5 SD +0.32; against FFC, ESPN and Sleeper draft positions
instead of the board +0.31, +0.25, +0.26. **What weakens it:** players who missed none of weeks 1-4 +0.21 (-0.04, +0.47), players with
8 or more games +0.16 (-0.06, +0.38): a good part is men who were hurt or suspended. "Beat price, yes or no" only just clears 0. One season.

## Frozen for a second fair season, 2026-12-22, before any reading: S on 2025

Claude Opus 4.5's training data ends in August 2025 (Anthropic's model page), so it can read summer 2025 fairly. Asked, it did not know that season.
Found after the change of plan above said "only 2026": it was not thought of then. It reads the same 12 files (`local/2025/d*.md`) with the same `READER.md`, twice (`opus45_a`,
`opus45_b`), by `read_clean.py`: no tools, no project files, only the text. Mean of the two calls, all players, prices from FFC as in every season before 2026.
**Holds if** the 2025 interval excludes 0 on the good side. **Fails if** the estimate is below +0.10. Between: judged on 2025 and 2026 together, and
said to be so. Named beforehand as the thing to look at next: the same among players who missed none of weeks 1-4. No second model is tried if this one fails.

Change, before any 2026 line was labelled: Opus 5.6 does not label the 2026 lines as well. It can know that season's first weeks, so its answer
would settle nothing the Haiku labels leave open.

## Verdict on the 2026 lines (7,882 of 7,883 lines labelled by Haiku 5.5, 170 players, nothing left out)

| rule | 2026 | verdict |
|---|---|---|
| R6. Lines marked worth reading | +0.08 (-0.12, +0.28), 133 players | **no**: below +0.10 |
| R5a. Said to have the job, after pick 100 | -0.01 (-0.82, +0.81), 69 of 76 players | **dropped** |

Haiku labels more freely than Opus 5.6 did (it found a job line for 155 of 170 players, Opus for 105 of 157 in 2024), so R5a had hardly anybody left to compare with.
Seen, not tested beforehand: a line that says he will miss games, +0.64 (+0.20, +1.08), 18 players.

## Verdict on S, 2025 (Opus 4.5, 130 players, each read twice)

**Failed, by the line written down:** -0.16 SD a step (-0.43, +0.10); each reader alone -0.03 and -0.27; right on 48% of 82 calls.
All 24 files whole; the two readers made the same call on 75% and opposite calls on none. Named beforehand as the next thing to look at: players who
missed none of weeks 1-4, -0.34 (-0.64, -0.05).

2025 and 2026 together: +0.15 (-0.03, +0.33), 300 players; among those who missed none of weeks 1-4, -0.01 (-0.21, +0.20), 225 players.
So 2026's yes did not repeat, and what there is of it is about who was missing games. Two seasons, two different readers:
the model and the season changed together, so this cannot say which of them made the difference.
