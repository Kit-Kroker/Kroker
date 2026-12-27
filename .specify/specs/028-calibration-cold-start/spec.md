# Feature Specification: Calibration cold start (Q1)

**Feature Branch**: `028-calibration-cold-start`

**Created**: 2026-12-27

**Status**: Approved. Gate 1 approved 2026-12-27; gate 2 rulings G1 to G6 applied 2026-12-27 (see "Gate 2"). Building as T302

**Input**: Task T301 of `.specify/specs/027-p7-console/tasks-be.md`: choose between a seed path, a burn-in rule and the documented status quo for the calibration cold start. Source card: `.workspace/tasks/2026-11-21-calibration-cold-start-deadlock.md`.

## The problem

A SOFT gate approves on its own only when the author model's past confidence at that gate has proved accurate: at least 20 scored decisions, 75% of them within 0.15 of what then happened. Today only automatic approvals are scored. An empty ledger therefore allows no automatic approval, and without one the ledger stays empty.

The same loop causes a second deadlock that the card does not name. A bucket that turns `uncalibrated` stops approving, so it stops collecting samples and can never recover. This contradicts C7 ruling OQ5, which says a prompt or model change must be able to earn trust back.

P7 depends on the fix: the "Asks if unsure" policy (FR-FAC-012) and the "Asks if ‹n›% sure" tile (FR-WRK-014) are conditional on Q1.

## Evidence

Measured on 2026-12-27 from the seven scored runs of round R027, read-only, using the shipped label and agreement functions with the default cap of two fix attempts.

| Finding                                                       | Evidence                                                                                                                                                                                                                                    |
| ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Person-approved gates already carry everything a sample needs | All 14 architecture and plan gates have a confidence and a measurable outcome. Today's rule takes 0 samples from them                                                                                                                       |
| Seven runs are too few to judge                               | 7 samples per gate, against a floor of 20                                                                                                                                                                                                   |
| The early signal is close to the bar, but under it            | Agreement is 0.71 for architecture (5 of 7) and 0.57 for plan (4 of 7), against 0.75                                                                                                                                                        |
| The misses are underconfidence                                | In all 5 misses the outcome was better than the confidence claimed                                                                                                                                                                          |
| The default threshold of 0.80 excludes this architect         | Architecture confidence ranged from 0.62 to 0.75. Four of 7 plan confidences reached 0.80                                                                                                                                                   |
| Plan gates lose their author model                            | All 7 plan gates recorded no model. `plan_check` sits between the planner and the gate and does not pass the author on (`src/sdlc/workflows/graph_nodes/postplan.py`), so every model shares one `_unknown` plan bucket, against ruling OQ4 |

Limits of this evidence: it covers one case and one model in benchmark mode, and a script answered every gate. It shows how confidence compares with outcome. It says nothing about how people review.

## Decision (proposed)

**Score every gate decision whose outcome can be observed, whoever made it.** The conditions for an automatic approval do not change.

When a person approves an artifact, the run continues with that artifact, and its plan drift or fix attempts are measured exactly as they would be after an automatic approval. The ledger asks whether the stated confidence matched the outcome. Who approved does not change the answer. A cold gate keeps asking, and each answer brings it closer to trust.

This is a fourth option, not one of the card's three.

### Alternatives rejected

| Option                                                                                     | Why rejected                                                                                                                                                                                                                                                                                                                              |
| ------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **(a) Seed path**: hand-labelled or imported samples                                       | Each gate and model pair needs 20 labels, and again after every model change. A hand score is a different measurement from drift or fix attempts, and ruling OQ6 forbids pooling different measurements. Someone would be writing trust into the ledger instead of measuring it. A seeded bucket that turns `uncalibrated` is still stuck |
| **(b) Burn-in rule**: cold buckets approve on confidence and the deterministic check       | It restores the defect C7 removed. Architecture has no deterministic check, so confidence alone would skip the person. Merge is never sampled, so its burn-in would never end. On R027 it would have started no architecture samples at all, because no confidence reached 0.80. It does not help a bucket that is already `uncalibrated` |
| **(c) Documented status quo**: accept that SOFT behaves as HARD and retire the SC-6 target | It is safe, and it remains the behaviour until a bucket earns trust. As the final answer it makes P7's "Asks if unsure" untrue forever and leaves T302 nothing to build                                                                                                                                                                   |

