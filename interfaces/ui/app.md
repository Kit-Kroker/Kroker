# The assembled console

Every component contract in this tree covers one component in isolation,
rendered from a profile in the showcase. This file previously tracked the v5
assembled console (`CONSOLE-*` clauses) on the `VITE_API=mock` provider.

With FE-7 (`027-p7-console`), the v5 shell, `api/mock/`, and `app.*.pw.ts`
have been retired in favor of the P7 v14 console backed by the generated
OpenAPI clients and MSW (`interfaces/ui/p7.*.pw.ts`,
`.specify/specs/027-p7-console/spec*.md`). The screens are drawn to v14 and held
by the sweeps in `interfaces/ui/fidelity/`, which the clauses from CONSOLE-56 on
record; `npm run evidence -w @kroker/ui -- all` captures every screen beside the
prototype for review by eye.

## Retired clauses

- `CONSOLE-1`, `CONSOLE-2`, `CONSOLE-4`..`CONSOLE-6`, `CONSOLE-8`..`CONSOLE-53` —
  retired in P7 FE-7 (`027-p7-console`): superseded by the P7 v14 console
  screens (`Home`, `Inbox`, `Work`, `Chat`, `Run`, `Artifacts`, `Brain`,
  `Factory`, `Lab`, `Automations`, `Metrics`, `Settings`) and secondary views
  (`/graphs`, `/graphs/:sha`, `/compare`, `/interfaces`), verified by
  `interfaces/ui/p7.*.pw.ts` and `interfaces/dashboard/frontend/src/**/*.test.ts`
  against MSW.
- `CONSOLE-3` — retired 018 T050 (S6): the fleet stage strip; the per-run
  stage spine is the Observe canvas (FR-601).
- `CONSOLE-7` — retired 018 T063 (S15): the YAML paste flow is deleted with
  the YAML pane; Design loads through the run graph or the catalog, never
  pasted text.
- `YAML_PANE-*`, `SCHEMA_FORM-*` — retired 018 T063 (S15): both components
  are deleted with their only product importers.
- `GATE_DECISION-1..3` — retired 018 T044: the gate_decision component is
  deleted (replaced by `decision_card`).
- `FLEET_ROW-*`, `FLEET_TABLE-*`, `STAGE_DOTS-*` — retired 018 T049 (S6).

## Requirements

### CONSOLE-54

The console and the showcase serve all eight IBM Plex faces (Sans and Mono, 400,
500, 600 and 700) from their own origin, and loading them makes no request outside
it, so an air-gapped install renders the same type. [NFR-P7-12]

### CONSOLE-55

The console's base styles come from tokens: the canvas background, ink and
sans font on the page, secondary-ink links, controls that inherit the font,
the v14 scrollbar and keyframes, and a visible outline on keyboard focus.
[NFR-P7-12]

### CONSOLE-56

On every route the v14 business rules hold: an agent principal finds no judging
control, every known run names its mode, principal marks keep their shapes,
agent-zone and system-zone content is labelled, a waiting item names who it
waits on, the platform decides the modifier key's label, an unknown enum value
renders without a page error, and Community hides the Enterprise controls
outside Organization. [FR-X-018]

### CONSOLE-57

Screens share one presentation in both themes: titles come from one header
component, screen, tab and panel loading, empty and error lines from one state
line, and every focusable control shows focus. [NFR-P7-12]

### CONSOLE-58

Every route works from 1920 down to 1024 pixels wide with no sideways page
scroll and no crushed text; below 1280 the sidebar is a drawer, and overlays fit
a 1024 window. [NFR-P7-13]

### CONSOLE-59

The console is operable by keyboard: controls are reachable and named, overlays
keep and return focus, and graph nodes and edges can be selected, edited and
connected without a pointer. [NFR-P7-12]

### CONSOLE-60

The MSW console opened with `?demo` walks v14 §0.1's end-to-end demo path over
state held in memory; without it the console keeps the generated examples.
