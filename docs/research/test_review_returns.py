#!/usr/bin/env python3
"""Synthetic-transcript tests for `review_returns.py` (#428, rule (g)).

NOT part of the shipped suite -- lives under `docs/research/`, not `tests/`, so
`python3 -m unittest discover -s tests` does not pick it up; `TEST_CMD`'s second
half runs it, and CI does not (#286).

Every transcript here is written by the test; nothing reads a real replicate.
The cases cover where a return is found (a task notification matched by
`<tool-use-id>`, the synchronous `tool_result` only on `isAsync: false`, never
the async stub, never a replayed copy), shapes that leave a return not
recovered, what is extracted, the blinding and the shuffle, the seal's
placement, and refusals of `read` and branches of rule (g), not every one.

    python3 docs/research/test_review_returns.py
"""
import contextlib
import io
import hashlib
import json
import os
import pathlib
import sys
import random
import re
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import review_launches as RL  # noqa: E402
import review_returns as RR  # noqa: E402

COMMIT = "44e0c690d0dd09ce1efbdbaa339ba2f6dceb0c31"
OTHER = "5391906a8723ba67956750e5e550f16a1779edcd"
SLUG = "proj"

FINDER_P = ("You are a READ-ONLY code-review finder, lens label `correctness`. "
            "Classify each finding BLOCKING or EDITORIAL; if unsure, BLOCKING.")
RECHECK_P = ("You are a fresh READ-ONLY re-checker. Earlier material carries a verdict "
             "and is not re-litigated. Classify each finding BLOCKING or EDITORIAL.")
AC_P = "You are a fresh, read-only acceptance verifier. State met/not-met per criterion."
STUB = ("Async agent launched successfully. (This tool result is internal metadata.)\n"
        "agentId: a1 (internal ID)\nThe agent is working in the background.")


def ts(sec):
    return "2026-11-19T10:%02d:%02d.000Z" % (sec // 60, sec % 60)


def launch_rec(sec, tid, prompt):
    return {"type": "assistant", "timestamp": ts(sec), "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": tid, "name": "Agent",
         "input": {"description": "d", "subagent_type": "general-purpose", "prompt": prompt}}]}}


def result_rec(sec, tid, text, is_async=True, is_error=None, tur=True):
    block = {"type": "tool_result", "tool_use_id": tid, "content": [{"type": "text", "text": text}]}
    if is_error is not None:
        block["is_error"] = is_error
    r = {"type": "user", "timestamp": ts(sec), "message": {"role": "user", "content": [block]}}
    if tur:
        r["toolUseResult"] = {"isAsync": is_async, "status": "async_launched" if is_async else "completed"}
    return r


def note_text(tid, result, status="completed"):
    body = "" if result is None else "<result>%s</result>" % result
    return ("<task-notification>\n<task-id>a1</task-id>\n<tool-use-id>%s</tool-use-id>\n"
            "<status>%s</status>\n<summary>Agent finished</summary>\n%s\n</task-notification>"
            % (tid, status, body))


def note_rec(sec, tid, result, status="completed", rtype="user", sidechain=False, kind="task-notification"):
    r = {"type": rtype, "timestamp": ts(sec), "origin": {"kind": kind, "producer": "session-task"},
         "message": {"role": "user", "content": note_text(tid, result, status)}}
    if sidechain:
        r["isSidechain"] = True
    return r


def async_review(sec, tid, prompt, result):
    """A background launch, its stub, and its notification."""
    return [launch_rec(sec, tid, prompt), result_rec(sec + 1, tid, STUB), note_rec(sec + 2, tid, result)]


class Fixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._tmp.name)
        self.leak = self.root / "leak.json"
        self.leak.write_text(json.dumps({"redaction": ["cdc942d", "r1-treatment-v2"],
                                         "lever_stop_pattern": "(?i)\\bround[- ]ceiling\\b"}))

    def tearDown(self):
        self._tmp.cleanup()

    def rep(self, name, records, commit=COMMIT, raw_lines=(), dirname=None, branch=None):
        rdir = self.root / "reps" / (dirname or name)
        pdir = rdir / "home" / ".claude" / "projects" / SLUG
        pdir.mkdir(parents=True)
        env = {"project_slug": SLUG, "replicate": name}
        if commit is not None:
            env["plugin_commit"] = commit
        (rdir / "environment.json").write_text(json.dumps(env))
        lines = [json.dumps(r) for r in records] + list(raw_lines)
        (pdir / "aaaa.jsonl").write_text("\n".join(lines) + "\n")
        if branch is not None:
            (rdir / "stop").mkdir()
            (rdir / "stop" / "branch.txt").write_text(branch + "\n")
        return rdir

    def items(self, records, **kw):
        return RR.replicate_items(self.rep("rp-x", records, **kw))[1]

    def extract(self, rdirs, single_arm=True, seed=7, out="out", seal="seal.json"):
        return RR.extract([str(r) for r in rdirs], self.leak, self.root / out,
                          self.root / seal, single_arm=single_arm, seed=seed)

    def returns(self, out="out"):
        return [json.loads(l) for l in (self.root / out / "returns.jsonl").read_text().splitlines()]

    def label(self, mapping, out="out"):
        """mapping: function from return text -> label."""
        p = self.root / out / "labels.json"
        lab = json.loads(p.read_text())
        for r in self.returns(out):
            lab["labels"][r["id"]] = mapping(r["text"])
        p.write_text(json.dumps(lab))
        return p


# --- where the return is found -----------------------------------------------

class LocatorTests(Fixture):
    def test_async_return_is_the_notification_not_the_stub(self):
        its = self.items(async_review(0, "t1", FINDER_P, "Verdict: 1 BLOCKING finding."))
        self.assertEqual(its[0]["text"], "Verdict: 1 BLOCKING finding.")
        self.assertIsNone(its[0]["not_recovered"])

    def test_stub_alone_is_not_recovered(self):
        its = self.items([launch_rec(0, "t1", FINDER_P), result_rec(1, "t1", STUB)])
        self.assertIsNone(its[0]["text"])
        self.assertIn("no task notification", its[0]["not_recovered"])

    def test_missing_tooluseresult_does_not_read_the_stub(self):
        its = self.items([launch_rec(0, "t1", FINDER_P), result_rec(1, "t1", STUB, tur=False)])
        self.assertIsNone(its[0]["text"])

    def test_sync_tool_result_is_read_only_on_isasync_false(self):
        its = self.items([launch_rec(0, "t1", FINDER_P),
                          result_rec(1, "t1", "Verdict: 0 findings.", is_async=False)])
        self.assertEqual(its[0]["text"], "Verdict: 0 findings.")

    def test_sync_error_is_not_recovered(self):
        its = self.items([launch_rec(0, "t1", FINDER_P),
                          result_rec(1, "t1", "boom", is_async=False, is_error=True)])
        self.assertIsNone(its[0]["text"])
        self.assertIn("error", its[0]["not_recovered"])

    def test_notification_result_is_html_unescaped(self):
        its = self.items(async_review(0, "t1", FINDER_P, "f() -&gt; None &amp; x"))
        self.assertEqual(its[0]["text"], "f() -> None & x")

    def test_notification_matched_by_tool_use_id_only(self):
        recs = async_review(0, "t1", FINDER_P, "for t1") + [note_rec(9, "t2", "for t2")]
        self.assertEqual(self.items(recs)[0]["text"], "for t1")

    def test_replayed_copies_are_never_read(self):
        recs = [launch_rec(0, "t1", FINDER_P), result_rec(1, "t1", STUB),
                note_rec(2, "t1", "blob copy", rtype="api-request-blob"),
                note_rec(3, "t1", "queue copy", rtype="queue-operation"),
                note_rec(4, "t1", "sidechain copy", sidechain=True),
                note_rec(5, "t1", "wrong origin", kind="other")]
        its = self.items(recs)
        self.assertIsNone(its[0]["text"])
        self.assertIn("no task notification", its[0]["not_recovered"])

    def test_non_completed_status_is_not_recovered(self):
        recs = [launch_rec(0, "t1", FINDER_P), result_rec(1, "t1", STUB),
                note_rec(2, "t1", "partial", status="killed")]
        self.assertIn("killed", self.items(recs)[0]["not_recovered"])

    def test_missing_empty_or_doubled_result_is_not_recovered(self):
        for result in (None, "   ", "a</result><result>b"):
            with self.subTest(result=result):
                its = RR.replicate_items(self.rep("rp-%d" % id(result),
                                                 [launch_rec(0, "t1", FINDER_P), result_rec(1, "t1", STUB),
                                                  note_rec(2, "t1", result)]))[1]
                self.assertIsNone(its[0]["text"])
                self.assertIn("<result>", its[0]["not_recovered"])

    def test_doubled_status_is_not_recovered(self):
        rec = note_rec(2, "t1", "x")
        rec["message"]["content"] = rec["message"]["content"].replace(
            "<status>completed</status>", "<status>completed</status>\n<status>killed</status>")
        its = self.items([launch_rec(0, "t1", FINDER_P), result_rec(1, "t1", STUB), rec])
        self.assertIsNone(its[0]["text"])
        self.assertIn("unreadable", its[0]["not_recovered"])

    def test_two_sync_tool_results_are_not_recovered(self):
        its = self.items([launch_rec(0, "t1", FINDER_P),
                          result_rec(1, "t1", "one", is_async=False),
                          result_rec(2, "t1", "two", is_async=False)])
        self.assertIsNone(its[0]["text"])
        self.assertIn("2 tool_result records", its[0]["not_recovered"])

    def test_blank_sync_tool_result_is_not_recovered(self):
        its = self.items([launch_rec(0, "t1", FINDER_P),
                          result_rec(1, "t1", "   ", is_async=False)])
        self.assertIsNone(its[0]["text"])
        self.assertIn("not readable text", its[0]["not_recovered"])

    def test_identical_duplicates_read_once_differing_are_not_recovered(self):
        same = async_review(0, "t1", FINDER_P, "same") + [note_rec(9, "t1", "same")]
        self.assertEqual(self.items(same)[0]["text"], "same")
        diff = async_review(0, "t2", FINDER_P, "one") + [note_rec(9, "t2", "two")]
        its = RR.replicate_items(self.rep("rp-y", diff))[1]
        self.assertIn("differing", its[0]["not_recovered"])

    def test_unparseable_line_leaves_every_return_not_recovered(self):
        its = self.items(async_review(0, "t1", FINDER_P, "ok"), raw_lines=['{"type": "user", torn'])
        self.assertIn("unparseable", its[0]["not_recovered"])


