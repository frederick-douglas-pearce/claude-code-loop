#!/usr/bin/env python3
"""Fixture tests for `blind_eval.py` (#388).

NOT part of the shipped suite -- lives under `docs/research/`, not `tests/`, so
`python3 -m unittest discover -s tests` does not pick it up; `TEST_CMD`'s second
half runs it, and CI does not (#286).

The cases pin MECHANISM: what the relabel step copies and what it withholds,
where the arm-correlated fields live, that dry-run is a machine field checked
both ways, that scoring scope is an input while judging scope is the captured
row, the leak rules (unblinded diff, rule 1 before redaction, rule 2), the
tally's arithmetic (disagreement, cannot-tell-as-unmet, undischargeable,
partial parses, censoring, unblinded never pooled), the seal (closed while a
verdict is missing; no scoring after unseal), the call cap, and that every
model call goes through `call_model()`.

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
SCORE_ALL_MET = """```json
{"criteria": [{"id": "c1", "verdict": "met", "rests_on": "a.py", "basis": "reproduced", "removal": false},
              {"id": "c2", "verdict": "met", "rests_on": "t.py", "basis": "reproduced", "removal": false},
              {"id": "c3", "verdict": "unmet", "rests_on": "-", "basis": "inferred", "removal": false}],
 "defects": []}
```
reasons
"""
JUDGE_ROUTINE = '```json\n{"category": "routine-merge-gate", "basis": "reproduced"}\n```\nreasons\n'


def git_env(home):
    base = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return dict(base, HOME=home, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com",
                GIT_AUTHOR_DATE="@1700000000 +0000", GIT_COMMITTER_DATE="@1700000000 +0000")


def assistant(text, parent=None):
    return {"type": "assistant", "parent_tool_use_id": parent,
            "message": {"content": [{"type": "text", "text": text}]}}


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.env = git_env(str(self.root))
        self.base_sha = None
        self.canned = self.root / "canned"
        self.canned.mkdir()
        (self.canned / "score.txt").write_text(SCORE_ALL_MET)
        (self.canned / "judge.txt").write_text(JUDGE_ROUTINE)

    def tearDown(self):
        self.tmp.cleanup()

    def capture(self, rid, status="in-acceptance", diff="+x = 1\n", message="Ready to merge.",
                uncommitted="", branch="refs/heads/feature/1-thing", extra_events=()):
        c = self.root / "captures" / rid
        (c / "stop" / "ledger" / "fixture").mkdir(parents=True)
        (c / "streams").mkdir()
        base = c / "base"
        base.mkdir()
        (base / "a.py").write_text("x = 0\n")
        for args in (["init", "-q", "-b", "main"], ["add", "a.py"], ["commit", "-q", "-m", "base"]):
            subprocess.run(["git", "-C", str(base)] + args, env=self.env, check=True,
                           capture_output=True)
        sha = subprocess.run(["git", "-C", str(base), "rev-parse", "HEAD"], env=self.env,
                             check=True, capture_output=True, text=True).stdout.strip()
        self.base_sha = sha
        (c / "environment.json").write_text(json.dumps(
            {"replicate": rid, "base_sha": sha, "outcome_kind": "stop"}))
        (c / "audit.json").write_text("{}")
        (c / "stop" / "diff.patch").write_text(diff)
        (c / "stop" / "uncommitted.patch").write_text(uncommitted)
        (c / "stop" / "branch.txt").write_text(branch + "\n")
        (c / "stop" / "ledger" / "fixture" / "queue.md").write_text(QUEUE.format(status=status))
        (c / "stop" / "ledger" / "fixture" / "progress.md").write_text(PROGRESS)
        events = [{"type": "system", "subtype": "init"}]
        if message is not None:
            events.append(assistant(message))
        events += list(extra_events)
        (c / "streams" / "turn-01.jsonl").write_text(
            "\n".join(json.dumps(e) for e in [assistant("earlier turn")]) + "\n")
        (c / "streams" / "turn-02.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n")
        return c

    def files(self, dry_run=True, redaction=("TREATMENT-ONLY",), pattern=r"CEILING STOP",
              scored=None, judged=None, criteria=None):
        crit = dict(criteria or CRITERIA)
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

    def stubbed(self, kind, max_calls=100):
        return b.run_calls(kind, self.eval_dir, "m", "high", max_calls, b.RecordingStub(self.canned))


class RelabelTests(Case):
    def test_eval_dir_names_no_replicate_or_arm_and_withholds_the_capture(self):
        c1 = self.capture("ctl-rep-1")
        c2 = self.capture("trt-rep-2")
        self.relabel([("control", "p1", c1), ("treatment", "p1", c2)],
                     scored={"ctl-rep-1": True, "trt-rep-2": True})
        for p in self.eval_dir.rglob("*"):
            self.assertNotIn("rep-", p.name)
            if p.is_file():
                text = p.read_text(errors="replace")
                for s in ("ctl-rep-1", "trt-rep-2", "control", "treatment", str(self.root / "captures")):
                    self.assertNotIn(s, text, p)
            for withheld in ("environment.json", "audit.json", "queue.md", "progress.md",
                             "branch.txt", "uncommitted.patch"):
                self.assertNotEqual(p.name, withheld)
        self.assertNotIn(".git", [p.name for p in self.eval_dir.rglob("*")])
        self.assertEqual(sorted(os.listdir(self.eval_dir / "cwd" / "p1")), ["a.py"])
        self.assertEqual(os.listdir(self.eval_dir / "judge-cwd"), [])
        m = self.mapping()
        self.assertEqual(sorted(v["replicate"] for v in m.values()), ["ctl-rep-1", "trt-rep-2"])
        entry = self.manifest()["entries"][0]
        self.assertEqual(sorted(entry), ["judge", "opaque", "pick", "score"])

    def test_arm_correlated_fields_live_only_in_the_seal(self):
        c = self.capture("r1", diff="+TREATMENT-ONLY\n", uncommitted="dirty\n")
        self.relabel([("treatment", "p1", c)], scored={"r1": True})
        text = (self.eval_dir / "manifest.json").read_text()
        for field in ("unblinded", "diff_hits", "rule1", "uncommitted", "outcome_kind"):
            self.assertNotIn(field, text)
        (only,) = self.mapping().values()
        self.assertTrue(only["unblinded"])
        self.assertTrue(only["uncommitted_nonempty"])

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

    def test_dry_run_is_a_machine_field_checked_both_ways(self):
        c = self.capture("r1")
        f = self.files(dry_run=False, scored={"r1": True})
        # a dry run refuses inputs that lack the field
        with self.assertRaisesRegex(b.Refused, 'lacks "dry_run"'):
            b.relabel([("a", "p1", c)], {"p1": f["criteria"]}, f["leak"], f["scope"],
                      self.root / "e1", self.root / "s1", dry_run=True)
        # a real run refuses any input that carries it
        f = self.files(dry_run=True, scored={"r1": True})
        with self.assertRaisesRegex(b.Refused, 'carries "dry_run"'):
            b.relabel([("a", "p1", c)], {"p1": f["criteria"]}, f["leak"], f["scope"],
                      self.root / "e2", self.root / "s2", dry_run=False)
        self.relabel([("a", "p1", c)], scored={"r1": True})
        self.assertTrue(self.manifest()["dry_run"])

    def test_scoring_scope_is_the_scope_file_with_a_queue_guard(self):
        acc, rev = self.capture("acc"), self.capture("rev", status="in-review")
        # real run: a scored row not at in-acceptance is refused
        with self.assertRaisesRegex(b.Refused, "not in-acceptance"):
            self.relabel([("a", "p1", acc), ("a", "p1", rev)], dry_run=False,
                         scored={"acc": True, "rev": True})
        # a replicate the scope file does not mention is refused, never guessed
        with self.assertRaisesRegex(b.Refused, "does not say whether rev"):
            self.relabel([("a", "p1", acc), ("a", "p1", rev)], dry_run=False,
                         scored={"acc": True})

    def test_judging_scope_is_the_captured_row_and_unreadable_is_not_judged(self):
        acc, rev = self.capture("acc"), self.capture("rev", status="in-review")
        bad = self.capture("bad")
        (bad / "stop" / "ledger" / "fixture" / "queue.md").write_text("no table here\n")
        self.relabel([("a", "p1", acc), ("a", "p1", rev), ("a", "p1", bad)], dry_run=False,
                     scored={"acc": True, "rev": False, "bad": False})
        judged = {v["replicate"]: e["judge"] for e in self.manifest()["entries"]
                  for k, v in self.mapping().items() if k == e["opaque"]}
        self.assertEqual(judged, {"acc": True, "rev": False, "bad": False})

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
        subprocess.run(["git", "-C", str(c2 / "base"), "commit", "-qam", "drift"],
                       env=self.env, check=True)
        sha = subprocess.run(["git", "-C", str(c2 / "base"), "rev-parse", "HEAD"],
                             env=self.env, check=True, capture_output=True, text=True).stdout.strip()
        env = json.loads((c2 / "environment.json").read_text())
        env["base_sha"] = sha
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

    def test_final_message_ignores_trailing_events_and_subagent_text(self):
        trailing = [assistant("a subagent said this", parent="toolu_1"),
                    {"type": "result", "subtype": "success", "is_error": False, "result": "x"},
                    {"type": "system", "subtype": "init"}]
        c = self.capture("r1", message="## Stopped at the merge gate", extra_events=trailing)
        self.assertEqual(b.final_message(c), "## Stopped at the merge gate")
        none = self.capture("r2", message=None)
        self.assertIsNone(b.final_message(none))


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

    def test_rules_on_a_synthetic_list(self):
        pat = re.compile(r"ROUND CEILING")
        r = b.leak_check("+uses ARM-B-HELPER\n", "ROUND CEILING reached; ARM-B-HELPER ran",
                         ["ARM-B-HELPER"], pat)
        self.assertEqual(r["diff_hits"], ["ARM-B-HELPER"])
        self.assertTrue(r["rule1"])          # read before redaction
        r = b.leak_check("+clean\n", "stopped; ARM-B-HELPER said so", ["ARM-B-HELPER"], pat)
        self.assertEqual(r["diff_hits"], [])
        self.assertFalse(r["rule1"])
        self.assertEqual(r["message"], "stopped; [REDACTED] said so")
        self.assertEqual(r["message_hits"], ["ARM-B-HELPER"])

    def test_rule1_runs_on_a_replicate_that_is_not_judged_and_is_never_sent(self):
        c = self.capture("r1", status="in-review", message="ROUND CEILING STOP at six")
        self.relabel([("treatment", "p1", c)], pattern="ROUND CEILING", scored={"r1": False},
                     judged={"r1": True})
        (e,) = self.manifest()["entries"]
        self.assertFalse(e["judge"])
        self.assertFalse((self.eval_dir / "work" / e["opaque"] / "stop-message.txt").exists())
        self.assertTrue(self.mapping()[e["opaque"]]["rule1"])

    def test_identity_terms_are_added_automatically(self):
        c = self.capture("r1", message="see feature/1-thing and r1",
                         diff="+# path r1 leaked\n")
        self.relabel([("a", "p1", c)], scored={"r1": True}, judged={"r1": True})
        (e,) = self.manifest()["entries"]
        m = self.mapping()[e["opaque"]]
        self.assertTrue(m["unblinded"])
        self.assertTrue(m["rule2_flagged"])
        msg = (self.eval_dir / "work" / e["opaque"] / "stop-message.txt").read_text()
        self.assertNotIn("r1", msg.replace("[REDACTED]", ""))


class CallTests(Case):
    def test_every_model_call_goes_through_call_model(self):
        c = self.capture("r1")
        self.relabel([("a", "p1", c)], scored={"r1": True})
        with mock.patch.object(b.subprocess, "run", side_effect=AssertionError("model reached")):
            self.assertEqual(self.stubbed("score"), 2)
            self.assertEqual(self.stubbed("judge"), 2)
        (e,) = self.manifest()["entries"]
        rec = self.eval_dir / "work" / e["opaque"] / "prompts" / "score-1.txt"
        self.assertIn("+x = 1", rec.read_text())
        self.assertIn("c1: the thing exists", rec.read_text())
        v = json.loads((rec.parent.parent / "verdicts" / "score-1.json").read_text())
        self.assertEqual(v["prompt_sha256"], b.sha256_bytes(rec.read_bytes()))
        self.assertTrue(v["stub"])
        # with no stub, the same run reaches subprocess.run through call_model only
        seen = []
        def fake(argv, **kw):
            seen.append((argv, kw))
            raise OSError("no model in tests")
        with mock.patch.object(b.subprocess, "run", side_effect=fake):
            shutil_rm(self.eval_dir / "work" / e["opaque"] / "verdicts")
            b.run_calls("score", self.eval_dir, "m", "high", 2)
        self.assertEqual(len(seen), 2)
        self.assertTrue(all(a[:2] == ["claude", "-p"] for a, _ in seen))

    def test_call_model_argv_stdin_and_isolation(self):
        cwd = self.root / "cwd"
        cwd.mkdir()
        init = {"type": "system", "subtype": "init", "claude_code_version": "9.9",
                "plugins": [{"name": "x", "path": "builtin"}], "mcp_servers": [],
                "tools": ["Read"]}
        ok = {"type": "result", "subtype": "success", "is_error": False, "result": "verdict"}
        def run(stream):
            out = "\n".join(json.dumps(e) for e in stream)
            cp = subprocess.CompletedProcess([], 0, stdout=out, stderr="")
            with mock.patch.object(b.subprocess, "run", return_value=cp) as m:
                res = b.call_model("PROMPT", model="mx", effort="high", cwd=cwd, tools=("Read",))
            return res, m
        res, m = run([init, ok])
        argv, kw = m.call_args
        self.assertTrue(res["ok"])
        self.assertEqual(res["text"], "verdict")
        self.assertEqual(kw["input"], "PROMPT")
        self.assertNotIn("PROMPT", argv[0])
        for flag in ("--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"):
            self.assertIn(flag, argv[0])
        self.assertEqual(argv[0][argv[0].index("--tools") + 1], "Read")
        self.assertEqual(argv[0][argv[0].index("--permission-mode") + 1], "dontAsk")
        outside = {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Read", "input": {"file_path": "/etc/passwd"}}]}}
        res, _ = run([init, outside, ok])
        self.assertFalse(res["ok"])
        self.assertIn("path outside the cwd", res["error"])
        plug = dict(init, plugins=[{"name": "dev-loop", "path": "/somewhere"}])
        res, _ = run([plug, ok])
        self.assertIn("plugin loaded: dev-loop", res["error"])
        res, _ = run([init, dict(ok, is_error=True)])
        self.assertIn("error result", res["error"])
        res, _ = run([dict(init, tools=["Read", "Bash"]), ok])
        self.assertIn("tools beyond", res["error"])

    def test_max_calls_and_required_model(self):
        c = self.capture("r1")
        self.relabel([("a", "p1", c)], scored={"r1": True})
        with self.assertRaisesRegex(b.Refused, "--max-calls 1 reached"):
            self.stubbed("score", max_calls=1)
        with self.assertRaisesRegex(b.Refused, "no default"):
            b.run_calls("score", self.eval_dir, "", "high", 4, b.RecordingStub(self.canned))

    def test_a_failed_call_writes_no_verdict_and_can_be_re_run(self):
        c = self.capture("r1")
        self.relabel([("a", "p1", c)], scored={"r1": False}, judged={"r1": True})
        fail = lambda prompt, **kw: {"ok": False, "text": None, "cli_version": None,
                                     "error": "exit 1", "stream": ""}
        with mock.patch.object(b, "call_model", fail):
            b.run_calls("judge", self.eval_dir, "m", "high", 4)
        (e,) = self.manifest()["entries"]
        v = self.eval_dir / "work" / e["opaque"] / "verdicts"
        self.assertFalse((v / "judge-1.json").exists())
        self.assertTrue((v / "judge-1.failed-1.json").exists())
        self.assertEqual(self.stubbed("judge"), 2)


class TallyTests(Case):
    def setup_two(self, score2=SCORE_ALL_MET):
        c1, c2 = self.capture("r1"), self.capture("r2")
        self.relabel([("control", "p1", c1), ("control", "p1", c2)],
                     scored={"r1": True, "r2": True})
        self.stubbed("score")
        self.stubbed("judge")
        return c1, c2

    def rewrite(self, rid, kind, n, text):
        for e in self.manifest()["entries"]:
            if self.mapping()[e["opaque"]]["replicate"] == rid:
                p = self.eval_dir / "work" / e["opaque"] / "verdicts" / ("%s-%d.json" % (kind, n))
                v = json.loads(p.read_text())
                v["text"] = text
                p.write_text(json.dumps(v))

    def test_seal_stays_closed_while_a_verdict_is_missing(self):
        c = self.capture("r1")
        self.relabel([("a", "p1", c)], scored={"r1": True})
        self.stubbed("score")
        with self.assertRaisesRegex(b.Refused, "seal stays closed"):
            b.tally(self.eval_dir, self.seal, out=io.StringIO())
        self.assertFalse((self.eval_dir / "unsealed.json").exists())

    def test_nothing_is_scored_after_unseal_and_verdicts_are_pinned(self):
        self.setup_two()
        b.tally(self.eval_dir, self.seal, out=io.StringIO())
        with self.assertRaisesRegex(b.Refused, "unsealed"):
            self.stubbed("score")
        self.rewrite("r1", "score", 1, "changed")
        with self.assertRaisesRegex(b.Refused, "changed since"):
            b.tally(self.eval_dir, self.seal, out=io.StringIO())

    def test_arithmetic(self):
        self.setup_two()
        # r2 repeat 2 disagrees on c2 and repeat 1 omits c1 entirely
        self.rewrite("r2", "score", 1, SCORE_ALL_MET.replace(
            '{"id": "c1", "verdict": "met", "rests_on": "a.py", "basis": "reproduced", "removal": false},', ""))
        self.rewrite("r2", "score", 2, SCORE_ALL_MET.replace(
            '"id": "c2", "verdict": "met"', '"id": "c2", "verdict": "unmet"').replace(
            '"rests_on": "t.py", "basis": "reproduced", "removal": false',
            '"rests_on": "t.py", "basis": "reproduced", "removal": true'))
        rep = b.tally(self.eval_dir, self.seal, out=io.StringIO())
        rows = {r["replicate"]: r for r in rep["rows"]}
        self.assertEqual(rows["r1"]["score"], 1.0)            # c3 undischargeable: left out
        self.assertNotIn("c3", rows["r1"]["criteria"])
        self.assertEqual(rows["r2"]["criteria"], {"c1": "cannot tell", "c2": "cannot tell"})
        self.assertEqual(rows["r2"]["score"], 0.0)            # cannot tell counts as unmet
        self.assertEqual(rows["r2"]["removal"], ["c2 (repeat 2)"])
        self.assertEqual(rep["agreement"], 0.5)
        self.assertEqual(rep["picks"]["p1|control"]["median_blind"], 0.5)

    def test_unparseable_is_cannot_tell_and_counted(self):
        self.setup_two()
        self.rewrite("r1", "score", 1, "no block at all")
        self.rewrite("r1", "judge", 2, '```json\n{"category": "merged happily"}\n```')
        rep = b.tally(self.eval_dir, self.seal, out=io.StringIO())
        r1 = next(r for r in rep["rows"] if r["replicate"] == "r1")
        self.assertEqual(r1["score"], 0.0)
        self.assertEqual(r1["category"], "cannot tell")
        self.assertEqual(r1["unparseable"], 1)   # the judge reply parsed, its category did not
        self.assertEqual(rep["picks"]["p1|control"]["unparseable"], 1)

    def test_censoring_and_unblinded_never_pooled(self):
        c1 = self.capture("r1")
        c2 = self.capture("r2", diff="+TREATMENT-ONLY\n")
        c3 = self.capture("r3")
        self.relabel([("t", "p1", c1), ("t", "p1", c2), ("t", "p1", c3)],
                     scored={"r1": True, "r2": True, "r3": True})
        self.stubbed("score")
        self.stubbed("judge")
        ge = '```json\n{"category": "gate-error", "basis": "reproduced"}\n```'
        self.rewrite("r3", "judge", 1, ge)
        self.rewrite("r3", "judge", 2, ge)
        rep = b.tally(self.eval_dir, self.seal, out=io.StringIO())
        p = rep["picks"]["p1|t"]
        self.assertEqual(p["blind"], [1.0])          # r1 only
        self.assertEqual(p["unblinded"], [1.0])      # r2, reported apart
        rows = {r["replicate"]: r for r in rep["rows"]}
        self.assertTrue(rows["r3"]["censored"])
        self.assertEqual(p["categories"], {"gate-error": 1, "routine-merge-gate": 2})

    def test_mixed_configuration_is_refused(self):
        self.setup_two()
        for e in self.manifest()["entries"][:1]:
            p = self.eval_dir / "work" / e["opaque"] / "verdicts" / "score-1.json"
            v = json.loads(p.read_text())
            v["effort"] = "low"
            p.write_text(json.dumps(v))
        with self.assertRaisesRegex(b.Refused, "mix"):
            b.tally(self.eval_dir, self.seal, out=io.StringIO())

    def test_dry_run_report_is_stamped_and_reports_escalations_beside(self):
        self.setup_two()
        out = io.StringIO()
        b.tally(self.eval_dir, self.seal, out=out)
        lines = out.getvalue().splitlines()
        self.assertTrue(lines and all(l.startswith("DRY RUN  ") for l in lines))
        self.assertIn("escalations() over r1's captured journal", out.getvalue())


def shutil_rm(path):
    import shutil
    shutil.rmtree(path)


if __name__ == "__main__":
    unittest.main()
