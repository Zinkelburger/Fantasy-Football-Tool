"""Snapshot the weekly third-party sources that nothing else refreshes, one
status row per source, so a missing source is reported instead of silent.

    .venv-league-sim/bin/python engine/weekly/weekly_sources.py snapshot [--local] [--week N]
    .venv-league-sim/bin/python engine/weekly/weekly_sources.py check STATUS.json

Sources, where they land, and who runs them:

| source        | file                                              | CI (weekly.yml) | local (--local) | required |
|---------------|---------------------------------------------------|-----------------|-----------------|----------|
| ecr           | data/weekly/ecr_<season>_wkNN.csv (gitignored)    | yes             | yes, + archive  | YES      |
| club_reports  | data/weekly/club_injuries_<season>_wkNN.csv       | yes (committed) | yes             | no       |
| subvertadown  | engine/weekly/cache/subvertadown_flex_*.json      | never           | yes             | no       |
| firstdown     | engine/weekly/cache/firstdown/ (from a saved page)| never           | import only     | no       |

- ECR (FantasyPros consensus via the paid API with a key, else Boris Chen's
  keyless fftiers bucket) is required: it is the start/sit baseline and the
  only way to grade a week afterwards. The files are gitignored (third-party,
  not republished), so CI's copy is lost with the runner; the persistent
  per-week record is the local one. `--local` also copies each snapshot to
  engine/weekly/cache/ecr_archive/ with its UTC time, so the ranks in force
  at each lint (the decision) are kept even after a later refetch.
  The bucket only serves the current week: a missed week cannot be backfilled.
- Subvertadown is members-only, personal use: fetched only on this machine,
  kept in the gitignored cache, never in CI and never committed.
- First Down Studio's terms forbid automated fetching. There is no fetcher:
  this only imports a page the owner saved into engine/weekly/cache/firstdown/
  or ~/Downloads; "no saved page" is reported, not treated as a failure.

A required source that fails makes `check` exit 1 (CI turns that into the
failure issue). Optional failures print a GitHub `::warning::` and exit 0.

Season: every source here is a regular-season, current-week feed (fftiers and
the club injury pages serve only the current regular-season week). Outside
the regular season (Sleeper season_type pre, post or off) nothing is fetched,
nothing is required, and each source reports "offseason: <source> not
expected" instead of failing.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from common import CACHE, DATA, ROOT, now_iso, week_key

REQUIRED = ("ecr",)            # required in the regular season only
SEASON_TYPES = ("pre", "regular", "post", "off")


def required_for(season_type: str | None) -> tuple:
    """Sources whose failure must turn the run red, given Sleeper's season_type."""
    return REQUIRED if season_type == "regular" else ()
CI_SOURCES = ("ecr", "club_reports")
LOCAL_SOURCES = ("ecr", "club_reports", "subvertadown", "firstdown")
ARCHIVE = CACHE / "ecr_archive"


def _rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


def _status(source: str, ok: bool, **kw) -> dict:
    return {"source": source, "ok": ok, "required": source in REQUIRED, "at": now_iso(), **kw}


def ecr_path(season: int, week: int) -> Path:
    return DATA / f"ecr_{week_key(season, week)}.csv"


def snapshot_ecr(season: int, week: int, schedule: dict | None = None, archive: bool = False,
                 fetchers=None) -> dict:
    """FantasyPros API (key) first, then fftiers. ok only when rows were written
    for exactly this season/week."""
    if fetchers is None:
        import fantasypros
        import fftiers
        fetchers = (("fantasypros API", lambda: fantasypros.fetch(season, week)),
                    ("fftiers", lambda: fftiers.fetch(season, week, schedule=schedule)))
    errors = []
    for name, fn in fetchers:
        started = time.time()
        try:
            rows = fn()
        except Exception as e:  # noqa: BLE001 - try the next provider, report all
            errors.append(f"{name}: {type(e).__name__}: {str(e)[:200]}")
            continue
        if not rows:
            if name != "fantasypros API":          # no key is not an error worth reporting
                errors.append(f"{name}: no rows")
            continue
        p = ecr_path(season, week)
        # An older file for the same week (local runs keep it) is not proof
        # that this run wrote anything: the file must be from this fetch.
        # 2 s of slack covers coarse filesystem timestamps.
        if not p.exists() or p.stat().st_mtime < started - 2:
            errors.append(f"{name}: returned rows but {p.name} was not written by this run")
            continue
        out = _status("ecr", True, provider=name, rows=len(rows), path=_rel(p))
        if archive:
            out["archived"] = _rel(archive_ecr(season, week))
        return out
    return _status("ecr", False, error="; ".join(errors) or "no provider returned rows",
                   note="ECR could not be saved for this week; the bucket cannot be backfilled later")


def archive_ecr(season: int, week: int, now: datetime | None = None) -> Path:
    """Copy this week's ECR (and manifest) to a UTC-stamped file that is never overwritten."""
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%MZ")
    src = ecr_path(season, week)
    dst = ARCHIVE / f"ecr_{week_key(season, week)}_{stamp}.csv"
    shutil.copy2(src, dst)
    man = src.with_suffix(".sources.json")
    if man.exists():
        shutil.copy2(man, dst.with_suffix(".sources.json"))
    return dst


