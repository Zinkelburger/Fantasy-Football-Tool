# TODO

## Season review agenda (triaged 2026-11-30)

From `docs/SEASON-REVIEW-2026-11-29.md` section 5, ranked as there.
"Today" = the 2026-11-30 build session; status for items outside this
research lane is what was assigned, not verified here.

| # | Item | Status |
|---|---|---|
| 1 | Commit the guard set, fix the seven guard bugs | not in the research lane; check the session's commits |
| 2 | Save an ECR snapshot every week with the decision | open unless done today; B19 depends on it |
| 3 | Resolver fixes (pool before registry, suffixes, all-caps nicknames, title rule) | not in the research lane; check the session's commits |
| 4 | Gems log and grader; retire prose notes and sentiment claims | not in the research lane; check the session's commits |
| 5 | Regrade after week 17 (marks, B11, findings 15, 21, 27, lineups vs ECR) | **built today**: `research/season-review-2026/`; weeks 1–11 run saved. **Rerun with `--through-week 17` after week 17 and commit the output** |
| 6 | Fix the reversed TE port; test board order + gates, each gate alone | **done today, corrected after a simulator defect** (`research/draft_card_backtest/VERDICT.md`): no gate can be told apart from plain board order (~0.15–0.3 wins resolution), none survives Holm; fill-every-slot ships for lineup completeness only. Leads B24–B25, defect rerun of findings 04/19/20/22 is B26 |
| 7 | Which ADP source predicts this league's picks | **done today for 2020–2025**: `research/adp-source/README.md` (2021 excluded, five drafts: the FFC/ESPN average forecasts opponents' picks best, MAE 11.5 vs 14.2 FFC; ESPN only where FFC has no price; Sleeper undetermined. Board order stays FFC per the card backtest). Open: export the 2026 draft (`analysis/fetch_espn.py`) and rerun; archive FFC, ESPN, Sleeper and FantasyPros ADP the morning of the 2027 draft |
| 8 | Marks against price, out of sample | **done today**: finding 42. 16 a fairly tight null, 17 a near-miss (unproven), 18 uninformative, 10 an in-sample effect; the test is underpowered for single marks. Marks removed by owner decision; re-test 10 and 17 (B21) |
| 9 | ECR vs usage EP vs blend for start/sit | open: BACKLOG B19 (needs item 2) |
| 10 | Kickoff-keyed lint timers + regular-season check; replay 2026 with zero un-linted games | open unless done today |
| 11 | Guard thresholds on all 12 teams; 27 moves vs finding 22 holes-only | open: BACKLOG B20 |
| 12 | Relabel or rerun simulator-v3 findings (01, 02, 14, 20) | **relabelled today** (Low); rerun is BACKLOG B18 |

Also before the 2027 draft (section 2): kicker bug, preflight season
default, Ask AI cache key — draft-site lane. Other open research items
from the review: finding 10 frozen re-test (B21), weather fair test
(B22), DJ Turner flag vs finding 26 (B23).

Stop doing (review): new per-player features meant to beat price;
tuning draft-card score terms; weekly tools nothing refreshes;
leaving finished work uncommitted; the per-answer weather requirement
until a season of forecasts is archived.

---

# Mock-draft verification (do this BEFORE the 2027 draft week)

*Status 2026-11-30: stale for 2026 (the draft is done; nothing below
was ticked). Keep as the 2027 pre-draft checklist; dates below are the
2026 ones.*

The extension's draft-room sync depends on each site's CSS class names —
the single most likely thing to be broken on draft day. **ESPN and
Sleeper were verified in mock drafts; Yahoo and CBS have NEVER
been tested against a live draft room.** Their scrapers are educated
guesses and should be assumed broken until a mock draft proves
otherwise.

Deadline: family league drafts around Labor Day (2026-09-07). Run these
by **late August** so there's time to fix selectors.

## The checklist

- [ ] **Sleeper mock draft** — re-verify (was working; selectors rot).
  Picks should appear in the app as they happen. Sleeper reports the
  *available* list, so the board should stay a complete snapshot.
  Also run `node webapp/fixtures/sources/record_sleeper.cjs <draft link>
  /tmp/mock.json --watch` to time how far Sleeper's public API runs behind
  the room (`docs/SITE-SUPPORT.md`).
- [ ] **ESPN mock draft** — re-verify (was working). Watch the console:
  `espn-draft.js` logs which container it scoped "Your Team" to. If it
  warns that no my-team container matched, your draft slot won't
  auto-detect — find the real container in DevTools and add it to
  `MY_ROSTER_CONTAINERS` in `chrome-extension/espn-draft.js`.
- [ ] **Yahoo mock draft** — NEVER TESTED. Watch for `[ffda:yahoo]`
  console lines saying which selector matched.
- [ ] **CBS mock draft** — NEVER TESTED. Watch for `[ffda:cbs]`.

## How to run one

1. `chrome://extensions` → verify the extension is loaded (Reload it if
   the manifest changed).
2. Join a mock draft lobby on the site.
3. Open the draft tool (foss.football → Draft Tool, or `webapp/index.html`)
   side-by-side. Header should say **Extension: connected**.
4. Confirm: picks stream in, your roster fills only with YOUR players,
   and names match the right people (fuzzy matcher can miss — click
   Undo on a wrong row to override).

## If nothing comes through (Yahoo / CBS especially)

In the draft-room page console run
`document.dispatchEvent(new Event('ffda-snapshot'))` and give the
downloaded file to a Claude session (or a GitHub issue); `'ffda-diag'`
instead prints only the panels that look like pick lists. Names and long
ids are replaced, but look through it first. The selectors in
`chrome-extension/<site>-draft.js` can be fixed from it. For any other
site, paste its pick list in Settings, Draft.

## Also before draft day (smaller)

- [ ] Re-fetch data feeds if stale (see `docs/DATA-SOURCES.md` —
  JuiceBox sheets + FantasyPros CSV go suspect after ~1 week in August;
  re-fetch the morning of the draft, then `python3 build_deploy.py`).
- [ ] `python3 engine/update_ranks.py` daily during draft week.
