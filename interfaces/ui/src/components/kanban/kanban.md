# Kanban Component

A board of equal columns (v14 §4.1; P:1777-1807): each column a titled
header with its count, the stages it stands for and how many of its cards
wait on a person, then its cards on the shell ground, waiting ones
outlined, and a dashed box when it holds none. Presentational — the
caller maps its wire items onto columns and cards and fills a card's body
through the `card` slot; the optional footer link opens a full board.

## Requirements

### KANBAN-1

The board renders one column per entry, all of equal width and 12px
apart, each with its title and count; a column's `hook`, when given,
replaces the default `kanban-column` test hook. The columns' track is
`repeat(N, minmax(‹minColumn›, 1fr))`: `0` unless `minColumn` is given,
and then no column is narrower than it, so a board too narrow for its
columns grows past its container and the caller scrolls it. An empty
columns array renders no column and no card, without throwing. [FR-023]

### KANBAN-2

Each card is a shell on `--ground-shell` — padding 12px 13px, radius 10,
a 1px `--line` border, a 7px gap between its parts — that carries
`is-waiting` (a `--status-waiting` border) when the card waits on a
person. The `card` slot fills the shell with the card and its column;
without it the default body renders the id, the tag (carrying `tagKind`
as a stable class from the wire status vocabulary), the title and the
meta, each only when present, and never the string `undefined`. A card's
`hook`, when given, replaces the default `kanban-card` test hook.
[FR-023]

### KANBAN-3

The footer link renders only when one is given — its label as the link
text, its `to` as the destination. [FR-023]

### KANBAN-4

The column header pads 0 4px 8px above a 1px `--line` rule: the title at
`--text-lg` and 600, the count in mono `--text-sm` in `--ink-muted`;
when `stages` is given, one line under them in mono `--text-10-5` in
`--ink-muted`, cut with an ellipsis; when `needYou` is above zero, the
line `◉ ‹n› need you` at the right in `--text-xs`, 600, `--status-waiting`.
Neither optional line renders otherwise. [FR-023]

### KANBAN-5

A column without cards shows one dashed box — padding 12px 13px, radius
10, a 1px dashed `--line` border, `--text-sm` in `--ink-muted` — reading
`emptyText` when given and an em dash otherwise. [FR-023]

## Failure modes

The board never invents a column, a count, a stage line or a card;
everything visible comes from the props. The link never renders a
default destination.
