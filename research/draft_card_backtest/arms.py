"""The arms of PREREGISTRATION.md, as gate configurations for card_port."""
from card_port import cfg_of

GATES = {
    "F": dict(fill=True),
    "B": dict(backup="never"),
    "Q": dict(qb_floor=4),
    "D": dict(deadline=6),
    "T": dict(te_gate=(5, 9)),
    "C": dict(caps=True),
    "U": dict(unranked=True),
}
GATE_NAMES = {
    "F": "fill every starting slot (K, D/ST last)",
    "B": "no backup QB/TE first",
    "Q": "no QB before round 4",
    "D": "QB by round 6",
    "T": "TE held before his price, rounds 5-9",
    "C": "roster caps QB2 RB6 WR6 TE2",
    "U": "no unpriced player first",
}
GATE_CLASS = {"F": "legality", "B": "strategy", "Q": "strategy", "D": "strategy",
              "T": "strategy", "C": "safety", "U": "safety"}
# The app's switch ids (data/draft_rules.json 2026-11-30.1).
RULE_ID = {"F": "fill_starting_slots", "B": "no_backup_qb_first+no_backup_te_first",
           "Q": "no_qb_before_round", "D": "qb_by_round", "T": "te_rounds_held_before_price",
           "C": "roster_caps", "U": "unranked_not_first"}
APP_GATE_IDS = {"fill_starting_slots", "no_backup_qb_first", "no_backup_te_first",
                "no_qb_before_round", "qb_by_round", "te_by_round",
                "te_rounds_held_before_price", "roster_caps", "unranked_not_first"}


def combo(letters, **over):
    kw = {}
    for g in letters:
        kw.update(GATES[g])
    kw.update(over)
    return cfg_of(**kw)


ALL = "FBQDTCU"
SHIPPED = "FBQDCU"          # draft_rules.json 2026-11-28.3 and 2026-11-30.1: T off


def build_arms():
    A = {"plain": ("card", cfg_of()), "old_bpa": ("old_bpa", None),
         "shipped": ("card", combo(SHIPPED)), "all": ("card", combo(ALL))}
    for g in ALL:
        A[f"only_{g}"] = ("card", combo(g))
        A[f"all_minus_{g}"] = ("card", combo(ALL.replace(g, "")))
    # the backup gate is two switches since 2026-11-30.1
    A["only_BQ"] = ("card", cfg_of(backup_qb="never"))
    A["only_BT"] = ("card", cfg_of(backup_te="never"))
    A["all_BQ_only"] = ("card", combo(ALL.replace("B", ""), backup_qb="never"))
    A["all_BT_only"] = ("card", combo(ALL.replace("B", ""), backup_te="never"))
    A["all_B_open"] = ("card", combo(ALL, backup="open"))
    A["all_B_r10"] = ("card", combo(ALL, backup=(10, 11)))
    A["all_F_notail"] = ("card", combo(ALL, tail=()))
    A["all_K_price"] = ("card", combo(ALL, k_board=True))
    A["all_tdead_10"] = ("card", combo(ALL, te_deadline=10))
    # added after the results, for the VERDICT's recommended switch set
    # (fill + caps + unpriced); run separately into results_partial/
    A["rec_FCU"] = ("card", combo("FCU"))
    for r in (1, 2, 3, 5, 6):
        A[f"all_qfloor_{r}"] = ("card", combo(ALL, qb_floor=0 if r == 1 else r))
    for r in (5, 7, 8, 10, 12):
        A[f"all_qdead_{r}"] = ("card", combo(ALL, deadline=r))
    return A


ARMS = build_arms()

# Addition of 2026-11-30 (PREREGISTRATION.md change 2): which price orders
# the owner's own board. Plain board order (no gate) and the shipped gates,
# each on FFC alone, ESPN alone, and mean(FFC, ESPN) (whichever exists).
# Seasons with both sources locally: 2020-2025. Run separately
# (run.py --set board), with plain and shipped repeated in the same
# processes so every contrast stays paired.
BOARD_ARMS = {"plain": ARMS["plain"], "shipped": ARMS["shipped"]}
for _src in ("ffc", "espn", "mean"):
    BOARD_ARMS[f"bd_{_src}"] = ("card", cfg_of(board=_src))
    BOARD_ARMS[f"bdS_{_src}"] = ("card", combo(SHIPPED, board=_src))
BOARD_YEARS = list(range(2020, 2026))
BOARD_ROOMS = ("family", "sharp", "league")
