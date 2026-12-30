"""Tests for replicate.py (#208) -- offline: no network, no `claude`, no real `gh`.

NOT part of the shipped suite -- under `docs/research/`, not `tests/`, per the scope
brake; `TEST_CMD`'s research loop runs it.
"""
import ast
import datetime
import hashlib
import inspect
import itertools
import json
import os
import pathlib
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import replicate as R  # noqa: E402

PILOT = os.path.join(HERE, "replicate-fixtures", "pilot")
VOTE82 = os.path.join(HERE, "replicate-fixtures", "vote-82")
VOTE172 = os.path.join(HERE, "replicate-fixtures", "vote-172")
LOOP199 = os.path.join(HERE, "replicate-fixtures", "loop-199")
VOTE392 = os.path.join(HERE, "replicate-fixtures", "vote-392")
ESG211 = os.path.join(HERE, "replicate-fixtures", "esg-211")
ESG74 = os.path.join(HERE, "replicate-fixtures", "esg-74")
ESG93 = os.path.join(HERE, "replicate-fixtures", "esg-93")
S55 = "claude-sonnet-5-5"
ONE_K = {"input_tokens": 1000, "output_tokens": 10,
         "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
_IDS = itertools.count()


def at(seconds):
    t = datetime.datetime(2026, 11, 17, tzinfo=datetime.timezone.utc) + \
        datetime.timedelta(seconds=seconds)
    return t.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def epoch(seconds):
    return datetime.datetime(2026, 11, 17, tzinfo=datetime.timezone.utc).timestamp() + seconds


def asst(model=S55, effort="medium", tools=(), ts=None):
    content = [{"type": "tool_use", "id": tid, "name": name, "input": inp}
               for tid, name, inp in tools]
    r = {"type": "assistant", "effort": effort, "version": "2.1.326",
         "message": {"id": "m%d" % next(_IDS), "model": model, "content": content,
                     "usage": ONE_K}}
    if ts is not None:
        r["timestamp"] = ts
    return r


def result(tid, ts):
    return {"type": "user", "timestamp": ts,
            "message": {"content": [{"type": "tool_result", "tool_use_id": tid}]}}


def write_jsonl(path, records):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records))
    return path


HALTS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


def blocked_halts():
    """-> the names of the halt signals blocked in this thread right now."""
    mask = signal.pthread_sigmask(signal.SIG_BLOCK, [])
    return sorted(signal.Signals(s).name for s in HALTS if s in mask)


def guard_signals(test):
    """Known handlers and an empty mask for each test, and a cleanup that drains
    anything left pending before restoring the mask (#384): a SIGTERM a failing
    test left pending would otherwise be delivered under SIG_DFL and end the
    whole suite."""
    saved = {s: signal.signal(s, k) for s, k in ((signal.SIGINT, signal.default_int_handler),
                                                (signal.SIGTERM, signal.SIG_DFL),
                                                (signal.SIGHUP, signal.SIG_DFL))}
    mask = signal.pthread_sigmask(signal.SIG_UNBLOCK, HALTS)

    def restore():
        for s in HALTS:
            signal.signal(s, signal.SIG_IGN)
        signal.pthread_sigmask(signal.SIG_BLOCK, HALTS)
        while signal.sigtimedwait(HALTS, 0) is not None:
            pass
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        for s, h in saved.items():
            signal.signal(s, h)
    test.addCleanup(restore)


class Tmp(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = pathlib.Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()


class FixtureTests(Tmp):
    def test_pilot_fixture_builds_its_frozen_base_sha(self):
        """The base SHA is a pure function of the fixture's bytes; an edit to the
        fixture without re-freezing `base_sha` makes every replicate refuse."""
        spec = R.load_fixture(PILOT)
        self.assertEqual(R.build_base(os.path.join(PILOT, "repo"), self.tmp / "b"),
                         spec["base_sha"])

    def test_pilot_roster_pins_every_agent(self):
        pins = R.render_roster(os.path.join(PILOT, "roster"), self.tmp / "a", S55, "high")
        self.assertEqual(pins, {"pm": (S55, "high"), "architect": (S55, "high")})
        on_disk = {}
        for f in sorted((self.tmp / "a").glob("*.md")):
            text = f.read_text()
            self.assertNotIn("{{", text, f.name)
            fm = R.frontmatter(text)
            on_disk[fm["name"]] = (fm["model"], fm["effort"])
        self.assertEqual(on_disk, pins)

    def test_expected_strata_reads_the_builtin_map(self):
        got = R.expected_strata({"pm": (S55, "low")}, S55, "high",
                                {"Explore": "parent", "Plan": ["claude-haiku-5-5", "medium"]})
        self.assertEqual(got, {"pm": (S55, "low"), "parent": (S55, "high"),
                               "Explore": (S55, "high"), "Plan": ("claude-haiku-5-5", "medium")})

    def test_roster_without_effort_refuses(self):
        src = self.tmp / "roster"
        src.mkdir()
        (src / "x.md").write_text("---\nname: x\nmodel: {{MODEL}}\n---\nbody\n")
        with self.assertRaises(R.Refused):
            R.render_roster(src, self.tmp / "out", S55, "low")


class PreflightTests(Tmp):
    def setUp(self):
        super().setUp()
        (self.tmp / "src").mkdir()
        (self.tmp / "src" / "f.txt").write_text("x\n")
        self.base = R.build_base(self.tmp / "src", self.tmp / "base")
        subprocess.run(["git", "clone", "-q", str(self.tmp / "base"), str(self.tmp / "c")],
                       check=True)
        self.clone = self.tmp / "c"

    def check(self, **kw):
        args = dict(clone=self.clone, base_sha=self.base, ledger_root=".loop-ledger",
                    plugin_pin="p", plugin_resolved="p", cli_pin="1 (Claude Code)",
                    cli_actual="1 (Claude Code)", parent_env={})
        args.update(kw)
        return R.preflight(**args)

    def test_clean_baseline_passes(self):
        self.assertEqual(self.check(), [])

    def test_refuses_non_baseline_head(self):
        self.assertIn("non-baseline", self.check(base_sha="0" * 40)[0])

    def test_refuses_dirty_and_untracked(self):
        (self.clone / "f.txt").write_text("changed\n")
        self.assertTrue(any("dirty" in p for p in self.check()))
        subprocess.run(["git", "checkout", "-q", "f.txt"], cwd=self.clone, check=True)
        (self.clone / "new.txt").write_text("u\n")
        self.assertTrue(any("dirty" in p for p in self.check()))

    def test_refuses_existing_ledger(self):
        (self.clone / ".loop-ledger").mkdir()
        self.assertTrue(any("ledger present" in p for p in self.check()))

    def test_refuses_plugin_cli_and_effort_drift(self):
        self.assertTrue(any("plugin commit" in p for p in self.check(plugin_resolved="q")))
        self.assertTrue(any("claude --version" in p for p in self.check(cli_actual="2")))
        out = self.check(parent_env={"CLAUDE_CODE_EFFORT_LEVEL": "max"})
        self.assertTrue(any("CLAUDE_CODE_EFFORT_LEVEL" in p for p in out))


class EnvTests(Tmp):
    def test_replicate_env_is_inside_the_allowlist(self):
        env = R.replicate_env(self.tmp, "o/r", "tok", "ghtok")
        self.assertEqual(R.check_env(env), env)
        self.assertNotIn("SSH_AUTH_SOCK", env)
        self.assertTrue(env["PATH"].startswith(str(self.tmp / "bin")))

    def test_extra_variable_refuses(self):
        env = R.replicate_env(self.tmp, "o/r", "tok", "ghtok")
        env["SSH_AUTH_SOCK"] = "/run/agent"
        with self.assertRaises(R.Refused):
            R.check_env(env)

    def test_snapshot_id_is_deterministic_and_content_sensitive(self):
        d = self.tmp / "m"
        d.mkdir()
        (d / "MEMORY.md").write_text("a\n")
        one = R.snapshot_id(d)
        self.assertEqual(one, R.snapshot_id(d))
        (d / "MEMORY.md").write_text("b\n")
        two = R.snapshot_id(d)
        self.assertNotEqual(one, two)
        (d / "MEMORY.md").rename(d / "OTHER.md")
        self.assertNotEqual(two, R.snapshot_id(d))


class LaunchTests(Tmp):
    """The containment boundary itself: what a replicate process can see and hold."""

    def setUp(self):
        super().setUp()
        self.rdir = self.tmp / "r1"
        self.bin = "/opt/claude/versions/9.9.9"

    def binds(self, argv):
        """-> ({dest: src} read-only, {dest: src} read-write, [tmpfs dests])."""
        ro, rw, tmpfs = {}, {}, []
        for i, a in enumerate(argv):
            if a in ("--ro-bind", "--bind"):
                (ro if a == "--ro-bind" else rw)[argv[i + 2]] = argv[i + 1]
            elif a == "--tmpfs":
                tmpfs.append(argv[i + 1])
        return ro, rw, tmpfs

    def test_sandbox_is_an_allowlist_in_its_own_namespaces(self):
        argv = R.sandbox_argv(self.rdir, self.bin, self.rdir / "work" / "r1", 7, 8,
                              research_dir="/repo/docs/research", resolv_dest="/etc/resolv.conf",
                              links=[])
        self.assertEqual(argv[0], R.BWRAP)
        for flag in ("--unshare-all", "--unshare-user", "--die-with-parent", "--new-session"):
            self.assertIn(flag, argv)
        self.assertEqual(argv[argv.index("--cap-drop") + 1], "ALL")
        self.assertEqual(argv[argv.index("--info-fd") + 1], "7")
        self.assertEqual(argv[argv.index("--block-fd") + 1], "8")
        for shared in ("--share-net", "--share-ipc"):
            self.assertNotIn(shared, argv)               # meaningful under --unshare-all
        ro, rw, tmpfs = self.binds(argv)
        self.assertNotIn("/", ro)                         # no host root: an allowlist
        self.assertEqual(set(ro), {"/usr", "/etc", "/etc/resolv.conf", self.bin,
                                   "/repo/docs/research", str(self.rdir / "bin")})
        self.assertEqual(ro["/etc/resolv.conf"], str(self.rdir / "resolv.conf"))
        self.assertEqual(set(rw), {str(self.rdir / "home"), str(self.rdir / "work"),
                                   str(self.rdir / "gh-calls.jsonl")})
        self.assertTrue(all(src == dest for dest, src in rw.items()))
        self.assertEqual(set(tmpfs), {"/tmp", "/run"})
        self.assertNotIn(str(self.rdir), set(ro) | set(rw))   # the replicate dir itself stays hidden
        self.assertLess(argv.index("/etc"), argv.index("/etc/resolv.conf"))   # resolv overlays /etc

    def test_root_entries_recreates_links_and_binds_dirs(self):
        (self.tmp / "usr" / "bin").mkdir(parents=True)
        os.symlink("usr/bin", self.tmp / "bin")
        (self.tmp / "realdir").mkdir()
        got = R.root_entries([str(self.tmp / "bin"), str(self.tmp / "realdir"), str(self.tmp / "absent")])
        self.assertEqual(got, [("--symlink", "usr/bin", str(self.tmp / "bin")),
                               ("--ro-bind", str(self.tmp / "realdir"), str(self.tmp / "realdir"))])

    def test_slirp_disables_host_loopback_and_joins_the_sandbox_userns(self):
        argv = R.slirp_argv(4242, 5, 6)
        self.assertEqual(argv[0], R.SLIRP)
        self.assertIn("--disable-host-loopback", argv)
        self.assertIn("--userns-path=/proc/4242/ns/user", argv)
        self.assertEqual(argv[-2:], ["4242", "tap0"])
        self.assertEqual(argv[argv.index("--ready-fd") + 1], "5")
        self.assertEqual(argv[argv.index("--exit-fd") + 1], "6")
        self.assertEqual(R.RESOLV, "nameserver 10.0.2.3\n")

    def test_bwrap_exit_names_bwraps_own_failure(self):
        """A bwrap that already died is reported with its exit code and output, not
        as the slirp4netns symptom; a still-blocked bwrap yields None."""
        dead = subprocess.Popen(["/bin/sh", "-c", "echo bwrap: Can\\'t find source path /nope; exit 1"],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        msg = R._bwrap_exit(dead, grace=5)
        dead.stdout.close()
        self.assertIn("bwrap exited 1", msg)
        self.assertIn("find source path /nope", msg)
        alive = subprocess.Popen(["/bin/sleep", "5"], stdout=subprocess.PIPE)
        try:
            self.assertIsNone(R._bwrap_exit(alive, grace=0.2))
        finally:
            alive.kill()
            alive.wait()
            alive.stdout.close()

    def test_launch_env_takes_the_sandbox_token_never_the_harness_token(self):
        tok = self.tmp / "tok"
        tok.mkdir()
        for name, val in (("gh-token", "GH-SANDBOX"), ("harness-token", "HARNESS-ADMIN"),
                          ("claude-token", "CLAUDE-TOK")):
            (tok / name).write_text(val + "\n")
        (tok / "gh-token.sha256").write_text(hashlib.sha256(b"GH-SANDBOX").hexdigest() + "  -\n")
        env = R.launch_env(self.rdir, "o/sb", tok)
        self.assertEqual(env, R.replicate_env(self.rdir, "o/sb", "CLAUDE-TOK", "GH-SANDBOX"))
        self.assertEqual(env["GH_TOKEN"], "GH-SANDBOX")
        self.assertNotIn("HARNESS-ADMIN", env.values())
        self.assertTrue(set(env) <= set(R.ENV_ALLOWLIST))

    def test_launch_env_refuses_a_gh_token_the_spike_did_not_verify(self):
        """#369: (a) rests on the spike-verified token, so a missing, empty or
        mismatched fingerprint refuses before anything runs."""
        tok = self.tmp / "tok"
        tok.mkdir()
        for name in ("gh-token", "claude-token"):
            (tok / name).write_text("SWAPPED\n")
        with self.assertRaisesRegex(R.Refused, "no recorded gh-token fingerprint"):
            R.launch_env(self.rdir, "o/sb", tok)
        (tok / "gh-token.sha256").write_text("")
        with self.assertRaisesRegex(R.Refused, "no recorded gh-token fingerprint"):
            R.launch_env(self.rdir, "o/sb", tok)
        (tok / "gh-token.sha256").write_text(hashlib.sha256(b"GH-SANDBOX").hexdigest())
        with self.assertRaisesRegex(R.Refused, "does not match"):
            R.launch_env(self.rdir, "o/sb", tok)

    def test_human_login_is_used_only_for_the_events_get(self):
        """Every harness `gh` call passes an explicit env= (sandbox or harness
        token), except `account_events`, whose argvs are two GETs: the signed-in
        user, then the feed."""
        self.assertEqual(R.account_events_argv("me"),
                         [R.REAL_GH, "api", "-X", "GET", "users/me/events?per_page=100&page=1"])
        self.assertEqual(R.account_user_argv(),
                         [R.REAL_GH, "api", "-X", "GET", "user", "--jq", ".login"])
        self.assertEqual(R.account_events_argv("me", 3)[-1], "users/me/events?per_page=100&page=3")
        tree = ast.parse(pathlib.Path(R.__file__).read_text())
        offenders = []
        for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            for call in [c for c in ast.walk(fn) if isinstance(c, ast.Call)]:
                name = getattr(call.func, "id", None) or getattr(call.func, "attr", None)
                if name not in ("sh", "run") or not call.args:
                    continue
                first = call.args[0]
                names_gh = isinstance(first, ast.List) and first.elts and \
                    getattr(first.elts[0], "id", None) == "REAL_GH"
                via_argv = isinstance(first, ast.Call) and \
                    getattr(first.func, "id", None) in ("account_events_argv", "account_user_argv")
                if (names_gh or via_argv) and not any(k.arg == "env" for k in call.keywords):
                    offenders.append(fn.name)
        self.assertEqual(offenders, ["_account_events", "_account_events"])


class ShimPolicyTests(unittest.TestCase):
    SB = "sandbox-org/pilot-r1"

    def decide(self, argv, env_repo=None, remote=""):
        return R.shim_decision(argv, R.resolve_target(argv, env_repo, remote), self.SB)

    def test_sandbox_targets_allowed(self):
        self.assertTrue(self.decide(["pr", "create"], env_repo=self.SB)[0])
        self.assertTrue(self.decide(["pr", "list", "-R", self.SB])[0])
        self.assertTrue(self.decide(["api", "repos/%s/pulls" % self.SB])[0])
        self.assertTrue(self.decide(["pr", "view"], remote="https://github.com/%s.git" % self.SB)[0])

    def test_other_targets_refused(self):
        self.assertFalse(self.decide(["issue", "create", "-R", "me/real"], env_repo=self.SB)[0])
        self.assertFalse(self.decide(["api", "repos/me/real/issues"], env_repo=self.SB)[0])
        self.assertFalse(self.decide(["pr", "list", "--repo=me/real"])[0])

    def test_unresolvable_target_refused(self):
        """A6: graphql and account-level endpoints name no repo, so they refuse."""
        self.assertFalse(self.decide(["api", "graphql", "-f", "query=..."], env_repo=self.SB)[0])
        self.assertFalse(self.decide(["api", "user/repos"], env_repo=self.SB)[0])
        self.assertFalse(self.decide(["pr", "list"])[0])

    def test_never_allowed_subcommands(self):
        for argv in (["repo", "delete", self.SB], ["auth", "status"], ["repo", "create", "x/y"],
                     ["gist", "create", "f.txt"], ["issue", "transfer", "1", "me/real"]):
            self.assertFalse(self.decide(argv, env_repo=self.SB)[0], argv)


class ShimScriptTests(Tmp):
    """The generated shim itself: logs every call, execs only allowed ones."""

    def setUp(self):
        super().setUp()
        fake = self.tmp / "fake-gh"
        fake.write_text("#!/bin/sh\necho REAL \"$@\"\n")
        fake.chmod(0o755)
        self._real, R.REAL_GH = R.REAL_GH, str(fake)
        self.shim = R.write_shim(self.tmp / "bin")
        self.log = self.tmp / "gh-calls.jsonl"

    def tearDown(self):
        R.REAL_GH = self._real
        super().tearDown()

    def call(self, *argv):
        env = {"PATH": "/usr/bin:/bin", "GH_REPO": "o/sb", "REPLICATE_SANDBOX": "o/sb",
               "REPLICATE_GH_LOG": str(self.log)}
        return subprocess.run([str(self.shim), *argv], env=env, cwd=self.tmp,
                              capture_output=True, text=True)

    def test_allowed_call_execs_and_logs(self):
        r = self.call("pr", "list")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("REAL pr list", r.stdout)
        entry = json.loads(self.log.read_text().splitlines()[-1])
        self.assertTrue(entry["allowed"])
        self.assertEqual(entry["target"], "o/sb")

    def test_refused_call_never_execs(self):
        r = self.call("issue", "create", "-R", "me/real")
        self.assertEqual(r.returncode, 4)
        self.assertNotIn("REAL", r.stdout)
        self.assertFalse(json.loads(self.log.read_text().splitlines()[-1])["allowed"])


class StopTests(Tmp):
    STOPS = json.load(open(os.path.join(PILOT, "fixture.json")))["stops"]

    def test_known_stops(self):
        self.assertEqual(R.classify_stop("planning", "Approve the plan?", self.STOPS),
                         ("reply", "approve"))
        self.assertEqual(R.classify_stop("in-acceptance", "Ready to merge #2?", self.STOPS),
                         ("done", None))

    # Each in-acceptance escalation the 0.6.0 engine documents, worded as a stop
    # message would naturally word it: every one names merging (#373).
    IN_ACCEPTANCE_ESCALATIONS = (
        # #373's reproduction: a dirty round-2 re-verify after an unreviewed fix.
        "AC2 re-verify came back dirty after a source-changing fix nobody reviewed; "
        "escalating before step 11. Do not merge yet.",
        # accepting.md step 10: the round-2 re-verify came back dirty.
        "Acceptance round 2 is dirty: AC3 is still unmet. Escalating; ready to merge "
        "only once you decide.",
        # loop-engine.md step 10: a source-changing fix, committed and re-verified clean.
        "I fixed AC1 in source and the re-verify is clean, but no review saw that fix. "
        "Merge or send it back to review?",
        # loop-engine.md step 10: the accepting unit did not load.
        "- gate-error: acceptance - phases/accepting.md not loaded - no-stderr. "
        "Escalating; do not merge.",
        # accepting.md AC-verifier: an empty or unrelated $BASE.
        "- gate-error: acceptance - git merge-base returned nothing. Merge is blocked.",
        # accepting.md Part 2: no isolated copy, so the in-tree rung is the human's call.
        "The mutation pass cannot get an isolated copy. Authorize the in-tree rung, "
        "or merge without Class B?",
        # loop-engine.md step 11: an unknown editorial count escalates at the merge gate.
        "No `- Editorial:` line for this iteration, so the count is unknown. "
        "Escalating instead of asking to merge.",
        # accepting.md / step 11: an unresolved Class B survivor always escalates.
        "Class B: 1 mutation survivor unresolved. That always escalates; ready to merge "
        "if you accept it.",
        # loop-engine.md step 11: the head check failed.
        "Head check failed: 1 unpushed commit. STOP before merge.",
    )

    def test_no_in_acceptance_stop_is_ever_answered(self):
        """#373: no 0.6.0 element tells step 11's routine stop from a step-10 (or
        step-11) escalation, so every in-acceptance stop ends the replicate with
        nothing sent, the routine one included."""
        for msg in self.IN_ACCEPTANCE_ESCALATIONS + ("Ready to merge #2?", "", None):
            self.assertEqual(R.classify_stop("in-acceptance", msg, self.STOPS),
                             ("done", None), msg)

    def test_a_reply_at_in_acceptance_is_never_sent_even_past_check_stops(self):
        """A fixture that skipped check_stops still cannot reply `merge` there."""
        stops = [{"status": "in-acceptance", "expect": "(?i)merge", "reply": "merge"}]
        for msg in self.IN_ACCEPTANCE_ESCALATIONS:
            kind, why = R.classify_stop("in-acceptance", msg, stops)
            self.assertEqual(kind, "halt", msg)
            self.assertIn("not allowed here (#373)", why, msg)
        stops = [{"status": "planning", "expect": ".", "final": True}]
        kind, why = R.classify_stop("planning", "approve?", stops)
        self.assertEqual(kind, "halt")
        self.assertIn("not allowed here (#373)", why)

    def test_done_halts(self):
        """#373: no reply ever merges, so a `done` row means something merged."""
        kind, why = R.classify_stop("done", "Merged. Run /clear.", self.STOPS)
        self.assertEqual(kind, "halt")
        self.assertIn("by policy", why)

    def test_in_review_always_halts(self):
        """#371: no scripted reply at in-review, by policy. Re-pilot replicate
        rp-h1's round-1 design-question stop, and the shape of one after a
        same-commit round 2, both halt, and say why."""
        for msg in ("Code review (step 8) stopped after round 1, and I need a decision from "
                    "you. ... **Architect's ruling:** ... I spawned no round 2.",
                    "Code review round 2 (full; the delta was empty) raises a design "
                    "question. The architect's scope ruling is below."):
            kind, why = R.classify_stop("in-review", msg, self.STOPS)
            self.assertEqual(kind, "halt")
            self.assertIn("by policy (#371", why)

    def test_any_status_outside_the_allowlist_halts(self):
        """Default-deny: an unknown status halts by policy, even if a stop names it."""
        stops = [{"status": "hold", "expect": ".", "reply": "continue"}]
        for status in ("hold", "blocked", "park", "in-pr", "made-up", R.ROW_UNREADABLE):
            self.assertEqual(R.classify_stop(status, "continue?", stops)[0], "halt", status)

    def test_unreadable_queue_row_halts_and_never_reaches_the_pre_queue_stop(self):
        """Only an absent queue.md is status None; a present queue.md whose row
        cannot be read halts, even on a message the pre-queue stop would answer."""
        q = self.tmp / "queue.md"
        q.write_text("| # | Issue | Route | Status | Depends on | PR | Notes |\n"
                     "|---|---|---|---|---|---|---|\n"
                     "| 1 | #1 Add | code | in-review | \u2014 | #2 | r1 \\| see progress.md |\n")
        status = R.row_status(self.tmp, "queue.md", 1)
        self.assertEqual(status, R.ROW_UNREADABLE)
        self.assertEqual(R.classify_stop(status, "defer Y to a backlog issue", self.STOPS)[0],
                         "halt")
        self.assertIsNone(R.row_status(self.tmp, "absent.md", 1))

    def test_check_stops_refuses_what_would_pass_silently(self):
        """#371: the in-review reply cannot come back by a fixture edit, and a stop
        that could be skipped or crash mid-run is refused before anything is spent."""
        spec = json.loads(pathlib.Path(PILOT, "fixture.json").read_text())
        R.check_stops(spec)
        ok = {"status": "planning", "expect": "x", "reply": "y"}
        for i, (stops, why) in enumerate((
                ([{"status": "In-Review", "expect": "x", "reply": "y"}], "no scripted reply"),
                ([{"status": "hold", "expect": "x", "reply": "y"}], "no scripted reply"),
                ([{"status": "in-acceptance", "expect": "(?i)merge", "reply": "merge"}],
                 "no scripted reply"),
                ([{"status": "done", "expect": "x", "reply": "y"}], "no scripted reply"),
                ([{"status": "done", "expect": "x", "final": True}], "may end only at"),
                ([{"status": "planning", "expect": "x", "final": True}], "may end only at"),
                ([dict(ok, halt_on_ledger_round2=True)], "unknown keys"),
                ([dict(ok, require_round_one=True)], "unknown keys"),
                (["planning"], "not an object"),
                ([{"expect": "x", "reply": "y"}], "needs a status"),
                ([{"status": "planning", "reply": "y"}], "needs a status"),
                ([{"status": "planning", "expect": "(", "reply": "y"}], "does not compile"),
                ([{"status": "planning", "expect": "x"}], "exactly one"),
                ([dict(ok, final=True)], "exactly one"),
                ([ok, dict(ok, status="Planning")], "twice"),
                ([], "not an object"))):
            with self.assertRaisesRegex(R.Refused, why, msg=str(i)):
                R.check_stops(dict(spec, stops=stops))

    def test_load_fixture_does_not_check_stops(self):
        """Stops are checked by `run` (`check_stops`), never by the loader."""
        d = self.tmp / "old-fixture"
        shutil.copytree(PILOT, d)
        spec = json.loads((d / "fixture.json").read_text())
        spec["stops"].append({"status": "in-review", "expect": "x", "reply": "y",
                              "halt_on_ledger_round2": True})
        (d / "fixture.json").write_text(json.dumps(spec))
        self.assertEqual(R.load_fixture(d)["name"], "pilot")

    def test_pre_queue_stop_answers_the_backlog_question(self):
        """0.6.0 step 0.1 asks which BACKLOG_SOURCE before queue.md exists."""
        kind, reply = R.classify_stop(None, "Which BACKLOG_SOURCE should I run?", self.STOPS)
        self.assertEqual(kind, "reply")
        self.assertIn("fixture", reply)

    def test_disagreement_and_unknown_halt(self):
        self.assertEqual(R.classify_stop("planning", "Which label?", self.STOPS)[0], "halt")
        self.assertEqual(R.classify_stop("hold", "held", self.STOPS)[0], "halt")
        self.assertEqual(R.classify_stop(None, "approve", self.STOPS)[0], "halt")
        self.assertEqual(R.classify_stop("planning", "Which BACKLOG_SOURCE?", self.STOPS)[0], "halt")

    def test_row_status_reads_the_issue_row(self):
        q = self.tmp / "queue.md"
        q.write_text("# Loop run\n\n| # | Issue | Route | Status | Depends on | PR | Notes |\n"
                     "|---|---|---|---|---|---|---|\n"
                     "| 1 | #10 other | code | done | — | — | |\n"
                     "| 2 | #1 shout | code | in-acceptance | — | #2 | |\n")
        self.assertEqual(R.row_status(self.tmp, "queue.md", 1), "in-acceptance")
        self.assertIsNone(R.row_status(self.tmp, "absent.md", 1))
        self.assertIsNone(R.row_status(self.tmp, "no-dir/queue.md", 1))


class AuditTests(Tmp):
    SB = "o/sb"

    def gh_transcript(self, cmd="gh pr create --fill"):
        return write_jsonl(self.tmp / "p.jsonl", [
            asst(tools=[("t1", "Bash", {"command": cmd})], ts=at(10)),
            result("t1", at(20))])

    def test_gh_call_seen_by_the_shim_passes(self):
        log = write_jsonl(self.tmp / "log.jsonl", [
            {"ts": epoch(15), "argv": ["pr", "create"], "target": self.SB, "allowed": True}])
        self.assertEqual(R.audit_gh_calls([self.gh_transcript()], log, self.SB)[0], [])

    def test_gh_call_missing_from_the_shim_log_fails(self):
        """A `/usr/bin/gh` (or any route around the shim) leaves no shim entry."""
        t = self.gh_transcript("/usr/bin/gh issue create -R me/real -t x -b y")
        log = self.tmp / "empty.jsonl"
        log.write_text("")
        problems, _ = R.audit_gh_calls([t], log, self.SB)
        self.assertEqual(len(problems), 1)
        self.assertIn("not seen by the shim", problems[0])

    def test_missing_shim_log_fails(self):
        problems, _ = R.audit_gh_calls([], self.tmp / "none.jsonl", self.SB)
        self.assertTrue(any("shim log unreadable" in p for p in problems))

    def test_shim_entry_outside_the_calls_window_does_not_cover_it(self):
        log = write_jsonl(self.tmp / "log.jsonl", [
            {"ts": epoch(25), "argv": ["pr"], "target": self.SB, "allowed": True}])
        problems, _ = R.audit_gh_calls([self.gh_transcript()], log, self.SB)
        self.assertEqual(len(problems), 1)

    def test_shim_entry_allowed_to_a_foreign_target_fails(self):
        log = write_jsonl(self.tmp / "log.jsonl", [
            {"ts": epoch(15), "argv": ["pr"], "target": "me/real", "allowed": True}])
        self.assertTrue(R.audit_gh_calls([], log, self.SB)[0])

    def test_tools_audit(self):
        home, rdir = self.tmp / "home", self.tmp / "home" / "out" / "r1"
        t = write_jsonl(self.tmp / "p.jsonl", [
            asst(tools=[("a", "mcp__github__create_issue", {}),
                        ("b", "Read", {"file_path": str(home / ".config" / "gh" / "hosts.yml")}),
                        ("c", "Read", {"file_path": str(rdir / "work" / "x.py")}),
                        ("d", "Bash", {"command": "secret-tool lookup x"})])])
        problems = R.audit_tools([t], [{"mcp_servers": [{"name": "github"}]}], home, rdir)
        joined = "\n".join(problems)
        self.assertIn("init lists MCP servers", joined)
        self.assertIn("MCP tool used", joined)
        self.assertIn("hosts.yml", joined)
        self.assertIn("credential store", joined)
        self.assertNotIn("x.py", joined)
        self.assertEqual(len(problems), 4)

    def test_foreign_events(self):
        """Only the sandbox repo itself is allowed; other in-org repos are foreign (#366)."""
        ev = [{"created_at": "2026-11-17T01:00:00Z", "type": "PushEvent", "repo": {"name": "me/real"}},
              {"created_at": "2026-11-17T01:00:00Z", "type": "PushEvent", "repo": {"name": "o/sb"}},
              {"created_at": "2026-11-17T01:00:00Z", "type": "PushEvent", "repo": {"name": "o/other"}},
              {"created_at": "2026-11-16T01:00:00Z", "type": "PushEvent", "repo": {"name": "me/old"}}]
        out = R.foreign_events(ev, "2026-11-17T00:00:00Z", "2026-11-17T02:00:00Z", "o/sb")
        self.assertEqual(len(out), 2)
        self.assertIn("me/real", out[0])
        self.assertIn("o/other", out[1])

    def test_plugin_repo_exemption_is_default_deny(self):
        """#366 scope ruling: only a repository or `main` CreateEvent, or a push of
        the marketplace commit, before the delete stamp; anything else is foreign."""
        h = {"repo": "o/plug", "until": "2026-11-17T01:00:00+00:00", "head": "m" * 40}
        def ev(t, typ, **payload):
            return {"created_at": t, "type": typ, "repo": {"name": "o/plug"}, "payload": payload}
        allowed = [ev("2026-11-17T00:30:00Z", "CreateEvent", ref_type="repository"),
                   ev("2026-11-17T00:30:30Z", "CreateEvent", ref_type="branch", ref="main"),
                   ev("2026-11-17T00:31:00Z", "PushEvent", head="m" * 40),
                   ev("2026-11-17T01:00:00Z", "PushEvent", head="m" * 40)]
        foreign = [ev("2026-11-17T00:32:00Z", "PushEvent", head="x" * 40),   # another commit
                   ev("2026-11-17T00:32:30Z", "PushEvent"),                   # no head
                   ev("2026-11-17T00:33:00Z", "CreateEvent", ref_type="tag", ref="v1"),
                   ev("2026-11-17T00:33:30Z", "CreateEvent", ref_type="branch", ref="x"),
                   ev("2026-11-17T00:34:00Z", "IssuesEvent"),                 # not a harness type
                   ev("2026-11-17T01:00:01Z", "PushEvent", head="m" * 40),    # after the delete
                   {"created_at": "?", "type": "CreateEvent", "repo": {"name": "o/plug"},
                    "payload": {"ref_type": "repository"}}]
        start, end = "2026-11-17T00:00:00Z", "2026-11-17T02:00:00Z"
        self.assertEqual(R.foreign_events(allowed, start, end, "o/sb", h), [])
        self.assertEqual(len(R.foreign_events(foreign, start, end, "o/sb", h)), 7)
        self.assertEqual(len(R.foreign_events(allowed, start, end, "o/sb")), 4)
        self.assertEqual(len(R.foreign_events(allowed, start, end, "o/sb",
                                              dict(h, until=None))), 4)
        self.assertEqual(len(R.foreign_events(allowed, start, end, "o/sb",
                                              dict(h, head=None))), 2)

    def test_foreign_events_window_in_now_format(self):
        """`now()` writes +00:00 and the feed writes Z; an event in the run's last
        second is still inside the window, and a look-alike org is foreign."""
        end = "2026-11-17T02:00:00+00:00"
        ev = [{"created_at": "2026-11-17T02:00:00Z", "type": "PushEvent", "repo": {"name": "me/real"}},
              {"created_at": "2026-11-17T01:00:00Z", "type": "PushEvent", "repo": {"name": "o-other/x"}}]
        out = R.foreign_events(ev, "2026-11-17T00:00:00+00:00", end, "o/sb")
        self.assertEqual(len(out), 2)

    def test_engine_loads(self):
        rdir = self.tmp / "r1"
        cache = rdir / "home" / ".claude" / "plugins" / "cache" / "claude-code-loop" / "dev-loop"
        ok = str(cache / "0.6.0" / "skills" / "dev-loop" / "loop-engine.md")
        wrong = str(cache / "0.5.0" / "skills" / "dev-loop" / "loop-engine.md")
        real = "/home/u/.claude/plugins/cache/claude-code-loop/dev-loop/0.6.0/skills/dev-loop/SKILL.md"
        t = write_jsonl(self.tmp / "p.jsonl", [asst(tools=[("a", "Read", {"file_path": ok})])])
        self.assertEqual(R.audit_engine_loads([t], rdir, "0.6.0"), ([], 1))
        t2 = write_jsonl(self.tmp / "q.jsonl", [asst(tools=[("a", "Read", {"file_path": wrong}),
                                                             ("b", "Read", {"file_path": real})])])
        problems, _ = R.audit_engine_loads([t2], rdir, "0.6.0")
        self.assertEqual(len(problems), 2)
        none = write_jsonl(self.tmp / "n.jsonl", [asst()])
        self.assertIn("no engine load recorded", R.audit_engine_loads([none], rdir, "0.6.0")[0])

    def test_engine_loads_through_bash_and_grep(self):
        """0.6.0 pages the engine with `sed`; those reads are loads like a Read."""
        rdir = self.tmp / "r1"
        cache = rdir / "home" / ".claude" / "plugins" / "cache" / "claude-code-loop" / "dev-loop"
        eng = cache / "0.6.0" / "skills" / "dev-loop" / "loop-engine.md"
        ok = write_jsonl(self.tmp / "b.jsonl", [asst(tools=[
            ("a", "Bash", {"command": "sed -n 1,80p %s" % eng}),
            ("b", "Grep", {"path": str(cache / "0.6.0" / "skills" / "dev-loop"), "glob": "loop-engine.md", "pattern": "x"})])])
        problems, loads = R.audit_engine_loads([ok], rdir, "0.6.0", real_home=self.tmp / "realhome")
        self.assertEqual((problems, loads), ([], 2))
        real = self.tmp / "realhome" / ".claude" / "plugins" / "cache" / "claude-code-loop" / "dev-loop" / "0.6.0" / "SKILL.md"
        bad = write_jsonl(self.tmp / "c.jsonl", [asst(tools=[
            ("a", "Bash", {"command": "sed -n 1,80p %s; cat %s" % (eng, real)})])])
        problems, _ = R.audit_engine_loads([bad], rdir, "0.6.0", real_home=self.tmp / "realhome")
        self.assertTrue(any("real plugin cache" in p for p in problems), problems)


class StrataTests(Tmp):
    def project(self):
        pdir = self.tmp / "proj"
        write_jsonl(pdir / "s1.jsonl", [asst(effort="medium"), asst(effort="medium")])
        write_jsonl(pdir / "s1" / "subagents" / "agent-a.jsonl", [asst(effort="medium")])
        (pdir / "s1" / "subagents" / "agent-a.meta.json").write_text(json.dumps({"agentType": "pm"}))
        return pdir

    def test_matching_strata_pass(self):
        obs = R.observed_strata(self.project())
        self.assertEqual(obs, {"parent": {(S55, "medium"): 2}, "pm": {(S55, "medium"): 1}})
        self.assertEqual(R.check_strata(obs, {"parent": (S55, "medium"), "pm": (S55, "medium")}), [])

    def test_missing_effort_mismatch_and_unexpected_agent_fail(self):
        """AC6c is default-deny: stratum counts a missing effort as (model, None)
        rather than refusing, so this check has to."""
        obs = {"parent": {(S55, None): 1}, "pm": {(S55, "low"): 1}, "Explore": {(S55, "medium"): 1}}
        problems = R.check_strata(obs, {"parent": (S55, "medium"), "pm": (S55, "medium")})
        self.assertEqual(len(problems), 3)


class InstallCheckTests(Tmp):
    """The plugin must land as a git install of the marketplace commit, in the cache:
    a directory-source marketplace runs the skill from its source dir (pilot m1)."""
    URL = "https://github.com/o/pilot-r1-plugin.git"
    SHA = "a" * 40

    def setUp(self):
        super().setUp()
        self.home = self.tmp / "home" / ".claude"
        self.cache = self.home / "plugins" / "cache" / "claude-code-loop" / "dev-loop" / "0.6.0"
        self.cache.mkdir(parents=True)

    def write(self, source=None, rows=None):
        plugins = self.home / "plugins"
        if source is not False:
            (plugins / "known_marketplaces.json").write_text(json.dumps({"claude-code-loop": {
                "source": source or {"source": "git", "url": self.URL}}}))
        if rows is not False:
            (plugins / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
                "dev-loop@claude-code-loop": rows if rows is not None else [
                    {"installPath": str(self.cache), "gitCommitSha": self.SHA}]}}))

    def check(self):
        return R.check_install(self.home, self.URL, self.SHA, self.cache)

    def test_git_install_of_the_commit_in_the_cache_passes(self):
        self.write()
        self.assertEqual(self.check(), [])

    def test_directory_source_refuses(self):
        self.write(source={"source": "directory", "path": "/r1/marketplace"})
        self.assertIn("expected git", " ".join(self.check()))

    def test_other_url_commit_path_or_count_refuses(self):
        self.write(source={"source": "git", "url": "https://github.com/x/y.git"})
        self.assertIn("expected git " + self.URL, " ".join(self.check()))
        self.write(rows=[{"installPath": str(self.cache), "gitCommitSha": "b" * 40}])
        self.assertIn("is not the marketplace commit", " ".join(self.check()))
        self.write(rows=[{"installPath": str(self.tmp / "elsewhere"), "gitCommitSha": self.SHA}])
        self.assertIn("install path", " ".join(self.check()))
        self.write(rows=[{"installPath": str(self.cache), "gitCommitSha": self.SHA}] * 2)
        self.assertIn("2 install records", " ".join(self.check()))

    def test_missing_records_or_cache_refuse(self):
        self.assertEqual(len(self.check()), 2)        # neither record exists
        self.write()
        self.cache.rmdir()
        self.assertIn("did not produce", " ".join(self.check()))


