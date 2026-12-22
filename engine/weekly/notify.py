"""Desktop / phone notice for scheduled in-season runs.

Channels, each optional and independent:
  * notify-send (libnotify) when it is installed and a desktop session exists.
    This stays on the machine, so it gets the full text.
  * ntfy, only when NTFY_TOPIC is set in engine/weekly/.env (gitignored). The
    environment is NOT read for the topic: one place to keep it, never in a
    shell profile, a unit file or GitHub. NTFY_SERVER (also .env) defaults to
    https://ntfy.sh and must be https.

ntfy.sh topics are public: anyone who knows or guesses the topic reads every
message. So:
  * a topic that is short, a default ("ff", "fantasy", "alerts", ...), not
    random-looking, containing the login name, or patterned (a repeated unit,
    5 identical or 5 sequential characters such as 12345 or vwxyz, 6 keys of a
    keyboard row such as qwerty or asdfgh, an alternating run such as ababab or 121212)
    is REFUSED: the notice is not sent there, and the refusal
    is printed so the journal shows it. Generate one with
        python3 -c "import secrets; print(secrets.token_urlsafe(32))"
    and put `NTFY_TOPIC=<that>` in engine/weekly/.env;
  * ntfy gets the title and a body with no player names, no lineup and no
    proposal token, just the verdict and counts. A Thursday-only lint says
    "Thursday game(s) only" in the title and that the rest of the lineup is not
    checked yet in the body; it is never sent as a plain PASS. The detail is in the local
    journal (journalctl --user -u ff-inseason-gate -u ff-inseason-tue) and in a
    Claude session.
The topic itself is never printed or logged here.
Always also prints the notice to stdout, so the systemd journal has it.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import urllib.request
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent / ".env"   # engine/weekly/.env, gitignored

MIN_TOPIC_LEN = 32
MIN_DISTINCT_CHARS = 12
TOPIC_CHARS = re.compile(r"^[A-Za-z0-9_-]+$")
# Words people reach for; a topic containing one is guessable whatever its length.
# Five letters or more, so a random 43-character token almost never trips it.
GUESSABLE = ("fantasy", "football", "ffweekly", "ff-weekly", "ff_weekly", "lineup", "alert",
             "notify", "password", "changeme", "example", "topic")
PUBLIC_FOOTER = "Details: local journal or a Claude session (not sent over ntfy)."


PATTERN_RUN = 5   # 5 identical or 5 sequential characters (aaaaa, 12345, edcba)
KEYBOARD_ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm", "1234567890")
KEYBOARD_RUN = 6  # any case; 6 keys keeps random-token false rejections near 1 in a million
# Every 6-key stretch of a keyboard row, both directions (qwerty, asdfgh, hgfdsa, ...).
KEYBOARD_RUNS = tuple(sorted({row[i:i + KEYBOARD_RUN] for fwd in KEYBOARD_ROWS for row in (fwd, fwd[::-1])
                              for i in range(len(row) - KEYBOARD_RUN + 1)}))
# A short unit repeated 3 times in a row anywhere: ababab, 121212, xyzxyzxyz, k9Qmk9Qmk9Qm.
CYCLES = 3


def login_names() -> set[str]:
    """This machine's login name(s), 3+ characters, lowercased (never printed)."""
    import getpass
    import os
    names = {os.environ.get(k) for k in ("USER", "LOGNAME", "USERNAME")}
    try:
        names.add(getpass.getuser())
    except Exception:  # noqa: BLE001
        pass
    return {n.lower() for n in names if n and len(n) >= 3}


