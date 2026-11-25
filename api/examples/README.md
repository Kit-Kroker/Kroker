# Named examples

One Example Object per response class and per acceptance scenario; mocks
(MSW) and tests read these — they are load-bearing, not decoration.

## Layout

    api/examples/<plane>/<domain>/<operationId>.<case>.yaml

- `<plane>`: `control-plane` | `data-plane` | `ingest`
- `<domain>`: the contract domain (identity, work, artifacts, hints, …)
- `<case>`: `ok`, `problem-403`, `first-answer-wins`, … — descriptive,
  lowercase, dotted

## File format (OpenAPI Example Object)

```yaml
summary: A decision answered by its Tech lead
description: Optional; when the example backs an acceptance scenario, cite it.
value:            # the actual response body (or headers+payload for SSE)
  decision_id: dec_01h9…
  status: answered
  …
```

## Rules

- `value` must validate against the operation's response schema — CI checks
  it (`scripts/contracts/validate_examples.py`, JSON Schema 2020-12;
  `format` is not asserted) and the schemathesis harness serves it. The
  schema is the response's `application/json`, or its first `+json` type
  (errors are `application/problem+json`) when it offers no
  `application/json`.
- Which response an example belongs to is decided by its `<case>`, never by
  what the value looks like. A trailing token that names a response — three
  digits, `4xx`, `default` — must be one the operation declares:
  `problem-403` → `403`, `problem-409.first-answer-wins` → `409`. Any other
  case (`ok`, `empty`) is the operation's single 2xx response. A response
  with no body (`204`) takes `value: null`.
- Acceptance scenarios set `x-kroker-scenario: <scenario-id>` on the Example
  Object; the tests track maps scenarios to tests by that id. The id is one
  of the spec's (`AS-<area>-<nn>`, cited in
  `.specify/specs/027-p7-console/spec*.md`) — any other value is an error.
  Every API-facing scenario needs at least one example or an entry with a
  reason in `scenario-exemptions.yaml`; CI checks both
  (`scripts/contracts/scenarios.py`).
- Examples never contain real secrets or customer content — synthetic data
  only.
- Every response class declared by an operation (`200`, each documented 4xx)
  has at least one example. A response without content (`204`) needs none.

## Exemptions

`scenario-exemptions.yaml` lists the scenarios the contract does not
exemplify, and why:

```yaml
exemptions:
  - id: AS-HYB-05      # one scenario, or every scenario of an area: AS-PLT-*
    reason: …
```

An entry names a scenario of the spec, or an area (for a non-API area only);
it carries a reason, and it is removed once an example covers its scenario.
