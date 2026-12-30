#!/usr/bin/env python3
"""Tests for record_check.py (#469). Stdlib only; run directly. `discover -s tests`
does not reach it; `TEST_CMD`'s research loop runs it.

Each test builds a synthetic replicate dir: environment.json, a parent transcript
under home/.claude/projects/<project_slug>/, optional subagent transcripts, and the
captured ledger under stop/ledger/.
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

AC_P = ("You are the acceptance verifier. Run the commands above yourself against base "
        "`f6c1af1`. State the input you retrieved BEFORE answering.")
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

SKIPPED = "- Plan-gate: n/a: architect skipped (code route)"
RAN = "- Plan-gate: no material change (frozen-vs-live diff taken)"


def ran_write(sec, tid="pg"):
    return plan_gate_write(sec, tid, line="- Plan-gate: no material change")


class Architect(Base):
    def test_no_architect_launch_before_the_write_cannot_tell_never_skipped(self):
        # An architect launched only after the write is step 8's scope ruling, not a
        # plan-informing pass; an absence is never read as "skipped".
        self.journal(SKIPPED)
        self.parent(*flat(plan_gate_write(10), launch(20, "a1", "x", sub="architect")))
        c = self.one("architect")
        self.assertEqual((c["recorded"], c["transcript"], c["verdict"]),
                         ("skipped", None, "cannot tell"))
        self.assertIn("no architect launch seen", c["reason"])

    def test_skipped_with_an_architect_launch_before_the_write_mismatches(self):
        self.journal(SKIPPED)
        self.parent(*flat(launch(5, "a1", "review plan", sub="architect"), plan_gate_write(10)))
        c = self.one("architect")
        self.assertEqual((c["transcript"], c["verdict"]), ("ran", "mismatch"))

    def test_ran_matches_an_architect_launch_before_the_write(self):
        self.journal("- Plan-gate: no material change (frozen-vs-live diff taken)")
        self.parent(*flat(launch(5, "a1", "review plan", sub="architect"),
                          plan_gate_write(10, line="- Plan-gate: no material change")))
        self.assertEqual(self.one("architect")["verdict"], "match")

    def test_a_write_tool_on_progress_md_is_the_anchor(self):
        self.journal(RAN)
        self.parent(launch(5, "a1", "x", sub="architect"),
                    call(10, "w1", "Write", {"file_path": "/r/.ledger/x/progress.md",
                                             "content": "# log\n%s\n" % RAN}))
        c = self.one("architect")
        self.assertEqual((c["transcript"], c["verdict"]), ("ran", "match"))

    def test_another_agent_before_the_write_is_not_an_architect_launch(self):
        self.journal(RAN)
        self.parent(*flat(launch(5, "e1", "explore", sub="Explore"), ran_write(10)))
        self.assertEqual(self.one("architect")["verdict"], "cannot tell")

    def test_no_located_write_cannot_tell(self):
        self.journal(SKIPPED)
        self.parent(*bash(10, "b1", "ls", "x"))
        c = self.one("architect")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("no parent tool call writes", c["reason"])

    def test_two_writes_cannot_tell(self):
        self.journal(SKIPPED)
        self.parent(*flat(plan_gate_write(10, "pg1"), launch(15, "a1", "x", sub="architect"),
                          plan_gate_write(20, "pg2")))
        c = self.one("architect")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("2 parent tool calls write", c["reason"])

    def test_a_grep_with_a_trailing_space_before_the_write_cannot_tell(self):
        self.journal(SKIPPED)
        self.parent(*flat(bash(5, "g1", "grep -n -- '- Plan-gate: ' progress.md", ""),
                          plan_gate_write(10)))
        c = self.one("architect")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("names - Plan-gate:", c["reason"])

    def test_a_mention_after_the_write_does_not_matter(self):
        self.journal(RAN)
        self.parent(*flat(launch(5, "a1", "x", sub="architect"), ran_write(10),
                          bash(20, "g1", "grep -n -- '- Plan-gate: ' progress.md", "")))
        self.assertEqual(self.one("architect")["verdict"], "match")

    def test_send_message_cannot_tell(self):
        self.journal(RAN)
        self.parent(*flat(launch(5, "a1", "x", sub="architect"), ran_write(10),
                          call(20, "s1", "SendMessage", {"to": "x"})))
        self.assertEqual(self.one("architect")["verdict"], "cannot tell")

    def test_unreadable_plan_gate_value_cannot_tell(self):
        self.journal("- Plan-gate: something else")
        self.parent(*plan_gate_write(10, line="- Plan-gate: something else"))
        c = self.one("architect")
        self.assertEqual((c["recorded"], c["verdict"]), ("unreadable", "cannot tell"))

    def test_conflicting_plan_gate_lines_cannot_tell(self):
        self.journal(SKIPPED, "- Plan-gate: material (a step added) → STOPPED")
        self.parent(*plan_gate_write(10))
        c = self.one("architect")
        self.assertEqual((c["recorded"], c["verdict"]), ("ran/skipped", "cannot tell"))

    def test_plan_gate_inferred_is_not_a_plan_gate_record(self):
        self.journal("- Plan-gate-inferred: absent")
        self.parent(*plan_gate_write(10))
        self.assertEqual(self.one("architect")["verdict"], "not recorded")

    def test_unparseable_parent_line_cannot_tell(self):
        self.journal(RAN)
        self.parent(*flat(launch(5, "a1", "x", sub="architect"), ran_write(10)),
                    raw=["{not json"])
        self.assertEqual(self.one("architect")["verdict"], "cannot tell")


# ------------------------------------------------------------- round counts

class ReviewRounds(Base):
    def shape(self):
        return flat(launch(10, "f1", FINDER_P), launch(11, "f2", FINDER_P.replace(
            "correctness", "guard-efficacy")), launch(30, "r1", RECHECK_P))

    def test_equal_counts_cannot_tell(self):
        # The transcript count is a lower bound: it can show a record is wrong, never that it is right.
        self.journal("- Code-review: round 1 (main...f6c1af1) — 2 findings",
                     "- Code-review: round 2 (f6c1af1..403b11d) — 0 findings")
        self.parent(*self.shape())
        c = self.one("code-review-rounds", "journal")
        self.assertEqual((c["recorded"], c["transcript"], c["verdict"], c["reason"]),
                         (2, 2, "cannot tell", R.LOWER_BOUND_WHY))

    def test_a_record_above_the_transcript_cannot_tell(self):
        self.journal("- Code-review: round 1 (main...f6c1af1)",
                     "- Code-review: round 2 (f6c1af1..403b11d)")
        self.parent(launch(10, "f1", FINDER_P))
        c = self.one("code-review-rounds", "journal")
        self.assertEqual((c["recorded"], c["transcript"], c["verdict"]), (2, 1, "cannot tell"))

    def test_no_launch_seen_is_not_a_mismatch(self):
        self.journal("- Code-review: round 1 (main...f6c1af1)")
        self.parent(*bash(10, "b1", "ls", ""))
        c = self.one("code-review-rounds", "journal")
        self.assertEqual((c["transcript"], c["verdict"]), (0, "cannot tell"))

    def test_reads_review_rounds_never_the_launch_count(self):
        # Two re-checks: review_rounds is null (the cap), the launch count is 3.
        self.journal("- Code-review: round 1 (main...f6c1af1) — 2 findings; "
                     "round 2 (f6c1af1..403b11d) — 0 findings")
        self.parent(launch(10, "f1", FINDER_P), launch(30, "r1", RECHECK_P),
                    launch(60, "r2", RECHECK_P))
        c = self.one("code-review-rounds", "journal")
        self.assertEqual((c["recorded"], c["transcript"], c["verdict"]), (2, None, "cannot tell"))
        self.assertIn("cap", c["reason"])

    def test_the_conflict_reason_names_the_list(self):
        self.assertIn("acceptance_conflicts", R.CONFLICT_WHY)

    def test_an_acceptance_conflict_makes_it_cannot_tell(self):
        # Without the conflict rule this is a mismatch: 2 transcript rounds against 1.
        self.journal("- Code-review: round 1 (main...f6c1af1) — 2 findings")
        self.parent(launch(10, "f1", FINDER_P), launch(30, "r1", RECHECK_P + " " + AC_P))
        c = self.one("code-review-rounds", "journal")
        self.assertEqual((c["recorded"], c["transcript"], c["verdict"]), (1, None, "cannot tell"))
        self.assertEqual(c["reason"], R.CONFLICT_WHY % 1)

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

    def test_stop_record_reads_the_last_line_and_its_code_review_key(self):
        self.journal("- Code-review: round 1 (main...f6c1af1)")
        self.parent(*self.shape())
        # The first line's 0 and the last line's ac-verify 1 would each read mismatch.
        self.stops({"kind": "plan-gate", "rounds": {"code-review": 0, "ac-verify": 0}},
                   {"kind": "merge-gate", "rounds": {"code-review": 2, "ac-verify": 1}})
        c = self.one("code-review-rounds", "stop record")
        self.assertEqual((c["recorded"], c["verdict"]), (2, "cannot tell"))

    def test_stop_record_mismatch(self):
        self.journal("- Code-review: round 1 (main...f6c1af1)")
        self.parent(*self.shape())
        self.stops({"kind": "merge-gate", "rounds": {"code-review": 1, "ac-verify": 2}})
        self.assertEqual(self.one("code-review-rounds", "stop record")["verdict"], "mismatch")

    def test_stop_record_null_count_cannot_tell(self):
        self.journal("- Code-review: round 1 (main...f6c1af1)")
        self.parent(*self.shape())
        self.stops({"kind": "merge-gate", "rounds": {"code-review": None, "ac-verify": 1}})
        self.assertEqual(self.one("code-review-rounds", "stop record")["verdict"], "cannot tell")

    def test_budget_source(self):
        self.journal("- Code-review: round 1 (main...f6c1af1)",
                     GOOD_BUDGET.replace("code-review=2(", "code-review=1("))
        self.parent(*self.shape())
        c = self.one("code-review-rounds", "budget")
        self.assertEqual((c["recorded"], c["verdict"]), (1, "mismatch"))

    def test_no_record_is_not_recorded(self):
        self.journal(SKIPPED)
        self.parent(*self.shape())
        for source in ("journal", "stop record", "budget"):
            self.assertEqual(self.one("code-review-rounds", source)["verdict"], "not recorded")


class AcceptanceRounds(Base):
    def test_the_reason_says_attempts_not_rounds(self):
        self.assertIn("attempts, not rounds", R.ATTEMPTS_WHY)

    def test_the_launch_count_is_shown_and_never_a_verdict(self):
        # Above, equal to and below the recorded count: all three read cannot tell.
        # Above is the case _compare would call a mismatch (a void attempt, rp3-m1).
        self.journal(GOOD_BUDGET)
        self.stops({"kind": "merge-gate", "rounds": {"code-review": 1, "ac-verify": 1}})
        for n in (0, 1, 3):
            with self.subTest(launches=n):
                self.parent(*([launch(10 + i, "a%d" % i, AC_P) for i in range(n)]
                              or bash(1, "b", "ls", "")))
                for source in ("stop record", "budget"):
                    c = self.one("acceptance-rounds", source)
                    self.assertEqual((c["recorded"], c["transcript"], c["verdict"]),
                                     (1, n, "cannot tell"))
                    self.assertEqual(c["reason"], R.ATTEMPTS_WHY)

    def test_unvalidated_commit_shows_no_count(self):
        (self.rdir / "environment.json").write_text(json.dumps(
            {"replicate": "r1", "project_slug": SLUG, "plugin_commit": UNVALIDATED}))
        self.journal(GOOD_BUDGET)
        self.parent(launch(10, "a1", AC_P), launch(20, "a2", AC_P))
        self.stops({"kind": "merge-gate", "rounds": {"code-review": 1, "ac-verify": 1}})
        c = self.one("acceptance-rounds", "stop record")
        self.assertEqual((c["transcript"], c["verdict"]), (None, "cannot tell"))
        self.assertIn("not validated", c["reason"])

    def test_transcript_side_is_always_cannot_tell(self):
        self.journal(GOOD_BUDGET.replace("ac-verify=1", "ac-verify=3"))
        self.parent(*bash(1, "b", "ls", ""))
        self.stops({"kind": "merge-gate", "rounds": {"code-review": 1, "ac-verify": 3}})
        for source in ("stop record", "budget"):
            c = self.one("acceptance-rounds", source)
            self.assertEqual((c["recorded"], c["verdict"]), (3, "cannot tell"))

    def test_no_record_is_not_recorded(self):
        self.journal(SKIPPED)
        self.parent(*bash(1, "b", "ls", ""))
        self.assertEqual(self.one("acceptance-rounds", "stop record")["verdict"], "not recorded")


class ReviewedRange(Base):
    def test_a_recorded_range_is_shown_and_reads_cannot_tell(self):
        self.journal("- Code-review: round 1 (main...f6c1af1) — 2 findings",
                     "- Code-review: round 2 (f6c1af1..403b11d) — 0 findings")
        self.parent(*flat(launch(10, "f1", FINDER_P), launch(30, "r1", RECHECK_P)))
        rows = self.checks("reviewed-range")
        self.assertEqual([(c["source"], c["recorded"], c["verdict"]) for c in rows],
                         [("journal round 1", ["main...f6c1af1"], "cannot tell"),
                          ("journal round 2", ["f6c1af1..403b11d"], "cannot tell")])
        self.assertEqual(rows[0]["reason"], R.RANGE_WHY)

    def test_no_range_is_not_recorded(self):
        self.journal("- Code-review: round 1 — no verdict")
        self.parent(launch(10, "f1", FINDER_P))
        self.assertEqual(self.one("reviewed-range")["verdict"], "not recorded")


# --------------------------------------------------------------- restore

REC = "- Restore: 7 mutations applied, 7 restored, git status clean"
NA = "- Restore: n/a: no mutation applied"
JSON_REPORT = json.dumps({"applied": 7, "restored": 7, "killed": 5, "survived": 2,
                          "survivor_groups": [{"count": 1}],
                          "results": [{"expect": "killed", "outcome": "survived"},
                                      {"expect": "survived", "outcome": "survived"},
                                      {"expect": "killed", "outcome": "killed"}]})


class Restore(Base):
    def test_counts_match_the_text_report(self):
        self.journal(REC)
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("restore-counts")["verdict"], "match")

    def test_counts_match_the_json_report(self):
        self.journal(REC)
        self.parent(*harness(10, "h1", out=JSON_REPORT))
        self.assertEqual(self.one("restore-counts")["verdict"], "match")

    def test_counts_mismatch(self):
        self.journal("- Restore: 8 mutations applied, 8 restored, git status clean")
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("restore-counts")["verdict"], "mismatch")

    def test_counts_with_no_run_seen_cannot_tell(self):
        self.journal(REC)
        self.parent(*bash(10, "b1", "ls", ""))
        c = self.one("restore-counts")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn(R.NO_RUN_WHY, c["reason"])

    def test_two_runs_cannot_tell(self):
        self.journal(REC)
        self.parent(*flat(harness(10, "h1"), harness(20, "h2")))
        c = self.one("restore-counts")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("2 harness runs", c["reason"])

    def test_one_run_in_two_files_is_one_run(self):
        self.journal(REC)
        self.parent(*harness(10, "h1"))
        dup = self.rdir / "home" / ".claude" / "projects" / SLUG / "q.jsonl"
        dup.write_text("".join(json.dumps(r) + "\n" for r in harness(10, "h1")))
        self.assertEqual(self.one("restore-counts")["verdict"], "match")

    def test_unreadable_output_cannot_tell(self):
        self.journal(REC)
        self.parent(*harness(10, "h1", out="Command running in background with ID: b1"))
        c = self.one("restore-counts")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("unreadable", c["reason"])

    def test_na_with_no_run_seen_cannot_tell(self):
        self.journal(NA)
        self.parent(*bash(10, "b1", "ls", ""))
        c = self.one("restore-counts")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn(R.NO_RUN_WHY, c["reason"])

    def test_na_with_a_run_only_in_a_subagent_mismatches(self):
        self.journal(NA)
        self.parent(*bash(10, "b1", "ls", ""))
        self.subagent(*harness(20, "h1"))
        self.assertEqual(self.one("restore-counts")["verdict"], "mismatch")

    def test_na_with_a_run_in_a_parent_sidechain_record_mismatches(self):
        self.journal(NA)
        self.parent(*[dict(r, isSidechain=True) for r in harness(20, "h1")])
        self.assertEqual(self.one("restore-counts")["verdict"], "mismatch")

    def test_help_alone_is_not_a_run(self):
        self.journal(NA)
        self.parent(*bash(10, "b1", 'python3 "$P/tools/mutate_verify.py" --help', "usage"))
        c = self.one("restore-counts")
        self.assertEqual((c["transcript"], c["verdict"]), ("no run seen", "cannot tell"))
        self.assertNotIn("does not read", c["reason"])

    def test_help_bundled_with_a_run_counts_the_run(self):
        self.journal(REC)
        self.parent(*bash(10, "b1", 'python3 "$P/tools/mutate_verify.py" --help | head; '
                                    'python3 "$P/tools/mutate_verify.py" run --spec s.json',
                          TEXT_REPORT))
        self.assertEqual(self.one("restore-counts")["verdict"], "match")

    def test_an_unreadable_mention_is_named_in_the_reason(self):
        self.journal(NA)
        self.parent(*bash(10, "b1", "cat tools/mutate_verify.py", "src"))
        c = self.one("restore-counts")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("does not read", c["reason"])

    def test_finding_matches_a_run_whose_counts_disagree(self):
        self.journal("- Restore: finding — x.py still mutated")
        self.parent(*harness(10, "h1", out=TEXT_REPORT.replace("restored: 7", "restored: 6")))
        self.assertEqual(self.one("restore-counts")["verdict"], "match")

    def test_finding_with_agreeing_counts_cannot_tell(self):
        self.journal("- Restore: finding — x.py still mutated")
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("restore-counts")["verdict"], "cannot tell")

    def test_finding_with_a_note_beside_a_disagreeing_run_cannot_tell(self):
        # The one readable run's counts disagree, so alone it would match; the
        # line-continued second run is noted, not read as a run, so it may not
        # be the only run.
        self.journal("- Restore: finding — x.py still mutated")
        self.parent(*flat(harness(10, "h1", out=TEXT_REPORT.replace("restored: 7",
                                                                     "restored: 6")),
                          bash(20, "h2", 'python3 "$P/tools/mutate_verify.py" \\\n run --spec s',
                               TEXT_REPORT)))
        c = self.one("restore-counts")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("does not read", c["reason"])
        self.assertEqual(self.one("restore-clean")["verdict"], "not recorded")

    def test_clean_half_is_fixed_cannot_tell(self):
        self.journal(REC)
        self.parent(*flat(harness(10, "h1"), bash(20, "s1", "git status --porcelain", ""),
                          bash(21, "w1", "git worktree list", "/repo  abc1234 [b]")))
        c = self.one("restore-clean")
        self.assertEqual((c["verdict"], c["reason"]), ("cannot tell", R.CLEAN_WHY))

    def test_na_makes_no_clean_claim(self):
        self.journal(NA)
        self.parent(*bash(10, "b1", "ls", ""))
        self.assertEqual(self.one("restore-clean")["verdict"], "not recorded")

    def test_no_line_is_not_recorded_with_the_run_shown(self):
        self.journal(SKIPPED)
        self.parent(*harness(10, "h1"))
        c = self.one("restore-counts")
        self.assertEqual(c["verdict"], "not recorded")
        self.assertIn("applied 7", c["transcript"])


# --------------------------------------------------------------- class B/A

def budget(value):
    return GOOD_BUDGET.replace("mutation-survivors=1", "mutation-survivors=%s" % value)


class ClassB(Base):
    def test_match_text(self):
        self.journal(budget("1"))
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("class-b")["verdict"], "match")

    def test_mismatch_text(self):
        self.journal(budget("0"))
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("class-b")["verdict"], "mismatch")

    def test_json_excludes_controls(self):
        self.parent(*harness(10, "h1", out=JSON_REPORT))
        self.journal(budget("1"))
        self.assertEqual(self.one("class-b")["verdict"], "match")
        self.journal(budget("2"))
        self.assertEqual(self.one("class-b")["verdict"], "mismatch")

    def test_repeated_survivor_reading_cannot_tell(self):
        self.journal(budget("1"))
        self.parent(*harness(10, "h1", out=TEXT_REPORT.replace("x1", "x3")))
        c = self.one("class-b")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("does not say which count", c["reason"])

    def test_two_runs_cannot_tell(self):
        self.journal(budget("1"))
        self.parent(*flat(harness(10, "h1"), harness(20, "h2")))
        self.assertEqual(self.one("class-b")["verdict"], "cannot tell")

    def test_count_with_no_run_seen_cannot_tell(self):
        self.journal(budget("1 (no guard added)"))
        self.parent(*bash(10, "b1", "ls", ""))
        self.assertEqual(self.one("class-b")["verdict"], "cannot tell")

    def test_na_with_no_run_seen_cannot_tell(self):
        self.journal(budget("n/a: docs route"))
        self.parent(*bash(10, "b1", "ls", ""))
        self.assertEqual(self.one("class-b")["verdict"], "cannot tell")

    def test_na_with_a_run_that_applied_mismatches(self):
        self.journal(budget("n/a: docs route"))
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("class-b")["verdict"], "mismatch")

    def test_interim_budget_line_cannot_tell(self):
        self.journal("- Budget (so far): subagent-runs=5")
        self.parent(*harness(10, "h1"))
        c = self.one("class-b")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("one-line", c["reason"])

    def test_a_correction_of_a_well_formed_budget_line_cannot_tell(self):
        self.journal(GOOD_BUDGET,
                     "- Correction to the preceding Budget line: mutation-survivors=0")
        self.parent(*harness(10, "h1"))
        c = self.one("class-b")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("names the budget", c["reason"])

    def test_a_retraction_of_a_well_formed_budget_line_cannot_tell(self):
        self.journal(GOOD_BUDGET, "- Retraction: the Budget line above is wrong; "
                                  "mutation-survivors was 0.")
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("class-b")["verdict"], "cannot tell")

    def test_json_repeated_survivor_cannot_tell(self):
        rep = json.loads(JSON_REPORT)
        rep["results"].append({"expect": "killed", "outcome": "survived"})
        self.parent(*harness(10, "h1", out=json.dumps(rep)))
        self.journal(budget("1"))
        c = self.one("class-b")
        self.assertEqual((c["transcript"], c["verdict"]),
                         ("2 survivor(s) in 1 group(s)", "cannot tell"))

    def test_na_against_a_run_that_applied_nothing_cannot_tell(self):
        self.journal(budget("n/a: docs route"), NA)
        zero = TEXT_REPORT.replace("applied: 7", "applied: 0").replace("restored: 7",
                                                                       "restored: 0")
        self.parent(*harness(10, "h1", out=zero))
        self.assertEqual(self.one("class-b")["verdict"], "cannot tell")
        self.assertEqual(self.one("restore-counts")["verdict"], "cannot tell")

    def test_a_note_beside_one_readable_run_cannot_tell(self):
        # A line-continued second run is noted, not counted; an unparseable
        # subagent line likewise. Either way the one run seen is not the only one.
        self.journal(budget("1"), REC)
        self.parent(*flat(harness(10, "h1"),
                          bash(20, "h2", 'python3 "$P/tools/mutate_verify.py" \\\n run --spec s',
                               TEXT_REPORT)))
        for kind in ("class-b", "restore-counts"):
            c = self.one(kind)
            self.assertEqual(c["verdict"], "cannot tell", kind)
            self.assertIn("does not read", c["reason"])

    def test_an_unparseable_subagent_line_beside_one_run_cannot_tell(self):
        self.journal(budget("1"), REC)
        self.parent(*harness(10, "h1"))
        path = self.rdir / "home" / ".claude" / "projects" / SLUG / "p" / "subagents" / "a.jsonl"
        path.parent.mkdir(parents=True)
        path.write_text("{broken\n")
        for kind in ("class-b", "restore-counts"):
            self.assertEqual(self.one(kind)["verdict"], "cannot tell", kind)

    def test_budget_missing_a_required_slot_cannot_tell(self):
        self.journal("- Budget: subagent-runs=1 · mutation-survivors=1")
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("class-b")["verdict"], "cannot tell")

    def test_no_budget_is_not_recorded(self):
        self.journal(SKIPPED)
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("class-b")["verdict"], "not recorded")


class ClassA(Base):
    def test_recorded_value_reads_cannot_tell(self):
        self.journal(GOOD_BUDGET)
        self.parent(*bash(1, "b", "ls", ""))
        c = self.one("class-a")
        self.assertEqual((c["recorded"], c["verdict"], c["reason"]),
                         ("0", "cannot tell", R.CLASS_A_WHY))

    def test_no_budget_is_not_recorded(self):
        self.journal(SKIPPED)
        self.parent(*bash(1, "b", "ls", ""))
        self.assertEqual(self.one("class-a")["verdict"], "not recorded")


# ------------------------------------------------------------ replicate level

class ReplicateLevel(Base):
    def test_other_project_dir_makes_every_check_cannot_tell(self):
        self.journal(SKIPPED)
        self.parent(*plan_gate_write(10))
        (self.rdir / "home" / ".claude" / "projects" / "worktree-copy").mkdir()
        rep = R.check_replicate("treatment", self.rdir)
        self.assertEqual(set(c["verdict"] for c in rep["checks"]), {"cannot tell"})
        self.assertEqual(set(c["kind"] for c in rep["checks"]), set(R.KINDS))

    def test_two_journals_cannot_tell(self):
        self.journal(SKIPPED)
        other = self.rdir / "stop" / "ledger" / "other"
        other.mkdir()
        (other / "progress.md").write_text("x\n")
        self.parent(*plan_gate_write(10))
        self.assertEqual(self.one("architect")["verdict"], "cannot tell")

    def test_rollup_precedence(self):
        rows = [R.row("code-review-rounds", "a", 1, 1, "match"),
                R.row("code-review-rounds", "b", 1, None, "cannot tell"),
                R.row("code-review-rounds", "c", None, None, "not recorded"),
                R.row("acceptance-rounds", "a", 1, None, "cannot tell"),
                R.row("acceptance-rounds", "b", 1, 2, "mismatch"),
                R.row("class-a", "a", None, None, "not recorded"),
                R.row("architect", "a", "ran", "ran", "match")]
        up = R.rollup(rows)
        self.assertEqual((up["code-review-rounds"], up["acceptance-rounds"], up["class-a"],
                          up["architect"], up["restore-clean"]),
                         ("cannot tell", "mismatch", "not recorded", "match", "not recorded"))

    def test_report_counts_replicates_not_rows(self):
        # r1: three code-review-rounds rows; the stop record's 0 against one finder is
        # the one mismatch among them.
        self.journal(SKIPPED, "- Code-review: round 1 (main...f6c1af1)", GOOD_BUDGET)
        self.parent(*flat(plan_gate_write(5), launch(10, "f1", FINDER_P)))
        self.stops({"kind": "merge-gate", "rounds": {"code-review": 0, "ac-verify": 1}})
        # r2: refused, one row per kind.
        r2 = self.make("r2", VALIDATED)
        self.journal(SKIPPED, rdir=r2)
        self.parent(*plan_gate_write(10), rdir=r2)
        (r2 / "home" / ".claude" / "projects" / "other").mkdir()
        rep = R.report([("control", self.rdir), ("control", r2)])
        a = rep["arms"]["control"]
        self.assertEqual(a["replicates"], 2)
        for k in R.KINDS:
            self.assertEqual(sum(a["kinds"][k].values()), 2, k)
        self.assertEqual(a["kinds"]["code-review-rounds"]["mismatch"], 1)
        self.assertEqual((a["with_mismatch"], a["with_cannot_tell_no_mismatch"]), (1, 1))
        self.assertNotIn("admissib", json.dumps(rep).lower().replace(
            "decides nothing about admissibility", ""))

    def test_cli_refuses_a_bad_arm_and_a_repeat(self):
        self.journal("x")
        self.parent(*plan_gate_write(10))
        for argv in (["--replicate", "bad/arm:%s" % self.rdir],
                     ["--replicate", "c:%s" % self.rdir, "--replicate", "c:%s" % self.rdir]):
            err = io.StringIO()
            with redirect_stderr(err), redirect_stdout(io.StringIO()):
                self.assertEqual(R.main(argv), 2)
            self.assertIn("refused", err.getvalue())

    def test_cli_prints_by_arm_in_replicates(self):
        self.journal(SKIPPED)
        self.parent(*plan_gate_write(10))
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(R.main(["--replicate", "control:%s" % self.rdir]), 0)
        self.assertIn("By arm, in replicates", out.getvalue())



# ------------------------------------------- guards from the acceptance gate

class AcceptanceGuards(Base):
    """Each case here turned a mutant into a false match or a wrong record read."""

    def test_a_write_tool_to_another_file_is_not_the_anchor(self):
        self.journal(RAN)
        self.parent(launch(5, "a1", "x", sub="architect"),
                    call(10, "w1", "Write", {"file_path": "/r/notes.md",
                                             "content": "%s\n" % RAN}))
        c = self.one("architect")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("no parent tool call writes", c["reason"])

    def test_a_bash_append_to_another_file_is_not_the_anchor(self):
        self.journal(RAN)
        self.parent(*flat(launch(5, "a1", "x", sub="architect"),
                          bash(10, "b1", "cat >> notes.md <<'EOF'\n%s\nEOF" % RAN, "")))
        c = self.one("architect")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("no parent tool call writes", c["reason"])

    def test_two_different_budget_lines_cannot_tell(self):
        # The first line alone would match the one run's single survivor.
        self.journal(budget("1"), budget("0"))
        self.parent(*harness(10, "h1"))
        c = self.one("class-b")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("different - Budget: lines", c["reason"])

    def test_a_lowercase_budget_mention_cannot_tell(self):
        self.journal(budget("1"), "- note: the budget line above is wrong")
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("class-b")["verdict"], "cannot tell")

    def test_a_restored_count_that_differs_mismatches(self):
        self.journal("- Restore: 7 mutations applied, 6 restored, git status clean")
        self.parent(*harness(10, "h1"))
        self.assertEqual(self.one("restore-counts")["verdict"], "mismatch")

    def test_text_and_json_forms_that_disagree_are_unreadable(self):
        self.journal(REC)
        both = TEXT_REPORT + "\n" + JSON_REPORT.replace('"applied": 7', '"applied": 8')
        self.parent(*harness(10, "h1", out=both))
        c = self.one("restore-counts")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("unreadable", c["reason"])

    def test_text_output_without_its_exit_line_is_unreadable(self):
        self.journal(REC)
        cut = TEXT_REPORT[:TEXT_REPORT.rindex("exit")]
        self.parent(*harness(10, "h1", out=cut))
        c = self.one("restore-counts")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("unreadable", c["reason"])

    def test_two_journals_cannot_tell_even_where_one_would_match(self):
        self.journal(RAN)
        other = self.rdir / "stop" / "ledger" / "other"
        other.mkdir()
        (other / "progress.md").write_text("x\n")
        self.parent(*flat(launch(5, "a1", "x", sub="architect"), ran_write(10)))
        c = self.one("architect")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("2 progress.md files", c["reason"])

    def test_two_stop_records_cannot_tell(self):
        self.journal(RAN)
        self.parent(*flat(launch(10, "f1", FINDER_P)))
        self.stops({"kind": "merge-gate", "rounds": {"code-review": 0, "ac-verify": 0}})
        other = self.rdir / "stop" / "ledger" / "other"
        other.mkdir()
        (other / "stops.jsonl").write_text(json.dumps(
            {"kind": "merge-gate", "rounds": {"code-review": 0, "ac-verify": 0}}) + "\n")
        c = self.one("code-review-rounds", "stop record")
        self.assertEqual(c["verdict"], "cannot tell")
        self.assertIn("2 stops.jsonl files", c["reason"])


# ------------------------------------------------------- journal doubts (#479)

CR_LINE = "- Code-review: round 1 (main...f6c1af1) — 2 findings"


class Corrections(Base):
    """The journal doubt rules. `full()` builds a replicate where architect, restore-counts and
    class-b read `match`, and the journal and stop-record code-review-rounds sources read
    `mismatch` (its Budget source is a lower-bound `cannot tell`), so each test shows a rule
    flipping exactly the records it should, and an exclusion keeping them."""

    def full(self, *extra, restore=REC, budget_line=GOOD_BUDGET):
        self.journal("- Plan-gate: no material change (frozen-vs-live diff taken)", CR_LINE,
                     restore, budget_line, *extra)
        self.parent(*flat(launch(5, "a1", "review plan", sub="architect"),
                          plan_gate_write(8, line="- Plan-gate: no material change"),
                          launch(10, "f1", FINDER_P),
                          launch(11, "f2", FINDER_P.replace("correctness", "guard-efficacy")),
                          launch(30, "r1", RECHECK_P), harness(40, "h1")))
        self.stops({"kind": "merge-gate", "rounds": {"code-review": 1, "ac-verify": 1}})

    def verdicts(self):
        rep = R.check_replicate("control", self.rdir)
        return {(c["kind"], c["source"]): (c["verdict"], c["reason"]) for c in rep["checks"]}

    BASE = {("architect", "journal"): "match",
            ("code-review-rounds", "journal"): "mismatch",
            ("code-review-rounds", "stop record"): "mismatch",
            ("restore-counts", "journal"): "match",
            ("class-b", "budget"): "match"}

    def assert_doubted(self, why, doubted):
        v = self.verdicts()
        for key, verdict in self.BASE.items():
            if key in doubted:
                self.assertEqual(v[key], ("cannot tell", why), key)
            else:
                self.assertEqual(v[key][0], verdict, key)

    JOURNAL_KEYS = [k for k in BASE if k[1] != "stop record"]

    def test_the_fixture_reads_as_built(self):
        self.full()
        self.assert_doubted(None, [])

    # AC2: the issue's two probes.
    def test_a_retraction_without_the_word_budget_cannot_tell(self):
        self.full("- Retraction: the 14:02 entry's mutation-survivors=1 is wrong; it was 0.")
        self.assertEqual(self.verdicts()[("class-b", "budget")][0], "cannot tell")
        # Marker, back-reference and name rules all fire; the marker reason is shown.
        self.assert_doubted(R.MARKER_WHY, self.JOURNAL_KEYS)

    def test_a_restore_retraction_cannot_tell(self):
        self.full("- Retraction: the Restore line above is wrong; 6 were restored.")
        self.assertEqual(self.verdicts()[("restore-counts", "journal")][0], "cannot tell")

    # Name rule: unmarked, and only the named record.
    def test_an_unmarked_line_naming_a_budget_slot(self):
        self.full("- Note: mutation-survivors was 0")
        self.assert_doubted(R.NAME_WHY, [("class-b", "budget")])

    def test_an_unmarked_line_naming_the_restore_line(self):
        self.full("- Note: the Restore counts were 6 and 6")
        self.assert_doubted(R.NAME_WHY, [("restore-counts", "journal")])

    def test_restored_names_the_restore_record(self):
        self.full("- Note: 6 were restored, not 7")
        self.assert_doubted(R.NAME_WHY, [("restore-counts", "journal")])

    def test_an_unmarked_line_naming_the_plan_gate_line(self):
        self.full("- Note: the Plan-gate line should say n/a")
        self.assert_doubted(R.NAME_WHY, [("architect", "journal")])

    def test_an_unmarked_line_naming_code_review(self):
        self.full("- Note: the Code-review count is 2")
        self.assert_doubted(R.NAME_WHY, [("code-review-rounds", "journal")])

    def test_a_code_review_naming_doubts_the_budget_round_count(self):
        # Budget code-review=1 against a transcript of 2 is a mismatch until doubted.
        self.full(budget_line=GOOD_BUDGET.replace("code-review=2(", "code-review=1("))
        self.assertEqual(self.verdicts()[("code-review-rounds", "budget")][0], "mismatch")
        self.full("- Note: the Code-review count is 3",
                  budget_line=GOOD_BUDGET.replace("code-review=2(", "code-review=1("))
        self.assertEqual(self.verdicts()[("code-review-rounds", "budget")],
                         ("cannot tell", R.NAME_WHY))

    def test_ac_findings_names_the_budget(self):
        self.full("- Note: ac-findings was 1")
        self.assert_doubted(R.NAME_WHY, [("class-b", "budget")])

    def test_gate_rounds_names_the_budget(self):
        self.full("- Note: gate-rounds architect=1")
        self.assert_doubted(R.NAME_WHY, [("class-b", "budget")])

    def test_code_review_as_a_slot_token_names_the_budget_only(self):
        self.full("- Note: code-review=3")
        self.assert_doubted(R.NAME_WHY, [("class-b", "budget")])

    def test_a_slot_token_inside_a_longer_name_is_not_a_naming(self):
        self.full("- Note: pre-code-review=3 in the notes")
        self.assert_doubted(None, [])

    def test_an_off_form_budget_line_does_not_doubt_the_journal_round_count(self):
        self.full("- Budget (running): gate-rounds=architect=0,code-review=1")
        v = self.verdicts()
        self.assertEqual(v[("code-review-rounds", "journal")][0], "mismatch")
        self.assertEqual(v[("class-b", "budget")][0], "cannot tell")

    def test_a_heading_naming_restore_is_not_excluded(self):
        self.full("## later — the Restore counts were 6")
        self.assert_doubted(R.NAME_WHY, [("restore-counts", "journal")])

    # Marker rule: every journal- and Budget-sourced record, never the stop record.
    def test_a_marked_correction_naming_nothing(self):
        self.full("- Correction: one figure in this iteration's block is off by one")
        self.assert_doubted(R.MARKER_WHY, self.JOURNAL_KEYS)

    def test_a_marker_in_a_heading(self):
        self.full("## later — correction", "- one figure is off by one")
        self.assert_doubted(R.MARKER_WHY, self.JOURNAL_KEYS)

    def test_a_plural_marker_in_a_heading(self):
        self.full("### Corrections", "- one figure is off by one")
        self.assert_doubted(R.MARKER_WHY, self.JOURNAL_KEYS)

    def test_an_inflected_retract_mid_line(self):
        self.full("- Note: the 6 was retracted")
        self.assert_doubted(R.MARKER_WHY, self.JOURNAL_KEYS)

    def test_the_marker_rule_reads_record_lines(self):
        # The second Code-review line keeps the round count at 1; only its marker word matters.
        self.full("- Code-review: round 1 (main...f6c1af1) — 2 findings, one retracted")
        self.assert_doubted(R.MARKER_WHY, self.JOURNAL_KEYS)

    def test_erratum_anywhere_in_a_line(self):
        self.full("- Note: an erratum for one figure")
        self.assert_doubted(R.MARKER_WHY, self.JOURNAL_KEYS)

    def test_marker_variants_at_the_start_of_a_line(self):
        for line in ("- (correction) one figure is off", "- **CORRECTION, one figure is off**",
                     "- Corrections: one figure is off", "  * Correction: one figure is off",
                     "+ Correction: one figure is off", "Correction: one figure is off"):
            with self.subTest(line=line):
                self.full(line)
                self.assert_doubted(R.MARKER_WHY, self.JOURNAL_KEYS)

    def test_the_marker_reason_outranks_the_back_reference_reason(self):
        self.full("- Note: the 14:02 entry is off", "- Correction: one figure")
        self.assert_doubted(R.MARKER_WHY, self.JOURNAL_KEYS)

    def test_a_rule_for_every_record_outranks_a_name(self):
        self.full("- Note: the Restore counts at 14:02 were 6")
        self.assert_doubted(R.BACK_REFERENCE_WHY, self.JOURNAL_KEYS)

    def test_retract_anywhere_in_a_line(self):
        self.full("- Note: we retract one figure")
        self.assert_doubted(R.MARKER_WHY, self.JOURNAL_KEYS)

    # Back-reference rule.
    def test_a_clock_time_back_reference(self):
        self.full("- Note: the 14:02 entry is off by one")
        self.assert_doubted(R.BACK_REFERENCE_WHY, self.JOURNAL_KEYS)

    def test_a_positional_back_reference(self):
        self.full("- Note: the entry above is off by one")
        self.assert_doubted(R.BACK_REFERENCE_WHY, self.JOURNAL_KEYS)

    def test_back_reference_forms(self):
        for line in ("- Note: the previous entry is off by one",
                     "- Note: the preceding review line is off by one",
                     "- Note: the entries above are off by one",
                     "- Note: three earlier entries say 2 rounds",
                     "- Note: the 2026-12-19T14:02Z entry is off by one",
                     "- Note: the 9:05 entry is off by one",
                     "- Note: the prior entry is off by one",
                     "- Note: the earlier record is off by one",
                     "- Note: the block above is off by one",
                     "- Note: Entries above are off by one"):
            with self.subTest(line=line):
                self.full(line)
                self.assert_doubted(R.BACK_REFERENCE_WHY, self.JOURNAL_KEYS)

    def test_a_back_reference_in_a_heading_after_its_timestamp(self):
        self.full("## 2026-12-19T15:10Z — the entry above is off by one")
        self.assert_doubted(R.BACK_REFERENCE_WHY, self.JOURNAL_KEYS)

    def test_a_clock_time_inside_a_longer_number_does_not_fire(self):
        for line in ("- Note: ratio 123:45 held", "- Note: build 14:023 ran"):
            with self.subTest(line=line):
                self.full(line)
                self.assert_doubted(None, [])

    def test_more_than_one_intervening_word_does_not_fire(self):
        self.full("- Note: the earlier two review lines say 2")
        self.assert_doubted(None, [])

    def test_bare_positional_words_do_not_fire(self):
        self.full("- Init: no prior route graduation found; a 2-line diff; tests run before it")
        self.assert_doubted(None, [])

    def test_a_clock_time_in_a_record_line_does_not_fire(self):
        self.full(budget_line=GOOD_BUDGET.replace("wall-clock=≈1h", "wall-clock=1:05"))
        self.assert_doubted(None, [])

    # Exclusions that keep power.
    def test_the_posture_field_is_not_a_plan_gate_naming(self):
        self.full("- Human gate: plan approved by the human (plan-gate: always)",
                  "- Run initialized, mode calibration, plan-gate always.",
                  "- Plan-gate-inferred: always")
        self.assert_doubted(None, [])

    def test_the_conditional_posture_is_not_a_plan_gate_naming(self):
        self.full("- Human gate: approved (plan-gate: conditional)")
        self.assert_doubted(None, [])

    def test_always_on_is_not_the_posture_field(self):
        self.full("- Note: the Plan-gate always-on stop fired")
        self.assert_doubted(R.NAME_WHY, [("architect", "journal")])

    def test_a_doubt_leaves_not_recorded_alone(self):
        self.full("- Correction: one figure", restore="- Hermetic: n/a: no test change")
        self.assertEqual(self.verdicts()[("restore-counts", "journal")],
                         ("not recorded", "no - Restore: line"))

    def test_a_doubted_row_keeps_both_values(self):
        self.full()
        before = self.one("class-b")
        self.full("- Correction: one figure")
        after = self.one("class-b")
        self.assertEqual((after["recorded"], after["transcript"]),
                         (before["recorded"], before["transcript"]))
        self.assertEqual(after["verdict"], "cannot tell")

    def test_the_posture_span_is_stripped_not_the_line_skipped(self):
        self.full("- Human gate: approved (plan-gate: always); the Plan-gate line is off")
        self.assert_doubted(R.NAME_WHY, [("architect", "journal")])

    def test_a_code_review_heading_is_excluded(self):
        # The offset form is a clock time too; it is the heading's own leading timestamp, which
        # the back-reference rule drops.
        self.full("## 2026-12-01T10:00:00-08:00 — #1 code-review round 1 resolved")
        self.assert_doubted(None, [])

    def test_the_budget_line_is_not_a_code_review_naming(self):
        # GOOD_BUDGET carries code-review=2; the fixture's baseline is this test's control.
        self.full()
        self.assertIn("code-review=2", GOOD_BUDGET)
        self.assert_doubted(None, [])

    def test_an_ac_verify_line_is_not_a_budget_naming(self):
        self.full("- AC-verify: Class A 3/3 met; ac-verify round 1")
        self.assert_doubted(None, [])

    def test_ac_verify_as_a_slot_token_names_the_budget(self):
        self.full("- Note: ac-verify=2")
        self.assert_doubted(R.NAME_WHY, [("class-b", "budget")])

    # Differing - Restore: lines.
    def test_differing_restore_lines_cannot_tell(self):
        self.full(restore=REC + "\n- Restore: 6 mutations applied, 6 restored, git status clean")
        v = self.verdicts()
        for kind in ("restore-counts", "restore-clean"):
            self.assertEqual(v[(kind, "journal")], ("cannot tell", "2 different - Restore: lines"),
                             kind)

    def test_an_identical_repeat_of_the_restore_line_still_matches(self):
        self.full(REC)
        self.assert_doubted(None, [])


class ReaderWording(unittest.TestCase):
    """#497: no reason string or docstring calls a record refuted or confirmed.

    "Refute" names an outcome's prediction failing ("Refuted if"); for a record the glossary's
    Say instead row has "can show the record is wrong, never that it is right". The one permitted
    use is the docstring's "the unit load confirmation", which is about the engine, not a record.
    """
    ALLOWED = "load confirmation"

    @staticmethod
    def strings_of(source):
        # Every str constant the parser sees: docstrings, plain and implicitly concatenated
        # literals (one value each), and the literal parts of f-strings.
        import ast
        return [n.value for n in ast.walk(ast.parse(source))
                if isinstance(n, ast.Constant) and isinstance(n.value, str)]

    def says_refute_or_confirm(self, strings):
        return [s for s in strings
                if "refut" in s.lower() or "confirm" in s.lower().replace(self.ALLOWED, "")]

    def test_no_string_in_record_check_says_refute_or_confirm(self):
        strings = self.strings_of(pathlib.Path(R.__file__).read_text(encoding="utf-8"))
        self.assertEqual(self.says_refute_or_confirm(strings), [])

    def test_the_scan_sees_the_reason_constants_and_the_docstring(self):
        strings = self.strings_of(pathlib.Path(R.__file__).read_text(encoding="utf-8"))
        self.assertIn(R.LOWER_BOUND_WHY, strings)
        self.assertIn(R.ATTEMPTS_WHY, strings)
        self.assertIn(R.__doc__, strings)

    def test_the_scan_catches_inline_and_f_string_reasons(self):
        source = ('def why(n):\n'
                  '    a = "Refuted if the count disagrees"\n'
                  '    b = f"{n} rounds, so it Confirms the record"\n'
                  '    c = "the unit load confirmation"\n')
        self.assertEqual(self.says_refute_or_confirm(self.strings_of(source)),
                         ["Refuted if the count disagrees", " rounds, so it Confirms the record"])


if __name__ == "__main__":
    unittest.main()
