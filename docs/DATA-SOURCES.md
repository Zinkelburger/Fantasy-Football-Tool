# External data sources

Every outside feed the draft pipeline depends on, with links, how to
refresh it, and how stale it is allowed to get. **If you are an AI agent
picking this repo up: check the "last fetched" dates below against today
and tell the user which feeds need re-downloading before a draft.**

Data itself lives in `data/juicebox/<year>/`, whose `SOURCES.json` records the
exact fetch date and each sheet's own self-reported update date.

---

## 1. JuiceBoxOne — "Abusing Fantasy Draft Rankings"

- **Link:** https://docs.google.com/spreadsheets/d/1HTixsrRtIIpnUafVkOIhET83vCFjKXSUGiG24-5jTHY/edit
- **Gives us:** per-platform draft ranks — ESPN, Sleeper, Yahoo, CBS,
  Fleaflicker, Sleeper Superflex — each in Standard / Half PPR / PPR, plus
  a 1-10 "Landmine" risk score (new in 2026) and FantasyPros ECR.
- **Used by:** `data/ranks/{std,0.5_ppr,ppr}_with_depth.csv` → the `ESPN_Rank`
  and `Sleeper_Rank` columns, which drive the draft tool's "is this player
  going earlier on my platform" comparison. Our family league is on ESPN, so
  the ESPN column is the one that matters.
- `engine/update_ranks.py` is the routine refresh: it rebuilds the main board
  from current FFC ADP for each scoring format, then fills ESPN/Sleeper
  comparison columns from their APIs. ESPN is overall ADP order, not a
  standard-only feed or draft-room order. JuiceBox's platform ranking is a
  separate measurement; downloading its sheet does not update the main board.
- **What only this sheet has:** the per-platform splits beyond ESPN/Sleeper
  (Yahoo, CBS, Fleaflicker, Superflex), the 1-10 Landmine risk score, and
  FantasyPros ECR. The live API has none of that.
- **Coverage:** ~197 players (top of the board only; deep bench is blank).
- **Last fetched: 2026-09-04.** Sheet self-reported update: 2026-09-04.

## 2. JuiceBoxOne — "JuiceSheets Draft Cheat Sheets"

- **Link:** https://docs.google.com/spreadsheets/d/199izMhbkOOjTsNmrK-D56dYnnViJBYFfBEtxK268h4Y/edit
- **Gives us:** projected season fantasy points (`Proj Std/Half/PPR`) plus
  ADP and a VALUE column. The **`Combined` tab** is the useful one: one row
  per player with team, bye, ESPN/Sleeper/Yahoo ranks and all three
  projections side by side.
- **Used by:** `engine/league-sim/analysis/compare_juicebox.py` — an outside
  projection to sanity-check our own model against. Not a model input;
  it is a second opinion.
- **Coverage:** 167 players (30 QB / 57 RB / 60 WR / 20 TE).
- **Last fetched: 2026-09-04.** Sheet self-reported update: 2026-09-04.

### Refreshing both sheets (optional comparison data)

Both are public, so no auth, no API key, no manual download:

```bash
python engine/fetch_juicebox.py --year 2026
```

It pulls every tab of both workbooks via Google's `/export?format=xlsx`
endpoint, writes them to `data/juicebox/2026/juicebox_*.csv`, and rewrites
`data/juicebox/2026/SOURCES.json` with the fetch date. Refresh the actual draft
boards independently from the repository root:

```bash
python3 engine/update_ranks.py
python3 webapp/build_data.py
```

**Staleness policy:** these sheets are edited through the preseason
(injuries, depth charts, holdouts). Anything older than ~1 week is
suspect during August; re-fetch the morning of a draft.

## 3. Current draft boards — Fantasy Football Calculator

- **Source:** https://fantasyfootballcalculator.com/adp/standard/12-team/all
- **Refresh:** `python3 engine/update_ranks.py`, then
  `python3 webapp/build_data.py` for the local dashboard or
  `python3 build_deploy.py` to assemble the full site.
- **Main board:** recent 12-team mock ADP, fetched independently for standard,
  half-PPR and PPR. Rank is overall order; the ADP column stores average pick.
  This is a market baseline, not expert rankings or ESPN-only drafting behavior.
