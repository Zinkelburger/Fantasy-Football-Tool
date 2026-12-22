---
id: draft-setup
title: Confirm the league setup before the first pick
status: implemented
---

**As a user, I want** to see and confirm league size, rounds, my slot and
scoring before the draft starts, and be told plainly when a setting is
wrong, so the board can't be silently off by a round.

In 2026 the league had 16 rounds and the tool assumed 15: at pick 182 it
said "Draft complete · 181 picks", and the board's outlook blamed the draft
slot.

## Steps
1. Start a new draft (or open the tool fresh): a **Draft setup** card sits
   above both panels.
2. Read it and click **Looks right**, or **Edit in Settings**.
3. Settings → Draft: League size, Rounds, Your draft slot, Scoring.

## Expected
- The card lists league size, rounds, slot (or "auto (from your first
  pick)"), scoring (with "data missing — using STD" when the bundle lacks
  the format), the lineup with its RB/WR flex, and the board data date.
- With the league file in the bundle (`FF_DATA.league`, from
  `data/draft_league.json` written by `engine/draft_preflight.py`) each
  league row says "= league" or, in amber, "league: 16", and a line names
  the source ("ESPN league settings for the 2026-09-06 draft"). A
  **Use league values (rounds, your slot)** button applies every mismatched
  value in one click; the change is logged.
  It stays until confirmed; confirming is recorded with the draft and the
  status line repeats the confirmed setup.
- Rounds, teams, slot and scoring are editable in **Settings → Draft** in
  normal mode (not only Debug). The slot list follows the league size
  chosen in the same form. Save stays disabled until something changes.
- The default is **16 rounds**.
- **The rules, one click each**, are in Settings → Draft, not on the setup
  card, with the board's source, dates and data hash. It lists every gate in `data/draft_rules.json` with an
  On/Off button, its statement and its evidence — the 2026-11-30 backtest
  verdict, `research/draft_card_backtest/VERDICT.md`, with its numbers.
  As shipped: `fill_starting_slots`, `roster_caps`, `unranked_not_first`
  on; `no_backup_qb_first`, `no_backup_te_first`, `no_qb_before_round`,
  `qb_by_round`, `te_by_round`, `te_rounds_held_before_price` off. Each
  evidence line quotes the corrected verdict's figures (all-play ×1000 against
  plain board order in the noisy, sharp and league-order rooms) and claims no
  gain: the three shipped gates ship because a complete lineup needs them or
  under the preregistered safety clause, every gate "cannot be told from
  zero". Above the list is the rules file's `verdictSummary`:
  "Inside the simulator, no draft rule could be told apart from taking the
  next player on your board (resolution about 0.15–0.3 wins a season;
  nothing survives adjustment for testing 23 comparisons)." A click switches a gate for this browser
  (`ffda.ruleOverrides`); the rules file is never edited, the row says
  "your switch (file: off)", the source line lists your switches, and the
  change is written to the draft log (`rule_switch`).
- When the pick count passes teams x rounds, the header says
  "Pick 182 · beyond 180 — check rounds" and an alert above the board
  says "Pick 182 is beyond 12 x 15 = 180 — rounds is probably wrong" with a
  **Set 16 rounds** button. Exactly at the total it says "Draft complete
  at 12 x 15 = 180 picks — still drafting? Rounds is set too low" with the
  same one-click fix. "Draft complete" is never shown for a count past the
  total.
- The Draft Board outlook with no next pick names the real cause (rounds,
  slot, or your last pick made) instead of "Set your draft slot first".
- The draft grid covers the configured rounds.
- Clicking a grid column header asks before changing the slot.

- The **Lineup** row is read from the league file (`leagueLineup()`); a
  lineup the card does not support (superflex/OP, an RB/WR/TE flex, IDP,
  two flexes) is a blocking problem.
- **Blocking screen**: a board or league file from another season, a league
  draft that already happened, or an unsupported lineup opens a modal that
  Escape cannot close ("Use it anyway — I know it is out of date" records
  your choice for this bundle). A blocked league file's values are shown
  but never offered as "Use league values".
- "Looks right" sits at the top of the setup card, above the fold on a
  laptop (`tests/e2e.cjs` "screens…").

## Verify against
- `webapp/app.js` — `setupRows()` (league meta), `renderAlerts()` (`use-league`), `gatePanelHtml()`,
  `toggleGate()`, `applyRuleOverrides()`, `roundsProblem()`,
  `nextPickProblem()`, `openSettings()`, `saveSettings()`, `fillSlotOptions()`,
  `DEFAULT_SETTINGS.numRounds`, counter in `renderTable()`
- `webapp/index.html` — `#draft-alerts`, Settings → Draft fieldset
- `webapp/test_ui_guards.cjs`, `webapp/test_decision_card.cjs` ("your switches lay over the rules file…"),
  `tests/e2e.cjs` ("…a rounds mismatch names its fix", "Settings shows every rule…")
