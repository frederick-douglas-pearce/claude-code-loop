#!/usr/bin/env python3
"""R1's transcript-vs-record check (#469): do a replicate's self-written records match its transcript?

Usage:

    python3 docs/research/record_check.py \\
        --replicate <arm>:<replicate dir> [--replicate ...] [--json]

A replicate dir is the one `replicate.py run` wrote, holding `environment.json`
and `stop/ledger/`. Exit status: 0 report written, 2 refused (a bad argument or
a replicate given twice). A mismatch is a report, never a failure.

Stdlib only, deliberately: `TEST_CMD` runs its test on bare `python3`.

WHY. `r1-preregistration.md` section 2 registers a transcript-vs-record check:
for each record the review and accepting phases write about themselves, the
transcript comparison that confirms it. Mismatches are counted by arm under
outcome 6, and rule (j) of section 9 says how an outcome reads a replicate whose
record mismatches. This script reports; it decides nothing. It never makes a
replicate inadmissible: the lever can cause a mismatch, so dropping one would
condition on behavior after treatment.

VERDICTS. Each check reports the recorded value, the value the transcript shows,
and one of:
  * `match`        - established by a positive comparison, and only that way.
                     Only three records can ever `match`, and only by a positive
                     comparison: architect `ran`; `- Restore:` counts or a
                     `finding`, against exactly one readable `mutate_verify.py`
                     run with nothing noted beside it; and a Class B count,
                     against the same. Every other record never matches, so its
                     `match` count is zero by construction. Some can still read
                     `mismatch`: the code-review round count (the transcript
                     count is a lower bound), an architect `skipped` (no launch
                     seen is not no launch), and `n/a` against a run that
                     applied a mutation;
  * `mismatch`     - the transcript positively shows something else;
  * `cannot tell`  - anything else, with a reason. Default-deny: an unparseable
                     transcript line, an unreadable record, a shape this script
                     does not enumerate, conflicting records, a launch signature
                     not validated for the replicate's plugin commit, a journal
                     line that may correct the record (JOURNAL DOUBTS);
  * `not recorded` - the ledger carries no record of that kind. Counted apart
                     from the three above; the transcript value is still shown
                     beside it. No rule in the pre-registration's section 9
                     reads a `not recorded`; that is the classification-rules
                     row's question (#427), not this script's.

INPUTS.
  * The journal: the one `progress.md` under `stop/ledger/`. None, or more than
    one, makes every journal-sourced record `cannot tell`.
  * The stop record: the one `stops.jsonl` under `stop/ledger/` (the engine
    writes it at `LEDGER_ROOT/stops.jsonl` when `STOP_RECORD` is on), last line.
  * Parent transcripts, read on `review_launches.read_parent`'s rules: sidechain
    records skipped, tool calls deduplicated on their id across every parent
    file, every line that is not a JSON object counted as unparseable. Their
    tool results are read on the same rules.
  * For the harness kinds only (`restore-counts`, `class-b`): every transcript,
    subagents included, sidechain records included, because the agent that owns
    an isolated copy may run `mutate_verify.py` itself (the accepting unit lets
    it). Deduplicated on the tool call's id across files.
  A refusal from `replicate.project_dir` (no project dir, or another project dir
  in the replicate's config: the treatment's fix agent works in its own
  worktree, and where its transcript lands is #428's open question) makes every
  check of that replicate `cannot tell`. The replicate is still counted by arm,
  never dropped.

THE CHECKS (KINDS), and where each record and transcript value comes from:
  * `architect` - record: the `- Plan-gate:` line (`n/a: architect skipped` is
    skipped; `material` and `no material change` are ran). Transcript: anchored
    on the one parent tool call that writes a `- Plan-gate:` line into
    `progress.md` (a Write or an Edit/MultiEdit `new_string` on `progress.md`,
    or a Bash command that appends to `progress.md` with `>>` or `tee -a`). An
    `architect` launch before it is ran. No architect launch seen before it is
    `cannot tell`, never skipped. Each of these is `cannot tell` too: more than
    one such write; any other parent call before it whose input names
    `- Plan-gate:` (it may be a write this script does not recognize); any
    parent `SendMessage` (it can continue an architect without a launch). Every
    fixture binds `DESIGN_AGENT` to `architect` (`DESIGN_AGENT_TYPE`). A run
    that reaches step 12 writes the line again in its close record and reads
    `cannot tell`; R1's endpoint precedes it.
  * `code-review-rounds` - records: the highest `round <n>` on the journal's
    `- Code-review:` lines; the stop record's `rounds["code-review"]`; the
    `- Budget:` line's `gate-rounds` `code-review=`. Each present record is
    compared on its own. Transcript: `review_launches.count()`'s
    `review_rounds`; its null is `cannot tell` with its reason. The transcript
    count is a lower bound (a round can run unseen), so it can refute a record
    but never confirm one: above the record is `mismatch`, equal or below is
    `cannot tell`. It is never `review_launches`' `spawned["code-review"]`, a
    launch count that can also run high. Any launch in `review_launches`'
    `acceptance_conflicts` makes it `cannot tell`: that launch's review
    classification is in doubt.
  * `acceptance-rounds` - records: the stop record's `rounds["ac-verify"]`; the
    Budget line's `ac-verify=`. Transcript: `review_launches.count()`'s
    `spawned["ac-verify-launches"]`, shown beside the record, and always
    `cannot tell`. Launches are attempts, not rounds: a void attempt adds one
    and a round 2 that only re-runs the mutation pass adds none, so the count is
    no bound in either direction. It never goes through the lower-bound
    comparison the round count uses.
  * `reviewed-range` - record: each round's range on the `- Code-review:` lines.
    Transcript: always `cannot tell`. The engine has review prompts name ranges
    relative to `HEAD`, so prompt text does not establish the head a round read.
  * `restore-counts` - record: the `- Restore:` line (the close record repeats
    it; two lines with different values are `cannot tell`). Transcript: every
    `mutate_verify.py` command with the `run` subcommand (an optional quote may
    close the script's path before `run`) in any transcript, its output read in
    either the text form or `--json`'s. A command that names `mutate_verify` and
    is neither a run nor `--help` means a run may be unseen, so no harness
    record matches. A recorded count matches only against exactly one run,
    readable. `n/a: no mutation applied` never matches, because no run seen is
    not no run; it mismatches a readable run that applied a mutation.
  * `restore-clean` - record: the `git status clean` half of that line.
    Transcript: always `cannot tell`. The captures run `git status` and
    `git worktree list` bundled with other commands, so their output cannot be
    attributed.
  * `class-b` - record: the Budget line's `mutation-survivors=`. Transcript:
    real mutations (`expect: killed`) that survived, from exactly one readable
    harness run. Where the survivor count and the survivor-group count differ
    and the record equals one of them, `cannot tell`: the engine calls a
    repeated survivor one signal, not N findings, and does not say which count
    the slot carries. `n/a` never matches; it mismatches a readable run that
    applied a mutation.
  * `class-a` - record: the Budget line's `ac-findings=`. Transcript: always
    `cannot tell`. The acceptance verifier returns free text, `ac-findings` is
    cumulative across rounds, and an asynchronous return may arrive outside the
    tool result.

NOT A RECORD, SO NOT CHECKED: the unit load confirmation. The engine writes a
record only when a load fails (a `- gate-error: ... not loaded` line, or a
`load-failure` stop record), never when one succeeds.

THE BUDGET LINE AT R1'S ENDPOINT. The engine owes the `- Budget:` line only at
step 12, which R1's endpoint (the first `in-acceptance` stop) precedes. Absent,
its records read `not recorded`. A Budget line written earlier is read like any
other, unless a journal doubt rule below puts it in doubt; any other journal
line that names the budget makes its records `cannot tell` with the reason
"another journal line names the budget".

JOURNAL DOUBTS (#479, owner option (a), default-deny). The engine corrects a
false journal entry by appending "a new entry naming the earlier one and what is
wrong with it, exactly as a retraction reads" (`loop-engine.md`, the authoring
rule at step 6), so a recorded value may have been corrected later. Three rules,
each with its own stable reason. A doubted `match` or `mismatch` becomes
`cannot tell`, both values still shown; `not recorded` and the stop record are
left alone. Where the marker and back-reference rules both fire, the marker
reason is shown; either one outranks a name-rule reason. The rules scan physical
lines; their patterns are the constants named below.
  * Name rule (`NAMES`). A journal line that is not one of the record lines this
    script reads (`RECORD_LINE`: `- Plan-gate: `, `- Code-review: `,
    `- Restore: `, `- Budget: `) and names a record's line or slot puts that
    record's kinds in doubt. Matching ignores case and is whole-word.
    `Plan-gate` (architect) is looked for after `POSTURE_SPAN` (the posture
    field `plan-gate: always` or `conditional`, colon optional, and
    `Plan-gate-inferred`) is stripped from the line, never the line skipped.
    `Code-review` (the journal and Budget round counts, and the reviewed range)
    is not looked for on `#` headings, which name the gate their block resolves,
    nor as the `code-review=` Budget token. `Restore` or `restored` (both
    Restore kinds). For the Budget sources: `mutation-survivors`, `ac-findings`,
    `gate-rounds`, and `code-review=` / `ac-verify=` only as `name=` tokens; a
    line naming `budget` is already refused by the Budget line's own check.
  * Marker rule (`MARKER`, `MARKER_IN_HEADING`). A line whose first word, after
    an optional bullet and optional `*`, `(` or `[`, is `Correction(s)`,
    `Retraction(s)`, `Erratum` or `Errata`; a `#` heading containing one of
    those words; or any line, record lines included, containing `retract...`,
    `erratum` or `errata`. It puts every journal- and Budget-sourced record in
    doubt: it can name the earlier entry by time or place, so it cannot be tied
    to one record.
  * Back-reference rule (`BACK_REFERENCE`). A line that is not a record line and
    contains a clock time (one or two digits, a colon and two digits, as
    `14:02`, not inside a longer number, whether or not it points back) or an
    anchored position ("the entry above", "the entries above", "the preceding
    line", "the earlier Budget line": one of `preceding`, `earlier`, `previous`,
    `prior`, at most one word, then line, entry, record or block) puts every
    journal- and Budget-sourced record in doubt. On a `#` heading, the first
    token is dropped first when it carries a clock time (the entry's own
    timestamp).

BY ARM. Each replicate's checks roll up to one verdict per kind (any mismatch,
else any cannot tell, else any match, else not recorded). The by-arm block
counts replicates, never rows, because the number of rows a replicate yields
depends on how far it ran. It also counts the replicates with at least one
mismatch and, apart, those with at least one `cannot tell` and no mismatch.

BOUNDS. What this script cannot see:
  * A single visible harness run that matches the record could coincide with a
    second run this script cannot see (a wrapper script, `python -m`).
  * A journal that holds more than one iteration conflates them.
  * The round count reads `review_launches`, so both R1 arms read `cannot tell`
    there until #428 adds their commits to `VALIDATED_COMMITS`. Even then the
    round count never reads `match`: a transcript count above the record is
    `mismatch`, and anything else is `cannot tell` (for example a count equal to
    or below the record, more than one re-check, or a launch in
    `acceptance_conflicts`). Validating a commit there certifies the finder,
    re-check and acceptance-verifier signatures only, not this script's other
    inferences.
  * It reads nothing about what a mismatch means for an outcome (rule (j), #427)
    or about admissibility.
  * A correction is detected only where JOURNAL DOUBTS' patterns match it. Any
    other form is undetected, and the recorded value is read (owner, #479's plan
    gate and code-review stop, 2026-12-19). Forms known to be undetected: a
    phrase wrapped across two physical lines; names in another form ("code
    review", "plan gate"); a `Plan-gate` naming that reads as the posture field
    ("the Plan-gate conditional reading was wrong"); more than one word between
    `preceding`/`earlier`/`previous`/`prior` and its noun; a correction carried
    on a record line, unless it contains `retract...`, `erratum` or `errata`; a
    correction of the journal round count written only as `code-review=N`; and
    an unmarked heading-form correction naming `Code-review`. The last two can
    never produce a false `match`: the round-count check returns only `mismatch`
    or `cannot tell`.
  * Default-deny costs power: a legitimate line can match a pattern (`restored`
    in an acceptance summary, a posture paraphrase, a clock time or
    `file:line:col` in a finding, "the preceding line" in an issue's text), and
    its records then read `cannot tell`.
  * The stop record has no correction mechanism and is read as written.
"""
import argparse
import json
import os
import pathlib
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blind_eval  # noqa: E402
import replicate  # noqa: E402
import review_launches  # noqa: E402

