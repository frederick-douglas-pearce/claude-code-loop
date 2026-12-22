#!/usr/bin/env python3
"""R1's redaction-list check (#476): does `r1-leak.json` carry every value that
tells R1's arms apart?

Usage:

    python3 docs/research/redaction_list_check.py pins --harness-commit <rev> \\
        --pin <plugin commit>:<version-dir> [--pin ...] \\
        [--leak-file docs/research/r1-leak.json] [--repo <repo>] [--json]
    python3 docs/research/redaction_list_check.py captures \\
        --replicate <arm>:<pick>:<capture dir> [--replicate ...] \\
        --leak-file docs/research/r1-leak.json --report <report.json> [--json]

Exit status: 0 derived or passed (with `pins --leak-file`, every value is in the
list), 1 a value is missing from the list (`captures`: the check failed), 2
refused: any failure to derive or check, an unexpected error included.

Stdlib only, deliberately: `TEST_CMD` runs its test on bare `python3`.

WHY. `r1-preregistration.md` section 2's redaction row registers, for each arm,
values a scorer could use to tell the arms apart. Two of them are not written
anywhere before a replicate runs, so they have to be derived:
  * `marketplace_commit`: the SHA `replicate.py run` records for the plugin
    marketplace it builds from the pin. It depends on the pin, the
    `--version-dir`, and the harness's build code, so the row requires it at the
    registered harness commit.
  * `stop_record_unit.sha256`: the sha256 of the pin's stop-record unit, which
    `run` records under the stop-record reply policies.

MODE `pins`. For each `--pin`, derives both values as `run` does: `git archive`
of the pin, the stop-record unit read with `read_stop_contract`, `plugin.json`'s
`version` set to the `--version-dir`, then `build_base`. The three steps are the
harness's own functions (`extract_plugin`, `read_stop_contract`,
`build_marketplace`), which `run` calls too; `test_replicate.py`'s
`SharedPluginStepsTests` pins that `run` records the values `derive_all`
derives for the same pin. A pin whose tree has no stop-record unit reports that
value as absent.

THE HARNESS COMMIT. `--harness-commit` is required. The script `git archive`s
`docs/research/` at that commit and derives in a child `python3 -I -B` that
loads `replicate.py` and this script from that copy: `replicate.py` puts its
own directory on `sys.path` and imports sibling modules, so an in-process
import could mix two harnesses. A harness commit that cannot be imported, has
no copy of this script, or predates `extract_plugin` and `build_marketplace`,
refuses and says which.

THE LIST CHECK. With `--leak-file`, each derived value must be in `redaction` in
full and as its 7-character prefix, matched exactly, as `blind_eval.py`'s leak
check matches. The leak file is read by `blind_eval.load_leak_file`, so it is
refused where `relabel` would refuse it. The script never edits the leak file.

MODE `captures`. Run after the last replicate and before `blind_eval.py
relabel`, over the same `--replicate` list (parsed by `blind_eval`'s own
`parse_replicate`). The rule is the owner's (section 2's redaction row): the
list must carry every `environment.json` value that is the same in every
replicate of an arm and differs between the arms, judged within each pick.
  * Each `environment.json` is flattened to leaves. A list of objects is indexed
    (`turns[0].status`); a list of scalars gives one leaf per distinct item
    (`stop_record_unit.kinds[]`), so position never counts; an empty object or
    list is a leaf of its own.
  * In every string, each of the replicate's own ids, the terms `relabel` adds
    (`blind_eval.replicate_ids`), becomes PLACEHOLDER, longest first. No leaf
    is exempt by name or because it contains an id.
  * Leaves on OUTCOME_LEAVES record how a run went and are left out. Every
    other leaf is checked.
  * A leaf is dropped when two replicates of one (arm, pick) carry it with
    different values, and only then. Otherwise each arm reads as the value its
    replicates carry, or as absent, and the leaf is kept when the arms' readings
    differ.
  * A kept string with no placeholder must be in `redaction` exactly, and a
    40- or 64-hex value as its 7-character prefix too. A kept string with a
    placeholder must read the same in every arm after `relabel`'s own
    redaction (`blind_eval.leak_check`). A kept value that is not a string
    fails: no redaction term can hold it. And every 40- or 64-hex term in
    `redaction` must have its 7-character prefix there too.
It refuses (exit 2, no report) unless every pick has every arm with at least
two replicates, every capture and replicate id is given once, and every
`environment.json` reads as an object naming its replicate. It writes `--report`
on pass and on fail, never over an existing file: `result`, the checker's
commit and whether `docs/research/` is clean, the captures' harness commits,
the rule's constants, the inputs' sha256, the kept leaves, and the failures by
kind. An absent report reads as not run. `relabel` does not read the report.

BOUND. `pins` checks only the two derived values above. `captures` checks
`environment.json` against the list; it does not search any run's work, which
is `blind_eval.py`'s leak check. OUTCOME_LEAVES leaves out text the plugin under
test writes from its stop-record unit (`stops[*].reply`, the record's
`options[*].reply` and `recommended`), so an arm difference there is covered
only through `stop_record_unit.sha256`. The checker runs from the working tree,
not a harness commit: the report records both, and prints a line when they
differ.
"""
import argparse
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
RESEARCH = "docs/research"
REQUIRED = ("extract_plugin", "read_stop_contract", "build_marketplace", "STOP_RECORD_UNIT")
VALUES = ("marketplace_commit", "stop_record_unit_sha256")


