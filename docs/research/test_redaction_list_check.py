#!/usr/bin/env python3
"""Tests for redaction_list_check.py (#476). Stdlib unittest only.

Tests here read this repo's history (`5391906`, `fe1f288`, `cdc942d`;
`HarnessCommitTests.setUp` reads `fe1f288`'s stop-record unit): a clone without
them errors, naming the commit, rather than skipping.
"""
import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import redaction_list_check as C  # noqa: E402
import replicate as R  # noqa: E402

REPO = HERE.parent.parent
HARNESS_FILES = ("replicate.py", "stratum.py", "tree_cost.py", "engine_cost.py",
                 "redaction_list_check.py")
GIT_ENV = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "LANG": "C",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
FE1 = "fe1f2886c6424bb720adfe6e561206f0c028f7e5"


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                           "-c", "commit.gpgsign=false", *args], cwd=cwd, check=True,
                          env=GIT_ENV, capture_output=True, text=True).stdout.strip()


class ReproductionTests(unittest.TestCase):
    """The derivation, with this tree's harness, gives the values `run` recorded
    (v82-c1) and the values section 2 registers for R1's arms."""

    def test_recorded_and_registered_values(self):
        rows = C.derive_all(R, REPO, [("5391906", "0.6.0"), ("fe1f288", "0.6.98"),
                                      ("cdc942d", "0.6.99")])
        self.assertEqual([r["marketplace_commit"] for r in rows],
                         ["1c5893216442d6c17cb283f12a7094e52542ec51",
                          "9a13ab1df6d0f27a5dccb6187c8956856797a3eb",
                          "8587f42de22f13a647851d25529117fd61ac3de1"])
        self.assertEqual([r["version_dir"] for r in rows], ["0.6.0", "0.6.98", "0.6.99"])
        self.assertIsNone(rows[0]["stop_record_unit_sha256"])   # predates the unit
        self.assertEqual(rows[1]["stop_record_unit_sha256"],
                         "a3f1334c79bd02cf28207691a2038c704a137a286c1c8778eb59426eea9bd8da")
        self.assertEqual(rows[2]["stop_record_unit_sha256"],
                         "7a8761b7b7c29bc988591b9b8e218cebef3805cc5df369ccf9285edc0b3c0aab")

    def test_registered_leak_file_carries_every_derived_value(self):
        rows = C.derive_all(R, REPO, [("fe1f288", "0.6.98"), ("cdc942d", "0.6.99")])
        self.assertEqual(C.missing_terms(rows, C.load_terms(HERE / "r1-leak.json")), [])


