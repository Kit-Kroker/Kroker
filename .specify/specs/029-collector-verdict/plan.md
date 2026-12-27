# Implementation Plan: Collector verdict from the contract test (Q2)

**Branch**: `029-collector-verdict` | **Date**: 2026-12-27 | **Spec**: [spec.md](spec.md) (gate 1 approved 2026-12-27)

**Status**: Reviewer approved in pass 2 ([checklist](checklists/plan.md)), all ten findings folded in; waiting for gate 2

## Summary

The QA stage will run each contract command separately. A small recorder in front of the test runner logs the runner's real exit code, and only that decides the tests verdict. All other results are reported as diagnostics. A contract without a test gives a third result, "no contract test".

Decisions and evidence: [research.md](research.md). Exact rules: [data-model.md](data-model.md). How to check it: [quickstart.md](quickstart.md).

## Decisions for gate 2

The approved spec is not edited yet. If gate 2 accepts these, task T001 applies them to `spec.md`.

| # | Decision | Why the owner must rule |
|---|---|---|
| **G1** | Kroker inserts a recorder in front of the test runner. The rest of the command is unchanged, and the report shows the original text. | FR-001 says a command runs "exactly as the contract states it" |
| **G2** | If Kroker sees a test runner it cannot attach to (`bash -c "pytest"`), or one of another stack (`npm test` in a Python repository), that command's own exit code decides, as today. | Under the approved text such a command is a probe, so its failing tests would read "no contract test". This is stricter than the approved text. `make test` stays a probe, as ruled at gate 1. A repository with no stack marker yet, such as an empty first task, stays fully strict as approved (FR-007), so a faulty probe still fails there |
| **G3** | Everything before the runner in the same command is its setup. If it fails, the tests never start and the verdict is a failure. | Three recorded contracts run a linter or compiler there (`ruff check … && pytest`), so a lint finding still fails the tests verdict. In SC-002, "every probe fails" excludes these steps |
| **G4** | When a probe failed or no contract test exists, the judges' evidence ends with a rule: a failed probe is not by itself an issue; report one only when the diff fails an assertion. | Gate 1 approved a label. This also tells the judges what to do. Without it the fix may only move the failure: in all 31 failed 027 attempts the QA judge raised an issue, even when it called the probe harmless. The roles' `instructions.md` stay unchanged |
| **G5** | One small paid check of G4: about 160 calls to the two judge models on recorded cases, with and without the rule. Expected about $0.50, stopped at $1. | Paid runs need the owner's yes. If refused, the effect of G4 is recorded as not measured until the next fleet run |
| **G6** | When no stack is detected at merge, the task results are the only test evidence. There, no task may have failed and at least one must have passed. | FR-006 says "no contract test" must not block a merge by itself. If every task has that result, this rule does block it. It applies only when the stack marker was present in the tasks and is gone at merge, or after an escalation |
| **G7** | Three evidence rows of the spec are corrected: the smoke-1 T3 example is removed, the reviewer's 22 rejections out of 31 are added, and so are the 6 attempts that failed on assertions in contracts with only probes. | The T3 probe contradicts itself, so it did not find a real defect (research R9). The row was wrong when gate 1 was approved. The ruling it supports, that judges see failed probes, still has one clear example |
| **G8** | T304's file list grows by the files under "Source code" below, and its Verify line gains `tests/test_toolchain_runners.py` and the slow QA tier. | Gate 1 approved `code/step.py` and `qa/step.py` only |
| **G9** | The benchmark's QA record keeps reading `pass` when no contract test exists and the QA judge raises no issue. | FR-006 says the result "MUST NOT be recorded as a pass". That holds for the tests outcome. This record states whether the QA stage let the attempt through. The alternative, `not_evaluated`, would drop the judge's result from every aggregate and leave the task out of the "tasks passed QA" count (`benchmarks/models.py:581-589`) |
| **G10** | Time: contract tests, and commands judged by their own exit code (G2), share 10 minutes, as the whole chain does today. Probes get a second 10 minutes, and one probe at most 5. | The worst case per attempt rises from 10 to 20 minutes. No probe durations were ever recorded, so the 5 minutes is a judgement. The next fleet run should measure it |

## Technical Context

**Language/Version**: Python 3.13 or later

**Primary Dependencies**: Temporal Python SDK, Pydantic. No new dependency

**Storage**: none

**Testing**: pytest; the `temporal` and `slow` markers; `live` for G5

**Target Platform**: the existing workers. Linux is tested. Windows is not, and leftover processes survive there, as today

**Project Type**: engine library

**Performance Goals**: none. The recorder adds one short Python start per test runner

**Constraints**: replay-safe for runs in flight; `code/step.py` has 990 of 1000 lines; the QA agent's output schema must not change

**Scale/Scope**: three new modules, seven changed source files and their tests

## Constitution Check

| Principle | Result | Note |
|---|---|---|
| I. Contract First | Pass | No HTTP, MCP or frozen data contract changes. The `queues.md` line anchors are maintenance |
| II. Plane Boundary | Pass | Data plane only |
| III. Agents Never Judge | Recorded departure | The verdict stays with code. For "no contract test" the principle asks for a person; see Complexity Tracking |
| IV. Deterministic Engine | Pass | All execution stays inside one existing activity. No new command, so no patch marker |
| V. Every Action Has a Principal | Pass | No new write path |
| VI. Safety Never Paid | Pass | Core only |
| VII. Measured Before Trusted | Pass | Tests first. "No contract test" is never recorded as a pass. The judges' behaviour is measured (G5) or recorded as not measured. The probe time limit is not measured (G10) |
| VIII. Repository Hygiene | Pass | Clauses and `AGENTS.md` change in the same diff. New code goes to new modules |

