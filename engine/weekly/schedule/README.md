# In-season cadence (not installed by default)

Local systemd **user** timers that run the read-only guards keyed to the
owner's kickoffs, so a skipped lint shows up instead of passing silently.
Nothing here writes to ESPN: a lint fix becomes a lineup proposal token that
you approve yourself in a Claude session (`apply_lineup`). ESPN cookies stay
in `engine/weekly/.env`; never put them in GitHub Actions (the repo is public).

| Timer | When | Runs |
|---|---|---|
| `ff-inseason-gate` | every 15 min, all year; at once after boot, login or resume | `kickoff_gate.py lint`: decides; runs `inseason.py thu\|sun\|mon --week N` only when the rule below says so |
| `ff-inseason-tue` | Tue 09:00 ET | `kickoff_gate.py tue`: `inseason.py tue --week W` (reconcile adds/drops, last week's lint audit, next week's holes) for the week W that ended before that Tuesday's 09:00 ET firing |

**The timers run only while you are logged in** (systemd user units). To
have them run while you are logged out, run once yourself:
`loginctl enable-linger "$USER"` (undo: `loginctl disable-linger "$USER"`).

**Fantasy season.** Both timers stop after the league's last scoring week,
taken in this order, and the gate's log line says which was used: the league
settings cached from ESPN (`common.last_scoring_week(season)`, reading
`engine/weekly/cache/league_season_<season>.json`, written whenever league
settings are read; no network call from the gate), then
`FF_LAST_SCORING_WEEK` in `engine/weekly/.env`, then the default **17**
(ESPN's standard league: a 14-week regular season plus three one-week playoff
rounds). If the lint itself answers OFF (its cached settings say the week is
after the last scoring week), the gate treats that week as nothing to do: no
retry, no "missed" lint.

**Tuesday digest week.** The digest is about the NFL week that ended on the
Monday before the scheduled Tuesday 09:00 ET firing, passed as `--week`, so a
catch-up run (`Persistent=true`) after Sleeper has rolled the week over still
reports the right week. A catch-up more than **12 hours** late is skipped
with a log line saying how to run it by hand.

## The lint rule (`kickoff_gate.decide`)

The lint runs when all three hold:

1. **Fantasy season.** Now is between the first regular-season kickoff
   minus 3 h and the last kickoff of the last scoring week plus 4 h, from the
   nflverse schedule for the current season (Sleeper state). Preseason,
   week 18 (by default), playoffs, the off-season and a season rollover with
   no new schedule do nothing.
2. **A starter kicks off within 3 h.** Starters come from one ESPN roster
   read, made only when some game is inside the window. If ESPN cannot be
   read every game counts, and the lint itself reports the ESPN error.
3. **No passing lint covers that kickoff.** Passing = PASS or WARN in the
   season log (manual `lineup_lint` runs count) at or after
   max(kickoff − 3 h, the last roster/status change). A change is any new
   hash of the roster's players, slots and ESPN injury tags (inactives flip
   the tag); the hash, not the roster, is kept in
   `engine/weekly/cache/kickoff_gate_<season>.json`. A FAIL, UNVERIFIED or
   ERROR lint is retried after 45 minutes, not every tick.

The phase passed to `inseason.py` follows the kickoff's ET weekday: Sunday
`sun` (09:30 London games included), Monday `mon`, any other day `thu`
(Wednesday, Thursday, Thanksgiving, Black Friday, Christmas, Saturday).

Before each lint the gate saves the week's sources locally
(`weekly_sources.py`, `GATE_SOURCES`): the consensus ranks (ECR) plus a
UTC-stamped copy in `engine/weekly/cache/ecr_archive/` so the ranks in force
at each decision are kept, Subvertadown, and a First Down import of any page
you saved. A failed ECR snapshot sends an urgent notice; it never blocks the
lint. Missed weeks cannot be backfilled: the bucket serves only the current
week.

