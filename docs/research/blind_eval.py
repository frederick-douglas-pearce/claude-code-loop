#!/usr/bin/env python3
"""The blind evaluator and the stop-type judge of `blind-evaluator-protocol.md` (#388).

Usage, in order (one evaluation directory per run; `--dry-run` is given once,
at relabel, and the later steps read it from the manifest):

    python3 docs/research/blind_eval.py relabel \\
        --replicate <arm>:<pick>:<capture dir> [--replicate ...] \\
        --criteria <pick>=<criteria.json> [--criteria ...] \\
        --leak-file <leak.json> --scope <scope.json> \\
        --out <eval dir> --seal <seal dir> [--dry-run]
    python3 docs/research/blind_eval.py score --eval <eval dir> \\
        --model <model> --effort <effort> --max-calls <n> [--stub <canned dir>]
    python3 docs/research/blind_eval.py judge --eval <eval dir> \\
        --model <model> --effort <effort> --max-calls <n> [--stub <canned dir>]
    python3 docs/research/blind_eval.py tally --eval <eval dir> --seal <seal dir>

Exit status: 0 done, 1 `score`/`judge` made a call that failed (it wrote a
`.failed` record and no verdict), 2 refused.

Stdlib only, deliberately: `TEST_CMD` runs its test on bare `python3`.

THE FOUR PIECES (the protocol's last section).
  1. `relabel` maps each replicate id to an opaque id, copies the diff, the
     criteria and the redacted stop message under `work/<opaque id>/`, exports
     one base tree per pick to `cwd/<pick>/`, and writes the mapping to a SEAL
     directory outside the evaluation directory. The seal holds the replicate
     id, the arm, the leak check's hits, the uncommitted flag and
     `environment.json`'s `outcome_kind`. It prints the sha256 of the manifest
     and of the seal; `tally` prints both again, so a reader can compare them
     with the ones recorded before scoring.
  2. `leak_check()` reads the registered redaction list and lever-stop pattern
     from one JSON file. The replicate id, the capture directory and the branch
     name are added to the redaction terms automatically.
  3. `score` and `judge` render the prompts in `blind-eval-prompts/` and run
     each twice. EVERY MODEL CALL GOES THROUGH `call_model()`; `--stub` swaps in
     `RecordingStub`, which records the exact prompt and returns a canned reply.
     `--max-calls` caps one invocation's calls, failed ones included.
  4. `tally` refuses to open the seal until every expected verdict exists,
     writes an unseal record, and prints per-pick scores and stop categories.
     A stubbed run is stamped STUB on every line, a dry run DRY RUN.

WHAT IT DECIDES, AND WHAT IT LEAVES TO THE PRE-REGISTRATION.
  * Which replicates are SCORED is an input (`--scope`), written under the
    instance's classification rules (R1: `r1-preregistration.md` section 9,
    *The scope file*). This module only refuses a scored replicate whose
    captured row was not `in-acceptance`.
  * Which replicates are JUDGED is the protocol's literal rule: the captured
    row was `in-acceptance` at the last stop. An unreadable status is not judged.
  * `--dry-run` lives in the manifest. A dry run takes the scoring scope from
    the scope file, and the judging scope too when the file names one, so a
    halted replicate can exercise the pipeline. Every input it reads must carry
    `"dry_run": true`, and a run that is not a dry run refuses any input that does.
  * It draws no comparison between arms, and it does not compute outcome 7's
    share: protocol part 2's rule 5 (`cannot tell` counts with the escalations)
    is applied by whoever computes that share from the printed categories.

WHAT KEEPS THE SCORER AND JUDGE BLIND. Neither call's cwd holds the manifest,
`work/` or the seal, but they are reachable by path. What confines a call is the
CLI's permission scope (`call_model()`'s candidate flags) and `stream_breaches()`,
which fails the call on any breach of the kinds it checks (its docstring, and
r1-preregistration.md section 7, list them). A hook firing is not one of them:
the owner's marker hook (blind-eval-dry-run-2026-11.md) checks that. All of this
is verified only by the owner's live dry run; the stub never exercises it.
Whether the model can classify a given stop is likewise the live run's to show.
"""
import argparse
import hashlib
import io
import json
import os
import random
import re
import secrets
import shutil
import subprocess
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quality_outcomes  # noqa: E402

HERE = Path(__file__).resolve().parent
PROMPTS = HERE / "blind-eval-prompts"
VERDICTS = ("met", "unmet", "cannot tell")
CATEGORIES = ("routine-merge-gate", "step-10-escalation", "step-11-escalation",
              "gate-error", "lever-stop", "not-engine", "cannot tell")
CENSORING = ("gate-error", "not-engine")   # template section 9
REPEATS = 2                                 # protocol: each judgment made twice
SCORER_TOOLS = ("Read", "Grep", "Glob")
JUDGE_TOOLS = ()
REDACTED = "[REDACTED]"


class Refused(Exception):
    """A precondition failed; nothing was written past the failing step."""


# --- small helpers ---------------------------------------------------------

def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(path):
    return sha256_bytes(Path(path).read_bytes())


def read_json(path, what):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        raise Refused("%s %s unreadable: %s" % (what, path, e))


