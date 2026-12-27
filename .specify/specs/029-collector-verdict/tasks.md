---

description: "Tasks for 029: collector verdict from the contract test (T304 of the BE-3 stage)"
---

# Tasks: Collector verdict from the contract test (Q2)

**Input**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [quickstart.md](quickstart.md)

**Prerequisites**: gate 2 has ruled on G1 to G10 in the plan. If any except G5 is refused, stop and return to the plan. If G5 is refused, skip T014.

**Tests**: required. In each pair the test task comes first and must be seen failing for the stated reason before the code task starts. Keep the red output for `verification.md`.

## Format and rules

`[ID] [P?] [BE] [Story] Description`. IDs are local to this feature; the whole file is T304 of `.specify/specs/027-p7-console/tasks-be.md`.

- **[P]**: its files are disjoint from those of other open tasks and its `After` tasks are done.
- **Crew only.** No harness. Nobody commits: the orchestrator integrates.
- **Integrate T008 to T013 together.** Between them, a contract without a test fails every attempt, because the readers still use `tests_passed`. That is safe but unusable.
- **Test sessions.** Pytest wipes its temp folder at start. Give every session that runs beside another its own `--basetemp`.
- **Scanner.** New Python test code never writes text that Kroker's own security scan looks for (`src/sdlc/stages/qa/AGENTS.md`, "Fixture convention"). Recorded commands go into JSON files.
- **Every task** keeps `ruff check .`, `mypy src`, `lint-imports` and `python scripts/check_contracts.py` green, and every file under 1000 lines (`code/step.py` starts at 990).

## Phase 1: Setup

- [x] T001 [P] [BE] Apply the gate 2 rulings to `.specify/specs/029-collector-verdict/spec.md`: FR-001 (G1), FR-002 and FR-007 (G2), FR-004, FR-005 and SC-002 (G3), FR-009 (G4), FR-006 (G6 and G9), FR-011 (G10), and three evidence rows (G7). Add a "Gate 2" section with one row per ruling. Update the `Status` line and leave the Gate 1 section as it is.
  - Verify: in `spec.md`, `## Gate 2` exists with ten rows (`grep -cE '^\| \*?\*?G(10|[1-9])\b' .specify/specs/029-collector-verdict/spec.md` prints 10), `broke a route rule` is gone, and FR-001, 002, 004, 005, 006, 007, 009 and 011 each name their ruling (`grep -cE '^- \*\*FR-0(01|02|04|05|06|07|09|11)\*\*.*ruling G' .specify/specs/029-collector-verdict/spec.md` prints 8).
- [x] T002 [P] [BE] Create the fixtures in `tests/qa/fixtures/`. Every entry has a `source`: `verbatim` with the run and task it came from, or `reconstructed` with the record it follows.
  - `recorded_contracts.json`: the `test_commands` of all 72 contracts, copied by a script from `/home/maksim/work/kroker-fleet-runs-027/pipeline/bench-*/*/artifacts/plan-v*.json` and `/home/maksim/work/Kroker/docs/evidence/r026/evidence/case-smoke-1-pipeline/*/artifacts/plan-v1.json` (both read-only). Commands only, no local paths.
  - `recorded_shapes.json`: shape 1 verbatim; shapes 2 to 5 reconstructed from the source card, shape 5 with unittest; the leaked directory (027 `8bc4bd` T-005), the hidden failure (027 `5772d9` T-07) and the failed probe beside passing tests (027 `264986` readtime-07) verbatim.
  - Verify: the first file holds 72 contracts and 148 commands, and `grep -c /home/ tests/qa/fixtures/*.json` prints 0 for both.

## Phase 2: Foundational - report, input, recogniser and recorder

No behaviour changes here. Blocks every story.

- [x] T003 [P] [BE] Write tests in `tests/qa/test_qa_report_outcome.py` for the report and input rules in `data-model.md`:
  - must fail now: an old report derives `passed` or `failed`, never `no_contract_test`; `tests_failed` for all three outcomes; the validator refuses a contradiction; an old `QAInput` payload loads through `sdlc.converter` with empty `commands`;
  - must pass now and stay green: with empty new fields the stored JSON is byte for byte the old form, and the model's JSON schema is unchanged. Pin both as literal text.
  - See red: `pytest tests/qa/test_qa_report_outcome.py -q`
- [x] T004 [BE] Make T003 pass in `src/sdlc/stages/qa/models.py` (`CommandResult`, `tests_outcome`, `commands`, `tests_failed`; both fields hidden with `SkipJsonSchema` and left out of the stored form while empty) and `src/sdlc/stages/qa/activities.py` (`QAInput.commands`). For now `run_test_suite` joins `commands` with `&&`, so that later tests fail because of the old rule and not because of a missing field.
  - After: T003
  - Verify: `pytest tests/qa -q`
