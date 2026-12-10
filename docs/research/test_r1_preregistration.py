#!/usr/bin/env python3
"""Identity checks for the arm commits `r1-preregistration.md` registers (#427).

NOT part of the shipped suite -- lives under `docs/research/`, not `tests/`, so
`python3 -m unittest discover -s tests` does not pick it up; `TEST_CMD`'s second
half runs it, and CI does not (#286).

These pin COUPLING IDENTITY only: that the full SHAs in section 3's Control and
Treatment bullets and section 2 row 26 are commits git has, and that the
treatment tag still points at the registered commit. They do not check what the
prose says about those commits.

    python3 docs/research/test_r1_preregistration.py
"""
import re
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREREG = HERE / "r1-preregistration.md"
SHA = r"([0-9a-f]{40})"


def git(*args):
    return subprocess.run(["git", *args], cwd=HERE, capture_output=True, text=True)


def one(pattern, text, what):
    found = re.findall(pattern, text)
    if len(found) != 1:
        raise AssertionError("expected one %s in r1-preregistration.md, found %d"
                             % (what, len(found)))
    return found[0]


class ArmCommitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = PREREG.read_text()
        cls.control = one(r"- \*\*Control:\*\*[^`]*`--plugin-commit " + SHA + "`", text,
                          "section 3 control commit")
        cls.treatment_s3 = one(r"- \*\*Treatment:\*\*[^`]*`" + SHA + "`", text,
                               "section 3 treatment commit")
        cls.treatment_row = one(r"\| Treatment commit and `--version-dir`: `" + SHA + "`", text,
                                "section 2 treatment row")

    def resolve(self, ref):
        r = git("rev-parse", "--verify", "--quiet", ref + "^{commit}")
        self.assertEqual(r.returncode, 0, "%s does not resolve to a commit" % ref)
        return r.stdout.strip()

    def test_control_is_a_commit(self):
        self.assertEqual(self.resolve(self.control), self.control)

    def test_treatment_is_registered_once_in_both_places(self):
        self.assertEqual(self.treatment_s3, self.treatment_row)

    def test_treatment_tag_points_at_the_registered_commit(self):
        self.assertEqual(self.resolve("refs/tags/r1-treatment-v2"), self.treatment_row)

    def test_treatment_parent_is_the_control(self):
        self.assertEqual(self.resolve(self.treatment_row + "^"), self.control)


if __name__ == "__main__":
    unittest.main()
