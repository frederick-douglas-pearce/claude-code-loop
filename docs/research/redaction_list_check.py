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
`parse_replicate`), from a checkout whose `docs/research/*.py` are the harness
commit the replicates record. The rule is the owner's (section 2's redaction
row): the list must carry every `environment.json` value that is the same in
every replicate of an arm and differs between the arms, judged within each pick.
  * Each `environment.json` is flattened to leaves. Position never counts in
    any list: a list level is written `[*]`, and each distinct value under it
    is a leaf of its own (`stop_record_unit.kinds[*]`). A replicate that
    carries the list but not the value reads as not present there. An empty
    object or list is a leaf of its own. Outside any list, a replicate that
    holds a path as a non-empty object or list, of either kind, reads as not
    present there when another replicate of its arm and pick holds an empty
    object or list, so that arm varies there.
  * The ids of a replicate are the terms `relabel` adds
    (`blind_eval.replicate_ids`). An arm varies at a leaf when two of its
    replicates that carry it differ once every replicate's ids, longest first,
    are replaced by PLACEHOLDER in string values. A varying arm is not judged
    there; the other arms still are.
  * An arm that does not vary reads as its replicates' values with each one's
    own ids replaced, as `relabel` sees them, or as absent or not present. A
    leaf is judged unless every arm reads the same. No leaf is exempt by name
    or because it contains an id.
  * Leaves on OUTCOME_LEAVES record how a run went and are left out. Every
    other leaf is checked.
  * A judged string with no placeholder must be in `redaction` exactly, and a
    40- or 64-hex value as its 7-character prefix too. A judged string with a
    placeholder must read the same in every replicate that carries the leaf,
    in every arm, after `relabel`'s own redaction (`blind_eval.leak_check`). A
    judged value that is not a string fails: no redaction term can hold it.
    And every 40- or 64-hex term in `redaction` must have its 7-character
    prefix there too.
It writes `--report` on pass and on fail, whole or not at all, and never over
an existing file: `result`, the checker's commit and whether `docs/research/` is
clean, the captures' harness commit, the rule's constants, the inputs' sha256,
the judged leaves, and the failures by kind. Refusals (exit 2, no report)
include fewer than two arms, a pick without two replicates of every arm, a
capture or replicate id given twice, an empty id, an unreadable
`environment.json`, a leak file `relabel` would refuse, an existing report, and
a checkout that is not the harness commit. An absent report reads as not run.
`relabel` does not read the report.

