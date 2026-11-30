# ADP sources

The raw files listed here live in `raw/`, which is **git-ignored**:
FantasyPros pages are third-party HTML we should not redistribute. To rebuild
them, run `fetch_raw.py`; then `build_tables.py` writes the small derived
tables in `tables/` (committed) that the study reads. 2021 files are no longer
fetched or used: that season's ESPN record is a lineup-slot entry, not a draft
(see README).

Everything was retrieved on **2026-11-30** with a generic client
(`curl`, user agent `Mozilla/5.0 (research script)`), no login and no cookies.
No league id, name or account detail went into any request. Treat the files as
untrusted third-party data. `build_tables.py` only parses them as text.

## FantasyFootballCalculator (FFC), 12-team standard

`ffc_standard_<year>.json` comes from
`https://fantasyfootballcalculator.com/api/v1/adp/standard?teams=12&year=<year>`,
for 2020 and 2022 to 2025. Each file has a `meta` block with the date window and the number of mock drafts:

| file | window | mock drafts |
|---|---|---|
| ffc_standard_2020.json | 2020-08-25 to 2020-09-01 | 2667 |
| ffc_standard_2022.json | 2022-08-31 to 2022-09-04 | 2112 |
| ffc_standard_2023.json | 2023-08-30 to 2023-09-01 | 1104 |
| ffc_standard_2024.json | 2024-08-30 to 2024-09-01 | 742 |
| ffc_standard_2025.json | 2025-08-25 to 2025-09-01 | 2017 |

For 2020 to 2024 the ADP values match `engine/league-sim/data/adp_<year>.json`
(checked for 2024: 0 of 171 shared players differ). The 2025 file does **not**
match `engine/league-sim/data/adp_standard_2025.json`: 132 of 138 shared
players differ. The repo copy has 139 players and no date window, so FFC seems
to have replaced its 2025 sample since the repo copy was fetched. The analysis
uses the file here because it states its window.

## FantasyPros, via the Wayback Machine

The snapshots were found with the CDX API
(`https://web.archive.org/cdx/search/cdx?url=fantasypros.com/nfl/adp/...`) and
fetched as original bytes with
`https://web.archive.org/web/<timestamp>id_/<url>`. Four captures came back
gzip-compressed and were unpacked.

Standard page, `https://www.fantasypros.com/nfl/adp/overall.php`. This is the
FantasyPros standard consensus ("AVG") plus per-site columns:

| file | captured (UTC) | per-site columns |
|---|---|---|
| fp_overall_20200906114829.html | 2020-09-06 11:48 | CBS (empty), MFL, Fantrax |
| fp_overall_20220903144035.html | 2022-09-03 14:40 | MFL/Fantrax/FFC (empty), RTSports, Sleeper |
| fp_overall_20240812200250.html | 2024-08-12 20:02 | CBS (empty), Sleeper, RTSports |
| fp_overall_20240826231401.html | 2024-08-26 23:14 | same, captured 1.4 days **after** the 2024 draft (sensitivity only) |
| fp_overall_20250824080300.html | 2025-08-24 08:03 | Sleeper, RTSports |

There is no capture of the standard page between July and mid-September 2023.
The only 2023 hit is a `favicon.ico` path.

PPR page, `https://www.fantasypros.com/nfl/adp/ppr-overall.php`. This is the
only FantasyPros page with an **ESPN** column. ESPN publishes one ADP across
all its league formats.

| file | captured (UTC) | columns |
|---|---|---|
| fp_ppr_20200904085838.html | 2020-09-04 08:58 | ESPN, MFL, RTSports, Fantrax |
| fp_ppr_20230827180604.html | 2023-08-27 18:06 | ESPN, Sleeper, NFL, RTSports, FFC |
| fp_ppr_20240819202637.html | 2024-08-19 20:26 | same as 2023 |
| fp_ppr_20250821032433.html | 2025-08-21 03:24 | ESPN, Sleeper, CBS, NFL, RTSports, Fantrax |

FantasyPros shows each site's ADP as a whole number.

## Tried and not used

- **FantasyPros historical pages on the live site**
  (`.../overall.php?year=2023`, `.../ppr-overall.php?year=<y>`, 2020 to 2026).
  They are public, but they embed only the first 5 rows and load the rest with
  JavaScript. They also show the end-of-preseason table, not a draft-week one.
  Fetched, inspected, deleted.
- **2026 FantasyPros captures** (`overall.php` 2026-09-01, `ppr-overall.php`
  2026-08-15). These pages are JavaScript-rendered now, with 5 rows in the
  HTML. Deleted. The 2026 board in git already has ESPN and Sleeper columns.
- **ESPN's own historical ADP** (the `leaguedefaults` player API used by
  `engine/update_ranks.py`). Not called. For a past season it returns ESPN's
  final ADP rather than the one on the league's draft day, and the
  FantasyPros copies above are dated.
- **`archive/2025/python/data/JuiceBoxOne's 2025 ... - ESPN/Sleeper Standard.csv`**
  (in the repo). These are ESPN and Sleeper rank columns for 2025, but the
  snapshot date is unknown: they were committed 2025-09-18, after the
  2025-08-24 draft. Not used.
