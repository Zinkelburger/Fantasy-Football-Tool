"""The scheduled workflows, checked offline: step order, permissions, and the
failure-issue step run against a fake `gh` (fixed wording, no secret, one issue
per failure streak)."""
from __future__ import annotations

import os
import re
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WF = REPO / ".github" / "workflows"


def steps(text: str) -> list[dict]:
    """Minimal parser for this repo's workflow steps: name, if, run block."""
    out, cur, in_run, run_indent = [], None, False, 0
    for line in text.splitlines():
        m = re.match(r"^(\s*)- (name|uses|run): ?(.*)$", line)
        if m and (cur is None or len(m.group(1)) <= cur["indent"]):
            cur = {"indent": len(m.group(1)), m.group(2): m.group(3), "run": None}
            out.append(cur)
            in_run = m.group(2) == "run" and m.group(3) == "|"
            if in_run:
                cur["run"], run_indent = "", None
            continue
        if cur is None:
            continue
        if in_run:
            if line.strip() == "":
                cur["run"] += "\n"
                continue
            ind = len(line) - len(line.lstrip())
            if run_indent is None:
                run_indent = ind
            if ind >= run_indent:
                cur["run"] += line[run_indent:] + "\n"
                continue
            in_run = False
        k = re.match(r"^\s+(if|id|run|working-directory): ?(.*)$", line)
        if k:
            if k.group(1) == "run" and k.group(2) == "|":
                in_run, cur["run"], run_indent = True, "", None
            else:
                cur[k.group(1)] = k.group(2)
    return out


def step(text, name):
    return next(s for s in steps(text) if s.get("name") == name)


class FakeGh:
    """A `gh` on PATH that logs its argv and answers `issue list`."""

    def __init__(self, tmp: Path, open_issue: str = ""):
        self.log = tmp / "gh.log"
        gh = tmp / "gh"
        gh.write_text("#!/usr/bin/env bash\n"
                      f"printf '%s\\x1f' \"$@\" >> {self.log}\nprintf '\\n' >> {self.log}\n"
                      f"if [ \"$1 $2\" = 'issue list' ]; then echo '{open_issue}'; fi\n")
        gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
        self.dir = tmp

    def calls(self) -> list[list[str]]:
        if not self.log.exists():
            return []
        return [ln.split("\x1f")[:-1] for ln in self.log.read_text().splitlines() if ln]


def run_step(script: str, gh: FakeGh, extra_env: dict | None = None) -> subprocess.CompletedProcess:
    env = {"PATH": f"{gh.dir}:{os.environ['PATH']}", "GH_TOKEN": "ghs_faketoken",
           "GITHUB_REPOSITORY": "owner/repo", "GITHUB_REPOSITORY_OWNER": "owner",
           "RUN_URL": "https://github.com/owner/repo/actions/runs/1",
           "FANTASYPROS_API_KEY": "sk-should-never-appear", **(extra_env or {})}
    return subprocess.run(["bash", "-euo", "pipefail", "-c", script], env=env, capture_output=True,
                          text=True, timeout=30)


