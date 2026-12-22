# Player briefs: the study behind them (2026-12-21)

The generator is `engine/player_briefs.py` and the output is `data/briefs/`
(see its README). Briefs replace the 337 prose notes (median 365 words) retired
on 2026-11-30, which left the draft tool with no text about most players.

| file | what |
|---|---|
| `SPEC.md` | the data contract between the briefs, the bundle and the page |
| `injuries_2026.json` | `{name: {status, src, asof}}`, what `build_data.py` sets as `p.injury`; for the 2026 replay board. The briefs for it are `data/briefs/briefs_2026.json` (same names) |
| `brief_context.cjs` | what a brief means at one pick; copied into `webapp/app.js` |
| `inputs/cards_2026.json` | his 16 turns with every card row (`dump_cards.cjs`) |
| `caller_test.py` | does a play-caller's record with running backs follow him to his next team |
| `coverage.py` | what the owner saw per player on draft day, before the briefs and now |

```bash
node research/player-briefs/dump_cards.cjs
.venv-league-sim/bin/python research/player-briefs/coverage.py
node --test research/player-briefs/test_brief_context.cjs
```

Coverage of the 200 cheapest players on the draft-day board: role 196, what
changed 172, room 200, open question 148, on a list 8, report 0, gem 0 (all 14
gems of 2026 were logged on 2026-11-30, after the draft). On his cards 23 of 199
rows named a player already on a list, at 10 of 16 turns, with no warning.

That nothing after the draft is used is tested in `engine/test_player_briefs.py`:
feeds physically cut at 2026-09-06 give the same bytes as the full ones, and no
2026 in-season file is opened. Two risks remain: the rules were written by
someone who knew the season, and the club pages were read in December, so an old
entry a club edited later would not be noticed.

## Would they have helped? Twelve players at his turns

Points are standard, weeks 1-12, from `opportunity_2026_weekly.csv`; they are
not an input.

| pick | player | what the brief adds | points | verdict |
|---|---|---|---|---|
| 11 | McCaffrey (taken) | 65% of carries, 20 of 26 inside the 5; the prototype also had a beat report of real tightness | 199 | no change |
| 14 | Achane (taken) | 58% of carries, 50% late; new quarterback, coach and coordinator | 18 in 3 games | raises doubt, but he was lost to injury |
| 14 | Lamb | missed 4 games in 2025; Pickens in the same room | 178 | does not decide it |
| 38 | Skattebo (taken) | 10 of 14 carries inside the 5, 8 games | 93 | fair warning on games |
| 38 | Swift | 48% of carries, RB1, new coordinator | 162 | does not decide it |
| 62 | Jacobs | on the exempt list since Aug 30; third on the card with no warning | 33 in 3 games | yes, had he wanted him |
| 62 | Washington (taken) | 18% of targets, Etienne and Brown gone | 112 | supports the pick |
| 86 | Godwin (taken) | 9 games in 2025, 30% of targets left the team | 34 | supports a bad pick |
| 86 | Hubbard | Dowdle's 51% of carries left, listed RB1 | 216 | yes: the clearest case |
| 86 | Golden | Doubs and Wicks left 29% of targets; asks the two-receiver question | 122 | yes: the question the season turned on |
| 107 | Conner | on injured reserve since Aug 30 | 0 | yes |
| 131 | Harris (taken) | 3 games in 2025, listed RB3 behind Tracy | 10 | yes, against |

So: clear help on availability, some on role, none on injuries that had not
happened yet. Twelve hand-picked rows are not a hit rate. The draft-day notes
already held most of the Hubbard, Golden and Harris facts; the owner had 365
words a player and a clock.

**Depth-chart order is a fact, not a signal.** Where it disagreed with the
price inside a room in the top 200, the depth-chart leader outscored the pricier teammate
in 2 of 4 pairs at RB and none of 8 at WR or 2 at TE.

The table was written on the prototype, which also held 75 paraphrased August
reports; the committed file has none (`data/briefs/README.md`).

## Does a new play-caller bring his habits?

"New OC, likes running backs" was a staple of the 2024 notes. 90 teams of
2011-2025 took a new play-caller who had called 16 or more games elsewhere in
the five seasons before (`caller_test.py`). Correlation of his record there,
against the league, with what the new team then did:

| habit | his record | 95% | the team's own last year |
|---|---|---|---|
| share of targets to running backs | +0.29 | +0.06 to +0.50 | +0.35 |
| running back points a game (standard) | +0.17 | -0.01 to +0.34 | +0.06 |
| pass rate | +0.14 | -0.10 to +0.35 | +0.17 |
| running back carries a game | +0.12 | -0.08 to +0.32 | +0.10 |
| top target's share | +0.08 | -0.14 to +0.28 | +0.25 |
| tight ends' share of targets | +0.03 | -0.19 to +0.26 | +0.24 |
| lead back's share of the carries | -0.16 | -0.36 to +0.04 | +0.32 |

Seven habits were tried and one interval excludes zero, so treat even that one as
modest. The brief therefore gives running backs his record with backs (targets,
and carries as context) and gives receivers only who he is and where he called
plays. "Uses one workhorse" and "feeds his WR1" did not follow a caller and are
not said. Whether any of it beats the draft price was not tested.

The title is not the job: in 2026 the Bears, Chiefs, Rams and Bills named a new
coordinator while the same man went on calling the plays, and the briefs had said
"New OC" for all four.

## Not taken over

Reddit gems, notes and sentiment are not a reason to pick anyone here: the
three-season backtest (`research/reddit-backtest/`) found no edge over price
except for news on whether a player can play.

A rule that credits a "he" reply to the thread's one player was tried on the
gem prefilter and left out: in 16 sampled cases it was right about half the time.

## 2027

| when | what |
|---|---|
| early August, once | scraper README's August checklist; `fetch_market_data.py` for the rookies |
| daily from about Aug 10 | `engine/player_briefs.py news`. The clubs' part cannot be done later; the Bluesky part can |
| draft morning | `engine/draft_data.sh` |

Club pages, depth charts and Wikipedia revisions keep their dates and need no
daily run. "Left the team" means absent from the club's depth chart on the
as-of day.
