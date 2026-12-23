# Can past summers' Reddit comments teach us what to read before a draft?

Short answer: **not for beating the price.** Over five summers no kind of comment predicted who would beat his
draft price once it was tested on a season it was not picked from. An AI that read a player's whole summer did it in 2026 and
failed in 2025. What is left is availability news: who will miss games.

Finished 2026-12-22. Plan: `PREREGISTRATION.md`. Every rule, the line it had to clear, and its verdict, in order: `RULES.md`.

## What was read

Posts, post bodies and comments from June 1 to the day before the opener (September 5 at the latest), from team, fantasy and NFL subreddits.

| summer | comments | lines labelled | players |
|---|---|---|---|
| 2022 | 337,881 | 7,400 | 169 |
| 2023 | 366,183 | 7,250 | 166 |
| 2024 | 345,745 | 7,058 | 161 |
| 2025 | 349,111 | 6,215 | 134 |
| 2026 | 378,246 | 7,883 | 174 |

"Players" is everyone drafted. Scoring leaves out the first man drafted at each position. Results: standard points per team game
against the 12 players nearest in price at his position, in standard deviations (SD). 2026 runs through week 15.

## Test 1: kinds of comment

Each line was labelled alone, shuffled, with names hidden. For 2022-2025 the lines whose reader knew the player anyway (41-45%) are
left out, because the reader may remember how his season went. About 40 kinds were looked at each year, and a rule was frozen before the next year was read.

| rule | where it was found | tested on | verdict |
|---|---|---|---|
| The writer watched him practise or play | 2022: +0.62 | 2023: +0.07 | dropped |
| He shares or loses the job | 2022: +0.27 | 2023: -0.12 | dropped |
| Go against arguments about his price | 2022: +0.23 | 2023: -0.17 | dropped |
| Plays made in camp | 2022: +0.22 | 2023: +0.10 | not shown |
| Counted reps and named tasks | 2026 cases | 2022: +0.04, 2023: -0.15 | not shown |
| Somebody says he has the job | 2022-23: +0.32 | 2024-25: +0.08 | dropped |
| The same, after pick 100 | 2022-23: +0.51 | 2024-25: +0.42 (-0.05, +0.89); 2026: -0.01 | dropped |
| Lines a reader marked worth reading | 2023-25 | 2026: +0.08 | no |

Votes, praise, where it was written and early against late summer showed nothing steady either.

## Test 2: an AI reads the whole summer and calls him better or worse than his price

Only a model whose training ended before the season can be tested. Each player was read twice.

| season | reader | effect of a call | calls right |
|---|---|---|---|
| 2026 | Haiku 5.5 (training to June 2026) | +0.36 (+0.13, +0.60) | 59% of 124 |
| 2025 | Opus 4.5 (training to August 2025) | -0.16 (-0.43, +0.10) | 48% of 82 |
| both | | +0.15 (-0.03, +0.33) | |
| both, players who missed none of weeks 1-4 | | -0.01 (-0.21, +0.20) | |

A first try with Opus 5.6 on 2022 was right 75% of the time. It then named 11 of 11 players. That was memory, not reading, and is not used.
**Any backtest of an AI on seasons it was trained on is worthless, names hidden or not.**

## What this means for the player files

- Use Reddit for **facts a drafter can check**: out, hurt, back, suspended, traded, who took the snaps. A line that says he will miss games went
  with fewer carries and targets in weeks 1-4 in 2022-25 (+0.57, p = .016, 35 players) and in 2026 (+0.87, 18 players). This was
  one of the kinds looked at, not a frozen rule. The title study (`../reddit-summer`) found the same about games missed.
- A job quote, a camp report or a clever argument may be good to know. It is not a reason to move a player up or down.
- No buy or fade mark from any of this.
- Not tested here: whether the summaries are accurate, or nice to read.

## Limits

- One season is about 130-170 players. An effect under about +0.35 SD can be missed in one season; small effects are not ruled out.
- Test 2 changed the reader and the season together, and the 2026 price is the draft-day board (FFC, ESPN and Sleeper positions give +0.31, +0.25 and +0.26).
- 2026 lines were labelled by Haiku 5.5, earlier ones by Opus 5.6. Haiku calls far more lines a job line.
- The 2025 price list is shorter than the others (139 names).
- Up to about 78 posts and comments a player were read, chosen by word rules plus 8 at random, not every comment.

## Files

`collect.py`, `keep.py` (fetch), `units.py` (match, hide names, choose), `lines.py`, `LINES.md`, `TASK_LINES.md`, `AFTER_LINES.md` (test 1),
`READER.md`, `TASK_SUMMER.md`, `AFTER.md`, `read_clean.py` (test 2), `check_lines.py`, `agree.py`, `check_summer.py` (are the answers whole),
`grade_lines.py`, `job.py`, `grade_summer.py`, `grade.py` (scores), `case.py` (one player), `recheck_titles.py`. `local/` holds the Reddit text and
the answers and stays on this machine.

What comes next, and what is ready for it: `NEXT.md` (simulated drafts with and without this context).