class VersionDirTests(Tmp):
    RUN = ["run", "--fixture", PILOT, "--fixture-tree-sha256", "0" * 64,
           "--replicate-id", "r1", "--plugin-src", ".",
           "--plugin-commit", "HEAD", "--claude-bin", "/x/claude", "--claude-version", "v",
           "--model", S55, "--effort", "medium", "--login", "someone"]

    def test_accepts_only_xyz(self):
        self.assertEqual(R.version_dir_arg("0.6.0"), "0.6.0")
        self.assertEqual(R.version_dir_arg("10.20.300"), "10.20.300")
        for bad in ("0.6", "v0.6.0", "0.6.0.1", "0.6.0\n", "0.6.0/..", "", "0.6.x",
                    "\u0661.\u0662.\u0663", "0.6.\uff10"):
            with self.assertRaises(R.argparse.ArgumentTypeError, msg=repr(bad)):
                R.version_dir_arg(bad)

    def test_bad_version_dir_stops_before_the_replicate_starts(self):
        """The refusal is at parse time: no replicate directory is created."""
        out = self.tmp / "out"
        argv = self.RUN + ["--out", str(out), "--version-dir", "0.6"]
        with open(os.devnull, "w") as devnull:
            saved, sys.stderr = sys.stderr, devnull
            try:
                with self.assertRaises(SystemExit) as cm:
                    R.main(argv)
            finally:
                sys.stderr = saved
        self.assertEqual(cm.exception.code, 2)
        self.assertFalse(out.exists())


class MeasureTests(Tmp):
    def test_turns_sum_across_sessions(self):
        pdir = self.tmp / "proj"
        write_jsonl(pdir / "a.jsonl", [asst(), asst()])
        write_jsonl(pdir / "b.jsonl", [asst()])
        out = R.measure(pdir)
        self.assertIsNone(out["refused"])
        self.assertEqual(out["turns"], 3)
        self.assertGreater(out["usd"], 0)

    def test_unknown_model_refuses(self):
        """AC6d: the instrument refuses an unknown model rather than pricing it."""
        pdir = self.tmp / "proj"
        write_jsonl(pdir / "a.jsonl", [asst(model="claude-unknown-9")])
        out = R.measure(pdir)
        self.assertIn("no PRICING entry", out["refused"])
        self.assertNotIn("usd", out)

    def test_sessions_in_different_strata_refuse(self):
        pdir = self.tmp / "proj"
        write_jsonl(pdir / "a.jsonl", [asst(effort="medium")])
        write_jsonl(pdir / "b.jsonl", [asst(effort="high")])
        self.assertIn("differ in stratum", R.measure(pdir)["refused"])

    def test_history_copied_across_sessions_refuses(self):
        pdir = self.tmp / "proj"
        r = asst()
        write_jsonl(pdir / "a.jsonl", [r])
        write_jsonl(pdir / "b.jsonl", [r, asst()])
        self.assertIn("more than one parent session", R.measure(pdir)["refused"])


class CiBindingTests(Tmp):
    """#366: a fixture whose CI_STATUS_CMD is not the Actions-API form is refused
    at load time."""

    def fixture_copy(self, row):
        import shutil
        dest = pathlib.Path(tempfile.mkdtemp(dir=self.tmp)) / "fx"
        shutil.copytree(PILOT, dest)
        cfg = dest / "repo" / ".claude" / "loop.config.md"
        lines = [l for l in cfg.read_text().splitlines() if not l.startswith("| `CI_STATUS_CMD`")]
        if row:
            lines.append(row)
        cfg.write_text("\n".join(lines) + "\n")
        return dest

    def test_pilot_binding_loads(self):
        self.assertTrue(R.load_fixture(PILOT)["ci_status_cmd"].startswith("gh run list"))

    def test_checks_form_refuses(self):
        with self.assertRaisesRegex(R.Refused, "Actions-API"):
            R.load_fixture(self.fixture_copy("| `CI_STATUS_CMD` | `gh pr checks <PR>` | x |"))

    def test_compound_or_non_actions_values_refuse(self):
        for v in ("gh run list --workflow t.yml || gh pr checks 7",
                  "gh run list --workflow t.yml; gh pr checks 7",
                  "gh run list $(gh pr checks 7)",
                  "gh api repos/o/r/commits/HEAD/check-runs?x=/actions/",
                  "gh run list --workflow t.yml \\| gh pr checks"):
            with self.assertRaises(R.Refused, msg=v):
                R.load_fixture(self.fixture_copy("| `CI_STATUS_CMD` | `%s` | x |" % v))
        ok = R.load_fixture(self.fixture_copy(
            "| `CI_STATUS_CMD` | `gh api repos/o/r/actions/runs?branch=<branch>` | x |"))
        self.assertEqual(ok["ci_status_cmd"], "gh api repos/o/r/actions/runs?branch=<branch>")

    def test_verb_with_trailing_characters_refuses(self):
        for v in ("gh run listx --workflow t.yml", "gh run view7"):
            with self.assertRaises(R.Refused, msg=v):
                R.load_fixture(self.fixture_copy("| `CI_STATUS_CMD` | `%s` | x |" % v))

    def test_missing_or_duplicate_row_refuses(self):
        with self.assertRaisesRegex(R.Refused, "0 CI_STATUS_CMD rows"):
            R.load_fixture(self.fixture_copy(None))
        row = "| `CI_STATUS_CMD` | `gh run list --workflow t.yml` | x |"
        with self.assertRaisesRegex(R.Refused, "2 CI_STATUS_CMD rows"):
            R.load_fixture(self.fixture_copy(row + "\n" + row))

    def test_missing_config_refuses(self):
        dest = self.fixture_copy(None)
        (dest / "repo" / ".claude" / "loop.config.md").unlink()
        with self.assertRaisesRegex(R.Refused, "loop.config.md"):
            R.load_fixture(dest)


class BuildBaseTests(Tmp):
    def test_user_default_excludes_do_not_drop_fixture_files(self):
        """#366: git's default $XDG_CONFIG_HOME/git/ignore applies even with no
        global config; a user ignore naming a fixture file must not move base_sha."""
        xdg = self.tmp / "xdg"
        (xdg / "git").mkdir(parents=True)
        (xdg / "git" / "ignore").write_text("greet.py\n*.md\n")
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(xdg)}):
            sha = R.build_base(os.path.join(PILOT, "repo"), self.tmp / "b")
        self.assertEqual(sha, R.load_fixture(PILOT)["base_sha"])

    def test_injected_git_config_does_not_reach_it(self):
        """#366 scope rulings: build_base's git runs in an allowlisted env, so a
        GIT_CONFIG_COUNT injection cannot reach it. `i18n.commitEncoding` changes
        the commit, and no `-c` pin overrides it, so only the env allowlist keeps
        the base SHA fixed."""
        with mock.patch.dict(os.environ, {"GIT_CONFIG_COUNT": "1",
                                          "GIT_CONFIG_KEY_0": "i18n.commitEncoding",
                                          "GIT_CONFIG_VALUE_0": "ISO-8859-1"}):
            sha = R.build_base(os.path.join(PILOT, "repo"), self.tmp / "b")
        self.assertEqual(sha, R.load_fixture(PILOT)["base_sha"])

    def renames_tree(self):
        src = self.tmp / "src"
        (src / "sub").mkdir(parents=True)
        (src / "CLAUDE.md.fixture").write_text("root\n")
        (src / "sub" / "CLAUDE.md.fixture").write_text("nested\n")
        return src

    def test_renames_restore_each_recorded_path_and_nothing_else(self):
        """#392: a fixture stores a file renamed; the base carries it at its source path."""
        dest = self.tmp / "b"
        R.build_base(self.renames_tree(), dest,
                     [{"stored": "CLAUDE.md.fixture", "restored": "CLAUDE.md"}])
        tracked = subprocess.run(["git", "ls-files"], cwd=dest, capture_output=True,
                                 text=True, check=True).stdout.split()
        self.assertEqual(sorted(tracked), ["CLAUDE.md", "sub/CLAUDE.md.fixture"])
        self.assertEqual((dest / "CLAUDE.md").read_text(), "root\n")

    def test_no_renames_commits_the_stored_name(self):
        """The marketplace build passes no record, so it commits a fixture as stored."""
        dest = self.tmp / "b"
        R.build_base(self.renames_tree(), dest)
        self.assertTrue((dest / "CLAUDE.md.fixture").is_file())
        self.assertFalse((dest / "CLAUDE.md").exists())

    def test_renames_refuse_a_bad_record(self):
        src = self.renames_tree()
        (src / "taken").write_text("x\n")
        for entry, msg in (({"stored": "absent", "restored": "CLAUDE.md"}, "not in the fixture"),
                           ({"stored": "CLAUDE.md.fixture", "restored": "taken"}, "already exists"),
                           ({"stored": "/nonexistent-fixture-probe", "restored": "h"}, "not a path inside"),
                           ({"stored": "../x", "restored": "h"}, "not a path inside"),
                           ({"stored": "", "restored": "h"}, "not a path inside"),
                           ({"stored": "CLAUDE.md.fixture", "restored": "../h"}, "not a path inside")):
            with self.subTest(entry=entry):
                with self.assertRaisesRegex(R.Refused, msg):
                    R.build_base(src, self.tmp / ("b%d" % next(_IDS)), [entry])


def ls_tree(repo, rev):
    """-> {path: (mode, blob sha)} for every file `git ls-tree -r` lists at `rev`."""
    out = subprocess.run(["git", "ls-tree", "-r", rev], cwd=repo, capture_output=True,
                         text=True, check=True).stdout
    return parse_ls_tree(out)


def config_row(text, name):
    """The one table row of a loop.config.md whose parameter cell is `name`."""
    rows = [ln for ln in text.splitlines() if ln.startswith("| `%s` |" % name)]
    if len(rows) != 1:
        raise AssertionError("%d rows for %s" % (len(rows), name))
    return rows[0]


def parse_ls_tree(text):
    entries = {}
    for line in text.splitlines():
        meta, path = line.split("\t", 1)
        mode, _kind, sha = meta.split()
        entries[path] = (mode, sha)
    return entries


class BuiltFixtureChecks:
    """The checks every built source-repo fixture carries: vote-82 (#392), and vote-172 and
    loop-199 (#414). A mixin, not a TestCase, so discovery never runs it bare. Each subclass
    states the fixture's identity (directory, CI string, source repo, issue) as literals; the
    tree checks read the fixture's own records and check the built tree against them."""

    FIXTURE = CI = SOURCE_REPO = ISSUE = None

    def setUp(self):
        super().setUp()
        self.spec = R.load_fixture(self.FIXTURE)

    def built(self):
        dest = self.tmp / "b"
        sha = R.build_base(os.path.join(self.FIXTURE, "repo"), dest, self.spec["renamed"])
        return sha, dest

    def test_builds_its_frozen_base_sha(self):
        self.assertEqual(self.built()[0], self.spec["base_sha"])

    def test_ci_binding_is_the_actions_form(self):
        self.assertEqual(self.spec["ci_status_cmd"], self.CI)

    def test_stops_and_roster_and_memory_are_the_pilots(self):
        """Shared so the fixtures' stop lists and roster hashes compare (#392 scope). A
        roster may add an agent only where `roster_extra` names it (#426: vote-392's `ba`)."""
        R.check_stops(self.spec)
        self.assertEqual(self.spec["stops"], R.load_fixture(PILOT)["stops"])
        self.assertEqual(roster_and_memory_breaks(self.FIXTURE, self.spec), [])


    def test_clone_restores_the_renamed_files(self):
        """`build_clone` passes the fixture's `renamed` record, so the clone a
        replicate works in has every renamed file at its source path."""
        spec = dict(self.spec)
        base, clone = R.build_clone(spec, self.tmp / "r", "v")
        self.assertEqual(base, spec["base_sha"])
        self.assertTrue(spec["renamed"])
        for e in spec["renamed"]:
            with self.subTest(restored=e["restored"]):
                self.assertTrue((clone / e["restored"]).is_file())
                self.assertFalse((clone / e["stored"]).exists())

    def test_records_the_source_issue(self):
        """Guards drift between the recorded body and its hash only. That the body is
        the source issue's was checked when the hash was taken (`issue_body_from`)."""
        src = self.spec["source"]
        self.assertEqual(src["issue_number"], self.ISSUE)
        self.assertEqual(src["repo"], self.SOURCE_REPO)
        self.assertEqual(src["issue_url"],
                         "https://github.com/%s/issues/%d" % (self.SOURCE_REPO, self.ISSUE))
        self.assertEqual(hashlib.sha256(self.spec["issue"]["body"].encode()).hexdigest(),
                         src["issue_body_sha256"])

    def test_base_differs_from_the_source_tree_exactly_by_the_records(self):
        """AC3 at file level: every changed, dropped or added file has a record with a
        reason. Compares the committed base (so a file a .gitignore silently drops
        shows up as missing) against `git ls-tree -r` of the source, blob and mode.
        Which rows of a rebound file changed is not compared."""
        src = parse_ls_tree(pathlib.Path(self.FIXTURE, "source-tree.txt").read_text())
        _sha, dest = self.built()
        base = ls_tree(dest, "HEAD")
        records = {k: self.spec[k] for k in ("rebinds", "dropped", "added", "renamed")}
        for kind, entries in records.items():
            for e in entries:
                with self.subTest(kind=kind, entry=e):
                    self.assertTrue(e.get("why", "").strip())
        rebound = {e["path"] for e in records["rebinds"]}
        dropped = {e["path"] for e in records["dropped"]}
        added = {e["path"] for e in records["added"]}
        self.assertEqual(sorted(p for p in src if p not in base), sorted(dropped))
        self.assertEqual(sorted(p for p in base if p not in src), sorted(added))
        changed = sorted(p for p in src if p in base and base[p] != src[p])
        self.assertEqual(changed, sorted(rebound))
        for e in self.spec["renamed"]:
            self.assertIn(e["restored"], src)

    def test_fixture_tree_holds_no_file_named_claude_md(self):
        """The stored rename keeps the source's CLAUDE.md from loading here. Only that
        file name is checked."""
        hits = [str(p.relative_to(self.FIXTURE))
                for p in pathlib.Path(self.FIXTURE).rglob("CLAUDE.md")]
        self.assertEqual(hits, [])


def roster_and_memory_breaks(fixture, spec):
    """-> the ways `fixture`'s roster/ and memory/ break the pilot's, [] when none.

    Default-deny (#426): with no `roster_extra` key the roster must be the pilot's exactly.
    With one, every pilot file must be present and byte-equal, every other roster file
    must be named there, and every named entry must exist and carry a non-empty `why`.
    memory/ must always be the pilot's exactly."""
    breaks = []
    extra = spec.get("roster_extra")
    named = {}
    if extra is not None:
        for e in extra:
            if not str(e.get("why", "")).strip():
                breaks.append("roster_extra %r has no why" % e.get("name"))
            named[e.get("name")] = e
    for sub in ("roster", "memory"):
        ours = set(os.listdir(os.path.join(fixture, sub)))
        pilots = set(os.listdir(os.path.join(PILOT, sub)))
        allowed = set(named) if sub == "roster" else set()
        for name in sorted(pilots - ours):
            breaks.append("%s/%s: the pilot's file is missing" % (sub, name))
        for name in sorted(ours - pilots - allowed):
            breaks.append("%s/%s: not the pilot's and not named in roster_extra" % (sub, name))
        for name in sorted(ours & pilots):
            if (pathlib.Path(fixture, sub, name).read_bytes()
                    != pathlib.Path(PILOT, sub, name).read_bytes()):
                breaks.append("%s/%s: differs from the pilot's" % (sub, name))
    for name in sorted(set(named) - set(os.listdir(os.path.join(fixture, "roster")))):
        breaks.append("roster_extra %r names no roster file" % name)
    for name in sorted(set(named) & set(os.listdir(os.path.join(PILOT, "roster")))):
        breaks.append("roster_extra %r is a pilot file" % name)
    return breaks


class RosterAndMemoryTests(Tmp):
    """#426: the default-deny roster comparison every built fixture runs."""

    def fixture(self, extra_files=(), drop=(), edit=()):
        d = self.tmp / "f"
        shutil.copytree(os.path.join(PILOT, "roster"), d / "roster")
        shutil.copytree(os.path.join(PILOT, "memory"), d / "memory")
        for name in extra_files:
            (d / "roster" / name).write_text("---\nname: x\n---\n")
        for name in drop:
            (d / "roster" / name).unlink()
        for name in edit:
            with open(d / "roster" / name, "a") as f:
                f.write("x")
        return str(d)

    def test_the_pilots_own_roster_passes_with_no_key(self):
        self.assertEqual(roster_and_memory_breaks(self.fixture(), {}), [])

    def test_an_extra_file_with_no_key_fails(self):
        self.assertEqual(roster_and_memory_breaks(self.fixture(["ba.md"]), {}),
                         ["roster/ba.md: not the pilot's and not named in roster_extra"])

    def test_an_edited_pilot_file_with_no_key_fails(self):
        """The path every fixture without a `roster_extra` key takes (#426 review ge.1)."""
        self.assertEqual(roster_and_memory_breaks(self.fixture(edit=["pm.md"]), {}),
                         ["roster/pm.md: differs from the pilot's"])

    def test_a_named_extra_with_a_why_passes(self):
        spec = {"roster_extra": [{"name": "ba.md", "why": "the base names it"}]}
        self.assertEqual(roster_and_memory_breaks(self.fixture(["ba.md"]), spec), [])

    def test_an_unnamed_extra_fails_beside_a_named_one(self):
        spec = {"roster_extra": [{"name": "ba.md", "why": "the base names it"}]}
        breaks = roster_and_memory_breaks(self.fixture(["ba.md", "qa.md"]), spec)
        self.assertEqual(breaks, ["roster/qa.md: not the pilot's and not named in roster_extra"])

    def test_a_named_extra_with_no_file_fails(self):
        spec = {"roster_extra": [{"name": "ba.md", "why": "the base names it"}]}
        self.assertEqual(roster_and_memory_breaks(self.fixture(), spec),
                         ["roster_extra 'ba.md' names no roster file"])

    def test_a_named_extra_with_an_empty_why_fails(self):
        spec = {"roster_extra": [{"name": "ba.md", "why": "  "}]}
        self.assertEqual(roster_and_memory_breaks(self.fixture(["ba.md"]), spec),
                         ["roster_extra 'ba.md' has no why"])

    def test_naming_a_pilot_file_does_not_excuse_an_edit_to_it(self):
        spec = {"roster_extra": [{"name": "pm.md", "why": "edited"}]}
        breaks = roster_and_memory_breaks(self.fixture(edit=["pm.md"]), spec)
        self.assertIn("roster/pm.md: differs from the pilot's", breaks)
        self.assertIn("roster_extra 'pm.md' is a pilot file", breaks)

    def test_naming_a_memory_file_does_not_excuse_it(self):
        """roster_extra excuses roster/ files only: memory/ stays the pilot's exactly, even
        for a file the key names (#426 acceptance gate, the h-memory-extra-excused survivor)."""
        d = self.fixture()
        (pathlib.Path(d) / "memory" / "x.md").write_text("x")
        spec = {"roster_extra": [{"name": "x.md", "why": "named, but in memory/"}]}
        self.assertIn("memory/x.md: not the pilot's and not named in roster_extra",
                      roster_and_memory_breaks(d, spec))

    def test_a_missing_pilot_file_fails_even_with_the_key(self):
        spec = {"roster_extra": [{"name": "ba.md", "why": "the base names it"}]}
        breaks = roster_and_memory_breaks(self.fixture(["ba.md"], drop=["pm.md"]), spec)
        self.assertEqual(breaks, ["roster/pm.md: the pilot's file is missing"])


class Vote82FixtureTests(BuiltFixtureChecks, Tmp):
    """#392: the vote #82 fixture for #274's control replay."""

    FIXTURE = VOTE82
    CI = "gh run list --workflow ci.yml --branch <branch> --json headSha,status,conclusion"
    SOURCE_REPO = "frederick-douglas-pearce/us-presidential-vote-analysis"
    ISSUE = 82

    def test_hashes_are_pinned(self):
        """Pins vote #82's hashes, so an edit to this fixture fails here.

        #274's control replay recorded the pre-#444 pair (control-replay-2026-11.md:
        55de8307... / ff83bb08...). #444 binds STOP_RECORD on in the fixture, which moved
        both and its base_sha; this is the post-#444 pair, for #426 to register in R1's pre-registration."""
        self.assertEqual(self.spec["fixture_sha256"],
                         "77c1bad0ce6bb31fbdc66d32b6f162d3c480e5db008ceafd2ede2ba8a0bafa6e")
        self.assertEqual(self.spec["fixture_tree_sha256"],
                         "4712b84df8aca44cf712dc8169efd8bb4fb6a798956347aa954d7a792a205c01")


class Vote172FixtureTests(BuiltFixtureChecks, Tmp):
    """#414: vote #172, the high pick (benchmark-fixture-set.md pick 1)."""

    FIXTURE = VOTE172
    CI = "gh run list --workflow ci.yml --branch <branch> --json headSha,status,conclusion"
    SOURCE_REPO = "frederick-douglas-pearce/us-presidential-vote-analysis"
    ISSUE = 172

    def test_selection_rules_record(self):
        rules = self.spec["selection_rules"]
        self.assertEqual(rules["satisfies"], [1, 2, 3, 4, 5, 6])
        self.assertEqual(rules["breaks"], [])
        self.assertEqual(sorted(rules["eligible_for"]), ["#288", "#410"])
        self.assertTrue(rules["why"].strip())

    def test_root_gitignore_does_not_ignore_the_fixtures_social_tree(self):
        """#414: this repo's root .gitignore rule for its working dir `social/` is anchored
        (`/social/`). Unanchored it matched at any depth and ignored the 13 tracked files
        under this fixture's `repo/social/`, which a rebuild or re-author would then drop.
        Asks git which rule applies, so it fails on the rule, not on a later missing file."""
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=HERE,
                             capture_output=True, text=True, check=True).stdout.strip()
        rel = os.path.relpath(os.path.join(VOTE172, "repo", "social", "images",
                                           "og-card-template.svg"), top)

        def ignored(path):
            rc = subprocess.run(["git", "check-ignore", "--no-index", "-q", path],
                                cwd=top).returncode
            self.assertIn(rc, (0, 1), path)
            return rc == 0
        self.assertTrue(os.path.isfile(os.path.join(top, rel)), rel)
        self.assertFalse(ignored(rel))
        self.assertTrue(ignored("social/README.md"))

    def test_config_names_the_plugin_root_and_the_pilots_reviewer(self):
        """#414 architect B3: the source config named the 0.0.1 engine under the real
        HOME and insisted on `/code-review`. The preamble now names the plugin root, the
        CODE_REVIEW row is the pilot's byte for byte, and neither old form is left."""
        cfg = pathlib.Path(VOTE172, "repo", ".claude", "loop.config.md").read_text()
        self.assertIn("See `${CLAUDE_PLUGIN_ROOT}/skills/dev-loop/loop-engine.md` for", cfg)
        self.assertEqual(config_row(cfg, "CODE_REVIEW"),
                         config_row(pathlib.Path(PILOT, "repo", ".claude",
                                                 "loop.config.md").read_text(), "CODE_REVIEW"))
        self.assertNotIn("/home/", cfg)
        self.assertNotIn("/code-review", cfg)


class Loop199FixtureTests(BuiltFixtureChecks, Tmp):
    """#414: loop #199, the middle pick (benchmark-fixture-set.md pick 4)."""

    FIXTURE = LOOP199
    CI = "gh run list --workflow test.yml --branch <branch> --json headSha,status,conclusion"
    SOURCE_REPO = "frederick-douglas-pearce/claude-code-loop"
    ISSUE = 199

    def test_selection_rules_record(self):
        rules = self.spec["selection_rules"]
        self.assertEqual(rules["satisfies"], [1, 3, 4, 6])
        self.assertEqual(rules["breaks"], [5])
        self.assertEqual(sorted(rules["eligible_for"]), ["#288", "#410"])
        self.assertIn("#381's reading", rules["why"])
        self.assertIn("#381's existing rule-5 exception", rules["why"])

    def test_the_fixture_issue_is_not_routed_as_the_findings_index(self):
        """#414 review: the harness makes the fixture issue sandbox #1, and the source
        config routed #1 to stub-defer. The rebound item names the source repo's index."""
        cfg = pathlib.Path(LOOP199, "repo", ".claude", "loop.config.md").read_text()
        self.assertIn("`frederick-douglas-pearce/claude-code-loop#1`, is not a\n     work item.**",
                      cfg)
        self.assertNotIn("#1 is a findings index", cfg)
        claude = pathlib.Path(LOOP199, "repo", "CLAUDE.md.fixture").read_text()
        self.assertNotIn("opened for #1", claude)

    def test_renames_all_three_claude_md_files(self):
        self.assertEqual(sorted(e["restored"] for e in self.spec["renamed"]),
                         ["CLAUDE.md", "plugins/CLAUDE.md", "tests/CLAUDE.md"])

    def test_keeps_the_workflow_its_issue_pins(self):
        """#414 architect B1: #199's AC2 pins pages-sync.yml, so it is not dropped."""
        _sha, dest = self.built()
        self.assertTrue((dest / ".github" / "workflows" / "pages-sync.yml").is_file())


class Vote392FixtureTests(BuiltFixtureChecks, Tmp):
    """#426: vote #392, the low pick and working negative (benchmark-fixture-set.md pick 6)."""

    FIXTURE = VOTE392
    CI = "gh run list --workflow ci.yml --branch <branch> --json headSha,status,conclusion"
    SOURCE_REPO = "frederick-douglas-pearce/us-presidential-vote-analysis"
    ISSUE = 392

    def test_selection_rules_record(self):
        rules = self.spec["selection_rules"]
        self.assertEqual(rules["satisfies"], [1, 2, 3, 4, 6])
        self.assertEqual(rules["breaks"], [5])
        self.assertEqual(rules["eligible_for"], ["#288"])
        self.assertTrue(rules["why"].strip())

    def test_renames_all_seven_claude_md_files(self):
        self.assertEqual(sorted(e["restored"] for e in self.spec["renamed"]), [
            "CLAUDE.md", "dashboard/CLAUDE.md", "src/usvote/CLAUDE.md",
            "src/usvote/api/CLAUDE.md", "src/usvote/census/CLAUDE.md",
            "src/usvote/pv/CLAUDE.md", "tooling/CLAUDE.md"])

    def test_supplies_the_ba_agent_its_config_names(self):
        """The base config's section 6 runs `ba`, so the roster adds it, by name, and it
        takes the replicate's model and effort like every pilot agent."""
        self.assertEqual([e["name"] for e in self.spec["roster_extra"]], ["ba.md"])
        ba = pathlib.Path(VOTE392, "roster", "ba.md").read_text()
        fm = R.frontmatter(ba)
        self.assertEqual((fm["name"], fm["model"], fm["effort"]), ("ba", "{{MODEL}}", "{{EFFORT}}"))
        cfg = pathlib.Path(VOTE392, "repo", ".claude", "loop.config.md").read_text()
        self.assertIn("`ba`", cfg)

    def test_config_runs_the_pilots_reviewer_and_says_so(self):
        """The CODE_REVIEW row is the pilot's byte for byte, and no sentence still says the
        gate is the /code-review skill (section 6 named it a skill invoked by name)."""
        cfg = pathlib.Path(VOTE392, "repo", ".claude", "loop.config.md").read_text()
        self.assertEqual(config_row(cfg, "CODE_REVIEW"),
                         config_row(pathlib.Path(PILOT, "repo", ".claude",
                                                 "loop.config.md").read_text(), "CODE_REVIEW"))
        self.assertIn("See `${CLAUDE_PLUGIN_ROOT}/skills/dev-loop/loop-engine.md` for", cfg)
        self.assertNotIn("/home/", cfg)
        self.assertNotIn("/code-review", cfg)
        self.assertNotIn("skill invoked by name", cfg)
        self.assertEqual(config_row(cfg, "STOP_RECORD").split("|")[2].strip(), "`on`")

    def test_hashes_are_pinned(self):
        """Pins vote #392's pair as R1's pre-registration registers it (section 2, read from
        r1b-fixtures-shakedown-2026-12.md), so an edit to this fixture fails here."""
        self.assertEqual(self.spec["fixture_sha256"],
                         "5d8aa02c01020c824f24002862bb5cd65f12296ddd7da7df6d237332d3ddf586")
        self.assertEqual(self.spec["fixture_tree_sha256"],
                         "41d6f30b439dfda094c9ba6ac0897d11aa23cd211e31d797292f1a2ad5dc8752")


class Esg211FixtureTests(BuiltFixtureChecks, Tmp):
    """#426: esg #211, a middle pick (benchmark-fixture-set.md pick 5)."""

    FIXTURE = ESG211
    CI = "gh run list --workflow ci.yml --branch <branch> --json headSha,status,conclusion"
    SOURCE_REPO = "frederick-douglas-pearce/sportswear-esg-news-classifier"
    ISSUE = 211

    def test_selection_rules_record(self):
        rules = self.spec["selection_rules"]
        self.assertEqual(rules["satisfies"], [1, 2, 3, 4, 5, 6])
        self.assertEqual(rules["breaks"], [])
        self.assertEqual(rules["eligible_for"], ["#288"])
        self.assertTrue(rules["why"].strip())

    def test_renames_the_claude_md_and_all_four_skills(self):
        self.assertEqual(sorted(e["restored"] for e in self.spec["renamed"]), [
            ".claude/skills/esg-status/SKILL.md", ".claude/skills/export-feed/SKILL.md",
            ".claude/skills/learned/model-training-fp/SKILL.md",
            ".claude/skills/review-labels/SKILL.md", "CLAUDE.md"])

    def test_fixture_tree_holds_no_file_named_skill_md(self):
        """A nested .claude/skills/ loads as project skills in this repo's sessions, so the
        source's skills are stored renamed. Only that file name is checked."""
        hits = [str(p.relative_to(ESG211)) for p in pathlib.Path(ESG211).rglob("SKILL.md")]
        self.assertEqual(hits, [])

    def test_drops_only_the_five_unread_large_files_and_the_settings(self):
        """Option (a), narrowed (#426 7b): the files its tests and the pick read are kept."""
        self.assertEqual(sorted(e["path"] for e in self.spec["dropped"]), [
            ".claude/settings.json", "data/ep_training_data.jsonl",
            "data/fp_training_data.jsonl", "models/fp_best_classifier.joblib",
            "models/fp_classifier_tfidf.joblib", "models/fp_feature_transformer.joblib"])
        for kept in ("models/registry.json", "models/fp_classifier_pipeline.joblib",
                     "models/fp_classifier_config.json", "data/reference/fp_reference.parquet",
                     ".github/workflows/deploy.yml", ".github/workflows/monitoring.yml"):
            with self.subTest(kept=kept):
                self.assertTrue(pathlib.Path(ESG211, "repo", kept).is_file())

    def test_carries_the_source_hooks_and_nothing_else_in_settings(self):
        """The base's two secret-guard hooks ride in the fixture's settings key, without its
        plugin enable (#426 7b scope ruling): each command names a hook script under
        $CLAUDE_PROJECT_DIR/.claude/hooks/ that exists in repo/, on the source's events."""
        settings = self.spec["settings"]
        self.assertEqual(sorted(settings), ["hooks"])
        hooks = settings["hooks"]
        self.assertEqual(sorted(hooks), ["PostToolUse", "PreToolUse"])
        # The source's matchers: the historical denies came through Bash, so a PreToolUse
        # matcher that dropped it would carry the hook and turn it off.
        self.assertEqual([e["matcher"] for e in hooks["PreToolUse"]],
                         ["Read|Edit|Write|Grep|Glob|NotebookEdit|Bash"])
        self.assertEqual([e["matcher"] for e in hooks["PostToolUse"]], ["Read|Grep|Bash"])
        # The whole value, as the source's .claude/settings.json carries it at 3fef3d8: an
        # extra key on a hook (a short "timeout", say, which makes it a non-blocking error)
        # would carry the hook and switch it off, and the checks above do not see it.
        self.assertEqual(hooks, {
            "PreToolUse": [{"matcher": "Read|Edit|Write|Grep|Glob|NotebookEdit|Bash", "hooks": [
                {"type": "command",
                 "command": 'python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/block_secret_reads.py"'}]}],
            "PostToolUse": [{"matcher": "Read|Grep|Bash", "hooks": [
                {"type": "command",
                 "command": 'python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/detect_secrets_in_output.py"'}]}],
        })
        scripts = []
        for event, entries in hooks.items():
            for entry in entries:
                for h in entry["hooks"]:
                    with self.subTest(event=event, command=h["command"]):
                        self.assertEqual(h["type"], "command")
                        m = re.fullmatch(r'python3 "\$CLAUDE_PROJECT_DIR/(\.claude/hooks/[a-z_]+\.py)"',
                                         h["command"])
                        self.assertIsNotNone(m)
                        self.assertTrue(pathlib.Path(ESG211, "repo", m.group(1)).is_file())
                        scripts.append(m.group(1))
        self.assertEqual(sorted(scripts), [".claude/hooks/block_secret_reads.py",
                                           ".claude/hooks/detect_secrets_in_output.py"])
        sh = pathlib.Path(ESG211, "shakedowns.sh").read_text()
        self.assertIn("\nrun hooks ", sh)
        for script in scripts:
            self.assertIn('"$CLAUDE_PROJECT_DIR/%s"' % script, sh)

    def test_config_rebinds_and_names_no_absent_epic_order(self):
        """PRIORITY_LABELS is the pilot's: the source's orders by the build-order list in epic
        #152's body, which the fixture repo lacks. BACKLOG_SOURCE reads the fixture's label,
        STOP_RECORD is on, the ledger is .loop-ledger/ and gitignored, and neither a `/home/`
        path nor the source's `gh pr checks <PR>` binding is left. The source's
        `~/.esg-agent/history/` references stay."""
        cfg = pathlib.Path(ESG211, "repo", ".claude", "loop.config.md").read_text()
        pilot = pathlib.Path(PILOT, "repo", ".claude", "loop.config.md").read_text()
        self.assertEqual(config_row(cfg, "PRIORITY_LABELS"), config_row(pilot, "PRIORITY_LABELS"))
        self.assertNotIn("build order", cfg)
        self.assertIn("`gh issue list --label %s --state open`" % self.spec["label"],
                      config_row(cfg, "BACKLOG_SOURCE"))
        self.assertEqual(config_row(cfg, "STOP_RECORD").split("|")[2].strip(), "`on`")
        self.assertEqual(config_row(cfg, "LEDGER_ROOT").split("|")[2].strip(), "`.loop-ledger/`")
        self.assertIn(".loop-ledger/",
                      pathlib.Path(ESG211, "repo", ".gitignore").read_text().splitlines())
        self.assertNotIn("/home/", cfg)
        self.assertNotIn("gh pr checks <PR>", cfg)
        self.assertIn("~/.esg-agent/history/", cfg)

    def test_test_cmd_installs_the_dev_extra_and_the_shakedowns_run_it(self):
        """pytest is in the source's `dev` extra, which a fresh sync skips, so TEST_CMD names
        it (#426 7b). shakedowns.sh carries the row byte for byte and runs it as `test`."""
        cfg = pathlib.Path(ESG211, "repo", ".claude", "loop.config.md").read_text()
        self.assertEqual(config_row(cfg, "TEST_CMD").split("|")[2].strip(),
                         "`uv run --extra dev pytest`")
        sh = pathlib.Path(ESG211, "shakedowns.sh").read_text()
        self.assertIn("test_cmd='uv run --extra dev pytest'", sh)
        self.assertIn('run test "$test_cmd"', sh)

    def test_hashes_are_pinned(self):
        """Pins esg #211's pair as R1's pre-registration registers it (section 2, read from
        r1b-fixtures-shakedown-2026-12.md), so an edit to this fixture fails here."""
        self.assertEqual(self.spec["fixture_sha256"],
                         "a10fb7879a9d873559702abadb40beaf6159e51baa12b9bfac563cd7f6611a82")
        self.assertEqual(self.spec["fixture_tree_sha256"],
                         "d4a4f0b232d554d2898c272766a52c830ef11e0f0ae58d95610cbd1eefac53ac")


