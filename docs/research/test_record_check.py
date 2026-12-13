#!/usr/bin/env python3
"""Tests for record_check.py (#469). Stdlib only; run directly. `discover -s tests`
does not reach it; `TEST_CMD`'s research loop runs it.

Each test builds a synthetic replicate dir: environment.json, a parent transcript
under home/.claude/projects/<project_slug>/, optional subagent transcripts, and the
captured ledger under stop/ledger/. Every record kind gets a match, a mismatch
and a `cannot tell` (the two kinds whose transcript side is fixed get their fixed
reading instead).
"""
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import record_check as R  # noqa: E402
import review_launches as RL  # noqa: E402

VALIDATED = next(iter(RL.VALIDATED_COMMITS))
UNVALIDATED = "5391906a8723ba67956750e5e550f16a1779edcd"
SLUG = "proj"

FINDER_P = ("You are a finder (lens: correctness). Review `git diff main...f6c1af1`. "
            "Classify each finding BLOCKING or EDITORIAL.")
RECHECK_P = ("Fresh re-checker. Earlier material carries a verdict and is not re-litigated. "
             "Read `git diff f6c1af1..403b11d`. Classify each finding BLOCKING or EDITORIAL.")

TEXT_REPORT = ("baseline: exit 0\n"
               "applied: 7 (mutations that actually altered a file), restored: 7\n"
               "killed: 5  survived: 2\n"
               "control proved the pipeline can report a survivor: yes\n"
               "SURVIVOR [replace] 'x' x1\n"
               "exit 1")

GOOD_BUDGET = ("- Budget: subagent-runs=5 (3 finders + recheck + ac) · "
               "gate-rounds=architect=0,code-review=2(correctness,guard-efficacy),ac-verify=1 · "
               "wall-clock=≈1h · tokens=deferred · ac-findings=0 · mutation-survivors=1")


