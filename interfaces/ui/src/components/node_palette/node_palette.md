# Node Palette Component

The "Add a node" column of the graph editor: the step types a draft may add,
in the caller's groups, with a search and a planned section. The caller owns
the catalog (served by the backend) and what adding a step means, including
refusing a planned one; the component owns the list, the search, the planned
section and the drag payload.

## Requirements

### NODE_PALETTE-1

A Node Palette renders its head and one item per supplied type (its key and
the caller's right-hand text), under the caller's group titles, supplied
order kept. With nothing to show it says "No node type matches." and is not
an error. [FR-1205]

### NODE_PALETTE-2

Clicking an item emits `pick` with its key; dragging it carries the key as
`application/x-kroker-node-type`, the payload `graph_canvas` accepts on drop.
While `disabled`, neither happens. [FR-1205]

### NODE_PALETTE-3

The search filters items by key, right-hand text or group title, ignoring
case; a group with nothing left leaves with its title. [FR-1205]

### NODE_PALETTE-4

Planned types sit under "Planned · not shipped", closed until its toggle
opens it; while a query is live the section is open exactly when the query
matches something in it. [FR-1205]

## Failure modes

A catalog with no kind per type draws no agent / gate / deterministic legend
and guesses none.