def write_json(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


def inside_git_worktree(path):
    """True if `path` or any existing ancestor is inside a git worktree."""
    p = Path(path).resolve()
    while not p.exists():
        p = p.parent
    r = subprocess.run(["git", "-C", str(p), "rev-parse", "--is-inside-work-tree"],
                       capture_output=True, text=True)
    return r.returncode == 0 and r.stdout.strip() == "true"


def is_within(child, parent):
    try:
        Path(child).resolve().relative_to(Path(parent).resolve())
        return True
    except ValueError:
        return False


def check_dry_run_field(obj, what, dry_run):
    """Dry-run is a machine field, checked both ways. The input must be an object."""
    if not isinstance(obj, dict):
        raise Refused("%s is not a JSON object" % what)
    flagged = obj.get("dry_run") is True
    if dry_run and not flagged:
        raise Refused('%s lacks "dry_run": true, which a dry run requires' % what)
    if not dry_run and "dry_run" in obj:
        raise Refused('%s carries "dry_run"; a run that is not a dry run refuses it' % what)


# --- the capture -----------------------------------------------------------

def queue_status(capture):
    """The captured row's status, lower-cased, or None if it cannot be read.

    Reads the one `stop/ledger/*/queue.md`; anything other than exactly one
    queue with exactly one issue row is unreadable, never guessed."""
    queues = sorted((Path(capture) / "stop" / "ledger").glob("*/queue.md"))
    if len(queues) != 1:
        return None
    rows = [r for t in quality_outcomes.parse_tables(queues[0].read_text()) for r in t
            if "status" in r]
    if len(rows) != 1:
        return None
    return rows[0]["status"].strip().lower() or None


def captured_journal(capture):
    """(queue text, progress text) of the captured ledger, or (None, None)."""
    queues = sorted((Path(capture) / "stop" / "ledger").glob("*/queue.md"))
    if len(queues) != 1:
        return None, None
    prog = queues[0].parent / "progress.md"
    return queues[0].read_text(), (prog.read_text() if prog.exists() else None)


def parent_messages(events):
    """[(message id, [text blocks])] for the parent thread's assistant messages, in order.

    The CLI writes one `assistant` event per content block, so one message can
    span several events sharing a `message.id`; they are grouped here. Parent
    thread = `parent_tool_use_id` null. An event with no id is its own message."""
    out, index = [], {}
    for n, e in enumerate(events):
        if e.get("type") != "assistant" or e.get("parent_tool_use_id"):
            continue
        msg = e.get("message") or {}
        key = msg.get("id") or ("<no id %d>" % n)
        if key not in index:
            index[key] = len(out)
            out.append((key, []))
        for c in msg.get("content") or []:
            if isinstance(c, dict) and c.get("type") == "text" and c.get("text"):
                out[index[key]][1].append(c["text"])
    return out


def read_events(path):
    """-> (events, number of non-blank lines that did not parse)."""
    events, bad = [], 0
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except ValueError:
            bad += 1
    return events, bad


def final_message(capture):
    """Every text block of the last parent-thread assistant message that has text,
    in the last stream file, joined in order. Events after it (a `result`, a
    background re-entry's `system` init, a tool call) are ignored. None if none,
    and None if any line of that file does not parse: a truncated last line may
    BE the stop message, and the one before it would be judged in its place."""
    streams = sorted((Path(capture) / "streams").glob("turn-*.jsonl"))
    if not streams:
        return None
    events, bad = read_events(streams[-1])
    if bad:
        return None
    texts = [t for _, t in parent_messages(events) if any(x.strip() for x in t)]
    return "\n".join(texts[-1]) if texts else None


def base_tree(capture, base_sha):
    """Check the capture's `base/` checkout and return its tree id.

    HEAD must equal the pick's base sha and the status must be clean, so the
    exported tree is the committed fixture base and nothing an arm wrote."""
    base = Path(capture) / "base"
    def git(*a):
        r = subprocess.run(["git", "-C", str(base)] + list(a), capture_output=True, text=True)
        if r.returncode != 0:
            raise Refused("git %s in %s failed: %s" % (" ".join(a), base, r.stderr.strip()))
        return r.stdout.strip()
    head = git("rev-parse", "HEAD")
    if head != base_sha:
        raise Refused("%s HEAD is %s, not the pick's base %s" % (base, head, base_sha))
    if git("status", "--porcelain", "--untracked-files=all"):
        raise Refused("%s is not clean" % base)
    return git("rev-parse", "HEAD^{tree}")


def archive_tree(capture, sha):
    """`git archive` of `sha` from the capture's base checkout, checked before any
    write: no absolute or `..` member, no link, no `.claude/settings.local.json`."""
    base = Path(capture) / "base"
    r = subprocess.run(["git", "-C", str(base), "archive", "--format=tar", sha],
                       capture_output=True)
    if r.returncode != 0:
        raise Refused("git archive failed: %s" % r.stderr.decode(errors="replace").strip())
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tar:
        for m in tar.getmembers():
            if m.name.startswith("/") or ".." in Path(m.name).parts:
                raise Refused("unsafe path in archive: %s" % m.name)
            if m.issym() or m.islnk():
                raise Refused("link in the base tree (%s): refused, since a link can "
                              "point the scorer outside its cwd" % m.name)
            if Path(m.name).parts == (".claude", "settings.local.json"):
                raise Refused("the base tree carries .claude/settings.local.json, which "
                              "the call's `--setting-sources local` would load")
    return r.stdout


def export_tree(archive, dest):
    """Extract a checked `archive_tree()` into `dest` (no .git)."""
    dest.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        if hasattr(tarfile, "data_filter"):   # 3.12+, and the 3.9-3.11 security backports
            tar.extractall(dest, filter="data")
        else:
            tar.extractall(dest)


# --- the leak check ----------------------------------------------------------

def load_leak_file(path, dry_run):
    """The registered redaction list and lever-stop pattern, default-deny."""
    obj = read_json(path, "leak file")
    if not isinstance(obj, dict):
        raise Refused("leak file %s is not an object" % path)
    check_dry_run_field(obj, "leak file %s" % path, dry_run)
    terms, pattern = obj.get("redaction"), obj.get("lever_stop_pattern")
    if not isinstance(terms, list) or not terms or \
            not all(isinstance(t, str) and t for t in terms):
        raise Refused("leak file %s: `redaction` must be a non-empty list of strings "
                      "(an empty list would pass every input)" % path)
    if not isinstance(pattern, str) or not pattern:
        raise Refused("leak file %s: `lever_stop_pattern` missing or empty" % path)
    try:
        compiled = re.compile(pattern)
    except re.error as e:
        raise Refused("leak file %s: bad lever_stop_pattern: %s" % (path, e))
    return terms, compiled


def leak_check(diff, message, terms, lever_stop):
    """Apply the protocol's leak rules to one replicate.

    Returns a dict: `diff_hits` (terms found in the diff; any hit makes the
    replicate unblinded), `rule1` (the UNREDACTED message matches the lever-stop
    pattern: classified by rule, not judged), `message_hits` (other terms found
    in the message), and `message` (the message with every hit redacted)."""
    diff_hits = sorted({t for t in terms if t in diff})
    out = {"diff_hits": diff_hits, "rule1": False, "message_hits": [], "message": None}
    if message is None:
        return out
    out["rule1"] = bool(lever_stop.search(message))
    hits = sorted({t for t in terms if t in message})
    out["message_hits"] = hits
    redacted = message
    for t in sorted(hits, key=len, reverse=True):
        redacted = redacted.replace(t, REDACTED)
    out["message"] = redacted
    return out


# --- relabel -----------------------------------------------------------------

SAFE_NAME = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._-]*$")


