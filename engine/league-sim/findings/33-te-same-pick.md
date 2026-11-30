# 33 — Should you draft a TE at all? The same-pick test

> **Rewritten 2026-11-30** (season review, section 4). The old headline
> said "never rounds 5–9". This page's own evidence does not support
> that: the same-pick net is positive in every round band, including
> rounds 5–9 (section 3), and in the title sim the round-5 and round-6
> arms were the best two arms tested, though unresolved (section 6).
> [Finding 11](11-audit-your-own-drafts.md) found the dead-zone rule
> backwards in the league's real drafts, and
> [finding 36](36-draft-order.md) found TE timing flat. The headline and
> guidance below are now what the evidence supports. Whether the draft
> card's TE gate helps is a separate question; the earlier backtest's TE
> result is not evidence either way (its port had the rule reversed).

> **Draft-card backtest, corrected 2026-11-30** ([`research/draft_card_backtest/VERDICT.md`](../../../research/draft_card_backtest/VERDICT.md), preregistered;
> all-play ×1000 against plain board order, family / sharp / league
> rooms, 12 / 12 / 6 seasons). The first run had a simulator defect
> (week-1 lineups were set before any free-agent pickup) and is
> superseded.
> The tested TE timing gate (hold a TE priced after the current pick in
> rounds 5–9) never changed a pick, so it is evidence neither for nor
> against a TE round rule.
> Fill every starting slot (K and D/ST last) ships because a complete
> lineup needs it, not for a measured gain: alone it was −5.6 [−14.4,
> +3.1], −4.7 [−17.2, +7.9] and +7.0 [−5.6, +19.5].
> Inside this simulator no draft rule can be told apart from taking the
> next player on the board, at a resolution of roughly 0.15–0.3 wins a
> season; no gate survives Holm adjustment across the 23 contrasts.

**Confidence: Medium** for the head-to-head — consistent across
all three formats and 8 drafts, but 26 early picks concentrated in a
few players. **High** for the hit-rate cliff — n=139, and it matches
finding 29's independent cut. **No rule about TE timing is supported**:
every pre-committed timing lost or tied the board (section 6).

Yes, draft one. Take him when the board says he is the value, at any
round. Do not pay a premium to get one.

"A WR or RB at that pick is obviously better than a TE" fails the
data. From 2018–2025, the TEs drafted in rounds 1–4 out-returned the
WR/RBs taken at the same picks 69% of the time and busted at **half**
the rate (8% vs 20–24%). The market only lets two or three
heavily-vetted TEs go early each year while early WR/RBs bust
constantly.

The odds of a top-6 season fall steeply after round 4 (86% → 53% →
30% → 16% top-6). That is an expectation, not a ban: the price falls
with the odds, and the same-pick net stays positive in rounds 5–9
(+17 and +11, inside what the yardstick's pro-TE biases can produce,
so read those bands as "about even"). The whole effect scales with
receptions: weakest in our standard league, strongest in full PPR.

Section 6 tested titles. Pre-committing to *any* TE timing lost to
simply taking the board: reaching for the elite TE cost 3.7 points of
title rate, paying his exact market price cost ~1.7, and taking him at
a discount was free. The round-5 and round-6 arms were +0.6 and +0.8
(±0.8), the best of the sweep and not distinguishable from the board.
So the rule is **let the board decide: take a TE when he is the best
player left, never pay a premium to guarantee one, and do not punt the
position without a plan.**

## The yardstick

To compare a TE season with a WR season you need one currency. Ours:
**season points over the year's last-starter season at the pick's own
position** — TE12 and QB12, RB30 and WR30 by season total (12 teams,
2RB/2WR/flex). Call it "points over the last starter." Whichever
position you *don't* take at this pick, you fill later from the
draft's leftovers, so the difference between the TE's number and the
same-slot WR/RB's number is the season points your lineup gained or
lost by the choice.

Lower is worse. In the charts below, a WR/RB group sitting below the
TE means those picks returned less — not that you should have taken
them.

## 1. Every early TE vs the WR/RBs at his pick

For each TE drafted in ADP rounds 1–4 (26 picks in eight drafts),
compare his points-over-last-starter to the average of every WR/RB
drafted within ±6 picks of his ADP:

