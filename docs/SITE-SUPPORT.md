# Other fantasy sites in live draft sync

Checked 2026-12-21 with plain, signed-out GET requests and public pages. No
account was made and no draft room was entered, so nothing here was seen in
a draft that was still running.

## Which site, by which route

| Site | Route | Sign-in | Live? | Evidence | Status |
|---|---|---|---|---|---|
| ESPN | room reader (extension) | your open tab | yes | league API answers 401 without cookies; a third-party project says it publishes no picks until the draft ends | works, as before |
| Sleeper | room reader **and** public API | none for the API | API up to ~30 s late (not measured) | [official docs](https://docs.sleeper.com/); 12 real 2026 drafts read; loaded in Chrome from another origin | API route built and wired in; not yet seen in a live draft |
| Yahoo | room reader (extension) | your open tab | unknown | API needs OAuth and an [approved application](https://sports.yahoo.com/developer/access/) | **untested** guess |
| CBS | room reader (extension) | your open tab | unknown | no public API found; [mock drafts exist for 2026](https://www.cbssports.com/info/about/tos/fmd) | **untested** guess |
| NFL.com | none | | | season-long game [ended before 2026](https://espnpressroom.com/feature/nfl-fantasy-is-moving-to-espn-fantasy-your-questions-answered/); fantasy.nfl.com redirects to news | removed from the extension |
| MyFantasyLeague | paste | | export "up to 15 minutes delayed" | [API page](https://api.myfantasyleague.com/2026/api_info): use from other sites' JavaScript is forbidden | paste |
| Fleaflicker | paste | | not checked | API is documented but sends no CORS header, and robots.txt disallows `/api/` | paste |
| Fantrax | paste | API key | not checked | the draft endpoint answers "This API requires an API key" | paste |
| Underdog | paste | | | no public API found; [allows overlays, bans scripts](https://www.ingame.com/?p=23721) (May 2025) | paste only, by choice |
| DraftKings | paste | | | terms [reported](https://conductatlas.com/platform/draftkings/draftkings-terms-of-use/) to ban all automated means | paste only, by choice |
| FFPC, RTSports | paste | | | no public API found; both sites are running | paste |

"Paste" means copying the site's own draft results into the tool by hand. It
works for any site that shows a list, and touches nothing on the site.

**Terms.** Sleeper offers its API free for non-commercial use, under 1000
calls a minute; we make about 13. Its general terms, like
[Disney's](https://disneytermsofuse.com/english/) (ESPN) and
[Yahoo's](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html), forbid
collecting data by automated means, which can be read to cover a room reader
in your own tab. That is the owner's call; the API and paste routes avoid it.
Terms for CBS, Fantrax, FFPC and RTSports were not found or not readable.

## What Sleeper's API does

- `/draft/<id>`, `/draft/<id>/picks`, `/draft/<id>/traded_picks`, and
  `/league/<id>` for real scoring and lineup. All send
  `access-control-allow-origin: *`. Mock drafts should work too (same
  endpoint) but none was available to check.
- **Cached.** Before and during a draft the CDN keeps an answer 30 seconds
  (`s-maxage=30`, seen on two drafts that had not started) and may hand out
  an older one while it refreshes. After completion it is a day. So the room
  reader stays the fast route, and the API supplies the pick numbers, seats,
  positions, defenses and kickers that the reader cannot see.
- `draft_slot` is the seat whose turn it was; `roster_id` is who got the
  player. They differ for traded picks: 40 of the 602 picks in the test recordings.
- `reversal_round` applies to snake drafts only. A linear draft had it set to
  3 and ignored it.
- Defenses come as "Chicago" + "Bears", position `DEF`.
- 1,472 real picks went through the app's name matcher: none matched the
  wrong player, and 16 QB/RB/WR/TE were not on the board.

Not seen in real data: a draft in progress, an undo, a keeper pick. Those
tests are labelled synthetic.

## The contract

`webapp/draft-sources.js` (global `DraftSources`, `module.exports` in node).
Every source becomes one message; its fields are listed at the top of the file.

```
Sleeper API answers -> sleeper.parse() \              / toFeed()   -> payload for feedApply()
pasted text         -> paste.parse()   /  message ->  \ toLeague() -> league-file shape
```

A new site needs one `parse(raw, opts)` that returns the message, plus a
`parseRef` and `loader` if it is polled. `createPoller` handles errors,
backoff, stale answers, undo and the end of the draft for all of them.

Rules every source follows:

- The source's pick numbers win. A skipped number becomes a visible
  "(pick 7 not in the list)" so later picks keep their numbers.
- A name the board lacks goes through as written and is listed as unmatched.
  In pasted text it needs a pick number to count, so page text such as "Draft
  Results" cannot become a pick. A pasted line that cannot be read is shown
  with its line number.
- A pick number alone on its line belongs to the next player the board has.
- A request with no answer in 8 seconds is an error, and 45 seconds without a
  good answer shows as stale. An error inside the app is shown and retried.
- A bare surname in pasted text is reported, never guessed.
- A keeper parked on a later pick is off the board at once but is not
  counted until the draft reaches it.

## Formats the tool is not built for

`formatProblems()` returns one sentence for each; the app must show them.

| League has | Where the app assumes otherwise (`webapp/app.js`) | Reaction |
|---|---|---|
| Auction | everything uses a pick order | say so, send no picks to the board |
| Superflex or 2 QB | `STARTER_SLOTS`, `ROSTER_CAPS`, `wouldDraft()` (no second QB before round 10), `backupOnly()` | say quarterback advice is wrong |
| 2 TE | same, plus `wouldDraft()` round 12 | say a second TE is treated as a backup |
| RB/WR/TE flex (Sleeper's normal flex) | `FLEX_POSITIONS`, `leagueLineup()`, the note on the team panel (+1 flex, fixed) | say the flex is filled with RB or WR only |
| Two or more flexes | `leagueLineup()`, needs lines fixed at one | say so |
| IDP, or any unknown spot | board has QB, RB, WR, TE only | name the spots |
| TE premium, 6-point passing TDs | no such prices; `PICK_VALUE_FITS` is standard scoring | say so |
| 8, 10, 14+ teams | turns follow the setting; prices come from 12-team drafts | say prices are 12-team; alert when the setting differs from the followed draft |
| Linear, third-round reversal, traded picks | `snakeTeamForPick()` | handled: `owners` is passed as `pick_owners` |

Two gaps remain. `STARTER_SLOTS` is a constant used by
the opponent model and the needs lines even when `cardSettings()` has the
league's real lineup. And your keeper's future turn still counts as a pick
you have left.

## Where it is wired in

In `webapp/app.js`:

- `feedApply()` takes `draft_info`; a numbered list from a site replaces the
  log instead of being merged into it.
- `roomClock()` / `feedDerive()`: a list that runs behind the room reader is
  not an alarm; positions and keepers come from the list.
- `feedMine()`, `cardEngine()`, `pickedSet()`: keepers are taken.
- `activeLeague()`: settings from the site, else the league file.
- `receiveFeed()`, `receiveSource()`, `followSleeper()`: every source passes
  the same "which draft is this?" check.
- `renderExtStatus()` says where picks come from, and warns on Yahoo and CBS.

The Sleeper link and the paste box are in Settings, Draft (`index.html`).
`build_deploy.py` ships `draft-sources.js`.

Typing picks one at a time needs nothing here: search plus **P** does it.

## Before August 2027

1. **Sleeper mock draft.** Run
   `node webapp/fixtures/sources/record_sleeper.cjs <draft link> /tmp/mock.json --watch`
   while drafting. It prints when each pick reached the API: compare with the
   room to get the real delay. If a mock has no API record, only league drafts
   can use this route.
2. In the same mock, check that the tab and the API together show each pick
   once, and that an undo disappears.
3. If a keeper league is at hand, record it and replace the synthetic keeper test.
4. **Yahoo and CBS mock drafts**, one each, with a player open and one queued.
   In the draft page's console run
   `document.dispatchEvent(new Event('ffda-snapshot'))`. The file has every
   name and long id replaced; still look through it before committing. It gives
   both the selectors and the test page. Do ESPN too: its pick numbers and
   clock are still unconfirmed.
5. Paste a results list copied from any other site you care about. Only
   hand-written samples and one real draft written out as text were tested.
6. Check that Sleeper's docs still describe the same endpoints and limits.

## Decided against

- **Beating Sleeper's cache** by changing the address on each read: it defeats
  a limit the site set, and the room reader already covers those 30 seconds.
- **MyFantasyLeague, Fleaflicker and Fantrax readers**: respectively forbidden
  from a web page and late, closed to web pages, and behind a key.
- **Yahoo's API**: needs an approved application and a sign-in flow.
- **Any reader for Underdog or DraftKings**: their rules are against automation.
- **Improving the Yahoo and CBS selectors**: there is no evidence to improve
  them with. Their picks are now marked `untested` instead.
