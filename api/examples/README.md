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

A response without content — a redirect — carries its headers instead:

```yaml
summary: Redirects to the provider's authorization endpoint
headers:                       # response headers, names mapped to strings
  Location: https://provider.example/authorize?…
value: null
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
  case (`ok`, `empty`) is the operation's single 2xx response — or, for an
  operation that declares no 2xx, its single 3xx response (a redirecting
  operation's `ok` is its redirect). A response with no body (`204`, `302`)
  takes `value: null`.
- `headers` is an optional mapping of header names to string values — the
  response headers the example carries (`Location`, `Set-Cookie`). A name is
  matched to the response's declared headers without regard to case. A
  declared header is validated against its Header Object's schema when it has
  one; an undeclared header is admitted and not validated. An example of a
  response without content carries every header that response declares — a
  redirect without its `Location` is an error. No other top-level key is
  admitted than `summary`, `description`, `value`, `headers`,
  `x-kroker-scenario` and `x-` extensions.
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
