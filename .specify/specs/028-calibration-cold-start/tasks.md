---

description: "Tasks for 028: calibration cold start (T302 of the BE-3 stage)"
---

# Tasks: Calibration cold start (Q1)

**Input**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [quickstart.md](quickstart.md)

**Prerequisites**: gate 2 has ruled on G1 to G6 in the plan. If any is refused, stop and return to the plan.

**Tests**: required. In each pair the test task comes first and must be seen failing for the stated reason before the code task starts.

## Format and rules

`[ID] [P?] [BE] [Story] Description`. IDs are local to this feature; the whole file is T302 of `.specify/specs/027-p7-console/tasks-be.md`.

- **[P]**: its files are disjoint from those of other open tasks and its `After` tasks are done.
- **Crew only.** No harness. Nobody commits: the orchestrator integrates, one phase at a time.
- **Order matters.** Phase 2 lands before Phase 3. Widening the sample set without the threshold filter lets low-confidence samples authorise confident artifacts (research R1).
- **Test sessions.** Pytest wipes its temp folder at start. Give every session that runs beside another its own `--basetemp`.
- **Every task** keeps `ruff check .`, `mypy src`, `lint-imports` and `python scripts/check_contracts.py` green.

## Phase 1: Setup

- [X] T001 [BE] Apply the gate 2 rulings G1 to G6 to `.specify/specs/028-calibration-cold-start/spec.md`: FR-006 (samples at or above the threshold; the 0.15 limit; the operator table), FR-009 (no author, no sample), FR-014 (both replaced tests), SC-002, SC-005, and the rationale of Question 2. Update its `Status` line and leave the Gate 1 section as it is. Extend T302's `Files` line in `.specify/specs/027-p7-console/tasks-be.md` with the added files (G5).
  - Verify: `grep -q -- '--threshold' .specify/specs/028-calibration-cold-start/spec.md && grep -q 're-captured' .specify/specs/028-calibration-cold-start/spec.md && grep -q 'role_host.py.*test_cold_start.py' .specify/specs/027-p7-console/tasks-be.md`
- [X] T002 [P] [BE] Freeze the replay anchors before any source change. Copy `greenfield_happy.json` and `plan_revise_approve.json` byte for byte from `tests/replay/histories/` to `tests/replay/fixtures/pre028/`. Add `tests/replay/test_pre028_replay.py`, which replays both through the shared replayer in `tests/replay/harness.py`. Add the exception to rule 1 in `tests/replay/AGENTS.md`.
  - Verify: `cmp` finds no difference for either file, and `pytest tests/replay/test_pre028_replay.py -m "temporal or not temporal" -q` is green. T009 shows that the test can fail.
- [X] T003 [P] [BE] Add a `record_calibration_samples` fake that keeps the batches it receives, with a reset, to `tests/fakes/fake_activities.py`. Put it in `GIT_FAKES`, not in `BOARD_FAKES`. Register it in any live `GraphWorkflow` test that does not use `GIT_FAKES` and reaches retro. A missing registration does not fail a test, because retro swallows the error.
  - Find candidates: `grep -rl GraphWorkflow tests --include=*.py | xargs grep -l 'Worker(' | xargs grep -L GIT_FAKES`. T018 checks the test logs for any that were missed.
  - Verify: `pytest tests/test_e2e_greenfield.py tests/test_board_workflow.py -m "temporal or not temporal" -q`

## Phase 2: Foundational - judge only at or above the threshold (G1)

Blocks every story.

- [X] T004 [BE] Write tests in `tests/calibration/test_calibration_ledger.py`, `tests/calibration/test_gate_requires_calibration.py`, `tests/calibration/test_cli.py` and, for both backends, `tests/platform/test_ledger_backends.py`. Must fail now:
  - the five buckets of research R1, at threshold 0.80;
  - the filter applies before the 200-sample window: 200 newer low-confidence samples do not push out older confident ones (on both backends);
  - a sample exactly at the threshold counts and one just below does not (on both backends);
  - a lookup without a threshold answers `insufficient_data`, even over a calibrated bucket;
  - the host lookup and the merge lookup pass the gate's configured threshold;
  - the table shows `n` and the verdict at `--threshold` (default 0.80), plus `recorded`. Called without a threshold, `summary()` uses the default of `GateConfig.threshold` (0.80), and so does the CLI flag; neither repeats the number. Keep test h07 valid under that rule.
  - See red: `pytest tests/calibration -q` and `pytest tests/platform/test_ledger_backends.py -m "docker or not docker" -q`
  - After: T001
