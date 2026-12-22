# engine/weekly — the in-season engine

Deterministic weekly data plus MCP tools for start/sit, waivers and
ESPN roster moves. Nothing here decides anything; it puts the numbers
in front of the agent (a Claude Code session with the `ff-weekly` and
`ff-reddit` servers) and the agent puts the question to you.

```
python build_week.py            # fetch + compute the current week -> data/weekly/
python ep_model.py fit          # refit the expected-points model (once a season)
python mcp_server.py            # the MCP server (Claude Code starts it from .mcp.json)
python -m unittest test_weekly  # no venv needed
```
Interpreter: `.venv-league-sim/bin/python` or `engine/league-sim/.venv/bin/python`
(both carry nflreadpy, polars, numpy and mcp); `engine/mcp_launch.sh weekly` picks
whichever exists.

From the repo root, run the full regression suite with the weekly environment:

```sh
PATH="$PWD/.venv-league-sim/bin:$PATH" npm test
```

This includes offline news/rankings failure cases and MCP stdio integration
tests, plus the browser end-to-end suite. Live feeds can have coverage gaps;
check their source manifests and warnings before using an empty result.

## What gets computed

| module | writes | what |
|---|---|---|
| `lines.py` | `data/weekly/lines_<season>.csv` | Vegas spread/total per team-week; with `ODDS_API_KEY`, The Odds API's median US line overlays the nflverse line for this week's games that have not started. D/ST + K ranks per findings 27/28. |
| `ep_model.py` | `model/ep_coefficients.json` | Opportunity score model: per-position OLS from play-by-play usage to fantasy points (finding 39). |
| `opportunity.py` | `data/weekly/opportunity_<season>*.csv` | Per player-week expected points, actual points, leak-free EWMA seeded from last season. |
| `injuries.py` | `data/weekly/injuries_<season>.csv`, `depth_<season>.csv` | NFL official injury report; latest depth chart. |
| `team_context.py` | `data/weekly/team_context_<season>.csv` | Per team-week EPA, success rate, PROE, CPOE, explosive/deep rates, sacks, plays — each with a percentile against 2021-2025 team-games and a rank within the week. Computed locally from play-by-play. `fit` rebuilds the committed baseline. |
| `club_reports.py` | `data/weekly/club_injuries_<season>_wkNN.csv` | Official practice grids from all 32 clubs, with RSS-discovered club injury-report articles as a fallback. Preserves each practice day and distinguishes pending reports from retrieval failures; also club transactions and depth charts. Mid-week updates without a rebuild. |
| `bluesky.py` | – | Curated news-wire accounts off the public AT Protocol app view (no key). `feed --match <names>` for the last N hours; `check` for which accounts are still alive. |
| `fantasypros.py` | `data/weekly/ecr_<season>_wkNN.csv` | Expert consensus ranks from the paid API, only with `FANTASYPROS_API_KEY`. |
| `fftiers.py` | the same `ecr_*.csv` | Keyless fallback: Boris Chen's public bucket, the same FantasyPros consensus **plus tiers**. Gitignored — third-party data, regenerated on demand. |
| `subvertadown.py` | `engine/weekly/cache/subvertadown_flex_<season>_wkNN.json` | Subvertadown's weekly RB/WR/TE ranks, depth slot and projected points: one model beside the FantasyPros consensus. **0.5 PPR, not our standard scoring** — compare ranks, not points. Members-only content for personal use, so cache only: never in `data/weekly/`, never committed or published. |
| `build_week.py` | `data/weekly/latest.json`, `week_<season>_wkNN.json` | The bundle `site/build_site.py` turns into the weekly page. |
| `expert_order.py` | – | Pure functions behind `my_roster`, `team_roster`, `lineup_recommendation`, `free_agents`, `waiver_recommendations`: allowed facts per player (expert rank/tier, Vegas line, past opportunity, roster %), the expert-order lineup (toss-ups, FLX board or UNDECIDED, NO ANSWER without a ranking) and the shortlist order. No projection reaches output or decides an order. |
| `advisor.py` | – | Kickoff slotting (`reslot_by_kickoff`, `timing_note`) and lineup move lists used by `expert_order.py`. Its old projection blend/optimiser/proposal functions remain only for their unit tests; no tool calls them. |
| `espn_league.py` | – | ESPN read (settings, rosters, free agents, matchup, draft) and write (lineup, add/drop, waiver claim). ESPN's projection field is read with the roster but dropped before any tool output (`mcp_server.evidence_attacher`). |
| `power_rankings.py` | – | Every league team ordered by record, then points for, with how many of its players sit inside this week's FantasyPros lines (QB12/RB24/WR24/TE12). No projection, no ESPN value. `python power_rankings.py [--week N] [--starters] [--json]`; also the `power_rankings` MCP tool. |

`.github/workflows/weekly.yml` runs `build_week.py` Tuesday 15:00 UTC
and Saturday 12:00 UTC and commits `data/weekly/`; Cloudflare Pages
redeploys foss.football from the push.

## Credentials

Copy `.env.example` to `engine/weekly/.env` (or put the same keys in
`engine/league-sim/.env`; both are read, both gitignored, so redo this on
each machine). The league is private, so
`ESPN_S2` + `ESPN_SWID` are needed for any roster tool; without them
only the public tools work. `ESPN_TEAM_ID` is optional (found from
your SWID). `FANTASYPROS_API_KEY` is optional: without it the consensus
ranks come from `fftiers.py` instead, which needs no credential. The key
buys start/sit grades and full-depth coverage; the keyless feed buys
tiers and stops at the startable players (QB 26, RB 40, WR 60, TE 24,
K/DST 20, FLX 20-95), so most of the waiver tail has no rank either way.
`ODDS_API_KEY` is optional too: without it the lines are nflverse's.

