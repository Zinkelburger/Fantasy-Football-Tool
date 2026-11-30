---
id: decision-card
title: See the rule-based decision card whenever I'm on the clock
status: implemented
---

**As a user, I want** the tool's own answer on screen the moment I'm on the
clock — my board in order, the gates that decide who may go first, and plain
facts about each player with their source — with no AI and no verdicts, so
the same draft state always gives the same answer and nothing on it is a
judgement I have to take on trust.

## Steps
1. Be on the clock (the pick counter says "★ You on the clock").
2. Read the card at the top of the right panel; press **C** to focus it and
   **1**–**9** to check a row; **Hide** / **Show card** folds it.
3. Off the clock, open **Show preview** for the card at my next pick.

## What the card is (and is not)
The card is **board order plus gates**. Board order is the FFC ADP of the
format (then name). Gates only decide who may be first; a held-back player
stays on the card with the reason in grey. **As shipped (rules 2026-11-30.4,
following the corrected, preregistered backtest verdict,
`research/draft_card_backtest/VERDICT.md`) only three gates are on:**
`fill_starting_slots` (K and D/ST last) because a complete lineup needs it,
and `roster_caps` and `unranked_not_first` under the safety clause — none for
a measured gain. Inside the simulator no draft rule could be told apart from
taking the next player on your board (resolution about 0.15–0.3 wins a
season; nothing survives adjustment for 23 comparisons). Every strategy gate
is off; each stays a switch the owner can turn on in one click (see
draft-setup), with its evidence and figures shown.

What that means, measured on the 2026 replay and on random states
(`webapp/test_card_fill.cjs`):
- Following the card from pick 1 in the owner's slot 11, the first QB comes
  at pick 83 (round 7) and the first TE at 134 (round 12); across the 12
  slots of the real 2026 draft the first QB came between picks 42 and 94
  and the first TE between 65 and 157.