class Refused(Exception):
    """The check will not run, and says why."""


def git_env():
    """No global or system config and no `GIT_*` from the caller."""
    return {"PATH": os.environ.get("PATH") or "/usr/bin:/bin", "HOME": "/nonexistent",
            "LANG": "C", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def git(repo, *args, text=True):
    return subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf",
                           "-C", str(repo), *args], check=True, env=git_env(),
                          capture_output=True, text=text).stdout


def resolve(repo, rev, what):
    try:
        return git(repo, "rev-parse", "--verify", "--quiet", rev + "^{commit}").strip()
    except subprocess.CalledProcessError:
        raise Refused("%s %r does not resolve to a commit in %s" % (what, rev, repo))


def parse_pin(s):
    """`<commit>:<version-dir>` -> (commit, version dir)."""
    commit, sep, vdir = s.partition(":")
    if not sep or not commit or not re.fullmatch(r"\d+\.\d+\.\d+", vdir, re.ASCII):
        raise Refused("pin %r is not <commit>:<x.y.z version dir>" % s)
    return commit, vdir


def derive(R, repo, commit, version_dir):
    """Derive one pin's values with the harness module `R`. -> dict."""
    resolved = resolve(repo, commit, "pin")
    with tempfile.TemporaryDirectory(prefix="redaction-list-check-") as t:
        archive = pathlib.Path(t) / "plugin-archive"
        R.extract_plugin(repo, resolved, archive)
        unit = None
        if (archive / R.STOP_RECORD_UNIT).is_file():
            try:
                _kinds, prov = R.read_stop_contract(archive)
            except R.Refused as exc:
                raise Refused("pin %s: %s" % (commit, exc))
            unit = prov["sha256"]
        mk_sha, version = R.build_marketplace(archive, pathlib.Path(t) / "marketplace",
                                              version_dir)
    return {"pin": commit, "plugin_commit": resolved, "version_dir": version,
            "marketplace_commit": mk_sha, "stop_record_unit_sha256": unit}


def derive_all(R, repo, pins):
    missing = [name for name in REQUIRED if not hasattr(R, name)]
    if missing:
        raise Refused("the harness lacks %s; it predates #476, so it cannot derive as "
                      "`run` does" % ", ".join(missing))
    return [derive(R, repo, c, v) for c, v in pins]


