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
   Rule (g) keeps "cannot tell" apart from "not clean", and `review_returns.py` keeps both apart
   from pending, for the same reason.

---

## Terms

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

### At risk (R1's)
- **Plain:** A test run whose first review round found a problem that had to be fixed, or whose reply could not be read (which counts the same way), unless the run stopped for good at a design question in that round. R1's main measure looks only at these runs.
- **Precise:** `r1-preregistration.md` section 7: a replicate is at risk when its first code-review round returned a BLOCKING finding and it did not halt at a round-1 design-question stop. Section 9 adds two default-deny readings:
  - A review halt not positively shown to be a round-1 design-question halt counts as at risk and not clean.
  - Under rule (g), a return whose class cannot be read counts as at risk.

  Rule (f) decides the design-question exclusion from the stop record, never from the stop-type judge. A design question the replicate harness answered is not a halt, so that run stays at risk. Outcome 1 reads every at-risk replicate, whatever its halt kind (rule (k)). A pick is informative when both arms have at least one. `review_returns.py read` reports `at_risk` from rule (g) and its cannot-tell default only, and only for a replicate in state `read`: `false` when round 1 is not dirty, otherwise `true`. A round 1 that reads cannot tell is at risk. A pending replicate gets no `at_risk` and counts in no share (*Pending (rule (g) reader)*). The script reads no stop record, so its `at_risk` holds unless rule (f) shows a round-1 design-question halt.
- **Shown as:** `review_returns.py read` field `at_risk` (`true`, `false`; `null` when pending); in the text output, "at risk yes" or "at risk no".
- **Source:** `docs/research/r1-preregistration.md` section 7 (opening) and section 9 (opening; rules (f), (g) and (k)); `docs/research/review_returns.py` (`read`).
- **Not:** Not a run in danger, and not a risky change (pr-brief glossary, *Auto-merge*). Not the same as "round 1 dirty": a run whose dirty round 1 halted at a round-1 design question is not at risk.
- **Status:** settled; wording pending (reader text says "runs where the first review round found a problem that had to be fixed" instead of "at risk"; the owner approves)

### Blind evaluator
- **Plain:** An AI scorer that rates the finished work against the issue's requirements without being told which version produced it.
- **Precise:** `docs/research/blind-evaluator-protocol.md`, built as `docs/research/blind_eval.py` (`relabel`, `score`, `judge`, `tally`). `relabel` gives each replicate an opaque id, withholds the ledger, transcripts, `environment.json`, `audit.json` and branch name, and searches the inputs for a registered list of strings only one arm can produce; a hit is scored apart as unblinded. Part 1 scores the committed diff at the stop (`stop/diff.patch`) against the pick's frozen criteria list, for replicates that reached the endpoint only. Part 2 is the stop-type judge: what kind of stop the run ended at. It runs after the last replicate, before any comparison between arms. Its model and effort are registered per experiment (R1's are in its section 7; #410 chose Fable for its own runs). Blinding has stated limits: a stop the change itself adds names its arm, and so may a diff the change shaped.
- **Shown as:** not shown; `blind_eval.py` subcommands.
- **Source:** `docs/research/blind-evaluator-protocol.md`; `docs/research/r1-preregistration.md` section 7 (*Blind evaluator and stop-type judge — registered*).
- **Not:** Not the loop's own code review, and not a person. The blind hand read of R1's review replies is done by a person (see *Blind hand read*).
- **Status:** settled

