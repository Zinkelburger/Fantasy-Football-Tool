---
id: live-draft-sync
title: Picks flow in live from the ESPN/Sleeper draft room
status: implemented
---

**As a user, I want to** put the draft room and this app side by side and have
picks disappear from my board automatically.

## Steps
1. Install the Chrome extension (`chrome-extension/`), open the ESPN or
   Sleeper draft page, and open this app in another window.

## Expected
- The header shows "Extension: connected" with a timestamp once data flows.
- During an active draft (at least one pick, not finished) the badge
  turns amber and reads "Extension: no data for 1m 15s" once a minute
  passes with no draft data — it used to stay green through 20 minutes
  of silence. It re-checks every 5 seconds on its own. The badge also
  shows on the phone layout, compact.
- The badge reserves its width, so the header doesn't reflow when the
  first pick arrives.
- A payload that cannot belong to the saved draft is **held, not
  merged**, and raises the which-draft prompt (see stale-draft-guard):
  a round-deep saved draft with no incoming name in it, your roster in
  the room sharing nobody with the saved roster, a Sleeper snapshot with
  far fewer picks, or an extension replay stamped more than a day ago
  that would add picks.
- **A Sleeper link or a pasted list replaces the log outright**, so it never
  does so silently over another draft (`sourceConflict()`). It asks unless the
  list is the same Sleeper draft, has every saved pick in its place, or is a
  paste correcting up to half of an earlier paste. "Keep the saved draft"
  leaves the list out and stops following; "Start a new draft" archives the
  saved one and uses the list.
- **Following stops** when the draft completes, and on New draft, Reset,
  Restore and Import, so a reload cannot bring the old picks back. The
  extension does not take up a draft that was stopped or refused
  (`ffda.sourceDeclined`), even while its room is open; following its link
  again does.
- **A followed draft of another size** than my settings raises an alert with
  both sizes and one button to match it (`setupMismatch()`).
- **One feed core, tested hostile.** Every payload goes through the pure
  functions `feedProblemFor` → `feedApply` → `feedSync` (and `feedCard` /
  `feedCardShown` for the card on the clock), the same ones the replays in
  `webapp/test_feed_replay.cjs` drive with the 2026 draft: picks late or
  out of order, a newest-first ticker, bursts over 12, duplicates, a tab
  asleep for ten picks, alias and off-board names, a mid-draft reload and
  storage full all end with the same pick log, roster, attribution, cards,
  verdicts and log as the clean run.
- ESPN picks accumulate (append-only): a short scrape never un-picks the
  board. **Order** (`mergePickOrder()`): a new name goes just before the
  next already-known name after it in the scrape, so a pick that shows up
  late lands in its own place instead of at the end; a new name with no
  known name after it is the newest pick. A newest-first ticker is detected
  from the known names and reversed (remembered as `ffda.tickerDir`).
- Sleeper's available list is a complete set with no order: picked = board
  minus available, recomputed each time (an undo leaves), kept in arrival
  order (`ffda.sleeperLog`); within one scrape new names go in board order,
  except my own picks, which go to my turn. K/D-ST never appear in it.
- My roster fills in from the draft room's "my team" area (ESPN cells
  marked myTeam, Sleeper's roster panel). It is the only source of which
  picks are mine (see divergence-banner). A roster player the ticker never
  showed is placed at my turn.
- **Position comes from the feed or is unknown.** A board player has his
  board position; an off-board name has D/ST only when its own text says so
  ("Raiders D/ST"), else it is unknown — never a guessed kicker (review
  2026-11-29 §2 bug 1). An unknown position fills no starting slot; an
  off-board player of mine with no position raises "Position unknown" with
  one-click K / D/ST / QB / RB / WR / TE buttons (`ffda.posOverrides`).
- **Gaps are reported, not papered over.** If my pick is not where my turn
  says (picks missing before it — e.g. a burst longer than ESPN's ticker,
  or picks made while storage was full before a reload), a "Pick feed" note
  says so and that turn's verdict waits. ESPN's ticker length was never
  measured; the replays assume 12.
- The "new draft?" prompt does not fire when my room roster still shares a
  player with the saved roster, however many unseen names the ticker sends
  (a tab that slept past the ticker window used to raise it mid-draft).
- Updates arrive while this tab is in the background — no tab switching.
- Scraped names are fuzzy-matched to board names; a bad match is fixable
  with Undo (see mark-picked-and-undo).
- Without the extension, everything still works by clicking "Picked" by hand.

## Prep survives the browser (extension installed)
- Your **prep** — player ratings, note edits, imported ranks — is mirrored
  into `chrome.storage.local` (`ffda_prep`) on every change. The reason is
  that localStorage is the wrong place for the only copy: "clear browsing
  data" wipes it, and it doesn't cross origins, so a local copy of the tool
  and foss.football can't see each other's work.
- localStorage stays the working copy: synchronous, always present, and
  completely unchanged when no extension is installed.
- Conflicts are settled by timestamp, whole-blob, by the page: it adopts
  the extension's copy only when `prep.savedAt` is newer than its own, and
  pushes its own up when the extension's is older or absent. Merging two
  edit histories per-player would invent a third state neither browser had.
- The page never adopts a remote copy while a note is open for editing.
- The bridge drops the storage-change echo of a prep write made by this
  same page (it remembers the last blob it pushed), so rating a player
  doesn't re-render the board or claim "draft data received". A prep change
  from a *different* tab is still relayed, which is how two open copies of
  the tool stay level.
- An older extension that doesn't know `save-prep` is harmless: the message
  is ignored, no prep comes back, and the page runs on localStorage alone.
- "Reset draft state" clears ratings and pushes the cleared copy; edited
  notes and custom ranks are kept.

## Since the 2026-11-30 verification
- **Room pick number** (`draft_clock`, from the extension 1.6.0): the true
  pick count; when it and the feed's names disagree, a red "Pick feed" alert
  says so at once with how many picks are unknown (before your own pick).
- **Undo**: a name two scrapes in a row leave out while showing picks on
  both sides of it is removed; the room's pick number going down removes the
  newest names at once (`applyUndo`).
- **Spellings**: names compare after `normName` (accents, case, periods,
  apostrophes straight and curly, hyphens, suffixes); a feed name that
  matches no board player is listed with candidates for a one-click
  confirmation or "not on the board" (`nameAliases`).
- **Un-pick** of a feed pick keeps the room's pick in the log, unmatched,
  so the count stays right; the player counts again when the room lists him
  again. A Sleeper un-pick clears when he is available again.
- **Positions** for your own roster cells come from the room when it shows
  them (`roster_players.positions`).

## Verify against
- `webapp/app.js` — `message` listener, `sourceConflict()`, `followSleeper()`,
  `stopFollowing()`, `setupMismatch()`, `feedProblemFor()`, `feedApply()`,
  `feedDerive()`, `feedSync()`, `mergePickOrder()`, `mergeSleeperPicks()`,
  `derivePickLog()`, `myRosterNames()`, `attributeMine()`, `feedPos()`,
  `feedGaps()`, `applyExtMessage()`, `renderExtStatus()`, `extSilenceMs()`,
  `computePickedFromAvailable()`, `savePrep()`, `mirrorPrep()`, `adoptPrep()`
- `webapp/test_feed_replay.cjs`, `tests/e2e.cjs` ("2026 replay through the page…")
- `chrome-extension/bridge.js` (`PREP_KEY`, `save-prep`, `lastPrepPushed`),
  `chrome-extension/content.js`
