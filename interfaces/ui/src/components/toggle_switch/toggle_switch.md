# Toggle Switch Component

Renders one boolean setting as a switch (v14 §5.1 run composer and settings;
P:1995, 1199). The caller owns the value and what toggling means; the
component owns the switch semantics, the track and knob, and the disabled
lock.

## Requirements

### TOGGLE_SWITCH-1

Renders a native `button` with `role="switch"`, `aria-checked` mirroring
`modelValue`, and `aria-label` taken from the required `label` prop. [FR-1400]

### TOGGLE_SWITCH-2

Clicking an enabled switch emits `update:modelValue` with the negation of
`modelValue`, once per click; a disabled switch carries `disabled`, emits
nothing, and never changes `aria-checked`. (P:1995) [FR-1400]

### TOGGLE_SWITCH-3

The button contains a stable `track` element and a stable `knob` element; the
track carries `is-on` exactly when `modelValue` is true, which positions the
knob. [FR-1400]

### TOGGLE_SWITCH-4

Geometry and colours (P:1995, 1199): the track is 34×20 at radius-10; the knob
is 14×14 and round, 3px from the top and 3px from the left when off, 17px from
the left when on. The track is `--ink-primary` when on and `--line-strong`
when off; the knob is `--ground-canvas` when on and `--ink-secondary` when
off. [FR-1400]

## Failure modes

A switch without its accessible name leaves the setting unannounced; a
disabled switch that still emits toggles the caller's state behind their back.