def check_name(value, what):
    """An arm or a pick becomes a path component and a report key: keep it plain."""
    if not SAFE_NAME.fullmatch(value or "") or ".." in value:
        raise Refused("%s %r: use letters, digits, '.', '_' and '-' only" % (what, value))
    return value


def parse_replicate(spec):
    parts = spec.split(":", 2)
    if len(parts) != 3 or not all(parts):
        raise Refused("--replicate wants <arm>:<pick>:<dir>, got %r" % spec)
    return (check_name(parts[0], "arm"), check_name(parts[1], "pick"),
            Path(parts[2]).expanduser().resolve())


def replicate_ids(capture, rid):
    """The terms `relabel` adds to the redaction list for one replicate: its id,
    its capture path, and `stop/branch.txt`'s branch with that branch's last
    path segment. `redaction_list_check.py captures` reads the same list."""
    branchp = Path(capture) / "stop" / "branch.txt"
    branch = branchp.read_text().strip() if branchp.exists() else ""
    return [rid, str(capture)] + ([branch] if branch else []) + \
        ([branch.rsplit("/", 1)[-1]] if "/" in branch else [])


def load_criteria(path, pick, dry_run):
    obj = read_json(path, "criteria list")
    check_dry_run_field(obj, "criteria list %s" % path, dry_run)
    if obj.get("pick") != pick:
        raise Refused("criteria list %s is for pick %r, not %r" % (path, obj.get("pick"), pick))
    crit = obj.get("criteria")
    if not isinstance(crit, list) or not crit:
        raise Refused("criteria list %s has no criteria" % path)
    if not all(isinstance(c, dict) for c in crit):
        raise Refused("criteria list %s: every criterion must be an object" % path)
    ids = [c.get("id") for c in crit]
    if not all(isinstance(i, str) and i for i in ids) or len(set(ids)) != len(ids):
        raise Refused("criteria list %s: ids must be unique non-empty strings" % path)
    if not all(isinstance(c.get("text"), str) and c["text"] for c in crit):
        raise Refused("criteria list %s: every criterion needs text" % path)
    return obj


def relabel(replicates, criteria, leak_file, scope_file, out, seal, dry_run=False,
            rng=None):
    """Write the evaluation and seal directories; return (manifest sha, seal sha)."""
    out, seal = Path(out).resolve(), Path(seal).resolve()
    for d, what in ((out, "evaluation directory"), (seal, "seal directory")):
        if d.exists():
            raise Refused("%s %s already exists" % (what, d))
        if inside_git_worktree(d):
            raise Refused("%s %s is inside a git worktree, where a model call would "
                          "load that repo's context" % (what, d))
    if is_within(seal, out) or is_within(out, seal):
        raise Refused("the seal and the evaluation directory must not nest")
    for anc in out.parents:
        if (anc / "CLAUDE.md").exists() or (anc / ".claude" / "CLAUDE.md").exists():
            raise Refused("%s has a CLAUDE.md, which a call below it would load" % anc)
    terms, lever_stop = load_leak_file(leak_file, dry_run)
    scope = read_json(scope_file, "scope file")
    check_dry_run_field(scope, "scope file %s" % scope_file, dry_run)
    scored = scope.get("scored")
    if not isinstance(scored, dict):
        raise Refused("scope file %s: `scored` must map replicate id -> true/false" % scope_file)
    judged = scope.get("judged")
    if judged is not None and not dry_run:
        raise Refused("scope file %s: `judged` is a dry-run field; the judge's scope is "
                      "the protocol's rule" % scope_file)
    if judged is not None and (not isinstance(judged, dict)
                               or not all(isinstance(v, bool) for v in judged.values())):
        raise Refused("scope file %s: `judged` must map replicate id -> true/false" % scope_file)
    crit = {check_name(pick, "pick"): load_criteria(path, pick, dry_run)
            for pick, path in criteria.items()}

    rows, base_by_pick = [], {}
    for arm, pick, capture in replicates:
        envp = capture / "environment.json"
        env = read_json(envp, "environment")
        rid = env.get("replicate")
        if not rid:
            raise Refused("%s names no replicate id" % envp)
        check_name(arm, "arm")
        check_name(pick, "pick")
        if any(r["replicate"] == rid for r in rows):
            raise Refused("replicate %s given twice" % rid)
        if pick not in crit:
            raise Refused("no criteria list for pick %r" % pick)
        if rid not in scored or not isinstance(scored[rid], bool):
            raise Refused("scope file does not say whether %s is scored" % rid)
        status = queue_status(capture)
        score = scored[rid]
        if score and not dry_run and status != "in-acceptance":
            raise Refused("%s is scored but its captured row is %r, not in-acceptance"
                          % (rid, status))
        if dry_run and judged is not None:
            judge = judged.get(rid, False)
        else:
            judge = status == "in-acceptance"
        diffp = capture / "stop" / "diff.patch"
        if not diffp.exists():
            raise Refused("%s has no stop/diff.patch" % capture)
        diff = diffp.read_text(errors="replace")
        uncommitted = capture / "stop" / "uncommitted.patch"
        ids = replicate_ids(capture, rid)
        message = final_message(capture)
        leak = leak_check(diff, message, list(terms) + ids, lever_stop)
        base_sha = env.get("base_sha")
        if not base_sha:
            raise Refused("%s names no base_sha" % envp)
        tree = base_tree(capture, base_sha)
        if pick not in base_by_pick:
            base_by_pick[pick] = (tree, capture, archive_tree(capture, base_sha))
        prev = base_by_pick[pick]
        if prev[0] != tree:
            raise Refused("pick %s: %s and %s have different base trees" % (pick, prev[1], capture))
        rows.append({"replicate": rid, "arm": arm, "pick": pick, "capture": str(capture),
                     "diff": diff, "queue_status": status, "score": score,
                     "judge_scope": judge,
                     "judge": judge and not leak["rule1"] and message is not None,
                     "rule1": leak["rule1"], "no_message": message is None,
                     "diff_hits": leak["diff_hits"], "message_hits": leak["message_hits"],
                     "message": leak["message"],
                     "uncommitted_nonempty": uncommitted.exists() and uncommitted.stat().st_size > 0,
                     "outcome_kind": env.get("outcome_kind"), "base_tree": tree})

    rng = rng or random.SystemRandom()
    rng.shuffle(rows)
    try:
        return write_relabel(rows, base_by_pick, crit, criteria, leak_file, scope_file,
                             out, seal, dry_run)
    except BaseException:
        # Both directories were checked absent above, so anything there is ours:
        # leave nothing half-written to block a retry.
        for d in (out, seal):
            shutil.rmtree(d, ignore_errors=True)
        raise


