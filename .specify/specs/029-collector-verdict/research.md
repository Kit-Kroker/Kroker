# Research: Collector verdict from the contract test (Q2)

Measured on 2026-12-27 with a prototype outside the repository, on the 148 commands of the 72 recorded contracts. Consults: [advisor](consults/advisor.md), [skeptic](consults/skeptic.md).

## R1. A recorder in front of the test runner

- **Decision**: find the test runner inside each command and insert a small recorder script directly before it. The recorder logs that the runner started, runs it, logs its real exit code and returns the same code. The verdict reads the log.
- **Rationale**: it is the only option that covers pytest, unittest and `go test`, works with `.venv-ci/bin/python -m pytest`, and cannot be hidden by `;`, `||`, a pipe or a later command. The `lice` case uses unittest, so a pytest-only answer would miss shape 5.
- **Evidence**: with stubbed programs, the 35 contracts that have a contract test gave 35 failures when the test failed, and 35 passes when the test passed and the probes failed.
- **Rules that follow**:
  - Every runner found in a command must start and finish. `false && pytest` and a crashed runner therefore fail.
  - A hang after the runner finished does not change its result.
  - The recorder runs with `python -I`. Otherwise a file such as `subprocess.py` in the project would load inside it.
  - The recorder resolves the program with `shutil.which`, because Windows needs that for `.cmd` files.
- **Known limits**: `if … then pytest a; else pytest b; fi`, `pytest || pytest --lf` and `pytest | head -1` fail although today they can pass. None of the 72 contracts has these forms. They fail with a reason; they never pass by mistake.
- **Rejected**: a pytest plugin through `PYTEST_ADDOPTS` (pytest only); wrapper programs on `PATH` (miss a runner called by path); a JUnit file (pytest only, overwritten by a second run, does not hold the exit code).

## R2. What counts as a test runner

- **Decision**: read the command with a small shell-aware reader (quotes, comments, heredocs, `$(…)`, redirections) and sort it into three kinds. The exact forms are in [data-model.md](data-model.md).
- **The important case is a runner Kroker can see but cannot attach to**, for example `bash -c "pytest tests"` or `npm test` in a Python repository. Calling that a probe would report failing tests as "no contract test". Such a command is judged by its own exit code, as today.
- **Evidence**: the first prototype missed more than a dozen valid forms the two seats tried, such as `uv run pytest` and `PYTHONPATH=$(pwd) pytest`. The second attaches to all of them except Windows paths with backslashes, which use the fallback. It agrees with the first on all 148 recorded commands and uses the fallback on none of them.
- **Runner patterns apply to every repository**, whichever stack is detected. Detection returns only the first match, so a repository with both Python and Go would otherwise lose `go test`.
- **Rejected**: making the whole contract strict when one command belongs to another stack (a faulty probe could then hide green tests again); reading `contract.stack` (free text).
- **Rejected**: the advisor's variant for a visible runner that cannot be attached to, where exit 0 would read "no contract test". It would call `npm test` untested after a clean run, and today's rule is simpler to explain.
- **As ruled at gate 1**: `make test` and `./run_tests.sh` are unknown wrapper scripts, so they are probes.

## R3. The report

- **Decision**: keep `tests_passed`. Add `tests_outcome` and `commands`. "No contract test" keeps `tests_passed=False`, and every gate reads a new property, `tests_failed`.
- **Rationale**: a consumer nobody updated then stops instead of passing. `bool | None` would change the QA agent's output schema, because `QAReport` is also that agent's answer.
- **Evidence**: `SkipJsonSchema` keeps both new fields out of the model's schema (checked with the pinned Pydantic). All readers of `tests_passed` were traced: `code/step.py` (three places), `code/attempt_failure.py`, `qa/step.py`, `merge/step.py`, `analyze/step.py`, and the judges' evidence in `qa/step.py` and `review/step.py`.
- **Old reports**: a missing outcome is derived from `tests_passed`, never as "no contract test". Empty new fields are left out when a report is stored, so old and model-written reports keep their exact form.

## R4. The merge gate

- With a detected stack, the merge gate runs the whole test suite itself and does not read the task verdict.
- Without one, it relies on the task results alone (`_merge_evidence_all_green`). **Decision**: there, no task may have failed and at least one must have passed. Otherwise a run with no test evidence at all could ship.

## R5. The judges

- **Finding**: correcting the verdict may only move the failure. A task fails when the QA judge lists any issue, and in 027 the judge did so in all 31 attempts, even when it wrote "Non-blocking" or "all assertions satisfied". The reviewer rejected 22 of the 31 as well.
- **Decision**: when a probe failed or no contract test exists, the evidence says so in plain words and carries one rule (plan G4). In every other case the evidence is byte for byte what it is today, so no other prompt changes.
- **Not known**: whether the judges follow the rule. Only a live call can show that (plan G5).
- **Memo salts**: not changed. The `prompt_digest` functions of the QA and review stages have no caller, so these prompts are not memoised.

## R6. Time and processes

- **Time**: contract tests share one budget of `timeout_s` (600 s), as the whole chain does today. Commands judged by their own exit code draw from the same budget. Probes share a second budget of the same size, and one probe may use at most half of it. A probe that hangs then still leaves time for a later install step. The worst case per attempt rises from 10 to 20 minutes, plus preparation. The activity sends a heartbeat before each command. The half is a judgement: no probe durations were recorded.
- **Leftover processes**: `kill_process_tree` does nothing once the shell has exited, so a server started by a probe survives. The collector stops the process group itself after every command. On Windows a leftover process survives, as today.
- **Output** goes to a temporary file. With a pipe, `sleep 6 & true` blocks until the background process ends.

## R7. Replay and mixed versions

- **Decision**: no patch marker. All commands still run inside the one `run_test_suite` activity, so the workflow's commands do not change. The golden traces and the wire fixture hold no activity inputs.
- `test_cmd` is still sent beside the new `commands`. An older worker ignores `commands` and would otherwise run its default `pytest -q`.
- An older workflow sends no `commands`. The joined line is then treated as one command.

## R8. Existing tests that state the old rule

| Test | Change |
|---|---|
| `tests/qa/test_task_lint.py` (slow tier) | uses `true`, `echo` and `exit 1` as the test command in a Python repository. These become probes, so the tests need a real runner. T304's Verify line does not run this tier |
| `tests/qa/test_qa_stage_judging.py` | asserts that the `task_passed` line in `code/step.py` contains `qa_raw.tests_passed` (clause QA-1.3); it must name `tests_failed` instead |
| `tests/test_stack_contract.py` | imports the join from `workflows/task_host.py`, where nothing else uses it. Point it at `code/step.py`, delete the unused copy, and add a test that commands are sent separately |
| `tests/contracts/test_queue_map.py` | the lines of three QA activities move; re-anchor `docs/data-model/queues.md` |

`tests/qa/test_qa_timeout.py` and `test_qa_no_tests_collected.py` use folders without a stack marker, so they stay strict and stay green.

## R9. Correction to the approved spec's evidence

The spec says smoke-1 T3's second attempt broke a route rule and a probe found it. That is misleading. The probe demands both five routes and two grouped ones, which cannot both hold. The skeptic found this. The remaining clear example is smoke-1 T1, where a required file was missing. Six 027 attempts (`358791`, T3 and T11) also failed on assertions in contracts that have only probes; whether those were real defects was not verified.
