# 06 — Pay for a QB if you like — never plan to stream one

**Confidence: Medium** (the price data, a recheck in the current simulator and [finding 36](#/blog/36-draft-order) agree; the effects are moderate rather than huge)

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

> **Updated 30 November 2026.** The simulated records this post used to
> quote (.592, .591 and .563 all-play) came from version 3 of our
> simulator, which our own rules now say is too old to quote. The
> conclusions stand on newer evidence: a recheck in the current
> simulator found an early quarterback fairly priced, and
> [finding 36](#/blog/36-draft-order) measured what waiting costs. The
> numbers below are now from those. This post also used to point at
> [finding 14](#/blog/14-qb-round-sweep) for a "rounds 4–6 sweet spot";
> that finding is now Low confidence, so it isn't cited for the rule
> any more.

## TL;DR

Expensive quarterbacks are worth it — they're just not a bargain.
Taking one early neither helps nor hurts in our league. What hurts is
waiting: in the current simulator, a team that took its first
quarterback from round 10 finished about 17 points a season below an
average team, against about 10 above for one that took him from round
4. And most years the waiver wire holds no good quarterbacks at all.

## What the market gets right

Quarterback has the biggest point gap of any position: the guys
drafted early average around 21 points a game, and the ones drafted
late around 13. So paying up buys real points. But the draft already
knows this. In the current simulator, stopping a disciplined drafter
from taking a quarterback early moved its all-play record (your record
if you played every team every week) by +0.005, give or take 0.010 —
nothing. You get what you pay for, exactly. Against sharper drafters
than our family, who don't let quarterbacks slip, the early option
actually gained value.

## What actually costs you

Waiting is the mistake. In [finding 36](#/blog/36-draft-order), every
round a team waited on its first quarterback cost it points, about 27
a season from round 4 to round 10. The reason is supply. In two of the last six seasons, zero waiver-wire
quarterbacks finished in the rest-of-season top 8, and the rare hits
were only obvious in hindsight. With twelve teams rostering about 24
quarterbacks, essentially every startable passer is already owned.

## The hindsight test

We also ran drafts where an oracle knows how the season turns out.
In 69 of 72 of those perfect drafts, the oracle takes the season's
actual best quarterback in round 2 or 3 — the right QB is a bargain
every single year. "Fairly priced" just means nobody knows which one
he is in August.

## The rule we'd actually use

Don't reach for the first quarterback off the board. But when a top-6
guy is still sitting there in rounds 3 through 6 — Josh Allen at pick
30 in our 2024 draft, who finished as the QB2 — take him, and never
leave the draft planning to stream the position. One caveat: our
league scores 4 points per passing touchdown. At 6 points, paying up
early would probably become a genuine edge, not just a fair trade.

