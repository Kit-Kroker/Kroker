# Trust Zone Frame Component

Visually separates agent-writable content from system-owned verdicts and
scores (FR-X-011, v14 §0).

## Requirements

### TRUST_ZONE_FRAME-1
`zone="agent"` carries `cmp-trust-zone-agent` with a dashed border and defaults
its header label to `"Agent zone · agents may write"`. [FR-X-011]

### TRUST_ZONE_FRAME-2
`zone="system"` carries `cmp-trust-zone-system` with a solid border and defaults
its header label to `"System zone · only Kroker writes"`. [FR-X-011]

### TRUST_ZONE_FRAME-3
On `zone="system"`, `verifiedBy` renders `"Verified by <verifiedBy>"` inside
`.cmp-trust-zone-verified`; on `zone="agent"`, verification attribution is
never rendered even if `verifiedBy` is passed. [FR-X-009, FR-X-011]

## Failure modes

Rendering a verification badge inside an agent zone or dropping the dashed vs
solid border distinction blurs agent-written claims with system verdicts.
