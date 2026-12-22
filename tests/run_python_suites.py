#!/usr/bin/env python3
"""Every Python test suite `npm test` (and so CI) runs, in one place.

Runs each suite with `python -m unittest discover`, keeps going after a
failure, prints one line per suite with its test count, and exits 1 if
any suite failed. The interpreter is $FF_PY if set, else the repo's
.venv-league-sim/bin/python when it exists (local runs: the suites need
polars, numpy and pandas), else the python running this file (CI, which
pip-installs the dependencies).

    python3 tests/run_python_suites.py
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUITES = [
    # (directory, pattern)
    ("webapp", "test_*.py"),
    ("engine", "test_update_ranks.py"),
    ("engine", "test_draft_*.py"),
    ("engine", "test_player_briefs.py"),                    # the rebuild of the 2026 file skips without the feed cache
    ("site", "test_build_site.py"),
    ("engine/league-sim/analysis", "test_*.py"),            # position_room, year_rollover
    ("engine/league-sim/findings", "test_*.py"),            # confidence labels
    ("engine/weekly", "test_*.py"),
    ("engine/weekly/schedule", "test_*.py"),
    ("engine/weather", "test_*.py"),
    ("engine/reddit-scraper", "test_gems.py"),
    ("engine/reddit-scraper", "test_reports.py"),
    ("engine/reddit-scraper", "test_backfill.py"),
    ("engine/reddit-scraper", "test_research.py"),
    ("engine/reddit-scraper", "test_resolve_names.py"),
    ("engine/reddit-scraper", "test_real_names.py"),        # corpus and ranking checks skip without the local files
    ("engine/youtube", "test_*.py"),
    ("research/draft_card_backtest", "test_backtest.py"),   # ~35 s; the full backtest is run_all.sh, not here
    ("research/opportunity-score", "test_advanced_evaluation.py"),
]
# Plain scripts that exit 0/1 (not unittest modules).
SCRIPTS = [
    "research/season-review-2026/test_determinism.py",       # regrade twice, byte-identical (~20 s)
]
# test_*.py files deliberately not run (git ls-files '*test_*.py', archive/ aside):
#   research/kicker_prediction/test_injury_access.py   a network walkthrough script, no tests
#   research/opportunity-score/test_advanced_models.py a research experiment over 2022-25 data, no tests
#   research/backup-prediction/f_test_validation.py    an F-test analysis script (scipy, sklearn), no tests


def interpreter():
    if os.environ.get("FF_PY"):
        return os.environ["FF_PY"]
    venv = os.path.join(ROOT, ".venv-league-sim", "bin", "python")
    return venv if os.access(venv, os.X_OK) else sys.executable


def main():
    py = interpreter()
    print(f"python: {py}")
    failed = []
    for d, pattern in SUITES:
        if not os.path.isdir(os.path.join(ROOT, d)):
            print(f"MISSING  {d}/{pattern}")
            failed.append(f"{d}/{pattern}")
            continue
        r = subprocess.run([py, "-m", "unittest", "discover", "-s", d, "-p", pattern],
                           cwd=ROOT, capture_output=True, text=True)
        out = r.stdout + r.stderr
        ran = re.findall(r"^Ran (\d+) tests?", out, re.M)
        status = (re.findall(r"^(OK.*|FAILED.*)$", out, re.M) or ["no result"])[-1]
        label = "ok      " if r.returncode == 0 else "FAILED  "
        print(f"{label}{d}/{pattern}: {ran[-1] if ran else '?'} tests, {status}")
        if r.returncode != 0:
            failed.append(f"{d}/{pattern}")
            for line in out.splitlines():
                if line.startswith(("FAIL:", "ERROR:")):
                    print(f"          {line}")
    for script in SCRIPTS:
        r = subprocess.run([py, script], cwd=ROOT, capture_output=True, text=True)
        last = ((r.stdout + r.stderr).strip().splitlines() or ["no output"])[-1]
        print(f"{'ok      ' if r.returncode == 0 else 'FAILED  '}{script}: {last}")
        if r.returncode != 0:
            failed.append(script)
    if failed:
        print(f"{len(failed)} suite(s) failed: {', '.join(failed)}")
        return 1
    print("all Python suites passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
