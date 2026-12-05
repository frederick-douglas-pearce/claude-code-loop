# Unit `stop-record` — the stop record, `LEDGER_ROOT/stops.jsonl`

This file is the **`stop-record` unit** of the dev-loop engine, not a standalone document. Core
(`loop-engine.md`) lists it in its phase index and has you read it at step 0 when `STOP_RECORD` is
`on`; core's Ledger format → *Stop records* states how that binding is read. Read it in full, under
core's load protocol. What holds when it is not loaded is stated in core (*What holds without each
unit loaded*), never here.

**If you loaded this unit while `STOP_RECORD` is not `on`, write nothing it describes.**

### The stop record — `LEDGER_ROOT/stops.jsonl`

**Every time you stop for the human, append one stop record as the last action before the stop
message.** It is one line of JSON in `LEDGER_ROOT/stops.jsonl`: one file across runs, beside the run
directories rather than inside one, because the first stop of a new run (step 0.1's backlog
question) comes before any run directory exists. **It is not run state.** Step 0.1 finds runs as
`LEDGER_ROOT/<run>/` directories, and this file is never one. Create `LEDGER_ROOT` if it is absent.
Like the rest of the ledger it is gitignored and never committed.

**What it is for, and what it is not.** It tells a reader that is not a human, such as a replicate
harness or a headless driver, which stop this is, what replies it offers, and which one this engine
recommends. **It changes nothing about the stop.** It is never added to the stop message, so the
human sees what they saw before, and **nothing in this engine reads it: not Resume, not selection,
not any gate.** Live git/PR state and `queue.md` stay the source of truth.

**Writing it.**
- Only the orchestrator writes it. No spawned agent does.
- **Append one line, as the last action before the stop message.** Never rewrite the file with a
  full-file `Write`: earlier lines stay byte-identical. One record per stop.
- Where the stop journals a `- gate-error:` line, the order is that line, then the record, then the
  message.
- A stop made without this unit loaded writes no record. A reader treats that as unknown, which
  is the safe direction.

**Fields**, as one object:

| Field | Value |
|---|---|
| `v` | the JSON number `1`. It changes only when a field's meaning changes, never when a kind is added. |
| `kind` | one kind from the table below |
| `run` | the run slug, or `null` before a run exists |
| `issue` | the issue number the stop concerns, as a JSON integer without `#`, or `null` where it concerns none or more than one |
| `status` | that issue's `queue.md` Status as you leave it at this stop, or `null` |
| `options` | the kind's options from the table, as a list of `{"id": …, "reply": …}`. `reply` is the quoted text, verbatim, or `null` where the table describes the reply rather than quoting it (every `answer`, `redirect` and `change`) |
| `recommended` | one option `id` from that list, or the string `none` |
| `rounds` | `{"code-review": n, "ac-verify": n}`: this iteration's rounds so far, counted as the `- Budget:` line's `gate-rounds` slot counts them. Each count is a JSON integer, or `null` where you cannot establish it; both are `null` where no issue is in flight. |
| `at` | the time in ISO 8601, read from `date` in the appending command |

**The kinds: a closed set, defined here and nowhere else.** Each stop site in this engine and its
units names its kind as `(stop record: <kind>)`, with the kind in backticks.

