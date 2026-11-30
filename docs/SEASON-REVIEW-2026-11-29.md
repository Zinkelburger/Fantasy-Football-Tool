# Season review, 2026-11-29

Five Opus reviewers each took one area, read-only: Reddit name matching, Reddit
signal quality, the draft tool, the in-season engine, and the research agenda.
Nothing was edited, committed, fetched or written to ESPN. Numbers below were
measured by the reviewers on local files unless marked otherwise. One season
cannot validate or refute a finding, and several samples here are small; each
section says where.

The uncommitted work reviewed here is the draft-tool rebuild and the in-season
guards described in the 2026-11-27 build summary.

## 1. Reddit

### 1.1 Name matching: the hunch is half right

Question tested: would the old "full player name" match have done better than
the nickname and surname work?

Measured on the whole saved corpus (1,573 posts, 151,400 comments, 649-player
pool), plain full-name match plus the 30 hand-written nicknames versus the
current resolver:

| | Full name + nicknames | Resolver |
|---|---|---|
| Comment mentions found | 32,749 | 100,444 |
| Comments with at least one player | 21,822 | 52,959 |
| Claims where the player is found in the thread | 71% | 97% |
| Claims where the player is found in the source comment | 28% | 74% |

- Unique surnames are most of the gain and were right in 49 of 54 hand-checked
  comment hits.
