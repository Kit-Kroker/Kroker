# Button Component

Renders one action. The caller owns what the action does and when it is busy;
the component owns the six variants, three sizes, and the disabled/busy lock.

Use one `primary` per surface for the action the surface exists for
("Run this version", "Send answer"); `secondary` for the rest; `ghost` for
low-weight actions in dense rows; `danger` for actions that end or discard
work ("Reject", "Abort task"); `pill` for starter chips (P:731); `send` for
the composer's round send icon button (P:742, 811, 4647).

## Requirements

### BUTTON-1

A Button carries its variant and size as stable classes, `cmp-button-<variant>`
and `cmp-button-<size>` — variants `primary|secondary|ghost|danger|pill|send`,
sizes `sm|md|lg`. [FR-1400]

### BUTTON-2

While `disabled` or `busy`, the native button is disabled and no `click` is
emitted; `busy` also sets `aria-busy`. [FR-1400]

### BUTTON-3

A Button renders `type="button"` unless told otherwise, so it never submits an
enclosing form by accident. [FR-1400]

### BUTTON-4

`send` is an icon button: it renders its slot content (e.g. `↑`) and takes its
accessible name from the `aria-label` attribute, which falls through to the
native button. (P:742) [FR-1400]

### BUTTON-5

v14 styling (P:796, 2080, 1691, 731, 742, 4364): md pads 6px 13px at radius
`var(--radius-7)` with 13px/500 type; sm pads 4px 10px at radius-6 with 11px;
lg pads 9px 16px at `var(--radius-md)` with 13.5px. `primary` fills and
borders `--ink-primary` with `--ink-inverse` text; `secondary` is transparent
behind a `--line-strong` border with `--ink-primary` text; `ghost` is
transparent, borderless, `--ink-secondary`; `danger` is transparent behind
`--line-strong` with `--status-failed` text. `pill` pads 5px 11px at radius-md
(8px) with a `--line-strong` border on `--ground-shell`, `--ink-secondary`
text at 12px. `send` is 34×34, round, borderless, 15px/700, filled
`--ink-primary` with `--ink-inverse` text. [FR-1400]

### BUTTON-6

Disabled styling: `send` renders `--line-strong` background with
`--ink-muted` text at full opacity; every other variant dims to opacity 0.45.
(P:4364) [FR-1400]

## Failure modes

Busy state is caller-owned; the component never clears it.
