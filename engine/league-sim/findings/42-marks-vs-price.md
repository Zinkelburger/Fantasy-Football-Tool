# 42 — The buy/fade marks were never shown to beat draft price

**Confidence: Medium.** 1,489 drafted player-seasons 2018–2025, the
exact mark rules that shipped, four price baselines, and 2026 held out
and graded on the marks the owner actually saw. Per mark, the evidence
differs: finding 16 is a fairly tight null, finding 17 is a near-miss
that is not proven, finding 18 is uninformative, and finding 10 shows an
in-sample effect. Written 2026-11-30, revised the same day after an
independent rerun.

**Product consequence: the draft tool no longer shows buy/fade marks.**
That was the owner's decision on 2026-11-30. This test does not prove
the marks worthless. It shows that none of them has been demonstrated
to beat draft price out of sample, and at this sample size most of
them could not have been. `analysis/findings_marks.py` and the
`findings_marks_*` files are research only.

## Question

The draft tool showed 180 marks on 132 players on draft day 2026. Most
came from findings 10 (WR age 29+), 16 (TD luck), 17 (WR targets vs
PPG) and 18 (the injury-prone label). Each of those findings tested
whether a stat predicts next season at equal PPG. None tested whether
the mark tells you anything the **draft price** has not already said.
This is the test that should have come before the marks shipped.

## Setup

- `analysis/marks_vs_price.py`. Panel: every QB/RB/WR/TE with an ADP
  2018–2025 (FFC standard 2018–2024, FantasyPros 2025; `adp_<year>.json`),
  matched to nflverse ids, 1,489 player-seasons. A drafted player with
  no season counts as zero, as in METHODS.md.
- **Marks:** the functions in `findings_marks.py` run unchanged on the
  prior season's stats (findings 16, 17, 18) and on the draft year's
  board and ages (finding 10). For 2026 the same code reproduces all
  115 frozen draft-day 16/17/18 marks exactly. 161 historical marks fell
  on players with no ADP that year and cannot be graded against price.
- **Outcome:** standard-scoring season points, and a weeks 1–11 version
  so the 2026 read is comparable.
- **Price baselines.** A buy "went the marked way" if the player beat
  his baseline; a fade if he fell short. "Signed points" is the residual
  with fades flipped, so + always means the mark was right.
  - `nbr ±W`: mean of same-year, same-position players within ±W ADP
    picks who carry no mark from the same finding (at least 3).
    W = 12 is the headline; 6 and 24 are sensitivity checks. Players
    with fewer than 3 clean neighbours drop out, which is why n varies.
  - `curve`: leave-one-year-out price curve per position (points on
    log ADP and its square, fit on the other seven seasons).
- **Reference rate:** how often unmarked players beat (or trail) their
  own baseline, about 50%. Points are skewed, so this is the fair
  comparison, not a coin flip by construction.
- **Intervals:** Wilson 95% on hit shares; 95% bootstrap on mean signed
  points that resamples players (the same player is marked in several
  years). Every bootstrap is seeded from its group label, so a rerun
  reproduces every number exactly.
- **Power:** MDE80 is the smallest true mean effect a group could
  detect with 80% power at the 5% level: 2.80 × SD / √(distinct
  players). Conservative, because rows from the same player are not
  independent.
- **Finding 38's protocol:** add the finding's mark (+1 buy, −1 fade) to
  the price-only logit (log ADP + position), leave one year out, and
  bootstrap the AUC change for `not_startable` and `bust_2x`.
- **Held out:** 2026, using `research/season-review-2026/marks_draftday_2026-09-06.csv`
  (frozen from commit 84bc6ab), the frozen FFC board and ESPN standard
  points for weeks 1–11, ±12 neighbours.

## Result 1: 2018–2025, against same-price neighbours (±12)

