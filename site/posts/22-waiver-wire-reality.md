# 22 — The waiver wire is worth about 30 points a season, and it comes from filling holes

**Confidence: High** (2,160 paired seasons, three drafting styles, same seeds; this replaces an earlier, buggy run)

> **Updated 30 November 2026.** This post used to say the wire was
> worth 5 to 12 points a season. The research behind it was corrected
> on 5 August 2026 and this page wasn't: two bugs in our simulated
> waiver code sabotaged the team that was *allowed* to claim. It spent
> about a quarter of its claims on players already out for the year,
> and when a rival sniped its claim it left the starting slot empty
> instead of grabbing the next body. Fixed, the answer roughly tripled.
> The shape of the advice didn't change — fill holes, don't churn —
> but the size did.
>
> **A second caveat, added the same day.** A later check found another
> simulator defect: week-1 lineups were set before any free-agent
> pickup, so a team missing a starter played week 1 with the slot empty.
> The size of the wire's value (about 30 points) is well clear of what
> that could move. The ranking of waiver *policies* is not: hole-filling,
> bench-shopping and weekly churn differ by 0.5 to 5.6 points, small
> enough that the defect could reorder them. Read "churn costs five
> points" below as unsettled until a rerun.

## TL;DR

We ran the same team through the same season twice — once allowed to use the waiver wire, once forbidden. The wire was worth about 30 points a season, about three points of all-play, roughly what getting your quarterback timing right is worth. Every bit of it comes from filling empty starting slots. Claiming upgrades every week came out a little *worse* than claiming only when you have a hole, though that ordering is small enough to be unsettled (see the second caveat).

## The experiment

Identical draft, identical opponents, identical schedule and luck — the only difference was permission to make waiver claims. We ran it for three different drafting styles, 2,160 paired seasons in all, and all three agreed: +30, +31 and +33 points a season, each give or take about 5.

## Only the holes matter

Then we held the drafter fixed and changed how it used the wire:

| How the team used the wire | Points vs no wire | Claims a season |
|---|---|---|
| Only fill an empty starting slot | **+35** | 4 |
| Shop the bench every third week from week 6 | +36 | 7 |
| Hunt for an upgrade every week | +30 | 14 |

Filling holes is where the value is. In this run the extra ten claims the weekly churner made *cost* it about five points, because it dropped real depth for players who were only hot for a week, and at running back the churn turned a small gain into a loss. Those gaps are small enough that the week-1 defect could move them, so treat the ordering as likely, not settled.

## What one patched hole is worth

When the no-wire team had nobody to start at a position, here's what the same team scored there once it was allowed to fix it:

| Slot | Points from one patched hole |
|---|---|
| **QB** | **+14.3** |
| K | +8.4 |
| WR | +6.4 |
| TE | +4.8 |
| RB | +4.1 |

You start one quarterback and one kicker, so a hole there is total — you score zero — and a Wednesday claim is worth up to fourteen points. You roster six backs and receivers for five slots, so holes there are rare and shallow.

And holes are more common than they feel: a full roster that never touches the wire has an empty starting slot about seven times a season, mostly kicker (2.5), tight end (1.5) and quarterback (1.2).

## What you actually pick up

A waiver quarterback is a real player: 11.4 points a week while held, kept about six weeks, cut quickly only 12% of the time. Everything else is a body worth about 4.5 a week — fine when the alternative is zero, pointless when the alternative is your own bench. A waiver running back was cut within two weeks 40% of the time. That's why a [drafted backup QB adds nothing](#/blog/36-draft-order) — the wire plugs the same hole — and it matches [the bench-stash null](#/blog/19-bench-composition).

## What to actually do

1. **Never start an empty slot.** It's worth about 30 points a season and costs nothing.
2. **Go to the wire when a bye or an injury opens a hole.** Weekly churn came out a few points worse in this run, an ordering the week-1 defect could still change.
3. **Don't expect running back upgrades to pay.** They came out negative here, with the same caveat.
4. **A waiver quarterback covers a bye fine.** It doesn't fix waiting until round 10 to draft your starter — see [finding 36](#/blog/36-draft-order). The kicker gains are bye-week patching, not kicker skill, since [kickers are noise](#/blog/04-kickers-are-noise).

## Honest limits

The rival bots aren't sharp, and a better room would strip the wire faster. The policy comparison (holes only against weekly churn) awaits a rerun with the week-1 defect fixed. The no-wire team can't drop a player who's out for the year, so it carries some dead weight, which inflates the gap a little. And six real seasons are resampled, not added to: the paired seasons don't create new football.