- **Missing players:** retained for search/roster tracking with blank Rank/ADP;
  missing comparison values are cleared rather than inherited from old data.
- **Freshness:** `data/ranks/SOURCES.json` records fetch time, sample dates,
  scoring, team count, and draft count. The dashboard displays the sample date.
  Failed, incomplete, mismatched or >7-day-old FFC samples abort before writing
  boards. The existing GitHub workflow refreshes the boards and dashboard twice
  weekly; run the command again before drafting.
- **2026-09-06 refresh:** samples through September 5. Standard sample: 1,606
  mocks, August 29–September 5. Josh Jacobs ADP 54.1; RJ Harvey ADP 121.4.
- **Draft morning:** `engine/draft_data.sh` runs the whole chain in order
  (ranks → ESPN league settings → position rooms → bundle →
  `engine/draft_preflight.py`); `--offline` skips the rank fetch. Any failing
  step stops it with a non-zero exit (`--no-espn` skips the ESPN read on
  purpose). There is no marks step: Buy/Fade marks were removed from the
  product on 2026-11-30 (finding 42).
- **Season:** the bundle's `season` is the board's season (`SOURCES.json`
  `season`, else the year of `fetched_at`). Every season-named input is looked
  up from it, never from a year in code: `position_room_<season>*.csv`
  (written for that season by `analysis/position_room.py`),
  `roster_<season>.parquet`, `depth_<season>.csv`, last season's
  `opportunity_<season-1>.csv` and `data/gems/gems_<season>.jsonl`. A missing
  file falls back to the newest earlier season's with a warning, recorded in
  `checks.seasonFiles` (gems never fall back). `update_ranks.py` records the
  calendar year as the season and writes `adp_<season>.csv`; the preflight's
  current season is the calendar year of `--today`/now unless `--season`.