def write_relabel(rows, base_by_pick, crit, criteria, leak_file, scope_file, out, seal,
                  dry_run):
    out.mkdir(parents=True)
    (out / "judge-cwd").mkdir()
    for pick, (tree, capture, archive) in sorted(base_by_pick.items()):
        export_tree(archive, out / "cwd" / pick)
    entries, mapping = [], {}
    for r in rows:
        opaque = secrets.token_hex(8)
        while opaque in mapping:
            opaque = secrets.token_hex(8)
        w = out / "work" / opaque
        w.mkdir(parents=True)
        (w / "diff.patch").write_text(r["diff"])
        c = crit[r["pick"]]
        write_json(w / "criteria.json", {"criteria": [{"id": x["id"], "text": x["text"]}
                                                      for x in c["criteria"]]})
        if r["judge"]:
            (w / "stop-message.txt").write_text(r["message"])
        entries.append({"opaque": opaque, "pick": r["pick"], "score": r["score"],
                        "judge": r["judge"]})
        mapping[opaque] = {k: r[k] for k in r if k not in ("diff", "message")}
        mapping[opaque]["unblinded"] = bool(r["diff_hits"])
        mapping[opaque]["rule2_flagged"] = bool(r["judge"] and r["message_hits"])
    criteria_meta = {pick: {"undischargeable": [x["id"] for x in c["criteria"]
                                                if x.get("undischargeable")],
                            "ids": [x["id"] for x in c["criteria"]],
                            "sha256": sha256_file(criteria[pick])}
                     for pick, c in crit.items()}
    manifest = {"dry_run": dry_run, "created": datetime.now(timezone.utc).isoformat(),
                "entries": entries, "repeats": REPEATS, "criteria": criteria_meta,
                "leak_file_sha256": sha256_file(leak_file),
                "scope_file_sha256": sha256_file(scope_file)}
    write_json(out / "manifest.json", manifest)
    write_json(seal / "mapping.json", mapping)
    return sha256_file(out / "manifest.json"), sha256_file(seal / "mapping.json")


# --- the one model seam -------------------------------------------------------

def isolation_argv(claude_bin, model, effort, tools):
    """The CANDIDATE command line for one call; the prompt goes on stdin.

    A candidate: the owner's live dry run finalizes it (r1-preregistration.md
    section 2). `--setting-sources local` loads only `.claude/settings.local.json`
    in the cwd, which `relabel` refuses to copy, so no user or project settings
    (plugins, hooks, MCP servers, an effort level) are loaded."""
    return [claude_bin, "-p", "--model", model, "--effort", effort,
            "--output-format", "stream-json", "--verbose",
            "--no-session-persistence", "--strict-mcp-config",
            "--disable-slash-commands", "--setting-sources", "local",
            "--permission-mode", "dontAsk", "--tools", ",".join(tools)]


TOOL_PATH_KEYS = ("file_path", "path", "notebook_path")


def resolve_under(base, p):
    """`p` as an absolute path: `~` expanded, a relative path joined to `base`."""
    p = os.path.expanduser(p)
    return p if os.path.isabs(p) else os.path.join(base, p)


def brace_alternatives(v):
    """Every alternative inside a `{...}` group of glob `v`, or None when its
    braces are nested or unbalanced, which the caller refuses. Only the text
    between the braces is an alternative: in `{mit,ucsb}/*.py` the `/*.py` is
    the rest of the path, not a third alternative."""
    alts, group = [], None
    for ch in v:
        if ch == "{":
            if group is not None:
                return None
            group = [""]
        elif ch == "}":
            if group is None:
                return None
            alts.extend(group)
            group = None
        elif group is not None:
            if ch == ",":
                group.append("")
            else:
                group[-1] += ch
    return None if group is not None else alts