Checked before research and again after design.

## Complexity Tracking

| Violation | Why needed | Simpler alternative rejected because |
|---|---|---|
| Principle III: when no check can decide, a person decides. Here the QA judge and the reviewer decide until merge | 37 of 72 recorded contracts have no contract test. The owner ruled this at gate 1 (question 1) | Asking a person would stop about half of all tasks |

## Design

1. **Recogniser** (`toolchain/runners.py`, new, pure). It sorts a command into `test`, `whole` or `probe` and returns the positions of its runners.
2. **Recorder** (`toolchain/record_exit.py`, new). A script run by path with `python -I`. It logs start and exit to a file outside the worktree and returns the runner's exit code.
3. **Collector** (`stages/qa/collector.py`, new). It runs the commands in order, each from the task root and in its own process group, with the two time budgets of research R6. It then applies the result tables. `run_test_suite` keeps the environment setup and the lint, and calls the collector in between.
4. **Report** (`stages/qa/models.py`). `tests_outcome`, `commands`, the `tests_failed` property, the validator, and one method that renders the evidence for the judges.
5. **Readers**. The code, QA, merge and analyze stages use `tests_failed` or the outcome. The QA and review stages use the rendered evidence.
6. **Input** (`code/step.py`, `qa/step.py`). They send `commands` and keep sending the joined `test_cmd`.

## Project Structure

### Documentation

```text
.specify/specs/029-collector-verdict/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md
├── consults/     # briefs and answers from advisor and skeptic
├── checklists/   # requirements, then the reviewer's plan and tasks checklists
└── tasks.md      # from /speckit-tasks
```

There is no `contracts/` folder: the feature exposes no new external interface.

### Source code

```text
src/sdlc/stages/qa/activities.py                     # in T304's list
src/sdlc/toolchain/{runners,record_exit}.py          # new, in T304's list
src/sdlc/stages/{code,qa}/step.py                    # approved at gate 1
src/sdlc/stages/qa/collector.py                      # new, added (G8)
src/sdlc/stages/qa/models.py                         # added (G8)
src/sdlc/stages/code/attempt_failure.py              # added (G8)
src/sdlc/stages/{merge,analyze,review}/step.py       # added (G8): readers
src/sdlc/workflows/task_host.py                      # added (G8): delete the unused copy of the join

tests/qa/test_collector_verdict.py, tests/qa/fixtures/   # new, named by T304
tests/test_toolchain_runners.py                      # new
tests/qa/test_judge_probe_live.py                    # new, only with G5
tests/qa/{test_task_lint,test_qa_stage_judging}.py, tests/test_stack_contract.py
tests/test_attempt_failure.py, tests/test_fix_loop_feedback.py
tests/{code,merge,analyze,review}/                   # reader tests

src/sdlc/stages/qa/{qa.md,AGENTS.md}
src/sdlc/stages/code/code.md, src/sdlc/stages/merge/merge.md   # CODE-1.9; MERGE-1.10 says the fallback "is unchanged"
docs/data-model/queues.md
```

**Structure Decision**: recognising runners is toolchain knowledge, running commands belongs to the QA stage, and the meaning of a verdict lives on the report, so other stages read a property and call nothing.

## Traceability

| Requirement | Design | Proved by |
|---|---|---|
| FR-001 | 3 | heredoc, directory and "later commands still run" tests |
| FR-002, 003, 004 | 1, 2, 3 | result table tests: `;`, `\|\|`, pipe, setup failure, crash, stop, two runners, misleading output |
| FR-005 | 3 | failing, hanging and server-starting probes; a failure or hang after the runner |
| FR-006 | 3, 4, 5 | outcome tests and one test per reader (G6 for merge) |
| FR-007 | 1 | recogniser table, a folder without a stack, `npm test` in a Python repository (G2). `go test`, `tox` and `nox` are tested with stand-in programs; the real tools are recorded as not tested |
| FR-008 | 4 | report tests, including the size limits |
| FR-009 | 4, 5 | evidence and retry text tests; G5 |
| FR-010 | 3 | existing lint, stopped-early and no-tests tests |
| FR-011 | 3 | budget tests with short limits |
| FR-012 | 4, 6 | replay suite with no fixture changed; an old report and an old input still load |
| FR-013 | all | `test_collector_verdict.py`. Every fixture has a `source` field, `verbatim` or `reconstructed`. The red run goes to `verification.md` |
| FR-014 | all | documents and tests in the same diff |
| SC-001, 003, 004 | 1 to 4 | `test_collector_verdict.py` |
| SC-002 | 1 to 3 | the 72 recorded contracts as a fixture, with stubbed programs |
| SC-005 | 6 | replay suite and wire fixture |

## Risks accepted

- **Weaker check for about half of the tasks.** A failed probe in a contract without a test no longer stops the attempt by itself. Six 027 attempts failed that way on assertions that may have been real. Gate 1 accepted this (question 1).
- **Unusual shell forms fail.** `pytest | head -1`, or a runner in both branches of an `if`, fails with a reason (research R1).
- **A faulty probe on an empty first task** still fails the attempt, because no stack is detected (G2). How often this happens is not known.
- **Shared shell state.** A command that relies on an earlier `cd` or `export` stops working. None of the 72 contracts does, but the planner's instructions only mention installs, not directories or variables. Changing them is out of scope.
- **A stopped probe can leave files moved**, for example `mv samples samples.bak`. A later test can then fail. A softer stop signal first was considered; plain shell commands rarely handle it, so it would add a delay for little gain.
- **A test module that ends the process with exit code 0** reads as passed, as today.
- **The judges may still raise issues about failed probes.** G4 reduces this; G5 would show by how much.
