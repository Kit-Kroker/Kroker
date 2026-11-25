# Implementation Plan: P7 phase 2 — contracts and toolchain

**Branch**: `027-p7-console` | **Date**: 2026-11-24 | **Spec**: [spec.md](spec.md) (approved at the spec gate, 2026-11-24)

**Input**: Feature specification from `.specify/specs/027-p7-console/spec.md`
and its domain files; gate-1 rulings (the eleven OQ-S answers — OQ-S1, S2, S5…S13 — binding; CR-01…CR-25 the
contract worklist; CR-04 and CR-06 approved).

## Decided at gate 2 (owner, 2026-11-25 — settled, not reopened in exec)

- **D1** Model-written chat text and proposal text are class B, as drafted:
  published text only, at most 4,000 characters per field, customer content
  linked through the data-plane gateway, never embedded (FR-CHT-011/012,
  FR-DEC-021, FR-DEC-045, FR-PLT-003). concept.md §6.3 carries the matching
  sentence (the constitution-II carve-out), so this is the architecture of
  record, not a reading.
- **D2** `api/permissions.yaml` is the frozen role → permission test oracle
  (R-11), amending `api/CONVENTIONS.md`.
- **D3** `board.read` (all five agent roles) and `board.release` (the three
  that claim) stand in the agent role table (FR-GW-002, R-18).

Carried into exec as open plan findings (`checklists/plan.md` pass 2):
finding 1 — a proposal's class-C change has no carrier (CHK024, analyze
G1); finding 2 — the three ingest `published_*` writes need a deterministic
idempotency key (CHK025, analyze G2). Both are settled before T036, T049
and T067 are written; the pass-2 notes (CHK026/CHK027, analyze G3, G6–G9)
ride with them.

## Summary

Phase 2 of `docs/roadmap/p7-delivery.md` freezes **every** contract P7's
three tracks will build against, plus the toolchain that proves them, at
gate 2. This plan decomposes that deliverable: the toolchain first
(§3.3: lint with Kroker rules, codegen both sides, MSW, example validation,
oasdiff, emitted-vs-contract, schemathesis harness, import-linter, the
`ee/`-deleted job), then the contract set (§3.2: control plane, data plane
incl. Brain and Lab, ingest, agent-gateway tools and roles, examples,
engine contracts, data model with zones and DB roles, the queue map), each
written against the toolchain that checks it, then the freeze. Every
operation is listed in [`contracts/`](contracts/) with the requirements,
scenarios and contract-review item it serves. Nothing of phase 3 (servers,
workers, screens, product tests) is planned here (research R-00).

## Technical Context

**Language/Version**: Python 3.13 (scripts, checks, engine contracts,
generated DTOs); Node per `interfaces/dashboard/frontend/.nvmrc`
(redocly, TypeScript codegen, MSW); OpenAPI 3.1 / JSON Schema 2020-12;
PostgreSQL SQL for the DDL.

**Primary Dependencies** (all pinned exactly, added in this phase):
`@redocly/cli`, `openapi-typescript`, `openapi-fetch`, `msw` (npm);
`datamodel-code-generator`, `schemathesis`, `import-linter` (Python dev
extra); `oasdiff` (binary, pinned by version and SHA-256). Existing:
`jsonschema`, `pydantic` v2, `pytest`, `vitest`.

**Storage**: none at runtime in phase 2; the DDL is validated against the
pinned Postgres image in a `docker`-marked test.

**Testing**: `pytest tests/contracts` (fast tier), `pytest -m contract
tests/schemathesis` (schemathesis self-test), `pytest -m docker tests/data_model`,
`node --test` in `api/` (lint rules), `vitest` (MSW coverage);
`python scripts/check_contracts.py` and `python scripts/verify.py` aggregate.

**Target Platform**: CI (GitHub Actions, `ubuntu-latest`) and developer
machines on Windows, Linux, macOS (scripts are Python, no shell-isms).

**Project Type**: contract set + build tooling in a monorepo (Python engine,
Vue SPA, Rust MCP crate).

**Performance Goals**: `check_contracts.py` under 3 minutes on CI; the fast
pytest tier stays within its current budget (+ under 15 s for
`tests/contracts`).

**Constraints**: 1000 lines per authored file (now including `api/`,
research R-23); generated code committed and drift-checked; no edits to
engine behaviour (existing workflow classes are not moved, R-15); CI `run:`
lines each mirrored by a `scripts/verify.py` gate (`tests/test_verify.py`).