class Weekly(unittest.TestCase):
    text = (WF / "weekly.yml").read_text()

    def test_import_check_runs_before_the_build(self):
        names = [s.get("name") for s in steps(self.text)]
        self.assertLess(names.index("Every imported module is committed"), names.index("Build the week"))
        self.assertIn("test_imports", step(self.text, "Every imported module is committed")["run"])
        self.assertIn("requirements.txt", step(self.text, "Install the weekly engine")["run"])

    def test_permissions_and_conditions(self):
        self.assertRegex(self.text, r"(?m)^permissions:\n  contents: write\n  issues: write")
        self.assertEqual(step(self.text, "Open or update the build-failure issue")["if"], "failure()")
        self.assertEqual(step(self.text, "Close the build-failure issue after a good build")["if"], "success()")

    def test_missing_ecr_commits_data_then_fails_the_run(self):
        build = step(self.text, "Build the week")["run"]
        self.assertIn("--status-file", build)
        names = [s.get("name") for s in steps(self.text)]
        self.assertLess(names.index("Commit if anything moved"), names.index("Every required weekly source was saved"))
        self.assertIn("weekly_sources.py check", step(self.text, "Every required weekly source was saved")["run"])
        # exit 3 passes the build step, anything else fails it
        for code, ok in ((0, True), (3, True), (1, False), (4, False)):
            script = build.replace('python engine/weekly/build_week.py --status-file "$RUNNER_TEMP/sources.json"',
                                   f"(exit {code})")
            with tempfile.TemporaryDirectory() as d:
                out = Path(d) / "out"
                r = subprocess.run(["bash", "-eo", "pipefail", "-c", script], capture_output=True, text=True,
                                   env={"PATH": os.environ["PATH"], "GITHUB_OUTPUT": str(out)})
                self.assertEqual(r.returncode == 0, ok, code)
                self.assertEqual(out.read_text().strip(), f"code={code}")

    def test_failure_step_opens_one_issue_with_fixed_wording_and_no_secret(self):
        script = step(self.text, "Open or update the build-failure issue")["run"]
        self.assertNotIn("secrets.", script)
        with tempfile.TemporaryDirectory() as d:
            gh = FakeGh(Path(d))
            r = run_step(script, gh)
            self.assertEqual(r.returncode, 0, r.stderr)
            calls = gh.calls()
        self.assertEqual(calls[0][:2], ["issue", "list"])
        create = calls[1]
        self.assertEqual(create[:2], ["issue", "create"])
        title = create[create.index("--title") + 1]
        body = create[create.index("--body") + 1]
        self.assertEqual(title, "weekly build failing")
        self.assertIn("https://github.com/owner/repo/actions/runs/1", body)
        self.assertIn("cc @owner", body)
        for secret in ("sk-should-never-appear", "ghs_faketoken"):
            self.assertNotIn(secret, " ".join(sum(calls, [])))
        # fixed wording: nothing but the date and run URL varies
        fixed = re.sub(r"\d{4}-\d{2}-\d{2}", "DATE", body)
        self.assertTrue(fixed.startswith("The scheduled weekly data build failed on DATE: https://"))

    def test_an_open_issue_gets_a_comment_not_a_second_issue(self):
        script = step(self.text, "Open or update the build-failure issue")["run"]
        with tempfile.TemporaryDirectory() as d:
            gh = FakeGh(Path(d), open_issue="7")
            self.assertEqual(run_step(script, gh).returncode, 0)
            calls = gh.calls()
        self.assertEqual(calls[1][:3], ["issue", "comment", "7"])
        self.assertFalse(any(c[:2] == ["issue", "create"] for c in calls))

    def test_success_closes_the_open_issue(self):
        script = step(self.text, "Close the build-failure issue after a good build")["run"]
        with tempfile.TemporaryDirectory() as d:
            gh = FakeGh(Path(d), open_issue="7")
            self.assertEqual(run_step(script, gh).returncode, 0)
            self.assertEqual(gh.calls()[1][:3], ["issue", "close", "7"])
            (Path(d) / "none").mkdir()
            gh2 = FakeGh(Path(d) / "none")             # no open issue: nothing to close
            self.assertEqual(run_step(script, gh2).returncode, 0)
            self.assertEqual([c[:2] for c in gh2.calls()], [["issue", "list"]])


class Weather(unittest.TestCase):
    text = (WF / "weather.yml").read_text()

    def test_runs_every_two_hours_in_season_and_reports_failure(self):
        self.assertIn('cron: "23 */2 * 9-12,1 *"', self.text)
        self.assertIn("python engine/weather/archive.py", self.text)
        self.assertEqual(step(self.text, "Open or update the weather-archive failure issue")["if"], "failure()")
        script = step(self.text, "Open or update the weather-archive failure issue")["run"]
        with tempfile.TemporaryDirectory() as d:
            gh = FakeGh(Path(d))
            self.assertEqual(run_step(script, gh).returncode, 0)
            create = gh.calls()[1]
        self.assertEqual(create[create.index("--title") + 1], "weather archive failing")


class TestWorkflow(unittest.TestCase):
    def test_test_workflow_runs_import_check_gate_and_weather_tests(self):
        text = (WF / "test.yml").read_text()
        self.assertIn("test_imports", text)
        # The gate and weather suites run through `npm test`, whose unit step
        # is tests/run_python_suites.py: check both links of that chain.
        self.assertIn("npm test", text)
        pkg = (WF.parents[1] / "package.json").read_text()
        self.assertIn("tests/run_python_suites.py", pkg)
        suites = (WF.parents[1] / "tests" / "run_python_suites.py").read_text()
        self.assertIn("engine/weekly/schedule", suites)
        self.assertIn("engine/weather", suites)
        # The Reddit suites need pandas, which is not a weekly-engine dependency.
        self.assertIn("engine/reddit-scraper/requirements.txt", text)


if __name__ == "__main__":
    unittest.main()
