# `kroker_server`

The control-plane API and ingest service: Django with django-modern-rest (pinned; alpha, so an
upgrade is its own change), served by uvicorn from `kroker_server.asgi:application`.

- **Contract first.** A route is an operation of `api/control-plane` or `api/ingest`, bound to the
  generated DTOs of `kroker_api`, or it is one of the two probes. Nothing else.
- **No content modules.** `sdlc.artifacts`, `sdlc.memory`, `sdlc.board`, `sdlc.harness` and their
  like are never imported here (`.importlinter`).
- Controllers stay thin and call services.
- **Every query is scoped** (`db/scoping.py`): `Model.objects.scoped(Scope(company, projects))` or
  `create_in`. Anything else raises, `instance.save()` and `delete()` included. A new table's model
  declares `scope_project` or `scope_thread` as its columns require; the models are unmanaged and
  `docs/data-model/control.sql` is their authority (`tests/kroker_server/test_models_match_ddl.py`).
- **Use `kroker_server.http`**: raise `ApiProblem` (a registered code; no input in `detail`), list
  with `paging.page`, guard edits with `etag.require_if_match`, and run a work-starting operation
  through `idempotency.run` (it keeps a reference, never a body).
- **Sign-in** is `apps/identity` (`auth.py` the OIDC protocol, `services.py` the store). A route
  that needs a person calls `services.require_session`, which also checks `X-CSRF-Token` on writes.
  The company Owner is a membership of role `owner` with project `""`. The development person
  exists only under `dev` with no `KROKER_OIDC_ISSUER`. A route that redirects encodes its
  `Location` with `iri_to_uri`, answers a query it cannot read with 400 where the contract says so
  (`_SignInController`), and declares `validate_responses=False`: cookies are not contract.
- **The emitted document** (`openapi.emit`) takes paths, methods, statuses and bound DTOs from the
  routes and every word and schema from the committed `kroker_api/<plane>/_contract.json`
  (`kroker_api._emit`, source in `scripts/contracts/runtime/`). So a route declares its
  `operation_id`, its statuses and its DTOs, and nothing else about the contract. The diff with the
  contract proves routes, statuses and bindings; `tests/contracts/test_codegen_metadata.py` proves
  the DTOs' shape.
- **One guard**: `http.guard.authorize(principal, operation_id, project=...)`. The rule is the
  contract's (`x-kroker-permission`, person-only, `automation_context`); who holds a permission is
  `apps/identity/permissions.py`, held equal to `api/permissions.yaml`. Conditional cells (`own`,
  `not_owner`, `unprotected`) refuse unless the service states the condition. Build a query scope
  from `guard.projects_of`, which never holds the company-wide `""`.
- **A route that needs a person** sets `auth = [SessionAuth()]` (`identity/principals.py`): the
  caller is checked before the query is read, and is `request.principal`.
- **Every write records** with `audit.services.record`, inside the write's transaction. The log is
  append-only (the model refuses update and delete; the control role holds neither).
  `Scope(company_wide=True)` reads across projects and the rows with none: the company Owner alone.
- **Temporal only through `run_gateway`** (`starts`, `queries`, `signals`): workflows and updates are
  named by string (`sdlc.workflows` reaches content modules), and every read or write names a
  `Scope`, so a run of another project answers as an unknown one. A chain start is refused for a
  project with a bound repository until CR-P3-05 is signed.
- `KROKER_PROFILE` picks the settings; response validation is on in `dev`.
- Tests: `pytest tests/kroker_server -q`.
- A new operation joins its plane's router in `urls.py` and leaves
  `tests/conformance/pending_operations.yaml` in the same change; `openapi.emit(plane)` must equal
  the contract (`scripts/contracts/diff_emitted.py --pending`).
