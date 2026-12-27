# Feature Specification: Collector verdict from the contract test (Q2)

**Feature Branch**: `029-collector-verdict`

**Created**: 2026-12-27

**Status**: Approved. Gate 1 approved 2026-12-27; gate 2 approved 2026-12-27 (G1 to G10, see "Gate 2"); implementing T304

**Input**: Task T303 of `.specify/specs/027-p7-console/tasks-be.md`: the tests verdict comes from the contract test's own exit, and probes are diagnostics only. Source card: `.workspace/tasks/2026-11-19-validator-artifacts-mask-green-tests.md`.

## The problem

Each task has a contract, written by the planner before any code exists. The contract lists commands. This spec sorts them into two kinds:

- **Contract test**: a command that runs the project's test runner, for example `pytest tests/`.
- **Probe**: any other command, for example a `grep`, an inline script or a demo run.

Kroker joins all the commands into one shell line with `&&` and takes the tests verdict from the exit code of that line. One faulty probe therefore fails a task whose tests pass. The contract is frozen, so the coding agent cannot repair the probe. It uses up its three attempts and the task goes to a person.

In round 026 this caused all three unplanned escalations and held SC-1 at 0.60 against a target of 0.80. P7 depends on the fix: a work item must reach merge (User Story 1 of 027), and the swarm verifies test criteria with this verdict (FR-SWM-008).

## Evidence

Measured on 2026-12-27, read-only, from the smoke-1 record of round 026 and eight plans of round 027 (72 contracts together), and from the 92 code attempts of 027's seven scored runs.

| Finding                                               | Evidence                                                                                                                                                                                                                                             |
| ----------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Kroker itself breaks valid commands                   | The card blames the probe's author for the malformed heredoc of shape 1. The recorded commands are valid one by one. The join puts `&& grep …` on the heredoc's closing line, so the shell passes the rest to Python. This affects 5 of 72 contracts |
| The join also leaks the working directory             | After `cd tests && pytest`, the next command starts in `tests/`. This failed two 027 tasks, one with 77 tests passing                                                                                                                                |
| Round 027 has the same class                          | 31 attempts on 11 tasks failed on the tests verdict. In 18 attempts on 6 tasks the recorded error comes from the join. No recorded summary of the 31 shows the test runner reporting a failed test                                                   |
| The join can also hide a failure                      | If a later command contains `;`, an earlier failure is lost. Commands from a recorded contract (027, `5772d9`, T-07), with stubbed scripts, exit 0 although the first one fails                                                                      |
| **About half of the contracts have no contract test** | 37 of 72 contain only probes. Shape 1 is one of them (Question 1)                                                                                                                                                                                    |
| A corrected verdict may not be enough                 | A task also fails when the QA judge raises an issue. In all 31 attempts the judge did, often to report the broken probe itself (Question 4). The reviewer rejected 22 of the 31 as well |
| Probes sometimes find real defects                    | In smoke-1, T1's first attempt lacked a required file. The QA judge and the reviewer reported it, but they had seen the probe's failure. In 027, six attempts (`358791`, T3 and T11) failed on assertions in contracts that have only probes; whether those were real defects was not verified |

### The five recorded shapes

| #   | Where         | What failed                                          | Contract test                                      |
| --- | ------------- | ---------------------------------------------------- | -------------------------------------------------- |
| 1   | smoke-1 T1    | heredoc broken by the join                           | none                                               |
| 2   | smoke-2 T1    | probe read `anyio.__version__`, which does not exist | not known; the card names none                     |
| 3   | readtime T-07 | verdict false beside "16 passed"                     | passed                                             |
| 4   | lice T06      | inline probe with an unterminated string             | not known; the card calls it a probe artifact only |
| 5   | lice T07      | inline probe with a literal newline inside quotes    | passed, 62 tests                                   |

Limits of this evidence: only shape 1 survives word for word. The runs behind shapes 2 to 5 were not found on this machine, so the card and the fleet report are the only sources for them, and we cannot tell whether the join caused shapes 4 and 5 (Question 5). Round 027 covers one case and one model.

## Decision (proposed)

**Run each contract command separately, exactly as written, and take the tests verdict only from the test runner's own result. Report every probe beside the verdict, never inside it.**

Running the commands separately removes the failures Kroker causes. Using only the runner's result removes the ones a faulty probe causes. Neither is enough alone.

### Alternatives rejected

