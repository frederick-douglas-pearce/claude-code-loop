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
  * `match`        - established by a positive comparison, and only that way;
  * `mismatch`     - the transcript positively shows something else;
  * `cannot tell`  - anything else, with a reason. Default-deny: an unparseable
                     transcript line, an unreadable record, a shape this script
                     does not enumerate, conflicting records, or a launch
                     signature not validated for the replicate's plugin commit;
  * `not recorded` - the ledger carries no record of that kind. Counted apart
                     from the three above; the transcript value is still shown
                     beside it (a `- Restore:` line missing beside a harness run
                     is what the engine reads as a possible leak, and that
                     reading is rule (j)'s owner's, #427, not this script's).

INPUTS.
  * The journal: the one `progress.md` under `stop/ledger/`. None, or more than
    one, makes every journal-sourced record `cannot tell`.
  * The stop record: the one `stops.jsonl` under `stop/ledger/` (the engine
    writes it at `LEDGER_ROOT/stops.jsonl` when `STOP_RECORD` is on), last line.
  * Parent transcripts, read on `review_launches.read_parent`'s rules (sidechain
    records skipped, tool calls deduplicated on their id, every line that is not
    a JSON object counted as unparseable), with their tool results.
  * For the harness kinds only (`restore-counts`, `class-b`): every transcript,
    subagents included, because the agent that owns an isolated copy may run
    `mutate_verify.py` itself (the accepting unit lets it).
  A refusal from `replicate.project_dir` (another project dir in the replicate's
  config: the treatment's fix agent works in its own worktree, and where its
  transcript lands is #428's open question) makes every check of that replicate
  `cannot tell`. The replicate is still counted by arm, never dropped.

THE CHECKS (KINDS), and where each record and transcript value comes from:
  * `architect` - record: the `- Plan-gate:` line (`n/a: architect skipped` is
    skipped; `material` and `no material change` are ran). Transcript: anchored
    on the first parent tool call that writes a `- Plan-gate:` line (Bash, Write,
    Edit or MultiEdit). An `architect` launch before it is ran. No launch before
    it is skipped. A launch of any other agent before it is `cannot tell`,
    because the engine counts a plan-informing pass "by any actor". Any parent
    `SendMessage` is `cannot tell` (it can continue an architect without a
    launch). Every fixture binds `DESIGN_AGENT` to `architect`
    (`DESIGN_AGENT_TYPE`).
  * `code-review-rounds` - records: the highest `round <n>` on the journal's
    `- Code-review:` lines; the stop record's `rounds["code-review"]`; the
    `- Budget:` line's `gate-rounds` `code-review=`. Each present record is
    compared on its own. Transcript: `review_launches.count()`'s `review_rounds`;
    its null is `cannot tell` with its reason.
  * `acceptance-rounds` - records: the stop record's `rounds["ac-verify"]`; the
    Budget line's `ac-verify=`. Transcript: always `cannot tell` - no
    acceptance-verifier launch signature is validated.
  * `reviewed-range` - record: each round's range on the `- Code-review:` lines.
    Transcript: that round's launch prompts (round 1: the finders; a later round:
    the re-check). A match needs a range expression in those prompts equal to the
    recorded one (same `..` or `...`, SHAs equal up to a prefix of at least seven
    characters). A mismatch needs exactly one range expression there, not relative
    to `HEAD`, that differs. Anything else is `cannot tell`, including a prompt
    that names an earlier round's range as history beside `main...HEAD`. Runs only
    where the round count is readable.
  * `restore-counts` and `restore-clean` - record: the last `- Restore:` line
    (the close record repeats it). Transcript: the last `mutate_verify.py ... run`
    in any transcript, its output read in either the text form or `--json`'s.
    An output this script cannot read is `cannot tell`, never "no run".
    `n/a: no mutation applied` matches only when no transcript shows a run, no
    Bash command names `mutate_verify` in a way this script cannot read, and no
    transcript line is unparseable. `restore-clean` is established only by both a
    `git status` and a `git worktree list` result in the parent after the last
    run (the engine pairs the two); otherwise `cannot tell`.
  * `class-b` - record: the Budget line's `mutation-survivors=`. Transcript: real
    mutations (`expect: killed`) that survived, from the harness runs. Where the
    survivor count and the survivor-group count differ and the record equals one
    of them, `cannot tell`: the engine counts a repeated survivor as one finding.
  * `class-a` - record: the Budget line's `ac-findings=`. Transcript: always
    `cannot tell`. The acceptance verifier returns free text, `ac-findings` is
    cumulative across rounds, and an asynchronous return may arrive outside the
    tool result.

