# Skeptic review: 028 calibration cold start

Read-only consult against `.specify/specs/028-calibration-cold-start/spec.md`, `src/sdlc/calibration/*.py`, `src/sdlc/stages/retro/step.py`, `src/sdlc/workflows/graph_nodes/{gate,postplan}.py`, `src/sdlc/observability/summary.py`, `tests/replay/`, and `/home/maksim/work/kroker-fleet-runs-027`.

## Summary verdicts

| Item | Verdict | Core defect / condition |
|---|---|---|
| **L1** | **Breaks** | (1) Unstratified confidence band lets low-confidence samples authorize high-confidence auto-approvals; (2) `retro/step.py:124-137` breaks Temporal replay (FR-012 / SC-005) and SG-3 golden commands (`tests/replay/test_graph_golden.py:67`); (3) `_LEDGER_ACT` retries (`retro/step.py:42-45`) can duplicate rows on an unconstrained table (`board/schema.py:140-148`) |
| **L2** | **Breaks** | (1) Refusals with `confidence <= 0.15` score as **agreeing** (`benchmarks/calibration.py:139`) — 20 rejected bad artifacts at `0.10` produce `verdict="calibrated"`; (2) multi-round send-backs inject multiple correlated samples per run into `MIN_SAMPLES=20` / `WINDOW=200`. Non-quality rejections are a conservative drag, not a safety break, once (1) is fixed |
| **L3** | **Holds with a condition** | Shares L1's replay/SG-3 break on HARD runs; also creates a day-1 stale-evidence cliff on HARD→SOFT switch because `gate_calibration` has no TTL, prompt-hash, or `max_fix_attempts` partitioning |
| **L4** | **Holds** | Nothing downstream or in-flight depends on `plan_check` dropping `author_model`; replay matches activity type, not payload bytes |
| **L5** | **Breaks** | Keeping all four constants unchanged on the wider `[0, 1]` + refusal population makes `EPSILON=0.15`, `MIN_SAMPLES=20`, and unstratified `WINDOW=200` + `THRESHOLD=0.75` **unsafe** (150 low-conf agrees can mask 50 consecutive 0%-accurate `0.95` failures) |
| **L6** | **Holds with a condition** | Today `merge`, `task:*`, `budget`, `deploy`, and `clarify` are double-guarded, but FR-003's refusal `0.0` branch MUST sit **inside** the `_DRIFT_GATES | _FIX_ATTEMPT_GATES` allowlist check and be pinned with synthetic-confidence tests |
| **Evidence table** | **Arithmetic holds; interpretation has 3 defects** | All 6 rows' arithmetic re-derives cleanly from `kroker-fleet-runs-027`, but all 14 samples are proxy-labelled (zero `llm_judge` scores) yet bucketed as `benchmark`, 2 of 7 runs failed merge absolute gates (`security_no_critical`, `lint_clean`) while scoring `0.70–1.00` on proxies, and 2 of 9 agrees sit within `0.0011` of `EPSILON` |

---

## L1 — Person-approved gates scored by the same outcome label

**Verdict: Breaks**

### Evidence (real defects)

1. **Unstratified confidence-band extrapolation (`src/sdlc/calibration/verdict.py:35-42`, `src/sdlc/calibration/decision.py:44-53`).**
   Under C7, only auto-approvals entered `gate_calibration`, so every sample was guaranteed to have `confidence >= gate_cfg.threshold` (default `0.80`). Under L1 (+ L2), every person-decided gate with any confidence in `[0, 1]` enters the same unstratified window.
   - *Concrete scenario:* A model produces 20 plans with `confidence = 0.65`, a person approves them, and `plan_drift_label` is `0.70` (`|0.70 - 0.65| = 0.05 <= 0.15`). The bucket becomes `calibrated` (`n=20, agreement=1.00`) with **zero** samples ever observed at `confidence >= 0.80`. On run 21, the model emits `confidence = 0.90` on a hallucinated plan; `auto_decision_for` (`decision.py:44-53`) auto-approves it on an untested confidence regime.

