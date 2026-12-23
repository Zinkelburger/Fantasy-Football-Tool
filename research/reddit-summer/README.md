# What the summer's Reddit posts were worth, 2021-2026

Question (2026-12-22): what should the scraper have found before the 2026 draft, what turned
out true, and what should it look for in 2027?

45,610 post titles from June 1 to the draft, six summers, rebuilt with
`engine/reddit-scraper/backfill.py`; 14,661 titles about a drafted player labelled by a reader
who saw neither the player's name nor the result. Outcome: standard points per team game against
the 12 players nearest in price at his position that year, in standard deviations (SD); 2021-2025
through week 17, 2026 through week 15. Design fixed first in `PREREGISTRATION.md`.

## Answer

1. **Reddit tells you who is hurt. It does not tell you who breaks out.**
2. **The 2026 scrape missed most of the summer.** It began on August 10 and never opened ten team
   subreddits (ATL, CAR, CLE, DEN, LAC, MIN, NO, NYJ, TEN, WAS). A sweep reads only what is on the
   front pages that day. Searching each player's surname finds old posts at any time.
3. **Even what we had was often dropped:** the rules did not know "workhorse", "majority of the
   carries", "leading in catches", "favorite target" or "split". Now they do.

## What held up

Player-seasons with the report against the others. "Beat" is the share who beat their price; 50% is
a coin flip.

| report | n | SD against price (95%) | beat |
|---|---|---|---|
| hurt three weeks or more, newest report a live status, still open at the draft (`reports.open_injury`, by rule) | 29 | -0.55 (-0.82, -0.29) | 24% |
| said to miss games | 147 | -0.44 (-0.64, -0.24) | 40% |
| dearer back, when a named report gives a cheaper team-mate the job (2021-2025) | 29 | -0.45 (-0.79, -0.10) | 31% |
| a play in camp, described (all 565; by a named reporter +0.31) | 565 | +0.22 (+0.09, +0.36) | 55% |

- "Said to miss games" was negative and camp plays positive in all six years.
- Bad plays in camp score the same as good ones (+0.19): the report means he is on the field and
  being thrown to, not that he looked good.
- The first and third rows were chosen after seeing results: the first after reading the 2026 cases
  and trying several cut-offs (2021-2025 alone: n=26, -0.55), the third was written from the 2026
  cases and tested on 2021-2025, where it was one of five lines tried (p=.012). In 2026 itself the third shows nothing (n=7).

## What was worth nothing

| report | n | SD against price (95%) |
|---|---|---|
| praise ("looks great", "breakout") | 459 | +0.08 (-0.07, +0.23) |
| how he will be used, promised | 279 | -0.09 (-0.22, +0.04) |
| "committee", "split" | 152 | -0.09 (-0.28, +0.09) |
| named the starter or lead back | 217 | +0.13 (-0.02, +0.29) |
| new contract | 118 | +0.10 (-0.10, +0.31) |
| fans' and analysts' opinions, for / against | 554 / 207 | -0.06 / -0.04 |

"Hurt" and "back at practice" look bad alone (-0.18, -0.27), but not once "said to miss games" is
accounted for: players only hurt or back finish at their price (n=362, beat 51%).

**An AI that read everything did no better.** Claude Haiku 5.5, whose training ends before the
season, read every report on each of 174 drafted players and called 120 of them better or worse than
price: 50% right, slope +0.07 (-0.11, +0.25). It called Chuba Hubbard, the year's biggest hit, down.

## So, for 2027

- Collect from June 1, all 32 team subreddits, by player: `backfill.py --seasons <year>`.
- Use the reports as dated facts in the player file. Do not let an AI turn them into picks.
- Look for: an injury that is still open after three weeks, above all when the coach gives no return
  date; a local reporter **counting** (carries with the first team over a week, snaps, catches);
  a report about one back, read as news about the other back too.
- Ignore: praise, promised usage, "committee", fans' arguments, a first rep on day one.

`CASES.md` has the 2026 stories.

## The rules against the reader

Scored by `rules_score.py` on 2024-2026 titles (the rules before this study in brackets). The word lists
were changed on 2021-2023 titles; the words from the 2026 cases, and the fix below, came from reading
later years too, so this is a check, not a clean test.

| line | right when written | share of the reader's reports found |
|---|---|---|
| OUT or HURT | 77% (75%) | 54% (52%) |
| BACK | 63% (60%) | 39% (33%) |
| ROLE | 85% (82%) | 22% (11%) |

"Right" means the right kind of report, not the right direction: about one role line in 25 said the
opposite of its title ("unlikely to have every-down role" made `every-down role`), or gave a man a
team-mate's job. Fixed on 2026-12-22 by reading all 265 role lines: a job he does not have now reads
"not ...", and only sentences that name him, or say "he", count.

Most role reports still make no line. A line is a pointer to check, not a complete record.

## Limits

- One reader labelled the titles. A second (Opus 5.6) agreed on the type of 77% of 400.
- On random labels 6.1% of cells came out "significant" at 5%.
- Search returns 250 posts a query, newest first: older summers of famous players are thinner.
- Effects are small. The difference between healthy players with camp plays and the rest is under a
  point a game; the whole summer's reports together correlate +0.17 with beating price.
- Titles only. Matthew Golden's best evidence was in post bodies: opening line-ups typed out in
  practice threads. `summers.jsonl` keeps the bodies; nothing reads them yet.
- Rechecked on 2026-12-22 with every team a player was on that summer searched (the saved price files had
  listed some players under the team they were traded to later). 291 missed titles were added; no headline
  result moved by more than about 0.02 (OUT -0.44 to -0.45, CAMPPLAY +0.22 to +0.23).

## Files

`pairs.py`, `batches.py` (titles to label), `summer_outcomes.py`, `analyse.py` (first test), `combine.py`
(all kinds together), `rules_test.py`, `rules_score.py` (word rules), `open_injury.py`, `long_injury.py` (open injuries),
`lessons_test.py` (backfields), `dossiers.py`, `grade_calls.py` (the AI's calls), `case.py` (one player's
summer). `local/` holds Reddit text and labels and stays on this machine; `results/` is committed.

```bash
.venv-reddit-scraper/bin/python engine/reddit-scraper/backfill.py --seasons 2021-2026
cd research/reddit-summer && ../../.venv-league-sim/bin/python analyse.py
```
