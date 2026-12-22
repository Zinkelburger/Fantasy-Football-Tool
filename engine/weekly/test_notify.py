"""notify.py: refuses guessable ntfy topics and never sends roster detail over ntfy."""
from __future__ import annotations

import io
import secrets
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import notify

GOOD = "Q7f-k2LmZp9xR4tYw8NbVc3HsJd6Ga1E"   # 32 chars, random-looking (test value only)

LINT = {"week": 12, "phase": "sun", "verdict": "FAIL",
        "hard": [{"code": "OFFICIAL_OUT", "name": "Zed Testplayer", "fix": {"move": "start Bo Bench"}}],
        "soft": [{"code": "Q_STARTER", "name": "Al Questionable"}],
        "unknown": [{"code": "STATUS_UNKNOWN", "name": "Cy Unknown"}],
        "fix_token": "tok-abc123"}


class Topic(unittest.TestCase):
    def test_refuses_short_default_and_guessable_topics(self):
        for bad in ("", "ff", "fantasy", "alerts", "a" * 40, "ff-weekly-" + "x1" * 20,
                    "my fantasy topic with spaces 12345", "abcdefghijklmnopqrstuvwxyz12345"):
            with self.subTest(topic=bad):
                self.assertIsNotNone(notify.topic_problem(bad))

    def test_accepts_generated_topics(self):
        for _ in range(20):   # what the docstring tells the owner to run
            tok = secrets.token_urlsafe(32)
            if not any(w in tok.lower() for w in notify.GUESSABLE):
                self.assertIsNone(notify.topic_problem(tok))
        self.assertIsNone(notify.topic_problem(GOOD))

    def test_environment_is_not_read_for_the_topic(self):
        # Real file reading, no mocked loader: the .env value wins over the shell,
        # and a topic only in the shell is not used at all.
        other = "Zz9-Yy8Xx7Ww6Vv5Uu4Tt3Ss2Rr1Qq0Pp"
        with tempfile.TemporaryDirectory() as d:
            env_file = Path(d) / ".env"
            env_file.write_text(f"ESPN_S2=x\nNTFY_TOPIC={GOOD}\n")
            with mock.patch.dict("os.environ", {"NTFY_TOPIC": other, "NTFY_SERVER": "https://evil.example"}), \
                    mock.patch.object(notify, "ENV_FILE", env_file):
                self.assertEqual(notify._ntfy_target(), (("https://ntfy.sh", GOOD), None))
                env_file.write_text("ESPN_S2=x\n")
                self.assertEqual(notify._ntfy_target(), (None, None))

    def test_guessable_word_is_refused_even_when_long_and_varied(self):
        base = "Q7k2LmZp9xR4tYw8NbVc3HsJd6Ga1E"
        self.assertIsNone(notify.topic_problem(base + "xyzw"))
        for word in ("fantasy", "football", "lineup", "alerts", "topic"):
            with self.subTest(word=word):
                t = base + word
                self.assertGreaterEqual(len(t), notify.MIN_TOPIC_LEN)
                self.assertEqual(notify.topic_problem(t), "NTFY_TOPIC contains a guessable word")
                self.assertEqual(notify.topic_problem(base[:10] + word.upper() + base[10:]),
                                 "NTFY_TOPIC contains a guessable word")

    def test_private_blocked_words_come_from_the_env_file(self):
        topic = "Q7k2LmZp9xR4tYw8NbVc3HsJd6Ga1E" + "MyLeague"
        self.assertIsNone(notify._ntfy_target({"NTFY_TOPIC": topic})[1])
        self.assertEqual(notify._ntfy_target({"NTFY_TOPIC": topic, "NTFY_BLOCKED_WORDS": "other, myleague"}),
                         (None, "NTFY_TOPIC contains a guessable word"))

    def test_http_server_refused(self):
        target, why = notify._ntfy_target({"NTFY_TOPIC": GOOD, "NTFY_SERVER": "http://ntfy.sh"})
        self.assertIsNone(target)
        self.assertIn("https", why)


