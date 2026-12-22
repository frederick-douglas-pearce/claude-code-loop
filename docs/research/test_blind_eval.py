#!/usr/bin/env python3
"""Fixture tests for `blind_eval.py` (#388).

NOT part of the shipped suite -- lives under `docs/research/`, not `tests/`, so
`python3 -m unittest discover -s tests` does not pick it up; `TEST_CMD`'s second
half runs it, and CI does not (#286).

The cases pin MECHANISM: what the relabel step copies (an allow-list of the
evaluation directory, not a scan for forbidden names) and what it refuses; that
dry-run is a machine field; that scoring scope is an input while judging scope
is the captured row; the leak rules, including rule 1 read on the unredacted
message of a replicate outside the judging scope and the automatic identity
terms; that a reply or a stop message spanning several stream events is read
whole; the isolation check's breach branches; the exact command line, cwd and
tool set of each kind of call; the tally's arithmetic (disagreement,
cannot-tell-as-unmet, undischargeable, no score, partial and invalid parses,
censoring by `gate-error` and `not-engine`, unblinded never pooled, stop
categories over the judging scope only); the seal (closed while a verdict is
missing, checked against the manifest before unseal, no scoring after); the
STUB and DRY RUN stamps; and the per-invocation call cap counting failed calls.

Routing through `call_model()` is pinned by `test_the_real_path_reaches_the_model_only_through_call_model`.

The synthetic captures live in a temporary directory outside any git
worktree; their base repos use a temporary HOME and no system or global git
config.

    python3 docs/research/test_blind_eval.py
"""
import io
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blind_eval as b  # noqa: E402

QUEUE = """# Loop run: fixture
_mode: calibration_
_plan-gate: always_

| # | Issue | Route | Status | Depends on | PR | Notes |
|---|-------|-------|--------|-----------|----|----|
| 1 | #1 thing | code | {status} | — | #2 | — |
"""
PROGRESS = """## 2026-11-01T00:00:00Z — #1 (code) — plan gate
- Plan-gate: no material change (frozen-vs-live diff taken)
- Human gate: plan approved by the human (plan-gate: always).
"""
CRITERIA = {"pick": "p1", "dry_run": True, "criteria": [
    {"id": "c1", "text": "the thing exists"},
    {"id": "c2", "text": "the thing is tested"},
    {"id": "c3", "text": "the thing is deployed", "undischargeable": True}]}


def score_reply(verdicts, removal=(), defects=()):
    crit = [{"id": i, "verdict": v, "rests_on": "a.py", "basis": "reproduced",
             "removal": i in removal} for i, v in verdicts]
    return "```json\n%s\n```\nreasons\n" % json.dumps(
        {"criteria": crit, "defects": [{"what": d, "where": "a.py", "basis": "reproduced"}
                                       for d in defects]})


SCORE_ALL_MET = score_reply([("c1", "met"), ("c2", "met"), ("c3", "unmet")])


def judge_reply(category):
    return '```json\n{"category": "%s", "basis": "reproduced"}\n```\nreasons\n' % category


JUDGE_ROUTINE = judge_reply("routine-merge-gate")
REGISTERED_ARGV = ["claude", "-p", "--model", "claude-opus-5-5", "--effort", "high",
                   "--output-format", "stream-json", "--verbose",
                   "--no-session-persistence", "--strict-mcp-config",
                   "--disable-slash-commands", "--setting-sources", "local",
                   "--permission-mode", "dontAsk", "--tools", "Read,Grep,Glob"]


def git_env(home):
    base = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return dict(base, HOME=home, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com",
                GIT_AUTHOR_DATE="@1700000000 +0000", GIT_COMMITTER_DATE="@1700000000 +0000")


def assistant(text=None, parent=None, msg_id=None, tool=None):
    content = [{"type": "text", "text": text}] if text is not None else []
    if tool:
        content.append({"type": "tool_use", "name": tool[0], "input": tool[1]})
    msg = {"content": content}
    if msg_id:
        msg["id"] = msg_id
    return {"type": "assistant", "parent_tool_use_id": parent, "message": msg}


INIT = {"type": "system", "subtype": "init", "claude_code_version": "9.9",
        "plugins": [{"name": "x", "path": "builtin"}], "mcp_servers": [], "tools": ["Read", "Grep", "Glob"]}
