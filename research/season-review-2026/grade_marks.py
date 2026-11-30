"""Section 1: frozen draft-day marks against same-ADP neighbours.

Claim checked: a buy mark means the player should beat unmarked players
drafted around him; a fade mark means he should fall short of them.

Inputs: the frozen marks and STD board (commit 84bc6ab via
freeze_draftday_marks.py) and ESPN standard points weeks 1..N.
"""
from __future__ import annotations

import csv
import statistics as st
from collections import defaultdict

from common import (BOARD_CSV, MARKS_CSV, MissingData, boot_ci, espn_weekly_points,
                    fci, fmt, need, norm, rel, table, wilson, espn_file)

WINDOWS = (6, 12, 24)
MAIN_WINDOW = 12
MIN_NEIGHBOURS = 3
UNMARKED_ADP_CAP = 200  # the reviewer's coin-flip reference cut


def load_inputs():
    need(MARKS_CSV)
    need(BOARD_CSV)
    marks = defaultdict(list)
    with MARKS_CSV.open() as f:
        for r in csv.DictReader(f):
            marks[r["name"]].append(dict(f=int(r["finding"]), dir=r["dir"], note=r["note"]))
    board = []
    with BOARD_CSV.open() as f:
        for r in csv.DictReader(f):
            board.append(r)
    return marks, board


def build_rows(marks, board, weeks):
    pts, _, missing = espn_weekly_points(weeks)
    if not pts:
        raise MissingData(rel(espn_file(weeks[0])) + " (no ESPN points files)")
    rows = []
    for p in board:
        try:
            adp = float(p["adp_ffc"])
        except (TypeError, ValueError):
            continue
        if p["pos"] in ("K", "DST", "D/ST"):
            continue
        k = (norm(p["name"]), p["pos"])
        wk = pts.get(k, {})
        played = [v for v in wk.values() if v is not None]
        rows.append(dict(name=p["name"], pos=p["pos"], team=p["team"], adp=adp,
                         pts=float(sum(played)), weeks_with_score=len(played), found=bool(wk),
                         marks=marks.get(p["name"], [])))
    return rows, missing


def baseline(r, rows, window):
    nb = [o["pts"] for o in rows if o["pos"] == r["pos"] and not o["marks"]
          and abs(o["adp"] - r["adp"]) <= window and o["name"] != r["name"]]
    return (st.mean(nb), len(nb)) if len(nb) >= MIN_NEIGHBOURS else (None, len(nb))


def hit(direction, resid):
    if direction == "buy":
        return resid > 0
    if direction == "fade":
        return resid < 0
    return None


def summarize(resids, direction):
    n = len(resids)
    out = dict(n=n)
    if not n:
        return out
    if direction in ("buy", "fade"):
        k = sum(hit(direction, x) for x in resids)
        out.update(hits=k, share=k / n, wilson=wilson(k, n))
    out.update(mean=st.mean(resids), mean_ci=boot_ci(resids, st.mean),
               median=st.median(resids), median_ci=boot_ci(resids, st.median))
    return out


def grade_window(rows, window):
    res = defaultdict(list)
    detail = []
    unscored = []
    for r in rows:
        if not r["marks"]:
            continue
        b, nn = baseline(r, rows, window)
        for m in r["marks"]:
            if b is None:
                unscored.append(dict(name=r["name"], finding=m["f"], dir=m["dir"],
                                     neighbours=nn))
                continue
            resid = r["pts"] - b
            res[(m["f"], m["dir"])].append(resid)
            res[("ALL", m["dir"])].append(resid)
            detail.append(dict(finding=m["f"], dir=m["dir"], name=r["name"], pos=r["pos"],
                               team=r["team"], adp_ffc=r["adp"], pts=r["pts"],
                               weeks_with_score=r["weeks_with_score"], found_in_espn=r["found"],
                               baseline=round(b, 2), neighbours=nn,
                               resid=round(resid, 2), hit=hit(m["dir"], resid)))
    groups = {f"{f}|{d}": summarize(v, d) for (f, d), v in res.items()}
    for u in unscored:
        for key in (f"{u['finding']}|{u['dir']}", f"ALL|{u['dir']}"):
            groups.setdefault(key, dict(n=0))
            groups[key]["unscored"] = groups[key].get("unscored", 0) + 1
    unm = []
    for r in rows:
        if r["marks"] or r["adp"] > UNMARKED_ADP_CAP:
            continue
        b, _ = baseline(r, rows, window)
        if b is not None:
            unm.append(r["pts"] - b)
    k = sum(x > 0 for x in unm)
    coin = dict(n=len(unm), above=k, share=k / len(unm) if unm else None,
                wilson=wilson(k, len(unm)),
                median=st.median(unm) if unm else None)
    return groups, detail, coin, unscored


