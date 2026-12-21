# AGENTS.md — analyze

Local rules for editing this slice. Repo-wide rules are in the root
[AGENTS.md](../../../AGENTS.md); the seam contract and the Temporal
rules are in [docs/framework.md](../../../docs/framework.md). This
file carries only what is true *here*.

## Invariants

- Cross-stage calls are banned. The analyze stage does not call other stages.
- The step signature takes `ctx: StageContext` as first argument, never the workflow instance.
- The step never calls `ctx.gate`: analyze is proposer-only and runs prior to the merge gate.
- The clean-context Analyst role proposes criterion traces; workflow-side `enforce_traces` (and legacy `untraced_criteria`) enforces them.
- The integration diff is a `CodeArtifact` (FR-702, E-92): `step` takes `diff: CodeArtifact | None` — inline metadata only; when absent and a worktree is available, the step fetches the artifact once under the `integration` label with ONE `load_diff` read-back for the prompt. The patch text never rides the artifact. The coupling uses a None sentinel: `patch=None` means never materialized — the step raises `ValueError` if the `diff` carries a `patch_ref` (the caller reads it back via `load_diff`); `patch=""` is a legitimate materialized-empty value, and ref-less diffs never raise.
- The slice exports `step` and `ACTIVITIES = [build_trace_inventory]`.

## Temporal notes for this slice

- `ACTIVITIES = [build_trace_inventory]`.
- O2 (027 T233): `_ACT` carries the 30 s heartbeat bound. `build_trace_inventory` runs its git
  and AST work in a thread under `heartbeat_while`; the store reads scheduled on `_ACT` carry
  the bound through `store_act`.
- Rule 3 passthrough set: this slice passes through `core/models.py`, `workflows/models.py`, and upstream artifact models.

## State

- `StageContext` capabilities provide access to `run_role`, `record`, and `retain`.
- No state is retained on workflow instances by this slice.

## Tests

    pytest tests/analyze/ -q
