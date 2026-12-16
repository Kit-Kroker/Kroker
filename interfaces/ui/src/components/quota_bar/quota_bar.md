# Quota Bar Component

Displays bounded resource usage (`used / limit` + optional unit) with visual
thresholds for normal, warning (`>= 80%` by default), and exceeded states
(FR-SWM-030, FR-GW-015, v14 §6.2 / §8.5).

## Requirements

### QUOTA_BAR-1

Renders `label`, formatted usage (`<used> / <limit>` with optional `unit`) in
monospace at `var(--text-sm)` (P:1146), and a `role="progressbar"` element
with `aria-valuenow`, `aria-valuemin="0"`, and `aria-valuemax`, with fill
width clamped between `0%` and `100%`. [FR-SWM-030]

### QUOTA_BAR-2

When usage ratio is below `warnAt` (default `0.8`), the root carries
`cmp-quota-bar-normal` and the fill renders `--ink-secondary` (P:1651). [FR-SWM-030]

### QUOTA_BAR-3

When usage ratio is `>= warnAt` and `< 1`, the root carries
`cmp-quota-bar-warn` and shifts to the waiting colour. [FR-SWM-030]

### QUOTA_BAR-4

When usage ratio is `>= 1` (or `limit <= 0` with `used > 0`), the root carries
`cmp-quota-bar-exceeded`; when `limit <= 0` and `used <= 0`, fill width is `0%`
without `NaN`. [FR-GW-015]

### QUOTA_BAR-5

The track is a 4px rail at radius `var(--radius-2)` on `--ground-raised`
(P:1053). [FR-SWM-030]

## Failure modes

Dividing by a zero limit without a guard produces `NaN%` width. Omitting the
threshold warning class hides approaching swarm or Brain storage bounds.
