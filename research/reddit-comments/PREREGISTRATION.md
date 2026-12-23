# Can past summers' comments teach us what to read? Written 2026-12-22, before any comment met an outcome

**Question.** `research/reddit-summer` read post titles only. Do comments and post bodies hold
something a drafter could have used, and which kind? Learned one season at a time, 2022 first.

**Walk-forward.** Summer 2022 is for learning. The reading guide written from it is frozen and
used on 2023; what 2023 teaches goes into the guide used on 2024; and so on. A season's score is
always made with a guide that never saw that season. 2022's own score is practice, not evidence.

**Text.** Comments and bodies from June 1 to the day before the draft (`pairs.last_day`: September 5
or the day before the opener), by the comment's own date, not the thread's. Players: drafted that
year (FFC standard; 2026 the draft-day board). Teams: week 1 rosters, because the price files carry
the team a man ended the season with.

**Reader.** One file per group of players, names, teams and coaches hidden. For each player the reader
writes a summary, lists the items worth knowing, and calls him better (+1) or worse (-1) than price, or
0. Afterwards, asked separately, it names every player it recognised.

**The reader may remember.** Opus 5.6 knows 2022-2025 and part of 2026. So each season is scored
three ways: all players, players it did not recognise, and for 2026 a second reader, Claude Haiku 5.5,
whose training ends in June 2026. If the edge lives only in recognised players, it is memory and will be
called that.

**Outcome.** `reddit-summer/summer_outcomes.py`: standard points per team game against the 12 players
nearest in price at his position, in SD. Second: touches plus targets, weeks 1-4.

Left out: the first man drafted at each position each year. Nobody was dearer, so what his price implies is
extrapolated, and wrongly (first receivers average -0.88 SD). Decided on prices before any reading existed.

**Primary.** Slope of the outcome on the call, 2023-2026 together, players not recognised, 95% interval
clustered by player.

**H1, from the 2026 cases, tested on 2022-2025.** Items where somebody present *counted* reps or named
a task over days, or a reporter did, point the right way more often than praise, argument or opinion.

**Secondary.** Each kind of item; first-hand against relayed; votes; early against late; price rank over
100 against 1-100; items the title study already had against items only in comments. Benjamini-Hochberg
at 10% over all kinds tested.

**Not evidence.** Case studies chosen by outcome. They suggest rules; the next season tests them.

## Change, 2026-12-22, after the first 2022 reading: whole-summer reading is void for 2022-2025

14 of 16 files were read by Opus 5.6 and joined to results before recognition was known: 83 calls, 75%
right, +0.44 SD a step. The first reader asked then named 11 of 11 players correctly. That is memory, and
the items it picked are tainted by it too. Those numbers are not evidence and are not used. Instead:

- **Kinds of line, 2022-2025 and 2026.** Every line is labelled alone, shuffled over all players and files,
  names hidden (`lines.py`, `LINES.md`). The reader never sees who else a line belongs with, the price or the
  date. Afterwards it names the players it recognised; those lines are left out in a second run.
- **Walk-forward** is done by rule, not by a reader: a score built from 2022's kinds of line is frozen and
  applied to 2023, and so on. Primary: slope of the outcome on that score, 2023-2026 together.
- **Can an AI that reads everything beat the price?** Only 2026, only Haiku 5.5.
- H1 and the secondary list stand. Seen before this change: 2022's tainted item table, in which counted
  reports, camp plays and lines against the price looked best.
