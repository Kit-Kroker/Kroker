# Tasks Quality Checklist: Round 029 — collector verdict (tasks domain, pass 1)

**Created**: 2026-12-27 · **Artifact**: [tasks.md](../tasks.md) judged against [plan.md](../plan.md) (approved at pass 2, G1–G10) + [spec.md](../spec.md) (gate 1 approved) + research.md R1–R9 + data-model.md + quickstart.md · **Domain**: tasks
**Pass**: 1 · **Depth**: standard · **Audience/timing**: SPEC & PLAN REVIEWER, before implementation
**Method note**: `/speckit-checklist` with arguments fixed by `reviewer-brief-tasks-1.md`; clarifying questions skipped (scope pinned by the brief; non-interactive role). Prerequisite script is PowerShell-only on this host — FEATURE_DIR taken from the brief. No `before_checklist`/`after_checklist` hooks in `.specify/extensions.yml`. All code claims were checked at commit `7fa6f089` plus the untracked 029 artifacts. Fixture sources and the prototypes were read and run, not edited.

## Coverage & Traceability (brief item 1)

- [x] CHK001 — Does every FR and SC map to at least one task? [Traceability, tasks "Coverage"] — FR-001/005→T007/T008; FR-002/003/004→T005–T008; FR-006→T003/T004/T009/T010; FR-007→T005–T008; FR-008→T003/T004/T007/T008; FR-009→T011/T012/T014; FR-010→T007/T008/T013; FR-011→T007/T008; FR-012→T003/T004/T015; FR-013→T002/T007/T015; FR-014→T007/T008/T010/T012. SC-001/003→T007; SC-002→T007/T008; SC-004→T007 (must-pass set); SC-005→T015. 14/14 and 5/5
- [x] CHK002 — Does every design step map to a task? [Traceability, plan "Design"] — 1→T005/T006; 2→T005/T006; 3→T007/T008; 4→T003/T004/T011/T012; 5→T009–T012; 6→T007/T008. 6/6
- [x] CHK003 — Does every gate 2 row have a task? [Traceability, plan G1–G10] — G1→T005/T006; G2→T005–T008; G3→T007 (setup failure in the must-pass set); G4→T011/T012; G5→T014; G6→T009/T010; G7→T001; G8→T016; G9→T009/T010; G10→T007/T008. 10/10. The header's rule (refuse all but G5 → stop; refuse G5 → skip T014) and T015's "T014 if it runs" agree with the edges
- [x] CHK004 — Are the ten plan findings resolved in the plan or in a task? [Coverage, checklists/plan.md 1–10] — 1→G9, T009 (the QA record); 2→T009; 3→G10, T007 budgets; 4→T010 (fallback sentence); 5→G2 text; 6→T008 (delete the copy); 7→plan Complexity Tracking; 8→T005 (stand-ins), T015 (not tested), plan risk; 9→T002 (`source`), T015 (red run to `verification.md`); 10→data-model.md:24 (a `whole` command uses the contract budget) — and T007's budget tests should cover it → Finding 5
- [x] CHK005 — Is there no orphan task? [Coverage] — T001 to T016 each cite a ruling, a story or a requirement; T014 to T016 are paid check and close-out

## RED/GREEN Discipline (brief item 2)

