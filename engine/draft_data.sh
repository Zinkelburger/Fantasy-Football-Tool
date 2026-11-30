#!/usr/bin/env bash
# Draft-morning data pipeline, one command, in dependency order:
#   ranks -> league settings -> position rooms -> bundle -> preflight
# Every step after the first reads the board the first one wrote, and the
# room files carry that board's sha256, so the 4-5 week staleness of 2026
# (rooms Aug 5, board Sep 6) cannot recur unnoticed.
#
#   engine/draft_data.sh               # fetches ranks (network) and reads ESPN
#   engine/draft_data.sh --offline     # no rank fetch; preflight args follow, e.g.
#   engine/draft_data.sh --offline --no-espn --allow-unknown --no-ai
# Every argument after --offline goes to the ESPN league read and to the
# preflight (--team-asof also to build_data.py). Any failing step stops the
# script with a non-zero exit, including a failed ESPN read: pass --no-espn
# to run without ESPN on purpose. Otherwise the exit status is the preflight's.
# DRAFT_PY overrides the interpreter (tests).
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${DRAFT_PY:-.venv-league-sim/bin/python}"
case "$PY" in /*) ;; *) PY="$PWD/$PY" ;; esac
if [[ "${1:-}" == "--offline" ]]; then
  shift
else
  "$PY" engine/update_ranks.py
fi
build_args=()
no_espn=0
prev=""
for a in "$@"; do
  case "$a" in
    --no-espn) no_espn=1 ;;
    --team-asof=*) build_args+=("$a") ;;
  esac
  if [[ "$prev" == "--team-asof" ]]; then build_args+=(--team-asof "$a"); fi
  prev="$a"
done
if [[ "$no_espn" == 0 ]]; then
  # A failed read exits non-zero here (set -e): the morning must not go on
  # with yesterday's (or last season's) data/draft_league.json silently.
  "$PY" engine/draft_preflight.py --league-only "$@"
fi
(cd engine/league-sim && "$PY" analysis/position_room.py)
"$PY" webapp/build_data.py ${build_args[@]+"${build_args[@]}"}
exec "$PY" engine/draft_preflight.py --no-write-league "$@"
