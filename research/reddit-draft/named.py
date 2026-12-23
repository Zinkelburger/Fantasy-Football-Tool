"""The files with real names, for people: local/<year>/player_files.md, by draft price.   named.py 2025 2026"""
import re
import sys

import sim
from check_files import files

SAY = {"ready": "ready", "doubt": "DOUBT for week 1", "out_short": "OUT 1-3 games", "out_long": "OUT 4+ games", "unknown": "health unknown", "lead": "leads", "lead_split": "leads, shares", "even_split": "even split", "second": "second man", "depth": "depth"}
for y in map(int, sys.argv[1:]):
    row, F, out = sim.ids(y)[1], files(y), []
    for c in sorted(F, key=lambda c: row[c]["price"]):
        q, r = F[c], row[c]

        def t(s, r=r):
            s = re.sub(r"\[M(\d+)\]", lambda m: r["mates"][int(m[1]) - 1] if 0 < int(m[1]) <= len(r["mates"]) else "a team-mate", s)
            return s.replace("[P]", r["name"]).replace("[Q]", "another player").replace("[T]", "another team")
        role = "role unknown" if q["role"] == "unknown" else SAY[q["role"]]
        out.append(f"## {r['name']}, {r['pos']} {r['team']}, price {r['price']:.0f}: {SAY[q['avail']]}; {role} (trust {q['trust']}/3)\n"
                   f"- **Health:** {t(q['avail_note'])}\n- **Job:** {t(q['role_note'])}\n" + "".join(f"- {t(u['say'])}\n" for u in q["usage"]) +
                   f"- **Room:** {t(q['room'])}\n- **If right:** {t(q['if_right'])}\n- **If wrong:** {t(q['if_wrong'])}\n")
    (sim.L / str(y) / "player_files.md").write_text(f"# Player files, summer {y}, from Reddit up to the day before the season\n\n" + "\n".join(out))
    print(y, len(out), "players ->", sim.L / str(y) / "player_files.md")