| Mark | n (players) | Went marked way [95% CI] | Unmarked ref | Signed pts [95% CI] | SD / MDE80 | Years right |
|---|---|---|---|---|---|---|
| 10 fade (WR 29+) | 109 (49) | 63% [54, 72] | 50% | **+15.2 [+6.7, +24.3]** | 46 / 19 | 7/8 |
| 16 buy | 164 (124) | 58% [51, 66] | 48% | +8.0 [−2.3, +17.8] | 66 / 17 | 6/8 |
| 16 fade | 173 (123) | 46% [39, 54] | 52% | −1.0 [−11.6, +10.3] | 68 / 17 | 3/8 |
| 16 pooled | 337 (197) | 52% [47, 57] | 50% | +3.4 [−4.1, +10.9] | 67 / 13 | 6/8 |
| 17 buy (WR) | 80 (48) | 57% [47, 68] | 49% | +6.5 [−4.2, +17.7] | 50 / 20 | 7/8 |
| 17 fade (WR) | 71 (52) | 52% [41, 63] | 51% | +5.5 [−5.4, +15.6] | 44 / 17 | 7/8 |
| 17 pooled | 151 (84) | 55% [47, 63] | 50% | +6.0 [−1.3, +13.8] | 48 / 15 | 7/8 |
| 18 buy (QB/WR) | 81 (64) | 51% [40, 61] | 50% | −1.7 [−19.3, +14.7] | 73 / 26 | 5/8 |
| 18 watch, TE | 7 (7) | 6 of 7 | 43% | +21.0 [+7.2, +35.8] | 22 / 23 | 4/4 |
| 18 watch, RB | 64 (41) | 55% [43, 66] | 53% | +10.0 [−5.3, +27.5] | 72 / 32 | 6/8 |

"Pooled" counts a finding's buys (+) and fades (−) together.

**Read the MDE column first.** A single mark direction could only have
detected a true effect of about 17–26 points a season, the same size as
finding 10's effect. So "the interval crosses zero" mostly means "too
small a sample to tell", not "no effect".

## Result 2: does it survive the other baselines?

Signed points [95% CI]:

| Mark | ±6 | ±12 | ±24 | LOYO curve | ±12, weeks 1–11 |
|---|---|---|---|---|---|
| 10 fade | +17.7 [+8.2, +28.4] | +15.2 [+6.7, +24.3] | +15.1 [+6.7, +24.2] | +12.0 [+4.0, +21.0] | +9.2 [+3.5, +15.2] |
| 16 pooled | −2.1 [−12.1, +8.2] | +3.4 [−4.1, +10.9] | +1.8 [−4.2, +8.5] | +0.5 [−5.4, +6.4] | +1.5 [−3.0, +6.4] |
| 17 pooled | +4.5 [−8.1, +17.0] | +6.0 [−1.3, +13.8] | +6.6 [−0.3, +14.0] | +4.1 [−3.1, +10.6] | +2.1 [−2.8, +7.1] |
| 18 buy | −4.8 [−18.9, +8.1] | −1.7 [−19.3, +14.7] | +0.1 [−13.9, +13.9] | −2.6 [−13.8, +7.7] | −3.2 [−14.4, +7.2] |

The 16 buy side alone looks good at ±12 (58%, p = .010) and vanishes at
±6 (49%, n = 87). The 16 fade side runs the wrong way under every
baseline. Finding 17 pooled is positive under all five baselines and clears
zero under none. All per-baseline tables, including 17 by direction, are in
`research/marks-vs-price/run_2026-11-30.txt`.

## Result 3: finding 38's protocol (bust odds) is too blunt to decide

| Mark added to price | `not_startable` ΔAUC [95% CI] | `bust_2x` ΔAUC [95% CI] |
|---|---|---|
| 10 | +0.0024 [−0.0020, +0.0068] | +0.0011 [−0.0040, +0.0063] |
| 16 | −0.0011 [−0.0018, −0.0003] | −0.0006 [−0.0022, +0.0011] |
| 17 | −0.0002 [−0.0008, +0.0005] | −0.0000 [−0.0041, +0.0038] |
| 18 | +0.0009 [−0.0008, +0.0025] | −0.0017 [−0.0045, +0.0008] |

No mark improves price-only bust AUC (0.791 / 0.686). This **cannot**
support a null: finding 10's 15-point effect, the clearest one in
Result 1, fails it too. A shift of about one point a game seldom moves
a player across the startable line, so this test only says the marks do
not change bust odds much.

## Result 4: 2026, held out (frozen draft-day marks, weeks 1–11)