# The child process: loads `replicate` and this script from the archived
# harness only. This string is the one piece the working tree supplies.
CHILD = r"""
import json, os, sys, importlib.util
harness, repo, pins = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
me = os.path.join(harness, "redaction_list_check.py")
if not os.path.isfile(me):
    print(json.dumps({"refused": "the harness has no redaction_list_check.py"}))
    sys.exit(0)
sys.path[:0] = [harness]
try:
    import replicate as R
except BaseException as exc:
    print(json.dumps({"refused": "cannot import the harness's replicate.py: %s: %s"
                      % (type(exc).__name__, exc)}))
    sys.exit(0)
spec = importlib.util.spec_from_file_location("redaction_list_check_child", me)
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)
try:
    print(json.dumps({"rows": C.derive_all(R, repo, pins)}))
except C.Refused as exc:
    print(json.dumps({"refused": str(exc)}))
"""


def row_ok(row):
    """A derived row as `derive` builds it: every field present, with its type
    and form."""
    def hexed(v, n):
        return isinstance(v, str) and re.fullmatch("[0-9a-f]{%d}" % n, v) is not None
    unit = row.get("stop_record_unit_sha256", "") if isinstance(row, dict) else ""
    return isinstance(row, dict) and \
        set(row) == {"pin", "plugin_commit", "version_dir", *VALUES} and \
        all(isinstance(row[k], str) and row[k] for k in ("pin", "version_dir")) and \
        hexed(row["plugin_commit"], 40) and hexed(row["marketplace_commit"], 40) and \
        (unit is None or hexed(unit, 64))


def derive_at(repo, harness_commit, pins):
    """Derive every pin with the harness at `harness_commit`. -> (sha, rows)."""
    sha = resolve(repo, harness_commit, "harness commit")
    with tempfile.TemporaryDirectory(prefix="redaction-list-harness-") as t:
        try:
            arch = git(repo, "archive", sha, RESEARCH, text=False)
        except subprocess.CalledProcessError as exc:
            raise Refused("cannot archive %s at harness commit %s: %s"
                          % (RESEARCH, sha[:7], exc.stderr.decode(errors="replace").strip()))
        try:
            subprocess.run(["tar", "-x", "-C", t], input=arch, check=True, capture_output=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise Refused("cannot extract the harness at %s: %s" % (sha[:7], exc))
        child = subprocess.run(
            [sys.executable, "-I", "-B", "-c", CHILD, os.path.join(t, RESEARCH),
             str(repo), json.dumps(pins)], capture_output=True, text=True)
    err = (child.stderr.strip().splitlines() or ["no-stderr"])[-1]
    try:
        out = json.loads(child.stdout)
    except ValueError:
        out = None
    if child.returncode != 0 or not isinstance(out, dict):
        raise Refused("deriving at harness commit %s failed (exit %d): %s"
                      % (sha[:7], child.returncode, err))
    if isinstance(out.get("refused"), str) and set(out) == {"refused"}:
        raise Refused("harness commit %s: %s" % (sha[:7], out["refused"]))
    rows = out.get("rows")
    if set(out) != {"rows"} or not isinstance(rows, list) or len(rows) != len(pins) or \
            not all(row_ok(r) for r in rows):
        raise Refused("harness commit %s: the child's reply is not the expected shape"
                      % sha[:7])
    return sha, rows


def scorer():
    """`blind_eval`, imported on first use only: the `pins` child never needs
    the scorer, so a harness commit carrying this script does not make
    deriving depend on the scorer importing."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import blind_eval
    return blind_eval


def by_scorer(fn, *args):
    """Call a `blind_eval` function; its refusal is this script's refusal."""
    B = scorer()
    try:
        return fn(B)(*args)
    except B.Refused as exc:
        raise Refused(str(exc))


def load_leak(path):
    """The leak file as `relabel` reads it (`blind_eval.load_leak_file`), so
    this check refuses what `relabel` refuses. -> (terms, lever-stop pattern)."""
    return by_scorer(lambda B: B.load_leak_file, path, False)


def load_terms(path):
    return set(load_leak(path)[0])


def missing_terms(rows, terms):
    """-> [(pin, value name, form)] for every derived value the list lacks."""
    out = []
    for row in rows:
        for name in VALUES:
            value = row[name]
            if value is None:
                continue
            for form in (value, value[:7]):
                if form not in terms:
                    out.append((row["pin"], name, form))
    return out


def report(harness_sha, rows, leak_file=None):
    rep = {"harness_commit": harness_sha, "pins": rows}
    if leak_file is not None:
        miss = missing_terms(rows, load_terms(leak_file))
        rep["leak_file"] = str(leak_file)
        rep["missing"] = [{"pin": p, "value": n, "term": f} for p, n, f in miss]
    return rep


def render(rep):
    lines = ["harness commit %s" % rep["harness_commit"]]
    for row in rep["pins"]:
        unit = row["stop_record_unit_sha256"]
        lines.append("pin %s (%s) at %s" % (row["pin"], row["plugin_commit"], row["version_dir"]))
        lines.append("  marketplace_commit       %s  %s"
                     % (row["marketplace_commit"], row["marketplace_commit"][:7]))
        lines.append("  stop_record_unit.sha256  %s"
                     % ("%s  %s" % (unit, unit[:7]) if unit else "absent (no stop-record unit)"))
    if "missing" in rep:
        if rep["missing"]:
            lines.append("MISSING from %s:" % rep["leak_file"])
            lines += ["  %s %s %s" % (m["pin"], m["value"], m["term"]) for m in rep["missing"]]
        else:
            lines.append("every derived value is in %s, in full and 7-character"
                         % rep["leak_file"])
    return "\n".join(lines) + "\n"


# --- mode `captures` -----------------------------------------------------------

PLACEHOLDER = "{replicate-id}"
SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}", re.ASCII)
SHORT = 7


