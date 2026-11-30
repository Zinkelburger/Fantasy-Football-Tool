# 05 — Never pay up for TE; the pure-wire punt is drying up

**Confidence: High** for "don't pay up" — data, sim, and your own
drafts agree. **Medium** for the trend claim: three seasons.

> **Partly superseded (2026-08-05) by
> [finding 33](33-te-same-pick.md).** This page asks "was the TE
> available late as good as the one you paid for?" and answers yes.
> Finding 33 asks the harder question — "did the early TE beat the
> *WR/RB you'd have taken at that exact pick*?" — and answers yes
> too: rounds 1–4 TEs beat their same-pick alternatives 69% of the
> time and busted at half the rate. This page's "never spend an early
> pick on one" is too strong, and the wire is thinning.
>
> **Updated 2026-11-30.** This box used to say both findings agree
> "rounds 5–9 are the trap" and to read the rule as "rounds 1–4 or
> round 10+, never the middle". Finding 33 withdrew that rule: its
> same-pick net is positive in rounds 5–9, the round-5 and round-6
> title-sim arms were its best (unresolved), and findings 11 and 36 find
> no middle-round penalty. The supported rule is: take a TE when the
> board says he is the value, at any round, and never pay a premium to
> guarantee one. The case study below is about paying above the board
> for a TE, not about a round band.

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

Every season, half or more of the year's top-8 tight ends cost a
round-8-or-later pick — or nothing at all. So never spend an early
pick on one. The extreme version — draft no TE, live off free agents
— is drying up: undrafted TEs cracking the top-8 went **3, 2, 3** in
2020–22, then **0, 1, 0** in 2023–25. Take your TE in round 10+, hit
the wire only if he busts, and never pay up.

## The data

Rest-of-season (after week 3) top-8 TEs, tagged by acquisition cost —
`[FA]` = undrafted per that year's 12-team ADP board:

- **2020**: Kelce[21] 13.8 · Waller[65] 11.1 · **Taysom Hill[FA] 10.3** ·
  Kittle[26] 9.6 · Andrews[42] 7.6 · **Tonyan[FA] 7.5** · Gronk[68] 7.1 ·
  **Irv Smith[FA] 6.4**
- **2021**: Andrews[48] 12.3 · **Hill[FA] 11.2** · Kittle[31] 10.3 ·
  Kelce[10] 8.8 · **Knox[FA] 7.5** · Henry[125] 7.3 · Gronk[82] 7.1 ·
  Goedert[90] 7.1
- **2022**: Kelce[16] 12.2 · Kittle[39] 9.0 · Hockenson[90] 8.2 ·
  **Hill[FA] 8.2** · Goedert[67] 7.0 · **Engram[FA] 6.5** ·
  **Juwan Johnson[FA] 6.5** · Ertz[98] 6.4
- **2023**: Andrews[32] · Kittle[55] · **LaPorta[160]** · Njoku[99] ·
  Kelce[5] · Hockenson[43] · Kmet[122] · Schultz[122] — zero FAs
- **2024**: Hill[131] 11.5 · Kittle[70] 11.1 · McBride[72] 8.7 ·
  **Jonnu Smith[FA] 8.5** · Bowers[117] 8.5 · Andrews[56] 8.4 ·
  LaPorta[41] 7.8 · Njoku[105] 7.6
- **2025**: McBride[26] 11.8 · Kittle[38] 9.8 · Bowers[18] 9.7 ·
  LaPorta[58] 8.3 · **Goedert[142] 8.1** · **Pitts[140] 7.5** ·
  **Fannin[248] 7.3** · Kelce[70] 6.9 — zero FAs, but three at ADP 140+

Simulation cross-check (environment v3, see finding 13): a full
punt-TE-and-stream bot finished at .584 all-play vs .591 for plain
disciplined drafting. A ~0.7-point cost, effectively *par*. The picks
saved by not paying for a TE offset the streaming losses. The value
curve (finding 07) shows TE7 ≈ 6.9 PPG vs TE12 ≈ 5.8 — beyond the top
few, everyone's TE is roughly the same guy.

Case study from your own drafts (finding 11): Kincaid at pick 91 in
2024 → TE27 (53 pts); LaPorta at pick 62 in 2025 → TE24 (62 pts). Two
premium prices, two scrub outcomes, while Jonnu Smith (126 pts) and
Goedert (118) were nearly free.

## Methodology

- "Top-8 ROS" = rank by PPG over weeks 4–17, min 6 games played after
  week 3, all TEs (drafted or not). ADP tags from the year's standard
  12-team board; `[FA]` = absent from that board entirely.
- Sim cross-check: `PuntTE` strategy (no TE before round 12, weekly
  TE streaming policy), 1,440 seasons, harness per METHODS.md.
- Reproduce: `venv/bin/python -m simfl analyze streaming --pos TE`
  and `venv/bin/python -m simfl.grid --heroes punt_te -n 240`.

## Caveats

- The 0/1/0 recent-FA trend is three data points. The mechanism —
  leagues draft more TEs deep now that Bowers/LaPorta-type breakouts
  are famous — is plausible but unproven.
- "Round 10+" is calibrated to a 12-team room that drafts ~14–16 TEs
  total. In a room that hoards TEs, adjust earlier.
- An *elite* TE hit (Kelce '20, McBride '25) is genuinely valuable.
  The claim is that the price at which the league sells them (rounds
  2–6) has not been worth it in this window, not that TEs don't
  matter.
