# P7 delivery plan — waterfall, three tracks

*Written 2026-11-24, rev 2 (owner, 2026-11-24: one waterfall for all of P7,
not slice by slice).* Scope is P7 as decided in
`.specify/assessments/production-console/decision.md` §19 (M0–M10, exit
parts 1–4, hybrid readiness). The milestones stay as a **list of content**;
they no longer set the order of delivery.

## 0. The shape

```mermaid
flowchart LR
    P0[Phase 0<br/>prerequisites] --> P1[Phase 1<br/>architecture<br/>approved]
    P1 --> P2[Phase 2<br/>specification<br/>and contracts<br/>frozen]
    P2 --> BE[Track BE<br/>waterfall]
    P2 --> FE[Track FE<br/>waterfall]
    P2 --> QA[Track QA<br/>waterfall]
    BE --> P4[Phase 4<br/>integration]
    FE --> P4
    QA --> P4
    P4 --> P5[Phase 5<br/>acceptance<br/>P7 exit]
```

Each phase ends at a gate the owner signs. Nothing from a later phase starts
before the gate, except where §7 says so.

The three tracks are independent: each reads **only** the frozen
specification and contracts, never another track's code or progress. The
contract is the single point where they meet, and CI checks every track
against it every day, so integration in phase 4 is assembling parts already
proven against the same artifact, not a first meeting.

## 1. Phase 0 — prerequisites

| Item | Done when |
|---|---|
| Merge `docs/p7-production-console` | on `main` |
| Amend the constitution's Development Workflow and decision.md "How delivery runs" to this plan (§8) | constitution v1.1.0 merged (written 2026-11-24) |
| `CLAUDE.md` points at this plan instead of 024 | merged (written 2026-11-24) |

**Gate 0:** the repository describes the process it will follow.

## 2. Phase 1 — architecture approved

Everything that would change a contract is decided here, because after
phase 2 a change costs a formal change request in three tracks.

**Records (ADRs):** ADR-27 API-first and django-modern-rest · ADR-28 planes,
channels, content classes · ADR-29 sandbox tiers · ADR-9 amendment, eight
queues · ADR-30 OIDC identity · ADR-31 run read model and event hints ·
ADR-32 trust zones and agent gateway · ADR-33 Company Brain · ADR-34 swarm ·
ADR-35 Lab · ADR-36 editions and `ee/`.

**Open questions, all closed** (options and recommendations:
`.specify/assessments/production-console/open-questions.md`):

*Status 2026-11-24: nine answered by the owner; P7-OQ-5 measured (gVisor
is the default); P7-OQ-12 measured and adopted (fairness key =
project id).*

| Question | Status |
|---|---|
| P7-OQ-3 bundled IdP · P7-OQ-7 local `sdlc run` · P7-OQ-9 Lab benchmark and generators · P7-OQ-10 pipeline roles vs swarm roles · OQ-11 memory bank · P7-OQ-H1 class-B data in hybrid · P7-OQ-6 relicensing date · P7-OQ-4 role list and its implementation | answered (recommendations accepted) |
| P7-OQ-5 Community sandbox default | **measured**: gVisor (`runsc`) is the default, 1.15× `runc` on install + test |
| P7-OQ-12 Temporal priority and fairness keys | **measured and adopted**: fairness key = project id, priority internal, neither in the contract |

**Engine-quality questions** Q1–Q3 are not architecture. OQ-11 was answered
without Q3, so all three sit in the backend track (BE-3).

**Gate 1 — architecture freeze:** all ADRs accepted, every OQ above has an
answer written into concept.md, C4 diagrams match the ADRs.
**Signed by the owner on 2026-11-24:** ADR-27…ADR-36 and the ADR-9
amendment accepted; every question answered or measured; concept.md's
diagrams checked against the answers (none contradicts them).

## 3. Phase 2 — specification and contracts

### 3.1 Specification

One P7 specification (`.specify/specs/027-p7-console/spec.md`, split into
files per domain if large): every screen of v14, every flow of concept.md
§18, every decision kind, every role's permissions, every exit check written
as an acceptance scenario. Source: PRD FR-1500…, `docs/reference/kroker-ui-spec-v14.md`,
`docs/roadmap/console.md` epics E-93…E-109.

### 3.2 Contracts — all of them, not only HTTP