- [X] T005 [BE] Make T004 pass:
  - `src/sdlc/calibration/store.py`: `recent` and `summary` filter by minimum confidence on both backends;
  - `src/sdlc/calibration/activities.py`: `VerdictInput.min_confidence`, `None` when absent;
  - `src/sdlc/workflows/role_host.py` and `src/sdlc/stages/merge/step.py`: pass the threshold;
  - `src/sdlc/calibration/{models,cli}.py` and the usage text in `src/sdlc/cli.py`: the operator table;
  - `docs/data-model/queues.md`: re-anchor the two calibration activities if their lines moved.
  - After: T004
  - Verify: `pytest tests/calibration tests/test_soft_gate_auto_approval.py tests/contracts/test_queue_map.py -q` and `pytest tests/platform/test_ledger_backends.py -m "docker or not docker" -q`

## Phase 3: User Story 1 - a cold SOFT gate earns its first automatic approval (P1)

**Goal**: person-approved gates count as evidence, and runs in flight still replay.

**Independent test**: from an empty ledger, sample 19 still asks and sample 20 approves.

- [X] T006 [US1] [BE] Write tests. Must fail now, except where marked as a guard:
  - `tests/calibration/test_cold_start.py`: run summaries with person-approved SOFT gates go through `calibration_samples_for`, a real ledger, the verdict lookup and `auto_decision_for`. Cover all four scenarios of User Story 1 (SC-001; the cases that ask are guards) and the 14 R027 pairs as a table with the plan author restored (SC-002);
  - `tests/calibration/test_calibration_labels.py`: rows 2 and 8 of the scoring table; rows 4 and 9 are guards. Replace `test_a_human_decided_gate_is_not_a_sample` and `test_a_pre_c7_gate_row_buckets_as_unknown_and_still_samples` with their opposites;
  - `tests/calibration/test_retro_calibration_samples.py`: the ledger write has one attempt; nothing is written inside a workflow when the marker is absent; the marker is not taken when there are no samples (guard).
  - See red: `pytest tests/calibration -q`
  - After: T003, T005
- [X] T007 [P] [US1] [BE] Write a failing test in `tests/graph_workflow/test_postplan_handlers.py`: `plan_check`'s `ok` result carries the author of the plan it received. Guard: none when the plan had none.
  - See red: `pytest tests/graph_workflow/test_postplan_handlers.py -q`
  - After: T001
- [X] T008 [US1] [BE] Make T007 pass in `src/sdlc/workflows/graph_nodes/postplan.py`.
  - After: T007
  - Verify: `pytest tests/graph_workflow/test_postplan_handlers.py tests/graph_workflow/test_plan_check_reorder_dispatch.py -m "temporal or not temporal" -q`
- [X] T009 [US1] [BE] Make T006 pass:
  - `src/sdlc/stages/retro/step.py` first: one attempt, and the marker `028-score-observed-gates` taken only when there are samples, with the `in_workflow()` guard of `src/sdlc/stages/plan/models.py`;
  - then `src/sdlc/calibration/labels.py`: rows 1, 2, 3, 4, 5, 6, 8 and 9 of the scoring table for SOFT gates. HARD gates wait for T014 and refusals for T011; until then both give no sample;
  - RETRO-1.6 in `src/sdlc/stages/retro/retro.md` and the sampling rules in `src/sdlc/calibration/AGENTS.md`, in the same change.
  - Then prove that the anchors work: remove the marker condition, add HARD to the accepted policies, see `tests/replay/test_pre028_replay.py` fail with a nondeterminism error, and restore both. Record the output for `verification.md`.
  - After: T002, T006, T008
  - Verify: `pytest tests/calibration tests/test_calibration_run.py -q`

