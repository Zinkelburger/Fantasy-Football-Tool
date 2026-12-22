# Reddit: reports first, then gems, never summaries

## Start here: `player_reports`

```bash
PY=.venv-league-sim/bin/python
.venv-reddit-scraper/bin/python engine/reddit-scraper/reports.py "Jordyn Tyson" "Tucker Kraft"   # live, last 7 days (MCP: player_reports)
$PY engine/reddit-scraper/reports.py --draft 180                     # draft morning, from the saved corpus
```

`reports.py` reads thread titles and keeps the ones that report a fact: out,
hurt, holdout, back, moved, a named reporter on his job, or (June to the opener)
a named reporter describing a camp play. Each becomes one short line in our own
words with its date and source. No comments, opinions, questions, highlights,
votes or model.

What each kind was worth over six summers, 2021-2026, is in
`research/reddit-summer/README.md`. In short: said to miss games, and hurt for
three weeks and still open, fell short of price; camp plays finished a little
above; praise, promised usage, "committee" and new contracts told nothing. So
`--draft` prints, in this order: cannot play; hurt 21 days or more and still
open; what was said of the job, with a line about one back shown under the other
backs of his team; healthy and seen making plays in camp; everybody else.

The rules find about half of the injury reports and a quarter of the job reports
a careful reader finds, and are right three times in four (`research/reddit-summer/rules_score.py`). No line does not mean
no news, and a line is a pointer: check the club.

`--draft` reads this season's posts only and warns when June is missing. Fill the
summer first, at any time before the draft; it reaches back to June 1:

```bash
.venv-reddit-scraper/bin/python engine/reddit-scraper/backfill.py --seasons <S>   # ~50 min; again on draft morning
```

It ends with `done`, or with `NOT COMPLETE, run it again` when a search failed or time ran out; a second run
makes only the missing searches. It saves posts, not comments: for those, `fetch_thread` on the threads that matter.
It searches every drafted player in his team's subreddit, r/fantasyfootball and
r/nfl, and nine camp words in all 32 team subreddits. `sweep_many` sees only what
is on a front page that day: in 2026 it began on August 10 and never opened ten teams.

## Gems

Most Reddit comments are noise. Once in a while one is a gem: a player's role
stated as a mechanism (boundary receiver in two-WR sets, top of the depth
chart, a snap threshold, a limp), disagreeing with the price or the room, and
checkable against the weekly usage file. This directory finds those, logs
each one as a falsifiable check, grades the checks, and otherwise says
"no gem found". It does not summarise the room and never ranks by upvotes.

Why: the 2026 season review (`../../docs/SEASON-REVIEW-2026-11-29.md` §1.2–1.4)
found 99 of 150 random comments off-topic and none a gem; 12 of 13 traced gems
sat outside their thread's top five by score (median score 3); and the prose
notes found gems and argued them away. The claims → notes pipeline that did
that is retired (see the end of this file).

Scraped Reddit text stays local (`corpus/`, gitignored; see `API-TOS.md`).
Nothing verbatim from Reddit is committed: the gems log carries our own
one-sentence claim, the mechanism, the permalink and comment id, the check and
the status, with `quote: null`; the quote itself lives in the gitignored
`corpus/gem_quotes_<season>.jsonl` (see "Quotes stay local" below). Test
fixtures use invented wording, and `test_gems.NoRedditText` checks that on
this machine.

## Weekly research: start here

Follow [the weekly runbook](../weekly/RESEARCH.md) §3 (`weekly_checklist()`).

1. `research_brief(players=["Full Name", ...], focus="weekly", days=3)`: one
   cached title/body search of r/fantasyfootball + r/nfl for up to six
   players, zero comment fetches. Returns the thread shortlist (selection
   reasons, `filtered_titles`, `ambiguous_titles`, coverage gaps, budget) and
   the gem section:
   - `gems`: the literal `no gem found`, or how many candidates to read;
   - `gem_candidates`: title/body passages and saved comments about these
     players that passed the prefilter, each with a `draft_check`;
   - `logged_gems`: gems already logged for these players, with status.
2. Read each candidate whole. Quote a gem as claim, quote, check and status;
   otherwise say "no gem found". Log a real one with `log_gem`.