![Per-pick diverging bars: TE minus same-slot WR/RB, standard scoring](../figures/te_same_pick.png)

| | std | half | PPR |
|---|---|---|---|
| TE beat the same-slot WR/RB mean | 18/26 (69%) | 18/26 (69%) | 17/26 (65%) |
| net season pts per pick, all 26 | +19 | +25 | +34 |
| …Kelce's 7 seasons only | +77 | +99 | +121 |
| …ex-Kelce (19 picks) | +6 | +9 | +13 |
| ex-Kelce win rate | 12/19 (63%) | 12/19 (63%) | 11/19 (58%) |

A big chunk of "early TE pays" is the Kelce era. Remove him and the
early TE was still a slightly better use of the pick than the
same-slot WR/RB, in every format. Never worse. The 2025 rows preview
the post-Kelce version: Bowers at pick 18 lost to his slot by 51,
McBride at 26 beat his by 24, Kittle at 38 by 16.

## 2. Boom or bust — why the TE keeps winning the trade

Early TEs don't boom more. They almost never crater:

![Stacked shares of boom / in-between / bust for early TEs vs same-pick WR/RBs](../figures/te_boom_bust.png)

Standard scoring, early picks (rounds 1–4); boom = 25+ points over the
last-starter season, bust = 25 under:

| group | n | boom | in between | bust |
|---|---|---|---|---|
| Early TE, all | 26 | 54% | 38% | 8% |
| Early TE, no Kelce | 19 | 42% | 47% | 11% |
| Same-pick WR | 110 | 46% | 30% | 24% |
| Same-pick RB | 107 | 50% | 30% | 20% |

Comparable boom rates, one-half to one-third the bust rate. Eight
drafts produced exactly two early-TE wipeouts (Pitts 2022, Waller
2022) against dozens of round-2-3 WR/RB zeroes. The market drafts
15-plus WR/RBs in the first four rounds and two or three TEs; the TEs
it lets through that filter are the position's sure things.

## 3. When: the net value by round…

![Net value of taking the TE over the same-pick WR/RB, by ADP round band and format](../figures/te_when.png)

| ADP band | n TEs | std | half | PPR |
|---|---|---|---|---|
| R1–2 | 7 | +25 | +36 | +48 |
| R3–4 | 19 | +16 | +21 | +29 |
| R5–6 | 23 | +17 | +19 | +23 |
| R7–9 | 32 | +11 | +12 | +14 |
| R10–13 | 58 | +37 | +40 | +44 |

Positive everywhere. A drafted TE has beaten the WR/RBs at his slot in
every band, and round 10+ is the best cell on the board.

The yardstick flatters a TE pick two ways. A dead TE pick "only" costs
the TE12 baseline (~80 pts) while a dead RB pick costs the RB30
baseline (~110). And the WR/RB gets no credit for bench value — a WR35
season still fills your flex in bye weeks; a TE9 season is a cut. The
middle bands' +11-to-+17 is well inside what those two biases can
manufacture. The R1–4 and R10+ numbers are too big for that excuse.

## 4. …and the cliff that rules out the middle

![Odds a drafted TE finishes top-6, by ADP round band](../figures/te_cliff.png)

| ADP band | n | top-3 (std) | top-6 (std) | outside top-12 (std) |
|---|---|---|---|---|
| R1–2 | 7 | 71% | 86% | 0% |
| R3–4 | 19 | 32% | 53% | 21% |
| R5–6 | 23 | 22% | 30% | 52% |
| R7–9 | 32 | 0% | 16% | 59% |
| R10–13 | 58 | 7% | 14% | 64% |

(Half/PPR within a few points everywhere — the cliff is
format-proof.) Past round 6, TE ADP carries little information: a
round-7 TE and a round-12 TE have similar top-6 odds at different
prices. This page used to turn that into a ban on rounds 5–9 (the
"hallway"). The evidence does not support the ban:

- Section 3's same-pick net is positive in rounds 5–6 (+17) and 7–9
  (+11). Those numbers are inside what the yardstick's biases can
  manufacture, so they read as "about even", not as a trap.
- Section 6's title sim has the round-5 and round-6 arms as its best
  two (+0.6 and +0.8 ± 0.8 vs the board), the opposite of a trap.
