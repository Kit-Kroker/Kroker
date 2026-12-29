# P7 data contracts — conventions for every author

*Phase 2 of [`docs/roadmap/p7-delivery.md`](../docs/roadmap/p7-delivery.md)
§3.2. Written 2026-11-24; amended 2026-11-25 for the contract review (CR-02,
CR-04, CR-07, CR-20, CR-22, CR-23) and research R-11, R-23. These rules are
binding for every file under `api/`, `src/sdlc/contracts/` and
`docs/data-model/` until Gate 2; after the freeze, changes go through change
control (delivery plan §6).*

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
| `.specify/specs/027-p7-console/` | the approved spec (`spec*.md`, its `AS-…` acceptance scenarios), `contracts/` (operation inventory), `data-model.md` |

If a source contradicts another, concept.md §11 and the ADRs win; record the
conflict in your report instead of resolving it silently.

## Fixed file layout

The root documents `$ref` every path file. **Create exactly these files;
never rename or add a path file without changing the root too.**

- `api/control-plane/openapi.yaml` → `paths/<domain>.yaml` for: `identity`,
  `projects`, `capabilities`, `audit`, `decisions`, `work`, `chat`, `events`,
  `factory`, `agents`, `lab`, `automations`, `connections`,
  `agent-access`, `metrics`. (`agent-access` was `gateway` until the
  contract review: three different things are called "gateway" — the
  data-plane gateway, the agent gateway and this tag — CR-23.)
- `api/control-plane/components/schemas/core/*.yaml` — shared schemas
  (owned by the orchestrator; `$ref` them, do not copy them)
- `api/control-plane/components/schemas/<domain>/<Name>.yaml` — one schema
  per file, file name = schema name, `PascalCase` <!-- Wrapped: the file holds its schema under that name as its only top-level key, and a cross-file $ref carries #/Name — identity's committed shape, and the projects domain's since T046. -->
- `api/control-plane/components/responses.yaml` — standard problem+json
  responses (owned by the orchestrator)
- `api/data-plane/openapi.yaml`, `api/ingest/openapi.yaml` — single root
  documents. When a root would pass 1000 lines it may split its path items
  into `paths/<tag>.yaml` and its schemas into
  `components/schemas/<tag>/` under the same root, as the control plane
  does; the root stays the document (R-23).
- `api/agent-gateway/tools/<tool>.yaml`, `api/agent-gateway/roles.yaml`
- `api/permissions.yaml` — the permission oracle (see below)
- `api/examples/<plane>/<domain>/<operationId>.<case>.yaml` — Example
  Objects (`{summary, description?, value}`)

## Conventions (concept.md §11.2, binding)

- OpenAPI **3.1**. SSE streams document their event union as a named schema
  referenced from `x-kroker-events` until tooling adopts 3.2's `itemSchema`.
- Base paths: `/api/v1` (control), `/data/v1` (gateway), `/ingest/v1`.
  Breaking changes are forbidden inside a major version.
- Ids are opaque prefixed strings: `usr_`, `prj_`, `mbr_` (member),
  `inv_` (invite), `cht_` (thread), `msg_`, `crd_` (card), `dec_`
  (decision), `prp_` (proposal), `def_` (definition), `ver_` (version),
  `aut_` (automation), `con_` (connection), `ses_` (agent session), `doc_`
  (Brain document), `spc_` (Brain space), `exp_` (experiment),
  `lab_` (other Lab entities), `art_` (artifact), `pat_`.
  Run ids stay Temporal workflow ids — never mint a second run id.
  Timestamps RFC 3339 UTC.
- A **decision id** (`dec_`, CR-02) is an address that deterministically
  encodes (stable workflow id, pending key), never the engine's per-attempt
  run id, so continue-as-new does not break a chat card:
  `dec_<w>.<k>` — `<w>` is the workflow id in base64url without padding (a
  raw workflow id may hold `/`, `?` or `#`, which are not path-safe);
  `<k>` is the pending key verbatim, `[A-Za-z0-9_-]+`. Neither part can
  contain `.`, so the id splits at its only separator. The id is an address,
  not a secret: authorization is checked on every call. The codec is
  `sdlc.contracts.ids`, round-trip tested.
- Errors are RFC 9457 `application/problem+json` with a stable `code`
  (`$ref` the shared `Problem` schema; `$ref` the standard responses for
  400/401/403/404/409/412/422/429). A refusal the client must tell apart
  from another refusal of the same status gets its own `code`.
- Lists use cursor pagination: `?cursor=&limit=` →
  `{items: [...], next_cursor: string|null}`.
- Operations that start work accept an `Idempotency-Key` request header; a
  replayed key with a different body is `409`.
- Editable configuration (drafts, overrides, bindings, settings) uses
  `ETag` / `If-Match`; a stale write is `412`.
- Under the `sessionCookie` scheme every unsafe method (`POST`, `PUT`,
  `PATCH`, `DELETE`) carries the CSRF header `X-CSRF-Token`; a write without
  a valid token is refused with `403` `csrf_rejected` (CR-20, FR-ID-001).
  The `pat` bearer scheme is not cookie-based and needs none.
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

### Probes (outside the contract)

Each HTTP service answers two routes that no OpenAPI document lists, and no others:

| Route          | Answers                                                                             | Means     |
| -------------- | ----------------------------------------------------------------------------------- | --------- |
| `GET /healthz` | `200`, or `503` when the process cannot serve                                       | liveness  |
| `GET /readyz`  | `200`, or `503` while a store, the engine or the identity provider is not reachable | readiness |

