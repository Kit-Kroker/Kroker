# Implementation Plan: Memory benefit measured (Q3)

**Branch**: `030-memory-benefit` | **Date**: 2026-12-28 | **Spec**: [spec.md](spec.md) (gate 1 approved 2026-12-27)

**Status**: Reviewer approved in pass 2 ([checklist](checklists/plan.md)), all five findings folded in; waiting for gate 2

## Summary

Three parts, in this order:

1. **The instrument (T305).** The success-criteria report shows how many questions each run asked, and compares memory on with memory off. It reads stored data only.
2. **The storage fix (new task, card `2026-12-27-store-clarify-qa-in-memory`).** Answers a person gave to clarify questions are stored in memory, and the clarifier gets them back in the next run on the same repository.
3. **The measurement (T306).** Two paid trial runs, then one paid round of 10 runs with memory and 10 without.

Decisions and evidence: [research.md](research.md). Exact rules: [data-model.md](data-model.md). How to check it: [quickstart.md](quickstart.md).

## Decisions for gate 2

Each row changes or adds to the text approved at gate 1. If gate 2 accepts them, task T001 applies them to `spec.md`.

| # | Decision | Why the owner must rule |
|---|---|---|
| **G1** | Kroker stores one memory item per question that a person answered, marked with the repository. It stores nothing when the clarify gate is off, because then the clarifier's own guess would come back as a decision. It also stores nothing when the run names no repository | All projects share one memory store today. Without the mark, one project's answers would reach another. The card does not settle either point |
| **G2** | When the run names a repository, the clarifier receives up to 40 stored answers, newest first. It no longer receives the old requirements summaries | This changes the product for every run with memory on, not only the benchmark. With today's limit of ten items, answers would be crowded out after one or two runs |
| **G3** | Only the first memory-on run is left out of the comparison. Runs 2 to 10 all count, even if one recalled nothing. A second line without such runs is shown beside it | The approved plan compares "warm" runs only. Removing runs after seeing them can bias the result, and a real user also gets the runs where recall fails |
| **G4** | The chance of seeing a real drop of two questions is restated as 8 to 9 in 10 if runs vary as in round 027, and about 6 in 10 if they vary more | The approved text says 9 in 10, calculated for 10 against 10 runs. The comparison is 9 against 10, and the variation is known from only seven runs |
| **G5** | The two readers label the questions of all 20 runs, about 170, without seeing the run, its order or whether memory was on. They name the subjects of each question, and the repeats are then calculated | The approved plan covers memory-on runs only, fewer than 100 questions. Readers who know the run is a late memory-on run expect fewer repeats |
| **G6** | Two trial runs come first, in a memory store of their own, and count against the $15. The round then starts with another empty store. If the second run receives the stored answers but still asks about more than half of those subjects, the round does not start and the owner decides | One trial from an empty store has nothing to recall. The clarifier has no instruction to use what it recalls, so a correct fix may still have no effect. This finds out for about $1 instead of $12 |
| **G7** | The trial replaces the smoke run that `docs/operations/fleet-runs.md` requires. The request before T306 names 22 runs and the `--skip-smoke` flag | A run that stops at the architecture gate cannot pass the smoke check. The manual asks for a fresh owner go for both points |
| **G8** | `verification.md` must state fixed limits: the result covers the same idea repeated on one case with one model. It says nothing about different features, a store filled by many features, code quality or total cost, and does not show that SC-4 holds in real use | A positive result here could otherwise be quoted on the Recall screen as a general benefit |
| **G9** | The file lists of T305 and of the new task are those under "Source code" | Gate 1 approved `sc_render.py` and `fleet-runs.md` for T305. The new task has no list yet |

## Technical Context

**Language/Version**: Python 3.13

**Primary Dependencies**: Temporal Python SDK, Pydantic, httpx, all present. No new dependency

**Storage**: the existing memory store. New items, no schema change. Nothing is migrated

**Testing**: pytest; the `temporal` marker for replay and the two-run test. Everything before T306 is free

**Target Platform**: the existing workers on Linux

**Project Type**: engine library and its benchmark report

**Performance Goals**: storing answers adds at most the time of the slowest single item, because they are sent together

**Constraints**: replay-safe for runs in flight; with memory off nothing changes, not even one byte of a prompt; `tests/test_benchmark_sc_rollup.py` has 972 of 1000 lines, so new tests go to a new file

**Scale/Scope**: two new modules, about ten changed source files with their tests and documents, one paid round

## Constitution Check

| Principle | Result | Note |
|---|---|---|
| I. Contract First | Pass | No HTTP, MCP or frozen data contract changes. No new activity, so `queues.md` keeps its rows |
| II. Plane Boundary | Pass | Data plane only. Answers are customer content and stay in the memory store. The existing scrub runs first |
| III. Agents Never Judge | Pass | Only a person's answers are stored (G1). People label the repeats, code calculates them |
| IV. Deterministic Engine | Pass | New commands are behind `workflow.patched`, taken only when there is an answer to store. A history recorded before the change replays |
| V. Every Action Has a Principal | Pass with a limit | The answer signal does not say who sent it. The item therefore claims only that an answer was given, and carries the run id. In the round the sender is the attendant script |
| VI. Safety Never Paid | Pass | Core only |
| VII. Measured Before Trusted | Pass | Tests first. The benefit is claimed only from the round. Two limits in the storage fix are judgements, and the trial checks them |
| VIII. Repository Hygiene | Pass | Clauses, `AGENTS.md` and operations documents change in the same diff |

Checked before research and again after design. No violation, so Complexity Tracking is empty.

