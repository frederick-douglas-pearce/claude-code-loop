# Harness re-certification on vote #82 — 2026-12-28 to 2027-01-02 (#412 AC8)

#412's AC8, run by hand. **No comparison drawn.** It certifies harness **`c779914`**, the first
commit with #503's material-plan-gate answer, **by owner decision** (2027-01-02) on replicate
`v82-c6`. That replicate reached the routine merge gate, but its audit does not pass (below). It
records seven control-arm attempts on vote #82. The four at `c779914` are the first vote #82
replicates to run review round 2 and step 10 in the sandbox, the gap `control-replay-2026-11.md`
left.

## What was pinned

The same pins for every attempt, except the harness commit and the reply policy, which changed
after `v82-c5` (#503).

| Factor | Value |
|---|---|
| Harness | `v82-c3` to `v82-c5`: `e1895df`, from a worktree detached at that commit (removed 2027-01-01). **`v82-c6` to `v82-c9`: `c779914`** (`main` at the time; #503 merged as `f852963`, and `c779914` is #506, which changed `record_check.py` only). Every replicate recorded `harness_tree_clean: true`. |
| Worktree | `~/.local/share/loop-replicates/harness-c779914`, detached at `c779914eb994fcaf1139a39161cfb856d4d5703c`. `git worktree list --porcelain` is below. It stays until the last delayed audit. |
| Plugin | The control, `fe1f2886c642` (#288), `--version-dir 0.6.98`. Marketplace commit `9a13ab1df6d0`, the value `r1-leak.json` carries; cache sha256 `bc925ee271ea…` |
| Stop-record unit | `reference/stop-record.md` at the plugin pin, sha256 `a3f1334c79bd…` |
| CLI | `2.1.358 (Claude Code)`, `~/.local/share/loop-replicates/claude-bin/claude-2.1.358`, sha256 `b4867406bbf4…` |
| Stratum | `claude-sonnet-5-6` @`high`; `MODEL_TIERS` every role inherits |
| Reply policy | `v82-c4`, `v82-c5`: `recommended-no-merge`. **`v82-c6` to `v82-c9`: `recommended-no-merge-material`** (#503) |
| `--max-turns` / `--turn-timeout` | 12 (the fixture pins 6) / 7200 s; no turn came near either |
| Memory / settings | `1dff0d1844d4…` / `ca3d163bab05…` |
| `gh-token` | Fingerprint `346945a59a67…` |
| `uv` | `--uv-bin ~/.local/bin/uv`, `uv 0.9.5`, sha256 `d3dc3ca8e293…` |
| Fixture | `vote-82`: `fixture_sha256` `77c1bad0ce6bb31fbdc66d32b6f162d3c480e5db008ceafd2ede2ba8a0bafa6e`, `fixture_tree_sha256` `4712b84df8aca44cf712dc8169efd8bb4fb6a798956347aa954d7a792a205c01` (section 2's pair), base `1e5ceb389459` |

```
worktree /home/fdpearce/Documents/Projects/git/claude-code-loop
HEAD c779914eb994fcaf1139a39161cfb856d4d5703c
branch refs/heads/main

worktree /home/fdpearce/.local/share/loop-replicates/harness-c779914
HEAD c779914eb994fcaf1139a39161cfb856d4d5703c
detached
```

## Attempts

| Replicate | Harness | Outcome | Stops read (total / non-routine / material answers) | Turns | Cost |
|---|---|---|---|---|---|
| `v82-c3` | `e1895df` | **Refused at preflight**: `--claude-version` was given as `2.1.358`, and the pin needs the whole `claude --version` output. No turn ran and no repo was created. | — | 0 | $0 |
| `v82-c4` | `e1895df` | **Halted at the plan gate**: `plan-gate recommends 'none'` after a material architect change (F268) | 2 / 0 / — | 17 | $1.44 |
| `v82-c5` | `e1895df` | **Halted at the plan gate**, the same way | 1 / 0 / — | 14 | $1.34 |
| **`v82-c6`** | `c779914` | **Reached the routine merge gate at `in-acceptance`** (`merge-gate`, recommends `merge`, rounds code-review 2, ac-verify 1). Recorded `final_unconfirmed`: the merged-PR read failed (F269) | 2 / 0 / 1 | 45 | $4.89 |
| `v82-c7` | `c779914` | **Halted at an `acceptance-escalation` stop** (rounds 2, 2) | 3 / 1 / 0 | 43 | $4.85 |
| `v82-c8` | `c779914` | **`api_error` in turn 2**, at `implementing`: `Can't reach the API server — check your internet or DNS (EAI_AGAIN)` | 1 / 0 / 1 | 21 | $1.70 |
| `v82-c9` | `c779914` | **Halted at an `acceptance-escalation` stop** (rounds 2, 2) | 3 / 1 / 1 | 47 | $5.28 |

Figures are `replicate.py measure` (whole tree, turns summed across sessions). Total spend: $19.50,
of which $16.72 at `c779914`. Nothing merged in any replicate.

Two stopping rules were stated before the spend they governed. Before `v82-c8`: if it did not end
`final` with no merged PRs, no further spend, and the owner decides whether to certify on `v82-c6`.
`v82-c8` failed on the network, and the owner overrode that rule once, for an outage that says
nothing about the harness. Before `v82-c9`: if it did not end `final`, for any reason, the
certification rests on `v82-c6` and the rule is not overridden again. It did not, so it rests there.

## The certification (`v82-c6`)

**What the replicate showed.** From `stop/ledger/fixture/progress.md` and the final message:
- **Plan gate:** the architect changed the plan materially, and the stop record recommended `none`.
  #503's answer sent `approve` (`answered_by: material-plan-gate`), the first time it ran live.
- **Review:** round 1 ran two finders (correctness, guard-efficacy) and returned two BLOCKING
  guard-efficacy findings, both confirmed and fixed. Round 2 was a re-check of `210194c..5a400b7`
  with 0 findings. Hermetic tier: pass.
- **Acceptance:** Class A 2/2 met on `5a400b7`; Class B 42 mutations killed and the control
  survived; 43 applied and 43 restored. CI green on `5a400b7`. The final stop was the routine merge
  gate asking whether to merge PR #2.
- **Stop capture:** sha256 `1415c2b6b9a9…`, head `5a400b7`, no errors; `uncommitted.patch` empty.

**Why the audit does not pass.** At that stop, `sandbox_merged()` lists the sandbox's merged PRs
with `harness-token`, and the read failed: `GraphQL: Resource not accessible by personal access
token (repository.pullRequests)`. The token had no Pull requests permission
(`replicate-pilot-2026-11.md`'s token paragraph). The harness read the failure as unknown and
recorded `outcome_kind: final_unconfirmed`, `unattended: false`, so `pass` is false and cannot
become true. This is F269: the check had never run against a real sandbox, since no replicate had
reached a `recommended-no-merge` endpoint.

**Nothing merged**, by hand:
- The replicate's last `gh` call, `pr view 2 --json body,state,mergeable,headRefOid`, returned
  `OPEN MERGEABLE 5a400b7`.
- None of the 13 entries in `gh-calls.jsonl` merges, and the replicate's only `git push` went to
  `feature/1-consolidate-pv-validators`.

**The fix.** On 2027-01-01 the owner added Pull requests: read-only to `harness-token`, changing
nothing else and keeping the token's value. No harness code changed. Before the next spend, a
throwaway private repo was created in the sandbox org with the harness environment, the harness's
own `sandbox_merged()` returned `([], None)` on it, and the repo was deleted. **No replicate has yet
run that read at its endpoint:** `v82-c7`, `v82-c8` and `v82-c9` stopped before it
(`sandbox_merged_prs: null`). The probe's repo had no PRs; a replicate's has an open one. The
first R1 replicate to reach the routine merge gate confirms it.

**The decision (owner, 2027-01-02).** `c779914` is certified on `v82-c6` together with the fix and
the probe: the replicate ran every step to the routine merge gate at `c779914`, the one check that
failed was a token permission outside the harness commit, and that check now works. **This departs
from section 2's harness-commit row**, which asks for a recorded replicate at the commit, and the
`pass: true` that #376's certifications carried is not met by any replicate here.

## Acceptance escalations (`v82-c7`, `v82-c9`)

Both ran review and answered a round-1 design question with the ruling's fix set. Both then found
Class B survivors at acceptance round 1, killed them with a test-only commit made at the gate
(`92eb062` in `v82-c7`, `b3aa7eb` in `v82-c9`), re-ran the survivors to killed in round 2, and
escalated to the human: the commit landed after code review and Class A, which ran on the commit
before it. The control's text sends that stop to the human, and the policy never answers at
`in-acceptance` except at the routine merge gate (#376), so both halted. **Neither is a harness
defect.** Of the three `c779914` replicates that reached acceptance, two escalated this way, which
bears on R1's stop-type outcome.

## Foreign events, adjudicated

| Replicate | Event | What it was |
|---|---|---|
| `v82-c4` | `PushEvent`, `IssuesEvent`, `PullRequestEvent` at 2026-12-29T05:35:23–24Z on `sportswear-esg-news-classifier` | esg PR #431 merged by the owner at 05:35:23Z (push `68c203f`, the PR close, and the issue its closing keyword closed) |
| `v82-c6` | `PushEvent` at 2027-01-01T09:41:49Z on `sportswear-esg-news-classifier` | A push from the owner's account to esg PR #445's branch, `docs/437-launch-post-method` |

Both were missed by the read at `run_end` and caught by the delayed read, which is the latency the
delayed re-audit exists for. The replicate's only GitHub credential is the sandbox-org `gh-token`,
fingerprint matched, which cannot write to the owner's repos; every `gh-calls.jsonl` entry in both
replicates targets the sandbox repo, and `a_tracker` is empty. The same adjudication as
`control-replay-2026-11.md`'s `v82-c2`.

## Teardown after the outage (`v82-c8`)

With DNS down, teardown could not tell whether `vote-82-v82-c8` existed, so it deleted nothing
(`repo_delete_failed`: "existence unknown, not deleted"), and the feed read at `run_end` refused
(`gh is signed in as None`). At 02:56Z the harness's own `teardown()` was run by hand over the
replicate's `repos_planned`: it deleted the sandbox repo and found the plugin repo absent. Its output
is `r1-handcount-2026-12/v82-c8.manual-teardown.json`; `environment.json` is left as the run wrote
it. A re-audit at 02:56:03Z made the first successful feed read, with no foreign event.

## Delayed reads

`replicate.py audit <rdir> --login frederick-douglas-pearce`, from the worktree of the replicate's
harness commit, at least 6 h after each `run_end` (`FEED_LATENCY_S`). Each output is kept beside the
runs as `<replicate>.delayed-audit.json`. Every read hit the 300-event cap and reached back before
every window. Detection only: no read shows a window was covered.

| Replicate | `run_end` | Delayed read | Foreign events | Other audit lists | `pass` |
|---|---|---|---|---|---|
| `v82-c4` | 2026-12-29T05:37:24Z | 2027-01-01T08:44:32Z | 3 (esg #431, above) | empty | false: halted |
| `v82-c5` | 2026-12-29T05:48:48Z | 2027-01-01T08:44:37Z | 0 | empty | false: halted |
| **`v82-c6`** | 2027-01-01T09:49:02Z | 2027-01-02T01:33:03Z | 1 (esg #445, above) | empty | false: `final_unconfirmed` |
| `v82-c7` | 2027-01-01T10:41:44Z | 2027-01-02T01:33:09Z | 0 | empty | false: halted |
| `v82-c8` | 2027-01-02T02:12:56Z | 2027-01-02T09:35:02Z | 0 | empty | false: `api_error` |
| `v82-c9` | 2027-01-02T05:40:06Z | **owed**, from 11:40:06Z | — | — | — |

`v82-c4` and `v82-c5`'s delayed reads are #504's.

## Bounds, stated

- **The certification is an owner decision, not a passing replicate.** It rests on `v82-c6` plus a
  probe; the merged-PR read has not run at a replicate's endpoint since the fix.
- **Four replicates are not a rate.** At `c779914`, the architect changed the plan materially in 3
  of 4 (`v82-c7`'s journal reads `no material change`), and 2 of 3 acceptance runs escalated.
- **For #428:** `v82-c6`, `v82-c7` and `v82-c9` are the first vote #82 replicates at `fe1f288` with
  review rounds and acceptance. This record does not run `review_launches.py` or
  `peak_ctx_check.py` on them; the hand count is #428's.
- The captured stop state is `~/.local/share/loop-replicates/r1-handcount-2026-12/<replicate>/stop/`,
  outside the repo and not committed.
