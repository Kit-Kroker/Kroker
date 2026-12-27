# Verification: calibration cold start (T302)

Built 2026-12-27 on branch `028-calibration-cold-start`, on top of the plan commit `5e3c5b71`. Commits `15fa058a` to `2bb66042`. Every task was reviewed by the reviewer seat before the next one started; each test task was seen failing before its code task began.

## Failing first

Each test task was run before its code task existed. The counts are the tests that failed because the feature was missing; guards named in `tasks.md` passed and were kept.

| Test task  | Run before        | New tests red                                                                     | Evidence                                                                                                        |
| ---------- | ----------------- | --------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| T004, T007 | before T005, T008 | 29 (ledger 13, CLI 8, lookup sites 3, backends 4 on both backends, plan author 1) | `tests/calibration`, `tests/platform/test_ledger_backends.py`, `tests/graph_workflow/test_postplan_handlers.py` |
| T006       | before T009       | 25 (cold start 12, of which 7 are the R027 table; labels 9; retro 4)                     | `tests/calibration`                                                                                             |
| T010       | before T011       | 5 (refusals)                                                                      | `tests/calibration/test_calibration_labels.py`                                                                  |
| T013       | before T014       | 4 (3 labels, 1 cold start)                                                        | `tests/calibration`                                                                                             |

T012 passes at once by design; its proof is below.

## The two proofs

**T009: the frozen anchors detect a broken guard.** With the marker condition removed from `src/sdlc/stages/retro/step.py` and `hard` added to the scored policies:

```text
$ uv run pytest tests/replay/test_pre028_replay.py -q
E   temporalio.workflow._exceptions.NondeterminismError: ... [TMPRL1100] Nondeterminism error:
E   temporalio.workflow._exceptions.NondeterminismError: ... [TMPRL1100] Nondeterminism error:
FAILED tests/replay/test_pre028_replay.py::test_pre028_history_replays[greenfield_happy]
FAILED tests/replay/test_pre028_replay.py::test_pre028_history_replays[plan_revise_approve]
$ # both restored
2 passed
```

**T012: the scenarios can fail.** With the old policy-only filter restored for one run in `labels.py`:

```text
E   AssertionError: assert ('insufficient_data', 0) == ('uncalibrated', 20)
E   AssertionError: assert ('insufficient_data', 0) == ('uncalibrated', 79)
E   AssertionError: assert ('insufficient_data', 0) == ('calibrated', 80)
FAILED ...::test_sc004_a_bucket_returns_to_calibrated_through_new_decisions_alone[20-disagreeing]
FAILED ...::test_sc004_a_bucket_returns_to_calibrated_through_new_decisions_alone[59-of-79-agree-still-asks]
FAILED ...::test_sc004_a_bucket_returns_to_calibrated_through_new_decisions_alone[60-of-80-approve]
$ # restored
3 passed
```

## Fixture diffs

**T015, ruling G3.** The capture selected nine tests. `scripts/check_golden_rebaseline.py` exited 1 and named exactly these, each for `commands` only:

```text
arch_revise_final, architect_research_tool, brownfield_happy, budget_arch_reject,
clarify_fanout, greenfield_happy, max_gate_rounds_1, plan_revise_approve, waves
```

In every golden the diff is one added `"activity:record_calibration_samples"` and the `source_commit` line. `trace` and `close` are unchanged. The pre-028 anchors under `tests/replay/fixtures/pre028/` are untouched.

**T016, ruling G2.** `tests/durability/fixtures/wire_no_override.json`, regenerated once:

```diff
   "apply_session_retention",
+  "record_calibration_samples",
   "cleanup_run_worktrees"
```

`model_requests` and every other key are identical.

## Close-out checks

| Group                                                                                                              | Result                                                                                                                                                                                              |
| ------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| T302's Verify line: `pytest tests/calibration tests/test_soft_gate_auto_approval.py tests/test_calibration_run.py` | 234 passed                                                                                                                                                                                          |
| T302's Verify line: `pytest tests/replay -m "temporal or not temporal"`                                            | 222 passed, 21 skipped                                                                                                                                                                              |
| Default tier `pytest`                                                                                              | 12128 passed, 25 skipped, 1 failed (see below)                                                                                                                                                      |
| `pytest -m temporal`, per folder                                                                                   | deploy 8, durability 21, graph_workflow 26, platform 4, replay 37, research 4, retro 13 passed; root modules 136 passed, 1 failed (see below); `tests/maintenance` fails and then hangs (see below) |
| `pytest tests/platform/test_ledger_backends.py -m "docker or not docker"`                                          | 31 passed                                                                                                                                                                                           |
| `record_calibration_samples` not registered                                                                        | no temporal log says so                                                                                                                                                                             |

**Three failures, all present on the base commit `0079adb2` and untouched by 028:**

- `tests/platform/test_migrate.py::test_h09_logins_sh_is_an_executable_posix_script_with_no_literal_password`: the worktree's `deploy/postgres/logins.sh` has mode `775`; the test expects `755`. The index records `100755`; no 028 commit touches the file.
- `tests/test_pools_failfast.py::test_poller_freshness`: "the signal vanished suspiciously fast". Reproduced on the base commit.
- `tests/maintenance` (temporal): `test_inbox_decide.py::test_reject_over_the_existing_decision_path_rejects_the_incident` times out "waiting for cycle 1 baseline", reproduced on the base commit; the rest of the folder then fails and the run does not end, so it was stopped after 900 seconds.

## Success criteria

| Criterion                                                                                                                                        | Result | Shown by                                                                                                                                  |
| ------------------------------------------------------------------------------------------------------------------------------------------------ | ------ | ----------------------------------------------------------------------------------------------------------------------------------------- |
| SC-001: first automatic approval after 20 agreeing person-approved decisions, never after 19                                                     | Met    | `test_cold_start.py::test_sc001_a_cold_soft_plan_gate_asks_then_earns_its_first_approval`, and the below-threshold and failed-check cases |
| SC-002: the R027 runs give 14 recorded samples; 4 plan and 0 architecture count at 0.80; both buckets `insufficient_data`; no automatic approval | Met    | `test_r027_*` in `test_cold_start.py`, pairs taken from `consults/skeptic.md`                                                             |
| SC-003: no automatic approval with a cold, disagreeing, foreign-model, merge or unreadable bucket                                                | Met    | the SC-003 guards in `test_cold_start.py`, each with a positive control                                                                   |
| SC-004: an `uncalibrated` bucket returns to `calibrated` through new decisions alone                                                             | Met    | `test_sc004_*`: 59 of 79 asks, 60 of 80 approves                                                                                          |
| SC-005: pre-028 histories replay; nine re-captured with one added command each                                                                   | Met    | `tests/replay` green, the two proofs, `check_golden_rebaseline.py`                                                                        |
| FR-013: `schema.py` and `data.sql` unchanged                                                                                                     | Met    | neither file appears in any 028 commit                                                                                                    |

## Deviations for the orchestrator

1. **T001, ruling G5.** The `feature-branch` hook refuses a 027 file on this branch, so the extended `Files` line of T302 in `.specify/specs/027-p7-console/tasks-be.md` is not committed. The patch is at `/var/tmp/028-impl-LcRr7J/t001-tasks-be.patch`; apply it with T019. The reviewer accepted T001 without it.
2. **T004 fix commit.** `88389504` restores a window pin that an intermediate edit had widened; the reviewer asked for it and then approved.
3. **T012 and T013 share one test commit** (`9f5b7205`) because both edit `tests/calibration/test_cold_start.py`.
4. **T019 is not done here**: it edits 027 and roadmap files after integration, and the same hook applies.
