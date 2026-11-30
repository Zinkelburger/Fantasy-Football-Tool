---
id: opportunity-flags
title: See what a player scored last season against what his chances were worth
status: implemented
---

**As a user, I want to** see a veteran's points per game last season next to what a
typical player would have scored from the same targets and carries, as a
plain number with no verdict.

## Steps
1. Hover any veteran's name on the player board.
2. Open the player's note and read the line under the tab bar.

## Expected
- Hovering the **name cell** of any player with last-season data shows:
  `<prevSeason>: <actual> PPG on <expected> expected from his chances (<n> games).`
  The year is the bundle's `prevSeason` (the opportunity file actually
  used, normally the board season minus one), never a literal.
  Expected PPG is usage-based expected points, bundled per scoring format.
- **No verdict.** The tooltip used to add "the strongest buy signal in our
  research" / "gave back about 2 points a game" lines, which were Buy/Fade
  reasoning in another place; finding 38 found nothing beyond the draft
  price that predicts next season, and the owner removed buy/fade on
  2026-11-30. The read now says what happened and stops.
- The note pane meta line carries the same numbers:
  `TEAM POS, rank N · 2025: 13.9 PPG, 11.2 from his chances` (the 2026 board).
- No glyph, no colour, no new column. Unchecking **Research context** in the
  toolbar hides the tooltip line and the note-pane numbers.
- Players without last-season data (rookies, injury redshirts) show nothing.

## Verify against
- `webapp/app.js` — `oppRead()`, name cell in `renderTable()`, `renderNotePane()`
- `webapp/build_data.py` — `load_opportunity()`, `xfp/ppgPrev/gapc/gPrev` fields and the bundle's `prevSeason`
