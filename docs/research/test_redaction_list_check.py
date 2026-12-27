#!/usr/bin/env python3
"""Tests for redaction_list_check.py (#476). Stdlib unittest only.

Tests here read this repo's history (`5391906`, `fe1f288`, `cdc942d`;
`HarnessCommitTests.setUp` reads `fe1f288`'s stop-record unit): a clone without
them errors, naming the commit, rather than skipping.
"""
import contextlib
import hashlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import redaction_list_check as C  # noqa: E402
import replicate as R  # noqa: E402

REAL_HARNESS_MATCHES = C.harness_matches     # CapturesTests stubs it in setUp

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
        return self.json_file({"redaction": terms, "lever_stop_pattern": "x"})

    def json_file(self, obj):
        path = self.tmp / ("leak-%d.json" % len(list(self.tmp.glob("leak-*.json"))))
        path.write_text(json.dumps(obj))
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
            "top-level list": (str(top_list), "is not an object"),
            "not JSON": (str(bad_json), "unreadable"),
            "no such file": (str(self.tmp / "absent.json"), "unreadable"),
            # read as `relabel` reads it (M7): its other refusals apply too
            "no lever-stop pattern": (self.json_file({"redaction": ["a"]}), "lever_stop_pattern"),
            "a dry-run file": (self.json_file({"redaction": ["a"], "lever_stop_pattern": "x",
                                               "dry_run": True}), "carries \"dry_run\""),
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


CTL_SHA, TRT_SHA = "1" * 40, "2" * 40
CTL_UNIT, TRT_UNIT = "a" * 64, "b" * 64
# Sorted kinds as the two R1 pins' stop-record units give them (fe1f288,
# cdc942d): `round-ceiling` sorts into the middle and shifts every later index.
CTL_KINDS = ["acceptance-escalation", "budget-cap", "design-question", "gate-error",
             "hermetic-escalation", "init-backlog", "iteration-end", "ledger-state",
             "load-failure", "merge-escalation", "merge-gate", "plan-gate",
             "rearm-escalation", "remote", "review-cap", "roster-drift", "run-state",
             "stuck", "unclassified"]
TRT_KINDS = sorted(CTL_KINDS + ["round-ceiling"])
ARM = {"c": {"plugin_commit": CTL_SHA, "version_dir": "0.6.98", "unit": CTL_UNIT,
             "kinds": CTL_KINDS},
       "t": {"plugin_commit": TRT_SHA, "version_dir": "0.6.99", "unit": TRT_UNIT,
             "kinds": TRT_KINDS}}
REGISTERED = [CTL_SHA, CTL_SHA[:7], TRT_SHA, TRT_SHA[:7], "0.6.98", "0.6.99",
              CTL_UNIT, CTL_UNIT[:7], TRT_UNIT, TRT_UNIT[:7], "round-ceiling"]