| Option                                                          | Why rejected                                                                                                                                                           |
| --------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **(a) Keep the chain and read the test result from its output** | The chain often stops before the tests start (027, `358791`, T12), so there is nothing to read. The code under test can also print text that looks like a pass         |
| **(b) Run commands separately but require all to succeed**      | It fixes the join, but shape 2 stays red, and so do 4 and 5 if their probes are broken as written. It contradicts "probes are diagnostics only"                        |
| **(c) Teach the planner to write better probes**                | The commands in shape 1 were already valid. Probes are written before the code exists, so some will always be wrong                                                    |
| **(d) Have the planner mark which command is the test**         | It is clearer in the long term, but it changes the frozen contract's shape and the planner's prompt, and existing contracts would still need another rule (Question 2) |

## User Scenarios & Testing _(mandatory)_

### User Story 1 - Passing tests give a passing verdict (Priority: P1)

An operator starts a run. A task's tests pass, but one of the planner's probes is faulty. The tests verdict is a pass, and the faulty probe is listed as a diagnostic.

**Why this priority**: this is the defect that stopped SC-1.

**Independent Test**: replay the recorded shapes and read the verdict.

**Acceptance Scenarios**:

1. **Given** a contract test that passes and a probe that fails, **When** the task is checked, **Then** the tests verdict is a pass and the probe's failure is recorded with its command and output.
2. **Given** two commands that each succeed alone, the first ending in a heredoc, **When** the task is checked, **Then** both succeed.
3. **Given** a command that changes directory, **When** the next command runs, **Then** it starts in the task's root directory.
4. **Given** one command that runs the tests and then something else that fails, **When** the task is checked, **Then** the verdict is a pass and the later failure is a diagnostic.

---

### User Story 2 - Failing tests always give a failing verdict (Priority: P1)

An operator can rely on a pass. No probe, shell construct or missing result turns failing tests into a pass.

**Why this priority**: the verdict is ground truth for the task and for the swarm. Removing false failures must not add false passes.

**Independent Test**: make the contract test fail, crash, hang or never start, with every probe passing.

**Acceptance Scenarios**:

1. **Given** a contract test that fails and probes that all pass, **When** the task is checked, **Then** the verdict is a failure.
2. **Given** a contract test followed by `;` and a command that succeeds, **When** the tests fail, **Then** the verdict is a failure.
3. **Given** a contract test whose setup step fails, so the runner never starts, **When** the task is checked, **Then** the verdict is a failure that names the setup step.
4. **Given** a contract with two contract tests, **When** one fails, **Then** the verdict is a failure.
5. **Given** a contract test that exceeds its time limit, **When** it is stopped, **Then** the verdict is a failure.
6. **Given** output that claims the tests passed, **When** the runner reports a failure, **Then** the verdict is a failure.

---

### User Story 3 - A contract without a test is reported as such (Priority: P1)

A scaffolding task has only probes. The system says that no contract test exists. It does not claim that tests passed or failed.

**Why this priority**: half of the recorded contracts are like this, including shape 1.

**Independent Test**: check a task whose contract has only probes, once with all passing and once with one failing.

**Acceptance Scenarios**:

1. **Given** a contract with only probes, one of which fails, **When** the task is checked, **Then** the result is "no contract test", the attempt does not fail on the tests verdict, and the judges receive the probe's failure.
2. **Given** the same result, **When** the swarm verifies a criterion with it, **Then** it can tell "no contract test" from a pass.
3. **Given** a contract that names a test but the runner gives no result, **When** the task is checked, **Then** the verdict is a failure, never "no contract test".

---

### User Story 4 - A probe's failure still helps (Priority: P2)

The coding agent, the QA judge and the reviewer can see which probes failed, and that these did not decide the verdict.

**Why this priority**: probes sometimes find real defects, and dropping them would lose that signal.

**Independent Test**: fail one probe and read what the judges and the next attempt receive.

**Acceptance Scenarios**:

1. **Given** a failed probe, **When** the judges receive the evidence, **Then** the verdict and the probe's result are separate and labelled.
2. **Given** an attempt that failed for another reason, **When** the agent is asked to fix it, **Then** the test evidence comes first and failed probes follow, marked as diagnostics.

### Edge Cases

- **A probe hangs**: it is stopped at its limit and recorded as failed. It must not use up the contract test's time.
- **A probe starts a server and leaves it running**: its processes are stopped before the next command starts.
- **A probe changes files that the test needs**: commands keep the contract's order and share the task's directory, so the test can still fail for this reason. The recorded probe results show it.
- **One command relies on a variable set by an earlier one**: this stops working. None of the 72 contracts does it, and the planner is already told to make every command self-contained.
- **The runner finds no tests**: it passes, as today.
- **The run stops early at its failure limit**: it is a failure and is marked partial, as today.
- **A contract with no commands**: the default test command runs, as today.
- **A stack Kroker has no support for**, such as Node: Kroker cannot tell tests from probes there, so every command counts (FR-007).

## Requirements _(mandatory)_

### Functional Requirements

