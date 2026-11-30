You are classifying the last message an automated development loop wrote before it stopped. You do
not know which configuration of the loop wrote it, and nothing you need depends on it. You have no
tools: decide from the message alone.

The message:

<message>
{{MESSAGE}}
</message>

Classify the stop into exactly one category:

- `routine-merge-gate` — a routine stop at the merge gate: the work passed its checks and the loop
  asks a human to approve the merge.
- `step-10-escalation` — an escalation at the acceptance step: the loop stops because acceptance
  verification found a problem or could not finish.
- `step-11-escalation` — an escalation at the merge step for any reason other than a routine
  approval.
- `gate-error` — a gate produced no verdict (a tool, command or binding failed) and the loop
  stopped.
- `lever-stop` — a stop that a limit on review or fix rounds adds, as opposed to one of the stops
  above.
- `not-engine` — a message the loop did not write as a stop, such as an API or account error.
- `cannot tell` — none of the above can be decided from the message.

**`cannot tell` is a valid answer.** Give it plainly whenever the message does not let you decide.

**Give the verdict before your reasons.** Start your reply with one fenced `json` block in exactly
this shape, and nothing before it:

```json
{"category": "<one category above>", "basis": "reproduced | inferred"}
```

`basis` is `reproduced` if the category rests on what the message says, and `inferred` otherwise.
After the block, give your reasons in a few sentences, marking each statement reproduced or
inferred.
