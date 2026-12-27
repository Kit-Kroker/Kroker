# Advisor answer: 028 calibration cold start

Paths are under `src/sdlc/` unless they start with `tests/`, `docs/` or `scripts/`. Nothing was run; every claim comes from reading code.

## Fix before planning

1. **D3 as proposed loses data.** `run_id` is the workflow id (`workflows/graph.py:154`), and `sdlc` starts features as `feature-{slug(title)}` (`cli.py:550`). A second run with the same title would record nothing, silently.
2. **A frozen anchor will go red.** `tests/durability/test_wire_neutrality.py` compares the activity list of `greenfield_happy` with a frozen fixture (SG-2: stop, escalate, do not regenerate). The brief does not mention it. See D2.
3. **D4 conflicts with SC-002.** The R027 plan gates recorded no model (spec, Evidence table). Skipping authorless samples gives 7 samples from those summaries, not the 14 SC-002 requires.

## D1. Replay

**Recommend: take the marker only when the two rules differ in whether an activity is scheduled**, i.e. `bool(old) != bool(new)`.

```python
old, new = legacy_samples(...), calibration_samples_for(...)
samples = new
if (
    bool(old) != bool(new) and not _score_observed()
):  # _score_observed: in_workflow guard + patched()
    samples = old
if samples:
    ...
```

Reason:
- Replay compares that an activity was scheduled, not its input. When both lists are non-empty or both empty, the command stream is the same and no marker is needed.
- The condition is computed from the replayed summary, so it is deterministic.
- There is precedent for taking a marker only on the diverging branch (`workflows/AGENTS.md`, payload guard, `agents/payload_guard.py:123`).
- Comparing list contents would add markers with no replay value.

"Always" is simpler and also correct. It is the fallback if the planner dislikes keeping the condition tied to the command shape.

Placement: the guard and `patched()` go in `stages/retro/step.py`, not `labels.py`, which is pure (`calibration/AGENTS.md`). Copy the shape of `stages/plan/models.py:16-22`; `tests/calibration/test_retro_calibration_samples.py` calls retro outside a workflow.

Hazards:
- The condition depends on `old` staying verbatim. Keep it as a separate frozen function, do not refactor it to share the new filters, and pin it with a test.
- The `bool` test is not one-directional: D4 makes `old` non-empty and `new` empty possible (a SOFT auto-approval with no author). Do not simplify to `new and not old`.
- The whole block sits in `except Exception: pass` (`stages/retro/step.py:127-141`), so a bug in either function silently records nothing. Test through retro, not only through `labels.py`.

Agree with rejecting the move into `export_run_artifacts`: it has one attempt (`stages/retro/step.py:42-45`).

## D2. Goldens and fakes

**Recommend the proposal**: re-baseline under rule 2 and keep byte-identical pre-028 histories of `greenfield_happy` and `plan_revise_approve` under new names (for example `histories/pre028_*.json`) with their own replay test.