Off-window ticks make at most two network calls a day: Sleeper's state
(season) and the nflverse schedule (flexed games and the late-season Saturday
games move kickoffs), each re-read once a day. ESPN is read only when a game
is inside the 3-hour window. A failed read is never retried every tick
(`engine/weekly/cache/kickoff_gate_net.json` keeps the failures):

- off season, before week 1, or after the last scoring week: a failure waits
  24 h, so a dead endpoint costs the same one call a day as a working one;
- while a fantasy week is being played: retries after 1, 2, then every 4
  hours, at most 8 failed calls per endpoint per day.

Each attempt is recorded before the call (as a failure that a success then
resets), so a crash mid-call still backs off. The stored failure count is
clamped to 0-32 and the back-off exponent is capped before multiplying, so a
week-long outage (or any stored value: huge, negative, text) cannot overflow;
the first tick after the network returns fetches and resets the count. If
`kickoff_gate_net.json` cannot be written (a directory in its place, mode
000, a read-only cache) the record goes to `$XDG_RUNTIME_DIR` (else the temp
dir) as `ff-kickoff-gate-net-<uid>-<hash>.json`, said once per run; if
neither can be written the gate makes no network calls that run (fail closed:
never more calls than the cap). An unwritable roster fingerprint file
(`kickoff_gate_<season>.json`) means "change time unknown": the window rule
still allows one lint per kickoff window, not one per tick.

The tests count calls over replayed days: off season 1 and 1 whether the
endpoints work or not; in season 1 and 1 when they work, 8 and 8 when both
are down.

A missing schedule exits 4 (unit failed) only while a fantasy week is being
played (Sleeper's saved state: regular season, week up to the last scoring
week; otherwise September to December). A saved state counts only while it
is fresh (fetched within 36 hours; a file without a `fetched` stamp is dated
by its modification time) and for the season the calendar says, so a state
left over from December cannot keep January or July "in season".

Every cache file the gate reads (Sleeper state, schedule parquet, league
settings, the back-off record, the roster fingerprint, the season log) is
parsed strictly: a list, a string, wrong types, a naive timestamp, truncated
JSON or a corrupt file counts as "no file", prints one stderr line, and never
raises. The tests feed each file garbage and check the exit code (0, or 4 for
an unreadable schedule while a fantasy week is being played). In January after the
last scoring week, or off season, it exits 0 quietly.

## Replay (the acceptance test)

```sh
.venv-league-sim/bin/python engine/weekly/schedule/kickoff_gate.py replay
.venv-league-sim/bin/python -m unittest discover -s engine/weekly/schedule -p 'test_*.py'
```

Replays the 15-minute timer over `testdata/schedule_2026.csv` (the 272-game
2026 regular season, from the nflverse cache on 2026-10-28) from 2026-07-01 to
2027-03-01. Results on 2026-11-30, with the default last scoring week 17:

| case | lint runs | games without a passing lint in the prior 3 h | runs outside the season / after week 17 |
|---|---|---|---|
| every game a starter's (worst case) | see `kickoff_gate.py replay` | 0 | 0 / 0 |
| nine-team lineup (the verifier's) | see the report | 0 | 0 / 0 |

The tests also replay a status change 60 minutes before every kickoff, an
always-FAIL lint (retry spacing), the off-season, the next season, and the
machine asleep: waking inside an open window lints at the wake; a game that
kicks off while the machine sleeps cannot be linted and is reported as
`slept_through`, not hidden.

"Did not run" stays visible: the season log (`season_log.py runs`) has one
row per lint, ERROR included; `season_log.overdue_banner()` tops
`week_status`; the Tuesday digest lists missed phases. `kickoff_gate.windows()`
gives the windows the gate opens per week (one per starter kickoff time), for
comparing against the log instead of a fixed thu 1 / sun 2 / mon 1.

Sleep and power-off: the gate timer has `Persistent=true` and
`OnStartupSec=2min`, and an elapsed calendar timer fires on resume, so the
gate runs as soon as the machine is back; it decides from the current time,
so an open window is linted at once and a closed one never. A game that
kicked off while the machine was off cannot be linted; the season log banner
(`season_log.overdue_banner`) and the Tuesday digest's "missed" line are the
backstop.

## Install / remove (you run these, not an agent)

```sh
engine/weekly/schedule/install.sh            # dry run: prints what it would do
engine/weekly/schedule/install.sh --apply    # backs up then removes the 2026 fixed-day units, installs, enables
engine/weekly/schedule/install.sh --remove   # disables, deletes, offers to restore the backup
engine/weekly/schedule/install.sh --restore [DIR]   # undo --apply's removal (latest backup by default)
systemctl --user list-timers 'ff-inseason-*'
journalctl --user -u ff-inseason-gate -u ff-inseason-tue -n 50
.venv-league-sim/bin/python engine/weekly/schedule/kickoff_gate.py lint --dry-run   # what it would do now
```

## Notices

`engine/weekly/notify.py` sends every lint's verdict line (PASS too: silence
must mean "did not run"):

