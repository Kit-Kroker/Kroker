# AGENTS.md — review

Local rules for editing this slice. Repo-wide rules are in the root
[AGENTS.md](../../../AGENTS.md); the seam contract and the Temporal
rules are in [docs/framework.md](../../../docs/framework.md). This
file carries only what is true *here*.

## Invariants

- Cross-stage calls are banned. The review stage does not call other stages.
- The step signature takes `ctx: StageContext` as first argument, never the workflow instance.
- Clean-context: the primary reviewer and adversary lenses receive contract assertions, deterministic test output, and materialized diff patch only. They never touch harness sessions or worker narratives.
- The patch arrives materialized (FR-702, E-92): the code stage's `load_diff` read-back produces the `patch: str` this slice consumes; the lenses never see an `ArtifactRef` or a raw diff dict.
- Deep review is an advisory lens that inspects the scrubbed session transcript. It is never consulted in task pass/fail gating.
- Lenses are fail-open at the task layer: safety lenses must never fail task delivery. They are never *silent*, though — every gating lens records a `LensOutcome` tombstone (`lenses.py`), and the merge gate grades it.
- `lenses.py` holds the C8 tombstone types and decision rules as pure functions (no `ctx`, no I/O, table-testable); `step.py` does not duplicate them.
- The slice exports `step`, `run_adversary`, `run_deep_review`, and `ACTIVITIES = []`.

## Temporal notes for this slice

- Activities: none (`ACTIVITIES = []`). Session transcript loading uses `load_session` from `artifacts`
  under `ACT`, which carries O2's 30 s heartbeat bound (027 T233); the body beats (`heartbeat_while`).
- Temporal workflow execution uses `_now()` and `_workflow_id()` helpers with non-Temporal fallbacks for unit tests.

## State

- `StageContext` capabilities provide access to `run_role`, `record`, and `retain`.
- No state is retained on workflow instances by this slice.

## Tests

    pytest tests/review/ -q
