# 18 — "Injury-prone" is mostly myth (except TE, and maybe RB)

> **Marks graded 2026-11-30.** The QB/WR "buy" mark this page implied
> went the marked way 51% of the time against same-price players
> (n=81, reference 50%; [finding 42](42-marks-vs-price.md)), −1.7 points a
> season [−19.3, +14.7]. That interval is too wide to say anything
> either way. The null on injury persistence stands; the buy direction
> is unproven against price, and the draft tool no longer shows it.

**Confidence: Medium.** The QB/WR null is well-powered and solid. TE
persistence rests on 24 repeat cases, and the RB effect wouldn't
survive a multiple-comparisons correction.

Being hurt this year barely predicts being hurt next year. Across
1,200+ player-seasons, injury history explains **half a percent** of
who misses time next season, and at QB and WR the carryover is
exactly zero. The exception is **TE**: those who missed 2+ weeks miss
significant time again 38% of the time, vs 19% for healthy TEs. RB
shows a weaker echo (30% vs 18%). Injury history also adds *nothing*
to predicting next year's points once you know this year's points.
Don't discount a QB or WR for last season's bad luck.

## The number

Weeks listed **Out or Doubtful** on official NFL injury reports
(regular season), 2017→2025, same rosterable sample as findings 15–17.

| Pos | y/y r | p | P(2+ wk Out next yr \| 2+ this yr) | \| 0 this yr | diff p |
|---|---|---|---|---|---|
| QB | +0.04 | 0.58 | 15.0% (n=20) | 17.3% | 0.88 |
| RB | +0.07 | 0.15 | 30.3% (n=66) | 18.3% | 0.037 |
| WR | +0.03 | 0.54 | 23.2% (n=82) | 25.2% | 0.71 |
| TE | **+0.20** | **0.008** | **37.5%** (n=24) | 18.5% | 0.039 |

Read the WR row twice: previously-injured WRs repeated *less* often
than never-injured ones. That's what a true zero looks like.

Eight tests were run in this table. TE's r (p = 0.008, clustered CI
[+0.06, +0.31]) is the only result that survives that scrutiny. The
RB repeat-rate (p = 0.037) and TE repeat-rate (p = 0.039) are each
one moderately-unlucky draw from surviving it. Hence Medium, not
High.

## At the draft

- **Never discount a QB or WR for injury history.** When a family
  member says a WR is "made of glass," that's a buying opportunity.
  The discount is real, the risk isn't.
- A modest discount on TEs, and more weakly RBs, coming off
  multi-week injuries is defensible — plausibly because the injuries
  that recur (soft-tissue, high-contact roles) concentrate there.
- Injury history doesn't predict *production*. Among players healthy
  enough to stay rosterable, weeks-Out adds zero PPG signal beyond
  PPG itself.

## Methodology

`scripts/next_season_signal.py`, injuries from
`nflreadpy.load_injuries` (cached `data/injuries_2017_2025.parquet`),
`game_type == "REG"`. "2+" threshold chosen once, before testing.
p-values by permutation; the pooled CI is player-clustered.

## Caveats

- Injury reports only cover rostered players. Someone who spent the
  whole next season on IR (or out of the league) has no next-year row
  and drops out. That *understates* persistence for career-altering
  injuries — this finding is about the ordinary
  sprains-and-hamstrings range, not Achilles tears.
- Weeks *listed* Out ≠ games missed (bye-week reports, players
  benched while nominally hurt). Treated as a proxy throughout.
- No injury-type split yet (soft-tissue vs contact). The reports
  carry `report_primary_injury`, so this is testable if the TE/RB
  result matters for a real draft call. Backlogged.