def _pattern(topic: str) -> str | None:
    """An obvious pattern a person types and a random token almost never has
    (about 1 in 200,000 for a token_urlsafe(32) topic)."""
    n = len(topic)
    for u in range(1, n // 2 + 1):                      # abcabcabc..., x1x1x1...
        if (topic[:u] * (n // u + 1))[:n] == topic:
            return f"repeats '{topic[:u]}'"
    low = topic.lower()
    if any(k in low for k in KEYBOARD_RUNS):
        return "has a keyboard row"
    for u in range(2, 5):                               # period 2-4, three cycles in a row
        for i in range(n - u * CYCLES + 1):
            chunk = topic[i:i + u]
            if len(set(chunk)) > 1 and topic[i:i + u * CYCLES] == chunk * CYCLES:
                return "alternates a short pattern"
    same = up = down = 1
    for a, b in zip(topic, topic[1:]):
        same = same + 1 if a == b else 1
        seq = (a.isdigit() and b.isdigit()) or (a.isalpha() and b.isalpha() and a.islower() == b.islower())
        up = up + 1 if seq and ord(b) - ord(a) == 1 else 1
        down = down + 1 if seq and ord(a) - ord(b) == 1 else 1
        if max(same, up, down) >= PATTERN_RUN:
            return "has a run of identical or sequential characters"
    return None


def topic_problem(topic: str | None, logins: set[str] | None = None,
                  private_words: str = "") -> str | None:
    """Why this ntfy topic must not be used, or None when it is acceptable.
    `logins` defaults to this machine's login name(s). `private_words` is a
    comma-separated list (NTFY_BLOCKED_WORDS in .env) of words that would be
    guessable here but do not belong in a public repo, such as a league name."""
    if not topic:
        return "NTFY_TOPIC is not set in engine/weekly/.env"
    if len(topic) < MIN_TOPIC_LEN:
        return f"NTFY_TOPIC is shorter than {MIN_TOPIC_LEN} characters (guessable)"
    if not TOPIC_CHARS.match(topic):
        return "NTFY_TOPIC may contain only letters, digits, '-' and '_'"
    if len(set(topic)) < MIN_DISTINCT_CHARS:
        return "NTFY_TOPIC does not look random (too few distinct characters)"
    low = topic.lower()
    private = [w.strip().lower() for w in private_words.split(",") if w.strip()]
    if any(w in low for w in (*GUESSABLE, *private)):
        return "NTFY_TOPIC contains a guessable word"
    if any(name in low for name in (login_names() if logins is None else logins)):
        return "NTFY_TOPIC contains the login name"
    pat = _pattern(topic)
    if pat:
        return f"NTFY_TOPIC is patterned ({pat}); generate a random one"
    return None


def env_file_values(path: Path | None = None) -> dict:
    """KEY=value lines of engine/weekly/.env, and nothing else: unlike
    common.load_env, the process environment never overrides them, so a shell
    variable cannot redirect notices to another topic."""
    path = ENV_FILE if path is None else path
    out: dict[str, str] = {}
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.strip()
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def _ntfy_target(env: dict | None = None) -> tuple[tuple[str, str] | None, str | None]:
    """((server, topic) or None, refusal reason or None). Reads the .env file only."""
    env = env_file_values() if env is None else env
    topic = env.get("NTFY_TOPIC")
    if not topic:
        return None, None                      # not configured: silent, not an error
    why = topic_problem(topic, private_words=env.get("NTFY_BLOCKED_WORDS", ""))
    if why:
        return None, why
    server = (env.get("NTFY_SERVER") or "https://ntfy.sh").rstrip("/")
    if not server.startswith("https://"):
        return None, "NTFY_SERVER must be an https:// URL"
    return (server, topic), None


def send(title: str, body: str, urgent: bool = False, public_body: str | None = None,
         env: dict | None = None) -> list[str]:
    """Returns the channels that accepted the notice (never the topic itself).

    `body` goes to stdout and the local desktop. ntfy gets `public_body`
    (callers pass counts only), or, when it is None, the title plus a pointer
    to the local detail: a caller that forgets cannot leak roster text."""
    print(f"[notice] {title}\n{body}")
    used = []
    if shutil.which("notify-send"):
        try:
            subprocess.run(["notify-send", "-u", "critical" if urgent else "normal", "-a", "ff-weekly",
                            title, body], timeout=10, check=False, capture_output=True)
            used.append("notify-send")
        except Exception:  # noqa: BLE001 - a missing desktop session is fine
            pass
    target, refused = _ntfy_target(env)
    if refused:
        print(f"[notice] ntfy NOT sent: {refused}. Generate a topic with "
              "python3 -c \"import secrets; print(secrets.token_urlsafe(32))\" "
              "and set NTFY_TOPIC in engine/weekly/.env")
    if target:
        server, topic = target
        text = public_body if public_body is not None else PUBLIC_FOOTER
        req = urllib.request.Request(f"{server}/{topic}", data=text.encode(), method="POST",
                                     headers={"Title": title.encode("ascii", "replace").decode(),
                                              "Priority": "high" if urgent else "default",
                                              "Tags": "football"})
        try:
            with urllib.request.urlopen(req, timeout=15):
                used.append("ntfy")
        except Exception as e:  # noqa: BLE001
            print(f"[notice] ntfy delivery failed ({type(e).__name__})")
    return used


def lint_notice(res: dict, env: dict | None = None) -> list[str]:
    """One notice per lint run. PASS is still sent: silence must mean 'did not run'.
    The local body names players and the fix token; the ntfy body has counts only."""
    unchecked = res.get("unchecked") or []
    partial = bool(res.get("scope") or unchecked)
    title = f"FF lint week {res['week']} [{res['phase']}]: {res['verdict']}"
    if partial:
        # A Thursday-only verdict is not a verdict for the week (guards.lint 'scope').
        title += " (Thursday game(s) only)"
    lines = []
    if partial:
        lines.append(f"SCOPE: {res.get('scope') or 'Thursday game(s) only'}")
        lines.append(f"The rest of the lineup is NOT checked yet: {len(unchecked)} later starter(s).")
    if res.get("error"):
        lines.append(f"ERROR: {res['error'][:200]}")
    for f in res.get("hard", []):
        fix = (f.get("fix") or {}).get("move") or ""
        lines.append(f"HARD {f['code']} {f.get('name') or ''} -> {fix}")
    for f in res.get("soft", []):
        lines.append(f"WARN {f['code']} {f.get('name') or ''}".rstrip())
    if res.get("unknown"):
        lines.append(f"UNKNOWN: {len(res['unknown'])} item(s) (not a pass)")
    if res.get("fix_token"):
        lines.append(f"fix token {res['fix_token']} (approve in a Claude session before apply_lineup)")
    public = (("Thursday game(s) only; the rest of the lineup is not checked yet "
               f"({len(unchecked)} later starter(s)). " if partial else "")
              + f"{len(res.get('hard', []))} to fix, {len(res.get('soft', []))} warning(s), "
              f"{len(res.get('unknown', []))} unknown" + ("; the run errored" if res.get("error") else "")
              + f". Run lineup_lint(week={res['week']}) in a Claude session. {PUBLIC_FOOTER}")
    clean = "nothing to fix in Thursday's game(s)" if partial else "nothing to fix"
    body = "\n".join(lines + ([clean] if not (res.get("hard") or res.get("soft") or res.get("unknown")
                                             or res.get("error")) else []))
    return send(title, body, urgent=res["verdict"] in ("FAIL", "ERROR"), public_body=public, env=env)
