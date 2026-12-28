# Retro Stage

The retro stage (Stage 14, E-32) fires on every terminal execution path of the pipeline workflow.
It finalizes run observability, records the terminal stage outcome, updates episodic memory,
and exports all run artifacts and session logs for auditing and dashboards.

The caller (the workflow's run / `_retro`) coordinates top-level workflow completion,
builds the `RunSummary` envelope from in-flight run trace events, and handles top-level return strings.
The retro stage owns emitting terminal lifecycle events, memory retention of the run summary,
nightly reflection triggers, artifact bundle export, and session retention policy enforcement.
Retro is best-effort with one exception: failures within retro activities or retention
operations are trapped and never modify the final workflow outcome string, but a run export
that exhausts its retry budget fails the run (`RunExportLost`, O3) — a run is never reported
`deployed` with its export missing (T118's finding D3b, 027 T225).

## Requirements

### RETRO-1.1
The retro step receives a `StageContext` protocol and required collaborators as keyword
arguments, and never receives the workflow instance or calls a gate directly. [FR-101]

### RETRO-1.2
The retro step emits a `RUN_FINISHED` event recording the final run outcome, and when memory
is enabled, emits a `MEMORY_RETAINED` event for `run_summary`. [E-32]

### RETRO-1.3
When memory is enabled, the retro step retains the `RunSummary` via `ctx.retain` and triggers
episodic reflection for the project memory bank via the `reflect` activity. [E-32, E-13]

### RETRO-1.4
The retro step invokes `export_run_artifacts` under the store retry budget (O1) and executes
`apply_session_retention`, applying retention rules (`keep_full_transcripts`) to preserve full
transcripts on non-deployed runs, runs with fix attempts, or benchmark executions. The export
is the one side effect that is not best-effort: when its budget is exhausted the step raises
`RunExportLost` and the run fails through the existing failure path, with no new outcome
value. [E-32, E-38, O3]

### RETRO-1.5
The slice exports `step`, `RunExportLost` and `ACTIVITIES = []`. Retro operations other than
the run export execute under best-effort guarantees: their internal activity failures or
exceptions are trapped so the run outcome is never changed. [E-32, O3]

### RETRO-1.6
Retro scores the run's observed gate decisions on SOFT and HARD gates alike, whoever made them (028; before 028 only the policy's own SOFT approvals). A HARD gate gathers evidence before the switch to SOFT and still always asks (FR-004). For every gate in `RunSummary.gates` it applies the scoring rule of 028 (`.specify/specs/028-calibration-cold-start/data-model.md`, first match wins): a policy that is neither SOFT nor HARD, a missing confidence or author model, a gate with no outcome label (anything but plan and architecture), a timeout or missing decider, and a policy decision on a HARD gate or that is not an approval each give no sample. A person's rejection or send-back gives a sample with outcome 0.0 (FR-003): a person stopped the artifact, and a judge score never replaces that 0.0; the gate still needs an outcome label, so the merge gate and the task, budget, deploy and clarify gates give nothing, refused or not. An approval with a measured outcome gives the C7 label: plan-drift ratio for the plan gate, capped fix-attempt ratio for the architecture gate, the judge score in preference to either when benchmarking. A decision with no author model gives no sample (ruling OQ4): authorless decisions must not pool into one bucket. Each sample is appended as `(gate, bucket_key, confidence, outcome_label)` to the calibration ledger in ONE activity with ONE attempt (a retry can store a batch twice). The write runs only when there are samples AND the patch marker `028-score-observed-gates` is taken; a history recorded without the marker therefore schedules no command, as every earlier run did. Best-effort like every other retro side effect: a ledger outage is swallowed and the run's outcome is unchanged (RETRO-1.5). [C7, 028]

### RETRO-1.7
The `RunSummary` the retro step retains carries raw operator-time inputs: each human-facing gate round records `raised_at` (when the gate opened for a human, keyed from `GATE_AWAITED`), and each clarification records `raised_at` and `answered_at`. Summaries written by this builder set `operator_instrumented = true`; earlier summaries leave the marker false and are reported as "not measured", never as zero. The step stores raw times only: the engagement cap and the per-run derivation live in the benchmark rollup, so changing the cap never requires a re-run. [025 FR-001–FR-005]

## Failure modes

- **Memory backend down**: `reflect` or `retain` fails due to network or service unavailability; trapped so the workflow completes successfully.
- **Export store or directory failure**: `export_run_artifacts` retries under O1's budget and, when it is exhausted, raises `RunExportLost`; the run fails through the existing failure path instead of reporting itself `deployed` with the export missing (O3, T225).
- **Retention activity failure**: `apply_session_retention` fails; trapped so the run outcome is preserved.