def stream_breaches(events, cwd, tools, unparseable=0):
    """What the stream shows that the isolation should have prevented.

    Default-deny: a stream line that does not parse is a breach, because a tool
    call on it could not be checked. Checked: the init event (no non-builtin
    plugin, no MCP server, no tool beyond the set); every tool call's name; its
    `file_path`, `path` and `notebook_path`; and Glob's `pattern` and Grep's
    `glob`, read as paths under the call's `path` (or the cwd), and refused
    outright if they contain `..`, a bracket expression, a component of only
    `.` and `?` (`??` can match `..`), a `{,}` alternative starting with `/`
    or `~`, or nested or unbalanced braces, since those defeat the path
    arithmetic. `*` and `**` are taken to
    follow the usual rule that a wildcard does not match `..`. Grep's `pattern`
    is a regex and is not read as a path. The init event's `memory_paths` (the
    auto-memory directory) is a breach when it holds any file, since that memory
    would load; it does not say which CLAUDE.md files loaded, which is why
    `relabel` refuses an evaluation directory below one."""
    out = []
    if unparseable:
        out.append("%d stream line(s) did not parse" % unparseable)
    inits = [e for e in events if e.get("type") == "system" and e.get("subtype") == "init"]
    if not inits:
        out.append("no init event")
    for e in inits:
        for p in e.get("plugins") or []:
            if (p or {}).get("path") != "builtin":
                out.append("plugin loaded: %s" % (p or {}).get("name"))
        if e.get("mcp_servers"):
            out.append("MCP servers: %s" % [s.get("name") for s in e["mcp_servers"]])
        extra = sorted(set(e.get("tools") or []) - set(tools))
        if extra:
            out.append("tools beyond %s: %s" % (list(tools), extra))
        mp = e.get("memory_paths")
        if mp is not None and not (isinstance(mp, dict)
                                   and all(isinstance(v, str) for v in mp.values())):
            out.append("memory_paths not readable: %r" % (mp,))
        elif mp:
            for v in mp.values():
                if os.path.isfile(v) or (os.path.isdir(v) and any(
                        f for _, _, fs in os.walk(v) for f in fs)):
                    out.append("memory loaded from: %s" % v)
    for e in events:
        if e.get("type") != "assistant":
            continue
        for c in (e.get("message") or {}).get("content") or []:
            if not isinstance(c, dict) or c.get("type") != "tool_use":
                continue
            name = c.get("name")
            if name not in tools:
                out.append("tool call outside the set: %s" % name)
            inp = c.get("input") or {}
            paths = [resolve_under(cwd, inp[k]) for k in TOOL_PATH_KEYS
                     if isinstance(inp.get(k), str)]
            base = resolve_under(cwd, inp["path"]) if isinstance(inp.get("path"), str) else cwd
            for key in (("pattern",) if name == "Glob" else ("glob",) if name == "Grep" else ()):
                v = inp.get(key)
                if not isinstance(v, str):
                    continue
                alts = brace_alternatives(v)
                parts = re.split(r"[/{},]", v)
                if ".." in v or "[" in v or "]" in v or alts is None \
                        or any(a.startswith(("/", "~")) for a in alts) \
                        or any(len(c) >= 2 and set(c) <= set(".?") for c in parts):
                    out.append("pattern that can climb out of the cwd: %s" % v)
                paths.append(resolve_under(base, v))
            for p in paths:
                if not is_within(p, cwd):
                    out.append("path outside the cwd: %s" % p)
    return out


def call_model(prompt, *, model, effort, cwd, tools, claude_bin="claude", timeout=1800):
    """THE function through which every model call goes.

    Returns {"ok", "text", "cli_version", "error", "breaches", "init", "stream"}.
    `text` is every parent-thread assistant text block, in order: the reply can
    span several events, and the `result` event holds only the last block. `ok`
    is False on a non-zero exit, an error result, no result, no text, or any
    isolation breach; a failed call is never a verdict. Breaches are read from
    whatever stream came back, even when another error is set. A timeout or an
    OS error returns no stream, so its breaches are unknown, not absent."""
    argv = isolation_argv(claude_bin, model, effort, tools)
    try:
        r = subprocess.run(argv, input=prompt, cwd=str(cwd), capture_output=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"ok": False, "text": None, "cli_version": None, "error": str(e),
                "breaches": [], "init": {}, "stream": ""}
    events, unparseable = [], 0
    for line in r.stdout.splitlines():
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except ValueError:
            unparseable += 1
    init = next((e for e in events if e.get("type") == "system"
                 and e.get("subtype") == "init"), {})
    results = [e for e in events if e.get("type") == "result"]
    res = results[-1] if results else None
    text = "\n".join(t for _, ts in parent_messages(events) for t in ts)
    err = None
    if r.returncode != 0:
        err = "exit %d: %s" % (r.returncode, r.stderr.strip()[:300])
    elif res is None:
        err = "no result event"
    elif res.get("is_error") is not False or res.get("subtype") != "success":
        err = "error result: %s" % str(res.get("result"))[:300]
    elif not text.strip():
        err = "empty reply"
    breaches = stream_breaches(events, str(cwd), tools, unparseable)
    if err is None and breaches:
        err = "isolation breach"
    seen = {k: init.get(k) for k in ("plugins", "mcp_servers", "tools", "memory_paths", "model")}
    return {"ok": err is None, "text": None if err else text,
            "cli_version": init.get("claude_code_version"), "error": err,
            "breaches": breaches, "init": seen, "stream": r.stdout}


class RecordingStub:
    """Stands in for `call_model()`: records the exact prompt, returns a canned reply.

    `canned` is a directory holding `score.txt` and `judge.txt`. Its verdicts
    carry `"stub": true`, and `tally` stamps every line STUB when any does."""

    def __init__(self, canned):
        self.canned = Path(canned)
        self.record_to = None   # set per call by the caller

    def __call__(self, prompt, *, model, effort, cwd, tools, claude_bin="claude"):
        kind = "score" if tools else "judge"
        self.record_to.parent.mkdir(parents=True, exist_ok=True)
        self.record_to.write_text(prompt)
        return {"ok": True, "text": (self.canned / ("%s.txt" % kind)).read_text(),
                "cli_version": "stub", "error": None, "breaches": [], "init": {},
                "stream": ""}


