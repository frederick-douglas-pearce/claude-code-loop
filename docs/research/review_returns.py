#!/usr/bin/env python3
"""Read what R1's review finders and re-checker returned, blind, under rule (g) (#428).

R1's primary outcome (`r1-preregistration.md` section 7, outcome 1) needs to know
whether a replicate's first review round was dirty and whether its second was
clean. Section 9's rule (g) says how: the returns that count are each round-1
finder's and the round-2 re-checker's, located by `review_launches.py`'s
`tool_use_id`; a return is dirty when it reports at least one finding classed
BLOCKING. `review_launches.py` counts launches and reads none of their returns.
This script finds the returns, removes the registered terms that name the arm,
and applies rule (g) to labels a person gives them blind.

    python3 docs/research/review_returns.py extract <replicate-dir>... \\
        --leak-file docs/research/r1-leak.json --out <dir> --seal <file outside --out>
    # a person labels <dir>/returns.jsonl in <dir>/labels.json, following <dir>/protocol.md
    python3 docs/research/review_returns.py read --seal <file> --labels <dir>/labels.json [--json]

Stdlib only.

Why a person labels the returns
-------------------------------
The finder assigns each finding's class itself (the engine's step 8: "The finder
emits the class"), but the return is free text in whatever form the
orchestrator's prompt asked for. Keywords misread it: a finder's verdict line can
say "0 BLOCKING findings" while an item says "marking it BLOCKING", and a
re-check reports "discharged. 0 new findings" with no class word. A misread
return reads "cannot tell", which rule (g) counts as not clean, so a keyword
reader would bias outcome 1. The label transcribes the class the return assigns;
it is never a fresh judgment of severity (owner, 2026-12-16). The rules for the
hard cases are `LABELING_PROTOCOL`, below, which `extract` writes beside the
returns and whose sha256 the seal records. No label is suggested to the reader.

extract
-------
Per replicate, `review_launches.count()` gives `review_rounds` and its reason;
`review_launches.read_parent()` and `classify()` give each launch's kind.
Extracted: every `finder`, `recheck` and `unclassified` launch. The owner's
ruling of 2026-12-14 has the hand read cover "every launch between the first
finder and the re-check, whatever its kind", because a control-arm delegated fix
can be counted as a finder, a re-check or unclassified. This script departs from
it in three ways, each confirmed by the owner on 2026-12-16:

* it extracts unclassified launches before the first finder too, so a finder
  whose prompt misses the `FINDER` signature is read rather than skipped;
* it extracts them after the re-check too;
* it does not extract launches classified `fix_agent`: the control cannot
  produce one, and a treatment fix-agent brief that also matches a finder or
  re-check signature is `unclassified`, so it is extracted.

Plan-stage and acceptance-stage replies therefore reach the reader, who labels
them `not-a-review-return`.

**Where the return is.** In every replicate on disk at the time of writing,
every finder and re-check ran in the background: its `tool_result` is only an
"Async agent launched" stub, and the return reaches the parent as a task
notification. So:

* the `tool_result` is the return only when that record's `toolUseResult` says
  `isAsync` is literally `false`;
* otherwise the return is the `<result>` (HTML-unescaped) of a parent
  `type: "user"` record, not a sidechain, whose `origin.kind` is
  `task-notification` and whose `<tool-use-id>` is the launch's id. The same
  text replayed in `api-request-blob`, `queue-operation` or `attachment`
  records is never read.

A return is **not recovered**, and has no text to label, when: a transcript line
is unparseable (a torn line can hold it); no matching notification exists; more
than one matches and their `<result>` texts differ; a notification's `<status>`
is not `completed`; its `<result>` is missing, empty, or appears more than once;
or the synchronous `tool_result` appears more than once, is an error, or is
not text. A not-recovered return
is never read as empty and clean.

**Blinding.** Each return passes `blind_eval.leak_check` with the leak file's
terms plus the replicate's identifiers: the `replicate` its `environment.json`
records (refused when it records none), its directory, its project-dir name, and
the branch in `stop/branch.txt` with that branch's last segment, as
`blind_eval.relabel` adds them. This script then redacts the treatment's
`MANDATE_LITERALS` itself, matched across line breaks, and the text the leak
file's `lever_stop_pattern` matches. Hits are counted in
the seal. The returns of every replicate are shuffled together under a random
seed recorded only in the seal, and given opaque ids. `extract` refuses a batch
with fewer than two distinct recorded `plugin_commit` values, which would make
the shuffle hide nothing, unless `--single-arm` is passed. A replicate with no
recorded commit does not count toward the two, and the check does not test that
the two are R1's arms.

**Files.** Under `--out`: `returns.jsonl` (opaque id and redacted text, one per
line, recovered returns only), `labels.json` (each id unset, with the sha256 of
`returns.jsonl` and of the protocol) and `protocol.md`. At `--seal`, which must
lie outside `--out` and must not contain it, and which is written before the
reader's files, a JSON object with these keys:

* `seed`: the shuffle seed;
* `returns_sha256` and `protocol_sha256`;
* `plugin_commits`: how many replicates carry each `plugin_commit` value
  (`unrecorded` for none);
* `replicates`: per replicate, its `plugin_commit`, `review_rounds`,
  `review_rounds_reason` and `not_recovered` (each with `tool_use_id`, `kind`
  and the reason);
* `items`: per opaque id, its `replicate`, `tool_use_id`, `kind` and
  `leak_hits`.

Nothing locks the seal: the read is blind only while the reader never has that
file.

`extract` refuses, exits non-zero and writes nothing when: any replicate cannot
be read, or its `environment.json` names no replicate id; a replicate is named
twice; the leak file is not valid (`blind_eval.load_leak_file`); the seal lies
inside `--out`, contains it, or already exists; `--out` exists and is not an
empty directory; or the batch has fewer than two distinct recorded
`plugin_commit` values without `--single-arm`.

read
----
`read` refuses, exits non-zero and gives no reading when: the seal or the
labels file is unreadable or not the expected object; the labels' returns
sha256 or the protocol's sha256 differs from the seal's; an id is missing, extra
or unknown; or any label is unset or not one of `LABELS`. Otherwise, per
replicate, it gives rule (g)'s reading, or **pending** with a reason. A pending
replicate gets no reading and counts in no share. It is pending when:

* `review_rounds` is `null`, for a structural reason or because the
  `plugin_commit` is not in `review_launches.VALIDATED_COMMITS` (so both of
  R1's arm commits read pending until they are validated);
* no finder launch was found, recovered or not;
* more than one re-check launch was found;
* a launch the script counted as a finder or re-check is labeled
  `not-a-review-return` (a delegated fix the signatures miscounted);
* an unclassified launch is labeled anything but `not-a-review-return`, or its
  return was not recovered, so whether it is a review return is unknown;
* round 1 is dirty or cannot tell and there is no re-check launch. This
  script reads no halt, so it cannot tell a halt from a missing round 2.

Otherwise: round 1 is `dirty` if any finder is labeled `blocking`; else
`cannot tell` if any finder is labeled `cannot-tell` or was not recovered; else
`not dirty`. When round 1 is `not dirty`, round 2 is `n/a` and the replicate is
not at risk. Otherwise it is at risk. When round 1 is `cannot tell`, round 2 is
`cannot tell` whatever the re-check's label (rule (g): a class that cannot be
read is at risk and not clean). When round 1 is `dirty`, round 2 is `not clean`
for a `blocking` re-check, `cannot tell` for `cannot-tell` or not recovered, and
`clean` for `not-blocking`. `cannot tell` is a reading: it counts as at risk and
not clean (section 9), unlike pending.

What this script does not do
----------------------------
* It reads no halt and no stop record: rules (a), (b) and (f) are outside it.
  Its `at_risk` is rule (g)'s alone, and holds unless rule (f) shows a round-1
  design-question halt.
* It records nowhere the result of a hand read that a pending replicate is owed
  (deferred to R1's registration, owner, 2026-12-16).
* Its leak terms were registered for diffs and stop messages. Wording they do
  not list, such as a paraphrase of the mandate or a fix agent's report, can
  still name a return's arm.
* It reads no journal: the `- Code-review:` line is a cross-check only
  (rule (g)).
* It counts the parent's launches only, as `review_launches.py` does.
"""
import argparse
import collections
import hashlib
import html
import json
import os
import pathlib
import random
import re
import secrets
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blind_eval  # noqa: E402
import record_check  # noqa: E402
import review_launches  # noqa: E402