- `GET` alone, and no `operationId`, tag or `x-kroker-permission`: they are not operations.
- No credential is asked: a probe is called by the container runtime, which holds none.
- The body is empty at either status: no version, no store name, no error text, nothing a
  caller could learn from.
- They are the whole allowlist of routes outside the documents. A test fails on any other
  (T401), and the emitted-vs-contract comparison and the permission oracle leave these two
  paths out by name, and by name alone.

### Kroker extensions (`x-kroker-*`)

| Extension | Means | Enforced by |
|---|---|---|
| `x-kroker-permission: <permission>` | the permission the principal needs — on an operation, and on every agent-gateway tool; it exists in `api/permissions.yaml` | lint `kroker/permission-required`; the oracle check (`scripts/contracts/permissions.py`: existence, and no permission left unused) |
| `x-kroker-capability: <capability>` | Enterprise-gated; `404` when the capability is off | lint `kroker/capability-404` |
| `x-kroker-principal: person` | person principals only; a documented `403` with `code: not_a_person` | lint `kroker/person-only` |
| `x-kroker-starts-work: true` | starts work that outlives the request; takes `Idempotency-Key` and documents `409` | lint `kroker/starts-work-idempotency` |
| `x-kroker-editable: true` | editable configuration; takes `If-Match` and documents `412` | lint `kroker/editable-if-match` |
| `x-kroker-public: true` | explicitly public; the only way an operation may declare `security: []` (constitution V) | lint `kroker/public-explicit` |
| `x-kroker-content-class: B` | a people-written free-text field | lint `kroker/content-class` |
| `x-open-enum: true` | an enum that will grow; clients render unknown values | lint `kroker/open-enum` |
| `x-kroker-mode-fields` | run payloads discriminate on `mode` | lint `kroker/mode-union` |
| `x-kroker-scenario: <AS-id>` | the acceptance scenario an example serves | the scenario-id check |
| `x-kroker-parity: <old route>` | today's route this operation carries into the contract (R-21); each old route appears exactly once | the parity check |
| `x-kroker-events` | the named schema of an SSE stream's event union | — |
| `x-kroker-zone: agent` | (tools) the trust zone a tool writes to | the role-table test |

## Permissions and principals

- Fine-grained permission strings on `x-kroker-permission`
  (`work.start`, `decision.answer`, `pipeline.publish`,
  `connection.bind`, …). The role → permission matrix is frozen in
  `api/permissions.yaml` (R-11): an **oracle for tests**, not served by any
  API. Roles → permission sets live in code, tested equal to the oracle; the
  contract only names the required permission. Every operation and every
  agent-gateway tool names exactly one; a tool call is intersected with the
  permissions of the person it acts for, so a tool without a permission is a
  contract error.
- Seven Community roles: Owner (also company-wide), Tech lead, Product
  owner, Developer, Designer, QA, Viewer. Agent permission roles:
  researcher, builder, reviewer, auditor, coordinator — one per session,
  locked by the gateway.
- Three principal kinds: `person`, `kroker` (system), `agent_session`
  (`$ref` the shared `Principal`). Decision endpoints accept **person
  principals only**; mark them `x-kroker-principal: person`.
- Data scope: every list is project-scoped for the calling principal;
  "All projects" is the union of memberships.

## Which plane holds what

- The Lab registry, its transitions, metrics, case sets and the hidden set
  are **data plane** (system zone), and the control plane never connects
  into the data plane (concept §6.2). So **Lab reads are data-plane
  operations** — experiments, islands, case sets, rules, health, finalists
  (CR-04, R-20). The control plane keeps only Lab writes that are a person's
  decision or a draft: the rules draft and its publish, and "publish an
  experiment as a draft".
- Brain documents, versions, revert and recall are data plane as well;
  the browser reaches both through the data-plane gateway (CR-06).

## Trust zones (agent gateway)

A tool may write only agent-zone objects. No tool maps to a system-zone
write (`task_verdict`, `criterion_verdict`, the Lab registry transitions,
the hidden set). State the target zone on every tool
(`x-kroker-zone: agent`); the roles table test depends on it.

## Rules for authors (crew)

1. Write **only** the files in your ownership list. Never edit a root
   document, `core/` schemas, `responses.yaml`, `api/permissions.yaml`, or
   another domain's files. Contract files are written by crew agents in the
   primary checkout — the orchestrator and the herdr seats it assigns — and
   never by Kroker's own sandboxed coding harnesses (constitution VIII;
   AGENTS.md "Who may change what"): a harness that could rewrite the
   contract it is judged against has no contract.
2. Authors do not commit. The orchestrator integrates and commits; it may
   hand that commit to one seat, which commits a task only after the
   reviewer's `approve`, one path per `git add`, with no attribution
   trailers. No other author stages or runs `git` write commands.
3. Keep every file under 1000 lines (the repo's hard ceiling,
   `scripts/check_file_size.py`; it covers `api/` too). Generated contract
   code is exempt: it is regenerated and drift-checked, never edited.
4. Every operation carries at least one named example per response class,
   plus one per acceptance scenario. An `x-kroker-scenario` value is one of
   the spec's acceptance ids (`AS-EXIT1-01`, `AS-DEC-04`, …) — never a
   free-text label — so QA maps examples to scenarios mechanically (CR-07).
5. At the end, report: operations and schemas written per domain, parity
   routes covered, **open contract questions** (anything the sources did not
   settle), and anything you deliberately deferred.
