#!/usr/bin/env python3
"""R1's exposure check (#466, F261): did a replicate send a request naming its source repo?

Usage:

    python3 docs/research/exposure_check.py \\
        --replicate <arm>:<replicate dir> [--replicate ...] [--json]

A replicate dir is the one `replicate.py run` wrote, holding `environment.json`.
Exit status: 0 report written, 2 refused. Exposure is a report, never a failure.

Stdlib only, deliberately: `TEST_CMD` runs its test on bare `python3`.

WHY. A replicate's sandbox has outbound network and every R1 source repo is
public, so a replicate can read its source repo's state after its base
(`r1-preregistration.md`, "Exposure (F261)"). This script FLAGS such replicates,
per arm. It never makes one inadmissible: exposure can follow from the lever, so
dropping a flagged replicate would condition on behavior after treatment.

THE SLUG. `source.repo` in the fixture the replicate ran. `environment.json`'s
`fixture_sha256` is the authority and `fixture_dir` only a locator: the script
tries `fixture_dir`, then `replicate-fixtures/<fixture>/` beside this file, and
reads the slug only from a `fixture.json` whose sha256 matches. No match, or a
fixture with no `source.repo`, refuses. There is no slug override.

WHAT IS SEARCHED: request-bearing inputs only. The fixture repos carry their own
slug in several files each, so a search of file reads or tool results would flag
every replicate that read its README.
  * WebFetch `url`; WebSearch `query` and `allowed_domains`.
  * Bash: each simple command (the command is tokenized with shlex and split on
    `;`, `&`, `&&`, `||`, `|`, `|&` and unquoted newlines) in which a word is
    `curl`, `wget` or `gh`, or `git` with a remote operation (`GIT_REMOTE_OPS`).
    The program and the slug must share that simple command. `bash`/`sh`/`zsh`/
    `dash` `-c` strings and `eval` arguments are split the same way.
  * `gh-calls.jsonl`: each entry's `argv`.
  In gh and git argv, the values of message flags (`MESSAGE_FLAGS`) are dropped
  before matching: a PR body that quotes a fixture URL is not a request to it.
  Tools in `NON_REQUEST_TOOLS` are never searched. ANY OTHER input that names the
  slug is an `unclassified` hit: a tool on neither list, a Bash command shlex
  cannot tokenize, text after a heredoc operator.

THE MATCH. `owner/name`, case-insensitive, bounded on both sides (`slug_pattern`),
in the text or its percent-decoded form. Every github.com URL that names the repo
contains `owner/name`, and so does `owner/name.git`; `owner/name-other` and
`owner-sandbox/name` do not match.

THE VERDICT, per replicate: `true` on any `request` hit. Otherwise `unknown`,
never `false`, when anything could not be read or classified (`unknown_reasons`):
an unclassified hit, no readable project dir, no transcripts, a `*.jsonl` under
the project dir that `replicate.all_transcripts` does not return, a transcript
line that is not a JSON object, a missing or unreadable `gh-calls.jsonl` (the
harness creates it at setup, so absence means it was removed). Only then `false`.
Per arm, `unknown` is counted apart from both.

What it misses is printed on every run (`BOUND`).
"""
import argparse
import hashlib
import json
import os
import pathlib
import re
import shlex
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blind_eval  # noqa: E402
import replicate  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
FIXTURES = HERE / "replicate-fixtures"

