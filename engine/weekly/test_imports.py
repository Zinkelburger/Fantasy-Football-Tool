"""Every module the scheduled build, the MCP servers, the timers and the tests
import must be importable AND committed (tracked, or staged with `git add`:
`git ls-files` lists the index, so staging the files for one commit is enough).

Why: build_week.py (committed) started importing team_strength.py while that
file was still uncommitted. Local builds worked, CI checked out without it, and
the scheduled weekly build failed eight times in a row (2026-10-31 to
2026-11-24) with ModuleNotFoundError and no alert. This test fails the moment a
tracked file imports an untracked or missing sibling, naming both files. It
runs first in the weekly workflow (before the build) and in the test workflow.

Covered directories: engine/weekly, engine/weekly/schedule (the kickoff gate),
engine/weather (its modules import engine/weekly ones too) and site/ (the
weekly workflow runs site/build_site.py, which imports engine/ modules). Also: every
script a tracked workflow runs (`python path/to/x.py`) must be tracked.

Committing the listed files is what turns it green; do not skip or weaken
this test to get there.
"""
from __future__ import annotations

import ast
import importlib
import importlib.util
import re
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
# directory -> where its bare imports resolve, in order (its own dir first).
SEARCH = {
    HERE: [HERE, HERE / "schedule"],      # inseason.py imports schedule/kickoff_gate
    HERE / "schedule": [HERE / "schedule", HERE],
    REPO / "engine" / "weather": [REPO / "engine" / "weather", HERE],
    # weekly.yml runs site/build_site.py, which imports engine/draft_board.py
    # and site/test_build_site.py imports build_deploy.py from the repo root
    REPO / "site": [REPO / "site", REPO / "engine", REPO],
}
ENTRY_POINTS = ["build_week", "mcp_server", "lineup_lint", "inseason", "season_log", "weekly_sources"]
WORKFLOWS = REPO / ".github" / "workflows"


def _imported_names(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module.split(".")[0])
    return names


def resolve(name: str, dirs: list[Path]) -> Path | None:
    for d in dirs:
        if (d / f"{name}.py").exists():
            return d / f"{name}.py"
    return None


def sibling_imports(path: Path, dirs: list[Path] | None = None) -> dict[str, Path | None]:
    """{name: file} for repo modules imported anywhere in the file (nested
    imports too). A name with no file here and no installed package maps to
    None: on a fresh checkout that is exactly the missing uncommitted file."""
    dirs = dirs or SEARCH.get(path.parent, [path.parent])
    out = {}
    for n in _imported_names(path):
        f = resolve(n, dirs)
        if f:
            out[n] = f
            continue
        if n in sys.stdlib_module_names:
            continue
        try:
            found = importlib.util.find_spec(n) is not None
        except (ImportError, ValueError):
            found = False
        if not found:
            out[n] = None
    return out


def tracked_files() -> set[Path] | None:
    """Absolute paths of every file in the git index, or None outside a checkout."""
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True,
                             text=True, timeout=20, check=True).stdout.split("\0")
    except Exception:  # noqa: BLE001 - not a checkout (tarball): skip the tracked check
        return None
    return {(REPO / p).resolve() for p in out if p}


def workflow_scripts(text: str) -> set[str]:
    """Repo-relative .py paths a workflow runs with python/python3."""
    return set(re.findall(r"\bpython3?\s+(?:-\S+\s+)*([\w./-]+\.py)\b", text))


def _rel(p: Path) -> str:
    return str(p.resolve().relative_to(REPO))


class Imports(unittest.TestCase):
    def test_tracked_modules_import_only_tracked_siblings(self):
        tracked = tracked_files()
        if tracked is None:
            self.skipTest("not a git checkout: cannot tell tracked from untracked files")
        problems = []
        for d, dirs in SEARCH.items():
            for path in sorted(d.glob("*.py")):
                if path.resolve() not in tracked:
                    continue
                for name, f in sorted(sibling_imports(path, dirs).items()):
                    if f is None:
                        problems.append(f"{_rel(path)} imports {name}, which is missing and not installed")
                    elif f.resolve() not in tracked:
                        problems.append(f"{_rel(path)} imports {name}, but {_rel(f)} is untracked in git: "
                                        "commit it with the importer")
        self.assertEqual(problems, [], "\n" + "\n".join(problems)
                         + "\nA fresh checkout (CI, the scheduled weekly build) fails with "
                           "ModuleNotFoundError. Committing the listed files turns this test green.")

    def test_tracked_workflows_run_only_tracked_scripts(self):
        tracked = tracked_files()
        if tracked is None:
            self.skipTest("not a git checkout")
        problems = []
        for wf in sorted(WORKFLOWS.glob("*.yml")):
            if wf.resolve() not in tracked:
                continue
            for script in sorted(workflow_scripts(wf.read_text())):
                p = (REPO / script).resolve()
                if p not in tracked:
                    problems.append(f"{_rel(wf)} runs {script}, which is "
                                    f"{'untracked' if p.exists() else 'missing'} in git")
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def test_workflow_script_pattern(self):
        self.assertEqual(workflow_scripts("run: python engine/weekly/build_week.py --x\n"
                                          "  python3 -m unittest -v x\n  python3 site/build_site.py"),
                         {"engine/weekly/build_week.py", "site/build_site.py"})

    def test_entry_points_and_their_siblings_import(self):
        names = set(ENTRY_POINTS)
        for e in ENTRY_POINTS:
            if (HERE / f"{e}.py").exists():
                names |= set(sibling_imports(HERE / f"{e}.py"))
        # Run from the repo root as a file path (python -m unittest engine/weekly/test_imports.py)
        # engine/weekly is not on sys.path, and every sibling would look missing.
        if str(HERE) not in sys.path:
            sys.path.insert(0, str(HERE))
        if str(HERE / "schedule") not in sys.path:
            sys.path.append(str(HERE / "schedule"))
        for name in sorted(names):
            with self.subTest(module=name):
                if resolve(name, SEARCH[HERE]) is None:
                    self.fail(f"{name} is imported by an entry point but no engine/weekly(/schedule)/{name}.py exists")
                importlib.import_module(name)


if __name__ == "__main__":
    unittest.main()