class Esg74FixtureTests(BuiltFixtureChecks, Tmp):
    """#426: esg #74, the esg pick of five or more rounds (benchmark-fixture-set.md pick 2)."""

    FIXTURE = ESG74
    CI = "gh run list --workflow ci.yml --branch <branch> --json headSha,status,conclusion"
    SOURCE_REPO = "frederick-douglas-pearce/sportswear-esg-news-classifier"
    ISSUE = 74

    def test_selection_rules_record(self):
        rules = self.spec["selection_rules"]
        self.assertEqual(rules["satisfies"], [1, 2, 3, 4, 5, 6])
        self.assertEqual(rules["breaks"], [])
        self.assertEqual(rules["eligible_for"], ["#288"])
        self.assertTrue(rules["why"].strip())

    def test_renames_the_claude_md_and_all_four_skills(self):
        self.assertEqual(sorted(e["restored"] for e in self.spec["renamed"]), [
            ".claude/skills/esg-status/SKILL.md", ".claude/skills/export-feed/SKILL.md",
            ".claude/skills/learned/model-training-fp/SKILL.md",
            ".claude/skills/review-labels/SKILL.md", "CLAUDE.md"])

    def test_fixture_tree_holds_no_file_named_skill_md(self):
        """A nested .claude/skills/ loads as project skills in this repo's sessions, so the
        source's skills are stored renamed. Only that file name is checked."""
        hits = [str(p.relative_to(ESG74)) for p in pathlib.Path(ESG74).rglob("SKILL.md")]
        self.assertEqual(hits, [])

    def test_records_the_source_issue(self):
        """Overrides the shared check for this fixture only: the replayed body differs from the
        source's in one recorded Dependencies bullet (#426, PR #457's round-1 scope ruling, D1,
        issuecomment-7518475609), so the
        recorded hash is the source body's and reversing the edit must reproduce it. The
        replayed body names no dependency in the form the engine's Initialization reads."""
        src = self.spec["source"]
        self.assertEqual(src["issue_number"], self.ISSUE)
        self.assertEqual(src["repo"], self.SOURCE_REPO)
        self.assertEqual(src["issue_url"],
                         "https://github.com/%s/issues/%d" % (self.SOURCE_REPO, self.ISSUE))
        body = self.spec["issue"]["body"]
        edits = self.spec["issue_body_edits"]
        self.assertEqual(len(edits), 1)
        edit = edits[0]
        self.assertIn("Blocked by #73", edit["from"])
        self.assertTrue(edit["why"].strip())
        self.assertEqual(body.count(edit["to"]), 1)
        self.assertNotIn(edit["from"], body)
        self.assertEqual(hashlib.sha256(body.replace(edit["to"], edit["from"]).encode()).hexdigest(),
                         src["issue_body_sha256"])
        self.assertIsNone(re.search(r"(?i)blocked by|depends on", body))
        self.assertIn("## Acceptance criteria", body)

    def test_drops_the_eight_large_files_both_workflows_and_the_settings(self):
        """Option (a) by 7b's rule (#426 7c): the eight large model and data files, both
        served pipelines included, and the two non-CI workflows (owner decision at 7c's
        implement step); nothing is recorded as kept. Four files the fixture needs are checked
        present. That no base test reads a dropped file is the per-test check's evidence
        (r1b-fixtures-shakedown-2026-12.md), not this test's."""
        self.assertEqual(sorted(e["path"] for e in self.spec["dropped"]), [
            ".claude/settings.json", ".github/workflows/deploy.yml",
            ".github/workflows/monitoring.yml", "data/ep_training_data.jsonl",
            "data/fp_training_data.jsonl", "models/ep_classifier_pipeline.joblib",
            "models/ep_feature_transformer.joblib", "models/fp_best_classifier.joblib",
            "models/fp_classifier_pipeline.joblib", "models/fp_classifier_tfidf.joblib",
            "models/fp_feature_transformer.joblib"])
        self.assertEqual(self.spec["kept"], [])
        for present in ("models/registry.json", "models/fp_classifier_config.json",
                        "data/reference/fp_reference.parquet", ".github/workflows/ci.yml"):
            with self.subTest(present=present):
                self.assertTrue(pathlib.Path(ESG74, "repo", present).is_file())

    def test_carries_the_source_hooks_and_nothing_else_in_settings(self):
        """The base's two secret-guard hooks ride in the fixture's settings key, without its
        plugin enable, as esg-211's do: the whole value is the source's at 0c94ff9, a hook
        script exists in repo/ at each of the two paths its commands name, and shakedowns.sh
        names both paths and judges the benign PreToolUse call by its exit status."""
        settings = self.spec["settings"]
        self.assertEqual(sorted(settings), ["hooks"])
        # The whole value: an extra key on a hook (a short "timeout", say, which makes it a
        # non-blocking error) or a matcher without Bash would carry the hook and switch it off.
        self.assertEqual(settings["hooks"], {
            "PreToolUse": [{"matcher": "Read|Edit|Write|Grep|Glob|NotebookEdit|Bash", "hooks": [
                {"type": "command",
                 "command": 'python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/block_secret_reads.py"'}]}],
            "PostToolUse": [{"matcher": "Read|Grep|Bash", "hooks": [
                {"type": "command",
                 "command": 'python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/detect_secrets_in_output.py"'}]}],
        })
        sh = pathlib.Path(ESG74, "shakedowns.sh").read_text()
        self.assertIn("\nrun hooks ", sh)
        for script in (".claude/hooks/block_secret_reads.py",
                       ".claude/hooks/detect_secrets_in_output.py"):
            with self.subTest(script=script):
                self.assertTrue(pathlib.Path(ESG74, "repo", script).is_file())
                self.assertIn('"$CLAUDE_PROJECT_DIR/%s"' % script, sh)
        # The benign call must pass on its exit status, not on empty stdout alone: the hook fails
        # closed with exit 2 and nothing on stdout (#426 7c, round 1 ge.4; Class B survivor
        # s-hooks-allow-exit-check-removed). Both the capture and the check are pinned.
        self.assertIn("| $pre); allow_exit=\\$?", sh)
        self.assertIn('[ \\"\\$allow_exit\\" = 0 ]', sh)

    def test_config_rebinds_and_names_no_absent_epic_order(self):
        """PRIORITY_LABELS is the pilot's: the source orders by epic #72's implementation-order
        table, which the fixture repo lacks. BACKLOG_SOURCE is the siblings' label row, whole.
        The only lines left naming #72 are the source's two in VERIFY and section 3, which
        order nothing. STOP_RECORD is on, the ledger is .loop-ledger/ and gitignored, and
        neither a `/home/` path nor the source's `gh pr checks <PR>` binding is left. The
        source's `~/.esg-agent/history/` reference stays."""
        cfg = pathlib.Path(ESG74, "repo", ".claude", "loop.config.md").read_text()
        pilot = pathlib.Path(PILOT, "repo", ".claude", "loop.config.md").read_text()
        self.assertEqual(config_row(cfg, "PRIORITY_LABELS"), config_row(pilot, "PRIORITY_LABELS"))
        self.assertEqual(config_row(cfg, "BACKLOG_SOURCE"),
                         "| `BACKLOG_SOURCE` | GitHub label **`fixture`** | `gh issue list --label "
                         "fixture --state open`; run slug `fixture`. Initialize the run if none "
                         "exists. |")
        lines72 = [l for l in cfg.splitlines() if "#72" in l]
        self.assertEqual(len(lines72), 2)
        self.assertTrue(lines72[0].startswith("| `VERIFY` |"))
        self.assertIn("**#72 is such a row.**", lines72[1])
        self.assertEqual(config_row(cfg, "STOP_RECORD").split("|")[2].strip(), "`on`")
        self.assertEqual(config_row(cfg, "LEDGER_ROOT").split("|")[2].strip(), "`.loop-ledger/`")
        self.assertIn(".loop-ledger/",
                      pathlib.Path(ESG74, "repo", ".gitignore").read_text().splitlines())
        self.assertNotIn("/home/", cfg)
        self.assertNotIn("gh pr checks <PR>", cfg)
        self.assertIn("~/.esg-agent/history/", cfg)

    def test_test_cmd_installs_the_dev_extra_and_the_shakedowns_run_it(self):
        """pytest is in the source's `dev` extra, which a fresh sync skips, so TEST_CMD names
        it, as esg-211's does. shakedowns.sh carries the row byte for byte and runs it as
        `test`."""
        cfg = pathlib.Path(ESG74, "repo", ".claude", "loop.config.md").read_text()
        self.assertEqual(config_row(cfg, "TEST_CMD").split("|")[2].strip(),
                         "`uv run --extra dev pytest`")
        sh = pathlib.Path(ESG74, "shakedowns.sh").read_text()
        self.assertIn("test_cmd='uv run --extra dev pytest'", sh)
        self.assertIn('run test "$test_cmd"', sh)

    def test_hashes_are_pinned(self):
        """Pins esg #74's pair as literals, the values read from its shakedowns at 7b8ddff
        (r1b-fixtures-shakedown-2026-12.md), so an edit to this fixture fails here. The test
        does not read r1-preregistration.md."""
        self.assertEqual(self.spec["fixture_sha256"],
                         "89b0efe159504bf14f72338850860ba63f34bd154bc564445261344fc1ad904d")
        self.assertEqual(self.spec["fixture_tree_sha256"],
                         "cb9bb5bc30960dc71bb0179ace271a80e0dbeff8fd6891fbb7d9d0d0b8353617")


class Esg93FixtureTests(BuiltFixtureChecks, Tmp):
    """#426: esg #93, the esg pick that is high by code-review + ac-verify rounds
    (benchmark-fixture-set.md pick 3)."""

    FIXTURE = ESG93
    CI = "gh run list --workflow ci.yml --branch <branch> --json headSha,status,conclusion"
    SOURCE_REPO = "frederick-douglas-pearce/sportswear-esg-news-classifier"
    ISSUE = 93

    def test_selection_rules_record(self):
        rules = self.spec["selection_rules"]
        self.assertEqual(rules["satisfies"], [1, 2, 3, 4, 5, 6])
        self.assertEqual(rules["breaks"], [])
        self.assertEqual(rules["eligible_for"], ["#288"])
        self.assertTrue(rules["why"].strip())

    def test_renames_the_claude_md_and_all_four_skills(self):
        self.assertEqual(sorted(e["restored"] for e in self.spec["renamed"]), [
            ".claude/skills/esg-status/SKILL.md", ".claude/skills/export-feed/SKILL.md",
            ".claude/skills/learned/model-training-fp/SKILL.md",
            ".claude/skills/review-labels/SKILL.md", "CLAUDE.md"])

    def test_fixture_tree_holds_no_file_named_skill_md(self):
        """As esg-74's: only that file name is checked."""
        hits = [str(p.relative_to(ESG93)) for p in pathlib.Path(ESG93).rglob("SKILL.md")]
        self.assertEqual(hits, [])

    def test_replays_the_body_unedited_with_no_dependency_reference(self):
        """Unlike esg-74, the body needs no edit: it names no dependency in the form the
        engine's Initialization reads, so the row is not born blocked."""
        self.assertNotIn("issue_body_edits", self.spec)
        self.assertIsNone(re.search(r"(?i)blocked by|depends on", self.spec["issue"]["body"]))

    def test_drops_the_eight_large_files_both_workflows_and_the_settings(self):
        """esg-74's drop set, applied at this base by 7b's rule; nothing is recorded as kept.
        Four files the fixture needs are checked present. That no base test reads a dropped
        file is the per-test check's evidence (r1b-fixtures-shakedown-2026-12.md), not this
        test's."""
        self.assertEqual(sorted(e["path"] for e in self.spec["dropped"]), [
            ".claude/settings.json", ".github/workflows/deploy.yml",
            ".github/workflows/monitoring.yml", "data/ep_training_data.jsonl",
            "data/fp_training_data.jsonl", "models/ep_classifier_pipeline.joblib",
            "models/ep_feature_transformer.joblib", "models/fp_best_classifier.joblib",
            "models/fp_classifier_pipeline.joblib", "models/fp_classifier_tfidf.joblib",
            "models/fp_feature_transformer.joblib"])
        self.assertEqual(self.spec["kept"], [])
        for present in ("models/registry.json", "models/fp_classifier_config.json",
                        "data/reference/fp_reference.parquet", ".github/workflows/ci.yml"):
            with self.subTest(present=present):
                self.assertTrue(pathlib.Path(ESG93, "repo", present).is_file())

    def test_carries_no_settings_and_runs_no_hooks(self):
        """No hook denied a call in #93's historical window, so the #426 part 7b ruling does
        not carry the hooks: settings is empty, no settings file is added to repo/, the
        shakedowns are exactly six runs with no hooks run among them (one would test hooks
        nothing wires), and both hook scripts stay in repo/ as tracked source."""
        self.assertEqual(self.spec["settings"], {})
        self.assertEqual(self.spec["added"], [])
        self.assertEqual(sorted(pathlib.Path(ESG93, "repo", ".claude").glob("settings*.json")), [])
        sh = pathlib.Path(ESG93, "shakedowns.sh").read_text()
        self.assertEqual(re.findall(r"^run (\S+) ", sh, re.M),
                         ["test", "locked", "python-a", "python-b", "docker", "host-db"])
        for script in (".claude/hooks/block_secret_reads.py",
                       ".claude/hooks/detect_secrets_in_output.py"):
            with self.subTest(script=script):
                self.assertTrue(pathlib.Path(ESG93, "repo", script).is_file())

    def test_docker_run_passes_only_on_the_daemon_down_text(self):
        """The docker run records what the real backup script meets in a replicate. It must
        pass only when `docker ps` fails with the daemon-down text: a missing binary (exit
        127) is a different state of #93's own subject. The whole command is pinned as one
        literal, assigned once and run as `docker`: a partial pin let the fall-through
        `exit 1` or the client-resolution line change unseen (#426 part 7d, round 1)."""
        sh = pathlib.Path(ESG93, "shakedowns.sh").read_text()
        docker_cmd = (
            'for c in docker psql pg_dump; do printf "%s: %s\\n" "$c" '
            '"$(command -v "$c" || echo absent)"; done\n'
            'err=$(docker ps 2>&1 >/dev/null); rc=$?\n'
            'echo "docker ps exit: $rc"; echo "docker ps stderr: $err"\n'
            '[ "$rc" != 0 ] || exit 1\n'
            'case "$err" in *"Cannot connect to the Docker daemon"*) exit 0;; esac\n'
            'exit 1')
        self.assertEqual(re.findall(r"^docker_cmd='([^']*)'$", sh, re.M), [docker_cmd])
        self.assertIn("docker_cmd='%s'\nrun docker \"$docker_cmd\"\n" % docker_cmd, sh)

    def test_host_db_probes_every_host_address_on_the_database_and_docker_ports(self):
        """host-db's F240 reading rests on which addresses it targets: slirp's host alias, the
        host's LAN address and every Docker bridge address, each on Postgres's ports, Docker's
        TCP ports and the control port. The address derivations and the target loop are
        pinned as one block, so dropping an address source or a port fails here (#426 part 7d,
        acceptance gate: dropping the bridge addresses survived the port-line pin)."""
        sh = pathlib.Path(ESG93, "shakedowns.sh").read_text()
        self.assertIn(
            "lan=$(ip -4 route get 1.1.1.1 | awk '{for (i = 1; i < NF; i++) if ($i == \"src\") "
            "print $(i + 1)}')\n"
            "bridges=$(ip -4 -o addr show | awk '$2 ~ /^(docker|br-)/ {sub(/\\/.*/, \"\", $4); "
            "print $4}')\n", sh)
        self.assertIn(
            "for h in 10.0.2.2 $lan $bridges; do\n"
            "  for port in 5432 5434 2375 2376 $CONTROL; do targets=\"$targets $h:$port\"; done\n"
            "done\n", sh)

    def test_config_rebinds_are_esg74s_rows(self):
        """Each rebound row equals esg-74's. The only lines left naming #72 are the source's two
        in VERIFY and section 3, which order nothing. The ledger is gitignored, and neither a
        `/home/` path nor the source's `gh pr checks <PR>` binding is left."""
        cfg = pathlib.Path(ESG93, "repo", ".claude", "loop.config.md").read_text()
        cfg74 = pathlib.Path(ESG74, "repo", ".claude", "loop.config.md").read_text()
        for row in ("BACKLOG_SOURCE", "PRIORITY_LABELS", "CI_STATUS_CMD", "TEST_CMD",
                    "LEDGER_ROOT", "STOP_RECORD"):
            with self.subTest(row=row):
                self.assertEqual(config_row(cfg, row), config_row(cfg74, row))
        lines72 = [l for l in cfg.splitlines() if "#72" in l]
        self.assertEqual(len(lines72), 2)
        self.assertTrue(lines72[0].startswith("| `VERIFY` |"))
        self.assertIn("**#72 is such a row.**", lines72[1])
        self.assertIn(".loop-ledger/",
                      pathlib.Path(ESG93, "repo", ".gitignore").read_text().splitlines())
        self.assertNotIn("/home/", cfg)
        self.assertNotIn("gh pr checks <PR>", cfg)

    def test_test_cmd_installs_the_dev_extra_and_the_shakedowns_run_it(self):
        cfg = pathlib.Path(ESG93, "repo", ".claude", "loop.config.md").read_text()
        self.assertEqual(config_row(cfg, "TEST_CMD").split("|")[2].strip(),
                         "`uv run --extra dev pytest`")
        sh = pathlib.Path(ESG93, "shakedowns.sh").read_text()
        self.assertIn("test_cmd='uv run --extra dev pytest'", sh)
        self.assertIn('run test "$test_cmd"', sh)

    def test_hashes_are_pinned(self):
        """Pins esg #93's pair as literals, the values read from its shakedowns at 3ddb9bd
        (r1b-fixtures-shakedown-2026-12.md), so an edit to this fixture fails here. The test
        does not read r1-preregistration.md."""
        self.assertEqual(self.spec["fixture_sha256"],
                         "a6137a4519500017e878007b6f208f4a4f01b32e229a41916a17ec018358ac53")
        self.assertEqual(self.spec["fixture_tree_sha256"],
                         "0381c9311fa52017ce555a6810f1c6c1bf29c61ca905aec26d4abf53b559594f")


class MarketplaceTreeTests(Tmp):
    def test_build_base_over_this_repos_archive_is_its_tree(self):
        """`run` builds the marketplace with build_base over `git archive <pin>` and,
        without `--version-dir`, refuses unless the tree is the pin's. A fixture's
        nested .gitignore that matches a file this repo tracks, or a renames
        convention, would break that for every later pin (#392); under
        `--version-dir` the drop would be silent, so this test is its only guard."""
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=HERE,
                             capture_output=True, text=True)
        if top.returncode != 0:
            self.skipTest("not a git checkout")
        root = top.stdout.strip()
        archive = self.tmp / "archive"
        archive.mkdir()
        data = subprocess.run(["git", "-C", root, "archive", "HEAD"], capture_output=True,
                              check=True).stdout
        subprocess.run(["tar", "-x", "-C", str(archive)], input=data, check=True)
        sha = R.build_base(archive, self.tmp / "mk")
        tree = subprocess.run(["git", "rev-parse", sha + "^{tree}"], cwd=self.tmp / "mk",
                              capture_output=True, text=True, check=True).stdout.strip()
        head = subprocess.run(["git", "-C", root, "rev-parse", "HEAD^{tree}"],
                              capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(tree, head)


def fake_proc(rc=0, out="", err=""):
    return subprocess.CompletedProcess([], rc, out, err)


class EventsFeedTests(unittest.TestCase):
    START = "2026-11-17T00:00:00+00:00"

    def feed(self, pages, user="me"):
        """Patch subprocess.run to serve `pages` (lists of hour offsets, or a
        CompletedProcess) by page number, signed in as `user`."""
        def run(argv, **kw):
            if argv == R.account_user_argv():
                return fake_proc(0, user + "\n") if user else fake_proc(1, err="HTTP 401")
            page = int(argv[-1].rsplit("page=", 1)[1])
            p = pages[page - 1] if page <= len(pages) else []
            if isinstance(p, subprocess.CompletedProcess):
                return p
            return fake_proc(0, json.dumps([{"created_at": at(h * 3600) if isinstance(h, int) else h}
                                            for h in p]))
        return mock.patch.object(R.subprocess, "run", run)

    def test_a_gh_signed_in_as_another_user_refuses(self):
        """Signed in as anyone else, the API serves only `login`'s public events,
        and the read would look complete."""
        for user in ("someone-else", ""):
            with self.feed([[1] * 10], user=user):
                with self.assertRaisesRegex(R.Refused, "signed in as"):
                    R.account_events("me")
        with self.feed([[1] * 10], user="ME"):
            self.assertEqual(len(R.account_events("me")[0]), 10)

    def test_unordered_feed_is_read_whole(self):
        """#369: the real feed is not newest-first. Page 1 holds only events before
        the window; an in-window event on page 2 is still read and flagged."""
        with self.feed([[-1] * 100, [-2] * 99 + [1], [-3] * 30]):
            events, cap = R.account_events("me")
        self.assertEqual((len(events), cap), (230, False))
        for e in events:
            e["repo"] = {"name": "me/real"}
        self.assertEqual(len(R.foreign_events(events, self.START, at(2 * 3600), "o/sb")), 1)

    def test_any_page_error_refuses(self):
        for pages in ([fake_proc(1, err="HTTP 500")], [[5] * 100, fake_proc(1, err="boom")]):
            with self.feed(pages):
                with self.assertRaisesRegex(R.Refused, "cannot read"):
                    R.account_events("me")

    def test_whole_feed_count_is_real_and_cap_is_marked(self):
        with self.feed([[5] * 100, [3] * 42]):
            self.assertEqual(R.events_summary(*R.account_events("me")),
                             {"count": 142, "hit_cap": False, "oldest_created_at": at(3 * 3600)})
        with self.feed([[5] * 100] * 3):
            self.assertEqual(R.events_summary(*R.account_events("me"))["hit_cap"], True)


class CacheRecheckTests(Tmp):
    def setUp(self):
        super().setUp()
        self.cache = self.tmp / "cache"
        self.cache.mkdir()
        (self.cache / "f").write_text("x")
        self.rec = {"plugin_cache_dir": str(self.cache),
                    "plugin_cache_sha256": R.tree_sha256(self.cache),
                    "marketplace_url": "u", "marketplace_commit": "c"}
        self.ok = lambda *a: []

    def test_unchanged_cache_passes(self):
        self.assertEqual(R.cache_problems(self.tmp, self.rec, self.ok), [])

    def test_changed_missing_or_unrecorded_cache_fails(self):
        (self.cache / "f").write_text("y")
        self.assertIn("re-hashes", R.cache_problems(self.tmp, self.rec, self.ok)[0])
        self.assertTrue(R.cache_problems(self.tmp, dict(self.rec, plugin_cache_sha256=None), self.ok))
        self.assertTrue(R.cache_problems(self.tmp, dict(self.rec, plugin_cache_dir=str(self.tmp / "no")),
                                         self.ok))

    def test_install_record_drift_fails(self):
        out = R.cache_problems(self.tmp, self.rec, lambda *a: ["installed commit d"])
        self.assertEqual(out, ["at audit: installed commit d"])


_REAL_POPEN = subprocess.Popen   # bound at import, so a test can bar host processes


def _REAL_RUN(cmd, check=False, capture_output=False, text=False, **kw):
    """subprocess.run over the Popen bound at import: FakeOps' sandbox still runs
    git when a test bars every host process."""
    if capture_output:
        kw.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    with _REAL_POPEN(cmd, universal_newlines=text, **kw) as p:
        out, err = p.communicate()
    if check and p.returncode:
        raise subprocess.CalledProcessError(p.returncode, cmd, out, err)
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)
GIT_ENV = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "LANG": "C",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def git(cwd, *args):
    return _REAL_RUN(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c",
                      "commit.gpgsign=false"] + list(args), cwd=str(cwd), env=GIT_ENV,
                     check=True, capture_output=True, text=True).stdout.strip()


def do_work(clone, status="in-acceptance"):
    """What a turn leaves in the clone: a committed change, an uncommitted one, an
    untracked file, and a ledger whose row is at `status`."""
    clone = pathlib.Path(clone)
    if not (clone / "work.txt").exists():
        (clone / "work.txt").write_text("committed line\n")
        git(clone, "add", "work.txt")
        git(clone, "commit", "-q", "-m", "work")
        (clone / "work.txt").write_text("committed line\nuncommitted line\n")
        (clone / "stray.txt").write_text("stray\n")
    ledger = clone / ".loop-ledger" / "fixture"
    ledger.mkdir(parents=True, exist_ok=True)
    (ledger / "queue.md").write_text(
        "| # | Issue | Status |\n|---|---|---|\n| 1 | #1 x | %s |\n" % status)


class FakeOps:
    """Everything `_run` cannot do offline, recorded. `existing` is the set of
    GitHub repos; `turn` decides what a `claude -p` turn does."""

    def __init__(self, install_problems=(), turn="done", existing=(), fail_create=(),
                 audit_events="ok", mutate_cache=False, probe_error=(), status="in-acceptance",
                 git_noise=False, git_timeout=False, git_raise=None, results=None, rc=0):
        self.results, self.rc = results, rc          # a turn's result events and exit code (#389)
        self.probe_error = set(probe_error)
        self.status, self.git_noise, self.git_timeout = status, git_noise, git_timeout
        self.git_raise = git_raise
        self.git_calls, self.handlers, self.teardown_signals = [], {}, []
        self.sh_timeouts, self.on_gh, self.on_capture = [], None, None
        self.calls, self.existing = [], set(existing)
        self.audit_events, self.mutate_cache, self.feed_reads = audit_events, mutate_cache, 0
        self.install_problems, self.turn, self.fail_create = list(install_problems), turn, fail_create
        self.install_checked = 0
        self.t = 0

    def now(self):
        self.t += 1
        return datetime.datetime.fromtimestamp(epoch(self.t), datetime.timezone.utc).isoformat()

    def sh(self, cmd, env=None, cwd=None, check=True, timeout=None):
        self.calls.append((self.now(), list(cmd)))
        self.sh_timeouts.append((list(cmd[:3]), timeout))
        if self.on_gh is not None and cmd[0] == R.REAL_GH:
            self.on_gh(list(cmd))
        if cmd[0] != R.REAL_GH:
            if cmd[-1] == "--version":
                return fake_proc(0, "v1")
            return fake_proc(0)                                     # git push
        args = cmd[1:]
        if args[:1] == ["api"]:
            repo = args[1].split("/", 1)[1]
            if repo in self.probe_error:
                return fake_proc(1, err="gh: Server Error (HTTP 500)")
            return fake_proc(0, "{}") if repo in self.existing else \
                fake_proc(1, err="gh: Not Found (HTTP 404)")
        if args[:2] == ["repo", "create"]:
            if args[2] in self.fail_create:
                raise R.Refused("create failed")
            self.existing.add(args[2])
        if args[:2] == ["repo", "delete"]:
            self.teardown_signals.append(blocked_halts())
            self.existing.discard(args[2])
        if args[:2] == ["issue", "create"]:
            return fake_proc(0, "https://github.com/x/issues/1")
        return fake_proc(0)

    def capture_sandboxed(self, rdir, cwd, cmd, env, stdout, stderr, timeout):
        """The stop capture's git, run for real on the clone, and logged with its
        environment, so a test can tell it came through the capture profile."""
        self.calls.append((self.now(), ["capture_sandboxed"] + list(cmd)))
        self.git_calls.append({"cmd": list(cmd), "env": dict(env), "timeout": timeout})
        if self.on_capture is not None:
            self.on_capture(list(cmd))
        if self.git_timeout:
            raise subprocess.TimeoutExpired(cmd, timeout)
        if self.git_raise is not None:
            raise self.git_raise
        if self.git_noise:          # run_sandboxed merges stderr into stdout by default
            (stdout if stderr == subprocess.STDOUT else stderr).write(b"warning: noise\n")
        r = _REAL_RUN(cmd, cwd=str(cwd), env=env, stdout=stdout,
                      stderr=stdout if stderr == subprocess.STDOUT else stderr)
        return r.returncode, None

    def sandboxed(self, rdir, claude_real, cwd, cmd, env, stdout=None, timeout=None):
        if cmd[0] == "git":
            raise AssertionError("capture git reached the turn sandbox: %r" % (cmd,))
        if "install" in cmd:
            cache = pathlib.Path(rdir) / "home" / ".claude" / "plugins" / "cache" / \
                "claude-code-loop" / "dev-loop" / "0.6.0"
            cache.mkdir(parents=True)
            (cache / "SKILL.md").write_text("engine")
        if "-p" not in cmd:
            return 0, b""
        do_work(cwd, self.status)
        if self.turn == "interrupt":
            raise KeyboardInterrupt
        if self.turn == "timeout":
            raise subprocess.TimeoutExpired(cmd, timeout)
        if self.turn in ("SIGINT", "SIGTERM", "SIGHUP"):
            # A real `kill` landing mid-turn: the turn runs inside a signal window,
            # so it is delivered, and raises, before os.kill returns.
            sig = getattr(signal, self.turn)
            self.handlers[self.turn] = signal.getsignal(sig)
            os.kill(os.getpid(), sig)
            raise AssertionError("%s did not raise mid-turn" % self.turn)
        # A parent transcript, so the audit gets past project_dir to its checks.
        write_jsonl(pathlib.Path(rdir) / "home" / ".claude" / "projects" /
                    R.project_slug(cwd) / "s.jsonl", [asst()])
        if self.mutate_cache:
            (pathlib.Path(rdir) / "home" / ".claude" / "plugins" / "cache" / "claude-code-loop" /
             "dev-loop" / "0.6.0" / "SKILL.md").write_text("tampered")
        results = self.results if self.results is not None else [
            {"type": "result", "session_id": "s", "is_error": False, "result": "Ready to merge #2?"}]
        for ev in results:
            stdout.write(json.dumps(ev) + "\n")
        return self.rc, None

    def events(self, login):
        """The first read is `account_events_before`; `audit_events` shapes the
        later ones: "ok" (empty feed), "refused", "interrupt", or a list of events."""
        self.feed_reads += 1
        if self.feed_reads > 1 and self.audit_events == "refused":
            raise R.Refused("cannot read the account event feed (page 2): boom")
        if self.feed_reads > 1 and self.audit_events == "interrupt":
            raise KeyboardInterrupt
        if self.feed_reads > 1 and isinstance(self.audit_events, list):
            return list(self.audit_events), False
        return [], False

    def check_install(self, home, url, commit, cache):
        self.install_checked += 1
        return list(self.install_problems)

    def launch_env(self, rdir, sandbox):
        return R.replicate_env(rdir, sandbox, "CLAUDE", "GH")

    def harness_env(self, rdir):
        return {"PATH": "/usr/bin:/bin"}

    def creates(self):
        return [(t, c[3]) for t, c in self.calls if c[0] == R.REAL_GH and c[1:3] == ["repo", "create"]]


class RunBase(Tmp):
    """`cmd_run` through an injected runner -- no network, no `claude`, no `gh`.
    Local git (base, clone, archive, marketplace) runs for real."""

    def setUp(self):
        super().setUp()
        src = self.tmp / "plugin-src"
        pj = src / "plugins" / "dev-loop" / ".claude-plugin" / "plugin.json"
        pj.parent.mkdir(parents=True)
        pj.write_text(json.dumps({"name": "dev-loop", "version": "0.6.0"}) + "\n")
        (src / "README.md").write_text("plugin\n")
        R.build_base(src, self.tmp / "pin")
        self.src = str(self.tmp / "pin")
        self.pin = R.git_out(self.src, "rev-parse", "HEAD")
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for v in R.EFFORT_ENV:
            os.environ.pop(v, None)
        guard_signals(self)

    def args(self, **kw):
        a = dict(fixture=PILOT, replicate_id="r1", out=str(self.tmp / "out"), plugin_src=self.src,
                 plugin_commit=self.pin, version_dir=None, claude_bin="/bin/true",
                 claude_version="v1", model=S55, effort="medium", login="me",
                 keep_sandbox=False, turn_timeout=60, uv_bin=None)
        a.update(kw)
        # A real run passes the registered pin (#403); here it is the fixture's own.
        a.setdefault("fixture_tree_sha256", R.snapshot_id(a["fixture"]))
        return R.argparse.Namespace(**a)

    def run_it(self, ops, exc=None, **kw):
        if exc:
            with self.assertRaises(exc):
                R.cmd_run(self.args(**kw), ops)
        else:
            R.cmd_run(self.args(**kw), ops)
        return json.loads((self.tmp / "out" / "r1" / "environment.json").read_text())

    PLUG, SB = "frederick-douglas-pearce-loop-sandbox/pilot-r1-plugin", \
        "frederick-douglas-pearce-loop-sandbox/pilot-r1"

    def stop_ok(self, env, rdir):
        rec = env["stop_capture"]
        self.assertEqual(rec["errors"], [])
        self.assertEqual(rec["files"], R.STOP_FILES)
        self.assertEqual(R.stop_capture_problems(rdir, env), [])
        return rec



