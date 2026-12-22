---
id: export-backup-state
title: Back up / move my prep to another browser
status: implemented
---

**As a user, I want to** export my draft prep to a file and import it
elsewhere — localStorage is per-browser, and draft day might happen on a
different machine.

## Steps
1. Settings (⚙) → "Export my data" downloads one JSON file.
2. Settings (⚙) → "Import my data…" on the other machine restores it.

## Expected
- Round-trips: target markers, manual picks, un-pick overrides, my team,
  rank overrides, edited notes, prompts, and scoring format.
- The API key is never exported (it's a secret); importing keeps the
  destination browser's key as-is.
- Import validates the file (JSON + an app marker) and asks for confirmation
  before replacing — a bad file never silently corrupts state.
- The live draft travels too — the extension's last payloads, the ticker
  log and its order, the Sleeper log and positions set by hand — so a draft
  can move machines mid-draft; an old backup without them replaces the
  destination's cached draft rather than mixing two drafts.

- Importing stops following a Sleeper draft; the picks come from the file until
  I follow the link again. A backup of a followed draft (`draft_info`,
  `draft_clock`: payloads with no list of names) imports like any other.
- The backup carries your gate switches, name confirmations and the draft's
  own season and dates (`meta`, `season`). Importing archives the current
  draft and prep first, and keeps the backup's season: a 2026 backup
  imported in 2027 is a 2026 draft, and the which-draft prompt says so.

## Verify against
- `webapp/app.js` — `exportBackup()`, `importBackupFile()`
- `webapp/index.html` — backup buttons in `#settings-dialog`
