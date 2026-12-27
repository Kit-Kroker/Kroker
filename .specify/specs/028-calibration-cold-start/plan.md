# Implementation Plan: Calibration cold start (Q1)

**Branch**: `028-calibration-cold-start` | **Date**: 2026-12-27 | **Spec**: [spec.md](spec.md) (gate 1 approved 2026-12-27)

**Status**: Reviewer approved ([checklist](checklists/plan.md)), findings folded in; waiting for gate 2

## Summary

Retro will score every architecture and plan gate decision whose outcome can be observed, whether a person or the policy made it. A person's refusal scores 0.0. The gate then judges a bucket only on samples at or above its own confidence threshold, which is the population C7 judged. Everything else about automatic approval stays the same.

Decisions and evidence: [research.md](research.md). Exact rules: [data-model.md](data-model.md). How to check it: [quickstart.md](quickstart.md).

## Decisions for gate 2

The approved spec is not edited yet. If gate 2 accepts these, task T001 applies them to `spec.md`.

| # | Decision | Why the owner must rule |
|---|---|---|
| **G1** | A bucket's verdict counts only samples with confidence at or above the gate's threshold. All samples are still recorded. `sdlc calibration` gains `--threshold` and a `recorded` column, so the table keeps showing what the gate would do. | Gate 1 approved the wider sample set on an incomplete argument. Without this, 20 modest plans at 0.65 would authorise a 0.90 plan, and 20 refusals at 0.10 would count as 20 agreements. Both were measured. This makes approval stricter than the approved text. One limit remains: at a threshold of 0.15 or lower, a refusal still counts as agreement |
| **G2** | The frozen wire fixture `tests/durability/fixtures/wire_no_override.json` is regenerated once. | Its own rule is stop and escalate. The new ledger command changes it. The precedent is ruling R-A in commit `c8b25afc` |
| **G3** | SC-005 reads: histories recorded before this change replay without error. Nine histories are re-captured and their golden traces gain one command each (stop-guards SG-2 and SG-3). Two of the old histories are kept as frozen anchors. | SC-005 says the corpus "passes unchanged", which is impossible for traces of new runs once HARD gates are scored. The replay rules allow a re-capture only as a deliberate, reviewed decision |
| **G4** | SC-002 reads: with the plan author restored, the R027 runs yield 14 recorded samples. At the 0.80 threshold, 4 plan samples and 0 architecture samples count, and both buckets read `insufficient_data`. | The recorded summaries lack the plan author, and G1 changes which samples count |
| **G5** | T302's file list grows by the files under "Source code" below. | The approved exception covered `postplan.py` only |
| **G6** | A decision with no author model gives no sample. FR-014 also covers the test that asserts the opposite, `test_a_pre_c7_gate_row_buckets_as_unknown_and_still_samples`. | It follows from FR-009, but it reverses a tested C7 behaviour the spec does not name |

**If G1 is refused**, the alternative is to record only samples at or above the threshold. It needs fewer files, but it discards the low-confidence evidence. It also misjudges a project that gathers evidence at one threshold and switches to SOFT at a lower one.

## Technical Context

**Language/Version**: Python 3.13 or later

**Primary Dependencies**: Temporal Python SDK, Pydantic. No new dependency

**Storage**: `gate_calibration` on both existing backends (SQLite, Postgres). No schema change

**Testing**: pytest, with the `temporal` marker for live and replay tests and `docker` for the Postgres backend

**Target Platform**: the existing workers

**Project Type**: engine library with a CLI

**Performance Goals**: none. At most one extra light-queue activity per run

**Constraints**: replay-safe for runs in flight; retro never changes a run's outcome; `labels.py`, `verdict.py`, `decision.py` and `models.py` stay pure

**Scale/Scope**: nine source files, their tests, nine golden traces and one wire fixture

## Constitution Check

| Principle | Result | Note |
|---|---|---|
| I. Contract First | Pass | No HTTP, MCP or frozen data contract changes. `queues.md` line anchors are maintenance |
| II. Plane Boundary | Pass | Data plane only |
| III. Agents Never Judge | Pass | Labels come from measured outcomes or a person's refusal. The agent supplies only its confidence |
| IV. Deterministic Engine | Pass | The new command is behind a patch marker. No I/O in workflow code |
| V. Every Action Has a Principal | Pass | No new write path. A refusal's outcome is a person's judgement; the row holds no principal (FR-013) and is traced through `run_id` to the gate record |
| VI. Safety Never Paid | Pass | Core only |
| VII. Measured Before Trusted | Pass | Tests first. The risks were measured in a prototype. Closes with `verification.md` |
| VIII. Repository Hygiene | Pass | Clauses and `AGENTS.md` change in the same diff. No touched file nears 1000 lines |