- [x] CHK006 — Does every "must fail now" test fail at that point? [Consistency] — T003 (no `CommandResult`, `tests_outcome`, `tests_failed`, `QAInput.commands`): ImportError or AttributeError. T005 (no `runners.py`, `record_exit.py`). T007 after T004 and T006: `run_test_suite` still joins (T004, tasks.md:43), so the shapes, `pytest; true`, `||`, the pipe, the hanging probe, the heredoc pair, the leftover server and `npm test` beside passing tests all fail on the old rule; the slice-contract tests fail because no step sends `commands` yet. T009 after T008: readers still use `tests_passed`, so a probe-only attempt fails, `attempt_failure` stamps `tests`, `task_passed` reads the old field, the merge fallback is red on "passed + no contract test" (`merge/step.py:93`), and the analyst prints the old text
- [x] CHK007 — Does every "must pass now" test pass? [Consistency] — T007's guards (setup failure, crash, stop, one of two failing, output that claims a pass, a folder without a stack marker) all fail correctly under the joined line, so their `failed` expectation holds today. SC-002's "when the test fails, 34 already fail" is consistent with the join. The judge evidence guard (T011, byte for byte today) holds until T012 changes the rendering
- [~] CHK008 — Are T007's measured numbers checkable? [Clarity, tasks.md:65] — "21 of the 35 must fail now and 14 already pass; 34 already fail and one passes by mistake" is said to be measured with the prototype on today's rule. I could not reproduce them: joining the same 148 commands with `&&` and running them with the stand-ins of `sc002.py` gave 35 of 35 failing when only probes fail, and 35 of 35 passing when the test fails, in 0.3 s, which says my harness differs from the author's rather than that the numbers are wrong. The prototype folder holds the collector's measurement (`sc002.py`: 35 failed, 35 passed, 37 none) but no script for today's rule. The red expectation for SC-002 rests on these four numbers → Finding 2
- [x] CHK009 — Is every implementation task preceded by its test task, with a command to see red? [Clarity] — pairs T003→T004, T005→T006, T007→T008, T009→T010, T011→T012. Every test task names a "See red" command; T013 has no pair by design (it repairs tests of unchanged behaviour). T003's schema, stored-form and old-payload guards pass today and are not labelled as guards → Finding 6

## Ordering & Intermediate States (brief item 3)

- [x] CHK010 — Is every intermediate state safe? [Consistency] — Phase 2 changes no behaviour (T004 joins on purpose). After T008 and before T010, a contract without a test has `tests_passed=False`, so the attempt fails and the merge fallback blocks: safe, unusable, and named in the header (tasks.md:20) with "integrate T008 to T013 together". Between T008 and T012 the judges see the old JSON with `tests_passed: false` and may raise an issue — which fails the attempt, never passes it. Nothing in any window lets failing tests pass
- [x] CHK011 — Are red tests between phases named? [Consistency] — the slow tier of `tests/qa` is red from T008 until T013 (tasks.md:113) and is outside the default `addopts` (`pyproject.toml:158`), so T008's verify stays honest; the clause test and the reader tests are red from T008 until T010. T015's replay group is green throughout by design
- [x] CHK012 — Do `After` edges match the graph and the text? [Consistency, tasks.md:27-127, :131-136] — 15/15 edges agree with the diagram and with "In parallel" (tasks.md:138)
- [x] CHK013 — Do [P] tasks share no files with anything open beside them? [Consistency] — T001 (`spec.md`), T002 (`tests/qa/fixtures/`), T003 (`tests/qa/test_qa_report_outcome.py`), T005 (`tests/test_toolchain_runners.py`) are disjoint from each other. T004 (`qa/models.py`, `qa/activities.py`) is disjoint from T005 and T006 (`toolchain/`). T013 (`tests/qa/test_task_lint.py`) is disjoint from T009 to T012. One hidden coupling inside T008's own file set → Finding 4

## The Proofs (brief item 4)

- [x] CHK014 — Can T002's fixtures be built from the named sources? [Clarity, tasks.md:29-32] — yes. The two globs resolve to 8 + 1 plan files; read with the prototype's loader they hold 72 contracts, 148 commands, no contract without commands, and no command containing `/home/`. So "72 and 148" is the right verify, and "no local paths" costs no rewriting. `recorded_shapes.json` names its sources run by run. JSON keeps the scanner rule (tasks.md:22)
- [~] CHK015 — Can T014 be carried out as written within its limit? [Clarity, tasks.md:116] — the arithmetic is right (8 cases × 2 judges × 5 repeats × with and without = 160), `live` is an opted-in marker and the existing live tests skip on `SDLC_LIVE_TESTS`, and the command matches quickstart step 6. But "eight cases from the fixtures" cannot be built: T002's fixtures hold commands only, and a judge is given a diff, the contract's assertions and the report. No task extracts those from the recorded attempts → Finding 1
- [x] CHK016 — Can T015 be carried out as written? [Clarity, tasks.md:119-125] — yes. Four groups at once are allowed once each has its own `--basetemp` (root `AGENTS.md`); the replay group carries `-m "temporal or not temporal"`, which overrides the default filter; `tests/replay/test_pools_replay.py` and `tests/durability/test_wire_neutrality.py` exist; the clean-tree check is the right proof for "no fixture changed"

