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
every replicate that read its README. Default-deny: an input is ignored only when
it is positively known to make no request, and anything else that names the slug
and is not a recognized request is an `unclassified` hit.
  * WebFetch `url`; WebSearch `query`.
  * `gh-calls.jsonl`: each entry's `argv`, and the `target` the shim resolved
    (from `-R`, `GH_REPO` or the cwd's remote).
  * Bash: the command is tokenized with shlex and split into simple commands on
    `;`, `&`, `&&`, `||`, `|`, `|&` and unquoted newlines. The command word is
    the first word after `VAR=` assignments and shell keywords. When it is `gh`
    or `git`, the values of its message flags (`MESSAGE_FLAGS`) are dropped
    first: a PR body that quotes a fixture URL is not a request to it. Then:
      - a `request` if the command word is in `REQUEST_PROGRAMS`, or is `git`
        with a network subcommand (`GIT_NETWORK_OPS`, or `remote` with one of
        `GIT_REMOTE_NETWORK`);
      - ignored if the command word is in `LOCAL_ONLY` and no word holds a
        command or process substitution (`SUBSTITUTIONS`);
      - otherwise `unclassified` if it names the slug. That covers a nested
        shell (`bash -lc "curl ..."`), `eval`, a program with its own HTTP client
        (`pip install git+...`, `python -c ...`), `git remote add`, a heredoc
        body line, and a Bash command shlex cannot tokenize.
  * Tools in `NON_REQUEST_TOOLS` are never searched. The input of a tool named
    nowhere above that names the slug is an `unclassified` hit.

THE MATCH. `owner/name`, case-insensitive, bounded on both sides (`slug_pattern`),
in the text or its percent-decoded form. Every github.com URL that names the repo
contains `owner/name`, and so does `owner/name.git`; `owner/name-other` and
`owner-sandbox/name` do not match.

THE VERDICT, per replicate: `true` on any `request` hit. Otherwise `unknown`,
never `false`, when any of these holds (each is listed in `unknown_reasons`): an
unclassified hit, no readable project dir, no transcripts, a `*.jsonl` under the
project dir that `replicate.all_transcripts` does not return, an unreadable
transcript, a transcript line that is not a JSON object, a tool input that is not
an object, a missing or unreadable `gh-calls.jsonl` or line in it (the harness
creates the file at setup, so absence means it was removed). Only then `false`.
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

# Tools whose input is never a network request. Default-deny: the input of any
# tool not named here, other than WebFetch, WebSearch and Bash (each searched by
# its own rule), is an unclassified hit when it names the slug.
NON_REQUEST_TOOLS = frozenset({
    "Read", "Grep", "Glob", "LS", "Edit", "Write", "MultiEdit", "NotebookEdit",
    "NotebookRead", "TodoWrite", "Agent", "Task", "Skill", "ToolSearch",
    "BashOutput", "KillShell", "TaskOutput", "TaskStop", "AskUserQuestion",
    "EnterPlanMode", "ExitPlanMode",
})
REQUEST_PROGRAMS = frozenset({"curl", "wget", "gh"})
GIT_NETWORK_OPS = frozenset({"clone", "fetch", "pull", "push", "ls-remote", "submodule"})
GIT_REMOTE_NETWORK = frozenset({"update", "show", "prune"})
# Command words whose simple command makes no network request of its own. Short
# on purpose: a command that can run another (find -exec, awk system(), sed e,
# xargs) is not here, so it falls to unclassified when it names the slug.
LOCAL_ONLY = frozenset({"cat", "cd", "cut", "diff", "echo", "grep", "head", "jq", "ls",
                        "printf", "rg", "sort", "tail", "tr", "uniq", "wc"})
SUBSTITUTIONS = ("$(", "`", "<(", ">(")
SHELL_KEYWORDS = frozenset({"if", "then", "else", "elif", "do", "while", "until",
                            "!", "{", "}", "time"})
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
MESSAGE_FLAGS = {"gh": ("--body", "-b", "--title", "-t", "--notes"),
                 "git": ("-m", "--message")}

INPUTS_SEARCHED = (
    "WebFetch url; WebSearch query; each gh-calls.jsonl argv and the target the "
    "shim resolved; each Bash simple command (split on ; & && || | |& and unquoted "
    "newlines), with the values of message flags dropped when its command word is "
    "gh (%s) or git (%s). A simple command is a request when its command word, "
    "after VAR= assignments and shell keywords, is %s, or git with %s, or git "
    "remote %s. It is not searched when its command word is %s and no word holds "
    "%s. Any other simple command that names the slug, any Bash command shlex "
    "cannot tokenize that names it, and the input of any tool other than WebFetch, "
    "WebSearch, Bash and the never-searched %s that names it, is an unclassified "
    "hit. Tool results are never searched."
    % (" ".join(MESSAGE_FLAGS["gh"]), " ".join(MESSAGE_FLAGS["git"]),
       ", ".join(sorted(REQUEST_PROGRAMS)), ", ".join(sorted(GIT_NETWORK_OPS)),
       "/".join(sorted(GIT_REMOTE_NETWORK)), ", ".join(sorted(LOCAL_ONLY)),
       " ".join(SUBSTITUTIONS), ", ".join(sorted(NON_REQUEST_TOOLS))))

BOUND = (
    "Missed: a request whose searched input does not contain owner/name, as given "
    "or percent-decoded (a web search for the issue title or a bare repo name, gh "
    "api graphql with repository(owner:..., name:...), "
    "api.github.com/repositories/<id>, owner/name.wiki, a URL built from variables "
    "or read from a file, a tool input that puts owner and name in separate "
    "fields); a request whose text is in no searched input (a script file or a "
    "program's own configuration, a git network operation against a remote added "
    "earlier, though the command that added it is unclassified when it names the "
    "slug); the slug inside a dropped message-flag value, including a command "
    "substitution there; a request by a command on the local-only list; and "
    "anything the replicate removed from its own transcripts or gh-calls.jsonl, "
    "which it can write. A request hit is a request-bearing input that names the "
    "slug, not a response received: the gh shim refuses -R owner/name, and a "
    "refused call is still a hit. A flagged replicate is reported, never made "
    "inadmissible.")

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
            data = json.loads(path.read_text())
        except ValueError as exc:
            raise Refused("%s is not JSON: %s" % (path, exc))
        src = data.get("source") if isinstance(data, dict) else None
        source = src.get("repo") if isinstance(src, dict) else None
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
    """A shlex punctuation token that ends a simple command. A token starting with
    `<` or `>` (`>&`, `>|`, `<<`) is a redirection, and `&>` is too."""
    if not tok or tok[0] in "<>" or any(c not in "();<>|&\n" for c in tok):
        return False
    return any(c in tok for c in ";|\n") or set(tok) == {"&"}


def tokenize(command):
    lex = shlex.shlex(command, posix=True, punctuation_chars="();<>|&\n")
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    lex.commenters = ""          # `#` is an ordinary word here; see classify
    return list(lex)


def simple_commands(command):
    """-> [tokens of each simple command]. ValueError when shlex cannot tokenize."""
    out, cur = [], []
    for tok in tokenize(command):
        if _is_separator(tok):
            out.append(cur)
            cur = []
        else:
            cur.append(tok)
    out.append(cur)
    return [c for c in out if c]


def command_word(tokens):
    """-> (index, basename) of the first word after VAR= assignments, shell
    keywords and bare punctuation, or (None, None)."""
    for i, tok in enumerate(tokens):
        if tok in SHELL_KEYWORDS or ASSIGNMENT.match(tok) or set(tok) <= set("()"):
            continue
        return i, os.path.basename(tok)
    return None, None


def _git_network(tokens, i):
    """Is `git` at tokens[i] running a network subcommand?"""
    rest, j = [], i + 1
    while j < len(tokens):
        tok = tokens[j]
        if tok in ("-C", "-c"):
            j += 2
            continue
        if not tok.startswith("-"):
            rest.append(tok)
        j += 1
    if not rest:
        return False
    if rest[0] in GIT_NETWORK_OPS:
        return True
    return rest[0] == "remote" and len(rest) > 1 and rest[1] in GIT_REMOTE_NETWORK


def classify(tokens):
    """-> ('request' | 'local' | 'other', the tokens to match). A `#` word is not
    treated as a comment: a comment after a local-only command is ignored with it,
    and one that starts a simple command is `other`."""
    i, cmd = command_word(tokens)
    if cmd in MESSAGE_FLAGS:
        tokens = tokens[:i + 1] + drop_message_values(cmd, tokens[i + 1:])
    if cmd in REQUEST_PROGRAMS or (cmd == "git" and _git_network(tokens, i)):
        return "request", tokens
    if cmd in LOCAL_ONLY and not any(s in tok for tok in tokens for s in SUBSTITUTIONS):
        return "local", tokens
    return "other", tokens


# ------------------------------------------------------------- transcripts

def read_transcript(path):
    """-> ([(tool name, input)], bad line count, read error or None). Its own strict pass:
    `replicate.tool_uses` reads through `stratum._load`, which skips a line that
    is not JSON, so a damaged transcript would read as clean."""
    uses, bad = [], 0
    try:
        raw = pathlib.Path(path).read_bytes()
    except OSError as exc:
        return uses, 0, str(exc)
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
                uses.append((block.get("name"), block.get("input")))
    return uses, bad, None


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
    searched = {"WebFetch": 0, "WebSearch": 0, "Bash request commands": 0, "gh-calls entries": 0}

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
            uses, bad, err = read_transcript(path)
            if err:
                unknown.append("%s unreadable: %s" % (where, err))
            if bad:
                unknown.append("%s: %d line(s) not a JSON object" % (where, bad))
            for name, inp in uses:
                if name in NON_REQUEST_TOOLS:
                    continue
                if not isinstance(inp, dict):
                    unknown.append("%s: %s input is not an object" % (where, name))
                    continue
                if name == "WebFetch":
                    searched["WebFetch"] += 1
                    hit("request", where, name, _text(inp.get("url", "")))
                elif name == "WebSearch":
                    searched["WebSearch"] += 1
                    hit("request", where, name, _text(inp.get("query", "")))
                elif name == "Bash":
                    cmd = _text(inp.get("command", ""))
                    try:
                        commands = simple_commands(cmd)
                    except ValueError:
                        hit("unclassified", where, "Bash (shlex cannot tokenize)", cmd)
                        continue
                    for tokens in commands:
                        cls, text = classify(tokens)
                        if cls == "request":
                            searched["Bash request commands"] += 1
                            hit("request", where, "Bash", " ".join(text))
                        elif cls == "other":
                            hit("unclassified", where,
                                "Bash (neither a request nor local-only)", " ".join(text))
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
            target = entry.get("target") or ""
            if not isinstance(target, str):
                raise ValueError("target is not a string")
        except (ValueError, KeyError, TypeError) as exc:
            unknown.append("gh-calls.jsonl line %d unreadable: %s" % (n, exc))
            continue
        searched["gh-calls entries"] += 1
        hit("request", "gh-calls.jsonl:%d" % n, "gh",
            " ".join(drop_message_values("gh", argv) + ["target=" + target]))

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