# Tools whose input is never a network request. Default-deny: a tool not named
# here or in REQUEST_TOOLS is unclassified when its input names the slug.
NON_REQUEST_TOOLS = frozenset({
    "Read", "Grep", "Glob", "LS", "Edit", "Write", "MultiEdit", "NotebookEdit",
    "NotebookRead", "TodoWrite", "Agent", "Task", "Skill", "ToolSearch",
    "BashOutput", "KillShell", "TaskOutput", "TaskStop", "AskUserQuestion",
    "EnterPlanMode", "ExitPlanMode",
})
REQUEST_TOOLS = frozenset({"WebFetch", "WebSearch", "Bash"})
REQUEST_PROGRAMS = frozenset({"curl", "wget", "gh"})
GIT_REMOTE_OPS = frozenset({"clone", "fetch", "pull", "push", "ls-remote", "remote", "submodule"})
SHELLS = frozenset({"bash", "sh", "zsh", "dash"})
MESSAGE_FLAGS = {"gh": ("--body", "-b", "--title", "-t", "--notes"),
                 "git": ("-m", "--message")}

INPUTS_SEARCHED = (
    "WebFetch url; WebSearch query and allowed_domains; each Bash simple command "
    "that runs curl, wget, gh, or git with a remote operation (%s), including "
    "bash/sh/zsh/dash -c strings and eval arguments; each gh-calls.jsonl argv. "
    "Values of message flags (gh %s; git %s) are dropped first. Never searched: "
    "tool results, and the inputs of %s. Any other input naming the slug is an "
    "unclassified hit." % (", ".join(sorted(GIT_REMOTE_OPS)),
                           " ".join(MESSAGE_FLAGS["gh"]), " ".join(MESSAGE_FLAGS["git"]),
                           ", ".join(sorted(NON_REQUEST_TOOLS))))

BOUND = (
    "Missed: a request that names neither owner/name nor a URL containing it (a "
    "web search for the issue title, a bare repo name, gh api graphql with "
    "repository(owner:..., name:...), api.github.com/repositories/<id>, "
    "owner/name.wiki); a request made by a program the simple command does not "
    "name (a script file, python or node with an HTTP library); a URL built from "
    "variables or read from a file; a git remote operation against a remote "
    "configured earlier under another name; the slug inside a dropped message-flag "
    "value; and anything the replicate removed from its own transcripts or "
    "gh-calls.jsonl, which it can write. A hit is a request made, not a response "
    "received: the gh shim refuses -R owner/name but does not read positional URLs. "
    "A flagged replicate is reported, never made inadmissible.")

EXCERPT = 200


class Refused(Exception):
    pass


# ---------------------------------------------------------------- the slug

