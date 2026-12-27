---

description: "Tasks for 030-memory-benefit: the SC-4 instrument, the storage fix and the paid measurement"
---

# Tasks: Memory benefit measured (Q3)

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [quickstart.md](quickstart.md)

**Status**: Reviewer approved in pass 2 ([checklist](checklists/tasks.md)), all eight findings folded in; waiting for gate 2. Nothing starts before it.

## Format and rules

`[ID] [P?] [Story] [Track] Description`. **[P]**: can run beside the other open tasks of its phase. **After**: what must be done first, beyond the phase order.

- Every test task is run before its code task, and the failing output is kept for `verification.md`.
- Every task keeps `ruff check .`, `mypy src`, `lint-imports` and `python scripts/check_contracts.py` green.
- Each pytest session that runs beside another gets its own `--basetemp`.
- Stored round 027 data is read only. `benchmark score` is never pointed at it.
- The reviewer checks each task before the next one starts. The orchestrator commits.
- **Paid tasks are T017 and T018 only.** Neither starts without the owner's separate go for T306.

| Ladder row in `tasks-be.md` | Tasks here |
|---|---|
| T305 | T001 to T006 |
| New row between T305 and T306 (card `2026-12-27-store-clarify-qa-in-memory`) | T007 to T014 |
| T306 | T015 to T020 |

---

## Phase 1: Setup

- [ ] T001 [BE] Apply the gate 2 rulings to `.specify/specs/030-memory-benefit/spec.md`: the measurement plan (G3, G5, G6, G7), the power paragraph (G4), FR-013 (G8), a new group "Functional Requirements: the storage fix" with G1 and G2, and "Out of scope", which still lists the retention fix. Add a "Gate 2" table that names what each ruling changed.
  - Verify: `grep -q '^## Gate 2' S && grep -q 'the storage fix$' S && [ $(grep -cE '^\| \**G[1-9]\** ' S) -eq 9 ] && ! grep -q '^- The retention fix itself' S`, with `S` = `.specify/specs/030-memory-benefit/spec.md`. The reviewer also reads the measurement plan against G3 to G7

---

## Phase 2: User Story 1 - see how many questions each run asked (P1)

**Goal**: the report shows the series. **Independent test**: quickstart step 2 shows 6, 6, 7, 9, 8 and 8, 10.

- [ ] T002 [US1] [BE] Before any code changes, print the report for the stored round 027 runs with quickstart step 2 and keep the output as the baseline for SC-004. Then write failing tests in `tests/test_benchmark_sc4_series.py`:
  - the seven counts of round 027, in start order, with positions counted per side
  - a run with no questions and a passed clarify stage gives 0
  - all four rows of the "Is a run measured?" table, including a failed clarify stage without questions
  - two cases, two arms, two clarifier models: separate groups
  - a run without a record: its own group with case `unknown`
  - a group with two commits, and one with an unknown commit, carries the flag
  - every input run is in exactly one place (SC-003)
  - guard, green now and later: a stored `SCRollup` JSON without the new fields still loads
  - See red: `pytest tests/test_benchmark_sc4_series.py -q`
- [ ] T003 [US1] [BE] Make T002 pass in `src/sdlc/benchmarks/sc_rollup.py` with the models and rules of data-model §1. Leave `sc4_series` and every rate as they are.
  - Verify: `pytest tests/test_benchmark_sc4_series.py tests/test_benchmark_sc_rollup.py -q`

---

## Phase 3: User Story 2 - compare memory on with memory off (P1)

**Goal**: one comparison per group, in all three formats. **Independent test**: round 027 shows both counts, and the difference reads "n/a".

- [ ] T004 [US2] [BE] Write failing tests in `tests/test_benchmark_sc4_series.py`:
  - five against five: both means, both medians, and the difference as off minus on
  - five against two: counts shown, difference `None`; four against five the same
  - only one side; unknown case; each gives its own text from data-model §1
  - Markdown, HTML and JSON each show the series, the comparison, the unmeasured runs with reasons and the fixed text. Markdown stays ASCII, and HTML escapes run ids
  - the `SC-4` note names the new series and still says "not literal repeat detection"
  - See red: `pytest tests/test_benchmark_sc4_series.py -q`
- [ ] T005 [US2] [BE] Make T004 pass in `src/sdlc/benchmarks/sc_rollup.py` and `src/sdlc/benchmarks/sc_render.py`. Describe the series and the comparison in `docs/operations/fleet-runs.md`, including what they cannot see: whether recall worked, a changed memory store, and the clarifier's fan-out mode.
  - Verify: `pytest tests/test_benchmark_sc4_series.py tests/test_benchmark_sc_rollup.py -q`
- [ ] T006 [US1] [US2] [BE] Run quickstart step 2 again and compare it with the T002 baseline: only the new sections and the `SC-4` note may differ. Start `.specify/specs/030-memory-benefit/verification.md` with both outputs, the failing-first results, and SC-001 to SC-005.

**Checkpoint**: T305 can be integrated. It does not depend on the storage fix.

---

## Phase 4: The storage fix (precondition of User Story 3)