- [x] T005 [P] [BE] Write failing tests in `tests/test_toolchain_runners.py`:
  - one case per form in "Kinds of command" of `data-model.md`, including every form the advisor (finding A) and the skeptic (L1, items 1 and 4) listed; Windows paths with backslashes give `whole`;
  - over `recorded_contracts.json`: 35 contracts with a `test` command, 37 without, and no `whole` command;
  - inserting the recorder changes nothing else in the text, for all 148 commands;
  - the recorder logs start and exit, returns the same code, reports a missing program as 127, ignores a `subprocess.py` in the working folder, and passes the environment on; `go`, `tox` and `nox` run as stand-in programs.
  - See red: `pytest tests/test_toolchain_runners.py -q`
  - After: T002
- [x] T006 [BE] Make T005 pass with `src/sdlc/toolchain/runners.py` (pure, no I/O) and `src/sdlc/toolchain/record_exit.py` (standard library only, run by path with `python -I`).
  - After: T005
  - Verify: `pytest tests/test_toolchain_runners.py -q`

## Phase 3: User Stories 1 and 2 - passing tests pass, failing tests fail (P1)

**Goal**: only the runner's own exit decides. The two stories land together: the first alone would add false passes.

**Independent test**: the recorded shapes, and the 35 recorded contracts with the test forced to pass or fail.

- [x] T007 [US1] [US2] [BE] Write tests in `tests/qa/test_collector_verdict.py`. Replace `_ensure_python_env` as `tests/qa/test_task_lint.py` does, so that no venv is built.
  - Must fail now: the five shapes, the leaked directory and the hidden failure (SC-001; shapes 1 and 2 expect `no_contract_test`); `pytest; true`, `pytest || true` and `pytest | cat` with a failing test; a probe failing or hanging after a passing test; a later command still runs after a failure; two commands that each succeed alone, the first ending in a heredoc (SC-003); a server left by a probe is gone before the next command, also when it holds the output open; `npm test` failing in a Python repository beside passing tests, with a faulty probe that must not count; the per-command results and their size limits; the time budgets of research R6, with short limits, including a folder without a stack marker whose commands share one budget, and a hanging `npm test` listed after the contract test, which must not change that test's own result.
  - Over `recorded_contracts.json` with stand-in programs (SC-002): 35 with only the probes failing and 35 with the test failing. On today's rule many of the first group must fail, and `358791` T12 passes by mistake in the second, because the broken heredoc swallows its test and a stand-in Python does not notice. The prototype counted 21 wrong in the first group and 1 in the second (`/tmp/claude-1000/s/290971850181/scratchpad/m/today.py`, a temporary folder). The counts depend on the stand-ins, so the list of failing contracts in this test's own red run is the record; write it to `verification.md`. All 70 cases must be right after T008.
  - Must pass now and stay green: setup failure, crash, stop, two tests of which one fails, output that claims a pass, and a folder without a stack marker (SC-004).
  - In `tests/code/test_code_slice_contract.py`, `tests/qa/test_qa_slice_contract.py` and `tests/test_stack_contract.py`: both steps send `commands` and still send the joined `test_cmd`. Must fail now. In the last file, import the join and `DEFAULT_TEST_CMD` from `src/sdlc/stages/code/step.py` instead of `workflows/task_host.py`, before T008 deletes that copy.
  - See red: `pytest tests/qa/test_collector_verdict.py tests/code/test_code_slice_contract.py tests/qa/test_qa_slice_contract.py tests/test_stack_contract.py -q`
  - After: T004, T006
- [x] T008 [US1] [US2] [BE] Make T007 pass:
  - `src/sdlc/stages/qa/collector.py` (new): separate execution, output to a temporary file, one process group per command that is always stopped afterwards, the two budgets, a heartbeat inside an activity, and the result tables. Move `_diagnostic_slice` and `_stopped_early` here and keep importing them in `activities.py`, because `src/sdlc/stages/merge/scoping.py` reads them there;
  - `src/sdlc/stages/qa/activities.py`: `run_test_suite` prepares the environment, calls the collector, then runs the lint as today;
  - `src/sdlc/stages/code/step.py` and `src/sdlc/stages/qa/step.py`: send `commands`; delete the unused join in `src/sdlc/workflows/task_host.py`;
  - the clauses and failure modes in `src/sdlc/stages/qa/qa.md`, the invariants in `src/sdlc/stages/qa/AGENTS.md` (each command runs in its own shell from the task root), and the moved lines in `docs/data-model/queues.md`.
  - After: T007
  - Verify: `pytest tests/qa tests/test_toolchain_runners.py tests/test_toolchain_junit.py tests/test_toolchain_scoped_contract.py tests/test_stack_contract.py tests/code/test_code_slice_contract.py tests/contracts/test_queue_map.py -q`