- `notify-send` (local desktop) gets the full text;
- ntfy, only when `NTFY_TOPIC` is set in `engine/weekly/.env` (gitignored;
  only that file is read for it; a shell variable cannot override it).
  ntfy.sh topics are readable by anyone who knows the name, so notify.py
  **refuses** (and prints why, never the topic) a topic that:
  - is shorter than 32 characters, or uses anything but letters, digits,
    `-` and `_`;
  - has fewer than 12 distinct characters;
  - contains a guessable word (fantasy, football, lineup, alert, notify,
    password, topic, ...), a word listed in `NTFY_BLOCKED_WORDS` in the same
    `.env` (put your league's name there), or this machine's login name;
  - is patterned: a repeated unit (`abcabc...`), 5 identical or 5 sequential
    characters (`aaaaa`, `12345`, `vwxyz`, `54321`), 6 keys of a keyboard row
    in either direction (`qwerty`, `asdfgh`, `hgfdsa`, `123456`), or a short
    unit repeated three times (`ababab`, `121212`, `xyzxyzxyz`).

  Make one with `secrets.token_urlsafe(32)` (43 characters; measured
  2026-11-30: 1 refused in 100,000, so in practice never). Hex tokens are
  refused far more often: `secrets.token_hex(16)` about 1.8% (32 characters
  over 16 symbols often has fewer than 12 distinct ones), `token_hex(24)`
  about 0.2%. If a topic is refused, generate another.

  ```sh
  python3 -c "import secrets; print(secrets.token_urlsafe(32))"
  echo 'NTFY_TOPIC=<paste>' >> engine/weekly/.env
  ```

  ntfy gets the title and counts only ("1 to fix, 0 warning(s), 0 unknown"),
  never player names, the lineup or a proposal token; a Thursday-only lint
  says "Thursday game(s) only" and that the rest of the lineup is not checked
  yet. `NTFY_SERVER` (https only) defaults to `https://ntfy.sh`.

## Exit codes (`lineup_lint.py`, `inseason.py thu|sun|mon`, `kickoff_gate.py lint`)

0 PASS (or nothing due), 1 WARN, 2 FAIL, 3 UNVERIFIED (never a pass), 4 ERROR
(ESPN, input, or an in-season schedule read failed; the unit is marked
failed). The service treats 1-3 as success because the verdict has already
been sent.

## Preseason checklist

- `gh workflow list`: GitHub disables scheduled workflows after 60 days with
  no repository activity; re-enable `weekly` and `weather` before week 1.
- `week_status`: ESPN cookies present.
- `install.sh --apply` (or check `systemctl --user list-timers`).
- `kickoff_gate.py lint --dry-run` in the week before the opener: it should
  print "outside the fantasy season" until 3 h before the first kickoff.
- From the repo root:
  `.venv-league-sim/bin/python -m unittest discover -s engine/weekly -p test_imports.py`
  (it fails, naming each file, until every imported module is committed).
