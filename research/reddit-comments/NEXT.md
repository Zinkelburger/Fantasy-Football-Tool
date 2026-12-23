# Next: does Reddit context build a better team?

**Done on 2026-12-22 for 2025 and 2026: `../reddit-draft/README.md`.** The owner chose Opus 5.6 for both the files and the drafts. What follows is the plan as it stood before.

**The owner's goal, 2026-12-22:** not beating the market with Reddit calls, but running simulated drafts in which the context is used while
the team is being built, and ending with a better team. Winning the league is what counts.

This study asked something narrower: one player against his price. Its answer (`README.md`) does not settle the draft question. Context may
help in ways it never measured: which of two men at one price fits this roster, whose backup to take, whom to avoid pairing.

## A test that would answer it

Same draft room, same seat, same seed, same model. One arm picks from the board and roster; the other also gets the summaries of the players
on offer. Score the finished teams over the season, as `research/draft_card_backtest` does (all-play, `simfl`), and compare the pairs. Write the plan
down first. That study's lesson: the number of **seasons** limits what can be known, not the number of simulated drafts.

## Which model may draft

A model that knows how a season went drafts from memory, whatever it is told. Opus 5.6 named 11 of 11 hidden players here.

| season | fair reader and drafter | note |
|---|---|---|
| 2026 | Haiku 5.5 (training data to June 2026) | the simulator's data stops at 2025: add 2026 first |
| 2025 | Opus 4.5 (to August 2025) | **retires January 22, 2027.** Haiku 4.5 (to July 2025) is the other choice |
| 2022-2024 | none found | good for building and debugging, never as evidence |
| 2027 | any model, Opus 5.6 too, frozen before the opener | the real test |

Opus 5.6 can build the simulator, write the prompts and review. It must not be the drafter, or the writer of the summaries, in a 2022-2026 result.
Two fair seasons can show a big gain or a harm; they cannot prove a small gain.

## What is ready

- `local/<year>/d*.md` and `refs.json`: every drafted player's summer, names hidden, 2022-2026. `local/threads_<year>.jsonl`: all the comments.
- Summaries already written by fair readers: `local/2025/opus45_a`, `opus45_b`; `local/2026/haiku_a`, `haiku_b` (`summary`, `items`, and a `call` to leave out).
- `read_clean.py`: runs a model with no tools and no project files.
- `engine/league-sim/simfl` (drafts, seasons, waivers) and `research/draft_card_backtest/rooms.py` (this league's draft rooms).
- `engine/league-sim/data/summer_teams.json`: the team each man was on that summer.

`local/` (about 900 MB) is on this machine only. It is Reddit text, the repo is public, and there is no other copy.
