# Mode Chip Component

Displays a run's execution mode wherever a run appears (FR-X-008, v14 §0):
Chain (neutral) or Swarm (running tint), with safe fallback for unknown modes.

## Requirements

### MODE_CHIP-1
`mode="chain"` carries `cmp-mode-chip-chain` and renders the neutral label
`"Chain"`. [FR-X-008]

### MODE_CHIP-2
`mode="swarm"` carries `cmp-mode-chip-swarm` with the running status colour
and renders `"Swarm"`. [FR-X-008]

### MODE_CHIP-3
Any unknown `mode` carries `cmp-mode-chip-unknown` and renders the raw `mode`
string safely without throwing. [FR-X-016]

## Failure modes

Throwing on a future run mode or omitting the mode chip hides whether a run
follows a fixed graph or a dynamic swarm.
