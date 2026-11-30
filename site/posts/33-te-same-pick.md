# 33 — An elite tight end is worth having, not worth reaching for

**Confidence: Medium / High** (Medium for the head-to-head holds in all three scoring formats and all eight drafts but rests on 26 early picks; High for the drop in top-6 odds after round 4, from 139 picks; no rule about *when* to take a tight end is supported)

> **Draft-card backtest, corrected 30 November 2026.** We replayed
> simulated drafts (twelve seasons in two rooms, six in a third) to test
> the draft tool's rules against simply taking the next player on the
> board ([the verdict](https://github.com/Zinkelburger/Fantasy-Football-Tool/blob/main/research/draft_card_backtest/VERDICT.md)). A first run had a simulator defect
> (week-1 lineups were set before any free-agent pickup) and is
> withdrawn; an earlier version of this note quoted it.
> The draft tool's tight-end gate (hold back a tight end priced after
> the current pick in rounds 5 to 9) never changed a single pick, so it
> says nothing for or against a tight-end round rule. Filling every
> starting slot, kicker and defense last, is kept because a complete
> lineup needs it, not for a measured gain: alone it was −5.6, −4.7 and
> +7.0 all-play per thousand games in [the verdict](https://github.com/Zinkelburger/Fantasy-Football-Tool/blob/main/research/draft_card_backtest/VERDICT.md), none
> distinguishable from zero.
> Inside this simulator no draft rule could be told apart from taking
> the next player on the board, at a resolution of about 0.15 to 0.3
> wins a season.

> **Rewritten 30 November 2026.** This post used to end with "never
> shop for a tight end in rounds 5 to 9." Our own numbers don't support
> that, so we withdrew it. Tight ends taken in rounds 5 to 9 still came
> out slightly ahead of the receivers and backs at the same picks; in
> the championship test, forcing one in round 5 or 6 did the best of
> every forced round (not distinguishable from just taking the board);
> and two other findings ([11](#/blog/11-audit-your-own-drafts),
> [36](#/blog/36-draft-order)) found no penalty there either.

## TL;DR

The instinct that a receiver or running back is obviously a better use of an early pick than a tight end turns out to be wrong. From 2018 to 2025, tight ends drafted in the first four rounds returned more than the receivers and backs taken at the same picks 69% of the time, and they busted at half the rate. The odds of an elite season drop steeply after round 4, but the price drops with them.

When we tested championships instead of points, the advice narrowed: **don't plan when to take a tight end.** Every drafter who committed to a round in advance did no better, and usually worse, than one who just took the board and let the position come to him. An elite tight end is worth having — he isn't worth reaching for.

## How you compare a tight end to a receiver

You need one currency. Ours is **points above the last starter at that player's own position** — the TE12 season for tight ends, the RB30 and WR30 seasons for backs and receivers in a 12-team league. The logic is simple: whichever position you skip at this pick, you'll fill later from what's left. So the gap between the tight end's number and the same-slot receiver's number is what your lineup actually gained or lost by choosing.

## Early tight ends win the trade — by not cratering

For each tight end drafted in rounds 1 to 4, we compared him to the average of every receiver and back drafted within six picks of him.

![Every early tight end from 2018 to 2025, showing how many season points you gained or lost by taking him instead of the receivers and backs at the same pick. Blue bars mean the tight end returned more — 18 of the 26 picks. Travis Kelce's seasons are in bold.](figures/te_same_pick.png)

| | Standard | Half PPR | Full PPR |
|---|---|---|---|
| Tight end beat his same-slot alternatives | 69% | 69% | 65% |
| Net season points per pick | +19 | +25 | +34 |
| Same, with Travis Kelce removed | +6 | +9 | +13 |

Kelce's seven seasons carry a big share of that, and it's only fair to say so. But even with him removed the early tight end was still the slightly better use of the pick, in every format. Never worse.

The reason isn't that elite tight ends boom more often. It's that they almost never collapse:

![How often early picks boom or bust. Early tight ends boom about as often as the receivers and backs taken at the same picks, but bust 8% of the time against their 20 to 24%.](figures/te_boom_bust.png)

| Group | Boom | Bust |
|---|---|---|
| Tight ends, rounds 1–4 | 54% | **8%** |
| Receivers at the same picks | 46% | 24% |
| Backs at the same picks | 50% | 20% |

Comparable upside, a third of the downside. Eight drafts produced exactly two early-tight-end wipeouts against dozens of round-2 and round-3 zeroes at receiver and back. The market lets fifteen-plus receivers and backs go in the first four rounds and only two or three tight ends — and the ones it lets through that filter are the position's sure things.

## The odds fall steeply after round 4

![The odds a drafted tight end finishes as a top-6 tight end, by the round he was drafted in. It falls from 86% in rounds 1 and 2 to 53%, 30%, 16%, and 14% — and the drop is the same in all three scoring formats.](figures/te_cliff.png)

| Drafted in | Finished top-6 | Finished outside the top 12 |
|---|---|---|
| Rounds 1–2 | 86% | 0% |
| Rounds 3–4 | 53% | 21% |
| Rounds 5–6 | 30% | 52% |
| Rounds 7–9 | 16% | 59% |
| Rounds 10–13 | 14% | 64% |

Past round 6, where a tight end is drafted tells you little — a round-7 tight end and a round-12 tight end have similar odds at different prices. We used to turn that into a ban on rounds 5 to 9. The rest of the evidence doesn't back the ban: at the same picks, middle-round tight ends still came out slightly ahead of the receivers and backs taken there (by amounts small enough to call even), and nothing we tested found a penalty for taking one when the board offers him.

What the cliff does tell you is what to expect. A round-5-to-9 tight end is a coin flip at best to be a weekly starter, so don't count on an elite season from him, and a second dart later is cheap insurance.

And do draft one. Living off the waiver wire at tight end is drying up — three, two and three top-8 tight ends went undrafted in 2020 through 2022, then zero, one and zero in 2023 through 2025.

## But does any of it win championships?

Everything above counts points, and points aren't trophies. So we tested the thing that actually matters: we forced a drafter to buy his tight end in a fixed round, swept that round from 2 to 12, and ran 3,600 seasons of each version against an identical league.

**Nothing reliably beat just taking the board.** A drafter with no tight-end plan at all won the title 19.8% of the time. Every version that committed in advance did worse, or was too close to call.

What decided it wasn't *which* round — it was **what you had to pay**:

| How the tight end was bought | Championships |
|---|---|
| No plan — take the board, let him fall to you | **19.8%** |
| Forced in round 2 (reaching ~8 picks) | 16.1% |
| Forced in round 3 (paying his exact price) | 18.1% |
| Forced in round 4 (slight discount) | 18.4% |
| Forced in round 10, plus streaming | 17.6% |

The more you overpaid to guarantee yourself a tight end, the more championships you gave away. The best forced rounds were 5 and 6, a fraction of a point *above* the no-plan drafter (+0.6 and +0.8, each give or take 0.8): too close to call, and the opposite of a trap. And the no-plan drafter's most common tight end was Travis Kelce — taken about 15 picks *after* his going rate, because he fell.

That's the whole lesson, and it's the one thing everything on this site keeps repeating: **let him come to you.** An elite tight end is worth having. He is not worth reaching for. If the best tight end on the board is also the best player on the board when your turn comes, take him. If getting him means jumping the queue, take the running back or receiver instead.

(Two honest limits: any hard rule costs a drafter something, so this can't prove the elite tier is *uniquely* bad — only that planning ahead is. And championships are rare enough that this run can only see swings bigger than about 1.7 points; the smaller gaps above are too close to call.)

## Scoring format moves the dial

![Net season points gained by taking the tight end over the receiver or back at the same pick, split by the round he went in and by scoring format. Every bar is positive, and the blue standard bars are the smallest of the three in every round band.](figures/te_when.png)

Every tight-end edge above grows as receptions get more valuable, because elite tight ends are 90-catch players while the TE12 catches about 50. The overall edge goes from +19 points in standard to +34 in full PPR. In a PPR league, move the elite tight ends up about half a round to a round from where you'd take them in standard. In a standard league an elite tight end is at his least valuable — still real, but a luxury rather than a priority.

## Where we might be flattering the tight end

Two biases both push the same way, and they're worth stating. A dead tight-end pick only costs you the TE12 baseline (about 80 points), while a dead running back pick costs the RB30 baseline (about 110) — so busts hurt less on our scale at tight end. And the yardstick gives receivers and backs no credit for bench value: a WR35 season still covers a bye week, where a TE9 season gets cut.

Those two together are big enough to explain the modest middle-round numbers, which is why we read the middle rounds as about even rather than as an edge. They are not big enough to explain the first-four-rounds result or the cliff.