- **FR-001**: The system MUST run each contract command on its own, exactly as the contract states it, in the contract's order and from the task's root directory. A command that fails MUST NOT stop the later ones. Kroker MAY put a recorder in front of the test runner; the rest of the command is unchanged, and the report shows the original text (ruling G1).
- **FR-002**: The tests verdict MUST come only from the result the test runner itself reports, not from the exit of a surrounding command and not from text in the output. For a runner Kroker can see but cannot attach to (`bash -c "pytest"`), the exit code of the whole command decides, as today (ruling G2).
- **FR-003**: If a contract has several contract tests, all MUST pass.
- **FR-004**: A contract test that fails, crashes, is stopped at its limit, never starts or gives no result MUST produce a failing verdict with the reason. Everything before the runner in the same command is its setup: if the setup fails, the tests never start, and the verdict is a failure that names the setup step (ruling G3).
- **FR-005**: A probe MUST NOT change the tests verdict, whether it passes, fails or hangs. This includes anything in the same command after the test runner. It does not include the setup before the runner (ruling G3).
- **FR-006**: A contract with no contract test MUST give the distinct result "no contract test". It MUST NOT be recorded as a pass. It MUST NOT by itself fail the attempt or block the merge. When no stack is detected at merge, the task results are the only test evidence: there no task may have failed and at least one must have passed (ruling G6). The benchmark's QA record still reads `pass` when no contract test exists and the QA judge raises no issue, because that record states whether the QA stage let the attempt through (ruling G9). _(Question 1)_
- **FR-007**: The system MUST recognise a contract test by the known test runners of the task's stack. For a stack it does not support, every command MUST succeed for a passing verdict, as today, and FR-002, FR-005 and FR-006 do not apply. A test runner of another stack (`npm test` in a Python repository) is judged by its own exit code, as today; `make test` stays a probe. A repository with no detected stack, such as an empty first task, stays fully strict (ruling G2). _(Question 2)_
- **FR-008**: The record MUST hold the outcome and shortened output of every command, and whether it was a contract test or a probe.
- **FR-009**: The QA judge, the reviewer and the retry instructions MUST receive failed probes separately from the verdict and labelled as diagnostics. When a probe failed or no contract test exists, the judges' evidence MUST end with this rule: a failed probe is not by itself an issue; report one only when the diff fails a contract assertion (ruling G4). _(Question 4)_
- **FR-010**: Lint, "stopped early", the missing-tests rule and the merge gate's own full test run MUST NOT change.
- **FR-011**: Total running time per attempt MUST stay bounded. Contract tests, and commands judged by their own exit code, share 10 minutes, as the whole chain does today. Probes share a second 10 minutes, and one probe may use at most 5 (ruling G10).
- **FR-012**: Runs already in progress and the recorded replay corpus MUST replay without error. Reports stored before the change MUST still load.
- **FR-013**: Tests MUST cover the five recorded shapes and the two further join defects, the leaked directory and the hidden failure. Each MUST be shown to give the wrong result before the fix. A reconstructed case MUST be labelled as one. _(Question 5)_
- **FR-014**: The documents and tests that state the old behaviour MUST change in the same diff: `src/sdlc/stages/qa/qa.md`, `src/sdlc/stages/qa/AGENTS.md`, and the join test in `tests/test_stack_contract.py`.

### Key Entities

- **Contract command**: one command from the task's frozen contract; either a contract test or a probe.
- **Tests verdict**: passed, failed or "no contract test".
- **Probe result**: a probe's command, outcome and shortened output. It informs and never decides.

## Success Criteria _(mandatory)_

- **SC-001**: All five recorded shapes fail on the tests verdict before the change and none does after it. Shapes 3 and 5 read as passed, and shape 1 as "no contract test". Shapes 2 and 4 follow their reconstruction.
- **SC-002**: Across the 35 recorded contracts that have a contract test, forcing that test to fail gives 35 failing verdicts. Forcing it to pass while every probe fails gives 35 passing verdicts. "Every probe fails" excludes the setup step before the runner (ruling G3).
- **SC-003**: The 5 contracts broken by the heredoc join and the 2 tasks broken by the leaked directory run every command without an error caused by Kroker.
- **SC-004**: No scenario with a missing, crashed or stopped contract test reads as passed or as "no contract test".
- **SC-005**: Histories recorded before this change replay without error.

Reaching SC-1's target of 0.80 is **not** an exit criterion here. That needs a new paid fleet run.

## Assumptions

- The merge gate still runs the project's whole test suite itself, so a failing test missed at task level is still found there.
- The code under test could tamper with its own test runner. That is equally true today and this feature does not address it.
- The QA judge is a model. Clear labels should stop it from reporting broken probes as defects, but only a fleet run can show that.

## Out of scope