"Data contracts" covers every boundary two tracks or two components meet at.
If one is left out, the backend's own parts will not fit together.

| Contract | Where | Covers |
|---|---|---|
| Control-plane API | `api/control-plane/openapi.yaml` | identity, projects, decisions, work, chat, factory, Lab, automations, connections, metrics, events (SSE), audit, capabilities |
| Data-plane gateway | `api/data-plane/openapi.yaml` | artifacts, memory, board, sessions, Brain (documents, versions, revert, quarantine, recall), Lab reads, quota usage, secrets (write), codec |
| Ingest | `api/ingest/openapi.yaml` | worker → control plane |
| Agent gateway | `api/agent-gateway/tools/*.yaml`, `roles.yaml` | every MCP tool, the role → tool table |
| Examples | `api/examples/` | one named example per response and per scenario; mocks and tests read them |
| CLI | the control-plane contract | every CLI command as an operation (P7-OQ-7: the CLI always goes through the API) |
| Engine contracts | `src/sdlc/contracts/` (pydantic) | workflow start inputs, signals, queries, event hints, search attributes |
| Data model | `docs/data-model/` (DDL + zone map) | control DB, data DB, agent zone / system zone, DB roles |
| Queues | ADR-9 amendment table | activity → queue class, eight queues |

### 3.3 Toolchain

Built in this phase, because a contract nobody can check is not frozen:
redocly lint with Kroker rules (including `x-kroker-content-class` on
every class-B field, P7-OQ-H1), codegen both sides (pydantic DTOs,
`openapi-typescript` client, MSW handlers), oasdiff, emitted-vs-contract
diff, codegen drift, schemathesis harness, import-linter boundaries, the
`ee/`-deleted CI job. Generated code is committed.

**Gate 2 — contract freeze v1.0:** the specification is signed; every
contract lints; codegen produces both sides with no diff; MSW serves every
operation from its examples; each track owner has read the whole set and
signed that it is enough to build their track without asking the others.

## 4. Phase 3 — three independent waterfalls

All three start the day after gate 2. Each has its own internal order and
its own exit gate.

### 4.1 Track BE — backend and platform

Bottom-up, so each layer stands on a finished one:

| # | Stage | Content (decision §19) |
|---|---|---|
| BE-1 | Platform | Postgres control and data DBs with zone schemas and roles, RustFS 1.0.7 object store (SeaweedFS 4.57 fallback) and payload offload, Temporal on Postgres with advanced visibility, compose `prod`, edge proxy and TLS, backup and restore (M2) |
| BE-2 | Execution | `SandboxRuntime` tiers, sandbox per code task, eight queues with drain, harness on two hosts, checkpoints, `SecretsBackend`, system-zone closure (M3) |
| BE-3 | Engine quality | Q1 calibration cold start, Q2 collector verdict, Q3 memory benefit (engine track); Q3 closes before the Recall screen is integrated |
| BE-4 | API services | `kroker_server`, `kroker_gateway` on dmr; identity, sessions, PATs, permission matrix, audit (M1); port of today's routes and deletion of FastAPI (M0) |
| BE-5 | Product services | run read model and event hints, decisions and routing, work, chat and the assistant turn workflow, read surfaces, MCP re-pointed at the API (M4–M5) |
| BE-6 | Agent layer | agent gateway, Company Brain, swarm workflows (M6–M7) |
| BE-7 | Factory and reach | definitions draft → measure → publish, Lab with `kroker-eval` / `kroker-hidden`, connections, routing, automations (M8–M9) |
| BE-8 | Hybrid | split deployment, Helm, codec server, RLS (M10) |

**Track gate:** schemathesis green on the whole contract; the emitted
OpenAPI equals the contract; unit and replay suites green; core suite green
without `ee/`.

### 4.2 Track FE — console

| # | Stage | Content |
|---|---|---|
| FE-1 | Foundation | generated client wired in, MSW in dev and vitest, tokens reconciled, new `@kroker/ui` primitives with clause contracts (principal avatar, trust-zone frame, mode chip, quota bar, diff view) |
| FE-2 | Shell | v13/v14 shell, capability-driven rendering, auth flow on `/me`, SSE event store, command palette, settings frame |
| FE-3 | Daily loop | Home, Inbox, Work board and table, New work item |
| FE-4 | Chat and reads | chat threads and cards, run views, artifacts, Recall |
| FE-5 | Agent layer | Connected agents, Brain, Swarm run view |
| FE-6 | Factory and reach | factory editor, Lab screens, connections, automations, metrics |
| FE-7 | Retirement | old `api/mock/`, hand-written types and mappers deleted |

