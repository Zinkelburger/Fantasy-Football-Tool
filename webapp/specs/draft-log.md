---
id: draft-log
title: Keep a full log of the draft and export it
status: implemented
---

**As a user, I want** every pick, every card I was shown, every check, every
AI answer and every setting change recorded as the draft happens, and one
click to download it, so next year's post-mortem is a file, not a
reconstruction.

## Steps
1. Draft as usual; nothing to turn on.
2. Click **Export draft log** in the footer (also Settings → My data, and an
   offer above the board when the draft completes).
3. Optional: start `local_server.py --save-draft-logs` and use **Save log
   to repo**.
4. `node webapp/read_draft_log.cjs <file>.jsonl` prints the per-pick audit;
   `--card 86` prints the card shown at pick 86.

## Expected
- Append-only, in this browser's IndexedDB ("ffda-log"); localStorage holds
  only the current draft's id. JSON Lines, schema `ffda-draft-log/1`; each
  event has `seq`, `t` (wall clock, recorded as data and never used by the
  card), `draft` and `type`.
- Events: `draft_start` (settings without the API key — prompts as hashes —
  the league file, bundle content hash, rules version and the rules, app
  version: not available in the static bundle, recorded as null);
  `pick` (overall, round, team slot, player, position — the feed's or
  "UNK", never guessed — matched, source, mine from the roster the feed
  attributes to me; a later correction of the same overall pick, e.g. a
  late ticker name, is another `pick` with `update: true` and `corrects`,
  and the last one wins); `unpick`; `card_shown` (the full card, once per distinct card on
  my turn); `prepick_check`; `ask_ai` (pick, card hash, cache key, prompt
  hash, requested model, model that answered, cached flag, answer);
  `turn` (one per judged turn of mine: pick, who I took, the card's top,
  card hash, rules version, whether the card was the one shown or rebuilt);
  `divergence`; `settings_change` (from → to); `guard` and `guard_answer`;
  `reset`, `restore`; `rule_switch` (a gate you switched on the setup card
  or in Settings → Draft: id, new state, the file's state; `draft_start`
  also carries your switches as `ruleOverrides`); `draft_end`.
- Export downloads `ffda-draft-log-<season>-<date>.jsonl`. Starting a new
  draft (or Reset draft state) starts a new log id; old events stay in the
  database.
- Saving to the repo is off unless the server was started with
  `--save-draft-logs` (`data/draft_logs/` is not gitignored); it then writes
  `data/draft_logs/<season>/<timestamp>.jsonl` and refuses a log carrying an
  API key.

## Verify against
- `webapp/app.js` — `makeDraftLog()`, `idbBackend()`, `logEvent()`, `feedSync()`, `syncFeed()`,
  `exportDraftLog()`, `saveLogToRepo()`, `auditRows()`
- `webapp/read_draft_log.cjs`, `webapp/local_server.py` (`save_draft_log`, `post_draft_log`)
- `webapp/test_decision_card.cjs`, `webapp/test_local_server.py`, `tests/e2e.cjs`
