# site/ — the static site

Static SPA in the same visual family as `webapp/` (same palette,
same position colors). No build tooling, no dependencies — plain
HTML/CSS/JS over prebuilt JSON.

## Run

```bash
# from the repo root (so the draft-tool iframe can reach ../webapp/)
python3 -m http.server 8080
# -> http://localhost:8080/site/
```

## Views

- **Home** — hero + section cards + the honesty-policy strip.
- **Weekly** (`#/weekly`) — D/ST and K streaming boards, generated
  from current lines (findings 27/28 logic). Skill-position tabs go
  live in September when the weekly model has current-season form.
- **Board** (`#/board`) — the draft season's kicker and D/ST boards
  (findings 27/28 over the full schedule, `preseason.json`). The
  projection board that used to live here was retired 2026-08-05.
- **Research** (`#/blog`) — all numbered findings rendered as posts,
  newest first, with confidence pills.
- **Draft Tool** (`#/draft`) — full-screen mode: hides the site
  chrome and iframes `../webapp/index.html`, floating ✕ to exit.

## Deploy — foss.football on Cloudflare Pages

`python3 build_deploy.py` (repo root) assembles the whole thing into
`public/`: this site at `/`, the draft tool at `/webapp/`, plus
`_headers`/`_redirects`/`robots.txt`. Two ways to ship it:

- **Git integration (recommended)** — Cloudflare dashboard → Workers &
  Pages → Create → Pages → connect this repo. Build command
  `python3 build_deploy.py`, output directory `public`. Every push to
  main redeploys; the `refresh-ranks` GitHub Action's twice-weekly data
  commits redeploy too.
- **Direct upload** — `python3 build_deploy.py && npx wrangler pages
  deploy public --project-name foss-football`.

Then add the custom domain (`foss.football` + `www`) under the project's
Custom domains tab; the `_redirects` file already folds `www` into the
apex. The Chrome extension manifest lists `https://foss.football` as a
bridge origin (with `all_frames: true` so pick sync works inside the
Draft Tool iframe) — reload the unpacked extension after pulling.

## Refresh data

```bash
python3 engine/update_ranks.py  # (repo root) pull current ESPN/Sleeper/FFC
                                # ranks into data/ranks/*.csv + ADP snapshot
python3 site/build_site.py      # rebuild this site's JSON from tracked files
```

Reads (all tracked in-repo), for the draft season S = the board's
season in `data/ranks/SOURCES.json` (never a year in the code; a
missing season file falls back to the newest earlier one with a
WARNING): `engine/league-sim/data/market/implied_<S>.csv` (full-season
implied points, scored and allowed — feeds the draft-day K/D/ST
boards), `games.csv` (season S's roofs for dome counts, and week-1
lines if the weekly bundle is missing), `data/weekly/latest.json` (the
weekly page, season and all), `site/posts/NN-*.md` plus
`engine/league-sim/findings/NN-*.md` (each post's full write-up),
`site/plan.md`, `site/cheatsheet.md` and `site/copy.md` (where
`{{season}}`/`{{last_season}}` stand in for years). Re-run after a model
refresh or a new finding. No Buy/Fade marks anywhere (finding 42). The
build fails on a `#/blog/` link to a post that does not exist.
Tests: `python3 -m unittest discover -s site -p 'test_*.py'`.

**Keeping posts and pages in line with the findings.** Every post, and
`plan.md`, `cheatsheet.md` and `copy.md`, is hashed together with every
finding it cites into `site/post_sync.json`. After any change to a post,
a page or a finding it cites, the build lists it as out of sync until
someone reads it beside those findings, fixes it, and runs
`python3 site/build_site.py --mark-synced <stem | page:plan.md>`. That
command is a human assertion; the tool cannot check that the words
agree, only that nothing changed since someone said they did.
`python3 site/build_site.py --numbers` lists figures in citing sentences
that don't appear in the cited finding (a reading list with false
alarms, never a failure). `--strict` fails on anything out of sync and on a season that disagrees
with the draft tool's bundle or fell back to an earlier year.
`build_deploy.py` uses it when run by hand; Cloudflare Pages builds
(`CF_PAGES=1`) and `build_deploy.py --no-strict` don't, and print one
line saying so, and the weekly workflow builds without it, so neither a
finding edit nor the spring season rollover can stop an automatic
deploy. CI still fails on an out-of-sync post or page
(`test_no_synced_post_is_behind_its_finding`, in `npm test`).

A finding without a post prints a warning unless it is in
`UNPUBLISHED` in `build_site.py`. A renamed finding needs its post
renamed and every link updated; add the old slug to `MOVED_POSTS` in
`app.js` so shared links still land.

Note: nflverse `spread_line` is the HOME margin (positive = home
favored) — opposite sign convention from The Odds API handicap. This
has bitten twice; see `build_weekly()`.