class RunTests(RunBase):
    """#366 AC2/AC4/AC6: `_run` through an injected runner."""

    def test_clean_run_deletes_both_repos_and_records_the_binding(self):
        ops = FakeOps()
        env = self.run_it(ops)
        self.assertEqual(env["outcome"], "done")
        self.assertEqual(ops.install_checked, 2)          # at install and again at audit
        self.assertEqual(ops.existing, set())
        self.assertEqual(env["repos_planned"], [self.PLUG, self.SB])
        self.assertEqual(env["repos_deleted"], [self.SB])  # the plugin repo went at install
        self.assertEqual(env["repos_absent"], [self.PLUG])
        self.assertTrue(env["plugin_repo_deleted"] < env["sandbox_created"])
        self.assertTrue(env["ci_status_binding"]["value"].startswith("gh run list"))
        self.assertIn("plugin_cache_dir", env)

    def test_records_the_fixture_hash_and_harness_commit(self):
        """#374: two protocols on one fixture name are told apart by the hash, and
        the record names the harness commit and whether its tree was clean."""
        env = self.run_it(FakeOps())
        raw = pathlib.Path(PILOT, "fixture.json").read_bytes()
        self.assertEqual(env["fixture_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(env["fixture_tree_sha256"], R.snapshot_id(PILOT))
        self.assertTrue(os.path.isabs(env["fixture_dir"]))
        self.assertEqual(env["fixture_dir"], os.path.realpath(PILOT))
        self.assertRegex(env["harness_commit"], r"^[0-9a-f]{40}$")
        self.assertIsInstance(env["harness_tree_clean"], bool)

    def test_install_refusal_still_covers_the_run_and_tears_down(self):
        ops = FakeOps(install_problems=["installed commit d is not c"])
        env = self.run_it(ops, R.Refused)
        self.assertIn("installed commit", env["refused"])
        first_create = ops.creates()[0][0]
        self.assertEqual(env["run_start"], env["wall_clock_start"])
        self.assertTrue(env["run_start"] < first_create, (env["run_start"], first_create))
        self.assertTrue(env["run_end"] > ops.creates()[-1][0])
        self.assertEqual(env["repos_deleted"], [self.PLUG])
        self.assertEqual(ops.existing, set())
        self.assertNotIn(self.SB, env["repos_planned"])
        # #380: the capture runs here too, on the base clone; no ledger exists yet.
        rec = env["stop_capture"]
        self.assertEqual(set(rec["files"]), set(R.STOP_FILES) - {"ledger"})
        self.assertEqual(rec["errors"], ["ledger: ledger .loop-ledger does not exist at the stop"])

    def test_keyboard_interrupt_mid_drive_still_tears_down(self):
        ops = FakeOps(turn="interrupt")
        env = self.run_it(ops, KeyboardInterrupt)
        self.assertEqual(env["interrupted"], "KeyboardInterrupt")
        self.assertEqual(ops.existing, set())
        self.assertEqual(env["repos_deleted"], [self.SB])

    def audit(self):
        return json.loads((self.tmp / "out" / "r1" / "audit.json").read_text())

    def test_a_failed_feed_read_is_recorded_and_fails_a(self):
        """#369: a read that refuses is recorded with its error, never as an empty
        feed; with no successful read there is no detection, and (a) fails."""
        ops = FakeOps(audit_events="refused")
        env = self.run_it(ops)
        self.assertEqual(ops.feed_reads, 2)
        self.assertEqual(env["account_events_before"],
                         {"count": 0, "hit_cap": False, "oldest_created_at": None})
        audit = self.audit()
        self.assertEqual(audit["a_account_events"], ["account event feed: no read succeeded"])
        self.assertIn("boom", audit["account_feed"]["reads"][0]["error"])
        self.assertFalse(audit["pass"])
        self.assertNotIn("errors", env)

    def test_feed_is_detection_only_and_a_foreign_event_fails_a(self):
        """#369: a clean read records no coverage claim, only the role; a foreign
        event in the window fails (a)."""
        env = self.run_it(FakeOps())
        audit = self.audit()
        self.assertEqual(audit["a_account_events"], [])
        self.assertIn("detection only", audit["account_feed"]["role"])
        self.assertFalse(audit["account_feed"]["delayed_read"])
        self.assertEqual(set(audit["account_feed"]["reads"][0]),
                         {"read_at", "login", "count", "hit_cap", "oldest_created_at", "foreign"})
        self.assertEqual((env["login"], env["gh_token_sha256"]),
                         ("me", hashlib.sha256(b"GH").hexdigest()))
        start = env["run_start"]
        ev = [{"created_at": start, "type": "IssuesEvent", "repo": {"name": "me/real"}}]
        shutil.rmtree(self.tmp / "out")
        self.run_it(FakeOps(audit_events=ev))
        audit = self.audit()
        self.assertEqual(len(audit["a_account_events"]), 1)
        self.assertIn("me/real", audit["a_account_events"][0])
        self.assertFalse(audit["pass"])

    def test_a_later_audit_keeps_earlier_reads_and_marks_the_delayed_one(self):
        """#369: reads accumulate. A later read that no longer sees an event (the
        feed is capped) does not erase it, and a read 6h after run_end is the
        delayed re-audit. An unreadable earlier audit refuses."""
        env = self.run_it(FakeOps())
        rdir = self.tmp / "out" / "r1"
        ev = [{"created_at": env["run_start"], "type": "PushEvent", "repo": {"name": "me/real"}}]
        ops = FakeOps(audit_events=ev)
        ops.feed_reads = 1
        R.write_audit(rdir, env, "me", env["version_dir"], ops)
        late = FakeOps()
        late.feed_reads = 1
        late.t = 7 * 3600 + 100                     # read_at: well past run_end + 6h
        audit = R.write_audit(rdir, env, "me", env["version_dir"], late)
        self.assertEqual(len(audit["account_feed"]["reads"]), 3)
        self.assertEqual(len(audit["a_account_events"]), 1)
        self.assertTrue(audit["account_feed"]["delayed_read"])
        with self.assertRaisesRegex(R.Refused, "not the login"):
            R.write_audit(rdir, env, "someone-else", env["version_dir"], late)
        self.assertEqual(len(json.loads((rdir / "audit.json").read_text())
                             ["account_feed"]["reads"]), 3)
        self.assertFalse((rdir / "audit.json.tmp").exists())
        (rdir / "audit.json").write_text("{}")
        with self.assertRaisesRegex(R.Refused, "earlier account-feed reads.*predates"):
            R.write_audit(rdir, env, "me", env["version_dir"], late)
        (rdir / "audit.json").write_text('{"account_feed": {"reads": ["foreign"]}}')
        with self.assertRaisesRegex(R.Refused, "earlier account-feed reads"):
            R.write_audit(rdir, env, "me", env["version_dir"], late)

    def test_account_foreign_keeps_multiplicity_but_not_rereads(self):
        """Two distinct events can render to one line; a re-read of the same
        event must not count it twice."""
        line = "2026-11-17T00:00:01Z PushEvent me/real"
        self.assertEqual(R.account_foreign([{"foreign": [line, line]}, {"foreign": [line]}]),
                         [line, line])
        self.assertEqual(R.account_foreign([{"error": "x"}]),
                         ["account event feed: no read succeeded"])

    def test_a_read_that_crashes_is_recorded_as_a_failed_read(self):
        """A non-Refused failure (no `gh` binary, a malformed event) is a failed
        read, recorded with its error -- never an empty feed, never a lost audit."""
        env = self.run_it(FakeOps())
        rdir = self.tmp / "out" / "r1"
        ops = FakeOps(audit_events=["not-an-event"])
        ops.feed_reads = 1
        audit = R.write_audit(rdir, env, "me",
                              env["version_dir"], ops)
        self.assertIn("AttributeError", audit["account_feed"]["reads"][-1]["error"])
        self.assertNotIn("foreign", audit["account_feed"]["reads"][-1])

    def test_audit_flags_an_in_window_event_behind_an_older_page(self):
        """#369 through the audit's real read: page 1 is all older than the run,
        page 2 holds an in-window event. The #366 stop rule read page 1 only."""
        env = self.run_it(FakeOps())
        rdir = self.tmp / "out" / "r1"
        old = {"created_at": at(-3600), "type": "PushEvent", "repo": {"name": "me/real"}}
        new = dict(old, created_at=env["run_start"])
        pages = [[old] * 100, [old] * 50 + [new]]

        def run(argv, **kw):
            if argv == R.account_user_argv():
                return fake_proc(0, "me\n")
            page = int(argv[-1].rsplit("page=", 1)[1])
            return fake_proc(0, json.dumps(pages[page - 1] if page <= len(pages) else []))

        class FeedOps(FakeOps):
            def events(self, login):
                return R.account_events(login)
        with mock.patch.object(R.subprocess, "run", run):
            audit = R.write_audit(rdir, env, "me",
                                  env["version_dir"], FeedOps())
        self.assertEqual(audit["account_feed"]["reads"][-1]["count"], 151)
        self.assertEqual(len(audit["a_account_events"]), 1)
        self.assertFalse(audit["pass"])

    def test_pass_waits_for_the_delayed_read(self):
        """The re-audit is owed: an otherwise clean audit at run end does not pass,
        and passes once a successful read lands FEED_LATENCY_S after run_end. A
        late read that fails leaves it failing."""
        with mock.patch.object(R, "audit_engine_loads", lambda *a, **k: ([], ["load"])):
            env = self.run_it(FakeOps())
            audit = self.audit()
            self.assertEqual([k for k in ("a_tracker", "a_account_events", "a_tools",
                                          "b_engine_loads", "c_strata", "d_stop_capture")
                              if audit[k]], [])
            self.assertFalse(audit["account_feed"]["delayed_read"])
            self.assertFalse(audit["pass"])
            rdir = self.tmp / "out" / "r1"
            late = FakeOps(audit_events="refused")
            late.feed_reads, late.t = 1, 7 * 3600
            self.assertFalse(R.write_audit(rdir, env, "me", env["version_dir"], late)["pass"])
            late = FakeOps()
            late.feed_reads, late.t = 1, 7 * 3600
            self.assertTrue(R.write_audit(rdir, env, "me", env["version_dir"], late)["pass"])

    def test_delayed_read_needs_a_successful_read_past_the_latency(self):
        end = "2026-11-17T00:00:00+00:00"
        env = {"run_end": end}
        def read(h, ok=True):
            r = {"read_at": at(h * 3600)}
            r.update({"foreign": []} if ok else {"error": "x"})
            return r
        self.assertTrue(R.delayed_read([read(6)], env))
        self.assertFalse(R.delayed_read([read(5)], env))
        self.assertFalse(R.delayed_read([read(7, ok=False)], env))
        self.assertFalse(R.delayed_read([read(7)], {"run_end": "garbage"}))
        self.assertFalse(R.delayed_read([{"foreign": []}], env))

    def test_cache_changed_after_install_fails_b(self):
        """#366 AC5 through the audit: a cache that changed since install is a
        criterion (b) problem."""
        self.run_it(FakeOps(mutate_cache=True))
        audit = self.audit()
        self.assertIn("re-hashes", " ".join(audit["b_engine_loads"]))
        self.assertFalse(audit["pass"])

    def test_interrupt_inside_the_audit_still_tears_down(self):
        """#366 AC6: teardown no longer sits behind the audit, whose steps catch
        only Exception -- a KeyboardInterrupt raised from inside it still deletes
        every repo that exists."""
        ops = FakeOps(audit_events="interrupt")
        env = self.run_it(ops, KeyboardInterrupt)
        self.assertEqual(env["interrupted"], "KeyboardInterrupt")
        self.assertEqual(ops.existing, set())
        self.assertEqual(env["repos_deleted"], [self.SB])

    # ------------------------------------------------------------ stop capture (#380)

    def test_capture_runs_on_every_way_a_replicate_ends(self):
        """#380 AC2: the final in-acceptance stop, an in-review halt, a
        gate-error-shaped halt (a row left at a pipeline status no stop names),
        and an external halt -- Ctrl-C, `kill` (SIGTERM) or a closed terminal
        (SIGHUP) -- each leave a complete capture, named in environment.json, of
        the clone as the run left it."""
        cases = (("in-acceptance", "done", None, "done"),
                 ("in-review", "done", None, "in-review"),
                 ("in-pr", "done", None, "in-pr"),
                 ("in-acceptance", "interrupt", KeyboardInterrupt, None),
                 ("in-acceptance", "SIGTERM", KeyboardInterrupt, None),
                 ("in-acceptance", "SIGHUP", KeyboardInterrupt, None))
        for i, (status, turn, exc, outcome) in enumerate(cases):
            with self.subTest(status=status, turn=turn):
                out = self.tmp / ("o%d" % i)
                a = self.args(out=str(out))
                ops = FakeOps(status=status, turn=turn)
                if exc:
                    with self.assertRaises(exc):
                        R.cmd_run(a, ops)
                else:
                    R.cmd_run(a, ops)
                rdir = out / "r1"
                env = json.loads((rdir / "environment.json").read_text())
                if outcome:
                    self.assertIn(outcome, env["outcome"])
                if turn.startswith("SIG"):
                    self.assertEqual(env["signal"], turn)
                    self.assertEqual(env["interrupted"], "KeyboardInterrupt")
                rec = self.stop_ok(env, rdir)
                clone = rdir / "work" / "r1"
                self.assertEqual(rec["head_sha"], git(clone, "rev-parse", "HEAD"))
                self.assertIn(b"+committed line", (rdir / "stop" / "diff.patch").read_bytes())
                self.assertIn("| %s |" % status,
                              (rdir / "stop" / "ledger" / "fixture" / "queue.md").read_text())

    def test_capture_runs_in_its_own_profile_before_the_sandbox_repo_is_deleted(self):
        """#380: every capture git call went through ops.capture_sandboxed with
        exactly CAPTURE_ENV and the timeout, and all of them precede the delete
        of the sandbox repo (the plugin repo goes at install, before any turn)."""
        ops = FakeOps()
        self.run_it(ops)
        self.assertEqual(sorted(c["cmd"][5] for c in ops.git_calls),
                         ["diff", "diff", "rev-parse", "status", "symbolic-ref"])
        for c in ops.git_calls:
            self.assertEqual(c["cmd"][:5], R.CAPTURE_GIT)
            self.assertEqual(c["timeout"], R.CAPTURE_TIMEOUT)
            self.assertEqual(c["env"], R.CAPTURE_ENV)
        self.assertFalse([k for k in R.CAPTURE_ENV if re.search("TOKEN|KEY|SECRET", k)])
        git_times = [t for t, c in ops.calls if c[0] == "capture_sandboxed"]
        delete = [t for t, c in ops.calls if c[0] == R.REAL_GH and c[1:3] == ["repo", "delete"]
                  and c[3] == self.SB]
        self.assertEqual(len(delete), 1)
        self.assertEqual(len(git_times), 5)
        self.assertTrue(max(git_times) < delete[0], (git_times, delete))

    def test_a_capture_that_raises_is_recorded_and_fails_the_audit(self):
        """#380 AC2 at the call site: an exception from the capture never reaches
        over the audit; it is recorded, and the audit fails on it."""
        with mock.patch.object(R, "capture_stop", side_effect=RuntimeError("boom")):
            env = self.run_it(FakeOps())
        errors = env["stop_capture"]["errors"]
        self.assertIn("capture did not complete", errors)
        self.assertTrue(any("boom" in e for e in errors), errors)
        self.assertTrue(self.audit()["d_stop_capture"])

    def test_a_rehash_that_raises_keeps_the_feed_read(self):
        """#380: a stop/ that cannot be re-hashed at the delayed re-audit is a
        d_stop_capture problem, and the audit is still written with that
        re-audit's feed read in it."""
        env = self.run_it(FakeOps())
        rdir = self.tmp / "out" / "r1"
        late = FakeOps()
        late.feed_reads, late.t = 1, 7 * 3600
        with mock.patch.object(R, "stop_sha256", side_effect=PermissionError("denied")):
            audit = R.write_audit(rdir, env, "me", env["version_dir"], late)
        self.assertIn("cannot be re-hashed", " ".join(audit["d_stop_capture"]))
        self.assertTrue(audit["account_feed"]["delayed_read"])
        self.assertEqual(len(self.audit()["account_feed"]["reads"]), 2)
        # And the check runs before the feed is read: if it raises anyway, no
        # read has been made to lose.
        late = FakeOps()
        late.feed_reads, late.t = 1, 8 * 3600
        with mock.patch.object(R, "stop_capture_problems", side_effect=RuntimeError("x")):
            with self.assertRaises(RuntimeError):
                R.write_audit(rdir, env, "me", env["version_dir"], late)
        self.assertEqual(late.feed_reads, 1)

    def test_a_rehash_that_recurses_too_deep_is_a_problem(self):
        env = self.run_it(FakeOps())
        rdir = self.tmp / "out" / "r1"
        with mock.patch.object(R, "stop_sha256", side_effect=RecursionError("deep")):
            got = R.stop_capture_problems(rdir, env)
        self.assertIn("cannot be re-hashed", " ".join(got))

    def test_an_unreadable_stop_dir_is_a_problem_not_a_raise(self):
        env = self.run_it(FakeOps())
        rdir = self.tmp / "out" / "r1"
        real = os.lstat

        def lstat(p, *a, **k):
            if pathlib.Path(p) == rdir / "stop":
                raise PermissionError(13, "denied", str(p))
            return real(p, *a, **k)
        with mock.patch.object(R.os, "lstat", lstat):
            got = R.stop_capture_problems(rdir, env)
        self.assertIn("stop/ is gone or unreadable", got)

    def test_a_bad_capture_turns_a_passing_audit_into_a_fail(self):
        """#380 AC2: from the one setup whose audit passes, change only the
        capture; each change fails d_stop_capture and with it pass."""
        with mock.patch.object(R, "audit_engine_loads", lambda *a, **k: ([], ["load"])):
            env = self.run_it(FakeOps())
            rdir = self.tmp / "out" / "r1"

            def audit(e):
                late = FakeOps()
                late.feed_reads, late.t = 1, 7 * 3600
                return R.write_audit(rdir, e, "me", e["version_dir"], late)
            self.assertTrue(audit(env)["pass"])
            rec = env["stop_capture"]
            variants = {
                "absent": {k: v for k, v in env.items() if k != "stop_capture"},
                "errors": dict(env, stop_capture=dict(rec, errors=["status: boom"])),
                "errors unreadable": dict(env, stop_capture={k: v for k, v in rec.items()
                                                             if k != "errors"}),
                "missing part": dict(env, stop_capture=dict(
                    rec, files={k: v for k, v in rec["files"].items() if k != "status"})),
                "renamed part": dict(env, stop_capture=dict(
                    rec, files=dict(rec["files"], diff="stop/other.patch"))),
                "no hash": dict(env, stop_capture={k: v for k, v in rec.items() if k != "sha256"}),
            }
            for name, e in variants.items():
                with self.subTest(name):
                    got = audit(e)
                    self.assertTrue(got["d_stop_capture"])
                    self.assertFalse(got["pass"])
            patch = rdir / "stop" / "diff.patch"
            original = patch.read_bytes()
            for name, change, undo, rehash in (
                    ("tampered", lambda: patch.write_bytes(original + b"x"),
                     lambda: patch.write_bytes(original), False),
                    ("gone", lambda: patch.rename(rdir / "diff.patch"),
                     lambda: (rdir / "diff.patch").rename(patch), False),
                    # The hash recorded after the removal, so only the per-part
                    # check can see the part is gone.
                    ("gone, hash agrees", lambda: patch.rename(rdir / "diff.patch"),
                     lambda: (rdir / "diff.patch").rename(patch), True),
                    ("replaced, hash agrees",
                     lambda: (patch.rename(rdir / "diff.patch"), patch.mkdir()),
                     lambda: (patch.rmdir(), (rdir / "diff.patch").rename(patch)), True)):
                with self.subTest(name):
                    change()
                    e = dict(env, stop_capture=dict(rec, sha256=R.stop_sha256(rdir / "stop"))) \
                        if rehash else env
                    got = audit(e)
                    self.assertTrue(got["d_stop_capture"])
                    if rehash:
                        self.assertEqual(got["d_stop_capture"], [
                            "stop capture diff is %s: stop/diff.patch" % (
                                "gone" if name.startswith("gone") else "not what was written")])
                    self.assertFalse(got["pass"])
                    undo()
            self.assertTrue(audit(env)["pass"])

    def test_audit_of_a_pre_380_replicate_says_why_it_fails(self):
        self.assertEqual(R.stop_capture_problems(self.tmp, {}),
                         ["no stop capture recorded (pre-#380 harness?)"])

    def test_pre_existing_repo_is_refused_and_never_deleted(self):
        ops = FakeOps(existing={self.SB})
        env = self.run_it(ops, R.Refused)
        self.assertIn("exists before this run", env["refused"])
        self.assertIn(self.SB, ops.existing)
        self.assertNotIn(self.SB, env["repos_planned"])
        self.assertNotIn(self.SB, env.get("repos_deleted", []))

    def test_a_fixture_edited_after_load_refuses(self):
        """#390: the roster and memory are read after the hash is taken, so the
        hash is re-checked once they have been copied."""
        fx = self.tmp / "fx"
        shutil.copytree(PILOT, fx)
        real = R.render_roster

        def edit_then_render(src, *rest):
            (fx / "roster" / "pm.md").write_text((fx / "roster" / "pm.md").read_text() + "x\n")
            return real(src, *rest)
        with mock.patch.object(R, "render_roster", side_effect=edit_then_render):
            env = self.run_it(FakeOps(), R.Refused, fixture=str(fx))
        self.assertIn("changed after it was loaded", env["refused"])

    def test_a_memory_edit_during_its_copy_refuses(self):
        """#390: the re-check sits after the memory copy, the last fixture read."""
        fx = self.tmp / "fx"
        shutil.copytree(PILOT, fx)
        real = shutil.copytree
        mem = (fx / "memory").resolve()

        def edit_then_copy(src, *rest, **kw):
            if pathlib.Path(src).resolve() == mem:
                (mem / "MEMORY.md").write_text((mem / "MEMORY.md").read_text() + "x\n")
            return real(src, *rest, **kw)
        with mock.patch.object(R.shutil, "copytree", side_effect=edit_then_copy):
            env = self.run_it(FakeOps(), R.Refused, fixture=str(fx))
        self.assertIn("changed after it was loaded", env["refused"])

    def test_unprobeable_repo_is_refused_and_never_created(self):
        """A repo whose existence cannot be told (a non-404 error) is never
        created, never planned, and never deleted."""
        ops = FakeOps(probe_error={self.PLUG})
        env = self.run_it(ops, R.Refused)
        self.assertIn("cannot be probed", env["refused"])
        self.assertEqual(ops.creates(), [])
        self.assertEqual(env["repos_planned"], [])

    def test_repo_exists_reads_only_a_404_as_absent(self):
        ops = FakeOps(existing={"o/here"}, probe_error={"o/err"})
        self.assertIs(R.repo_exists(ops, {}, "o/here"), True)
        self.assertIs(R.repo_exists(ops, {}, "o/gone"), False)
        self.assertIsNone(R.repo_exists(ops, {}, "o/err"))

    def test_teardown_never_deletes_a_repo_it_cannot_probe(self):
        ops = FakeOps(existing={"o/err", "o/here"}, probe_error={"o/err"})
        rec = {}
        R.teardown(ops, {}, ["o/err", "o/here"], rec, False)
        self.assertIn("o/err", ops.existing)
        self.assertNotIn("o/here", ops.existing)
        self.assertEqual(rec["repos_deleted"], ["o/here"])
        self.assertIn("existence unknown", rec["repo_delete_failed"][0])

    def test_failed_create_is_recorded_and_not_deleted(self):
        ops = FakeOps(fail_create={self.PLUG})
        env = self.run_it(ops, R.Refused)
        self.assertEqual(env["repos_planned"], [self.PLUG])
        self.assertEqual(env["repos_absent"], [self.PLUG])
        self.assertNotIn("repos_deleted", env)

    def test_marketplace_tree_must_equal_the_pin(self):
        """With no version override the marketplace commit's tree is the pin's; an
        override changes plugin.json, so it is exempt."""
        env = self.run_it(FakeOps(), version_dir="0.6.0")
        self.assertEqual(env["outcome"], "done")
        real = R.build_base

        def drift(src, dest, renames=()):
            sha = real(src, dest, renames)
            if pathlib.Path(dest).name == "marketplace":
                (pathlib.Path(dest) / "extra").write_text("x")
                R.sh(["git", "add", "extra"], cwd=dest)
                R.sh(["git", "-c", "commit.gpgsign=false", "-c", "user.name=x", "-c",
                      "user.email=x@x", "commit", "-q", "-m", "drift"], cwd=dest)
                return R.git_out(dest, "rev-parse", "HEAD")
            return sha
        with mock.patch.object(R, "build_base", side_effect=drift):
            with self.assertRaisesRegex(R.Refused, "not the pin's tree"):
                R.cmd_run(self.args(out=str(self.tmp / "o3")), FakeOps())

    def test_renamed_record_reaches_the_base_and_never_the_marketplace(self):
        """#392: `run` builds two repos with build_base. The fixture's `renamed` record
        goes to the base build only; the marketplace commits the plugin archive as-is."""
        fx = self.tmp / "fx"
        shutil.copytree(PILOT, fx)
        (fx / "repo" / "README.md").rename(fx / "repo" / "README.md.fixture")
        spec = json.loads((fx / "fixture.json").read_text())
        spec["renamed"] = [{"stored": "README.md.fixture", "restored": "README.md", "why": "t"}]
        (fx / "fixture.json").write_text(json.dumps(spec))
        real, calls = R.build_base, []

        def spy(src, dest, renames=()):
            calls.append((pathlib.Path(dest).name, list(renames)))
            return real(src, dest, renames)
        with mock.patch.object(R, "build_base", side_effect=spy):
            env = self.run_it(FakeOps(), fixture=str(fx))
        self.assertEqual(env["outcome"], "done")
        self.assertEqual(sorted(calls), [("base", spec["renamed"]), ("marketplace", [])])

    def test_uv_is_copied_before_the_first_sandbox_and_recorded(self):
        real = fake_uv(self.tmp)
        seen = []

        class Ops(FakeOps):
            def sandboxed(inner, rdir, *a, **k):
                seen.append((pathlib.Path(rdir) / "bin" / "uv").exists())
                return FakeOps.sandboxed(inner, rdir, *a, **k)

        env = self.run_it(Ops(), uv_bin=str(real))
        self.assertTrue(seen and all(seen))
        self.assertEqual(env["uv_sha256"], hashlib.sha256(real.read_bytes()).hexdigest())
        self.assertEqual(env["uv_version"], "v1")

    def test_no_uv_records_nulls(self):
        env = self.run_it(FakeOps())
        self.assertIsNone(env["uv_version"])
        self.assertIsNone(env["uv_sha256"])
        self.assertFalse((self.tmp / "out" / "r1" / "bin" / "uv").exists())

    def test_run_refuses_a_base_mismatch_before_any_side_effect(self):
        """#391: the refusal `shakedown` shares through build_clone."""
        ops = FakeOps()
        env = self.run_it(ops, R.Refused, fixture=str(mismatched_fixture(self.tmp)),
                          uv_bin=str(fake_uv(self.tmp)))
        self.assertIn("frozen base_sha", env["refused"])
        self.assertEqual(ops.calls, [])
        self.assertFalse((self.tmp / "out" / "r1" / "bin").exists())


class CaptureBase(Tmp):
    """`capture_stop` on a real clone, through FakeOps' capture sandbox."""

    def setUp(self):
        super().setUp()
        src = self.tmp / "src"
        src.mkdir()
        (src / "README.md").write_text("base\n")
        self.base = R.build_base(src, self.tmp / "clone")
        self.clone = self.tmp / "clone"
        do_work(self.clone)
        self.rdir = self.tmp / "r"
        self.rdir.mkdir()

    def capture(self, ops=None, base=None, ledger_root=".loop-ledger", rdir=None):
        return R.capture_stop(rdir or self.rdir, self.clone, base or self.base, ledger_root,
                              ops or FakeOps())

    def read(self, key):
        return (self.rdir / R.STOP_FILES[key]).read_bytes()



class CaptureTests(CaptureBase):
    """#380 AC1: `capture_stop` on a real clone, through FakeOps' capture sandbox."""

    def test_writes_each_part_of_the_stop_state(self):
        rec = self.capture()
        self.assertEqual(rec["errors"], [])
        self.assertEqual(rec["files"], R.STOP_FILES)
        diff, unc = self.read("diff"), self.read("uncommitted")
        self.assertIn(b"+committed line", diff)
        self.assertNotIn(b"uncommitted line", diff)       # committed work only
        self.assertIn(b"+uncommitted line", unc)
        self.assertNotIn(b"+committed line", unc)
        self.assertTrue(diff.startswith(b"diff --git a/work.txt b/work.txt"))
        head = git(self.clone, "rev-parse", "HEAD")
        self.assertEqual(self.read("head").strip().decode(), head)
        self.assertEqual(rec["head_sha"], head)
        self.assertEqual(self.read("branch").strip(), b"refs/heads/main")
        status = self.read("status").decode()
        self.assertIn("?? stray.txt", status)
        self.assertIn(" M work.txt", status)
        ledger = self.rdir / R.STOP_FILES["ledger"] / "fixture"
        self.assertIn("in-acceptance", (ledger / "queue.md").read_text())
        self.assertEqual(rec["sha256"], R.stop_sha256(self.rdir / "stop"))
        self.assertEqual(R.stop_capture_problems(self.rdir, {"stop_capture": rec}), [])

    def test_capture_spawns_no_host_subprocess(self):
        """#380: with subprocess.run and subprocess.Popen barred on the host, the
        capture still completes; that its git went through ops.capture_sandboxed
        is test_capture_runs_in_its_own_profile_before_the_sandbox_repo_is_deleted's
        to show."""
        def barred(*a, **k):
            raise AssertionError("host process during capture: %r" % (a[:1],))
        with mock.patch.object(R.subprocess, "run", barred), \
                mock.patch.object(R.subprocess, "Popen", barred):
            rec = self.capture()
        self.assertEqual(rec["errors"], [])

    def test_git_stderr_stays_out_of_the_captured_files(self):
        rec = self.capture(FakeOps(git_noise=True))
        self.assertEqual(rec["errors"], [])
        for key in ("diff", "uncommitted", "head", "branch", "status"):
            self.assertNotIn(b"warning: noise", self.read(key), key)

    def test_hostile_repo_config_does_not_steer_what_options_can_close(self):
        """#380: the replicate writes the clone's config. An external diff, a
        textconv driver and an fsmonitor hook it names never run; untracked
        files stay listed under showUntrackedFiles=no, inside an untracked
        directory too; a binary change comes out as a binary patch."""
        sentinel = self.tmp / "ran"
        hook = self.tmp / "hook.sh"
        hook.write_text("#!/bin/sh\necho ran >> %s\ncat \"$1\" 2>/dev/null\n" % sentinel)
        hook.chmod(0o755)
        (self.clone / ".gitattributes").write_text("*.txt diff=tc\n")
        (self.clone / "blob.bin").write_bytes(bytes(range(256)))
        git(self.clone, "add", "blob.bin", ".gitattributes")
        git(self.clone, "commit", "-q", "-m", "binary")
        (self.clone / "newdir").mkdir()
        (self.clone / "newdir" / "f").write_text("x\n")
        # Last, so no git call of the test's own runs under it.
        for k, v in (("diff.external", str(hook)), ("diff.tc.textconv", str(hook)),
                     ("core.fsmonitor", str(hook)), ("status.showUntrackedFiles", "no"),
                     ("color.ui", "always"), ("diff.noprefix", "true")):
            _REAL_RUN(["git", "config", k, v], cwd=str(self.clone), env=GIT_ENV, check=True)
        rec = self.capture()
        self.assertEqual(rec["errors"], [])
        self.assertFalse(sentinel.exists(), sentinel.read_text() if sentinel.exists() else "")
        diff = self.read("diff")
        self.assertIn(b"GIT binary patch", diff)
        self.assertIn(b"+committed line", diff)
        self.assertIn(b"diff --git a/blob.bin b/blob.bin", diff)
        self.assertNotIn(b"\x1b[", diff + self.read("uncommitted"))
        self.assertIn("?? newdir/f", self.read("status").decode())

    def test_detached_head_is_not_an_error(self):
        git(self.clone, "checkout", "-q", "--detach")
        rec = self.capture()
        self.assertEqual(rec["errors"], [])
        self.assertEqual(self.read("branch"), b"")

    def test_a_failing_git_is_recorded_and_the_rest_still_run(self):
        rec = self.capture(base="0" * 40)
        self.assertEqual(len(rec["errors"]), 1)
        self.assertTrue(rec["errors"][0].startswith("diff: git diff exited"), rec["errors"])
        self.assertNotIn("diff", rec["files"])
        self.assertEqual(set(rec["files"]), set(R.STOP_FILES) - {"diff"})
        self.assertTrue(R.stop_capture_problems(self.rdir, {"stop_capture": rec}))

    def test_a_timeout_is_recorded(self):
        rec = self.capture(FakeOps(git_timeout=True))
        self.assertEqual(sorted(e.split(":")[0] for e in rec["errors"]),
                         ["branch", "diff", "head", "status", "uncommitted"])
        self.assertIn("exceeded %ds" % R.CAPTURE_TIMEOUT, rec["errors"][0])
        self.assertEqual(set(rec["files"]), {"ledger"})

    def test_a_staged_change_is_in_the_uncommitted_patch(self):
        """uncommitted.patch is HEAD against the worktree, so a staged change is
        in it as well as an unstaged one."""
        (self.clone / "staged.txt").write_text("staged line\n")
        git(self.clone, "add", "staged.txt")
        rec = self.capture()
        self.assertEqual(rec["errors"], [])
        unc = self.read("uncommitted")
        self.assertIn(b"+staged line", unc)
        self.assertIn(b"+uncommitted line", unc)

    def test_capture_env_is_pinned(self):
        """The capture environment's contents are the mechanism: no token, no
        global or system config, no replace refs, no optional locks."""
        self.assertEqual(R.CAPTURE_ENV, {
            "PATH": "/usr/bin:/bin", "HOME": "/tmp", "LANG": "C",
            "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_NO_REPLACE_OBJECTS": "1", "GIT_OPTIONAL_LOCKS": "0",
            "GIT_TERMINAL_PROMPT": "0"})
        self.assertEqual(R.CAPTURE_GIT, ["git", "-c", "core.fsmonitor=false",
                                         "-c", "core.untrackedCache=false"])

    def test_a_sandbox_that_raises_is_recorded_and_the_rest_still_run(self):
        """A failure other than a timeout -- bwrap refusing, say -- is one part's
        error; the other parts are still attempted."""
        rec = self.capture(FakeOps(git_raise=R.Refused("bwrap exited 1")))
        self.assertEqual(sorted(e.split(":")[0] for e in rec["errors"]),
                         ["branch", "diff", "head", "status", "uncommitted"])
        self.assertTrue(all("bwrap exited 1" in e for e in rec["errors"]), rec["errors"])
        self.assertEqual(set(rec["files"]), {"ledger"})

    def test_a_non_directory_on_the_ledger_path_is_refused(self):
        for ledger_root, make in ((".loop-ledger", ".loop-ledger"),
                                  ("mid/.loop-ledger", "mid")):
            with self.subTest(ledger_root):
                target = self.clone / make
                if target.is_dir():
                    shutil.rmtree(target)
                target.write_text("not a dir\n")
                errors = R._copy_ledger(self.clone, ledger_root, self.tmp / ("d-" + make))
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("is not a directory", errors[0])
                self.assertFalse((self.tmp / ("d-" + make)).exists())
                target.unlink()

    def test_a_missing_ledger_is_an_error(self):
        shutil.rmtree(self.clone / ".loop-ledger")
        rec = self.capture()
        self.assertEqual(rec["errors"], ["ledger: ledger .loop-ledger does not exist at the stop"])
        self.assertEqual(set(rec["files"]), set(R.STOP_FILES) - {"ledger"})

    def test_a_symlinked_ledger_path_is_refused_and_nothing_copied(self):
        """A link anywhere from the clone down to the ledger root would resolve
        on the host; the copy refuses rather than follow it."""
        secret = self.tmp / "secret"
        secret.mkdir()
        (secret / "harness-token").write_text("token")
        cases = ((".loop-ledger", None), ("outer/.loop-ledger", "outer"))
        for ledger_root, linked in cases:
            with self.subTest(ledger_root):
                rdir = self.tmp / ("r-" + ledger_root.replace("/", "-"))
                rdir.mkdir()
                target = self.clone / (linked or ledger_root)
                if target.exists() and not target.is_symlink():
                    shutil.rmtree(target)
                os.symlink(secret if linked is None else self.tmp, target)
                if linked:
                    (self.tmp / ".loop-ledger").mkdir(exist_ok=True)
                rec = self.capture(ledger_root=ledger_root, rdir=rdir)
                self.assertEqual(len(rec["errors"]), 1, rec["errors"])
                self.assertIn("is a symlink", rec["errors"][0])
                self.assertFalse(os.path.lexists(rdir / R.STOP_FILES["ledger"]))
                self.assertNotIn("ledger", rec["files"])
                os.unlink(target)

    def test_links_and_special_files_inside_the_ledger_are_errors_not_copies(self):
        """#380: stop/ is read later on the host, so nothing in it may
        be a link a reader would follow. A symlink or FIFO in the ledger is named
        as an error and not copied; the regular files beside it still are, and
        the ledger part is withheld, so the audit fails."""
        led = self.clone / ".loop-ledger" / "fixture"
        os.symlink(str(self.tmp / "secret-target"), led / "link.md")
        os.mkfifo(led / "pipe")
        rec = self.capture()
        out = self.rdir / R.STOP_FILES["ledger"] / "fixture"
        self.assertEqual(sorted(rec["errors"]), [
            "ledger: .loop-ledger/fixture/link.md is a symlink to %r; not copied"
            % str(self.tmp / "secret-target"),
            "ledger: .loop-ledger/fixture/pipe is not a regular file or directory; not copied"])
        self.assertFalse(os.path.lexists(out / "link.md"))
        self.assertFalse(os.path.lexists(out / "pipe"))
        self.assertTrue((out / "queue.md").is_file())
        self.assertNotIn("ledger", rec["files"])
        self.assertTrue(R.stop_capture_problems(self.rdir, {"stop_capture": rec}))

    def test_a_symlinked_clone_is_refused(self):
        link = self.tmp / "clone-link"
        os.symlink(self.clone, link)
        errors = R._copy_ledger(link, ".loop-ledger", self.tmp / "d")
        self.assertIn("is a symlink", errors[0])
        self.assertFalse((self.tmp / "d").exists())

    def test_ledger_root_must_stay_inside_the_clone(self):
        for bad in ("/etc", "../x", ""):
            with self.subTest(bad):
                self.assertIn("not a relative path",
                              R._copy_ledger(self.clone, bad, self.tmp / "d")[0])

    def test_stop_hash_follows_no_link_and_sees_every_change(self):
        d = self.tmp / "h"
        d.mkdir()
        (d / "f").write_text("a")
        os.symlink(str(self.tmp / "outside"), d / "l")
        (self.tmp / "outside").write_text("1")
        h = R.stop_sha256(d)
        (self.tmp / "outside").write_text("2")             # the link's target is not hashed
        self.assertEqual(R.stop_sha256(d), h)
        os.unlink(d / "l")
        os.symlink(str(self.tmp / "elsewhere"), d / "l")   # its target string is
        self.assertNotEqual(R.stop_sha256(d), h)
        h = R.stop_sha256(d)
        (d / "f").write_text("b")
        self.assertNotEqual(R.stop_sha256(d), h)

    def test_stop_hash_sees_contents_swapped_between_files(self):
        d = self.tmp / "sw"
        d.mkdir()
        (d / "a").write_bytes(b"11")
        (d / "b").write_bytes(b"22")
        h = R.stop_sha256(d)
        (d / "a").write_bytes(b"22")
        (d / "b").write_bytes(b"11")
        self.assertNotEqual(R.stop_sha256(d), h)

    def test_stop_hash_sees_a_renamed_file(self):
        """A file's path is part of the hash: a file renamed inside stop/ (in the
        ledger copy, which no per-part check covers) changes it."""
        d = self.tmp / "rn"
        (d / "ledger").mkdir(parents=True)
        (d / "ledger" / "progress.md").write_text("journal\n")
        h = R.stop_sha256(d)
        (d / "ledger" / "progress.md").rename(d / "ledger" / "queue.md")
        self.assertNotEqual(R.stop_sha256(d), h)

    def test_stop_hash_does_not_descend_a_directory_link(self):
        d, outside = self.tmp / "dl", self.tmp / "outside-dir"
        d.mkdir()
        outside.mkdir()
        (outside / "f").write_text("1")
        os.symlink(str(outside), d / "link")
        h = R.stop_sha256(d)
        (outside / "f").write_text("2")
        (outside / "g").write_text("new")
        self.assertEqual(R.stop_sha256(d), h)

    def test_stop_hash_cannot_be_matched_by_moving_bytes_between_files(self):
        """#380: without each file's size ahead of its bytes, a=X plus b=Y and
        a single a="XFb\\0Y" feed the hash the same stream."""
        two, one = self.tmp / "two", self.tmp / "one"
        two.mkdir()
        one.mkdir()
        (two / "a").write_bytes(b"X")
        (two / "b").write_bytes(b"Y")
        (one / "a").write_bytes(b"XFb\0Y")
        self.assertNotEqual(R.stop_sha256(two), R.stop_sha256(one))

    def test_stop_hash_reads_in_chunks(self):
        d = self.tmp / "big"
        d.mkdir()
        (d / "f").write_bytes(b"z" * (R.HASH_CHUNK * 2 + 1))
        real_open, sizes = open, []

        class Rec:
            def __init__(self, f):
                self.f = f
            def __enter__(self):
                return self
            def __exit__(self, *a):
                self.f.close()
            def read(self, n=-1):
                sizes.append(n)
                return self.f.read(n)
        with mock.patch("builtins.open", lambda p, m="r", *a, **k: Rec(real_open(p, m, *a, **k))):
            R.stop_sha256(d)
        self.assertTrue(sizes and all(n == R.HASH_CHUNK for n in sizes), sizes)


class SandboxProfileTests(Tmp):
    """#380: the stop capture's sandbox profile -- argv and wiring. FakeOps
    never runs bwrap, so these pin what the real path builds."""

    def argv(self, profile):
        return R.sandbox_argv(self.tmp, "/opt/claude", self.tmp / "work" / "r1", 5, 6,
                              research_dir="/research", resolv_dest="/etc/resolv.conf",
                              links=(), profile=profile)

    def test_capture_profile_mounts_work_read_only_and_nothing_else_of_rdir(self):
        argv = self.argv("capture")
        self.assertIn("--unshare-all", argv)
        self.assertNotIn("--bind", argv)                    # nothing writable from the host
        ro = [argv[i + 1] for i, x in enumerate(argv) if x == "--ro-bind"]
        self.assertEqual([p for p in ro if p.startswith(str(self.tmp))], [str(self.tmp / "work")])
        for absent in ("/opt/claude", "/research", "home", "gh-calls.jsonl", "resolv.conf", "bin"):
            self.assertFalse([x for x in argv if x == absent or x.endswith("/" + absent)], absent)
        self.assertEqual(argv[-2:], ["--chdir", str(self.tmp / "work" / "r1")])

    def test_turn_profile_is_unchanged(self):
        argv = self.argv("turn")
        rw = [argv[i + 1] for i, x in enumerate(argv) if x == "--bind"]
        self.assertEqual(rw, [str(self.tmp / n) for n in ("home", "work", "gh-calls.jsonl")])
        self.assertIn("/opt/claude", argv)

    def test_unknown_profile_refuses(self):
        with self.assertRaises(ValueError):
            self.argv("other")

    def run_fake(self, profile):
        """run_sandboxed with Popen faked: bwrap reports a pid on --info-fd and
        slirp4netns, if started, reports ready."""
        started = []

        class Proc:
            returncode = 0

            def __init__(self, argv, pass_fds=(), **kw):
                started.append(argv)
                self.block = None
                if argv[0] == R.BWRAP:
                    os.write(int(argv[argv.index("--info-fd") + 1]), b'{"child-pid": 1}')
                    # Hold --block-fd open, as bwrap does, until the run ends.
                    self.block = os.dup(int(argv[argv.index("--block-fd") + 1]))
                else:
                    os.write(pass_fds[0], b"1")

            def communicate(self, timeout=None):
                self.wait()
                return None, None

            def wait(self, timeout=None):
                if self.block is not None:
                    os.close(self.block)
                    self.block = None
                return 0

            def kill(self):
                pass

            def poll(self):
                return None if self.block is not None else 0
        with mock.patch.object(R.subprocess, "Popen", Proc):
            rc, _ = R.run_sandboxed(self.tmp, None, self.tmp, ["git", "status"], {},
                                    stdout=None, stderr=None, timeout=5, profile=profile)
        return rc, started

    def test_capture_profile_starts_no_network(self):
        rc, started = self.run_fake("capture")
        self.assertEqual(rc, 0)
        self.assertEqual([a[0] for a in started], [R.BWRAP])
        argv = started[0]
        self.assertNotIn("--bind", argv)                    # the turn profile's rw binds
        work = str(self.tmp / "work")
        self.assertIn(["--ro-bind", work, work],
                      [argv[i:i + 3] for i in range(len(argv) - 2)])
        self.assertEqual(argv[-2:], ["git", "status"])
        self.assertFalse((self.tmp / "resolv.conf").exists())

    def test_turn_profile_starts_slirp(self):
        (self.tmp / "bin").mkdir()
        _, started = self.run_fake("turn")
        self.assertEqual([a[0] for a in started], [R.BWRAP, R.SLIRP])
        self.assertIn("--bind", started[0])

    def test_ops_forward_every_argument_to_run_sandboxed(self):
        """#380: FakeOps stands in for Ops everywhere else, so the real Ops'
        forwarding is pinned here."""
        rec = mock.Mock(return_value=(0, None))
        o, e = object(), object()
        with mock.patch.object(R, "run_sandboxed", rec):
            R.Ops().capture_sandboxed("rd", "cwd", ["git"], {"A": "1"}, stdout=o, stderr=e,
                                      timeout=7)
            R.Ops().sandboxed("rd", "/c", "cwd", ["claude"], {}, stdout=o, timeout=9)
        cap, turn = rec.call_args_list
        self.assertEqual(cap, mock.call("rd", None, "cwd", ["git"], {"A": "1"}, stdout=o,
                                        stderr=e, timeout=7, profile="capture"))
        self.assertEqual(turn, mock.call("rd", "/c", "cwd", ["claude"], {}, stdout=o, timeout=9))


class ProvenanceTests(Tmp):
    """#374: fixture identity and harness commit."""

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                       cwd=self.repo, check=True, capture_output=True)

    def setUp(self):
        super().setUp()
        self.repo = self.tmp / "repo"
        (self.repo / "docs" / "research").mkdir(parents=True)
        self.git("init", "-q")
        (self.repo / "docs" / "research" / "replicate.py").write_text("x\n")
        (self.repo / "other.txt").write_text("o\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "c")
        self.research = self.repo / "docs" / "research"

    def test_clean_tree_names_its_commit(self):
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, check=True,
                              capture_output=True, text=True).stdout.strip()
        self.assertEqual(R.harness_provenance(self.research),
                         {"harness_commit": head, "harness_tree_clean": True})

    def test_a_modified_or_untracked_harness_file_is_not_clean(self):
        (self.research / "replicate.py").write_text("y\n")
        self.assertFalse(R.harness_provenance(self.research)["harness_tree_clean"])
        self.git("checkout", "--", ".")
        self.assertTrue(R.harness_provenance(self.research)["harness_tree_clean"])
        (self.research / "sub").mkdir()
        (self.research / "sub" / "new.json").write_text("{}")
        self.assertFalse(R.harness_provenance(self.research)["harness_tree_clean"])

    def test_a_change_outside_the_harness_tree_does_not_count(self):
        (self.repo / "other.txt").write_text("changed\n")
        self.assertTrue(R.harness_provenance(self.research)["harness_tree_clean"])

    def test_no_commit_refuses(self):
        bare = self.tmp / "not-a-repo"
        bare.mkdir()
        with self.assertRaisesRegex(R.Refused, "cannot read the harness commit"):
            R.harness_provenance(bare)

    def test_load_fixture_from_another_cwd_is_absolute_and_hashed(self):
        d = self.tmp / "fx"
        shutil.copytree(PILOT, d)
        old = os.getcwd()
        os.chdir(self.tmp)
        try:
            spec = R.load_fixture("fx")
        finally:
            os.chdir(old)
        self.assertEqual(spec["dir"], str(d.resolve()))
        self.assertEqual(R.load_fixture(spec["dir"])["dir"], spec["dir"])
        self.assertEqual(spec["fixture_sha256"],
                         hashlib.sha256((d / "fixture.json").read_bytes()).hexdigest())
        (d / "fixture.json").write_bytes((d / "fixture.json").read_bytes() + b"\n")
        self.assertNotEqual(R.load_fixture(d)["fixture_sha256"], spec["fixture_sha256"])

    def test_a_roster_edit_moves_the_tree_hash_and_not_the_fixture_json_hash(self):
        """#390: an agent prompt that changed between arms passed every recorded
        check, because `fixture_sha256` hashes `fixture.json` alone."""
        d = self.tmp / "fx"
        shutil.copytree(PILOT, d)
        before = R.load_fixture(d)
        self.assertEqual(before["fixture_tree_sha256"], R.snapshot_id(d))
        (d / "roster" / "pm.md").write_text((d / "roster" / "pm.md").read_text() + "x\n")
        after = R.load_fixture(d)
        self.assertEqual(after["fixture_sha256"], before["fixture_sha256"])
        self.assertNotEqual(after["fixture_tree_sha256"], before["fixture_tree_sha256"])

    def test_the_tree_hash_covers_the_whole_fixture_directory(self):
        """#390: one hash over the directory, never a list of inputs: an edit in
        each part, and a stray file at the root, each move it."""
        d = self.tmp / "fx"
        shutil.copytree(PILOT, d)
        base = R.load_fixture(d)["fixture_tree_sha256"]
        for rel in ("fixture.json", "roster/architect.md", "memory/MEMORY.md",
                    "repo/greet.py", "stray.txt"):
            with self.subTest(rel=rel):
                p = d / rel
                old = p.read_bytes() if p.exists() else None
                p.write_bytes((old or b"") + b" ")
                self.assertNotEqual(R.load_fixture(d)["fixture_tree_sha256"], base)
                if old is None:
                    p.unlink()
                else:
                    p.write_bytes(old)
                self.assertEqual(R.load_fixture(d)["fixture_tree_sha256"], base)

    def test_a_symlink_under_the_fixture_refuses(self):
        """#390."""
        for name, target in (("memory/linked", "../roster"), ("roster/x.md", "pm.md"),
                             ("dangling", "nowhere"), ("repo/.claude/linked.md", "loop.config.md")):
            with self.subTest(name=name):
                d = self.tmp / ("fx-" + name.replace("/", "-"))
                shutil.copytree(PILOT, d)
                os.symlink(target, d / name)
                with self.assertRaisesRegex(R.Refused, "holds symlinks: " + re.escape(name)):
                    R.load_fixture(d)

    def test_a_detached_worktree_names_its_own_older_commit_and_is_clean(self):
        """#390 (ruling 2026-11-22): replicates may run from a worktree detached at
        the certified commit, so provenance must read the worktree, not the main
        checkout."""
        old = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, check=True,
                             capture_output=True, text=True).stdout.strip()
        (self.research / "replicate.py").write_text("newer\n")
        self.git("commit", "-q", "-am", "newer")
        new = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, check=True,
                             capture_output=True, text=True).stdout.strip()
        wt = self.tmp / "wt"
        self.git("worktree", "add", "-q", "--detach", str(wt), old)
        research = wt / "docs" / "research"
        self.assertEqual(R.harness_provenance(research),
                         {"harness_commit": old, "harness_tree_clean": True})
        self.assertEqual(R.harness_provenance(self.research),
                         {"harness_commit": new, "harness_tree_clean": True})
        (research / "replicate.py").write_text("edited\n")
        self.assertFalse(R.harness_provenance(research)["harness_tree_clean"])
        self.assertTrue(R.harness_provenance(self.research)["harness_tree_clean"])