class Tok:
    """A path component that is not a key or an index."""
    def __init__(self, text):
        self.text = text

    def __repr__(self):
        return self.text


STAR = Tok("[*]")          # any index of a list of objects (OUTCOME_LEAVES only)
MEMBER = Tok("[]")         # an item of a list of scalars, by membership
EMPTY_OBJECT, EMPTY_LIST = Tok("{}"), Tok("[]")
ABSENT = Tok("absent")

# Leaves that record how a run went, not how it was set up: left out of the
# check (owner, #476 slice B plan gate, 2026-12-22: "B1, as written"). Exact
# paths; `[*]` is any index of a list of objects, `[]` an item of a list of
# scalars. Never a prefix: a path not listed here is checked.
OUTCOME_LEAVES = (
    "turns", "turns[*].turn", "turns[*].returncode", "turns[*].status", "turns[*].timeout_s",
    "invocations", "unattended", "outcome_kind", "outcome",
    "stops", "stops[*].turn", "stops[*].reader", "stops[*].record", "stops[*].record.kind",
    "stops[*].record.issue", "stops[*].record.status", "stops[*].record.options",
    "stops[*].record.options[*].id", "stops[*].record.options[*].reply",
    "stops[*].record.recommended", "stops[*].record.rounds.code-review",
    "stops[*].record.rounds.ac-verify", "stops[*].record.at", "stops[*].raw",
    "stops[*].routine", "stops[*].decision", "stops[*].reply",
    "stops_read.total", "stops_read.non_routine",
    "sandbox_merged_prs", "sandbox_merged_prs[]", "sandbox_merged_prs.error",
    "error_result.kind", "error_result.result_index", "error_result.results_total",
    "error_result.is_error", "error_result.terminal_reason", "error_result.api_error_status",
    "error_result.api_error_type", "error_result.result",
    "stop_capture.head_sha", "stop_capture.bytes_charged", "stop_capture.sha256",
    "stop_capture.errors", "stop_capture.errors[]", "stop_capture.files.diff",
    "stop_capture.files.uncommitted", "stop_capture.files.head", "stop_capture.files.branch",
    "stop_capture.files.status", "stop_capture.files.ledger",
)


def parse_leaf(text):
    """An OUTCOME_LEAVES entry -> its path tuple."""
    out = []
    for m in re.finditer(r"\[\*\]|\[\]|[^.\[\]]+", text):
        tok = m.group(0)
        out.append(STAR if tok == "[*]" else MEMBER if tok == "[]" else tok)
    return tuple(out)