## Phase 4: User Story 3 - a contract without a test is reported as such (P1)

**Goal**: "no contract test" neither passes nor fails, everywhere it is read.

**Independent test**: one probe-only contract followed through the attempt, the records, the analyst's summary and the merge.

- [x] T009 [US3] [BE] Write failing tests:
  - `tests/code/test_attempt_records.py`: a probe-only attempt with a clean judge passes, and its QA record reads `pass` (G9);
  - `tests/test_attempt_failure.py`: `no_contract_test` never gives the check `tests`;
  - `tests/qa/test_qa_stage_judging.py`: the `task_passed` line reads `qa_raw.tests_failed` and never the judge's own report;
  - `tests/merge/test_merge_gate_wiring.py`: without a stack, one passed and one `no_contract_test` is green; all `no_contract_test` is not; one failed is not (G6);
  - `tests/analyze/test_analyze_patched.py`: the summary names the outcome, and its text for old reports is unchanged.
  - See red: `pytest tests/code/test_attempt_records.py tests/test_attempt_failure.py tests/qa/test_qa_stage_judging.py tests/merge/test_merge_gate_wiring.py tests/analyze/test_analyze_patched.py -q`
  - After: T008
- [x] T010 [US3] [BE] Make T009 pass in `src/sdlc/stages/code/{step,attempt_failure}.py`, `src/sdlc/stages/qa/step.py`, `src/sdlc/stages/merge/step.py` and `src/sdlc/stages/analyze/step.py`. Update CODE-1.9 in `src/sdlc/stages/code/code.md` and the fallback sentence of MERGE-1.10 in `src/sdlc/stages/merge/merge.md`.
  - After: T009
  - Verify: T009's command, then `! grep -rnE "(qa_raw|r\.qa)\.tests_passed" src/sdlc --include=*.py`. Comments and docstrings that name the old field change too. The two mentions in `qa.md` and `qa/AGENTS.md` are rewritten in T008.

## Phase 5: User Story 4 - a probe's failure still helps (P2)

**Goal**: judges and the next attempt see failed probes, apart from the verdict.

**Independent test**: the evidence and the retry text for one failed probe.

- [x] T011 [US4] [BE] Write failing tests in `tests/qa/test_qa_report_outcome.py`, `tests/review/test_review_slice_contract.py` and `tests/test_fix_loop_feedback.py`:
  - the three forms of "Evidence for the judges" in `data-model.md`, with the exact rule of G4; the QA judge, reviewer and adversary get the same text. Guard: without a failed diagnostic and with a contract test the evidence is byte for byte today's;
  - retry text: test evidence first, failed diagnostics last with their own limit, and none at all when there is no other feedback.
  - See red: `pytest tests/qa/test_qa_report_outcome.py tests/review/test_review_slice_contract.py tests/test_fix_loop_feedback.py -q`
  - After: T010
- [x] T012 [US4] [BE] Make T011 pass in `src/sdlc/stages/qa/models.py` (one method renders the evidence), `src/sdlc/stages/qa/step.py` and `src/sdlc/stages/review/step.py`. Extend QA-1.4 in `src/sdlc/stages/qa/qa.md`. Do not edit any `instructions.md`.
  - After: T011
  - Verify: T011's command, then `pytest tests/review tests/code -q`

## Phase 6: Close-out

- [x] T013 [BE] Update the slow tests in `tests/qa/test_task_lint.py`: their commands `true`, `echo …` and `exit 1` are probes now. Use a real passing or failing test runner and keep what each test proves about the lint.
  - After: T008
  - Verify: `pytest tests/qa -m slow -q`, compared with the known failures on the base commit.
- [x] T014 [BE] Only if G5 is approved. Write `tests/qa/test_judge_probe_live.py` (marker `live`): eight cases, two judges, five repeats, with and without the G4 rule, 160 calls. It prints how often each judge raised an issue and stops at $1. Announce the start to the owner through the orchestrator before running it.
  - Four cases with sound code and a faulty probe: smoke-1 T3 (run `1795026442-a5bc19`) and smoke-2 T1 (run `1795032560-32ae46`), both in `/home/maksim/work/scratch-repos-026/todo-api-greenfield`, 027 `264986` readtime-07 and `358791` T1 (in `deveval-readtime` beside it). The diff is the task branch `sdlc/bench-<case>-<run>/…/<task>` against the last merge before it, or against `main` if there is none. The assertions come from the plans named in T002. Smoke-2's plan did not survive, so its T1 takes the assertions of smoke-1's T1 and the reconstructed probe of shape 2, and is labelled `constructed`. Check first that each diff meets its assertions, and replace a case that does not.
  - Four controls with a real defect: the same cases with one required file or function removed from the diff, labelled `constructed`. They show whether the rule hides real defects.
  - Build the cases into a folder outside the repository, named by an environment variable; the test skips without it. The sources are read-only.
  - After: T012
  - Verify: `SDLC_LIVE_TESTS=1 pytest tests/qa/test_judge_probe_live.py -m live -q -s`; the table and the cost go to `verification.md`. No pass mark. If the rule does not help, report that; do not change it here.