class HarnessCommitTests(unittest.TestCase):
    """`derive_at` imports the harness from the named commit, in a child process,
    never from the working tree. Built in a throwaway repo holding a plugin pin
    and a copy of this tree's harness."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="rlc-test-"))
        self.addCleanup(shutil.rmtree, self.tmp)
        repo = self.repo = self.tmp / "repo"
        repo.mkdir()
        git(repo, "init", "-q", "-b", "main")
        pj = repo / R.PLUGIN_MANIFEST
        pj.parent.mkdir(parents=True)
        pj.write_text(json.dumps({"name": "dev-loop", "version": "0.1.0"}, indent=2) + "\n")
        unit = repo / R.STOP_RECORD_UNIT
        unit.parent.mkdir(parents=True)
        unit.write_text(git(REPO, "show", "%s:%s" % (FE1, R.STOP_RECORD_UNIT)) + "\n")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "plugin")
        self.pin = git(repo, "rev-parse", "HEAD")
        self.harness = self.commit_harness(lambda name, text: text)

    def commit_harness(self, edit):
        dest = self.repo / C.RESEARCH
        dest.mkdir(parents=True, exist_ok=True)
        for name in HARNESS_FILES:
            (dest / name).write_text(edit(name, (HERE / name).read_text()))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "harness")
        return git(self.repo, "rev-parse", "HEAD")

    def test_child_derivation_equals_in_process(self):
        sha, rows = C.derive_at(self.repo, self.harness, [(self.pin, "0.6.98")])
        self.assertEqual(sha, self.harness)
        self.assertEqual(rows, C.derive_all(R, self.repo, [(self.pin, "0.6.98")]))
        self.assertEqual(rows[0]["version_dir"], "0.6.98")
        self.assertRegex(rows[0]["marketplace_commit"], r"^[0-9a-f]{40}$")

    def test_a_pin_without_a_stop_record_unit_derives_through_the_child(self):
        """The child's reply may carry no unit hash, and `row_ok` accepts it."""
        git(self.repo, "rm", "-q", R.STOP_RECORD_UNIT)
        git(self.repo, "commit", "-q", "-m", "no unit")
        bare = git(self.repo, "rev-parse", "HEAD")
        _sha, rows = C.derive_at(self.repo, self.harness, [(bare, "0.6.98")])
        self.assertIsNone(rows[0]["stop_record_unit_sha256"])
        self.assertRegex(rows[0]["marketplace_commit"], r"^[0-9a-f]{40}$")

    def test_derives_with_the_named_commit_not_the_working_tree(self):
        def stub(name, text):
            if name != "replicate.py":
                return text
            return text.replace("    return build_base(archive, dest), manifest[\"version\"]",
                                "    return \"0\" * 40, manifest[\"version\"]")
        stubbed = self.commit_harness(stub)
        _sha, rows = C.derive_at(self.repo, stubbed, [(self.pin, "0.6.98")])
        self.assertEqual(rows[0]["marketplace_commit"], "0" * 40)
        _sha, rows = C.derive_at(self.repo, self.harness, [(self.pin, "0.6.98")])
        self.assertNotEqual(rows[0]["marketplace_commit"], "0" * 40)

    def test_the_child_runs_the_named_commit_s_checker(self):
        """The checker's own `derive_all` comes from the harness commit too: one
        that returns a marker is committed, then the plain checker on top."""
        marked = self.commit_harness(
            lambda n, t: t.replace(
                "    return [derive(R, repo, c, v) for c, v in pins]",
                "    rows = [derive(R, repo, c, v) for c, v in pins]\n"
                "    rows[0]['marketplace_commit'] = '1' * 40\n    return rows")
            if n == "redaction_list_check.py" else t)
        self.commit_harness(lambda n, t: t)
        _sha, rows = C.derive_at(self.repo, marked, [(self.pin, "0.6.98")])
        self.assertEqual(rows[0]["marketplace_commit"], "1" * 40)

    def test_the_child_ignores_the_caller_s_python_environment(self):
        """`-I`: a `sitecustomize` on the caller's `PYTHONPATH` never runs."""
        hostile = self.tmp / "hostile"
        hostile.mkdir()
        (hostile / "sitecustomize.py").write_text("print('not json')\n")
        old = os.environ.get("PYTHONPATH")
        os.environ["PYTHONPATH"] = str(hostile)
        try:
            _sha, rows = C.derive_at(self.repo, self.harness, [(self.pin, "0.6.98")])
        finally:
            if old is None:
                del os.environ["PYTHONPATH"]
            else:
                os.environ["PYTHONPATH"] = old
        self.assertEqual(rows, C.derive_all(R, self.repo, [(self.pin, "0.6.98")]))

    def test_an_abbreviated_pin_records_the_resolved_commit(self):
        _sha, rows = C.derive_at(self.repo, self.harness, [(self.pin[:7], "0.6.98")])
        self.assertEqual((rows[0]["pin"], rows[0]["plugin_commit"]), (self.pin[:7], self.pin))

    def test_a_malformed_stop_record_unit_refuses_naming_the_pin(self):
        (self.repo / R.STOP_RECORD_UNIT).write_text("no contract here\n")
        git(self.repo, "commit", "-q", "-am", "bad unit")
        bad = git(self.repo, "rev-parse", "HEAD")
        with self.assertRaisesRegex(C.Refused, r"^pin %s: " % bad[:7]):
            C.derive_all(R, self.repo, [(bad[:7], "0.6.98")])

    def test_a_harness_without_the_unit_path_refuses(self):
        old = self.commit_harness(
            lambda n, t: t.replace("\nSTOP_RECORD_UNIT = ", "\n_GONE = ")
            if n == "replicate.py" else t)
        with self.assertRaisesRegex(C.Refused, r"lacks STOP_RECORD_UNIT; it predates #476"):
            C.derive_at(self.repo, old, [(self.pin, "0.6.98")])

    def test_a_harness_without_the_shared_steps_refuses(self):
        old = self.commit_harness(
            lambda n, t: t.replace("def build_marketplace(", "def _gone(")
            if n == "replicate.py" else t)
        with self.assertRaisesRegex(C.Refused, r"lacks build_marketplace; it predates #476"):
            C.derive_at(self.repo, old, [(self.pin, "0.6.98")])

    def test_a_harness_without_this_script_refuses(self):
        (self.repo / C.RESEARCH / "redaction_list_check.py").unlink()
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "no checker")
        old = git(self.repo, "rev-parse", "HEAD")
        with self.assertRaisesRegex(C.Refused, r"the harness has no redaction_list_check.py"):
            C.derive_at(self.repo, old, [(self.pin, "0.6.98")])

    def test_the_child_s_reply_is_checked(self):
        """A child that exits non-zero, or replies in another shape, refuses."""
        cases = {
            "exits non-zero after a well-formed reply":
                ("print(json.dumps({'rows': []})); sys.stdout.flush(); os._exit(3)",
                 r"failed \(exit 3\)"),
            "rows that are not dicts": ("return ['x']", r"not the expected shape"),
            "too few rows": ("return []", r"not the expected shape"),
            "a marketplace commit that is not a SHA":
                ("rows = [derive(R, repo, c, v) for c, v in pins]; "
                 "rows[0]['marketplace_commit'] = None; return rows",
                 r"not the expected shape"),
            "a unit sha256 that is not a SHA":
                ("rows = [derive(R, repo, c, v) for c, v in pins]; "
                 "rows[0]['stop_record_unit_sha256'] = 'x'; return rows",
                 r"not the expected shape"),
            "an extra field":
                ("rows = [derive(R, repo, c, v) for c, v in pins]; "
                 "rows[0]['extra'] = 1; return rows",
                 r"not the expected shape"),
            "an empty pin":
                ("rows = [derive(R, repo, c, v) for c, v in pins]; "
                 "rows[0]['pin'] = ''; return rows", r"not the expected shape"),
            "a version dir that is not a string":
                ("rows = [derive(R, repo, c, v) for c, v in pins]; "
                 "rows[0]['version_dir'] = 5; return rows", r"not the expected shape"),
            "a plugin commit that is not a SHA":
                ("rows = [derive(R, repo, c, v) for c, v in pins]; "
                 "rows[0]['plugin_commit'] = 'abc'; return rows", r"not the expected shape"),
            "a refusal beside rows":
                ("rows = [derive(R, repo, c, v) for c, v in pins]; "
                 "print(json.dumps({'refused': 'x', 'rows': rows})); sys.stdout.flush(); "
                 "os._exit(0)", r"not the expected shape"),
        }
        for name, (body, msg) in cases.items():
            with self.subTest(name):
                stub = self.commit_harness(
                    lambda n, t: t.replace(
                        "    return [derive(R, repo, c, v) for c, v in pins]",
                        "    import json, os, sys\n    " + body)
                    if n == "redaction_list_check.py" else t)
                with self.assertRaisesRegex(C.Refused, msg):
                    C.derive_at(self.repo, stub, [(self.pin, "0.6.98")])

    def test_line_ending_config_does_not_change_the_values(self):
        """`extract_plugin` overrides the source repo's own `core.autocrlf`, which
        would otherwise rewrite the archive's line endings (#476 robustness-2)."""
        plain = C.derive_all(R, self.repo, [(self.pin, "0.6.98")])
        git(self.repo, "config", "core.autocrlf", "true")
        self.assertEqual(C.derive_all(R, self.repo, [(self.pin, "0.6.98")]), plain)
        _sha, rows = C.derive_at(self.repo, self.harness, [(self.pin, "0.6.98")])
        self.assertEqual(rows, plain)

    def test_eol_config_and_the_caller_s_git_env_do_not_change_the_values(self):
        """`core.eol` (with a `text` attribute the pin carries) and a caller's
        `GIT_*` config are both kept out of `extract_plugin`'s archive."""
        (self.repo / ".gitattributes").write_text("* text=auto\n")
        git(self.repo, "add", ".gitattributes")
        git(self.repo, "commit", "-q", "-m", "text attribute")
        pin = git(self.repo, "rev-parse", "HEAD")
        plain = C.derive_all(R, self.repo, [(pin, "0.6.98")])
        git(self.repo, "config", "core.eol", "crlf")
        self.assertEqual(C.derive_all(R, self.repo, [(pin, "0.6.98")]), plain)
        git(self.repo, "config", "--unset", "core.eol")
        attrs = self.tmp / "attrs"
        attrs.write_text("* text eol=crlf\n")
        env = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.attributesFile",
               "GIT_CONFIG_VALUE_0": str(attrs)}
        old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        try:
            self.assertEqual(C.derive_all(R, self.repo, [(pin, "0.6.98")]), plain)
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_a_harness_that_will_not_import_refuses(self):
        broken = self.commit_harness(
            lambda n, t: t + "\nraise RuntimeError('boom')\n" if n == "stratum.py" else t)
        with self.assertRaisesRegex(C.Refused, r"cannot import the harness's replicate.py: "
                                               r"RuntimeError: boom"):
            C.derive_at(self.repo, broken, [(self.pin, "0.6.98")])

    def test_an_unknown_harness_commit_or_pin_refuses(self):
        with self.assertRaisesRegex(C.Refused, r"harness commit 'nope' does not resolve"):
            C.derive_at(self.repo, "nope", [(self.pin, "0.6.98")])
        with self.assertRaisesRegex(C.Refused, r"pin 'nope' does not resolve"):
            C.derive_at(self.repo, self.harness, [("nope", "0.6.98")])

    def run_main(self, *extra):
        """`main` with this repo, harness and pin; a later `--pin` or
        `--harness-commit` in `extra` replaces the default."""
        argv = ["pins", "--repo", str(self.repo)]
        if "--harness-commit" not in extra:
            argv += ["--harness-commit", self.harness]
        if "--pin" not in extra:
            argv += ["--pin", "%s:0.6.98" % self.pin]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = C.main(argv + list(extra))
        return code, out.getvalue(), err.getvalue()

    def leak_file(self, terms):
        path = self.tmp / ("leak-%d.json" % len(list(self.tmp.glob("leak-*.json"))))
        path.write_text(json.dumps({"redaction": terms, "lever_stop_pattern": "x"}))
        return str(path)

    def test_main_exit_codes(self):
        row = C.derive_all(R, self.repo, [(self.pin, "0.6.98")])[0]
        mk, unit = row["marketplace_commit"], row["stop_record_unit_sha256"]
        every = {mk: "marketplace_commit", mk[:7]: "marketplace_commit",
                 unit: "stop_record_unit_sha256", unit[:7]: "stop_record_unit_sha256"}
        code, out, _ = self.run_main("--leak-file", self.leak_file(list(every)))
        self.assertEqual(code, 0, out)
        self.assertIn("every derived value is in", out)
        for dropped, name in every.items():
            with self.subTest(dropped=dropped):
                code, out, _ = self.run_main(
                    "--json", "--leak-file", self.leak_file([t for t in every if t != dropped]))
                self.assertEqual(code, 1)
                self.assertEqual(json.loads(out)["missing"],
                                 [{"pin": self.pin, "value": name, "term": dropped}])
        code, out, _ = self.run_main()                              # no list: derive only
        self.assertEqual(code, 0)
        self.assertIn(mk, out)

    def test_an_entry_in_another_case_is_missing(self):
        """The list is matched exactly, as `blind_eval.leak_check` matches it."""
        row = C.derive_all(R, self.repo, [(self.pin, "0.6.98")])[0]
        mk, unit = row["marketplace_commit"], row["stop_record_unit_sha256"]
        code, out, _ = self.run_main("--json", "--leak-file",
                                     self.leak_file([mk, mk[:7], unit.upper(), unit[:7]]))
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["missing"],
                         [{"pin": self.pin, "value": "stop_record_unit_sha256", "term": unit}])

    def test_every_refusal_exits_2(self):
        bad_json = self.tmp / "bad.json"
        bad_json.write_text("{not json")
        top_list = self.tmp / "list.json"
        top_list.write_text("[1]")
        shape = "`redaction` must be a non-empty list of strings"
        cases = {
            "empty list": (self.leak_file([]), shape),
            "non-string entry": (self.leak_file([1]), shape),
            "empty entry": (self.leak_file([""]), shape),
            "top-level list": (str(top_list), shape),
            "not JSON": (str(bad_json), "refused: cannot read leak file"),
            "no such file": (str(self.tmp / "absent.json"), "refused: cannot read leak file"),
        }
        for name, (path, msg) in cases.items():
            with self.subTest(name):
                code, _out, err = self.run_main("--leak-file", path)
                self.assertEqual(code, 2)
                self.assertIn(msg, err)
                self.assertNotIn("unexpected", err)
        for name, argv in {"unknown pin": ["--pin", "nope:0.6.98"],
                           "malformed pin": ["--pin", "abc:0.6"],
                           "unknown harness commit": ["--harness-commit", "nope"]}.items():
            with self.subTest(name):
                code, _out, err = self.run_main(*argv)
                self.assertEqual(code, 2)
                self.assertIn("refused:", err)

    def test_an_unexpected_error_exits_2_not_1(self):
        def boom(*_a, **_k):
            raise RuntimeError("boom")
        for name in ("derive_at", "render"):                     # deriving, and printing
            with self.subTest(name):
                real = getattr(C, name)
                setattr(C, name, boom)
                try:
                    code, _out, err = self.run_main()
                finally:
                    setattr(C, name, real)
                self.assertEqual(code, 2)
                self.assertIn("refused: unexpected RuntimeError: boom", err)


class UnitTests(unittest.TestCase):
    def test_parse_pin(self):
        self.assertEqual(C.parse_pin("abc:0.6.98"), ("abc", "0.6.98"))
        for bad in ("abc", "abc:", ":0.6.98", "abc:0.6", "abc:v0.6.98"):
            with self.assertRaises(C.Refused, msg=bad):
                C.parse_pin(bad)

    def test_missing_terms_skips_an_absent_unit_and_checks_both_forms(self):
        rows = [{"pin": "p", "marketplace_commit": "ab" * 20, "stop_record_unit_sha256": None}]
        self.assertEqual(C.missing_terms(rows, {"ab" * 20, "abababa"}), [])
        self.assertEqual(C.missing_terms(rows, {"ab" * 20}),
                         [("p", "marketplace_commit", "abababa")])
        self.assertEqual(C.missing_terms(rows, {"abababa"}),
                         [("p", "marketplace_commit", "ab" * 20)])


if __name__ == "__main__":
    unittest.main()
