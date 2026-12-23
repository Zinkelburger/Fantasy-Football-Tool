"""Single lines, shuffled over players, for readers who must not recognise anybody.

    ../../.venv-league-sim/bin/python lines.py 2023 10           # local/2023/lines/b00.tsv ..., rows.json: 48 a player
    ../../.venv-league-sim/bin/python lines.py 2023 5 --eyes     # local/2023/eyes/: where eyewitnesses write, not in the first set

Eyewitnesses are hard to find by words (28 of 74 in 2022) and easy by place: comments in team subreddits under
posts about a camp day or a preseason game, plus the few a word search finds elsewhere. At most 40 a player.
"""
import json
import random
import re
import sys

import units as U

y, files, eyes = int(sys.argv[1]), int(sys.argv[2]), "--eyes" in sys.argv
EYE = re.compile(r"\bI (?:was|went|got to|just got|attended|sat|saw|watched|am at)\b.{0,80}\b(?:camp|practice|stadium|session|game|there|scrimmage|person|live)|\b(?:I was|we were|been) there\b|"
                 r"\b(?:at|from|to|attended) (?:the )?(?:training )?(?:camp|practice|scrimmage)\b.{0,30}\b(?:today|yesterday|this (?:morning|week)|last (?:week|night))|\bin person\b|"
                 r"\bwatching (?:him|practice|the game|live|camp)\b|\b(?:rewatched|just watched|watched (?:the|every|all|his|both|their))\b|"
                 r"\b(?:looked|looks|was) (?:really |very |so |pretty |damn |super )?(?:good|great|bad|sharp|slow|fast|explosive|awful|terrible|rough|quick|shaky|smooth)\b.{0,60}\b(?:today|tonight|yesterday|last night|out there)|"
                 r"\bon that (?:play|drive|throw|route|catch)\b", re.I)
PLACE = re.compile(r"preseason|pre-season|game thread|post ?game|training camp|practice|\bcamp\b|scrimmage|\bday \d", re.I)
DID = re.compile(r"look|play|catch|caught|drop|throw|threw|route|\brun|\bran\b|snap|\breps?\b|sideline|first team|starter|limp", re.I)
N, d = U.Names(y), U.LOCAL / str(y)
refs, rows, seen = json.loads((d / "refs.json").read_text()), [], set()
pool = json.loads((U.LOCAL / f"units_{y}.json").read_text())[0] if eyes else {}
for k, r in refs.items():
    me = N.rx[k]
    if eyes:
        had = {(u["id"], u["text"][:60]) for u in r["items"]}
        got = [u for u in pool.get(k, ()) if u["kind"] != "POST" and len(u["text"]) >= 50 and (u["id"], u["text"][:60]) not in had
               and (EYE.search(u["text"]) or PLACE.search(u["title"]) and DID.search(u["text"]) and u["sub"] not in ("nfl", "fantasyfootball", "DynastyFF"))]
        got.sort(key=lambda u: (not EYE.search(u["text"]), u["id"]))      # by id: no order in time or votes
        r["items"] = got[:40]
    rx = re.compile(me["any"].pattern + "|" + me["sur"].pattern)
    for u in r["items"]:
        if u["kind"] == "POST":          # titles were labelled this way in research/reddit-summer
            continue
        text = N.hide(U.window(u["text"], rx), k)
        text = re.sub(r"\[M\d+\](?:, \[M\d+\]){4,}", "[M1] and others", text)
        if len(re.sub(r"\[\w+\]|\W", "", text)) < 25 or (u["id"], k, text[:60]) in seen:
            continue
        seen.add((u["id"], k, text[:60]))
        place = {"fantasyfootball": "fantasy", "DynastyFF": "fantasy", "nfl": "nfl"}.get(u["sub"], "team")
        on = "" if u["kind"] == "POST" else f"(on: {N.hide(u['title'], k)[:90]}) "
        rows.append(dict(key=k, id=u["id"], kind=u["kind"], sub=u["sub"], day=u["day"], up=u["up"], drawn=bool(u.get("drawn")), pos=r["pos"], place=place, masked=(on + text).replace("\t", " ")))
random.Random(y * 7 + eyes).shuffle(rows)
out = d / ("eyes" if eyes else "lines")
out.mkdir(exist_ok=True)
for f in out.glob("b*.tsv"):
    f.unlink()
for b in range(files):
    (out / f"b{b:02}.tsv").write_text("".join(f"{i}\t{rows[i]['pos']}\t{rows[i]['place']}\t{rows[i]['masked']}\n" for i in range(b, len(rows), files)), encoding="utf-8")
(out / "rows.json").write_text(json.dumps(rows, ensure_ascii=False))
print(y, len(rows), "lines,", files, "files of", len(rows) // files, "chars a file", sum(len(r["masked"]) for r in rows) // files)
