# AGENTS.md — qa

Local rules for editing this slice. Repo-wide rules are in the root
[AGENTS.md](../../../AGENTS.md); the seam contract and the Temporal
rules are in [docs/framework.md](../../../docs/framework.md). This
file carries only what is true *here*.

## Invariants

- Cross-stage calls are banned. The qa stage does not import other stages.
- The step signature takes `ctx: StageContext` as first argument, never the workflow instance.
- The step never calls `ctx.gate`: QA is a clean-context validator and holds no direct gates.
- Agents arrive as keyword arguments (`qa_agent`), never imported from `sdlc.agents.roles` to prevent circular imports during worker boot.
- The tests verdict is deterministic ground truth and must never be overridden by model outputs. Gates read `qa_raw.tests_failed` (or `tests_outcome`), never `tests_passed`: "no contract test" is neither.
- Each contract command runs on its own, from the task root, in its own shell and process group; a failure never stops the later commands.
- Only the exit codes the recorder logs for a test runner decide a `test` command. A probe never counts. The recogniser (`toolchain/runners.py`) is pure; the recorder (`toolchain/record_exit.py`) is standard library only and runs by path with `python -I`.
- Every file keeps the 1000-line ceiling (`code/step.py` starts near it in T304).

## Temporal notes for this slice

- `ACTIVITIES = [run_test_suite, run_lint, scoped_security_scan]`.
- All activities run in worker context with bounded timeouts and safe process tree termination (`kill_process_tree`).
- Rule 3 passthrough set: this slice passes through `core/models.py`, `workflows/models.py`, and upstream artifact models.

## State

- `StageContext` capabilities provide access to `run_role`.
- No state is retained on workflow instances by this slice.

## Activities

- `run_test_suite`: prepares the environment, then calls `collector.collect`
  with the contract's commands (`QAInput.commands`; the joined `test_cmd`
  is one command when an older workflow sends none). `collector.py` also
  holds `_diagnostic_slice` and `_stopped_early`, re-exported here because
  `stages/merge/scoping.py` imports them from `activities`. Before 029 it
  ran one joined line against a provisioned venv with traceback capture. The venv is SHARED by default — cache-keyed by the
  manifest fingerprint under the run's worktree root (`venv_cache.py`);
  the produced project is never installed into it (PYTHONPATH supplies
  importability). uv workspaces, off-layout worktrees, lock contention
  and `shared=False` (the oracle) keep the legacy per-worktree
  `.sdlc-venv`.
  With `QAInput.lint_base` set, it then runs the per-task scoped lint
  (QA-1.7) in a sibling `base-*` worktree, removed afterwards, and
  attaches `QAReport.lint`. Never let lint touch `tests_passed`. Keep
  `lint` out of anything a clean-context judge reads
  (`model_dump_json(exclude={"lint"})`).
- `run_lint`: runs project linter inside worktree with diagnostic capture.
- `scan_paths`: pure per-point scan over an explicit path list (one finding per match, with its line).
- `scoped_security_scan`: tracked files at head and base, then the `change_scope` delta (DS4).

## Fixture convention (diff-scoped gates DS9)

The merge gate's security floor has no exemption for tests or fixtures. New test code never writes scanner-trigger text literally: assemble it at runtime (`"ev" + "al("`), or keep payloads in extensions the scanner does not read. Do not edit existing literal fixture lines — their normalized text is their baseline identity, and an edited line reads as introduced.

## Tests

    pytest tests/qa/ -q