## Design

### Part 1: the instrument

1. **Groups** (`sc_rollup.py`). Runs are grouped by case, arm and clarifier model. Each group holds its series, both sides, the difference and its commits. The rules are in data-model §1.
2. **Rendering** (`sc_render.py`). One series table and one comparison line per group in Markdown and HTML. JSON follows from the model.
3. **The old row.** `SC-4` and `sc4_series` keep their values. Only the note grows by one sentence.

### Part 2: the storage fix

4. **What to store** (`stages/clarify/answers.py`, new, pure). It builds the items from the questions and the dict that `ask_and_wait` returned. That dict holds only submitted answers.
5. **Repository key** (`memory/repo_key.py`, new, pure). A short hash of the cleaned repository address, so that no address or credential becomes a tag.
6. **Writing** (`clarify/step.py`, after `ctx.record`). The items are sent together, in question order, behind the marker `030-clarify-answers`.
7. **Reading** (`clarify/step.py`, `hindsight_client.py`, `fake.py`). The recall asks for this kind and this repository. The limit and order for this kind live in one place, so both memory backends behave the same.

### Part 3: the measurement

8. **Tools outside the repository**, in `kroker-fleet-runs-030-evidence/tooling/` as in round 027: attendant, check after each run, blinded export for the readers, analysis. They are tested on round 027 data before the freeze.
9. **An isolated round.** A second Hindsight container, with one new volume for the trial and another for the round, and a new runs directory. The workers keep the calibration ledger in that directory (research R8). This matters because each rejected architecture gate writes a sample that says "the confidence was wrong". Twenty of them in the shared ledger would damage the gate calibration of feature 028.
10. **Protocol**: research R7 to R10.

## Project Structure

### Documentation

```text
.specify/specs/030-memory-benefit/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md
├── consults/      # briefs and answers from advisor and skeptic
├── checklists/    # requirements, then the reviewer's plan and tasks checklists
├── tasks.md       # from /speckit-tasks
└── verification.md  # written at the end of parts 1 and 2, completed by T306
```

There is no `contracts/` folder: the feature exposes no new external interface.

### Source code

```text
# T305, the instrument
src/sdlc/benchmarks/sc_rollup.py
src/sdlc/benchmarks/sc_render.py                # approved at gate 1
docs/operations/fleet-runs.md                   # approved at gate 1
tests/test_benchmark_sc4_series.py              # new, named by T305

# The new task, the storage fix
src/sdlc/stages/clarify/answers.py              # new
src/sdlc/stages/clarify/step.py
src/sdlc/memory/repo_key.py                     # new
src/sdlc/memory/{models,fake,hindsight_client}.py
src/sdlc/stages/clarify/{clarify.md,AGENTS.md}, ARCHITECTURE.md
tests/clarify/test_clarify_answers.py           # new
tests/test_memory_repo_key.py                   # new
tests/{test_memory_fake,test_hindsight_recall,test_hindsight_retain}.py
tests/graph_workflow/test_clarify_answers_e2e.py  # new, temporal
tests/replay/test_pre030_replay.py, tests/replay/fixtures/pre030/  # new
tests/replay/memory_answers.py                  # new, the scenario of the frozen anchor
tests/replay/AGENTS.md                          # rule 1 names the new folder
tests/replay/test_graph_golden.py               # one pinned key

# T306, the measurement
.specify/specs/030-memory-benefit/verification.md
```

**Structure Decision**: the clarify stage owns both writing and reading this kind of item. What the memory package adds is generic: a kind, a tag and a limit per kind.

## Traceability

| Requirement | Design | Proved by |
|---|---|---|
| FR-001, 003, 004, 005 | 1 | series, grouping, floor and difference tests; the seven counts of round 027 |
| FR-002 | 1 | zero questions, ended before clarify, no summary |
| FR-006, 007 | 2, 3 | note tests; the untouched tests in `test_benchmark_sc_rollup.py` |
| FR-008 | 2 | one test per format |
| FR-009 | 1 | a summary without the newer fields loads; no file outside the T305 list changes |
| FR-010 | 2 | `fleet-runs.md` in the same diff |
| Storage precondition | 4 to 7 | the two-run test with the fake memory, then the trial |
| FR-011, 012, 013 | 8 to 10 | the frozen protocol, the owner's go, `verification.md` |
| SC-001 to SC-005 | 1 to 3 | quickstart step 2 on the stored round 027 runs |
| SC-006 | 10 | `verification.md` |

## Risks accepted

- **The fix may have no effect.** The clarifier sees the answers under "Relevant memory:" with no instruction to use them. G6 finds this early. Changing the prompt stays out of scope.
- **Hindsight rewrites what it stores.** A model extracts facts from each item and can lose detail. Only the trial shows how well this works. If it damages the answers, Hindsight's `verbatim` extraction mode is the fallback. That needs a bank setting Kroker does not write today, so it would be new work for the owner to decide.
- **An answer can be lost silently.** Extraction happens after the run moves on, and failed six times in round 027. The round checks this from outside after each run. Normal use has no such check.
- **A wrong or outdated answer comes back too.** Both the old and the new answer are returned with their dates. No rule picks one.
- **The repository mark is not a security boundary.** Two projects at the same local path share answers, and one repository reached by both SSH and HTTPS counts as two. One store per repository (T610) replaces it.
- **One memory store means one learning history.** Ten memory-on runs build on each other. The result describes this one history, not memory in general.
- **Hindsight's own model costs are not measured by Kroker.** They are outside the $15 count and are reported from the provider if it shows them.
