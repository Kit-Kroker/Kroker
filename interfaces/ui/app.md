# The assembled console

Every component contract in this tree covers one component in isolation,
rendered from a profile in the showcase. This file previously tracked the v5
assembled console (`CONSOLE-*` clauses) on the `VITE_API=mock` provider.

With FE-7 (`027-p7-console`), the v5 shell, `api/mock/`, and `app.*.pw.ts`
have been retired in favor of the P7 v14 console backed by the generated
OpenAPI clients and MSW (`interfaces/ui/p7.*.pw.ts`,
`.specify/specs/027-p7-console/spec*.md`).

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