### Blind hand read
- **Plain:** A person reads each reviewer's reply and records the call the reviewer made: whether it reported a problem that had to be fixed. The person copies the reviewer's call and never judges the problem themselves. They see only the reply, with anything that names the version removed, and a short written guide for the hard cases. So the label cannot lean toward either version.
- **Precise:** This comes from the owner-routed comment of 2026-12-12 on #428: extract the returns with the arm removed, and classify them blind where feasible.

  `review_returns.py extract` writes three files under `--out` and a seal outside it:
  - `returns.jsonl`: one line per recovered reply, with an opaque id and the redacted text only. Replies from every replicate in the batch are shuffled together under a random seed that is recorded only in the seal.
  - `labels.json`: each id unset (`null`), plus the sha256 of `returns.jsonl` and of the labeling protocol.
  - `protocol.md`: the labeling protocol.
  - the seal, at `--seal` (see *Seal (blind reads)*).

  Redaction runs `blind_eval.leak_check` with the leak file's terms (R1's is `r1-leak.json`), plus the replicate id, its directory, its project directory's name, and the treatment's mandate literals (matched across line breaks). It also removes text that the leak file's lever-stop pattern matches. Matches become `[REDACTED]` and are counted per reply in the seal.

  `extract` refuses a batch with fewer than two distinct `plugin_commit` values unless `--single-arm` is passed, because shuffling one commit's replies hides nothing. It counts values only. It does not check that they are R1's two arms. Per-commit counts appear only in the seal.

  The labeling protocol is `LABELING_PROTOCOL` in the script, which `extract` writes out as `protocol.md`. The protocol is the authority; this summary is not. A label copies the class the reply itself gives and never judges a finding's severity (owner, 2026-12-16). The protocol's rules settle the hard cases:
  - a class given to an item wins over a summary line that contradicts it;
  - an item marked BLOCKING counts, whatever reason it gives ("cannot tell, therefore BLOCKING");
  - a re-check that reports every earlier finding discharged and no new finding is not blocking;
  - `cannot-tell` is only for a reply from which no class can be read, never for disagreeing with the class it gives.

  A review return is a verdict on the change. A fix report, a ruling or an acceptance verdict is not.

  The reader gives each id one of four labels: `blocking`, `not-blocking`, `cannot-tell` or `not-a-review-return`. `read` gives no reading while any label is unset or is not one of the four.

  Extraction covers every finder and re-check launch, and every unclassified launch after the first finder (owner ruling, 2026-12-14). It skips launches the script classed `fix_agent`. A reply the script could not find gets no id and has no text to label (*Not recovered (rule (g) reader)*).

  The blinding has limits. The leak terms were registered for diffs and stop messages. Wording they do not list, such as a paraphrase of the mandate or a fix agent's report, can still name a reply's arm.
- **Shown as:** `returns.jsonl`, `labels.json`, `protocol.md` (from `LABELING_PROTOCOL`), the seal (`--seal`); the four label values above.
- **Source:** #428, comment of 2026-12-12 (issuecomment-7649200064), and the owner rulings of 2026-12-14 (extraction scope) and 2026-12-16 (transcribe, never re-judge); `docs/research/r1-preregistration.md` section 9, rule (g); `docs/research/review_returns.py` (docstring; `LABELING_PROTOCOL`); `docs/research/blind_eval.py` (`leak_check`).
- **Not:** Not the blind evaluator, which is an AI scorer of finished work. This is a person labeling single review replies. Not a fresh review: the person records the reviewer's class and never re-judges it. Not a keyword match: the script ships no classifier and shows the reader no suggested label.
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
- **Shown as:** `environment.json` `harness_commit`, `harness_tree_clean`.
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

### Dirty and clean rounds (R1's reading)
- **Plain:** A review round is "dirty" when a reviewer reported at least one problem that had to be fixed, and "clean" when no reviewer did. R1's main measure asks how often round 2 comes back clean after round 1 was dirty.
- **Precise:** This is rule (g) of `r1-preregistration.md` section 9.

  The returns that count are each round-1 finder's and the round-2 re-checker's. They are located by `review_launches.py`'s `tool_use_id`: the launch's `tool_result`, or, for a launch that ran in the background, its task notification.

  A return is dirty when it reports at least one finding classed BLOCKING. Round 1 is dirty when any of its returns is, even if another finder's return cannot be read. Round 1 reads cannot tell only when no return is BLOCKING and at least one cannot be read. Round 2 is clean when its return is not dirty.

  Every default falls on the not-clean side:
  - A return whose class cannot be read reads at risk and not clean. This covers a reply labeled `cannot-tell` and a reply not recovered.
  - No round-2 return reads not clean.
  - Round 1 dirty, one review round counted and no halt reads unreadable until its unclassified launches are checked by hand, never "no round 2".

  `review_returns.py` reads no halts, so it cannot tell the last two cases apart. It shows every run whose round 1 is dirty or cannot tell, and that has no re-check launch, as pending. The "no round-2 return" default therefore never fires in it.

  The journal's `- Code-review:` line is a cross-check only. R1 reads what each finder itself returned, labeled by a person who copies the class the reply gives (*Blind hand read*), not what the loop then did with it.
