# QA Stage

The QA stage performs clean-context validation of task deliverables against the frozen contract.
It runs the deterministic test suite activity within a provisioned worktree environment, produces
materialized diffs, generates the clean-context QA prompt, and executes the QA analyst proposer role.
It evaluates test results against contract assertions without access to conversational narrative or
prior attempt history.

The caller (`TaskHost._dev_task`) coordinates the fix loop, records deterministic and model benchmark
records, and orchestrates review. The stage owns clean-context prompt assembly, test runner execution,
linter and static security scan activities, and fix-loop diagnostic synthesis.

## Requirements

### QA-1.1
The QA step receives a `StageContext` protocol and required collaborators as keyword arguments,
and never receives the workflow instance or calls a gate directly. [FR-804]

### QA-1.2
Clean-context validation evaluates the task diff and deterministic test output against the frozen
contract assertions without conversational narrative or prior attempt context. [FR-804]

### QA-1.3
Deterministic ground truth from execution is strictly preserved and never overwritten by LLM
self-reports or model opinions. Since 029 that ground truth is `qa_raw.tests_outcome`, read through
`qa_raw.tests_failed`: it comes only from the exit codes the recorder logs for the test runner, never
from the exit of a surrounding command, from text in the output, or from a model. [Finding 4; 029 FR-002]

### QA-1.4
Fix-loop analysis (`_fix_loop_issues`) unifies deterministic runner diagnostics and actionable findings
from both QA and reviewer judges into structured retry instructions, detecting stopped-early suites. The task's own introduced lint findings follow the test evidence, capped at 25 lines plus a count. [FR-802, 026 FR-010]
Since 029 the retry text ends with the attempt's failed diagnostics (a probe that did not pass, or a test command that passed and still ended badly), each with its command, its exit and the end of its output, within a block of at most 600 characters (`_DIAGNOSTICS_MAX`). They come last, after the other feedback, and are left out entirely when there is no other feedback: a failed probe alone is no instruction, and the fix loop then reads "no actionable feedback" exactly as before. The QA judge, the reviewer and the adversary read `QAReport.judge_evidence()`: exactly the JSON they read before 029 (the report without `lint` and without the per-command `commands`) when a contract test ran and no probe failed; otherwise the same JSON (without `tests_passed` when no contract test ran), a sentence saying so, and a separate block headed "Diagnostic probes. They did not decide the tests verdict and may be faulty themselves." that lists each failed diagnostic beside the number of probes that passed and ends with the rule that a failed probe is not by itself an issue. [029 FR-009, plan G4]

### QA-1.5
The slice exports `step` and `ACTIVITIES` (`run_test_suite`, `run_lint`, `scoped_security_scan`), which run
in isolated worktree environments with bounded timeouts and group process management. [FR-106]

### QA-1.8
`run_test_suite` hands the contract's commands to the collector (`collector.py`), which runs each one on
its own, exactly as the contract states it, in the contract's order and from the task's root directory;
a command that fails never stops the later ones. The recogniser (`toolchain/runners.py`) sorts each
command into `test` (a known runner stands where the shell would execute it), `whole` (a runner is
visible but cannot be attached to, or no stack was detected) or `probe`. For `test` a recorder
(`toolchain/record_exit.py`, run by path with an isolated interpreter) is put in front of the runner and
only the exit codes it logs decide that command; for `whole` the exit code of the whole command decides,
as before 029; a `probe` never counts. The outcome of a command and of the tests follows the tables in
`.specify/specs/029-collector-verdict/data-model.md`: all verdict-bearing commands passed is `passed`,
any other is `failed`, and none is `no_contract_test`, which is never recorded as a pass. Each command
runs in its own shell and process group, stopped afterwards even when the shell already exited, with
its output in a temporary file. Contract tests and `whole` commands share one time budget (`timeout_s`),
probes share a second, and one probe gets at most half of it (`collector.budgets`). The report holds
`commands`: every command's text (at most 500 characters), kind, runner exits, exit code, outcome and
the end of its output (1500 characters when something in it failed, otherwise 300; 16,000 for the whole
report). `issues`, `failing_tests` and `stopped_early` come only from verdict-bearing commands. The
activity heartbeats before each command. [029 FR-001 to FR-008, FR-011]

