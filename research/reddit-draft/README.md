# Reddit player files in a simulated family draft

**Short answer (corrected 2026-12-22).** Not shown against the real family. Opus 5.6 with the files beat a *simulated* family clearly, but that family drafts worse than the real one. Put into the
real 2026 draft, Opus with the files beat the person whose seat it took by +.030 all-play (-.056, +.123), about half a win, and the interval includes 0. There the files did not help either: -.034 (-.082, +.017) against the
same model without them. See "The real family" below; the tables before it are against simulated drafters.

Finished 2026-12-22. The plan and how memory is judged were written before the arms were compared: `PLAN.md`.

## Drafts

12 teams, 16 rounds, standard scoring, eleven calibrated family drafters, 24 drafts an arm a season (each seat twice), the same random numbers in every arm. Lineups are
the same machine for all; the simulated family's waiver rule differs from the hero's (worth .013 or less). Weeks 1-14. All-play: share of the other teams beaten each week, average .500.

| | 2025 all-play | wins | playoffs | 2026 all-play | wins | playoffs |
|---|---|---|---|---|---|---|
| a family drafter | .464 | 6.5 | 40% | .509 | 7.2 | 57% |
| board order, no model | .583 | 8.2 | 72% | .693 | 9.8 | 93% |
| Opus, hidden names, no files (`board`) | .620 | 8.7 | 83% | .692 | 9.7 | 90% |
| **Opus, hidden names, files** (`files`) | **.647** | **9.1** | **85%** | **.735** | **10.3** | **98%** |
| Opus, real names, no files (`names`) | .725 | 10.2 | 97% | .704 | 9.7 | 95% |

| all-play, paired | 2025 | 2026 | both |
|---|---|---|---|
| **files - board** (primary) | +.027 (-.011, +.062) | +.043 (+.014, +.077) | **+.035 (+.012, +.060)** |
| files - board order | +.065 (+.016, +.113) | +.042 (+.013, +.070) | +.054 (+.025, +.082) |
| names - board (memory) | +.104 (+.079, +.130) | +.012 (-.018, +.044) | |
| files - names | -.077 (-.110, -.046) | +.031 (+.004, +.060) | |

- The primary test passes: the interval of both seasons excludes 0 and both point the same way.
- **2025 is not evidence for the files.** Opus 5.6 knows that season: real names alone were worth four times as much as the files. It could name all 198 men from their files.
- **2026 is.** Real names alone gained nothing, the files did.
- Most of the edge over the family needs no Reddit: taking the best price on the board already does it.

**How they helped.** Fewer dead picks. Drafted men who played three games or fewer by week 14: 0.67 a team without files, 0.25 with (2025); 0.38 and 0.04 (2026). Real names alone did not do that in 2026
(0.38). The files also made it take named backups of its own backs, and men whose job was better than their price.

**How thin it is.** In 2026 the arms differed most on Puka Nacua (hurt and under league review: taken 46 points less often), Blake Corum and Chuba Hubbard. Pairs that agree on Nacua and Corum show
+.006 (7 pairs). The intervals are over drafts; every draft of a season meets the same injuries.

## The real family

`real_room.py` plays the real draft again with one seat changed; the other eleven make their real picks (rules in `PLAN.md`, last section, written before the run). 2026, all 12 seats, same waivers and lineups for all:

| in the real 2026 room | all-play | wins | owner's seat (11), 12 drafts: all-play | wins |
|---|---|---|---|---|
| the real person | .500 | 7.0 | .462 | 6.5 |
| board order | .555 | 7.8 | .562 | 8.0 |
| Opus, no files | .564 | 8.0 | .631 | 8.8 |
| Opus, files | .530 | 7.5 | .575 | 8.0 |
| Opus, real names, no files | .540 | 7.7 | .531 | 7.3 |

| all-play by seat, 12 seats | |
|---|---|
| **files - the real person** (the test) | **+.030 (-.056, +.123): fails** |
| no files - the real person | +.064 (-.011, +.142) |
| board order - the real person | +.055 (-.050, +.176) |
| files - no files | -.034 (-.082, +.017) |

