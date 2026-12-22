# What should the summer scrape look for? Written 2026-12-22, before labels met outcomes

**Question.** Of the things a Reddit post title reports about a drafted player
between June 1 and the draft, which say something his draft price does not?

**Data.** Post titles of six summers (2021-2026), `engine/reddit-scraper/backfill.py`:
a search per drafted player in his team's subreddit, r/fantasyfootball and r/nfl.
June 1 to September 5 each year, or the day before the season's first game if that
is earlier. One row is one (post, player). The same story posted again
within three days counts once. Left out before labelling: titles that end in a
question mark, highlight clips of earlier seasons, posts naming five or more
drafted players, and obvious junk (`JUNK` in `batches.py`).

**Labels.** Readers see the title only, names replaced by [P] (the player) and [Q]
(anybody else), teams and years removed. They give a type, a direction (+1 good for
[P], -1 bad, 0 neither) and a source. Rubric: `RUBRIC.md`. They never see an
outcome, a price or the season.

**Outcome.** Standard points per team game, minus what the 12 players nearest in
price at his position that year imply, in standard deviations (`summer_outcomes.py`, the
method of `research/reddit-backtest`). 2026 counts through week 15, earlier years
through week 17. Prices: FFC standard ADP; 2026 the saved draft-day board.

**Primary test.** For each type and direction with 25 or more player-seasons: mean
outcome of player-seasons with such a report, against player-seasons of the same
year and position without one, 95% bootstrap interval clustered by player.
Benjamini-Hochberg at 10% over all cells tested.

**Secondary, named now.** (a) touches plus targets in weeks 1-4; (b) points per game
played (does he beat price when he plays?); (c) named reporter, coach or club against
fan or analyst; (d) last 21 days against earlier; (e) price rank above 100 against 1-100;
(f) two or more separate reports of a type against one; (g) each year alone, as a
stability check.

**Not a finding.** A cell found by looking again after the results, unless labelled
so. The 2026 stories (`CASES.md`) are chosen by outcome: they show what was
knowable and why it was missed, never how often such a tip is right.

**Known holes.** Reddit search returns at most 250 posts, newest first, so a player
who later became a star has fewer old posts; TERMS searches fill in. Subreddit
habits change over six years. ADP is a late-August average, so late news may be
only partly in the price: that is what a drafter faces too.

## Second test, added 2026-12-22 before any label existed: a reader with the whole summer

A reader gets, for each of the drafted players of 2026 (price rank 1-200), every
title and wire post from June 1 to September 5 that names him or a teammate at
his position (Reddit titles, seven Bluesky news accounts paged back), and his
price. It answers: better than price, worse, or no call; how sure (1-3); the one
report the call rests on; and that report's type. The reader is Claude Haiku 5.5,
whose training ends in June 2026, so it cannot know the season; the larger models
in use here could.

Primary: slope of the outcome (SD against price) on the call (-1, 0, +1), 95%
bootstrap interval. Secondary: calls with sureness 3; by report type; calls that
rest on something the drafted-with corpus did not hold. For comparison, the notes
of 2026 scored +0.15 (-0.03, +0.34) in `research/reddit-backtest`.

The labels of the first test are also made by Haiku 5.5 for the same reason, with a
second reader (Opus 5.6) on 400 titles for agreement.

## Change before unblinding, 2026-12-22

Run on random labels, the first version of the primary test called 17% of cells
significant at 5%: it took the comparison group's mean as exact, and a much-discussed
player collects every kind of report. Before any label met an outcome it was replaced
by least squares with a term for each year-position and for the number of titles that
name him, errors clustered by player. False alarms on random labels are in README.md.
