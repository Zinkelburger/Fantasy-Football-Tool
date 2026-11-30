---
id: ask-ai
title: Ask the AI for commentary on the decision card
status: implemented
---

**As a user, I want to** press one key and get an AI's take on the players
the decision card lists — each labelled by upside, any disagreement with the
card said out loud — and get the same answer back when nothing has changed.

## Steps
1. Press **Q** (or click "Ask AI").
2. Press it again on the same draft state: the cached answer returns at once.
3. **Regenerate** asks again for this state, explicitly.

## Expected
- **The prompt is the card** (`buildCardPrompt()`): pick, round, league
  shape, my following pick, the card's top and why, and every card row with
  its board rank or fallback price, value or reach, next-pick verdict, wait
  cost, role label, backup relation, the facts on the row (price source,
  reach, team change, bye clash, injury) and card rules, plus position runs;
  this season's Reddit gems for card players (claim, date, source type,
  status; never a previous season's file); this season's notes or my own
  edits for card players, trimmed to their "Draft take" line and opening
  (`trimNote()`); my roster as context. No marks, no wall-clock date.
- **Commentary, not a new list.** The model is told to comment on the card's
  players in card order, never to name a player who is not on the card, to
  write "I disagree with the card:" with a reason instead of re-ranking
  silently, to use only the facts and notes given (no projections, no ESPN
  projections), and to finish with a "Ranking" of card players. Players an
  answer names that are not on the card are flagged in the stamp.
- **Cached by the exact prompt.** The prompt is built first and the key is
  `askCacheKey({system, prompt, model, draft})`: every byte sent to the
  model (card, roster names, notes and my edits, gems, previous ranking, my
  own text), the model and this draft's log id. An edited note, a roster
  change or a carried-forward ranking is a new key; "New draft" starts a new
  draft id and clears the in-memory cache, so an old draft's answer can
  never come back (review 2026-11-29 §2). A hit returns the stored text
  instantly without calling the model, labelled "cached — built at pick N
  (time) from this exact prompt: card <hash>, your roster, notes, gems and
  previous ranking". Answers are kept in IndexedDB with the draft log; an
  answer that finishes after a New draft is discarded.
- **The ranking carries forward across states, never within one.** The
  answer's Ranking (`parseRanking()`) is quoted in the next state's prompt
  as "your previous answer, at pick N, ranked …"; pressing again (or
  Regenerate) on the same state quotes the same earlier answer, so the
  prompt for an unchanged state never changes (`advicePrevious()` /
  `adviceAfter()`). New draft / reset forgets it.
- **Stamp:** "Pick 86 · claude-sonnet-5-5", the cached label, "N picks
  since" with card players taken since struck through (in the answer too),
  and a Regenerate button. The model shown is the one that answered: the
  Claude bridge pins `claude-sonnet-5-5` (`local_server.py CLAUDE_MODEL`)
  and reports the model the CLI ran; OpenAI's fallback chain reports which
  model answered, labelled "fallback — asked for X". Ollama runs with
  temperature 0 and a fixed seed.
- Without a draft slot there is no card, and Ask AI says to set the slot.
  If no LLM is configured the panel explains how to set one up; the card
  works without any.
- A failed or interrupted request shows the error and re-enables Ask AI; a
  partial answer never overwrites the error; it never silently switches to
  a paid provider. Fresh (uncached) queries are rate-limited to one per 5 s.
- Every ask (cached or not) is written to the draft log with the prompt
  hash and the answer.

## Verify against
- `webapp/app.js` — `askLLM()`, `buildCardPrompt()`, `askCacheKey()`,
  `advicePrevious()`, `adviceAfter()`, `renderAiStamp()`, `namesOffCard()`,
  `streamClaudeCode()`, `streamOpenAI()`, `streamOllama()`
- `webapp/local_server.py` — `CLAUDE_MODEL`
- `webapp/test_decision_card.cjs`, `webapp/test_draft_connection.cjs`,
  `tests/e2e.cjs` (Claude advice scenario)