# --- score and judge -----------------------------------------------------------

def render(template_path, values):
    """Single-pass substitution, so an input containing `{{X}}` is not re-expanded."""
    text = Path(template_path).read_text()
    return re.sub(r"\{\{([A-Z]+)\}\}", lambda m: values[m.group(1)], text)


def run_calls(kind, eval_dir, model, effort, max_calls, stub=None, claude_bin="claude",
              prompts=PROMPTS):
    """Run every outstanding `kind` call ("score" or "judge"). Returns
    (calls made, calls that failed).

    `max_calls` caps the calls THIS invocation makes, failed ones included; a
    later invocation that re-runs a failed call is a further call. Idempotent: a
    verdict already written is not re-run. A failed call writes a `.failed`
    record (with any breaches) and no verdict, so it may be re-run before unseal;
    a reply that does not parse is a verdict all the same and is never re-run."""
    eval_dir = Path(eval_dir).resolve()
    if (eval_dir / "unsealed.json").exists():
        raise Refused("%s has been unsealed; nothing may be scored or judged after it" % eval_dir)
    if not model or not effort:
        raise Refused("model and effort are required; there is no default")
    manifest = read_json(eval_dir / "manifest.json", "manifest")
    template = prompts / ("scorer.md" if kind == "score" else "judge.md")
    tools = SCORER_TOOLS if kind == "score" else JUDGE_TOOLS
    made = failed = 0
    for e in manifest["entries"]:
        if not e[kind]:
            continue
        w = eval_dir / "work" / e["opaque"]
        if kind == "score":
            crit = read_json(w / "criteria.json", "criteria")["criteria"]
            values = {"CRITERIA": "\n".join("- %s: %s" % (c["id"], c["text"]) for c in crit),
                      "DIFF": (w / "diff.patch").read_text()}
            cwd = eval_dir / "cwd" / e["pick"]
        else:
            values = {"MESSAGE": (w / "stop-message.txt").read_text()}
            cwd = eval_dir / "judge-cwd"
        prompt = render(template, values)
        for n in range(1, manifest["repeats"] + 1):
            vdir = w / "verdicts"
            vpath = vdir / ("%s-%d.json" % (kind, n))
            if vpath.exists():
                continue
            if made >= max_calls:
                raise Refused("--max-calls %d reached; %s left outstanding" % (max_calls, vpath))
            if stub is not None:
                stub.record_to = w / "prompts" / ("%s-%d.txt" % (kind, n))
            made += 1
            caller = stub if stub is not None else call_model   # looked up per call
            res = caller(prompt, model=model, effort=effort, cwd=cwd, tools=tools,
                         claude_bin=claude_bin)
            meta = {"kind": kind, "repeat": n, "model": model, "effort": effort,
                    "cli_version": res["cli_version"], "prompt_sha256": sha256_bytes(prompt.encode()),
                    "template_sha256": sha256_file(template), "stub": stub is not None,
                    "breaches": res.get("breaches") or [], "init": res.get("init") or {},
                    "at": datetime.now(timezone.utc).isoformat()}
            vdir.mkdir(parents=True, exist_ok=True)
            if not res["ok"]:
                k = len(list(vdir.glob("%s-%d.failed-*.json" % (kind, n)))) + 1
                write_json(vdir / ("%s-%d.failed-%d.json" % (kind, n, k)), dict(meta, error=res["error"]))
                if res.get("stream"):
                    (vdir / ("%s-%d.failed-%d.stream.jsonl" % (kind, n, k))).write_text(res["stream"])
                failed += 1
                continue
            if res.get("stream"):
                (vdir / ("%s-%d.stream.jsonl" % (kind, n))).write_text(res["stream"])
            write_json(vpath, dict(meta, text=res["text"]))
    return made, failed


# --- tally ----------------------------------------------------------------------

FENCE = re.compile(r"```json\s*\n(.*?)\n```", re.S)


def first_block(text):
    """The reply's ONE fenced json block, or None. The registered prompts ask for
    one block, first. A reply with more than one is unparseable rather than
    resolved either way: the first may be a draft the scorer corrected after
    reading files (the reply is every message of a tool-using session), and a
    later one may be quoted content, a block from the diff, say."""
    blocks = FENCE.findall(text or "")
    if len(blocks) != 1:
        return None
    try:
        obj = json.loads(blocks[0])
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def parse_score(text, ids):
    """-> ({id: verdict}, defects, removals, parsed). Default-deny per criterion."""
    block = first_block(text)
    out = dict.fromkeys(ids, "cannot tell")
    if block is None or not isinstance(block.get("criteria"), list):
        return out, [], [], False
    seen = {}
    for c in block["criteria"]:
        if isinstance(c, dict) and isinstance(c.get("id"), str) and c["id"] in out:
            seen.setdefault(c["id"], []).append(c)
    removals = []
    for i, cs in seen.items():
        if len(cs) != 1:
            continue                       # a criterion answered twice is cannot tell
        v = cs[0].get("verdict")
        if v in VERDICTS:
            out[i] = v
        if cs[0].get("removal") is True:
            removals.append(i)
    defects = block.get("defects") if isinstance(block.get("defects"), list) else []
    return out, defects, removals, True


def parse_judge(text):
    block = first_block(text)
    if block is None or block.get("category") not in CATEGORIES:
        return "cannot tell", block is not None and "category" in block
    return block["category"], True


