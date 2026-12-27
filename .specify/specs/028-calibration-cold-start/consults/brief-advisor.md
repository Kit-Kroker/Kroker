# Advisor brief: 028 calibration cold start, open design decisions

Read-only consult. Do not edit source, do not commit. Write your answer to
`.specify/specs/028-calibration-cold-start/consults/advisor.md`, then say you are done.

Read first: `spec.md` in this feature folder (gate 1 is approved, do not reopen its five rulings),
`src/sdlc/calibration/{labels,store,activities,decision,verdict}.py`, `src/sdlc/stages/retro/step.py`,
`src/sdlc/workflows/graph_nodes/{gate,postplan}.py`, `src/sdlc/workflows/AGENTS.md`, `tests/replay/AGENTS.md`.

For each decision: recommend one option, give the reason, name the hazard, cite path:line. Say what you could not verify.

**D1. Replay (FR-012, SC-005).** Retro will schedule `record_calibration_samples` on runs where it schedules nothing today.
- Proposal: `calibration_samples_for` computes the new rule. Retro takes `workflow.patched("028-score-observed-gates")` and otherwise
  falls back to the old rule, using the `in_workflow()` guard of `plan/models.py::_DRIFT_V2`.
- Question: take the marker always, or only when the two rules give different samples?
- Rejected so far: moving the write into `export_run_artifacts` to avoid a new command (couples two side effects and has one attempt).

**D2. Goldens.** `tests/replay/test_graph_golden.py` runs GraphWorkflow live with HARD gates and confidence 0.95, so scenarios that
cross the code stage, or where a person refuses, gain one command. SC-005 says the corpus "passes unchanged".
- Proposal: re-baseline with the capture tool under rule 2 (precedent c8b25afc), and keep the pre-028 `greenfield_happy` and
  `plan_revise_approve` histories byte-identical as frozen anchors with their own replay test. Re-capturing replaces the only
  histories that prove the fallback works. SC-005 is then read as: histories recorded before this change replay without error.
- Also: the replay scenarios and other live GraphWorkflow tests do not register `record_calibration_samples`. Where should the fake go?

**D3. Duplicate samples.** The activity has 3 attempts. SQLite inserts autocommit one by one; Postgres can commit and lose the reply.
The table is frozen (no unique key, no round column).
- Proposal: a new store method used by the activity writes a run's batch in one transaction and skips it when that run_id already
  has rows. `append` stays as it is. SQLite uses BEGIN IMMEDIATE; Postgres takes a transaction advisory lock on the run_id.
- Is this in scope, and is run_id safe as the key (Temporal reset, workflow-id reuse)?

**D4. Samples with no author.** After `plan_check` passes the author on, a missing author means an unknown model.
- Proposal: record no sample when `author_model` is empty, so the shared `_unknown` bucket can never fill (ruling OQ4 says it never
  clears the floor). This reverses `test_a_pre_c7_gate_row_buckets_as_unknown_and_still_samples`.

**D5. The person test.** `decided_by` can hold a reviewer's name (`merge/step.py:571`).
- Proposal: a person decided when `decided_by` is neither `policy` nor `timeout`; HARD or SOFT only; `approved=False` from a person
  gives 0.0, and takes precedence over a judge score.
