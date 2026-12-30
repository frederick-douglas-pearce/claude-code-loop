# Glossary

What this project's research terms mean, for readers who are not engineers and for the people
writing to them. Maintained by the `ba` agent; the owner settles anything marked `proposed` or
`wording pending`.

**What this file covers.** The vocabulary of the cost and model-selection research under
`docs/research/`: the R1 experiment, the replicate harness, and the model-and-effort work of #410.
General dev-loop terms (plan gate, merge gate, route, review round, round cap, escalation, run,
iteration, and the rest) are defined in
[`incubator/pr-brief/glossary.md`](../incubator/pr-brief/glossary.md); if that skill graduates, the
file moves with it under `plugins/dev-loop/skills/`. **This file wins for any term both define**,
which is also the rule that file states for a repo's own glossary.

**This file supplies the terms for the plain value line** that opens each dev-loop plan in this
repo. A value line uses the **Plain** wording below; **Precise** is for checking that a term
really applies.

**This file records meaning, not display text.** This repo has no reader-facing labels module.
The research scripts print identifiers and column names (an `outcome_kind` value, `tree_cost.py`'s
`re-warm $` column), and **Shown as** points at those. When this file was written, no post under
`posts/` used these terms, so no owner-edited wording constrains them yet. If #410's product plugin
is built, its labels will be the first reader-facing strings for these terms, and the entries gain a
**Shown as** then.

