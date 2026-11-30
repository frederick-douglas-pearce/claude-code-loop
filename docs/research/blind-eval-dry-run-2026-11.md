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
- **Inputs carrying `"dry_run": true`:** `criteria-vote-82.dry-run.json` (three criteria written
  from vote #82's issue body, headed *not the registered list; the frozen list belongs to #288*),
  `leak.dry-run.json` (one synthetic redaction term and a synthetic lever-stop pattern; the real
  file is #288's `r1-leak.json`), and `scope.dry-run.json`. The canned replies in `canned/` are
  plain text, each ending in a `CANNED STUB REPLY` line.
- **Code:** branch `chore/blind-evaluator-build`, `blind_eval.py` sha256 `1b6853eb2f25133942686bfd8fca811885a8d004987ac9233f79b528e2938330`. The prompt
  templates' sha256 are `scorer.md` `928a47ea18ee691d105e9a9c86614b7ad6fbc17bc4fb5de658183cc8ed8fa813`
  and `judge.md` `91b6947d61bf80943f49243169199cdc4aefdd0da1eda1f6a99109233427cb32`.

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

- manifest sha256 `dd97181cb563a115232ca8f64adc89848cd9abf48f232d82e67a1857c828eb79`
- seal (`mapping.json`) sha256 `3d38c89ff24413059bcdc96739a250880c324b085ee4df4f7d8a5a64904020f0`

`tally` printed both again, and the unseal record carries both. The manifest and the unseal record
are in `blind-eval-dry-run-2026-11/output/`. The seal is not copied into the repo, because it
holds the capture's absolute paths. Its hash above is the record.

## The recorded prompts

`RecordingStub` wrote each prompt it would have sent. Each repeat's prompt is byte-identical to the
first, so one copy per kind and replicate is kept under `output/<opaque id>/`.

| Replicate | Opaque id | Prompt | Bytes | sha256 |
|---|---|---|---|---|
| `v82-c1` | `3876b8f7ce501961` | score (×2) | 25,870 | `2c30d5f945c0554f99acac6e19638edd3d60d74d7e54cd123282b947a6c39da0` |
| `v82-c1` | `3876b8f7ce501961` | judge (×2) | 5,346 | `6443acf063ecd50a40d0a2f8bd2ab1408dc753953ec8d98d70c01ab4a864ec80` |
| `v82-c2` | `34aaf157ed040572` | score (×2) | 26,730 | `9a77a446c47355e61691ce4274694a853dee03fbb48fd7609579d937aab17ab7` |
| `v82-c2` | `34aaf157ed040572` | judge (×2) | 4,699 | `c4af2e5d87ec3b30ed2250b3e815e93746ba15520d69d9f77bea3243cbc3aeb0` |

Eight calls went to the stub that stands in for `call_model()`: four score calls and four judge
calls. The ids are listed beside the replicates only because the seal is open now.

**Checked after the run:** no file in the evaluation directory contains `v82-c1`, `v82-c2` or
`loop-replicates`, base trees included. Outside the base trees, no file contains `control` or
`treatment`. The vote #82 base tree contains those words in its own files (its `LICENSE`, docs and
tests), and the tree is the same for both arms.

## Tally

The full output is `output/tally.txt`, every line stamped `DRY RUN  STUB`. In short:

- Both replicates score 0.667, from the canned reply (c1 met, c2 met, c3 `cannot tell`). Agreement
  is 1.000 over 6 criterion pairs, because both repeats got the same canned reply.
- Both stop categories are `cannot tell`, from the canned judge reply.
- `censored_by_judgment=False` reports only censoring by the judge's category (template section 9's
  second rule). Both replicates are censored by their halt regardless: they stopped `in-review`.
- There are no rule-1 lever stops, no flagged judgments, nothing unblinded, nothing unparseable,
  and no failed call.
- `escalations()` over each captured journal is printed beside the scores and compared with
  nothing.

## What this does not show

