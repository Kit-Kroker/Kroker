# BE-2 owner gate — engine-behavior decisions for the resilience work

Recorded by T221 (`.specify/specs/027-p7-console/tasks-be2.md` §Owner gate) on 2026-12-18.
**DECIDED 2026-12-18 by the owner: every decision as recommended.** T222–T227 do not start
until this record is committed; T222's rows encode O1, O2 and O4's bounds.

Provenance: the inbox card `.workspace/tasks/2026-12-17-be2-data-plane-resilience.md`
("Owner sign-off needed") and `docs/roadmap/p7-delivery.md` — engine behavior changes are the
owner's. The findings the decisions answer are T118's (`.workspace/tmp/be1-executor/t118/contract.md`
§2.2–2.3 and `t118/scoping.md`), repeated in the docstring of `tests/platform/test_exit_be1.py`.

## The decisions

| #   | Decision               | Kind                               | Decided 2026-12-18                                                                                                                                                                                     | Task |
| --- | ---------------------- | ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---- |
| O1  | **Store retry budget** | engine behavior                    | **DECIDED**: initial 1 s, coefficient 2, max interval 10 s, **at least 30 s of cumulative backoff**; `maximum_attempts` derived, not hand-set                                                          | T223 |
| O2  | **Orphaned step (D2)** | engine behavior                    | **DECIDED**: `heartbeat_timeout=30s` on step activities whose `start_to_close` exceeds 2 min, heartbeating from the loop; short store steps keep their timeout                                         | T224 |
| O3  | **Lost export (D3b)**  | engine behavior; outcome semantics | **DECIDED**: the export gets O1's budget; exhaustion fails the run through the existing failure path; no new outcome value                                                                             | T225 |
| O4  | **Run ceiling (R9)**   | engine behavior                    | **DECIDED**: a no-progress watchdog (no step completed and no open human gate for `stall_s`, default 30 min) fails the run with a named reason; absolute `execution_timeout` of 7 days as the backstop | T226 |
| O5  | **Temporal readiness** | ops (compose/script)               | **DECIDED**: the namespace job retries `operator namespace create`/`describe` on "not healthy yet" until `TEMPORAL_SETUP_TIMEOUT`; the healthcheck stays a port check                                  | T228 |
| O6  | **Receiver placement** | plan                               | **DECIDED**: T229 stays in BE-2, outside the stage exit's `After`                                                                                                                                      | T229 |

### The numbers each decision binds

- **O1 (T223).** `STORE_RETRY` uses initial 1 s, backoff coefficient 2, maximum interval 10 s.
  With those bounds the intervals are 1, 2, 4, 8, 10, 10, … s (16 s and 32 s are capped at 10 s),
  so the cumulative backoff before an attempt is 1, 3, 7, 15, 25, 35, … s. The budget of
  "at least 30 s of cumulative backoff before the last attempt" is met first at seven attempts
  (35 s ≥ 30 s; six attempts give 25 s). `maximum_attempts` is **derived** from the budget by
  computation — T223's unit test computes it for every store-touching activity and no store
  touching call site builds its own `RetryPolicy`.
- **O2 (T224).** Every step activity whose `start_to_close` exceeds 2 minutes carries
  `heartbeat_timeout=30s` and heartbeats from its loop, so a lost completion report is retried
  within 30 s instead of the 600 s `start_to_close` D2 measured. Step activities at or under
  2 minutes keep their existing timeouts. Model-request activities are **out of scope until
  O2a is ruled** (below).
- **O3 (T225).** `export_run_artifacts` runs under O1's budget; when the budget is exhausted the
  run fails through the existing failure path. The set of outcome values does not change — a lost
  export must never again be reported as a `deployed` run (D3b: 44 of 45 steps lost their export
  under a `deployed` outcome).
- **O4 (T226).** The graph workflow runs a stall watchdog: when no step has completed and no
  human gate is open for `stall_s` (default 30 min), the run fails with a named reason; the
  watchdog is paused while a human gate is open (a run parked at a gate does not fail). The
  absolute `execution_timeout` is 7 days, the backstop. Both defaults live with the pipeline's
  limits; run-side changes stay inside `GraphRunInput`.
- **O5 (T228).** `deploy/temporal/setup.sh namespace` retries its first `operator namespace
create`/`describe` on "Frontend is not healthy yet" (and on a refused connection) once a second
  until `TEMPORAL_SETUP_TIMEOUT`, then fails with the last answer. The compose healthcheck stays
  a port check on purpose: under mutual TLS the server image has no tool that presents a client
  certificate, so no true readiness probe exists inside that container.
- **O6 (T229).** The `hooks_receiveWebhook` receiver stays in BE-2 with its cross-stage `After`
  edges (T403, T424, T425, T713); it is **not** added to the stage exit's `After`, so Checkpoint
  BE-2 does not wait on BE-4 or BE-7.

## O2a — open, back to the owner

**O2a (O2's reach to model-request activities) is OPEN.** D2's measured case is a model-request
activity (`agent__planner_agent__model_request`). `src/sdlc/agents/loader.py:583-592` refuses to
load a role whose model activity carries a `heartbeat_timeout` (FR-019, spec 003 — "strict
neutrality": a difference needs an explicit, recorded ruling). O2 as signed names "step
activities". Covering model activities takes a ruling that lifts that guard for them, recorded
in this file, and the ruling **states its effect on attempts and spend** (FR-014, spec 003
`spec.md:125`; the effect is named at `:89`).

Until such a ruling is recorded: T224 covers `ACT` and the stage activities only; T222's row
`r03` stays an xfail carrying exactly that reason; T230 records D2's model-request half as a
limit that remains, not a finding retired. (`r03` is non-strict since the orchestrator's ruling
of 2026-12-21: the demo's scripted model request takes milliseconds, so the row's kill hits its
flight only on some draws, and a strict marker fails the suite on a miss.)

## Signature

Signed (Owner): maksim 2026-12-18
