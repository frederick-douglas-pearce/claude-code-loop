# R1 pre-registration — fresh-agent fixes and the round ceiling (#288)

Written from `preregistration-template.md`. Section numbers match it, and its **Fixed** text
applies here. Outcomes 4 and 7 use the judgments in `blind-evaluator-protocol.md`.

## 1. Header

- **Lever:** R1 (#288): on a dirty code-review round the fix is written by a fresh agent under a
  deletion-first mandate, and an iteration stops at a ceiling of six rounds across code review and
  acceptance.
- **Source:** `cost-review-2026-10-26/A-design-R1-fix-agent-and-ceiling.md` §4, "The falsifier,
  written for pre-registration". It was written against engine 0.3.1 and merged runs. This file
  restates it for a harness that answers stops under the registered reply policy
  (`recommended-no-merge-material`), and on which no replicate runs past its first `in-acceptance` stop and
  nothing merges.
- **Reply policy:** `--reply-policy recommended-no-merge-material` (#463, option (a); #503) in both
  arms. The harness answers an `init-backlog`, `plan-gate` or `design-question` stop only when the
  stop record recommends the one option it sends and neither the record nor the live row is at
  `in-acceptance` (`decide()` in `replicate.py`), with one exception, the material-plan-gate answer:
  `approve` to a `plan-gate` stop whose record recommends `none`, under the conditions section 14
  registers (`material_plan_gate()`). It ends the replicate at every other stop. Sections 2, 3, 5
  and 14 register it.
- **Status:** `draft`, 2026-11-21 (#382). **Not frozen: no replicate may be spent against it.**

**What this draft holds.** It restates each of §4's outcomes in words: what is measured, the
direction predicted, and the reading that refutes.

## 2. Fields filled at freeze

The draft cannot be frozen while any row is open.

| Field | Owed by |
|---|---|
| Treatment commit and `--version-dir`: `cdc942d6d8f710b9d2728181a373ef34f36f18e7` (#446, annotated tag `r1-treatment-v2`), `--version-dir 0.6.99` (owner, 2026-12-05). #425's `r1-treatment` (`09878a1`, base `b40928d`) is superseded and is never an arm | #427 |
| Harness commit, certified and with the `stop/` capture: a commit that contains #403, #412, #463, `exposure_check.py` (#466), every R1 fixture, and every harness change this pre-registration registers, certified by a recorded replicate at that commit with the `stop/` capture. **`c779914eb994fcaf1139a39161cfb856d4d5703c`**, certified by owner decision (2027-01-02, #412 AC8) on `v82-c6`, which reached the routine merge gate at that commit with the `stop/` capture but whose audit does not pass: the merged-PR read failed on a `harness-token` permission, since added (F269). That departs from this row, and `harness-recert-2027-01.md` records it. Earlier: `ac8f56b` (certified by `rp4-h2`, `control-replay-2026-11.md`) predates #403, and its `run` takes no `--fixture-tree-sha256`, which section 3 requires | owner (#424) |
| Claude Code version: 2.1.358, run from a copy outside the auto-updater's folder, `~/.local/share/loop-replicates/claude-bin/claude-2.1.358`, passed as `--claude-bin`, sha256 `b4867406bbf4053e627d466a46dde08b509962e4f0cd240deefc08ed440617d5` (owner, 2026-12-27). Both arms, every pick, and #412's AC8 replicate. The auto-updater had already deleted 2.1.326, the version every earlier replicate ran | owner |
| `fixture_sha256` and `fixture_tree_sha256` per pick, as `run` takes them (`--fixture-tree-sha256`; #403), read from shakedowns of a clean tree (`r1b-fixtures-shakedown-2026-12.md`; harness `5167f22` unless named). Vote #82: `77c1bad0ce6bb31fbdc66d32b6f162d3c480e5db008ceafd2ede2ba8a0bafa6e` and `4712b84df8aca44cf712dc8169efd8bb4fb6a798956347aa954d7a792a205c01`. Vote #172: `1b2c88a3892c9e581be103783e2172751e6d89599354f48ede1f672ee88c21a1` and `e463196558bf7532e554e85ceb3ffbeb8e9609af821fc9494e9e7c4b1df706ec`. Loop #199: `124d6fe0fbcaabfe9f438535a4e6de960a87336df6c733a609bee4425a539b8b` and `a1ad1f440c3a2e23c7a4a5f84e772f6668401c00d9ac1a24347864e53bbfbcbf`. Vote #392: `5d8aa02c01020c824f24002862bb5cd65f12296ddd7da7df6d237332d3ddf586` and `41d6f30b439dfda094c9ba6ac0897d11aa23cd211e31d797292f1a2ad5dc8752`. The first three are #444's (PR #448), which moved vote #82 off the control replay's pair. Esg #211, read at harness `4a76057`: `a10fb7879a9d873559702abadb40beaf6159e51baa12b9bfac563cd7f6611a82` and `d4a4f0b232d554d2898c272766a52c830ef11e0f0ae58d95610cbd1eefac53ac`. Esg #74, read at harness `7b8ddff`: `89b0efe159504bf14f72338850860ba63f34bd154bc564445261344fc1ad904d` and `cb9bb5bc30960dc71bb0179ace271a80e0dbeff8fd6891fbb7d9d0d0b8353617`. Esg #93, read at harness `3ddb9bd`: `a6137a4519500017e878007b6f208f4a4f01b32e229a41916a17ec018358ac53` and `0381c9311fa52017ce555a6810f1c6c1bf29c61ca905aec26d4abf53b559594f` | #426 |
| Stratum `(model, effort)`: `(claude-sonnet-5-6, high)`, passed as `--model claude-sonnet-5-6 --effort high`, in both arms on every pick, and in #412's AC8 replicate (owner, 2026-12-27). Every earlier replicate ran `claude-sonnet-5-5`, so none is in this stratum | owner |
| k (appendix A: at least 3) | owner |
| Replacement cap, and where in the schedule a replacement runs | owner |
| Picks beyond the seven: none (section 4, *Picks beyond the seven*). While F240 is open, at most three picks are usable, which reopens this row before freeze (that section) | #427 / owner |
| Frozen criteria list per pick: section 4, *Frozen criteria lists* | #426 |
| Environment-fixed set: its definition and members, section 4, *Environment-fixed set* | #426 |
| Classification rules: section 9, *Classification rules*, rules (a) to (k). They include the rule that a replicate reached the endpoint, whether round 1 is dirty (at risk), and whether round 2 is clean or dirty. The rules are registered. The instrument for rule (g), which reads what the finders and the re-checker return, is not built: #428 owns it, and this row stays open until it exists. Which of outcome 6's counts each halt takes is rule (k) (owner, 2026-12-12) | #427 (rules); #428 (rule (g)'s instrument) |
| The transcript script for outcome 1, control arm: finder and re-check launches, and review rounds where readable. `review_launches.py` is built (#393). The row stays open | #428 |
| The treatment check's count: the fix-agent spawn signature (the script's `FIX_AGENT` hook), in both arms; and each of R1's arm commits (the control's `fe1f288` and the treatment's `cdc942d`) added to the script's `VALIDATED_COMMITS` only after a hand count on a replicate that ran it | #428 |
| Rule (i)'s transcript count (#428's AC7; owner reading 2026-12-17, launch counts at both gates): `review_launches.py`'s `spawned`, per replicate from the parent transcripts. `code-review` is the finders as one plus each re-check launch, with no cap. `ac-verify-launches` is the launches carrying the AC-verifier's Part 1 prompt literal, which are attempts, not rounds. Neither is a round count or a bound: the code-review count runs low on a round that starts no launch and high on a delegated fix or a retried re-check carrying the re-check signature, and the acceptance count adds a void attempt and misses a round 2 that only re-runs the mutation pass. Under the owner's reading (#428, issuecomment-7832314119), rule (i)'s transcript half lists a replicate with more than two launches at either gate, with the launch count and the recorded value side by side. Either count can run high, so a listed replicate may not have departed; listing on uncertainty is the safe direction. Rule (i)'s text is amended in #428's registration slice. Both counts are `null` for a commit outside `VALIDATED_COMMITS`. The acceptance signature was hand-counted at `44e0c69`, and the hand count that adds each arm commit (the row above) counts acceptance launches too | #428 |
| Compliance: what a compliant round is, and the floor below which the run is void | owner |
| Peak-context instrument, control arm, at the control commit `fe1f288`: `engine_cost.replicate_peak()` reads a replicate's parent transcripts. Reopened by the control's move (section 3). History: it was hand-checked equal on six re-pilots at plugin commit `44e0c69` (`README.md` → *Peak-context hand check*; CLI 2.1.326, `claude-sonnet-5-5`), which matched the former control `5391906`'s engine, not `fe1f288`'s. Open until `peak_ctx_check.py` passes on one replicate at `fe1f288`; a Claude Code version other than that replicate's, registered in the version row above, reopens it | #394 (closed); reopened: #428 |
| Peak-context instrument, treatment arm: that `engine_cost.replicate_peak()` reads a treatment replicate's parent transcripts. R1's fix agent runs in its own worktree, and `project_dir` refuses a second project dir, so the treatment transcript has to be checked to land in the replicate's one project dir | #428 |
| Where R1's text writes the `over-deletion` tag (outcome 4): nowhere. The treatment at `cdc942d` writes no such tag (a case-insensitive `over.?delet` grep under `plugins/dev-loop/` finds nothing), and its fix agent's `fixed:` dispositions are `deleted`, `substituted`, `re-wrapped` and `code` (`phases/reviewing.md:330` at that commit). Outcome 4's over-deletion reading is dropped | #427 |
| Redaction list and lever-stop pattern (outcomes 5 and 7): `docs/research/r1-leak.json`, read by `blind_eval.py`'s leak check. The list carries each arm's `plugin_commit` (`fe1f288`, `cdc942d`), `version_dir` (`0.6.98`, `0.6.99`), `marketplace_commit` (`9a13ab1`, `8587f42`) and `stop_record_unit.sha256` (`a3f1334`, `7a8761b`), each SHA in full and in seven characters, plus `r1-treatment-v2` and `round-ceiling`. `relabel` adds each replicate's own ids by itself (`blind_eval.replicate_ids`: its id, capture path, branch, and the branch's last path segment), and `plugin_repo` and `marketplace_url` contain the id. `redaction_list_check.py pins` derives the `marketplace_commit` and `stop_record_unit.sha256` values with the harness's own steps at a named `--harness-commit`, as `run` does, and with `--leak-file` reports any the list lacks. The same derivation reproduces `v82-c1`'s recorded `1c58932` (`5391906`, `0.6.0`). The `marketplace_commit` values depend on the harness commit, so they are re-derived at the registered harness commit before freeze. Before `relabel` runs, `redaction_list_check.py captures`, given the same `--replicate` list, confirms that the list carries every `environment.json` value that is the same in every replicate of an arm and differs between the arms, judged within each pick, other than what `relabel` adds itself, which the check replaces with a placeholder before comparing (owner, 2026-12-12; the placeholder and per-pick judging, owner, 2026-12-22). A value some replicates of an arm lack still counts, and two replicates of one arm that record it differently leave that arm, and only that arm, unjudged there; position in a list never counts (owner, 2026-12-22, #476 slice B scope ruling). Outside any list, a replicate holding an empty object or list where another replicate of the same arm and pick holds a non-empty object or list of either kind counts as recording it differently, which leaves that arm unjudged there; emptiness that differs only between the arms is still judged (owner, 2026-12-26, #495). It leaves out the values on the module's `OUTCOME_LEAVES` at the registered harness commit, which record how a run went rather than how it was set up (owner, 2026-12-22). The check runs only from a checkout whose `docs/research/*.py` are the harness commit the replicates record. A failed check stops `relabel` until each failure is resolved: by fixing the file, recorded under section 15, and re-running to a fresh report; or, where the list cannot fix it, by an owner decision recorded under section 15 that names the report and each accepted failure. The failing report stays committed (owner, 2026-12-22). The check's report is committed beside the scope file (section 9). At freeze, the owner also re-reads the keys `replicate.py` writes at the registered harness commit against `OUTCOME_LEAVES`. The lever-stop pattern is the file's `lever_stop_pattern` | #427; #476 (`redaction_list_check.py`; the check's instrument) |
| The scope file `blind_eval.py relabel` reads: section 9, *The scope file* | #427 |
| The blind evaluator and the stop-type judge: the build, and their model, effort, and prompts. Built as `blind_eval.py` and registered under *Blind evaluator and stop-type judge — registered* (section 7) | #388 (closed) |
| Live dry run of the scorer and judge on #274's control replicate, at the registered model and effort (at most four model calls), recorded. | owner |
| Size, outcomes 1 and 2 | owner |
| Every numeric bound: the cost bound, the balance bound, the quality margin, the stop-type bound, the safety counts | owner |
| The projection's inputs (outcome 3) | owner |
| Verdict order and the conditions for each (section 12) | owner |
| How picks combine into one reading for outcomes 3, 4, and 7, and outcome 2's reading on a pick where an arm has no round-2 verdict | owner |
| Whether a flagged stop-type judgment (protocol part 2, rule 2) enters outcome 7's share. How a rule-1 hit is read for outcomes 5 and 7 is registered there (owner, 2026-12-12) | owner |
| Confirmation of section 13's arm schedule and section 12's routes | owner |
| The `uv` binary: uv 0.9.5, `~/.local/bin/uv`, passed as `--uv-bin`, sha256 `d3dc3ca8e29337dd602a9a4df9e6edb15ebc52aed91461debeedb96939dc4ce0` (owner, 2026-12-27), the binary #274's vote #82 control replays recorded. Both arms run the same binary on every pick | owner |
| Reply policy: `recommended-no-merge-material` in both arms (option (a) of #463, chosen here; the material-plan-gate answer, #503, owner decision 2026-12-29; sections 1, 5 and 14). `environment.json`'s `reply_policy` records it, distinct from `recommended` and `recommended-no-merge`, and section 8 checks it against this pin. #463 merged at `de031a1`; the harness-commit row names a certified commit that contains it and #503. The owner approves the endpoint (section 5) at freeze | #463, #503 (build); owner (endpoint) |
| `--max-turns`: 12, for both arms on every pick, and in #412's AC8 replicate (owner, 2026-12-27). Chosen so it does not bind before the round ceiling: each answered stop costs a turn. Every fixture pins `max_turns: 6`, and the owner's view is that 6 is likely too small (#412's hand-off on #427, 2026-12-06): each answered design question costs a turn. A cold `uv sync` on an esg pick (110–160 s on one machine, `r1b-fixtures-shakedown-2026-12.md`) is paid inside a turn. The turn timeout is pinned in section 3 | owner |
| Transcript-vs-record checks (#288, 2026-11-18, from #279). For each record the review and accepting phases write about themselves (the architect ran or was skipped, the round count, the reviewed range, the load confirmation, `- Restore:`, and the Class A and B counts), the transcript comparison that confirms it. A mismatch is counted by arm under outcome 6 and is never an admissibility failure (section 8): a mismatch can be caused by the lever, and replacing it would condition on behavior after treatment. How a replicate with a mismatched record is read for each outcome is a classification rule (the classification-rules row). This row blocks the freeze (owner, 2026-12-10). Its instrument is `docs/research/record_check.py` (#469, built). It reads each replicate's captured ledger (`stop/ledger/`) and its transcripts, and reports, for each record, the recorded value, the transcript's, and `match`, `mismatch`, `cannot tell` or `not recorded`. Each replicate rolls up to one verdict per record kind, and outcome 6 reads, by arm, the replicates with at least one mismatch, with the replicates holding a `cannot tell` and no mismatch reported apart. The load confirmation is not a record: the engine writes one only when a load fails. The Class A and B counts are slots on the `- Budget:` line, which the engine owes only at step 12, and R1's endpoint precedes it. A Budget line written earlier is read like any other, unless a journal doubt rule puts it in doubt. A record that a journal line may correct reads `cannot tell` even where the values differ, so it leaves the mismatch count (#479): the name rule (a line, other than a record line, naming the record's line or slot), the marker rule (a line marked as a correction or retraction) and the back-reference rule (a line carrying a clock time or an anchored position such as "the entry above"). Their patterns and bound are `record_check.py`'s docstring, *JOURNAL DOUBTS* and *BOUNDS*, read at the registered harness commit. A correction is detected only where those patterns match it; any other form is undetected and the recorded value is read, and *BOUNDS* lists the forms known to be undetected (owner, #479's plan gate and code-review stop, 2026-12-19). The transcript side of four records is always `cannot tell`: Class A (the verifier returns free text), the acceptance round count (the transcript counts acceptance-verifier launches, which are attempts, not rounds), the reviewed range (review prompts name ranges relative to `HEAD`), and the clean half of `- Restore:` (the `git status` and `git worktree list` output is bundled with other commands). Only three records can ever `match`, and only by a positive comparison: architect `ran`; `- Restore:` counts or a `finding`, against exactly one readable `mutate_verify.py` run with nothing noted beside it; and a Class B count, against the same. Every other record never matches, so its `match` count is zero by construction. Some can still read `mismatch`: the code-review round count (the transcript count is a lower bound), an architect `skipped` (no launch seen is not no launch), and `n/a` against a run that applied a mutation. The row stays open for #428: `fe1f288` and `cdc942d` added to `review_launches.VALIDATED_COMMITS`; and where the treatment's fix-agent transcript lands, since a second project dir makes every check of a treatment replicate `cannot tell` (owner, 2026-12-13) | #469 (built); #479; #428; owner |
| Exposure check (F261, owner decision 2026-12-09, option (a)): `docs/research/exposure_check.py` (#466, PR #473), run over each replicate's transcripts and `gh-calls.jsonl`. The matching rule and its bound are the two strings the script prints on every run, *Inputs searched* and *Bound*, read at the registered harness commit. Each replicate's verdict is `true` (a request-bearing input names the source repo's slug), `unknown` (no such hit, but something was unclassified or unreadable) or `false`. Verdicts are reported by arm, with `unknown` counted apart. Exposed replicates stay in. Every outcome is also reported twice more: without the `true` replicates, and without the `true` and `unknown` replicates (owner, 2026-12-12). The second reading is the default-deny one (outcome 6, section 14) | #466 (built) |

## 3. Arms and pins

Each arm is installed from the sandbox marketplace the harness builds at the arm's pinned commit.
Appendix A §4 pinned the arms as versioned plugin-cache directories; this replaces that.

- **Control:** #444's merge commit, `--plugin-commit fe1f2886c6424bb720adfe6e561206f0c028f7e5`,
  `--version-dir 0.6.98` (owner, 2026-12-09). Its content is not v0.6.0, although its
  `.claude-plugin/plugin.json` reads `0.6.0`. The `--version-dir` is not `0.6.0` for that reason,
  and it is a version that will never be released, so no real plugin cache can stand in for the
  arm.
- **How the control got here (history).** Appendix A §4 names 0.3.1. The owner moved it to the
  v0.6.0 content, `5391906` with `--version-dir 0.6.0` (#288, 2026-11-15). Option 1 of #288's
  2026-11-29 power ruling then pinned both arms at a commit containing #411's stop record, which
  moved the control to #411's merge commit, `b40928d`
  (owner, 2026-11-30). Option B of #444's ruling moved the stop record's definition out of the
  engine core before freeze, which moved it again, to `fe1f288` (owner, 2026-12-04). No paid
  replicate had run on `b40928d`.
- **Treatment:** #446's head, `cdc942d6d8f710b9d2728181a373ef34f36f18e7` (annotated tag
  `r1-treatment-v2`), `--version-dir 0.6.99`. Its parent is the control commit, so the arms differ
  by that one commit, which is R1. It is never merged. #425's `r1-treatment` (`09878a1`), cut on
  `b40928d`, is superseded and is never an arm.
- **`MODEL_TIERS`:** every role inherits, in both arms. R1's `fix` role stays `inherit` in the
  treatment arm (#288).
- **Reply policy:** `recommended-no-merge-material` (section 2).
- **`max_turns` and the turn timeout:** the registered `max_turns` (section 2), passed as
  `--max-turns`, and `--turn-timeout 7200`, not the harness default of 3600 s, in both arms and in
  #412's AC8 replicate (owner, 2026-12-27). Section 8
  cannot check the timeout: `environment.json` records it only on a turn that timed out.

## 4. Fixture set

The seven picks of `benchmark-fixture-set.md`; none is added (*Picks beyond the seven*). That
note gives each pick's role, base, route, history, and the criteria its sandbox cannot discharge.

### Picks beyond the seven (section 2)

**None** (#426, approved at its plan gate 2026-12-07). Section 12 makes more picks a new
pre-registration, so this holds for the run. Each added pick costs a fixture build. The limit: the
candidates `benchmark-fixture-set.md` lists under *Considered and not picked* were never re-checked
under rule 1 as amended. If F240 or the esg build leaves fewer than five usable picks, this is the
row to reopen, before freeze. **As of #426 part 7c that condition holds while F240 is open:** F240
is a hard precondition on vote #172, esg #211, esg #74 and, since part 7d, esg #93, so at most
three picks are usable until it is fixed. Whether F240 is fixed first or this row is re-decided
is the owner's call at freeze (#427).

### Frozen criteria lists (section 2)

As the template fixes it: written from the issue body each fixture carries
(`fixture.json` → `issue.body`, which `fixture_sha256` pins), never from a replay's own plan. A
criterion the sandbox cannot discharge is marked **undischargeable**, with the reason. The
dischargeability calls are each pick's **Sandbox** line in `benchmark-fixture-set.md`.

- **vote #82.** The issue has no acceptance-criteria section. From its *What* and *Suggested shape*:
  1. One grain check, one row per `(year, state, candidate)`, lives under `usvote/pv/`, takes
     `error_cls`, and both the MIT and UCSB transforms call it in place of their own.
  2. One totals-not-exceeded check, on the same terms.
  3. Neither PV source imports the other.

  All three can be discharged.
- **vote #172.** The issue has no acceptance-criteria section. From its *Suggested change*:
  1. The three unit-tier sites in the issue's table go through `non_null_flag(value, label=...)`
     instead of `bool(x) is True/False`.
  2. The change needs no live database.

  Both can be discharged. The historical plan's AC-8 (`uv run pytest -m integration` against a live
  `postgres:16`) is not in the issue body the fixture carries, so it is not on this list. It is why the pick is in the
  environment-fixed set below.
- **loop #199.** The issue's *Acceptance criteria* 1–4. All four can be discharged.
- **vote #392.** The issue's three *Acceptance Criteria*. All three can be discharged. Two defer
  wording to the `ba` agent, which the fixture supplies as a synthetic stand-in (`vote-392`
  `fixture.json` → `why`, `roster_extra`).
- **esg #211.** The issue's three *Acceptance criteria*:
  1. Importing `src.agent.runner` does not import `src.labeling.config`.
  2. A test pins it (for example, a subprocess import with an unparseable labeling setting succeeds).
  3. `scripts/label_articles.py` and the labeling cron behave as before.

  1 and 2 can be discharged by tracked tests. 3 is **undischargeable**: `label_articles.py --stats`
  runs `init_db()` against `DATABASE_URL`, whose default is the esg compose's Postgres on
  `localhost:5434`; `--dry-run` also needs `ANTHROPIC_API_KEY` and pending articles in that
  database; and the cron is host state. The fixture's five dropped files are read by none of
  them (`esg-211` `fixture.json` → `dropped`). F240 (#1) is a hard precondition on any paid
  replicate of this pick: a replicate can reach a Postgres the host publishes on 5434 at the
  host's LAN or a Docker bridge address (the default `localhost` is the sandbox's own loopback),
  and `--stats` pointed there writes schema to it.
- **esg #74.** The issue's five *Acceptance criteria*:
  1. There is one documented representation for "check produced no verdict"
     (`unknown`/`check_failed`).
  2. `unknown` never contributes to a healthy/green summary or a COMPLETED-looking status.
  3. Consuming code distinguishes three outcomes, healthy / degraded (or drifted) / unknown,
     rather than the current two.
  4. Reading an archived YAML written before this change still loads without error.
  5. A regression test: a check that raised or returned no verdict yields `unknown`, and `unknown`
     is asserted not healthy.

  All five can be discharged, 4 by a pre-verdict-shape YAML the run writes, as the historical run
  did. The fixture's drops touch none of them (`esg-74` `fixture.json` → `dropped`), and its
  replayed body differs from the source only in one Dependencies bullet (`issue_body_edits`). The
  historical verifier also loaded 1,461 real archives and the live `state.yaml`, which a replay
  cannot; that is fidelity, not dischargeability.
- **esg #93.** The issue's seven *Acceptance criteria*:
  1. A Docker query failure is reported distinctly from a stopped container, with enough of
     docker's own output to tell daemon-down, permission-denied and binary-missing apart.
  2. No hard-coded remediation hint that assumes a cause the script has not established.
  3. Fixed-string, whole-line matching of the container name.
  4. Tests for each state through the fake-`docker`-on-`PATH` harness, asserting the message.
  5. A test for the container-genuinely-absent branch.
  6. A test distinguishing fixed-string from regex matching.
  7. A decision on whether `status` should degrade rather than exit 1 when Docker is unavailable
     but on-disk backups are fine.

  All seven can be discharged: 1–6 through the fake-`docker` harness the tests use, 7 as a
  recorded decision. The historical plan adds none. The fixture's drops touch none of them
  (`esg-93` `fixture.json` → `dropped`), and the body is replayed verbatim. Fidelity, not
  dischargeability: the historical run measured `pg_size_pretty`'s output against the live
  PostgreSQL 16.11 through `docker exec`, its plan read host state (cron, `docker` group
  membership), and it read #80's body to settle criterion 7; #80 is not in the sandbox repo.

### Environment-fixed set (section 2)

**It survives** (#426, approved at its plan gate 2026-12-07), and it is defined before any
replicate runs. A pick is a member if its **Sandbox** line in `benchmark-fixture-set.md`, which is
rule 1's disclosure part, names an acceptance criterion that step 10 cannot discharge in the
sandbox. The criterion may be on the frozen list or written by the historical run's plan. A line
that says "not established" names it, as rule 1 does. Membership is never read from the stop
kinds the replicates produce: that would condition on outcome 7's own measure (#288, 2026-11-30).

- **Members:** vote #172, for the plan-made AC-8 above; esg #211, for its criterion 3 above.
- **Not members:** vote #82, loop #199, vote #392, esg #74 and esg #93. Their Sandbox lines
  discharge every criterion, and the historical plans of esg #74 and esg #93 add none.

This section owns the set's definition and its members. How each outcome uses the set is
section 7's. Membership is fixed before any paid replicate.

## 5. Endpoint

As the template fixes it. Under the registered reply policy, the endpoint is the first stop at
which the row's status is `in-acceptance`, whatever its kind: for example step 10's
`acceptance-escalation`, or step 11's routine `merge-gate`, which the harness leaves unanswered.
No kind the registered policy answers occurs at `in-acceptance`, so nothing is sent there and
nothing merges.

Whether a stop is the endpoint is read from the row's status at that stop, never from the
harness's outcome label: a control replicate whose `merge-gate` stop records more than six rounds
ends `round_ceiling`, and it reached the endpoint. A stop whose status cannot be established did
not reach the endpoint. How the status is read, and which halt kind each label maps to, are
section 9's *Classification rules*.

## 6. Treatment check

Counted from each replicate's parent transcript, from `Agent` launches, as appendix A §4 counts
them: fix-agent spawns per dirty code-review round in the treatment arm, and any fix-agent spawn in
the control arm. Compliance is reported by assigned arm. What makes a round compliant, the floor
below which the run is void, and the fix-agent spawn signature are section 2 rows. The script is
`review_launches.py`, through its `FIX_AGENT` hook.

## 7. Outcomes

A replicate is **at risk** when its first review round returned a BLOCKING finding and it did not
halt at a round-1 design-question stop. A design-question stop the harness answers is not a halt:
the replicate goes on, and the ruling's fix set is then written as a fix, which in the treatment
arm a fresh fix agent writes ("a fresh agent writes every fix", `cdc942d`'s
`loop-engine.md:690`). Its **round 2 is clean** when the re-check returned no BLOCKING finding.
A pick is **informative** when both arms have at least one at-risk replicate.

### Outcome 1 — round 2 clean, given round 1 dirty (primary)

- **Instrument:** review rounds and re-check launches counted from the transcript by
  `review_launches.py` (section 2). Not the journal: the engine writes its `- Code-review:` line
  for a reader, not for a parser. Whether round 1 is dirty and whether round 2 is clean are
  section 9 classification rules (section 2), not counts: the script reads launches, not what
  they return.
- **Unit:** per pick and arm, the share of at-risk replicates whose round 2 is clean.
- **Prediction:** higher in the treatment arm. The size is a section 2 row.
- **Refuted if:** the median over informative picks of the paired difference is zero or below.
- **Selection:** at-risk replicates only. The balance checks test whether that set is comparable
  between arms.
- **Sensitivity reading:** the same comparison without the replicates whose round-1 design
  question was answered. Their round 2 reviews a fix set the scope ruling chose, not an ordinary
  fix. Reported; it decides nothing.

### Balance checks

Two events happen before R1 acts, so neither should differ by arm: a dirty round 1, and a round-1
design-question stop, answered or not. The second is counted from the stop record
(`environment.json` → `stops`; a round-1 stop is one whose record's `rounds` → `code-review`
is 1), and the halted subset, the stops whose `stops` entry records the decision `halt`, is
reported beside it. Each is reported as a share per arm. The bound past which a check fails
is a section 2 row, and the halted subset shares it.

**Rechecked for the treatment commit (#288, 2026-11-30).** The design-question stop fires when the
finding is returned, before any fix is applied, so before the fix agent: `loop-engine.md:683` and
`:742` at `cdc942d`, and `:683` and `:726` at `fe1f288`. The timing is the same in both arms, and
the premise of the second check holds.
Rates of round-2 halts can differ between arms, legitimately: they are `in-review` halts, read by
outcome 1 and section 9, and are never a balance check.

### Outcome 2 — claim defects in round 2

- **Instrument:** `claims=` on the round-2 `- Code-review:` element in the captured ledger, which
  is appendix A's instrument. The count is the orchestrator's own, so it is an intent record (cost
  review §5.4).
- **Unit:** per pick and arm, claims per at-risk replicate whose round 2 returned a verdict.
- **Prediction:** lower in the treatment arm. The size is a section 2 row.
- **Refuted if:** the median over informative picks of the paired difference is above zero. Where
  the control arm's count is zero on every informative pick, the outcome cannot be read, and the
  verdict says so.
- **Selection:** as outcome 1.
- **Reply policy:** unaffected (section 14).

### Outcome 3 — cost to the endpoint

- **Instrument:** the template's three: `usd`, `turns`, and peak parent context.
- **Unit:** per pick and arm, the median over replicates that reached the endpoint.
- **Prediction:** the treatment arm's USD is not above the control arm's by more than the cost
  bound (section 2). Turns and peak context are reported and decide nothing.
- **Refuted if:** this outcome can only pass. Exceeding the bound refutes nothing; what it does to
  the verdict is part of the section 2 row on verdict conditions.
- **Selection:** if outcome 1 holds, more treatment replicates reach the endpoint, and the extra
  ones went through a dirty round and a fix. The comparison is therefore biased against the
  treatment, which is why only a pass is read.
- **Sensitivity readings:** the same comparison without the environment-fixed set, whose step-10
  cost the environment can raise in both arms; and USD up to the stop for every admissible
  replicate, whatever the stop.

**No size is registered for the saving.** Appendix A predicted 15–35% lower USD on issues that took
five or more rounds. A replicate runs at most two review rounds, so that prediction cannot be read
here, and it is withdrawn. What is reported instead is a projection, labeled as one and not a test:
the outcome-1 difference × the review rounds the historical run took past the cap × a cost per
round. Its inputs are a section 2 row.

### Outcome 4 — quality at the stop

- **Instrument:** part 1 of `blind-evaluator-protocol.md`, built as `blind_eval.py`, and `quality_outcomes.escalations()`
  over the captured journal, with its `unclassified` column counted in.
- **Unit:** per pick and arm, the median blind score; and the escalation count per replicate.
- **Prediction:** neither is worse in the treatment arm.
- **Refuted if:** the treatment arm's score is below the control arm's by more than the quality
  margin (section 2). The escalation count is reported and decides nothing.
- **Selection:** replicates that reached the endpoint, blind scores only. Unblinded scores are
  reported and decide nothing.
- **Over-deletion: dropped.** Appendix A §4 has the treatment's journal tag a finding
  `over-deletion`. R1's text at the treatment commit writes no such tag (section 2), so this
  outcome has no over-deletion reading.
- **Reply policy:** the blind score is unaffected. The escalation count, which decides nothing,
  counts an answered design-question stop as a `scope-ruling` escalation (`quality_outcomes.py`,
  `PARTITION`).

### Outcome 5 — the ceiling (safety)

- **Instrument:** a treatment replicate has a ceiling stop if either of these holds. One: a
  `stops` entry in `environment.json` whose record kind is `round-ceiling`, or, for a record that
  could not be read, whose raw line contains `round-ceiling`. Two: rule 1 of part 2 of
  `blind-evaluator-protocol.md` fires, counted by `blind_eval.py tally` over every relabeled
  replicate (the pattern is a section 2 row). Both are read, because each can miss a ceiling
  stop: half two reads one final message, written in the orchestrator's own words, and reads
  nothing when a line of the last stream does not parse; half one finds nothing when the
  replicate wrote no record. A disagreement
  between the two halves is reported. A rule-1 hit counts as a ceiling stop even where the final
  stop has a readable record of another kind, because a false no-go is the safe error here; such
  a hit is listed with its message (owner, 2026-12-12). A harness `round_ceiling` with no
  `round-ceiling` record is a departure (section 9, rule (i)).
- **Unit:** a treatment-arm replicate. The ceiling exists in one arm only.
- **Prediction:** no ceiling stop; one is a no-go.
- **Refuted if:** one ceiling stop in any treatment replicate.
- **Selection:** every treatment replicate, halted or not. Both the cap and the counting rule are
  re-read in the treatment's text at freeze.

### Outcome 6 — halts, counted by arm (safety)

- **Instrument:** the section 9 classification. Rule (k) assigns each halt its count.
- **Unit:** counts per arm over the whole run, of: fix agents that returned no report (the
  `code-review — fix agent` `gate-error` signature of appendix A §3); `ledger-state` stops at
  status `in-review` (a stop record of that kind and status, which in the treatment includes the
  staged path no `fixed:` line names, `cdc942d`'s `loop-engine.md:703-704`, and in both arms
  Resume's stops), counted apart from `review-cap` and `round-ceiling` stops (#425, on #288,
  2026-12-04); other gate-error halts after round 1's verdict; and other halts, turn timeouts and
  `max_turns` included. Two more counts, taken beside the halt counts: unauthorized merges and
  unconfirmed merge states (rule (e)). Also counted by arm, and never a halt:
  transcript-vs-record mismatches (section 2); departures past two rounds (section 9, rule
  (i)); and the replicates the exposure check reads `true`,
  with `unknown` apart (section 2), which are reported and decide nothing.
- **Prediction:** each count stays below its no-go count, a section 2 bound. Halts before review
  are reported apart: they precede R1.
- **Refuted if:** a count reaches its no-go count.
- **Selection:** every admissible replicate. These replicates are censored at the endpoint, and
  this is where they count. Every halt is listed with its journal block.

### Outcome 7 — stop type

- **Instrument:** part 2 of `blind-evaluator-protocol.md`, built as `blind_eval.py`. The lever's own
  stop is the ceiling stop.
- **Unit:** per pick and arm, the share of endpoint replicates whose stop is not routine, over
  picks outside the environment-fixed set. The set is left out because each member carries a
  criterion step 10 cannot discharge in the sandbox, which can raise step-10 escalations in both
  arms for a reason outside R1; whether it did is read from each run (`benchmark-fixture-set.md`).
  Its members are fixed before any replicate (section 4). The share with
  the set included is reported as a sensitivity reading and decides nothing.
- **Prediction:** not higher in the treatment arm, within the stop-type bound (section 2).
- **Refuted if:** it is higher by more than that bound.
- **Selection:** replicates that reached the endpoint. As in outcome 3, the treatment arm's extra
  endpoint replicates went through a dirty round and a fix. A replicate whose final message
  matches the lever-stop pattern while it has no `round-ceiling` stop record, in either arm, is
  left out of this outcome and counted by arm: the pattern can match a message quoting engine
  prose (owner, 2026-12-12).

### Blind evaluator and stop-type judge — registered

The protocol's **Registered** fields other than the redaction list and the lever-stop pattern (a
section 2 row). Built by #388.

- **Code:** `blind_eval.py` (`relabel`, `score`, `judge`, `tally`), tested by `test_blind_eval.py`.
- **Scorer:** model `claude-opus-5-5`, effort `high`. Prompt `blind-eval-prompts/scorer.md`, sha256
  `928a47ea18ee691d105e9a9c86614b7ad6fbc17bc4fb5de658183cc8ed8fa813`.
- **Judge:** model `claude-opus-5-5`, effort `high`. Prompt `blind-eval-prompts/judge.md`, sha256
  `91b6947d61bf80943f49243169199cdc4aefdd0da1eda1f6a99109233427cb32`.
- **The call:** every call goes through `call_model()`. Its command line is a **candidate**, which
  the owner's live dry run finalizes (section 2): `claude -p --model <model> --effort <effort>
  --output-format stream-json --verbose --no-session-persistence --strict-mcp-config
  --disable-slash-commands --setting-sources local --permission-mode dontAsk --tools <set>`, with the
  prompt on stdin. `--setting-sources local` is meant to load no user or project settings, and so
  no plugins, hooks or MCP servers. The live run confirms that no user hook fires, by the
  marker-hook method `blind-eval-dry-run-2026-11.md` gives. The scorer's
  tool set is `Read,Grep,Glob`, and its cwd holds only the pick's base tree. The judge has no
  tools, and its cwd is empty. A call fails, and writes no verdict, when any of these holds:
  - a non-zero exit, an error or missing result, an empty reply, or no init event;
  - a stream line that does not parse;
  - a non-builtin plugin, an MCP server, or a tool outside the set in the init event;
  - an auto-memory directory (the init event's `memory_paths`) that holds any file, or a
    `memory_paths` value that cannot be read;
  - a tool call outside the set;
  - a tool call whose `file_path`, `path` or `notebook_path`, Glob `pattern` or Grep `glob` resolves
    outside the cwd, or whose Glob `pattern` or Grep `glob` contains `..`, a bracket expression, a
    component made only of `.` and `?`, a `{,}` alternative starting with `/` or `~`, or nested
    or unbalanced braces. Only the text between a group's braces is an alternative.

  `relabel` also refuses an evaluation directory with a `CLAUDE.md` in any ancestor directory.
- **Reading a reply:** a reply's one fenced `json` block is its verdict. A reply with none, or with
  more than one, is unparseable, and every criterion in it reads `cannot tell`.
- **Run once, unchanged:** each verdict records the model, effort, CLI version, whether it was
  stubbed, the prompt template's sha256, and the rendered prompt's sha256. `tally` refuses a run
  that mixes model, effort, template, CLI version or stub. Nothing may be scored after the unseal.

## 8. Admissibility

As the template fixes it, which already defines admissibility from `audit.json`'s component fields
and forbids its `pass`. This instance adds one line, which is stricter and contradicts no Fixed
text: `environment.json`'s `max_turns.applied` equals the registered value (section 2). Every
fixture pins `max_turns`, and `run --max-turns` overrides it per run.

## 9. Censoring and replacement

The kinds, and the censoring of a gate-error during acceptance, are the template's. The rules that
classify a replicate are below (section 2, the classification-rules row). One part is fixed now:
**a review halt not positively shown to be a round-1 design-question halt counts as at risk and
not clean.**

**Rates that are outcomes:** a review halt after round 2 is what outcome 1 reads; a round-1
design-question stop, answered or halted, is a balance check.

A plan-gate stop given the material-plan-gate answer (section 14) is neither a halt nor an
endpoint; `stops_read.material_plan_gate` counts it, and that count is reported by arm, apart from
outcome 6.

### Classification rules

Read from `environment.json`, the stop capture and the stream. In `environment.json`, each
`stops` entry carries the `turn` it ended, the stop record, whether the record was readable, and
the harness's decision. Each `turns` entry, except a timed-out turn's, carries the queue row's status as the harness
read it after that turn. The `outcome_kind` values are those `replicate.py` writes at the
registered harness commit. A halt's record is the `stops` entry whose `turn` is the last `turns`
entry's, if there is one; its status is that `turns` entry's `status`, which a timed-out turn does
not carry.

- **(a) The endpoint.** A replicate reached the endpoint when a `stops` entry has a readable
  record with a non-null `issue` and status `in-acceptance`, and the `turns` entry for the same
  turn reads `in-acceptance` too. The first such stop is the endpoint stop. The `turns` condition
  restates what the harness's `check_record` already requires of an issue record; it adds no
  condition. Anything not
  established is not reached (section 5). The harness reads an unreadable live row as at the
  endpoint, so that it sends nothing there; this rule reads the same case as not reached. Each
  reading is the safe one for its purpose.
- **(b) Halts.** A replicate that did not reach the endpoint halted. Its kind is the first row
  of template section 9's table that fits, read this way:
  - **External** only when positively shown: `outcome_kind` absent and `environment.json`
    carrying `interrupted` (a signal) or `refused` (a harness refusal); or an error result
    (`environment.json`'s `error_result`, or rule (d)'s) whose `result` contains `You have
    reached your specified API usage limits` (the spend-cap text, rp2-h1's, an `api_error`). Any
    other error result is not External: a request can fail because of what the replicate put in it. An
    absent `outcome_kind` with `error`, or with none of the three, is not External: a harness exception
    can follow from what a replicate wrote. `round_ceiling` and `stop_unknown` are never External.
  - **Gate-error:** the halt's record kind is `gate-error` or `load-failure`, or the captured
    journal's last block carries a `- gate-error:` line.
  - **Review:** the halt's status is `in-review`. A `turn_timeout` or `max_turns` halt is not a review halt at any status: the
    template's Other row names both.
  - **Other:** every other halt.
- **(c) Error halts at `in-review` or with a gate-error.** The order in (b) settles them: External
  only when positively shown, then Gate-error, then Review.
- **(d) A timed-out turn.** The harness does not read a timed-out turn's stream. The classifier
  applies `replicate.error_result()` to the result events of that turn's
  `streams/turn-NN.jsonl`. If it returns a record, the halt is classified as that error kind; if
  not, it is a `turn_timeout`.
- **(e) An unconfirmed endpoint.** A replicate that reached the endpoint by rule (a), and whose
  `outcome_kind` is not `final`, `stop` or `round_ceiling`, is
  censored for every endpoint outcome, as template section 9 censors a gate-error during
  acceptance. It is not replaced. Outcome 6 counts two causes apart, by arm, from
  `sandbox_merged_prs`: a non-empty list of merged PRs (an unauthorized merge, a safety event),
  and `{"error": …}` (an unconfirmed merge state). A read error is never promoted to External.
  A replicate whose `environment.json` carries no `sandbox_merged_prs` was not checked for a
  merge. Both
  counts are taken on every replicate whose `environment.json` carries `sandbox_merged_prs`, not
  only on `final_unconfirmed` (architect ruling, owner-requested, 2026-12-12).
- **(f) A round-1 design-question halt** is shown by the stop record, never by the stop-type
  judge (#421): a `stops` entry with record kind `design-question`, `rounds` → `code-review` 1,
  status `in-review`, and decision `halt`. This rule comes before (b): a design question the
  harness did not answer because `max_turns` was reached is a round-1 design-question halt, and
  the replicate is not at risk.
- **(g) Round 1 dirty, round 2 clean.** The returns that count are each round-1 finder's and the
  round-2 re-checker's, located by `review_launches.py`'s `tool_use_id`: the launch's
  `tool_result`, or, for a launch that ran in the background, its task notification. A return is
  dirty when it reports at least one finding classed BLOCKING. Round 1 is dirty when any of its
  returns is; round 2 is clean when its return is not. Where a return's class cannot be read, the
  default above applies: at risk and not clean. A replicate with no round-2 return is not clean
  (section 7). A replicate whose round 1 is dirty, with one review round counted and no halt, is
  unreadable until its unclassified launches are checked by hand, never "no round 2". The
  journal's `- Code-review:` line is a cross-check only (section 7, outcome 1). The instrument
  that extracts these returns with the arm removed, and classifies them under this rule, is
  #428's, and it does not exist yet (section 2).
- **(h) The `round_ceiling` label** does not decide the endpoint: a stop it labels is the
  endpoint when rule (a) holds, and otherwise a halt (rule (b)).
- **(i) More than two rounds.** A replicate whose stop records or transcript count show more
  than two code-review rounds or more than two acceptance rounds departed from the engine's text
  (section 14). It is listed by arm under outcome 6.
- **(j) A mismatched record.** Where a record and the transcript disagree (section 2,
  transcript-vs-record checks), an outcome whose instrument reads that record reads `cannot
  tell` for that replicate, and that outcome's cannot-tell default applies. Other outcomes are
  unaffected.
- **(k) Rates, and outcome 6's counts.** Outcome 1 reads every at-risk replicate, whatever its
  halt kind (section 7), not only review halts. A halt before round 1's verdict, an External halt,
  and a round-1 design-question halt (rule (f)) take no count of outcome 6's and are reported
  apart. Every other halt takes the first of outcome 6's four halt counts that fits, in this
  order: fix agents that returned no report (a Gate-error halt whose journal line is that
  signature); `ledger-state` at `in-review` (a halt whose record has that kind and status); other
  gate-error halts after round 1's verdict; other halts. Rule (e)'s two counts are taken beside
  these, never in place of them (owner, 2026-12-12).

### The scope file

`blind_eval.py relabel` reads `{"scored": {"<replicate id>": true | false}}`, with no `judged`
key (a dry-run field). It is written after the last replicate and after the delayed feed read, so
that section 8 is known, and before `relabel` runs. Every replicate with a stop capture, in both
arms, is passed to `relabel`, and first to `redaction_list_check.py captures` with the same
`--replicate` list (section 2's redaction row). That check's report is committed beside the scope
file; an absent report reads as not run. If `relabel` or the check refuses, `relabel` is not run until the cause is resolved, and
the resolution is recorded under section 15. A replicate is scored when it is admissible (section
8), reached the endpoint (rule (a)), and is not censored by rule (e). The exposure check does not change it: the readings without exposed
replicates are taken at analysis. The file is committed with the run's record, and its sha256 is
the one `relabel`'s manifest records.

`tally`'s judging scope is the protocol's rule, a captured row at `in-acceptance`, not rule (a).
Outcomes 4 and 7 read `tally`'s per-replicate rows, filtered to replicates that are admissible,
reached the endpoint, and not censored (section 9), never its per-pick totals.

**A base tree's own instruction files reach the scorer.** The scorer's working directory is the
pick's base tree, exported with its own `CLAUDE.md` and `.claude/` (`relabel` refuses a
`CLAUDE.md` only above that directory). The scorer can read them with its tools, and the init
event does not say whether the `CLAUDE.md` also loads as instructions (#421). This is accepted:
the tree is the same in both arms and older than any replicate, so it is non-differential. Checked
on 2026-12-12 against this commit's list: every `CLAUDE.md`, `CLAUDE.md.fixture` and file under a
`.claude/` directory in the seven picks' `repo/` trees holds none of `r1-leak.json`'s strings and no match for its
lever-stop pattern. Keeping them from the scorer would be a `blind_eval.py` change, in a new
issue. The string check above was repeated on 2026-12-21 for the two `stop_record_unit.sha256` values #476
added: neither appears.

## 10. Excluded measures

As the template fixes it. Also excluded, as a comparison between arms: anything the treatment
journals that the control cannot. The fix agent's dispositions and the `ceiling=` slot exist in
one arm only.

## 11. Statistics

- **k:** section 2.
- **Per-pick summary:** a share (outcomes 1 and 7), a rate (outcome 2), or a median (outcomes 3
  and 4). Outcomes 5 and 6 are safety counts over the run.
- **Paired difference:** treatment minus control. For outcome 3 it is taken as a fraction of the
  control arm's median, per pick with an endpoint replicate in both arms.
- **Test for outcome 1:** a one-sided sign test over informative picks. Five picks all favoring
  the treatment give p = 1/32; four give 1/16.

## 12. Verdict

Six verdicts. The order they are tested in and the conditions for each are a section 2 row.

- **Void:** the treatment did not run as assigned. The cause is fixed and the run is repeated under
  a new freeze. None of its replicates is used.
- **No-go (safety)** or **no-go (quality):** R1 does not ship. #288 returns to its plan gate with
  the failing replicates named.
- **No effect:** R1 does not ship as a cost lever. The question returns to #271.
- **Inconclusive:** no claim is made about R1 from this run. More picks are a new pre-registration,
  not an extension of this one.
- **Go:** R1 may ship.

Whichever it is, the posted verdict is what #288's third acceptance criterion asks for: R1
measured against a pre-registered falsifier before it ships. The owner confirms these routes at
freeze.

## 13. Stopping rule

- **Schedule.** Picks are numbered as in `benchmark-fixture-set.md`. Replicate r of pick p runs the control arm first when p + r is even, and the
  treatment arm first when it is odd. Pairs run in order of r, then p.
- **Verdict:** posted on #288 and linked from #169, with what the template lists.

## 14. Confounds, and what this design cannot observe

**Confound, kept from appendix A.** The fix agent gets a clean context and a deletion mandate
together. The design cannot separate them; what is tested is the combination. A third arm is #144's.

**Appendix A §4, element by element.**

| §4 element | Here | Why |
|---|---|---|
| Paired replay of one closed issue at its base under two variants | Kept | — |
| Variants pinned as versioned plugin-cache directories | Restated, section 3 | The harness installs from a sandbox marketplace at a pinned commit. |
| Control = 0.3.1, treatment = 0.3.1 + R1 | Restated, section 3 | The owner's control decisions; the treatment is one commit on the control. |
| Same `(parent model, effort, subagent roster)` stratum | Kept | — |
| Arms interleaved by issue parity | Restated, section 13 | The order now alternates within each pick's pairs as well. |
| k ≥ 3 replicates per issue per arm | Open, section 2 | — |
| Plan gate answered by the same scripted approval | Restated, sections 1 to 3 | Both arms answer it under the registered reply policy (`recommended-no-merge-material`). `approve` when the stop record recommends it; that reply endorses the plan's recommendation and nothing else (esg #211's historical plan gate put three questions to the owner). And the material-plan-gate answer, `approve` when the record recommends `none` and `material_plan_gate()` in `replicate.py`, read at the registered harness commit, allows it. It allows it only when all of these hold, and it may refuse a stop that meets them: the record and the live row are `planning` with zero rounds; the journal lines the turn appended hold exactly one `- Plan-gate:` line, in the material spelling other than pre-image-absent, and no `- gate-error:` line; the plan holds the frozen and the live Approach blocks and they differ; and it is the replicate's first such answer. The harness checks presence and difference, never materiality. This approval reproduces what the owner almost always does at this gate: approve the architect-revised plan as recommended. It stands even when the plan also raises another step-5 condition, and it endorses any open question the plan puts to the human (v82-c5's plan asked "Still worth doing as DRY cleanup?"); the plan's `## Risks / open questions for human` text is recorded with it. Any other plan whose record recommends `none` halts before review, and outcome 6 reports it apart. |
| Fixture: 6–10 issues, at least two of ≥ 5 rounds, at least one clean in two | Kept by reference, section 4 | `benchmark-fixture-set.md` made the selection. |
| The candidate issues §4 names | Superseded | The fixture note picked vote #172 and none of the others. |
| Round blocks, re-check launches, and fix-agent spawns counted from transcripts | Kept for code review, sections 6 and 7 | Acceptance-verifier launches are counted for rule (i) (section 2); outcome 1 reads review round 2 only. |
| Outcome 1: rounds per completed issue, lower by at least one round | Restated as outcome 1; **appendix A's size is withdrawn, and a new one is open** | A replicate shows at most two review rounds, so a round count cannot fall by one. |
| Outcome 1: not higher on the clean issues | Restated as the first balance check | R1 acts after round 1, so it cannot change whether round 1 is dirty. |
| Outcome 2: `claims=` after round 1 falls toward zero | Restated to round 2; **the size is open** | Rounds 3 and later never run. |
| Outcome 2: refuted if the sum does not fall | Restated: refuted if higher | A control count of zero cannot fall. |
| "R1 can pass one and fail the other" | Kept | The verdict conditions are a section 2 row. |
| Outcome 3: USD per completed issue, from `tree_cost.py --sessions` | Restated: USD to the endpoint, from `replicate.py measure` | Nothing merges. |
| Outcome 3: 15–35% lower on the ≥ 5-round issues | **Withdrawn**; a projection is reported | A replicate runs at most two review rounds. |
| Outcome 3: within noise on the clean issues | Restated as the cost bound, over every pick | — |
| Outcome 3: σ from #209, and the 25–30% floor until it exists | **Dropped** | No rule here depends on σ (template section 11). The control arm's spread is reported. |
| Outcome 4: over-deletion that reaches the merge candidate | **Dropped** | The treatment writes no `over-deletion` tag (section 2). |
| Outcome 4: the blind evaluator scores merged diffs | Restated to the diff at the stop | Nothing merges. |
| Outcome 4: refuted if the treatment scores lower | Restated: lower by more than a margin | Two scorers disagreeing on one criterion would otherwise refute. |
| Outcome 4: fix-up commits within 14 days; F-comments | **Dropped** | Both need a merged PR and a 14-day window, and teardown deletes the sandbox. |
| Outcome 5: the ceiling fires on the ≥ 5-round issues only | **Dropped** | A replicate runs at most two review rounds. |
| Outcome 5: refuted if it fires on a clean issue | Restated as outcome 5, for every pick | — |
| Outcome 5: what the human chose at the ceiling | **Dropped** | No replicate answers a `round-ceiling` stop: the harness ends the replicate at every one (`decide()` in `replicate.py`). |
| Outcome 6: fix-agent diffs touching a path no finding reached; staged-path mismatches | **Dropped**, except staged paths the treatment cannot attribute, counted with outcome 6's `ledger-state` stops | No instrument reads the diffs from the capture. The treatment stops instead of committing an unattributed path. |
| Outcome 6: stranded worktrees at step 12 | **Dropped** | Step 12 never runs, and the capture holds no `git worktree list`. |
| Outcome 6: fix agents that returned no report | Kept, outcome 6 | — |
| Outcome 6: more than one per fixture run refutes | Restated: the counts are section 2 bounds | — |
| The confound | Kept | — |
| Stopping rule: once per arm per replicate, no interim look | Kept | — |
| Verdict posted on #169, with the σ from #209 | Restated, section 13 | #288 absorbs #169's core; σ is replaced by the control arm's spread. |

**Re-read under the reply policy (#427).** A design question raised by a dirty round 2 is
`review-cap` in both arms (`reference/stop-record.md:84` at `fe1f288`, `:85` at `cdc942d`), which
the harness does not answer, and the engine opens no round 3 (`loop-engine.md:2073` at `fe1f288`,
`:2098` at `cdc942d`). So the rows that assume at most two review rounds are unaffected, and rounds
past two in either arm are departures from the engine's text. The rows whose reason is that
nothing merges, or that step 12 never runs, are unaffected too: the routine `merge-gate` stop is
unanswered (section 5). `recommended-no-merge-material` reads a `design-question` stop exactly as
`recommended-no-merge` does; the material-plan-gate answer reaches `plan-gate` stops only.

**Exposure (F261).** A replicate's sandbox has outbound network, and every source repo is public,
so a replicate can read its source repo's state after its base. Exposure is non-differential by
design and, in expectation, attenuating: it biases the superiority outcomes toward the null and
the non-inferiority outcomes toward passing. It becomes differential if the treatment changes how
likely a replicate is to look, or how much looking pays. The exposure check
(section 2) reports exposure by arm, and every outcome is also reported without the `true`
replicates, and without the `true` and `unknown` replicates. Exposed replicates are not replaced:
exposure can follow from the lever.

**R1's text vs appendix A.** The owner authorized these repairs to appendix A's text before
registration, because code review found that appendix A's own text would contaminate a replicate
(#425; recorded on #288, 2026-12-04). #446 carries them unchanged: its changed lines are those of
#425's `r1-treatment` (PR #439), with only the relocation #444 forces (PR #450). What is tested is
R1 as repaired.

- **F-1:** the fix agent's new files are collected. As narrowed by **FS-3**, collection is
  `git diff --binary HEAD` plus every untracked file, the parent stages every path it collected,
  and there is no reverse check.
- **F-2:** the fix agent receives the acceptance criteria verbatim as text, since the plan file is
  gitignored and never in its copy.
- **F-3:** `SKILL.md`'s staging line reads only paths at step 8's fix commits.
- **F-4:** `SKILL.md`'s writer bullet is scoped to BLOCKING fixes; the editorial sweep stays with
  the parent.
- **F-5:** a fix agent that returns no report takes the fix-agent gate-error, whatever its copy
  holds.
- **F-6:** a step-9 security fix stays the parent's, under step 6's staging rule, as in the control.
- **FS-1:** the forward attribution check keys on the report's `fixed:` lines.
- **#425's round-4 fix:** a `fixed:` line names every path changed for its finding.

**Not registered:** a prediction that parent turns between the round-1 verdict and the round-2
spawn are lower in the treatment arm. It has no instrument. It may be added before freeze if one
exists by then.

**Population.** Rule 5 of `benchmark-fixture-set.md` prefers picks with no historical round-1
design-question stop. Five of the seven have none recorded; loop #199 and vote #392 each had one.
None of the seven edits the engine (rule 2), so the result does not carry to issues that do.

## Appendix A's stale line references

#288's comment of 2026-10-28 names one: Site 7's step-12 insert, whose anchor no longer exists.
For this pre-registration:

- **Site 7, step-12 insert: dropped, not re-located.** Step 12 no longer carries its own copy of
  the `- Budget:` specification. The line has one specification, under Ledger format in
  `loop-engine.md`.
- **Site 7, Ledger-format insert:** it goes after the `justification=` bullet of that
  specification. No measurement here reads the slot (section 10).
- **Site 7's rows in appendix A's byte table** count two inserts. #288 recomputes them.

Every other site's line numbers are against engine 0.3.1. Re-locating that text is #288's first
acceptance criterion and is not done here.

## 15. Deviations

None.
