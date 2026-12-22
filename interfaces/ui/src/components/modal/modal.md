# Modal Component

Renders a modal dialog over the console: backdrop, centred-top dialog with
title and close affordance, a body slot and an optional footer slot. The
caller owns `open` and what close means; the component owns the chrome, the
close affordances and the focus contract.

## Requirements

### MODAL-1

With `open` false the component renders nothing. With `open` true it renders
a root backdrop (`cmp-modal`, `data-testid="modal-backdrop"`) with
`background: var(--backdrop)`, fixed to cover the viewport, whose content is
top-aligned with 150px of top padding (P:2422-2425), or with the `top` prop's
pixels when a caller gives one — a taller form sits higher (027 T1704,
P:5215).

### MODAL-2

The backdrop holds a `role="dialog"` element with `aria-modal="true"`,
`aria-labelledby` pointing at the title element, radius `var(--radius-14)`,
`--ground-raised` ground, a 1px `--line` border and `--shadow-overlay`
(P:2496-2497). The `size` prop selects the dialog width — `md` 620px, `lg`
760px, `xl` 860px, default `md` — as `cmp-modal-<size>`. Attributes given
to the component land on the dialog, not on the backdrop, so a screen can
name its own dialog; the backdrop keeps its `modal-backdrop` hook.

### MODAL-3

The dialog header carries the `title` in `var(--text-xl)`/600 and a close
button with `aria-label="Close"`. [FR-1400]

### MODAL-4

The body pads 20px 22px 18px with a 16px gap and renders the default slot; an
optional footer slot renders beneath it on `--ground-shell` behind a 1px
`--line` rule (P:2485). [FR-1400]

### MODAL-5

Three affordances emit `close`: the close button, the Escape key, and a click
on the backdrop — a click inside the dialog never does. [FR-1400]

### MODAL-6

On open, focus moves into the dialog and Tab/Shift+Tab wrap inside it; on
close, focus returns to the element that was focused before. With `inline`
true the modal renders in flow (position relative, no top padding) for
previews, with no focus movement or trap. [FR-1400]

## Failure modes

A modal that forgets focus return strands keyboard users outside the dialog;
a backdrop click handler on the dialog itself closes while the caller
interacts with content.
