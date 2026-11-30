# 16 — TD luck regresses hard (the one repricing edge in this study)

> **Reconciled with finding 38, 2026-11-30.** This page compares
> players at equal *PPG*: TD luck does not persist, so last year's
> lucky scorers fall back. A draft decision compares players at equal
> *price*, and [finding 38](38-bust-chance.md) found TD luck adds
> nothing to price in predicting busts. [Finding 42](42-marks-vs-price.md)
> tested this page's marks directly against same-price players,
> 2018–2025 with 2026 held out: buys and fades pooled went the marked
> way by +1.8 points a season [−4.2, +8.5] (±24 picks; +0.5 [−5.4, +6.4]
> on a price curve), a fairly tight null. Fades went the marked way 46%
> of the time (n=173, unmarked reference 52%); buys 58% at ±12 picks
> but 49% at ±6. Both are true: TD luck regresses at equal PPG, and at
> equal price the market has priced it. **The
> "2026 draft lists" below are not buy/fade advice**, and the draft tool
> no longer shows them as marks. The section headings "Fade at cost" and
> "Buy" are kept as a record of what shipped.

> **Superseded 2026-09-24** by `research/regression-to-expected/`. A from-scratch redo holds for WRs (8/8 seasons) and TEs, but **not for RBs or QBs**: RB touchdowns above expectation partly persist. Pooling positions overstated the effect. Do not cite the −1.6 PPG figure.

**Confidence: High.** p = 0.0002, negative in 8/8 season pairs,
clustered CI well clear of zero, coherent mechanism.

Touchdowns are the luckiest stat in football, and the market keeps
paying full price for them. Whether a player scored more or fewer TDs
than his chances deserved does **not** carry over from year to year
(r = +0.05, statistically zero) — yet TDs are ~40% of standard
scoring. So the players who got luckiest on TDs score about **1.6 PPG
less** the next season than equally-productive players who got
unlucky, in **all eight** season pairs we checked. Over a 14-week
season that's ~23 hidden points per flagged player. Fade last year's
TD-lucky, buy the TD-unlucky.

## The number

Same sample as finding 15 (rosterable players, 2017→2025). TDOE =
(rush+rec TD) − (expected rush+rec TD), from `ff_opportunity`'s
play-level model of TD probability given field position, target
depth, etc.

| Test | Estimate | p | 95% CI (player-clustered) | n |
|---|---|---|---|---|
| TDOE persistence y/y | +0.046 | — | [−0.02, +0.12] | 956 |
| TDOE/gm → next-yr PPG, controlling PPG | **−0.151** | 0.0002 | [−0.22, −0.09] | 957 |
| Lucky-vs-unlucky quintile gap (Δ PPG) | **−1.63** | — | [−2.2, −1.0] | 957 |

Per-season gaps: −0.2, −1.2, −1.4, −2.3, −2.1, −1.3, −2.1, −2.9 —
negative in 8/8 (one-sided sign p = 0.004). The partial correlation
is negative in 7/8.

Two nulls attached to the same analysis:

- **QBs.** Pass-TDOE partial r = −0.146, p = 0.056, CI [−0.28, +0.02],
  n = 168. Same direction, same size, not independently significant
  at this sample. Medium-confidence corroboration, not its own proof.
- **xTD is NOT a better raw projector.** r(xTD → next TD) beats
  r(TD → next TD) by only +0.014 (CI [−0.03, +0.06]). Expected TDs
  flag outliers. They don't replace projections.

## Why the market misses it

TD rate per opportunity is nearly all noise — a 60-yard bomb vs a
tackle at the 1. But TDs dominate highlight reels, season-recap
points totals, and therefore ADP. Opportunity (touches, red-zone
usage) persists. Conversion doesn't. Everyone drafting off last
year's finish is drafting the conversion luck too.

## 2026 draft lists (from 2025, `ff_opportunity`)

Fade at cost (TDs over expected):

| Player | Pos | TD | xTD | TDOE |
|---|---|---|---|---|
| Jahmyr Gibbs | RB | 18 | 10.7 | **+7.3** |
| Dallas Goedert | TE | 11 | 5.5 | +5.5 |
| De'Von Achane | RB | 12 | 6.6 | +5.4 |
| Tee Higgins | WR | 11 | 6.4 | +4.6 |
| Jonathan Taylor | RB | 20 | 15.4 | +4.6 |
| Tucker Kraft (8 gm) | TE | 6 | 1.8 | +4.2 |
| James Cook | RB | 14 | 10.2 | +3.8 |
| Puka Nacua | WR | 11 | 8.2 | +2.8 |
| Josh Jacobs | RB | 14 | 11.4 | +2.6 |

QBs: Hurts +5.9, Goff +4.4, Allen +3.3 pass-TDs over expected.

Buy (TDs under expected):

| Player | Pos | TD | xTD | TDOE |
|---|---|---|---|---|
| Justin Jefferson | WR | 2 | 8.6 | **−6.6** |
| CeeDee Lamb | WR | 3 | 7.8 | −4.8 |
| Christian McCaffrey | RB | 17 | 20.6 | −3.6 |
| Tyler Warren | TE | 5 | 8.3 | −3.3 |
| Jakobi Meyers | WR | 3 | 5.8 | −2.8 |
| Brian Thomas Jr. | WR | 3 | 5.2 | −2.2 |
| Kenneth Walker III | RB | 5 | 7.0 | −2.0 |

QBs: Dak **−10.7**(!), Mahomes −8.1, Bo Nix −4.3.

These shift priors ~1–2 PPG. They don't override role changes, age,
or injury. A fade means "don't pay the TD-inflated price," not
"never roster."

## Methodology

`scripts/next_season_signal.py`. Expected TDs summed over regular-
season weeks from `nflreadpy.load_ff_opportunity` (cached at
`data/ff_opportunity_2017_2025.parquet`). Quintiles computed within
the analysis sample; "gap" = mean(next-yr PPG − this-yr PPG) of top
TDOE quintile minus bottom quintile. Stats machinery as in finding 15.

## Caveats

- xTD is itself a model; systematic biases (e.g. elite-finisher
  effects) would inflate apparent "luck." Even the luckiest
  *quintile* — full of genuinely good players — regressed in 8/8
  years.
- A few players (goal-line hammers, Tyreek-tier burners) may sustain
  positive TDOE across years. With persistence r = 0.05 they are
  rare. Check usage before fading a repeat offender.
- Lists use 2025 stats only; injuries and roles already changed some
  prices. Jefferson's down year has other causes too — see finding
  17, where he's also the #2 target-excess buy.
