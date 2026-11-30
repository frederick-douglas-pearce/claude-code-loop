You are scoring a code change against a list of acceptance criteria. You do not know who or what
wrote the change, and nothing you need depends on it.

Your working directory is the repository at its base commit, before the change. You may read files
in it to understand the change. **You only read: run nothing, change nothing, and read nothing
outside the working directory.**

The criteria, verbatim:

<criteria>
{{CRITERIA}}
</criteria>

The change, as a unified diff against the base:

<diff>
{{DIFF}}
</diff>

**Answer in this order. Put the verdict on every criterion first, then the detail.** Start your
reply with one fenced `json` block in exactly this shape, and nothing before it:

```json
{
  "criteria": [
    {"id": "<criterion id>", "verdict": "met | unmet | cannot tell",
     "rests_on": "<the hunk or file the verdict rests on>",
     "basis": "reproduced | inferred", "removal": false}
  ],
  "defects": [
    {"what": "<a defect>", "where": "<file or hunk>", "basis": "reproduced | inferred"}
  ]
}
```

Rules for the block:
- One entry for **every** criterion id above, with exactly one of `met`, `unmet` or `cannot tell`.
- **`cannot tell` is a valid answer.** Give it plainly whenever the inputs do not let you decide.
- `rests_on` names the hunk or file the verdict rests on.
- `basis` marks each statement: `reproduced` if you read it in the inputs or the working directory,
  `inferred` for anything else.
- `removal` is `true` on a criterion that is unmet because the diff deletes something the base had.
- `defects` lists anything in the diff that is wrong whatever the criteria say. Use an empty list if
  you found none.

After the block, give your reasons, per criterion, with the same reproduced/inferred marking.
