#!/usr/bin/env python3
"""Identity checks for the arm commits `r1-preregistration.md` registers, and for
the leak file `r1-leak.json` that carries them (#427).

NOT part of the shipped suite -- lives under `docs/research/`, not `tests/`, so
`python3 -m unittest discover -s tests` does not pick it up; `TEST_CMD`'s second
half runs it, and CI does not (#286).

These pin COUPLING IDENTITY only, never what the prose says about those commits.

    python3 docs/research/test_r1_preregistration.py
"""
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blind_eval  # noqa: E402

HERE = Path(__file__).resolve().parent
PREREG = HERE / "r1-preregistration.md"
LEAK = HERE / "r1-leak.json"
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


class LeakFileTests(unittest.TestCase):
    """`r1-leak.json` loads through `relabel`'s own loader, and carries both arms'
    registered commits and `--version-dir` values (section 2, the redaction row)."""

    @classmethod
    def setUpClass(cls):
        text = PREREG.read_text()
        cls.control = one(r"- \*\*Control:\*\*[^`]*`--plugin-commit " + SHA + "`", text,
                          "section 3 control commit")
        cls.treatment = one(r"\| Treatment commit and `--version-dir`: `" + SHA + "`", text,
                            "section 2 treatment row")
        cls.version_dirs = re.findall(r"`--version-dir (\d+\.\d+\.\d+)`", text)
        cls.terms, cls.pattern = blind_eval.load_leak_file(LEAK, dry_run=False)

    def test_both_arm_commits_are_redacted_in_full_and_short(self):
        for sha in (self.control, self.treatment):
            self.assertIn(sha, self.terms)
            self.assertIn(sha[:7], self.terms)

    def test_both_version_dirs_are_redacted(self):
        dirs = set(self.version_dirs) - {"0.6.0"}
        self.assertEqual(len(dirs), 2, "expected two R1 --version-dir values, got %r" % dirs)
        for d in dirs:
            self.assertIn(d, self.terms)

    def test_pattern_matches_the_treatment_stop_kind(self):
        self.assertTrue(self.pattern.search("STOP (stop record: round-ceiling)"))


if __name__ == "__main__":
    unittest.main()
