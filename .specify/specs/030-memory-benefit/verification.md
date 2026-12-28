# Verification: Memory benefit measured (Q3)

Started at T006 (T305's close-out); completed by T020 after the paid
round. Success criteria: [spec.md](spec.md).

## SC-001 to SC-005 (T006, 2026-12-28)

Method: quickstart step 2, run twice against the stored round 027
directory, read-only - before any code change (T002's baseline) and
after T003/T005. The two outputs are reproduced in full below.

- **SC-001** PASS - the series shows the seven counts in start order:
  memory on 6, 6, 7, 9, 8 (positions on#1 to on#5), memory off 8, 10
  (off#1, off#2). No new run was needed.
- **SC-002** PASS - the comparison reads `on: n=5 mean 7.20 median
  7.00; off: n=2 mean n/a median n/a; difference n/a: fewer than 5
  runs on a side`.
- **SC-003** PASS - all seven scored runs appear in the series; none is
  unmeasured; the quarantined fourth attempt stays outside the scored
  selection exactly as before.
- **SC-004** PASS - the diff between the two outputs touches only the
  new questions section and the SC-4 note (the sentence T005 adds).
  Every rate, the old SC-4 series, the companions, the tier and the
  roots line are byte-identical.
- **SC-005** PASS - from the report alone a reader can tell which runs
  had memory on (the on#/off# marks), how many questions each asked,
  and that a comparison is not possible at n=2.

### The failing-first record

- T002 (RED before T003): `pytest
  tests/test_benchmark_sc4_series.py -q` - **19 failed, 1 passed**.
  The failures were `AttributeError: 'SCRollup' object has no attribute
  'question_groups'` (and `questions_unmeasured`); the passing test is
  the guard: a stored SCRollup JSON without the new fields still loads.
- T004 (RED before T005): same command - **32 failed, 31 passed**.
  The 32 failures were the rendering assertions (the renderers did not
  emit the questions section yet); the 31 passes are the T002 tests on
  the data layer landed by T003 plus the data-level pins.
- After T005: **63 passed** in `tests/test_benchmark_sc4_series.py`;
  `tests/test_benchmark_sc_rollup.py` passes unchanged (SC-004's
  guard).

### Output before the change (T002 baseline)

```


## Success criteria

7 of 7 runs left a run summary
records: /home/maksim/work/kroker-fleet-runs-027/benchmarks (explicit); summaries: /home/maksim/work/kroker-fleet-runs-027/pipeline (explicit); 7 of 7 scored runs summarized; no-summary: none; smoke excluded: none

Rates below n=5 render n/a rather than a percentage.

| criterion | measure | rate | n | target | |
|---|---|---|---|---|---|
| SC-1 | runs reaching the merge gate with no unplanned escalation | 0.00 | n=7 | >=0.80 | CI95 [0.00, 0.41] |
| SC-1-strict | runs reaching the merge gate unattended (025 rule) | 0.00 | n=7 | >=0.80 |  |
| SC-2 | median operator minutes per shipped run | 1.22 | n=5 | <=15 min |  |
| SC-2-all | median operator minutes per scored run | 1.12 | n=7 | <=15 min |  |
| SC-3 | fix loops that resolved | 0.62 | n=26 | >=0.70 |  |
| SC-3-non-lint | SC-3-non-lint loops that resolved | 0.38 | n=16 | >=0.70 |  |
| SC-3-lint | SC-3-lint loops that resolved | 1.00 | n=10 | >=0.70 |  |
| SC-4 | clarifications a human had to answer | 1.00 | n=7 | <0.10 by run 10 | PROXY |
| SC-6 | soft gates a human decided | 1.00 | n=34 | <0.05 |  |
| SC-6-advisory | soft gates with waved advisory checks | 0.15 | n=34 | <0.05 |  |

SC-4 series (human-answered fraction, by run order):

- 0: bench-deveval-readtime-1795129158-432162/deveval-readtime#opencode#zai-coding-plan-glm-5.3 1.00
- 1: bench-deveval-readtime-1795134695-b884e8/deveval-readtime#opencode#zai-coding-plan-glm-5.3 1.00
- 2: bench-deveval-readtime-1795141018-e3bc19/deveval-readtime#opencode#zai-coding-plan-glm-5.3 1.00
- 3: bench-deveval-readtime-1795162442-264986/deveval-readtime#opencode#zai-coding-plan-glm-5.3 1.00
- 4: bench-deveval-readtime-1795173338-8bc4bd/deveval-readtime#opencode#zai-coding-plan-glm-5.3 1.00
- 5: bench-deveval-readtime-1795215107-358791/deveval-readtime#opencode#zai-coding-plan-glm-5.3 1.00
- 6: bench-deveval-readtime-1795227148-689c9e/deveval-readtime#opencode#zai-coding-plan-glm-5.3 1.00

Definitions:

- **SC-1**: reached = outcome in deployed/merged-not-deployed/rejected:merge; planned gates = STAGE_GATES {architecture, clarify, deploy, merge, plan, research} (this fleet: 24 planned gates); steering = a planned gate a person decided with anything but approve; unplanned = any other gate a non-policy decider answered, or a SOFT gate a person answered
- **SC-1-strict**: no human-decided gate before the merge gate, planned or not
- **SC-2**: median engaged operator minutes per shipped run; engaged caps at 600 s (10 min) per interaction; 0 zero-interaction runs of 5 measured; 0 not measured (excluded)
- **SC-2-all**: median engaged operator minutes per scored run; engaged caps at 600 s (10 min) per interaction; 0 zero-interaction runs of 7 measured; 0 not measured (excluded)
- **SC-3**: a loop = a (run, task) with any attempt at fix_attempts>0; success = the final attempt passed; denominator is loops, and the n/a floor of 5 applies to loops
- **SC-3-non-lint**: half of SC-3's loop partition; the n/a floor applies to this row's own denominator
- **SC-3-lint**: half of SC-3's loop partition; the n/a floor applies to this row's own denominator
- **SC-4**: PROXY: measures questions memory could not answer, which is the intent of the criterion, but it is not literal repeat detection -- ClarificationOutcome.question_id is not established as stable across runs
- **SC-6**: denominator is soft gates, not runs; the n/a floor of 5 applies to soft gates
- **SC-6-advisory**: reported separately from human decisions: different failures, and one average would hide both

SC-2 companions: human-touched median 1.1 and max 11.0 min; uncapped wait median 1.1 min; 0 zero-interaction runs (measured); gate policy mix: soft.
Evidence tier: weak evidence (SOFT: no gate asked a human unless it escalated).

```

### Output after the change (T006)

```


## Success criteria

7 of 7 runs left a run summary
records: /home/maksim/work/kroker-fleet-runs-027/benchmarks (explicit); summaries: /home/maksim/work/kroker-fleet-runs-027/pipeline (explicit); 7 of 7 scored runs summarized; no-summary: none; smoke excluded: none

Rates below n=5 render n/a rather than a percentage.

| criterion | measure | rate | n | target | |
|---|---|---|---|---|---|
| SC-1 | runs reaching the merge gate with no unplanned escalation | 0.00 | n=7 | >=0.80 | CI95 [0.00, 0.41] |
| SC-1-strict | runs reaching the merge gate unattended (025 rule) | 0.00 | n=7 | >=0.80 |  |
| SC-2 | median operator minutes per shipped run | 1.22 | n=5 | <=15 min |  |
| SC-2-all | median operator minutes per scored run | 1.12 | n=7 | <=15 min |  |
| SC-3 | fix loops that resolved | 0.62 | n=26 | >=0.70 |  |
| SC-3-non-lint | SC-3-non-lint loops that resolved | 0.38 | n=16 | >=0.70 |  |
| SC-3-lint | SC-3-lint loops that resolved | 1.00 | n=10 | >=0.70 |  |
| SC-4 | clarifications a human had to answer | 1.00 | n=7 | <0.10 by run 10 | PROXY |
| SC-6 | soft gates a human decided | 1.00 | n=34 | <0.05 |  |
| SC-6-advisory | soft gates with waved advisory checks | 0.15 | n=34 | <0.05 |  |

SC-4 series (human-answered fraction, by run order):

- 0: bench-deveval-readtime-1795129158-432162/deveval-readtime#opencode#zai-coding-plan-glm-5.3 1.00
- 1: bench-deveval-readtime-1795134695-b884e8/deveval-readtime#opencode#zai-coding-plan-glm-5.3 1.00
- 2: bench-deveval-readtime-1795141018-e3bc19/deveval-readtime#opencode#zai-coding-plan-glm-5.3 1.00
- 3: bench-deveval-readtime-1795162442-264986/deveval-readtime#opencode#zai-coding-plan-glm-5.3 1.00
- 4: bench-deveval-readtime-1795173338-8bc4bd/deveval-readtime#opencode#zai-coding-plan-glm-5.3 1.00
- 5: bench-deveval-readtime-1795215107-358791/deveval-readtime#opencode#zai-coding-plan-glm-5.3 1.00
- 6: bench-deveval-readtime-1795227148-689c9e/deveval-readtime#opencode#zai-coding-plan-glm-5.3 1.00

Questions per run, grouped by case, arm and clarifier model:

group deveval-readtime / zai-coding-plan-glm-5.3 / zai:glm-5.3:
- on#1 bench-deveval-readtime-1795129158-432162/deveval-readtime#opencode#zai-coding-plan-glm-5.3: 6 questions
- on#2 bench-deveval-readtime-1795134695-b884e8/deveval-readtime#opencode#zai-coding-plan-glm-5.3: 6 questions
- on#3 bench-deveval-readtime-1795141018-e3bc19/deveval-readtime#opencode#zai-coding-plan-glm-5.3: 7 questions
- on#4 bench-deveval-readtime-1795162442-264986/deveval-readtime#opencode#zai-coding-plan-glm-5.3: 9 questions
- on#5 bench-deveval-readtime-1795173338-8bc4bd/deveval-readtime#opencode#zai-coding-plan-glm-5.3: 8 questions
- off#1 bench-deveval-readtime-1795215107-358791/deveval-readtime#opencode#zai-coding-plan-glm-5.3: 8 questions
- off#2 bench-deveval-readtime-1795227148-689c9e/deveval-readtime#opencode#zai-coding-plan-glm-5.3: 10 questions
comparison: on: n=5 mean 7.20 median 7.00; off: n=2 mean n/a median n/a; difference n/a: fewer than 5 runs on a side

"on" means memory was switched on; the first memory-on run usually has nothing to recall and is included; fewer questions is not proof of fewer repeated questions.

Definitions:

- **SC-1**: reached = outcome in deployed/merged-not-deployed/rejected:merge; planned gates = STAGE_GATES {architecture, clarify, deploy, merge, plan, research} (this fleet: 24 planned gates); steering = a planned gate a person decided with anything but approve; unplanned = any other gate a non-policy decider answered, or a SOFT gate a person answered
- **SC-1-strict**: no human-decided gate before the merge gate, planned or not
- **SC-2**: median engaged operator minutes per shipped run; engaged caps at 600 s (10 min) per interaction; 0 zero-interaction runs of 5 measured; 0 not measured (excluded)
- **SC-2-all**: median engaged operator minutes per scored run; engaged caps at 600 s (10 min) per interaction; 0 zero-interaction runs of 7 measured; 0 not measured (excluded)
- **SC-3**: a loop = a (run, task) with any attempt at fix_attempts>0; success = the final attempt passed; denominator is loops, and the n/a floor of 5 applies to loops
- **SC-3-non-lint**: half of SC-3's loop partition; the n/a floor applies to this row's own denominator
- **SC-3-lint**: half of SC-3's loop partition; the n/a floor applies to this row's own denominator
- **SC-4**: PROXY: measures questions memory could not answer, which is the intent of the criterion, but it is not literal repeat detection -- ClarificationOutcome.question_id is not established as stable across runs; the questions-per-run series and its on/off companion in this report show how many questions each run asked
- **SC-6**: denominator is soft gates, not runs; the n/a floor of 5 applies to soft gates
- **SC-6-advisory**: reported separately from human decisions: different failures, and one average would hide both

SC-2 companions: human-touched median 1.1 and max 11.0 min; uncapped wait median 1.1 min; 0 zero-interaction runs (measured); gate policy mix: soft.
Evidence tier: weak evidence (SOFT: no gate asked a human unless it escalated).

```

### The diff between them (only the allowed sections)

```diff

--- /var/tmp/k030/t002-baseline-report.md	2026-12-28 00:36:29.247519414 +0100
+++ /var/tmp/k030/t006-after-report.md	2026-12-28 01:17:27.247278703 +0100
@@ -29,6 +29,20 @@
 - 5: bench-deveval-readtime-1795215107-358791/deveval-readtime#opencode#zai-coding-plan-glm-5.3 1.00
 - 6: bench-deveval-readtime-1795227148-689c9e/deveval-readtime#opencode#zai-coding-plan-glm-5.3 1.00

+Questions per run, grouped by case, arm and clarifier model:
+
+group deveval-readtime / zai-coding-plan-glm-5.3 / zai:glm-5.3:
+- on#1 bench-deveval-readtime-1795129158-432162/deveval-readtime#opencode#zai-coding-plan-glm-5.3: 6 questions
+- on#2 bench-deveval-readtime-1795134695-b884e8/deveval-readtime#opencode#zai-coding-plan-glm-5.3: 6 questions
+- on#3 bench-deveval-readtime-1795141018-e3bc19/deveval-readtime#opencode#zai-coding-plan-glm-5.3: 7 questions
+- on#4 bench-deveval-readtime-1795162442-264986/deveval-readtime#opencode#zai-coding-plan-glm-5.3: 9 questions
+- on#5 bench-deveval-readtime-1795173338-8bc4bd/deveval-readtime#opencode#zai-coding-plan-glm-5.3: 8 questions
+- off#1 bench-deveval-readtime-1795215107-358791/deveval-readtime#opencode#zai-coding-plan-glm-5.3: 8 questions
+- off#2 bench-deveval-readtime-1795227148-689c9e/deveval-readtime#opencode#zai-coding-plan-glm-5.3: 10 questions
+comparison: on: n=5 mean 7.20 median 7.00; off: n=2 mean n/a median n/a; difference n/a: fewer than 5 runs on a side
+
+"on" means memory was switched on; the first memory-on run usually has nothing to recall and is included; fewer questions is not proof of fewer repeated questions.
+
 Definitions:

 - **SC-1**: reached = outcome in deployed/merged-not-deployed/rejected:merge; planned gates = STAGE_GATES {architecture, clarify, deploy, merge, plan, research} (this fleet: 24 planned gates); steering = a planned gate a person decided with anything but approve; unplanned = any other gate a non-policy decider answered, or a SOFT gate a person answered
@@ -38,7 +52,7 @@
 - **SC-3**: a loop = a (run, task) with any attempt at fix_attempts>0; success = the final attempt passed; denominator is loops, and the n/a floor of 5 applies to loops
 - **SC-3-non-lint**: half of SC-3's loop partition; the n/a floor applies to this row's own denominator
 - **SC-3-lint**: half of SC-3's loop partition; the n/a floor applies to this row's own denominator
-- **SC-4**: PROXY: measures questions memory could not answer, which is the intent of the criterion, but it is not literal repeat detection -- ClarificationOutcome.question_id is not established as stable across runs
+- **SC-4**: PROXY: measures questions memory could not answer, which is the intent of the criterion, but it is not literal repeat detection -- ClarificationOutcome.question_id is not established as stable across runs; the questions-per-run series and its on/off companion in this report show how many questions each run asked
 - **SC-6**: denominator is soft gates, not runs; the n/a floor of 5 applies to soft gates
 - **SC-6-advisory**: reported separately from human decisions: different failures, and one average would hide both


```

## The storage fix's close-out checks (T014, 2026-12-28)

Run as the task orders - at the same time, each session with its own
`--basetemp`:

- **Quickstart step 3** - the storage fix's suites: `pytest
  tests/clarify tests/test_memory_fake.py tests/test_memory_repo_key.py
  tests/test_hindsight_recall.py tests/test_hindsight_retain.py
  tests/test_hindsight_contract_harness.py -q` **206 passed**; the
  two-run e2e `pytest tests/graph_workflow/test_clarify_answers_e2e.py
  -m temporal -q` **4 passed**.
- **Quickstart step 4** - replay and the wire fixture: `pytest
  tests/replay tests/durability/test_wire_neutrality.py -m "temporal or
  not temporal" -q` **225 passed, 22 skipped** - the frozen pre030
  anchor replays on the fixed source. The drift check `git diff --stat
  bc08a55a -- tests/replay/histories tests/replay/golden
  tests/replay/fixtures tests/durability/fixtures` lists exactly ONE
  file, the one T007 added:
  `tests/replay/fixtures/pre030/memory_answers_greenfield.json | 1 +`.
  No recorded history, golden or durability fixture changed.
- **Fast tier** `pytest -q`, compared with bc08a55a. At HEAD exactly
  ONE test fails: `tests/platform/test_migrate.py::
  test_h09_logins_sh_is_an_executable_posix_script_with_no_literal_password`
  - it asserts the checked-out mode of `deploy/postgres/logins.sh` is
  0o755 while this host's umask 0002 checks executable files out as
  0o775. The same single test fails at bc08a55a (run directly on a
  fresh worktree of that commit: same assertion, 509 != 493), so the
  failure is pre-existing and environmental, not the feature's. Full
  failure-set diff HEAD against bc08a55a: **zero new failures**; the
  base run carried 135 additional reds, all in `tests/contracts/`
  (Node-driven Redocly/codegen tests erroring under that run's load and
  fresh worktree), all green at HEAD. Nothing of the feature's own is
  red.