## Command & Path Exactness (brief item 5)

- [x] CHK017 — Do all paths resolve or are clearly new? [Clarity] — existing: every test file T007, T009, T011 and T013 name (checked one by one), `src/sdlc/workflows/task_host.py:96`, `qa.md` QA-1.3 and QA-1.4, `code.md` CODE-1.9, `merge.md:46` under MERGE-1.10, `docs/data-model/queues.md`, the source card `.workspace/tasks/2026-11-19-validator-artifacts-mask-green-tests.md`, `docs/roadmap/console.md:231`, `scripts/check_contracts.py`, `.importlinter`. New and named as such: `collector.py`, `runners.py`, `record_exit.py`, `test_collector_verdict.py`, `test_qa_report_outcome.py`, `test_toolchain_runners.py`, `test_judge_probe_live.py`, `verification.md`
- [x] CHK018 — Is every file in the plan's "Source code" list owned by a task? [Coverage] — models, activities, collector → T004/T008/T012; toolchain → T006; `code/step.py`, `qa/step.py`, `task_host.py` → T008; `attempt_failure.py`, `merge/step.py`, `analyze/step.py` → T010; `review/step.py` → T012; `qa.md`, `qa/AGENTS.md`, `queues.md` → T008; `code.md`, `merge.md` → T010; tests → T007, T009, T011, T013. All owned
- [x] CHK019 — Are the task commands runnable under the default tier? [Clarity] — none of the files in a "See red" or "Verify" line carries `slow` or `temporal`, except `tests/qa/test_task_lint.py`, which T013 runs with `-m slow` and T015 separately. T008's statement about `merge/scoping.py:22` is true: it imports `_diagnostic_slice` and `_stopped_early` from `qa/activities.py`, so they must stay importable there. T003's lint monkeypatch pattern exists (`test_task_lint.py:51`)
- [~] CHK020 — Is T010's verify checkable? [Clarity, tasks.md:94] — the grep is over `src/sdlc`, which includes `qa/AGENTS.md:14` and `qa.md:24`, where `qa_raw.tests_passed` is prose; "finds no decision" asks for a judgement, not a result → Finding 3

## Findings

No blocker.