- **Shown as:** `review_returns.py read` fields `round1` (`dirty`, `not dirty`, `cannot tell`) and `round2` (`clean`, `not clean`, `cannot tell`, or `n/a` when round 1 is `not dirty`); in the text output, "round 1 <value>, round 2 <value>". A pending replicate has neither (`null`).
- **Source:** `docs/research/r1-preregistration.md` section 7 (opening; outcome 1) and section 9, rule (g); #428, comment of 2026-12-12; `docs/research/review_returns.py` (`read`).
- **Not:** Not the loop's own clean-or-dirty result for a gate (pr-brief glossary, *Round cap*, *Fresh re-check*). R1 reads each finder's return before the loop weighs it, so the two need not agree. Not `harness_tree_clean`, which checks that the replicate harness's checkout has no uncommitted changes. "Not clean" and "cannot tell" are different readings with the same effect on outcome 1, and reader text keeps them apart. Neither is *Pending (rule (g) reader)*, which gives a run no reading at all and keeps it out of every count.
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
- **Precise:** Applies under the two stop-record reply policies only. At a readable stop record with a non-null issue (other than `iteration-end`), if code-review plus acceptance rounds exceed six at a `merge-gate` stop or five at any other stop, the harness sends nothing and ends the replicate `round_ceiling`, answerable stop or not; an engine `round-ceiling` stop ends it the same way whatever its counts. The harness reads rounds only at stops, so rounds can run past the limit between two stops, and they are paid for. The six comes from R1's ceiling (#410, P2).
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

