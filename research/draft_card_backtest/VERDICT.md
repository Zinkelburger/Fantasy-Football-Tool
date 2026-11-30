# Verdict: draft-card lineup gates for 2027 (corrected run)

2026-11-30. Rule: `PREREGISTRATION.md`, written before any result, with
four dated changes. Change 4 is the reason this file was rewritten.
Numbers: `out/report.md` (every table) and `out/summary.json` (every
number).

**What changed.** Independent verification found a simulator defect:
week-1 lineups were set before any free-agent pickup. A team that drafted
no K or D/ST therefore played week 1 with both slots empty, and the plain
baseline is exactly such a team. With empty slots filled from free agents
before week 1, as every later week already does, the fill gate's apparent
gain disappears. Every arm in every room was rerun. The first verdict is
kept in `VERDICT_superseded_noprefill.md` and its data in
`results*_noprefill/` and `out_superseded_noprefill/`. Do not cite it.

## How this was run

- **Hero:** the card's top pick from `card_port.py`, a port of
  `cardEngine()` in `webapp/app.js`. It is cross-checked against the real
  app under node (see the cross-check section at the end).
- **Baseline:** plain board order, the next player by FFC price, with the
  ESPN roster limits as the only constraint. It drafts no K or D/ST and
  now picks them up from free agents before week 1, like any manager.
- **League:** the owner's format, 16 rounds with D/ST
  (`simfl.config.OWNER_LEAGUE`, now with `fill_holes_before_week1`).
- **Decision rooms:**
  - noisy family bots and sharp board-order bots, 2014-2025, 480 and 240
    sims a season;
  - bots in this league's real draft order, 2020-2025, 240 a season.
- **One-season rooms** (2025 only, context; they cannot decide anything):
  ESPN and Sleeper order, each noisy and sharp.
- **Intervals:** 95% Student-t over season means. Simulation noise is 1-3%
  of the season-to-season variance (family 4.2 vs 24.1, sharp 6.4 vs 43.6,
  league 5.0 vs 45.4), so the number of seasons limits precision, not the
  number of sims.

## Gate verdicts

All-play ×1000, the gate alone minus plain board order. About 14 points is
0.2 wins a season. Holm p is adjusted over all 23 primary contrasts with a
defined p.

| Gate (switch) | family 2014-25 | sharp 2014-25 | league 2020-25 | 2025-only (espn / sleeper / espn sharp / sleeper sharp) | Holm p (min over rooms) | Verdict |
|---|---|---|---|---|---|---|
| Fill every starting slot, K and D/ST last (`fill_starting_slots`) | −5.6 [−14.4, +3.1] | −4.7 [−17.2, +7.9] | +7.0 [−5.6, +19.5] | +5.9 / +10.7 / +13.6 / −7.0 | 1.00 | **Ship, because a complete lineup needs it.** No measured gain: it cannot be told from zero. |
| No backup QB or TE first (both switches) | −3.3 [−13.2, +6.7] | +5.5 [−5.2, +16.1] | −16.0 [−41.8, +9.9] | −4.2 / +4.1 / −2.4 / −1.2 | 1.00 | **Cannot tell → off** |
| No backup QB first (`no_backup_qb_first`) | −3.0 [−11.9, +5.9] | +5.9 [−6.0, +17.8] | −10.2 [−34.0, +13.5] | −0.5 / −1.2 / −5.0 / −21.6 | 1.00 | **Cannot tell → off** |
| No backup TE first (`no_backup_te_first`) | −0.2 [−3.4, +3.0] | +2.0 [−0.1, +4.1] | −1.2 [−5.3, +3.0] | −2.7 / +2.5 / +2.3 / −9.1 | 1.00 | **Cannot tell → off** |
| No QB before round 4 (`no_qb_before_round`) ¹ | +0.4 [−0.7, +1.5], changes 6% of drafts | −0.1 [−5.7, +5.5] | +6.0 [−28.8, +40.8] | +0.3 / −1.3 / −5.9 / −5.4 | 1.00 | **Cannot tell → off** |
| QB by round 6 (`qb_by_round`) ¹ | +1.0 [−4.5, +6.5] | +11.3 [−5.8, +28.5] | +7.7 [−7.0, +22.4] | +12.6 / +8.4 / +28.0 / −15.8 | 1.00 | **Cannot tell → off** |
| TE held before his price, rounds 5-9 (`te_rounds_held_before_price`) | 0.0, never changed a pick | 0.0 | 0.0 | 0 / 0 / 0 / 0 | n/a | **Off** (inert under board order) |
| Roster caps QB2 RB6 WR6 TE2 (`roster_caps`) | −0.6 [−6.3, +5.1] | −0.1 [−8.3, +8.2] | +5.5 [−16.3, +27.4] | +1.2 / +3.0 / +4.2 / −36.9 [−75.1, +1.4] | 1.00 | **Ship under the safety clause.** Not a legality rule and not a measured gain. |
| No unpriced player first (`unranked_not_first`) | +0.0, changes 1% | −0.2 [−0.7, +0.3], 3% | 0.0, 0% | 0 / 0 / 0 / 0 | 1.00 | **Ship under the safety clause.** Not a measured gain. |
| TE by round 10 (`te_by_round`; exploratory, inside `all`) | +0.6 [−0.2, +1.4] | +3.3 [−5.2, +11.9] | +15.2 [−3.7, +34.2] | −0.7 / +0.5 / +25.7 / +6.5 | not in family | **Off** |