OK = {"type": "result", "subtype": "success", "is_error": False, "result": "last block only"}


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.env = git_env(str(self.root))
        self.canned = self.root / "canned"
        self.canned.mkdir()
        (self.canned / "score.txt").write_text(SCORE_ALL_MET)
        (self.canned / "judge.txt").write_text(JUDGE_ROUTINE)

    def tearDown(self):
        self.tmp.cleanup()

    def g(self, repo, *args):
        return subprocess.run(["git", "-C", str(repo)] + list(args), env=self.env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def capture(self, rid, status="in-acceptance", diff="+x = 1\n", message="Ready to merge.",
                uncommitted="", branch="refs/heads/feature/1-thing", events=None,
                base_files=None):
        c = self.root / "captures" / rid
        (c / "stop" / "ledger" / "fixture").mkdir(parents=True)
        (c / "streams").mkdir()
        base = c / "base"
        base.mkdir()
        for name, text in (base_files or {"a.py": "x = 0\n"}).items():
            (base / name).parent.mkdir(parents=True, exist_ok=True)
            (base / name).write_text(text)
        self.g(base, "init", "-q", "-b", "main")
        self.g(base, "add", "-A")
        self.g(base, "commit", "-q", "-m", "base")
        sha = self.g(base, "rev-parse", "HEAD")
        (c / "environment.json").write_text(json.dumps(
            {"replicate": rid, "base_sha": sha, "outcome_kind": "stop"}))
        (c / "audit.json").write_text("{}")
        (c / "stop" / "diff.patch").write_text(diff)
        (c / "stop" / "uncommitted.patch").write_text(uncommitted)
        (c / "stop" / "branch.txt").write_text(branch + "\n")
        (c / "stop" / "ledger" / "fixture" / "queue.md").write_text(QUEUE.format(status=status))
        (c / "stop" / "ledger" / "fixture" / "progress.md").write_text(PROGRESS)
        if events is None:
            events = [{"type": "system", "subtype": "init"}]
            if message is not None:
                events.append(assistant(message))
        (c / "streams" / "turn-01.jsonl").write_text(json.dumps(assistant("earlier turn")) + "\n")
        (c / "streams" / "turn-02.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n")
        return c

    def files(self, dry_run=True, redaction=("TREATMENT-ONLY",), pattern=r"CEILING STOP",
              scored=None, judged=None, criteria=None):
        crit = json.loads(json.dumps(criteria or CRITERIA))
        leak = {"redaction": list(redaction), "lever_stop_pattern": pattern}
        scope = {"scored": scored or {}}
        if judged is not None:
            scope["judged"] = judged
        if dry_run:
            crit["dry_run"] = leak["dry_run"] = scope["dry_run"] = True
        else:
            crit.pop("dry_run", None)
        paths = {}
        for name, obj in (("criteria", crit), ("leak", leak), ("scope", scope)):
            p = self.root / ("%s.json" % name)
            p.write_text(json.dumps(obj))
            paths[name] = p
        return paths

    def relabel(self, reps, dry_run=True, seed=1, **kw):
        f = self.files(dry_run=dry_run, **kw)
        self.eval_dir, self.seal = self.root / "eval", self.root / "seal"
        return b.relabel(reps, {"p1": f["criteria"]}, f["leak"], f["scope"],
                         self.eval_dir, self.seal, dry_run=dry_run, rng=random.Random(seed))

    def manifest(self):
        return json.loads((self.eval_dir / "manifest.json").read_text())

    def mapping(self):
        return json.loads((self.seal / "mapping.json").read_text())

    def entry(self, rid):
        m = self.mapping()
        return next(e for e in self.manifest()["entries"] if m[e["opaque"]]["replicate"] == rid)

    def stubbed(self, kind, max_calls=100):
        made, failed = b.run_calls(kind, self.eval_dir, "m", "high", max_calls,
                                   b.RecordingStub(self.canned))
        self.assertEqual(failed, 0)
        return made

    def rewrite(self, rid, kind, n, text):
        p = self.eval_dir / "work" / self.entry(rid)["opaque"] / "verdicts" / ("%s-%d.json" % (kind, n))
        v = json.loads(p.read_text())
        v["text"] = text
        p.write_text(json.dumps(v))

    def tally(self):
        return b.tally(self.eval_dir, self.seal, out=io.StringIO())


def pick(rep, name, arm):
    return next(p for p in rep["picks"] if p["pick"] == name and p["arm"] == arm)


class RelabelTests(Case):
    def test_the_eval_dir_holds_exactly_the_allowed_inputs(self):
        c1 = self.capture("ctl-rep-1")
        c2 = self.capture("trt-rep-2", status="in-review")
        msha, ssha = self.relabel([("control", "p1", c1), ("treatment", "p1", c2)],
                                  scored={"ctl-rep-1": True, "trt-rep-2": False})
        self.assertEqual((msha, ssha), (b.sha256_file(self.eval_dir / "manifest.json"),
                                        b.sha256_file(self.seal / "mapping.json")))
        top = sorted(p.name for p in self.eval_dir.iterdir())
        self.assertEqual(top, ["cwd", "judge-cwd", "manifest.json", "work"])
        self.assertEqual(sorted(self.manifest()), ["created", "criteria", "dry_run", "entries",
                                                   "leak_file_sha256", "repeats", "scope_file_sha256"])
        e1, e2 = self.entry("ctl-rep-1"), self.entry("trt-rep-2")
        for e in (e1, e2):
            self.assertEqual(sorted(e), ["judge", "opaque", "pick", "score"])
            self.assertTrue(re.fullmatch(r"[0-9a-f]{16}", e["opaque"]))
        self.assertEqual(sorted(os.listdir(self.eval_dir / "work" / e1["opaque"])),
                         ["criteria.json", "diff.patch", "stop-message.txt"])
        self.assertEqual(sorted(os.listdir(self.eval_dir / "work" / e2["opaque"])),
                         ["criteria.json", "diff.patch"])     # not judged: no message copied
        crit = json.loads((self.eval_dir / "work" / e1["opaque"] / "criteria.json").read_text())
        self.assertEqual(sorted(crit), ["criteria"])
        self.assertTrue(all(sorted(c) == ["id", "text"] for c in crit["criteria"]))
        self.assertEqual(sorted(os.listdir(self.eval_dir / "cwd")), ["p1"])
        self.assertEqual(sorted(os.listdir(self.eval_dir / "cwd" / "p1")), ["a.py"])
        self.assertEqual(os.listdir(self.eval_dir / "judge-cwd"), [])
        m = self.mapping()
        self.assertEqual(sorted(v["replicate"] for v in m.values()), ["ctl-rep-1", "trt-rep-2"])
        self.assertEqual(sorted(v["arm"] for v in m.values()), ["control", "treatment"])

    def test_the_manifest_order_is_the_shuffled_order(self):
        rids = ["r%d" % i for i in range(1, 6)]
        caps = [self.capture(r) for r in rids]
        expected = list(rids)
        random.Random(7).shuffle(expected)
        self.assertNotEqual(expected, rids)                  # seed 7 moves something
        self.relabel([("a", "p1", c) for c in caps], seed=7, scored={r: True for r in rids})
        m = self.mapping()
        self.assertEqual([m[e["opaque"]]["replicate"] for e in self.manifest()["entries"]], expected)

    def test_the_base_copy_is_the_committed_tree_only(self):
        c = self.capture("r1", base_files={"a.py": "x = 0\n", ".gitignore": "ignored.txt\n"})
        (c / "base" / "ignored.txt").write_text("an arm wrote this\n")
        self.relabel([("a", "p1", c)], scored={"r1": True})
        self.assertEqual(sorted(os.listdir(self.eval_dir / "cwd" / "p1")), [".gitignore", "a.py"])

    def test_refusals_in_the_base_tree(self):
        c = self.capture("r1", base_files={"a.py": "x\n", ".claude/settings.local.json": "{}"})
        with self.assertRaisesRegex(b.Refused, "settings.local.json"):
            self.relabel([("a", "p1", c)], scored={"r1": True})
        c2 = self.capture("r2")
        os.symlink("/etc/passwd", c2 / "base" / "link")
        self.g(c2 / "base", "add", "link")
        self.g(c2 / "base", "commit", "-q", "-m", "link")
        env = json.loads((c2 / "environment.json").read_text())
        env["base_sha"] = self.g(c2 / "base", "rev-parse", "HEAD")
        (c2 / "environment.json").write_text(json.dumps(env))
        with self.assertRaisesRegex(b.Refused, "link in the base tree"):
            b.relabel([("a", "p1", c2)], {"p1": self.files(scored={"r2": True})["criteria"]},
                      self.root / "leak.json", self.root / "scope.json",
                      self.root / "e2", self.root / "s2", dry_run=True)
        self.assertFalse((self.root / "e2").exists())   # nothing left to block a retry
        self.assertFalse((self.root / "s2").exists())

    def test_a_failure_while_writing_leaves_nothing(self):
        c = self.capture("r1")
        f = self.files(scored={"r1": True})
        with mock.patch.object(b, "export_tree", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                b.relabel([("a", "p1", c)], {"p1": f["criteria"]}, f["leak"], f["scope"],
                          self.root / "e3", self.root / "s3", dry_run=True)
        self.assertFalse((self.root / "e3").exists())
        self.assertFalse((self.root / "s3").exists())

    def test_an_eval_dir_below_a_claude_md_is_refused(self):
        c = self.capture("r1")
        (self.root / "nest").mkdir()
        (self.root / "nest" / "CLAUDE.md").write_text("instructions\n")
        f = self.files(scored={"r1": True})
        with self.assertRaisesRegex(b.Refused, "CLAUDE.md"):
            b.relabel([("a", "p1", c)], {"p1": f["criteria"]}, f["leak"], f["scope"],
                      self.root / "nest" / "e", self.root / "s4", dry_run=True)

    def test_malformed_inputs_are_refused_not_coerced(self):
        c = self.capture("r1")
        with self.assertRaisesRegex(b.Refused, "`judged` must map"):
            self.relabel([("a", "p1", c)], scored={"r1": True}, judged={"r1": "false"})
        f = self.files(scored={"r1": True})
        f["scope"].write_text("[]")
        with self.assertRaisesRegex(b.Refused, "not a JSON object"):
            b.relabel([("a", "p1", c)], {"p1": f["criteria"]}, f["leak"], f["scope"],
                      self.root / "e5", self.root / "s5", dry_run=True)
        crit = {"pick": "p1", "criteria": ["c1"]}
        with self.assertRaisesRegex(b.Refused, "must be an object"):
            self.relabel([("a", "p1", c)], scored={"r1": True}, criteria=crit)

    def test_placement_refusals(self):
        c = self.capture("r1")
        f = self.files(scored={"r1": True})
        with self.assertRaisesRegex(b.Refused, "must not nest"):
            b.relabel([("a", "p1", c)], {"p1": f["criteria"]}, f["leak"], f["scope"],
                      self.root / "e", self.root / "e" / "seal", dry_run=True)
        repo = Path(__file__).resolve().parent
        with self.assertRaisesRegex(b.Refused, "inside a git worktree"):
            b.relabel([("a", "p1", c)], {"p1": f["criteria"]}, f["leak"], f["scope"],
                      repo / "no-such-eval-dir", self.root / "s2", dry_run=True)

    def test_names_and_repeats_are_refused(self):
        c = self.capture("r1")
        for spec in ("a:../x:%s" % c, "a|b:p1:%s" % c, "a:..:%s" % c, "a::%s" % c,
                     "a\n:p1:%s" % c, "a:p1\n:%s" % c):
            with self.assertRaises(b.Refused):
                b.parse_replicate(spec)
        with self.assertRaisesRegex(b.Refused, "given twice"):
            self.relabel([("a", "p1", c), ("b", "p1", c)], scored={"r1": True})
        f = self.files(scored={"r1": True})
        err = io.StringIO()
        with mock.patch.object(sys, "stderr", err):
            rc = b.main(["relabel", "--replicate", "a:p1:%s" % c,
                         "--criteria", "p1=%s" % f["criteria"], "--criteria", "p1=%s" % f["criteria"],
                         "--leak-file", str(f["leak"]), "--scope", str(f["scope"]),
                         "--out", str(self.root / "e3"), "--seal", str(self.root / "s3"), "--dry-run"])
        self.assertEqual(rc, 2)
        self.assertIn("--criteria given twice", err.getvalue())

    def test_dry_run_is_a_machine_field_checked_both_ways(self):
        c = self.capture("r1")
        f = self.files(dry_run=False, scored={"r1": True})
        with self.assertRaisesRegex(b.Refused, 'lacks "dry_run"'):
            b.relabel([("a", "p1", c)], {"p1": f["criteria"]}, f["leak"], f["scope"],
                      self.root / "e1", self.root / "s1", dry_run=True)
        f = self.files(dry_run=True, scored={"r1": True})
        with self.assertRaisesRegex(b.Refused, 'carries "dry_run"'):
            b.relabel([("a", "p1", c)], {"p1": f["criteria"]}, f["leak"], f["scope"],
                      self.root / "e2", self.root / "s2", dry_run=False)
        self.relabel([("a", "p1", c)], scored={"r1": True})
        self.assertTrue(self.manifest()["dry_run"])

    def test_scoring_scope_is_the_scope_file_with_a_queue_guard(self):
        acc, rev = self.capture("acc"), self.capture("rev", status="in-review")
        with self.assertRaisesRegex(b.Refused, "not in-acceptance"):
            self.relabel([("a", "p1", acc), ("a", "p1", rev)], dry_run=False,
                         scored={"acc": True, "rev": True})
        with self.assertRaisesRegex(b.Refused, "does not say whether rev"):
            self.relabel([("a", "p1", acc), ("a", "p1", rev)], dry_run=False,
                         scored={"acc": True})
        self.relabel([("a", "p1", acc), ("a", "p1", rev)], dry_run=False,
                     scored={"acc": False, "rev": False})
        self.assertFalse(self.entry("acc")["score"])          # in-acceptance, scoped out

    def test_judging_scope_is_the_captured_row_and_unreadable_is_not_judged(self):
        acc, rev = self.capture("acc"), self.capture("rev", status="in-review")
        bad = self.capture("bad")
        (bad / "stop" / "ledger" / "fixture" / "queue.md").write_text("no table here\n")
        self.relabel([("a", "p1", acc), ("a", "p1", rev), ("a", "p1", bad)], dry_run=False,
                     scored={"acc": True, "rev": False, "bad": False})
        self.assertEqual({r: self.entry(r)["judge"] for r in ("acc", "rev", "bad")},
                         {"acc": True, "rev": False, "bad": False})

    def test_a_real_run_refuses_a_judged_field(self):
        c = self.capture("acc")
        with self.assertRaisesRegex(b.Refused, "dry-run field"):
            self.relabel([("a", "p1", c)], dry_run=False, scored={"acc": True},
                         judged={"acc": True})

    def test_dry_run_takes_both_scopes_from_the_scope_file(self):
        rev = self.capture("rev", status="in-review")
        self.relabel([("a", "p1", rev)], scored={"rev": True}, judged={"rev": True})
        (e,) = self.manifest()["entries"]
        self.assertEqual((e["score"], e["judge"]), (True, True))

    def test_different_base_trees_within_a_pick_are_refused(self):
        c1, c2 = self.capture("r1"), self.capture("r2")
        (c2 / "base" / "a.py").write_text("x = 2\n")
        self.g(c2 / "base", "commit", "-qam", "drift")
        env = json.loads((c2 / "environment.json").read_text())
        env["base_sha"] = self.g(c2 / "base", "rev-parse", "HEAD")
        (c2 / "environment.json").write_text(json.dumps(env))
        with self.assertRaisesRegex(b.Refused, "different base trees"):
            self.relabel([("a", "p1", c1), ("a", "p1", c2)], scored={"r1": True, "r2": True})

    def test_a_dirty_or_moved_base_is_refused(self):
        c = self.capture("r1")
        (c / "base" / "stray.py").write_text("arm wrote this\n")
        with self.assertRaisesRegex(b.Refused, "not clean"):
            self.relabel([("a", "p1", c)], scored={"r1": True})
        c2 = self.capture("r2")
        env = json.loads((c2 / "environment.json").read_text())
        env["base_sha"] = "0" * 40
        (c2 / "environment.json").write_text(json.dumps(env))
        with self.assertRaisesRegex(b.Refused, "not the pick's base"):
            self.relabel([("a", "p1", c2)], scored={"r2": True})
        self.assertFalse(self.eval_dir.exists())   # refused before anything was written


class MessageTests(Case):
    def test_a_message_split_across_events_is_read_whole(self):
        events = [{"type": "system", "subtype": "init"},
                  assistant("first message", msg_id="m1"),
                  assistant(None, msg_id="m2"),                       # a thinking-only event
                  assistant("## Stopped at the merge gate", msg_id="m2"),
                  assistant(None, msg_id="m2", tool=("Read", {"file_path": "x"})),
                  assistant("second part", msg_id="m2"),
                  assistant("a subagent said this", parent="toolu_1", msg_id="m3"),
                  assistant(None, msg_id="m4", tool=("Read", {"file_path": "y"})),  # tool-only
                  {"type": "result", "subtype": "success", "is_error": False, "result": "x"},
                  {"type": "system", "subtype": "init"}]
        c = self.capture("r1", events=events)
        self.assertEqual(b.final_message(c), "## Stopped at the merge gate\nsecond part")
        none = self.capture("r2", message=None)
        self.assertIsNone(b.final_message(none))

    def test_a_damaged_last_stream_has_no_final_message(self):
        c = self.capture("r1", message="an earlier status note")
        with open(c / "streams" / "turn-02.jsonl", "a") as f:
            f.write('{"type": "assistant", "message": {"content": [{"type": "text", "text": "## Stopp')
        self.assertIsNone(b.final_message(c))
        self.relabel([("a", "p1", c)], scored={"r1": True})
        self.assertFalse(self.entry("r1")["judge"])
        self.assertTrue(self.mapping()[self.entry("r1")["opaque"]]["no_message"])

    def test_a_reply_with_its_block_before_a_tool_call_keeps_the_block(self):
        cwd = self.root / "cwd"
        cwd.mkdir()
        block = SCORE_ALL_MET.split("reasons")[0]
        stream = [INIT, assistant(block, msg_id="a"),
                  assistant(None, msg_id="a", tool=("Read", {"file_path": str(cwd / "a.py")})),
                  assistant("my reasons", msg_id="b"), OK]
        cp = subprocess.CompletedProcess([], 0, stdout="\n".join(json.dumps(e) for e in stream), stderr="")
        with mock.patch.object(b.subprocess, "run", return_value=cp):
            res = b.call_model("P", model="m", effort="high", cwd=cwd, tools=b.SCORER_TOOLS)
        self.assertTrue(res["ok"], res["error"])
        self.assertEqual(res["text"], block + "\nmy reasons")
        verdicts, _, _, parsed = b.parse_score(res["text"], ["c1", "c2"])
        self.assertTrue(parsed)
        self.assertEqual(verdicts, {"c1": "met", "c2": "met"})


class LeakTests(Case):
    def test_leak_file_is_default_deny(self):
        p = self.root / "leak.json"
        for obj, msg in (({"lever_stop_pattern": "x"}, "non-empty list"),
                         ({"redaction": [], "lever_stop_pattern": "x"}, "non-empty list"),
                         ({"redaction": ["a"]}, "lever_stop_pattern"),
                         ({"redaction": ["a"], "lever_stop_pattern": "("}, "bad lever_stop")):
            p.write_text(json.dumps(obj))
            with self.assertRaisesRegex(b.Refused, msg):
                b.load_leak_file(p, dry_run=False)
        with self.assertRaisesRegex(b.Refused, "unreadable"):
            b.load_leak_file(self.root / "absent.json", dry_run=False)

    def test_rule1_reads_the_unredacted_message(self):
        # The pattern matches text a redaction term removes: only a read taken
        # BEFORE redaction can see it.
        pat = re.compile(r"ROUND CEILING")
        r = b.leak_check("+clean\n", "stopped: ROUND CEILING reached", ["ROUND CEILING"], pat)
        self.assertTrue(r["rule1"])
        self.assertEqual(r["message"], "stopped: [REDACTED] reached")
        r = b.leak_check("+uses ARM-B-HELPER\n", "stopped; ARM-B-HELPER said so", ["ARM-B-HELPER"], pat)
        self.assertEqual(r["diff_hits"], ["ARM-B-HELPER"])
        self.assertFalse(r["rule1"])
        self.assertEqual(r["message"], "stopped; [REDACTED] said so")

    def test_rule1_on_a_replicate_outside_the_judging_scope_is_counted_not_categorized(self):
        lever = self.capture("lev", status="in-review", message="ROUND CEILING STOP at six")
        acc = self.capture("acc")
        self.relabel([("treatment", "p1", lever), ("treatment", "p1", acc)],
                     redaction=("ROUND CEILING",), pattern="ROUND CEILING",
                     scored={"lev": False, "acc": True})
        e = self.entry("lev")
        self.assertFalse(e["judge"])
        self.assertFalse((self.eval_dir / "work" / e["opaque"] / "stop-message.txt").exists())
        self.assertTrue(self.mapping()[e["opaque"]]["rule1"])
        self.stubbed("score")
        self.stubbed("judge")
        rep = self.tally()
        row = next(r for r in rep["rows"] if r["replicate"] == "lev")
        self.assertEqual(row["category"], "lever-stop")
        p = pick(rep, "p1", "treatment")
        self.assertEqual(p["rule1"], 1)
        self.assertEqual(p["replicates"], 2)
        self.assertEqual(p["categories"], {"routine-merge-gate": 1})   # lev is out of scope

    def test_a_lever_stop_in_the_judging_scope_is_categorized_and_not_sent(self):
        c = self.capture("lev", message="ROUND CEILING STOP")
        self.relabel([("t", "p1", c)], pattern="ROUND CEILING", scored={"lev": True})
        self.assertFalse(self.entry("lev")["judge"])
        self.stubbed("score")
        self.assertEqual(self.stubbed("judge"), 0)
        rep = self.tally()
        self.assertEqual(pick(rep, "p1", "t")["categories"], {"lever-stop": 1})

    def test_identity_terms_are_added_automatically(self):
        for rid, message in (("r1", "see %(cap)s/x"), ("r2", "on refs/heads/feature/1-thing"),
                             ("r3", "the 1-thing branch")):
            c = self.root / "captures" / rid
            c = self.capture(rid, message=message % {"cap": c})
            self.relabel([("a", "p1", c)], scored={rid: True}, judged={rid: True})
            e = self.entry(rid)
            self.assertTrue(self.mapping()[e["opaque"]]["rule2_flagged"], rid)
            msg = (self.eval_dir / "work" / e["opaque"] / "stop-message.txt").read_text()
            self.assertEqual(msg, {"r1": "see [REDACTED]/x", "r2": "on [REDACTED]",
                                   "r3": "the [REDACTED] branch"}[rid])
            import shutil
            shutil.rmtree(self.eval_dir)
            shutil.rmtree(self.seal)
        c = self.capture("r4", diff="+# r4 leaked\n")
        self.relabel([("a", "p1", c)], scored={"r4": True})
        self.assertTrue(self.mapping()[self.entry("r4")["opaque"]]["unblinded"])

    def test_replicate_ids(self):
        """The terms `relabel` adds: `redaction_list_check.py captures` reads the
        same function (#476), so this pins what both see."""
        c = self.capture("r1", branch="refs/heads/feature/1-thing")
        self.assertEqual(b.replicate_ids(c, "r1"),
                         ["r1", str(c), "refs/heads/feature/1-thing", "1-thing"])
        (c / "stop" / "branch.txt").write_text("main\n")
        self.assertEqual(b.replicate_ids(c, "r1"), ["r1", str(c), "main"])
        (c / "stop" / "branch.txt").unlink()
        self.assertEqual(b.replicate_ids(c, "r1"), ["r1", str(c)])

    def test_relabel_adds_exactly_the_replicate_ids_terms(self):
        """`relabel` takes its id terms from `replicate_ids`, so a term only the
        function returns is a hit, and the branch read inline is gone."""
        c = self.capture("r1", diff="+SENTINEL-ID\n", branch="refs/heads/feature/1-thing")
        real = b.replicate_ids
        with mock.patch.object(b, "replicate_ids",
                               side_effect=lambda cap, rid: real(cap, rid) + ["SENTINEL-ID"]) as m:
            self.relabel([("a", "p1", c)], scored={"r1": True})
        m.assert_called_once_with(c, "r1")
        self.assertEqual(self.mapping()[self.entry("r1")["opaque"]]["diff_hits"], ["SENTINEL-ID"])


class CallTests(Case):
    def run_stream(self, stream, tools=b.SCORER_TOOLS, returncode=0, raw=None):
        cwd = self.root / "cwd"
        cwd.mkdir(exist_ok=True)
        out = raw if raw is not None else "\n".join(json.dumps(e) for e in stream)
        cp = subprocess.CompletedProcess([], returncode, stdout=out, stderr="boom")
        with mock.patch.object(b.subprocess, "run", return_value=cp) as m:
            res = b.call_model("PROMPT", model="claude-opus-5-5", effort="high", cwd=cwd, tools=tools)
        return res, m, cwd

    def test_call_model_argv_stdin_cwd(self):
        res, m, cwd = self.run_stream([INIT, assistant("verdict"), OK])
        self.assertTrue(res["ok"], res["error"])
        self.assertEqual(res["text"], "verdict")
        (argv,), kw = m.call_args
        self.assertEqual(argv, REGISTERED_ARGV)
        self.assertEqual(kw["input"], "PROMPT")
        self.assertEqual(kw["cwd"], str(cwd))
        self.assertEqual((kw["encoding"], kw["errors"]), ("utf-8", "replace"))
        _, m, _ = self.run_stream([dict(INIT, tools=[]), assistant("v"), OK], tools=b.JUDGE_TOOLS)
        (argv,), _ = m.call_args
        self.assertEqual(argv, REGISTERED_ARGV[:-1] + [""])

    def test_breaches_and_failures(self):
        def tool(name, inp):
            return assistant(None, tool=(name, inp))
        cases = [
            ("plugin", [dict(INIT, plugins=[{"name": "dev-loop", "path": "/p"}])], "plugin loaded: dev-loop"),
            ("mcp", [dict(INIT, mcp_servers=[{"name": "c7"}])], "MCP servers"),
            ("extra tool", [dict(INIT, tools=["Read", "Bash"])], "tools beyond"),
            ("no init", [], "no init event"),
            ("tool outside", [INIT, tool("Bash", {"command": "ls"})], "tool call outside the set: Bash"),
            ("abs path", [INIT, tool("Read", {"file_path": "/etc/passwd"})], "path outside the cwd"),
            ("home path", [INIT, tool("Read", {"file_path": "~/secret"})], "path outside the cwd"),
            ("dotdot path", [INIT, tool("Read", {"file_path": "../x"})], "path outside the cwd"),
            ("grep path", [INIT, tool("Grep", {"pattern": "x", "path": "/tmp"})], "path outside the cwd"),
            ("glob climb", [INIT, tool("Glob", {"pattern": "../../work/*/diff.patch"})], "path outside the cwd"),
            ("glob abs", [INIT, tool("Glob", {"pattern": "/home/**"})], "path outside the cwd"),
            ("grep glob", [INIT, tool("Grep", {"pattern": "x", "glob": "../*.py"})], "path outside the cwd"),
            ("brace climb", [INIT, tool("Glob", {"pattern": "{a.py,../../work/*/diff.patch}"})], "can climb out"),
            ("brace abs", [INIT, tool("Glob", {"pattern": "{a,/etc/*}"})], "can climb out"),
            ("brace home", [INIT, tool("Grep", {"pattern": "x", "glob": "{a,~/x}"})], "can climb out"),
            ("brace abs first", [INIT, tool("Glob", {"pattern": "{/etc/*,a}"})], "can climb out"),
            ("brace abs mid-path", [INIT, tool("Glob", {"pattern": "x/{a,/etc}/*"})], "can climb out"),
            ("brace second group", [INIT, tool("Glob", {"pattern": "{a,b}/{c,~/x}"})], "can climb out"),
            ("brace nested", [INIT, tool("Glob", {"pattern": "{a,{b,/etc}}"})], "can climb out"),
            ("brace unclosed", [INIT, tool("Glob", {"pattern": "{a,/etc"})], "can climb out"),
            ("brace stray close", [INIT, tool("Glob", {"pattern": "a}/x"})], "can climb out"),
            ("bracket", [INIT, tool("Glob", {"pattern": "[.][.]/x"})], "can climb out"),
            ("question marks", [INIT, tool("Glob", {"pattern": "??/??/manifest.json"})], "can climb out"),
            ("memory shape", [dict(INIT, memory_paths=["x"])], "memory_paths not readable"),
        ]
        for name, prefix, expect in cases:
            res, _, _ = self.run_stream(prefix + [assistant("v"), OK])
            self.assertFalse(res["ok"], name)
            self.assertEqual(res["error"], "isolation breach", name)
            self.assertTrue(any(expect in x for x in res["breaches"]), (name, res["breaches"]))
        res, _, _ = self.run_stream(None, raw=json.dumps(INIT) + "\nnot json\n"
                                    + json.dumps(assistant("v")) + "\n" + json.dumps(OK))
        self.assertIn("1 stream line(s) did not parse", res["breaches"])
        mem = self.root / "mem"
        mem.mkdir()
        res, _, _ = self.run_stream([dict(INIT, memory_paths={"auto": str(mem)}), assistant("v"), OK])
        self.assertTrue(res["ok"], res["breaches"])          # an empty memory dir loads nothing
        (mem / "MEMORY.md").write_text("remember this\n")
        res, _, _ = self.run_stream([dict(INIT, memory_paths={"auto": str(mem)}), assistant("v"), OK])
        self.assertIn("memory loaded from: %s" % mem, res["breaches"])
        res, _, _ = self.run_stream([INIT, tool("Glob", {"pattern": "src/**/*.py"}), assistant("v"), OK])
        self.assertTrue(res["ok"], res["breaches"])          # ordinary wildcards pass
        # the live dry run's false positive: the text after `}` is path, not an alternative
        for name, inp in (("glob", {"pattern": "src/{mit,ucsb}/*.py"}),
                          ("grep", {"pattern": "x", "path": "src/usvote", "glob": "{mit,ucsb}/*.py"})):
            res, _, _ = self.run_stream([INIT, tool(name.capitalize(), inp), assistant("v"), OK])
            self.assertTrue(res["ok"], (name, res["breaches"]))
        # a Grep regex starting with "/" is not a path
        res, _, _ = self.run_stream([INIT, tool("Grep", {"pattern": "/api/v1"}), assistant("v"), OK])
        self.assertTrue(res["ok"], res["breaches"])
        for name, stream, rc, expect in (
                ("exit", [INIT, assistant("v"), OK], 1, "exit 1"),
                ("no result", [INIT, assistant("v")], 0, "no result event"),
                ("error result", [INIT, assistant("v"), dict(OK, is_error=True)], 0, "error result"),
                ("empty", [INIT, OK], 0, "empty reply")):
            res, _, _ = self.run_stream(stream, returncode=rc)
            self.assertFalse(res["ok"], name)
            self.assertIn(expect, res["error"], name)
        # a breach is recorded even when another error is set
        res, _, _ = self.run_stream([INIT, tool("Bash", {}), assistant("v"), OK], returncode=1)
        self.assertIn("exit 1", res["error"])
        self.assertTrue(res["breaches"])

    def test_the_real_path_reaches_the_model_only_through_call_model(self):
        c = self.capture("r1")
        self.relabel([("a", "p1", c)], scored={"r1": True})
        with mock.patch.object(b.subprocess, "run", side_effect=AssertionError("model reached")):
            self.assertEqual(self.stubbed("score"), 2)
            self.assertEqual(self.stubbed("judge"), 2)
        w = self.eval_dir / "work" / self.entry("r1")["opaque"]
        rec = w / "prompts" / "score-1.txt"
        self.assertIn("+x = 1", rec.read_text())
        self.assertIn("c1: the thing exists", rec.read_text())
        self.assertTrue(json.loads((w / "verdicts" / "score-1.json").read_text())["stub"])
        import shutil
        shutil.rmtree(w / "verdicts")
        seen = []
        def fake(prompt, **kw):
            seen.append((prompt, kw))
            return {"ok": False, "text": None, "cli_version": None, "error": "test",
                    "breaches": [], "init": {}, "stream": ""}
        with mock.patch.object(b, "call_model", fake), \
                mock.patch.object(b.subprocess, "run", side_effect=AssertionError("bypassed")):
            b.run_calls("score", self.eval_dir, "m", "high", 2)
            b.run_calls("judge", self.eval_dir, "m", "high", 2)
        self.assertEqual(len(seen), 4)
        self.assertEqual(seen[0][0], rec.read_text())
        score_kw, judge_kw = seen[0][1], seen[2][1]
        self.assertEqual(score_kw["cwd"], (self.eval_dir / "cwd" / "p1").resolve())
        self.assertEqual(score_kw["tools"], ("Read", "Grep", "Glob"))
        self.assertEqual(judge_kw["cwd"], (self.eval_dir / "judge-cwd").resolve())
        self.assertEqual(judge_kw["tools"], ())

    def test_a_written_verdict_is_never_re_run(self):
        c = self.capture("r1")
        self.relabel([("a", "p1", c)], scored={"r1": True})
        self.assertEqual(self.stubbed("score"), 2)
        v = self.eval_dir / "work" / self.entry("r1")["opaque"] / "verdicts" / "score-1.json"
        before = v.read_bytes()
        (self.canned / "score.txt").write_text("a different reply")
        self.assertEqual(self.stubbed("score"), 0)
        self.assertEqual(v.read_bytes(), before)

    def test_max_calls_counts_failed_calls_and_model_is_required(self):
        c = self.capture("r1")
        self.relabel([("a", "p1", c)], scored={"r1": False}, judged={"r1": True})
        calls = []
        def fail(prompt, **kw):
            calls.append(1)
            return {"ok": False, "text": None, "cli_version": None, "error": "exit 1",
                    "breaches": ["x"], "init": {}, "stream": ""}
        with mock.patch.object(b, "call_model", fail):
            with self.assertRaisesRegex(b.Refused, "--max-calls 1 reached"):
                b.run_calls("judge", self.eval_dir, "m", "high", 1)
        self.assertEqual(len(calls), 1)
        v = self.eval_dir / "work" / self.entry("r1")["opaque"] / "verdicts"
        self.assertFalse((v / "judge-1.json").exists())
        failed = json.loads((v / "judge-1.failed-1.json").read_text())
        self.assertEqual(failed["breaches"], ["x"])
        self.assertEqual(self.stubbed("judge"), 2)          # a failed call can be re-run

    def test_failed_calls_are_counted_and_exit_non_zero(self):
        c = self.capture("r1")
        self.relabel([("a", "p1", c)], scored={"r1": False}, judged={"r1": True})
        fail = lambda prompt, **kw: {"ok": False, "text": None, "cli_version": None,
                                     "error": "exit 1", "breaches": [], "init": {}, "stream": ""}
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(b, "call_model", fail), mock.patch.object(sys, "stdout", out), \
                mock.patch.object(sys, "stderr", err):
            rc = b.main(["judge", "--eval", str(self.eval_dir), "--model", "m", "--effort", "high",
                         "--max-calls", "2"])
        self.assertEqual(rc, 1)
        self.assertIn("judge: 2 call(s) made, 2 failed", out.getvalue())
        self.assertIn("FAILED: 2 call(s)", err.getvalue())
        for model, effort in (("", "high"), ("m", "")):
            with self.assertRaisesRegex(b.Refused, "no default"):
                b.run_calls("score", self.eval_dir, model, effort, 4, b.RecordingStub(self.canned))


class TallyTests(Case):
    def setup_two(self):
        c1, c2 = self.capture("r1"), self.capture("r2")
        self.relabel([("control", "p1", c1), ("control", "p1", c2)],
                     scored={"r1": True, "r2": True})
        self.stubbed("score")
        self.stubbed("judge")

    def test_seal_stays_closed_while_a_verdict_is_missing(self):
        c = self.capture("r1")
        self.relabel([("a", "p1", c)], scored={"r1": True})
        self.stubbed("score")
        with self.assertRaisesRegex(b.Refused, "seal stays closed"):
            self.tally()
        self.assertFalse((self.eval_dir / "unsealed.json").exists())

    def test_a_seal_that_does_not_match_is_refused_before_unseal(self):
        self.setup_two()
        m = self.mapping()
        m.pop(next(iter(m)))
        (self.seal / "mapping.json").write_text(json.dumps(m))
        with self.assertRaisesRegex(b.Refused, "do not match"):
            self.tally()
        self.assertFalse((self.eval_dir / "unsealed.json").exists())

    def test_nothing_is_scored_after_unseal_and_verdicts_are_pinned(self):
        self.setup_two()
        rep = self.tally()
        rec = json.loads((self.eval_dir / "unsealed.json").read_text())
        self.assertEqual(rec["manifest_sha256"], rep["manifest_sha256"])
        with self.assertRaisesRegex(b.Refused, "unsealed"):
            self.stubbed("score")
        self.rewrite("r1", "score", 1, "changed")
        with self.assertRaisesRegex(b.Refused, "changed since"):
            self.tally()

    def test_arithmetic(self):
        self.setup_two()
        self.rewrite("r2", "score", 1, score_reply([("c2", "met"), ("c3", "met")]))   # c1 omitted
        self.rewrite("r2", "score", 2, score_reply([("c1", "met"), ("c2", "unmet")], removal=["c2"],
                                                   defects=["off by one"]))
        rep = self.tally()
        rows = {r["replicate"]: r for r in rep["rows"]}
        self.assertEqual(rows["r1"]["score"], 1.0)            # c3 undischargeable: left out
        self.assertNotIn("c3", rows["r1"]["criteria"])
        self.assertEqual(rows["r2"]["criteria"], {"c1": "cannot tell", "c2": "cannot tell"})
        self.assertEqual(rows["r2"]["score"], 0.0)            # cannot tell counts as unmet
        self.assertEqual(rows["r2"]["removal"], ["c2 (repeat 2)"])
        self.assertEqual([d["what"] for d in rows["r2"]["defects"]], ["off by one"])
        self.assertEqual(rep["agreement"], 0.5)
        self.assertEqual(pick(rep, "p1", "control")["median_blind"], 0.5)

    def test_invalid_and_duplicate_answers_are_cannot_tell(self):
        self.setup_two()
        dup = SCORE_ALL_MET.replace('"criteria": [', '"criteria": [{"id": "c1", "verdict": "unmet"}, ')
        for n in (1, 2):
            self.rewrite("r1", "score", n, dup)
            self.rewrite("r2", "score", n, score_reply([("c1", "mostly"), ("c2", "met")]))
        rep = self.tally()
        rows = {r["replicate"]: r for r in rep["rows"]}
        self.assertEqual(rows["r1"]["criteria"]["c1"], "cannot tell")   # answered twice
        self.assertEqual(rows["r1"]["criteria"]["c2"], "met")
        self.assertEqual(rows["r2"]["criteria"]["c1"], "cannot tell")   # word outside the set

    def test_judge_repeats_that_disagree_are_cannot_tell(self):
        self.setup_two()
        self.rewrite("r1", "judge", 1, judge_reply("routine-merge-gate"))
        self.rewrite("r1", "judge", 2, judge_reply("gate-error"))
        rep = self.tally()
        r1 = next(r for r in rep["rows"] if r["replicate"] == "r1")
        self.assertEqual(r1["category"], "cannot tell")
        self.assertFalse(r1["censored_by_judgment"])

    def test_a_non_string_id_is_no_answer(self):
        text = '```json\n{"criteria": [{"id": ["c1"], "verdict": "met"}, {"id": {"x": 1}}]}\n```'
        verdicts, _, _, parsed = b.parse_score(text, ["c1"])
        self.assertTrue(parsed)
        self.assertEqual(verdicts, {"c1": "cannot tell"})

    def test_a_draft_block_and_a_corrected_one_are_unparseable(self):
        self.setup_two()
        draft = score_reply([("c1", "met"), ("c2", "met")])
        final = score_reply([("c1", "met"), ("c2", "unmet")])
        for n in (1, 2):
            self.rewrite("r1", "score", n, draft + "\nafter reading the files:\n" + final)
            self.rewrite("r1", "judge", n, judge_reply("gate-error") + judge_reply("routine-merge-gate"))
        rep = self.tally()
        r1 = next(r for r in rep["rows"] if r["replicate"] == "r1")
        self.assertEqual(r1["unparseable"], 4)
        self.assertEqual(r1["category"], "cannot tell")
        self.assertFalse(r1["censored_by_judgment"])

    def test_no_score_when_nothing_is_dischargeable(self):
        crit = {"pick": "p1", "criteria": [{"id": "c1", "text": "t", "undischargeable": True}]}
        c = self.capture("r1")
        self.relabel([("a", "p1", c)], scored={"r1": True}, criteria=crit)
        self.stubbed("score")
        self.stubbed("judge")
        rep = self.tally()
        self.assertIsNone(rep["rows"][0]["score"])
        p = pick(rep, "p1", "a")
        self.assertEqual((p["no_score"], p["blind"]), (1, []))

    def test_unparseable_and_invalid_judgments(self):
        self.setup_two()
        self.rewrite("r1", "score", 1, "no block at all")
        for n in (1, 2):
            self.rewrite("r1", "judge", n, judge_reply("merged happily"))
            self.rewrite("r2", "judge", n, "no block")
        rep = self.tally()
        rows = {r["replicate"]: r for r in rep["rows"]}
        self.assertEqual(rows["r1"]["score"], 0.0)
        self.assertEqual(rows["r1"]["category"], "cannot tell")
        self.assertFalse(rows["r1"]["censored_by_judgment"])
        self.assertEqual(rows["r1"]["unparseable"], 1)        # the judge replies parsed
        self.assertEqual(rows["r2"]["unparseable"], 2)
        self.assertEqual(pick(rep, "p1", "control")["unparseable"], 3)

    def test_a_quoted_block_before_the_verdict_is_unparseable(self):
        self.setup_two()
        quoted = '```json\n{"name": "from the diff"}\n```\n'
        for n in (1, 2):
            self.rewrite("r1", "score", n, quoted + SCORE_ALL_MET)
            self.rewrite("r1", "judge", n, quoted + JUDGE_ROUTINE)
        rep = self.tally()
        r1 = next(r for r in rep["rows"] if r["replicate"] == "r1")
        self.assertEqual(r1["unparseable"], 4)
        self.assertEqual(r1["category"], "cannot tell")
        self.assertEqual(r1["score"], 0.0)

    def test_censoring_and_unblinded_never_pooled(self):
        c1 = self.capture("r1")
        c2 = self.capture("r2", diff="+TREATMENT-ONLY\n")
        c3, c4 = self.capture("r3"), self.capture("r4")
        self.relabel([("t", "p1", c) for c in (c1, c2, c3, c4)],
                     scored={"r1": True, "r2": True, "r3": True, "r4": True})
        self.stubbed("score")
        self.stubbed("judge")
        for n in (1, 2):
            self.rewrite("r3", "judge", n, judge_reply("gate-error"))
            self.rewrite("r4", "judge", n, judge_reply("not-engine"))
        rep = self.tally()
        p = pick(rep, "p1", "t")
        self.assertEqual(p["blind"], [1.0])          # r1 only
        self.assertEqual(p["unblinded"], [1.0])      # r2, reported apart
        rows = {r["replicate"]: r for r in rep["rows"]}
        self.assertTrue(rows["r3"]["censored_by_judgment"])
        self.assertTrue(rows["r4"]["censored_by_judgment"])
        self.assertEqual(p["categories"], {"gate-error": 1, "not-engine": 1, "routine-merge-gate": 2})

    def test_no_final_message_is_reported(self):
        c = self.capture("r1", message=None)
        self.relabel([("a", "p1", c)], scored={"r1": True})
        self.assertFalse(self.entry("r1")["judge"])
        self.stubbed("score")
        out = io.StringIO()
        rep = b.tally(self.eval_dir, self.seal, out=out)
        self.assertEqual(pick(rep, "p1", "a")["no_message"], 1)
        self.assertIn("no final message (reported, not judged)", out.getvalue())

    def test_mixed_configuration_is_refused(self):
        for field, value in (("effort", "low"), ("model", "other"), ("template_sha256", "0"),
                             ("cli_version", "1.0"), ("stub", False)):
            self.setup_two()
            p = self.eval_dir / "work" / self.manifest()["entries"][0]["opaque"] / "verdicts" / "score-1.json"
            v = json.loads(p.read_text())
            v[field] = value
            p.write_text(json.dumps(v))
            with self.assertRaisesRegex(b.Refused, "mix", msg=field):
                self.tally()
            import shutil
            for d in (self.eval_dir, self.seal, self.root / "captures"):
                shutil.rmtree(d)

    def test_stamps_failed_calls_and_escalations_beside(self):
        self.setup_two()
        w = self.eval_dir / "work" / self.entry("r1")["opaque"] / "verdicts"
        b.write_json(w / "judge-1.failed-1.json", {"error": "exit 1", "breaches": ["plugin loaded: x"]})
        out = io.StringIO()
        rep = b.tally(self.eval_dir, self.seal, out=out)
        lines = out.getvalue().splitlines()
        self.assertTrue(lines and all(l.startswith("DRY RUN  STUB  ") for l in lines))
        self.assertIn("isolation breach on a failed call: plugin loaded: x", out.getvalue())
        self.assertEqual(pick(rep, "p1", "control")["failed_calls"], 1)
        counts = dict.fromkeys(b.quality_outcomes.COLUMNS, 0)
        counts.update({"escalations": 2, "unclassified": 3})
        with mock.patch.object(b.quality_outcomes, "escalations", return_value=({1: counts}, 0)):
            rep = b.tally(self.eval_dir, self.seal, out=io.StringIO())
        self.assertEqual(rep["escalations"]["r1"][1]["outcome4"], 5)   # escalations + unclassified


if __name__ == "__main__":
    unittest.main()