| Kind | Where | Options (`id`: reply) | Recommended |
|---|---|---|---|
| `init-backlog` | step 0.1, no run exists | `run-bound`: "Run the bound `BACKLOG_SOURCE` and initialize the run."; `answer`: the source to run | `run-bound` only when the `BACKLOG_SOURCE` binding names exactly one milestone, label, or path; anything else, including when you cannot tell, `none` |
| `ledger-state` | the ledger or the tree cannot be read or repaired safely: sentinel or park-release ambiguity (step 0.1), an unrecognized Status or an orphan PR (step 0.3), Resume's stops, interrupted-pass recovery, the `plan-gate-inferred` quoting stop | `answer`: the human's instruction | `none` |
| `run-state` | a complete or parked run (step 0.1) and the resting states (step 1) | `answer`: act outside the loop, then invoke again | `none` |
| `roster-drift` | step 1, an issue joined or left `BACKLOG_SOURCE` | `pull-in`: "pull in"; `leave-out`: "leave out"; `eject`: "eject"; `keep`: "keep" | `none` |
| `plan-gate` | step 5 | `approve`: "approve"; `redirect`: what to change | `approve` only when the posture alone owes the stop (`plan-gate: always`) and none of step 5's stop conditions holds; otherwise, or if you cannot tell, `none` |
| `hermetic-escalation` | step 6 | `answer` | `none` |
| `remote` | a failed push (step 7), or a head check that reports commits on either side (steps 9 and 11, Gates → currency); a head check that errors journals a `- gate-error:` line and is `gate-error` | `answer` | `none` |
| `design-question` | step 8, a BLOCKING finding that raises a design question, at any round. Its scope ruling is this stop's content, not a stop of its own. | `apply-ruling`: "apply the ruling's fix set"; `redirect`: your ruling | `apply-ruling` only when a ruling with a minimal fix set is attached; otherwise `none` |
| `review-cap` | step 8, a dirty round 2, a contested finding, or a finding the editorial sweep cannot take | `answer`: narrow, split, defer, or direct another round | `none` |
| `round-ceiling` | Gates, the round ceiling: a round that would take this iteration past six across code review and acceptance, or a total you cannot count. The record's `rounds` is the split the stop message states, and each count is `null` where the total is unknown. | `answer`: revert, split, narrow, ship the clean part, abandon, or direct another round | `none` |
| `acceptance-escalation` | step 10, including a source-changing fix, a dirty round 2, and the in-tree rung | `answer` | `none` |
| `rearm-escalation` | Gates → currency, a re-arm no step owns | `answer` | `none` |
| `merge-escalation` | step 11, any stop there that is neither a head check (`remote`) nor the routine merge gate | `merge`: "merge"; `hold`: "hold"; `answer` | `none` |
| `merge-gate` | step 11, the routine merge gate: the human merge gate on a row that is not `hold`, with no finding of any gate contested or unresolved and no stop this step marks `merge-escalation`. An always-escalate condition that only keeps the human merge gate (`feat:`/breaking, risky/irreversible, security surface) leaves it `merge-gate`. Anything else, or if you cannot tell, is `merge-escalation`. | `merge`: "merge"; `hold`: "hold"; `change`: the change you want | `merge` |
| `gate-error` | any stop that journals a `- gate-error:` line | `answer` | `none` |
| `load-failure` | a unit not loaded (core's preamble) | `answer` | `none` |
| `stuck` | Guardrails, a repeated error signature that is not a `- gate-error:` line (one that is, is `gate-error`) | `answer` | `none` |
| `budget-cap` | step 1, a cap breach that halts the driver | `answer` | `none` |
| `iteration-end` | step 12 | `re-invoke`: "/clear, then invoke again" | `none` |
| `unclassified` | a stop no other kind fits, including the Escalation rubric's stops that no step names | `answer` | `none` |

Where the table describes a reply rather than quoting it, the human types their own; the record's
`reply` for that option is `null`.

**Choosing the kind: default-deny toward the stop a reader must not answer.** **Where the stop's
site names a kind, that kind is the record's**, except that a routine kind named at a site is taken
only when no non-routine kind also fits. The rest of this paragraph decides a stop whose site names
none. Take a routine kind (`init-backlog`, `plan-gate`, `design-question`, `merge-gate`,
`iteration-end`) only when no other kind fits. Where the stop journals a `- gate-error:` line, the
kind is `gate-error`. Otherwise, where several kinds fit or you cannot tell which, take one that is
not routine, and where none fits, `unclassified`. So a merge gate with an unknown editorial count is
`merge-escalation`, a dirty round 2 that also raises a design question is `review-cap`, and a stop
the round ceiling makes (Gates) is `round-ceiling` whatever other kind also fits.

**Recommending: by the kind's rule, never by the message.** `recommended` is the table's rule for
the kind, applied as written. It never comes from how you worded the stop message, which varies from
run to run. Where the rule's condition does not hold, or you cannot tell whether it does, it is
`none`.

**Reading it: the rule for any reader, default-deny.** A reader may answer a stop only from a
readable record that is **the only line appended since the reader last read the file, and the file's
last line**. The reader last read it at its last reply, or at the invocation's start for its first
stop; a file that did not exist then counts as empty. Anything else is **unknown, and an unknown
stop is one the reader cannot answer**: no new record, more than one new line, a file that got
shorter, a line that does not parse, a `v` or `kind` this unit does not define, `unclassified`,
options whose `id`s differ from the kind's row, a `recommended` other than `none` or the one `id`
that row's rule can recommend, a `recommended` that is not one of the record's `options`, or an
`issue` or `status` that disagrees with that issue's row in `LEDGER_ROOT/<run>/queue.md`, including
a non-`null` `issue` or `status` with a `null` `run`, and a `queue.md` the reader cannot read. **If
a reader cannot tell, the stop is unknown.**

**A reader that answers sends the recommended option's `reply` verbatim, never its `id`.** A reader
that applies a round ceiling treats a `null` count on a record with a non-`null` `issue` as unknown.

*End of the `stop-record` unit.*