¹ Findings 14 and 20, the basis for the round-4 floor and the
second-QB/TE guidance, were relabelled Low confidence today because they
rest on the old simulator. This sweep is now the only current evidence for
those gates, and it cannot tell any of them from zero.

### What each verdict rests on

- **Fill every starting slot.** Under the preregistered rule it ships as a
  legality gate: it is how the card makes the roster carry a kicker and a
  D/ST and fill every lineup slot before the draft ends.
  - Its effect on results cannot be told from zero in any decision room.
  - Inside the full set it costs points in the family room: `all` minus
    `all_minus_F` is −9.6 [−19.0, −0.2]. That interval fails
    leave-one-season-out: dropping any one of 8 of the 12 seasons puts it
    back across zero.
  - The cost is the two late picks spent on K and D/ST when free agents
    could cover them before week 1.
- **Roster caps.** These are a safety cap stricter than ESPN's own limits
  (QB 4, RB 8, WR 8, TE 3). It ships under the preregistered clause
  "safety gates ship unless they lose", because it does not lose in any
  decision room.
  - The one wholly-negative-looking number is −36.9 in the 2025
    Sleeper-sharp room. That is one season and it crosses zero.
- **No unpriced player first.** Also a safety rule, shipped under the same
  clause. It changes 0-3% of drafts.
- **Backup QB/TE, QB floor, QB deadline.** No decision-room interval
  excludes zero, so all are off.
  - QB by round 6 has positive point estimates in all three decision
    rooms, but 12 seasons cannot separate that from noise. If the owner
    turns it on, round 6 is the value to use: deadlines of rounds 7-12 are
    no better in any decision room and worse in both noisy 2025 rooms.
  - QB earliest-round sweep (1-6 against 4): no difference in a decision
    room excludes zero.
- **TE dead zone.** Never fired. Under board order the first player on the
  board is almost never a TE priced after the current pick.

## Recommended `data/draft_rules.json` switches

The same switch values as the first verdict. The draft builder already set
them (rules version 2026-11-30.2):

```
fill_starting_slots          enabled: true   params: { tail: ["DST", "K"] }
no_backup_qb_first           enabled: false
no_backup_te_first           enabled: false
no_qb_before_round           enabled: false  (round 4 kept)
qb_by_round                  enabled: false  (round 6 kept; the value to use if switched on)
te_by_round                  enabled: false
te_rounds_held_before_price  enabled: false
roster_caps                  enabled: true   params: { caps: { QB: 2, RB: 6, WR: 6, TE: 2 } }
unranked_not_first           enabled: true
```

The whole recommended set against plain board order and against what
shipped before (`rec_FCU`, run paired):

