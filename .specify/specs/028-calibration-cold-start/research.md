# Research: Calibration cold start (Q1)

Measured on 2026-12-27 in a scratch copy of commit `0079adb2` plus a prototype of the rule. The repository was not changed. Consults: [advisor](consults/advisor.md), [skeptic](consults/skeptic.md).

## R1. The verdict must count only samples at or above the threshold

- **Decision**: judge a bucket on samples with confidence at or above the gate's threshold. Record all of them.
- **Rationale**: under C7 only automatic approvals were recorded, so every sample was already at or above the threshold in force. The wider rule breaks that silently. The skeptic found it; we measured it with the shipped `verdict_for`:

| Bucket | All samples | At or above 0.80 |
|---|---|---|
| 20 approved at 0.65, outcome 0.70 | `calibrated`, n=20 | `insufficient_data`, n=0 |
| 20 refused at 0.10 | `calibrated`, n=20 | `insufficient_data`, n=0 |
| 150 modest agreements and 50 confident failures | `calibrated`, 0.75 | `uncalibrated`, 0.00 |
| 20 confident agreements | `calibrated` | `calibrated` |
| 20 confident misses, then 59 or 60 agreements | `uncalibrated`, then `calibrated` | the same |

- **Limit**: at a threshold of 0.15 or lower, a refusal could still count as agreement. An operator who sets that has chosen to approve almost anything.
- **Rejected**: recording only samples at or above the threshold (see plan G1); a second verdict for the band beside the first (two numbers for one question); recording at most one refusal per run (with the band filter, refusals can only delay trust).

## R2. Replay needs a patch marker, and it can be simple

- **Decision**: take `workflow.patched("028-score-observed-gates")` only when there are samples to write. Without the marker, write nothing.
- **Evidence**: without a marker, 9 of the 18 graph histories fail with a nondeterminism error. With it, all 18 replay.
- **Rationale**: the advisor proposed keeping the old rule as a fallback. That is unnecessary: the old rule could write only after an automatic approval, and the deadlock made those impossible. No history in the replay corpus contains the command.
- **Limit**: an install whose ledger was filled by hand, with a run in flight during the upgrade, could break this. None is known.
- **Rejected**: writing inside `export_run_artifacts` to avoid a new command. It joins two unrelated side effects.

## R3. What changes in recorded fixtures

- **Goldens**: with the activity registered, nine scenarios each gain exactly one `activity:record_calibration_samples`; trace and close are the same. They are `greenfield_happy`, `brownfield_happy`, `arch_revise_final`, `plan_revise_approve`, `waves`, `budget_arch_reject`, `max_gate_rounds_1`, `architect_research_tool` and `clarify_fanout`. The other nine do not change.
- **Decision**: re-capture only those nine, with the capture tool. Before that, copy the histories of `greenfield_happy` and `plan_revise_approve` as frozen anchors with their own replay test, because re-capturing replaces the evidence that the marker works. They live in `tests/replay/fixtures/pre028/`, outside the folder that `test_pools_replay.py` scans, and `tests/replay/AGENTS.md` rule 1 gains an exception for byte-identical copies.
- **Wire fixture**: `test_wire_neutrality.py` turns red. It needs the owner's ruling (plan G2).
- **Fakes**: add a ledger fake to `GIT_FAKES`, not `BOARD_FAKES`. Without it retro swallows the "not registered" error, so tests stay green while testing nothing.

**Other tests that failed on the prototype.** All of them pass on the unmodified tree.

| Test | Cause |
|---|---|
| `test_graph_view_query.py`, `test_pools_light.py` | compare with a golden; fixed by the fake and the re-capture |
| `test_calibration_labels.py` (2) | state the old rule; replaced under FR-014 |
| `test_retro_calibration_samples.py` (1) | calls retro outside a workflow; the marker needs the `in_workflow()` guard used in `src/sdlc/stages/plan/models.py` |
| `test_cutover_wiring.py`, `test_queue_map.py` | caused by the scratch copy, which has no `interfaces/` folder and is not a git checkout |

`tests/integration/test_feature_residual.py` also failed only because the scratch copy lacks root files.

The sweep covered replay, durability, graph workflow, research, retro, deploy, calibration, and the end-to-end, gate, budget, board, pool, merge, maintenance and tidy-up tests. It did not cover the `docker` tests, so those run at close-out.

## R4. One attempt prevents duplicates

- **Decision**: one attempt for the ledger write.
- **Rationale**: a retry after a lost reply can store a batch twice and reach the floor early. Recording is already best-effort, and a lost batch only delays trust.
- **Rejected**: the advisor's transaction with a lock and a `(run_id, recorded_at)` check. It is correct, but it adds locking on two backends to save a sample we can afford to lose. Skipping when the `run_id` exists is unsafe, because `sdlc start` derives the id from the title and a second run would record nothing.

## R5. Authors

- **Decision**: `plan_check` passes on the author, and a decision without one gives no sample.
- **Rationale**: all authorless decisions share the `_unknown` bucket, which would let one model earn trust for another. The gate is the only reader of the field, and no command changes.
- **Consequence**: graphs seeded with a ready plan never calibrate, because the plan has no known author.

## R6. Who counts as a person

- **Decision**: any decider except `policy`, `timeout` and the `?` placeholder for a missing value.
- **Rationale**: it matches the benchmark's definition (`src/sdlc/benchmarks/operator_time.py`) and fails safe on damaged records.

## Correction to the spec's evidence

The figures were re-derived by the skeptic and hold. Two facts were missing: all 14 R027 labels are proxies, not judge scores, and two of the nine agreeing pairs sit within 0.0011 of the 0.15 tolerance.

## Checked after review

The author recorded on a gate is the model that answered, including under a per-run override: `resolve_role_model` and `forwarded_model` read the same `cfg.roles` entry (`src/sdlc/agents/roles.py`, `src/sdlc/agents/model_ids.py`).
