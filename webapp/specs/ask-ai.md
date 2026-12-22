---
id: ask-ai
title: Ask the AI for a read on the listed players
status: implemented
---

**As a user, I want to** press one key and get a stable or upside read on each
player on my list, across all positions, and get the same answer back when
nothing has changed.

## Steps
1. Press **Q** (or click "Ask AI").
2. Press it again on the same draft state: the cached answer returns at once.
3. **Regenerate** asks again for this state, explicitly.

## Expected
- **The prompt is the list and the position table** (`buildCardPrompt()`), as
  facts with their sources: pick, round, league shape, my picks; each player's
  rank and ADP or fallback price, "OUT: …" when he is out, role label, depth
  chart, what he would be on my roster, the chance he is gone, the facts shown
  on his row, and every fact of his brief with source and date; the four
  position rows and how the chances were made; open spots; my notes
  for those players (`trimNote()`); my roster. No wall-clock date. Reddit gems
  are left out: a blind backtest found them no better than chance. A player
  whose status had no source is marked "injury status not checked". The
  prompt says what the status check covers and its date (`statusScope()`), and
  that no status line does not mean healthy. An out player gets no stable or
  upside shape.
- **It keeps the spread.** The model is told to comment on every position,
  give each player an Upside, Stable or Balanced read with the fact behind it,
  never name a player who is not on the list, treat the counts as context (not
  name the position with the fewest left as the pick, nor say which position
  to take), say when a player is out, use only the facts given (no
  projections), and end with a "Ranking" that has every position in its first
  five. Players an answer brings in from outside the
  list are flagged; one it only quotes from a brief is not, unless it ranks him.
- **Cached by the exact prompt.** The prompt is built first and the key is
  `askCacheKey({system, prompt, model, draft})`: every byte sent to the
  model (list, briefs, roster names, notes and my edits, previous ranking, my
  own text), the model and this draft's log id. An edited note, a roster
  change or a carried-forward ranking is a new key; "New draft" starts a new
  draft id and clears the in-memory cache, so an old draft's answer can
  never come back (review 2026-11-29 §2). A hit returns the stored text
  instantly without calling the model, labelled "cached — built at pick N
  (time) from this exact prompt". Answers are kept in IndexedDB with the draft log; an
  answer that finishes after a New draft is discarded.
- **The ranking carries forward across states, never within one.** The
  answer's Ranking (`parseRanking()`) is quoted in the next state's prompt
  as "your previous answer, at pick N, ranked …"; pressing again (or
  Regenerate) on the same state quotes the same earlier answer, so the
  prompt for an unchanged state never changes (`advicePrevious()` /
  `adviceAfter()`). New draft / reset forgets it.
- **Stamp:** "Pick 86 · claude-sonnet-5-5", the cached label, "N picks
  since" with listed players taken since struck through (in the answer too),
  and a Regenerate button. The model shown is the one that answered: the
  Claude bridge pins `claude-sonnet-5-5` (`local_server.py CLAUDE_MODEL`)
  and reports the model the CLI ran; OpenAI's fallback chain reports which
  model answered, labelled "fallback — asked for X". Ollama runs with
  temperature 0 and a fixed seed.
- Without a draft slot there is no list, and Ask AI says to set the slot.
  If no LLM is configured the panel explains how to set one up; the list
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
