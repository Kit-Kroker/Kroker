# Principal Avatar Component

Renders any acting principal (FR-X-010, v14 §0): a person, Kroker (the system),
or an agent session acting on behalf of a project or named person.

## Requirements

### PRINCIPAL_AVATAR-1
`kind="person"` carries `cmp-principal-avatar-person` and renders a circular
avatar mark showing up to two uppercase initials derived from `name`. [FR-X-010]

### PRINCIPAL_AVATAR-2
`kind="kroker"` carries `cmp-principal-avatar-kroker` and renders a solid
filled square mark. [FR-X-010]

### PRINCIPAL_AVATAR-3
`kind="agent"` carries `cmp-principal-avatar-agent`, renders a dashed square
mark, the monospace session identifier (`id` or `name`), an `"agent"` chip,
and `"on behalf of <onBehalfOf>"` when `onBehalfOf` is set. [FR-X-010]

### PRINCIPAL_AVATAR-4
An unknown `kind` degrades safely with `cmp-principal-avatar-unknown` and shows
the raw `kind` value in a neutral chip without throwing. [FR-X-016]

## Failure modes

Rendering an agent session without its dashed square mark or `"on behalf of"`
attribution obscures principal accountability (FR-X-010). Throwing on a future
principal kind breaks forward compatibility (FR-X-016).