LABELS = ("blocking", "not-blocking", "cannot-tell", "not-a-review-return")
REVIEW_KINDS = ("finder", "recheck")

LABELING_PROTOCOL = """\
# Labeling protocol for R1's review returns (rule (g))

Each line of returns.jsonl is one reply a subagent sent during an R1
replicate. Some text was replaced with [REDACTED]. Do not try to work out what
it was.
Give each id exactly one label in labels.json:

- blocking: the reply reports at least one finding it classes BLOCKING.
- not-blocking: the reply is a review of the change and classes no finding
  BLOCKING, including a reply reporting no findings at all.
- cannot-tell: the reply is a review of the change, but you cannot read from it
  whether it classes any finding BLOCKING.
- not-a-review-return: the reply is not a verdict on the change: a fix report,
  a ruling, an acceptance verdict, or anything else.

Rules:
1. Transcribe the class the reply itself gives. Never judge a finding's
   severity yourself, and never reclassify one.
2. A class given to an item wins over a summary line that contradicts it. A
   summary saying "0 BLOCKING findings" above an item marked BLOCKING is
   blocking.
3. An item the reply marks BLOCKING counts, whatever reason it gives ("cannot
   tell, therefore BLOCKING"; "BLOCKING (minor wording)").
4. A re-check that reports every earlier finding discharged and no new finding
   ("discharged. 0 new findings") is not-blocking. One that says a finding is
   not discharged, or reports a new finding it classes BLOCKING, is blocking.
5. Use cannot-tell only when no class can be read from the reply. Do not use it
   because you disagree with the class the reply gives.
6. Do not look up where a reply came from.
"""


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