### QA-1.6
The security scan measures the change, not the tree. `scan_paths` is a pure read over an explicit path list that emits one finding per match, each carrying its normalized source line. It skips paths under Kroker's own `_SCAN_SKIP_DIRS`, and any listed file it cannot read makes the point `NOT_COLLECTED`. `scoped_security_scan` lists tracked files (`git ls-files`) at the integration head and at the pinned base worktree, and returns a `ScopedSecurityReport`. `introduced` is the head-minus-base multiset over `(rule, path, line)`, with base paths mapped through the change's renames; pre-existing and resolved findings are counts. A report that is not `MEASURED` carries no findings and no counts. There is no exemption of any kind: pre-existing fixtures are pre-existing at the base, and new fixtures assemble their trigger text at runtime. [SC-5, FR-106, FR-915; diff-scoped gates DS4/DS7/DS9]

### QA-1.7
When given a `lint_base` (the task's `branch_point`), `run_test_suite` runs the merge gate's own `scoped_lint` (`src/sdlc/toolchain/lint_scope.py`) after the tests. It uses the same binary and environment the tests just used, compares against a disposable sibling base worktree, and attaches the result as `QAReport.lint`. The lint never touches `tests_passed`. `lint` is `None` when not run (no `lint_base`, or no adapter), and `NOT_COLLECTED` is reported with its reason, never failing a task here. Lint is fix-loop feedback for the dev, not evidence for a judge: the QA prompt, the reviewer and the adversary all see `qa_raw` without `lint`, while records and the rollup keep it. [026 FR-010, FR-040]

## Failure modes

- **Test failure**: a test runner exits non-zero (the recorder logs the code); the command's failure traceback and short test summary info are captured for the fix loop. A `;`, `||`, a pipe or a later command around the runner cannot hide it.
- **Setup failure**: something before the runner in the same command fails (`ruff check … && pytest`), so the runner never starts; the verdict is a failure and the issue names the setup step. A runner the recorder cannot find is named as such, not as a setup failure.
- **Runner gives no result**: the runner started and logged no exit (a crash, or it was stopped); the verdict is a failure, `timed_out` when the limit stopped it.
- **Faulty probe**: a probe fails or hangs beside passing tests; the verdict is a pass and the probe is kept as a failed diagnostic in `commands` for the judges and the retry text.
- **No contract test**: the contract holds only probes; the outcome is `no_contract_test`, `tests_passed` is false and `tests_failed` is false, so it fails nothing by itself.
- **Hung process**: Test or lint command hangs on dev server or long-running process; terminated at its budget and surfaced as an actionable timeout diagnostic. A hanging probe is stopped at its own limit and cannot use up the contract tests' time.
- **Server left behind**: a probe starts a server; its process group is stopped before the next command runs.
- **Stopped early**: Suite aborted early (`-x` / `--maxfail`); flagged via `stopped_early` so the agent recognizes partial evidence.
- **Zero tests collected**: Pytest exits 5 with "no tests ran"; treated as vacuous pass when a task does not introduce tests yet.
- **Missing python dependencies**: Worktree venv provisions dependencies from `pyproject.toml` or `requirements.txt` to avoid ambient environment contamination.
- **Per-task lint base not materialized / lint tool failed**: `QAReport.lint` is `NOT_COLLECTED` with the reason; the task is not failed for it (QA-1.7).
- **Base not materialized / tracked file unreadable / `git ls-files` failed**: the scoped scan is `NOT_COLLECTED` with the reason, and the merge gate's absolute `security_scan_collected` fails.