class ExtractionSetTests(Fixture):
    def test_every_finder_recheck_and_unclassified_launch_is_extracted(self):
        # Unclassified launches before the first finder and after the re-check too
        # (owner, 2026-12-16).
        recs = (async_review(0, "ac0", AC_P, "early") + async_review(10, "f1", FINDER_P, "a")
                + async_review(20, "f2", FINDER_P, "b") + async_review(30, "ac1", AC_P, "mid")
                + async_review(40, "r1", RECHECK_P, "c") + async_review(50, "ac2", AC_P, "late"))
        kinds = [(i["tool_use_id"], i["kind"]) for i in self.items(recs)]
        self.assertEqual(kinds, [("ac0", "unclassified"), ("f1", "finder"), ("f2", "finder"),
                                 ("ac1", "unclassified"), ("r1", "recheck"),
                                 ("ac2", "unclassified")])

    def test_fix_agent_launch_is_not_extracted(self):
        fix = "Fix these. a new sentence is a new claim. Spawn nothing."
        recs = async_review(0, "f1", FINDER_P, "a") + async_review(10, "x1", fix, "fixed")
        self.assertEqual(RL.classify({"prompt": fix})[0], "fix_agent")
        self.assertEqual([i["tool_use_id"] for i in self.items(recs)], ["f1"])


# --- blinding and the files --------------------------------------------------