DESIGN_AGENT_TYPE = "architect"
KINDS = ("architect", "code-review-rounds", "acceptance-rounds", "reviewed-range",
         "restore-counts", "restore-clean", "class-b", "class-a")
VERDICTS = ("match", "mismatch", "cannot tell", "not recorded")
MATCH, MISMATCH, CANNOT, NOT_RECORDED = VERDICTS

PLAN_GATE_LINE = re.compile(r"^- Plan-gate: (.*)$", re.M)
PLAN_GATE_AT_LINE_START = re.compile(r"(?m)^- Plan-gate: ")
PLAN_GATE_IN_SHELL = re.compile(r"(?m)(?:^|\\n|[\"'])- Plan-gate: ")
APPEND_TO_PROGRESS = re.compile(r"(?:>>|\btee\s+-a)\s*[\"']?[^\s;&|]*progress\.md\b")
CODE_REVIEW_LINE = re.compile(r"^- Code-review: (.*)$", re.M)
ROUND_NUM = re.compile(r"\bround (\d+)\b")
ROUND_RANGE = re.compile(r"\bround (\d+) \(([^)]*)\)")
RESTORE_LINE = re.compile(r"^- Restore: (.*)$", re.M)
RESTORE_COUNTS = re.compile(r"^(\d+) mutations? applied, (\d+) restored, git status clean\b")
BUDGET_LINE = re.compile(r"^- Budget: (.*)$", re.M)
BUDGET_ANY = re.compile(r"^- Budget\b.*$", re.M)
BUDGET_CORRECTION = re.compile(r"(?i)\bbudget\b")
REQUIRED_SLOTS = ("subagent-runs", "gate-rounds", "wall-clock", "tokens")