- [x] T015 [BE] Run the close-out checks and write `.specify/specs/029-collector-verdict/verification.md`: the red outputs, one row per success criterion, what was not tested (Windows, the real `go`, `tox` and `nox`), and what is not measured (probe durations; the judges, if G5 was refused). Run these groups at the same time, each with its own `--basetemp`:
  - quickstart steps 1 and 2;
  - `pytest tests/qa -m slow -q`;
  - `pytest tests/replay tests/durability/test_wire_neutrality.py -m "temporal or not temporal" -q`; `git status --short tests/replay tests/durability` must be empty;
  - the default tier: `pytest`, compared with the known failures on the base commit;
  - `pytest -m temporal`, split by folder.
  - After: T001, T012, T013, and T014 if it runs
- [x] T016 [BE] For the orchestrator, who also commits it on its own branch after integration: in `.specify/specs/027-p7-console/tasks-be.md` tick T303 and T304 and extend T304's `Files` and `Verify` lines (G8); that file cannot change on this branch. Tick Q2 in `docs/roadmap/console.md`, note in `ROADMAP.md` that SC-1's named cause is fixed and its target not yet measured, and close the source card. File two cards: the planner's instructions do not say that each command starts in a fresh shell; the next fleet run should record probe durations (G10).
  - Verify: `grep -q 'test_toolchain_runners.py' .specify/specs/027-p7-console/tasks-be.md && grep -qE '^- \[[xX]\] T304' .specify/specs/027-p7-console/tasks-be.md && grep -qE '^- \[[xX]\] \*\*Q2' docs/roadmap/console.md`
  - After: T015

## Dependencies

```text
T002 ─ T005 ─ T006 ─┐
T003 ─ T004 ────────┴─ T007 ─ T008 ─┬─ T009 ─ T010 ─ T011 ─ T012 ─ (T014) ─┐
                                    └─ T013 ───────────────────────────────┼─ T015 ─ T016
T001 ──────────────────────────────────────────────────────────────────────┘
```

**In parallel**: T001, T002 and T003 at the start; then T004 beside T005 and T006; T013 beside T009 to T012.

## Coverage

| Story or requirement | Tasks |
|---|---|
| US1: FR-001, 005; SC-001, 003 | T005 to T008 |
| US2: FR-002, 003, 004; SC-002, 004 | T005 to T008 |
| US3: FR-006 | T003, T004, T009, T010 |
| US4: FR-009 | T011, T012, T014 |
| FR-007 | T005 to T008 |
| FR-008 | T003, T004, T007, T008 |
| FR-010 | T007, T008, T013 |
| FR-011 | T007, T008 |
| FR-012; SC-005 | T003, T004, T007, T015 |
| FR-013 | T002, T007, T015 |
| FR-014 | T007, T008, T010, T012 |
| G1 to G10 | T001 records them; T005, T006 (G1, G2); T007, T008 (G2, G3, G10); T011, T012 (G4); T014 (G5); T009, T010 (G6, G9); T001 (G7); T016 (G8) |

## Strategy

Release all phases together. Phase 3 is the smallest piece that shows the fix, but without Phase 4 every contract without a test fails, and without Phase 5 the judges may repeat a faulty probe as an issue.

## Phase 7: Convergence

Pass 1, 2026-12-27: 67 items checked (14 FRs, 5 SCs, 15 acceptance scenarios, 8 edge cases, G1 to G10, 8 constitution principles, 7 data-model tables); 63 satisfied, 4 findings. The fourth, the `tasks-be.md` hand-off of T016, is the orchestrator's after integration and is not a task here.

- [x] T017 [BE] Make the judge probe compare like with like: the arm "without the rule" shows the same failed-probe block minus the rule line (Gate 1's labelled evidence), not a verdict JSON without the probe (plan G5).
- [x] T018 [BE] Set `CommandResult.output`'s own limit to 1500 characters, the per-command limit of `data-model.md` (the whole-report cap of 16,000 stays in the collector).
- [x] T019 [BE] Name a test runner that is not on PATH as such ("the test runner was not found"), not as a setup failure (FR-004).