OUTCOME_PATHS = {parse_leaf(e) for e in OUTCOME_LEAVES}


def shown(path):
    """A path tuple as text. Display only: paths are compared as tuples."""
    out = ""
    for c in path:
        if isinstance(c, int):
            out += "[%d]" % c
        elif isinstance(c, Tok):
            out += c.text
        else:
            out += ("." if out else "") + c
    return out


def canon(v):
    """A typed comparison key: `True` and `1` differ, `{}` and `"{}"` differ."""
    if isinstance(v, Tok):
        return "\0" + v.text
    return json.dumps(v)


def flatten(env, ids):
    """`environment.json` -> {path tuple: value}. In every string, each of the
    replicate's own ids (longest first) becomes PLACEHOLDER. A list of scalars
    gives one leaf per distinct item, (path, MEMBER, item), whose value is the
    item: position never counts. A list holding any object is indexed."""
    ids = sorted(set(ids), key=len, reverse=True)

    def norm(v):
        if isinstance(v, str):
            for i in ids:
                v = v.replace(i, PLACEHOLDER)
        return v

    out = {}

    def walk(o, path):
        if isinstance(o, dict):
            if not o:
                out[path] = EMPTY_OBJECT
            for k, v in o.items():
                walk(v, path + (k,))
        elif isinstance(o, list):
            if not o:
                out[path] = EMPTY_LIST
            elif not any(isinstance(x, (dict, list)) for x in o):
                for x in o:
                    x = norm(x)
                    out[path + (MEMBER, canon(x))] = x
            else:
                for i, x in enumerate(o):
                    walk(x, path + (i,))
        else:
            out[path] = norm(o)

    walk(env, ())
    return out


def is_outcome(key):
    general = []
    for c in key:
        if c is MEMBER:
            general.append(MEMBER)
            break                                  # the item is the value, not the path
        general.append(STAR if isinstance(c, int) else c)
    return tuple(general) in OUTCOME_PATHS


def leaf_path(key):
    """The displayed path of a leaf key: a membership key without its item."""
    return shown(key[:key.index(MEMBER) + 1] if MEMBER in key else key)


def read_env(capture):
    path = capture / "environment.json"

    def bad_constant(c):
        raise ValueError("non-JSON constant %s" % c)
    try:
        raw = path.read_bytes()
        env = json.loads(raw.decode(), parse_constant=bad_constant)
    except (OSError, ValueError) as exc:
        raise Refused("%s unreadable: %s" % (path, exc))
    if not isinstance(env, dict):
        raise Refused("%s is not a JSON object" % path)
    rid = env.get("replicate")
    if not isinstance(rid, str) or not rid:
        raise Refused("%s names no replicate id" % path)
    return env, rid, hashlib.sha256(raw).hexdigest()


def load_replicates(specs):
    """--replicate specs -> rows, refusing what the check cannot judge."""
    rows, seen_ids, seen_dirs = [], set(), set()
    for spec in specs:
        arm, pick, capture = by_scorer(lambda B: B.parse_replicate, spec)
        if capture in seen_dirs:
            raise Refused("capture %s given twice" % capture)
        seen_dirs.add(capture)
        env, rid, sha = read_env(capture)
        if rid in seen_ids:
            raise Refused("replicate %s given twice" % rid)
        seen_ids.add(rid)
        ids = by_scorer(lambda B: B.replicate_ids, capture, rid)
        rows.append({"arm": arm, "pick": pick, "capture": str(capture), "replicate": rid,
                     "replicate_ids": ids, "environment_sha256": sha,
                     "harness_commit": env.get("harness_commit"),
                     "leaves": flatten(env, ids)})
    arms = sorted({r["arm"] for r in rows})
    if len(arms) < 2:
        raise Refused("the check compares arms: give replicates of at least two arms")
    for pick in sorted({r["pick"] for r in rows}):
        for arm in arms:
            n = sum(1 for r in rows if r["pick"] == pick and r["arm"] == arm)
            if n < 2:
                raise Refused("pick %s has %d replicate(s) of arm %s; the check needs at "
                              "least 2 per arm and pick, or every leaf reads as constant"
                              % (pick, n, arm))
    return arms, rows