1. **Major — T014's cases have no source (tasks.md:116).** The judges need a diff, the contract's assertions and a report with a failed probe or "no contract test". T002's fixtures hold `test_commands` only. Add to T014 (or to T002) the extraction: which recorded attempts, from which run folders, and in what file — or say that the eight cases are built by hand from the fixtures with a stand-in diff, and label them as constructed.
2. **Major — T007's four measured numbers cannot be checked (tasks.md:65).** The red expectation for SC-002 is "21 of 35 fail now", and I could not reproduce it (CHK008). Name the script that measured today's rule and keep it beside the prototype or in the fixture folder, so the red run recorded in `verification.md` can be re-read. If the numbers move when it is kept, fix the line.
3. **Minor — T010's verify greps prose as well as code (tasks.md:94).** Restrict it to decisions: `grep -rn "qa_raw.tests_passed\|r.qa.tests_passed" src/sdlc --include=*.py`, and say that the two documentation hits are rewritten in T008.
4. **Minor — `tests/test_stack_contract.py` must be re-pointed before T008 deletes the join (tasks.md:67, :73).** The file imports `_contract_shell_cmd` and `DEFAULT_TEST_CMD` from `workflows/task_host.py` (`:5-10`). T007 edits it and T008 deletes the function, so T008's verify would fail on the import unless T007 also moves the import to `code/step.py`, as research R8 says. Write it into T007.
5. **Minor — the `whole` budget has no test (tasks.md:64; data-model.md:24).** Plan finding 10 was settled in the data model: a `whole` command uses the contract budget. T007's budget tests should include a no-marker folder whose commands share one budget, and a mixed contract where a hanging foreign runner cannot starve the contract test.
6. **Minor — three guards in T003 pass today and are not labelled (tasks.md:38-41).** The unchanged schema, the byte-identical stored form and the old payload loading are guards, as T007 labels its own. Mark them, so the red run is not overstated.
7. **Minor — T016 has no verify and no home for its edits (tasks.md:126).** It changes `.specify/specs/027-p7-console/tasks-be.md`, which this branch may not carry, so it runs after integration under the orchestrator's hand. Give it a checkable line (for example the extended T304 `Files` and `Verify` lines, and `[x]` on Q2 at `docs/roadmap/console.md:231`), and name who makes that commit.
8. **Minor — T001's verify is right but narrow (tasks.md:28).** Both halves hold today (`## Gate 2` absent, "broke a route rule" present once) and flip after. Add one grep per large ruling, for example `no contract test` beside FR-006's merge sentence (G6) and the two budgets under FR-011 (G10), so a partially applied task cannot verify.

## Metrics