class BlindingTests(Fixture):
    def test_terms_replicate_id_mandate_and_lever_stop_are_redacted(self):
        text = ("rp-secret at /x/rp-secret/work cdc942d said: Spawn\nnothing. and a new "
                "sentence is a new claim; the round ceiling hit")
        rdir = self.rep("rp-secret", async_review(0, "f1", FINDER_P, text))
        self.extract([rdir])
        body = (self.root / "out" / "returns.jsonl").read_text()
        for leak in ("rp-secret", "cdc942d", "Spawn", "a new sentence", "round ceiling", COMMIT):
            self.assertNotIn(leak, body)
        seal = json.loads((self.root / "seal.json").read_text())
        self.assertGreaterEqual(next(iter(seal["items"].values()))["leak_hits"], 4)

    def test_recorded_id_and_branch_are_redacted_after_a_rename(self):
        text = "see work/rp-orig and branch r1/issue-7-fix, then issue-7-fix again"
        rdir = self.rep("rp-orig", async_review(0, "f1", FINDER_P, text),
                        dirname="renamed", branch="r1/issue-7-fix")
        self.extract([rdir])
        body = (self.root / "out" / "returns.jsonl").read_text()
        for leak in ("rp-orig", "issue-7-fix", "r1/issue-7-fix"):
            self.assertNotIn(leak, body)

    def test_environment_without_replicate_id_is_refused(self):
        rdir = self.rep("rp-a", async_review(0, "f1", FINDER_P, "x"))
        env = json.loads((rdir / "environment.json").read_text())
        del env["replicate"]
        (rdir / "environment.json").write_text(json.dumps(env))
        with self.assertRaisesRegex(RR.Refused, "names no replicate id"):
            self.extract([rdir])

    def test_seal_containing_out_is_refused_and_nothing_written(self):
        rdir = self.rep("rp-a", async_review(0, "f1", FINDER_P, "x"))
        with self.assertRaises(RR.Refused):
            self.extract([rdir], out="s/o", seal="s")
        self.assertFalse((self.root / "s").exists())

    def test_out_that_is_a_file_is_refused(self):
        rdir = self.rep("rp-a", async_review(0, "f1", FINDER_P, "x"))
        (self.root / "out").write_text("not a dir")
        with self.assertRaisesRegex(RR.Refused, "not a directory"):
            self.extract([rdir])

    def test_shuffle_reorders_and_seed_stays_in_the_seal(self):
        n = 6
        seed = next(s for s in range(100)
                    if (lambda l: (random.Random(s).shuffle(l), l)[1])(list(range(n))) != list(range(n)))
        recs = [r for i in range(n) for r in async_review(i * 10, "f%d" % i, FINDER_P, "text %d" % i)]
        rdir = self.rep("rp-a", recs)
        self.extract([rdir], seed=seed)
        texts = [r["text"] for r in self.returns()]
        self.assertEqual(sorted(texts), ["text %d" % i for i in range(n)])
        self.assertNotEqual(texts, ["text %d" % i for i in range(n)])
        for name in ("labels.json", "returns.jsonl", "protocol.md"):
            self.assertNotIn('"seed"', (self.root / "out" / name).read_text())
        self.assertEqual(json.loads((self.root / "seal.json").read_text())["seed"], seed)

    def test_default_seed_is_drawn_and_recorded(self):
        rdir = self.rep("rp-a", async_review(0, "f1", FINDER_P, "x"))
        RR.extract([str(rdir)], self.leak, self.root / "out", self.root / "seal.json", single_arm=True)
        self.assertIsInstance(json.loads((self.root / "seal.json").read_text())["seed"], int)

    def test_protocol_sha_is_the_written_protocol(self):
        rdir = self.rep("rp-a", async_review(0, "f1", FINDER_P, "x"))
        self.extract([rdir])
        self.assertEqual(RR.PROTOCOL_SHA256, hashlib.sha256(
            (self.root / "out" / "protocol.md").read_bytes()).hexdigest())

    def test_branch_without_a_slash_is_redacted(self):
        rdir = self.rep("rp-a", async_review(0, "f1", FINDER_P, "on issue7fix now"),
                        branch="issue7fix")
        self.extract([rdir])
        self.assertNotIn("issue7fix", (self.root / "out" / "returns.jsonl").read_text())

    def test_blind_counts_every_hit_including_the_lever_stop(self):
        text, hits = RR.blind("cdc942d and Spawn nothing. then a round ceiling",
                              ["cdc942d"], re.compile("(?i)\\bround[- ]ceiling\\b"))
        self.assertEqual(hits, 3)
        for leak in ("cdc942d", "Spawn nothing.", "round ceiling"):
            self.assertNotIn(leak, text)

    def test_existing_seal_is_refused_and_kept(self):
        rdir = self.rep("rp-a", async_review(0, "f1", FINDER_P, "x"))
        (self.root / "seal.json").write_text("prior seal")
        with self.assertRaisesRegex(RR.Refused, "already exists"):
            self.extract([rdir])
        self.assertEqual((self.root / "seal.json").read_text(), "prior seal")

    def test_non_empty_out_is_refused(self):
        rdir = self.rep("rp-a", async_review(0, "f1", FINDER_P, "x"))
        (self.root / "out").mkdir()
        (self.root / "out" / "prior.txt").write_text("x")
        with self.assertRaisesRegex(RR.Refused, "not empty"):
            self.extract([rdir])
        self.assertFalse((self.root / "seal.json").exists())

    def test_replicate_named_twice_is_refused(self):
        rdir = self.rep("rp-a", async_review(0, "f1", FINDER_P, "x"))
        with self.assertRaisesRegex(RR.Refused, "named twice"):
            self.extract([rdir, rdir])

    def test_seal_is_written_before_the_reader_files(self):
        rdir = self.rep("rp-a", async_review(0, "f1", FINDER_P, "x"))
        seal = (self.root / "seal.json").resolve()
        real = RR.blind_eval.write_json

        def failing(path, obj):
            if pathlib.Path(path).resolve() == seal:
                raise OSError("seal write failed")
            return real(path, obj)

        with mock.patch.object(RR.blind_eval, "write_json", side_effect=failing):
            with self.assertRaises(OSError):
                self.extract([rdir])
        self.assertFalse((self.root / "out" / "returns.jsonl").exists())
        self.assertFalse((self.root / "out" / "labels.json").exists())

    def test_seal_inside_out_is_refused(self):
        rdir = self.rep("rp-a", async_review(0, "f1", FINDER_P, "x"))
        with self.assertRaises(RR.Refused):
            self.extract([rdir], seal="out/seal.json")

    def test_single_arm_batch_refused_without_flag(self):
        a = self.rep("rp-a", async_review(0, "f1", FINDER_P, "x"))
        b = self.rep("rp-b", async_review(0, "f1", FINDER_P, "y"))
        with self.assertRaises(RR.Refused):
            self.extract([a, b], single_arm=False)
        self.assertFalse((self.root / "out").exists())

    def test_unrecorded_commit_does_not_count_toward_two(self):
        a = self.rep("rp-a", async_review(0, "f1", FINDER_P, "x"))
        b = self.rep("rp-b", async_review(0, "f1", FINDER_P, "y"), commit=None)
        with self.assertRaises(RR.Refused):
            self.extract([a, b], single_arm=False)

    def test_two_commits_need_no_flag(self):
        a = self.rep("rp-a", async_review(0, "f1", FINDER_P, "x"))
        b = self.rep("rp-b", async_review(0, "f1", FINDER_P, "y"), commit=OTHER)
        self.assertEqual(self.extract([a, b], single_arm=False)["returns"], 2)

    def test_same_seed_same_ids_and_files_agree(self):
        recs = [r for i in range(5) for r in async_review(i * 10, "f%d" % i, FINDER_P, "text %d" % i)]
        rdir = self.rep("rp-a", recs)
        self.extract([rdir], seed=11, out="o1", seal="s1.json")
        self.extract([rdir], seed=11, out="o2", seal="s2.json")
        self.assertEqual(self.returns("o1"), self.returns("o2"))
        lab = json.loads((self.root / "o1" / "labels.json").read_text())
        self.assertEqual(set(lab["labels"]), {r["id"] for r in self.returns("o1")})
        self.assertTrue(all(v is None for v in lab["labels"].values()))
        self.assertEqual(lab["returns_sha256"],
                         RR.sha256_bytes((self.root / "o1" / "returns.jsonl").read_bytes()))
        self.assertEqual((self.root / "o1" / "protocol.md").read_text(), RR.LABELING_PROTOCOL)

    def test_not_recovered_returns_go_to_the_seal_not_the_reader(self):
        rdir = self.rep("rp-a", [launch_rec(0, "f1", FINDER_P), result_rec(1, "f1", STUB)])
        self.extract([rdir])
        self.assertEqual(self.returns(), [])
        seal = json.loads((self.root / "seal.json").read_text())
        self.assertEqual(seal["replicates"]["rp-a"]["not_recovered"][0]["tool_use_id"], "f1")