### The earlier position this reverses

C7 left out person-decided gates because they have "no 'would the human have caught it' counterfactual" (`tests/calibration/test_calibration_labels.py`). That matters when measuring how good reviewers are. The ledger measures confidence against outcome, which needs no counterfactual.

One real bias remains: people stop bad artifacts, so scoring only approvals would make a model look better than it is. FR-003 covers this.

## User Scenarios & Testing _(mandatory)_

### User Story 1 - A cold SOFT gate earns its first automatic approval (Priority: P1)

An operator sets the plan gate to SOFT on a new install. The gate asks each time. Once enough answered plans have turned out as confidently as claimed, the gate approves the next confident plan itself.

**Why this priority**: this is the deadlock.

**Independent Test**: start from an empty ledger, complete runs whose gates a person approves, and observe the next gate.

**Acceptance Scenarios**:

1. **Given** an empty ledger and a SOFT plan gate, **When** a confident plan arrives, **Then** the gate asks a person.
2. **Given** 19 agreeing samples for that gate and model, **When** a confident plan arrives, **Then** the gate still asks.
3. **Given** 20 agreeing samples, all from person-approved gates, **When** a plan arrives at or above the threshold and passes its deterministic check, **Then** the gate approves it and records the evidence it used.
4. **Given** the same 20 samples, **When** the plan is below the threshold or fails its check, **Then** the gate asks.

---

### User Story 2 - Unearned trust still asks (Priority: P1)

An operator can rely on SOFT never skipping a person because of missing, poor or borrowed evidence.

**Why this priority**: this is a trust-layer change. Unblocking the gate must not weaken it.

**Independent Test**: fill buckets with disagreeing, refused or foreign samples and confirm each gate asks.

**Acceptance Scenarios**:

1. **Given** 20 samples of which fewer than 75% agree, **When** a confident artifact arrives, **Then** the gate asks.
2. **Given** a person sends back or rejects an artifact with confidence 0.90, **When** the run closes, **Then** the ledger holds a sample with outcome 0.0 for it.
3. **Given** model A has earned trust at the plan gate, **When** model B writes the plan, **Then** the gate asks.
4. **Given** any number of approved merge gates, **When** a confident merge verdict arrives, **Then** the merge gate asks.
5. **Given** the ledger cannot be read, **When** a SOFT gate opens, **Then** it asks and the run continues.

---

### User Story 3 - Lost trust can be earned back (Priority: P2)

After a bad stretch the gate asks again. Once a better prompt produces accurate confidence, the gate resumes approving without anyone editing the ledger.

**Why this priority**: it is the second deadlock, fixed by the same rule.

**Independent Test**: fill a bucket with disagreeing samples, then add agreeing person-approved ones.

**Acceptance Scenarios**:

1. **Given** a bucket with 20 disagreeing samples, **When** 59 agreeing samples follow, **Then** the gate still asks.
2. **Given** the same bucket, **When** the 60th agreeing sample arrives (60 of 80, or 75%), **Then** the next confident artifact is approved automatically.

---

### User Story 4 - A HARD gate gathers evidence before the switch to SOFT (Priority: P3)

A cautious operator keeps gates HARD, checks the calibration table, and switches to SOFT once the evidence is there. The PRD's risk table already advises this order.

**Why this priority**: it is useful, but the deadlock is fixed without it (Question 3).

**Independent Test**: complete runs with HARD gates, then read the calibration table.

**Acceptance Scenarios**:

1. **Given** a HARD plan gate, **When** a person approves a plan that has a confidence and the run completes its tasks, **Then** one sample is recorded.
2. **Given** a HARD gate with a calibrated bucket, **When** a confident plan arrives, **Then** the gate still asks.

### Edge Cases

- **An approved artifact whose run stops before any task runs**: no outcome exists, so no sample is recorded.
- **Several rounds at one gate**: each round with a confidence is a separate decision. A plan sent back and then approved gives two samples.
- **The last round after revisions run out**: it carries no confidence today, so it gives no sample.
- **A gate that times out**: nobody judged the artifact, so there is no sample, whichever way the timeout resolves.
- **An OFF gate**: no sample, as today.
- **A reviewer's name recorded in place of "human"**: it still counts as a person's decision.
- **A scripted attendant that approves everything**: its approvals are scored by outcome, so they cannot create trust by themselves. It produces no refusals, however, so the bias in FR-003 is not corrected.
- **A retried ledger write**: it can store a sample twice, as it can today. The plan must assess this, because duplicates could reach the floor early.