- Checklist items: 20 — pass 16, partial 4 (CHK004 note, CHK008, CHK015, CHK020), fail 0
- FRs 14/14 · SCs 5/5 · design steps 6/6 · gate 2 rows 10/10 · plan findings 10/10 · orphan tasks 0
- RED→GREEN pairs 5 · After edges 15/15 matching · [P] tasks 4, file sets disjoint
- Spot-checks: 17 claim groups — 15 ✅, 0 ❌, 2 not verified (T007's numbers on today's rule; T014's case source does not exist)
- Blockers: 0 · major: 2 · minor: 6

VERDICT: fixes-needed

# Pass 2

**Date**: 2026-12-27 · **Input**: `tasks.md` revision 2 per `reviewer-brief-tasks-2.md`, read at commit `7fa6f089` plus the untracked 029 artifacts. Each pass-1 finding was checked against the new text, then the revision was read whole for problems the fixes introduced. Pass-1 spot-checks that revision 2 did not touch are not repeated.

## Pass-1 disposition

- [x] CHK021 — Finding 1 (T014's cases had no source) fixed? [Clarity, tasks.md:115-118] — yes. The four sound cases name their task branches, and all four exist: `todo-api-greenfield` run `1795026442-a5bc19` has `T1` and `T3` (and `T2`, `T4` to `T7`, `integration`); `deveval-readtime` run `264986` has `readtime-07` and run `358791` has `T1`. The diff rule (task branch against the last merge before it, or `main`), the source of the assertions (the plans T002 names), the four constructed controls, the folder outside the repository and the skip without its variable are all stated. One provenance point remains → new finding 9
- [x] CHK022 — Finding 2 (T007's numbers were not checkable) fixed? [Clarity, tasks.md:64] — yes, and the numbers are right. `today.py`, run from its own folder, prints `{'red': 34 failed, 1 passed; 'green': 21 failed, 14 passed; 'none': 37}`, and names `358791` T12 as the one that passes by mistake. The task no longer leans on the counts: the list of failing contracts from the test's own red run is the record and goes to `verification.md`. My pass-1 harness was the faulty one
- [x] CHK023 — Finding 3 (T010's verify grepped prose) fixed? [Clarity, tasks.md:93] — yes: `--include=*.py`, negated, extended regex. The seven decision sites are the only Python hits today (`code/step.py:749, 805, 894-897`, `attempt_failure.py:88`, `qa/step.py:88`, `merge/step.py:93`, `analyze/step.py:169`), and the task says comments and docstrings change too
- [x] CHK024 — Finding 4 (`test_stack_contract.py` re-point) fixed? [Consistency, tasks.md:66, :72] — yes: T007 moves the import of the join and `DEFAULT_TEST_CMD` to `code/step.py` (which defines both, `:76` and `:104`) before T008 deletes the copy. Order is right: T007 precedes T008, so T008's verify finds the file importing a live symbol
- [x] CHK025 — Finding 5 (the `whole` budget had no test) fixed? [Coverage, data-model.md:24] — yes: T007 adds a folder without a stack marker whose commands share one budget, and a hanging `npm test` placed after the contract test, which must not change that test's result (tasks.md:63)
- [x] CHK026 — Finding 6 (unlabelled guards in T003) fixed? [Clarity, tasks.md:39-40] — yes: the schema and stored-form guards are marked "must pass now and stay green" and pinned as literal text. The old-payload case moved to the failing set, with a reason: it now asserts empty `commands`, which does not exist before T004
- [x] CHK027 — Finding 7 (T016 had no verify) fixed? [Clarity, tasks.md:128-129] — yes: the orchestrator commits it on its own branch after integration, and the verify greps for `test_toolchain_runners.py` in T304's file list, a ticked T304 and a ticked Q2. All three fail today and pass after. `docs/roadmap/console.md:231` has the `- [ ] **Q2` form the third grep expects
- [x] CHK028 — Finding 8 (T001's verify was narrow) fixed? [Clarity, tasks.md:28] — yes: ten `G` rows in a `## Gate 2` section, the T3 phrase gone, and eight FR lines that name their ruling. Checkable, and it catches a partial apply

## Revision-2 regression scan

- [x] CHK029 — Edges, [P] sets and ordering intact? [Consistency] — the 15 `After` edges and the diagram are unchanged; T001, T002, T003, T005 still own disjoint files; T014's new source folder is outside the repository; the "integrate T008 to T013 together" window is unchanged
- [x] CHK030 — Did the fixes add work to a task whose files overlap an open [P] task? [Consistency] — no. T007 gained two budget tests and an import change, both inside files it already owned; T003's change is inside its own file; T014's additions are all in its own new file and an external folder
- [~] CHK031 — Is T014's "shape 2 on smoke-1 T1" consistent with the spec? [Consistency, tasks.md:116; spec "The five recorded shapes"] — not quite. The spec's shape 2 is smoke-2 T1 (`anyio.__version__`), and the second smoke run exists beside the first (`todo-api-greenfield-1795032560-32ae46`), so the original diff is available. Pairing the reconstructed shape-2 probe with smoke-1 T1's diff is a constructed case by the task's own rule (controls are labelled `constructed`; this is not) → Finding 9

## Pass 2 findings (non-blocking)

9. **Minor — one T014 case is constructed but not labelled (tasks.md:116).** "T1 of smoke-1 gets the reconstructed probe of shape 2" combines a diff from one run with a probe from another (spec: shape 2 is smoke-2 T1). Either use smoke-2 T1's own branch in run `1795032560-32ae46`, or label the case `constructed` like the controls, so `verification.md` does not present it as a recorded one.
10. **Minor — T001's second grep contains a literal ellipsis (tasks.md:28).** `…/spec.md` is a placeholder in a command meant to be run. Write the path out, as the first grep does.

## Pass 2 metrics

- Pass-1 findings fixed: 8/8 · regression: none · new findings: 2, both minor
- FRs 14/14 · SCs 5/5 · design steps 6/6 · gate 2 rows 10/10 · After edges 15/15 · [P] sets disjoint
- Rev-2 spot-checks: 8 claim groups — 7 ✅, 0 ❌, 1 with a labelling gap (the shape-2 pairing): `today.py` counts, four task branches, the second smoke run, both symbols in `code/step.py`, the seven Python hits, the Q2 line, T016's three greps, T001's two counts
- BLOCKING gaps: 0 · major: 0 · non-blocking: 2

VERDICT: approve