**Scale/Scope**: about 140 control-plane operations, 34 data-plane, 12
ingest, 18 agent-gateway tools, 8 engine-contract modules, ~50 tables in 4
schemas, 130+ activities in the queue map; one example per response class
and per API-facing acceptance scenario.

## Constitution Check

*GATE: checked before phase 0 and again after the design (below). No
violations.*

| Principle | How this plan complies |
|---|---|
| I. Contract First | P7 freezes no Enterprise-only operation (every v14 §16.3 Enterprise feature is out of P7's scope), so `x-kroker-capability` is exercised by its lint rule's fixtures only, and the first Enterprise operation arrives by change request. The whole programme's contracts freeze together at gate 2; codegen committed with drift checks; oasdiff (breaking vs `api-v1.0.0`), emitted-vs-contract and schemathesis are built and proven on fixtures/stub before any server exists; every operation carries `x-kroker-permission` (lint rule) and Enterprise ones `x-kroker-capability` |
| II. Plane Boundary | Model-written chat text is class B under concept §6.1/§6.3 and bounded by FR-CHT-012, and proposal text by FR-DEC-045 (published text only, ≤ 4,000 characters, class-A detail linked through the gateway; written only through the ingest `published_*` operations) — decided at gate 2 (D1), concept §6.3 amended to match; class A is forbidden by lint outside the data-plane document; the control DDL has no class-A column (tested); Lab reads moved to the data plane (CR-04); import-linter contracts for `kroker_api` and `sdlc.contracts` now, the control-plane one staged for BE-4 (R-10) |
| III. Agents Never Judge | The role table test proves no tool writes the system zone (R-13); DB roles tested by applying the DDL (R-16); separate `lab-cases`/`lab-hidden` buckets and evaluator queues in the data model and queue map |
| IV. Deterministic Engine | Engine contracts are a new pure-pydantic package that imports nothing from workflows (import-linter); `sdlc` may not import `kroker_api` and `kroker_api` may not import `sdlc` (R-10); no workflow is changed in phase 2; the queue map is frozen as a document now and `pools.py` is tested equal to it in BE-2, keeping one runtime authority |
| V. Every Action Has a Principal | Person-only operations are marked and linted (`kroker/person-only`); the audit schema carries principal and channel; the permission oracle covers every operation × role, plus agent and anonymous |
| VI. Never Paid | The `core-without-ee` CI job exists from phase 2; capabilities are an operation, not an edition check |
| VII. Measured Before Trusted | Every check is itself tested on good and bad fixtures before it guards real files; gate 2 is evidenced by one command (`check_contracts.py`) and `verify.py`. The queue map freezes the activity → class **mapping** only; pool routing as a default stays with M3's measurement (decision.md §19 M3), and no quality claim is made in phase 2 |
| VIII. Hygiene | Contract files are written only by crew agents working in the primary checkout, never by Kroker's sandboxed coding harnesses (§Who writes what); `api/` enters the file-size scope; generated code exempted by pattern; `p7-delivery.md` §3.2 and `api/CONVENTIONS.md` move in the same change as the contracts they describe (CR-06, R-11) |

**Post-design re-check:** the design (contracts inventory, data model,
queue map) introduces no store of run state outside the engine, no class-A
field in the control plane, and no tool into the system zone. Pass.

## Project Structure

### Documentation (this feature)

```text
.specify/specs/027-p7-console/
├── spec.md, spec-*.md, contract-review.md   # approved specification
├── plan.md                                  # this file
├── research.md                              # phase 0: decisions R-00…R-25
├── traceability.md                          # every FR → scenarios or check
├── data-model.md                            # phase 1: tables, zones, roles, state machines
├── contracts/control-plane.md               # phase 1: control-plane operation inventory
├── contracts/data-plane-ingest-gateway.md   # phase 1: data plane, ingest, tools, engine contracts
├── quickstart.md                            # phase 1: how gate 2 is validated
├── checklists/requirements.md               # spec quality checklist
├── tasks.md                                 # /speckit-tasks output (phase-2 work)
└── gate2-signoff.md                         # written at the end of phase 2
```

### Source and contract files (repository root)

```text
api/
├── package.json                    # NEW npm workspace "kroker-contracts" (redocly, openapi-typescript)
├── redocly.yaml                    # hardened: Kroker plugin + rules per document
├── redocly/plugins/kroker.js       # NEW Kroker lint rules (R-01)
├── redocly/tests/                  # NEW node --test fixtures, good/bad per rule
├── CONVENTIONS.md                  # amended (CR-02, CR-07, CR-20, CR-22, CR-23, R-11)
├── CHANGELOG.md                    # NEW, 1.0.0 entry at the freeze (R-22)
├── permissions.yaml                # NEW permission oracle (R-11)
├── control-plane/openapi.yaml      # root: paths for every inventory operation; tag rename; /lab reads removed
├── control-plane/paths/{identity,projects,capabilities,audit,decisions,work,chat,events,factory,agents,lab,automations,connections,agent-access,metrics}.yaml
├── control-plane/components/schemas/core/core.yaml        # + shared schemas and problem codes
├── control-plane/components/schemas/<domain>/<Name>.yaml   # one schema per file
├── control-plane/components/responses.yaml                 # + 409/403 variants as needed
├── data-plane/openapi.yaml         # root: artifacts, memory, board, sessions, swarm, brain, lab, quotas, secrets, codec
├── data-plane/{paths,components/schemas}/<tag>…   # split files when the root would pass 1000 lines (R-23)
├── ingest/openapi.yaml             # hints, heartbeat, audit, lookups
├── agent-gateway/roles.yaml        # NEW five roles (FR-GW-002 + board.read)
├── agent-gateway/tools/<tool>.yaml # NEW 18 tools
├── agent-gateway/injection-rules.yaml # NEW injection-filter rule set (R-25)
└── examples/<plane>/<domain>/<operationId>.<case>.yaml, scenario-exemptions.yaml
src/
├── kroker_api/{control_plane,data_plane,ingest,agent_gateway}/   # NEW generated pydantic DTOs (R-02)
└── sdlc/contracts/{__init__,starts,signals,queries,hints,search_attributes,ids,answers,published}.py  # NEW (R-15)
docs/data-model/{README.md,control.sql,data.sql,roles.sql,zones.md,queues.md}  # NEW (R-16, R-17)
docs/roadmap/p7-delivery.md         # §3.2 data-plane scope line (CR-06)
interfaces/dashboard/frontend/src/api/generated/{control-plane,data-plane}/schema.d.ts, client.ts  # NEW (R-03)
interfaces/dashboard/frontend/src/api/generated/msw/{handlers.ts,coverage.test.ts}               # NEW (R-04)
ee/README.md                        # NEW (R-12)
scripts/check_contracts.py          # NEW single entry point (R-09)
scripts/contracts/{bundle,validate_examples,scenarios,permissions,codegen,gen_msw,oasdiff,diff_emitted,parity}.py  # NEW
scripts/check_core_without_ee.py    # NEW (R-12)
scripts/check_file_size.py          # api/ in scope; generated paths exempt (R-23)
scripts/verify.py                   # gates: imports, contracts, core-without-ee (R-24)
.github/workflows/ci.yml            # jobs contracts, core-without-ee; lint-imports step (R-24)
.importlinter                       # NEW (R-10)
pyproject.toml, uv.lock, package.json, package-lock.json   # pinned deps; root workspaces + "api"
tests/contracts/                    # NEW fast-tier tests of every check and of the frozen tables
tests/schemathesis/{test_schemathesis.py,stub_server.py}   # NEW, marker `contract` (R-08)
tests/data_model/test_ddl.py        # NEW, marker `docker` (R-16)
```

**Structure Decision**: contracts stay where concept §11.1 and the
CONVENTIONS fixed layout put them, with three additions decided in
research: the `api/` npm workspace (tooling beside the contract it
checks), the generated `src/kroker_api/` package (DTOs outside the engine),
and `docs/data-model/` for DDL, zones and the queue map. One path file is
renamed (`gateway.yaml` → `agent-access.yaml`, CR-23).

## Who writes what

Every `[CT]` file (`api/**`, `docs/data-model/**`, `src/sdlc/contracts/**`,
`docs/roadmap/p7-delivery.md`) and every `[INF]` file is written by crew
agents — the orchestrator and the herdr seats it assigns — working in the
primary checkout. None is written by Kroker's own sandboxed coding
harnesses (constitution VIII; AGENTS.md "Who may change what"). Crew
authors do not commit; the orchestrator integrates and commits
(CONVENTIONS rules 1–2, aligned in T005).

## Workstreams and order

Ordering rule (orchestrator): **the toolchain precedes the contract files it
checks.** Each check is first proven on fixtures, so it is trusted before
it guards the real set.

| # | Workstream | Content | Depends on | Owner (authors) |
|---|---|---|---|---|
| W0 | Setup | dependencies pinned; npm workspace `api/`; markers `contract`; `ee/README.md`; file-size scope | — | orchestrator |
| W1 | Conventions and shared parts | CONVENTIONS amendments; `permissions.yaml`; `core.yaml` additions and problem codes; root documents rewritten from the inventory (paths, tags, `/lab` reads removed, CSRF); `p7-delivery.md` §3.2 | W0 | orchestrator (the CONVENTIONS "owned by the orchestrator" files) |
| W2 | Toolchain | lint plugin (rules `kroker/permission-required`, `operation-id-shape`, `content-class`, `example-per-response`, `open-enum`, `capability-404`, `starts-work-idempotency`, `editable-if-match`, `person-only`, `mode-union`, research R-01) + tests; bundle; example validation; scenario-id check; oracle check; role-table check; parity coverage; Python and TS codegen + drift; MSW generator + coverage test; oasdiff; emitted-vs-contract; schemathesis harness + stub; import-linter; `core-without-ee`; `check_contracts.py`; `verify.py`; CI | W0, W1 (shapes of `permissions.yaml`, root) | toolchain author |
| W3 | Engine contracts | `src/sdlc/contracts/*` with tests; hint drift test | W2 (drift check) | engine-contracts author |
| W4 | Data model and queue map | DDL, roles, zones, queue map, their tests | W2 (test scaffolding) | data-model author |
| W5 | Control-plane domains | 15 path files, their schemas and examples (inventory order: identity, projects, capabilities, audit, decisions, work, chat, events, factory, agents, lab, automations, connections, agent-access, metrics) | W1, W2, W3 (EventHint, ids) | domain authors, in parallel by file |
| W6 | Data plane, ingest | the two single documents and examples | W1, W2, W3 | data-plane author |
| W7 | Agent gateway | 18 tools, `roles.yaml`, the injection-filter rule set `injection-rules.yaml` (R-25) | W1, W2 | gateway author |
| W8 | Freeze | whole-set green; codegen committed; MSW coverage green; versions 1.0.0; CHANGELOG; sign-off sheet | W3–W7 | orchestrator + track owners |

W3, W4 and W5–W7 run in parallel once W2 is green; W5's files are
independent of each other (one author may take several).

## CR ownership (every contract-review item lands in the work that owns its contract)

| CR | Owner workstream / file | What lands |
|---|---|---|
| CR-01 | W1 root; W5 `work.yaml` | one `/runs` resource; `/work-items` removed; `rerun_of` |
| CR-02 | W1 CONVENTIONS + `core.yaml` `DecisionRef`; W3 `ids.py`; W5 `decisions.yaml` | `dec_` id = (stable workflow id, pending key); round-trip test |
| CR-03 | W5 `decisions.yaml`; W3 `answers.py`, `signals.Decide` | version in request; 409 `decision_stale`; `{won\|late, winner}` |
| CR-04 | W1 root (remove `/lab` reads); W5 `lab.yaml` (writes); W6 data-plane `lab` | Lab reads in the data plane |
| CR-05 | W5 `identity.yaml`; R-19 claims | `identity_mintGatewayToken` |
| CR-06 | W1 `p7-delivery.md` §3.2; W6 data-plane `brain` | Brain + Lab in the data-plane scope |
| CR-07 | W1 CONVENTIONS; W2 scenario-id check | `x-kroker-scenario` = spec `AS-…` ids, checked |
| CR-08 | W5 `work.yaml` (steer, cancel, rerun), `factory.yaml` (benchmarks) | CLI operations |
| CR-09 | W5 `work.yaml` | pull, push, release |
| CR-10 | W1 root (`/graphs`, `/compare`, `/interfaces`); W5 `work.yaml`, `factory.yaml`, `chat.yaml`; W6 data-plane board/artifacts; W2 parity check | every old route mapped once |
| CR-11 | W1 root; W5 `decisions.yaml` | proposals |
| CR-12 | W5 `factory.yaml`, `agents.yaml` | measurement = benchmark run id; publish converges |
| CR-13 | W5 `metrics.yaml`; W6 `lab_getHealth` | KPI, closed runs, run time, by source, chain vs swarm |
| CR-14 | W5 `agent-access.yaml`; W6 `quotas_getUsage`; ingest lookup | settings vs usage split |
| CR-15 | W5 `identity.yaml` | preferences |
| CR-16 | W5 `chat.yaml` | participants, visibility, card cancel, 409 confirm |
| CR-17 | W5 `capabilities.yaml`; W6 ingest heartbeat | licence upload, plane health |
| CR-18 | W5 `agents.yaml` | builder sessions |
| CR-19 | W5 `identity.yaml`, `audit.yaml` | PAT scopes; audit channel |
| CR-20 | W1 root security scheme + CONVENTIONS | CSRF header |
| CR-21 | W7 `board.claim/release/evidence`; W3 `signals`; W6 ingest `getAgentSession` | fencing values, commit on evidence |
| CR-22 | W1 CONVENTIONS | `mbr_`, `inv_`, `prp_`, `dec_`, `exp_` |
| CR-23 | W1 root + CONVENTIONS fixed layout; W5 `agent-access.yaml` | tag and file rename |
| CR-24 | W5 `chat.yaml` | skeleton chat paths kept (recorded) |
| CR-25 | W1 `core.yaml` `DecisionKind`; W5 `decisions.yaml`, `projects.yaml` | open enum with the catalogue's 15 kinds |

## Gate-2 readiness (definition of done for phase 2)

1. `python scripts/check_contracts.py` green; `python scripts/verify.py`
   green including the new gates.
2. Every inventory row exists as an operation or tool; every CR row above
   is closed; every old route mapped once (parity check).
3. Codegen produces both sides with no diff; MSW coverage test green.
4. DDL grant test green on Postgres; queue map covers every activity.
5. `api/CHANGELOG.md` 1.0.0; every document at 1.0.0.
6. Each track owner (BE, FE, QA) signs `gate2-signoff.md`: the set is
   enough to build their track alone.

## Commitments handed to the track task files

The spec's trace (`traceability.md`) and NFR rows name checks that are
phase-3 work. They are recorded here so each lands in the right track file
after gate 2 (written into `gate2-signoff.md` by T080):

| Track | Commitment | Spec source |
|---|---|---|
| QA-3 | axe accessibility scan per screen (WCAG 2.2 AA, keyboard, focus) | NFR-P7-12 |
| QA-3 | browser matrix (Chrome, Edge, Firefox on Windows and Linux; + Safari on macOS) | NFR-P7-13 |
| QA-3 | steer one agent and the whole swarm | FR-SWM-018 |
| QA-4 | secret canary through prompts, history, memory, Brain, logs | NFR-P7-05, FR-GW-005, FR-BRN-021 |
| QA-4 | evaluator sandbox has no network | FR-LAB-005, FR-PLT-024 |
| QA-5 | 7-day wait on a decision with a time-skipped engine | NFR-P7-01 |
| QA-5 | timing run for list/detail p95 and start acknowledgement | NFR-P7-15 |
| QA-5 | upgrade with a failed migration; old-queue drain; split-plane RLS and mTLS; long swarm | NFR-P7-10, FR-PLT-031, FR-HYB-002/006, FR-SWM-019 |
| QA-6 | reconstruction of every artifact, decision, retry and cost item | NFR-P7-04 |
| BE | CLI benchmark start audited with the person, run executed as the Kroker principal | FR-CLI-001/003 (spec-review ruling b) |
| BE-2 | `pools.py` tested equal to `docs/data-model/queues.md` (until then the map is checked against `@activity.defn` names only) | FR-PLT-030, constitution IV |
| BE-4 | `ROLE_PERMISSIONS` tested equal to `api/permissions.yaml`; control-plane import-linter contract enabled | FR-ID-031, FR-PLT-005 |
| BE / FE | every `Test(BE)` and `Component(FE)` row of `traceability.md` | traceability.md |

## Risks

| Risk | Held by |
|---|---|
| The inventory misses an operation a screen needs | FE owner's sign-off reads every screen of the spec against the inventory; a miss after gate 2 is a change request |
| Lint rule too strict (class-B heuristic flags ids) | rule exempts `format`, `enum`, `pattern` strings; per-field override `x-kroker-content-class: D` |
| Generated DTO modules exceed 1000 lines | generated paths exempt (R-23); one module per domain keeps them readable |
| The single data-plane or ingest document passes 1000 lines | R-23: split into `paths/<tag>.yaml` and `components/schemas/<tag>/` under the same root, as the control plane is |
| Schemathesis self-test on a stub proves little | it proves the harness; real conformance is BE's track gate |
| oasdiff binary download fails in CI | SHA-pinned cache; failure is a CI error, never a skip |

## Complexity Tracking

No constitution violation. One deliberate deviation from `api/CONVENTIONS.md`
(not the constitution): the role → permission matrix is frozen in
`api/permissions.yaml` as a test oracle (R-11); CONVENTIONS is amended in
the same change.
