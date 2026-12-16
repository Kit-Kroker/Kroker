# Principal Avatar Component

Renders any acting principal (FR-X-010, v14 §0): a person, Kroker (the system),
or an agent session acting on behalf of a project or named person.

## Requirements

### PRINCIPAL_AVATAR-1

`kind="person"` carries `cmp-principal-avatar-person` and renders a circular
avatar mark showing up to two uppercase initials derived from `name`. [FR-X-010]

### PRINCIPAL_AVATAR-2

`kind="kroker"` carries `cmp-principal-avatar-kroker` and renders a solid
filled square mark — filled `--ink-primary` at radius `var(--radius-3)`
(P:1413-1415). [FR-X-010]

### PRINCIPAL_AVATAR-3

`kind="agent"` carries `cmp-principal-avatar-agent`: a square mark at radius
`var(--radius-sm)` with a 1px dashed `--line-strong` border on a
`--ground-raised` fill, its text in `--ink-secondary` holding the first two
alphanumerics of `name`, upper-cased (P:5040-5042) — name `builder-2` marks
`BU` (the `id` is never used: session ids all start `ses_`, so every mark
would read `SE`). The label names the session in monospace at
`var(--text-md)`/500, carries the `"agent"` chip (10.5px, radius
`var(--radius-md)`, border and text `--status-running`), and
`"on behalf of <onBehalfOf>"` when `onBehalfOf` is set. [FR-X-010]

### PRINCIPAL_AVATAR-4

An unknown `kind` degrades safely with `cmp-principal-avatar-unknown` and shows
the raw `kind` value in a neutral chip without throwing. [FR-X-016]

### PRINCIPAL_AVATAR-5

Mark sizes (P:5040-5042): `sm` renders a 20×20 mark with 9.5px/600 type, `md`
a 22×22 mark with 10px/600 type. [FR-X-010]

## Failure modes

Rendering an agent session without its dashed square mark or `"on behalf of"`
attribution obscures principal accountability (FR-X-010). Throwing on a future
principal kind breaks forward compatibility (FR-X-016).
