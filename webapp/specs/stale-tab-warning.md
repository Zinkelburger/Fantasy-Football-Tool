---
id: stale-tab-warning
title: One tab owns the draft; any other tab is read-only and says so
status: implemented
---

**As a user, I want** two open copies of the tool never to overwrite each
other's draft, and the one that is not in charge to say so plainly.

## Steps
1. Open the tool in two tabs or windows.
2. Read the banner in the second one; **Take over this draft here** moves
   ownership, **Reload to see its latest** refreshes it.

## Expected
- The first tab claims the draft (`ffda.tabOwner`, renewed every 5 s; a
  reload of the same tab keeps it, closing it gives it up at once). Any
  other tab is **read-only**: a red banner "Another tab owns this draft —
  this one is read-only: it saves and logs nothing", and it writes nothing
  to storage and nothing to the draft log, so it cannot overwrite the owner.
- The owner shows no banner from its own changes. If another tab takes
  over, the old owner turns read-only within 5 s and shows the banner.
- An owner that goes quiet for 15 s (a crashed tab) can be claimed by the
  next tab that opens.

## Verify against
- `webapp/app.js` — `TAB_ID`, `claimTab()`, `readOnly` in `store.save()` and
  `logEvent()`, the banner in `renderAlerts()` (`take-over`)
- `tests/e2e.cjs` ("a second tab is read-only with a banner…")
