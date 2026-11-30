"""Draft-time FFC and ESPN ADP for 2020-2025, for the board-price arms.

Parsed with research/adp-source/adp_source_eval.py (the ADP-source study's
own parser, on its saved raw files: FFC standard JSON with date windows,
and the ESPN column of archived FantasyPros PPR pages; ESPN publishes one
ADP across formats). Nothing is fetched. Writes board_prices.json:
  {year: {key: {"ffc": adp | null, "espn": adp | null}}}
keyed by that script's norm_name (D/STs dropped: the board has none).

  .venv-league-sim/bin/python research/draft_card_backtest/board_prices.py
"""
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[0] / "adp-source" / "adp_source_eval.py"
OUT = HERE / "board_prices.json"


def load_module():
    spec = importlib.util.spec_from_file_location("adp_source_eval", SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    m = load_module()
    src, _, _ = m.build_sources()
    out = {}
    for y, s in src.items():
        keys = (set(s["FFC"]) | set(s["ESPN"]))
        out[str(y)] = {k: {"ffc": s["FFC"].get(k), "espn": s["ESPN"].get(k)}
                       for k in sorted(keys) if not k.startswith("DST:")}
    OUT.write_text(json.dumps(out, indent=0, sort_keys=True))
    for y, d in out.items():
        both = sum(1 for v in d.values() if v["ffc"] is not None and v["espn"] is not None)
        print(y, len(d), "players;", both, "priced by both")


def norm_name(name):
    return load_module().norm_name(name)


if __name__ == "__main__":
    main()
