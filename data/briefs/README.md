# Player briefs

One line of at most 40 words per player (status, last year's role, what
changed, the room, the open question) and the dated facts behind it, for the
draft tool. `why` tells the same facts as a short paragraph at the top of his
tab: whose job it is, who left it, how he got there, last season's finish, who
calls the plays. No projections, no verdicts, no model.

```bash
PY=.venv-league-sim/bin/python
$PY engine/player_briefs.py news          # daily from about Aug 10 to the draft (30 s)
$PY engine/player_briefs.py               # draft morning (2 min); engine/draft_data.sh runs both
$PY engine/player_briefs.py --no-fetch    # again, from the feeds fetched last
python3 webapp/build_data.py              # bundle: FF_DATA.briefs, and p.injury from the status fact
```

| file | what |
|---|---|
| `briefs_<season>.json` | the output, committed; format in `research/player-briefs/SPEC.md` |
| `reports_<season>.json` | optional, committed: facts a person or an agent checked at the source |
| `cache/<season>/` | raw feeds and the saved news, not committed |

## Sources

Whether a player can play comes first in the line and in the facts: the backtest
in `research/reddit-backtest/` found current availability news to be the one
Reddit signal that held in three seasons, and most of it had a reporter or a
club behind it.

| field | source |
|---|---|
| status (IR, PUP, NFI, exempt, suspended, waived injured, injury settlement, released) | the clubs' own transaction pages, or a reviewed entry with a `status`; what those leave out, the league's roster codes (nflverse), on the day it is read only. Nothing else sets one |
| role | nflverse stats, snaps and play-by-play of last season; draft pick for a rookie |
| finish | last season's points and rank at his position, in the league's scoring (nflverse) |
| changed | ESPN depth chart (nflverse), club logs, dated Wikipedia revisions for coaches; who calls the plays from Sam Hoppen's list (github.com/samhoppen/NFL_public), as it stood on the as-of day; a missing list is a WARNING |
| room | ESPN depth chart, prices from the draft board |
| report | in its own words, the newest item of the last 21 days that names him in full: a club's news feed or an account in `engine/weekly/bluesky.py`. An item on injury, practice, suspension or a holdout goes before any on his role, and the line gives its date. Also the newest reviewed text |
| hurt | first and newest report of an injury three weeks old and still open, from the same posts since June 1, by the rules of `engine/reddit-scraper/reports.py` |
| job | what a followed account said of his job since June 1, in its own words: the newest two different things, and for a quarterback or back the newest about a team-mate at his position. Whether he will play is not his job. Fantasy talk, analysts' opinions and one preseason game's starter are left out |
| gem | `data/gems`, only if logged by the as-of day; one sourced claim, with no measured edge over price |

A list that rests only on the log of a club whose page failed or skips the cut
to 53 is not stated as fact: the brief says "Not confirmed", the player is not
`out`, and `status` is in his `missing` until a reviewed entry or that day's
league roster agrees. The same goes for "waived injured" after a day, and for a
list the roster contradicts. The latest event wins.

A field with no source is in the player's `missing`: `status` there means his
club's page could not be read or skips the cut to 53, not that he is healthy. The season is the draft
board's. Last season's stats that stop before week 18, a depth chart over a
week old, a board priced after the as-of day, a rookie draft that is not there
or another season's file stop the build with the reason; nothing is written.

## The daily news job

The Bluesky accounts page back to June 1 at any time, so a missed week fills itself in on the next run.
The club feeds hold 100 items each: what they drop is gone, so August is still best read daily. Nothing runs it: no schedule is enabled. To run it by hand
or from your own cron, once a day:

```
0 7 * 8,9 *  cd <repo> && .venv-league-sim/bin/python engine/player_briefs.py news
```

It appends to `cache/<year>/news.jsonl`, skips what it has, names each feed it
could not read, and fails only when the network is dead.

## Reviewed facts

```json
{"season": 2027, "reports": [
  {"player": "<board name>", "date": "2027-08-30", "src": "NFL.com", "url": "https://...",
   "status": "exempt", "text": "at most 40 words, your own"}]}
```

`status` is `ir`, `pup`, `nfi`, `waived-injured`, `exempt`, `suspended`,
`settlement`, `released` or `active` (takes him off a list); `text` or `status` may be left out. Use the
source's own word for the list. A name not on the board, a Reddit link or any
other error stops the build.

## The committed 2026 file

A replay of the draft on 2026-09-06, as of the day before, on that day's board:

```bash
.venv-league-sim/bin/python engine/player_briefs.py --no-fetch --asof 2026-09-05 --board webapp/fixtures/board_2026_std.json
```

Its `report`, `job` and `hurt` facts come from the Bluesky accounts, read back in
December 2026 to June 1: posts are dated, so nothing later than the as-of day is
used, but a post deleted since then is missing. The club feeds of that summer are gone.
The Cowboys' transaction page returns 404 and those of the Falcons, 49ers and
Commanders skip the cut to 53, so players of all four have `status` in
`missing` unless a reviewed entry covers them.

Four statuses are reviewed entries, because the club's log does not show the
latest event: Josh Jacobs (NFL.com; the Packers list only his activation),
Christian Kirk (NBC Sports), Jerome Ford (CBS Sports: released with an injury
settlement on Aug 23, five days after Washington's page put him on injured
reserve) and Trey Benson (RotoWire: back on Arizona's injured reserve on Aug 25,
the day after he was waived injured).

Checked afterwards against the league's week 1 roster, which is not an input: 12
of the 13 players were on a list there and Ford, as a free agent, on no roster.
The one board player the briefs lack (Eli Stowers) went on injured reserve on
Sep 12.