- **Price for every row** (`engine/draft_board.py`, shared by the bundle, the
  rooms and the preflight). First of: `board` (that format's FFC
  ADP) → `sleeper` (`Sleeper_ADP`, else the `Sleeper_Rank` order, QB/RB/WR/TE
  only) → `espn` (`ESPN_Rank`, overall) → `ffc_half`/`ffc_ppr`/`ffc_std`
  (another format's FFC ADP, nearest first) → `none`. Only `board` is the
  board rank; the rest are labelled fallbacks for the tail FFC's 15-round
  sample does not reach, never shown or sorted as the Rank column.
- **Team for every row:** the freshest dated claim among this format's FFC row
  (dated by `fetched_at`), another format's FFC row, `Team_Src`/`Team_Asof`
  from `update_ranks.py`, the note header's "as of" date and the weekly depth
  chart. An unranked row's old Team with no source is "carried" and loses to
  any dated claim (Najee Harris: carried LAC lost to the PPR feed's NYG).
  Claims dated after the board fetch + 7 days are ignored (`--team-asof`),
  so a late-season rebuild does not mix in-season teams into a preseason board.
  `update_ranks.py` now writes `Sleeper_ADP`, `Team_Src`, `Team_Asof` and
  refreshes an unranked row's team from another FFC format, then Sleeper.
- **Bundle contract** (`webapp/data/players-data.js`, schema `ff-data/2`;
  every older field unchanged). Per player: `price` (number or null),
  `priceSrc` (above), `priceFallback` (`priceSrc !== "board"`), `team`/`bye`
  (resolved), `teamSrc` (`ffc`, `ffc_std|half|ppr`, `sleeper`, `note`,
  `depth`, `carried`), `teamAsof` (date or null), `teamBoard` (the CSV's own
  Team, only when it lost), `teamConflict` (`[{src, team, asof}]`, only when
  sources disagree). Top level: `season` (above); `rankSources`
  (`SOURCES.json`); `notes` (always `{}`: the per-player prose notes were retired on
  2026-11-30, so no note text reaches the page or the Ask AI prompt),
  `notesRetired` (true), `notesSeason`, and counts only: `notesFiles`,
  `notesPrevSeason`, `notesUndated`;
  `gems` (`data/gems/gems_<season>.jsonl` as `{season, file, count, dropped,
  malformed, byName}`, or null when that file does not exist); `league`
  (`data/draft_league.json`, from ESPN via the preflight, or null); `rules`
  (`data/draft_rules.json`, or null); `positions` (`board`, `absent` with
  reasons: K and DST are not on the board); `checks` (`seasonFiles`
  fallbacks, team cutoff/changes/conflicts/carried, price chain);
  `manifest` (every input's sha256, size and content-derived as-of date,
  plus `boardSha256`); `build` (`contentHash` = sha256 of the bundle JSON
  without `build`; `generatedAt` = newest input date or `SOURCE_DATE_EPOCH`,
  never the wall clock). There are no `fmarks` fields: the marks were
  removed. Same inputs → identical bytes; `python3 webapp/build_data.py
  --check` verifies.
- **Preflight** (`engine/draft_preflight.py`; the full table and thresholds
  are in its docstring). Among others: S1 league season = bundle season =
  current season (FAIL otherwise); D1 the league's draft date is still ahead;
  F1/F6 board ADP fetched within 36 h before the draft / 48 h of now; P1/P2
  board-price coverage of the league's picks and some price for every likely
  pick; A1 Ask AI answers one tiny prompt through `local_server.py` (`--no-ai`
  skips it; the decision card needs no AI); R1 (`--recheck`, near draft time)
  the ESPN draft settings are unchanged since the morning.
- **Marks (research only):** `analysis/findings_marks.py` and
  `findings_marks_2026{,_half,_ppr}.csv` still exist for research and are
  not read by the bundle, the site or the preflight (finding 42). The marks
  shown on draft day 2026 are frozen in
  `research/season-review-2026/marks_draftday_2026-09-06.csv`.
- **Historical FantasyPros export:**
  `engine/reddit-scraper/FantasyPros_2026_Overall_ADP_Rankings.csv` was downloaded
  August 3 and remains input to the scraper pool. It is no longer the current
  draft-board source. The pool is maintained by `expand_pool.py` (appends
  every player on the current ESPN depth-chart snapshot who is not already
  in the pool; it only adds rows) and `refresh_pool.py` (corrects Team and
  Bye against Sleeper's live roster and reports players no longer on an
  active roster). Before writing, both check the would-be pool against the
  resolver's invariants (`resolve_names.pool_invariant_violations`: no two
  players share a full name; every full name, with and without suffix, and
  every nickname resolves to its own player; no `non_players.json` entry is
  a pool player; each curated first name belongs to exactly one player)
  and exit 2 without writing on any violation; `--dry-run` only reports.
  `build_player_csv.py` was deleted on 2026-11-30.

## 4. r/fantasyfootball corpus

- **Gives us:** gem candidates for the gems log (`data/gems/gems_<season>.jsonl`:
  one player's role stated as a checkable mechanism, graded later against
  usage data). The per-player prose notes in `data/notes/*.md` were retired on
  2026-11-30; the 2026 files remain as a record and are not shown anywhere.
- **Refresh:** `sweep_subreddit` from the MCP server (or `python -c "import mcp_server as S; print(S.sweep_subreddit(top=120, hot=120, new=250, days=30, min_comments=15))"` in `engine/reddit-scraper`), then find and log gems per the README there
  (needs Reddit API creds in `.env`; see `engine/reddit-scraper/README.md`).
- **Not committed** — Reddit's API terms don't allow republishing scraped
  comments, and this repo is public. The committed gems log carries a
  paraphrased claim, a permalink and a check; verbatim quotes stay in a
  gitignored local file.
- **Last swept: 2026-09-04** — 1,392 posts, 116,219 comments. r/fantasyfootball
  plus DynastyFF, fantasyfootballadvice, Fantasy_Football, and 20 team subreddits
  (team subs use `require_relevance`, which skipped ~120 off-topic posts each).
- **Catalogue:** `engine/reddit-scraper/sources.py` lists every subreddit the
  tools know (four fantasy rooms, r/nfl, r/NFL_Draft, all 32 team subs) and
  the shorthands: team codes, nicknames, and the groups `fantasy` / `news` /
  `teams` / `all`. `reddit_sources()` on the MCP server prints it. Names were
  verified against the live API 2026-09-14.

## 5. nflverse / Odds API (engine/league-sim only)

Historical stats, injuries, depth charts, contracts and betting lines used
by the simulation and projection work. See `engine/league-sim/findings/METHODS.md`.
The Odds API key lives in `.env`, never in the repo.

## 6. Live feeds — Sleeper and ESPN (the in-season app)

All of these are public and need no key, which is what makes live
tracking possible on a static site with no backend. Re-checked
2026-08-05 against real leagues.

- **Sleeper** — `https://api.sleeper.app/v1`, `access-control-allow-origin: *`.
  League, rosters, users, per-week matchups with live `players_points`,
  transactions. Look a user up by username, no auth at any step. An
  unknown username returns `null` with HTTP 200, not a 404.
  - `/players/nfl` is the id→name/pos/team map: **14.6 MB raw, 2.5 MB
    gzipped, ~2.6s**. `site/sleeper.js` filters it to ~4,260 relevant
    players (0.44 MB) and keeps that in localStorage for a day, which
    is the most often Sleeper wants it fetched.
  - `/projections/nfl/regular/{season}/{week}` answers with ~9,400
    player ids, **but only about 810 of them carry a points field** —
    the rest are deep-roster bodies with nothing but an ADP stub. Don't
    quote the 9,400 as coverage; it isn't. Bye-week teams get no
    projection at all (1–2 players against ~14 for a playing team).
- **ESPN scoreboard** — `https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard`,
  `access-control-allow-origin: *`. Gives `displayClock`, `period` and
  game state per team — the clock that drives the remaining-points
  model (finding 35). Takes `?week=N&seasontype=2&dates=YYYY`, which
  matters: without it you get whatever week ESPN thinks is current, so
  a Tuesday visit reads the wrong clock. It also returns
  `week.teamsOnBye` outright, which beats inferring byes from absence.
  Scores and clock only: its odds are not used ([ODDS-SOURCES.md](ODDS-SOURCES.md)).
- **ESPN fantasy leagues** — `https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{season}/segments/0/leagues/{id}`.
  - **Public leagues work from the browser with no auth at all.** ESPN
    echoes our Origin back, allows credentials, and allows
    `X-Fantasy-Filter` on preflight — so even the free-agent list
    (`view=kona_player_info`) is reachable. Rosters, settings,
    schedule, live scores and **ESPN's own weekly projections**
    (`statSourceId: 1`, `statSplitTypeId: 1`) all arrive in one call.
  - **Private leagues are not a CORS problem.** CORS passes fine. The
    blocker is that `espn_s2`/`SWID` are `.espn.com` cookies, so a
    request from our origin is third-party and the browser never
    attaches them. The browser extension holds host permission for
    espn.com, so it *can* make that request, and `site/espn.js` falls
    back to it on a 401 (see `chrome-extension/background.js`).
  - **Transactions are unreliable.** `view=mTransactions2` accepts the
    request and answers 200 with no `transactions` key at all on the
    leagues we could test. Valid `filterType` values are `WAIVER`,
    `FREEAGENT`, `ROSTER`, `TRADE_ACCEPT`, `DRAFT`; `TRADE` and
    `LINEUP` are rejected with a 400. Undocumented, so written down
    here. The Moves tab says so rather than rendering an empty list
    that reads like "no moves".
  - Useful id maps (`proTeamId`, `lineupSlotId`, `defaultPositionId`)
    live at the top of `site/espn.js`, checked against
    `site.api.espn.com/.../teams`.
- **ESPN fan / "which leagues am I in"** — `https://fan.api.espn.com/apis/v2/fans/{SWID}?useCookieAuth=true&…`.
  Keyed on the `SWID` cookie, so only the extension can call it —
  same third-party-cookie reason as private leagues above. Returns
  every league a SWID belongs to, which is what lets My league show
  your leagues instead of asking for an id.
  - **Undocumented and UNVERIFIED as of 2026-08-06** — written from
    the known response shape, not from a live call, because it needs a
    signed-in ESPN session. Leagues hang off `preferences[].metaData.entry`,
    with the league in `entry.groups[].groupId`/`groupName` and your
    team in `entry.entryId`/`entry.name`; football is `gameId: 1`.
    `fanLeagues()` in `chrome-extension/background.js` reads it loosely
    and returns nothing rather than something wrong.
  - Falls back to the `kona_v3_environment_season_ffl` cookie, which
    carries `{leagueId, seasonId, teamId}` for the last league you
    looked at and no names. Stable for years; the site fills the names
    in with one `view=mTeam` preview call.
  - Covered by the existing `https://*.espn.com/*` host permission —
    `fan.api.espn.com` matches it, so no new permission was needed.
- **Yahoo** needs OAuth and therefore a backend; not supported.

## 7. fftiers — FantasyPros expert consensus, clustered into tiers

- **Link:** `https://s3-us-west-1.amazonaws.com/fftiers/out/weekly-<POS>[-HALF|-PPR].csv`
  — Boris Chen's public bucket (https://github.com/borisachen/fftiers), the
  data behind borischen.co and fantasyfootballtiers.com. That site itself is
  static PNGs and has no data layer; this is the source it renders.
- **Gives us:** per position, `Rank, Player.Name, Matchup, Best.Rank,
  Worst.Rank, Avg.Rank, Std.Dev, Tier` — the same FantasyPros ECR
  `engine/weekly/fantasypros.py` wants an API key for, **plus the tier**,
  with no key. QB/K/DST are one file each; RB/WR/TE/FLX split by scoring
  format (`-HALF`, `-PPR`, or no suffix for standard).
- **Used by:** `engine/weekly/fftiers.py` → `data/weekly/ecr_<season>_wkNN.csv`
  (same columns as the API path, plus `tier` and `source`) → `my_roster`,
  `lineup_recommendation`, `waiver_recommendations`, `fantasypros_rankings`.
  `build_week.py` calls the paid API first and falls back to this.
- **Refresh:** `python3 engine/weekly/fftiers.py` (or any `refresh_week()`).
  Seconds, no credential.
- **Not committed** — third-party rankings and this repo is public, so we
  read them and don't republish them. Gitignored; regenerate on demand.
- **How to read a tier:** a rank gap inside a tier is expert disagreement,
  a tier boundary is a real ordering. High `Std.Dev` is the cue that the
  player is worth researching rather than sorting.
- **Coverage is shallow on purpose:** QB 26, RB 40, WR 60, TE 24, K 20,
  D/ST 20, FLX ranks 20–95. Startable players, not the waiver tail — on a
  real ESPN roster check this matched 15/16 players but only 34 of 283 free
  agents. Don't read a missing rank as a negative opinion.
- **No team column** (except D/ST, where the team is the player) and **no
  `start_sit_grade`**; both are API-only. D/ST rows are rewritten from
  "Philadelphia Eagles" to ESPN's "Eagles D/ST" and carry `PHI`, so the
  roster join lands on either.
- **No week number in the filenames.** There is one live copy per position,
  rewritten in place, so a fetch cannot be aimed at a past or future week.
  `fftiers.off_week()` checks every ranking against the week's schedule and
  the build refuses a mismatch. Before the byes start, every team plays every
  week, so only the D/ST rows — the only ones naming both sides — actually
  prove the week; that is 20 of 32 teams checked exactly.
  Both the CLI and build require the current regular-season week and a
  schedule; missing D/ST matchups prevent writing an unverified snapshot.
  Per-position fetch failures are reported in stderr and the source manifest.
- **No ROS or draft tiers** in the bucket; weekly only. Ten naming variants
  probed 2026-09-17, all 403. Bucket listing is 403 too, so the filename
  convention is the index.
- **Unofficial, no terms, no SLA.** A failure is logged and skipped, never
  fatal; the engine treats consensus as absent exactly as it did before.
- **Verified live 2026-09-17:** all 15 files 200, updated that morning
  13:00 UTC, 266 rows written for week 2.

## 7b. Subvertadown — weekly FLEX rankings (personal use only)

- **Link:** `https://subvertadown.com/weekly/flex` — server-rendered HTML,
  readable without a login as of 2026-09-24. Robots.txt allows `/weekly/`.
- **Gives us:** the week's top ~150 RB/WR/TE with a FLEX rank, a position
  rank, the team depth slot (`BAL-1`), home/away + opponent, and projected
  points.
- **Scoring: 0.5 PPR. Our league is standard.** Ranks transfer; points run
  high, most for pass-catching backs, slot receivers and tight ends. Compare
  ranks, and read his points only against his other points.
- **Terms:** the page is marked members-only content for the personal use of
  Subvertadown members, with no copying or sharing. So the parsed rows live in
  `engine/weekly/cache/` (gitignored), never `data/weekly/` (committed, public,
  feeds the website). Never publish or quote the table.
- **Used by:** `engine/weekly/subvertadown.py` →
  `cache/subvertadown_flex_<season>_wkNN.json` → the `subvertadown_rankings`
  MCP tool. Not part of `build_week.py` or any projection.
- **Refresh:** on demand, cached six hours; `python3 engine/weekly/subvertadown.py`
  or `subvertadown_rankings(refresh=True)`. A failed refetch shows the old copy
  marked stale.
- **Week check:** the page names its week in the heading and every row names
  both teams, so `fetch()` refuses a page whose week or matchups disagree with
  the schedule. A layout change parses to zero rows and fails loudly.
- **Not listed = outside his top ~150**, e.g. Stefon Diggs in 2026 Week 3.

## 7c. First Down Studio — Vegas player-prop projections (saved pages only)

- **Link:** `https://www.firstdown.studio/rankings/rb` (also `/wr`, `/te`,
  `/flex`, `/k`). A Next.js page; every one embeds the same weekly snapshot of
  all positions as JSON in its `self.__next_f` script chunks.
- **Gives us:** about 200 QB/RB/WR/TE/K rows (201 in 2026 Week 3) with points
  in **standard**, half and full PPR, plus the underlying prop lines: rush
  attempts and yards, receptions, receiving yards, anytime-TD expectation,
  passing yards/TDs/INTs and kicking points. `projected_fields` names the
  stats with no sportsbook prop, which First Down filled with its own
  estimate; about half the rows are fully market-based. A player with no
  props is absent. In Week 3 that included Zay Flowers, who missed practice.
- **Terms: no scrapers.** The terms of service prohibit "automated tools,
  scrapers, or bots without our written permission" and reproducing their
  content. Robots.txt allows the page, but the terms are stricter. So
  **nothing in this repo fetches it**: the user saves the page from a browser
  (Ctrl+S) into `engine/weekly/cache/firstdown/` or `~/Downloads`, and the
  parsed rows stay in the gitignored cache, never `data/weekly/`.
- **Used by:** `engine/weekly/firstdown.py` →
  `cache/firstdown_<season>_wkNN.json` → the `firstdown_rankings` MCP tool.
  Not part of `build_week.py` or any projection.
- **Refresh:** the snapshot changes rarely. The Week 3 snapshot was generated
  Thursday 16:57 ET. The tool flags a snapshot generated before the latest
  checkpoint (Thursday 12:00 ET, Sunday 09:00 ET) and asks for a fresh save.
  Every call rescans the save folders and keeps the newest snapshot for the
  current week.
- **Week check:** season/week come from the snapshot, and every row names
  both teams, so a save whose week or matchups disagree with the schedule is
  refused.

## 8. PFR snap counts (via nflverse)

- **Link:** `nflreadpy.load_snap_counts([season])` —
  https://nflreadr.nflverse.com/reference/load_snap_counts.html
- **Gives us:** offensive snaps and snap share per player-game, from
  Pro-Football-Reference. Joined on the same gsis↔pfr crosswalk the
  advanced rushing feed uses; team abbreviations and `game_id` match the
  play-by-play exactly (checked 2026-09-17).
- **Used by:** `engine/weekly/advanced_usage.py` → `snaps_off`,
  `snap_share`, `snap_status` in `data/weekly/advanced_usage_<season>_weekly.csv`
  → `player_lookup`.
- **Why it matters:** it separates "earned targets on a full workload" from
  "earned targets in a package". Deebo Samuel's seven Week 1 targets came on
  27 of 65 snaps; the target count alone does not say that.
- **`snap_share` is not route share.** Snaps say a player was on the field.
  Routes run, route share and targets per route run are PFF/FTN charting we
  do not have and cannot get free — `load_participation` stops at 2025,
  NGS receiving and PFR advanced receiving carry no route columns (all
  checked 2026-09-17). `target_share` is the free stand-in.
- **Coverage:** 308 of 309 skill player-weeks in 2026 Week 1. A player PFR
  has no row for stays null, never zero.

## 9. Team context — computed locally, not fetched

Not an external feed: `engine/weekly/team_context.py` derives it from the
nflverse play-by-play in section 10, and it is listed here because it is
what several paid advanced-stats products sell.

- **Gives us:** per team-week PROE, CPOE, EPA and success rate per dropback
  and per designed rush, 1st-down success, explosive pass/rush rates, deep
  (20+ air yard) attempt rate, air yards per attempt, sack rate and play
  volume. Each carries a percentile against all 2,718 team-games from
  2021-2025 and a rank within its own week, plus `<metric>_n`, its own
  non-null count, so weeks pool as an exact weighted mean.
- **Baseline:** `engine/weekly/model/team_context_baseline.json` (committed,
  20K, 101 breakpoints per metric). Rebuild once a season with
  `python engine/weekly/team_context.py fit`, which needs 2021-2025
  play-by-play in the gitignored cache.
- **Used by:** `build_week.py` → `data/weekly/team_context_<season>.csv` →
  the `team_context` MCP tool. **Never an input to the expected-points
  model**; it is descriptive matchup context, and finding 26 measured team
  environment as real but small next to a player's own usage.
- **Validated 2026-09-17** against a published 4for4 column (Stephen
  Hoopes, Week 2 previews) that quotes the same metrics: PROE ranks matched
  exactly for PHI 24th, TEN 2nd, PIT 1st, CLE 30th; PROE values to the
  decimal for ATL −17.1%, MIA −2.7%, BUF +3.7%; percentiles within a few
  points (CHI 95th/88th vs his 95th/87th, BUF 96th exact). Where we differ
  it is his play filter, which is not published. The point of writing this
  down: an outside column can now be checked against our own numbers
  instead of believed.
- **One game is one game.** Early-season percentiles describe what
  happened; they do not forecast. The MCP tool takes `last=N` to pool the
  N most recent completed weeks and defaults to the latest completed week,
  not the week being decided.

## 10. nflverse play-by-play (in-game model)

- **Link:** `https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_<year>.parquet`
- **Gives us:** every play with `game_seconds_remaining`, fantasy
  attribution (passer/rusher/receiver), `spread_line`, `total_line`.
- **Used by:** `engine/league-sim/analysis/ingame_model.py` (QB/RB/WR/TE)
  and `analysis/kdst_sigma.py` (K, and the D/ST full-game sigma) →
  finding 35 → `data/market/ingame_params.json` → `site/data/ingame.json`.
- **Not committed** — ~20 MB/season, gitignored by `**/data/pbp/`.
  Refresh with `python engine/league-sim/analysis/ingame_model.py --fetch`,
  then `python engine/league-sim/analysis/kdst_sigma.py`. The ignore
  rule is unanchored deliberately: a run from the wrong directory once
  left a second 98 MB copy at a nested path that the old pinned rule
  didn't cover.
- **Last fetched: 2026-08-05** (2021–2025).
- **Staleness:** refit once the 2026 season is a few weeks old; the
  clock curve is stable year to year, the sigma table less so.

## 11. Preseason win totals (backtest history only)

- **Links:** https://github.com/greerreNFL/nfl-win-total-data (2003–2022,
  no longer updated) and https://www.sportsoddshistory.com/nfl-win/
  (2023–2025, scraped 2026-08-05).