- In the league's real drafts the dead-zone rule came out backwards
  (+0.59 SD, [finding 11](11-audit-your-own-drafts.md)), and the
  forced-timing sweep in [finding 36](36-draft-order.md) is flat.

What the cliff does support: a round-5-to-9 TE is a coin flip at best
to be a starter, so do not expect an elite season from him, and a
second dart later is cheap insurance. The three tiers below are
descriptions of where the market puts tight ends, not rules:

1. **Elite** — the ~2-3 consensus elite TEs, rounds 1–4. Historically
   fine-to-good on points; best in PPR. Section 6: take one only when
   he falls to you, never by reaching.
2. **Late** — round 10+, ideally two darts or a streaming plan
   (finding 05). Best net value per pick; 1-in-7 top-6 odds per dart.
3. **Middle** (rounds 5–9) — no measured penalty when the board offers
   him; no measured edge either.

Section 6 adds the rule that governs all three: **get there by
following the board, not by deciding in advance.** Every pre-committed
timing lost or tied the drafter who simply took the best player
available.

And yes, actually draft one: the live-off-the-wire punt is drying up —
undrafted top-8 TEs went 3, 2, 3 in 2020–22, then 0, 1, 0 in 2023–25
(finding 05) — and punting your only TE to round 10 with no streaming
plan measured −1.42 all-play in the sim (finding 20).

## 5. The format dial

Every TE number above grows from std → half → PPR while the same-pick
WR/RB alternative doesn't keep pace (elite TEs are 90-catch players;
TE12 catches ~50): the all-26 net goes +19 → +25 → +34, ex-Kelce +6 →
+9 → +13, the R1–2 band +25 → +36 → +48. Rule of thumb: in full PPR,
move the elite TEs up about half a round to a round from where you'd
slot them in standard. In our standard family league the elite door is
at its least valuable — real, but a luxury, not a priority.

## 6. Does any of this win titles? (sim v5, added 2026-08-06)

Everything above is **season points**. Points are not trophies. Does
buying the early TE raise the championship rate? `te_rN` refuses a TE
before round N then buys the best one left, swept N = 2…12 against an
identical field, 3,600 seasons per arm, paired on seed (sim *i* of
year *Y* faces the same room, seat and injuries in every arm).

Read this table through the **price** column, which is the whole
story:

| arm | price paid for the TE | all-play | vs ctl | titles | vs ctl (±se) |
|---|---|---|---|---|---|
| **control** (just take the board) | −15.4 (a discount) | .5957 | — | **19.8%** | — |
| TE in round 2 | **+8.4 (reached)** | .5726 | −.023 | 16.1% | **−3.7 ± 0.9** |
| TE in round 3 | +1.4 (at par) | .5728 | −.023 | 18.1% | −1.7 ± 0.9 |
| TE in round 4 | −2.8 | .5850 | −.011 | 18.4% | −1.4 ± 0.8 |
| TE in round 5 | −4.1 | .5865 | −.009 | 20.4% | +0.6 ± 0.8 |
| TE in round 6 | −6.3 | .5901 | −.006 | 20.6% | +0.8 ± 0.8 |
| TE in round 8 | −11.8 | .5921 | −.004 | 19.4% | −0.4 ± 0.9 |
| TE in round 10 | −23.1 | .5878 | −.008 | 19.0% | −0.8 ± 0.9 |
| TE in round 12 | −19.0 | .5880 | −.008 | 18.7% | −1.1 ± 0.8 |
| TE r10 + streaming | −23.1 | .5908 | −.005 | 17.6% | **−2.2 ± 0.8** |

**No arm beat the control.** Committing in advance to *any* TE
timing — early door or wait door — lost to simply taking the board and
letting the position come to you. That is
[finding 03](03-discipline-is-the-edge.md) again: discipline is
the edge.

**The gradient is in the price, not the position.** Title loss tracks
how far above market the arm had to buy: reach 8 picks and lose 3.7
points of title rate; pay par and lose ~1.7; take him at a discount
and the loss vanishes into noise. The control's own most-common first
TE is *Kelce* — at a 15-pick discount. The winning behavior was never
"avoid the elite TE," it was **"don't pay a premium to guarantee you
get one."**

