"""Findings index consistency test.

Fails when:
  - a numbered finding has no row in README.md, a row points at a file
    that does not exist, or two findings share a number;
  - the confidence labels in a finding's header paragraph (the first
    paragraph starting "**Confidence") differ from the labels in its
    README row's Confidence cell;
  - either uses a label off the README's scale (High / Medium / Low),
    such as "Medium-High" or "Low-Medium".

Text inside double quotes is ignored, so a note like `it was
"Medium-High"` does not count as a label.

Run from anywhere:
  .venv-league-sim/bin/python engine/league-sim/findings/test_confidence.py
"""
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCALE = ("High", "Medium", "Low")
LABEL = re.compile(r"\b(High|Medium|Low)\b")
COMPOUND = re.compile(r"\b(High|Medium|Low)\s*[-–/]\s*(High|Medium|Low)\b")
ROW = re.compile(r"\|\s*\[(\d+)\]\(([^)]+)\)\s*\|(.*)\|(.*)\|(.*)\|\s*$")
QUOTED = re.compile(r"\"[^\"\n]*\"|“[^”\n]*”")


def unquote(text):
    return QUOTED.sub("", text)


def readme_rows(root=HERE):
    rows = {}
    for line in (root / "README.md").read_text().splitlines():
        m = ROW.match(line)
        if m:
            rows.setdefault(m.group(1), []).append((m.group(2), m.group(5)))
    return rows


def header_confidence(path):
    m = re.search(r"\*\*Confidence[^\n]*(?:\n(?!\n)[^\n]*)*", path.read_text())
    return m.group(0) if m else ""


def labels(text):
    return set(LABEL.findall(unquote(text)))


def problems(root=HERE):
    out = []
    rows = readme_rows(root)
    files = sorted(root.glob("[0-9][0-9]-*.md"))
    nums = [f.name[:2] for f in files]
    for n in sorted({n for n in nums if nums.count(n) > 1}):
        out.append(f"finding number {n} is used by more than one file")
    for n, rs in sorted(rows.items()):
        if len(rs) > 1:
            out.append(f"README has {len(rs)} rows for finding {n}")
        for link, _ in rs:
            if not (root / link).exists():
                out.append(f"README row {n} links to missing {link}")
    for f in files:
        n = f.name[:2]
        if n not in rows:
            out.append(f"{f.name}: no README row")
            continue
        link, cell = rows[n][0]
        if link != f.name:
            out.append(f"README row {n} links {link}, file is {f.name}")
        hdr = header_confidence(f)
        if not hdr:
            out.append(f"{f.name}: no **Confidence header paragraph")
            continue
        for where, text in (("header", hdr), ("README", cell)):
            bad = COMPOUND.findall(unquote(text))
            if bad:
                out.append(f"{f.name}: {where} uses an off-scale label "
                           f"{'-'.join(bad[0])}")
        h, r = labels(hdr), labels(cell)
        if not r:
            out.append(f"{f.name}: README confidence cell has no label")
        if h != r:
            out.append(f"{f.name}: header labels {sorted(h)} != README "
                       f"labels {sorted(r)}")
    return out


class FindingsIndex(unittest.TestCase):
    def test_header_and_readme_agree(self):
        p = problems()
        self.assertEqual(p, [], "\n" + "\n".join(p))

    def test_detects_disagreement(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "01-a.md").write_text("# 01\n\n**Confidence: Medium-High.** x\n")
            (d / "02-b.md").write_text("# 02\n\n**Confidence: High.** x\n")
            (d / "03-c.md").write_text("# 03\n\n**Confidence: Low.** it was \"Medium-High\"\n")
            (d / "README.md").write_text(
                "| [01](01-a.md) | a | data | Medium |\n"
                "| [02](02-b.md) | b | data | Low |\n"
                "| [03](03-c.md) | c | data | Low |\n")
            p = problems(d)
            self.assertTrue(any("01-a.md: header uses" in x for x in p))
            self.assertTrue(any("02-b.md: header labels" in x for x in p))
            self.assertFalse(any("03-c.md" in x for x in p))


if __name__ == "__main__":
    sys.exit(0 if unittest.main(exit=False).result.wasSuccessful() else 1)
