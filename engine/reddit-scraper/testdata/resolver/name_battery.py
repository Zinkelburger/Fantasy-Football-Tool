#!/usr/bin/env python3
"""Generated battery: every pool player's full name written the ways people
write it, each checked to resolve to exactly that player.

    python name_battery.py [--resolver DIR]      # prints form, ok/total

Forms (each counted only over players it applies to):

    as written        "Kenneth Walker"
    spaced initials   "A. J. Brown"            names starting with initials
    no periods        "TJ Hockenson", "Amon-Ra St Brown"   names containing a period
    suffix possessive "Kenneth Walker III's"   players with a known suffix
    curly apostrophe  "Ja’Marr Chase’s"        every player, possessive with ’
    hyphen as space   "Jaxon Smith Njigba"     hyphenated names
    all caps          "JOSH ALLEN"
    all lower         "josh allen"

A form passes when the confident mentions in "I like <form> this week." are
exactly {player}. test_resolve_names.NameForms.test_battery_floor holds the
floors below.
"""
import argparse
import importlib
import importlib.util
import pathlib
import re
import sys

SUFFIX_TEXT = {"jr": "Jr.", "sr": "Sr.", "ii": "II", "iii": "III", "iv": "IV", "v": "V"}
UNCERTAIN = ("review", "ambiguous", "default", "rejected", "gated")
INITIALS = re.compile(r"^(?:[A-Z]\.){2,}$|^[A-Z]{2}$")
SUFFIX_RE = re.compile(r"\s+(?:Jr\.?|Sr\.?|II|III|IV|V)$")

# Measured 2026-11-30 after the fixes (see RESULTS.md); a drop below these
# fails the test.
FLOOR = {"as written": 1.0, "spaced initials": 1.0, "no periods": 1.0,
         "suffix possessive": 1.0, "curly apostrophe": 1.0, "hyphen as space": 1.0,
         "all caps": 1.0, "all lower": 0.99}


def forms(p):
    name = p.player_name
    first = name.split()[0]
    out = {"as written": name, "all caps": name.upper(), "all lower": name.lower(),
           "curly apostrophe": name.replace("'", "’") + "’s"}
    if INITIALS.match(first):
        letters = [c for c in first if c.isalpha()]
        out["spaced initials"] = " ".join(f"{c}." for c in letters) + name[len(first):]
    if "." in name:
        out["no periods"] = name.replace(".", "")
    suffix = SUFFIX_RE.search(name)
    true = getattr(p, "_true_suffix", "")
    if suffix:
        out["suffix possessive"] = name + "'s"
    elif true:
        out["suffix possessive"] = f"{name} {SUFFIX_TEXT[true]}'s"
    if "-" in name:
        out["hyphen as space"] = name.replace("-", " ")
    return out


def run(players, aliases, keys, cap, defaults, firsts, R=None, show=0):
    R = R or importlib.import_module("resolve_names")
    counts, misses = {}, []
    for p in players:
        if str(p.player_depth or "").startswith("DST"):
            continue
        for form, text in forms(p).items():
            ms = R.scan(f"I like {text} this week.", aliases, keys, cap_required=cap,
                        defaults=defaults, first_names=firsts)
            got = {m.player.player_name for m in ms if m.tier not in UNCERTAIN}
            ok, total = counts.get(form, (0, 0))
            hit = got == {p.player_name}
            counts[form] = (ok + hit, total + 1)
            if not hit and len(misses) < show:
                misses.append((form, text, sorted(got)))
    if show:
        for m in misses:
            print("  miss", m)
    return counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--resolver", default=str(pathlib.Path(__file__).resolve().parents[2]))
    ap.add_argument("--show", type=int, default=0)
    args = ap.parse_args()
    sys.path.insert(0, args.resolver)
    sys.path.insert(1, str(pathlib.Path(__file__).resolve().parents[2]))
    R = importlib.import_module("resolve_names")
    pool = R.load_pool(str(pathlib.Path(args.resolver) / "combined_with_depth.csv"))
    players = pool[0]
    if not any(hasattr(p, "_true_suffix") for p in players):
        # an older resolver: give it the same suffix knowledge so the forms match
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
        cur = importlib.util.spec_from_file_location(
            "cur_rn", pathlib.Path(__file__).resolve().parents[2] / "resolve_names.py")
        mod = importlib.util.module_from_spec(cur)
        cur.loader.exec_module(mod)
        known = mod.depth_suffixes()
        for p in players:
            s = known.get(mod._key(p.player_name))
            if s and len(s) == 1:
                p._true_suffix = next(iter(s))
    for form, (ok, total) in run(*pool, R=R, show=args.show).items():
        print(f"{form:18s} {ok:4d}/{total:<4d} {ok / total:6.1%}")


if __name__ == "__main__":
    main()