3. At most two `read_research_thread(id)` reads for a specific unresolved
   question. One request pulls the post and up to 200 comments oldest first;
   the tool returns only the comments the prefilter keeps (named player +
   role mechanism), never the top-voted ones, and stores no scores.
4. One targeted follow-up (`search_reddit` by surname or nickname,
   `latest_threads` for one team subreddit) if a question remains.

Discovery and thread reads are cached in `corpus/research.sqlite3` (15 and 5
minutes, retained 30 days for `cache_only=True` and
`cached_research_threads`) under a shared hourly budget (`research.py`).
Failures are reported as gaps, never as "no news".

## The gems log

`data/gems/gems_<season>.jsonl`, one JSON object per line, validated by
`gems.validate()` on every write (`log_gem`, `gems.append`, the grader). Every
reader-modifier takes one lock (a file in `corpus/.locks`) and writes through a
temp file renamed into place, so concurrent `log_gem` calls and a running
grader cannot lose or duplicate entries. A duplicate id never bricks the file:
an exact repeat collapses, a conflicting one is moved to
`gems_<season>.conflicts.jsonl` with a warning. Fields, exactly:

| field | meaning |
|---|---|
| `id` | `g<season>-<comment or post id>-<player slug>` (`gems.make_id`) |
| `season`, `player`, `team`, `position` | must match the file's season; team is a pool code (`KC`, `JAC`) |
| `logged_at`, `source_date` | ISO timestamp / date; posted on or before logged |
| `permalink`, `comment_id` | stored without a query (`?context=3` is stripped); comment id null for the post itself |
| `source_type` | `beat`, `coach`, `team_sub_fan`, `analyst`, `commenter`, `data` |
| `primary_url` | the linked original report, or null; on X and its mobile hosts, embed fixers and mirrors (`gems.X_DOMAINS`: twitter.com, m.twitter.com, fxtwitter, vxtwitter, fixupx, xcancel, nitter, t.co…), Bluesky and Threads only a post URL is accepted, after parsing the host (case, port and trailing dot ignored; user info refused). A host counts as a social site only when it is that domain or a subdomain of it, so `x.com.evil.com` is an ordinary article host |
| `claim` | one falsifiable sentence in our own words |
| `mechanism` | why it should come true |
| `quote` | **null in the committed file** (see below) |
| `market_at_log` | `{adp_rank | roster_pct, source[, note]}`; source names the file and its date |
| `against` | `market`, `room` or `both` |
| `check` | `{metric, op, threshold, weeks: [first, last]}` |
| `status`, `graded_at`, `outcome` | `open` until the grader sets `right`, `wrong`, `void` or `ungradable`; the outcome ends with the data it was graded on |
| `used_in_decision` | true or false |

**Quotes stay local.** `docs/DATA-SOURCES.md` says scraped Reddit text is not
committed, so the committed log carries `quote: null`; the verbatim quote
(under 200 characters) goes to `corpus/gem_quotes_<season>.jsonl`, which is
gitignored, keyed by gem id. `player_gems` and `research_brief` merge it back
when the file is present. The field stays in the schema so the draft site
does not break. This is a default the owner can reverse: set
`gems.COMMIT_QUOTES = True` and new quotes are written to the committed file.

The validator rejects: unknown or missing fields; any field named like a
username and any value containing `u/name` (any case), `reddit.com/user/name`,
`reddit.com/u/name` or `@handle`; a claim that is not exactly one declarative
sentence (no inner `.` `!` `?` `;` or ellipsis, no question); a quote of 200+
characters; a check that does not parse, names an unknown metric, has a
non-finite or negative threshold, or cannot fail (`tgt>=0`); shares outside
0–1; a market price without a source; dates out of order; a season that does
not match the file; a status lifecycle out of order; an id that does not
match the permalink. Text checks parse too: `snap_share>=0.70 wk1-4`.

Check metrics (`gems.metric_help()`):

- per-game means from `data/weekly/advanced_usage_<season>_weekly.csv`:
  `snap_share`, `target_share`, `tgt`, `rush_att`, `receptions`, `touches`,
  `opportunities`, `rushing_yards`, `receiving_yards`, `tgt_rz`, `air_yds`;
  and from `opportunity_<season>_weekly.csv`: `pts_std`, `pts_half`, `pts_ppr`;
- `position_touch_share`, `position_rush_share`: his share of his team's
  touches / carries at his position;