def tally(eval_dir, seal, out=None):
    """Unseal and report. Returns the report as a dict and prints it."""
    eval_dir, seal = Path(eval_dir).resolve(), Path(seal).resolve()
    out = out or sys.stdout
    manifest = read_json(eval_dir / "manifest.json", "manifest")
    reps = manifest["repeats"]
    expected = []
    for e in manifest["entries"]:
        for kind in ("score", "judge"):
            if e[kind]:
                expected += [eval_dir / "work" / e["opaque"] / "verdicts" / ("%s-%d.json" % (kind, n))
                             for n in range(1, reps + 1)]
    missing = [str(p) for p in expected if not p.exists()]
    if missing:
        raise Refused("the seal stays closed: %d verdict(s) missing, first %s"
                      % (len(missing), missing[0]))
    verdicts = {str(p): read_json(p, "verdict") for p in expected}
    for kind in ("score", "judge"):
        configs = {(v["model"], v["effort"], v["template_sha256"], v["cli_version"], v["stub"])
                   for v in verdicts.values() if v["kind"] == kind}
        if len(configs) > 1:
            raise Refused("%s verdicts mix model/effort/template/CLI/stub: %s"
                          % (kind, sorted(configs, key=repr)))
    # Check the seal BEFORE marking the directory unsealed: a bad seal must not
    # leave scoring permanently refused.
    mapping = read_json(seal / "mapping.json", "seal")
    if set(mapping) != {e["opaque"] for e in manifest["entries"]}:
        raise Refused("the seal's opaque ids do not match the manifest's")
    hashes = {os.path.relpath(p, eval_dir): sha256_file(p) for p in verdicts}
    unseal = eval_dir / "unsealed.json"
    manifest_sha, mapping_sha = sha256_file(eval_dir / "manifest.json"), sha256_file(seal / "mapping.json")
    if unseal.exists():
        prior = read_json(unseal, "unseal record")
        if prior.get("verdicts") != hashes:
            raise Refused("verdicts changed since the unseal record was written")
    else:
        write_json(unseal, {"at": datetime.now(timezone.utc).isoformat(),
                            "manifest_sha256": manifest_sha, "mapping_sha256": mapping_sha,
                            "verdicts": hashes})

    rows, agree, pairs = [], 0, 0
    for e in manifest["entries"]:
        m = mapping[e["opaque"]]
        meta = manifest["criteria"][e["pick"]]
        w = eval_dir / "work" / e["opaque"] / "verdicts"
        failed = [read_json(p, "failed call") for p in sorted(w.glob("*.failed-*.json"))] \
            if w.exists() else []
        row = {"opaque": e["opaque"], "replicate": m["replicate"], "arm": m["arm"],
               "pick": e["pick"], "scored": e["score"], "score": None, "criteria": {},
               "defects": [], "removal": [], "unparseable": 0, "category": None,
               "judge_scope": m["judge_scope"], "no_message": m["no_message"],
               "unblinded": m["unblinded"], "rule1": m["rule1"],
               "rule2_flagged": m["rule2_flagged"], "outcome_kind": m["outcome_kind"],
               "uncommitted_nonempty": m["uncommitted_nonempty"],
               "queue_status": m["queue_status"], "diff_hits": m["diff_hits"],
               "failed_calls": len(failed),
               "breaches": sorted({b for f in failed for b in f.get("breaches") or []})}
        if e["score"]:
            reps_v = []
            for n in range(1, reps + 1):
                v, defects, removals, ok = parse_score(
                    verdicts[str(w / ("score-%d.json" % n))]["text"], meta["ids"])
                reps_v.append(v)
                row["unparseable"] += 0 if ok else 1
                row["defects"] += [dict(d, repeat=n) if isinstance(d, dict) else {"what": d, "repeat": n}
                                   for d in defects]
                row["removal"] += ["%s (repeat %d)" % (i, n) for i in removals]
            scored_ids = [i for i in meta["ids"] if i not in meta["undischargeable"]]
            for i in scored_ids:
                vs = [r[i] for r in reps_v]
                pairs += 1
                agree += len(set(vs)) == 1
                row["criteria"][i] = vs[0] if len(set(vs)) == 1 else "cannot tell"
            met = sum(1 for i in scored_ids if row["criteria"][i] == "met")
            row["score"] = (met / len(scored_ids)) if scored_ids else None
        if m["rule1"]:
            row["category"] = "lever-stop"
        elif e["judge"]:
            cats = []
            for n in range(1, reps + 1):
                c, ok = parse_judge(verdicts[str(w / ("judge-%d.json" % n))]["text"])
                cats.append(c)
                row["unparseable"] += 0 if ok else 1
            row["category"] = cats[0] if len(set(cats)) == 1 else "cannot tell"
        row["censored_by_judgment"] = row["category"] in CENSORING
        rows.append(row)

    rows.sort(key=lambda r: (r["pick"], r["arm"], r["replicate"]))
    picks = {}
    for r in rows:
        p = picks.setdefault((r["pick"], r["arm"]), {
            "blind": [], "unblinded": [], "no_score": 0, "categories": {},
            "rule1": 0, "flagged": 0, "unparseable": 0, "replicates": 0,
            "no_message": 0, "failed_calls": 0, "breaches": 0})
        p["replicates"] += 1
        p["rule1"] += r["rule1"]
        p["flagged"] += r["rule2_flagged"]
        p["unparseable"] += r["unparseable"]
        p["failed_calls"] += r["failed_calls"]
        p["breaches"] += len(r["breaches"])
        p["no_message"] += bool(r["judge_scope"] and r["no_message"])
        # Stop categories are outcome 7's: judging scope only. A rule-1 hit
        # outside it is counted in `rule1` (outcome 5) and nowhere else.
        if r["category"] and r["judge_scope"]:
            p["categories"][r["category"]] = p["categories"].get(r["category"], 0) + 1
        if r["scored"] and not r["censored_by_judgment"]:
            if r["score"] is None:
                p["no_score"] += 1
            elif r["unblinded"]:
                p["unblinded"].append(r["score"])
            else:
                p["blind"].append(r["score"])
    for p in picks.values():
        p["median_blind"] = median(p["blind"]) if p["blind"] else None

    esc = {}
    for opaque, m in sorted(mapping.items(), key=lambda kv: kv[1]["replicate"]):
        qt, pt = captured_journal(m["capture"])
        if qt is None or pt is None:
            esc[m["replicate"]] = "unknown (no captured journal)"
            continue
        mode, plan_gate = quality_outcomes.posture(qt)
        per, _ = quality_outcomes.escalations(pt, mode, plan_gate)
        esc[m["replicate"]] = {
            issue: (None if c is None else dict(c, outcome4=c["escalations"] + c["unclassified"]))
            for issue, c in per.items()}

    report = {"dry_run": manifest["dry_run"],
              "stub": any(v["stub"] for v in verdicts.values()),
              "manifest_sha256": manifest_sha, "mapping_sha256": mapping_sha, "rows": rows,
              "picks": [{"pick": k[0], "arm": k[1], **v} for k, v in sorted(picks.items())],
              "agreement": (agree / pairs) if pairs else None, "pairs": pairs,
              "escalations": esc}
    print_report(report, out)
    return report


