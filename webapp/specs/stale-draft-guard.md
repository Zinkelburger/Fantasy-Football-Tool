---
id: stale-draft-guard
title: Never draft on top of last season's saved picks
status: implemented
---

**As a user, I want** the tool to stop and ask when the picks it has saved
might belong to a different draft, so a new draft never opens on last
year's board or merges into it.

In 2026 a fresh dashboard opened at "Pick 121" on 118 picks saved from the
previous season, and the new draft's first pick merged into them. Nothing
said so.

## Steps
1. Open the tool with saved picks from another season, or saved more than
   a day ago, or saved by a version that didn't record draft dates.
2. Or: be a round or more into a saved draft when the draft room starts
   sending picks that are not in it.
3. Choose **Continue this draft** or **Start a new draft**.

## Expected
- A modal prompt blocks the board until answered: "Saved draft from
  <date>, <n> picks — continue it or start a new draft?", with one line
  saying why (another season; last pick N ago; saved before dates were
  recorded; the room's picks don't match; your room roster shares nobody
  with the saved one; the extension is replaying day-old data). Escape
  does not dismiss it.
- Draft metadata is saved with the picks (`ffda.draftMeta`: season,
  started, last pick time, pick count, first picks, setup confirmed).
  State with no metadata counts as unknown and prompts whenever it has
  picks.
- While the prompt is open, incoming extension payloads are **held, not
  merged**.
- **Continue** keeps everything, stamps the draft as current (no new
  prompt until it really goes quiet for a day) and merges any held
  payloads.
- **Start a new draft** copies picks, extension state, manual picks,
  roster, un-pick overrides, ratings and the last AI ranking to a dated
  key (`ffda.archive.YYYY-MM-DDTHHMMSS`, listed in `ffda.archives`) —
  nothing is deleted — then clears the draft state and shows the Draft
  setup card. If the prompt came from a live feed, the held payload is
  applied as the new draft's first data; otherwise the extension's stored
  copy is cleared and only payloads stamped within the last day are kept.
- **A list from another site or draft** (a followed Sleeper draft, a paste)
  asks too: "The Sleeper draft you follow is not the saved draft … Which one do
  you want?", with how many saved picks it would replace. The first button
  then reads **Keep the saved draft** and leaves the list out (see
  live-draft-sync).
- Ratings, edited notes, imported ranks and settings are kept either way.
- If the archive can't be written (storage full), the old draft is left in
  place and the storage banner says why.
- The live-feed rule is conservative because ESPN's ticker shows only
  recent picks: a short feed of new names is normal until the saved draft
  is at least a round deep, and undoing one pick (roster shrinks to a
  subset) is not a conflict. A feed whose roster still shares a player with
  the saved roster is the same draft, whatever names the ticker sends: a tab
  asleep past the ticker window used to raise the prompt mid-draft, and
  "Start a new draft" would then have archived the real draft.
- Whatever is chosen, nothing is lost: "Start a new draft" archives first,
  and Settings → My data → Archived drafts can restore it (see
  start-new-draft).

## Verify against
- `webapp/app.js` — `staleDraftReason()`, `feedConflict()`, `feedIsOld()`,
  `guardText()`, `feedProblem()`, `openGuard()`, `continueSavedDraft()`,
  `startNewDraft()`, `archiveDraft()`, `notePicksChanged()`, the load-time
  check at the end of `initApp()`
- `webapp/index.html` — `#guard-dialog`
- `webapp/test_ui_guards.cjs`, `tests/e2e.cjs` ("last season's saved draft…")