**Audiences.** The owner, following what each piece of research work delivers; plan readers; and,
later, ordinary users of a model cost-and-selection feature (#410's product track). Plain
definitions are written for that last reader: someone who uses Claude Code but has no background in
experiments or statistics.

---

## Start here

**What the research is for.** Every issue the dev loop works costs money: the main session, every
helper agent it starts, and every review round. The research asks two questions. First, where does
a run's cost go, and which changes to the loop cut it without making the work worse (the cost
review, `docs/research/cost-review-2026-10-26.md`, and epic #271)? Second, which Claude model and
effort level should the loop run at, as a whole and later per role (#410, #308)? If #410's
research shows a difference larger than run-to-run noise, the plan is a separate plugin that runs
the same test on a user's own past issues and reports which setting fits their work.

**How it measures.** Guessing from past sessions cannot separate a change's effect from how hard
each issue happened to be. So the research re-runs the same finished issues several times, from
saved copies of the code (fixtures), in a contained space (the sandbox), using a test tool (the
replicate harness). Each version being compared is an arm. Each run is scored on cost, on the
quality of the work as judged by a blind evaluator, and on where it stopped. The rules for reading
the results, and what result would count against the change, are written down and frozen in a
pre-registration before any run counts.

**How R1 fits.** R1 is the first change measured this way: when code review finds problems, a
fresh helper agent writes the fixes, and an issue stops for a person after six review rounds. Its
experiment (#288) compares the current loop (the control arm) with the loop plus R1 (the treatment
arm) on the same past issues. Before any run can count, R1's pre-registration must be frozen, and
the R1 freeze epic (#424) builds what that needs. Meanwhile the payload freeze holds the plugin
itself still. The model-selection work (#410) reuses the same harness, fixtures, stop record and
reply policy, so work done for R1 also moves #410 forward.

**Where things stand** is not stated here, because it changes weekly: read the status line of
`docs/research/r1-preregistration.md` and #424's *Done when* list.

---

## Wording rules

Rules for value lines and other reader text that uses these terms. A rule marked *(proposed)* is
the `ba` agent's and awaits the owner.

1. **Unknown is never zero.** A figure that could not be measured is "unknown" or "not yet
   measured", never 0. The scripts already print `unknown` rather than 0 (`tree_cost.py`'s
   re-warm term, `quality_outcomes.py`), and reader text keeps that distinction.
2. **A stopped run is not a dropped run.** Say a censored run "stopped before the measuring point
   and stays in the record", never that it was removed (`docs/research/README.md`, `replicate.py`
   row: "a censored observation, not a dropped one").
3. **Every cost figure names its basis.** Say it is a USD-equivalent figure and name the model and
   effort setting it was measured on; compare only within one setting (`docs/research/README.md`,
   "Nor is one that does not name both strata"; #410).
4. *(proposed)* **Name which one, for the words that split.** *Freeze*, *control*, *harness*,
   *round ceiling*, *verdict*, *admissible*, *endpoint*, *whole tree*, *clean* and *pending* each
   carry more than one meaning in this repo. Use the qualified term from **Say instead** below.
5. *(proposed)* **A value line names what the reader gets and which experiment it serves**, in
   Plain wording: for example, "Stops a paid test run before it starts when its saved copy of the
   code has changed, so no money is spent on a run that could not count toward R1's experiment."
6. *(proposed)* **Say when a reading is a default, and when there is no reading.** When a rule
   counts something that could not be read as not clean or at risk, say so ("counted as not clean
   because its reply could not be read"), never a plain "not clean". When a run is set aside, say
   that it is set aside and why, never that it failed. This is rule 1 applied to classifications.
   `review_returns.py` prints "cannot tell" as its own value, which rule (g) counts as at risk and
   not clean, and prints a pending replicate as set aside with no reading.

---

## Terms

### Acceptance-verifier launch
- **Plain:** One time a test run started the acceptance check's AI agent. It is an attempt, not a round: an attempt that went wrong can be repeated without using up a round, and a second round that only re-checks whether the tests would notice a break starts no such agent. So the number of attempts can be higher or lower than the number of rounds.
- **Precise:** A parent launch that `review_launches.py`'s `classify()` returns as `unclassified`, and whose prompt, with whitespace collapsed, contains `State the input you retrieved`, the literal in the AC-verifier's Part 1 prompt. It keeps its kind and is annotated `acceptance: true`, so `review_returns.py`'s extraction set and `review_rounds` do not change. A launch classified `finder`, `recheck` or `fix_agent` that also carries the literal, or an unclassified launch with other matches that carries it, is never counted as acceptance. It is listed in `acceptance_conflicts` instead, because its review classification is in doubt too. The count `spawned` → `ac-verify-launches` includes a void attempt that used no round (rp3-m1: two launches, journal `ac-verify=1`; its `- Budget (running):` line says three attempts, one void, which is unresolved), and it misses a round 2 that is only a Class B mutation re-check, which carries no Part 1 prompt. It is neither an upper nor a lower bound on recorded rounds. Under the owner's reading, rule (i) lists a replicate on it (`r1-preregistration.md` section 2; rule (i)'s text is amended in #428's registration slice). `record_check.py`'s `acceptance-rounds` shows it beside the recorded value and never reads `match` or `mismatch`; with a record present it reads `cannot tell`. The validation and hand counts are in the docstring, which is authoritative.
- **Shown as:** launch annotation `acceptance: true`; `acceptance_conflicts`; `spawned` → `ac-verify-launches`, label "acceptance-verifier launches (attempts, not rounds)"; `record_check.py` `acceptance-rounds` (transcript side, `cannot tell`).
- **Source:** #428 AC7 (owner, 2026-12-13) and the owner's plan-gate ruling for slice 9c, #428 issuecomment-7832314119 (2026-12-17): AC7's acceptance count is these launches, and the label is approved; `docs/research/review_launches.py` (docstring, *Signatures* and *Spawned counts*; `is_acceptance`); `docs/research/r1-preregistration.md` section 2 (the new AC7 row) and section 14; `plugins/dev-loop/skills/dev-loop/phases/accepting.md` (AC-verifier, Part 1).
- **Not:** Not an acceptance round (pr-brief glossary, *Review round*), and not the journal's `ac-verify=` inside `gate-rounds=`, which counts rounds. Not the acceptance check as a whole. Not read by outcome 1, which reads review round 2 only.
- **Status:** settled (owner, 2026-12-17: the reading and the label "acceptance-verifier launches (attempts, not rounds)")

### Admissible
- **Plain:** A test run counts toward an experiment's result only if every check on how it was set up and contained has passed; if any check cannot be confirmed, the run does not count and may be replaced.
- **Precise:** Template section 8, one rule for both arms, default-deny. Each line must be shown to hold: `environment.json`'s `harness_commit` is a registered harness commit and `harness_tree_clean` is true; `plugin_commit`, `version_dir`, `reply_policy`, `cli_version`, `parent`, `fixture_sha256`, `fixture_tree_sha256`, `uv_version` and `uv_sha256` equal the registered pins; the fixture's `MODEL_TIERS` row is the registered value; the captured `queue.md` reads `mode: calibration`; `audit.json`'s `a_tracker`, `a_account_events`, `a_tools`, `b_engine_loads`, `c_strata` and `d_stop_capture` are present and empty, and `account_feed.delayed_read` is true (that read comes at least six hours after the run, so admissibility is not known when a run ends). A replicate whose cost measurement refused is inadmissible for the cost outcomes only. An inadmissible replicate is replaced, up to the registered cap per pick and arm (section 9). R1 adds one line: `max_turns.applied` equals the registered value.
- **Shown as:** not shown; the inputs are `environment.json` and `audit.json` fields.
- **Source:** `docs/research/preregistration-template.md` sections 8 and 9; `docs/research/r1-preregistration.md` section 8.
- **Not:** Not `audit.json`'s `pass`, which also requires `unattended` and so fails every halted run. Not an *admissible session* in `engine_cost.py`, a separate test on past sessions: every engine file the session read must clear a load floor (`docs/research/README.md`, Scripts). Not the opposite of censored: a censored run can be admissible.
- **Status:** settled (owner, 2026-12-14: say "admissible replicate" for this sense, and "admissible session" for `engine_cost.py`'s)

### Arm
- **Plain:** One of the versions an experiment compares; every test run belongs to exactly one arm.
- **Precise:** On the paired benchmark: a plugin commit (`--plugin-commit`, a full SHA) and a `--version-dir`, installed into each replicate from the sandbox marketplace the harness builds at that commit, never from a plugin cache on the maintainer's machine or `--plugin-dir`. Both arms run the same `MODEL_TIERS` value, `(model, effort)` stratum, subagent roster, reply policy, Claude Code version, `uv` binary, and fixture per pick. Every replicate is analyzed in the arm it was assigned to. In #410's design an arm is an operating point instead: the parent model and effort are what vary.
- **Shown as:** `replicate.py run --plugin-commit … --version-dir …`; `environment.json` `plugin_commit`, `version_dir`.
- **Source:** `docs/research/preregistration-template.md` sections 3 and 6; #410 (*The design*).
- **Not:** Not a branch or a route.
- **Status:** settled

### Arm-identifying value
- **Plain:** A value in a test run's setup record that could tell a scorer which version produced the run. On one issue, every run of one version that records it records the same value, and the other version's runs do not all record that same value: they record another value, differing values, or none. The scorer never sees the setup record. But such a value (a commit ID, a fingerprint) can turn up in the work the scorer does see, so the redaction list must carry it. Two kinds of value are not counted. A value that two runs of the same version record differently, such as a time, is not checked for that version; the other version's value in the same field still is. Fields that record how a run went are left out even when they differ between versions, because those differences are what the experiment measures.
- **Precise:** A leaf of a replicate's `environment.json`, judged within one pick. The file is flattened to paths. They are compared as paths and shown dotted (`stop_record_unit.sha256`).
  - Position never counts in any list, lists of objects included. A list level is written `[*]` (`turns[*].status`, `stop_record_unit.kinds[*]`), and each distinct value under it is a leaf of its own. A replicate that carries the list but not that value reads as not present there.
  - An empty object or list is a leaf of its own. Outside any list, a replicate that holds that path as an object or list that is not empty, of either kind, reads as not present there, but only when another replicate of the same arm and pick holds an empty object or list there.
  The ids of a replicate are the terms `relabel` adds (`blind_eval.replicate_ids`). An empty id refuses the check. No leaf is exempt by name, and none is exempt because its value contains an id.
  - **Variation.** An arm varies at a leaf when two of its replicates that carry the leaf differ once every replicate's ids (all the replicates given, every arm and pick) are replaced by the placeholder `{replicate-id}` in string values, longest first. A replicate that reads as not present counts as differing from one that holds the value. A replicate that does not carry the leaf at all, and does not read as not present under the rules above, is no evidence either way. A varying arm is not judged at that leaf. The other arms still are. So emptiness that differs only between the arms (every replicate of one arm holds an empty object or list, every replicate of the other holds one that is not empty) is still judged.
  - **Readings.** An arm that does not vary reads as its replicates' values, each with only that replicate's own ids replaced (what `relabel` sees). It can also read as absent (no replicate carries the leaf) or as not present. `plugin_repo` and `marketplace_url` drop out because every arm reads the same once ids are replaced.
  - **Which leaves are judged.** A leaf on `OUTCOME_LEAVES` is left out (see *Outcome leaf (redaction-list check)*). Any other leaf is judged unless no arm varies and every arm reads the same. Absent in one arm and present in another counts as different. Only an arm that reads as values has anything to judge.
  Each value in a judged arm's reading is then judged:
  - A string with no placeholder must be in `redaction` exactly. A 40- or 64-character lowercase hex value must also be there as its 7-character prefix (`missing`).
  - A string with a placeholder passes only if every arm carries the leaf and every replicate that carries it, in every arm (a varying arm included), reads as a string and as the same text after `relabel`'s own redaction (`blind_eval.leak_check`) (`unequal_after_redaction`). So a placeholder value present in one arm only fails.
  - A value that is not a string fails (`not_a_string`): a number, true or false, null, or an empty object or list. No redaction term can hold it.
  The rule is the owner's (section 2's redaction row). The docstring lists the cases and is authoritative.
- **Shown as:**
  - the `captures` report's `kept`: each judged leaf with its `pick`, `leaf` and `readings` per arm. A reading is a list of values, `{"absent": true}`, `{"not_present": true}` or `{"varies": true}`;
  - the summary line's "arm-identifying leaves judged (counted per pick)". Each distinct value under a list level counts once;
  - the failures `missing`, `not_a_string` and `unequal_after_redaction`;
  - the placeholder `{replicate-id}` (`rule.placeholder`).
- **Source:** #476. That covers:
  - the owner's comment of 2026-12-12 (the rule);
  - architect review issuecomment-7907151254 (B1, B2, I2, I3, rulings (e) and (f), M2);
  - architect review issuecomment-7944972563 (B3, B4);
  - the owner's ruling at the slice B plan gate, 2026-12-22;
  - the architect's scope ruling issuecomment-7946135980 (the restated rule: union of ids, per-arm variation, position never counts, empty-id refusal), approved by the owner on 2026-12-22 ("approve as recommended").
  Also #495: the architect's ruling issuecomment-8108040891 (an empty object or list outside any list, decided per arm and pick, of either kind), approved by the owner at the plan gate on 2026-12-26. And `docs/research/r1-preregistration.md` section 2 (*Redaction list and lever-stop pattern* row); `docs/research/redaction_list_check.py` (docstring, MODE `captures`; `reading`, `kept_leaves`, `judge`); `docs/research/blind_eval.py` (`replicate_ids`, `leak_check`).
- **Not:**
  - Not every value that differs between two runs. A value that two runs of one version record differently (a timestamp) identifies no version and is not checked for that version.
  - Not an outcome leaf, even one that differs by version.
  - Not a value in the work itself (the diff or the stop message). Only relabel's leak check searches the work.
  - Not one of R1's registered outcomes.
- **Status:** settled; wording pending. The rule: owner, 2026-12-22, #476 slice B plan gate ("approve the slice B plan. B1, as written; B2, the stricter AC5 is ok; edge rules ok"), as restated by the architect's scope ruling (issuecomment-7946135980) and approved by the owner the same day ("approve as recommended"). The reading of an empty object or list outside any list: owner, 2026-12-26, #495 plan gate ("approve as recommended"), on the architect's ruling (issuecomment-8108040891). The placeholder name `{replicate-id}` still awaits the owner; see Open decisions.

### At risk (R1's)
- **Plain:** A test run whose first review round found a problem that had to be fixed, or whose reply could not be read (which counts the same way), unless the run stopped for good at a design question in that round. R1's main measure looks only at these runs.
- **Precise:** `r1-preregistration.md` section 7 and section 9: a replicate is at risk when its first code-review round returned a BLOCKING finding, or a return whose class cannot be read (rule (g)'s default), and it did not halt at a round-1 design-question stop (rule (f)). The cases `review_returns.py` reads are listed in its docstring, which is authoritative; its `at_risk` is rule (g)'s alone and holds unless rule (f) shows such a halt.
- **Shown as:** `review_returns.py read` field `at_risk` (`true`, `false`; `null` when pending); in the text output, "at risk yes" or "at risk no".
- **Source:** `docs/research/r1-preregistration.md` section 7 (opening) and section 9 (opening; rules (f), (g) and (k)); `docs/research/review_returns.py` (docstring; `read`).
- **Not:** Not a run in danger, and not a risky change (pr-brief glossary, *Auto-merge*). Not the same as "round 1 dirty": a run whose dirty round 1 halted at a round-1 design question is not at risk.
- **Status:** settled; wording pending (reader text says "runs where the first review round found a problem that had to be fixed" instead of "at risk"; the owner approves)

### Blind evaluator
- **Plain:** An AI scorer that rates the finished work against the issue's requirements without being told which version produced it.
- **Precise:** `docs/research/blind-evaluator-protocol.md`, built as `docs/research/blind_eval.py` (`relabel`, `score`, `judge`, `tally`). `relabel` gives each replicate an opaque id, withholds the ledger, transcripts, `environment.json`, `audit.json` and branch name, and searches the inputs for a registered list of strings only one arm can produce (the protocol's *leak check*, `blind_eval.leak_check`, reading the *Redaction list*); a hit is scored apart as unblinded. Part 1 scores the committed diff at the stop (`stop/diff.patch`) against the pick's frozen criteria list, for replicates that reached the endpoint only. Part 2 is the stop-type judge: what kind of stop the run ended at. It runs after the last replicate, before any comparison between arms. Its model and effort are registered per experiment (R1's are in its section 7; #410 chose Fable for its own runs). Blinding has stated limits: a stop the change itself adds names its arm, and so may a diff the change shaped.
- **Shown as:** not shown; `blind_eval.py` subcommands.
- **Source:** `docs/research/blind-evaluator-protocol.md`; `docs/research/r1-preregistration.md` section 7 (*Blind evaluator and stop-type judge — registered*).
- **Not:** Not the loop's own code review, and not a person. The blind hand read of R1's review replies is done by a person (see *Blind hand read*).
- **Status:** settled

### Blind hand read
- **Plain:** A person reads each reviewer's reply and records the call the reviewer made: whether it reported a problem that had to be fixed. The person copies the reviewer's call and never judges the problem themselves. They see only the reply, with the listed words that would name the version removed, and a short written guide for the hard cases. Wording not on that list can still give the version away.
- **Precise:** A person gives each recovered review return one of four labels by copying the class the return itself gives, never judging a finding's severity (owner, 2026-12-16), after the returns have had the listed terms that could name their arm redacted and have been shuffled across replicates. Which launches are extracted and which terms are redacted are listed in `review_returns.py`'s docstring, and the labeling rules in its `LABELING_PROTOCOL`, which are authoritative.
- **Shown as:** `returns.jsonl`, `labels.json`, `protocol.md` (from `LABELING_PROTOCOL`); labels `blocking`, `not-blocking`, `cannot-tell`, `not-a-review-return`.
- **Source:** #428, comment of 2026-12-12 (issuecomment-7649200064), and the owner rulings of 2026-12-14 (extraction scope) and 2026-12-16 (transcribe, never re-judge; extraction departures); `docs/research/r1-preregistration.md` section 9, rule (g); `docs/research/review_returns.py` (docstring; `LABELING_PROTOCOL`).
- **Not:** Not the blind evaluator, which is an AI scorer of finished work. Not a fresh review: the person records the reviewer's class and never re-judges it. Not a keyword match: the script ships no classifier and shows the reader no suggested label.
- **Status:** proposed (the owner settles who may do the read, the four labels, the labeling protocol, and whether they are registered in R1's plan; the PR posts that registration checklist on #428)

### Censored observation
- **Plain:** A test run that stopped before the measuring point. It stays in the record with everything known up to where it stopped, but it is left out of the results read at the measuring point.
- **Precise:** A replicate that halts before the endpoint, under one rule for both arms. A gate-error during acceptance is censored too; the harness cannot tell it from the endpoint, so the stop-type judgment identifies it. Only an External halt is replaced (up to the registered cap); every other censored replicate stays unreplaced, because its halt may be the change's doing. Halts are still counted where they matter: R1 counts them by arm under outcome 6 (safety), and its primary outcome reads every at-risk replicate, halted or not. R1's rule (e) also censors a replicate that reached the endpoint without a confirmed final state.
- **Shown as:** not shown.
- **Source:** `docs/research/preregistration-template.md` section 9; `docs/research/r1-preregistration.md` section 9.
- **Not:** Not dropped and not deleted. Not inadmissible, which is a different test and leads to replacement.
- **Status:** settled

### Certifying replicate
- **Plain:** A recorded test run showing that a given version of the test tool works from start to finish, before results from that version are trusted.
- **Precise:** Every replicate runs from a checkout whose HEAD is a harness commit the pre-registration registers, and a certifying record names that commit, with a `replicate.py` that writes the `stop/` capture. The records for earlier commits are `replicate-pilot-2026-11.md`, `replicate-repilot-2026-11.md` and `control-replay-2026-11.md`. A harness change after certification means the certification does not carry over (`replicate-repilot-2026-11.md`: #373 changed the harness after `da8b717` was certified). R1 needs one at its registered harness commit, run by the owner (section 2; #424, *Done when*).
- **Shown as:** `environment.json` `harness_commit`, `harness_tree_clean`; `redaction_list_check.py pins --harness-commit` (the harness commit whose build code it derives with).
- **Source:** `docs/research/preregistration-template.md` section 3; `docs/research/r1-preregistration.md` section 2 (harness-commit row); #424.
- **Not:** Not a shakedown, which runs no model. Not one of an experiment's counted runs: a replicate spent before the pre-registration freeze belongs to no arm (template section 1).
- **Status:** settled

### Control arm
- **Plain:** The unchanged version of the loop, the baseline a change is measured against.
- **Precise:** For R1, the plugin commit registered in `r1-preregistration.md` section 3; the treatment is one commit on top of it. The owner has moved this pin more than once before freeze (section 3, *How the control got here*), so read it there, not from memory. Its `--version-dir` is a version that will never be released, so no real plugin cache can stand in for it. #274's *control replay* ran control-arm replicates on vote #82 (`control-replay-2026-11.md`).
- **Shown as:** `environment.json` `plugin_commit`, `version_dir`.
- **Source:** `docs/research/r1-preregistration.md` section 3; `docs/research/preregistration-template.md` section 3.
- **Not:** Not the *untreated control repos*: consumer repos once held on an older plugin version as a comparison group, a design dropped on 2026-10-31 (#285; `docs/research/README.md`, Status). #410's design has no control arm; its operating points are compared with each other.
- **Status:** settled

### Correction entry (journal)
- **Plain:** A note the loop adds to a run's journal to correct or take back something it wrote earlier. The loop never edits the earlier note; it adds a new one that points to it. The record check looks for such notes in three ways: a note that names a record, a note labeled as a correction or retraction, and a note that mentions a clock time or a place such as "the entry above". If the note names a record, only that record stops being confirmed. In the other two cases the check cannot tell which record the note corrects, so every record from that journal stops being confirmed. A correction worded any other way is missed, and the record is read as written; the script's list of limits names the ways known to be missed.
- **Precise:** The engine corrects a false `progress.md` entry by appending, never editing: "a new entry naming the earlier one and what is wrong with it, exactly as a retraction reads" (`loop-engine.md`, the authoring rule at step 6). Since #479, `record_check.py` (`journal_doubts`) detects one by three rules, each with its own reason. The name rule covers a line, other than a record line, naming a record's line or slot, and affects that record's kinds only (*Record check (transcript-vs-record check)*). The marker rule (`MARKER`, `MARKER_IN_HEADING`) covers a line whose first word is a correction, retraction or erratum marker, a `#` heading containing one, or `retract…`, `erratum` or `errata` anywhere, record lines included. The back-reference rule (`BACK_REFERENCE`) covers a clock time, whether or not it points back, or an anchored position such as "the entry above" or "the earlier Budget line". It skips record lines, and drops a heading's own leading timestamp before it reads the heading. The marker and back-reference rules turn every journal- and Budget-sourced `match` or `mismatch` into `cannot tell`. Where both fire, the marker reason is shown, and either one outranks a name-rule reason. The stop record (`stops.jsonl`) is untouched. A correction is detected only where these patterns match it. Any other form is undetected, and the recorded value is read. The docstring's JOURNAL DOUBTS gives the exact patterns and BOUNDS lists the forms known to be undetected; the docstring is authoritative. A broader keyword marker (`correct…`, `wrong`, `mistak…`, `amend…`, `supersed…`) was rejected at plan time: in 2 of the 3 pilot journals it fired on review content, not on corrections ("approve with corrections").
- **Shown as:** not shown; the reason printed beside each `cannot tell` it causes, one per rule (wording is set in the code).
- **Source:** `plugins/dev-loop/skills/dev-loop/loop-engine.md` (authoring rule at step 6); #479 (owner decision, 2026-12-13, option (a); architect review, 2026-12-19; owner rulings at the plan gate and the code-review stop, 2026-12-19); `docs/research/record_check.py` (docstring: VERDICTS, JOURNAL DOUBTS, BOUNDS; `journal_doubts`, `apply_doubts`).
- **Not:** Not a correction posted as an issue comment (pr-brief glossary, *Acceptance criteria*); the record check never reads those. Not an edit to the earlier entry. Not two differing `- Restore:` lines: those read `cannot tell` as a conflict, whether or not one corrects the other (*Record check (transcript-vs-record check)*). Not a finding that the correction is right: the record check only stops confirming the record.
- **Status:** settled (owner, 2026-12-19: the residual was accepted under option (a) at #479's plan gate and stated operationally at its code-review stop)

### Dirty and clean rounds (R1's reading)
- **Plain:** A review round is "dirty" when a reviewer reported at least one problem that had to be fixed, and "clean" when no reviewer did. R1's main measure asks how often round 2 comes back clean after round 1 was dirty.
- **Precise:** Rule (g) of `r1-preregistration.md` section 9: a return is dirty when it reports at least one finding classed BLOCKING; round 1 is dirty when any round-1 finder's return is; and round 2 is clean when, after a dirty round 1, the round-2 re-checker's return is read as reporting no BLOCKING finding. The cases, including the readings for a return whose class cannot be read, are listed in `review_returns.py`'s docstring, which is authoritative.
- **Shown as:** `review_returns.py read` fields `round1` (`dirty`, `not dirty`, `cannot tell`) and `round2` (`clean`, `not clean`, `cannot tell`; `cannot tell` whenever round 1 is `cannot tell`; `n/a` when round 1 is `not dirty`); in the text output, "round 1 <value>, round 2 <value>". A pending replicate has neither (`null`).
- **Source:** `docs/research/r1-preregistration.md` section 7 (opening; outcome 1) and section 9, rule (g); #428, comment of 2026-12-12; `docs/research/review_returns.py` (docstring; `read`).
- **Not:** Not the loop's own clean-or-dirty result for a gate (pr-brief glossary, *Round cap*, *Fresh re-check*). R1 reads each finder's return before the loop weighs it, so the two need not agree. Not `harness_tree_clean`, which is a different field (*Certifying replicate*). "Not clean" and "cannot tell" are different readings with the same effect on outcome 1, and reader text keeps them apart. Neither is *Pending (rule (g) reader)*, which gives a run no reading at all and counts it in no share.
- **Status:** settled (reader wording follows `r1-freeze-catch-up-2026-12-14.md`: the first round "finds problems", the second "comes back clean")

### Endpoint
- **Plain:** The point where each test run is stopped and measured: the first time the loop pauses for a person once the work has reached its final check-and-merge stage. Nothing is merged there.
- **Precise:** The replicate's first stop at status `in-acceptance`, which covers step 10's acceptance check and step 11's merge gate. Nothing is sent there and nothing merges, and every outcome is measured up to that stop, so nothing may read the close record or its `- Budget:` line. In R1 (rule (a)), it is reached only when a readable stop record with a non-null issue reads `in-acceptance` and the harness's reading of the row for that turn agrees. It is read from the status, never from the harness's `outcome_kind`; a status that cannot be established means the endpoint was not reached.
- **Shown as:** `replicate.ENDPOINT_STATUS`; `replicate.FINAL_STATUSES`.
- **Source:** `docs/research/preregistration-template.md` section 5; `docs/research/r1-preregistration.md` section 5 and section 9, rule (a).
- **Not:** Not a merge, and not the end of the issue. Not a web or API endpoint. #410's planned protocol (P3, #413) sets a different endpoint (merged, ceiling, or halted), so once it exists, say whose endpoint.
- **Status:** settled

### Fixture
- **Plain:** A saved copy of a project's code as it was just before a past issue was fixed, together with that issue's text, which every test run on that issue starts from.
- **Precise:** A directory `docs/research/replicate-fixtures/<name>/` holding the source tree (`repo/`) and `fixture.json`, which records the issue body (the only issue text a replay sees), the base, the config rebinds, the dropped and renamed files, `requires`, `max_turns`, and any stand-in agents. `build_base` re-commits the tree, so a built fixture's `base_sha` differs from the source repo's commit. Its identity is a pair of hashes: `fixture_sha256` (of `fixture.json`) and `fixture_tree_sha256` (one hash over every file in the directory), read from a shakedown record and registered per pick. `run` refuses before creating or spending anything when the tree hash differs from `--fixture-tree-sha256` (#403, the "spend guard" in #424), and refuses a fixture whose `loop.config.md` does not bind `STOP_RECORD` to `on`.
- **Shown as:** `environment.json` `fixture_sha256`, `fixture_tree_sha256`; `replicate.py run --fixture-tree-sha256`.
- **Source:** `docs/research/README.md`, Scripts, `replicate.py` row; `docs/research/benchmark-fixture-set.md`; `docs/research/preregistration-template.md` sections 2 and 3.
- **Not:** Not a pick: a pick is the issue chosen, the fixture is the built copy. Not a test fixture in the unit-test sense.
- **Status:** settled

### Halt
- **Plain:** A test run that ended before the measuring point, for any reason: a pause the test tool would not answer, an error, a time or turn limit, or an interruption.
- **Precise:** Template section 9 sorts every halt into the first kind that fits: External (an interrupt, a harness refusal, or an API or account error such as a spend cap), Gate-error (a gate produced no verdict and the engine stopped), Review (stopped at `in-review`), and Other (anything else, a turn timeout and the `max_turns` limit included). A halted replicate is censored. The harness's `outcome_kind` is evidence for the kind, never the classification; each pre-registration's rules decide (R1's rule (b)). In #410's design, reaching the round ceiling is an outcome, not a halt.
- **Shown as:** `environment.json` `outcome_kind`: `stop`, `max_turns`, `turn_timeout`, `no_result`, `api_error`, `error_unclassified`, `error_field_unreadable`, `nonzero_exit`, and under the stop-record policies `stop_unknown`, `round_ceiling` and `final_unconfirmed` (`final` is not a halt).
- **Source:** `docs/research/preregistration-template.md` section 9; `docs/research/README.md`, Scripts, `replicate.py` row; `docs/research/r1-preregistration.md` section 9, rule (b).
- **Not:** Not a stop: a stop the harness answers is not a halt. Not the ledger status `hold` (pr-brief glossary).
- **Status:** settled

### Harness round limit
- **Plain:** The test tool's own cap on review rounds: once a run has used more rounds than the cap allows, the tool stops answering and ends the run.
- **Precise:** Applies under the stop-record reply policies only (`STOP_RECORD_POLICIES`). At a readable stop record with a non-null issue (other than `iteration-end`), if code-review plus acceptance rounds exceed six at a `merge-gate` stop or five at any other stop, the harness sends nothing and ends the replicate `round_ceiling`, answerable stop or not; an engine `round-ceiling` stop ends it the same way whatever its counts. The harness reads rounds only at stops, so rounds can run past the limit between two stops, and they are paid for. A transcript count sees that work, as launches rather than rounds (*Spawned counts (per-gate launch counts)*). The six comes from R1's ceiling (#410, P2).
- **Shown as:** `replicate.ROUND_CEILING`; `outcome_kind` `round_ceiling`.
- **Source:** `docs/research/replicate.py` (`ROUND_CEILING`, `decide()`); `docs/research/README.md`, `replicate.py` row (*The round ceiling*); `docs/research/preregistration-template.md` section 14 ("the harness's round limit").
- **Not:** Not R1's round ceiling, which is engine text in R1's treatment arm only. Not the engine's round cap of two rounds per gate (pr-brief glossary).
- **Status:** settled (owner, 2026-12-14: "harness round limit"; "round ceiling" means R1's only)

### Lever
- **Plain:** A change to the loop's instructions or settings that might lower what a run costs.
- **Precise:** The cost review ranks nine, R1 to R9, each with an expected saving and a confidence. A lever measured on the paired benchmark gets its own pre-registration. The model and the effort level are levers too, which is why results are compared only within one stratum. What a lever is measured for is its total effect on whole-tree cost per issue, alongside its effect on quality (estimands E1 and E2).
- **Shown as:** not shown.
- **Source:** `docs/research/cost-review-2026-10-26.md` (levers R1–R9); `docs/research/preregistration-template.md` (opening); `docs/research/cost-model-design.md` (*The estimands*; "Effort is itself a lever").
- **Not:** The R-numbers are not the notebook's Findings 1–12, the F-numbered findings on #1, the sharding predictions P1–P10, or #410's stories P1–P10.
- **Status:** settled

### Marketplace commit
- **Plain:** The ID of the installable copy of a version that the replicate harness builds for each test run. Every run of one version records the same ID, so it can give the version away, and it is on the redaction list.
- **Precise:** `replicate.py run` `git archive`s the arm's plugin commit into a directory (`extract_plugin`). It then sets `plugin.json`'s `version` to `--version-dir` when one is given, and commits the tree with `build_base` under a fixed identity and date (`build_marketplace`). `redaction_list_check.py pins` re-derives it for a pin and `--version-dir` without running a replicate, using the build code at the `--harness-commit` it names, never the working tree's. R1's values are in `r1-preregistration.md` section 2 (*Redaction list and lever-stop pattern* row); read them there, not here. They are re-derived at the registered harness commit before freeze.
- **Shown as:** `environment.json` `marketplace_commit`; `redaction_list_check.py pins`.
- **Source:** `docs/research/replicate.py` (`_run`'s plugin step; `extract_plugin`, `build_marketplace`); `docs/research/r1-preregistration.md` section 2 (*Redaction list and lever-stop pattern* row); #476.
- **Not:** Not the arm's plugin commit (the pin; *Arm*). Not `marketplace_url` or `plugin_repo`, which differ per replicate and contain its id. Not the harness commit (*Certifying replicate*).
- **Status:** settled

### Material-plan-gate answer
- **Plain:** The approval the replicate harness gives, under R1's reply policy, when the loop pauses for a person because its design reviewer changed the plan. The owner almost always approves the changed plan there, so the harness does the same. It does this at most once per test run, and only when the loop's own records show that pause and no error: the journal names the change, and the plan file still holds the approach as it stood before the review, which differs from the approach now. The harness checks that the plan changed, never whether the change mattered. The approval also covers any question the plan put to the person, and that text is recorded with it; a plan with two sections for those questions is not approved. The run goes on: the approval does not end the run and is not the measuring point. If the run has already used all its turns, nothing is sent and the run ends there; the evidence is kept, but the pause is not counted as an approval. Each version's approvals are counted and reported apart.
- **Precise:** Under `recommended-no-merge-material` only. When `decide()` gives a readable `plan-gate` stop recommending `none` its plain `stop` halt (never an unknown record, the ceiling or the endpoint), `_drive` asks `material_plan_gate()`, which only decides: it returns True with the evidence, or False with the reason. On True, `_drive` turns the decision into the reply `approve` (`ANSWERABLE["plan-gate"]`, never text from the record or the plan). The function returns True only when every check below holds. The checks are necessary, not sufficient: `material_plan_gate()`, read at the registered harness commit, decides, and it may refuse a stop that meets them (`r1-preregistration.md` section 14). Each check is narrow about what qualifies, and anything else fails it, including anything it cannot read:
  - the record passes the existing reader;
  - its status and the live `queue.md` row are each exactly `planning`;
  - both round counts are the integer 0;
  - the bytes appended to the run's `progress.md` this turn, read with the append-only discipline `StopLog` uses (`AppendLog`), contain `Plan-gate:` exactly once, counting every occurrence in those bytes rather than lines (an indented or differently bulleted line counts, and so does a second occurrence on the same line; `Plan-gate-inferred:` does not contain it);
  - the whole line holding that occurrence is `- Plan-gate: material (<what changed>) → STOPPED`, and its parenthetical does not contain `pre-image` in any case;
  - no line of those bytes contains `gate-error:`;
  - the issue's plan file holds exactly one heading line beginning `## Approach as reviewed`, spelled in full as the engine writes it (`## Approach as reviewed (frozen before the design gate) — write-once, do not edit`), and exactly one live `## Approach` heading;
  - the two blocks' bodies differ. A body is the text after its heading up to the next `## ` line, heading excluded, with trailing blank (whitespace-only) lines removed and nothing inside it normalized;
  - the plan holds at most one `## Risks / open questions for human` heading line;
  - no material-plan-gate answer has been sent earlier in the replicate.
  When `material_plan_gate()` returns False, the stop is read as `recommended-no-merge` reads it, and it halts (default-deny). When it returns True but the run has reached `max_turns`, `_drive` sends nothing: the stop's `decision` is `halt`, the replicate ends `max_turns`, `answered_by` stays null, the evidence is still recorded, and `stops_read.material_plan_gate` is not incremented, because it counts answers sent. The harness tests presence and difference, never materiality: whether the change is material is the engine's own judgment, which its journal line reports. The approval stands even when the plan also raises another step-5 condition, and it endorses any open question the plan puts to the human. It is not a halt and not the endpoint. Every stop counts in `stops_read.total`; this one is a routine kind, so `non_routine` is unchanged. R1 reports `stops_read.material_plan_gate` by arm, apart from outcome 6 (section 9). `material_plan_gate()`'s docstring and the `replicate.py` row of `docs/research/README.md` (Scripts) are authoritative.
- **Shown as:** `--reply-policy recommended-no-merge-material`; `environment.json` `stops[*].answered_by` (`"material-plan-gate"`; `"record"` for a reply the stop record recommended; null when nothing was sent, including a reply `max_turns` stopped), `stops[*].material_plan_gate`, present only where the check ran (`plan_gate_line`, the matched line; `plan_sha256`, of the plan file; `frozen_sha256` and `live_sha256`, of the two block bodies with their trailing blank lines removed; `risks_raw`, the raw text of the `## Risks / open questions for human` section: everything after that heading up to the next `## ` line or the end of the file, exactly as in the file, with its trailing blank lines and final newline kept and nothing cut, or null when the plan has no such heading; or `fallback` with the reason it was not answered), `stops_read.material_plan_gate` (answers sent). All of these keys are on `OUTCOME_LEAVES`.
- **Source:** #503 (owner decision, 2026-12-29, option A, after pm and architect reviews; from F268 on #1); `docs/research/replicate.py` (`material_plan_gate()`, its docstring; `_drive`); `docs/research/README.md`, Scripts, `replicate.py` row; `docs/research/r1-preregistration.md` sections 1, 2, 9 and 14; `plugins/dev-loop/skills/dev-loop/loop-engine.md` step 4 (the freeze), step 5 (the always-on condition) and Ledger format → `progress.md` (the `- Plan-gate:` spellings); `plugins/dev-loop/skills/dev-loop/reference/plan-template.md` (the frozen block); pr-brief glossary, *Design review* and *Plan gate*.
- **Not:**
  - Not the harness judging the plan or the change: it checks that the plan changed, never whether the change was material or right.
  - Not a reply the stop record recommended (`answered_by: "record"`): here the record recommends `none`.
  - Not an approval of every `none` plan gate: only the journal and plan shapes Precise names are answered, and every other shape halts, including the pre-image-absent spelling, any line containing `gate-error:`, a plan with two `## Risks / open questions for human` headings, and a second such stop.
  - Not an auto-approved plan (pr-brief glossary, *Plan gate*): the engine still stops, and the harness answers in the person's place.
  - `fallback` means the check failed and the run halted. It is never a second kind of answer.
  - `answered_by` null (nothing was sent) is not the same as `answered_by` absent (a run under a policy that does not record it).
  - "Frozen" in `frozen_sha256` is the engine's plan freeze, taken at step 4, or at step 5 where that step first consults the architect. It is not the pre-registration freeze or the payload freeze.
- **Status:** settled; wording pending (meaning: owner, 2026-12-29, #503 option A; the entry name, the term in registered text, the policy name and section 14's wording: owner, 2026-12-29, at #503's plan gate; the two Say instead rows for this term await the owner; see Open decisions)

### Not recovered (rule (g) reader)
- **Plain:** The script could not find a reviewer's reply, or found it in a form it cannot trust, so there is nothing for the person to label. That reply counts as "could not be read", never as a reply that found no problems. If the missing reply might not have been a review at all, the whole run is set aside instead.
- **Precise:** A per-launch state from `review_returns.py extract`, and it is default-deny: a return the script cannot locate or cannot trust gets no opaque id and no text to label, and is never read as empty and clean. The cases are listed in `review_returns.py`'s docstring (*Where the return is*), which is authoritative.
- **Shown as:** the seal's per-replicate `not_recovered` list (each with `tool_use_id`, `kind` and the reason); `extract`'s closing line, "<n> not recovered (listed in the seal)".
- **Source:** `docs/research/r1-preregistration.md` section 9, rule (g); `docs/research/review_returns.py` (docstring, *Where the return is*; `locate`).
- **Not:** Not a `cannot-tell` label, which means a person read the reply and could not find a class. The cause differs and, for a finder or re-check, the effect is the same. Not *Pending (rule (g) reader)* or rule (g)'s "unreadable", which are states of a whole run.
- **Status:** settled; wording pending (the owner approves the name)

### Operating point
- **Plain:** One choice of Claude model and effort level for the whole session, with every helper agent using the same; #410 measures several on cost and quality to show which fits which kind of work.
- **Precise:** In #410's design an arm sets the parent model and effort, and every subagent inherits them (`MODEL_TIERS` all `inherit`); #410 calls this "whole tree". The grid is `opus` and `sonnet`, each at `medium` and `high`. Effort labels are not calibrated to the same budget across models, so the result is a set of points on a cost-and-quality plane, never split into a model effect and an effort effect. Fable runs, if any, are descriptive only and never part of the grid; Haiku is not viable as a parent. Per-role settings come later, one role at a time (#281).
- **Shown as:** not shown. #410's planned product plugin would be its first reader-facing surface.
- **Source:** #410 (*The design, as settled 2026-11-28*).
- **Not:** Not a stratum used for grouping, although each operating point is one stratum. #410's "whole tree" (every agent on one model) is not whole-tree cost (the full bill of a run). Not a per-role `MODEL_TIERS` row.
- **Status:** settled; wording pending (the reader word for product users, proposed "model and effort setting"; and a name for #410's "whole tree" setting that does not collide with whole-tree cost)

### Outcome leaf (redaction-list check)
- **Plain:** A field in a test run's setup record that records how the run went, such as where it stopped and what happened at each pause or turn. The redaction-list check leaves these fields out, because a difference between versions there is what the experiment measures, not a sign of which version ran. Any field not on the owner's list is checked. Leaving a field out means the check does not ask whether its value could give a version away.
- **Precise:** An entry of `redaction_list_check.OUTCOME_LEAVES`, a tuple of exact paths. `[*]` stands for a list level, in any list. An entry is never a prefix, so any path the tuple does not list is checked. That includes:
  - `stop_record_unit.*`, `stop_record_unit.kinds[*]` among them, which is configuration;
  - stop-record keys beyond those listed, which the plugin under test sets (for example `stops[*].record.v` and `stops[*].record.run`);
  - operator keys such as `signal`, `interrupted` and `error`.

  The tuple holds text that the plugin under test writes from its stop-record unit. An arm difference in it is not checked (docstring, BOUND). Every `captures` report prints the tuple. The check refuses unless the checkout's `docs/research/*.py` are the harness commit the replicates record, so the tuple it applies is that commit's. It becomes registered text at the registered harness commit (#424). At freeze, the owner re-reads the keys that `replicate.py` writes at that commit against it.
- **Shown as:** `OUTCOME_LEAVES`; the `captures` report's `rule.outcome_leaves`; the summary line's "outcome-leaf list of <n> entries not checked".
- **Source:** #476: architect review issuecomment-7907151254 (B1) and issuecomment-7944972563; owner, 2026-12-22, slice B plan gate ("B1, as written"); the architect's scope ruling issuecomment-7946135980 (claims-3: the BOUND; claims-5 option B: the harness-commit refusal), approved by the owner on 2026-12-22. `docs/research/redaction_list_check.py` (`OUTCOME_LEAVES` and its comment, docstring, `harness_matches`); `docs/research/r1-preregistration.md` section 2 (*Redaction list and lever-stop pattern* row).
- **Not:**
  - Not one of R1's registered outcomes (section 7), though several of them read these fields.
  - Not `environment.json`'s `outcome` key, which is one entry on the list.
  - Not a blinding exemption for the work. `relabel` withholds `environment.json` from the scorer either way, and a stop that only one version can produce still names its version in the work (see *Blind evaluator*).
- **Status:** settled; wording pending. The list: owner, 2026-12-22, #476 slice B plan gate ("B1, as written"). The name `OUTCOME_LEAVES` / "outcome leaf" still awaits the owner; see Open decisions.

### Paired benchmark
- **Plain:** The test design R1 uses: the same past issues are re-run several times under the current loop and under the changed loop, so the two can be compared on identical work.
- **Precise:** One closed issue replayed from its base under two engine variants with `replicate.py`, k replicates per pick per arm. The unit of analysis is the pick: each arm's replicates on a pick are summarized first, then picks are compared, and the paired difference is treatment minus control. A *pair* is replicate r of pick p in both arms; which arm runs first is fixed in advance by a schedule. Repeating the same issue holds its difficulty fixed by construction, which past-session data cannot do.
- **Shown as:** not shown.
- **Source:** `docs/research/preregistration-template.md` (opening, sections 11 and 13); `docs/research/r1-preregistration.md` section 13; `docs/research/cost-model-design.md` (*The reference-issue experiment*).
- **Not:** "Pair" also names a fixture's two hashes. #410's design is not paired: it compares several operating points at once, under a protocol variant (P3).
- **Status:** settled

### Payload freeze
- **Plain:** A hold, until the owner lifts it, on merging changes to the plugin itself, so the plugin on main stays the version R1's control arm pins.
- **Precise:** The only changes under `plugins/dev-loop/` that may merge are #411 and #444, plus two release-prep exceptions: release-please's version bump of `plugin.json` in its release PR, and a release-prep README edit (the status block and version, both copies identical). R1's treatment never merges. Any other row whose plan would touch `plugins/dev-loop/` stops at its plan gate with the conflict named. If you cannot tell whether a change touches the payload, it does. Lifting it is a human decision taken outside a run.
- **Shown as:** `.claude/loop.config.md`, `BACKLOG_SOURCE` row ("⛔ Payload freeze").
- **Source:** `.claude/loop.config.md`, `BACKLOG_SOURCE` row; #424 (owner decisions 2 and 7; *Done when*).
- **Not:** Not the pre-registration freeze. Not the 2026-08-15 freeze of the v0.2.0 milestone (root `CLAUDE.md`, scope brake), and not the engine's plan freeze (taken at step 4, or at step 5 where that step first consults the architect).
- **Status:** settled

### Pending (rule (g) reader)
- **Plain:** A test run the rules cannot read. It is set aside with the reason and counted in no share, neither for nor against either version. Some of these runs need a person to check them by hand, some wait until each version's commit has been checked, and some cannot be read at all.
- **Precise:** The per-replicate state `review_returns.py read` gives instead of a reading (`state` is `read` or `pending`). It covers rule (g)'s "unreadable" and every other case the script cannot read, and a pending replicate gets no `round1`, `round2` or `at_risk` and counts in no share. The cases are listed in `review_returns.py`'s docstring, which is authoritative.
- **Shown as:** `review_returns.py read`: `state` `pending` with its `reason` (`--json`); the text line "<replicate>: set aside: <reason>"; the summary's `state=pending` count.
- **Source:** `docs/research/r1-preregistration.md` section 9, rule (g) ("unreadable"); `docs/research/review_returns.py` (docstring; `rule_g`, `render`).
- **Not:** Not "cannot tell", which is a reading and counts as at risk and not clean. Not *Not recovered (rule (g) reader)*, which is one reply's state. Not an inadmissible replicate: Say instead also calls that one "set aside", but inadmissibility is a test of how the run was set up and contained, and the run is replaced if the rules allow. Not the loop's `pending` convergence outcome (`loop-engine.md`), not `quality_outcomes.py`'s `pending(n)` (a window not yet closed), and not this glossary's "wording pending" status. Not always temporary: a run with no finder launch will not become readable by waiting.
- **Status:** settled; wording pending (the script's text output says "set aside: <reason>", never "pending" alone; the owner approves the name and that text)

### Pick
- **Plain:** One of the past, finished issues chosen to be re-run in the experiment.
- **Precise:** A closed issue from the repos that run the loop, selected in `benchmark-fixture-set.md` by its rules: closed as completed with one merged PR and replayable in the sandbox; no need to read the engine inside the fixture; the issue body alone is enough; recorded historical review rounds; and a spread across repos. Picks are often called low, middle or high by how many review rounds the original run took. Each pick has a frozen criteria list (its acceptance criteria, any the sandbox cannot discharge marked undischargeable). A pick whose sandbox cannot discharge one of its criteria, whether on that list or written by the original run's plan, is in R1's environment-fixed set. R1 adds no picks beyond that note's (its section 4).
- **Shown as:** not shown.
- **Source:** `docs/research/benchmark-fixture-set.md`; `docs/research/r1-preregistration.md` section 4.
- **Not:** Not a fixture: a pick is chosen, a fixture is built, and a pick can exist before its fixture does.
- **Status:** settled

### Pre-registration
- **Plain:** A written plan for an experiment, fixed before any test run counts, that says what will be measured, what result would count against the change, and what happens after each possible result.
- **Precise:** One file per lever, written from `preregistration-template.md`, with the template's numbered sections. It is *frozen* by a commit that changes its status line and nothing else, and it cannot be frozen while any row of its section 2 is open. A replicate spent before that commit belongs to no arm. After the freeze its body is never edited: a change is a dated deviation in section 15, and the verdict names the freeze commit and every deviation. `r1-preregistration.md` is the first one; its status line says `draft` or `frozen <date>`. The R1 freeze epic (#424, label `epic:r1-freeze`) builds the rows R1 owes; freezing itself is the owner's.
- **Shown as:** the status line of each `*-preregistration.md`.
- **Source:** `docs/research/preregistration-template.md` sections 1 and 2; #424.
- **Not:** Not the payload freeze. Not a "frozen fixture" or "frozen criteria list", which are fixed inputs, not this freeze.
- **Status:** settled

### R1
- **Plain:** The first cost-saving change being tested: when code review finds problems, a fresh helper agent writes the fixes, and the loop stops for a person once one issue has had six review rounds.
- **Precise:** The first of the cost review's levers, tracked on #288. The name is its rank: `docs/research/cost-review-2026-10-26.md` section 3 ranks nine levers, R1 to R9, by expected saving times confidence. It is the first measured on the paired benchmark. Three parts (#288): one fix agent per dirty code-review round, in its own copy of the code, under a deletion-first rule; an iteration round ceiling of six; and the deletion rule (the fix for an unverified claim in prose is to delete it). Its treatment arm is one commit on the control, tagged `r1-treatment-v2`, and it never merges. Primary outcome: among runs whose first review round found a blocking problem and that did not end at an unanswered round-1 design question (runs "at risk"), the share whose second round found none, predicted higher with R1. Its original 15–35% saving prediction is withdrawn, because a replicate runs at most two review rounds; cost is checked only as not worse than a bound. R1 may ship only after this measurement (#288, third criterion), and the verdict decides.
- **Shown as:** not shown; tag `r1-treatment-v2`.
- **Source:** #288; `docs/research/r1-preregistration.md` sections 1, 3, 7 and 12.
- **Not:** Not "round 1": research text writes both, so spell out "round 1". "R1" names both the change and its experiment; say "R1's experiment" for the measurement. R2 to R9 are other levers.
- **Status:** settled

### Re-warm
- **Plain:** The extra cost of reloading a long conversation after the loop has waited longer than the provider keeps it ready, for example while a person reads a plan.
- **Precise:** A turn that writes to the prompt cache after a gap longer than the cache lifetime of the last turn that wrote it, priced on its cache-write tokens (gross, not net of the read it replaced). `tree_cost.py` prints the term as `unknown`, never 0, when timestamps cannot support it. The main conversation's cache lifetime is 1 hour on a subscription and 5 minutes on an API key, so API-key users pay it at nearly every gate (cost review, R9). No replicate waits on a person, so the paired benchmark never observes it; an experiment that needs it models it and says so.
- **Shown as:** `tree_cost.py` column `re-warm $`; `rewarms()`.
- **Source:** `docs/research/tree_cost.py` (`rewarms()`); `docs/research/cost-review-2026-10-26.md`, R9; `docs/research/preregistration-template.md` section 10.
- **Not:** Not a compaction, and not the first load of a session.
- **Status:** settled

### Record check (transcript-vs-record check)
- **Plain:** R1's check that what a test run wrote about its own reviews and checks agrees with what its recorded conversation shows. That covers whether the design review ran, how many review rounds there were, and what the mutation check restored and found. For each record it says "match" only when the conversation confirms it, "mismatch" when the conversation shows something else, "cannot tell" when it can do neither, and "not recorded" when the run wrote no such record. A record also reads "cannot tell", whether its values agree or not, in four cases: another journal note names it; a note is labeled as a correction or retraction; a note mentions a clock time or a place such as "the entry above"; or the run recorded two different results for what the mutation check restored. A correction worded any other way is missed, and the record is read as written. Only three records can ever read "match": a record that the design review ran; what the mutation check restored or found, when the conversation shows exactly one mutation-check run the check can read and nothing that hints at a second; and the count of changes the mutation check made that the tests did not catch, under the same condition. Every other record's count of matches is zero by design: the check can never show this record is right. For some of those, such as the number of code-review rounds, the check can show the record is wrong, never that it is right, so they can still read "mismatch". R1's plan states this.
- **Precise:** `docs/research/record_check.py` (#469), the instrument for `r1-preregistration.md` section 2's transcript-vs-record row. It reads each replicate's captured ledger (`stop/ledger/`) and transcripts and, for each kind in `KINDS`, reports the recorded value, the transcript value and one of `VERDICTS`. `match` comes only from a positive comparison; anything it cannot establish is `cannot tell` with a reason (default-deny). Only three records can ever read `match` (#480): architect `ran`; `- Restore:` counts or a `finding`, against exactly one readable `mutate_verify.py` run with nothing noted beside it; and a Class B count, against the same. Every other record never reads `match`, so its `match` count is zero by construction. A doubt rule can still turn any of the three to `cannot tell`. A record that never matches can still read `mismatch`: for example the code-review round count, whose transcript side is a lower bound, even after #428 validates the arms' commits. Section 2's row, the README row and the docstring's VERDICTS `match` bullet state this. Since #479, the journal doubt rules (`journal_doubts`) are applied after the comparison (`apply_doubts`). A doubted `match` or `mismatch` becomes `cannot tell` with the doubt's reason, and both values stay shown; `not recorded` and the stop record are left alone. There are three rules, each with its own reason. The name and back-reference rules skip the four record lines (`RECORD_LINE`); the marker rule reads them. Name rule (`NAMES`): a line naming a record's line or slot puts that record's kinds in doubt (`JOURNAL_GROUP`). Names match whole-word in any letter case, and `Plan-gate` and `Code-review` only in hyphenated form. `Plan-gate` is looked for after the posture field (`POSTURE_SPAN`) is stripped. `Code-review` is not looked for on `#` headings, nor as the `code-review=` token, which names only the Budget sources. The Budget sources have a fixed set of slot names, and the Budget line's code-review round count is also doubted by the `Code-review` name. A line naming `budget` is handled by the Budget line's own check instead, which reads it as "another journal line names the budget". Marker rule and back-reference rule: see *Correction entry (journal)*. Either one puts every journal- and Budget-sourced record in doubt and outranks a name-rule reason. Separately, two `- Restore:` lines with different values read `cannot tell`; identical repeats do not. A correction is detected only where the patterns in the docstring's JOURNAL DOUBTS match it; BOUNDS lists the forms known to be undetected. Each replicate rolls up to one value per kind. Outcome 6 counts by arm the replicates with at least one mismatch, and reports apart those with at least one `cannot tell` and no mismatch, so a doubted mismatch leaves the mismatch count. It decides nothing about admissibility or R1's verdict. The docstring is authoritative.
- **Shown as:** `record_check.py`; per check `match`, `mismatch`, `cannot tell`, `not recorded`; kinds `architect`, `code-review-rounds`, `acceptance-rounds`, `reviewed-range`, `restore-counts`, `restore-clean`, `class-b`, `class-a`; reasons: "another journal line names the budget" (kept), plus one stable reason per doubt rule and one for differing `- Restore:` lines (wording is set in the code).
- **Source:** `docs/research/r1-preregistration.md` section 2 (transcript-vs-record row); #469; #479 (owner decision, 2026-12-13, option (a); architect review, 2026-12-19; owner rulings at the plan gate and the code-review stop, 2026-12-19); `docs/research/record_check.py` (docstring); `docs/research/README.md`, Scripts, `record_check.py` row; #480 (which records can ever match: architect ruling, issuecomment-7987308461; the `MATCH` returns in `record_check.py`).
- **Not:** Not a review, and not the blind evaluator. A mismatch does not make a replicate inadmissible (section 2: the change being tested can cause one). Its `cannot tell` means "record not confirmed", and outcome 6 reports it apart from mismatches. It is not *Rule (g) reader*'s "cannot tell", which counts as at risk and not clean, and not the hand-read label `cannot-tell`. `not recorded` is not "the step did not run" and not zero. Its per-kind roll-up is not R1's verdict. Its doubt rules are not R1's lettered rules: section 9 already has a rule (i) (more than two rounds), so these are named (name rule, marker rule, back-reference rule) and never numbered (i)–(iii). A record that can never read `match` has not been found wrong: its zero `match` count is how the check is built, and it is not evidence about the run. Its `mismatch` is not a "Refuted if" reading: section 2 and the outcomes use "refuted" for an outcome's prediction failing, never for a record. Its "confirms" is not *Admissible*'s "cannot be confirmed", which is about a check on how a run was set up.
- **Status:** settled; wording pending (#469; owner, 2026-12-13: option (a) for #479; owner, 2026-12-19: the doubt rules' residual was accepted at #479's plan gate and stated operationally at its code-review stop; owner, 2026-12-23: #480's section 2 sentence on which records can ever match, as worded, with "`mutate_verify.py` run", approved at #480's plan gate; reader wording for `cannot tell`, and #480's four sentences in Plain (from "Only three records" to "R1's plan states this.") with the Say instead row they use, await the owner, see Open decisions)

### Redaction list
- **Plain:** The list of words and IDs that would tell a scorer which version produced a run. Before blind scoring, a run whose work contains one is scored separately, and one found in the message the loop wrote when it paused is blacked out. Only exact matches are caught, so wording not on the list can still give a version away.
- **Precise:** The `redaction` array of `docs/research/r1-leak.json`, registered in `r1-preregistration.md` section 2 (*Redaction list and lever-stop pattern* row). That row lists what the array carries; read it there.
  - `blind_eval.py`'s leak check reads it at `relabel` and adds each replicate's own ids itself (`blind_eval.replicate_ids`). Those are its id, its capture path, and, when `stop/branch.txt` names one, the branch and the branch's last path segment.
  - `review_returns.py` reads it when it blinds review returns, and adds terms of its own (its docstring, *Blinding*).
  - `redaction_list_check.py pins --leak-file` reads it as `relabel` does and checks that it carries each arm's marketplace commit and stop-record unit `sha256`, in full and 7-character.
  - `redaction_list_check.py captures --leak-file` checks two things before `relabel`. First, that the list carries every arm-identifying value in the replicates' `environment.json` files (see *Arm-identifying value*). Second, that every 40- or 64-character hex term in it also has its 7-character form there.
  - It is registered text: after freeze, a change is a section 15 deviation.
  - The same file's `lever_stop_pattern` is not part of the list.
- **Shown as:** `r1-leak.json` `redaction`; `--leak-file` (`blind_eval.py relabel`, `review_returns.py extract`, `redaction_list_check.py pins` and `captures`).
- **Source:** `docs/research/r1-preregistration.md` section 2 (*Redaction list and lever-stop pattern* row); `docs/research/blind-evaluator-protocol.md` (step 3, *Leak check*; Part 2, rule 2); `docs/research/blind_eval.py` (`load_leak_file`, `leak_check`, `replicate_ids`); `docs/research/review_returns.py` (docstring, *Blinding*); `docs/research/redaction_list_check.py` (docstring).
- **Not:** Not the lever-stop pattern. Not proof that scoring is blind.
- **Status:** settled (owner, 2026-12-21: the reader word is "redaction list", not "scrub list")

### Redaction-list check (`redaction_list_check.py`)
- **Plain:** R1's check that the redaction list carries every ID or value that would give a version away. It does this in two ways, and it never changes the list.
  - **Before any test run:** it uses the replicate harness at a commit the owner names. From each version's commit and version number it works out two IDs: the marketplace commit, and the fingerprint of that version's stop-record instructions.
  - **After the last test run, before blind scoring:** it reads the setup record of every run that blind scoring takes, issue by issue. It names each value the list lacks that could tell the versions apart: a value that every run of one version records the same way, where the other version's runs do not all record that same value. Fields that record how a run went are left out, using a list the owner approved. It also fails if the list holds a full-length ID (a commit or a fingerprint) without its 7-character short form. It runs only from a copy of the research code that matches the harness version the runs recorded.
  Under R1's rules, a failed check stops blind scoring until each failure is resolved. A failure is resolved by fixing the list and running the check again, or, where the list cannot fix it, by an owner decision that names the report and the failure. Either way the resolution is recorded in the plan's list of deviations, and the failing report stays committed. Blind scoring itself does not look for the report. The second check writes a report whether it passes or fails, to be committed with the run's record. No report reads as not run (a check that refuses writes none), never as a pass.
- **Precise:** `docs/research/redaction_list_check.py`, the instrument for `r1-preregistration.md` section 2's redaction row (#476: `pins` in slice A, `captures` in slice B). It has two modes.
  - **`pins`.** Inputs: `--harness-commit` (required) and one `--pin <commit>:<version-dir>` per arm. It `git archive`s `docs/research/` at the harness commit and derives in a separate process that loads `replicate.py` and `redaction_list_check.py` from that copy. For each pin it prints:
    - the `marketplace_commit` (the harness's `extract_plugin` and `build_marketplace`);
    - the stop-record unit's `sha256` (`read_stop_contract`), or that the pin has none.

    With `--leak-file`, it reads the file with `blind_eval.load_leak_file`, as `relabel` does. So it refuses a file that `relabel` refuses, including one without `lever_stop_pattern` and one that carries `dry_run`. It then reports whether each derived value is in `redaction` in full and as its 7-character prefix, and exits 1 if any is missing. Only this step imports `blind_eval`, from the working tree. The derivation process never does.
  - **`captures`.** Inputs:
    - one `--replicate <arm>:<pick>:<capture dir>` per replicate, parsed by `blind_eval.parse_replicate`, so it takes the same argument list as `relabel`;
    - `--leak-file`, read by `blind_eval.load_leak_file`, so it refuses what `relabel` refuses;
    - `--report <path>`.
    It runs only when the captures record one harness commit and the checkout's `docs/research/*.py` are that commit's, with no untracked ones. So the `blind_eval`, the rule and the `OUTCOME_LEAVES` it applies are that commit's. Within each pick it reports each arm-identifying value that `redaction` lacks (see *Arm-identifying value*), leaving out outcome leaves. Separately, it fails on any 40- or 64-character hex term in `redaction` whose 7-character prefix is not there too. It writes `--report` on pass and on fail, whole or not at all (a temporary file in the report's directory, then linked to the name), and never over an existing file. It exits 0 on pass and 1 on fail. If printing the summary fails after the report is written, the exit status stays 0 or 1, and a line on stderr says the summary could not be printed. The report holds:
    - `result`: `pass`, or `fail` when any failure list below is non-empty;
    - `checker`: `commit` (the commit of the repo the script runs from) and `tree_clean` (whether `docs/research/` has no changes, untracked files included);
    - `capture_harness_commits`: the harness commit the `environment.json` files record (always one entry, or the check refuses);
    - `rule`: `outcome_leaves`, `sha_pattern`, `short_form`, `placeholder`;
    - `leak_file`: `path`, `sha256`;
    - `replicates`: arm, pick, capture, replicate id, `replicate_ids`, `environment_sha256`, `harness_commit`;
    - `kept`: each leaf where some arm is judged, with its `pick`, `leaf` and `readings` per arm. A reading is a list of values (each with that replicate's own ids replaced), `{"absent": true}`, `{"not_present": true}` or `{"varies": true}`. An empty object or list among the values is `{"empty": "object"}` or `{"empty": "list"}`;
    - the failures, by kind:
      - `missing`: pick, leaf, arm, and each form the list lacks (`term`);
      - `not_a_string`: pick, leaf, arm, value;
      - `unequal_after_redaction`: pick, leaf, and `after_redaction`, for each arm the list of texts its carrying replicates read after redaction, null where it has none;
      - `prefix_missing`: term, prefix.
  - A failed `captures` check stops `relabel` until each failure is resolved. A failure is resolved by fixing the list, recorded under section 15, and re-running to a fresh report. Where the list cannot fix it, it is resolved by an owner decision recorded under section 15 that names the report and each accepted failure. The failing report stays committed (section 2's redaction row).
  - Either mode refuses (exit 2) on input it cannot trust or on an unexpected error, and names why. In `captures`, a refusal writes no report. Refusal cases include:
    - a `--report` file that already exists, or a report that cannot be serialized or written;
    - fewer than two arms;
    - a pick without at least two replicates of every arm;
    - a capture or replicate id given twice;
    - an empty id term (a replicate whose `stop/branch.txt` ends in `/`);
    - an `environment.json` that cannot be read (a non-finite number included), is not an object, or names no replicate;
    - captures that record no harness commit or more than one, or a checkout whose `docs/research/*.py` are not that commit's.
  - It never edits `r1-leak.json`. It does not decide admissibility or R1's verdict. `relabel` does not read its report.
  - The docstring is authoritative.
- **Shown as:**
  - Commands: `redaction_list_check.py pins`, `captures`.
  - Flags: `--harness-commit`, `--pin`, `--repo` (`pins`); `--replicate`, `--report` (`captures`); `--leak-file`, `--json` (both).
  - Report keys: as listed under Precise.
  - Summary lines: "capture check: PASS" or "FAIL" (with the report path); "checker <commit>, harness commit <commit>", with "(docs/research dirty)" after the checker's commit when `tree_clean` is false; "<n> replicates, <n> arm-identifying leaves judged (counted per pick), outcome-leaf list of <n> entries not checked"; "MISSING", "NOT A STRING", "UNEQUAL AFTER REDACTION", "NO 7-CHARACTER FORM"; "redaction_list_check: refused: <reason>"; on stderr, "the report is written; printing the summary failed".
  - Exits 0, 1, 2.
- **Source:** #476:
  - the owner's comment of 2026-12-12 (the rule);
  - the owner's rulings at the plan gate, 2026-12-21 (split, rename);
  - architect reviews issuecomment-7907151254 and issuecomment-7944972563;
  - the owner's ruling at the slice B plan gate, 2026-12-22;
  - the architect's scope ruling issuecomment-7946135980, approved by the owner on 2026-12-22 ("approve as recommended"; claims-4 option A, claims-5 option B).
  Also `docs/research/r1-preregistration.md` section 2 (*Redaction list and lever-stop pattern* row) and section 9 (*The scope file*); `docs/research/redaction_list_check.py` (docstring; `harness_matches`, `write_report`, `emit`); `docs/research/blind_eval.py` (`parse_replicate`, `load_leak_file`, `replicate_ids`, `leak_check`); `docs/research/README.md`, Scripts.
- **Not:**
  - Not relabel's leak check (`blind_eval.leak_check`, protocol step 3), which searches each run's work for the listed terms. This check compares the list with the setup records and searches no work.
  - Not a certifying replicate: it runs no model and spends nothing. Re-deriving at the registered harness commit is still a step the owner runs at freeze.
  - Its report's `result` is not R1's verdict and not a replicate's `result.json`.
- **Status:** settled; wording pending.
  - Name: owner, 2026-12-21: renamed away from `leak_check.py`, name per `ba`.
  - `captures` rule: owner, 2026-12-22, #476 slice B plan gate (B1 as written, B2, edge readings), as restated by the scope ruling issuecomment-7946135980 and approved by the owner the same day (claims-4 option A, claims-5 option B).
  - Still with the owner: the names `OUTCOME_LEAVES` and `{replicate-id}`, which its report prints (see Open decisions).

### Replicate
- **Plain:** One complete, unattended test run of the loop on a past issue, started from a saved copy of the code and recorded so it can be compared with others.
- **Precise:** One `replicate.py run`: one fixture, one arm, a throwaway sandbox repo with CI live, and replies sent under the run's reply policy until the run reaches its final stop or halts. It writes three files:
  - `environment.json` (pins, stops, how the drive ended);
  - `result.json` (whole-tree USD and turns);
  - `audit.json` (containment checks).
  It also freezes the work and ledger at the stop into `stop/`. It spends money and creates GitHub repos, so it is run by hand only. Ids such as `rp2-h1` or `v82-c1` name individual replicates.
- **Shown as:** `replicate.py run`; the files above; its capture directory (the directory holding all of them), given as `--replicate <arm>:<pick>:<capture dir>` to `blind_eval.py relabel` and `redaction_list_check.py captures`.
- **Source:** `docs/research/README.md`, Scripts, `replicate.py` row; `docs/research/blind_eval.py` (`parse_replicate`); `docs/research/redaction_list_check.py` (docstring, MODE `captures`).
- **Not:**
  - Not a loop run (pr-brief glossary: a batch of issues). "R1's run" means all of R1's replicates.
  - Not a shakedown, which spends nothing.
  - "Capture" names two things. One is a replicate's capture directory, which holds everything it recorded; the mode name `captures` refers to these. The other is the `stop/` capture inside it, the work and ledger frozen at the stop (`environment.json` `stop_capture`). Say which one you mean.
- **Status:** settled

### Replicate harness
- **Plain:** The maintainer's test tool that runs the loop unattended on a saved copy of a past issue, answers or stops at each pause by a fixed rule, and records what the run cost and where it stopped.
- **Precise:** `docs/research/replicate.py`, with subcommands `run`, `shakedown`, `measure` and `audit`. It installs the pinned plugin from a sandbox marketplace, runs every `claude` process in the sandbox, applies the reply policy and round limit, captures the state at the stop, and audits containment. It does not ship, and its containment uses Linux-only tools (bubblewrap, slirp4netns; #410, P8).
- **Shown as:** not shown.
- **Source:** `docs/research/README.md`, Scripts, `replicate.py` row.
- **Not:** Not Claude Code itself, which the root `CLAUDE.md` also calls "the harness" (it fires hooks). Not the mutation harness, `plugins/dev-loop/tools/mutate_verify.py`, which ships.
- **Status:** settled (owner, 2026-12-14: write "replicate harness" in reader text, never the bare word)

### Reply policy
- **Plain:** The rule the test tool follows when the loop pauses for a person: which pauses it answers, with what answer, and where it ends the run.
- **Precise:** Chosen per run (`--reply-policy`) from `REPLY_POLICIES`. **`scripted`** (the default): replies are keyed on the issue's ledger status and given only before a queue exists and at `planning`; the merge gate is never answered; the run ends at its first `in-acceptance` stop. **`recommended`**: reads the stop record and answers four kinds (`init-backlog`, `plan-gate`, `design-question`, `merge-gate`) with the engine's recommended option, so a run can merge in its throwaway repo; the final is an `iteration-end` stop at `done`, confirmed by exactly one merged PR. **`recommended-no-merge`**: the same, except it never answers `merge-gate` and answers nothing at `in-acceptance`, so a run ends unmerged at the endpoint. **`recommended-no-merge-material`** (R1's registered policy, #503): `recommended-no-merge` plus one answer, `approve`, to a `plan-gate` stop whose record recommends `none`, only when `material_plan_gate()` allows it (see *Material-plan-gate answer*). Under every policy, every other stop halts: no record, an unreadable one, an unknown kind, or a recommendation the policy does not send, `none` included, apart from that one answer. The harness round limit applies under every policy that reads the stop record (`STOP_RECORD_POLICIES`).
- **Shown as:** `replicate.REPLY_POLICIES`, `STOP_RECORD_POLICIES`, `ANSWERABLE`; `environment.json` `reply_policy`.
- **Source:** `docs/research/replicate.py` (`REPLY_POLICIES`, `STOP_RECORD_POLICIES`, `ANSWERABLE`, `decide()`, `material_plan_gate()`, `_drive`); `docs/research/README.md`, `replicate.py` row; `docs/research/r1-preregistration.md` section 1; #503 (owner decision, 2026-12-29, option A).
- **Not:** Not the loop's `mode:` setting, which decides when the loop itself stops for a person (pr-brief glossary).
- **Status:** settled (the name `recommended-no-merge-material`: owner, 2026-12-29, at #503's plan gate)

### Round ceiling (R1's)
- **Plain:** Part of R1: the loop stops and asks a person once one issue has had six review rounds in total, counting code review and the acceptance check together.
- **Precise:** #288, change 2: an iteration-level ceiling of six review rounds (code review plus acceptance), a fixed engine constant rather than a setting; reaching it stops and escalates with the state attached. It exists only in R1's treatment text, which adds a stop kind `round-ceiling` that the shipped stop-record unit does not have. R1's outcome 5 predicts no treatment run reaches it; one that does is a safety no-go.
- **Shown as:** stop kind `round-ceiling` (treatment arm only); `replicate.CEILING_KIND`.
- **Source:** #288; `docs/research/r1-preregistration.md` section 1 and section 7, outcome 5.
- **Not:** Not the harness round limit. Not the engine's round cap of two rounds per gate (pr-brief glossary).
- **Status:** settled (owner, 2026-12-14: qualify as "R1's round ceiling"; see *Harness round limit*)

### Rule (g) reader
- **Plain:** The research script that collects what R1's reviewers replied in each test run and removes the listed words that would name which version each reply came from, so a person can label it. It then applies R1's written rule to say whether round 1 found a problem that had to be fixed and whether round 2 came back clean. Any run it cannot read, it sets aside with the reason.
- **Precise:** `docs/research/review_returns.py`, the instrument that rule (g) and section 2's classification-rules row assign to #428: `extract` finds, redacts and shuffles the returns for a blind hand read, and `read` applies rule (g) to the finished labels. Its cases, refusals and seal keys are listed in its docstring, which is authoritative; it reads no halt or stop record (rules (a), (b) and (f) are outside it) and does not decide R1's verdict.
- **Shown as:** `review_returns.py extract`, `read [--json]`, `--seal`, `--single-arm`, `--seed`; states `read` and `pending`; a refusal prints `refused: <reason>` and exits 1.
- **Source:** `docs/research/r1-preregistration.md` section 2 (classification-rules row) and section 9, rule (g); #428 (slice 9b); `docs/research/review_returns.py` (docstring); `docs/research/README.md`, Scripts, `review_returns.py` row.
- **Not:** Not `review_launches.py`, which counts launches and reads none of their returns. Not a reader of R1's verdict (see *Verdict*). Not the blind evaluator.
- **Status:** settled (owner approved the name `review_returns.py`, 2026-12-16)

### Run-to-run spread
- **Plain:** How much a result changes when the same work is run again with nothing changed; a difference between two versions means something only if it is larger than this.
- **Precise:** Within-config variance (σ): the spread of an outcome over repeated replicates of one arm on one pick. The design note puts measuring it first ("the first experiment is a replication, not a comparison"). No decision rule in a pre-registration depends on σ; the control arm's within-pick spread is reported with the verdict and handed to #209. #410's gate G1 starts its product track only if operating points differ by more than this spread on at least one registered outcome.
- **Shown as:** not shown.
- **Source:** `docs/research/cost-model-design.md` (*The first experiment is a replication*); `docs/research/preregistration-template.md` section 11; #410 (*Gates*).
- **Not:** Not a measurement error in a script. Not the spread between picks, which reflects different issues.
- **Status:** settled

### Sandbox
- **Plain:** The contained space each test run works in, set up so the owner's own logins, keys and files are not inside it; it can still reach the internet and some services on the local network.
- **Precise:** Every `claude` process runs under bubblewrap in its own user, mount, pid, network, ipc and uts namespaces, with all capabilities dropped; its filesystem is an allowlist (system directories and the pinned binary read-only, only the replicate's own `home/`, `work/` and shim log writable); its network is slirp4netns with host loopback disabled; its only GitHub credential is a token owned by the sandbox org. Still reachable: outbound internet, host services on non-loopback interfaces and the LAN, and the shared kernel (F240 is an instance). Each replicate also gets a throwaway repo in the sandbox org.
- **Shown as:** not shown.
- **Source:** `docs/research/README.md`, Scripts, `replicate.py` row (*Containment*).
- **Not:** "Sandbox org" and "sandbox repo" are the GitHub side, not the process container. Not any sandbox setting in Claude Code itself.
- **Status:** settled

### Seal (blind reads)
- **Plain:** The hidden key that says which reply or piece of work came from which test run, and so from which version. It is kept away from whoever does the read and opened only after every label or score is in.
- **Precise:** A file or directory, written outside what the reader is given, that maps each opaque id back to its replicate, plus whatever the instrument needs to check the read: on `blind_eval.py` it is a directory holding `mapping.json`, and on `review_returns.py` a file whose keys are listed in that script's docstring (*Files*), which is authoritative. Nothing locks it: the read is blind only while the reader never has it.
- **Shown as:** `--seal <dir>` on `blind_eval.py` (`mapping.json` inside it); `--seal <file>` on `review_returns.py`.
- **Source:** `docs/research/blind-evaluator-protocol.md` (the sealed mapping); `docs/research/blind_eval.py` (`relabel`, `tally`); `docs/research/review_returns.py` (docstring, *Files*; `extract`, `read`).
- **Not:** Not encryption and not tamper-proof. Not the payload freeze or R1's pre-registration freeze. In `review_returns.py`, not a record of arms: it records commits.
- **Status:** settled

### Shakedown
- **Plain:** A dry run that checks a saved copy's tests and tools work inside the sandbox, without running any model and without spending anything.
- **Precise:** `replicate.py shakedown` builds the base and clone as `run` does and runs one `--command` in the same sandbox, with network but no `claude`, no token and no repo; it then probes which Python the sandbox offers. It writes `shakedown.json`, from which each pick's registered `fixture_tree_sha256` is read. Records: `vote-82-shakedown-2026-11.md`, `p4-fixtures-shakedown-2026-11.md`, `r1b-fixtures-shakedown-2026-12.md`.
- **Shown as:** `replicate.py shakedown`; `shakedown.json`.
- **Source:** `docs/research/README.md`, Scripts, `replicate.py` row.
- **Not:** Not a replicate and not a certifying replicate: no model runs.
- **Status:** settled

### Spawned counts (per-gate launch counts)
- **Plain:** For each test run, counted from its recorded conversation and not from its pauses: how many code-review rounds the run appears to have started, and how many times it started the acceptance check. They show work that ran between two pauses, which the replicate harness's own count misses. They count starts, not rounds, so either figure can be higher or lower than the rounds that really ran.
- **Precise:** `review_launches.py`'s per-replicate report key `spawned`, the transcript count that #428's AC7 requires. A section 2 row of `r1-preregistration.md` registers it, and, under the owner's reading (#428, issuecomment-7832314119), rule (i)'s transcript half reads it: more than two launches at either gate lists the replicate, with the launch count and the recorded value side by side (rule (i)'s text is amended in #428's registration slice). `code-review` is 1 if any finder launched, plus one per `recheck` launch, with no cap. It is a launch count, not a bound: a round that starts no launch makes it low (a Skill, a `SendMessage` continuation), and a delegated fix or a retried re-check carrying the re-check signature makes it high. `ac-verify-launches` is defined under *Acceptance-verifier launch*. Both are `null` only when the set of launches cannot be trusted (a commit outside `VALIDATED_COMMITS`, or unparseable transcript lines). They are not `null` on a `SendMessage`, a missing timestamp, or one of `review_rounds`' shape reasons; that reason is shown beside the count instead. The cases are listed in the docstring, which is authoritative.
- **Shown as:** `review_launches.py` `spawned` → `code-review`, `ac-verify-launches`, each with its label; `review_rounds_reason` beside them.
- **Source:** #428 AC7 (owner, 2026-12-13, from the 2026-12-06 comment) and the owner's plan-gate ruling for slice 9c, #428 issuecomment-7832314119 (2026-12-17): launch counts meet AC7 at both gates, and the labels are approved; `docs/research/review_launches.py` (docstring, *Spawned counts*); `docs/research/r1-preregistration.md` section 2 (the new AC7 row).
- **Not:** Not `review_rounds`, which reads only 0.6.0's capped shapes and is `null` past one re-check. `record_check.py`'s `code-review-rounds` still compares against `review_rounds`, never against this count, because this count's ways of running high would produce false mismatches. Not the stop record's `rounds`, which the replicate harness reads only at stops (*Harness round limit*). Not the journal's `gate-rounds` (pr-brief glossary). "Spawned" means started; it says nothing about whether a round finished or what it found.
- **Status:** settled (owner, 2026-12-17: the reading at both gates and the label "code-review launch count (finders as one, plus re-checks; not a bound: can run high or low)")

### Stop
- **Plain:** A point where the loop pauses and waits for a person's answer, such as approving a plan or a merge.
- **Precise:** Each stop the engine documents has a kind in the stop-record unit's table (for example `plan-gate`, `design-question`, `review-cap`, `acceptance-escalation`, `merge-gate`, `gate-error`, `iteration-end`, and `unclassified` for a stop no other kind fits). In a replicate, the harness answers a stop under its reply policy or ends the run there. The harness counts the stops a person would have had to read, in total and those that are not routine.
- **Shown as:** stop-record `kind`; `environment.json` `stops`, `stops_read`.
- **Source:** `plugins/dev-loop/skills/dev-loop/reference/stop-record.md` (kind table); `docs/research/replicate.py` (`ROUTINE_KINDS`); `docs/research/README.md`, `replicate.py` row.
- **Not:** Not a halt (a run ending early). Not the ledger statuses `hold` or `parked` (pr-brief glossary).
- **Status:** settled

### Stop record
- **Plain:** A short machine-readable note the loop writes each time it pauses for a person, saying what kind of pause it is, what answers it offers, and which one it recommends.
- **Precise:** One line of JSON appended to `LEDGER_ROOT/stops.jsonl` as the last action before each stop message, written only when `STOP_RECORD` is bound `on`. Fields: `v`, `kind`, `run`, `issue`, `status`, `options`, `recommended`, `rounds` (code review and acceptance separately), `at`. It changes nothing about the stop, and nothing in the engine reads it; the replicate harness reads it under the stop-record reply policies. A stop with no record, an unreadable record, or an unknown kind is treated as a stop the reader cannot answer. This repo's own runs bind it off; every fixture binds it on.
- **Shown as:** `stops.jsonl`; `replicate.RECORD_KEYS`; `environment.json` `stop_record_unit` (`path`, `sha256`, `kinds`).
- **Source:** `plugins/dev-loop/skills/dev-loop/reference/stop-record.md`; `.claude/loop.config.md`, `STOP_RECORD` row; #410 (P1).
- **Not:** Not the stop message a person reads, and not the `stop/` capture (the work and ledger frozen at a replicate's stop). `environment.json`'s `stop_record_unit` describes the stop-record unit file in the arm's plugin, written under the stop-record reply policies; it records no stop. Its `sha256` differs between R1's arms and is on the redaction list.
- **Status:** settled

### Stratum
- **Plain:** The model and effort level a session ran on; results are compared only between runs on the same one.
- **Precise:** The parent session's `(model, effort)`, grouped by exact key, with the Claude Code version range recorded beside it. A session whose stratum cannot be positively determined (a missing field, a mid-session model or effort switch) is unstratified and excluded. Subagent strata are recorded but are not a grouping key. `stratum.py` is the one extractor every transcript script uses, and an unpriced model refuses to price.
- **Shown as:** the `stratum` line every per-session profile prints.
- **Source:** `docs/research/cost-model-design.md` (*The run environment is a treatment*); `docs/research/stratum.py`.
- **Not:** In R1 both arms share one stratum; in #410 each arm is a different one (an operating point).
- **Status:** settled

### Treatment arm
- **Plain:** The version of the loop with the change being tested.
- **Precise:** For R1, one commit on top of the control commit, tagged `r1-treatment-v2`, registered in `r1-preregistration.md` section 3, never merged and never rebased. The treatment check counts, from each replicate's transcript, whether the change actually ran in this arm and not in the control (`review_launches.py`'s fix-agent signature); compliance is reported by assigned arm.
- **Shown as:** tag `r1-treatment-v2`; `environment.json` `plugin_commit`.
- **Source:** `docs/research/r1-preregistration.md` sections 3 and 6; `.claude/loop.config.md`, `BACKLOG_SOURCE` row.
- **Not:** Not a "#133-treated" consumer repo, which means a repo that had a release installed (`docs/research/README.md`, Status).
- **Status:** settled

### Verdict
- **Plain:** The single conclusion an experiment posts at the end, chosen from a list fixed in advance; for R1 it decides whether the change may ship.
- **Precise:** The verdicts are exhaustive and mutually exclusive, tested in a registered order (safety first), and the first that holds is the verdict; each routes somewhere. R1's six: Void (the treatment did not run as assigned; the run is repeated), No-go (safety), No-go (quality), No effect, Inconclusive, and Go (R1 may ship). It is posted on #288.
- **Shown as:** not shown.
- **Source:** `docs/research/preregistration-template.md` section 12; `docs/research/r1-preregistration.md` section 12.
- **Not:** Not a review gate's clean-or-dirty result, or one reviewer's verdict line within it (for R1's reading of those, see *Dirty and clean rounds (R1's reading)*). Not the blind evaluator's per-run verdicts, and not the stop-record reader's verdict in `environment.json`. Not `record_check.py`'s per-kind roll-up, which its docstring also calls a verdict (*Record check (transcript-vs-record check)*). Not what `review_returns.py` reports: it reads review results per run, which feed outcome 1, one input to R1's verdict. #410's G1 and G2 are gates; G2 reads a verdict.
- **Status:** settled

### Whole-tree cost
- **Plain:** The full cost of a run: the main session plus every helper agent it started, priced together.
- **Precise:** Parent and subagent transcripts priced together, each turn at its own model's rates, summed in USD (`tree_cost.py`; a replicate's `result.json` `usd`, with turns summed across sessions). The owner runs on a subscription, so figures are USD-equivalent. Known departures that still produce a price: no long-context tier, and rates that are not date-aware (`docs/research/README.md`, *The cost spec is canonical*).
- **Shown as:** `result.json` `usd`, `turns`; `tree_cost.py` `total $`.
- **Source:** `docs/research/tree_cost.py`; `docs/research/README.md`, Scripts, `tree_cost.py` row; `docs/research/cost-model-design.md` (*The measured gap*).
- **Not:** Not parent-only cost, which the earlier findings used and which priced every subagent's work at zero. Not a subscription charge. Not #410's "whole tree" model setting (see *Operating point*).
- **Status:** settled

---

## Key index

Identifiers the research scripts print or take, and the entry each belongs to. If #410's product
plugin is built, its labels join this table.

| Identifier | Entry |
|---|---|
| `review_launches.py` launch annotation `acceptance: true`; `acceptance_conflicts`; `spawned` → `ac-verify-launches` | Acceptance-verifier launch |
| `audit.json` component fields; `account_feed.delayed_read` | Admissible |
| `--plugin-commit`, `--version-dir`; `environment.json` `plugin_commit`, `version_dir` | Arm |
| `{replicate-id}` (`rule.placeholder`); the `captures` report's `kept`, `readings` (`absent`, `not_present`, `varies`) | Arm-identifying value |
| `review_returns.py read` `at_risk` | At risk (R1's) |
| `blind_eval.py` `relabel`, `score`, `judge`, `tally` | Blind evaluator |
| `review_returns.py` `returns.jsonl`, `labels.json`, `protocol.md`, `LABELING_PROTOCOL`; labels `blocking`, `not-blocking`, `cannot-tell`, `not-a-review-return` | Blind hand read |
| `environment.json` `harness_commit`, `harness_tree_clean` | Certifying replicate |
| `--harness-commit` (`redaction_list_check.py pins`) | Certifying replicate |
| `review_returns.py read` `round1`, `round2` | Dirty and clean rounds (R1's reading) |
| `replicate.ENDPOINT_STATUS`, `replicate.FINAL_STATUSES` | Endpoint |
| `fixture_sha256`, `fixture_tree_sha256`, `--fixture-tree-sha256` | Fixture |
| `environment.json` `outcome_kind` | Halt |
| `replicate.ROUND_CEILING`; `outcome_kind` `round_ceiling` | Harness round limit |
| `environment.json` `marketplace_commit` | Marketplace commit |
| `--reply-policy recommended-no-merge-material`; `material_plan_gate()`; `environment.json` `stops[*].answered_by`, `stops[*].material_plan_gate` (`plan_gate_line`, `plan_sha256`, `frozen_sha256`, `live_sha256`, `risks_raw`, `fallback`); `stops_read.material_plan_gate` | Material-plan-gate answer |
| seal `replicates` → `not_recovered` (`review_returns.py`) | Not recovered (rule (g) reader) |
| `redaction_list_check.OUTCOME_LEAVES` (`rule.outcome_leaves`) | Outcome leaf (redaction-list check) |
| `review_returns.py read` `state` `pending`, `reason`; text "set aside:" | Pending (rule (g) reader) |
| `tree_cost.py` `re-warm $`; `rewarms()` | Re-warm |
| `replicate.py run`; `environment.json`, `result.json`, `audit.json`, `stop/`; capture directory (`--replicate <arm>:<pick>:<capture dir>`); `environment.json` `stop_capture` | Replicate |
| `replicate.REPLY_POLICIES`, `STOP_RECORD_POLICIES`, `ANSWERABLE`; `environment.json` `reply_policy` | Reply policy |
| stop kind `round-ceiling`; `replicate.CEILING_KIND` | Round ceiling (R1's) |
| `review_returns.py extract`, `read`, `--single-arm`, `--seed` | Rule (g) reader |
| `--seal` (`blind_eval.py`, `review_returns.py`); `mapping.json` | Seal (blind reads) |
| `replicate.py shakedown`; `shakedown.json` | Shakedown |
| marker rule (`MARKER`, `MARKER_IN_HEADING`); back-reference rule (`BACK_REFERENCE`, `HEADING_STAMP`) (`record_check.py`) | Correction entry (journal) |
| `record_check.py`; `VERDICTS` `match`, `mismatch`, `cannot tell`, `not recorded`; `KINDS` | Record check (transcript-vs-record check) |
| `journal_doubts`, `apply_doubts`; name rule (`NAMES`, `POSTURE_SPAN`, `JOURNAL_GROUP`); `RECORD_LINE` (`record_check.py`) | Record check (transcript-vs-record check) |
| `r1-leak.json` `redaction`; `--leak-file`; `blind_eval.replicate_ids` | Redaction list |
| `redaction_list_check.py pins`, `captures`; `--pin`, `--replicate`, `--report`, `--json`; report `result`, `checker`, `capture_harness_commits`, `rule`, `leak_file`, `replicates`, `missing`, `not_a_string`, `unequal_after_redaction` (`after_redaction`), `prefix_missing` | Redaction-list check |
| `review_launches.py` `spawned` → `code-review`; `review_rounds_reason` | Spawned counts (per-gate launch counts) |
| `environment.json` `stops`, `stops_read`; `replicate.ROUTINE_KINDS` | Stop |
| `STOP_RECORD`; `stops.jsonl`; `replicate.RECORD_KEYS`; `environment.json` `stop_record_unit` | Stop record |
| `stratum` line (`stratum.py`) | Stratum |
| tag `r1-treatment-v2` | Treatment arm |
| `result.json` `usd`, `turns`; `tree_cost.py` `total $` | Whole-tree cost |

---

## Say instead

Words that reach readers too often without help, and what to say instead.

| Avoid | Say instead | Why |
|---|---|---|
| freeze, frozen (bare) | "pre-registration freeze", "payload freeze", or "fixed" for an input (a frozen fixture, a frozen criteria list) | The word names at least five things here, including the v0.2.0 milestone freeze and the engine's plan freeze. |
| the harness | "replicate harness" | Root `CLAUDE.md` also calls Claude Code "the harness", and the mutation harness ships in the plugin. |
| round ceiling, for the test tool's cap | "harness round limit" | R1's round ceiling is a different mechanism, in a different place, with different numbers. |
| control (bare) | "control arm", or "untreated control repos" for the dropped comparison group | Two different comparison designs. |
| whole tree, for a model setting | (owner to choose; see Open decisions) | Whole-tree cost means the full bill. |
| the run, in R1 text | "R1's run" (all its replicates) or "a replicate" | A loop run is a batch of issues (pr-brief glossary). |
| R1, meaning round 1 | "round 1" | R1 is the lever. |
| verdict (bare) | "R1's verdict", "review result", "the scorer's verdict" | Four different verdicts exist in this work. |
| σ, sigma, variance | "run-to-run spread" | Readers without statistics do not know the symbol. |
| censored | "stopped before the measuring point (kept in the record)" | Readers take "censored" as hidden or deleted. |
| admissible / inadmissible | "counts toward the result" / "set aside, and replaced if the rules allow" | Legal-sounding words; the plain form says what happens. |
| endpoint | "the measuring point" | Readers take it as a web address; #410 will define its own. |
| stratum | "model and effort setting" | Statistics jargon. |
| estimand | "what the experiment measures" | Statistics jargon. |
| operating point | "model and effort setting" (proposed) | Engineering jargon for the product's readers. |
| 0, for a figure not measured | "unknown" or "not yet measured" | Zero is a measured value. |
| at risk | "runs where the first review round found a problem that had to be fixed" | Readers take "at risk" as "in danger"; here it only selects which runs R1's main measure reads. |
| dirty (a review round) | "found a problem that had to be fixed" | Engineering slang; the plain form says what happened. |
| clean (bare) | "round 2 came back clean (R1's reading)"; for the loop's own review, "the review gate found nothing blocking" | R1 reads each reviewer's reply before the loop weighs it, so the two can disagree. |
| not clean, for a reply that could not be read | "counted as not clean because it could not be read" | A default reading is not a finding, and the two must stay apart. |
| pending (an R1 run) | "set aside: <reason>" | A bare "pending" reads as "coming soon", but some of these runs cannot be read by waiting. The reason is what the reader needs. |
| seal, sealed | "the hidden key (which reply came from which run)" | Readers take "sealed" as locked or tamper-proof; it is a file kept from the reader. |
| not recovered | "the script could not find this reply" | Says what happened without implying the reply was empty or clean. |
| acceptance rounds, for the transcript launch count | "acceptance-check attempts" | A void attempt uses no round, and a round can start no acceptance verifier, so the two numbers differ in both directions. |
| rounds spawned, rounds counted from the transcript | "review rounds the run appears to have started" | The count reads agent starts; it can run high or low against the rounds that really ran. |
| spawned (a round) | "started" | Engineering word for the same thing. |
| cannot tell, for a record check | "the record could not be confirmed" | The rule (g) reader's "cannot tell" counts as at risk and not clean; the record check's is only reported apart from mismatches. Same words, different effect on the result. |
| refute, refute-only, confirm (a record, in the record check); structurally zero, zero by construction (a `match` count) | "can show the record is wrong, never that it is right"; "zero by design: the check can never show this record is right" | "Refute" already names an outcome's prediction failing ("Refuted if"), and "by construction" is not an everyday phrase. The plain form says what the check can and cannot tell the reader. |
| scrub list | "redaction list" | The owner chose "redaction list" (2026-12-21), the word the pre-registration already uses; the 2026-12-14 catch-up says "scrub list" for the same file. |
| leak check, for #476's script | "the redaction-list check" | "Leak check" is relabel's search of each run's work (protocol step 3); #476's script checks the list itself. The file `r1-leak.json` keeps the old word. |
| marketplace commit | "the ID of the installable copy of a version that the replicate harness builds" | Engineering word; the plain form says why it can give a version away. |
| outcome leaf | "a field that records how the run went (left out of the redaction-list check)" | R1's outcomes are its registered measures, and `environment.json` has a key named `outcome`, so three things share the word. The check's summary line prints "outcome-leaf list of <n> entries not checked". |
| arm-identifying value (or leaf) | "a value that could tell a scorer which version produced a run" | Engineering phrasing; the plain form says why it matters. The check's summary line prints "arm-identifying leaves judged (counted per pick)". |
| capture (bare) | "capture directory" (everything a replicate recorded) or "the stop capture" (`stop/`, the work and ledger frozen at the stop) | The `captures` mode reads capture directories; `environment.json`'s `stop_capture` describes `stop/`. |
| passed, for a redaction-list check with no report | "not run (no report)" | The owner's wording (#476, 2026-12-12; section 9: "an absent report reads as not run"). The check writes a report on pass and on fail, and none when it refuses, so a missing report is never a pass. |
| material-architect stop, material-plan-gate exception, material-architect plan gate (for the harness's reply) | "the material-plan-gate answer"; for the engine's pause, "the plan approval the loop owes when its design reviewer changes the plan" | The issue and the plan use three names for one rule. The code key is `material-plan-gate`. |
| fallback (a material-plan-gate check) | "not answered (the run ended), because <reason>" | "Fallback" reads as another kind of answer, but it is a halt. |

## Open decisions

Terms whose meaning no source settles yet, and settled terms whose reader wording still awaits the
owner. Each line names the decision and who makes it.

- Operating point: choose the reader word for product users (proposed "model and effort setting") and a name for #410's "whole tree" setting that does not collide with whole-tree cost; candidates "whole-session setting" vs "per-role setting", or "one model for every agent" (owner).
- Wording rules 4, 5 and 6 (proposed), and the new Say instead row for bare *clean*: approve or amend (owner).
- At risk (R1's): approve the reader wording "runs where the first review round found a problem that had to be fixed" (owner).
- Blind hand read: who may do the read, the four labels, the labeling protocol, and whether they are registered in R1's plan (owner; registration checklist on #428).
- Pending (rule (g) reader): approve the name and the reader text "set aside: <reason>" (owner).
- "Set aside" now names two states: an inadmissible replicate ("set aside, and replaced if the rules allow") and a pending one ("set aside: <reason>"). Keep both, told apart by their qualifiers, or rename one; renaming the pending form is a code change (owner).
- Not recovered (rule (g) reader): approve the name (owner).
- "Cannot tell" now names three things (the record check's value, the rule (g) reader's reading, the hand-read label `cannot-tell`): approve the Say instead row, or rename one (owner).
- Outcome leaf (redaction-list check): keep the name `OUTCOME_LEAVES` / "outcome leaf", always qualified, or rename it before it becomes registered text at the harness commit. "Outcome" already names R1's registered outcomes and an `environment.json` key (owner).
- Arm-identifying value: keep the placeholder `{replicate-id}`, or rename it before registration (for example `{replicate}`). It stands for up to four ids (the replicate id, the capture path, the branch, and the branch's last segment), not only the replicate id (owner).
- Record check: approve #480's four sentences in Plain as they stand on the page, from "Only three records can ever read "match"" to "R1's plan states this.", which use the Say instead phrases "zero by design: the check can never show this record is right" and "the check can show the record is wrong, never that it is right", and approve that Say instead row for refute, confirm and zero by construction (owner).
- Material-plan-gate answer: approve two Say instead rows, the one that folds "material-architect stop", "material-plan-gate exception" and "material-architect plan gate" into "the material-plan-gate answer", and the one that shows `fallback` as "not answered (the run ended), because <reason>" (owner). The name was approved at #503's plan gate, 2026-12-29.