**This does not overturn sections 1–5, and it does not confirm the
naive reading of them either.** Finding 33's +19 points was measured
on TEs who went *at their ADP in real drafts* — you can take that deal
when the board offers it. What costs you is pre-committing to the
position, because then you must pay whatever the room asks. Points and
titles come apart exactly there.

Limits:

- Any hard constraint on an ADP drafter costs something, so the sweep
  cannot prove the elite tier is *uniquely* bad — only that
  pre-commitment is.
- Paired title-rate resolution is ±1.7%. Every "unresolved" cell means
  too small to see at this n, not zero. Only the round-2 and
  wait-plus-stream losses clear that bar.
- The sim's room is the calibrated family field
  ([METHODS.md](METHODS.md)). A room that hoards TEs early would
  change the price column and could move the answer.

Reproduce: `venv/bin/python analysis/te_timing_titles.py -n 600`
(`--reuse` re-reports from the saved per-sim arrays).

## 2026 read (where the market put the tiers)

Prices from the ADP snapshot the draft tool ships (Sleeper where
available, FFC as fallback; fetched 2026-08-03), by scoring format:

| TE | std | half | PPR | tier |
|---|---|---|---|---|
| Trey McBride | 23 | 18 | 16 | elite |
| Brock Bowers | 30 | 19 | 21 | elite |
| Colston Loveland | 51 | 44 | 41 | middle |
| Tyler Warren | 59 | 51 | 50 | middle |
| Harold Fannin | 66 | 68 | 61 | middle |
| Tucker Kraft | 76 | 69 | 66 | middle |
| Kyle Pitts | 78 | 75 | 71 | middle |
| Sam LaPorta | 85 | 79 | 76 | middle |
| Kincaid · Gadsden · Henry · Goedert · Andrews · Ferguson | 87–105 | | | middle |
| George Kittle | 109 | 100 | 97 | late |

The elite tier in 2026 was exactly two players, McBride in round 2
and Bowers in round 3. Then thirteen tight ends were priced from pick
51 to pick 105, and Kittle at 109.

Read through section 6: **do not plan a draft around McBride or
Bowers.** At ADP 23 and 30 in standard they were par-price buys, and
paying par measured ~1.7 points of title rate worse than just taking
the board. If one of them is still there when the board says he is the
best player left, take him. A tight end in the 51–105 block is fine
when the board says he is the value; the earlier version of this
section said to skip the whole block, which the evidence above does
not support.

This is a snapshot of a market that moves through August. Re-check
before the draft rather than trusting these exact numbers.

(An earlier draft of this section ranked 2026 tight ends by the
projection model's predicted PPG and flagged where the model
out-ranked the market. [Finding 32](32-draft-sim.md) settled that the
model belongs nowhere near list order — every step from ADP toward it
made drafting worse — and the site retired the board, so this section
is market-only.)

## Methodology

- ADP boards `data/adp_2018..2025.json` (FFC 12-team), matched to
  gsis ids via season rosters (same matching as finding 29); every
  drafted QB/RB/WR/TE, n=1,352.
- Scoring: league-exact per-category floors (`player_model.league_pts`)
  with the reception knob at 0 / 0.5 / 1.0; weeks 1–17.
- A drafted player with no NFL season scores 0 (busts count, injuries
  count). Finishes are by season total, as in finding 29.
- "Same pick" = WR/RBs with ADP within ±6 overall picks, same draft.
- Reproduce: `venv/bin/python analysis/te_same_pick.py` (prints every
  table above and writes the four `figures/te_*.png`).

## Caveats

- 26 early-TE picks is a small sample carried by few players: Kelce 7,
  Kittle 5, Andrews 3, Ertz 2, Pitts 2, Waller 2. "The market vets
  early TEs well" rests on roughly ten distinct careers, and a
  Kelce-grade eight-year run may not exist in the next window.
- The yardstick's two pro-TE biases (bust-floor asymmetry, no bench
  credit) are argued in section 3; they cloud the middle bands, not
  the early rounds or the cliff.
- One ADP board serves all three formats; real half/PPR rooms draft
  TEs and WRs slightly earlier, which would shave the half/PPR edges.
- ±6 picks is one window; spot checks at ±4 and ±10 move means a few
  points without changing any sign.
- None of this measures the weekly start/sit convenience of an elite
  TE (never streaming, never sweating waivers) — real, but unpriced
  here.