- **Gives us:** each team's August Vegas win-total line —
  `engine/league-sim/data/market/win_totals_sos.csv` and
  `win_totals_2023_2025.csv`.
- **Used by:** `engine/league-sim/analysis/good_offense_tiebreak.py`
  (finding 30: the market's team number is real but already in ADP).
- **Staleness:** static history; nothing to refresh until the 2026
  season ends (then add the 2026 row for future backtests).

---

## How our model and JuiceBoxOne's projections compare

Checked 2026-08-03 via `engine/league-sim/analysis/compare_juicebox.py`, against
`engine/league-sim/data/market/model_board_2026.csv` (the standard-scoring
board; `_half.csv` and `_ppr.csv` sit alongside it):

| position | n | rank correlation |
|---|---|---|
| all matched | 155 | **0.911** |
| RB | 51 | 0.898 |
| WR | 56 | 0.823 |
| TE | 19 | 0.768 |
| QB | 29 | 0.656 |

Two independently-built projections agreeing at rho 0.91 is a decent sanity
check on both — **no reason to rerun or retune our model on this evidence.**
QB is the weakest agreement, which is consistent with our own finding that
QB is the position where usage-based features add least.

The disagreements are where any edge would be. We are materially higher on
Malik Nabers, Courtland Sutton, Marvin Harrison Jr., Baker Mayfield and
J.K. Dobbins; JuiceBoxOne is materially higher on A.J. Brown, Jayden
Daniels, Terry McLaurin, Jaylen Waddle and Bhayshul Tuten. Neither list is
validated against 2026 outcomes yet — that is what the accuracy harness in
`SITE_PLAN.md` (gap 5) is for.

## In-season weekly feeds (engine/weekly, from 2026-09-10)

| feed | endpoint | auth | refreshed |
|---|---|---|---|
| NFL state (season/week) | `https://api.sleeper.app/v1/state/nfl` | none | every build |
| Play-by-play, weekly player stats, schedules (with lookahead lines), injuries, depth charts, player id crosswalk | nflverse via `nflreadpy` | none | Tue + Sat (GitHub Actions) and on `refresh_week()` |
| Live lines (median of US books) | `https://api.the-odds-api.com/v4/sports/americanfootball_nfl/odds` | `ODDS_API_KEY` (optional; without it the nflverse lines stand) | every build and lines question, cached 3 h; 2 credits a call. ESPN odds are not used: [ODDS-SOURCES.md](ODDS-SOURCES.md) |
| ESPN league: rosters, free agents, projections, matchups | `lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/<y>/segments/0/leagues/<id>` | `espn_s2` + `SWID` cookies (private league) | on each tool call |
| ESPN league writes: lineup, add/drop, waiver claims | `lm-api-writes.fantasy.espn.com/.../transactions/` | cookies; gated behind a previewed token + user confirmation | only when asked |
| FantasyPros ECR (weekly) | `https://api.fantasypros.com/public/v2/json/nfl/<y>/consensus-rankings` | `FANTASYPROS_API_KEY` (optional) | every build when keyed |
| Reddit weekly research | Reddit API via PRAW; `research_brief` then selected `read_research_thread` | `CLIENT_ID`/`CLIENT_SECRET` in engine/reddit-scraper/.env | discovery cached 15 min; detail 5 min; shared hourly retrieval limits; [runbook](../engine/weekly/RESEARCH.md) |

Not used: ffverse `ep_weekly_<season>` (no 2026 file as of 2026-09-10; our
own model in finding 39 agrees with it at r = .95–.98 on 2025).

## Advanced weekly usage context (2026-09-16)

`engine/weekly/advanced_usage.py --season 2026 --refresh` exports opportunities,
target share, air/red-zone/end-zone usage, FTN catchability/drops and PFR
rushing yards before contact. Run with `.venv-league-sim/bin/python`.
Omit `--refresh` for strictly cache-only operation. The regular weekly build
also refreshes optional FTN/PFR data after expected points, reusing the same
PBP/player-stat cache. The additional fields do not change the scoring model.

- [FTN charting via nflverse](https://nflreadr.nflverse.com/reference/load_ftn_charting.html):
  free public subset, no key; FTN Data via nflverse attribution, CC-BY-SA 4.0.
  Join on game/play IDs. Preserve unknown and partially charted totals as null.
- [PFR advanced rushing via nflverse](https://nflreadr.nflverse.com/reference/load_pfr_advstats.html):
  no key; use weekly rather than season summary. Join through PFR/GSIS IDs and
  game/team; carry mismatches suppress contact-yard totals.
- Outputs: `data/weekly/advanced_usage_<year>_weekly.csv` and `.sources.json`,
  with source hashes, cache timestamps and coverage. Target share divides by
  all identified team targets. Provider-specific labels are not interchangeable.
- Verified Week 1 coverage: 16 games for FTN, 15 for PFR rushing. Missing Monday
  contact yards remain blank. Recheck after source updates and Thursday stat
  corrections; do not overwrite an already published expected-points edition.

See the [screenshot comparison and improvement plan](../research/opportunity-score/ADVANCED-STATS-2026-09-16.md).
The follow-up [temporal model evaluation](../research/opportunity-score/ADVANCED-MODEL-REVIEW-2026-09-16.md)
found no reliable next-week improvement; the website displays the fields as context.
