# Fantasy Football Draft Assistant

A draft tool with a note on each player, so you know who you're drafting
even if you don't know the players. Super useful for people like me who
play fantasy football but don't have a clue who anyone is :)

Website: [FOSS Football](https://fantasy-football-tool.pages.dev/)
· [Open the draft tool](https://fantasy-football-tool.pages.dev/webapp/)

The Cloudflare Pages address works independently of the custom domains.
For draft-day use with Claude Code, run `python3 webapp/local_server.py`
and open [the local dashboard](http://localhost:8765/).

![gui image](gui.png)

## Repo map

| path | what it is |
|---|---|
| `webapp/` | the draft tool — static web app, deployed to draftassistant.football |
| `site/` | foss.football — weekly rankings, 2026 board, research posts |
| `chrome-extension/` | tracks your live draft and syncs picks into the tool ([Chrome store](https://chromewebstore.google.com/detail/draft-assistant-player-ex/neakbjfmpdmpnibgjeljflnmionbjidi)) |
| `engine/` | everything that produces the numbers (see below) |
| `data/weekly/` | in-season bundle: Vegas lines, opportunity scores, D/ST + K ranks, injury report (rebuilt Tue + Sat by `.github/workflows/weekly.yml`) |
| `data/` | shared data: `ranks/` board CSVs, `gems/` graded Reddit gems, `notes/` the retired 2026 per-player summaries (a record, not shown), `juicebox/` external rankings |
| `research/` | one-off studies: kicker/DST/injury prediction, opportunity scores, the reddit-notes backtest |
| `archive/` | superseded code — the original Go desktop tool, the 2024 Python tool, season snapshots |
| `docs/` | `DATA-SOURCES.md` (external feeds + staleness) and `SITE_PLAN.md` (the six products) |
| `build_deploy.py` | rebuilds webapp + site data bundles and assembles `public/` for Cloudflare Pages |

Inside `engine/`:

| path | what it is |
|---|---|
| `engine/league-sim/` | the stats engine: season + weekly models, league simulator, the numbered findings (index in `findings/README.md`) |
| `engine/reddit-scraper/` | finds and logs Reddit gems (one player's role stated as a checkable mechanism, graded later against usage data in `data/gems/`); in-season `research_brief` / `read_research_thread` for bounded weekly research; separate live-game tools |
| `engine/weekly/` | the in-season engine: opportunity scores (finding 39), lines, injuries, and the `ff-weekly` MCP server for start/sit, waivers and ESPN roster moves (see its README) |
| `engine/youtube/` | `ff-youtube` MCP server: YouTube channel uploads, search and transcripts, e.g. a sports-medicine doctor's injury breakdowns (see its README) |
| `engine/update_ranks.py` | refreshes all scoring-format boards from FFC plus ESPN/Sleeper comparisons (twice weekly via GitHub Actions) |
| `engine/fetch_juicebox.py` | pulls the JuiceBoxOne ranking sheets into `data/juicebox/<year>/` |

`docs/DATA-SOURCES.md` tracks every external data feed and when it was
last fetched — check it before a draft.

`build_deploy.py` and `public/` are pinned to the repo root: the
Cloudflare Pages project sets `python3 build_deploy.py` as its build
command and `public` as its output directory, and those settings live in
the Pages dashboard rather than in this repo. Moving either one breaks
the deploy.

## Weekly research

Start with `ff-weekly.weekly_checklist()`, which returns the
[weekly decision runbook](engine/weekly/RESEARCH.md). It connects current roster
decisions to focused, cached Reddit discovery and verified original reporting.
The scheduled GitHub build refreshes weekly data; personalized research and
report delivery require an agent run.

## Reddit gems

Per-player prose notes were retired on 2026-11-30. The scripts in
`engine/reddit-scraper/` now find and log gems (one player's role stated as a
checkable mechanism) in `data/gems/gems_<season>.jsonl`; see that README for
the August checklist. `webapp/build_data.py` bundles the current season's gems
(claim, date and link, never quotes). The 2026 files in `data/notes/` remain as
a record and are not shown.

## Me vouching for it

In 2024, I came in 2nd in my family league, knowing literally nothing
about football. **13-1** record, just had injuries in the final.

My team was players who were popular on Reddit, and almost all ended up
hitting. It's probably just luck! But it was extremely successful.

12 Team League, pick 6:

- R1: CeeDee Lamb
- R2: Derrick Henry
- R3: Josh Allen
- R4: Josh Jacobs
- R5: Amari Cooper
- R6: Tee Higgins
- R7: Terry McLaurin
- R8: Dalton Kincaid
- R9: Zach Moss
- R10: Chuba Hubbard
- R11: Romeo Doubs
- R12: Adonai Mitchell
- R13: Ray Davis
- R14: Jaylen Wright
- R15: Bears D/ST
- R16: Younghoe Koo

## Defense and Kickers

I exclude defense and kickers from the draft board because
[Subvertadown](https://subvertadown.com/) has excellent rankings to stream
those (and all kickers are pretty much the same). That said, league-sim
findings 27/28 built our own D/ST and kicker weekly models — they power
the weekly view on foss.football.