class CapturesTests(unittest.TestCase):
    """Mode `captures` over synthetic captures: two arms, two replicates each.
    The harness-commit check is stubbed here and tested in HarnessMatchTests."""

    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.tmp = pathlib.Path(self._t.name)
        self.n = 0
        p = mock.patch.object(C, "harness_matches", lambda repo, commits: None)
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        self._t.cleanup()

    def env(self, arm, rid, **over):
        a = ARM[arm]
        self.n += 1
        e = {"replicate": rid, "fixture": "vote-82", "harness_commit": "c" * 40,
             "wall_clock_start": "2026-12-22T00:00:%02d+00:00" % self.n,
             "plugin_commit": a["plugin_commit"], "version_dir": a["version_dir"],
             "max_turns": {"fixture": 12, "applied": 12}, "parent": ["m", "high"],
             "requires": ["uv"], "effort_env": {"X": None},
             "stop_record_unit": {"path": "u.md", "sha256": a["unit"], "kinds": a["kinds"]},
             "plugin_repo": "org/vote-82-%s-plugin" % rid,
             "project_slug": "-out-%s-work-%s" % (rid, rid),
             "plugin_cache_sha256": "d" * 64,
             "plugin_cache_dir": "/root/%s/cache/dev-loop/%s" % (rid, a["version_dir"]),
             "turns": [{"turn": 1, "returncode": 0, "status": "planning"}],
             "stops": [], "stops_read": {"total": 0, "non_routine": 0},
             "outcome_kind": "stop" if arm == "c" else "final", "invocations": 1,
             "stop_capture": {"dir": "stop", "errors": [], "sha256": "%064x" % self.n}}
        e.update(over)
        return e

    def capture(self, arm, rid, env=None, branch="refs/heads/feature/%(rid)s", parent="caps",
                pick="p1"):
        c = self.tmp / parent / rid
        (c / "stop").mkdir(parents=True)
        (c / "environment.json").write_text(json.dumps(env if env is not None
                                                       else self.env(arm, rid), indent=2))
        if branch:
            (c / "stop" / "branch.txt").write_text(branch % {"rid": rid} + "\n")
        return "%s:%s:%s" % (arm, pick, c)

    def leak(self, terms=REGISTERED):
        p = self.tmp / ("leak-%d.json" % len(list(self.tmp.glob("leak-*.json"))))
        p.write_text(json.dumps({"redaction": list(terms), "lever_stop_pattern": "x"}))
        return str(p)

    def four(self, edit=None, tag="", branch="refs/heads/feature/%(rid)s", pick="p1"):
        """Two replicates per arm; `edit(arm, rid, env)` may change an env."""
        specs = []
        for arm in ("c", "t"):
            for i in (1, 2):
                rid = "%s%s-r%d" % (tag, arm, i)
                e = self.env(arm, rid)
                if edit:
                    edit(arm, rid, e)
                specs.append(self.capture(arm, rid, e, branch=branch, pick=pick))
        return specs

    def run_main(self, specs, leak=None, report=None):
        self.n += 1
        report = report or str(self.tmp / ("report-%d.json" % self.n))
        argv = ["captures", "--leak-file", leak or self.leak(), "--report", report]
        for s in specs:
            argv += ["--replicate", s]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = C.main(argv)
        path = pathlib.Path(report)
        try:
            rep = json.loads(path.read_text())
        except (OSError, ValueError):
            rep = None
        return code, rep, out.getvalue(), err.getvalue()

    def kept(self, rep):
        return sorted({k["leaf"] for k in rep["kept"]})

    # --- the registered shape, and the judging rules -------------------------

    def test_the_registered_shape_passes(self):
        code, rep, out, err = self.run_main(self.four())
        self.assertEqual((code, rep["result"]), (0, "pass"), out + err)
        # plugin commit, version, unit, version in a path, and the one kind
        # only one arm has; timestamps, outcomes and normalized ids are not kept
        self.assertEqual(self.kept(rep), ["plugin_cache_dir", "plugin_commit",
                                          "stop_record_unit.kinds[*]",
                                          "stop_record_unit.sha256", "version_dir"])
        kinds = [k for k in rep["kept"] if k["leaf"] == "stop_record_unit.kinds[*]"]
        self.assertEqual([k["readings"] for k in kinds],      # membership, never position
                         [{"c": {"not_present": True}, "t": ["round-ceiling"]}])
        for f in ("missing", "not_a_string", "unequal_after_redaction", "prefix_missing"):
            self.assertEqual(rep[f], [], f)
        self.assertEqual(rep["rule"], {"outcome_leaves": list(C.OUTCOME_LEAVES),
                                       "sha_pattern": "[0-9a-f]{40}|[0-9a-f]{64}",
                                       "short_form": 7, "placeholder": "{replicate-id}"})
        self.assertIn("PASS", out)

    def test_a_missing_short_form_fails_naming_it(self):
        terms = [t for t in REGISTERED if t != TRT_SHA[:7]]
        code, rep, out, _ = self.run_main(self.four(), self.leak(terms))
        self.assertEqual((code, rep["result"]), (1, "fail"))
        self.assertEqual(rep["missing"], [{"pick": "p1", "leaf": "plugin_commit", "arm": "t",
                                           "term": TRT_SHA[:7]}])
        self.assertIn("MISSING", out)

    def test_a_term_in_another_case_is_missing(self):
        """Matched exactly, as `blind_eval.leak_check` matches."""
        def edit(arm, rid, e):
            e["label"] = "control" if arm == "c" else "treat"
        _code, rep, _out, _ = self.run_main(self.four(edit),
                                            self.leak(REGISTERED + ["CONTROL", "TREAT"]))
        self.assertEqual(sorted(m["term"] for m in rep["missing"]), ["control", "treat"])

    def test_positional_kinds_would_have_failed(self):
        """B3: membership over the real sort order. The list without
        `round-ceiling` fails on that term alone, never on a shifted index."""
        terms = [t for t in REGISTERED if t != "round-ceiling"]
        _code, rep, _out, _ = self.run_main(self.four(), self.leak(terms))
        self.assertEqual([m["term"] for m in rep["missing"]], ["round-ceiling"])

    def test_outcome_leaves_are_left_out_and_unlisted_ones_are_checked(self):
        def edit(arm, rid, e):
            e["turns"] = [{"turn": 1, "returncode": 0, "status": "planning"}] * \
                (2 if arm == "t" else 1)
            e["stops"] = [{"turn": 1, "record": {"v": 1 if arm == "c" else 2, "kind": arm}}]
            e["stop_capture"]["errors"] = ["capture %s" % arm]
            e["sandbox_merged_prs"] = [7 if arm == "c" else 8]
        _code, rep, _out, _ = self.run_main(self.four(edit))
        for leaf in ("turns[*].status", "outcome_kind", "stops[*].record.kind",
                     "stop_capture.errors[*]", "sandbox_merged_prs[*]"):
            self.assertNotIn(leaf, self.kept(rep))
        self.assertIn("stops[*].record.v", self.kept(rep))        # not on the list: checked
        self.assertEqual([(m["leaf"], m["value"]) for m in rep["not_a_string"]],
                         [("stops[*].record.v", 1), ("stops[*].record.v", 2)])

    def test_stop_counts_that_differ_by_arm_do_not_fail(self):
        """correctness-1: the treatment arm reaches one more stop. Its
        records' `v` and `run` are the same values in both arms, so position
        does not make them arm-identifying."""
        def edit(arm, rid, e):
            rec = {"turn": 1, "record": {"v": 1, "run": "r1-run", "kind": "plan-gate"}}
            e["stops"] = [rec] * (2 if arm == "t" else 1)
        code, rep, _out, err = self.run_main(self.four(edit))
        self.assertEqual((code, rep["result"]), (0, "pass"), err)
        self.assertNotIn("stops[*].record.v", self.kept(rep))
        self.assertNotIn("stops[*].record.run", self.kept(rep))

    def test_a_non_string_arm_value_fails(self):
        def edit(arm, rid, e):
            e["max_turns"]["applied"] = 12 if arm == "c" else 20
        _code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertEqual(rep["result"], "fail")
        self.assertEqual({m["leaf"] for m in rep["not_a_string"]}, {"max_turns.applied"})

    def test_an_empty_container_is_a_leaf(self):
        def edit(arm, rid, e):
            e["effort_env"] = {} if arm == "t" else {"X": None}
        _code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertIn({"pick": "p1", "leaf": "effort_env", "arm": "t",
                       "value": {"empty": "object"}}, rep["not_a_string"])

    def test_bool_and_int_are_different_values(self):
        def edit(arm, rid, e):
            e["flag"] = 1 if arm == "c" else True
        _code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertIn("flag", self.kept(rep))

    def test_a_value_in_one_arm_only_is_kept(self):
        def edit(arm, rid, e):
            if arm == "c":
                e["extra"] = "control-only"
        _code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertEqual(rep["missing"], [{"pick": "p1", "leaf": "extra", "arm": "c",
                                           "term": "control-only"}])

    # --- what varies, and what is dropped -------------------------------------

    def test_a_leaf_carried_by_one_replicate_of_a_cell_is_judged(self):
        """B4: a refused install leaves no `plugin_cache_sha256`; the leaf is
        not dropped for that, so the other replicate's value is judged."""
        def edit(arm, rid, e):
            if rid == "c-r2":
                del e["plugin_cache_sha256"]
            if arm == "t":
                e["plugin_cache_sha256"] = "e" * 64
        _code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertIn("plugin_cache_sha256", self.kept(rep))
        self.assertEqual({m["term"] for m in rep["missing"]},
                         {"d" * 64, "d" * 7, "e" * 64, "e" * 7})

    def test_two_carriers_that_disagree_drop_the_leaf(self):
        def edit(arm, rid, e):
            e["oldest_event"] = "2026-12-22T00:00:0%s" % rid[-1]   # differs within each cell
        _code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertNotIn("oldest_event", self.kept(rep))
        self.assertNotIn("wall_clock_start", self.kept(rep))

    def test_a_varying_arm_is_dropped_for_that_arm_only(self):
        """correctness-2: arm c's two replicates disagree; arm t's constant
        value, not in the list, is still judged."""
        def edit(arm, rid, e):
            e["x"] = {"c-r1": "one", "c-r2": "two"}.get(rid, "TREAT")
        code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertEqual(code, 1)
        self.assertEqual(rep["missing"], [{"pick": "p1", "leaf": "x", "arm": "t",
                                           "term": "TREAT"}])
        self.assertEqual([k["readings"] for k in rep["kept"] if k["leaf"] == "x"],
                         [{"c": {"varies": True}, "t": ["TREAT"]}])

    def test_a_list_item_some_replicates_lack_varies(self):
        """correctness-4: an item in one replicate's list and not its
        sibling's varies there; an item in all of t's lists and none of c's
        carried lists is judged in t."""
        def edit(arm, rid, e):
            e["errors"] = {"c-r1": ["audit: a"], "c-r2": [], "t-r1": ["audit: b"],
                           "t-r2": ["audit: b"]}[rid]
        _code, rep, _out, _ = self.run_main(self.four(edit))
        # "audit: a" (c-r1 only): c varies, t carries the list without it, so
        # no arm has a value to judge; "audit: b" is judged in t.
        self.assertEqual([m for m in rep["missing"] if m["leaf"] == "errors[*]"],
                         [{"pick": "p1", "leaf": "errors[*]", "arm": "t", "term": "audit: b"}])
        self.assertEqual([k["readings"] for k in rep["kept"] if k["leaf"] == "errors[*]"],
                         [{"c": {"not_present": True}, "t": ["audit: b"]}])
        # c-r2's `[]` beside c-r1's non-empty list: c varies at `errors` (#495).
        self.assertNotIn("errors", self.kept(rep))

    # --- an empty container outside any list (#495) ---------------------------

    def test_an_empty_container_beside_a_non_empty_one_is_not_judged(self):
        """The issue's scenario: c-r1 holds `errors` empty, c-r2 non-empty.
        c-r2 reads not present there, so c varies; t does not carry it."""
        def edit(arm, rid, e):
            e["errors"] = {"c-r1": [], "c-r2": ["audit: x"]}.get(rid[-4:], ["audit: y"])
        _code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertEqual(rep["not_a_string"], [])
        self.assertNotIn("errors", self.kept(rep))
        code, rep, out, err = self.run_main(self.four(edit, tag="b"),
                                            self.leak(REGISTERED + ["audit: y"]))
        self.assertEqual((code, rep["result"]), (0, "pass"), out + err)

    def test_emptiness_that_differs_between_arms_still_fails(self):
        def edit(arm, rid, e):
            e["errors"] = [] if arm == "c" else ["audit: y"]
        code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertEqual(code, 1)
        self.assertIn({"pick": "p1", "leaf": "errors", "arm": "c", "value": {"empty": "list"}},
                      rep["not_a_string"])
        self.assertEqual([k["readings"] for k in rep["kept"] if k["leaf"] == "errors"],
                         [{"c": [{"empty": "list"}], "t": {"absent": True}}])

    def test_a_scalar_beside_a_container_is_still_judged(self):
        """Only an empty marker in the same arm makes a container read not
        present: c's scalar is judged beside c-r2's object, whether t holds a
        scalar or an empty object there."""
        for tag, t_value in (("a", "s2"), ("b", {})):
            def edit(arm, rid, e):
                e["z"] = {"c-r1": "s", "c-r2": {"k": "s"}}.get(rid[-4:], t_value)
            _code, rep, _out, _ = self.run_main(self.four(edit, tag=tag))
            self.assertIn({"pick": "p1", "leaf": "z", "arm": "c", "term": "s"}, rep["missing"],
                          t_value)

    def test_an_empty_stop_capture_files_beside_a_full_one_is_not_judged(self):
        """The reachable trigger: every capture part failed in c-r1. The
        path's children are outcome leaves; the path itself is not."""
        def edit(arm, rid, e):
            e["stop_capture"]["files"] = {} if rid == "c-r1" else {"diff": "d-%s" % rid}
        _code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertNotIn("stop_capture.files", self.kept(rep))
        self.assertEqual(rep["not_a_string"], [])

    def test_a_replicate_without_the_path_is_still_no_evidence(self):
        """B4: c-r2 carries no `files` at all, so it is no evidence and c's
        empty object is judged."""
        def edit(arm, rid, e):
            if rid == "c-r1":
                e["stop_capture"]["files"] = {}
            elif arm == "t":
                e["stop_capture"]["files"] = {"diff": "d-%s" % rid}
        _code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertIn({"pick": "p1", "leaf": "stop_capture.files", "arm": "c",
                       "value": {"empty": "object"}}, rep["not_a_string"])

    def test_a_container_of_the_other_kind_also_reads_not_present(self):
        def edit(arm, rid, e):
            if arm == "c":
                e["x"] = {} if rid == "c-r1" else [1]
        _code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertNotIn("x", self.kept(rep))
        self.assertNotIn("x", {m["leaf"] for m in rep["not_a_string"]})

    def test_an_id_inside_a_value_does_not_hide_it(self):
        """correctness-3 and robustness-1: a short id of one replicate (the
        branch tail `288`, or `main`) inside a value. Normalizing each
        replicate with its own ids made the cell vary and dropped the leaf;
        the variation test uses every replicate's ids."""
        branches = {"c-r1": "refs/heads/issue/288", "t-r1": "refs/heads/main"}
        specs = []
        for arm in ("c", "t"):
            for i in (1, 2):
                rid = "%s-r%d" % (arm, i)
                e = self.env(arm, rid, p="fe1f2886" if arm == "c" else "cdc942d6",
                             build="%s-main-build" % ("ctl" if arm == "c" else "trt"))
                specs.append(self.capture(arm, rid, e, branch=branches.get(
                    rid, "refs/heads/feature/%(rid)s")))
        code, rep, _out, _ = self.run_main(specs)
        self.assertEqual(code, 1)
        self.assertIn({"pick": "p1", "leaf": "p", "arm": "c", "term": "fe1f2886"}, rep["missing"])
        self.assertIn({"pick": "p1", "leaf": "p", "arm": "t", "term": "cdc942d6"}, rep["missing"])
        self.assertIn("build", [m["leaf"] for m in rep["unequal_after_redaction"]])

    def test_an_empty_id_refuses(self):
        """robustness-1: a branch ending in '/' gives an empty tail, which
        would rewrite every value of that replicate."""
        specs = self.four(branch="refs/heads/x/")
        code, rep, _out, err = self.run_main(specs)
        self.assertEqual(code, 2)
        self.assertIsNone(rep)
        self.assertIn("empty id term", err)

    def test_ids_are_replaced_longest_first(self):
        """The arms' capture parents and branch prefixes differ, so only a
        longest-first replacement makes the full path and branch read the
        same in both arms."""
        specs = []
        for arm, parent, prefix in (("c", "runs/ctl", "ctl-topic"), ("t", "runs/trt", "trt-topic")):
            for i in (1, 2):
                rid = "%s-r%d" % (arm, i)
                cap = self.tmp / parent / rid
                e = self.env(arm, rid)
                e["where"] = "%s on refs/heads/%s/x-%s" % (cap, prefix, rid)
                specs.append(self.capture(arm, rid, e, parent=parent,
                                          branch="refs/heads/%s/x-%%(rid)s" % prefix))
        code, rep, out, err = self.run_main(specs)
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("where", self.kept(rep))

    def test_each_pick_is_judged_apart(self):
        """A value constant within each (arm, pick) but different between
        picks is judged in each pick; pooling the picks would drop it."""
        def edit_for(pick):
            def edit(arm, rid, e):
                e["x"] = "%s/%s" % (pick, ARM[arm]["version_dir"])
            return edit
        specs = self.four(edit_for("p1"), tag="a") + self.four(edit_for("p2"), tag="b", pick="p2")
        _code, rep, _out, _ = self.run_main(specs)
        self.assertEqual(sorted((m["pick"], m["arm"], m["term"]) for m in rep["missing"]),
                         [("p1", "c", "p1/0.6.98"), ("p1", "t", "p1/0.6.99"),
                          ("p2", "c", "p2/0.6.98"), ("p2", "t", "p2/0.6.99")])

    # --- placeholders -----------------------------------------------------------

    def test_a_placeholder_residue_that_differs_fails(self):
        """B2: the arms ran under different out roots; the run root survives
        `relabel`'s redaction, so the slug tells the arms apart."""
        def edit(arm, rid, e):
            e["project_slug"] = "-out-%s-%s-work" % ("ctl" if arm == "c" else "trt", rid)
        code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertEqual(code, 1)
        self.assertEqual(rep["unequal_after_redaction"],
                         [{"pick": "p1", "leaf": "project_slug",
                           "after_redaction": {"c": ["-out-ctl-{replicate-id}-work"],
                                               "t": ["-out-trt-{replicate-id}-work"]}}])

    def test_a_varying_arm_s_carriers_must_read_the_same_after_redaction(self):
        """N1: the placeholder rule reads every carrier, a varying arm's
        included; arm t varies, so only its carriers show the residue."""
        def edit(arm, rid, e):
            e["slug2"] = ("-out-%s-work" % rid) if arm == "c" else \
                ("-out-%s-%sz" % (rid, rid[-1] * 3))
        code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertEqual(code, 1)
        self.assertEqual(rep["unequal_after_redaction"], [
            {"pick": "p1", "leaf": "slug2",
             "after_redaction": {"c": ["-out-{replicate-id}-work"],
                                 "t": ["-out-{replicate-id}-111z",
                                       "-out-{replicate-id}-222z"]}}])

    def test_a_carrier_without_the_placeholder_value_fails(self):
        """N1: a replicate carrying the list without the item (not present)
        cannot read the same as the arm that has it."""
        def edit(arm, rid, e):
            e["requires"] = ["uv", "ctl-%s" % rid] if arm == "c" else ["uv"]
        code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertEqual(code, 1)
        self.assertEqual(rep["unequal_after_redaction"], [
            {"pick": "p1", "leaf": "requires[*]",
             "after_redaction": {"c": ["ctl-{replicate-id}"], "t": None}}])

    def test_a_placeholder_value_in_one_arm_only_fails(self):
        def edit(arm, rid, e):
            if arm == "t":
                e["sandbox_kept"] = "org/%s" % rid
        _code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertEqual([m["leaf"] for m in rep["unequal_after_redaction"]], ["sandbox_kept"])
        self.assertEqual(rep["missing"], [])

    def test_no_leaf_is_exempt_by_name(self):
        def edit(arm, rid, e):
            e["plugin_repo"] = "org-%s/vote-82-%s-plugin" % (arm, rid)
        _code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertEqual([m["leaf"] for m in rep["unequal_after_redaction"]], ["plugin_repo"])

    def test_a_long_sha_term_without_its_short_form_fails(self):
        terms = REGISTERED + ["f" * 64]
        code, rep, out, _ = self.run_main(self.four(), self.leak(terms))
        self.assertEqual(code, 1)
        self.assertEqual(rep["prefix_missing"], [{"term": "f" * 64, "prefix": "f" * 7}])
        self.assertIn("NO 7-CHARACTER FORM", out)

    # --- guards added for the acceptance gate's Class B survivors -------------------

    def test_a_list_item_is_read_with_its_own_ids(self):
        """A list item, like a plain value, is judged with only its own
        replicate's ids replaced: another replicate's id (`288`, a branch tail)
        inside it does not hide it."""
        branches = {"c-r1": "refs/heads/issue/288"}
        specs = []
        for arm in ("c", "t"):
            for i in (1, 2):
                rid = "%s-r%d" % (arm, i)
                e = self.env(arm, rid, pl=["fe1f2886" if arm == "c" else "cdc942d6"])
                specs.append(self.capture(arm, rid, e, branch=branches.get(
                    rid, "refs/heads/feature/%(rid)s")))
        _code, rep, _out, _ = self.run_main(specs)
        self.assertIn({"pick": "p1", "leaf": "pl[*]", "arm": "c", "term": "fe1f2886"},
                      rep["missing"])

    def test_not_present_is_read_from_the_innermost_list(self):
        """A replicate that carries the outer list but not the inner one is no
        evidence about the inner list's items, so the arm does not vary."""
        def edit(arm, rid, e):
            e["a"] = [{"z": 1}] if rid == "c-r2" else [{"b": ["v"]}]
        code, rep, out, err = self.run_main(self.four(edit), self.leak(REGISTERED))
        self.assertNotIn("a[*].b[*]", self.kept(rep), out + err)

    def test_an_empty_list_is_a_leaf(self):
        def edit(arm, rid, e):
            if arm == "c":
                e["x"] = []
        _code, rep, _out, _ = self.run_main(self.four(edit))
        self.assertIn({"pick": "p1", "leaf": "x", "arm": "c", "value": {"empty": "list"}},
                      rep["not_a_string"])

    def test_a_forty_hex_term_without_its_short_form_fails(self):
        _code, rep, _out, _ = self.run_main(self.four(), self.leak(REGISTERED + ["e" * 40]))
        self.assertEqual(rep["prefix_missing"], [{"term": "e" * 40, "prefix": "e" * 7}])

    def test_two_harness_commits_refuse(self):
        """The real `harness_matches` is reached with every recorded commit,
        not the first one only."""
        def edit(arm, rid, e):
            if arm == "t":
                e["harness_commit"] = "d" * 40
        with mock.patch.object(C, "harness_matches", REAL_HARNESS_MATCHES):
            code, rep, _out, err = self.run_main(self.four(edit))
        self.assertEqual((code, rep), (2, None))
        self.assertIn("runs only when they record one", err)

    def test_tree_clean_reads_the_research_directory(self):
        real = C.git

        def fake(repo, *args, **kw):
            if "status" in args:
                return " M docs/research/notes.md\n" if self.dirty else ""
            return real(repo, *args, **kw)
        for dirty in (True, False):
            with self.subTest(dirty=dirty):
                self.dirty = dirty
                with mock.patch.object(C, "git", fake):
                    _code, rep, out, _ = self.run_main(self.four(tag="d%d" % dirty))
                self.assertIs(rep["checker"]["tree_clean"], not dirty)
                self.assertEqual("(docs/research dirty)" in out, dirty)

    # --- the report ---------------------------------------------------------------

    def test_the_report_records_its_provenance(self):
        leak = self.leak()
        _code, rep, out, _ = self.run_main(self.four(), leak)
        self.assertEqual(rep["checker"]["commit"], git(REPO, "rev-parse", "HEAD"))
        self.assertIsInstance(rep["checker"]["tree_clean"], bool)
        self.assertEqual(rep["capture_harness_commits"], ["c" * 40])
        self.assertIn("harness commit " + "c" * 40, out)
        self.assertEqual(rep["leak_file"], {
            "path": leak, "sha256": hashlib.sha256(pathlib.Path(leak).read_bytes()).hexdigest()})
        r = rep["replicates"][0]
        cap = pathlib.Path(r["capture"])
        self.assertEqual(r["environment_sha256"],
                         hashlib.sha256((cap / "environment.json").read_bytes()).hexdigest())
        self.assertEqual(r["replicate_ids"], [r["replicate"], str(cap),
                                              "refs/heads/feature/" + r["replicate"],
                                              r["replicate"]])
        self.assertEqual(r["harness_commit"], "c" * 40)

    def test_a_failure_to_print_keeps_the_written_verdict(self):
        """robustness-2 (a): the report is written; printing the summary
        failing after that does not turn it into a refusal."""
        def boom(*_a):
            raise UnicodeEncodeError("utf-8", "\ud800", 0, 1, "surrogates not allowed")
        with mock.patch.object(C, "render_captures", boom):
            code, rep, _out, err = self.run_main(self.four())
        self.assertEqual((code, rep["result"]), (0, "pass"))
        self.assertIn("the report is written; printing the summary failed", err)

    def test_a_failed_serialization_leaves_no_file(self):
        """robustness-2 (c): the report is serialized before any file exists."""
        report = self.tmp / "r.json"
        with mock.patch.object(C, "report_text", side_effect=ValueError("boom")):
            code, _rep, _out, err = self.run_main(self.four(), None, str(report))
        self.assertEqual(code, 2)
        self.assertIn("cannot serialize the report", err)
        self.assertEqual(list(self.tmp.glob("r.json")) + list(self.tmp.glob(".redaction-report-*")),
                         [])

    def test_the_report_is_linked_never_overwritten(self):
        """Never-overwrite holds at the write itself, not only at the early
        check: a report that appears in between is kept."""
        report = self.tmp / "r.json"
        real = C.checker_provenance

        def racing():
            report.write_text("earlier")
            return real()
        with mock.patch.object(C, "checker_provenance", racing):
            code, _rep, _out, err = self.run_main(self.four(), None, str(report))
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)
        self.assertEqual(report.read_text(), "earlier")
        self.assertEqual(list(self.tmp.glob(".redaction-report-*")), [])

    def test_an_existing_report_is_never_overwritten(self):
        report = self.tmp / "report.json"
        report.write_text("earlier")
        code, _rep, _out, err = self.run_main(self.four(), None, str(report))
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)
        self.assertEqual(report.read_text(), "earlier")

    # --- refusals -----------------------------------------------------------------

    def test_refusals_write_no_report(self):
        cases = {}
        cases["one arm"] = ([x for x in self.four(tag="a") if x.startswith("c:")],
                            "at least two arms")
        cases["one replicate in a cell"] = (self.four(tag="b")[:3], "1 replicate(s) of arm t")
        p2 = [self.capture("c", "q1", pick="p2"), self.capture("c", "q2", pick="p2")]
        cases["a pick without an arm"] = (self.four(tag="c") + p2,
                                          "pick p2 has 0 replicate(s) of arm t")
        cases["replicate id twice"] = (
            self.four(lambda a, r, e: e.update(replicate="same") if r in ("dc-r1", "dt-r1")
                      else None, tag="d"), "replicate same given twice")
        cases["a malformed spec"] = (self.four(tag="e") + ["nope"], "--replicate wants")
        caps = self.four(tag="f")
        cases["capture twice"] = (caps + [caps[0]],
                                  "capture %s given twice" % caps[0].split(":", 2)[2])
        for i, (name, body, msg) in enumerate((
                ("not an object", "[1]", "is not a JSON object"),
                ("no replicate id", "{}", "names no replicate id"),
                ("an empty replicate id", '{"replicate": ""}', "names no replicate id"),
                ("NaN", '{"replicate": "x", "a": NaN}', "non-JSON constant"),
                ("an infinite number", '{"replicate": "x", "a": 1e999}', "non-finite number"),
                ("not JSON", "{", "unreadable"))):
            d = self.tmp / ("env-%d" % i)
            d.mkdir()
            (d / "environment.json").write_text(body)
            cases[name] = (self.four(tag="g%d" % i) + ["c:p1:%s" % d], msg)
        for name, (sp, msg) in cases.items():
            with self.subTest(name):
                report = self.tmp / ("refused-%s.json" % name.replace(" ", "-"))
                code, rep, _out, err = self.run_main(sp, None, str(report))
                self.assertEqual(code, 2, err)
                self.assertIsNone(rep)
                self.assertIn(msg, err)
                self.assertNotIn("unexpected", err)

    def test_the_leak_file_is_read_as_relabel_reads_it(self):
        bad = self.tmp / "nolever.json"
        bad.write_text(json.dumps({"redaction": ["a"]}))
        code, rep, _out, err = self.run_main(self.four(), str(bad))
        self.assertEqual(code, 2)
        self.assertIsNone(rep)
        self.assertIn("lever_stop_pattern", err)

    def test_the_scorer_s_own_functions_are_the_ones_called(self):
        """One argument list and one leak file feed both commands (I2, I3)."""
        B = C.scorer()
        specs = self.four()
        with mock.patch.object(B, "parse_replicate", wraps=B.parse_replicate) as pr, \
                mock.patch.object(B, "load_leak_file", wraps=B.load_leak_file) as ll, \
                mock.patch.object(B, "replicate_ids",
                                  side_effect=lambda c, r: [r, str(c), "0.6.9"]) as ri, \
                mock.patch.object(B, "leak_check", wraps=B.leak_check) as lc:
            _code, rep, _out, _ = self.run_main(specs)
        self.assertEqual(pr.call_count, 4)
        self.assertEqual(ll.call_count, 1)
        self.assertEqual(ri.call_count, 4)
        # "0.6.9", an id only the patched function returns, became a placeholder
        # in version_dir ("0.6.98" -> "{replicate-id}8"), which the arms then
        # read as unequal after redaction: relabel's own leak_check judged it.
        self.assertEqual([m["leaf"] for m in rep["unequal_after_redaction"]],
                         ["plugin_cache_dir", "version_dir"])
        self.assertGreater(lc.call_count, 0)

    def test_pins_never_imports_the_scorer(self):
        """I9a: the `pins` path derives without importing `blind_eval`."""
        code = ("import sys; sys.path.insert(0, %r); import redaction_list_check as C, "
                "replicate as R; C.derive_all(R, %r, [('5391906', '0.6.0')]); "
                "print('blind_eval' in sys.modules, 'quality_outcomes' in sys.modules)"
                % (str(HERE), str(REPO)))
        out = subprocess.run([sys.executable, "-I", "-B", "-c", code], check=True,
                             capture_output=True, text=True).stdout.split()
        self.assertEqual(out, ["False", "False"])

    def test_a_scorer_refusal_is_a_refusal(self):
        """I9b: `blind_eval.Refused` exits 2 with its own message."""
        code, _rep, _out, err = self.run_main(self.four() + ["a:p1"])
        self.assertEqual(code, 2)
        self.assertIn("refused: --replicate wants", err)
        self.assertNotIn("unexpected", err)