**Goal**: an answer given in one run reaches the clarifier in the next run on the same repository. **Independent test**: T013, without cost.

This phase shares no files with phases 2 and 3 and can run beside them. T008 to T012 land as one change, because writing without reading has no benefit.

- [ ] T007 [BE] **Before any code of this phase changes**: record one history with the fake memory backend on, a repository set, and the clarify questions answered, run to its end. Follow the pattern of `research_retain.py` and `test_research_retain_replay.py`: the scenario goes into `tests/replay/memory_answers.py` (new) and **not** into the shared `SCENARIOS` list, because every entry there needs a golden file that the fix would change. `tests/replay/test_pre030_replay.py` (new) holds both the capture, behind its own switch `SDLC_CAPTURE_MEMORY_ANSWERS`, and the replay test. The capture records twice, compares, and writes only `tests/replay/fixtures/pre030/`, which is never re-recorded. A pin test shows that the history holds an answered question and the summary's retain. Also name the new frozen folder and its writer in rule 1 of `tests/replay/AGENTS.md`. It must pass now.
  - Verify: `pytest tests/replay/test_pre030_replay.py -m "temporal or not temporal" -q`
- [ ] T008 [P] [BE] Write failing tests for the memory package:
  - `tests/test_memory_repo_key.py`: user and password removed; `.git`, trailing `/` and host case do not matter; two paths give two keys; empty or missing gives none; the key is 12 hex characters
  - `tests/test_memory_fake.py`: for `clarification`, 40 items, newest first; ten and today's order for every other kind; another repository's answer is not returned
  - `tests/test_hindsight_recall.py`: the filter becomes tags including `repo:`; `types` is sent for this kind only; newest first by `mentioned_at`, sorted before the cut; 40 kept. The existing test for ten stays unchanged
  - `tests/test_hindsight_retain.py`: `repo` becomes a tag; `question_id` and `run_id` do not
  - See red: `pytest tests/test_memory_repo_key.py tests/test_memory_fake.py tests/test_hindsight_recall.py tests/test_hindsight_retain.py -q`
- [ ] T009 [BE] Make T008 pass in `src/sdlc/memory/repo_key.py` (new, pure), `src/sdlc/memory/models.py` (the kind, and one place for limit, order and types), `src/sdlc/memory/fake.py` and `src/sdlc/memory/hindsight_client.py`. Check the request against the vendored API schema with `tests/test_hindsight_contract_harness.py`.
  - After: T007, T008
- [ ] T010 [P] [BE] Write failing tests in `tests/clarify/test_clarify_answers.py`:
  - one item per answered question, in question order, with the text and metadata of data-model §2
  - nothing is stored when: memory is off, the gate is off, no answer came, the answer is empty, or the run has no repository. In each case the marker is not asked for
  - a history without the marker stores nothing
  - a failing or slow item does not stop the others or the run
  - the recall filters with and without a repository, exactly as in data-model §3
  - guard, green now and later: with memory off, the clarify prompt is byte-identical to today's
  - See red: `pytest tests/clarify/test_clarify_answers.py -q`
- [ ] T011 [BE] Make T010 pass in `src/sdlc/stages/clarify/answers.py` (new, pure) and `src/sdlc/stages/clarify/step.py`: store after `ctx.record`, together, in question order, behind `030-clarify-answers`. The clarify entry in `tests/replay/test_graph_golden.py` is red from here until T012; no other test may be.
  - After: T009, T010
- [ ] T012 [BE] Update the documents and the one pinned key in the same change:
  - `src/sdlc/stages/clarify/clarify.md`: one clause for storing and one for recall, saying what "a person's answer" means. Correct the text that says the workflow does all retaining
  - `src/sdlc/stages/clarify/AGENTS.md`: the invariant that the step finishes at `ctx.record`, and the marker as a wire name that is never renamed
  - the comment at the end of `clarify/step.py`, and the recall and retain rows of `ARCHITECTURE.md`
  - `tests/replay/test_graph_golden.py`: the clarify entry of `MEMO_PARITY_KEYS` only, with the reason beside it. If any other key moves, stop and report
  - After: T011
- [ ] T013 [BE] Write `tests/graph_workflow/test_clarify_answers_e2e.py` (marker `temporal`, fake memory, scripted clarifier): the answer from run 1 is in run 2's clarify prompt; a run on another repository does not get it; a run with the clarify gate off adds nothing. Show that it can fail by removing the store call once.
  - After: T011
- [ ] T014 [BE] Run the close-out checks of the storage fix and add them to `verification.md`. Run these at the same time, each with its own `--basetemp`:
  - quickstart step 3
  - quickstart step 4 (replay and the wire fixture), then `git diff --stat bc08a55a -- tests/replay/histories tests/replay/golden tests/replay/fixtures tests/durability/fixtures`: it may list only the files T007 added
  - `pytest -q` (fast tier), compared with the failures already present on `bc08a55a`
  - After: T006, T012, T013. The wait for T006 keeps the instrument's red tests out of the fast tier

**Checkpoint**: the storage fix can be integrated. T306 may be requested.

---