- Titles are much worse: 30 of 109 extra title hits were wrong. Title Case
  defeats the capitalization check ("All" became Erick All 10 times, "Green
  Bay" became Taylen Green 4 times).
- The machinery stacked on top of surnames is where the time went and where it
  now does damage:
  - `non_players.json` is checked before the player pool
    (`resolve_names.py:776`). After the pool grew from 337 to 649 on Oct 28,
    87 of its entries are real pool players. The resolver now drops 1,510
    full-name mentions outright, including Mac Jones (74) and Malik Davis (70).
  - "Marvin Harrison Sr." has its suffix stripped and so blocks Marvin
    Harrison Jr.: 76 mentions lost.
  - Half the nickname list is disabled. "cmc", "jsn", "jt" and "etn" are in the
    system word list, so those nicknames are dropped at the start of a sentence
    (`resolve_names.py:320`); about 854 such openings exist in the corpus.
  - LLM adjudication (`adjudicate.py`, 375 lines, three MCP tools) made 42
    decisions, all on Aug 26.
- Cost, from git history: 12 of 25 scraper commits, seven of them on Sep 4;
  `resolve_names.py` is 1,057 lines against about 40 for a full-name matcher;
  `non_players.json` has 557 entries.
- The October Perine miss was not a name problem. It came from the usage
  keyword filter, the date window and the result limit.

Limits: threads were chosen by resolver-ranked tools, so this cannot show what
full-name matching would have found that the resolver hid. The old 2025 matcher
also matched bare last names and nicknames, so "full name only" was never the
real baseline.

For 2027:

- Keep full name first, unique non-dictionary surnames, and the nickname list.
- Replace the 379 automatic first names with a curated list. The top 30 cover
  79% of first-name hits.
- Fix now: check the pool before the non-player registry, compare suffixes
  exactly, delete the 268 "not in pool" registry entries, exempt all-caps
  nicknames from the dictionary rule.
- In titles accept only full names, nicknames, or surnames that are not English
  words, team words or cities. That removes 25 of the 30 wrong title hits.
- Delete `adjudicate.py` and its tools and the ADP tie-break for shared
  surnames; show those mentions as ambiguous.

### 1.2 Signal quality: comments are mostly noise, and the pipeline loses the gems

- Random sample of 150 comments: 99 off-topic or banter, 44 generic opinion,
  2 sourced facts, 5 reasoned non-consensus calls. None was a gem.
- Random sample of 120 extracted claims: 69% generic, 16% sourced (mostly last
  season's stats or coach talk; about 7% new primary-source facts), 9%
  non-consensus predictions.
- 88% of the 5,137 claims have basis `consensus` or `single_commenter`; 43% are
  `sentiment` or `market`. Sentiment volume tracks ADP (Spearman −0.57, n=129)
  and shows no independent signal.
- Upvotes do not find gems. 12 of 13 traced gem comments ranked outside the top
  five by score in their thread; median score 3. `RESEARCH.md` §3 reads the top
  five by score, and `thread_digest` prunes score-0 leaves.
- The source ladder works against gems. 11 of the 14 gems below came from
  single commenters or team-subreddit fans; beat and analyst reports missed
  several times.
- The notes found gems and argued them away. The Emanuel Wilson note said to
  leave him on waivers because nobody had corroborated a commenter's touch
  projection (he is RB18); the Matthew Golden note called him "a bench profile"
  (he is WR8).
- In 23 gradable pre-season role claims: 11 right, 9 wrong, 3 mixed. Bold
  upside calls went 0 for 6, role-limiting calls 6 for 6. Too small to quote as
  a hit rate.

What a gem looked like in this data: one player's role stated as a mechanism
(boundary receiver in two-WR sets, depth-chart order, a snap threshold, a
limp), disagreeing with the price or the top-voted take, about a cheap player,
and checkable against `advanced_usage_2026_weekly.csv`. Attribution words and
team subreddits are enriched for gems; score, links and thread type are not.

### 1.3 Gems of 2026

Pre-season, checked against weeks 1–7. These were found by working backwards
from surprise outcomes, so they show what a gem looks like and give no gem
rate.

| Player | Date | Claim (paraphrased) | What happened |
|---|---|---|---|
| Emanuel Wilson | 8/31 | Emanuel Wilson averages at least 10 touches a game in weeks 1-4. (ADP about 212) | 21, 9, 21 carries weeks 2–4; RB18 |
| Matthew Golden | 9/2 | Matthew Golden plays at least 70% of Green Bay's offensive snaps in weeks 1-7. | 77–88% snaps, 27% target share, WR8 (ADP WR57) |
| Tre Tucker | 8/11, 9/2 | Tre Tucker leads Las Vegas wide receivers in targets per game in weeks 1-7. | WR13, undrafted (ADP 210) |
| Christian Watson | 8/26 | Christian Watson plays at least 75% of Green Bay's offensive snaps in weeks 1-7. | 68–90% snaps, WR3 (ADP WR29) |
| Chuba Hubbard | 9/2 | Chuba Hubbard gets at least 60% of Carolina's running-back touches in weeks 1-7. | 61–94% snaps, RB13 (ADP RB32) |
| Stefon Diggs | 8/27 | Stefon Diggs scores the most half-PPR points per game among Washington wide receivers in weeks 1-7. | 11.5 vs McLaurin's 7.7 ppg |
| Isaiah Likely | 9/2, 9/4 | Isaiah Likely is one of the Giants' top two players in targets per game in weeks 1-7. | TE2, 27% target share (ADP TE10) |
| Eli Stowers | 8/26 | Eli Stowers plays in no more than two of Philadelphia's games in weeks 1-4. | 1 game, 18% snaps, 0 points |
| Jaylen Warren | 8/26 | Jaylen Warren leads Pittsburgh running backs in snap share in weeks 1-7. | 62–97% snaps weeks 2–7, RB11 |
| Tony Pollard | 9/3 | Tony Pollard leads Tennessee running backs in carries per game in weeks 1-7. | 7–25 carries a game; Spears 3.3 ppg |
| Denzel Boston | 9/4 | Denzel Boston is one of Cleveland's top three wide receivers by snap share in weeks 1-7. | 87–95% snaps, WR23 (ADP WR61) |
| Jalen Coker | 9/2 | Jalen Coker averages at least four targets a game in weeks 1-7. | 23% target share, WR30 (ADP WR54) |
| Alec Pierce | 8/26 | Alec Pierce misses at least one of Indianapolis's games in weeks 1-4. | Out with a heel injury from week 3 |
| Kenneth Walker | 8/31 | Kenneth Walker plays at least 65% of Kansas City's offensive snaps in weeks 1-7. | 68–82% snaps, RB2 (ADP RB13) |

The claims are paraphrased; the comments themselves stay in the local,
gitignored quotes file. Several of the original comments name the player by surname only (Warren, Spears,
Pierce, Walker, Diggs), which is the practical reason to keep surname matching.

### 1.4 Reddit design for 2027

- Stop: per-player prose notes (337 notes, 675k characters), `sentiment` and
  `market` claims, nomination tallies, weighting by source ladder, sorting by
  score.
- Add a gems log, `data/gems/gems_<season>.jsonl`, no usernames. One entry is
  one falsifiable sentence with: player, team, dates, permalink, source type,
  mechanism, market price at logging, what it disagrees with, a `check`
  (metric, threshold, week window, e.g. `snap_share>=0.70 wk1-4`), status and
  outcome. A small grader scores each check weekly against the usage file.
- Collection becomes two steps: a cheap prefilter over all comments of any
  score (attribution words, team subreddits, role vocabulary, cheap players),
  then an LLM read of the survivors that is allowed to return nothing. The
  table above is the starting set of labelled examples.
- Weekly path: quote gems, otherwise say "no gem found". Drop the
  top-five-by-score sampling.
- Deletable now: 16 old batch-pipeline files, 2,626 lines, imported by nothing
  else (`build_player_csv`, `cancel_batch_job`, `combine_analyses`,
  `fetch_corpus`, `get_batch_results`, `live_process`, `main`, `make_batches`,
  `match_players`, `process_ff_hound`, `run_full_analysis`,
  `show_batch_status`, `submit_batch`, `workflow`, `OpenAIQuery`,
  `pipeline_utils`).

## 2. Draft tool (uncommitted)

All offline suites pass (57 node tests; Python 14, 18, 6 and the ranks suite).
The end-to-end test was not run because it writes into the repo.
`test_findings_marks_pricing.py` was not in `npm run test:unit`, so CI never
ran it (the file was removed with the marks on 2026-11-30).

Bugs, most severe first:

1. A drafted player who is not on the board counts as your kicker
   (`app.js:2837`, `2851`), so the card stops forcing a kicker. Reproduced: the
   card recommends a running back at pick 182 and the draft ends with no
   kicker.
2. Preflight on 2027 draft morning reads the 2026 league and only warns.
   `--season` defaults to 2026 (`draft_preflight.py:440`), `draft_data.sh:20-21`
   forwards no args and swallows failure, and nothing compares the league's
   season to the bundle's.
3. Ask AI's cache key omits edited notes, roster names and the previous ranking
   (`app.js:1485`, `4558`), so an old answer can come back labelled "same draft
   state". The cache also survives "New draft" (`4268`).
4. Divergence checks only the last 12 picks (`app.js:3008`); a batch of more
   than 12 skips your turn.
5. "Your pick" for divergence comes from snake position in the pick log, not
   the ESPN roster (`3010`, `2885`); wrong on Sleeper.
6. The pre-pick check appears only on click. At pick 131 Najee Harris was not
   on the card, so the warning still arrives after the pick. Fade marks are
   display-only: a follow-the-card replay has the card take Godwin at pick 107.
7. Only 156 board rows have an FFC price for a 192-pick draft. Preflight P1
   fails today: 47 of 203 players priced inside pick 180 have no standard-board
   ADP.

Suspected, not tested: the "start a new draft?" prompt can fire mid-draft if
the extension misses picks (`494-495`); late ticker names are appended and swap
team attribution (`1784`); the pinned model id in `local_server.py` has not
been checked to run.

### The backtest does not support the shipped card

- No arm is "board order plus the shipped gates". Every card arm keeps the
  scoring terms, and the Python port has no "QB by round 6" deadline.
- Every card arm bans backup QBs and TEs outright, and every arm with that ban
  lost to board order. The ban was never tested alone.
- The TE gate is reversed in the port: `rules.py:396` bans a TE who is a value;
  `app.js:1016` holds back a TE who is a reach. The dead-zone result is about a
  different rule and is evidence for neither side.
- The simulator's "board order" baseline already delays backups and nudges
  toward empty slots (`simfl/strategies.py:41-63`).
- The result depends on the opponent model. Against sharper bots the sign
  flips: card minus board order +9.8 [−11.5, +31.5].
- Twelve seasons give intervals of about ±12 all-play×1000 (about 0.15 wins a
  season). Only 2014–19 is clean of tuning; the card lost all six.

What it establishes: the full scoring card did not beat this simulator's
baseline against these bots by more than about 12 points. What it does not:
that the shipped gates are neutral or help.

## 3. In-season engine (uncommitted)

Weekly tests: 250 pass, 1 fails by design (`test_imports`) until the new files
are committed. Weather: 22 pass.

- CI: `team_strength.py` alone does not fix the build. Commit it together with
  `game_recap.py`, `guards.py`, `lineup_lint.py`, `season_log.py` and
  `notify.py`. The failure-issue step needs Issues enabled on the repo.
  `weekly.yml` does not run `test_imports`; `test.yml` does.

Bugs, most severe first:

1. Waiver claims are logged as completed adds on submission
   (`mcp_server.py` ~2326–2337). A lost claim still counts toward churn.
2. The churn limit already blocks every non-hole add. Backfilled moves are all
   stored as "not filling a hole" (`season_log.py:333`, `197`): 18 against a
   budget of 10 (`guards.py:531`).
3. Midweek practice listings count as healthy (`guards.py:63`). A starter who
   missed Wednesday and Thursday practice passed lint on Thursday.
4. A failed lint run hides the "not linted" warning
   (`season_log.py:228-235`).
5. `start_sit` reports every player as "unranked" when the expert-ranking file
   is missing and picks alphabetically. The newest local file is week 8.
6. The `injured_multiweek` override accepts an old ESPN OUT tag
   (`guards.py:461`), against the club-reports rule.
7. `override="explicit"` clears every rule at once, including the "guard could
   not read its inputs" error, and nothing proves the user chose it.
8. No age check on the nfelo ratings file; the local one is from week 8.

The week 10 and week 6 "replay" is a frozen fixture; the source files are not
in the repo.

Timers: safe but not useful as written. No lint runs before Thanksgiving, Black
Friday, Saturday games, the Wednesday games or the six 09:30 international
games, and Sunday night players get no final check. There is no off-season
check. Install only after keying them to starters' kickoffs and adding a
regular-season check.

Privacy: no cookies, tokens, league ID or email in the new weekly files.
`testdata/guards_2026.json` has lineups and ESPN player IDs only (moved on
2026-11-30 to the gitignored `testdata/private/`; CI uses an invented season). The untracked
`data/draft_league.json` has `my_team_id` and `pick_order`. ntfy.sh alerts are
readable by anyone who guesses the topic.

## 4. What 2026 says about the findings

Marks shown on draft day (132 players, 180 marks, from commit 84bc6ab), graded
on ESPN standard points for weeks 1–11 against unmarked players at the same
position within ±12 picks of ADP:

| Group | n | Went the marked way | Median gap |
|---|---|---|---|
| Buys | 33 | 14 beat baseline (42%) | −8.0 |
| Fades | 36 | 15 fell short (42%) | +9.4 |
| Unmarked vs own neighbours | 57 | 49% | |

- Finding 16 (TD luck) fades: 5 of 15. Finding 17 fades: 3 of 10. Finding 18
  buys: 5 of 11. Finding 10 (WR age) fades: 6 of 10.
- 14 players carry both a buy and a fade.
- The working-tree `findings_marks_2026.csv` was regenerated on Nov 26 and
  flips finding 33 marks, so it is not a pre-season record.
- Finding 27 held: opponent implied total against D/ST points, within-week rank
  correlation .346 (158 team-weeks) against the finding's .304.
- Correction to the earlier post-mortem: Godwin cost about 6 points against
  his neighbours. Achane at pick 14, also fade-marked, was about 97 below his.

Contradictions inside the repo:

- TE in rounds 5–9. Finding 33's headline says never; its own table has rounds
  5 and 6 as the best arms; findings 11 and 36 disagree with it. The backtest
  is not evidence here because of the reversed port. The `guide_te_dead_zone`
  warning is still on in `data/draft_rules.json`.
- Finding 38 says prior TD luck and targets add nothing beyond price, yet
  findings 16 and 17 ship 88 marks and `conflict_fade_mark` cites finding 38.
- Findings 01, 14 and 20 rest on simulator v3, which the README calls not
  citable. The no-QB-before-round-4 gate rests on finding 14.
- Two files are numbered 37; the README table skips 37–39; finding 03's
  filename says the opposite of its title.
- AGENTS.md requires a weather check in every lineup answer, but the forecast
  archive holds 11 rows, all from week 8.
- The DJ Turner flag contradicts finding 26 (WR/CB matchups do not predict).

In-season process, from the backfilled season log:

- "Start the higher-ECR player" beat the actual lineups by 21 points net over
  the five weeks with a snapshot (2, 3, 4, 6, 8). Weeks 1, 5, 7 and 9–11 have
  no snapshot and cannot be graded.
- ECR beat the usage expected-points average on within-position rank
  correlation in 13 of 16 position-weeks.
- One week started two players on bye.
- All 27 transactions bypassed `propose_transaction`.
- The weekly bundle has been stuck at week 8. Subvertadown snapshots exist for
  weeks 3 and 8 only, club injury reports for weeks 2–3 only, and the firstdown
  cache is empty.

## 5. Agenda for 2027, ranked

Cheap and decision-changing first.

1. Commit the guard set and fix the seven guard bugs in section 3, so lint and
   the season log are live from week 1. Hours.
2. Save an ECR snapshot every week alongside the decision. Hours.
3. Fix the resolver bugs in section 1.1 (pool before registry, suffixes,
   all-caps nicknames, title rule). Hours.
4. Build the gems log and grader; retire prose notes and sentiment claims. One
   to two days.
5. Regrade after week 17: marks, backlog item B11, finding 15, finding 21.
   Half a day.
6. Fix the reversed TE port, then test what ships: board order plus all gates,
   and each gate alone (backup ban, no QB before round 4, QB by round 6). One
   day plus compute.
7. Which ADP source predicts this league's picks: score FFC, ESPN and Sleeper
   against the six real league drafts. The board and ESPN differ by more than
   36 picks on 28 players. One day.
8. Marks against price, out of sample: finding 38's protocol on 2018–25 with
   2026 held out. If null, drop buy/fade direction and keep the reason text.
   One day.
9. ECR against usage expected points against a blend for start/sit, baseline
   ECR. One day, needs the weekly snapshots from item 2.
10. Kickoff-keyed lint timers with a regular-season check; replay the 2026
    schedule and require zero games without a lint in the prior three hours.
11. Check the guard thresholds on all 12 teams' 2026 moves, and compare the 27
    moves with finding 22's holes-only policy. One day.
12. Relabel or rerun the simulator-v3 findings (01, 02, 14, 20). An hour to
    relabel; days of compute to rerun.

Also before the next draft: fix the kicker bug, the preflight season default
and the Ask AI cache key (section 2).

Stop doing:

- New per-player features or models meant to beat price. Five nulls so far:
  findings 25, 31 and 38, the September opportunity-feature study, the injury
  predictor; the Reddit draft notes make six.
- Tuning draft-card score terms; all are switched off.
- Weekly tools that nothing refreshes (firstdown, club reports, Subvertadown
  snapshots).
- Leaving finished work uncommitted. The guards did not exist live for the
  weeks they were meant to protect.
- The per-answer weather requirement until a full season of forecasts is
  archived.
