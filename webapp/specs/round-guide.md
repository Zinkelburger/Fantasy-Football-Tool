---
id: round-guide
title: Get round-by-round context for the round I'm actually in
status: implemented
---

**As a user, I want to** see a line of context for the current round, right
in the draft room, and know which of the card's gates apply now.

## Steps
1. Look at the line under the filter bar while drafting.
2. Click **all rounds** to open the full round-by-round guide.
3. Click any link in the line or the dialog.

## Expected
- The line shows the current round (`R<n>`, from picks made ÷ `numTeams`,
  capped at the configured number of rounds) and the guide text for its
  round band (1-2, 3-5, 6-8, 9-11, 12 to the last round — "12-16" in a
  16-round league).
- **Gate facts only** (2026-11-30): the guide states what the card's
  switched-on gates do in each round and nothing else — the "zero-RB lost
  in our sims", "never reach", "lottery rounds" lines and the bench line are
  gone. As shipped only the slot-filling line remains (rounds 12+).
- **Generated from `data/draft_rules.json`** (`guideBands()`), the file the
  decision card's gates come from: a line tied to a gate
  (`no_qb_before_round`, `qb_by_round`, `te_by_round`,
  `fill_starting_slots`) disappears when that gate is switched off, and
  `{rule.param}` tokens are filled from the rule, so the guide and the card
  cannot disagree. A band with no lines left is dropped, and in a round no
  band covers the line is hidden. As shipped (the QB gates off) the guide
  says nothing about QB timing; rounds 6-8 have no line.
- **No finding-based warnings.** The tight-end "dead zone", the WR age line
  and the "never reach for a handcuff" line were removed on 2026-11-30 with
  the Buy/Fade marks (owner decision): they rested on findings, not on facts
  about the pick in front of the owner. Nothing in the guide reorders the
  card; only the gates do.
- Claims in the text link to their write-ups on foss.football, opening in a
  new tab (`target="_blank" rel="noopener"`).
- **all rounds** opens a dialog with every band plus a bench line; it closes
  via × or Esc like other dialogs, and names the rules version.
- Unchecking **Research context** hides the guide line; the dialog stays
  reachable only through the line, so it effectively goes too.
- With no picks logged the line reads R1; it updates as picks come in.

## Verify against
- `data/draft_rules.json` (`guide`), `webapp/app.js` — `guideBands()`,
  `renderRoundGuide()`, `renderGuideDialog()`, `btn-round-guide` wiring
- `webapp/index.html` — `#round-guide`, `#guide-dialog`
- `webapp/test_decision_card.cjs` ("the round guide comes from the same rules file…")