2. **Temporal replay and SG-3 golden command break (`src/sdlc/stages/retro/step.py:124-137`, `tests/replay/histories/*.json`, `tests/replay/golden/*.json`).**
   `retro/step.py:130-135` only schedules `record_calibration_samples` when `if samples:` is truthy. Inspecting the committed replay corpus (`tests/replay/histories/greenfield_happy.json`, `brownfield_happy.json`, `plan_revise_approve.json`, `arch_revise_final.json`): all carry `confidence: 0.95` on human-decided gates and **zero** `record_calibration_samples` commands in their recorded histories.
   - Replaying any of those histories (or any in-flight run reaching retro) with the widened `calibration_samples_for()` emits a new `ActivityTaskScheduled(record_calibration_samples)` command where history has none → Temporal `NonDeterminismError`, directly violating **FR-012** and **SC-005**.
   - Independently, `tests/replay/test_graph_golden.py:67` enforces **SG-3** (`captured.golden["commands"] == golden["commands"]`) on *new* runs; `tests/replay/golden/greenfield_happy.json:48-51` ends with `export_run_artifacts → apply_session_retention → cleanup_run_worktrees` (no `record_calibration_samples`). New runs under L1/L2/L3 will fail SG-3 unless goldens are explicitly re-baselined at a gate.

3. **Retry-duplicate inflation of `MIN_SAMPLES` (`src/sdlc/stages/retro/step.py:42-45`, `src/sdlc/board/schema.py:140-148`).**
   `_LEDGER_ACT` has `RetryPolicy(maximum_attempts=3)`, while `gate_calibration` has no `UNIQUE` constraint (and no `round` column; FR-013 freezes the schema). If `record_calibration_samples` commits and then times out before Temporal receives the completion ack, retries insert 2×–3× duplicate rows for the same run, reaching `MIN_SAMPLES=20` in fewer than 20 decisions (violating **SC-001**). Spec Edge Cases flags this for the plan, but FR-013 blocks a schema-level unique key.

*(Preference / non-break note: human-steered round-2 approvals after round-1 guidance and timeout censoring of abandoned bad artifacts are real statistical biases, but they are inherent to observational logging rather than hard correctness breaks.)*

### Smallest fix
- **For (1):** Either restrict calibration verdicts to require samples in the auto-approve band (`confidence >= gate_cfg.threshold`, or a minimum high-confidence count/agreement inside `verdict_for` / `calibration_samples_for`), or see L5 below.
- **For (2):** Guard the widened filter in `src/sdlc/stages/retro/step.py:124-137` with `workflow.patched("028-calibration-cold-start")` so pre-patch histories keep the legacy `policy == "soft" and decided_by == "policy"` filter (preserving FR-012 / SC-005), and explicitly record an SG-3 golden re-baseline decision for `tests/replay/golden/*.json`.
- **For (3):** Change `_LEDGER_ACT` in `src/sdlc/stages/retro/step.py:42-45` to `RetryPolicy(maximum_attempts=1)` (matching `_EXPORT_ACT` at `:40`), since retro recording is already best-effort (FR-011) and schema is frozen (FR-013).

---

## L2 — Person rejection / send-back recorded as outcome `0.0`

**Verdict: Breaks**

### Evidence (real defects vs. trade-off)

1. **Defect — Low-confidence refusal counts as agreement (`src/sdlc/benchmarks/calibration.py:139`, `src/sdlc/calibration/verdict.py:25`).**
   `compute_agreement` marks a pair agreeing iff `abs(outcome_label - confidence) <= 0.15 + 1e-9`. Any rejected or sent-back artifact with `confidence <= 0.15` (e.g., `0.10`) yields `(0.10, 0.0)` → `|0.0 - 0.10| = 0.10 <= 0.15` → **AGREE**.
   - *Concrete scenario:* A broken model emits 20 unusable plans with `confidence = 0.10`; humans reject all 20. The ledger records 20 `(0.10, 0.0)` samples → `agreement_rate = 1.00 >= 0.75` → `verdict = "calibrated"` with **zero** approved artifacts and zero code ever run. The next time the model emits `confidence = 0.85` (passing `plan_valid`), `auto_decision_for` auto-approves it.
   - This directly disproves Open Question 2's rationale in `spec.md` (*"including them can only delay trust when confidence was high"*): below `0.15`, refusals actively **accelerate** trust.

2. **Defect — Repeated send-backs in one run (`src/sdlc/observability/summary.py:130-137`, `src/sdlc/calibration/verdict.py:14`).**
   `build_run_summary` keeps one `GateOutcomeSummary` per `(gate, round)`. Because `MIN_SAMPLES = 20` is sample-level, not run-level (`verdict.py:14`), one stuck run with 4–5 send-back rounds injects 4–5 correlated samples:
   - Combined with (1), 4 stuck runs × 5 low-confidence send-backs = 20 agreeing samples → `calibrated` from 4 failed runs.
   - Even with high confidence, one operator iteratively refining a plan over 4 send-back rounds injects 4 misses (20% of `MIN_SAMPLES`), causing single-run flapping on a calibrated bucket.

