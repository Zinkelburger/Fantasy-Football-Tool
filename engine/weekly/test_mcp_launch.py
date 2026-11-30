"""engine/mcp_launch.sh check: each ff-* server imports with the network blocked."""
from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LAUNCH = REPO / "engine" / "mcp_launch.sh"


def check(*names):
    return subprocess.run([str(LAUNCH), "check", *names], capture_output=True, text=True, timeout=240)


class Check(unittest.TestCase):
    @unittest.skipUnless((REPO / ".venv-league-sim" / "bin" / "python").exists(), "no weekly venv on this machine")
    def test_weekly_and_weather_import_offline(self):
        r = check("weekly", "weather")
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertIn("weekly: ok", r.stderr)
        self.assertIn("weather: ok", r.stderr)
        self.assertIn("imported offline", r.stderr)
        self.assertEqual(r.stdout, "")          # stdout is the MCP channel: keep it clean

    def test_unknown_server_is_a_usage_error(self):
        r = check("nope")
        self.assertEqual(r.returncode, 2)
        self.assertIn("check [name...]", r.stderr)


if __name__ == "__main__":
    unittest.main()
