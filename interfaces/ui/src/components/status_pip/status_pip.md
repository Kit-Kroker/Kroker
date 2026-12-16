# Status Pip Component

Renders a compact mark representing a run, stage or task lifecycle status.
The caller owns status mapping and selection of status kind; the component
owns the visual representation, sizing, styling classes, and pulsing animations.

Kinds (v14 §1.1): `running`/`in_progress`, `blocked`/`waiting`, `queued`,
`failed`/`rejected`, `done`/`completed`, `pending`, `quarantined`,
`idle`/`skipped` — the union of run status and the board's `TaskStatus`.

## Requirements

### STATUS_PIP-1

A Status Pip renders an 8×8 dot (S §1.1; P:76) carrying its status kind as a
stable class, `cmp-status-pip-<kind>`, independent of the token color that
class resolves to. [FR-1404]

### STATUS_PIP-2

The `running` and `blocked` states are the only marks that pulse when active. [FR-1404]

### STATUS_PIP-3

`pending` and `quarantined` render hollow (a ring, no fill), so the two
states that mean "nothing is happening" read apart from every filled state
without a sixth colour. [FR-1404]

### STATUS_PIP-4

The filled kinds ride the status tokens (v14 §1.1): `waiting` and `blocked`
in `--status-waiting`, `running` in `--status-running`, `failed` and
`rejected` in `--status-failed`, `done` and `completed` in `--status-done`. [FR-1404]

### STATUS_PIP-5

`queued` renders hollow like the not-started states — a 1.5px inset ring in
`--status-running` (P:76): work that is waiting to start, not yet running. [FR-1404]

## Failure modes

An unknown status kind falls back to an unstyled mark or caller error; the component
accepts any kind string and emits `cmp-status-pip-<kind>`. A queued pip that
renders filled would read as running work that nobody started.
