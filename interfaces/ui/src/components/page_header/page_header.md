# Page Header Component

Renders one page's title row: the page title, an optional subtitle beneath
it, and optional actions (buttons, links) aligned right in the title row
(v14 §3, P:2025-2026). The caller owns the words and the actions; the
component owns the hierarchy and alignment.

## Requirements

### PAGE_HEADER-1

The title renders as the page's `h1` at 24px/600 with margin 0
(P:2025-2026). [FR-1400]

### PAGE_HEADER-2

With a `subtitle`, it renders 6px above-aligned beneath the title at 13.5px
in `--ink-secondary` (P:2025-2026). [FR-1400]

### PAGE_HEADER-3

The `actions` slot renders right-aligned in the title row. [FR-1400]

## Failure modes

A page header that wraps its actions under the title breaks the v14 row
rhythm; the row keeps one line.

### PAGE_HEADER-4

With `titleTestid`, the `h1` carries it as `data-testid`, so a screen keeps
its standing hook (`inbox-title`, `work-title`, `settings-title`) when its
title moves into this primitive; without it the `h1` carries no testid. [FR-1400]

### PAGE_HEADER-5

A `subtitle` slot replaces the `subtitle` string where the words carry markup
(a link), and `subtitleTestid` puts the screen's standing hook on the subtitle
line in either form. [FR-1400]