- `games` (games played) and `missed_games` (absences for any reason, the
  metric for an injury claim);
- `room_rank_<metric>` (rank at his position on his team) and
  `team_rank_<metric>` (rank among all his team's skill players), 1 = most.

### Grading (`grade_gems.py`)

```bash
.venv-league-sim/bin/python engine/reddit-scraper/grade_gems.py --season 2026 --report
.venv-league-sim/bin/python engine/reddit-scraper/grade_gems.py --season 2026 --verify
```

A week counts for a team only when `data/weekly/lines_<season>.csv` marks
that team's game final **and** the usage file holds that team-week, so a
Saturday build that has Thursday's game settles nothing for anyone else. A
gem is settled only when every week of its window is final (or a bye) for
the player's team that week. The team is read per week from evidence (his
usage row or injury report that week, else the latest earlier one), so a
traded player is ranked with the team he was on, and weeks before he joined a
team are never credited to it. Names match through the resolver's key
(`Tre' Harris` = `Tre Harris`, suffixes ignored); a player in neither the
usage file nor the pool is an error, never a verdict. A week he missed while
listed Out/Doubtful, or Questionable and then absent, is an injured week, and
silence after an Out (the usual sign of IR) stays injured until he plays
again. Per-game means use the games he played that have a figure for that
metric. A blank cell, snap data marked `unavailable` (181 rows in 2026, 171 of
them in week 12), or a missing points row is missing data for that metric that
week, never a zero: the week is left out and named in the outcome. A week with
no row is left out too, because a healthy scratch and a player the file does
not track look the same; a row with real zeros counts. `games` and
`missed_games` count weeks, and a verdict is given only when it is the same
whichever way the weeks without a row went. A gem is void when injured weeks
are more than half its games (exactly half is graded), except `missed_games`.
A gem is `ungradable`, never a miss, when the window is final but the file
cannot settle it: no figure in any healthy week (113 pool skill players in
2026 have no usage row at all), no evidence of his team, or a game count that
depends on the unreadable weeks. Ranks compare per-game means with teammates
who played at least half the weeks used, and a week is used only when he and
every teammate in the group with a row that week have a figure: a teammate
whose figure is blank or unavailable would otherwise vanish from the
comparison and promote him, so that week is dropped and named, and the rank is
`ungradable` if no week remains. A position share is likewise missing for a
week when any teammate at his position lacks the figure. Cells reading `nan`,
`inf`, blanks and whitespace are missing data, never numbers.

**Void versus right for an absence.** `games` measures how often a *healthy*
player was used, so injured weeks are taken out of its window first; when
injury takes out more than half the window there is nothing left to test, and
the gem is void. An injury claim is written as `missed_games`, which counts
absences for any reason and is never void. The seed's Eli Stowers gem shows
the difference: the claim was that coaches would leave a healthy player
inactive (`games<=2 wk1-4`); he was listed Out with a hamstring in week 1 and
absent without a report through week 4, so the healthy-scratch mechanism was
never tested. He did miss the games, but not for the claimed reason, so the
gem stays void rather than right.

Each verdict ends with `[data: usage generated <time>; schedule final through
week N]`. `--verify` regrades every settled gem in memory and lists any whose
status the current data would change; it writes nothing and exits 1 if there
is one. A normal run is idempotent, prints one summary line last, and exits 0,
or 2 on an error (missing usage or schedule, unknown player), so it can run
unattended after the weekly build.

The 2026 seed is the 14 gems the review found by hindsight (§1.3), each with
a check written from its quote: 13 right, 1 void (Eli Stowers was listed Out
with a hamstring in week 1 and absent with no report through week 4, so
"gameday inactive" cannot be read). Because they were chosen after the fact,
they show what a gem looks like and give no hit rate.

Prices come from the gem's season only (`gems.price_source`): first
`FantasyPros_<season>_Overall_ADP_Rankings.csv` here, then the draft board
(`data/ranks/0.5_ppr_with_depth.csv`) when `data/ranks/SOURCES.json` says it
was fetched for that season. With neither, `log_gem` is rejected (in season,
pass `roster_pct`); another year's prices are never used.

## Finding gems: prefilter, then a reading step