## Requirements _(mandatory)_

### Functional Requirements

- **FR-001**: The system MUST record a sample for every SOFT gate decision that has a confidence and an observable outcome, whether a person or the policy approved it.
- **FR-002**: An approved gate MUST get the same outcome label whoever approved it, using the C7 definitions unchanged (ruling OQ9 parts 1 and 2, with the judge score preferred in benchmark runs).
- **FR-003**: When a person rejects an artifact or sends it back, the system MUST record a sample with outcome 0.0 if the gate has an outcome label defined and the artifact had a confidence. _(Question 2)_
- **FR-004**: FR-001 to FR-003 MUST also apply to HARD gates. A HARD gate MUST still always ask. _(Question 3)_
- **FR-005**: Timeouts, OFF gates, decisions without a confidence and approvals without an observable outcome MUST NOT produce samples. A missing outcome MUST never be recorded as a good one.
- **FR-006**: The conditions for automatic approval MUST NOT change: SOFT policy, confidence at or above the threshold, a `calibrated` bucket and a passing deterministic check. A cold bucket MUST NOT approve. A bucket's verdict MUST count only the samples whose confidence is at or above the gate's own threshold; every sample is still recorded (ruling G1). The filter applies before the window of 200. One limit remains: at a threshold of 0.15 or lower a refusal still counts as agreement. The operator table MUST show this: `sdlc calibration` takes `--threshold` (default 0.80, the default of `GateConfig.threshold`), shows the verdict and `n` at that threshold, and adds a `recorded` column with every sample of the bucket.
- **FR-007**: The floor (20), window (200), agreement bar (0.75) and tolerance (0.15) MUST NOT change in this feature. _(Question 5)_
- **FR-008**: Benchmark and production samples MUST stay in separate buckets.
- **FR-009**: Samples MUST be attributed to the model that wrote the artifact, at the plan gate as well as the architecture gate. A decision with no author model MUST give no sample (ruling G6). _(Question 4)_
- **FR-010**: The merge gate MUST keep asking under SOFT because it has no outcome label. No rule may name the gate.
- **FR-011**: Recording MUST stay best-effort: a ledger failure never changes a run's outcome.
- **FR-012**: Runs already in progress, and the recorded replay corpus, MUST replay without error after the change.
- **FR-013**: The ledger's stored shape MUST NOT change, because its table is part of the frozen data model.
- **FR-014**: The documents and tests that state the old rule MUST change in the same diff: retro clause RETRO-1.6, `src/sdlc/calibration/AGENTS.md`, and the two tests that assert the old rule: `test_a_human_decided_gate_is_not_a_sample` and `test_a_pre_c7_gate_row_buckets_as_unknown_and_still_samples` in `tests/calibration/test_calibration_labels.py` (ruling G6).

### Key Entities

- **Sample**: one gate decision, with the author's confidence and the outcome that followed (0 to 1).
- **Bucket**: the samples of one gate, one author model and one label source. Trust is earned per bucket.
- **Verdict**: a bucket's standing: `insufficient_data`, `uncalibrated` or `calibrated`. Only `calibrated` permits an automatic approval.

## Success Criteria _(mandatory)_

- **SC-001**: From an empty ledger, a gate makes its first automatic approval after 20 agreeing person-approved decisions, and never after 19.
- **SC-002**: Applied to the seven R027 runs, with the plan author restored, the rule yields 14 recorded samples where today's rule yields 0. At the 0.80 threshold 4 plan samples and 0 architecture samples count, and both buckets read `insufficient_data`. No gate approves automatically (ruling G4).
- **SC-003**: No automatic approval happens in any scenario with a cold, disagreeing, foreign-model, merge or unreadable bucket.
- **SC-004**: An `uncalibrated` bucket returns to `calibrated` through new decisions alone.
- **SC-005**: Histories recorded before this change replay without error. Nine histories are re-captured and their golden traces gain one `activity:record_calibration_samples` command each and nothing else (ruling G3). Two of the old histories are kept byte for byte as frozen anchors under `tests/replay/fixtures/pre028/`.