3. **Trade-off (not a safety break) — Rejections unrelated to quality (scope change, wrong ticket, preference).**
   `GateDecision` has no structured rejection-reason taxonomy, so non-quality rejections score `0.0`. Provided `confidence > 0.15` (i.e., once defect (1) is fixed), this is strictly conservative (fail-safe: asks a human longer, never unlocks an unsafe auto-approve). Treat as an accepted false-negative noise trade-off, not a blocker.

### Smallest fix
- **For (1):** Record a refusal/send-back (`outcome_label = 0.0`) **only** when `confidence > EPSILON` — or, stronger and cleaner, only when `confidence >= gate_cfg.threshold` (or a fixed floor like `> EPSILON` if `calibration_samples_for` must stay threshold-independent). Then a refusal can *never* score as agreement, making Open Question 2's invariant true by construction.
- **For (2):** Emit at most **one** refusal sample per `(run_id, gate)` in `calibration_samples_for` (e.g., the highest-confidence refusal round, or the first refusal round), preventing a single multi-round run from dominating `MIN_SAMPLES` or `WINDOW`.

---

## L3 — HARD gates gather evidence while always asking

**Verdict: Holds with a condition**

### Evidence
What happens at the moment a project flips `HARD → SOFT`:
- **Safe mechanics verified:**
  - `PipelineConfig` is fixed per workflow execution, so in-flight runs are unaffected by a config flip.
  - `gate_node` (`src/sdlc/workflows/graph_nodes/gate.py:64,79-86`) already skips `_calibration_verdict` on HARD (preserving SG-4) while still emitting `confidence` and `author_model` on `GATE_DECIDED` (`run_host.py:67-84`).
  - `SC-6` (`src/sdlc/calibration/metrics.py:60`) filters `policy == "soft"`, so HARD samples do not distort SC-6.
- **Condition 1 (Replay & SG-3 break):** Same as L1 defect (2) — HARD runs in `tests/replay/histories/*.json` and `tests/replay/golden/*.json` have no `record_calibration_samples` activity. Must be guarded with `workflow.patched(...)` in `retro/step.py` and goldens explicitly re-baselined.
- **Condition 2 (Stale-evidence day-1 cliff):** `SqliteCalibrationLedger.recent` / `PostgresCalibrationLedger.recent` (`src/sdlc/calibration/store.py:60-68,129-134`) reads the last `WINDOW = 200` rows by `id DESC` with no TTL, prompt-hash, or `max_fix_attempts` partitioning (`bucket_key` is only `{author_model}|{source}`). A project that ran HARD for months across prompt rewrites or `max_fix_attempts` changes can accumulate 200 stale agreeing samples and immediately auto-approve on run #1 after switching to SOFT — with a 51-consecutive-miss cushion before tripping `uncalibrated` (`149/200 = 0.745 < 0.75`).

### Smallest fix
- Apply L1's `workflow.patched` + SG-3 re-baseline.
- Surface `last_sample_at` and sample age/count prominently before flipping HARD→SOFT (the `BucketSummary` model already carries `last_sample_at` at `src/sdlc/calibration/models.py:63`), and document/provide a clear operator expectation (or optional `since` / bucket-reset command) when prompts or `max_fix_attempts` change under HARD before switching to SOFT.

---

## L4 — `plan_check` passes `author_model` on

**Verdict: Holds**

### Evidence
- Grepped every reference to `author_model` across `src/sdlc/` and `tests/`.
- `StoredPayload.author_model` (`src/sdlc/workflows/graph_nodes/base.py:33`, populated at `src/sdlc/workflows/graph_dispatch.py:209`) has **one** reader in the entire codebase: `src/sdlc/workflows/graph_nodes/gate.py:57` (`author = stored.author_model or ""`).
- Downstream post-plan nodes (`code_node`, `analyze_node`, `merge_node` in `postplan.py:111-196`) all call `input_model()` (`base.py:114-116`), which reads only `.model` and ignores `.author_model`.
- **Pre-reorder pinned graphs** (`planner → gate.plan → plan_check → code/analyze/merge`): `gate.plan` already emits `author_model=author if approved else None` (`gate.py:123`), so `plan_check` passing it on changes nothing downstream.
- **Reordered in-flight runs** (`planner → plan_check → gate.plan`):
  - `StoredPayload` and `GATE_DECIDED.data["author_model"]` are pure in-memory workflow state (zero new Temporal commands).
  - If an in-flight SOFT run is parked at `gate.plan`, `calibration_verdict` was already scheduled in history; Temporal replays by command/activity type (`calibration_verdict`), not serialized input arguments, and returns the recorded `CalibrationVerdict` from history.
