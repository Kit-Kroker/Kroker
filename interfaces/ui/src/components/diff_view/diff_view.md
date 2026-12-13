# Diff View Component

Renders unified line diffs for Brain document versions, Lab experiment diffs,
and pipeline/agent draft changes (v14 §6.2, §7.2, §17.1).

## Requirements

### DIFF_VIEW-1
When `path` is provided, renders a header containing the monospace file path
and `+<adds>` / `−<removes>` counts computed from `lines`. [FR-BRN-005]

### DIFF_VIEW-2
Renders every line in monospace with a `+`, `−`, or space prefix and
`cmp-diff-line-<kind>` class using plain text interpolation (never `v-html`).
[FR-BRN-005]

### DIFF_VIEW-3
When any line provides `oldLine` or `newLine`, renders line-number gutters for
every row. [FR-BRN-005]

### DIFF_VIEW-4
When `lines` is empty, renders `.cmp-diff-empty` with `emptyText`. [FR-X-018]

## Failure modes

Using `v-html` on diff content opens XSS when rendering untrusted Brain edits
or code diffs. Missing empty-state handling leaves a blank box.
