# Toasts Component

Renders a transient floating stack of notification messages in the viewport.
The caller owns notification lifecycle, queuing and content; the component
owns the stack placement above every overlay, the toast card, the kind
colouring and the live-region roles. Auto-dismiss durations are the shell's
(FR-X-012: success 2.8s, failed 5.2s).

## Requirements

### TOASTS-1

A Toasts stack renders every supplied toast item in supplied order. [FR-1400]

### TOASTS-1.1

An empty toasts list renders nothing at all and takes up no layout space. [FR-1400]

### TOASTS-2

The stack is fixed to the viewport, centred horizontally, its bottom edge
52px above the viewport bottom (P:2624-2627), and its z-index sits above the
command palette and every modal. [FR-X-012]

### TOASTS-3

A toast's kind maps to a stable class `cmp-toast-<kind>` (`done`, `running`,
`waiting`, `failed`, `idle`; the class names are unchanged). Colours (v14
§1.3; P:2624-2627): the default kinds — `done`, `running`, `waiting`, `idle`
and kind-less toasts — render `--ink-primary` ground with `--ink-inverse`
text; `failed` renders `--status-failed` ground with `--ink-inverse` text. A
failed toast carries `role="alert"`, every other toast `role="status"`. [FR-X-012]

### TOASTS-5

A toast card: max-width 900px, padding 10px 16px, radius `var(--radius-9)`,
13px/500 sans type, the overlay shadow, and no left accent border (P:2624-2627). [FR-1400]

## Failure modes

An empty or undefined toasts array renders an empty container with no DOM children.
