# 39 — Opportunity scores: what a player's touches are worth

**Confidence: High / Medium** (High as a description of a player's job: five seasons of play-by-play, 26,000 player-games; Medium as a predictor of next week, after a September correction to how we tested it)

> **Updated 30 November 2026.** This post used to call the score fully
> held out and say usage beats last week's box score, full stop, with
> the rest of a player's points being pure luck. Two later checks
> changed that. On 15 September we found our next-week test had reused
> model prices fitted on the season it was grading, so it wasn't truly
> held out. Redone properly (24 September), usage still predicts next
> week with less error than actual points at every position — but a
> mix with 20 to 30% actual points does better than usage alone, and
> about a third of a player's gap between actual and expected points
> carries into the next season. The gap is partly skill, not just luck.

## TL;DR

A player's opportunity score is what his carries, targets and pass attempts are normally worth, before anything he did with them. It describes a player's job very well. As a guide to next week it beats last week's box score on its own at every position, but the best guide gives the box score some weight too. It is what the weekly QB/RB/WR/TE table on this site ranks by.

## What it is

Fantasy points are usage plus everything that happens after the snap. The usage half is sticky: a running back who gets 18 carries and 4 targets this week will probably get about that next week, because that is his job. The other half — whether a goal-line carry becomes a touchdown, whether a deep target is caught — is much less sticky, though not zero: it mixes skill, randomness and whatever our model leaves out. The opportunity score keeps the first half.

Every touch is priced by where on the field it happened and, for targets, how far downfield it was thrown. A carry from the 5-yard line is worth more than one from midfield; an end-zone target is worth more than a screen. Add up a player's touches at those prices and you have his expected points for the game. Average that over recent games, leaning on the newest, and you have his opportunity score.

## How well it works

Fit on 2021 to 2024 and scored on 2025, expected points explain about 54 to 62 percent of the game-to-game variance in actual points, depending on position. Over a full season the two lines come together: per-game expected points and per-game actual points correlate at .92 to .97 by position. The number is not a guess at talent. It is a description of the job.

For prediction, the corrected tests say two things. Usage has lower next-week error than a running average of actual points at every position. And blending in 20 to 30% of actual points beats usage alone — which fits the finding that part of the gap between actual and expected points carries over.

We also checked our prices against the ffverse expected-points model, a far more elaborate one that prices every play separately. The two agree at .95 to .98. The simpler model gives up almost nothing, and every price is a number you can read off the table in the full write-up.

## What to do with it

Lean on opportunity score for who to start, give actual production some weight, and treat the matchup as a distant second. A receiver scoring well above his usage will usually come back toward it, but only part of the way; one scoring below it will usually rise, again only part of the way. On the waiver wire, a jump in a player's expected points is the early sign of a new role — but the claim that measurably pays is [the one that fills a hole](#/blog/22-waiver-wire-reality); whether churning your bench costs you is not settled.

The table updates Tuesday and Saturday mornings from the official play-by-play, with the week's Vegas team totals and the NFL injury report beside it.