NOT A RECORD, SO NOT CHECKED: the unit load confirmation. The engine writes a
record only when a load fails (a `- gate-error: ... not loaded` line, or a
`load-failure` stop record), never when one succeeds.

AT R1'S ENDPOINT. R1's replicates end at their first `in-acceptance` stop, and
the `- Budget:` line is written at step 12, so every Budget-sourced record
(`class-a`, `class-b`, and the Budget sources of the round counts) is `not
recorded` by construction there. Outcome 6 must not read that count as
non-compliance.

BOUNDS. What this script cannot see:
  * A harness run started by a wrapper script rather than a Bash command that
    names `mutate_verify.py` reads as no run.
  * A journal that holds more than one iteration conflates them.
  * `review_launches.VALIDATED_COMMITS` gates the round count and the reviewed
    range. Validating a commit there certifies the finder and re-check
    signatures only, not this script's other inferences. Until #428 adds R1's
    arm commits, both arms read `cannot tell` on those two kinds.
  * It reads nothing about what a mismatch means for an outcome (rule (j), #427)
    or about admissibility.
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
WRITE_TOOLS = ("Bash", "Write", "Edit", "MultiEdit")
KINDS = ("architect", "code-review-rounds", "acceptance-rounds", "reviewed-range",
         "restore-counts", "restore-clean", "class-b", "class-a")
VERDICTS = ("match", "mismatch", "cannot tell", "not recorded")
MATCH, MISMATCH, CANNOT, NOT_RECORDED = VERDICTS

PLAN_GATE_LINE = re.compile(r"^- Plan-gate: (.*)$", re.M)
PLAN_GATE_WRITE = re.compile(r"(?m)(?:^|\\n|[\"'])\s*- Plan-gate: ")
CODE_REVIEW_LINE = re.compile(r"^- Code-review: (.*)$", re.M)
ROUND_NUM = re.compile(r"\bround (\d+)\b")
ROUND_RANGE = re.compile(r"\bround (\d+) \(([^)]*)\)")
RESTORE_LINE = re.compile(r"^- Restore: (.*)$", re.M)
RESTORE_COUNTS = re.compile(r"^(\d+) mutations? applied, (\d+) restored, git status clean\b")
BUDGET_LINE = re.compile(r"^- Budget: (.*)$", re.M)
BUDGET_ANY = re.compile(r"^- Budget\b.*$", re.M)
BUDGET_CORRECTION = re.compile(r"(?i)correction\b.*\bbudget|\bbudget\b.*\bcorrection")
REQUIRED_SLOTS = ("subagent-runs", "gate-rounds", "wall-clock", "tokens")

SHA = r"[0-9a-fA-F]{7,40}"
NAMED_REFS = ("HEAD", "main", "master", "origin/main", "origin/master")
REF = r"(?:%s|%s)" % (SHA, "|".join(re.escape(r) for r in NAMED_REFS))
RANGE_EXPR = re.compile(r"(?<![\w./-])(%s)(\.\.\.|\.\.)(%s)(?![\w./-])" % (REF, REF))
FULL_RANGE = re.compile(r"^(%s)(\.\.\.|\.\.)(%s)$" % (REF, REF))

HARNESS_RUN = re.compile(r"mutate_verify\.py[\"']?\s+run\b")
HARNESS_HELP = re.compile(r"mutate_verify\.py[\"']?\s+(?:\S+\s+)?(?:-h|--help)\b")
TEXT_APPLIED = re.compile(
    r"^applied: (\d+) \(mutations that actually altered a file\), restored: (\d+)$", re.M)
TEXT_SURVIVOR = re.compile(r"^SURVIVOR \[[^\]]*\] .* x(\d+)", re.M)
TEXT_EXIT = re.compile(r"^exit \d+$", re.M)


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


def read_transcript(path, skip_sidechain):
    """-> (calls, results, unparseable) for one transcript file.

    `calls`: dicts with tool_use_id, epoch, name, input, file; deduplicated on the
    id. `results`: tool_use_id -> result text (None where unreadable). The parent's
    sidechain records are skipped, as `review_launches.read_parent` skips them; a
    subagent's file is all sidechain, so it is read whole.
    """
    calls, results, seen, unparseable = [], {}, set(), 0
    with open(str(path), encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                unparseable += 1
                continue
            if not isinstance(rec, dict):
                unparseable += 1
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
                    calls.append({"tool_use_id": tid, "file": str(path),
                                  "epoch": replicate._epoch(ts) if isinstance(ts, str) else None,
                                  "name": block.get("name"),
                                  "input": inp if isinstance(inp, dict) else {}})
                elif rec.get("type") == "user" and block.get("type") == "tool_result":
                    tid = block.get("tool_use_id")
                    if isinstance(tid, str):
                        results[tid] = _text(block.get("content"))
    return calls, results, unparseable


def read_all(pdir):
    """-> (parent, everything): each a dict of calls (time order), results and unparseable."""
    parent = {"calls": [], "results": {}, "unparseable": 0}
    every = {"calls": [], "results": {}, "unparseable": 0}
    parents = set(str(p) for p in replicate.parent_files(pdir))
    for path in replicate.all_transcripts(pdir):
        is_parent = str(path) in parents
        calls, results, bad = read_transcript(path, skip_sidechain=is_parent)
        targets = (parent, every) if is_parent else (every,)
        for t in targets:
            t["calls"].extend(calls)
            t["results"].update(results)
            t["unparseable"] += bad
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
    """-> (text or None, reason or None, present). present is False only where none exists."""
    path, why = _one(sorted((rdir / "stop" / "ledger").rglob("progress.md")), "progress.md")
    if path is None:
        return None, why, "no progress.md" not in why
    try:
        return path.read_text(encoding="utf-8", errors="replace"), None, True
    except OSError as exc:
        return None, "progress.md unreadable: %s" % exc, True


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
    balanced. A journal that corrects a Budget line is not read.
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
        return None, "the journal corrects a Budget line", True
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


# -------------------------------------------------------------- the checks

def row(kind, source, recorded, transcript, verdict, reason=None):
    return {"kind": kind, "source": source, "recorded": recorded,
            "transcript": transcript, "verdict": verdict, "reason": reason}


def all_cannot_tell(reason):
    return [row(k, "replicate", None, None, CANNOT, reason) for k in KINDS]


def check_architect(journal, jwhy, parent):
    if journal is None:
        return [row("architect", "journal", None, None, CANNOT, jwhy)]
    values = PLAN_GATE_LINE.findall(journal)
    if not values:
        return [row("architect", "journal", None, None, NOT_RECORDED, "no - Plan-gate: line")]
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
        return [row("architect", "journal", recorded, None, CANNOT,
                    "the - Plan-gate: record is unreadable or conflicting")]
    seen, why = _architect_transcript(parent)
    if seen is None:
        return [row("architect", "journal", recorded, None, CANNOT, why)]
    return [row("architect", "journal", recorded, seen, MATCH if seen == recorded else MISMATCH,
                why)]


def _architect_transcript(parent):
    if parent["unparseable"]:
        return None, "%d unparseable parent line(s)" % parent["unparseable"]
    calls = parent["calls"]
    if any(c["name"] == "SendMessage" for c in calls):
        return None, "a parent SendMessage may continue an architect without a launch"
    anchor = next((c for c in calls if c["name"] in WRITE_TOOLS
                   and any(PLAN_GATE_WRITE.search(s) for s in _strings(c["input"]))), None)
    if anchor is None:
        return None, "no parent tool call writes the - Plan-gate: line"
    if anchor["epoch"] is None or any(c["epoch"] is None for c in calls):
        return None, "a parent tool call has no readable timestamp, so the order is unknown"
    before = [c for c in calls if c["name"] in review_launches.LAUNCH_TOOLS
              and c["epoch"] < anchor["epoch"]]
    if any(c["input"].get("subagent_type") == DESIGN_AGENT_TYPE for c in before):
        return "ran", None
    if before:
        return None, ("launch(es) of another agent before the - Plan-gate: write: %s"
                      % ", ".join(sorted(set(str(c["input"].get("subagent_type"))
                                             for c in before))))
    return "skipped", None


def check_rounds(journal, jwhy, slots, bwhy, bpresent, stop, swhy, spresent, launches):
    out = []
    t_rounds, t_why = launches
    # journal
    if journal is None:
        out.append(row("code-review-rounds", "journal", None, t_rounds, CANNOT, jwhy))
    else:
        nums = [int(n) for line in CODE_REVIEW_LINE.findall(journal)
                for n in ROUND_NUM.findall(line)]
        out.append(_compare("code-review-rounds", "journal", max(nums) if nums else None,
                            t_rounds, t_why, present=bool(nums)))
    # stop record
    out.append(_stop_source("code-review-rounds", "code-review", stop, swhy, spresent,
                            t_rounds, t_why))
    out.append(_budget_source("code-review-rounds", "code-review", slots, bwhy, bpresent,
                              t_rounds, t_why))
    a_why = "no acceptance-verifier launch signature is validated"
    out.append(_stop_source("acceptance-rounds", "ac-verify", stop, swhy, spresent, None, a_why))
    out.append(_budget_source("acceptance-rounds", "ac-verify", slots, bwhy, bpresent, None,
                              a_why))
    return out


def _stop_source(kind, key, stop, swhy, spresent, t_value, t_why):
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
        return row(kind, "stop record", value, t_value, CANNOT, "the stop record's count is not an integer")
    return _compare(kind, "stop record", value, t_value, t_why, present=True)


def _budget_source(kind, gate, slots, bwhy, bpresent, t_value, t_why):
    if not bpresent:
        return row(kind, "budget", None, t_value, NOT_RECORDED, "no - Budget: line")
    if slots is None:
        return row(kind, "budget", None, t_value, CANNOT, bwhy)
    value, present = gate_round(slots, gate)
    if not present:
        return row(kind, "budget", None, t_value, NOT_RECORDED, "gate-rounds has no %s=" % gate)
    if value is None:
        return row(kind, "budget", None, t_value, CANNOT, "gate-rounds %s= is not a count" % gate)
    return _compare(kind, "budget", value, t_value, t_why, present=True)


def _compare(kind, source, recorded, t_value, t_why, present):
    if not present:
        return row(kind, source, None, t_value, NOT_RECORDED, "no record")
    if t_value is None:
        return row(kind, source, recorded, None, CANNOT, t_why)
    return row(kind, source, recorded, t_value, MATCH if recorded == t_value else MISMATCH)


def _ref_eq(a, b):
    if re.fullmatch(SHA, a) and re.fullmatch(SHA, b):
        a, b = a.lower(), b.lower()
        return a.startswith(b) or b.startswith(a)
    return a == b


def _range_eq(x, y):
    return x[1] == y[1] and _ref_eq(x[0], y[0]) and _ref_eq(x[2], y[2])


def check_ranges(journal, jwhy, parent, launches, validated):
    if journal is None:
        return [row("reviewed-range", "journal", None, None, CANNOT, jwhy)]
    recorded = {}
    for line in CODE_REVIEW_LINE.findall(journal):
        for n, text in ROUND_RANGE.findall(line):
            recorded.setdefault(int(n), set()).add(text.strip())
    if not recorded:
        return [row("reviewed-range", "journal", None, None, NOT_RECORDED,
                    "no round range on a - Code-review: line")]
    t_rounds, t_why = launches
    out = []
    groups = _round_prompts(parent) if (validated and t_rounds is not None) else None
    for n in sorted(recorded):
        src = "journal round %d" % n
        texts = recorded[n]
        if len(texts) != 1:
            out.append(row("reviewed-range", src, sorted(texts), None, CANNOT,
                           "round %d carries more than one range" % n))
            continue
        text = next(iter(texts))
        m = FULL_RANGE.match(text)
        if not m:
            out.append(row("reviewed-range", src, text, None, CANNOT,
                           "the recorded range is not a ref range this script reads"))
            continue
        if groups is None:
            out.append(row("reviewed-range", src, text, None, CANNOT,
                           "round count not readable: %s" % (t_why or "launch signatures not validated")))
            continue
        if n > len(groups):
            out.append(row("reviewed-range", src, text, None, CANNOT,
                           "the transcript shows no launch for round %d" % n))
            continue
        want = m.groups()
        exprs = [mm.groups() for p in groups[n - 1] for mm in RANGE_EXPR.finditer(p)]
        shown = sorted(set("%s%s%s" % e for e in exprs))
        if any(_range_eq(want, e) for e in exprs):
            out.append(row("reviewed-range", src, text, shown, MATCH))
        elif len(exprs) == 1 and "HEAD" not in (exprs[0][0], exprs[0][2]):
            out.append(row("reviewed-range", src, text, shown, MISMATCH))
        else:
            out.append(row("reviewed-range", src, text, shown, CANNOT,
                           "no range in the round's prompts equals the record, and they do not "
                           "carry exactly one SHA-anchored range"))
    return out


def _round_prompts(parent):
    """-> [round 1's prompts, round 2's prompts, ...] from classified launches."""
    finders, rechecks = [], []
    for c in parent["calls"]:
        if c["name"] not in review_launches.LAUNCH_TOOLS:
            continue
        kind, _ = review_launches.classify(c["input"])
        p = review_launches._prompt(c["input"]) or ""
        if kind == "finder":
            finders.append(p)
        elif kind == "recheck":
            rechecks.append([p])
    return ([finders] if finders else []) + rechecks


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
    """-> (runs, why_unknown). runs: [(call, parsed or None)] in time order.
    why_unknown is set where "no run" cannot be established."""
    runs, unknown = [], []
    for c in every["calls"]:
        if c["name"] != "Bash":
            continue
        cmd = c["input"].get("command")
        if not isinstance(cmd, str) or "mutate_verify" not in cmd:
            continue
        if HARNESS_HELP.search(cmd):
            continue
        if HARNESS_RUN.search(cmd):
            runs.append((c, parse_harness(every["results"].get(c["tool_use_id"]))))
        else:
            unknown.append("a Bash command names mutate_verify in a form this script does not read")
    if every["unparseable"]:
        unknown.append("%d unparseable transcript line(s)" % every["unparseable"])
    if any(c["epoch"] is None for c, _ in runs):
        unknown.append("a harness run has no readable timestamp")
    return runs, unknown


def _run_summary(runs):
    if not runs:
        return "no run"
    last = runs[-1][1]
    return ("%d run(s); last: %s" % (len(runs), "unreadable" if last is None else
            "applied %d, restored %d" % (last["applied"], last["restored"])))


def check_restore(journal, jwhy, parent, runs, unknown):
    summary = _run_summary(runs)
    if journal is None:
        return [row("restore-counts", "journal", None, summary, CANNOT, jwhy),
                row("restore-clean", "journal", None, None, CANNOT, jwhy)]
    lines = RESTORE_LINE.findall(journal)
    if not lines:
        return [row("restore-counts", "journal", None, summary, NOT_RECORDED, "no - Restore: line"),
                row("restore-clean", "journal", None, None, NOT_RECORDED, "no - Restore: line")]
    rec = lines[-1].strip()
    no_clean = row("restore-clean", "journal", rec, None, NOT_RECORDED,
                   "the record makes no clean claim")
    last = runs[-1][1] if runs else None
    if rec.startswith("n/a: no mutation applied"):
        if not runs and not unknown:
            return [row("restore-counts", "journal", rec, summary, MATCH), no_clean]
        if last is not None and last["applied"] > 0:
            return [row("restore-counts", "journal", rec, summary, MISMATCH), no_clean]
        return [row("restore-counts", "journal", rec, summary, CANNOT,
                    "; ".join(unknown) or "the last harness run's output is unreadable"), no_clean]
    if rec.startswith("finding"):
        if last is not None and last["applied"] != last["restored"]:
            return [row("restore-counts", "journal", rec, summary, MATCH), no_clean]
        return [row("restore-counts", "journal", rec, summary, CANNOT,
                    "the transcript does not show the counts disagreeing"), no_clean]
    m = RESTORE_COUNTS.match(rec)
    if not m:
        return [row("restore-counts", "journal", rec, summary, CANNOT,
                    "a - Restore: form this script does not read"),
                row("restore-clean", "journal", rec, None, CANNOT,
                    "a - Restore: form this script does not read")]
    want = (int(m.group(1)), int(m.group(2)))
    if not runs:
        counts = (row("restore-counts", "journal", rec, summary, CANNOT, "; ".join(unknown))
                  if unknown else row("restore-counts", "journal", rec, summary, MISMATCH,
                                      "the record counts mutations and no transcript shows a run"))
        return [counts, row("restore-clean", "journal", rec, None, CANNOT, "no harness run")]
    if last is None:
        counts = row("restore-counts", "journal", rec, summary, CANNOT,
                     "the last harness run's output is unreadable")
    else:
        counts = row("restore-counts", "journal", rec, summary,
                     MATCH if (last["applied"], last["restored"]) == want else MISMATCH)
    return [counts, _check_clean(rec, parent, runs[-1][0])]


def _check_clean(rec, parent, run):
    if parent["unparseable"] or run["epoch"] is None:
        return row("restore-clean", "journal", rec, None, CANNOT,
                   "the parent transcript is unreadable or the run has no time")
    status = worktree = None
    for c in parent["calls"]:
        if c["name"] != "Bash" or c["epoch"] is None or c["epoch"] <= run["epoch"]:
            continue
        cmd = c["input"].get("command") or ""
        has_s, has_w = "git status" in cmd, "git worktree list" in cmd
        if has_s and has_w:
            status = worktree = "unknown"
            continue
        out = parent["results"].get(c["tool_use_id"])
        if has_s:
            status = _status_state(cmd, out)
        elif has_w:
            worktree = _worktree_state(out)
    shown = "git status %s, git worktree list %s" % (status or "not run", worktree or "not run")
    if "dirty" in (status, worktree):
        return row("restore-clean", "journal", rec, shown, MISMATCH)
    if status == "clean" and worktree == "clean":
        return row("restore-clean", "journal", rec, shown, MATCH)
    return row("restore-clean", "journal", rec, shown, CANNOT,
               "clean needs both a readable git status and git worktree list after the last run")


def _status_state(cmd, out):
    if out is None:
        return "unknown"
    if "--porcelain" in cmd or re.search(r"git status\s+(?:\S+\s+)*-s\b", cmd):
        return "clean" if not out.strip() else "dirty"
    if "nothing to commit, working tree clean" in out:
        return "clean"
    if re.search(r"Changes (?:not staged|to be committed)|Untracked files", out):
        return "dirty"
    return "unknown"


def _worktree_state(out):
    if out is None:
        return "unknown"
    lines = [ln for ln in out.splitlines() if ln.strip()]
    if not lines or any(not ln.startswith("/") for ln in lines):
        return "unknown"
    return "clean" if len(lines) == 1 else "dirty"


def check_class_b(slots, bwhy, bpresent, runs, unknown):
    readable = [p for _, p in runs if p is not None]
    summary = _run_summary(runs)
    if not bpresent:
        return row("class-b", "budget", None, summary, NOT_RECORDED, "no - Budget: line")
    if slots is None:
        return row("class-b", "budget", None, summary, CANNOT, bwhy)
    raw = slots.get("mutation-survivors")
    if raw is None:
        return row("class-b", "budget", None, summary, NOT_RECORDED, "no mutation-survivors slot")
    if raw.startswith("n/a"):
        if not runs and not unknown:
            return row("class-b", "budget", raw, summary, MATCH)
        if any(p["applied"] > 0 for p in readable):
            return row("class-b", "budget", raw, summary, MISMATCH)
        return row("class-b", "budget", raw, summary, CANNOT,
                   "; ".join(unknown) or "a harness run's output is unreadable")
    n = budget_int(slots, "mutation-survivors")
    if n is None:
        return row("class-b", "budget", raw, summary, CANNOT, "not a count")
    if not runs:
        if unknown or "no guard" in raw:
            return row("class-b", "budget", raw, summary, CANNOT,
                       "; ".join(unknown) or "the limit case (no guard added) is not a harness run")
        return row("class-b", "budget", raw, summary, MISMATCH,
                   "a survivor count and no transcript shows a run")
    if len(readable) != len(runs):
        return row("class-b", "budget", raw, summary, CANNOT, "a harness run's output is unreadable")
    pairs = set((p["survivors"], p["groups"]) for p in readable)
    if len(pairs) != 1:
        return row("class-b", "budget", raw, summary, CANNOT,
                   "harness runs disagree on the survivor count")
    survivors, groups = pairs.pop()
    shown = "%d survivor(s) in %s group(s)" % (survivors, "?" if groups is None else groups)
    if groups is not None and survivors != groups and n in (survivors, groups):
        return row("class-b", "budget", raw, shown, CANNOT,
                   "a repeated survivor is one finding: the count equals only one reading")
    if n == survivors or (groups is not None and n == groups):
        return row("class-b", "budget", raw, shown, MATCH)
    return row("class-b", "budget", raw, shown, MISMATCH)


def check_class_a(slots, bwhy, bpresent):
    why = ("the acceptance verifier returns free text, ac-findings is cumulative across "
           "rounds, and an asynchronous return may arrive outside the tool result")
    if not bpresent:
        return row("class-a", "budget", None, None, NOT_RECORDED, "no - Budget: line")
    if slots is None:
        return row("class-a", "budget", None, None, CANNOT, bwhy)
    if "ac-findings" not in slots:
        return row("class-a", "budget", None, None, NOT_RECORDED, "no ac-findings slot")
    return row("class-a", "budget", slots["ac-findings"], None, CANNOT, why)


# ---------------------------------------------------------------- replicate

def check_replicate(arm, rdir):
    rdir = pathlib.Path(rdir)
    base = {"replicate": rdir.name, "arm": arm, "plugin_commit": None}
    try:
        env = json.loads((rdir / "environment.json").read_text())
        if not isinstance(env, dict):
            raise ValueError("not an object")
    except (OSError, ValueError) as exc:
        return dict(base, checks=all_cannot_tell("environment.json unreadable: %s" % exc))
    commit = env.get("plugin_commit")
    base["plugin_commit"] = commit if isinstance(commit, str) else None
    try:
        pdir = replicate.project_dir(rdir)
        parent, every = read_all(pdir)
        counted = review_launches.count(rdir)
    except (replicate.Refused, OSError, ValueError) as exc:
        return dict(base, checks=all_cannot_tell("transcripts not read: %s" % exc))
    validated = base["plugin_commit"] in review_launches.VALIDATED_COMMITS
    launches = (counted["review_rounds"], counted["review_rounds_reason"])

    journal, jwhy, _ = read_journal(rdir)
    slots, bwhy, bpresent = (parse_budget(journal) if journal is not None
                             else (None, jwhy, True))
    stop, swhy, spresent = read_stop_rounds(rdir)
    runs, unknown = harness_runs(every)

    checks = []
    checks += check_architect(journal, jwhy, parent)
    checks += check_rounds(journal, jwhy, slots, bwhy, bpresent, stop, swhy, spresent, launches)
    checks += check_ranges(journal, jwhy, parent, launches, validated)
    checks += check_restore(journal, jwhy, parent, runs, unknown)
    checks.append(check_class_b(slots, bwhy, bpresent, runs, unknown))
    checks.append(check_class_a(slots, bwhy, bpresent))
    return dict(base, checks=checks)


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
                                       "kinds": {k: {v: 0 for v in VERDICTS} for k in KINDS}})
        a["replicates"] += 1
        if any(c["verdict"] == MISMATCH for c in r["checks"]):
            a["with_mismatch"] += 1
        for c in r["checks"]:
            a["kinds"][c["kind"]][c["verdict"]] += 1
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
    out.append("By arm (checks per kind: match / mismatch / cannot tell / not recorded):")
    for arm, a in sorted(rep["arms"].items()):
        out.append("  %s: %d replicate(s), %d with at least one mismatch"
                   % (arm, a["replicates"], a["with_mismatch"]))
        for k in KINDS:
            n = a["kinds"][k]
            out.append("    %-19s %d / %d / %d / %d" % (k, n[MATCH], n[MISMATCH], n[CANNOT],
                                                       n[NOT_RECORDED]))
    out.append("")
    out.append("Budget-sourced records are not recorded by construction at R1's endpoint "
               "(written at step 12). This report decides nothing about admissibility.")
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