**Track gate:** every screen of the specification works against MSW; every
component test green, including the rule-15 test (no judging control for an
agent principal); no import of a hand-written API type left.

### 4.3 Track QA — tests

| # | Stage | Content |
|---|---|---|
| QA-1 | Test plan | every acceptance scenario of the spec mapped to a test, a level and an owner |
| QA-2 | Contract tests | schemathesis stateful links, permission-matrix test generated from `x-kroker-permission` |
| QA-3 | End-to-end | Playwright scenarios for every flow, run first against the SPA on MSW; axe accessibility scan per screen (WCAG 2.2 AA, keyboard, focus); browser matrix (Chrome, Edge, Firefox on Windows and Linux; + Safari on macOS) |
| QA-4 | Adversarial | sandbox escape, non-allowlisted host, system-zone queue and bucket, injection into Brain, agent principal on decision endpoints |
| QA-5 | Operations | restore drill, kill-a-container, lose-a-harness-host, 5 runs on 2 hosts, cross-plane run; 7-day wait on a decision with a time-skipped engine; timing run for list/detail p95 and start acknowledgement |
| QA-6 | Exit checks | P7 exit parts 1–4 and every milestone exit check of §19 automated |

**Track gate:** the whole suite exists, is green on MSW where it can run
there, and is ready to point at the compose stack.

## 5. Phase 4 — integration

1. The SPA switches from MSW to the real API (same generated client).
2. The QA suite runs on the compose stack, then on the two-host and the
   split-plane setups.
3. Defects go to the track that owns them; a defect that is the contract's
   goes through change control (§6).

**Gate 4:** the full suite green on the compose stack, the two-host setup
and the split-plane setup.

## 6. Change control

After gate 2 the contracts change only by a **change request**: a written
reason, the diff, sign-off from all three track owners, a version bump
(v1.1, …), regeneration, and an entry in `api/CHANGELOG.md`. A track never
works around a contract it thinks is wrong; it files the request and waits
or builds against the contract as written.

## 7. Phase 5 — acceptance

The P7 exit, all four parts plus hybrid, demonstrated on the integrated
system and recorded in `verification.md`:

1. A work item started from chat reaches merge, every decision routed by
   role and recorded with a real principal.
2. One pipeline or agent change goes draft → measure → publish, with the Lab
   path shown once.
3. One automation from an external trigger goes shadow → live.
4. One swarm with an internal roster and one external session reaches the
   merge gate.
5. A full chain run and a full swarm run across the control/data split.

**Gate 5:** owner signs P7 closed.

## 8. What this plan changes elsewhere

All written 2026-11-24, with `ROADMAP.md`'s P7 entry and `CLAUDE.md`.

| Document | Today | Change |
|---|---|---|
| Constitution, Development Workflow | one spec per slice; "a slice's contract merges first" | one P7 spec; contracts frozen at gate 2 for the whole programme; change control after the freeze |
| decision.md, "How delivery runs" | slices 027, 028, 029+ | phases 0–5 of this file |
| `tasks-template.md` | track labels per slice | one `tasks.md` per track (`tasks-be.md`, `tasks-fe.md`, `tasks-qa.md`) |
| `docs/roadmap/console.md` | milestones as delivery order | milestones as content; order from this file |

## 9. Risks of this shape, and what holds them

| Risk | Held by |
|---|---|
| Contracts for M6–M10 are written long before anyone builds them, and some will be wrong | gate 1 closes every open question first; change control makes each correction explicit and visible to all three tracks |
| Months before the first integration | each track is checked against the contract daily (BE by schemathesis, FE by the typed client on MSW, QA by running on MSW), so phase 4 finds behaviour defects, not shape mismatches |
| Backend parts not fitting each other | engine contracts, data model and queue map are frozen in phase 2 alongside the HTTP contracts |
| django-modern-rest alpha changes under BE | exact pin for the whole programme; an upgrade is a change request |
| Phase 2 too large to finish | the specification and contracts are split by domain across several authors, but freeze together |
