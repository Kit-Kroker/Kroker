# Decision Card Component

The v14 decision detail (v14 §3, both decision tables; P:2053-2107): a
720px pane card with the kind pill, title, routing lines, facts framed by
zone, an optional answer text, an optional locked-tests toggle, the
actions with their outcomes in view, the chat row, the collapsible
technical details, and the decided line. Presentational — the caller maps
the wire decision onto props and turns `act` into exactly one client call.

## Requirements

### DECISION_CARD-1

The root is a 720px-max column with an 18px gap and no border, background
or shadow of its own. The head shows the kicker pill — 2px 8px padding,
radius-5, `--status-waiting-tint` ground, `--status-waiting` text, 600,
`--text-sm` — beside the schema in `--ink-muted` at `--text-sm`, 10px
apart, baseline centred. [FR-DEC-020]

### DECISION_CARD-2

The title reads 22px/600 with a 10px top margin, line-height 1.3 and
pretty wrapping. The where line and, below it, the waiting and deadline
lines read `--text-sm` in `--ink-muted`; where carries a 6px top margin,
waiting reads `Waiting on ‹names›` or `No one holds ‹role›`, deadline
reads `No-answer deadline: ‹value›`; lines absent from the props render
nothing. [FR-DEC-013, FR-DEC-020]

### DECISION_CARD-3

The lead reads 15px with line-height 1.55 in `--ink-primary`, and renders
only when given. [FR-DEC-020]

### DECISION_CARD-4

The facts lay out as a 130px / minmax(0,1fr) grid with 10px row and 16px
column gaps at 13.5px/1.5 — keys in `--ink-muted`, values in
`--ink-primary`, mono-flagged values in `--font-mono`. A field flagged
`pre` is prose and keeps its line breaks (a proposal's Now, Proposed and
Why). Facts that carry a
zone group inside one TrustZoneFrame per zone present, in zone order.
[FR-DEC-022, FR-DEC-023, FR-DEC-045]

### DECISION_CARD-5

The text block renders only when `text` is given: the label at
`--text-sm` in `--ink-muted` with a `required` marker when required, above
a textarea at least 96px tall, padding 11px 13px, radius-9, a 1px
`--line-strong` border on `--ground-canvas`, 13.5px/1.5, vertically
resizable. [FR-DEC-010]

### DECISION_CARD-6

The toggle renders only when `toggle` is given: the design system toggle
switch beside the label at `--text-md` in `--ink-secondary`, aligned to
the start. The label is part of the control: a click on it flips the
switch too, unless `busy`, which ignores it. [FR-DEC-010]

### DECISION_CARD-7

The actions wrap in rows with a `--space-2` gap; each button pads 9px
16px at radius-md with 13.5px/500 type. `primary` sits on `--ink-primary`
with `--ink-inverse` text, `default` is transparent behind a 1px
`--line-strong` border with `--ink-primary` text, `danger` is transparent
behind a 1px `--status-failed` border with `--status-failed` text. A
non-empty `title` becomes the button's title attribute; an action with
`needsText` is disabled while the current text is blank. [FR-DEC-010]

### DECISION_CARD-8

A click on an enabled action emits `act(id, text, toggle)` with the
action id, the current text and the toggle state. `busy` disables every
action; a disabled action emits nothing. [FR-301, FR-302]

### DECISION_CARD-9

The outcomes list one `--text-sm` `--ink-secondary` line per action that
carries a title — `‹label› — ‹effect›` with the label in `--ink-primary`
at weight 500 — in a 4px-gap column, the note under them in `--ink-muted`.
Actions without a title show no outcome line and no title attribute.
[FR-DEC-020]

### DECISION_CARD-10

The chat row renders only when `chat` is set: an `Open the chat →` button
padding 7px 13px at radius-7 behind a 1px `--line-strong` border at
`--text-md`, then the also-sent line at `--text-sm` in `--ink-muted`, 12px
apart. [FR-DEC-009]

### DECISION_CARD-11

The technical details open under a 1px `--line` top border with 12px top
padding: a borderless `‹Technical details ▾›` / `▴` text button at
`--text-sm` in `--ink-muted`, carrying `aria-expanded`, that toggles a mono
`--text-xs` `--ink-muted` block with 6px gaps and 1.5 line-height of
`‹k› · ‹v›` rows, then the foot line. [FR-DEC-020]

### DECISION_CARD-12

When `answered` is set the actions, text block and toggle render nothing
and a line `‹name› decided · ‹outcome›` reads in `--status-done`. An
`error` renders as a line above the actions. [FR-DEC-008]

## Failure modes

The card never invents a default action, a default text or a consequence
string; everything visible comes from the props. A card stripped of its
chrome stays legible on any ground the pane supplies.