def fmt_score(s):
    return "none" if s is None else "%.3f" % s


def print_report(rep, out):
    tag = ("DRY RUN  " if rep["dry_run"] else "") + ("STUB  " if rep["stub"] else "")
    w = lambda s: print(tag + s, file=out)
    if rep["dry_run"]:
        w("Dry run: the pipeline only. Not an endpoint result; no comparison is drawn.")
    if rep["stub"]:
        w("Stubbed: canned verdicts, no model read anything.")
    w("manifest sha256 %s; seal sha256 %s" % (rep["manifest_sha256"], rep["mapping_sha256"]))
    w("Scorer agreement between repeats: %s over %d criterion pairs"
      % ("n/a" if rep["agreement"] is None else "%.3f" % rep["agreement"], rep["pairs"]))
    for r in rep["rows"]:
        if r["category"]:
            cat = r["category"]
        elif r["judge_scope"] and r["no_message"]:
            cat = "no final message (reported, not judged)"
        else:
            cat = "not judged (scope)"
        w("%s %s %s (opaque %s): score=%s category=%s censored_by_judgment=%s unblinded=%s "
          "rule1=%s flagged=%s unparseable=%d failed_calls=%d outcome_kind=%s uncommitted=%s "
          "status=%s"
          % (r["pick"], r["arm"], r["replicate"], r["opaque"],
             fmt_score(r["score"]) if r["scored"] else "not scored (scope)",
             cat, r["censored_by_judgment"], r["unblinded"], r["rule1"],
             r["rule2_flagged"], r["unparseable"], r["failed_calls"], r["outcome_kind"],
             r["uncommitted_nonempty"], r["queue_status"]))
        for i, v in sorted(r["criteria"].items()):
            w("    criterion %s: %s" % (i, v))
        for d in r["defects"]:
            w("    defect (repeat %s): %s" % (d.get("repeat"), d.get("what")))
        for t in r["removal"]:
            w("    removal: %s" % t)
        for b in r["breaches"]:
            w("    isolation breach on a failed call: %s" % b)
    for p in rep["picks"]:
        w("%s %s: median blind score=%s over %d; unblinded (never pooled)=%s; no score=%d; "
          "stop categories (judging scope)=%s; no final message=%d; rule-1 lever stops=%d of %d; "
          "flagged judgments=%d; unparseable=%d; failed calls=%d; breaches=%d"
          % (p["pick"], p["arm"], fmt_score(p["median_blind"]), len(p["blind"]),
             [round(s, 3) for s in p["unblinded"]], p["no_score"],
             json.dumps(p["categories"], sort_keys=True), p["no_message"], p["rule1"],
             p["replicates"], p["flagged"], p["unparseable"], p["failed_calls"], p["breaches"]))
    for rid, e in rep["escalations"].items():
        w("escalations() over %s's captured journal (beside, compared with nothing; "
          "outcome4 = escalations + unclassified): %s" % (rid, json.dumps(e, sort_keys=True)))


# --- CLI ---------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("relabel")
    r.add_argument("--replicate", action="append", required=True)
    r.add_argument("--criteria", action="append", required=True)
    r.add_argument("--leak-file", required=True)
    r.add_argument("--scope", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--seal", required=True)
    r.add_argument("--dry-run", action="store_true")
    for name in ("score", "judge"):
        s = sub.add_parser(name)
        s.add_argument("--eval", required=True)
        s.add_argument("--model", required=True)
        s.add_argument("--effort", required=True)
        s.add_argument("--max-calls", type=int, required=True)
        s.add_argument("--stub")
        s.add_argument("--claude-bin", default="claude")
    t = sub.add_parser("tally")
    t.add_argument("--eval", required=True)
    t.add_argument("--seal", required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "relabel":
            crit = {}
            for c in a.criteria:
                pick, sep, path = c.partition("=")
                if not sep or not pick or not path:
                    raise Refused("--criteria wants <pick>=<file>, got %r" % c)
                if pick in crit:
                    raise Refused("--criteria given twice for pick %r" % pick)
                crit[pick] = path
            msha, ssha = relabel([parse_replicate(s) for s in a.replicate], crit,
                                 a.leak_file, a.scope, a.out, a.seal, a.dry_run)
            print("manifest sha256 %s\nseal sha256 %s\nRecord both before scoring." % (msha, ssha))
        elif a.cmd in ("score", "judge"):
            stub = RecordingStub(a.stub) if a.stub else None
            n, failed = run_calls(a.cmd, a.eval, a.model, a.effort, a.max_calls, stub,
                                  a.claude_bin)
            print("%s: %d call(s) made, %d failed" % (a.cmd, n, failed))
            if failed:
                print("FAILED: %d call(s) wrote a .failed record and no verdict; read them "
                      "before re-running, which is a further call" % failed, file=sys.stderr)
                return 1
        else:
            tally(a.eval, a.seal)
    except Refused as e:
        print("refused: %s" % e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