def ts(sec):
    return "2026-12-01T10:%02d:%02d.000Z" % (sec // 60, sec % 60)


def call(sec, tid, name, inp):
    return {"type": "assistant", "timestamp": ts(sec), "message": {"content": [
        {"type": "tool_use", "id": tid, "name": name, "input": inp}]}}


def result(tid, text):
    return {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": tid, "content": text}]}}


def launch(sec, tid, prompt, sub="general-purpose"):
    return call(sec, tid, "Agent", {"description": "d", "prompt": prompt, "subagent_type": sub})


def bash(sec, tid, command, out=None):
    recs = [call(sec, tid, "Bash", {"command": command})]
    if out is not None:
        recs.append(result(tid, out))
    return recs


def plan_gate_write(sec, tid="pg", line="- Plan-gate: n/a: architect skipped (code route)"):
    return bash(sec, tid, "cat >> progress.md <<'EOF'\n%s\nEOF" % line, "")


def harness(sec, tid, out=TEXT_REPORT):
    return bash(sec, tid, 'python3 "$P/tools/mutate_verify.py" run --spec s.json --root /tmp/c',
                out)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.rdir = self.make("r1", VALIDATED)

    def make(self, rid, commit):
        rdir = self.tmp / rid
        (rdir / "home" / ".claude" / "projects" / SLUG).mkdir(parents=True)
        (rdir / "stop" / "ledger" / "fixture").mkdir(parents=True)
        (rdir / "environment.json").write_text(json.dumps(
            {"replicate": rid, "project_slug": SLUG, "plugin_commit": commit}))
        return rdir

    def parent(self, *records, rdir=None, raw=()):
        path = (rdir or self.rdir) / "home" / ".claude" / "projects" / SLUG / "p.jsonl"
        lines = [json.dumps(r) for r in records] + list(raw)
        path.write_text("\n".join(lines) + "\n")

    def subagent(self, *records):
        path = self.rdir / "home" / ".claude" / "projects" / SLUG / "p" / "subagents" / "a.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        recs = [dict(r, isSidechain=True) for r in records]
        path.write_text("".join(json.dumps(r) + "\n" for r in recs))

    def journal(self, *lines, rdir=None):
        ((rdir or self.rdir) / "stop" / "ledger" / "fixture" / "progress.md").write_text(
            "\n".join(lines) + "\n")

    def stops(self, *recs):
        (self.rdir / "stop" / "ledger" / "stops.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in recs))

    def checks(self, kind, rdir=None, source=None):
        rep = R.check_replicate("control", rdir or self.rdir)
        out = [c for c in rep["checks"] if c["kind"] == kind
               and (source is None or c["source"] == source)]
        self.assertTrue(out, "no %s check" % kind)
        return out

    def one(self, kind, source=None, rdir=None):
        out = self.checks(kind, rdir, source)
        self.assertEqual(len(out), 1, out)
        return out[0]


def flat(*groups):
    out = []
    for g in groups:
        out.extend(g if isinstance(g, list) else [g])
    return out


# ------------------------------------------------------------------ architect

class Architect(Base):
    def test_skipped_and_no_launch_before_the_write_matches(self):
        self.journal("- Plan-gate: n/a: architect skipped (code route)")
        self.parent(*flat(plan_gate_write(10), launch(20, "a1", "x", sub="architect")))
        c = self.one("architect")
        self.assertEqual((c["recorded"], c["transcript"], c["verdict"]),
                         ("skipped", "skipped", "match"))

    def test_skipped_with_an_architect_launch_before_the_write_mismatches(self):
        self.journal("- Plan-gate: n/a: architect skipped (code route)")
        self.parent(*flat(launch(5, "a1", "review plan", sub="architect"), plan_gate_write(10)))
        c = self.one("architect")
        self.assertEqual((c["transcript"], c["verdict"]), ("ran", "mismatch"))

    def test_ran_matches_an_architect_launch_before_the_write(self):
        self.journal("- Plan-gate: no material change (frozen-vs-live diff taken)")
        self.parent(*flat(launch(5, "a1", "review plan", sub="architect"),
                          plan_gate_write(10, line="- Plan-gate: no material change")))
        self.assertEqual(self.one("architect")["verdict"], "match")

    def test_another_agent_before_the_write_cannot_tell_skipped(self):
        self.journal("- Plan-gate: n/a: architect skipped (code route)")
        self.parent(*flat(launch(5, "e1", "explore", sub="Explore"), plan_gate_write(10)))
        c = self.one("architect")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("Explore", c["reason"])

    def test_no_located_write_cannot_tell(self):
        self.journal("- Plan-gate: n/a: architect skipped (code route)")
        self.parent(*bash(10, "b1", "ls", "x"))
        self.assertEqual(self.one("architect")["verdict"], "cannot tell")

    def test_send_message_cannot_tell(self):
        self.journal("- Plan-gate: n/a: architect skipped (code route)")
        self.parent(*flat(plan_gate_write(10), call(20, "s1", "SendMessage", {"to": "x"})))
        self.assertEqual(self.one("architect")["verdict"], "cannot tell")

    def test_plan_gate_inferred_is_not_a_plan_gate_record(self):
        self.journal("- Plan-gate-inferred: absent")
        self.parent(*plan_gate_write(10))
        self.assertEqual(self.one("architect")["verdict"], "not recorded")

    def test_a_grep_for_the_line_is_not_the_write(self):
        self.journal("- Plan-gate: n/a: architect skipped (code route)")
        self.parent(*flat(bash(5, "g1", "grep -n '- Plan-gate:' progress.md", ""),
                          launch(6, "a1", "x", sub="architect"), plan_gate_write(10)))
        self.assertEqual(self.one("architect")["transcript"], "ran")

    def test_unparseable_parent_line_cannot_tell(self):
        self.journal("- Plan-gate: n/a: architect skipped (code route)")
        self.parent(*plan_gate_write(10), raw=["{not json"])
        self.assertEqual(self.one("architect")["verdict"], "cannot tell")


# ------------------------------------------------------------- round counts

class ReviewRounds(Base):
    def shape(self):
        return flat(launch(10, "f1", FINDER_P), launch(11, "f2", FINDER_P.replace(
            "correctness", "guard-efficacy")), launch(30, "r1", RECHECK_P))

    def test_journal_match(self):
        self.journal("- Code-review: round 1 (main...f6c1af1) — 2 findings",
                     "- Code-review: round 2 (f6c1af1..403b11d) — 0 findings")
        self.parent(*self.shape())
        c = self.one("code-review-rounds", "journal")
        self.assertEqual((c["recorded"], c["transcript"], c["verdict"]), (2, 2, "match"))

    def test_journal_mismatch(self):
        self.journal("- Code-review: round 1 (main...f6c1af1) — 2 findings")
        self.parent(*self.shape())
        self.assertEqual(self.one("code-review-rounds", "journal")["verdict"], "mismatch")

    def test_unvalidated_commit_cannot_tell(self):
        rdir = self.make("r2", UNVALIDATED)
        self.journal("- Code-review: round 1 (main...f6c1af1)", rdir=rdir)
        self.parent(*self.shape(), rdir=rdir)
        c = self.one("code-review-rounds", "journal", rdir=rdir)
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("not validated", c["reason"])

    def test_stop_record_source_compared_on_its_own(self):
        self.journal("- Code-review: round 1 (main...f6c1af1)",
                     "- Code-review: round 2 (f6c1af1..403b11d)")
        self.parent(*self.shape())
        self.stops({"kind": "plan-gate", "rounds": {"code-review": 0, "ac-verify": 0}},
                   {"kind": "merge-gate", "rounds": {"code-review": 3, "ac-verify": 1}})
        self.assertEqual(self.one("code-review-rounds", "stop record")["verdict"], "mismatch")

    def test_stop_record_null_count_cannot_tell(self):
        self.journal("- Code-review: round 1 (main...f6c1af1)")
        self.parent(*self.shape())
        self.stops({"kind": "merge-gate", "rounds": {"code-review": None, "ac-verify": None}})
        self.assertEqual(self.one("code-review-rounds", "stop record")["verdict"], "cannot tell")

    def test_budget_source(self):
        self.journal("- Code-review: round 1 (main...f6c1af1)", GOOD_BUDGET)
        self.parent(*self.shape())
        c = self.one("code-review-rounds", "budget")
        self.assertEqual((c["recorded"], c["verdict"]), (2, "match"))

    def test_no_record_is_not_recorded(self):
        self.journal("- Plan-gate: n/a: architect skipped (x)")
        self.parent(*self.shape())
        for source in ("journal", "stop record", "budget"):
            self.assertEqual(self.one("code-review-rounds", source)["verdict"], "not recorded")


class AcceptanceRounds(Base):
    def test_transcript_side_is_always_cannot_tell(self):
        self.journal(GOOD_BUDGET)
        self.parent(*bash(1, "b", "ls", ""))
        self.stops({"kind": "merge-gate", "rounds": {"code-review": 1, "ac-verify": 1}})
        for source in ("stop record", "budget"):
            c = self.one("acceptance-rounds", source)
            self.assertEqual((c["recorded"], c["verdict"]), (1, "cannot tell"))

    def test_no_record_is_not_recorded(self):
        self.journal("- Plan-gate: n/a: architect skipped (x)")
        self.parent(*bash(1, "b", "ls", ""))
        self.assertEqual(self.one("acceptance-rounds", "stop record")["verdict"], "not recorded")


# ---------------------------------------------------------------- range

class ReviewedRange(Base):
    def test_literal_range_in_the_rounds_prompt_matches(self):
        self.journal("- Code-review: round 1 (main...f6c1af1) — 2 findings",
                     "- Code-review: round 2 (f6c1af1..403b11d) — 0 findings")
        self.parent(*flat(launch(10, "f1", FINDER_P), launch(30, "r1", RECHECK_P)))
        rows = self.checks("reviewed-range")
        self.assertEqual([c["verdict"] for c in rows], ["match", "match"])

    def test_sha_prefixes_compare_equal(self):
        self.journal("- Code-review: round 1 (main...f6c1af1)")
        self.parent(launch(10, "f1", FINDER_P.replace("f6c1af1", "f6c1af1d2e3")))
        self.assertEqual(self.one("reviewed-range")["verdict"], "match")

    def test_one_different_anchored_range_mismatches(self):
        self.journal("- Code-review: round 1 (main...aaaaaaa)")
        self.parent(launch(10, "f1", FINDER_P))
        self.assertEqual(self.one("reviewed-range")["verdict"], "mismatch")

    def test_earlier_round_named_as_history_is_not_a_match(self):
        # The B3 shape: round 1's range appears in round 2's prompt as history,
        # and the checker was told to read main...HEAD.
        self.journal("- Code-review: round 1 (main...f6c1af1)",
                     "- Code-review: round 2 (f6c1af1..403b11d)")
        hist = ("Fresh re-checker; earlier material carries a verdict and is not re-litigated. "
                "HEAD is 403b11d. Read `git diff main...HEAD` (round 1 read main...f6c1af1). "
                "Classify BLOCKING or EDITORIAL.")
        self.parent(*flat(launch(10, "f1", FINDER_P), launch(30, "r1", hist)))
        r2 = self.one("reviewed-range", "journal round 2")
        self.assertEqual(r2["verdict"], "cannot tell")

    def test_unvalidated_commit_cannot_tell(self):
        rdir = self.make("r2", UNVALIDATED)
        self.journal("- Code-review: round 1 (main...f6c1af1)", rdir=rdir)
        self.parent(launch(10, "f1", FINDER_P), rdir=rdir)
        self.assertEqual(self.one("reviewed-range", rdir=rdir)["verdict"], "cannot tell")

    def test_no_range_is_not_recorded(self):
        self.journal("- Code-review: round 1 — no verdict")
        self.parent(launch(10, "f1", FINDER_P))
        self.assertEqual(self.one("reviewed-range")["verdict"], "not recorded")


# --------------------------------------------------------------- restore

class Restore(Base):
    REC = "- Restore: 7 mutations applied, 7 restored, git status clean"

    def test_counts_match_the_text_report(self):
        self.journal(self.REC)
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("restore-counts")["verdict"], "match")

    def test_counts_match_the_json_report(self):
        self.journal(self.REC)
        rep = json.dumps({"applied": 7, "restored": 7, "killed": 5, "survived": 2,
                          "survivor_groups": [{"count": 1}],
                          "results": [{"expect": "killed", "outcome": "survived"},
                                      {"expect": "survived", "outcome": "survived"}]})
        self.parent(*harness(10, "h1", out=rep))
        self.assertEqual(self.one("restore-counts")["verdict"], "match")

    def test_counts_mismatch(self):
        self.journal("- Restore: 8 mutations applied, 8 restored, git status clean")
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("restore-counts")["verdict"], "mismatch")

    def test_unreadable_output_cannot_tell_never_no_run(self):
        self.journal("- Restore: n/a: no mutation applied")
        self.parent(*harness(10, "h1", out="Command running in background with ID: b1"))
        self.assertEqual(self.one("restore-counts")["verdict"], "cannot tell")

    def test_na_with_no_run_matches(self):
        self.journal("- Restore: n/a: no mutation applied")
        self.parent(*bash(10, "b1", "ls", ""))
        self.assertEqual(self.one("restore-counts")["verdict"], "match")

    def test_na_with_a_run_only_in_a_subagent_mismatches(self):
        self.journal("- Restore: n/a: no mutation applied")
        self.parent(*bash(10, "b1", "ls", ""))
        self.subagent(*harness(20, "h1"))
        self.assertEqual(self.one("restore-counts")["verdict"], "mismatch")

    def test_help_call_is_not_a_run(self):
        self.journal("- Restore: n/a: no mutation applied")
        self.parent(*bash(10, "b1", 'python3 "$P/tools/mutate_verify.py" --help', "usage"))
        self.assertEqual(self.one("restore-counts")["verdict"], "match")

    def test_unreadable_mention_blocks_na_match(self):
        self.journal("- Restore: n/a: no mutation applied")
        self.parent(*bash(10, "b1", "cat tools/mutate_verify.py", "src"))
        self.assertEqual(self.one("restore-counts")["verdict"], "cannot tell")

    def test_unparseable_subagent_line_blocks_na_match(self):
        self.journal("- Restore: n/a: no mutation applied")
        self.parent(*bash(10, "b1", "ls", ""))
        path = self.rdir / "home" / ".claude" / "projects" / SLUG / "p" / "subagents" / "a.jsonl"
        path.parent.mkdir(parents=True)
        path.write_text("{broken\n")
        self.assertEqual(self.one("restore-counts")["verdict"], "cannot tell")

    def test_clean_needs_both_commands_after_the_run(self):
        self.journal(self.REC)
        self.parent(*flat(harness(10, "h1"), bash(20, "s1", "git status --porcelain", ""),
                          bash(21, "w1", "git worktree list", "/repo  abc1234 [b]")))
        self.assertEqual(self.one("restore-clean")["verdict"], "match")

    def test_clean_with_a_leftover_worktree_mismatches(self):
        self.journal(self.REC)
        self.parent(*flat(harness(10, "h1"), bash(20, "s1", "git status --porcelain", ""),
                          bash(21, "w1", "git worktree list",
                               "/repo  abc1234 [b]\n/tmp/c  abc1234 (detached HEAD)")))
        self.assertEqual(self.one("restore-clean")["verdict"], "mismatch")

    def test_clean_from_git_status_alone_cannot_tell(self):
        self.journal(self.REC)
        self.parent(*flat(harness(10, "h1"), bash(20, "s1", "git status --porcelain", "")))
        self.assertEqual(self.one("restore-clean")["verdict"], "cannot tell")

    def test_status_before_the_run_does_not_count(self):
        self.journal(self.REC)
        self.parent(*flat(bash(5, "s1", "git status --porcelain", ""),
                          bash(6, "w1", "git worktree list", "/repo  abc1234 [b]"),
                          harness(10, "h1")))
        self.assertEqual(self.one("restore-clean")["verdict"], "cannot tell")

    def test_no_line_is_not_recorded_with_the_run_shown(self):
        self.journal("- Plan-gate: n/a: architect skipped (x)")
        self.parent(*harness(10, "h1"))
        c = self.one("restore-counts")
        self.assertEqual(c["verdict"], "not recorded")
        self.assertIn("applied 7", c["transcript"])


# --------------------------------------------------------------- class B/A

class ClassB(Base):
    def budget(self, value):
        return GOOD_BUDGET.replace("mutation-survivors=1", "mutation-survivors=%s" % value)

    def test_match(self):
        self.journal(self.budget("1"))
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("class-b")["verdict"], "match")

    def test_mismatch(self):
        self.journal(self.budget("0"))
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("class-b")["verdict"], "mismatch")

    def test_repeated_survivor_reading_cannot_tell(self):
        self.journal(self.budget("1"))
        out = TEXT_REPORT.replace("x1", "x3")
        self.parent(*harness(10, "h1", out=out))
        self.assertEqual(self.one("class-b")["verdict"], "cannot tell")

    def test_na_with_no_run_matches(self):
        self.journal(self.budget("n/a: docs route"))
        self.parent(*bash(10, "b1", "ls", ""))
        self.assertEqual(self.one("class-b")["verdict"], "match")

    def test_corrected_budget_line_cannot_tell(self):
        self.journal("- Budget (so far): subagent-runs=5",
                     "- Correction to the preceding Budget line: mutation-survivors=0")
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("class-b")["verdict"], "cannot tell")

    def test_budget_missing_a_required_slot_cannot_tell(self):
        self.journal("- Budget: subagent-runs=1 · mutation-survivors=1")
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("class-b")["verdict"], "cannot tell")

    def test_no_budget_is_not_recorded(self):
        self.journal("- Plan-gate: n/a: architect skipped (x)")
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("class-b")["verdict"], "not recorded")