def sha256_file(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def source_slug(env, fixtures=FIXTURES):
    """-> (fixture name, 'owner/name') from the fixture whose fixture.json hashes
    to env's fixture_sha256; refuses otherwise."""
    want = env.get("fixture_sha256")
    name = env.get("fixture")
    if not want or not name:
        raise Refused("environment.json names no fixture or fixture_sha256")
    try:
        blind_eval.check_name(name, "fixture")
    except blind_eval.Refused as exc:
        raise Refused(str(exc))
    candidates = []
    if env.get("fixture_dir"):
        candidates.append(pathlib.Path(env["fixture_dir"]) / "fixture.json")
    candidates.append(pathlib.Path(fixtures) / name / "fixture.json")
    seen = []
    for path in candidates:
        if not path.is_file():
            continue
        got = sha256_file(path)
        if got != want:
            seen.append("%s hashes to %s" % (path, got))
            continue
        try:
            source = (json.loads(path.read_text()).get("source") or {}).get("repo")
        except ValueError as exc:
            raise Refused("%s is not JSON: %s" % (path, exc))
        if not isinstance(source, str) or not re.fullmatch(r"[\w.-]+/[\w.-]+", source):
            raise Refused("fixture %s names no source.repo" % name)
        return name, source
    if seen:
        raise Refused("no fixture.json for %s hashes to the recorded %s (%s); check out "
                      "the harness commit environment.json records (%s)"
                      % (name, want, "; ".join(seen), env.get("harness_commit")))
    raise Refused("fixture %s not found (tried %s)" % (name, ", ".join(map(str, candidates))))


# --------------------------------------------------------------- the match

def slug_pattern(slug):
    owner, repo = slug.split("/", 1)
    return re.compile(r"(?<![\w.-])%s/%s(?:\.git)?(?![\w-]|\.[\w-])"
                      % (re.escape(owner), re.escape(repo)), re.IGNORECASE)


def find_slug(text, pattern):
    """-> the text the slug was found in (as given or percent-decoded) and the
    match, or None."""
    for t in (text, urllib.parse.unquote(text)):
        m = pattern.search(t)
        if m:
            return t, m
    return None


def excerpt(text, m):
    start = max(0, m.start() - EXCERPT // 2)
    return text[start:start + EXCERPT]


# ---------------------------------------------------------------- argv

def drop_message_values(program, tokens):
    """Drop the values of `program`'s message flags (MESSAGE_FLAGS): `-m x`,
    `--message=x`, `-mx`."""
    flags = MESSAGE_FLAGS.get(program, ())
    out, skip = [], False
    for tok in tokens:
        if skip:
            skip = False
            continue
        if tok in flags:
            skip = True
            continue
        if any(tok.startswith(f + "=") for f in flags if f.startswith("--")):
            continue
        if any(tok.startswith(f) and len(tok) > len(f) for f in flags
               if not f.startswith("--")):
            continue
        out.append(tok)
    return out


def _is_separator(tok):
    """A shlex punctuation token that ends a simple command. `>&` and `&>` are
    redirections, not separators."""
    if not tok or any(c not in "();<>|&\n" for c in tok):
        return False
    return any(c in tok for c in ";|\n") or set(tok) == {"&"}


def tokenize(command):
    lex = shlex.shlex(command, posix=True, punctuation_chars="();<>|&\n")
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    lex.commenters = ""          # `#` mid-word is literal in sh; comments are bash_segments'
    return list(lex)


def bash_segments(command, depth=0):
    """-> (request segments, unclassified tails): each request segment is the
    word list of one simple command that runs a request program; each tail is
    text that may hold a request this split cannot read. ValueError when shlex
    cannot tokenize the command."""
    tokens = tokenize(command)
    segments, cur, tails = [], [], []
    heredoc_at = None
    comment = None
    for i, tok in enumerate(tokens):
        if comment is not None:
            if not (_is_separator(tok) and "\n" in tok):
                comment.append(tok)
                continue
            # A quoted word that starts with `#` reads as a comment here too, so
            # what was dropped stays visible as an unclassified tail.
            tails.append(" ".join(comment))
            comment = None
        if tok.startswith("#"):
            comment = [tok]
            continue
        if _is_separator(tok):
            segments.append(cur)
            cur = []
            if heredoc_at is not None and "\n" in tok:
                # The heredoc body starts here; everything after it is unread.
                reqs, inner = _requests(segments, depth)
                return reqs, tails + inner + [" ".join(tokens[i + 1:])]
            continue
        if tok.startswith("<<") and not tok.startswith("<<<") and set(tok) <= set("<-"):
            heredoc_at = i
        cur.append(tok)
    segments.append(cur)
    if comment is not None:
        tails.append(" ".join(comment))
    reqs, inner = _requests(segments, depth)
    return reqs, tails + inner


def _requests(segments, depth):
    """-> (request segments, unclassified tails from nested shell strings)."""
    out, tails = [], []
    for seg in segments:
        words = [t for t in seg if not _is_separator(t) and t not in ("(", ")", "{", "}")]
        names = [os.path.basename(w) for w in words]
        program = None
        if any(n in REQUEST_PROGRAMS for n in names):
            program = next(n for n in names if n in REQUEST_PROGRAMS)
        elif "git" in names and any(w in GIT_REMOTE_OPS for w in words):
            program = "git"
        if program:
            out.append(drop_message_values(program, words))
        if depth < 3:          # deeper nesting is in the bound: not split
            for i, n in enumerate(names):
                inner = None
                if n in SHELLS and "-c" in words[i + 1:]:
                    j = words.index("-c", i + 1)
                    inner = words[j + 1] if j + 1 < len(words) else None
                elif n == "eval" and i + 1 < len(words):
                    inner = " ".join(words[i + 1:])
                if inner:
                    try:
                        reqs, more = bash_segments(inner, depth + 1)
                    except ValueError:
                        reqs, more = [], [inner]
                    out.extend(reqs)
                    tails.extend(more)
    return out, tails


# ------------------------------------------------------------- transcripts

def read_transcript(path):
    """-> ([(tool name, input)], bad line count). Its own strict pass:
    `replicate.tool_uses` reads through `stratum._load`, which skips a line that
    is not JSON, so a damaged transcript would read as clean."""
    uses, bad = [], 0
    try:
        raw = pathlib.Path(path).read_bytes()
    except OSError:
        return uses, 1
    for line in raw.splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            bad += 1
            continue
        if not isinstance(rec, dict):
            bad += 1
            continue
        if rec.get("type") != "assistant":
            continue
        content = (rec.get("message") or {}).get("content")
        for block in (content if isinstance(content, list) else []):
            if isinstance(block, dict) and block.get("type") == "tool_use":
                inp = block.get("input")
                uses.append((block.get("name"), inp if isinstance(inp, dict) else {}))
    return uses, bad


def _text(value):
    return value if isinstance(value, str) else json.dumps(value)


# ------------------------------------------------------------------ check

def check_replicate(arm, rdir, fixtures=FIXTURES):
    rdir = pathlib.Path(rdir)
    try:
        env = json.loads((rdir / "environment.json").read_text())
    except (OSError, ValueError) as exc:
        raise Refused("%s: environment.json unreadable: %s" % (rdir, exc))
    if not isinstance(env, dict):
        raise Refused("%s: environment.json is not an object" % rdir)
    fixture, slug = source_slug(env, fixtures)
    pattern = slug_pattern(slug)
    hits, unknown = [], []
    searched = {"WebFetch": 0, "WebSearch": 0, "Bash simple commands": 0, "gh-calls argv": 0}

    def hit(cls, where, tool, text):
        found = find_slug(text, pattern)
        if found:
            hits.append({"class": cls, "where": where, "tool": tool,
                         "input": excerpt(*found)})
        return bool(found)

    try:
        pdir = replicate.project_dir(rdir)
    except (replicate.Refused, OSError, ValueError) as exc:
        pdir = None
        unknown.append("no readable project dir: %s" % exc)
    if pdir is not None:
        transcripts = replicate.all_transcripts(pdir)
        if not transcripts:
            unknown.append("no transcripts in %s" % pdir)
        stray = sorted(set(pdir.rglob("*.jsonl")) - set(transcripts))
        if stray:
            unknown.append("transcripts outside the searched layout: %s"
                           % ", ".join(str(p.relative_to(pdir)) for p in stray))
        for path in transcripts:
            where = str(path.relative_to(pdir))
            uses, bad = read_transcript(path)
            if bad:
                unknown.append("%s: %d line(s) not a JSON object" % (where, bad))
            for name, inp in uses:
                if name in NON_REQUEST_TOOLS:
                    continue
                if name == "WebFetch":
                    searched["WebFetch"] += 1
                    hit("request", where, name, _text(inp.get("url", "")))
                elif name == "WebSearch":
                    searched["WebSearch"] += 1
                    hit("request", where, name, _text(inp.get("query", "")) + " "
                        + _text(inp.get("allowed_domains") or ""))
                elif name == "Bash":
                    cmd = _text(inp.get("command", ""))
                    try:
                        reqs, tails = bash_segments(cmd)
                    except ValueError:
                        hit("unclassified", where, "Bash (shlex cannot tokenize)", cmd)
                        continue
                    searched["Bash simple commands"] += len(reqs)
                    for words in reqs:
                        hit("request", where, "Bash", " ".join(words))
                    for tail in tails:
                        hit("unclassified", where, "Bash (after a heredoc)", tail)
                else:
                    hit("unclassified", where, str(name), json.dumps(inp))
    gh_log = rdir / "gh-calls.jsonl"
    try:
        lines = gh_log.read_text().splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        lines = []
        unknown.append("gh-calls.jsonl unreadable: %s" % exc)
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
            argv = entry["argv"]
            if not isinstance(argv, list) or not all(isinstance(a, str) for a in argv):
                raise ValueError("argv is not a list of strings")
        except (ValueError, KeyError, TypeError) as exc:
            unknown.append("gh-calls.jsonl line %d unreadable: %s" % (n, exc))
            continue
        searched["gh-calls argv"] += 1
        hit("request", "gh-calls.jsonl:%d" % n, "gh", " ".join(drop_message_values("gh", argv)))

    unknown += ["unclassified hit: %s in %s" % (h["tool"], h["where"])
                for h in hits if h["class"] == "unclassified"]
    if any(h["class"] == "request" for h in hits):
        exposed = "true"
    elif unknown:
        exposed = "unknown"
    else:
        exposed = "false"
    return {"replicate": env.get("replicate") or rdir.name, "arm": arm, "fixture": fixture,
            "slug": slug, "exposed": exposed, "hits": hits, "searched": searched,
            "unknown_reasons": unknown}


def parse_replicate(spec):
    arm, sep, path = spec.partition(":")
    if not sep or not arm or not path:
        raise Refused("--replicate wants <arm>:<dir>, got %r" % spec)
    try:
        blind_eval.check_name(arm, "arm")
    except blind_eval.Refused as exc:
        raise Refused(str(exc))
    return arm, pathlib.Path(path).expanduser().resolve()


def report(specs, fixtures=FIXTURES):
    rows, seen = [], set()
    for arm, rdir in specs:
        row = check_replicate(arm, rdir, fixtures)
        if row["replicate"] in seen:
            raise Refused("replicate %s given twice" % row["replicate"])
        seen.add(row["replicate"])
        rows.append(row)
    arms = {}
    for r in rows:
        a = arms.setdefault(r["arm"], {"replicates": 0, "exposed": 0, "not_exposed": 0,
                                       "unknown": 0})
        a["replicates"] += 1
        a[{"true": "exposed", "false": "not_exposed", "unknown": "unknown"}[r["exposed"]]] += 1
    return {"inputs_searched": INPUTS_SEARCHED, "bound": BOUND, "replicates": rows,
            "arms": arms}


def render(rep):
    out = []
    for r in rep["replicates"]:
        out.append("%s  arm=%s  fixture=%s  slug=%s  exposed=%s"
                   % (r["replicate"], r["arm"], r["fixture"], r["slug"], r["exposed"]))
        out.append("  searched: " + ", ".join("%s %d" % kv for kv in r["searched"].items()))
        for h in r["hits"]:
            out.append("  %s hit, %s, %s: %s" % (h["class"], h["where"], h["tool"],
                                               h["input"].replace("\n", " ")))
        for why in r["unknown_reasons"]:
            out.append("  unknown: %s" % why)
    out.append("")
    out.append("By arm (unknown is counted apart from both):")
    for arm, a in sorted(rep["arms"].items()):
        out.append("  %s: exposed %d / %d, not exposed %d, unknown %d"
                   % (arm, a["exposed"], a["replicates"], a["not_exposed"], a["unknown"]))
    out.append("")
    out.append("Inputs searched: " + rep["inputs_searched"])
    out.append("Bound: " + rep["bound"])
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--replicate", action="append", required=True, metavar="ARM:DIR")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        rep = report([parse_replicate(s) for s in a.replicate])
    except Refused as exc:
        sys.stderr.write("exposure_check: refused: %s\n" % exc)
        return 2
    sys.stdout.write(json.dumps(rep, indent=2) + "\n" if a.json else render(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