- `tests/replay/golden/*.json` traces record `["gate", gate, round, decided_by, approved]` without `author_model`, and no test pins `plan_check` returning `author_model=None`.
- Smallest change: `return NodeResult(port="ok", payload=plan, author_model=nc.payload(plan_ref).author_model)` at `src/sdlc/workflows/graph_nodes/postplan.py:92` (plus a unit test pinning it).

---

## L5 — The four constants stay (`MIN_SAMPLES=20`, `WINDOW=200`, `THRESHOLD=0.75`, `EPSILON=0.15`)

**Verdict: Breaks**

### Evidence (unsafe, not merely strict)
The four constants (`src/sdlc/calibration/verdict.py:13-25`) were only safe under C7 because the input population was implicitly restricted to `confidence >= threshold` (auto-approvals only). Widening the population to all `[0, 1]` confidences plus `0.0` refusals makes three of them **unsafe**:

1. **`EPSILON = 0.15` + L2:** Turns every rejected artifact with `confidence in [0.0, 0.15]` into an agreeing sample (`abs(0.0 - c) <= 0.15`), allowing 100%-rejected buckets to become `calibrated`.
2. **`WINDOW = 200` + `THRESHOLD = 0.75` (unstratified across `[0, 1]`):**
   - *Concrete scenario:* A bucket accumulates 150 agreeing low-confidence samples (`confidence = 0.55, outcome = 0.60`, all human-approved) and **50 catastrophic high-confidence failures** (`confidence = 0.95, outcome = 0.0`, rejected or failed).
   - `verdict_for()` computes `150 / 200 = 0.75 >= THRESHOLD` → **`verdict = "calibrated"`**.
   - The gate continues to **auto-approve** every `0.95` artifact despite a **0% (0/50)** accuracy rate in the auto-approve band!
3. **`MIN_SAMPLES = 20` (sample-level, unstratified):** Can be cleared with **0** samples at `confidence >= threshold`, or in `< 20` runs via multi-round send-backs (L2) or retried retro activities (L1).

### Smallest fix (without changing the four numbers, preserving FR-007)
Keep `20 / 200 / 0.75 / 0.15` intact, and narrow the **population** that earns auto-approval trust:
- Fix L2 (`confidence > EPSILON` and max 1 refusal per `(run_id, gate)`) and L1 (`maximum_attempts=1`).
- **And** either:
  - **(Option A — strictest, smallest diff):** Only score / evaluate calibration on decisions whose confidence is in the actionable band (e.g., `confidence >= gate_cfg.threshold`, or a fixed floor like `0.70` if threshold-independence is required), **or**
  - **(Option B — preserves full-range table visibility):** Keep recording all non-trivial samples, but have `auto_decision_for` / `verdict_for` require that the high-confidence subset (`confidence >= gate_cfg.threshold`) *also* meets `verdict == "calibrated"` (or at least `agreement >= THRESHOLD` with a minimum count) before auto-approving.

---

## L6 — Merge never earns trust, with no rule naming it

**Verdict: Holds with a condition**

### Evidence
Checked every other gate call site in `src/sdlc/`:
- `merge`: `src/sdlc/stages/merge/step.py:533, 627` — neither human gate call passes `confidence`; `"merge"` is not in `_DRIFT_GATES | _FIX_ATTEMPT_GATES` (`src/sdlc/calibration/labels.py:55-56`).
- `task:*`: `src/sdlc/stages/code/step.py:910` — no `confidence`, not in labelled sets.
- `tool_approval`: `src/sdlc/stages/code/step.py:609` — no `confidence`, not in labelled sets.
- `budget`: `src/sdlc/workflows/role_host.py:329` — no `confidence`, not in labelled sets.
- `deploy` / `deploy_failed`: `src/sdlc/stages/deploy/step.py:171, 227` — no `confidence`, not in labelled sets.
- `clarify`: does not call `_gate()` (uses `CLARIFICATION_ASKED/ANSWERED`); `research` (`src/sdlc/stages/research/step.py:385`) — no `confidence`, not in labelled sets.

**The trap (why this is "holds with a condition"):**
In `src/sdlc/calibration/labels.py:112-125`, if an implementer puts FR-003's refusal branch *before* checking whether `g.gate` has an outcome label defined (e.g. `if not g.approved: label = 0.0; elif g.gate in _DRIFT_GATES: ...`), then the moment any future PR passes `confidence` to `merge`'s human gate (`merge/step.py:627`, e.g., for dashboard display) or adds `confidence` to `ResearchBrief` (`gate.py:59`), **refusals will silently start populating the `merge` (or `research`) bucket** — and with L2's `<= 0.15` bug, could even calibrate `merge`!