Checked before research and again after design. There are no violations, so Complexity Tracking is omitted.

## Design

1. **Scoring rule** (`labels.py`). It replaces the SOFT-and-policy filter with the ordered rule in [data-model.md](data-model.md). The check that the gate has a label comes before the refusal branch, so merge, task, budget and deploy gates can never be sampled.
2. **Verdict on the actionable band** (`store.py`, `activities.py`, `role_host.py`, `merge/step.py`). The lookup carries the gate's threshold. The ledger returns the newest 200 samples at or above it. A lookup without a threshold answers `insufficient_data`.
3. **Replay guard** (`retro/step.py`). Retro takes `workflow.patched("028-score-observed-gates")` only when it has samples to write. Without the marker it writes nothing, which is what every earlier run did.
4. **No duplicate samples** (`retro/step.py`). The ledger write gets one attempt instead of three. A failed write loses that run's samples, which can only delay trust.
5. **Plan author** (`postplan.py`). `plan_check` passes on the author of the plan it received. A decision with no author gives no sample.
6. **Operator table** (`models.py`, `store.py`, `cli.py`). `sdlc calibration` takes `--threshold` (default 0.80), shows the verdict and `n` at that threshold, and adds a `recorded` column with the bucket's total.

## Project Structure

### Documentation

```text
.specify/specs/028-calibration-cold-start/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md
├── consults/     # briefs and answers from advisor and skeptic
├── checklists/   # requirements, then the reviewer's plan and tasks checklists
└── tasks.md      # from /speckit-tasks
```

There is no `contracts/` folder: the feature exposes no new external interface.

### Source code

```text
src/sdlc/calibration/{labels,store}.py          # in T302's list
src/sdlc/stages/retro/step.py                   # in T302's list
src/sdlc/workflows/graph_nodes/postplan.py      # approved at gate 1
src/sdlc/calibration/{activities,models,cli}.py # added (G5)
src/sdlc/workflows/role_host.py                 # added (G5): passes the threshold
src/sdlc/stages/merge/step.py                   # added (G5): passes the threshold
src/sdlc/cli.py                                 # added (G5): usage text only

tests/calibration/test_cold_start.py            # new, named by T302
tests/calibration/, tests/graph_workflow/test_postplan_handlers.py
tests/fakes/fake_activities.py                  # a ledger fake in GIT_FAKES
tests/replay/{golden,histories}/, tests/replay/fixtures/pre028/, tests/replay/test_pre028_replay.py
tests/durability/fixtures/wire_no_override.json # G2

src/sdlc/stages/retro/retro.md, src/sdlc/calibration/AGENTS.md
ARCHITECTURE.md, docs/data-model/queues.md, tests/replay/AGENTS.md
```

`decision.py` and `verdict.py` are in T302's list but do not change.

**Structure Decision**: the rule stays in `src/sdlc/calibration/`, retro stays its only writer, and no new module is added.

## Traceability

| Requirement | Design | Proved by |
|---|---|---|
| FR-001, 002, 004, 005 | 1 | rule table tests; SC-001 cold-start test |
| FR-003 | 1 | refusal tests, including a send-back followed by an approval |
| FR-006, 007 | 2 | existing decision and constant tests unchanged; band tests |
| FR-008 | 1 | existing source tests |
| FR-009 | 5 | `plan_check` author test; no-author test |
| FR-010 | 1 | refused merge, task, budget and deploy gates with a made-up confidence give no sample |
| FR-011 | 3, 4 | existing ledger-failure test |
| FR-012 | 3 | pre-028 histories replay |
| FR-013 | 2 | no change to `schema.py` or `data.sql` |
| FR-014 | all | documents and both replaced tests in the same diff |
| SC-001, 003, 004 | 1, 2 | `test_cold_start.py` |
| SC-002 | 1, 2 | the R027 pairs as a test table (G4) |
| SC-005 | 3 | the replay suite (G3) |

## Risks accepted

- **Weak labels.** Two of the seven R027 runs failed an absolute merge check, yet their proxy labels were between 0.70 and 1.00. Ruling OQ1 accepts proxies. This feature makes more depend on them.
- **Old evidence.** A bucket has no expiry and does not notice a prompt change. A project can switch to SOFT on evidence from an older prompt. The table shows the date of the last sample.
- **Missing failures.** A run that crashes or is cancelled never reaches retro, so its refusals are not scored.
- **Resets.** Resetting a run to before retro can count its decisions twice.
- **Labels in the benchmark bucket.** Benchmark runs without a judge score file proxy labels under `benchmark`. This is existing behaviour; it deserves its own card.