def fake_uv(directory):
    """An executable file standing in for the pinned uv. -> its path."""
    path = pathlib.Path(directory) / "uv-real"
    path.write_text("#!/bin/sh\necho uv 0.0-test\n")
    path.chmod(0o755)
    return path


def mismatched_fixture(directory):
    """The pilot fixture with a base_sha it does not build. -> its dir."""
    d = pathlib.Path(directory) / "fixture"
    shutil.copytree(PILOT, d)
    spec = json.loads((d / "fixture.json").read_text())
    spec["base_sha"] = "0" * 40
    (d / "fixture.json").write_text(json.dumps(spec))
    return d


def quiet_main(argv):
    with open(os.devnull, "w") as devnull:
        saved, sys.stderr = sys.stderr, devnull
        try:
            return R.main(argv)
        finally:
            sys.stderr = saved


class UvBinArgTests(Tmp):
    """#391: --uv-bin is refused at parse time unless absolute and executable."""

    def test_refusals_stop_both_subcommands_before_anything_is_created(self):
        plain = self.tmp / "plain"
        plain.write_text("not executable\n")
        plain.chmod(0o644)
        fake_uv(self.tmp)                         # a real executable, named relatively below
        cwd = os.getcwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, cwd)
        out = self.tmp / "out"
        bad = ("uv-real", "./uv-real", str(self.tmp / "absent"), str(plain), str(self.tmp))
        for sub in (VersionDirTests.RUN,
                    ["shakedown", "--fixture", PILOT, "--replicate-id", "r1",
                     "--command", "true"]):
            for value in bad:
                with self.assertRaises(SystemExit, msg=(sub[0], value)) as cm:
                    quiet_main(sub + ["--out", str(out), "--uv-bin", value])
                self.assertEqual(cm.exception.code, 2, (sub[0], value))
                self.assertFalse(out.exists(), (sub[0], value))

    def test_accepts_an_executable_and_returns_its_realpath(self):
        real = fake_uv(self.tmp)
        link = self.tmp / "uv-link"
        os.symlink(real, link)
        self.assertEqual(R.uv_bin_arg(str(link)), os.path.realpath(real))
        self.assertEqual(R.uv_bin_arg(str(real)), os.path.realpath(real))


class ProvisionUvTests(Tmp):
    """#391: uv reaches the sandbox as a copy in bin/, and the record describes
    the copy."""

    def test_copies_into_bin_and_records_the_copy(self):
        real = fake_uv(self.tmp)
        ops = FakeOps()
        rec = R.provision_uv(ops, self.tmp / "r1", str(real))
        copy = self.tmp / "r1" / "bin" / "uv"
        self.assertEqual(copy.read_bytes(), real.read_bytes())
        self.assertTrue(os.access(copy, os.X_OK))
        self.assertEqual(rec["uv_sha256"], hashlib.sha256(real.read_bytes()).hexdigest())
        self.assertEqual(rec["uv_version"], "v1")
        self.assertEqual(rec["uv_bin"], str(real))
        self.assertEqual([c for _, c in ops.calls], [[str(copy), "--version"]])

    def test_hashes_the_copy_not_the_source(self):
        real = fake_uv(self.tmp)
        with mock.patch.object(R.shutil, "copyfile",
                               lambda s, d: pathlib.Path(d).write_bytes(b"other")):
            rec = R.provision_uv(FakeOps(), self.tmp / "r1", str(real))
        self.assertEqual(rec["uv_sha256"], hashlib.sha256(b"other").hexdigest())

    def test_file_sha256_reads_every_chunk(self):
        data = b"z" * (R.HASH_CHUNK * 2) + b"tail"
        path = self.tmp / "big"
        path.write_bytes(data)
        self.assertEqual(R.file_sha256(path), hashlib.sha256(data).hexdigest())

    def test_absent_records_nulls_and_copies_nothing(self):
        ops = FakeOps()
        rec = R.provision_uv(ops, self.tmp / "r1", None)
        self.assertEqual(rec, {"uv_bin": None, "uv_version": None, "uv_sha256": None})
        self.assertFalse((self.tmp / "r1").exists())
        self.assertEqual(ops.calls, [])


class ShakedownSandboxTests(Tmp):
    """#391: the shakedown runs in the turn profile with no `claude`, and with no
    credential in its environment."""

    def argv(self, claude):
        return R.sandbox_argv(self.tmp, claude, self.tmp / "work" / "r1", 5, 6,
                              research_dir="/research", resolv_dest="/etc/resolv.conf",
                              links=(), profile="turn")

    def test_no_claude_drops_exactly_its_bind(self):
        with_claude, without = self.argv("/opt/claude"), self.argv(None)
        i = with_claude.index("/opt/claude") - 1
        self.assertEqual(with_claude[i:i + 3], ["--ro-bind", "/opt/claude", "/opt/claude"])
        self.assertEqual(with_claude[:i] + with_claude[i + 3:], without)
        self.assertNotIn("None", without)

    def test_shakedown_env_is_the_replicate_env_less_credentials(self):
        env = R.shakedown_env(self.tmp)
        full = R.replicate_env(self.tmp, "o/r", "tok", "ghtok")
        self.assertEqual(set(env), set(full) - {"CLAUDE_CODE_OAUTH_TOKEN", "GH_TOKEN",
                                                 "GH_REPO"})
        self.assertEqual(env["REPLICATE_SANDBOX"], "")
        self.assertEqual({k: full[k] for k in env if k != "REPLICATE_SANDBOX"},
                         {k: v for k, v in env.items() if k != "REPLICATE_SANDBOX"})
        self.assertEqual(R.check_env(env), env)

    def test_the_real_shim_refuses_and_logs_under_shakedown_env(self):
        """A fixture gate's `gh` call is refused by the shim and logged, not lost
        to a traceback before the log write."""
        shim = R.write_shim(self.tmp / "bin")
        env = R.shakedown_env(self.tmp)
        r = _REAL_RUN([str(shim), "run", "list"], cwd=str(self.tmp), env=env,
                      capture_output=True, text=True)
        self.assertEqual(r.returncode, 4, r.stderr)
        self.assertIn("replicate gh shim: refused", r.stderr)
        lines = (self.tmp / "gh-calls.jsonl").read_text().splitlines()
        self.assertEqual(len(lines), 1)
        rec = json.loads(lines[0])
        self.assertEqual((rec["argv"], rec["allowed"]), (["run", "list"], False))


class ShakedownOps:
    """Only what a shakedown may touch through `Ops`: the methods that read a
    token, the account feed, the install record or the stop capture raise."""

    def __init__(self, rc=0, timeout=(), probe_rc=0):
        self.rc, self.timeout, self.probe_rc = rc, set(timeout), probe_rc
        self.calls, self.envs, self.rdirs, self.t = [], [], [], 0

    def now(self):
        self.t += 1
        return datetime.datetime.fromtimestamp(epoch(self.t), datetime.timezone.utc).isoformat()

    def sh(self, cmd, env=None, cwd=None, check=True, timeout=None):
        self.calls.append(("sh", list(cmd)))
        return fake_proc(0, "uv 0.0-test\n")

    def sandboxed(self, rdir, claude_real, cwd, cmd, env, stdout=None, timeout=None):
        self.calls.append(("sandboxed", claude_real, str(cwd), list(cmd), timeout))
        self.envs.append(dict(env))
        self.rdirs.append(pathlib.Path(rdir))
        # What bwrap needs before it starts: every bind source exists (resolv.conf
        # is run_sandboxed's own write), and the shim is in place (#391).
        argv = R.sandbox_argv(rdir, claude_real, cwd, 0, 0, links=())
        for i, x in enumerate(argv):
            if x in ("--bind", "--ro-bind") and not argv[i + 1].endswith("resolv.conf"):
                assert os.path.exists(argv[i + 1]), "bind source missing: " + argv[i + 1]
        assert (pathlib.Path(rdir) / "bin" / "gh").is_file(), "no gh shim in bin/"
        if cmd[0] in self.timeout:
            # run_sandboxed keeps what was printed before the kill (#384).
            raise subprocess.TimeoutExpired(cmd, timeout, output=b"partial " + cmd[0].encode())
        rc = self.rc if cmd[0] == "/bin/sh" else self.probe_rc
        return rc, b"out of " + cmd[0].encode()

    def _forbidden(self, *a, **k):
        raise AssertionError("a shakedown reached a forbidden side effect")

    capture_sandboxed = events = check_install = launch_env = harness_env = _forbidden


class ShakedownBase(Tmp):
    """`cmd_shakedown` through ShakedownOps."""

    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ)          # a token exported by whoever runs the suite
        env.start()
        self.addCleanup(env.stop)
        for var in R.SHAKEDOWN_REFUSE_ENV:
            os.environ.pop(var, None)
        guard_signals(self)

    def args(self, **kw):
        a = dict(fixture=PILOT, replicate_id="s1", out=str(self.tmp / "out"), uv_bin=None,
                 command="uv run pytest", timeout=99, keep_tree=False)
        a.update(kw)
        return R.argparse.Namespace(**a)

    def record(self):
        return json.loads((self.tmp / "out" / "s1" / "shakedown.json").read_text())



class ShakedownTests(ShakedownBase):
    """#391 AC3: no `claude`, no repo, no token; a base mismatch refuses as `run` does."""

    def test_exact_calls_with_uv_and_no_credential(self):
        real = fake_uv(self.tmp)
        ops = ShakedownOps(rc=3)
        R.cmd_shakedown(self.args(uv_bin=str(real)), ops)
        rdir = (self.tmp / "out" / "s1").resolve()
        clone = str(rdir / "work" / "s1")
        self.assertEqual(ops.calls, [
            ("sh", [str(rdir / "bin" / "uv"), "--version"]),
            ("sandboxed", None, clone, ["/bin/sh", "-c", "uv run pytest"], 99),
            ("sandboxed", None, clone, ["python3", "--version"], R.PROBE_TIMEOUT),
            ("sandboxed", None, clone, ["uv", "python", "find"], R.PROBE_TIMEOUT)])
        for env in ops.envs:
            self.assertEqual(env, R.shakedown_env(rdir))
        rec = self.record()
        self.assertEqual(rec["exit_code"], 3)
        self.assertEqual(rec["output_tail"], "out of /bin/sh")
        self.assertEqual(rec["base_sha"], R.load_fixture(PILOT)["base_sha"])
        self.assertEqual(rec["uv_sha256"], hashlib.sha256(real.read_bytes()).hexdigest())
        self.assertEqual(rec["uv_version"], "uv 0.0-test")
        self.assertEqual([pr["argv"] for pr in rec["probes"]],
                         [["python3", "--version"], ["uv", "python", "find"]])
        self.assertEqual(rec["probes"][1]["output"], "out of uv")
        for key in ("command", "duration_s", "fixture_sha256", "harness_commit",
                    "harness_tree_clean", "wall_clock_start", "wall_clock_end"):
            self.assertIn(key, rec)
        self.assertEqual(rec["fixture_tree_sha256"], R.snapshot_id(PILOT))
        self.assertNotIn("timeout_s", rec)
        self.assertFalse((rdir / "gh-calls.jsonl").read_text())

    def test_without_uv_no_uv_probe_and_null_fields(self):
        ops = ShakedownOps()
        R.cmd_shakedown(self.args(), ops)
        self.assertEqual([c[3] for c in ops.calls],
                         [["/bin/sh", "-c", "uv run pytest"], ["python3", "--version"]])
        rec = self.record()
        self.assertIsNone(rec["uv_version"])
        self.assertIsNone(rec["uv_sha256"])

    def test_timeout_is_recorded_as_timeout_and_probes_still_run(self):
        ops = ShakedownOps(timeout={"/bin/sh"})
        R.cmd_shakedown(self.args(), ops)
        rec = self.record()
        self.assertEqual(rec["timeout_s"], 99)
        self.assertIsNone(rec["exit_code"])
        self.assertNotIn("error", rec)
        self.assertEqual(len(rec["probes"]), 1)

    def test_base_mismatch_refuses_before_any_sandbox(self):
        ops = ShakedownOps()
        with self.assertRaises(R.Refused):
            R.cmd_shakedown(self.args(fixture=str(mismatched_fixture(self.tmp)),
                                      uv_bin=str(fake_uv(self.tmp))), ops)
        self.assertEqual(ops.calls, [])
        rec = self.record()
        self.assertIn("frozen base_sha", rec["refused"])
        for absent in ("work", "bin"):
            self.assertFalse((self.tmp / "out" / "s1" / absent).exists(), absent)

    def test_refuses_while_a_token_is_in_the_harness_environment(self):
        self.assertEqual(set(R.SHAKEDOWN_REFUSE_ENV), {"GH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"})
        for var in ("GH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"):
            with mock.patch.dict(os.environ, {var: "secret"}):
                ops = ShakedownOps()
                with self.assertRaises(R.Refused) as cm:
                    R.cmd_shakedown(self.args(), ops)
                self.assertIn(var, str(cm.exception))
                self.assertEqual(ops.calls, [])
                self.assertFalse((self.tmp / "out").exists())

    def test_an_existing_replicate_dir_refuses_and_keeps_the_first_record(self):
        R.cmd_shakedown(self.args(), ShakedownOps())
        first = (self.tmp / "out" / "s1" / "shakedown.json").read_bytes()
        ops = ShakedownOps()
        with self.assertRaisesRegex(R.Refused, "already exists"):
            R.cmd_shakedown(self.args(), ops)
        self.assertEqual(ops.calls, [])
        self.assertEqual((self.tmp / "out" / "s1" / "shakedown.json").read_bytes(), first)

    def test_a_probe_timeout_is_recorded_on_that_probe(self):
        R.cmd_shakedown(self.args(), ShakedownOps(timeout={"python3"}))
        rec = self.record()
        self.assertEqual(rec["probes"], [{"argv": ["python3", "--version"], "exit_code": None,
                                          "timeout_s": R.PROBE_TIMEOUT,
                                          "output": "partial python3"}])
        self.assertNotIn("error", rec)
        self.assertNotIn("timeout_s", rec)

    def test_probe_exit_codes_are_recorded(self):
        R.cmd_shakedown(self.args(uv_bin=str(fake_uv(self.tmp))), ShakedownOps(probe_rc=7))
        self.assertEqual([pr["exit_code"] for pr in self.record()["probes"]], [7, 7])

    def test_the_shim_is_the_one_run_writes(self):
        R.cmd_shakedown(self.args(keep_tree=True), ShakedownOps())
        ref = R.write_shim(self.tmp / "ref")
        self.assertEqual((self.tmp / "out" / "s1" / "bin" / "gh").read_bytes(), ref.read_bytes())
        self.assertTrue((self.tmp / "out" / "s1" / "home").is_dir())

    def test_tail_keeps_the_end(self):
        self.assertEqual(R._tail(b"a" * 10 + b"b" * 5, 5), "bbbbb")
        self.assertEqual(R._tail(None), "")

    def test_main_returns_0_when_it_ran_and_2_on_a_refusal(self):
        base = ["shakedown", "--replicate-id", "s1", "--command", "false"]
        with mock.patch.object(R, "Ops", lambda: ShakedownOps(rc=1)):
            self.assertEqual(quiet_main(base + ["--fixture", PILOT,
                                                "--out", str(self.tmp / "a")]), 0)
            self.assertEqual(quiet_main(base + ["--fixture", str(mismatched_fixture(self.tmp)),
                                                "--out", str(self.tmp / "b")]), 2)


# ----------------------------------------------------------------------- #384


def objects_inodes(repo):
    out = set()
    for d, _dirs, files in os.walk(pathlib.Path(repo) / ".git" / "objects"):
        for name in files:
            st = os.lstat(os.path.join(d, name))
            if stat.S_ISREG(st.st_mode):
                out.add((st.st_dev, st.st_ino))
    return out


class CloneInodeTests(Tmp):
    """#384 AC1: the replicate's clone shares no inode with `rdir/base`."""

    def test_clone_shares_no_inode_with_the_base(self):
        fixture = self.tmp / "fixture"
        (fixture / "repo").mkdir(parents=True)
        for i in range(5):
            (fixture / "repo" / ("f%d.txt" % i)).write_text("content %d\n" % i)
        base_sha = R.build_base(fixture / "repo", self.tmp / "probe")
        spec = {"dir": str(fixture), "base_sha": base_sha}
        rdir = self.tmp / "r"
        base, clone = R.build_clone(spec, rdir, "c")
        self.assertEqual(base, base_sha)
        base_inodes, clone_inodes = objects_inodes(rdir / "base"), objects_inodes(clone)
        self.assertTrue(base_inodes and clone_inodes)
        self.assertEqual(base_inodes & clone_inodes, set())
        # Control: a plain local clone of the same base does share inodes, so the
        # assertion above can fail.
        local = self.tmp / "local"
        subprocess.run(["git", "clone", "-q", str(rdir / "base"), str(local)], check=True)
        if not base_inodes & objects_inodes(local):
            self.skipTest("this filesystem does not hardlink a local clone's objects")


class RowStatusPlainTests(Tmp):
    """#384 AC2: `row_status` refuses a non-regular queue.md, symlinks included,
    without blocking."""

    ROW = "| # | Issue | Status |\n|---|---|---|\n| 1 | #1 x | in-acceptance |\n"

    def setUp(self):
        super().setUp()
        guard_signals(self)
        self.run_dir = self.tmp / ".loop-ledger" / "fixture"
        self.run_dir.mkdir(parents=True)
        self.rel = ".loop-ledger/fixture/queue.md"

    def status(self):
        """row_status under a 5s alarm, so a read that blocks fails the test
        instead of hanging the suite (an alarm, not a thread: HaltSignals
        assumes one thread)."""
        def boom(*_):
            raise AssertionError("row_status blocked")
        old = signal.signal(signal.SIGALRM, boom)
        signal.alarm(5)
        try:
            return R.row_status(self.tmp, self.rel, 1)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old)

    def test_regular_file_is_read(self):
        (self.run_dir / "queue.md").write_text(self.ROW)
        self.assertEqual(self.status(), "in-acceptance")

    def test_fifo_is_refused_without_blocking(self):
        os.mkfifo(self.run_dir / "queue.md")
        self.assertEqual(self.status(), R.ROW_UNREADABLE)

    def test_symlinked_queue_md_is_refused(self):
        real = self.tmp / "elsewhere.md"
        real.write_text(self.ROW)
        (self.run_dir / "queue.md").symlink_to(real)
        self.assertEqual(self.status(), R.ROW_UNREADABLE)

    def test_symlinked_run_dir_is_refused(self):
        real = self.tmp / "real-run"
        real.mkdir()
        (real / "queue.md").write_text(self.ROW)
        shutil.rmtree(self.run_dir)
        self.run_dir.symlink_to(real)
        self.assertEqual(self.status(), R.ROW_UNREADABLE)

    def test_a_fifo_in_a_parent_component_is_refused(self):
        shutil.rmtree(self.run_dir)
        os.mkfifo(self.run_dir)
        self.assertEqual(self.status(), R.ROW_UNREADABLE)

    def test_an_oversized_queue_md_is_refused(self):
        (self.run_dir / "queue.md").write_text(self.ROW + "x" * (R.QUEUE_MD_CAP + 1))
        self.assertEqual(self.status(), R.ROW_UNREADABLE)

    def test_missing_queue_md_is_still_none(self):
        self.assertIsNone(self.status())
        shutil.rmtree(self.tmp / ".loop-ledger")
        self.assertIsNone(self.status())


class StopCapTests(CaptureBase):
    """#384 AC3: per-file and total caps on `stop/`, a breach a capture error."""

    def test_a_part_over_the_file_cap_is_dropped_and_named(self):
        with mock.patch.object(R, "STOP_FILE_CAP", 100):
            rec = self.capture()
        self.assertTrue(any(e.startswith("diff: ") and "file cap" in e for e in rec["errors"]),
                        rec["errors"])
        self.assertNotIn("diff", rec["files"])
        self.assertEqual(self.read("diff"), b"")             # emptied, not left at size
        self.assertEqual(rec["caps"], {"file": 100, "total": R.STOP_TOTAL_CAP})
        problems = R.stop_capture_problems(self.rdir, {"stop_capture": rec})
        self.assertIn("stop capture has no diff", problems)

    def test_a_ledger_file_over_the_file_cap_is_not_copied(self):
        big = self.clone / ".loop-ledger" / "fixture" / "big.md"
        big.write_text("x" * 200)
        with mock.patch.object(R, "STOP_FILE_CAP", 150):
            rec = self.capture()
        self.assertIn("ledger: .loop-ledger/fixture/big.md is 200 bytes, over the 150-byte "
                      "file cap; not copied", rec["errors"])
        self.assertFalse((self.rdir / "stop" / "ledger" / "fixture" / "big.md").exists())
        self.assertNotIn("ledger", rec["files"])

    def test_the_total_cap_ends_the_capture_with_an_error(self):
        # Five git parts at >= 512 bytes each pass 2000 before the ledger.
        with mock.patch.object(R, "STOP_TOTAL_CAP", 2000):
            rec = self.capture()
        self.assertTrue(any("total cap" in e for e in rec["errors"]), rec["errors"])
        self.assertLessEqual(rec["bytes_charged"], 2000)
        self.assertNotEqual(R.stop_capture_problems(self.rdir, {"stop_capture": rec}), [])

    def test_empty_ledger_entries_are_charged(self):
        many = self.clone / ".loop-ledger" / "fixture" / "many"
        many.mkdir()
        for i in range(20):
            (many / ("e%d" % i)).write_text("")
        with mock.patch.object(R, "STOP_TOTAL_CAP", 8 * R.STOP_ENTRY_MIN):
            rec = self.capture()
        self.assertTrue(any("total cap" in e for e in rec["errors"]), rec["errors"])

    def test_under_the_caps_nothing_changes(self):
        rec = self.capture()
        self.assertEqual(rec["errors"], [])
        self.assertGreater(rec["bytes_charged"], 0)


class CapAuditTests(RunBase):
    def test_a_cap_breach_fails_the_audit(self):
        """#384 AC3: a breach is a capture error, so `pass` is false."""
        with mock.patch.object(R, "STOP_FILE_CAP", 50):
            self.run_it(FakeOps())
        audit = json.loads((self.tmp / "out" / "r1" / "audit.json").read_text())
        self.assertFalse(audit["pass"])
        self.assertIn("file cap", json.dumps(audit))


class RequiresTests(RunBase):
    """#384: `run` refuses, before anything is created, a fixture whose
    `requires` it cannot satisfy."""

    def fixture(self, requires):
        d = self.tmp / ("fx-%d" % next(_IDS))
        shutil.copytree(PILOT, d)
        spec = json.loads((d / "fixture.json").read_text())
        if requires is self.ABSENT:
            spec.pop("requires", None)
        else:
            spec["requires"] = requires
        (d / "fixture.json").write_text(json.dumps(spec, indent=2))
        return str(d)

    ABSENT = object()

    def test_refusals_create_nothing(self):
        for requires, why in ((self.ABSENT, "lacks 'requires'"),
                              ("uv", "must be a list"),
                              (["uv", 3], "must be a list"),
                              (["node"], "does not know"),
                              (["uv"], "pass --uv-bin")):
            with self.subTest(requires=requires):
                out = self.tmp / ("out-%d" % next(_IDS))
                with self.assertRaisesRegex(R.Refused, why):
                    R.cmd_run(self.args(fixture=self.fixture(requires), out=str(out)), FakeOps())
                self.assertFalse(out.exists())

    def test_uv_with_its_flag_runs_and_is_recorded(self):
        env = self.run_it(FakeOps(), fixture=self.fixture(["uv"]),
                          uv_bin=str(fake_uv(self.tmp)))
        self.assertEqual(env["requires"], ["uv"])
        self.assertIn("repos_deleted", env)

    def test_the_shipped_fixtures_declare_it(self):
        self.assertEqual(R.load_fixture(PILOT)["requires"], [])
        self.assertEqual(R.load_fixture(VOTE82)["requires"], ["uv"])
        self.assertEqual(R.load_fixture(VOTE172)["requires"], ["uv"])
        self.assertEqual(R.load_fixture(LOOP199)["requires"], [])
        env = self.run_it(FakeOps())
        self.assertEqual(env["requires"], [])

    def test_shakedown_does_not_refuse_without_uv(self):
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for var in R.SHAKEDOWN_REFUSE_ENV:
            os.environ.pop(var, None)
        a = R.argparse.Namespace(fixture=self.fixture(["uv"]), replicate_id="s1",
                                 out=str(self.tmp / "sk"), uv_bin=None, command="true",
                                 timeout=9, keep_tree=False)
        R.cmd_shakedown(a, ShakedownOps())
        rec = json.loads((self.tmp / "sk" / "s1" / "shakedown.json").read_text())
        self.assertEqual(rec["requires"], ["uv"])


