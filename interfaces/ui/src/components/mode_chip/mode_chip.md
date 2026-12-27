# Mode Chip Component

Displays a run's execution mode wherever a run appears (FR-X-008, v14 §0):
Chain (neutral) or Swarm (running), with safe fallback for unknown modes.
The words come from `modeLabel.ts`; a surface that writes the mode as plain
text (the Work table, 027 T1702) imports `modeLabel` instead of repeating them.

## Requirements

### MODE_CHIP-1

`mode="chain"` carries `cmp-mode-chip-chain` and renders the neutral label
`"Chain"` in `--ink-muted` behind a `--line` border. [FR-X-008]

### MODE_CHIP-2

`mode="swarm"` carries `cmp-mode-chip-swarm` and renders `"Swarm"` with the
running status colour for border and text, on a transparent background. [FR-X-008]

### MODE_CHIP-3

Any unknown `mode` carries `cmp-mode-chip-unknown`, renders the raw `mode`
string safely without throwing, and reads like the neutral chain chip. [FR-X-016]

### MODE_CHIP-4

Every chip renders 10.5px sans at radius `var(--radius-5)` with a transparent
background — no tinted fills (P:718, 4435). [FR-X-008]

## Failure modes

Throwing on a future run mode or omitting the mode chip hides whether a run
follows a fixed graph or a dynamic swarm.
