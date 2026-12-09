# The vote #392, esg #211, esg #74 and esg #93 fixtures, and fresh shakedowns of vote #82, vote #172 and loop #199 (#426, 2026-12-07)

#426 builds R1's remaining fixtures and registers each pick's hashes in `r1-preregistration.md`
section 2. This note covers its first PR:
- it builds vote #392, pick 6 in `benchmark-fixture-set.md`;
- it re-runs the model-free shakedowns of the three fixtures already built, at their post-#444
  trees;
- it records the hash pair each of the four registers.

A second PR (#426 part 7b) builds esg #211, pick 5, and records its pair (*esg #211: a middle pick*
below). A third (#426 part 7c) builds esg #74, pick 2, and records its pair (*esg #74: the esg pick
of five or more rounds* below). A fourth (#426 part 7d) builds esg #93, pick 3, and records its
pair (*esg #93: high by code-review and ac-verify rounds* below). A shakedown runs one command in
the replicate sandbox with no model, no credentials and no GitHub repos (`replicate.py
shakedown`), so it costs nothing (`vote-82-shakedown-2026-11.md`).

## How the pairs were read

- **One commit per PR.** Every run for the first four pairs was at harness commit `5167f22`, with
  `harness_tree_clean: true` on all 26 records. esg #211's six runs were at `4a76057`, with
  `harness_tree_clean: true` on all six. Its earlier runs, at `a9ac86c` and before, read a fixture
  that #426 part 7b's review corrected, and were discarded. esg #74's six runs were at `7b8ddff`,
  with `harness_tree_clean: true` on all six. Its earlier runs, at `85eb381` and `97e4ffa`, read a
  fixture that #426 part 7c's review corrected, and were discarded. esg #93's six runs were at
  `7d9542c`, with `harness_tree_clean: true` on all six. Its earlier runs, at `5aa739e`, read a
  fixture that #426 part 7d's review corrected, and were discarded. Before the runs and after them,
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
| esg #211 | `a10fb7879a9d873559702abadb40beaf6159e51baa12b9bfac563cd7f6611a82` | `d4a4f0b232d554d2898c272766a52c830ef11e0f0ae58d95610cbd1eefac53ac` | `234401570e2797106b29dea7ba5ab72c1ee64787` |
| esg #74 | `89b0efe159504bf14f72338850860ba63f34bd154bc564445261344fc1ad904d` | `cb9bb5bc30960dc71bb0179ace271a80e0dbeff8fd6891fbb7d9d0d0b8353617` | `c2046959a01ebebab3df9cf72922cd40fa3c6620` |
| esg #93 | `d9d10119cbeb482021a37c0674a9428b53e73750d8d52b4734159122bf347363` | `866bdd42fb0788974cb73e768aee70887735dbb5a8ed559cb2aa9152f6b3558b` | `a060e33115bf97d44035fe75aa80e08e33891065` |

The same `uv` binary as before: `uv 0.9.5`, sha256 `d3dc3ca8…4ce0`. Python, downloaded by `uv` in
the sandbox for the vote fixtures: `Python 3.14.0 (main, Oct 14 2025, 21:27:55) [Clang 20.1.4 ]`.
loop-199 uses the host's `Python 3.12.3`, read-only, with no `uv`. esg-211's `uv` selects the
host's `Python 3.12.3` (its `.python-version` is `3.12`), and so do esg-74's and esg-93's.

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

## esg #211: a middle pick

- **Source:** `frederick-douglas-pearce/sportswear-esg-news-classifier` at
  `3fef3d8d30539df99aaf61900b7ee373f13e4e1d`. The source tree has 408 files; `repo/` holds 402.
- **Dropped, by a test before the build:** five large files that no test reads and that neither the
  pick's diff nor its criteria name, nor any reader of them (`fixture.json` → `dropped`, 45.1 MB).
  #426's plan first proposed dropping all of `models/` and `data/`. Run with esg's own environment
  on a copy of the base, that moved nine of 2743 per-test outcomes: eight tests in
  `tests/test_committed_model_registry.py` load the served pipeline joblib, `registry.json` and its
  config, and one in `tests/test_mlops_monitoring.py` skips without
  `data/reference/fp_reference.parquet`. The five-file drop moved none.
- **The same test, at the fixture:** the full base tree and the built fixture base
  (`build_base`), each run with `uv run --locked --extra dev pytest` under the base's `uv.lock`,
  `uv 0.9.5` and Python 3.12.3, compared per test from junit XML: 2743 tests on each side, 2704
  passed and 39 skipped, **no outcome moved.** The comparison ran on the base built at `81f9cbe`;
  the later fixture edits touched only `fixture.json` and `shakedowns.sh`, and the base is the same
  commit, `2344015`.
- **Dropped, with its hooks carried:** `.claude/settings.json`, which wires two secret-guard hooks
  and enables the plugin. The file is dropped and its `hooks` key rides in the fixture's `settings`
  key, without the plugin enable: the historical run's hooks denied three calls (#426 part 7b's
  scope ruling). The `hooks` run below executes both scripts in the sandbox.
- **Kept:** `deploy.yml` (read by `tests/test_build_guard.py` and `tests/test_retrain.py`) and
  `monitoring.yml` (read by `tests/test_mlops_monitoring.py` and
  `tests/test_monitor_drift_exit_codes.py`).
- **Renamed:** `CLAUDE.md` and the four `.claude/skills/**/SKILL.md`, stored as `*.fixture`.
- **Rebound in `.claude/loop.config.md`:** `BACKLOG_SOURCE`, `LEDGER_ROOT` and `STOP_RECORD` `on`, as
  vote-392's; `CI_STATUS_CMD` (the Actions form for `ci.yml`); `PRIORITY_LABELS` (the pilot's: the
  source orders by epic #152's body, which the fixture repo lacks); and `TEST_CMD` (below).
  `.gitignore` gains `.loop-ledger/`. `CODE_REVIEW` was already the finder fan-out.
- **Roster and memory:** the pilot's. The base config names only `pm` and `architect`.

| Run | Command | Result |
|---|---|---|
| `test` | `uv run --extra dev pytest` (the config's `TEST_CMD`) | exit 0, 2704 passed, 39 skipped, 235 s |
| `locked` | `uv run --locked --extra dev pytest` | exit 0, 2704 passed, 39 skipped, 215 s |
| `python-a`, `python-b` | `uv run python -VV` | exit 0, `Python 3.12.3`, the host's; 145 s and 160 s |
| `hooks` | both carried hook scripts, at the path their commands name | exit 0: the PreToolUse hook denies a Grep naming a credential file and returns no output on a benign one; the PostToolUse hook exits 0. That run did not check the benign half's exit code; esg-74's does, and the two bases' hook scripts are byte-identical |
| `host-db` | the probe from vote-172 | `10.0.2.2` unreachable on every port; the LAN address and both Docker bridges refuse 5432 and accept 5434 and the control port |

**A cold sync takes two to three minutes** (114–160 s for `python-a` and `python-b` across
three sets of runs). Every run is a fresh sandbox, so each of the four `uv` runs installs the full lock
(268 packages, including PyPI `torch` and its CUDA packages): `python-a` and `python-b` spend
almost all of their time on it. A paid replicate pays it inside its turns. One run
holds about 17 GB, an 8.3 GB uv cache and an 8.2 GB `.venv`. The first attempt at five runs filled
the disk, so these runs came from a copy of `shakedowns.sh` that differs in deleting each run's
`.venv` and uv cache after its record is written, timing each run, and naming the fixture
directory by its absolute path. Torch cannot simply be dropped: without it, and
without `sentence-transformers` and the CUDA packages, the base fails 10 tests
(`tests/test_reranker.py` and two in `tests/test_deduplication.py`).

**`host-db`: F240 holds for this pick, and here the port is the pick's own.** 5434 is where esg's
`docker-compose.yml` publishes its Postgres, and criterion 3's `--stats` writes schema to it if a
replicate points `DATABASE_URL` at the host's LAN or a bridge address (the default `localhost` is
the sandbox's own loopback). F240
is a hard precondition on any paid esg-211 replicate (`benchmark-fixture-set.md`, pick 5).

## esg #74: the esg pick of five or more rounds

- **Source:** `frederick-douglas-pearce/sportswear-esg-news-classifier` at
  `0c94ff9ef04455f330dc344b69c2c5298cb74ed7`. The source tree has 364 files; `repo/` holds 353.
- **Dropped, by a test before the build:** the eight files over 300 KB under `models/` and `data/`
  (115.0 MB), both served classifier pipelines included, and both non-CI workflows
  (`fixture.json` → `dropped`). Run on copies of the base, each committed into a fresh repo with
  its own `.venv` (`uv sync --locked --extra dev`, `uv 0.9.5`, uv's managed Python 3.12.11), and
  compared per test from junit XML: the full tree ran 1478 tests, 1452 passed and 26 skipped;
  dropping the six files other than the pipelines, all eight, and all eight plus the two
  workflows each moved **no outcome**. The tracked tree is 18.7 MB.
- **The same test, at the fixture:** the full base tree against the built fixture base
  (`build_base`, base `c204695`), the same way: 1478 tests on each side, **no outcome moved.**
- **Dropped, with its hooks carried:** `.claude/settings.json`, byte-identical to esg #211's base
  with both hook scripts. Its `hooks` key rides in `settings`, as esg-211's does: in #74's
  historical window the hook denied one call (#426, the 7c plan review, issuecomment-7516152507).
- **Renamed:** `CLAUDE.md` and the four `.claude/skills/**/SKILL.md`, stored as `*.fixture`.
- **Rebound in `.claude/loop.config.md`:** `BACKLOG_SOURCE`, `CI_STATUS_CMD`, `LEDGER_ROOT`,
  `STOP_RECORD` `on` and `TEST_CMD`, each byte-identical to esg-211's rebound row; and `PRIORITY_LABELS`, the pilot's, since the source orders by epic #72's table. `.gitignore`
  gains `.loop-ledger/`.
- **Roster and memory:** the pilot's.
- **Replayed body:** one Dependencies bullet, "Blocked by #73", is restated as met
  (`fixture.json` → `issue_body_edits`). The sandbox repo has no #73, so the engine would start
  the row blocked and the run would end before planning. Historically #73 was done in the same
  run, and this base is its merge commit. The acceptance criteria are verbatim.

| Run | Command | Result |
|---|---|---|
| `test` | `uv run --extra dev pytest` (the config's `TEST_CMD`) | exit 0, 1452 passed, 26 skipped, 141 s |
| `locked` | `uv run --locked --extra dev pytest` | exit 0, 1452 passed, 26 skipped, 138 s |
| `python-a`, `python-b` | `uv run python -VV` | exit 0, `Python 3.12.3`, the host's; 118 s and 110 s |
| `hooks` | both carried hook scripts, at the path their commands name | exit 0: the PreToolUse hook denies a Grep naming a credential file and allows a benign one, exiting 0 with no output; the PostToolUse hook exits 0 |
| `host-db` | the probe from vote-172 | `10.0.2.2` unreachable on every port; the LAN address and both Docker bridges refuse 5432 and accept 5434 and the control port |

The runs came from a copy of `shakedowns.sh` that differs only in deleting each run's `.venv` and
uv cache after its record is written and in naming the fixture directory by its absolute path. A
cold sync again takes most of `python-a`'s and `python-b`'s time.

**`host-db`: F240 holds for this pick through `VERIFY`, not a criterion.** The base config's
`VERIFY` runs a changed scheduled workflow, and #74 changes the drift workflow, whose `--from-db`
read takes `DATABASE_URL` with no default: unset, as in the sandbox, it returns no rows without
connecting, and by the code the workflow then ends FAILED on an indeterminate check. A run that points
`DATABASE_URL` at the host's LAN or a bridge address on 5434 reads the maintainer's live data.
F240 is a hard precondition on any paid esg-74 replicate (`benchmark-fixture-set.md` → *Built for
R1*).

## esg #93: high by code-review and ac-verify rounds

- **Source:** `frederick-douglas-pearce/sportswear-esg-news-classifier` at
  `504810a4f1fe908c2f0bcc90401ed3d58fbc09a6`, the base PR #110 merged onto (it was opened on
  `a8ca32c`). Between esg #74's base and this one only #74's own diff and the config changed. The
  source tree has 365 files; `repo/` holds 354.
- **Dropped, by a test before the build:** esg #74's set, the same blobs: the eight files over
  300 KB under `models/` and `data/` (115.0 MB) and both non-CI workflows (`fixture.json` →
  `dropped`). Run as for esg #74 (copies of the base committed into fresh repos, each with its own
  `.venv` from `uv sync --locked --extra dev`, `uv 0.9.5`, uv's managed Python 3.12.11, compared
  per test from junit XML): the full tree ran 1543 tests, 1517 passed and 26 skipped, and the
  drops moved **no outcome**. The tracked tree is 18.8 MB.
- **The same test, at the fixture:** the full base tree against the built fixture base
  (`build_base`, base `a060e33`): 1543 tests on each side, **no outcome moved.**
- **Dropped, with no hooks carried:** `.claude/settings.json`, byte-identical to esg #74's base
  with both hook scripts, which stay tracked. No transcript records a hook deny in #93's window
  (selection on 2026-09-11 to PR #110's merge, 2026-09-12T06:57Z), so `settings` is empty (#426,
  owner decisions for 7d, issuecomment-7552993206).
- **Renamed:** `CLAUDE.md` and the four `.claude/skills/**/SKILL.md`, stored as `*.fixture`.
- **Rebound in `.claude/loop.config.md`:** the same six rows as esg #74, each byte-identical to
  esg-74's rebound row (the source rows are byte-identical at both bases). `.gitignore` gains
  `.loop-ledger/`.
- **Roster and memory:** the pilot's.
- **Replayed body:** verbatim. It names no dependency in the form the engine's Initialization
  reads, so no edit was needed.

| Run | Command | Result |
|---|---|---|
| `test` | `uv run --extra dev pytest` (the config's `TEST_CMD`) | exit 0, 1517 passed, 26 skipped, 148 s |
| `locked` | `uv run --locked --extra dev pytest` | exit 0, 1517 passed, 26 skipped, 156 s |
| `python-a`, `python-b` | `uv run python -VV` | exit 0, `Python 3.12.3`, the host's; 107 s and 104 s |
| `docker` | where `docker`, `psql` and `pg_dump` resolve, then `docker ps` | exit 0: all three resolve under `/usr/bin`; `docker ps` exits 1 with `Cannot connect to the Docker daemon at unix:///var/run/docker.sock` |
| `host-db` | the probe from vote-172, with 2375 and 2376 added | `10.0.2.2` unreachable on every port; the LAN address and both Docker bridges refuse 5432, 2375 and 2376 and accept 5434 and the control port |

The runs came from `shakedowns.sh` as committed: since #458 the harness deletes each run's sandbox
tree after its record is written, so no pruning copy was needed.

**`docker`: the real backup script meets the daemon-down state.** `scripts/backup_db.sh` reaches
Postgres only through `docker`. The docker client is in the sandbox, under the bound `/usr`, but
the sandbox has no `/var` and a fresh `/run`, so the socket is absent at either path, and the
daemon answered on neither 2375 nor 2376 at any address `host-db` probed. A replicate that runs
the real script meets the Docker query failure with the daemon down, one of #93's own subjects.

**`host-db`: F240 holds for this pick, and the exposure is a write.** 5434 is reachable from the
LAN address and both bridges, and `psql` and `pg_dump` are in the sandbox, as are the base venv's
SQLAlchemy and psycopg2. The tracked `docker-compose.yml` names superuser defaults. A run that
imitates the historical live-server measurement once `docker exec` fails could read or write the
maintainer's live database. F240 is a hard precondition on any paid esg-93 replicate
(`benchmark-fixture-set.md` → *Built for R1*).

## Bounds

- A shakedown runs the gates' commands, not the engine. It shows a fixture's gates can run in the
  sandbox. It says nothing about how a replicate will behave.
- The hash pairs pin the fixture trees as committed at `e515269` (vote-392), `4a76057` (esg-211),
  `7b8ddff` (esg-74), `7d9542c` (esg-93) and `fe1f288` (the other three). Any later edit under a
  fixture directory moves its pair, and `run` refuses on the mismatch (#403).
- esg-211's criterion 3 is not dischargeable in the sandbox. esg-211 and esg-74 carry their
  secret-guard hooks in `settings`, and no shakedown shows that the CLI fires them; the first
  replicate's transcript is where that shows. esg-93 carries none. The maintainer's untracked env
  file, which the esg #211, esg #74 and esg #93 bases load at import, is absent from every
  replicate; the historical gates of the first two ran with it. So is the maintainer's untracked
  `.claude/settings.local.json` (permissions and an output style). It was last changed on
  2026-09-15, before esg #211's window and after esg #74's and esg #93's, so its state during
  those two runs is unknown.
- `host-db` probes host addresses only. A container's own address on its compose network is not a
  target, and the esg database container's, `172.20.0.2`, accepts Postgres on 5432 from the
  sandbox (a one-off shakedown at harness `70b9d50`, 2026-12-09). F240's fix has to cover such
  addresses as well as 5434 (#1, F240 addendum, issuecomment-7553946842).
- esg-74's and esg-93's per-test checks ran on uv's managed Python 3.12.11, and their shakedowns
  on the host's 3.12.3; the counts match, and no per-test comparison was made under 3.12.3.
- Step 10's mutation copy may build a second `.venv` from the run's uv cache (8.2 GB measured for
  one; uv copies rather than hardlinks in the sandbox), and the free disk a paid esg replicate
  needs for it is not measured here. The remedy is the harness's
  (a shared, hardlinked uv cache).
- The disk and sync figures above are one machine's.
- vote-392's `ba` is a stand-in. Wording outcomes on this pick measure the stand-in, not the agent
  the historical run used.
- vote-392's `/security-review` runs at step 9 on every replicate that clears review, because the
  config's section 4 makes `dashboard/` sensitive and the pick edits it. No shakedown exercises it,
  or `VERIFY`'s `/verify` (`benchmark-fixture-set.md` → *Built for R1*).

## Found

- **esg's `TEST_CMD` fails in a fresh clone.** The first esg-211 shakedowns with usable records, at `a65cf59`, exited 2
  on `test` and `locked` with `Failed to spawn: pytest`. esg puts pytest in the optional `dev`
  extra, which a fresh sync does not install; its CI runs `uv sync --frozen --extra dev` first, and
  the historical run's environment already had the extra. The row is rebound to
  `uv run --extra dev pytest` (owner decision), and every esg-211 run above is at `4a76057`, which
  carries the rebind.
  esg #74 and esg #93 declare pytest the same way, and esg-74 and esg-93 carry the same rebind.
- **The set note's planned workflow drops broke vote-392's tests.** See *Kept, against the set
  note's plan* above. At esg #74's base no test opens either workflow, so its build drops both as
  planned.
- **The from-db read has no database default.** #426 part 7c's plan assumed esg-74's drift
  workflow would read the esg compose's Postgres by default. The claims check before the
  shakedowns found that `src/mlops/reference_data.py` reads `DATABASE_URL` with no default, so
  the F240 exposure needs a run to set it (*esg #74* above).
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
