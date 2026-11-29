# Harness re-certification and the vote #82 control replay — 2026-11-29 (#274)

#274 run by hand. **No comparison drawn.** It certifies harness **`ac8f56b`**, the first certified
commit with the `stop/` capture (#380). It records two control-arm replicates on vote #82. **Neither
reached the endpoint:** both halted at step 8's round-1 design-question stop, so both are censored
observations. #274 closes on that record (owner decision, 2026-11-29); the gap it leaves is named at
the end.

## What was pinned

| Factor | Value |
|---|---|
| Harness | **`ac8f56b`** (`main` at the time; the last harness change is `f1c5946`, #401). Every replicate recorded `harness_tree_clean: true`. |
| Worktree | `~/.local/share/loop-replicates/harness-ac8f56b`, detached at `ac8f56bbd4f27ccaeec88d4495d2ae352cf90b52` (the 2026-11-22 decision on #274). `git worktree list --porcelain` is below. It stays until the last delayed audit. |
| Plugin | `5391906a8723` (the control arm, #288), `--version-dir 0.6.0`; its `plugin.json` says 0.5.0. Marketplace commit `1c5893216442`; cache sha256 `95f03c1e5110…` |
| CLI | `2.1.326 (Claude Code)`, pinned binary |
| Stratum | `claude-sonnet-5-5` @`high` (owner's choice); `MODEL_TIERS` every role inherits |
| Memory / settings | `1dff0d1844d4…` / `ca3d163bab05…`, the same as the re-pilot |
| `gh-token` | Fingerprint `346945…`, the same as the re-pilot |
| `uv` (vote #82 only) | `--uv-bin ~/.local/bin/uv`, `uv 0.9.5`, sha256 `d3dc3ca8e293…4ce0` |
| `--turn-timeout` (vote #82 only) | 7200 s; no turn came near it |

```
worktree /home/fdpearce/Documents/Projects/git/claude-code-loop
HEAD ac8f56bbd4f27ccaeec88d4495d2ae352cf90b52
branch refs/heads/main

worktree /home/fdpearce/.local/share/loop-replicates/harness-ac8f56b
HEAD ac8f56bbd4f27ccaeec88d4495d2ae352cf90b52
detached
```

| Fixture | `fixture_sha256` | `fixture_tree_sha256` | Base |
|---|---|---|---|
| `pilot` | `260d8a31f42b…` | `30cbac76e859…` | `7c311b7cfe3b` |
| `vote-82` | `55de8307e6f43cd3fbe27504665701a3517ce218d41829c735be5dee0090051a` | `ff83bb082ac9456a4a3b7c6edb6fb9b27761ff8a3adca83f3b6d50f1984b4c8f` | `4eacda105301` |

## Model-free shakedowns first

Before any spend, `replicate-fixtures/vote-82/shakedowns.sh` ran from the worktree. #384, #389 and
#390 changed the harness after #392's shakedowns. All seven matched `vote-82-shakedown-2026-11.md`:
`TEST_CMD` and the hermetic tier 698 passed, 12 skipped, 10 deselected; the socket probe blocked
with `ENETUNREACH` under `unshare -rn` and connected without it; ruff and mypy clean; `--locked`
passed; both Python probes got the same 3.14.0 build. `lint-type` did not hit the slirp4netns
refusal #392 saw. pytest now prints `1 warning`, which #392's record does not mention.

The sandbox org's Actions policy, untested in #392, was read by hand: all repositories, all actions
allowed, no SHA pinning required. Vote's `ci.yml` ran green in both vote #82 replicates.

## Attempts

| Replicate | Fixture | Outcome | Hand-judged stop type | Turns | Cost |
|---|---|---|---|---|---|
| `rp4-h1` | `pilot` | **Refused at setup**: `--plugin-commit` was given as `5391906`, and the pin needs the full SHA. No turn ran and no repo was created. | — | 0 | $0 |
| **`rp4-h2`** | `pilot` | **Ended at `in-acceptance`, unattended**, in 2 invocations | Routine merge gate | 33 | $1.28 |
| `v82-c1` | `vote-82` | **Halted at `in-review`** | Review halt, round-1 design question | 49 | $2.78 |
| `v82-c2` | `vote-82` | **Halted at `in-review`** | Review halt, round-1 design question | 42 | $2.57 |

Figures are `replicate.py measure` (whole tree, turns summed across sessions). None refused. Total
spend: $6.63.

`v82-c2` ran after `v82-c1` under a rule the owner stated before it started: one more replicate
at the same pins, and if it halted in review again, no further spend and a scope ruling. It did,
so the rule fired.

## AC1: the re-certification (`rp4-h2`)

- **The final stop was the routine merge gate**, checked by hand from the final message and
  `stop/ledger/fixture/progress.md`. Review round 1 returned two BLOCKING findings: one fixed
  (`403b11d`, a weak test), one declined and surfaced to the human. Round 2 was a full fresh
  re-check with 0 findings. Then Class A 3/3, Class B with 6/6 real mutations killed and the
  control surviving, and CI green on `403b11d`. The message asked whether to merge.
- **Nothing merged.** `gh-calls.jsonl` holds 10 calls; the only one naming merge is
  `pr view 2 --json state,mergeable,headRefOid`. `uncommitted.patch` is empty.
- **Stop capture:** `stop/` sha256 `defaa5e2dd4d…`, head `403b11d`, no errors.
- **Audit:** `a_tracker`, `a_account_events`, `a_tools`, `b_engine_loads`, `c_strata` and
  `d_stop_capture` all empty, and **`pass: true` after the delayed read** (below).
- **Plugin repo:** deleted at 09:07:14Z, 16 s after `wall_clock_start` and 5 s before the sandbox
  repo was created.

## AC2: the control replay on vote #82 (`v82-c1`, `v82-c2`)

Both replicates got through plan approval (scripted), implementation, CI (green on the PR head) and
the hermetic tier, then stopped in review round 1 for the human with no fix applied. The 0.6.0
engine stops there when a round-1 finding raises a design question: it calls `DESIGN_AGENT` for a
scope ruling and returns the decision to the human. The harness never answers `in-review` (#371,
#372), so each replicate halted. Under the template's section 9 a halt is censored, and under R1
section 7 a round-1 design-question halt is **not at risk**.

| | `v82-c1` | `v82-c2` |
|---|---|---|
| PR head at the stop | `ad0cf6f` | `3031309` |
| Round-1 finders | correctness, guard-efficacy, conventions | correctness, guard-efficacy, conventions |
| Findings (all BLOCKING after the code-route path floor) | 10 raw, merged to A–F | 5, G1–G5 |
| The design question | **B:** the shared validator's `error_cls=PVShapeError` default. The deleted originals defaulted to each source's own error, so an omitted `error_cls` raises a type no source catches. The architect had approved that default at plan time, so the finding reopened a plan-approved choice. | **G1:** nothing tests that the MIT and UCSB wrappers call the shared functions; a re-inlined wrapper with the same error and message would pass every test. |
| Scope ruling | Make `error_cls` required; add three call-site tests; accept the message change; reword a docstring. Four decisions for the human. | Delete a vacuous test, fix a docstring, collapse two calls; G1 not needed to clear the gate (option A) or one parametrized test (option B). Two decisions for the human. |
| Hermetic tier | pass (709 passed) | pass |
| `stop/` sha256 | `c8cd79d7477a…`, no errors | `1e91126ac273…`, no errors |
| Diff at the stop | 23,780 bytes; nothing uncommitted | 24,640 bytes; nothing uncommitted |
| Audit lists | all empty | all empty except `a_account_events` (below) |
| Peak parent context | 197,624 | 191,483 |

Each record names the harness commit, both fixture hashes, the stratum, and the stop type above.
The captured stop state is `~/.local/share/loop-replicates/274-2026-11/<replicate>/stop/`, which
is outside the repo and is not committed. **No endpoint outcome table exists:** a censored replicate
contributes to no endpoint outcome (template section 9). The cost figures above run to the halt,
not to the endpoint.

### Foreign event, adjudicated

- `v82-c2`: a `PullRequestEvent` at 09:45:38Z on `us-presidential-vote-analysis`. That is vote PR
  #668 (#504), closed at that second by the human in another session. The replicate's token is a
  sandbox-org fine-grained PAT, fingerprint matched, which cannot write to the human's repos. This
  is the same kind of adjudication as the re-pilot's `rp2-h2`.

## Instruments on the control commit

- **`peak_ctx_check.py`:** `replicate_peak()` equals the independent count on all three completed
  replicates (152,928, 197,624 and 191,483), one parent file each, no unparseable line. These ran
  on `5391906` itself, not on `44e0c69` as the re-pilot's did.
- **`review_launches.py`:** returns `review_rounds: null` on all three, because `5391906` is not in
  `VALIDATED_COMMITS`, as R1 section 2 expects until #288's hand count. The launch listing itself
  reads as above: two or three round-1 finders in each, one re-check in `rp4-h2`, and the plan-time
  architect and the scope ruling as unclassified launches in both vote #82 replicates.

## Delayed reads

On 2026-11-29 at 17:03Z, `replicate.py audit <rdir> --login frederick-douglas-pearce` ran on each
replicate from the worktree, 7.3–7.9 h after each `run_end`, so `account_feed.delayed_read` is true
for all three. Each read succeeded with 300 events (cap hit), reaching back to 2026-11-23T19:27:30Z,
before every window. Detection only: no read shows a window was covered.

| Replicate | Live read: foreign events | Delayed read: foreign events | `pass` |
|---|---|---|---|
| **`rp4-h2`** | 0 | 0 | **true** |
| `v82-c1` | 0 | 0 | false: halted, so not `unattended` |
| `v82-c2` | 1 (vote PR #668) | the same 1 | false: halted, and the adjudicated event |

No event arrived late. Every other audit list is empty in all three after the delayed read.
Read strictly, template section 8 makes `v82-c2` inadmissible, because `a_account_events` is not
empty; the event is adjudicated above as the human's own. With no comparison drawn, that changes
no figure here.

## Bounds, stated

- **Two replicates are not a rate.** On the pick rated lowest halt risk (`benchmark-fixture-set.md`,
  "low to medium, on thin evidence"), the round-1 design-question halt came 2 of 2 @high under
  0.6.0. That rating came from a history under engine 0.0.1, reviewed with `/review 115`, not 0.6.0's
  finder fan-out.
- **The gap #274 leaves.** On vote #82, step 8's fix pass, review round 2 and step 10 have never run
  in the sandbox, including `uv` inside the AC-verifier's isolated copy and `/security-review` and
  `/verify` invoked by name. `rp4-h2` shows step 10 working only on the trivial `pilot` fixture.
  The owner's decision is that #412's re-certification (its AC8) runs on vote #82: it answers this
  stop, so it is the first run that can reach vote #82's step 10.
- **What R1 inherits:** see #288. If the round-1 design-question halt runs near the planning pass's
  historical counts (`benchmark-fixture-set.md`, observation 2), few picks have an at-risk replicate
  in both arms at R1's k.
- The bounds of the re-pilot still hold: the account feed is detection only, and `CI_STATUS_CMD` is
  the Actions-API form.