SC-6's target of under 5% is **not** an exit criterion here. This feature makes trust possible to earn; whether a model earns it is a measurement for later.

## Assumptions

- Plan drift and fix attempts remain accepted stand-ins for outcome (ruling OQ1).
- Each run usually gives one sample per gate, so a bucket needs about 20 completed runs with the same model. Changing the model starts a new bucket.
- Reaching `calibrated` is not enough if a model's confidence stays under the gate's threshold. R027's architect would still have been asked about every time at 0.80. The threshold is already configurable per gate.

## Out of scope

- Changing the agreement constants or the statistic.
- An outcome signal for the merge gate (ruling OQ2 keeps it a separate item).
- Filling the ledger from past run exports.
- Changing how SC-6 is defined or reported, including the card `2026-11-19-calibration-ledger-misses-benchmark-summaries`.
- The console's gate tiles, which belong to the P7 tracks.

## Open questions for gate 1

| #   | Question                                                                                                                                             | Recommendation                                                                                                                                                                                                                                                                                                              | If answered otherwise                                                                                    |
| --- | ---------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| 1   | Is the proposed rule accepted in place of the card's three options?                                                                                  | Yes                                                                                                                                                                                                                                                                                                                         | Option (c) is the safest fallback, but T302 and the two conditional P7 requirements would need rewriting |
| 2   | Should a person's rejection or send-back count as outcome 0.0? It is a person's judgement stored beside measured outcomes, which strains ruling OQ6. | Yes. Leaving refusals out makes models look better than they are, and including them can only delay trust when confidence was high: a verdict counts only samples at or above the gate's threshold, so a refusal stated below it is recorded and never counted (ruling G1). At a threshold of 0.15 or lower it still counts | Drop FR-003 and accept the bias in writing                                                               |
| 3   | Should HARD gates also gather evidence?                                                                                                              | Yes. HARD is the default, and evidence is then visible before the switch. A project with a calibrated bucket would see automatic approvals as soon as it switches                                                                                                                                                           | Drop FR-004 and User Story 4                                                                             |
| 4   | May T302 also fix the missing author on plan gates? The file is outside T302's list.                                                                 | Yes. Otherwise one model's record at the plan gate authorises another's                                                                                                                                                                                                                                                     | Drop FR-009 for the plan gate and record the breach of ruling OQ4                                        |
| 5   | Do the agreement constants stay as they are for now? Agreement counts underconfidence as a miss, and R027 fell short for that reason alone.          | Yes. Seven runs from one case are too few to retune on. Revisit when a bucket first reaches 20 samples, as ruling OQ9 part 3 requires                                                                                                                                                                                       | Retuning needs its own evidence and widens this spec                                                     |

## Gate 1

Gate 1 approved: 2026-12-27 — the owner approved all five questions as recommended: the fourth option (score every observable gate decision, including person-made ones) replaces the card's three; a person's rejection or send-back counts as outcome 0.0; HARD gates gather evidence while always asking; T302 may also fix the missing plan-gate author; the agreement constants stay unchanged until a bucket first reaches 20 samples (ruling OQ9 part 3).

## Gate 2

Gate 2 cleared: 2026-12-27 — the owner accepted G1 to G6 of the plan as recommended. The approved spec was edited to match, in task T001:

| #   | Ruling                                                                                                                                 | Applied to         |
| --- | -------------------------------------------------------------------------------------------------------------------------------------- | ------------------ |
| G1  | A verdict counts only samples at or above the gate's threshold. All samples are recorded. The table gains `--threshold` and `recorded` | FR-006, Question 2 |
| G2  | The wire fixture `tests/durability/fixtures/wire_no_override.json` is regenerated once                                                 | plan; T016         |
| G3  | Nine histories are re-captured; two old ones are frozen anchors                                                                        | SC-005             |
| G4  | 14 recorded samples; 4 plan and 0 architecture count at 0.80; both buckets `insufficient_data`                                         | SC-002             |
| G5  | T302's file list grows by the added source files                                                                                       | `tasks-be.md`      |
| G6  | A decision with no author model gives no sample; the second test is replaced too                                                       | FR-009, FR-014     |