**Checkpoint**: the deadlock is broken for approved SOFT gates. This is the smallest useful increment, but do not release it without Phase 4, which corrects its bias.

## Phase 4: User Story 2 - unearned trust still asks (P1)

**Goal**: refusals count, and no poor, foreign or missing evidence opens a gate.

**Independent test**: every bucket named in SC-003 asks.

- [X] T010 [US2] [BE] Write tests in `tests/calibration/test_calibration_labels.py` and `tests/calibration/test_cold_start.py`.
  - Must fail now: a person's rejection and send-back give 0.0; a send-back followed by an approval gives two samples; a refusal gives 0.0 even when a judge score exists; a refused architecture gives a sample although no task ran.
  - Must pass now and stay green: refused `merge`, `task:T-1`, `budget`, `deploy` and `clarify` gates with a made-up confidence of 0.90 or 0.10 give nothing; a timeout gives nothing; a disagreeing, foreign-model, merge or unreadable bucket asks.
  - See red: `pytest tests/calibration -q`
  - After: T009
- [X] T011 [US2] [BE] Make T010 pass with row 7 of the scoring table in `src/sdlc/calibration/labels.py`. The label check (row 3) stays before it. Extend RETRO-1.6 and `src/sdlc/calibration/AGENTS.md` with refusals.
  - After: T010
  - Verify: `pytest tests/calibration -q`

## Phase 5: User Story 3 - lost trust can be earned back (P2)

**Goal**: an `uncalibrated` bucket recovers through new decisions alone.

**Independent test**: 20 misses and 59 agreements still ask; the 60th approves.

- [X] T012 [US3] [BE] Add both scenarios to `tests/calibration/test_cold_start.py` (SC-004). They need no new code, so they pass at once. Show that they can fail by restoring the old policy-only filter for one run, and record the output for `verification.md`.
  - After: T011

## Phase 6: User Story 4 - a HARD gate gathers evidence (P3)

**Goal**: HARD gates are scored and still always ask.

**Independent test**: one person-approved HARD plan gives one sample, and a HARD gate with a calibrated bucket asks.

- [X] T013 [US4] [BE] Write tests in `tests/calibration/test_calibration_labels.py` and `tests/calibration/test_cold_start.py`. Must fail now: a HARD gate's approval and refusal are sampled. Must pass now: an OFF gate and a policy decision on a HARD gate are not; a HARD gate with a calibrated bucket asks.
  - See red: `pytest tests/calibration -q`
  - After: T011
- [X] T014 [US4] [BE] Make T013 pass by accepting HARD in row 1 in `src/sdlc/calibration/labels.py`. Extend RETRO-1.6 and `src/sdlc/calibration/AGENTS.md` with HARD gates.
  - After: T013
  - Verify: `pytest tests/calibration -q`. Red from here until T015 and T016: `tests/replay/test_graph_golden.py`, `tests/graph_workflow/test_graph_view_query.py`, `tests/test_pools_light.py` and `tests/durability/test_wire_neutrality.py`. The orchestrator integrates T014 to T016 together.

## Phase 7: Fixtures, documents and close-out

- [X] T015 [BE] Re-capture exactly the nine scenarios of research R3. This needs T003's fake. Never edit a fixture by hand.
  - Run: `SDLC_CAPTURE_HISTORIES=1 pytest tests/replay/test_capture_graph.py -m temporal -k "greenfield_happy or brownfield_happy or arch_revise_final or plan_revise_approve or waves or budget_arch_reject or max_gate_rounds_1 or architect_research_tool or clarify_fanout" --basetemp=/var/tmp/028-capture -q`. It must select nine tests.
  - Before integration, run `python scripts/check_golden_rebaseline.py`: it must exit 1 and name exactly those nine, each for `commands` only. Each golden gains one `activity:record_calibration_samples` and nothing else. Any other difference is a stop. Attach the diff for review.
  - After: T012, T014
  - Verify: `pytest tests/replay tests/graph_workflow/test_graph_view_query.py tests/test_pools_light.py -m "temporal or not temporal" -q`