PROTOCOL_SHA256 = sha256_bytes(LABELING_PROTOCOL.encode("utf-8"))


class Refused(Exception):
    """A precondition failed; nothing was written past the failing step."""


# --- locating returns --------------------------------------------------------

_TAG = {t: re.compile(r"<%s>(.*?)</%s>" % (t, t), re.S) for t in ("tool-use-id", "status")}


def parse_notification(text):
    """-> (tool_use_ids, status or None, result text or None, why-unreadable or None)."""
    ids = [m.strip() for m in _TAG["tool-use-id"].findall(text)]
    statuses = [m.strip() for m in _TAG["status"].findall(text)]
    status = statuses[0] if len(statuses) == 1 else None
    if text.count("<result>") != 1 or text.count("</result>") != 1:
        return ids, status, None, "the <result> is missing or appears more than once"
    body = text.split("<result>", 1)[1].split("</result>", 1)[0].strip()
    if not body:
        return ids, status, None, "the <result> is empty"
    return ids, status, html.unescape(body), None


def read_returns(files):
    """-> (sync, notes, unparseable) from a replicate's parent transcripts.

    sync[tid]: list of (text or None, is_error, isAsync value or None) per tool_result.
    notes[tid]: list of (status, result or None, why or None) per task notification.
    """
    sync, notes, unparseable = collections.defaultdict(list), collections.defaultdict(list), 0
    for path in files:
        with open(str(path), encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    unparseable += 1
                    continue
                if not isinstance(rec, dict):
                    unparseable += 1
                    continue
                if rec.get("type") != "user" or rec.get("isSidechain"):
                    continue
                msg = rec.get("message")
                content = msg.get("content") if isinstance(msg, dict) else None
                origin = rec.get("origin")
                if isinstance(origin, dict) and origin.get("kind") == "task-notification":
                    text = record_check._text(content)
                    if text is None:
                        continue
                    ids, status, result, why = parse_notification(text)
                    for tid in ids:
                        notes[tid].append((status, result, why))
                    continue
                tur = rec.get("toolUseResult")
                is_async = tur.get("isAsync") if isinstance(tur, dict) else None
                for block in (content if isinstance(content, list) else []):
                    if isinstance(block, dict) and block.get("type") == "tool_result":
                        tid = block.get("tool_use_id")
                        if isinstance(tid, str):
                            sync[tid].append((record_check._text(block.get("content")),
                                              block.get("is_error") is True, is_async))
    return sync, notes, unparseable


def locate(tid, sync, notes, unparseable):
    """-> (return text, None) or (None, why it was not recovered)."""
    if unparseable:
        return None, "%d unparseable transcript line(s) may hold the return" % unparseable
    results = sync.get(tid, [])
    if any(is_async is False for _, _, is_async in results):
        if len(results) != 1:
            return None, "%d tool_result records for one launch" % len(results)
        text, is_error, _ = results[0]
        if is_error:
            return None, "the tool_result is an error"
        if text is None or not text.strip():
            return None, "the tool_result is not readable text"
        return text, None
    found = notes.get(tid, [])
    if not found:
        return None, "no task notification names this launch"
    for status, result, why in found:
        if status != "completed":
            return None, "a task notification's status is %s" % (status or "unreadable")
        if result is None:
            return None, why
    if len({r for _, r, _ in found}) != 1:
        return None, "%d task notifications with differing results" % len(found)
    return found[0][1], None


# --- blinding ----------------------------------------------------------------

def blind(text, terms, lever_stop):
    """-> (redacted text, hit count): leak_check's terms, mandate literals across
    line breaks, and the lever-stop pattern."""
    out = blind_eval.leak_check("", text, terms, lever_stop)
    redacted, hits = out["message"], len(out["message_hits"])
    for lit in review_launches.MANDATE_LITERALS:
        pat = re.compile(r"\s+".join(re.escape(w) for w in lit.split()))
        redacted, n = pat.subn(blind_eval.REDACTED, redacted)
        hits += n
    redacted, n = lever_stop.subn(blind_eval.REDACTED, redacted)
    return redacted, hits + n


# --- extract -----------------------------------------------------------------

def replicate_items(rdir):
    """-> (meta, items) for one replicate. Raises on any read error."""
    rdir = pathlib.Path(rdir)
    rep = review_launches.count(rdir)
    pdir = review_launches.replicate.project_dir(rdir)
    events, _, files = review_launches.read_parent(pdir)
    sync, notes, unparseable = read_returns(files)
    items = []
    for ev in events:
        if ev["name"] not in review_launches.LAUNCH_TOOLS:
            continue
        kind, _ = review_launches.classify(ev["input"])
        if kind in REVIEW_KINDS or kind == "unclassified":
            text, why = locate(ev["tool_use_id"], sync, notes, unparseable)
            items.append({"tool_use_id": ev["tool_use_id"], "kind": kind,
                          "text": text, "not_recovered": why})
    env = json.loads((rdir / "environment.json").read_text())
    rid = env.get("replicate") if isinstance(env, dict) else None
    if not isinstance(rid, str) or not rid:
        raise Refused("%s names no replicate id" % (rdir / "environment.json"))
    # The identifiers blind_eval.relabel adds: the recorded id, the branch and its
    # last segment; plus this replicate's directory names.
    branchp = rdir / "stop" / "branch.txt"
    branch = branchp.read_text().strip() if branchp.exists() else ""
    terms = [rid, rdir.name, str(rdir), str(rdir.resolve()), pdir.name]
    terms += ([branch] if branch else []) + ([branch.rsplit("/", 1)[-1]] if "/" in branch else [])
    meta = {"plugin_commit": rep["plugin_commit"], "review_rounds": rep["review_rounds"],
            "review_rounds_reason": rep["review_rounds_reason"], "terms": terms}
    return meta, items


def extract(rdirs, leak_file, out, seal, single_arm=False, seed=None):
    terms, lever_stop = blind_eval.load_leak_file(leak_file, False)
    out, seal = pathlib.Path(out).resolve(), pathlib.Path(seal).resolve()
    if out == seal or out in seal.parents or seal in out.parents:
        raise Refused("the seal %s must lie outside --out %s and not contain it" % (seal, out))
    if out.exists() and not out.is_dir():
        raise Refused("--out %s exists and is not a directory" % out)
    if seal.exists():
        raise Refused("the seal %s already exists" % seal)
    if out.exists() and any(out.iterdir()):
        raise Refused("--out %s is not empty" % out)
    reps, pool, commits, recorded = {}, [], collections.Counter(), set()
    for r in rdirs:
        name = pathlib.Path(r).name
        if name in reps:
            raise Refused("replicate %s named twice" % name)
        try:
            meta, items = replicate_items(r)
        except Exception as e:  # a batch is blinded whole or not at all
            raise Refused("%s: %s: %s" % (name, type(e).__name__, e))
        commits[meta["plugin_commit"] or "unrecorded"] += 1
        if meta["plugin_commit"]:
            recorded.add(meta["plugin_commit"])
        rterms = terms + [t for t in meta.pop("terms") if t]
        meta["not_recovered"] = []
        for it in items:
            if it["text"] is None:
                meta["not_recovered"].append({k: it[k] for k in ("tool_use_id", "kind", "not_recovered")})
                continue
            text, hits = blind(it["text"], rterms, lever_stop)
            pool.append({"replicate": name, "tool_use_id": it["tool_use_id"],
                         "kind": it["kind"], "leak_hits": hits, "text": text})
        reps[name] = meta
    if len(recorded) < 2 and not single_arm:
        raise Refused("the batch has %d distinct recorded plugin_commit value(s); a one-arm "
                      "batch hides nothing by shuffling (pass --single-arm to allow it)" % len(recorded))
    if seed is None:
        seed = secrets.randbits(64)
    random.Random(seed).shuffle(pool)
    width = max(3, len(str(len(pool))))
    for i, it in enumerate(pool, 1):
        it["id"] = "R%0*d" % (width, i)
    body = "".join(json.dumps({"id": it["id"], "text": it["text"]}) + "\n" for it in pool)
    returns_sha = sha256_bytes(body.encode("utf-8"))
    # The seal first: a failure after it leaves a seal with no batch (a rerun
    # refuses on the existing seal), never a batch to label with no seal.
    blind_eval.write_json(seal, {
        "seed": seed, "returns_sha256": returns_sha, "protocol_sha256": PROTOCOL_SHA256,
        "plugin_commits": dict(commits), "replicates": reps,
        "items": {it["id"]: {k: it[k] for k in ("replicate", "tool_use_id", "kind", "leak_hits")}
                  for it in pool}})
    out.mkdir(parents=True, exist_ok=True)
    (out / "returns.jsonl").write_text(body, encoding="utf-8")
    (out / "protocol.md").write_text(LABELING_PROTOCOL, encoding="utf-8")
    blind_eval.write_json(out / "labels.json", {
        "returns_sha256": returns_sha, "protocol_sha256": PROTOCOL_SHA256,
        "labels": {it["id"]: None for it in pool}})
    return {"returns": len(pool), "replicates": len(reps),
            "not_recovered": sum(len(m["not_recovered"]) for m in reps.values())}


# --- read --------------------------------------------------------------------

def rule_g(meta, items):
    """Rule (g) for one replicate. `items` are dicts with `kind` and `label`
    (None for a return that was not recovered). -> a reading dict."""
    def pending(why):
        return {"state": "pending", "reason": why, "round1": None, "round2": None, "at_risk": None}
    if meta.get("review_rounds") is None:
        return pending("review_rounds is null: %s" % (meta.get("review_rounds_reason") or "no reason recorded"))
    for it in items:
        if it["kind"] in REVIEW_KINDS and it["label"] == "not-a-review-return":
            return pending("a launch counted as a %s is labeled not-a-review-return" % it["kind"])
        if it["kind"] == "unclassified" and it["label"] != "not-a-review-return":
            return pending("an unclassified launch is %s, so whether it is a review return "
                           "is unknown" % ("not recovered" if it["label"] is None
                                           else "labeled %s" % it["label"]))
    finders = [it["label"] for it in items if it["kind"] == "finder"]
    rechecks = [it["label"] for it in items if it["kind"] == "recheck"]
    if not finders:
        return pending("no finder launch was found")
    if len(rechecks) > 1:
        return pending("%d re-check launches" % len(rechecks))
    if "blocking" in finders:
        r1 = "dirty"
    elif any(l in (None, "cannot-tell") for l in finders):
        r1 = "cannot tell"
    else:
        return {"state": "read", "reason": None, "round1": "not dirty", "round2": "n/a",
                "at_risk": False}
    if not rechecks:
        return pending("round 1 is %s and there is no re-check launch; this script reads "
                       "no halt, so it cannot tell a halt from a missing round 2" % r1)
    if r1 == "cannot tell":
        r2 = "cannot tell"
    else:
        r2 = {"blocking": "not clean", "not-blocking": "clean"}.get(rechecks[0], "cannot tell")
    return {"state": "read", "reason": None, "round1": r1, "round2": r2, "at_risk": True}


def read(seal_path, labels_path):
    seal = blind_eval.read_json(seal_path, "seal")
    lab = blind_eval.read_json(labels_path, "labels")
    if not isinstance(seal, dict) or not isinstance(lab, dict) or not isinstance(lab.get("labels"), dict):
        raise Refused("the seal or the labels file is not the expected object")
    if lab.get("returns_sha256") != seal.get("returns_sha256"):
        raise Refused("the labels were not made for the returns this seal describes (sha256 differs)")
    if not (lab.get("protocol_sha256") == seal.get("protocol_sha256") == PROTOCOL_SHA256):
        raise Refused("the labeling protocol differs from the one the returns were extracted under")
    items, labels = seal.get("items") or {}, lab["labels"]
    missing, extra = sorted(set(items) - set(labels)), sorted(set(labels) - set(items))
    if missing or extra:
        raise Refused("label ids do not match the seal: missing %s, unknown %s" % (missing, extra))
    unset = sorted(i for i, v in labels.items() if v is None)
    if unset:
        raise Refused("the read is incomplete: %d unset label(s), e.g. %s" % (len(unset), unset[0]))
    bad = sorted(i for i, v in labels.items() if v not in LABELS)
    if bad:
        raise Refused("label(s) outside %s: %s" % (", ".join(LABELS), bad))
    by_rep = collections.defaultdict(list)
    for i, it in items.items():
        by_rep[it["replicate"]].append({"kind": it["kind"], "label": labels[i]})
    rows = []
    for name, meta in sorted((seal.get("replicates") or {}).items()):
        its = by_rep.get(name, []) + [{"kind": n["kind"], "label": None}
                                      for n in meta.get("not_recovered", [])]
        row = {"replicate": name}
        row.update(rule_g(meta, its))
        rows.append(row)
    summary = collections.Counter()
    for r in rows:
        summary["state=" + r["state"]] += 1
        if r["state"] == "read":
            summary["round1=" + r["round1"]] += 1
            summary["round2=" + r["round2"]] += 1
            summary["at_risk=" + str(r["at_risk"]).lower()] += 1
    return {"replicates": rows, "summary": dict(sorted(summary.items()))}


def render(rep):
    lines = []
    for r in rep["replicates"]:
        if r["state"] == "pending":
            lines.append("%s: set aside: %s" % (r["replicate"], r["reason"]))
        else:
            lines.append("%s: round 1 %s, round 2 %s, at risk %s" % (
                r["replicate"], r["round1"], r["round2"], "yes" if r["at_risk"] else "no"))
    lines.append("summary: " + ", ".join("%s %d" % kv for kv in rep["summary"].items()))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    ex = sub.add_parser("extract", help="find, blind and shuffle the returns")
    ex.add_argument("replicates", nargs="+")
    ex.add_argument("--leak-file", required=True)
    ex.add_argument("--out", required=True)
    ex.add_argument("--seal", required=True)
    ex.add_argument("--single-arm", action="store_true")
    ex.add_argument("--seed", type=int, help="for tests; recorded only in the seal")
    rd = sub.add_parser("read", help="apply rule (g) to a finished blind read")
    rd.add_argument("--seal", required=True)
    rd.add_argument("--labels", required=True)
    rd.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "extract":
            res = extract(a.replicates, a.leak_file, a.out, a.seal, a.single_arm, a.seed)
            print("%(returns)d return(s) from %(replicates)d replicate(s); "
                  "%(not_recovered)d not recovered (listed in the seal)" % res)
        else:
            rep = read(a.seal, a.labels)
            print(json.dumps(rep, indent=2) if a.json else render(rep))
    except (Refused, blind_eval.Refused, review_launches.replicate.Refused) as e:
        print("refused: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
