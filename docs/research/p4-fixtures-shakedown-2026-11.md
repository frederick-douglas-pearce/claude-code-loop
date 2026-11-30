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

- **The same shape.** `repo/` is the source's tracked tree at the pre-fix base, less what
  `dropped` names. `source-tree.txt` is `git ls-tree -r` at that commit, verbatim. Every change is
  recorded in `fixture.json` with its reason.
- **The same checks.** `BuiltFixtureChecks` in `test_replicate.py` runs over all three built
  fixtures.
  - It states each fixture's identity as literals: directory, CI string, source repo and issue.
  - Its tree checks read the fixture's own records and check the built tree against them.
    `test_base_differs_from_the_source_tree_exactly_by_the_records` compares the built base
    against `source-tree.txt` by blob and mode, file by file.
- **Config rows.** Of the rebound rows, only `CI_STATUS_CMD` is pinned in every fixture
  (`test_ci_binding_is_the_actions_form`). Each new fixture has one config test of its own:
  - vote-172's checks the preamble and that the `CODE_REVIEW` row equals the pilot's;
  - loop-199's checks the #1 rebind.

  No other rebound row is compared.
- **The same roster, memory snapshot and stop list**, byte for byte, as the pilot and vote-82.
- **Every `CLAUDE.md` is stored renamed** (`*.fixture`), and `build_base` restores it.

## vote #172: the high pick

- **Source:** `frederick-douglas-pearce/us-presidential-vote-analysis` at
  `1aa95d07f0721129d64b5c55aefa5f42fa020f73`: 209 files, of which `repo/` holds 205.
- **Dropped:** `api-canary.yml`, `deploy.yml` and `pages-sync.yml` (each needs a secret), and
  `.claude/settings.json` (as in vote-82).
- **Rebound in `.claude/loop.config.md`:**
  - `BACKLOG_SOURCE`, `CI_STATUS_CMD` (the Actions form for `ci.yml`), `CODE_REVIEW` (the pilot's
    finder fan-out) and `LEDGER_ROOT`.
  - The preamble, which named the 0.0.1 engine at a path under the real `HOME`.
  - The `### CODE_REVIEW` subsection and §5's follow-up-commit line, which insisted on
    `/code-review`.
  - `.gitignore` gains `.loop-ledger/`.
- **Kept:** `HERMETIC_TEST_CMD` keeps the base's own row,
  `unshare -rn -- sh -c 'ip link set lo up && uv run pytest'`. Unlike vote-82's, it has no
  `--offline`, and `test-hermetic` shows it runs.
- **Disclosed (rule 1):** the issue has no acceptance-criteria section. The historical run's plan
  added an AC-8, `uv run pytest -m integration` green against a live `postgres:16`, which its
  architect made a merge precondition. No sandbox can really discharge it, but it can look green
  two ways:
  - the PR's `ci.yml` `integration` job runs against a `postgres:16` service;
  - `-m integration` in the sandbox exits 0 with every database test skipped.

  So the step-10 stop kind is read from each run, never assumed. A replicate's plan may also not
  write an AC-8 at all, since that AC was plan-made.

### Pins

| Pin | Value |
|---|---|
| Harness commit | `1ed4518` (`harness_tree_clean: true` on every run below) |
| Fixture base | `87f75bc3e978dfa81cde3e74984304cdb71b1273` |
| `fixture_sha256` | `695a0dddc227b9a2a558a4ac83b5ee9b19f3cfacdb84f3e6b5e7f9b22d3fef33` |
| `fixture_tree_sha256` | `b314c26d30c2bd5b0487efc8a4863f9bd5448014491d6b9c170548362edc8612` |
| `uv` | `uv 0.9.5`, sha256 `d3dc3ca8…4ce0`, the same binary as vote-82 |
| Python | `Python 3.14.0 (main, Oct 14 2025, 21:27:55) [Clang 20.1.4 ]`, downloaded by `uv` in the sandbox |

### Runs

All eight commands are in `replicate-fixtures/vote-172/shakedowns.sh`. Two earlier passes at
`d55b07b` gave the same results.