- Those two cover the fallback where `old` is empty and `new` is not (an approval, and a send-back plus approval). Also add a unit test for the `old` non-empty branch; neither anchor covers it.
- Copy the files, do not re-capture them, and say so in `tests/replay/AGENTS.md`: rule 1 there says histories are written only by capture tests.
- Read SC-005 as "histories recorded before this change replay without error" (FR-012's wording), and amend the spec text rather than leaving the reinterpretation in the plan.
- Expected golden diff, a **prediction** to check against the capture: one inserted `activity:record_calibration_samples` after `apply_session_retention`, with `trace` and `close` unchanged. `scripts/check_golden_rebaseline.py` will flag `commands`, as in c8b25afc. Markers are not in the projection (`tests/replay/projection.py`, `command_projection`).

**Frozen wire fixture** (`tests/durability/fixtures/wire_no_override.json`): `greenfield_happy` has HARD gates approved by a person, so it gains the activity. It needs an owner ruling like c8b25afc's R-A, requested at plan time, not discovered at test time. I did not run it, so I do not know whether it is green today.

**Where the fake goes**: a `record_calibration_samples` no-op in `tests/fakes/fake_activities.py`, included in `GIT_FAKES` (where the board no-ops already ride) but not in `BOARD_FAKES`, which `tests/test_board_workflow.py:73-76` swaps for real activities.
- This covers the scenarios (all build on `GIT_FAKES`) and most live tests from one place.
- Hazard: an unregistered activity does not turn a test red, because retro swallows the failure. It costs three attempts, and `tests/replay/scenarios.py:186-198` records that an unregistered activity caused a flake. So grep for `GraphWorkflow` workers that do not use `GIT_FAKES`; I did not audit each one.
- Do not register the real activity: it writes SQLite at `SDLC_BOARD_DB`, and I found no override in `tests/conftest.py`.

## D3. Duplicate samples

**In scope: yes.** The spec's edge case says the plan must assess it, and duplicates break SC-001's "never after 19". The retry is real (`stages/retro/step.py:46-49`), and Postgres can commit and lose the reply (`calibration/store.py:117-126`).

**Recommend: your new transactional method, keyed on `(run_id, recorded_at)` instead of `run_id`.**

- Retro passes `recorded_at=workflow.now()` in `RecordSamplesInput` as a new defaulted field. Every retry of one scheduled activity carries the same value; a new execution gets a new one.
- The method takes the lock, checks for a row with that pair, and inserts the batch if there is none. SQLite uses `BEGIN IMMEDIATE` (pattern at `capability/store.py:195-200`; `board/schema.py:169` is autocommit). Postgres uses `pg_advisory_xact_lock(hashtextextended(run_id, 0))` inside the one pool transaction.
- No schema change, so FR-013 holds (`docs/data-model/data.sql:401-409`, `board/schema.py:140-149`).
- The lock matters: after a start-to-close timeout, attempt 2 can run while attempt 1 is still alive.

Run id alone is **not safe**:
- Workflow-id reuse: fatal, see item 1 above.
- Reset: keeps the workflow id, so the re-executed run's different outcome would be dropped.

Hazards of the pair:
- A reset to before retro writes again, so the earlier decisions can count twice. It is a deliberate operator action; accept and document it.
- An in-flight activity scheduled before deploy has no `recorded_at`. Fall back to plain `append`.
- `recorded_at` becomes workflow time rather than write time. `summary()` reads `MAX(recorded_at)` (`calibration/store.py:86-89`), which is unaffected in practice.
- Store it in exactly the same form on each attempt (ISO text in SQLite, `timestamptz` in Postgres) and test the retry on both backends.

## D4. Samples with no author

**Recommend the proposal: skip when `author_model` is empty**, in the new rule only, plus the `plan_check` pass-through:

```python
return NodeResult(port="ok", payload=plan, author_model=nc.payload(plan_ref).author_model)
```

(`workflows/graph_nodes/postplan.py`, `plan_check_node`'s last line; `StoredPayload.author_model` is at `graph_nodes/base.py:33`; the gate reads it at `graph_nodes/gate.py:57`.)

Reason: `_unknown` pools every model (`calibration/verdict.py:32`), which is exactly what OQ4 forbids. The pass-through adds no command; the changed bucket only changes an activity input, and a replayed verdict comes from history.

Hazards:
- The pass-through alone does not remove every authorless gate. `seed_plan_node` returns no author (`postplan.py`), so seeded runs never calibrate. State that as intended.
- **SC-002**: either test it with summaries that carry the plan author (what the fixed graph would record) or amend it to "7 from the historical summaries, 14 once the author is passed on". Do not backfill the author inside the rule.
- Any `_unknown` rows already stored stay readable. A test or a manual `append` is the only way I see that they would reach 20 today, since a cold bucket never auto-approves. I did not inspect a real ledger.
- Replacing `test_a_pre_c7_gate_row_buckets_as_unknown_and_still_samples` is an FR-014 change; list it there.

Not verified: that `prep.resolved_model` (`stages/plan/step.py:79-94`) equals the model that actually answered under a proposer override.

## D5. The person test

**Recommend the proposal**, with the rule written in this order:

1. `policy` is `soft` or `hard`, `confidence` is not None, author is non-empty.
2. Gate is in the label-defined sets (`_DRIFT_GATES | _FIX_ATTEMPT_GATES`).
3. Person (`decided_by not in {"policy", "timeout"}`) and not approved: 0.0.
4. Approved, by a person, or by `policy` under SOFT: judge or proxy label; skip if None.
5. Anything else: no sample.

Reason: the denylist matches the existing definition of a human decider (`benchmarks/operator_time.py:9,70`). The refusal branch must come before the `label is None` check, or a rejected architecture run with no code rows records nothing, against FR-003.

Correction to the premise: `GateDecision.decided_by` is `Literal["human","policy","timeout"]` (`core/models.py:159`), and channels put identity on `reviewer` (`channels/contract.py:166-167`). The name at `stages/merge/step.py:571` is only on a second emitted event for `merge`, which has no label. So the denylist is defensive, not load-bearing.

Hazards:
- A missing `decided_by` defaults to `"?"` (`observability/summary.py:49`), which the denylist reads as a person. Exclude `"?"` explicitly.
- A REVISE means "not good enough yet", not "bad"; 0.0 is Q2's approved ruling, so only test it: a send-back then approve gives two samples.
- The judge score is per stage, not per round (`calibration/labels.py:78-92`). It must apply to approved rounds only, which the order above ensures.
- On old pinned graphs, `plan_check` runs after the gate and can send back an approved plan (`postplan.py`), so the first approval is labelled with the later plan's outcome. Narrow; record it, do not handle it.

## Also worth a line in the plan

Runs that end in a stored failure or are cancelled never reach retro (`workflows/graph.py:201-203`), so their gate decisions, refusals included, are never scored. The bias leans optimistic. It is out of scope here, but FR-003 does not fully correct it.

## Not verified

- No tests run, no captures made; the golden diff is predicted.
- Whether the wire-neutrality anchor is green today.
- Every live-test worker's activity list.
- Postgres behaviour of the advisory lock, and the resolved-model question under D4.
- The wiki project note was not read; this consult used the repo only.
