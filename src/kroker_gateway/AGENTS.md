# `kroker_gateway`

The data-plane gateway: Django with django-modern-rest (pinned), no models, stateless, served by
uvicorn from `kroker_gateway.asgi:application`.

- **Contract first.** A route is an operation of `api/data-plane` (`/data/v1`) or one of the two
  probes. Nothing else.
- **Never `kroker_server`.** The planes share `kroker_api` and the data-plane stores, not code.
- **Credentials.** Stores are read through `kroker_gateway_login` (`KROKER_DATA_DSN_GATEWAY`, a
  client certificate in `prod`). The secrets login belongs to the secret route's module alone (T421).
- **A route sets `auth = [GatewayAuth()]`** (`auth.py`) and calls `auth.authorize(request.claims,
  operation_id, project=..., space=...)`; a refusal is raised, never returned.
- Errors are `http.problem`; conditional requests use `http.etag` / `if_match_failed` / `not_modified`.
- Tests: `pytest tests/kroker_gateway -q`.
- A new operation joins its plane's router in `urls.py` and leaves
  `tests/conformance/pending_operations.yaml` in the same change; `openapi.emit(plane)` must equal
  the contract (`scripts/contracts/diff_emitted.py --pending`).
