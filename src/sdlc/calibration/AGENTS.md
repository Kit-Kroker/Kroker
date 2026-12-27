# calibration/ — editing rules

This package exists because of audit row 8: a proposer's self-reported
`confidence` could skip a human gate with nothing behind it. See
`docs/superpowers/specs/2026-09-10-c7-confidence-gate-design.md`.

**`auto_decision_for` takes the calibration verdict as a required parameter.**
Do not give it a default. A default makes "no evidence was fetched"
indistinguishable from "the evidence passed" — the same defect, one layer up.

**The deterministic verdict is a required parameter too — same no-default
rule.** A gate with no provider passes vacuously (`Verdict.vacuous()`); a
provider that ran and failed never passes, whatever the confidence and the
bucket say.

**`insufficient_data` is not an error state.** Cold-start buckets, unknown
models, and failed lookups all resolve to it, and it is treated exactly like
`uncalibrated` at the decision. Never collapse it into either neighbour.

**Never pool `LabelSource` populations.** The source is folded into
`bucket_key` so pooling requires building a different key on purpose. A
judge-backed label and a proxy-backed label are not the same measurement.

**No gate name is special-cased.** The merge gate does not auto-approve
because it is never sampled (no ledger row is written for it —
`CalibrationSample.outcome_label` is NOT NULL, so an unlabelled row cannot
exist), not because any code knows its name. Keep it that way — a named rule
is a rule someone can delete.

**A sample is every observed gate decision, whoever decided it (028).** SOFT
and HARD gates are both scored (FR-004): a HARD gate gathers evidence before
the switch to SOFT and still always asks, because the policy never decides one
(row 5).
`calibration_samples_for` applies the ordered scoring rule in
`.specify/specs/028-calibration-cold-start/data-model.md`; the first row that
matches wins. A person's approval gets the same outcome label as the policy's
(FR-002). No confidence, no author model, no outcome label, a timeout, a
policy decision on a HARD gate or a policy refusal each give no sample. A
person's rejection or send-back is a sample with outcome 0.0 (FR-003), and a
judge score never replaces it: scoring only approvals would make a model look
better than it is. Never
restore the old "SOFT and policy only" filter: it made an empty ledger
permanent. A decision without an author model is never a sample (ruling OQ4).

**A verdict counts only samples at or above the gate's threshold (ruling G1).**
Every sample is recorded; the ledger filters by `min_confidence` BEFORE the
window of 200, and a lookup without a threshold answers `insufficient_data`.
The threshold is read in one place, `VerdictInput.at_gate_threshold`, so the
ledger's comparison is the gate's own (`>=`, as in `auto_decision_for`).

**Retro writes under a patch marker.** The ledger write runs only when there
are samples and `workflow.patched("028-score-observed-gates")` answers true:
a run recorded before 028 must schedule no new command (FR-012). The write has
one attempt, because a retry can store a batch twice.

**`labels.py`, `verdict.py`, `decision.py` and `models.py` are pure.** No
`temporalio`, no I/O, no `ctx`. SQLite lives in `store.py`, reached only
through `activities.py`.

**The agreement constants are a starting position.** `THRESHOLD` and
`EPSILON` are inherited from the rubric-judge loop, which tuned them against
a different population (ruling OQ9(3)). Re-derive them from real collected
samples; do not treat the current values as settled.