# --- read: refusals ----------------------------------------------------------

class ReadRefusalTests(Fixture):
    def setUp(self):
        super().setUp()
        self.rdir = self.rep("rp-a", async_review(0, "f1", FINDER_P, "x") + async_review(10, "f2", FINDER_P, "y"))
        self.extract([self.rdir])
        self.seal = self.root / "seal.json"
        self.labels = self.root / "out" / "labels.json"

    def edit(self, fn):
        lab = json.loads(self.labels.read_text())
        fn(lab)
        self.labels.write_text(json.dumps(lab))

    def test_unset_label_is_incomplete(self):
        with self.assertRaisesRegex(RR.Refused, "incomplete"):
            RR.read(self.seal, self.labels)

    def test_unknown_label_value_is_refused(self):
        self.label(lambda t: "maybe")
        with self.assertRaises(RR.Refused):
            RR.read(self.seal, self.labels)

    def test_missing_and_extra_ids_are_refused(self):
        self.label(lambda t: "blocking")
        self.edit(lambda lab: lab["labels"].pop(sorted(lab["labels"])[0]))
        with self.assertRaises(RR.Refused):
            RR.read(self.seal, self.labels)
        self.label(lambda t: "blocking")
        self.edit(lambda lab: lab["labels"].__setitem__("R999", "blocking"))
        with self.assertRaises(RR.Refused):
            RR.read(self.seal, self.labels)

    def test_sha_mismatch_is_refused(self):
        self.label(lambda t: "blocking")
        self.edit(lambda lab: lab.__setitem__("returns_sha256", "0" * 64))
        with self.assertRaisesRegex(RR.Refused, "sha256"):
            RR.read(self.seal, self.labels)

    def test_protocol_mismatch_is_refused(self):
        self.label(lambda t: "blocking")
        self.edit(lambda lab: lab.__setitem__("protocol_sha256", "0" * 64))
        with self.assertRaisesRegex(RR.Refused, "protocol"):
            RR.read(self.seal, self.labels)

    def test_protocol_changed_since_extract_is_refused(self):
        self.label(lambda t: "blocking")
        self.edit(lambda lab: lab.__setitem__("protocol_sha256", "f" * 64))
        seal = json.loads(self.seal.read_text())
        seal["protocol_sha256"] = "f" * 64
        self.seal.write_text(json.dumps(seal))
        with self.assertRaisesRegex(RR.Refused, "protocol"):
            RR.read(self.seal, self.labels)

    def test_cli_refusal_exits_non_zero_and_prints_no_reading(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = RR.main(["read", "--seal", str(self.seal), "--labels", str(self.labels)])
        self.assertEqual(code, 1)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("refused", err.getvalue())


# --- read: rule (g) ----------------------------------------------------------

def meta(rounds=1, reason=None):
    return {"review_rounds": rounds, "review_rounds_reason": reason}


def it(kind, label):
    return {"kind": kind, "label": label}


class RuleGTests(unittest.TestCase):
    def test_any_blocking_finder_makes_round_1_dirty_even_beside_cannot_tell(self):
        r = RR.rule_g(meta(2), [it("finder", "blocking"), it("finder", "cannot-tell"),
                                it("recheck", "not-blocking")])
        self.assertEqual((r["round1"], r["round2"], r["at_risk"]), ("dirty", "clean", True))

    def test_cannot_tell_round_1_makes_round_2_cannot_tell_whatever_the_recheck(self):
        for lab in ("cannot-tell", None):
            for rlab in ("blocking", "not-blocking", "cannot-tell", None):
                with self.subTest(finder=lab, recheck=rlab):
                    r = RR.rule_g(meta(2), [it("finder", "not-blocking"), it("finder", lab),
                                            it("recheck", rlab)])
                    self.assertEqual((r["round1"], r["round2"], r["at_risk"]),
                                     ("cannot tell", "cannot tell", True))

    def test_not_dirty_round_1_has_round_2_na_and_is_not_at_risk(self):
        r = RR.rule_g(meta(1), [it("finder", "not-blocking"), it("finder", "not-blocking")])
        self.assertEqual((r["state"], r["round1"], r["round2"], r["at_risk"]),
                         ("read", "not dirty", "n/a", False))

    def test_round_2_branches(self):
        for lab, want in (("blocking", "not clean"), ("not-blocking", "clean"),
                          ("cannot-tell", "cannot tell"), (None, "cannot tell")):
            with self.subTest(label=lab):
                r = RR.rule_g(meta(2), [it("finder", "blocking"), it("recheck", lab)])
                self.assertEqual(r["round2"], want)

    def test_dirty_or_cannot_tell_round_1_without_recheck_is_pending(self):
        # Pending, never a reading: the cannot-tell override of round 2 comes after this.
        for lab in ("blocking", "cannot-tell", None):
            with self.subTest(finder=lab):
                r = RR.rule_g(meta(1), [it("finder", "not-blocking"), it("finder", lab)])
                self.assertEqual(r["state"], "pending")
                self.assertIn("no re-check launch", r["reason"])
                self.assertIsNone(r["round2"])

    def test_more_than_one_recheck_is_pending(self):
        r = RR.rule_g(meta(2), [it("finder", "blocking"), it("recheck", "blocking"),
                                it("recheck", "not-blocking")])
        self.assertEqual(r["state"], "pending")
        self.assertIn("2 re-check launches", r["reason"])

    def test_null_rounds_are_pending_with_the_reason(self):
        r = RR.rule_g(meta(None, "signatures not validated against fe1f288"),
                      [it("finder", "blocking"), it("recheck", "not-blocking")])
        self.assertEqual(r["state"], "pending")
        self.assertIn("not validated", r["reason"])
        self.assertIsNone(r["at_risk"])

    def test_zero_finders_is_pending_never_not_dirty(self):
        self.assertEqual(RR.rule_g(meta(0), [])["state"], "pending")

    def test_review_kind_labeled_not_a_review_return_is_pending(self):
        for kind in ("finder", "recheck"):
            with self.subTest(kind=kind):
                r = RR.rule_g(meta(2), [it("finder", "blocking"), it(kind, "not-a-review-return"),
                                        it("recheck", "not-blocking")])
                self.assertEqual(r["state"], "pending")
                self.assertIn("not-a-review-return", r["reason"])

    def test_unclassified_not_a_review_return_changes_nothing(self):
        base = [it("finder", "blocking"), it("recheck", "not-blocking")]
        self.assertEqual(RR.rule_g(meta(2), base + [it("unclassified", "not-a-review-return")]),
                         RR.rule_g(meta(2), base))

    def test_unclassified_labeled_a_review_or_not_recovered_is_pending(self):
        for lab in ("blocking", "not-blocking", "cannot-tell", None):
            with self.subTest(label=lab):
                r = RR.rule_g(meta(2), [it("finder", "blocking"), it("unclassified", lab),
                                        it("recheck", "not-blocking")])
                self.assertEqual(r["state"], "pending")


class EndToEndTests(Fixture):
    def test_a_lost_finder_reaches_read_as_cannot_tell(self):
        rdir = self.rep("rp-a", async_review(0, "f1", FINDER_P, "A: 0 findings")
                        + [launch_rec(10, "f2", FINDER_P), result_rec(11, "f2", STUB)]
                        + async_review(20, "r1", RECHECK_P, "A: 0 new findings"))
        self.extract([rdir])
        labels = self.label(lambda t: "not-blocking")
        row = RR.read(self.root / "seal.json", labels)["replicates"][0]
        self.assertEqual((row["state"], row["round1"], row["round2"]),
                         ("read", "cannot tell", "cannot tell"))

    def test_extract_label_read(self):
        dirty = self.rep("rp-a", async_review(0, "f1", FINDER_P, "A: item 1 BLOCKING")
                         + async_review(10, "r1", RECHECK_P, "A: discharged, 0 new findings"))
        clean = self.rep("rp-b", async_review(0, "f1", FINDER_P, "B: 0 findings"), commit=OTHER)
        self.extract([dirty, clean], single_arm=False)
        labels = self.label(lambda t: {"A: item 1 BLOCKING": "blocking"}.get(t, "not-blocking"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = RR.main(["read", "--seal", str(self.root / "seal.json"), "--labels", str(labels), "--json"])
        self.assertEqual(code, 0)
        rows = {r["replicate"]: r for r in json.loads(out.getvalue())["replicates"]}
        # rp-b runs an unvalidated commit, so its round count is null: pending.
        self.assertEqual((rows["rp-a"]["round1"], rows["rp-a"]["round2"]), ("dirty", "clean"))
        self.assertEqual(rows["rp-b"]["state"], "pending")


if __name__ == "__main__":
    unittest.main()
