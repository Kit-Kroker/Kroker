---
description: 'Stage BE-2 addendum for 027-p7-console: data-plane resilience (T118 findings R9, D1–D3), the Temporal readiness race, and the hooks_receiveWebhook receiver'
---

# Tasks: P7 phase 3 — BE-2 addendum (resilience, readiness, webhook receiver)

**Status**: reviewer-approved (be2-reviewer, round 3), uncommitted. **Owner gate signed 2026-12-18** (§Owner gate):
O1–O6 decided as recommended. One scope question remains open on O2 (O2a, below); it holds only T224's
model-activity half, row `r03`, and T230's matching clause.

**Input**: the BE-2 stage of [tasks-be.md](tasks-be.md) (T201–T220, untouched here); T118's contract and its
measurements (`.workspace/tmp/be1-executor/t118/contract.md` §2.2–2.3, `t118/scoping.md`); the stage exit suite
`tests/platform/test_exit_be1.py`; the inbox cards `.workspace/tasks/2026-12-17-be2-data-plane-resilience.md`,
`.workspace/tasks/2026-12-17-temporal-healthcheck-race.md`, `.workspace/tasks/2026-12-16-hooks-receivewebhook-no-building-task.md`;
[CR-P3-02](change-requests/CR-P3-02.md) §e (e2, e3; signed BE/FE/QA 2026-12-14).

**Scope**: three additions to stage BE-2 that BE-1's merge (PR #34, T102–T118) surfaced. The format, the
`Verify` shorthands (`cc`, `sv`), the rules that hold in every task, and the always-green set (`cc`,
`ruff check .`, `mypy src`, `lint-imports`) are those of [tasks-be.md](tasks-be.md) §Format and §Rules.
IDs continue BE-2's range at **T221** (T201–T220 are taken; a dropped ID is not reused).

**Tests**: required (constitution VII). Every task writes its failing tests first and lands with them green.

## Facts this file rests on (read before the tasks)

These correct the brief where the record says otherwise. Each is checked against the tree at `66de8d72`.

1. **The drill's pin is `GAP_S = 1`, not 3.** R1 was re-ruled on the evening of 2026-12-17
   (`t118/contract.md` §R1, §2.2): 3 s is the _measured edge_ (the suite failed 2 of 7 full runs there:
   `d03[rustfs]`, `d03[postgres]`), and 1 s, Docker's own restart floor, is the pin.
   `tests/platform/test_exit_be1.py:57` and `test_c05_the_pin_gap_is_one_second` (`:945`) hold it.
2. **There are no xfail rows for D1–D3.** The findings are recorded in the suite's docstring and the
   contract, not as tests (R7: "no row for a gap beyond the pin"). BE-2 therefore _writes_ those rows,
   strict-xfail first (T222), and each fix flips its own row (T223–T227).