- With the backup gates off, board order takes a second QB or TE when he
  is next on the board (pick 86 in that run; on the owner's real roster the
  card's top was a backup QB at six turns, 86-155); `roster_caps` stops
  each at 2.
- From every feasible state (open starting slots no more than picks left)
  it fills every starting slot by the last pick and never takes a second K
  or D/ST or passes a roster cap the roster was under.
- When the board has nobody left at a forced open position the top is a
  generic row ("Any TE — take any TE from the draft room"), like K and
  D/ST; outside the forced picks an empty board gives no recommendation. There are **no score terms and no
Buy/Fade marks** (removed 2026-11-30, owner decision; the 2026 grading found
buys beat their neighbours 42% of the time and fades fell short 42%,
season review §4).

## Expected
- **Always there on my turn**, open, at the top of the right panel, whatever
  tab is active and whether or not "Simulate to my pick" is on; it gets the
  pink "your turn" rule. Off the clock it is a one-line "Next pick preview —
  pick N" that opens on request (remembered). On a phone the player view
  carries a one-line summary (pick, the top three) with **Full card**; the
  full card heads the Note view.
- **Pure and deterministic.** `decisionCard(state, data, settings, rules)`
  takes the pick log (draft order), my roster, the league shape and the
  bundled rules, and returns a plain object; `renderCardHtml()` draws it.
  No wall clock, no randomness, no storage; ties break price, then name, so
  input order never matters. Opponents are simulated with the ranking and
  style fixed in the rules file (ESPN ADP rank, need-aware), never the Draft
  Board toolbar; the footer and the Next-pick column's tooltip name them.
  `card.bots.rankSource: "blend"` (the FFC/ESPN average, ESPN alone where
  FFC has no price; research/adp-source found it predicts this league's
  picks best) is available, but scored on the 2026 draft
  (`webapp/score_opponent_model.cjs`, 180 turns, 1,995 card rows) its
  "gone by / lasts to" calls were wrong on 28.3% of rows against 21.9% for
  ESPN alone (15 owner turns: 24.3% against 15.3%), so ESPN stays. One
  draft is weak evidence.
- **Order:** the top is the first available player on the whole board that
  every enabled gate allows (not only the first on the slate). The head
  says "Order: your board (FFC std ADP), then name." and, when any card row
  has no FFC ADP, how many rows are placed by which fallback price ("2 rows
  have no FFC ADP and are placed by Sleeper (2), as each row says"), so the
  card never mixes price sources silently. Late in a 16-round draft, when
  nobody with an FFC ADP passes the gates, the first fallback-priced player
  goes first and the card says so.
- **Rows:** the top recommendation first, then the first 3 RB, 3 WR, 2 QB
  and 2 TE on the board — regardless of roster need — plus the direct
  backups of my running backs. Each row: position chip, team, board rank (or
  "no ADP" — a fallback price is never shown as a rank), value or reach
  against this pick in picks (and rounds past one turn), "gone by #N" /
  "lasts to #N" from the simulation, the cost of waiting at his position in
  pts (only on the first one left there), a stable / upside / balanced role
  label, "fills open TE", "backs up your X" / his own backup, and a reason
  line built from those facts.
- **Facts on a row** (amber, one line, never a reorder), each stating the
  fact and its source and never a verdict word:
  - "no FFC ADP · priced Sleeper 190 (round 16)" (or "no price from FFC,
    Sleeper, ESPN or another format");
  - "reach of 59 picks (4.9 rounds) against his Sleeper price 190" past
    `reach_warn` picks;
  - "team changed: the FFC board says LAC; note 2026-09-04 says NYG", or
    "team sources disagree: …";
  - "bye week 8, same as your starters Christian McCaffrey (RB), Cam
    Skattebo (RB) (byes from the board)" (`bye_clash_warn`; starters = the
    lineup my roster would field by price);
  - "injury designation: Questionable (club injury report, 2027-09-03)"
    when the bundle carries one (`p.injury`; the 2026 bundle has none).
- **Gates** are separate switches in `data/draft_rules.json`, each a named
  pure function with an `evidence` line shown as the gate's tooltip and in
  the footer: `fill_starting_slots` (`gateFillStartingSlots`),
  `no_backup_qb_first` (`gateNoBackupQb`), `no_backup_te_first`
  (`gateNoBackupTe`), `no_qb_before_round` (`gateNoQbBeforeRound`),
  `qb_by_round` (`gateQbByRound`), `te_by_round` (`gateTeByRound`, off),
  `unranked_not_first` (`gateUnrankedNotFirst`), `roster_caps`
  (`gateRosterCaps`), `te_rounds_held_before_price`
  (`gateTeHeldBeforePrice`, off). The card is correct for any combination:
  `webapp/test_card_gates.cjs` checks it against an independent reference
  for all 128 combinations of the seven lineup switches. Schema-1 ids
  (`second_qb_te_not_top`, `starting_slots_forced`, `open_slot_deadline`,
  `unranked_not_top`, `te_dead_zone_gate`) are still read
  (`normalizeRules()`).
- **Open starting slots are counted on the card**, from the league's lineup
  (flex = RB/WR beyond their own starters): "Open starting slots: TE, D/ST,
  K — 6 picks left, 3 must be TE/DST/K". A player of unknown position (an
  off-board name the feed gave no position for) fills nothing and is named:
  "(position unknown, not counted: Trey Smack)".
- **Starting slots are forced** (`fill_starting_slots`): once my picks left
  equal my open starting slots, the top is the first on the board at an open
  QB/RB/WR/flex/TE slot (gates apply within them; if all are gated the row
  says "overridden"), K and D/ST last as generic rows (any kicker; the D/ST
  facing the lowest week-1 opponent implied total, finding 27 — this board
  has no D/ST list). Before that point K and D/ST never appear. If nobody
  is left on the board at a forced field position, the top is "Any <pos>".
- **QB deadline** (`qb_by_round`, off as shipped; leans positive in all
  three backtest rooms, intervals cross zero): when switched on, from round
  6 with no QB the first QB on the board goes first ("no QB yet in round 6
  — gate qb_by_round: have your QB by round 6").
- **Position runs** as context chips ("5 QBs in the last 12 picks"), never a
  filter. **The card's next 15 overall** with a short reason each, folded.
- **Footer:** board source and dates, the bundle's content hash (short),
  teams/rounds/slot/scoring, the bot assumption, the rules version, and each
  gate and display rule with on/off and its evidence.
- Selecting a card row (click, or 1-9 inside the card) shows the pre-pick
  check (see pre-pick-check) and opens his note.
- The rules live in `data/draft_rules.json` (bundled as `FF_DATA.rules`);
  the round guide is generated from the same file (see round-guide).
- Stable/upside comes only from the position room (rank, gap to the man
  ahead/behind, this year's rookie pick) and last season's games (`gPrev`; the label names the bundle's `prevSeason`) (`labels` in the
  rules file). It describes the role's shape; it is not a forecast.

## Since the 2026-11-30 verification
- **Order is your board**: imported ranks first, else the FFC ADP, else the
  fallback price its row names — the same order the board table shows.
- **The true pick number**: when the extension reads the room's pick number
  (on-the-clock header or ticker numbers), the card is for that pick; picks
  the feed never named count as unknown, and the head says "N picks the
  feed did not show — players listed may already be gone". The head always
  says where the number came from ("from the draft room" / "counted from the
  feed (not confirmed by the room)") and how it knows whose pick it is (the
  league's pick list, the straight snake, or the room's "you're on the
  clock").
- **Traded picks**: with `pick_owners` in the league file the card uses it
  for every "is it my pick"; without it, the straight snake, said on the card.
- **A full position**: a top whose position's starting slots are filled
  carries "your QB slot is filled (1 on your roster); he is next on your board".
- **Unknown positions**: a forced K or D/ST says "you may already have one:
  set the position of X" while any of your picks has an unknown position.
- **Empty board** before the forced picks: no top, and the card says why.
- Keys **1**–**9** in the card run the check and open the note.

## Verify against
- `webapp/app.js` — `cardEngine()`, `decisionCard()`, `renderCardHtml()`,
  `playerGates()`, the `gate*()` functions, `normalizeRules()`,
  `projectedStarters()`, `roleLabel()`, `renderCard()`, `renderCardMini()`
- `data/draft_rules.json`, `webapp/build_data.py` (`RULES_REL`)
- `webapp/test_decision_card.cjs`, `webapp/test_card_gates.cjs`,
  `webapp/test_replay_2026.cjs`, `webapp/test_card_fill.cjs`, `tests/e2e.cjs`
