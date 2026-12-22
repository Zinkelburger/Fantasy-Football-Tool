# Draft tool UX review, 2026-12-21

The real 2026 draft (slot 11 of 12) replayed in Chrome at the owner's 16 turns, in the draft-day
version (commit 84bc6ab) and today's version, at 960x1000, 1440x900 and 390x844. Today's version
ran on the draft-day board (`webapp/fixtures/board_2026_std.json`). No AI was called.

"Today's version" below is the one before the rebuild of the same day. The rebuild is in
`webapp/` (screenshots 5 to 7); the first proposal was `mockup.html`
(open it directly; `?turn=35|38|45|59|83|86`).

## What went wrong on the clock

1. **Scarcity was measured to the wrong pick.** From slot 11 the "next pick" at the first turn of a
   pair is three picks away. The draft-day tool said "no position is scarce" at 35, 83, 107, 131 and
   179. Today's card shows a wait cost of 0 at all four positions at the same turns
   (`follow` in `cardEngine()`, `webapp/app.js` line 1156). Measured to the pick after the pair, the
   same simulator says lead WRs go from 12 to 5 between 59 and 83, and lead backs from 2 to 0
   between 86 and 107 (one lasted in the real draft).
2. **On draft day it was also hidden.** The default screen was a ranked list beside an empty AI pane
   (screenshot 1). The position table needed a second tab and a button (screenshot 2). In today's
   version that table opens below the fold at 960x1000, under the card.
3. **Today's card does not show a spread of positions.** At 960x1000, 3 to 5 of its 10 to 14 rows are
   visible, and at no turn are all four positions visible. At 35 the visible rows are WR, WR, WR, RB.
4. **The #1 row is a second QB at 86, 107, 110, 131, 134 and 155.** He is highlighted, with "value 57" at
   131, above an amber line saying the QB slot is filled (screenshot 4).
5. **The most important fact about a player can be missing.** At 59 the card lists Josh Jacobs as
   "stable", "clear RB1". The draft-day notes said he was on the commissioner's exempt list. The notes
   are retired and no player on the board has an injury field.
6. **Old notes push the board off screen.** Undismissed "You took X; the card had Y first" notes pile
   up. By 131 alerts fill 420 px and 7 board rows are left (screenshot 4).
7. **Too much text.** The card holds 492 to 936 words and 131 to 179 numbers. Each fact appears up to three
   times: column, reason line, amber line.

## Flow

- Waiting: between turns the card folds to a seven-line header with no players. The 20-pick wait
  gets the least information, though it is the real thinking time.
- Check strip: 97 words for one player; it covers the card and leaves two rows visible.
- Ask AI: the answer gets a 172 px pane at 960x1000.
- Setup: 704 words before the first pick, mostly rule evidence. "Looks right" is visible.
- Search with no match shows an empty table and no message.
- Keyboard: arrows, `/`, `C` and 1-9 work. No player row takes focus, so Tab walks through one rating
  button per player.
- Contrast: no text under 4.5:1 on the screen checked. Card text is mostly 11 to 12 px.
- Phone: the first screen shows three surnames from the card. The full card is under "Note".

## What was built

One screen, the same on and off the clock. Definitions: `research/draft_scarcity/SPEC.md`;
behaviour: `webapp/specs/decision-card.md`.

- **Position table, four rows:** how many you have, who is next up and the chance he is gone, who is
  likely still there at the later pick, and how many of the top group are left now and by then. Only the last cell is
  shaded, each line by the share of its own group expected to go.
- **Menu:** 2 QB, 3 RB, 3 WR, 2 TE in board order, no #1. Each row has a stable or upside label, what he
  would be on your roster, the chance he is gone, and one dated line. It stays the same through both
  picks of a pair; taken players are struck out.
- **Left:** your lineup by slot with byes and your backs' backups, then the board.
- **Player tab:** his facts at this pick, what is known about him with sources, then any Reddit gems.

What changed from the mock-up:

- "Drop" is gone: the wait cost behind it failed its calibration test.
- "Goes about" became the chance he is gone, at both picks when others pick in between.
- The line about the picks between your two is gone.
- Players who are out share one line at the end of their position, do not use up a place, and are
  not counted in the position table.
- "Likely still there" goes by the player's own chance, at least even.
- At 1440 px the menu has the full width until a tab is used; then the tabs sit beside it. Under 860 px one view shows at a time.

At 59 and 960x1000 the right panel holds 404 words against 749 before. All ten players who can be
picked are visible against 4 of 13, but the last one, Tucker Kraft, is cut off after his first two
lines and needs a small scroll. At 1440x900 all ten fit. The whole screen has about as many words as
before (636 against 628) and more numbers (207 against 153), because 20 board rows and every player's own line now fit.

## Limits

One draft and one slot. Nobody but the reviewer has used the new screen. It shows whether the information is on
screen, not whether it would have won more games.