class HarnessMatchTests(unittest.TestCase):
    """claims-5 B: the check runs only from a checkout whose docs/research/*.py
    are the captures' one harness commit."""

    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.repo = pathlib.Path(self._t.name)
        git(self.repo, "init", "-q")
        (self.repo / "docs" / "research").mkdir(parents=True)
        (self.repo / "docs" / "research" / "a.py").write_text("x = 1\n")
        (self.repo / "docs" / "research" / "notes.md").write_text("n\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "h")
        self.h = git(self.repo, "rev-parse", "HEAD")

    def tearDown(self):
        self._t.cleanup()

    def test_a_matching_checkout_passes(self):
        self.assertEqual(C.harness_matches(self.repo, [self.h]), self.h)
        (self.repo / "docs" / "research" / "notes.md").write_text("changed\n")
        self.assertEqual(C.harness_matches(self.repo, [self.h]), self.h)   # not a .py

    def test_a_changed_or_untracked_module_refuses(self):
        (self.repo / "docs" / "research" / "a.py").write_text("x = 2\n")
        with self.assertRaisesRegex(C.Refused, "differ from the harness commit"):
            C.harness_matches(self.repo, [self.h])
        git(self.repo, "checkout", "--", ".")
        (self.repo / "docs" / "research" / "b.py").write_text("y = 1\n")
        with self.assertRaisesRegex(C.Refused, "untracked docs/research/\\*.py"):
            C.harness_matches(self.repo, [self.h])

    def test_other_than_one_known_harness_commit_refuses(self):
        for commits, msg in (([self.h, "f" * 40], "runs only when they record one"),
                             ([None], "runs only when they record one"),
                             ([], "runs only when they record one"),
                             (["f" * 40], "does not resolve")):
            with self.subTest(commits):
                with self.assertRaisesRegex(C.Refused, msg):
                    C.harness_matches(self.repo, commits)

    def test_captures_calls_it_with_the_captures_harness_commits(self):
        t = CapturesTests("test_the_registered_shape_passes")
        t.setUp()
        try:
            with mock.patch.object(C, "harness_matches",
                                   side_effect=C.Refused("stubbed refusal")) as hm:
                code, rep, _out, err = t.run_main(t.four())
            hm.assert_called_once_with(C.REPO, ["c" * 40])
            self.assertEqual((code, rep), (2, None))
            self.assertIn("stubbed refusal", err)
        finally:
            t.doCleanups()
            t.tearDown()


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
