# Data model: Calibration cold start (Q1)

No stored shape changes. `gate_calibration` keeps its columns on both backends.

## Scoring rule

Applied to each gate decision in the run summary. The first matching row wins.

| # | Condition | Sample |
|---|---|---|
| 1 | Policy is neither `soft` nor `hard` (a missing policy reads `?`) | none |
| 2 | No confidence, or no author model | none |
| 3 | The gate has no outcome label (anything but architecture and plan) | none |
| 4 | Decided by `timeout`, or the decider is missing (`?`) | none |
| 5 | Decided by `policy` on a HARD gate | none |
| 6 | Decided by `policy` and not approved | none |
| 7 | A person did not approve (rejected or sent back) | outcome 0.0 |
| 8 | Approved, and the outcome was measured | the C7 label |
| 9 | Approved, and nothing was measured | none |

Row 3 uses the existing label sets, so no rule names the merge gate. In row 8 a benchmark judge score still takes precedence over the proxy; it never replaces the 0.0 of row 7.

## Verdict lookup

| Field | Meaning |
|---|---|
| `gate`, `bucket_key` | as today |
| `min_confidence` | the gate's threshold. Optional only so that lookups scheduled before the upgrade still decode. When it is missing the answer is `insufficient_data` |

The ledger filters by `confidence >= min_confidence` first and then takes the newest 200. The comparison matches the one in `auto_decision_for`.

## Bucket states

| From | To | When (samples at or above the threshold) |
|---|---|---|
| `insufficient_data` | `calibrated` or `uncalibrated` | the 20th sample arrives |
| `uncalibrated` | `calibrated` | agreement reaches 75% in the window |
| `calibrated` | `uncalibrated` | agreement falls below 75% |

Raising or lowering the threshold changes which samples count, so a bucket's state can change without a new sample.

## Bucket summary (operator table)

It gains `recorded`, the bucket's total samples at any confidence. `n`, agreement and verdict are computed at the requested threshold.
