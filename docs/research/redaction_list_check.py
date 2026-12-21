#!/usr/bin/env python3
"""R1's redaction-list check (#476): does `r1-leak.json` carry each arm's derived values?

Usage:

    python3 docs/research/redaction_list_check.py pins --harness-commit <rev> \\
        --pin <plugin commit>:<version-dir> [--pin ...] \\
        [--leak-file docs/research/r1-leak.json] [--repo <repo>] [--json]

Exit status: 0 derived (and, with --leak-file, every value is in the list), 1 a
value is missing from the list, 2 refused: any failure to derive or check,
an unexpected error included.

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
check matches. The script never edits the leak file.

BOUND. This mode checks only the two derived values above. It does not compare
replicates' `environment.json` files (the capture check, #476's second slice),
and it does not search any run's work: that is `blind_eval.py`'s leak check.
`git archive` still reads what the source repo itself configures beyond
`core.autocrlf` and `core.eol`, its local config and `info/attributes`
included (`replicate.extract_plugin`).
"""
import argparse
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


def load_terms(path):
    try:
        obj = json.loads(pathlib.Path(path).read_text())
    except (OSError, ValueError) as exc:
        raise Refused("cannot read leak file %s: %s" % (path, exc))
    terms = obj.get("redaction") if isinstance(obj, dict) else None
    if not isinstance(terms, list) or not terms or \
            not all(isinstance(t, str) and t for t in terms):
        raise Refused("leak file %s: `redaction` must be a non-empty list of strings" % path)
    return set(terms)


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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = ap.add_subparsers(dest="mode", required=True)
    p = sub.add_parser("pins")
    p.add_argument("--harness-commit", required=True)
    p.add_argument("--pin", action="append", required=True, metavar="COMMIT:VERSION_DIR")
    p.add_argument("--leak-file")
    p.add_argument("--repo", default=str(REPO))
    p.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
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
