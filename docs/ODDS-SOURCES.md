# Odds sources: what we may use, and what it costs

Terms and prices read 2026-12-21. "Not stated" means the page did not say, not
that it is allowed. Prices are US dollars a month.

| Source | Game lines | Weekly player props | Preseason season-long props | History | Cost | Store? | Publish derived numbers? | Verdict |
|---|---|---|---|---|---|---|---|---|
| [The Odds API](https://the-odds-api.com/) | yes | yes, per game | no: its only NFL future is the [Super Bowl winner](https://the-odds-api.com/sports-odds-data/sports-apis.html) | lines from 2020-06-06, props from 2023-05-03, paid plans only | free 500 credits; $30 for 20,000; $59 for 100,000 | yes, "indefinitely" | yes; no reselling or redistributing the feed ([terms](https://the-odds-api.com/terms-and-conditions.html)) | **use** |
| [nflverse data](https://github.com/nflverse/nflverse-data) | closing only | no | no | 1999 on | free | yes, CC-BY-4.0 | yes, with credit | **use** |
| [nfelo files](https://github.com/greerreNFL/nfelo/blob/main/LICENSE) | opening and closing spread; opening total from 2024 | no | no | 2009 on | free | ratings: may be analyzed and republished; the line columns belong to others | aggregates only | **use for private tests**; do not run its code |
| ESPN scoreboard (one book) | yes | not used | no | no | free | [Disney terms](https://disneytermsofuse.com/english/) 2.B(x) bar access by "a robot, spider, script, or other automated means" and building datasets | personal, noncommercial license | **no longer used** for odds (owner decision, 2026-12-21): not allowed as written |
| [SportsDataIO](https://sportsdata.io/historical-odds) | yes | yes | archive lists futures and player futures; which stats is not stated | props and futures from 2020 | quote from sales; the trial's data is scrambled | not stated | "No content may be... republished" without consent | **ask for a quote** only for preseason props |
| [SportsGameOdds](https://sportsgameodds.com/pricing) | yes | yes | not stated | $299 plan and up | free 2,500 objects; $99; $299 | not stated | not stated | no: dearer, terms unread |
| OddsJam / OpticOdds | yes | yes | said to include futures | yes | sales quote only | site refused our reader | unknown | no |
| [Polymarket](https://polymarket.com/tos) | some | few | not checked | on chain | free | terms bar data-mining tools; US residents may not trade there | restricted | no |
| Kalshi | - | - | - | - | - | no | no | no: [KALSHI.md](KALSHI.md) |
| firstdown.studio | - | yes | no | no | free pages | only pages saved by hand | no | as now: read by hand |
| Published articles and open datasets | - | - | scattered picks, no full board found | - | - | typically all rights reserved | - | not enough: see `research/odds-backtests/PREREGISTRATION-PROPS.md` |

## Cheapest routes

**Weekly props in season: $0.** Six markets cover standard scoring. One credit per
market per game: 96 for a 16-game week, about 415 a month for one pull a week, plus
2 per spreads-and-totals refresh. One team's game costs 6. The site says the free
plan has "all betting markets" but does not name props, so make the first pull one game.

**One-off history: $59, one month, then cancel.** History costs 10 credits per market
per game per snapshot.

| Pull | Credits |
|---|---|
| Six prop markets, one snapshot per game, one season (272 games) | 16,320 |
| The same for 2023-2026 | 65,280 |
| Tuesday spreads and totals, 18 weeks, 2020-2026 | 2,520 |
| Both | 67,800 of 100,000 |

The $30 plan covers one season. That pull would test weekly props against our usage
scores and expert ranks, and replace the partial Tuesday lines before 2024 with real
ones. It would **not** answer whether preseason props beat ADP.

## What is built

- `engine/weekly/lines.py`: spreads and totals. The Odds API median of US books when
  `ODDS_API_KEY` is set (2 credits a call, cached 3 hours), else the nflverse lines.
- `engine/weekly/odds_props.py`: the loader. A plain run prints the cost and makes no
  request. Spending needs `ODDS_PROPS_ENABLED=1`, `--fetch`, a cost under
  `--max-credits` (100), room in the monthly props budget (400,
  `ODDS_PROPS_MONTHLY_CREDITS`) and 60 credits left over for game lines. An
  unreadable credit ledger stops it. Raw replies
  stay in the gitignored cache.
- `engine/weekly/prop_points.py`: prices to standard, half and full PPR points. A stat
  nobody priced is listed and no total is given. The number is the market's, never
  mixed with a projection.

Not yet checked against real prices: the converter has only seen made-up quotes, and
its 15% margin on one-sided touchdown prices is an assumption. Rows that use it say so.

First Down's page builds the same kind of number. It adds two things ours does not:
kicking points, and its own estimates where no prop exists. Our opportunity scores
(finding 39) price past usage; props price this week's role, injuries and opponent.