### Not recovered (rule (g) reader)
- **Plain:** The script could not find a reviewer's reply, or found it in a form it cannot trust, so there is nothing for the person to label. That reply counts as "could not be read", never as a reply that found no problems. If the missing reply might not have been a review at all, the whole run is set aside instead.
- **Precise:** This is a per-reply state from `review_returns.py extract`, and it is default-deny. A reply is not recovered when any of these holds:
  - a line in the replicate's parent transcripts cannot be parsed (a torn line can hold the return), which makes every reply in that replicate not recovered;
  - for a launch whose `tool_result` record says `isAsync` is literally `false`: more than one `tool_result` for the launch, a `tool_result` that is an error, or one that is not readable text;
  - otherwise: no task notification names the launch; a notification's `<status>` is not `completed`; its `<result>` is missing, empty or appears more than once; or more than one notification matches and their `<result>` texts differ.

  The "Async agent launched" stub is never read as the return. A not-recovered reply gets no opaque id and is not in `returns.jsonl`. In `read`, a not-recovered finder or re-check counts like a `cannot-tell` label: cannot tell, so at risk and not clean (rule (g)'s "a return whose class cannot be read"). A not-recovered unclassified launch makes its replicate pending, because whether it was a review return is unknown.
- **Shown as:** the seal's per-replicate `not_recovered` list (each with `tool_use_id`, `kind` and the reason); `extract`'s closing line, "<n> not recovered (listed in the seal)".
- **Source:** `docs/research/r1-preregistration.md` section 9, rule (g); `docs/research/review_returns.py` (docstring, *Where the return is*; `locate`).
- **Not:** Not a `cannot-tell` label, which means a person read the reply and could not find a class. The cause differs and, for a finder or re-check, the effect is the same. Not *Pending (rule (g) reader)*, which is a whole run's state: an unrecovered finder or re-check reply does not make a run pending, though an unrecovered unclassified launch does. Not rule (g)'s "unreadable", which is also a whole run's state.
- **Status:** settled; wording pending (the owner approves the name)

### Operating point
- **Plain:** One choice of Claude model and effort level for the whole session, with every helper agent using the same; #410 measures several on cost and quality to show which fits which kind of work.
- **Precise:** In #410's design an arm sets the parent model and effort, and every subagent inherits them (`MODEL_TIERS` all `inherit`); #410 calls this "whole tree". The grid is `opus` and `sonnet`, each at `medium` and `high`. Effort labels are not calibrated to the same budget across models, so the result is a set of points on a cost-and-quality plane, never split into a model effect and an effort effect. Fable runs, if any, are descriptive only and never part of the grid; Haiku is not viable as a parent. Per-role settings come later, one role at a time (#281).
- **Shown as:** not shown. #410's planned product plugin would be its first reader-facing surface.
- **Source:** #410 (*The design, as settled 2026-11-28*).
- **Not:** Not a stratum used for grouping, although each operating point is one stratum. #410's "whole tree" (every agent on one model) is not whole-tree cost (the full bill of a run). Not a per-role `MODEL_TIERS` row.
- **Status:** settled; wording pending (the reader word for product users, proposed "model and effort setting"; and a name for #410's "whole tree" setting that does not collide with whole-tree cost)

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
- **Not:** Not the pre-registration freeze. Not the 2026-08-15 freeze of the v0.2.0 milestone (root `CLAUDE.md`, scope brake), and not the engine's plan freeze at step 4.
- **Status:** settled

### Pending (rule (g) reader)
- **Plain:** A test run the rules cannot read yet. It is set aside with the reason and counted in no share, neither for nor against either version. Some of these runs need a person to check them by hand, some wait until each version's commit has been checked, and some cannot be read at all.
- **Precise:** This is the per-replicate state `review_returns.py read` gives instead of a reading (`state` is `read` or `pending`). It covers rule (g)'s "unreadable" and every other case the script cannot read. A replicate is pending when any of these holds:
  - `review_rounds` is null, for a structural reason or because its `plugin_commit` is not in `review_launches.VALIDATED_COMMITS`. It carries `review_launches`' reason, so both of R1's arm commits read pending until they are validated.
  - A launch the script counted as a finder or re-check is labeled `not-a-review-return` (a delegated fix the signatures miscounted).
  - An unclassified launch is labeled `blocking`, `not-blocking` or `cannot-tell`, or its reply was not recovered, so whether it is a review return is unknown. An unclassified launch labeled `not-a-review-return` is consistent and changes nothing.
  - The script found no finder launch, recovered or not.
  - It found more than one re-check launch.
  - Round 1 is dirty or cannot tell, and there is no re-check launch. Rule (g) reads that as unreadable when no halt is shown, and as not clean after a halt. The script reads no halt.

  A pending replicate gets no `round1`, `round2` or `at_risk`, and counts in no share. Where the result of an owed hand read would be recorded is deferred to R1's registration (owner, 2026-12-16).
- **Shown as:** `review_returns.py read`: `state` `pending` with its `reason` (`--json`); the text line "<replicate>: set aside: <reason>"; the summary's `state=pending` count.
- **Source:** `docs/research/r1-preregistration.md` section 9, rule (g) ("unreadable"); `docs/research/review_returns.py` (`rule_g`, `render`).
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

### Replicate
- **Plain:** One complete, unattended test run of the loop on a past issue, started from a saved copy of the code and recorded so it can be compared with others.
- **Precise:** One `replicate.py run`: one fixture, one arm, a throwaway sandbox repo with CI live, and replies sent under the run's reply policy until the run reaches its final stop or halts. It writes `environment.json` (pins, stops, how the drive ended), `result.json` (whole-tree USD and turns) and `audit.json` (containment checks), and freezes the work and ledger at the stop into `stop/`. It spends money and creates GitHub repos, so it is run by hand only. Ids such as `rp2-h1` or `v82-c1` name individual replicates.
- **Shown as:** `replicate.py run`; the files above.
- **Source:** `docs/research/README.md`, Scripts, `replicate.py` row.
- **Not:** Not a loop run (pr-brief glossary: a batch of issues). "R1's run" means all of R1's replicates. Not a shakedown, which spends nothing.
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
- **Precise:** One of three, chosen per run (`--reply-policy`). **`scripted`** (the default): replies are keyed on the issue's ledger status and given only before a queue exists and at `planning`; the merge gate is never answered; the run ends at its first `in-acceptance` stop. **`recommended`**: reads the stop record and answers four kinds (`init-backlog`, `plan-gate`, `design-question`, `merge-gate`) with the engine's recommended option, so a run can merge in its throwaway repo; the final is an `iteration-end` stop at `done`, confirmed by exactly one merged PR. **`recommended-no-merge`** (R1's registered policy): the same, except it never answers `merge-gate` and answers nothing at `in-acceptance`, so a run ends unmerged at the endpoint. Under all three, every other stop halts: no record, an unreadable one, an unknown kind, or no recommended option. The harness round limit applies under the last two.
- **Shown as:** `replicate.REPLY_POLICIES`, `STOP_RECORD_POLICIES`, `ANSWERABLE`; `environment.json` `reply_policy`.
- **Source:** `docs/research/replicate.py` (`REPLY_POLICIES`, `ANSWERABLE`, `decide()`); `docs/research/README.md`, `replicate.py` row; `docs/research/r1-preregistration.md` section 1.
- **Not:** Not the loop's `mode:` setting, which decides when the loop itself stops for a person (pr-brief glossary).
- **Status:** settled

### Round ceiling (R1's)
- **Plain:** Part of R1: the loop stops and asks a person once one issue has had six review rounds in total, counting code review and the acceptance check together.
- **Precise:** #288, change 2: an iteration-level ceiling of six review rounds (code review plus acceptance), a fixed engine constant rather than a setting; reaching it stops and escalates with the state attached. It exists only in R1's treatment text, which adds a stop kind `round-ceiling` that the shipped stop-record unit does not have. R1's outcome 5 predicts no treatment run reaches it; one that does is a safety no-go.
- **Shown as:** stop kind `round-ceiling` (treatment arm only); `replicate.CEILING_KIND`.
- **Source:** #288; `docs/research/r1-preregistration.md` section 1 and section 7, outcome 5.
- **Not:** Not the harness round limit. Not the engine's round cap of two rounds per gate (pr-brief glossary).
- **Status:** settled (owner, 2026-12-14: qualify as "R1's round ceiling"; see *Harness round limit*)

### Rule (g) reader
- **Plain:** The research script that collects what R1's reviewers replied in each test run and hides which version each reply came from, so a person can label it. It then applies R1's written rule to say whether round 1 found a problem that had to be fixed and whether round 2 came back clean. Any run it cannot read, it sets aside with the reason.
- **Precise:** `docs/research/review_returns.py` (stdlib only; imports `review_launches`, `blind_eval` and `record_check`). It is the instrument that rule (g) and section 2's classification-rules row assign to #428. #428's plan calls it `verdict_reader.py`, its working name.
  - **`extract`** takes replicate directories, `--leak-file`, `--out` and `--seal`, plus `--single-arm` for a one-commit batch and `--seed` for tests and reproduction. Launch kinds and `review_rounds` come from `review_launches`, counting the parent's launches only. Each return is located by `tool_use_id`. It is the `tool_result` only when that record's `toolUseResult.isAsync` is literally `false`. Otherwise it is the `<result>` of the parent's task notification whose `<tool-use-id>` matches. It is never the "Async agent launched" stub, and never the same text replayed in another record type. Anything the script cannot trust is *Not recovered*. It then blinds the returns (*Blind hand read*, *Seal (blind reads)*). It blinds a batch whole or not at all. It refuses when any replicate cannot be read, a replicate is named twice, `--out` is not empty, or the seal already exists or lies inside `--out`.
  - **`read`** takes `--seal` and `--labels`, with `--json` optional. It refuses when a sha256 does not match, an id is missing, extra or unknown, or a label is unset or not one of the four. Otherwise it gives each replicate the state `read`, with `round1`, `round2` and `at_risk`, or `pending`, with a reason, plus a summary counting each value. It reads no halt and no stop record: rules (a), (b) and (f) are outside it.

  It does not decide R1's verdict. Its readings close no row of R1's plan by themselves; the registration checklist on #428 does.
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
- **Precise:** It is written outside the directory the reader is given, and it maps each opaque id back to its replicate, plus whatever the instrument needs to check the read. It means the same thing in both instruments, but its form differs:
  - **`blind_eval.py`:** `--seal` is a directory, and the mapping is `mapping.json` inside it (per opaque id: the replicate id, its arm and the leak check's hits, among others). `relabel` prints the mapping's sha256, and `tally` refuses to open the seal until every expected verdict exists (`blind-evaluator-protocol.md`).
  - **`review_returns.py`:** `--seal` is a file. It must lie outside `--out` and must not already exist. Its keys are:
    - `seed`: the shuffle seed;
    - `returns_sha256` and `protocol_sha256`;
    - `plugin_commits`: how many replicates carry each distinct `plugin_commit` value. This is a count per commit, not per arm;
    - `replicates`: per replicate, its `plugin_commit`, `review_rounds`, `review_rounds_reason` and `not_recovered` list;
    - `items`: per opaque id, its `replicate`, `tool_use_id`, `kind` and `leak_hits`.

    Only recovered replies have an opaque id. `read` refuses, exits non-zero and gives no reading in any of these cases:
    - either sha256 differs from the labels file's;
    - the labeling protocol differs from the script's own;
    - an id is missing, extra or unknown;
    - a label is unset or not one of the four.

  The sha256 values tie the labels to the exact returns and protocol. Nothing locks the seal: the read is blind only while the reader never has it.
- **Shown as:** `--seal <dir>` on `blind_eval.py` (`mapping.json` inside it); `--seal <file>` on `review_returns.py`.
- **Source:** `docs/research/blind-evaluator-protocol.md` (the sealed mapping); `docs/research/blind_eval.py` (docstring; `relabel`, `tally`); `docs/research/review_returns.py` (docstring, *Files*; `extract`, `read`).
- **Not:** Not encryption and not tamper-proof. Not the payload freeze or R1's pre-registration freeze. In `review_returns.py`, not a record of arms: it records commits.
- **Status:** settled

### Shakedown
- **Plain:** A dry run that checks a saved copy's tests and tools work inside the sandbox, without running any model and without spending anything.
- **Precise:** `replicate.py shakedown` builds the base and clone as `run` does and runs one `--command` in the same sandbox, with network but no `claude`, no token and no repo; it then probes which Python the sandbox offers. It writes `shakedown.json`, from which each pick's registered `fixture_tree_sha256` is read. Records: `vote-82-shakedown-2026-11.md`, `p4-fixtures-shakedown-2026-11.md`, `r1b-fixtures-shakedown-2026-12.md`.
- **Shown as:** `replicate.py shakedown`; `shakedown.json`.
- **Source:** `docs/research/README.md`, Scripts, `replicate.py` row.
- **Not:** Not a replicate and not a certifying replicate: no model runs.
- **Status:** settled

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
- **Shown as:** `stops.jsonl`; `replicate.RECORD_KEYS`; `environment.json` `stop_record_unit`.
- **Source:** `plugins/dev-loop/skills/dev-loop/reference/stop-record.md`; `.claude/loop.config.md`, `STOP_RECORD` row; #410 (P1).
- **Not:** Not the stop message a person reads, and not the `stop/` capture (the work and ledger frozen at a replicate's stop).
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
- **Not:** Not a review gate's clean-or-dirty result, or one reviewer's verdict line within it (for R1's reading of those, see *Dirty and clean rounds (R1's reading)*). Not the blind evaluator's per-run verdicts, and not the stop-record reader's verdict in `environment.json`. Not what `review_returns.py` reports: it reads review results per run, which feed outcome 1, one input to R1's verdict. #410's G1 and G2 are gates; G2 reads a verdict.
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
| `audit.json` component fields; `account_feed.delayed_read` | Admissible |
| `--plugin-commit`, `--version-dir`; `environment.json` `plugin_commit`, `version_dir` | Arm |
| `review_returns.py read` `at_risk` | At risk (R1's) |
| `blind_eval.py` `relabel`, `score`, `judge`, `tally` | Blind evaluator |
| `review_returns.py` `returns.jsonl`, `labels.json`, `protocol.md`, `LABELING_PROTOCOL`; labels `blocking`, `not-blocking`, `cannot-tell`, `not-a-review-return` | Blind hand read |
| `environment.json` `harness_commit`, `harness_tree_clean` | Certifying replicate |
| `review_returns.py read` `round1`, `round2` | Dirty and clean rounds (R1's reading) |
| `replicate.ENDPOINT_STATUS`, `replicate.FINAL_STATUSES` | Endpoint |
| `fixture_sha256`, `fixture_tree_sha256`, `--fixture-tree-sha256` | Fixture |
| `environment.json` `outcome_kind` | Halt |
| `replicate.ROUND_CEILING`; `outcome_kind` `round_ceiling` | Harness round limit |
| seal `replicates` → `not_recovered` (`review_returns.py`) | Not recovered (rule (g) reader) |
| `review_returns.py read` `state` `pending`, `reason`; text "set aside:" | Pending (rule (g) reader) |
| `tree_cost.py` `re-warm $`; `rewarms()` | Re-warm |
| `replicate.py run`; `environment.json`, `result.json`, `audit.json`, `stop/` | Replicate |
| `replicate.REPLY_POLICIES`, `STOP_RECORD_POLICIES`, `ANSWERABLE`; `environment.json` `reply_policy` | Reply policy |
| stop kind `round-ceiling`; `replicate.CEILING_KIND` | Round ceiling (R1's) |
| `review_returns.py extract`, `read`, `--single-arm`, `--seed` | Rule (g) reader |
| `--seal` (`blind_eval.py`, `review_returns.py`); `mapping.json`; seal keys `seed`, `returns_sha256`, `protocol_sha256`, `plugin_commits`, `replicates`, `items` | Seal (blind reads) |
| `replicate.py shakedown`; `shakedown.json` | Shakedown |
| `environment.json` `stops`, `stops_read`; `replicate.ROUTINE_KINDS` | Stop |
| `STOP_RECORD`; `stops.jsonl`; `replicate.RECORD_KEYS` | Stop record |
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
| not clean, for a reply that could not be read | "counted as not clean because it could not be read" | A default reading is not a finding, and the two must stay apart. |
| pending (an R1 run) | "set aside: <reason>" | A bare "pending" reads as "coming soon", but some of these runs cannot be read by waiting. The reason is what the reader needs. |
| seal, sealed | "the hidden key (which reply came from which run)" | Readers take "sealed" as locked or tamper-proof; it is a file kept from the reader. |
| not recovered | "the script could not find this reply" | Says what happened without implying the reply was empty or clean. |

## Open decisions

Terms whose meaning no source settles yet, and settled terms whose reader wording still awaits the
owner. Each line names the decision and who makes it.

- Operating point: choose the reader word for product users (proposed "model and effort setting") and a name for #410's "whole tree" setting that does not collide with whole-tree cost; candidates "whole-session setting" vs "per-role setting", or "one model for every agent" (owner).
- Wording rules 4, 5 and 6 (proposed): approve or amend (owner).
- At risk (R1's): approve the reader wording "runs where the first review round found a problem that had to be fixed" (owner).
- Blind hand read: who may do the read, the four labels, the labeling protocol, and whether they are registered in R1's plan (owner; registration checklist on #428).
- Pending (rule (g) reader): approve the name and the reader text "set aside: <reason>" (owner).
- "Set aside" now names two states: an inadmissible replicate ("set aside, and replaced if the rules allow") and a pending one ("set aside: <reason>"). Keep both, told apart by their qualifiers, or rename one; renaming the pending form is a code change (owner).
- Not recovered (rule (g) reader): approve the name (owner).
