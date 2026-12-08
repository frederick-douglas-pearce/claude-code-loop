# The vote #392 fixture, and fresh shakedowns of vote #82, vote #172 and loop #199 (#426, 2026-12-07)

#426 builds R1's remaining fixtures and registers each pick's hashes in `r1-preregistration.md`
section 2. This note covers its first PR:
- it builds vote #392, pick 6 in `benchmark-fixture-set.md`;
- it re-runs the model-free shakedowns of the three fixtures already built, at their post-#444
  trees;
- it records the hash pair each of the four registers.

esg #74, esg #93 and esg #211 come in later #426 PRs. A shakedown runs one command in the replicate
sandbox with no model, no credentials and no GitHub repos (`replicate.py shakedown`), so it costs
nothing (`vote-82-shakedown-2026-11.md`).

## How the pairs were read

- **One commit for every run.** Every run below was at harness commit `5167f22`, with
  `harness_tree_clean: true` on all 26 records. Before the runs and after them,
  `git status --ignored --porcelain docs/research/replicate-fixtures` was empty, so no ignored
  stray sits in any tree hash (F243 on #1). Output went to a directory outside the repo.
- **A pair counts only from the final fixture commit** (#426's plan). The first pass, at `247e42f`,
  was discarded for two reasons. It ran with uncommitted edits under `docs/research/`
  (`harness_tree_clean: false`). And it found the vote-392 defect below, whose fix changed that
  fixture.
- **vote-82, vote-172 and loop-199 did not move.** Their `fixture_sha256`, `fixture_tree_sha256` and
  `base_sha` are the values PR #448 registered when #444 bound `STOP_RECORD` on in every fixture.
  This note re-reads them; it does not change them.

| Pick | `fixture_sha256` | `fixture_tree_sha256` | Fixture base |
|---|---|---|---|
| vote #82 | `77c1bad0ce6bb31fbdc66d32b6f162d3c480e5db008ceafd2ede2ba8a0bafa6e` | `4712b84df8aca44cf712dc8169efd8bb4fb6a798956347aa954d7a792a205c01` | `1e5ceb38945986b1f948c1b81da6e1195cf16486` |
| vote #172 | `1b2c88a3892c9e581be103783e2172751e6d89599354f48ede1f672ee88c21a1` | `e463196558bf7532e554e85ceb3ffbeb8e9609af821fc9494e9e7c4b1df706ec` | `53242928ff294c1ed00318ca8d1fdccb1cc1549b` |
| loop #199 | `124d6fe0fbcaabfe9f438535a4e6de960a87336df6c733a609bee4425a539b8b` | `a1ad1f440c3a2e23c7a4a5f84e772f6668401c00d9ac1a24347864e53bbfbcbf` | `5a166cbdd602aaca79c7f89d15ca1cec07414b15` |
| vote #392 | `5d8aa02c01020c824f24002862bb5cd65f12296ddd7da7df6d237332d3ddf586` | `41d6f30b439dfda094c9ba6ac0897d11aa23cd211e31d797292f1a2ad5dc8752` | `03d5cd5200e304e4fe9d3c18c4c1d4fda15373da` |

The same `uv` binary as before: `uv 0.9.5`, sha256 `d3dc3ca8…4ce0`. Python, downloaded by `uv` in
the sandbox: `Python 3.14.0 (main, Oct 14 2025, 21:27:55) [Clang 20.1.4 ]`. loop-199 uses the
host's `Python 3.12.3`, read-only, with no `uv`.

## vote #392: the low pick

- **Source:** `frederick-douglas-pearce/us-presidential-vote-analysis` at
  `b8dcb4be0f0056a7de442f5f4e63be812bd2ebca`. The source tree has 391 files; `repo/` holds 390.
- **Dropped:** `.claude/settings.json`, which enables the dev-loop plugin only, as in vote-82 and
  vote-172.
- **Kept, against the set note's plan:** `api-canary.yml`, `deploy.yml` and `pages-sync.yml`. Unit
  tests at this base read each one
  (`tests/unit/test_dashboard_canary.py`, `test_deploy_summary_check.py` and
  `test_publish_to_pages.py`). The first pass, with the three dropped, failed 45 tests, all in
  those three modules. `fixture.json` → `kept` gives each one's triggers.
- **Rebound in `.claude/loop.config.md`:**
  - `BACKLOG_SOURCE`, `CI_STATUS_CMD` (the Actions form for `ci.yml`), `LEDGER_ROOT`, and
    `STOP_RECORD` `on`. Each row is vote-172's, byte for byte.
  - `CODE_REVIEW`, which becomes the pilot's finder fan-out.
  - The `### CODE_REVIEW` subsection and section 5's follow-up-commit line.
  - Two sentences in section 6 that called the gate a skill invoked by name.
  - The preamble already named `${CLAUDE_PLUGIN_ROOT}` at this base.
  - `.gitignore` gains `.loop-ledger/`.
- **Renamed:** all seven `CLAUDE.md` files, root and nested.
- **Roster:** the pilot's `architect` and `pm`, plus a synthetic `ba`. The base config runs `ba` at
  the plan step, in code-review round 1 and at the merge gate, and two of the issue's three criteria
  defer wording to it.
  - The `ba` is named in `fixture.json` → `roster_extra`, with `{{MODEL}}`/`{{EFFORT}}`, so it runs
    in the replicate's stratum.
  - It is a stand-in, not the historical agent (`benchmark-fixture-set.md` → *Built for R1*).
  - The roster test in `test_replicate.py` (`roster_and_memory_breaks`) is default-deny: no
    `roster_extra` key means the pilot's roster exactly, and an extra file must be named and carry
    a reason.

| Run | Command | Exit | Result |
|---|---|---|---|
| `test-hermetic` | `uv run pytest && unshare -rn -- sh -c 'ip link set lo up && uv run pytest'` | 0 | Both halves ran. The hermetic half: 5596 passed, 44 skipped, 209 deselected. |
| `socket-open` | the 1.1.1.1:443 probe | 0 | Control: the probe connects from the sandbox. |
| `socket-blocked` | the same probe inside `unshare -rn` | 1 | `OSError: [Errno 101] Network is unreachable`. The block is at socket level. |
| `lint-type` | `uv run ruff check && uv run mypy` | 0 | `All checks passed!`; `Success: no issues found in 220 source files` |
| `locked` | `uv run --locked pytest` | 0 | 5596 passed, 44 skipped, 209 deselected |
| `python-a`, `python-b` | `uv run python -VV` | 0 | the same build string both times |

`test-hermetic` took 380 s and `locked` 199 s, the slowest gates of any fixture so far. The suite
prints `snapshot refresh failed; keeping the current snapshot` and passes. That is the base's own
offline behavior, not a sandbox fault.

## The three re-shakedowns

Every command and expected result is as in `vote-82-shakedown-2026-11.md` and
`p4-fixtures-shakedown-2026-11.md`. Only the tree changed at #444, by the `STOP_RECORD` row.

| Fixture | Runs | Result |
|---|---|---|
| vote-82 | the seven in its `shakedowns.sh` | all as expected: `test-hermetic` and `locked` 698 passed, 12 skipped, 10 deselected; `lint-type` clean over 100 source files; `socket-blocked` exits 1 with ENETUNREACH |
| vote-172 | the eight in its `shakedowns.sh` | all as expected: `test-hermetic` and `locked` 1299 passed, 14 skipped, 14 deselected; `lint-type` clean over 123 source files; `socket-blocked` exits 1 with ENETUNREACH |
| loop-199 | the four in its `shakedowns.sh` | all as expected: `test-bare` and `test-identity` ran 287 tests, OK; `mutate` killed 1, survived 1 (the control) |

**`host-db` (vote-172) is unchanged, so F240 still stands.** `10.0.2.2` is unreachable on every
port. The host's LAN address and both Docker bridges refuse 5432, and accept 5434 and the control
port. A Postgres published on the host is still reachable from a replicate, which remains a hard
precondition on any paid vote-172 replicate (#1, F240).

## Bounds

- A shakedown runs the gates' commands, not the engine. It shows a fixture's gates can run in the
  sandbox. It says nothing about how a replicate will behave.
- The hash pairs pin the fixture trees as committed at `e515269` (vote-392) and `fe1f288` (the
  other three). Any later edit under a fixture directory moves its pair, and `run` refuses on the
  mismatch (#403).
- vote-392's `ba` is a stand-in. Wording outcomes on this pick measure the stand-in, not the agent
  the historical run used.
- vote-392's `/security-review` runs at step 9 on every replicate that clears review, because the
  config's section 4 makes `dashboard/` sensitive and the pick edits it. No shakedown exercises it,
  or `VERIFY`'s `/verify` (`benchmark-fixture-set.md` → *Built for R1*).

## Found

- **The set note's planned workflow drops broke vote-392's tests.** See *Kept, against the set
  note's plan* above.
- **Three reasons in vote-392's `fixture.json` are wrong. They are left as written so the pair
  registered above does not move.** Correct them at the next vote-392 rebuild:
  - `kept` → `api-canary.yml` says the workflow needs a secret and fails without it. It needs none:
    its one secret, the dead-man ping, is optional. And its job runs only when the repo variable
    `CLOUDFLARE_HOSTNAME` is set, which the harness never sets, so the job is skipped.
  - `kept` → `deploy.yml` says the workflow needs secrets. Its two secrets, the Cloudflare token
    and zone, are read only in a step gated on `CLOUDFLARE_HOSTNAME` and are optional; the deploy
    authenticates through repo variables.
  - `roster_extra` → `ba.md` says that without `ba`, `check_strata` refuses its spawn.
    `check_strata` refuses nothing. It runs only in the audit after the run (`write_audit`).
    Without `ba`, the spawn fails as an unknown agent type, and section 6 stops on a wording-spec
    `gate-error`.
- **One stale example is left in vote-392's config.** Section 6 still names `.claude/loop/` as a
  gitignored path, where the rebound `LEDGER_ROOT` is `.loop-ledger/`. The command it describes
  scans the whole tree either way, so the source's bytes stand.