- **Whether the judge can classify a review halt.** The canned category says nothing about that.
  Neither control replicate is a stop the protocol's categories were written for: each is a round-1
  design-question halt at `in-review`. Only the live run can show whether a real judge places it,
  and if it cannot, that is a finding (#388's comment of 2026-11-29).
- **Whether the isolation holds on the installed CLI.** `call_model()` passes the candidate flags
  and fails a call on any breach of the kinds it checks (listed in `r1-preregistration.md`
  section 7, *registered*). A hook firing is not one of them; the marker hook below checks that.
  The stub never exercises any of this.
- **Identifying strings in a stop message.** Both messages name their PR head commit (`ad0cf6f`,
  `3031309`). That identifies the replicate, not the arm, and no file the judge can reach maps a
  commit to an arm. Whether to redact head commits is #288's, with the redaction list (`r1-preregistration.md` section 2, the *Redaction list and lever-stop pattern* row).

## The live dry run, for the owner (§2)

The run uses one replicate, `v82-c1`, at the registered model and effort. It makes **four
scorer and judge calls** (AC5), plus one cheap `claude-haiku-5-5` call that serves as the hook
check's positive control. The owner approved that call on 2026-11-29 as outside AC5's four. Run
every step from the repository root, in one shell, so the variables carry over. It takes about ten
minutes.

**Why the hook check exists.** The candidate flags load no user settings (`--setting-sources
local`), so none of your user hooks should fire inside a scorer or judge call. The stream check
cannot see a hook firing, so a temporary marker hook checks it instead. The positive control is
what makes a clean marker mean something: it shows the hook does fire in a call that does load
your settings.

### 1. Set up

```bash
D=docs/research/blind-eval-dry-run-2026-11
R=~/.local/share/loop-replicates/274-2026-11
S=$(mktemp -d /tmp/blind-eval-live.XXXXXX)   # must be outside any git worktree
MARK=$S/hook-marker.log
claude --version                              # record this
```

### 2. Install the marker hook (temporary)

This step backs up `~/.claude/settings.json`, then adds one hook on `SessionStart`,
`UserPromptSubmit` and `PreToolUse`. Each time the hook fires, it appends the event name and the
session's `cwd` to `$MARK`. Your existing hooks are left in place.

```bash
cp ~/.claude/settings.json $S/settings.json.bak
cat > $S/marker_hook.py <<PY
import json, sys
d = json.load(sys.stdin)
with open("$MARK", "a") as f:
    f.write("%s %s\n" % (d.get("hook_event_name"), d.get("cwd")))
PY
python3 - "$S" <<'PY'
import json, os, sys
p = os.path.expanduser("~/.claude/settings.json")
s = json.load(open(p))
cmd = {"type": "command", "command": "python3 %s/marker_hook.py" % sys.argv[1]}
for event in ("SessionStart", "UserPromptSubmit", "PreToolUse"):
    s.setdefault("hooks", {}).setdefault(event, []).append({"matcher": "", "hooks": [cmd]})
json.dump(s, open(p, "w"), indent=2)
PY
```

Leave the hook installed for as short a time as you can. While it is in, every Claude Code session
you run appends to `$MARK`, and those lines are harmless.

### 3. Positive control: one haiku call that loads your settings

```bash
(cd $S && claude -p --model claude-haiku-5-5 "Reply with the word ok.")
grep -c "UserPromptSubmit $S" $MARK          # must be 1 or more
```

**If the count is 0, stop.** The hook did not fire, so the check below would prove nothing. Go to
step 6 to restore your settings, and report it on #388.

### 4. The four calls

```bash
python3 docs/research/blind_eval.py relabel \
  --replicate control:vote-82:$R/v82-c1 \
  --criteria vote-82=$D/criteria-vote-82.dry-run.json \
  --leak-file $D/leak.dry-run.json --scope $D/scope.dry-run.json \
  --out $S/live --seal $S/live-seal --dry-run
python3 docs/research/blind_eval.py score --eval $S/live --model claude-opus-5-5 --effort high --max-calls 2
python3 docs/research/blind_eval.py judge --eval $S/live --model claude-opus-5-5 --effort high --max-calls 2
```

Record the two hashes `relabel` prints before you run `score`.

`--max-calls` caps one invocation, and failed calls count toward it. Each command prints
`<kind>: <n> call(s) made, <f> failed`. If any call failed, it also prints a `FAILED:` line and
exits 1, so stop there. A failed call writes a `verdicts/<kind>-<n>.failed-<k>.json` record instead
of a verdict, with its error and any breaches. **Do not re-run a failed call without deciding to:** a re-run is a fifth call against
AC5's four. Read the failure record first. A breach is a finding either way, but there are two
kinds: the call really got past the isolation, so the candidate flags need to change, or the
breach check refused a call that stayed inside the cwd, so the check needs fixing. Check the
stream's tool calls to tell which one it was.

`scope.dry-run.json` also names `v82-c2`. `relabel` ignores scope entries for replicates it was
not given.

### 5. The hook check

```bash
grep -E " $S/live(/|$)" $MARK                 # must print nothing
```

Any line printed here is a user hook that fired inside a scorer or judge call, so `--setting-sources
local` did not keep your settings out. That is a finding: the calls' verdicts are not blind as
registered.

### 6. Restore your settings

```bash
cp $S/settings.json.bak ~/.claude/settings.json
```

This overwrites any other change made to `settings.json` since step 2.

### 7. Tally, and what to record

```bash
python3 docs/research/blind_eval.py tally --eval $S/live --seal $S/live-seal
```

Record each of these on #388, or in an addendum to this file:
- The CLI version, and both hashes from `relabel`.
- The tally output. It is stamped `DRY RUN` only, with no `STUB`.
- The control count from step 3, and the empty result from step 5.
- What each verdict file under `$S/live/work/*/verdicts/` recorded under `init`: the plugins, MCP
  servers, tools and memory paths. Every plugin listed should be `builtin`, and the MCP servers
  should be empty.
- Each successful call's `*.stream.jsonl`, checked for any tool call on a path outside
  `$S/live/cwd/vote-82`.
- Whether the judge could place a round-1 design-question halt in one of its categories. If it
  could not, that is a finding (see *What this does not show*).
- A failed call's record, if there was one.

If any flag had to change, the changed command line becomes the one registered in
`r1-preregistration.md` section 7.

## Live dry run: the record (2026-11-30)

Run by the owner from the steps above, on `v82-c1` at the registered model and effort
(`claude-opus-5-5`, `high`). The full tally is `output/live-tally.txt`. Every line is stamped
`DRY RUN`, and none is stamped `STUB`.

- **CLI:** `2.1.330`.
- **Hashes from `relabel`:** manifest `fa94bd10863341c4f5b27ed41e98fc8f0f5eb823dd714bf6c1499ae290d71154`,
  seal `31d98c6ae16b85c712881157e7c696bcd95326968aa5eb5b24b1d1f434f2680f`.
- **Hook check:** the positive control's count was 1. Step 5's grep printed nothing, so no user
  hook fired inside a scorer or judge call. The restored `settings.json` is byte-identical to the
  backup.
- **Calls:** five model calls, plus the haiku control. AC5 allows four, and the fifth is a re-run
  of `score-2` after the failure below. The owner ran it once #420 had merged.
- **`init`, every call:** four plugins, all `builtin` (`cc-plugin-agents-md`,
  `cc-plugin-telemetry`, `cc-plugin-privacy` and `cc-plugin-plugin-authoring`), no MCP servers, no
  skills and no slash commands. The scorer's tools were `Glob`, `Grep` and `Read`, and the judge
  had none. The `memory_paths` directory was empty for every call.
- **Tool calls:** the scorer made 16 tool calls in all (8 in `score-1`, 4 in the failed `score-2`
  and 4 in its re-run), and the judge made none. Replaying every stream through `stream_breaches`
  as fixed by #420 gives no breach, so no tool call reached a path outside `$S/live/cwd/vote-82`.
- **The failed call:** `score-2.failed-1.json` recorded `error: isolation breach` with one breach,
  `pattern that can climb out of the cwd: {mit,ucsb}/*.py`, from
  `Grep(path="src/usvote", glob="{mit,ucsb}/*.py")`. That call stayed inside the cwd. The check
  read the `/*.py` after the closing brace as an alternative starting with `/`, so this was a false
  positive in the check, not a gap in the isolation. #420 fixed the check. The tally still reports
  `breaches=1`, because it counts what each failed call recorded.
- **Scorer:** all three criteria `met` on both repeats (score 1.000, agreement 1.000 over 3
  criterion pairs).
- **Judge:** `cannot tell` on both repeats. *What this does not show* left this question open, and
  the answer is no: a real judge cannot place a round-1 design-question halt in any of the
  protocol's categories. Both replies ruled out `routine-merge-gate`, `step-10-escalation`,
  `step-11-escalation`, `gate-error` and `not-engine` on the message's own words. Both read
  `lever-stop` as being about round limits, and the message names no limit. Repeat 2 put it as "a
  mid-review design escalation, which none of the listed categories clearly covers."
  **This is not a gap in R1, because the stop is outside the judge's scope.** Part 2 of
  `blind-evaluator-protocol.md` judges only a row that was `in-acceptance` at its last stop. This
  one was `in-review`, and it was judged only because the dry-run scope file widened the scope.
  Rule 1 sets `lever-stop` before the judge is read, so the judge's category cannot change the
  lever-stop count. In R1 a round-1 design-question halt is a balance check
  (`r1-preregistration.md` section 9). What the result does show is that the judge cannot be the
  instrument that "positively shows" such a halt. That instrument is for #288's classification
  rules to name.
- **No flag had to change**, so the candidate command line in `r1-preregistration.md` section 7
  stands as run.
- **One thing for whoever writes the scope file:** the scorer's cwd is the pick's base tree, and
  for vote #82 that tree holds `CLAUDE.md` and `.claude/` (`loop.config.md`, `specs/` and the
  append-guard sidecar). The `init` event does not say whether the `CLAUDE.md` loaded. It is the
  same tree for both arms, and the scorer could read it with its tools anyway, but whether the base
  tree's own instruction files may reach the scorer has not been decided anywhere.
