"""Run the regrade twice into temp dirs with different PYTHONHASHSEED values
and require byte-identical output (md, json and the local-only files).

  .venv-league-sim/bin/python research/season-review-2026/test_determinism.py [--through-week N]

The regrade reads ESPN weekly points from engine/weekly/cache/espn_points/,
a gitignored cache that exists only on the owner's machine (it is never
committed, nor is anything holding per-week lineups). Without it the test
is SKIPPED with the reason and exits 0, so a clean clone and CI stay green;
with it the test runs in full. Exit 1 with a diff when the two runs differ.
Writes nothing in the repo.
"""
import difflib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
ESPN_DIR = REPO / "engine" / "weekly" / "cache" / "espn_points"
EXTRA = []          # extra regrade args from the command line


def cache_missing():
    """Why the test cannot run, or None when the cache is there."""
    if not ESPN_DIR.is_dir():
        return f"{ESPN_DIR.relative_to(REPO)} is absent (gitignored local cache)"
    if not any(ESPN_DIR.glob("2026_wk*_ALL.json")):
        return f"{ESPN_DIR.relative_to(REPO)} holds no 2026 weekly points"
    return None


def run(out, seed, extra):
    env = dict(os.environ, PYTHONHASHSEED=str(seed), PYTHONDONTWRITEBYTECODE="1")
    subprocess.run([sys.executable, str(HERE / "regrade.py"), "--out-dir", str(out),
                    "--date", "2000-01-01", *extra], cwd=REPO, env=env, check=True,
                   stdout=subprocess.DEVNULL)
    return {p.relative_to(out): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}


class Determinism(unittest.TestCase):
    @unittest.skipIf(cache_missing(), f"SKIPPED: {cache_missing()}; the regrade "
                     "needs the owner's ESPN points cache")
    def test_two_runs_byte_identical(self):
        with tempfile.TemporaryDirectory() as t:
            a = run(Path(t) / "a", 1, EXTRA)
            b = run(Path(t) / "b", 12345, EXTRA)
        diffs = []
        for name in sorted(set(a) | set(b)):
            if a.get(name) != b.get(name):
                diffs.append(f"DIFFERS: {name}\n" + "".join(list(difflib.unified_diff(
                    (a.get(name) or b"").decode().splitlines(True),
                    (b.get(name) or b"").decode().splitlines(True),
                    "seed1", "seed12345"))[:40]))
        self.assertEqual(diffs, [], "\n".join(diffs))
        self.assertGreater(len(a), 0)
        print(f"\n{len(a)} files compared, PYTHONHASHSEED 1 vs 12345", file=sys.stderr)


def main():
    EXTRA.extend(sys.argv[1:])
    result = unittest.main(argv=[sys.argv[0]], exit=False, verbosity=2).result
    why = cache_missing()
    if result.wasSuccessful():
        print(f"SKIPPED: {why}" if why else
              "PASS: two regrade runs byte-identical, PYTHONHASHSEED 1 vs 12345")
        return 0
    print("FAIL: the two regrade runs differ (see above)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