### Smallest fix
In `calibration_samples_for()` (`src/sdlc/calibration/labels.py`), check `if g.gate not in (_DRIFT_GATES | _FIX_ATTEMPT_GATES): continue` **before** branching on `g.approved` vs refusal (`0.0`). Add a unit test in `tests/calibration/test_calibration_labels.py` asserting that rejected/revised `merge`, `task:T-1`, `budget`, `deploy`, and `clarify` gates *carrying a synthetic `confidence=0.90` and `0.10`* still return `[]`.

---

## Evidence table audit (`/home/maksim/work/kroker-fleet-runs-027`)

Re-derived directly from the 7 scored runs in `/home/maksim/work/kroker-fleet-runs-027/pipeline/bench-deveval-readtime-*/deveval-readtime#opencode#zai-coding-plan-glm-5.3/summary.json` using `plan_drift_label`, `fix_attempt_label(..., 2)`, `_judge_label`, and `EPSILON = 0.15`:

| Run | Outcome | Arch conf / label / Δ | Plan conf / label / Δ | Plan `author_model` |
|---|---|---|---|---|
| `1795129158-432162` | `merged-not-deployed` | `0.72` / `0.8889` / `+0.1689` (miss) | `0.83` / `0.9250` / `+0.0950` (agree) | `None` |
| `1795134695-b884e8` | **`rejected:merge:absolute-gate-failed:security_no_critical`** | `0.72` / `0.9000` / `+0.1800` (miss) | `0.78` / `0.9750` / `+0.1950` (miss) | `None` |
| `1795141018-e3bc19` | `merged-not-deployed` | `0.72` / `0.6786` / `-0.0414` (agree) | `0.74` / `0.9099` / `+0.1699` (miss) | `None` |
| `1795162442-264986` | **`rejected:merge:absolute-gate-failed:lint_clean`** | `0.75` / `0.7000` / `-0.0500` (agree) | `0.85` / `1.0000` / `+0.1500` (agree) | `None` |
| `1795173338-8bc4bd` | `merged-not-deployed` | `0.75` / `0.6923` / `-0.0577` (agree) | `0.82` / `0.7028` / `-0.1172` (agree) | `None` |
| `1795215107-358791` | `merged-not-deployed` | `0.62` / `0.6818` / `+0.0618` (agree) | `0.55` / `0.6814` / `+0.1314` (agree) | `None` |
| `1795227148-689c9e` | `merged-not-deployed` | `0.74` / `0.8889` / `+0.1489` (agree) | `0.82` / `1.0000` / `+0.1800` (miss) | `None` |

**Arithmetic verdict: Holds.** Every single number in `spec.md`'s Evidence table checks out (`14` gates, `0` current samples, arch `5/7 = 0.7143`, plan `4/7 = 0.5714`, all 5 misses have `label > conf`, arch conf `[0.62, 0.75]`, 4/7 plan conf `>= 0.80`, 7/7 plan `author_model = None`).

**Three material defects the table omits:**
1. **Zero `llm_judge` scores in benchmark runs (`arch_j = None`, `plan_j = None` across all 7 runs):** Every one of the 14 labels is a **production proxy** (`fix_attempts` / `plan_drift`), yet `calibration_samples_for(..., benchmarking=True)` (`labels.py:107`) files them into `LabelSource.BENCHMARK` (`|benchmark`). Calling them benchmark-bucketed samples while they contain zero judge scores quietly breaks the spirit of ruling OQ6.
2. **Proxy-vs-software inversion on failed runs:** `fleet-report.md:39-44` reports oracle grades of `0.167` (six runs) and `0.333` (one run), and 2 of the 7 runs failed merge's absolute quality gate (`security_no_critical`, `lint_clean`). Yet `1795162442-264986` (`lint_clean` failure) scores `plan_drift_label = 1.00` and counts as **agreeing**, while `1795134695-b884e8` (`security_no_critical` failure) accounts for **2 of the 5 "underconfidence" misses** (`0.72 vs 0.90`, `0.78 vs 0.975`). Describing `0.72` as "underconfident" on a run that shipped a critical security failure is a proxy artifact, not evidence of model conservatism.
3. **Knife-edge epsilon boundaries:** 2 of the 9 agreeing pairs sit on or within `0.0011` of `EPSILON = 0.15` (arch run 7: `Δ = +0.1489`; plan run 4: `Δ = +0.1500`). The table should disclose this alongside the `n = 7` caveat.
