"""Rerunnable 2026 season regrade. One entry point for all six sections.

Run from the repo root:
  .venv-league-sim/bin/python research/season-review-2026/regrade.py [--through-week N]

Default N is the latest week with ESPN points in the local cache. Writes
research/season-review-2026/output/regrade_2026_wk01-<NN>_<YYYY-MM-DD>.md
and a matching .json, then prints the markdown. A section whose inputs
are missing reports "cannot grade: <file>" and the rest still run.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import OUT_DIR, REPO, MissingData, cannot, latest_espn_week  # noqa: E402
import grade_dst  # noqa: E402
import grade_injuries  # noqa: E402
import grade_lineups  # noqa: E402
import grade_marks  # noqa: E402
import grade_momentum  # noqa: E402
import grade_wr_archetypes  # noqa: E402

SECTIONS = [
    ("marks", "1. Frozen draft-day marks vs same-ADP neighbours", grade_marks),
    ("b11_wr_archetypes", "2. Backlog B11: findings 08–10 WR archetypes (provisional)",
     grade_wr_archetypes),
    ("finding15_momentum", "3. Finding 15: late-season momentum, in-season analogue",
     grade_momentum),
    ("finding21_injuries", "4. Finding 21: Questionable play rate and strength",
     grade_injuries),
    ("finding27_dst", "5. Finding 27: D/ST vs opponent implied total", grade_dst),
    ("lineups_ecr_rule", "6. Lineups vs the higher-consensus-rank rule", grade_lineups),
]


def git_sha():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO,
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def jsonable(o):
    if isinstance(o, dict):
        return {str(k): jsonable(v) for k, v in o.items()}
    if isinstance(o, (set, frozenset)):
        return [jsonable(v) for v in sorted(o, key=repr)]
    if isinstance(o, (list, tuple)):
        return [jsonable(v) for v in o]
    if isinstance(o, float):
        return round(o, 4)
    return o


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--through-week", type=int, default=None,
                    help="last week to grade (default: latest week with ESPN points)")
    ap.add_argument("--date", default=None, help="date stamp for output names (YYYY-MM-DD)")
    ap.add_argument("--no-write", action="store_true", help="print only")
    ap.add_argument("--out-dir", default=None,
                    help="output directory (default research/season-review-2026/output)")
    a = ap.parse_args(argv)
    n = a.through_week or latest_espn_week()
    if not n:
        print("cannot grade: no ESPN points in engine/weekly/cache/espn_points/", file=sys.stderr)
        return 1
    day = a.date or dt.date.today().isoformat()
    md = [f"# 2026 season regrade, weeks 1–{n}",
          "",
          f"Generated {day} by `research/season-review-2026/regrade.py --through-week {n}` "
          f"at commit {git_sha() or 'unknown'} (working tree may differ). Frozen marks: "
          f"commit 84bc6ab via `freeze_draftday_marks.py`. Rates carry Wilson 95% intervals; "
          f"residuals and correlations carry bootstrap 95% intervals. Point gaps are not win "
          f"probabilities." + (" **Provisional: the regular season ends at week 17.**"
                               if n < 17 else "")]
    out = dict(season=2026, through_week=n, generated=day, commit=git_sha(), sections={})
    local = {}
    for key, title, mod in SECTIONS:
        md += ["", f"## {title}", ""]
        try:
            res = mod.run(n)
            text, data = res[0], res[1]
            if len(res) > 2 and res[2]:
                local[key] = res[2]
            md.append(text)
            out["sections"][key] = dict(status="ok", **data)
        except MissingData as e:
            md.append(cannot(f"missing {e}"))
            out["sections"][key] = dict(status="cannot grade", missing=str(e))
        except Exception as e:  # degrade, never crash the whole regrade
            traceback.print_exc(file=sys.stderr)
            md.append(cannot(f"section failed: {type(e).__name__}: {e}"))
            out["sections"][key] = dict(status="error", error=f"{type(e).__name__}: {e}")
    text = "\n".join(md) + "\n"
    if not a.no_write:
        od = Path(a.out_dir) if a.out_dir else OUT_DIR
        od.mkdir(parents=True, exist_ok=True)
        name = f"regrade_2026_wk01-{n:02d}_{day}"
        (od / f"{name}.md").write_text(text)
        (od / f"{name}.json").write_text(json.dumps(jsonable(out), indent=1) + "\n")
        # Owner lineup detail: local only (output/local/ is gitignored).
        if local:
            ld = od / "local"
            ld.mkdir(exist_ok=True)
            for key, v in local.items():
                (ld / f"{name}_{key}.md").write_text(v["md"])
                (ld / f"{name}_{key}.json").write_text(
                    json.dumps(jsonable(v["data"]), indent=1) + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
