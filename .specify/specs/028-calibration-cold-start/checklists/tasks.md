# Tasks Quality Checklist: Round 028 — calibration cold start (tasks domain, pass 1)

**Created**: 2026-12-27 · **Artifact**: [tasks.md](../tasks.md) judged against [plan.md](../plan.md) (approved, findings folded in, G1–G6) + [spec.md](../spec.md) (gate 1 approved) + research.md R1–R6 + data-model.md + quickstart.md · **Domain**: tasks
**Pass**: 1 · **Depth**: standard · **Audience/timing**: SPEC & PLAN REVIEWER, before implementation
**Method note**: `/speckit-checklist` with arguments fixed by `reviewer-brief-tasks-1.md`; clarifying questions skipped (scope pinned by the brief; non-interactive role). Prerequisite script is PowerShell-only on this host — FEATURE_DIR taken from the brief. No `before_checklist`/`after_checklist` hooks in `.specify/extensions.yml`. All code claims were checked at commit `0079adb2`.

## Coverage & Traceability (both directions, brief item 1)

- [x] CHK001 — Does every FR and SC map to at least one task? [Traceability, tasks "Coverage"] — FR-001/002/005→T006/T009; FR-003→T010/T011; FR-004→T013/T014; FR-006→T004/T005; FR-007→existing constant tests; FR-008→existing source tests (covered by T009's verify over `tests/calibration`); FR-009→T007/T008 + T006 row 2; FR-010→T010 must-pass set; FR-011→T006 (one attempt) + the existing ledger-failure test; FR-012→T002/T009/T015; FR-013→T005/T018; FR-014→T006/T017. SC-001/002→T006/T009; SC-003→T004/T010; SC-004→T012; SC-005→T002/T015
- [x] CHK002 — Does every design step map to a task? [Traceability, plan "Design"] — 1→T006/T009/T011/T014; 2→T004/T005; 3→T006/T009; 4→T006/T009; 5→T007/T008; 6→T004/T005. 6/6
- [~] CHK003 — Does every gate 2 row have a task? [Traceability, plan G1–G6] — G1→T001/T004/T005; G2→T016; G3→T001/T002/T015; G4→T001/T006; G6→T001/T006. **G5 has none**: no task edits T302's `Files` line → Finding 1
- [x] CHK004 — Are the nine plan findings resolved? [Coverage, checklists/plan.md 1–9] — 1→G3 wording + T001; 2→`tests/replay/fixtures/pre028/` (R3, T002; outside the folder `test_pools_replay.py:78` scans, and beside two existing frozen fixtures); 3→G1 + T004/T005; 4→G6 + T001/T006; 5→G1 text; 6→quickstart step 5 + T008/T016 commands; 7→Constitution V note + data-model row 1; 8→half (usage text in T005; workers in T003); the `resolved_model` check is dropped → Finding 7; 9→T019
- [x] CHK005 — Is there no orphan task? [Coverage] — T001–T019 each cite a ruling, a story or a requirement; T018/T019 are close-out

## RED/GREEN Discipline (brief item 2)

- [x] CHK006 — Does every "must fail now" test fail at that point in the order? [Consistency] — T004: no filter, no `min_confidence`, no `--threshold` at that point, so the five buckets, the window-order case, the no-threshold lookup and the two lookup sites all fail. T006: person-approved SOFT gates, authorless rows and the 3-attempt write are the current behaviour. T007: `plan_check_node` returns no author today (`postplan.py:91`). T010 (after T009): SOFT refusals still give nothing. T013 (after T011): HARD rows fall to row 1. T012 passes at once and is made to fail on purpose, as stated
- [x] CHK007 — Does every "must pass now" test pass at that point? [Consistency] — T010: refused merge/task/budget/deploy/clarify, timeout, and the disagreeing/foreign/merge/unreadable buckets are unchanged by T009. T013: OFF and policy-on-HARD rows already give nothing; `auto_decision_for` requires SOFT (`decision.py:47`). T006's "marker not taken when there are no samples" and T004's "exactly at the threshold" pass today too (they are guards) → Finding 5
- [x] CHK008 — Are GREEN commands explicit and runnable per task? [Clarity] — T002, T003, T005, T008, T009, T011, T014–T016, T017 all carry one; every path exists; `-m "temporal or not temporal"` is present where a `temporal`-marked suite is named (T002) and absent only where the suite is unmarked
- [~] CHK009 — Is every implementation task preceded by its test task, with a stated failing command? [Clarity] — pairs T004→T005, T006→T009, T007→T008, T010→T011, T013→T014. Test tasks T004, T006, T010, T013 give no command to see red → Finding 6

## Ordering & Intermediate States (brief item 3)

- [x] CHK010 — Is the unsafe window closed? [Consistency, R1] — Phase 2 (band filter) lands before Phase 3 (wider samples): T006 After T005, T009 After T006. T009's state (approved SOFT samples, no refusals) is optimistic, named at the checkpoint and fenced by "release all phases together"
- [x] CHK011 — Are red tests between phases named? [Consistency] — T014: golden and wire tests red until T015/T016. Correct start point: no capture scenario uses SOFT gates (`tests/replay/scenarios.py`, `tests/fakes/canned.py`), so SOFT-only T009–T011 leaves every golden unchanged. The two live golden comparisons of research R3 belong in the list → Finding 8
- [x] CHK012 — Do `After` edges match the dependency graph and the text? [Consistency, tasks.md:26-147] — 19/19 edges agree with the diagram; T015's extra `After: T012` is harmless; "T008 and T002 are needed by T009, not by T006" is right
- [x] CHK013 — Do [P] tasks share no files with anything open beside them? [Consistency] — T002 (`tests/replay/fixtures/pre028/`, `test_pre028_replay.py`, `tests/replay/AGENTS.md`), T003 (`tests/fakes/fake_activities.py`), T007 (`test_postplan_handlers.py`) are disjoint from each other and from T001; T015 (goldens, histories), T016 (wire fixture), T017 (docstrings, clauses, `ARCHITECTURE.md`) are disjoint from each other and start only after T012/T014. T017 touches `labels.py` after T014 is done, as declared

## The Three Proofs (brief item 4)

- [x] CHK014 — T009's proof can be carried out as written. [Clarity] — the two anchors carry person-approved HARD gates with no ledger command, so at T009 (SOFT only) they have no samples and would replay even without the marker; the temporary "add HARD" is therefore necessary, not optional. Replaying needs no registered activity. With HARD accepted and the marker removed, `greenfield_happy` schedules a new command against a history that has none → nondeterminism. Restore both, then T009's verify
- [~] CHK015 — T015 can be carried out as written. [Clarity, tasks.md:116] — the `-k` selection works (`test_capture_graph.py` is parametrized by scenario name and writes history and golden together, `harness.py:131-150`); the nine are the right nine (plan checklist CHK012). `scripts/check_golden_rebaseline.py` does what the task expects: it compares each golden with `HEAD`, allows only `workflow` and `source_commit`, exits 1 and names file plus key — so "exit 1 and name exactly those nine, each for `commands` only" is the right reading, and "before integration" is the right moment. **But the capture test is marked `temporal` and `addopts` deselects `temporal`** (`pyproject.toml:158`, `test_capture_graph.py:22`): `SDLC_CAPTURE_HISTORIES=1 pytest tests/replay/test_capture_graph.py -k …` selects nothing. Needs `-m temporal` → Finding 2
- [x] CHK016 — T016 can be carried out as written. [Clarity] — `SDLSC_WIRE_REGEN=1` is the right variable (`wire_dump.py:39`), the fixture contains `apply_session_retention`, so the new activity lands beside it, and the neutrality test's two other assertions (model requests identical, non-empty) are exactly T016's allowed-difference rule. The full command should be spelled → Finding 8

## Command & Path Exactness (brief item 5)

- [x] CHK017 — Do all paths resolve or are clearly new? [Clarity] — existing: the three T004 test files, `test_postplan_handlers.py`, `test_plan_check_reorder_dispatch.py`, `test_e2e_greenfield.py`, `test_board_workflow.py`, `test_calibration_run.py`, `tests/contracts/test_queue_map.py`, `tests/replay/fixtures/` (two frozen fixtures already live there), `scripts/check_golden_rebaseline.py`, `scripts/check_file_size.py`, `scripts/check_contracts.py`, `.importlinter`; new and named as such: `tests/calibration/test_cold_start.py`, `tests/replay/test_pre028_replay.py`, `tests/replay/fixtures/pre028/`, `verification.md`
- [x] CHK018 — Is every file in the plan's "Source code" list owned by a task? [Coverage] — labels, store, activities, models, cli, `src/sdlc/cli.py`, role_host, merge/step, retro/step, postplan → T005/T008/T009/T011/T014; retro.md, calibration/AGENTS.md, ARCHITECTURE.md, queues.md → T005/T017; tests/replay/AGENTS.md → T002; wire fixture → T016. The T302 file list itself → Finding 1
- [x] CHK019 — Do the task rules name real tools? [Clarity, tasks.md:22] — `ruff`, `mypy src`, `lint-imports` (`.importlinter` present), `scripts/check_contracts.py` all exist

## Findings

No blocker.

1. **Major — G5 has no task (tasks.md:26, tasks.md:131).** G5 says T302's file list grows. T001 applies G1–G6 to `spec.md` only, and T019 only ticks T301/T302. The `Files` line at `.specify/specs/027-p7-console/tasks-be.md:274` is never edited, so the BE-3 stage would close T302 against a file list that excludes seven of the files it changed. Add it to T001 or T019.
2. **Major — T015's capture command selects no tests (tasks.md:116).** `test_capture_graph.py` carries `pytestmark = temporal` and the default `addopts` is `-m '… not temporal …'` (`pyproject.toml:158`). As written, the re-capture runs zero scenarios. Spell the command: `SDLC_CAPTURE_HISTORIES=1 pytest tests/replay/test_capture_graph.py -m temporal -k "greenfield_happy or brownfield_happy or …"` (the nine names), with its own `--basetemp`.
3. **Major — the Postgres half of the band filter has no failing-first test (tasks.md:37, tasks.md:129).** T004 writes only under `tests/calibration/`, so T005 changes `PostgresCalibrationLedger.recent/summary` and `_window` untested until T018 "extends" the docker file at close-out — against the header's test-first rule and Constitution VII. The natural home exists: `tests/platform/test_ledger_backends.py:371` (h07) already runs the ledger on both backends and calls `summary()` and `recent("g","b")` with no threshold. Add the band cases there in T004 (docker-marked), and state what `summary()` answers with no threshold so h07 stays defined.
4. **Minor — FR-014's "same diff" is split across phases (tasks.md:122, spec.md:149).** RETRO-1.6 and `calibration/AGENTS.md` change in T017; the behaviour they describe changes in T009 and T014. With one phase integrated at a time there are commits where code and clause disagree. Move the two clause edits into T009 (and T014 for HARD), or state that the PR is the diff.
5. **Minor — pass-today guards sit inside "must fail" test tasks (tasks.md:39, tasks.md:63).** T004's "exactly at the threshold counts" and T006's "marker not taken when there are no samples" pass before the code exists. Label them as T010 and T013 label theirs, so the failing-first evidence is not overstated in `verification.md`.
6. **Minor — the test tasks give no command to see red (tasks.md:37, 60, 85, 108).** Add one line each (for example `pytest tests/calibration/test_calibration_ledger.py -q`), as T002 and T003 do.
7. **Minor — one plan finding 8 item was dropped (plan.md research R5).** The advisor's unverified `prep.resolved_model` under a proposer override is assigned to no task and not recorded as not collected. T003 covers the other half ("any live test that does not use `GIT_FAKES`") but names no way to find them; add a discovery step, since a missed one fails silently inside retro's `except`.
8. **Minor — three lists are short (tasks.md:112, 119, 116).** T014's red set should name `tests/test_pools_light.py` and the graph-view golden test (research R3). T016 should spell `SDLSC_WIRE_REGEN=1 pytest -m temporal tests/durability/test_wire_neutrality.py`. T015 should say the re-capture needs T003's fake and its own `--basetemp`.
9. **Minor — T001's verify passes before the task runs (tasks.md:27).** `Gate 1 approved:` is already in the spec. Verify a changed line instead (for example `grep -q "recorded" spec.md` and `grep -q "replay without error" spec.md`), and set the spec's stale `Status: Draft, waiting for gate 1`.

## Metrics

- Checklist items: 19 — pass 15, partial 4 (CHK003, CHK009, CHK015 and the note on CHK004), fail 0
- FRs 14/14 · SCs 5/5 · design steps 6/6 · gate 2 rows 5/6 (G5 unowned) · orphan tasks 0 · plan findings resolved 8/9
- RED→GREEN pairs 5 · After edges 19/19 matching · [P] tasks 5, file sets disjoint
- Code spot-checks: 16 claim groups — 16 ✅, 0 ❌ (marker on the capture test and `addopts`, the rebaseline script's keys and exit code, the wire variable, capture `-k` ids, the fixtures folder, no SOFT in capture scenarios, `auto_decision_for`'s SOFT requirement, the two existing frozen fixtures, h07, tools and paths)
- Blockers: 0 · major: 3 · minor: 6

VERDICT: fixes-needed

# Pass 2

**Date**: 2026-12-27 · **Input**: `tasks.md` revision 2 per `reviewer-brief-tasks-2.md`. Each pass-1 finding was checked against the new text, then the revision was read whole for problems the fixes introduced. Pass-1 spot-checks that revision 2 did not touch are not repeated.

## Pass-1 disposition verification

- [x] CHK020 — Finding 1 (G5 unowned) fixed? [Traceability] — yes: T001 now extends T302's `Files` line (tasks.md:26), the third grep in its verify fails today (the line at `tasks-be.md:274` has no `role_host.py`) and passes after, and the Coverage table carries a G1–G6 row with every ruling assigned (tasks.md:170)
- [x] CHK021 — Finding 2 (capture selected nothing) fixed? [Clarity] — yes: T015's command (tasks.md:124) has `-m temporal`, the nine scenario names in `-k`, and its own `--basetemp`. The names are the parametrized ids (`test_capture_graph.py:33`); none is a substring of another scenario name, so "must select nine tests" is checkable
- [x] CHK022 — Finding 3 (Postgres filter untested) fixed? [Consistency, Constitution VII] — yes: T004 names `tests/platform/test_ledger_backends.py` "for both backends", with the window-order and at-the-threshold cases on both (tasks.md:40-41), and a see-red command for the docker tier (tasks.md:45). `summary()` without a threshold is defined as the default gate threshold, and h07 stays valid under it: of its samples (0.2, 0.5, 0.9) only 0.9 is counted, and h07 asserts bucket keys and `last_sample_at`, not a verdict. T005's verify includes the file (tasks.md:54)
- [x] CHK023 — Finding 4 (FR-014 split across phases) fixed? [Consistency, spec FR-014] — yes: RETRO-1.6 and `calibration/AGENTS.md` move with their code in T009 (tasks.md:77), T011 (:95) and T014 (:117); T017 keeps only docstrings and `ARCHITECTURE.md` and says so (:131). FR-014's coverage row lists all five tasks (:169). No overlap with [P] T017
- [x] CHK024 — Finding 5 (unlabelled pass-today guards) fixed? [Clarity] — yes: T006 marks rows 4 and 9 and the no-sample marker case as guards, and the asking cases of User Story 1 (tasks.md:62-65); T007 marks the no-author case (:68)
- [x] CHK025 — Finding 6 (no red command on test tasks) fixed? [Clarity] — yes: "See red" lines on T004, T006, T007, T010 and T013. T007's command runs unmarked, which is right for `test_postplan_handlers.py`
- [x] CHK026 — Finding 7 (advisor's `resolved_model` item dropped) fixed? [Coverage, research "Checked after review"] — yes, by evidence rather than a task: `resolve_role_model` reads `cfg.roles` for the planner's role before the registry default (`agents/roles.py:261-270`), and the plan stage records `prep.resolved_model` as the author (`stages/plan/step.py:79,195`), so a per-run override is honoured. T003 now also names a discovery command (tasks.md:31) and T018 a log check for misses (:137)
- [x] CHK027 — Finding 8 (three short lists) fixed? [Clarity] — yes: T014 names all four red suites (tasks.md:119) and says T014 to T016 integrate together; T015's verify covers the two live golden comparisons (:127) and names T003's fake (:123); T016 spells the full regen command (:128)
- [~] CHK028 — Finding 9 (vacuous verify, stale status) fixed? [Clarity, tasks.md:26-27] — the `Status` line is handled, and the verify is no longer vacuous as a whole because of its third grep. Two of its three greps still pass before T001 runs: "at or above the threshold" is already in the spec twice (User Story 1, lines 70-71) and "replay without error" once (FR-012, line 147) → Finding 10

## Revision-2 regression scan

- [x] CHK029 — Edges, [P] sets and ordering intact? [Consistency] — 19 `After` edges unchanged and matching the diagram; T011 and T014 gain the two clause files, which the parallel note now lists as shared with T006–T014 (tasks.md:156); T002, T003, T007, T017 file sets remain disjoint from everything open beside them. Phase 2 still precedes Phase 3
- [x] CHK030 — Is T003's discovery command useful? [Clarity, tasks.md:31] — runnable, and it excludes the `GIT_FAKES` users. Run on this tree it lists 20 files; several mention `GraphWorkflow` without hosting it (maintenance, tidy-up, benchmark, pools), so it is a candidate list, which is how T003 words it. The T018 log check is the real backstop
- [x] CHK031 — Do the new "same change" and "integrate together" rules conflict with the header? [Consistency, tasks.md:19] — no: "one phase at a time" still holds for every phase except the named T014–T016 window, where integrating separately would land a red default tier. Stated where it applies
- [x] CHK032 — Is the `summary()` default consistent with the artifacts? [Consistency, data-model "Verdict lookup"] — the activity answers `insufficient_data` without a threshold; the table assumes 0.80, the `GateConfig` default (`core/models.py:68`) and the CLI default. One rule for the gate, another for display, both stated. The test in T004 should take the number from `GateConfig`, not a literal → Finding 11

## Pass 2 findings (all non-blocking)

1. **Two of T001's three verify greps already pass — minor (tasks.md:27).** "at or above the threshold" and "replay without error" are in the spec today. Grep for text only the rulings add, for example `recorded` (G1) and `re-captured` (G3).
2. **The `summary()` default should be the configured one, not a literal — minor (tasks.md:44).** 0.80 appears three ways after T005 (`GateConfig.threshold`, the CLI flag, `summary()`). Tie the last two to the first in T005 so a changed default cannot split them.

## Pass 2 metrics

- Pass-1 findings fixed: 9/9 (one with a cosmetic remainder) · regression: none · new findings: 2, both minor
- FRs 14/14 · SCs 5/5 · design steps 6/6 · gate 2 rows 6/6 · After edges 19/19 · [P] sets disjoint
- Rev-2 spot-checks: 9 claim groups — 9 ✅, 0 ❌ (capture ids and `-k` substrings, `addopts`, h07 under the default, the four red-suite paths, the candidate grep, the override path, the three verify greps, clause-file ownership, `GateConfig` default)
- BLOCKING gaps: 0 · major: 0 · non-blocking: 2

VERDICT: approve