class Pattern(unittest.TestCase):
    def test_patterned_topics_are_refused(self):
        base = "Q7f-k2LmZp9xR4tYw8NbVc3HsJd6Ga1E"
        for bad in (base[:12] + "12345" + base[12:], base[:12] + "RRRRR" + base[12:],
                    base[:12] + "vwxyz" + base[12:], base[:12] + "54321" + base[12:],
                    "Qz7mK2pX9wR4" * 3, "abcdefghijklmnopqrstuvwxyz0123456789"):
            with self.subTest(topic=bad):
                self.assertIn("patterned", notify.topic_problem(bad))

    def test_keyboard_rows_alternation_and_login_name_are_refused(self):
        base = "Q7f-k2LmZp9xR4tYw8NbVc3HsJd6Ga1E"
        for ins, why in (("qwerty", "keyboard row"), ("ASDFGH", "keyboard row"), ("hgfdsa", "keyboard row"),
                         ("zxcvbn", "keyboard row"), ("ababab", "alternates"), ("121212", "alternates"),
                         ("xyzxyzxyz", "alternates"), ("k9Qmk9Qmk9Qm", "alternates")):
            with self.subTest(insert=ins):
                self.assertIn(why, notify.topic_problem(base[:12] + ins + base[12:], logins=set()))
        for ok in ("abab", "1212", "qwer"):                      # too short to be a pattern
            self.assertIsNone(notify.topic_problem(base[:12] + ok + base[12:], logins=set()), ok)
        self.assertEqual(notify.topic_problem(base[:12] + "Ownername" + base[12:], logins={"ownername"}),
                         "NTFY_TOPIC contains the login name")
        self.assertIsNone(notify.topic_problem(base, logins={"ownername"}))

    def test_login_name_comes_from_this_machine(self):
        with mock.patch.dict("os.environ", {"USER": "someowner", "LOGNAME": "someowner"}):
            self.assertIn("someowner", notify.login_names())
            self.assertIn("login name", notify.topic_problem("Q7f-k2LmZp9xSomeOwnerR4tYw8NbVc3HsJd6"))

    def test_normal_random_topics_pass(self):
        import random
        import string
        r = random.Random(20261130)
        urlsafe = string.ascii_letters + string.digits + "-_"
        topics = ["".join(r.choice(urlsafe) for _ in range(43)) for _ in range(20000)]
        rejected = [t for t in topics if notify.topic_problem(t, logins=set())]
        self.assertLessEqual(len(rejected), 2)            # measured: 4 in 200,000 seeded, 0 in 100,000 real
        self.assertIsNone(notify.topic_problem("Q7f-k2LmZp9xR4tYw8NbVc3HsJd6Ga1E"))
        self.assertIsNone(notify._pattern("aB3-xY9_kL2mN8pQ4rS7tU1vW6zC5dE0fG"))  # 4-runs are fine


class Send(unittest.TestCase):
    def _send(self, env, fn):
        posted = []

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=0):
            posted.append(req)
            return Resp()
        out = io.StringIO()
        with mock.patch.object(notify.shutil, "which", return_value=None), \
                mock.patch.object(notify.urllib.request, "urlopen", fake_urlopen), redirect_stdout(out):
            used = fn()
        return used, posted, out.getvalue()

    def test_bad_topic_is_refused_loudly_and_nothing_is_posted(self):
        used, posted, out = self._send({}, lambda: notify.send("t", "b", env={"NTFY_TOPIC": "ff"}))
        self.assertEqual((used, posted), ([], []))
        self.assertIn("ntfy NOT sent", out)
        self.assertNotIn("NTFY_TOPIC=ff", out)

    def test_lint_notice_sends_counts_only_over_ntfy(self):
        used, posted, out = self._send({}, lambda: notify.lint_notice(LINT, env={"NTFY_TOPIC": GOOD}))
        self.assertEqual(used, ["ntfy"])
        body = posted[0].data.decode()
        for secret in ("Zed Testplayer", "Bo Bench", "Al Questionable", "Cy Unknown", "tok-abc123"):
            self.assertNotIn(secret, body)
            self.assertNotIn(secret, posted[0].get_header("Title"))
        self.assertIn("1 to fix, 1 warning(s), 1 unknown", body)
        self.assertIn("Zed Testplayer", out)          # the local journal keeps the detail
        self.assertNotIn(GOOD, out)                    # the topic is never printed

    def test_thursday_only_pass_says_so_in_title_and_body(self):
        res = {"week": 13, "phase": "thu", "verdict": "PASS", "hard": [], "soft": [], "unknown": [],
               "scope": "PASS for Thursday's game(s) only; 8 Sun/Mon starter(s) not yet checked (their "
                        "reports are not out): this is not a verdict for the week",
               "unchecked": [{"name": "Zed Testplayer", "kickoff_et": "Sun 13:00"}] * 8}
        used, posted, out = self._send({}, lambda: notify.lint_notice(res, env={"NTFY_TOPIC": GOOD}))
        title = posted[0].get_header("Title")
        self.assertEqual(title, "FF lint week 13 [thu]: PASS (Thursday game(s) only)")
        body = posted[0].data.decode()
        self.assertTrue(body.startswith("Thursday game(s) only; the rest of the lineup is not checked yet "
                                        "(8 later starter(s))."))
        self.assertNotIn("Zed Testplayer", body)
        self.assertIn("The rest of the lineup is NOT checked yet: 8 later starter(s).", out)
        self.assertIn("nothing to fix in Thursday's game(s)", out)
        self.assertNotIn("\nnothing to fix\n", out + "\n")

    def test_full_week_pass_is_unchanged(self):
        res = {"week": 13, "phase": "sun", "verdict": "PASS", "hard": [], "soft": [], "unknown": [],
               "scope": None, "unchecked": []}
        used, posted, out = self._send({}, lambda: notify.lint_notice(res, env={"NTFY_TOPIC": GOOD}))
        self.assertEqual(posted[0].get_header("Title"), "FF lint week 13 [sun]: PASS")
        self.assertIn("nothing to fix", out)
        self.assertNotIn("Thursday", out + posted[0].data.decode())

    def test_plain_send_defaults_to_a_generic_ntfy_body(self):
        used, posted, _ = self._send({}, lambda: notify.send(
            "FF Tuesday digest week 12", "UNGUARDED (ESPN app) wk12: +Zed Testplayer", env={"NTFY_TOPIC": GOOD}))
        self.assertEqual(posted[0].data.decode(), notify.PUBLIC_FOOTER)


if __name__ == "__main__":
    unittest.main()