3. **The finding labels follow T118's contract §2.3**, which the suite's docstring repeats. The inbox card
   numbers them differently. Its D1, "a scheduled activity is never dispatched while Temporal's store is
   down (scheduled ≠ handed to a worker; pass 6 measured)", is the pass-6 capture that `t118/scoping.md:99-108` and contract §2.3 call **D2**.
   It is the same phenomenon, and the record says the activity _was_ started: what was lost is the worker's
   completion report. So there is no fifth finding and no fifth row (Q3, resolved 2026-12-18). The findings are:

   | Label | Finding                                            | Where in code                                                                                                                                                                                                                                                                                                                           | Measured                                                                                                                 |
   | ----- | -------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
   | D1    | the demo driver ends a healthy run on an RPC error | `src/sdlc/demo/run.py:135-143` (`handle.result()` raising during a Temporal restart → `terminate`)                                                                                                                                                                                                                                      | 1 of 2 cells at 5–6 s; survived at 3 s                                                                                   |
   | D2    | a step in flight is orphaned                       | activities with no heartbeat and a 600 s `start_to_close`: the measured one is a **model-request** activity (`agent__planner_agent__model_request`, `AGENT_ACTIVITY_CONFIG`, `src/sdlc/agents/roles.py:41-44`); `ACT` (`stages/code/acts.py:25-28`) has the same shape. The worker stops reporting after ~9 s of `shard status unknown` | pass 6: Postgres (Temporal's store) killed under a history write; the step would wait 600 s, then run again as attempt 2 |
   | D3a   | a step's retries end before a store is back        | `RetryPolicy(maximum_attempts=3)`, default backoff → attempts at 0, 1, 3 s (e.g. `ACT`, `src/sdlc/stages/code/acts.py:25-28`, which `get_task_diff` runs on at `src/sdlc/stages/code/step.py:704-707`)                                                                                                                                  | rustfs fails at 4 s (0 of 2); stores recover in ~5 s                                                                     |
   | D3b   | the export is lost under a `deployed` outcome      | `_EXPORT_ACT` `maximum_attempts=1` (`src/sdlc/stages/retro/step.py:40-43`) and its `except Exception: pass` (`:88-101`)                                                                                                                                                                                                                 | 44 of 45 steps, outcome `deployed`; even with an immediate restart when the kill hits the merge gate                     |
   | R9    | nothing ends a stalled run but its starter         | `start_graph_run` (`src/sdlc/graph/start.py:78`) passes an id and a task queue alone                                                                                                                                                                                                                                                    | a hung run stayed up indefinitely; the demo's `--timeout` ended every 5 s cell                                           |

4. **`test_exit_be1.py` is at 946 of 1000 lines** (the repository's ceiling, no waiver). New drill rows
   cannot go in it. The kit (its §3–6 names) moves to a module beside it first (T221).
5. **`tests/platform/test_exit_be2.py` is already T218's file** (the sandbox stage exit). The resilience
   rows get their own file, `tests/platform/test_drill_resilience.py`, and T218 runs them.
6. **The temporal healthcheck is a port check on purpose.** `docker-compose.prod.yml:256-262`: under mutual TLS
   the server image has no tool that presents a client certificate (busybox `nc` and `wget` only, measured),
   so a "true readiness probe" _inside the server container_ is not available. The namespace job runs in
   `temporalio/admin-tools`, which has the `temporal` CLI and the client pair. The fix therefore belongs in
   the job (`deploy/temporal/setup.sh namespace`), not the healthcheck (O5).
7. **`hooks_receiveWebhook` cannot be finished inside BE-2's own dependencies.** It is served by the
   data-plane gateway (`kroker_gateway`, T403, BE-4), its documents land with T424 (BE-4), its signing
   secret lives in `SecretsBackend` (T213, BE-2), and its 404 needs the automation and its trigger (T713,
   BE-7). The receiver is numbered in BE-2 as the owner approved, but it carries cross-stage `After` edges
   and is **not** in the stage exit's `After`, so Checkpoint BE-2 does not wait on BE-4 or BE-7 (O6).

## Owner gate

Engine behavior changes are the owner's (inbox card "Owner sign-off needed"; `docs/roadmap/p7-delivery.md`).
**DECIDED 2026-12-18 by the owner: every decision as recommended.** T221 records them in
`be2-owner-gate.md` with the owner's signature; **T222–T227 do not start until that record is committed**
(T222's rows encode O1, O2 and O4's bounds).

| #   | Decision                                   | Kind                                                     | Decided 2026-12-18                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 | Task             |
| --- | ------------------------------------------ | -------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------- |
| O1  | **Store retry budget**                     | engine behavior                                          | **DECIDED**: initial 1 s, coefficient 2, max interval 10 s, **at least 30 s of cumulative backoff**; `maximum_attempts` derived, not hand-set                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | T223             |
| O2  | **Orphaned step (D2)**                     | engine behavior                                          | **DECIDED**: `heartbeat_timeout=30s` on step activities whose `start_to_close` exceeds 2 min, heartbeating from the loop; short store steps keep their timeout                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     | T224             |
| O3  | **Lost export (D3b)**                      | engine behavior; outcome semantics                       | **DECIDED**: the export gets O1's budget; exhaustion fails the run through the existing failure path; no new outcome value                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         | T225             |
| O4  | **Run ceiling (R9)**                       | engine behavior                                          | **DECIDED**: a no-progress watchdog (no step completed and no open human gate for `stall_s`, default 30 min) fails the run with a named reason; absolute `execution_timeout` of 7 days as the backstop                                                                                                                                                                                                                                                                                                                                                                                                                                             | T226             |
| O5  | **Temporal readiness**                     | ops (compose/script)                                     | **DECIDED**: the namespace job retries `operator namespace create`/`describe` on "not healthy yet" until `TEMPORAL_SETUP_TIMEOUT`; the healthcheck stays a port check                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | T228             |
| O6  | **Receiver placement**                     | plan                                                     | **DECIDED**: T229 stays in BE-2, outside the stage exit's `After`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  | T229             |
| O2a | **O2's reach to model-request activities** | engine behavior; recorded ruling under FR-019 (spec 003) | **OPEN, back to the owner.** D2's measured case is a model-request activity. `src/sdlc/agents/loader.py:583-592` refuses to load a role whose model activity has a `heartbeat_timeout` (FR-019 "strict neutrality": a difference needs an explicit, recorded ruling). O2 as signed names "step activities". Covering model activities takes a ruling that lifts the guard for them, recorded in `be2-owner-gate.md`; the ruling **states its effect on attempts and spend** (FR-014, spec 003 `spec.md:125`; the effect is named at `:89`). Without it, T224 covers `ACT` and the stage activities only, and `r03` stays XFAIL as a recorded limit | T224, T222 `r03` |

## Stage BE-2 addendum — tasks

### Part A — the drill grows first (RED)

- [x] T221 [BE] [US1] **Owner gate record for BE-2 engine changes, and the drill kit leaves the suite file**.
      (1) Write `.specify/specs/027-p7-console/be2-owner-gate.md`. It records the answers above (signed 2026-12-18):
      O1–O6 as decided, the numbers T223–T226 use, the answer to O2a once given (a ruling states its effect on
      attempts and spend, FR-014), and the line
      `Signed (Owner): <name> 2026-12-18`. (2) Move the kit of `tests/platform/test_exit_be1.py`
      (contract §3–6: `bounded`, `popen`, `docker`, `Install`, `make_install`, `kill_and_restart`, `DemoRun`,
      `start_demo`, `read_history`, `compare`, the storage readers) into `tests/platform/drill_kit.py` unchanged;
      the suite imports it. `h09`/`h10` ("one door") now look in the kit. No row changes meaning; `GAP_S` stays 1.
  - Files: `.specify/specs/027-p7-console/be2-owner-gate.md`, `tests/platform/drill_kit.py`, `tests/platform/test_exit_be1.py`
  - After: T118
  - Verify: `grep -qE '^Signed \(Owner\): .+' .specify/specs/027-p7-console/be2-owner-gate.md && pytest tests/platform/test_exit_be1.py -q -m "not docker" && pytest -m docker tests/platform/test_exit_be1.py -q`

- [x] T222 [BE] [US1] **The resilience rows, written failing** (`strict=True` xfail, each naming its finding and its fixing task):
      `r01[service]` a kill with `WIDE_GAP_S` (O1's budget allows it; recommended 6 s, past the 5–6 s cells) in the code stage
      ends the run like the reference (D3a; postgres, temporal, rustfs); `r02` temporal killed at the plan gate with
      `WIDE_GAP_S`, the driver does not end the run (D1); `r03` Postgres (Temporal's store) killed with `WIDE_GAP_S` while a
      model-request activity is in flight, as pass 6 measured it: the step comes back within O2's bound, not 600 s
      (D2; it flips only if O2a extends O2 to model activities, otherwise it stays XFAIL with that reason); `r04` rustfs down through the export at the merge gate: the run is not `deployed`
      with a missing export (D3b); `r05` a run stalled by a blocked step closes with the stall reason within O4's
      bound (R9, the stall bound lowered for the row through the run input). `GAP_S` and `test_c05` stay as they are:
      1 s is still BE-1's floor.
  - Files: `tests/platform/test_drill_resilience.py`
  - After: T221
  - Verify: `pytest -m docker tests/platform/test_drill_resilience.py -q -rxX` (every row XFAIL, none XPASS)

### Part B — the engine fixes (owner-gated: T221 signed)

- [x] T223 [BE] [US1] **One store retry policy** (D3a, O1): `STORE_RETRY` and `store_act(...)` in `src/sdlc/pools.py`
      beside the queue classes, with O1's numbers; every activity that touches the board, ledger, artifact or memory
      store schedules through it, including `ACT` (`stages/code/acts.py:25`, the config `get_task_diff` runs on), `FS_ACT` (`workflows/crew.py:60`), `_LEDGER_ACT` and `_MEM_ACT`
      (`stages/retro/step.py:36-47`). Unit test: for every store-touching activity name in `pools.py`, the policy's
      cumulative backoff before the last attempt is ≥ O1's budget (computed, not hand-listed), and no store-touching
      call site builds its own `RetryPolicy`. Flips `r01`.
  - Files: `src/sdlc/pools.py`, `src/sdlc/stages/code/acts.py`, `src/sdlc/workflows/crew.py`, `src/sdlc/stages/retro/step.py`, the other `src/sdlc/stages/*/step.py` and `src/sdlc/workflows/*.py` call sites the test names, `tests/test_store_retry.py`, `tests/platform/test_drill_resilience.py`
  - After: T221, T222, T202 (the same `pools.py`; take T202 first)
  - Verify: `pytest tests/test_store_retry.py tests/test_pools.py tests/test_pools_call_sites.py -q && pytest -m temporal tests/graph_workflow -q && pytest -m docker tests/platform/test_drill_resilience.py -q -k r01`

- [x] T224 [P] [BE] [US1] **A finished step is not orphaned** (D2, O2): per O2, every step activity whose
      `start_to_close` exceeds 2 minutes heartbeats and carries `heartbeat_timeout`; a lost completion is retried
      within that bound. Model-request activities (`AGENT_ACTIVITY_CONFIG`, guarded by `agents/loader.py:583-592`)
      are in scope only if O2a rules so: then the guard admits 30 s for them and its test records the ruling. Temporal-tier test: a worker killed after the activity's body returns re-runs the step within
      the bound and the run's history has no 600 s gap. Flips `r03`.
  - Files: `src/sdlc/stages/*/step.py` except `src/sdlc/stages/retro/step.py` (T225's; its configs sit under O2's 2-minute threshold), `src/sdlc/stages/code/acts.py` (`ACT`'s heartbeat; T223 lands first), `src/sdlc/harness/` (the heartbeat in the long activities), `src/sdlc/agents/{roles,loader}.py` (only under an O2a ruling), `tests/graph_workflow/test_step_heartbeat.py`, `tests/platform/test_drill_resilience.py`
  - After: T223
  - Verify: `pytest -m temporal tests/graph_workflow/test_step_heartbeat.py -q && pytest -m docker tests/platform/test_drill_resilience.py -q -k r03`

- [x] T225 [P] [BE] [US1] **A lost export fails the run** (D3b, O3): `export_run_artifacts` uses `STORE_RETRY`; the
      `except Exception: pass` around it (`stages/retro/step.py:88-101`) goes, and exhaustion fails the run through
      the existing failure path. The other best-effort calls beside it (memory reflect, retention downgrade) keep
      their behavior and say why in one comment each. Temporal-tier test with a failing export fake: outcome is not
      `deployed`. Flips `r04`.
  - Files: `src/sdlc/stages/retro/step.py`, `tests/retro/test_export_failure.py`, `tests/platform/test_drill_resilience.py`
  - After: T223
  - Verify: `pytest -m temporal tests/retro/test_export_failure.py -q && pytest -m docker tests/platform/test_drill_resilience.py -q -k r04`

- [x] T226 [BE] [US1] **A run has a ceiling** (R9, O4): `start_graph_run` (`graph/start.py:78`) sets the absolute
      `execution_timeout` from O4; the graph workflow runs the stall watchdog (a durable timer reset on every completed
      step, paused while a human gate is open) and fails with a named reason. Both numbers come from the pipeline's
      limits with O4's defaults. Changes to the start input stay inside `GraphRunInput`; if a frozen contract
      (`GraphStart`, T415) needs a field, that is a change request, not a workaround. Tests: a stalled run fails at
      the bound; a run parked at a gate past the bound does not. Flips `r05`.
  - Files: `src/sdlc/graph/start.py`, `src/sdlc/workflows/graph.py`, `src/sdlc/run_budget.py` (client-side validation of the two new limits only; it stays unimported by any workflow module, `run_budget.py:5-8`; the defaults live with the pipeline limits), `tests/graph_workflow/test_run_ceiling.py`, `tests/platform/test_drill_resilience.py`
  - After: T223
  - Verify: `pytest -m temporal tests/graph_workflow/test_run_ceiling.py -q && pytest -m docker tests/platform/test_drill_resilience.py -q -k r05`

### Part C — the driver and the stack (no owner gate beyond T221)

- [x] T227 [P] [BE] [US1] **The demo driver survives a Temporal restart** (D1): in `run_demo`, an RPC `Unavailable`
      (or a deadline) from `handle.result()` or from `_drive`'s query/submit is retried within O1's budget; only the
      run's own failure, the demo's `--timeout` or Ctrl-C reach `terminate`. Unit test with a handle fake that raises
      `Unavailable` twice, then returns. Flips `r02`.
  - Files: `src/sdlc/demo/run.py`, `tests/test_demo_driver_rpc.py`, `tests/platform/test_drill_resilience.py`
  - After: T221, T222
  - Verify: `pytest tests/test_demo_driver_rpc.py -q && pytest -m docker tests/platform/test_drill_resilience.py -q -k r02`

- [x] T228 [P] [BE] [US1] **The namespace job waits for the frontend, not the port** (inbox card 2026-12-17, O5):
      `setup.sh namespace` retries its first call on "Frontend is not healthy yet" (and on a refused connection)
      once a second until `TEMPORAL_SETUP_TIMEOUT`, then fails with the last answer. The healthcheck and its comment
      stay (fact 6). Script test with a `temporal` CLI fake that answers "not healthy" three times; the
      `test_backup_scripts.py::test_d04` bring-up passes five runs in a row.
  - Files: `deploy/temporal/setup.sh`, `tests/platform/test_temporal_setup.py`
  - After: T221
  - Verify: `pytest tests/platform/test_temporal_setup.py -q && for i in 1 2 3 4 5; do pytest -m docker tests/platform/test_backup_scripts.py -q -k d04 || exit 1; done`

### Part D — the webhook receiver (CR-P3-02 e2, e3; cross-stage)

- [ ] T229 [BE] [US3] **`hooks_receiveWebhook`** (FR-AUT-003; CR-P3-02 e2, e3): `POST /data/v1/hooks/{automation_id}`
      on the data-plane gateway, security scheme `webhookSignature` (`X-Kroker-Signature: sha256=<hex>`, HMAC-SHA256 over
      the raw body), pseudo-permission `webhook.signature`, which reaches this operation alone. The secret is read from
      `SecretsBackend` by the trigger's reference; the comparison is constant-time. `202 {accepted: true, event_id}`,
      `event_id` = SHA-256 of the body; a re-sent body starts nothing more (one start per external event). `401` when
      the signature is missing or does not verify; `404` for an unknown automation or one whose trigger is not a
      webhook. A verified event is handed to the issue-intake start that T714 builds (an interface this task defines
      and T714 consumes). Tests: the three examples of CR-P3-02 (`hooks_receiveWebhook.{accepted-202,unauthenticated-401,not-found-404}`)
      served exactly; a replay is accepted and starts nothing; a valid signature under another automation's secret is 401.
  - Operations: `hooks_receiveWebhook`
  - Files: `src/kroker_gateway/apps/hooks/{__init__,api,services}.py`, `src/kroker_gateway/urls.py` (the route, created by T403), `src/kroker_gateway/settings.py` (the app registered; created by T403), `tests/kroker_gateway/hooks/test_receive_webhook.py`
  - After: T213 (BE-2), T403, T424, T425 (BE-4: the gateway, the documents, `check_conformance.py`), T713 (BE-7); not in T218's `After`
  - Verify: `pytest tests/kroker_gateway/hooks/test_receive_webhook.py -q && python scripts/check_conformance.py`

### Part E — the stage exit takes the widened window

- [x] T230 [BE] [US1] **The window widens in the stage exit**: every `strict=True` xfail of
      `test_drill_resilience.py` is removed (T223–T227 flipped them); `WIDE_GAP_S` is pinned by its own `c` row the
      way `test_c05` pins `GAP_S`; the module docstring states the new window, which finding each row retired, and that
      `GAP_S = 1` remains BE-1's floor. `test_exit_be1.py`'s docstring (h12) says D1–D3 and R9 are retired by BE-2,
      naming this file. **If O2a was refused**, `r03` keeps its marker as the recorded limit (FR-019), and both
      docstrings say D2's model-request half remains a recorded limit rather than retired. Three full runs of the file green.
  - Files: `tests/platform/test_drill_resilience.py`, `tests/platform/test_exit_be1.py`
  - After: T223–T228
  - Verify: `for i in 1 2 3; do pytest -m docker tests/platform/test_drill_resilience.py -q || exit 1; done && pytest -m docker tests/platform/test_exit_be1.py -q`

## Dependencies

```text
T118 ─ T221 (owner gate + kit) ─ T222 (RED rows) ─┬─ T223 (store retry) ─┬─ T224 [P]
                                                  │                      ├─ T225 [P]
                                                  │                      └─ T226
                                                  ├─ T227 [P] (driver)
                                                  └─ T228 [P] (namespace job; needs T221 only)
T223–T228 ─ T230 ─ T218 (stage exit, amended)
T213 + T403 + T424 + T425 + T713 ─ T229   (outside the stage exit)
```

- **Parallel**: T224 and T225 touch disjoint call sites once T223 has moved the store policy (T224's grant excludes
  `stages/retro/step.py`); T227 and T228 are disjoint from everything in Part B.
- **Shared file** (the **Shared files** rule of tasks-be.md §Rules that hold in every task: they do not count against `[P]`): `tests/platform/test_drill_resilience.py`.
  T222 writes it and T230 closes it. T223–T227 each edit only their own row's `xfail` marker, a row-local, one-line
  change; take those edits in task order when two land together.
- **Cross-stage edges** (to add to tasks-be.md's edge table): T229 waits for T403, T424, T425 (BE-4) and T713 (BE-7).
  T223's wait for T202 (`pools.py`) is inside BE-2 and stays in its own `After`.

## Who executes

| Executor                                                                    | Tasks                  |
| --------------------------------------------------------------------------- | ---------------------- |
| Crew only: specs and owner records                                          | T221                   |
| Crew runs, harness MAY help with code: engine behavior under the owner gate | T223, T224, T225, T226 |
| Crew only: security boundaries and credentials                              | T229                   |
| Crew only: CI, gates (deploy scripts)                                       | T228                   |
| Crew runs, harness MAY help with code: drill rows and the stage exit        | T222, T230             |
| Harness MAY take                                                            | T227                   |

## Amendments to tasks-be.md (orchestrator applies after the owner gate; not made here)

1. Stage BE-2: link this file under the stage heading.
2. T218 `After`: `T201–T217, T220` → `T201–T217, T220, T230`; T218's Verify already runs `tests/platform`.
3. Cross-stage edge table: the T229 rows above.
4. `## Who executes`: the rows above, merged into their classes.
5. T714: "A webhook trigger is built as CR-P3-02 (e) settled it" → add "its receiver is T229; T714 implements the
   intake start T229 hands verified events to", and `After` gains T229.
6. Close the three inbox cards as `queued` with this file's path.

## Open questions for the orchestrator

- Q1: R9's measured fact is "a hung run stayed up indefinitely", but the drill never parked a run at a human gate
  past an hour. O4's recommendation (watchdog paused at gates) rests on the product's gate model, not a measurement.
- Q2: D2's give-up after ~9 s is the SDK's. O2 assumes the long step activities can heartbeat from a loop. A
  harness activity that blocks on one subprocess call needs a heartbeat thread. T224's executor confirms which
  activities that applies to before its RED. The model-request half is O2a.
- Q3: **resolved 2026-12-18** (fact 3): the card's D1 is the pass-6 capture the record calls D2. No fifth row.

## Phase 1: Convergence

Appended by `/speckit.converge` on 2026-12-21 (pass 1 over this file, after T230's gate). Three findings: one
stale line pair that T224's diff should have moved, and the two halves of O2 that T224 recorded or missed. They
close O2 as signed; none needs a new owner decision. Who executes: as T224's row for T232 and T233 (engine
behavior under O2, already signed); T231 is documents. T229 is **not** repeated here: it stands as written,
blocked on its `After` set (O6). Amendment 2 to `tasks-be.md` (T218's `After`) reads `T230, T231–T233` once these
land, and the stage exit verifies them with the rest.

- [x] T231 [BE] [US1] **The draft slices' `AGENTS.md` say what their activity does now** per Constitution VIII
      (`contradicts`, CRITICAL): `src/sdlc/stages/constitution/AGENTS.md:29-30` and
      `src/sdlc/stages/requirements/AGENTS.md:33-34` still read "10 min start-to-close, 3 attempts; no
      heartbeat — the run is short". T224 put O2's 30 s `heartbeat_timeout` on both `DRAFT_ACT`s, so the two
      files deny a bound their code carries. Each line states the bound and where the beat comes from
      (`heartbeat_while` around the role call). One row in the O2 inventory file pins it: a stage whose draft
      config carries the bound is not described as having no heartbeat.
  - Files: `src/sdlc/stages/constitution/AGENTS.md`, `src/sdlc/stages/requirements/AGENTS.md`, `tests/graph_workflow/test_step_heartbeat.py`
  - After: T224
  - Verify: `pytest -m temporal tests/graph_workflow/test_step_heartbeat.py -q`

- [x] T232 [P] [BE] [US1] **O2's bound lands on the two graph-node configs whose bodies already beat** per
      T224 / O2 (`partial`, HIGH): `workflows/task_host.py:51` `ACT` (schedules `create_worktree` and
      `merge_into_integration`) and `workflows/graph_nodes/precode.py:41` `ACT` (schedules
      `setup_integration_branch`) are 10-minute configs with no `heartbeat_timeout`, while T224 wrapped all
      three bodies in `heartbeat_while`: the beat is sent and nothing enforces it, so a lost completion report
      still waits 600 s there (D2's gap). Both configs carry `heartbeat_timeout=pools.O2_HEARTBEAT`, and the
      inventory test's `_scope()` reads the two modules so the bound cannot be dropped again. No body changes:
      a body that beats is what a bound needs, and these three already do.
  - Files: `src/sdlc/workflows/task_host.py`, `src/sdlc/workflows/graph_nodes/precode.py`, `tests/graph_workflow/test_step_heartbeat.py`
  - After: T224
  - Verify: `pytest -m temporal tests/graph_workflow/test_step_heartbeat.py -q && pytest -m docker tests/platform/test_drill_resilience.py -q -k r01`

- [ ] T233 [P] [BE] [US1] **The recorded remainder of O2 closes: every stage step config over two minutes carries
      the bound** per T224 / O2 (`partial`, HIGH): the four configs in `NOT_YET_BEATING`
      (`tests/graph_workflow/test_step_heartbeat.py`: merge `_ACT` and `_INTEG_ACT`, analyze `_ACT`, review
      `ACT`) get `heartbeat_timeout` in the same diff that makes their long users beat. Seven bodies:
      `prepare_base_worktree` (`vcs/integration.py`), `measure_coverage`, `open_pull_request` and
      `run_integration_checks` (`stages/merge/activities.py`), `run_lint` and `scoped_security_scan`
      (`stages/qa/activities.py`), `build_trace_inventory` (`stages/analyze/activities.py`). A body with no
      `await` sheds its blocking work to a thread under `harness.base.heartbeat_while`, as T224 did three times
      in `vcs/`; a body that awaits is wrapped. `evaluate_gate` stays bare (pure, three lines).
      `review/step.py`'s `ACT` takes the bound as it is: its one user, `load_session`, already beats and already
      carries the bound through `store_act`. With that the exemption list and its two branches go, the store-site
      row covers review, the `START_TO_CLOSE_S` comment that still says `ACT` has no heartbeat goes, and the
      merge, analyze and review slices' `AGENTS.md` say which of their activities beat. Each wrapped body gets a
      unit row that it beats while its work is blocked. Retry semantics do not change: the bound only shortens a
      lost report's wait from 600 s (1800 s for the integration checks) to 30 s.
  - Files: `src/sdlc/stages/merge/{step,activities}.py`, `src/sdlc/stages/qa/activities.py`, `src/sdlc/stages/analyze/{step,activities}.py`, `src/sdlc/stages/review/step.py`, `src/sdlc/vcs/integration.py`, `src/sdlc/stages/{merge,analyze,review}/AGENTS.md`, `tests/graph_workflow/test_step_heartbeat.py`, the bodies' unit suites (`tests/test_vcs_activities.py`, `tests/test_scoped_lint.py`, `tests/test_measure_coverage.py`, `tests/test_scoped_security_scan.py`, `tests/test_open_pull_request.py`, `tests/test_integration_checks.py`, `tests/analyze/test_trace_inventory.py`)
  - After: T224, T232 (one executor takes the shared test file in this order; the edits are disjoint)
  - Verify: `pytest -m temporal tests/graph_workflow/test_step_heartbeat.py -q && pytest tests/replay -m "temporal or not temporal" -q && pytest -m docker tests/platform/test_drill_resilience.py -q -k r04`
