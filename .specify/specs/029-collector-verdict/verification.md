# Verification: Collector verdict from the contract test (Q2, T304)

Branch `029-collector-verdict`, base `a5187557` plus the two docs commits (`7fa6f089`, `47dac6b9`). Run on 2026-12-27 on one Linux machine, Python 3.13, with the worktree's `.venv`. Each test task was seen red before its code task; the red outputs are summarised below.

## Red outputs

| Task | Command                                                                                                                                               | Red                                                                                                                                                                                                                                                                                                                                                                                                                       |
| ---- | ----------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| T003 | `pytest tests/qa/test_qa_report_outcome.py -q`                                                                                                        | 8 failed, 2 passed. An old report has no `tests_outcome`, `tests_failed` or `commands` (AttributeError); a contradicting outcome did not raise (the field was ignored); `QAInput` had no `commands`. The two guards (stored JSON, JSON schema) passed then and still pass                                                                                                                                                 |
| T005 | `pytest tests/test_toolchain_runners.py -q`                                                                                                           | recogniser: 335 failed, all `ImportError: sdlc.toolchain.runners`; recorder: 17 failed, all `ModuleNotFoundError: sdlc.toolchain.record_exit`                                                                                                                                                                                                                                                                             |
| T007 | `pytest tests/qa/test_collector_verdict.py tests/code/test_code_slice_contract.py tests/qa/test_qa_slice_contract.py tests/test_stack_contract.py -q` | 54 failed. The five shapes and three join defects gave the wrong verdict (`'failed' == 'no_contract_test'`, `'failed' == 'passed'`); SC-002: 22 contracts read `failed` although only probes failed and 1 read `passed` although its test failed; 19 edge cases (a `;` or `\|\|` hid a failing runner, a faulty probe failed the verdict, no per-command results, the steps sent no `commands`) and 3 step-contract tests |
| T009 | the five reader test files                                                                                                                            | 5 failed: a probe-only attempt was quarantined and its QA record not `pass`; `attempt_failure` gave the check `tests`; `task_passed` read `tests_passed`; `_merge_evidence_all_green` rejected "no contract test" beside a pass; the analyst's summary said `tests_passed=False`                                                                                                                                          |
| T011 | `pytest tests/qa/test_qa_report_outcome.py tests/review/test_review_slice_contract.py tests/test_fix_loop_feedback.py -q`                             | 13 + 2 failed: no `judge_evidence()`, no `_DIAGNOSTICS_MAX`, no diagnostic block in the retry text                                                                                                                                                                                                                                                                                                                        |

T013 updates tests that stated the old rule; it had no red run of its own. Before the update the slow tests of `tests/qa/test_task_lint.py` used `true`, `echo` and `exit 1` as the test command, which are probes now, so the tests passed for a reason that no longer exists.

### The SC-002 red list (T007), kept as the record

Probes fail, test passes: 22 contracts read `failed` on the old rule.

`1795129158-432162` T7; `1795134695-b884e8` T7; `1795141018-e3bc19` T-05; `1795149394-5772d9` T-09; `1795162442-264986` readtime-02, readtime-05, readtime-06, readtime-07, readtime-08; `1795173338-8bc4bd` T-005, T-007; `1795215107-358791` T9, T10, T12; `1795227148-689c9e` T2-result, T3-utils, T4-api-facade, T5-samples-and-integration-tests, T7-release-gate; smoke-1 T2, T3, T7.

Test fails, probes pass: 1 contract read `passed` on the old rule.

`1795215107-358791` T12: the broken heredoc swallows its test and the shell exits 0.

The counts depend on the stand-in programs (`tests/conftest.py`); the prototype had counted 21 and 1. After T008 all 70 cases read as the spec expects.

## Success criteria