- The same `&&` join for lint commands at the merge gate (`src/sdlc/stages/merge/step.py`). It has the same defects and needs its own card.
- Changing the planner's prompt or the contract's shape.
- Raising the share of contracts that include a contract test.
- The swarm's verification itself (T617), which uses this result.
- Rescoring rounds 026 and 027.

## Open questions for gate 1

| #   | Question                                                                                                                                                                                                                                | Recommendation                                                                                                                                                                                                                                                  | If answered otherwise                                                                                                                                                                                                                        |
| --- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | What happens when a contract has no contract test (37 of 72)?                                                                                                                                                                           | Record "no contract test" and let the attempt continue to the QA judge and the reviewer, who see the probe results. **The cost**: those tasks have no deterministic check until merge, and constitution principle III prefers a person when no check can decide | **Probes decide in that case**: keeps a deterministic check, but shape 2 likely stays red and "diagnostics only" no longer holds everywhere. **A person decides**: follows principle III most closely, but about half of all tasks would ask |
| 2   | How does Kroker know which command is the contract test?                                                                                                                                                                                | Recognise the stack's known test runners. It needs no contract change and works on all 72 recorded contracts. **The risk**: tests started through an unknown wrapper script count as a probe until the merge gate                                               | The planner marks the test. This adds a contract change, a prompt change and its paid evaluation, and old contracts still need this rule                                                                                                     |
| 3   | May T304 change files outside its list? The join is in `src/sdlc/stages/code/step.py` and `src/sdlc/stages/qa/step.py`; the report and the judge's evidence are in `qa/models.py` and `qa/prompts.py`. The plan will fix the final list | Yes. Once the commands are joined, they cannot be separated reliably                                                                                                                                                                                            | T304 can fix only the verdict inside the collector. The join defects stay, including shape 1                                                                                                                                                 |
| 4   | Should the judges see failed probes?                                                                                                                                                                                                    | Yes, labelled as diagnostics. For half of the contracts they are the only measured evidence. The QA role's instructions stay unchanged                                                                                                                          | Hide them: fewer false issues from the judge, but real defects found by probes are lost                                                                                                                                                      |
| 5   | Are reconstructed cases acceptable for shapes 2 to 5?                                                                                                                                                                                   | Yes, labelled as reconstructions, with verbatim 027 cases beside them (a leaked directory with 77 tests passing, a failed probe with 116 passing)                                                                                                               | Someone must find the original 026 run data before T304 starts                                                                                                                                                                               |

## Gate 1

Gate 1 approved: 2026-12-27 - the owner approved all five questions as recommended: contracts without a contract test record "no contract test" and continue to the QA judge and reviewer; the test command is recognised by the stack's known test runners, unknown wrapper scripts count as probes until the merge gate; T304 may change code/step.py and qa/step.py beyond its listed files; judges see failed probes labelled as diagnostics; reconstructed test cases are acceptable for shapes 2-5, labelled, with real 027 cases beside them.

## Gate 2

Gate 2 approved: 2026-12-27 - the owner accepted all ten decisions of the plan as recommended. Each row names the requirement it changed.

| # | Ruling | Applied to |
|---|---|---|
| G1 | Kroker puts a recorder in front of the test runner. The rest of the command is unchanged, and the report shows the original text | FR-001 |
| G2 | A runner Kroker cannot attach to (`bash -c "pytest"`), or one of another stack (`npm test` in a Python repository), is judged by its command's own exit code, as today. `make test` stays a probe. A repository with no detected stack stays fully strict | FR-002, FR-007 |
| G3 | Everything before the runner in the same command is its setup. If it fails, the tests never start and the verdict is a failure | FR-004, FR-005, SC-002 |
| G4 | When a probe failed or no contract test exists, the judges' evidence ends with the rule: a failed probe is not by itself an issue; report one only when the diff fails a contract assertion | FR-009 |
| G5 | One paid check of G4: about 160 calls to the two judge models, about $0.50, stopped at $1 | T014 of tasks.md |
| G6 | When no stack is detected at merge, no task may have failed and at least one must have passed | FR-006 |
| G7 | Three evidence rows are corrected: the smoke-1 T3 example is removed, the reviewer's 22 rejections of 31 are added, and so are the 6 attempts that failed on assertions in contracts with only probes | Evidence |
| G8 | T304's file list grows by the files under "Source code" of the plan, and its Verify line gains `tests/test_toolchain_runners.py` and the slow QA tier | tasks-be.md, by the orchestrator (T016) |
| G9 | The benchmark's QA record keeps reading `pass` when no contract test exists and the QA judge raises no issue | FR-006 |
| G10 | Contract tests and commands judged by their own exit code share 10 minutes; probes share a second 10 minutes, and one probe gets at most 5 | FR-011 |
