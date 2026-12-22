# Fantasy Football Tool

- Preserve unrelated working-tree changes. Never print or publish ESPN cookies
  or API keys. Use `.venv-league-sim/bin/python` for weekly Python commands.
- If an `ff-*` MCP server fails to connect, run `engine/mcp_launch.sh setup
  <name>` (builds or resumes its venv from requirements.txt, errors on stderr),
  then have the user reconnect it with `/mcp`. Don't work around it by hand.
- For questions about the team, injuries, matchups, waivers or lineups, read
  `engine/weekly/RESEARCH.md` (also `ff-weekly.weekly_checklist()`). Follow only
  the relevant task path. `docs/TEAM-QUESTIONS.md` (`research_sources()`) maps
  questions to tools and explains local caches/refresh. Live data establish current
  facts; old chats and memory are context, not current roster/status evidence.
- "Start A or B?" questions start with `ff-weekly.start_sit(players=...)`: quote
  its `answer`, then run its `next_calls`. Never name a player, team, line or
  stat that did not come from a tool output in this session; memory of rosters
  and depth charts is out of date by definition.
- Verify season, decision week, scoring and actual league availability. Pass
  the decision week explicitly; Monday pickup planning usually means next week.
- Recommendations do not authorize ESPN writes. Use the existing exact
  proposal/token and confirmation workflow when the user requests a move.
- Current injury status comes from official club reports, not old ESPN tags.
  Start injury questions with `ff-weekly.injury_check(names)` and quote its summary.
  `docs/NEWS-SOURCES.md` covers practice days, source timing, Bluesky and rankings.
  There is no usable chance-to-play model; `research/injury_predictor/` is abandoned.
- Keep numerical projections separate from narrative judgment. Do not turn a
  point gap into a win probability or an opportunity gap into points a player is due.
- Preserve kickoff flexibility in every final lineup, including after a manual
  starter change: `docs/LINEUP-SLOTTING.md`. Surface timing-only moves.
- Reddit is reachable only through `ff-reddit` MCP, including pasted permalinks.
  Never use web/curl/wget, mirrors or `.json` endpoints to bypass it. Start with
  `player_reports` (reported facts, short lines) and repeat its lines as they
  are. Beyond those, report only gems (one player's role as a checkable mechanism, against the price or
  the room): quote them from `research_brief`/`gem_candidates`/`player_gems`,
  otherwise say "no gem found". Never rank or pick comments by upvotes. The
  prefilter misses gems; read the whole thread when a specific question matters.
- Weather uses `ff-weather.weather(place)` / `game_weather(week)` and the saved
  stadium mapping; it is context only, not a ranking adjustment. For start/sit,
  lineup, D/ST and K answers, check the user's open-air games and quote any
  flag with its history footer (finding 26). No flag means no weather note.
- Defense recommendations follow finding 27: lowest opponent implied total,
  never ESPN fantasy projections for ranking or ties. See `docs/DEFENSE-PUBLISHING.md`.
- Never use the August preseason implied totals (`implied_<season>.csv`) once the
  season has a posted line: they are out of date. Weeks without a line use the
  in-season forecast (`engine/weekly/team_strength.py`: this season's posted
  lines + nfelo's current ratings), labelled as a forecast, not a line.
- For defense publication/site updates, read `.cursor/rules/defense-publication.mdc`
  and `docs/DEFENSE-PUBLISHING.md`. For expected-points publication, read
  `docs/EXPECTED-POINTS-PUBLISHING.md`. Public destination: andrewbernal.com in
  `../Andrew-Bernal-Website`; this repo owns the engine. Use saved market inputs,
  preserve prior edition bytes/routes, and publish new dated editions.
- Grade the full pregame list; a good outcome alone does not validate a model.
- Final lineups go through `ff-weekly.lineup_lint(week)` (FAIL must be fixed,
  UNVERIFIED is not a pass; a Thursday-only PASS covers Thursday's game only);
  `apply_lineup` lints the result itself and refuses on FAIL. Add/drops go
  through `propose_transaction`. A needs-override verdict is overridden per
  rule (for example `override='G1_PRODUCER:role_lost'`), only on the user's say
  for each named rule; "could not read inputs" can never be overridden. Tokens
  are bound to the roster they were computed on. See `engine/weekly/RESEARCH.md`
  §4 and `engine/weekly/schedule/README.md`.
- The draft tool shows no Buy/Fade marks (owner decision, 2026-11-30; evidence in
  finding 42). Its card is board order plus the lineup gates that passed the
  preregistered backtest (`research/draft_card_backtest/VERDICT.md`); do not
  add a draft rule or warning without that kind of test. Warnings state a fact
  and its source, never a verdict.
- Nothing may read one season's file for another season: derive the season
  (`data/ranks/SOURCES.json` for the draft side, `common.current_season()` for
  the weekly side) and fail or warn loudly when that season's input is missing.
