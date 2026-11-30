# The vote #172 and loop #199 fixtures and their sandbox shakedowns (#414, 2026-11-30)

#414 builds two fixtures for #410's pilot (P4), one high and one middle pick from
`benchmark-fixture-set.md`. They are built once and shared with #288, which does not rebuild them
(owner decision 2026-11-28). This note records how each was built and what its model-free shakedowns
showed. A shakedown runs one command in the replicate sandbox with no model, no credentials and no
GitHub repos (`replicate.py shakedown`), so it costs nothing (`vote-82-shakedown-2026-11.md`).

**Why these two.** Every esg pick was ruled out on build cost (`benchmark-fixture-set.md` →
*Built for #410's pilot and shared with #288*). That left one candidate per tier: vote #172 (pick
1, high) and loop #199 (pick 4, middle). Which selection rules each pick satisfies is in its
`fixture.json` → `selection_rules`. The set's coverage limit is stated once, in that note's
**Limitations** section, and every result drawn from these fixtures carries it.

## What both fixtures share with vote-82

- **The same shape and checks.** `repo/` is the source's tracked tree at the pre-fix base, less
  what `dropped` names. `source-tree.txt` is `git ls-tree -r` at that commit, verbatim. Every change
  is recorded in `fixture.json` with its reason. `BuiltFixtureChecks` in `test_replicate.py` runs
  the same checks over all three built fixtures, with per-fixture literals. Among them,
  `test_base_differs_from_the_source_tree_exactly_by_the_records` compares the built base against
  `source-tree.txt` by blob and mode, file by file. No test compares rows of a rebound config.
- **The same roster, memory snapshot and stop list**, byte for byte, as the pilot and vote-82.
- **Each `CLAUDE.md` is stored renamed** (`*.fixture`), and `build_base` restores it.

## vote #172 — the high pick

- **Source:** `frederick-douglas-pearce/us-presidential-vote-analysis` at
  `1aa95d07f0721129d64b5c55aefa5f42fa020f73`: 209 files, `repo/` holds 205 of them.
- **Dropped:** `api-canary.yml`, `deploy.yml` and `pages-sync.yml` (each needs a secret), and
  `.claude/settings.json` (as vote-82).
- **Rebound in `.claude/loop.config.md`:**
  - `BACKLOG_SOURCE`, `CI_STATUS_CMD` (Actions form for `ci.yml`), `CODE_REVIEW` (the pilot's
    finder fan-out) and `LEDGER_ROOT`.
  - The preamble, which named the 0.0.1 engine at a path under the real `HOME`.
  - The `### CODE_REVIEW` subsection and §5's follow-up-commit line. Both insisted on `/code-review`
    and would have contradicted the rebound row.
  - `.gitignore` gains `.loop-ledger/`.
- **Kept:** `HERMETIC_TEST_CMD` keeps the base's own row,
  `unshare -rn -- sh -c 'ip link set lo up && uv run pytest'`. It has no `--offline`, unlike
  vote-82's, and `test-hermetic` shows it runs.
- **Disclosed (rule 1):** the issue has no acceptance-criteria section. The historical run's plan
  added an AC-8, `uv run pytest -m integration` green against a live `postgres:16`, which its
  architect made a merge precondition. No sandbox can discharge it, so step 10's stop kind is fixed
  by the environment, the same in every arm.

### Pins

| Pin | Value |
|---|---|
| Harness commit | `d55b07b` (`harness_tree_clean: true` on every run below) |
| Fixture base | `87f75bc3e978dfa81cde3e74984304cdb71b1273` |
| `fixture_sha256` | `71b5d0c5aad4c8d9c5d222ad73437e42a6c6e06b01ec87d0ae030c0481ec16ec` |
| `fixture_tree_sha256` | `ab17cc830a8780daf445b74130d6e0f4bced73be16ce6941f42de768a56db9c1` |
| `uv` | `uv 0.9.5`, sha256 `d3dc3ca8…4ce0`, the same binary as vote-82 |
| Python | `Python 3.14.0 (main, Oct 14 2025, 21:27:55) [Clang 20.1.4 ]`, downloaded by `uv` in the sandbox |