| Criterion                                                                         | Result | Evidence                                                                                                                                                                                                                                                    |
| --------------------------------------------------------------------------------- | ------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| SC-001: five shapes                                                               | Met    | `test_recorded_case_has_the_expected_verdict[shape-1..5]`: shapes 3 and 5 `passed`, 1, 2 and 4 `no_contract_test`. Each gave `failed` before T008                                                                                                           |
| SC-002: 35 recorded contracts with a test                                         | Met    | `test_passing_tests_pass_when_every_probe_fails` (35 passed) and `test_failing_tests_fail_whatever_the_probes_do` (35 failed). "Every probe fails" excludes the setup before the runner (G3): the stand-in `ruff` and `pip` succeed                         |
| SC-003: heredoc and leaked directory                                              | Met    | `test_heredoc_then_a_test_command_both_succeed`, `[leaked_directory]` (every command `passed`, exit 0), `[hidden_failure]`                                                                                                                                  |
| SC-004: no missing, crashed or stopped test reads as passed or "no contract test" | Met    | group C and E of `test_collector_verdict.py`: setup failure, crash, stop, one of two runners failing, a runner that never starts behind another, exit 5 beside exit 1, output claiming a pass, a loop running one slot twice, `not_run` named in the issues |
| SC-005: histories recorded before the change replay                               | Met    | group 3 below, with no fixture changed                                                                                                                                                                                                                      |

## Close-out checks (T015)

Run with the default tier unless stated; each session had its own `--basetemp`.

| Group                                                                                                                                                                                     | Result                                                                                     |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| quickstart 1 and 2 (`tests/qa tests/test_toolchain_runners.py tests/test_toolchain_junit.py tests/test_toolchain_scoped_contract.py tests/review tests/code tests/merge tests/analyze …`) | green except the known failures below                                                      |
| `pytest tests/qa -m slow -q`                                                                                                                                                              | 16 passed (9 of them in `test_task_lint.py`, on a real runner since T013)                  |
| `pytest tests/replay tests/durability/test_wire_neutrality.py -m "temporal or not temporal" -q`                                                                                           | 223 passed, 21 skipped; `git status --short tests/replay tests/durability` empty                    |
| the default tier, `pytest`                                                                                                                                                                | 11 failed, all of them also in the base commit's run on this machine (list below) |
| `pytest -m temporal`, split by folder                                                                                                                                                     | see below |

The temporal tier, folder by folder:

- `tests/*.py`: 136 passed, 1 failed (`test_pools_failfast.py::test_poller_freshness`, which fails on the base commit too: the dev server's poller signal vanishes in 0.00 s on this machine).
- `tests/deploy` 8, `tests/durability` 21, `tests/graph_workflow` 26, `tests/platform` 4, `tests/replay` 37 (21 skipped), `tests/research` 4 (1 skipped), `tests/retro` 13: all passed.
- `tests/maintenance`: **stopped at its time limit** (1500 s) after 35 of its 83 tests: 16 passed, 19 failed. The failures start at `test_workflow_exec_durability.py`, the group the 028 close-out also found hanging. The 48 tests after it were not run and are unverified; this branch touches nothing under `tests/maintenance/`.

A first attempt ran all 358 temporal tests under `tests/` in one session and was stopped at 60 minutes, about half done, with the same streak of failures beginning at `tests/maintenance`. Each folder then got its own session with a 25-minute cap.

The `.workspace` cards of T016 (the source card closed, two new cards) are not in git: `.workspace/` is ignored, so they exist on this machine only.

### Known failures on the base commit

These fail on `a5187557` on this machine too, and are not caused by this branch:

- `tests/qa/test_qa_task_venv_provisioning.py::test_run_test_suite_skips_provisioning_without_a_python_adapter`: the machine has no `python` on PATH, only `python3`.
- `tests/code/test_autofix_checkpoint.py` (7 tests): ruff orders `import json` and `import asyncio` differently from what the tests expect.
- `tests/platform/test_migrate.py::test_h09_logins_sh_is_an_executable_posix_script_with_no_literal_password` and two tests of `tests/test_grade_oracle.py`: fail on the base as well.

The base was run in a throwaway worktree; there `tests/contracts` and the dashboard tests also error because that worktree has no generated Node artifacts. Those are environmental and were not compared.

## What was not tested

- Windows: no run. Leftover processes survive there, as before; the recorder resolves `.cmd` shims with `shutil.which` but that path was never executed.
- The real `go`, `tox` and `nox`: tested with stand-in programs only (`test_stand_in_programs_run_and_record_their_arguments`).
- The recorded shapes 2 to 5 and the three controls of T014 are reconstructions; only shape 1 and the 027 cases are verbatim.

## What is not measured

- Probe durations. No run ever recorded them; the 5 minutes one probe may take (plan G10) is a judgement.
- SC-1's target of 0.80. It needs a new paid fleet run.

## The judges (plan G5, T014)

The paid check did not produce a table. What happened:

- The harness (T014) was announced and started twice. The first start stopped after one call on a bug in the harness (it called `result.usage()`; the attribute is not callable). That one call was made before the cost guard could price it.
- The second start ran for about 100 minutes and was interrupted under the stop-guard. It made calls throughout, but in its last hour only a few: minutes per call. It kept its results in memory and wrote nothing until the end, so its table and its cost are lost.
- Its spend is bounded, not measured: the guard prices every call and stops at $1.00 or after five calls it cannot price, and neither happened before the interrupt. So the run cost less than $1.00, and by its call rate most likely a fraction of the expected $0.50, but the number is not known.
- The harness now writes one line per call to `calls.jsonl` in its folder as the call completes, and `SDLC_JUDGE_PROBE_REPEATS` sets the number of repeats. It was not run again: with the first run's spend unknown, a second run could take the total past $1.00, which the authorization does not allow. Re-running it needs a ruling on the remaining budget.

**The effect of G4 on the judges is therefore not measured.** It stays "not measured until the next fleet run", as in the plan's row for a refused G5. The rule itself is unchanged, as tasks.md T014 asks.

Two of the cases tasks.md named were replaced by a task of the same run, as the task allows: smoke-2 T1's diff is a requirements file only, so it meets none of smoke-1 T1's assertions (replaced by smoke-1 T1); readtime-07's control would remove `.flake8`, which breaks no assertion (replaced by readtime-02). The judgements are in the harness report; they were made by reading the diffs, not by running the suites.

## For the orchestrator: T303 and T304 in `.specify/specs/027-p7-console/tasks-be.md`

That file cannot change on this branch (G8). After integration, tick both and replace their lines with:

```markdown
- [x] T303 [P] [BE] [US1] **Q2 spec**: the tests verdict comes from the contract test's own exit, and probes are diagnostics (card `2026-11-19-validator-artifacts-mask-green-tests`).
  - Files: `.specify/specs/029-collector-verdict/spec.md`
  - After: T118
  - Verify: `grep -qE '^Gate 1 approved: .+' .specify/specs/029-collector-verdict/spec.md && grep -qE '^## Gate 2' .specify/specs/029-collector-verdict/spec.md`
- [x] T304 [BE] [US1] **Q2 built**, failing first on the five recorded shapes. **Closes before T522 closes BE-5, and before T617.**
  - Files: `src/sdlc/stages/qa/{activities,collector,models,step}.py`, `src/sdlc/stages/code/{step,attempt_failure}.py`, `src/sdlc/stages/{merge,analyze,review}/step.py`, `src/sdlc/workflows/task_host.py`, `src/sdlc/toolchain/{runners,record_exit}.py`, `src/sdlc/stages/qa/{qa.md,AGENTS.md}`, `src/sdlc/stages/code/code.md`, `src/sdlc/stages/merge/merge.md`, `docs/data-model/queues.md`, `tests/qa/test_collector_verdict.py`, `tests/qa/fixtures/`, `tests/test_toolchain_runners.py`, `tests/qa/test_judge_probe_live.py`, `tests/qa/{test_task_lint,test_qa_stage_judging,test_qa_report_outcome,test_qa_slice_contract}.py`, `tests/conftest.py`, `tests/test_attempt_failure.py`, `tests/test_fix_loop_feedback.py`, `tests/test_stack_contract.py`, `tests/{code,merge,analyze,review}/`
  - After: T303
  - Verify: `pytest tests/qa tests/test_toolchain_runners.py tests/test_toolchain_junit.py tests/test_toolchain_scoped_contract.py tests/test_stack_contract.py tests/code/test_code_slice_contract.py tests/contracts/test_queue_map.py -q` and `pytest tests/qa -m slow -q`
```
