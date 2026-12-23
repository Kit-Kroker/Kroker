# Graph Canvas Component

Renders a pipeline graph as nodes with typed ports and directed edges, in one
of two modes: editable (a draft) or read-only with run decorations (a run).
The caller owns the graph, its keys, legality, layout persistence and every
consequence of an edit; the component owns rendering, auto-layout of
unpositioned nodes, and turning gestures into events. It decides no legality
(FR-1202): the single connection rule it runs is the caller's `connectable`.

## Requirements

### GRAPH_CANVAS-1

A Graph Canvas renders exactly one node per supplied node, keyed by its
`key`, with its issue count when non-zero; duplicate domain ids are the
caller's to disambiguate into distinct keys. [FR-1205]

### GRAPH_CANVAS-2

An edge with `backward: true` renders on a curved path below its endpoints
and carries `cmp-graph-edge-backward`. [FR-1205]

### GRAPH_CANVAS-3

An edge with a `counter` renders `used/max` as its label text. [FR-1205]

### GRAPH_CANVAS-4

A node with a `status` carries `cmp-graph-node-<status>`; an unknown status
fails rendering rather than falling back (STAGE_DOTS-1.2 precedent). The
status set is the run-state set: `idle`, `running`, `blocked`, `done`,
`failed`, `stale`, plus the run-end states `skipped` (never routed to) and
`cancelled` (cut down by a closed execution) -- E-75 design §7.4.
[FR-1205]

### GRAPH_CANVAS-5

With `editable: false` no node is draggable, no handle is connectable, and
no `connect`, `move`, `remove` or `drop-type` is emitted. [FR-1205]

### GRAPH_CANVAS-6

A connection attempt is accepted iff `editable` and the caller's
`connectable(from, to)` returns true; the component evaluates no other rule
(no multiplicity, duplicate, self-loop or cycle check). [FR-1202, FR-1205]

### GRAPH_CANVAS-7

The canvas's colours resolve through design tokens: vue-flow's stylesheet
(`@vue-flow/core/dist/style.css`, which carries colour literals) is not
imported; the structural rules the canvas needs are re-declared with `--*`
tokens under `.cmp-graph-canvas`. [FR-1404]

### GRAPH_CANVAS-8

`move` never emits a non-finite coordinate or an unknown key, and auto-layout
never adds an edge whose endpoint is not a supplied node key. [FR-1205]

### GRAPH_CANVAS-9

Decoration changes -- status, metrics, counters, issue counts -- never
replace the renderer's element lists; only a structural change (keys,
positions, ports, endpoints, backward) does, so edges persist across
run-state updates. [FR-1205]

### GRAPH_CANVAS-10

A node with `kind: 'sink'` renders its outcome label and its `sub`; a
sink with `lit: true` carries `cmp-graph-sink-lit`. A plain node never
renders sink elements, whatever its status. [FR-1205]

### GRAPH_CANVAS-11

An edge's `payload` renders only when `showPayloads` is on, the edge is
selected (`selectedKey`), or the edge is a revise loop (`backward`) --
and only when a payload exists; the toggle fabricates nothing.
[FR-1205]

### GRAPH_CANVAS-12

An edge's `note` (for example "next revise escalates the run") renders
on the edge regardless of direction or selection. [FR-1205]

### GRAPH_CANVAS-13

The `grid` prop toggles the dot-grid background (`--grid-dot`) behind
the canvas; the canvas is `--ground-canvas`, wires stroke `--edge` and
node surfaces are `--ground-raised` (v14 §5.1, T1802). The canvas is at
least 360px tall and its flow fills that height, whether a parent sizes
the canvas or the floor does.
[FR-1205]

### GRAPH_CANVAS-14

A node is 172px wide. Its head holds the type line (`subtitle`) and,
when the node has a status, the state's glyph in the state's colour; a
node with `gate: true` carries `cmp-graph-node-gate` and rounds wider.
Only a running or a blocked node carries a token ("● Running",
"◉ Waiting on you"); a node whose status is idle, skipped or cancelled
carries `is-dim`. A sink is the outcome pill, 170 by 52 at radius 26:
its glyph, its outcome and its sub. [FR-1205, FR-RUN-001]

### GRAPH_CANVAS-15

An edge's `run.state` carries `is-<state>` on the edge, and `dashed`
carries `is-dashed`: an active edge animates in the running colour, a
done edge strokes the done colour, a waiting edge the waiting colour, a
failed edge the failed colour and an idle edge the edge colour at lower
opacity; the arrowhead takes the edge's colour. An edge's `note` is
the revise label on the canvas ground in the waiting colour.
[FR-1205, FR-RUN-001]

### GRAPH_CANVAS-16

Hovering an edge that has a `tooltip` shows it above the edge's
midpoint, 270px wide: a title and the rows From, To and State. It
leaves when the pointer leaves the edge; an edge without the field
never shows one. [FR-RUN-001]

### GRAPH_CANVAS-17

With `controls` on, the canvas's foot holds Zoom out, Fit (the zoom as
a percent) and Zoom in; with it off none of the three renders. A
`legend` slot's content sits at the canvas's bottom-left; without the
slot there is no wrapper. [FR-RUN-001]

### GRAPH_CANVAS-18

An editable canvas takes added and removed nodes and edges in place: the
edges already drawn stay, `connectable` is asked about a drag and never about
a supplied edge, the graph is fitted once, and `drop-type` carries the drop
point in the graph's own coordinates, whatever the pan and zoom.
[FR-1205, FR-FAC-020]

## Failure modes

Layout throws: existing positions are kept, unpositioned nodes go on a grid,
and `layout-failed` is emitted. An edge naming a missing node is not drawn.