BOUND. `pins` checks only the two derived values above. `captures` checks
`environment.json` against the list; it does not search any run's work, which
is `blind_eval.py`'s leak check. OUTCOME_LEAVES leaves out text the plugin under
test writes from its stop-record unit, so an arm difference there is not
checked.
"""
import argparse
import hashlib
import json
import math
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
    """A marker that is not a key, a value from a file, or an index."""
    def __init__(self, text):
        self.text = text

    def __repr__(self):
        return self.text


LIST = Tok("[*]")          # a list level in a path; position never counts
EMPTY_OBJECT, EMPTY_LIST = Tok("{}"), Tok("[]")
ABSENT = Tok("absent")     # no replicate of the arm carries the leaf
NOT_PRESENT = Tok("not present")   # carries the item's list, not the item; or, outside
                                   # any list, a non-empty container beside an empty one in its arm and pick
VARIES = Tok("varies")     # two carriers of the arm disagree
MISSING = Tok("missing")   # this replicate does not carry the leaf

# Leaves that record how a run went, not how it was set up: left out of the
# check (owner, #476 slice B plan gate, 2026-12-22: "B1, as written"). Exact
# paths; `[*]` stands for a list level. Never a prefix: a path not listed here
# is checked.
OUTCOME_LEAVES = (
    "turns", "turns[*].turn", "turns[*].returncode", "turns[*].status", "turns[*].timeout_s",
    "invocations", "unattended", "outcome_kind", "outcome",
    "stops", "stops[*].turn", "stops[*].reader", "stops[*].record", "stops[*].record.kind",
    "stops[*].record.issue", "stops[*].record.status", "stops[*].record.options",
    "stops[*].record.options[*].id", "stops[*].record.options[*].reply",
    "stops[*].record.recommended", "stops[*].record.rounds.code-review",
    "stops[*].record.rounds.ac-verify", "stops[*].record.at", "stops[*].raw",
    "stops[*].routine", "stops[*].decision", "stops[*].reply",
    "stops[*].answered_by", "stops[*].material_plan_gate",
    "stops[*].material_plan_gate.plan_gate_line", "stops[*].material_plan_gate.plan_sha256",
    "stops[*].material_plan_gate.frozen_sha256", "stops[*].material_plan_gate.live_sha256",
    "stops[*].material_plan_gate.risks_raw", "stops[*].material_plan_gate.fallback",
    "stops_read.total", "stops_read.non_routine", "stops_read.material_plan_gate",
    "sandbox_merged_prs", "sandbox_merged_prs[*]", "sandbox_merged_prs.error",
    "error_result.kind", "error_result.result_index", "error_result.results_total",
    "error_result.is_error", "error_result.terminal_reason", "error_result.api_error_status",
    "error_result.api_error_type", "error_result.result",
    "stop_capture.head_sha", "stop_capture.bytes_charged", "stop_capture.sha256",
    "stop_capture.errors", "stop_capture.errors[*]", "stop_capture.files.diff",
    "stop_capture.files.uncommitted", "stop_capture.files.head", "stop_capture.files.branch",
    "stop_capture.files.status", "stop_capture.files.ledger",
)


def parse_leaf(text):
    """An OUTCOME_LEAVES entry -> its path tuple."""
    return tuple(LIST if t == "[*]" else t for t in re.findall(r"\[\*\]|[^.\[\]]+", text))


OUTCOME_PATHS = {parse_leaf(e) for e in OUTCOME_LEAVES}


def shown(path):
    """A path tuple as text. Display only: paths are compared as tuples."""
    out = ""
    for c in path:
        out += c.text if isinstance(c, Tok) else ("." if out else "") + c
    return out


def canon(v):
    """A typed comparison key: `True` and `1` differ, `{}` and `"{}"` differ."""
    if isinstance(v, Tok):
        return "\0" + v.text
    return json.dumps(v)


def replacer(ids):
    """-> a function replacing each of `ids` in a string, longest first."""
    ids = sorted(set(ids), key=len, reverse=True)

    def norm(v):
        if isinstance(v, str):
            for i in ids:
                v = v.replace(i, PLACEHOLDER)
        return v
    return norm


def flatten(env):
    """`environment.json` -> (plain, members, lists, containers). A leaf under
    no list is plain: {path: value}. A leaf under a list is a member: {path:
    [values]}, the list levels written LIST, so position never counts. `lists`
    holds the path of every list the file carries, empty ones included.
    `containers` holds the path of every non-empty object or list. An empty
    object or list is a leaf of its own. Keys and values are as written:
    nothing is normalized here."""
    plain, members, lists, containers = {}, {}, set(), set()

    def record(path, v):
        if LIST in path:
            members.setdefault(path, []).append(v)
        else:
            plain[path] = v

    def walk(o, path):
        if isinstance(o, dict):
            if not o:
                record(path, EMPTY_OBJECT)
            else:
                containers.add(path)
            for k, v in o.items():
                walk(v, path + (k,))
        elif isinstance(o, list):
            lists.add(path)
            if not o:
                record(path, EMPTY_LIST)
            else:
                containers.add(path)
            for x in o:
                walk(x, path + (LIST,))
        else:
            record(path, o)

    walk(env, ())
    return plain, members, lists, containers


def read_env(capture):
    path = capture / "environment.json"

    def bad_constant(c):
        raise ValueError("non-JSON constant %s" % c)

    def finite(s):
        v = float(s)
        if not math.isfinite(v):
            raise ValueError("non-finite number %s" % s)
        return v
    try:
        raw = path.read_bytes()
        env = json.loads(raw.decode(), parse_constant=bad_constant, parse_float=finite)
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
        if not all(ids):
            raise Refused("replicate %s has an empty id term (its stop/branch.txt ends in "
                          "'/'): replacing it would rewrite every value" % rid)
        rows.append({"arm": arm, "pick": pick, "capture": str(capture), "replicate": rid,
                     "replicate_ids": ids, "environment_sha256": sha,
                     "harness_commit": env.get("harness_commit"), "env": env})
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
    union = replacer([i for r in rows for i in r["replicate_ids"]])
    for r in rows:
        r["own"] = replacer(r["replicate_ids"])
        r["plain"], r["members"], r["lists"], r["containers"] = flatten(r["env"])
    return arms, rows, union


def leaves_of(r, union):
    """Every leaf key of one replicate: (path, None) for a plain leaf, and
    (path, item key) for a member, the item key built with `union`."""
    keys = {(p, None) for p in r["plain"]}
    for p, vals in r["members"].items():
        keys.update((p, canon(union(v))) for v in vals)
    return keys


def reading_u(r, key, union):
    """One replicate's reading of a leaf with every replicate's ids replaced
    (`union`), for the variation test: a value key, NOT_PRESENT or MISSING."""
    path, item = key
    if item is None:
        return canon(union(r["plain"][path])) if path in r["plain"] else MISSING
    if any(canon(union(v)) == item for v in r["members"].get(path, ())):
        return item
    inner = path[:len(path) - path[::-1].index(LIST) - 1]
    return NOT_PRESENT if inner in r["lists"] else MISSING


def reading(r, key, union, cell):
    """`reading_u` within the replicate's arm cell (its arm and pick): outside
    any list, a replicate that holds the path as a non-empty object or list,
    of either kind, reads NOT_PRESENT there when another replicate of the cell
    holds an empty one. Otherwise as `reading_u`."""
    u = reading_u(r, key, union)
    path, item = key
    if (u is MISSING and item is None and path in r["containers"]
            and any(o["plain"].get(path) is EMPTY_OBJECT or o["plain"].get(path) is EMPTY_LIST
                    for o in cell)):
        return NOT_PRESENT
    return u


def own_values(r, key, union):
    """One replicate's values of a leaf with only its own ids replaced:
    what `relabel` sees of it."""
    path, item = key
    if item is None:
        return [r["own"](r["plain"][path])] if path in r["plain"] else []
    return [r["own"](v) for v in r["members"].get(path, ()) if canon(union(v)) == item]


def kept_leaves(arms, rows, union):
    """-> [(pick, key, readings, cells)] for every leaf not on OUTCOME_LEAVES
    that is judged: some arm reads as values there. An arm varies at a leaf
    when two replicates carrying it disagree after every replicate's ids are
    replaced; a varying arm is not judged there, and only that arm."""
    out = []
    for pick in sorted({r["pick"] for r in rows}):
        cells = {arm: [r for r in rows if r["pick"] == pick and r["arm"] == arm]
                 for arm in arms}
        keys = set().union(*(leaves_of(r, union) for c in cells.values() for r in c))
        for key in sorted((k for k in keys if k[0] not in OUTCOME_PATHS), key=repr):
            readings = {}
            for arm, cell in cells.items():
                rs = [(r, reading(r, key, union, cell)) for r in cell]
                carried = [(r, u) for r, u in rs if u is not MISSING]
                us = {u if isinstance(u, str) else u.text for _r, u in carried}
                if len(us) > 1:
                    readings[arm] = VARIES
                elif not carried:
                    readings[arm] = ABSENT
                elif carried[0][1] is NOT_PRESENT:
                    readings[arm] = NOT_PRESENT
                else:
                    vals = {}
                    for r, _u in carried:
                        for v in own_values(r, key, union):
                            vals[canon(v)] = v
                    readings[arm] = vals
            shape = {a: (tuple(sorted(v)) if isinstance(v, dict) else v.text)
                     for a, v in readings.items()}
            if VARIES not in readings.values() and len(set(shape.values())) == 1:
                continue                          # every arm reads the same
            if not any(isinstance(v, dict) for v in readings.values()):
                continue                          # no arm has a value to judge
            out.append((pick, key, readings, cells))
    return out


def judge(kept, terms, lever_stop, union):
    """Apply the rule to the kept leaves. -> failures by kind."""
    B = scorer()
    fail = {"missing": [], "not_a_string": [], "unequal_after_redaction": [],
            "prefix_missing": []}

    def redacted(v):
        return B.leak_check("", v, terms, lever_stop)["message"]

    for pick, key, readings, cells in kept:
        leaf = shown(key[0])
        placeheld = False
        for arm, vals in readings.items():
            if not isinstance(vals, dict):
                continue
            for v in vals.values():
                if not isinstance(v, str):
                    fail["not_a_string"].append({"pick": pick, "leaf": leaf, "arm": arm,
                                                 "value": value_json(v)})
                elif PLACEHOLDER in v:
                    placeheld = True
                else:
                    forms = [v, v[:SHORT]] if SHA.fullmatch(v) else [v]
                    for form in forms:
                        if form not in terms:
                            fail["missing"].append({"pick": pick, "leaf": leaf,
                                                    "arm": arm, "term": form})
        if placeheld:
            after, ok = {}, True
            for arm, cell in cells.items():
                seen, carriers = set(), 0
                for r in cell:
                    if reading(r, key, union, cell) is MISSING:
                        continue                  # B4: a non-carrier is no evidence
                    carriers += 1
                    vals = own_values(r, key, union)
                    if not vals or not all(isinstance(v, str) for v in vals):
                        ok = False                # not present there, or not a string
                    seen.update(redacted(v) for v in vals if isinstance(v, str))
                if not carriers:
                    ok = False                    # an arm that does not carry it
                after[arm] = sorted(seen) or None
            texts = {t for v in after.values() if v for t in v}
            if not ok or len(texts) != 1:
                fail["unequal_after_redaction"].append({"pick": pick, "leaf": leaf,
                                                        "after_redaction": after})
    for t in sorted(terms):
        if SHA.fullmatch(t) and t[:SHORT] not in terms:
            fail["prefix_missing"].append({"term": t, "prefix": t[:SHORT]})
    return fail


def value_json(v):
    if isinstance(v, Tok):
        if v is EMPTY_OBJECT:
            return {"empty": "object"}
        if v is EMPTY_LIST:
            return {"empty": "list"}
        return {v.text.replace(" ", "_"): True}
    return v


def reading_json(v):
    if isinstance(v, dict):
        return [value_json(x) for _k, x in sorted(v.items())]
    return value_json(v)


def checker_provenance():
    try:
        commit = git(REPO, "rev-parse", "HEAD").strip()
        dirty = git(REPO, "status", "--porcelain", "--untracked-files=all", "--", RESEARCH)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise Refused("cannot read the checker's commit in %s: %s" % (REPO, exc))
    return {"commit": commit, "tree_clean": dirty == ""}


def harness_matches(repo, commits):
    """Refuse unless the captures record one harness commit and this
    checkout's `docs/research/*.py` are that commit's, so the rule applied,
    OUTCOME_LEAVES included, is the one registered there (owner, #476 slice
    B, 2026-12-22). Run the check from a worktree at that commit."""
    if len(commits) != 1 or not isinstance(commits[0], str) or not commits[0]:
        raise Refused("the captures record harness commits %s; the check runs only when "
                      "they record one" % json.dumps(commits))
    sha = resolve(repo, commits[0], "the captures' harness commit")
    spec = RESEARCH + "/*.py"
    try:
        git(repo, "diff", "--quiet", sha, "--", spec)
        untracked = git(repo, "ls-files", "--others", "--exclude-standard", "--", spec)
    except subprocess.CalledProcessError:
        raise Refused("this checkout's %s differ from the harness commit %s; run the check "
                      "from a worktree at that commit" % (spec, sha[:7]))
    if untracked.strip():
        raise Refused("this checkout has untracked %s (%s); run the check from a clean "
                      "worktree at the harness commit" % (spec, untracked.split()[0]))
    return sha


def report_text(rep):
    return json.dumps(rep, indent=2, allow_nan=False) + "\n"


def write_report(path, rep):
    """Write the report whole or not at all, never over an existing file."""
    try:
        text = report_text(rep)
    except ValueError as exc:
        raise Refused("cannot serialize the report: %s" % exc)
    try:
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".redaction-report-")
    except OSError as exc:
        raise Refused("cannot write report %s: %s" % (path, exc))
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.link(tmp, str(path))
    except FileExistsError:
        raise Refused("report %s already exists; a report is never overwritten" % path)
    except OSError as exc:
        raise Refused("cannot write report %s: %s" % (path, exc))
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def captures(specs, leak_file, report_path):
    """The capture check. -> the report, written to `report_path`."""
    report_path = pathlib.Path(report_path)
    if report_path.exists():
        raise Refused("report %s already exists; a report is never overwritten" % report_path)
    terms, lever_stop = load_leak(leak_file)
    terms = set(terms)
    arms, rows, union = load_replicates(specs)
    harness = sorted({json.dumps(r["harness_commit"]) for r in rows})
    harness_matches(REPO, [json.loads(h) for h in harness])
    checker = checker_provenance()
    kept = kept_leaves(arms, rows, union)
    fail = judge(kept, terms, lever_stop, union)
    rep = {
        "result": "fail" if any(fail.values()) else "pass",
        "checker": checker,
        "capture_harness_commits": [json.loads(h) for h in harness],
        "rule": {"outcome_leaves": list(OUTCOME_LEAVES), "sha_pattern": SHA.pattern,
                 "short_form": SHORT, "placeholder": PLACEHOLDER},
        "leak_file": {"path": str(leak_file),
                      "sha256": hashlib.sha256(pathlib.Path(leak_file).read_bytes()).hexdigest()},
        "replicates": [{k: r[k] for k in ("arm", "pick", "capture", "replicate",
                                          "replicate_ids", "environment_sha256",
                                          "harness_commit")} for r in rows],
        "kept": [{"pick": p, "leaf": shown(k[0]),
                  "readings": {a: reading_json(v) for a, v in rd.items()}}
                 for p, k, rd, _c in kept],
        **fail,
    }
    write_report(report_path, rep)
    return rep


def render_captures(rep, report_path):
    lines = ["capture check: %s (report %s)" % (rep["result"].upper(), report_path),
             "checker %s%s, harness commit %s"
             % (rep["checker"]["commit"],
                "" if rep["checker"]["tree_clean"] else " (docs/research dirty)",
                ", ".join(rep["capture_harness_commits"]))]
    lines.append("%d replicates, %d arm-identifying leaves judged (counted per pick), "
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


def emit(summary):
    """Print a summary whose report is already written: a failure to render
    or print it must not turn a written pass or fail into exit 2."""
    try:
        sys.stdout.write(summary())
        sys.stdout.flush()
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except (OSError, UnicodeError, ValueError) as exc:
        sys.stderr.write("redaction_list_check: the report is written; printing the "
                         "summary failed: %s: %s\n" % (type(exc).__name__, exc))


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
            emit(lambda: json.dumps(rep, indent=2) + "\n" if a.json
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