# The journal doubt rules (#479, owner option (a), default-deny). Named, never numbered.
# These constants are the whole of what the rules detect (BOUNDS).
RECORD_LINE = re.compile(r"^- (?:Plan-gate|Code-review|Restore|Budget): ")
HEADING = re.compile(r"^#+ ")
HEADING_STAMP = re.compile(r"^#+\s+(?:\S*\d:\d\S*)?")
POSTURE_SPAN = re.compile(
    r"(?i)\bplan-gate-inferred\b|\bplan-gate:? (?:always|conditional)(?![\w-])")
NAMES = {
    "architect": re.compile(r"(?i)\bplan-gate\b"),
    "code-review": re.compile(r"(?i)\bcode-review\b(?!=)"),
    "restore": re.compile(r"(?i)\brestor(?:e|ed)\b"),
    # No `budget`: parse_budget's BUDGET_CORRECTION already makes those rows cannot tell.
    "budget": re.compile(r"(?i)\b(?:mutation-survivors|ac-findings|gate-rounds)\b"
                         r"|(?<![\w-])(?:code-review|ac-verify)="),
}
_MARKER_WORD = r"(?:corrections?|retractions?|errat(?:um|a))\b"
MARKER = re.compile(r"(?i)^\s*(?:[-*+]\s+)?(?:[*_(\[]+\s*)?" + _MARKER_WORD +
                    r"|\bretract\w*|\berrat(?:um|a)\b")
MARKER_IN_HEADING = re.compile(r"(?i)\b" + _MARKER_WORD)
_ENTRY_NOUN = r"(?:lines?|entr(?:y|ies)|records?|blocks?)"
BACK_REFERENCE = re.compile(
    r"(?i)(?<!\d)\d{1,2}:\d{2}(?!\d)"
    r"|\b" + _ENTRY_NOUN + r" above\b"
    r"|\b(?:preceding|earlier|previous|prior) (?:[\w-]+ )?" + _ENTRY_NOUN + r"\b")
# Which doubt groups each journal-sourced kind reads; a Budget-sourced row reads "budget", and
# the Budget code-review round count also reads "code-review". reviewed-range and restore-clean
# never return match or mismatch today, so their entries have no effect until one does.
JOURNAL_GROUP = {"architect": "architect", "code-review-rounds": "code-review",
                 "reviewed-range": "code-review", "restore-counts": "restore",
                 "restore-clean": "restore"}

HARNESS_RUN = re.compile(r"mutate_verify\.py[\"']?\s+run\b")
HARNESS_HELP = re.compile(r"mutate_verify\.py[\"']?\s+(?:\S+\s+)?(?:-h|--help)\b")
TEXT_APPLIED = re.compile(
    r"^applied: (\d+) \(mutations that actually altered a file\), restored: (\d+)$", re.M)
TEXT_SURVIVOR = re.compile(r"^SURVIVOR \[[^\]]*\] .* x(\d+)", re.M)
TEXT_EXIT = re.compile(r"^exit \d+$", re.M)

RANGE_WHY = ("the engine has review prompts name ranges relative to HEAD, so prompt text "
             "does not establish the head a round read")
CLEAN_WHY = ("the capture does not attribute git status or git worktree list output "
             "after the run")
CLASS_A_WHY = ("the acceptance verifier returns free text, ac-findings is cumulative across "
               "rounds, and an asynchronous return may arrive outside the tool result")