| Contrast (all-play ×1000) | family | sharp | league |
|---|---|---|---|
| recommended − plain | −5.9 [−15.0, +3.2] | −6.6 [−21.4, +8.2] | +3.1 [−20.5, +26.6] |
| recommended − old shipped set (2026-11-30.1) | +1.6 [−8.6, +11.9] | −10.2 [−31.6, +11.3] | −9.0 [−35.9, +18.0] |
| old shipped set − plain | −7.5 [−22.8, +7.8] | +3.6 [−24.1, +31.2] | +12.0 [−35.6, +59.7] |

None of these can be told from zero. The card's gates are lineup hygiene,
not an edge.

## Kicker and D/ST timing (the parameter rule)

**Leaving K and D/ST to the wire** (`tail: []`, both added from free
agents before week 1), inside `all`:

| | family | sharp | league |
|---|---|---|---|
| all-play ×1000 | +9.6 [+0.2, +19.0] | +8.1 [−4.3, +20.5] | −5.1 [−29.7, +19.6] |

- Preregistered rule 7 makes "wholly above zero in one room, wholly below
  in none" a necessary condition for changing a parameter, not a
  sufficient one. This alternative meets it, and I do not recommend it:
  - the family interval fails leave-one-season-out (4 of 12 drops keep it
    above zero);
  - titles in the league room are wholly negative (−4.0 pp [−7.5, −0.6]);
  - the 2025 Sleeper room is wholly negative (−10.2);
  - it rests on the simulator's instant, uncontested free-agent pickup
    before week 1, which ESPN's post-draft waivers may not allow.
- Keep the tail.

**A kicker priced on the board at his FFC ADP** (port-only), inside `all`:

| | family | sharp | league |
|---|---|---|---|
| all-play ×1000 | +12.4 [+5.5, +19.3] | +22.5 [+4.4, +40.7] | +21.6 [−3.5, +46.8] |
| t p | 0.002 | 0.020 | |

- Robust to leaving out any one season (12 of 12 in both rooms).
- Not Holm-significant over the roughly 60 parameter contrasts.
- Bounded by the simulator: the bots always take K and D/ST with their
  last two picks, while the real league took 18% of its kickers in rounds
  8-10. Any K/D-ST timing conclusion here is about these bots.
- The arm had no kicker cap and drafted 1.8 kickers per roster, and the
  app's board has no kickers. Not shippable from this evidence.

## Board price (addition 2): FFC vs ESPN vs mean(FFC, ESPN)

n = 6 seasons (2020-2025), all in the tuned window.

| Contrast (all-play ×1000) | family | sharp | league | Verdict |
|---|---|---|---|---|
| ESPN − FFC, plain board order | −19.1 [−41.7, +3.5] | +48.4 [−0.0, +96.7] | −33.6 [−134.5, +67.3] | **Cannot tell → keep FFC** |
| mean − FFC, plain | +1.5 [−15.3, +18.2] | +29.1 [−15.0, +73.2] | +2.8 [−30.5, +36.1] | **Cannot tell → keep FFC** |
| ESPN − FFC, shipped gates | −20.7 [−50.4, +9.0] | −20.4 [−104.4, +63.5] | −41.4 [−139.5, +56.6] | Cannot tell → keep FFC |
| mean − FFC, shipped gates | −3.0 [−26.2, +20.1] | −13.0 [−83.0, +57.0] | +11.5 [−56.8, +79.9] | Cannot tell → keep FFC |

- The first run's "do not switch to ESPN" came from a family interval of
  −22.4 [−44.7, −0.2]. Corrected, it is −19.1 [−41.7, +3.5].
- This conclusion rests on 6 seasons, with the sharp room pointing the
  other way from family and league.
- The ADP-source study's mean forecasts opponents best. Ordering your own
  board by it showed no difference here.

## Multiplicity and robustness

- **Multiplicity.** There are 23 primary contrasts with a defined p (gate
  alone minus plain, three decision rooms). Under the null about 0.6
  intervals would sit wholly above zero by chance.
  - Corrected run: none is wholly above or below zero.
  - Holm-adjusted, none survives: the smallest Holm p is 1.00; the
    smallest raw p is 0.057, for the backup-TE switch in the sharp room.
