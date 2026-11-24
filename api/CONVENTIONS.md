# P7 data contracts — conventions for every author

*Phase 2 of [`docs/roadmap/p7-delivery.md`](../docs/roadmap/p7-delivery.md)
§3.2. Written 2026-11-24. These rules are binding for every file under
`api/`, `src/sdlc/contracts/` and `docs/data-model/` until Gate 2; after the
freeze, changes go through change control (delivery plan §6).*

## Authoritative sources (read before writing)

| Source | Use it for |
|---|---|
| `.specify/assessments/production-console/concept.md` | §6 planes/channels/content classes, §9 data ownership, §10 identity, §11 API layout and conventions, §13 run read model and event hints, §14.4 queues, §18 flows |
| `.specify/assessments/production-console/decision.md` §19 | milestone contents and exit checks (M0…M10) |
| `docs/roadmap/console.md` | epics E-93…E-109, the exit path, what is in and out of P7 |
| `docs/adr.md` | ADR-27…ADR-36 and the ADR-9 amendment (accepted at gate 1) |
| `docs/reference/kroker-ui-spec-v14.md` (local, gitignored) | screens, §8.5 role → tool table, §16.4 capabilities |
| `ROADMAP.md` §Console | FR-1500…FR-1515 requirement rows |
| `src/sdlc/dashboard/` | the 17 existing routes to carry into the contract as parity operations (M0) |

If a source contradicts another, concept.md §11 and the ADRs win; record the
conflict in your report instead of resolving it silently.

## Fixed file layout

The root documents already `$ref` every path file. **Create exactly these
files; never rename or add a path file without changing the root too.**

- `api/control-plane/openapi.yaml` → `paths/<domain>.yaml` for: `identity`,
  `projects`, `capabilities`, `audit`, `decisions`, `work`, `chat`, `events`,
  `factory`, `agents`, `lab`, `automations`, `connections`, `gateway`,
  `metrics`
- `api/control-plane/components/schemas/core/*.yaml` — shared schemas
  (owned by the orchestrator; `$ref` them, do not copy them)
- `api/control-plane/components/schemas/<domain>/<Name>.yaml` — one schema
  per file, file name = schema name, `PascalCase`
- `api/control-plane/components/responses.yaml` — standard problem+json
  responses (owned by the orchestrator)
- `api/data-plane/openapi.yaml`, `api/ingest/openapi.yaml` — single documents
- `api/agent-gateway/tools/<tool>.yaml`, `api/agent-gateway/roles.yaml`
- `api/examples/<plane>/<domain>/<operationId>.<case>.yaml` — Example
  Objects (`{summary, description?, value}`)

## Conventions (concept.md §11.2, binding)

- OpenAPI **3.1**. SSE streams document their event union as a named schema
  referenced from `x-kroker-events` until tooling adopts 3.2's `itemSchema`.
- Base paths: `/api/v1` (control), `/data/v1` (gateway), `/ingest/v1`.
  Breaking changes are forbidden inside a major version.
- Ids are opaque prefixed strings: `usr_`, `prj_`, `cht_` (thread), `msg_`,
  `crd_` (card), `def_` (definition), `ver_` (version), `aut_` (automation),
  `con_` (connection), `ses_` (agent session), `doc_` (Brain document),
  `spc_` (Brain space), `lab_` (Lab entity), `art_` (artifact), `pat_`.
  Run ids stay Temporal workflow ids — never mint a second run id.
  Timestamps RFC 3339 UTC.
- Errors are RFC 9457 `application/problem+json` with a stable `code`
  (`$ref` the shared `Problem` schema; `$ref` the standard responses for
  400/401/403/404/409/412/422/429).
- Lists use cursor pagination: `?cursor=&limit=` →
  `{items: [...], next_cursor: string|null}`.
- Operations that start work accept an `Idempotency-Key` request header; a
  replayed key with a different body is `409`.
- Editable configuration (drafts, overrides, bindings, settings) uses
  `ETag` / `If-Match`; a stale write is `412`.
- Every operation declares: `operationId` (`<domain>_<verb><Object>`),
  exactly one domain tag, a `security` requirement, `x-kroker-permission`,
  documented 4xx responses.
- Enums that will grow (decision kinds, sources, trigger kinds) are open:
  document the known values and state that the client must render unknown
  values (`x-open-enum: true`).
- Enterprise-gated operations declare `x-kroker-capability`; server returns
  `404` when the capability is off.
- Run payloads carry `mode: chain | swarm` as a discriminated union
  (`x-kroker-mode-fields`); a client cannot read swarm counters off a chain.
- Every class-B field (people-written text: titles, chat messages, decision
  lead/facts) carries `x-kroker-content-class: B`. **Class A (customer
  content) never appears in the control-plane contract** — it is read from
  the data-plane gateway through the codec endpoint in hybrid.

## Permissions and principals

- Fine-grained permission strings on `x-kroker-permission`
  (`work.start`, `decision.answer`, `pipeline.publish`,
  `connection.bind`, …). Roles → permission sets live in code, not in the
  contract; the contract only names the required permission.
- Seven Community roles: Owner (also company-wide), Tech lead, Product
  owner, Developer, Designer, QA, Viewer. Agent permission roles:
  researcher, builder, reviewer, auditor, coordinator — one per session,
  locked by the gateway.
- Three principal kinds: `person`, `kroker` (system), `agent_session`
  (`$ref` the shared `Principal`). Decision endpoints accept **person
  principals only**; document that on every decision operation.
- Data scope: every list is project-scoped for the calling principal;
  "All projects" is the union of memberships.

## Trust zones (agent gateway)

A tool may write only agent-zone objects. No tool maps to a system-zone
write (`task_verdict`, `criterion_verdict`, the Lab registry transitions,
the hidden set). State the target zone on every tool
(`x-kroker-zone: agent`); the roles table test depends on it.

## Rules for authors (crew)

1. Write **only** the files in your ownership list. Never edit a root
   document, `core/` schemas, `responses.yaml`, or another domain's files.
2. Do not commit, do not stage, do not run `git` write commands. The
   orchestrator integrates and commits.
3. Keep every file under 1000 lines (the repo's hard ceiling; it applies to
   `src/` and `docs/` and we apply it to `api/` as well).
4. Every operation carries at least one named example per response class,
   plus one per acceptance scenario (`x-kroker-scenario: <id>`).
5. At the end, report: operations and schemas written per domain, parity
   routes covered, **open contract questions** (anything the sources did not
   settle), and anything you deliberately deferred.