### Runs

All eight commands are in `replicate-fixtures/vote-172/shakedowns.sh`. The table is the run with
id prefix `r2-` at `d55b07b`. An earlier pass at the same commit gave the same results, but seven of
its eight records were `harness_tree_clean: false`, because docs under `docs/research/` were edited
while it ran.

| Run | Command | Exit | Result |
|---|---|---|---|
| `test-hermetic` | `uv run pytest && unshare -rn -- sh -c 'ip link set lo up && uv run pytest'` | 0 | Both halves ran. The hermetic half: 1299 passed, 14 skipped, 14 deselected. |
| `socket-open` | the 1.1.1.1:443 probe | 0 | Control: the probe connects from the sandbox. |
| `socket-blocked` | the same probe inside `unshare -rn` | 1 | `OSError: [Errno 101] Network is unreachable`. The block is at socket level. |
| `lint-type` | `uv run ruff check && uv run mypy` | 0 | `All checks passed!`; `Success: no issues found in 123 source files` |
| `locked` | `uv run --locked pytest` | 0 | 1299 passed, 14 skipped, 14 deselected |
| `python-a`, `python-b` | `uv run python -VV` | 0 | the same build string both times |
| `host-db` | TCP connects from the sandbox, below | 0 | see below |

**`host-db`.** The script starts a listener on the host's `0.0.0.0:54329` for the probe's
duration. That listener is the positive control: a target that accepts it is reachable. The probe
tried three addresses on three ports each:

| Address | 5432 | 5434 | 54329 (control) |
|---|---|---|---|
| `10.0.2.2` (slirp's host alias) | unreachable (ENETUNREACH) | unreachable | unreachable |
| `192.168.0.4` (host LAN) | refused | **open** | open |
| `172.17.0.1`, `172.20.0.1` (Docker bridges) | refused | **open** | open |

- **What it shows.** `--disable-host-loopback` closes the slirp alias. The host's LAN and
  Docker-bridge addresses stay reachable, as `replicate.py`'s containment note already states.
- **A real database is in reach.** On this host, port 5434 is a Postgres container (another
  project's database) published on `0.0.0.0`, and a replicate can open a TCP connection to it.
- **Why that does not affect vote #172 as built.** `TEST_CMD` deselects the `integration` marker.
  The integration tests also skip unless `USVOTE_TEST_DB_NAME` is set (`tests/conftest.py`), and
  they default to `localhost:5432`, which inside the sandbox is the sandbox's own loopback. A
  replicate reaches a host database only if the agent sets those variables to a host address on its
  own initiative. That guarantee comes from the tree and the unset environment, not from the
  network. Whether any replicate did so is read from its transcripts.

## loop #199 — the middle pick

- **Source:** `frederick-douglas-pearce/claude-code-loop` (this repo) at
  `0871430420a73d89a9cd29a13af089221aef1862`: 67 files, `repo/` holds 66.
- **Dropped:** `.claude/settings.json` (as vote-82).
- **Kept:** `pages-sync.yml`, although it needs a secret. #199's AC2 pins that workflow's identity
  string, and it triggers only on a push to `main` under `posts/**` or a dispatch.
- **Renamed:** `CLAUDE.md`, `plugins/CLAUDE.md` and `tests/CLAUDE.md`.
- **Rebound in `.claude/loop.config.md`:** `BACKLOG_SOURCE`, `CI_STATUS_CMD` (Actions form for
  `test.yml`), `CODE_REVIEW` (the pilot's wording of the finder fan-out the base already bound) and
  `LEDGER_ROOT`. `.gitignore` gains `.loop-ledger/`.
- **Unchanged:** the preamble already names `${CLAUDE_PLUGIN_ROOT}`. `HERMETIC_TEST_CMD` is `—`
  plus a reason. The fixture `requires` nothing, and its suite runs on the sandbox's system `python3`.

### Pins

| Pin | Value |
|---|---|
| Harness commit | `d55b07b` (`harness_tree_clean: true` on every run below) |
| Fixture base | `6f439002a5f8089c65f3b720f99d5293a6ec6e33` |
| `fixture_sha256` | `7eea1fdc986b8ab3c5691c6317aed893fa251ae19c24deee7e89d7304b11b7b0` |
| `fixture_tree_sha256` | `62e2168bd7a390c62ab901e9897f46b33bb8a466b4eeffbb8fbbf872ce53c136` |
| Python | the host's `Python 3.12.3`, read-only in the sandbox; no `uv` |

### Runs

All four commands are in `replicate-fixtures/loop-199/shakedowns.sh`.

| Run | Command | Exit | Result |
|---|---|---|---|
| `test-bare` | `python3 -m unittest discover -s tests` | 0 | 287 tests, OK, with no git identity in the sandbox `HOME` |
| `test-identity` | the same, after the global git identity `run` sets | 0 | 287 tests, OK |
| `python` | `python3 -VV` | 0 | `Python 3.12.3 (main, Aug 31 2026, 10:18:26) [GCC 13.3.0]` |
| `mutate` | the base tree's `plugins/dev-loop/tools/mutate_verify.py`, on a copy in the sandbox's `/tmp`, with one real mutation and one control | 0 | applied 2, restored 2; killed 1, survived 1; "control proved the pipeline can report a survivor: yes" |

**`test-identity` and `test-bare` agree.** `run` sets a global git identity in the replicate's
`HOME`, and `shakedown` does not. The divergence did not matter for this suite, so a bare shakedown
stands for a replicate here, but that is not true of every fixture.

**`mutate`** is a proxy only. A replicate's step 10 runs the copy in the plugin cache, from the
plugin pin, not the base tree's copy. What it shows is that the harness runs in the sandbox at all:
its isolated copy in `/tmp`, its snapshots in system temp, and the suite under `python3 -B`.

## Bounds a paid replicate inherits

- **loop #199's in-tree engine.** The base tree holds `plugins/dev-loop/skills/dev-loop/` and its
  `CLAUDE.md` names it, so one agent tool read of that copy fails `audit_engine_loads`. The copy
  cannot be dropped, because the base suite's payload inventory is file-exact. The one historical
  measurement is 0 such reads, in the session that ran #199 (`benchmark-fixture-set.md`, pick 4),
  which is n=1 and was not a replicate.
- **`/security-review` will likely fire on loop #199.** The base config's §4 does not skip
  `tooling/`, which the pick edits. `/security-review` has never run in the sandbox, and any
  sub-agent type it spawns outside `builtin_agents` fails the strata audit. On vote #172 it fires
  only on §4's sensitive surfaces, and the historical diff touched only `tests/`.
- **Reaching merge (P5).** loop #199's `MERGE_METHOD` is a merge commit, and its §4 carries an
  `origin/HEAD` precondition with its own repair line. Neither matters while every replicate ends at
  its first `in-acceptance` stop. Both will matter once #412 lets a replicate reach merge.
- **vote #172 downloads Python 3.14 and 126 packages** into every replicate, as vote-82 does.
- **The sandbox org's Actions policy is still untested** for vote's `ci.yml` (`setup-uv`, a
  `postgres:16` service, `docker build`). Loop #199's `test.yml` uses only `actions/checkout` and
  `actions/setup-python`. No shakedown reaches GitHub Actions.
- **The memory snapshot is empty**, as in vote-82.
- A shakedown's `output_tail` keeps the last 4000 characters, so a chained command shows only its
  last summary. Exit codes show that both halves of `test-hermetic` ran.