| Mark | n | Went marked way [95% CI] | Unmarked ref | Signed pts [95% CI] |
|---|---|---|---|---|
| 10 fade | 11 | 7 (64%) [35, 85] | 49% | +18.2 [+2.5, +37.9] |
| 16 buy | 21 | 14 (67%) [45, 83] | 46% | +13.9 [−1.0, +29.9] |
| 16 buy, RB/QB only | 9 | 8 (89%) [56, 98] | 40% | +27.8 [+1.3, +53.2] |
| 16 fade | 22 | 10 (46%) [27, 65] | 54% | −6.4 [−29.3, +14.9] |
| 17 buy | 11 | 6 (55%) [28, 79] | 49% | +6.6 [−8.7, +22.8] |
| 17 fade | 11 | **3 (27%)** [10, 57] | 51% | −17.0 [−35.4, +3.8] |
| 18 buy | 16 | 7 (44%) [23, 67] | 51% | +4.1 [−26.3, +31.1] |
| All buys (16/17/18) | 48 | 27 (56%) [42, 69] | | +8.9 [−4.8, +22.6] |
| All fades (10/16/17) | 44 | 20 (46%) [32, 60] | | −2.9 [−16.8, +11.1] |

Rows of 9–22 players decide nothing alone (MDE80 23–52 points). Two
rows stand out, in opposite directions: finding 17's fades went the
marked way only 3 of 11 times, against its 2018–2025 near-miss; finding
16's RB/QB buys went 8 of 9, although `research/regression-to-expected/`
says RB/QB TD luck is the part that does *not* regress. The season
review's grade (buys 42%, fades 42%) used a stricter neighbour set and
pooled findings 14 and 33; `research/season-review-2026/` reproduces that
protocol and regrades after week 17.

## Per mark, what the evidence says

| Mark | Verdict | Why |
|---|---|---|
| 16 (TD luck) | **Tight null** (Medium) | Pooled +1.8 [−4.2, +8.5] at ±24, +0.5 [−5.4, +6.4] on the curve; MDE80 11–13. A real effect much above 8 points a season is unlikely. The fade side runs the wrong way. |
| 17 (WR targets) | **Near-miss, unproven** (Low) | Pooled +6.0 [−1.3, +13.8] at ±12, +6.6 [−0.3, +14.0] at ±24; the marked way in 7 of 8 seasons in each direction. 2026 fades went 3 of 11, the other way. Neither shown nor ruled out. |
| 18 (injury label, QB/WR buy) | **Uninformative** (Low) | −1.7 [−19.3, +14.7]: consistent with anything from a sizeable loss to a sizeable gain. The TE "watch" cases point the right way but are 7–19 players. |
| 10 (WR 29+) | **In-sample effect** (Medium as a description of 2018–2025) | +15.2 [+6.7, +24.3], 7 of 8 seasons, every baseline; 2026 7 of 11. The 29+ cut was chosen on the same seasons, p = .005 is about .06 after correcting for twelve groups, and only 2026 (n=11) is out of sample. |

## Reconciling with findings 16, 17 and 38

Findings 16 and 17 compare players at equal **PPG**. A mark is read at
equal **price**, and the price has partly moved already: the TD-lucky
player costs more partly because of the touchdowns, and everyone counts
targets. For 16 the evidence here says the market has priced it. For 17
it is an open question: a ~6-point residual that this sample cannot
separate from zero. Finding 38 found the raw features add nothing to
price-only bust AUC; Result 3 shows that test is blunt.

## What to do with it

- No buy/fade direction from findings 16, 17 or 18 in any product. If a
  reason is shown at all, show the fact ("12 TDs on chances worth 7")
  without a direction.
- Finding 17 and finding 10 are the two worth re-testing with their
  rules frozen now (BACKLOG B21): 2026 full season, then 2027.
- Any future mark has to pass this test first, with a power statement:
  a price-residual grade against same-position neighbours, out of
  sample, before it reaches the board.

## Honest limits

- Underpowered: one mark direction can detect only ~17–26 points a
  season. Most "no" answers here are "not shown", not "proven zero".
- Thresholds for 10, 16 and 17 were chosen on the same seasons
  (in-sample for the rules, out-of-sample for the price question). That
  biases toward finding an edge.
- FFC (2018–2024) and FantasyPros (2025) ADP, not ESPN's or the league's
  own prices (see `research/adp-source/`).
- 2026 is graded on weeks 1–11; the full-season regrade runs after week
  17.
- Findings 13, 14 and 33 marks (price-band rules) are not graded here.

## Reproduce

```bash
cd engine/league-sim
../../.venv-league-sim/bin/python analysis/marks_vs_price.py --boot 2000
```

Writes `research/marks-vs-price/results.json`; the printed tables are in
`research/marks-vs-price/run_2026-11-30.txt`. Two runs with different
`PYTHONHASHSEED` values produce byte-identical output. About 30 seconds.
