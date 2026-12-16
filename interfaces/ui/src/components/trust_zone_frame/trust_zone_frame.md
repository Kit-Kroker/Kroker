# Trust Zone Frame Component

Visually separates agent-writable content from system-owned verdicts and
scores (FR-X-011, v14 §0).

## Requirements

### TRUST_ZONE_FRAME-1

`zone="agent"` carries `cmp-trust-zone-agent` with a 1px dashed
`--line-strong` border, a transparent background, radius `var(--radius-10)`,
and defaults its header label to `"Agent zone · agents may write"` in
`--status-running` (P:5044). [FR-X-011]

### TRUST_ZONE_FRAME-2

`zone="system"` carries `cmp-trust-zone-system` with a 1px solid `--line`
border, a transparent background, radius `var(--radius-10)`, and defaults its
header label to `"System zone · only Kroker writes"` in `--status-done`
(P:1550). [FR-X-011]

### TRUST_ZONE_FRAME-3

On `zone="system"`, `verifiedBy` renders `"Verified by <verifiedBy>"` inside
`.cmp-trust-zone-verified`; on `zone="agent"`, verification attribution is
never rendered even if `verifiedBy` is passed. [FR-X-009, FR-X-011]

### TRUST_ZONE_FRAME-4

The zone label renders 10.5px sans (P:5044). [FR-X-011]

## Failure modes

Rendering a verification badge inside an agent zone or dropping the dashed vs
solid border distinction blurs agent-written claims with system verdicts.