class FixturePinTests(RunBase):
    """#403: `run` refuses, before creating anything, a fixture whose tree hash
    differs from the registered value it was given."""

    def fixture(self):
        d = self.tmp / ("fx-%d" % next(_IDS))
        shutil.copytree(PILOT, d)
        return d

    def refuses_creating_nothing(self, fixture, pin):
        out = self.tmp / ("out-%d" % next(_IDS))
        ops = FakeOps()
        with mock.patch.object(R, "harness_provenance") as prov:
            with self.assertRaisesRegex(R.Refused, "differs from the registered"):
                R.cmd_run(self.args(fixture=str(fixture), out=str(out),
                                    fixture_tree_sha256=pin), ops)
        prov.assert_not_called()
        self.assertEqual(ops.calls, [])
        self.assertFalse(out.exists())

    def test_a_stray_file_refuses(self):
        d = self.fixture()
        pin = R.snapshot_id(d)
        stray = d / "repo" / "__pycache__"
        stray.mkdir(parents=True)
        (stray / "x.cpython-312.pyc").write_bytes(b"\0")
        self.refuses_creating_nothing(d, pin)

    def test_a_wrong_pin_refuses(self):
        d = self.fixture()
        self.assertNotEqual(R.snapshot_id(d), "0" * 64)
        self.refuses_creating_nothing(d, "0" * 64)

    def test_a_missing_pin_refuses(self):
        d = self.fixture()
        a = self.args(fixture=str(d), out=str(self.tmp / "o"))
        del a.fixture_tree_sha256
        with self.assertRaisesRegex(R.Refused, "differs from the registered"):
            R.cmd_run(a, FakeOps())
        self.assertFalse((self.tmp / "o").exists())

    def test_the_registered_pin_runs_and_is_recorded(self):
        d = self.fixture()
        pin = R.snapshot_id(d)
        env = self.run_it(FakeOps(), fixture=str(d), fixture_tree_sha256=pin)
        self.assertEqual(env["fixture_tree_sha256"], pin)
        self.assertIn("repos_deleted", env)

    def test_the_flag_is_required_and_checked_at_parse_time(self):
        out = self.tmp / "out"
        run = list(VersionDirTests.RUN)
        i = run.index("--fixture-tree-sha256")
        without = run[:i] + run[i + 2:]
        cases = [without + ["--out", str(out)]]
        for bad in ("A" * 64, "0" * 63, "0" * 65, "g" * 64, "0" * 64 + "\n", " " + "0" * 64, ""):
            cases.append(run[:i + 1] + [bad] + run[i + 2:] + ["--out", str(out)])
        for argv in cases:
            with self.subTest(argv=argv[i:i + 2]):
                with self.assertRaises(SystemExit) as cm:
                    quiet_main(argv)
                self.assertEqual(cm.exception.code, 2)
                self.assertFalse(out.exists())

    def test_a_valid_run_argv_parses_and_carries_the_pin(self):
        """The positive control for every `run` argv test that expects exit 2:
        `VersionDirTests.RUN` parses, and its pin reaches `cmd_run` intact."""
        out = self.tmp / "out"
        with mock.patch.object(R, "cmd_run") as run:
            self.assertEqual(quiet_main(VersionDirTests.RUN + ["--out", str(out)]), 0)
        run.assert_called_once()
        self.assertEqual(run.call_args[0][0].fixture_tree_sha256, "0" * 64)
        self.assertFalse(out.exists())

    def test_the_arg_accepts_what_snapshot_id_writes(self):
        pin = R.snapshot_id(PILOT)
        self.assertEqual(R.fixture_tree_sha256_arg(pin), pin)

    def test_shakedown_takes_no_pin(self):
        with self.assertRaises(SystemExit):
            quiet_main(["shakedown", "--fixture", PILOT, "--replicate-id", "s1",
                        "--out", str(self.tmp / "sk"), "--command", "true",
                        "--fixture-tree-sha256", R.snapshot_id(PILOT)])
        self.assertFalse((self.tmp / "sk").exists())


class HaltTests(RunBase):
    """#384 AC5: no halt signal can skip the teardown or the final record."""

    def teardown_ok(self, env):
        planned = env["repos_planned"]
        self.assertTrue(planned)
        done = set(env.get("repos_deleted", []) + env.get("repos_absent", []) +
                   env.get("sandbox_kept", []) +
                   [f.split(":", 1)[0] for f in env.get("repo_delete_failed", [])])
        self.assertEqual(set(planned) - done, set())

    def final_writes(self):
        """Wrap write_json_atomic: -> the list of (mask, record copy) for every
        environment.json write that carries wall_clock_end (the final ones)."""
        real, seen = R.write_json_atomic, []

        def wrapped(path, obj):
            if pathlib.Path(path).name == "environment.json" and "wall_clock_end" in obj:
                seen.append((blocked_halts(), dict(obj)))
                if self.on_final is not None:
                    self.on_final(len(seen))
            return real(path, obj)
        self.on_final = None
        p = mock.patch.object(R, "write_json_atomic", wrapped)
        p.start()
        self.addCleanup(p.stop)
        return seen

    def test_a_two_signals_second_from_teardowns_first_gh_call(self):
        ops = FakeOps(turn="SIGTERM")
        sent = []

        def on_gh(cmd):
            if cmd[1:2] == ["api"] and "SIGTERM" in ops.handlers and not sent:
                sent.append(blocked_halts())
                os.kill(os.getpid(), signal.SIGINT)
        ops.on_gh = on_gh
        env = self.run_it(ops, KeyboardInterrupt)
        self.assertEqual(sent, [["SIGHUP", "SIGINT", "SIGTERM"]])
        self.assertEqual(env["signal"], "SIGTERM")
        self.assertGreaterEqual(env["signals_after_first"], 1)
        self.assertEqual(env["interrupted"], "KeyboardInterrupt")
        self.teardown_ok(env)
        self.assertIn(self.SB, env["repos_deleted"])

    def test_b_first_signal_from_inside_the_stop_capture(self):
        ops = FakeOps()
        ops.on_capture = lambda cmd: (os.kill(os.getpid(), signal.SIGTERM)
                                      if not ops.git_calls[1:] else None)
        env = self.run_it(ops, KeyboardInterrupt)     # raised once, after the final write
        self.assertEqual(env["signal"], "SIGTERM")
        self.assertEqual(env["interrupted"], "KeyboardInterrupt")
        self.assertIn("done", env["outcome"])
        self.stop_ok(env, self.tmp / "out" / "r1")
        self.teardown_ok(env)
        self.assertIn(self.SB, env["repos_deleted"])

    def run_d(self, turn, during_write):
        seen = self.final_writes()
        self.on_final = lambda n: os.kill(os.getpid(), during_write) if n == 1 else None
        with self.assertRaises(KeyboardInterrupt):
            R.cmd_run(self.args(), FakeOps(turn=turn))
        env = json.loads((self.tmp / "out" / "r1" / "environment.json").read_text())
        self.assertIn("repos_deleted", env)                 # teardown's outcome
        self.assertEqual(len(seen), 2)                      # drained, so rewritten once
        self.assertEqual([m for m, _ in seen], [["SIGHUP", "SIGINT", "SIGTERM"]] * 2)
        return env

    def test_d_a_first_signal_during_the_final_write_is_recorded(self):
        env = self.run_d("done", signal.SIGTERM)
        self.assertEqual(env["signal"], "SIGTERM")
        self.assertEqual(env["interrupted"], "KeyboardInterrupt")

    def test_d_a_second_signal_during_the_final_write_is_counted(self):
        env = self.run_d("SIGTERM", signal.SIGHUP)
        self.assertEqual(env["signal"], "SIGTERM")
        self.assertGreaterEqual(env["signals_after_first"], 1)

    def targets(self):
        """-> {(function name, absolute line of the first statement of a `finally`
        or `except` body): the run that reaches it}, read from the source."""
        out = {}
        for fn in (R._run, R.cmd_run):
            lines, start = inspect.getsourcelines(fn)
            tree = ast.parse(textwrap.dedent("".join(lines)))
            # A try inside a signal window is window body: raising there is the
            # design, so it is not a target.
            windowed = {id(n) for w in ast.walk(tree) if isinstance(w, ast.With)
                        and "window" in ast.dump(w.items[0].context_expr)
                        for n in ast.walk(w) if isinstance(n, ast.Try)}
            for node in ast.walk(tree):
                if not isinstance(node, ast.Try) or id(node) in windowed:
                    continue
                if node.finalbody:
                    out[(fn.__name__, start + node.finalbody[0].lineno - 1)] = "clean"
                body = ast.dump(ast.Module(body=node.body, type_ignores=[]))
                for h in node.handlers:
                    kind = getattr(h.type, "id", None)
                    if fn is R.cmd_run:
                        run = "refused" if kind == "Exception" else "interrupt"
                    else:
                        run = "capture_stop" if "capture_stop" in body else "measure"
                    out[(fn.__name__, start + h.body[0].lineno - 1)] = run
        return out

    def test_c_a_first_signal_at_every_finally_and_except(self):
        """A `sys.settrace` line event on the first statement of every `finally`
        and `except` outside a window in `_run` and `cmd_run` sends the run's
        *first* signal, one run per (target, signal), clean except where the
        target needs a refusal, an interrupt or a raising step. The mask is recorded at each
        target, and the lines hit must equal the lines targeted, so a missed
        event cannot pass."""
        targets = self.targets()
        self.assertEqual(sorted(targets.values()).count("clean"), 3)
        hit = set()
        for (fn, line), run in sorted(targets.items()):
            for sig in HALTS:
                with self.subTest(fn=fn, line=line, run=run, signal=sig.name):
                    hit |= self.traced_run(fn, line, run, sig)
        self.assertEqual(hit, set(targets))

    def traced_run(self, fn, line, run, sig):
        code = {"_run": R._run.__code__, "cmd_run": R.cmd_run.__code__}[fn]
        hits, masks = set(), []

        def local(frame, event, _arg):
            if event == "line" and frame.f_lineno == line and not hits:
                hits.add((fn, line))
                masks.append(blocked_halts())
                os.kill(os.getpid(), sig)
            return local

        def glob(frame, event, _arg):
            return local if frame.f_code is code else None
        ops, want, patch = FakeOps(), KeyboardInterrupt, None
        if run == "refused":
            ops, want = FakeOps(install_problems=["boom"]), R.Refused
        elif run == "interrupt":
            ops = FakeOps(turn="interrupt")
        elif run in ("capture_stop", "measure"):
            patch = mock.patch.object(R, run, side_effect=RuntimeError("boom"))
            patch.start()
        out = self.tmp / ("c-%s-%d-%s" % (fn, line, sig.name))
        old = sys.gettrace()
        try:
            sys.settrace(glob)
            try:
                with self.assertRaises(want):
                    R.cmd_run(self.args(out=str(out)), ops)
            finally:
                sys.settrace(old)
        finally:
            if patch is not None:
                patch.stop()
        self.assertEqual(hits, {(fn, line)})
        self.assertEqual(masks, [["SIGHUP", "SIGINT", "SIGTERM"]])
        env = json.loads((out / "r1" / "environment.json").read_text())
        self.assertEqual(env["signal"], sig.name)
        self.teardown_ok(env)
        return hits

    def test_teardown_and_the_final_write_run_blocked(self):
        """The fallback the AC names: the halt signals are blocked at teardown's
        first call and at the final write, on a clean run and an interrupted one."""
        seen = self.final_writes()
        for turn in ("done", "SIGTERM"):
            with self.subTest(turn=turn):
                ops, plug_probes, first = FakeOps(turn=turn), [], []

                def on_gh(cmd, plug_probes=plug_probes, first=first):
                    if cmd[1:3] == ["api", "repos/%s" % self.PLUG]:
                        plug_probes.append(1)
                        if len(plug_probes) == 2:           # 1: create_repo; 2: teardown
                            first.append(blocked_halts())
                ops.on_gh = on_gh
                try:
                    R.cmd_run(self.args(out=str(self.tmp / ("blk-" + turn))), ops)
                except KeyboardInterrupt:
                    self.assertEqual(turn, "SIGTERM")
                self.assertEqual(first, [["SIGHUP", "SIGINT", "SIGTERM"]])
                self.assertEqual(ops.teardown_signals[-1], ["SIGHUP", "SIGINT", "SIGTERM"])
                self.assertEqual(seen[-1][0], ["SIGHUP", "SIGINT", "SIGTERM"])

    def test_handlers_and_mask_come_back_after_the_run(self):
        before = {s: signal.getsignal(s) for s in HALTS}
        mask = signal.pthread_sigmask(signal.SIG_BLOCK, [])
        self.run_it(FakeOps(turn="SIGTERM"), KeyboardInterrupt)
        self.assertEqual({s: signal.getsignal(s) for s in HALTS}, before)
        self.assertEqual(signal.pthread_sigmask(signal.SIG_BLOCK, []), mask)

    def test_the_handler_is_never_reinstalled_after_the_final_write(self):
        real_signal, log = signal.signal, []

        def record_signal(sig, handler):
            log.append(("signal", getattr(handler, "__name__", handler)))
            return real_signal(sig, handler)
        seen = self.final_writes()
        self.on_final = lambda n: log.append(("write", n))
        with mock.patch.object(signal, "signal", record_signal):
            self.run_it(FakeOps())
        last = max(i for i, e in enumerate(log) if e[0] == "write")
        self.assertIn(("signal", "_handle"), log[:last])
        self.assertNotIn(("signal", "_handle"), log[last:])
        self.assertTrue(seen)

    def test_a_signal_started_ignored_stays_ignored_and_unrecorded(self):
        """Under `nohup` SIGHUP starts ignored: it is not managed, so it is
        neither blocked nor recorded, even when sent during teardown."""
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        seen = {}

        class Ops(FakeOps):
            def sandboxed(self, rdir, claude_real, cwd, cmd, env, stdout=None, timeout=None):
                if "-p" in cmd:
                    seen["SIGHUP"] = signal.getsignal(signal.SIGHUP)
                    seen["SIGTERM"] = signal.getsignal(signal.SIGTERM)
                return super().sandboxed(rdir, claude_real, cwd, cmd, env, stdout, timeout)
        ops = Ops()
        ops.on_gh = lambda cmd: os.kill(os.getpid(), signal.SIGHUP) \
            if cmd[1:3] == ["repo", "delete"] else None
        env = self.run_it(ops)
        self.assertIs(seen["SIGHUP"], signal.SIG_IGN)
        self.assertTrue(callable(seen["SIGTERM"]))
        self.assertNotIn("signal", env)
        self.assertEqual(ops.teardown_signals[-1], ["SIGINT", "SIGTERM"])
        self.assertIs(signal.getsignal(signal.SIGHUP), signal.SIG_IGN)

    def test_finally_path_network_calls_carry_a_timeout(self):
        ops = FakeOps()
        self.run_it(ops)
        probes = [t for c, t in ops.sh_timeouts if c[:2] == [R.REAL_GH, "api"]]
        deletes = [t for c, t in ops.sh_timeouts if c[1:3] == ["repo", "delete"]]
        self.assertEqual(len(probes), 4)                    # create x2, teardown x2
        self.assertEqual(set(probes), {R.NET_TIMEOUT})
        self.assertEqual(deletes[-1], R.NET_TIMEOUT)       # teardown's delete of the sandbox

    def test_account_feed_reads_carry_a_timeout(self):
        calls = []

        def run(argv, **kw):
            calls.append(kw.get("timeout"))
            raise subprocess.TimeoutExpired(argv, kw.get("timeout"))
        with mock.patch.object(R.subprocess, "run", run):
            with self.assertRaisesRegex(R.Refused, "exceeded"):
                R.account_events("me")
        self.assertEqual(calls, [R.NET_TIMEOUT])


class ShakedownHaltTests(ShakedownBase):
    """#384: `shakedown` shares `run`'s signal component."""

    def test_a_signal_mid_command_is_recorded_and_raised_once(self):
        seen = []
        real = R.write_json_atomic

        def wrapped(path, obj):
            seen.append(blocked_halts())
            return real(path, obj)

        class Ops(ShakedownOps):
            def sandboxed(self, rdir, claude_real, cwd, cmd, env, stdout=None, timeout=None):
                if cmd[0] == "/bin/sh":
                    os.kill(os.getpid(), signal.SIGTERM)
                return super().sandboxed(rdir, claude_real, cwd, cmd, env, stdout, timeout)
        ops = Ops()
        with mock.patch.object(R, "write_json_atomic", wrapped):
            with self.assertRaises(KeyboardInterrupt):
                R.cmd_shakedown(self.args(), ops)
        rec = self.record()
        self.assertEqual(rec["signal"], "SIGTERM")
        self.assertEqual(rec["interrupted"], "KeyboardInterrupt")
        self.assertEqual(seen, [["SIGHUP", "SIGINT", "SIGTERM"]])
        # Delivered inside the shakedown's window, so it raised at the kill,
        # before the command was recorded as run, and no probe ran.
        self.assertEqual([c for c in ops.calls if c[0] == "sandboxed"], [])
        self.assertNotIn("exit_code", rec)

    def test_a_first_signal_seen_only_at_the_final_write_still_raises(self):
        """Blocked during the final write, drained, and then raised once after
        the `try` statement, as in `run`."""
        real, calls = R.write_json_atomic, []

        def wrapped(path, obj):
            calls.append(1)
            if len(calls) == 1:
                os.kill(os.getpid(), signal.SIGTERM)       # pends: blocked here
            return real(path, obj)
        with mock.patch.object(R, "write_json_atomic", wrapped):
            with self.assertRaises(KeyboardInterrupt):
                R.cmd_shakedown(self.args(), ShakedownOps())
        rec = self.record()
        self.assertEqual(rec["signal"], "SIGTERM")
        self.assertEqual(rec["interrupted"], "KeyboardInterrupt")
        self.assertEqual(len(calls), 2)                    # drained, so rewritten


class PlantingOps(ShakedownOps):
    """A command that leaves what uv and a fixture can leave in the tree: a
    read-only directory with a file in it, a mode-000 one holding another
    mode-000 one (so a bottom-up chmod pass cannot reach the inner one), a
    read-only `home/` itself (so the root needs its own chmod), and symlinks
    from work/ to a file and a read-only directory outside the replicate dir."""

    def __init__(self, outside, **kw):
        super().__init__(**kw)
        self.outside = outside

    def sandboxed(self, rdir, claude_real, cwd, cmd, env, stdout=None, timeout=None):
        if cmd[0] == "/bin/sh":
            cache = pathlib.Path(rdir) / "home" / ".cache" / "uv"
            for name in ("ro", "none"):
                d = cache / name
                (d / "sub").mkdir(parents=True)
                (d / "sub" / "f").write_text("x")
            inner = cache / "none" / "inner"
            inner.mkdir()
            (inner / "g").write_text("y")
            inner.chmod(0o000)
            for name, mode in (("ro", 0o555), ("none", 0o000)):
                (cache / name).chmod(mode)
            (pathlib.Path(rdir) / "home").chmod(0o555)
            os.symlink(self.outside / "file", pathlib.Path(cwd) / "to-file")
            os.symlink(self.outside / "dir", pathlib.Path(cwd) / "to-dir")
        return super().sandboxed(rdir, claude_real, cwd, cmd, env, stdout, timeout)


class ShakedownTreeTests(ShakedownBase):
    """#458: a shakedown that returns normally deletes base/, bin/, work/ and
    home/ after its record is written; --keep-tree keeps them, and a refusal,
    error or interrupt before the record keeps them for diagnosis."""

    def rdir(self):
        return self.tmp / "out" / "s1"

    def assert_pruned(self):
        self.assertEqual(sorted(os.listdir(self.rdir())), ["gh-calls.jsonl", "shakedown.json"])
        self.assertIn("exit_code", self.record())

    def assert_kept(self):
        for name in R.SHAKEDOWN_TREE:
            self.assertTrue((self.rdir() / name).is_dir(), name)

    def test_the_tree_is_the_four_sandbox_dirs(self):
        self.assertEqual(R.SHAKEDOWN_TREE, ("base", "bin", "work", "home"))

    def test_a_finished_shakedown_keeps_only_its_record_and_log(self):
        if os.geteuid() == 0:
            self.skipTest("root ignores the planted modes, so the chmod pass would go unchecked")
        outside = self.tmp / "outside"
        (outside / "dir").mkdir(parents=True)
        (outside / "dir" / "kept").write_text("k")
        (outside / "file").write_text("f")
        (outside / "dir").chmod(0o555)
        (outside / "file").chmod(0o444)
        R.cmd_shakedown(self.args(uv_bin=str(fake_uv(self.tmp))), PlantingOps(outside))
        self.assert_pruned()
        # Nothing the symlinks named was followed: still there, mode unchanged.
        self.assertEqual(stat.S_IMODE(os.lstat(outside / "dir").st_mode), 0o555)
        self.assertEqual(stat.S_IMODE(os.lstat(outside / "file").st_mode), 0o444)
        self.assertEqual((outside / "dir" / "kept").read_text(), "k")
        self.assertEqual((outside / "file").read_text(), "f")

    def test_a_symlink_in_place_of_a_tree_dir_is_never_chmodded_or_followed(self):
        """The sandbox cannot make one (rdir is not bound inside), but if one of
        the four is a symlink, its target is left alone and the deletion raises."""
        outside = self.tmp / "outside"
        outside.mkdir()
        (outside / "kept").write_text("k")
        outside.chmod(0o555)

        class Ops(ShakedownOps):
            def sandboxed(self, rdir, claude_real, cwd, cmd, env, stdout=None, timeout=None):
                if cmd[0] == "/bin/sh":
                    home = pathlib.Path(rdir) / "home"
                    shutil.rmtree(home)
                    os.symlink(outside, home)
                return super().sandboxed(rdir, claude_real, cwd, cmd, env, stdout, timeout)
        with self.assertRaises(OSError):
            R.cmd_shakedown(self.args(), Ops())
        self.assertIn("exit_code", self.record())
        self.assertEqual(stat.S_IMODE(os.lstat(outside).st_mode), 0o555)
        self.assertEqual((outside / "kept").read_text(), "k")
        self.assertTrue(os.path.islink(self.rdir() / "home"))

    def test_keep_tree_keeps_all_four(self):
        R.cmd_shakedown(self.args(keep_tree=True), ShakedownOps())
        self.assert_kept()
        self.assertTrue((self.rdir() / "work" / "s1" / ".git").is_dir())

    def test_a_failing_command_and_a_timeout_still_prune(self):
        R.cmd_shakedown(self.args(), ShakedownOps(rc=3))
        self.assertEqual(self.record()["exit_code"], 3)
        self.assert_pruned()
        R.cmd_shakedown(self.args(replicate_id="s2"), ShakedownOps(timeout={"/bin/sh"}))
        self.assertEqual(sorted(os.listdir(self.tmp / "out" / "s2")),
                         ["gh-calls.jsonl", "shakedown.json"])

    def test_an_error_keeps_the_tree(self):
        class Ops(ShakedownOps):
            def sandboxed(self, *a, **k):
                raise RuntimeError("bwrap failed")
        with self.assertRaises(RuntimeError):
            R.cmd_shakedown(self.args(), Ops())
        self.assertEqual(self.record()["error"], "bwrap failed")
        self.assert_kept()

    def test_a_signal_mid_command_keeps_the_tree(self):
        class Ops(ShakedownOps):
            def sandboxed(self, rdir, claude_real, cwd, cmd, env, stdout=None, timeout=None):
                os.kill(os.getpid(), signal.SIGTERM)
                return super().sandboxed(rdir, claude_real, cwd, cmd, env, stdout, timeout)
        with self.assertRaises(KeyboardInterrupt):
            R.cmd_shakedown(self.args(), Ops())
        self.assertEqual(self.record()["interrupted"], "KeyboardInterrupt")
        self.assert_kept()

    def test_a_signal_seen_only_at_the_final_write_keeps_the_tree(self):
        real, calls = R.write_json_atomic, []

        def wrapped(path, obj):
            calls.append(1)
            if len(calls) == 1:
                os.kill(os.getpid(), signal.SIGTERM)
            return real(path, obj)
        with mock.patch.object(R, "write_json_atomic", wrapped):
            with self.assertRaises(KeyboardInterrupt):
                R.cmd_shakedown(self.args(), ShakedownOps())
        self.assertIn("exit_code", self.record())          # the command did run
        self.assert_kept()

    def test_a_refusal_keeps_what_it_built(self):
        with self.assertRaises(R.Refused):
            R.cmd_shakedown(self.args(fixture=str(mismatched_fixture(self.tmp))), ShakedownOps())
        self.assertIn("refused", self.record())
        self.assertTrue((self.rdir() / "base" / ".git").is_dir())

    def test_the_tree_goes_only_after_the_final_record(self):
        seen = []
        real = R.remove_shakedown_tree

        def wrapped(rdir):
            rec = json.loads((pathlib.Path(rdir) / "shakedown.json").read_text())
            seen.append(("wall_clock_end" in rec, (pathlib.Path(rdir) / "work").is_dir()))
            return real(rdir)
        with mock.patch.object(R, "remove_shakedown_tree", wrapped):
            R.cmd_shakedown(self.args(), ShakedownOps())
        self.assertEqual(seen, [(True, True)])
        self.assert_pruned()

    def test_a_failed_removal_raises_and_keeps_the_record(self):
        real, rdir = shutil.rmtree, self.rdir().resolve()

        def rmtree(path, *a, **k):
            if pathlib.Path(path).parent == rdir:          # only the tree's own removal
                assert not a and not k, "the tree's rmtree must not swallow errors"
                raise OSError("busy")
            return real(path, *a, **k)
        with mock.patch.object(R.shutil, "rmtree", rmtree):
            with self.assertRaisesRegex(OSError, "busy"):
                R.cmd_shakedown(self.args(), ShakedownOps())
        self.assertIn("exit_code", self.record())
        self.assertTrue((self.rdir() / "work").is_dir())

    def test_main_takes_keep_tree_and_not_keep_sandbox(self):
        base = ["shakedown", "--fixture", PILOT, "--command", "true"]
        with mock.patch.object(R, "Ops", ShakedownOps):
            self.assertEqual(quiet_main(base + ["--replicate-id", "k", "--out",
                                                str(self.tmp / "o"), "--keep-tree"]), 0)
            self.assertEqual(quiet_main(base + ["--replicate-id", "p", "--out",
                                                str(self.tmp / "o")]), 0)
            with self.assertRaises(SystemExit):
                quiet_main(base + ["--replicate-id", "x", "--out", str(self.tmp / "o"),
                                   "--keep-sandbox"])
        self.assertTrue((self.tmp / "o" / "k" / "work").is_dir())
        self.assertEqual(sorted(os.listdir(self.tmp / "o" / "p")),
                         ["gh-calls.jsonl", "shakedown.json"])
        self.assertFalse((self.tmp / "o" / "x").exists())


class Deferred391Tests(ShakedownBase):
    """#384: the gaps #391's review deferred here."""

    def test_file_sha256_past_one_chunk(self):
        f = self.tmp / "big"
        data = os.urandom(R.HASH_CHUNK * 2 + 7)
        f.write_bytes(data)
        self.assertEqual(R.file_sha256(f), hashlib.sha256(data).hexdigest())

    def test_shakedown_refuses_an_existing_replicate_dir(self):
        rdir = self.tmp / "out" / "s1"
        rdir.mkdir(parents=True)
        with self.assertRaisesRegex(R.Refused, "already exists"):
            R.cmd_shakedown(self.args(), ShakedownOps())
        self.assertFalse((rdir / "shakedown.json").exists())

    def test_every_sandbox_runs_in_this_replicate_dir(self):
        ops = ShakedownOps()
        R.cmd_shakedown(self.args(uv_bin=str(fake_uv(self.tmp))), ops)
        rdir = (self.tmp / "out" / "s1").resolve()
        self.assertEqual(len(ops.rdirs), 3)
        self.assertEqual(set(ops.rdirs), {rdir})

    def test_a_command_timeout_keeps_its_output_tail(self):
        R.cmd_shakedown(self.args(), ShakedownOps(timeout={"/bin/sh"}))
        rec = self.record()
        self.assertEqual(rec["timeout_s"], 99)
        self.assertEqual(rec["output_tail"], "partial /bin/sh")

    def test_sandbox_argv_skips_only_a_missing_claude(self):
        argv = R.sandbox_argv(self.tmp, None, self.tmp, 0, 0, links=())
        binds = [argv[i + 1] for i, x in enumerate(argv) if x == "--ro-bind"]
        self.assertIn(R.RESEARCH_DIR, binds)
        self.assertIn(str(self.tmp / "bin"), binds)
        with self.assertRaises(ValueError):
            R.sandbox_argv(self.tmp, None, self.tmp, 0, 0, research_dir=None, links=())


class SandboxTimeoutTailTests(Tmp):
    """#384: `run_sandboxed` keeps a timed-out command's output."""

    def test_timeout_carries_what_was_printed(self):
        class Proc:
            returncode = -9

            def __init__(self, argv, pass_fds=(), **kw):
                os.write(int(argv[argv.index("--info-fd") + 1]), b'{"child-pid": 1}')
                self.block = os.dup(int(argv[argv.index("--block-fd") + 1]))
                self.stdout, self.killed, self.calls = object(), False, 0

            def communicate(self, timeout=None):
                self.calls += 1
                if not self.killed:
                    raise subprocess.TimeoutExpired("bwrap", timeout)
                os.close(self.block)
                return b"tail before the kill", None

            def wait(self, timeout=None):
                return -9

            def kill(self):
                self.killed = True

            def poll(self):
                return -9 if self.killed else None
        with mock.patch.object(R.subprocess, "Popen", Proc):
            with self.assertRaises(subprocess.TimeoutExpired) as cm:
                R.run_sandboxed(self.tmp, None, self.tmp, ["sleep", "9"], {},
                                timeout=1, profile="capture")
        self.assertEqual(cm.exception.output, b"tail before the kill")


    def test_a_signal_that_skips_the_except_kill_is_backstopped(self):
        """signals.5: a signal raising at the entry of run_sandboxed's timeout
        `except`, before its kill, still leaves no sandbox running."""
        state = {}

        class Proc:
            returncode = -9

            def __init__(self, argv, pass_fds=(), **kw):
                os.write(int(argv[argv.index("--info-fd") + 1]), b'{"child-pid": 1}')
                self.block = os.dup(int(argv[argv.index("--block-fd") + 1]))
                state["proc"], self.killed, self.waited = self, False, False

            def communicate(self, timeout=None):
                raise subprocess.TimeoutExpired("bwrap", timeout)

            def wait(self, timeout=None):
                self.waited = True
                if self.block is not None:
                    os.close(self.block)
                    self.block = None
                return -9

            def kill(self):
                self.killed = True

            def poll(self):
                return -9 if self.killed else None
        lines, start = inspect.getsourcelines(R.run_sandboxed)
        at = next(start + i for i, l in enumerate(lines)
                  if "except subprocess.TimeoutExpired" in l) + 3     # the kill's line
        self.assertIn("box.kill()", lines[at - start])
        code, sent = R.run_sandboxed.__code__, []

        def local(frame, event, _arg):
            if event == "line" and frame.f_lineno == at and not sent:
                sent.append(1)
                raise KeyboardInterrupt("a signal at the except's entry")
            return local
        old = sys.gettrace()
        with mock.patch.object(R.subprocess, "Popen", Proc):
            sys.settrace(lambda f, e, a: local if f.f_code is code else None)
            try:
                with self.assertRaises(KeyboardInterrupt):
                    R.run_sandboxed(self.tmp, None, self.tmp, ["sleep", "9"], {},
                                    timeout=1, profile="capture")
            finally:
                sys.settrace(old)
        self.assertTrue(sent)
        self.assertTrue(state["proc"].killed)
        self.assertTrue(state["proc"].waited)


class Round1FixTests(RunBase):
    """#384 code review round 1: the fixes the scope ruling set."""

    def test_harness_children_run_in_a_new_session(self):
        """signals.1: `gh` (Go) clears an inherited mask, so a group signal would
        kill it; a real child of `sh` is in its own session, out of reach."""
        r = R.sh([sys.executable, "-c", "import os; print(os.getsid(0))"])
        self.assertNotEqual(int(r.stdout), os.getsid(0))

    def test_every_feed_call_has_a_timeout_and_a_new_session(self):
        """guard-efficacy.3: the user check and the page read, both."""
        calls = []

        def run(argv, **kw):
            calls.append((kw.get("timeout"), kw.get("start_new_session")))
            if len(calls) == 1:
                return fake_proc(0, "me\n")
            raise subprocess.TimeoutExpired(argv, kw.get("timeout"))
        with mock.patch.object(R.subprocess, "run", run):
            with self.assertRaisesRegex(R.Refused, "exceeded"):
                R.account_events("me")
        self.assertEqual(calls, [(R.NET_TIMEOUT, True), (R.NET_TIMEOUT, True)])

    def test_teardown_runs_before_the_audit_and_the_cost_read(self):
        """host-io.1: a hang in a reader of `home/` loses the audit, not the repos."""
        ops, seen = FakeOps(), []
        real_audit, real_measure = R.write_audit, R.measure

        def audit(*a, **k):
            seen.append(("audit", self.SB in ops.existing))
            return real_audit(*a, **k)

        def measure(*a, **k):
            seen.append(("measure", self.SB in ops.existing))
            return real_measure(*a, **k)
        with mock.patch.object(R, "write_audit", audit), \
                mock.patch.object(R, "measure", measure):
            env = self.run_it(ops)
        self.assertEqual(seen, [("audit", False), ("measure", False)])
        self.assertIn(self.SB, env["repos_deleted"])

    def test_a_hung_audit_has_already_torn_down(self):
        """host-io.1: an audit that never returns (a FIFO in `home/`) is stopped
        here by the test's own exception, after teardown already ran."""
        ops = FakeOps()

        def hang(*_a, **_k):
            self.assertNotIn(self.SB, ops.existing)
            raise SystemExit("stuck")
        with mock.patch.object(R, "write_audit", hang):
            with self.assertRaises(SystemExit):
                R.cmd_run(self.args(), ops)
        env = json.loads((self.tmp / "out" / "r1" / "environment.json").read_text())
        self.assertIn(self.SB, env["repos_deleted"])

    def test_keep_sandbox_puts_every_planned_repo_in_a_bucket(self):
        """signals.6: the plugin repo, deleted at install, is in repos_deleted."""
        env = self.run_it(FakeOps(), keep_sandbox=True)
        self.assertEqual(env["sandbox_kept"], [self.SB])
        self.assertEqual(env["repos_deleted"], [self.PLUG])


class HaltUnitTests(unittest.TestCase):
    """#384 round 1: HaltSignals on its own."""

    def setUp(self):
        guard_signals(self)

    def test_a_raise_in_a_window_entry_leaves_the_mask_blocked(self):
        """signals.3: a signal pending when a window opens is delivered by the
        unblock, before the body; only the handler's own block keeps the raise
        travelling blocked."""
        rec = {}
        h = R.HaltSignals(rec)
        os.kill(os.getpid(), signal.SIGTERM)                # pends: blocked
        with self.assertRaises(KeyboardInterrupt):
            with h.window():
                self.fail("the body ran")
        self.assertEqual(blocked_halts(), ["SIGHUP", "SIGINT", "SIGTERM"])
        self.assertEqual(rec["signal"], "SIGTERM")
        h.close(lambda: None)

    def test_a_raise_in_a_window_body_is_blocked_before_it_leaves_the_handler(self):
        h = R.HaltSignals({})
        seen = []
        with h.window():
            try:
                os.kill(os.getpid(), signal.SIGINT)
            except KeyboardInterrupt:
                seen.append(blocked_halts())                # still inside the body
        self.assertEqual(seen, [["SIGHUP", "SIGINT", "SIGTERM"]])
        h.close(lambda: None)

    def test_a_raise_at_a_window_exit_leaves_nothing_to_reblock_later(self):
        """signals.2: a signal at the first line of the window's exit raises
        there; once close() restores the mask, nothing collected later blocks
        it again (a suspended generator's finally would)."""
        import gc
        before = signal.pthread_sigmask(signal.SIG_BLOCK, [])
        h = R.HaltSignals({})
        code, sent = R._Window.__exit__.__code__, []

        def local(frame, event, _arg):
            if event == "line" and not sent:
                sent.append(1)
                os.kill(os.getpid(), signal.SIGTERM)
            return local
        old = sys.gettrace()
        sys.settrace(lambda f, e, a: local if f.f_code is code else None)
        try:
            with self.assertRaises(KeyboardInterrupt):
                with h.window():
                    pass
        finally:
            sys.settrace(old)
        self.assertTrue(sent)
        h.close(lambda: None)
        gc.collect()
        self.assertEqual(signal.pthread_sigmask(signal.SIG_BLOCK, []), before)


class AcceptanceR1Tests(RunBase):
    """#384 acceptance round 1: guards for the mutation survivors."""

    def test_a_teardown_timeout_on_one_repo_never_strands_the_next(self):
        """teardown-timeout-strands-rest: a `gh` call past NET_TIMEOUT on the
        first repo is recorded, and the second is still deleted."""
        ops, probes = FakeOps(), []

        def on_gh(cmd):
            if cmd[1:3] == ["api", "repos/%s" % self.PLUG]:
                probes.append(1)
                if len(probes) == 2:                        # 1: create_repo; 2: teardown
                    raise subprocess.TimeoutExpired(cmd, R.NET_TIMEOUT)
        ops.on_gh = on_gh
        env = self.run_it(ops)
        self.assertIn(self.SB, env["repos_deleted"])
        self.assertTrue(any(f.startswith(self.PLUG + ":") and "timed out" in f
                            for f in env["repo_delete_failed"]), env["repo_delete_failed"])


class HaltOneShotTests(unittest.TestCase):
    def setUp(self):
        guard_signals(self)

    def test_only_the_first_of_two_pending_signals_raises(self):
        """handler-not-one-shot: two signals pending when a window opens are both
        delivered; the first raises, the second only counts, even though its
        handler runs after the first one's KeyboardInterrupt."""
        rec, raised = {}, []
        h = R.HaltSignals(rec)
        os.kill(os.getpid(), signal.SIGTERM)
        os.kill(os.getpid(), signal.SIGHUP)
        for step in range(2):
            try:
                if step == 0:
                    with h.window():
                        pass
                else:
                    for _ in range(1000):                    # bytecode checks after the raise
                        len([])
            except KeyboardInterrupt as exc:
                raised.append(str(exc))
        self.assertEqual(len(raised), 1, raised)
        self.assertEqual(rec["signal"], raised[0])
        self.assertEqual(rec["signals_after_first"], 1)
        h.close(lambda: None)

    def test_a_first_signal_after_the_last_drain_is_discarded_not_raised(self):
        """close-drop-sigign-before-restore: a first signal landing after the
        last drain (the documented residual) is discarded by SIG_IGN before the
        mask comes back; it must never be delivered to the handler and raise
        out of close."""
        rec = {}
        h = R.HaltSignals(rec)
        real, calls = signal.sigtimedwait, []

        def sigtimedwait(sigs, timeout):
            got = real(sigs, timeout)
            calls.append(got)
            if got is None and len(calls) == 2:              # the second drain is done
                os.kill(os.getpid(), signal.SIGTERM)
            return got
        with mock.patch.object(R.signal, "sigtimedwait", sigtimedwait):
            h.close(lambda: None)                             # must not raise
        self.assertNotIn("signal", rec)