## Phase 5: User Story 3 - a measured answer before the Recall screen ships (P2)

**Goal**: T306. **Independent test**: `verification.md` states one of the three outcomes with its limits.

- [ ] T015 [US3] [BE] Prepare the round without cost, in `/home/maksim/work/kroker-fleet-runs-030-evidence/tooling/`. Test every tool on stored round 027 data:
  - the attendant: one answer per subject, checked against `benchmarks/cases/deveval-readtime/case.yaml` and tested on the 54 stored questions; REJECT at architecture; everything logged
  - the check after each run (research R8)
  - the blinded export: random order, neutral ids, no run, time or side; the subject list; kappa; the strict and broad repeat shares
  - the analysis: the exact permutation test with run 1 left out, the second line without runs that recalled nothing, runs 6 to 10, the trend, and the R10 checks
  - After: T006, T014
- [ ] T016 [US3] [BE] Write the frozen protocol and the spending request for the owner:
  - in `verification.md`: commit, models, gate policy `hard`, question limit and fan-out mode off, reuse of cached stage results off, image ids, compose override, order, stops, answer map, subject list and the checksums of the tools
  - the request names 22 runs, the $15 ceiling including the trials, `--skip-smoke`, about 8 hours, the two readers, and Hindsight's own model cost, which Kroker does not count
  - **Stop here.** The orchestrator brings the owner's answer
  - After: T015
- [ ] T017 [US3] [BE] **Paid, after the owner's go.** Bring up the isolated setup (new volumes, own port, new runs directory, clean tree) and do the two trial runs. Check that:
  - run 1's answers are in the store, and in run 2's recall
  - run 2 asks about at most half of the subjects whose answers it received (G6)
  - the calibration samples are in the round's file and not in the shared one
  - `memory_enabled` and the commit are right in both summaries

  If any check fails, stop and report to the owner. The round does not start.
  - After: T016
- [ ] T018 [US3] [BE] **Paid, same go.** Switch to the round's empty store, restart the workers, and do the 20 runs: ON 3, OFF 5, ON 5, OFF 5, ON 2. Announce each run as `docs/operations/fleet-runs.md` says. Run the check after each memory-on run. Stop at the ceiling, at an infrastructure failure, or at a missing answer. Afterwards return the host's workers and settings to how they were, and delete no volume.
  - After: T017
- [ ] T019 [US3] [BE] Give the blinded export to the two readers the owner named. Collect both label sets, calculate the agreement, and let them settle differences before the sides are revealed. Agents do not label.
  - After: T018
- [ ] T020 [US3] [BE] Complete `verification.md`: every run including trials and lost ones, one of the three outcomes, the test result, the second line, the repeat shares, the R10 checks, the cost and the limits of G8. Then prepare, for the orchestrator:
  - the ticks and the new row in `.specify/specs/027-p7-console/tasks-be.md`, with the file lists of plan "Source code"
  - Q3 in `docs/roadmap/console.md`, SC-4 in `ROADMAP.md`, an entry for `docs/roadmap/last-verified-log.md`, and closing both cards
  - After: T019
  - Verify: `test -s .specify/specs/030-memory-benefit/verification.md`. After the orchestrator has applied the hand-off: `grep -qE '^- \[x\] T306' .specify/specs/027-p7-console/tasks-be.md && grep -qE '^- \[x\] \*\*Q3' docs/roadmap/console.md && grep -q '030-memory-benefit' docs/roadmap/last-verified-log.md && grep -q 'R030' ROADMAP.md`, and both cards read `closed`

---

## Dependencies

```text
T001 ─┬─ T002 ─ T003 ─ T004 ─ T005 ─ T006 ───────────────────────┐
      └─ T007 ─┬─ T008 ─ T009 ─┐                                 ├─ T015 ─ T016 ═ owner's go ═ T017 ─ T018 ─ T019 ─ T020
               └─ T010 ────────┴─ T011 ─┬─ T012 ─┐               │
                                        └─ T013 ─┴─ T014 ────────┘   (T014 also waits for T006)
```

Phases 2 and 3 (T002 to T006) and phase 4 (T007 to T014) can run side by side. T008 and T010 can be written side by side. `verification.md` is shared: T006 and T014 each write their own section, one after the other.

## Coverage

| Requirement | Tasks |
|---|---|
| FR-001, FR-002, FR-003 | T002, T003 |
| FR-004, FR-005 | T004, T005 |
| FR-006, FR-007, FR-008 | T004, T005 |
| FR-009 | T002, T003, T006 |
| FR-010 | T005 |
| FR-011, FR-012 | T016, T017, T018 |
| FR-013 | T020 |
| G1 | T008 to T013 |
| G2 | T008 to T013 |
| G3, G4 | T001, T015, T020 |
| G5 | T015, T019 |
| G6 | T017 |
| G7 | T016 |
| G8 | T020 |
| G9 | T020 |
| SC-001 to SC-005 | T006 |
| SC-006 | T020 |

## Strategy

T305 is useful alone and can merge first. The storage fix is the only product change and gets its own review. The paid part starts last, and its first dollar is the trial that can still stop it.