- [X] T016 [BE] Regenerate `tests/durability/fixtures/wire_no_override.json` once, under ruling G2: `SDLSC_WIRE_REGEN=1 pytest tests/durability/test_wire_neutrality.py -m temporal -q`. The only difference allowed is one added `record_calibration_samples` activity. The model requests must be identical.
  - After: T014
  - Verify: `pytest tests/durability/test_wire_neutrality.py -m "temporal or not temporal" -q` without the variable set.
- [X] T017 [P] [BE] Update the other text that states the old rule (the clauses moved with their code in T009, T011 and T014): the docstrings in `src/sdlc/calibration/{labels,models,cli,store,verdict}.py`; the SOFT rule and the calibration sentence in `ARCHITECTURE.md` (sections 5 and memory).
  - After: T014
  - Verify: `python scripts/check_file_size.py`
- [X] T018 [BE] Run the close-out checks and write `.specify/specs/028-calibration-cold-start/verification.md`: the failing-first evidence, the two proofs from T009 and T012, the fixture diffs, and one row per success criterion. Run these groups at the same time, each with its own `--basetemp`:
  - T302's Verify line: `pytest tests/calibration tests/test_soft_gate_auto_approval.py tests/test_calibration_run.py -q` and `pytest tests/replay -m "temporal or not temporal" -q`;
  - the default tier: `pytest`, compared with the known failures on the base commit;
  - `pytest -m temporal`, split by folder. No log may say that `record_calibration_samples` is not registered;
  - `pytest tests/platform/test_ledger_backends.py -m "docker or not docker" -q`.
  - After: T015, T016, T017
- [ ] T019 [BE] For the orchestrator, after integration: tick T301 and T302 in `.specify/specs/027-p7-console/tasks-be.md`, tick Q1 in `docs/roadmap/console.md`, update SC-6 in `ROADMAP.md` (cause fixed, target not yet measured), close the source card, and file a card for proxy labels in the benchmark bucket. Also apply the G5 `Files` patch to T302 (`/var/tmp/028-impl-LcRr7J/t001-tasks-be.patch`, kept off this branch by the feature-branch hook) and correct the sentence in `ROADMAP.md` that says every SOFT gate behaves as HARD today (found by the scribe).
  - After: T018

## Dependencies

```text
T001 ─┬─ T004 ─ T005 ─┐
      └─ T007 ─ T008 ─┤
T003 ─────────────────┼─ T006 ─ T009 ─ T010 ─ T011 ─┬─ T012 ────────┐
T002 ─────────────────┘                             └─ T013 ─ T014 ─┼─ T015 ─┐
                                                                    ├─ T016 ─┼─ T018 ─ T019
                                                                    └─ T017 ─┘
```

T008 and T002 are needed by T009, not by T006.

**In parallel**: T001, T002 and T003 at the start; T007 and T008 beside T004 and T005; T015, T016 and T017 once T012 and T014 are done. T006 and T009 to T014 share `labels.py`, its tests and the two clause files, so they run in order.

## Coverage

| Story or requirement | Tasks |
|---|---|
| US1: FR-001, 002, 005, 009; SC-001, 002 | T006 to T009 |
| US2: FR-003, 006, 008, 010; SC-003 | T004, T005, T010, T011 |
| US3: SC-004 | T012 |
| US4: FR-004 | T013, T014 |
| FR-007 | existing constant tests, unchanged |
| FR-011, 012; SC-005 | T002, T006, T009, T015 |
| FR-013 | T005, T018 (`schema.py` and `data.sql` unchanged) |
| FR-014 | T006, T009, T011, T014, T017 |
| G1 to G6 | T001 records them; T004, T005 (G1); T016 (G2); T002, T015 (G3); T006 (G4, G6); T001 (G5) |

## Strategy

Release all phases together. User Story 1 alone breaks the deadlock, but without refusals it makes models look better than they are.