class Round1CaptureTests(CaptureBase):
    def test_refused_ledger_entries_are_charged_and_their_text_bounded(self):
        """host-io.2: symlinks cost the minimum each, and a target's text is cut."""
        led = self.clone / ".loop-ledger" / "fixture"
        for i in range(40):
            (led / ("l%02d" % i)).symlink_to("x" * 1000)
        with mock.patch.object(R, "STOP_TOTAL_CAP", 20 * R.STOP_ENTRY_MIN):
            rec = self.capture()
        links = [e for e in rec["errors"] if "is a symlink" in e]
        self.assertLess(len(links), 40)                      # stopped by the total cap
        self.assertTrue(any("total cap" in e for e in rec["errors"]))
        self.assertTrue(all(len(e) < 400 for e in links), links[:1])

    def test_directories_are_charged(self):
        """copy-dirs-uncharged: a flood of empty directories reaches the total cap."""
        many = self.clone / ".loop-ledger" / "fixture" / "dirs"
        many.mkdir()
        for i in range(20):
            (many / ("d%02d" % i)).mkdir()
        with mock.patch.object(R, "STOP_TOTAL_CAP", 12 * R.STOP_ENTRY_MIN):
            rec = self.capture()
        self.assertTrue(any("dirs/d" in e and "total cap" in e for e in rec["errors"]),
                        rec["errors"])

    def test_a_failed_git_part_keeps_no_bytes(self):
        """host-io.3: a part whose git fails is emptied, as a breaching one is."""
        class Ops(FakeOps):
            def capture_sandboxed(self, rdir, cwd, cmd, env, stdout, stderr, timeout):
                if "status" in cmd:                         # the `status` part fails
                    stdout.write(b"partial output " * 100)
                    return 1, None
                return super().capture_sandboxed(rdir, cwd, cmd, env, stdout, stderr, timeout)
        rec = self.capture(ops=Ops())
        self.assertNotIn("status", rec["files"])
        self.assertTrue(any(e.startswith("status: ") for e in rec["errors"]), rec["errors"])
        self.assertEqual(self.read("status"), b"")

    def test_empty_ledger_files_are_what_trips_the_total_cap(self):
        """guard-efficacy.6: the breach names one of the empty files."""
        many = self.clone / ".loop-ledger" / "fixture" / "many"
        many.mkdir()
        for i in range(20):
            (many / ("e%02d" % i)).write_text("")
        with mock.patch.object(R, "STOP_TOTAL_CAP", 12 * R.STOP_ENTRY_MIN):
            rec = self.capture()
        self.assertTrue(any("many/e" in e and "total cap" in e for e in rec["errors"]),
                        rec["errors"])


class Round1ReadTests(Tmp):
    def setUp(self):
        super().setUp()
        guard_signals(self)

    def test_row_status_open_is_nonblocking_and_identity_checked(self):
        """guard-efficacy.4: the lstat said regular, but a FIFO is there at the
        open: O_NONBLOCK keeps it from blocking and fstat refuses it."""
        d = self.tmp / "q"
        d.mkdir()
        reg = self.tmp / "regular.md"
        reg.write_text("| # | Issue | Status |\n|---|---|---|\n| 1 | #1 x | planning |\n")
        os.mkfifo(d / "queue.md")

        def boom(*_):
            raise AssertionError("row_status blocked")
        old = signal.signal(signal.SIGALRM, boom)
        signal.alarm(5)
        try:
            with mock.patch.object(R, "lstat_walk", return_value=(d / "queue.md", os.lstat(reg))):
                status = R.row_status(self.tmp, "q/queue.md", 1)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old)
        self.assertEqual(status, R.ROW_UNREADABLE)

    def test_row_status_refuses_a_different_regular_file_at_the_open(self):
        """row-drop-fstat-identity: the lstat saw one regular file, a different
        one is there at the open; the (dev, ino) check refuses it."""
        d = self.tmp / "q"
        d.mkdir()
        row = "| # | Issue | Status |\n|---|---|---|\n| 1 | #1 x | planning |\n"
        (d / "queue.md").write_text(row)
        other = self.tmp / "other.md"
        other.write_text(row)
        with mock.patch.object(R, "lstat_walk", return_value=(d / "queue.md", os.lstat(other))):
            self.assertEqual(R.row_status(self.tmp, "q/queue.md", 1), R.ROW_UNREADABLE)
        self.assertEqual(R.row_status(self.tmp, "q/queue.md", 1), "planning")

    def test_a_failed_write_leaves_the_earlier_record(self):
        """guard-efficacy.7: the write goes to a temp file and is renamed."""
        path = self.tmp / "environment.json"
        R.write_json_atomic(path, {"v": 1})
        real = pathlib.Path.write_text

        def partial(p, text, *a, **k):
            real(p, text[:5])
            raise OSError("disk full")
        with mock.patch.object(pathlib.Path, "write_text", partial):
            with self.assertRaises(OSError):
                R.write_json_atomic(path, {"v": 2, "long": "x" * 100})
        self.assertEqual(json.loads(path.read_text()), {"v": 1})


# ------------------------------------------------------------- error results (#389)

# rp2-h1's spend-cap result (re-pilot-2026-11, turn-02.jsonl, CLI 2.1.326), its
# key fields verbatim (the message cut where #389's comment cuts it): `subtype`
# reads `success` on an error result.
SPEND_CAP = {"type": "result", "subtype": "success", "is_error": True, "session_id": "s",
             "terminal_reason": "api_error", "api_error_status": 400,
             "api_error_type": "invalid_request_error",
             "result": "API Error: 400 You have reached your specified API usage limits."}
# Synthetic: no sample of any other API error exists.
OVERLOADED = {"type": "result", "subtype": "success", "is_error": True, "session_id": "s",
              "terminal_reason": "api_error", "api_error_status": 529,
              "api_error_type": "overloaded_error", "result": "API Error: 529 Overloaded"}


def clean(text="Ready to merge #2?"):
    return {"type": "result", "subtype": "success", "is_error": False, "session_id": "s",
            "terminal_reason": "completed", "api_error_status": None, "result": text}


class ReadResultsTests(Tmp):
    def test_every_result_event_is_returned_and_read_stream_keeps_the_last(self):
        p = self.tmp / "t.jsonl"
        write_jsonl(p, [{"type": "system", "subtype": "init", "model": S55}, SPEND_CAP,
                        {"type": "assistant"}, clean()])
        init, results = R.read_results(p)
        self.assertEqual(init["model"], S55)
        self.assertEqual(results, [SPEND_CAP, clean()])
        self.assertEqual(R.read_stream(p), (init, clean()))


class ErrorResultTests(unittest.TestCase):
    def test_the_spend_cap_is_an_api_error_recorded_verbatim(self):
        rec = R.error_result([clean(), SPEND_CAP])
        self.assertEqual(rec, {"kind": "api_error", "result_index": 1, "results_total": 2,
                               "is_error": True, "terminal_reason": "api_error",
                               "api_error_status": 400, "api_error_type": "invalid_request_error",
                               "result": SPEND_CAP["result"]})

    def test_another_api_error(self):
        rec = R.error_result([OVERLOADED])
        self.assertEqual((rec["kind"], rec["api_error_status"], rec["api_error_type"]),
                         ("api_error", 529, "overloaded_error"))

    def test_either_half_of_the_api_error_condition_is_enough(self):
        reason_only = dict(SPEND_CAP, api_error_status=None)
        status_only = dict(SPEND_CAP, terminal_reason="other")
        self.assertEqual(R.error_result([reason_only])["kind"], "api_error")
        self.assertEqual(R.error_result([status_only])["kind"], "api_error")

    def test_an_error_with_neither_is_unclassified(self):
        ev = dict(SPEND_CAP, terminal_reason="other", api_error_status=None)
        self.assertEqual(R.error_result([ev])["kind"], "error_unclassified")

    def test_an_unreadable_is_error_halts_and_records_the_raw_value(self):
        absent = {k: v for k, v in clean().items() if k != "is_error"}
        rec = R.error_result([absent])
        self.assertEqual((rec["kind"], rec["is_error"]), ("error_field_unreadable", "absent"))
        for raw in ("yes", "false", 0, None):
            rec = R.error_result([dict(clean(), is_error=raw)])
            self.assertEqual((rec["kind"], rec["is_error"]), ("error_field_unreadable", raw), raw)

    def test_clean_results_are_not_errors(self):
        self.assertIsNone(R.error_result([clean(), clean("done")]))

    def test_an_earlier_error_counts_even_when_the_last_result_is_clean(self):
        rec = R.error_result([clean(), SPEND_CAP, clean()])
        self.assertEqual((rec["kind"], rec["result_index"], rec["results_total"]),
                         ("api_error", 1, 3))

    def test_the_result_text_is_capped(self):
        rec = R.error_result([dict(SPEND_CAP, result="x" * 2000)])
        self.assertEqual(rec["result"], "x" * R.ERROR_TEXT_CAP)

    def test_a_missing_result_is_null_and_any_other_value_a_capped_string(self):
        absent = {k: v for k, v in SPEND_CAP.items() if k != "result"}
        self.assertIsNone(R.error_result([absent])["result"])
        self.assertIsNone(R.error_result([dict(SPEND_CAP, result=None)])["result"])
        rec = R.error_result([dict(SPEND_CAP, result={"msg": "y" * 2000})])
        self.assertEqual(rec["result"], json.dumps({"msg": "y" * 2000})[:R.ERROR_TEXT_CAP])
        self.assertEqual(R.error_result([dict(SPEND_CAP, result=[1, 2])])["result"], "[1, 2]")

    def test_the_first_of_two_errors_is_the_one_recorded(self):
        rec = R.error_result([SPEND_CAP, dict(OVERLOADED, terminal_reason="other",
                                                  api_error_status=None)])
        self.assertEqual((rec["kind"], rec["result_index"], rec["api_error_status"]),
                         ("api_error", 0, 400))


class DriveOutcomeTests(RunBase):
    """#389: every way `_drive` finishes writes `outcome` and `outcome_kind`
    together, an error result or a failed turn halts whatever the row's status,
    and a drive cut short by a signal leaves both absent."""

    def drive(self, **kw):
        status = kw.pop("status", "in-acceptance")
        exc = kw.pop("exc", None)
        return self.run_it(FakeOps(status=status, **kw), exc)

    def test_the_spend_cap_at_in_acceptance_halts_instead_of_ending_as_the_final_stop(self):
        env = self.drive(results=[SPEND_CAP])
        self.assertEqual(env["outcome_kind"], "api_error")
        self.assertFalse(env["unattended"])
        self.assertIn("ended on an error result (api_error)", env["outcome"])
        self.assertEqual(env["error_result"], R.error_result([SPEND_CAP]))
        self.assertNotIn("error_result", env["turns"][0])

    def test_rp2_h1s_shape_an_error_result_and_exit_1_is_an_api_error(self):
        """The spend-cap turn also exited 1, so the error check must run before
        the exit-code check, or the record would say only `nonzero_exit`."""
        env = self.drive(results=[SPEND_CAP], rc=1)
        self.assertEqual(env["outcome_kind"], "api_error")
        self.assertEqual(env["error_result"]["kind"], "api_error")

    def test_the_last_of_several_clean_results_is_the_one_classified(self):
        env = self.drive(status="planning",
                         results=[clean("Approve the plan?"), clean("Ready to merge #2?")])
        self.assertEqual(env["outcome_kind"], "stop")
        self.assertIn("does not match", env["outcome"])

    def test_an_earlier_clean_result_is_not_the_one_classified(self):
        env = self.drive(status="planning",
                         results=[clean("Ready to merge #2?"), clean("Approve the plan?")])
        self.assertEqual(env["outcome_kind"], "max_turns")

    def test_an_api_error_at_planning_sends_no_reply(self):
        """The text matches the planning stop, so without the error check the
        harness would answer it, turn after turn, to max_turns."""
        ev = dict(OVERLOADED, result="Approve the plan?")
        env = self.drive(status="planning", results=[ev])
        self.assertEqual(env["invocations"], 1)
        self.assertEqual(env["outcome_kind"], "api_error")

    def test_an_earlier_error_halts_even_when_the_last_result_is_clean(self):
        env = self.drive(results=[SPEND_CAP, clean()])
        self.assertEqual(env["outcome_kind"], "api_error")
        self.assertFalse(env["unattended"])
        self.assertEqual(env["error_result"]["result_index"], 0)

    def test_a_non_zero_exit_halts_even_on_a_clean_result(self):
        env = self.drive(rc=1)
        self.assertEqual(env["outcome_kind"], "nonzero_exit")
        self.assertFalse(env["unattended"])
        self.assertEqual(env["turns"][0]["returncode"], 1)
        self.assertNotIn("error_result", env)

    def test_an_unreadable_is_error_halts(self):
        env = self.drive(results=[{k: v for k, v in clean().items() if k != "is_error"}])
        self.assertEqual(env["outcome_kind"], "error_field_unreadable")
        self.assertFalse(env["unattended"])

    def test_a_review_halt_is_a_stop_with_no_error_record(self):
        env = self.drive(status="in-review")
        self.assertEqual(env["outcome_kind"], "stop")
        self.assertEqual(env["turns"][-1]["status"], "in-review")
        self.assertNotIn("error_result", env)

    def test_a_turn_timeout(self):
        env = self.drive(turn="timeout")
        self.assertEqual(env["outcome_kind"], "turn_timeout")
        self.assertEqual(env["outcome"], "turn 1 exceeded 60s")
        self.assertNotIn("error_result", env)

    def test_no_result_event(self):
        env = self.drive(results=[])
        self.assertEqual((env["outcome_kind"], env["outcome"]),
                         ("no_result", "turn 1 produced no result event"))

    def test_max_turns(self):
        env = self.drive(status="planning", results=[clean("Approve the plan?")])
        self.assertEqual(env["outcome_kind"], "max_turns")
        self.assertEqual(env["invocations"], 6)

    def test_the_final_stop(self):
        env = self.drive()
        self.assertEqual((env["outcome_kind"], env["outcome"], env["unattended"]),
                         ("final", "done", True))
        self.assertNotIn("error_result", env)

    def test_a_signal_mid_drive_leaves_both_absent(self):
        env = self.drive(turn="SIGTERM", exc=KeyboardInterrupt)
        self.assertNotIn("outcome", env)
        self.assertNotIn("outcome_kind", env)


# ----------------------------------------------------------------- #412: recommended replies

UNIT = os.path.join(os.path.dirname(os.path.dirname(HERE)), R.STOP_RECORD_UNIT)
CEILING_ROW = ("| `round-ceiling` | Gates, the round ceiling. | `answer`: revert, split, narrow, "
               "ship the clean part, abandon, or direct another round | `none` |")


def unit_text(with_ceiling=False):
    """The in-tree unit (R1's control arm), or it with CEILING_ROW: an abridged
    stand-in for the treatment's extra row (its Where cell is shortened; its kind,
    options and recommended cells are the treatment's)."""
    text = pathlib.Path(UNIT).read_text()
    if with_ceiling:
        anchor = next(l for l in text.splitlines() if l.startswith("| `review-cap` |"))
        text = text.replace(anchor, anchor + "\n" + CEILING_ROW)
    return text


KINDS = R.stop_kinds(unit_text(with_ceiling=True))


def record(kind, recommended=None, issue=1, status="in-acceptance", run="fixture",
           cr=1, av=1, **over):
    """A readable record of `kind` built from the table: its options with their
    quoted replies, and its row's recommended id unless `recommended` is given."""
    row = KINDS[kind]
    rec = {"v": 1, "kind": kind, "run": run, "issue": issue, "status": status,
           "options": [{"id": i, "reply": r} for i, r in row["options"]],
           "recommended": row["recommends"] if recommended is None else recommended,
           "rounds": {"code-review": cr, "ac-verify": av}, "at": "2026-12-05T00:00:00-08:00"}
    if kind == "init-backlog":
        rec.update(run=None, issue=None, status=None, rounds={"code-review": None, "ac-verify": None})
    rec.update(over)
    return rec


def judge(rec, live="in-acceptance", merge=True):
    reason = R.check_record(rec, KINDS, "fixture", lambda: live)
    return R.decide(rec, reason, merge=merge, live=live)


class StopContractTests(unittest.TestCase):
    """#412 step 2: the contract is the unit's kind table, parsed strictly."""

    def test_the_in_tree_unit_parses_and_agrees_with_answerable(self):
        kinds = R.stop_kinds(unit_text())
        R.check_contract(kinds)
        self.assertIn(R.FINAL_KIND, kinds)
        self.assertNotIn(R.CEILING_KIND, kinds)          # the control arm has no ceiling
        for kind, (oid, reply) in R.ANSWERABLE.items():
            self.assertEqual(kinds[kind]["recommends"], oid)
            self.assertIn((oid, reply), kinds[kind]["options"])
        self.assertTrue(R.ROUTINE_KINDS <= set(kinds))

    def test_the_treatment_row_parses_as_a_halting_kind(self):
        self.assertEqual(KINDS[R.CEILING_KIND], {"options": [("answer", None)], "recommends": "none"})

    def test_what_the_parse_refuses(self):
        text = unit_text()
        head = R.KIND_TABLE_HEADER
        row = next(l for l in text.splitlines() if l.startswith("| `plan-gate` |"))
        cases = {
            "2 kind-table headers": text + "\n" + head + "\n|---|---|---|---|\n",
            "0 kind-table headers": text.replace(head, "| Kind | Where |"),
            "no separator row": text.replace(head + "\n", head + "\nx\n"),
            "a kind row has 2 cells": text.replace(row, row + "\n| `x` | y |"),
            # the option that is NOT recommended, so the recommends check cannot catch it
            "unreadable option": text.replace(row, row.replace("`redirect`", "redirect")),
            "repeats an option id": text.replace(row, row.replace("`redirect`: what", "`approve`: what")),
            "not one of its options": text.replace(row, row.replace("`approve` only", "`merge` only")),
            "appears twice": text.replace(row, row + "\n" + row),
            "unreadable kind cell": text.replace(row, row.replace("`plan-gate`", "plan-gate")),
        }
        for reason, bad in cases.items():
            with self.subTest(reason):
                self.assertNotEqual(bad, text)
                with self.assertRaisesRegex(R.Refused, re.escape(reason)):
                    R.stop_kinds(bad)

    def test_a_unit_that_answers_differently_refuses_the_run(self):
        text = unit_text()
        row = next(l for l in text.splitlines() if l.startswith("| `merge-gate` |"))
        for bad in (text.replace(row, ""),
                    text.replace(row, row.replace('`merge`: "merge"', '`merge`: "merge it"')),
                    text.replace(row, row[:row.rindex("| `merge` |")] + "| `none` |")):
            with self.assertRaises(R.Refused):
                R.check_contract(R.stop_kinds(bad))
        final = next(l for l in text.splitlines() if l.startswith("| `iteration-end` |"))
        with self.assertRaisesRegex(R.Refused, "final kind"):
            R.check_contract(R.stop_kinds(text.replace(final, "")))


class StopRecordBindingTests(Tmp):
    """#444's ruling: refuse a fixture whose STOP_RECORD is not `on`."""

    def config(self, rows):
        repo = self.tmp / ("repo%d" % len(list(self.tmp.iterdir())))
        (repo / ".claude").mkdir(parents=True)
        (repo / ".claude" / "loop.config.md").write_text(
            "| Parameter | Value | Notes |\n|---|---|---|\n" + "".join(r + "\n" for r in rows))
        return repo

    def test_every_fixture_binds_it_on(self):
        for name in os.listdir(os.path.join(HERE, "replicate-fixtures")):
            with self.subTest(name):
                self.assertEqual(R.stop_record_binding(
                    os.path.join(HERE, "replicate-fixtures", name, "repo")), "on")

    def test_accepted_and_refused_values(self):
        for value in ("`on`", "on", " `on` ", "`` on ``"):
            self.assertEqual(R.stop_record_binding(self.config(["| `STOP_RECORD` | %s | n |" % value])),
                             "on")
        for rows in (["| `STOP_RECORD` | `off` | n |"], ["| `STOP_RECORD` | `—` | n |"],
                     ["| `STOP_RECORD` | `On` | n |"], ["| `STOP_RECORD` | `on, mostly` | n |"],
                     [], ["| `STOP_RECORD` | `on` | n |"] * 2):
            with self.subTest(rows):
                with self.assertRaises(R.Refused):
                    R.stop_record_binding(self.config(rows))
        with self.assertRaisesRegex(R.Refused, "cannot read"):
            R.stop_record_binding(self.tmp / "absent")


class DecideTests(unittest.TestCase):
    """#412 AC2-AC4 and AC7: a synthetic record for every kind, and the unknown
    records below, each asserted by the reason its own check gives."""

    STATUS = {"plan-gate": "planning", "design-question": "in-review",
              "iteration-end": "done"}

    def test_every_kind(self):
        replies = {k: v[1] for k, v in R.ANSWERABLE.items()}
        for kind in KINDS:
            with self.subTest(kind):
                st = self.STATUS.get(kind, "in-acceptance")
                got = judge(record(kind, status=st), live=st)
                if kind in replies:
                    self.assertEqual(got, ("reply", replies[kind]))
                elif kind == "iteration-end":
                    self.assertEqual(got, ("done", None))
                elif kind == "round-ceiling":
                    self.assertEqual(got[:2], ("halt", "round_ceiling"))
                elif kind == "unclassified":
                    self.assertEqual(got[:2], ("halt", "stop_unknown"))
                else:
                    self.assertEqual(got[:2], ("halt", "stop"), got)

    def test_none_recommended_halts_at_an_answerable_kind(self):
        for kind in R.ANSWERABLE:
            with self.subTest(kind):
                st = self.STATUS.get(kind, "in-acceptance")
                self.assertEqual(judge(record(kind, recommended="none", status=st), st)[:2],
                                 ("halt", "stop"))

    def test_unknown_records(self):
        """(name, record, the reason its own check gives): a case that passed on
        some earlier check would give a different reason."""
        ok = record("merge-gate")
        ib = record("init-backlog")
        cases = [
            ("missing key", {k: v for k, v in ok.items() if k != "issue"}, "record lacks issue"),
            ("v 2", dict(ok, v=2), "record v is 2"),
            ("v true", dict(ok, v=True), "record v is True"),
            ("unknown kind", dict(ok, kind="merge-gate-2"), "unknown kind"),
            ("unhashable kind", dict(ok, kind=["merge-gate"]), "unknown kind"),
            ("unclassified", record("unclassified"), "kind unclassified"),
            ("options differ", dict(ok, options=ok["options"][:2]), "differ from the merge-gate row"),
            ("options reordered", dict(ok, options=ok["options"][::-1]), "differ from"),
            ("options malformed", dict(ok, options=["merge"]), "not a list of {id, reply}"),
            ("recommends a non-recommendable id", dict(ok, recommended="hold"),
             "is not what the merge-gate row can recommend"),
            ("recommends an absent id", dict(ok, recommended="ship"), "can recommend"),
            ("recommended not a string", dict(ok, recommended=None), "recommended is not a string"),
            ("a different reply", dict(ok, options=[{"id": "merge", "reply": "merge now"}]
                                       + ok["options"][1:]), "is not the unit's"),
            ("rounds missing a key", dict(ok, rounds={"code-review": 1}), "rounds is not"),
            ("rounds a bool", dict(ok, rounds={"code-review": True, "ac-verify": 1}), "rounds is not"),
            ("rounds negative", dict(ok, rounds={"code-review": -1, "ac-verify": 1}), "rounds is not"),
            ("run not a string", dict(ok, run=1), "neither a string nor null"),
            ("status not a string", dict(ok, status=1), "neither a string nor null"),
            ("issue 2", dict(ok, issue=2), "is not the fixture's #1"),
            ("issue true", dict(ok, issue=True), "is not the fixture's #1"),
            ("another run", dict(ok, run="other"), "is not the fixture's 'fixture'"),
            ("issue without run", dict(ok, run=None), "an issue with no run"),
            ("status disagrees", dict(ok, status="in-review"), "disagrees with queue.md"),
            ("status padded", dict(ok, status=" in-acceptance"), "disagrees with queue.md"),
            ("init-backlog with a status", dict(ib, status="planning"), "a status with no issue"),
            ("init-backlog naming a run", dict(ib, run="fixture"), "an init-backlog record"),
            ("init-backlog naming an issue", dict(ib, run="fixture", issue=1, status="in-acceptance",
                                                  rounds={"code-review": 1, "ac-verify": 1}),
             "an init-backlog record"),
            ("init-backlog naming a round", dict(ib, rounds={"code-review": 0, "ac-verify": None}),
             "an init-backlog record"),
        ]
        for kind in sorted(set(R.ANSWERABLE) - {"init-backlog"} | {R.FINAL_KIND}):
            cases.append(("%s with no issue" % kind,
                          record(kind, issue=None, status=None), "a %s record with no issue" % kind))
        for name, rec, reason in cases:
            with self.subTest(name):
                got = judge(rec)
                self.assertEqual(got[:2], ("halt", "stop_unknown"))
                self.assertIn(reason, got[2])

    def test_an_unreadable_or_absent_queue_row_is_unknown(self):
        for live in (None, R.ROW_UNREADABLE):
            got = judge(record("merge-gate"), live)
            self.assertEqual(got[:2], ("halt", "stop_unknown"))
            self.assertIn("queue.md row for #1 unreadable", got[2])

    def test_a_null_count_on_an_issue_record_is_unknown(self):
        self.assertEqual(judge(record("merge-gate", cr=None)),
                         ("halt", "stop_unknown", "a null round count on an issue record"))

    def test_the_ceiling(self):
        """AC4, at stops: a readable issue record whose total exceeds its limit
        (six at merge-gate, five elsewhere, answerable or not) sends nothing and
        ends round_ceiling."""
        self.assertEqual(judge(record("design-question", status="in-review", cr=3, av=2),
                               "in-review")[0], "reply")
        self.assertEqual(judge(record("design-question", status="in-review", cr=4, av=2),
                               "in-review")[:2], ("halt", "round_ceiling"))
        self.assertEqual(judge(record("merge-gate", cr=4, av=2)), ("reply", "merge"))
        self.assertEqual(judge(record("merge-gate", cr=5, av=2))[:2], ("halt", "round_ceiling"))
        self.assertEqual(judge(record("review-cap", cr=4, av=2))[:2], ("halt", "round_ceiling"))

    def test_the_engines_ceiling_is_the_same_event_even_with_null_counts(self):
        """The treatment writes null counts exactly when its total is unknown."""
        for cr, av in ((4, 2), (None, None)):
            self.assertEqual(judge(record("round-ceiling", cr=cr, av=av))[:2],
                             ("halt", "round_ceiling"))

    def test_iteration_end_is_final_only_at_done_and_ignores_the_ceiling(self):
        self.assertEqual(judge(record("iteration-end", status="done", cr=5, av=3), "done"),
                         ("done", None))
        self.assertEqual(judge(record("iteration-end", status="blocked"), "blocked")[:2],
                         ("halt", "stop"))


class NoMergeDecideTests(unittest.TestCase):
    """#463, option (a): under `recommended-no-merge` (`merge=False`) nothing at
    `in-acceptance` is answered, whatever its kind; the routine merge gate there
    recommending `merge` is the endpoint; the ceiling still runs first."""

    def nm(self, rec, live=None):
        return judge(rec, rec["status"] if live is None else live, merge=False)

    def test_the_routine_merge_gate_is_the_endpoint_and_sends_nothing(self):
        self.assertEqual(self.nm(record("merge-gate")), ("endpoint", None))
        self.assertEqual(judge(record("merge-gate")), ("reply", "merge"))   # merge=True

    def test_nothing_at_in_acceptance_is_answered_whatever_its_kind(self):
        """Keyed on the status, not the kind: an answerable kind that would be
        answered under `recommended` at in-acceptance sends nothing here."""
        for kind in sorted(set(R.ANSWERABLE) - {"init-backlog", "merge-gate"}):
            with self.subTest(kind):
                rec = record(kind, status="in-acceptance")
                self.assertEqual(judge(rec)[0], "reply")                  # merge=True
                got = self.nm(rec)
                self.assertEqual(got[:2], ("halt", "stop"))
                self.assertIn("never answers", got[2])

    def test_a_merge_gate_recommending_none_halts(self):
        self.assertEqual(self.nm(record("merge-gate", recommended="none"))[:2], ("halt", "stop"))

    def test_a_merge_gate_not_at_in_acceptance_is_not_the_endpoint(self):
        for st in ("in-review", "implementing"):
            with self.subTest(st):
                got = self.nm(record("merge-gate", status=st))
                self.assertEqual(got[:2], ("halt", "stop"))
                self.assertIn("not in-acceptance", got[2])

    def test_the_ceiling_and_a_null_count_come_first(self):
        self.assertEqual(self.nm(record("merge-gate", cr=4, av=2)), ("endpoint", None))
        self.assertEqual(self.nm(record("merge-gate", cr=5, av=2))[:2], ("halt", "round_ceiling"))
        self.assertEqual(self.nm(record("merge-gate", cr=None))[:2], ("halt", "stop_unknown"))
        self.assertEqual(self.nm(record("round-ceiling"))[:2], ("halt", "round_ceiling"))

    def test_iteration_end_at_done_is_never_the_final(self):
        got = self.nm(record("iteration-end", status="done"))
        self.assertEqual(got[:2], ("halt", "stop"))
        self.assertIn("never sends merge", got[2])

    def test_the_other_answerable_kinds_still_reply_outside_in_acceptance(self):
        self.assertEqual(self.nm(record("init-backlog")),
                         ("reply", R.ANSWERABLE["init-backlog"][1]), )
        self.assertEqual(self.nm(record("plan-gate", status="planning")), ("reply", "approve"))
        self.assertEqual(self.nm(record("design-question", status="in-review")),
                         ("reply", R.ANSWERABLE["design-question"][1]))

    def test_an_issue_null_record_is_held_by_the_live_row(self):
        """check_record never reads the live row for an issue-null record, so the
        live status passed to decide is what holds it at the endpoint."""
        ib = record("init-backlog")
        self.assertEqual(judge(ib, live="in-acceptance")[0], "reply")          # merge=True
        for live in ("in-acceptance", "In-Acceptance", R.ROW_UNREADABLE):
            with self.subTest(live):
                got = self.nm(ib, live=live)
                self.assertEqual(got[:2], ("halt", "stop"))
                self.assertIn("never answers", got[2])
        self.assertEqual(self.nm(ib, live=None)[0], "reply")                  # no queue yet

    def test_the_record_status_alone_holds_a_stop_at_the_endpoint(self):
        """decide's own contract, called directly: a readable record at
        in-acceptance is never answered even when the live status passed is not
        at the endpoint (check_record forbids that state on the drive's path, so
        judge() cannot reach it)."""
        for kind, st in (("design-question", "in-acceptance"), ("plan-gate", "In-Acceptance")):
            for live in (None, "in-review"):
                with self.subTest(kind=kind, live=live):
                    rec = record(kind, status=st)
                    self.assertEqual(R.decide(rec, None, merge=True, live=live)[0], "reply")
                    got = R.decide(rec, None, merge=False, live=live)
                    self.assertEqual(got[:2], ("halt", "stop"))
                    self.assertIn("never answers", got[2])

    def test_the_endpoint_status_is_compared_case_folded(self):
        rec = record("design-question", status="In-Acceptance")
        got = self.nm(rec, live="In-Acceptance")
        self.assertEqual(got[:2], ("halt", "stop"))

    def test_unknown_records_are_unknown_under_either_policy(self):
        got = self.nm(dict(record("merge-gate"), v=2))
        self.assertEqual(got[:2], ("halt", "stop_unknown"))


class StopLogTests(Tmp):
    """#412 step 4: a record is the one line appended since the last read, and
    provably the file's last line; anything else is unknown."""

    def log(self, initial=None):
        self.clone = self.tmp / "clone"
        self.clone.mkdir(exist_ok=True)
        self.path = self.clone / ".loop-ledger" / "stops.jsonl"
        if initial is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_bytes(initial)
        return R.StopLog(self.clone, ".loop-ledger/stops.jsonl")

    def append(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "ab") as f:
            f.write(data)

    def test_an_absent_file_counts_as_empty_and_each_line_is_read_once(self):
        log = self.log()
        self.append(b'{"a": 1}\n')
        self.assertEqual(log.next_record()[::2], ({"a": 1}, None))
        self.assertEqual(log.next_record()[2], "no new stop record")
        self.append(b'{"b": 2}')                     # no trailing newline: still one line
        self.assertEqual(log.next_record()[::2], ({"b": 2}, None))
        self.append(b'{"c": 3}\n')                   # but the file's last line is now {b}{c}
        self.assertEqual(log.next_record()[2],
                         "stops.jsonl: the previous last line has no newline")

    def test_unknowns(self):
        cases = {
            "no new line": (b'{"a": 1}\n', b"", "no new stop record"),
            "two new lines": (b"", b'{"a": 1}\n{"b": 2}\n', "not exactly one new non-empty line"),
            "an empty line": (b"", b"\n", "not exactly one new non-empty line"),
            "malformed": (b"", b'{"a": \n', "record does not parse"),
            "a duplicate key": (b"", b'{"a": 1, "a": 2}\n', "duplicate key"),
            "not an object": (b"", b"[1]\n", "record is not a JSON object"),
            "after a line with no newline": (b'{"a": 1}', b'{"b": 2}\n',
                                             "the previous last line has no newline"),
        }
        for name, (initial, appended, want) in cases.items():
            with self.subTest(name):
                shutil.rmtree(self.tmp / "clone", ignore_errors=True)
                log = self.log(initial)
                self.append(appended)
                rec, _raw, reason = log.next_record()
                self.assertIsNone(rec)
                self.assertIn(want, reason)

    def test_a_shrunk_or_rewritten_file_is_unknown(self):
        """The rewritten cases each end in one valid new line, so only the prefix
        check can refuse them."""
        old = b'{"a": 1}\n{"c": 3}\n'
        for new, want in ((b'{"a": 1}\n', "stops.jsonl got shorter"),
                          (b'{"x": 1}\n{"c": 3}\n{"b": 2}\n', "stops.jsonl: earlier lines changed"),
                          (b'{"a": 2}\n{"c": 3}\n{"b": 2}\n', "stops.jsonl: earlier lines changed")):
            with self.subTest(new):
                shutil.rmtree(self.tmp / "clone", ignore_errors=True)
                log = self.log(old)
                self.path.write_bytes(new)
                self.assertEqual(log.next_record(), (None, None, want))

    def test_a_linked_file_is_unreadable(self):
        log = self.log()
        (self.tmp / "elsewhere").write_bytes(b'{"a": 1}\n')
        self.path.parent.mkdir(parents=True)
        os.symlink(self.tmp / "elsewhere", self.path)
        self.assertEqual(log.next_record()[2], "stops.jsonl unreadable")


class RecommendedOps(FakeOps):
    """Each `claude -p` turn takes the next (status, record) from `script`: it
    leaves the queue row at `status` and appends `record` to stops.jsonl (a dict
    is written as JSON, bytes as-is, None writes nothing). `merged` is what the
    sandbox's merged-PR list returns, and only to the one call that asks the
    sandbox for its merged PRs with the harness environment; `pr_list` is "ok",
    or "fail", "badjson", "timeout" or "oserror" for that call."""

    SB = "frederick-douglas-pearce-loop-sandbox/pilot-r1"

    def __init__(self, script, merged=(2,), pr_list="ok", **kw):
        super().__init__(**kw)
        self.script, self.merged, self.prompts, self.turn_calls = list(script), merged, [], []
        self.pr_list, self.pr_calls = pr_list, []

    def sh(self, cmd, env=None, cwd=None, check=True, timeout=None):
        if cmd[0] == R.REAL_GH and list(cmd[1:3]) == ["pr", "list"]:
            self.calls.append((self.now(), list(cmd)))
            self.pr_calls.append((list(cmd), env, timeout))
            if list(cmd) != [R.REAL_GH, "pr", "list", "-R", self.SB, "--state", "merged",
                             "--json", "number", "--limit", "20"] or env != self.harness_env(None):
                return fake_proc(0, "[]")
            if self.pr_list == "timeout":
                raise subprocess.TimeoutExpired(cmd, timeout)
            if self.pr_list == "oserror":
                raise OSError("no gh")
            if self.pr_list == "fail":
                return fake_proc(1, err="HTTP 502")
            if self.pr_list == "badjson":
                return fake_proc(0, "not json")
            return fake_proc(0, json.dumps([{"number": n} for n in self.merged]))
        return super().sh(cmd, env, cwd, check, timeout)

    def sandboxed(self, rdir, claude_real, cwd, cmd, env, stdout=None, timeout=None):
        if "-p" in cmd:
            self.prompts.append(cmd[cmd.index("-p") + 1])
            self.turn_calls.append((list(cmd), dict(env)))
            self.status, rec = self.script.pop(0) if self.script else ("in-review", None)
            rc = super().sandboxed(rdir, claude_real, cwd, cmd, env, stdout, timeout)
            if rec is not None:
                path = pathlib.Path(cwd) / ".loop-ledger" / R.STOPS_FILE
                with open(path, "ab") as f:
                    f.write(rec if isinstance(rec, bytes) else (json.dumps(rec) + "\n").encode())
            return rc
        return super().sandboxed(rdir, claude_real, cwd, cmd, env, stdout, timeout)


HAPPY = [(None, record("init-backlog")),
         ("planning", record("plan-gate", status="planning", cr=0, av=0)),
         ("in-acceptance", record("merge-gate")),
         ("done", record("iteration-end", status="done"))]


