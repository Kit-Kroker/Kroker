# CommandPalette Component

The ⌘K command palette (v14 §1.2; P:2247-2261, 4079, 5580-5581). A pure
overlay: the app supplies the command list and runs what the user picks;
the palette owns filtering, the keyboard highlight and closing.

## Requirements

### COMMAND_PALETTE-1

With `open: false` the palette renders nothing at all — no backdrop, no
commands. [US8, FR-053]

### COMMAND_PALETTE-2

With `open: true` every command renders with its label and, when set,
its hint.

### COMMAND_PALETTE-3

Typing filters commands by label, case-insensitively; a filter that
matches nothing renders zero commands, and Enter then runs nothing. A
new filter resets the highlight to the first match.

### COMMAND_PALETTE-4

ArrowDown and ArrowUp move the highlight and clamp at the ends (no
wrap); Enter emits `run(id)` with the highlighted command's id.

### COMMAND_PALETTE-5

Escape and a backdrop click each emit `close`.

### COMMAND_PALETTE-6

The open palette is a centred overlay: the `--backdrop` backdrop pads 150px
from the top (P:2247) and holds a 620px card rounding at radius-14 on
`--ground-raised` behind a 1px `--line` border with the `--shadow-overlay`
shadow (P:2248). [v14 §1.2, FR-SH-005]

### COMMAND_PALETTE-7

The search input pads 18px 20px in 16px sans `--ink-primary` above a 1px
`--line` bottom border, shows the placeholder `Search commands…` and carries
the accessible name `Search commands` (P:2249).

### COMMAND_PALETTE-8

The list scrolls at a 420px max height with 6px padding (P:2250); rows pad
10px 14px at radius-md with a 12px gap and 14px sans type, the hint at 12px
in `--ink-muted`; the highlighted row sits on `--ground-canvas`, and pointing
a row with the mouse moves the highlight there (P:2251). [v14 §1.2]

### COMMAND_PALETTE-9

An optional `shortcutHint` renders beside the input as `.shortcut-hint` at
12px in `--ink-muted`; the console passes this platform's single key,
`formatShortcut('Mod+K')` — `Ctrl+K` or `⌘K` (v14 §0 platforms, FR-X-013).

### COMMAND_PALETTE-10

Opening the palette (`open` false→true) focuses the input; closing returns
focus to the element that was focused before it opened. A palette that
mounts already open steals no focus. (P:4079) [FR-SH-005]

### COMMAND_PALETTE-11

Arrowing keeps the highlighted row scrolled into view. (P:5580-5581)

## Failure modes

An empty hint or description renders as nothing, never the string
`undefined`.
