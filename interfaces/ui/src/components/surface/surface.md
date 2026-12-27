# Surface Component

Renders a surface at one of three elevations: a flat card, a raised `panel`,
or a floating `overlay` (popover, menu, tooltip, decision card, command
palette). The caller owns placement and content; the component owns ground,
line, radius and shadow, so every container in the console looks like one
family.

## Requirements

### SURFACE-1

A Surface carries its elevation as a stable class — `cmp-surface-flat`,
`cmp-surface-panel` or `cmp-surface-overlay` (v14 §0; P:1053, 713, 2249):
`flat` rounds at `var(--radius-10)` on `--ground-shell`; `panel` rounds at
`var(--radius-14)` on `--ground-shell`; `overlay` rounds at
`var(--radius-14)` on `--ground-raised` and casts `--shadow-overlay`. Every
elevation carries a 1px `--line` border. [FR-1400]

### SURFACE-2

A Surface renders as the element named by `as` (default `div`), so a menu
can be a `ul` and a card an `article` without a wrapper. [FR-1400]

### SURFACE-3

A Surface carries its padding step as `cmp-surface-pad-<none|sm|md>`; `sm`
pads 6px and `md` pads 12px 14px (P:713); menus use `sm` so their rows reach
the edge. [FR-1400]

## Failure modes

Placement is caller-owned: an overlay Surface with no positioning renders in
flow, which is what the showcase shows.