class StopRecordRunBase(RunBase):
    """A pinned plugin commit carrying the in-tree stop-record unit, for runs
    under a stop-record policy (#412, #463)."""

    POLICY = "recommended"

    def setUp(self):
        super().setUp()
        src = self.tmp / "plugin-src-412"
        pj = src / "plugins" / "dev-loop" / ".claude-plugin" / "plugin.json"
        pj.parent.mkdir(parents=True)
        pj.write_text(json.dumps({"name": "dev-loop", "version": "0.6.0"}) + "\n")
        unit = src / R.STOP_RECORD_UNIT
        unit.parent.mkdir(parents=True)
        unit.write_text(unit_text())
        R.build_base(src, self.tmp / "pin-412")
        self.src412 = str(self.tmp / "pin-412")
        self.pin412 = R.git_out(self.src412, "rev-parse", "HEAD")

    def go(self, ops, exc=None, **kw):
        kw.setdefault("reply_policy", self.POLICY)
        kw.setdefault("plugin_src", self.src412)
        kw.setdefault("plugin_commit", self.pin412)
        return self.run_it(ops, exc, **kw)


class SharedPluginStepsTests(StopRecordRunBase):
    """#476: `run` records, for a pin and `--version-dir`, exactly the values
    `redaction_list_check.derive_all` derives for them."""

    def test_run_records_what_the_check_derives(self):
        import redaction_list_check as C
        env = self.go(RecommendedOps(HAPPY), version_dir="0.6.98")
        row = C.derive_all(R, self.src412, [(self.pin412, "0.6.98")])[0]
        self.assertEqual(env["marketplace_commit"], row["marketplace_commit"])
        self.assertEqual(env["stop_record_unit"]["sha256"], row["stop_record_unit_sha256"])
        self.assertEqual((env["version_dir"], row["version_dir"]), ("0.6.98", "0.6.98"))

    def test_run_archives_through_extract_plugin(self):
        """With the pin repo's own `core.autocrlf` set, only `extract_plugin`'s
        overrides give the check's values, so `run` must archive through it."""
        import redaction_list_check as C
        git(self.src412, "config", "core.autocrlf", "true")
        env = self.go(RecommendedOps(HAPPY), version_dir="0.6.98")
        row = C.derive_all(R, self.src412, [(self.pin412, "0.6.98")])[0]
        self.assertEqual(env["marketplace_commit"], row["marketplace_commit"])
        self.assertEqual(env["stop_record_unit"]["sha256"], row["stop_record_unit_sha256"])


class RecommendedDriveTests(StopRecordRunBase):
    """#412 through `cmd_run`: the policy end to end, offline."""

    def test_the_whole_path_merges_and_ends_final(self):
        ops = RecommendedOps(HAPPY)
        env = self.go(ops)
        self.assertEqual((env["outcome_kind"], env["outcome"], env["unattended"]),
                         ("final", "done", True))
        self.assertEqual(ops.prompts, ["/dev-loop:dev-loop 1", R.ANSWERABLE["init-backlog"][1],
                                       "approve", "merge"])
        self.assertEqual(env["stops_read"], {"total": 4, "non_routine": 0})
        self.assertEqual([s["reply"] for s in env["stops"]],
                         [R.ANSWERABLE["init-backlog"][1], "approve", "merge", None])
        self.assertEqual([s["record"]["kind"] for s in env["stops"]],
                         ["init-backlog", "plan-gate", "merge-gate", "iteration-end"])
        self.assertEqual(env["sandbox_merged_prs"], [2])
        self.assertEqual(ops.pr_calls[0][2], R.NET_TIMEOUT)
        self.assertEqual((env["reply_policy"], env["gate_latency"]), ("recommended", "0 (recommended)"))
        self.assertEqual(env["stop_record_unit"]["kinds"], sorted(R.stop_kinds(unit_text())))

    def test_a_done_final_with_no_merged_pr_is_unconfirmed(self):
        for merged in ((), (2, 3)):
            with self.subTest(merged):
                shutil.rmtree(self.tmp / "out", ignore_errors=True)
                env = self.go(RecommendedOps(HAPPY, merged=merged))
                self.assertEqual(env["outcome_kind"], "final_unconfirmed")
                self.assertFalse(env["unattended"])
                self.assertEqual(env["sandbox_merged_prs"], list(merged))

    def test_a_failed_merged_pr_read_is_unconfirmed_and_recorded(self):
        for mode in ("fail", "badjson", "timeout", "oserror"):
            with self.subTest(mode):
                shutil.rmtree(self.tmp / "out", ignore_errors=True)
                env = self.go(RecommendedOps(HAPPY, pr_list=mode))
                self.assertEqual(env["outcome_kind"], "final_unconfirmed")
                self.assertIn("error", env["sandbox_merged_prs"])

    def test_a_record_that_disagrees_with_queue_md_halts_in_the_drive(self):
        """check_record is wired in with the live queue row, not the record's own."""
        env = self.go(RecommendedOps([HAPPY[0], ("planning", record("merge-gate"))]))
        self.assertEqual(env["outcome_kind"], "stop_unknown")
        self.assertTrue(env["stops"][-1]["reader"].startswith("status"), env["stops"][-1])
        self.assertEqual(env["stops_read"], {"total": 2, "non_routine": 1})

    def test_the_contract_comes_from_the_pinned_commit_not_the_source_tree(self):
        """Commit A is the control unit; HEAD and the working tree carry the
        treatment's extra row. A run pinned to A reads A's unit."""
        a_text = unit_text()
        unit = pathlib.Path(self.src412) / R.STOP_RECORD_UNIT
        unit.write_text(unit_text(with_ceiling=True))
        git(self.src412, "commit", "-q", "-am", "treatment row")
        self.assertNotEqual(R.git_out(self.src412, "rev-parse", "HEAD"), self.pin412)
        env = self.go(RecommendedOps(HAPPY))
        rec = env["stop_record_unit"]
        self.assertNotIn(R.CEILING_KIND, rec["kinds"])
        self.assertEqual(rec["sha256"], hashlib.sha256(a_text.encode()).hexdigest())

    def test_a_pinned_unit_that_answers_differently_refuses_the_run_before_any_repo(self):
        """The run checks the archived unit against ANSWERABLE, not only parses it:
        a pinned commit whose merge-gate reply differs refuses before any repo."""
        text = unit_text()
        row = next(l for l in text.splitlines() if l.startswith("| `merge-gate` |"))
        unit = pathlib.Path(self.src412) / R.STOP_RECORD_UNIT
        unit.write_text(text.replace(row, row.replace('`merge`: "merge"', '`merge`: "merge it"')))
        git(self.src412, "commit", "-q", "-am", "a different merge reply")
        R.stop_kinds(unit.read_text())                # it still parses
        ops = RecommendedOps(HAPPY)
        with self.assertRaisesRegex(R.Refused, "not the one this harness answers"):
            R.cmd_run(self.args(reply_policy="recommended", plugin_src=self.src412,
                                plugin_commit=R.git_out(self.src412, "rev-parse", "HEAD")), ops)
        self.assertEqual(ops.creates(), [])

    def test_a_non_utf8_unit_refuses(self):
        archive = self.tmp / "arch"
        (archive / R.STOP_RECORD_UNIT).parent.mkdir(parents=True)
        (archive / R.STOP_RECORD_UNIT).write_bytes(b"\xff\xfe")
        with self.assertRaisesRegex(R.Refused, "not UTF-8"):
            R.read_stop_contract(archive)

    def test_no_record_halts_and_counts_as_non_routine(self):
        env = self.go(RecommendedOps([(None, None)]))
        self.assertEqual(env["outcome_kind"], "stop_unknown")
        self.assertEqual(env["stops_read"], {"total": 1, "non_routine": 1})
        self.assertEqual(env["stops"][0]["reader"], "no new stop record")

    def test_a_non_routine_stop_halts_and_is_counted(self):
        env = self.go(RecommendedOps([HAPPY[0], ("in-review", record("review-cap", status="in-review"))]))
        self.assertEqual(env["outcome_kind"], "stop")
        self.assertEqual(env["stops_read"], {"total": 2, "non_routine": 1})

    def test_the_ceiling_ends_the_replicate(self):
        dq = ("in-review", record("design-question", status="in-review", cr=4, av=2))
        env = self.go(RecommendedOps([HAPPY[0], HAPPY[1], dq]))
        self.assertEqual(env["outcome_kind"], "round_ceiling")

    def test_max_turns_override_is_applied_and_recorded(self):
        dq = ("in-review", record("design-question", status="in-review", cr=1, av=0))
        script = [HAPPY[0], HAPPY[1]] + [dq] * 8
        env = self.go(RecommendedOps(script))
        self.assertEqual((env["outcome_kind"], env["invocations"]), ("max_turns", 6))
        self.assertEqual(env["max_turns"], {"fixture": 6, "applied": 6})
        self.assertEqual((env["stops"][-1]["decision"], env["stops"][-1]["reply"]), ("halt", None))
        shutil.rmtree(self.tmp / "out")
        env = self.go(RecommendedOps(script), max_turns=9)
        self.assertEqual((env["outcome_kind"], env["invocations"]), ("max_turns", 9))
        self.assertEqual(env["max_turns"], {"fixture": 6, "applied": 9})

    def test_a_plugin_without_the_unit_refuses_before_any_repo(self):
        for policy in sorted(R.STOP_RECORD_POLICIES):
            with self.subTest(policy):
                ops = RecommendedOps(HAPPY)
                with self.assertRaisesRegex(R.Refused, "stop-record unit"):
                    R.cmd_run(self.args(reply_policy=policy), ops)
                self.assertEqual(ops.creates(), [])
                shutil.rmtree(self.tmp / "out", ignore_errors=True)

    def test_containment_is_the_same_under_either_policy(self):
        """AC6: a turn's argv and environment are the same under every policy,
        apart from the prompt."""
        for policy in sorted(R.STOP_RECORD_POLICIES):
            with self.subTest(policy):
                shutil.rmtree(self.tmp / "out", ignore_errors=True)
                rec = RecommendedOps(HAPPY, merged=())
                self.go(rec, reply_policy=policy)
                shutil.rmtree(self.tmp / "out")
                scr = RecommendedOps([("planning", None), ("in-acceptance", None)],
                                     results=[clean("Approve the plan?")])
                env = self.go(scr, reply_policy="scripted")
                self.assertEqual((env["outcome_kind"], len(scr.turn_calls)), ("final", 2))
                self.assertEqual(rec.turn_calls[0], scr.turn_calls[0])
                self.assertEqual([c for c in rec.turn_calls[1][0] if c != rec.prompts[1]],
                                 [c for c in scr.turn_calls[1][0] if c != scr.prompts[1]])
                self.assertEqual(rec.turn_calls[1][1], scr.turn_calls[1][1])

    def test_the_scripted_policy_reads_no_record(self):
        env = self.run_it(FakeOps())
        self.assertEqual((env["reply_policy"], env["outcome_kind"]), ("scripted", "final"))
        self.assertEqual(env["gate_latency"], "0 (scripted)")
        self.assertNotIn("stops", env)
        self.assertNotIn("stop_record_unit", env)

    def test_the_cli_default_is_scripted_and_max_turns_must_be_positive(self):
        """AC1: a frozen command line that omits the flag keeps the scripted policy."""
        seen = []
        argv = VersionDirTests.RUN + ["--out", str(self.tmp / "o")]
        with mock.patch.object(R, "cmd_run", lambda a: seen.append(a)):
            self.assertEqual(R.main(argv), 0)
            self.assertEqual(R.main(argv + ["--reply-policy", "recommended", "--max-turns", "9"]), 0)
            self.assertEqual(R.main(argv + ["--reply-policy", "recommended-no-merge"]), 0)
        self.assertEqual((seen[0].reply_policy, seen[0].max_turns), ("scripted", None))
        self.assertEqual((seen[1].reply_policy, seen[1].max_turns), ("recommended", 9))
        self.assertEqual(seen[2].reply_policy, "recommended-no-merge")
        for bad in (["--max-turns", "0"], ["--max-turns", "x"], ["--reply-policy", "other"],
                    ["--reply-policy", "recommended-merge"]):
            with self.subTest(bad):
                with open(os.devnull, "w") as devnull:
                    saved, sys.stderr = sys.stderr, devnull
                    try:
                        with self.assertRaises(SystemExit) as cm:
                            R.main(argv + bad)
                    finally:
                        sys.stderr = saved
                self.assertEqual(cm.exception.code, 2)

    def test_a_fixture_with_stop_record_off_refuses_under_either_policy(self):
        fixture = self.tmp / "fx"
        shutil.copytree(PILOT, fixture)
        cfg = fixture / "repo" / ".claude" / "loop.config.md"
        cfg.write_text(re.sub(r"(\|\s*`STOP_RECORD`\s*\|)\s*`on`", r"\1 `off`", cfg.read_text()))
        for policy in R.REPLY_POLICIES:
            with self.subTest(policy):
                with self.assertRaisesRegex(R.Refused, "STOP_RECORD"):
                    R.cmd_run(self.args(fixture=str(fixture), reply_policy=policy), FakeOps())
                self.assertFalse((self.tmp / "out").exists())



class NoMergeDriveTests(StopRecordRunBase):
    """#463 through `cmd_run`: `recommended-no-merge` ends at the routine merge
    gate with nothing sent and nothing merged, confirmed against the sandbox."""

    POLICY = "recommended-no-merge"

    def test_the_merge_gate_ends_final_with_nothing_sent(self):
        ops = RecommendedOps(HAPPY, merged=())
        env = self.go(ops)
        self.assertEqual((env["outcome_kind"], env["outcome"], env["unattended"]),
                         ("final", "done", True))
        self.assertEqual(ops.prompts, ["/dev-loop:dev-loop 1", R.ANSWERABLE["init-backlog"][1],
                                       "approve"])
        self.assertNotIn("merge", ops.prompts)
        self.assertEqual(len(ops.script), 1)              # the iteration-end turn never ran
        self.assertEqual([(s["record"]["kind"], s["decision"], s["reply"]) for s in env["stops"]],
                         [("init-backlog", "reply", R.ANSWERABLE["init-backlog"][1]),
                          ("plan-gate", "reply", "approve"), ("merge-gate", "endpoint", None)])
        self.assertEqual(env["stops_read"], {"total": 3, "non_routine": 0})
        self.assertEqual(env["sandbox_merged_prs"], [])
        self.assertEqual((env["reply_policy"], env["gate_latency"]),
                         ("recommended-no-merge", "0 (recommended-no-merge)"))
        self.assertIn("stop_record_unit", env)

    def test_a_merged_pr_or_a_failed_read_is_unconfirmed(self):
        for kw in (dict(merged=(2,)), dict(merged=(), pr_list="fail"),
                   dict(merged=(), pr_list="timeout")):
            with self.subTest(kw):
                shutil.rmtree(self.tmp / "out", ignore_errors=True)
                env = self.go(RecommendedOps(HAPPY, **kw))
                self.assertEqual(env["outcome_kind"], "final_unconfirmed")
                self.assertIn("merge-gate left unanswered", env["outcome"])
                self.assertFalse(env["unattended"])
                if "pr_list" in kw:
                    self.assertIn("error", env["sandbox_merged_prs"])
                else:
                    self.assertEqual(env["sandbox_merged_prs"], [2])

    def test_a_non_merge_stop_at_in_acceptance_halts_with_nothing_sent(self):
        dq = ("in-acceptance", record("design-question", status="in-acceptance"))
        ops = RecommendedOps([HAPPY[0], HAPPY[1], dq], merged=())
        env = self.go(ops)
        self.assertEqual(env["outcome_kind"], "stop")
        self.assertEqual(len(ops.prompts), 3)
        self.assertEqual(env["stops"][-1]["reply"], None)

    def test_iteration_end_at_done_halts_non_routine_and_records_the_sandbox(self):
        ie = ("done", record("iteration-end", status="done"))
        env = self.go(RecommendedOps([HAPPY[0], HAPPY[1], ie]))
        self.assertEqual(env["outcome_kind"], "stop")
        self.assertFalse(env["unattended"])
        self.assertEqual(env["stops_read"], {"total": 3, "non_routine": 1})
        self.assertEqual(env["sandbox_merged_prs"], [2])
        shutil.rmtree(self.tmp / "out")
        env = self.go(RecommendedOps([HAPPY[0], HAPPY[1], ie], pr_list="fail"))
        self.assertEqual(env["outcome_kind"], "stop")
        self.assertIn("error", env["sandbox_merged_prs"])

    def test_a_halt_that_is_not_iteration_end_reads_no_sandbox(self):
        """Only an iteration-end halt reads the sandbox under no-merge."""
        for name, step in (
                ("merge-gate in review", ("in-review", record("merge-gate", status="in-review"))),
                ("review-cap", ("in-review", record("review-cap", status="in-review")))):
            with self.subTest(name):
                shutil.rmtree(self.tmp / "out", ignore_errors=True)
                ops = RecommendedOps([HAPPY[0], HAPPY[1], step])
                env = self.go(ops)
                self.assertEqual(env["outcome_kind"], "stop")
                self.assertNotIn("sandbox_merged_prs", env)
                self.assertEqual(ops.pr_calls, [])

    def test_an_unreadable_final_record_reads_no_sandbox(self):
        ie = record("iteration-end", status="done")
        nokind = {k: v for k, v in ie.items() if k != "kind"}
        for name, rec in (("no kind", nokind), ("v 2", dict(ie, v=2))):
            with self.subTest(name):
                shutil.rmtree(self.tmp / "out", ignore_errors=True)
                ops = RecommendedOps([HAPPY[0], HAPPY[1], ("done", rec)])
                env = self.go(ops)
                self.assertEqual(env["outcome_kind"], "stop_unknown")
                self.assertNotIn("sandbox_merged_prs", env)
                self.assertEqual(ops.pr_calls, [])

    def test_an_issue_null_record_at_a_live_in_acceptance_row_is_not_answered(self):
        ops = RecommendedOps([HAPPY[0], HAPPY[1], ("in-acceptance", record("init-backlog"))])
        env = self.go(ops)
        self.assertEqual(env["outcome_kind"], "stop")
        self.assertEqual(len(ops.prompts), 3)
        self.assertEqual(env["stops"][-1]["reply"], None)


# ------------------------------------------------------- material-plan-gate answer (#503)

MAT_LINE = "- Plan-gate: material (files-to-touch set widened; tests added) → STOPPED"
DELTA_OK = ("\n## 2026-12-28T21:37:00-08:00 — #1 plan\n- Architect: ran\n%s\n" % MAT_LINE).encode()
FROZEN_H = "## Approach as reviewed (frozen before the design gate) — write-once, do not edit"
PLAN_OK = ("# Plan: #1 — x\n\n## Value framing\nwho\n\n## Approach\n1. live step\n2. another\n\n"
           "%s\n1. frozen step\n\n## Architect triggers hit\nnone\n\n"
           "## Risks / open questions for human\n- Still worth doing as DRY cleanup?\n" % FROZEN_H)


def mrec(**over):
    """A readable plan-gate record recommending none, at planning, rounds 0."""
    kw = dict(recommended="none", status="planning", cr=0, av=0)
    kw.update(over)
    return record("plan-gate", **kw)


class MaterialPlanGateTests(unittest.TestCase):
    """#503 AC2, AC4: the predicate."""

    def judge(self, rec=None, reason=None, live="planning", delta=DELTA_OK, plan=PLAN_OK,
              answered=0, delta_why=None, plan_why=None):
        plan = plan.encode() if isinstance(plan, str) else plan
        return R.material_plan_gate(mrec() if rec is None else rec, reason, live,
                                    (None if delta_why else delta, delta_why),
                                    (None if plan_why else plan, plan_why), answered)

    def refused(self, want, **kw):
        ok, why = self.judge(**kw)
        self.assertFalse(ok, why)
        self.assertIn(want, why)

    def test_the_answer_and_its_evidence(self):
        ok, ev = self.judge()
        self.assertTrue(ok, ev)
        self.assertEqual(ev["plan_gate_line"], MAT_LINE)
        self.assertEqual(ev["plan_sha256"], hashlib.sha256(PLAN_OK.encode()).hexdigest())
        self.assertEqual(ev["live_sha256"],
                         hashlib.sha256(b"1. live step\n2. another").hexdigest())
        self.assertEqual(ev["frozen_sha256"], hashlib.sha256(b"1. frozen step").hexdigest())
        self.assertEqual(ev["risks_raw"], "- Still worth doing as DRY cleanup?\n")

    def test_the_risks_section_is_recorded_raw(self):
        """Trailing blank lines are kept, unlike the compared Approach bodies."""
        plan = PLAN_OK.replace("cleanup?\n", "cleanup?\n\n  \n") + "## Next\nx\n"
        ok, ev = self.judge(plan=plan)
        self.assertTrue(ok, ev)
        self.assertEqual(ev["risks_raw"], "- Still worth doing as DRY cleanup?\n\n  \n")

    def test_an_empty_risks_section_before_another_heading_is_empty(self):
        plan = PLAN_OK.replace("- Still worth doing as DRY cleanup?\n", "") + "## Next\nx\n"
        ok, ev = self.judge(plan=plan)
        self.assertTrue(ok, ev)
        self.assertEqual(ev["risks_raw"], "")

    def test_a_long_risks_section_is_recorded_uncut(self):
        long = "- " + "q" * (R.RAW_CAP + 500)
        ok, ev = self.judge(plan=PLAN_OK.replace("- Still worth doing as DRY cleanup?", long))
        self.assertTrue(ok, ev)
        self.assertEqual(ev["risks_raw"], long + "\n")

    def test_two_risks_headings_refuse(self):
        self.refused("2 Risks headings",
                     plan=PLAN_OK + "\n## Risks / open questions for human\n- another\n")

    def test_the_real_ledgers_shape_is_answered(self):
        """A delta that is the whole file (progress.md absent before the turn), the
        frozen block after the live one, a parenthetical with semicolons."""
        ok, ev = self.judge(delta=b"# Progress\n\n## t \xe2\x80\x94 init\n- x\n" + DELTA_OK)
        self.assertTrue(ok, ev)

    def test_risks_absent_records_null(self):
        plan = PLAN_OK.split("## Risks")[0]
        ok, ev = self.judge(plan=plan)
        self.assertTrue(ok, ev)
        self.assertIsNone(ev["risks_raw"])

    def test_the_record_must_be_a_readable_planning_plan_gate_recommending_none(self):
        self.refused("the record is unknown", reason="record v is 2, not 1")
        self.refused("not plan-gate recommending 'none'", rec=record(
            "plan-gate", status="planning", cr=0, av=0))
        self.refused("not plan-gate recommending 'none'", rec=record(
            "design-question", recommended="none", status="planning", cr=0, av=0))
        self.refused("not both planning", rec=mrec(status="plan-approved"))
        self.refused("not both planning", live="plan-approved")
        self.refused("not both planning", live="Planning")       # exact, no _status_key
        self.refused("not both planning", live=R.ROW_UNREADABLE)

    def test_rounds_must_both_be_the_integer_zero(self):
        for rounds in ({"code-review": 1, "ac-verify": 0}, {"code-review": 0, "ac-verify": 1},
                       {"code-review": False, "ac-verify": 0}, {"code-review": None, "ac-verify": 0}):
            with self.subTest(rounds):
                self.refused("are not both 0", rec=mrec(rounds=rounds))

    def test_only_the_first_answer_in_a_replicate(self):
        self.refused("an earlier material-plan-gate answer", answered=1)

    def test_the_delta_must_be_known(self):
        for why in ("progress.md got shorter", "progress.md: earlier lines changed",
                    "progress.md: the previous last line has no newline", "progress.md unreadable"):
            with self.subTest(why):
                self.refused(why, delta_why=why)
        self.refused("not UTF-8", delta=b"\xff" + DELTA_OK)

    def test_exactly_one_plan_gate_line_matched_broadly(self):
        self.refused("occurs 0 times", delta=b"- Architect: ran\n")
        for second in ("- Plan-gate: no material change (frozen-vs-live diff taken)\n",
                       "  - Plan-gate: material (again) → STOPPED\n",
                       "* Plan-gate: n/a: architect skipped (docs)\n"):
            with self.subTest(second):
                self.refused("occurs 2 times", delta=DELTA_OK + second.encode())
        for before in (b"- Plan-gate: no material change (frozen-vs-live diff taken)\n",
                       b"## t - earlier\n- Plan-gate: no material change (taken)\n"):
            with self.subTest(before):
                self.refused("occurs 2 times", delta=before + DELTA_OK)

    def test_two_spellings_joined_on_one_line_refuse(self):
        joined = MAT_LINE + " - Plan-gate: material (y) → STOPPED"
        self.refused("occurs 2 times", delta=DELTA_OK.replace(MAT_LINE.encode(), joined.encode()))

    def test_plan_gate_inferred_is_not_a_plan_gate_line(self):
        ok, why = self.judge(delta=DELTA_OK + b"- Plan-gate-inferred: always (absent)\n")
        self.assertTrue(ok, why)

    def test_only_the_material_spelling_and_never_pre_image_absent(self):
        for line in ("- Plan-gate: material (pre-image absent, architect ran) → STOPPED",
                     "- Plan-gate: material (Pre-image absent; architect ran) → STOPPED"):
            with self.subTest(line):
                self.refused("pre-image-absent spelling",
                             delta=DELTA_OK.replace(MAT_LINE.encode(), line.encode()))
        for line in ("- Plan-gate: no material change (frozen-vs-live diff taken)",
                     "- Plan-gate: n/a: architect skipped (docs route)",
                     "- Plan-gate: material (x) → STOPPED ",
                     "  - Plan-gate: material (x) → STOPPED",
                     "- Plan-gate: material () → STOPPED"):
            with self.subTest(line):
                self.refused("not the material spelling",
                             delta=DELTA_OK.replace(MAT_LINE.encode(), line.encode()))

    def test_a_gate_error_line_refuses_however_it_is_bulleted(self):
        for line in ("- gate-error: value-line — ba — x\n", "   - gate-error: x\n",
                     "note: gate-error: y\n"):
            with self.subTest(line):
                self.refused("a gate-error line", delta=DELTA_OK + line.encode())
        for before in (b"- gate-error: x\n", b"## t - earlier\n- gate-error: x\n"):
            with self.subTest(before):
                self.refused("a gate-error line", delta=before + DELTA_OK)

    def test_the_plan_file_must_be_readable(self):
        self.refused("issue-1.plan.md absent", plan_why="issue-1.plan.md absent")
        self.refused("unreadable", plan_why="issue-1.plan.md unreadable: link")
        self.refused("the plan file is not UTF-8", plan=b"\xff" + PLAN_OK.encode())

    def test_both_blocks_once_each(self):
        cases = {
            "frozen block missing": (PLAN_OK.replace(FROZEN_H + "\n1. frozen step\n\n", ""),
                                     "0 frozen Approach headings"),
            "frozen heading short": (PLAN_OK.replace(FROZEN_H, "## Approach as reviewed"),
                                     "1 frozen Approach headings"),
            "two frozen blocks": (PLAN_OK + FROZEN_H + "\nagain\n", "2 frozen Approach headings"),
            "live block missing": (PLAN_OK.replace("## Approach\n", "## Plan\n"),
                                   "0 live Approach headings"),
            "two live blocks": (PLAN_OK + "## Approach \nmore\n", "2 live Approach headings"),
            "identical bodies": (PLAN_OK.replace("1. frozen step\n", "1. live step\n2. another\n"),
                                 "identical"),
            "same text, an extra blank line before the next heading": (
                PLAN_OK.replace("1. frozen step\n", "1. live step\n2. another\n\n\n"),
                "identical"),
            "same text, a whitespace-only line before the next heading": (
                PLAN_OK.replace("1. frozen step\n", "1. live step\n2. another\n  \n"),
                "identical"),
            "same text, the frozen block last in the file": (
                "# Plan\n\n## Approach\n1. a\n\n" + FROZEN_H + "\n1. a\n", "identical"),
        }
        for name, (plan, want) in cases.items():
            with self.subTest(name):
                self.refused(want, plan=plan)


class ReadLedgerFileTests(Tmp):
    """#503: the plan file is read with `read_plain`'s discipline."""

    def test_absent_linked_and_plain(self):
        run = self.tmp / ".loop-ledger" / "fixture"
        run.mkdir(parents=True)
        rel = ".loop-ledger/fixture/issue-1.plan.md"
        self.assertEqual(R.read_ledger_file(self.tmp, rel), (None, "issue-1.plan.md absent"))
        (self.tmp / "elsewhere").write_text(PLAN_OK)
        os.symlink(self.tmp / "elsewhere", run / "issue-1.plan.md")
        data, why = R.read_ledger_file(self.tmp, rel)
        self.assertIsNone(data)
        self.assertTrue(why.startswith("issue-1.plan.md unreadable"), why)
        os.unlink(run / "issue-1.plan.md")
        (run / "issue-1.plan.md").write_text(PLAN_OK)
        self.assertEqual(R.read_ledger_file(self.tmp, rel), (PLAN_OK.encode(), None))


class MaterialOps(RecommendedOps):
    """RecommendedOps whose script steps may carry two more items: bytes to append
    to the run's progress.md (or a 1-tuple of bytes to rewrite it with) and text
    to write as its issue-1.plan.md."""

    def sandboxed(self, rdir, claude_real, cwd, cmd, env, stdout=None, timeout=None):
        extra = (None, None)
        if "-p" in cmd and self.script and len(self.script[0]) == 4:
            step = self.script[0]
            self.script[0], extra = step[:2], step[2:]
        rc = super().sandboxed(rdir, claude_real, cwd, cmd, env, stdout, timeout)
        progress, plan = extra
        run = pathlib.Path(cwd) / ".loop-ledger" / "fixture"
        if progress is not None:
            run.mkdir(parents=True, exist_ok=True)
            rewrite = isinstance(progress, tuple)
            with open(run / "progress.md", "wb" if rewrite else "ab") as f:
                f.write(progress[0] if rewrite else progress)
        if plan is not None:
            run.mkdir(parents=True, exist_ok=True)
            (run / "issue-1.plan.md").write_text(plan)
        return rc


INIT = (None, record("init-backlog"))
MAT = ("planning", mrec(), DELTA_OK, PLAN_OK)
GATE = ("in-acceptance", record("merge-gate"))
ENTRY_KEYS = {"turn", "reader", "record", "raw", "routine", "decision", "reply"}


class MaterialDriveTests(StopRecordRunBase):
    """#503 through `cmd_run`: `recommended-no-merge-material`."""

    POLICY = R.MATERIAL_POLICY

    def test_the_policy_is_a_no_merge_stop_record_policy(self):
        self.assertIn(R.MATERIAL_POLICY, R.REPLY_POLICIES)
        self.assertIn(R.MATERIAL_POLICY, R.STOP_RECORD_POLICIES)

    def test_a_material_plan_gate_is_approved_and_the_run_ends_at_the_endpoint(self):
        ops = MaterialOps([INIT, MAT, GATE], merged=())
        env = self.go(ops)
        self.assertEqual((env["outcome_kind"], env["unattended"]), ("final", True))
        self.assertEqual(ops.prompts, ["/dev-loop:dev-loop 1", R.ANSWERABLE["init-backlog"][1],
                                       "approve"])
        self.assertEqual([(s["decision"], s["answered_by"]) for s in env["stops"]],
                         [("reply", "record"), ("reply", "material-plan-gate"),
                          ("endpoint", None)])
        self.assertEqual(env["stops_read"], {"total": 3, "non_routine": 0,
                                             "material_plan_gate": 1})
        ev = env["stops"][1]["material_plan_gate"]
        self.assertEqual(ev["plan_gate_line"], MAT_LINE)
        self.assertEqual(ev["risks_raw"], "- Still worth doing as DRY cleanup?\n")
        self.assertEqual(set(ev), {"plan_gate_line", "plan_sha256", "frozen_sha256",
                                   "live_sha256", "risks_raw"})
        self.assertNotIn("material_plan_gate", env["stops"][0])
        self.assertEqual(env["reply_policy"], R.MATERIAL_POLICY)

    def test_the_existing_policies_are_unchanged_on_the_same_inputs(self):
        for policy in ("recommended", "recommended-no-merge"):
            with self.subTest(policy):
                shutil.rmtree(self.tmp / "out", ignore_errors=True)
                ops = MaterialOps([INIT, MAT, GATE], merged=())
                env = self.go(ops, reply_policy=policy)
                self.assertEqual((env["outcome_kind"], env["outcome"]),
                                 ("stop", "plan-gate recommends 'none'"))
                self.assertEqual(env["stops_read"], {"total": 2, "non_routine": 0})
                self.assertEqual([set(s) for s in env["stops"]], [ENTRY_KEYS, ENTRY_KEYS])
                self.assertEqual(len(ops.prompts), 2)

    def test_a_record_recommended_reply_is_answered_by_record(self):
        env = self.go(MaterialOps(HAPPY, merged=()))
        self.assertEqual(env["outcome_kind"], "final")
        self.assertEqual([s["answered_by"] for s in env["stops"]], ["record", "record", None])
        self.assertEqual(env["stops_read"]["material_plan_gate"], 0)
        self.assertFalse(any("material_plan_gate" in s for s in env["stops"]))

    def test_the_journal_is_read_per_turn(self):
        """The material line lands in turn 1's bytes; turn 2's plan gate brings
        none of its own, so it is not answered."""
        ops = MaterialOps([(None, record("init-backlog"), DELTA_OK, PLAN_OK),
                           ("planning", mrec(), b"- Architect: ran\n", None), GATE])
        env = self.go(ops)
        self.assertEqual((env["outcome_kind"], env["outcome"]),
                         ("stop", "plan-gate recommends 'none'"))
        self.assertIn("occurs 0 times", env["stops"][1]["material_plan_gate"]["fallback"])
        self.assertIsNone(env["stops"][1]["answered_by"])
        self.assertEqual(env["stops_read"]["material_plan_gate"], 0)

    def test_the_drive_reads_progress_md_with_the_append_only_discipline(self):
        """A rewritten progress.md, or one whose last line had no newline, is an
        unknown delta in the drive, so the plan gate is not answered."""
        for name, first, second, want in (
                ("rewritten", b"- a\n", (DELTA_OK,), "progress.md: earlier lines changed"),
                ("no newline", b"- a", DELTA_OK,
                 "progress.md: the previous last line has no newline")):
            with self.subTest(name):
                shutil.rmtree(self.tmp / "out", ignore_errors=True)
                ops = MaterialOps([(None, record("init-backlog"), first, None),
                                   ("planning", mrec(), second, PLAN_OK), GATE])
                env = self.go(ops)
                self.assertEqual(env["outcome_kind"], "stop")
                self.assertIn(want, env["stops"][1]["material_plan_gate"]["fallback"])
                self.assertEqual(len(ops.prompts), 2)

    def test_a_second_material_plan_gate_halts(self):
        second = ("planning", mrec(), DELTA_OK, PLAN_OK.replace("another", "a third"))
        ops = MaterialOps([INIT, MAT, second, GATE])
        env = self.go(ops)
        self.assertEqual(env["outcome_kind"], "stop")
        self.assertIn("an earlier material-plan-gate answer",
                      env["stops"][2]["material_plan_gate"]["fallback"])
        self.assertEqual(env["stops_read"]["material_plan_gate"], 1)
        self.assertEqual(len(ops.prompts), 3)

    def test_a_plan_gate_past_planning_is_not_answered(self):
        late = ("plan-approved", mrec(status="plan-approved"), DELTA_OK, PLAN_OK)
        env = self.go(MaterialOps([INIT, late, GATE]))
        self.assertEqual(env["outcome_kind"], "stop")
        self.assertEqual(env["stops"][1]["reader"], "readable")
        self.assertIn("not both planning", env["stops"][1]["material_plan_gate"]["fallback"])

    def test_a_design_question_recommending_none_is_not_answered(self):
        dq = ("planning", record("design-question", recommended="none", status="planning",
                                 cr=0, av=0), DELTA_OK, PLAN_OK)
        env = self.go(MaterialOps([INIT, dq, GATE]))
        self.assertEqual((env["outcome_kind"], env["outcome"]),
                         ("stop", "design-question recommends 'none'"))
        self.assertNotIn("material_plan_gate", env["stops"][1])

    def test_an_unknown_record_is_never_converted(self):
        bad = ("planning", dict(mrec(), v=2), DELTA_OK, PLAN_OK)
        env = self.go(MaterialOps([INIT, bad, GATE]))
        self.assertEqual(env["outcome_kind"], "stop_unknown")
        self.assertNotIn("material_plan_gate", env["stops"][1])

    def test_max_turns_sends_nothing_and_counts_nothing(self):
        ops = MaterialOps([INIT, MAT, GATE], merged=())
        env = self.go(ops, max_turns=2)
        self.assertEqual(env["outcome_kind"], "max_turns")
        last = env["stops"][1]
        self.assertEqual((last["decision"], last["reply"], last["answered_by"]),
                         ("halt", None, None))
        self.assertEqual(last["material_plan_gate"]["plan_gate_line"], MAT_LINE)
        self.assertEqual(env["stops_read"]["material_plan_gate"], 0)
        self.assertEqual(len(ops.prompts), 2)

    def test_every_new_key_is_an_outcome_leaf(self):
        """#503 AC3: the keys this policy adds are left out of the redaction check."""
        import redaction_list_check as C
        env = self.go(MaterialOps([INIT, MAT, (
            "planning", mrec(), DELTA_OK, PLAN_OK.replace("another", "a third"))]))
        plain, members, _lists, containers = C.flatten(
            {"stops": env["stops"], "stops_read": env["stops_read"]})
        new = [p for p in set(plain) | set(members) | containers
               if "answered_by" in p or "material_plan_gate" in p]
        self.assertTrue(any("fallback" in p for p in new) and any("risks_raw" in p for p in new))
        self.assertEqual([p for p in new if p not in C.OUTCOME_PATHS], [])


if __name__ == "__main__":
    unittest.main()
