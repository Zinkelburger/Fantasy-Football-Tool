# engine/weather — ff-weather MCP server

Hourly weather for any place, and for every NFL game at its own stadium.
No API keys. Registered in `.mcp.json` as `ff-weather`; the launcher uses the
weekly engine's venv (`.venv-league-sim`), because `game_weather` reads the
nflverse schedule that engine already caches.

| tool | what |
|---|---|
| `weather(place, start, hours, source)` | a city (`"Green Bay, WI"`, `"Buffalo NY"`, `"London"`), team (`GB`, `Packers`), stadium, or `"lat,lon"`; from now, a local date, or a local `"YYYY-MM-DD HH:MM"` |
| `game_weather(week, team)` | every game in the week (default current), kickoff to +3.5 h, with flags |
| `stadium(query)` | the venue map; no query lists every venue |

**Sources.** NWS (api.weather.gov) for US points inside about 6.5 days: the
official forecast. Open-Meteo for other locations, for forecasts up to 16 days
out, as a fallback when NWS fails, for past hours, and to turn place names into
coordinates. Every output names the source it used.

**Venues** are in `stadiums.json`, which is committed and keyed by the nflverse
`stadium_id`. Each entry has coordinates, time zone and roof type (`outdoor`,
`retractable` or `fixed`). Games are never geocoded. nflverse's own `roof`
column is empty for retractable roofs, and it wrongly lists Munich, Paris and
Melbourne as domes, so roof type is read only from this file. A schedule row's
stadium name takes precedence over its id, because nflverse has reused a
team's id for its London game. If a new venue appears, `game_weather` prints
"unmapped venue", and `test_cached_schedules_all_map` fails until you add it.

**Caching.** Place-name geocodes and the NWS grid are stored in `cache/`
(gitignored). Forecasts persist in `cache/forecasts.sqlite3` for reuse across
sessions, with a 20-minute freshness window. `refresh=True` on either weather
tool rechecks early; expired normal reads refresh automatically. Output includes
actual retrieval time, cache reuse, expiration and provider issue time when
available. Failed refreshes never return an expired forecast as current.
Past-date results remain labeled model analysis/reanalysis, not pregame forecasts.

**Flags** mark wind of 15 mph or more, gusts of 25 mph or more, rain chance of
50% or more (or at least 0.10 in), temperatures at or below 32°F and at or
above 90°F. They are context for a person reading the output. No kicker,
defense or projection ranking in this repo adjusts for weather, and whether
it should would need its own study.

**History footer.** When an open-air game is flagged (retractable roofs are
left out, since they usually close), `game_weather` ends with what that flag
has meant historically: `HISTORY` in `weather.py`, citing findings 26, 27 and
28. Those numbers come from observed game-day weather and are context only.
Change them only when the findings change.

**Forecast archive.** `archive.py` saves forecasts for every open-air
regular-season game into the committed `data/weather/forecasts_<season>.csv`:
one row in each band before kickoff (48, 24 and 6 hours), decided from the
schedule rather than the weekday, so Wednesday, Friday, Saturday and 09:30 ET
London games are caught like Sunday games. Each row has the provider's issue
time, the retrieval time and hours before kickoff.
`.github/workflows/weather.yml` runs it every two hours, September to
January; a late or skipped GitHub run is made up by the next one. Replaying
the 2026 schedule (`--replay`): every one of the 223 open-air games gets all
three rows on time, and at least one within 24 hours of kickoff with runs up
to 3 hours late and every sixth run dropped. It exists so finding 26's
weather-versus-closing-total question can be tested on pregame forecasts
instead of hindsight. Before this, the workflow file was never committed and
the archive held 11 rows, all week 8.

```
.venv-league-sim/bin/python engine/weather/archive.py [--dry-run | --replay]
```

```
.venv-league-sim/bin/python -m unittest discover -s engine/weather -p 'test_*.py'
```
