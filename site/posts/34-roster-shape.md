# 34 — Roster shape: we retracted this one

**Confidence: Low** (for every comparison between roster shapes, because the test was built wrong; the one result that survives, what the waiver wire is worth, is High)

> **Updated 30 November 2026.** This post used to say roster shape
> doesn't matter as long as you work the waiver wire, and that a
> set-and-forget manager should stay balanced and take a backup
> quarterback. The research behind it was retracted on 5 August 2026,
> the day it was written, and this page was never updated. The test
> forced the drafter to fill position quotas, which made it reach past
> better players, and most of the quotas quietly banned a backup
> quarterback or tight end. So its shape comparisons — including the
> backup-quarterback advice — can't be read. The question was
> re-asked properly in [finding 36](#/blog/36-draft-order).

## TL;DR

We tried to price roster shape by telling a drafter exactly how many of each position it had to end up with. That design was broken in two ways, and together they make every shape-versus-shape number meaningless. One number survives: switching the waiver wire off cost the same team about 31 points a season, which matches [our waiver research](#/blog/22-waiver-wire-reality) from a completely different direction. For the questions this post was trying to answer, read [finding 36](#/blog/36-draft-order).

## What went wrong

**Quotas make the drafter reach.** Told it must take, say, nine running backs and three receivers, the drafter passes on better players to fill the count. Measured at the draft table, before a single game is simulated, every running back and receiver template gave up about 10 to 11 points of drafted talent compared with drafting freely. A test that starts each plan 10 points behind will report the plan as bad, whatever the plan is.

**The running back and receiver templates weren't testing running backs and receivers.** Every one of them also pinned the roster to exactly one quarterback and one tight end, while the free drafter naturally ended up with about two quarterbacks and between one and two tight ends. So those templates were mostly measuring "no backup quarterback or tight end", not the back/receiver split. That's why the one template that allowed a second quarterback was the only one that cost almost nothing.

## What survives

Turn the waiver wire off and the freely drafting team scores about 31 fewer points a season. That is the wire's value, and it lands right on the +30 to +33 our separate waiver study found. Two independent measurements, one answer.

The templates also hurt more with the wire switched off. That points at the right mechanism — drafted depth and waiver claims substitute for each other — but the per-shape numbers inherit the reaching problem, so the order of the shapes can't be used.

## Where the question actually got answered

[Finding 36](#/blog/36-draft-order) asked it properly, with tests that force *when* you may draft a position rather than how many you must end up with:

- Late running backs versus late receivers: no measurable difference.
- A backup quarterback: no measurable difference in titles.
- A backup tight end: slightly worse than taking nobody.
- Quarterback timing: the one draft-order choice that moves results.

## The lesson

If an experiment forces a roster to look a certain way, check what it had to give up to get there before reading the result. A rule that costs 10 points of talent will show up as "this shape is bad".