def snapshot_club_reports(season: int, week: int) -> dict:
    import club_reports
    df = club_reports.build(season, week)
    man = json.loads(club_reports.report_path(season, week).with_suffix(".sources.json").read_text())
    failed = sorted(t for t, s in man.get("teams", {}).items() if s.get("status") == "failed")
    return _status("club_reports", df.height > 0, rows=df.height,
                   pending=len(man.get("pending_teams", [])), failed_hosts=failed,
                   error=None if df.height else "no club report rows (none posted yet, or every host failed)")


def snapshot_subvertadown(season: int, week: int) -> dict:
    import subvertadown
    rows = subvertadown.fetch(season, week)
    return _status("subvertadown", True, rows=len(rows))


def snapshot_firstdown(season: int, week: int) -> dict:
    import firstdown
    got = firstdown.import_saved(season, week)
    if got is None:
        return _status("firstdown", False, manual=True,
                       error="no saved First Down page for this week (manual save only; no fetcher by design)")
    return _status("firstdown", True, rows=len(got.get("rows", [])))


def snapshot(season: int, week: int, local: bool = False, schedule: dict | None = None,
             sources: tuple | None = None, season_type: str | None = "regular") -> list[dict]:
    """Run every source for this place (or just `sources`); one status each, never raises.
    CI never runs the local-only sources, whatever `sources` says. Outside the
    regular season nothing is fetched and nothing is required."""
    allowed = LOCAL_SOURCES if local else CI_SOURCES
    todo = [s for s in (sources or allowed) if s in allowed]
    if season_type != "regular":
        label = "offseason" if season_type in ("off", "post", None) else "preseason" if season_type == "pre" else str(season_type)
        return [{"source": src, "ok": False, "skipped": True, "required": False, "at": now_iso(),
                 "error": None, "note": f"{label}: {src.upper() if src == 'ecr' else src} not expected "
                                        f"(Sleeper season_type={season_type})"} for src in todo]
    out = []
    for src in todo:
        try:
            if src == "ecr":
                out.append(snapshot_ecr(season, week, schedule=schedule, archive=local))
            elif src == "club_reports":
                out.append(snapshot_club_reports(season, week))
            elif src == "subvertadown":
                out.append(snapshot_subvertadown(season, week))
            elif src == "firstdown":
                out.append(snapshot_firstdown(season, week))
        except Exception as e:  # noqa: BLE001 - per-source failure is reported, not fatal here
            out.append(_status(src, False, error=f"{type(e).__name__}: {str(e)[:300]}"))
    return out


def required_failures(statuses: list[dict]) -> list[dict]:
    return [s for s in statuses if s.get("required") and not s.get("ok")]


def summary_lines(statuses: list[dict], github: bool = False) -> list[str]:
    """Human lines; with github=True optional failures become ::warning:: and
    required ones ::error:: annotations (no secrets: errors carry no keys)."""
    out = []
    for s in statuses:
        if s.get("skipped"):
            out.append(f"{s['source']}: skipped - {s.get('note')}")
            continue
        if s.get("ok"):
            what = (f"ratings week {s.get('rows')}" if s["source"] == "nfelo"
                    else f"{s.get('rows', '?')} rows{', ' + s['provider'] if s.get('provider') else ''}")
            out.append(f"{s['source']}: ok ({what})")
            continue
        msg = f"{s['source']}: FAILED - {s.get('error')}"
        if github:
            msg = f"::{'error' if s.get('required') else 'warning'} title={s['source']} snapshot::{msg}"
        out.append(msg)
    return out


def write_status(path: str | Path, season: int, week: int, statuses: list[dict]) -> None:
    Path(path).write_text(json.dumps({"season": season, "week": week, "generated_at": now_iso(),
                                      "sources": statuses}, indent=1) + "\n")


def check(path: str | Path, github: bool = False) -> int:
    """0 when every required source was saved; 1 otherwise (prints why)."""
    d = json.loads(Path(path).read_text())
    for line in summary_lines(d["sources"], github=github):
        print(line)
    bad = required_failures(d["sources"])
    if bad:
        print(f"REQUIRED source(s) not saved for {d['season']} week {d['week']}: "
              + ", ".join(s["source"] for s in bad), file=sys.stderr)
        return 1
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot")
    s.add_argument("--season", type=int, default=0)
    s.add_argument("--week", type=int, default=0)
    s.add_argument("--local", action="store_true", help="this machine: add Subvertadown, First Down import, ECR archive")
    s.add_argument("--status-file")
    c = sub.add_parser("check")
    c.add_argument("status_file")
    c.add_argument("--github", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        return check(a.status_file, github=a.github)
    from common import nfl_state
    st = nfl_state()
    season, week = a.season or st["season"], a.week or st["week"]
    statuses = snapshot(season, week, local=a.local)
    for line in summary_lines(statuses):
        print(line)
    if a.status_file:
        write_status(a.status_file, season, week, statuses)
    return 1 if required_failures(statuses) else 0


if __name__ == "__main__":
    sys.exit(main())
