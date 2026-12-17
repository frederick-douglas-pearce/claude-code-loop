# R1 and the R1 freeze epic, in plain language (ba, 2026-12-14)

**A snapshot, accurate on 2026-12-14 and kept as published.** It explains R1's experiment (#288)
and the R1 freeze epic (#424) for a reader who is not following the work day to day. Sections 3–5
and *Open decisions* describe where things stood that day and will go out of date. For the current
state, read the status line of `r1-preregistration.md` and #424's *Done when* list. For a term's
full definition, read [`docs/glossary.md`](../glossary.md), which wins where the two differ.

## Terms used throughout

Short forms; the glossary has the full definitions.

- **R1:** the change being tested, and the experiment that tests it. The name is its rank: the 2026-10-26 cost review ranked nine ways to cut the loop's cost, R1 to R9, and this one came first. See section 1.
- **Replicate:** one complete, recorded run of the dev loop on a past, already-closed issue, inside a sealed sandbox.
- **Pick / fixture:** one of those past issues, packaged so the loop can redo it from exactly the same starting point.
- **Harness:** the script that runs replicates (`replicate.py`).
- **Arm:** one of the two versions being compared. The **control** is the loop as it is now. The **treatment** is the loop with R1's change.
- **Round:** one review pass plus the fixes it triggers. There are two kinds: code review and the acceptance check.
- **Stop:** a point where the loop pauses for a human.
- **Transcript:** the full log of what every agent did in a run.
- **Pre-registration:** R1's written test plan (`docs/research/r1-preregistration.md`). It says what is measured, how each run is read, and which result would prove R1 wrong.
- **Freezing the plan:** committing the pre-registration as final before any paid run. After that its body never changes, so the results can't bend the rules.
- "Freeze" has a second meaning here. The **payload freeze** is the rule that no engine change merges while R1 is set up.

## 1. What R1 (#288) is, and why it matters

**The problem.** When code review finds problems, the main session fixes them itself. By then it has been working a long time and carries a very long history, and its fixes often introduce new mistakes. The next review round catches those, and fixing them introduces more. In seven recorded cases, the later rounds were mostly catching mistakes made by the previous round's fix. An issue averages about five review rounds, at roughly $4–6 each, out of an $18–36 iteration.

**The change.** Three parts:
- a **fresh agent** writes the fixes, seeing only the plan, the list of problems, and the code change, not the main session's long history;
- it follows a **deletion rule**: a sentence making a claim nobody checked gets deleted, not rewritten. In the one direct test (#169), rewriting produced 11 new false claims and deleting produced none;
- after **six review rounds** on one issue, the loop stops and asks you.

**The experiment.** The same past issues are rerun with the loop as it is now (control) and with R1 (treatment). The main measure: when the first review round finds problems, how often does the second come back clean? R1 predicts more often. Cost is only checked to make sure it's no worse.

**What a dev-loop user eventually gets:**
- **If R1 passes:** iterations with fewer review rounds, so cheaper and faster, and a guaranteed stop after six rounds instead of open-ended review.
- **If R1 fails:** an unproven change never ships. Either way, the result rests on numbers rather than impressions.

**How it connects to #410 (choosing a model and effort level):**
- R1 tests one engine change at a fixed model. #410 asks which model and effort setting a user should run.
- Much of what this epic builds is shared with #410: the stop record (#411, which is #410's P1), the harness answering stops (#412, #410's P2), the six-round cap, the fixtures, and the blind scoring.
- #410's end goal is an opt-in plugin that runs this kind of experiment on a user's own closed issues and recommends a model and effort for their kind of work.
- R1 is the first full use of that measuring kit. Its data is never pooled with #410's.

## 2. What the R1 freeze epic (#424) delivers

**Its job:** build everything R1's plan needs before you can freeze it.
- Build R1's treatment as a fixed version that never merges.
- Make the harness able to run both versions to the same finish line.
- Give R1 real test cases.
- Build every measuring tool the plan names, so that each open row of the plan (§2) is filled.

**Why it was needed:** an early check showed the design was probably too weak to detect an effect. The easiest pick, vote #82, halted at the first question the loop asks a human in 2 of 2 control runs. A run that halts there never reaches the review rounds R1 changes. On 2026-11-30 you chose to have the harness answer stops the same way in both versions.

**"Done" means:**
- Every issue on the epic is closed: #403, #411, #412, #425, #426, #427, #428, #444, #446, #476, #479 and #480.
- R1's treatment (#446) has its PR closed unmerged, its branch kept, and its head tagged `r1-treatment-v2` (`cdc942d`). That commit is registered in the plan, and nothing has been pushed to it since.
- Every plan row that #288 used to own is filled.
- Nothing under the engine has merged since #444. Two exceptions are allowed: release-please's version bump, and the release-prep README edit.
- Your certifying replicate at the registered harness commit is recorded.

**Not part of done:** freezing the plan, the rows you own, the paid runs, and the verdict.

## 3. Open issues on the label

Three of the four (#476, #479 and #480) are on the label but are **not yet rows in the run's queue**. The ledger says they are waiting for you to pull them in.

**#428: R1's transcript-reading tools work for both versions**
*Value:* you get R1's headline numbers counted automatically from run logs in both versions: did round 2 come back clean, and did the fix really go to a fresh agent? Without it you would count by hand or not at all.
- **What it does:** teaches the log-reading scripts four things:
  - to recognize R1's fix agent;
  - to judge whether each round found problems;
  - to count the rounds actually started for each kind of review;
  - to read "peak context", meaning how full the main agent's working memory got.
- **Why R1 needs it:** without it, R1's main result can't be read. Nor can its treatment check, which proves the treatment actually happened in a run.
- **Done:** slice 9a (PR #482).
- **Still open:**
  - **9b:** the script that applies "rule (g)", run by run, to a person's blind labels of the reviewers' replies: whether round 1 found problems and whether round 2 was clean. This is R1's main result reader, and it is next.
  - **9c:** recognize acceptance rounds, count rounds started per kind of review, and add file-size rows for the two versions. It lands before #480.
  - **9d (needs your runs):** check the scripts against real runs of each version by hand count, then mark both versions as validated. It also covers the peak-context checks and token-load rows.
  - **A registration slice:** writes your hand-read rulings of 2026-12-13 and 2026-12-14 into the plan.
  - #428 leaves the label after 9c but stays open until 9d.

**#479: the record checker stops reporting "match" on a corrected entry**
*Value:* you can trust that "the loop's notes about itself match what happened" was actually established. It can no longer appear for a value the loop later retracted in its own words.
- **What it does:** `record_check.py` compares what the loop wrote about itself (round counts, restore counts) with the transcript. Today, a later correction that doesn't use a keyword such as "budget" goes unnoticed, so the script reads "match" on the wrong value.
- **What you decided:** option (a) on 2026-12-13. Any correction or retraction makes the affected records read "cannot tell".
- **Why R1 needs it:** these mismatches are one of R1's safety counts, and you ruled that this issue blocks the freeze.
- **Still open:** all of the build. It is scheduled after #428's 9a–9c.

**#476: prove that blind scoring is really blind, and re-derive a version ID**
*Value:* before the evaluator scores work "blind" (without knowing which version produced it), one check confirms that nothing in a run's records gives the version away. You also no longer re-derive a version ID by hand.
- **What it does:** one script with two jobs:
  - it re-derives each version's `marketplace_commit`, an ID the harness records that differs between the two versions;
  - it confirms that the scrub list (`r1-leak.json`) covers every value that differs between versions.

  Your comment notes it would catch one value missing today, `stop_record_unit.sha256`.
- **Why R1 needs it:** blind scoring is how R1 judges quality without bias. Plan row 49 stays open until this exists.
- **Still open:** all of it. Its final run has to happen at the registered harness commit, which isn't chosen yet. It writes a committed report, and a missing report means "not run".

**#480: say plainly which self-reports can never be confirmed, and close a test gap**
*Value:* R1's report will say up front that two kinds of self-report can be caught wrong but never confirmed right. A zero "match" count for them then won't be misread.
- **What it does:**
  - adds one missing test, so a future code change can't quietly produce a false "match";
  - registers the two never-match kinds, the code-review round count and an "architect skipped" record, in the README and the plan;
  - rewraps a docstring.
- **Why R1 needs it:** without the registration, outcome 6 shows a structural zero with no explanation.
- **Still open:** all of it. It depends on #479. Its body says whether it blocks the freeze is your call, but the epic's done list already requires it.

## 4. Already merged, in delivery order

1. **#403:** you can't spend money by accident on a run whose starting files differ from the registered ones. The harness refuses before the first paid step.
2. **#411:** every time the loop stops for a human, it writes a machine-readable note with the kind of stop, the options, and which one it recommends. That lets a script answer stops consistently. It is shared groundwork for #410.
3. **#444:** users who don't need that note pay nothing for it. Its instructions load only when a project turns `STOP_RECORD` on, which is off by default. This commit (`fe1f288`) is R1's control version.
4. **#425, then #446:** R1's change exists as a fixed, tagged version (`r1-treatment-v2`) that differs from the control by exactly one commit and never merges. The comparison stays clean and consumers are untouched. #425's earlier cut is superseded and kept as history.
5. **#412:** runs no longer die at the first question the loop asks a human. The harness answers each stop with the loop's own recommendation, under the six-round cap. The issue stays open until you run its re-certifying replicate (AC8).
6. **#458:** building R1's test cases no longer fills the disk. A finished shakedown (a dry run that checks a fixture builds) deletes its own sandbox. The hand cleanup this replaced cut 95 GB to 322 MB.
7. **#426:** R1 has its test cases: the picks chosen, the fixtures built, a fingerprint (hash) registered for each, and a frozen list per pick of what a good fix must achieve.
8. **#463:** every R1 run ends at the same finish line, just before merge, and nothing merges in the sandbox. Both versions are measured at the same point.
9. **#466:** you can see which runs went online and looked up their source repo, which is public and holds the real fix. Every result is also reported with and without those runs.
10. **#468:** the plan template no longer claims a run can go past two code-review rounds, which the loop doesn't allow. The template and R1's plan stop contradicting each other.
11. **#427:** R1's written plan now matches the design you chose: the control version, the reply policy, the finish line, rules for classifying every run, what gets scored, and what gets scrubbed before blind scoring.
12. **#469:** you can check whether the loop's notes about itself match what actually happened in the logs, counted per version as a safety outcome.
13. **#428 slice 9a (PR #482):** the round-counting script now recognizes R1's fix agent in a run. Round counts at the two R1 versions stay unreadable until 9d marks them validated.

## 5. What remains before R1 actually runs

1. **Loop:** #428 slices 9b and 9c, plus the registration slice.
2. **You, then loop:** pull #479, #476 and #480 into the queue. The loop then builds them, in that order.
3. **You:** settle F240, a vote #172 run that can reach another project's database on your machine. Close the reach, amend the rule, or drop pick 1. While F240 is open, at most three picks are usable, which reopens the picks row.
4. **You:** run #412's AC8 replicate on vote #82 at the control version `fe1f288`. It closes #412 and doubles as #428's control-version check.
5. **You:** run one treatment replicate at `cdc942d`, for #428's treatment check.
6. **Loop, with your decision:** #428 slice 9d, using those two runs.
7. **You:** choose the harness commit, which must contain every tool above. Record a certifying replicate at it, then run #476's derivation there.
8. **You:** fill the plan rows you own. The main ones:
   - Claude Code version and model/effort;
   - k, the runs per pick per version: at least 3, sized using AC8's halt reading;
   - the replacement cap and the compliance floor;
   - sample sizes and every numeric bound;
   - verdict order and how picks combine;
   - the `uv` binary;
   - `--max-turns`: fixtures pin 6, and you have said that is likely too small;
   - the live dry run of the blind evaluator, at most four model calls.
9. **You:** freeze the plan.
10. **You:** run the paired replicates, then post the verdict on #288 and link it from #169.

## Open decisions for you

- Pull #476, #479 and #480 into the run's queue. They are on the label but not yet rows.
- #480: does it block the freeze? Its body says that's your call, but the epic's done list already requires it closed.
- #428: does the fix-agent detector need its own validation before both versions are marked validated? (Comment of 2026-12-14.)
- #428: name and order the registration slice for your hand-read rulings. It is not one of 9b–9d.
- F240: close the vote #172 database reach, amend the rule, or drop pick 1.
- AC8 timing: run it now so 9d can start, or after the remaining harness changes so it might also serve as the certifying replicate? Worth a pm check before you spend on it.
- Wording: "freeze" means both the payload freeze and the plan freeze. Saying "payload freeze" and "pre-registration freeze" in full would keep them apart.
- Every plan row you own (step 8 above).
