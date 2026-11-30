#!/usr/bin/env python3
"""Rebuild fixtures/board_2026_std.json from the board as of the 2026 draft.

The owner drafted on 2026-09-06 at 13:30 UTC with the bundle of commit
84bc6ab (FFC ADP fetched 2026-09-06 03:53 UTC, sample through 09-05). The
first replay fixture was trimmed from a bundle built on 09-11, five days
AFTER the draft, so its prices knew picks that had not happened yet. This
script takes the draft-day inputs out of git (read-only `git archive`) and
runs today's webapp/build_data.py build_bundle() on them, so the fixture is
the draft-day board priced and team-resolved by the current rules.

    .venv-league-sim/bin/python webapp/fixtures/build_board_2026.py

Needs the commit in local history; it changes nothing in the repository
except the fixture file.
"""
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "webapp"))
import build_data  # noqa: E402

COMMIT = "84bc6ab"
PATHS = ["data/ranks", "data/notes", "engine/league-sim/data/market"]
OUT = os.path.join(HERE, "board_2026_std.json")
KEEP = ("name", "team", "pos", "bye", "rank", "rankNum", "adp", "espn", "sleeper", "price", "priceSrc",
        "priceFallback", "teamSrc", "teamAsof", "teamBoard", "teamConflict", "gPrev", "room")


def main():
    blob = subprocess.run(["git", "-C", REPO, "archive", "--format=tar", COMMIT, *PATHS],
                          check=True, capture_output=True).stdout
    with tempfile.TemporaryDirectory() as root:
        with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
            tar.extractall(root, filter="data")
        os.environ.setdefault("SOURCE_DATE_EPOCH", "")
        os.environ.pop("SOURCE_DATE_EPOCH")
        _, data = build_data.build_bundle(root, None, quiet=True)
    players = [{k: p[k] for k in KEEP if k in p} for p in data["formats"]["STD"]]
    src = data["rankSources"]
    out = {
        "about": (f"Standard-scoring board as of the 2026 draft (2026-09-06 13:30 UTC): the inputs of commit {COMMIT} "
                  f"(FFC ADP fetched {src.get('fetched_at')}, sample {src['formats']['standard']['start_date']} to "
                  f"{src['formats']['standard']['end_date']}), run through today's webapp/build_data.py by "
                  "webapp/fixtures/build_board_2026.py. No marks (removed 2026-11-30). Rules are NOT copied: the replay "
                  "reads data/draft_rules.json, so a rule change shows up as a snapshot diff."),
        "sourceCommit": COMMIT,
        "contentHash": data["build"]["contentHash"],
        "generatedAt": data["generatedAt"],
        "rankSources": src,
        "prevSeason": data.get("prevSeason"),
        "players": players,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    print(f"wrote {OUT}: {len(players)} STD players, inputs as of {data['generatedAt']}")


if __name__ == "__main__":
    main()