- **Leave-one-season-out**, for every interval that excludes zero:
  - primary contrasts: none exclude zero;
  - fill gate inside `all` (family): fails, 4/12;
  - `tail: []` (family): fails, 4/12;
  - kicker on the board: holds, 12/12 in family and sharp;
  - old simulator baseline against plain: holds, 12/12 in family and
    sharp.
  - In the first run, the family-room fill interval failed whenever any
    one of 7 seasons was dropped.
- **Rooms are not independent confirmation.** They share seasons.
  Per-season gate effects correlate r = 0.43 between family and sharp in
  this run (the verifier measured 0.54 on the first run), 0.06 family vs
  league, and 0.17 sharp vs league. Agreement between family and sharp is
  partly the same seasons counted twice.
- **The ship rule is lenient.** "Wholly above zero in one of three rooms,
  wholly below in none" ships a gate with no effect about 7% of the time
  (three independent 2.5% tails; somewhat less with the measured
  correlation). The rule is preregistered and stays. No strategy gate met
  it in the corrected run.

## What this study establishes, and what it does not

Under this simulator and these three opponent models, none of the card's
lineup gates changed season results by an amount 12 seasons can detect.
Every primary interval spans zero. Their half-widths run from about ±1 to
±40 all-play ×1000 (up to about 0.5 wins a season), and no result
survives multiplicity adjustment. So the gates are justified as lineup
hygiene (a complete roster, sane position counts, priced players), not as
an edge. The study does not show that any gate is harmless or helpful in
the real league. It cannot detect effects smaller than about 0.15-0.3
wins a season (0.5 in the league room). It does not test K/D-ST timing
beyond bots that always wait until their last two picks. It rests on a
D/ST proxy with no sack or turnover variance. And its board-price
comparison has only six seasons.

## Not preregistered, worth a test

The simulator's old "board order" baseline (backup holds to rounds 10 and
11, plus a 0.93/1.08 price nudge toward empty starting slots) beat plain
board order:

- family +10.7 [+2.9, +18.5] and sharp +23.5 [+8.1, +38.9];
- both robust to leaving out any one season (12/12);
- in the league room +9.4 [−30.3, +49.1].

Against the old shipped set it was +18.2 [+5.6, +30.9] in family, robust
12/12, and +19.9 [−0.5, +40.3] in sharp. It was in the study for
continuity only, so it is a lead for a separately preregistered test of a
mild "lean toward an empty starting slot" term, not a verdict.

## Replacement text for the plan, cheat sheet, findings and evidence strings

Replace "+14.0 / +14.3, about 0.2 wins a season, positive in all seven
rooms" with:

> Fill every starting slot ships because a complete lineup needs it, not
> for a measured gain. After a simulator defect was fixed (week-1 lineups
> were set before any free-agent pickup), the gate alone against plain
> board order was −5.6 [−14.4, +3.1] all-play ×1000 in the family room,
> −4.7 [−17.2, +7.9] against sharp bots and +7.0 [−5.6, +19.5] against
> bots in this league's draft order (12, 12 and 6 seasons). None of these
> can be told from zero, and no gate survives Holm adjustment.

For the gates as a set:

> The recommended switches (fill slots, roster caps, no unpriced player
> first) against plain board order: −5.9 [−15.0, +3.2], −6.6 [−21.4,
> +8.2], +3.1 [−20.5, +26.6]. They are lineup hygiene, not an edge.

## Cross-check against the current app.js (end of work)

Run against `app.js` sha256 `95c82f912de8d4a9…` and rules file
`1ca35c566ec176a9…` (version 2026-11-30.3).

- 3,170 states: 2,000 random, all 1,152 picks of the six real drafts, and
  18 built states where a forced open QB or TE slot has nobody left on the
  board (the app's "Any QB" / "Any TE").
- 36 configurations, including the rules file exactly as it stands.
- 114,120 comparisons: 0 disagreements between app and port, 0 between
  port and the fast twin, no JS errors, no missing switch ids.

Details in `out/xcheck_report.json`. The simulator fix does not touch the
port: the card's choices are the same, only the season after the draft
changed.
