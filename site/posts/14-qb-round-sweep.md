# 14 — Take your first quarterback in rounds 4 to 6

**Confidence: Low** (an older version of our simulator that we no longer cite; the "don't wait past round 10" half has since been confirmed by [finding 36](#/blog/36-draft-order), the "not before round 4" half has not)

> **Draft-card backtest, corrected 30 November 2026.** We replayed
> simulated drafts (twelve seasons in two rooms, six in a third) to test
> the draft tool's rules against simply taking the next player on the
> board ([the verdict](https://github.com/Zinkelburger/Fantasy-Football-Tool/blob/main/research/draft_card_backtest/VERDICT.md)). A first run had a simulator defect
> (week-1 lineups were set before any free-agent pickup) and is
> withdrawn; an earlier version of this note quoted it.
> In the corrected run, no earliest quarterback round from 1 to 6 could
> be told apart from round 4, and a "quarterback by round 6" deadline
> had positive estimates in all three rooms (+1.0, +11.3 and +7.7
> all-play per thousand games in [the verdict](https://github.com/Zinkelburger/Fantasy-Football-Tool/blob/main/research/draft_card_backtest/VERDICT.md)) with every
> interval crossing zero. So neither "not before round 4" nor "by round
> 6" is a rule with evidence behind it.
> Inside this simulator no draft rule could be told apart from taking
> the next player on the board, at a resolution of about 0.15 to 0.3
> wins a season.

> **Relabelled 30 November 2026.** This post used to say Medium-High.
> Every number below ran on version 3 of our simulator, which our own
> rules now say is too old to quote. Half of the advice has since been
> rechecked: [finding 36](#/blog/36-draft-order), in the current
> simulator, found waiting on a quarterback costs more every round you
> wait (round 4 about +10 points, round 10 about −17). The other half,
> "don't take one in rounds 2 or 3", has not been retested: finding 36
> didn't try those rounds, the table below shows only about 1 point for
> reaching, and [finding 06](#/blog/06-qb-timing) found an early
> quarterback fairly priced. Treat an early quarterback as a free
> choice, not a mistake, until it is.

## TL;DR

We ran eight computer drafters that were identical except for one
thing: the earliest round they'd take a quarterback. Rounds 4–6 came
out on top and anywhere from round 2 to 8 was nearly as good. The real
mistake was waiting past round 10, and that is the half a newer
simulator has confirmed.

## The experiment

Comparing quarterback strategies across different leagues and seasons
muddies everything, so we changed exactly one dial. Eight copies of
the same disciplined drafter, each banned from taking a QB before a
target round — round 2, 3, 4, 5, 6, 8, 10, or 12 — and otherwise
identical, each drafted through 720 simulated seasons in a room
modeled on our family's real drafts.

## The curve

| Earliest QB round | All-play record |
|---|---|
| 2 | .578 |
| 3 | .579 |
| 4 | .582 |
| 5 | .588 |
| 6 | .587 |
| 8 | .575 |
| 10 | .564 |
| 12 | .549 |

All-play is your record if you had played every team every week — the
least lucky way to score a season. The whole spread is about 4 points
of all-play, roughly half a win a year, with one clear peak at rounds
5–6. Reaching up to round 2 costs about 1 point; waiting until round
12 costs about 4. The penalty for too early is mild; the penalty for
too late is the real one.

## Why the middle wins

The top quarterbacks are genuinely better, but the worst starting QB
in a 12-team league still scores around 16 points a game — the
position has a high floor. Spend a round-2 pick on one and you've
skipped a running back or receiver, positions with no such floor
([finding 01](#/blog/01-robust-rb-wins)). Wait past round 10 and
you're choosing from the bottom of the startable barrel, and the
waiver wire can't rescue you at quarterback
([finding 06](#/blog/06-qb-timing)). Rounds 4–6 is where a
top-ten quarterback naturally drifts to in our league's draft rooms.

## Fine print

"Round 5" means the drafter *opens its window* there; the actual pick
usually lands somewhere in rounds 5–7 depending on the room. And all
eight of these drafters beat the family-modeled bots by a wide margin
regardless of QB plan — but that gap is about disciplined drafting in
general ([finding 03](#/blog/03-discipline-is-the-edge)), not
about quarterbacks. Don't read it as a QB effect.