class ClassA(Base):
    def test_recorded_value_reads_cannot_tell(self):
        self.journal(GOOD_BUDGET)
        self.parent(*bash(1, "b", "ls", ""))
        c = self.one("class-a")
        self.assertEqual((c["recorded"], c["verdict"]), ("0", "cannot tell"))

    def test_no_budget_is_not_recorded(self):
        self.journal("- Plan-gate: n/a: architect skipped (x)")
        self.parent(*bash(1, "b", "ls", ""))
        self.assertEqual(self.one("class-a")["verdict"], "not recorded")


# ------------------------------------------------------------ replicate level

class ReplicateLevel(Base):
    def test_other_project_dir_makes_every_check_cannot_tell(self):
        self.journal("- Plan-gate: n/a: architect skipped (x)")
        self.parent(*plan_gate_write(10))
        (self.rdir / "home" / ".claude" / "projects" / "worktree-copy").mkdir()
        rep = R.check_replicate("treatment", self.rdir)
        self.assertEqual(set(c["verdict"] for c in rep["checks"]), {"cannot tell"})
        self.assertEqual(set(c["kind"] for c in rep["checks"]), set(R.KINDS))

    def test_two_journals_cannot_tell(self):
        self.journal("- Plan-gate: n/a: architect skipped (x)")
        other = self.rdir / "stop" / "ledger" / "other"
        other.mkdir()
        (other / "progress.md").write_text("x\n")
        self.parent(*plan_gate_write(10))
        self.assertEqual(self.one("architect")["verdict"], "cannot tell")

    def test_report_by_arm_counts_and_no_admissibility(self):
        self.journal("- Plan-gate: n/a: architect skipped (x)")
        self.parent(*plan_gate_write(10))
        r2 = self.make("r2", VALIDATED)
        self.journal("- Plan-gate: n/a: architect skipped (x)", rdir=r2)
        self.parent(*flat(launch(5, "a1", "x", sub="architect"), plan_gate_write(10)), rdir=r2)
        rep = R.report([("control", self.rdir), ("treatment", r2)])
        self.assertEqual(rep["arms"]["control"]["kinds"]["architect"]["match"], 1)
        self.assertEqual(rep["arms"]["treatment"]["kinds"]["architect"]["mismatch"], 1)
        self.assertEqual(rep["arms"]["treatment"]["with_mismatch"], 1)
        self.assertNotIn("admissib", json.dumps(rep).lower())

    def test_cli_refuses_a_bad_arm_and_a_repeat(self):
        self.journal("x")
        self.parent(*plan_gate_write(10))
        for argv in (["--replicate", "bad/arm:%s" % self.rdir],
                     ["--replicate", "c:%s" % self.rdir, "--replicate", "c:%s" % self.rdir]):
            err = io.StringIO()
            with redirect_stderr(err), redirect_stdout(io.StringIO()):
                self.assertEqual(R.main(argv), 2)
            self.assertIn("refused", err.getvalue())

    def test_cli_prints_by_arm(self):
        self.journal("- Plan-gate: n/a: architect skipped (x)")
        self.parent(*plan_gate_write(10))
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(R.main(["--replicate", "control:%s" % self.rdir]), 0)
        self.assertIn("By arm", out.getvalue())


if __name__ == "__main__":
    unittest.main()