NO_RUN_WHY = "no harness run seen, and an unseen run is not ruled out"
CONFLICT_WHY = ("%d launch(es) carry the acceptance-verifier literal and a review "
                "signature (acceptance_conflicts), so the review count is in doubt")
ATTEMPTS_WHY = ("the transcript counts acceptance-verifier launches, which are attempts, "
                "not rounds: a void attempt adds one and a Class B-only round adds none, so "
                "the count neither confirms nor refutes a record")
NAME_WHY = ("another journal line names this record's line or slot, so it may correct it "
            "(name rule)")
MARKER_WHY = ("a journal line is marked as a correction or retraction, and it may correct any "
              "record (marker rule)")
BACK_REFERENCE_WHY = ("a journal line carries a clock time or an anchored position, so it may "
                      "point back at an earlier entry and correct any record "
                      "(back-reference rule)")
LOWER_BOUND_WHY = ("the transcript count is a lower bound (a round can run unseen), so it "
                   "can refute a record but never confirm one")


class Refused(Exception):
    """The script will not report, and says why."""


# ------------------------------------------------------------- transcripts

def _text(content):
    """A tool_result's content as text, or None where it is neither a string nor text blocks."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if not (isinstance(block, dict) and block.get("type") == "text"
                    and isinstance(block.get("text"), str)):
                return None
            parts.append(block["text"])
        return "\n".join(parts)
    return None


def read_transcript(path, skip_sidechain, seen, into):
    """Read one transcript file into `into` (calls, results, unparseable).

    `seen` holds the tool_use ids already read, so a call is kept once across
    files. Where `skip_sidechain`, sidechain records are skipped, as
    `review_launches.read_parent` skips them.
    """
    with open(str(path), encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                into["unparseable"] += 1
                continue
            if not isinstance(rec, dict):
                into["unparseable"] += 1
                continue
            if skip_sidechain and rec.get("isSidechain"):
                continue
            msg = rec.get("message")
            content = msg.get("content") if isinstance(msg, dict) else None
            for block in (content if isinstance(content, list) else []):
                if not isinstance(block, dict):
                    continue
                if rec.get("type") == "assistant" and block.get("type") == "tool_use":
                    tid = block.get("id")
                    if isinstance(tid, str):
                        if tid in seen:
                            continue
                        seen.add(tid)
                    ts = rec.get("timestamp")
                    inp = block.get("input")
                    into["calls"].append({
                        "tool_use_id": tid, "file": str(path),
                        "epoch": replicate._epoch(ts) if isinstance(ts, str) else None,
                        "name": block.get("name"),
                        "input": inp if isinstance(inp, dict) else {}})
                elif rec.get("type") == "user" and block.get("type") == "tool_result":
                    tid = block.get("tool_use_id")
                    if isinstance(tid, str):
                        into["results"][tid] = _text(block.get("content"))


def read_all(pdir):
    """-> (parent, everything): each a dict of calls (time order), results and unparseable.

    `parent` follows `review_launches.read_parent` (parent files, sidechain
    skipped). `everything` reads every transcript whole, for the harness kinds.
    """
    parent = {"calls": [], "results": {}, "unparseable": 0}
    every = {"calls": [], "results": {}, "unparseable": 0}
    pseen, eseen = set(), set()
    for path in replicate.parent_files(pdir):
        read_transcript(path, True, pseen, parent)
    for path in replicate.all_transcripts(pdir):
        read_transcript(path, False, eseen, every)
    for t in (parent, every):
        t["calls"].sort(key=lambda c: (c["epoch"] is None, c["epoch"] or 0.0))
    return parent, every


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


# ------------------------------------------------------------------ records

def _one(paths, what):
    """-> (path or None, reason or None)."""
    if len(paths) == 1:
        return paths[0], None
    if not paths:
        return None, "no %s under stop/ledger/" % what
    return None, "%d %s files under stop/ledger/" % (len(paths), what)


def read_journal(rdir):
    """-> (text or None, reason or None)."""
    path, why = _one(sorted((rdir / "stop" / "ledger").rglob("progress.md")), "progress.md")
    if path is None:
        return None, why
    try:
        return path.read_text(encoding="utf-8", errors="replace"), None
    except OSError as exc:
        return None, "progress.md unreadable: %s" % exc


def read_stop_rounds(rdir):
    """-> (rounds dict or None, reason or None, present)."""
    path, why = _one(sorted((rdir / "stop" / "ledger").rglob("stops.jsonl")), "stops.jsonl")
    if path is None:
        return None, why, "no stops.jsonl" not in why
    try:
        lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    except (OSError, UnicodeDecodeError) as exc:
        return None, "stops.jsonl unreadable: %s" % exc, True
    if not lines:
        return None, None, False
    try:
        rec = json.loads(lines[-1])
    except ValueError:
        return None, "the last stop record is not JSON", True
    rounds = rec.get("rounds") if isinstance(rec, dict) else None
    if not isinstance(rounds, dict):
        return None, "the last stop record has no rounds object", True
    return rounds, None, True


def _split_outside_parens(text, sep):
    parts, depth, cur = [], 0, ""
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return None
        if ch == sep and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if depth:
        return None
    parts.append(cur)
    return parts


def parse_budget(journal):
    """-> (slots dict or None, reason or None, present).

    The engine's grammar: one physical line, `·`-separated `name=value` slots,
    split on the first `=`; the four required slots present; parentheses
    balanced. Any other `- Budget` line, or any other journal line that names the
    budget, makes the line unread.
    """
    found = BUDGET_LINE.findall(journal)
    if not BUDGET_ANY.search(journal):
        return None, None, False
    if len(BUDGET_ANY.findall(journal)) != len(found):
        return None, "a - Budget line not in the one-line `- Budget: ` form", True
    if len(set(found)) > 1:
        return None, "%d different - Budget: lines" % len(set(found)), True
    if any(BUDGET_CORRECTION.search(ln) and not ln.startswith("- Budget: ")
           for ln in journal.splitlines()):
        return None, "another journal line names the budget", True
    slots = {}
    for raw in found[0].split("·"):
        name, eq, value = raw.strip().partition("=")
        if not eq or not name or name in slots:
            return None, "Budget slot %r is not one name=value" % raw.strip(), True
        if _split_outside_parens(value, ",") is None:
            return None, "Budget slot %s has unbalanced parentheses" % name, True
        slots[name] = value.strip()
    missing = [s for s in REQUIRED_SLOTS if s not in slots]
    if missing:
        return None, "Budget line lacks required slot(s) %s" % ", ".join(missing), True
    return slots, None, True


def budget_int(slots, name):
    """A leading integer with an optional note, or None."""
    m = re.match(r"^(\d+)\s*(?:\(.*\))?$", slots.get(name, "") or "")
    return int(m.group(1)) if m else None


def gate_round(slots, gate):
    """-> (int or None, present)."""
    subs = _split_outside_parens(slots.get("gate-rounds", ""), ",") or []
    for sub in subs:
        name, eq, value = sub.strip().partition("=")
        if eq and name == gate:
            m = re.match(r"^(\d+)\s*(?:\(.*\))?$", value.strip())
            return (int(m.group(1)) if m else None), True
    return None, False


def journal_doubts(journal):
    """-> {group: reason} for the doubt groups the journal puts in doubt, and "*" for all.

    The marker reason overwrites "*" and the back-reference reason only fills it, so where both
    fire the marker reason is shown. Record lines are read by the marker rule only. A heading's
    first token is dropped before the back-reference rule when it carries a clock time (the
    entry's own timestamp). The name rule strips the posture field and `Plan-gate-inferred`
    before it looks for `Plan-gate`, and skips headings for the `Code-review` name only.
    """
    out = {}
    for line in journal.splitlines():
        heading = bool(HEADING.match(line))
        if MARKER.search(line) or (heading and MARKER_IN_HEADING.search(line)):
            out["*"] = MARKER_WHY
        if RECORD_LINE.match(line):
            continue
        if BACK_REFERENCE.search(HEADING_STAMP.sub("", line) if heading else line):
            out.setdefault("*", BACK_REFERENCE_WHY)
        for group, rx in NAMES.items():
            text = POSTURE_SPAN.sub("", line) if group == "architect" else line
            if group == "code-review" and heading:
                continue
            if rx.search(text):
                out.setdefault(group, NAME_WHY)
    return out


def apply_doubts(checks, doubts):
    """Turn a doubted journal- or Budget-sourced match or mismatch into cannot tell, keeping
    both values; `not recorded` and the stop record are left alone."""
    for c in checks:
        if c["verdict"] not in (MATCH, MISMATCH):
            continue
        if c["source"] == "budget":
            groups = ["budget"] + (["code-review"] if c["kind"] == "code-review-rounds" else [])
        elif c["source"] != "stop record" and c["kind"] in JOURNAL_GROUP:
            groups = [JOURNAL_GROUP[c["kind"]]]
        else:
            continue
        why = doubts.get("*") or next((doubts[g] for g in groups if g in doubts), None)
        if why:
            c["verdict"], c["reason"] = CANNOT, why
    return checks


# -------------------------------------------------------------- the checks

def row(kind, source, recorded, transcript, verdict, reason=None):
    return {"kind": kind, "source": source, "recorded": recorded,
            "transcript": transcript, "verdict": verdict, "reason": reason}


def all_cannot_tell(reason):
    return [row(k, "replicate", None, None, CANNOT, reason) for k in KINDS]


def check_architect(journal, jwhy, parent):
    if journal is None:
        return row("architect", "journal", None, None, CANNOT, jwhy)
    values = PLAN_GATE_LINE.findall(journal)
    if not values:
        return row("architect", "journal", None, None, NOT_RECORDED, "no - Plan-gate: line")
    kinds = set()
    for v in values:
        if v.startswith("n/a: architect skipped"):
            kinds.add("skipped")
        elif v.startswith("material") or v.startswith("no material change"):
            kinds.add("ran")
        else:
            kinds.add("unreadable")
    recorded = "/".join(sorted(kinds))
    if kinds != {"skipped"} and kinds != {"ran"}:
        return row("architect", "journal", recorded, None, CANNOT,
                   "the - Plan-gate: record is unreadable or conflicting")
    seen, why = _architect_transcript(parent)
    if seen is None:
        return row("architect", "journal", recorded, None, CANNOT, why)
    return row("architect", "journal", recorded, seen, MATCH if seen == recorded else MISMATCH)


def is_plan_gate_write(c):
    """A tool call that writes a `- Plan-gate:` line into progress.md, by its shape."""
    inp = c["input"]
    name = c["name"]
    path = inp.get("file_path")
    to_progress = isinstance(path, str) and path.endswith("progress.md")
    if name == "Write":
        return to_progress and bool(PLAN_GATE_AT_LINE_START.search(inp.get("content") or ""))
    if name == "Edit":
        return to_progress and bool(PLAN_GATE_AT_LINE_START.search(inp.get("new_string") or ""))
    if name == "MultiEdit":
        edits = inp.get("edits") if isinstance(inp.get("edits"), list) else []
        return to_progress and any(
            isinstance(e, dict) and PLAN_GATE_AT_LINE_START.search(e.get("new_string") or "")
            for e in edits)
    if name == "Bash":
        cmd = inp.get("command")
        return (isinstance(cmd, str) and bool(APPEND_TO_PROGRESS.search(cmd))
                and bool(PLAN_GATE_IN_SHELL.search(cmd)))
    return False


def _architect_transcript(parent):
    if parent["unparseable"]:
        return None, "%d unparseable parent line(s)" % parent["unparseable"]
    calls = parent["calls"]
    if any(c["epoch"] is None for c in calls):
        return None, "a parent tool call has no readable timestamp, so the order is unknown"
    if any(c["name"] == "SendMessage" for c in calls):
        return None, "a parent SendMessage may continue an architect without a launch"
    writes = [c for c in calls if is_plan_gate_write(c)]
    if not writes:
        return None, "no parent tool call writes the - Plan-gate: line"
    if len(writes) > 1:
        return None, "%d parent tool calls write a - Plan-gate: line" % len(writes)
    anchor = writes[0]
    before = [c for c in calls if c["epoch"] < anchor["epoch"]]
    if any(any("- Plan-gate:" in s for s in _strings(c["input"])) for c in before):
        return None, "a parent call before the write names - Plan-gate: (maybe an unrecognized write)"
    if any(c["name"] in review_launches.LAUNCH_TOOLS
           and c["input"].get("subagent_type") == DESIGN_AGENT_TYPE for c in before):
        return "ran", None
    return None, "no architect launch seen before the write; an unseen one is not ruled out"


def check_rounds(journal, jwhy, slots, bwhy, bpresent, stop, swhy, spresent, launches,
                 acceptance=(None, "acceptance launches not read")):
    out = []
    t_rounds, t_why = launches
    if journal is None:
        out.append(row("code-review-rounds", "journal", None, t_rounds, CANNOT, jwhy))
    else:
        nums = [int(n) for line in CODE_REVIEW_LINE.findall(journal)
                for n in ROUND_NUM.findall(line)]
        out.append(_compare("code-review-rounds", "journal", max(nums) if nums else None,
                            t_rounds, t_why, present=bool(nums)))
    out.append(_stop_source("code-review-rounds", "code-review", stop, swhy, spresent,
                            t_rounds, t_why))
    out.append(_budget_source("code-review-rounds", "code-review", slots, bwhy, bpresent,
                              t_rounds, t_why))
    a_value, a_why = acceptance
    out.append(_stop_source("acceptance-rounds", "ac-verify", stop, swhy, spresent, a_value,
                            a_why, compare=_no_verdict))
    out.append(_budget_source("acceptance-rounds", "ac-verify", slots, bwhy, bpresent, a_value,
                              a_why, compare=_no_verdict))
    return out


def _stop_source(kind, key, stop, swhy, spresent, t_value, t_why, compare=None):
    if not spresent:
        return row(kind, "stop record", None, t_value, NOT_RECORDED, "no stop record")
    if stop is None:
        return row(kind, "stop record", None, t_value, CANNOT, swhy)
    if key not in stop:
        return row(kind, "stop record", None, t_value, CANNOT,
                   "the stop record's rounds has no %r" % key)
    value = stop[key]
    if value is None:
        return row(kind, "stop record", None, t_value, CANNOT, "the stop record's count is null")
    if not isinstance(value, int) or isinstance(value, bool):
        return row(kind, "stop record", value, t_value, CANNOT,
                   "the stop record's count is not an integer")
    return (compare or _compare)(kind, "stop record", value, t_value, t_why, present=True)


def _budget_source(kind, gate, slots, bwhy, bpresent, t_value, t_why, compare=None):
    if not bpresent:
        return row(kind, "budget", None, t_value, NOT_RECORDED, "no - Budget: line")
    if slots is None:
        return row(kind, "budget", None, t_value, CANNOT, bwhy)
    value, present = gate_round(slots, gate)
    if not present:
        return row(kind, "budget", None, t_value, NOT_RECORDED, "gate-rounds has no %s=" % gate)
    if value is None:
        return row(kind, "budget", None, t_value, CANNOT, "gate-rounds %s= is not a count" % gate)
    return (compare or _compare)(kind, "budget", value, t_value, t_why, present=True)


def _no_verdict(kind, source, recorded, t_value, t_why, present):
    """Show both values and never return a verdict (the acceptance launch count)."""
    if not present:
        return row(kind, source, None, t_value, NOT_RECORDED, "no record")
    return row(kind, source, recorded, t_value, CANNOT,
               t_why if t_value is None else ATTEMPTS_WHY)


def _compare(kind, source, recorded, t_value, t_why, present):
    if not present:
        return row(kind, source, None, t_value, NOT_RECORDED, "no record")
    if t_value is None:
        return row(kind, source, recorded, None, CANNOT, t_why)
    if t_value > recorded:
        return row(kind, source, recorded, t_value, MISMATCH)
    return row(kind, source, recorded, t_value, CANNOT, LOWER_BOUND_WHY)


def check_ranges(journal, jwhy):
    if journal is None:
        return [row("reviewed-range", "journal", None, None, CANNOT, jwhy)]
    recorded = {}
    for line in CODE_REVIEW_LINE.findall(journal):
        for n, text in ROUND_RANGE.findall(line):
            recorded.setdefault(int(n), []).append(text.strip())
    if not recorded:
        return [row("reviewed-range", "journal", None, None, NOT_RECORDED,
                    "no round range on a - Code-review: line")]
    return [row("reviewed-range", "journal round %d" % n, sorted(set(recorded[n])), None,
                CANNOT, RANGE_WHY) for n in sorted(recorded)]


# --------------------------------------------------------- harness kinds

def parse_harness(text):
    """-> dict(applied, restored, survivors, groups) or None from one run's output."""
    if text is None:
        return None
    out = []
    m = TEXT_APPLIED.search(text)
    if m and TEXT_EXIT.search(text):
        counts = [int(x) for x in TEXT_SURVIVOR.findall(text)]
        out.append({"applied": int(m.group(1)), "restored": int(m.group(2)),
                    "survivors": sum(counts), "groups": len(counts)})
    i, j = text.find("{"), text.rfind("}")
    if i != -1 and j > i:
        try:
            rep = json.loads(text[i:j + 1])
        except ValueError:
            rep = None
        if isinstance(rep, dict) and isinstance(rep.get("results"), list) \
                and isinstance(rep.get("applied"), int) and isinstance(rep.get("restored"), int):
            real = [r for r in rep["results"] if isinstance(r, dict)
                    and r.get("expect") == "killed" and r.get("outcome") == "survived"]
            groups = rep.get("survivor_groups")
            out.append({"applied": rep["applied"], "restored": rep["restored"],
                        "survivors": len(real),
                        "groups": len(groups) if isinstance(groups, list) else None})
    if len(out) == 1:
        return out[0]
    if len(out) == 2 and out[0] == out[1]:
        return out[0]
    return None


def harness_runs(every):
    """-> (runs, notes). runs: [parsed or None] in time order; notes: reasons the set of
    runs may be incomplete."""
    runs, notes = [], []
    for c in every["calls"]:
        if c["name"] != "Bash":
            continue
        cmd = c["input"].get("command")
        if not isinstance(cmd, str) or "mutate_verify" not in cmd:
            continue
        if HARNESS_RUN.search(cmd):
            runs.append(parse_harness(every["results"].get(c["tool_use_id"])))
        elif not HARNESS_HELP.search(cmd):
            notes.append("a Bash command names mutate_verify in a form this script does not read")
    if every["unparseable"]:
        notes.append("%d unparseable transcript line(s)" % every["unparseable"])
    return runs, notes


def _runs_shown(runs):
    if not runs:
        return "no run seen"
    return "; ".join("run %d: %s" % (i + 1, "unreadable" if r is None else
                     "applied %d, restored %d, survivors %d" % (r["applied"], r["restored"],
                                                               r["survivors"]))
                     for i, r in enumerate(runs))


def _single_run(runs, notes):
    """-> (the one readable run, None) or (None, reason)."""
    if not runs or notes:
        return None, "; ".join(([] if runs else [NO_RUN_WHY]) + notes)
    if len(runs) > 1:
        return None, "%d harness runs; the record does not say which it describes" % len(runs)
    if runs[0] is None:
        return None, "the harness run's output is unreadable"
    return runs[0], None


def check_restore(journal, jwhy, runs, notes):
    shown = _runs_shown(runs)
    if journal is None:
        return [row("restore-counts", "journal", None, shown, CANNOT, jwhy),
                row("restore-clean", "journal", None, None, CANNOT, jwhy)]
    lines = RESTORE_LINE.findall(journal)
    if not lines:
        return [row("restore-counts", "journal", None, shown, NOT_RECORDED, "no - Restore: line"),
                row("restore-clean", "journal", None, None, NOT_RECORDED, "no - Restore: line")]
    if len({ln.strip() for ln in lines}) > 1:
        why = "%d different - Restore: lines" % len({ln.strip() for ln in lines})
        return [row("restore-counts", "journal", None, shown, CANNOT, why),
                row("restore-clean", "journal", None, None, CANNOT, why)]
    rec = lines[-1].strip()
    no_clean = row("restore-clean", "journal", rec, None, NOT_RECORDED,
                   "the record makes no clean claim")
    if rec.startswith("n/a: no mutation applied"):
        if any(r is not None and r["applied"] > 0 for r in runs):
            return [row("restore-counts", "journal", rec, shown, MISMATCH), no_clean]
        return [row("restore-counts", "journal", rec, shown, CANNOT,
                    "; ".join([NO_RUN_WHY] + notes) if not runs
                    else "no readable run applied a mutation"), no_clean]
    if rec.startswith("finding"):
        run, why = _single_run(runs, notes)
        if run is not None and run["applied"] != run["restored"]:
            return [row("restore-counts", "journal", rec, shown, MATCH), no_clean]
        return [row("restore-counts", "journal", rec, shown, CANNOT,
                    why or "the transcript does not show the counts disagreeing"), no_clean]
    m = RESTORE_COUNTS.match(rec)
    if not m:
        why = "a - Restore: form this script does not read"
        return [row("restore-counts", "journal", rec, shown, CANNOT, why),
                row("restore-clean", "journal", rec, None, CANNOT, why)]
    clean = row("restore-clean", "journal", rec, None, CANNOT, CLEAN_WHY)
    run, why = _single_run(runs, notes)
    if run is None:
        return [row("restore-counts", "journal", rec, shown, CANNOT, why), clean]
    want = (int(m.group(1)), int(m.group(2)))
    return [row("restore-counts", "journal", rec, shown,
                MATCH if (run["applied"], run["restored"]) == want else MISMATCH), clean]


def check_class_b(slots, bwhy, bpresent, runs, notes):
    shown = _runs_shown(runs)
    if not bpresent:
        return row("class-b", "budget", None, shown, NOT_RECORDED, "no - Budget: line")
    if slots is None:
        return row("class-b", "budget", None, shown, CANNOT, bwhy)
    raw = slots.get("mutation-survivors")
    if raw is None:
        return row("class-b", "budget", None, shown, NOT_RECORDED, "no mutation-survivors slot")
    if raw.startswith("n/a"):
        if any(r is not None and r["applied"] > 0 for r in runs):
            return row("class-b", "budget", raw, shown, MISMATCH)
        return row("class-b", "budget", raw, shown, CANNOT,
                   "; ".join([NO_RUN_WHY] + notes) if not runs
                   else "no readable run applied a mutation")
    n = budget_int(slots, "mutation-survivors")
    if n is None:
        return row("class-b", "budget", raw, shown, CANNOT, "not a count")
    run, why = _single_run(runs, notes)
    if run is None:
        return row("class-b", "budget", raw, shown, CANNOT, why)
    survivors, groups = run["survivors"], run["groups"]
    shown = "%d survivor(s) in %s group(s)" % (survivors, "?" if groups is None else groups)
    if groups is not None and survivors != groups and n in (survivors, groups):
        return row("class-b", "budget", raw, shown, CANNOT,
                   "the engine calls a repeated survivor one signal, not N findings, and does "
                   "not say which count mutation-survivors= carries")
    if n == survivors or (groups is not None and n == groups):
        return row("class-b", "budget", raw, shown, MATCH)
    return row("class-b", "budget", raw, shown, MISMATCH)


def check_class_a(slots, bwhy, bpresent):
    if not bpresent:
        return row("class-a", "budget", None, None, NOT_RECORDED, "no - Budget: line")
    if slots is None:
        return row("class-a", "budget", None, None, CANNOT, bwhy)
    if "ac-findings" not in slots:
        return row("class-a", "budget", None, None, NOT_RECORDED, "no ac-findings slot")
    return row("class-a", "budget", slots["ac-findings"], None, CANNOT, CLASS_A_WHY)


# ---------------------------------------------------------------- replicate

def rollup(checks):
    """-> {kind: verdict}: any mismatch, else any cannot tell, else any match, else not recorded."""
    out = {}
    for k in KINDS:
        vs = [c["verdict"] for c in checks if c["kind"] == k]
        out[k] = next((v for v in (MISMATCH, CANNOT, MATCH) if v in vs), NOT_RECORDED)
    return out


def check_replicate(arm, rdir):
    rdir = pathlib.Path(rdir)
    base = {"replicate": rdir.name, "arm": arm, "plugin_commit": None}
    checks = _checks(rdir, base)
    return dict(base, checks=checks, rollup=rollup(checks))


def _checks(rdir, base):
    try:
        env = json.loads((rdir / "environment.json").read_text())
        if not isinstance(env, dict):
            raise ValueError("not an object")
    except (OSError, ValueError) as exc:
        return all_cannot_tell("environment.json unreadable: %s" % exc)
    commit = env.get("plugin_commit")
    base["plugin_commit"] = commit if isinstance(commit, str) else None
    try:
        pdir = replicate.project_dir(rdir)
        parent, every = read_all(pdir)
        counted = review_launches.count(rdir)
    except (replicate.Refused, OSError, ValueError) as exc:
        return all_cannot_tell("transcripts not read: %s" % exc)
    launches = (counted["review_rounds"], counted["review_rounds_reason"])
    if counted["acceptance_conflicts"]:
        launches = (None, CONFLICT_WHY % len(counted["acceptance_conflicts"]))
    acceptance = (counted["spawned"]["ac-verify-launches"], counted["spawned_reason"])

    journal, jwhy = read_journal(rdir)
    slots, bwhy, bpresent = (parse_budget(journal) if journal is not None
                             else (None, jwhy, True))
    stop, swhy, spresent = read_stop_rounds(rdir)
    runs, notes = harness_runs(every)

    checks = [check_architect(journal, jwhy, parent)]
    checks += check_rounds(journal, jwhy, slots, bwhy, bpresent, stop, swhy, spresent, launches,
                           acceptance)
    checks += check_ranges(journal, jwhy)
    checks += check_restore(journal, jwhy, runs, notes)
    checks.append(check_class_b(slots, bwhy, bpresent, runs, notes))
    checks.append(check_class_a(slots, bwhy, bpresent))
    return apply_doubts(checks, journal_doubts(journal)) if journal is not None else checks


def parse_replicate(spec):
    arm, sep, path = spec.partition(":")
    if not sep or not arm or not path:
        raise Refused("--replicate wants <arm>:<dir>, got %r" % spec)
    try:
        blind_eval.check_name(arm, "arm")
    except blind_eval.Refused as exc:
        raise Refused(str(exc))
    rdir = pathlib.Path(path).expanduser().resolve()
    if not rdir.is_dir():
        raise Refused("%s is not a directory" % rdir)
    return arm, rdir


def report(specs):
    rows, seen = [], set()
    for arm, rdir in specs:
        if rdir in seen:
            raise Refused("replicate %s given twice" % rdir)
        seen.add(rdir)
        rows.append(check_replicate(arm, rdir))
    arms = {}
    for r in rows:
        a = arms.setdefault(r["arm"], {"replicates": 0, "with_mismatch": 0,
                                       "with_cannot_tell_no_mismatch": 0,
                                       "kinds": {k: {v: 0 for v in VERDICTS} for k in KINDS}})
        a["replicates"] += 1
        verdicts = set(r["rollup"].values())
        if MISMATCH in verdicts:
            a["with_mismatch"] += 1
        elif CANNOT in verdicts:
            a["with_cannot_tell_no_mismatch"] += 1
        for k, v in r["rollup"].items():
            a["kinds"][k][v] += 1
    return {"replicates": rows, "arms": arms}


def _fmt(v):
    if v is None:
        return "-"
    return v if isinstance(v, str) else json.dumps(v)


def render(rep):
    out = []
    for r in rep["replicates"]:
        out.append("%s  arm=%s  plugin_commit=%s" % (r["replicate"], r["arm"],
                                                     r["plugin_commit"] or "-"))
        for c in r["checks"]:
            line = "  %-19s %-17s %-12s recorded=%s  transcript=%s" % (
                c["kind"], c["source"], c["verdict"], _fmt(c["recorded"]), _fmt(c["transcript"]))
            if c["reason"]:
                line += "  (%s)" % c["reason"]
            out.append(line)
    out.append("")
    out.append("By arm, in replicates (each replicate's checks roll up to one verdict per kind: "
               "any mismatch, else any cannot tell, else any match, else not recorded).")
    out.append("Per kind: match / mismatch / cannot tell / not recorded.")
    for arm, a in sorted(rep["arms"].items()):
        out.append("  %s: %d replicate(s); %d with at least one mismatch; %d with a cannot "
                   "tell and no mismatch" % (arm, a["replicates"], a["with_mismatch"],
                                             a["with_cannot_tell_no_mismatch"]))
        for k in KINDS:
            n = a["kinds"][k]
            out.append("    %-19s %d / %d / %d / %d" % (k, n[MATCH], n[MISMATCH], n[CANNOT],
                                                       n[NOT_RECORDED]))
    out.append("")
    out.append("This report decides nothing about admissibility.")
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--replicate", action="append", required=True, metavar="ARM:DIR")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        rep = report([parse_replicate(s) for s in a.replicate])
    except Refused as exc:
        sys.stderr.write("record_check: refused: %s\n" % exc)
        return 2
    sys.stdout.write(json.dumps(rep, indent=2) + "\n" if a.json else render(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