`gems.keep(text, subreddit, index, parent=, title=, is_title=)` is the cheap
prefilter. It reads comments of any score. Names come from the resolver
(`gems.NameIndex` wraps `resolve_names.scan`): full names, curated first names
such as "Puka" or "Bijan", nicknames such as "JT", unique surnames; a shared
surname ("Warren") counts with every candidate; a pronoun reply takes the
names of its parent comment, then the thread title (read with the title
rule). A text passes when it names a pool player and:

- uses a role concept: alignment (slot, boundary, X/Z, motion, 11 personnel),
  depth chart (first-team, starting job, pecking order, 1A/1B), workload role
  (three-down, bell cow, committee, timeshare, short-yardage, goal-line,
  change of pace), target role (#1 target, alpha, "the WR2"), a usage number
  ("55% of the snaps", "6-7 targets weekly"), a usage measure (snap count,
  route participation, target share), or availability (limp, IR, PUP,
  practice status, inactive, suspended); or
- has two weak role words (targets, snaps, starter, behind, workload…) plus
  attribution, a team voice ("they trust"), a team subreddit or a cheap player
  (ADP pick 100+); or
- projects a role change voiced by the team or attributed, about a cheap player.

The rules were rebuilt from general vocabulary on 2026-11-30 after an
independent check found the first version partly lifted phrases from the 14
gem quotes. Measured on the saved corpus (`measure_prefilter.py`, numbers in
`prefilter_measurement.json`, labels in `prefilter_precision_labels.json`):

| measure | result |
|---|---|
| leave-one-phrase-out recall on the 14 (drop every phrase only that gem uses) | 10 of 14 |
| leave-one-concept-out recall | 14 of 14 (coarse; seven concepts) |
| comments the September distillers cited for a `role`/`injury` claim that survive (independent of these rules) | 775 of 2,096 (37%) |
| same for `sentiment`/`market`-only claims (contrast) | 166 of 1,613 (10%) |
| precision: random survivors hand-labelled gem-like, n = 150 | 47 (31%) |
| volume | 9,282 of 151,400 comments (6.1%), 399 of 6,539 post passages |

Read those plainly: the best independent estimate of recall is about a third
of mechanism statements, and about a third of survivors are gem-like in form
(the label did not judge whether each disagrees with the price or the room,
so true gems are fewer). The verifier's own mechanism wording survives at 96%,
but that list informed the rebuilt rules, so it is no longer an independent
test. **The prefilter will miss gems.** When a specific question matters,
read the whole thread (`thread_digest`, `read_research_thread`) rather than
trusting the filter.

Survivors go to a reading step (`gems.READING_BRIEF`, `docs/AGENT_BRIEF.md`)
whose normal answer is nothing.

Tools for the draft-season corpus (no Reddit call): `gem_candidates(thread_id=…)`
or `gem_candidates(player=…)` lists survivors with draft checks, no scores;
`thread_digest(id)` reads a whole thread oldest first and marks survivors
`[candidate]`; `player_threads`, `player_dossier` (newest first) and
`corpus_stats` find what is there. `log_gem` and `player_gems` write and read
the log; `log_gem` refuses a name that is not exactly one pool player, and a
gem whose season is not the season the pool was built for (it would carry
last season's team). Every tool's `gems` field is one verdict over everything
it returns: "no gem found" only when there are neither candidates nor logged
gems.

## The draft corpus

`sweep_subreddit` / `sweep_many` / `fetch_thread` pull whole threads (comment
order `old`, not `top`) into `corpus/posts.jsonl` and `corpus/comments.jsonl`,
deduped by id. Reddit search never indexes comment bodies, which is why whole
threads are pulled. `reddit_sources()` (`sources.py`) lists the fantasy rooms,
news subs and all 32 team subreddits and the shorthands every `subreddits`
argument accepts. Team subreddits are worth sweeping: one of the 14 gems came
from r/KansasCityChiefs and another from a self-identified Panthers fan.

## Name resolution

**Name rules for names given to the tools** (`mcp_server._canon_name`,
`_search_forms`, `_brief_terms`, `_brief_match`). Sources write one player
several ways: ESPN "Ollie Gordon II", the FantasyPros pool "Ollie Gordon",
nflverse "Josh Palmer" for the pool's "Joshua Palmer", people "AJ Brown" or
"Jaxon Smith Njigba".

1. *Same player*: names match when their letters match once a trailing
   Jr./Sr./II–V is dropped, ignoring case, spaces and punctuation. Never a
   guess: two candidates, or a suffix naming another generation ("Marvin
   Harrison Sr."), is refused.
2. *Search*: every full name is sent without its suffix (the phrase "Ollie
   Gordon" also finds "Ollie Gordon II"), as written, without periods and
   apostrophes, with a hyphen as a space, and with initials dotted ("CJ"
   also as "C.J.").
3. *Match*: a title naming the player in any of those forms counts; a
   possessive is his name ("Jim Cook's"); a suffix written after the name
   must fit him.
4. *Short first names*: a fixed table (`_FIRST_NAME_GROUPS`: Joshua/Josh,
   Andrew/Drew, Irvin/Irv, Michael/Mike…). Either form looks up, is searched
   and matches; the lookup uses it only when no player has the name as
   written.
5. *Misspelled first names, in text*: "Emmanuel Wilson" is Emanuel Wilson:
   one letter added, dropped, changed or swapped in a first name of five
   letters or more, the first letter and the surname exact, two capitalized
   words side by side, and nobody else's name (rule 6).
6. *Other NFL players*: a full name in `wordlist/nfl_names.txt.gz` (nflverse's
   players table, less the pool) is that player, so "Jake Andrews" is not Mark
   Andrews. The pool always wins. In titles "sharp", "lock" and "ford" need
   the player's full name, and "downs" in lower case is a word.
7. *Tests* (`test_real_names.py`): names as the ESPN depth chart, nflverse,
   the official injury reports and the FantasyPros rankings write them,
   identified by ID, never by name; every pool player in every typed form
   inside realistic titles; every full name in the local Reddit corpus; and
   each real miss as a regression. A source that writes names a new way
   fails there, naming every miss, instead of silently in a search. The
   corpus and ranking checks skip, saying why, where those local files are
   absent (CI).

Before these rules (2026-12-01), 22 ESPN names (Ollie Gordon II, Kenneth
Walker III, Marvin Harrison Jr....) silently fell back to a literal suffixed
search that missed a medical-tent post naming "Ollie Gordon".

`resolve_names.py` maps text to pool players (`combined_with_depth.csv`).
Its rules, tests (`test_resolve_names.py`) and registries
(`non_players.json`, `alias_overrides.json`) are documented in the module
itself. `resolve_text(text)` shows how a string resolves; `roster_context`
looks players up; `report_non_player` records a coach or reporter the
resolver mistook for a player (refused when the name would shadow a pool
player, by `resolve_names.non_player_conflict`). The gem prefilter and the
gem tools use the same resolver through `gems.NameIndex`: shared surnames
stay ambiguous and are settled by the reader.

Known guesses: `alias_overrides.json` defaults a bare "Allen" to Josh Allen.
It is labelled `default`, and the tools report it as uncertain.

**The pool and where it came from.** `build_pool.py --season <S>` builds
`combined_with_depth.csv` from that season's FantasyPros overall-ADP export
(`FantasyPros_<S>_Overall_ADP_Rankings.csv`) and records its provenance in
`combined_with_depth.meta.json` (season, source file and its sha256, build
time, rows). `expand_pool.py` adds the depth-chart players the export lacks;
`refresh_pool.py` corrects teams from live rosters; both refuse a pool whose
recorded season is not the current one. `R.pool_status()` compares the
recorded season with the current one (`data/ranks/SOURCES.json`). When they
differ, every ff-reddit tool whose answer depends on the pool (names, teams,
the prefilter's cheap-player test) starts its output with a POOL WARNING
naming the pool's season and the rebuild command, and `log_gem` refuses a
price at logging unless `roster_pct` is given.

**Word list.** English-word checks (sentence-start capitals, the title rule,
fuzzy matching) use the copy vendored in `wordlist/english_words.txt.gz`
(source and licence in `wordlist/SOURCE.txt`), loaded by
`resolve_names.load_dict_words`, so every machine resolves names the same
way. The system dictionary is never read.

**Other NFL players' names.** `make_nfl_names.py` writes
`wordlist/nfl_names.txt.gz` and `nfl_names.meta.json` (pool season, source and
its sha256, build time). `refresh_pool.py` runs it last. When its season is not
the pool's, `R.pool_status()` and the POOL WARNING say so.

**August checklist for a new season**, in order:

1. Download the season's FantasyPros overall-ADP export into this directory as
   `FantasyPros_<S>_Overall_ADP_Rankings.csv`.
2. `build_pool.py --season <S>`.
3. `expand_pool.py` (depth-chart players).
4. `refresh_pool.py` (live teams, then `make_nfl_names.py`).
5. The invariant tests: `../../.venv-league-sim/bin/python -m unittest test_resolve_names`
   (then `test_gems test_research test_real_names`).
6. `backfill.py --seasons <S>` for every post since June 1, and again on draft
   morning. Then `reports.py --draft 180`.

Until step 2 runs, the tools carry the POOL WARNING above.

## In-season: the official game threads

- `game_threads(days=10)` lists r/fantasyfootball's official game threads
  tagged SUN-AM / SUN-PM / SNF / MNF / TNF (falls back to the public Atom feed
  without credentials).
- `game_thread_report(id)` fetches or refreshes a thread and prints a STATUS
  section (every comment naming a player next to an injury / return /
  benching word, oldest first) and then each player's mention count and
  newest comments. Nothing is sorted or filtered by score.
- `live_mentions(players)`: the subreddit's newest ~1000 comments filtered to
  your players, newest first.

Defenses are never matched by these tools: a D/ST is named like its team.

## Setup

```bash
engine/mcp_launch.sh setup reddit   # builds or resumes the venv from requirements.txt
cp engine/reddit-scraper/docs/example-.env engine/reddit-scraper/.env   # then fill in
```

`.env` (gitignored, per machine) needs `CLIENT_ID` / `CLIENT_SECRET` (a Reddit
script app) and `USER_AGENT`. `.mcp.json` starts the server through
`engine/mcp_launch.sh reddit`. Tests, offline:

```bash
cd engine/reddit-scraper
../../.venv-league-sim/bin/python -m unittest test_gems test_research test_resolve_names test_real_names
GEMS_CORPUS_TEST=1 ../../.venv-league-sim/bin/python -m unittest test_gems   # + corpus re-measure, ~2 min
```

## Files

| file | role |
|---|---|
| `mcp_server.py` | the ff-reddit MCP server |
| `gems.py` | gem schema, validator, storage, name index, prefilter, draft checks, reading brief |
| `grade_gems.py` | grader and season report |
| `measure_prefilter.py`, `prefilter_measurement.json`, `prefilter_precision_labels.json` | prefilter recall, precision and volume on the corpus |
| `research.py` | cached, budgeted weekly discovery and thread reads |
| `sources.py` | subreddit catalogue |
| `resolve_names.py`, `FootballPlayer.py`, `non_players.json`, `alias_overrides.json` | name resolution |
| `RedditQuery.py` | PRAW client from `.env` |
| `build_pool.py`, `refresh_pool.py`, `expand_pool.py`, `combined_with_depth.csv`, `combined_with_depth.meta.json`, `FantasyPros_<season>_Overall_ADP_Rankings.csv` | player pool, its provenance, and ADP |
| `wordlist/` | vendored English word list used by the resolver |
| `test_gems.py`, `test_research.py`, `test_resolve_names.py`, `test_real_names.py` | offline tests |

## Retired on 2026-11-30

Removed because they worked against finding gems or were dead code:

- typed claim extraction and its queue: `distill_thread`, `submit_claims`,
  `player_claims`, `claims_stats`, `next_threads`, `thread_shortlist`,
  `release_thread`, `claims.py` (the `sentiment` and `market` claim types and
  the basis ladder used as a weighting rule went with it);
- prose notes: `write_note`, `note_queue`, `docs/NOTE_BRIEF.md`,
  `docs/FULL-PASS.md` and dossier writing;
- score-based reading: `read_research_thread`'s top-five comments,
  `thread_digest`'s pruning of score-0 leaves and its nomination tallies,
  `game_thread_report`'s highest-scored comments;
- LLM adjudication (`adjudicate.py`, `next_batch`, `submit_verdicts`,
  `adjudication_stats`) and nickname mining (`nickname_candidates`,
  `add_nickname`);
- the 2025 batch pipeline (17 files including `main_scrape_reddit_api.py` and
  `OpenAIQuery.py`); there is no OpenAI dependency any more.

The local files they left in `corpus/` were deleted on 2026-12-21, except
`claims.jsonl`: `measure_prefilter.py` and `research/reddit-backtest/` read it.