| Run | Command | Exit | Result |
|---|---|---|---|
| `test-hermetic` | `uv run pytest && unshare -rn -- sh -c 'ip link set lo up && uv run pytest'` | 0 | Both halves ran. The hermetic half: 1299 passed, 14 skipped, 14 deselected. |
| `socket-open` | the 1.1.1.1:443 probe | 0 | Control: the probe connects from the sandbox. |
| `socket-blocked` | the same probe inside `unshare -rn` | 1 | `OSError: [Errno 101] Network is unreachable`. The block is at socket level. |
| `lint-type` | `uv run ruff check && uv run mypy` | 0 | `All checks passed!`; `Success: no issues found in 123 source files` |
| `locked` | `uv run --locked pytest` | 0 | 1299 passed, 14 skipped, 14 deselected |
| `python-a`, `python-b` | `uv run python -VV` | 0 | the same build string both times |
| `host-db` | TCP connects from the sandbox, below | 0 | see below |

### `host-db`

**How the probe works.**
- The script starts a listener on the host's `0.0.0.0:54329` and checks from the host that it
  accepts before probing.
- That listener is the positive control: a target that accepts it is reachable.
- The probe tried four addresses on three ports each:

| Address | 5432 | 5434 | 54329 (control) |
|---|---|---|---|
| `10.0.2.2` (slirp's host alias) | unreachable (ENETUNREACH) | unreachable | unreachable |
| `192.168.0.4` (host LAN) | refused | **open** | open |
| `172.17.0.1` (Docker bridge) | refused | **open** | open |
| `172.20.0.1` (Docker bridge) | refused | **open** | open |

**What it shows.** `--disable-host-loopback` closes the slirp alias. The host's LAN and
Docker-bridge addresses stay reachable, as `replicate.py`'s containment note already states.

**A real database is in reach.** On this host, port 5434 is another project's Postgres container,
published on `0.0.0.0`, and a replicate can open a TCP connection to it.

**OPEN: a precondition on P5's vote-172 replicates.** `benchmark-fixture-set.md` (pick 1) requires
that a replicate cannot reach a Postgres on the host. That requirement is **not met**. What does
hold is narrower:
- `TEST_CMD` deselects the `integration` marker.
- The integration tests skip unless `USVOTE_TEST_DB_NAME` is set (`tests/conftest.py`), and they
  default to `localhost:5432`, which inside the sandbox is the sandbox's own loopback.
- A replicate reaches a host database only if the agent points a database client at a host
  address, through `USVOTE_TEST_DB_*` or libpq's `PG*` variables (`src/usvote/config.py`).

## loop #199: the middle pick

- **Source:** `frederick-douglas-pearce/claude-code-loop` (this repo) at
  `0871430420a73d89a9cd29a13af089221aef1862`: 67 files, of which `repo/` holds 66.
- **Dropped:** `.claude/settings.json` (as in vote-82).
- **Kept:** `pages-sync.yml`, although it needs a secret. #199's AC2 pins that workflow's
  identity string. The harness's seed push of `main` may trigger it, since `posts/README.md` is in
  the base. With no dated post, its detect step exits green, and `CI_STATUS_CMD` reads only
  `test.yml`.
- **Renamed:** `CLAUDE.md`, `plugins/CLAUDE.md` and `tests/CLAUDE.md`.
- **Rebound:**
  - The `.claude/loop.config.md` rows `BACKLOG_SOURCE`, `CI_STATUS_CMD` (the Actions form for
    `test.yml`), `CODE_REVIEW` (the pilot's wording of the finder fan-out the base already bound)
    and `LEDGER_ROOT`.
  - §3's stub-defer item 2 and `CLAUDE.md`'s Issue tracking quote, below.
  - The two clauses saying `prettier.yml` is blocked on at the `CI_STATUS_CMD` wait (the
    `LINT_CMD` notes and §3's package layout).
  - `.gitignore` gains `.loop-ledger/`.
- **The fixture issue is sandbox #1.** `replicate.py` refuses otherwise. The source config routed
  #1 to `stub-defer` as its findings index, and its `CLAUDE.md` said no PR is ever opened for #1,
  so a replicate would have deferred its only row. Both now name the source repo's #1. The other
  mentions of #1 name that index by URL or context. The residual risk is a replicate posting
  findings on its own issue.
- **Unchanged:** the preamble already names `${CLAUDE_PLUGIN_ROOT}`. `HERMETIC_TEST_CMD` is `—`
  plus a reason. The fixture `requires` nothing, and its suite runs on the sandbox's system `python3`.

### Pins

| Pin | Value |
|---|---|
| Harness commit | `1ed4518` (`harness_tree_clean: true` on every run below) |
| Fixture base | `4074aad792e28aa965a42b51e0f1a62f67abd2d1` |
| `fixture_sha256` | `7abae85c52790d5fb8d291c12cde8660172ed79474840718203292bb4743cf46` |
| `fixture_tree_sha256` | `99bba43c59d4b85daa99a8bf8866fe2b4deb07628f46c86267904de17e081c42` |
| Python | the host's `Python 3.12.3`, read-only in the sandbox; no `uv` |

### Runs

All four commands are in `replicate-fixtures/loop-199/shakedowns.sh`. An earlier pass at `d55b07b`,
before the round-1 rebinds, gave the same results.

| Run | Command | Exit | Result |
|---|---|---|---|
| `test-bare` | `python3 -m unittest discover -s tests` | 0 | 287 tests, OK, with no git identity in the sandbox `HOME` |
| `test-identity` | the same, after the global git identity `run` sets | 0 | 287 tests, OK |
| `python` | `python3 -VV` | 0 | `Python 3.12.3 (main, Aug 31 2026, 10:18:26) [GCC 13.3.0]` |
| `mutate` | the base tree's `plugins/dev-loop/tools/mutate_verify.py`, on a copy in the sandbox's `/tmp`, with one real mutation and one control | 0 | applied 2, restored 2; killed 1, survived 1; "control proved the pipeline can report a survivor: yes" |

**`test-identity` and `test-bare` agree.** `run` sets a global git identity in the replicate's
`HOME`; `shakedown` does not. The difference did not matter for this suite.

**`mutate` is a proxy.**
- A replicate's step 10 runs the plugin cache's copy of the harness, from the plugin pin, not the
  base tree's copy.
- What `mutate` shows is that the harness runs in the sandbox at all: its isolated copy in `/tmp`,
  its snapshots in system temp, and the suite under `python3 -B`.

## Bounds a paid replicate inherits

- **loop #199's plan is not the historical plan.** At the historical plan gate the human ordered an
  architect review, which reshaped the plan. The shared stop list's one "approve" does not order
  that review. So a replicate implements a plan no architect reviewed, and the 3 / 1 rounds label a
  plan it may not produce. #410's complexity spread rests on those historical labels.
- **loop #199's in-tree engine.** The base tree holds `plugins/dev-loop/skills/dev-loop/`, and its
  `CLAUDE.md` names that directory, so one agent tool read of that copy fails `audit_engine_loads`.
  - The copy cannot be dropped, because the base suite's payload inventory is file-exact.
  - The one historical measurement is 0 such reads, in the session that ran #199
    (`benchmark-fixture-set.md`, pick 4). That is n=1, and it was not a replicate.
- **`/security-review` will likely fire on loop #199 at step 9.**
  - The base config's §4 does not skip `tooling/`, which the pick edits.
  - Its `origin/HEAD` precondition is met, because `build_clone` clones the base, which sets
    `origin/HEAD`.
  - `/security-review` has never run in the sandbox, and any sub-agent type it spawns outside
    `builtin_agents` fails the strata audit.
  - On vote #172 it fires only on §4's sensitive surfaces or a `.claude/`-only change, and the
    historical diff touched only `tests/`.
- **Reaching merge (P5).** loop #199's `MERGE_METHOD` is a merge commit. That matters only once
  #412 lets a replicate reach merge.
- **A host Postgres is reachable** (`host-db` above). This is OPEN for vote #172's paid replicates.
- **vote #172 downloads Python 3.14 and 126 packages** into every replicate, as vote-82 does.
- **GitHub Actions:**
  - vote's `ci.yml` is byte-identical to vote-82's, and it ran green in the sandbox org in #274's
    vote #82 replicates (`control-replay-2026-11.md`).
  - loop #199's PR runs `test.yml` plus `prettier.yml` (`setup-node`), `humanizer-guard.yml` and
    `og-card-guard.yml`. None of those uses a service or `docker build`, and no shakedown reaches
    them.
- **#199's AC4 edits `tests/CLAUDE.md`.** Whether a headless replicate may write a `CLAUDE.md` is
  not established. Writes under `.claude/` are the only refusal on record.
- **The memory snapshot is empty**, as in vote-82.
- **Shakedown output is truncated.** `output_tail` keeps the last 4000 characters, so a chained
  command shows only its last summary. The exit codes show that both halves of `test-hermetic`
  ran.
