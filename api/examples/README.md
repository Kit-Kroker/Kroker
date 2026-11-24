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

- `value` must validate against the operation's response schema — the
  schemathesis harness and CI both check it.
- Acceptance scenarios set `x-kroker-scenario: <scenario-id>` on the Example
  Object; the tests track maps scenarios to tests by that id.
- Examples never contain real secrets or customer content — synthetic data
  only.
- Every response class declared by an operation (`200`, each documented 4xx)
  has at least one example.