def kept_leaves(arms, rows):
    """-> [(pick, key, {arm: value or ABSENT})] for every leaf not on
    OUTCOME_LEAVES that no cell shows varying and whose arm readings differ.
    A cell varies only when two replicates carrying the leaf disagree: a leaf
    missing from some replicates of a cell is not dropped for that."""
    out = []
    for pick in sorted({r["pick"] for r in rows}):
        cells = {arm: [r["leaves"] for r in rows if r["pick"] == pick and r["arm"] == arm]
                 for arm in arms}
        keys = set().union(*(lv for c in cells.values() for lv in c))
        for key in sorted((k for k in keys if not is_outcome(k)), key=repr):
            readings, varied = {}, False
            for arm, cell in cells.items():
                carried = {canon(lv[key]): lv[key] for lv in cell if key in lv}
                if len(carried) > 1:
                    varied = True
                    break
                readings[arm] = next(iter(carried.values())) if carried else ABSENT
            if not varied and len({canon(v) for v in readings.values()}) > 1:
                out.append((pick, key, readings))
    return out


def judge(kept, terms, lever_stop):
    """Apply the rule to the kept leaves. -> failures by kind."""
    B = scorer()
    fail = {"missing": [], "not_a_string": [], "unequal_after_redaction": [],
            "prefix_missing": []}

    def redacted(v):
        return B.leak_check("", v, terms, lever_stop)["message"]

    for pick, key, readings in kept:
        leaf = leaf_path(key)
        placeheld = any(isinstance(v, str) and PLACEHOLDER in v for v in readings.values())
        for arm, v in readings.items():
            if v is ABSENT:
                continue
            if not isinstance(v, str):
                fail["not_a_string"].append({"pick": pick, "leaf": leaf, "arm": arm,
                                             "value": value_json(v)})
            elif PLACEHOLDER not in v:
                forms = [v, v[:SHORT]] if SHA.fullmatch(v) else [v]
                for form in forms:
                    if form not in terms:
                        fail["missing"].append({"pick": pick, "leaf": leaf, "arm": arm,
                                                "term": form})
        if placeheld:
            after = {arm: (redacted(v) if isinstance(v, str) else None)
                     for arm, v in readings.items()}
            if any(a is None for a in after.values()) or len(set(after.values())) > 1:
                fail["unequal_after_redaction"].append({"pick": pick, "leaf": leaf,
                                                        "after_redaction": after})
    for t in sorted(terms):
        if SHA.fullmatch(t) and t[:SHORT] not in terms:
            fail["prefix_missing"].append({"term": t, "prefix": t[:SHORT]})
    return fail


def value_json(v):
    if v is ABSENT:
        return {"absent": True}
    if isinstance(v, Tok):
        return {"empty": "object" if v is EMPTY_OBJECT else "list"}
    return v


def checker_provenance():
    try:
        commit = git(REPO, "rev-parse", "HEAD").strip()
        dirty = git(REPO, "status", "--porcelain", "--untracked-files=all", "--", RESEARCH)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise Refused("cannot read the checker's commit in %s: %s" % (REPO, exc))
    return {"commit": commit, "tree_clean": dirty == ""}


