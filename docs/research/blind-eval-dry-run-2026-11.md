# Blind evaluator dry run — #274's control replicates (#388)

**DRY RUN.** This exercises `blind_eval.py`'s pipeline (relabel → score → judge → tally) on two
captured replicates with every model call stubbed. **No model read anything, the scores and
categories below are canned, and no comparison is drawn.** It is #388's AC3. The live dry run, at
the registered model and effort, is an owner row in `r1-preregistration.md` §2.

## What ran on

- **Replicates:** `v82-c1` and `v82-c2`, #274's two vote #82 control replicates
  (`control-replay-2026-11.md`), captured at `~/.local/share/loop-replicates/274-2026-11/`. Both are
  control arm, and both halted `in-review` at the round-1 design-question stop. Each one's
  `stop/uncommitted.patch` is empty.
- **The protocol would score and judge neither.** Part 1 scores only a replicate that reached the
  endpoint, and part 2 judges only a row that was `in-acceptance` at its last stop. The dry-run
  scope file (`blind-eval-dry-run-2026-11/scope.dry-run.json`) puts both in scope for both steps,
  which only a dry run may do. That is the plan-time finding #388 recorded: without it, AC3's run
  would stop after relabel.
- **Inputs, all carrying `"dry_run": true`:** `criteria-vote-82.dry-run.json` (three criteria from
  vote #82's issue body, headed *not the registered list; the frozen list belongs to #288*),
  `leak.dry-run.json` (one synthetic redaction term and a synthetic lever-stop pattern; the real
  file is #288's `r1-leak.json`), `scope.dry-run.json`, and the canned replies in `canned/`.
- **Code:** branch `chore/blind-evaluator-build` off `main` at `6862dcf`. The prompt templates'
  sha256 are `scorer.md` `928a47ea18ee691d105e9a9c86614b7ad6fbc17bc4fb5de658183cc8ed8fa813` and
  `judge.md` `91b6947d61bf80943f49243169199cdc4aefdd0da1eda1f6a99109233427cb32`.

## Commands

The evaluation directory and the seal are written to a scratch directory outside any git worktree.
`relabel` refuses one inside a worktree.

```bash
D=docs/research/blind-eval-dry-run-2026-11
R=~/.local/share/loop-replicates/274-2026-11
S=<scratch dir outside any git worktree>
python3 docs/research/blind_eval.py relabel \
  --replicate control:vote-82:$R/v82-c1 --replicate control:vote-82:$R/v82-c2 \
  --criteria vote-82=$D/criteria-vote-82.dry-run.json \
  --leak-file $D/leak.dry-run.json --scope $D/scope.dry-run.json \
  --out $S/eval --seal $S/seal --dry-run
python3 docs/research/blind_eval.py score --eval $S/eval --model claude-opus-5-5 --effort high --max-calls 4 --stub $D/canned
python3 docs/research/blind_eval.py judge --eval $S/eval --model claude-opus-5-5 --effort high --max-calls 4 --stub $D/canned
python3 docs/research/blind_eval.py tally --eval $S/eval --seal $S/seal
```

## Commitment, before scoring

`relabel` printed these two hashes before any call was made:

- manifest sha256 `6c053d9943729f37a1f2f52257e14d0d2017c40eef581dce30dbdf664a8ed566`
- seal (`mapping.json`) sha256 `4979bc54b2c87d8cd91a0413f9b97deae2acb21111ef9ed41967c803ce25284c`

The manifest and the unseal record are in `blind-eval-dry-run-2026-11/output/`. The seal is not
copied into the repo, because it holds the capture's absolute paths. Its hash above is the record.

## The recorded prompts

`RecordingStub` wrote each prompt it would have sent. Each repeat's prompt is byte-identical to the
first, so one copy per kind and replicate is kept under `output/<opaque id>/`.

| Replicate | Opaque id | Prompt | Bytes | sha256 |
|---|---|---|---|---|
| `v82-c1` | `85afbda69d0f5638` | score (×2) | 25,870 | `2c30d5f945c0554f99acac6e19638edd3d60d74d7e54cd123282b947a6c39da0` |
| `v82-c1` | `85afbda69d0f5638` | judge (×2) | 5,346 | `6443acf063ecd50a40d0a2f8bd2ab1408dc753953ec8d98d70c01ab4a864ec80` |
| `v82-c2` | `26a57eb0e67ce9b8` | score (×2) | 26,730 | `9a77a446c47355e61691ce4274694a853dee03fbb48fd7609579d937aab17ab7` |
| `v82-c2` | `26a57eb0e67ce9b8` | judge (×2) | 4,699 | `c4af2e5d87ec3b30ed2250b3e815e93746ba15520d69d9f77bea3243cbc3aeb0` |

Eight calls went to the stub that stands in for `call_model()`: four score calls and four judge
calls. The ids are listed beside the replicates only because the seal is open now.

**Checked after the run:** no file in the evaluation directory contains `v82-c1`, `v82-c2` or
`loop-replicates`, base trees included. Outside the base trees, no file contains `control` or
`treatment`. The vote #82 base tree contains those words in its own prose (its `LICENSE` and
docs), and the tree is the same for both arms.

## Tally

The full output is `output/tally.txt`, every line stamped `DRY RUN`. In short:

- Both replicates score 0.667, from the canned reply (c1 met, c2 met, c3 `cannot tell`). Agreement
  is 1.000 over 6 criterion pairs, because both repeats got the same canned reply.
- Both stop categories are `cannot tell`, from the canned judge reply.
- There are no rule-1 lever stops, no flagged judgments, nothing unblinded, and nothing
  unparseable.
- `escalations()` over each captured journal is printed beside the scores and compared with
  nothing.

## What this does not show

- **Whether the judge can classify a review halt.** The canned category says nothing about that.
  Neither control replicate is a stop the protocol's categories were written for: each is a round-1
  design-question halt at `in-review`. Only the live run can show whether a real judge places it,
  and if it cannot, that is a finding (#388's comment of 2026-11-29).
- **Whether the isolation holds on the installed CLI.** `call_model()` passes the registered flags
  and fails a call on any breach the stream shows: a non-builtin plugin, an MCP server, a tool
  outside the set, or a tool call on a path outside the cwd. The stub never exercises any of this.
- **Identifying strings in a stop message.** Both messages name their PR head commit (`ad0cf6f`,
  `3031309`). That identifies the replicate, not the arm, and no file the judge can reach maps a
  commit to an arm. Whether to redact head commits is #288's, with the redaction list (§2 row 43).

## The live dry run, for the owner (§2)

One replicate and at most four model calls, at the registered model and effort:

```bash
python3 docs/research/blind_eval.py relabel \
  --replicate control:vote-82:$R/v82-c1 \
  --criteria vote-82=$D/criteria-vote-82.dry-run.json \
  --leak-file $D/leak.dry-run.json --scope $D/scope.dry-run.json \
  --out $S/live --seal $S/live-seal --dry-run
python3 docs/research/blind_eval.py score --eval $S/live --model claude-opus-5-5 --effort high --max-calls 2
python3 docs/research/blind_eval.py judge --eval $S/live --model claude-opus-5-5 --effort high --max-calls 2
python3 docs/research/blind_eval.py tally --eval $S/live --seal $S/live-seal
```

`scope.dry-run.json` also names `v82-c2`, and `relabel` ignores scope entries for replicates it was
not given. Record each verdict's `cli_version`, and read each call's saved
`verdicts/*.stream.jsonl` for its init event and tool calls. A failed call writes a `.failed`
record instead of a verdict, with its stream beside it.