def order_key(key):
    f, d = key.split("|")
    return (f == "ALL", int(f) if f != "ALL" else 0, d)


def run(through_week: int):
    marks, board = load_inputs()
    weeks = list(range(1, through_week + 1))
    rows, missing = build_rows(marks, board, weeks)
    on_board = {r["name"] for r in rows}
    off_board = sorted(n for n in marks if n not in on_board)
    both = sorted(n for n, ms in marks.items()
                  if {"buy", "fade"} <= {m["dir"] for m in ms})
    not_found = sorted(r["name"] for r in rows if not r["found"] and r["adp"] <= 192)

    data = dict(weeks=weeks, missing_weeks=missing, windows={},
                marks_total=sum(len(v) for v in marks.values()),
                marked_players=len(marks), off_board_marked=off_board,
                both_buy_and_fade=both, board_rows_priced=len(rows),
                board_not_in_espn=not_found)
    md = []
    md.append(f"Outcome: ESPN standard points, weeks 1–{through_week}, summed over games "
              f"with a score (a player absent from ESPN's pool counts 0). Board: FFC "
              f"12-team standard ADP (`adp_ffc`), {len(rows)} priced non-K/DST rows. "
              f"Baseline: mean of unmarked same-position board players within ±{MAIN_WINDOW} "
              f"picks (≥{MIN_NEIGHBOURS} neighbours). 'Unmarked' excludes players with any "
              f"mark, watch included. Counts are per mark, so one player can appear under "
              f"several findings and marks are not independent.")
    if missing:
        md.append(f"\nMissing ESPN weeks (treated as no score): {missing}")
    md.append(f"\nFrozen record: {data['marks_total']} marks on {len(marks)} players; "
              f"{len(off_board)} marked players are on the STD board with no FFC ADP "
              f"and cannot be graded: {', '.join(off_board)}.")
    if not_found:
        md.append(f"Board players (ADP ≤192) not found in ESPN files, scored 0: "
                  f"{', '.join(not_found)}.")

    for window in WINDOWS:
        groups, detail, coin, unscored = grade_window(rows, window)
        data["windows"][str(window)] = dict(groups=groups, coin_flip=coin,
                                            unscored=unscored, detail=detail)

    g = data["windows"][str(MAIN_WINDOW)]
    hdr = ["Finding", "Dir", "n scored", "Not scored (<3 nbrs)", "Went the marked way", "Share [Wilson 95%]",
           "Mean resid [boot 95%]", "Median resid [boot 95%]"]
    trs = []
    for key in sorted(g["groups"], key=order_key):
        s = g["groups"][key]
        f, d = key.split("|")
        trs.append([f, d, s["n"], s.get("unscored", 0), s.get("hits", "—"),
                    (f"{fmt(s['share'], pct=True)} {fci(s['wilson'], pct=True)}"
                     if "share" in s else "—"),
                    (f"{fmt(s['mean'])} {fci(s['mean_ci'])}" if s.get("n") else "—"),
                    (f"{fmt(s['median'])} {fci(s['median_ci'])}" if s.get("n") else "—")])
    md.append(f"\n**±{MAIN_WINDOW} picks (main)**\n")
    md.append(table(hdr, trs))
    c = g["coin_flip"]
    md.append(f"\nCoin-flip reference: unmarked players (ADP ≤{UNMARKED_ADP_CAP}) against "
              f"their own unmarked neighbours: n={c['n']}, {c['above']} above "
              f"({fmt(c['share'], pct=True)} {fci(c['wilson'], pct=True)}), median "
              f"{fmt(c['median'])}. A few big seasons pull a neighbour mean up, so this "
              f"reference can sit below 50%; read buy and fade shares against it.")
    if g["unscored"]:
        nsc = len(g["detail"])
        nun = len(g["unscored"])
        md.append(f"\n{nun} of {nun + nsc} priced marks have fewer than {MIN_NEIGHBOURS} "
                  f"unmarked same-position neighbours within ±{MAIN_WINDOW} picks and are not "
                  f"scored (marks cluster, so whole price bands can be marked). Groups with no "
                  f"scorable mark show n scored = 0.")

    # Players carrying both a buy and a fade sit in both pools: show both ways.
    bset = set(both)
    bw = []
    for d in ("buy", "fade"):
        inc = [x["resid"] for x in g["detail"] if x["dir"] == d]
        exc = [x["resid"] for x in g["detail"] if x["dir"] == d and x["name"] not in bset]
        si, se = summarize(inc, d), summarize(exc, d)
        data.setdefault("both_ways", {})[d] = dict(included=si, excluded=se)
        for lab, sm in (("included", si), ("excluded", se)):
            bw.append([d, lab, sm["n"], sm.get("hits", 0),
                       f"{fmt(sm.get('share'), pct=True)} {fci(sm.get('wilson'), pct=True)}",
                       f"{fmt(sm.get('median'))} {fci(sm.get('median_ci'))}" if sm["n"] else "—"])
    md.append(f"\n**Players with both a buy and a fade** ({len(both)} players) count in both "
              f"pools above. Excluding them from both:\n")
    md.append(table(["Dir", "Both-mark players", "n scored", "Went the marked way",
                     "Share [Wilson 95%]", "Median resid [boot 95%]"], bw))

    # Coverage: every frozen mark, scored or why not (main window).
    pos_of = {p["name"]: p["pos"] for p in board}
    adp_ok = {r["name"] for r in rows}
    scored_k = defaultdict(int)
    for x in g["detail"]:
        scored_k[(x["finding"], x["dir"], x["pos"])] += 1
    few_k = defaultdict(int)
    for u in g["unscored"]:
        few_k[(u["finding"], u["dir"], pos_of.get(u["name"], "?"))] += 1
    all_k = defaultdict(int)
    noadp_k = defaultdict(int)
    for name in sorted(marks):
        for m in marks[name]:
            k = (m["f"], m["dir"], pos_of.get(name, "?"))
            all_k[k] += 1
            if name not in adp_ok:
                noadp_k[k] += 1
    cov = []
    for k in sorted(all_k):
        cov.append(dict(finding=k[0], dir=k[1], pos=k[2], marks=all_k[k],
                        scored=scored_k[k], no_ffc_adp=noadp_k[k],
                        too_few_neighbours=few_k[k]))
    data["coverage"] = cov
    tot = {c: sum(x[c] for x in cov) for c in ("marks", "scored", "no_ffc_adp",
                                                "too_few_neighbours")}
    md.append(f"\n**Coverage at ±{MAIN_WINDOW}: {tot['scored']} of {tot['marks']} frozen marks "
              f"are scored.** {tot['no_ffc_adp']} sit on players with no FFC ADP (cannot be "
              f"placed on the board); {tot['too_few_neighbours']} have fewer than "
              f"{MIN_NEIGHBOURS} unmarked same-position neighbours. Unscored marks are not "
              f"graded; the results above describe only the scored subset.\n")
    md.append(table(["Finding", "Dir", "Pos", "Marks", "Scored", "No FFC ADP",
                     f"<{MIN_NEIGHBOURS} unmarked nbrs"],
                    [[c["finding"], c["dir"], c["pos"], c["marks"], c["scored"],
                      c["no_ffc_adp"], c["too_few_neighbours"]] for c in cov]
                    + [["all", "", "", tot["marks"], tot["scored"], tot["no_ffc_adp"],
                        tot["too_few_neighbours"]]]))
    bypos = defaultdict(lambda: [0, 0])
    for c in cov:
        bypos[c["pos"]][0] += c["marks"]
        bypos[c["pos"]][1] += c["scored"]
    md.append("\nScored by position: " + "; ".join(
        f"{p_} {v[1]}/{v[0]}" for p_, v in sorted(bypos.items())) + ".")

    md.append("\n**Sensitivity: window width** (ALL buys / ALL fades / coin flip)\n")
    srows = []
    for window in WINDOWS:
        gw = data["windows"][str(window)]
        b = gw["groups"].get("ALL|buy", {"n": 0})
        fd = gw["groups"].get("ALL|fade", {"n": 0})
        cf = gw["coin_flip"]
        srows.append([f"±{window}",
                      f"{b.get('hits', 0)}/{b['n']} {fci(b.get('wilson'), pct=True)}, "
                      f"median {fmt(b.get('median'))}",
                      f"{fd.get('hits', 0)}/{fd['n']} {fci(fd.get('wilson'), pct=True)}, "
                      f"median {fmt(fd.get('median'))}",
                      f"{cf['above']}/{cf['n']} {fci(cf['wilson'], pct=True)}"])
    md.append(table(["Window", "Buys beat baseline", "Fades fell short",
                     "Unmarked above own baseline"], srows))
    md.append(f"\nPlayers carrying both a buy and a fade ({len(both)}): {', '.join(both)}.")
    md.append("\nWider windows score more marks but compare against players further from "
              "the marked player's price; the JSON has coverage only for the main window.")
    md.append("\nPer-player detail for every window is in the JSON (`marks.windows.<w>.detail`).")
    return "\n".join(md), data