def captures(specs, leak_file, report_path):
    """The capture check. -> the report, written to `report_path`."""
    report_path = pathlib.Path(report_path)
    if report_path.exists():
        raise Refused("report %s already exists; a report is never overwritten" % report_path)
    terms, lever_stop = load_leak(leak_file)
    terms = set(terms)
    arms, rows = load_replicates(specs)
    checker = checker_provenance()
    kept = kept_leaves(arms, rows)
    fail = judge(kept, terms, lever_stop)
    harness = sorted({r["harness_commit"] for r in rows if isinstance(r["harness_commit"], str)})
    rep = {
        "result": "fail" if any(fail.values()) else "pass",
        "checker": checker,
        "capture_harness_commits": harness,
        "checker_commit_differs": harness != [checker["commit"]],
        "rule": {"outcome_leaves": list(OUTCOME_LEAVES), "sha_pattern": SHA.pattern,
                 "short_form": SHORT, "placeholder": PLACEHOLDER},
        "leak_file": {"path": str(leak_file),
                      "sha256": hashlib.sha256(pathlib.Path(leak_file).read_bytes()).hexdigest()},
        "replicates": [{k: r[k] for k in r if k != "leaves"} for r in rows],
        "kept": [{"pick": p, "leaf": leaf_path(k),
                  "readings": {a: value_json(v) for a, v in rd.items()}}
                 for p, k, rd in kept],
        **fail,
    }
    try:
        with open(report_path, "x") as f:
            f.write(json.dumps(rep, indent=2) + "\n")
    except OSError as exc:
        raise Refused("cannot write report %s: %s" % (report_path, exc))
    return rep


def render_captures(rep, report_path):
    lines = ["capture check: %s (report %s)" % (rep["result"].upper(), report_path),
             "checker %s%s" % (rep["checker"]["commit"],
                               "" if rep["checker"]["tree_clean"] else " (docs/research dirty)")]
    if rep["checker_commit_differs"]:
        lines.append("NOTE: the checker's commit is not the captures' harness commit (%s)"
                     % (", ".join(rep["capture_harness_commits"]) or "none recorded"))
    lines.append("%d replicates, %d arm-identifying values kept (counted per pick), "
                 "outcome-leaf list of %d entries not checked"
                 % (len(rep["replicates"]), len(rep["kept"]), len(rep["rule"]["outcome_leaves"])))
    for m in rep["missing"]:
        lines.append("  MISSING  %s %s (%s): %s" % (m["pick"], m["leaf"], m["arm"], m["term"]))
    for m in rep["not_a_string"]:
        lines.append("  NOT A STRING  %s %s (%s): %s"
                     % (m["pick"], m["leaf"], m["arm"], json.dumps(m["value"])))
    for m in rep["unequal_after_redaction"]:
        lines.append("  UNEQUAL AFTER REDACTION  %s %s: %s"
                     % (m["pick"], m["leaf"], json.dumps(m["after_redaction"])))
    for m in rep["prefix_missing"]:
        lines.append("  NO 7-CHARACTER FORM  %s (needs %s)" % (m["term"], m["prefix"]))
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = ap.add_subparsers(dest="mode", required=True)
    p = sub.add_parser("pins")
    p.add_argument("--harness-commit", required=True)
    p.add_argument("--pin", action="append", required=True, metavar="COMMIT:VERSION_DIR")
    p.add_argument("--leak-file")
    p.add_argument("--repo", default=str(REPO))
    p.add_argument("--json", action="store_true")
    c = sub.add_parser("captures")
    c.add_argument("--replicate", action="append", required=True,
                   metavar="ARM:PICK:CAPTURE_DIR")
    c.add_argument("--leak-file", required=True)
    c.add_argument("--report", required=True)
    c.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.mode == "captures":
            rep = captures(a.replicate, a.leak_file, a.report)
            sys.stdout.write(json.dumps(rep, indent=2) + "\n" if a.json
                             else render_captures(rep, a.report))
            return 1 if rep["result"] == "fail" else 0
        pins = [parse_pin(s) for s in a.pin]
        sha, rows = derive_at(pathlib.Path(a.repo).resolve(), a.harness_commit, pins)
        rep = report(sha, rows, a.leak_file)
        sys.stdout.write(json.dumps(rep, indent=2) + "\n" if a.json else render(rep))
    except Refused as exc:
        sys.stderr.write("redaction_list_check: refused: %s\n" % exc)
        return 2
    except Exception as exc:
        sys.stderr.write("redaction_list_check: refused: unexpected %s: %s\n"
                         % (type(exc).__name__, exc))
        return 2
    return 1 if rep.get("missing") else 0


if __name__ == "__main__":
    sys.exit(main())
