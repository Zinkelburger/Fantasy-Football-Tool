#!/usr/bin/env bash
# Rerun the whole gate backtest from the repo root: tests, board prices,
# simulations (resumable), analysis, cross-check against webapp/app.js.
#   research/draft_card_backtest/run_all.sh [workers]
set -euo pipefail
cd "$(dirname "$0")/../.."
PY=.venv-league-sim/bin/python
J="${1:-8}"
D=research/draft_card_backtest
$PY -W ignore -m unittest discover -s $D -p 'test_backtest.py'
$PY -W ignore $D/board_prices.py
$PY -W ignore $D/run.py --jobs "$J"
$PY -W ignore $D/run.py --set board --jobs "$J"
$PY -W ignore $D/run.py --arms plain,shipped,rec_FCU,only_F --rooms family,sharp,league --jobs "$J"
$PY -W ignore $D/analyze.py > /dev/null
$PY -W ignore $D/xcheck.py --random 2000
echo "done: $D/out/report.md, $D/out/xcheck_report.json"