## The MCP tools (`ff-weekly`)

Public, from `data/weekly/`: `weekly_checklist`, `week_status`,
`refresh_week`, `vegas_lines`, `opportunity_scores`, `player_lookup`,
`injury_report`, `dst_rankings`, `kicker_rankings`,
`fantasypros_rankings`, `subvertadown_rankings`, `team_context`.

Live public evidence: `practice_report(team, week, season, player)`,
`player_news(names, week, season, hours)`. These use ignored local caches,
not committed weekly publication files. Both support `refresh=True` and
`cache_only=True` with explicit retrieval/coverage labels. `research_sources()`
returns [the source and cache map](../../docs/TEAM-QUESTIONS.md).
`week_status(week, season)` separates the current NFL week, decision week,
matching bundle and recorded usage weeks. Saved injury/DST/kicker reads also
accept week/season and reject a bundle from another week.

Your league (ESPN read): `league_settings`, `my_roster`,
`lineup_recommendation`, `free_agents`, `waiver_recommendations`,
`propose_transaction`, `power_rankings`, `team_roster(team_id, week)`.
The latter shows any team's current roster with the same allowed facts and the
lineup expert order would start (locks retained). No lineup writes or proposals
are made. None of these tools shows or sorts by a projection (owner's rule):
the facts are the FantasyPros expert rank/tier for the decision week, the Vegas
line and implied total, past opportunity (what past usage was worth; not a
forecast), roster % and its change, and ESPN tags labelled as tags.

ESPN write, gated: `execute_transaction(token, confirmed=True)` and
`apply_lineup(token, confirmed=True)`. The token comes from the
preview tool; `confirmed` is the agent's promise that you said yes.
Nothing is sent without both.

Weekly research follows [RESEARCH.md](RESEARCH.md), also returned by
`weekly_checklist()`: establish roster decisions, batch up to six players in
`research_brief`, verify original reports, and optionally read at most two
selected threads with `read_research_thread`. Discovery is cached and fetches
no comments. One targeted `search_reddit` or `latest_threads` call can fill a
specific gap. The tool output reports freshness, limits and missing coverage.

The existing `game_threads`, `game_thread_report` and `live_mentions` tools
remain for explicitly requested live-game analysis. Draft corpus sweeps are a
separate workflow. The GitHub workflow above builds weekly data; it does not
run this personalized research or deliver a report by itself.

## Ordering (expert_order.py)

One comparison, `expert_order.compare(a, b, boards)`, returns a-better,
b-better, toss-up or undecided; `start_sit`, `lineup_recommendation` and every
candidate order derive from it (the full table is in its docstring):

```
same position   better positional rank; same positional tier = toss-up;
                ranked beats unranked; neither ranked = undecided
across positions (FantasyPros FLX board, keyless copy covers ~ranks 20-95)
                both on the board: better FLX rank, same FLX tier = toss-up
                off the board, above his position's best board player
                  = above the board's top (beats every board player)
                off the board, below his position's worst board player (or not
                  ranked) = below the board's bottom (loses to every board player)
                off the board inside his position's range = between his
                  position's neighbours; any overlap with the other player = undecided
                two above / two below at different positions, or no usable FLX
                  board = undecided
slot choice     the unbeaten candidate takes the slot; an occupant nobody beats
                stays (toss-up / undecided never move him); a beaten occupant is
                always replaced, and an undecided slot with an unavailable
                occupant is filled ("filled, order undecided") -- never left empty
no usable ranking (missing / stale / future-dated / undated / other week's
                sidecar / no readable rank) = NO ANSWER for every slot: current
                lineup kept, NO moves, no token (lineup_lint has the fixes that need
                no ranking); a missing single board = NO ANSWER for its slots,
                named in the header
token           only after lineup_lint of the proposed lineup is not FAIL/ERROR;
                single use; 3 h; bound to the roster; never for a past week
shortlist       expert rank (ranked first), then past opportunity, then roster %
                and its change; no blended score
```
The 2026 season log is why: starting the higher expert rank beat the actual
lineups, and expert rank beat usage expected points on within-position rank in
13 of 16 position-weeks. The result is a draft: `lineup_lint` clears a lineup,
and `apply_lineup` lints the result itself.

## Offseason checklist (once a year, after the Super Bowl)

Every season default in this directory comes from `common.current_season()`
(the Sleeper state `week_status` reports); no code path defaults to a literal
year, and an offline run whose saved state is from last season stops with an
error rather than reusing it. The only hand-maintained season lists are the
model fit seasons. Until they are refit, any output scoring a season more
than one past the newest fit season says "fit through <year>".

1. `ep_model.py`: add the finished season to `FIT_SEASONS`, set `HOLDOUT` to
   it, then refit: `.venv-league-sim/bin/python engine/weekly/ep_model.py fit`
   (writes `model/ep_coefficients.json`).
2. `team_context.py`: add it to `BASELINE_SEASONS`, then
   `.venv-league-sim/bin/python engine/weekly/team_context.py fit`
   (writes `model/team_context_baseline.json`).
3. Text that names the baseline range ("2021-2025 team-games" in
   `start_sit.py`, `mcp_server.py` and `team_context.py` docstrings) describes
   the shipped baseline; update it with step 2.
4. Run the suite (`python -m unittest discover -s engine/weekly`): the
   September-of-next-season tests in `test_guard_fixes.py` (`NextSeason`)
   check that the defaults ask for the new season.