- **Why the simulated family was too easy.** In rounds 1-2 its picks spread 12-13 picks around the market price; the real family's 3-7 in six of seven drafts (6 in 2026). Board order beats the simulated family by about +.18 in 2026, the real one by +.055.
- The simulated family also had another waiver rule than the hero. That moved all-play by .013 or less, so it is not the reason.
- **Board order against the real family, 2020-26, no model:** -.010, +.074, +.132, -.019, +.115, +.029, +.054. Mean +.054 (-.000, +.107 over seasons), about 0.8 wins; ahead in 5 of 7 seasons.
- **The owner's seat.** Most of the gap is one pick: Hubbard for Godwin at 86 alone takes his real team from .465 to .577 in this simulation.
- Limits: one season of Opus, the others cannot react to a changed seat beyond the replacement rule, and lineups and waivers are the simulator's.

## Were the files right?

| | 2025 | 2026 |
|---|---|---|
| said ready, available in week 1 | 175 of 175 | 147 of 149 |
| said out, was out | 8 of 9 | 5 of 6 |
| rooms with two or more priced men: named the one who got most work in weeks 1-2 | 28 of 31 | 24 of 25 |
| the same by price alone | 24 of 31 | 22 of 25 |

Where file and price named different men (7 rooms), the file was right in 6. Missed: Amari Cooper, Quinshon Judkins, Christian Kirk ("unknown" or "doubt") in 2025; Brock Bowers, Darius Slayton ("ready") and
TreVeyon Henderson ("doubt") in 2026.

## How to scrape Reddit

About 125,000 matched comments and posts a season became about 17,000 lines shown to the writer and 2,700-2,900 lines the files stand on.

| lines the files stand on, of those shown | 2025 | 2026 |
|---|---|---|
| r/fantasyfootball post bodies | 30% | 43% |
| r/fantasyfootball titles | 23% | 35% |
| team subreddits, post bodies | 24% | 27% |
| team subreddits, titles | 17% | 16% |
| r/fantasyfootball comments | 16% | 14% |
| team subreddits, comments | 15% | 10% |
| r/nfl comments | 6% | 7% |
| chosen by the role-word rules | 19% | 20% |
| drawn at random from the rest | 7% | 7% |
| June 1 - July 15 | 9% | 8% |
| August | 22% | 23% |

1. **Read post bodies.** They are few and the best source. The title study never read them.
2. **Start around July 15.** Earlier weeks are 16-19% of the comments and 10-12% of what the files use.
3. **Comments still matter:** half to two thirds of the lines used, because there are so many. Take them from r/fantasyfootball and the team's own subreddit; skip r/nfl comments.
4. **Filter by role words, then let the model read about 90 lines a man.** The word rules find useful lines three times as often as chance.
5. **One file a man, the newest line first, every statement with its source line,** and the questions fixed: health for week 1, job, use, who gains if he falls, what would sink him.
6. **Cover everybody priced to pick 210,** not the top 150: backups are where the files changed picks.
7. **Run it again the day before the draft.** What mattered most (injured reserve, suspensions, "he is the featured back") came in the last ten days.

## Files

`summers.py` (lines for every player), `WRITER.md`, `write_files.py` (Opus writes the files), `check_files.py` (were they right, which lines were used), `named.py` (the files with real names),
`fetch_2026.py`, `sim.py` (the league), `draft.py` (Opus drafts pick by pick), `who.py` (can it name them), `score.py`, `real_room.py` (the real draft with one seat changed), `swaps.py` (single picks changed). Comments come from `../reddit-comments/collect.py`.

```bash
P=../../.venv-league-sim/bin/python
$P fetch_2026.py; $P summers.py 2026 20; python3 write_files.py 2026; $P check_files.py 2026; $P named.py 2026
$P draft.py 2026 files 0 24; $P draft.py 2026 board 0 24; $P draft.py 2026 names 0 24; $P score.py picks
```

`local/` holds the lines, the files (`local/2026/player_files.md` is the readable one) and every draft with its reasons. It stays on this machine.

**The real test is 2027:** write the files the day before the draft and keep them.
